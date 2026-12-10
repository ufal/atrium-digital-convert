"""
tests/test_json_to_md.py — tests for api_util/json_to_md.py, the AtriumDocument
JSON -> Markdown converter (issue #13, closing the `regenerable.markdown` loop).
"""

import json

import pytest

from api_util import json_to_md
from tests.office_support import needs_libreoffice  # noqa: E402


def _write_record(tmp_path, doc_id="CTX01", **blocks):
    record = {"schema_version": "1.0", "doc_id": doc_id, **blocks}
    path = tmp_path / f"{doc_id}.document.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    return path


def test_convert_renders_page_sectioned_markdown_with_bbox(tmp_path):
    path = _write_record(
        tmp_path,
        pages=[{"page": "1", "canvas": {"width": 612, "height": 792, "unit": "pt"}}],
        lines=[
            {
                "page": "1",
                "line": 1,
                "text": "First line.",
                "bbox": [10, 10, 100, 20],
                "categ": "Text",
            },
            {"page": "1", "line": 2, "text": "Second line.", "categ": "Text"},
        ],
    )
    md = json_to_md.convert(path)
    assert "## Page 1" in md
    assert "DOC_META" in md
    assert "First line." in md
    assert "Second line." in md
    assert "BBOX" in md


def test_convert_drops_a_1x_records_garbage_and_inverted_lines(tmp_path):
    """A 1.x record carried the decode verdicts as `categ`; they are still dropped."""
    path = _write_record(
        tmp_path,
        pages=[{"page": "1"}],
        lines=[
            {"page": "1", "line": 1, "text": "Good line.", "categ": "Text"},
            {"page": "1", "line": 2, "text": "Junk line.", "categ": "Garbage"},
            {"page": "1", "line": 3, "text": "Flipped line.", "categ": "Inverted"},
        ],
    )
    md = json_to_md.convert(path)
    assert "Good line." in md
    assert "Junk line." not in md
    assert "Flipped line." not in md


def test_convert_drops_trash_lines_on_the_ocr_path(tmp_path):
    """V-1 (hub docs/skos_strategy.md §6): alto-postprocess's categories are Clear/Empty/
    Noisy/Non-text/Trash, so a filter of the digital-convert labels alone let every OCR
    `Trash` line through to the model. The filter is the hub's untrustworthy set."""
    from atrium_vocab import LEGACY_DECODE_FLAGS, UNTRUSTWORTHY_LINE_CATEGORIES

    path = _write_record(
        tmp_path,
        pages=[{"page": "1"}],
        lines=[
            {"page": "1", "line": 1, "text": "Clear line.", "categ": "Clear"},
            {"page": "1", "line": 2, "text": "Noisy line.", "categ": "Noisy"},
            {"page": "1", "line": 3, "text": "~~ |||| 3", "categ": "Trash"},
            {"page": "1", "line": 4, "text": "Non-text line.", "categ": "Non-text"},
        ],
    )
    md = json_to_md.convert(path)
    assert "Clear line." in md and "Noisy line." in md and "Non-text line." in md
    assert "~~ |||| 3" not in md
    # the hub's untrustworthy set, and digital-convert's decode verdicts as a 1.x record wrote
    # them (since atrium-project#84 they are line flags: json_to_md.DROP_FLAGS)
    assert json_to_md.DROP_CATEGORIES == frozenset(UNTRUSTWORTHY_LINE_CATEGORIES) | frozenset(
        LEGACY_DECODE_FLAGS
    )


def test_convert_min_quality_drops_low_score_lines(tmp_path):
    path = _write_record(
        tmp_path,
        pages=[{"page": "1"}],
        lines=[
            {"page": "1", "line": 1, "text": "Clear line.", "quality_score": 0.95},
            {"page": "1", "line": 2, "text": "Noisy line.", "quality_score": 0.4},
        ],
    )
    md = json_to_md.convert(path, min_quality=0.8)
    assert "Clear line." in md
    assert "Noisy line." not in md


