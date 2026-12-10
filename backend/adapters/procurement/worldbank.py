"""Banco Mundial - Procurement Notices API (gratuita, sin clave).
Se filtra por país del proyecto (solo países habilitados) y diccionario de servicios.
Los contactos que publica el aviso son contactos institucionales de la entidad compradora."""
from __future__ import annotations

from datetime import datetime, timedelta

from backend.adapters.base import CAIDA, OPERATIVO, Health, Record, SourceAdapter, register
from backend.models import utcnow
from backend.services.catalog import countries_cfg
from backend.services.classify import detect_services

API = "https://search.worldbank.org/api/v2/procnotices"
QUERIES_EN = ["communication campaign", "advertising", "media campaign", "social media", "audiovisual production",
              "communication strategy", "outreach campaign", "branding", "digital marketing", "public awareness campaign"]
QUERIES_ES = ["campaña de comunicación", "publicidad", "estrategia de comunicación", "producción audiovisual",
              "redes sociales", "campaña de sensibilización", "difusión"]


def _dt(v):
    if not v:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%d-%b-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(v, fmt)
        except ValueError:
            pass
    return None


@register
class WorldBankProcurement(SourceAdapter):
    key = "intl_worldbank"
    engine = "M08"
    name = "Banco Mundial"
    min_interval = 1.5

    def hosts(self):
        return ["search.worldbank.org"]

    def search(self, since: datetime | None = None, rows: int = 100, **_):
        since = since or (utcnow() - timedelta(days=60))
        allowed = {c["code"] for c in countries_cfg()["countries"]}
        seen = set()
        for q in QUERIES_EN + QUERIES_ES:
            d = self.http.get(API, params={"format": "json", "rows": rows, "qterm": q, "srt": "submission_date",
                                           "order": "desc", "fl": "*"}, api=True, cache_ttl=timedelta(hours=3)).json()
            notices = d.get("procnotices") or []
            if isinstance(notices, dict):
                notices = list(notices.values())
            for n in notices:
                if n.get("id") in seen:
                    continue
                cc = n.get("project_ctry_code")
                region = (n.get("regionname") or "").lower()
                if cc not in allowed and not (cc in ("7L", "LC") or "latin america" in region and cc not in ("BR",)):
                    continue
                if cc == "BR":
                    continue
                pub = _dt(n.get("noticedate"))
                if pub and pub < since:
                    continue
                seen.add(n.get("id"))
                text = f"{n.get('bid_description') or ''} {n.get('project_name') or ''}"
                services, _ = detect_services(text)
                if not services:
                    continue
                yield self.normalize_notice(n, cc if cc in allowed else None)

    def normalize_notice(self, n: dict, country):
        ntype = n.get("notice_type") or ""
        url = f"https://projects.worldbank.org/en/projects-operations/procurement-detail/{n.get('id')}"
        try:
            budget = float(n.get("bid_estimate_amount") or 0) or None
        except ValueError:
            budget = None
        return Record(
            kind="opportunity",
            data={
                "external_id": n.get("id"),
                "kind": "licitacion_publica",
                "title": (n.get("bid_description") or n.get("project_name") or "").strip()[:780],
                "description": f"{ntype}. Proyecto: {n.get('project_name')} ({n.get('project_id')}). Método: {n.get('procurement_method_name')}.",
                "buyer": n.get("agency_name") or n.get("contact_organization"),
                "country": country,
                "published_at": _dt(n.get("noticedate")),
                "deadline_at": _dt(n.get("submission_deadline_date")),
                "budget": budget, "currency": n.get("bid_currency_code") if budget else None,
                "raw_status": "adjudicada" if "award" in ntype.lower() else (n.get("notice_status") or ""),
                "awarded": "award" in ntype.lower(),
                "requirements": f"Tipo de aviso: {ntype}. Grupo: {n.get('procurement_group_desc')}. Idioma: {n.get('notice_lang_name')}.",
                "url": url,
                "submission_channel": f"Entidad compradora: {n.get('contact_organization') or n.get('agency_name')} — {n.get('contact_email') or 'ver aviso'}",
                "institutional_contact": {"email": n.get("contact_email"), "organization": n.get("contact_organization"),
                                          "job_title": n.get("contact_job_title")},
            },
            source_url=url, published_at=_dt(n.get("noticedate")), method="api",
            excerpt=(n.get("bid_description") or "")[:500],
        )

    def healthcheck(self) -> Health:
        d = self.http.get(API, params={"format": "json", "rows": 1, "srt": "submission_date", "order": "desc"}, api=True, conditional=False).json()
        if d.get("total"):
            return Health(OPERATIVO, f"{d['total']} avisos en el índice", 1)
        return Health(CAIDA, "Respuesta sin avisos")
