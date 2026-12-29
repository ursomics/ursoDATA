"""Background job runner shared by web UI and desktop app."""
from __future__ import annotations
import threading, time, traceback, uuid
from .config import Job
from .tools import Stopped


class JobRecord:
    def __init__(self, job: Job):
        self.id = uuid.uuid4().hex[:8]
        self.job = job
        self.status = "queued"
        self.log: list = []
        self.result: dict = {}
        self.started = time.time()
        self.ended = None
        self.error = ""
        self.stop_event = threading.Event()

    def write(self, msg):
        if self.stop_event.is_set(): raise Stopped("Stopped")
        self.log.append(str(msg))

    def stop(self):
        """Ask the run to end: a running program is stopped at once, ursoDATA's own work at its next step."""
        self.stop_event.set()

    def summary(self, since: int = 0):
        return dict(id=self.id, status=self.status, error=self.error, log=self.log[since:], n=len(self.log),
                    outputs={k: v for k, v in self.result.items() if k in ("h5ad", "rds", "zarr", "clones", "cells")}, parts=self.result.get("parts", []), warnings=self.result.get("warnings", []),
                    elapsed=(self.ended or time.time()) - self.started)


JOBS: dict = {}


def start(job: Job, on_done=None) -> JobRecord:
    rec = JobRecord(job)
    JOBS[rec.id] = rec

    def log(msg): rec.write(msg)
    log.stop = rec.stop_event

    def target():
        rec.status = "running"
        try:
            from .build import build_objects          # slow to load, so not when the app starts
            rec.result = build_objects(job, log=log) or {}
            rec.status = "done"
        except Stopped:
            rec.log.append("Stopped. Files made so far were kept."); rec.status = "stopped"
        except BaseException as e:  # noqa
            rec.error = f"{type(e).__name__}: {e}"
            rec.write("ERROR: " + rec.error)
            rec.write(traceback.format_exc())
            rec.status = "failed"
        rec.ended = time.time()
        if on_done:
            on_done(rec)

    threading.Thread(target=target, daemon=True).start()
    return rec
