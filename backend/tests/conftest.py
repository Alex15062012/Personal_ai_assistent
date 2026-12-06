"""Shared pytest fixtures.

Environment variables are set *before* any application module is imported so
that ``app.config.Settings`` validates successfully with test-safe values.
"""

import os

os.environ.setdefault("PROXY_API_KEY", "sk-test-dummy-key")
os.environ.setdefault(
    "AUTH_SECRET_KEY", "unit-test-secret-key-at-least-32-characters-long"
)
os.environ.setdefault(
    "SECRET_KEY", "unit-test-secret-key-at-least-32-characters-long"
)
os.environ.setdefault("AUTH_ENABLED", "true")
os.environ.setdefault("DEBUG", "false")

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine  # noqa: E402

from app.config import settings as app_settings  # noqa: E402
from app.database import get_db  # noqa: E402
from app.models.base import Base  # noqa: E402
# Import models so they register on Base.metadata.
from app.models import conversation, file, message  # noqa: E402,F401
from app.services.auth_service import auth_service  # noqa: E402


ADMIN_PASSWORD = "admin-test-password"


@pytest.fixture
def admin_password():
    return ADMIN_PASSWORD


@pytest.fixture(autouse=True)
def _isolate_uploads(tmp_path, monkeypatch):
    """Point uploads and auth state at a per-test temp directory."""
    uploads = tmp_path / "uploads"
    uploads.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(app_settings, "UPLOAD_DIR", uploads)

    # Point service singletons' cached upload dirs at the temp dir.
    from app.services.file_export import file_export
    from app.services.spreadsheet_processor import spreadsheet_processor
    from app.services.document_processor import document_processor
    from app.services.tool_manager import tool_manager

    monkeypatch.setattr(file_export, "upload_dir", uploads)
    monkeypatch.setattr(spreadsheet_processor, "upload_dir", uploads)
    monkeypatch.setattr(document_processor, "upload_dir", uploads)
    exports = uploads / "exports"
    exports.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(tool_manager, "_output_dir", exports)

    # main.py captures UPLOAD_DIR at import time — redirect it too.
    import app.main as app_main
    monkeypatch.setattr(app_main, "UPLOAD_DIR", uploads)

    # Admin credentials + isolated auth state file.
    monkeypatch.setattr(
        app_settings, "AUTH_ADMIN_PASSWORD_HASH",
        auth_service.hash_password(ADMIN_PASSWORD),
    )
    monkeypatch.setattr(auth_service, "_state_file", tmp_path / "auth_state.json")
    yield


@pytest_asyncio.fixture
async def db_engine():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def client(db_engine, monkeypatch):
    """HTTP client with the DB dependency overridden to in-memory SQLite."""
    from app.main import app
    import app.database as app_database
    import app.api.chat as chat_api

    session_factory = async_sessionmaker(
        db_engine, class_=AsyncSession, expire_on_commit=False
    )
    # Streaming persist uses this factory directly; keep it on the test DB.
    monkeypatch.setattr(app_database, "async_session_factory", session_factory)
    monkeypatch.setattr(chat_api, "async_session_factory", session_factory)

    async def _get_db_override():
        async with session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = _get_db_override
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def auth_token():
    return auth_service.create_access_token(
        data={"sub": 1, "username": "admin", "role": "admin"}
    )


@pytest_asyncio.fixture
async def auth_headers(auth_token):
    return {"Authorization": f"Bearer {auth_token}"}


# --- Sample file factories --- #

@pytest.fixture
def sample_xlsx(tmp_path):
    import pandas as pd

    path = tmp_path / "sample.xlsx"
    df = pd.DataFrame(
        {
            "product": ["A", "B", "C", "A"],
            "qty": [10, 20, 30, 10],
            "price": [1.5, 2.0, 3.0, 1.5],
        }
    )
    df.to_excel(path, index=False)
    return str(path)


@pytest.fixture
def sample_docx(tmp_path):
    from docx import Document

    path = tmp_path / "sample.docx"
    doc = Document()
    doc.add_heading("Title", level=1)
    doc.add_paragraph("First paragraph with content.")
    doc.add_paragraph("Second paragraph.")
    table = doc.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text = "H1"
    table.rows[0].cells[1].text = "H2"
    table.rows[1].cells[0].text = "v1"
    table.rows[1].cells[1].text = "v2"
    doc.save(str(path))
    return str(path)


@pytest.fixture
def sample_pdf(tmp_path):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    path = tmp_path / "sample.pdf"
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont("Helvetica", 12)
    c.drawString(72, 800, "Hello PDF extraction test")
    c.drawString(72, 780, "Line two with numbers 12345")
    c.save()
    return str(path)


@pytest.fixture
def sample_image(tmp_path):
    from PIL import Image

    path = tmp_path / "sample.png"
    img = Image.new("RGB", (120, 60), color=(30, 60, 90))
    img.save(path)
    return str(path)
