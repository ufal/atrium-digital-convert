"""Tests for api_util/digital_to_json.py — the `digital-convert` originator (hub issue #18 §1a).

WHAT IS TESTED WITHOUT THE HEAVY STACK, AND WHY THAT IS THE RIGHT SPLIT.
`requirements_digital.txt` (docling, pdfplumber, python-docx) is deliberately outside the
base install, so the fast lane cannot exercise Layer A. That is fine, because Layer A is the
only layer that does not carry contract risk: it reads a file format. Everything the
accretion contract can be violated by lives in B, C and D, and all of it is pure Python:

  * **B** — the decode-sanity gate. This is the whole reason the converter exists (a PDF
    whose text layer extracts successfully and is wrong), and it is testable from strings.
  * **C** — block ownership. Writing a field this program is not granted, or using
    `set_block` on a field-split block, is how a co-contributor's data gets erased.
  * **D** — the output gate. A record that fails the round-trip assertion or schema
    validation must NOT be written; "written then flagged" is a different, worse contract.

Layer A gets its own tests, `importorskip`-ed, so they run wherever the stack is installed
and skip cleanly where it is not — rather than being absent and untested everywhere.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from api_util import digital_to_json as d2j

# ──────────────────────────────────────────────────────────────────────────────
# Layer B — the decode-sanity gate
# ──────────────────────────────────────────────────────────────────────────────


def test_confusion_table_is_derived_not_guessed():
    """The table must contain the CP1250/CP1252 pairs, and NOT the ones that coincide.

    `á` (0xE1) and `é` (0xE9) decode identically under both codecs, so a mis-decoded page
    keeps them — which is exactly why "Zpráva" survives in the observed corruption while
    "sondě" does not. If either appeared here the table would be over-eager and would
    condemn clean Czech text.
    """
    assert d2j.CP1250_MISREADS["ì"] == "ě"
    assert d2j.CP1250_MISREADS["è"] == "č"
    assert d2j.CP1250_MISREADS["ø"] == "ř"
    assert "á" not in d2j.CP1250_MISREADS
    assert "é" not in d2j.CP1250_MISREADS


def test_clean_czech_text_scores_perfect():
    report = d2j.decode_sanity("Zpráva o sondě číslo 3. Nalezeny hřeby.")
    assert report.score == 1.0
    assert report.suspicious == 0
    assert report.recovered is None
    assert not report.is_garbage


def test_mojibake_is_detected_and_recovered():
    """The observed real-world corruption, end to end.

    Recovery is asserted because it is the proof the diagnosis is RIGHT: if the text really
    is CP1250 bytes read as CP1252, re-encoding round-trips to the intended string exactly.
    Anything less would mean the heuristic had merely found suspicious characters.
    """
    garbled = "Zpráva o sondì èíslo 3. Nalezeny høeby, vrstva ornice mìla"
    report = d2j.decode_sanity(garbled)
    assert report.is_garbage
    assert report.suspicious == 4
    assert report.recovered == "Zpráva o sondě číslo 3. Nalezeny hřeby, vrstva ornice měla"


def test_score_is_a_ratio_so_long_and_short_lines_compare():
    """A caption and a page must be scorable on the same axis (`decode_score` is 0–1)."""
    short = d2j.decode_sanity("sondì")
    long = d2j.decode_sanity("sondì " + "cistá " * 40)
    assert short.score < long.score
    assert 0.0 <= short.score <= 1.0 and 0.0 <= long.score <= 1.0


def test_one_foreign_character_does_not_condemn_a_clean_line():
    """The failure mode is systematic; a single legitimate `ì` must stay above the cut."""
    report = d2j.decode_sanity(
        "Vrstva ornice, srov. italsky citta ma pekne pole a ratio " * 2 + "ì"
    )
    assert not report.is_garbage


def test_digits_and_punctuation_only_is_not_garbage():
    """No letters means nothing to judge — must not divide by zero or report a verdict."""
    report = d2j.decode_sanity("123 -- 45.6 (7)")
    assert report.score == 1.0
    assert report.letters == 0


def test_garbled_line_gets_the_exact_flag_json_to_md_filters_on():
    """docproc's flags are an open vocabulary, so a synonym would silently disable DROP_FLAGS. The
    verdict is the shared `decode-verdict` scheme's, its flag `decode:<verdict>`."""
    line = d2j.DigitalLine(page="1", line=0, text="sondì èíslo")
    verdict = d2j.classify_line(line, d2j.decode_sanity(line.text))
    assert verdict == "garbled" and d2j.decode_flag(verdict) == "decode:garbled"

    from api_util.json_to_md import DROP_FLAGS
    from atrium_vocab import DECODE_FLAGS

    assert d2j.decode_flag(verdict) in DROP_FLAGS
    assert d2j.DECODE_FLAGS == DECODE_FLAGS


def test_inverted_wins_over_garbage():
    """Mirrored text's extracted string is not evidence, so a decode verdict on it is noise."""
    line = d2j.DigitalLine(page="1", line=0, text="sondì èíslo", inverted=True)
    assert d2j.classify_line(line, d2j.decode_sanity(line.text)) == "inverted"


def test_paragraph_grouping_from_vertical_gaps():
    """2 pt within a paragraph vs 34 pt between — the measured fixture geometry."""
    lines = [
        d2j.DigitalLine(page="1", line=0, text="one", bbox=[72, 62, 275, 74]),
        d2j.DigitalLine(page="1", line=1, text="two", bbox=[72, 76, 274, 88]),
        d2j.DigitalLine(page="1", line=2, text="far", bbox=[72, 122, 256, 134]),
    ]
    d2j.assign_group_ids(lines)
    assert lines[0].group_id == lines[1].group_id
    assert lines[2].group_id != lines[1].group_id


def test_lines_without_geometry_are_left_ungrouped():
    """DOCX has no coordinates; inventing groups from nothing is worse than absence."""
    lines = [d2j.DigitalLine(page="1", line=i, text=f"p{i}") for i in range(3)]
    d2j.assign_group_ids(lines)
    assert all(line.group_id is None for line in lines)


def test_needs_ocr_is_never_set_without_its_reason():
    """The two mean OPPOSITE things on the two originator paths; the reason disambiguates."""
    page = d2j.DigitalPage(page="1", page_index=1)
    page.lines = [d2j.DigitalLine(page="1", line=0, text="sondì èíslo høeby mìla")]
    d2j.normalize(
        d2j.DigitalDocument(doc_id="D", origin=d2j.ORIGIN_PDF, media_type="", pages=[page])
    )
    assert page.needs_ocr is True
    assert page.needs_ocr_reason
    assert "does not decode" in page.needs_ocr_reason
    # ...and it must not claim the page has no text layer, which is false here by definition.
    assert "no extractable text" not in page.needs_ocr_reason.lower()


def test_clean_page_is_not_routed_to_ocr():
    page = d2j.DigitalPage(page="1", page_index=1)
    page.lines = [d2j.DigitalLine(page="1", line=0, text="Zpráva o sondě číslo 3.")]
    d2j.normalize(
        d2j.DigitalDocument(doc_id="D", origin=d2j.ORIGIN_PDF, media_type="", pages=[page])
    )
    assert page.needs_ocr is False
    assert page.decode_score == 1.0
    assert not hasattr(page, "quality_band"), "the converter has no line-quality band (D18 rule 3)"


# ──────────────────────────────────────────────────────────────────────────────
# Layer C — serialization and block ownership
# ──────────────────────────────────────────────────────────────────────────────


def _document(with_table: bool = False, garbled: bool = False) -> d2j.DigitalDocument:
    text = "sondì èíslo høeby" if garbled else "Zpráva o sondě"
    page = d2j.DigitalPage(page="1", page_index=1, width=595.0, height=842.0, unit="pt")
    page.lines = [
        d2j.DigitalLine(page="1", line=0, text=text, bbox=[72, 62, 275, 74], bold=True),
        d2j.DigitalLine(page="1", line=1, text="Vrstva ornice.", bbox=[72, 76, 274, 88]),
    ]
    if with_table:
        page.lines.append(
            d2j.DigitalLine(
                page="1", line=2, text="Nálezy", bbox=[72, 90, 140, 100], group_id="tbl0-r0c0"
            )
        )
        page.tables = [
            d2j.DigitalTable(
                table_id="t0",
                page="1",
                n_rows=1,
                n_cols=2,
                group_id="tbl0",
                cells=[{"row": 0, "col": 0, "is_header": True, "group_id": "tbl0-r0c0"}],
            )
        ]
    return d2j.normalize(
        d2j.DigitalDocument(
            doc_id="CTX000000001",
            origin=d2j.ORIGIN_PDF,
            media_type="application/pdf",
            pages=[page],
            sha512="a" * 128,
            filename="CTX000000001.pdf",
        )
    )


def test_the_development_dict_is_no_record(tmp_path):
    """atrium-project#84: digital-convert writes docproc, not a record. Its development dict
    (the Markdown and /describe views) is record-shaped but says it is none, carries no run
    data and no licence, and names the original by SHA-512 only."""
    dev = d2j.development_dict(_document())
    assert dev["record_type"] == d2j.DEVELOPMENT_RECORD_TYPE and "schema_version" not in dev
    assert not {"provenance", "assembled", "derived_from", "regenerable"} & set(dev)
    assert dev["source"]["sha512"] == "a" * 128 and "sha256" not in dev["source"]
    assert dev["source"]["origin"] == d2j.ORIGIN_PDF


def _docproc(doc):
    from api_util import docproc_writer

    return docproc_writer.build_docproc(doc)


def test_lines_keep_their_text_and_box_in_both_outputs():
    doc = _document()
    dev = d2j.development_dict(doc)
    docproc_lines = [ln for p in _docproc(doc)["pages"] for b in p["blocks"] for ln in b["lines"]]
    for dev_line, line in zip(dev["lines"], docproc_lines, strict=True):
        assert line["text"] == dev_line["text"]
        assert line["bbox"] == dev_line["bbox"] and line["bboxPrecision"] == "measured"


def test_style_is_semantic_only():
    """bold/italic/heading_level are actionable; typeface and point size are not."""
    style = d2j.development_dict(_document())["lines"][0]["style"]
    assert style == {"bold": True}
    assert "font" not in style and "size" not in style


def test_the_page_size_is_written_whenever_a_box_is():
    doc = _document()
    canvas = d2j.development_dict(doc)["pages"][0]["canvas"]
    assert canvas["unit"] == "pt"
    assert canvas["width"] == 595.0 and canvas["height"] == 842.0
    page = _docproc(doc)["pages"][0]
    assert (page["width"], page["height"], page["coordinateUnit"]) == (595.0, 842.0, "pt")


def test_no_page_size_or_box_without_geometry():
    """A DOCX-shaped document has no coordinates: no canvas, no page size, no block box, not
    faked (the proposal schema allows it for flow documents, ask 13)."""
    page = d2j.DigitalPage(page="1", page_index=1)
    page.lines = [d2j.DigitalLine(page="1", line=0, text="Zpráva")]
    doc = d2j.normalize(
        d2j.DigitalDocument(
            doc_id="D", origin=d2j.ORIGIN_DOCX, media_type="", pages=[page], kind="docx"
        )
    )
    assert "canvas" not in d2j.development_dict(doc)["pages"][0]
    docproc_page = _docproc(doc)["pages"][0]
    assert "width" not in docproc_page and "bbox" not in docproc_page["blocks"][0]
    assert docproc_page["blocks"][0]["lines"][0]["bboxPrecision"] == "absent"


