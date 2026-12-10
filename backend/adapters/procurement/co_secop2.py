"""Colombia - SECOP II Procesos de Contratación (API Socrata de datos.gov.co).

Consulta incremental por fecha de publicación + filtros por códigos UNSPSC de
publicidad/marketing/comunicación y por términos del diccionario de servicios.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from backend.adapters.base import Health, OPERATIVO, CAIDA, Record, SourceAdapter, register
from backend.models import utcnow

ENDPOINT = "https://www.datos.gov.co/resource/p6dx-8zbt.json"
# UNSPSC: 8210 publicidad, 8214 diseño gráfico, 8213 fotografía/cine, 8014 marketing y promoción,
# 8017 relaciones públicas, 8211 escritura y traducción (contenidos)
UNSPSC_PREFIXES = ["V1.8210", "V1.8214", "V1.8213", "V1.8014", "V1.8017", "V1.8211"]
TEXT_TERMS = ["PUBLICIDAD", "PUBLICITARI", "MARKETING", "MERCADEO", "REDES SOCIALES", "COMUNICACION ESTRATEGICA",
              "CAMPAÑA", "CENTRAL DE MEDIOS", "AGENCIA DE MEDIOS", "PRODUCCION AUDIOVISUAL", "BRANDING",
              "IDENTIDAD VISUAL", "CONTENIDOS DIGITALES", "INFLUENCIADOR", "ESTRATEGIA DIGITAL", "PAUTA"]
FIELDS = ("id_del_proceso,referencia_del_proceso,entidad,nit_entidad,departamento_entidad,nombre_del_procedimiento,"
          "descripci_n_del_procedimiento,fase,fecha_de_publicacion_del,fecha_de_recepcion_de,precio_base,"
          "modalidad_de_contratacion,estado_del_procedimiento,estado_de_apertura_del_proceso,adjudicado,"
          "codigo_principal_de_categoria,urlproceso,tipo_de_contrato,duracion,unidad_de_duracion,estado_resumen")


def _dt(v: str | None) -> datetime | None:
    if not v:
        return None
    try:
        return datetime.fromisoformat(v[:19])
    except ValueError:
        return None


@register
class SecopII(SourceAdapter):
    key = "co_secop2"
    engine = "M08"
    name = "SECOP II"
    min_interval = 1.0

    def hosts(self):
        return ["www.datos.gov.co"]

    def discover(self):
        return {"api": ENDPOINT, "docs": "https://dev.socrata.com/foundry/www.datos.gov.co/p6dx-8zbt"}

    def _where(self, since: datetime, extra_terms: list[str] | None = None) -> str:
        cat = " OR ".join(f"starts_with(codigo_principal_de_categoria, '{p}')" for p in UNSPSC_PREFIXES)
        terms = [t.upper().replace("'", "") for t in (TEXT_TERMS + (extra_terms or []))]
        txt = " OR ".join(f"upper(nombre_del_procedimiento) like '%{t}%' OR upper(descripci_n_del_procedimiento) like '%{t}%'" for t in terms)
        return f"fecha_de_publicacion_del > '{since:%Y-%m-%dT%H:%M:%S}' AND (({cat}) OR {txt})"

    def search(self, since: datetime | None = None, limit: int = 500, terms: list[str] | None = None, **_):
        since = since or (utcnow() - timedelta(days=21))
        offset, page = 0, min(limit, 500)
        while offset < limit:
            params = {"$select": FIELDS, "$where": self._where(since, terms), "$order": "fecha_de_publicacion_del DESC",
                      "$limit": page, "$offset": offset}
            rows = self.http.get(ENDPOINT, params=params, api=True, conditional=False).json()
            for row in rows:
                yield from self.normalize(row)
            if len(rows) < page:
                break
            offset += page

    refresh = search

    def normalize(self, row: dict):
        url = (row.get("urlproceso") or {}).get("url") if isinstance(row.get("urlproceso"), dict) else row.get("urlproceso")
        title = (row.get("nombre_del_procedimiento") or "").strip()
        desc = (row.get("descripci_n_del_procedimiento") or "").strip()
        budget = None
        try:
            budget = float(row.get("precio_base") or 0) or None
        except ValueError:
            pass
        raw_status = " / ".join(x for x in [row.get("estado_del_procedimiento"), row.get("estado_de_apertura_del_proceso"), row.get("fase")] if x)
        yield Record(
            kind="opportunity",
            data={
                "external_id": row.get("id_del_proceso") or row.get("referencia_del_proceso"),
                "kind": "licitacion_publica",
                "title": title or desc[:200],
                "description": desc if desc != title else None,
                "buyer": row.get("entidad"),
                "buyer_id": row.get("nit_entidad"),
                "country": "CO",
                "published_at": _dt(row.get("fecha_de_publicacion_del")),
                "deadline_at": _dt(row.get("fecha_de_recepcion_de")),
                "budget": budget, "currency": "COP" if budget else None,
                "raw_status": raw_status,
                "awarded": (row.get("adjudicado") or "").lower() == "si",
                "requirements": f"Modalidad: {row.get('modalidad_de_contratacion')}. Tipo: {row.get('tipo_de_contrato')}. Duración: {row.get('duracion')} {row.get('unidad_de_duracion')}. UNSPSC: {row.get('codigo_principal_de_categoria')}",
                "url": url,
                "submission_channel": "SECOP II (community.secop.gov.co) con usuario de proveedor registrado",
            },
            source_url=url, published_at=_dt(row.get("fecha_de_publicacion_del")), method="api",
            excerpt=(title + " — " + desc)[:500],
        )

    def healthcheck(self) -> Health:
        rows = self.http.get(ENDPOINT, params={"$limit": 1, "$order": "fecha_de_publicacion_del DESC",
                                               "$select": "fecha_de_publicacion_del"}, api=True, conditional=False).json()
        if rows:
            return Health(OPERATIVO, f"Último proceso publicado: {rows[0].get('fecha_de_publicacion_del')}", 1)
        return Health(CAIDA, "La API respondió sin filas")
