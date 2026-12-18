"""Restricted, local generative selection of a response plan. Independent of free text."""
import json, time, http.client
from dialogue import ROOT, MODEL, WHY, CHANCE, _call
from branches import OPENING
from functools import lru_cache

CASES=[
 (WHY,1),(CHANCE,2),('왜 하필 그런 식으로 거절했어?',1),
 ('친구한테 꼭 외모까지 평가해야 했어?',1),('그 발언을 한 까닭이 뭐죠?',1),
 ('계속 같은 쪽을 본 게 정말 어쩌다 그런 거야?',2),
 ('시선이 그 사람에게 간 건 일부러였지?',2),('그렇게 자꾸 눈이 마주치는 건 우연인가?',2),
 ('만약 베넷 양이 들었다면 사과할 거야?',3),('당사자가 들었으면 어쩌려고?',3),
 ('빙리는 어떤 친구야?',4),('오늘 저녁 식사는 어땠나요?',4)]
BRANCH={1:0,2:2,3:1}
ROUTER=(ROOT/'prompts/router.txt').read_text()


@lru_cache(maxsize=128)
def route(q):
    conn=http.client.HTTPConnection('127.0.0.1',11434,timeout=30)
    try:
        tags=json.loads(_call(conn,'GET','/api/tags',None))
        if not any(m['name']==MODEL and m.get('size',0)>100000000 and not m.get('remote_host') and
                   'cloud' not in MODEL for m in tags['models']):
            raise ValueError('로컬 모델 미설치')
        prompt=f'<|im_start|>system\n{ROUTER}<|im_end|>\n<|im_start|>user\n{q}<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n'
        params=dict(model=MODEL,raw=True,stream=False,prompt=prompt,format={'type':'integer','enum':[1,2,3,4]},
                    options=dict(temperature=0,num_predict=4,seed=17,num_ctx=2048))
        reply=json.loads(_call(conn,'POST','/api/generate',json.dumps(params).encode()))
        n=int(reply['response'].strip())
        if n not in range(1,5):
            raise ValueError('unknown')
        return n
    finally:
        conn.close()


def run():
    rows=[]
    for q,target in CASES:
        start=time.perf_counter()
        try:
            got=route(q)
        except (OSError,ValueError,KeyError,http.client.HTTPException):
            got=0
        text=OPENING[1][BRANCH[got]][1] if got in BRANCH else ''
        rows.append(dict(q=q,expected=target,actual=got,script=text,ms=round(1000*(time.perf_counter()-start))))
    return rows


if __name__=='__main__':
    print(json.dumps(run(),ensure_ascii=False,indent=2))


def korean_route(q):
    """Narrow deterministic rules for the ballroom, not a general classifier."""
    import re
    t=re.sub(r'[^가-힣]','',q)
    if re.search(r'사과(?:하|할|해|를드|드|해야|안)|미안|상처|(?:당사자|그분|본인|베넷양|엘리자베스|리지).{0,6}(?:들었|들으셨|듣|들리)|들었다면|들으셨다면',t):
        return 3
    if re.search(r'우연히.{0,15}(들|만나|만났|줍|주웠)',t):
        return 4
    if re.search(r'우연|눈길|시선|눈이마주|쳐다|계속.*(봐|보|본)',t):
        return 2
    if re.search(r'왜.*(말|저렇게|거절|그렇)|까닭|이유|외모.*평|품평|춤.*거절',t):
        return 1
    return 4
