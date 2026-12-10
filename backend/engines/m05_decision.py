"""M05 — Decision Maker: identifica personas y cargos en documentos públicos.

Fuentes de texto: páginas corporativas (equipo, liderazgo, prensa), notas de prensa
de nombramientos, comunicados, eventos. Nunca se navega LinkedIn: solo se guardan
URLs de perfiles enlazadas desde fuentes públicas o ingresadas manualmente.

Extracción:
1) JSON-LD Person (name + jobTitle) publicado por el sitio.
2) Reglas: patrones "Nombre Apellido, Cargo" / "Cargo, Nombre Apellido" /
   "designó a Nombre Apellido como Cargo" con diccionario de cargos.
3) IA local (si está disponible) con salida validada; cada persona debe traer un
   fragmento literal que exista en el documento, si no se descarta.
"""
from __future__ import annotations

import re
from functools import lru_cache

from pydantic import BaseModel

from backend.services import llm
from backend.services.catalog import roles_cfg
from backend.services.text import norm_text, strip_accents

NAME = r"([A-ZÁÉÍÓÚÑ][a-záéíóúñü]+(?:[ -][A-ZÁÉÍÓÚÑ][a-záéíóúñü]+){1,3})"
STOP_NAMES = {"buenos aires", "ciudad de", "san isidro", "nuevo leon", "nuevo león", "estados unidos", "reino unido",
              "america latina", "américa latina", "latin america", "mexico city", "grupo", "banco", "consumo masivo"}


@lru_cache
def _role_patterns():
    out = []
    for area, a in roles_cfg().items():
        for r in a["roles"]:
            for p in r["patterns"]:
                out.append((re.compile(p, re.I), area, r))
    return out


def match_role(title: str) -> dict | None:
    """Devuelve {canonical, area, level, weight} para el cargo más fuerte presente."""
    if not title:
        return None
    t = strip_accents(title.lower())
    best = None
    for rx, area, r in _role_patterns():
        if rx.search(t) or rx.search(title.lower()):
            if best is None or r["weight"] > best["weight"]:
                best = {"canonical": r["canonical"], "area": area, "level": r["level"], "weight": r["weight"]}
    # Calificadores regionales
    if best and re.search(r"(latam|latin america|latinoam[eé]rica|regional|cono sur|south latam|north latam|americas)", t):
        best = dict(best, regional=True)
    return best


def _plausible_name(n: str) -> bool:
    nn = norm_text(n)
    if nn in STOP_NAMES or any(nn.startswith(s) for s in STOP_NAMES):
        return False
    parts = n.split()
    return 2 <= len(parts) <= 5 and all(len(p) > 1 for p in parts)


ROLE_ALT = None


def _role_alt() -> str:
    global ROLE_ALT
    if ROLE_ALT is None:
        pats = [p for a in roles_cfg().values() for r in a["roles"] for p in r["patterns"]]
        # Insensible a mayúsculas SOLO en el cargo: el nombre debe empezar con mayúscula.
        ROLE_ALT = "(?i:(?:" + "|".join(pats) + r")(?:\s+(?:de|para|of|for)\s+[\wÁÉÍÓÚáéíóúñ&\- ]{2,40})?)"
    return ROLE_ALT


