"""The light engine's repairs for born-digital PDFs of atrium-digital-convert#5, round of 2026-11-30.

Three defects seen on the AMČR samples (`agent_dev_logs/digests/5.digest.md`, "Seen, not fixed"):

* **overprinted glyphs** — a text shadow, fake bold, a glyph painted again where two pieces of text
  meet: "HHoossttiivviiccee", "Národní Národní", "ARC CHEOLO GICKÝ" (`digital_pdf._overprints`);
* **letter-spaced captions and labels** — "F 1 2 - ř ez R 0 3" (`digital_pdf._letter_spaced`);
* **unruled tables read column by column** (`digital_pdf._unruled_tables`).

Each repair has its negatives here: what must stay as it was. The real samples are private, so the
cases are synthetic, built as the AMČR PDFs draw them.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

pytest.importorskip("pdfplumber")

from api_util import (
    digital_pdf,  # noqa: E402
    docproc_writer,  # noqa: E402
)
from api_util import digital_to_json as d2j  # noqa: E402


def _make_fixtures():
    spec = importlib.util.spec_from_file_location(
        "make_fixtures", Path(__file__).parent / "fixtures" / "digital" / "make_fixtures.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


mf = _make_fixtures()


def _char(text, x0, width=6.0, size=12.0, font="AAAAAA+Times", top=100.0):
    """A pdfplumber character, as `tests/test_digital_to_json.py` builds them."""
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
        "matrix": (1, 0, 0, 1, x0, 700.0),
    }


class _CharsPage:
    def __init__(self, chars):
        self.chars = chars


def _words(chars):
    return [w["text"] for w in digital_pdf._extract_words(_CharsPage(chars))]


def _spaced(text, x=0.0, width=6.0, letter_gap=3.0, word_gap=9.0, **kw):
    """`text` drawn one character at a time with even tracking; a space is a wider gap."""
    chars, pos = [], x
    for ch in text:
        if ch == " ":
            pos += word_gap - letter_gap
            continue
        chars.append(_char(ch, pos, width, **kw))
        pos += width + letter_gap
    return chars


def _pdf(tmp_path, stream: bytes, fonts=None, name="repairs.pdf") -> Path:
    path = tmp_path / name
    path.write_bytes(mf._build_pdf_ex([stream], fonts=fonts))
    return path


# ── overprinted glyphs ─────────────────────────────────────────────────────────


def test_a_copy_a_fraction_of_a_point_off_is_read_once():
    """Same font, consecutive in the content stream: pdfplumber interleaved the two copies."""
    chars = []
    for i, ch in enumerate("Hostivice"):
        chars += [_char(ch, 7.0 * i), _char(ch, 7.0 * i + 0.3)]
    assert _words(chars) == ["Hostivice"]


def test_a_copy_in_another_font_subset_is_not_a_second_word():
    """The copy came from another subset of the font: pdfplumber grouped it into a word of its own."""
    first = [_char(ch, 7.0 * i, font="AAAAAA+Arial") for i, ch in enumerate("Národní")]
    copy = [_char(ch, 7.0 * i + 0.2, font="BBBBBB+Arial") for i, ch in enumerate("Národní")]
    assert _words(first + copy) == ["Národní"]


def test_a_glyph_painted_again_where_two_pieces_meet_does_not_split_the_word():
    arc = [_char(ch, 7.0 * i) for i, ch in enumerate("ARC")]
    rest = [_char(ch, 14.0 + 7.0 * i) for i, ch in enumerate("CHEOLOGICKY")]  # its C over ARC's C
    assert _words(arc + rest) == ["ARCHEOLOGICKY"]


def test_of_three_copies_only_the_last_painted_stays():
    copies = [_char("O", 0.0), _char("O", 0.3), _char("O", 0.6)]
    drop, kept = digital_pdf._overprints(copies)
    assert drop == {id(copies[0]), id(copies[1])} and kept == {id(copies[2])}


@pytest.mark.parametrize(
    "chars, expected",
    [
        # a header repeated in three columns sits at three places
        (
            [_char(ch, x + 7.0 * i) for x in (0.0, 200.0, 400.0) for i, ch in enumerate("Rozměry")],
            ["Rozměry", "Rozměry", "Rozměry"],
        ),
        ([_char(ch, 6.0 * i) for i, ch in enumerate("Hall")], ["Hall"]),  # "ll" side by side
        ([_char("_", 6.0 * i) for i in range(4)], ["____"]),  # a fill-in line
    ],
    ids=["three-column-header", "double-l", "underscores"],
)
def test_distinct_places_stay_distinct(chars, expected):
    assert _words(chars) == expected
    assert digital_pdf._overprints(chars) == (set(), set())


def test_an_accent_drawn_over_its_letter_is_another_text_and_stays():
    letter, accent = _char("c", 0.0), _char("ˇ", 0.5, width=4.0)
    assert digital_pdf._overprints([letter, accent]) == (set(), set())


def test_a_word_painted_over_itself_reads_as_bold():
    chars = []
    for i, ch in enumerate("Výsledky"):
        chars += [
            _char(ch, 7.0 * i, font="AAAAAA+Arial"),
            _char(ch, 7.0 * i + 0.3, font="AAAAAA+Arial"),
        ]
    (word,) = digital_pdf._extract_words(_CharsPage(chars))
    assert word["overprinted"] is True
    line = digital_pdf._line_from_words([word], "1")
    assert line.bold and line.bold_share == 1.0


def test_a_shadowed_heading_in_a_pdf_is_read_once_and_counted(tmp_path):
    """A grey copy 1.2 pt down-right, painted first, then the heading: one line of text, and the
    run's paradata name the rule and count the copies left out."""
    from atrium_paradata import ParadataLogger

    shadow = b"q 0.6 g\n" + mf._text_at(101.2, 698.8, [b"Hostivice Sadova"], size=24) + b"\nQ"
    heading = mf._text_at(100, 700, [b"Hostivice Sadova"], size=24)
    body = mf._text_at(100, 640, [b"Zprava o vyzkumu.", b"Druha veta textu."], size=10)
    path = _pdf(tmp_path, shadow + b"\n" + heading + b"\n" + body)
    document, _ = d2j.prepare(str(path))
    texts = [line.text for line in document.pages[0].lines]
    assert "Hostivice Sadova" in texts
    assert not any("HHoo" in t or t.count("Hostivice") > 1 for t in texts)
    assert document.overprinted_glyphs == len("HostiviceSadova")

    docproc = docproc_writer.build_docproc(document)
    run = ParadataLogger(program="digital-convert", config={}, paradata_dir=None)
    d2j.record_run(
        run,
        document,
        docproc,
        {"data": path.read_bytes(), "media_type": "application/pdf"},
        d2j.docproc_bytes(docproc),
    )
    run.finalize()
    overprint = run.record["parameters"]["overprint"]
    assert (overprint["min_overlap"], overprint["size_ratio"]) == (
        digital_pdf.OVERPRINT_MIN_OVERLAP,
        digital_pdf.OVERPRINT_SIZE_RATIO,
    )
    assert overprint["shadow"]["min_run"] == digital_pdf.SHADOW_MIN_RUN
    assert overprint["pairs"]["min_pairs"] == digital_pdf.DOUBLED_MIN_PAIRS
    assert run.record["parameters"]["doubled_glyph_lines"] == 1
    assert run.record["parameters"]["overprinted_glyphs"] == len("HostiviceSadova")


