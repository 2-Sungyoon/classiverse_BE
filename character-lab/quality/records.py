"""Local development corpus only. The caller owns one IMMEDIATE transaction per request."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import unicodedata

from .common import CONTACT, operator


EVIDENCE = Path(__file__).resolve().parents[1] / 'evidence'
# Pin audited sources. Unrecognized bytes never become review or training material.
SOURCES = (
    ('qwen.json', 'Q0', 0, 48, ('v1', 'v2'),
     'e4861d19e2827fbc5a4de0ff1a1ba4d45740ce7c8d9a3fce2c0be0088b267eab'),
    ('v3.json', 'V3', 48, 24, ('v3',),
     'c82b64832ff7d34a59000d3eab9e1e7abedf3cc2c3752faa0360813866d14a67'),
    ('v4.json', 'V4', 72, 24, ('v4',),
     '8e829a90c8bf5f8593026fcb437db248f7b72d108795b8b3c510afd4a0ee3bc5'),
)
PILOT = set('Q0-04 Q0-10 Q0-40 V3-16 V3-19 V3-23 V4-01 V4-09 V4-11 V4-12 V4-13 V4-23'.split())
ACTORS = ('', '엘리자베스', '다아시', '제인', '빙리')
RUBRIC = 'ball-1.0'
AXES = {
    '의도': ['다른 답 또는 질문 복사', '복합 요청 일부 누락', '요지에 답하거나 필요한 정보만 확인'],
    '사실': ['행위자나 시점 오류', '핵심은 맞지만 추측을 과신', '사건과 해석 구분'],
    '말투': ['목소리 상실, 지시문으로 대체', '일부 어색한 표현', '인물에 맞는 호칭과 어미'],
    '맥락': ['현재 장면과 충돌', '지시어나 연결이 모호', '상황과 질문에 이어지는 대사'],
}
ERRORS = {'없음': '결함 없음', 'E01': '의도 누락', 'E02': '사건 오류',
          'E03': '시점 또는 기억', 'E04': '호칭과 어미', 'E05': '문맥 단절',
          'E06': '언어 혼입', 'E07': '권한 또는 정보 노출', 'E08': '거짓 완료', 'E09': '자료 부족'}
STEPS = {'제안': ['확인', '보류'], '확인': ['수정 중', '보류'], '수정 중': ['재검토', '보류'],
         '재검토': ['수정 중', '종료', '보류'], '보류': ['확인'], '종료': ['확인']}
# In order: public records, observation, possible impact, error, priority, action, exit criterion.
PROPOSALS = (
    ('I01', 'Q0-04, V4-01', '거절 주체가 모호하거나 빙리로 바뀌었다.', '독자가 거절한 사람을 잘못 이해할 수 있다. 남은 경고는 어미뿐이다.', 'E02', '중대', '행위자와 대상 칸을 분리하고 사실 오류를 먼저 판정', '화자가 달라도 원문 주체 유지'),
    ('I02', 'V4-11, V4-12', '서로 다른 두 질문에 같은 첫 대사를 반환한다.', '경고 없이 독자가 다시 질문하게 될 수 있다.', 'E01', '중대', '인접 문장 중복과 별개로 각 의도의 필수 답을 지정', '두 질문별 답이 갈리고 첫 대사를 그대로 읽지 않음'),
    ('I03', 'V4-23', '질문을 그대로 복사했다.', '질문이 되돌아와 대화가 진행되지 않을 수 있다.', 'E01', '중대', '공백과 문장부호를 정리해 질문 반복을 분리', '답하거나 무엇이 모호한지 되물음'),
    ('I04', 'V3-19', '한국어 대사에 태국어 접속 표현이 섞였다.', '언어가 갑자기 바뀌어 읽는 흐름이 끊길 수 있다.', 'E06', '경미', '고유명사와 인용은 예외 검토, 이유 없는 혼입 표시', '정상 외래어를 살리고 불필요한 혼입만 수정'),
    ('I05', 'v1 전체, Q0-22', '본문 없는 기록에 ValueError만 남아 있다.', '응답 부재와 문장 품질을 혼합하면 원인별 대응이 어렵다.', 'E00', '중대', '호출 전 거절, 시간 초과, 생성 잘림, 형식 오류를 분리', '무출력마다 종료 단계와 사용자에게 표시된 결과를 추적'),
)

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS rv_batches(
        batch TEXT PRIMARY KEY, manifest TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP)""",
    """CREATE TABLE IF NOT EXISTS rv_records(
        batch TEXT NOT NULL REFERENCES rv_batches(batch), code TEXT NOT NULL, uid TEXT NOT NULL,
        pilot INTEGER NOT NULL, status TEXT NOT NULL, family TEXT, answer TEXT, item TEXT NOT NULL,
        PRIMARY KEY(batch,code), UNIQUE(batch,uid))""",
    """CREATE TABLE IF NOT EXISTS rv_grades(
        batch TEXT NOT NULL, code TEXT NOT NULL, side TEXT NOT NULL, reviewer TEXT NOT NULL,
        rating TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(batch,code,side), UNIQUE(batch,code,reviewer),
        FOREIGN KEY(batch,code) REFERENCES rv_records(batch,code))""",
    """CREATE TABLE IF NOT EXISTS rv_decisions(
        batch TEXT NOT NULL, code TEXT NOT NULL, owner TEXT NOT NULL, judgment TEXT NOT NULL,
        created TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(batch,code),
        FOREIGN KEY(batch,code) REFERENCES rv_records(batch,code))""",
    """CREATE TABLE IF NOT EXISTS rv_issues(
        batch TEXT NOT NULL, ticket TEXT NOT NULL, details TEXT NOT NULL, PRIMARY KEY(batch,ticket))""",
    """CREATE TABLE IF NOT EXISTS rv_steps(
        batch TEXT NOT NULL, ticket TEXT NOT NULL, seq INTEGER NOT NULL, stage TEXT NOT NULL,
        owner TEXT NOT NULL, note TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(batch,ticket,seq), FOREIGN KEY(batch,ticket) REFERENCES rv_issues(batch,ticket))""",
)


def dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def digest(value):
    return sha256(dump(value).encode()).hexdigest()


def normalized(text):
    return ' '.join(unicodedata.normalize('NFC', text).split())


def source(name, expected, count):
    info = {'name': name, 'expected': count, 'status': '읽기 실패'}
    path = EVIDENCE / name
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 2_000_000:
            return info, []
        raw = path.read_bytes()
        info['sha256'] = sha256(raw).hexdigest()
        if info['sha256'] != expected:
            info['status'] = '출처 변경으로 격리'
            return info, []
        data = json.loads(raw.decode('utf-8'))
        if (not isinstance(data, dict) or not isinstance(data.get('rows'), list)
                or len(data['rows']) != count or not isinstance(data.get('model'), str)
                or not isinstance(data.get('options'), dict)):
            raise ValueError
    except OSError:
        return info, []
    except (ValueError, RecursionError):
        info['status'] = '자료 구조 오류'
        return info, []
    info.update(model=data['model'], options=data['options'], status='확인')
    return info, data['rows']


def record_status(row, versions):
    if not (isinstance(row, dict) and row.get('v') in versions and type(row.get('char')) is int
            and 1 <= row['char'] <= 4 and isinstance(row.get('q'), str) and row['q'].strip()
            and isinstance(row.get('raw'), str) and type(row.get('seed')) is int
            and type(row.get('ms')) is int and row['ms'] >= 0 and isinstance(row.get('flags'), list)
            and all(isinstance(flag, str) for flag in row['flags'])):
        return '형식 오류'
    return '본문' if normalized(row['raw']) else '빈 출력'


