"""Motor SQLite con WAL, claves foráneas y FTS5."""
from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.config import get_settings


class Base(DeclarativeBase):
    pass


_engine = None
_SessionLocal: sessionmaker | None = None


def _on_connect(dbapi_conn, _):
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA foreign_keys=ON")
    cur.execute("PRAGMA synchronous=NORMAL")
    cur.execute("PRAGMA busy_timeout=15000")
    cur.close()


def get_engine():
    global _engine, _SessionLocal
    if _engine is None:
        url = get_settings().db_url
        _engine = create_engine(url, connect_args={"check_same_thread": False, "timeout": 30})
        if url.startswith("sqlite"):
            event.listen(_engine, "connect", _on_connect)
        _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def reset_engine():
    """Usado por los tests para apuntar a otra base."""
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionLocal = None


@contextmanager
def session_scope() -> Iterator[Session]:
    get_engine()
    assert _SessionLocal is not None
    s = _SessionLocal()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


def get_db() -> Iterator[Session]:
    """Dependencia de FastAPI."""
    with session_scope() as s:
        yield s


FTS_DDL = [
    # Índices de texto completo (contenido externo -> tablas de origen)
    """CREATE VIRTUAL TABLE IF NOT EXISTS companies_fts USING fts5(
        name, legal_name, industry, description, country, content='companies', content_rowid='id',
        tokenize='unicode61 remove_diacritics 2')""",
    """CREATE TRIGGER IF NOT EXISTS companies_ai AFTER INSERT ON companies BEGIN
        INSERT INTO companies_fts(rowid,name,legal_name,industry,description,country)
        VALUES (new.id,new.name,new.legal_name,new.industry,new.description,new.country); END""",
    """CREATE TRIGGER IF NOT EXISTS companies_ad AFTER DELETE ON companies BEGIN
        INSERT INTO companies_fts(companies_fts,rowid,name,legal_name,industry,description,country)
        VALUES ('delete',old.id,old.name,old.legal_name,old.industry,old.description,old.country); END""",
    """CREATE TRIGGER IF NOT EXISTS companies_au AFTER UPDATE ON companies BEGIN
        INSERT INTO companies_fts(companies_fts,rowid,name,legal_name,industry,description,country)
        VALUES ('delete',old.id,old.name,old.legal_name,old.industry,old.description,old.country);
        INSERT INTO companies_fts(rowid,name,legal_name,industry,description,country)
        VALUES (new.id,new.name,new.legal_name,new.industry,new.description,new.country); END""",
    """CREATE VIRTUAL TABLE IF NOT EXISTS opportunities_fts USING fts5(
        title, description, buyer, content='opportunities', content_rowid='id',
        tokenize='unicode61 remove_diacritics 2')""",
    """CREATE TRIGGER IF NOT EXISTS opportunities_ai AFTER INSERT ON opportunities BEGIN
        INSERT INTO opportunities_fts(rowid,title,description,buyer)
        VALUES (new.id,new.title,new.description,new.buyer); END""",
    """CREATE TRIGGER IF NOT EXISTS opportunities_ad AFTER DELETE ON opportunities BEGIN
        INSERT INTO opportunities_fts(opportunities_fts,rowid,title,description,buyer)
        VALUES ('delete',old.id,old.title,old.description,old.buyer); END""",
    """CREATE TRIGGER IF NOT EXISTS opportunities_au AFTER UPDATE ON opportunities BEGIN
        INSERT INTO opportunities_fts(opportunities_fts,rowid,title,description,buyer)
        VALUES ('delete',old.id,old.title,old.description,old.buyer);
        INSERT INTO opportunities_fts(rowid,title,description,buyer)
        VALUES (new.id,new.title,new.description,new.buyer); END""",
]


def create_fts(conn) -> None:
    for stmt in FTS_DDL:
        conn.execute(text(stmt))
