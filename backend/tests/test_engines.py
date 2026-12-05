import io
from pathlib import Path

import numpy as np
import pymupdf
import pytest
from PIL import Image, ImageDraw

from app.processors.docx_reflow import compose_docx_reflow, find_libreoffice_binary
from app.processors.letterhead import inspect_and_normalize_template
from app.processors.pdf_overlay import compose_pdf_overlay
from app.processors.text_reflow import compose_txt_reflow
from app.processors.validation import validate_composed_pdf

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def _make_sample_letterhead_pdf(path: Path, title: str = "NORTHSTAR DEMO", landscape: bool = False) -> Path:
    doc = pymupdf.open()
    w, h = (841.89, 595.28) if landscape else (595.28, 841.89)
    page = doc.new_page(width=w, height=h)
    page.draw_rect(pymupdf.Rect(0, 0, w, 72), color=None, fill=(0.145, 0.388, 0.922))
    page.insert_text(pymupdf.Point(42, 44), title, fontsize=18, fontname="helv", color=(1, 1, 1))
    page.insert_text(
        pymupdf.Point(w * 0.28, h * 0.52),
        "CONFIDENTIAL",
        fontsize=42,
        fontname="helv",
        color=(0.92, 0.94, 0.96),
    )
    page.draw_line(pymupdf.Point(40, h - 70), pymupdf.Point(w - 40, h - 70), color=(0.145, 0.388, 0.922), width=1.5)
    page.insert_text(
        pymupdf.Point(42, h - 46),
        "100 Enterprise Way · legal@northstar-demo.example · www.northstar-demo.example",
        fontsize=9,
        fontname="helv",
        color=(0.28, 0.33, 0.42),
    )
    doc.save(str(path), garbage=4, deflate=True)
    doc.close()
    return path


def _make_sample_content_pdf(
    path: Path,
    pages: int,
    landscape: bool = False,
    mixed_sizes: bool = False,
    white_bg: bool = False,
    oversized: bool = False,
) -> Path:
    doc = pymupdf.open()
    for i in range(pages):
        if mixed_sizes and i % 2 == 1:
            w, h = 841.89, 595.28
        elif landscape:
            w, h = 841.89, 595.28
        else:
            w, h = 595.28, 841.89
        page = doc.new_page(width=w, height=h)
        if white_bg:
            page.draw_rect(pymupdf.Rect(0, 0, w, h), color=None, fill=(1, 1, 1))
        if oversized:
            page.insert_text(pymupdf.Point(20, 22), f"TOP HEADER COLLISION PAGE {i+1}", fontsize=14, fontname="helv")
            page.insert_text(pymupdf.Point(20, h - 18), f"BOTTOM CLIPPED LINE PAGE {i+1}", fontsize=14, fontname="helv")
        else:
            page.insert_text(pymupdf.Point(64, 130), f"Document Section Page {i + 1}", fontsize=14, fontname="helv")
            page.insert_text(
                pymupdf.Point(64, 165),
                "Structured operational data, tables, and declarations remain intact.",
                fontsize=11,
                fontname="helv",
            )
            page.draw_rect(pymupdf.Rect(64, 190, w - 64, 280), color=(0.2, 0.25, 0.3), width=0.8)
            page.insert_text(pymupdf.Point(74, 220), f"Row A - Page {i + 1}", fontsize=10, fontname="helv")
            page.insert_text(pymupdf.Point(64, h - 135), "Authorized Signatory", fontsize=10, fontname="helv")
    doc.save(str(path), garbage=4, deflate=True)
    doc.close()
    return path


def _mean_abs_diff(img_a: Image.Image, img_b: Image.Image) -> float:
    a = np.asarray(img_a.convert("RGB"), dtype=np.float32)
    b = np.asarray(img_b.convert("RGB").resize(img_a.size), dtype=np.float32)
    return float(np.mean(np.abs(a - b)))


