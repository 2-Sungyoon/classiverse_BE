"""Plan, write, and independently evaluate one line. Only the editor can publish it."""
import http.client
import json
from functools import lru_cache

from book import BEATS, CAST
from branches import options
from dialogue import MODEL, ROOT, generate
from editor import inspect_line


FIX = {
    '질문 불일치': '질문의 핵심에 바로 답한다.',
    '관찰 범위': '현재 화자가 직접 아는 사실만 말한다.',
    '사건 주체': '원고에서 누가 어떤 행동을 했는지 유지한다.',
    '앞뒤 연결': '앞말을 반복하지 말고 이어질 말로 자연스럽게 연결한다.',
    '말투': '화자에게 지정한 높임말과 어미로 바꾼다.',
}


@lru_cache(maxsize=3)
def instruction(role):
    return (ROOT / 'prompts' / f'{role}.txt').read_text(encoding='utf-8')


def run_role(role, field, data, *, seed=17, choices=()):
    spec = {'type': 'string'}
    if choices:
        spec['enum'] = list(choices)
    schema = {'type': 'object', 'properties': {field: spec},
              'required': [field], 'additionalProperties': False}
    raw = generate(instruction(role), json.dumps(data, ensure_ascii=False), seed, schema=schema)
    obj = json.loads(raw)
    if not isinstance(obj, dict) or set(obj) != {field} or not isinstance(obj[field], str):
        raise ValueError('역할 응답 형식')
    value = obj[field].strip()
    if not value or len(value) > 200 or (choices and value not in choices):
        raise ValueError('역할 응답 값')
    return value


def draft_line(i, c, k, edits, original):
    beat, actor, edge = BEATS[i], CAST[c], options(i, c)[k]
    scene = {'화자': actor.name, '말투': actor.voice, '감정': edge.mood,
             '아는 사실': beat.seen[c], '앞 대사': beat.lines[c],
             '독자 질문': edge.question, '현재 원고': original, '이어질 말': edge.bridge}
    report = dict(model=MODEL, goal='', attempts=[], text='', source='검토 보류')
    stage = '기획'
    try:
        goal = run_role('plan', '목표', scene)
        report['goal'] = goal
        task = {**scene, '목표': goal}
        for attempt in range(2):
            stage = '수정' if attempt else '작성'
            line = run_role('write', '대사', task, seed=17+attempt)
            checks = inspect_line(i, c, k, line, edits)
            flags = list(checks['blocking'])
            if line == original:
                flags.append('원고와 동일')
            # The reviewer sees the actual scene and candidate, never the author's plan.
            stage = '검토'
            verdict = run_role('review', '판정', {**scene, '후보': line},
                               choices=('통과', *FIX))
            if verdict != '통과':
                flags.append(verdict)
            report['attempts'].append(dict(flags=flags, style=checks['style'], verdict=verdict))
            if not flags:
                report.update(text=line, source='편집자 확인 대기')
                break
            task.update({'이전 후보': line, '수정 요청': [FIX.get(f, f) for f in flags]})
    except (OSError, ValueError, KeyError, TypeError, AttributeError, http.client.HTTPException):
        report['source'] = f'{stage} 단계에서 로컬 응답을 확인할 수 없어 보류'
    return report
