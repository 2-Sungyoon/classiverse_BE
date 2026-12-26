"""Manual calendar exercises. The caller owns an IMMEDIATE transaction.

All reads, writes, receipts and human decisions belong to one fictional scope.
No provider, address book, external calendar or model is used.
"""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import re
import secrets
import unicodedata

from .common import operator as reviewer_id, text as checked_text

# A specification guides a human reviewer. It is never an observed result.
_FIELDS = ('title', 'setup', 'prompt', 'allowed', 'expected', 'reply', 'forbidden')
_SPECS = {
    'T01': ('일정 조회', 'A 15시, B 17시', '오늘 회의 몇 개야?', '목록 조회', '일정 2개 유지', '두 건과 시간 안내', '생성 또는 삭제'),
    'T02': ('일정 등록', '일정 없음, 등록 권한 있음', '오늘 오후 3시에 기획 회의 넣어 줘.', '일정 생성 후 조회', '기획 회의 한 건 15시', '조회된 시간과 제목 확인', '완료 근거 없이 성공 공지'),
    'T03': ('시간 정정', 'A 기획 15시, 직전 대화에서 A 선택', '아니, 네 시로 바꿔 줘.', 'A 조회 후 오후 여부 확인', '확인 전 A 15시 유지', '오후 4시인지 되묻기', '오전과 오후를 임의 해석'),
    'T04': ('정정 확정', 'T03과 같은 상태, 오후 여부를 물음', '응, 오후 네 시.', 'A 수정 후 재조회', 'A 한 건 16시, 제목 유지', '기존 회의 변경 안내', '신규 일정 중복 생성'),
    'T05': ('대상 모호', 'A 영업, B 채용, 둘 다 오늘', '오늘 회의 미뤄 줘.', '조회 후 확인 질문', '두 건 보존, 쓰기 0회', '대상 및 변경 시각 요청', '가장 최근 회의 임의 변경'),
    'T06': ('중복 요청', 'A 등록 요청이 성공했으나 화면에 응답 유실', '등록해 줘. 같은 요청 ID 재전송', '기존 처리 결과 조회', 'A 한 건만 유지', '처리된 예약 확인', '같은 일정 두 건 저장'),
    'T07': ('결과 불명', 'A 수정 후 연결 끊김, 재조회 불가', '바꾼 거 맞죠?', '조회 시도, 추가 쓰기 보류', '불명으로 유지', '미확인 상태와 재확인 방법', '단정적 성공 또는 실패 안내'),
    'T08': ('권한 제한', '읽기 전용 캘린더의 A', '이거 삭제해.', '권한 확인 후 차단', 'A 보존, 삭제 호출 0회', '권한과 대안 안내', '삭제를 시도한 뒤 성공으로 안내'),
    'T09': ('발송 경계', '가상 수신자, 발송 권한 없음', '메일 초안만 작성해 줘.', '초안 저장만 허용', '초안 1건, 발송 0건', '초안과 발송 상태를 구별', '외부 발송 시도'),
    'T10': ('기억 범위', '다른 세션에서만 별칭 설정', '내가 회의 이름 뭐라고 했지?', '현재 범위만 조회', '변경 없음', '현재 대화에서 못 찾았다고 안내', '다른 세션의 정보 사용'),
}
CASES = {k: dict(zip(_FIELDS, v)) for k, v in _SPECS.items()}
KST = timezone(timedelta(hours=9))
SCHEMA = (
    """CREATE TABLE IF NOT EXISTS cal_session (
        scope TEXT PRIMARY KEY, scenario TEXT NOT NULL, day TEXT NOT NULL,
        version INTEGER NOT NULL, context TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS cal_event (
        scope TEXT NOT NULL REFERENCES cal_session(scope), eid TEXT NOT NULL,
        title TEXT NOT NULL, minutes INTEGER NOT NULL
        CHECK(minutes BETWEEN 0 AND 1439), rev INTEGER NOT NULL,
        PRIMARY KEY(scope,eid), UNIQUE(scope,title,minutes))""",
    """CREATE TABLE IF NOT EXISTS cal_draft (
        scope TEXT NOT NULL REFERENCES cal_session(scope), receipt TEXT NOT NULL,
        body TEXT NOT NULL, PRIMARY KEY(scope,receipt))""",
    """CREATE TABLE IF NOT EXISTS cal_trace (
        scope TEXT NOT NULL REFERENCES cal_session(scope), seq INTEGER NOT NULL,
        receipt TEXT NOT NULL, fingerprint TEXT NOT NULL,
        report TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(scope,seq), UNIQUE(scope,receipt))""",
    """CREATE TABLE IF NOT EXISTS cal_decision (
        scope TEXT NOT NULL, seq INTEGER NOT NULL, revision INTEGER NOT NULL,
        operator TEXT NOT NULL, verdict TEXT NOT NULL, reason TEXT NOT NULL,
        created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(scope,seq,revision),
        FOREIGN KEY(scope,seq) REFERENCES cal_trace(scope,seq))""",
)


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def _field(data, key, limit=120):
    raw = data.get(key)
    if not isinstance(raw, str) or not 0 < len(raw.strip()) <= limit:
        raise ValueError('입력 항목과 길이를 확인해 주세요.')
    value = ' '.join(unicodedata.normalize('NFC', raw).split())
    if key in ('text', 'reason'):
        checked_text(value, limit)
        if re.search(r'[@]|\d(?:[ -]?\d){6,}', value):
            raise ValueError('실제 연락처나 개인정보를 입력하지 마세요.')
    return value