def test_one_four_and_ten_page_pdf_overlay(tmp_path):
    lh_raw = _make_sample_letterhead_pdf(tmp_path / "lh.pdf")
    insp = inspect_and_normalize_template(lh_raw.read_bytes(), ".pdf")
    tpl_pdf = tmp_path / "lh_norm.pdf"
    tpl_pdf.write_bytes(insp.normalized_pdf_bytes)

    for page_count in (1, 4, 10):
        content_pdf = _make_sample_content_pdf(tmp_path / f"content_{page_count}.pdf", pages=page_count, white_bg=True)
        out_pdf = tmp_path / f"out_{page_count}.pdf"
        res = compose_pdf_overlay(
            content_pdf_path=content_pdf,
            first_template_pdf_path=tpl_pdf,
            output_pdf_path=out_pdf,
            settings_dict={
                "margin_top": insp.safe_area_json["top"],
                "margin_bottom": insp.safe_area_json["bottom"],
                "margin_left": insp.safe_area_json["left"],
                "margin_right": insp.safe_area_json["right"],
                "placement_mode": "fit_safe_area",
                "background_opacity": 0.7,
            },
        )
        assert res.page_count == page_count
        val = validate_composed_pdf(
            output_pdf_path=out_pdf,
            source_pdf_path=content_pdf,
            expected_source_pages=page_count,
            processing_mode="pdf_overlay",
            safe_area_first=insp.safe_area_json,
            page_traces=res.page_traces,
        )
        assert val.is_valid is True
        assert val.error_count == 0
        with pymupdf.open(str(out_pdf)) as out_doc:
            assert out_doc.page_count == page_count
            for pg in out_doc:
                txt = pg.get_text()
                assert "NORTHSTAR DEMO" in txt
                assert "Authorized Signatory" in txt
                # Opacity < 0.99 keeps vector underlay instead of rasterizing
                assert len(pg.get_images()) == 0


def _assert_letterhead_visual_regression(
    content_fixture: Path,
    lh_fixture: Path,
    tmp_path: Path,
    target_fixture: Path | None = None,
    min_body_diff: float = 0.8,
) -> None:
    insp = inspect_and_normalize_template(lh_fixture.read_bytes(), ".pdf")
    assert insp.page_size_name == "A4"
    assert insp.orientation == "portrait"

    tpl_pdf = tmp_path / f"{lh_fixture.stem}_norm.pdf"
    tpl_pdf.write_bytes(insp.normalized_pdf_bytes)
    out_pdf = tmp_path / f"{content_fixture.stem}_composed.pdf"

    res = compose_pdf_overlay(
        content_pdf_path=content_fixture,
        first_template_pdf_path=tpl_pdf,
        output_pdf_path=out_pdf,
        settings_dict={
            "margin_top": insp.safe_area_json["top"],
            "margin_bottom": insp.safe_area_json["bottom"],
            "margin_left": insp.safe_area_json["left"],
            "margin_right": insp.safe_area_json["right"],
            "placement_mode": "fit_safe_area",
        },
    )
    assert res.page_count == 4

    val = validate_composed_pdf(
        output_pdf_path=out_pdf,
        source_pdf_path=content_fixture,
        expected_source_pages=4,
        processing_mode="pdf_overlay",
        safe_area_first=insp.safe_area_json,
        page_traces=res.page_traces,
    )
    assert val.is_valid is True
    assert val.error_count == 0

    out_doc = pymupdf.open(str(out_pdf))
    lh_doc = pymupdf.open(str(tpl_pdf))
    lh_img = Image.open(io.BytesIO(lh_doc[0].get_pixmap(dpi=100, alpha=False).tobytes("png")))
    w_px, h_px = lh_img.size

    for idx in range(4):
        out_img = Image.open(io.BytesIO(out_doc[idx].get_pixmap(dpi=100, alpha=False).tobytes("png")))
        top_crop = out_img.crop((int(w_px * 0.08), int(h_px * 0.05), int(w_px * 0.48), int(h_px * 0.14)))
        lh_top_crop = lh_img.crop((int(w_px * 0.08), int(h_px * 0.05), int(w_px * 0.48), int(h_px * 0.14)))
        assert _mean_abs_diff(top_crop, lh_top_crop) < 2.0
        bot_crop = out_img.crop((int(w_px * 0.06), int(h_px * 0.87), int(w_px * 0.94), int(h_px * 0.96)))
        lh_bot_crop = lh_img.crop((int(w_px * 0.06), int(h_px * 0.87), int(w_px * 0.94), int(h_px * 0.96)))
        assert _mean_abs_diff(bot_crop, lh_bot_crop) < 2.0
        body_crop = out_img.crop((int(w_px * 0.14), int(h_px * 0.18), int(w_px * 0.86), int(h_px * 0.82)))
        lh_body_crop = lh_img.crop((int(w_px * 0.14), int(h_px * 0.18), int(w_px * 0.86), int(h_px * 0.82)))
        assert _mean_abs_diff(body_crop, lh_body_crop) > min_body_diff

    if target_fixture and target_fixture.exists():
        tgt_doc = pymupdf.open(str(target_fixture))
        for idx in range(4):
            out_img = Image.open(io.BytesIO(out_doc[idx].get_pixmap(dpi=100, alpha=False).tobytes("png")))
            tgt_img = Image.open(io.BytesIO(tgt_doc[idx].get_pixmap(dpi=100, alpha=False).tobytes("png")))
            assert _mean_abs_diff(out_img, tgt_img) < 25.0
        tgt_doc.close()

    out_pdf_2 = tmp_path / f"{content_fixture.stem}_repeat.pdf"
    compose_pdf_overlay(
        content_pdf_path=content_fixture,
        first_template_pdf_path=tpl_pdf,
        output_pdf_path=out_pdf_2,
        settings_dict={
            "margin_top": insp.safe_area_json["top"],
            "margin_bottom": insp.safe_area_json["bottom"],
            "margin_left": insp.safe_area_json["left"],
            "margin_right": insp.safe_area_json["right"],
            "placement_mode": "fit_safe_area",
        },
    )
    with pymupdf.open(str(out_pdf_2)) as repeat_doc:
        for idx in range(4):
            img1 = Image.open(io.BytesIO(out_doc[idx].get_pixmap(dpi=100, alpha=False).tobytes("png")))
            img2 = Image.open(io.BytesIO(repeat_doc[idx].get_pixmap(dpi=100, alpha=False).tobytes("png")))
            assert _mean_abs_diff(img1, img2) == 0.0
    out_doc.close()
    lh_doc.close()


