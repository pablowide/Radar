"""Punto de entrada: `python -m backend.main` (o scripts/start.ps1 en Windows)."""
from __future__ import annotations

import logging
import logging.handlers
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.config import ROOT, get_settings


def setup_logging():
    s = get_settings()
    s.log_dir.mkdir(parents=True, exist_ok=True)
    fh = logging.handlers.RotatingFileHandler(s.log_dir / "wide_radar.log", maxBytes=5_000_000, backupCount=5, encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(fh)
    root.addHandler(logging.StreamHandler())


def init_db():
    from alembic import command
    from alembic.config import Config
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "backend" / "migrations"))
    cfg.set_main_option("sqlalchemy.url", get_settings().db_url)
    command.upgrade(cfg, "head")


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    init_db()
    from backend.adapters.base import load_all
    from backend.scheduler import pipelines  # noqa: F401  (registra handlers)
    from backend.scheduler.jobs import Worker, recover_interrupted
    from backend.services.catalog import sync_catalog
    load_all()
    sync_catalog()
    n = recover_interrupted()
    if n:
        logging.getLogger("wide_radar").info("Trabajos interrumpidos recuperados: %s", n)
    worker = Worker()
    worker.start()
    s = get_settings()
    from backend.scheduler import scheduler
    scheduler.ensure_schedules()  # las programaciones existen aunque el scheduler esté apagado
    if s.scheduler_enabled:
        scheduler.start()
    yield
    worker.stop()
    if s.scheduler_enabled:
        from backend.scheduler import scheduler
        scheduler.stop()


def create_app() -> FastAPI:
    app = FastAPI(title="Wide Radar", version="2.0.0", lifespan=lifespan, docs_url="/api/docs", redoc_url=None)
    from backend.api.export import router as export_router
    from backend.api.routes import api, public
    app.include_router(public)
    app.include_router(api)
    app.include_router(export_router)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        resp = await call_next(request)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                                                   "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
        if get_settings().public_mode:
            resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if request.url.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    dist = ROOT / "frontend" / "dist"
    if dist.exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            if path.startswith("api/"):
                return JSONResponse({"detail": "No encontrado"}, status_code=404)
            f = dist / path
            if path and f.is_file() and dist in f.resolve().parents:
                return FileResponse(f)
            return FileResponse(dist / "index.html")
    return app


app = create_app()


def main():
    import uvicorn
    s = get_settings()
    uvicorn.run("backend.main:app", host=s.host, port=s.port, log_level="info",
                proxy_headers=True, forwarded_allow_ips=s.forwarded_allow_ips)


if __name__ == "__main__":
    main()
