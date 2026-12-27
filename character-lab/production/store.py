"""Content records are keyed by work, edition, chapter and point of view."""
from contextlib import closing
from hashlib import sha256
import json
import sqlite3
from threading import Lock
from uuid import uuid4

from model_jobs import execute
from quality.operations import mark
from repository import Conflict, dump
from . import catalog, ingest, workflow
from .review import inspect_graph

SCHEMA = """
CREATE TABLE IF NOT EXISTS manuscripts(
  scope TEXT, rev INTEGER, action TEXT NOT NULL, reason TEXT NOT NULL,
  body TEXT NOT NULL, evidence TEXT NOT NULL, review TEXT, token TEXT,
  created TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(scope,rev));
CREATE INDEX IF NOT EXISTS published ON manuscripts(scope,action,rev);
CREATE TABLE IF NOT EXISTS journeys(
  reader TEXT, scope TEXT, session TEXT, revision INTEGER, body TEXT,
  cursor TEXT, path TEXT, version INTEGER, finished INTEGER,
  PRIMARY KEY(reader,scope));
CREATE TABLE IF NOT EXISTS completions(
  reader TEXT, scope TEXT, revision INTEGER, trust INTEGER, context TEXT,
  completed TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(reader,scope));
CREATE TABLE IF NOT EXISTS conversations(
  reader TEXT, scope TEXT, version INTEGER, turns TEXT,
  PRIMARY KEY(reader,scope));
"""
_LOCK = Lock()
_READY = set()
AI = ('generate','branch','review','regenerate')
SOURCES = ('sources','ingest','search','extract','adopt','reject')


def connect(path):
    path.parent.mkdir(exist_ok=True)
    db = sqlite3.connect(path, timeout=5)
    db.row_factory = sqlite3.Row
    try:
        with _LOCK:
            if path not in _READY:
                with db:
                    db.executescript(SCHEMA)
                    ingest.ensure(db)
                _READY.add(path)
        return db
    except Exception:
        db.close()
        raise


def select(rows, key):
    for row in rows:
        if row['id'] == key:
            return row
    raise ValueError('작품과 시점 정보를 다시 선택해 주세요.')


def scope_for(book, chapter, actor):
    return '/'.join([book['id'],book['edition'],chapter,actor])


def identify(data):
    book = catalog.lookup(data['work'], editable=data['op'] == 'production')
    if data.get('edition', book['edition']) != book['edition']:
        raise Conflict('작품 판본이 변경되었습니다. 다시 열어 주세요.')
    chapter = select(book['chapters'], data['chapter'])
    actor = select(book['actors'], data['actor'])
    if actor['id'] not in chapter['actors']:
        raise ValueError('이 회차에 등장하지 않는 인물입니다.')
    return book, chapter, actor, scope_for(book, chapter['id'], actor['id'])


def current(db, key, released=False):
    condition = " AND action='approve'" if released else ''
    return db.execute('SELECT * FROM manuscripts WHERE scope=?'+condition+
                      ' ORDER BY rev DESC LIMIT 1', (key,)).fetchone()


def version(row):
    return row['rev'] if row else 0


def prior_context(db, book, chapter, actor):
    idx = book['chapters'].index(chapter)
    prev = book['chapters'][idx-1] if idx else None
    if not prev or actor not in prev['actors']:
        return None
    # The last line is shared by every valid path. An individual branch or
    # another reader's choices must never become a premise of the next chapter.
    cid = prev['id']
    released = current(db,scope_for(book,cid,actor),True)
    graph = json.loads(released['body']) if released else catalog.base_graph(book,cid,actor)
    endings = [node['text'] for node in graph['nodes'] if not node['choices']]
    if len(endings) != 1:
        raise ValueError('직전 회차의 마지막 장면을 확인해 주세요.')
    return dict(chapter=prev['title'], revision=version(released), ending=endings[0],
                events=[f['text'] for f in catalog.facts(book,cid,actor)])