def test_synthetic_ci_overlay_and_visual_regression(tmp_path):
    lh_fixture = _make_sample_letterhead_pdf(tmp_path / "ci_lh.pdf")
    content_fixture = _make_sample_content_pdf(tmp_path / "ci_4p.pdf", pages=4, white_bg=True)
    _assert_letterhead_visual_regression(
        content_fixture=content_fixture,
        lh_fixture=lh_fixture,
        tmp_path=tmp_path,
        min_body_diff=0.8,
    )


def test_reference_document_overlay_and_visual_regression(tmp_path):
    lh_fixture = FIXTURES_DIR / "Letterhead_CTC.pdf"
    content_fixture = FIXTURES_DIR / "A2_RACHNA_INVOICE_26-27_002_07DEC2026.pdf"
    target_fixture = FIXTURES_DIR / "A2_RACHNA_INVOICE_26-27_002_07DEC2026(1).pdf"

    if not lh_fixture.exists() or not content_fixture.exists():
        pytest.skip("Optional local reference PDFs not present in CI checkout.")

    _assert_letterhead_visual_regression(
        content_fixture=content_fixture,
        lh_fixture=lh_fixture,
        tmp_path=tmp_path,
        target_fixture=target_fixture if target_fixture.exists() else None,
        min_body_diff=3.5,
    )


def test_png_and_jpg_templates_and_continuation_template(tmp_path):
    img = Image.new("RGB", (1240, 1754), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, 1240, 140], fill=(37, 99, 235))
    draw.text((60, 50), "PNG LETTERHEAD", fill=(255, 255, 255))
    png_buf = io.BytesIO()
    img.save(png_buf, format="PNG")
    jpg_buf = io.BytesIO()
    img.save(jpg_buf, format="JPEG")

    insp_png = inspect_and_normalize_template(png_buf.getvalue(), ".png")
    insp_jpg = inspect_and_normalize_template(jpg_buf.getvalue(), ".jpg")
    assert insp_png.page_size_name == "A4"
    assert insp_jpg.page_size_name == "A4"

    first_tpl = tmp_path / "first.pdf"
    first_tpl.write_bytes(insp_png.normalized_pdf_bytes)
    cont_raw = _make_sample_letterhead_pdf(tmp_path / "cont_raw.pdf", title="CONTINUATION HEADER")
    cont_insp = inspect_and_normalize_template(cont_raw.read_bytes(), ".pdf")
    cont_tpl = tmp_path / "cont.pdf"
    cont_tpl.write_bytes(cont_insp.normalized_pdf_bytes)

    content = _make_sample_content_pdf(tmp_path / "three.pdf", pages=3)
    out_pdf = tmp_path / "cont_out.pdf"
    res = compose_pdf_overlay(
        content_pdf_path=content,
        first_template_pdf_path=first_tpl,
        continuation_template_pdf_path=cont_tpl,
        output_pdf_path=out_pdf,
        settings_dict={"use_continuation_template": True, "placement_mode": "fit_safe_area"},
    )
    assert res.page_count == 3
    with pymupdf.open(str(out_pdf)) as doc:
        assert "CONTINUATION HEADER" not in doc[0].get_text()
        assert "CONTINUATION HEADER" in doc[1].get_text()
        assert "CONTINUATION HEADER" in doc[2].get_text()


