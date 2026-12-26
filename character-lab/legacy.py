"""Read a detached FE data tree. No network, no inherited runtime."""
import json, sys
from collections import defaultdict
from pathlib import Path


def read(path):
    return json.loads(path.read_text())


def inspect(root):
    results = []
    for path in sorted((root / 'story-viewpoints').glob('*.json')):
        ep = path.stem
        for who in read(path)['introductions']:
            c = who['charId']
            folder = root / 'story-content' / ep / str(c)
            scenes = {int(p.stem):read(p) for p in folder.glob('*.json')}
            seen, paths, errors, same = set(), [], [], []
            incoming = defaultdict(set)
            for key, node in scenes.items():
                if node['charId'] != c or node['characterName'] != who['characterName']:
                    errors.append(['identity', key])
                edges = node['reactions']
                if len(edges)>1 and len(set(r.get('nextId') for r in edges)) == 1:
                    same.append(key)
                for r in edges:
                    if r.get('nextId') is not None:
                        incoming[r.get('nextId')].add(key)

            def walk(key, stack):
                if key is None:
                    paths.append(stack)
                elif key in stack or key not in scenes or not scenes[key]['reactions']:
                    errors.append(['cycle/missing/dead', stack+[key]])
                else:
                    seen.add(key)
                    for r in scenes[key]['reactions']:
                        walk(r.get('nextId'), stack+[key])
            walk(who['firstContentId'], [])
            complete = root / 'story-complete' / f'{ep}_{c}.json'
            if not complete.exists() or read(complete)['characterName'] != who['characterName']:
                errors.append('completion')
            results.append(dict(episode=ep, char=c, nodes=len(scenes), paths=paths,
                                unique=len(set(map(tuple,paths))), same=same,
                                merges=sorted(k for k,v in incoming.items() if len(v)>1),
                                errors=errors, unreachable=sorted(set(scenes)-seen)))
    return results


if __name__ == '__main__':
    print(json.dumps(inspect(Path(sys.argv[1])),ensure_ascii=False,indent=1))
