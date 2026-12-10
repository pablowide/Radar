"""Interfaz común de adaptadores de fuentes.

Agregar una fuente nueva = crear una subclase de `SourceAdapter`, decorarla con
`@register` y declararla en `config/sources/*.yaml`. El núcleo no cambia.

Ciclo de vida: discover() -> search()/refresh() -> fetch() -> normalize() -> validate()
`healthcheck()` hace una consulta mínima real y devuelve el estado de integración.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, ClassVar, Iterable

from backend.config import get_settings
from backend.db import session_scope
from backend.models import JobRun, QuotaUsage, Source, utcnow
from backend.services.http import FetchError, RobotsDisallowed, SourceBlocked, get_client

log = logging.getLogger("wide_radar.adapters")

# Estados de integración (sección 20 de la especificación)
OPERATIVO = "operativo"
PENDIENTE_CONFIG = "pendiente_configuracion"
PENDIENTE_AUTORIZACION = "pendiente_autorizacion"
CUOTA_AGOTADA = "cuota_agotada"
CAIDA = "fuente_caida"
RESTRINGIDO = "acceso_restringido"
DESHABILITADO = "deshabilitado"
SOLO_MANUAL = "solo_consulta_manual"
PENDIENTE_INTEGRACION = "pendiente_integracion"
STATUSES = [OPERATIVO, PENDIENTE_CONFIG, PENDIENTE_AUTORIZACION, CUOTA_AGOTADA, CAIDA, RESTRINGIDO,
            DESHABILITADO, SOLO_MANUAL, PENDIENTE_INTEGRACION]


class QuotaExceeded(Exception):
    pass


class NotConfigured(Exception):
    pass


@dataclass
class Health:
    status: str
    detail: str
    results: int = 0


@dataclass
class Record:
    """Registro normalizado que devuelve un adaptador. `kind` indica a qué motor va."""
    kind: str  # company | person | contact | opportunity | signal | brand | relationship | source
    data: dict[str, Any]
    source_url: str | None = None
    published_at: datetime | None = None
    excerpt: str | None = None
    method: str = "api"
    evidence: list[dict] = field(default_factory=list)


ADAPTERS: dict[str, type["SourceAdapter"]] = {}


def register(cls: type["SourceAdapter"]) -> type["SourceAdapter"]:
    ADAPTERS[cls.key] = cls
    return cls


class SourceAdapter:
    key: ClassVar[str]
    engine: ClassVar[str]  # M03, M04, M08...
    name: ClassVar[str] = ""
    min_interval: ClassVar[float | None] = None  # segundos entre requests al mismo host
    quota_period: ClassVar[str | None] = None  # "month" | "day"
    quota_limit: ClassVar[int | None] = None

    def __init__(self, source_cfg: dict | None = None):
        self.cfg = source_cfg or {}
        self.http = get_client()
        self.settings = get_settings()
        if self.min_interval:
            from backend.services.http import set_domain_interval
            for host in self.hosts():
                set_domain_interval(host, self.min_interval)

    def hosts(self) -> list[str]:
        return []

    # -- interfaz -----------------------------------------------------------
    def discover(self) -> dict:
        """Describe capacidades: API, RSS, sitemap, descargas."""
        return {}

    def search(self, **params) -> Iterable[Record]:
        raise NotImplementedError

    def fetch(self, ref: str) -> Any:
        raise NotImplementedError

    def normalize(self, raw: Any) -> Iterable[Record]:
        raise NotImplementedError

    def validate(self, rec: Record) -> bool:
        return True

    def healthcheck(self) -> Health:
        raise NotImplementedError

    def refresh(self, since: datetime | None = None, **params) -> Iterable[Record]:
        return self.search(**params)

    # -- cuotas -------------------------------------------------------------
    def _period(self) -> str | None:
        if not self.quota_period:
            return None
        now = utcnow()
        return now.strftime("%Y-%m") if self.quota_period == "month" else now.strftime("%Y-%m-%d")

    def quota_limit_effective(self) -> int | None:
        return self.quota_limit

    def consume_quota(self, n: int = 1) -> None:
        period = self._period()
        if not period:
            return
        limit = self.quota_limit_effective()
        with session_scope() as db:
            q = db.query(QuotaUsage).filter_by(source_key=self.key, period=period).one_or_none()
            if q is None:
                q = QuotaUsage(source_key=self.key, period=period, used=0, limit=limit)
                db.add(q)
                db.flush()
            q.limit = limit
            if limit is not None and q.used + n > limit:
                q.exhausted = True
                raise QuotaExceeded(f"Cuota gratuita de {self.key} agotada ({q.used}/{limit}) hasta {period} siguiente")
            q.used += n
            if limit is not None and q.used >= limit:
                q.exhausted = True

    def quota_status(self) -> dict | None:
        period = self._period()
        if not period:
            return None
        with session_scope() as db:
            q = db.query(QuotaUsage).filter_by(source_key=self.key, period=period).one_or_none()
            used = q.used if q else 0
        return {"period": period, "used": used, "limit": self.quota_limit_effective()}


def adapter_for(key: str) -> SourceAdapter | None:
    """Instancia el adaptador de una fuente. Varias fuentes pueden compartir clase
    (p.ej. todos los RSS usan `rss`); la configuración YAML de la fuente se pasa al constructor."""
    load_all()
    from backend.services.catalog import source_config
    cfg = dict(source_config(key))
    cfg.setdefault("key", key)
    cls = ADAPTERS.get(cfg.get("adapter") or "") or ADAPTERS.get(key)
    if not cls:
        return None
    return cls(cfg)


def load_all() -> None:
    """Importa todos los módulos de adaptadores para que se registren."""
    import importlib
    import pkgutil
    import backend.adapters as pkg
    for sub in ("company", "procurement", "news", "contacts", "web"):
        mod = importlib.import_module(f"backend.adapters.{sub}")
        for m in pkgutil.iter_modules(mod.__path__):
            importlib.import_module(f"backend.adapters.{sub}.{m.name}")


def source_available(key: str) -> tuple[bool, str]:
    """¿Se puede usar la fuente ahora? (habilitada, no pausada, con cuota)."""
    with session_scope() as db:
        s = db.query(Source).filter_by(key=key).one_or_none()
        if s is None:
            return False, "fuente no catalogada"
        if not s.enabled:
            return False, f"deshabilitada ({s.status})"
        if s.paused_until and s.paused_until > utcnow():
            return False, f"pausada hasta {s.paused_until:%Y-%m-%d %H:%M} UTC ({s.status})"
    return True, "ok"


def record_run(key: str, job_id: int | None, step: str, status: str, items: int = 0, new_items: int = 0,
               detail: str | None = None, started: datetime | None = None) -> None:
    with session_scope() as db:
        db.add(JobRun(job_id=job_id, source_key=key, step=step[:120], started_at=started or utcnow(),
                      finished_at=utcnow(), status=status, items=items, new_items=new_items,
                      detail=(detail or "")[:2000]))
        s = db.query(Source).filter_by(key=key).one_or_none()
        if s:
            s.last_run_at = utcnow()
            if status == "ok":
                s.last_success_at = utcnow()
                s.last_result_count = items
                s.error_count = 0
                if s.status in (CAIDA, CUOTA_AGOTADA, RESTRINGIDO) and s.enabled:
                    s.status = OPERATIVO
            elif status in ("error", "bloqueado", "cuota"):
                s.last_error = (detail or "")[:2000]
                s.error_count = (s.error_count or 0) + 1


def pause_source(key: str, status: str, seconds: float, reason: str) -> None:
    with session_scope() as db:
        s = db.query(Source).filter_by(key=key).one_or_none()
        if s:
            s.status = status
            s.paused_until = utcnow() + timedelta(seconds=seconds)
            s.last_error = reason[:2000]


def run_adapter(key: str, method: str, job_id: int | None = None, step: str | None = None, **params) -> list[Record]:
    """Ejecuta un método de un adaptador con todo el manejo de errores de la plataforma.
    Nunca lanza: devuelve [] y registra el motivo si la fuente falla, para que el resto
    de los motores siga funcionando."""
    ok, why = source_available(key)
    step = step or f"{key}.{method}"
    if not ok:
        record_run(key, job_id, step, "omitido", detail=why)
        return []
    adapter = adapter_for(key)
    if adapter is None:
        record_run(key, job_id, step, "omitido", detail="adaptador no implementado")
        return []
    started = utcnow()
    try:
        out = list(getattr(adapter, method)(**params))
        out = [r for r in out if adapter.validate(r)]
        record_run(key, job_id, step, "ok", items=len(out), started=started)
        return out
    except SourceBlocked as e:
        wait = e.retry_after or 3600
        pause_source(key, CAIDA if e.status and e.status >= 500 else RESTRINGIDO if e.status == 403 else CUOTA_AGOTADA if e.status == 429 else RESTRINGIDO,
                     wait, f"{e} (se reintenta en {int(wait)} s)")
        record_run(key, job_id, step, "bloqueado", detail=str(e), started=started)
    except QuotaExceeded as e:
        pause_source(key, CUOTA_AGOTADA, 86400, str(e))
        record_run(key, job_id, step, "cuota", detail=str(e), started=started)
    except NotConfigured as e:
        with session_scope() as db:
            s = db.query(Source).filter_by(key=key).one_or_none()
            if s:
                s.status = PENDIENTE_CONFIG
        record_run(key, job_id, step, "omitido", detail=str(e), started=started)
    except RobotsDisallowed as e:
        pause_source(key, RESTRINGIDO, 7 * 86400, f"{e}. No se evade; solo consulta manual.")
        record_run(key, job_id, step, "bloqueado", detail=str(e), started=started)
    except FetchError as e:
        record_run(key, job_id, step, "error", detail=str(e), started=started)
    except Exception as e:  # respuesta malformada, cambios de esquema, etc.
        log.exception("Fallo en adaptador %s", key)
        record_run(key, job_id, step, "error", detail=f"{type(e).__name__}: {e}", started=started)
    return []
