# Letterhead Studio — System Architecture

## 1. Overview

Letterhead Studio is an open-source, self-hosted document composition tool built around two strict architectural principles:

1. **Engine Separation**: Fixed-layout PDFs (`Engine A — PDF Overlay`) and editable structured documents (`Engine B — Smart Document Reflow` for DOCX/TXT) are processed by independent, deterministic engines. A fixed-layout PDF is never flattened into extracted text lines and redrawn.
2. **Mandatory Visual & Structural Validation**: Every composed PDF passes through a PyMuPDF geometric, font, boundary, and collision validator before being marked complete.

## 2. Repository Structure

```text
.
├── frontend/                   # Next.js 15.2.4 + React 19 + TypeScript + Tailwind CSS + PDF.js (same-origin /api/v1 proxy)
├── backend/                    # FastAPI + SQLAlchemy 2 + Alembic + Celery + PyMuPDF + python-docx
│   ├── app/
│   │   ├── api/v1/             # REST endpoints (workspace/settings, templates, documents, jobs/demo, downloads, system)
│   │   ├── core/               # Settings, HMAC download token signing, bounded file & PDF hazard validation
│   │   ├── db/                 # SQLAlchemy engine/session (SQLite WAL / PostgreSQL) + Alembic migrations
│   │   ├── models/             # ORM models (Workspace profile, LetterheadTemplate, Document, ProcessingJob, ProcessingSettings, ValidationReport)
│   │   ├── schemas/            # Pydantic v2 schemas
│   │   ├── services/           # Storage (is_relative_to isolation), signed download tokens, job orchestration
│   │   ├── processors/         # letterhead.py, pdf_overlay.py, docx_reflow.py, text_reflow.py, validation.py
│   │   └── workers/            # Celery tasks + hourly Beat retention cleanup
│   ├── tests/                  # Synthetic fixture tests, security tests & optional local regression tests
│   ├── requirements.txt        # Pinned runtime dependencies
│   └── requirements-dev.txt    # Test dependencies (pytest, numpy, httpx)
├── storage/                    # Private non-public storage (templates/, uploads/, previews/, outputs/, temporary/)
├── docs/                       # Architecture, API specification, Test plan, Test report, Deployment guide
├── .github/workflows/ci.yml    # GitHub Actions backend pytest + frontend tsc/lint/build
├── LICENSE                     # GNU AGPL-3.0
├── CONTRIBUTING.md
├── SECURITY.md
├── CODE_OF_CONDUCT.md
├── docker-compose.yml
└── .env.example
```

## 3. Dual Document Processing Pipelines

### Engine A — PDF Overlay (`backend/app/processors/pdf_overlay.py`)
1. Opens validated source PDF and first/continuation letterhead templates via PyMuPDF.
2. Resolves target output page size (`match_template`, `keep_content`, standard sizes `A4`/`A3`/`A5`/`Letter`/`Legal`, or `custom`) and orientation (`auto`, `portrait`, `landscape`).
3. Neutralizes solid white page background fills (`1 1 1 rg ... f`) across both root page content streams and Form XObjects while preserving vector content, fonts, embedded images, tables, and signatures.
4. Places letterhead underneath (`overlay=False`) using true vector PDF `ExtGState` alpha transparency (without rasterizing vector templates) and aspect-ratio preservation.
5. Places original content page above (`overlay=True`) with global or per-page overrides (`page_overrides_json`, including per-page template swaps).
6. Supports configurable page numbering (`{page}` / `{total}`) and distinct first-page vs. continuation-page letterhead templates.

### Engine B — Smart Document Reflow (`backend/app/processors/docx_reflow.py`, `text_reflow.py`)
1. Accepts `.docx` or `.txt`. Plain text is structured into styled `.docx` paragraphs via `python-docx`.
2. Strips legacy Word section headers/footers to avoid overlap with visual PDF letterheads, then applies section dimensions and safe margins (`top_margin`, `bottom_margin`, `left_margin`, `right_margin`).
3. Injects WordprocessingML pagination guards (`cantSplit`, `tblHeader`, `keep_with_next`) while avoiding false matches on body prose starting with `"For ..."`.
4. Invokes LibreOffice headless inside an isolated per-job temporary profile and workspace directory.
5. Validates the pre-overlay LibreOffice PDF separately for blank pages and readability metrics, then passes it through Engine A's underlay stage so letterhead repeats behind every generated page.

## 4. Stateless Tool & Security Architecture
- **Zero Accounts / Zero Customer Details**: Operates purely as a direct document tool without user sign-up, login forms, passwords, emails, or external OAuth tracking.
- **File & Header Security**: Streaming bounded uploads (`HTTP 413`), full-xref hex-decoded PDF active-hazard scanning, Pillow decompression-bomb caps, `Path.is_relative_to()` confinement, expiring HMAC-SHA256 download links, log redaction, CSP + security response headers, and hourly Celery Beat file-retention cleanup.
