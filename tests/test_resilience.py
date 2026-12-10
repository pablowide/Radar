"""Caso 5 del pliego: fallos de fuentes. Ninguno debe romper el resto ni generar datos ficticios."""
import httpx
import pytest
import respx

from backend.adapters import base
from backend.adapters.base import SourceAdapter, register, run_adapter


class _Fake(SourceAdapter):
    key = "test_fake"
    engine = "M00"
    behaviour = "ok"

    def search(self, **_):
        b = type(self).behaviour
        if b == "429":
            from backend.services.http import SourceBlocked
            raise SourceBlocked("HTTP 429", 429, 120)
        if b == "noconfig":
            raise base.NotConfigured("falta token")
        if b == "malformed":
            raise ValueError("JSON inesperado")
        if b == "quota":
            raise base.QuotaExceeded("cuota agotada")
        return [base.Record(kind="company", data={"name": "X"}, source_key=self.key, source_url="https://x")]


def _setup(db):
    from backend.models import Source
    register(_Fake)
    with db.session_scope() as s:
        if not s.query(Source).filter_by(key="test_fake").first():
            s.add(Source(key="test_fake", name="Fake", url="https://x", category="test", access_type="api",
                         enabled=True, status="operativo"))


@pytest.mark.parametrize("behaviour,status", [("429", "cuota_agotada"), ("noconfig", "pendiente_configuracion"),
                                              ("quota", "cuota_agotada")])
def test_failures_pause_source_and_return_nothing(db, behaviour, status):
    _setup(db)
    _Fake.behaviour = behaviour
    assert run_adapter("test_fake", "search") == []
    from backend.models import Source
    with db.session_scope() as s:
        src = s.query(Source).filter_by(key="test_fake").one()
        assert src.status == status and src.paused_until is not None
    # Mientras está pausada no se vuelve a consultar
    _Fake.behaviour = "ok"
    assert run_adapter("test_fake", "search") == []


def test_malformed_response_is_logged_not_raised(db):
    _setup(db)
    _Fake.behaviour = "malformed"
    assert run_adapter("test_fake", "search") == []
    from backend.models import JobRun
    with db.session_scope() as s:
        assert s.query(JobRun).filter_by(source_key="test_fake", status="error").count() == 1


def test_http_429_raises_source_blocked(db, monkeypatch):
    import backend.services.http as http
    monkeypatch.setattr(http, "check_url", lambda u, **k: u)
    with respx.mock(assert_all_called=False) as m:
        m.get("https://fuente.example/robots.txt").respond(200, text="User-agent: *\nAllow: /")
        m.get("https://fuente.example/api").respond(429, headers={"Retry-After": "90"})
        with pytest.raises(http.SourceBlocked) as e:
            http.get_client().get("https://fuente.example/api")
        assert e.value.retry_after == 90


def test_robots_disallow_respected(db, monkeypatch):
    import backend.services.http as http
    monkeypatch.setattr(http, "check_url", lambda u, **k: u)
    with respx.mock(assert_all_called=False) as m:
        m.get("https://cerrada.example/robots.txt").respond(200, text="User-agent: *\nDisallow: /")
        page = m.get("https://cerrada.example/equipo").respond(200, text="<html></html>")
        with pytest.raises(http.RobotsDisallowed):
            http.get_client().get("https://cerrada.example/equipo")
        assert not page.called


def test_cloudflare_beacon_is_not_captcha():
    from backend.services.http import looks_like_challenge
    normal = b"<html><head><title>Bolsa de Comercio</title></head><body>" + b"x" * 30000 + \
             b"<script src='/cdn-cgi/challenge-platform/scripts/jsd/main.js'></script></body></html>"
    assert not looks_like_challenge(normal)
    assert looks_like_challenge(b"<html><head><title>Just a moment...</title></head></html>")


def test_ollama_absent_uses_fallback(db):
    from backend.services import llm
    assert llm.status()["ok"] is False
    from backend.engines.m05_decision import extract_people
    people = extract_people("Ana Gómez, gerente de Marketing de Ejemplo SA, dijo que...", use_llm=True)
    assert isinstance(people, list)
