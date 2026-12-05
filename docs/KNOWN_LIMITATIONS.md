# Letterhead Studio — Known Limitations & Environmental Notes

1. **Docker, PostgreSQL, Redis, and ClamAV Execution Scope**:
   - Docker Engine, PostgreSQL, Redis, and ClamAV are not installed natively on this Windows development host.
   - `docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile`, PostgreSQL-compatible Alembic migrations, and Celery/Redis + Beat retention integration (`app/workers/celery_app.py`, `app/workers/tasks.py`) were authored and configured, while live local execution and automated tests ran against SQLite (`sqlite+pysqlite` with `PRAGMA journal_mode=WAL`) and in-process eager execution (`CELERY_TASK_ALWAYS_EAGER=true`).
   - Full multi-container orchestration (`docker compose up --build`) and live ClamAV daemon scanning (`CLAMAV_ENABLED=true`) must be smoke-tested on a Docker host.

2. **Host Port 3000 IPv6 Conflict (`localhost` vs `127.0.0.1`)**:
   - On this Windows machine, `http://localhost:3000` resolves to IPv6 `[::1]:3000` which is occupied by another service. Serve and access the local Next.js instance via **`http://127.0.0.1:3000`**.

3. **Single-Workspace Open Tool Scope**:
   - Sign-in, sign-up, accounts, and customer detail tracking are intentionally excluded; every browser visiting the deployed instance shares the configured self-hosted workspace. Deploy behind your private network, VPN, or infrastructure proxy if restricting network access.

4. **Opaque White Page Backgrounds & Scanned PDFs**:
   - Vector full-page white background fill rectangles (`1 1 1 rg ... f`) in root content streams and nested Form XObjects are automatically neutralized on an in-memory working copy so letterheads and watermarks remain visible beneath content.
   - Scanned raster PDFs (flat full-page images without transparent backgrounds) are preserved intact and flagged with `SCANNED_PDF_DETECTED`.

5. **Upload Malware Scanning Without ClamAV**:
   - When `CLAMAV_ENABLED=false`, uploads undergo strict streaming size limits (`HTTP 413`), extension, MIME, magic-byte signature, archive-bomb, macro (`vbaProject.bin`), Pillow pixel limits (`MAX_IMAGE_PIXELS`), encryption, and full-xref hex-decoded PDF active-content (`/JavaScript`, `/JS`, `/Launch`, `/OpenAction`, `/AA`, `/SubmitForm`, `/ImportData`, `/GoToR`) checks.

6. **Browser Coverage Outside Chromium**:
   - Live browser, responsive, and Lighthouse verification executes in Chromium / Google Chrome. Microsoft Edge, Mozilla Firefox, Apple Safari, and physical mobile devices require independent verification.
