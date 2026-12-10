"""M07 — Contact Validator y Confidence Score.

Email: sintaxis (email-validator, sin consultar DNS), dominio, registros DNS/MX
(dnspython), coincidencia con dominio corporativo y origen. NO se hacen sondeos SMTP:
un MX válido NO confirma un buzón individual.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from functools import lru_cache

import dns.exception
import dns.resolver
from email_validator import EmailNotValidError, validate_email

from backend.models import utcnow

EMAIL_STATUSES = {
    "publicado_por_empresa": "Publicado por la empresa",
    "publicado_fuente_profesional": "Publicado en fuente profesional",
    "contrastado": "Contrastado en múltiples fuentes",
    "verificado_proveedor": "Verificado por proveedor autorizado",
    "dominio_valido_buzon_no_confirmado": "Dominio válido, buzón no confirmado",
    "pendiente_verificacion": "Pendiente de verificación",
    "invalido": "Inválido",
    "desactualizado": "Desactualizado",
    "eliminado_a_solicitud": "Eliminado a solicitud",
}


@lru_cache(maxsize=2048)
def mx_records(domain: str) -> tuple[str, list[str]]:
    try:
        ans = dns.resolver.resolve(domain, "MX", lifetime=8)
        return "ok", sorted(str(r.exchange).rstrip(".") for r in ans)
    except dns.resolver.NXDOMAIN:
        return "nxdomain", []
    except dns.resolver.NoAnswer:
        try:
            dns.resolver.resolve(domain, "A", lifetime=8)
            return "sin_mx_con_a", []
        except dns.exception.DNSException:
            return "sin_mx", []
    except dns.exception.DNSException as e:
        return f"error_dns:{e.__class__.__name__}", []


def validate_email_address(email: str, *, corporate_domain: str | None, published_by_company: bool,
                           published_at: datetime | None = None, sources: int = 1) -> dict:
    detail: dict = {"checked_at": utcnow().isoformat()}
    try:
        v = validate_email(email, check_deliverability=False)
        detail["syntax"] = "ok"
        domain = v.domain.lower()
    except EmailNotValidError as e:
        return {"status": "invalido", "detail": {"syntax": str(e)}}
    detail["domain"] = domain
    dns_state, mx = mx_records(domain)
    detail["dns"] = dns_state
    detail["mx"] = mx[:5]
    if corporate_domain:
        cd = corporate_domain.lower()
        detail["corporate_domain_match"] = domain == cd or domain.endswith("." + cd) or cd.endswith("." + domain)
    if dns_state == "nxdomain":
        return {"status": "invalido", "detail": detail}
    if published_at and published_at < utcnow() - timedelta(days=3 * 365):
        status = "desactualizado"
    elif sources >= 2:
        status = "contrastado"
    elif published_by_company:
        status = "publicado_por_empresa"
    elif dns_state == "ok":
        status = "dominio_valido_buzon_no_confirmado"
    else:
        status = "pendiente_verificacion"
    detail["note"] = "Un registro MX válido no confirma la existencia del buzón individual."
    return {"status": status, "detail": detail}


def confidence_score(*, identity_sources: int, title_evidence: list[dict], company_confirmed: bool,
                     country_confirmed: bool, channel: str | None, newest_evidence: datetime | None) -> tuple[int, list[str]]:
    """Confidence Score (0-100) de un decisor. Mide CALIDAD DE DATOS, no probabilidad de contratar.
    - Identidad respaldada: 20 (10 con una fuente, 20 con dos o más)
    - Cargo respaldado: 25 (15 una fuente; 25 si hay fuente corporativa o dos fuentes)
    - Empresa y país confirmados: 15 (10 + 5)
    - Canal profesional identificado: 20 (email nominativo publicado 20; perfil 12; institucional del área 8)
    - Actualidad de la evidencia: 20 (<6 meses 20; <12 meses 14; <24 meses 7; más antigua 0)
    """
    pts, why = 0, []
    if identity_sources >= 2:
        pts += 20; why.append("+20 identidad en 2+ fuentes")
    elif identity_sources == 1:
        pts += 10; why.append("+10 identidad en 1 fuente")
    corp = any(e.get("source_type") == "corporativa" for e in title_evidence)
    if len(title_evidence) >= 2 or corp:
        pts += 25; why.append("+25 cargo respaldado por fuente corporativa o 2+ fuentes")
    elif title_evidence:
        pts += 15; why.append("+15 cargo en 1 fuente")
    if company_confirmed:
        pts += 10; why.append("+10 empresa confirmada")
    if country_confirmed:
        pts += 5; why.append("+5 país confirmado")
    ch = {"email_nominativo": (20, "email nominativo publicado"), "perfil": (12, "perfil profesional público"),
          "email_area": (8, "email institucional del área")}.get(channel or "")
    if ch:
        pts += ch[0]; why.append(f"+{ch[0]} {ch[1]}")
    if newest_evidence:
        age = (utcnow() - newest_evidence).days
        a = 20 if age < 183 else 14 if age < 365 else 7 if age < 730 else 0
        pts += a; why.append(f"+{a} evidencia de hace {age} días")
    else:
        why.append("+0 sin fecha de evidencia")
    return min(100, pts), why
