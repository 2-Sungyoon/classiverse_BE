"""SQLite and the real local job queue. Model output comes from the offline review double."""
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from model_jobs import CURRENT, Unavailable
from production import catalog, store, workflow
from production.compare_review import ReviewDouble
from production.evaluate import Replay
from repository import Conflict, dump


class ReviewRecoveryTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        book = catalog.lookup('pride-and-prejudice')
        self.reader = Replay(Path(directory.name) / 'test.sqlite', book, 'ball', 'darcy')
        self.graph = catalog.base_graph(book, 'ball', 'darcy')
        self.model = ReviewDouble(fail_at=3)
        self.enterContext(self.model.installed())

    def call(self, action, **data):
        return self.reader.call('production', action, **data)

    def review(self, rev=0, **data):
        data.setdefault('graph', self.graph)
        return self.call('review', rev=rev, **data)

    def approve(self, result):
        return self.call('approve', rev=result['rev'], token=result['token'], confirmed=True,
                         reason='경로별 대조', graph=result['graph'])

    def held(self):
        result = self.review()
        self.assertEqual(result['review']['status'], 'hold')
        self.assertTrue(result['review']['resume_available'])
        self.assertNotIn('resume_key', result['review'])
        self.assertEqual(result['token'], '')
        self.assertEqual(result['published'], 0)
        self.assertEqual(self.model.calls, 3)
        return result

    def full_check(self, rev=1, **changes):
        result = self.review(rev, **changes)
        self.assertEqual(result['review']['status'], 'ready')
        self.assertEqual(result['review']['calls'], 4)
        self.assertEqual(result['review']['reused_paths'], [])

    def test_prefix_checked_again_before_explicit_approval(self):
        held = self.held()
        with self.assertRaises(Conflict):
            self.approve(held)
        with patch.object(workflow, '_proof', wraps=workflow._proof) as proof:
            ready = self.review(1)
        rows = ready['review']['assessments']
        self.assertEqual(proof.call_count, sum(2 * len(r['checks']) for r in rows))
        self.assertEqual([r['path'] for r in rows], [1, 2, 3, 4])
        self.assertEqual(ready['review']['reused_paths'], [1, 2])
        self.assertEqual((self.model.calls, self.model.lookups), (5, 6))
        self.assertTrue(ready['token'])
        self.assertEqual(ready['published'], 0)
        self.assertEqual(self.approve(ready)['published'], 3)
        with self.assertRaises(Conflict):
            self.approve(ready)

    def test_more_than_one_interruption_extends_only_the_checked_prefix(self):
        self.held()
        self.model.fail_at = 5
        held = self.review(1)
        self.assertFalse(held['token'])
        self.assertTrue(held['review']['resume_available'])
        result = self.review(2)
        self.assertEqual(result['review']['reused_paths'], [1, 2, 3])
        self.assertEqual(result['review']['calls'], 1)

    def test_edited_graph_or_new_revision_cannot_reuse_old_rows(self):
        held = self.held()
        edited = deepcopy(self.graph)
        edited['nodes'][-1]['text'] += ' 한 번 더 기다리자.'
        self.full_check(graph=edited, resume=held['review'])
        with self.assertRaises(Conflict):
            self.review(1)
        self.assertEqual(self.model.calls, 7)

    def test_manual_hold_and_restoration_do_not_restore_old_checks(self):
        self.held()
        self.call('hold', rev=1, reason='편집자 보류')
        self.call('restore', rev=2, target=1, reason='원고만 복원')
        self.full_check(3)

    def test_changed_instruction(self):
        self.held()
        self.full_check(instruction='호칭 확인')

    def test_failed_first_path_has_no_saved_prefix(self):
        self.model.fail_at = 1
        held = self.review()
        self.assertFalse(held['review']['resume_available'])
        self.assertEqual(held['review']['assessments'], [])
        self.full_check()

    def test_prompt_change_while_reviewing_does_not_write_a_new_revision(self):
        held = self.held()
        before = workflow._prompt('review')

        def change(role):
            return before if self.model.calls < 4 else before + ' 수정'

        with patch.object(workflow, '_prompt', side_effect=change), self.assertRaises(Conflict):
            self.review(1)
        self.assertEqual(self.call('open'), held)

    def test_successful_review_is_not_an_automatic_reuse_candidate(self):
        self.model.fail_at = 0
        ready = self.review()
        self.assertFalse(ready['review']['resume_available'])
        self.full_check()

    def test_changed_retrieval(self):
        self.held()
        with patch.object(store.ingest, 'retrieve', return_value=[dict(id='extra')]):
            self.full_check()

    def test_changed_previous_chapter(self):
        self.held()
        with patch.object(store, 'prior_context', return_value={'ending': '바뀐 결말'}):
            self.full_check()

    def test_changed_model_under_same_tag(self):
        self.held()
        self.model.digest = 'fixture-b'
        self.full_check()

    def test_missing_model_leaves_previous_revision_available(self):
        held = self.held()
        with patch.object(workflow, 'current_digest', side_effect=OSError), self.assertRaises(Unavailable):
            self.review(1)
        self.assertEqual(self.call('open'), held)
        self.assertEqual(self.review(1)['review']['calls'], 2)

    def test_prompt_change_and_rule_change_invalidate_results(self):
        self.held()
        prompt = workflow._prompt('review')
        with patch.object(workflow, '_prompt', return_value=prompt + ' 새 기준'):
            self.full_check()
            ready = self.call('open')
            with patch.object(workflow, '_rules_version', return_value='new-policy'):
                self.assertFalse(self.call('open')['token'])
                with self.assertRaises(Conflict):
                    self.approve(ready)

    def test_partial_review_with_a_block_is_not_reusable(self):
        with patch.object(self.model, 'response', side_effect=lambda result: dict(result, overflow=True)):
            held = self.review()
        self.assertFalse(held['review']['resume_available'])
        self.assertFalse(held['token'])
        self.full_check()

    def test_bad_citation_is_held_without_a_checkpoint(self):
        def wrong_quote(result):
            if self.model.calls == 2:
                next(iter(result['checks'].values()))['join'] = '없는 인용문'
            return result

        with patch.object(self.model, 'response', side_effect=wrong_quote):
            held = self.review()
        self.assertFalse(held['review']['resume_available'])
        self.assertFalse(held['token'])
        self.model.fail_at = 0
        self.full_check()

    def test_modified_saved_checks_are_discarded(self):
        self.held()
        with closing(store.connect(self.reader.db)) as db, db:
            review = json.loads(db.execute('SELECT review FROM manuscripts').fetchone()['review'])
            review['assessments'][0]['checks'] = {}
            db.execute('UPDATE manuscripts SET review=?', (dump(review),))
        self.full_check()

    def test_cancellation_does_not_save_or_authorize_a_partial_result(self):
        held = self.held()

        def cancel(result):
            CURRENT.get().cancelled.set()
            return result

        with patch.object(self.model, 'response', side_effect=cancel), self.assertRaises(Unavailable):
            self.review(1)
        self.assertEqual(self.call('open'), held)

    def test_new_revision_during_recovery_wins_over_old_completion(self):
        self.held()

        def edit(result):
            if self.model.calls == 4:
                self.call('save', rev=1, graph=self.graph)
            return result

        with patch.object(self.model, 'response', side_effect=edit), self.assertRaises(Conflict):
            self.review(1)
        latest = self.call('open')
        self.assertEqual(latest['rev'], 2)
        self.assertFalse(latest['token'])

    def test_partial_rewrite_and_repair_each_check_every_path(self):
        self.held()
        old = next(n['text'] for n in self.graph['nodes'] if n['id'] == 'voice')

        def rewrite(nodes, *args, **kwargs):
            nodes['voice']['text'] = old + (' 다시 쓸게요.' if kwargs else ' 써 볼게요.')

        def reject_once(result):
            if self.model.calls == 4:
                result['problems'] = [dict(node='voice', code='말투', quote=old[:40], fix='말투 조정')]
            return result

        with (patch.object(workflow, '_plan', return_value={}), patch.object(workflow, '_write', rewrite),
              patch.object(self.model, 'response', side_effect=reject_once)):
            result = self.call('regenerate', rev=1, graph=self.graph, node='voice')
        self.assertEqual(result['review']['calls'], 8)
        self.assertEqual(result['review']['reused_paths'], [])
        self.assertEqual([len(a['assessments']) for a in result['review']['attempts']], [4, 4])
        self.assertTrue(result['token'])
