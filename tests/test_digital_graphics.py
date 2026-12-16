"""A born-digital PDF's pictures, their parts and their text (atrium-digital-convert#5, Dana's review of
the AMČR samples, 12-08; motyc's note and the user's rule of 12-09), and the doubled letters of a
shadowed font.

* images and drawings close together are one picture, on every page; a corner logo, a background
  and a full-page scan are none (`api_util/digital_graphics.py`);
* a picture's parts are its images where they are shown (their clip), its drawings, its drawing
  sheet and its drawn frame (one around this picture alone); a line on a part, or a text object of
  the embedded drawing that draws the picture, is the picture's text: kept, whatever it says, and
  written as its figure's `.t0` block; a line only in the box of merged pictures is the page's;
* lines drawn as thin filled rectangles are rules, and an image its text covers a quarter of is
  that text's background;
* letters a shadow doubles are read once, and the line says so (`repair:doubled-glyphs`).

The real samples are private, so the cases are synthetic, built as the AMČR PDFs draw them
(`tests/fixtures/digital/make_fixtures.py`), each named after the page of Dana's notes or of the 15
PDFs it stands for.
"""

from __future__ import annotations

import importlib.util
from collections import Counter
from pathlib import Path

import pytest

pytest.importorskip("pdfplumber")

from api_util import digital_graphics as G  # noqa: E402
from api_util import digital_ir, digital_pdf, docproc_writer  # noqa: E402
from api_util import digital_to_json as d2j  # noqa: E402

PAGE = (612.0, 792.0)

#: The synthetic twins of the pages of #5 (12-09).
PICTURE_FIXTURES = (
    "chart_frame.pdf",
    "plate_frame.pdf",
    "plan_sheet.pdf",
    "photo_pair.pdf",
    "grid_table.pdf",
    "title_strips.pdf",
    "clipped_map.pdf",
    "framed_photos.pdf",
    "photo_plates.pdf",
    "one_colour.pdf",
    "form_plan.pdf",
    "rotated_clip.pdf",
)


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
        *PICTURE_FIXTURES,
    ):
        (out / name).write_bytes(mf.BUILDERS[name]())
    return out


def _docproc(path):
    document, _ = d2j.prepare(str(path))
    return document, docproc_writer.build_docproc(document)


def _figures(docproc, page=1):
    """The page's figure blocks; none for a page digital-convert does not list (routed `atr` or
    `empty`, docproc 1.1)."""
    found = next((p for p in docproc["pages"] if p["pageNumber"] == page), {"blocks": []})
    return [b for b in found["blocks"] if b["type"] == "figure"]


def _texts(docproc, page=1):
    found = next(p for p in docproc["pages"] if p["pageNumber"] == page)
    return [ln["text"] for b in found["blocks"] for ln in b.get("lines") or []]


def _page_text(docproc, page=1):
    """The page's own lines: every text block but a figure's."""
    found = next(p for p in docproc["pages"] if p["pageNumber"] == page)
    return [ln["text"] for b in found["blocks"] if "parent" not in b for ln in b.get("lines") or []]


def _picture_text(docproc, figure, page=1):
    """The lines of a figure's text block (`<id>.t0`), in their order."""
    found = next(p for p in docproc["pages"] if p["pageNumber"] == page)
    return [
        ln["text"]
        for b in found["blocks"]
        if b.get("parent") == figure["id"]
        for ln in b.get("lines") or []
    ]


def _all_words(docproc):
    """Every word of the docproc: its lines, and the cells of its tables."""
    words = []
    for page in docproc["pages"]:
        for b in page["blocks"]:
            if b["type"] == "table":
                words += [
                    w
                    for row in b["cellGrid"]["rows"]
                    for c in row["cells"]
                    for w in c["text"].split()
                ]
            else:
                words += [w for ln in b.get("lines") or [] for w in ln["text"].split()]
    return words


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


