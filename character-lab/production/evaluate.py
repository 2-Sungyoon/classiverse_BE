"""Replay the shipped manuscripts through the reader and persona API using a temporary DB."""
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from . import catalog, store
from .review import inspect_graph


def check(ok, message):
    if not ok:
        raise AssertionError(message)


def cursor(state):
    return dict(version=state['version'], session=state['session'])


def bookmark(state):
    return dict(version=state['version'], anchor=state['anchor'])


class Replay:
    def __init__(self, path, book, chapter, actor):
        self.db = path
        self.scope = dict(work=book['id'], edition=book['edition'], chapter=chapter, actor=actor)

    def call(self, op, action, **data):
        return store.process(self.db, dict(self.scope, op=op, action=action, requestId=uuid4().hex, **data))

    def follow(self, graph, route):
        nodes = {node['id']: node for node in graph['nodes']}
        state = self.call('story', 'read')
        if state['done']:
            state = self.call('story', 'restart', **cursor(state))
        chosen, other, score = [], [], 0
        for step, key in enumerate(route, 1):
            node = nodes[key]
            edges = node['choices']
            check(state['step'] == step and state['text'] == node['text'], '장면 불일치')
            check(state['choices'] == [e['label'] for e in edges], '선택지 불일치')
            if step == len(route):
                check(not edges, '잘못된 종료')
                break
            index = next(i for i, edge in enumerate(edges) if edge['to'] == route[step])
            if len(edges) == 2:
                chosen.append(edges[index]['label'])
                other.append(edges[1-index]['label'])
            score += edges[index]['trust']
            state = self.call('story', 'next', choice=index, **cursor(state))
        finished = self.call('story', 'finish', **cursor(state))
        check(finished['done'] and finished['picked'] == chosen and finished['trust'] == score,
              '완독 후 선택 또는 친밀도 불일치')
        history = self.call('persona', 'history')
        actual = self.call('persona', 'route', **bookmark(history))
        expected = dict(lines=[nodes[key]['text'] for key in route], choices=chosen, revision=state['revision'])
        check(actual == expected, '완독 경로와 대화 근거 불일치')
        return history, actual, other

    def ask(self, history, kind, quote, answer='그날의 느낌이 아직도 생생해요.'):
        raw = json.dumps(dict(kind=kind, quote=quote, answer=answer))
        with patch('production.chat.generate', return_value=raw) as model:
            result = self.call('persona', 'ask', q='지금 어떤 기분인가요?', **bookmark(history))
            model.assert_called_once()
        return result


def evaluate():
    stats = Counter()
    with TemporaryDirectory() as folder:
        db = Path(folder) / 'routes.sqlite'
        for book in catalog.list_books():
            for chapter in book['chapters']:
                c = chapter['id']
                for actor in chapter['actors']:
                    replay = Replay(db, book, c, actor)
                    graph = catalog.base_graph(book, c, actor)
                    review = inspect_graph(graph, catalog.facts(book, c, actor))
                    check(not any(i['level'] == 'block' for i in review['issues']), str(replay.scope))
                    stats['manuscripts'] += 1
                    stats['nodes'] += len(graph['nodes'])
                    for index, route in enumerate(review['paths'], 1):
                        try:
                            history, saved, other = replay.follow(graph, route)
                            # Use actual strings from the reviewed route. Only the model output is simulated.
                            line = saved['lines'][-1]
                            result = replay.ask(history, '대사', line[:80])
                            expected = dict(kind='대사', position=len(route), text=line, revision=0)
                            check(not result['notice'] and result['turns'][-1]['evidence'] == expected,
                                  '마지막 장면의 위치를 확인할 수 없음')
                            stats['verified_lines'] += 1
                            if other:
                                label = next(x for x in other if all(x not in y for y in saved['choices']))
                                bad = replay.ask(result, '선택', label, '그 말을 듣고 조금 놀랐어요.')
                                check(bad['notice'] and bad['version'] == result['version']
                                      and bad['turns'] == result['turns'], '고르지 않은 선택이 저장됨')
                                stats['held_choices'] += 1
                                good = replay.ask(result, '선택', saved['choices'][0], '그 말을 듣고 조금 놀랐어요.')
                                expected = dict(kind='선택', position=1, text=saved['choices'][0], revision=0)
                                check(not good['notice'] and good['turns'][-1]['evidence'] == expected,
                                      '첫 선택의 위치를 확인할 수 없음')
                                stats['verified_choices'] += 1
                            stats['routes'] += 1
                        except Exception as exc:
                            raise AssertionError(f'{replay.scope} 경로 {index} 검증 실패') from exc
    check(stats['routes'] > 0, '검사할 경로가 없습니다.')
    return dict(stats)


if __name__ == '__main__':
    print(json.dumps(evaluate(), ensure_ascii=False, indent=2))
