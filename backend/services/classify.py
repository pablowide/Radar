"""Clasificación determinística (sin IA) de servicios, oportunidades y señales.

Todas las reglas son transparentes y devuelven la explicación de cada punto.
"""
from __future__ import annotations

import re
from datetime import datetime

from backend.models import utcnow
from backend.services.catalog import countries_cfg, services_cfg
from backend.services.text import contains_term, norm_text

# Estados obligatorios de oportunidades (sección 12.5)
OPP_STATUSES = {
    "abierta_confirmada": "Abierta confirmada",
    "convocatoria_proxima": "Convocatoria próxima",
    "concurso_privado_publicado": "Concurso privado publicado",
    "registro_proveedor": "Registro de proveedor",
    "concurso_por_invitacion": "Concurso por invitación",
    "revision_agencia_anunciada": "Revisión de agencia anunciada",
    "adjudicada": "Adjudicada",
    "cerrada": "Cerrada",
    "fecha_desconocida": "Fecha desconocida",
    "senal_no_confirmada": "Señal comercial no confirmada",
}

SIGNAL_TYPES = {
    "cambio_liderazgo": ["nuevo director de marketing", "nueva directora de marketing", "nuevo cmo", "nueva cmo", "asume como", "fue designado", "fue designada", "nombramiento", "nombra a", "designa a", "se suma como", "new cmo", "appointed", "appoints", "names new", "nuevo gerente de marketing", "nueva gerente de marketing", "nuevo head of", "nueva head of", "promovido a", "promovida a", "se incorpora como"],
    "cambio_agencia": ["nueva agencia", "cambio de agencia", "gana la cuenta", "ganó la cuenta", "gano la cuenta", "suma la cuenta", "nueva cuenta", "nuevas cuentas", "agency of record", "wins account", "pitch", "concurso de agencias", "revisión de agencia", "agency review", "elige a", "eligió a", "designa agencia", "selecciona a"],
    "lanzamiento": ["lanza", "lanzamiento", "presenta su nueva", "presentó su nuevo", "launches", "launch", "estrena", "nuevo producto", "nueva línea"],
    "expansion": ["expansión", "expande", "llega a", "desembarca", "abre operaciones", "nueva planta", "nuevo centro", "expands", "expansion", "aterriza en"],
    "rebranding": ["rebranding", "nueva identidad", "renueva su imagen", "nuevo logo", "cambia su nombre", "nueva marca", "rebrand"],
    "inversion": ["invierte", "inversión", "inversion", "invertirá", "millones de dólares", "investment", "invests", "ronda de financiamiento", "levanta capital"],
    "fusion_adquisicion": ["adquiere", "adquisición", "compra de", "fusión", "fusiona", "acquires", "acquisition", "merger", "se fusiona"],
    "transformacion_digital": ["transformación digital", "transformacion digital", "digitalización", "digital transformation"],
    "innovacion_tecnologica": ["inteligencia artificial", "ia generativa", "artificial intelligence", "generative ai", "realidad aumentada", "metaverso", "machine learning"],
    "crecimiento_marketing": ["campaña", "campaña regional", "inversión publicitaria", "inversion publicitaria", "estrategia de marketing", "nueva estrategia", "ad spend", "campaign"],
    "expansion_contenidos": ["contenidos", "influencers", "creadores de contenido", "branded content", "podcast", "streaming"],
    "ecommerce": ["e-commerce", "ecommerce", "comercio electrónico", "tienda online", "marketplace", "venta online"],
}

SIGNAL_TO_SERVICES = {
    "cambio_liderazgo": ["publicidad", "creatividad", "medios"],
    "cambio_agencia": ["publicidad", "creatividad", "medios"],
    "lanzamiento": ["publicidad", "creatividad", "audiovisual", "redes_sociales"],
    "expansion": ["publicidad", "medios", "branding"],
    "rebranding": ["branding", "creatividad", "audiovisual"],
    "inversion": ["publicidad", "medios", "marketing_digital"],
    "fusion_adquisicion": ["branding", "comunicacion"],
    "transformacion_digital": ["martech_ia", "marketing_digital"],
    "innovacion_tecnologica": ["martech_ia"],
    "crecimiento_marketing": ["publicidad", "medios", "creatividad"],
    "expansion_contenidos": ["contenidos", "influencers", "redes_sociales"],
    "ecommerce": ["ecommerce", "marketing_digital"],
}

