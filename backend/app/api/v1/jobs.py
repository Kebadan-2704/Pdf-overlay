import hashlib
import io
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

import pymupdf
from docx import Document as DocxDocument
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_roles, verify_ownership
from app.api.v1.templates import serialize_template
from app.core.config import get_settings
from app.core.file_security import sanitize_filename
from app.core.security import create_signed_download_token
from app.db.session import get_db
from app.models.document import Document
from app.models.job import ProcessingJob, ProcessingSettings, ValidationReport
from app.models.template import LetterheadTemplate
from app.models.user import User
from app.processors.docx_reflow import find_libreoffice_binary
from app.processors.letterhead import inspect_and_normalize_template
from app.schemas.job import (
    BatchJobCreateRequest,
    DashboardStatsResponse,
    DocumentResponse,
    JobCreateRequest,
    JobResponse,
    ProcessingSettingsResponse,
    ProcessingSettingsUpdate,
    ValidationReportResponse,
)
from app.services.job_runner import execute_processing_job
from app.services.storage import PrivateStorageService

router = APIRouter(prefix="/jobs", tags=["Processing Jobs"])


def serialize_job(job: ProcessingJob, viewer_user_id: str) -> JobResponse:
    settings = get_settings()
    prefix = settings.API_V1_PREFIX

    preview_url: Optional[str] = None
    download_url: Optional[str] = None
    source_download_url: Optional[str] = None

    if job.preview_path:
        p_token, _ = create_signed_download_token("job_preview", job.id, viewer_user_id)
        preview_url = f"{prefix}/downloads/{p_token}"
    if job.output_path:
        d_token, _ = create_signed_download_token("job_output", job.id, viewer_user_id)
        download_url = f"{prefix}/downloads/{d_token}"
    if job.document and job.document.file_path:
        s_token, _ = create_signed_download_token("document_source", job.document.id, viewer_user_id)
        source_download_url = f"{prefix}/downloads/{s_token}"

    return JobResponse(
        id=job.id,
        user_id=job.user_id,
        document_id=job.document_id,
        processing_mode=job.processing_mode,
        status=job.status,
        progress_pct=job.progress_pct,
        page_count=job.page_count,
        error_message=job.error_message,
        processing_ms=job.processing_ms,
        preview_url=preview_url,
        download_url=download_url,
        source_download_url=source_download_url,
        created_at=job.created_at,
        updated_at=job.updated_at,
        completed_at=job.completed_at,
        document=DocumentResponse.model_validate(job.document) if job.document else None,
        settings=ProcessingSettingsResponse.model_validate(job.settings) if job.settings else None,
        validation_report=(
            ValidationReportResponse.model_validate(job.validation_report)
            if job.validation_report
            else None
        ),
    )


def _dispatch_job(
    job_id: str,
    background_tasks: Optional[BackgroundTasks] = None,
    async_run: bool = False,
) -> None:
    settings = get_settings()
    if settings.REDIS_URL and not settings.CELERY_TASK_ALWAYS_EAGER:
        from app.workers.tasks import process_document_job_task

        process_document_job_task.delay(job_id)
    elif async_run and background_tasks is not None:
        background_tasks.add_task(execute_processing_job, job_id)
    else:
        execute_processing_job(job_id)


