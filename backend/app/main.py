"""Web application. Start with: python -m uvicorn --factory app.main:create_app"""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import Engine

from app.api import attendance, referrals, students, system, users
from app.db import ROOT, make_engine
from app.models import Base
from app.security import LoginThrottle

HEADERS = {
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline';"
    " img-src 'self' blob: data:; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


def create_app(
    engine: Engine | None = None,
    model_path: Path = ROOT / "data" / "models.joblib",
    report_dir: Path = ROOT / "reports",
    frontend: Path = ROOT / "frontend" / "dist",
) -> FastAPI:
    app = FastAPI(title="ÖRİS", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.engine = engine or make_engine()
    app.state.model_path = model_path
    app.state.report_dir = report_dir
    app.state.throttle = LoginThrottle()
    Base.metadata.create_all(app.state.engine)

    @app.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers.update(HEADERS)
        if request.url.path.startswith("/api"):
            response.headers["Cache-Control"] = "no-store"
        elif not request.url.path.startswith("/assets/"):
            response.headers["Cache-Control"] = "no-cache"  # always ask for the newest page after an update
        return response

    for module in (students, referrals, attendance, system, users):
        app.include_router(module.router, prefix="/api")

    if frontend.is_dir():
        root = frontend.resolve()

        @app.get("/{path:path}")
        def page(path: str):
            """Built files by name; every other address belongs to the single page app."""
            if path.startswith("api/"):
                raise HTTPException(404, "Adres bulunamadı.")
            file = (root / path).resolve()
            inside = file.is_relative_to(root) and file.is_file()
            return FileResponse(file if inside else root / "index.html")

    return app
