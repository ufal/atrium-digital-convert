"""tests/test_docproc_writer.py — digital-convert's docproc and the schema it is written against.

Since ARÚP's output contract of 12 November 2026 (atrium-project#84 §1) digital-convert writes
docproc (`atr/docproc-json`), not the record. It writes docproc 1.1, the draft in
ARUP-CAS/aiscr-docs-pipeline#21 (pending #22): `schemas/docproc/1.1/docproc.schema.json` is a verbatim
copy of it at `7ce06fc`, which every docproc validates against: a document without page geometry
declares the absence (`bboxPrecision: absent`) instead of using a profile of its own. These tests pin
the copy and the writer to it. `schemas/docproc/document.actual.schema.json` (the ATR's schema as delivered, #84 comment 1) and
`document.atrium-proposal.schema.json` (asks 3 and 13 applied, `tools/docproc_proposal.py`) stay as the
history of the asks, pinned together as before.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))
sys.path.insert(0, str(REPO_ROOT / "tests" / "fixtures" / "digital"))

import docproc_proposal  # noqa: E402

from api_util import digital_to_json as d2j  # noqa: E402
from api_util import docproc_writer  # noqa: E402

pytest.importorskip("jsonschema")


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


# ── the two schemas ────────────────────────────────────────────────────────────────────────


def test_the_actual_schema_is_the_one_delivered():
    """Kept verbatim: the ATR's `$id`, its required fields and its producer pattern."""
    actual = _load(docproc_writer.ACTUAL_SCHEMA)
    assert actual["$id"] == "https://stellarbase.ai/schemas/docproc/v1/document.actual.schema.json"
    assert actual["required"] == ["version", "pipeline", "processedAt", "pages"]
    assert actual["properties"]["pipeline"]["pattern"] == "^pipeline-e2e(/[a-z0-9-]+)?$"


def test_the_proposal_is_the_actual_schema_with_asks_3_and_13_only():
    """The committed proposal is exactly what `tools/docproc_proposal.py` derives: regenerate it
    with that script after a change to either, never by hand."""
    assert _load(docproc_writer.PROPOSAL_SCHEMA) == docproc_proposal.proposal()


def test_the_proposal_changes_only_what_the_asks_name():
    actual = _load(docproc_writer.ACTUAL_SCHEMA)
    proposal = _load(docproc_writer.PROPOSAL_SCHEMA)
    # ask 3: run data is no longer required
    assert set(actual["required"]) - set(proposal["required"]) == {"processedAt", "pipeline"}
    # ask 13: other producers and formats; the page verdict and block lines; flow documents
    assert set(proposal["properties"]["sourceFormat"]["enum"]) - set(
        actual["properties"]["sourceFormat"]["enum"]
    ) == set(docproc_proposal.FLOW_FORMATS)
    page, block = proposal["$defs"]["Page"], proposal["$defs"]["Block"]
    # asks 10 and 13: the page's verdict, UserUnit and an image's pixel ratio
    assert set(page["properties"]) - set(actual["$defs"]["Page"]["properties"]) == {
        "textLayer",
        "needsAtr",
        "needsAtrReason",
        "userUnit",
        "pixelRatio",
    }
    assert set(block["properties"]) - set(actual["$defs"]["Block"]["properties"]) == {"lines"}
    assert set(proposal["$defs"]) - set(actual["$defs"]) == {"Line"}
    # answer 12 (decision 6): an image-class block no longer requires `imageRef`; no other rule moved
    rules = [r.get("$comment", "") for r in block["allOf"]]
    actual_rules = [r.get("$comment", "") for r in actual["$defs"]["Block"]["allOf"]]
    assert set(actual_rules) - set(rules) == {"Image-class blocks require imageRef."}
    assert set(rules) <= set(actual_rules)

    # ask 5: a routing entry may echo a forced page. Ask 14 (`graphics`, `tables`) is withdrawn
    # (atrium-project#84 decision 6): what a page shows is its blocks.
    def route(schema):
        return schema["properties"]["metadata"]["properties"]["routing"]["properties"]["pages"][
            "items"
        ]

    assert set(route(proposal)["properties"]) - set(route(actual)["properties"]) == {
        "forced",
        "forced_reason",
    }
    # nothing else moved: every other definition is the ATR's own
    for name in set(actual["$defs"]) - {"Page", "Block"}:
        assert proposal["$defs"][name] == actual["$defs"][name], name
    for key in ("forced", "forced_reason"):
        del route(proposal)["properties"][key]
    assert {
        k: v for k, v in proposal["properties"].items() if k not in ("pipeline", "sourceFormat")
    } == {k: v for k, v in actual["properties"].items() if k not in ("pipeline", "sourceFormat")}


