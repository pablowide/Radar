"""Medios especializados: RSS y listados/sitemaps de noticias.

Solo se guarda título, URL, fecha y bajada (resumen del propio medio, truncado).
No se almacenan artículos completos."""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin

import feedparser
from bs4 import BeautifulSoup

from backend.adapters.base import CAIDA, OPERATIVO, RESTRINGIDO, Health, Record, SourceAdapter, register
from backend.models import utcnow
from backend.services.http import RobotsDisallowed, SourceBlocked
from backend.services.text import truncate


def _clean(html: str | None) -> str:
    if not html:
        return ""
    return re.sub(r"\s+", " ", BeautifulSoup(html, "lxml").get_text(" ")).strip()


def _entry_dt(e) -> datetime | None:
    for k in ("published_parsed", "updated_parsed"):
        t = e.get(k)
        if t:
            return datetime(*t[:6])
    return None


@register
class RssAdapter(SourceAdapter):
    """Adaptador genérico: una instancia por fuente (feed_url en el YAML)."""
    key = "rss"
    engine = "M09"

    def __init__(self, cfg=None):
        super().__init__(cfg)
        self.source_key = self.cfg.get("key", "rss")

    def search(self, since: datetime | None = None, **_):
        since = since or (utcnow() - timedelta(days=30))
        r = self.http.get(self.cfg["feed_url"], respect_robots=True)
        feed = feedparser.parse(r.content)
        if feed.bozo and not feed.entries:
            raise ValueError(f"Feed malformado: {feed.bozo_exception}")
        for e in feed.entries:
            dt = _entry_dt(e)
            if dt and dt < since:
                continue
            summary = truncate(_clean(e.get("summary")), 600)
            yield Record(kind="news", data={"title": _clean(e.get("title")), "summary": summary, "url": e.get("link"),
                                            "published_at": dt, "source_key": self.source_key,
                                            "tags": [t.get("term") for t in e.get("tags", []) if t.get("term")][:10]},
                         source_url=e.get("link"), published_at=dt, method="rss", excerpt=summary)

    def healthcheck(self):
        try:
            items = list(self.search(since=utcnow() - timedelta(days=60)))
        except RobotsDisallowed as e:
            return Health(RESTRINGIDO, str(e))
        except SourceBlocked as e:
            return Health(RESTRINGIDO, f"{e} — no se evade")
        if not items:
            return Health(CAIDA, "Feed sin entradas recientes")
        return Health(OPERATIVO, f"{len(items)} notas; última: {max((i.published_at for i in items if i.published_at), default=None)}", len(items))


@register
class SitemapNewsAdapter(SourceAdapter):
    """Para medios sin RSS: lee el sitemap o una página de listado (permitidos por
    robots.txt), toma los enlaces que cumplen `include_pattern` y extrae de cada nota
    solo metadatos (título, descripción, fecha) de las etiquetas <meta>/JSON-LD."""
    key = "sitemap_news"
    engine = "M09"
    min_interval = 3.0

    def __init__(self, cfg=None):
        super().__init__(cfg)
        self.source_key = self.cfg.get("key", "sitemap_news")

    def _links(self) -> list[tuple[str, datetime | None]]:
        pat = re.compile(self.cfg["include_pattern"])
        out: list[tuple[str, datetime | None]] = []
        if self.cfg.get("sitemap_url"):
            xml = self.http.get(self.cfg["sitemap_url"]).text
            soup = BeautifulSoup(xml, "xml")
            for u in soup.find_all("url"):
                loc = u.find("loc")
                lm = u.find("lastmod")
                if loc and pat.search(loc.text.strip()):
                    d = None
                    if lm:
                        try:
                            d = datetime.fromisoformat(lm.text.strip()[:19])
                        except ValueError:
                            pass
                    out.append((loc.text.strip(), d))
        for lu in self.cfg.get("listing_urls", []):
            html = self.http.get(lu).text
            for a in BeautifulSoup(html, "lxml").find_all("a", href=True):
                href = urljoin(lu, a["href"]).split("#")[0]
                if pat.search(href):
                    out.append((href, None))
        seen, uniq = set(), []
        for u, d in out:
            if u not in seen:
                seen.add(u)
                uniq.append((u, d))
        return uniq

    def search(self, since: datetime | None = None, max_articles: int | None = None, **_):
        from backend.adapters.web.extract import page_metadata
        since = since or (utcnow() - timedelta(days=30))
        limit = max_articles or self.cfg.get("max_articles_per_run", 20)
        n = 0
        for url, lastmod in self._links():
            if lastmod and lastmod < since:
                continue
            if n >= limit:
                break
            try:
                meta = page_metadata(self.http.get(url, cache_ttl=timedelta(days=7)), url)
            except (RobotsDisallowed, SourceBlocked):
                raise
            except Exception:
                continue
            n += 1
            dt = meta.get("published_at") or lastmod
            if dt and dt < since:
                continue
            yield Record(kind="news", data={"title": meta.get("title") or url, "summary": truncate(meta.get("description"), 600),
                                            "url": url, "published_at": dt, "source_key": self.source_key, "tags": meta.get("keywords", [])[:10]},
                         source_url=url, published_at=dt, method="html_meta", excerpt=meta.get("description"))

    def healthcheck(self):
        try:
            links = self._links()
        except RobotsDisallowed as e:
            return Health(RESTRINGIDO, str(e))
        except SourceBlocked as e:
            return Health(RESTRINGIDO, f"{e} — no se evade")
        if not links:
            return Health(CAIDA, "No se encontraron enlaces de notas")
        return Health(OPERATIVO, f"{len(links)} enlaces de notas detectados", len(links))
