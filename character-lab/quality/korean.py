"""Versioned Korean contrast pairs. Raw text and comparison keys never share a column."""
import json
import re
import unicodedata
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from .common import compact, operator, text
from .records import SOURCES, source

FIELDS = ('speaker', 'focus', 'context', 'question', 'meaning', 'response', 'avoid', 'source')
LIMITS = (32, 48, 300, 240, 240, 240, 240, 200)
RUBRIC = 'ko-1'


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def digest(value):
    return sha256(encode(value).encode()).hexdigest()


def bootstrap(db):
    db.execute("""CREATE TABLE IF NOT EXISTS ko_pairs (
        family TEXT PRIMARY KEY, purpose TEXT NOT NULL CHECK(purpose IN ('개발','학습 후보','평가 보류')),
        created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    db.execute("""CREATE TABLE IF NOT EXISTS ko_versions (
        uid TEXT NOT NULL, rev INTEGER NOT NULL, family TEXT NOT NULL REFERENCES ko_pairs,
        doc TEXT NOT NULL, writer TEXT NOT NULL, note TEXT NOT NULL, fingerprint TEXT NOT NULL,
        created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(uid,rev))""")
    db.execute("""CREATE TABLE IF NOT EXISTS ko_decisions (
        uid TEXT, rev INTEGER, verdict TEXT NOT NULL, inspector TEXT NOT NULL,
        note TEXT NOT NULL, verified INTEGER NOT NULL, rubric TEXT NOT NULL,
        created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(uid,rev),
        FOREIGN KEY(uid,rev) REFERENCES ko_versions(uid,rev))""")
    db.execute("""CREATE TABLE IF NOT EXISTS ko_batches (
        digest TEXT PRIMARY KEY, manifest TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    for item in json.loads(Path(__file__).with_name('korean_cases.json').read_text(encoding='utf-8')):
        previous = db.execute('SELECT fingerprint FROM ko_versions WHERE uid=? AND rev=1',
                              (item['id'],)).fetchone()
        if previous and previous[0] != digest(item):
            raise ValueError('공개된 작성 예시가 바뀌었습니다. 기존 ID를 보존하고 새 판으로 추가하세요.')
        db.execute('INSERT OR IGNORE INTO ko_pairs(family,purpose) VALUES (?,?)', (item['group'],'개발'))
        db.execute("""INSERT OR IGNORE INTO ko_versions(uid,rev,family,doc,writer,note,fingerprint)
                      VALUES (?,1,?,?,'seed','작성 예시 최초 등록',?)""",
                   (item['id'], item['group'], encode(item), digest(item)))


def history(db):
    cursor = db.execute("""SELECT v.uid,v.rev,v.family,v.doc,v.writer,v.note,v.created,v.fingerprint,
                      p.purpose,d.verdict,d.inspector,d.note AS reason,d.verified,d.rubric
                   FROM ko_versions v JOIN ko_pairs p USING(family)
                   LEFT JOIN ko_decisions d USING(uid,rev) ORDER BY v.uid,v.rev DESC""")
    result = {}
    for r in cursor:
        item = dict(r)
        item['doc'] = json.loads(item['doc'])
        result.setdefault(r['uid'], []).append(item)
    return result


def group_keys(item):
    d = item['doc']
    return {compact(d[k]) for k in ('question','response','context')}


def public_keys():
    # Historical prompts and answers are already exposed, independent of reviewer decisions.
    keys = set()
    for filename, _, _, count, _, expected in SOURCES:
        info, records = source(filename, expected, count)
        if info['status'] != '확인':
            raise ValueError('개발용 자료와 중복을 대조할 수 없습니다. 원기록을 확인하세요.')
        for r in records:
            for key in ('q','raw'):
                if r.get(key):
                    keys.add(compact(r[key]))
    return keys


def problems(entry, rows, known):
    d = entry['doc']
    answer = compact(d['response'])
    flags = []
    if not re.search('[가-힣]', unicodedata.normalize('NFC', d['response'])):
        flags.append('한국어 대사 확인')
    if answer == compact(d['question']):
        flags.append('질문 전체 반복')
    if answer == compact(d['avoid']):
        flags.append('금지 예시와 동일')
    # Even retired development examples must never move into a held-out group.
    keys = group_keys(entry)
    if entry['purpose'] != '개발' and keys & known:
        flags.append('개발용 생성 기록과 중복')
    for uid, versions in rows.items():
        if uid == entry['uid']:
            continue
        other = versions[0]
        if other['family'] == entry['family']:
            if (compact(other['doc']['meaning']) == compact(d['meaning'])
                    or compact(other['doc']['response']) == answer
                    or (compact(other['doc']['context']) == compact(d['context'])
                        and compact(other['doc']['question']) == compact(d['question']))):
                flags.append('짝 문장과 필수 의미 또는 답변이 동일')
            continue
        if any(keys & group_keys(v) for v in versions):
            flags.append('다른 묶음과 질문, 답변 또는 맥락이 겹침')
            break
    return flags


def read_pair(data):
    if not isinstance(data, dict):
        raise ValueError('대화문 형식을 확인하세요.')
    return {k:text(data.get(k), n) for k,n in zip(FIELDS, LIMITS)}


def save(db, doc, rev, writer, note):
    db.execute("""INSERT INTO ko_versions(uid,rev,family,doc,writer,note,fingerprint)
                  VALUES (?,?,?,?,?,?,?)""",
               (doc['id'],rev,doc['group'],encode(doc),writer,note,digest(doc)))


def ready(current):
    return (current['purpose'] == '학습 후보' and current['verdict'] == '채택'
            and current['verified'] and current['rubric'] == RUBRIC and not current['flags'])


def export(db, current):
    bundle = []
    for r in current.values():
        d = r['doc']
        if not ready(r) or not ready(current[d['partner']]):
            continue
        bundle.append(dict(id=r['uid'], family=r['family'], revision=r['rev'],
                           fingerprint=r['fingerprint'], source=d['source'], rubric=RUBRIC,
                           speaker=d['speaker'], context=d['context'], focus=d['focus'],
                           required=d['meaning'], avoid=d['avoid'],
                           messages=[dict(role='system',content=encode(dict(speaker=d['speaker'],context=d['context']))),
                                     dict(role='user',content=d['question']),
                                     dict(role='assistant',content=d['response'])]))
    if not bundle:
        raise ValueError('두 문장이 모두 승인된 새 학습 후보 묶음이 없습니다.')
    manifest = dict(scope='local-candidate', rubric=RUBRIC, count=len(bundle),
                    entries=[(r['id'],r['revision'],r['fingerprint']) for r in bundle])
    key = digest(bundle)
    db.execute('INSERT OR IGNORE INTO ko_batches(digest,manifest) VALUES (?,?)',(key,encode(manifest)))
    return dict(batch=key, manifest=manifest, rows=bundle)


def dispatch(db, action, payload):
    bootstrap(db)
    rows = history(db)
    current = {k:v[0] for k,v in rows.items()}
    known = public_keys()
    if action == 'new':
        purpose = payload.get('purpose')
        group = text(payload.get('group'),48)
        if (purpose not in ('개발','학습 후보','평가 보류') or not isinstance(group,str)
                or not re.fullmatch('[a-z][a-z0-9-]{2,47}', group)):
            raise ValueError('용도와 영문 소문자로 시작하는 3~48자 묶음 ID를 확인하세요.')
        if db.execute('SELECT 1 FROM ko_pairs WHERE family=?',(group,)).fetchone():
            raise ValueError('이미 등록된 묶음입니다. 같은 사건의 바꿔 쓰기는 기존 문장을 수정하세요.')
        writer = operator(payload.get('operator'))
        if writer == 'seed':
            raise ValueError('다른 가명 코드를 입력하세요.')
        a,b = read_pair(payload.get('first')), read_pair(payload.get('second'))
        if compact(a['question']) == compact(b['question']) and compact(a['context']) == compact(b['context']):
            raise ValueError('대조할 두 조건의 맥락이나 질문이 달라야 합니다.')
        if compact(a['response']) == compact(b['response']) or compact(a['meaning']) == compact(b['meaning']):
            raise ValueError('두 상황에서 답변과 필수 의미가 어떻게 다른지 구분해 주세요.')
        db.execute('INSERT INTO ko_pairs(family,purpose) VALUES (?,?)',(group,purpose))
        first = 'U'+uuid4().hex[:12]
        for key,partner,doc in [('A','B',a),('B','A',b)]:
            doc.update(id=first+key,partner=first+partner,group=group)
            candidate = dict(doc=doc,family=group,uid=doc['id'],purpose=purpose)
            if problems(candidate, rows, known):
                raise ValueError('다른 묶음과의 중복, 질문 반복 또는 한국어 대사를 확인하세요.')
            save(db, doc, 1, writer, '대조쌍 등록')
        return {'id':first+'A'}
    if action in ('revise','decide'):
        uid = text(payload.get('id'),32)
        old = current.get(uid)
        if not old or type(payload.get('rev')) is not int or old['rev'] != payload['rev']:
            raise ValueError('다른 창에서 원고가 변경됐습니다. 다시 열어 비교하세요.')
        partner = current[old['doc']['partner']]
        if type(payload.get('partnerRev')) is not int or partner['rev'] != payload['partnerRev']:
            raise ValueError('짝 문장이 변경됐습니다. 두 문장을 다시 열어 비교하세요.')
        person = operator(payload.get('operator'))
        note = text(payload.get('note'),300)
        if person == 'seed':
            raise ValueError('다른 가명 코드를 입력하세요.')
        if action == 'revise':
            doc = {**old['doc'], **read_pair(payload.get('doc'))}
            if doc == old['doc']:
                raise ValueError('변경한 문장이나 근거가 없습니다.')
            if problems(dict(old,doc=doc),rows,known):
                raise ValueError('다른 묶음과의 중복, 짝 문장의 필수 의미와 대사를 확인하세요.')
            save(db,doc,old['rev']+1,person,note)
            # Both decisions concern the contrast. Never combine an old approval with a new context.
            save(db,partner['doc'],partner['rev']+1,partner['writer'],uid+' 수정에 따른 동반 재검토')
        else:
            verdict = payload.get('verdict')
            if old['verdict'] or verdict not in ('채택','수정 요청','보류','제외'):
                raise ValueError('같은 판은 한 번만 결정합니다. 고친 뒤 새 판을 검토하세요.')
            if any(person == version['writer'] for version in rows[uid]+rows[partner['uid']]):
                raise ValueError('이 묶음의 작성자와 다른 검토자가 결정해야 합니다.')
            verified = payload.get('verified') is True
            if verdict == '채택' and (not verified or problems(old,rows,known)):
                raise ValueError('중복, 출처, 이용 권한과 개인정보 확인이 필요합니다.')
            db.execute("""INSERT INTO ko_decisions(uid,rev,verdict,inspector,note,verified,rubric)
                          VALUES (?,?,?,?,?,?,?)""",(uid,old['rev'],verdict,person,note,verified,RUBRIC))
        return {'id':uid}
    if action == 'list':
        return dict(rubric=RUBRIC, cases=[dict(r, flags=problems(r,rows,known), previous=rows[uid][1:])
                                         for uid,r in current.items()])
    if action == 'export':
        return export(db,{k:dict(r,flags=problems(r,rows,known)) for k,r in current.items()})
    raise ValueError('대화 데이터 작업을 확인하세요.')