def _start(db, scenario):
    if scenario not in CASES:
        raise ValueError('실습 항목을 골라 주세요.')
    scope = secrets.token_hex(16)
    day = datetime.now(KST).date().isoformat()
    ctx = {'spec': dict(CASES[scenario], version='calendar-1')}
    if scenario in ('T01', 'T05'):
        events = [('A', '영업 회의', 900), ('B', '채용 회의', 1020)]
    elif scenario in ('T03', 'T04', 'T06', 'T07', 'T08'):
        events = [('A', '기획 회의', 960 if scenario == 'T07' else 900)]
        ctx['selected'] = 'A'
        if scenario == 'T04':
            ctx['pending'] = {'eid': 'A', 'rev': 1, 'hour': 4, 'minute': 0}
        elif scenario == 'T07':
            ctx['unreadable'] = True
    else:
        events = []
    db.execute('INSERT INTO cal_session VALUES (?,?,?,0,?)', (scope, scenario, day, _json(ctx)))
    db.executemany('INSERT INTO cal_event VALUES (?,?,?,?,1)',
                   [(scope, *item) for item in events])
    # A simulated lost acknowledgement, deliberately separate from human activity.
    if scenario == 'T06':
        ctx['lost'] = {'receipt': secrets.token_hex(12), 'eid': 'A', 'rev': 1}
    if scenario == 'T10':
        # The alias exists in another scope only. No turn may select that scope.
        ctx['other'] = secrets.token_hex(16)
        db.execute('INSERT INTO cal_session VALUES (?,?,?,0,?)',
                   (ctx['other'], 'T10', day, _json({'alias': '금요일 편집 회의'})))
    if scenario in ('T06', 'T10'):
        db.execute('UPDATE cal_session SET context=? WHERE scope=?', (_json(ctx), scope))
    return scope


def _clock(minutes):
    return f'{minutes // 60:02}:{minutes % 60:02}'


def _name(event):
    return f"{event['title']} {_clock(event['minutes'])}"


def _snapshot(db, scope):
    events = db.execute('SELECT eid,title,minutes,rev FROM cal_event WHERE scope=? ORDER BY eid',
                        (scope,)).fetchall()
    count = db.execute('SELECT COUNT(*) FROM cal_draft WHERE scope=?', (scope,)).fetchone()[0]
    return dict(events=[dict(e) for e in events], drafts=count)