def test_garbage_lines_are_kept_with_their_flag_but_excluded_from_content():
    """The line stays, with its decode verdict as a FLAG (D18 rule 2: never a line category),
    so a reader can see what was rejected and why; the mojibake is not concatenated into
    `content.text` as if it were readable. The page goes to the ATR."""
    doc = _document(garbled=True)
    dev = d2j.development_dict(doc)
    assert dev["lines"][0]["flags"] == ["decode:garbled"] and "categ" not in dev["lines"][0]
    assert "quality_score" not in dev["lines"][0] and 0 <= dev["lines"][0]["decode_score"] < 1
    assert "sondì" not in (dev["content"]["text"] or "")
    assert "Vrstva ornice." in dev["content"]["text"]
    docproc = _docproc(doc)
    assert docproc["pages"] == [], "the page goes to the ATR: only the ATR's page of it is stored"
    entry = docproc["metadata"]["routing"]["pages"][0]
    assert entry["route"] == "atr" and entry["reason"].partition(": ")[2]


def test_a_seed_is_read_never_written(tmp_path, digital_fixtures):
    """The seed names the output (its doc_id) and nothing is written into it (#84)."""
    seed = tmp_path / "seed.document.json"
    seed.write_text(json.dumps({"doc_id": "C-202400123A", "source": {}}), encoding="utf-8")
    before = seed.read_bytes()
    written = d2j.convert(
        str(digital_fixtures / "minimal.pdf"), baseline=str(seed), out_dir=str(tmp_path)
    )
    assert Path(written).name == "C-202400123A.docproc.json"
    assert seed.read_bytes() == before


def test_a_table_is_one_block_with_its_cell_grid():
    doc = _document(with_table=True)
    tables = d2j.development_dict(doc)["tables"]
    assert tables[0]["table_id"] == "t0"
    assert tables[0]["cells"][0]["group_id"] == "tbl0-r0c0"
    (table,) = [b for p in _docproc(doc)["pages"] for b in p["blocks"] if b["type"] == "table"]
    assert table["cellGrid"]["rows"][0]["cells"][0]["isHeader"] is True


# ──────────────────────────────────────────────────────────────────────────────
# Layer D — the output gate
# ──────────────────────────────────────────────────────────────────────────────


def test_a_valid_docproc_is_written_and_validates(tmp_path, digital_fixtures):
    from api_util import docproc_writer

    written = d2j.convert(str(digital_fixtures / "minimal.pdf"), out_dir=str(tmp_path))
    data = json.loads(Path(written).read_text(encoding="utf-8"))
    assert docproc_writer.problems(data) == []
    assert data["version"] == docproc_writer.DOCPROC_VERSION
    # no run data (ask 3): the run, the original and its digest are the paradata's
    assert not {"processedAt", "pipeline", "sourceFile", "sourceHash"} & set(data)


def test_an_invalid_docproc_is_not_written_at_all(tmp_path, digital_fixtures, monkeypatch):
    """ "No output is emitted if validation fails" — not written-then-flagged."""
    from api_util import docproc_writer

    original = docproc_writer._page

    def broken(page, *args):
        out = original(page, *args)
        out["pageNumber"] = 0  # the schema says >= 1
        return out

    monkeypatch.setattr(docproc_writer, "_page", broken)
    with pytest.raises(docproc_writer.DocprocError, match="pageNumber"):
        d2j.convert(str(digital_fixtures / "minimal.pdf"), out_dir=str(tmp_path))
    assert list(tmp_path.glob("*.docproc.json")) == []
    assert list(tmp_path.glob("*.tmp")) == []


# ──────────────────────────────────────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────────────────────────────────────


def test_cli_exposes_the_docproc_flags():
    help_text = d2j.build_parser().format_help()
    for flag in ("--docproc-out", "--document-json", "--out", "--doc-id", "--paradata-dir"):
        assert flag in help_text
    # no run data is passed in any more (atrium-project#84)
    assert "--run-id" not in help_text and "--paradata-ref" not in help_text


def test_unsupported_format_fails_loudly(tmp_path):
    """A text format outside the textual workflow (Markdown here) and an image are refused;
    a plain-text file is read since atrium-digital-convert#9."""
    stray = tmp_path / "notes.md"
    stray.write_text("# hello", encoding="utf-8")
    with pytest.raises(ValueError, match="unsupported input"):
        d2j.extract(str(stray))
    image = tmp_path / "scan.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\0" * 64)
    with pytest.raises(ValueError, match="Images skip digital-convert"):
        d2j.extract(str(image))


def test_missing_optional_dependency_is_advice_not_a_traceback(tmp_path, monkeypatch):
    """Exit 2 with an install hint beats an ImportError stack for a missing optional dep."""
    pdf = tmp_path / "x.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")

    def _raise(*_args, **_kwargs):
        raise d2j._missing("pdfplumber", "pdfplumber")

    monkeypatch.setattr(d2j, "extract_pdf", _raise)
    assert d2j.main([str(pdf)]) == 2


# ──────────────────────────────────────────────────────────────────────────────
# Layer A — skipped wherever requirements_digital.txt is not installed
# ──────────────────────────────────────────────────────────────────────────────


def _make_fixtures():
    """`tests/fixtures/digital/make_fixtures.py`, loaded by path (it is not a package)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "make_fixtures", Path(__file__).parent / "fixtures" / "digital" / "make_fixtures.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def digital_fixtures(tmp_path):
    """Generate the pinned byte-exact fixtures (minimal.pdf, garbled.pdf, minimal.docx)."""
    blobs = _make_fixtures().build_all()
    for name, payload in blobs.items():
        (tmp_path / name).write_bytes(payload)
    return tmp_path


def test_pdf_extraction_reads_top_left_coordinates(digital_fixtures):
    pytest.importorskip("pdfplumber")
    doc = d2j.extract_pdf(str(digital_fixtures / "minimal.pdf"))
    assert doc.origin == d2j.ORIGIN_PDF
    assert doc.pages and doc.pages[0].lines
    x0, top, x1, bottom = doc.pages[0].lines[0].bbox
    # Top-left origin: `top` is smaller than `bottom`. The bottom-up y0/y1 pair would
    # invert this, and is the specific mistake $defs/bbox calls out.
    assert top < bottom and x0 < x1


def test_garbled_pdf_is_routed_to_ocr(digital_fixtures):
    """The fixture reproduces the real corruption; the gate must catch it end to end."""
    pytest.importorskip("pdfplumber")
    doc = d2j.normalize(d2j.extract_pdf(str(digital_fixtures / "garbled.pdf")))
    assert any(page.needs_ocr for page in doc.pages)
    assert any(line.decode == "garbled" for line in doc.all_lines())


def test_docx_extraction_carries_no_geometry(digital_fixtures):
    pytest.importorskip("docx")
    doc = d2j.extract_docx(str(digital_fixtures / "minimal.docx"))
    assert doc.origin == d2j.ORIGIN_DOCX
    assert all(line.bbox is None for line in doc.all_lines())


# ── DOCX tables (issue atrium-project#10) ────────────────────────────────────
#
# `Document.paragraphs` yields only the direct children of <w:body>, so paragraphs inside
# a table cell are absent from it. Iterating it alone put every table's text in
# `tables[].cells[].text` and nowhere else — the inverse of the schema's arrangement, and
# invisible to every consumer that reads `lines[]` (json_to_md, nlp-enrich, translator).
# The synthetic `_document(with_table=True)` above cannot catch this: it hands Layer C a
# grid that was never extracted from a file, and asserted the broken join key as correct.


def test_docx_table_text_reaches_lines(digital_fixtures):
    """The defect itself: cell text must live in lines[], not only in the grid."""
    pytest.importorskip("docx")
    doc = d2j.extract_docx(str(digital_fixtures / "minimal.docx"))
    texts = [line.text for line in doc.all_lines()]
    for cell_text in ("Vrstva", "Mocnost", "Ornice", "30 cm"):
        assert cell_text in texts, f"{cell_text!r} missing from lines[]"


def test_docx_table_cells_join_back_into_lines(digital_fixtures):
    """`cells[].group_id` is documented as the join key into lines[]. It has to resolve."""
    pytest.importorskip("docx")
    doc = d2j.extract_docx(str(digital_fixtures / "minimal.docx"))
    line_groups = {line.group_id for line in doc.all_lines() if line.group_id}
    cell_groups = {
        cell["group_id"] for page in doc.pages for table in page.tables for cell in table.cells
    }
    assert cell_groups, "fixture has a table; its cells must carry group_ids"
    assert not cell_groups - line_groups, "cells[] group_ids with no line to join to"


def test_docx_table_cells_carry_grid_shape_only(digital_fixtures):
    """The schema is explicit: "cell text is never duplicated here, it lives once in
    lines[]". Text in both places is two copies that can disagree."""
    pytest.importorskip("docx")
    doc = d2j.extract_docx(str(digital_fixtures / "minimal.docx"))
    for page in doc.pages:
        for table in page.tables:
            assert table.n_rows >= 1 and table.n_cols >= 1  # schema minimum: 1
            for cell in table.cells:
                assert "text" not in cell


def test_docx_reading_order_survives_a_table(digital_fixtures):
    """The table sits between two paragraphs in the fixture, so its lines must too —
    iterating paragraphs and tables in separate passes loses that ordering."""
    pytest.importorskip("docx")
    doc = d2j.extract_docx(str(digital_fixtures / "minimal.docx"))
    texts = [line.text for line in doc.all_lines()]
    assert texts.index("Druhý odstavec s hřeby a kamením.") < texts.index("Vrstva")
    assert texts.index("Ornice") < texts.index("Třetí odstavec, už na druhé straně.")


def test_docx_merged_cell_contributes_its_text_once(tmp_path):
    """python-docx repeats a merged cell once per grid position it spans. Every position
    still needs a cells[] entry, but the text must not be duplicated into lines[]."""
    docx = pytest.importorskip("docx")
    document = docx.Document()
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "SPAN"
    table.cell(0, 0).merge(table.cell(0, 1))
    table.cell(1, 0).text = "a"
    table.cell(1, 1).text = "b"
    path = tmp_path / "merged.docx"
    document.save(str(path))

    doc = d2j.extract_docx(str(path))
    texts = [line.text for line in doc.all_lines()]
    assert texts.count("SPAN") == 1
    grid = doc.pages[0].tables[0]
    assert len(grid.cells) == 4  # the shape is still fully described
    # both spanned positions point at the origin cell, so the join resolves for each
    assert grid.cells[0]["group_id"] == grid.cells[1]["group_id"]


def test_docx_nested_table_text_is_not_lost(tmp_path):
    """A table inside a cell is the same omission one level down."""
    docx = pytest.importorskip("docx")
    document = docx.Document()
    outer = document.add_table(rows=1, cols=1)
    inner = outer.cell(0, 0).add_table(rows=1, cols=1)
    inner.cell(0, 0).text = "NESTED"
    path = tmp_path / "nested.docx"
    document.save(str(path))

    doc = d2j.extract_docx(str(path))
    assert "NESTED" in [line.text for line in doc.all_lines()]


