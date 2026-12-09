"""A born-digital PDF's pictures and the text inside them (atrium-digital-convert#5, Dana's review of
the AMČR samples, 12-08), and the doubled letters of a shadowed font.

* images and drawings close together are one picture, on every page; a corner logo, a background
  and a full-page scan are none (`api_util/digital_graphics.py`);
* text inside a picture is kept only when it is long and reads as words; a figure-only page keeps its
  three longest lines;
* letters a shadow doubles are read once, and the line says so (`repair:doubled-glyphs`).

The real samples are private, so the cases are synthetic, built as the AMČR PDFs draw them
(`tests/fixtures/digital/make_fixtures.py`).
"""

from __future__ import annotations

import importlib.util
from collections import Counter
from pathlib import Path

import pytest

pytest.importorskip("pdfplumber")

from api_util import digital_graphics as G  # noqa: E402
from api_util import digital_pdf, docproc_writer  # noqa: E402
from api_util import digital_to_json as d2j  # noqa: E402

PAGE = (612.0, 792.0)


def _make_fixtures():
    spec = importlib.util.spec_from_file_location(
        "make_fixtures", Path(__file__).parent / "fixtures" / "digital" / "make_fixtures.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


mf = _make_fixtures()


@pytest.fixture(scope="module")
def fixtures(tmp_path_factory):
    out = tmp_path_factory.mktemp("graphics")
    for name in (
        "shadow_heading.pdf",
        "split_picture.pdf",
        "vector_plan.pdf",
        "logo_title.pdf",
        "stamped_scan.pdf",
        "table.pdf",
        "minimal.pdf",
    ):
        (out / name).write_bytes(mf.BUILDERS[name]())
    return out


def _docproc(path):
    document, _ = d2j.prepare(str(path))
    return document, docproc_writer.build_docproc(document)


def _figures(docproc, page=1):
    found = next(p for p in docproc["pages"] if p["pageNumber"] == page)
    return [b for b in found["blocks"] if b["type"] == "figure"]


def _texts(docproc, page=1):
    found = next(p for p in docproc["pages"] if p["pageNumber"] == page)
    return [ln["text"] for b in found["blocks"] for ln in b.get("lines") or []]


def _paradata(path, document, docproc):
    from atrium_paradata import ParadataLogger

    run = ParadataLogger(program="digital-convert", config={}, paradata_dir=None)
    d2j.record_run(
        run,
        document,
        docproc,
        {"data": Path(path).read_bytes(), "media_type": "application/pdf"},
        d2j.docproc_bytes(docproc),
    )
    run.finalize()
    return run.record["parameters"]


# ── grouping ──────────────────────────────────────────────────────────────────


def test_tiles_close_together_are_one_picture_and_its_box_their_union():
    tiles = [[100, 100, 200, 180], [202, 100, 302, 180], [100, 182, 200, 262], [202, 182, 302, 262]]
    (picture,) = G.page_candidates(*PAGE, tiles, [])
    assert picture.bbox == [100.0, 100.0, 302.0, 262.0]
    assert (picture.images, picture.source) == (4, G.SOURCE_RASTER)


def test_pictures_apart_stay_apart():
    a, b = [100, 100, 200, 180], [100 + 100 + G.PICTURE_GAP + 1, 100, 400, 180]
    assert len(G.page_candidates(*PAGE, [a, b], [])) == 2


def test_the_merge_gap_is_a_setting(monkeypatch):
    """FIGURE_MERGE_GAP_PT (10 pt by default): two photos 8 pt apart are one picture; with the gap
    at 5 pt, two."""
    a, b = [100, 100, 200, 180], [208, 100, 308, 180]
    assert G.figure_merge_gap() == 10.0
    assert len(G.page_candidates(*PAGE, [a, b], [])) == 1
    monkeypatch.setenv("FIGURE_MERGE_GAP_PT", "5")
    assert len(G.page_candidates(*PAGE, [a, b], [])) == 2
    assert G.rule()["gap_pt"] == 5.0


def _scattered(n, x0=60.0, y0=120.0, step=40.0, cols=10):
    """`n` short curves 30 pt apart: a drawing in parts no merge gap joins."""
    return [
        (
            x0 + step * (i % cols),
            y0 + step * (i // cols),
            x0 + step * (i % cols) + 10,
            y0 + step * (i // cols) + 10,
            G.KIND_CURVE,
        )
        for i in range(n)
    ]


def test_a_drawing_sheet_is_one_picture_with_its_frame_as_its_box():
    """CTX202100048 pp. 52-53: a plan and its section drawn apart inside one frame over most of the
    page. A frame holding SHEET_MIN_STROKES curves and diagonal lines is one picture, its box the
    frame; with fewer strokes inside, the frame is a border and the strokes stay apart."""
    frame = (40.0, 100.0, 572.0, 700.0, G.KIND_FRAME)
    (sheet,) = G.page_candidates(*PAGE, [], [frame, *_scattered(G.SHEET_MIN_STROKES)])
    assert sheet.bbox == [40.0, 100.0, 572.0, 700.0] and sheet.source == G.SOURCE_VECTOR
    assert G.page_candidates(*PAGE, [], [frame, *_scattered(10)]) == []


def test_a_background_does_not_swallow_the_photo_on_it():
    """An image covering the page is a candidate alone: grouped, the photo on it would go with it."""
    stats = Counter()
    candidates = G.page_candidates(*PAGE, [[0, 0, 612, 792], [100, 100, 300, 260]], [])
    (pictures,) = G.keep_pictures([(*PAGE, candidates)], stats=stats)
    assert [p.bbox for p in pictures] == [[100.0, 100.0, 300.0, 260.0]]
    assert stats["dropped_background"] == 1


def test_strokes_are_a_drawing_with_a_curve_and_enough_of_them():
    curves = [(100, 100, 150, 150, G.KIND_CURVE), (148, 120, 200, 170, G.KIND_LINE)]
    assert G.page_candidates(*PAGE, [], curves) == [], "two strokes are no drawing"
    three = curves + [(190, 160, 260, 220, G.KIND_CURVE)]
    (drawing,) = G.page_candidates(*PAGE, [], three)
    assert drawing.source == G.SOURCE_VECTOR
    fills = [
        (100, 100, 150, 150, G.KIND_FILL),
        (152, 100, 200, 150, G.KIND_FILL),
        (100, 152, 200, 200, G.KIND_FILL),
    ]
    assert G.page_candidates(*PAGE, [], fills) == [], "shaded boxes alone are no drawing"


def test_an_icon_is_no_picture_at_any_share():
    assert G.page_candidates(*PAGE, [[10, 10, 26, 26]], []) == []


@pytest.mark.parametrize(
    "box, reason",
    [
        ([550, 20, 590, 60], "dropped_small"),  # a 40 pt corner logo: 0.3 % of the page
        ([0, 0, 612, 760], "dropped_background"),  # 96 % of the page
    ],
)
def test_logos_and_backgrounds_are_no_pictures(box, reason):
    stats = Counter()
    (pictures,) = G.keep_pictures([(*PAGE, G.page_candidates(*PAGE, [box], []))], stats=stats)
    assert pictures == [] and stats[reason] == 1


def test_the_shares_are_settings(monkeypatch):
    logo = [[550, 20, 590, 60]]
    monkeypatch.setenv("FIGURE_MIN_PAGE_SHARE", "0.001")
    (pictures,) = G.keep_pictures([(*PAGE, G.page_candidates(*PAGE, logo, []))])
    assert len(pictures) == 1
    monkeypatch.setenv("FIGURE_MAX_PAGE_SHARE", "0.002")
    (pictures,) = G.keep_pictures([(*PAGE, G.page_candidates(*PAGE, logo, []))])
    assert pictures == []


def test_a_picture_repeated_at_one_place_is_furniture():
    logo = [[60, 20, 200, 80]]  # 2.7 % of the page, over 3 % with the min share lowered below
    pages = [(*PAGE, G.page_candidates(*PAGE, logo, [])) for _ in range(3)]
    stats = Counter()
    kept = G.keep_pictures(pages, min_share=0.0, stats=stats)
    assert kept == [[], [], []] and stats["dropped_repeated"] == 3


def test_a_group_under_text_is_its_background():
    """A watermark under a page of text: text covers more than PICTURE_MAX_TEXT_SHARE of it."""
    words = [[100, 100 + 14 * i, 300, 110 + 14 * i] for i in range(10)]
    stats = Counter()
    candidates = G.page_candidates(*PAGE, [[90, 90, 310, 250]], [], words)
    (pictures,) = G.keep_pictures([(*PAGE, candidates)], stats=stats)
    assert pictures == [] and stats["dropped_under_text"] == 1


# ── text inside pictures ───────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "text, kept",
    [
        ("Legenda: zlute plochy jsou zahloubene objekty", True),
        ("Obývací pokoj 25,3 m² a kuchyně", True),
        ("A1", False),
        ("+0,000 -1,250 +2,500 -3,000", False),
        ("XJ3 QW7 BK12 ZZ9 PP0 KL8", False),
        ("Obr. 3", False),
    ],
)
def test_text_inside_a_picture_is_kept_when_long_and_words(text, kept):
    assert G.keeps_figure_text(text) is kept


def test_a_labelled_photo_keeps_its_legend_and_loses_its_label(fixtures):
    """split_picture.pdf: four tiles are one picture (`images:4`), the photo beside it another; the
    corner logo and the icon are none. Inside the tiled photo the legend stays and "A1" goes; the
    paragraph and the caption are outside, and stay."""
    document, docproc = _docproc(fixtures / "split_picture.pdf")
    figures = _figures(docproc)
    assert [f["flags"] for f in figures] == [
        ["source:raster", "images:4", "labels-dropped:1"],
        ["source:raster"],
    ]
    texts = _texts(docproc)
    assert "A1" not in texts
    assert "Legenda: zlute plochy jsou zahloubene objekty" in texts
    assert "Obr. 1 Sonda 3, pohled od severu." in texts
    params = _paradata(fixtures / "split_picture.pdf", document, docproc)
    assert params["spatial_images_num"] == 2
    assert (params["images_merged"], params["figures_dropped_small"]) == (3, 1)
    assert params["figure_text_lines_dropped"] == 1
    assert params["pictures"] == G.rule() and params["figure_text"] == G.text_rule()


def test_a_vector_plan_is_one_picture_and_keeps_its_title_block(fixtures):
    """vector_plan.pdf: a plan drawn as vectors over 59 % of the page, all its text inside: a
    figure-only page. Six labels go; the title stays as words, the coordinate line and the object
    number as the longest lines."""
    document, docproc = _docproc(fixtures / "vector_plan.pdf")
    (figure,) = _figures(docproc)
    assert figure["flags"] == ["source:vector", "labels-dropped:6"]
    assert sorted(_texts(docproc)) == sorted(
        [
            "Plan sondy 3, situace vykopu a profily",
            "M 1:50 / JTSK 744 123,45 / 1 045 678,90",
            "Obj. 500 a 501",
        ]
    )
    params = _paradata(fixtures / "vector_plan.pdf", document, docproc)
    assert (params["figure_only_pages"], params["figure_text_lines_dropped"]) == (1, 6)
    page = docproc["pages"][0]
    assert (page["textLayer"], page.get("needsAtr", False)) == ("digital", False)


def test_a_title_page_over_a_background_shows_no_picture(fixtures):
    document, docproc = _docproc(fixtures / "logo_title.pdf")
    assert docproc_writer.figure_pages(docproc) == []
    assert _texts(docproc) == ["NALEZOVA ZPRAVA", "Archeologicky vyzkum v Hostivici, 2019"]
    params = _paradata(fixtures / "logo_title.pdf", document, docproc)
    assert params["spatial_images_num"] == 0
    assert (params["figures_dropped_background"], params["figures_dropped_small"]) == (1, 1)


def test_a_page_without_pictures_keeps_every_line_and_a_table_keeps_its_cells(fixtures):
    for name in ("minimal.pdf", "table.pdf"):
        document, docproc = _docproc(fixtures / name)
        assert docproc_writer.figure_pages(docproc) == [], name
        assert "figure_text_lines_dropped" not in _paradata(fixtures / name, document, docproc)


def test_every_docproc_still_validates(fixtures):
    for name in ("shadow_heading.pdf", "split_picture.pdf", "vector_plan.pdf", "logo_title.pdf"):
        _, docproc = _docproc(fixtures / name)
        assert docproc_writer.problems(docproc) == [], name


# ── doubled letters ────────────────────────────────────────────────────────────


def test_a_shadowed_heading_and_a_doubled_font_are_read_once_and_noted(fixtures):
    """shadow_heading.pdf: the narrow letters a 3.2 pt shadow doubled, and "oobbddoobbnnee", are read
    once; each such line carries `repair:doubled-glyphs`, and a line of real double letters stays."""
    document, docproc = _docproc(fixtures / "shadow_heading.pdf")
    lines = {
        ln["text"]: ln.get("flags", [])
        for b in docproc["pages"][0]["blocks"]
        for ln in b.get("lines") or []
    }
    assert lines == {
        "Hostivice ilustrace": ["repair:doubled-glyphs"],
        "obdobne": ["repair:doubled-glyphs"],
        "Hall a Mississippi 1100, Ottawa a Tallinn.": [],
    }
    assert _paradata(fixtures / "shadow_heading.pdf", document, docproc)["doubled_glyph_lines"] == 2


def _char(text, x0, width=10.0, size=20.0, top=100.0):
    return {
        "text": text,
        "x0": x0,
        "x1": x0 + width,
        "top": top,
        "bottom": top + size,
        "size": size,
    }


def test_letter_pairs_that_overlap_are_read_once_keeping_the_copy_painted_last():
    chars = []
    for i, ch in enumerate("example"):
        chars += [_char(ch, 10.0 * i), _char(ch, 10.0 * i + 8.0)]
    order = {id(char): n for n, char in enumerate(chars)}
    word = {"text": "".join(c["text"] for c in chars), "chars": list(chars)}
    assert digital_pdf._undouble(word, order) == 7
    assert word["text"] == "example" and word["repaired"]
    assert word["chars"] == chars[1::2]


@pytest.mark.parametrize(
    "text, step",
    [
        ("HHaallll", 10.0),  # pairs side by side, none overlapping its copy
        ("ssee", 4.0),  # too few pairs
        ("aaaaaa", 8.0),  # one character only
        ("1100", 8.0),
    ],
)
def test_words_that_are_not_letter_pairs_stay(text, step):
    chars = [_char(ch, step * i) for i, ch in enumerate(text)]
    word = {"text": text, "chars": list(chars)}
    assert digital_pdf._undouble(word, {}) == 0 and word["text"] == text


def test_a_shadow_needs_one_offset_shared_by_several_letters():
    """`_overprints`' shadow rule: an offset shared by three pairs of two letters or more."""
    glyphs = []
    for i, ch in enumerate("ilia"):
        glyphs += [
            {
                "text": ch,
                "x0": 6.0 * i + 3.2,
                "x1": 6.0 * i + 8.76,
                "top": 103.2,
                "bottom": 123.2,
                "size": 20.0,
            },
            {
                "text": ch,
                "x0": 6.0 * i,
                "x1": 6.0 * i + 5.56,
                "top": 100.0,
                "bottom": 120.0,
                "size": 20.0,
            },
        ]
    drop, kept = digital_pdf._overprints(glyphs)
    assert drop == {id(g) for g in glyphs[0::2]}
    lone = glyphs[:4]  # two pairs, "i" and "l": no shared run
    assert digital_pdf._overprints(lone) == (set(), set())
