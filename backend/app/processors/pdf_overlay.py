import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import pymupdf

from app.processors.letterhead import detect_page_size_name, resolve_page_dimensions

_WHITE_COLOR_BYTES = (
    rb"(?:1(?:\.0+)?\s+1(?:\.0+)?\s+1(?:\.0+)?\s+rg|"
    rb"1(?:\.0+)?\s+g|"
    rb"0(?:\.0+)?\s+0(?:\.0+)?\s+0(?:\.0+)?\s+0(?:\.0+)?\s+k)"
)
_POLY_CMD_BYTES = rb"(?:[\d.\-]+\s+){2}m\s+(?:(?:[\d.\-]+\s+){2}l\s+){2,6}h"

# Support both PDF operator orderings:
# 1) <color> <path> f   (ReportLab, PDFium, Word)
# 2) <path> <color> f   (PyMuPDF draw_rect, Skia, Cairo)
_WHITE_BG_PATH_RE = re.compile(
    rb"((?:"
    + _WHITE_COLOR_BYTES
    + rb"\s+"
    + _POLY_CMD_BYTES
    + rb"|"
    + _POLY_CMD_BYTES
    + rb"\s+"
    + _WHITE_COLOR_BYTES
    + rb")\s*)(f\*?|F)(?=\s|$)",
)
_WHITE_BG_RE_RE = re.compile(
    rb"(?P<prefix>"
    + _WHITE_COLOR_BYTES
    + rb"\s+[\d.\-]+\s+[\d.\-]+\s+(?P<w1>[\d.\-]+)\s+(?P<h1>[\d.\-]+)\s+re(?:\s+h)?\s*|"
    + rb"[\d.\-]+\s+[\d.\-]+\s+(?P<w2>[\d.\-]+)\s+(?P<h2>[\d.\-]+)\s+re(?:\s+h)?\s+"
    + _WHITE_COLOR_BYTES
    + rb"\s*)(?P<fillop>f\*?|F)(?=\s|$)",
)


def _replace_full_page_rect_fill(
    stream: bytes, min_w: float, min_h: float, enforce_dims: bool
) -> tuple[bytes, int]:
    replaced = 0

    def _sub_cb(match: re.Match[bytes]) -> bytes:
        nonlocal replaced
        if replaced > 0:
            return match.group(0)
        if enforce_dims:
            w_raw = match.group("w1") or match.group("w2") or b"0"
            h_raw = match.group("h1") or match.group("h2") or b"0"
            if abs(float(w_raw)) < min_w or abs(float(h_raw)) < min_h:
                return match.group(0)
        replaced += 1
        return match.group("prefix") + b"n"

    updated = _WHITE_BG_RE_RE.sub(_sub_cb, stream)
    return updated, replaced


def _strip_full_page_white_background(doc: pymupdf.Document, page_index: int) -> None:
    """
    Neutralize full-page opaque white background fill rectangles ('f' -> 'n') across page
    streams and referenced Form XObjects in an in-memory working copy while keeping all
    table shading, highlights, and vector text intact.
    """
    page = doc[page_index]
    pw, ph = float(page.rect.width), float(page.rect.height)
    has_full_white_bg = False
    for drawing in page.get_drawings():
        r = drawing.get("rect")
        fill = drawing.get("fill")
        stroke = drawing.get("color")
        if (
            r
            and fill is not None
            and stroke is None
            and all(c >= 0.98 for c in fill[:3])
            and r.width >= pw * 0.88
            and r.height >= ph * 0.88
        ):
            has_full_white_bg = True
            break

    if not has_full_white_bg:
        return

    candidate_xrefs = list(page.get_contents())
    for xo in page.get_xobjects():
        try:
            candidate_xrefs.append(int(xo[0]))
        except Exception:
            continue

    min_w, min_h = pw * 0.85, ph * 0.85
    for enforce_dims in (True, False):
        for xref in candidate_xrefs:
            try:
                stream = doc.xref_stream(xref)
            except Exception:
                continue
            if not stream:
                continue
            updated, n_hits = _replace_full_page_rect_fill(
                stream, min_w=min_w, min_h=min_h, enforce_dims=enforce_dims
            )
            if n_hits == 0 and not enforce_dims:
                updated, n_hits = _WHITE_BG_PATH_RE.subn(rb"\1n", stream, count=1)
            if n_hits > 0:
                doc.update_stream(xref, updated)
                return