def test_landscape_mixed_dimensions_and_page_rotation(tmp_path):
    lh_land = _make_sample_letterhead_pdf(tmp_path / "lh_land.pdf", landscape=True)
    insp = inspect_and_normalize_template(lh_land.read_bytes(), ".pdf")
    assert insp.orientation == "landscape"

    tpl_pdf = tmp_path / "lh_land_norm.pdf"
    tpl_pdf.write_bytes(insp.normalized_pdf_bytes)

    content_land = _make_sample_content_pdf(tmp_path / "land.pdf", pages=2, landscape=True)
    with pymupdf.open(str(content_land)) as d:
        d[1].set_rotation(180)
        rotated_path = tmp_path / "land_rot.pdf"
        d.save(str(rotated_path))

    out_land = tmp_path / "out_land.pdf"
    res = compose_pdf_overlay(rotated_path, tpl_pdf, out_land)
    assert res.page_count == 2
    assert res.page_traces[0].output_width > res.page_traces[0].output_height

    mixed = _make_sample_content_pdf(tmp_path / "mixed.pdf", pages=2, mixed_sizes=True)
    out_mixed = tmp_path / "out_mixed.pdf"
    res_m = compose_pdf_overlay(
        mixed,
        tpl_pdf,
        out_mixed,
        settings_dict={"page_size": "keep_content"},
    )
    val = validate_composed_pdf(out_mixed, mixed, 2, "pdf_overlay", insp.safe_area_json, page_traces=res_m.page_traces)
    codes = {i["code"] for i in val.issues}
    assert "MIXED_OUTPUT_DIMENSIONS" in codes