def test_docx_degenerate_table_is_left_out(tmp_path):
    """`n_rows`/`n_cols` carry `minimum: 1`, so emitting an empty grid would make Layer D
    raise on the converter's OWN output — a crash on a malformed table rather than a
    report of one. It has no shape and no text, so nothing is lost by omitting it."""
    docx = pytest.importorskip("docx")
    document = docx.Document()
    document.add_paragraph("only text")
    document.add_table(rows=0, cols=0)
    path = tmp_path / "degenerate.docx"
    document.save(str(path))

    doc = d2j.extract_docx(str(path))
    assert doc.pages[0].tables == []
    assert [line.text for line in doc.all_lines()] == ["only text"]


# ──────────────────────────────────────────────────────────────────────────────
# Issue #18 layout cues + the #10 §9 gap register (2026-09-25)
# ──────────────────────────────────────────────────────────────────────────────
#
# One test per gap the measurement found on the JSON route, each against the fixture
# built to reproduce it (tests/fixtures/digital/make_fixtures.py), plus the Layer B rules
# the switch of the auto-convert to this route needed (P9, P10) and the provenance fix.


def test_french_and_italian_text_is_not_condemned_as_mojibake():
    """P10: `è`, `ù`, `ì`, `ò` are the four misread letters AND ordinary French/Italian.

    alto-postprocess's guard (text_formats.mojibake_line): no shared Czech letter, or a
    French-only one, and the line is not CP1250 read as CP1252."""
    for text in ("très complète et où", "è così perché più", "Voilà trois fenêtres très complètes"):
        report = d2j.decode_sanity(text)
        assert report.suspicious >= 2
        assert not report.is_garbage, text


def test_a_czech_line_that_also_holds_a_correct_diacritic_is_not_mojibake():
    """`ě` cannot come out of a CP1250→CP1252 misread, so its presence clears the line."""
    assert not d2j.decode_sanity("sondì èíslo a správně sondě").is_garbage


def test_replacement_characters_make_a_line_garbage():
    """P9: the check legacy pdf_to_md had and the JSON route did not."""
    report = d2j.decode_sanity("Zpr��va o sond� ��slo")
    assert report.is_undecodable and report.is_garbage
    page = d2j.DigitalPage(page="1", page_index=1)
    page.lines = [d2j.DigitalLine(page="1", line=0, text="Zpr��va ���")]
    d2j.normalize(
        d2j.DigitalDocument(doc_id="D", origin=d2j.ORIGIN_PDF, media_type="", pages=[page])
    )
    assert page.needs_ocr and "garbled text layer" in page.needs_ocr_reason


def test_condemned_page_condemns_its_single_misread_lines():
    """G6: 2 of garbled.pdf's 3 bad lines used to render (one misread each)."""
    page = d2j.DigitalPage(page="1", page_index=1)
    page.lines = [
        d2j.DigitalLine(page="1", line=0, text="Zpráva o sondì èíslo 3."),
        d2j.DigitalLine(page="1", line=1, text="Nalezeny høeby a zlomky keramiky."),
        d2j.DigitalLine(page="1", line=2, text="Vrstva ornice mìla mocnost 30 cm."),
        d2j.DigitalLine(page="1", line=3, text="Clean line without any accents."),
    ]
    d2j.normalize(
        d2j.DigitalDocument(doc_id="D", origin=d2j.ORIGIN_PDF, media_type="", pages=[page])
    )
    assert [ln.decode for ln in page.lines] == ["garbled", "garbled", "garbled", None]


def test_a_single_misread_on_a_clean_page_still_stands():
    page = d2j.DigitalPage(page="1", page_index=1)
    page.lines = [d2j.DigitalLine(page="1", line=0, text="Vrstva ornice, srov. italsky città.")]
    d2j.normalize(
        d2j.DigitalDocument(doc_id="D", origin=d2j.ORIGIN_PDF, media_type="", pages=[page])
    )
    assert page.lines[0].decode is None and not page.needs_ocr


def test_line_less_page_has_no_score_and_a_scan_is_flagged():
    """G1: an image-only page was scored Clear/1.0 and vanished."""
    scan = d2j.DigitalPage(page="2", page_index=2, text_layer=d2j.TEXT_LAYER_NONE, images=1)
    blank = d2j.DigitalPage(page="3", page_index=3, text_layer=d2j.TEXT_LAYER_BLANK)
    for page in (scan, blank):
        d2j.assess_page(page)
        assert page.decode_score is None
    assert scan.needs_ocr and scan.needs_ocr_reason.startswith("no extractable text layer")
    assert not blank.needs_ocr and blank.needs_ocr_reason == ""


def test_an_ocr_layer_page_is_flagged_even_without_lines():
    """A prior OCR layer is not trusted whatever became of its words: a page whose text is all
    table cells has no line, and used to go unflagged while its text layer read `ocr`."""
    page = d2j.DigitalPage(
        page="1",
        page_index=1,
        text_layer=d2j.TEXT_LAYER_OCR,
        text_objects=4,
        invisible_text_objects=4,
    )
    d2j.assess_page(page)
    assert page.needs_ocr and page.needs_ocr_reason.startswith("the text layer is a prior OCR run")


def test_every_page_row_carries_its_text_layer_and_it_matches_needs_ocr(monkeypatch):
    """`pages[].text_layer` (hub schema, 2026-10-05): the closed enum a routing step reads, the
    same function `/describe` reports, and `garbled`/`ocr`/`none` are exactly the flagged pages.
    The document rule is off: one of the two text-layer pages is half (`LOST_LETTER_DOCUMENT_SHARE`)."""
    from api_util import digital_ir, digital_report

    monkeypatch.setenv("LOST_LETTER_DOCUMENT_SHARE", "0")

    clean = d2j.DigitalPage(page="i", page_index=1)
    clean.lines = [d2j.DigitalLine(page="i", line=0, text="Zpráva o sondě číslo 3.")]
    garbled = d2j.DigitalPage(page="ii", page_index=2)
    garbled.lines = [d2j.DigitalLine(page="ii", line=0, text="sondì èíslo høeby mìla")]
    scan = d2j.DigitalPage(page="1", page_index=3, text_layer=d2j.TEXT_LAYER_NONE, images=1)
    prior = d2j.DigitalPage(page="2", page_index=4, text_layer=d2j.TEXT_LAYER_OCR, text_objects=2)
    prior.lines = [d2j.DigitalLine(page="2", line=0, text="Nálezová zpráva")]
    blank = d2j.DigitalPage(page="3", page_index=5, text_layer=d2j.TEXT_LAYER_BLANK)
    doc = d2j.normalize(
        d2j.DigitalDocument(
            doc_id="D",
            origin=d2j.ORIGIN_PDF,
            media_type="",
            pages=[clean, garbled, scan, prior, blank],
        )
    )
    rows = d2j._page_rows(doc)
    assert [row["text_layer"] for row in rows] == ["digital", "garbled", "none", "ocr", "blank"]
    for row in rows:
        assert row["text_layer"] in d2j.TEXT_LAYERS
        assert bool(row.get("needs_ocr")) == (row["text_layer"] in ("garbled", "ocr", "none")), row
    assert digital_report.text_layer_of is digital_ir.text_layer_of, (
        "the report and the record share one verdict"
    )


def test_the_docproc_carries_the_verdict_on_the_garbled_fixture(digital_fixtures, tmp_path):
    """The page verdict and the routing are in the docproc (#84 §1; 1.1): a garbled page is routed
    `atr` with `text_layer_verdict: garbled`; no document is refused for it."""
    pytest.importorskip("pdfplumber")
    out = d2j.convert(str(digital_fixtures / "garbled.pdf"), out_dir=str(tmp_path))
    docproc = json.loads(Path(out).read_text(encoding="utf-8"))
    routing = docproc["metadata"]["routing"]["pages"]
    assert {r["text_layer_verdict"] for r in routing} == {"garbled"}
    assert {r["route"] for r in routing} == {"atr"}


def test_group_ids_are_unique_across_pages_and_split_on_column_and_region():
    lines = [
        d2j.DigitalLine(
            page="1", line=0, text="head", bbox=[72, 20, 200, 29], region="page_header"
        ),
        d2j.DigitalLine(page="1", line=1, text="left", bbox=[72, 100, 200, 112]),
        d2j.DigitalLine(page="1", line=2, text="left2", bbox=[72, 114, 200, 126]),
        d2j.DigitalLine(page="1", line=3, text="right", bbox=[324, 100, 450, 112], column=1),
    ]
    d2j.assign_group_ids(lines, prefix="p1-")
    groups = [ln.group_id for ln in lines]
    assert groups[1] == groups[2]
    assert len(set(groups)) == 3 and all(g.startswith("p1-") for g in groups)


def test_region_lives_in_style_and_furniture_stays_out_of_content(tmp_path):
    page = d2j.DigitalPage(page="1", page_index=1, width=612.0, height=792.0)
    page.lines = [
        d2j.DigitalLine(
            page="1", line=0, text="Running head", bbox=[72, 20, 200, 29], region="page_header"
        ),
        d2j.DigitalLine(page="1", line=1, text="Body text.", bbox=[72, 100, 200, 112]),
        d2j.DigitalLine(
            page="1", line=2, text="A footnote.", bbox=[72, 700, 200, 709], region="footnote"
        ),
        d2j.DigitalLine(
            page="1", line=3, text="7", bbox=[300, 760, 305, 769], region="page_footer"
        ),
    ]
    doc = d2j.normalize(
        d2j.DigitalDocument(
            doc_id="R",
            origin=d2j.ORIGIN_PDF,
            media_type="application/pdf",
            pages=[page],
            sha512="b" * 128,
            filename="R.pdf",
        )
    )
    data = d2j.development_dict(doc)
    regions = [ln.get("style", {}).get("region") for ln in data["lines"]]
    assert regions == ["page_header", None, "footnote", "page_footer"]
    assert data["content"]["text"] == "Body text.\nA footnote."
    # in docproc the region is the block type
    types = [b["type"] for p in _docproc(doc)["pages"] for b in p["blocks"]]
    assert types == ["header", "paragraph", "footnote", "footer"]


def test_sniffing_is_by_content_not_extension(tmp_path):
    renamed = tmp_path / "report.txt"
    renamed.write_bytes(b"%PDF-1.4\n...")
    assert d2j.sniff(str(renamed)) == "pdf"
    legacy = tmp_path / "old.doc"
    legacy.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 64)
    with pytest.raises(d2j.DigitalInputError) as info:
        d2j.sniff(str(legacy))
    assert info.value.reason == "legacy_office_unsupported" and info.value.exit_code == 3
    encrypted = tmp_path / "locked.docx"
    encrypted.write_bytes(
        b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + "EncryptedPackage".encode("utf-16-le")
    )
    with pytest.raises(d2j.DigitalInputError) as info:
        d2j.sniff(str(encrypted))
    assert info.value.reason == "encrypted" and info.value.exit_code == 4


def test_cli_exit_codes_name_the_problem(tmp_path, capsys):
    """P15: a ValueError used to escape main() as a traceback."""
    stray = tmp_path / "notes.md"
    stray.write_text("# hello", encoding="utf-8")
    assert d2j.main([str(stray)]) == 3
    assert "unsupported" in capsys.readouterr().err
    broken = tmp_path / "broken.docx"
    broken.write_bytes(b"PK\x03\x04 not really a zip")
    assert d2j.main([str(broken)]) == 4


