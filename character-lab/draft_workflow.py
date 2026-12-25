"""One frozen scene, bounded rewriting and evidence visible to the editor."""
import http.client
import json
import re
from functools import lru_cache

from dialogue import MODEL, ROOT, generate
from editor import inspect_line, compact
from scene_context import brief, PACK

ISSUES = ('질문 불일치', '관찰 범위', '사건 주체', '미래 사건', '근거 충돌',
          '말투', '호칭', '앞뒤 연결', '감정 전환', '반복')
HOLD = {'관찰 범위', '사건 주체', '미래 사건', '근거 충돌', '시점',
        '권유/거절 주체', '청취 여부 단정', '전언 범위', '미래 관계 검토', '문자/위험 서술'}
BUDGET = {'plan':192, 'write':160, 'review':384}


@lru_cache(maxsize=3)
def instruction(role):
    return (ROOT / 'prompts' / f'{role}.txt').read_text(encoding='utf-8')


def obj(**fields):
    return dict(type='object', properties=fields, required=list(fields), additionalProperties=False)


def ids(values):
    return dict(type='array', items=dict(type='string', enum=list(values)),
                maxItems=len(values), uniqueItems=True)


def schemas(scene):
    refs = ids(scene['facts'])
    reading = dict(type='string', enum=list(scene['readings']))
    checks = obj(**{key: {'anyOf':[{'type':'string','maxLength':70}, {'type':'null'}]}
                    for key in scene['required']})
    return {
        'plan':obj(strategy=dict(type='string', maxLength=40), fact_ids=refs,
                   reading_id=reading, needs_editor={'type':'boolean'}),
        'write':obj(line=dict(type='string', maxLength=70), fact_ids=refs, reading_id=reading),
        'review':obj(checks=checks, used_facts=refs, issues=ids(ISSUES),
                     fix=dict(type='string', maxLength=100)),
    }


def validate(value, spec):
    if 'anyOf' in spec:
        if value is None:
            return
        spec = spec['anyOf'][0]
    kind = spec['type']
    if kind == 'object':
        if not isinstance(value, dict) or value.keys() != spec['properties'].keys():
            raise ValueError('역할별 필드 불일치')
        for name, child in spec['properties'].items():
            validate(value[name], child)
    elif kind == 'array':
        if not isinstance(value, list) or len(value) > spec['maxItems']:
            raise ValueError('목록 길이')
        for item in value:
            validate(item, spec['items'])
        if len(set(value)) != len(value):
            raise ValueError('중복 ID')
    elif kind == 'boolean':
        if type(value) is not bool:
            raise ValueError('판단 필드')
    elif (not isinstance(value,str) or len(value) > spec.get('maxLength', 200)
          or ('enum' in spec and value not in spec['enum'])):
        raise ValueError('허용하지 않은 값')


def run_role(role, schema, data, seed=17):
    prompt = instruction(role) + '\n출력 형식 ' + json.dumps(schema, ensure_ascii=False, separators=(',',':'))
    raw = generate(prompt, json.dumps(data, ensure_ascii=False, separators=(',',':')),
                   seed, schema=schema, tokens=BUDGET[role])
    result = json.loads(raw)
    validate(result, schema)
    return result


def verdict(scene, candidate, review, rule):
    flags = list(rule['blocking']) + review['issues']
    for key, quote in review['checks'].items():
        if quote is None:
            flags.append('누락 — ' + scene['required'][key])
        elif not quote.strip() or quote not in candidate:
            raise ValueError('후보에 없는 인용')
    if not review['used_facts']:
        flags.append('근거 충돌')
    if 'motive' in scene['required']:
        quote = review['checks']['motive']
        means = review['checks']['means']
        # An action label or a retelling by itself is insufficient evidence.
        if quote and (compact(quote) == compact(means or '') or
                      not re.search('려고|려던|려는|셈|생각|의도|때문|니까|까 봐|싫|싶|막|끝내|단념|포기|그만|다시|또 |두 번|더는|않도록|못하게|피하', quote)):
            flags.append('권유를 끊으려던 의도 확인')
    return list(dict.fromkeys(flags))


def draft_line(i, c, k, edits, original, emphasis='default'):
    scene = brief(i,c,k,emphasis)
    formats = schemas(scene)
    report = dict(model=MODEL, pack=PACK, goal='', attempts=[], text='',
                  status='hold', source='검토 보류', scene=scene['scene'], emphasis=emphasis,
                  required=scene['required'], facts=scene['facts'], readings=scene['readings'])
    stage = '기획'
    try:
        plan = run_role('plan', formats['plan'], {**scene, 'original':original})
        report.update(plan=plan, goal=plan['strategy'])
        if plan['needs_editor'] or not plan['fact_ids'] or not plan['strategy'].strip():
            report['source'] = '근거 또는 기획 기준을 확인해 주세요.'
            return report
        task = {**scene, 'original':original, 'plan':plan}
        for index in range(2):
            stage = '재집필' if index else '집필'
            written = run_role('write', formats['write'], task, 17+index)
            line = written['line'].strip()
            if not line or not written['fact_ids'] or written['reading_id'] != plan['reading_id'] or not set(written['fact_ids']) <= set(plan['fact_ids']):
                raise ValueError('집필 근거 범위')
            rule = inspect_line(i,c,k,line,edits)
            row = dict(**written, flags=rule['blocking'], style=rule['style'],
                       hints=rule['hints'], verdict='보류')
            report['attempts'].append(row)
            if HOLD.intersection(rule['blocking']):
                report['source'] = '원작과 공개 범위를 확인해 주세요.'
                break
            stage = '검토'
            # Hide the author's interpretation, previous reviews and original answer.
            review = run_role('review', formats['review'], {**scene, 'candidate':line})
            row['review'] = review
            flags = verdict(scene, line, review, rule)
            if not set(review['used_facts']) <= set(written['fact_ids']):
                flags.append('근거 충돌')
            if compact(line) == compact(original):
                flags.append('원고와 동일')
            row['flags'] = flags
            if not flags:
                row['verdict'] = '편집자 확인'
                report.update(text=line, status='ready', source='편집자 확인 대기')
                break
            if index or HOLD.intersection(flags):
                report['source'] = '보류 — ' + ', '.join(flags)
                break
            row['verdict'] = '다시 쓰기'
            task.update(previous=line, problems=flags, fix=review['fix'])
    except (OSError, ValueError, KeyError, TypeError, AttributeError, http.client.HTTPException):
        report['source'] = stage + ' 출력의 형식이나 근거를 확인할 수 없어 보류'
    return report
