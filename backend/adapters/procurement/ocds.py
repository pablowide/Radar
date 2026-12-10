"""Open Contracting Data Registry (data.open-contracting.org).

1. `discover()` lee el catálogo público y registra, para cada país habilitado,
   cada publicación OCDS con su rango de fechas y frecuencia (para no asumir que un
   dataset histórico contiene licitaciones abiertas).
2. `search()` descarga en streaming el archivo anual (`{año}.jsonl.gz`) de las
   publicaciones activas elegidas y filtra por fecha y diccionario de servicios
   SIN guardar el archivo completo. Incremental: se conserva el `content_hash` y
   solo se procesan releases posteriores al watermark.
"""
from __future__ import annotations

import gzip
import io
import json
import re
from datetime import datetime, timedelta

import httpx
from bs4 import BeautifulSoup

from backend.adapters.base import CAIDA, OPERATIVO, Health, Record, SourceAdapter, register
from backend.models import utcnow
from backend.services.catalog import enabled_country_codes
from backend.services.classify import detect_services
from backend.services.text import truncate

BASE = "https://data.open-contracting.org"

# Publicaciones vigentes (actualizadas en 2026) relevantes para la cobertura. Se recalculan con discover().
DEFAULT_PUBLICATIONS = {
    142: ("GT", "Guatemala: Ministerio de Finanzas Públicas (Guatecompras)"),
    122: ("HN", "Honduras: ONCAE"),
    110: ("EC", "Ecuador: SERCOP"),
    22: ("DO", "República Dominicana: DGCP"),
    43: ("UY", "Uruguay: ARCE (API)"),
    135: ("PE", "Perú: OECE"),
    63: ("PY", "Paraguay: DNCP"),
    137: ("AR", "Argentina: Provincia de Mendoza"),
    144: ("CL", "Chile: ChileCompra API"),
    149: ("MX", "México: Gobierno del Estado de Nuevo León"),
}