def test_cli_exposes_the_engine_and_rendering_flags():
    help_text = d2j.build_parser().format_help()
    for flag in ("--engine", "--rendered-out", "--paradata-dir", "--docproc-out"):
        assert flag in help_text
    assert "--docx-page-breaks" not in help_text, (
        "an office document's pages are its rendering's (#9)"
    )


def _components_logged(tmp_path, names):
    from atrium_paradata import ParadataLogger

    logger = ParadataLogger(d2j.PROGRAM, {}, paradata_dir=str(tmp_path), config_dir=d2j.REPO_ROOT)
    for name in names:
        logger.log_component(name)
    return json.loads(Path(logger.finalize()).read_text(encoding="utf-8"))


def test_the_components_used_are_listed_with_their_own_terms(tmp_path):
    """P11, since paradata 3.0 (atrium-project#84, D2): the run lists what it used, each with
    its own licence, as facts; no licence of the output is computed."""
    data = _components_logged(tmp_path, ["pdfplumber", "pdfminer.six", "pypdfium2", "jsonschema"])
    assert [c["name"] for c in data["components"]] == [
        "pdfplumber",
        "pdfminer.six",
        "pypdfium2",
        "jsonschema",
    ]
    assert all(c.get("license") for c in data["components"])
    assert not {"license", "license_url", "license_detail"} & set(data)


def test_heavy_engine_licence_is_recorded_truthfully(tmp_path):
    """TableFormer's weights are CDLA-Permissive-2.0, recorded as that — never rounded to
    Apache-2.0, and never merged into a licence of the output."""
    data = _components_logged(
        tmp_path,
        ["pdfplumber", "docling", "docling-parse", "docling-layout-heron", "docling-tableformer"],
    )
    licences = {c["name"]: c["license"] for c in data["components"]}
    assert licences["docling-tableformer"] == "CDLA-Permissive-2.0"
    assert "license" not in data


def test_pdf_words_are_separated_and_columns_read_in_order(digital_fixtures):
    """G2: words glued (`MALASTRANA'SMFF`) and two columns merged into one line."""
    pytest.importorskip("pdfplumber")
    doc = d2j.normalize(d2j.extract_pdf(str(digital_fixtures / "two_column.pdf")))
    texts = [ln.text for ln in doc.pages[0].lines]
    assert "Sonda II odkryla val." in texts, "kerned words must come out separated"
    assert texts.index("Konec leveho sloupce.") < texts.index("Pravy sloupec zacina zde.")
    assert not any("zde." in t and "val." in t for t in texts), "columns merged into one line"


def test_pdf_page_labels_furniture_and_headings(digital_fixtures):
    pytest.importorskip("pdfplumber")
    doc = d2j.normalize(d2j.extract_pdf(str(digital_fixtures / "two_column.pdf")))
    assert [p.page for p in doc.pages] == ["i", "ii"] and [p.page_index for p in doc.pages] == [
        1,
        2,
    ]
    first = doc.pages[0].lines
    assert first[0].region == "page_header" and first[-1].region == "page_footer"
    title = next(ln for ln in first if ln.text.startswith("Hradiste"))
    assert title.heading_level == 1 and title.bold


def test_pdf_ruled_table_reaches_tables_and_lines(digital_fixtures):
    """P14: legacy pdf_to_md emitted ruled tables; the JSON route did not."""
    pytest.importorskip("pdfplumber")
    doc = d2j.extract_pdf(str(digital_fixtures / "table.pdf"))
    grid = doc.pages[0].tables[0]
    assert (grid.n_rows, grid.n_cols) == (2, 3)
    by_group = {ln.group_id: ln.text for ln in doc.pages[0].lines if ln.group_id}
    assert [by_group[c["group_id"]] for c in grid.cells] == [
        "Vrstva",
        "Mocnost",
        "Nalezy",
        "Ornice",
        "30 cm",
        "keramika",
    ]
    assert all(len(c["bbox"]) == 4 for c in grid.cells)


def test_text_less_pages_are_flagged_with_what_they_draw(digital_fixtures):
    """G1, and alto-postprocess #31's rule: a PDF page without text is `none` and goes to the ATR,
    with a reason that says what it draws — unless its rendering shows nothing at all: then it is
    `blank`, routed `empty`, and does not send the document to the ATR (D29, atrium-project#84)."""
    pytest.importorskip("pdfplumber")
    pytest.importorskip("pypdfium2")
    doc = d2j.normalize(d2j.extract_pdf(str(digital_fixtures / "image_only.pdf")))
    text, scan, empty = doc.pages
    assert not text.needs_ocr
    assert scan.needs_ocr and "draws 1 image(s)" in scan.needs_ocr_reason
    assert scan.needs_ocr_reason.startswith("no extractable text layer")
    assert scan.decode_score is None
    assert empty.text_layer == "blank" and not empty.needs_ocr and not empty.lines
    assert empty.decode_score is None


def test_a_text_less_page_with_any_mark_is_not_blank(tmp_path):
    """Only a rendering without a single darker pixel makes a page `blank`: a faint grey mark (a
    speck on a scan, pencil) keeps it `none`, so the ATR still reads it."""
    pytest.importorskip("pdfplumber")
    pytest.importorskip("pypdfium2")
    mf = _make_fixtures()
    faint = b"0.8 g 300 400 6 6 re f"  # an 80 % grey square, no text
    pdf = tmp_path / "faint.pdf"
    pdf.write_bytes(
        mf._serialize_pdf(
            {
                1: b"<< /Type /Catalog /Pages 2 0 R >>",
                2: b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
                3: b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R >>",
                4: mf._stream_obj(faint),
            }
        )
    )
    (page,) = d2j.normalize(d2j.extract_pdf(str(pdf))).pages
    assert page.text_layer == "none" and page.needs_ocr


def test_without_pypdfium2_a_pdf_is_not_converted(digital_fixtures, monkeypatch):
    """D13: without pypdfium2 the OCR-layer census used to find "no invisible text", so a page under
    an earlier OCR layer passed as born-digital. pypdfium2 is part of the converter stack: without it
    the conversion stops with the install hint (exit 2), as without pdfplumber."""
    pytest.importorskip("pdfplumber")
    import builtins

    real_import = builtins.__import__

    def no_pdfium(name, *args, **kwargs):
        if name.startswith("pypdfium2"):
            raise ImportError(name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_pdfium)
    with pytest.raises(RuntimeError, match="pypdfium2 is required"):
        d2j.extract_pdf(str(digital_fixtures / "image_only.pdf"))
    assert d2j.main([str(digital_fixtures / "image_only.pdf")]) == 2


def test_a_pdf_pypdfium2_cannot_open_is_refused(digital_fixtures, monkeypatch):
    """The census opens the PDF with pypdfium2; one it cannot open is `corrupt` (exit 4), where its
    pages used to pass with "no invisible text"."""
    pytest.importorskip("pypdfium2")
    pytest.importorskip("pdfplumber")
    import pypdfium2

    from api_util.digital_ir import DigitalInputError

    def broken(*_args, **_kwargs):
        raise RuntimeError("damaged xref")

    monkeypatch.setattr(pypdfium2, "PdfDocument", broken)
    with pytest.raises(DigitalInputError, match="damaged xref") as info:
        d2j.extract_pdf(str(digital_fixtures / "ocr_layer.pdf"))
    assert info.value.reason == "corrupt"
    assert d2j.main([str(digital_fixtures / "ocr_layer.pdf")]) == 4


def test_a_pdf_whose_page_counts_disagree_is_refused(digital_fixtures, monkeypatch):
    """pypdfium2 and pdfplumber must read the same pages; a census that covers fewer pages padded
    the rest with "no invisible text"."""
    pytest.importorskip("pypdfium2")
    pytest.importorskip("pdfplumber")
    import pypdfium2

    from api_util.digital_ir import DigitalInputError

    monkeypatch.setattr(pypdfium2.PdfDocument, "__len__", lambda self: 99)
    with pytest.raises(DigitalInputError, match="pypdfium2 reads 99 page") as info:
        d2j.extract_pdf(str(digital_fixtures / "ocr_layer.pdf"))
    assert info.value.reason == "corrupt"


def test_a_page_whose_census_fails_goes_to_the_atr(digital_fixtures, monkeypatch):
    """D13: one page whose census cannot be taken used to count as "no invisible text", so its text
    layer passed as born-digital even when it was a prior OCR run. It keeps its words and goes to
    the ATR (`none`), with a reason naming the census."""
    pytest.importorskip("pypdfium2")
    pytest.importorskip("pdfplumber")
    import pypdfium2.raw

    def broken(*_args, **_kwargs):
        raise RuntimeError("bad text object")

    monkeypatch.setattr(pypdfium2.raw, "FPDFTextObj_GetTextRenderMode", broken)
    doc = d2j.normalize(d2j.extract_pdf(str(digital_fixtures / "ocr_layer.pdf")))
    assert doc.pages
    for page in doc.pages:
        assert page.text_layer == "none" and page.needs_ocr and page.lines
        assert page.needs_ocr_reason.startswith(
            "the OCR-layer census could not be taken on this page (RuntimeError: bad text object)"
        )
        assert page.decode_score is None


def test_layout_frames_are_not_tables(digital_fixtures):
    """A ruled grid round the whole page (sample.pdf's page frames) is not a table: its
    words stay in the reading-order flow instead of becoming one giant cell each. Nor is a
    grid holding text in one cell only (a box round a caption); a sparse matrix is a table
    however many of its cells are empty (#5, 12-10: Dana's "Tabulka 4")."""
    pytest.importorskip("pdfplumber")
    from api_util import digital_pdf

    class _Table:
        def __init__(self, bbox):
            self.bbox = bbox

    frame = _Table((0, 0, 612, 792))
    cell = (100.0, 100.0, 300.0, 120.0)
    word = {"x0": 110, "x1": 150, "top": 104, "bottom": 116}
    area = 612.0 * 792.0
    assert not digital_pdf._plausible_table(frame, {(0, 0): cell}, [word], area)
    small = _Table((100, 100, 500, 160))
    real = {
        (0, 0): cell,
        (0, 1): (300.0, 100.0, 500.0, 120.0),
        (1, 0): (100.0, 120.0, 300.0, 140.0),
    }
    assert not digital_pdf._plausible_table(small, real, [], area), "no text at all"
    assert not digital_pdf._plausible_table(small, real, [word], area), "a box round one text"
    second = {"x0": 110, "x1": 150, "top": 124, "bottom": 136}
    assert digital_pdf._plausible_table(small, real, [word, second], area), "two cells of three"
    sparse = {
        (r, c): (100.0 + 40 * c, 100.0 + 10 * r, 140.0 + 40 * c, 110.0 + 10 * r)
        for r in range(4)
        for c in range(5)
    }
    marks = [
        {"x0": 105, "x1": 135, "top": 102, "bottom": 108},
        {"x0": 265, "x1": 295, "top": 132, "bottom": 138},
    ]
    assert digital_pdf._plausible_table(small, sparse, marks, area), "2 of 20 cells: a matrix"