def test_tiles_that_touch_are_one_picture_and_its_box_their_union():
    """Tiles of one photo touch (or overlap; #5, 12-10: 2,173 pairs of images on the 15 reports, 2
    more within 1 pt, none between 1 and 1.5 pt)."""
    tiles = [
        [100, 100, 200, 180],
        [200, 100, 300, 180],
        [100, 180, 200, 260],
        [200.5, 180, 300, 260],
    ]
    (picture,) = G.page_candidates(*PAGE, tiles, [])
    assert picture.bbox == [100.0, 100.0, 300.0, 260.0]
    assert (picture.images, picture.source) == (4, G.SOURCE_RASTER)


@pytest.mark.parametrize("apart", [2.0, 6.5, G.PICTURE_GAP + 1])
def test_photos_apart_stay_apart(apart):
    """The photos of a plate are set 2-10 pt apart (#5, 12-10: 124 pictures of 7 reports had merged
    them): two images join only within `IMAGE_TOUCH_PT`."""
    a, b = [100, 100, 200, 180], [200 + apart, 100, 400, 180]
    assert len(G.page_candidates(*PAGE, [a, b], [])) == 2


def test_a_drawing_joins_a_photo_within_the_merge_gap(monkeypatch):
    """FIGURE_MERGE_GAP_PT (10 pt by default) joins a stroke to an image or a stroke: a photo with a
    drawn scale bar 8 pt below it is one picture; with the gap at 5 pt, the photo stands alone (the
    scale bar, three strokes, a drawing too small to keep). The images' own gap follows a smaller
    merge gap."""
    photo = [[100, 100, 300, 260]]
    bar = [(100, 268, 160, 274, G.KIND_LINE), (160, 268, 220, 274, G.KIND_CURVE)]
    bar.append((220, 268, 280, 274, G.KIND_CURVE))
    assert G.figure_merge_gap() == 10.0
    (picture,) = G.page_candidates(*PAGE, photo, bar)
    assert picture.bbox == [100.0, 100.0, 300.0, 274.0] and picture.source == G.SOURCE_MIXED
    monkeypatch.setenv("FIGURE_MERGE_GAP_PT", "5")
    assert [c.source for c in G.page_candidates(*PAGE, photo, bar)] == [G.SOURCE_RASTER]
    assert (G.rule()["gap_pt"], G.rule()["image_gap_pt"]) == (5.0, G.IMAGE_TOUCH_PT)
    monkeypatch.setenv("FIGURE_MERGE_GAP_PT", "0")
    assert G.rule()["image_gap_pt"] == 0.0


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
    monkeypatch.setenv("FIGURE_MIN_IMAGE_SHARE", "0.001")
    (pictures,) = G.keep_pictures([(*PAGE, G.page_candidates(*PAGE, logo, []))])
    assert len(pictures) == 1
    monkeypatch.setenv("FIGURE_MAX_PAGE_SHARE", "0.002")
    (pictures,) = G.keep_pictures([(*PAGE, G.page_candidates(*PAGE, logo, []))])
    assert pictures == []


def test_a_small_photo_is_a_picture_and_a_drawing_as_small_is_not(monkeypatch):
    """#5 (12-10): a photo plate sets photos at 1-3 % of the page (CTX201600915 pp. 85-94). A picture
    holding an image has the floor `FIGURE_MIN_IMAGE_SHARE` (1 %), a drawing alone keeps
    `FIGURE_MIN_PAGE_SHARE` (3 %): a 2 % photo is a picture, a 2 % drawing is a logo; under 1 %, the
    photo is one too."""
    photo = [[100, 100, 200, 197]]  # 2.0 % of the page
    drawing = [(100, 300, 150, 350, G.KIND_CURVE), (150, 350, 200, 397, G.KIND_LINE)]
    drawing.append((100, 350, 200, 397, G.KIND_CURVE))
    stats = Counter()
    candidates = G.page_candidates(*PAGE, photo, drawing)
    (pictures,) = G.keep_pictures([(*PAGE, candidates)], stats=stats)
    assert [(p.kind, p.bbox) for p in pictures] == [("image", [100.0, 100.0, 200.0, 197.0])]
    assert stats["dropped_small"] == 1
    assert (G.rule()["min_image_share"], G.rule()["min_page_share"]) == (0.01, 0.03)
    monkeypatch.setenv("FIGURE_MIN_IMAGE_SHARE", "0.03")
    (pictures,) = G.keep_pictures([(*PAGE, candidates)])
    assert pictures == []