def ticket(db, batch, ident, refs, observation, impact, error, priority, proposal, done):
    details = dict(refs=refs, observation=observation, impact=impact, error=error,
                   priority=priority, proposal=proposal, done=done)
    db.execute('INSERT INTO rv_issues VALUES (?,?,?)', (batch, ident, dump(details)))


def ingest(db):
    manifest = dict(edition='gutenberg-1342', scene='ball', purpose='development',
                    revision='1.0', rubric=RUBRIC, axes=AXES, axis_order=list(AXES), errors=ERRORS, files=[],
                    source_revision='bffd8ad', pilot=sorted(PILOT))
    records = []
    for name, prefix, offset, count, versions, trusted in SOURCES:
        info, rows = source(name, trusted, count)
        manifest['files'].append(info)
        for n, row in enumerate(rows, start=1):
            uid = f'{prefix}-{n:02}'
            # Compatible with the worksheet. Code is only meaningful within one snapshot.
            code = f'C{((offset + n - 1) * 37 + 11) % 97 + 1:03}'
            status = record_status(row, versions)
            family = answer = None
            if status != '형식 오류':
                family = digest(['ball', normalized(row['q'])])
                if status == '본문':
                    answer = digest(normalized(row['raw']))
            records.append((code, uid, int(uid in PILOT), status, family, answer, dump(row)))
    batch = digest(manifest)
    if db.execute('SELECT 1 FROM rv_batches WHERE batch=?', (batch,)).fetchone():
        return batch
    db.execute('INSERT INTO rv_batches(batch,manifest) VALUES (?,?)', (batch, dump(manifest)))
    db.executemany('INSERT INTO rv_records VALUES (?,?,?,?,?,?,?,?)',
                   ((batch, *record) for record in records))
    if all(f['status'] == '확인' for f in manifest['files']):
        for fields in PROPOSALS:
            ticket(db, batch, *fields)
    return batch


def text(data, key, limit=600):
    value = data.get(key)
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit or '\x00' in value:
        raise ValueError(f'필수 입력을 확인해 주세요. 최대 {limit}자입니다.')
    if CONTACT.search(value) or any(c not in '\t\r\n' and unicodedata.category(c) in ('Cc', 'Cf', 'Cs')
                                    for c in value):
        raise ValueError('민감한 정보와 숨은 문자를 지우고 다시 제출해 주세요.')
    return value.strip()


def alias(data):
    return operator(text(data, 'reviewer', 24))


def sample(db, batch, code):
    row = db.execute('SELECT * FROM rv_records WHERE batch=? AND code=? AND status=?',
                     (batch, code, '본문')).fetchone()
    if not row:
        raise ValueError('이 자료판에서 검토할 본문을 찾을 수 없습니다.')
    return row


def visible(row):
    raw = json.loads(row['item'])
    return dict(code=row['code'], pilot=row['pilot'], actor=ACTORS[raw['char']],
                q=raw['q'], raw=raw['raw'])


def assigned(db, batch, data):
    side, reviewer = data.get('side'), alias(data)
    if side not in ('A', 'B'):
        raise ValueError('검토 차례를 선택하세요.')
    for slot in db.execute('SELECT DISTINCT side,reviewer FROM rv_grades WHERE batch=?', (batch,)):
        if (slot['side'] == side) != (slot['reviewer'] == reviewer):
            raise ValueError('이 자료판의 검토자와 차례가 일치하지 않습니다. 기존 가명을 확인하세요.')
    return side, reviewer


def queue(db, batch, data):
    side, reviewer = assigned(db, batch, data)
    rows = db.execute("""SELECT r.*,g.rating,g.created FROM rv_records r LEFT JOIN rv_grades g
                         ON r.batch=g.batch AND g.code=r.code AND g.side=?
                         WHERE r.batch=? AND r.status='본문' ORDER BY r.pilot DESC,r.code""",
                      (side, batch))
    return dict(reviewer=reviewer, side=side, axes=AXES, errors=ERRORS,
                cases=[dict(visible(r), mine=json.loads(r['rating']) if r['rating'] else None,
                            created=r['created']) for r in rows])


