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