NEXT_ACTION = {
    "cambio_liderazgo": "Felicitar al nuevo responsable y proponer una reunión de presentación en sus primeros 90 días.",
    "cambio_agencia": "Verificar si el proceso sigue abierto o ya fue adjudicado; si sigue abierto, pedir participación.",
    "lanzamiento": "Proponer ideas de activación y contenidos para el lanzamiento.",
    "expansion": "Ofrecer soporte de lanzamiento de marca en el nuevo mercado.",
    "rebranding": "Ofrecer servicios de branding y comunicación del cambio.",
    "inversion": "Monitorear el plan de marketing asociado a la inversión.",
    "fusion_adquisicion": "Ofrecer integración de marcas y comunicación interna/externa.",
    "transformacion_digital": "Presentar casos de martech e IA aplicada a marketing.",
    "innovacion_tecnologica": "Presentar casos de innovación e IA aplicada a marketing.",
    "crecimiento_marketing": "Presentar credenciales y casos del rubro.",
    "expansion_contenidos": "Proponer estrategia de contenidos e influencers.",
    "ecommerce": "Proponer performance y optimización de e-commerce.",
}


def detect_services(text: str) -> tuple[list[str], list[dict]]:
    """Devuelve servicios detectados y explicación (término, fuerza)."""
    cfg = services_cfg()["services"]
    found: dict[str, dict] = {}
    text = norm_text(text)
    for key, s in cfg.items():
        for t in s.get("strong", []):
            if contains_term(text, t, normalized=True):
                found[key] = {"service": key, "label": s["label"], "term": t, "strength": "fuerte"}
                break
        if key not in found:
            for t in s.get("weak", []):
                if contains_term(text, t, normalized=True):
                    found[key] = {"service": key, "label": s["label"], "term": t, "strength": "debil"}
                    break
    return list(found), list(found.values())


def is_negative(text: str) -> str | None:
    for t in services_cfg().get("negative", []):
        if contains_term(text, t):
            return t
    return None


SUPPLIER_NAME_RE = re.compile(r"\b(s\.?\s?a\.?\s?s|s\.?\s?a\.?|ltda|s\.?\s?r\.?\s?l)\.?\s*$", re.I)


UNIT_RE = re.compile(r"(?:para|de|del)\s+(?:el|la|las|los)?\s*(?:departamento|unidad|direcci[oó]n|secretar[ií]a|gerencia|[aá]rea|"
                     r"oficina|coordinaci[oó]n|subdirecci[oó]n)\s+(?:general\s+)?de\s+[^,;.()\[\]]{0,90}", re.I)


