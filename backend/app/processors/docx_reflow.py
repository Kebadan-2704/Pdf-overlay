import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from docx import Document as DocxDocument
from docx.enum.section import WD_ORIENT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Pt

from app.core.config import get_settings
from app.processors.letterhead import resolve_page_dimensions
from app.processors.pdf_overlay import OverlayCompositionResult, compose_pdf_overlay

SIGNATURE_LINE_PATTERNS = re.compile(
    r"^(thank(s|ing)\s+you|yours\s+(faithfully|sincerely|truly)|"
    r"for\s+.{2,60}(?:ltd\.?|limited|llc|inc\.?|corp\.?|pvt\.?\s*ltd\.?)|"
    r"authorized\s+signatory|authorised\s+signatory|signature\s*:?|name\s*:|"
    r"designation\s*:|date\s*:|place\s*:|seal\s*:|stamp\s*:?)",
    re.IGNORECASE,
)


class LibreOfficeUnavailableError(RuntimeError):
    """Raised when LibreOffice headless binary cannot be found or executed."""


def find_libreoffice_binary() -> Optional[Path]:
    settings = get_settings()
    if settings.LIBREOFFICE_PATH:
        p = Path(settings.LIBREOFFICE_PATH)
        if p.exists():
            return p

    # Desktop offline installer bundles LibreOffice alongside the executable
    bundled_roots: list[Path] = []
    if getattr(sys, "frozen", False):
        bundled_roots.append(Path(sys.executable).resolve().parent)
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            bundled_roots.append(Path(meipass))
    for root in bundled_roots:
        bundled_soffice = root / "libreoffice" / "program" / "soffice.exe"
        if bundled_soffice.exists():
            return bundled_soffice

    for candidate in ("soffice", "libreoffice"):
        resolved = shutil.which(candidate)
        if resolved:
            return Path(resolved)

    windows_candidates = [
        Path(r"C:\Program Files\LibreOffice\program\soffice.exe"),
        Path(r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"),
        Path.home() / "AppData" / "Local" / "Programs" / "LibreOffice" / "program" / "soffice.exe",
    ]
    for path in windows_candidates:
        if path.exists():
            return path
    return None


def _ensure_cant_split(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    if tr_pr.find(qn("w:cantSplit")) is None:
        tr_pr.append(OxmlElement("w:cantSplit"))


def _ensure_tbl_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    if tr_pr.find(qn("w:tblHeader")) is None:
        tr_pr.append(OxmlElement("w:tblHeader"))


def _set_cell_margins_if_missing(table) -> None:
    tbl_pr = table._tbl.tblPr
    if tbl_pr is not None and tbl_pr.find(qn("w:tblCellMar")) is None:
        cell_mar = parse_xml(
            f'<w:tblCellMar {nsdecls("w")}>'
            '<w:top w:w="70" w:type="dxa"/>'
            '<w:left w:w="100" w:type="dxa"/>'
            '<w:bottom w:w="70" w:type="dxa"/>'
            '<w:right w:w="100" w:type="dxa"/>'
            "</w:tblCellMar>"
        )
        tbl_pr.append(cell_mar)


@dataclass
class DocxStructureSummary:
    paragraph_count: int
    table_count: int
    image_count: int
    fonts_used: list[str]
    signature_blocks_protected: int


def prepare_docx_for_letterhead(
    source_docx_path: Path,
    prepared_docx_path: Path,
    page_width_pt: float,
    page_height_pt: float,
    orientation: str,
    margin_top_pt: float,
    margin_bottom_pt: float,
    margin_left_pt: float,
    margin_right_pt: float,
) -> DocxStructureSummary:
    """
    Parse DOCX preserving styles, tables, fonts, and embedded images while injecting
    letterhead-safe page dimensions, header/footer reservations, repeating table headers,
    and keep-together signature blocks.
    """
    doc = DocxDocument(str(source_docx_path))

    # Configure page dimensions and reserved margins across every section
    for section in doc.sections:
        if orientation == "landscape" and page_width_pt < page_height_pt:
            w_pt, h_pt = page_height_pt, page_width_pt
        elif orientation == "portrait" and page_width_pt > page_height_pt:
            w_pt, h_pt = page_height_pt, page_width_pt
        else:
            w_pt, h_pt = page_width_pt, page_height_pt

        section.orientation = WD_ORIENT.LANDSCAPE if w_pt > h_pt else WD_ORIENT.PORTRAIT
        section.page_width = Pt(w_pt)
        section.page_height = Pt(h_pt)

        # Ensure margins always leave viable printable body area
        max_vert = max(h_pt - 120.0, 40.0)
        max_horiz = max(w_pt - 120.0, 40.0)
        m_top = min(max(margin_top_pt, 18.0), max_vert * 0.55)
        m_bot = min(max(margin_bottom_pt, 18.0), max_vert * 0.55)
        m_left = min(max(margin_left_pt, 18.0), max_horiz * 0.45)
        m_right = min(max(margin_right_pt, 18.0), max_horiz * 0.45)

        section.top_margin = Pt(m_top)
        section.bottom_margin = Pt(m_bot)
        section.left_margin = Pt(m_left)
        section.right_margin = Pt(m_right)
        section.header_distance = Pt(12.0)
        section.footer_distance = Pt(12.0)

        # Clear existing Word headers/footers so they never collide with the PDF letterhead
        for hf in (
            section.header,
            section.footer,
            section.first_page_header,
            section.first_page_footer,
            section.even_page_header,
            section.even_page_footer,
        ):
            hf.is_linked_to_previous = False
            for p in list(hf.paragraphs):
                p._element.getparent().remove(p._element)
            for t in list(hf.tables):
                t._element.getparent().remove(t._element)

    fonts_used: set[str] = set()
    signature_protected = 0
    paragraphs = doc.paragraphs

    # Keep headings with next paragraph and keep trailing signature blocks together
    total_p = len(paragraphs)
    for idx, para in enumerate(paragraphs):
        text = (para.text or "").strip()
        style_name = (para.style.name if para.style else "") or ""

        if "Heading" in style_name or "Title" in style_name:
            para.paragraph_format.keep_with_next = True

        for run in para.runs:
            if run.font and run.font.name:
                fonts_used.add(run.font.name)

        # Detect signature lines (especially near end of document or explicit signature phrases)
        is_near_end = idx >= max(0, total_p - 8)
        if text and (SIGNATURE_LINE_PATTERNS.match(text) or (is_near_end and len(text) <= 85)):
            para.paragraph_format.keep_together = True
            if idx < total_p - 1 and SIGNATURE_LINE_PATTERNS.match(text):
                para.paragraph_format.keep_with_next = True
                signature_protected += 1

    # Preserve tables, add repeating header rows, and prevent row splits across pages
    for table in doc.tables:
        _set_cell_margins_if_missing(table)
        for r_idx, row in enumerate(table.rows):
            _ensure_cant_split(row)
            if r_idx == 0 and len(table.rows) > 1:
                _ensure_tbl_header(row)
            for cell in row.cells:
                for p in cell.paragraphs:
                    for run in p.runs:
                        if run.font and run.font.name:
                            fonts_used.add(run.font.name)

    image_count = len(doc.inline_shapes)
    prepared_docx_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(prepared_docx_path))

    return DocxStructureSummary(
        paragraph_count=len(paragraphs),
        table_count=len(doc.tables),
        image_count=image_count,
        fonts_used=sorted(fonts_used),
        signature_blocks_protected=signature_protected,
    )


def _prepare_warm_lo_profile(profile_dir: Path) -> Path | None:
    """Seed per-job LibreOffice profile from a cached warm profile to skip first-run setup."""
    try:
        warm_root = get_settings().storage_path / ".lo_warm_profile"
        if (warm_root / ".ready").is_file():
            shutil.copytree(warm_root, profile_dir, dirs_exist_ok=True)
            (profile_dir / ".ready").unlink(missing_ok=True)
            return warm_root
        return warm_root
    except Exception:
        return None


def _save_warm_lo_profile(warm_root: Path | None, profile_dir: Path) -> None:
    if not warm_root or (warm_root / ".ready").is_file() or not profile_dir.is_dir():
        return
    try:
        tmp_stage = warm_root.parent / f".lo_warm_tmp_{os.getpid()}"
        if tmp_stage.exists():
            shutil.rmtree(tmp_stage, ignore_errors=True)
        shutil.copytree(profile_dir, tmp_stage, dirs_exist_ok=True)
        (tmp_stage / ".ready").write_text("1", encoding="utf-8")
        if not warm_root.exists():
            tmp_stage.replace(warm_root)
        else:
            shutil.rmtree(tmp_stage, ignore_errors=True)
    except Exception:
        pass


def render_docx_with_libreoffice(
    prepared_docx_path: Path,
    workdir: Path,
    timeout_seconds: int = 120,
) -> Path:
    soffice = find_libreoffice_binary()
    if not soffice:
        raise LibreOfficeUnavailableError(
            "LibreOffice headless (soffice) is not installed or could not be located on this host."
        )

    profile_dir = (workdir / "lo_profile").resolve()
    out_dir = (workdir / "lo_out").resolve()
    profile_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    warm_root = _prepare_warm_lo_profile(profile_dir)

    user_installation = profile_dir.as_uri()
    cmd = [
        str(soffice),
        "--headless",
        "--nologo",
        "--nodefault",
        "--nolockcheck",
        "--norestore",
        "--nofirststartwizard",
        f"-env:UserInstallation={user_installation}",
        "--convert-to",
        "pdf:writer_pdf_Export",
        "--outdir",
        str(out_dir),
        str(prepared_docx_path.resolve()),
    ]

    env = os.environ.copy()
    env["HOME"] = str(profile_dir)

    popen_kwargs: dict[str, Any] = {}
    if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW"):
        popen_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    try:
        proc = subprocess.run(
            cmd,
            cwd=str(workdir),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
            **popen_kwargs,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            f"LibreOffice conversion timed out after {timeout_seconds} seconds."
        ) from exc

    expected_pdf = out_dir / f"{prepared_docx_path.stem}.pdf"
    if proc.returncode != 0 or not expected_pdf.exists():
        stderr_snippet = (proc.stderr or proc.stdout or "").strip()[:400]
        raise RuntimeError(
            f"LibreOffice PDF rendering failed (exit={proc.returncode}): {stderr_snippet or 'unknown error'}"
        )

    _save_warm_lo_profile(warm_root, profile_dir)
    return expected_pdf


def resolve_reflow_layout(
    first_template_pdf_path: Path,
    cfg: dict[str, Any],
) -> tuple[float, float, str, float, float, float, float]:
    """Compute target page size, orientation, and safe margins for Smart Reflow."""
    import pymupdf

    with pymupdf.open(str(first_template_pdf_path)) as tpl_doc:
        tpl_w = float(tpl_doc[0].rect.width)
        tpl_h = float(tpl_doc[0].rect.height)

    page_size = cfg.get("page_size", "match_template")
    orientation = cfg.get("orientation", "auto")
    if page_size == "match_template" or page_size == "keep_content":
        target_w, target_h = tpl_w, tpl_h
        if orientation == "portrait" and target_w > target_h:
            target_w, target_h = target_h, target_w
        elif orientation == "landscape" and target_h > target_w:
            target_w, target_h = target_h, target_w
    else:
        eff_orient = "portrait" if orientation == "auto" else orientation
        target_w, target_h = resolve_page_dimensions(
            page_size=page_size,
            orientation=eff_orient,
            custom_width=cfg.get("custom_width"),
            custom_height=cfg.get("custom_height"),
            fallback_width=tpl_w,
            fallback_height=tpl_h,
        )

    eff_orient = "landscape" if target_w > target_h else "portrait"
    margin_top = float(cfg.get("margin_top", 116.0))
    margin_bottom = float(cfg.get("margin_bottom", 112.0))
    margin_left = float(cfg.get("margin_left", 45.0))
    margin_right = float(cfg.get("margin_right", 45.0))
    return target_w, target_h, eff_orient, margin_top, margin_bottom, margin_left, margin_right


def compose_docx_reflow(
    source_docx_path: Path,
    first_template_pdf_path: Path,
    output_pdf_path: Path,
    workdir: Path,
    continuation_template_pdf_path: Optional[Path] = None,
    settings_dict: Optional[dict[str, Any]] = None,
    template_paths_by_id: Optional[dict[str, Path]] = None,
) -> tuple[OverlayCompositionResult, DocxStructureSummary, Path]:
    """
    Engine B — Smart Document Reflow for DOCX.
    Applies safe margins/header-footer reservations in DOCX, renders pagination via
    LibreOffice Writer, then composites the letterhead vector background underneath.
    """
    cfg = dict(settings_dict or {})
    settings = get_settings()

    (
        target_w,
        target_h,
        eff_orient,
        margin_top,
        margin_bottom,
        margin_left,
        margin_right,
    ) = resolve_reflow_layout(first_template_pdf_path, cfg)

    prepared_docx = workdir / "prepared_reflow.docx"
    summary = prepare_docx_for_letterhead(
        source_docx_path=source_docx_path,
        prepared_docx_path=prepared_docx,
        page_width_pt=target_w,
        page_height_pt=target_h,
        orientation=eff_orient,
        margin_top_pt=margin_top,
        margin_bottom_pt=margin_bottom,
        margin_left_pt=margin_left,
        margin_right_pt=margin_right,
    )

    rendered_pdf = render_docx_with_libreoffice(
        prepared_docx_path=prepared_docx,
        workdir=workdir,
        timeout_seconds=settings.PROCESSING_TIMEOUT_SECONDS,
    )

    # Because LibreOffice already paginated inside exact reserved margins,
    # place the rendered pages 1:1 inside the full page unless user explicitly scaled/offset.
    reflow_overlay_cfg = dict(cfg)
    reflow_overlay_cfg["placement_mode"] = "contain_page"
    result = compose_pdf_overlay(
        content_pdf_path=rendered_pdf,
        first_template_pdf_path=first_template_pdf_path,
        output_pdf_path=output_pdf_path,
        continuation_template_pdf_path=continuation_template_pdf_path,
        settings_dict=reflow_overlay_cfg,
        template_paths_by_id=template_paths_by_id,
    )
    return result, summary, rendered_pdf