def _resolve_initial_settings(
    db: Session,
    doc: Document,
    user: User,
    requested_settings: Optional[Any],
) -> dict[str, Any]:
    first_tpl_id = (requested_settings.first_template_id if requested_settings else None) or doc.template_id
    if not first_tpl_id:
        default_tpl = (
            db.query(LetterheadTemplate)
            .filter(LetterheadTemplate.user_id == user.id)
            .order_by(LetterheadTemplate.is_default.desc(), LetterheadTemplate.created_at.desc())
            .first()
        )
        if default_tpl:
            first_tpl_id = default_tpl.id

    if not first_tpl_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please upload or select a letterhead template first.",
        )

    tpl = db.get(LetterheadTemplate, first_tpl_id)
    if not tpl:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found.")
    verify_ownership(tpl.user_id, user)

    cont_tpl_id = (
        requested_settings.continuation_template_id if requested_settings else None
    ) or doc.continuation_template_id
    if cont_tpl_id:
        cont = db.get(LetterheadTemplate, cont_tpl_id)
        if not cont:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Continuation template not found."
            )
        verify_ownership(cont.user_id, user)

    safe_area = tpl.safe_area_json or {}
    user_margins = user.default_margins_json or {}
    return {
        "first_template_id": first_tpl_id,
        "continuation_template_id": cont_tpl_id,
        "use_continuation_template": bool(
            requested_settings.use_continuation_template
            if requested_settings
            else bool(cont_tpl_id)
        ),
        "page_size": requested_settings.page_size if requested_settings else "match_template",
        "custom_width": requested_settings.custom_width if requested_settings else None,
        "custom_height": requested_settings.custom_height if requested_settings else None,
        "orientation": requested_settings.orientation if requested_settings else "auto",
        "placement_mode": requested_settings.placement_mode if requested_settings else "fit_safe_area",
        "offset_x": requested_settings.offset_x if requested_settings else 0.0,
        "offset_y": requested_settings.offset_y if requested_settings else 0.0,
        "content_scale": requested_settings.content_scale if requested_settings else 1.0,
        "margin_top": (
            requested_settings.margin_top
            if requested_settings
            else float(safe_area.get("top", user_margins.get("top", 104.0)))
        ),
        "margin_bottom": (
            requested_settings.margin_bottom
            if requested_settings
            else float(safe_area.get("bottom", user_margins.get("bottom", 96.0)))
        ),
        "margin_left": (
            requested_settings.margin_left
            if requested_settings
            else float(safe_area.get("left", user_margins.get("left", 42.0)))
        ),
        "margin_right": (
            requested_settings.margin_right
            if requested_settings
            else float(safe_area.get("right", user_margins.get("right", 42.0)))
        ),
        "background_opacity": requested_settings.background_opacity if requested_settings else 1.0,
        "preserve_aspect_ratio": (
            requested_settings.preserve_aspect_ratio if requested_settings else True
        ),
        "page_numbering_enabled": (
            requested_settings.page_numbering_enabled if requested_settings else False
        ),
        "page_numbering_format": (
            requested_settings.page_numbering_format
            if requested_settings
            else "Page {page} of {total}"
        ),
        "page_overrides_json": (
            requested_settings.page_overrides_json if requested_settings else {}
        ),
    }


def _load_job_with_relations(db: Session, job_id: str) -> Optional[ProcessingJob]:
    return (
        db.query(ProcessingJob)
        .options(
            joinedload(ProcessingJob.document),
            joinedload(ProcessingJob.settings),
            joinedload(ProcessingJob.validation_report),
        )
        .filter(ProcessingJob.id == job_id)
        .first()
    )