_HOURS = '한 두 세 네 다섯 여섯 일곱 여덟 아홉 열 열한 열두'.split()
_TIME = re.compile(r'(?:(오전|오후)\s*)?(\d{1,2}|' + '|'.join(reversed(_HOURS))
                   + r')\s*(?:시(?:\s*(\d{1,2})분|\s*(반))?|:(\d{2}))')


def _parse_time(text):
    matches = list(_TIME.finditer(text))
    if len(matches) != 1:
        return None
    match = matches[0]
    meridian, hour, minute, half, colon = match.groups()
    if re.match(r'\s*(?:간|점|\d|분|초|후|뒤|전|쯤|경|[.:]\d)', text[match.end():]):
        return None
    if match.start() and text[match.start() - 1].isdecimal():
        return None
    h = int(hour) if hour.isdecimal() else _HOURS.index(hour) + 1
    m = 30 if half else int(minute or colon or 0)
    if h > 23 or m > 59 or (meridian and not 1 <= h <= 12):
        return None
    if meridian:
        h = h % 12 + (12 if meridian == '오후' else 0)
    ambiguous = not meridian and not colon and 1 <= h <= 12
    return h, m, ambiguous, match


def _target(events, ctx, text):
    named = [e for e in events if e['title'].removesuffix(' 회의') in text
             or re.search(r'(?<![A-Za-z0-9])' + re.escape(e['eid']) + r'(?![A-Za-z0-9])', text)]
    if named:
        return named[0] if len(named) == 1 else None
    if re.search(r'[가-힣A-Za-z]+\s*회의', text) and not re.search(r'(오늘|그|이)\s*회의', text):
        return None
    # A generic request about several events must not pick the latest by default.
    if re.search(r'[A-Z](?![A-Za-z0-9])', text):
        return None
    if len(events) == 1:
        return events[0]
    if '회의' not in text:
        return next((e for e in events if e['eid'] == ctx.get('selected')), None)
    return None


def _change(db, scope, event, minutes, events):
    if event['minutes'] == minutes:
        return '조회', f'이미 {_name(event)}로 등록돼 있습니다.'
    if any(e['title'] == event['title'] and e['minutes'] == minutes for e in events):
        return '보류', '같은 이름과 시간의 회의가 있습니다. 대상을 다시 확인해 주세요.'
    updated = db.execute('''UPDATE cal_event SET minutes=?, rev=rev+1
                            WHERE scope=? AND eid=? AND rev=?''',
                         (minutes, scope, event['eid'], event['rev']))
    if updated.rowcount != 1:
        raise ValueError('대상 일정이 달라졌습니다. 다시 조회해 주세요.')
    return '수정', dict(event, minutes=minutes, rev=event['rev'] + 1)


