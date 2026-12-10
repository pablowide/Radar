"""Registro abierto solo para el dominio de Wide, con verificación por email."""
import re

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(db, monkeypatch):
    monkeypatch.setenv("WR_SMTP_HOST", "smtp.test")
    monkeypatch.setenv("WR_SMTP_FROM", "radar@widecreative.ai")
    monkeypatch.setenv("WR_PUBLIC_URL", "https://radar.example")
    from backend import config
    config.get_settings.cache_clear()
    sent = []
    import backend.services.mailer as mailer
    monkeypatch.setattr(mailer, "send_mail", lambda to, subject, text: sent.append((to, subject, text)))
    from backend.security import auth
    auth._attempts.clear()
    from backend.main import create_app
    c = TestClient(create_app())
    c.sent = sent
    return c


def _token(text):
    return re.search(r"token=([\w\-\.]+)", text).group(1)


def test_other_domains_rejected(client):
    r = client.post("/api/auth/register", json={"email": "alguien@gmail.com", "password": "una-clave-larga"})
    assert r.status_code == 403
    r = client.post("/api/auth/register", json={"email": "x@widecreative.ai.evil.com", "password": "una-clave-larga"})
    assert r.status_code == 403
    assert not client.sent


def test_register_verify_login_flow(client):
    r = client.post("/api/auth/register", json={"email": "Ana@WideCreative.ai", "password": "una-clave-larga", "full_name": "Ana"})
    assert r.status_code == 200 and len(client.sent) == 1
    to, _, text = client.sent[0]
    assert to == "ana@widecreative.ai" and "https://radar.example/verificar?token=" in text
    # Sin verificar no entra
    assert client.post("/api/auth/login", json={"username": "ana@widecreative.ai", "password": "una-clave-larga"}).status_code == 403
    assert client.post("/api/auth/verify", json={"token": _token(text)}).status_code == 200
    r = client.post("/api/auth/login", json={"username": "ana@widecreative.ai", "password": "una-clave-larga"})
    assert r.status_code == 200
    me = client.get("/api/me").json()
    assert me["email"] == "ana@widecreative.ai" and me["role"] == "usuario"
    # Un usuario común no administra usuarios
    assert client.get("/api/users").status_code == 403


def test_reset_link_is_single_use_and_closes_sessions(client):
    client.post("/api/auth/register", json={"email": "beto@widecreative.ai", "password": "una-clave-larga"})
    client.post("/api/auth/verify", json={"token": _token(client.sent[-1][2])})
    client.post("/api/auth/login", json={"username": "beto@widecreative.ai", "password": "una-clave-larga"})
    assert client.get("/api/me").status_code == 200
    client.post("/api/auth/forgot", json={"email": "beto@widecreative.ai"})
    tok = _token(client.sent[-1][2])
    assert client.post("/api/auth/reset", json={"token": tok, "password": "otra-clave-larga"}).status_code == 200
    assert client.post("/api/auth/reset", json={"token": tok, "password": "tercera-clave-x"}).status_code == 400
    assert client.get("/api/me").status_code == 401  # la sesión anterior quedó cerrada
    assert client.post("/api/auth/login", json={"username": "beto@widecreative.ai", "password": "otra-clave-larga"}).status_code == 200


def test_forgot_does_not_reveal_accounts(client):
    r = client.post("/api/auth/forgot", json={"email": "nadie@widecreative.ai"})
    assert r.status_code == 200 and not client.sent


def test_setup_disabled_when_public(client, monkeypatch):
    monkeypatch.setenv("WR_PUBLIC_MODE", "true")
    from backend import config
    config.get_settings.cache_clear()
    assert client.post("/api/auth/setup", json={"username": "x", "password": "una-clave-larga"}).status_code == 403