def test_a_picture_repeated_at_one_place_is_furniture():
    """The same image at the same place on three pages: a logo in the running header."""
    logo = [[60, 20, 200, 80]]  # 2.7 % of the page, over 3 % with the min share lowered below
    pages = [(*PAGE, G.page_candidates(*PAGE, logo, [], identities=["logo"])) for _ in range(3)]
    stats = Counter()
    kept = G.keep_pictures(pages, min_share=0.0, stats=stats)
    assert kept == [[], [], []] and stats["dropped_repeated"] == 3


def test_different_photos_at_one_place_are_pictures():
    """A photo plate (#5, 12-10; CTX201703695 pp. 339-529, a 3 x 3 grid page after page): a
    different photo at each place of the template on every page is a picture each, not furniture.
    An image whose data is unknown is no repeat either."""
    places = [[60, 60, 290, 230], [320, 60, 550, 230]]
    pages = [
        (*PAGE, G.page_candidates(*PAGE, places, [], identities=[f"a{n}", f"b{n}"]))
        for n in range(3)
    ]
    stats = Counter()
    kept = G.keep_pictures(pages, stats=stats)
    assert [len(p) for p in kept] == [2, 2, 2] and not stats["dropped_repeated"]
    unknown = [(*PAGE, G.page_candidates(*PAGE, places, [])) for _ in range(3)]
    assert [len(p) for p in G.keep_pictures(unknown)] == [2, 2, 2]


def test_the_place_of_a_repeat_is_where_it_is_placed():
    """The same image shown through one frame on two pages (#5, 12-09; CTX202200566 pp. 42-56): the
    same box where shown, placed apart, is two pictures. Placed at one place it is a repeat."""
    shown = [[100, 200, 400, 400]]

    def page(placed):
        return (
            *PAGE,
            G.page_candidates(*PAGE, shown, [], placements=[placed], identities=["photo"]),
        )

    stats = Counter()
    kept = G.keep_pictures([page([72, 180, 472, 480]), page([90, 150, 450, 430])], stats=stats)
    assert [len(p) for p in kept] == [1, 1] and not stats["dropped_repeated"]
    assert kept[0][0].bbox == [100.0, 200.0, 400.0, 400.0]
    same = [page([72, 180, 472, 480]) for _ in range(2)]
    assert G.keep_pictures(same) == [[], []]


def test_a_drawing_repeats_only_as_the_same_strokes():
    """Strokes: the same drawing at the same place on two pages is furniture (a drawn emblem); two
    different drawings in one place of a template (a map series) are two pictures."""

    def drawing(dx):
        return [
            (100.0, 100.0, 300.0, 250.0, G.KIND_CURVE),
            (120.0 + dx, 110.0, 280.0, 240.0, G.KIND_CURVE),
            (100.0, 120.0, 290.0, 230.0, G.KIND_LINE),
        ]

    same = [(*PAGE, G.page_candidates(*PAGE, [], drawing(0))) for _ in range(2)]
    assert G.keep_pictures(same) == [[], []]
    series = [(*PAGE, G.page_candidates(*PAGE, [], drawing(dx))) for dx in (0, 15)]
    assert [len(p) for p in G.keep_pictures(series)] == [1, 1]


def test_a_cut_stroke_keeps_where_it_is_drawn():
    """A stroke its clip cuts is the part shown, and carries where it is drawn (`G.placed`)."""
    stats = Counter()
    clips = [([0.0, 0.0, 300.0, 100.0], [0.0, 0.0, 100.0, 100.0])]
    curve = (10.0, 10.0, 200.0, 50.0, G.KIND_CURVE)
    (cut,) = digital_pdf._clip_strokes([curve], clips, stats)
    assert cut[:5] == (10.0, 10.0, 100.0, 50.0, G.KIND_CURVE)
    assert G.placed(cut) == [10.0, 10.0, 200.0, 50.0] and G.placed(curve) == [
        10.0,
        10.0,
        200.0,
        50.0,
    ]
    assert stats["strokes_clipped"] == 1


