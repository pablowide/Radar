"""Extracción de páginas públicas: texto (Trafilatura), metadatos, JSON-LD, enlaces
relevantes y canales de contacto publicados (mailto, wa.me, teléfonos corporativos).

Todo el contenido externo se trata como DATOS: nunca se ejecuta ni se interpreta
como instrucción. Antes de enviarlo a la IA local se sanitiza (ver services/llm.py).
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from urllib.parse import urljoin, urlsplit

import phonenumbers
import trafilatura
from bs4 import BeautifulSoup

from backend.adapters.base import OPERATIVO, Health, Record, SourceAdapter, register
from backend.services.http import Response
from backend.services.text import canonical_domain, truncate

EMAIL_RE = re.compile(r"(?<![\w.+-])([A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]+\.[A-Za-z]{2,24})(?![\w-])")
WA_RE = re.compile(r"https?://(?:wa\.me|api\.whatsapp\.com/send|web\.whatsapp\.com/send)[^\s\"'<>]*", re.I)
LINKEDIN_RE = re.compile(r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/(?:in|company)/[A-Za-z0-9_%.\-]+/?", re.I)
# Páginas corporativas relevantes para contactos y compras
RELEVANT_PATH = re.compile(
    r"(contact|contacto|equipo|team|nosotros|about|quienes-somos|qui[eé]nes|prensa|press|news|sala-de-prensa|media|"
    r"comunicaci|marketing|proveedor|supplier|vendor|procurement|compras|sourcing|liderazgo|leadership|directorio|"
    r"management|gobierno-corporativo|marcas|brands|nuestras-marcas)", re.I)
GENERIC_LOCALPARTS = {
    "info", "contacto", "contact", "ventas", "sales", "hola", "hello", "prensa", "press", "media", "marketing",
    "compras", "procurement", "proveedores", "suppliers", "rrhh", "rh", "comunicacion", "comunicaciones",
    "atencion", "atencionalcliente", "servicio", "soporte", "support", "admin", "administracion", "comercial",
    "licitaciones", "facturacion", "legales", "privacidad", "privacy", "consultas", "webmaster", "noreply", "no-reply",
}
AREA_BY_LOCALPART = {
    "marketing": "marketing", "mkt": "marketing", "prensa": "comunicacion", "press": "comunicacion", "media": "comunicacion",
    "comunicacion": "comunicacion", "comunicaciones": "comunicacion", "compras": "compras", "procurement": "compras",
    "proveedores": "compras", "suppliers": "compras", "licitaciones": "compras", "ventas": "comercial", "comercial": "comercial",
    "sales": "comercial",
}
ASSET_EXT = re.compile(r"\.(png|jpe?g|gif|svg|webp|css|js)$", re.I)


def _dt(v) -> datetime | None:
    if not v:
        return None
    try:
        d = datetime.fromisoformat(str(v).strip().replace("Z", "+00:00"))
        return d.replace(tzinfo=None) if d.tzinfo else d
    except ValueError:
        return None


def jsonld_objects(soup: BeautifulSoup) -> list[dict]:
    out = []
    for s in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(s.string or "")
        except (json.JSONDecodeError, TypeError):
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            o = stack.pop()
            if isinstance(o, dict):
                if "@graph" in o and isinstance(o["@graph"], list):
                    stack.extend(o["@graph"])
                out.append(o)
            elif isinstance(o, list):
                stack.extend(o)
    return out


def page_metadata(resp: Response, url: str) -> dict:
    soup = BeautifulSoup(resp.text, "lxml")

    def meta(*names):
        for n in names:
            m = soup.find("meta", attrs={"property": n}) or soup.find("meta", attrs={"name": n})
            if m and m.get("content"):
                return m["content"].strip()
        return None

    title = meta("og:title", "twitter:title") or (soup.title.get_text(strip=True) if soup.title else None)
    desc = meta("og:description", "description", "twitter:description")
    published = _dt(meta("article:published_time", "og:published_time", "date", "pubdate", "DC.date.issued"))
    keywords = [k.strip() for k in (meta("keywords", "news_keywords") or "").split(",") if k.strip()]
    for o in jsonld_objects(soup):
        t = o.get("@type")
        types = t if isinstance(t, list) else [t]
        if any(x in ("NewsArticle", "Article", "BlogPosting", "ReportageNewsArticle") for x in types):
            published = published or _dt(o.get("datePublished"))
            title = title or o.get("headline")
            desc = desc or o.get("description")
    return {"title": title, "description": desc, "published_at": published, "keywords": keywords}


def extract_contacts(html: str, base_url: str, official_domain: str | None) -> list[dict]:
    """Canales publicados en la página. No se deducen ni se construyen emails."""
    soup = BeautifulSoup(html, "lxml")
    found: dict[tuple, dict] = {}
    text = soup.get_text(" ")
    dom = canonical_domain(official_domain) if official_domain else canonical_domain(base_url)

    def add(kind, value, **kw):
        k = (kind, value.lower())
        if k not in found:
            found[k] = {"kind": kind, "value": value, **kw}

    emails = set(m.group(1) for m in EMAIL_RE.finditer(text))
    for a in soup.find_all("a", href=True):
        h = a["href"].strip()
        if h.lower().startswith("mailto:"):
            emails.add(h[7:].split("?")[0].strip())
        elif WA_RE.match(h):
            add("whatsapp_empresa", h, scope="institucional", context=truncate(a.get_text(" ", strip=True), 120))
        elif h.lower().startswith("tel:"):
            num = h[4:].strip()
            try:
                p = phonenumbers.parse(num, None if num.startswith("+") else "AR")
                if phonenumbers.is_valid_number(p):
                    # Solo teléfonos fijos/corporativos publicados por la empresa; los móviles se descartan
                    nt = phonenumbers.number_type(p)
                    if nt not in (phonenumbers.PhoneNumberType.MOBILE,):
                        add("telefono_corporativo", phonenumbers.format_number(p, phonenumbers.PhoneNumberFormat.E164),
                            scope="institucional")
            except phonenumbers.NumberParseException:
                pass
        elif LINKEDIN_RE.match(h) and "/company/" in h.lower():
            add("perfil_empresa", LINKEDIN_RE.match(h).group(0), scope="institucional")
    for e in emails:
        e = e.strip().strip(".").lower()
        if ASSET_EXT.search(e) or "example" in e or "sentry" in e:
            continue
        edom = e.split("@")[-1]
        local = e.split("@")[0]
        same = dom and (edom == dom or edom.endswith("." + dom) or dom.endswith("." + edom))
        generic = local in GENERIC_LOCALPARTS or local.split(".")[0] in GENERIC_LOCALPARTS
        add("email", e, scope="institucional" if generic else "personal_profesional",
            area=AREA_BY_LOCALPART.get(local), same_domain=bool(same))
    # Formularios comerciales
    for f in soup.find_all("form"):
        txt = f.get_text(" ", strip=True).lower()
        if any(w in txt for w in ("mensaje", "message", "consulta")) and any(w in txt for w in ("email", "correo", "e-mail")):
            add("formulario", base_url, scope="institucional")
            break
    return list(found.values())


def relevant_links(html: str, base_url: str, limit: int = 12) -> list[str]:
    soup = BeautifulSoup(html, "lxml")
    host = urlsplit(base_url).hostname
    out = []
    for a in soup.find_all("a", href=True):
        u = urljoin(base_url, a["href"]).split("#")[0]
        p = urlsplit(u)
        if p.scheme not in ("http", "https") or p.hostname != host:
            continue
        if RELEVANT_PATH.search(p.path) or RELEVANT_PATH.search(a.get_text(" ", strip=True)):
            if u not in out and u.rstrip("/") != base_url.rstrip("/"):
                out.append(u)
        if len(out) >= limit:
            break
    return out


def extract_page(resp: Response, url: str, official_domain: str | None = None) -> dict:
    html = resp.text
    text = trafilatura.extract(html, url=url, include_comments=False, include_tables=True, favor_precision=True) or ""
    soup = BeautifulSoup(html, "lxml")
    orgs = [o for o in jsonld_objects(soup) if str(o.get("@type")) in ("Organization", "Corporation", "LocalBusiness", "['Organization']")]
    persons = [o for o in jsonld_objects(soup) if o.get("@type") == "Person"]
    return {
        "url": url, "text": text[:50000], "meta": page_metadata(resp, url),
        "jsonld_orgs": orgs[:5], "jsonld_persons": persons[:30],
        "contacts": extract_contacts(html, url, official_domain),
        "links": relevant_links(html, url),
        "content_hash": resp.content_hash,
    }


@register
class WebExtractor(SourceAdapter):
    key = "web_extractor"
    engine = "M02"

    def fetch(self, ref: str, official_domain: str | None = None):
        r = self.http.get(ref, cache_ttl=timedelta(days=7))
        if "html" not in r.content_type and "pdf" not in r.content_type:
            return {"url": ref, "text": "", "contacts": [], "links": [], "meta": {}}
        if "pdf" in r.content_type:
            return {"url": ref, "text": pdf_text(r.content), "contacts": [], "links": [], "meta": {}}
        return extract_page(r, ref, official_domain)

    def search(self, urls: list[str] | None = None, official_domain: str | None = None, **_):
        for u in urls or []:
            data = self.fetch(u, official_domain)
            yield Record(kind="page", data=data, source_url=u, method="html", excerpt=truncate(data.get("text"), 400))

    def healthcheck(self):
        return Health(OPERATIVO, "Extractor local (Trafilatura + BeautifulSoup); depende de cada sitio")


def pdf_text(content: bytes, max_pages: int = 30) -> str:
    import io
    from pypdf import PdfReader
    try:
        reader = PdfReader(io.BytesIO(content))
        return "\n".join((p.extract_text() or "") for p in reader.pages[:max_pages])[:100000]
    except Exception:
        return ""