def test_convert_emits_needs_ocr_and_ocr_cues(tmp_path):
    path = _write_record(
        tmp_path,
        pages=[
            {"page": "1", "needs_ocr": True},
            {"page": "2", "ocr": {"engine": "tesseract", "lang": "ces"}},
        ],
        lines=[
            {"page": "1", "line": 1, "text": "Scanned page text."},
            {"page": "2", "line": 1, "text": "OCR'd page text."},
        ],
    )
    md = json_to_md.convert(path)
    assert "NEEDS_OCR" in md
    assert "OCR: engine=tesseract" in md


def test_convert_falls_back_to_content_text_when_no_lines(tmp_path, capsys):
    path = _write_record(tmp_path, content={"text": "Whole-document fallback text."})
    md = json_to_md.convert(path)
    assert "Whole-document fallback text." in md
    assert "falling back" in capsys.readouterr().err


def test_convert_raises_when_nothing_to_render(tmp_path):
    path = _write_record(tmp_path)
    with pytest.raises(ValueError, match="nothing to render"):
        json_to_md.convert(path)


def test_convert_never_reads_enrichment_block(tmp_path):
    """The self-feeding guard: enrichment is llm-enrich's OWN prior output, and
    must never be read back as source text on a second run."""
    path = _write_record(
        tmp_path,
        lines=[{"page": "1", "line": 1, "text": "Real source text."}],
        enrichment={
            "items": [{"locator": "should never appear", "extracted_keywords_en": ["bogus"]}]
        },
    )
    md = json_to_md.convert(path)
    assert "Real source text." in md
    assert "should never appear" not in md
    assert "bogus" not in md


def test_convert_refuses_an_unknown_detail_profile(tmp_path):
    """Every profile of the schema enum renders (atrium-project#70); anything else is refused,
    never quietly rendered as `full`."""
    path = _write_record(tmp_path, lines=[{"page": "1", "line": 1, "text": "x"}])
    with pytest.raises(ValueError, match="compact"):
        json_to_md.convert(path, detail="compact")
    for detail in ("full", "standard", "minimal"):
        assert "x" in json_to_md.convert(path, detail=detail)


def test_read_document_rows_shape(tmp_path):
    path = _write_record(
        tmp_path,
        pages=[{"page": "1", "canvas": {"width": 100, "height": 200}}],
        lines=[{"page": "1", "line": 1, "text": "hi", "bbox": [1, 2, 3, 4]}],
    )
    rows, pages, fallback = json_to_md.read_document_rows(path)
    assert rows == [{"page_num": 1, "line_num": 1, "text": "hi", "bbox": [1, 2, 3, 4]}]
    assert pages == {1: {"width": 100, "height": 200}}
    assert fallback is None


# ──────────────────────────────────────────────────────────────────────────────
# Issue #18 — the consumer half of the contracts the schema states
#
# Each of these pins a claim that atrium_document.schema.json makes normatively and that
# nothing in the code honoured, so the field was inert (group_id, needs_ocr_reason) or the
# rendered cue was factually wrong (unit, page label).
# ──────────────────────────────────────────────────────────────────────────────


def test_group_id_change_renders_a_paragraph_break(tmp_path):
    """The schema's `lines[].group_id` CONSUMER CONTRACT: "a group boundary renders as a
    paragraph break ... Markdown already encodes paragraphs natively as a blank line".

    `_rows_from_lines` used to build {page_num, line_num, text} (+bbox) and drop everything
    else, so the paragraph fidelity the converter extracts never reached the model — and the
    schema named a function that had no group tracking in it.
    """
    path = _write_record(
        tmp_path,
        lines=[
            {"page": "1", "line": 0, "text": "Predmluva", "group_id": "p1"},
            {"page": "1", "line": 1, "text": "same paragraph", "group_id": "p1"},
            {"page": "1", "line": 2, "text": "new paragraph", "group_id": "p2"},
        ],
    )
    body = json_to_md.convert(path).split("## Page 1", 1)[1]
    assert "Predmluva\nsame paragraph\n\nnew paragraph" in body


def test_absent_group_id_is_byte_identical_to_before(tmp_path):
    """The ALTO path has no group_id anywhere, and its output must not shift by one byte."""
    lines = [
        {"page": "1", "line": 0, "text": "one"},
        {"page": "1", "line": 1, "text": "two"},
        {"page": "2", "line": 0, "text": "three"},
    ]
    md = json_to_md.convert(_write_record(tmp_path, lines=lines))
    assert (
        md == "# CTX01\n\n## Page 1\n\none\ntwo\n<!-- PAGE_BREAK: pg_2 -->\n\n## Page 2\n\nthree\n"
    )


