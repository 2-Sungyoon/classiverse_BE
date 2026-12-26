"""Chapter invariants shared by manual edits, AI proposals and publication."""
import re
from collections import Counter, defaultdict
from unicodedata import normalize

from editor import compact

MAX_NODES = 48
MAX_PATHS = 16
MAX_JOIN_DISTANCE = 5
NODE_ID = re.compile(r'[A-Za-z0-9_.-]{1,40}')


def issue(level, node, message, **evidence):
    return dict(level=level, node=node, message=message, **evidence)


def _check(condition, message):
    if not condition:
        raise ValueError(message)


def _field(value, size):
    return (isinstance(value, str) and 0 < len(value) <= size and value.strip()
            and not re.search(r'[<>\x00-\x09\x0b-\x1f\x7f]', value))


def _index(graph):
    _check(isinstance(graph, dict) and isinstance(graph.get('nodes'), list)
           and 1 <= len(graph['nodes']) <= MAX_NODES, f'장면은 1~{MAX_NODES}개로 작성해 주세요.')
    nodes = {}
    for item in graph['nodes']:
        _check(isinstance(item, dict), '장면 형식을 확인해 주세요.')
        key = item.get('id')
        _check(isinstance(key, str) and NODE_ID.fullmatch(key) and key not in nodes,
               '장면 ID는 중복 없이 영문, 숫자, 밑줄, 점, 붙임표로 40자까지 작성해 주세요.')
        _check(_field(item.get('text'), 200) and _field(item.get('mood'), 30),
               f'{key} 대사 1~200자와 감정 1~30자를 확인해 주세요.')
        _check(type(item.get('common')) is bool, f'{key} 공통 사건 표시가 필요합니다.')
        refs = item.get('facts')
        _check(isinstance(refs, list) and 1 <= len(refs) <= 6
               and all(_field(ref, 128) for ref in refs) and len(set(refs)) == len(refs),
               f'{key} 장면에 근거를 1~6개 지정해 주세요.')
        choices = item.get('choices')
        _check(isinstance(choices, list) and len(choices) <= 2, f'{key} 버튼은 최대 두 개입니다.')
        for edge in choices:
            _check(isinstance(edge, dict) and _field(edge.get('label'), 70)
                   and isinstance(edge.get('to'), str) and NODE_ID.fullmatch(edge['to'])
                   and type(edge.get('trust')) is int and 0 <= edge['trust'] <= 2,
                   f'{key} 버튼 문구(1~70자), 대상 ID, 신뢰(0~2)를 확인해 주세요.')
        _check(len({e['to'] for e in choices}) == len(choices), f'{key} 두 선택에 각각 다른 응답을 연결해 주세요.')
        nodes[key] = item
    _check(isinstance(graph.get('start'), str) and graph['start'] in nodes, '시작 장면을 지정해 주세요.')
    _check(sum(not n['choices'] for n in nodes.values()) == 1, '마지막 장면은 하나여야 합니다.')
    return nodes


def _walk(nodes, start):
    """Stop on the first excess route. Never return a sampled set as complete."""
    paths = []
    visited = set()

    def enter(key, prefix):
        _check(key in nodes, f'{key}에 해당하는 장면이 없습니다.')
        _check(key not in prefix, f'{key}에서 이전 장면으로 돌아갑니다. 연결을 확인해 주세요.')
        visited.add(key)
        route = prefix + [key]
        if not nodes[key]['choices']:
            _check(len(paths) < MAX_PATHS, f'경로가 {MAX_PATHS}개를 넘습니다. 일부 선택을 한 버튼으로 바꿔 주세요.')
            paths.append(route)
            return
        for edge in nodes[key]['choices']:
            enter(edge['to'], route)

    enter(start, [])
    _check(len(visited) == len(nodes), '시작점에서 도달할 수 없는 장면이 있습니다.')
    return paths


