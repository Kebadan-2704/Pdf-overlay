from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import pymupdf

from app.processors.pdf_overlay import PageCompositionTrace


@dataclass
class ValidationResultData:
    is_valid: bool
    overall_severity: str  # "valid" | "warning" | "error"
    error_count: int
    warning_count: int
    summary: str
    issues: list[dict[str, Any]]
    page_metrics: list[dict[str, Any]]


def _rect_intersects_meaningfully(
    a: list[float],
    b: list[float],
    tolerance: float = 2.0,
) -> bool:
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    ix0 = max(ax0, bx0)
    iy0 = max(ay0, by0)
    ix1 = min(ax1, bx1)
    iy1 = min(ay1, by1)
    return (ix1 - ix0) > tolerance and (iy1 - iy0) > tolerance


def _collect_mapped_content_boxes(
    inspect_page: pymupdf.Page,
    trace: Optional[PageCompositionTrace],
) -> list[list[float]]:
    """Map individual text, image, and drawing bounding boxes into output page space."""
    pw, ph = float(inspect_page.rect.width), float(inspect_page.rect.height)
    if trace:
        tx0, ty0, tx1, ty1 = trace.content_target_rect
        sx = (tx1 - tx0) / max(pw, 1.0)
        sy = (ty1 - ty0) / max(ph, 1.0)
    else:
        tx0, ty0, sx, sy = 0.0, 0.0, 1.0, 1.0

    boxes: list[list[float]] = []
    for block in inspect_page.get_text("dict").get("blocks", []):
        bbox = block.get("bbox")
        if bbox:
            boxes.append([tx0 + bbox[0] * sx, ty0 + bbox[1] * sy, tx0 + bbox[2] * sx, ty0 + bbox[3] * sy])
    for img in inspect_page.get_image_info(xrefs=True):
        bbox = img.get("bbox")
        if bbox:
            boxes.append([tx0 + bbox[0] * sx, ty0 + bbox[1] * sy, tx0 + bbox[2] * sx, ty0 + bbox[3] * sy])
    for dr in inspect_page.get_drawings():
        r = dr.get("rect")
        if not r or (r.width >= pw * 0.94 and r.height >= ph * 0.94):
            continue
        boxes.append([tx0 + r.x0 * sx, ty0 + r.y0 * sy, tx0 + r.x1 * sx, ty0 + r.y1 * sy])
    return boxes