def test_group_boundary_at_a_page_boundary_does_not_double_space(tmp_path):
    """The first text row of a page must never emit a boundary — the `## Page N` header
    already supplies the separation, and `None` is a legitimate group_id."""
    path = _write_record(
        tmp_path,
        lines=[
            {"page": "1", "line": 0, "text": "end of page one", "group_id": "p1"},
            {"page": "2", "line": 0, "text": "start of page two", "group_id": "p2"},
        ],
    )
    assert "\n\n\nstart of page two" not in json_to_md.convert(path)


def test_non_numeric_page_labels_survive(tmp_path):
    """The schema promises `page` is a string "so 'iv' or 'A-1' survive". `int(line["page"])`
    with a bare `continue` deleted those lines instead, then convert() died with
    ValueError("nothing to render") blaming upstream stages for text they had produced."""
    path = _write_record(
        tmp_path,
        pages=[{"page": "iv", "page_index": 1}, {"page": "A-1", "page_index": 2}],
        lines=[
            {"page": "iv", "line": 0, "text": "roman front matter"},
            {"page": "A-1", "line": 0, "text": "appendix"},
        ],
    )
    md = json_to_md.convert(path)
    assert "## Page iv" in md and "## Page A-1" in md
    assert "roman front matter" in md and "appendix" in md
    # page_index, not the label, decides the order.
    assert md.index("roman front matter") < md.index("appendix")


def test_page_index_orders_pages_when_labels_do_not(tmp_path):
    path = _write_record(
        tmp_path,
        pages=[{"page": "ii", "page_index": 2}, {"page": "i", "page_index": 1}],
        lines=[
            {"page": "ii", "line": 0, "text": "second"},
            {"page": "i", "line": 0, "text": "first"},
        ],
    )
    md = json_to_md.convert(path)
    assert md.index("first") < md.index("second")


def test_canvas_unit_is_carried_into_doc_meta(tmp_path):
    """DOC_META hardcoded "px", so every digital-born PDF page (which is in POINTS) told the
    model it was that many pixels — and api_util/pdf_to_md.py emitted "pt" for the same
    document, so the two front-ends disagreed on one cue."""
    path = _write_record(
        tmp_path,
        pages=[{"page": "1", "canvas": {"width": 595, "height": 842, "unit": "pt"}}],
        lines=[{"page": "1", "line": 0, "text": "x"}],
    )
    assert "size=595x842pt" in json_to_md.convert(path)


def test_missing_unit_still_renders_px(tmp_path):
    """Legacy ALTO records carry no unit; the default must not change."""
    path = _write_record(
        tmp_path,
        pages=[{"page": "1", "canvas": {"width": 100, "height": 200}}],
        lines=[{"page": "1", "line": 0, "text": "x"}],
    )
    assert "size=100x200px" in json_to_md.convert(path)


def test_needs_ocr_reason_replaces_the_inverted_default(tmp_path):
    """needs_ocr means OPPOSITE things on the two paths. With no field to carry the
    distinction, every digital-born page rendered "no extractable text layer" — false by
    definition for a document that HAS a text layer that merely decodes to garbage."""
    path = _write_record(
        tmp_path,
        pages=[
            {
                "page": "1",
                "needs_ocr": True,
                "needs_ocr_reason": "text layer decodes to corrupt diacritics (no /ToUnicode)",
            }
        ],
        lines=[{"page": "1", "line": 0, "text": "sondI"}],
    )
    md = json_to_md.convert(path)
    assert "corrupt diacritics" in md
    assert "no extractable text layer" not in md


def test_needs_ocr_without_a_reason_keeps_the_old_default(tmp_path):
    path = _write_record(
        tmp_path,
        pages=[{"page": "1", "needs_ocr": True}],
        lines=[{"page": "1", "line": 0, "text": "x"}],
    )
    assert "no extractable text layer" in json_to_md.convert(path)


def test_page_ordinals_uses_int_labels_unchanged(tmp_path):
    """Case 1 of page_ordinals: an all-numeric document behaves exactly as before, which is
    what keeps every pre-#18 record's output stable."""
    assert json_to_md.page_ordinals([], [{"page": "10"}, {"page": "2"}]) == {"10": 10, "2": 2}


