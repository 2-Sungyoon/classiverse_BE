"""Bounded, local production. The caller owns the queue, revisions and publication."""
import json
import http.client
from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from dialogue import MODEL, OPTIONS, current_digest, generate
from draft_workflow import ids, obj, validate
from model_jobs import Unavailable
from repository import dump
from .review import MAX_NODES, inspect_graph, issue

CONTEXT_SIZE = 8192
BATCH = 5
REPAIRABLE = {'질문 불일치', '앞뒤 연결', '말투', '호칭', '감정 전환', '반복'}
CRITICAL = {'사건 주체', '시점', '관찰 범위', '미래 사건', '근거 충돌', '경로 혼동', '설정 모순'}


class EditorialHold(ValueError):
    """A controlled, actionable message. Never forward raw inference exceptions."""


def _text(limit):
    return dict(type='string', maxLength=limit)


def _references(candidates, size):
    return dict(ids(candidates), minItems=1, maxItems=min(len(candidates), size))


def _prompt(role):
    return (Path(__file__).parent / 'prompts' / f'{role}.txt').read_text(encoding='utf-8')


@lru_cache(maxsize=1)
def _rules_version():
    # 검토 형식과 인용, 모델 호출 규칙이 바뀐 배포에서는 이전 판정을 재사용하지 않는다.
    root = Path(__file__).resolve().parent.parent
    sources = ('production/workflow.py', 'production/review.py', 'draft_workflow.py',
               'dialogue.py', 'editor.py')
    return sha256(b'\0'.join((root / name).read_bytes() for name in sources)).hexdigest()


def review_policy():
    settings = [MODEL, OPTIONS, CONTEXT_SIZE, sorted(CRITICAL), sorted(REPAIRABLE),
                _rules_version(), _prompt('review')]
    return sha256(dump(settings).encode()).hexdigest()


def resume_key(scope, revision, graph, stamp, context, policy, review):
    """Only a clean, incomplete prefix of a failed review can cross the request boundary."""
    if not (review.get('method') == 'review' and review.get('status') == 'hold'
            and review.get('interrupted') and review.get('digest') and review.get('model') == MODEL):
        return None
    rows = review.get('assessments')
    paths = review.get('paths')
    if not (isinstance(rows, list) and isinstance(paths, list) and 0 < len(rows) < len(paths)):
        return None
    if any(not isinstance(row, dict) or row.get('path') != i or row.get('issues') != []
           or not isinstance(row.get('checks'), dict) for i, row in enumerate(rows, 1)):
        return None
    values = [scope, revision, graph, stamp, context, policy, review['digest'], paths, rows]
    return sha256(dump(values).encode()).hexdigest()


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def _ask(role, spec, data, tokens, seed=17):
    prompt = _prompt(role)
    source = _json(data)
    # Deliberately conservative for UTF-8 Korean. Never trim the start of an
    # incoming path just to make a long review fit the context window.
    if len((prompt + source).encode()) + tokens + 128 > CONTEXT_SIZE:
        raise EditorialHold('전체 문맥이 모델 한도를 넘습니다. 원고를 더 짧은 챕터로 나누거나 편집 요청을 줄여 주세요.')
    raw = generate(prompt, source, seed, schema=spec, tokens=tokens, context_size=CONTEXT_SIZE)
    result = json.loads(raw)
    # The original draft validator supports arrays of scalar IDs. Critiques
    # carry objects, so check their cardinality and validate each one separately.
    if role == 'review':
        if not isinstance(result, dict) or not isinstance(result.get('problems'), list):
            raise ValueError('검토 결과 형식')
        rows = result['problems']
        array = spec['properties']['problems']
        if len(rows) > array['maxItems']:
            raise ValueError('검토 목록 길이')
        for row in rows:
            validate(row, array['items'])
        validate(dict(result, problems=[]), spec)
    else:
        validate(result, spec)
    return result


def _material(context, nodes):
    # Only story material already cleared for this edition, chapter and POV.
    # A retrieval hit never grants access on its own.
    allowed = {f['id']: f for f in context['facts']}
    used = {ref for n in nodes.values() for ref in n['facts']}
    if not used <= allowed.keys():
        raise EditorialHold('화자에게 허용되지 않은 근거를 교체해 주세요.')
    hits = [f['id'] for f in context.get('evidence', []) if f['id'] in allowed][:5]
    refs = dict.fromkeys(hits + sorted(used))
    return {
        key: {k: allowed[key][k] for k in ('text', 'source', 'knowledge', 'quote') if k in allowed[key]}
        for key in refs
    }