def test_an_ocr_layer_pdf_is_converted_with_its_pages_routed_to_the_atr(digital_fixtures, tmp_path):
    """G7, since atrium-project#84 §1: invisible text over page images is a prior OCR run, so
    those pages need the ATR (routed `atr`, `text_layer_verdict: ocr`); the document is not refused.
    Until #84 a PDF mostly of such pages was refused whole (`ocr_text_layer`, exit 3)."""
    pytest.importorskip("pdfplumber")
    assert d2j.main([str(digital_fixtures / "ocr_layer.pdf"), "--out-dir", str(tmp_path)]) == 0
    (out,) = tmp_path.glob("*.docproc.json")
    docproc = json.loads(out.read_text(encoding="utf-8"))
    routing = docproc["metadata"]["routing"]["pages"]
    assert {r["text_layer_verdict"] for r in routing} == {"ocr"} and {
        r["route"] for r in routing
    } == {"atr"}
    assert all(r["reason"].startswith("suspected_ocr_layer") for r in routing)
    assert "sourceFormat" not in docproc, "docproc 1.1: the original's format is the paradata's"


def test_docx_pages_follow_explicit_section_and_rendered_breaks(digital_fixtures):
    """G3: a DOCX was always one page. The native reader's rules are alto-postprocess #31's
    (`auto`); the converter reads with `explicit` breaks (#9: the docproc's pages are the
    rendering's, and Word's last rendered breaks would only cut lines)."""
    pytest.importorskip("docx")
    doc = d2j.extract_docx(str(digital_fixtures / "rich.docx"), page_breaks="auto")
    assert len(doc.pages) == 4
    page_of = {ln.text: ln.page for ln in doc.all_lines()}
    assert page_of["Druhá strana začíná zde."] == "2"  # pageBreakBefore
    assert page_of["Text třetí strany"] == "3"  # nextPage section break
    assert page_of["pokračuje na čtvrté."] == "4"  # lastRenderedPageBreak mid-paragraph
    explicit = d2j.extract_docx(str(digital_fixtures / "rich.docx"))
    assert len(explicit.pages) == 3, "explicit by default"
    assert len(d2j.extract_docx(str(digital_fixtures / "rich.docx"), page_breaks="none").pages) == 1
    minimal = d2j.extract_docx(str(digital_fixtures / "minimal.docx"))
    assert [p.page for p in minimal.pages] == ["1", "2"]


def test_docx_tracked_changes_fields_and_text_boxes(digital_fixtures):
    """G5: insertions kept, deletions dropped; field codes skipped; a text box once."""
    pytest.importorskip("docx")
    texts = [ln.text for ln in d2j.extract_docx(str(digital_fixtures / "rich.docx")).all_lines()]
    assert "Nalezena bronzová spona, viz katalog." in texts
    assert not any("železný nůž" in t for t in texts)
    assert "Strana 1" in texts and not any("PAGE" in t for t in texts)
    assert texts.count("Poznámka v rámečku.") == 1


def test_docx_headings_emphasis_and_paragraph_groups(digital_fixtures):
    pytest.importorskip("docx")
    lines = {
        ln.text: ln for ln in d2j.extract_docx(str(digital_fixtures / "rich.docx")).all_lines()
    }
    assert lines["Hradiště u Horní Mezi"].heading_level == 1  # Title, by name
    assert lines["Průběh výzkumu"].heading_level == 2  # "Nadpis 2", localized name
    assert lines["Dílčí závěr"].heading_level == 3  # direct outline level 2
    assert lines["Sonda II"].bold and lines["Sonda II"].heading_level is None  # character style
    assert lines["První řádek"].group_id == lines["Druhý řádek"].group_id  # one paragraph
    assert lines["Sonda II"].group_id != lines["Průběh výzkumu"].group_id


def test_docx_furniture_and_footnotes_are_placed_and_labelled(digital_fixtures):
    pytest.importorskip("docx")
    doc = d2j.extract_docx(str(digital_fixtures / "rich.docx"))
    first, second = doc.pages[0].lines, doc.pages[1].lines
    assert first[0].region == "page_header" and first[0].text.startswith("Archeologický ústav")
    note = next(ln for ln in first if ln.region == "footnote")
    assert note.text == "Katalog nálezů je uložen v archivu." and note.group_id == "fn1"
    assert second[-1].region == "page_footer" and second[-1].text == "Strana 1"
    headers = [ln for ln in doc.all_lines() if ln.region == "page_header"]
    assert len(headers) == 1, "the linked second section must not repeat the header"


def test_docx_without_the_main_override_opens(digital_fixtures):
    """G4: python-docx refuses it ("not a Word file"); the package relationship still
    names the main part, so the content type is repaired in memory."""
    docx = pytest.importorskip("docx")
    with pytest.raises(ValueError, match="not a Word file"):
        docx.Document(str(digital_fixtures / "bare.docx"))
    doc = d2j.extract_docx(str(digital_fixtures / "bare.docx"))
    assert "Zpráva o sondě" in [ln.text for ln in doc.all_lines()]
    assert doc.sha512 == d2j.sha512_file(str(digital_fixtures / "bare.docx"))


def test_every_fixture_converts_to_a_valid_docproc(digital_fixtures, tmp_path):
    """The docproc gate over every digital fixture: valid against the proposal schema, and
    every page routed (H15): in `pages[]`, or routed `empty`."""
    pytest.importorskip("pdfplumber")
    pytest.importorskip("docx")
    pytest.importorskip("jsonschema")
    from api_util import docproc_writer
    from api_util.digital_legacy import libreoffice_binary

    for name in sorted(p.name for p in digital_fixtures.iterdir()):
        if name.endswith((".docx", ".xlsx")) and libreoffice_binary() is None:
            # rendered for its pages, or displayed as a sheet, by LibreOffice (#9); covered where
            # LibreOffice is installed
            continue
        out = tmp_path / f"{name}.docproc.json"
        d2j.convert(str(digital_fixtures / name), out_path=str(out))
        data = json.loads(out.read_text(encoding="utf-8"))
        assert docproc_writer.problems(data) == [], name
        routed = {r["page"]: r["route"] for r in data["metadata"]["routing"]["pages"]}
        listed = {p["pageNumber"] for p in data["pages"]}
        assert data["pageCount"] == len(routed) and sorted(routed) == list(
            range(1, len(routed) + 1)
        ), name
        assert {n for n, r in routed.items() if r == "digital-convert"} <= listed, name
        assert listed <= {n for n, r in routed.items() if r != "empty"}, name


def test_paradata_name_the_original_read_and_the_docproc_written(digital_fixtures, tmp_path):
    """Paradata 3.0 (atrium-project#84): the original as `original` and the docproc as
    `atr/docproc-json`, each by SHA-512 and never by a path; the components as facts."""
    pytest.importorskip("pdfplumber")
    pytest.importorskip("jsonschema")
    src = digital_fixtures / "minimal.pdf"
    out = tmp_path / "m.docproc.json"
    d2j.convert(str(src), out_path=str(out), paradata_dir=str(tmp_path / "para"))
    [paradata] = list((tmp_path / "para").glob("*_digital-convert.json"))
    para = json.loads(paradata.read_text(encoding="utf-8"))
    (original,) = para["inputs"]
    (docproc,) = para["outputs"]
    assert (original["name"], original["sha512"]) == (
        "original",
        hashlib.sha512(src.read_bytes()).hexdigest(),
    )
    assert docproc["name"] == "atr/docproc-json" and docproc["stored"] is True
    assert docproc["sha512"] == hashlib.sha512(out.read_bytes()).hexdigest()
    assert str(tmp_path) not in json.dumps(para["inputs"] + para["outputs"])
    assert para["statistics"]["successfully_processed"] == 1
    assert {c["name"] for c in para["components"]} >= {"pdfplumber", "jsonschema"}


def test_a_docproc_with_pages_for_the_atr_is_not_the_stored_one(digital_fixtures, tmp_path):
    """H14: when a page needs the ATR, the ATR's docproc is stored; this one is an
    intermediate, recorded with its SHA-512 and `stored: false`."""
    pytest.importorskip("pdfplumber")
    d2j.convert(
        str(digital_fixtures / "image_only.pdf"),
        out_dir=str(tmp_path),
        paradata_dir=str(tmp_path / "para"),
    )
    [paradata] = list((tmp_path / "para").glob("*_digital-convert.json"))
    (docproc,) = json.loads(paradata.read_text(encoding="utf-8"))["outputs"]
    assert docproc["stored"] is False


def test_a_failed_conversion_writes_nothing_and_its_run_is_failed(tmp_path):
    """D13: a failed step writes no output, and its paradata say `failed`."""
    broken = tmp_path / "broken.docx"
    broken.write_bytes(b"PK\x03\x04 not really a zip")
    with pytest.raises(d2j.DigitalInputError):
        d2j.convert(str(broken), out_dir=str(tmp_path), paradata_dir=str(tmp_path / "para"))
    [paradata] = list((tmp_path / "para").glob("*_digital-convert.json"))
    para = json.loads(paradata.read_text(encoding="utf-8"))
    assert para["action_status"] == "failed" and para["outputs"] == []
    assert list(tmp_path.glob("*.docproc.json")) == []


def test_a_seed_names_the_docproc_and_is_an_input_of_the_run(digital_fixtures, tmp_path, capsys):
    """atrium-project#71/#84: a seed gives the doc_id and is read, never written; its digest is
    checked against the file, and the run's paradata name it as the record version read."""
    pytest.importorskip("pdfplumber")
    pytest.importorskip("jsonschema")
    # The archive's digest of the very file sent: since atrium-digital-convert#2 a seed whose
    # sha512 is not the file's own is refused (source_digest_mismatch; see the tests below).
    digest = hashlib.sha512((digital_fixtures / "minimal.pdf").read_bytes()).hexdigest()
    seed = {
        "doc_id": "AMCR-F-minimal",
        "source": {"sha512": digest, "filename": "zprava.pdf", "media_type": "application/pdf"},
    }
    baseline = tmp_path / "seed.document.json"
    baseline.write_text(json.dumps(seed), encoding="utf-8")
    written = d2j.convert(
        str(digital_fixtures / "minimal.pdf"),
        baseline=str(baseline),
        out_dir=str(tmp_path),
        paradata_dir=str(tmp_path / "para"),
    )
    assert Path(written).name == "AMCR-F-minimal.docproc.json"
    [paradata] = list((tmp_path / "para").glob("*_digital-convert.json"))
    inputs = json.loads(paradata.read_text(encoding="utf-8"))["inputs"]
    assert [i["name"] for i in inputs] == ["original", "atrium/document-json"]
    assert inputs[0]["sha512"] == digest
    assert "WARNING" not in capsys.readouterr().err


