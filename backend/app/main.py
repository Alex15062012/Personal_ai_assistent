"""FastAPI application entry point with authentication."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import auth, chat, conversations, files, messages, settings
from app.config import settings as app_settings
from app.utils.auth import require_auth, require_auth_for_download

logger = logging.getLogger(__name__)


def _ensure_conversation_branch_columns(sync_conn) -> None:
    """Add branch/memory columns on existing SQLite/Postgres installs."""
    from sqlalchemy import inspect, text

    inspector = inspect(sync_conn)
    if "conversations" not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns("conversations")}
    statements: list[str] = []
    if "parent_id" not in existing:
        statements.append(
            "ALTER TABLE conversations ADD COLUMN parent_id INTEGER "
            "REFERENCES conversations(id) ON DELETE SET NULL"
        )
    if "context_summary" not in existing:
        statements.append("ALTER TABLE conversations ADD COLUMN context_summary TEXT")
    for statement in statements:
        sync_conn.execute(text(statement))


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan — startup and shutdown events."""
    logger.info("AI Assistant starting up...")
    logger.info(f"Model: {app_settings.AI_MODEL}")
    logger.info(f"ProxyAPI URL: {app_settings.PROXY_API_BASE_URL}")
    logger.info(f"Authentication: {'enabled' if app_settings.AUTH_ENABLED else 'disabled'}")
    logger.info(f"Database: {app_settings.DATABASE_URL.split('@')[-1] if '@' in app_settings.DATABASE_URL else 'configured'}")

    # Create upload directory if it doesn't exist
    app_settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    # Ensure tables exist. For local/SQLite this bootstraps the schema without
    # requiring Alembic; on Postgres it's a no-op when migrations already ran.
    from app.database import engine
    from app.models import Base

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_ensure_conversation_branch_columns)
    logger.info("Database tables ensured.")

    yield

    logger.info("AI Assistant shutting down...")


app = FastAPI(
    title="AI Assistant",
    description="Universal AI Assistant with Web Interface",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=app_settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- Auth protection for API routes ---
# NOTE: pass the dependency callable itself (require_auth) so FastAPI resolves
# its own sub-dependencies (the Bearer credentials). Calling require_auth()
# manually here would break dependency injection.

# Auth endpoints (no auth required). Mounted under /api to match the rest of
# the API and the frontend's /api/auth/* calls.
app.include_router(auth.router, prefix="/api")

# Protected API routes
app.include_router(
    conversations.router,
    prefix="/api/conversations",
    tags=["conversations"],
    dependencies=[Depends(require_auth)],
)
app.include_router(
    messages.router,
    prefix="/api/messages",
    tags=["messages"],
    dependencies=[Depends(require_auth)],
)
app.include_router(
    files.router,
    prefix="/api/files",
    tags=["files"],
    dependencies=[Depends(require_auth)],
)
app.include_router(
    chat.router,
    prefix="/api/chat",
    tags=["chat"],
    dependencies=[Depends(require_auth)],
)
app.include_router(
    settings.router,
    prefix="/api/settings",
    tags=["settings"],
    dependencies=[Depends(require_auth)],
)


@app.get("/api/health")
async def health_check():
    """Public health check endpoint (no auth required)."""
    return {
        "status": "ok",
        "model": app_settings.AI_MODEL,
        "proxy_api_url": app_settings.PROXY_API_BASE_URL,
    }


# --- Protected file serving ---

UPLOAD_DIR = Path(app_settings.UPLOAD_DIR)


@app.get("/uploads/{filename}")
async def serve_uploaded_file(
    filename: str,
    _user: dict = Depends(require_auth_for_download),
):
    """Serve uploaded files.

    Requires authentication via either a Bearer header or a ``?token=`` query
    parameter (so browser download links work). Path traversal is blocked by
    resolving the path and confirming it stays inside the uploads directory.
    """
    # Security: prevent path traversal before touching the filesystem.
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=404, detail="File not found")

    file_path = (UPLOAD_DIR / filename).resolve()
    uploads_root = UPLOAD_DIR.resolve()
    if uploads_root not in file_path.parents or not file_path.is_file():
        raise HTTPException(status_code=404, detail="File not found")

    return FileResponse(
        str(file_path),
        filename=filename,
        media_type="application/octet-stream",
    )
