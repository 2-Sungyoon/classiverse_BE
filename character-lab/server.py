"""Local workbench. Only the request thread owns its SQLite connection."""
import json
import os
import re
import sqlite3
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import repository as repo
from production import store
from quality import api as quality_api
from quality.operations import mark, observe
from agent import Turn, answer
from book import BEATS, CAST, CONTEXT, END, QUESTIONS
from branches import options, export, graph, validate
from dialogue import ROOT, MODEL, generate, make_prompt
from draft_workflow import draft_line
from editor import inspect_line, korean, ADVICE, STYLE
from model_jobs import execute, cancel, Unavailable, InFlight
from scene_context import PACK, WORK, EDITION, ACTORS, brief, scene_id

HOST = '127.0.0.1'
PORT = int(os.getenv('CLASSIVERSE_PORT', '8765'))
DB = ROOT/('private/test.sqlite' if os.getenv('LAB_TEST') else 'private/reader.sqlite')
STORY_DB = DB.with_name('stories-test.sqlite' if os.getenv('LAB_TEST') else 'stories.sqlite')
FILES = {'/':'reader.html','/chat':'reader.html','/production':'production.html','/lab':'index.html','/studio.js':'studio.js','/main.js':'main.js','/style.css':'style.css'}
FILES.update({'/'+name:name for name in (
    'reader.js','reader.css','production.js','production.css')})
ARTFILES = {f'/art/{path.name}':path for path in (ROOT/'web'/'art').iterdir()
            if path.is_file() and path.suffix in ('.mp4','.png','.woff2')}
QUALITY_DB = DB.with_name('quality-test.sqlite' if os.getenv('LAB_TEST') else 'quality.sqlite')
FILES.update({'/quality':'quality.html', **{'/'+f:f for f in (
    'quality.css','quality.js','quality_ui.js','korean_view.js','calendar_view.js','reviews_view.js')}})
TITLES = ['메리턴의 불빛','두 남자의 인사','런던에서 온 편지','닫힌 문','봄을 지난 산책']
ART = [dict(id=i,actor=i,key=k,work=WORK,first=0,moods=['중립','미소','긴장'])
       for i,k in enumerate(ACTORS)]


def asset_ok(asset,c,i,mood):
    return (asset.get('actor') == c and asset.get('key') == ART[c]['key']
            and asset.get('work') == WORK and asset.get('first',99) <= i
            and mood in asset.get('moods',[]))


def expression(c,i,mood):
    if mood in ('긴장','걱정','불안','머쓱함','난처함','경계','망설임','충격','분노','실망'):
        face = '긴장'
    elif mood in ('설렘','유쾌','수줍음','기쁨','행복','안도'):
        face = '미소'
    else:
        face = '중립'
    return face if asset_ok(ART[c],c,i,face) else '중립'


def connect():
    return repo.connect(DB)


def require(ok):
    if not ok:
        raise ValueError('입력값을 확인해 주세요.')


def position(data,alt):
    i,c,k = data['i'], data.get('c',1), data.get('k',0)
    require(type(i) is int and 0 <= i < len(BEATS))
    require(type(k) is int and 0 <= k < len(options(i,c,alt)))
    return i,c,k


def read_state(db,scope,c,alt,landed=False):
    version, opened, history = repo.shelf(db,scope)
    done = len(history) == len(BEATS)
    i = min(len(history),len(BEATS)-1)
    b = BEATS[i]
    last = history[-1] if history else None
    own = [r for r in history if r['c']==c and (not alt or r['i']==i)]
    snapshot = {} if done or landed else repo.pin(db,scope,i,c,alt,opened)
    mood = '중립' if alt else b.private[c]
    return dict(version=version,path=[[r['c'],r['k']] for r in history],history=history,
                episode=i,actor=c,titles=TITLES,actors=[p.name for p in CAST],
                title=b.title,chapter=b.chapters,line=snapshot.get('intro',''),
                location=b.alt if alt else TITLES[i],moves=[e['question'] for e in snapshot.get('edges',[])],
                ending=('상상한 이야기는 이 책갈피에만 남습니다.' if alt else END) if done else '',
                role=CAST[c].voice,seen=b.alt if alt else b.seen[c],context='' if alt else CONTEXT[i][c],
                last=last,own=own,chat=repo.messages(db,scope,c,i,alt),art=ART[c],face=expression(c,i,mood))