def test_page_ordinals_falls_back_to_document_order(tmp_path):
    """Case 3: non-numeric labels and no page_index — first appearance wins, pages[] first."""
    ordinals = json_to_md.page_ordinals(
        [{"page": "cover"}, {"page": "iv"}], [{"page": "iv"}, {"page": "extra"}]
    )
    assert ordinals == {"cover": 1, "iv": 2, "extra": 3}


# ── Issue #18: the layout-cue box — style, regions and tables reach the Markdown ──
#
# `lines[].style` and `tables[]` were written by digital-convert and read by nothing
# (#10 G3). Each test below is one cue, rendered from a hand-built record, so the
# expected Markdown is reviewable.


def test_heading_levels_render_inside_the_page_sections(tmp_path):
    """Headings sit under `## Page N`: level 1 is `###`, and none can pass for a page
    marker the citation locator reads."""
    path = _write_record(
        tmp_path,
        pages=[{"page": "1"}],
        lines=[
            {
                "page": "1",
                "line": 0,
                "text": "Zpráva",
                "group_id": "p0",
                "style": {"heading_level": 1},
            },
            {
                "page": "1",
                "line": 1,
                "text": "Sonda",
                "group_id": "p1",
                "style": {"heading_level": 2},
            },
            {
                "page": "1",
                "line": 2,
                "text": "Deep",
                "group_id": "p2",
                "style": {"heading_level": 6},
            },
            {"page": "1", "line": 3, "text": "Body.", "group_id": "p3"},
        ],
    )
    md = json_to_md.convert(path)
    assert "\n### Zpráva\n" in md and "\n#### Sonda\n" in md and "\n###### Deep\n" in md
    assert "## Zpráva" not in md.replace("### Zpráva", "")


def test_whole_line_emphasis_renders(tmp_path):
    path = _write_record(
        tmp_path,
        pages=[{"page": "1"}],
        lines=[
            {"page": "1", "line": 0, "text": "Bold", "group_id": "a", "style": {"bold": True}},
            {"page": "1", "line": 1, "text": "Italic", "group_id": "b", "style": {"italic": True}},
            {
                "page": "1",
                "line": 2,
                "text": "Both",
                "group_id": "c",
                "style": {"bold": True, "italic": True},
            },
            {"page": "1", "line": 3, "text": "a * b", "group_id": "d", "style": {"bold": True}},
        ],
    )
    md = json_to_md.convert(path)
    assert "**Bold**" in md and "*Italic*" in md and "***Both***" in md
    assert "a * b" in md and "**a * b**" not in md


def test_regions_render_as_cues_in_page_order(tmp_path):
    """Header first, body, footnotes as `[^n]:`, footer last — whatever the line order."""
    path = _write_record(
        tmp_path,
        pages=[{"page": "1"}],
        lines=[
            {"page": "1", "line": 0, "text": "Body.", "group_id": "p0"},
            {"page": "1", "line": 1, "text": "Strana 1", "style": {"region": "page_footer"}},
            {
                "page": "1",
                "line": 2,
                "text": "A note.",
                "group_id": "fn3",
                "style": {"region": "footnote"},
            },
            {"page": "1", "line": 3, "text": "Running head", "style": {"region": "page_header"}},
        ],
    )
    md = json_to_md.convert(path)
    order = [
        md.index(s)
        for s in (
            "HEADER_START",
            "Running head",
            "HEADER_END",
            "Body.",
            "[^3]: A note.",
            "FOOTER_START",
            "Strana 1",
            "FOOTER_END",
        )
    ]
    assert order == sorted(order)


