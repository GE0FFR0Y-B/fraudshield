"""Point d'entrée FastAPI de FraudShield."""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from app.api.router import api_router
from app.core.config import BACKEND_DIR, get_settings
from app.core.database import SessionLocal
from app.core.errors import install_error_handlers
from app.models import User
from app.services import alerts as alerts_svc
from app.services import bootstrap, seed

log = logging.getLogger("fraudshield")


def run_migrations() -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.upgrade(cfg, "head")


def startup_tasks() -> None:
    s = get_settings()
    if s.auto_migrate:
        run_migrations()
    db = SessionLocal()
    try:
        bootstrap.ensure_base(db)
        db.commit()
        if s.seed_demo_data and db.execute(select(User.id).limit(1)).first() is None:
            log.info("Données de démonstration : %s", seed.seed_all(db))
    finally:
        db.close()


async def _escalation_loop() -> None:
    while True:
        await asyncio.sleep(300)
        try:
            db = SessionLocal()
            try:
                n = alerts_svc.run_escalation(db)
                db.commit()
                if n:
                    log.info("%d alerte(s) escaladée(s)", n)
            finally:
                db.close()
        except Exception:
            log.exception("Échec de la boucle d'escalade")


def create_app(run_startup: bool = True) -> FastAPI:
    s = get_settings()
    logging.basicConfig(level=s.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        task = None
        if run_startup:
            startup_tasks()
            if s.enable_background_jobs:
                task = asyncio.create_task(_escalation_loop())
        yield
        if task:
            task.cancel()

    app = FastAPI(title="FraudShield API", version="1.0.0", lifespan=lifespan,
                  description="Plateforme d'aide à la détection des transactions suspectes. Un score élevé n'est pas une preuve de fraude.",
                  docs_url="/api/docs", redoc_url="/api/redoc", openapi_url="/api/openapi.json")
    install_error_handlers(app)
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_list, allow_credentials=False,
                       allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type", "Accept-Language"])

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        resp = await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        if request.url.path.startswith("/api/") and not request.url.path.startswith(("/api/docs", "/api/redoc")):
            resp.headers.setdefault("Cache-Control", "no-store")
        if s.is_production:
            resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return resp

    app.include_router(api_router)

    @app.get("/api/health", tags=["Supervision"])
    def health():
        return {"status": "ok", "version": "1.0.0"}

    dist = Path(s.frontend_dist)
    if dist.exists() and (dist / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def spa(full_path: str):
            if full_path.startswith("api/"):
                return JSONResponse({"error": {"code": "not_found", "message": "not_found"}}, status_code=404)
            target = (dist / full_path).resolve()
            if full_path and target.is_file() and dist.resolve() in target.parents:
                return FileResponse(target)
            return FileResponse(dist / "index.html")
    return app


app = create_app()
