"""Lead Score (potencial comercial, 0-100) — separado del Confidence Score (calidad de datos).

Pesos por defecto (configurables desde la UI en app_settings['lead_weights']):
  oportunidad 30 · afinidad 20 · decisión 20 · canal 15 · tamaño 10 · actualidad 5
Cada componente devuelve su explicación.
"""
from __future__ import annotations

from datetime import timedelta

from backend.db import session_scope
from backend.models import (BusinessSignal, Company, ContactChannel, LeadScore, Opportunity, Person, Setting, utcnow)

DEFAULT_WEIGHTS = {"oportunidad": 30, "afinidad": 20, "decision": 20, "canal": 15, "tamano": 10, "actualidad": 5}
# Perfil de cliente ideal (mejora propuesta): rubros con afinidad alta para Wide
DEFAULT_ICP = {"industries_high": ["Consumo masivo (FMCG)", "Banca, seguros y fintech", "Retail y e-commerce", "Telecomunicaciones y tecnología", "Automotriz"],
               "industries_medium": ["Granos y agroindustria", "Energía, petróleo y minería", "Salud y farmacéutica"]}


def get_setting(db, key, default):
    s = db.get(Setting, key)
    return s.value if s else default


def company_lead_score(db, c: Company) -> tuple[int, list[dict]]:
    w = get_setting(db, "lead_weights", DEFAULT_WEIGHTS)
    icp = get_setting(db, "icp", DEFAULT_ICP)
    parts = []
    now = utcnow()
    # 1. Oportunidad comercial detectada
    opp = db.query(Opportunity).filter(Opportunity.company_id == c.id, Opportunity.status.in_(
        ["abierta_confirmada", "convocatoria_proxima", "concurso_privado_publicado", "revision_agencia_anunciada", "registro_proveedor"])).count()
    sig = db.query(BusinessSignal).filter(BusinessSignal.company_id == c.id, BusinessSignal.published_at >= now - timedelta(days=120)).all()
    strong = [s for s in sig if s.signal_type in ("cambio_agencia", "cambio_liderazgo", "rebranding", "lanzamiento", "expansion")]
    f = 1.0 if opp else 0.7 if strong else 0.35 if sig else 0
    parts.append({"criterio": "Oportunidad comercial", "max": w["oportunidad"], "puntos": round(w["oportunidad"] * f),
                  "evidencia": f"{opp} oportunidades activas; {len(strong)} señales fuertes y {len(sig)} señales en 120 días"})
    # 2. Afinidad con servicios de Wide
    ind = c.industry or ""
    f = 1.0 if ind in icp["industries_high"] else 0.6 if ind in icp["industries_medium"] else 0.3 if ind else 0
    parts.append({"criterio": "Afinidad con Wide", "max": w["afinidad"], "puntos": round(w["afinidad"] * f),
                  "evidencia": f"Rubro: {ind or 'No encontrado'} (perfil de cliente ideal configurable)"})
    # 3. Capacidad de decisión de contactos identificados
    best = db.query(Person).filter(Person.company_id == c.id, Person.do_not_contact.is_(False)).order_by(Person.decision_score.desc()).first()
    f = min(1.0, (best.decision_score or 0) / 100) if best else 0
    parts.append({"criterio": "Capacidad de decisión", "max": w["decision"], "puntos": round(w["decision"] * f),
                  "evidencia": f"{best.full_name} — {best.title_normalized} ({best.decision_level})" if best else "Sin decisores identificados"})
    # 4. Canal de contacto
    chans = db.query(ContactChannel).filter(ContactChannel.company_id == c.id, ContactChannel.verification_status != "invalido").all()
    kinds = {ch.kind for ch in chans}
    nominal = any(ch.kind == "email" and ch.scope == "personal_profesional" for ch in chans)
    area = any(ch.kind == "email" and ch.area in ("marketing", "compras", "comunicacion") for ch in chans)
    f = 1.0 if nominal else 0.75 if area else 0.5 if "email" in kinds else 0.35 if kinds else 0
    parts.append({"criterio": "Canal de contacto", "max": w["canal"], "puntos": round(w["canal"] * f),
                  "evidencia": ", ".join(sorted(kinds)) or "No encontrado"})
    # 5. Tamaño y potencial
    s = (c.size or "").lower()
    f = 1.0 if c.entity_type in ("grupo",) or "multinacional" in s or "251" in s else 0.7 if c.entity_type == "subsidiaria" or "101" in s else \
        0.5 if "ANONIMA" in str((c.extra or {}).get("company_type", "")).upper() or "cooperativa" in s else 0.3 if s else 0.2
    parts.append({"criterio": "Tamaño y potencial", "max": w["tamano"], "puntos": round(w["tamano"] * f),
                  "evidencia": c.size or (c.extra or {}).get("company_type") or c.entity_type})
    # 6. Actualidad de la señal
    newest = max((x.published_at for x in sig if x.published_at), default=None)
    f = 1.0 if newest and newest > now - timedelta(days=30) else 0.5 if newest else 0
    parts.append({"criterio": "Actualidad", "max": w["actualidad"], "puntos": round(w["actualidad"] * f),
                  "evidencia": f"Última señal {newest:%d/%m/%Y}" if newest else "Sin señales recientes"})
    return min(100, sum(p["puntos"] for p in parts)), parts


def recompute_company(company_id: int) -> int:
    with session_scope() as db:
        c = db.get(Company, company_id)
        if not c:
            return 0
        score, parts = company_lead_score(db, c)
        c.commercial_potential = score
        ls = db.query(LeadScore).filter_by(entity_type="company", entity_id=c.id).first() or LeadScore(entity_type="company", entity_id=c.id, score=0)
        ls.score, ls.breakdown, ls.computed_at = score, parts, utcnow()
        db.add(ls)
        return score


def recompute_all(limit: int = 20000) -> int:
    with session_scope() as db:
        ids = [i for (i,) in db.query(Company.id).limit(limit)]
    for i in ids:
        recompute_company(i)
    return len(ids)


def refit_opportunities() -> int:
    """Recalcula la compatibilidad de todas las oportunidades con el diccionario de servicios vigente
    (por ejemplo, después de editar config/industries/services.yaml). Los concursos privados conservan
    su piso de 40 porque provienen de notas de pitch."""
    from backend.models import Opportunity
    from backend.services.classify import opportunity_fit
    n = 0
    with session_scope() as db:
        for o in db.query(Opportunity).all():
            fit, svc, why = opportunity_fit(o.title or "", o.description)
            if o.kind == "concurso_privado":
                fit = max(fit, 40)
            o.fit_score, o.fit_explanation = fit, why
            if svc:
                o.services = svc
            n += 1
    return n
