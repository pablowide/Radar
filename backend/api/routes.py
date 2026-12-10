"""API interna (sección 22). Todas las rutas requieren sesión salvo /api/health y /api/auth/*."""
from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, text
from sqlalchemy.orm import Session

from backend.db import get_db
from backend.engines.m01_query import SearchParams, build_plan
from backend.models import (CRM_STATUSES, AuditLog, Brand, BusinessSignal, Company, CompanyRelationship, ContactChannel,
                            CrmActivity, CrmRecord, Evidence, ExclusionRequest, JobRun, LeadScore, Opportunity,
                            OpportunityDocument, Person, QuotaUsage, RefreshSchedule, SearchJob, SearchQuery, Setting,
                            Source, User, utcnow)
from backend.config import get_settings
from backend.scheduler.jobs import enqueue
from backend.security import auth as authmod
from backend.security.auth import COOKIE, authenticate, create_user, current_user, has_users, require_admin
from backend.services import llm
from backend.services.catalog import countries_cfg, industries_cfg, roles_cfg, services_cfg
from backend.services.classify import OPP_STATUSES, SIGNAL_TYPES
from backend.services.ingest import audit

public = APIRouter(prefix="/api")
api = APIRouter(prefix="/api", dependencies=[Depends(current_user)])


def page(q, page: int, size: int):
    total = q.order_by(None).count()
    items = q.offset((page - 1) * size).limit(size).all()
    return total, items


def d(o, fields):
    out = {}
    for f in fields:
        v = getattr(o, f)
        out[f] = v.isoformat() if isinstance(v, datetime) else v
    return out


# ----------------------------------------------------------------------------- auth / health
class LoginIn(BaseModel):
    username: str
    password: str


@public.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("select 1"))
    return {"ok": True, "time": utcnow().isoformat(), "ia_local": llm.status(), "setup_required": not has_users() and not get_settings().public_mode}


class RegisterIn(BaseModel):
    email: str
    password: str
    full_name: str | None = None


class TokenIn(BaseModel):
    token: str
    password: str | None = None


class EmailIn(BaseModel):
    email: str


def _ip(request: Request) -> str:
    return request.client.host if request.client else "?"


@public.get("/auth/options")
def auth_options():
    s = get_settings()
    return {"registration": s.registration_enabled, "domains": s.email_domains, "email_ready": s.smtp_ready,
            "setup_required": not has_users() and not s.public_mode}


@public.post("/auth/register")
def register(body: RegisterIn, request: Request):
    try:
        state = authmod.register(body.email, body.password, body.full_name, _ip(request))
    except ValueError as e:
        raise HTTPException(400, str(e))
    if state == "pendiente_aprobacion":
        return {"ok": True, "message": "Cuenta creada. Un administrador tiene que aprobarla antes de que puedas entrar."}
    return {"ok": True, "message": "Si el email es válido, te enviamos un enlace para confirmar la cuenta. Revisá tu bandeja (y spam)."}


@public.post("/auth/verify")
def verify(body: TokenIn):
    if not authmod.verify_email(body.token):
        raise HTTPException(400, "El enlace venció o no es válido. Registrate de nuevo para recibir otro.")
    return {"ok": True}


@public.post("/auth/forgot")
def forgot(body: EmailIn, request: Request):
    authmod.forgot_password(body.email, _ip(request))
    return {"ok": True, "message": "Si la cuenta existe, te enviamos un enlace para restablecer la contraseña."}


@public.post("/auth/reset")
def reset(body: TokenIn):
    try:
        authmod.reset_password(body.token, body.password or "")
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True}


@public.post("/auth/setup")
def setup(body: LoginIn):
    """Crea el primer usuario. Solo funciona si no existe ninguno y la app NO está publicada en internet
    (en el servidor el administrador se crea por consola: python -m backend.cli create-admin)."""
    if get_settings().public_mode:
        raise HTTPException(403, "En el servidor el administrador se crea por consola")
    if has_users():
        raise HTTPException(409, "Ya existe un usuario")
    try:
        create_user(body.username, body.password)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True}


@public.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response):
    token = authenticate(body.username, body.password, request.client.host if request.client else "?")
    s = get_settings()
    response.set_cookie(COOKIE, token, httponly=True, samesite="lax", secure=s.public_mode or request.url.scheme == "https",
                        max_age=s.session_hours * 3600)
    return {"ok": True}