def _setting(context):
    actor = context['actor']
    # Never send other characters' summaries or a future chapter into writing.
    return dict(work=context['book'], chapter=context['chapter']['title'],
                speaker={k: actor[k] for k in ('name', 'voice', 'desire', 'address', 'guard', 'wrong') if k in actor},
                example=next(iter(actor.get('examples', [])), ''),
                limit=context.get('limit', ''), relations=context.get('relations', []),
                previous=context.get('previous', ''))


def _script(nodes):
    return {key: [n['text'], n['mood'], [[e['label'], e['to']] for e in n['choices']]]
            for key, n in nodes.items()}


def _order(paths):
    # Longest prefix length gives a topological order, including an unequal
    # pair of branches which reaches a common beat at different depths.
    depth = {}
    for path in paths:
        for i, key in enumerate(path):
            depth[key] = max(i, depth.get(key, 0))
    return sorted(depth, key=depth.get)


def _split(graph, nodes, key, context):
    """Insert two response slots. The existing transition remains on both arms."""
    if key not in nodes or nodes[key]['common'] or len(nodes[key]['choices']) != 1:
        raise EditorialHold('공통 사건이 아닌 한 버튼 장면을 선택해 주세요.')
    original = nodes[key]['choices'][0]
    join = nodes[original['to']]
    if not join['choices']:
        raise EditorialHold('결말 바로 앞에는 두 갈래를 추가할 수 없습니다.')
    if len(nodes) + 2 > MAX_NODES:
        raise EditorialHold(f'두 응답을 추가하면 {MAX_NODES}개 장면을 넘습니다.')
    join['common'] = True
    origin = nodes[key]
    origin['choices'] = []
    added = []
    # Temporary slots are never returned or persisted before a complete write.
    counter = 0
    for side in ('첫째', '둘째'):
        while f'branch_{counter}' in nodes:
            counter += 1
        name = f'branch_{counter}'
        added.append(name)
        response = dict(id=name, text=side + ' 응답 집필 대기', common=False,
                        mood=origin['mood'], facts=origin['facts'][:],
                        choices=[dict(label=original['label'], to=join['id'], trust=0)])
        nodes[name] = response
        origin['choices'].append(dict(label=side + ' 선택 집필 대기', to=name, trust=original['trust']))
    index = graph['nodes'].index(origin) + 1
    graph['nodes'][index:index] = [nodes[name] for name in added]
    try:
        preview = inspect_graph(graph, context['facts'])
    except ValueError as exc:
        raise EditorialHold(str(exc)) from exc
    for entry in preview['issues']:
        if entry['level'] == 'block':
            raise EditorialHold(entry['message'])
    return added, preview


def _plan(nodes, targets, context, material, report, editable):
    scoped = {k: nodes[k]['facts'] for k in targets}
    schema = obj(strategy=_text(130), needs_editor={'type': 'boolean'},
                 fact_ids=obj(**{k: _references(refs, 6) for k, refs in scoped.items()}),
                 forks=obj(**{key: obj(a=_text(56), b=_text(56)) for key in editable}))
    payload = dict(**_setting(context), references=material, start=report['paths'][0][0],
                   script=_script(nodes), allowed=scoped,
                   choices=editable, joins=report['forks'], preference=context.get('instruction', ''))
    plan = _ask('plan', schema, payload, 900)
    if plan['needs_editor'] or not all(plan['fact_ids'].values()) or not plan['strategy'].strip():
        raise EditorialHold('기획에 필요한 근거가 부족합니다. 화자가 아는 사실과 장면별 출처를 확인해 주세요.')
    for key in editable:
        a, b = (plan['forks'][key][x].strip() for x in ('a', 'b'))
        if not a or not b or a == b or '집필 대기' in a + b:
            raise ValueError('선택지 구별')
        nodes[key]['choices'][0]['label'] = a
        nodes[key]['choices'][1]['label'] = b
    return plan


