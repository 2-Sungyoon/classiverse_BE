"""Scene compiler. One ordered timeline, actor-local memories and local edits."""
from dataclasses import dataclass, asdict
from book import *
from dialogue import check, intent, REFUSE, BOUNDARY, OFF, FALLBACK, propose, make_prompt

# Each tuple is unique to its incoming edge, including the line at convergence.
OPENING = [
 [('속상했겠다.', '그러게. 웃을 생각을 하느라 잠깐 속상할 틈도 없었네.', '네 앞에서는 잠깐만 안 웃어도 되겠지?', '안도',2),
  ('그 사람도 어색했을까?', '어색한 건 나도 마찬가지야. 그래서 난 남의 얼굴에 점수를 매기지 않았지.', '네 변호가 제법이야. 그분이 들으면 좋았겠네.', '호기심',1),
  ('직접 이유를 물어볼까?', '아뇨, 선생님. 제 얼굴이 어디가 모자랄까요? 이렇게?', '네가 같이 가면 물을 뻔했어. 정말로.', '긴장',0),
  ('그럼 그분 발도 한번 평가해 볼까?', '안 돼. 그 발은 오늘 한 발짝도 일하지 않았잖아!', '네 덕에 그분 발만 봐도 웃음이 나겠어.', '유쾌',2)],
 [(WHY,'춤을 거절할 생각이었습니다. 그분을 품평할 필요까지는 없었는데.', '말을 줄일 기회가 제게도 있었군요. 바로 그분 얘기를 꺼내기 전에요.', '머쓱함',1),
  ('그분이 들었다면요?', '사과를 드려야겠지요. 못 들으셨기를 바라는 건 제 편의일 뿐입니다.', '방금 당신이 묻기 전까진 음악이 크다는 게 다행이라 여겼습니다.', '불안',2),
  ('자꾸 그쪽을 보시네요. 우연 아닐까?', '우연이라 해 두지요. 두 번째까지는 저도 그렇게 여겼습니다.', '세 번째를 세고 있던 게 문제겠군요.', '동요',1),
  ('빙리 씨가 좀 끈질겼죠?', '한 곡을 거절하면 다음 곡을 권하는 친구입니다.', '친구의 열성을 탓하기엔 제 말이 지나쳤습니다.', '경계',0)],
 [('두 번이나 춤을 청했어?', '네. 처음엔 제가 순서를 잘못 센 줄 알았어요.', '두 번째 곡 이름은 저만 알고 싶어요.', '설렘',2),
  ('리지는 괜찮대?', '제게 흉내까지 내 보였어요. 그게 조금 마음에 걸려요.', '웃었다고 괜찮은 건 아닐 테니까요.', '걱정',1),
  ('다아시가 무례했네.', '그 말을 들은 리지가 먼저 걱정돼요. 그분 사정은 나중에 들어도 되겠죠.', '오늘은 동생 옆에 조금 더 앉아 있을래요.', '단호함',1),
  ('한 곡 더 추고 싶었지?', '어머, 제 발이 아직도 박자를 세고 있나요?', '집에 가면 리지가 제 걸음부터 놀릴 거예요.', '수줍음',2)],
 [('첫 춤부터 좋았어?', '첫 마디부터요! 춤은 그 뒤에 췄고요.', '저만 자꾸 다음 곡을 기다렸을까요?', '설렘',2),
  ('친구가 원래 저래?', '처음 보는 분들 틈에서는요. 저와 단둘이면 말이 꽤 많아요!', '저 대신 그 친구가 그걸 증명해 보이면 좋겠네요.', '난처함',1),
  ('직접 소개해 주지 그랬어?', '제 입이 발보다 빨랐어요. 두 분께 먼저 여쭤봤어야죠.', '소개는 다음 기회로 남겨야겠어요.', '반성',1),
  ('다음 춤도 벌써 예약했어?', '아뇨! 아차, 이러다 또 누가 먼저 청하겠네요!', '당신이 시간을 좀 붙들어 주면 좋겠어요.', '조바심',2)]
]
LATER = [
 (('처음 든 생각을 들려줘.','잠깐, 다르게 볼 수도 있잖아.'),
  [('난 둘 중 누가 더 놀랐나 내기하고 싶었어.','그러네. 안색만으로 누가 잘못했는지 정하면 나부터 곤란하겠어.'),
   ('길이 조금 더 넓었다면 했습니다.','사정을 다 아시기 전까진 그 판단도 미뤄 주십시오.'),
   ('두 분 다 당황하셨겠다고 생각했어요.','그래서 양쪽 이야기를 다 듣고 싶어요.'),
   ('인사를 더 길게 할걸 그랬어요!','네, 제가 놓친 사정이 있는 모양이에요.')]),
 (('한 줄만 편지를 쓴다면?', '지금은 기다려 보자.'),
  [('언니가 잘 지내냐고? 그건 네가 와서 봐. 이렇게 쓸래.','기다리는 건 언니인데 자꾸 내 발이 현관으로 가.'),
   ('친구에게 한 말을 종이에 쓰려니 지나치게 단정적으로 보입니다.','침묵도 충고만큼 어려운 일이군요.'),
   ('잘 도착하셨나요, 하고 싶어요. 답장이 올 만한 문장이잖아요.','네. 우편 마차가 오는 시간만 모르면 좋겠어요.'),
   ('돌아가도 반가우시겠습니까? 딱 저만큼만 물을래요.','기다리죠. 저쪽에서도 같은 생각을 하시면 어쩌죠?')]),
 (('오늘 가장 하기 힘든 말은?', '잠시 가만히 곁에 있을게.'),
  [('고맙다는 말. 그럴 마음이 손톱만큼도 없었거든.','고마워. 이 방에 말이 너무 많이 쌓였어.'),
   ('제가 틀렸다는 한마디입니다.','감사합니다. 이번엔 대답을 지어내지 않고 듣겠습니다.'),
   ('런던에 오길 잘했다는 말이에요.','옆에 누가 있어 주니 종이를 구기지 않아도 되네요.'),
   ('잘 지내시느냐는 말이 이렇게 어렵네요.','그럼 잠깐만요. 저도 오늘은 조용히 있을게요.')]),
 (('처음과 뭐가 달라졌어?', '기억해 두고 싶은 순간은?'),
  [('이번엔 내게도 틀릴 기회를 줬어. 썩 요긴하더라.','그분이 말을 멈췄을 때. 드디어 내 차례였거든.'),
   ('제 침묵의 용도가 달라졌습니다. 이번엔 들으려는 것이었습니다.','제 말을 끝내고도 그분이 곁에 계신 순간입니다.'),
   ('행복하다는 말을 먼저 하게 됐어요.','리지가 제 손을 꼭 잡아 줬을 때요.'),
   ('다른 사람에게 묻는 버릇을 좀 고쳤어요!','제 질문이 끝나기도 전에 웃어 주시던 순간이요!')])
]
ECHO = [
 ('네게는 한마디 더 해도 되겠어.', '다음에 내가 또 장담하거든 오늘처럼 말려 줘.'),
 ('당신께 말씀드리고 보니 제 뜻이 더 분명해집니다.', '말씀하신 대로 한 번 더 생각하겠습니다.'),
 ('이런 속마음까지 이야기하게 되네요.', '조금 더 여유를 갖고 볼게요.'),
 ('말하고 나니 당장 뛰어가고 싶어요!', '알겠어요, 오늘은 걸어갈게요!')]
