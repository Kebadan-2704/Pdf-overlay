import io
import zipfile

import pymupdf

from app.core.security import create_signed_download_token, verify_signed_download_token


def _make_synthetic_pdf_bytes(pages: int = 2, label: str = "Synthetic") -> bytes:
    doc = pymupdf.open()
    for i in range(pages):
        p = doc.new_page(width=595.28, height=841.89)
        p.draw_rect(pymupdf.Rect(0, 0, 595.28, 70), color=None, fill=(0.1, 0.35, 0.85))
        p.insert_text((42, 42), f"{label} Page {i + 1}", fontsize=14, fontname="helv", color=(1, 1, 1))
        p.insert_text((42, 160), f"Body content line on page {i + 1}", fontsize=11, fontname="helv")
    raw = doc.tobytes(garbage=4, deflate=True)
    doc.close()
    return raw


def test_full_tool_api_workflow_and_security(client, ensure_docx_fixture):
    # 1. System health includes security headers, exposes zero customer/auth routes or host path leaks
    health = client.get("/api/v1/system/health")
    assert health.status_code == 200
    assert health.json()["database_connected"] is True
    assert "libreoffice_path" not in health.json()
    assert "auth_mode" not in health.json()
    assert health.headers.get("x-content-type-options") == "nosniff"
    assert health.headers.get("x-frame-options") == "DENY"

    # Legacy auth endpoints are absent
    assert client.get("/api/v1/auth/me").status_code == 404
    assert client.post("/api/v1/auth/login", json={}).status_code == 404
    assert client.post("/api/v1/auth/register", json={}).status_code == 404

    # 2. Tool workspace defaults settings (no customer profile fields)
    ws_get = client.get("/api/v1/workspace/settings")
    assert ws_get.status_code == 200
    assert "email" not in ws_get.json()
    assert "name" not in ws_get.json()

    ws_patch = client.patch(
        "/api/v1/workspace/settings",
        json={
            "default_page_size": "Letter",
            "default_margins_json": {"top": 110, "bottom": 90, "left": 48, "right": 48},
        },
    )
    assert ws_patch.status_code == 200
    assert ws_patch.json()["default_page_size"] == "Letter"
    assert ws_patch.json()["default_margins_json"]["top"] == 110

    # 3. Upload synthetic letterhead template
    lh_bytes = _make_synthetic_pdf_bytes(pages=1, label="SYNTHETIC CORP")
    tpl_res = client.post(
        "/api/v1/templates",
        files={"file": ("synthetic_lh.pdf", lh_bytes, "application/pdf")},
        data={"name": "Synthetic Official", "is_default": "true"},
    )
    assert tpl_res.status_code == 201
    tpl_id = tpl_res.json()["id"]

    dup_res = client.post(
        f"/api/v1/templates/{tpl_id}/duplicate",
        json={"name": "Synthetic Copy"},
    )
    assert dup_res.status_code == 201
    dup_id = dup_res.json()["id"]

    patch_tpl = client.patch(
        f"/api/v1/templates/{dup_id}",
        json={"name": "Synthetic Renamed"},
    )
    assert patch_tpl.status_code == 200
    assert patch_tpl.json()["name"] == "Synthetic Renamed"

    # Tampered workspace uid on signed download URL is rejected
    bad_tok, _ = create_signed_download_token("template_pdf", tpl_id, "other-workspace-id")
    assert client.get(f"/api/v1/downloads/{bad_tok}").status_code == 403

    # 4. Upload synthetic 4-page PDF & compose directly with no login
    pdf_bytes = _make_synthetic_pdf_bytes(pages=4, label="Proposal")
    doc_res = client.post(
        "/api/v1/documents/upload",
        files={"file": ("proposal.pdf", pdf_bytes, "application/pdf")},
        data={"template_id": tpl_id, "processing_mode": "pdf_overlay"},
    )
    assert doc_res.status_code == 201
    assert doc_res.json()["page_count"] == 4

    job_res = client.post(
        "/api/v1/jobs",
        json={"document_id": doc_res.json()["id"], "processing_mode": "pdf_overlay"},
    )
    assert job_res.status_code == 201
    job = job_res.json()
    job_id = job["id"]
    assert job["status"] == "COMPLETED"
    assert job["page_count"] == 4

    # Safe page numbering format handling
    upd_res = client.patch(
        f"/api/v1/jobs/{job_id}/settings?reprocess=true",
        json={"page_numbering_enabled": True, "page_numbering_format": "{page}/{total}"},
    )
    assert upd_res.status_code == 200
    dl_url = upd_res.json()["download_url"]
    dl_resp = client.get(dl_url)
    assert dl_resp.status_code == 200
    assert dl_resp.content.startswith(b"%PDF-")

    assert client.get(f"{dl_url}tampered").status_code == 401

    # Demo workspace seeder runs without auth and completes PDF sample immediately
    demo_res = client.post("/api/v1/jobs/demo")
    assert demo_res.status_code == 201
    demo_payload = demo_res.json()
    assert demo_payload["template"]["name"] == "Northstar Sample Letterhead"
    assert demo_payload["jobs"][0]["status"] == "COMPLETED"

    dash = client.get("/api/v1/jobs/dashboard")
    assert dash.status_code == 200
    assert dash.json()["completed_jobs_count"] >= 2

    # Clean delete & temporary workspace check
    assert client.delete(f"/api/v1/jobs/{job_id}").status_code == 204
    assert client.delete(f"/api/v1/templates/{dup_id}").status_code == 204

    from app.core.config import get_settings

    assert list(get_settings().temporary_dir.iterdir()) == []


