"""Author-curated material. Only scoped observations cross the model boundary."""
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path

from book import BEATS, CAST, CONTEXT
from branches import WHATIF, options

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
     '두 사람 모두 오해했을 가능성을 남긴다.', '낯빛을 보았지만 사정을 단정할 수 없다.'),
    ('편지 뒤에 남은 언니의 실망을 걱정한다.', '친구에게 한 조언이 옳다고 믿는다.',
     '기다린다는 말을 감춘다.', '친구의 판단에 기대며 망설인다.'),
    ('언니 일과 위컴 이야기에 화가 나 있다.', '예상하지 못한 거절 앞에서 말을 고른다.',
     '동생에게 런던의 외로움을 감춘다.', '멀리 있는 베넷 양을 떠올린다.'),
    ('자신의 첫 판단도 웃음거리로 삼는다.', '상대의 대답을 먼저 듣는다.',
     '기쁨을 더는 감추지 않는다.', '직접 들은 대답을 믿는다.'),
)
# Chapter references describe the basis of an adaptation, not a verbatim quote.
CHAPTERS = (
    ('3, 5', '3', '3, 4', '3'),
    ('15, 16', '15', '17', '15'),
    ('21, 23', '18, 21', '21, 24', '18, 21'),
    ('33, 34', '34', '24, 33', '24'),
    ('36, 52, 58', '58', '55, 59', '55, 59'),
)
BOUNDARIES = (
    '상대의 속마음은 짐작으로만 말한다. 이후 관계를 예고하지 않는다.',
    '위컴의 사연을 직접 확인한 사실로 바꾸지 않는다. 편지의 내용을 모른다.',
    '상대의 무관심은 해석이다. 조언의 당사자만 그 내용을 안다.',
    '방 안의 대화는 두 당사자만 안다. 이후의 편지는 언급하지 않는다.',
    '당사자에게 들은 범위에서만 답하고 결혼 이후를 예언하지 않는다.',
)
BALL = (
    ('웃음 뒤의 상처를 조금 내보인다', '어색함과 무례함을 구분한다', '직접 묻는 말을 흉내 낸다', '춤추지 않은 발로 농담을 받는다'),
    ('외모를 언급한 이유를 설명한다', '들었다는 가정에서 사과 의사를 보인다', '반복된 시선을 한 번 인정한다', '친구의 열의와 내 책임을 구분한다'),
    ('두 번째 춤의 설렘을 감춘다', '동생의 웃음이 걱정되는 마음을 보인다', '동생의 안부를 먼저 생각한다', '한 곡 더 바라는 마음을 돌려 말한다'),
    ('춤을 청하기 전부터 기뻤음을 전한다', '낯선 자리에서 친구가 보이는 태도를 들려준다', '소개를 서두른 나를 돌아본다', '다음 춤을 기다리는 조바심을 보인다'),
)
LATER = (
    ('첫 반응을 말한다', '사건을 달리 볼 여지를 남긴다'),
    ('편지에 쓸 말을 직접 건넨다', '기다림에 대한 반응을 보인다'),
    ('삼킨 말을 조금 내보인다', '곁에 있어 주겠다는 말에 응답한다'),
    ('예전과 달라진 태도를 짚는다', '기억할 순간 하나를 고른다'),
)


def scene_id(i, c, k):
    return f'{SCENES[i]}.{ACTORS[c]}.{k}'


def viewpoint(i, c, alternate=False):
    b, p = BEATS[i], CAST[c]
    actor = dict(name=p.name, voice=p.voice, desire=p.desire, address=p.address,
                 guard=p.guard, example=p.examples[2], avoid=p.wrong)
    if alternate:
        return dict(actor=actor, mode='독립 가정', premise=b.alt, opening=WHATIF[i][c],
                    limit='이 가정 안에서만 답한다. 다른 가정과 원작 결과는 인용하지 않는다.')
    return dict(actor=actor, mode='원작 각색', episode=i+1, opening=b.lines[c],
                stage=STAGES[i][c], observation=b.seen[c], limit=BOUNDARIES[i],
                staging=CONTEXT[i][c], feeling=b.private[c], guess=b.conjecture[c],
                previous=BEATS[i-1].seen[c] if i else '')


def brief(i, c, k, emphasis='default'):
    edge = options(i, c)[k]
    key = scene_id(i, c, k)
    topic = LATER[i-1][k] if i else BALL[c][k]
    facts = {'view': BEATS[i].seen[c]}
    reading = {'voice': '기존 원고의 정서와 뜻만 살린다. 새 사건을 덧붙이지 않는다.'}
    required = {'response': topic}
    if (i, c, k) == (0, 1, 0):
        facts.update(F01='다아시는 잘 모르는 상대와 춤추기를 꺼린다고 말했다.',
                     F02='빙리가 소개를 권하자 다아시는 베넷 양의 외모를 평했다.')
        if emphasis == 'reserve':
            topic = '거절 의도와 뒤늦은 망설임을 남긴다'
            required = {'intent': '거절하려던 의도', 'restraint': '말이 지나쳤다는 정정이나 망설임'}
        else:
            required = {'motive': '왜 그런 방식으로 권유를 끊으려 했는지', 'means': '외모를 핑계로 삼은 일'}
            reading = {'I01': '빙리의 거듭된 권유를 막으려 했다는 편집 해석만 허용한다.'}
    elif emphasis != 'default':
        raise ValueError('이 장면에 없는 편집 기준')
    if emphasis not in ('default', 'reserve'):
        raise ValueError('알 수 없는 편집 기준')
    return dict(scene=key, focus=topic, required=required, facts=facts, readings=reading,
                chapters=CHAPTERS[i][c], character=viewpoint(i,c),
                question=edge.question, mood=edge.mood, bridge=edge.bridge,
                constraint='다음 말의 감정이나 농담을 미리 소진하지 않는다.')


def pack_version():
    # A change to an adjacent option, context or prompt invalidates old previews.
    data = [[asdict(b) for b in BEATS], CONTEXT, [asdict(p) for p in CAST],
            [[brief(i,c,k), asdict(edge)] for i in range(len(BEATS)) for c in range(len(CAST))
             for k, edge in enumerate(options(i,c))], brief(0,1,0,'reserve'), WHATIF]
    root = Path(__file__).parent
    fingerprint = sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode())
    for filename in ('prompts/plan.txt','prompts/write.txt','prompts/review.txt',
                     'editor.py','draft_workflow.py','scene_context.py'):
        fingerprint.update((root / filename).read_bytes())
    return fingerprint.hexdigest()[:20]


PACK = pack_version()
