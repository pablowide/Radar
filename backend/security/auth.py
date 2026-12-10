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


def create_user(username: str, password: str, role: str = "admin", email: str | None = None,
                full_name: str | None = None) -> None:
    with session_scope() as db:
        if db.query(User).filter((User.username == username) | ((User.email == email) if email else False)).first():
            raise ValueError("El usuario ya existe")
        db.add(User(username=username, password_hash=hash_password(password), role=role, email=email,
                    full_name=full_name, email_verified=bool(email), active=True))


def has_users() -> bool:
    with session_scope() as db:
        return db.query(User).count() > 0


def check_rate(ip: str):
    now = time.time()
    lst = [t for t in _attempts.get(ip, []) if now - t < 900]
    _attempts[ip] = lst
    if len(lst) >= 8:
        raise HTTPException(429, "Demasiados intentos. Esperá 15 minutos.")


def _hit(key: str, limit: int, window: int = 900):
    now = time.time()
    lst = [x for x in _attempts.get(key, []) if now - x < window]
    if len(lst) >= limit:
        _attempts[key] = lst
        raise HTTPException(429, "Demasiados intentos. Esperá 15 minutos.")
    lst.append(now)
    _attempts[key] = lst


def _pwc(u: User) -> int:
    return int((u.password_changed_at or u.created_at or utcnow()).timestamp() * 1_000_000)


def make_token(purpose: str, user: User, hours: float) -> str:
    exp = utcnow() + timedelta(hours=hours)
    return jwt.encode({"sub": str(user.id), "p": purpose, "pwc": _pwc(user), "exp": exp}, secret_key(), algorithm="HS256")


def read_token(token: str, purpose: str):
    """Devuelve el usuario si el token es válido para ese propósito. Un cambio de contraseña invalida
    los tokens emitidos antes (enlaces de un solo uso y cierre de sesiones)."""
    try:
        data = jwt.decode(token, secret_key(), algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    if data.get("p") != purpose:
        return None
    with session_scope() as db:
        u = db.get(User, int(data["sub"]))
        if not u or data.get("pwc") != _pwc(u):
            return None
        db.expunge(u)
        return u


def authenticate(username: str, password: str, ip: str) -> str:
    check_rate(ip)
    login = (username or "").strip().lower()
    with session_scope() as db:
        u = db.query(User).filter((User.username == username) | (User.email == login)).first()
        try:
            if not u:
                raise VerifyMismatchError
            ph.verify(u.password_hash, password)
        except VerifyMismatchError:
            _attempts.setdefault(ip, []).append(time.time())
            raise HTTPException(401, "Usuario o contraseña incorrectos")
        if u.email and not u.email_verified:
            raise HTTPException(403, "Confirmá tu email con el enlace que te enviamos antes de entrar.")
        if not u.active:
            raise HTTPException(403, "Tu cuenta está pendiente de aprobación de un administrador.")
        if ph.check_needs_rehash(u.password_hash):
            u.password_hash = ph.hash(password)
        u.last_login_at = utcnow()
        return make_token("session", u, get_settings().session_hours)


def current_user(request: Request) -> dict:
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "No autenticado")
    u = read_token(token, "session")
    if not u or not u.active:
        raise HTTPException(401, "Sesión inválida o vencida")
    return {"username": u.username, "role": u.role, "email": u.email, "name": u.full_name, "id": u.id}


# ----------------------------------------------------------------------------- registro con dominio permitido
def normalize_email(email: str) -> str:
    from email_validator import EmailNotValidError, validate_email
    try:
        v = validate_email((email or "").strip(), check_deliverability=False)
    except EmailNotValidError:
        raise HTTPException(400, "Email inválido")
    addr = v.normalized.lower()
    domain = addr.rsplit("@", 1)[1]
    allowed = get_settings().email_domains
    if domain not in allowed:
        raise HTTPException(403, "Solo se pueden registrar cuentas con email @" + " o @".join(allowed))
    return addr


def _link(path: str, token: str) -> str:
    base = (get_settings().public_url or "http://127.0.0.1:8765").rstrip("/")
    return f"{base}{path}?token={token}"


def register(email: str, password: str, full_name: str | None, ip: str) -> str:
    """Crea la cuenta (rol usuario) y envía el enlace de verificación. Con SMTP sin configurar,
    la cuenta queda pendiente de aprobación de un administrador. Respuesta genérica: no revela
    si el email ya estaba registrado."""
    from backend.services.mailer import MailNotConfigured, send_mail
    s = get_settings()
    if not s.registration_enabled:
        raise HTTPException(403, "El registro está desactivado. Pedile acceso a un administrador.")
    _hit("reg:" + ip, 6)
    addr = normalize_email(email)
    pw_hash = hash_password(password) if password else None
    if not pw_hash:
        raise HTTPException(400, "Falta la contraseña")
    with session_scope() as db:
        u = db.query(User).filter((User.email == addr) | (User.username == addr)).first()
        if u and u.email_verified:
            return "ok"  # ya existe: misma respuesta, sin revelar nada
        if not u:
            u = User(username=addr, email=addr, password_hash=pw_hash, role="usuario",
                     full_name=(full_name or "").strip()[:200] or None, active=s.smtp_ready, email_verified=False)
            db.add(u)
        else:
            u.password_hash, u.password_changed_at = pw_hash, utcnow()
        db.flush()
        token = make_token("verify", u, 48)
    if not s.smtp_ready:
        return "pendiente_aprobacion"
    try:
        send_mail(addr, "Confirmá tu cuenta de Wide Radar",
                  f"Hola,\n\nPara activar tu cuenta de Wide Radar abrí este enlace (vence en 48 horas):\n\n"
                  f"{_link('/verificar', token)}\n\nSi no pediste esta cuenta, ignorá este mensaje.\n")
    except (MailNotConfigured, OSError) as e:
        import logging
        logging.getLogger("wide_radar").error("No se pudo enviar la verificación: %s", e)
        raise HTTPException(502, "No se pudo enviar el email de verificación. Avisale a un administrador.")
    return "ok"


def verify_email(token: str) -> bool:
    u = read_token(token, "verify")
    if not u:
        return False
    with session_scope() as db:
        x = db.get(User, u.id)
        x.email_verified = True
    return True


def forgot_password(email: str, ip: str) -> None:
    from backend.services.mailer import send_mail
    _hit("fp:" + ip, 5)
    addr = (email or "").strip().lower()
    with session_scope() as db:
        u = db.query(User).filter_by(email=addr).first()
        if not u or not u.active:
            return
        token = make_token("reset", u, 1)
    if get_settings().smtp_ready:
        send_mail(addr, "Restablecer contraseña de Wide Radar",
                  f"Para elegir una contraseña nueva abrí este enlace (vence en 1 hora, sirve una sola vez):\n\n"
                  f"{_link('/restablecer', token)}\n\nSi no lo pediste, ignorá este mensaje.\n")


def reset_password(token: str, password: str) -> None:
    u = read_token(token, "reset")
    if not u:
        raise HTTPException(400, "El enlace venció o ya se usó. Pedí uno nuevo.")
    with session_scope() as db:
        x = db.get(User, u.id)
        x.password_hash = hash_password(password)
        x.password_changed_at = utcnow()
        x.email_verified = True  # el enlace llegó a su casilla


def require_admin(user: dict = Depends(current_user)) -> dict:
    if user["role"] != "admin":
        raise HTTPException(403, "Requiere rol administrador")
    return user
