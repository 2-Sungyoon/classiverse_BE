"""Adapt the original single-turn manuscript into two short arcs per perspective."""
import json
from functools import lru_cache
from pathlib import Path

from book import BEATS, CONTEXT
from branches import options
from scene_context import ACTORS, SCENES, perspective


@lru_cache(maxsize=1)
def _lines():
    path = Path(__file__).resolve().parents[1] / 'books' / 'pride-and-prejudice' / 'continuations.json'
    return json.loads(path.read_text(encoding='utf-8'))


def make_graph(chapter, actor):
    i, c = SCENES.index(chapter), ACTORS.index(actor)
    beat = BEATS[i]
    view = perspective(i, c)
    facts = [e.id for e in view.events]
    edges = options(i, c)
    part = _lines()[chapter][actor]
    nodes = []

    def choice(label, target, trust=0):
        return dict(label=label, to=target, trust=trust)

    def put(key, text, routes, mood='차분함', common=False, refs=None):
        nodes.append(dict(id=key, text=text, choices=routes, mood=mood, common=common,
                          facts=list(refs or facts)))

    def onward(key, label='계속'):
        return [choice(label, key)]

    put('setting', CONTEXT[i][c], onward('voice', '이야기 듣기'), '도입', True)
    put('voice', beat.lines[c], [choice(edge.question, f'reply{j}', edge.trust)
                                for j, edge in enumerate(edges[:2])], beat.private[c])
    for j, edge in enumerate(edges[:2]):
        refs = [e.id for e in view.supporting_events(view.goals[j])]
        put(f'reply{j}', edge.reply, onward(f'after{j}'), edge.mood, refs=refs)
        put(f'after{j}', edge.bridge, onward('turn'), edge.mood, refs=refs)
    put('turn', part['turn'], onward('pause'), '전환', True)
    put('pause', part['pause'], onward('question'), '생각에 잠김')
    put('question', part['question'], [choice(r[0], f'answer{j}', 2-j)
                                       for j, r in enumerate(part['routes'])], beat.private[c])
    for j, (_, line) in enumerate(part['routes']):
        put(f'answer{j}', line, onward('return'), ('솔직함', '생각에 잠김')[j])
    put('return', part['return'], onward('close'), '전환', True)
    put('close', part['close'], onward('end', '마지막 한마디'), beat.private[c])
    put('end', part['end'], [], '여운', True)
    return dict(start='setting', nodes=nodes)
