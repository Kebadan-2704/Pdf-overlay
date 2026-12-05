from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pymupdf
from PIL import Image

STANDARD_PAGE_SIZES_PT: dict[str, tuple[float, float]] = {
    "A4": (595.28, 841.89),
    "A3": (841.89, 1190.55),
    "A5": (419.53, 595.28),
    "Letter": (612.0, 792.0),
    "Legal": (612.0, 1008.0),
}


def detect_page_size_name(width: float, height: float, tolerance: float = 12.0) -> tuple[str, str]:
    orientation = "portrait" if height >= width else "landscape"
    short_side, long_side = sorted((width, height))
    for name, (std_w, std_h) in STANDARD_PAGE_SIZES_PT.items():
        if abs(short_side - std_w) <= tolerance and abs(long_side - std_h) <= tolerance:
            return name, orientation
    return "custom", orientation


def resolve_page_dimensions(
    page_size: str,
    orientation: str = "auto",
    custom_width: float | None = None,
    custom_height: float | None = None,
    fallback_width: float = 595.28,
    fallback_height: float = 841.89,
) -> tuple[float, float]:
    if page_size == "custom" and custom_width and custom_height:
        w, h = float(custom_width), float(custom_height)
    elif page_size in STANDARD_PAGE_SIZES_PT:
        w, h = STANDARD_PAGE_SIZES_PT[page_size]
    else:
        w, h = float(fallback_width), float(fallback_height)

    if orientation == "portrait" and w > h:
        w, h = h, w
    elif orientation == "landscape" and h > w:
        w, h = h, w
    return w, h


@dataclass
class TemplateInspectionResult:
    normalized_pdf_bytes: bytes
    preview_png_bytes: bytes
    page_width: float
    page_height: float
    page_size_name: str
    orientation: str
    safe_area_json: dict[str, Any]


def _estimate_safe_area_from_pdf(doc: pymupdf.Document) -> dict[str, Any]:
    """
    Estimate top header, bottom footer, and left/right border clearances
    from a letterhead PDF without blocking centered watermarks.
    """
    page = doc[0]
    rect = page.rect
    w, h = rect.width, rect.height

    header_bottom = 0.0
    footer_top = h
    left_edge = 0.0
    right_edge = w

    # Inspect text blocks in top 22% and bottom 22%
    text_dict = page.get_text("dict")
    for block in text_dict.get("blocks", []):
        bbox = block.get("bbox")
        if not bbox:
            continue
        x0, y0, x1, y1 = bbox
        if y1 <= h * 0.24:
            header_bottom = max(header_bottom, y1)
        if y0 >= h * 0.76:
            footer_top = min(footer_top, y0)

    # Inspect images in top/bottom bands (e.g. logos and footer icons)
    for img_info in page.get_image_info(xrefs=True):
        bbox = img_info.get("bbox")
        if not bbox:
            continue
        x0, y0, x1, y1 = bbox
        area_ratio = ((x1 - x0) * (y1 - y0)) / max(w * h, 1.0)
        if area_ratio > 0.6:
            # Full-page background raster image
            continue
        if y1 <= h * 0.24:
            header_bottom = max(header_bottom, y1)
        if y0 >= h * 0.76:
            footer_top = min(footer_top, y0)

    # Inspect vector drawings for header lines, footer rules, and side borders
    for drawing in page.get_drawings():
        drect = drawing.get("rect")
        if not drect:
            continue
        x0, y0, x1, y1 = drect.x0, drect.y0, drect.x1, drect.y1
        dw = x1 - x0
        dh = y1 - y0
        # Ignore full-page backgrounds or wide corner-chevron container paths
        if dw > w * 0.45 and dh > 12.0:
            continue
        # Central/top logo elements (excluding far-edge corner decorative wedges)
        if y1 <= h * 0.24 and y0 >= 0 and x1 > w * 0.08 and x0 < w * 0.92:
            header_bottom = max(header_bottom, y1)
        # Central/bottom footer elements or full-width horizontal footer rules
        if y0 >= h * 0.76 and y1 <= h and (dh <= 4.0 or (x1 > w * 0.08 and x0 < w * 0.92)):
            footer_top = min(footer_top, y0)
        # Side vertical margins inside middle band
        if x1 <= w * 0.12 and y0 >= h * 0.20 and y1 <= h * 0.80:
            left_edge = max(left_edge, x1)
        if x0 >= w * 0.88 and y0 >= h * 0.20 and y1 <= h * 0.80:
            right_edge = min(right_edge, x0)

    pad = 8.0
    top_margin = round(max(72.0, min(header_bottom + pad if header_bottom > 0 else 104.0, h * 0.30)), 2)
    bottom_margin = round(
        max(68.0, min((h - footer_top) + pad if footer_top < h else 96.0, h * 0.28)), 2
    )
    left_margin = round(max(40.0, min(left_edge + pad if left_edge > 0 else 42.0, w * 0.20)), 2)
    right_margin = round(
        max(40.0, min((w - right_edge) + pad if right_edge < w else 42.0, w * 0.20)), 2
    )

    return {
        "top": top_margin,
        "bottom": bottom_margin,
        "left": left_margin,
        "right": right_margin,
        "header_height": round(max(0.0, top_margin - 4.0), 2),
        "footer_height": round(max(0.0, bottom_margin - 4.0), 2),
        "protected_zones": [
            {
                "label": "Header Region",
                "x": 0.0,
                "y": 0.0,
                "width": round(w, 2),
                "height": round(max(0.0, top_margin - 4.0), 2),
            },
            {
                "label": "Footer Region",
                "x": 0.0,
                "y": round(max(0.0, h - max(0.0, bottom_margin - 4.0)), 2),
                "width": round(w, 2),
                "height": round(max(0.0, bottom_margin - 4.0), 2),
            },
        ],
    }