def test_a_clean_pdf_records_the_rule_but_no_count(tmp_path):
    from atrium_paradata import ParadataLogger

    path = _pdf(tmp_path, mf._text_at(100, 700, [b"Jen obycejny text."], size=10))
    document, _ = d2j.prepare(str(path))
    docproc = docproc_writer.build_docproc(document)
    run = ParadataLogger(program="digital-convert", config={}, paradata_dir=None)
    d2j.record_run(
        run,
        document,
        docproc,
        {"data": path.read_bytes(), "media_type": "application/pdf"},
        d2j.docproc_bytes(docproc),
    )
    run.finalize()
    assert "overprint" in run.record["parameters"]
    assert "overprinted_glyphs" not in run.record["parameters"]


# ── letter-spaced captions and labels ─────────────────────────────────────────


def test_a_letter_spaced_word_is_joined():
    assert _words(_spaced("NALEZ")) == ["NALEZ"]


def test_a_wider_gap_stays_a_word_space():
    assert _words(_spaced("SONDA JEDNA")) == ["SONDA", "JEDNA"]


def test_a_letter_spaced_caption_with_digits_is_read_as_its_words():
    """The CTX201900002 kind ("F 1 2 - ř ez R 0 3"): letters and digits set with one tracking."""
    assert _words(_spaced("F12 řez R03")) == ["F12", "řez", "R03"]


