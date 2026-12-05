import io
import os
import sys
from pathlib import Path

import pytest
from docx import Document as DocxDocument
from docx.shared import Inches
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="session", autouse=True)
def configure_test_env(tmp_path_factory):
    storage_dir = tmp_path_factory.mktemp("test_storage")
    db_file = storage_dir / "test_letterhead.db"
    os.environ["DATABASE_URL"] = f"sqlite+pysqlite:///{db_file.as_posix()}"
    os.environ["STORAGE_ROOT"] = str(storage_dir)
    os.environ["DOWNLOAD_SIGNING_SECRET"] = "test-download-signing-secret-only"
    os.environ["CELERY_TASK_ALWAYS_EAGER"] = "true"
    os.environ["REDIS_URL"] = ""

    from app.core.config import get_settings

    get_settings.cache_clear()
    settings = get_settings()
    settings.ensure_storage_dirs()
    return settings


@pytest.fixture(scope="session")
def ensure_docx_fixture() -> Path:
    """Create and retain a purely synthetic multi-page DOCX fixture for CI & local tests."""
    target = FIXTURES_DIR / "sample_multipage_agreement.docx"
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    doc = DocxDocument()
    doc.add_heading("ENTERPRISE SERVICE & REMITTANCE SCHEDULE", level=1)
    for i in range(6):
        doc.add_paragraph(
            f"Section {i + 1}. Northstar Consulting LLC authorizes automated document "
            "composition, archival storage, and quarterly milestone reconciliation across "
            "all continuation schedules."
        )

    img = Image.new("RGB", (340, 80), color=(239, 246, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle([2, 2, 337, 77], outline=(37, 99, 235), width=3)
    draw.text((20, 30), "Authorized Synthetic Seal", fill=(15, 23, 42))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    doc.add_picture(buf, width=Inches(2.8))

    table = doc.add_table(rows=1, cols=4)
    table.style = "Table Grid"
    hdr = table.rows[0].cells
    hdr[0].text = "Sr No"
    hdr[1].text = "Milestone Description"
    hdr[2].text = "Quarter"
    hdr[3].text = "Amount (USD)"
    for idx in range(1, 32):
        row = table.add_row().cells
        row[0].text = str(idx)
        row[1].text = f"Consulting & compliance deliverable #{idx} with multi-line verification text"
        row[2].text = "Q4 2026"
        row[3].text = f"{200 + idx * 15}.00"

    doc.add_paragraph("")
    doc.add_paragraph("Thanking you,")
    doc.add_paragraph("For Northstar Consulting LLC")
    doc.add_paragraph("Signature: ________________________")
    doc.add_paragraph("Name: Alex Rivera")
    doc.add_paragraph("Date: 07/12/2026")
    doc.save(str(target))
    return target


@pytest.fixture()
def client():
    from app.db.base import Base
    from app.db.session import engine
    from app.main import create_app

    Base.metadata.create_all(bind=engine)
    app = create_app()
    with TestClient(app) as tc:
        yield tc
