"""One bounded dialogue controller. The caller alone owns story and DB writes."""
from dataclasses import dataclass
from functools import partial

from book import BEATS, CAST
from branches import options
from dialogue import OFF, FALLBACK, BOUNDARY, REFUSE, generate, intent, propose
from editor import guard, korean, scripted
from routing import BRANCH, korean_route


@dataclass(frozen=True)
class Turn:
    episode: int
    actor: int
    question: str
    alternate: bool
    opening: str
    choices: tuple
    chats: tuple

    @classmethod
    def from_history(cls, i, c, q, alt, opening, events, messages):
        # Server queries already scope by mode and actor. Limit the prompt and
        # ignore echoes so that asking for a reminder cannot crowd out dialogue.
        choices = tuple(r for r in events if r['c'] == c and r['i'] < i)[-2:]
        chats = tuple(r for r in messages if r['episode'] <= i and intent(r['q']) != 'memory')[-3:]
        return cls(i, c, q, alt, opening, choices, chats)

    def conversation(self):
        # Every chapter closes with a selection, after that chapter's chats.
        entries = [(m['episode'], 0, m['q'], m['answer']) for m in self.chats]
        entries += [(r['i'], 1, r['question'], r['reply']) for r in self.choices]
        return [dict(장면=n+1, 독자=q, 응답=a) for n, _, q, a in sorted(entries, key=lambda x:x[:2])]


def answer(turn, edits, live=False, provider=None):
    i, c, q = turn.episode, turn.actor, turn.question
    mode = '가상' if turn.alternate else '원작'
    context = f'{mode} {i+1}화 / {CAST[c].name}'
    recall = f'같은 인물의 선택 {len(turn.choices)}개, 대화 {len(turn.chats)}개'

    def finish(text, source, route, attempts=(), flags=()):
        # Send only stage summaries. Rejected output and internal prompts stay
        # out of the reader response and the persistent conversation.
        checks = [f"{n}차 " + (', '.join(row['flags']) or '규칙 경고 없음')
                  for n, row in enumerate(attempts, 1)]
        trace = dict(scene=context, memory=recall, route=route, calls=len(attempts),
                     checks=checks or list(flags), result=source, held=not bool(text))
        return dict(text=text, source=source, trace=trace)

    protected = guard(i, c, q, turn.choices, turn.chats)
    if protected:
        routes = {FALLBACK[c]:'이후 사건 비공개', OFF[c]:'관찰 또는 작품 범위 밖',
                  REFUSE[c]:'역할 보호', BOUNDARY[c]:'관계 경계'}
        route = routes.get(protected, '이전 발화 회상')
        return finish(protected, '기억 회상' if route == '이전 발화 회상' else '경계 규칙', route)

    edges = options(i, c, turn.alternate)
    k = next((n for n, edge in enumerate(edges) if edge.question == q), None)
    route = '선택지 문장 일치'
    if not turn.alternate and (i, c) == (0, 1):
        if k is None:
            k = BRANCH.get(korean_route(q))
        if k is not None:
            route = ('춤을 거절한 이유', '발언을 들었을 가능성', '시선과 우연', '빙리의 권유')[k]
    if k is not None:
        key = f'{i}-{c}-{k}'
        revised = not turn.alternate and key in edits
        line = edits[key] if revised else edges[k].reply
        flags = korean(i, c, edges[k].question, line, turn.opening, edges[k].bridge)
        return finish(line, '승인한 대사' if revised else '장면별 편집 대사', route, flags=flags)

    fallback = OFF[c] if turn.alternate else scripted(i, c, q)
    if not live:
        return finish(fallback, '집필 예문' if fallback != OFF[c] else '범위 안내', '자유 질문')

    mood = '조심스러운 상상' if turn.alternate else BEATS[i].private[c]
    if turn.choices:
        mood += ' / 앞선 반응 ' + turn.choices[-1]['mood']
    conversation = turn.conversation()
    prior = conversation[-1]['응답'] if conversation else turn.opening

    def check_candidate(i, c, q, line, prior):
        flags = korean(i, c, q, line, prior)
        if line.strip() == turn.opening.strip():
            flags.append('첫 대사 반복')
        return sorted(set(flags))

    result = propose(i, c, q, version='v3', mood=mood, line=turn.opening,
                     memory='독자 메시지에 첨부한 대화만 참조' if conversation else '',
                     variant=turn.alternate, prior=prior, review=check_candidate,
                     provider=provider or partial(generate, conversation=conversation))
    if not result['text'] and fallback != OFF[c]:
        return finish(fallback, '생성 보류 후 집필 예문', '자유 질문', result['attempts'])
    return finish(result['text'], result['source'], '자유 질문', result['attempts'])
