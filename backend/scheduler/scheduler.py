"""M12 — Auto Refresh con APScheduler.

No usamos el jobstore de APScheduler: la fuente de verdad son `refresh_schedules`
(editable desde la UI) y `search_jobs` (cola persistente). Cada minuto un "tick"
revisa qué frecuencias vencieron y encola el trabajo con dedupe_key, de modo que:
- al reiniciar el equipo se ejecutan las tareas vencidas mientras estuvo apagado
  (una sola vez, no una por cada período perdido);
- nunca se duplican trabajos pendientes.
El tiempo apagado queda registrado (no se finge monitoreo continuo).
"""
from __future__ import annotations

import logging
from datetime import timedelta

from apscheduler.schedulers.background import BackgroundScheduler

from backend.db import session_scope
from backend.models import RefreshSchedule, Setting, utcnow
from backend.scheduler.jobs import enqueue
from backend.scheduler.pipelines import DEFAULT_SCHEDULES

log = logging.getLogger("wide_radar.scheduler")
_sched: BackgroundScheduler | None = None


def ensure_schedules():
    with session_scope() as db:
        for key, label, hours in DEFAULT_SCHEDULES:
            if not db.query(RefreshSchedule).filter_by(key=key).first():
                db.add(RefreshSchedule(key=key, label=label, interval_hours=hours, enabled=True,
                                       next_run_at=utcnow() + timedelta(minutes=5)))


def tick():
    now = utcnow()
    with session_scope() as db:
        hb = db.get(Setting, "scheduler_heartbeat")
        if hb and hb.value.get("at"):
            from datetime import datetime
            last = datetime.fromisoformat(hb.value["at"])
            if now - last > timedelta(minutes=10):
                gaps = db.get(Setting, "offline_periods") or Setting(key="offline_periods", value={"periods": []})
                periods = list(gaps.value.get("periods", []))[-50:]
                periods.append({"from": last.isoformat(timespec="minutes"), "to": now.isoformat(timespec="minutes")})
                gaps.value = {"periods": periods}
                db.merge(gaps)
        db.merge(Setting(key="scheduler_heartbeat", value={"at": now.isoformat()}))
        due = db.query(RefreshSchedule).filter(RefreshSchedule.enabled.is_(True),
                                               (RefreshSchedule.next_run_at.is_(None)) | (RefreshSchedule.next_run_at <= now)).all()
        todo = []
        for s in due:
            s.last_run_at = now
            s.next_run_at = now + timedelta(hours=s.interval_hours)
            s.last_status = "encolado"
            todo.append(s.key)
    for key in todo:
        enqueue("refresh", {"schedule": key}, dedupe_key=f"refresh:{key}", max_attempts=2)
        log.info("Refresco encolado: %s", key)


def start():
    global _sched
    ensure_schedules()
    _sched = BackgroundScheduler(timezone="UTC")
    _sched.add_job(tick, "interval", minutes=1, id="tick", max_instances=1, coalesce=True, next_run_time=utcnow() + timedelta(seconds=20))
    _sched.start()


def stop():
    if _sched:
        _sched.shutdown(wait=False)