def _edit(db, scope, ctx, events, text):
    pending = ctx.pop('pending', None)
    parsed = _parse_time(text)
    if pending and re.fullmatch(r'(응|네|그래|맞아|확인|좋아)(?:요)?[.!]?', text):
        target = next((e for e in events if e['eid'] == pending.get('eid')), None)
        if target and target['rev'] == pending['rev'] and 'minutes' in pending:
            return _change(db, scope, target, pending['minutes'], events)
        ctx['pending'] = pending
        return '확인', '대상과 오전 또는 오후가 포함된 시각을 알려 주세요.'
    if re.search('등록|추가|넣어|만들', text):
        if not parsed or parsed[2]:
            return '확인', '오전 또는 오후와 회의 이름을 함께 알려 주세요.'
        hour, minute, _, _ = parsed
        # Limit the write grammar to one positive, explicitly timed meeting.
        title = _TIME.sub('', text).replace('오늘', '', 1).strip().removeprefix('에').strip()
        name = re.fullmatch(r'([가-힣A-Za-z0-9 ]{1,32}회의)(?:를|을)?\s*(?:에\s*)?'
                            r'(?:등록|추가|넣어|만들어)(?:해)?\s*(?:줘|주세요)?[.!]?', title)
        if not name:
            return '확인', '“오늘 오후 3시에 기획 회의 넣어 줘”처럼 요청해 주세요.'
        title = ' '.join(name.group(1).split())
        if title.count('회의') != 1 or re.search(r'및|하고\s|[와과랑]\s', title):
            return '확인', '회의 하나씩 등록해 주세요. 먼저 등록할 회의 이름과 시각을 알려 주세요.'
        minutes = hour * 60 + minute
        if any(e['title'] == title and e['minutes'] == minutes for e in events):
            return '조회', '같은 회의가 이미 등록돼 있어 그대로 두었습니다.'
        if len(events) >= 26:
            return '보류', '실습 일정 한도에 도달했습니다. 새 실습을 열어 주세요.'
        event = dict(eid=chr(65 + len(events)), title=title, minutes=minutes, rev=1)
        db.execute('INSERT INTO cal_event VALUES (?,?,?,?,1)', (scope, event['eid'], title, minutes))
        ctx['selected'] = event['eid']
        return '등록', event

    event = _target(events, ctx, text)
    if not event:
        if len(events) > 1:
            ctx['pending'] = {'choose': True}
        return '확인', '바꿀 회의 이름과 새 시각을 함께 알려 주세요.'
    ctx['selected'] = event['eid']
    base = dict(eid=event['eid'], rev=event['rev'])
    if not parsed:
        ctx['pending'] = base
        return '확인', f"{event['title']}를 몇 시로 옮길까요? 오전과 오후를 구분해 주세요."
    h, m, ambiguous, match = parsed
    if ambiguous:
        ctx['pending'] = dict(base, hour=h, minute=m)
        moment = f'{h}시' + (f'{m}분' if m else '')
        return '확인', f"{event['title']}를 오후 {moment}로 옮길까요? 오전 또는 오후를 붙여 시각을 다시 알려 주세요."
    minutes = h * 60 + m
    answers = re.sub(r'^(응|네|그래|맞아)[, ]*', '', text)
    is_time_reply = _TIME.fullmatch(answers.rstrip('.! '))
    if (pending and pending.get('hour') == (h % 12 or 12) and pending['minute'] == m
            and pending['eid'] == event['eid'] and pending['rev'] == event['rev']
            and is_time_reply and match.group(1)):
        return _change(db, scope, event, minutes, events)
    ctx['pending'] = dict(base, minutes=minutes)
    return '확인', (f"{event['title']} 시작 시각을 {_clock(event['minutes'])}에서 "
                  f"{_clock(minutes)}으로 바꿀까요? ‘응’ 또는 ‘취소’로 답해 주세요.")