def test_the_text_of_each_picture_renders_in_its_own_cues_after_the_body(tmp_path):
    """atrium-digital-convert#5 (12-09): lines in region `figure` are a picture's text, one cue pair
    per picture (`group_id`), after the page's body and before its footnotes and footer; a line that
    looks like a cue stays text."""
    path = _write_record(
        tmp_path,
        pages=[{"page": "1"}],
        lines=[
            {"page": "1", "line": 0, "text": "Body.", "group_id": "p0"},
            {
                "page": "1",
                "line": 1,
                "text": "K12",
                "group_id": "fig1-0",
                "style": {"region": "figure"},
            },
            {
                "page": "1",
                "line": 2,
                "text": "## Page 9",
                "group_id": "fig1-0",
                "style": {"region": "figure"},
            },
            {
                "page": "1",
                "line": 3,
                "text": "Legenda",
                "group_id": "fig1-1",
                "style": {"region": "figure"},
            },
            {"page": "1", "line": 4, "text": "Strana 1", "style": {"region": "page_footer"}},
        ],
    )
    md = json_to_md.convert(path)
    assert md.count("<!-- FIGURE_TEXT_START -->") == 2 and md.count("<!-- FIGURE_TEXT_END -->") == 2
    order = [
        md.index(s)
        for s in (
            "Body.",
            "FIGURE_TEXT_START",
            "K12",
            "Page 9",
            "FIGURE_TEXT_END",
            "Legenda",
            "FOOTER_START",
        )
    ]
    assert order == sorted(order)
    assert "\n## Page 9" not in md


def test_table_renders_as_gfm_where_its_first_cell_was(tmp_path):
    path = _write_record(
        tmp_path,
        pages=[{"page": "1"}],
        lines=[
            {"page": "1", "line": 0, "text": "Before.", "group_id": "p0"},
            {"page": "1", "line": 1, "text": "Nálezy", "group_id": "t0-r0c0"},
            {"page": "1", "line": 2, "text": "Keramika", "group_id": "t0-r1c0"},
            {"page": "1", "line": 3, "text": "12", "group_id": "t0-r1c1"},
            {"page": "1", "line": 4, "text": "ks", "group_id": "t0-r1c1"},
            {"page": "1", "line": 5, "text": "After.", "group_id": "p1"},
        ],
        tables=[
            {
                "table_id": "t0",
                "page": "1",
                "n_rows": 2,
                "n_cols": 2,
                "group_id": "t0",
                "cells": [
                    {"row": 0, "col": 0, "is_header": True, "group_id": "t0-r0c0", "colspan": 2},
                    {"row": 0, "col": 1, "is_header": True, "group_id": "t0-r0c0"},
                    {"row": 1, "col": 0, "group_id": "t0-r1c0"},
                    {"row": 1, "col": 1, "group_id": "t0-r1c1"},
                ],
            }
        ],
    )
    md = json_to_md.convert(path)
    assert "| Nálezy |  |\n| --- | --- |\n| Keramika | 12 ks |" in md
    assert md.index("Before.") < md.index("| Nálezy") < md.index("After.")
    assert md.count("Keramika") == 1, "cell text must not also render as loose lines"


def test_table_explicit_cell_lines_win_over_group_id(tmp_path):
    path = _write_record(
        tmp_path,
        pages=[{"page": "1"}],
        lines=[
            {"page": "1", "line": 0, "text": "A", "group_id": "g"},
            {"page": "1", "line": 1, "text": "B", "group_id": "g"},
        ],
        tables=[
            {
                "table_id": "t9",
                "page": "1",
                "n_rows": 1,
                "n_cols": 2,
                "cells": [
                    {"row": 0, "col": 0, "lines": [{"page": "1", "line": 0}]},
                    {"row": 0, "col": 1, "lines": [{"page": "1", "line": 1}]},
                ],
            }
        ],
    )
    assert "| A | B |" in json_to_md.convert(path)


def test_table_that_joins_no_line_leaves_the_lines_alone(tmp_path):
    """The ALTO path writes tables without cell group_ids: nothing to join, nothing moves."""
    lines = [{"page": "1", "line": 1, "text": "Row text."}]
    plain = json_to_md.convert(
        _write_record(tmp_path, doc_id="A", pages=[{"page": "1"}], lines=lines)
    )
    with_table = json_to_md.convert(
        _write_record(
            tmp_path,
            doc_id="A",
            pages=[{"page": "1"}],
            lines=lines,
            tables=[
                {
                    "table_id": "t0",
                    "page": "1",
                    "n_rows": 1,
                    "n_cols": 1,
                    "cells": [{"row": 0, "col": 0}],
                }
            ],
        )
    )
    assert with_table == plain


