"""Author-curated material. Only scoped observations cross the model boundary."""
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path

from book import BEATS, CAST, CONTEXT
from branches import ALTERNATE, WHATIF, options
from scene_facts import RESERVE, SOURCE, SOURCE_CHECKED, TITLE, VERSION, VIEWS

WORK = 'pride-and-prejudice'
EDITION = 'gutenberg-1342'
SCENES = ('ball', 'street', 'letter', 'parsonage', 'walk')
ACTORS = ('liz', 'darcy', 'jane', 'bingley')

# The editor sees book-wide facts separately. Neither later chapters nor the
# omniscient synopsis belongs in a character's prompt.
STAGES = (
    ('자존심이 상한 일을 농담으로 돌린다.', '거절한 태도를 한 부분만 고친다.',
     '설렘을 여동생 앞에서만 보인다.', '두 사람을 소개하고 싶어 서두른다.'),
    ('위컴의 설명을 믿고 있다.', '가족의 사정은 밝히지 않는다.',
     '두 사람 모두 오해했을 가능성을 남긴다.', '자매와의 인사를 기억한다. 친구의 사정은 모른다.'),
    ('편지 뒤에 남은 언니의 실망을 걱정한다.', '친구에게 한 조언이 옳다고 믿는다.',
     '기다린다는 말을 감춘다.', '친구의 판단에 기대며 망설인다.'),
    ('언니 일과 위컴 이야기에 화가 나 있다.', '예상하지 못한 거절 앞에서 말을 고른다.',
     '동생에게 런던의 외로움을 감춘다.', '멀리 있는 베넷 양을 떠올린다.'),
    ('자신의 첫 판단도 웃음거리로 삼는다.', '상대의 대답을 먼저 듣는다.',
     '기쁨을 더는 감추지 않는다.', '직접 들은 대답을 믿는다.'),
)


def scene_id(i, c, k):
    return f'{SCENES[i]}.{ACTORS[c]}.{k}'


def perspective(i, c):
    return VIEWS[f'{SCENES[i]}.{ACTORS[c]}']


def viewpoint(i, c, alternate=False):
    b, p = BEATS[i], CAST[c]
    actor = dict(name=p.name, voice=p.voice, desire=p.desire, address=p.address,
                 guard=p.guard, example=p.examples[2], avoid=p.wrong)
    if alternate:
        return dict(actor=actor, mode='독립 가정', premise=b.alt, opening=WHATIF[i][c],
                    limit='이 가정 안에서만 답한다. 다른 가정과 원작 결과는 인용하지 않는다.')
    view = perspective(i, c)
    return dict(actor=actor, mode='원작 각색', episode=i+1, opening=b.lines[c],
                stage=STAGES[i][c], observation=b.seen[c], limit=view.limit,
                evidence={e.id: e.description for e in view.events},
                staging=CONTEXT[i][c], feeling=b.private[c], guess=b.conjecture[c],
                previous=BEATS[i-1].seen[c] if i else '')


def brief(i, c, k, emphasis='default'):
    edge = options(i, c)[k]
    view = perspective(i, c)
    card = viewpoint(i, c)
    if emphasis == 'reserve' and (i, c, k) == (0, 1, 0):
        goal = RESERVE
        required = {'intent': goal.answer, 'restraint': goal.detail}
        readings = {'voice': goal.reading}
    elif emphasis == 'default':
        goal = view.goals[k]
        if (i, c, k) == (0, 1, 0):
            required = {'motive': goal.answer, 'means': goal.detail}
        else:
            required = {'answer': goal.answer, 'detail': goal.detail}
        readings = {'I01': goal.reading}
    else:
        raise ValueError('이 장면에 없는 편집 기준')
    # Free conversation can use the whole perspective. The draft has a narrower
    # citation boundary, e.g. the glance and the refusal use different evidence.
    card.pop('evidence')
    events = view.supporting_events(goal)
    facts = {e.id: e.description for e in events}
    chapters = ', '.join(str(n) for n in sorted({e.chapter for e in events}))
    return dict(scene=scene_id(i,c,k), focus=goal.focus, required=required,
                facts=facts, readings=readings, chapters=chapters, character=card,
                question=edge.question, mood=edge.mood, bridge=edge.bridge,
                constraint='다음 말의 감정이나 농담을 미리 소진하지 않는다.')


def scene_catalog():
    """Editor-only inventory. No generated answers, reader text or private edits."""
    rows = []
    for i, beat in enumerate(BEATS):
        for c, person in enumerate(CAST):
            view = perspective(i, c)
            common = dict(episode=i+1, actor=person.name)
            for k, edge in enumerate(options(i, c)):
                spec = brief(i, c, k)
                row = dict(**common, scene=spec['scene'], mode='canon', question=edge.question,
                           chapters=spec['chapters'], focus=spec['focus'], required=spec['required'],
                           facts=spec['facts'], readings=spec['readings'], limit=view.limit,
                           events=[asdict(event) for event in view.supporting_events(view.goals[k])])
                if (i, c, k) == (0, 1, 0):
                    reserve = brief(i, c, k, 'reserve')
                    row['reserve'] = {key: reserve[key] for key in ('focus', 'required', 'readings')}
                rows.append(row)
            alternate = viewpoint(i, c, alternate=True)
            for k, edge in enumerate(options(i, c, alt=True)):
                rows.append(dict(**common, scene='if.' + scene_id(i, c, k), mode='if',
                                 question=edge.question, chapters='', focus=beat.alt,
                                 required={'answer': edge.question, 'scope': '지금 가정만 이어 간다.'},
                                 facts={}, events=[], readings={'premise': alternate['premise'],
                                                               'opening': alternate['opening']},
                                 limit=alternate['limit']))
    return dict(work=WORK, edition=EDITION, title=TITLE, source=SOURCE, version=VERSION,
                source_checked=SOURCE_CHECKED,
                scope='영문 원작에 근거한 한국어 각색. 장 번호는 출처이며 독립 가정은 원작 사실에서 제외한다.',
                pack=PACK, rows=rows)


def pack_version():
    # Reject incomplete editorial data before an ambiguous ID can reach the reviewer.
    for i in range(len(BEATS)):
        for c in range(len(CAST)):
            view = perspective(i, c)
            if (not view.events or len({e.id for e in view.events}) != len(view.events)
                    or len(view.goals) != len(options(i,c))):
                raise ValueError('장면별 근거와 선택지 수를 확인해 주세요. ' + scene_id(i,c,0))
    # A change to an adjacent option, context or prompt invalidates old previews.
    data = [[asdict(b) for b in BEATS], CONTEXT, [asdict(p) for p in CAST],
            [[brief(i,c,k), asdict(edge)] for i in range(len(BEATS)) for c in range(len(CAST))
             for k, edge in enumerate(options(i,c))], brief(0,1,0,'reserve'), WHATIF, ALTERNATE]
    root = Path(__file__).parent
    fingerprint = sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode())
    for filename in ('prompts/plan.txt','prompts/write.txt','prompts/review.txt',
                     'editor.py','draft_workflow.py','scene_context.py','scene_facts.py'):
        fingerprint.update((root / filename).read_bytes())
    return fingerprint.hexdigest()[:20]


PACK = pack_version()