@router.get("/dashboard", response_model=DashboardStatsResponse)
def get_dashboard_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardStatsResponse:
    is_admin = current_user.role == "admin"

    base_job_q = db.query(ProcessingJob)
    base_tpl_q = db.query(LetterheadTemplate)
    if not is_admin:
        base_job_q = base_job_q.filter(ProcessingJob.user_id == current_user.id)
        base_tpl_q = base_tpl_q.filter(LetterheadTemplate.user_id == current_user.id)

    completed_count = base_job_q.filter(ProcessingJob.status == "COMPLETED").with_entities(
        func.count(ProcessingJob.id)
    ).scalar() or 0
    failed_count = base_job_q.filter(ProcessingJob.status == "FAILED").with_entities(
        func.count(ProcessingJob.id)
    ).scalar() or 0
    templates_count = base_tpl_q.with_entities(func.count(LetterheadTemplate.id)).scalar() or 0

    attention_q = (
        db.query(func.count(ProcessingJob.id))
        .join(ValidationReport, ValidationReport.job_id == ProcessingJob.id)
        .filter(
            ProcessingJob.status == "COMPLETED",
            or_(ValidationReport.error_count > 0, ValidationReport.warning_count > 0),
        )
    )
    if not is_admin:
        attention_q = attention_q.filter(ProcessingJob.user_id == current_user.id)
    attention_count = attention_q.scalar() or 0

    recent_jobs = (
        base_job_q.options(
            joinedload(ProcessingJob.document),
            joinedload(ProcessingJob.settings),
            joinedload(ProcessingJob.validation_report),
        )
        .order_by(ProcessingJob.updated_at.desc())
        .limit(8)
        .all()
    )
    recent_templates = (
        base_tpl_q.order_by(LetterheadTemplate.updated_at.desc()).limit(6).all()
    )

    return DashboardStatsResponse(
        total_documents_processed=int(completed_count),
        saved_templates_count=int(templates_count),
        completed_jobs_count=int(completed_count),
        attention_jobs_count=int(attention_count),
        failed_jobs_count=int(failed_count),
        recent_jobs=[serialize_job(j, current_user.id) for j in recent_jobs],
        recent_templates=[serialize_template(t, current_user.id) for t in recent_templates],
    )


