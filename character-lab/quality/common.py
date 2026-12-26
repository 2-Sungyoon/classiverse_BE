"""Shared input boundaries for local, pseudonymous review work."""
import re
import unicodedata

CONTACT = re.compile(r'[\w.+-]+@[\w.-]+[.]\w+|(?:\+?82[- ]?|0)1[016789][ -]?\d{3,4}[ -]?\d{4}|\d{6}[- ][1-8]\d{6}')


def compact(raw):
    # Keep negation and meaningful particles. Never use this string for display or training.
    return ''.join(c for c in unicodedata.normalize('NFC', raw).casefold()
                   if unicodedata.category(c)[0] not in 'ZPC')


def text(value, limit):
    if not isinstance(value, str) or not compact(value) or len(value) > limit:
        raise ValueError('필수 항목과 입력 길이를 확인해 주세요.')
    if CONTACT.search(value) or any(c not in '\n\r' and unicodedata.category(c) in ('Cc', 'Cf', 'Cs') for c in value):
        raise ValueError('연락처, 개인 식별번호 또는 숨은 제어 문자는 저장할 수 없습니다.')
    return value


def operator(value):
    if not isinstance(value, str) or not re.fullmatch('[A-Za-z][A-Za-z0-9_-]{1,23}', value):
        raise ValueError('검토용 가명 코드를 영문으로 시작하는 2~24자로 입력하세요.')
    return value.lower()

