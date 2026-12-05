from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles, verify_ownership
from app.core.config import get_settings
from app.core.file_security import (
    ALLOWED_TEMPLATE_EXTENSIONS,
    FileValidationError,
    read_upload_bounded,
    sanitize_filename,
    validate_upload_bytes,
)
from app.core.security import create_signed_download_token
from app.db.session import get_db
from app.models.template import LetterheadTemplate
from app.models.user import User
from app.processors.letterhead import inspect_and_normalize_template
from app.schemas.template import (
    TemplateDuplicateRequest,
    TemplateResponse,
    TemplateUpdateRequest,
)
from app.services.storage import PrivateStorageService

router = APIRouter(prefix="/templates", tags=["Templates"])


def serialize_template(tpl: LetterheadTemplate, user_id: str) -> TemplateResponse:
    settings = get_settings()
    prefix = settings.API_V1_PREFIX
    preview_url = None
    if tpl.preview_image_path:
        p_token, _ = create_signed_download_token("template_preview", tpl.id, user_id)
        preview_url = f"{prefix}/downloads/{p_token}"
    pdf_token, _ = create_signed_download_token("template_pdf", tpl.id, user_id)
    pdf_url = f"{prefix}/downloads/{pdf_token}"

    return TemplateResponse(
        id=tpl.id,
        user_id=tpl.user_id,
        name=tpl.name,
        description=tpl.description,
        original_filename=tpl.original_filename,
        original_mime_type=tpl.original_mime_type,
        page_width=tpl.page_width,
        page_height=tpl.page_height,
        page_size_name=tpl.page_size_name,
        orientation=tpl.orientation,  # type: ignore[arg-type]
        safe_area_json=tpl.safe_area_json,
        is_default=tpl.is_default,
        preview_url=preview_url,
        pdf_url=pdf_url,
        created_at=tpl.created_at,
        updated_at=tpl.updated_at,
    )


@router.post("", response_model=TemplateResponse, status_code=status.HTTP_201_CREATED)
async def upload_template(
    file: UploadFile = File(...),
    name: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    is_default: bool = Form(False),
    current_user: User = Depends(require_roles("admin", "member")),
    db: Session = Depends(get_db),
) -> TemplateResponse:
    raw_bytes = await read_upload_bounded(file)
    try:
        validated = validate_upload_bytes(
            data=raw_bytes,
            filename=file.filename,
            content_type=file.content_type,
            allowed_extensions=ALLOWED_TEMPLATE_EXTENSIONS,
        )
    except FileValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    try:
        inspected = inspect_and_normalize_template(raw_bytes, validated.extension)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Could not inspect uploaded letterhead template: {exc.__class__.__name__}.",
        ) from exc

    storage = PrivateStorageService()
    rel_original = storage.save_bytes(
        "templates", current_user.id, validated.extension, raw_bytes, prefix="orig_"
    )
    rel_normalized = storage.save_bytes(
        "templates", current_user.id, ".pdf", inspected.normalized_pdf_bytes, prefix="norm_"
    )
    rel_preview = storage.save_bytes(
        "previews", current_user.id, ".png", inspected.preview_png_bytes, prefix="tpl_"
    )

    if is_default:
        db.query(LetterheadTemplate).filter(
            LetterheadTemplate.user_id == current_user.id,
            LetterheadTemplate.is_default.is_(True),
        ).update({"is_default": False})

    default_name = Path(validated.safe_filename).stem.replace("_", " ").strip() or "Untitled Letterhead"
    tpl = LetterheadTemplate(
        user_id=current_user.id,
        name=(name or default_name).strip()[:180],
        description=description.strip() if description else None,
        file_path=rel_normalized,
        original_file_path=rel_original,
        original_filename=validated.safe_filename,
        original_mime_type=validated.mime_type,
        preview_image_path=rel_preview,
        page_width=inspected.page_width,
        page_height=inspected.page_height,
        page_size_name=inspected.page_size_name,
        orientation=inspected.orientation,
        safe_area_json=inspected.safe_area_json,
        is_default=is_default,
    )
    db.add(tpl)
    db.commit()
    db.refresh(tpl)
    return serialize_template(tpl, current_user.id)


@router.get("", response_model=list[TemplateResponse])
def list_templates(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TemplateResponse]:
    query = db.query(LetterheadTemplate)
    if current_user.role != "admin":
        query = query.filter(LetterheadTemplate.user_id == current_user.id)
    templates = query.order_by(LetterheadTemplate.is_default.desc(), LetterheadTemplate.updated_at.desc()).all()
    return [serialize_template(t, current_user.id) for t in templates]


