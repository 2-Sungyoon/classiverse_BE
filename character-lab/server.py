"""Single-reader local workbench. No Spring configuration or personal files served."""
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import BoundedSemaphore
from editor import *
from agent import Turn, answer
from draft_workflow import draft_line

HOST='127.0.0.1'
PORT=int(os.getenv('CLASSIVERSE_PORT', '8765'))
DB=ROOT/('private/test.sqlite' if os.getenv('LAB_TEST') else 'private/reader.sqlite')
LOCK=BoundedSemaphore(1)
FILES={'/':'index.html','/main.js':'main.js','/style.css':'style.css'}
TITLES=['메리턴의 불빛','두 남자의 인사','런던에서 온 편지','닫힌 문','봄을 지난 산책']
# Original vector cameos are drawn in the client. Metadata locks the speaker and era.
ART=[dict(id=i,actor=i,key=k,first=0,moods=['중립','미소','긴장']) for i,k in enumerate(['liz','darcy','jane','bingley'])]


def asset_ok(asset,c,i,mood):
    return asset.get('actor')==c and asset.get('key')==ART[c]['key'] and asset.get('first',99)<=i and mood in asset.get('moods',[])


def connect():
    DB.parent.mkdir(exist_ok=True)
    db=sqlite3.connect(DB)
    db.row_factory=sqlite3.Row
    db.executescript("""
    CREATE TABLE IF NOT EXISTS edits(id INTEGER PRIMARY KEY, scene TEXT, body TEXT, note TEXT, status TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS chat(id INTEGER PRIMARY KEY, mode INT, actor INT, episode INT, q TEXT, answer TEXT, source TEXT);
    CREATE TABLE IF NOT EXISTS books(mode INT PRIMARY KEY, path TEXT);
    CREATE TABLE IF NOT EXISTS readings(
        mode INT, episode INT, event TEXT NOT NULL, PRIMARY KEY(mode, episode)
    );
    """)
    # Legacy saves contain indices only. Freeze their current text once,
    # before any subsequent approval, even if the editor opens first.
    with db:
        for saved in db.execute("SELECT mode, path FROM books"):
            mode, path = saved['mode'], json.loads(saved['path'])
            if path and not readings(db, mode):
                for event in resolve(path, mode, {} if mode else approved(db)):
                    remember(db, mode, event)
    return db


def readings(db, mode):
    rows = db.execute("SELECT event FROM readings WHERE mode=? ORDER BY episode", (mode,))
    return [json.loads(row[0]) for row in rows]


def remember(db, mode, event):
    db.execute("INSERT INTO readings VALUES (?,?,?)",
               (mode, event["i"], json.dumps(event, ensure_ascii=False)))


def approved(db):
    return {r['scene']:r['body'] for r in db.execute("SELECT * FROM edits WHERE status='승인' ORDER BY id")}


def require(test):
    if not test:
        raise ValueError('잘못된 요청입니다. 현재 장면을 다시 확인해 주세요.')