def test_invalid_and_malicious_upload_security(client):
    # 1. Spoofed PDF rejected
    assert (
        client.post(
            "/api/v1/documents/upload",
            files={"file": ("spoof.pdf", b"Not a PDF", "application/pdf")},
        ).status_code
        == 400
    )

    # 2. Hex-obfuscated /J#53 (/JS) & >2000 xref PDF rejected
    big_doc = pymupdf.open()
    p = big_doc.new_page()
    p.insert_text((72, 72), "Pad")
    for _ in range(2050):
        x = big_doc.get_new_xref()
        big_doc.update_object(x, "<< /Type /NullObj >>")
    js_xref = big_doc.get_new_xref()
    big_doc.update_object(js_xref, "<< /S /J#53 /JS (app.alert(1)) >>")
    big_doc.xref_set_key(big_doc.pdf_catalog(), "OpenAction", f"{js_xref} 0 R")
    obf_bytes = big_doc.tobytes()
    big_doc.close()
    assert (
        client.post(
            "/api/v1/documents/upload",
            files={"file": ("obfuscated_high_xref.pdf", obf_bytes, "application/pdf")},
        ).status_code
        == 400
    )

    # 3. Password-protected PDF rejected
    enc_doc = pymupdf.open()
    enc_doc.new_page().insert_text((72, 72), "Secret")
    enc_bytes = enc_doc.tobytes(
        encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw="user"
    )
    enc_doc.close()
    enc_res = client.post(
        "/api/v1/documents/upload",
        files={"file": ("locked.pdf", enc_bytes, "application/pdf")},
    )
    assert enc_res.status_code == 400
    assert "password" in enc_res.json()["detail"].lower()

    # 4. Macro DOCX rejected
    macro_buf = io.BytesIO()
    with zipfile.ZipFile(macro_buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", "<w:document/>")
        zf.writestr("word/vbaProject.bin", b"macro-payload")
    assert (
        client.post(
            "/api/v1/documents/upload",
            files={
                "file": (
                    "macro.docx",
                    macro_buf.getvalue(),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        ).status_code
        == 400
    )

    # 5. Binary TXT rejected & expired download token rejected
    assert (
        client.post(
            "/api/v1/documents/upload",
            files={"file": ("binary.txt", b"MZ\x90\x00\x03", "text/plain")},
        ).status_code
        == 400
    )
    tok, _ = create_signed_download_token("job_output", "fake-id", "tool-workspace", ttl_seconds=-10)
    assert verify_signed_download_token(tok) is None


def test_render_and_vercel_cloud_configuration(client, monkeypatch):
    from fastapi.testclient import TestClient

    from app.core.config import Settings, get_settings
    from app.main import create_app

    # 1. Root health pointer responds cleanly for Render default health/browser checks
    root_res = client.get("/")
    assert root_res.status_code == 200
    assert root_res.json()["status"] == "ok"
    assert root_res.json()["health"] == "/api/v1/system/health"

    # 2. Render Postgres URLs normalize to psycopg v3 dialect automatically
    s_pg1 = Settings(DATABASE_URL="postgres://user:pass@dpg-host:5432/letterhead")
    s_pg2 = Settings(DATABASE_URL="postgresql://user:pass@dpg-host:5432/letterhead")
    s_sq = Settings(DATABASE_URL="sqlite+pysqlite:///../storage/letterhead_studio.db")
    assert s_pg1.DATABASE_URL == "postgresql+psycopg://user:pass@dpg-host:5432/letterhead"
    assert s_pg2.DATABASE_URL == "postgresql+psycopg://user:pass@dpg-host:5432/letterhead"
    assert s_sq.DATABASE_URL == "sqlite+pysqlite:///../storage/letterhead_studio.db"

    # 3. CORS trailing-slash trimming & Vercel preview regex matching
    s_cors = Settings(CORS_ORIGINS="https://letterhead-studio.vercel.app/ , http://localhost:3000/")
    assert s_cors.cors_origin_list == [
        "https://letterhead-studio.vercel.app",
        "http://localhost:3000",
    ]

    monkeypatch.setenv("CORS_ORIGINS", "https://letterhead-studio.vercel.app/")
    monkeypatch.setenv("CORS_ORIGIN_REGEX", r"^https://letterhead-studio(-[a-z0-9-]+)?\.vercel\.app$")
    get_settings.cache_clear()
    try:
        cloud_app = create_app()
        with TestClient(cloud_app) as cloud_client:
            preflight = cloud_client.options(
                "/api/v1/documents/upload",
                headers={
                    "Origin": "https://letterhead-studio-git-main.vercel.app",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "Content-Type, Accept, Range, Cache-Control",
                },
            )
            assert preflight.status_code == 200
            assert (
                preflight.headers.get("access-control-allow-origin")
                == "https://letterhead-studio-git-main.vercel.app"
            )
            dl_get = cloud_client.get(
                "/api/v1/system/health",
                headers={"Origin": "https://letterhead-studio.vercel.app"},
            )
            assert dl_get.status_code == 200
            assert (
                dl_get.headers.get("access-control-allow-origin")
                == "https://letterhead-studio.vercel.app"
            )
            assert "Content-Disposition" in (
                dl_get.headers.get("access-control-expose-headers") or ""
            )
    finally:
        monkeypatch.delenv("CORS_ORIGINS", raising=False)
        monkeypatch.delenv("CORS_ORIGIN_REGEX", raising=False)
        get_settings.cache_clear()


def test_desktop_static_frontend_serving_and_security(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.core.config import get_settings
    from app.main import create_app

    dist_dir = tmp_path / "web"
    (dist_dir / "editor").mkdir(parents=True)
    (dist_dir / "index.html").write_text("<html><body>Home</body></html>", encoding="utf-8")
    (dist_dir / "dashboard.html").write_text("<html><body>Dashboard</body></html>", encoding="utf-8")
    (dist_dir / "404.html").write_text("<html><body>Missing</body></html>", encoding="utf-8")
    (dist_dir / "editor" / "view.html").write_text("<html><body>EditorShell</body></html>", encoding="utf-8")
    (dist_dir / "pdf.worker.min.mjs").write_text("export default {};", encoding="utf-8")

    monkeypatch.setenv("FRONTEND_DIST_DIR", str(dist_dir))
    get_settings.cache_clear()
    try:
        desktop_app = create_app()
        with TestClient(desktop_app) as desktop_client:
            home = desktop_client.get("/")
            assert home.status_code == 200
            assert "Home" in home.text
            assert "'wasm-unsafe-eval'" in (home.headers.get("content-security-policy") or "")

            dash = desktop_client.get("/dashboard")
            assert dash.status_code == 200
            assert "Dashboard" in dash.text

            ed = desktop_client.get("/editor/1234-test-job")
            assert ed.status_code == 200
            assert "EditorShell" in ed.text

            worker = desktop_client.get("/pdf.worker.min.mjs")
            assert worker.status_code == 200
            assert "javascript" in (worker.headers.get("content-type") or "").lower()

            api_miss = desktop_client.get("/api/v1/nonexistent-endpoint")
            assert api_miss.status_code == 404
            assert api_miss.headers.get("content-type", "").startswith("application/json")
            assert "'wasm-unsafe-eval'" not in (
                api_miss.headers.get("content-security-policy") or ""
            )

            health = desktop_client.get("/api/v1/system/health")
            assert health.status_code == 200
            assert health.json()["database_connected"] is True
    finally:
        monkeypatch.delenv("FRONTEND_DIST_DIR", raising=False)
        get_settings.cache_clear()


def test_smart_reflow_pagination_cache_speeds_overlay_edits(client, ensure_docx_fixture, monkeypatch):
    from app.core.config import get_settings
    from app.services import job_runner

    lh_bytes = _make_synthetic_pdf_bytes(pages=1, label="CACHE TPL")
    tpl_res = client.post(
        "/api/v1/templates",
        files={"file": ("cache_tpl.pdf", lh_bytes, "application/pdf")},
        data={"name": "Cache Test Letterhead"},
    )
    assert tpl_res.status_code == 201
    tpl_id = tpl_res.json()["id"]

    docx_bytes = ensure_docx_fixture.read_bytes()
    doc_res = client.post(
        "/api/v1/documents/upload",
        files={
            "file": (
                "cache_contract.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        data={"template_id": tpl_id, "processing_mode": "smart_reflow"},
    )
    assert doc_res.status_code == 201

    job_res = client.post(
        "/api/v1/jobs",
        json={"document_id": doc_res.json()["id"], "processing_mode": "smart_reflow"},
    )
    assert job_res.status_code == 201
    job_id = job_res.json()["id"]
    assert job_res.json()["status"] == "COMPLETED"

    # Changing overlay opacity or page numbering must hit the pagination cache
    # without invoking LibreOffice again.
    def _fail_if_called(*_args, **_kwargs):
        raise AssertionError("LibreOffice should be skipped on overlay-only edit cache hit")

    monkeypatch.setattr(job_runner, "compose_docx_reflow", _fail_if_called)
    fast_res = client.patch(
        f"/api/v1/jobs/{job_id}/settings?reprocess=true",
        json={"background_opacity": 0.65, "page_numbering_enabled": True},
    )
    assert fast_res.status_code == 200
    assert fast_res.json()["status"] == "COMPLETED"
    assert fast_res.json()["processing_ms"] is not None
    assert list(get_settings().temporary_dir.iterdir()) == []
