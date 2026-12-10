"""Cliente HTTP "cortés" usado por todos los adaptadores.

- User-Agent identificable.
- robots.txt por host (caché 24 h). Si robots prohíbe la ruta, no se descarga.
- Intervalo mínimo por dominio (configurable por fuente, p.ej. GDELT 1 req / 5 s).
- Caché persistente con ETag / If-Modified-Since / hash de contenido.
- Reintentos limitados con backoff exponencial ante 5xx y timeouts.
- 429/403/CAPTCHA: NO se reintenta; se lanza `SourceBlocked` con Retry-After para
  que el motor pause la fuente y siga con las demás.
- Límite de tamaño de descarga y protección SSRF.
"""
from __future__ import annotations

import hashlib
import re
import logging
import threading
import time
import urllib.robotparser
from dataclasses import dataclass
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

import httpx

from backend.config import get_settings
from backend.db import session_scope
from backend.models import HttpCache, utcnow
from backend.security.urlguard import check_url

log = logging.getLogger("wide_radar.http")


class FetchError(Exception):
    def __init__(self, msg: str, status: int | None = None):
        super().__init__(msg)
        self.status = status


class SourceBlocked(FetchError):
    """La fuente respondió 429/403/CAPTCHA: hay que detenerla y respetar Retry-After."""

    def __init__(self, msg: str, status: int | None, retry_after: float | None):
        super().__init__(msg, status)
        self.retry_after = retry_after


class RobotsDisallowed(FetchError):
    pass


@dataclass
class Response:
    url: str
    status: int
    content: bytes
    content_type: str
    from_cache: bool = False
    not_modified: bool = False
    content_hash: str = ""

    @property
    def text(self) -> str:
        enc = "utf-8"
        ct = self.content_type.lower()
        if "charset=" in ct:
            enc = ct.split("charset=")[-1].split(";")[0].strip() or "utf-8"
        try:
            return self.content.decode(enc, errors="replace")
        except LookupError:
            return self.content.decode("utf-8", errors="replace")

    def json(self):
        import json
        return json.loads(self.content)


_domain_lock = threading.Lock()
_domain_next: dict[str, float] = {}
_domain_interval: dict[str, float] = {}
_robots: dict[str, tuple[float, urllib.robotparser.RobotFileParser | None]] = {}

CAPTCHA_MARKERS = (b"g-recaptcha", b"hcaptcha", b"cf-challenge", b"captcha-delivery")
# Títulos típicos de páginas-desafío. El beacon /cdn-cgi/challenge-platform aparece en páginas
# normales detrás de Cloudflare, así que NO alcanza por sí solo para declarar un bloqueo.
CHALLENGE_TITLES = (b"just a moment", b"attention required", b"un momento", b"access denied", b"verify you are human")


def looks_like_challenge(body: bytes) -> bool:
    head = body[:200000].lower()
    m = re.search(rb"<title[^>]*>(.*?)</title>", head, re.S)
    title = m.group(1).strip() if m else b""
    if any(t in title for t in CHALLENGE_TITLES):
        return True
    # Formularios CAPTCHA en páginas cortas sin contenido real.
    # Un formulario de contacto con reCAPTCHA NO es un bloqueo (no se envían formularios); solo
    # se considera desafío si la página casi no tiene otro contenido.
    return len(body) < 8000 and any(mk in head for mk in CAPTCHA_MARKERS)


def set_domain_interval(domain: str, seconds: float) -> None:
    _domain_interval[domain.lower()] = seconds


def _wait_turn(host: str) -> None:
    s = get_settings()
    interval = _domain_interval.get(host, s.per_domain_min_interval)
    while True:
        with _domain_lock:
            now = time.monotonic()
            nxt = _domain_next.get(host, 0.0)
            if now >= nxt:
                _domain_next[host] = now + interval
                return
            wait = nxt - now
        time.sleep(min(wait, 10))


