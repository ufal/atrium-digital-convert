"""tests/test_describe_items.py — the `items` layer (api_util/describe_items.py), research branch.

What must hold: every record line and every docproc block lands in exactly one item; an item's type comes from its
head block and its page's category by the scheme's tables; nested blocks, continued tables and captions are joined
or linked; a record that does not belong to the docproc, or a TEITOK file that does not belong to the record, is
refused rather than described in part.
"""

from __future__ import annotations

import json
import subprocess
import sys

import pytest

pytest.importorskip("jsonschema")

from api_util import describe_items as di  # noqa: E402
from api_util import describe_layers as dl  # noqa: E402
from tests.describe_support import DOCS, FIX, REPO_ROOT, load, mini_doc  # noqa: E402


@pytest.mark.parametrize("doc_id", DOCS)
def test_every_line_and_block_is_in_exactly_one_item(doc_id):
    record, docproc, _ = load(doc_id)
    layer = di.build_items(record, docproc)
    dl.validate("items", layer)
    keys = [k for u in layer["items"] + layer["pages"] for k in di.run_keys(u.get("lines") or [])]
    assert sorted(keys) == sorted((x["page"], x["line"]) for x in record["lines"])
    blocks = [b for item in layer["items"] for b in item["blocks"]]
    assert sorted(blocks) == sorted(b["id"] for p in docproc["pages"] for b in p["blocks"])
    assert [p["page_index"] for p in layer["pages"]] == [p["page_index"] for p in record["pages"]]


def test_the_mixed_report_reads_as_its_route_built_it():
    record, docproc, _ = load("CTX000000004")
    layer = di.build_items(record, docproc)
    assert layer["summary"] == {
        "pages": 9,
        "items": 28,
        "by_type": {"drawing": 1, "photo": 2, "running_text": 24, "table": 1},
    }
    items = {i["id"]: i for i in layer["items"]}
    plan = items["CTX000000004:p7-b0"]
    # The ATR's figure on the forced page, with its OCR child: the plan's labels are the drawing's lines.
    assert plan["type"] == "drawing" and plan["blocks"] == ["p7-b0", "p7-b0.t0"]
    assert plan["lines"] == [{"page": "7", "from": 1, "to": 6}]
    assert (
        items["CTX000000004:p6-b2"]["type"] == "photo"
        and items["CTX000000004:p6-b2"]["lines"] == []
    )
    assert items["CTX000000004:p5-b2"]["type"] == "table"
    assert items["CTX000000004:p8-b1"]["concepts"] == ["https://api.aiscr.cz/id/HES-000979"]
    assert items["CTX000000004:p1-b1"]["entities"] == 2
    page7 = next(p for p in layer["pages"] if p["page_index"] == 7)
    assert page7["category"] == "DRAW" and page7["facets"] == ["graphical"]


def test_types_follow_the_scheme_tables():
    record, docproc = mini_doc(
        [
            {"id": "p1-b0", "type": "header", "page": 1, "lines": ["Zpráva 2024"]},
            {"id": "p1-b1", "type": "heading", "page": 1, "lines": ["1. Úvod"], "level": 1},
            {"id": "p1-b2", "type": "list_item", "page": 1, "lines": ["- jáma"]},
            {
                "id": "p1-b3",
                "type": "figure",
                "page": 1,
                "imageRef": "x",
                "captionBlockId": "p1-b4",
            },
            {
                "id": "p1-b4",
                "type": "caption",
                "page": 1,
                "lines": ["Obr. 1. Plán."],
                "parentBlockId": "p1-b3",
            },
            {"id": "p1-b5", "type": "footnote", "page": 1, "lines": ["1 Viz výše."]},
            {"id": "p1-b6", "type": "form_field", "page": 1, "lines": ["Okres: Pardubice"]},
            {"id": "p2-b0", "type": "toc", "page": 2, "lines": ["Obsah ... 1"]},
            {"id": "p2-b1", "type": "reference", "page": 2, "lines": ["Novák 2020."]},
            {"id": "p2-b2", "type": "chart", "page": 2, "imageRef": "y"},
            {"id": "p2-b3", "type": "footer", "page": 2, "lines": ["2"]},
            {"id": "p2-b4", "type": "formula", "page": 2, "lines": ["a+b"], "format": "latex"},
        ],
        categories={1: "DRAW_L", 2: "TEXT_P"},
    )
    layer = di.build_items(record, docproc)
    dl.validate("items", layer)
    types = {i["id"].split(":")[1]: i["type"] for i in layer["items"]}
    assert types == {
        "p1-b0": "furniture",
        "p1-b1": "heading",
        "p1-b2": "running_text",
        "p1-b3": "drawing",
        "p1-b4": "caption",
        "p1-b5": "footnote",
        "p1-b6": "other",
        "p2-b0": "toc",
        "p2-b1": "reference",
        "p2-b2": "figure",
        "p2-b3": "furniture",
        "p2-b4": "other",
    }
    items = {i["id"]: i for i in layer["items"]}
    assert items["MINI:p1-b3"]["caption"] == "MINI:p1-b4"
    assert items["MINI:p1-b4"]["caption_of"] == "MINI:p1-b3"