def test_docx_table_without_a_grid_and_a_bad_outline_level_survive(tmp_path):
    """python-docx's `Table.columns` raises without `w:tblGrid`; the old walk crashed there
    and a guarded one would have dropped the table's text. A malformed `w:outlineLvl` is
    ignored rather than raising."""
    docx = pytest.importorskip("docx")
    import io
    import re
    import zipfile

    from docx.oxml import parse_xml

    document = docx.Document()
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text, table.cell(0, 1).text = "A", "B"
    paragraph = document.add_paragraph("x")
    paragraph._p.get_or_add_pPr().append(
        parse_xml(
            '<w:outlineLvl xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
            'w:val="bogus"/>'
        )
    )
    buffer = io.BytesIO()
    document.save(buffer)
    path = tmp_path / "nogrid.docx"
    with zipfile.ZipFile(io.BytesIO(buffer.getvalue())) as src, zipfile.ZipFile(path, "w") as dst:
        for info in src.infolist():
            data = src.read(info)
            if info.filename == "word/document.xml":
                data = re.sub(rb"<w:tblGrid>.*?</w:tblGrid>", b"", data)
            dst.writestr(info, data)

    doc = d2j.extract_docx(str(path))
    assert [ln.text for ln in doc.all_lines()] == ["A", "B", "x"]
    assert [(t.n_rows, t.n_cols) for t in doc.pages[0].tables] == [(1, 2)]
    assert doc.all_lines()[-1].heading_level is None


def _docx_with_a_table(tmp_path, grid=True):
    """A DOCX whose body holds a 1x2 table ("A", "B") and a paragraph; `grid=False` drops its
    `w:tblGrid`, so python-docx counts the columns from the rows' cells."""
    docx = pytest.importorskip("docx")
    import io
    import re
    import zipfile

    document = docx.Document()
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text, table.cell(0, 1).text = "A", "B"
    document.add_paragraph("x")
    buffer = io.BytesIO()
    document.save(buffer)
    path = tmp_path / "table.docx"
    with zipfile.ZipFile(io.BytesIO(buffer.getvalue())) as src, zipfile.ZipFile(path, "w") as dst:
        for info in src.infolist():
            data = src.read(info)
            if info.filename == "word/document.xml" and not grid:
                data = re.sub(rb"<w:tblGrid>.*?</w:tblGrid>", b"", data)
            dst.writestr(info, data)
    return path


@pytest.mark.parametrize("unreadable", ["rows", "cells"])
def test_a_docx_table_python_docx_cannot_read_fails_the_conversion(
    tmp_path, monkeypatch, unreadable
):
    """D13: a table whose rows (or, without `w:tblGrid`, whose cells) python-docx could not read
    was skipped as having "no text to lose", and its cells' text was left out without a word.
    The conversion fails instead, `corrupt` (the readers' cause), and writes nothing."""
    pytest.importorskip("docx")
    import docx.table

    path = _docx_with_a_table(tmp_path, grid=unreadable == "rows")

    def broken(self):
        raise ValueError("the table XML is damaged")

    monkeypatch.setattr(
        docx.table.Table if unreadable == "rows" else docx.table._Row, unreadable, property(broken)
    )
    with pytest.raises(d2j.DigitalInputError) as info:
        d2j.extract_docx(str(path))
    assert info.value.reason == "corrupt" and info.value.exit_code == 4
    assert (
        f"a table's {unreadable} could not be read (ValueError: the table XML is damaged)"
        in str(info.value)
    )
    out = tmp_path / "out"
    with pytest.raises(d2j.DigitalInputError):
        d2j.convert(str(path), out_dir=str(out), paradata_dir=str(tmp_path / "para"))
    assert not out.exists() or not any(out.iterdir())
    [paradata] = list((tmp_path / "para").glob("*_digital-convert.json"))
    assert json.loads(paradata.read_text(encoding="utf-8"))["action_status"] == "failed"


def test_a_table_in_a_header_or_footer_is_read(tmp_path):
    """Headers, footers and notes are parsed with lxml alone, and python-docx reads tables of its
    own element classes only: their tables were skipped without a word (`Table.rows` raised), and
    a `corrupt` for them would refuse good files. Their cells are read as paragraphs, in their region."""
    docx = pytest.importorskip("docx")

    document = docx.Document()
    header = document.sections[0].header.add_table(rows=1, cols=2, width=docx.shared.Inches(4))
    header.cell(0, 0).text, header.cell(0, 1).text = "Archeologický ústav", "Zpráva 12/2026"
    footer = document.sections[0].footer.add_table(rows=1, cols=1, width=docx.shared.Inches(4))
    footer.cell(0, 0).text = "Strana 1"
    document.add_paragraph("Text zprávy.")
    path = tmp_path / "furniture_tables.docx"
    document.save(str(path))

    doc = d2j.extract_docx(str(path))
    assert [(ln.text, ln.region) for ln in doc.all_lines()] == [
        ("Archeologický ústav", "page_header"),
        ("Zpráva 12/2026", "page_header"),
        ("Text zprávy.", None),
        ("Strana 1", "page_footer"),
    ]
    assert doc.pages[0].tables == []


# ──────────────────────────────────────────────────────────────────────────────
# The AMČR sample run (atrium-digital-convert#5, 2026-10-14)
# ──────────────────────────────────────────────────────────────────────────────
#
# Three findings on the 15 real PDFs, each with its fixture in make_fixtures.py: words split at
# a font switch, pdfminer's `(cid:N)` for unmapped glyphs passing as text, and a page number
# over a scan passing as a text page.


def _char(text, x0, width, size=12.000000000000007, font="AAAAAA+Times", top=100.0, base=700.0):
    """A pdfplumber character (sizes with pdfminer's float noise; `base` is its baseline)."""
    return {
        "text": text,
        "x0": x0,
        "x1": x0 + width,
        "top": top,
        "bottom": top + size,
        "doctop": top,
        "upright": True,
        "size": size,
        "fontname": font,
        "matrix": (1, 0, 0, 1, x0, base),
    }


class _CharsPage:
    """Just enough of a pdfplumber page for `digital_pdf._extract_words`."""

    def __init__(self, chars):
        self.chars = chars

    def extract_words(self, **kwargs):
        from pdfplumber.utils import extract_words

        return extract_words(self.chars, **kwargs)


def test_a_word_set_in_two_fonts_is_one_word_and_takes_its_majority_font():
    """Distiller's second subset for ě č ř ů: `Ji` + `č` + `ín`, the `č` in another font, at a
    size that differs by float noise and with a `top` 3.5 pt off (another descent), on the same
    baseline. One word, in the font most of it is set in; a word after a real space stays."""
    pytest.importorskip("pdfplumber")
    from api_util import digital_pdf

    chars = [
        _char("J", 0, 5),
        _char("i", 5, 3),
        _char("č", 8, 5, size=12.0, font="BBBBBB+Times", top=103.5),
        _char("í", 13, 3),
        _char("n", 16, 6),
        _char("o", 30, 6),
        _char("k", 36, 6),
    ]
    words = digital_pdf._extract_words(_CharsPage(chars))
    assert sorted(w["text"] for w in words) == ["Jičín", "ok"]
    jicin = next(w for w in words if w["text"] == "Jičín")
    assert jicin["fontname"] == "AAAAAA+Times" and "chars" not in jicin
    assert jicin["inverted"] is False


def test_a_real_size_change_or_a_same_font_gap_still_starts_a_new_word():
    """A superscript (another size, raised) and a gap of a quarter em in one font stay apart."""
    pytest.importorskip("pdfplumber")
    from api_util import digital_pdf

    chars = [_char(c, 6 * i, 6) for i, c in enumerate("slova")]
    chars.append(_char("1", 30, 4, size=7.0, top=98.0, base=704.0))
    chars += [_char("a", 37.5, 6), _char("b", 43.5, 6)]
    texts = [w["text"] for w in digital_pdf._extract_words(_CharsPage(chars))]
    assert sorted(texts) == ["1", "ab", "slova"]


def _words(chars):
    from api_util import digital_pdf

    return [w["text"] for w in digital_pdf._extract_words(_CharsPage(chars))]


def _caps(text, x0, size, top, width=6.0, font="AAAAAA+Times"):
    """Characters of `text` set at `size`, from `x0`, all with their bottom at `top + size`."""
    return [
        _char(c, x0 + width * i, width, size=size, font=font, top=top) for i, c in enumerate(text)
    ]


def test_small_capitals_are_joined_into_one_word():
    """#5: "O" at 10 pt then "BRÁZEK" at 8 pt on one baseline is "OBRÁZEK"; a chain across a
    second font subset ("S" + "OU" + "Ř" + "ADNICOVÝ") is one word as well."""
    pytest.importorskip("pdfplumber")
    assert _words(_caps("O", 0, 10.0, 100.0, 7.8) + _caps("BRÁZEK", 7.8, 8.0, 102.0)) == ["OBRÁZEK"]
    chain = (
        _caps("S", 0, 10.0, 100.0, 6.7)
        + _caps("OU", 6.7, 8.0, 102.0)
        + _caps("Ř", 18.7, 8.0, 102.0, font="BBBBBB+Times")
        + _caps("ADNICOVÝ", 24.7, 8.0, 102.0)
    )
    assert _words(chain) == ["SOUŘADNICOVÝ"]


def test_a_drop_cap_lowercase_a_space_or_a_raised_capital_stay_apart():
    pytest.importorskip("pdfplumber")
    drop_cap = _caps("V", 0, 30.0, 80.0, 20.0) + _caps("ELKY", 20.0, 10.0, 100.0)
    assert sorted(_words(drop_cap)) == ["ELKY", "V"], "a ratio of 1/3 is no small caps"
    lowercase = _caps("O", 0, 10.0, 100.0, 7.8) + _caps("brazek", 7.8, 8.0, 102.0)
    assert sorted(_words(lowercase)) == ["O", "brazek"]
    spaced = _caps("V", 0, 10.0, 100.0, 6.7) + _caps("PRUBEHU", 9.5, 8.0, 102.0)
    assert sorted(_words(spaced)) == ["PRUBEHU", "V"], "a real space is a word gap"
    raised = _caps("KAPITOLA", 0, 10.0, 100.0) + _caps("A", 48.0, 7.0, 95.0)
    assert sorted(_words(raised)) == ["A", "KAPITOLA"], "a Ts rise is not small caps"


def _rotated(text, along, baseline_x, direction="ttb", font="AAAAAA+Helvetica", gap_after=None):
    """Characters of `text` on a 90° baseline, as pdfminer gives them: `size` is the advance
    (so it differs per character), the box is the font size wide, the run goes down (`ttb`)
    or up (`btt`) the page from `along`."""
    gap_after = gap_after or {}
    chars, pos = [], along
    for i, c in enumerate(text):
        advance = 2.8 if c in "il.í" else 5.6
        top, bottom = (pos, pos + advance) if direction == "ttb" else (pos - advance, pos)
        b = -1 if direction == "ttb" else 1
        chars.append(
            {
                "text": c, "x0": baseline_x - 2.1, "x1": baseline_x + 7.9, "top": top,
                "bottom": bottom, "doctop": top, "upright": False, "size": advance,
                "fontname": font, "matrix": (0, b, -b, 0, baseline_x, 700.0 - top),
            }
        )  # fmt: skip
        step = advance + gap_after.get(i, 0.0)
        pos = pos + step if direction == "ttb" else pos - step
    return chars


