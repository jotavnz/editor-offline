"""Queue "videos a la vez" (1-3, ADR-013). Several videos run at once in threads (ffmpeg, faster-whisper and
numpy release the GIL); shared resources are limited so the machine is not oversubscribed:
one transcription at a time, one export at a time, two light CPU tasks at a time. While one video is being
transcribed another can export: that is the only parallel gain claimed, and only what is measured is reported."""
from __future__ import annotations

import contextlib
import threading
import time
from concurrent.futures import ThreadPoolExecutor

LIMITS = {"transcribe": 1, "export": 1, "cpu_light": 2}


class ResourceLimits:
    def __init__(self, limits=None):
        self._sem = {k: threading.Semaphore(v) for k, v in (limits or LIMITS).items()}
        self._lock = threading.Lock()
        self.active = {k: 0 for k in self._sem}
        self.peak = {k: 0 for k in self._sem}

    @contextlib.contextmanager
    def slot(self, name):
        sem = self._sem.get(name)
        if sem is None:
            yield
            return
        with sem:
            with self._lock:
                self.active[name] += 1
                self.peak[name] = max(self.peak[name], self.active[name])
            try:
                yield
            finally:
                with self._lock:
                    self.active[name] -= 1


def run_queue(jobs, parallel: int = 1, limits: ResourceLimits | None = None) -> dict:
    """jobs: list of callables taking `limits` and returning a result. Returns {"results": [...], "errors": [...],
    "seconds": total, "parallel": n, "peak": {...}}; results keep the input order; one failure does not stop the rest."""
    parallel = max(1, min(3, int(parallel)))
    limits = limits or ResourceLimits()
    results = [None] * len(jobs)
    errors = [None] * len(jobs)

    def one(i):
        try:
            results[i] = jobs[i](limits)
        except BaseException as e:  # noqa: BLE001
            errors[i] = f"{type(e).__name__}: {str(e)[:300]}"

    t = time.perf_counter()
    if parallel == 1:
        for i in range(len(jobs)):
            one(i)
    else:
        with ThreadPoolExecutor(max_workers=parallel) as ex:
            list(ex.map(one, range(len(jobs))))
    return {"results": results, "errors": errors, "seconds": round(time.perf_counter() - t, 2), "parallel": parallel,
            "peak": dict(limits.peak)}
