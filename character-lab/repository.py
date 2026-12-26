"""Local reader journals and append-only editorial history for one edition."""
import json
import sqlite3
from hashlib import sha256
from threading import Lock
from uuid import uuid4

from book import BEATS
from branches import WHATIF, options, resolve
from scene_context import PACK, WORK, EDITION, scene_id

INIT = Lock()
READY = set()
SCHEMA = """
CREATE TABLE IF NOT EXISTS edits(
 id INTEGER PRIMARY KEY, scene TEXT, body TEXT, note TEXT, status TEXT,
 created TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS edits_by_scene ON edits(scene,status,id);
CREATE TABLE IF NOT EXISTS shelf(
 scope TEXT PRIMARY KEY, version INTEGER NOT NULL DEFAULT 0, opening TEXT
);
CREATE TABLE IF NOT EXISTS journal(
 scope TEXT, episode INTEGER, event TEXT NOT NULL, PRIMARY KEY(scope,episode)
);
CREATE TABLE IF NOT EXISTS turns(
 id INTEGER PRIMARY KEY, scope TEXT, actor INTEGER, episode INTEGER,
 q TEXT, answer TEXT, source TEXT, remember INTEGER
);
CREATE INDEX IF NOT EXISTS by_actor ON turns(scope,actor,episode,id);
CREATE TABLE IF NOT EXISTS draft_runs(
 id TEXT PRIMARY KEY, scene TEXT, base INTEGER, pack TEXT, original TEXT, report TEXT,
 created TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS previews(
 id TEXT PRIMARY KEY, scene TEXT, body TEXT, base INTEGER, pack TEXT, emphasis TEXT,
 run_id TEXT, report TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS decisions(
 edit_id INTEGER PRIMARY KEY, preview_id TEXT UNIQUE, prior INTEGER, pack TEXT,
 emphasis TEXT, run_id TEXT, report TEXT, stable_id TEXT
);
CREATE TABLE IF NOT EXISTS receipts(
 scope TEXT, request TEXT, fingerprint TEXT, response TEXT, PRIMARY KEY(scope,request)
);
CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY, value TEXT);
"""


class Conflict(ValueError):
    pass


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',',':'), sort_keys=True)


def scope_for(reader, alternate):
    return f'{WORK}/{EDITION}/{reader}/{int(alternate)}'


def connect(path):
    path.parent.mkdir(exist_ok=True)
    db = sqlite3.connect(path, timeout=4)
    db.row_factory = sqlite3.Row
    try:
        with INIT:
            if path not in READY:
                init(db,path)
                READY.add(path)
        return db
    except Exception:
        db.close()
        raise


def init(db, path):
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if 'metadata' in tables and db.execute("SELECT 1 FROM metadata WHERE key='journal_v1'").fetchone():
        return
    if tables & {'edits','books','readings','chat'}:
        backup = path.with_suffix('.before-journal.sqlite')
        if not backup.exists():
            copy = sqlite3.connect(backup)
            try:
                db.backup(copy)
            finally:
                copy.close()
    with db:
        db.executescript('BEGIN IMMEDIATE;\n' + SCHEMA)
        for alt in (0,1):
            scope = scope_for('local',alt)
            db.execute('INSERT OR IGNORE INTO shelf(scope) VALUES (?)',(scope,))
            if 'books' in tables:
                row = db.execute('SELECT path FROM books WHERE mode=?',(alt,)).fetchone()
                path_data = json.loads(row[0]) if row else []
                saved = {}
                if 'readings' in tables:
                    saved = {r[0]:json.loads(r[1]) for r in db.execute(
                        'SELECT episode,event FROM readings WHERE mode=?',(alt,))}
                for original in resolve(path_data,alt,{} if alt else approved(db)):
                    i = original['i']
                    event = saved.get(i,original)
                    event.setdefault('intro', opening(i,event['c'],alt))
                    event.setdefault('join', join_text(i,alt))
                    event['legacy'] = True
                    db.execute('INSERT INTO journal VALUES (?,?,?)',(scope,i,dump(event)))
            if 'chat' in tables:
                db.execute("""INSERT INTO turns(scope,actor,episode,q,answer,source,remember)
                              SELECT ?,actor,episode,q,answer,source,
                              CASE WHEN source IN ('기억 회상','경계 규칙','범위 안내') THEN 0 ELSE 1 END
                              FROM chat WHERE mode=? ORDER BY id""",(scope,alt))
        db.execute("INSERT INTO metadata VALUES ('journal_v1',?)",(PACK,))