def opportunity_fit(title: str, description: str | None = None) -> tuple[int, list[str], list[str]]:
    """Compatibilidad con Wide (0-100) con explicación. Reglas:
    - servicio fuerte en título: +45; en descripción: +30
    - servicio débil: +15 (máximo una vez)
    - cada servicio adicional: +8 (máx +24)
    - término de contratación (RFP, licitación, convocatoria): +10
    - el "título" parece ser solo el nombre de un proveedor (ej. 'OWL PUBLICIDAD S.A.S'): -40
    - término negativo (insumos ajenos a agencia): -50
    """
    # El nombre de la unidad que compra ("para el Departamento de Comunicación Social y Relaciones Públicas")
    # no es el objeto del proceso: se quita antes de puntuar para no confundirlo con un servicio.
    title = UNIT_RE.sub(" ", title or "")
    text = f"{title} {description or ''}"
    services, detail = detect_services(text)
    score, why = 0, []
    weak_only_desc = bool(detail) and not any(d["strength"] == "fuerte" for d in detail) and not detect_services(title)[0]
    strong_title = [d for d in detail if d["strength"] == "fuerte" and contains_term(title, d["term"])]
    strong_any = [d for d in detail if d["strength"] == "fuerte"]
    if strong_title:
        score += 45
        why.append(f"+45 servicio de agencia en el título ('{strong_title[0]['term']}')")
    elif strong_any:
        score += 30
        why.append(f"+30 servicio de agencia en la descripción ('{strong_any[0]['term']}')")
    elif detail and weak_only_desc:
        score += 5
        why.append(f"+5 término relacionado solo en la descripción ('{detail[0]['term']}')")
    elif detail:
        score += 15
        why.append(f"+15 término relacionado ('{detail[0]['term']}')")
    extra = max(0, len(services) - 1)
    if extra:
        add = min(24, 8 * extra)
        score += add
        why.append(f"+{add} {extra} servicio(s) adicional(es): " + ", ".join(d["label"] for d in detail[1:]))
    if any(contains_term(text, t) for t in services_cfg().get("procurement_terms", [])):
        score += 10
        why.append("+10 lenguaje de contratación (licitación/RFP/convocatoria)")
    if SUPPLIER_NAME_RE.search(title.strip()) and len(title.split()) <= 6:
        score -= 40
        why.append("-40 el título parece el nombre de un proveedor, no el objeto del proceso")
    # Títulos que son solo un nombre propio (contratos con personas físicas) o genéricos
    words = re.findall(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]+", title)
    if not strong_title and 2 <= len(words) <= 5 and not detect_services(title)[0] and not any(
            contains_term(title, t) for t in services_cfg().get("procurement_terms", [])):
        score -= 30
        why.append("-30 el título no describe el servicio (nombre propio o genérico)")
    # Contratos de una persona física (muy comunes en SECOP: "apoyo a la gestión", "servicios profesionales
    # de un técnico"): relevantes como dato de mercado, no como oportunidad para una agencia.
    if re.search(r"apoyo a la gesti[oó]n|servicio de un t[eé]cnico|servicios profesionales (?:de|para) (?:un|una) ", norm_text(title + " " + (description or ""))[:600].replace("ó", "o")):
        score -= 25
        why.append("-25 parece contratación de una persona física, no de una agencia")
    neg = is_negative(text)
    if neg:
        score -= 50
        why.append(f"-50 objeto ajeno a servicios de agencia ('{neg}')")
    return max(0, min(100, score)), services, why


def opportunity_status(*, raw_status: str | None, deadline: datetime | None, published: datetime | None,
                       awarded: bool = False, kind: str = "licitacion_publica") -> str:
    rs = norm_text(raw_status)
    now = utcnow()
    if awarded or any(w in rs for w in ("adjudic", "award", "contrat celebrado", "complete")):
        return "adjudicada"
    if any(w in rs for w in ("cancel", "desiert", "cerrad", "closed", "unsuccessful", "terminad", "suspend")):
        return "cerrada"
    if deadline:
        if deadline < now:
            return "cerrada"
        if any(w in rs for w in ("planning", "planeacion", "planificacion", "proxim", "borrador")):
            return "convocatoria_proxima"
        return "abierta_confirmada"
    if any(w in rs for w in ("planning", "planeacion", "proxim")):
        return "convocatoria_proxima"
    if any(w in rs for w in ("active", "abiert", "publicad", "presentacion de oferta", "vigente", "convocatoria")):
        # Abierta según la fuente pero sin fecha límite publicada
        return "fecha_desconocida"
    return "fecha_desconocida"


def classify_signal(title: str, summary: str | None = None) -> tuple[str | None, list[str]]:
    text = f"{title} {summary or ''}"
    best, hits_best = None, []
    for st, terms in SIGNAL_TYPES.items():
        hits = [t for t in terms if contains_term(text, t)]
        if hits and (best is None or len(hits) > len(hits_best) or (st in ("cambio_agencia", "cambio_liderazgo") and len(hits) >= len(hits_best))):
            best, hits_best = st, hits
    return best, hits_best


def is_pitch_news(title: str, summary: str | None = None) -> bool:
    text = f"{title} {summary or ''}"
    return any(contains_term(text, t) for t in services_cfg().get("pitch_terms", []))


def detect_countries(text: str) -> list[str]:
    """País de la oportunidad/señal según el texto (no el país del medio)."""
    out = []
    nt = norm_text(text)
    for c in countries_cfg()["countries"]:
        names = [c["name"]] + c.get("aliases", [])
        if any(re.search(r"(?<!\w)" + re.escape(norm_text(n)) + r"(?!\w)", nt) for n in names if len(n) > 3):
            out.append(c["code"])
    if re.search(r"(?<!\w)(brasil|brazil|sao paulo|rio de janeiro)(?!\w)", nt):
        out.append("BR")
    return out