def test_nested_blocks_and_continued_tables_are_one_item():
    record, docproc = mini_doc(
        [
            {"id": "p1-b0", "type": "figure", "page": 1, "imageRef": "x"},
            {"id": "p1-b0.t0", "type": "text", "page": 1, "lines": ["S1", "S2"], "parent": "p1-b0"},
            {
                "id": "p1-b1",
                "type": "table",
                "page": 1,
                "lines": ["a\tb", "1\t2"],
                "continuedTo": "p2-b0",
            },
            {
                "id": "p2-b0",
                "type": "table",
                "page": 2,
                "lines": ["3\t4"],
                "continuedFrom": "p1-b1",
            },
        ],
        categories={1: "PHOTO"},
    )
    layer = di.build_items(record, docproc)
    items = {i["id"]: i for i in layer["items"]}
    assert set(items) == {"MINI:p1-b0", "MINI:p1-b1"}
    assert items["MINI:p1-b0"]["type"] == "photo" and items["MINI:p1-b0"]["blocks"] == [
        "p1-b0",
        "p1-b0.t0",
    ]
    table = items["MINI:p1-b1"]
    assert table["pages"] == [1, 2] and table["blocks"] == ["p1-b1", "p2-b0"]
    assert table["lines"] == [{"page": "1", "from": 3, "to": 4}, {"page": "2", "from": 1, "to": 1}]
    assert [p["items"] for p in layer["pages"]] == [["MINI:p1-b0", "MINI:p1-b1"], ["MINI:p1-b1"]]


def test_a_record_of_another_docproc_is_refused():
    record, docproc, _ = load("CTX000000004")
    record["lines"][0]["block"] = "p1-b99"
    with pytest.raises(di.LayerInputError) as info:
        di.build_items(record, docproc)
    assert info.value.cause == di.MISMATCH and "p1-b99" in info.value.detail


def test_a_docproc_page_the_record_lacks_is_refused():
    record, docproc, _ = load("CTX000000031")
    record["pages"] = record["pages"][:2]
    record["lines"] = [x for x in record["lines"] if x["page"] != "3"]
    with pytest.raises(di.LayerInputError) as info:
        di.build_items(record, docproc)
    assert info.value.cause == di.MISMATCH


def test_a_record_without_blocks_keeps_its_lines_on_its_pages():
    record, _, _ = load("CTX000000031")
    for line in record["lines"]:
        del line["block"]
    layer = di.build_items(record, None)
    assert layer["items"] == []
    assert [p["lines"] for p in layer["pages"]][0][0] == {"page": "1", "from": 1, "to": 9}


def test_a_seed_is_not_enough():
    seed = json.loads(
        (
            REPO_ROOT / "tests" / "fixtures" / "describe" / "base" / "CTX000000004.document.json"
        ).read_text()
    )
    seed = {"doc_id": seed["doc_id"], "source": {"sha512": "0" * 128}}
    with pytest.raises(di.LayerInputError) as info:
        dl.build_layers(["items"], seed, None)
    assert info.value.cause == di.MISSING


def test_sentences_go_with_the_lines_that_name_them():
    record, docproc, teitok = load("CTX000000004")
    layer = di.build_items(record, docproc)
    title, sentences = di.read_teitok_sentences(teitok)
    owner = di.place_sentences(layer, record, title, sentences)
    assert set(owner) == {s.sid for s in sentences}
    unit_of = {
        k: u["id"]
        for u in layer["items"] + layer["pages"]
        for k in di.run_keys(u.get("lines") or [])
    }
    first = {}
    for line in record["lines"]:
        if line.get("teitok_ref"):
            first.setdefault(line["teitok_ref"], unit_of[(line["page"], line["line"])])
    assert first and all(owner[sid] == unit for sid, unit in first.items())
    items = {i["id"]: i for i in layer["items"]}
    assert items["CTX000000004:p7-b0"]["sentences"] == [["s-27", "s-27"]]


def test_a_teitok_file_of_another_document_or_line_is_refused():
    record, docproc, teitok = load("CTX000000004")
    layer = di.build_items(record, docproc)
    _, sentences = di.read_teitok_sentences(teitok)
    with pytest.raises(di.LayerInputError) as info:
        di.place_sentences(layer, record, "CTX000000031", sentences)
    assert info.value.cause == di.MISMATCH
    record["lines"][0]["teitok_ref"] = "s-999"
    with pytest.raises(di.LayerInputError):
        di.place_sentences(layer, record, None, sentences)
    with pytest.raises(di.LayerInputError) as info:
        di.read_teitok_sentences(b"<TEI><text><body><s>")
    assert info.value.cause == di.INVALID


def test_the_items_schema_names_the_schemes_types():
    scheme = di.load_scheme()
    schema = json.loads((di.SCHEMA_DIR / "items.schema.json").read_text(encoding="utf-8"))
    assert schema["$defs"]["item"]["properties"]["type"]["enum"] == [
        t for t in scheme["concepts"] if t != "page"
    ]
    assert set(scheme["block_types"].values()) <= set(scheme["concepts"])
    assert set(scheme["picture_by_page_category"].values()) | {scheme["picture_default"]} <= set(
        scheme["concepts"]
    )
    assert all(c["facet"] in scheme["facets"] for c in scheme["concepts"].values())


def test_the_fixtures_are_current():
    """records/ and teitok/ are what make_describe_fixtures.py writes from base/ (its --verify)."""
    script = FIX / "make_describe_fixtures.py"
    result = subprocess.run(
        [sys.executable, str(script), "--verify"], capture_output=True, text=True, cwd=REPO_ROOT
    )
    assert result.returncode == 0, result.stderr