def _retry_after_seconds(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return float(value)
    except ValueError:
        try:
            dt = parsedate_to_datetime(value)
            return max(0.0, (dt - datetime.now(dt.tzinfo)).total_seconds())
        except Exception:
            return None


class PoliteClient:
    def __init__(self, timeout: float | None = None):
        s = get_settings()
        self.settings = s
        self.client = httpx.Client(
            timeout=timeout or s.http_timeout,
            follow_redirects=True,
            headers={"User-Agent": s.user_agent, "Accept-Language": "es,en;q=0.8"},
        )

    def close(self):
        self.client.close()

    # ------------------------------------------------------------------ robots
    def allowed_by_robots(self, url: str) -> bool:
        parts = urlsplit(url)
        base = f"{parts.scheme}://{parts.netloc}"
        cached = _robots.get(base)
        if cached and time.time() - cached[0] < 86400:
            rp = cached[1]
        else:
            rp = urllib.robotparser.RobotFileParser()
            try:
                r = self.client.get(base + "/robots.txt", timeout=15)
                if r.status_code in (401, 403):
                    rp.disallow_all = True
                elif r.status_code >= 400:
                    rp.allow_all = True
                else:
                    rp.parse(r.text.splitlines())
            except httpx.HTTPError:
                rp = None  # robots inaccesible: se trata como permitido pero se registra
            _robots[base] = (time.time(), rp)
        if rp is None:
            return True
        return rp.can_fetch(self.settings.user_agent, url)

    # ------------------------------------------------------------------ fetch
    def get(
        self,
        url: str,
        params: dict | None = None,
        *,
        respect_robots: bool = True,
        cache_ttl: timedelta | None = None,
        conditional: bool = True,
        headers: dict | None = None,
        max_bytes: int | None = None,
        api: bool = False,
    ) -> Response:
        """`api=True` para endpoints de API documentados (el permiso lo da la propia API;
        robots.txt aplica a rastreadores de páginas)."""
        full_url = str(httpx.URL(url, params=params)) if params else url
        check_url(full_url)
        host = (urlsplit(full_url).hostname or "").lower()
        if respect_robots and not api and not self.allowed_by_robots(full_url):
            raise RobotsDisallowed(f"robots.txt no permite {full_url}")

        cached = None
        with session_scope() as db:
            c = db.get(HttpCache, full_url[:1000])
            if c is not None:
                cached = (c.etag, c.last_modified, c.body, c.content_type, c.fetched_at, c.content_hash, c.status_code)
        if cached and cache_ttl and cached[2] is not None and utcnow() - cached[4] < cache_ttl:
            return Response(full_url, cached[6] or 200, cached[2], cached[3] or "", from_cache=True, content_hash=cached[5] or "")

        h = dict(headers or {})
        if conditional and cached and cached[2] is not None:
            if cached[0]:
                h["If-None-Match"] = cached[0]
            if cached[1]:
                h["If-Modified-Since"] = cached[1]

        limit = max_bytes or self.settings.max_download_bytes
        attempt = 0
        while True:
            attempt += 1
            _wait_turn(host)
            try:
                with self.client.stream("GET", full_url, headers=h) as r:
                    status = r.status_code
                    if status == 304 and cached:
                        self._touch_cache(full_url)
                        return Response(full_url, 200, cached[2], cached[3] or "", from_cache=True, not_modified=True, content_hash=cached[5] or "")
                    if status in (429, 403, 451) or status == 503 and r.headers.get("retry-after"):
                        ra = _retry_after_seconds(r.headers.get("retry-after"))
                        raise SourceBlocked(f"HTTP {status} en {host}", status, ra)
                    if status >= 500:
                        raise FetchError(f"HTTP {status} en {host}", status)
                    buf = bytearray()
                    for chunk in r.iter_bytes():
                        buf.extend(chunk)
                        if len(buf) > limit:
                            raise FetchError(f"documento supera el límite de {limit} bytes", status)
                    body = bytes(buf)
                    ctype = r.headers.get("content-type", "")
                    if status >= 400:
                        raise FetchError(f"HTTP {status} en {host}", status)
                    if "html" in ctype and looks_like_challenge(body):
                        raise SourceBlocked(f"CAPTCHA o desafío anti-bot en {host}", status, None)
                    digest = hashlib.sha256(body).hexdigest()
                    self._store_cache(full_url, r.headers.get("etag"), r.headers.get("last-modified"), body, ctype, digest, status)
                    return Response(str(r.url), status, body, ctype, content_hash=digest)
            except SourceBlocked:
                raise
            except (httpx.TimeoutException, httpx.TransportError, FetchError) as e:
                status = getattr(e, "status", None)
                retriable = isinstance(e, (httpx.TimeoutException, httpx.TransportError)) or (status or 0) >= 500
                if not retriable or attempt >= self.settings.max_retries:
                    if isinstance(e, FetchError):
                        raise
                    raise FetchError(f"{type(e).__name__}: {e}") from e
                time.sleep(min(60, 2 ** attempt))

    def post_json(self, url: str, payload: dict, *, timeout: float | None = None) -> dict:
        check_url(url)
        host = (urlsplit(url).hostname or "").lower()
        _wait_turn(host)
        r = self.client.post(url, json=payload, timeout=timeout)
        if r.status_code in (429, 403):
            raise SourceBlocked(f"HTTP {r.status_code} en {host}", r.status_code, _retry_after_seconds(r.headers.get("retry-after")))
        if r.status_code >= 400:
            raise FetchError(f"HTTP {r.status_code} en {host}: {r.text[:200]}", r.status_code)
        return r.json()

    # ------------------------------------------------------------------ cache
    def _store_cache(self, url, etag, last_modified, body, ctype, digest, status):
        # No guardamos cuerpos enormes en la base (descargas masivas van a data/raw).
        store_body = body if len(body) <= 3 * 1024 * 1024 else None
        with session_scope() as db:
            c = db.get(HttpCache, url[:1000])
            if c is None:
                c = HttpCache(url=url[:1000])
                db.add(c)
            c.etag, c.last_modified, c.body, c.content_type = etag, last_modified, store_body, ctype
            c.content_hash, c.status_code, c.fetched_at = digest, status, utcnow()

    def _touch_cache(self, url):
        with session_scope() as db:
            c = db.get(HttpCache, url[:1000])
            if c:
                c.fetched_at = utcnow()


_client: PoliteClient | None = None
_client_lock = threading.Lock()


def get_client() -> PoliteClient:
    global _client
    with _client_lock:
        if _client is None:
            _client = PoliteClient()
        return _client