def test_scanned_pdf_missing_fonts_and_oversized_collision_validation(tmp_path):
    lh_raw = _make_sample_letterhead_pdf(tmp_path / "lh.pdf")
    insp = inspect_and_normalize_template(lh_raw.read_bytes(), ".pdf")
    tpl_pdf = tmp_path / "lh_norm.pdf"
    tpl_pdf.write_bytes(insp.normalized_pdf_bytes)

    img = Image.new("RGB", (600, 840), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((80, 150), "SCANNED DOCUMENT", fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    scan_pdf = tmp_path / "scanned.pdf"
    sd = pymupdf.open()
    sp = sd.new_page(width=595.28, height=841.89)
    sp.insert_image(sp.rect, stream=buf.getvalue())
    sd.save(str(scan_pdf))
    sd.close()

    out_scan = tmp_path / "out_scan.pdf"
    res_scan = compose_pdf_overlay(scan_pdf, tpl_pdf, out_scan)
    val_scan = validate_composed_pdf(out_scan, scan_pdf, 1, "pdf_overlay", insp.safe_area_json, page_traces=res_scan.page_traces)
    assert any(i["code"] == "SCANNED_PDF_DETECTED" for i in val_scan.issues)

    oversized_pdf = _make_sample_content_pdf(tmp_path / "over.pdf", pages=1, oversized=True)
    out_over = tmp_path / "out_over.pdf"
    res_over = compose_pdf_overlay(
        oversized_pdf,
        tpl_pdf,
        out_over,
        settings_dict={"placement_mode": "custom", "content_scale": 1.25, "offset_x": -30, "offset_y": -10},
    )
    val_over = validate_composed_pdf(
        out_over,
        oversized_pdf,
        1,
        "pdf_overlay",
        insp.safe_area_json,
        page_traces=res_over.page_traces,
        settings_dict={"placement_mode": "custom"},
    )
    assert val_over.is_valid is False
    assert val_over.error_count >= 1

    unemb_pdf = tmp_path / "unembedded.pdf"
    udoc = pymupdf.open()
    upage = udoc.new_page(width=595.28, height=841.89)
    upage.insert_text((72, 160), "Missing Font Sample", fontsize=12, fontname="helv")
    udoc.save(str(unemb_pdf))
    udoc.close()
    with pymupdf.open(str(unemb_pdf)) as check_doc:
        p0 = check_doc[0]
        f_xref = check_doc.get_new_xref()
        check_doc.update_object(f_xref, "<< /Type /Font /Subtype /Type1 /BaseFont /CustomCorporateSans >>")
        res_type, res_val = check_doc.xref_get_key(p0.xref, "Resources")
        if res_type == "xref":
            res_xref = int(res_val.split()[0])
            check_doc.xref_set_key(res_xref, "Font/F99", f"{f_xref} 0 R")
        else:
            check_doc.xref_set_key(p0.xref, "Resources", f"<< /Font << /F99 {f_xref} 0 R >> >>")
        unemb_pdf_2 = tmp_path / "unembedded_2.pdf"
        check_doc.save(str(unemb_pdf_2))
    out_unemb = tmp_path / "out_unemb.pdf"
    res_u = compose_pdf_overlay(unemb_pdf_2, tpl_pdf, out_unemb)
    val_u = validate_composed_pdf(out_unemb, unemb_pdf_2, 1, "pdf_overlay", insp.safe_area_json, page_traces=res_u.page_traces)
    assert any(i["code"] == "MISSING_UNEMBEDDED_FONTS" for i in val_u.issues)

    two_pg = _make_sample_content_pdf(tmp_path / "two_pg.pdf", pages=2)
    out_ov = tmp_path / "out_ov.pdf"
    res_ov = compose_pdf_overlay(
        two_pg,
        tpl_pdf,
        out_ov,
        settings_dict={"page_overrides_json": {"2": {"offset_x": 18.0, "offset_y": 14.0}}},
    )
    assert res_ov.page_traces[0].content_target_rect != res_ov.page_traces[1].content_target_rect


def test_docx_and_txt_smart_reflow_with_libreoffice(tmp_path, ensure_docx_fixture):
    if find_libreoffice_binary() is None:
        pytest.skip("LibreOffice not installed in test environment.")

    lh_raw = _make_sample_letterhead_pdf(tmp_path / "lh_reflow.pdf")
    insp = inspect_and_normalize_template(lh_raw.read_bytes(), ".pdf")
    tpl_pdf = tmp_path / "lh_reflow_norm.pdf"
    tpl_pdf.write_bytes(insp.normalized_pdf_bytes)

    out_docx_pdf = tmp_path / "docx_reflow.pdf"
    workdir = tmp_path / "work_docx"
    workdir.mkdir()
    res, summary, rendered_pdf = compose_docx_reflow(
        source_docx_path=ensure_docx_fixture,
        first_template_pdf_path=tpl_pdf,
        output_pdf_path=out_docx_pdf,
        workdir=workdir,
        settings_dict={
            "margin_top": insp.safe_area_json["top"],
            "margin_bottom": insp.safe_area_json["bottom"],
            "margin_left": insp.safe_area_json["left"],
            "margin_right": insp.safe_area_json["right"],
        },
    )
    assert res.page_count >= 3
    assert summary.table_count == 1
    assert summary.image_count == 1
    assert summary.signature_blocks_protected >= 1

    # Validate against pre-overlay LibreOffice PDF so letterhead does not skew metrics
    val = validate_composed_pdf(
        output_pdf_path=out_docx_pdf,
        source_pdf_path=rendered_pdf,
        expected_source_pages=None,
        processing_mode="smart_reflow",
        safe_area_first=insp.safe_area_json,
        page_traces=res.page_traces,
    )
    assert val.is_valid is True
    assert val.error_count == 0

    with pymupdf.open(str(out_docx_pdf)) as doc:
        for pg in doc:
            assert "NORTHSTAR DEMO" in pg.get_text()
        last_text = doc[-1].get_text()
        assert "Thanking you" in last_text
        assert "Alex Rivera" in last_text

    txt_file = tmp_path / "long_notice.txt"
    long_body = "\n\n".join(
        [f"Paragraph {i}: Northstar operational policy compliance record and declaration statement." * 3 for i in range(1, 35)]
    )
    txt_file.write_text(
        f"# POLICY NOTICE\n\n{long_body}\n\nThanking you,\nName: Alex Rivera\nDate: 07/12/2026",
        encoding="utf-8",
    )

    out_txt_pdf = tmp_path / "txt_reflow.pdf"
    work_txt = tmp_path / "work_txt"
    work_txt.mkdir()
    res_txt, _, rendered_txt_pdf = compose_txt_reflow(
        source_txt_path=txt_file,
        first_template_pdf_path=tpl_pdf,
        output_pdf_path=out_txt_pdf,
        workdir=work_txt,
        settings_dict={
            "margin_top": insp.safe_area_json["top"],
            "margin_bottom": insp.safe_area_json["bottom"],
            "margin_left": insp.safe_area_json["left"],
            "margin_right": insp.safe_area_json["right"],
        },
    )
    assert res_txt.page_count >= 2
    val_txt = validate_composed_pdf(
        output_pdf_path=out_txt_pdf,
        source_pdf_path=rendered_txt_pdf,
        expected_source_pages=None,
        processing_mode="smart_reflow",
        safe_area_first=insp.safe_area_json,
        page_traces=res_txt.page_traces,
    )
    assert val_txt.is_valid is True
    with pymupdf.open(str(out_txt_pdf)) as tdoc:
        for pg in tdoc:
            assert "www.northstar-demo.example" in pg.get_text()