def opening(i,c,alt):
    return WHATIF[i][c] if alt else BEATS[i].lines[c]


def join_text(i,alt):
    return '가상 장면을 덮고 다음 가능성으로 넘어갑니다.' if alt else BEATS[i].consequence


def approved(db):
    rows = db.execute("""SELECT scene,body FROM edits WHERE id IN
                         (SELECT MAX(id) FROM edits WHERE status='승인' GROUP BY scene)""")
    return {row['scene']:row['body'] for row in rows}


def head(db,key):
    row = db.execute("SELECT MAX(id) FROM edits WHERE scene=? AND status='승인'",(key,)).fetchone()
    return row[0] or 0


def check_base(db,key,data):
    if (type(data.get('baseRev')) is not int or data['baseRev'] != head(db,key)
            or data.get('pack') != PACK):
        raise Conflict('승인 원고 또는 장면 자료가 바뀌었습니다. 최신본을 비교해 주세요.')


def shelf(db,scope):
    row = db.execute('SELECT version,opening FROM shelf WHERE scope=?',(scope,)).fetchone()
    history = [json.loads(r[0]) for r in db.execute(
        'SELECT event FROM journal WHERE scope=? ORDER BY episode',(scope,))]
    return (row[0] if row else 0, json.loads(row[1]) if row and row[1] else {}, history)


def pin(db,scope,i,c,alt,opened):
    # Pin each character at first display. Other voices are still unopened.
    key = str(c)
    if key not in opened:
        edits = {} if alt else approved(db)
        lines = []
        for k, edge in enumerate(options(i,c,alt)):
            name = f'{i}-{c}-{k}'
            lines.append(dict(question=edge.question, reply=edits.get(name,edge.reply),
                              bridge=edge.bridge, mood=edge.mood, trust=edge.trust,
                              rev=0 if alt else head(db,name), id=scene_id(i,c,k)))
        opened[key] = dict(episode=i, intro=opening(i,c,alt), join=join_text(i,alt),
                           edges=lines, pack=PACK)
        db.execute("""INSERT INTO shelf(scope,opening) VALUES (?,?)
                      ON CONFLICT(scope) DO UPDATE SET opening=excluded.opening""",(scope,dump(opened)))
    return opened[key]


def messages(db,scope,c,i,alt,*,memory=False):
    # History from an earlier counterfactual can never become a premise here.
    condition = 'episode=?' if alt else 'episode<=?'
    if memory:
        condition += ' AND remember=1'
    limit = 3 if memory else 60
    rows = db.execute(f"""SELECT episode,q,answer,source FROM turns WHERE scope=?
                       AND actor=? AND {condition} ORDER BY id DESC LIMIT ?""",(scope,c,i,limit))
    return [dict(r) for r in rows][::-1]


def expect_version(db,scope,version):
    row = db.execute("SELECT version FROM shelf WHERE scope=?",(scope,)).fetchone()
    if type(version) is not int or version != (row[0] if row else 0):
        raise Conflict('다른 탭에서 독서 상태가 변경됐습니다. 다시 열어 주세요.')


def advance(db,scope,clear=False):
    db.execute('INSERT OR IGNORE INTO shelf(scope) VALUES (?)',(scope,))
    db.execute("""UPDATE shelf SET version=version+1,
                  opening=CASE WHEN ? THEN NULL ELSE opening END WHERE scope=?""",(clear,scope))


def reset(db,scope,reader,alt):
    for table in ('turns','journal','receipts'):
        db.execute(f'DELETE FROM {table} WHERE scope=?',(scope,))
    if reader == 'local':
        for table in ('books','readings','chat'):
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():
                db.execute(f'DELETE FROM {table} WHERE mode=?',(alt,))
    advance(db,scope,True)


