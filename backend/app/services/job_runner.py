import hashlib
import logging
import shutil
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.document import Document
from app.models.job import ProcessingJob, ProcessingSettings, ValidationReport
from app.models.revoked_token import RevokedToken
from app.models.template import LetterheadTemplate
from app.processors.docx_reflow import (
    LibreOfficeUnavailableError,
    compose_docx_reflow,
    resolve_reflow_layout,
)
from app.processors.pdf_overlay import compose_pdf_overlay
from app.processors.text_reflow import compose_txt_reflow
from app.processors.validation import validate_composed_pdf
from app.services.storage import PrivateStorageService

logger = logging.getLogger(__name__)


def _settings_to_dict(s: ProcessingSettings) -> dict[str, Any]:
    return {
        "first_template_id": s.first_template_id,
        "continuation_template_id": s.continuation_template_id,
        "use_continuation_template": s.use_continuation_template,
        "page_size": s.page_size,
        "custom_width": s.custom_width,
        "custom_height": s.custom_height,
        "orientation": s.orientation,
        "placement_mode": s.placement_mode,
        "offset_x": s.offset_x,
        "offset_y": s.offset_y,
        "content_scale": s.content_scale,
        "margin_top": s.margin_top,
        "margin_bottom": s.margin_bottom,
        "margin_left": s.margin_left,
        "margin_right": s.margin_right,
        "background_opacity": s.background_opacity,
        "preserve_aspect_ratio": s.preserve_aspect_ratio,
        "page_numbering_enabled": s.page_numbering_enabled,
        "page_numbering_format": s.page_numbering_format,
        "page_overrides_json": s.page_overrides_json or {},
    }


def _reflow_cache_path(
    doc: Document,
    first_tpl_path: Path,
    cfg_dict: dict[str, Any],
) -> Path:
    target_w, target_h, eff_orient, m_top, m_bot, m_left, m_right = resolve_reflow_layout(
        first_tpl_path, cfg_dict
    )
    sig = (
        f"{doc.sha256_checksum}|{doc.file_type}|"
        f"{round(target_w, 2)}|{round(target_h, 2)}|{eff_orient}|"
        f"{round(m_top, 1)}|{round(m_bot, 1)}|{round(m_left, 1)}|{round(m_right, 1)}"
    )
    digest = hashlib.sha256(sig.encode("utf-8")).hexdigest()[:24]
    cache_dir = get_settings().storage_path / ".reflow_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / f"{digest}.pdf"


def _prune_reflow_cache(cache_dir: Path, max_entries: int = 40) -> None:
    try:
        files = sorted(cache_dir.glob("*.pdf"), key=lambda p: p.stat().st_mtime, reverse=True)
        for stale in files[max_entries:]:
            stale.unlink(missing_ok=True)
    except Exception:
        pass


def _set_job_status(db: Session, job: ProcessingJob, status: str, progress: int) -> None:
    job.status = status
    job.progress_pct = progress
    db.commit()


