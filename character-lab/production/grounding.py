"""Select and cite only the last completed path in the current reader scope."""
import re
from unicodedata import normalize

from repository import dump


class UnverifiedQuote(ValueError):
    pass


def _pairs(text):
    # Consecutive letters let Korean inflections share a stem without a tokenizer.
    words = re.findall(r'[^\W_]+', normalize('NFC', text).casefold())
    return {word[i:i+2] for word in words for i in range(len(word)-1)}


def window(payload, episode, budget):
    """Fill the model input in reading order. Drop low-overlap lines only if needed."""
    lines = episode['lines'][:] if episode else []
    choices = episode['choices'][:] if episode else []
    data = dict(payload, 대사=lines, 선택=choices)
    terms = _pairs(payload['질문'])
    while len(dump(data).encode()) > budget:
        if len(lines) > 1:
            # Always keep the closing scene. Among ties, remove older lines first.
            i = min(range(len(lines)-1), key=lambda j: len(terms & _pairs(lines[j])))
            lines.pop(i)
        elif choices:
            choices.pop(0)
        else:
            raise ValueError('대화 문맥 한도')
    return data


def cite(episode, shown, kind, quote):
    """Bind the model's verbatim quote to one server-owned, one-based position."""
    if not episode or kind not in ('대사', '선택'):
        raise UnverifiedQuote()
    original = episode['lines' if kind == '대사' else 'choices']
    matches = [(index, text) for index, text in enumerate(original, 1) if quote in text]
    if len(matches) != 1:
        raise UnverifiedQuote()
    position, text = matches[0]
    length = sum(ch.isalnum() for ch in quote)
    if text not in shown[kind] or length < 2 or (length < 4 and quote != text.strip()):
        raise UnverifiedQuote()
    return dict(kind=kind, position=position, text=text, revision=episode['revision'])
