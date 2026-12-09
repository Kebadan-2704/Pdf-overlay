import logging
import mimetypes
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.logging_config import configure_logging
from app.db.base import Base
from app.db.session import engine
import app.models  # noqa: F401

# Windows registry can miss or misclassify .mjs/.svg/.woff2 MIME types; register explicitly
# so Edge WebView2 / browsers execute static PDF.js modules cleanly under X-Content-Type-Options: nosniff.
mimetypes.add_type("application/javascript", ".mjs")
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("font/woff2", ".woff2")

logger = logging.getLogger(__name__)

_API_CSP = "default-src 'self'; frame-ancestors 'none'; base-uri 'self'"
_DESKTOP_UI_CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "font-src 'self' data:; "
    "worker-src 'self' blob:; "
    "connect-src 'self'; "
    "frame-ancestors 'none'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'self'"
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        settings = get_settings()
        is_ui_route = (
            settings.frontend_dist_path is not None
            and not request.url.path.startswith(settings.API_V1_PREFIX)
        )
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        response.headers.setdefault(
            "Content-Security-Policy",
            _DESKTOP_UI_CSP if is_ui_route else _API_CSP,
        )
        return response


def _resolve_static_frontend_file(dist_dir: Path, raw_path: str) -> Optional[tuple[Path, int]]:
    clean = raw_path.strip("/")
    if not clean:
        idx = dist_dir / "index.html"
        return (idx, 200) if idx.is_file() else None

    for rel in (clean, f"{clean}.html", f"{clean}/index.html"):
        candidate = (dist_dir / rel).resolve()
        if candidate.is_relative_to(dist_dir) and candidate.is_file():
            return (candidate, 200)

    if clean.startswith("editor/"):
        fallback_editor = (dist_dir / "editor" / "view.html").resolve()
        if fallback_editor.is_relative_to(dist_dir) and fallback_editor.is_file():
            return (fallback_editor, 200)

    not_found = (dist_dir / "404.html").resolve()
    if not_found.is_relative_to(dist_dir) and not_found.is_file():
        return (not_found, 404)
    return None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    configure_logging(settings.DEBUG)
    settings.validate_production_secrets()
    settings.ensure_storage_dirs()
    # In production rely on Alembic migrations; in dev/test ensure schema exists
    if settings.APP_ENV.lower() != "production":
        Base.metadata.create_all(bind=engine)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    is_prod = settings.APP_ENV.lower() == "production"
    frontend_dist = settings.frontend_dist_path
    app = FastAPI(
        title=settings.APP_NAME,
        version="1.0.0",
        description="Open-Source Document Composition & Automation Platform",
        docs_url=None if is_prod else "/docs",
        redoc_url=None if is_prod else "/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_origin_regex=settings.CORS_ORIGIN_REGEX or None,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Accept", "Range", "Cache-Control"],
        expose_headers=["Content-Disposition", "Content-Length", "Accept-Ranges", "Content-Range"],
    )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server error: %s", exc.__class__.__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An unexpected internal processing error occurred."},
        )

    app.include_router(api_router, prefix=settings.API_V1_PREFIX)

    if frontend_dist is None:

        @app.get("/", include_in_schema=False)
        def root_status() -> dict[str, str]:
            return {
                "service": settings.APP_NAME,
                "status": "ok",
                "health": f"{settings.API_V1_PREFIX}/system/health",
            }

    else:

        def _serve_frontend_asset(path: str) -> FileResponse:
            resolved = _resolve_static_frontend_file(frontend_dist, path)
            if not resolved:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
            file_path, code = resolved
            media_type, _ = mimetypes.guess_type(str(file_path))
            headers = (
                {"Cache-Control": "public, max-age=31536000, immutable"}
                if path.startswith("_next/static/")
                else {"Cache-Control": "no-cache"}
                if file_path.suffix.lower() == ".html"
                else {}
            )
            return FileResponse(
                file_path,
                status_code=code,
                media_type=media_type or "application/octet-stream",
                headers=headers,
            )

        @app.get("/", include_in_schema=False)
        def desktop_home() -> FileResponse:
            return _serve_frontend_asset("")

        @app.get("/{full_path:path}", include_in_schema=False)
        def desktop_static_pages(full_path: str) -> FileResponse:
            api_prefix = settings.API_V1_PREFIX.lstrip("/")
            if full_path == api_prefix or full_path.startswith(f"{api_prefix}/"):
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
            return _serve_frontend_asset(full_path)

    return app


app = create_app()
