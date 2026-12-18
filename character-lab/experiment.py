import json, time, statistics, re
from dialogue import *


def run(versions=('v1','v2')):
    from editor import korean
    cases=[(1,q,s) for q in (WHY,CHANCE) for s in (17,29)]
    cases.extend((c,q,17) for c in range(4) for q in QUESTIONS+[FUTURE])
    rows=[]
    for c,q,s in cases:
        for v in versions:
            prompt=make_prompt(0,c,q,v)
            if q==CHANCE:
                prompt+=' 앞선 대화에서 계속 그분에게 눈길이 갔다고 말했다.'
            start=time.perf_counter()
            try:
                answer=generate(prompt,q,s)
                flags=(korean if v=='v3' else check)(0,c,q,answer)
            except Exception as e:
                answer,flags='',[type(e).__name__]
            rows.append(dict(v=v,char=c+1,q=q,seed=s,raw=answer,flags=flags,
                             ms=round(1000*(time.perf_counter()-start))))
            print(v,c,s,answer[:54],flags,flush=True)
            if len(rows)==2 and not any(x['raw'] for x in rows):
                raise RuntimeError('로컬 모델을 확인하세요.')
    return dict(model=MODEL,options=OPTIONS,rows=rows)


if __name__=='__main__':
    import sys
    target=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'private/replay.json'
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(run(('v3',) if '--v3' in sys.argv else ('v1','v2')),ensure_ascii=False,indent=2))
