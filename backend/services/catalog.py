"""Carga de configuración YAML (países, industrias, cargos, servicios, fuentes) y
sincronización del catálogo de fuentes con la base."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

from backend.config import CONFIG_DIR
from backend.db import session_scope
from backend.models import Country, Industry, Source


def _load(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


@lru_cache
def countries_cfg() -> dict:
    return _load(CONFIG_DIR / "countries" / "countries.yaml")


@lru_cache
def industries_cfg() -> dict:
    return _load(CONFIG_DIR / "industries" / "industries.yaml")["industries"]


@lru_cache
def services_cfg() -> dict:
    return _load(CONFIG_DIR / "industries" / "services.yaml")


@lru_cache
def roles_cfg() -> dict:
    return _load(CONFIG_DIR / "roles" / "roles.yaml")["areas"]


@lru_cache
def sources_cfg() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for p in sorted((CONFIG_DIR / "sources").glob("*.yaml")):
        for s in _load(p).get("sources", []):
            out[s["key"]] = s
    return out


def source_config(key: str) -> dict:
    return sources_cfg().get(key, {})


def enabled_country_codes() -> list[str]:
    return [c["code"] for c in countries_cfg()["countries"]]


def country_by_code(code: str) -> dict | None:
    for c in countries_cfg()["countries"]:
        if c["code"] == code:
            return c
    return None


def resolve_countries(values: list[str] | None) -> list[str]:
    """Acepta códigos, nombres o 'LATAM'/'ALL'. Siempre excluye Brasil."""
    allowed = enabled_country_codes()
    if not values:
        return allowed
    out: list[str] = []
    from backend.services.text import norm_text
    for v in values:
        nv = norm_text(v)
        if nv in ("latam", "all", "todos", "latinoamerica", "toda latinoamerica", "region"):
            return allowed
        for c in countries_cfg()["countries"]:
            if nv == c["code"].lower() or nv == norm_text(c["name"]) or nv in [norm_text(a) for a in c.get("aliases", [])]:
                out.append(c["code"])
    return [c for c in dict.fromkeys(out) if c in allowed]


FIELDS = ["name", "url", "category", "countries", "industries", "access_type", "license",
          "automation_permission", "requires_api_key", "requires_registration", "free_limit", "adapter", "notes"]


def sync_catalog() -> int:
    """Inserta fuentes nuevas y actualiza metadatos. No pisa la decisión del usuario
    (enabled) ni el estado medido por healthchecks en fuentes ya existentes."""
    from backend.adapters.base import PENDIENTE_INTEGRACION
    n = 0
    with session_scope() as db:
        for c in countries_cfg()["countries"]:
            row = db.get(Country, c["code"]) or Country(code=c["code"])
            row.name, row.languages, row.pilot = c["name"], c.get("languages", ["es"]), bool(c.get("pilot"))
            db.merge(row)
        for key, ind in industries_cfg().items():
            row = db.query(Industry).filter_by(key=key).one_or_none() or Industry(key=key, name=ind["name"])
            row.name = ind["name"]
            row.terms = {"es": ind.get("es", []), "en": ind.get("en", []), "exclude": ind.get("exclude", []),
                         "subsectors": ind.get("subsectors", [])}
            db.add(row)
        for key, cfg in sources_cfg().items():
            s = db.query(Source).filter_by(key=key).one_or_none()
            if s is None:
                s = Source(key=key, enabled=bool(cfg.get("enabled", False)),
                           status=cfg.get("status") or (PENDIENTE_INTEGRACION if not cfg.get("adapter") else "sin_comprobar"))
                db.add(s)
                n += 1
            for f in FIELDS:
                v = cfg.get(f)
                if f in ("countries", "industries"):
                    v = v or []
                if f in ("requires_api_key", "requires_registration"):
                    v = bool(v)
                if f == "url":
                    v = v or ""
                setattr(s, f, v if v is not None else getattr(s, f))
            if cfg.get("status") and not cfg.get("adapter"):
                s.status = cfg["status"]
    return n