@pytest.mark.parametrize(
    "chars, expected",
    [
        (
            _spaced("1 2 3 4", letter_gap=9.0, word_gap=9.0),
            ["1", "2", "3", "4"],
        ),  # a row of single digits
        (
            [
                _char(ch, x) for ch, x in zip("abcd", (0.0, 9.0, 24.5, 33.5), strict=True)
            ],  # uneven gaps
            ["a", "b", "c", "d"],
        ),
    ],
    ids=["digits", "uneven-gaps"],
)
def test_what_is_not_letter_spacing_stays(chars, expected):
    assert _words(chars) == expected


def test_one_letter_words_of_prose_stay_apart():
    """Czech one-letter words between longer ones never make a run of four."""
    chars, x = [], 0.0
    for word in ["Nalez", "v", "jame", "a", "v", "prikopu"]:
        for ch in word:
            chars.append(_char(ch, x))
            x += 6.0
        x += 4.0  # a word space: wider than the 0.2 em word-gap tolerance
    assert _words(chars) == ["Nalez", "v", "jame", "a", "v", "prikopu"]


def test_a_tracked_caption_in_a_pdf_reads_as_words(tmp_path):
    """`Tc` (character spacing) as producers set captions: each glyph 3 pt from the next."""
    caption = b"BT /F1 10 Tf 3 Tc 100 600 Td (NALEZOVA ZPRAVA) Tj ET"
    path = _pdf(
        tmp_path, mf._text_at(100, 700, [b"Uvodni odstavec textu."], size=10) + b"\n" + caption
    )
    document, _ = d2j.prepare(str(path))
    assert "NALEZOVA ZPRAVA" in [line.text for line in document.pages[0].lines]


# ── unruled tables ─────────────────────────────────────────────────────────────


def _table_stream(rows, xs=(72, 250, 400), y=700, step=14, size=10) -> bytes:
    parts = []
    for r, row in enumerate(rows):
        for x, cell in zip(xs, row, strict=False):
            parts.append(mf._text_at(x, y - r * step, [cell.encode("latin-1")], size=size))
    return b"\n".join(parts)


def test_an_unruled_table_is_read_row_by_row_as_a_table(tmp_path):
    rows = [
        ("Sonda", "Hloubka", "Nalezy"),
        ("S1", "40 cm", "keramika"),
        ("S2", "65 cm", "mince"),
        ("S3", "80 cm", "kosti"),
    ]
    intro = mf._text_at(72, 740, [b"Tabulka 1 shrnuje nalezy ze sond."], size=10)
    path = _pdf(tmp_path, intro + b"\n" + _table_stream(rows))
    document, _ = d2j.prepare(str(path))
    page = document.pages[0]
    (grid,) = page.tables
    assert (grid.n_rows, grid.n_cols) == (4, 3)
    cells = [line.text for line in page.lines if line.group_id and line.group_id.startswith("tbl")]
    assert cells == [cell for row in rows for cell in row], "row by row, not column by column"
    docproc = docproc_writer.build_docproc(document)
    tables = [b for p in docproc["pages"] for b in p["blocks"] if b["type"] == "table"]
    assert len(tables) == 1 and len(tables[0]["cellGrid"]["rows"]) == 4


@pytest.mark.parametrize(
    "rows, xs",
    [
        # two columns: two page columns of short prose lines look the same
        (
            [("Lokalita:", "Horni Ves"), ("Katastr:", "Dolni Lhota"), ("Okres:", "Smysleny")],
            (72, 250),
        ),
        # three columns of prose: long cells of many words
        (
            [
                (
                    "Prvni sloupec ma delsi vetu zde",
                    "druhy sloupec ma take vetu",
                    "treti sloupec pokracuje dale",
                ),
                (
                    "a pokracuje dalsim radkem textu",
                    "a i tento sloupec pokracuje",
                    "a konci az na dalsim radku",
                ),
                (
                    "aby byl text dost dlouhy pro test",
                    "jako odstavec v novinach",
                    "s mnoha slovy v kazdem radku",
                ),
            ],
            (72, 230, 390),
        ),
    ],
    ids=["two-columns", "three-prose-columns"],
)
def test_what_is_not_an_unruled_table_stays_text(tmp_path, rows, xs):
    path = _pdf(tmp_path, _table_stream(rows, xs=xs))
    document, _ = d2j.prepare(str(path))
    assert document.pages[0].tables == []