def pick(db,scope,i,c,k,alt,snapshot,history):
    edge = snapshot['edges'][k]
    flags = set(korean(i,c,edge['question'],edge['reply'],snapshot['intro'],edge['bridge'])) - STYLE - ADVICE
    if flags:
        raise repo.Conflict('이 선택의 대사 검토가 필요합니다. 다른 선택을 이용해 주세요.')
    previous = [] if alt else [event for event in history if event['c']==c]
    total = sum(event['trust'] for event in previous) + edge['trust']
    recall = ''
    if previous:
        q = previous[-1]['question'].rstrip('.!?')
        recall = (f'네가 전에 “{q}” 하던 게 생각나.', f'전에 “{q}” 하신 말씀도 기억합니다.',
                  f'언젠가 “{q}” 하셨지요.', f'맞다, 그때 “{q}” 하셨죠!')[c]
    event = dict(**edge,i=i,c=c,k=k,intro=snapshot['intro'],join=snapshot['join'],
                 pack=snapshot['pack'],face=expression(c,i,edge['mood']),total=total,recall=recall,
                 confide=BEATS[i].private[c] if not alt and total>=3 else '')
    db.execute('INSERT INTO journal VALUES (?,?,?)',(scope,i,repo.dump(event)))
    repo.advance(db,scope,True)


def reader_action(db,data,scope,reader,alt,c):
    op = data['op']
    with db:
        db.execute('BEGIN IMMEDIATE')
        cached = repo.duplicate(db,scope,data)
        if cached is not None:
            mark(outcome='기존 결과 반환')
            return cached
        repo.expect_version(db,scope,data.get('version'))
        if op == 'reset':
            repo.reset(db,scope,reader,alt)
            return repo.receipt(db,scope,data,dict(saved=True))
        i,c,k = position(data,alt)
        version, opened, history = repo.shelf(db,scope)
        require(i == len(history) and data['path'] == [[r['c'],r['k']] for r in history])
        snapshot = opened.get(str(c))
        require(snapshot and snapshot['episode']==i)
        mark(pack=snapshot['pack'],phase='장면 선택' if op == 'pick' else '대화 분류')
        if op == 'pick':
            pick(db,scope,i,c,k,alt,snapshot,history)
            mark(outcome='장면 진행')
            return repo.receipt(db,scope,data,read_state(db,scope,c,alt,landed=True))
        q = data['q'].strip()
        require(0 < len(q) <= 240 and '<|' not in q and '|>' not in q)
        memory = repo.messages(db,scope,c,i,alt,memory=True)
        turn = Turn.from_history(i,c,q,bool(alt),snapshot['intro'],history,memory)
        pinned = {f'{i}-{c}-{j}':e['reply'] for j,e in enumerate(snapshot['edges']) if e['rev']}

    # The worker does not receive the database. A pick or reset may win this race.
    def provider(prompt,question,seed):
        def complete():
            return generate(prompt,question,seed,conversation=turn.conversation(),tokens=128)
        result,_ = execute(data['requestId'],12,complete)
        return result

    result = answer(turn,pinned,data.get('live') is True,provider=provider,opened=snapshot['edges'])
    with db:
        db.execute('BEGIN IMMEDIATE')
        cached = repo.duplicate(db,scope,data)
        if cached is not None:
            mark(outcome='기존 결과 반환')
            return cached
        repo.expect_version(db,scope,version)
        mark(outcome=result['source'] if result['text'] and not result['source'].endswith(' 초안')
             else '생성 대사' if result['text'] else '응답 보류')
        if result['text']:
            remember = (result['source'] not in ('기억 회상','경계 규칙','범위 안내','확인 질문')
                        and not result['trace'].get('partial'))
            db.execute("""INSERT INTO turns(scope,actor,episode,q,answer,source,remember)
                          VALUES (?,?,?,?,?,?,?)""",(scope,c,i,q,result['text'],result['source'],remember))
            repo.advance(db,scope)
        return repo.receipt(db,scope,data,result)


def studio(db,i,c,k,emphasis):
    key = f'{i}-{c}-{k}'
    edges = options(i,c)
    edits = repo.approved(db)
    body = edits.get(key,edges[k].reply)
    records = [dict(r) for r in db.execute("""SELECT e.*,d.prior,d.pack,d.emphasis,d.run_id
               FROM edits e LEFT JOIN decisions d ON e.id=d.edit_id
               WHERE e.scene=? ORDER BY e.id DESC""",(key,))]
    runs = [dict(id=r[0],base=r[1],created=r[2],original=r[3],report=json.loads(r[4]))
            for r in db.execute("""SELECT id,base,created,original,report FROM draft_runs
                                WHERE scene=? ORDER BY rowid DESC LIMIT 8""",(key,))]
    return dict(cast=[asdict(x) for x in CAST],beats=[asdict(x) for x in BEATS],questions=QUESTIONS,
                neighbors=[edits.get(f'{i}-{c}-{j}',edge.reply) for j,edge in enumerate(edges)],
                scene=key,options=[asdict(e) for e in edges],body=body,baseRev=repo.head(db,key),
                pack=PACK,brief=brief(i,c,k,emphasis),records=records,runs=runs,
                review=inspect_line(i,c,k,body,edits),graph=graph(c),count=validate(graph(c)),
                art=ART[c],asset=asset_ok(ART[c],c,i,'중립'),face=expression(c,i,edges[k].mood),
                prompts=[make_prompt(i,c,edges[k].question,v) for v in ('v1','v2','v3','v4')])