def measure_page_ink_bbox(page: pymupdf.Page) -> Optional[pymupdf.Rect]:
    """Measure the bounding box of visible ink (text, drawings, non-white-bg images)."""
    pw, ph = float(page.rect.width), float(page.rect.height)
    xs0, ys0, xs1, ys1 = [], [], [], []

    for block in page.get_text("dict").get("blocks", []):
        bbox = block.get("bbox")
        if not bbox:
            continue
        x0, y0, x1, y1 = bbox
        if x1 > x0 and y1 > y0:
            xs0.append(max(0.0, x0))
            ys0.append(max(0.0, y0))
            xs1.append(min(pw, x1))
            ys1.append(min(ph, y1))

    for drawing in page.get_drawings():
        r = drawing.get("rect")
        if not r:
            continue
        if r.width >= pw * 0.94 and r.height >= ph * 0.94:
            fill = drawing.get("fill")
            if fill is not None and all(c >= 0.97 for c in fill[:3]):
                continue
        if r.width <= 0.1 and r.height <= 0.1:
            continue
        xs0.append(max(0.0, r.x0))
        ys0.append(max(0.0, r.y0))
        xs1.append(min(pw, r.x1))
        ys1.append(min(ph, r.y1))

    for img_info in page.get_image_info(xrefs=True):
        bbox = img_info.get("bbox")
        if not bbox:
            continue
        x0, y0, x1, y1 = bbox
        xs0.append(max(0.0, x0))
        ys0.append(max(0.0, y0))
        xs1.append(min(pw, x1))
        ys1.append(min(ph, y1))

    if not xs0:
        return None
    return pymupdf.Rect(min(xs0), min(ys0), max(xs1), max(ys1))


@dataclass
class PageCompositionTrace:
    page_number: int
    source_width: float
    source_height: float
    source_rotation: int
    output_width: float
    output_height: float
    effective_scale: float
    content_target_rect: list[float]
    content_ink_rect: list[float]
    safe_rect: list[float]
    clipped_sides: list[str] = field(default_factory=list)
    used_template_id: Optional[str] = None


@dataclass
class OverlayCompositionResult:
    output_path: Path
    page_count: int
    page_traces: list[PageCompositionTrace]


def _apply_vector_opacity_to_underlay(
    output_doc: pymupdf.Document,
    output_page: pymupdf.Page,
    opacity: float,
) -> None:
    """Wrap the underlay Form XObject in an ExtGState alpha group so vectors stay sharp."""
    op_val = max(0.05, min(float(opacity), 1.0))
    gs_xref = output_doc.get_new_xref()
    output_doc.update_object(
        gs_xref,
        f"<< /Type /ExtGState /ca {op_val:.3f} /CA {op_val:.3f} >>",
    )
    res_type, res_val = output_doc.xref_get_key(output_page.xref, "Resources")
    if res_type == "xref":
        res_xref = int(res_val.split()[0])
        output_doc.xref_set_key(res_xref, "ExtGState/GSBGAlpha", f"{gs_xref} 0 R")
    else:
        output_doc.xref_set_key(
            output_page.xref,
            "Resources/ExtGState",
            f"<< /GSBGAlpha {gs_xref} 0 R >>",
        )

    contents = output_page.get_contents()
    if contents:
        first_xref = contents[0]
        raw = output_doc.xref_stream(first_xref) or b""
        wrapped = b"q /GSBGAlpha gs\n" + raw + b"\nQ\n"
        output_doc.update_stream(first_xref, wrapped)


