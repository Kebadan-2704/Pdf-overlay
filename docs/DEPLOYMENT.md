# Letterhead Studio — Setup & Deployment Guide

## 1. Prerequisites

### Docker Stack (Recommended for Production / Team Intranet)
- Docker Engine & Docker Compose v2+

### Native Local Development Stack
- Python `3.11+`
- Node.js `20+` (tested on `v24.14.0`) & `pnpm`
- LibreOffice Headless (`soffice`) for Engine B (`DOCX` / `TXT` Smart Reflow)
- Optional for native multi-worker mode: PostgreSQL 16+ and Redis 7+ (SQLite with WAL + Celery eager fallback are preconfigured for single-node local usage)

---

## 2. Quick Start — Docker Compose

1. Copy `.env.example` to `.env` and set required secrets (`DOWNLOAD_SIGNING_SECRET`, `POSTGRES_PASSWORD`).
2. Start all services (`postgres`, `redis`, `backend`, `celery_worker` with `-B` Beat scheduler, `frontend`):

```bash
docker compose up --build -d
```

3. Access:
   - Web Tool & Main Tour: `http://localhost:3000`
   - FastAPI Health: `http://localhost:8000/api/v1/system/health`

---

## 3. Native Local Startup (Windows / macOS / Linux)

### Backend Setup
```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### Frontend Setup
The frontend proxies `/api/v1/*` directly to `BACKEND_INTERNAL_URL` (default `http://127.0.0.1:8000`), so no cross-origin CORS setup or build-time URL hardcoding is needed.

```bash
cd frontend
pnpm install
pnpm run build
pnpm run start -- -H 127.0.0.1 -p 3000
```

---

## 4. Database Migrations (Alembic)

Create a new migration after model edits:
```bash
cd backend
alembic revision --autogenerate -m "describe_change"
alembic upgrade head
```

---

## 5. Security Checklist

1. Set `APP_ENV=production` and generate a high-entropy `DOWNLOAD_SIGNING_SECRET` (`>=32` random characters — startup refuses default secrets in production).
2. Point `DATABASE_URL` to TLS-secured PostgreSQL and `REDIS_URL` to authenticated Redis (`CELERY_TASK_ALWAYS_EAGER=false`), running Celery Beat (`celery worker -B`) so expired files past `RETENTION_DAYS` are purged hourly.
3. Keep `STORAGE_ROOT` on an encrypted private volume outside any web server public root.
4. Enable `CLAMAV_ENABLED=true` pointing to an internal ClamAV daemon (`3310`) if scanning untrusted uploads.
5. Terminate HTTPS via reverse proxy (Nginx / Caddy / Cloud Load Balancer) and restrict `CORS_ORIGINS` to your HTTPS origin.