def editorial(db,data):
    i,c,k = position(data,False)
    op, key = data['op'], f'{i}-{c}-{k}'
    scope = f'{WORK}/{EDITION}/edit'
    emphasis = data.get('emphasis','default')
    with db:
        db.execute('BEGIN IMMEDIATE' if op in ('edit','preview') else 'BEGIN')
        if op == 'studio':
            return studio(db,i,c,k,emphasis)
        if op == 'report':
            row = db.execute("""SELECT r.report FROM draft_runs r
                                JOIN decisions d ON d.run_id=r.id
                                WHERE d.edit_id=? AND r.scene=?""",(data['editId'],key)).fetchone()
            require(row is not None)
            return json.loads(row[0])
        if op == 'export':
            return export(i,c,repo.approved(db))
        if op in ('edit','draft'):
            cached = repo.duplicate(db,scope,data)
            if cached is not None:
                mark(outcome='기존 결과 반환')
                return cached
        repo.check_base(db,key,data)
        brief(i,c,k,emphasis)
        body = data['body'].strip()
        require(0 < len(body) <= 200 and '<|' not in body and '|>' not in body)
        edits = repo.approved(db)
        report = inspect_line(i,c,k,body,edits)
        if op == 'preview':
            token = repo.preview(db,key,body,data['baseRev'],emphasis,data.get('runId'),report)
            return dict(**report,previewId=token)
        if op == 'edit':
            validate(graph(c))
            result = repo.decide(db,key,scene_id(i,c,k),data,body,report)
            mark(phase='저장 결과 대조',outcome=result['status'])
            return repo.receipt(db,scope,data,result)

    # Never keep a SQLite transaction open during inference.
    try:
        out, job = execute(data['requestId'],90,lambda: draft_line(i,c,k,edits,body,emphasis))
        out.update(digest=job.digest,calls=job.calls)
    except Unavailable as exc:
        out = dict(source=str(exc),model=MODEL,status='hold',attempts=[],goal='',text='',
                   pack=PACK,emphasis=emphasis)
    with db:
        db.execute('BEGIN IMMEDIATE')
        cached = repo.duplicate(db,scope,data)
        if cached is not None:
            mark(outcome='기존 결과 반환')
            return cached
        repo.check_base(db,key,data)
        out['runId'] = repo.save_run(db,key,body,data['baseRev'],out)
        mark(outcome='후보 전달' if out['status']=='ready' else '원고 보류')
        return repo.receipt(db,scope,data,out)


