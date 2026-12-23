from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.api import auth_routes, batch_routes, catalog_routes, media_routes, reel_routes
from app.core.auth import seed_demo_brands
from app.core.database import Database, db as default_db, utc_now

STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app(database: Database | None = None) -> FastAPI:
    active_db = database or default_db

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        seed_demo_brands(active_db)
        yield

    app = FastAPI(title="Catalog to Reels Autopilot", version="1.0.0", lifespan=lifespan)
    app.state.db = active_db
    seed_demo_brands(active_db)

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", response_class=HTMLResponse)
    def index():
        return HTMLResponse((STATIC_DIR / "index.html").read_text(encoding="utf-8"))

    @app.get("/api/health")
    def health():
        return {"status": "ok", "time": utc_now()}

    for mod in (auth_routes, catalog_routes, batch_routes, reel_routes, media_routes):
        app.include_router(mod.router)
    return app


app = create_app()