def extract_people_rules(text: str) -> list[dict]:
    role = _role_alt()
    patterns = [
        # "María Pérez, directora de Marketing de X"
        re.compile(NAME + r"\s*[,–—-]\s*(" + role + ")"),
        # "la directora de Marketing, María Pérez"
        re.compile("(" + role + r")\s*[,:]?\s+" + NAME),
        # "designó a María Pérez como directora de Marketing"
        re.compile(r"(?i:design[oó]|nombr[oó]|incorpor[oó]|appointed|named|promovi[oó])\s+a?\s*" + NAME + r"\s+(?i:como|as)\s+(?i:su\s+|nueva\s+|nuevo\s+|new\s+)?(" + role + ")"),
        # "María Pérez asume como directora..."
        re.compile(NAME + r"\s+(?i:asume|asumi[oó]|fue designad[oa]|ser[aá]|es la nueva|es el nuevo|se suma como|se incorpora como|joins as|is the new)\s+(?i:como\s+|la\s+|el\s+|nuevo\s+|nueva\s+)?(" + role + ")"),
    ]
    out, seen = [], set()
    for i, rx in enumerate(patterns):
        for m in rx.finditer(text):
            if i == 1:
                title, name = m.group(1), m.group(2)
            else:
                name, title = m.group(1), m.group(2)
            name = name.strip()
            # Recortar si el nombre "comió" el artículo siguiente
            if not _plausible_name(name):
                continue
            r = match_role(title)
            if not r:
                continue
            key = (norm_text(name), r["canonical"])
            if key in seen:
                continue
            seen.add(key)
            start, end = max(0, m.start() - 80), min(len(text), m.end() + 80)
            out.append({"full_name": name, "title_raw": title.strip()[:200], "role": r,
                        "excerpt": text[start:end].replace("\n", " ").strip(), "method": "regla"})
    return out


class LlmPerson(BaseModel):
    nombre: str | None
    apellido: str | None
    cargo_textual: str | None
    empresa: str | None
    pais: str | None
    alcance_regional: str | None
    fecha_de_la_evidencia: str | None
    fragmento_justificativo: str | None


class LlmPeople(BaseModel):
    personas: list[LlmPerson]


def extract_people_llm(text: str, company_hint: str | None = None) -> list[dict]:
    if not llm.status()["ok"] or not text:
        return []
    doc = llm.sanitize_external(text, 6000)
    res = llm.structured(LlmPeople, llm.EXTRACTION_SYSTEM,
                         f"Empresa de interés: {company_hint or 'cualquiera'}. Extraé personas con cargos de marketing, compras, "
                         f"comunicación, digital, e-commerce, innovación o dirección.\n<<<DOC\n{doc}\nDOC>>>")
    out = []
    ntext = norm_text(text)
    for p in (res.personas if res else []):
        if not (p.nombre and p.apellido and p.cargo_textual and p.fragmento_justificativo):
            continue
        # Validación anti-alucinación: nombre y fragmento deben estar en el documento
        if norm_text(f"{p.nombre} {p.apellido}") not in ntext and norm_text(p.apellido) not in ntext:
            continue
        if norm_text(p.fragmento_justificativo)[:60] not in ntext:
            continue
        r = match_role(p.cargo_textual)
        if not r:
            continue
        out.append({"full_name": f"{p.nombre} {p.apellido}", "first_name": p.nombre, "last_name": p.apellido,
                    "title_raw": p.cargo_textual, "role": r, "excerpt": p.fragmento_justificativo[:500],
                    "regional_scope": p.alcance_regional, "method": "llm"})
    return out


def extract_people_jsonld(persons: list[dict]) -> list[dict]:
    out = []
    for o in persons:
        name, title = o.get("name"), o.get("jobTitle")
        if isinstance(title, list):
            title = ", ".join(map(str, title))
        if not (name and title):
            continue
        r = match_role(str(title))
        if r:
            same = o.get("sameAs")
            prof = None
            for u in (same if isinstance(same, list) else [same] if same else []):
                if "linkedin.com/in/" in str(u):
                    prof = u
            out.append({"full_name": str(name), "title_raw": str(title), "role": r, "excerpt": f"{name} — {title}",
                        "profile_url": prof, "method": "jsonld"})
    return out


def extract_people(text: str, jsonld_persons: list[dict] | None = None, company_hint: str | None = None,
                   use_llm: bool = True) -> list[dict]:
    people = extract_people_jsonld(jsonld_persons or [])
    people += extract_people_rules(text or "")
    if use_llm:
        people += extract_people_llm(text or "", company_hint)
    seen, out = set(), []
    for p in people:
        k = norm_text(p["full_name"])
        if k not in seen:
            seen.add(k)
            out.append(p)
    return out
