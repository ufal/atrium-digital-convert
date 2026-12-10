"""Captions, list items and footnotes of a born-digital PDF (atrium-digital-convert#5, 12-10).

The light engine wrote every block of a PDF's text as a paragraph or a heading: a figure's caption
was a heading when set large ("Obr. A1", 54 such headings on the 15 AMČR reports), a list's items
one paragraph, a footnote a paragraph at the bottom of its page. The docproc schema has `caption`,
`list_item` and `footnote` blocks; these tests hold the rules that write them (`CAPTION_*` and
`LIST_*` in `digital_to_json`, `FOOTNOTE_*` in `digital_pdf`).
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

pytest.importorskip("pdfplumber")

from api_util import digital_to_json as d2j  # noqa: E402
from api_util import docproc_writer  # noqa: E402
from api_util.digital_ir import PagePicture  # noqa: E402


def _make_fixtures():
    spec = importlib.util.spec_from_file_location(
        "make_fixtures", Path(__file__).parent / "fixtures" / "digital" / "make_fixtures.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


mf = _make_fixtures()


@pytest.fixture(scope="module")
def structure(tmp_path_factory):
    path = tmp_path_factory.mktemp("structure") / "structure.pdf"
    path.write_bytes(mf.BUILDERS["structure.pdf"]())
    document, record = d2j.prepare(str(path))
    return path, document, record, docproc_writer.build_docproc(document)


def _blocks(docproc, page=1):
    found = next(p for p in docproc["pages"] if p["pageNumber"] == page)
    return [b for b in found["blocks"] if "parent" not in b]


def _of_type(docproc, kind, page=1):
    return [b for b in _blocks(docproc, page) if b["type"] == kind]


def test_a_caption_below_a_figure_is_linked_to_it(structure):
    """ "Obr. 1 ..." just below the photo is its caption, both ways linked; "1 m" beside it has no
    caption label, and "Obr. 2 ukazuje ..." has no figure near it: both stay paragraphs."""
    _, _, _, docproc = structure
    (caption,) = _of_type(docproc, "caption")
    (figure,) = _of_type(docproc, "figure")
    assert caption["content"] == "Obr. 1 Sonda 3, pohled od severu."
    assert (caption["parentBlockId"], figure["captionBlockId"]) == (figure["id"], caption["id"])
    paragraphs = [b["content"] for b in _of_type(docproc, "paragraph")]
    assert "1 m" in paragraphs
    assert "Obr. 2 ukazuje situaci po skryvce ornice v sonde 4." in paragraphs


@pytest.mark.parametrize(
    "text, caption",
    [
        ("Obr. 5 Sonda 3", True),
        ("Obrázek 10: Sonda 3", True),
        ("Tab. 01", True),
        ("Tabulka 3: Zastoupení uhlíků", True),
        ("Foto 18: Objekt 2", True),
        ("Obr. A1", True),
        ("Obr.17", True),
        ("Obr. č. 3", True),
        ("Fototabulka LV", False),
        ("Obr. Celkový pohled", False),
        ("Tabulka", False),
        ("Příloha 4", False),
    ],
)
def test_a_caption_opens_with_its_label_and_a_number(text, caption):
    assert bool(d2j.CAPTION_LABEL.match(text)) is caption


def test_a_caption_set_as_a_heading_is_no_heading():
    """CTX200802472 ("Obr. A1" under each plate, set large): the caption keeps its block, loses its
    heading level, and names its picture; a picture of the page it lies too far from is not its."""
    page = d2j.DigitalPage(page="1", page_index=1)
    page.pictures = [PagePicture("image", [100.0, 100.0, 400.0, 300.0])]
    title = d2j.DigitalLine(page="1", line=0, text="Obr. A1", bbox=[150, 304, 200, 318])
    title.heading_level, title.group_id = 2, "p1-0"
    far = d2j.DigitalLine(page="1", line=1, text="Obr. A2", bbox=[150, 400, 200, 414])
    far.heading_level, far.group_id = 2, "p1-1"
    page.lines = [title, far]
    assert d2j._mark_captions(page) == 1
    assert (title.caption, title.heading_level) == ("figure:0", None)
    assert (far.caption, far.heading_level) == (None, 2)


def test_list_items_are_blocks_with_their_marker(structure):
    """Three "- " lines at one x are three items, the wrapped one with its indented line; the text
    keeps its marker. A lone "- " line further down is no list."""
    _, _, _, docproc = structure
    items = _of_type(docproc, "list_item")
    assert [b["listMarker"] for b in items] == ["-", "-", "-"]
    assert [b["content"] for b in items] == [
        "- 1 x valoun kremene; NK.",
        "- 2 x zlomky drtidel z pevneho piskovce, oba s otlucenou\nhranou a stopami pouziti.",
        "- 15 x belavy kremenec; NK.",
    ]
    paragraphs = [b["content"] for b in _of_type(docproc, "paragraph")]
    assert "- jen jedna radka s pomlckou na zacatku." in paragraphs


@pytest.mark.parametrize(
    "text, marker",
    [
        ("– 1 x křemenec", "–"),
        (" Vedoucí výzkumu: Bc. Anna", ""),
        ("� Počet letních dnů: 40–50", "�"),
        ("o SJ 129 červenohnědý sediment", None),
        ("1 x křemenec", None),
        ("-5 °C v lednu", None),
        ("- ", None),
    ],
)
def test_a_list_marker_is_one_glyph_and_no_letter(text, marker):
    """A letter is no marker: Czech "o" opens sentences as well as a Word list's second level."""
    assert d2j._list_marker(d2j.DigitalLine(page="1", line=0, text=text)) == marker


def test_footnotes_need_their_reference_above_them(structure):
    """Note 1 has its raised reference in the text above; note 2 is the next number after it. Page
    2's legend "1 - novodoba navazka" sits at the bottom in the same small type, but no reference is
    set above it: a paragraph. The Markdown writes the notes as `[^1]:` and `[^2]:`."""
    from api_util import json_to_md

    _, document, record, docproc = structure
    assert [b["content"] for b in _of_type(docproc, "footnote")] == [
        "1 Muzeum a galerie v Jicine, prirustkove cislo 12/2019.",
        "2 Za pomoc pri vyzkumu dekuji kolegum z muzea.",
    ]
    assert _of_type(docproc, "footnote", page=2) == []
    assert "1 - novodoba navazka" in [b["content"] for b in _of_type(docproc, "paragraph", page=2)]
    markdown = json_to_md.render_record(record, title="structure")
    assert "[^1]: 1 Muzeum a galerie v Jicine" in markdown
    assert "[^2]: 2 Za pomoc pri vyzkumu" in markdown


def test_the_structure_rules_and_counts_are_in_the_paradata(structure):
    from atrium_paradata import ParadataLogger

    path, document, _, docproc = structure
    run = ParadataLogger(program="digital-convert", config={}, paradata_dir=None)
    d2j.record_run(
        run,
        document,
        docproc,
        {"data": path.read_bytes(), "media_type": "application/pdf"},
        d2j.docproc_bytes(docproc),
    )
    run.finalize()
    params = run.record["parameters"]
    assert params["structure"] == d2j.structure_rule()
    assert (params["captions_num"], params["list_items_num"], params["footnotes_num"]) == (1, 3, 2)


def test_the_docproc_still_validates(structure):
    _, _, _, docproc = structure
    assert docproc_writer.problems(docproc) == []
