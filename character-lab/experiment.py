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
                flags=(korean if v in ('v3','v4') else check)(0,c,q,answer)
            except Exception as e:
                answer,flags='',[type(e).__name__]
            rows.append(dict(v=v,char=c+1,q=q,seed=s,raw=answer,flags=flags,
                             ms=round(1000*(time.perf_counter()-start))))
            print(v,c,s,answer[:54],flags,flush=True)
            if len(rows)==2 and not any(x['raw'] for x in rows):
                raise RuntimeError('로컬 모델을 확인하세요.')
    return dict(model=MODEL,options=OPTIONS,rows=rows)


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('path', type=Path, nargs='?', default=ROOT/'private/replay.json')
    choice = parser.add_mutually_exclusive_group()
    for version in ('v3', 'v4'):
        choice.add_argument('--'+version, dest='version', action='store_const', const=version)
    args = parser.parse_args()
    target = args.path
    target.parent.mkdir(parents=True, exist_ok=True)
    result = run((args.version,) if args.version else ('v1','v2'))
    with target.open('x', encoding='utf-8') as file:
        json.dump(result,file,ensure_ascii=False,indent=2)
