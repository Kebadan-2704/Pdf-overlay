import hashlib
import io
import logging
import re
import socket
import struct
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import pymupdf
from fastapi import HTTPException, UploadFile, status
from PIL import Image

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# Guard against image decompression bombs
Image.MAX_IMAGE_PIXELS = 40_000_000

ALLOWED_TEMPLATE_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg"}
ALLOWED_CONTENT_EXTENSIONS = {".pdf", ".docx", ".txt"}

MIME_ALIASES = {
    ".pdf": {"application/pdf", "application/x-pdf"},
    ".png": {"image/png"},
    ".jpg": {"image/jpeg", "image/jpg"},
    ".jpeg": {"image/jpeg", "image/jpg"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
        "application/octet-stream",
    },
    ".txt": {"text/plain", "text/csv", "application/octet-stream"},
}

PDF_FORBIDDEN_NAME_RE = re.compile(
    r"/(?:JavaScript|JS|Launch|OpenAction|AA|SubmitForm|ImportData|GoToR)(?=[\s/<>\[(\0]|$)",
    re.IGNORECASE,
)
_PDF_HEX_ESCAPE_RE = re.compile(r"#([0-9A-Fa-f]{2})")


class FileValidationError(ValueError):
    """Raised when an uploaded file fails security, type, or structural validation."""


@dataclass
class ValidatedUpload:
    safe_filename: str
    extension: str
    mime_type: str
    size_bytes: int
    sha256: str
    page_count: int = 1
    malware_scan_status: str = "skipped"
    warnings: list[str] = None

    def __post_init__(self) -> None:
        if self.warnings is None:
            self.warnings = []


def sanitize_filename(filename: Optional[str]) -> str:
    raw = Path(filename or "document").name
    cleaned = re.sub(r"[^A-Za-z0-9._ -]+", "_", raw).strip(" .")
    if not cleaned:
        cleaned = "document"
    return cleaned[:180]