def _write(nodes, targets, context, material, plan, fixes=None):
    for offset in range(0, len(targets), BATCH):
        batch = targets[offset:offset+BATCH]
        allowed = {key: plan['fact_ids'][key] for key in batch}
        supplied = {rid: material[rid] for refs in allowed.values() for rid in refs}
        spec = obj(**{k: obj(text=_text(100), mood=_text(20), facts=_references(refs, 6))
                      for k, refs in allowed.items()})
        payload = dict(**_setting(context), references=supplied, allowed=allowed, strategy=plan['strategy'],
                       targets=batch, script=_script(nodes), preference=context.get('instruction', ''),
                       corrections=fixes or [])
        rows = _ask('write', spec, payload, 180 * len(batch), 29+offset if fixes else 17+offset)
        for key in batch:
            entry = rows[key]
            if (not entry['facts'] or not entry['text'].strip() or not entry['mood'].strip()
                    or '집필 대기' in entry['text'] + entry['mood']):
                raise ValueError('빈 대사 또는 근거')
            # Never accept a generated destination, affinity score or speaker.
            nodes[key].update(text=entry['text'].strip(), mood=entry['mood'].strip(), facts=entry['facts'])


def _proof(quote, sources):
    if not any(c.isalnum() for c in quote) or not any(quote in source for source in sources):
        raise EditorialHold('검토 인용이 해당 경로의 실제 문장과 일치하지 않습니다. 대사와 근거를 직접 확인해 주세요.')


def _review_path(nodes, path, number, forks, context, material, saved=None):
    selected = {}
    turns = []
    contrasts = {}
    for i, key in enumerate(path):
        n = nodes[key]
        label = ''
        if n['choices']:
            nxt = path[i+1]
            label = next(e['label'] for e in n['choices'] if e['to'] == nxt)
            if key in forks:
                selected[key] = (nxt, forks[key])
                other = next(e for e in n['choices'] if e['to'] != nxt)
                contrasts[key] = [other['label'], nodes[other['to']]['text']]
        turns.append([key, n['text'], n['mood'], n['facts'], label])
    problem = obj(node=dict(type='string', enum=path),
                  code=dict(type='string', enum=sorted(CRITICAL | REPAIRABLE)),
                  quote=_text(80), fix=_text(100))
    checks = obj(**{k: obj(reply=_text(60), join=_text(60)) for k in selected})
    schema = obj(checks=checks, overflow={'type': 'boolean'},
                 problems=dict(type='array', maxItems=4, items=problem))
    refs = {k: material[k] for k in dict.fromkeys(f for key in path for f in nodes[key]['facts'])}
    payload = dict(**_setting(context), references=refs,
                   columns=['장면', '화자 대사', '감정', '근거', '독자 선택'],
                   path=turns, reply_and_join=selected, unchosen=contrasts,
                   editorial_focus=context.get('instruction', ''))
    if saved is None:
        result = _ask('review', schema, payload, 960)
    else:
        # 인용한 답변과 합류 대사를 지금 읽는 경로에서 다시 확인한다.
        validate(saved['checks'], checks)
        result = dict(checks=saved['checks'], problems=[], overflow=False)
    findings = []
    for key, (reply, join) in selected.items():
        citation = result['checks'][key]
        _proof(citation['reply'], [nodes[reply]['text']])
        _proof(citation['join'], [nodes[join]['text']])
    for row in result['problems']:
        key = row['node']
        # Citing an unchosen sibling is not evidence against the active path.
        turn = turns[path.index(key)]
        _proof(row['quote'], (turn[1], turn[-1]))
        if not row['fix'].strip():
            raise ValueError('수정 사유 누락')
        findings.append(issue('block', key, row['code'] + ' — ' + row['fix'], code=row['code'],
                              path=number, quote=row['quote']))
    if result['overflow']:
        findings.append(issue('block', '', '추가 결함이 있습니다. 이 경로를 직접 검토해 주세요.', path=number))
    return dict(path=number, checks=result['checks'], issues=findings)


def _pending(total, verified, evaluate):
    for index in range(len(verified), total):
        yield evaluate(index)