def _built(tmp_path, name):
    path = tmp_path / name
    path.write_bytes(mf.BUILDERS[name]())
    return path


def _cells(page):
    """The table lines of a page by cell (`r{row}c{col}`), in their order."""
    cells = {}
    for line in page.lines:
        if line.group_id and line.group_id.startswith("tbl"):
            cells.setdefault(line.group_id.rsplit("-", 1)[1], []).append(line.text)
    return cells


def test_a_list_of_photos_without_rules_is_one_table_read_row_by_row(tmp_path):
    """photo_list.pdf (CTX201900002 p. 30, Dana's review; #5 12-10): centred cells, a cell over 60
    characters, two cells run together and a cell of two lines are one 6 x 6 table: its columns are
    the gutters every line leaves free, not the segments' edges."""
    document, _ = d2j.prepare(str(_built(tmp_path, "photo_list.pdf")))
    page = document.pages[0]
    (grid,) = page.tables
    assert (grid.n_rows, grid.n_cols) == (6, 6)
    cells = _cells(page)
    assert [cells[f"r0c{c}"] for c in range(6)] == [
        ["Foto"],
        ["Kategorie"],
        ["Popis"],
        ["Orientace"],
        ["Plany"],
        ["Datum"],
    ]
    assert cells["r3c2"] == ["Jizni cast rezu R01 v sonde S01 pred rozsirenim sondy k jihu."]
    assert cells["r3c3"] == ["pohled od severozapadu"] and cells["r3c4"] == ["R01"], "run together"
    assert cells["r4c1"] == ["celkovy zaber"] and cells["r4c4"] == ["P02", "R02"], "two lines"
    assert "r5c4" not in cells and cells["r5c5"] == ["6.10.2017"], "an empty cell"
    text = [line.text for line in page.lines if not (line.group_id or "").startswith("tbl")]
    assert text == ["Popis fotografii vyzkumu.", "Vsechny fotografie jsou ulozeny v archivu."]


def test_a_sparse_matrix_is_a_table_and_a_box_round_a_caption_is_none(tmp_path):
    """sparse_matrix.pdf (CTX201400303 p. 42 "Tabulka 4", Dana's review; #5 12-10): a ruled matrix
    with 25 of its 96 cells filled is a table; a ruled box holding one caption is none."""
    document, _ = d2j.prepare(str(_built(tmp_path, "sparse_matrix.pdf")))
    page = document.pages[0]
    (grid,) = page.tables
    assert (grid.n_rows, grid.n_cols) == (8, 12)
    cells = _cells(page)
    assert cells["r0c0"] == ["Objekt"] and cells["r7c10"] == ["x"]
    text = [line.text for line in page.lines if not (line.group_id or "").startswith("tbl")]
    assert text == ["Obr. 3: Sonda S2 od jihu."], "the box is no table"


def test_a_merged_position_on_an_edge_has_one_owner_whatever_its_last_bit():
    """A merged grid position whose centre lies on the edge between two cells goes to the first in
    reading order, whether the edge came out a bit above or below (Python 3.11 against 3.13, whose
    `sum()` compensates; CTX201504552 p. 24, CTX200802472 p. 257; #5 12-10)."""
    from api_util import digital_pdf as P

    class _Row:
        def __init__(self, bbox):
            self.bbox = bbox

    rows = [_Row((0, 88.84, 50, 96.96)), _Row((0, 93.3, 50, 100.62)), _Row((0, 96.96, 50, 105.8))]
    cols = [(0.0, 88.84, 50.0, 105.8)]
    for edge in (96.96, 96.96 + 1e-13, 96.96 - 1e-13):
        real = {(0, 0): (0.0, 88.84, 50.0, edge), (2, 0): (0.0, edge, 50.0, 105.8)}
        assert P._covering(real, cols, rows, 1, 0) == (0, 0)