def test_the_vendored_draft_is_the_one_of_7ce06fc():
    """A verbatim copy of ARUP-CAS/aiscr-docs-pipeline@7ce06fc (PR #21): never edited here; a new
    revision is copied, and this digest moves with it."""
    import hashlib

    data = docproc_writer.SCHEMA.read_bytes()
    assert (
        hashlib.sha256(data).hexdigest()
        == "70398f2727139b82c074116e753103c138ce511c9fc025db907110da73f49e47"
    )
    assert json.loads(data)["properties"]["version"] == {"const": "1.1"}


def test_the_draft_makes_missing_geometry_explicit():
    """ARUP-CAS/aiscr-docs-pipeline#21 (7ce06fc, 17 December): page size all or none; a block without a
    box declares `bboxPrecision: absent`, and on a page without size nothing has a box."""
    draft = _load(docproc_writer.SCHEMA)
    page, block = draft["$defs"]["Page"], draft["$defs"]["Block"]
    assert page["required"] == ["pageNumber", "blocks"]
    assert set(page["dependentRequired"]) == {"width", "height", "coordinateUnit"}
    assert "bbox" not in block["required"] and "bboxPrecision" in block["properties"]
    assert not (docproc_writer.SCHEMA.parent / "docproc.flow.schema.json").exists()


def _page_without_size(block_extra=None, line_extra=None):
    line = {"text": "řádek", "bboxPrecision": "absent", **(line_extra or {})}
    block = {
        "id": "p1-b0",
        "type": "paragraph",
        "readingOrder": 0,
        "content": "řádek",
        "lines": [line],
    }
    block.update(block_extra if block_extra is not None else {"bboxPrecision": "absent"})
    return {
        "version": "1.1",
        "pageCount": 1,
        "metadata": {
            "routing": {
                "pages": [
                    {
                        "page": 1,
                        "route": "digital-convert",
                        "text_layer_verdict": "digital",
                        "forced": False,
                    }
                ]
            }
        },
        "pages": [{"pageNumber": 1, "blocks": [block]}],
    }


def test_a_page_without_size_validates_only_when_its_absence_is_declared():
    assert docproc_writer.problems(_page_without_size()) == []
    assert docproc_writer.problems(_page_without_size(block_extra={})) != [], (
        "a block without a box must say so"
    )
    assert docproc_writer.problems(_page_without_size(block_extra={"bbox": [0, 0, 1, 1]})) != [], (
        "no box on a page without size"
    )
    doc = _page_without_size()
    doc["pages"][0]["width"] = 595.0
    assert docproc_writer.problems(doc) != [], "a size is all of width, height and coordinateUnit"


def test_the_drafts_example_validates_against_the_copy():
    example = _load(docproc_writer.SCHEMA.parent / "examples" / "mixed-six-pages.json")
    assert docproc_writer.problems(example) == []


def test_the_atrs_own_output_shape_still_validates_against_the_proposal():
    """The proposal only widens: a document the ATR emits today stays valid."""
    atr = {
        "version": "1.0",
        "pipeline": "pipeline-e2e",
        "processedAt": "2026-11-10T12:00:00+00:00",
        "sourceFormat": "pdf-scanned",
        "pages": [
            {
                "pageNumber": 1,
                "width": 595.0,
                "height": 842.0,
                "renderDpi": 200,
                "blocks": [
                    {
                        "id": "p1-b0",
                        "type": "text",
                        "bbox": [10, 10, 100, 20],
                        "readingOrder": 0,
                        "content": "Zpráva",
                    }
                ],
            }
        ],
        "metadata": {"routing": {"pages": [{"page": 1, "route": "ocr", "text_layer": False}]}},
    }
    assert docproc_writer.problems(atr, docproc_writer.ACTUAL_SCHEMA) == []
    assert docproc_writer.problems(atr, docproc_writer.PROPOSAL_SCHEMA) == []
    # docproc 1.1 has no run data, no `sourceFormat` and the routes `digital-convert`, `atr`, `empty`
    assert docproc_writer.problems(atr, docproc_writer.SCHEMA) != []


# ── the writer ─────────────────────────────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def fixtures(tmp_path_factory):
    pytest.importorskip("pdfplumber")
    import make_fixtures

    out = tmp_path_factory.mktemp("digital")
    for name, data in make_fixtures.build_all().items():
        (out / name).write_bytes(data)
    return out


def _docproc(path: Path) -> dict:
    document, _ = d2j.prepare(str(path))
    return docproc_writer.build_docproc(document)