def _assess(graph, context, material, report, resume=None):
    scan = inspect_graph(graph, context['facts'])
    scan['assessments'] = []
    # A complete, structurally valid manuscript remains editable if a later
    # review call fails. It stays on hold until ALL routes are accounted for.
    report.update(**scan, graph=graph)
    if not any(x['level'] == 'block' for x in scan['issues']):
        nodes = {n['id']: n for n in graph['nodes']}

        def evaluate(index, saved=None):
            return _review_path(nodes, scan['paths'][index], index + 1, scan['forks'],
                                context, material, saved)

        if resume and resume['paths'] == scan['paths']:
            try:
                digest = current_digest()
            except (OSError, ValueError, KeyError, TypeError, AttributeError, http.client.HTTPException):
                # 모델 확인을 못 한 재시도 때문에 기존 보류본을 덮지 않는다.
                raise Unavailable('검토에 사용한 로컬 모델을 확인할 수 없습니다.') from None
            if digest == resume['digest']:
                verified = [evaluate(i, saved) for i, saved in enumerate(resume['assessments'])]
                scan['assessments'].extend(verified)
                report['reused_paths'] = [row['path'] for row in verified]
        for row in _pending(len(scan['paths']), tuple(scan['assessments']), evaluate):
            scan['assessments'].append(row)
            scan['issues'].extend(row['issues'])
    return scan


def _repair_target(issues, targets):
    blocks = [x for x in issues if x['level'] == 'block']
    keys = {x['node'] for x in blocks}
    if (len(keys) == 1 and keys <= set(targets)
            and all(x.get('code') in REPAIRABLE for x in blocks)):
        return next(iter(keys))


def run(action, graph, context, node='', *, resume=None):
    """Run in the caller's model_jobs slot. Never opens a DB or publishes a draft."""
    if action not in ('generate', 'regenerate', 'branch', 'review'):
        raise ValueError('지원하지 않는 편집 작업입니다.')
    report = dict(graph=graph, **inspect_graph(graph, context['facts']), model=MODEL,
                  status='hold', attempts=[], assessments=[], plan=None, reused_paths=[])
    candidate = deepcopy(graph)
    nodes = {n['id']: n for n in candidate['nodes']}
    targets = [k for k in _order(report['paths']) if not nodes[k]['common']]
    if action == 'regenerate':
        if node not in targets:
            raise ValueError('공통 사건은 편집자가 직접 수정해 주세요.')
        targets = [node]
    stage = '근거 확인'
    try:
        shape = report
        editable = [key for key in targets if action == 'generate' and key in report['forks']]
        if action == 'branch':
            targets, shape = _split(candidate, nodes, node, context)
            editable = [node]
        material = _material(context, nodes)
        report['references'] = list(material)
        if action != 'review':
            if not targets:
                raise ValueError('편집 가능한 대사 없음')
            stage = '기획'
            plan = _plan(nodes, targets, context, material, shape, editable)
            report['plan'] = plan
            stage = '집필'
            _write(nodes, targets, context, material, plan)
            if all(n == nodes[n['id']] for n in graph['nodes']):
                report['issues'].append(issue('block', node, '원고와 동일합니다. 수정 방향을 구체화해 주세요.'))
                return report
        for attempt in range(2):
            stage = '경로 검토'
            scan = _assess(candidate, context, material, report, resume if action == 'review' else None)
            report['attempts'].append(dict(issues=scan['issues'][:], assessments=scan['assessments']))
            blocks = [x for x in scan['issues'] if x['level'] == 'block']
            if not blocks and len(scan['assessments']) == len(scan['paths']):
                report['status'] = 'ready'
                break
            key = _repair_target(blocks, targets)
            if attempt or action == 'review' or not key:
                break
            # A single bounded repair invalidates prior path judgments. Keep the
            # rejected node and original citations, then re-read every route.
            stage = '부분 재집필'
            report['attempts'][-1]['before'] = deepcopy(nodes[key])
            candidate = deepcopy(candidate)
            nodes = {n['id']: n for n in candidate['nodes']}
            _write(nodes, [key], context, material, plan, fixes=blocks[:4])
    except EditorialHold as exc:
        report['issues'].append(issue('block', node, str(exc)))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, http.client.HTTPException):
        if action == 'review' and stage == '경로 검토':
            report['interrupted'] = True
        report['issues'].append(issue('block', node, stage + '에서 모델 연결, 입력 길이, 출력 형식 또는 원문 인용을 확인하지 못했습니다. 수동 편집이 가능합니다.'))
    return report