def execute_processing_job(job_id: str) -> None:
    """
    Execute a processing job end-to-end inside an isolated temp working directory.
    Guaranteed cleanup of temporary and partial artifacts on success or failure.
    """
    settings = get_settings()
    storage = PrivateStorageService()
    db = SessionLocal()
    workdir: Path | None = None
    rel_out: str | None = None
    rel_preview: str | None = None
    completed_cleanly = False
    started = time.perf_counter()

    try:
        job = db.get(ProcessingJob, job_id)
        if not job:
            logger.error("Job %s not found.", job_id)
            return

        doc = db.get(Document, job.document_id)
        job_settings = (
            db.query(ProcessingSettings).filter(ProcessingSettings.job_id == job.id).first()
        )
        if not doc or not job_settings:
            job.status = "FAILED"
            job.error_message = "Document or processing settings record is missing."
            db.commit()
            return

        _set_job_status(db, job, "VALIDATING", 15)

        first_tpl_id = job_settings.first_template_id or doc.template_id
        if not first_tpl_id:
            raise ValueError("A letterhead template must be selected before processing.")

        first_tpl = db.get(LetterheadTemplate, first_tpl_id)
        if not first_tpl:
            raise ValueError("Selected first-page letterhead template no longer exists.")

        first_tpl_path = storage.resolve_path(first_tpl.file_path)
        if not first_tpl_path or not first_tpl_path.exists():
            raise ValueError("Letterhead template file missing from private storage.")

        safe_areas_by_tpl_id: dict[str, dict[str, Any]] = {
            first_tpl.id: first_tpl.safe_area_json or {}
        }

        cont_tpl = None
        cont_tpl_path: Path | None = None
        if job_settings.use_continuation_template and job_settings.continuation_template_id:
            cont_tpl = db.get(LetterheadTemplate, job_settings.continuation_template_id)
            if cont_tpl:
                cont_tpl_path = storage.resolve_path(cont_tpl.file_path)
                safe_areas_by_tpl_id[cont_tpl.id] = cont_tpl.safe_area_json or {}

        template_paths_by_id: dict[str, Path] = {}
        for _, ov in (job_settings.page_overrides_json or {}).items():
            ov_tid = ov.get("template_id") if isinstance(ov, dict) else None
            if ov_tid and ov_tid not in template_paths_by_id:
                ov_tpl = db.get(LetterheadTemplate, ov_tid)
                if ov_tpl and ov_tpl.user_id == job.user_id:
                    p = storage.resolve_path(ov_tpl.file_path)
                    if p and p.exists():
                        template_paths_by_id[ov_tid] = p
                        safe_areas_by_tpl_id[ov_tid] = ov_tpl.safe_area_json or {}

        source_path = storage.resolve_path(doc.file_path)
        if not source_path or not source_path.exists():
            raise ValueError("Uploaded source document file missing from private storage.")

        workdir = storage.create_temp_workdir(job.id)
        rel_out, abs_out = storage.reserve_path("outputs", job.user_id, ".pdf", prefix=f"{job.id}_")

        _set_job_status(db, job, "PROCESSING", 40)
        cfg_dict = _settings_to_dict(job_settings)
        validation_source_pdf: Path | None = source_path if doc.file_type == "pdf" else None

        if job.processing_mode == "pdf_overlay":
            if doc.file_type != "pdf":
                raise ValueError(
                    "PDF Overlay mode only accepts PDF documents. Use Smart Reflow for DOCX or TXT."
                )
            comp_result = compose_pdf_overlay(
                content_pdf_path=source_path,
                first_template_pdf_path=first_tpl_path,
                output_pdf_path=abs_out,
                continuation_template_pdf_path=cont_tpl_path,
                settings_dict=cfg_dict,
                template_paths_by_id=template_paths_by_id,
            )
        elif job.processing_mode == "smart_reflow":
            if doc.file_type not in {"docx", "txt"}:
                raise ValueError(
                    "Smart Reflow mode supports editable DOCX and TXT documents. Use PDF Overlay for PDFs."
                )

            cache_pdf = _reflow_cache_path(doc, first_tpl_path, cfg_dict)
            if cache_pdf.is_file() and cache_pdf.stat().st_size > 100:
                reflow_overlay_cfg = {**cfg_dict, "placement_mode": "contain_page"}
                comp_result = compose_pdf_overlay(
                    content_pdf_path=cache_pdf,
                    first_template_pdf_path=first_tpl_path,
                    output_pdf_path=abs_out,
                    continuation_template_pdf_path=cont_tpl_path,
                    settings_dict=reflow_overlay_cfg,
                    template_paths_by_id=template_paths_by_id,
                )
                validation_source_pdf = cache_pdf
            elif doc.file_type == "docx":
                comp_result, _, rendered_pdf = compose_docx_reflow(
                    source_docx_path=source_path,
                    first_template_pdf_path=first_tpl_path,
                    output_pdf_path=abs_out,
                    workdir=workdir,
                    continuation_template_pdf_path=cont_tpl_path,
                    settings_dict=cfg_dict,
                    template_paths_by_id=template_paths_by_id,
                )
                shutil.copy2(rendered_pdf, cache_pdf)
                _prune_reflow_cache(cache_pdf.parent)
                validation_source_pdf = cache_pdf
            else:
                comp_result, _, rendered_pdf = compose_txt_reflow(
                    source_txt_path=source_path,
                    first_template_pdf_path=first_tpl_path,
                    output_pdf_path=abs_out,
                    workdir=workdir,
                    continuation_template_pdf_path=cont_tpl_path,
                    settings_dict=cfg_dict,
                    template_paths_by_id=template_paths_by_id,
                )
                shutil.copy2(rendered_pdf, cache_pdf)
                _prune_reflow_cache(cache_pdf.parent)
                validation_source_pdf = cache_pdf
        else:
            raise ValueError(f"Unknown processing mode: {job.processing_mode}")

        _set_job_status(db, job, "RENDERING_PREVIEW", 70)
        rel_preview, abs_preview = storage.reserve_path(
            "previews", job.user_id, ".pdf", prefix=f"{job.id}_"
        )
        shutil.copy2(abs_out, abs_preview)

        _set_job_status(db, job, "VALIDATING_OUTPUT", 85)
        val_result = validate_composed_pdf(
            output_pdf_path=abs_out,
            source_pdf_path=validation_source_pdf,
            expected_source_pages=doc.page_count if doc.file_type == "pdf" else None,
            processing_mode=job.processing_mode,
            safe_area_first=first_tpl.safe_area_json or {},
            safe_area_continuation=(cont_tpl.safe_area_json if cont_tpl else None),
            page_traces=comp_result.page_traces,
            settings_dict=cfg_dict,
            safe_areas_by_template_id=safe_areas_by_tpl_id,
        )

        old_output = job.output_path
        old_preview = job.preview_path

        existing_report = (
            db.query(ValidationReport).filter(ValidationReport.job_id == job.id).first()
        )
        if existing_report:
            existing_report.is_valid = val_result.is_valid
            existing_report.overall_severity = val_result.overall_severity
            existing_report.error_count = val_result.error_count
            existing_report.warning_count = val_result.warning_count
            existing_report.summary = val_result.summary
            existing_report.issues_json = val_result.issues
            existing_report.page_metrics_json = val_result.page_metrics
        else:
            db.add(
                ValidationReport(
                    job_id=job.id,
                    is_valid=val_result.is_valid,
                    overall_severity=val_result.overall_severity,
                    error_count=val_result.error_count,
                    warning_count=val_result.warning_count,
                    summary=val_result.summary,
                    issues_json=val_result.issues,
                    page_metrics_json=val_result.page_metrics,
                )
            )

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        job.output_path = rel_out
        job.preview_path = rel_preview
        job.page_count = comp_result.page_count
        job.error_message = None
        job.processing_ms = elapsed_ms
        job.status = "COMPLETED"
        job.progress_pct = 100
        job.completed_at = datetime.now(timezone.utc)
        job.expires_at = datetime.now(timezone.utc) + timedelta(days=settings.RETENTION_DAYS)
        db.commit()
        completed_cleanly = True

        if old_output and old_output != rel_out:
            storage.delete_file(old_output)
        if old_preview and old_preview != rel_preview:
            storage.delete_file(old_preview)

        logger.info("Job %s completed in %sms (%s pages).", job.id, elapsed_ms, comp_result.page_count)

    except LibreOfficeUnavailableError as exc:
        db.rollback()
        job = db.get(ProcessingJob, job_id)
        if job:
            job.status = "FAILED"
            job.progress_pct = 100
            job.error_message = str(exc)
            db.commit()
        logger.error("Job %s failed: LibreOffice unavailable.", job_id)
    except Exception as exc:
        db.rollback()
        job = db.get(ProcessingJob, job_id)
        if job:
            job.status = "FAILED"
            job.progress_pct = 100
            job.error_message = str(exc)[:600]
            db.commit()
        logger.error("Job %s failed: %s", job_id, exc.__class__.__name__)
    finally:
        if not completed_cleanly:
            if rel_out:
                storage.delete_file(rel_out)
            if rel_preview:
                storage.delete_file(rel_preview)
        if workdir and workdir.exists():
            shutil.rmtree(workdir, ignore_errors=True)
        db.close()


