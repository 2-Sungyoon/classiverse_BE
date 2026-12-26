"""A single local inference slot and two waiting slots. No DB handles in workers."""
from concurrent.futures import ThreadPoolExecutor, wait
from contextvars import ContextVar
from dataclasses import dataclass, field
from threading import BoundedSemaphore, Event, Lock
from time import monotonic

from quality.operations import mark

POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix='ollama')
ROOM = BoundedSemaphore(3)
ACTIVE = {}
MUTEX = Lock()
CURRENT = ContextVar('generation', default=None)


class InFlight(RuntimeError):
    pass


class Unavailable(RuntimeError):
    pass


@dataclass
class Job:
    expires: float
    cancelled: Event = field(default_factory=Event)
    digest: str = ''
    calls: int = 0
    started: float | None = None
    finished: float | None = None
    phase: str = '대기'

    def remaining(self):
        if self.cancelled.is_set():
            raise Unavailable('생성 취소')
        left = self.expires - monotonic()
        if left <= 0:
            raise Unavailable('생성 시간 초과')
        return left


def cancel(key):
    with MUTEX:
        job = ACTIVE.get(key)
        if job:
            job.cancelled.set()
        return bool(job)


def execute(key, seconds, fn):
    enqueued = monotonic()
    job = Job(enqueued+seconds)
    mark(phase='요청 접수')
    with MUTEX:
        if key in ACTIVE:
            raise InFlight('같은 요청이 진행 중입니다.')
        if not ROOM.acquire(False):
            raise Unavailable('로컬 생성 대기열이 가득 찼습니다.')
        ACTIVE[key] = job

    def work():
        token = CURRENT.set(job)
        try:
            job.started = monotonic()
            job.remaining()
            result = fn()
            job.remaining()
            return result
        finally:
            job.finished = monotonic()
            CURRENT.reset(token)

    def finished(_):
        with MUTEX:
            ACTIVE.pop(key, None)
            ROOM.release()

    try:
        future = POOL.submit(work)
    except RuntimeError:
        finished(None)
        raise Unavailable('생성기 종료 중')
    future.add_done_callback(finished)
    try:
        while not future.done():
            wait((future,), timeout=min(.2, job.remaining()))
        job.remaining()
        return future.result(), job
    except Unavailable as exc:
        # Only a queued job can be removed. Running work owns its slot until exit.
        job.cancelled.set()
        future.cancel()
        job.phase = str(exc)
        raise
    finally:
        end = job.finished or monotonic()
        mark(queue=round(1000*((job.started or end)-enqueued)), calls=job.calls,
             generation=round(1000*(end-job.started)) if job.started else None, phase=job.phase)
