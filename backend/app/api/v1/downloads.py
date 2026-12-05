from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.file_security import sanitize_filename
from app.core.security import verify_signed_download_token
from app.db.session import get_db
from app.models.document import Document
from app.models.job import ProcessingJob
from app.models.template import LetterheadTemplate
from app.services.storage import PrivateStorageService

router = APIRouter(prefix="/downloads", tags=["Signed Private Downloads"])


def _verify_token_owner(token_uid: str | None, resource_user_id: str) -> None:
    if not token_uid or token_uid != resource_user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this file.",
        )


@router.get("/{token}")
def fetch_signed_private_file(token: str, db: Session = Depends(get_db)) -> FileResponse:
    payload = verify_signed_download_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Download link is invalid or has expired.",
        )

    resource_type = payload.get("rt")
    resource_id = payload.get("rid")
    token_uid = payload.get("uid")
    storage = PrivateStorageService()

    if resource_type == "template_preview":
        tpl = db.get(LetterheadTemplate, resource_id)
        if not tpl or not tpl.preview_image_path:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Preview not found.")
        _verify_token_owner(token_uid, tpl.user_id)
        abs_path = storage.resolve_path(tpl.preview_image_path)
        if not abs_path or not abs_path.exists():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File missing.")
        return FileResponse(
            abs_path,
            media_type="image/png",
            headers={"Cache-Control": "private, max-age=300"},
        )

    if resource_type == "template_pdf":
        tpl = db.get(LetterheadTemplate, resource_id)
        if not tpl:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Template not found.")
        _verify_token_owner(token_uid, tpl.user_id)
        abs_path = storage.resolve_path(tpl.file_path)
        if not abs_path or not abs_path.exists():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File missing.")
        return FileResponse(abs_path, media_type="application/pdf")

    if resource_type in {"job_preview", "job_output"}:
        job = db.get(ProcessingJob, resource_id)
        if not job:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
        _verify_token_owner(token_uid, job.user_id)
        rel_path = job.preview_path if resource_type == "job_preview" else job.output_path
        if not rel_path:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Artifact not ready.")
        abs_path = storage.resolve_path(rel_path)
        if not abs_path or not abs_path.exists():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File missing.")
        doc = db.get(Document, job.document_id)
        stem = sanitize_filename(Path(doc.original_filename).stem if doc else f"job_{job.id}")
        headers = (
            {"Content-Disposition": f'attachment; filename="{stem}_letterhead.pdf"'}
            if resource_type == "job_output"
            else {"Content-Disposition": f'inline; filename="{stem}_preview.pdf"'}
        )
        return FileResponse(abs_path, media_type="application/pdf", headers=headers)

    if resource_type == "document_source":
        doc = db.get(Document, resource_id)
        if not doc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
        _verify_token_owner(token_uid, doc.user_id)
        abs_path = storage.resolve_path(doc.file_path)
        if not abs_path or not abs_path.exists():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File missing.")
        return FileResponse(
            abs_path,
            media_type=doc.mime_type,
            filename=sanitize_filename(doc.original_filename),
        )

    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported resource type.")