def test_a_group_under_text_is_its_background():
    """A watermark drawn under a page of text: text covers more than PICTURE_MAX_TEXT_SHARE of it.
    An image is judged alone, before it joins a group (`images_text_background`); strokes as their
    group (`dropped_under_text`)."""
    words = [[100, 100 + 14 * i, 300, 110 + 14 * i] for i in range(10)]
    stats = Counter()
    candidates = G.page_candidates(*PAGE, [[90, 90, 310, 250]], [], words, stats=stats)
    (pictures,) = G.keep_pictures([(*PAGE, candidates)], stats=stats)
    assert pictures == [] and stats["images_text_background"] == 1
    strokes = [(95 + 20 * i, 95, 105 + 20 * i, 245, G.KIND_CURVE) for i in range(11)]
    stats = Counter()
    candidates = G.page_candidates(*PAGE, [], strokes, words, stats=stats)
    (pictures,) = G.keep_pictures([(*PAGE, candidates)], stats=stats)
    assert pictures == [] and stats["dropped_under_text"] == 1


def test_a_pictures_parts_are_its_images_and_drawings_not_its_box():
    """Two photos and a drawing merged into one picture: its parts are each photo's box and the
    drawing's box. A point between them lies in the picture's box and on no part."""
    images = [[100, 100, 200, 180], [160, 200, 300, 280]]
    strokes = [(150 + 3 * i, 185, 160 + 3 * i, 195, G.KIND_CURVE) for i in range(3)]
    (picture,) = G.keep_pictures([(*PAGE, G.page_candidates(*PAGE, images, strokes))])[0]
    assert sorted(kind for kind, _ in picture.areas) == [G.PART_DRAWING, G.PART_IMAGE, G.PART_IMAGE]
    assert G.holder([110, 110, 120, 120], [picture]) == (0, G.PART_IMAGE)
    assert G.holder([152, 186, 158, 194], [picture]) == (0, G.PART_DRAWING)
    corner = [110, 250, 150, 260]  # in the box of the merged picture, on none of its parts
    assert picture.bbox[0] <= 130 <= picture.bbox[2] and picture.bbox[1] <= 255 <= picture.bbox[3]
    assert G.holder(corner, [picture]) is None


def test_a_drawn_frame_counts_for_one_picture_only():
    """A frame drawn around one picture is that picture's part (and widens its box); one that holds
    a second picture, covers more than FIGURE_MAX_PAGE_SHARE or is a quarter text is none."""
    image = [[150, 150, 350, 300]]
    frame = [100, 100, 400, 400]

    def framed(frames, rasters=image, words=()):
        (pictures,) = G.keep_pictures([(*PAGE, G.page_candidates(*PAGE, rasters, [], words))])
        stats = Counter()
        G.frame_pictures(*PAGE, pictures, frames, words, stats=stats)
        return pictures, stats["frames"]

    pictures, frames = framed([frame])
    assert frames == 1 and (G.PART_FRAME, [100.0, 100.0, 400.0, 400.0]) in pictures[0].areas
    assert pictures[0].bbox == [100.0, 100.0, 400.0, 400.0]
    assert G.holder([110, 110, 140, 120], pictures) == (0, G.PART_FRAME)
    assert framed([frame], image + [[160, 320, 390, 395]])[1] == 0, "a frame of two pictures"
    assert framed([[1, 1, 611, 791]])[1] == 0, "a page border"
    lines = [[105, 105 + 12 * i, 395, 115 + 12 * i] for i in range(4)] + [
        [105, 305 + 12 * i, 395, 315 + 12 * i] for i in range(8)
    ]
    assert framed([frame], words=lines)[1] == 0, "a frame a quarter covered by text"


def test_lines_drawn_as_thin_rectangles_are_rules(fixtures):
    """grid_table.pdf (CTX201400303 p. 177): a table drawn with 0.5 pt grey rectangles is no picture;
    every cell is the page's text."""
    document, docproc = _docproc(fixtures / "grid_table.pdf")
    assert docproc_writer.figure_pages(docproc) == []
    assert "figure_text_lines" not in _paradata(fixtures / "grid_table.pdf", document, docproc)
    assert {"338", "(S", "profil)", "SV", "126"} <= set(_all_words(docproc))