def snapshot(db, book, chapter, actor, key):
    c, a = chapter['id'], actor['id']
    facts = catalog.facts(book,c,a) + ingest.approved(db,book,c,a)
    # Changing the editorial basis invalidates a review even across restarts.
    previous = prior_context(db,book,chapter,a)
    material = [facts,actor,chapter,catalog.relations(book,c,a),catalog.limit(book,c,a),
                catalog.base_graph(book,c,a), previous, 'chapter-editor-2']
    return facts, sha256(dump(material).encode()).hexdigest(), previous


def opened(db, selection):
    book, chapter, actor, key = selection
    facts, stamp, previous = snapshot(db, *selection)
    row = current(db,key)
    review = token = None
    if row and row['evidence'] == stamp:
        if row['review']:
            review = json.loads(row['review'])
        token = row['token']
        if review and review.get('method') == 'review':
            current_policy = review.get('policy') == workflow.review_policy()
            review['resume_available'] = bool(review.pop('resume_key', None)) and current_policy
            if not current_policy:
                token = None
    history = db.execute("""SELECT rev,action,reason,created FROM manuscripts
                            WHERE scope=? ORDER BY rev DESC""", (key,))
    graph = json.loads(row['body']) if row else catalog.base_graph(book,chapter['id'],actor['id'])
    return dict(graph=graph, facts=facts, previous=previous, rev=version(row), published=version(current(db,key,True)),
                review=review, token=token or '', history=[dict(r) for r in history])


def note(data, field='reason', required=False):
    value = data.get(field,'')
    if not isinstance(value,str) or len(value)>400 or (required and not value.strip()):
        raise ValueError('편집 요청이나 결정 사유는 400자 이내로 작성해 주세요.')
    return value.strip()


def _resume(prior, key, rev, graph, stamp, ctx, policy):
    # 이전 검토 기록은 서버에서만 읽는다. 요청에 첨부한 경로 판정은 사용하지 않는다.
    if not (prior and prior['action'] == 'review' and not prior['token'] and prior['review']
            and prior['body'] == dump(graph) and prior['evidence'] == stamp):
        return None
    try:
        previous = json.loads(prior['review'])
    except json.JSONDecodeError:
        return None
    if not isinstance(previous, dict):
        return None
    expected = workflow.resume_key(key, rev, graph, stamp, ctx, policy, previous)
    return previous if expected and previous.get('resume_key') == expected else None