def _image_bytes_to_pdf_bytes(image_bytes: bytes) -> bytes:
    """Wrap an uploaded PNG/JPG letterhead into a proportionally fitted PDF page."""
    with Image.open(Path_or_BytesIO := __import__("io").BytesIO(image_bytes)) as img:
        px_w, px_h = img.size
        dpi_info = img.info.get("dpi")
        dpi_x = float(dpi_info[0]) if isinstance(dpi_info, tuple) and dpi_info[0] >= 72 else 150.0
        dpi_y = float(dpi_info[1]) if isinstance(dpi_info, tuple) and dpi_info[1] >= 72 else 150.0

    # Target standard A4 if aspect ratio closely matches A4 (1 : 1.414)
    aspect = max(px_w, px_h) / max(min(px_w, px_h), 1)
    if abs(aspect - 1.4142) <= 0.06:
        if px_h >= px_w:
            page_w, page_h = STANDARD_PAGE_SIZES_PT["A4"]
        else:
            page_h, page_w = STANDARD_PAGE_SIZES_PT["A4"]
    elif abs(aspect - (11.0 / 8.5)) <= 0.05:
        if px_h >= px_w:
            page_w, page_h = STANDARD_PAGE_SIZES_PT["Letter"]
        else:
            page_h, page_w = STANDARD_PAGE_SIZES_PT["Letter"]
    else:
        page_w = round(px_w * 72.0 / dpi_x, 2)
        page_h = round(px_h * 72.0 / dpi_y, 2)
        # Clamp extremely huge/tiny image points into reasonable print range while keeping aspect
        scale = 1.0
        if max(page_w, page_h) > 1400.0:
            scale = 841.89 / max(page_w, page_h)
        elif max(page_w, page_h) < 350.0:
            scale = 841.89 / max(page_w, page_h)
        page_w = round(page_w * scale, 2)
        page_h = round(page_h * scale, 2)

    pdf_doc = pymupdf.open()
    try:
        page = pdf_doc.new_page(width=page_w, height=page_h)
        page.insert_image(page.rect, stream=image_bytes, keep_proportion=True)
        return pdf_doc.tobytes(garbage=4, deflate=True)
    finally:
        pdf_doc.close()


def inspect_and_normalize_template(raw_bytes: bytes, extension: str) -> TemplateInspectionResult:
    ext = extension.lower()
    if ext == ".pdf":
        src = pymupdf.open(stream=raw_bytes, filetype="pdf")
        try:
            # Extract single normalized first page preserving vector quality
            norm = pymupdf.open()
            try:
                p0 = src[0]
                norm_page = norm.new_page(width=p0.rect.width, height=p0.rect.height)
                norm_page.show_pdf_page(norm_page.rect, src, 0, keep_proportion=True, overlay=True)
                normalized_pdf = norm.tobytes(garbage=4, deflate=True)
            finally:
                norm.close()
        finally:
            src.close()
    elif ext in {".png", ".jpg", ".jpeg"}:
        normalized_pdf = _image_bytes_to_pdf_bytes(raw_bytes)
    else:
        raise ValueError(f"Unsupported letterhead extension: {ext}")

    doc = pymupdf.open(stream=normalized_pdf, filetype="pdf")
    try:
        page = doc[0]
        width = round(float(page.rect.width), 2)
        height = round(float(page.rect.height), 2)
        page_size_name, orientation = detect_page_size_name(width, height)
        safe_area = _estimate_safe_area_from_pdf(doc)

        # Render compact ~380px wide thumbnail PNG for fast UI cards & preview modals
        zoom = min(380.0 / max(width, 1.0), 1.5)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        preview_png = pix.tobytes("png")
    finally:
        doc.close()

    return TemplateInspectionResult(
        normalized_pdf_bytes=normalized_pdf,
        preview_png_bytes=preview_png,
        page_width=width,
        page_height=height,
        page_size_name=page_size_name,
        orientation=orientation,
        safe_area_json=safe_area,
    )