def _place_template_underlay(
    output_doc: pymupdf.Document,
    output_page: pymupdf.Page,
    template_doc: pymupdf.Document,
    opacity: float,
) -> None:
    tpl_page = template_doc[0]
    tpl_w, tpl_h = tpl_page.rect.width, tpl_page.rect.height
    out_w, out_h = output_page.rect.width, output_page.rect.height

    scale = min(out_w / max(tpl_w, 1.0), out_h / max(tpl_h, 1.0))
    drawn_w = tpl_w * scale
    drawn_h = tpl_h * scale
    dx = (out_w - drawn_w) / 2.0
    dy = (out_h - drawn_h) / 2.0
    target_rect = pymupdf.Rect(dx, dy, dx + drawn_w, dy + drawn_h)

    output_page.show_pdf_page(
        target_rect,
        template_doc,
        0,
        keep_proportion=True,
        overlay=False,
    )

    if opacity < 0.99:
        _apply_vector_opacity_to_underlay(output_doc, output_page, opacity)


def _compute_content_target_rect(
    src_w: float,
    src_h: float,
    ink_bbox: Optional[pymupdf.Rect],
    out_w: float,
    out_h: float,
    placement_mode: str,
    margin_top: float,
    margin_bottom: float,
    margin_left: float,
    margin_right: float,
    content_scale: float,
    offset_x: float,
    offset_y: float,
    preserve_aspect_ratio: bool,
    group_base_scale: Optional[float] = None,
) -> tuple[pymupdf.Rect, pymupdf.Rect, pymupdf.Rect, float]:
    safe_left = max(0.0, min(margin_left, out_w - 20.0))
    safe_top = max(0.0, min(margin_top, out_h - 20.0))
    safe_right = max(safe_left + 20.0, out_w - max(0.0, margin_right))
    safe_bottom = max(safe_top + 20.0, out_h - max(0.0, margin_bottom))
    safe_rect = pymupdf.Rect(safe_left, safe_top, safe_right, safe_bottom)

    avail_w = max(safe_rect.width, 10.0)
    avail_h = max(safe_rect.height, 10.0)

    if placement_mode == "fit_safe_area":
        if ink_bbox is not None and ink_bbox.width > 5.0 and ink_bbox.height > 5.0:
            page_fit_scale = min(
                avail_w / max(ink_bbox.width, 1.0),
                avail_h / max(ink_bbox.height, 1.0),
                1.0,
            )
            raw_scale = min(page_fit_scale, group_base_scale) if group_base_scale else page_fit_scale
            eff_scale = raw_scale * content_scale
            draw_w = src_w * eff_scale
            draw_h = src_h * eff_scale

            ink_scaled_w = ink_bbox.width * eff_scale
            ink_scaled_h = ink_bbox.height * eff_scale
            target_ink_x0 = safe_rect.x0 + (avail_w - ink_scaled_w) / 2.0 + offset_x
            natural_y0 = ink_bbox.y0 * eff_scale
            if natural_y0 < safe_rect.y0:
                target_ink_y0 = safe_rect.y0 + max(0.0, min(8.0, (avail_h - ink_scaled_h) * 0.15)) + offset_y
            elif natural_y0 + ink_scaled_h > safe_rect.y1:
                target_ink_y0 = max(safe_rect.y0, safe_rect.y1 - ink_scaled_h) + offset_y
            else:
                target_ink_y0 = natural_y0 + offset_y

            cx = target_ink_x0 - ink_bbox.x0 * eff_scale
            cy = target_ink_y0 - ink_bbox.y0 * eff_scale
        else:
            if preserve_aspect_ratio:
                base_scale = min(avail_w / max(src_w, 1.0), avail_h / max(src_h, 1.0))
                eff_scale = base_scale * content_scale
                draw_w = src_w * eff_scale
                draw_h = src_h * eff_scale
            else:
                draw_w = avail_w * content_scale
                draw_h = avail_h * content_scale
                eff_scale = min(draw_w / max(src_w, 1.0), draw_h / max(src_h, 1.0))
            cx = safe_rect.x0 + (avail_w - draw_w) / 2.0 + offset_x
            cy = safe_rect.y0 + (avail_h - draw_h) / 2.0 + offset_y
    elif placement_mode == "contain_page":
        base_scale = min(out_w / max(src_w, 1.0), out_h / max(src_h, 1.0))
        eff_scale = base_scale * content_scale
        draw_w = src_w * eff_scale if preserve_aspect_ratio else out_w * content_scale
        draw_h = src_h * eff_scale if preserve_aspect_ratio else out_h * content_scale
        cx = (out_w - draw_w) / 2.0 + offset_x
        cy = (out_h - draw_h) / 2.0 + offset_y
    else:
        eff_scale = content_scale
        draw_w = src_w * eff_scale
        draw_h = src_h * eff_scale
        cx = offset_x
        cy = offset_y

    target_rect = pymupdf.Rect(cx, cy, cx + draw_w, cy + draw_h)
    if ink_bbox is not None:
        sx = draw_w / max(src_w, 1.0)
        sy = draw_h / max(src_h, 1.0)
        mapped_ink = pymupdf.Rect(
            cx + ink_bbox.x0 * sx,
            cy + ink_bbox.y0 * sy,
            cx + ink_bbox.x1 * sx,
            cy + ink_bbox.y1 * sy,
        )
    else:
        mapped_ink = target_rect

    return target_rect, mapped_ink, safe_rect, round(eff_scale, 4)