def manuscript(db, data, selection):
    book, chapter, actor, key = selection
    action = data['action']
    if action not in (*AI, 'save','approve','restore','inspect','hold'):
        raise ValueError('지원하지 않는 편집 요청입니다.')
    c, a = chapter['id'], actor['id']
    rev = data['rev']
    prior = current(db,key)
    if type(rev) is not int or rev != version(prior):
        raise Conflict('다른 창에서 수정한 판이 있습니다. 최신 원고를 열어 주세요.')
    facts, stamp, previous = snapshot(db,*selection)
    reason = note(data, required=action in ('approve','restore','hold'))
    token = review = None
    if action == 'restore':
        target = data['target']
        if type(target) is not int or not 0 <= target < rev:
            raise ValueError('복원할 이전 판을 선택해 주세요.')
        old = db.execute('SELECT body FROM manuscripts WHERE scope=? AND rev=?',(key,target)).fetchone()
        graph = json.loads(old['body']) if old else catalog.base_graph(book,c,a)
        reason = f'{target}판 복원 — {reason}'
    elif action == 'hold':
        graph = json.loads(prior['body']) if prior else catalog.base_graph(book,c,a)
    else:
        graph = data['graph']
    rules = inspect_graph(graph,facts)
    if action == 'approve':
        if not (data.get('confirmed') is True and prior and prior['token'] and data.get('token') == prior['token']
                and prior['body'] == dump(graph) and prior['evidence'] == stamp
                and json.loads(prior['review'])['status'] == 'ready'
                and not any(i['level']=='block' for i in rules['issues'])):
            raise Conflict('본문이나 근거가 바뀌었습니다. 모든 경로를 다시 검토해 주세요.')
        review = json.loads(prior['review'])
        if review.get('method') == 'review':
            rows = review.get('assessments', [])
            if (review.get('policy') != workflow.review_policy() or review.get('paths') != rules['paths']
                    or [r['path'] for r in rows] != list(range(1, len(rules['paths']) + 1))
                    or any(r['issues'] for r in rows)):
                raise Conflict('모든 경로를 현재 기준으로 다시 검토해 주세요.')
    elif action == 'inspect':
        blocked = any(i['level']=='block' for i in rules['issues'])
        review = dict(rules,status='hold' if blocked else 'ready',method='rules')
    elif action in AI:
        instruction = note(data,'instruction')
        selected = next((n for n in graph['nodes'] if n['id']==data.get('node')), None)
        query = instruction or (selected['text'] if selected else chapter['summary'])
        hits = ingest.retrieve(db,book,c,a,query)
        ctx = dict(book=book['title'], chapter=chapter, actor=actor, facts=facts, evidence=hits,
                   instruction=instruction, previous=previous,
                   limit=catalog.limit(book,c,a), relations=catalog.relations(book,c,a))
        policy = workflow.review_policy() if action == 'review' else None
        resume = _resume(prior, key, rev, graph, stamp, ctx, policy) if policy else None
        output, job = execute(data['requestId'], 600,
                              lambda: workflow.run(action, graph, ctx, data.get('node',''), resume=resume))
        graph = output.pop('graph')
        inspect_graph(graph,facts)
        review = dict(output, method=action, calls=job.calls, digest=job.digest,
                      retrieval=[hit['id'] for hit in hits], instruction=instruction)
        if policy:
            review['policy'] = policy
            resume_key = workflow.resume_key(key, rev + 1, graph, stamp, ctx, policy, review)
            if resume_key:
                review['resume_key'] = resume_key
    if action != 'approve' and review and review['status']=='ready':
        token = uuid4().hex
    # Never hold the writer lock during local generation. Re-check both sources of staleness.
    with db:
        db.execute('BEGIN IMMEDIATE')
        if version(current(db,key)) != rev or snapshot(db,*selection)[1] != stamp:
            raise Conflict('생성 중 판 또는 근거가 바뀌었습니다. 새 판에서 검토해 주세요.')
        if action == 'review' and workflow.review_policy() != policy:
            raise Conflict('검토 중 기준이 바뀌었습니다. 다시 검토해 주세요.')
        db.execute("""INSERT INTO manuscripts(scope,rev,action,reason,body,evidence,review,token)
                      VALUES (?,?,?,?,?,?,?,?)""",
                   (key,rev+1,action,reason,dump(graph),stamp,dump(review) if review else None,token))
        result = opened(db,selection)
        if result['rev'] != rev+1 or (action=='approve' and result['published'] != rev+1):
            raise Conflict('저장 결과를 확인할 수 없습니다.')
    mark(outcome=action, phase='원고 기록')
    return result


def process(path, data):
    from . import reader
    if data['op'] == 'production' and data['action'] == 'catalog':
        return dict(books=catalog.list_books())
    with closing(connect(path)) as db:
        if data['op'] != 'production':
            return reader.process(db,data)
        selection = identify(data)
        book, chapter, actor, key = selection
        action = data['action']
        if action == 'open':
            with db:
                db.execute('BEGIN')
                return opened(db,selection)
        if action in SOURCES:
            def perform(conn):
                with conn:
                    return ingest.process(conn,action,book,chapter['id'],actor['id'],data)
            if action == 'extract':
                def extract():
                    with closing(connect(path)) as own:
                        return perform(own)
                return execute(data['requestId'],120,extract)[0]
            return perform(db)
        return manuscript(db,data,selection)
