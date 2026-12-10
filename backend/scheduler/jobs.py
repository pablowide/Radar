"""Cola de trabajos persistente (SQLite) + pipeline de búsqueda con checkpoints.

- Los trabajos viven en `search_jobs`. Al iniciar la app, los que quedaron "en_curso"
  (corte de luz, reinicio) vuelven a "pendiente" y se reanudan desde su checkpoint:
  cada paso completado queda registrado y no se repite.
- `dedupe_key` evita encolar dos veces el mismo trabajo pendiente.
- Reintentos limitados (max_attempts) con backoff exponencial.
- Pausa / cancelación: el worker revisa el estado entre pasos.
"""
from __future__ import annotations

import logging
import threading
import time
import traceback
from datetime import timedelta

from backend.db import session_scope
from backend.models import SearchJob, SearchQuery, utcnow

log = logging.getLogger("wide_radar.jobs")


class JobCancelled(Exception):
    pass


def enqueue(kind: str, payload: dict, *, dedupe_key: str | None = None, query_id: int | None = None,
            max_attempts: int = 3, run_after=None) -> int:
    with session_scope() as db:
        if dedupe_key:
            existing = db.query(SearchJob).filter(SearchJob.dedupe_key == dedupe_key,
                                                  SearchJob.status.in_(["pendiente", "en_curso", "pausado"])).first()
            if existing:
                return existing.id
        j = SearchJob(kind=kind, payload=payload, dedupe_key=dedupe_key, query_id=query_id, max_attempts=max_attempts,
                      run_after=run_after, progress={}, checkpoint={})
        db.add(j)
        db.flush()
        return j.id


def recover_interrupted() -> int:
    """Al arrancar: trabajos 'en_curso' sin latido reciente vuelven a 'pendiente'."""
    with session_scope() as db:
        jobs = db.query(SearchJob).filter(SearchJob.status == "en_curso").all()
        for j in jobs:
            j.status = "pendiente"
            j.progress = dict(j.progress or {}, recuperado=f"Reanudado tras reinicio {utcnow():%Y-%m-%d %H:%M} UTC")
        return len(jobs)


class Ctx:
    """Contexto de ejecución: progreso visible y checkpoints por paso."""

    def __init__(self, job_id: int):
        self.job_id = job_id

    def _load(self):
        with session_scope() as db:
            j = db.get(SearchJob, self.job_id)
            return j.status, dict(j.checkpoint or {}), dict(j.progress or {})

    def check(self):
        status, _, _ = self._load()
        if status == "cancelado":
            raise JobCancelled()
        while status == "pausado":
            time.sleep(2)
            status, _, _ = self._load()
            if status == "cancelado":
                raise JobCancelled()

    def done(self, step: str) -> bool:
        return step in self._load()[1]

    def result(self, step: str):
        return self._load()[1].get(step)

    def complete(self, step: str, result=None, **progress):
        with session_scope() as db:
            j = db.get(SearchJob, self.job_id)
            cp = dict(j.checkpoint or {})
            cp[step] = result if result is not None else True
            j.checkpoint = cp
            pg = dict(j.progress or {})
            steps = pg.get("pasos", [])
            steps.append({"paso": step, "at": utcnow().isoformat(timespec="seconds")})
            pg["pasos"] = steps[-60:]
            for k, v in progress.items():
                pg[k] = (pg.get(k, 0) + v) if isinstance(v, int) and not isinstance(v, bool) else v
            j.progress = pg
            j.heartbeat_at = utcnow()

    def note(self, **progress):
        with session_scope() as db:
            j = db.get(SearchJob, self.job_id)
            pg = dict(j.progress or {})
            for k, v in progress.items():
                if isinstance(v, int) and not isinstance(v, bool):
                    pg[k] = pg.get(k, 0) + v
                elif isinstance(v, list):
                    pg[k] = (pg.get(k) or []) + v
                else:
                    pg[k] = v
            j.progress = pg
            j.heartbeat_at = utcnow()

    def step(self, name: str, fn, *args, **kwargs):
        """Ejecuta un paso una sola vez (idempotente ante reinicios)."""
        self.check()
        if self.done(name):
            return self.result(name)
        self.note(paso_actual=name)
        res = fn(*args, **kwargs)
        self.complete(name, _jsonable(res))
        return res


def _jsonable(x):
    import json
    try:
        json.dumps(x, default=str)
        return json.loads(json.dumps(x, default=str))
    except Exception:
        return str(x)


HANDLERS: dict = {}


def handler(kind: str):
    def deco(fn):
        HANDLERS[kind] = fn
        return fn
    return deco


def run_one() -> bool:
    with session_scope() as db:
        j = db.query(SearchJob).filter(SearchJob.status == "pendiente",
                                       (SearchJob.run_after.is_(None)) | (SearchJob.run_after <= utcnow())) \
            .order_by(SearchJob.id).first()
        if not j:
            return False
        j.status, j.started_at, j.heartbeat_at = "en_curso", j.started_at or utcnow(), utcnow()
        j.attempts += 1
        job_id, kind, payload, attempts, max_attempts = j.id, j.kind, dict(j.payload or {}), j.attempts, j.max_attempts
    fn = HANDLERS.get(kind)
    try:
        if fn is None:
            raise RuntimeError(f"Tipo de trabajo desconocido: {kind}")
        fn(Ctx(job_id), payload)
        with session_scope() as db:
            j = db.get(SearchJob, job_id)
            j.status, j.finished_at, j.error = "completado", utcnow(), None
            j.progress = dict(j.progress or {}, paso_actual="finalizado")
    except JobCancelled:
        with session_scope() as db:
            j = db.get(SearchJob, job_id)
            j.finished_at = utcnow()
    except Exception as e:
        log.exception("Trabajo %s falló", job_id)
        with session_scope() as db:
            j = db.get(SearchJob, job_id)
            j.error = f"{type(e).__name__}: {e}\n{traceback.format_exc()[-1500:]}"
            if attempts < max_attempts:
                j.status = "pendiente"
                j.run_after = utcnow() + timedelta(seconds=60 * (2 ** attempts))
            else:
                j.status, j.finished_at = "error", utcnow()
    return True


class Worker(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True, name="wide-radar-worker")
        self.stop_event = threading.Event()

    def run(self):
        while not self.stop_event.is_set():
            try:
                if not run_one():
                    self.stop_event.wait(3)
            except Exception:
                log.exception("Error en el worker")
                self.stop_event.wait(10)

    def stop(self):
        self.stop_event.set()
