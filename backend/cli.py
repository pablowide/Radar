"""Comandos de consola para el servidor.

  python -m backend.cli create-admin            # crea (o resetea) un administrador; pide email y contraseña
  python -m backend.cli backup                  # backup en caliente
  python -m backend.cli test-email destino@widecreative.ai
"""
from __future__ import annotations

import getpass
import json
import sys


def create_admin(argv):
    from backend.main import init_db
    from backend.db import session_scope
    from backend.models import User, utcnow
    from backend.security.auth import hash_password
    init_db()
    email = (argv[0] if argv else input("Email del administrador: ")).strip().lower()
    name = input("Nombre (opcional): ").strip() if sys.stdin.isatty() else ""
    pw = getpass.getpass("Contraseña (10+ caracteres): ")
    if pw != getpass.getpass("Repetir contraseña: "):
        sys.exit("Las contraseñas no coinciden")
    h = hash_password(pw)
    with session_scope() as db:
        u = db.query(User).filter((User.email == email) | (User.username == email)).first()
        if u:
            u.password_hash, u.role, u.active, u.email_verified, u.password_changed_at = h, "admin", True, True, utcnow()
            print(f"Administrador actualizado: {email}")
        else:
            db.add(User(username=email, email=email, full_name=name or None, password_hash=h, role="admin",
                        active=True, email_verified=True))
            print(f"Administrador creado: {email}")


def backup(_):
    from backend.services.backup import run_backup
    print(json.dumps(run_backup(), ensure_ascii=False))


def test_email(argv):
    from backend.services.mailer import send_mail
    send_mail(argv[0], "Prueba de Wide Radar", "Si te llegó este mensaje, el envío de emails funciona.")
    print("Enviado")


COMMANDS = {"create-admin": create_admin, "backup": backup, "test-email": test_email}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        sys.exit(__doc__)
    COMMANDS[sys.argv[1]](sys.argv[2:])