def _format_page_label(template: str, page_num: int, total_pages: int) -> str:
    """Safely substitute {page} and {total} without arbitrary Python format string evaluation."""
    clean = (template or "Page {page} of {total}")[:64]
    return clean.replace("{page}", str(page_num)).replace("{total}", str(total_pages))


def compose_pdf_overlay(
    content_pdf_path: Path,
    first_template_pdf_path: Path,
    output_pdf_path: Path,
    continuation_template_pdf_path: Optional[Path] = None,
    settings_dict: Optional[dict[str, Any]] = None,
    template_paths_by_id: Optional[dict[str, Path]] = None,
) -> OverlayCompositionResult:
    """Engine A — Deterministic PDF Overlay Composition using PyMuPDF."""
    cfg = settings_dict or {}
    page_size = cfg.get("page_size", "match_template")
    custom_width = cfg.get("custom_width")
    custom_height = cfg.get("custom_height")
    orientation = cfg.get("orientation", "auto")
    placement_mode = cfg.get("placement_mode", "fit_safe_area")
    offset_x = float(cfg.get("offset_x", 0.0))
    offset_y = float(cfg.get("offset_y", 0.0))
    content_scale = float(cfg.get("content_scale", 1.0))
    margin_top = float(cfg.get("margin_top", 116.0))
    margin_bottom = float(cfg.get("margin_bottom", 112.0))
    margin_left = float(cfg.get("margin_left", 42.0))
    margin_right = float(cfg.get("margin_right", 42.0))
    background_opacity = float(cfg.get("background_opacity", 1.0))
    preserve_aspect_ratio = bool(cfg.get("preserve_aspect_ratio", True))
    page_numbering_enabled = bool(cfg.get("page_numbering_enabled", False))
    page_numbering_format = str(cfg.get("page_numbering_format", "Page {page} of {total}"))
    page_overrides = cfg.get("page_overrides_json") or {}
    first_tpl_id = cfg.get("first_template_id")
    cont_tpl_id = cfg.get("continuation_template_id")

    content_doc = pymupdf.open(str(content_pdf_path))
    first_tpl_doc = pymupdf.open(str(first_template_pdf_path))
    cont_tpl_doc = (
        pymupdf.open(str(continuation_template_pdf_path))
        if continuation_template_pdf_path and continuation_template_pdf_path.exists()
        else None
    )
    extra_tpl_docs: dict[str, pymupdf.Document] = {}
    result_doc = pymupdf.open()
    traces: list[PageCompositionTrace] = []

    try:
        total_pages = content_doc.page_count
        page_ink_boxes: list[Optional[pymupdf.Rect]] = []
        group_min_scale: dict[tuple[int, int, int, int], float] = {}

        for idx in range(total_pages):
            page_num = idx + 1
            _strip_full_page_white_background(content_doc, idx)
            src_page = content_doc[idx]
            ink = measure_page_ink_bbox(src_page)
            page_ink_boxes.append(ink)

            override = page_overrides.get(str(page_num)) or {}
            p_tpl_id = override.get("template_id")
            active_tpl = first_tpl_doc
            if p_tpl_id and template_paths_by_id and p_tpl_id in template_paths_by_id:
                if p_tpl_id not in extra_tpl_docs:
                    extra_tpl_docs[p_tpl_id] = pymupdf.open(str(template_paths_by_id[p_tpl_id]))
                active_tpl = extra_tpl_docs[p_tpl_id]
            elif idx > 0 and cont_tpl_doc is not None:
                active_tpl = cont_tpl_doc

            if placement_mode == "fit_safe_area" and ink is not None and ink.width > 5.0 and ink.height > 5.0:
                tpl_w, tpl_h = float(active_tpl[0].rect.width), float(active_tpl[0].rect.height)
                src_key = (
                    round(float(src_page.rect.width)),
                    round(float(src_page.rect.height)),
                    round(tpl_w),
                    round(tpl_h),
                )
                avail_w = max(tpl_w - margin_left - margin_right, 10.0)
                avail_h = max(tpl_h - margin_top - margin_bottom, 10.0)
                p_fit = min(avail_w / max(ink.width, 1.0), avail_h / max(ink.height, 1.0), 1.0)
                if src_key not in group_min_scale or p_fit < group_min_scale[src_key]:
                    group_min_scale[src_key] = p_fit

        for idx in range(total_pages):
            page_num = idx + 1
            src_page = content_doc[idx]
            src_rect = src_page.rect
            src_w, src_h = float(src_rect.width), float(src_rect.height)
            src_rot = int(src_page.rotation or 0)
            ink_bbox = page_ink_boxes[idx]

            override = page_overrides.get(str(page_num)) or {}
            p_offset_x = float(override.get("offset_x", offset_x))
            p_offset_y = float(override.get("offset_y", offset_y))
            p_scale = float(override.get("content_scale", content_scale))
            p_m_top = float(override.get("margin_top", margin_top))
            p_m_bottom = float(override.get("margin_bottom", margin_bottom))
            p_m_left = float(override.get("margin_left", margin_left))
            p_m_right = float(override.get("margin_right", margin_right))
            p_tpl_id = override.get("template_id")

            active_tpl_doc = first_tpl_doc
            used_tpl_id = first_tpl_id
            if p_tpl_id and template_paths_by_id and p_tpl_id in template_paths_by_id:
                if p_tpl_id not in extra_tpl_docs:
                    extra_tpl_docs[p_tpl_id] = pymupdf.open(str(template_paths_by_id[p_tpl_id]))
                active_tpl_doc = extra_tpl_docs[p_tpl_id]
                used_tpl_id = p_tpl_id
            elif idx > 0 and cont_tpl_doc is not None:
                active_tpl_doc = cont_tpl_doc
                used_tpl_id = cont_tpl_id

            tpl_rect = active_tpl_doc[0].rect
            src_key = (
                round(src_w),
                round(src_h),
                round(float(tpl_rect.width)),
                round(float(tpl_rect.height)),
            )

            if page_size == "match_template":
                out_w, out_h = float(tpl_rect.width), float(tpl_rect.height)
                if orientation == "portrait" and out_w > out_h:
                    out_w, out_h = out_h, out_w
                elif orientation == "landscape" and out_h > out_w:
                    out_w, out_h = out_h, out_w
            elif page_size == "keep_content":
                out_w, out_h = src_w, src_h
                if orientation == "portrait" and out_w > out_h:
                    out_w, out_h = out_h, out_w
                elif orientation == "landscape" and out_h > out_w:
                    out_w, out_h = out_h, out_w
            else:
                eff_orient = orientation
                if eff_orient == "auto":
                    _, eff_orient = detect_page_size_name(src_w, src_h)
                out_w, out_h = resolve_page_dimensions(
                    page_size=page_size,
                    orientation=eff_orient,
                    custom_width=custom_width,
                    custom_height=custom_height,
                    fallback_width=tpl_rect.width,
                    fallback_height=tpl_rect.height,
                )

            out_page = result_doc.new_page(width=out_w, height=out_h)

            _place_template_underlay(result_doc, out_page, active_tpl_doc, background_opacity)

            target_rect, mapped_ink, safe_rect, eff_scale = _compute_content_target_rect(
                src_w=src_w,
                src_h=src_h,
                ink_bbox=ink_bbox,
                out_w=out_w,
                out_h=out_h,
                placement_mode=placement_mode,
                margin_top=p_m_top,
                margin_bottom=p_m_bottom,
                margin_left=p_m_left,
                margin_right=p_m_right,
                content_scale=p_scale,
                offset_x=p_offset_x,
                offset_y=p_offset_y,
                preserve_aspect_ratio=preserve_aspect_ratio,
                group_base_scale=group_min_scale.get(src_key),
            )

            clipped_sides: list[str] = []
            if mapped_ink.x0 < -1.0:
                clipped_sides.append("left")
            if mapped_ink.y0 < -1.0:
                clipped_sides.append("top")
            if mapped_ink.x1 > out_w + 1.0:
                clipped_sides.append("right")
            if mapped_ink.y1 > out_h + 1.0:
                clipped_sides.append("bottom")

            out_page.show_pdf_page(
                target_rect,
                content_doc,
                idx,
                keep_proportion=preserve_aspect_ratio,
                overlay=True,
            )

            if page_numbering_enabled:
                label = _format_page_label(page_numbering_format, page_num, total_pages)
                num_y = max(out_h - max(p_m_bottom - 14.0, 24.0), safe_rect.y1 + 4.0)
                num_rect = pymupdf.Rect(p_m_left, num_y - 12.0, out_w - p_m_right, num_y + 6.0)
                out_page.insert_textbox(
                    num_rect,
                    label,
                    fontsize=8.5,
                    fontname="helv",
                    color=(0.35, 0.40, 0.48),
                    align=pymupdf.TEXT_ALIGN_RIGHT,
                    overlay=True,
                )

            traces.append(
                PageCompositionTrace(
                    page_number=page_num,
                    source_width=round(src_w, 2),
                    source_height=round(src_h, 2),
                    source_rotation=src_rot,
                    output_width=round(out_w, 2),
                    output_height=round(out_h, 2),
                    effective_scale=eff_scale,
                    content_target_rect=[
                        round(target_rect.x0, 2),
                        round(target_rect.y0, 2),
                        round(target_rect.x1, 2),
                        round(target_rect.y1, 2),
                    ],
                    content_ink_rect=[
                        round(mapped_ink.x0, 2),
                        round(mapped_ink.y0, 2),
                        round(mapped_ink.x1, 2),
                        round(mapped_ink.y1, 2),
                    ],
                    safe_rect=[
                        round(safe_rect.x0, 2),
                        round(safe_rect.y0, 2),
                        round(safe_rect.x1, 2),
                        round(safe_rect.y1, 2),
                    ],
                    clipped_sides=clipped_sides,
                    used_template_id=used_tpl_id,
                )
            )

        output_pdf_path.parent.mkdir(parents=True, exist_ok=True)
        result_doc.save(str(output_pdf_path), garbage=4, deflate=True)
        return OverlayCompositionResult(
            output_path=output_pdf_path,
            page_count=total_pages,
            page_traces=traces,
        )
    finally:
        for d in extra_tpl_docs.values():
            d.close()
        if cont_tpl_doc is not None:
            cont_tpl_doc.close()
        first_tpl_doc.close()
        content_doc.close()
        result_doc.close()
