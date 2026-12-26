"""The quality console never opens reader.sqlite or calls the model."""
from contextlib import closing
import sqlite3
from . import operations, korean, records, calendar_tool


class InvalidRequest(ValueError):
    pass


MODULES = {'records': records, 'korean': korean, 'calendar': calendar_tool, 'operations': operations}


def process(path, request):
    module = request.get('module')
    action = request.get('action')
    payload = request.get('payload', {})
    if not isinstance(module,str) or not isinstance(action,str) or not isinstance(payload,dict):
        raise InvalidRequest('작업과 요청 자료를 확인하세요.')
    if module == 'scenes' and action == 'list':
        from scene_context import scene_catalog
        return scene_catalog()
    if module not in MODULES:
        raise InvalidRequest('등록되지 않은 작업입니다.')
    path.parent.mkdir(exist_ok=True)
    with closing(sqlite3.connect(path, timeout=4)) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('PRAGMA secure_delete=ON')
        try:
            with db:
                db.execute('BEGIN IMMEDIATE')
                return MODULES[module].dispatch(db, action, payload)
        except ValueError as exc:
            raise InvalidRequest(str(exc)) from exc
        except sqlite3.IntegrityError as exc:
            raise InvalidRequest('이미 처리됐거나 기준에 맞지 않는 요청입니다. 최신 기록을 다시 열어 주세요.') from exc

