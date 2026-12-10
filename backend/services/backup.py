"""Backups locales con la API de backup en caliente de SQLite (consistente aun con WAL).
Retención: 14 diarios + 8 semanales. Los backups no salen del equipo."""
from __future__ import annotations

import gzip
import shutil
import sqlite3
from pathlib import Path

from backend.config import get_settings
from backend.models import utcnow


def run_backup() -> dict:
    s = get_settings()
    db_path = Path(s.db_url.replace("sqlite:///", ""))
    s.backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = utcnow().strftime("%Y%m%d-%H%M%S")
    tmp = s.backup_dir / f"wide_radar-{stamp}.db"
    src = sqlite3.connect(db_path)
    dst = sqlite3.connect(tmp)
    with dst:
        src.backup(dst)
    src.close()
    dst.close()
    gz = tmp.with_suffix(".db.gz")
    with open(tmp, "rb") as fi, gzip.open(gz, "wb", compresslevel=6) as fo:
        shutil.copyfileobj(fi, fo)
    tmp.unlink()
    removed = _retention(s.backup_dir)
    return {"archivo": str(gz), "bytes": gz.stat().st_size, "eliminados": removed}


def _retention(d: Path, daily: int = 14, weekly: int = 8) -> int:
    files = sorted(d.glob("wide_radar-*.db.gz"), reverse=True)
    keep = set(files[:daily])
    weeks = {}
    for f in files:
        wk = f.name[11:19]  # YYYYMMDD
        from datetime import datetime
        w = datetime.strptime(wk, "%Y%m%d").isocalendar()[:2]
        weeks.setdefault(w, f)
    keep |= set(list(weeks.values())[:weekly])
    n = 0
    for f in files:
        if f not in keep:
            f.unlink()
            n += 1
    return n