def test_a_chart_in_its_frame_has_all_its_text(fixtures):
    """chart_frame.pdf (CTX200802472 pp. 242-243): the values on the chart's image and its title, tick
    and axis label between the image and its frame are the chart's text; the caption and the
    paragraph outside the frame are the page's."""
    document, docproc = _docproc(fixtures / "chart_frame.pdf")
    (figure,) = _figures(docproc)
    assert _picture_text(docproc, figure) == [
        "Zastoupeni obilnin",
        "60",
        "55",
        "47",
        "jecmen obecny",
    ]
    assert _page_text(docproc) == ["Vysledky analyzy obilek.", "Graf 3"]
    params = _paradata(fixtures / "chart_frame.pdf", document, docproc)
    assert params["figure_text_lines"] == {"image": 2, "frame": 3}
    assert params["figure_frames"] == 1


def test_a_frame_around_several_pictures_is_none_of_theirs(fixtures):
    """plate_frame.pdf (CTX201600915 p. 90): the labels inside a frame that holds two pictures are the
    page's text."""
    document, docproc = _docproc(fixtures / "plate_frame.pdf")
    assert len(_figures(docproc)) == 2
    assert all("children" not in f for f in _figures(docproc))
    assert _page_text(docproc) == ["negativ 28", "depozit 139", "1", "2"]


def test_a_plan_sheet_keeps_its_labels_and_title_block_as_its_text(fixtures):
    """plan_sheet.pdf (CTX200802472 p. 282): every label and the title block inside the frame are the
    plan's text; the figure number above the frame is the page's."""
    document, docproc = _docproc(fixtures / "plan_sheet.pdf")
    (figure,) = _figures(docproc)
    text = _picture_text(docproc, figure)
    assert "Hostivice - Sadova 2004" in text and "celkovy plan - nahled 1:500" in text
    assert sum(1 for t in text if t.startswith("K")) == 9
    assert _page_text(docproc) == ["Obr. A1"]
    assert _paradata(fixtures / "plan_sheet.pdf", document, docproc)["figure_text_lines"] == {
        "sheet": 11
    }


def test_captions_between_merged_photos_are_the_page_text(fixtures):
    """photo_pair.pdf (CTX201303221 p. 189): two touching photos are one picture whose box covers
    their captions; the captions lie on neither photo and are the page's, the label on a photo is
    the picture's. Their borders, drawn as 0.5 pt rectangles, are no drawing."""
    document, docproc = _docproc(fixtures / "photo_pair.pdf")
    (figure,) = _figures(docproc)
    assert figure["flags"] == ["source:raster", "images:2"]
    assert _picture_text(docproc, figure) == ["36"]
    assert sorted(_page_text(docproc)) == sorted(
        [
            "1: Praha 5 - Lipence 2009-2010.",
            "Objekt 35. Celkovy pohled.",
            "2: Praha 5 - Lipence 2009-2010.",
            "Objekt 36. Celkovy pohled.",
        ]
    )


def test_text_rows_over_image_strips_are_the_page_text(fixtures):
    """title_strips.pdf (CTX201400303's title pages): each metadata row is drawn over an image strip its
    text covers a quarter of: the strips are the rows' background, the map alone the picture."""
    document, docproc = _docproc(fixtures / "title_strips.pdf")
    (figure,) = _figures(docproc)
    assert figure["bbox"] == [80.0, 72.0, 530.0, 372.0]
    assert _picture_text(docproc, figure) == ["JICIN"]
    assert "Autor vyzkumu: Mgr. Radek Novak" in _page_text(docproc)
    assert (
        _paradata(fixtures / "title_strips.pdf", document, docproc)["images_text_background"] == 4
    )


def test_an_image_is_where_its_clip_shows_it(fixtures):
    """clipped_map.pdf (CTX201800066 pp. 13, 15): a map placed over 400 x 300 pt and shown over 300 x
    200 pt is a figure of what is shown; the caption on the cut-off part is the page's."""
    document, docproc = _docproc(fixtures / "clipped_map.pdf")
    (figure,) = _figures(docproc)
    assert figure["bbox"] == [72.0, 192.0, 372.0, 392.0]
    assert _picture_text(docproc, figure) == ["Sonda 1"]
    assert _page_text(docproc) == ["Mapa 3: Vyrez mapy ZM10 s vyznacenim lokality."]
    assert _paradata(fixtures / "clipped_map.pdf", document, docproc)["images_clipped"] == 1


