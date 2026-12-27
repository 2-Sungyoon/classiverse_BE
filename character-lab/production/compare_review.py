"""Replay clean reviews and a third-path interruption. No model server or personal DB."""
import argparse
from contextlib import contextmanager, nullcontext
import json
import os
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from typing import TypedDict
from unittest.mock import patch
from uuid import uuid4

from . import catalog, store, workflow
from .evaluate import Replay, check


class ReviewDouble:
    """Only replace the HTTP transport. Run the actual schema, quotation and approval checks."""
    def __init__(self, fail_at=0):
        self.calls = self.lookups = 0
        self.fail_at = fail_at
        self.digest = 'fixture-a'

    @contextmanager
    def installed(self):
        with (patch('dialogue._call', self), patch('dialogue.MODEL', 'review-fixture'),
              patch.object(workflow, 'MODEL', 'review-fixture')):
            yield

    def __call__(self, connection, method, path, data):
        if (method, path) == ('GET', '/api/tags'):
            self.lookups += 1
            return json.dumps(dict(models=[dict(name='review-fixture', digest=self.digest, size=200000000)]))
        check((method, path) == ('POST', '/api/chat'), '예상하지 못한 모델 요청')
        self.calls += 1
        if self.calls == self.fail_at:
            raise OSError('가상 검토 중단')
        payload = json.loads(json.loads(data)['messages'][1]['content'])
        text = {row[0]: row[1] for row in payload['path']}
        checks = {key: dict(reply=text[reply][:60], join=text[join][:60])
                  for key, (reply, join) in payload['reply_and_join'].items()}
        result = self.response(dict(checks=checks, problems=[], overflow=False))
        return json.dumps(dict(done=True, message=dict(content=json.dumps(result))))

    def response(self, result):
        return result


class ReviewState(TypedDict):
    rows: list
    total: int


class GraphRunner:
    """A serial StateGraph using the same per-route function, editor gates and database."""
    def __init__(self):
        # This optional local replay has no remote tracing or model client.
        os.environ.update(LANGSMITH_TRACING='false', LANGCHAIN_TRACING_V2='false',
                          LANGCHAIN_TRACING='false')
        from langgraph.checkpoint.memory import InMemorySaver
        from langgraph.graph import END, START, StateGraph

        def review(state):
            rows = state['rows']
            return {'rows': [*rows, self.evaluate(len(rows))]}

        builder = StateGraph(ReviewState)
        builder.add_node('path', review)
        builder.add_edge(START, 'path')
        builder.add_conditional_edges('path', lambda s: END if len(s['rows']) == s['total'] else 'path')
        self.app = builder.compile(checkpointer=InMemorySaver())
        self.resumes = 0

    def pending(self, total, verified, evaluate):
        # Single caller in this benchmark. No functions or SQLite connections in graph state.
        self.evaluate = evaluate
        if verified:
            state = self.app.get_state(self.config)
            check(state.next == ('path',) and state.values == dict(rows=list(verified), total=total),
                  '그래프 저장점과 DB의 재검증 결과가 다릅니다.')
            self.resumes += 1
            initial = None
        else:
            self.config = {'configurable': {'thread_id': uuid4().hex}, 'recursion_limit': 40}
            initial = dict(rows=[], total=total)
        for update in self.app.stream(initial, self.config, stream_mode='updates', durability='sync'):
            yield update['path']['rows'][-1]


def trial(reader, graph, fail_at, mode):
    model = ReviewDouble(fail_at)
    with model.installed():
        start = perf_counter()
        ready = reader.call('production', 'review', rev=0, graph=graph)
        if not model.calls:
            check(not ready['token'] and not ready['published'] and ready['review']['status'] == 'hold'
                  and any('모델 한도' in r['message'] for r in ready['review']['issues']), '호출 전 보류')
            return model, 0, None
        rev = 0
        if fail_at:
            held = ready
            check(held['review']['status'] == 'hold' and not held['token'] and held['published'] == 0,
                  '중단된 검토는 승인할 수 없습니다.')
            check(len(held['review']['assessments']) == 2 and model.calls == 3, '세 번째 경로 중단')
            rev = held['rev']
            ready = reader.call('production', 'review', rev=rev, graph=graph)
        duration_ms = (perf_counter() - start) * 1000
        report = ready['review']
        resumed = bool(fail_at and mode != 'restart')
        check(report['reused_paths'] == ([1, 2] if resumed else []), '이전 검토 재사용 범위')
        check(model.calls == (5 if resumed else 7 if fail_at else 4), '모의 모델 호출 수')
        check(ready['token'] and not ready['published'] and report['status'] == 'ready', '승인 전 대기')
        check([r['path'] for r in report['assessments']] == [1, 2, 3, 4], '경로 누락 또는 중복')
        published = reader.call('production', 'approve', rev=ready['rev'], graph=graph,
                                confirmed=True, reason='모의 편집자 확인', token=ready['token'])
        check(published['published'] == rev + 2 and graph == published['graph'], '명시적 승인 확인')
        return model, duration_ms, report['assessments']


def measure(mode, fail_at, reference):
    runner = GraphRunner() if mode == 'langgraph' else None
    override = nullcontext()
    if runner:
        override = patch.object(workflow, '_pending', runner.pending)
    elif mode == 'restart':
        override = patch.object(store, '_resume', return_value=None)
    elapsed = []
    calls = lookups = held = 0
    with TemporaryDirectory() as folder, override:
        db = Path(folder) / 'review.sqlite'
        for book in catalog.list_books():
            for chapter in book['chapters']:
                for actor in chapter['actors']:
                    reader = Replay(db, book, chapter['id'], actor)
                    graph = catalog.base_graph(book, chapter['id'], actor)
                    model, duration, rows = trial(reader, graph, fail_at, mode)
                    key = (book['id'], book['edition'], chapter['id'], actor)
                    check(reference.setdefault(key, rows) == rows, '검토 인용 불일치')
                    if rows is None:
                        held += 1
                        continue
                    calls += model.calls
                    lookups += model.lookups
                    elapsed.append(duration)
    if runner:
        check(runner.resumes == (len(elapsed) if fail_at else 0), '그래프 재개 횟수')
    return dict(approved=len(elapsed), context_holds=held, generation_calls=calls, model_lookups=lookups,
                median_ms=round(median(elapsed), 3), graph_resumes=runner.resumes if runner else 0)


def compare(include_graph=False):
    modes = ['restart', 'resume'] + (['langgraph'] if include_graph else [])
    reference = {}
    return {name: {mode: measure(mode, fail_at, reference) for mode in modes}
            for name, fail_at in [('clean', 0), ('interrupted', 3)]}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--langgraph', action='store_true', help='선택 환경에서 StateGraph도 비교')
    parser.add_argument('--extended-context', action='store_true', help='비교 실험에만 16384 한도 적용')
    args = parser.parse_args()
    size = 16384 if args.extended_context else workflow.CONTEXT_SIZE
    with patch.object(workflow, 'CONTEXT_SIZE', size):
        print(json.dumps(dict(context_size=size, **compare(args.langgraph)), indent=2))