def duplicate(db,scope,data):
    row = db.execute('SELECT fingerprint,response FROM receipts WHERE scope=? AND request=?',
                     (scope,data['requestId'])).fetchone()
    if row:
        if row[0] != sha256(dump(data).encode()).hexdigest():
            raise Conflict('이미 다른 내용으로 처리한 요청입니다.')
        return json.loads(row[1])


def receipt(db,scope,data,result):
    db.execute('INSERT INTO receipts VALUES (?,?,?,?)',
               (scope,data['requestId'],sha256(dump(data).encode()).hexdigest(),dump(result)))
    return result


def save_run(db,key,original,base,report):
    run = uuid4().hex
    db.execute('INSERT INTO draft_runs(id,scene,base,pack,original,report) VALUES (?,?,?,?,?,?)',
               (run,key,base,PACK,original,dump(report)))
    return run


def preview(db,key,body,base,emphasis,run,report):
    if run:
        row = db.execute('SELECT report FROM draft_runs WHERE id=? AND scene=? AND base=? AND pack=?',
                         (run,key,base,PACK)).fetchone()
        result = json.loads(row[0]) if row else {}
        if (result.get('status') != 'ready' or result.get('text') != body
                or result.get('emphasis') != emphasis):
            raise Conflict('후보가 바뀌었습니다. 직접 수정한 문장으로 다시 확인해 주세요.')
    token = uuid4().hex
    db.execute("DELETE FROM previews WHERE created < datetime('now','-1 day')")
    db.execute("""INSERT INTO previews(id,scene,body,base,pack,emphasis,run_id,report)
                  VALUES (?,?,?,?,?,?,?,?)""",(token,key,body,base,PACK,emphasis,run,dump(report)))
    return token


def decide(db,key,stable_id,data,body,report):
    check_base(db,key,data)
    row = db.execute("""SELECT * FROM previews WHERE id=? AND scene=? AND body=? AND base=?
                        AND pack=? AND created >= datetime('now','-1 day')""",
                     (data['previewId'],key,body,data['baseRev'],PACK)).fetchone()
    if not row or row['report'] != dump(report) or row['emphasis'] != data.get('emphasis','default'):
        raise Conflict('검토했던 문장이나 편집 기준이 바뀌었습니다. 다시 확인해 주세요.')
    if db.execute('SELECT 1 FROM decisions WHERE preview_id=?',(row['id'],)).fetchone():
        raise Conflict('이미 처리한 원고입니다.')
    note = data['note'].strip()
    if not 0 < len(note) <= 500 or data['status'] not in ('보류','승인'):
        raise ValueError('승인 정보')
    if data['status'] == '승인':
        if report['blocking'] or data.get('confirmed') is not True:
            raise ValueError('장면 확인 필요')
        if report['style']:
            if data.get('keepStyle') is not True:
                raise ValueError('어미 확인 필요')
            note = '[어미 유지 / ' + ', '.join(report['style']) + '] ' + note
    saved = db.execute('INSERT INTO edits(scene,body,note,status) VALUES (?,?,?,?)',
                       (key,body,note,data['status'])).lastrowid
    db.execute('INSERT INTO decisions VALUES (?,?,?,?,?,?,?,?)',
               (saved,row['id'],row['base'],PACK,row['emphasis'],row['run_id'],row['report'],stable_id))
    # Read back the persisted outcome before confirming approval or hold to the editor.
    current = head(db,key)
    expected = saved if data['status'] == '승인' else row['base']
    recorded = db.execute("""SELECT e.body,e.status,d.prior FROM edits e
                          JOIN decisions d ON e.id=d.edit_id WHERE e.id=? AND e.scene=?""",
                          (saved,key)).fetchone()
    if current != expected or not recorded or tuple(recorded) != (body,data['status'],row['base']):
        raise Conflict('저장한 원고와 요청이 달라 이번 변경을 취소합니다.')
    return dict(saved=True,revision=saved,prior=row['base'],current=current,status=data['status'])
