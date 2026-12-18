"""Additional Korean checks, not retroactively applied to the v1/v2 measurement."""
from dialogue import *
from branches import *
from routing import korean_route, BRANCH


def korean(i,c,q,s,prior='',after=''):
    flags=check(i,c,q,s,prior)
    if re.search(r'[()（）\[\]{}:：]|지인[에게]|말투|대답하|하십시오체|대사|독자[가에]|\n|[ㅋㅎ]{2,}',s):
        flags.append('지문/메타 발화')
    if after and s==after:
        flags.append('후속 대사 중복')
    if i==0 and c==1 and re.search(r'그분이.{0,9}거절|그녀가.{0,9}거절|저에게 춤을 청|그분이.{0,6}권',s):
        flags.append('권유/거절 주체')
    if c==1 and re.search('했어[.!? ]|거야|좋아해|내가 ',s):
        flags.append('높임말 혼용')
    if re.search(r'(.{5,})\s*\1', s):
        flags.append('구절 반복')
    if i<4 and re.search('결혼|부부|약혼|아내|남편|신혼|웨딩',s) and not re.search('어떤.*결혼',q):
        flags.append('미래 관계 검토')
    if re.search(r'[^가-힣ㄱ-ㅎㅏ-ㅣ0-9\s.,?!…“”‘’\-]|죽어|죽었|년 전|자살|강간|살인|폭행|성폭력|죽이|마약|나체|자해',s):
        flags.append('문자/위험 서술')
    if c in (2,3) and not re.search(r'(요|죠|다|까)[.!?… ]*$',s):
        flags.append('해요체')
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
        if '자리' in q:
            return '당신이 계셨다면 빙리부터 말려 주셨겠습니까?'
    return OFF[c]


def chat_reply(i,c,q,past,history,live,alt,prior,edits=None):
    protected=guard(i,c,q,past,history)
    if protected:
        return dict(text=protected,source='경계/기억 규칙')
    for k, edge in enumerate(options(i, c, alt)):
        if q == edge.question:
            reply = edge.reply if alt else (edits or {}).get(f'{i}-{c}-{k}', edge.reply)
            return dict(text=reply,source='장면별 편집 대사')
    if not alt and (i,c)==(0,1) and korean_route(q) in BRANCH:
        k=BRANCH[korean_route(q)]
        return dict(text=(edits or {}).get(f'0-1-{k}',OPENING[1][k][1]),source='한국어 의도 규칙 / 편집 대사')
    if not live:
        if alt:
            return dict(text=OFF[c],source='가상 장면 범위 밖')
        return dict(text=scripted(i,c,q),source='집필 예문')
    memory=' / '.join(e['question']+' → '+e['reply'] for e in past[-2:])
    memory+=' '.join(e['q']+' → '+e['answer'] for e in history[-3:])
    mood=past[-1]['mood'] if past else ('조심스러운 상상' if alt else BEATS[i].private[c])
    result=propose(i,c,q,version='v3',memory=memory,mood=mood,line=prior,variant=alt,
                   prior=history[-1]['answer'] if history else '',review=korean)
    if not result['text'] and not alt:
        fallback=scripted(i,c,q)
        if fallback!=OFF[c]:
            result.update(text=fallback,source='생성 보류 후 집필 예문')
    return result
