from pathlib import Path
from typing import Any, Optional

from docx import Document as DocxDocument
from docx.shared import Pt, RGBColor

from app.processors.docx_reflow import (
    DocxStructureSummary,
    SIGNATURE_LINE_PATTERNS,
    compose_docx_reflow,
)
from app.processors.pdf_overlay import OverlayCompositionResult


def _decode_text_bytes(raw_bytes: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw_bytes.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("utf-8", errors="replace")


def convert_txt_to_docx(source_txt_path: Path, output_docx_path: Path) -> Path:
    """
    Convert a plain TXT file into a structured, cleanly styled DOCX document
    preserving headings, bullet lines, paragraph breaks, and signature blocks
    before passing to Engine B (LibreOffice reflow + letterhead composition).
    """
    raw_text = _decode_text_bytes(source_txt_path.read_bytes())
    lines = raw_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")

    doc = DocxDocument()
    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Liberation Sans"
    normal_style.font.size = Pt(10.5)
    normal_style.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)

    total_lines = len(lines)
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            p = doc.add_paragraph("")
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(4)
            continue

        # Detect simple markdown-style headings or uppercase title lines
        if stripped.startswith("# "):
            p = doc.add_heading(stripped[2:].strip(), level=1)
            p.paragraph_format.keep_with_next = True
            continue
        if stripped.startswith("## "):
            p = doc.add_heading(stripped[3:].strip(), level=2)
            p.paragraph_format.keep_with_next = True
            continue
        if stripped.startswith(("- ", "* ")) and len(stripped) > 2:
            p = doc.add_paragraph(stripped[2:].strip(), style="List Bullet")
            p.paragraph_format.space_after = Pt(3)
            continue

        p = doc.add_paragraph(stripped)
        p.paragraph_format.line_spacing = 1.18
        p.paragraph_format.space_after = Pt(5)

        is_near_end = idx >= max(0, total_lines - 8)
        if SIGNATURE_LINE_PATTERNS.match(stripped) or (is_near_end and len(stripped) <= 80):
            p.paragraph_format.keep_together = True
            if idx < total_lines - 1:
                p.paragraph_format.keep_with_next = True

    output_docx_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_docx_path))
    return output_docx_path


def compose_txt_reflow(
    source_txt_path: Path,
    first_template_pdf_path: Path,
    output_pdf_path: Path,
    workdir: Path,
    continuation_template_pdf_path: Optional[Path] = None,
    settings_dict: Optional[dict[str, Any]] = None,
    template_paths_by_id: Optional[dict[str, Path]] = None,
) -> tuple[OverlayCompositionResult, DocxStructureSummary, Path]:
    structured_docx = workdir / "converted_from_txt.docx"
    convert_txt_to_docx(source_txt_path, structured_docx)
    return compose_docx_reflow(
        source_docx_path=structured_docx,
        first_template_pdf_path=first_template_pdf_path,
        output_pdf_path=output_pdf_path,
        workdir=workdir,
        continuation_template_pdf_path=continuation_template_pdf_path,
        settings_dict=settings_dict,
        template_paths_by_id=template_paths_by_id,
    )
