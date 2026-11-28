"""FastAPI application factory for SkillDeck."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api.routes import build_router
from app.config import ConfigStore
from app.core.profiles import ProfileStore

WEB_DIR = Path(__file__).parent / "web"


def create_app(
    config_store: ConfigStore | None = None,
    profile_store: ProfileStore | None = None,
) -> FastAPI:
    cfg = config_store or ConfigStore()
    profiles = profile_store or ProfileStore(data_dir=cfg.data_dir)

    app = FastAPI(
        title="SkillDeck",
        description="Open-source AI Agent Skills & Token Budget Manager",
        version=__version__,
    )

    app.include_router(build_router(cfg, profiles))

    if WEB_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")

    @app.get("/")
    def serve_index() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html")

    return app