@router.post("/demo", response_model=dict[str, Any], status_code=status.HTTP_201_CREATED)
def seed_demo_workspace(
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_roles("admin", "member")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Create a synthetic open-source demo workspace bundle (Northstar Consulting template +
    2-page PDF Overlay job + multi-page DOCX Smart Reflow job if LibreOffice is available)
    for the Main Tour without exposing any third-party or private customer data.
    """
    storage = PrivateStorageService()
    settings = get_settings()

    # Reuse existing synthetic template if already seeded for this user
    existing_tpl = (
        db.query(LetterheadTemplate)
        .filter(
            LetterheadTemplate.user_id == current_user.id,
            LetterheadTemplate.name == "Northstar Sample Letterhead",
        )
        .first()
    )

    if not existing_tpl:
        lh_doc = pymupdf.open()
        p = lh_doc.new_page(width=595.28, height=841.89)
        p.draw_rect(pymupdf.Rect(0, 0, 595.28, 78), color=None, fill=(0.08, 0.24, 0.56))
        p.insert_text(
            pymupdf.Point(42, 42),
            "NORTHSTAR CONSULTING",
            fontsize=17,
            fontname="helv",
            color=(1, 1, 1),
        )
        p.insert_text(
            pymupdf.Point(42, 59),
            "Open-Source Sample Letterhead Template (A4 Portrait)",
            fontsize=8.5,
            fontname="helv",
            color=(0.82, 0.90, 1.0),
        )
        p.insert_text(
            pymupdf.Point(155, 435),
            "SAMPLE",
            fontsize=64,
            fontname="helv",
            color=(0.94, 0.95, 0.97),
        )
        p.draw_line(
            pymupdf.Point(40, 768),
            pymupdf.Point(555, 768),
            color=(0.145, 0.388, 0.922),
            width=1.4,
        )
        p.insert_text(
            pymupdf.Point(42, 788),
            "100 Demo Plaza, Suite 400   |   hello@northstar-demo.example   |   https://northstar-demo.example",
            fontsize=8.5,
            fontname="helv",
            color=(0.32, 0.38, 0.46),
        )
        lh_bytes = lh_doc.tobytes(garbage=4, deflate=True)
        lh_doc.close()

        insp = inspect_and_normalize_template(lh_bytes, ".pdf")
        rel_orig = storage.save_bytes("templates", current_user.id, ".pdf", lh_bytes, prefix="orig_")
        rel_norm = storage.save_bytes(
            "templates", current_user.id, ".pdf", insp.normalized_pdf_bytes, prefix="norm_"
        )
        rel_prev = storage.save_bytes(
            "previews", current_user.id, ".png", insp.preview_png_bytes, prefix="tpl_"
        )

        existing_tpl = LetterheadTemplate(
            user_id=current_user.id,
            name="Northstar Sample Letterhead",
            description="Synthetic open-source sample letterhead for the interactive tour.",
            file_path=rel_norm,
            original_file_path=rel_orig,
            original_filename="northstar_sample_letterhead.pdf",
            original_mime_type="application/pdf",
            preview_image_path=rel_prev,
            page_width=insp.page_width,
            page_height=insp.page_height,
            page_size_name=insp.page_size_name,
            orientation=insp.orientation,
            safe_area_json=insp.safe_area_json,
            is_default=True,
        )
        db.add(existing_tpl)
        db.commit()
        db.refresh(existing_tpl)

    # Synthetic 2-page PDF sample for Engine A
    pdf_doc = pymupdf.open()
    for pg_i in range(2):
        sp = pdf_doc.new_page(width=595.28, height=841.89)
        sp.draw_rect(pymupdf.Rect(0, 0, 595.28, 841.89), color=None, fill=(1, 1, 1))
        sp.insert_text(
            pymupdf.Point(56, 68),
            f"PROPOSAL & STATEMENT SUMMARY — PAGE {pg_i + 1}",
            fontsize=14,
            fontname="helv",
            color=(0.06, 0.09, 0.16),
        )
        sp.draw_rect(pymupdf.Rect(56, 95, 539, 215), color=(0.2, 0.25, 0.35), width=0.8)
        sp.insert_text(pymupdf.Point(68, 122), "Deliverable Milestone", fontsize=10, fontname="helv")
        sp.insert_text(pymupdf.Point(360, 122), "Status: Approved", fontsize=10, fontname="helv")
        sp.insert_text(
            pymupdf.Point(68, 155),
            "Vector tables, typography, and signature areas stay intact on top of the letterhead.",
            fontsize=9.5,
            fontname="helv",
        )
        sp.insert_text(
            pymupdf.Point(56, 742),
            "Authorized Signatory: Demo Approver",
            fontsize=10,
            fontname="helv",
        )
    sample_pdf_bytes = pdf_doc.tobytes(garbage=4, deflate=True)
    pdf_doc.close()

    rel_pdf = storage.save_bytes("uploads", current_user.id, ".pdf", sample_pdf_bytes)
    doc_pdf = Document(
        user_id=current_user.id,
        template_id=existing_tpl.id,
        original_filename="northstar_sample_proposal.pdf",
        file_path=rel_pdf,
        file_type="pdf",
        mime_type="application/pdf",
        file_size_bytes=len(sample_pdf_bytes),
        sha256_checksum=hashlib.sha256(sample_pdf_bytes).hexdigest(),
        page_count=2,
        detected_width=595.28,
        detected_height=841.89,
        detected_orientation="portrait",
        processing_mode="pdf_overlay",
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.RETENTION_DAYS),
    )
    db.add(doc_pdf)
    db.flush()

    job_pdf = ProcessingJob(
        user_id=current_user.id,
        document_id=doc_pdf.id,
        processing_mode="pdf_overlay",
        status="UPLOADED",
        progress_pct=5,
        page_count=2,
    )
    db.add(job_pdf)
    db.flush()

    safe = existing_tpl.safe_area_json or {}
    db.add(
        ProcessingSettings(
            job_id=job_pdf.id,
            first_template_id=existing_tpl.id,
            placement_mode="fit_safe_area",
            margin_top=float(safe.get("top", 90.0)),
            margin_bottom=float(safe.get("bottom", 86.0)),
            margin_left=float(safe.get("left", 42.0)),
            margin_right=float(safe.get("right", 42.0)),
        )
    )
    db.commit()
    execute_processing_job(job_pdf.id)
    db.expire_all()

    created_jobs: list[JobResponse] = [
        serialize_job(_load_job_with_relations(db, job_pdf.id), current_user.id)
    ]

    # Also seed a synthetic DOCX Smart Reflow sample if LibreOffice is available
    if find_libreoffice_binary() is not None:
        docx_obj = DocxDocument()
        docx_obj.add_heading("OPEN-SOURCE SAMPLE REFLOW AGREEMENT", level=1)
        for i in range(1, 5):
            docx_obj.add_paragraph(
                f"Clause {i}. Editable DOCX content automatically reflows inside the letterhead's "
                "protected header and footer margins and continues cleanly across pages."
            )
        tbl = docx_obj.add_table(rows=1, cols=3)
        tbl.style = "Table Grid"
        hdr = tbl.rows[0].cells
        hdr[0].text = "Item"
        hdr[1].text = "Scope"
        hdr[2].text = "Status"
        for r in range(1, 18):
            row = tbl.add_row().cells
            row[0].text = str(r)
            row[1].text = f"Automated layout milestone #{r}"
            row[2].text = "Scheduled"
        docx_obj.add_paragraph("")
        docx_obj.add_paragraph("Thanking you,")
        docx_obj.add_paragraph("Authorized Signatory: Demo Reviewer")

        buf = io.BytesIO()
        docx_obj.save(buf)
        docx_bytes = buf.getvalue()
        rel_docx = storage.save_bytes("uploads", current_user.id, ".docx", docx_bytes)
        doc_docx = Document(
            user_id=current_user.id,
            template_id=existing_tpl.id,
            original_filename="northstar_sample_agreement.docx",
            file_path=rel_docx,
            file_type="docx",
            mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            file_size_bytes=len(docx_bytes),
            sha256_checksum=hashlib.sha256(docx_bytes).hexdigest(),
            page_count=1,
            detected_width=595.28,
            detected_height=841.89,
            detected_orientation="portrait",
            processing_mode="smart_reflow",
            expires_at=datetime.now(timezone.utc) + timedelta(days=settings.RETENTION_DAYS),
        )
        db.add(doc_docx)
        db.flush()
        job_docx = ProcessingJob(
            user_id=current_user.id,
            document_id=doc_docx.id,
            processing_mode="smart_reflow",
            status="UPLOADED",
            progress_pct=5,
            page_count=1,
        )
        db.add(job_docx)
        db.flush()
        db.add(
            ProcessingSettings(
                job_id=job_docx.id,
                first_template_id=existing_tpl.id,
                placement_mode="contain_page",
                margin_top=float(safe.get("top", 90.0)),
                margin_bottom=float(safe.get("bottom", 86.0)),
                margin_left=float(safe.get("left", 42.0)),
                margin_right=float(safe.get("right", 42.0)),
            )
        )
        db.commit()
        _dispatch_job(job_docx.id, background_tasks=background_tasks, async_run=True)
        db.expire_all()
        created_jobs.append(
            serialize_job(_load_job_with_relations(db, job_docx.id), current_user.id)
        )

    return {
        "template": serialize_template(existing_tpl, current_user.id),
        "jobs": created_jobs,
    }


@router.post("", response_model=JobResponse, status_code=status.HTTP_201_CREATED)
def create_job(
    payload: JobCreateRequest,
    background_tasks: BackgroundTasks,
    async_run: bool = Query(False),
    current_user: User = Depends(require_roles("admin", "member")),
    db: Session = Depends(get_db),
) -> JobResponse:
    doc = db.get(Document, payload.document_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    verify_ownership(doc.user_id, current_user)

    mode = payload.processing_mode or doc.processing_mode
    if doc.file_type == "pdf" and mode != "pdf_overlay":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="PDF documents must use 'pdf_overlay' mode.",
        )
    if doc.file_type in {"docx", "txt"} and mode != "smart_reflow":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="DOCX and TXT documents must use 'smart_reflow' mode.",
        )

    settings_data = _resolve_initial_settings(db, doc, current_user, payload.settings)

    job = ProcessingJob(
        user_id=current_user.id,
        document_id=doc.id,
        processing_mode=mode,
        status="UPLOADED",
        progress_pct=5,
        page_count=doc.page_count,
    )
    db.add(job)
    db.flush()

    db.add(ProcessingSettings(job_id=job.id, **settings_data))
    db.commit()

    _dispatch_job(job.id, background_tasks=background_tasks, async_run=async_run)
    db.expire_all()

    refreshed = _load_job_with_relations(db, job.id)
    return serialize_job(refreshed, current_user.id)


@router.post("/batch", response_model=list[JobResponse], status_code=status.HTTP_201_CREATED)
def create_batch_jobs(
    payload: BatchJobCreateRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_roles("admin", "member")),
    db: Session = Depends(get_db),
) -> list[JobResponse]:
    created_ids: list[str] = []
    for doc_id in payload.document_ids:
        doc = db.get(Document, doc_id)
        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail=f"Document {doc_id} not found."
            )
        verify_ownership(doc.user_id, current_user)

        mode = payload.processing_mode or ("pdf_overlay" if doc.file_type == "pdf" else "smart_reflow")
        settings_data = _resolve_initial_settings(db, doc, current_user, payload.settings)
        job = ProcessingJob(
            user_id=current_user.id,
            document_id=doc.id,
            processing_mode=mode,
            status="UPLOADED",
            progress_pct=5,
            page_count=doc.page_count,
        )
        db.add(job)
        db.flush()
        db.add(ProcessingSettings(job_id=job.id, **settings_data))
        created_ids.append(job.id)

    db.commit()
    for jid in created_ids:
        _dispatch_job(jid, background_tasks=background_tasks, async_run=False)
    db.expire_all()

    return [serialize_job(_load_job_with_relations(db, jid), current_user.id) for jid in created_ids]


@router.get("", response_model=list[JobResponse])
def list_jobs(
    status_filter: Optional[str] = Query(None, alias="status"),
    mode_filter: Optional[str] = Query(None, alias="mode"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[JobResponse]:
    query = db.query(ProcessingJob).options(
        joinedload(ProcessingJob.document),
        joinedload(ProcessingJob.settings),
        joinedload(ProcessingJob.validation_report),
    )
    if current_user.role != "admin":
        query = query.filter(ProcessingJob.user_id == current_user.id)
    if status_filter:
        query = query.filter(ProcessingJob.status == status_filter)
    if mode_filter:
        query = query.filter(ProcessingJob.processing_mode == mode_filter)

    jobs = (
        query.order_by(ProcessingJob.updated_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [serialize_job(j, current_user.id) for j in jobs]


@router.get("/{job_id}", response_model=JobResponse)
def get_job(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobResponse:
    job = _load_job_with_relations(db, job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Processing job not found.")
    verify_ownership(job.user_id, current_user)
    return serialize_job(job, current_user.id)


@router.patch("/{job_id}/settings", response_model=JobResponse)
def update_job_settings(
    job_id: str,
    payload: ProcessingSettingsUpdate,
    reprocess: bool = Query(True),
    current_user: User = Depends(require_roles("admin", "member")),
    db: Session = Depends(get_db),
) -> JobResponse:
    job = _load_job_with_relations(db, job_id)
    if not job or not job.settings:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Processing job not found.")
    verify_ownership(job.user_id, current_user)

    update_data = payload.model_dump(exclude_unset=True)
    for tpl_field in ("first_template_id", "continuation_template_id"):
        if tpl_field in update_data and update_data[tpl_field]:
            tpl = db.get(LetterheadTemplate, update_data[tpl_field])
            if not tpl:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found.")
            verify_ownership(tpl.user_id, current_user)

    for key, val in update_data.items():
        setattr(job.settings, key, val)

    db.commit()

    if reprocess:
        _dispatch_job(job.id)
        db.expire_all()
        job = _load_job_with_relations(db, job.id)

    return serialize_job(job, current_user.id)


@router.post("/{job_id}/process", response_model=JobResponse)
def reprocess_job(
    job_id: str,
    background_tasks: BackgroundTasks,
    async_run: bool = Query(False),
    current_user: User = Depends(require_roles("admin", "member")),
    db: Session = Depends(get_db),
) -> JobResponse:
    job = _load_job_with_relations(db, job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Processing job not found.")
    verify_ownership(job.user_id, current_user)

    _dispatch_job(job.id, background_tasks=background_tasks, async_run=async_run)
    db.expire_all()
    refreshed = _load_job_with_relations(db, job.id)
    return serialize_job(refreshed, current_user.id)


@router.get("/{job_id}/suggestions")
def get_layout_suggestions(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Deterministic geometry recommendations derived from ValidationReport."""
    job = _load_job_with_relations(db, job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Processing job not found.")
    verify_ownership(job.user_id, current_user)

    suggestions: list[dict[str, Any]] = []
    report = job.validation_report
    settings = job.settings
    if not report or not settings:
        return {"suggestions": []}

    codes = {i.get("code") for i in (report.issues_json or [])}
    if "HEADER_COLLISION" in codes or "FOOTER_COLLISION" in codes or "OUTSIDE_PAGE_BOUNDARIES" in codes:
        suggestions.append(
            {
                "id": "fit_safe_reset",
                "title": "Fit safely inside header & footer margins",
                "reason": "Detected overlap with protected header, footer, or page edges.",
                "recommended_patch": {
                    "placement_mode": "fit_safe_area",
                    "content_scale": 1.0,
                    "offset_x": 0.0,
                    "offset_y": 0.0,
                },
            }
        )
    if "UNUSUAL_SCALING" in codes and settings.content_scale < 0.7:
        suggestions.append(
            {
                "id": "relax_margins",
                "title": "Slightly expand printable height by trimming excess margins",
                "reason": "Effective scaling dropped below 0.70x.",
                "recommended_patch": {
                    "margin_top": max(72.0, round(settings.margin_top - 12.0, 1)),
                    "margin_bottom": max(68.0, round(settings.margin_bottom - 12.0, 1)),
                },
            }
        )
    return {"suggestions": suggestions}


@router.get("/{job_id}/preview")
def preview_job_pdf(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    job = db.get(ProcessingJob, job_id)
    if not job or not job.preview_path:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Preview PDF not ready.")
    verify_ownership(job.user_id, current_user)
    path = PrivateStorageService().resolve_path(job.preview_path)
    if not path or not path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Preview file missing.")
    return FileResponse(path, media_type="application/pdf", filename=f"preview_{job.id}.pdf")


@router.get("/{job_id}/download")
def download_job_pdf(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    job = _load_job_with_relations(db, job_id)
    if not job or not job.output_path:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Output PDF not ready.")
    verify_ownership(job.user_id, current_user)
    path = PrivateStorageService().resolve_path(job.output_path)
    if not path or not path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Output file missing.")

    base_name = "composed_document"
    if job.document and job.document.original_filename:
        base_name = sanitize_filename(Path(job.document.original_filename).stem)
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=f"{base_name}_letterhead.pdf",
    )


@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_job(
    job_id: str,
    current_user: User = Depends(require_roles("admin", "member")),
    db: Session = Depends(get_db),
) -> None:
    job = db.get(ProcessingJob, job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Processing job not found.")
    verify_ownership(job.user_id, current_user)

    storage = PrivateStorageService()
    storage.delete_file(job.output_path)
    storage.delete_file(job.preview_path)

    db.delete(job)
    db.commit()
