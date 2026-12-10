"""M11 — Data Fusion: persistencia con deduplicación, evidencia e historial.

Reglas:
- Empresas: se fusionan por identificador público (CUIT/RFC/NIT/QID), luego por
  dominio + país, luego por nombre normalizado + país con RapidFuzz (>= 93).
  Nunca se fusionan dos subsidiarias de países distintos solo por compartir dominio.
- Personas: solo se fusionan si coinciden nombre normalizado Y empresa. Mismo
  nombre en otra empresa = otra persona (o cambio de empresa pendiente de revisión).
- Cada atributo guarda su evidencia (fuente, fechas, método, fragmento).
- Cambios de valor se registran en audit_logs; nunca se pisa sin historial.
- Lista de exclusión: si un contacto/dominio/persona está excluido, no se guarda.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from rapidfuzz import fuzz
from sqlalchemy.orm import Session

from backend.models import (AuditLog, BusinessSignal, Company, CompanyAlias, ContactChannel, Evidence,
                            ExclusionRequest, Opportunity, OpportunityDocument, Person, utcnow)
from backend.services.text import canonical_domain, norm_text, normalize_company_name, truncate

FUZZ_THRESHOLD = 93


def is_excluded(db: Session, kind: str, value: str | None) -> bool:
    if not value:
        return False
    v = value.strip().lower()
    q = db.query(ExclusionRequest).filter(ExclusionRequest.value == v)
    if kind == "email":
        dom = v.split("@")[-1]
        return q.filter(ExclusionRequest.kind == "email").first() is not None or \
            db.query(ExclusionRequest).filter_by(kind="dominio", value=dom).first() is not None
    return q.filter(ExclusionRequest.kind == kind).first() is not None


def add_evidence(db: Session, entity_type: str, entity_id: int, field: str, value: Any, *, source_url: str | None,
                 source_key: str | None, source_type: str | None = None, published_at: datetime | None = None,
                 method: str = "api", excerpt: str | None = None, confidence: int = 50, status: str = "publicado") -> Evidence:
    sval = None if value is None else str(value)[:4000]
    existing = db.query(Evidence).filter_by(entity_type=entity_type, entity_id=entity_id, field=field,
                                            value=sval, source_url=source_url).first()
    if existing:
        existing.retrieved_at = utcnow()
        return existing
    ev = Evidence(entity_type=entity_type, entity_id=entity_id, field=field, value=sval, source_url=source_url,
                  source_key=source_key, source_type=source_type, published_at=published_at, extraction_method=method,
                  evidence_excerpt=truncate(excerpt, 1000), confidence=confidence, status=status)
    db.add(ev)
    return ev


def audit(db: Session, action: str, entity_type: str | None = None, entity_id: int | None = None,
          before: dict | None = None, after: dict | None = None, user: str | None = "sistema", detail: str | None = None):
    db.add(AuditLog(user=user, action=action, entity_type=entity_type, entity_id=entity_id, before=before, after=after, detail=detail))


def _set(db: Session, obj, field: str, value, entity_type: str):
    """Asigna conservando historial si el valor cambia."""
    if value in (None, "", []):
        return
    old = getattr(obj, field)
    if old == value:
        return
    if old not in (None, "", []) and obj.id:
        audit(db, "cambio_valor", entity_type, obj.id, {field: old}, {field: value})
    setattr(obj, field, value)


# ----------------------------------------------------------------------------- empresas
def find_company(db: Session, *, name: str | None = None, country: str | None = None, domain: str | None = None,
                 public_id: str | None = None, wikidata_id: str | None = None) -> Company | None:
    if public_id:
        c = db.query(Company).filter_by(public_id=public_id).first()
        if c:
            return c
    if wikidata_id:
        c = db.query(Company).filter_by(wikidata_id=wikidata_id).first()
        if c:
            return c
    dom = canonical_domain(domain) if domain else None
    if dom and country:
        c = db.query(Company).filter_by(domain=dom, country=country).first()
        if c:
            return c
    if name:
        nn = normalize_company_name(name)
        if not nn:
            return None
        q = db.query(Company).filter(Company.normalized_name == nn)
        if country:
            q = q.filter(Company.country == country)
        c = q.first()
        if c:
            return c
        al = db.query(CompanyAlias).filter(CompanyAlias.normalized == nn).first()
        if al and (not country or al.company.country == country):
            return al.company
        # Fuzzy acotado por país y primera letra para no recorrer toda la base
        if country and len(nn) >= 4:
            cands = db.query(Company).filter(Company.country == country, Company.normalized_name.like(nn[:2] + "%")).limit(500).all()
            best, best_s = None, 0
            for cand in cands:
                s = fuzz.token_sort_ratio(nn, cand.normalized_name)
                if s > best_s:
                    best, best_s = cand, s
            if best and best_s >= FUZZ_THRESHOLD:
                return best
    return None


def upsert_company(db: Session, data: dict, *, source_key: str, source_url: str | None, method: str,
                   published_at: datetime | None = None, excerpt: str | None = None, confidence: int = 50) -> tuple[Company, bool]:
    name = data.get("name") or data.get("legal_name")
    country = data.get("country")
    if country == "BR":
        raise ValueError("Brasil está excluido de la cobertura")
    domain = canonical_domain(data.get("website") or data.get("domain"))
    c = find_company(db, name=name, country=country, domain=domain, public_id=data.get("public_id"),
                     wikidata_id=data.get("wikidata_id"))
    created = False
    if c is None:
        c = Company(name=name, normalized_name=normalize_company_name(name), country=country, extra={})
        db.add(c)
        db.flush()
        created = True
        audit(db, "alta", "company", c.id, None, {"name": name, "source": source_key})
    for f in ("legal_name", "industry", "size", "public_id", "public_id_type", "wikidata_id", "description", "entity_type"):
        if data.get(f):
            if f in ("industry", "description") and getattr(c, f):
                continue  # no pisar el rubro/descr existente por una fuente secundaria
            _set(db, c, f, data[f], "company")
    if domain and not c.domain:
        _set(db, c, "domain", domain, "company")
        _set(db, c, "website", data.get("website") or f"https://{domain}", "company")
        c.domain_status = data.get("domain_status", "publicado")
    if data.get("activities"):
        c.activities = data["activities"][:30]
    if data.get("secondary_industries"):
        c.secondary_industries = sorted(set((c.secondary_industries or []) + data["secondary_industries"]))
    extra = dict(c.extra or {})
    for k in ("province", "city", "company_type", "founded", "registry_updated", "dataset_updated", "state", "matched_clae",
              "listed_by", "sources"):
        if data.get(k):
            extra[k] = data[k]
    srcs = set(extra.get("source_keys", []))
    srcs.add(source_key)
    extra["source_keys"] = sorted(srcs)
    c.extra = extra
    if name and normalize_company_name(name) != c.normalized_name:
        nn = normalize_company_name(name)
        if nn and not db.query(CompanyAlias).filter_by(company_id=c.id, normalized=nn).first():
            db.add(CompanyAlias(company_id=c.id, alias=name, normalized=nn))
    c.last_checked_at = utcnow()
    for field in ("name", "legal_name", "public_id", "industry", "website"):
        v = data.get(field) if field != "website" else (data.get("website") or None)
        if v:
            add_evidence(db, "company", c.id, field, v, source_url=source_url, source_key=source_key, method=method,
                         published_at=published_at, excerpt=excerpt, confidence=confidence)
    return c, created


# ----------------------------------------------------------------------------- personas
def upsert_person(db: Session, data: dict, *, source_key: str, source_url: str | None, method: str,
                  published_at: datetime | None, excerpt: str | None, confidence: int = 50) -> tuple[Person | None, bool]:
    first, last = (data.get("first_name") or "").strip(), (data.get("last_name") or "").strip()
    full = (data.get("full_name") or f"{first} {last}").strip()
    if not full or len(full.split()) < 2:
        return None, False
    if is_excluded(db, "persona", norm_text(full)):
        return None, False
    if not first or not last:
        parts = full.split()
        first, last = parts[0], " ".join(parts[1:])
    nn = norm_text(full)
    company_id = data.get("company_id")
    q = db.query(Person).filter(Person.normalized_name == nn)
    p = q.filter(Person.company_id == company_id).first() if company_id else q.filter(Person.company_id.is_(None)).first()
    created = False
    if p is None:
        p = Person(first_name=first, last_name=last, full_name=full, normalized_name=nn, company_id=company_id)
        db.add(p)
        db.flush()
        created = True
        audit(db, "alta", "person", p.id, None, {"name": full, "source": source_key})
    for f in ("title_raw", "title_normalized", "area", "decision_level", "country", "regional_scope", "profile_url"):
        if data.get(f):
            _set(db, p, f, data[f], "person")
    if data.get("decision_score"):
        p.decision_score = max(p.decision_score or 0, int(data["decision_score"]))
    p.last_checked_at = utcnow()
    add_evidence(db, "person", p.id, "identidad", full, source_url=source_url, source_key=source_key, method=method,
                 published_at=published_at, excerpt=excerpt, confidence=confidence)
    if data.get("title_raw"):
        add_evidence(db, "person", p.id, "cargo", data["title_raw"], source_url=source_url, source_key=source_key,
                     method=method, published_at=published_at, excerpt=excerpt, confidence=confidence)
    return p, created


def upsert_contact(db: Session, *, kind: str, value: str, company_id: int | None, person_id: int | None = None,
                   scope: str = "institucional", area: str | None = None, source_url: str | None, source_key: str,
                   published_at: datetime | None = None, status: str = "publicado_por_empresa", method: str = "html",
                   excerpt: str | None = None) -> tuple[ContactChannel | None, bool]:
    if kind == "email" and is_excluded(db, "email", value):
        return None, False
    v = value.strip()
    if kind == "email":
        v = v.lower()
    cc = db.query(ContactChannel).filter_by(company_id=company_id, person_id=person_id, kind=kind, value=v).first()
    created = False
    if cc is None:
        cc = ContactChannel(company_id=company_id, person_id=person_id, kind=kind, value=v, scope=scope, area=area,
                            source_url=source_url, published_at=published_at, verification_status=status)
        db.add(cc)
        db.flush()
        created = True
    cc.last_checked_at = utcnow()
    add_evidence(db, "contact", cc.id, kind, v, source_url=source_url, source_key=source_key, method=method,
                 published_at=published_at, excerpt=excerpt, confidence=60)
    return cc, created


# ----------------------------------------------------------------------------- oportunidades y señales
def upsert_opportunity(db: Session, data: dict, *, source_key: str, status: str, fit: int, fit_why: list[str],
                       services: list[str], summary: str | None) -> tuple[Opportunity, bool]:
    ext = str(data.get("external_id") or data.get("url") or data.get("title"))[:200]
    o = db.query(Opportunity).filter_by(source_key=source_key, external_id=ext).first()
    created = False
    if o is None:
        o = Opportunity(source_key=source_key, external_id=ext, kind=data.get("kind", "licitacion_publica"),
                        title=data.get("title") or "(sin título)", status=status)
        db.add(o)
        db.flush()
        created = True
    elif o.status != status:
        audit(db, "cambio_estado", "opportunity", o.id, {"status": o.status}, {"status": status})
    for f in ("title", "description", "buyer", "country", "published_at", "deadline_at", "budget", "currency",
              "requirements", "url", "submission_channel"):
        v = data.get(f)
        if v not in (None, ""):
            setattr(o, f, truncate(v, 4000) if isinstance(v, str) else v)
    o.status = status
    o.status_detail = truncate(data.get("raw_status"), 200)
    o.fit_score, o.fit_explanation, o.services = fit, fit_why, services
    o.summary = summary
    if data.get("documents"):
        existing = {d.url for d in db.query(OpportunityDocument).filter_by(opportunity_id=o.id)}
        for d in data["documents"]:
            if d.get("url") and d["url"] not in existing:
                db.add(OpportunityDocument(opportunity_id=o.id, title=truncate(d.get("title"), 400), url=d["url"][:800],
                                           doc_type=d.get("type")))
    if created:
        add_evidence(db, "opportunity", o.id, "publicacion", o.title, source_url=o.url, source_key=source_key,
                     method="api", published_at=o.published_at, excerpt=truncate(o.description, 500), confidence=80)
    return o, created


def upsert_signal(db: Session, data: dict) -> tuple[BusinessSignal, bool]:
    s = db.query(BusinessSignal).filter_by(url=data["url"][:800]).first()
    created = False
    if s is None:
        s = BusinessSignal(url=data["url"][:800], title=truncate(data["title"], 800) or "", source_key=data["source_key"],
                           signal_type=data["signal_type"])
        db.add(s)
        db.flush()
        created = True
    for f in ("company_id", "company_name", "country", "signal_type", "summary", "source_domain", "published_at",
              "language", "potential_services", "rationale", "next_action", "confidence", "related_person_id"):
        if data.get(f) is not None:
            setattr(s, f, data[f])
    s.is_inference = True
    if created:
        add_evidence(db, "signal", s.id, "senal", s.title, source_url=s.url, source_key=s.source_key, method="news",
                     published_at=s.published_at, excerpt=s.summary, confidence=s.confidence or 40)
    return s, created