def test_a_photo_plate_is_its_photos_and_a_banner_is_none(fixtures):
    """photo_plates.pdf (CTX201703695, CTX201303221, CTX202200566: photo plates): three pages with a
    different photo at each of the template's two places, and one banner (the same image) at one
    place on every page. Six pictures, the captions the pages'; the banner is furniture."""
    document, docproc = _docproc(fixtures / "photo_plates.pdf")
    for page in (1, 2, 3):
        boxes = [[round(v) for v in f["bbox"]] for f in _figures(docproc, page)]
        assert boxes == [[72, 182, 302, 342], [322, 182, 552, 342]], page
        assert _page_text(docproc, page) == [
            f"Obr. {2 * page - 1}: Sonda {page}",
            f"Obr. {2 * page}: Sonda {page}",
        ]
    stats = _paradata(fixtures / "photo_plates.pdf", document, docproc)
    assert stats["spatial_images_num"] == 6 and stats["figures_dropped_repeated"] == 3


def test_photos_shown_through_one_frame_are_two_pictures(fixtures):
    """framed_photos.pdf (CTX202200566 pp. 42-56): two photos placed at different sizes and shown
    through one frame, at the same place on two pages, are two pictures, not a logo repeated at one
    place. Each caption lies on the cut-off part: the page's."""
    document, docproc = _docproc(fixtures / "framed_photos.pdf")
    for page in (1, 2):
        (figure,) = _figures(docproc, page)
        assert figure["bbox"] == [100.0, 192.0, 400.0, 392.0]
        assert _picture_text(docproc, figure, page) == []
        assert _page_text(docproc, page)[0].startswith(f"Obr. {page}:")
    stats = _paradata(fixtures / "framed_photos.pdf", document, docproc)
    assert stats["images_clipped"] == 2 and "figures_dropped_repeated" not in stats


def test_an_image_of_one_colour_is_the_fill_it_draws(fixtures):
    """one_colour.pdf (CTX201006925's section layers, CTX200914045's coloured bars; #5 12-10): an
    image whose pixels are all one colour, or a stencil mask, draws a filled rectangle and is one.
    In a drawing it is one of its fills (the picture is vector); alone it is no picture, as a
    vector fill alone is none; a white one is nothing. A two-tone image stays a picture."""
    document, docproc = _docproc(fixtures / "one_colour.pdf")
    # No page draws text, so each goes to the ATR (docproc 1.1: in the routing only), and the
    # pictures are read from the converter's pages.
    assert docproc["pages"] == []
    pictures = digital_ir.page_pictures(document)
    (drawing,) = pictures[0]
    assert drawing.source == "vector"
    assert drawing.bbox[2] >= 345, "the grey square beside the curves is one of its fills"
    assert pictures[1] == []
    (picture,) = pictures[2]
    assert picture.source == "raster"
    assert _paradata(fixtures / "one_colour.pdf", document, docproc)["images_one_colour"] == 4


def test_a_masked_image_of_one_colour_stays_an_image():
    """A soft or explicit mask shapes an image: one colour under it draws a shape, not a rectangle
    (`digital_pdf._masked`). A stencil mask is painted where its bits say: a uniform one is a
    rectangle."""

    class _Stream:
        def __init__(self, **attrs):
            self.attrs = attrs

    assert digital_pdf._masked({"stream": _Stream(SMask=object())})
    assert digital_pdf._masked({"stream": _Stream(Mask=[0, 0])})
    assert not digital_pdf._masked({"stream": _Stream(), "imagemask": True})