def test_a_ragged_list_is_not_a_table(tmp_path):
    rows = [("Polozka jedna", "1"), ("Druha polozka", "", "x"), ("Treti", "2", "y")]
    stream = b"\n".join(
        mf._text_at(x, 700 - r * 14, [cell.encode("latin-1")], size=10)
        for r, row in enumerate(rows)
        for x, cell in zip((72, 180 + 40 * r, 330 - 30 * r), row, strict=False)
        if cell
    )
    document, _ = d2j.prepare(str(_pdf(tmp_path, stream)))
    assert document.pages[0].tables == []


def test_a_header_centred_over_short_and_long_cells_heads_its_table(tmp_path):
    """CTX201900002 p. 30 (#5 12-10): "Popis" is centred over a column whose cells start further
    left. The first cell ends before the header starts, so the header's gutter splits round it, and
    a longer cell below fills one part: the gutter stays open, and the header row heads the table."""
    size = 8
    rows = [
        ("Foto", "Kat", "Popis", "Datum"),
        ("F01", "rez", "Rez R02.", "6.10.2017"),
        ("F02", "rez", "Jizni cast rezu R01 v sonde S01.", "6.10.2017"),
        ("F03", "situace", "Situace sondy.", "9.10.2017"),
    ]
    xs = (72, 140, 200, 450)
    stream = b"\n".join(
        mf._text_at(
            320 - mf._width(cell, size) / 2 if (r, c) == (0, 2) else xs[c],
            700 - 14 * r,
            [cell.encode("latin-1")],
            size=size,
        )
        for r, row in enumerate(rows)
        for c, cell in enumerate(row)
    )
    document, _ = d2j.prepare(str(_pdf(tmp_path, stream)))
    page = document.pages[0]
    (grid,) = page.tables
    assert (grid.n_rows, grid.n_cols) == (4, 4)
    cells = _cells(page)
    assert cells["r0c2"] == ["Popis"] and cells["r2c2"] == ["Jizni cast rezu R01 v sonde S01."]


def test_a_label_column_reads_each_label_with_its_value(tmp_path):
    """label_values.pdf (CTX201600915 p. 3, CTX201400303's title pages; #5 12-10): labels ending with
    a colon in a column, each value at a tab stop beside it. Each label reads with its value, and a
    value's second line follows its pair; two pairs on one line stay pairs; a value set off its
    label's baseline, a line above and a line below it, is the label's, and does not cut the label
    under it from the column (CTX201400303 p. 1, where both values read as headings). A line of
    prose ending with a colon beside another column is no label column: the columns read one after
    the other."""
    document, _ = d2j.prepare(str(_built(tmp_path, "label_values.pdf")))
    first = [line.text for line in document.pages[0].lines]
    for pair in (
        "Okres: Pardubice",
        "K. u.: Libisany",
        "Parc. c.: 837/23",
        "Ulice: -",
        "Souradnice S-JTSK (y-x): 647263, 1047353;",
        "Autor: R. Novak",
    ):
        assert any(pair in text for text in first), pair
    wrapped = next(i for i, t in enumerate(first) if t.startswith("Souradnice"))
    assert first[wrapped + 1] == "647247, 1047360"
    assert any("Kraj: Kralovehradecky" in text for text in first)
    assert "Organizace: Muzeum v Jicine" in first
    assert "Autori zpravy: Mgr. R. Novak; Ing. L. Kovacikova; RNDr. J. Novak" in first
    assert "Datum NZ: 8. listopadu 2013" in first
    assert not any(line.heading_level for line in document.pages[0].lines[1:])
    second = [line.text for line in document.pages[1].lines]
    assert "Nalezy byly tyto:" in second, "a single line ending with a colon stays alone"
    assert second.index("kamenne a bronzove.") < second.index("Druhy sloupec pokracuje")