WHATIF = [
 ('그렇게 빨리 사과하면 내 이야기가 너무 짧아지잖아.','제가 실례했습니다. 이 사과에 춤까지 청하면 또 제 욕심이겠지요.','리지가 이번엔 웃음을 참았어요.','자, 이번 곡은 제가 물러날까요?'),
 ('찻잔 사이가 결투장 같겠지?','차가 식기 전에 자리를 뜨겠습니다.','제가 차를 따르는 동안만이라도요.','설탕은 제가 가져오죠!'),
 ('한 줄이면 언니가 얼마나 웃겠어.','이번에는 친구의 편지를 막지 않겠습니다.','제 마음도 한 줄로는 모자라겠어요.','답장을 받을 주소부터 써야죠!'),
 ('첫 질문부터 꽤 마음에 드네.','제가 무엇으로 마음을 상하게 했는지 듣고 싶습니다.','제가 곁에 있었다면 손을 잡았을 거예요.','친구에게 제가 먼저 그러라고 했을 텐데요!'),
 ('울타리에 문 하나만 내자고 했어.','설계도라면 얼마든지 다시 그리겠습니다.','한 시간도 떨어져 있고 싶지 않아요.','그럼 정원은 같이 쓰죠!')]


# The alternate episodes are independent counterfactuals. Reusing the canon
# answers here would undo the decision in the first line of each scene.
ALTERNATE = (
    (('그다음엔?', '그래도 마음에 걸리는 건?'), (
        ('사과 한마디 값으로 다음 춤을 청해 볼까?', '너무 쉽게 용서하면 내가 분한 줄도 모르겠지.'),
        ('그분의 대답을 기다려야겠습니다.', '제 사과마저 그분께 부담이 될까 염려됩니다.'),
        ('리지에게 먼저 가 볼래요.', '두 분이 웃어도 마음은 어떨지 모르잖아요.'),
        ('다음 춤은 제가 두 분께 양보하죠!', '제가 괜히 친구를 재촉한 걸까요?'))),
    (('누구 옆에 앉을래?', '찻잔을 내려놓은 건 누구야?'), (
        ('둘 사이. 고개를 돌리는 수고야 그만큼 재미가 있겠지.', '나야. 한 모금 마시면 웃음을 참기 힘들 것 같아서.'),
        ('출입문에 가까운 자리를 택하겠습니다.', '저입니다. 잔이 받침에 닿는 소리가 뜻밖에 컸습니다.'),
        ('빈자리가 한쪽에만 남지 않게 제가 먼저 앉을게요.', '리지가 먼저 내려놨어요. 제 잔을 채워 주려고요.'),
        ('그럼 전 두 분이 다 보이는 맞은편이요!', '전 아직 들지도 못했어요. 설탕을 찾느라고요!'))),
    (('편지 첫 줄은?', '그 편지를 부칠까?'), (
        ('친애하는 형부께. 아차, 그건 맨 끝에 쓸 일인가?', '그건 언니가 정할 일이지. 우표 대신 키스는 하나 찍어 줄래.'),
        ('친구가 고른 첫 문장을 그대로 두겠습니다.', '그렇습니다. 제 충고가 편지보다 먼저 도착해선 안 되겠지요.'),
        ('잘 지내세요, 라고 썼다가 물음표를 붙였어요.', '네. 보내지 않으면 답을 기다릴 수도 없잖아요.'),
        ('어제 첫눈이 왔어요! 그 다음엔 바로 보고 싶다고 쓸래요.', '우편 마차를 놓치면 제가 따라가죠!'))),
    (('뭐부터 물어볼까?', '지금은 답을 기다리자.'), (
        ('우리 언니 이름부터 아느냐고. 그렇게 잘 아는 듯 말했으니까.', '좋아. 나도 대답을 다 준비해 두는 버릇이 있거든.'),
        ('제 확신 때문에 누구를 곤란하게 했는지 여쭙겠습니다.', '이번 침묵은 제 차례가 끝났다는 뜻입니다.'),
        ('리지야, 내가 곁에 있어도 되겠니, 하고요.', '네. 손은 리지가 먼저 놓을 때까지 잡고 있을게요.'),
        ('친구에게 제 이야기도 물어봤느냐고요!', '그럼 복도에서 기다릴게요. 세 걸음쯤 떨어져서요!'))),
    (('두 집 사이에 뭘 심을까?', '열쇠는 누가 갖지?'), (
        ('장미. 다만 언니가 지나갈 쪽은 가시가 없어야 해.', '언니가 열쇠를 잊으면 담을 넘을 사람은 나니까, 내게 줘.'),
        ('두 분이 산책하실 만한 그늘부터 만들겠습니다.', '문을 잠가야 할 이유부터 찾아야겠군요.'),
        ('같은 꽃을 양쪽에 심으면 먼저 핀 쪽이 알려 줄 수 있겠죠.', '리지에게 하나 더 만들어 줄래요. 제 것도 잘 잃어버리거든요.'),
        ('사과나무요! 어느 집으로 떨어지든 함께 먹죠!', '두 개씩 갖죠! 아니, 문을 열어 두면 그만이네요!'))),
)