def test_an_image_whose_data_is_too_large_for_one_colour_is_not_decoded():
    """An image of one colour stores in a few bytes a row (`digital_pdf.ONE_COLOUR_*`): a photo's
    data, here two bits a pixel, is not decoded to look, and a small image is."""

    class _Image:
        raw = object()

        def __init__(self, size, encoded):
            self.size, self.encoded, self.decoded = size, encoded, False

        def get_px_size(self):
            return self.size

        def get_bitmap(self, render=False):
            self.decoded = True
            raise RuntimeError("no bitmap here")

    class _Pdfium:
        @staticmethod
        def FPDFImageObj_GetImageDataRaw(raw, buffer, length):
            return image.encoded

    image = _Image((1000, 800), 200_000)
    assert digital_pdf._one_colour(image, _Pdfium) is None and not image.decoded
    image = _Image((200, 154), 339)
    assert digital_pdf._one_colour(image, _Pdfium) is None and image.decoded


def test_an_embedded_drawing_owns_its_text(fixtures):
    """form_plan.pdf: a plan placed as a Form XObject; its labels are its own text objects, the one on
    no stroke included. The caption under it is the page's."""
    document, docproc = _docproc(fixtures / "form_plan.pdf")
    (figure,) = _figures(docproc)
    assert sorted(_picture_text(docproc, figure)) == ["K12", "Obj. 5", "Sondy 2008"]
    assert _page_text(docproc) == ["Plan sondy je na obrazku.", "Obr. 2 Plan sondy"]
    assert _paradata(fixtures / "form_plan.pdf", document, docproc)["figure_text_lines"] == {
        "form": 3
    }


def test_a_clip_on_a_turned_page_lands_where_the_page_is_read(fixtures):
    """rotated_clip.pdf: /Rotate 90 and a MediaBox from (50, 100). The clip, read before the turn,
    makes a figure of the shown part on the displayed page."""
    document, docproc = _docproc(fixtures / "rotated_clip.pdf")
    (figure,) = _figures(docproc)
    assert figure["bbox"] == [350.0, 100.0, 500.0, 300.0]
    assert _picture_text(docproc, figure) == ["Sonda 7"]
    assert "Mapa 7" in _page_text(docproc)


@pytest.mark.parametrize("rotate", [0, 90, 180, 270])
def test_the_reader_frame_is_pdfplumbers_at_every_turn(tmp_path, rotate):
    """`digital_pdf._reader_frame` carries pypdfium2's boxes (before /Rotate, from the PDF's origin)
    to pdfplumber's: an image's two boxes agree on every turn of a page whose MediaBox is offset."""
    import pdfplumber
    import pypdfium2 as pdfium

    path = tmp_path / f"turn{rotate}.pdf"
    path.write_bytes(
        mf._build_pdf_ex(
            [b"q 200 0 0 120 130 520 cm /Im1 Do Q"], media_box="50 100 662 892", rotate=rotate
        )
    )
    with pdfplumber.open(path) as pdf:
        page = pdf.pages[0]
        (image,) = page.images
        expected = [float(image[k]) for k in ("x0", "top", "x1", "bottom")]
        convert = digital_pdf._reader_frame(page)
    document = pdfium.PdfDocument(str(path))
    (obj,) = list(document[0].get_objects())
    assert convert(obj.get_bounds()) == pytest.approx(expected, abs=0.01)


def test_no_line_is_left_out(fixtures):
    """Every word pdfplumber reads on the picture fixtures is in the docproc once: the page's text, a
    figure's text block or a table."""
    import pdfplumber

    for name in ("split_picture.pdf", "vector_plan.pdf", *PICTURE_FIXTURES):
        with pdfplumber.open(fixtures / name) as pdf:
            read = sorted(w["text"] for page in pdf.pages for w in page.extract_words())
        _, docproc = _docproc(fixtures / name)
        assert sorted(_all_words(docproc)) == read, name


def test_a_figures_text_is_its_child_block(fixtures):
    """The text of a picture follows its figure as `<id>.t0`: `parent` and `children` name each
    other, `readingOrder` stays dense, and the next block is numbered as if the child were not
    there (the ATR's numbering)."""
    _, docproc = _docproc(fixtures / "split_picture.pdf")
    blocks = docproc["pages"][0]["blocks"]
    assert [b["id"] for b in blocks] == ["p1-b0", "p1-b1", "p1-b1.t0", "p1-b2"]
    assert [b["readingOrder"] for b in blocks] == [0, 1, 2, 3]
    figure, child = blocks[1], blocks[2]
    assert figure["children"] == ["p1-b1.t0"] and child["parent"] == "p1-b1"
    assert child["type"] == "text" and child["content"] == "\n".join(
        ln["text"] for ln in child["lines"]
    )
    assert "flags" not in child and not any("labels-dropped" in f for f in figure["flags"])


