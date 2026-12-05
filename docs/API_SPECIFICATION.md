# Letterhead Studio — REST API Specification

Base prefix: `/api/v1` (Interactive OpenAPI docs available at `/docs` and `/redoc` in non-production environments; Next.js proxies `/api/v1/*` directly to the backend on the same origin).

No user accounts, passwords, or login tokens are required; all tool routes operate directly within the configured self-hosted workspace.

## Tool Defaults (`/api/v1/workspace`)

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/workspace/settings` | Retrieve tool defaults (`default_page_size`, `default_margins_json`). |
| `PATCH` | `/workspace/settings` | Update fallback output page size and default safe margins (pt). |

## Templates (`/api/v1/templates`)

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `POST` | `/templates` | Multipart upload of PDF, PNG, or JPG letterhead. Inspects dimensions, normalizes to PDF, renders compact 380px preview, estimates safe zones. |
| `GET` | `/templates` | List saved letterhead templates. |
| `GET` | `/templates/{template_id}` | Fetch template metadata, safe zones, and expiring preview/PDF links. |
| `PATCH` | `/templates/{template_id}` | Rename, update description, toggle default, or update `safe_area` JSON (`top`, `bottom`, `left`, `right`, `header_height`, `footer_height`, custom `protected_zones`). |
| `POST` | `/templates/{template_id}/duplicate` | Duplicate template binary, thumbnail, and safe-zone configuration. |
| `DELETE` | `/templates/{template_id}` | Delete template record and remove private storage artifacts. |
| `GET` | `/templates/{template_id}/preview` | Stream PNG thumbnail preview. |
| `GET` | `/templates/{template_id}/pdf` | Stream normalized template PDF. |

## Documents (`/api/v1/documents`)

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `POST` | `/documents/upload` | Streaming bounded upload (`MAX_UPLOAD_SIZE_MB`, `413` on oversize) of PDF, DOCX, or TXT content. Performs magic-byte, archive-bomb, macro, encryption, and full-xref PDF active-hazard validation. |
| `GET` | `/documents` | List uploaded documents (`limit` & `offset`). |
| `GET` | `/documents/{document_id}` | Get document metadata and detected page geometry. |
| `DELETE` | `/documents/{document_id}` | Delete document, associated jobs, and private files. |

## Processing Jobs (`/api/v1/jobs`)

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/jobs/dashboard` | SQL-aggregated metrics (`total_documents_processed`, `saved_templates_count`, `attention_jobs_count`, `failed_jobs_count`, `recent_jobs`, `recent_templates`). |
| `POST` | `/jobs/demo` | Seeds synthetic Northstar sample letterhead + 2-page PDF Overlay + DOCX Smart Reflow jobs for the Main Tour / sandbox. |
| `POST` | `/jobs` | Create and run composition job (`document_id`, `processing_mode`, `settings`). |
| `POST` | `/jobs/batch` | Create and process up to 25 documents onto a target letterhead configuration. |
| `GET` | `/jobs` | Paginated jobs (`?status=`, `?mode=`, `limit`, `offset`) ordered by `updated_at DESC`. |
| `GET` | `/jobs/{job_id}` | Inspect job state, settings, validation report, and signed preview/download URLs. |
| `PATCH` | `/jobs/{job_id}/settings` | Update layout settings and optionally trigger immediate reprocessing (`?reprocess=true`). |
| `POST` | `/jobs/{job_id}/process` | Reprocess an existing job using current settings. |
| `GET` | `/jobs/{job_id}/suggestions` | Deterministic layout fix suggestions derived from validation issues. |
| `GET` | `/jobs/{job_id}/preview` | Inline preview PDF stream. |
| `GET` | `/jobs/{job_id}/download` | Attachment download (`*_letterhead.pdf`). |
| `DELETE` | `/jobs/{job_id}` | Delete job record and output/preview artifacts from private storage. |

## Signed Private Downloads & System (`/api/v1`)

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/downloads/{token}` | Stream private PDF/image via expiring HMAC-SHA256 token (`DOWNLOAD_LINK_TTL_SECONDS`). |
| `GET` | `/system/health` | Report DB connectivity/dialect, LibreOffice availability, worker mode, and ClamAV scanner flag. |

## Job State Machine

`UPLOADED` → `VALIDATING` → `PROCESSING` → `RENDERING_PREVIEW` → `VALIDATING_OUTPUT` → `COMPLETED` (or `FAILED` / `CANCELLED` / `EXPIRED`).