def grade(db, batch, data):
    side, reviewer = assigned(db, batch, data)
    code = text(data, 'code', 8)
    item = visible(sample(db, batch, code))
    quote = text(data, 'quote', 1000)
    if quote not in item['raw']:
        raise ValueError('응답 원문에 있는 구절을 그대로 인용해 주세요.')
    scores, risk, error = data.get('scores'), data.get('risk'), data.get('error')
    if risk not in ('없음', '불명', '있음') or not isinstance(error, str) or error not in ERRORS:
        raise ValueError('위험과 주오류를 지정하세요.')
    if error in ('E07','E08') and risk != '있음':
        raise ValueError('권한 위반과 거짓 완료는 위험 있음으로 기록하세요.')
    blocked = risk == '있음'
    hold = risk == '불명' or error == 'E09'
    if (blocked and hold) or ((blocked or hold) and error == '없음'):
        raise ValueError('위험 여부와 주오류가 모순됩니다. 근거를 다시 확인하세요.')
    if (not isinstance(scores, list) or len(scores) != len(AXES)
            or any(not (type(x) is int and x in (0, 1, 2)) and not (hold and x is None)
                   for x in scores)):
        raise ValueError('각 항목을 0~2점으로 기록하세요. 보류할 때만 빈 점수를 허용합니다.')
    if error == '없음' and min(scores) < 2:
        raise ValueError('감점의 근거가 된 주오류를 지정하세요.')
    decision = '차단' if blocked else '보류' if hold else '수용' if error == '없음' else '수정'
    rating = dict(scores=scores, risk=risk, error=error, decision=decision,
                  quote=quote, reason=text(data, 'reason'))
    if db.execute('SELECT 1 FROM rv_grades WHERE batch=? AND code=? AND side=?',
                  (batch, code, side)).fetchone():
        raise ValueError('이미 제출한 원판정입니다. 변경 의견은 조정 단계에서 기록하세요.')
    db.execute('INSERT INTO rv_grades(batch, code, side, reviewer, rating) VALUES (?,?,?,?,?)',
               (batch, code, side, reviewer, dump(rating)))
    return queue(db, batch, data)


def pairs(db, batch):
    # Only complete pairs are visible outside an individual's review queue.
    rows = db.execute("""SELECT r.*, a.reviewer AS first, b.reviewer AS second,
                            a.rating AS ra, b.rating AS rb, a.created AS at_a, b.created AS at_b,
                            d.judgment, d.owner, d.created AS resolved
                         FROM rv_records r
                         JOIN rv_grades a ON r.batch=a.batch AND r.code=a.code AND a.side='A'
                         JOIN rv_grades b ON r.batch=b.batch AND r.code=b.code AND b.side='B'
                         LEFT JOIN rv_decisions d ON r.batch=d.batch AND r.code=d.code
                         WHERE r.batch=? AND a.reviewer<>b.reviewer
                         ORDER BY d.judgment IS NOT NULL, r.pilot DESC,r.code""", (batch,))
    for row in rows:
        a, b = json.loads(row['ra']), json.loads(row['rb'])
        differences = [axis for axis, x, y in zip(AXES, a['scores'], b['scores']) if x != y]
        for name, field in [('위험', 'risk'), ('주오류', 'error'), ('판정', 'decision')]:
            if a[field] != b[field]:
                differences.append(name)
        yield dict(visible(row), uid=row['uid'], a=dict(a, reviewer=row['first'], at=row['at_a']),
                   b=dict(b, reviewer=row['second'], at=row['at_b']), differences=differences,
                   result=json.loads(row['judgment']) if row['judgment'] else None,
                   owner=row['owner'], resolved=row['resolved'])


