"""Modelo de datos de Wide Radar.

Principio rector: cada hecho relevante se respalda en la tabla `evidence`
(fuente, fecha de publicación, fecha de obtención, método y fragmento).
Las tablas de entidades guardan el valor vigente; el historial vive en
`evidence`, `employment_history` y `audit_logs`.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


# --------------------------------------------------------------------------- catálogos
class Country(Base):
    __tablename__ = "countries"
    code: Mapped[str] = mapped_column(String(2), primary_key=True)  # ISO-3166 alfa-2
    name: Mapped[str] = mapped_column(String(80))
    languages: Mapped[list] = mapped_column(JSON, default=list)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    pilot: Mapped[bool] = mapped_column(Boolean, default=False)


class Industry(Base):
    __tablename__ = "industries"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    parent_key: Mapped[str | None] = mapped_column(String(80))
    terms: Mapped[dict] = mapped_column(JSON, default=dict)  # {es:[...], en:[...], exclude:[...]}


# --------------------------------------------------------------------------- empresas
class Company(TimestampMixin, Base):
    __tablename__ = "companies"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(300), index=True)  # nombre comercial
    legal_name: Mapped[str | None] = mapped_column(String(300))  # razón social
    normalized_name: Mapped[str] = mapped_column(String(300), index=True)
    country: Mapped[str | None] = mapped_column(String(2), index=True)
    industry: Mapped[str | None] = mapped_column(String(120))  # rubro principal
    secondary_industries: Mapped[list] = mapped_column(JSON, default=list)
    activities: Mapped[list] = mapped_column(JSON, default=list)
    description: Mapped[str | None] = mapped_column(Text)
    size: Mapped[str | None] = mapped_column(String(40))  # micro/pequeña/mediana/grande/multinacional
    domain: Mapped[str | None] = mapped_column(String(200), index=True)
    website: Mapped[str | None] = mapped_column(String(400))
    domain_status: Mapped[str] = mapped_column(String(40), default="no_encontrado")
    public_id: Mapped[str | None] = mapped_column(String(80))  # CUIT, RFC, NIT, QID...
    public_id_type: Mapped[str | None] = mapped_column(String(20))
    wikidata_id: Mapped[str | None] = mapped_column(String(20), index=True)
    entity_type: Mapped[str] = mapped_column(String(30), default="empresa")  # grupo/subsidiaria/empresa
    activity_status: Mapped[str] = mapped_column(String(30), default="desconocido")
    confidence: Mapped[int] = mapped_column(Integer, default=0)
    commercial_potential: Mapped[int] = mapped_column(Integer, default=0)
    review_status: Mapped[str] = mapped_column(String(20), default="pendiente")  # pendiente/aprobada/descartada
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime)
    favorite: Mapped[bool] = mapped_column(Boolean, default=False)
    extra: Mapped[dict] = mapped_column(JSON, default=dict)

    aliases: Mapped[list["CompanyAlias"]] = relationship(back_populates="company", cascade="all, delete-orphan")
    brands: Mapped[list["Brand"]] = relationship(back_populates="company", cascade="all, delete-orphan")

    __table_args__ = (Index("ix_company_country_norm", "country", "normalized_name"),)


class CompanyAlias(Base):
    __tablename__ = "company_aliases"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    alias: Mapped[str] = mapped_column(String(300))
    normalized: Mapped[str] = mapped_column(String(300), index=True)
    company: Mapped[Company] = relationship(back_populates="aliases")
    __table_args__ = (UniqueConstraint("company_id", "normalized"),)


class CompanyRelationship(TimestampMixin, Base):
    __tablename__ = "company_relationships"
    id: Mapped[int] = mapped_column(primary_key=True)
    parent_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    child_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    relation: Mapped[str] = mapped_column(String(40))  # subsidiaria/propietario/marca_de/unidad
    status: Mapped[str] = mapped_column(String(30), default="publicado")
    __table_args__ = (UniqueConstraint("parent_id", "child_id", "relation"),)


class Brand(TimestampMixin, Base):
    __tablename__ = "brands"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    country: Mapped[str | None] = mapped_column(String(2))
    wikidata_id: Mapped[str | None] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(30), default="pendiente_verificacion")  # vigente/historica/...
    company: Mapped[Company] = relationship(back_populates="brands")
    __table_args__ = (UniqueConstraint("company_id", "name", "country"),)


# --------------------------------------------------------------------------- personas
class Person(TimestampMixin, Base):
    __tablename__ = "people"
    id: Mapped[int] = mapped_column(primary_key=True)
    first_name: Mapped[str] = mapped_column(String(120))
    last_name: Mapped[str] = mapped_column(String(160))
    full_name: Mapped[str] = mapped_column(String(300), index=True)
    normalized_name: Mapped[str] = mapped_column(String(300), index=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"), index=True)
    title_raw: Mapped[str | None] = mapped_column(String(300))
    title_normalized: Mapped[str | None] = mapped_column(String(120))
    area: Mapped[str | None] = mapped_column(String(60))
    decision_level: Mapped[str | None] = mapped_column(String(30))  # decisor/influenciador/administrativo
    decision_score: Mapped[int] = mapped_column(Integer, default=0)
    country: Mapped[str | None] = mapped_column(String(2))
    regional_scope: Mapped[str | None] = mapped_column(String(120))
    profile_url: Mapped[str | None] = mapped_column(String(400))
    confidence: Mapped[int] = mapped_column(Integer, default=0)
    role_status: Mapped[str] = mapped_column(String(30), default="pendiente_verificacion")  # vigente/historico/revision
    review_status: Mapped[str] = mapped_column(String(20), default="pendiente")
    do_not_contact: Mapped[bool] = mapped_column(Boolean, default=False)
    favorite: Mapped[bool] = mapped_column(Boolean, default=False)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime)

    company: Mapped[Company | None] = relationship()


class EmploymentHistory(TimestampMixin, Base):
    __tablename__ = "employment_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"), index=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(20))  # vigente/historico/contradictorio
    evidence_date: Mapped[datetime | None] = mapped_column(DateTime)
    source_url: Mapped[str | None] = mapped_column(String(800))


class ContactChannel(TimestampMixin, Base):
    __tablename__ = "contact_channels"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    person_id: Mapped[int | None] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30))  # email/perfil/whatsapp_empresa/telefono_corporativo/formulario/portal_proveedores
    scope: Mapped[str] = mapped_column(String(30), default="institucional")  # personal_profesional/institucional/area
    area: Mapped[str | None] = mapped_column(String(60))
    value: Mapped[str] = mapped_column(String(500))
    verification_status: Mapped[str] = mapped_column(String(40), default="pendiente_verificacion")
    verification_detail: Mapped[dict] = mapped_column(JSON, default=dict)
    source_url: Mapped[str | None] = mapped_column(String(800))
    published_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime)
    __table_args__ = (UniqueConstraint("company_id", "person_id", "kind", "value"),)


# --------------------------------------------------------------------------- evidencia
class Evidence(Base):
    __tablename__ = "evidence"
    id: Mapped[int] = mapped_column(primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(30), index=True)  # company/person/contact/opportunity/signal/brand
    entity_id: Mapped[int] = mapped_column(Integer, index=True)
    field: Mapped[str] = mapped_column(String(60))
    value: Mapped[str | None] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(String(800))
    source_type: Mapped[str | None] = mapped_column(String(40))
    source_key: Mapped[str | None] = mapped_column(String(80))
    published_at: Mapped[datetime | None] = mapped_column(DateTime)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    extraction_method: Mapped[str] = mapped_column(String(40))  # api/rss/html/jsonld/llm/regla/manual
    evidence_excerpt: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[int] = mapped_column(Integer, default=50)
    status: Mapped[str] = mapped_column(String(30), default="publicado")  # publicado/contrastado/verificado/pendiente/historico/contradictorio
    __table_args__ = (Index("ix_evidence_entity_field", "entity_type", "entity_id", "field"),)


# --------------------------------------------------------------------------- fuentes
class Source(TimestampMixin, Base):
    __tablename__ = "sources"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    url: Mapped[str] = mapped_column(String(500))
    category: Mapped[str] = mapped_column(String(40))  # registro/directorio/camara/medio/compras/buscador/...
    countries: Mapped[list] = mapped_column(JSON, default=list)
    industries: Mapped[list] = mapped_column(JSON, default=list)
    access_type: Mapped[str] = mapped_column(String(30))  # api/rss/descarga/html/manual
    license: Mapped[str | None] = mapped_column(String(200))
    automation_permission: Mapped[str] = mapped_column(String(30), default="no_verificado")  # permitido/condicionado/no_verificado/prohibido
    requires_api_key: Mapped[bool] = mapped_column(Boolean, default=False)
    requires_registration: Mapped[bool] = mapped_column(Boolean, default=False)
    free_limit: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(40), default="pendiente_autorizacion")
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    adapter: Mapped[str | None] = mapped_column(String(80))
    notes: Mapped[str | None] = mapped_column(Text)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_result_count: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text)
    error_count: Mapped[int] = mapped_column(Integer, default=0)
    paused_until: Mapped[datetime | None] = mapped_column(DateTime)
    discovered: Mapped[bool] = mapped_column(Boolean, default=False)


class SourceAdapter(Base):
    __tablename__ = "source_adapters"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(80), unique=True)
    module: Mapped[str] = mapped_column(String(200))
    engine: Mapped[str] = mapped_column(String(10))
    version: Mapped[str] = mapped_column(String(20), default="1")
    health: Mapped[str] = mapped_column(String(40), default="desconocido")
    health_detail: Mapped[str | None] = mapped_column(Text)
    last_healthcheck_at: Mapped[datetime | None] = mapped_column(DateTime)


# --------------------------------------------------------------------------- oportunidades
class Opportunity(TimestampMixin, Base):
    __tablename__ = "opportunities"
    id: Mapped[int] = mapped_column(primary_key=True)
    external_id: Mapped[str] = mapped_column(String(200))
    source_key: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(30))  # licitacion_publica/concurso_privado/rfp/registro_proveedor/senal
    title: Mapped[str] = mapped_column(String(800))
    description: Mapped[str | None] = mapped_column(Text)
    buyer: Mapped[str | None] = mapped_column(String(400))
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"))
    country: Mapped[str | None] = mapped_column(String(2), index=True)
    services: Mapped[list] = mapped_column(JSON, default=list)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, index=True)
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime)
    budget: Mapped[float | None] = mapped_column(Float)
    currency: Mapped[str | None] = mapped_column(String(5))
    requirements: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(40), index=True)  # ver engines.m08 STATUSES
    status_detail: Mapped[str | None] = mapped_column(String(200))
    url: Mapped[str | None] = mapped_column(String(800))
    submission_channel: Mapped[str | None] = mapped_column(String(500))
    summary: Mapped[str | None] = mapped_column(Text)
    fit_score: Mapped[int] = mapped_column(Integer, default=0)
    fit_explanation: Mapped[list] = mapped_column(JSON, default=list)
    content_hash: Mapped[str | None] = mapped_column(String(64))
    favorite: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (UniqueConstraint("source_key", "external_id"),)


class OpportunityDocument(Base):
    __tablename__ = "opportunity_documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id", ondelete="CASCADE"), index=True)
    title: Mapped[str | None] = mapped_column(String(400))
    url: Mapped[str] = mapped_column(String(800))
    doc_type: Mapped[str | None] = mapped_column(String(40))


class BusinessSignal(TimestampMixin, Base):
    __tablename__ = "business_signals"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"), index=True)
    company_name: Mapped[str | None] = mapped_column(String(300))
    country: Mapped[str | None] = mapped_column(String(2))
    signal_type: Mapped[str] = mapped_column(String(40), index=True)
    title: Mapped[str] = mapped_column(String(800))
    summary: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str] = mapped_column(String(800), unique=True)
    source_key: Mapped[str] = mapped_column(String(80))
    source_domain: Mapped[str | None] = mapped_column(String(200))
    published_at: Mapped[datetime | None] = mapped_column(DateTime, index=True)
    language: Mapped[str | None] = mapped_column(String(10))
    potential_services: Mapped[list] = mapped_column(JSON, default=list)
    rationale: Mapped[str | None] = mapped_column(Text)
    next_action: Mapped[str | None] = mapped_column(Text)
    related_person_id: Mapped[int | None] = mapped_column(ForeignKey("people.id", ondelete="SET NULL"))
    confidence: Mapped[int] = mapped_column(Integer, default=0)
    is_inference: Mapped[bool] = mapped_column(Boolean, default=True)
    favorite: Mapped[bool] = mapped_column(Boolean, default=False)


# --------------------------------------------------------------------------- búsquedas y trabajos
class SearchQuery(TimestampMixin, Base):
    __tablename__ = "search_queries"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str | None] = mapped_column(String(200))
    params: Mapped[dict] = mapped_column(JSON)
    plan: Mapped[dict | None] = mapped_column(JSON)
    mode: Mapped[str] = mapped_column(String(20), default="rapido")  # rapido/profundo/continuo
    saved: Mapped[bool] = mapped_column(Boolean, default=False)
    schedule_hours: Mapped[int | None] = mapped_column(Integer)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class SearchJob(TimestampMixin, Base):
    """Cola persistente: sobrevive reinicios. `dedupe_key` evita duplicar trabajos."""
    __tablename__ = "search_jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(40), index=True)  # search/refresh/backup/healthcheck
    query_id: Mapped[int | None] = mapped_column(ForeignKey("search_queries.id", ondelete="SET NULL"))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="pendiente", index=True)  # pendiente/en_curso/pausado/cancelado/completado/error
    dedupe_key: Mapped[str | None] = mapped_column(String(200), index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    progress: Mapped[dict] = mapped_column(JSON, default=dict)
    checkpoint: Mapped[dict] = mapped_column(JSON, default=dict)  # pasos completados, para reanudar
    error: Mapped[str | None] = mapped_column(Text)
    run_after: Mapped[datetime | None] = mapped_column(DateTime)
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime)


class JobRun(Base):
    __tablename__ = "job_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("search_jobs.id", ondelete="CASCADE"), index=True)
    source_key: Mapped[str | None] = mapped_column(String(80), index=True)
    step: Mapped[str | None] = mapped_column(String(120))
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(20))  # ok/error/omitido/cuota
    items: Mapped[int] = mapped_column(Integer, default=0)
    new_items: Mapped[int] = mapped_column(Integer, default=0)
    detail: Mapped[str | None] = mapped_column(Text)


class RefreshSchedule(TimestampMixin, Base):
    __tablename__ = "refresh_schedules"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(60), unique=True)
    label: Mapped[str] = mapped_column(String(120))
    interval_hours: Mapped[int] = mapped_column(Integer)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_status: Mapped[str | None] = mapped_column(String(30))
    watermark: Mapped[dict] = mapped_column(JSON, default=dict)


class QuotaUsage(Base):
    __tablename__ = "quota_usage"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_key: Mapped[str] = mapped_column(String(80))
    period: Mapped[str] = mapped_column(String(20))  # 2026-12 / 2026-12-10
    used: Mapped[int] = mapped_column(Integer, default=0)
    limit: Mapped[int | None] = mapped_column(Integer)
    exhausted: Mapped[bool] = mapped_column(Boolean, default=False)
    reset_at: Mapped[datetime | None] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)
    __table_args__ = (UniqueConstraint("source_key", "period"),)


class HttpCache(Base):
    """Caché HTTP: ETag / Last-Modified / hash de contenido por URL."""
    __tablename__ = "http_cache"
    url: Mapped[str] = mapped_column(String(1000), primary_key=True)
    etag: Mapped[str | None] = mapped_column(String(300))
    last_modified: Mapped[str | None] = mapped_column(String(100))
    content_hash: Mapped[str | None] = mapped_column(String(64))
    status_code: Mapped[int | None] = mapped_column(Integer)
    body: Mapped[bytes | None] = mapped_column()
    content_type: Mapped[str | None] = mapped_column(String(200))
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class LeadScore(Base):
    __tablename__ = "lead_scores"
    id: Mapped[int] = mapped_column(primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(20))  # company/person
    entity_id: Mapped[int] = mapped_column(Integer)
    score: Mapped[int] = mapped_column(Integer)
    breakdown: Mapped[list] = mapped_column(JSON, default=list)
    weights_version: Mapped[str] = mapped_column(String(40), default="v1")
    computed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    __table_args__ = (UniqueConstraint("entity_type", "entity_id"),)


# --------------------------------------------------------------------------- CRM
CRM_STATUSES = [
    "nuevo", "prioritario", "pendiente_contactar", "contactado", "respondio", "reunion",
    "propuesta_enviada", "negociacion", "cliente", "descartado", "no_contactar",
]


class CrmRecord(TimestampMixin, Base):
    __tablename__ = "crm_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    person_id: Mapped[int | None] = mapped_column(ForeignKey("people.id", ondelete="CASCADE"))
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(30), default="nuevo")
    owner: Mapped[str | None] = mapped_column(String(120))
    last_contact_at: Mapped[datetime | None] = mapped_column(DateTime)
    next_action: Mapped[str | None] = mapped_column(String(500))
    next_action_at: Mapped[datetime | None] = mapped_column(DateTime)
    notes: Mapped[str | None] = mapped_column(Text)
    activities: Mapped[list["CrmActivity"]] = relationship(cascade="all, delete-orphan", order_by="CrmActivity.created_at.desc()")


class CrmActivity(Base):
    __tablename__ = "crm_activities"
    id: Mapped[int] = mapped_column(primary_key=True)
    crm_id: Mapped[int] = mapped_column(ForeignKey("crm_records.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30))  # nota/cambio_estado/llamada/email_manual/reunion/recordatorio
    content: Mapped[str] = mapped_column(Text)
    due_at: Mapped[datetime | None] = mapped_column(DateTime)
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    author: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ExclusionRequest(Base):
    """Lista de exclusión: impide volver a guardar o mostrar un contacto."""
    __tablename__ = "exclusion_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))  # email/dominio/persona/empresa
    value: Mapped[str] = mapped_column(String(400), index=True)
    reason: Mapped[str | None] = mapped_column(String(300))
    requested_by: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    __table_args__ = (UniqueConstraint("kind", "value"),)


# --------------------------------------------------------------------------- seguridad
class User(TimestampMixin, Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True)  # en registros con email, igual al email
    password_hash: Mapped[str] = mapped_column(String(300))
    role: Mapped[str] = mapped_column(String(20), default="admin")  # admin | usuario
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime)
    email: Mapped[str | None] = mapped_column(String(200), unique=True)
    full_name: Mapped[str | None] = mapped_column(String(200))
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime)  # invalida enlaces y sesiones anteriores


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    user: Mapped[str | None] = mapped_column(String(80))
    action: Mapped[str] = mapped_column(String(60))
    entity_type: Mapped[str | None] = mapped_column(String(30))
    entity_id: Mapped[int | None] = mapped_column(Integer)
    before: Mapped[dict | None] = mapped_column(JSON)
    after: Mapped[dict | None] = mapped_column(JSON)
    detail: Mapped[str | None] = mapped_column(Text)


class Setting(Base):
    """Configuración editable desde la UI (pesos de scoring, perfil de cliente ideal...)."""
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)