def test_the_markdown_marks_a_pictures_text(fixtures):
    """A picture's text is rendered after the page's body, between FIGURE_TEXT cues."""
    from api_util import json_to_md

    document, record = d2j.prepare(str(fixtures / "split_picture.pdf"))
    markdown = json_to_md.render_record(record, title="split_picture")
    body = markdown.index("Obr. 1 Sonda 3, pohled od severu.")
    start, end = (
        markdown.index("<!-- FIGURE_TEXT_START -->"),
        markdown.index("<!-- FIGURE_TEXT_END -->"),
    )
    assert body < start < markdown.index("A1") < markdown.index("Legenda:") < end


def test_a_labelled_photo_keeps_its_label_and_legend_as_its_text(fixtures):
    """split_picture.pdf: four tiles are one picture (`images:4`), the photo beside it another; the
    corner logo and the icon are none. The label "A1" and the legend lie on the tiles: both are the
    picture's text. The paragraph and the caption are outside, and are the page's."""
    document, docproc = _docproc(fixtures / "split_picture.pdf")
    figures = _figures(docproc)
    assert [f["flags"] for f in figures] == [["source:raster", "images:4"], ["source:raster"]]
    assert _picture_text(docproc, figures[0]) == [
        "A1",
        "Legenda: zlute plochy jsou zahloubene objekty",
    ]
    assert _page_text(docproc) == [
        "Zprava o vyzkumu. Na obrazku jsou sondy a profily.",
        "Obr. 1 Sonda 3, pohled od severu.",
    ]
    params = _paradata(fixtures / "split_picture.pdf", document, docproc)
    assert params["spatial_images_num"] == 2
    assert (params["images_merged"], params["figures_dropped_small"]) == (3, 1)
    assert params["figure_text_lines"] == {"image": 2}
    assert params["pictures"] == G.rule() and params["figure_text"] == G.text_rule()
    assert "figure_text_lines_dropped" not in params and "figure_only_pages" not in params


def test_a_vector_plan_keeps_every_line_as_its_text(fixtures):
    """vector_plan.pdf: a plan drawn as vectors over 59 % of the page, all its text on it. Every line
    is the plan's text, none a heading; the page keeps its text layer."""
    document, docproc = _docproc(fixtures / "vector_plan.pdf")
    (figure,) = _figures(docproc)
    assert figure["flags"] == ["source:vector"]
    assert sorted(_picture_text(docproc, figure)) == sorted(
        [
            "Plan sondy 3, situace vykopu a profily",
            "M 1:50 / JTSK 744 123,45 / 1 045 678,90",
            "Obj. 500 a 501",
            "A1",
            "B2",
            "15,30",
            "+0,000",
            "S-2",
            "R3",
        ]
    )
    assert _page_text(docproc) == []
    assert not any(line.heading_level for line in document.all_lines())
    params = _paradata(fixtures / "vector_plan.pdf", document, docproc)
    assert params["figure_text_lines"] == {"drawing": 9}
    entry = docproc["metadata"]["routing"]["pages"][0]
    assert (entry["route"], entry["text_layer_verdict"], entry["forced"]) == (
        "digital-convert",
        "digital",
        False,
    )
    roles = {b.get("readingOrderRole") for b in docproc["pages"][0]["blocks"] if "parent" in b}
    assert roles == {"figure-text"}, "a figure's labels are kept out of prose (docproc 1.1)"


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
        assert "figure_text_lines" not in _paradata(fixtures / name, document, docproc)


def test_every_docproc_still_validates(fixtures):
    for name in (
        "shadow_heading.pdf",
        "split_picture.pdf",
        "vector_plan.pdf",
        "logo_title.pdf",
        *PICTURE_FIXTURES,
    ):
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
