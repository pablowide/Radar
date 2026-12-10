"""Autenticación local: contraseñas con Argon2id, sesión en cookie HttpOnly firmada (JWT HS256).

- La clave secreta se genera al primer arranque y se guarda en data/.secret (fuera del repo).
- Límite de intentos de login por IP (bloqueo temporal).
- Por defecto el servidor solo escucha en 127.0.0.1.
"""
from __future__ import annotations

import secrets
import time
from datetime import timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Request

from backend.config import get_settings
from backend.db import session_scope
from backend.models import User, utcnow

ph = PasswordHasher()
COOKIE = "wr_session"
_attempts: dict[str, list[float]] = {}


def secret_key() -> str:
    s = get_settings()
    if s.secret_key:
        return s.secret_key
    p = s.data_dir / ".secret"
    s.data_dir.mkdir(parents=True, exist_ok=True)
    if not p.exists():
        p.write_text(secrets.token_urlsafe(48))
        try:
            p.chmod(0o600)
        except OSError:
            pass
    return p.read_text().strip()


def hash_password(pw: str) -> str:
    if len(pw) < 10:
        raise ValueError("La contraseña debe tener al menos 10 caracteres")
    return ph.hash(pw)


def create_user(username: str, password: str, role: str = "admin") -> None:
    with session_scope() as db:
        if db.query(User).filter_by(username=username).first():
            raise ValueError("El usuario ya existe")
        db.add(User(username=username, password_hash=hash_password(password), role=role))


def has_users() -> bool:
    with session_scope() as db:
        return db.query(User).count() > 0


def check_rate(ip: str):
    now = time.time()
    lst = [t for t in _attempts.get(ip, []) if now - t < 900]
    _attempts[ip] = lst
    if len(lst) >= 8:
        raise HTTPException(429, "Demasiados intentos. Esperá 15 minutos.")


def authenticate(username: str, password: str, ip: str) -> str:
    check_rate(ip)
    with session_scope() as db:
        u = db.query(User).filter_by(username=username, active=True).first()
        try:
            if not u:
                raise VerifyMismatchError
            ph.verify(u.password_hash, password)
        except VerifyMismatchError:
            _attempts.setdefault(ip, []).append(time.time())
            raise HTTPException(401, "Usuario o contraseña incorrectos")
        if ph.check_needs_rehash(u.password_hash):
            u.password_hash = ph.hash(password)
        u.last_login_at = utcnow()
        role = u.role
    exp = utcnow() + timedelta(hours=get_settings().session_hours)
    return jwt.encode({"sub": username, "role": role, "exp": exp}, secret_key(), algorithm="HS256")


def current_user(request: Request) -> dict:
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "No autenticado")
    try:
        data = jwt.decode(token, secret_key(), algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Sesión inválida o vencida")
    return {"username": data["sub"], "role": data.get("role", "admin")}


def require_admin(user: dict = Depends(current_user)) -> dict:
    if user["role"] != "admin":
        raise HTTPException(403, "Requiere rol administrador")
    return user
