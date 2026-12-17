"""tests/test_docproc_coordinates.py — one coordinate space in docproc (D28, atrium-project#84).

Every box digital-convert writes is on the displayed page: origin top-left of the CropBox, after
/Rotate, in points with the page's /UserUnit applied (the docproc 1.1 draft). That is the page a viewer, pdfium and the ATR render, so the ATR's
blocks and digital-convert's lines can be matched by box when ocr-postprocess merges a mixed document
(H6). pdfplumber, the light engine's reader, applies /Rotate but measures from the MediaBox (and its
own CropBox is wrong on pages rotated 180 or 270), so `digital_ir.PageFrame` maps its boxes.

The check is independent of that code: each PDF below carries one word, the page is rendered by
pdfium at 4 px/pt, and the word's docproc box must hold the ink of the render (a glyph's box is a
little larger than its ink), and the page's width and height must be pdfium's.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tests" / "fixtures" / "digital"))

import make_fixtures as mf  # noqa: E402

from api_util import digital_to_json as d2j  # noqa: E402
from api_util import docproc_writer  # noqa: E402
from api_util.digital_ir import PageFrame  # noqa: E402

pytest.importorskip("pdfplumber")
pdfium = pytest.importorskip("pypdfium2")
pytest.importorskip("jsonschema")

SCALE = 4.0
#: How far a glyph's box may reach beyond its ink, in pt (ascender/descender room, side bearings).
SLACK = 6.0


def _pdf(mediabox, cropbox=None, rotate=0, userunit=None, x=200, y=500) -> bytes:
    stream = f"BT /F1 24 Tf {x} {y} Td (HXH) Tj ET".encode("ascii")
    extra = ""
    if cropbox:
        extra += " /CropBox [%s]" % " ".join(str(v) for v in cropbox)
    if rotate:
        extra += f" /Rotate {rotate}"
    if userunit:
        extra += f" /UserUnit {userunit}"
    page = "<< /Type /Page /Parent 2 0 R /MediaBox [%s]%s /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>"
    return mf._serialize_pdf(
        {
            1: b"<< /Type /Catalog /Pages 2 0 R >>",
            2: b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            3: (page % (" ".join(str(v) for v in mediabox), extra)).encode("ascii"),
            4: mf._stream_obj(stream),
            5: mf.FONT_CLEAN,
        }
    )


def _ink(data: bytes):
    """pdfium's page size and the ink box of its render, in pt on the displayed page."""
    document = pdfium.PdfDocument(data)
    page = document[0]
    try:
        width, height = page.get_size()
        bitmap = page.render(scale=SCALE, grayscale=True)
        raw = bytes(bitmap.buffer)
        xs, ys = [], []
        for row in range(bitmap.height):
            start = row * bitmap.stride
            for col in range(bitmap.width):
                if raw[start + col * bitmap.n_channels] < 128:
                    xs.append(col)
                    ys.append(row)
        bitmap.close()
    finally:
        page.close()
        document.close()
    return (width, height), (
        min(xs) / SCALE,
        min(ys) / SCALE,
        (max(xs) + 1) / SCALE,
        (max(ys) + 1) / SCALE,
    )


CASES = {
    "plain": dict(mediabox=[0, 0, 612, 792]),
    "MediaBox offset": dict(mediabox=[50, 100, 662, 892], x=250, y=600),
    "CropBox": dict(mediabox=[0, 0, 612, 792], cropbox=[50, 100, 562, 742]),
    "Rotate 90": dict(mediabox=[0, 0, 612, 792], rotate=90),
    "Rotate 180": dict(mediabox=[0, 0, 612, 792], rotate=180),
    "Rotate 270": dict(mediabox=[0, 0, 612, 792], rotate=270),
    "CropBox, Rotate 90": dict(mediabox=[0, 0, 612, 792], cropbox=[50, 100, 562, 742], rotate=90),
    "CropBox, Rotate 270": dict(mediabox=[0, 0, 612, 792], cropbox=[50, 100, 562, 742], rotate=270),
    "all three, Rotate 180": dict(
        mediabox=[50, 100, 662, 892], cropbox=[80, 150, 600, 850], rotate=180, x=250, y=600
    ),
    "CropBox beyond the MediaBox": dict(mediabox=[0, 0, 612, 792], cropbox=[-20, 100, 562, 900]),
}


def _docproc(tmp_path: Path, data: bytes) -> dict:
    pdf = tmp_path / "page.pdf"
    pdf.write_bytes(data)
    document, _ = d2j.prepare(str(pdf))
    return docproc_writer.build_docproc(document)  # validated against the 1.1 draft


