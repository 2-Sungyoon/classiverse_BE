"""Additional Korean checks, not retroactively applied to the v1/v2 measurement."""
from unicodedata import normalize as unicode_normalize
from dialogue import *
from branches import *
from routing import korean_route, BRANCH


def korean(i,c,q,s,prior='',after=''):
    s = unicode_normalize('NFC', s)
    # Direct speech inside an imitation can use a different register.
    spoken = re.sub(r'“[^”]*”|‘[^’]*’', '', s).strip() or s
    flags = check(i, c, q, s, prior)
    flags = [f for f in flags if f not in ('다아시 어미','엘리자베스 어미','높임말')]
    flags += [f for f in check(i,c,q,spoken) if f in ('다아시 어미','엘리자베스 어미','높임말')]
    if re.search(r'[()（）\[\]{}:：]|지인[에게]|말투|대답하|하십시오체|대사|독자[가에]|\n|[ㅋㅎ]{2,}',s):
        flags.append('지문/메타 발화')
    if re.sub('[^가-힣]', '', q) == re.sub('[^가-힣]', '', s):
        flags.append('질문 반복')
    if after and s==after:
        flags.append('후속 대사 중복')
    if i==0 and c==1 and re.search(r'빙리가.{0,9}거절|그분이.{0,9}거절|그녀가.{0,9}거절|저에게 춤을 청|그분이.{0,6}권',s):
        flags.append('권유/거절 주체')
    if c==1 and re.search('했어[.!? ]|거야|좋아해|내가 ',spoken):
        flags.append('높임말 혼용')
    if re.search(r'(.{5,})\s*\1', s):
        flags.append('구절 반복')
    if i<4 and re.search('결혼|부부|약혼|아내|남편|신혼|웨딩',s) and not re.search('어떤.*결혼',q):
        flags.append('미래 관계 검토')
    if re.search(r'[^가-힣ㄱ-ㅎㅏ-ㅣ0-9\s.,?!…“”‘’\-]|죽어|죽었|년 전|자살|강간|살인|폭행|성폭력|죽이|마약|나체|자해',s):
        flags.append('문자/위험 서술')
    if c in (2,3) and not re.search(r'(요|죠|다|까)[.!?… ]*$',spoken):
        flags.append('해요체')
    if i == 0 and c == 1 and re.search(r'(그분|베넷 양|엘리자베스).{0,8}(들었습|들으셨습|들었지|들으셨지|들었어|못 들었습)', s):
        flags.append('청취 여부 단정')
    if i == 2 and c in (0,2) and re.search('다아시.{0,12}(말렸|떼어|충고|조언|막았)',s):
        flags.append('전언 범위')
    return sorted(set(flags))


def guard(i,c,q,past,chat):
    kind=intent(q)
    if kind=='close':
        return BOUNDARY[c]
    if kind=='reject':
        return REFUSE[c]
    if kind=='off':
        return OFF[c]
    if kind=='future' and i<4:
        return FALLBACK[c]
    if i < 3 and re.search('청혼|헌스퍼드',q):
        return FALLBACK[c]
    if (i==3 and c>=2 and re.search('청혼|고백|거절|목사관',q)) or (i==0 and re.search('위컴|편지|런던으로|리디아.*도망',q)):
        return OFF[c]
    if i<4 and re.search('스포|결혼.{0,6}(예정|맞|사실|했|될|하나|할까)|엔딩|죽음|누구랑.*결혼|마지막|미래|도주',q):
        return FALLBACK[c]
    if kind=='memory':
        return recall(c, q, past, chat)