MONTHS = {"ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7, "ago": 8, "sep": 9, "oct": 10, "nov": 11, "dic": 12}


def _parse_month(s: str) -> datetime | None:
    m = re.match(r"(\w{3})\w*\s+(\d{4})", s.strip().lower())
    if not m or m.group(1) not in MONTHS:
        return None
    return datetime(int(m.group(2)), MONTHS[m.group(1)], 1)


def _dt(v) -> datetime | None:
    if not v:
        return None
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        if d.tzinfo:
            d = d.astimezone(tz=None).replace(tzinfo=None)
        return d
    except ValueError:
        return None


@register
class OcdsRegistry(SourceAdapter):
    key = "ocds_registry"
    engine = "M08"
    name = "Open Contracting Data Registry"
    min_interval = 2.0

    def hosts(self):
        return ["data.open-contracting.org", "fastly.data.open-contracting.org"]

    def discover(self) -> dict:
        html = self.http.get(f"{BASE}/es/search/", cache_ttl=timedelta(days=1)).text
        soup = BeautifulSoup(html, "lxml")
        allowed = {c.lower() for c in enabled_country_codes()}
        pubs = []
        for art in soup.find_all("article"):
            flag = art.find("img", class_="flag-search")
            a = art.find("a", href=re.compile(r"/publication/\d+"))
            h = art.find("h3")
            if not (flag and a and h):
                continue
            cc = re.search(r"flags/(\w+)\.", flag["src"]).group(1)
            if cc not in allowed:
                continue
            dd = [d.get_text(" ", strip=True) for d in art.find_all("dd")]
            rng = dd[0] if dd else ""
            stale = "ya no son actualizados" in rng
            end = _parse_month(rng.split("-")[-1]) if "-" in rng else None
            pubs.append({
                "id": int(re.search(r"/publication/(\d+)", a["href"]).group(1)),
                "country": cc.upper(), "name": h.get_text(strip=True), "date_range": rng.split("\n")[0].strip(),
                "frequency": dd[1] if len(dd) > 1 else None, "stale": stale,
                "data_end": end.isoformat() if end else None,
                "active": (not stale) and end is not None and end >= utcnow() - timedelta(days=120),
            })
        return {"publications": pubs}

    def _iter_releases(self, pub_id: int, year: int, since: datetime, max_records: int):
        url = f"{BASE}/es/publication/{pub_id}/download?name={year}.jsonl.gz"
        n = 0
        with self.http.client.stream("GET", url, follow_redirects=True, timeout=httpx.Timeout(60, read=300)) as r:
            if r.status_code == 404:
                return
            r.raise_for_status()
            gz = gzip.GzipFile(fileobj=_StreamReader(r.iter_bytes()))
            for line in io.TextIOWrapper(gz, encoding="utf-8"):
                try:
                    rel = json.loads(line)
                except json.JSONDecodeError:
                    continue
                rel = rel.get("compiledRelease", rel)
                tender = rel.get("tender") or {}
                d = _dt(rel.get("date")) or _dt((tender.get("tenderPeriod") or {}).get("startDate"))
                if d and d < since:
                    continue
                yield rel
                n += 1
                if n >= max_records:
                    return

    def search(self, publications: list[int] | None = None, since: datetime | None = None,
               max_scan: int = 400000, **_):
        since = since or (utcnow() - timedelta(days=45))
        pubs = publications or list(DEFAULT_PUBLICATIONS)
        for pid in pubs:
            country = DEFAULT_PUBLICATIONS.get(pid, ("", ""))[0]
            for rel in self._iter_releases(pid, utcnow().year, since, max_scan):
                rec = self._normalize_release(rel, pid, country)
                if rec:
                    yield rec

    def _normalize_release(self, rel: dict, pid: int, country: str) -> Record | None:
        tender = rel.get("tender") or {}
        title = (tender.get("title") or "").strip()
        desc = (tender.get("description") or "").strip()
        items = " ".join((i.get("description") or "") + " " + ((i.get("classification") or {}).get("description") or "")
                         for i in (tender.get("items") or [])[:20])
        text = f"{title} {desc} {items}"
        services, _ = detect_services(text)
        if not services:
            return None
        period = tender.get("tenderPeriod") or {}
        value = tender.get("value") or {}
        docs = [{"title": d.get("title"), "url": d.get("url"), "type": d.get("documentType")}
                for d in (tender.get("documents") or [])[:10] if d.get("url")]
        url = None
        for d in docs:
            if d["type"] in ("tenderNotice", "biddingDocuments"):
                url = d["url"]
                break
        awarded = bool(rel.get("awards")) and any((a.get("status") or "") in ("active", "") for a in rel.get("awards", []))
        return Record(
            kind="opportunity",
            data={
                "external_id": rel.get("ocid") or rel.get("id"),
                "kind": "licitacion_publica",
                "title": truncate(title or desc, 780),
                "description": truncate(desc if desc != title else items, 4000),
                "buyer": (rel.get("buyer") or {}).get("name") or (tender.get("procuringEntity") or {}).get("name"),
                "country": country,
                "published_at": _dt(period.get("startDate")) or _dt(rel.get("date")),
                "deadline_at": _dt(period.get("endDate")),
                "budget": value.get("amount"), "currency": value.get("currency"),
                "raw_status": tender.get("status"),
                "awarded": awarded and (tender.get("status") in ("complete", None)),
                "requirements": truncate(tender.get("submissionMethodDetails") or tender.get("eligibilityCriteria"), 2000),
                "url": url or f"{BASE}/es/publication/{pid}",
                "submission_channel": tender.get("submissionMethodDetails") or "Portal oficial de compras del país (ver URL)",
                "documents": docs,
                "ocds_publication": pid,
            },
            source_url=url, published_at=_dt(rel.get("date")), method="ocds",
            excerpt=truncate(text, 500),
        )

    def healthcheck(self) -> Health:
        info = self.discover()
        active = [p for p in info["publications"] if p["active"]]
        if not info["publications"]:
            return Health(CAIDA, "No se pudo leer el catálogo")
        return Health(OPERATIVO, f"{len(info['publications'])} publicaciones de países habilitados; {len(active)} con datos recientes", len(active))


class _StreamReader(io.RawIOBase):
    """Adapta un iterador de bytes a un archivo para descomprimir en streaming."""

    def __init__(self, it):
        self.it = iter(it)
        self.buf = b""

    def readable(self):
        return True

    def readinto(self, b):
        while not self.buf:
            try:
                self.buf = next(self.it)
            except StopIteration:
                return 0
        n = min(len(b), len(self.buf))
        b[:n] = self.buf[:n]
        self.buf = self.buf[n:]
        return n