def test_text_on_a_90_degree_baseline_is_one_word_per_run_read_in_its_direction():
    """#5: pdfminer gives a rotated character its advance as its size, so grouping by size made
    a word of each; a vertical run is one word, top-to-bottom or bottom-to-top as it is set."""
    pytest.importorskip("pdfplumber")
    from api_util import digital_pdf

    chars = (
        _rotated("K_", 100.0, 100.0)
        + _rotated("č", 111.2, 100.0, font="BBBBBB+Subset")
        + _rotated("íslo", 116.8, 100.0)
        + _rotated("Datace", 160.0, 196.0, direction="btt")
        + _rotated("Obr.18", 500.0, 50.0, direction="btt", gap_after={3: 2.8})
    )
    words = digital_pdf._extract_words(_CharsPage(chars))
    assert sorted(w["text"] for w in words) == ["Datace", "K_číslo", "Obr. 18"]
    assert all(w["vertical"] and w["size"] == 10.0 for w in words)
    assert {w["direction"] for w in words} == {"ttb", "btt"}


def test_a_heading_holds_a_letter():
    """A large year, page number or north arrow is no heading, and its size makes no heading level
    (#5, 12-10: 31 such "headings" in the 15 AMČR reports, "±" on four map pages among them)."""
    from api_util import digital_pdf

    def line(n, text, size):
        return d2j.DigitalLine(page="1", line=n, text=text, size=size)

    body = "Tento odstavec je obycejny text zpravy o vyzkumu sondy a jejich vrstev."
    page = d2j.DigitalPage(
        page="1",
        page_index=1,
        lines=[
            line(0, "2013", 24.0),
            line(1, "Úvod", 16.0),
            line(2, "\u00b1", 16.0),
            line(3, body, 10.0),
            line(4, body, 10.0),
        ],
    )
    document = d2j.DigitalDocument(
        doc_id="d", origin="digital-born-pdf", media_type="application/pdf", pages=[page]
    )
    digital_pdf._assign_headings(document)
    assert [(ln.text, ln.heading_level) for ln in page.lines[:3]] == [
        ("2013", None),
        ("Úvod", 1),
        ("\u00b1", None),
    ]


def test_a_size_that_sets_a_tenth_of_the_text_is_no_heading_size():
    """A report set in three sizes, its appendix in 9 pt, its catalogue in 11 pt and its prose in
    12 pt: 9 pt is the body, and 11 and 12 pt set too much of the text for headings, a tenth of it and
    a page or more (#5, 12-10, `HEADING_MAX_SIZE_SHARE`). The 16 pt title is one."""
    from api_util import digital_pdf

    def line(n, text, size):
        return d2j.DigitalLine(page="1", line=n, text=text, size=size)

    appendix = "Fotografie 12: pohled na sondu S2 od jihu, v popredi zakladove zdivo."
    catalogue = "Obj. 4509 zkouman z 1/2, stredne zretelna jama."
    prose = "Vyzkum navazal na starsi nalezy z poloh u obce."
    lines = [line(0, "Nalezova zprava", 16.0)]
    lines += [line(1 + i, appendix, 9.0) for i in range(120)]
    lines += [line(200 + i, catalogue, 11.0) for i in range(60)]
    lines += [line(300 + i, prose, 12.0) for i in range(45)]
    page = d2j.DigitalPage(page="1", page_index=1, lines=lines)
    document = d2j.DigitalDocument(
        doc_id="d", origin="digital-born-pdf", media_type="application/pdf", pages=[page]
    )
    digital_pdf._assign_headings(document)
    assert [ln.text for ln in page.lines if ln.heading_level] == ["Nalezova zprava"]


def test_headings_are_judged_on_the_body_text_of_digital_pages():
    """#5: table cells in smaller type, an OCR layer's text and a vertical run never set the
    body size and are never headings; only the title is."""
    from api_util import digital_pdf
    from api_util.digital_ir import TEXT_LAYER_OCR, DigitalDocument, DigitalLine, DigitalPage

    def line(page, text, size, group_id=None, vertical=False):
        return DigitalLine(
            page=page, line=0, text=text, size=size, group_id=group_id, vertical=vertical
        )

    first = DigitalPage(page="1", page_index=1)
    first.lines = [
        line("1", "Vyzkum hradiste", 16.0),
        line("1", "Prvni odstavec popisuje sondy a vrstvy.", 12.0),
        line("1", "Sonda", 14.0, group_id="tbl0-r0c0"),
        *[line("1", "keramika a mazanice", 10.0, group_id=f"tbl0-r{r}c1") for r in range(1, 9)],
        line("1", "K_cislo", 20.0, vertical=True),
    ]
    scan = DigitalPage(page="2", page_index=2, text_layer=TEXT_LAYER_OCR)
    scan.lines = [line("2", ",", 20.0)]
    last = DigitalPage(page="3", page_index=3)
    last.lines = [line("3", "Treti strana, odstavec o nalezech.", 12.0)]
    document = DigitalDocument(doc_id="d", origin="digital-born-pdf", media_type="application/pdf")
    document.pages = [first, scan, last]
    digital_pdf._assign_headings(document)
    headings = [(ln.text, ln.heading_level) for ln in document.all_lines() if ln.heading_level]
    assert headings == [("Vyzkum hradiste", 1)]


def test_the_rerun_fixtures_read_as_their_pages_show(digital_fixtures):
    """headings.pdf, small_caps.pdf and rotated.pdf through the whole converter (#5)."""
    pytest.importorskip("pdfplumber")
    record = d2j.build_development(str(digital_fixtures / "headings.pdf"))
    headings = [
        (ln["page"], ln["text"], ln["style"]["heading_level"])
        for ln in record["lines"]
        if (ln.get("style") or {}).get("heading_level")
    ]
    assert headings == [("1", "Vyzkum hradiste", 1)]
    assert [p["text_layer"] for p in record["pages"]] == ["digital", "ocr", "digital"]

    texts = [
        ln["text"]
        for ln in d2j.build_development(str(digital_fixtures / "small_caps.pdf"))["lines"]
    ]
    assert texts == [
        "OBRÁZEK 12",
        "TABULKA 3",
        "SOUŘADNICOVÝ",
        "P VI a P IX",
        "V PRUBEHU",
        "KAPITOLA A",
    ]

    rotated = d2j.build_development(str(digital_fixtures / "rotated.pdf"))
    texts = [ln["text"] for ln in rotated["lines"]]
    assert {"K_číslo", "Datace", "12", "Halstat", "Obr. 18 Turnov"} <= set(texts)
    assert not [t for t in texts if len(t) == 1], "no line of a single character"
    cells = {ln["text"]: ln.get("group_id") for ln in rotated["lines"]}
    assert cells["K_číslo"] == "tbl0-r0c0" and cells["Datace"] == "tbl0-r0c1"


def _headings(path):
    record = d2j.build_development(str(path))
    return [
        (ln["page"], ln["text"], ln["style"]["heading_level"])
        for ln in record["lines"]
        if (ln.get("style") or {}).get("heading_level")
    ]


def test_bold_titles_at_the_body_size_are_headings_below_the_size_based_ones(digital_fixtures):
    """AMČR reports set their section titles in bold at the body size (#5, G)."""
    pytest.importorskip("pdfplumber")
    assert _headings(digital_fixtures / "bold_titles.pdf") == [
        ("1", "Zprava o vyzkumu", 1),
        ("1", "1 Uvod", 2),
        ("2", "2 Metodika", 2),
        ("3", "3 Zaver", 2),
    ], "not: a comma ending, a bullet, a bold paragraph, one bold word, a line bold on every page"


@pytest.mark.parametrize("share", ["0", "0.1"])
def test_bold_heading_max_share_switches_the_rule_off_or_guards_it(
    digital_fixtures, monkeypatch, share
):
    """0 switches it off; below the document's bold share (about 0.17 here) nothing qualifies."""
    pytest.importorskip("pdfplumber")
    monkeypatch.setenv("BOLD_HEADING_MAX_SHARE", share)
    assert _headings(digital_fixtures / "bold_titles.pdf") == [("1", "Zprava o vyzkumu", 1)]


def test_a_document_set_largely_in_bold_has_no_bold_titles(digital_fixtures):
    """font_switch.pdf: its bold title is over a third of its body-size text — the guard holds."""
    pytest.importorskip("pdfplumber")
    assert _headings(digital_fixtures / "font_switch.pdf") == []


def test_bold_share_counts_characters_not_the_first_word():
    from api_util.digital_pdf import _line_from_words

    words = [
        {"text": "Poznamka:", "fontname": "Helvetica-Bold", "size": 11, "x0": 0, "x1": 50, "top": 0, "bottom": 11},
        {"text": "text pokracuje dal", "fontname": "Helvetica", "size": 11, "x0": 55, "x1": 150, "top": 0, "bottom": 11},
    ]  # fmt: skip
    line = _line_from_words(words, "1")
    assert line.bold and line.bold_share == round(9 / 27, 3)


def test_unmapped_glyph_placeholders_become_one_replacement_character_each():
    from api_util.digital_ir import unmapped_to_replacement

    assert unmapped_to_replacement("poh(cid:3)ební (cid:12)(cid:7)") == "poh\ufffdební \ufffd\ufffd"
    assert unmapped_to_replacement("GLYPH<c=3,font=/AAAAAB+Arial>eská") == "\ufffdeská"
    assert unmapped_to_replacement("Zpráva (cid) o cid:3") == "Zpráva (cid) o cid:3"


def test_a_few_unmapped_glyphs_do_not_condemn_a_line_and_mostly_unmapped_ones_do():
    """The share rule (GARBLE_CHAR_SHARE) decides, as for U+FFFD from any other source."""
    few = d2j.decode_sanity("Zprava o sond� cislo 3, vrstva m�la mocnost 30 cm.")
    assert few.bad == 2 and not few.is_garbage
    many = d2j.decode_sanity("����eská")
    assert many.is_undecodable and many.is_garbage


def test_unmapped_pdf_flags_the_page_that_does_not_decode_and_the_page_losing_letters(
    digital_fixtures,
):
    """Page 1 does not decode; page 2 decodes but loses letters (2 of its 10 words). #5 flagged
    page 2 from 10-22, #9 left it to scoring from 11-13, and since #5's review of 12-08 it is
    flagged again (`LOST_LETTER_WORD_SHARE`): only the damaged pages are re-read, and a page missing
    letters is damaged. Its text stays as read, U+FFFD and all."""
    pytest.importorskip("pdfplumber")
    record = d2j.build_development(str(digital_fixtures / "unmapped.pdf"))
    assert [p["text_layer"] for p in record["pages"]] == ["garbled", "garbled"]
    assert "over 15% glyphs without a Unicode mapping" in record["pages"][0]["needs_ocr_reason"]
    assert record["pages"][1]["needs_ocr_reason"].startswith("lost letters: 2 of 10 words (20%)")
    assert not any("(cid:" in line["text"] for line in record["lines"])
    assert (
        record["lines"][1]["text"] == "Zprava o sond\ufffd cislo 3, vrstva m\ufffdla mocnost 30 cm."
    )


def _routes(path):
    from api_util import docproc_writer

    document, _ = d2j.prepare(str(path))
    docproc = docproc_writer.build_docproc(document)
    return {r["page"]: r["route"] for r in docproc["metadata"]["routing"]["pages"]}, docproc


