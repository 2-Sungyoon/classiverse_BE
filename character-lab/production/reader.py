"""The story player follows server-owned edges and never invokes a model."""
import json
from uuid import uuid4

from quality.operations import mark
from repository import Conflict, dump
from . import catalog, chat
from .review import inspect_graph
from .store import current, version, identify, scope_for, select


def shelf(db, reader):
    saved = {row['scope']:dict(row) for row in db.execute(
        'SELECT scope,revision,finished,version FROM journeys WHERE reader=?',(reader,))}
    complete = {row['scope']:row['trust'] for row in db.execute(
        'SELECT scope,trust FROM completions WHERE reader=?',(reader,))}
    books = []
    for book in catalog.list_books():
        item = {f:book[f] for f in ('id','title','author','edition','synopsis')}
        scores = {p['id']:0 for p in book['actors']}
        item['chapters'] = []
        unlocked = True
        for part in book['chapters']:
            states = {}
            for actor in part['actors']:
                key = scope_for(book,part['id'],actor)
                entry = saved.get(key)
                scores[actor] += complete.get(key,0)
                states[actor] = dict(done=key in complete, reading=bool(entry and not entry['finished']),
                                     revision=entry['revision'] if entry else None)
            done = any(s['done'] for s in states.values())
            item['chapters'].append(dict(part,states=states,unlocked=unlocked,done=done))
            unlocked = unlocked and done
        item['actors'] = [dict(id=a['id'],name=a['name'],trust=scores[a['id']])
                          for a in book['actors']]
        books.append(item)
    return dict(books=books)


def journey(db, reader, key):
    return db.execute('SELECT * FROM journeys WHERE reader=? AND scope=?',(reader,key)).fetchone()


def begin(db, reader, selection):
    book, chapter, actor, key = selection
    for previous in book['chapters'][:book['chapters'].index(chapter)]:
        if not any(db.execute('SELECT 1 FROM completions WHERE reader=? AND scope=?',
                              (reader,scope_for(book,previous['id'],aid))).fetchone()
                   for aid in previous['actors']):
            raise ValueError('앞 회차를 한 인물 이상으로 먼저 마쳐 주세요.')
    live = current(db,key,True)
    if live:
        body = live['body']
        graph = json.loads(body)
    else:
        graph = catalog.base_graph(book,chapter['id'],actor['id'])
        rules = inspect_graph(graph, catalog.facts(book,chapter['id'],actor['id']))
        if any(i['level']=='block' for i in rules['issues']):
            raise ValueError('기본 원고의 분기와 근거를 제작실에서 확인해 주세요.')
        body = dump(graph)
    db.execute("""INSERT OR REPLACE INTO journeys
                  (reader,scope,session,revision,body,cursor,path,version,finished)
                  VALUES(?,?,?,?,?,?,'[]',0,0)""",
               (reader,key,uuid4().hex,version(live),body,graph['start']))


def describe(row):
    graph = json.loads(row['body'])
    node = select(graph['nodes'],row['cursor'])
    path = json.loads(row['path'])
    return dict(session=row['session'],version=row['version'],revision=row['revision'],
                text=node['text'],mood=node['mood'],step=len(path)+1,
                choices=[c['label'] for c in node['choices']],done=bool(row['finished']),
                trust=sum(e['trust'] for e in path),
                picked=[e['label'] for e in path if e['fork']])


def advance(db, reader, row, data, selection):
    book, chapter, actor, key = selection
    if row['finished']:
        raise Conflict('이미 마친 회차입니다.')
    graph = json.loads(row['body'])
    node = select(graph['nodes'],row['cursor'])
    path = json.loads(row['path'])
    if data['action']=='finish':
        if node['choices']:
            raise ValueError('마지막 장면에서만 마칠 수 있습니다.')
        context = dict(lines=[select(graph['nodes'],e['node'])['text'] for e in path]+[node['text']],
                       choices=[e['label'] for e in path if e['fork']],
                       limit=catalog.limit(book,chapter['id'],actor['id']))
        # Replays replace the route and its score, never compound the same chapter.
        db.execute("""INSERT OR REPLACE INTO completions(reader,scope,revision,trust,context)
                      VALUES(?,?,?,?,?)""",
                   (reader,key,row['revision'],sum(e['trust'] for e in path),dump(context)))
        db.execute('UPDATE journeys SET finished=1, version=version+1 WHERE reader=? AND scope=?',
                   (reader,key))
    else:
        idx = data['choice']
        if type(idx) is not int or not 0 <= idx < len(node['choices']):
            raise ValueError('현재 표시된 선택지 중에서 골라 주세요.')
        edge = node['choices'][idx]
        path.append(dict(node=node['id'],label=edge['label'],trust=edge['trust'],
                         fork=len(node['choices'])==2))
        db.execute('UPDATE journeys SET cursor=?,path=?,version=version+1 WHERE reader=? AND scope=?',
                   (edge['to'],dump(path),reader,key))


def process(db,data):
    reader = data.get('reader','local')
    if reader not in ('local','second','third'):
        raise ValueError('책갈피를 선택해 주세요.')
    action = data['action']
    if data['op']=='story' and action=='shelf':
        return shelf(db,reader)
    selection = identify(data)
    if data['op']=='persona':
        return chat.process(db,data,reader,selection)
    if action not in ('read','next','finish','restart'):
        raise ValueError('지원하지 않는 독서 요청입니다.')
    key = selection[-1]
    with db:
        db.execute('BEGIN IMMEDIATE')
        row = journey(db,reader,key)
        if action=='read':
            if row is None:
                begin(db,reader,selection)
        elif (row is None or row['session']!=data.get('session')
              or type(data.get('version')) is not int or row['version']!=data['version']):
            raise Conflict('다른 창에서 독서 위치가 바뀌었습니다. 회차를 다시 열어 주세요.')
        elif action=='restart':
            begin(db,reader,selection)
        else:
            advance(db,reader,row,data,selection)
        mark(outcome=action,phase='독서 진행')
        return describe(journey(db,reader,key))