@dataclass(frozen=True)
class Edge:
    question: str
    reply: str
    bridge: str
    mood: str
    trust: int


def options(i,c,alt=False):
    if alt:
        openers, replies = ALTERNATE[i]
        answers = replies[c]
        return [Edge(q,answers[k],ECHO[c][k],('기대','망설임')[k],2-k) for k,q in enumerate(openers)]
    if not i:
        return [Edge(*r) for r in OPENING[c]]
    questions,lines=LATER[i-1]
    return [Edge(q,lines[c][k],ECHO[c][k],('솔직함','차분함')[k],2-k) for k,q in enumerate(questions)]


def resolve(path,alt=False,edits=None):
    """Replay past actions. Clients never submit facts, emotional states or trust."""
    if type(path)!=list or len(path)>5:
        raise ValueError('경로')
    events=[]
    for i,pair in enumerate(path):
        if not isinstance(pair,list) or len(pair)!=2 or any(type(x)!=int or x<0 for x in pair):
            raise ValueError('잘못된 선택')
        c,k=pair
        if c >= len(CAST) or k >= len(options(i,c,alt)):
            raise ValueError('선택 범위')
        edge=options(i,c,alt)[k]
        text=(edits or {}).get(f'{i}-{c}-{k}',edge.reply)
        previous=[e for e in events if e['c']==c]
        trust=sum(e['trust'] for e in previous)+edge.trust
        recall=''
        if previous:
            prev=previous[-1]['question'].rstrip('.?!')
            recall=('네가 전에 “'+prev+'” 하던 게 생각나.' if c==0 else
                    '전에 “'+prev+'” 하신 말씀도 기억합니다.' if c==1 else
                    '언젠가 “'+prev+'” 하셨지요.' if c==2 else '맞다, 그때 “'+prev+'” 하셨죠!')
        events.append({**asdict(edge),'i':i,'c':c,'k':k,'reply':text,'recall':recall,
                       'confide':(edge.mood if alt else BEATS[i].private[c]) if trust>=3 else '', 'total':trust})
    return events