def process(db,data):
    op=data.get('op','state')
    alt=int(data.get('alt') is True)
    c=data.get('c',1)
    require(type(c)==int and 0<=c<4)
    edits=approved(db)
    row=db.execute('SELECT path FROM books WHERE mode=?',(alt,)).fetchone()
    path=json.loads(row[0]) if row else []
    if op=='reset':
        path=[]
        db.execute('DELETE FROM chat WHERE mode=?',(alt,))
        db.execute('DELETE FROM readings WHERE mode=?',(alt,))
    if op=='pick':
        require(data.get('path')==path and len(path)<5)
        path.append([c,data['k']])
        event = resolve(path, alt, {} if alt else edits)[-1]
        remember(db, alt, event)
    if op in ('pick','reset'):
        db.execute('INSERT OR REPLACE INTO books VALUES (?,?)',(alt,json.dumps(path)))
    history=readings(db,alt)
    require(path == [[event['c'],event['k']] for event in history])
    i=min(4,len(path)) if op in ('state','pick','reset') else data.get('i',min(4,len(path)))
    require(type(i)==int and 0<=i<5)
    k=0 if op=='pick' else data.get('k',0)
    require(type(k)==int and 0<=k<len(options(i,c,alt)))
    b=BEATS[i]
    e=options(i,c,alt)[k]
    key=f'{i}-{c}-{k}'
    prior=WHATIF[i][c] if alt else b.lines[c]
    past=[r for r in history if r['c']==c and r['i']<=i]
    chat=[dict(r) for r in db.execute('SELECT episode,q,answer,source FROM chat WHERE mode=? AND actor=? AND episode<=? ORDER BY id',(alt,c,i))]
    if op=='chat':
        require(i==len(path) and data['path']==path)
        q=data['q'].strip()
        require(0<len(q)<=240 and '<|' not in q and '|>' not in q)
        turn = Turn.from_history(i, c, q, bool(alt), prior, past, chat)
        result = answer(turn, edits, data.get('live') is True)
        if result['text']:
            db.execute('INSERT INTO chat(mode,actor,episode,q,answer,source) VALUES(?,?,?,?,?,?)',
                       (alt,c,i,q,result['text'],result['source']))
        return result
    if op in ('studio','draft','preview','edit','export'):
        require(not alt)
    if op=='draft':
        original = data.get('body', edits.get(key, e.reply)).strip()
        require(0 < len(original) <= 200 and '<|' not in original and '|>' not in original)
        return draft_line(i, c, k, edits, original)
    if op in ('preview','edit'):
        body = data['body'].strip()
        require(len(body) <= 200)
        report = inspect_line(i, c, k, body, edits)
        if op == 'preview':
            return report
        note,status=data['note'].strip(),data['status']
        require(0<len(body)<=200 and 0<len(note)<=500 and status in ('승인','보류'))
        if status == '승인':
            validate(graph(c))
            if data.get('base', edits.get(key,e.reply)) != edits.get(key,e.reply):
                return dict(error='승인본이 변경됐습니다. 편집실을 다시 열어 비교해 주세요.')
            if report['blocking']:
                return dict(error='보류만 가능 — '+', '.join(report['blocking']))
            if report['style']:
                if data.get('keepStyle') is not True:
                    return dict(error='어미를 유지할지 확인하고 검토 이유를 적어 주세요.')
                note = '[어미 유지 / ' + ', '.join(report['style']) + '] ' + note
        db.execute('INSERT INTO edits(scene,body,note,status) VALUES (?,?,?,?)',(key,body,note,status))
        return dict(saved=True)
    if op=='export':
        require(not alt)
        return export(i,c,edits)
    if op=='results':
        rows=[r for f in ('qwen','v3','v4') for r in json.loads((ROOT/f'evidence/{f}.json').read_text())['rows']]
        return dict(rows=rows,model='qwen3:4b')
    if op=='studio':
        return dict(cast=[asdict(x) for x in CAST],beats=[asdict(x) for x in BEATS],questions=QUESTIONS,
                    scene=key,options=[asdict(a) for a in options(i,c)],body=edits.get(key,e.reply),
                    review=inspect_line(i,c,k,edits.get(key,e.reply),edits),graph=graph(c),count=validate(graph(c)),
                    art=ART[c],asset=asset_ok(ART[c],c,i,'중립'),
                    prompts=[make_prompt(i,c,e.question,v) for v in ('v1','v2','v3','v4')],
                    records=[dict(r) for r in db.execute('SELECT * FROM edits WHERE scene=? ORDER BY id DESC',(key,))])
    require(op in ('state','reset','pick'))
    i=min(len(path),4)
    b=BEATS[i]
    own=[r for r in history if r['c']==c]
    last=history[-1] if history else None
    if last:
        li=last['i']
        last['join']=('가상 장면을 덮고 다음 가능성으로 넘어갑니다.' if alt else BEATS[li].consequence)
        last['intro']=WHATIF[li][last['c']] if alt else BEATS[li].lines[last['c']]
    return dict(path=path,history=history,episode=i,titles=TITLES,actor=c,actors=[p.name for p in CAST],
                title=b.title,chapter=b.chapters,line=WHATIF[i][c] if alt else b.lines[c],
                location=b.alt if alt else TITLES[i],moves=[e.question for e in options(i,c,alt)],
                ending=('상상한 이야기는 이 책갈피에만 남습니다.' if alt else END) if len(path)==5 else '',
                context=CONTEXT[i][c] if not alt else '',role=CAST[c].voice,seen=b.alt if alt else b.seen[c],last=last,own=own,chat=chat,art=ART[c])


class Handler(BaseHTTPRequestHandler):
    def send(self,status,content,mime='application/json'):
        buf=content if isinstance(content,bytes) else json.dumps(content,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Content-Length',str(len(buf)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(buf)

    def do_GET(self):
        path=self.path.split('?')[0]
        if path not in FILES:
            return self.send(404,{})
        f=ROOT/'web'/FILES[path]
        self.send(200,f.read_bytes(),{'.html':'text/html','.css':'text/css','.js':'text/javascript'}[f.suffix])

    def do_POST(self):
        if self.path!='/api' or self.headers.get('Content-Type')!='application/json' or self.headers.get('Host') not in (f'{HOST}:{PORT}',f'localhost:{PORT}') or self.headers.get('Origin',f'http://{HOST}:{PORT}') not in (f'http://{HOST}:{PORT}',f'http://localhost:{PORT}'):
            return self.send(403,{})
        if not LOCK.acquire(False):
            return self.send(409,dict(error='로컬 모델 작업 중입니다.'))
        try:
            n=int(self.headers.get('Content-Length',0))
            require(0<n<16384)
            data=json.loads(self.rfile.read(n))
            require(isinstance(data,dict))
            db=connect()
            try:
                with db:
                    reply=process(db,data)
                self.send(200,reply)
            finally:
                db.close()
        except (KeyError,ValueError,TypeError,AttributeError,IndexError):
            self.send(400,dict(error='경로 또는 입력값을 확인해 주세요.'))
        finally:
            LOCK.release()


if __name__=='__main__':
    print(f'http://{HOST}:{PORT}',flush=True)
    ThreadingHTTPServer((HOST,PORT),Handler).serve_forever()