def cleanup_expired_artifacts() -> dict[str, int]:
    """Delete expired jobs, documents, files, and revoked tokens past retention."""
    storage = PrivateStorageService()
    db = SessionLocal()
    now = datetime.now(timezone.utc)
    jobs_removed = 0
    docs_removed = 0
    tokens_removed = 0

    try:
        expired_jobs = (
            db.query(ProcessingJob)
            .filter(ProcessingJob.expires_at.is_not(None), ProcessingJob.expires_at < now)
            .all()
        )
        for job in expired_jobs:
            storage.delete_file(job.output_path)
            storage.delete_file(job.preview_path)
            db.delete(job)
            jobs_removed += 1

        expired_docs = (
            db.query(Document)
            .filter(Document.expires_at.is_not(None), Document.expires_at < now)
            .all()
        )
        for doc in expired_docs:
            for job in doc.jobs:
                storage.delete_file(job.output_path)
                storage.delete_file(job.preview_path)
            storage.delete_file(doc.file_path)
            db.delete(doc)
            docs_removed += 1

        tokens_removed = (
            db.query(RevokedToken)
            .filter(RevokedToken.expires_at < now)
            .delete(synchronize_session=False)
        )
        db.commit()
    finally:
        db.close()

    return {
        "jobs_removed": jobs_removed,
        "documents_removed": docs_removed,
        "tokens_removed": tokens_removed,
    }