def graph(c):
    nodes={}
    for i,b in enumerate(BEATS):
        moves=options(i,c)
        nodes[f's{i}']=[f'r{i}-{k}' for k in range(len(moves))]
        for target in nodes[f's{i}']:
            nodes[target]=[f'm{i}']
        nodes[f'm{i}']=[f's{i+1}' if i<4 else 'end']
    nodes['end']=[]
    return nodes


def validate(nodes):
    visited=set()
    def dfs(key,path):
        if key in path or key not in nodes:
            raise ValueError('순환 또는 누락')
        visited.add(key)
        if key=='end':
            if nodes[key] or [n for n in path if n[0] in 'sm'] != [t+str(i) for i in range(5) for t in 'sm']:
                raise ValueError('필수 사건 순서')
            return 1
        if not nodes[key] or len(path)>15 or len(nodes[key])!=len(set(nodes[key])):
            raise ValueError('종료 불가 또는 중복')
        return sum(dfs(n,path+[key]) for n in nodes[key])
    count=dfs('s0',[])
    if set(nodes)!=visited:
        raise ValueError('미도달')
    return count


def export(i,c,edits=None):
    """Group four reactions into two pages of two. Numeric IDs, per-episode completion."""
    b=BEATS[i]
    base=10000+(i*4+c)*100
    output={}
    def emit(key,body,links):
        output[key]=dict(storyTitle=b.title,charId=c+1,characterName=CAST[c].name,header=b.title,
                         content=body,charVideo=None,videoUrl=None,
                         reactions=[dict(text=q,nextId=n) for q,n in links])
    links=[]
    for k,e in enumerate(options(i,c)):
        key=base+10+k
        links.append((e.question,key))
        emit(key,(edits or {}).get(f'{i}-{c}-{k}',e.reply)+'\n'+e.bridge,[('계속',base+90)])
    if len(links)>2:
        emit(base+1,b.lines[c],links[:2])
        emit(base+2,b.lines[c],links[2:])
        links=[('첫 두 선택 보기',base+1),('다른 두 선택 보기',base+2)]
    emit(base,b.lines[c],links)
    emit(base+90,b.consequence,[('마무리',None)])
    return dict(firstContentId=base,contents=output)


def verify_edits(edits):
    errors=[]
    for c in range(4):
        validate(graph(c))
        for i,b in enumerate(BEATS):
            lines=set()
            for k,e in enumerate(options(i,c)):
                key=f'{i}-{c}-{k}'
                s=edits.get(key,e.reply)
                flags=check(i,c,e.question,s,b.lines[c])
                if s in lines or s in (e.bridge,b.consequence) or (i<4 and s==BEATS[i+1].lines[c]):
                    flags.append('연결부 반복')
                lines.add(s)
                if flags:
                    errors.append(dict(key=key,flags=flags))
    return errors