def test_blocks_are_numbered_from_zero_in_reading_order(fixtures):
    for page in _docproc(fixtures / "two_column.pdf")["pages"]:
        orders = [b["readingOrder"] for b in page["blocks"]]
        assert orders == list(range(len(orders)))
        assert [b["id"] for b in page["blocks"]] == [
            f"p{page['pageNumber']}-b{n}" for n in range(len(orders))
        ]


def test_a_block_is_its_lines_and_its_box_their_union(fixtures):
    for page in _docproc(fixtures / "two_column.pdf")["pages"]:
        for block in page["blocks"]:
            lines = block["lines"]
            assert block["content"] == "\n".join(line["text"] for line in lines)
            assert block["bbox"][0] == min(line["bbox"][0] for line in lines)
            assert block["bbox"][3] == max(line["bbox"][3] for line in lines)


def test_every_page_is_routed_once_and_only_its_own_pages_are_listed(fixtures):
    """H15, docproc 1.1: every page 1..`pageCount` is routed once; `pages[]` holds the pages
    digital-convert reads, not the empty one, nor an `atr` page on which it found nothing."""
    docproc = _docproc(fixtures / "image_only.pdf")
    routing = docproc["metadata"]["routing"]["pages"]
    assert docproc["pageCount"] == 3 and [r["page"] for r in routing] == [1, 2, 3]
    listed = {p["pageNumber"] for p in docproc["pages"]}
    assert listed == {r["page"] for r in routing if r["route"] == "digital-convert"}
    assert routing[0] == {
        "page": 1,
        "route": "digital-convert",
        "text_layer_verdict": "digital",
        "forced": False,
    }
    assert (routing[1]["route"], routing[1]["text_layer_verdict"]) == ("atr", "none")
    assert routing[1]["reason"].startswith("no_text_layer: ")
    assert routing[2] == {
        "page": 3,
        "route": "empty",
        "text_layer_verdict": "blank",
        "forced": False,
    }


def test_routing_says_nothing_but_the_route(fixtures):
    """atrium-project#84 decision 6, docproc 1.1: a routing entry carries `page`, `route`,
    `text_layer_verdict` and `forced: false`, and on an `atr` page its `reason`; what a page shows
    besides its text is its blocks (`figure`, `table`). digital-convert forces nothing."""
    for name in ("image_only.pdf", "scan_page.pdf", "minimal.pdf", "sample.csv"):
        for entry in _docproc(fixtures / name)["metadata"]["routing"]["pages"]:
            expected = {"page", "route", "text_layer_verdict", "forced"} | (
                {"reason"} if entry["route"] == "atr" else set()
            )
            assert set(entry) == expected and entry["forced"] is False, (name, entry)


def test_each_picture_is_a_figure_block_without_an_image(fixtures):
    """Decision 6: each picture a page shows is a `figure` block with its `bbox`, no `lines`, no
    `content` and no `imageRef` (answer 12), after the page's text blocks; with the forced pages,
    the pages holding one are page-classification's (decision 4). A page of text holds none.
    stamped_scan.pdf's third page has an image over half the page: a picture, `source:raster` (#5)."""
    docproc = _docproc(fixtures / "stamped_scan.pdf")
    assert docproc_writer.figure_pages(docproc) == [3]
    page = next(p for p in docproc["pages"] if p["pageNumber"] == 3)
    figures = [b for b in page["blocks"] if b["type"] == "figure"]
    assert len(figures) == 1 and page["blocks"][-1] is figures[0]
    assert set(figures[0]) == {"id", "type", "bbox", "readingOrder", "confidence", "flags"}
    assert figures[0]["flags"] == ["source:raster"]
    assert [b["readingOrder"] for b in page["blocks"]] == list(range(len(page["blocks"])))
    assert docproc_writer.figure_pages(_docproc(fixtures / "minimal.pdf")) == []
    assert docproc_writer.figures_without_box(docproc) == 0


def test_a_full_page_image_is_no_figure_but_its_page_still_goes_to_the_atr(fixtures):
    """#5 (12-08): an image covering more than FIGURE_MAX_PAGE_SHARE of its page is a background or
    a full-page scan, not a picture. The scanned page of image_only.pdf has no `figure` block any
    more, yet it still has no text layer, so it is routed `atr` and forced: page-classification
    still reads it, with the forced pages (decision 4)."""
    docproc = _docproc(fixtures / "image_only.pdf")
    assert docproc_writer.figure_pages(docproc) == []
    assert 2 not in {p["pageNumber"] for p in docproc["pages"]}, "nothing found on it: routing only"
    assert docproc_writer.atr_pages(docproc) == {2: "no_text_layer"}