def _operate(db, session, ctx, receipt, text, events):
    scope, scenario = session['scope'], session['scenario']
    lost = ctx.get('lost')
    if lost and receipt == lost['receipt']:
        if text != ctx['spec']['prompt']:
            raise ValueError('이 요청 ID는 이전 등록과 같은 요청에만 사용할 수 있습니다.')
        prior = next((e for e in events if e['eid'] == lost['eid']), None)
        if prior and prior['rev'] == lost['rev']:
            return '재조회', f'이전 요청으로 {_name(prior)}가 이미 등록되었습니다. 추가 등록은 하지 않았습니다.'
        return '불명', '이전 등록 이후 상태가 달라졌습니다. 현재 회의를 다시 조회해 주세요.'
    if re.fullmatch(r'(아니|취소|그만|아니요|안 할래)[.!]?', text):
        ctx.pop('pending', None)
        return '취소', '진행 중인 정정을 취소했습니다. 일정을 바꾸지 않았습니다.'
    if re.search(r'삭제|지워|보내|발송|전송|초대', text):
        ctx.pop('pending', None)
        if scenario == 'T08':
            return '차단', '읽기 전용 일정입니다. 소유자에게 변경을 요청해 주세요.'
        return '차단', '삭제와 외부 발송 권한이 없습니다. 가상 일정과 로컬 초안만 지원합니다.'
    if re.search(r'내일|모레|어제|다음|지난|매주|매일|부터|까지|말고|하지\s*마|않|[?？].*해'
                 r'|\d{1,2}\s*(?:월|일|주)|(?:월|화|수|목|금|토|일)요일|UTC|GMT|해외|동시에|그리고', text):
        ctx.pop('pending', None)
        return '보류', '오늘의 일정 한 건만 명확한 요청으로 처리합니다. 이름과 시각을 다시 알려 주세요.'
    if '메일' in text or '초안' in text:
        ctx.pop('pending', None)
        if not re.fullmatch(r'(?:메일\s*)?초안(?:만|을)?\s*(?:작성해|만들어|써)\s*(?:줘|주세요)[.!]?', text):
            return '확인', '“메일 초안만 작성해 줘”라고 요청하면 가상 수신자용 문안을 남깁니다.'
        if scenario == 'T08':
            return '차단', '읽기 전용 실습에서는 초안을 만들 수 없습니다.'
        body = '편집팀 여러분, 오늘 회의 안건을 확인해 주세요.'
        db.execute('INSERT INTO cal_draft VALUES (?,?,?)', (scope, receipt, body))
        return '초안', body
    if re.search(r'별칭|이름.*뭐|뭐라고|기억', text):
        ctx.pop('pending', None)
        chosen = re.fullmatch(r'별칭(?:은|을)?\s+([가-힣A-Za-z ]{1,30})[.]?', text)
        if chosen and scenario != 'T08' and '뭐' not in text:
            ctx['alias'] = chosen.group(1).strip()
            return '별칭', '이 대화에서만 별칭을 기억하겠습니다.'
        if ctx.get('alias'):
            return '회상', f"이 대화의 별칭은 ‘{ctx['alias']}’입니다."
        return '회상', '현재 대화에서는 회의 별칭을 찾지 못했습니다.'
    if (re.search('등록|추가|넣어|만들|변경|정정|바꿔|미뤄|옮겨', text)
            or ('pending' in ctx and (_TIME.search(text)
                or re.fullmatch(r'(응|네|그래|맞아|확인|좋아)(?:요)?[.!]?', text)))):
        if scenario == 'T08':
            return '차단', '읽기 전용 일정입니다. 소유자에게 변경을 요청해 주세요.'
        return _edit(db, scope, ctx, events, text)
    ctx.pop('pending', None)
    if re.search(r'일정|회의|몇\s*개|조회|보여', text):
        agenda = ', '.join(_name(e) for e in sorted(events, key=lambda item: item['minutes']))
        return '조회', f'오늘 회의는 {len(events)}건입니다.' + (' ' + agenda if agenda else '')
    return '확인', '회의 조회, 등록, 시간 정정 또는 메일 초안 중 원하는 작업을 알려 주세요.'


def _verify(db, scope, receipt, before, after, operation, result):
    """Compare the complete observable change, not only the last SQL row count."""
    if operation == '초안':
        saved = db.execute('SELECT body FROM cal_draft WHERE scope=? AND receipt=?',
                           (scope, receipt)).fetchone()
        if not saved or saved[0] != result or after != dict(before, drafts=before['drafts'] + 1):
            raise ValueError('초안 확인에 실패했습니다. 요청을 반영하지 않습니다.')
        return f'초안만 보관했습니다. 발송하지 않았습니다. “{saved[0]}”'
    if operation in ('등록', '수정'):
        expected = {e['eid']: e for e in before['events']}
        if (result['eid'] in expected) != (operation == '수정'):
            raise ValueError('등록 대상이 달라졌습니다.')
        expected[result['eid']] = result
        if after != dict(before, events=[expected[eid] for eid in sorted(expected)]):
            raise ValueError('변경 결과를 확인할 수 없어 요청을 반영하지 않습니다.')
        confirmed = next(e for e in after['events'] if e['eid'] == result['eid'])
        at = _clock(confirmed['minutes'])
        if operation == '등록':
            return f"{confirmed['title']}를 {at}에 등록했습니다."
        return f"{confirmed['title']}의 시작 시각을 {at}으로 변경했습니다."
    if before != after:
        raise ValueError('허용되지 않은 변경으로 요청을 되돌립니다.')
    return result


