"""Content-free service counters and opt-in, locally expiring observation notes."""
from collections import defaultdict
from contextlib import closing, contextmanager
from contextvars import ContextVar
from math import ceil
import sqlite3
from time import monotonic
from uuid import uuid4

from .common import text

ACTIVE = ContextVar('request_metrics', default=None)
TASKS = [["U01","첫 사용자","다아시에게 한 줄 더 묻고 같은 장면에 머물러 보세요.","진도 유지, 대화를 이어갈 수 있음","버튼으로 사건을 잘못 넘기는가","입력창과 선택지 사이의 안내 수정"],
         ["U02","재방문 독자","편집 전 저장한 책갈피를 열고 새 책갈피와 같은 장면을 비교해 보세요.","이전 원고와 새 원고를 구분","어느 버전인지 이해하는가","책갈피에 승인 시점 표시"],
         ["U03","편집자","말끝을 흐린 대사에 경고가 뜨면, 의도를 남기고 반영해 보세요.","사유가 남고 기존 장면은 보존","경고와 차단을 혼동하는가","예외 허용 문구와 차단 안내 분리"],
         ["U04","일정 사용자","두 회의 중 하나를 옮기고 실제로 바뀌었는지 확인해 보세요.","선택한 일정만 변경, 확인 안내","성공 안내를 어디까지 신뢰하는가","완료 메시지에 대상과 시간 명시"]]
TELEMETRY = """CREATE TABLE IF NOT EXISTS qo_events (
    id TEXT PRIMARY KEY, action TEXT NOT NULL, outcome TEXT NOT NULL, phase TEXT,
    elapsed INTEGER, queue INTEGER, generation INTEGER, calls INTEGER, pack TEXT,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"""


def mark(**fields):
    details = ACTIVE.get()
    if details is not None:
        details.update(fields)


def write_event(path, event):
    # Independent commit. Losing telemetry must not roll back a successful edit or read.
    try:
        with closing(sqlite3.connect(path, timeout=0.05)) as db, db:
            db.execute(TELEMETRY)
            db.execute("""INSERT INTO qo_events(id,action,outcome,phase,elapsed,queue,generation,calls,pack)
                       VALUES (:id,:action,:outcome,:phase,:elapsed,:queue,:generation,:calls,:pack)""",event)
            db.execute("""DELETE FROM qo_events WHERE created < datetime('now','-30 days')
                       OR rowid <= (SELECT max(rowid) FROM qo_events)-5000""")
    except sqlite3.Error:
        return


@contextmanager
def observe(path, action, pack):
    if action not in ('chat','draft','pick','edit'):
        yield
        return
    start = monotonic()
    info = dict(id=uuid4().hex, action=action, outcome='처리 중단', phase='입력',
                pack=pack, queue=None, generation=None, calls=0)
    token = ACTIVE.set(info)
    try:
        yield
    except sqlite3.Error:
        info.update(outcome='저장소 오류')
        raise
    except ValueError:
        info.update(outcome='거절 또는 충돌')
        raise
    finally:
        ACTIVE.reset(token)
        info.update(elapsed=round(1000*(monotonic()-start)))
        write_event(path, info)


def stats(db):
    db.execute(TELEMETRY)
    db.execute("DELETE FROM qo_events WHERE created < datetime('now','-30 days')")
    events = [dict(r) for r in db.execute('SELECT * FROM qo_events ORDER BY rowid DESC')]
    groups = defaultdict(list)
    for r in events:
        # Duplicate receipts have no new model run.
        if r['outcome'] != '기존 결과 반환':
            groups[(r['action'],r['pack'])].append(r['elapsed'])
    totals = []
    for (action,pack), elapsed in groups.items():
        elapsed.sort()
        n = len(elapsed)
        totals.append(dict(action=action, pack=pack, count=n,
                           median=(elapsed[(n-1)//2]+elapsed[n//2])/2, p95=elapsed[ceil(.95*n)-1]))
    return dict(totals=totals, recent=events[:50])


def dispatch(db, action, payload):
    db.execute("""CREATE TABLE IF NOT EXISTS qo_notes (
        id TEXT PRIMARY KEY, code TEXT NOT NULL, task TEXT NOT NULL, help TEXT NOT NULL,
        outcome TEXT NOT NULL, repeats INTEGER NOT NULL, observed TEXT NOT NULL,
        hypothesis TEXT NOT NULL, expires TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    db.execute("DELETE FROM qo_notes WHERE expires<=CURRENT_TIMESTAMP")
    if action == 'observe':
        aid, outcome, task = (payload.get(k) for k in ('help','outcome','task'))
        count, days = payload.get('repeats'), payload.get('days')
        if (payload.get('consent') is not True or task not in [t[0] for t in TASKS]
                or aid not in ('없음','힌트','개입') or outcome not in ('완수','중단','오완료')
                or type(count) is not int or not 0 <= count <= 100
                or type(days) is not int or not 1 <= days <= 30):
            raise ValueError('기록 동의, 과제, 도움, 완수 여부와 보존 일수를 확인하세요.')
        db.execute("""INSERT INTO qo_notes(id,code,task,help,outcome,repeats,observed,hypothesis,expires)
                      VALUES (?,?,?,?,?,?,?,?,datetime('now',?))""",
                   (uuid4().hex,'U-'+uuid4().hex[:8],task,aid,outcome,count,
                    text(payload.get('observed'),400),text(payload.get('hypothesis'),400),f'+{days} days'))
    elif action == 'delete':
        if payload.get('confirm') is not True:
            raise ValueError('관찰 기록 삭제 여부를 확인하세요.')
        db.execute('DELETE FROM qo_notes WHERE id=?',(text(payload.get('id'),32),))
    elif action != 'list':
        raise ValueError('운영 기록 작업을 확인하세요.')
    notes = [dict(r) for r in db.execute('SELECT * FROM qo_notes ORDER BY rowid DESC')]
    return dict(tasks=TASKS,notes=notes,**stats(db))