def test_a_header_line_without_the_first_cell_starts_no_table(tmp_path):
    """CTX201006925 pp. 67-69 (#5 12-10): the header's first cell ("SJ" over "Ulozenina") sits on
    lines of its own, so the header line has no gutter between the first two columns, and a table
    grown from it holds "S01-001 S01" in one cell, two runs of text a column apart, line after line.
    No table starts at that line: it starts at the first full row, with every column."""
    size = 9
    parts = [
        mf._text_at(72, 712, [b"SJ"], size=size),
        *(
            mf._text_at(x, 700, [t], size=size)
            for x, t in ((150, b"Sonda"), (250, b"Popis"), (400, b"Datum"))
        ),
        mf._text_at(72, 688, [b"Ulozenina"], size=size),
    ]
    rows = [
        ("S01-001", "S01", "beton", "3.3.2010"),
        ("S01-002", "S01", "pisek", "3.3.2010"),
        ("S01-003", "S01", "dlazba", "4.3.2010"),
        ("S02-001", "S02", "beton", "2.3.2010"),
    ]
    for r, row in enumerate(rows):
        parts += [
            mf._text_at(x, 670 - 14 * r, [t.encode("latin-1")], size=size)
            for x, t in zip((72, 150, 250, 400), row, strict=True)
        ]
    document, _ = d2j.prepare(str(_pdf(tmp_path, b"\n".join(parts))))
    page = document.pages[0]
    (grid,) = page.tables
    assert (grid.n_rows, grid.n_cols) == (4, 4)
    cells = _cells(page)
    assert cells["r0c0"] == ["S01-001"] and cells["r0c1"] == ["S01"] and cells["r3c2"] == ["beton"]


def test_the_second_line_of_an_entry_typed_with_tabs_is_a_row_of_its_own(tmp_path):
    """A catalogue typed with tab stops (CTX201703695 pp. 25-57, #5 12-10): an entry's second line
    has nothing in the first column but text across most of the others. It is a row of its own, so
    the entry reads in its order; it does not become the second line of every cell above."""
    entries = [
        (
            ("Obj.", "4523", "zkouman z", "1/2,", "jama kulova"),
            ("rozmery:", "22 cm", "hloubka:", "8 cm"),
        ),
        (
            ("Obj.", "4524", "zkouman z", "1/2,", "jama kulova"),
            ("rozmery:", "20 cm", "hloubka:", "9 cm"),
        ),
        (
            ("Obj.", "4525", "zkouman z", "1/2,", "jama kulova"),
            ("rozmery:", "40 cm", "hloubka:", "7 cm"),
        ),
    ]
    xs = (72, 110, 160, 230, 280)
    parts, y = [], 700
    for first, second in entries:
        parts += [
            mf._text_at(x, y, [t.encode("latin-1")], size=9) for x, t in zip(xs, first, strict=True)
        ]
        parts += [
            mf._text_at(x, y - 11, [t.encode("latin-1")], size=9)
            for x, t in zip(xs[1:], second, strict=True)
        ]
        y -= 24
    document, _ = d2j.prepare(str(_pdf(tmp_path, b"\n".join(parts))))
    page = document.pages[0]
    (grid,) = page.tables
    assert (grid.n_rows, grid.n_cols) == (6, 5)
    cells = _cells(page)
    assert cells["r0c1"] == ["4523"] and cells["r1c1"] == ["rozmery:"] and "r1c0" not in cells


def test_labels_scattered_beside_a_legend_are_no_table(tmp_path):
    """A plan's labels beside its legend leave gutters too (CTX201303221 p. 377, #5 12-10): the
    first line's label is the plan's right-most, so the others never cross the gutter right of it.
    They line up in no column, and a column is a table's when at least half of its lines start, end
    or are centred at one x."""
    labels = [(260, "205.67"), (80, "12"), (150, "7"), (230, "105"), (110, "3"), (95, "41")]
    stream = b"\n".join(
        mf._text_at(x, 700 - 12 * r, [text.encode("latin-1")], size=8)
        + b"\n"
        + mf._text_at(400, 700 - 12 * r, [f"{r + 1} - hlina".encode("latin-1")], size=8)
        + b"\n"
        + mf._text_at(520, 700 - 12 * r, [f"{r + 7} - pisek".encode("latin-1")], size=8)
        for r, (x, text) in enumerate(labels)
    )
    document, _ = d2j.prepare(str(_pdf(tmp_path, stream)))
    assert document.pages[0].tables == []
    texts = [line.text for line in document.pages[0].lines]
    assert "105" in texts and "3 - hlina" in texts
