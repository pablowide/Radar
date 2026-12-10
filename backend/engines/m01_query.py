"""M01 — Query Intelligence: interpreta la búsqueda y arma un plan de investigación.

Con Ollama: amplía conceptos y sinónimos (salida validada por JSON Schema).
Sin Ollama: diccionarios (config/industries) + plantillas. El resultado combina
ambos: la IA solo agrega términos, nunca reemplaza el diccionario.
"""
from __future__ import annotations

import re

from pydantic import BaseModel, Field

from backend.services import llm
from backend.services.classify import detect_services
from backend.services.catalog import country_by_code, industries_cfg, resolve_countries, roles_cfg
from backend.services.text import contains_term, norm_text

QUERY_TYPES = ["descubrimiento", "validacion", "dominios", "decisores", "contactos", "licitaciones", "senales"]


class SearchParams(BaseModel):
    text: str | None = None  # texto libre: "Granos Argentina", "Unilever México"
    industry: str | None = None
    subindustry: str | None = None
    company: str | None = None
    brand: str | None = None
    group: str | None = None
    countries: list[str] = Field(default_factory=list)
    roles: list[str] = Field(default_factory=list)
    areas: list[str] = Field(default_factory=list)
    services: list[str] = Field(default_factory=list)
    company_size: str | None = None
    contact_required: bool = False
    depth: str = "rapido"  # rapido | profundo | continuo


class LlmPlan(BaseModel):
    intencion: str
    terminos_principales: list[str]
    sinonimos: list[str]
    industrias_relacionadas: list[str]
    exclusiones: list[str]
    tipos_de_fuente: list[str]


def detect_industry(text: str) -> str | None:
    best, best_n = None, 0
    for key, ind in industries_cfg().items():
        n = sum(1 for t in ind.get("triggers", []) + [ind["name"]] if contains_term(text, t))
        if n > best_n:
            best, best_n = key, n
    return best


def detect_countries_in_text(text: str) -> list[str]:
    from backend.services.classify import detect_countries
    return [c for c in detect_countries(text) if c != "BR"]


OPP_INTENT_RE = re.compile(r"\b(licitacion|licitaciones|concurso|concursos|pitch|pitches|rfp|rfi|convocatoria|convocatorias|"
                           r"tender|tenders|compras publicas|contratacion publica|agency review)\b")


def strip_known(text: str, words: list[str]) -> str:
    t = " " + norm_text(text) + " "
    for w in sorted(words, key=len, reverse=True):
        t = t.replace(" " + norm_text(w) + " ", " ")
    return " ".join(t.split())


