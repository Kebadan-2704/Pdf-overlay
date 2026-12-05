from datetime import datetime, timedelta, timezone
from typing import Optional

import pymupdf
from docx import Document as DocxDocument
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles, verify_ownership
from app.core.config import get_settings
from app.core.file_security import (
    ALLOWED_CONTENT_EXTENSIONS,
    FileValidationError,
    read_upload_bounded,
    validate_upload_bytes,
)
from app.db.session import get_db
from app.models.document import Document
from app.models.template import LetterheadTemplate
from app.models.user import User
from app.schemas.job import DocumentResponse
from app.services.storage import PrivateStorageService

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    template_id: Optional[str] = Form(None),
    continuation_template_id: Optional[str] = Form(None),
    processing_mode: Optional[str] = Form(None),
    current_user: User = Depends(require_roles("admin", "member")),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    raw_bytes = await read_upload_bounded(file)
    try:
        validated = validate_upload_bytes(
            data=raw_bytes,
            filename=file.filename,
            content_type=file.content_type,
            allowed_extensions=ALLOWED_CONTENT_EXTENSIONS,
        )
    except FileValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    file_type = validated.extension.lstrip(".")
    resolved_mode = processing_mode
    if not resolved_mode:
        resolved_mode = "pdf_overlay" if file_type == "pdf" else "smart_reflow"

    if file_type == "pdf" and resolved_mode != "pdf_overlay":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Fixed-layout PDF documents must use 'pdf_overlay' mode rather than text reflow.",
        )
    if file_type in {"docx", "txt"} and resolved_mode != "smart_reflow":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Editable DOCX and TXT documents must use 'smart_reflow' mode.",
        )

    if template_id:
        tpl = db.get(LetterheadTemplate, template_id)
        if not tpl:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Selected template not found.")
        verify_ownership(tpl.user_id, current_user)

    if continuation_template_id:
        cont = db.get(LetterheadTemplate, continuation_template_id)
        if not cont:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Selected continuation template not found."
            )
        verify_ownership(cont.user_id, current_user)

    detected_w: Optional[float] = None
    detected_h: Optional[float] = None
    detected_orient: Optional[str] = None
    page_count = validated.page_count

    if file_type == "pdf":
        with pymupdf.open(stream=raw_bytes, filetype="pdf") as pdf_doc:
            rect = pdf_doc[0].rect
            detected_w = round(float(rect.width), 2)
            detected_h = round(float(rect.height), 2)
            detected_orient = "portrait" if detected_h >= detected_w else "landscape"
            page_count = pdf_doc.page_count
    elif file_type == "docx":
        import io

        docx_obj = DocxDocument(io.BytesIO(raw_bytes))
        if docx_obj.sections:
            sec = docx_obj.sections[0]
            if sec.page_width and sec.page_height:
                detected_w = round(sec.page_width.pt, 2)
                detected_h = round(sec.page_height.pt, 2)
                detected_orient = "portrait" if detected_h >= detected_w else "landscape"

    storage = PrivateStorageService()
    rel_path = storage.save_bytes("uploads", current_user.id, validated.extension, raw_bytes)
    settings = get_settings()

    doc_record = Document(
        user_id=current_user.id,
        template_id=template_id,
        continuation_template_id=continuation_template_id,
        original_filename=validated.safe_filename,
        file_path=rel_path,
        file_type=file_type,
        mime_type=validated.mime_type,
        file_size_bytes=validated.size_bytes,
        sha256_checksum=validated.sha256,
        page_count=page_count,
        detected_width=detected_w,
        detected_height=detected_h,
        detected_orientation=detected_orient,
        processing_mode=resolved_mode,
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.RETENTION_DAYS),
    )
    db.add(doc_record)
    db.commit()
    db.refresh(doc_record)
    return DocumentResponse.model_validate(doc_record)


@router.get("", response_model=list[DocumentResponse])
def list_documents(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DocumentResponse]:
    query = db.query(Document)
    if current_user.role != "admin":
        query = query.filter(Document.user_id == current_user.id)
    docs = query.order_by(Document.created_at.desc()).offset(offset).limit(limit).all()
    return [DocumentResponse.model_validate(d) for d in docs]


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    verify_ownership(doc.user_id, current_user)
    return DocumentResponse.model_validate(doc)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: str,
    current_user: User = Depends(require_roles("admin", "member")),
    db: Session = Depends(get_db),
) -> None:
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    verify_ownership(doc.user_id, current_user)

    storage = PrivateStorageService()
    for job in doc.jobs:
        storage.delete_file(job.output_path)
        storage.delete_file(job.preview_path)
    storage.delete_file(doc.file_path)

    db.delete(doc)
    db.commit()
