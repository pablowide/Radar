"""Exportación CSV y XLSX (openpyxl). Incluye fuente y fecha de verificación de cada fila."""
from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy.orm import Session

from backend.db import get_db
from backend.models import BusinessSignal, Company, ContactChannel, CrmRecord, Opportunity, Person, utcnow
from backend.security.auth import current_user
from backend.services.ingest import audit

router = APIRouter(prefix="/api/export", dependencies=[Depends(current_user)])
NF = "No encontrado"


def _rows(db: Session, entity: str, country: list[str] | None):
    if entity == "companies":
        q = db.query(Company)
        if country:
            q = q.filter(Company.country.in_(country))
        head = ["ID", "Nombre", "Razón social", "País", "Rubro", "Tipo", "Tamaño", "Dominio", "Sitio web", "Identificador",
                "Tipo ID", "Wikidata", "Estado actividad", "Potencial comercial", "Revisión", "Fuentes", "Última comprobación"]
        for c in q.order_by(Company.commercial_potential.desc()).limit(100000):
            yield head, [c.id, c.name, c.legal_name or NF, c.country or NF, c.industry or NF, c.entity_type, c.size or NF,
                         c.domain or NF, c.website or NF, c.public_id or NF, c.public_id_type or "", c.wikidata_id or "",
                         c.activity_status, c.commercial_potential, c.review_status, ", ".join((c.extra or {}).get("source_keys", [])),
                         c.last_checked_at]
    elif entity == "people":
        q = db.query(Person).filter(Person.do_not_contact.is_(False))
        if country:
            q = q.filter(Person.country.in_(country))
        head = ["ID", "Nombre", "Apellido", "Cargo textual", "Cargo normalizado", "Área", "Nivel de decisión", "Empresa", "País",
                "Correo corporativo", "Estado de verificación", "Perfil profesional", "Confianza", "Estado del cargo", "Última comprobación"]
        for p in q.order_by(Person.decision_score.desc()).limit(100000):
            em = db.query(ContactChannel).filter_by(person_id=p.id, kind="email").first()
            yield head, [p.id, p.first_name, p.last_name, p.title_raw or NF, p.title_normalized or NF, p.area or NF,
                         p.decision_level or NF, p.company.name if p.company else NF, p.country or NF, em.value if em else NF,
                         em.verification_status if em else NF, p.profile_url or NF, p.confidence, p.role_status, p.last_checked_at]
    elif entity == "contacts":
        q = db.query(ContactChannel, Company).outerjoin(Company, Company.id == ContactChannel.company_id)
        if country:
            q = q.filter(Company.country.in_(country))
        head = ["Empresa", "País", "Tipo", "Alcance", "Área", "Valor", "Estado de verificación", "Fuente", "Fecha publicación", "Última comprobación"]
        for ch, co in q.limit(100000):
            yield head, [co.name if co else NF, co.country if co else NF, ch.kind, ch.scope, ch.area or "", ch.value,
                         ch.verification_status, ch.source_url or NF, ch.published_at, ch.last_checked_at]
    elif entity == "opportunities":
        q = db.query(Opportunity)
        if country:
            q = q.filter(Opportunity.country.in_(country))
        head = ["Organismo / empresa", "País", "Tipo", "Título", "Servicios", "Publicación", "Fecha límite", "Presupuesto", "Moneda",
                "Estado", "Compatibilidad", "URL original", "Canal de presentación", "Resumen", "Fuente"]
        for o in q.order_by(Opportunity.published_at.desc()).limit(100000):
            yield head, [o.buyer or NF, o.country or NF, o.kind, o.title, ", ".join(o.services or []), o.published_at, o.deadline_at,
                         o.budget, o.currency, o.status, o.fit_score, o.url or NF, o.submission_channel or NF, o.summary, o.source_key]
    elif entity == "signals":
        q = db.query(BusinessSignal)
        if country:
            q = q.filter(BusinessSignal.country.in_(country))
        head = ["Empresa", "País", "Tipo de señal", "Título", "Fecha", "Fuente", "URL", "Servicios potenciales", "Justificación (inferencia)",
                "Próxima acción sugerida", "Confianza"]
        for s in q.order_by(BusinessSignal.published_at.desc()).limit(100000):
            yield head, [s.company_name or NF, s.country or NF, s.signal_type, s.title, s.published_at, s.source_key, s.url,
                         ", ".join(s.potential_services or []), s.rationale, s.next_action, s.confidence]
    elif entity == "crm":
        head = ["Empresa", "Persona", "Estado", "Responsable", "Último contacto", "Próxima acción", "Fecha próxima acción", "Notas"]
        for r in db.query(CrmRecord).limit(100000):
            c = db.get(Company, r.company_id) if r.company_id else None
            p = db.get(Person, r.person_id) if r.person_id else None
            yield head, [c.name if c else "", p.full_name if p else "", r.status, r.owner or "", r.last_contact_at, r.next_action or "",
                         r.next_action_at, r.notes or ""]
    else:
        raise HTTPException(400, "Entidad inválida")


ENTITIES = "^(companies|people|contacts|opportunities|signals|crm)$"


@router.get("/csv")
def export_csv(entity: str = Query(..., pattern=ENTITIES), country: list[str] = Query(None), db: Session = Depends(get_db),
               user=Depends(current_user)):
    buf = io.StringIO()
    w = csv.writer(buf)
    first = True
    for head, row in _rows(db, entity, country):
        if first:
            w.writerow(head)
            first = False
        w.writerow(["" if v is None else v for v in row])
    audit(db, "exportacion_csv", entity, None, None, None, user=user["username"])
    data = ("﻿" + buf.getvalue()).encode("utf-8")
    return StreamingResponse(io.BytesIO(data), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="wide-radar-{entity}-{utcnow():%Y%m%d}.csv"'})


@router.get("/xlsx")
def export_xlsx(entity: str = Query(..., pattern=ENTITIES), country: list[str] = Query(None), db: Session = Depends(get_db),
                user=Depends(current_user)):
    wb = Workbook(write_only=False)
    ws = wb.active
    ws.title = entity[:30]
    first = True
    for head, row in _rows(db, entity, country):
        if first:
            ws.append(head)
            for c in ws[1]:
                c.font = Font(bold=True, color="FFFFFF")
                c.fill = PatternFill("solid", fgColor="111827")
            first = False
        ws.append([v if not isinstance(v, (list, dict)) else str(v) for v in row])
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    audit(db, "exportacion_xlsx", entity, None, None, None, user=user["username"])
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="wide-radar-{entity}-{utcnow():%Y%m%d}.xlsx"'})