@public.post("/auth/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE)
    return {"ok": True}


@api.get("/me")
def me(user=Depends(current_user)):
    return user


# ----------------------------------------------------------------------------- usuarios (admin)
class UserPatch(BaseModel):
    active: bool | None = None
    role: str | None = None


@api.get("/users")
def list_users(db: Session = Depends(get_db), admin=Depends(require_admin)):
    return {"items": [{"id": u.id, "username": u.username, "email": u.email, "name": u.full_name, "role": u.role,
                       "active": u.active, "email_verified": u.email_verified, "created_at": u.created_at,
                       "last_login_at": u.last_login_at} for u in db.query(User).order_by(User.id)]}


@api.patch("/users/{uid}")
def patch_user(uid: int, body: UserPatch, db: Session = Depends(get_db), admin=Depends(require_admin)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "No encontrado")
    if u.id == admin["id"] and (body.active is False or (body.role and body.role != "admin")):
        raise HTTPException(400, "No podés desactivarte ni quitarte el rol de administrador")
    before = {"active": u.active, "role": u.role}
    if body.active is not None:
        u.active = body.active
        if body.active and u.email and not u.email_verified:
            u.email_verified = True  # aprobación manual cuando no hay SMTP
    if body.role in ("admin", "usuario"):
        u.role = body.role
    u.password_changed_at = utcnow()  # cierra sus sesiones abiertas para aplicar el cambio
    db.add(AuditLog(user=admin["username"], action="usuario_actualizado", entity_type="user", entity_id=u.id,
                    before=before, after={"active": u.active, "role": u.role}))
    db.commit()
    return {"ok": True}


@api.get("/meta")
def meta():
    return {
        "countries": countries_cfg()["countries"],
        "industries": {k: {"name": v["name"], "subsectors": v.get("subsectors", [])} for k, v in industries_cfg().items()},
        "services": {k: v["label"] for k, v in services_cfg()["services"].items()},
        "areas": {k: v["label"] for k, v in roles_cfg().items()},
        "roles": sorted({r["canonical"] for a in roles_cfg().values() for r in a["roles"]}),
        "opportunity_statuses": OPP_STATUSES, "signal_types": list(SIGNAL_TYPES), "crm_statuses": CRM_STATUSES,
    }


# ----------------------------------------------------------------------------- búsqueda
class SearchIn(SearchParams):
    save: bool = False
    name: str | None = None
    schedule_hours: int | None = None


@api.post("/search/plan")
def search_plan(body: SearchParams):
    return build_plan(body)


@api.post("/search")
def search(body: SearchIn, db: Session = Depends(get_db), user=Depends(current_user)):
    params = body.model_dump(exclude={"save", "name", "schedule_hours"})
    q = SearchQuery(params=params, mode=body.depth, saved=body.save or body.depth == "continuo", name=body.name or body.text,
                    schedule_hours=body.schedule_hours)
    db.add(q)
    db.flush()
    db.commit()
    job_id = enqueue("search", {"params": params}, query_id=q.id, dedupe_key=f"search:{q.id}")
    # Resultados locales inmediatos (modo rápido): FTS sobre la base propia
    local = []
    term = body.company or body.brand or body.group or body.text or body.industry
    if term:
        local = _fts_companies(db, term, 25)
    return {"job_id": job_id, "query_id": q.id, "local_results": local}


def _fts_companies(db: Session, term: str, limit: int):
    import re as _re
    words = [w for w in _re.findall(r"\w+", term) if len(w) > 2]
    if not words:
        return []
    expr = " OR ".join(f'"{w}"*' for w in words[:6])
    rows = db.execute(text("SELECT rowid FROM companies_fts WHERE companies_fts MATCH :q ORDER BY rank LIMIT :l"),
                      {"q": expr, "l": limit}).fetchall()
    ids = [r[0] for r in rows]
    comps = db.query(Company).filter(Company.id.in_(ids)).all() if ids else []
    return [company_brief(c) for c in comps]


@api.get("/search/jobs/{job_id}")
def job_status(job_id: int, db: Session = Depends(get_db)):
    j = db.get(SearchJob, job_id)
    if not j:
        raise HTTPException(404, "Trabajo inexistente")
    runs = db.query(JobRun).filter(JobRun.job_id == job_id).order_by(JobRun.id).all()
    plan = db.get(SearchQuery, j.query_id).plan if j.query_id else None
    return {**d(j, ["id", "kind", "status", "attempts", "error", "started_at", "finished_at", "heartbeat_at", "query_id"]),
            "progress": j.progress, "plan": plan,
            "runs": [d(r, ["source_key", "step", "status", "items", "detail", "started_at", "finished_at"]) for r in runs]}


@api.post("/search/jobs/{job_id}/cancel")
def job_cancel(job_id: int, db: Session = Depends(get_db)):
    j = db.get(SearchJob, job_id) or _404()
    j.status = "cancelado"
    return {"ok": True}


@api.post("/search/jobs/{job_id}/pause")
def job_pause(job_id: int, db: Session = Depends(get_db)):
    j = db.get(SearchJob, job_id) or _404()
    if j.status in ("pendiente", "en_curso"):
        j.status = "pausado"
    return {"ok": True}


@api.post("/search/jobs/{job_id}/resume")
def job_resume(job_id: int, db: Session = Depends(get_db)):
    j = db.get(SearchJob, job_id) or _404()
    if j.status in ("pausado", "cancelado", "error"):
        j.status = "pendiente" if j.status != "pausado" else "en_curso"
        if j.status == "en_curso" and not j.heartbeat_at:
            j.status = "pendiente"
        j.attempts = 0 if j.status == "pendiente" else j.attempts
    return {"ok": True}


def _404():
    raise HTTPException(404, "No encontrado")


@api.get("/searches")
def saved_searches(db: Session = Depends(get_db)):
    qs = db.query(SearchQuery).order_by(SearchQuery.id.desc()).limit(200).all()
    return [d(q, ["id", "name", "params", "mode", "saved", "schedule_hours", "created_at"]) for q in qs]


@api.patch("/searches/{qid}")
def update_search(qid: int, body: dict, db: Session = Depends(get_db)):
    q = db.get(SearchQuery, qid) or _404()
    for k in ("saved", "name", "schedule_hours"):
        if k in body:
            setattr(q, k, body[k])
    return {"ok": True}


@api.get("/jobs")
def jobs(status: str | None = None, db: Session = Depends(get_db), p: int = 1, size: int = Query(50, le=200)):
    q = db.query(SearchJob)
    if status:
        q = q.filter(SearchJob.status == status)
    total, items = page(q.order_by(SearchJob.id.desc()), p, size)
    return {"total": total, "items": [d(j, ["id", "kind", "status", "attempts", "payload", "progress", "error", "created_at",
                                            "started_at", "finished_at"]) for j in items]}


# ----------------------------------------------------------------------------- empresas
def company_brief(c: Company) -> dict:
    return {**d(c, ["id", "name", "legal_name", "country", "industry", "size", "domain", "website", "domain_status", "public_id",
                    "public_id_type", "wikidata_id", "entity_type", "activity_status", "confidence", "commercial_potential",
                    "review_status", "favorite", "last_checked_at"]),
            "sources": (c.extra or {}).get("source_keys", [])}


@api.get("/companies")
def companies(q: str | None = None, country: list[str] = Query(None), industry: str | None = None,
              entity_type: str | None = None, has_domain: bool | None = None, has_contact: bool | None = None,
              review_status: str | None = None, favorite: bool | None = None, min_score: int | None = None,
              sort: str = "-commercial_potential", p: int = 1, size: int = Query(50, le=500), db: Session = Depends(get_db)):
    query = db.query(Company)
    if q:
        ids = [c["id"] for c in _fts_companies(db, q, 2000)]
        query = query.filter(or_(Company.id.in_(ids), Company.name.ilike(f"%{q}%"), Company.public_id == q))
    if country:
        query = query.filter(Company.country.in_(country))
    if industry:
        query = query.filter(Company.industry == industry)
    if entity_type:
        query = query.filter(Company.entity_type == entity_type)
    if has_domain is not None:
        query = query.filter(Company.domain.isnot(None) if has_domain else Company.domain.is_(None))
    if has_contact:
        query = query.filter(Company.id.in_(db.query(ContactChannel.company_id)))
    if review_status:
        query = query.filter(Company.review_status == review_status)
    if favorite is not None:
        query = query.filter(Company.favorite.is_(favorite))
    if min_score is not None:
        query = query.filter(Company.commercial_potential >= min_score)
    col = getattr(Company, sort.lstrip("-"), Company.commercial_potential)
    query = query.order_by(col.desc() if sort.startswith("-") else col.asc(), Company.id)
    total, items = page(query, p, size)
    return {"total": total, "items": [company_brief(c) for c in items]}


def evidence_for(db, entity_type: str, entity_id: int):
    evs = db.query(Evidence).filter_by(entity_type=entity_type, entity_id=entity_id).order_by(Evidence.retrieved_at.desc()).limit(100).all()
    return [d(e, ["id", "field", "value", "source_url", "source_key", "source_type", "published_at", "retrieved_at",
                  "extraction_method", "evidence_excerpt", "confidence", "status"]) for e in evs]


@api.get("/companies/{cid}")
def company_detail(cid: int, db: Session = Depends(get_db)):
    c = db.get(Company, cid) or _404()
    rels = db.query(CompanyRelationship).filter(or_(CompanyRelationship.parent_id == cid, CompanyRelationship.child_id == cid)).all()
    rel_out = []
    for r in rels:
        other = db.get(Company, r.child_id if r.parent_id == cid else r.parent_id)
        rel_out.append({"relation": r.relation, "direction": "hijo" if r.parent_id == cid else "padre", "status": r.status,
                        "company": company_brief(other) if other else None})
    people = db.query(Person).filter_by(company_id=cid).order_by(Person.decision_score.desc()).all()
    contacts = db.query(ContactChannel).filter_by(company_id=cid, person_id=None).all()
    ls = db.query(LeadScore).filter_by(entity_type="company", entity_id=cid).first()
    return {
        **company_brief(c), "description": c.description, "activities": c.activities, "extra": c.extra,
        "aliases": [a.alias for a in c.aliases],
        "brands": [d(b, ["id", "name", "country", "status", "wikidata_id"]) for b in c.brands],
        "relationships": rel_out,
        "people": [person_brief(x) for x in people],
        "contacts": [contact_brief(x) for x in contacts],
        "opportunities": [opp_brief(o) for o in db.query(Opportunity).filter_by(company_id=cid)],
        "signals": [signal_brief(s) for s in db.query(BusinessSignal).filter_by(company_id=cid).order_by(BusinessSignal.published_at.desc()).limit(50)],
        "lead_score": {"score": ls.score, "breakdown": ls.breakdown, "computed_at": ls.computed_at.isoformat()} if ls else None,
        "evidence": evidence_for(db, "company", cid),
        "crm": crm_for(db, company_id=cid),
        "history": [d(a, ["at", "user", "action", "before", "after", "detail"]) for a in
                    db.query(AuditLog).filter_by(entity_type="company", entity_id=cid).order_by(AuditLog.at.desc()).limit(50)],
    }


class CompanyPatch(BaseModel):
    favorite: bool | None = None
    review_status: str | None = None
    domain: str | None = None
    website: str | None = None
    industry: str | None = None
    size: str | None = None
    name: str | None = None


@api.patch("/companies/{cid}")
def company_patch(cid: int, body: CompanyPatch, db: Session = Depends(get_db), user=Depends(current_user)):
    c = db.get(Company, cid) or _404()
    before, after = {}, {}
    for k, v in body.model_dump(exclude_none=True).items():
        before[k], after[k] = getattr(c, k), v
        setattr(c, k, v)
        if k in ("domain", "website"):
            from backend.services.text import canonical_domain
            c.domain = canonical_domain(v)
            c.domain_status = "confirmado_manual"
    audit(db, "edicion_manual", "company", cid, before, after, user=user["username"])
    return company_brief(c)


@api.delete("/companies/{cid}")
def company_delete(cid: int, db: Session = Depends(get_db), user=Depends(require_admin)):
    c = db.get(Company, cid) or _404()
    audit(db, "eliminacion", "company", cid, {"name": c.name}, None, user=user["username"])
    db.query(Evidence).filter_by(entity_type="company", entity_id=cid).delete()
    db.delete(c)
    return {"ok": True}


@api.get("/graph/{cid}")
def graph(cid: int, db: Session = Depends(get_db)):
    """Grafo grupo → subsidiaria → marca → decisor (para el mapa de grupos)."""
    nodes, edges, seen = [], [], set()

    def add(c: Company, depth: int):
        if c.id in seen or depth > 2:
            return
        seen.add(c.id)
        nodes.append({"id": f"c{c.id}", "label": c.name, "type": c.entity_type, "country": c.country, "status": c.activity_status})
        for b in c.brands:
            nodes.append({"id": f"b{b.id}", "label": b.name, "type": "marca", "status": b.status})
            edges.append({"from": f"c{c.id}", "to": f"b{b.id}", "relation": "marca"})
        for p in db.query(Person).filter_by(company_id=c.id).limit(30):
            nodes.append({"id": f"p{p.id}", "label": f"{p.full_name} · {p.title_normalized or p.title_raw}", "type": "decisor"})
            edges.append({"from": f"c{c.id}", "to": f"p{p.id}", "relation": "decisor"})
        for r in db.query(CompanyRelationship).filter_by(parent_id=c.id):
            child = db.get(Company, r.child_id)
            if child:
                edges.append({"from": f"c{c.id}", "to": f"c{child.id}", "relation": r.relation, "status": r.status})
                add(child, depth + 1)

    root = db.get(Company, cid) or _404()
    parent = db.query(CompanyRelationship).filter_by(child_id=cid, relation="subsidiaria").first()
    if parent:
        root = db.get(Company, parent.parent_id) or root
    add(root, 0)
    return {"nodes": nodes, "edges": edges}


# ----------------------------------------------------------------------------- personas y contactos
def person_brief(p: Person) -> dict:
    return {**d(p, ["id", "first_name", "last_name", "full_name", "company_id", "title_raw", "title_normalized", "area",
                    "decision_level", "decision_score", "country", "regional_scope", "profile_url", "confidence",
                    "role_status", "review_status", "do_not_contact", "favorite", "last_checked_at"]),
            "company": p.company.name if p.company else None}


def contact_brief(c: ContactChannel) -> dict:
    return d(c, ["id", "company_id", "person_id", "kind", "scope", "area", "value", "verification_status",
                 "verification_detail", "source_url", "published_at", "last_checked_at"])


@api.get("/people")
def people(q: str | None = None, country: list[str] = Query(None), area: str | None = None, level: str | None = None,
           company_id: int | None = None, p: int = 1, size: int = Query(50, le=500), db: Session = Depends(get_db)):
    query = db.query(Person).filter(Person.do_not_contact.is_(False))
    if q:
        query = query.filter(or_(Person.full_name.ilike(f"%{q}%"), Person.title_raw.ilike(f"%{q}%")))
    if country:
        query = query.filter(Person.country.in_(country))
    if area:
        query = query.filter(Person.area == area)
    if level:
        query = query.filter(Person.decision_level == level)
    if company_id:
        query = query.filter(Person.company_id == company_id)
    total, items = page(query.order_by(Person.decision_score.desc(), Person.id), p, size)
    return {"total": total, "items": [person_brief(x) for x in items]}


@api.get("/people/{pid}")
def person_detail(pid: int, db: Session = Depends(get_db)):
    p = db.get(Person, pid) or _404()
    from backend.models import EmploymentHistory
    return {**person_brief(p),
            "contacts": [contact_brief(c) for c in db.query(ContactChannel).filter_by(person_id=pid)],
            "employment": [d(e, ["company_id", "title", "status", "evidence_date", "source_url"]) for e in db.query(EmploymentHistory).filter_by(person_id=pid)],
            "evidence": evidence_for(db, "person", pid), "crm": crm_for(db, person_id=pid)}


class PersonPatch(BaseModel):
    title_raw: str | None = None
    profile_url: str | None = None
    role_status: str | None = None
    review_status: str | None = None
    favorite: bool | None = None
    do_not_contact: bool | None = None


@api.patch("/people/{pid}")
def person_patch(pid: int, body: PersonPatch, db: Session = Depends(get_db), user=Depends(current_user)):
    p = db.get(Person, pid) or _404()
    before, after = {}, {}
    for k, v in body.model_dump(exclude_none=True).items():
        if k == "profile_url" and v and not v.startswith("https://"):
            raise HTTPException(400, "URL inválida")
        before[k], after[k] = getattr(p, k), v
        setattr(p, k, v)
        if k == "profile_url":
            from backend.services.ingest import add_evidence
            add_evidence(db, "person", pid, "perfil", v, source_url=v, source_key="manual", method="manual",
                         excerpt=f"Ingresado manualmente por {user['username']}", confidence=70)
    audit(db, "edicion_manual", "person", pid, before, after, user=user["username"])
    return person_brief(p)


@api.delete("/people/{pid}")
def person_delete(pid: int, exclude: bool = True, db: Session = Depends(get_db), user=Depends(current_user)):
    """Eliminación a solicitud: borra la persona, sus canales y evidencia; opcionalmente la excluye para siempre."""
    p = db.get(Person, pid) or _404()
    from backend.services.text import norm_text
    if exclude:
        if not db.query(ExclusionRequest).filter_by(kind="persona", value=norm_text(p.full_name)).first():
            db.add(ExclusionRequest(kind="persona", value=norm_text(p.full_name), reason="eliminado a solicitud", requested_by=user["username"]))
        for c in db.query(ContactChannel).filter_by(person_id=pid, kind="email"):
            if not db.query(ExclusionRequest).filter_by(kind="email", value=c.value).first():
                db.add(ExclusionRequest(kind="email", value=c.value, reason="eliminado a solicitud", requested_by=user["username"]))
    db.query(Evidence).filter_by(entity_type="person", entity_id=pid).delete()
    audit(db, "eliminacion", "person", pid, {"name": "[eliminado]"}, None, user=user["username"])
    db.delete(p)
    return {"ok": True}


@api.get("/contacts")
def contacts(kind: str | None = None, status: str | None = None, area: str | None = None, country: list[str] = Query(None),
             p: int = 1, size: int = Query(50, le=500), db: Session = Depends(get_db)):
    q = db.query(ContactChannel, Company).outerjoin(Company, Company.id == ContactChannel.company_id)
    if kind:
        q = q.filter(ContactChannel.kind == kind)
    if status:
        q = q.filter(ContactChannel.verification_status == status)
    if area:
        q = q.filter(ContactChannel.area == area)
    if country:
        q = q.filter(Company.country.in_(country))
    total = q.count()
    rows = q.order_by(ContactChannel.id.desc()).offset((p - 1) * size).limit(size).all()
    return {"total": total, "items": [dict(contact_brief(c), company=co.name if co else None, country=co.country if co else None) for c, co in rows]}


class ExclusionIn(BaseModel):
    kind: str = Field(pattern="^(email|dominio|persona|empresa)$")
    value: str
    reason: str | None = None


@api.get("/exclusions")
def exclusions(db: Session = Depends(get_db)):
    return [d(e, ["id", "kind", "value", "reason", "requested_by", "created_at"]) for e in db.query(ExclusionRequest).order_by(ExclusionRequest.id.desc())]


@api.post("/exclusions")
def add_exclusion(body: ExclusionIn, db: Session = Depends(get_db), user=Depends(current_user)):
    from backend.services.text import norm_text
    v = body.value.strip().lower() if body.kind != "persona" else norm_text(body.value)
    if not db.query(ExclusionRequest).filter_by(kind=body.kind, value=v).first():
        db.add(ExclusionRequest(kind=body.kind, value=v, reason=body.reason, requested_by=user["username"]))
    removed = 0
    if body.kind == "email":
        removed = db.query(ContactChannel).filter(ContactChannel.value == v).delete()
    elif body.kind == "dominio":
        removed = db.query(ContactChannel).filter(ContactChannel.kind == "email", ContactChannel.value.like(f"%@{v}")).delete(synchronize_session=False)
    elif body.kind == "persona":
        for p in db.query(Person).filter(Person.normalized_name == v):
            p.do_not_contact = True
            removed += 1
    audit(db, "exclusion", body.kind, None, None, {"value": v}, user=user["username"], detail=body.reason)
    return {"ok": True, "afectados": removed}


# ----------------------------------------------------------------------------- oportunidades y señales
def opp_brief(o: Opportunity) -> dict:
    return d(o, ["id", "external_id", "source_key", "kind", "title", "description", "buyer", "company_id", "country",
                 "services", "published_at", "deadline_at", "budget", "currency", "requirements", "status", "status_detail",
                 "url", "submission_channel", "summary", "fit_score", "fit_explanation", "favorite", "updated_at"])


@api.get("/opportunities")
def opportunities(status: list[str] = Query(None), kind: str | None = None, country: list[str] = Query(None),
                  service: str | None = None, min_fit: int = 0, q: str | None = None, active_only: bool = False,
                  sort: str = "-published_at", p: int = 1, size: int = Query(50, le=500), db: Session = Depends(get_db)):
    query = db.query(Opportunity).filter(Opportunity.fit_score >= min_fit)
    if status:
        query = query.filter(Opportunity.status.in_(status))
    if active_only:
        query = query.filter(Opportunity.status.in_(["abierta_confirmada", "convocatoria_proxima", "concurso_privado_publicado",
                                                     "revision_agencia_anunciada", "fecha_desconocida", "registro_proveedor"]))
    if kind:
        query = query.filter(Opportunity.kind == kind)
    if country:
        query = query.filter(Opportunity.country.in_(country))
    if service:
        query = query.filter(Opportunity.services.like(f'%"{service}"%'))
    if q:
        query = query.filter(or_(Opportunity.title.ilike(f"%{q}%"), Opportunity.buyer.ilike(f"%{q}%")))
    col = getattr(Opportunity, sort.lstrip("-"), Opportunity.published_at)
    query = query.order_by(col.desc().nullslast() if sort.startswith("-") else col.asc().nullslast(), Opportunity.id.desc())
    total, items = page(query, p, size)
    return {"total": total, "items": [opp_brief(o) for o in items]}


@api.get("/opportunities/{oid}")
def opportunity_detail(oid: int, db: Session = Depends(get_db)):
    o = db.get(Opportunity, oid) or _404()
    return {**opp_brief(o), "documents": [d(x, ["title", "url", "doc_type"]) for x in db.query(OpportunityDocument).filter_by(opportunity_id=oid)],
            "evidence": evidence_for(db, "opportunity", oid),
            "history": [d(a, ["at", "action", "before", "after"]) for a in db.query(AuditLog).filter_by(entity_type="opportunity", entity_id=oid)]}


@api.patch("/opportunities/{oid}")
def opportunity_patch(oid: int, body: dict, db: Session = Depends(get_db)):
    o = db.get(Opportunity, oid) or _404()
    if "favorite" in body:
        o.favorite = bool(body["favorite"])
    if "company_id" in body:
        o.company_id = body["company_id"]
    return opp_brief(o)


def signal_brief(s: BusinessSignal) -> dict:
    return d(s, ["id", "company_id", "company_name", "country", "signal_type", "title", "summary", "url", "source_key",
                 "source_domain", "published_at", "potential_services", "rationale", "next_action", "confidence",
                 "is_inference", "favorite"])


@api.get("/signals")
def signals(type: list[str] = Query(None), country: list[str] = Query(None), company_id: int | None = None,
            q: str | None = None, days: int | None = None, p: int = 1, size: int = Query(50, le=500), db: Session = Depends(get_db)):
    query = db.query(BusinessSignal)
    if type:
        query = query.filter(BusinessSignal.signal_type.in_(type))
    if country:
        query = query.filter(BusinessSignal.country.in_(country))
    if company_id:
        query = query.filter(BusinessSignal.company_id == company_id)
    if q:
        query = query.filter(or_(BusinessSignal.title.ilike(f"%{q}%"), BusinessSignal.company_name.ilike(f"%{q}%")))
    if days:
        query = query.filter(BusinessSignal.published_at >= utcnow() - timedelta(days=days))
    total, items = page(query.order_by(BusinessSignal.published_at.desc().nullslast(), BusinessSignal.id.desc()), p, size)
    return {"total": total, "items": [signal_brief(s) for s in items]}


@api.patch("/signals/{sid}")
def signal_patch(sid: int, body: dict, db: Session = Depends(get_db)):
    s = db.get(BusinessSignal, sid) or _404()
    if "favorite" in body:
        s.favorite = bool(body["favorite"])
    return signal_brief(s)


# ----------------------------------------------------------------------------- fuentes, cuotas, programaciones
@api.get("/sources")
def sources(db: Session = Depends(get_db), category: str | None = None, country: str | None = None):
    q = db.query(Source)
    if category:
        q = q.filter(Source.category == category)
    rows = q.order_by(Source.category, Source.name).all()
    if country:
        rows = [s for s in rows if country in (s.countries or []) or "ALL" in (s.countries or [])]
    return [d(s, ["id", "key", "name", "url", "category", "countries", "industries", "access_type", "license",
                  "automation_permission", "requires_api_key", "requires_registration", "free_limit", "status", "enabled",
                  "adapter", "notes", "last_run_at", "last_success_at", "last_result_count", "last_error", "error_count",
                  "paused_until", "discovered"]) for s in rows]


@api.get("/sources/health")
def sources_health(db: Session = Depends(get_db)):
    rows = db.query(Source.status, func.count()).group_by(Source.status).all()
    return {"by_status": dict(rows), "ia_local": llm.status()}


class SourcePatch(BaseModel):
    enabled: bool | None = None
    automation_permission: str | None = None
    notes: str | None = None


@api.patch("/sources/{key}")
def source_patch(key: str, body: SourcePatch, db: Session = Depends(get_db), user=Depends(require_admin)):
    s = db.query(Source).filter_by(key=key).first() or _404()
    before = {"enabled": s.enabled, "automation_permission": s.automation_permission}
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(s, k, v)
    if body.enabled is False:
        s.status = "deshabilitado"
    elif body.enabled and s.status == "deshabilitado":
        s.status = "sin_comprobar"
    s.paused_until = None if body.enabled else s.paused_until
    audit(db, "fuente", "source", s.id, before, body.model_dump(exclude_none=True), user=user["username"])
    return {"ok": True}


@api.post("/sources/healthcheck")
def sources_healthcheck(keys: list[str] | None = None):
    return {"job_id": enqueue("healthcheck", {"keys": keys}, dedupe_key="healthcheck")}


@api.get("/quotas")
def quotas(db: Session = Depends(get_db)):
    rows = db.query(QuotaUsage).order_by(QuotaUsage.period.desc()).limit(200).all()
    srcs = db.query(Source).filter(Source.free_limit.isnot(None)).all()
    return {"usage": [d(r, ["source_key", "period", "used", "limit", "exhausted", "updated_at"]) for r in rows],
            "limits": [{"key": s.key, "name": s.name, "free_limit": s.free_limit, "status": s.status} for s in srcs],
            "policy": "Ningún conector contrata servicios pagos. Al agotarse una cuota gratuita, la fuente se pausa hasta su renovación."}


@api.get("/schedules")
def schedules(db: Session = Depends(get_db)):
    off = db.get(Setting, "offline_periods")
    return {"items": [d(s, ["id", "key", "label", "interval_hours", "enabled", "last_run_at", "next_run_at", "last_status"])
                      for s in db.query(RefreshSchedule).order_by(RefreshSchedule.interval_hours)],
            "offline_periods": (off.value if off else {}).get("periods", [])}


class ScheduleIn(BaseModel):
    key: str
    interval_hours: int | None = Field(None, ge=1, le=24 * 365)
    enabled: bool | None = None


@api.post("/schedules")
def schedule_update(body: ScheduleIn, db: Session = Depends(get_db), user=Depends(require_admin)):
    s = db.query(RefreshSchedule).filter_by(key=body.key).first() or _404()
    if body.interval_hours:
        s.interval_hours = body.interval_hours
        s.next_run_at = (s.last_run_at or utcnow()) + timedelta(hours=body.interval_hours)
    if body.enabled is not None:
        s.enabled = body.enabled
    audit(db, "programacion", "schedule", s.id, None, body.model_dump(exclude_none=True), user=user["username"])
    return {"ok": True}


class RefreshIn(BaseModel):
    schedule: str


@api.post("/refresh")
def refresh_now(body: RefreshIn):
    return {"job_id": enqueue("refresh", {"schedule": body.schedule}, dedupe_key=f"refresh:{body.schedule}")}


# ----------------------------------------------------------------------------- CRM
def crm_for(db, company_id=None, person_id=None):
    q = db.query(CrmRecord)
    q = q.filter_by(company_id=company_id) if company_id else q.filter_by(person_id=person_id)
    return [crm_brief(db, r) for r in q.all()]


def crm_brief(db, r: CrmRecord) -> dict:
    c = db.get(Company, r.company_id) if r.company_id else None
    p = db.get(Person, r.person_id) if r.person_id else None
    return {**d(r, ["id", "company_id", "person_id", "opportunity_id", "status", "owner", "last_contact_at", "next_action",
                    "next_action_at", "notes", "created_at", "updated_at"]),
            "company": c.name if c else None, "person": p.full_name if p else None, "title": p.title_normalized if p else None,
            "activities": [d(a, ["id", "kind", "content", "due_at", "done", "author", "created_at"]) for a in r.activities]}


class CrmIn(BaseModel):
    id: int | None = None
    company_id: int | None = None
    person_id: int | None = None
    opportunity_id: int | None = None
    status: str | None = None
    owner: str | None = None
    last_contact_at: datetime | None = None
    next_action: str | None = None
    next_action_at: datetime | None = None
    notes: str | None = None
    activity: str | None = None
    activity_kind: str = "nota"
    activity_due_at: datetime | None = None


@api.get("/crm")
def crm_list(status: str | None = None, db: Session = Depends(get_db)):
    q = db.query(CrmRecord)
    if status:
        q = q.filter_by(status=status)
    return [crm_brief(db, r) for r in q.order_by(CrmRecord.next_action_at.asc().nullslast(), CrmRecord.id.desc()).limit(1000)]


@api.post("/crm")
def crm_upsert(body: CrmIn, db: Session = Depends(get_db), user=Depends(current_user)):
    if body.status and body.status not in CRM_STATUSES:
        raise HTTPException(400, f"Estado inválido. Opciones: {CRM_STATUSES}")
    r = db.get(CrmRecord, body.id) if body.id else None
    if r is None:
        if not (body.company_id or body.person_id):
            raise HTTPException(400, "Indicar empresa o persona")
        r = db.query(CrmRecord).filter_by(company_id=body.company_id, person_id=body.person_id).first() or \
            CrmRecord(company_id=body.company_id, person_id=body.person_id, status="nuevo")
        db.add(r)
        db.flush()
    if body.person_id:
        p = db.get(Person, body.person_id)
        if p and p.do_not_contact and body.status not in (None, "no_contactar", "descartado"):
            raise HTTPException(409, "La persona está marcada como 'No contactar'")
    old = r.status
    for k in ("opportunity_id", "status", "owner", "last_contact_at", "next_action", "next_action_at", "notes"):
        v = getattr(body, k)
        if v is not None:
            setattr(r, k, v)
    if body.status and body.status != old:
        db.add(CrmActivity(crm_id=r.id, kind="cambio_estado", content=f"{old} → {body.status}", author=user["username"]))
        if body.status == "no_contactar" and r.person_id:
            db.get(Person, r.person_id).do_not_contact = True
    if body.activity:
        db.add(CrmActivity(crm_id=r.id, kind=body.activity_kind, content=body.activity, due_at=body.activity_due_at, author=user["username"]))
    db.flush()
    db.refresh(r)
    return crm_brief(db, r)


@api.patch("/crm/activities/{aid}")
def crm_activity_done(aid: int, body: dict, db: Session = Depends(get_db)):
    a = db.get(CrmActivity, aid) or _404()
    a.done = bool(body.get("done", True))
    return {"ok": True}


# ----------------------------------------------------------------------------- dashboard
@api.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    now = utcnow()
    active = ["abierta_confirmada", "convocatoria_proxima", "concurso_privado_publicado", "revision_agencia_anunciada"]
    opp_by_status = dict(db.query(Opportunity.status, func.count()).group_by(Opportunity.status).all())
    sig_by_type = dict(db.query(BusinessSignal.signal_type, func.count()).filter(BusinessSignal.published_at >= now - timedelta(days=30)).group_by(BusinessSignal.signal_type).all())
    comp_by_country = dict(db.query(Company.country, func.count()).group_by(Company.country).all())
    src_by_status = dict(db.query(Source.status, func.count()).group_by(Source.status).all())
    closing = db.query(Opportunity).filter(Opportunity.status == "abierta_confirmada", Opportunity.deadline_at >= now,
                                           Opportunity.deadline_at <= now + timedelta(days=15)).order_by(Opportunity.deadline_at).limit(8).all()
    top_opps = db.query(Opportunity).filter(Opportunity.status.in_(active + ["fecha_desconocida"]), Opportunity.fit_score >= 50) \
        .order_by(Opportunity.published_at.desc().nullslast()).limit(8).all()
    top_sig = db.query(BusinessSignal).filter(BusinessSignal.signal_type.in_(["cambio_agencia", "cambio_liderazgo", "rebranding"])) \
        .order_by(BusinessSignal.published_at.desc().nullslast()).limit(8).all()
    top_comp = db.query(Company).filter(Company.commercial_potential > 0).order_by(Company.commercial_potential.desc()).limit(8).all()
    reminders = db.query(CrmRecord).filter(CrmRecord.next_action_at.isnot(None), CrmRecord.next_action_at <= now + timedelta(days=7)) \
        .order_by(CrmRecord.next_action_at).limit(8).all()
    daily = db.execute(text("SELECT date(published_at) d, count(*) FROM business_signals WHERE published_at >= :s GROUP BY d ORDER BY d"),
                       {"s": now - timedelta(days=30)}).fetchall()
    return {
        "kpis": {"empresas": db.query(Company).count(), "decisores": db.query(Person).count(),
                 "contactos": db.query(ContactChannel).count(),
                 "oportunidades_activas": sum(v for k, v in opp_by_status.items() if k in active),
                 "oportunidades_sin_fecha": opp_by_status.get("fecha_desconocida", 0),
                 "senales_30d": sum(sig_by_type.values()),
                 "fuentes_operativas": src_by_status.get("operativo", 0), "fuentes_total": sum(src_by_status.values())},
        "opp_by_status": opp_by_status, "signals_by_type": sig_by_type, "companies_by_country": comp_by_country,
        "sources_by_status": src_by_status, "signals_daily": [{"date": r[0], "count": r[1]} for r in daily],
        "closing_soon": [opp_brief(o) for o in closing], "top_opportunities": [opp_brief(o) for o in top_opps],
        "top_signals": [signal_brief(s) for s in top_sig], "top_companies": [company_brief(c) for c in top_comp],
        "reminders": [crm_brief(db, r) for r in reminders], "ia_local": llm.status(),
    }


# ----------------------------------------------------------------------------- settings
@api.get("/settings")
def get_settings_api(db: Session = Depends(get_db)):
    from backend.engines.scoring import DEFAULT_ICP, DEFAULT_WEIGHTS
    w = db.get(Setting, "lead_weights")
    icp = db.get(Setting, "icp")
    return {"lead_weights": w.value if w else DEFAULT_WEIGHTS, "icp": icp.value if icp else DEFAULT_ICP, "ia_local": llm.status(True)}


@api.put("/settings/{key}")
def put_setting(key: str, body: dict, db: Session = Depends(get_db), user=Depends(require_admin)):
    if key not in ("lead_weights", "icp"):
        raise HTTPException(400, "Clave no editable")
    if key == "lead_weights":
        if set(body) != {"oportunidad", "afinidad", "decision", "canal", "tamano", "actualidad"} or sum(body.values()) != 100:
            raise HTTPException(400, "Los seis pesos deben sumar 100")
    db.merge(Setting(key=key, value=body))
    audit(db, "configuracion", "setting", None, None, {key: body}, user=user["username"])
    return {"ok": True}


@api.post("/scoring/recompute")
def scoring_recompute():
    from backend.engines.scoring import recompute_all, refit_opportunities
    return {"oportunidades": refit_opportunities(), "empresas": recompute_all()}


@api.post("/backup")
def backup_now(user=Depends(require_admin)):
    from backend.services.backup import run_backup
    return run_backup()