def test_the_mixed_pdf_sends_only_its_picture_page_to_the_atr(fixtures):
    """scan_page.pdf, the E2E lane's mixed case: the scanned page needs the ATR, the text pages
    keep their text layer. The scan covers its page: no `figure` block (#5), the page is forced."""
    docproc = _docproc(fixtures / "scan_page.pdf")
    routing = docproc["metadata"]["routing"]["pages"]
    assert [r["route"] for r in routing] == ["digital-convert", "atr", "digital-convert"]
    assert docproc_writer.figure_pages(docproc) == []
    assert docproc_writer.problems(docproc, docproc_writer.SCHEMA) == [], "a PDF meets the draft"


@pytest.mark.parametrize(
    "name, size, first_box",
    [
        ("scan_page_rotated.pdf", (792.0, 612.0), [717.516, 72.0, 729.516, 331.476]),
        ("scan_page_cropped.pdf", (540.0, 720.0), [36.0, 26.484, 230.088, 38.484]),
    ],
)
def test_a_rotated_or_cropped_text_page_is_measured_as_displayed(fixtures, name, size, first_box):
    """atrium-project#84, 13 December (answer 3): the open ATR measures the displayed page (CropBox,
    /Rotate, UserUnit), and so does digital-convert (D28). Page 1 of each mixed PDF is its text-layer
    page, turned or cropped; page 2 is the scan the ATR reads. These are the two pages to check once
    the open ATR is connected: ocr-postprocess fails the job (`coordinate_mismatch`) when the two
    producers' sizes differ."""
    docproc = _docproc(fixtures / name)
    routing = docproc["metadata"]["routing"]["pages"]
    assert [r["route"] for r in routing] == ["digital-convert", "atr", "digital-convert"]
    page = next(p for p in docproc["pages"] if p["pageNumber"] == 1)
    assert (page["width"], page["height"]) == size
    assert page["rotation"] == (90 if "rotated" in name else 0)
    assert page["blocks"][0]["bbox"] == first_box


def test_a_textual_input_holds_no_figure(fixtures):
    assert docproc_writer.figure_pages(_docproc(fixtures / "sample.csv")) == []


def test_a_page_for_the_atr_says_why_in_codes_then_words(fixtures):
    """docproc 1.1: the routing `reason` of an `atr` page starts with its stable codes
    (`digital_to_json.REASON_CODES`), which the pipeline passes on as `forced_reason`."""
    for name in ("image_only.pdf", "garbled.pdf", "ocr_layer.pdf", "scan_page.pdf"):
        for entry in _docproc(fixtures / name)["metadata"]["routing"]["pages"]:
            if entry["route"] != "atr":
                assert "reason" not in entry
                continue
            codes, _, words = entry["reason"].partition(": ")
            assert words and set(codes.split(",")) <= set(d2j.REASON_CODES), (name, entry)
            assert entry["text_layer_verdict"] in ("none", "garbled", "ocr", "digital")


def test_no_run_data_is_written(fixtures):
    docproc = _docproc(fixtures / "minimal.pdf")
    assert not {"processedAt", "pipeline", "pipelineVersion", "sourceFile", "sourceHash"} & set(
        docproc
    )


def test_needs_atr_says_whether_this_docproc_is_the_stored_one(fixtures):
    assert docproc_writer.needs_atr(_docproc(fixtures / "minimal.pdf")) is False
    assert docproc_writer.needs_atr(_docproc(fixtures / "image_only.pdf")) is True


# ── D13: a cap that would cut content fails ───────────────────────────────────────────────────


def test_an_ods_over_the_repeat_cap_fails_rather_than_dropping_rows(tmp_path, monkeypatch):
    """atrium-project#84 (D13): until #84 the rows past the cap were dropped with a note."""
    from atrium_limits import ContentLimitError
    from tests.test_digital_formats import _odf

    monkeypatch.setenv("ATRIUM_TEXT_INGEST_ODF_REPEAT_CAP", "2")
    path = _odf(
        tmp_path / "sheet.ods",
        "application/vnd.oasis.opendocument.spreadsheet",
        '<office:spreadsheet><table:table table:name="Nálezy">'
        '<table:table-row table:number-rows-repeated="3">'
        "<table:table-cell><text:p>střep</text:p></table:table-cell></table:table-row>"
        "</table:table></office:spreadsheet>",
    )
    with pytest.raises(ContentLimitError) as caught:
        d2j.extract(str(path))
    assert (caught.value.limit, caught.value.effect) == ("odf_repeat_cap", "trimmed")
    assert d2j.main([str(path), "--out-dir", str(tmp_path / "out")]) == 4
    assert not (tmp_path / "out").exists() or not list((tmp_path / "out").iterdir())