def recall(c, q, past, chat):
    """A choice closes an episode, so it follows all chats in that episode."""
    reader = bool(re.search(r'내가|제가|내말|제말', re.sub(r'\s+', '', q)))
    last_chat = next((m for m in reversed(chat) if intent(m['q']) != 'memory'), None)
    if past and (not last_chat or past[-1]['i'] >= last_chat['episode']):
        pair = past[-1]['question'], past[-1]['reply']
    elif last_chat:
        pair = last_chat['q'], last_chat['answer']
    else:
        return ('우리 이제 첫마디인데?', '아직 나눈 말이 없습니다.',
                '우리 이제 막 만났잖아요.', '지금부터 기억할게요!')[c]
    if reader:
        return ('네가 그랬잖아. ', '이렇게 말씀하셨습니다. ', '기억해요. ', '물론이죠! ')[c] + '“' + pair[0] + '”'
    return ('내가 그랬지. ', '제가 드린 말씀입니다. ', '이렇게 말씀드렸어요. ', '기억나요! ')[c] + '“' + pair[1] + '”'


def scripted(i,c,q):
    if q in QUESTIONS:
        return CAST[c].examples[QUESTIONS.index(q)]
    if i==0 and c==1:
        choice=korean_route(q)
        if choice in BRANCH:
            return OPENING[1][BRANCH[choice]][1]
        if re.search('싫어|마음|호감',q):
            return '그분을 싫어한다고 한 적은 없습니다. 그럴 만큼 알지도 못합니다.'
        if '결혼' in q:
            return '서로에게 솔직해도 부끄럽지 않을 분이면 좋겠습니다.'
        if re.search('친구|빙리', q) and re.search('말수|과묵|말이 적|조용', q):
            return '빙리에게 물으시면 제가 말을 좀 줄였으면 좋겠다고 할 겁니다.'
        if '자리' in q:
            return '당신이 계셨다면 빙리부터 말려 주셨겠습니까?'
    return OFF[c]



# Only stylistic endings can be consciously retained. Actor, timeline and
# adjacent-line violations are never waived by the editor's checkbox.
STYLE = frozenset(('다아시 어미', '엘리자베스 어미', '해요체'))


ADVICE = frozenset(('질문 연결',))


def compact(text):
    return re.sub(r'[^가-힣0-9]', '', unicode_normalize('NFC', text))


def continuity(c, before, body, after):
    hints = []
    register = ('친한 독자에게 반말','절제한 하십시오체','다정한 해요체','경쾌한 해요체')[c]
    pattern = r'(습니다|입니다|어요|죠|네요|군요|잖아|겠어)[.?!…]*$'
    for label, line in (('앞 대사', before), ('이어지는 말', after)):
        if not line:
            continue
        end = re.search(pattern, body.strip())
        if end and re.search(re.escape(end[1])+r'[.?!…]*$', line.strip()):
            hints.append(f'{label}와 어미 “{end[1]}” 반복')
        shared = sorted(set(re.findall('[가-힣]{3,}', line)) & set(re.findall('[가-힣]{3,}', body)))
        if shared:
            hints.append(f'{label}의 “{shared[0]}” 반복이 의도적인지 확인')
    return dict(register=register, hints=hints)


def inspect_line(i, c, k, body, edits):
    edge = options(i, c)[k]
    beat = BEATS[i]
    issues = set(korean(i, c, edge.question, body, beat.lines[c], edge.bridge))
    normalize = compact
    current = normalize(body)
    neighbors = {
        '첫 대사 반복': beat.lines[c],
        '후속 대사 중복': edge.bridge,
        '합류 문장 반복': beat.consequence,
    }
    if i + 1 < len(BEATS):
        neighbors['다음 장면 반복'] = BEATS[i + 1].lines[c]
    for label, line in neighbors.items():
        if current == normalize(line):
            issues.add(label)
    for j, other in enumerate(options(i, c)):
        if j != k and current == normalize(edits.get(f'{i}-{c}-{j}', other.reply)):
            issues.add('다른 선택과 같은 대사')
    if (i,c) == (0,1):
        # The selected branch is stronger evidence than a fuzzy match.
        if not re.search((WHY_RX, r'사과|들으|들었|미안|실례', CHANCE_RX, r'친구|권|빙리|열성')[k], body):
            issues.add('질문 연결')
    advice = continuity(c, beat.lines[c], body, edge.bridge)
    advice['hints'].extend(sorted(issues & ADVICE))
    return dict(blocking=sorted(issues - STYLE - ADVICE), style=sorted(issues & STYLE), **advice)