def test_line_less_needs_ocr_page_still_gets_its_section_and_cue(tmp_path):
    """G1: a scanned page inside a born-digital PDF vanished from the Markdown."""
    path = _write_record(
        tmp_path,
        pages=[
            {"page": "1"},
            {
                "page": "2",
                "needs_ocr": True,
                "needs_ocr_reason": "no extractable text layer: 1 image",
            },
            {"page": "3"},
        ],
        lines=[
            {"page": "1", "line": 0, "text": "Text page."},
            {"page": "3", "line": 0, "text": "After."},
        ],
    )
    md = json_to_md.convert(path)
    assert "## Page 2" in md and "NEEDS_OCR: pg_2 (no extractable text layer: 1 image)" in md
    assert md.index("Text page.") < md.index("## Page 2") < md.index("After.")


def test_all_pages_needing_ocr_render_their_cues_rather_than_raise(tmp_path):
    path = _write_record(
        tmp_path, pages=[{"page": "1", "needs_ocr": True, "needs_ocr_reason": "scan"}], lines=[]
    )
    md = json_to_md.convert(path)
    assert "## Page 1" in md and "NEEDS_OCR: pg_1 (scan)" in md


def test_render_record_matches_convert(tmp_path):
    record = {
        "schema_version": "1.0",
        "doc_id": "CTX01",
        "pages": [{"page": "1"}],
        "lines": [{"page": "1", "line": 0, "text": "Same.", "style": {"heading_level": 1}}],
    }
    path = tmp_path / "CTX01.document.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    assert json_to_md.render_record(record, title="CTX01") == json_to_md.convert(path)


# ──────────────────────────────────────────────────────────────────────────────
# Detail profiles (atrium-project#70 item 1)
# ──────────────────────────────────────────────────────────────────────────────

PROFILE_RECORD = {
    "schema_version": "1.0",
    "doc_id": "CTX01",
    "pages": [
        {
            "page": "1",
            "canvas": {"width": 600, "height": 800, "unit": "pt"},
            "ocr": {"engine": "tesseract", "lang": "ces"},
        },
        {"page": "2", "needs_ocr": True, "needs_ocr_reason": "garbled text layer"},
    ],
    "lines": [
        {
            "page": "1",
            "line": 1,
            "text": "Running head",
            "bbox": [70, 20, 300, 30],
            "style": {"region": "page_header"},
        },
        {
            "page": "1",
            "line": 2,
            "text": "Report",
            "bbox": [72, 80, 200, 100],
            "group_id": "p1",
            "style": {"heading_level": 1},
        },
        {
            "page": "1",
            "line": 3,
            "text": "First line.",
            "bbox": [72, 110, 500, 122],
            "group_id": "p2",
            "style": {"bold": True},
        },
        {
            "page": "1",
            "line": 4,
            "text": "Second line.",
            "bbox": [72, 124, 480, 136],
            "group_id": "p2",
        },
        {
            "page": "1",
            "line": 5,
            "text": "Page 1",
            "bbox": [290, 770, 310, 780],
            "style": {"region": "page_footer"},
        },
    ],
}


def _render(detail):
    return json_to_md.render_record(json.loads(json.dumps(PROFILE_RECORD)), "CTX01", detail=detail)


def _plain(md):
    """Text lines with cues and whole-line emphasis removed: identical in every profile."""
    return [ln.strip("*") for ln in md.splitlines() if ln.strip() and not ln.startswith("<!--")]


def test_detail_profiles_keep_the_text_and_nest_the_cues():
    full, standard, minimal = (_render(d) for d in ("full", "standard", "minimal"))
    assert _plain(full) == _plain(standard) == _plain(minimal)
    assert len(minimal) < len(standard) < len(full)
    for md in (full, standard, minimal):
        # the skeleton and the structure survive every profile
        for cue in (
            "## Page 1",
            "PAGE_BREAK: pg_2",
            "NEEDS_OCR: pg_2",
            "HEADER_START",
            "FOOTER_START",
            "### Report",
        ):
            assert cue in md, (cue, md)