def build_plan(p: SearchParams) -> dict:
    text = " ".join(x for x in [p.text, p.industry, p.subindustry, p.company, p.brand, p.group] if x)
    countries = resolve_countries(p.countries) if p.countries else detect_countries_in_text(text)
    if not countries:
        countries = resolve_countries(["LATAM"])
    industry = p.industry if p.industry in industries_cfg() else detect_industry(text)
    ind = industries_cfg().get(industry or "", {})
    # Empresa / marca / grupo: lo explícito o lo que queda del texto al quitar país e industria
    entity = p.company or p.brand or p.group
    opp_search = bool(p.text and OPP_INTENT_RE.search(norm_text(p.text))) and not entity
    if not entity and p.text and not industry and not opp_search:
        country_words = []
        for c in countries:
            cc = country_by_code(c) or {}
            country_words += [cc.get("name", "")] + cc.get("aliases", [])
        rest = strip_known(p.text, country_words + ["en", "de", "la", "el"])
        entity = rest.strip() or None
    mode = "oportunidades" if opp_search else "empresa" if entity else ("industria" if industry else "libre")
    services = p.services or (detect_services(p.text or "")[0] if opp_search else [])

    es_terms = list(ind.get("es", []))
    en_terms = list(ind.get("en", []))
    exclusions = list(ind.get("exclude", []))
    langs = sorted({l for c in countries for l in (country_by_code(c) or {}).get("languages", ["es"])} | {"en"})

    ai = None
    if llm.status()["ok"]:
        ai = llm.structured(
            LlmPlan,
            "Sos un analista de inteligencia comercial B2B para una agencia de publicidad en Latinoamérica (sin Brasil). "
            "Devolvé SOLO términos de búsqueda útiles, en español e inglés. No inventes nombres de empresas.",
            f"Búsqueda: {text!r}. Países: {countries}. Industria detectada: {ind.get('name')}. "
            f"Términos actuales: {es_terms[:8] + en_terms[:4]}.",
            timeout=60,
        )
        if ai:
            for t in ai.sinonimos + ai.terminos_principales:
                if t and norm_text(t) not in {norm_text(x) for x in es_terms + en_terms}:
                    (en_terms if t.isascii() and " " in t and not any(ch in t for ch in "áéíóúñ") else es_terms).append(t)
            exclusions += [e for e in ai.exclusiones if e not in exclusions]

    role_terms = []
    wanted_areas = p.areas or ["marketing", "compras", "comunicacion", "digital", "direccion"]
    for area in wanted_areas:
        for r in roles_cfg().get(area, {}).get("roles", []):
            role_terms.append(r["canonical"])
    if p.roles:
        role_terms = p.roles + [r for r in role_terms if r not in p.roles]

    queries = []
    for cc in countries[:6]:
        cname = (country_by_code(cc) or {}).get("name", cc)
        if mode == "empresa":
            e = entity
            queries += [
                {"type": "validacion", "q": f'"{e} {cname}"'},
                {"type": "descubrimiento", "q": f'"{e} {cname}" marcas subsidiarias'},
                {"type": "dominios", "q": f'"{e}" {cname} sitio oficial'},
                {"type": "decisores", "q": f'"{e}" "director de marketing" {cname}'},
                {"type": "decisores", "q": f'"{e}" "marketing director" {cname}'},
                {"type": "decisores", "q": f'"{e}" "gerente de compras" OR "procurement" {cname}'},
                {"type": "decisores", "q": f'"{e} {cname}" equipo directivo'},
                {"type": "contactos", "q": f'"{e} {cname}" proveedores registro'},
                {"type": "licitaciones", "q": f'"{e}" "concurso de agencias" OR "agency review" {cname}'},
                {"type": "senales", "q": f'"{e}" {cname} nombramiento OR lanzamiento OR rebranding'},
            ]
        elif mode == "oportunidades":
            queries += [
                {"type": "licitaciones", "q": f'licitación publicidad OR comunicación OR "campaña institucional" {cname}'},
                {"type": "licitaciones", "q": f'"concurso de agencias" OR "licitación de cuenta" OR "agency review" {cname}'},
            ]
        elif industry:
            for t in es_terms[:6]:
                queries.append({"type": "descubrimiento", "q": f'"{t}" {cname}'})
            queries += [
                {"type": "descubrimiento", "q": f'"directorio" "{es_terms[0] if es_terms else ind.get("name")}" {cname}'},
                {"type": "descubrimiento", "q": f'cámara {ind.get("name", "").split()[0].lower()} {cname} socios'},
                {"type": "descubrimiento", "q": f'"{en_terms[0]}" {cname}' if en_terms else f'{ind.get("name")} {cname}'},
                {"type": "descubrimiento", "q": f'"{es_terms[0] if es_terms else ind.get("name")}" {cname} ranking'},
                {"type": "senales", "q": f'{ind.get("name")} {cname} lanzamiento OR expansión OR inversión'},
            ]
    # Deduplicar consultas
    seen, uq = set(), []
    for q in queries:
        k = norm_text(q["q"])
        if k not in seen:
            seen.add(k)
            uq.append(q)

    return {
        "mode": mode,
        "intent": ai.intencion if ai else ("licitaciones, concursos y pitches" if mode == "oportunidades" else "investigar empresa/grupo" if mode == "empresa" else "descubrir empresas del rubro" if industry else "búsqueda libre"),
        "services": services,
        "entity": entity,
        "industry": industry,
        "industry_name": ind.get("name"),
        "subsectors": ind.get("subsectors", []),
        "terms_es": es_terms,
        "terms_en": en_terms,
        "exclusions": exclusions,
        "countries": countries,
        "languages": langs,
        "role_terms": role_terms[:25],
        "areas": wanted_areas,
        "queries": uq,
        "priority_sources": ind.get("priority_sources", []),
        "wikidata_industries": ind.get("wikidata", []),
        "ai_used": bool(ai),
        "ai_status": llm.status()["detail"],
        "depth": p.depth,
    }