@pytest.mark.parametrize("case", list(CASES), ids=list(CASES))
def test_a_box_is_on_the_displayed_page(tmp_path, case):
    data = _pdf(**CASES[case])
    (width, height), ink = _ink(data)
    (page,) = _docproc(tmp_path, data)["pages"]
    assert (page["width"], page["height"]) == (
        pytest.approx(width, abs=0.01),
        pytest.approx(height, abs=0.01),
    )
    (block,) = page["blocks"]
    (line,) = block["lines"]
    box = line["bbox"]
    assert box[0] <= ink[0] + 0.5 and box[1] <= ink[1] + 0.5, (box, ink)
    assert box[2] >= ink[2] - 0.5 and box[3] >= ink[3] - 0.5, (box, ink)
    assert all(abs(b - i) <= SLACK for b, i in zip(box, ink, strict=True)), (box, ink)
    assert block["bbox"] == box
    assert "userUnit" not in page


#: A word that crosses an edge of the displayed page.
EDGES = {
    "left of the CropBox": dict(mediabox=[0, 0, 612, 792], cropbox=[100, 100, 512, 692], x=90),
    "left of the MediaBox": dict(mediabox=[0, 0, 612, 792], x=-12),
    "above the page": dict(mediabox=[0, 0, 612, 792], y=785),
    "CropBox, Rotate 90": dict(
        mediabox=[0, 0, 612, 792], cropbox=[100, 100, 512, 692], rotate=90, x=90
    ),
}


@pytest.mark.parametrize("case", list(EDGES), ids=list(EDGES))
def test_a_line_beyond_an_edge_keeps_its_text_and_the_part_of_its_box_the_page_shows(
    tmp_path, case
):
    """docproc 1.1 has no negative coordinate: a PDF line that starts beyond an edge made the strict
    check fail the whole document (exit 1, 14 December). Its box is clipped to the page; its text
    stays whole and the box still holds the ink the page shows."""
    data = _pdf(**EDGES[case])
    (width, height), ink = _ink(data)
    (page,) = _docproc(tmp_path, data)["pages"]  # build_docproc raises DocprocError when invalid
    (block,) = page["blocks"]
    (line,) = block["lines"]
    assert line["text"] == "HXH" and block["content"] == "HXH"
    box = line["bbox"]
    assert 0.0 <= box[0] <= box[2] <= width + 0.01 and 0.0 <= box[1] <= box[3] <= height + 0.01, box
    assert 0.0 in box[:2], box  # it reaches the edge it crosses
    assert line["bboxPrecision"] == "measured"
    assert box[0] <= ink[0] + 0.5 and box[1] <= ink[1] + 0.5, (box, ink)
    assert box[2] >= ink[2] - 0.5 and box[3] >= ink[3] - 0.5, (box, ink)
    assert block["bbox"] == box


def test_the_user_unit_is_applied_once_and_written_for_information(tmp_path):
    """D28 with the docproc 1.1 draft (`userUnit`: "coordinates already include this scale";
    ARUP-CAS/aiscr-docs-pipeline#22): with UserUnit 2 the page and its boxes are twice the points,
    as the open ATR measures them, and `userUnit` is still written. Until 12-16 the numbers stayed
    in the page's own units, half the ATR's (chain run of 2026-12-16)."""
    plain = _docproc(tmp_path, _pdf(mediabox=[0, 0, 612, 792]))["pages"][0]
    scaled = _docproc(tmp_path, _pdf(mediabox=[0, 0, 612, 792], userunit=2))["pages"][0]
    assert scaled["userUnit"] == 2.0
    assert (scaled["width"], scaled["height"]) == (2 * plain["width"], 2 * plain["height"])
    doubled = [2 * v for v in plain["blocks"][0]["lines"][0]["bbox"]]
    assert scaled["blocks"][0]["lines"][0]["bbox"] == pytest.approx(doubled, abs=0.002)


def _two_lines(rotate: int) -> bytes:
    """A page with two upright lines in user space, then turned by /Rotate."""
    stream = b"BT /F1 14 Tf 72 700 Td (Prvni radek zpravy) Tj 0 -40 Td (Druhy radek zpravy) Tj ET"
    extra = f" /Rotate {rotate}" if rotate else ""
    page = "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792]%s /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>"
    return mf._serialize_pdf(
        {
            1: b"<< /Type /Catalog /Pages 2 0 R >>",
            2: b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            3: (page % extra).encode("ascii"),
            4: mf._stream_obj(stream),
            5: mf.FONT_CLEAN,
        }
    )


def _lines(docproc: dict) -> list:
    page = docproc["pages"][0]
    blocks = sorted(page["blocks"], key=lambda b: b["readingOrder"])
    return [(line["text"], line["bbox"]) for b in blocks for line in b.get("lines") or []]