def test_a_page_losing_letters_goes_to_the_atr(digital_fixtures):
    """#5 (12-08): a page whose words lose letters to unmapped glyphs is re-read by the ATR, the page
    alone; its lines keep the text as read, U+FFFD and all (the page is not in the docproc: only the
    ATR's page of it is stored)."""
    pytest.importorskip("pdfplumber")
    routes, docproc = _routes(digital_fixtures / "unmapped.pdf")
    document, _ = d2j.prepare(str(digital_fixtures / "unmapped.pdf"))
    assert 2 not in {p["pageNumber"] for p in docproc["pages"]}
    entry = docproc["metadata"]["routing"]["pages"][1]
    assert (routes[1], routes[2]) == ("atr", "atr")
    assert entry["text_layer_verdict"] == "garbled" and entry["reason"].startswith("lost_letters: ")
    assert "LOST_LETTER_WORD_SHARE" in entry["reason"]
    (line,) = document.pages[1].lines
    assert line.text == "Zprava o sond\ufffd cislo 3, vrstva m\ufffdla mocnost 30 cm."


def test_the_lost_letter_share_is_a_setting(digital_fixtures, monkeypatch):
    """LOST_LETTER_WORD_SHARE (tool_limits.py): raised over the page's 20 %, or 0, the page keeps its
    text layer, as it did from #9 (11-13) to #5's review (12-08). The document rule is off here: page
    1 alone is half of the PDF's text-layer pages (the next test)."""
    pytest.importorskip("pdfplumber")
    monkeypatch.setenv("LOST_LETTER_DOCUMENT_SHARE", "0")
    for value in ("0.25", "0"):
        monkeypatch.setenv("LOST_LETTER_WORD_SHARE", value)
        routes, _ = _routes(digital_fixtures / "unmapped.pdf")
        assert (routes[1], routes[2]) == ("atr", "digital-convert"), value


def test_a_document_missing_letters_goes_to_the_atr_whole(digital_fixtures, monkeypatch):
    """LOST_LETTER_DOCUMENT_SHARE (#5, 12-10: Dana, every page of CTX202000362): page 2 of
    `unmapped.pdf` loses letters under a raised page share, yet page 1 does not decode, half of the
    PDF's text-layer pages, so page 2 goes too, its reason the document's. Raised over 50 %, or 0
    (the default since 12-16), page 2 keeps its text layer."""
    pytest.importorskip("pdfplumber")
    monkeypatch.setenv("LOST_LETTER_WORD_SHARE", "0.25")
    monkeypatch.delenv("LOST_LETTER_DOCUMENT_SHARE", raising=False)
    routes, _ = _routes(digital_fixtures / "unmapped.pdf")
    assert (routes[1], routes[2]) == ("atr", "digital-convert"), "off by default"
    monkeypatch.setenv("LOST_LETTER_DOCUMENT_SHARE", "0.5")
    routes, docproc = _routes(digital_fixtures / "unmapped.pdf")
    entry = docproc["metadata"]["routing"]["pages"][1]
    assert (routes[1], routes[2]) == ("atr", "atr")
    assert entry["text_layer_verdict"] == "garbled"
    assert entry["reason"].startswith(
        "lost_letters_document: lost letters in the document: 1 of its 2 pages"
    )
    for value in ("0.6", "0"):
        monkeypatch.setenv("LOST_LETTER_DOCUMENT_SHARE", value)
        routes, _ = _routes(digital_fixtures / "unmapped.pdf")
        assert (routes[1], routes[2]) == ("atr", "digital-convert"), value


def _letter_pages(*texts):
    return [
        d2j.DigitalPage(
            page=str(n), page_index=n, lines=[d2j.DigitalLine(page=str(n), line=0, text=text)]
        )
        for n, text in enumerate(texts, start=1)
    ]


def test_the_document_rule_sends_the_pages_with_a_letter_and_counts_text_layer_pages_only(
    monkeypatch,
):
    """Two of four text-layer pages lose letters: the third, clean, goes with them; the fourth holds
    digits alone and keeps its text. A page without a text layer (`none`) is not counted: with it,
    two of five pages would be under the share. (The rule set to 0.5, as tried; off by default.)"""
    monkeypatch.setenv("LOST_LETTER_DOCUMENT_SHARE", "0.5")
    damaged = "Zprava o sond\ufffd cislo 3, vrstva m\ufffdla mocnost 30 cm."
    pages = _letter_pages(damaged, damaged, "Zprava o sonde cislo 4.", "647263 1047353 12,5")
    scan = d2j.DigitalPage(page="5", page_index=5, text_layer=d2j.TEXT_LAYER_NONE)
    doc = d2j.normalize(
        d2j.DigitalDocument(doc_id="D", origin=d2j.ORIGIN_PDF, media_type="", pages=[*pages, scan])
    )
    assert [d2j.text_layer_of(p) for p in doc.pages[:4]] == [
        "garbled",
        "garbled",
        "garbled",
        "digital",
    ]
    assert "LOST_LETTER_DOCUMENT_SHARE" in doc.pages[2].needs_ocr_reason
    pages = _letter_pages(damaged, "Zprava o sonde cislo 4.", "Zprava o sonde cislo 5.")
    doc = d2j.normalize(
        d2j.DigitalDocument(doc_id="D", origin=d2j.ORIGIN_PDF, media_type="", pages=pages)
    )
    assert [d2j.text_layer_of(p) for p in doc.pages] == ["garbled", "digital", "digital"]


def test_one_lost_letter_on_a_sparse_page_sends_nothing():
    """`LOST_LETTER_MIN_WORDS`: one damaged word on a page of ten is over 5 %, but one odd glyph is
    not a page missing letters."""
    body = d2j.DigitalLine(page="1", line=0, text="Zprava o sond\ufffd cislo 3, vrstva mela 30 cm.")
    page = d2j.DigitalPage(page="1", page_index=1, lines=[body])
    d2j.assess_page(page)
    assert (page.needs_ocr, d2j.text_layer_of(page)) == (False, "digital")
    two = d2j.DigitalLine(
        page="1", line=0, text="Zprava o sond\ufffd cislo 3, vrstva m\ufffdla 30 cm."
    )
    page = d2j.DigitalPage(page="1", page_index=1, lines=[two])
    d2j.assess_page(page)
    assert (page.needs_ocr, d2j.text_layer_of(page)) == (True, "garbled")


def test_the_running_header_and_footer_count_for_lost_letters():
    """The page's words, its running header and footer included (#5, 12-10: Dana, every page of
    CTX202000362, not only its garbled ones). One damaged word in the header is still one odd
    glyph (`LOST_LETTER_MIN_WORDS`); a header and a footer losing letters send the page."""
    header = d2j.DigitalLine(page="1", line=0, text="Zpr\ufffdva", region=d2j.REGION_HEADER)
    body = d2j.DigitalLine(
        page="1", line=1, text="Zprava o sonde cislo 3, vrstva mela mocnost 30 cm."
    )
    page = d2j.DigitalPage(page="1", page_index=1, lines=[header, body])
    d2j.assess_page(page)
    assert (page.needs_ocr, d2j.text_layer_of(page)) == (False, "digital")
    footer = d2j.DigitalLine(page="1", line=2, text="Kol\ufffdn 2012", region=d2j.REGION_FOOTER)
    page = d2j.DigitalPage(page="1", page_index=1, lines=[header, body, footer])
    d2j.assess_page(page)
    assert (page.needs_ocr, d2j.text_layer_of(page)) == (True, "garbled")
    assert "running header and footer included" in page.needs_ocr_reason


def test_a_page_number_over_a_full_page_image_is_none_and_flagged(digital_fixtures):
    pytest.importorskip("pypdfium2")
    pytest.importorskip("pdfplumber")
    record = d2j.build_development(str(digital_fixtures / "stamped_scan.pdf"))
    pages = record["pages"]
    assert [p["text_layer"] for p in pages] == ["none", "digital", "digital"]
    assert pages[0]["needs_ocr"] is True and "decode_score" not in pages[0]
    assert pages[0]["needs_ocr_reason"].startswith(
        "no text layer under the page furniture: images cover 100% of the page"
    )
    assert "'7'" in pages[0]["needs_ocr_reason"]
    assert not pages[1].get("needs_ocr") and not pages[2].get("needs_ocr")
    # The page number stays in the record, as furniture.
    assert [(ln["page"], ln["text"]) for ln in record["lines"] if ln["page"] == "1"] == [("1", "7")]


def test_the_coverage_threshold_is_the_setting(digital_fixtures, monkeypatch):
    """FURNITURE_ONLY_IMAGE_COVERAGE (tool_limits.py): lowered, the half-covered page is a scan."""
    pytest.importorskip("pypdfium2")
    pytest.importorskip("pdfplumber")
    monkeypatch.setenv("FURNITURE_ONLY_IMAGE_COVERAGE", "0.4")
    record = d2j.build_development(str(digital_fixtures / "stamped_scan.pdf"))
    assert [p["text_layer"] for p in record["pages"]] == ["none", "digital", "none"]
    assert "images cover 50% of the page" in record["pages"][2]["needs_ocr_reason"]


@pytest.mark.parametrize("unreadable", ["page", "pdf"])
def test_a_furniture_only_page_that_cannot_be_measured_goes_to_the_atr(
    digital_fixtures, monkeypatch, unreadable
):
    """D13: when the furniture-only check could not run (pypdfium2 could not read the page, or
    the PDF), the page kept `digital`, and the scan under its page number never reached the ATR.
    It is `none` now, needing the ATR, with a reason that names the check that could not run."""
    pytest.importorskip("pypdfium2")
    pytest.importorskip("pdfplumber")
    import pypdfium2

    from api_util import digital_pdf

    def broken(*_args, **_kwargs):
        raise RuntimeError("damaged object")

    if unreadable == "page":
        monkeypatch.setattr(digital_pdf, "image_coverage", broken)
    else:
        # The census opens the PDF too, and a PDF it cannot open is refused (`corrupt`): only the
        # furniture-only check's own open fails here.
        import sys

        real = pypdfium2.PdfDocument

        def broken_in_the_check(*args, **kwargs):
            frame = sys._getframe(1)
            while frame is not None:
                if frame.f_code.co_name == "_mark_furniture_only":
                    return broken()
                frame = frame.f_back
            return real(*args, **kwargs)

        monkeypatch.setattr(pypdfium2, "PdfDocument", broken_in_the_check)
    record = d2j.build_development(str(digital_fixtures / "stamped_scan.pdf"))
    pages = record["pages"]
    assert [p["text_layer"] for p in pages] == ["none", "digital", "none"]
    for page in (pages[0], pages[2]):
        assert page["needs_ocr"] is True and "decode_score" not in page
        assert page["needs_ocr_reason"].startswith(
            "the furniture-only check could not run (RuntimeError: damaged object)"
        )
    assert not pages[1].get("needs_ocr")
    routes, _ = _routes(digital_fixtures / "stamped_scan.pdf")
    assert routes[1] == routes[3] == "atr"


def test_a_none_page_with_furniture_lines_is_flagged_by_layer_b():
    """The invariant `none` ⇔ `needs_ocr` holds for a page that keeps its page number."""
    page = d2j.DigitalPage(page="3", page_index=3, text_layer=d2j.TEXT_LAYER_NONE, images=1)
    page.image_coverage = 0.97
    page.lines = [d2j.DigitalLine(page="3", line=0, text="3", region=d2j.REGION_FOOTER)]
    d2j.assess_page(page)
    assert page.needs_ocr and page.decode_score is None
    assert "images cover 97% of the page" in page.needs_ocr_reason
    assert d2j.text_layer_of(page) == d2j.TEXT_LAYER_NONE