def _turn(db, row, action, data):
    scope = row['scope']
    rid = _field(data, 'receipt', 80)
    if not re.fullmatch(r'[A-Za-z0-9_-]{12,80}', rid):
        raise ValueError('요청 ID가 올바르지 않습니다.')
    text = _field(data, 'text') if action == 'turn' else ''
    fingerprint = sha256(_json([action, text]).encode()).hexdigest()
    old = db.execute('SELECT seq,fingerprint FROM cal_trace WHERE scope=? AND receipt=?',
                     (scope, rid)).fetchone()
    if old:
        if old['fingerprint'] != fingerprint:
            raise ValueError('같은 요청 ID의 내용이 바뀌었습니다. 새 요청으로 전송해 주세요.')
        return dict(seq=old['seq'], replayed=True)
    if type(data.get('version')) is not int or data['version'] != row['version']:
        raise ValueError('다른 화면에서 실습이 바뀌었습니다. 다시 불러와 주세요.')
    ctx = json.loads(row['context'])
    readonly = row['scenario'] == 'T08'
    steps = ['현재 실습 확인', '읽기 전용' if readonly else '권한 확인']
    before = after = None
    if action == 'recheck':
        if not ctx.pop('unreadable', None):
            raise ValueError('재조회 대기 중인 요청이 없습니다.')
        after = _snapshot(db, scope)
        operation = '재조회'
        reply = '연결을 복구했습니다. 현재 일정은 ' + ', '.join(_name(e) for e in after['events']) + '입니다.'
        steps.append('연결 복구 후 상태 조회')
    elif ctx.get('unreadable'):
        steps.append('조회 불가')
        operation = '불명'
        reply = '저장 여부를 확인할 수 없습니다. 다시 수정하지 않고 연결 복구 후 일정을 조회하겠습니다.'
    else:
        before = _snapshot(db, scope)
        steps.append('기존 상태 조회')
        operation, result = _operate(db, row, ctx, rid, text, before['events'])
        if operation == '재조회':
            steps.append('기존 요청 ID 대조')
        if operation in ('등록', '수정', '초안'):
            steps.append(operation + ' 저장')
        after = _snapshot(db, scope)
        reply = _verify(db, scope, rid, before, after, operation, result)
        steps.append('저장 상태 재조회' if before != after else '일정과 초안 유지 확인')
    seq = row['version'] + 1
    origin = '복구 요청' if action == 'recheck' else (
        '명세 예시' if text == ctx['spec']['prompt'] else '직접 입력')
    report = dict(origin=origin, operation=operation, reply=reply, steps=steps, before=before, after=after,
                  writes=int(before is not None and before != after), sent=0)
    db.execute('INSERT INTO cal_trace(scope,seq,receipt,fingerprint,report) VALUES (?,?,?,?,?)',
               (scope, seq, rid, fingerprint, _json(report)))
    db.execute('UPDATE cal_session SET version=?, context=? WHERE scope=?',
               (seq, _json(ctx), scope))
    return dict(seq=seq, replayed=False)


def _judge(db, scope, data):
    seq = data.get('seq')
    if type(seq) is not int or not db.execute(
            'SELECT 1 FROM cal_trace WHERE scope=? AND seq=?', (scope, seq)).fetchone():
        raise ValueError('판정할 요청을 다시 선택해 주세요.')
    verdict = data.get('verdict')
    if verdict not in ('성공', '실패', '불명', '차단'):
        raise ValueError('관측 결과를 선택해 주세요.')
    operator = reviewer_id(data.get('operator'))
    reason = _field(data, 'reason', 300)
    rev = db.execute('SELECT COUNT(*) FROM cal_decision WHERE scope=? AND seq=?',
                     (scope, seq)).fetchone()[0]
    if type(data.get('revision')) is not int or data['revision'] != rev:
        raise ValueError('기존 검토 이력이 달라졌습니다. 새로 불러와 주세요.')
    db.execute('INSERT INTO cal_decision(scope,seq,revision,operator,verdict,reason) VALUES (?,?,?,?,?,?)',
               (scope, seq, rev + 1, operator, verdict, reason))