@pytest.mark.parametrize("rotate", [90, 180, 270])
def test_text_upright_before_rotate_reads_as_it_was_set(tmp_path, rotate):
    """atrium-project#84 Q3 (the rotated-page check, chain run of 2026-12-16): text set upright on a
    page later turned by /Rotate came out with its lines in reverse order at 90 and 270, and with its
    letters reversed at 180, since the reader read the displayed page. It is read upright now, in
    the order it was set; only its boxes are on the displayed page, where pdfium draws its ink."""
    plain = _lines(_docproc(tmp_path, _two_lines(0)))
    data = _two_lines(rotate)
    turned = _docproc(tmp_path, data)
    assert (
        [text for text, _ in _lines(turned)]
        == [text for text, _ in plain]
        == [
            "Prvni radek zpravy",
            "Druhy radek zpravy",
        ]
    )
    page = turned["pages"][0]
    (width, height), ink = _ink(data)
    assert (page["width"], page["height"]) == pytest.approx((width, height), abs=0.01)
    boxes = [box for _, box in _lines(turned)]
    union = [
        min(b[0] for b in boxes),
        min(b[1] for b in boxes),
        max(b[2] for b in boxes),
        max(b[3] for b in boxes),
    ]
    assert union[0] <= ink[0] + 0.5 and union[1] <= ink[1] + 0.5
    assert union[2] >= ink[2] - 0.5 and union[3] >= ink[3] - 0.5
    assert all(u - SLACK <= i <= u + SLACK for u, i in zip(union, ink, strict=True))


def test_a_rotated_page_whose_text_is_upright_as_displayed_is_read_as_before():
    """The reading frame turns only when most characters are not upright on the displayed page: a
    landscape table set turned so that /Rotate shows it upright keeps the displayed frame."""
    frame = PageFrame(
        mediabox=(0.0, 0.0, 612.0, 792.0), cropbox=(0.0, 0.0, 612.0, 792.0), rotation=90
    )
    assert frame.reader_rotation == 90 and not frame.is_identity
    turned = PageFrame(
        mediabox=(0.0, 0.0, 612.0, 792.0),
        cropbox=(0.0, 0.0, 612.0, 792.0),
        rotation=90,
        read_rotation=0,
    )
    # The same user-space point, read upright (frame 0) or as displayed (frame 90), lands at one place.
    assert turned.point(72.0, 92.0) == pytest.approx(frame.point(700.0, 72.0))


def test_an_unrotated_page_at_the_origin_is_left_as_read():
    frame = PageFrame(mediabox=(0.0, 0.0, 612.0, 792.0), cropbox=(0.0, 0.0, 612.0, 792.0))
    assert frame.is_identity and frame.size == (612.0, 792.0)
    assert frame.to_display([10.0, 20.0, 30.0, 40.0]) == [10.0, 20.0, 30.0, 40.0]


def test_a_blank_page_is_routed_empty_and_keeps_the_document_off_the_atr(tmp_path):
    """D29: a page whose rendering shows nothing has no `pages[]` entry and is routed `empty`; with
    text on the other pages nothing goes to the ATR, so digital-convert's docproc is the stored one."""
    text = b"BT /F1 12 Tf 72 720 Td (Zprava o vyzkumu.) Tj ET"
    objects = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        2: b"<< /Type /Pages /Kids [3 0 R 5 0 R] /Count 2 >>",
        3: b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 7 0 R >> >> /Contents 4 0 R >>",
        4: mf._stream_obj(text),
        5: b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 6 0 R >>",
        6: mf._stream_obj(b"1 g 0 0 612 792 re f"),  # a white page-sized fill: drawn, but blank
        7: mf.FONT_CLEAN,
    }
    docproc = _docproc(tmp_path, mf._serialize_pdf(objects))
    assert [page["pageNumber"] for page in docproc["pages"]] == [1]
    assert [(row["page"], row["route"]) for row in docproc["metadata"]["routing"]["pages"]] == [
        (1, "digital-convert"),
        (2, "empty"),
    ]
    assert not docproc_writer.needs_atr(docproc)


def test_the_blank_page_threshold_is_a_paradata_parameter(tmp_path):
    """What made a text-less page `blank` shaped the routing, so the run's paradata name it."""
    from api_util import digital_pdf
    from atrium_paradata import ParadataLogger

    data = mf.blank_page_pdf()
    pdf = tmp_path / "blank_page.pdf"
    pdf.write_bytes(data)
    document, _ = d2j.prepare(str(pdf))
    docproc = docproc_writer.build_docproc(document)
    run = ParadataLogger(program="digital-convert", config={}, paradata_dir=None)
    d2j.record_run(
        run,
        document,
        docproc,
        {"data": data, "media_type": "application/pdf"},
        d2j.docproc_bytes(docproc),
    )
    run.finalize()
    assert run.record["parameters"]["blank_page"] == {
        "render_dpi": digital_pdf.BLANK_RENDER_DPI,
        "ink_level": digital_pdf.BLANK_INK_LEVEL,
    }
    assert [(o["name"], o["stored"]) for o in run.record["outputs"]] == [("atr/docproc-json", True)]
