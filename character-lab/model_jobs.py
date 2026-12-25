"""A single local inference slot and two waiting slots. No DB handles in workers."""
from concurrent.futures import ThreadPoolExecutor, TimeoutError as WaitTimeout
from contextvars import ContextVar
from dataclasses import dataclass, field
from threading import BoundedSemaphore, Event, Lock
from time import monotonic

POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix='ollama')
ROOM = BoundedSemaphore(3)
ACTIVE = {}
MUTEX = Lock()
CURRENT = ContextVar('generation', default=None)


class Unavailable(RuntimeError):
    pass


@dataclass
class Job:
    expires: float
    cancelled: Event = field(default_factory=Event)
    digest: str = ''
    calls: int = 0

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
    job = Job(monotonic()+seconds)
    with MUTEX:
        if key in ACTIVE or not ROOM.acquire(False):
            raise Unavailable('로컬 생성 대기열이 가득 찼거나 같은 요청이 진행 중입니다.')
        ACTIVE[key] = job

    def work():
        token = CURRENT.set(job)
        try:
            job.remaining()
            result = fn()
            job.remaining()
            return result
        finally:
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
    while True:
        try:
            result = future.result(timeout=min(.2, job.remaining()))
            job.remaining()
            return result, job
        except WaitTimeout:
            if future.done():
                # A socket timeout raised inside the worker is terminal too.
                try:
                    result = future.result()
                except TimeoutError as exc:
                    raise Unavailable('모델 응답 시간 초과') from exc
                job.remaining()
                return result, job
