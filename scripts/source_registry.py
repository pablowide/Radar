"""Genera SOURCE_REGISTRY.md a partir del catálogo (config/sources) y del estado REAL de la base
(última ejecución, resultados, errores). Uso: PYTHONPATH=. python scripts/source_registry.py"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.db import session_scope  # noqa: E402
from backend.models import JobRun, Source  # noqa: E402
from backend.services.catalog import sources_cfg  # noqa: E402
from sqlalchemy import func  # noqa: E402

STATUS_LABEL = {
    "operativo": "Operativa", "pendiente_configuracion": "Pendiente de configuración (gratuita)",
    "acceso_restringido": "Acceso restringido (no se evade)", "cuota_agotada": "Pausada por límite",
    "caida": "Caída", "solo_manual": "Consulta manual", "pendiente_autorizacion": "Pendiente de aprobación",
    "deshabilitada": "Deshabilitada",
}


def main(out: Path):
    cfg = sources_cfg()
    rows = []
    with session_scope() as db:
        runs = dict(db.query(JobRun.source_key, func.count()).group_by(JobRun.source_key).all())
        ok = dict(db.query(JobRun.source_key, func.max(JobRun.items)).filter(JobRun.status == "ok").group_by(JobRun.source_key).all())
        for s in db.query(Source).order_by(Source.category, Source.key):
            c = cfg.get(s.key, {})
            rows.append((s, c, runs.get(s.key, 0), ok.get(s.key)))
    lines = ["# Registro de fuentes", "",
             "Generado desde el catálogo (`config/sources/*.yaml`) y el estado real de la base de prueba.",
             "Estado = lo que se observó en las corridas; *sin ejecutar* = la fuente está catalogada pero no se probó en este entorno.", "",
             "| Fuente | Países | Tipo | Licencia / permiso | Límite gratuito | Estado | Ejecuciones | Máx. registros | Último error / nota |",
             "|---|---|---|---|---|---|---|---|---|"]
    for s, c, nruns, maxok in rows:
        st = STATUS_LABEL.get(s.status, s.status) if s.enabled else ("Deshabilitada" if not s.key.startswith("disc_") else "Descubierta, pendiente de aprobación")
        if s.enabled and not nruns:
            st += " (sin ejecutar)"
        note = (s.last_error or c.get("notes") or "").replace("|", "/").replace("\n", " ")[:160]
        lines.append(f"| [{s.name}]({s.url}) `{s.key}` | {', '.join(s.countries or []) or 'LATAM'} | {s.access_type} | "
                     f"{(s.license or '').replace('|', '/')[:60]} · {s.automation_permission} | {(s.free_limit or '').replace('|', '/')[:60]} | "
                     f"{st} | {nruns} | {maxok if maxok is not None else '—'} | {note} |")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(rows)} fuentes -> {out}")


if __name__ == "__main__":
    main(ROOT / "SOURCE_REGISTRY.md")