def process(db,data):
    op = data.get('op','state')
    c = data.get('c',1)
    require(type(c) is int and 0 <= c < len(CAST))
    alt = int(data.get('alt') is True)
    reader = data.get('reader','local')
    require(isinstance(reader,str) and re.fullmatch('[a-zA-Z0-9_-]{1,48}',reader))
    scope = repo.scope_for(reader,alt)
    if op in ('edit','chat','pick','reset','draft','cancel'):
        require(re.fullmatch('[a-zA-Z0-9_-]{12,80}',data['requestId']))
    if op == 'cancel':
        return dict(cancelled=cancel(data['requestId']))
    if op == 'results':
        rows = [r for f in ('qwen','v3','v4') for r in json.loads((ROOT/f'evidence/{f}.json').read_text())['rows']]
        return dict(rows=rows,model='qwen3:4b')
    if op == 'state':
        with db:
            db.execute('BEGIN IMMEDIATE')
            return read_state(db,scope,c,alt)
    if op in ('pick','chat','reset'):
        return reader_action(db,data,scope,reader,alt,c)
    require(op in ('studio','draft','preview','edit','export','report') and not alt)
    return editorial(db,data)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # 요청 주소, 쿼리, 사용자 입력을 기본 HTTP 로그에 쓰지 않는다.
        pass

    def end_headers(self):
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        super().end_headers()

    def send(self,status,content,mime='application/json'):
        buf=content if isinstance(content,bytes) else json.dumps(content,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Content-Length',str(len(buf)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(buf)

    def media(self,f):
        # iOS Safari probes MP4 byte ranges before inline playback.
        size = f.stat().st_size
        start, end = 0, size-1
        partial = self.headers.get('Range')
        if partial:
            match = re.fullmatch(r'bytes=(\d*)-(\d*)',partial)
            if not match or not any(match.groups()) or len(partial)>52:
                return self.send(416,{})
            low, high = match.groups()
            if low:
                start = int(low)
                end = min(end,int(high)) if high else end
            else:
                start = max(0,size-int(high))
            if not 0 <= start <= end:
                self.send_response(416)
                self.send_header('Content-Range', f'bytes */{size}')
                self.end_headers()
                return
        self.send_response(206 if partial else 200)
        if partial:
            self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
        self.send_header('Accept-Ranges','bytes')
        self.send_header('Content-Type',{'.png':'image/png','.mp4':'video/mp4','.woff2':'font/woff2'}[f.suffix])
        self.send_header('Content-Length',str(end-start+1))
        self.send_header('Cache-Control','private, max-age=3600')
        self.end_headers()
        with f.open('rb') as stream:
            stream.seek(start)
            self.wfile.write(stream.read(end-start+1))

    def do_GET(self):
        path=self.path.split('?')[0]
        if path in ARTFILES:
            return self.media(ARTFILES[path])
        if path not in FILES:
            return self.send(404,{})
        f=ROOT/'web'/FILES[path]
        self.send(200,f.read_bytes(),{'.html':'text/html','.css':'text/css','.js':'text/javascript'}[f.suffix])

    def do_POST(self):
        if self.path!='/api' or self.headers.get('Content-Type')!='application/json' or self.headers.get('Host') not in (f'{HOST}:{PORT}',f'localhost:{PORT}') or self.headers.get('Origin',f'http://{HOST}:{PORT}') not in (f'http://{HOST}:{PORT}',f'http://localhost:{PORT}'):
            return self.send(403,{})
        try:
            n=int(self.headers.get('Content-Length',0))
            if n > 8*1024*1024:
                return self.send(413,dict(error='업로드 크기를 확인해 주세요.'))
            require(n > 0)
            data=json.loads(self.rfile.read(n))
            require(isinstance(data,dict))
            if data.get('op') in ('story','persona','production'):
                require(isinstance(data.get('action'),str))
                require(isinstance(data.get('requestId'),str)
                        and re.fullmatch('[a-zA-Z0-9_-]{12,80}',data['requestId']))
                if data['op']!='production' or data['action']!='ingest':
                    if n > 192*1024:
                        return self.send(413,dict(error='요청 크기를 확인해 주세요.'))
                action = {'next':'pick','ask':'chat','generate':'draft','review':'draft',
                          'branch':'draft','regenerate':'draft','approve':'edit'}.get(data['action'])
                try:
                    with observe(QUALITY_DB,action,'chapter-v1'):
                        payload=store.process(STORY_DB,data)
                        if isinstance(payload,dict) and payload.get('notice'):
                            mark(outcome='응답 보류')
                        elif isinstance(payload,dict) and (payload.get('review') or {}).get('status')=='hold':
                            mark(outcome='검토 보류')
                        else:
                            mark(outcome='처리 완료')
                    return self.send(200,payload)
                except (repo.Conflict, InFlight):
                    raise
                except Unavailable as exc:
                    return self.send(503,dict(error=str(exc)))
                except ValueError as exc:
                    return self.send(400,dict(error=str(exc)))
            require(n < 16384)
            if data.get('op') == 'quality':
                return self.send(200,quality_api.process(QUALITY_DB,data))
            db=connect()
            try:
                with observe(QUALITY_DB,data.get('op'),PACK):
                    reply=process(db,data)
                self.send(200,reply)
            finally:
                db.close()
        except quality_api.InvalidRequest as exc:
            self.send(400,dict(error=str(exc)))
        except (repo.Conflict, InFlight) as exc:
            self.send(409,dict(error=str(exc),conflict=True))
        except sqlite3.Error:
            self.send(503,dict(error='저장소를 열 수 없습니다. 입력을 유지하고 다시 시도해 주세요.'))
        except (KeyError,ValueError,TypeError,AttributeError,IndexError,RecursionError):
            self.send(400,dict(error='경로 또는 입력값을 확인해 주세요.'))



if __name__=='__main__':
    print(f'http://{HOST}:{PORT}',flush=True)
    ThreadingHTTPServer((HOST,PORT),Handler).serve_forever()