def validate_composed_pdf(
    output_pdf_path: Path,
    source_pdf_path: Optional[Path],
    expected_source_pages: Optional[int],
    processing_mode: str,
    safe_area_first: dict[str, Any],
    safe_area_continuation: Optional[dict[str, Any]] = None,
    page_traces: Optional[list[PageCompositionTrace]] = None,
    settings_dict: Optional[dict[str, Any]] = None,
    safe_areas_by_template_id: Optional[dict[str, dict[str, Any]]] = None,
) -> ValidationResultData:
    """
    Validate composed output PDF geometrically and structurally.
    Inspects pre-overlay source/reflow PDF for blank/font/readability diagnostics so
    the letterhead underlay never pollutes document validation.
    """
    issues: list[dict[str, Any]] = []
    page_metrics: list[dict[str, Any]] = []
    cfg = settings_dict or {}
    placement_mode = cfg.get("placement_mode", "fit_safe_area")

    if not output_pdf_path.exists():
        return ValidationResultData(
            is_valid=False,
            overall_severity="error",
            error_count=1,
            warning_count=0,
            summary="Output PDF file was not created.",
            issues=[
                {
                    "code": "OUTPUT_MISSING",
                    "severity": "error",
                    "page_number": None,
                    "message": "Generated PDF output file is missing.",
                    "suggestion": "Reprocess the job and inspect worker logs.",
                }
            ],
            page_metrics=[],
        )

    try:
        out_doc = pymupdf.open(str(output_pdf_path))
    except Exception as exc:
        return ValidationResultData(
            is_valid=False,
            overall_severity="error",
            error_count=1,
            warning_count=0,
            summary="Generated output PDF could not be opened for verification.",
            issues=[
                {
                    "code": "OUTPUT_UNREADABLE",
                    "severity": "error",
                    "page_number": None,
                    "message": f"Rendering verification failed to open output PDF: {exc.__class__.__name__}.",
                    "suggestion": "Check input document structure and reprocess.",
                }
            ],
            page_metrics=[],
        )

    src_doc = None
    if source_pdf_path and source_pdf_path.exists() and source_pdf_path.suffix.lower() == ".pdf":
        try:
            src_doc = pymupdf.open(str(source_pdf_path))
        except Exception:
            src_doc = None

    try:
        out_pages = out_doc.page_count
        if out_pages == 0:
            issues.append(
                {
                    "code": "NO_OUTPUT_PAGES",
                    "severity": "error",
                    "page_number": None,
                    "message": "Output PDF contains 0 pages.",
                    "suggestion": "Verify input document has printable content.",
                }
            )

        if processing_mode == "pdf_overlay" and expected_source_pages is not None:
            if out_pages < expected_source_pages:
                issues.append(
                    {
                        "code": "MISSING_PAGES",
                        "severity": "error",
                        "page_number": None,
                        "message": (
                            f"Expected {expected_source_pages} pages from source PDF, "
                            f"but output contains {out_pages}."
                        ),
                        "suggestion": "Reprocess the document; source pages appear missing.",
                    }
                )

        trace_map = {t.page_number: t for t in (page_traces or [])}
        seen_dimensions: set[tuple[int, int]] = set()

        for idx in range(out_pages):
            page_num = idx + 1
            page = out_doc[idx]
            pw, ph = float(page.rect.width), float(page.rect.height)
            orientation = "portrait" if ph >= pw else "landscape"
            seen_dimensions.add((round(pw), round(ph)))

            trace = trace_map.get(page_num)
            eff_scale = trace.effective_scale if trace else float(cfg.get("content_scale", 1.0))

            # Inspect source PDF (PDF Overlay) OR pre-overlay LibreOffice PDF (Smart Reflow)
            inspect_page = src_doc[idx] if (src_doc and idx < src_doc.page_count) else page
            text_dict = inspect_page.get_text("dict")
            blocks = text_dict.get("blocks", [])
            drawings = inspect_page.get_drawings()
            images = inspect_page.get_image_info(xrefs=True)

            min_font_size: Optional[float] = None
            text_block_count = 0
            for b in blocks:
                if b.get("type", 0) == 0:
                    text_block_count += 1
                    for line in b.get("lines", []):
                        for span in line.get("spans", []):
                            sz = float(span.get("size", 0.0))
                            if sz > 0:
                                scaled_sz = sz * eff_scale
                                min_font_size = (
                                    scaled_sz if min_font_size is None else min(min_font_size, scaled_sz)
                                )

            unembedded_fonts: list[str] = []
            for font_tuple in inspect_page.get_fonts(full=True):
                ext = str(font_tuple[1] or "").lower()
                basefont = str(font_tuple[3] or "Unknown")
                if ext in ("", "n/a") and basefont not in {
                    "Helvetica",
                    "Helvetica-Bold",
                    "Helvetica-Oblique",
                    "Helvetica-BoldOblique",
                    "Times-Roman",
                    "Times-Bold",
                    "Times-Italic",
                    "Times-BoldItalic",
                    "Courier",
                    "Courier-Bold",
                    "Symbol",
                    "ZapfDingbats",
                }:
                    unembedded_fonts.append(basefont)

            if unembedded_fonts:
                unique_missing = sorted(set(unembedded_fonts))[:5]
                issues.append(
                    {
                        "code": "MISSING_UNEMBEDDED_FONTS",
                        "severity": "warning",
                        "page_number": page_num,
                        "message": f"Unembedded fonts detected on page {page_num}: {', '.join(unique_missing)}.",
                        "suggestion": "Embed fonts in the source PDF or DOCX to guarantee consistent rendering.",
                    }
                )

            if min_font_size is not None and min_font_size < 5.5:
                issues.append(
                    {
                        "code": "POTENTIALLY_UNREADABLE_TEXT",
                        "severity": "warning",
                        "page_number": page_num,
                        "message": (
                            f"Page {page_num} contains text scaled down to {min_font_size:.1f}pt, "
                            "which may be hard to read in print."
                        ),
                        "suggestion": "Increase content scale or reduce safe margins if space permits.",
                    }
                )

            if eff_scale < 0.65 or eff_scale > 1.35:
                issues.append(
                    {
                        "code": "UNUSUAL_SCALING",
                        "severity": "warning",
                        "page_number": page_num,
                        "message": (
                            f"Page {page_num} applied an effective scale of {eff_scale:.2f}x "
                            "(recommended range 0.65x–1.35x)."
                        ),
                        "suggestion": "Verify page size orientation or switch to Smart Reflow for editable documents.",
                    }
                )

            is_scanned_like = (
                processing_mode == "pdf_overlay"
                and text_block_count == 0
                and len(images) >= 1
                and len(drawings) < 10
            )
            if is_scanned_like:
                full_img = any(
                    ((im["bbox"][2] - im["bbox"][0]) * (im["bbox"][3] - im["bbox"][1]))
                    >= 0.55 * (inspect_page.rect.width * inspect_page.rect.height)
                    for im in images
                    if im.get("bbox")
                )
                if full_img:
                    issues.append(
                        {
                            "code": "SCANNED_PDF_DETECTED",
                            "severity": "warning",
                            "page_number": page_num,
                            "message": (
                                f"Page {page_num} appears to be a scanned raster image without selectable OCR text."
                            ),
                            "suggestion": "Scanned appearance is preserved; opaque white scan backgrounds may mask watermarks.",
                        }
                    )

            non_bg_drawings = [
                d
                for d in drawings
                if not (
                    d.get("rect")
                    and d["rect"].width >= inspect_page.rect.width * 0.94
                    and d["rect"].height >= inspect_page.rect.height * 0.94
                )
            ]
            is_blank = text_block_count == 0 and len(images) == 0 and len(non_bg_drawings) == 0
            if is_blank:
                issues.append(
                    {
                        "code": "BLANK_PAGE",
                        "severity": "warning",
                        "page_number": page_num,
                        "message": f"Page {page_num} contains no visible document content.",
                        "suggestion": "Remove trailing blank breaks or adjust margins.",
                    }
                )

            # Resolve active safe area including per-page override template
            active_safe: dict[str, Any] = {}
            if trace and trace.used_template_id and safe_areas_by_template_id:
                active_safe = safe_areas_by_template_id.get(trace.used_template_id) or {}
            if not active_safe:
                active_safe = (
                    safe_area_continuation
                    if (page_num > 1 and safe_area_continuation)
                    else safe_area_first
                ) or {}

            header_h = float(active_safe.get("header_height", active_safe.get("top", 100.0) - 4.0))
            footer_h = float(active_safe.get("footer_height", active_safe.get("bottom", 85.0) - 4.0))
            protected_zones = list(active_safe.get("protected_zones") or [])

            if trace:
                ink_x0, ink_y0, ink_x1, ink_y1 = trace.content_ink_rect
                if trace.clipped_sides or ink_x0 < -1.0 or ink_y0 < -1.0 or ink_x1 > pw + 1.0 or ink_y1 > ph + 1.0:
                    issues.append(
                        {
                            "code": "OUTSIDE_PAGE_BOUNDARIES",
                            "severity": "error",
                            "page_number": page_num,
                            "message": (
                                f"Page {page_num} content extends outside page boundaries "
                                f"({ink_x0:.1f}, {ink_y0:.1f})–({ink_x1:.1f}, {ink_y1:.1f})."
                            ),
                            "suggestion": "Select 'Fit safely inside margins' or reduce content scale.",
                            "bbox": [
                                max(0.0, ink_x0),
                                max(0.0, ink_y0),
                                min(pw, ink_x1),
                                min(ph, ink_y1),
                            ],
                        }
                    )

                if header_h > 0 and ink_y0 < header_h - 1.5:
                    overlap_depth = header_h - ink_y0
                    issues.append(
                        {
                            "code": "HEADER_COLLISION",
                            "severity": "error" if (overlap_depth > 8.0 or placement_mode != "fit_safe_area") else "warning",
                            "page_number": page_num,
                            "message": (
                                f"Page {page_num} content top ({ink_y0:.1f}pt) overlaps the protected "
                                f"letterhead header region (0–{header_h:.1f}pt)."
                            ),
                            "suggestion": "Increase top safe margin or adjust vertical offset downward.",
                            "bbox": [max(0.0, ink_x0), max(0.0, ink_y0), min(pw, ink_x1), min(ink_y1, header_h)],
                        }
                    )

                footer_top = ph - footer_h
                if footer_h > 0 and ink_y1 > footer_top + 1.5:
                    overlap_depth = ink_y1 - footer_top
                    issues.append(
                        {
                            "code": "FOOTER_COLLISION",
                            "severity": "error" if (overlap_depth > 8.0 or placement_mode != "fit_safe_area") else "warning",
                            "page_number": page_num,
                            "message": (
                                f"Page {page_num} content bottom ({ink_y1:.1f}pt) overlaps the protected "
                                f"letterhead footer region ({footer_top:.1f}–{ph:.1f}pt)."
                            ),
                            "suggestion": "Increase bottom safe margin, reduce content scale, or use 'Fit safely inside margins'.",
                            "bbox": [max(0.0, ink_x0), max(ink_y0, footer_top), min(pw, ink_x1), min(ph, ink_y1)],
                        }
                    )

                content_boxes = _collect_mapped_content_boxes(inspect_page, trace)
                for pz in protected_zones:
                    label = str(pz.get("label", "Protected Zone"))
                    if label in ("Header Region", "Footer Region"):
                        continue
                    pz_box = [
                        float(pz.get("x", 0.0)),
                        float(pz.get("y", 0.0)),
                        float(pz.get("x", 0.0)) + float(pz.get("width", 0.0)),
                        float(pz.get("y", 0.0)) + float(pz.get("height", 0.0)),
                    ]
                    if any(_rect_intersects_meaningfully(cb, pz_box) for cb in content_boxes):
                        issues.append(
                            {
                                "code": "PROTECTED_ZONE_OVERLAP",
                                "severity": "warning",
                                "page_number": page_num,
                                "message": f"Page {page_num} content overlaps protected region '{label}'.",
                                "suggestion": "Adjust margins or offset to keep content clear of protected branding.",
                                "bbox": pz_box,
                            }
                        )

                src_ratio = trace.source_width / max(trace.source_height, 1.0)
                out_ratio = pw / max(ph, 1.0)
                if abs(src_ratio - out_ratio) > 0.18:
                    issues.append(
                        {
                            "code": "PAGE_DIMENSION_MISMATCH",
                            "severity": "warning",
                            "page_number": page_num,
                            "message": (
                                f"Page {page_num} source aspect ratio ({trace.source_width:.0f}x{trace.source_height:.0f}) "
                                f"differs from output ({pw:.0f}x{ph:.0f})."
                            ),
                            "suggestion": "Check orientation setting or choose 'Keep content'.",
                        }
                    )

            try:
                _ = page.get_pixmap(dpi=36, alpha=False)
            except Exception as render_exc:
                issues.append(
                    {
                        "code": "RENDERING_ERROR",
                        "severity": "error",
                        "page_number": page_num,
                        "message": f"Page {page_num} failed preview rasterization: {render_exc.__class__.__name__}.",
                        "suggestion": "Inspect source document objects on this page.",
                    }
                )

            page_metrics.append(
                {
                    "page_number": page_num,
                    "width": round(pw, 2),
                    "height": round(ph, 2),
                    "orientation": orientation,
                    "text_block_count": text_block_count,
                    "image_count": len(images),
                    "drawing_count": len(non_bg_drawings),
                    "is_blank": is_blank,
                    "has_unembedded_fonts": len(unembedded_fonts) > 0,
                    "min_font_size": round(min_font_size, 2) if min_font_size else None,
                    "effective_scale": round(eff_scale, 4),
                }
            )

        if len(seen_dimensions) > 1:
            issues.append(
                {
                    "code": "MIXED_OUTPUT_DIMENSIONS",
                    "severity": "warning",
                    "page_number": None,
                    "message": "Generated PDF pages have mixed dimensions across pages.",
                    "suggestion": "Set an explicit output page size (e.g. A4) for uniform print output.",
                }
            )

        error_count = sum(1 for i in issues if i["severity"] == "error")
        warning_count = sum(1 for i in issues if i["severity"] == "warning")
        is_valid = error_count == 0
        if error_count > 0:
            overall_severity = "error"
            summary = f"Validation flagged {error_count} error(s) and {warning_count} warning(s) across {out_pages} page(s)."
        elif warning_count > 0:
            overall_severity = "warning"
            summary = f"Generated {out_pages} page(s) with {warning_count} warning(s) requiring review."
        else:
            overall_severity = "valid"
            summary = f"All {out_pages} page(s) passed boundary, safe-zone, font, and readability checks."

        return ValidationResultData(
            is_valid=is_valid,
            overall_severity=overall_severity,
            error_count=error_count,
            warning_count=warning_count,
            summary=summary,
            issues=issues,
            page_metrics=page_metrics,
        )
    finally:
        if src_doc is not None:
            src_doc.close()
        out_doc.close()
