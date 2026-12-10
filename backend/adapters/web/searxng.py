"""SearXNG autohospedado (http://localhost:8080). Es un servicio local del usuario:
no pasa por la protección SSRF (que bloquea localhost) sino por un cliente propio.

La instancia debe tener `search.formats: [html, json]` en settings.yml y SOLO los
motores cuyo uso automatizado esté permitido (ver docs/SEARXNG.md). Si la instancia
responde con 429/403 o un motor queda "unresponsive", se informa y se pausa."""
from __future__ import annotations

import time
from datetime import timedelta

import httpx

from backend.adapters.base import CAIDA, OPERATIVO, PENDIENTE_CONFIG, Health, NotConfigured, Record, SourceAdapter, register
from backend.services.http import SourceBlocked
from backend.services.text import normalize_url

_cache: dict[tuple, tuple[float, list]] = {}
CACHE_TTL = 12 * 3600


@register
class SearxNG(SourceAdapter):
    key = "searxng_local"
    engine = "M02"

    def _get(self, params: dict) -> dict:
        url = self.settings.searxng_url.rstrip("/") + "/search"
        try:
            r = httpx.get(url, params=params, timeout=30, headers={"User-Agent": self.settings.user_agent})
        except httpx.ConnectError as e:
            raise NotConfigured(f"SearXNG no está corriendo en {self.settings.searxng_url} ({e.__class__.__name__})")
        if r.status_code in (429, 403):
            raise SourceBlocked(f"SearXNG HTTP {r.status_code}", r.status_code, float(r.headers.get("retry-after") or 600))
        if r.status_code == 403 or "json" not in r.headers.get("content-type", ""):
            raise NotConfigured("SearXNG no devuelve JSON: habilitar 'json' en search.formats de settings.yml")
        r.raise_for_status()
        return r.json()

    def search(self, query: str, language: str = "es", categories: str = "general", pages: int = 1,
               time_range: str | None = None, **_):
        key = (query, language, categories, pages, time_range)
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < CACHE_TTL:
            results = hit[1]
        else:
            results = []
            for p in range(1, pages + 1):
                params = {"q": query, "format": "json", "language": language, "categories": categories, "pageno": p}
                if time_range:
                    params["time_range"] = time_range
                d = self._get(params)
                results.extend(d.get("results", []))
                unresponsive = d.get("unresponsive_engines") or []
                if unresponsive:
                    results.append({"_unresponsive": unresponsive})
            _cache[key] = (time.time(), results)
        seen = set()
        for r in results:
            if "_unresponsive" in r:
                continue
            u = r.get("url")
            if not u:
                continue
            nu = normalize_url(u)
            if nu in seen:
                continue
            seen.add(nu)
            yield Record(kind="search_result", data={"url": u, "title": r.get("title"), "snippet": r.get("content"),
                                                     "engine": r.get("engine"), "query": query,
                                                     "published_at": r.get("publishedDate")},
                         source_url=u, method="searxng", excerpt=r.get("content"))

    def healthcheck(self):
        try:
            d = self._get({"q": "test", "format": "json"})
        except NotConfigured as e:
            return Health(PENDIENTE_CONFIG, str(e))
        n = len(d.get("results", []))
        return Health(OPERATIVO if n else CAIDA, f"{n} resultados de prueba; motores sin respuesta: {d.get('unresponsive_engines')}", n)