@router.get("/{template_id}", response_model=TemplateResponse)
def get_template(
    template_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TemplateResponse:
    tpl = db.get(LetterheadTemplate, template_id)
    if not tpl:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found.")
    verify_ownership(tpl.user_id, current_user)
    return serialize_template(tpl, current_user.id)


@router.patch("/{template_id}", response_model=TemplateResponse)
def update_template(
    template_id: str,
    payload: TemplateUpdateRequest,
    current_user: User = Depends(require_roles("admin", "member")),
    db: Session = Depends(get_db),
) -> TemplateResponse:
    tpl = db.get(LetterheadTemplate, template_id)
    if not tpl:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found.")
    verify_ownership(tpl.user_id, current_user)

    if payload.name is not None:
        tpl.name = payload.name.strip()
    if payload.description is not None:
        tpl.description = payload.description.strip()
    if payload.is_default is not None:
        if payload.is_default:
            db.query(LetterheadTemplate).filter(
                LetterheadTemplate.user_id == tpl.user_id,
                LetterheadTemplate.id != tpl.id,
            ).update({"is_default": False})
        tpl.is_default = payload.is_default
    if payload.safe_area is not None:
        tpl.safe_area_json = payload.safe_area.model_dump()

    db.commit()
    db.refresh(tpl)
    return serialize_template(tpl, current_user.id)


@router.post("/{template_id}/duplicate", response_model=TemplateResponse, status_code=status.HTTP_201_CREATED)
def duplicate_template(
    template_id: str,
    payload: Optional[TemplateDuplicateRequest] = None,
    current_user: User = Depends(require_roles("admin", "member")),
    db: Session = Depends(get_db),
) -> TemplateResponse:
    tpl = db.get(LetterheadTemplate, template_id)
    if not tpl:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found.")
    verify_ownership(tpl.user_id, current_user)

    storage = PrivateStorageService()
    norm_path = storage.resolve_path(tpl.file_path)
    orig_path = storage.resolve_path(tpl.original_file_path)
    prev_path = storage.resolve_path(tpl.preview_image_path)

    if not norm_path or not norm_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template binary missing.")

    new_norm = storage.save_bytes(
        "templates", current_user.id, ".pdf", norm_path.read_bytes(), prefix="norm_"
    )
    new_orig = (
        storage.save_bytes(
            "templates",
            current_user.id,
            Path(tpl.original_filename).suffix or ".pdf",
            orig_path.read_bytes(),
            prefix="orig_",
        )
        if orig_path and orig_path.exists()
        else new_norm
    )
    new_prev = (
        storage.save_bytes("previews", current_user.id, ".png", prev_path.read_bytes(), prefix="tpl_")
        if prev_path and prev_path.exists()
        else None
    )

    copy_name = (payload.name.strip() if payload and payload.name else f"{tpl.name} (Copy)")[:180]
    clone = LetterheadTemplate(
        user_id=current_user.id,
        name=copy_name,
        description=tpl.description,
        file_path=new_norm,
        original_file_path=new_orig,
        original_filename=tpl.original_filename,
        original_mime_type=tpl.original_mime_type,
        preview_image_path=new_prev,
        page_width=tpl.page_width,
        page_height=tpl.page_height,
        page_size_name=tpl.page_size_name,
        orientation=tpl.orientation,
        safe_area_json=dict(tpl.safe_area_json),
        is_default=False,
    )
    db.add(clone)
    db.commit()
    db.refresh(clone)
    return serialize_template(clone, current_user.id)


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_template(
    template_id: str,
    current_user: User = Depends(require_roles("admin", "member")),
    db: Session = Depends(get_db),
) -> None:
    tpl = db.get(LetterheadTemplate, template_id)
    if not tpl:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found.")
    verify_ownership(tpl.user_id, current_user)

    storage = PrivateStorageService()
    storage.delete_file(tpl.file_path)
    if tpl.original_file_path != tpl.file_path:
        storage.delete_file(tpl.original_file_path)
    storage.delete_file(tpl.preview_image_path)

    db.delete(tpl)
    db.commit()


@router.get("/{template_id}/preview")
def preview_template_image(
    template_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    tpl = db.get(LetterheadTemplate, template_id)
    if not tpl or not tpl.preview_image_path:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template preview not found.")
    verify_ownership(tpl.user_id, current_user)
    path = PrivateStorageService().resolve_path(tpl.preview_image_path)
    if not path or not path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Preview file missing.")
    return FileResponse(path, media_type="image/png", filename=f"{tpl.id}.png")


@router.get("/{template_id}/pdf")
def get_template_pdf(
    template_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    tpl = db.get(LetterheadTemplate, template_id)
    if not tpl:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found.")
    verify_ownership(tpl.user_id, current_user)
    path = PrivateStorageService().resolve_path(tpl.file_path)
    if not path or not path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template PDF missing.")
    safe_dl = sanitize_filename(f"{tpl.name}.pdf")
    return FileResponse(path, media_type="application/pdf", filename=safe_dl)
