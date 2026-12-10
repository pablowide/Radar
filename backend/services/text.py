"""Normalización de texto, nombres de empresa, dominios y URLs."""
from __future__ import annotations

import re
from functools import lru_cache
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

LEGAL_SUFFIXES = [
    r"s\.?\s?a\.?\s?u\.?", r"s\.?\s?a\.?\s?s\.?", r"s\.?\s?r\.?\s?l\.?", r"s\.?\s?a\.?\s?p\.?\s?i\.?",
    r"s\.?\s?a\.?\s?b\.?", r"s\.?\s?a\.?\s?c\.?", r"s\.?\s?a\.?\s?c\.?\s?i\.?\s?f\.?\s?i\.?\s?a\.?",
    r"s\.?\s?a\.?\s?i\.?\s?c\.?", r"s\.?\s?a\.?\s?i\.?\s?c\.?\s?y\.?\s?f\.?", r"s\.?\s?a\.?",
    r"s\.?\s?de\s?r\.?\s?l\.?(\s?de\s?c\.?\s?v\.?)?", r"de\s?c\.?\s?v\.?", r"s\.?\s?c\.?", r"ltda\.?",
    r"inc\.?", r"llc", r"ltd\.?", r"corp\.?", r"corporation", r"plc", r"gmbh", r"n\.?\s?v\.?", r"b\.?\s?v\.?",
    r"sociedad an[oó]nima", r"sociedad de responsabilidad limitada", r"cooperativa limitada", r"coop\.? ltda\.?",
]
_SUFFIX_RE = re.compile(r"(?:[\s,]+(?:" + "|".join(LEGAL_SUFFIXES) + r"))+\s*$", re.I)
TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "utm_id", "gclid", "fbclid",
    "mc_cid", "mc_eid", "ref", "ref_src", "igshid", "_hsenc", "_hsmi", "spm", "yclid", "msclkid",
}


def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def norm_text(s: str | None) -> str:
    if not s:
        return ""
    s = strip_accents(s).lower()
    s = re.sub(r"[^\w\s@.\-]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def normalize_company_name(name: str | None) -> str:
    """'Unilever de México, S. de R.L. de C.V.' -> 'unilever de mexico'"""
    if not name:
        return ""
    s = strip_accents(name).lower().replace("&", " y ")
    s = re.sub(r"[\"'´`“”]", "", s)
    prev = None
    while prev != s:
        prev = s
        s = _SUFFIX_RE.sub("", s).strip(" ,.-")
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def canonical_domain(url_or_domain: str | None) -> str | None:
    if not url_or_domain:
        return None
    v = url_or_domain.strip().lower()
    if "://" not in v:
        v = "http://" + v
    host = urlsplit(v).hostname or ""
    host = host.strip(".")
    if host.startswith("www."):
        host = host[4:]
    return host or None


def normalize_url(url: str) -> str:
    """Normaliza para deduplicar: https, sin www, sin fragmento, sin parámetros de tracking,
    parámetros ordenados y sin barra final."""
    p = urlsplit(url.strip())
    host = (p.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if k.lower() not in TRACKING_PARAMS]
    q.sort()
    path = re.sub(r"/+$", "", p.path) or ""
    return urlunsplit(("https", host, path, urlencode(q), ""))


def truncate(s: str | None, n: int) -> str | None:
    if s is None:
        return None
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


@lru_cache(maxsize=8192)
def term_pattern(term: str) -> re.Pattern | None:
    t = norm_text(term)
    return re.compile(r"(?<!\w)" + re.escape(t) + r"(?!\w)") if t else None


def contains_term(text: str, term: str, *, normalized: bool = False) -> bool:
    """Coincidencia de término completo, insensible a tildes y mayúsculas.
    Con normalized=True el texto ya viene pasado por norm_text (evita repetirlo en bucles)."""
    rx = term_pattern(term)
    if rx is None:
        return False
    return rx.search(text if normalized else norm_text(text)) is not None