def test_full_boxes_every_line_and_states_the_margin():
    full = _render("full")
    assert full.count("BBOX") == 3  # header and footer are regions, not boxed lines
    assert "**First line.**" in full
    assert "OCR: engine=tesseract, lang=ces" in full
    assert "DOC_META: size=600x800pt" in full
    # body union [72, 80, 500, 136] on a 600x800pt page; the running head and foot excluded
    assert "LAYOUT_MARGIN: top=80pt, bottom=664pt, left=72pt, right=100pt" in full


def test_standard_boxes_each_block_and_drops_the_margin():
    standard = _render("standard")
    assert "LAYOUT_MARGIN" not in standard
    assert standard.count("BBOX") == 2
    assert "<!-- BBOX: [72, 110, 500, 136] -->\n**First line.**\nSecond line." in standard
    assert "DOC_META" in standard and "OCR: engine" in standard


def test_minimal_is_skeleton_and_structure_only():
    minimal = _render("minimal")
    for cue in ("BBOX", "DOC_META", "OCR: engine", "LAYOUT_MARGIN", "**"):
        assert cue not in minimal, cue
    assert "\nFirst line.\n" in minimal


def test_no_margin_without_a_canvas_or_without_boxes():
    record = json.loads(json.dumps(PROFILE_RECORD))
    record["pages"][0].pop("canvas")
    assert "LAYOUT_MARGIN" not in json_to_md.render_record(record, "CTX01")
    record = json.loads(json.dumps(PROFILE_RECORD))
    for line in record["lines"]:
        line.pop("bbox")
    assert "LAYOUT_MARGIN" not in json_to_md.render_record(record, "CTX01")


def test_the_recipe_names_this_converter():
    """The `regenerable.markdown` recipe a consumer stores names this id; the keyword stage
    (atrium-keyword-extract, which took the LLM client from here in #1) carries the same
    literal without importing this module. A change here is deliberate and goes there too."""
    assert json_to_md.CONVERTER_ID == "json_to_md@1.1"


@pytest.mark.parametrize(
    "name",
    [
        "minimal.pdf",
        "table.pdf",
        "two_column.pdf",
        pytest.param("rich.docx", marks=needs_libreoffice),
    ],
)
def test_detail_profiles_on_the_digital_fixtures(name):
    """The committed digital fixtures, through the one route the clients use."""
    pytest.importorskip("pdfplumber")
    pytest.importorskip("docx")
    import importlib.util
    from pathlib import Path

    from api_util import digital_to_json

    maker = Path(__file__).resolve().parent / "fixtures" / "digital" / "make_fixtures.py"
    spec = importlib.util.spec_from_file_location("make_fixtures", maker)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    blob = module.BUILDERS[name]()
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / name
        path.write_bytes(blob)
        record = digital_to_json.build_development(str(path))
    rendered = {
        d: json_to_md.render_record(json.loads(json.dumps(record)), name, detail=d)
        for d in ("full", "standard", "minimal")
    }
    assert _plain(rendered["full"]) == _plain(rendered["standard"]) == _plain(rendered["minimal"])
    assert len(rendered["minimal"]) <= len(rendered["standard"]) <= len(rendered["full"])
    assert "BBOX" not in rendered["minimal"]
    if name.endswith(".pdf"):
        assert "LAYOUT_MARGIN" in rendered["full"]
        assert rendered["standard"].count("BBOX") <= rendered["full"].count("BBOX")
    if name == "minimal.pdf":  # block one has two lines: one box instead of two
        assert rendered["standard"].count("BBOX") == rendered["full"].count("BBOX") - 1


def test_lines_with_a_decode_flag_are_dropped(tmp_path):
    """Since atrium-project#84 digital-convert's decode verdict is a line flag (the development
    dict and docproc lines); such a line never reaches the model, in either spelling."""
    path = _write_record(
        tmp_path,
        pages=[{"page": "1"}],
        lines=[
            {"page": "1", "line": 1, "text": "Clear line."},
            {"page": "1", "line": 2, "text": "sondì høeby", "flags": ["decode:garbled"]},
            {"page": "1", "line": 3, "text": "nalezeny høeby", "flags": ["Garbage"]},
            {"page": "1", "line": 4, "text": "olbirf", "flags": ["decode:inverted"]},
        ],
    )
    md = json_to_md.convert(path)
    assert "Clear line." in md and "sondì" not in md and "høeby" not in md and "olbirf" not in md