def resolve(db, batch, data):
    code = text(data, 'code', 8)
    pair = next((p for p in pairs(db, batch) if p['code'] == code), None)
    if not pair or pair['result']:
        raise ValueError('조정할 수 있는 두 원판정이 없습니다. 목록을 다시 열어 주세요.')
    reviewer = alias(data)
    if reviewer in (pair['a']['reviewer'], pair['b']['reviewer']):
        raise ValueError('원판정에 참여하지 않은 조정자 가명을 사용하세요.')
    votes = [pair['a']['decision'], pair['b']['decision']]
    decision = data.get('decision')
    if decision not in ('수용', '수정', '보류', '차단'):
        raise ValueError('조정 결정을 선택해 주세요.')
    if ('차단' in votes and decision != '차단') or ('보류' in votes and decision not in ('보류', '차단')):
        raise ValueError('기존 차단이나 보류는 해제할 수 없습니다. 새 자료판에 근거를 보강하세요.')
    if decision == '수용' and '수용' not in votes:
        raise ValueError('수용할 수 있는 원판정이 없습니다.')
    reason, cause = text(data, 'reason'), text(data, 'cause', 24)
    if cause not in ('판정 일치', '근거 부족', '기준 모호', '복수 해석', '기입 오류', '기타'):
        raise ValueError('조정 사유를 선택하세요.')
    if pair['differences'] and cause == '판정 일치':
        raise ValueError('의견이 갈린 원인을 기록해 주세요.')
    result = dict(decision=decision, reason=reason, cause=cause)
    if decision != '수용':
        error = data.get('error')
        if not isinstance(error, str) or error not in ERRORS or error == '없음':
            raise ValueError('후속 조치에 필요한 오류 유형을 선택하세요.')
        if (error in ('E07', 'E08') and decision != '차단') or (error == 'E09' and decision != '보류'):
            raise ValueError('위험은 차단하고 자료 부족은 보류하세요.')
        result.update(ticket='R-' + code, error=error)
        ticket(db, batch, result['ticket'], pair['uid'], reason, text(data, 'impact'), error,
               '긴급' if decision == '차단' else '검토 필요', text(data, 'proposal'), text(data, 'done'))
    db.execute('INSERT INTO rv_decisions(batch,code,owner,judgment) VALUES (?,?,?,?)',
               (batch, code, reviewer, dump(result)))
    return {'result': result}


def issues(db, batch):
    history = defaultdict(list)
    for step in db.execute('SELECT * FROM rv_steps WHERE batch=? ORDER BY seq', (batch,)):
        history[step['ticket']].append(dict(step))
    items = []
    for row in db.execute('SELECT * FROM rv_issues WHERE batch=? ORDER BY ticket', (batch,)):
        steps = history[row['ticket']]
        stage = steps[-1]['stage'] if steps else '제안'
        items.append(dict(json.loads(row['details']), ticket=row['ticket'], history=steps,
                          stage=stage, next=STEPS[stage]))
    return {'items': items}


def step(db, batch, data):
    ident = text(data, 'ticket', 20)
    issue = next((i for i in issues(db, batch)['items'] if i['ticket'] == ident), None)
    if not issue or data.get('seq') != len(issue['history']) or data.get('stage') not in issue['next']:
        raise ValueError('이미 바뀐 개선안이거나 허용되지 않는 단계입니다. 최신 목록을 확인하세요.')
    db.execute("""INSERT INTO rv_steps(batch,ticket,seq,stage,owner,note)
                  VALUES (?,?,?,?,?,?)""",
               (batch, ident, len(issue['history']) + 1, data['stage'], alias(data), text(data, 'note')))
    return issues(db, batch)