async def read_upload_bounded(upload: UploadFile, max_bytes: Optional[int] = None) -> bytes:
    """Stream upload in chunks so oversized files fail immediately without exhausting RAM."""
    limit = max_bytes or get_settings().max_upload_bytes
    chunks: list[bytes] = []
    total = 0
    chunk_size = 65536
    while True:
        chunk = await upload.read(chunk_size)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File exceeds the maximum upload limit of {limit // (1024 * 1024)} MB.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _decode_pdf_hex_names(obj_str: str) -> str:
    return _PDF_HEX_ESCAPE_RE.sub(lambda m: chr(int(m.group(1), 16)), obj_str)


def scan_bytes_with_clamav(data: bytes) -> str:
    settings = get_settings()
    if not settings.CLAMAV_ENABLED:
        return "disabled"

    try:
        with socket.create_connection(
            (settings.CLAMAV_HOST, settings.CLAMAV_PORT), timeout=10
        ) as sock:
            sock.sendall(b"zINSTREAM\0")
            chunk_size = 65536
            for i in range(0, len(data), chunk_size):
                chunk = data[i : i + chunk_size]
                sock.sendall(struct.pack("!I", len(chunk)) + chunk)
            sock.sendall(struct.pack("!I", 0))
            response = sock.recv(4096).decode("utf-8", errors="replace").strip()
            if "FOUND" in response:
                raise FileValidationError("Uploaded file failed malware inspection.")
            if "OK" not in response:
                raise FileValidationError("Malware scanner returned an unexpected status.")
            return "clean"
    except FileValidationError:
        raise
    except OSError as exc:
        logger.warning("ClamAV daemon unreachable: %s", exc.__class__.__name__)
        raise FileValidationError(
            "Malware scanning is required by configuration but the scanner service is unavailable."
        ) from exc


def _validate_pdf_bytes(data: bytes, max_pages: int) -> tuple[int, list[str]]:
    if not data.lstrip().startswith(b"%PDF-"):
        raise FileValidationError("Invalid PDF signature. File header does not match %PDF-.")

    warnings: list[str] = []
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise FileValidationError("Could not parse PDF file. The document appears corrupted.") from exc

    try:
        if doc.needs_pass or doc.is_encrypted:
            raise FileValidationError(
                "Password-protected or encrypted PDFs are not supported. Please unlock the PDF first."
            )

        page_count = doc.page_count
        if page_count <= 0:
            raise FileValidationError("PDF contains zero pages.")
        if page_count > max_pages:
            raise FileValidationError(
                f"PDF exceeds the maximum allowed page limit ({page_count} > {max_pages})."
            )

        # Inspect every PDF object dictionary (no 2000-object cap) with hex-escape normalization
        xref_len = doc.xref_length()
        for xref in range(1, xref_len):
            try:
                obj_str = doc.xref_object(xref, compressed=False)
            except Exception:
                continue
            normalized = _decode_pdf_hex_names(obj_str)
            if PDF_FORBIDDEN_NAME_RE.search(normalized):
                raise FileValidationError(
                    "PDF rejected: contains active JavaScript, Launch, OpenAction, or remote action tags."
                )
            if "/EmbeddedFiles" in normalized or "/RichMedia" in normalized:
                warnings.append(
                    "PDF contains embedded files or rich media annotations that will not execute."
                )

        _ = doc[0].rect
        return page_count, warnings
    finally:
        doc.close()


def _validate_image_bytes(data: bytes, ext: str) -> None:
    if ext == ".png" and not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise FileValidationError("Invalid PNG file signature.")
    if ext in {".jpg", ".jpeg"} and not data.startswith(b"\xff\xd8\xff"):
        raise FileValidationError("Invalid JPEG file signature.")

    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
        with Image.open(io.BytesIO(data)) as img2:
            w, h = img2.size
            if w <= 0 or h <= 0 or w > 15000 or h > 15000:
                raise FileValidationError("Image dimensions are outside safe processing bounds.")
    except FileValidationError:
        raise
    except Image.DecompressionBombError as exc:
        raise FileValidationError("Image exceeds decompression safety pixel limits.") from exc
    except Exception as exc:
        raise FileValidationError("Invalid or corrupted image file.") from exc


def _validate_docx_bytes(data: bytes) -> None:
    if not data.startswith(b"PK\x03\x04"):
        raise FileValidationError("Invalid DOCX signature. Expected OOXML archive.")

    max_uncompressed = 200 * 1024 * 1024
    try:
        with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
            names = set(zf.namelist())
            if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                raise FileValidationError("Archive is missing required DOCX document structure.")
            if any(name.lower().endswith("vbaproject.bin") for name in names):
                raise FileValidationError("Macro-enabled Word documents are blocked for security.")

            # Measure actual decompressed stream bytes rather than trusting spoofable zip headers
            total_uncompressed = 0
            for info in zf.infolist():
                with zf.open(info, "r") as member:
                    while True:
                        chunk = member.read(65536)
                        if not chunk:
                            break
                        total_uncompressed += len(chunk)
                        if total_uncompressed > max_uncompressed:
                            raise FileValidationError(
                                "DOCX uncompressed content exceeds safety limits."
                            )
    except FileValidationError:
        raise
    except zipfile.BadZipFile as exc:
        raise FileValidationError("Corrupted DOCX archive.") from exc


def _validate_txt_bytes(data: bytes) -> None:
    if b"\x00" in data[:4096]:
        raise FileValidationError("Binary content detected in TXT upload.")
    for encoding in ("utf-8", "utf-8-sig", "cp1252", "latin-1"):
        try:
            data.decode(encoding)
            return
        except UnicodeDecodeError:
            continue
    raise FileValidationError("TXT file encoding could not be decoded safely.")


def validate_upload_bytes(
    data: bytes,
    filename: Optional[str],
    content_type: Optional[str],
    allowed_extensions: set[str],
) -> ValidatedUpload:
    settings = get_settings()
    if not data:
        raise FileValidationError("Uploaded file is empty.")
    if len(data) > settings.max_upload_bytes:
        raise FileValidationError(
            f"File exceeds the maximum upload limit of {settings.MAX_UPLOAD_SIZE_MB} MB."
        )

    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in allowed_extensions:
        allowed_str = ", ".join(sorted(allowed_extensions))
        raise FileValidationError(
            f"Unsupported file extension '{ext or 'none'}'. Allowed types: {allowed_str}."
        )

    norm_mime = (content_type or "").split(";")[0].strip().lower()
    if norm_mime and norm_mime not in MIME_ALIASES.get(ext, set()):
        if norm_mime != "application/octet-stream":
            raise FileValidationError(
                f"MIME type '{norm_mime}' does not match file extension '{ext}'."
            )

    scan_status = scan_bytes_with_clamav(data)
    page_count = 1
    warnings: list[str] = []

    if ext == ".pdf":
        page_count, warnings = _validate_pdf_bytes(data, settings.MAX_PDF_PAGES)
        canonical_mime = "application/pdf"
    elif ext in {".png", ".jpg", ".jpeg"}:
        _validate_image_bytes(data, ext)
        canonical_mime = "image/png" if ext == ".png" else "image/jpeg"
    elif ext == ".docx":
        _validate_docx_bytes(data)
        canonical_mime = (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
    elif ext == ".txt":
        _validate_txt_bytes(data)
        canonical_mime = "text/plain"
    else:
        raise FileValidationError("Unsupported upload type.")

    sha256 = hashlib.sha256(data).hexdigest()
    return ValidatedUpload(
        safe_filename=safe_name,
        extension=ext,
        mime_type=canonical_mime,
        size_bytes=len(data),
        sha256=sha256,
        page_count=page_count,
        malware_scan_status=scan_status,
        warnings=warnings,
    )