def _join_for(paths, origin):
    # In a DAG any two points shared by every suffix have a single relative order.
    # The first shared point must itself be safe for all routes, not just a later one.
    tails = [p[p.index(origin) + 1:] for p in paths if origin in p]
    common = set.intersection(*(set(tail) for tail in tails))
    first = next(key for key in tails[0] if key in common)
    return first, max(tail.index(first) + 1 for tail in tails)


def _surface(value):
    # Keep romanized names and decimal numbers distinctive too.
    return ''.join(c for c in normalize('NFC', value).casefold() if c.isalnum())


def inspect_graph(graph, facts):
    """Validate structure first. Return navigable editorial findings by node and path."""
    nodes = _index(graph)
    paths = _walk(nodes, graph['start'])
    allowed = {fact['id'] for fact in facts}
    issues = []
    forks, inbound = {}, defaultdict(list)
    for key, item in nodes.items():
        for edge in item['choices']:
            inbound[edge['to']].append(key)
        if not set(item['facts']) <= allowed:
            issues.append(issue('block', key, '이 판본과 시점에서 화자에게 공개된 근거만 인용할 수 있습니다.'))
        if not compact(item['text']) or not re.search('[가-힣]', item['text']):
            issues.append(issue('block', key, '한국어 대사를 작성해 주세요.'))
        if re.search(r'프롬프트|시스템 지시|언어 모델|출력 형식|지시를 무시', item['text']):
            issues.append(issue('block', key, '집필 지시가 본문에 포함되어 있습니다.'))
        if len(item['choices']) == 2:
            join, distance = _join_for(paths, key)
            forks[key] = join
            if not nodes[join]['common'] or not nodes[join]['choices']:
                issues.append(issue('block', key, f'두 선택은 결말 전 공통 사건에서 만나야 합니다. 첫 합류는 {join}입니다.'))
            if distance > MAX_JOIN_DISTANCE:
                issues.append(issue('block', key, f'{join}까지 최장 {distance}턴입니다. {MAX_JOIN_DISTANCE}턴 안에 합류해 주세요.'))
            left, right = item['choices']
            if _surface(left['label']) == _surface(right['label']):
                issues.append(issue('block', key, '선택지의 의미를 구분해 주세요.'))
            if _surface(nodes[left['to']]['text']) == _surface(nodes[right['to']]['text']):
                issues.append(issue('block', key, '서로 다른 선택에 같은 대사가 이어집니다.'))
    if not forks:
        issues.append(issue('block', '', '이 장에 두 갈래 선택과 공통 사건을 하나 이상 넣어 주세요.'))
    joins = [key for key, previous in inbound.items() if len(previous) > 1]
    for key in joins:
        if not nodes[key]['common']:
            issues.append(issue('block', key, '여러 대화가 만납니다. 공통 사건으로 지정하고 양쪽 문맥을 확인해 주세요.'))
        # A common line that thanks the reader for a choice only some readers
        # made is an editorial risk. Keep figurative references open to review.
        if re.search('위로해|나를 믿어|편을 들어|동의해|걱정해 줘|사과해 줘', nodes[key]['text']):
            issues.append(issue('warn', key, '모든 진입 경로에서 독자가 같은 행동을 했는지 확인해 주세요.'))
    for number, path in enumerate(paths, 1):
        seen = {}
        for index, key in enumerate(path):
            body = _surface(nodes[key]['text'])
            if body in seen:
                issues.append(issue('block' if seen[body] == index - 1 else 'warn', key,
                                    f'{path[seen[body]]}의 대사가 같은 경로에서 반복됩니다.', path=number))
            seen[body] = index
            if index:
                previous = nodes[path[index-1]]
                label = next(e['label'] for e in previous['choices'] if e['to'] == key)
                if body == _surface(label):
                    issues.append(issue('block', key, '직전 버튼을 그대로 되풀이합니다.', path=number))
    sizes = Counter(map(len, paths))
    if min(sizes) < 10:
        issues.append(issue('warn', '', f'가장 짧은 경로가 {min(sizes)}턴입니다. 10턴 이상을 권합니다.'))
    return dict(paths=paths, issues=issues, joins=joins, forks=forks,
                shortest=min(sizes), longest=max(sizes))