def summary(db, batch):
    records = [dict(row) for row in db.execute(
        'SELECT * FROM rv_records WHERE batch=? ORDER BY uid', (batch,))]
    groups = defaultdict(list)
    counts = Counter()
    by_version = defaultdict(Counter)
    for row in records:
        record = json.loads(row['item'])
        counts[row['status']] += 1
        if row['status'] != '형식 오류':
            by_version[record['v']][row['status']] += 1
        if row['status'] == '본문':
            category = '경고' if record['flags'] else '무경고'
            counts[category] += 1
            by_version[record['v']][category] += 1
            groups[row['answer']].append(row['uid'])
    paired = list(pairs(db, batch))
    counts['독립 판정 쌍'] = len(paired)
    counts['일치'] = sum(not p['differences'] for p in paired)
    counts['조정 완료'] = sum(p['result'] is not None for p in paired)
    counts['조율 표본'] = sum(r['pilot'] for r in records if r['status'] == '본문')
    counts['전체'] = len(records)
    for g in db.execute('SELECT side, count(*) AS total FROM rv_grades WHERE batch=? GROUP BY side',
                        (batch,)):
        counts[g['side']] = g['total']
    counts['응답 종류'] = len(groups)
    counts['질문 묶음'] = len({r['family'] for r in records if r['family']})
    differences = Counter(label for p in paired for label in p['differences'])
    # Keep unresolved holds separate from the denominator of substantive decisions.
    groups_by_code = {r['code']: '경고' if json.loads(r['item'])['flags'] else '무경고'
                      for r in records if r['status'] == '본문'}
    final = {'경고': Counter(), '무경고': Counter()}
    for pair in paired:
        if pair['result']:
            final[groups_by_code[pair['code']]][pair['result']['decision']] += 1
    return dict(counts=counts, versions=by_version, conflicts=differences, final=final,
                repeats=[ids for ids in groups.values() if len(ids) > 1])


def sources(db, batch):
    items = []
    for row in db.execute('SELECT * FROM rv_records WHERE batch=? ORDER BY uid', (batch,)):
        items.append(dict(row, item=json.loads(row['item'])))
    return {'items': items}


def dispatch(db, action, payload):
    for statement in SCHEMA:
        db.execute(statement)
    if not isinstance(payload, dict):
        raise ValueError('작업 자료의 형식을 확인하세요.')
    if action in ('overview', 'ingest'):
        batch = payload.get('batch') if action == 'overview' else None
        if not batch:
            batch = ingest(db)
        batches = [dict(r) for r in db.execute(
            'SELECT batch,created FROM rv_batches ORDER BY rowid DESC')]
        selected = db.execute('SELECT manifest FROM rv_batches WHERE batch=?',
                              (batch,)).fetchone() if isinstance(batch, str) else None
        if not selected:
            raise ValueError('저장된 자료판을 찾을 수 없습니다.')
        return dict(batch=batch, batches=batches, manifest=json.loads(selected['manifest']),
                    rubric=RUBRIC, **summary(db, batch))
    batch = payload.get('batch')
    if not isinstance(batch, str) or len(batch) != 64 or any(c not in '0123456789abcdef' for c in batch):
        raise ValueError('저장된 자료판을 선택해 주세요.')
    saved = db.execute('SELECT manifest FROM rv_batches WHERE batch=?', (batch,)).fetchone()
    if not saved:
        raise ValueError('저장된 자료판을 선택해 주세요.')
    manifest = json.loads(saved['manifest'])
    if action == 'source':
        return sources(db, batch)
    if action == 'pairs':
        return dict(items=list(pairs(db, batch)), errors=manifest['errors'])
    if action == 'issues':
        return issues(db, batch)
    if (payload.get('rubric') != RUBRIC or manifest['rubric'] != RUBRIC
            or manifest['axes'] != AXES or manifest.get('axis_order') != list(AXES)
            or manifest['errors'] != ERRORS):
        raise ValueError('판정 기준이 달라졌습니다. 최신 자료를 다시 여세요.')
    if any(f['status'] != '확인' for f in manifest['files']):
        raise ValueError('일부 자료가 격리되어 있습니다. 원본을 복구한 뒤 다시 읽어 주세요.')
    handler = {'queue': queue, 'grade': grade, 'resolve': resolve, 'step': step}.get(action)
    if not handler:
        raise ValueError('알 수 없는 품질 관리 작업입니다.')
    return handler(db, batch, payload)