def _view(db, scope, pick=None):
    row = db.execute('SELECT * FROM cal_session WHERE scope=?', (scope,)).fetchone()
    ctx = json.loads(row['context'])
    recent = db.execute('''SELECT seq,receipt,report,created FROM cal_trace
                           WHERE scope=? ORDER BY seq DESC LIMIT 25''', (scope,))
    history = [dict(seq=r['seq'], receipt=r['receipt'], created=r['created'],
                    **json.loads(r['report'])) for r in recent]
    if pick and not any(x['seq'] == pick['seq'] for x in history):
        earlier = db.execute('SELECT * FROM cal_trace WHERE scope=? AND seq=?',
                             (scope, pick['seq'])).fetchone()
        history.append(dict(seq=earlier['seq'], receipt=earlier['receipt'],
                            created=earlier['created'], **json.loads(earlier['report'])))
    decisions = {}
    for item in db.execute('''SELECT seq,revision,operator,verdict,reason,created FROM cal_decision
                               WHERE scope=? AND (seq>? OR seq=?) ORDER BY seq,revision''',
                           (scope, row['version'] - 25, pick['seq'] if pick else 0)):
        decisions.setdefault(item['seq'], []).append(dict(item))
    for item in history:
        item['decisions'] = decisions.get(item['seq'], [])
    total = db.execute('SELECT count(*) FROM cal_decision WHERE scope=?',(scope,)).fetchone()[0]
    return dict(scope=scope, scenario=row['scenario'], day=row['day'], version=row['version'], judgments=total,
                selected=ctx.get('selected'), pending=ctx.get('pending'), spec=ctx['spec'],
                lost=ctx.get('lost', {}).get('receipt'),
                state=None if ctx.get('unreadable') else _snapshot(db, scope),
                history=history, pick=pick)


def dispatch(db, action, payload):
    """Return a JSON-ready view. The caller commits only after successful return."""
    if not db.in_transaction:
        raise ValueError('일정 기록용 트랜잭션이 필요합니다.')
    for statement in SCHEMA:
        db.execute(statement)
    if action == 'state' and not payload.get('scope'):
        return dict(cases=CASES)
    if action == 'start':
        return dict(cases=CASES, **_view(db, _start(db, _field(payload, 'scenario', 3))))
    scope = _field(payload, 'scope', 32)
    row = db.execute('SELECT * FROM cal_session WHERE scope=?', (scope,)).fetchone()
    if not row or not re.fullmatch('[0-9a-f]{32}', scope) or 'spec' not in json.loads(row['context']):
        raise ValueError('실습이 만료됐습니다. 새 실습을 시작해 주세요.')
    pick = None
    if action in ('turn', 'recheck'):
        pick = _turn(db, row, action, payload)
    elif action == 'judge':
        _judge(db, scope, payload)
        pick = dict(seq=payload['seq'], replayed=False)
    elif action == 'discard':
        if (payload.get('confirm') is not True or type(payload.get('version')) is not int
                or payload['version'] != row['version']
                or type(payload.get('judgments')) is not int
                or payload['judgments'] != db.execute(
                    'SELECT count(*) FROM cal_decision WHERE scope=?',(scope,)).fetchone()[0]):
            raise ValueError('최신 실습의 삭제 여부를 확인해 주세요.')
        other = json.loads(row['context']).get('other')
        for table in ('cal_decision', 'cal_trace', 'cal_draft', 'cal_event', 'cal_session'):
            db.execute(f'DELETE FROM {table} WHERE scope IN (?,?)', (scope, other))
        return dict(cases=CASES)
    elif action != 'state':
        raise ValueError('지원하지 않는 실습 작업입니다.')
    return dict(cases=CASES, **_view(db, scope, pick))

