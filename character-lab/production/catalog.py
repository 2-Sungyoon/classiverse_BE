"""Versioned book manifests. Select a speaker's evidence before any retrieval."""
from copy import deepcopy
from dataclasses import asdict
from functools import lru_cache
import json
from pathlib import Path
import re

from book import BEATS, CAST
from scene_context import ACTORS, SCENES, WORK, EDITION, perspective


ROOT = Path(__file__).resolve().parents[1] / 'books'
KEY = re.compile(r'[a-zA-Z0-9_-]{1,64}')


@lru_cache(maxsize=128)
def _load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def _austen(book):
    # Keep the original manuscript authoritative; avoid copying the same events
    # into two competing files. Other book packs are entirely data-driven.
    book['actors'] = [
        dict(id=key, name=person.name, voice=person.voice, desire=person.desire,
             guard=person.guard, address=person.address, wrong=person.wrong,
             examples=list(person.examples))
        for key, person in zip(ACTORS, CAST, strict=True)
    ]
    book['chapters'] = [
        dict(id=key, title=beat.title, summary=book['teasers'][key], actors=list(ACTORS))
        for key, beat in zip(SCENES, BEATS, strict=True)
    ]


def _keys(rows):
    keys = [row['id'] for row in rows]
    if not keys or len(set(keys)) != len(keys) or not all(KEY.fullmatch(k) for k in keys):
        raise ValueError('작품 안에서 비어 있거나 중복된 식별자를 확인해 주세요.')
    return keys


@lru_cache(maxsize=1)
def _library():
    active = {}
    for path in sorted(ROOT.glob('*/*/book.json')):
        book = deepcopy(_load(path))
        if not book.get('active', True):
            continue
        key, edition = book['id'], book['edition']
        if (not KEY.fullmatch(key) or not KEY.fullmatch(edition)
                or path.parent != ROOT / key / edition or key in active):
            raise ValueError('책 경로와 판본 식별자 또는 중복 활성 판본을 확인해 주세요.')
        if (key, edition) == (WORK, EDITION):
            _austen(book)
        cast, order = _keys(book['actors']), _keys(book['chapters'])
        for chapter in book['chapters']:
            names = chapter['actors']
            if not names or len(names) != len(set(names)) or not set(names) <= set(cast):
                raise ValueError('챕터의 등장인물을 확인해 주세요.')
        members = set(cast) | set(book.get('supporting', {}))
        for link in book['relations']:
            if (not {link['from'], link['to']} <= members or not link['type']
                    or link['revealFrom'] not in order):
                raise ValueError('인물 관계 또는 공개 시점을 확인해 주세요.')
        active[key] = book
    return active


def list_books():
    return deepcopy(list(_library().values()))


def lookup(work, *, editable=False):
    """Reader internals borrow a manifest. Editors get an isolated copy of one book."""
    book = _library().get(work) if isinstance(work, str) else None
    if book is None:
        raise ValueError('작품과 시점 정보를 다시 선택해 주세요.')
    return deepcopy(book) if editable else book


def _scope(book, chapter, actor):
    key, edition = book['id'], book['edition']
    entry = _library().get(key)
    if not entry or entry['edition'] != edition:
        raise ValueError('활성 판본을 찾을 수 없습니다.')
    part = next((c for c in entry['chapters'] if c['id'] == chapter), None)
    if not part or actor not in part['actors']:
        raise ValueError('이 회차에 등록된 인물을 선택해 주세요.')
    return ROOT / key / edition


def _original(book):
    return (book['id'], book['edition']) == (WORK, EDITION)


def base_graph(book, chapter, actor):
    path = _scope(book, chapter, actor)
    if _original(book):
        from production.austen import make_graph
        return make_graph(chapter, actor)
    return deepcopy(_load(path / f'{chapter}-{actor}.json'))


def relations(book, chapter, actor):
    _scope(book, chapter, actor)
    order = [x['id'] for x in book['chapters']]
    available = order[:order.index(chapter) + 1]
    return [dict(edge) for edge in book['relations']
            if actor in (edge['from'], edge['to']) and edge['revealFrom'] in available]


def limit(book, chapter, actor):
    path = _scope(book, chapter, actor)
    if _original(book):
        return perspective(SCENES.index(chapter), ACTORS.index(actor)).limit
    return _load(path / 'evidence.json')[chapter]['limits'][actor]


def facts(book, chapter, actor):
    """A source chapter can be later than the depicted moment (a recollection).
    Only a curated observation is visible then, never the original future text.
    IDs are meaningful inside a work + edition + chapter + speaker tuple.
    """
    path = _scope(book, chapter, actor)
    boundary = limit(book, chapter, actor)
    if _original(book):
        events = perspective(SCENES.index(chapter), ACTORS.index(actor)).events
        records = [dict(id=e.id, text=e.description, knowledge=e.knowledge,
                        source=f'#1342 제{e.chapter}장', event=asdict(e)) for e in events]
    else:
        events = _load(path / 'evidence.json')[chapter]['events']
        records = [dict(id=e['id'], text=e['text'], knowledge=e['knowledge'][actor],
                        source=book['edition'] + ' ' + e['page'])
                   for e in events if actor in e['knowledge']]
    _keys(records)
    return [dict(row, kind='curated', limit=boundary) for row in records]
