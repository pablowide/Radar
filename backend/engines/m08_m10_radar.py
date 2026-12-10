"""M08 Public Tender, M09 Private Pitch y M10 Business Signals.

Todos comparten: ejecutar adaptadores con `run_adapter` (que maneja cuotas, 429,
fuentes caídas), clasificar con reglas transparentes y guardar con evidencia.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta

from backend.adapters.base import run_adapter
from backend.db import session_scope
from backend.models import Company, utcnow
from backend.services.catalog import services_cfg, sources_cfg
from backend.services.classify import (NEXT_ACTION, SIGNAL_TO_SERVICES, classify_signal, detect_countries,
                                       detect_services, is_pitch_news, opportunity_fit, opportunity_status)
from backend.services.ingest import upsert_contact, upsert_opportunity, upsert_signal
from backend.services.text import normalize_company_name, norm_text, truncate

PROCUREMENT_SOURCES = ["co_secop2", "intl_worldbank", "ar_comprar", "ocds_registry", "cl_mercadopublico", "mx_comprasmx"]


def _summary(data: dict, services: list[str], status: str) -> str:
    labels = [services_cfg()["services"][s]["label"] for s in services if s in services_cfg()["services"]]
    parts = [f"{data.get('buyer') or 'Organismo no informado'} ({data.get('country') or 's/país'})",
             f"busca: {truncate(data.get('title'), 160)}."]
    if labels:
        parts.append("Servicios detectados: " + ", ".join(labels) + ".")
    if data.get("deadline_at"):
        parts.append(f"Fecha límite: {data['deadline_at']:%d/%m/%Y %H:%M}.")
    if data.get("budget"):
        parts.append(f"Presupuesto publicado: {data['budget']:,.0f} {data.get('currency') or ''}.")
    parts.append("Estado: " + status.replace("_", " ") + ".")
    return " ".join(parts)


def save_opportunities(records, source_key: str, min_fit: int = 25) -> dict:
    stats = {"recibidos": 0, "relevantes": 0, "nuevos": 0, "descartados": 0}
    with session_scope() as db:
        for rec in records:
            d = rec.data
            stats["recibidos"] += 1
            if d.get("country") == "BR":
                stats["descartados"] += 1
                continue
            fit, services, why = opportunity_fit(d.get("title") or "", d.get("description"))
            if fit < min_fit:
                stats["descartados"] += 1
                continue
            status = opportunity_status(raw_status=d.get("raw_status"), deadline=d.get("deadline_at"),
                                        published=d.get("published_at"), awarded=d.get("awarded", False))
            o, created = upsert_opportunity(db, d, source_key=source_key, status=status, fit=fit, fit_why=why,
                                            services=services, summary=_summary(d, services, status))
            ic = d.get("institutional_contact") or {}
            if ic.get("email"):
                upsert_contact(db, kind="email", value=ic["email"], company_id=None, scope="institucional", area="compras",
                               source_url=d.get("url"), source_key=source_key, status="publicado_fuente_profesional",
                               method="api", excerpt=f"Contacto del aviso: {ic.get('organization')} — {ic.get('job_title')}")
            stats["relevantes"] += 1
            stats["nuevos"] += int(created)
    return stats


def run_tenders(job_id: int | None = None, since: datetime | None = None, sources: list[str] | None = None,
                publications: list[int] | None = None) -> dict:
    out = {}
    for key in sources or PROCUREMENT_SOURCES:
        params = {}
        if key == "ocds_registry" and publications:
            params["publications"] = publications
        if key in ("co_secop2", "intl_worldbank"):
            params["since"] = since or utcnow() - timedelta(days=30)
        elif key == "ocds_registry":
            # Las publicaciones del registro OCDS llegan con 1 a 3 meses de atraso: se mira una ventana
            # fija de 120 días (sirve sobre todo como historial de compras y adjudicaciones; los duplicados se fusionan).
            params["since"] = min(since, utcnow() - timedelta(days=120)) if since else utcnow() - timedelta(days=120)
        recs = run_adapter(key, "search", job_id=job_id, step=f"licitaciones:{key}", **params)
        out[key] = save_opportunities(recs, key)
    return out


# ----------------------------------------------------------------------------- noticias
def media_source_keys() -> list[str]:
    return [k for k, s in sources_cfg().items() if s.get("category") == "medio_especializado" and s.get("adapter")]


AGENCY_SUBJECT_RE = re.compile(r"\b(agencia|agency|creative|publicis|ogilvy|mccann|ddb|bbdo|vml|havas|leo burnett|grey|"
                               r"dentsu|tbwa|saatchi|fcb|wunderman|gut|david|lolalola|la comunidad|circus|isla|wieden)\b")
NAME_STOPWORDS = {"el", "la", "los", "las", "de", "del", "y", "e", "en", "san", "santa", "nuevo", "nueva", "grupo",
                  "compania", "comercial", "industrial", "argentina", "mexico", "servicios", "agro", "sur", "norte"}


def _matchable(c: Company) -> bool:
    """Evita que razones sociales genéricas del RNS ('El Regreso SA') se confundan con palabras de un titular."""
    toks = [t for t in (c.normalized_name or "").split() if t not in NAME_STOPWORDS]
    if not toks or len(c.normalized_name) < 4:
        return False
    if c.wikidata_id or c.domain or c.favorite:
        return True
    return len(toks) >= 2 and sum(len(t) for t in toks) >= 9


def _match_company(db, text: str, country: str | None) -> Company | None:
    """Empresa de la base mencionada en el titular (coincidencia exacta de nombre normalizado)."""
    nt = " " + normalize_company_name(text) + " "
    q = db.query(Company).filter(Company.review_status != "descartada")
    if country:
        q = q.filter(Company.country == country)
    for c in q.filter(Company.commercial_potential >= 0).order_by(Company.commercial_potential.desc()).limit(3000):
        if c.normalized_name and f" {c.normalized_name} " in nt and _matchable(c):
            return c
    return None


STRONG_WITHOUT_COMPANY = {"cambio_agencia", "cambio_liderazgo", "rebranding"}
# Con un mercado habilitado nombrado en el titular, estas señales se guardan aunque la marca todavía no esté
# en la base (confianza baja, sin empresa vinculada). Las de tendencia general no.
MARKET_SIGNALS_WITHOUT_COMPANY = {"lanzamiento", "expansion", "ecommerce", "fusion_adquisicion", "crecimiento_marketing"}


def _has_marketing_role(text: str) -> bool:
    from backend.engines.m05_decision import match_role
    r = match_role(text)
    return bool(r and r["area"] in ("marketing", "comunicacion", "digital", "compras"))


def process_news(records, source_key: str, *, company_hint: str | None = None, company_id: int | None = None) -> dict:
    stats = {"notas": 0, "pitches": 0, "senales": 0, "nuevas": 0, "descartadas_brasil": 0}
    with session_scope() as db:
        for rec in records:
            d = rec.data
            if not d.get("url") or not d.get("title"):
                continue
            stats["notas"] += 1
            text = f"{d['title']} {d.get('summary') or ''}"
            countries = [c for c in detect_countries(text)]
            if countries and all(c == "BR" for c in countries):
                stats["descartadas_brasil"] += 1
                continue
            countries = [c for c in countries if c != "BR"]
            # El país nombrado en el titular manda sobre los que aparecen en el resumen
            tc = [c for c in detect_countries(d["title"]) if c != "BR"]
            countries = tc + [c for c in countries if c not in tc]
            if source_key == "media_adweek" and not countries:
                continue  # medio global: solo notas que mencionan mercados habilitados
            stype, hits = classify_signal(d["title"], d.get("summary"))
            pitch = is_pitch_news(d["title"], d.get("summary"))
            if not stype and not pitch:
                continue
            if pitch:
                stype = "cambio_agencia"
                stats["pitches"] += 1
            comp = db.get(Company, company_id) if company_id else _match_company(db, d["title"], countries[0] if len(countries) == 1 else None)
            if company_hint and norm_text(company_hint) not in norm_text(text):
                continue
            # Sin empresa identificada solo se conservan señales fuertes del negocio publicitario
            if not comp and not company_hint and not pitch and stype not in STRONG_WITHOUT_COMPANY:
                title_countries = [c for c in detect_countries(d["title"]) if c != "BR"]
                if not (stype in MARKET_SIGNALS_WITHOUT_COMPANY and title_countries):
                    continue
            if stype == "cambio_liderazgo" and not comp and not company_hint and not _has_marketing_role(text):
                continue
            if not comp and not company_hint:
                # Sin empresa identificada: la nota debe nombrar un mercado habilitado y no tratarse
                # de la vida interna de una agencia (premios, nombramientos en agencias).
                if not countries:
                    continue
                if AGENCY_SUBJECT_RE.search(norm_text(d["title"])) and not pitch:
                    continue
            services = SIGNAL_TO_SERVICES.get(stype, [])
            conf = (35 if comp or pitch or stype in STRONG_WITHOUT_COMPANY else 25) + (15 if comp else 0) + (10 if len(hits) > 1 else 0) + (10 if d.get("published_at") and d["published_at"] > utcnow() - timedelta(days=30) else 0)
            s, created = upsert_signal(db, {
                "url": d["url"], "title": d["title"], "summary": d.get("summary"), "source_key": source_key,
                "source_domain": d.get("source_domain"), "signal_type": stype, "published_at": d.get("published_at"),
                "language": d.get("language"), "company_id": comp.id if comp else None,
                "company_name": comp.name if comp else company_hint, "country": countries[0] if countries else (comp.country if comp else None),
                "potential_services": services,
                "rationale": f"Inferencia comercial (no confirmada): términos detectados {hits[:4]}" + (" + lenguaje de concurso/pitch" if pitch else ""),
                "next_action": NEXT_ACTION.get(stype), "confidence": min(conf, 80),
            })
            stats["senales"] += 1
            stats["nuevas"] += int(created)
            # Pitches publicados en medios -> también como oportunidad "revisión de agencia anunciada"
            if pitch:
                status = "revision_agencia_anunciada"
                if any(w in norm_text(text) for w in ("gana la cuenta", "gano la cuenta", "ganó la cuenta", "wins", "eligio", "eligió", "nueva agencia de", "suma la cuenta")):
                    status = "adjudicada"
                fit, svc, why = opportunity_fit(d["title"], d.get("summary"))
                upsert_opportunity(db, {"external_id": d["url"], "kind": "concurso_privado", "title": d["title"],
                                        "description": d.get("summary"), "country": countries[0] if countries else None,
                                        "published_at": d.get("published_at"), "url": d["url"],
                                        "buyer": comp.name if comp else None,
                                        "submission_channel": "No publicado: contactar a la empresa (concurso privado / por invitación)"},
                                   source_key=source_key, status=status, fit=max(fit, 40), fit_why=why + ["+ nota de concurso/pitch en medio especializado"],
                                   services=svc or services, summary=f"Nota de {source_key}: {truncate(d['title'], 200)}. Estado inferido: {status.replace('_', ' ')}.")
    return stats


def run_media(job_id: int | None = None, since: datetime | None = None) -> dict:
    out = {}
    for key in media_source_keys():
        recs = run_adapter(key, "search", job_id=job_id, step=f"medios:{key}", since=since or utcnow() - timedelta(days=21))
        out[key] = process_news(recs, key)
    return out


PITCH_TERMS_GDELT = ["concurso de agencias", "pitch publicitario", "agency review", "licitación de cuenta", "cambio de agencia",
                     "nueva agencia de publicidad", "busca agencia"]


def run_gdelt_pitches(job_id: int | None = None, countries: list[str] | None = None, timespan: str = "14d") -> dict:
    recs = run_adapter("gdelt_doc", "search", job_id=job_id, step="gdelt:pitches", terms=PITCH_TERMS_GDELT,
                       countries=countries, timespan=timespan, maxrecords=100)
    return process_news(recs, "gdelt_doc")


def run_company_signals(company_name: str, company_id: int | None, country: str | None, job_id: int | None = None,
                        timespan: str = "3m") -> dict:
    terms = [f'"{company_name}"']
    recs = run_adapter("gdelt_doc", "search", job_id=job_id, step=f"gdelt:{company_name}", terms=[company_name],
                       countries=[country] if country else None, timespan=timespan, maxrecords=100)
    return process_news(recs, "gdelt_doc", company_hint=company_name, company_id=company_id)
