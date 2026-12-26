"""Production reader, editor and chat share a temporary, isolated database."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from production import catalog
from production.evaluate import Replay, bookmark, cursor
from production.grounding import UnverifiedQuote, cite, window
from production.review import inspect_graph
from repository import Conflict, dump


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.episode = dict(lines=['무도회에서 만났어요.', '저녁 식사 이야기예요.', '이제 돌아가요.'],
                            choices=['안녕!', '함께 갈까요?'], revision=6)
        self.question = dict(질문='무도회는 어땠나요?')

    def test_long_context_keeps_relevant_line_and_original_position(self):
        full = window(self.question, self.episode, 1000)
        budget = len(dump(full).encode())-1
        shown = window(self.question, self.episode, budget)
        self.assertEqual(shown['대사'], ['무도회에서 만났어요.', '이제 돌아가요.'])
        self.assertLessEqual(len(dump(shown).encode()), budget)
        self.assertEqual(cite(self.episode, shown, '대사', '이제 돌아가요')['position'], 3)
        self.assertEqual(len(self.episode['lines']), 3)
        with self.assertRaises(UnverifiedQuote):
            cite(self.episode, shown, '대사', '저녁 식사 이야기')
        with self.assertRaises(ValueError):
            window(self.question, self.episode, 1)

    def test_short_ambiguous_or_wrong_source(self):
        self.episode['lines'].append('무도회에서 헤어졌어요.')
        shown = window(self.question, self.episode, 1000)
        for kind, quote in [('대사', '무도회에서'), ('대사', '만'), ('선택', '함께'), ('선택', ''),
                            ('대사', '함께 갈까요?'), ('선택', '저녁 식사 이야기')]:
            with self.subTest(kind=kind, quote=quote), self.assertRaises(UnverifiedQuote):
                cite(self.episode, shown, kind, quote)
        self.assertEqual(cite(self.episode, shown, '선택', '안녕!')['position'], 1)


class ProductionTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        book = catalog.list_books()[0]
        chapter = book['chapters'][0]
        actor = chapter['actors'][0]
        self.peer = chapter['actors'][1]
        self.reader = Replay(Path(folder.name)/'test.sqlite', book, chapter['id'], actor)
        self.call = self.reader.call
        self.graph = catalog.base_graph(book, chapter['id'], actor)
        self.routes = inspect_graph(self.graph, catalog.facts(book, chapter['id'], actor))['paths']

    def test_navigation_does_not_copy_library_or_share_editor_mutations(self):
        with patch('production.catalog.list_books', side_effect=AssertionError('전체 서재 복사')):
            self.reader.follow(self.graph, self.routes[0])
        original = catalog.lookup(self.reader.scope['work'])
        edited = catalog.lookup(self.reader.scope['work'], editable=True)
        edited['actors'][0]['name'] = '교정 중'
        self.assertNotEqual(original['actors'][0]['name'], edited['actors'][0]['name'])
        with self.assertRaises(ValueError):
            self.call('story', 'read', work='missing')

    def test_replay_never_uses_other_reader_or_actor(self):
        history, path, _ = self.reader.follow(self.graph, self.routes[0])
        for scope in [dict(reader='second'), dict(actor=self.peer)]:
            state = self.call('persona', 'history', **scope)
            self.assertFalse(state['completed'])
            with self.assertRaises(ValueError):
                self.call('persona', 'route', **scope, **bookmark(state))
        updated, _, _ = self.reader.follow(self.graph, self.routes[-1])
        self.assertNotEqual(updated['anchor'], history['anchor'])
        with self.assertRaises(Conflict):
            self.call('persona', 'route', **bookmark(history))
        self.assertNotEqual(path['choices'], self.call('persona', 'route', **bookmark(updated))['choices'])

    def test_invalid_quote_not_saved_and_old_history_survives(self):
        history, path, other = self.reader.follow(self.graph, self.routes[0])
        invalid = self.reader.ask(history, '선택', other[0])
        self.assertIn('저장하지 않았습니다', invalid['notice'])
        self.assertEqual(history, self.call('persona', 'history'))
        answer = self.reader.ask(history, '선택', path['choices'][0])
        self.assertEqual(answer, self.call('persona', 'history'))
        self.assertEqual(answer['turns'][0]['evidence']['revision'], 0)
        self.assertEqual(self.call('persona', 'route', **bookmark(answer)), path)

    def test_clear_while_answer_is_running(self):
        state, path, _ = self.reader.follow(self.graph, self.routes[0])

        def clear(*args, **kwargs):
            self.call('persona', 'clear', **bookmark(state))
            return json.dumps(dict(kind='선택', quote=path['choices'][0], answer='반가웠어요.'))

        with patch('production.chat.generate', side_effect=clear), self.assertRaises(Conflict):
            self.call('persona', 'ask', q='지금 어떤 기분인가요?', **bookmark(state))
        self.assertEqual(self.call('persona', 'history')['turns'], [])

    def test_approval_does_not_rewrite_open_journey(self):
        initial = self.call('story', 'read')
        update = self.call('production', 'open')['graph']
        update['nodes'][0]['text'] += ' 잠시 숨을 고른다.'
        review = self.call('production', 'inspect', rev=0, graph=update)
        self.assertTrue(review['token'])
        self.call('production', 'approve', rev=review['rev'], token=review['token'],
                  confirmed=True, reason='독서 중 개정 검증', graph=update)
        state, old, _ = self.reader.follow(self.graph, self.routes[0])
        self.assertEqual(old['revision'], initial['revision'])
        again = self.call('story', 'restart', **cursor(self.call('story', 'read')))
        self.assertEqual(again['revision'], 2)
        self.assertEqual(old, self.call('persona', 'route', **bookmark(state)))
        newer, path, _ = self.reader.follow(update, self.routes[0])
        self.assertNotEqual(state['anchor'], newer['anchor'])
        self.assertEqual(path['revision'], 2)
        turn = self.reader.ask(newer, '대사', '잠시 숨을 고른다.')['turns'][0]
        self.assertEqual(turn['evidence']['revision'], 2)

    def test_stale_editor_and_bookmark(self):
        current = self.call('story', 'read')
        with self.assertRaises(ValueError):
            self.call('story', 'next', **cursor(current), choice=True)
        self.call('story', 'next', **cursor(current), choice=0)
        with self.assertRaises(Conflict):
            self.call('story', 'next', **cursor(current), choice=0)
        review = self.call('production', 'inspect', rev=0, graph=self.graph)
        self.call('production', 'save', rev=review['rev'], graph=self.graph)
        with self.assertRaises(Conflict):
            self.call('production', 'approve', rev=review['rev'], token=review['token'],
                      confirmed=True, reason='검토 후 수정', graph=self.graph)
        self.assertEqual(self.call('production', 'open')['published'], 0)
