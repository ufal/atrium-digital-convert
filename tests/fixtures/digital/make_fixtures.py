#!/usr/bin/env python3
"""
tests/fixtures/digital/make_fixtures.py

Issue #18 §5 — generates the minimal, deterministic digital-born fixtures the golden
tests compare against.

Why generated rather than committed binaries: `digital_born/sample.pdf` and `sample.docx`
are ~2-3 MB real-world documents. They are fine for exploration and useless as golden
fixtures — an `expected.json` diff over a few hundred lines of real layout is unreviewable,
and nobody can tell an intentional change from a regression. These are a few hundred bytes
each, every glyph position is chosen deliberately, and the bytes are reproducible, so a
golden diff is readable by a human in a code review.

Why hand-rolled rather than reportlab / docx-js / python-docx:

  1. **Byte determinism.** Every generator worth using stamps a creation date and a
     document ID. `git diff` on a regenerated fixture has to be empty or the fixture is
     not a fixture. Here there is no date, no /ID, and the zip entries carry a fixed
     1980-01-01 timestamp.
  2. **Exact control of the font dictionary.** `garbled.pdf` has to declare
     /WinAnsiEncoding over Central-European bytes with no /ToUnicode map, because that is
     the specific construction Issue #10's research pass found in the wild — non-embedded
     WinAnsi Helvetica producing systematic (not random) diacritic corruption across
     *every* text parser. No high-level API lets you build a deliberately broken font
     dict, which is exactly what needs testing.

For anything that is not a golden fixture, use reportlab / python-docx as normal.

**Every fixture is invented** (atrium-project#84, 13 December: no invented content or label on a
real file id). Its pages, text and pictures are synthetic, and it is named for what it tests, never
by a document id. Where a builder's docstring names an AMČR record and page (`CTX200802472 p. 282`),
that is the real page whose layout the fixture imitates, cited so a reader can find the defect it
came from; nothing in the fixture is taken from it, and no result about the fixture is a result
about that record.

Usage:
    python tests/fixtures/digital/make_fixtures.py            # write fixtures + manifest
    python tests/fixtures/digital/make_fixtures.py --verify    # fail on drift
    python tests/fixtures/digital/make_fixtures.py --outdir /tmp/fx   # scratch bytes only

The sha256 manifest is committed at `tests/fixtures/MANIFEST.json` and its path is
INDEPENDENT of `--outdir`: the bytes are scratch, the manifest is the repo's canonical
record of what they must be. Override it only with an explicit `--manifest`.

The four fixtures and what each one is for:

    minimal.pdf   2 pages, 3 text blocks, clean ASCII-safe Latin. The happy path: exact
                  bboxes, a real page break, and blocks that must land as distinct
                  `lines[].group_id` values. Its text is deliberately CONTENTLESS
                  ("block one, line one") so a bbox diff is readable — which is exactly
                  why it is the wrong input for a semantic stage; see enrichable.pdf.
    enrichable.pdf
                  1 page of diacritic-free Czech archaeological prose. The born-digital
                  E2E's llm-enrich input (atrium-project#49): a fixture the semantic
                  stage can actually find something in, so a green digital smoke means
                  more than "the plumbing connects". Diacritic-free is load-bearing —
                  see the builder's docstring.
    garbled.pdf   1 page, Czech text, /WinAnsiEncoding declared over cp1250 bytes, no
                  /ToUnicode. Text extraction SUCCEEDS and returns wrong characters — the
                  case that must trip the decode-sanity check and set
                  `pages[].needs_ocr = true` rather than pass silently downstream.
    minimal.docx  Heading + 2 paragraphs + a 2x2 table + an explicit page break + a
                  paragraph after it. Structural truth with no reliable geometry, i.e.
                  §3's "do not fabricate bounding boxes" rule under test.

Added 2026-09-25 for the #10 §9 parity pass (gap register G1–G7), one fixture per failure
the measurement found on the JSON route:

    image_only.pdf  a text page, an image-only page and an empty page — both needs_ocr, with
                    reasons that tell them apart.
    two_column.pdf  two columns under a full-width bold title, a running header, a
                    page-number footer, kerned words without spaces, roman page labels.
    ocr_layer.pdf   page images under an invisible text layer — OCR output, not born-digital.
    table.pdf       a ruled table pdfplumber's line strategy finds.
    rich.docx       headings by style name and outline level, emphasis via a character style,
                    tracked changes, footnote, text box, header/footer, three kinds of page
                    break, a merged cell.
    bare.docx       a package without the main part's content-type Override.

The four fixtures above keep their bytes (and their hub-pinned sha256s): the new PDFs use
`_build_pdf_ex`, and `_build_pdf` is unchanged except for sharing `_serialize_pdf`.

Added 2026-10-14 for the AMČR sample run (atrium-digital-convert#5), one fixture per finding on
the real files; every earlier fixture keeps its bytes:

    font_switch.pdf   Czech letters drawn from a second font subset inside words — "Jičín",
                      "Přílohy", not "Ji č ín"; a raised 7 pt superscript stays a word of its own.
    unmapped.pdf      glyphs without a Unicode mapping (pdfminer's `(cid:N)`): a page of them is
                      `garbled`; two in an ASCII line show as U+FFFD and leave it `digital`.
    stamped_scan.pdf  a page number over a full-page image (`none`), a text page, and a page
                      number over a half-page image (`digital`).

Added later on 2026-10-14, for the re-run of the samples (job 7100515):

    headings.pdf      a title, paragraphs and a table in smaller type, and a prior-OCR page:
                      only the title is a heading, not the paragraphs, a cell or the OCR text.
    small_caps.pdf    small capitals ("O" + "BRÁZEK", one with a second-subset "Ř") are whole
                      words; real spaces and a raised capital stay apart.
    rotated.pdf       table headers and a caption on a 90° baseline, each one line read in its
                      direction ("K_číslo", "Datace", "Obr. 18 Turnov").

Added 2026-10-18 (#5, G):

    bold_titles.pdf   section titles in bold at the body size are headings; a bold line ending in
                      a comma, a bulleted one, a bold paragraph, a line with one bold word and a
                      bold line repeated on every page are not.

Added 2026-12-14 for atrium-project#84 (ARÚP's answer 3 of 13 December: check a rotated and a
cropped page once the open ATR is connected); every earlier fixture keeps its bytes:

    scan_page_rotated.pdf  scan_page.pdf with page 1 turned by /Rotate 90 (displayed 792 x 612 pt).
    scan_page_cropped.pdf  scan_page.pdf with page 1 cropped to 540 x 720 pt (/CropBox).

Added 2026-11-14 for atrium-digital-convert#9 (visual and textual inputs); every earlier fixture
keeps its bytes:

    scan_page.docx    a text page, a page that is only a picture (a scan pasted into a report)
                      and a text page: rendered; the picture page goes to the ATR, as a PDF
                      page without text does (atrium-project#84 decision 3), its picture a
                      `figure` block (decision 6).
    photo_text.docx   a long paragraph, a photo and a short paragraph on one page: the paragraph
                      becomes visual lines on the rendering, and a page with good text and a
                      photo does not go to the ATR (motyc's point 5 on #9).
    sample.txt        two paragraphs, a form feed, a third page: the textual workflow.
    sample.csv        a header row and rows with a `text` column among others: every column kept.
    sample.tsv        the same as tab-separated values.
    sample.json       string values nested in objects and lists, with numbers and keys between.

Added 2026-11-19 for atrium-digital-convert#9 (motyc, 11-18: a sheet keeps every cell, numbers and
dates as it displays them); every earlier fixture keeps its bytes:

    sample.xlsx       find records: counts, a depth in `0.00`, an area in `#,##0`, a share in `0%`,
                      a date in the locale's short format (numFmt 14) and one in `d.m.yyyy`, a
                      time, a boolean, a formula with its cached result, and a hidden sheet of
                      S-JTSK coordinates. LibreOffice displays it in cs-CZ.

Added 2026-11-25 for v2.0.0-beta (a DOCX's text read in full from its XML); every earlier
fixture keeps its bytes:

    objects.docx      an inline equation and a display one (Office Math), a SmartArt process of
                      three nodes and a bar chart with titles, two series and three text
                      categories, on one page. LibreOffice draws the equations as curves; the
                      SmartArt and chart text are words of the rendering, which the native text
                      now covers.

Added 2026-12-09 for Dana's review of the AMČR samples (atrium-digital-convert#5, 12-08); every
earlier fixture keeps its bytes:

    shadow_heading.pdf  a heading with a grey drop shadow 3.2 pt off (its narrow letters came out
                        doubled), a doubled header font read as letter pairs ("oobbddoobbnnee"),
                        and real double letters that stay.
    split_picture.pdf   a photo saved as four tiles, a second photo apart, a small logo and an
                        icon; a label and a legend inside the tiled photo, a caption below it.
    vector_plan.pdf     a plan drawn as vectors over most of the page: 6 pt labels, a title, a
                        coordinate line and an object number inside it, nothing outside.
    logo_title.pdf      a title page: a large title over a full-page background image, a corner logo.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import struct
import sys
import zipfile
import zlib
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

#: Fixed zip timestamp. Any real clock value makes the DOCX non-reproducible.
ZIP_EPOCH: Tuple[int, int, int, int, int, int] = (1980, 1, 1, 0, 0, 0)

#: Pinned so the DOCX bytes do not depend on the machine that generated them.
#:
#: `zipfile.ZipInfo.__init__` sets `create_system = 0` on win32 and `3` (Unix) everywhere
#: else, and that byte lands in every local and central directory header. So the sha256 in
#: MANIFEST.json was silently platform-specific: a contributor on Windows regenerating the
#: fixture would see `--verify` fail with a "drift" that is not a content change at all.
#: 3 (Unix) matches what CI and every developer machine here already produced, so the
#: existing hash is unaffected on those platforms.
ZIP_CREATE_SYSTEM = 3

#: STORED, not DEFLATED.
#:
#: DEFLATE output is not specified byte-for-byte — it depends on the zlib version and build
#: options linked into the interpreter. A fixture whose whole premise is "git diff on a
#: regenerated fixture has to be empty" cannot be compressed with a codec whose output may
#: legitimately change under a zlib upgrade. The six XML parts total a few KB, so storing
#: them uncompressed costs nothing and removes the entire class of drift. This DOES change
#: the fixture's bytes and size once, which is why MANIFEST.json is regenerated in the same
#: commit — python-docx, Word and every conformant reader accept stored entries.
ZIP_COMPRESSION = zipfile.ZIP_STORED

#: Letter, in points. Matches pages[].canvas {width, height, unit: "pt"}.
PAGE_W, PAGE_H = 612, 792


# ── PDF ──────────────────────────────────────────────────────────────────────


def _pdf_escape(raw: bytes) -> bytes:
    """Escape a PDF literal string. Order matters: backslash first."""
    out = raw.replace(b"\\", b"\\\\")
    out = out.replace(b"(", b"\\(").replace(b")", b"\\)")
    return out


def _text_block(x: int, y: int, lines: List[bytes], leading: int = 14) -> bytes:
    """One BT/ET block. Separate blocks at separate y positions are what a text-block
    extractor groups into separate `group_id`s, so the block boundaries here ARE the
    assertion."""
    parts = [b"BT", b"/F1 12 Tf", f"{x} {y} Td".encode("ascii"), f"{leading} TL".encode("ascii")]
    for i, line in enumerate(lines):
        if i:
            parts.append(b"T*")
        parts.append(b"(" + _pdf_escape(line) + b") Tj")
    parts.append(b"ET")
    return b"\n".join(parts)


def _build_pdf(pages: List[bytes], font_obj: bytes) -> bytes:
    """
    Assemble a PDF from per-page content streams, computing the xref offsets.

    Object layout: 1 catalog, 2 page tree, then (page, contents) per page, then the font.
    No /Info, no /ID, no dates — that is what keeps the output reproducible.
    """
    n_pages = len(pages)
    font_num = 3 + 2 * n_pages
    kid_nums = [3 + 2 * i for i in range(n_pages)]

    objects: Dict[int, bytes] = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        2: (
            b"<< /Type /Pages /Kids ["
            + b" ".join(f"{n} 0 R".encode("ascii") for n in kid_nums)
            + f"] /Count {n_pages} >>".encode("ascii")
        ),
        font_num: font_obj,
    }

    for i, stream in enumerate(pages):
        page_num = 3 + 2 * i
        contents_num = page_num + 1
        objects[page_num] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] "
            f"/Resources << /Font << /F1 {font_num} 0 R >> >> "
            f"/Contents {contents_num} 0 R >>".encode("ascii")
        )
        objects[contents_num] = _stream_obj(stream)

    return _serialize_pdf(objects)


def _stream_obj(stream: bytes, dictionary: bytes = b"") -> bytes:
    """A stream object: `<< [dictionary] /Length n >> stream … endstream`."""
    head = b"<< " + (dictionary + b" " if dictionary else b"")
    return head + f"/Length {len(stream)} >>\nstream\n".encode("ascii") + stream + b"\nendstream"


def _serialize_pdf(objects: Dict[int, bytes]) -> bytes:
    """Write numbered objects, the xref table and the trailer. Object 1 is the catalog."""
    out = bytearray(b"%PDF-1.4\n")
    # A binary comment marks the file as non-ASCII so naive tools stop "fixing" line endings.
    out += b"%\xe2\xe3\xcf\xd3\n"

    offsets: Dict[int, int] = {}
    for num in sorted(objects):
        offsets[num] = len(out)
        out += f"{num} 0 obj\n".encode("ascii") + objects[num] + b"\nendobj\n"

    xref_at = len(out)
    highest = max(objects)
    out += f"xref\n0 {highest + 1}\n".encode("ascii")
    out += b"0000000000 65535 f \n"
    for num in range(1, highest + 1):
        out += f"{offsets[num]:010d} 00000 n \n".encode("ascii")
    out += f"trailer\n<< /Size {highest + 1} /Root 1 0 R >>\nstartxref\n{xref_at}\n%%EOF\n".encode(
        "ascii"
    )
    return bytes(out)


#: A base-14 Type1 font with no /Encoding override and no /ToUnicode. Fine for ASCII.
FONT_CLEAN = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"

#: The Issue #10 construction: WinAnsi declared, no /ToUnicode, and the content stream
#: carries cp1250 (Central European) bytes. A parser trusting the declaration decodes
#: 0xEC as U+00EC 'i-grave' instead of U+011B 'e-caron'. Extraction SUCCEEDS and lies.
FONT_MISDECLARED = (
    b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
)


def minimal_pdf() -> bytes:
    """Two pages, three text blocks, no diacritics — the clean happy path."""
    page1 = b"\n".join(
        [
            _text_block(
                72,
                720,
                [
                    b"Excavation report, block one, line one.",
                    b"Excavation report, block one, line two.",
                ],
            ),
            _text_block(72, 660, [b"Block two is a separate paragraph."]),
        ]
    )
    page2 = _text_block(72, 720, [b"Page two, block three, only line."])
    return _build_pdf([page1, page2], FONT_CLEAN)


def enrichable_pdf() -> bytes:
    """One page of real archaeological content, for the LLM stage rather than the geometry one.

    Added for atrium-project#49. The born-digital E2E (atrium-project's
    e2e-digital-smoke.yml) fed `minimal.pdf` to llm-enrich, and `minimal.pdf` says
    "Excavation report, block one, line one." — placeholder chosen to make BLOCK BOUNDARIES
    reviewable, with no site, find, method, period or material anywhere in it. The
    document-level prompt's own instruction for that input is "If the document has no
    archaeologically relevant passages, return an empty items list", so run 34090340995's
    `records enriched: 0` was the model being RIGHT. The smoke was asserting a semantic
    outcome against a fixture built to pin bboxes.

    So this is a separate fixture rather than a rewrite of `minimal.pdf`: that one's bytes
    are a geometry golden and there is no reason to disturb them, and one fixture doing two
    unrelated jobs is how the confusion started.

    NO DIACRITICS, and that is a hard constraint, not a style choice. FONT_CLEAN is base-14
    Helvetica with no /Encoding override and no /ToUnicode, i.e. StandardEncoding. Czech
    text written through it comes back from every extractor as mojibake — measured, not
    assumed:

        "Zpráva o sondě číslo 3."  ->  'ZprÆva o sond(cid:236) Ł(cid:237)slo 3.'

    and decode-sanity does NOT flag it (needs_ocr stayed False), so such a fixture would
    quietly break the happy-path contract instead of failing loudly. (Since #5 the two
    `(cid:N)` come out as U+FFFD, and the line is still under GARBLE_CHAR_SHARE: unflagged.) Diacritic-free Czech
    is what the corpus's own legacy digitisations look like anyway, it round-trips
    byte-exactly through StandardEncoding, and it keeps the vocabulary in the language the
    TEATER/AMCR terms are actually written in. Getting diacritics in here needs a
    /ToUnicode CMap, which is a deliberate change to `_build_pdf`, not a change to a string.
    """
    return _build_pdf(
        [
            _text_block(
                72,
                720,
                [
                    b"Zprava o zachrannem archeologickem vyzkumu.",
                    b"Lokalita: hradiste u Horni Mezi, okres Beroun.",
                    b"Sonda II odkryla cast valoveho telesa.",
                    b"Mocnost kulturni vrstvy cinila 40 cm.",
                    b"Nalezeny zlomky keramiky z raneho stredoveku,",
                    b"zelezne hreby a mazanice z vypalene hliny.",
                ],
            )
        ],
        FONT_CLEAN,
    )


def garbled_pdf() -> bytes:
    """One page of Czech in cp1250 bytes under a /WinAnsiEncoding declaration.

    The exact mojibake differs per parser (Issue #10 observed `sondě` -> `sondI`; a strict
    WinAnsi table gives `sondì`). What is stable, and what the fixture is actually pinning,
    is the CLASS of failure: extraction returns a plausible-looking string with
    systematically wrong diacritics, so nothing short of a decode-sanity check notices.
    """
    czech = [
        "Zpráva o sondě číslo 3.",
        "Nalezeny hřeby a zlomky keramiky.",
        "Vrstva ornice měla mocnost 30 cm.",
    ]
    body = [line.encode("cp1250") for line in czech]
    return _build_pdf([_text_block(72, 720, body)], FONT_MISDECLARED)


# ── PDF: the #10 §9 parity fixtures (Issue #18, 2026-09-25) ──────────────────
#
# Built with `_build_pdf_ex` rather than `_build_pdf`, which stays byte-for-byte what it was:
# the four fixtures above are sha256-pinned in the hub's digital smoke as well as here.

#: Bold base-14 face — what a PDF heading usually is, and what `_font_flags` reads.
FONT_BOLD = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>"

#: A 2x2 8-bit grey image. Its bytes are irrelevant; what matters is that a page DRAWS an
#: image, which is how a scan (or a scan under an OCR text layer) presents to a parser.
IMAGE_XOBJECT = _stream_obj(
    b"\x00\x80\x80\xff",
    b"/Type /XObject /Subtype /Image /Width 2 /Height 2 /ColorSpace /DeviceGray "
    b"/BitsPerComponent 8",
)

#: Draw /Im1 over the whole page — the layout of every scanned page.
FULL_PAGE_IMAGE = f"q {PAGE_W} 0 0 {PAGE_H} 0 0 cm /Im1 Do Q".encode("ascii")


def _tj(parts: List[object]) -> bytes:
    """A TJ array: strings and kerning numbers. A negative number moves the pen RIGHT, so
    `[(Sonda) -400 (II)] TJ` puts a visible gap between the words with NO space character in
    the text — the construction that made the old char-joining extractor glue words."""
    items = []
    for part in parts:
        if isinstance(part, bytes):
            items.append(b"(" + _pdf_escape(part) + b")")
        else:
            items.append(str(part).encode("ascii"))
    return b"[" + b" ".join(items) + b"] TJ"


def _text_at(
    x: float,
    y: float,
    lines: List[object],
    font: str = "F1",
    size: int = 12,
    leading: int = 14,
    render: int = 0,
) -> bytes:
    """One BT/ET block with a chosen font, size and text render mode (3 = invisible, the
    mode an OCR engine writes its text layer in). A line is `bytes` (Tj) or a list (TJ)."""
    parts = [b"BT"]
    if render:
        parts.append(f"{render} Tr".encode("ascii"))
    parts += [f"/{font} {size} Tf".encode("ascii"), f"{x} {y} Td".encode("ascii")]
    parts.append(f"{leading} TL".encode("ascii"))
    for i, line in enumerate(lines):
        if i:
            parts.append(b"T*")
        parts.append(_tj(line) if isinstance(line, list) else b"(" + _pdf_escape(line) + b") Tj")
    parts.append(b"ET")
    return b"\n".join(parts)


def _build_pdf_ex(
    pages: List[bytes],
    page_labels: bytes = b"",
    fonts: Dict[str, bytes] | None = None,
    forms: Dict[str, Tuple[str, bytes]] | None = None,
    media_box: str = "",
    rotate: int = 0,
    page_extra: Dict[int, str] | None = None,
) -> bytes:
    """Like `_build_pdf`, with two fonts (/F1 Helvetica, /F2 Helvetica-Bold), one image
    (/Im1) available on every page, and an optional /PageLabels number tree.

    `fonts` adds more, by resource name, after Im1 (#5's second font subset). `forms` adds Form
    XObjects, by resource name, after them: `(bbox, content)`, the fonts and /Im1 in their
    resources (#5, 12-09: an embedded drawing). `media_box` and `rotate` replace every page's
    MediaBox and set its /Rotate. `page_extra` adds entries to one page's dictionary, by page index
    from 0 (`" /Rotate 90"`, `" /CropBox [...]"`; atrium-project#84, 13 December). Without them the
    bytes are exactly what they were before the parameters existed.

    Object layout: 1 catalog, 2 page tree, (page, contents) per page, then F1, F2, Im1, fonts,
    forms.
    """
    n_pages = len(pages)
    f1, f2, im = 3 + 2 * n_pages, 4 + 2 * n_pages, 5 + 2 * n_pages
    extra = {name: im + 1 + i for i, name in enumerate(fonts or {})}
    form_numbers = {name: im + 1 + len(extra) + i for i, name in enumerate(forms or {})}
    kids = b" ".join(f"{3 + 2 * i} 0 R".encode("ascii") for i in range(n_pages))
    catalog = b"<< /Type /Catalog /Pages 2 0 R" + (
        b" /PageLabels " + page_labels if page_labels else b""
    )
    objects: Dict[int, bytes] = {
        1: catalog + b" >>",
        2: b"<< /Type /Pages /Kids [" + kids + f"] /Count {n_pages} >>".encode("ascii"),
        f1: FONT_CLEAN,
        f2: FONT_BOLD,
        im: IMAGE_XOBJECT,
    }
    for name, number in extra.items():
        objects[number] = (fonts or {})[name]
    more = "".join(f" /{name} {number} 0 R" for name, number in extra.items())
    for name, number in form_numbers.items():
        bbox, content = (forms or {})[name]
        objects[number] = _stream_obj(
            content,
            f"/Type /XObject /Subtype /Form /BBox [{bbox}] /Resources << /Font << /F1 {f1} 0 R "
            f"/F2 {f2} 0 R{more} >> /XObject << /Im1 {im} 0 R >> >>".encode("ascii"),
        )
    xobjects = "".join(f" /{name} {number} 0 R" for name, number in form_numbers.items())
    resources = (
        f"/Resources << /Font << /F1 {f1} 0 R /F2 {f2} 0 R{more} >> "
        f"/XObject << /Im1 {im} 0 R{xobjects} >> >>"
    )
    box = media_box or f"0 0 {PAGE_W} {PAGE_H}"
    turn = f" /Rotate {rotate}" if rotate else ""
    for i, stream in enumerate(pages):
        page_num = 3 + 2 * i
        extra_entries = (page_extra or {}).get(i, "")
        objects[page_num] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [{box}]{turn}{extra_entries} {resources} "
            f"/Contents {page_num + 1} 0 R >>".encode("ascii")
        )
        objects[page_num + 1] = _stream_obj(stream)
    return _serialize_pdf(objects)


def image_only_pdf() -> bytes:
    """G1: a text page, a page that is ONE image and nothing else, and a page that draws nothing.

    The image-only page is the scanned-plate case — a born-digital report with a scanned
    figure page. It has no text layer, so it must come out `needs_ocr` with the reason "no
    extractable text layer", not scored Clear/1.0 and dropped. The empty page renders as nothing
    at all: since atrium-project#84 (D29) it is `blank`, routed `empty`, not sent to the ATR.
    """
    text = _text_at(72, 720, [b"Zprava o vyzkumu, textova strana."])
    return _build_pdf_ex([text, FULL_PAGE_IMAGE, b""])


def scan_page_pdf() -> bytes:
    """The mixed PDF (atrium-project#84, H4, H6): a text page, a page that is one scanned picture,
    and a text page. The picture page has no text layer, so it needs the ATR; the text pages keep
    their text layer, and the merge keeps their lines. It is the mixed PDF of the hub's E2E lane;
    `scan_page.docx` is its office twin (atrium-project#84 decision 3)."""
    first = _text_at(
        72, 720, [b"Nalezova zprava. Na nasledujici strane je naskenovany plan sondy."]
    )
    last = _text_at(72, 720, [b"Zaver: sonda byla zasypana."])
    return _build_pdf_ex([first, FULL_PAGE_IMAGE, last])


def scan_page_rotated_pdf() -> bytes:
    """scan_page.pdf with its first text page turned by /Rotate 90 (atrium-project#84, 13 December:
    answer 3). The page as displayed is 792 x 612 pt: digital-convert measures it so, and the open ATR,
    which measures the displayed page since aiscr-atr `91214a1`, must agree, or ocr-postprocess fails
    the mixed document with `coordinate_mismatch`. Invented text, a synthetic page."""
    first = _text_at(72, 720, [b"Nalezova zprava. Strana je otocena o 90 stupnu."])
    last = _text_at(72, 720, [b"Zaver: sonda byla zasypana."])
    return _build_pdf_ex([first, FULL_PAGE_IMAGE, last], page_extra={0: " /Rotate 90"})


def scan_page_cropped_pdf() -> bytes:
    """scan_page.pdf with its first text page cropped: /CropBox [36 36 576 756] inside its 612 x 792
    MediaBox (atrium-project#84, 13 December: answer 3). The page as displayed is 540 x 720 pt, its
    boxes from the crop's corner; the open ATR must measure the same page. Invented text, a synthetic
    page."""
    first = _text_at(72, 720, [b"Nalezova zprava. Strana je orezana."])
    last = _text_at(72, 720, [b"Zaver: sonda byla zasypana."])
    return _build_pdf_ex(
        [first, FULL_PAGE_IMAGE, last], page_extra={0: " /CropBox [36 36 576 756]"}
    )


def blank_page_pdf() -> bytes:
    """D29 (atrium-project#84): a text page, a blank verso, a text page. The blank page renders as
    nothing, so it is `blank` and routed `empty`; nothing goes to the ATR (H4), and the record has a
    row for it with `content_status: empty`."""
    first = _text_at(72, 720, [b"Zprava o vyzkumu, prvni strana."])
    last = _text_at(72, 720, [b"Zaver vyzkumu, treti strana."])
    return _build_pdf_ex([first, b"", last])


def two_column_pdf() -> bytes:
    """G2 and the layout cues: two pages of two-column text under a full-width title.

    * a running header repeated on both pages and a page-number footer — `style.region`;
    * a bold 16 pt title that crosses the gutter — a full-width band read first, and a
      heading by size;
    * a left column with two paragraphs, then a right column — column-major reading order,
      the right column never glued onto the left one's lines;
    * one line written as a TJ array with kerning gaps and no space characters — words
      must still come out separated;
    * /PageLabels with lower-case roman numerals — the labels are `i` and `ii`, the
      physical positions 1 and 2.
    """
    header = _text_at(72, 765, [b"Zprava o vyzkumu Horni Mez"], size=9)

    def footer(n: int) -> bytes:
        return _text_at(300, 40, [str(n).encode("ascii")], size=9)

    title = _text_at(72, 715, [b"Hradiste u Horni Mezi: zachranny vyzkum"], font="F2", size=16)
    left1 = _text_at(
        72,
        680,
        [
            [b"Sonda", -400, b"II", -400, b"odkryla", -400, b"val."],
            b"Vrstva ornice byla tenka.",
            b"Pod ni lezela hlina.",
        ],
    )
    left2 = _text_at(72, 620, [b"Druhy odstavec vlevo.", b"Konec leveho sloupce."])
    right = _text_at(
        324,
        680,
        [b"Pravy sloupec zacina zde.", b"Nalezy keramiky a mazanice.", b"Konec praveho sloupce."],
    )
    page1 = b"\n".join([header, title, left1, left2, right, footer(1)])
    page2 = b"\n".join(
        [
            header,
            _text_at(72, 715, [b"Strana dve, levy sloupec.", b"Dalsi radek vlevo."]),
            _text_at(324, 715, [b"Strana dve, pravy sloupec.", b"Dalsi radek vpravo."]),
            footer(2),
        ]
    )
    return _build_pdf_ex([page1, page2], page_labels=b"<< /Nums [0 << /S /r >>] >>")


def ocr_layer_pdf() -> bytes:
    """G7: two pages that are a page image with an INVISIBLE text layer (render mode 3).

    That is how OCRmyPDF, ABBYY and Acrobat write a searchable scan. The text extracts
    perfectly well, which is why the old converter stamped it `digital-born-pdf` — but it is
    OCR output, and its originator is alto-postprocess (`ocr:pdf-text-layer`).
    """

    def page(text: bytes) -> bytes:
        return FULL_PAGE_IMAGE + b"\n" + _text_at(72, 720, [text], render=3)

    return _build_pdf_ex([page(b"Naskenovana strana jedna."), page(b"Naskenovana strana dve.")])


def table_pdf() -> bytes:
    """A ruled 3x2 table between two paragraphs — pdfplumber's line-strategy table finder.

    The legacy `pdf_to_md` emitted tables found this way; the JSON route has to as well, or
    switching the auto-convert would lose them. Rules are drawn as stroked path segments.
    """
    cols = [72, 192, 312, 432]
    rows = [660, 640, 620]
    rules = [b"0.5 w"]
    for y in rows:
        rules.append(f"{cols[0]} {y} m {cols[-1]} {y} l S".encode("ascii"))
    for x in cols:
        rules.append(f"{x} {rows[-1]} m {x} {rows[0]} l S".encode("ascii"))
    cells = [
        ["Vrstva", "Mocnost", "Nalezy"],
        ["Ornice", "30 cm", "keramika"],
    ]
    text = []
    for r, row in enumerate(cells):
        for c, value in enumerate(row):
            text.append(_text_at(cols[c] + 4, rows[r + 1] + 6, [value.encode("ascii")], size=10))
    page = b"\n".join(
        [
            _text_at(72, 720, [b"Tabulka vrstev je nize."]),
            *rules,
            *text,
            _text_at(72, 580, [b"Text pod tabulkou."]),
        ]
    )
    return _build_pdf_ex([page])


# ── PDF: the AMČR sample run's findings (atrium-digital-convert#5, 2026-10-14) ─────────────


#: #5's real construction, Czech letters in a second font. /F3 is WinAnsi Helvetica (the
#: letters Latin-1 has: í, á, é); /F4 is a "second subset" that holds only the Czech letters
#: WinAnsi lacks, mapped by glyph name, with its own widths and a deeper descent, so its
#: characters sit a few points off the line pdfplumber clusters /F3's on.
FONT_WINANSI = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
FONT_CZECH_SUBSET = (
    b"<< /Type /Font /Subtype /Type1 /BaseFont /ABCDEF+CzechSubset /FirstChar 128 /LastChar 131 "
    b"/Widths [500 556 333 556] "
    b"/Encoding << /Type /Encoding /Differences [128 /ccaron /ecaron /rcaron /uring] >> "
    b"/FontDescriptor << /Type /FontDescriptor /FontName /ABCDEF+CzechSubset /Flags 32 "
    b"/FontBBox [0 -500 1000 1000] /ItalicAngle 0 /Ascent 718 /Descent -500 /CapHeight 718 "
    b"/StemV 80 >> >>"
)


def font_switch_pdf() -> bytes:
    """Words set in two fonts must stay words; a superscript must stay apart.

    Acrobat Distiller puts the Czech letters outside WinAnsi (ě č ř ů ň ť ď) in a second subset
    of the face, so the font changes INSIDE "Jičín", and pdfplumber, which groups characters by
    font before it looks at spacing, split every such word ("Ji č ín": 12,029 letters in one
    AMČR report). Line 1 is that construction at 11 pt: "Jičín, Přílohy", the `č` and `ř` from
    /F4, whose deeper descent puts them 3.2 pt below the line pdfplumber clusters /F3's letters
    on, so they are joined by baseline. Line 2 has a 7 pt superscript raised by `Ts`, which
    stays its own word.
    The title is all /F2 (Helvetica-Bold), so bold is still read from a word's font.
    """
    body = b"\n".join(
        [
            b"BT",
            b"/F3 11 Tf",
            b"1 0 0 1 72 650 Tm",
            b"(Ji) Tj /F4 11 Tf <80> Tj /F3 11 Tf (\xedn, P) Tj /F4 11 Tf <82> Tj",
            b"/F3 11 Tf (\xedlohy) Tj",
            b"ET",
            b"BT",
            b"/F3 12 Tf",
            b"72 600 Td",
            b"(Nalezy viz slova) Tj /F3 7 Tf 4 Ts (1) Tj 0 Ts /F3 12 Tf ( a dalsi.) Tj",
            b"ET",
        ]
    )
    return _build_pdf_ex(
        [_text_at(72, 730, [b"Nalezova zprava"], font="F2") + b"\n" + body],
        fonts={"F3": FONT_WINANSI, "F4": FONT_CZECH_SUBSET},
    )


def unmapped_pdf() -> bytes:
    """Glyphs without a Unicode mapping: pdfminer's `(cid:N)` text must not pass as text.

    FONT_CLEAN is base-14 Helvetica with no /Encoding and no /ToUnicode, so a code
    StandardEncoding leaves undefined has no character, and pdfminer writes `(cid:N)` for it
    (see `enrichable_pdf`). Page 1 is one line of such codes (0x80-0x8F), the shape of an AMČR
    report's pages that are 89-100 % unmapped: `garbled`, `needs_ocr`. Page 2 is ASCII with
    two `ě` in cp1250 bytes (0xEC, undefined there), under GARBLE_CHAR_SHARE, the two glyphs shown
    as U+FFFD: 2 of its 10 words lose a letter. #5 (2026-10-22) flagged such a page `garbled`; since
    #9 (2026-11-13) it stays `digital`, its lines left to scoring.
    """
    return _build_pdf(
        [
            _text_block(72, 720, [bytes(range(0x80, 0x90))]),
            _text_block(72, 720, [b"Zprava o sond\xec cislo 3, vrstva m\xecla mocnost 30 cm."]),
        ],
        FONT_CLEAN,
    )


def stamped_scan_pdf() -> bytes:
    """A page number over a full-page image is a scan, not a text page.

    Page 1 is the AMČR construction: a scanned page inserted into a report, and the page
    number Acrobat added over it. Its only text is furniture and its image covers the page:
    `none`, `needs_ocr`. Page 2 is a text page with a page number: `digital`. Page 3 has a
    page number over an image covering half the page, under FURNITURE_ONLY_IMAGE_COVERAGE:
    `digital`.
    """
    half_page_image = f"q {PAGE_W} 0 0 {PAGE_H // 2} 0 0 cm /Im1 Do Q".encode("ascii")
    return _build_pdf_ex(
        [
            FULL_PAGE_IMAGE + b"\n" + _text_at(300, 30, [b"7"]),
            _text_at(72, 720, [b"Zprava o vyzkumu, textova strana."])
            + b"\n"
            + _text_at(300, 30, [b"8"]),
            half_page_image + b"\n" + _text_at(300, 30, [b"9"]),
        ]
    )


# ── PDF: the AMČR re-run's findings (atrium-digital-convert#5, 2026-10-14, job 7100515) ─────


def _ruled_grid(cols: List[int], rows: List[int]) -> List[bytes]:
    """Stroked rules of a grid: `rows` are the y of its horizontal rules, top to bottom."""
    rules = [b"0.5 w"]
    for y in rows:
        rules.append(f"{cols[0]} {y} m {cols[-1]} {y} l S".encode("ascii"))
    for x in cols:
        rules.append(f"{x} {rows[-1]} m {x} {rows[0]} l S".encode("ascii"))
    return rules


def headings_pdf() -> bytes:
    """Headings by size against the body text, not against a table's type.

    Page 1 has a 16 pt bold title, a 12 pt paragraph and a ruled table whose 10 pt cells hold
    more characters than the paragraph, its first cell set at 14 pt. Page 2 is a scan under an
    invisible text layer (`ocr`) with a 20 pt ",". Page 3 is another 12 pt paragraph. Taking
    the body size over every line made the cells' 10 pt the body, so the paragraphs, the 14 pt
    cell and the "," became headings, the "," the top level (#5: 1,927 of 30,938 lines of a
    table-heavy AMČR report). Only the title is a heading.
    """
    cols = [72, 192, 312, 432]
    rows = [640, 620, 600, 580, 560, 540]
    cells = [
        ["Sonda", "Vrstva", "Nalezy"],
        ["S1 sever", "ornice hneda", "keramika a mazanice"],
        ["S2 jih", "hlina zluta", "zlomky nadob"],
        ["S3 zapad", "kulturni vrstva", "kosti a uhliky"],
        ["S4 vychod", "podlozi spras", "bez nalezu"],
    ]
    text = []
    for r, row in enumerate(cells):
        for c, value in enumerate(row):
            size = 14 if (r, c) == (0, 0) else 10
            cell = value.encode("ascii")
            text.append(_text_at(cols[c] + 4, rows[r + 1] + 5, [cell], size=size))
    page1 = b"\n".join(
        [
            _text_at(72, 730, [b"Vyzkum hradiste"], font="F2", size=16),
            _text_at(72, 700, [b"Prvni odstavec popisuje sondy.", b"Druhy radek odstavce."]),
            *_ruled_grid(cols, rows),
            *text,
        ]
    )
    page2 = b"\n".join(
        [
            FULL_PAGE_IMAGE,
            _text_at(72, 720, [b","], size=20, render=3),
            _text_at(72, 690, [b"Naskenovana strana s textem."], render=3),
        ]
    )
    page3 = _text_at(72, 720, [b"Treti strana, odstavec o nalezech."])
    return _build_pdf_ex([page1, page2, page3])


def bold_titles_pdf() -> bytes:
    """Section titles set in bold at the body size, and the bold lines that are not titles (#5).

    The body is 11 pt Helvetica; the report title is 16 pt bold (a heading by size, level 1).
    "1 Uvod", "2 Metodika" and "3 Zaver" are 11 pt bold: level 2. Not titles, though bold at
    11 pt: a line ending in a comma, a bulleted item, a paragraph of three bold lines, a line
    whose first word only is bold, and "Archeologicky ustav Praha", set bold in the body area
    of every page.
    """

    def paragraph(y: int, first: str, n: int) -> bytes:
        lines = [
            f"{first} radek {i} popisuje sondu, vrstvy a nalezy z vyzkumu.".encode("ascii")
            for i in range(1, n + 1)
        ]
        return _text_at(72, y, lines, size=11)

    running = _text_at(72, 700, [b"Archeologicky ustav Praha"], font="F2", size=11)
    page1 = b"\n".join(
        [
            running,
            _text_at(72, 670, [b"Zprava o vyzkumu"], font="F2", size=16),
            _text_at(72, 640, [b"1 Uvod"], font="F2", size=11),
            paragraph(620, "Uvodni", 8),
            _text_at(72, 490, [b"Lokalita a okolni krajina,"], font="F2", size=11),
            paragraph(470, "Popisny", 4),
            b"\n".join(
                [
                    b"BT",
                    b"/F2 11 Tf",
                    b"72 400 Td",
                    b"(Poznamka:) Tj /F1 11 Tf ( text pokracuje obycejnym pismem.) Tj",
                    b"ET",
                ]
            ),
        ]
    )
    bold_paragraph = [
        b"Tento odstavec je cely tucne, aby byl zdurazneny,",
        b"a pokracuje na druhem radku stejnym pismem",
        b"az do tretiho radku, kde konci teckou.",
    ]
    page2 = b"\n".join(
        [
            running,
            _text_at(72, 680, [b"2 Metodika"], font="F2", size=11),
            paragraph(660, "Metodicky", 8),
            _text_at(72, 530, bold_paragraph, font="F2", size=11),
            paragraph(480, "Dalsi", 4),
            _text_at(72, 410, [b"- Keramika a mazanice"], font="F2", size=11),
        ]
    )
    page3 = b"\n".join(
        [
            running,
            _text_at(72, 680, [b"3 Zaver"], font="F2", size=11),
            paragraph(660, "Zaverecny", 8),
        ]
    )
    return _build_pdf_ex([page1, page2, page3])


#: Czech capitals outside WinAnsi in a second subset (Č Ě Ř Ů), for `small_caps_pdf`.
FONT_CZECH_CAPS_SUBSET = (
    b"<< /Type /Font /Subtype /Type1 /BaseFont /ABCDEF+CzechCaps /FirstChar 128 /LastChar 131 "
    b"/Widths [722 667 722 722] "
    b"/Encoding << /Type /Encoding /Differences [128 /Ccaron /Ecaron /Rcaron /Uring] >> "
    b"/FontDescriptor << /Type /FontDescriptor /FontName /ABCDEF+CzechCaps /Flags 32 "
    b"/FontBBox [0 -207 1000 1000] /ItalicAngle 0 /Ascent 718 /Descent -207 /CapHeight 718 "
    b"/StemV 80 >> >>"
)


def small_caps_pdf() -> bytes:
    """Small capitals as Word and Distiller write them: a 10 pt capital, then 8 pt capitals.

    pdfplumber, grouping characters by size, split those words: "O BRÁZEK" 212 times in one
    AMČR report (#5). Lines: "OBRÁZEK 12", "TABULKA 3" and "SOUŘADNICOVÝ", whose `Ř` comes from
    a second font subset, must be whole words. "P VI a P IX" (one size, real spaces), "V" +
    space + 8 pt "PRUBEHU", and "KAPITOLA" with a 7 pt capital raised by `Ts` stay apart.
    """
    lines = [
        b"/F3 10 Tf (O) Tj /F3 8 Tf (BR\xc1ZEK) Tj /F3 10 Tf ( 12) Tj",
        b"/F3 10 Tf (T) Tj /F3 8 Tf (ABULKA) Tj /F3 10 Tf ( 3) Tj",
        b"/F3 10 Tf (S) Tj /F3 8 Tf (OU) Tj /F5 8 Tf <82> Tj /F3 8 Tf (ADNICOV\xdd) Tj",
        b"/F3 10 Tf (P VI a P IX) Tj",
        b"/F3 10 Tf (V ) Tj /F3 8 Tf (PRUBEHU) Tj",
        b"/F3 10 Tf (KAPITOLA) Tj /F3 7 Tf 4 Ts (A) Tj 0 Ts",
    ]
    blocks = []
    for i, line in enumerate(lines):
        blocks += [b"BT", f"1 0 0 1 72 {700 - 20 * i} Tm".encode("ascii"), line, b"ET"]
    return _build_pdf_ex(
        [b"\n".join(blocks)],
        fonts={"F3": FONT_WINANSI, "F5": FONT_CZECH_CAPS_SUBSET},
    )


def rotated_pdf() -> bytes:
    """Text on a 90° baseline: table headers set vertically, a caption along the page edge.

    pdfminer gives a rotated character its advance as its size, so pdfplumber made a word of
    nearly every character and the engine a line of each ("K_číslo" as K / _ / č / í s / l o:
    432 lines on 77 pages of one AMČR report, #5). A ruled 2x2 table has a top-to-bottom header
    "K_číslo" (its `č` from a second subset) and a bottom-to-top "Datace" over an upright row
    "12" / "Halstat"; a bottom-to-top caption "Obr. 18 Turnov" runs up the left edge beside an
    upright line. Each vertical run is one line, read in its direction.
    """
    cols = [72, 132, 252]
    rows = [700, 620, 600]
    page = b"\n".join(
        [
            *_ruled_grid(cols, rows),
            b"BT /F3 10 Tf 0 -1 1 0 100 690 Tm (K_) Tj /F4 10 Tf <80> Tj /F3 10 Tf (\xedslo) Tj ET",
            b"BT /F3 10 Tf 0 1 -1 0 196 630 Tm (Datace) Tj ET",
            _text_at(76, 606, [b"12"], size=10),
            _text_at(136, 606, [b"Halstat"], size=10),
            b"BT /F3 10 Tf 0 1 -1 0 50 380 Tm (Obr. 18 Turnov) Tj ET",
            _text_at(72, 420, [b"Text vedle popisku na okraji strany."]),
        ]
    )
    return _build_pdf_ex([page], fonts={"F3": FONT_WINANSI, "F4": FONT_CZECH_SUBSET})


# ── DOCX ─────────────────────────────────────────────────────────────────────

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML_DECL = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'

CONTENT_TYPES = XML_DECL + (
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
    '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
    "</Types>"
)

ROOT_RELS = XML_DECL + (
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
    '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
    "</Relationships>"
)

DOC_RELS = XML_DECL + (
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
    "</Relationships>"
)

STYLES = XML_DECL + (
    f'<w:styles xmlns:w="{W_NS}">'
    '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
    '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/>'
    '<w:basedOn w:val="Normal"/><w:pPr><w:outlineLvl w:val="0"/></w:pPr>'
    '<w:rPr><w:b/><w:sz w:val="32"/></w:rPr></w:style>'
    "</w:styles>"
)

#: Fixed dates. dcterms values are the DOCX equivalent of a PDF /CreationDate.
CORE_PROPS = XML_DECL + (
    "<cp:coreProperties "
    'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
    'xmlns:dc="http://purl.org/dc/elements/1.1/" '
    'xmlns:dcterms="http://purl.org/dc/terms/" '
    'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
    "<dc:title>Zpráva o sondě</dc:title>"
    "<dc:creator>ATRIUM test fixture</dc:creator>"
    '<dcterms:created xsi:type="dcterms:W3CDTF">1980-01-01T00:00:00Z</dcterms:created>'
    '<dcterms:modified xsi:type="dcterms:W3CDTF">1980-01-01T00:00:00Z</dcterms:modified>'
    "</cp:coreProperties>"
)


def _p(text: str, style: str | None = None) -> str:
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f'<w:p>{ppr}<w:r><w:t xml:space="preserve">{text}</w:t></w:r></w:p>'


def _cell(text: str, width: int = 4535) -> str:
    return (
        f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/></w:tcPr>'
        f'<w:p><w:r><w:t xml:space="preserve">{text}</w:t></w:r></w:p></w:tc>'
    )


def _document_xml() -> str:
    table = (
        "<w:tbl>"
        '<w:tblPr><w:tblW w:w="9070" w:type="dxa"/></w:tblPr>'
        '<w:tblGrid><w:gridCol w:w="4535"/><w:gridCol w:w="4535"/></w:tblGrid>'
        f"<w:tr>{_cell('Vrstva')}{_cell('Mocnost')}</w:tr>"
        f"<w:tr>{_cell('Ornice')}{_cell('30 cm')}</w:tr>"
        "</w:tbl>"
    )
    page_break = '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'
    body = (
        _p("Zpráva o sondě", style="Heading1")
        # Two runs in ONE paragraph: the adapter must emit these as one group_id, not two.
        + '<w:p><w:r><w:t xml:space="preserve">První odstavec, věta jedna. </w:t></w:r>'
        + '<w:r><w:t xml:space="preserve">První odstavec, věta dvě.</w:t></w:r></w:p>'
        + _p("Druhý odstavec s hřeby a kamením.")
        + table
        + page_break
        + _p("Třetí odstavec, už na druhé straně.")
        + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr>'
    )
    return XML_DECL + f'<w:document xmlns:w="{W_NS}"><w:body>{body}</w:body></w:document>'


def minimal_docx() -> bytes:
    """A .docx is a zip of XML parts; fixed entry order, fixed timestamps, a pinned
    create_system byte and no compression make it byte-reproducible, which no high-level
    writer will do for you."""
    parts = [
        ("[Content_Types].xml", CONTENT_TYPES),
        ("_rels/.rels", ROOT_RELS),
        ("docProps/core.xml", CORE_PROPS),
        ("word/_rels/document.xml.rels", DOC_RELS),
        ("word/document.xml", _document_xml()),
        ("word/styles.xml", STYLES),
    ]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=ZIP_COMPRESSION) as zf:
        for name, text in parts:
            info = zipfile.ZipInfo(name, date_time=ZIP_EPOCH)
            info.compress_type = ZIP_COMPRESSION
            info.create_system = ZIP_CREATE_SYSTEM
            info.external_attr = 0o600 << 16
            zf.writestr(info, text.encode("utf-8"))
    return buf.getvalue()


# ── DOCX: the #10 §9 parity fixtures (Issue #18, 2026-09-25) ─────────────────

R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
MC_NS = "http://schemas.openxmlformats.org/markup-compatibility/2006"
WPS_NS = "http://schemas.microsoft.com/office/word/2010/wordprocessingShape"
V_NS = "urn:schemas-microsoft-com:vml"
_CT = "application/vnd.openxmlformats-officedocument.wordprocessingml."
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"

RICH_CONTENT_TYPES = XML_DECL + (
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    f'<Override PartName="/word/document.xml" ContentType="{_CT}document.main+xml"/>'
    f'<Override PartName="/word/styles.xml" ContentType="{_CT}styles+xml"/>'
    f'<Override PartName="/word/footnotes.xml" ContentType="{_CT}footnotes+xml"/>'
    f'<Override PartName="/word/header1.xml" ContentType="{_CT}header+xml"/>'
    f'<Override PartName="/word/footer1.xml" ContentType="{_CT}footer+xml"/>'
    '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
    "</Types>"
)

RICH_DOC_RELS = XML_DECL + (
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    f'<Relationship Id="rId1" Type="{_REL}styles" Target="styles.xml"/>'
    f'<Relationship Id="rId2" Type="{_REL}footnotes" Target="footnotes.xml"/>'
    f'<Relationship Id="rId3" Type="{_REL}header" Target="header1.xml"/>'
    f'<Relationship Id="rId4" Type="{_REL}footer" Target="footer1.xml"/>'
    f'<Relationship Id="rId5" Type="{_REL}hyperlink" Target="https://example.org/katalog" TargetMode="External"/>'
    "</Relationships>"
)

#: Title by NAME (no outline level), a localized heading by NAME ("Nadpis 2", as a Czech
#: template defines it), and a character style that carries bold — heading and emphasis
#: detection has to follow the style chain, not just the paragraph's own properties.
RICH_STYLES = XML_DECL + (
    f'<w:styles xmlns:w="{W_NS}">'
    '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
    '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/>'
    '<w:basedOn w:val="Normal"/><w:rPr><w:sz w:val="56"/></w:rPr></w:style>'
    '<w:style w:type="paragraph" w:styleId="Nadpis2"><w:name w:val="Nadpis 2"/>'
    '<w:basedOn w:val="Normal"/><w:rPr><w:b/></w:rPr></w:style>'
    '<w:style w:type="character" w:styleId="Strong"><w:name w:val="Strong"/>'
    "<w:rPr><w:b/></w:rPr></w:style>"
    "</w:styles>"
)

RICH_FOOTNOTES = XML_DECL + (
    f'<w:footnotes xmlns:w="{W_NS}">'
    '<w:footnote w:type="separator" w:id="-1"><w:p><w:r><w:separator/></w:r></w:p></w:footnote>'
    '<w:footnote w:type="continuationSeparator" w:id="0"><w:p><w:r><w:continuationSeparator/>'
    "</w:r></w:p></w:footnote>"
    '<w:footnote w:id="1"><w:p><w:r><w:footnoteRef/></w:r>'
    '<w:r><w:t xml:space="preserve"> Katalog nálezů je uložen v archivu.</w:t></w:r></w:p></w:footnote>'
    "</w:footnotes>"
)

RICH_HEADER = XML_DECL + (
    f'<w:hdr xmlns:w="{W_NS}"><w:p><w:r><w:t>Archeologický ústav – nálezová zpráva</w:t></w:r>'
    "</w:p></w:hdr>"
)

#: "Strana " + a PAGE field. The field CODE (`instrText`) must not become text; its cached
#: RESULT ("1") is what a reader shows, so that is what the footer line carries.
RICH_FOOTER = XML_DECL + (
    f'<w:ftr xmlns:w="{W_NS}"><w:p><w:r><w:t xml:space="preserve">Strana </w:t></w:r>'
    '<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>'
    '<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>1</w:t></w:r>'
    '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p></w:ftr>'
)


def _rich_document_xml() -> str:
    """Everything the #10 §9 measurement found missing on the DOCX side, in one body.

    Pages: pageBreakBefore starts page 2; a nextPage section break starts page 3; Word's
    `lastRenderedPageBreak` inside a paragraph starts page 4 (the `auto` break mode shared
    with alto-postprocess #31), splitting that paragraph's two lines across the boundary.
    """
    textbox = (
        '<w:r><mc:AlternateContent><mc:Choice Requires="wps"><w:drawing><wps:wsp><wps:txbx>'
        "<w:txbxContent><w:p><w:r><w:t>Poznámka v rámečku.</w:t></w:r></w:p></w:txbxContent>"
        "</wps:txbx></wps:wsp></w:drawing></mc:Choice><mc:Fallback><w:pict><v:shape><v:textbox>"
        "<w:txbxContent><w:p><w:r><w:t>Poznámka v rámečku.</w:t></w:r></w:p></w:txbxContent>"
        "</v:textbox></v:shape></w:pict></mc:Fallback></mc:AlternateContent></w:r>"
    )
    merged_table = (
        "<w:tbl>"
        '<w:tblPr><w:tblW w:w="9070" w:type="dxa"/></w:tblPr>'
        '<w:tblGrid><w:gridCol w:w="4535"/><w:gridCol w:w="4535"/></w:tblGrid>'
        '<w:tr><w:tc><w:tcPr><w:tcW w:w="9070" w:type="dxa"/><w:gridSpan w:val="2"/></w:tcPr>'
        "<w:p><w:r><w:t>Nálezy</w:t></w:r></w:p></w:tc></w:tr>"
        f"<w:tr>{_cell('Keramika')}{_cell('12 ks')}</w:tr>"
        "</w:tbl>"
    )
    section_1 = (
        '<w:sectPr><w:headerReference w:type="default" r:id="rId3"/>'
        '<w:footerReference w:type="default" r:id="rId4"/>'
        '<w:type w:val="nextPage"/><w:pgSz w:w="11906" w:h="16838"/></w:sectPr>'
    )
    body = (
        _p("Hradiště u Horní Mezi", style="Title")
        + _p("Průběh výzkumu", style="Nadpis2")
        + '<w:p><w:r><w:rPr><w:rStyle w:val="Strong"/></w:rPr><w:t>Sonda II</w:t></w:r></w:p>'
        # Tracked insertion kept, tracked deletion dropped, hyperlink text kept, and a
        # footnote reference that must not turn into text of its own.
        + '<w:p><w:r><w:t xml:space="preserve">Nalezena </w:t></w:r>'
        + '<w:ins w:id="1" w:author="A" w:date="1980-01-01T00:00:00Z"><w:r><w:t>bronzová spona</w:t></w:r></w:ins>'
        + '<w:del w:id="2" w:author="A" w:date="1980-01-01T00:00:00Z"><w:r><w:delText>železný nůž</w:delText></w:r></w:del>'
        + '<w:r><w:t xml:space="preserve">, viz </w:t></w:r>'
        + '<w:hyperlink r:id="rId5"><w:r><w:t>katalog</w:t></w:r></w:hyperlink>'
        + '<w:r><w:t>.</w:t></w:r><w:r><w:footnoteReference w:id="1"/></w:r></w:p>'
        # A soft line break: two lines, ONE paragraph group.
        + "<w:p><w:r><w:t>První řádek</w:t><w:br/><w:t>Druhý řádek</w:t></w:r></w:p>"
        # An outline level set directly on the paragraph (level 2 = heading 3).
        + '<w:p><w:pPr><w:outlineLvl w:val="2"/></w:pPr><w:r><w:t>Dílčí závěr</w:t></w:r></w:p>'
        + f"<w:p><w:r><w:t>Kotva rámečku.</w:t></w:r>{textbox}</w:p>"
        + "<w:p><w:pPr><w:pageBreakBefore/></w:pPr><w:r><w:t>Druhá strana začíná zde.</w:t></w:r></w:p>"
        + merged_table
        + f"<w:p><w:pPr>{section_1}</w:pPr><w:r><w:t>Konec první sekce.</w:t></w:r></w:p>"
        + '<w:p><w:r><w:t xml:space="preserve">Text třetí strany </w:t></w:r>'
        + "<w:r><w:lastRenderedPageBreak/><w:t>pokračuje na čtvrté.</w:t></w:r></w:p>"
        + _p("Závěr.")
        + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr>'
    )
    return XML_DECL + (
        f'<w:document xmlns:w="{W_NS}" xmlns:r="{R_NS}" xmlns:mc="{MC_NS}" '
        f'xmlns:wps="{WPS_NS}" xmlns:v="{V_NS}"><w:body>{body}</w:body></w:document>'
    )


def _zip_parts(parts: List[Tuple[str, str]]) -> bytes:
    """The deterministic zip writer `minimal_docx` uses, for the fixtures below."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=ZIP_COMPRESSION) as zf:
        for name, text in parts:
            info = zipfile.ZipInfo(name, date_time=ZIP_EPOCH)
            info.compress_type = ZIP_COMPRESSION
            info.create_system = ZIP_CREATE_SYSTEM
            info.external_attr = 0o600 << 16
            zf.writestr(info, text.encode("utf-8"))
    return buf.getvalue()


def rich_docx() -> bytes:
    """G3/G5 and the layout cues on the DOCX side: title and localized heading by style
    name, a direct outline level, bold through a character style, a tracked insertion and
    deletion, a hyperlink, a footnote, a soft line break, a text box (Choice + VML
    Fallback — its text must appear once), pageBreakBefore, a merged table cell, a
    nextPage section break with a header and a PAGE-field footer, and Word's
    lastRenderedPageBreak."""
    return _zip_parts(
        [
            ("[Content_Types].xml", RICH_CONTENT_TYPES),
            ("_rels/.rels", ROOT_RELS),
            ("docProps/core.xml", CORE_PROPS),
            ("word/_rels/document.xml.rels", RICH_DOC_RELS),
            ("word/document.xml", _rich_document_xml()),
            ("word/styles.xml", RICH_STYLES),
            ("word/footnotes.xml", RICH_FOOTNOTES),
            ("word/header1.xml", RICH_HEADER),
            ("word/footer1.xml", RICH_FOOTER),
        ]
    )


def bare_docx() -> bytes:
    """G4: minimal.docx's parts with NO Override for word/document.xml.

    The main part then falls back to `<Default Extension="xml">`, i.e. application/xml —
    what alto-postprocess's `CTX000000010.docx` looks like. Word, LibreOffice and mammoth
    open it (the package relationship names the main part); python-docx refuses it with
    "not a Word file".
    """
    content_types = CONTENT_TYPES.replace(
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-'
        'officedocument.wordprocessingml.document.main+xml"/>',
        "",
    )
    assert content_types != CONTENT_TYPES
    return _zip_parts(
        [
            ("[Content_Types].xml", content_types),
            ("_rels/.rels", ROOT_RELS),
            ("docProps/core.xml", CORE_PROPS),
            ("word/_rels/document.xml.rels", DOC_RELS),
            ("word/document.xml", _document_xml()),
            ("word/styles.xml", STYLES),
        ]
    )


# ── #9: office documents rendered for their pages, and the text-only inputs ──

WP_NS = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
PIC_NS = "http://schemas.openxmlformats.org/drawingml/2006/picture"
EMU_PER_INCH = 914400


def _png(width: int, height: int, shade: int) -> bytes:
    """A flat grey PNG. Its pixels are deflated at level 0 (stored blocks), whose bytes do not
    depend on the zlib build, so the fixture stays reproducible."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return (
            struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)
        )

    raw = b"".join(b"\x00" + bytes([shade]) * width for _ in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)  # 8-bit greyscale
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 0))
        + chunk(b"IEND", b"")
    )


def _picture(rel_id: str, name: str, width_in: float, height_in: float, pic_id: int) -> str:
    cx, cy = int(width_in * EMU_PER_INCH), int(height_in * EMU_PER_INCH)
    return (
        f'<w:p><w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">'
        f'<wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{pic_id}" name="{name}"/>'
        f'<a:graphic><a:graphicData uri="{PIC_NS}"><pic:pic>'
        f'<pic:nvPicPr><pic:cNvPr id="{pic_id}" name="{name}"/><pic:cNvPicPr/></pic:nvPicPr>'
        f'<pic:blipFill><a:blip r:embed="{rel_id}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
        f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
        f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
        "</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>"
    )


_PICTURE_CONTENT_TYPES = CONTENT_TYPES.replace(
    '<Default Extension="xml" ContentType="application/xml"/>',
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Default Extension="png" ContentType="image/png"/>',
)
_PICTURE_DOC_RELS = DOC_RELS.replace(
    "</Relationships>",
    f'<Relationship Id="rId9" Type="{_REL}image" Target="media/picture.png"/></Relationships>',
)


def _picture_docx(body: str, png: bytes) -> bytes:
    document = XML_DECL + (
        f'<w:document xmlns:w="{W_NS}" xmlns:r="{R_NS}" xmlns:wp="{WP_NS}" '
        f'xmlns:a="{A_NS}" xmlns:pic="{PIC_NS}"><w:body>{body}'
        '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" w:header="567" '
        'w:footer="567" w:gutter="0"/></w:sectPr></w:body></w:document>'
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=ZIP_COMPRESSION) as zf:
        for name, data in (
            ("[Content_Types].xml", _PICTURE_CONTENT_TYPES.encode("utf-8")),
            ("_rels/.rels", ROOT_RELS.encode("utf-8")),
            ("docProps/core.xml", CORE_PROPS.encode("utf-8")),
            ("word/_rels/document.xml.rels", _PICTURE_DOC_RELS.encode("utf-8")),
            ("word/document.xml", document.encode("utf-8")),
            ("word/styles.xml", STYLES.encode("utf-8")),
            ("word/media/picture.png", png),
        ):
            info = zipfile.ZipInfo(name, date_time=ZIP_EPOCH)
            info.compress_type = ZIP_COMPRESSION
            info.create_system = ZIP_CREATE_SYSTEM
            info.external_attr = 0o600 << 16
            zf.writestr(info, data)
    return buf.getvalue()


_PAGE_BREAK = '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'


def _textbox_run(
    text: str, x_in: float, y_in: float, width_in: float, height_in: float, shape_id: int
) -> str:
    """A text box floating over the page at (`x_in`, `y_in`) from the page's corner: DrawingML as
    Word writes it (`wp:anchor`, `wps:wsp` with `txBox`), and the VML fallback. A run, to sit in
    the paragraph it is anchored to; its text is object text, not running text."""
    cx, cy = int(width_in * EMU_PER_INCH), int(height_in * EMU_PER_INCH)
    x, y = int(x_in * EMU_PER_INCH), int(y_in * EMU_PER_INCH)
    content = f'<w:txbxContent><w:p><w:r><w:t xml:space="preserve">{text}</w:t></w:r></w:p></w:txbxContent>'
    return (
        '<w:r><mc:AlternateContent><mc:Choice Requires="wps"><w:drawing>'
        '<wp:anchor distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="2" '
        'behindDoc="0" locked="0" layoutInCell="1" allowOverlap="1">'
        '<wp:simplePos x="0" y="0"/>'
        f'<wp:positionH relativeFrom="page"><wp:posOffset>{x}</wp:posOffset></wp:positionH>'
        f'<wp:positionV relativeFrom="page"><wp:posOffset>{y}</wp:posOffset></wp:positionV>'
        f'<wp:extent cx="{cx}" cy="{cy}"/><wp:effectExtent l="0" t="0" r="0" b="0"/><wp:wrapNone/>'
        f'<wp:docPr id="{shape_id}" name="Popisek {shape_id}"/><wp:cNvGraphicFramePr/>'
        f'<a:graphic><a:graphicData uri="{WPS_NS}"><wps:wsp><wps:cNvSpPr txBox="1"/>'
        f'<wps:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
        '<a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill></wps:spPr>'
        f"<wps:txbx>{content}</wps:txbx>"
        '<wps:bodyPr rot="0" vert="horz" wrap="square" lIns="91440" tIns="45720" rIns="91440" '
        'bIns="45720" anchor="t"><a:noAutofit/></wps:bodyPr></wps:wsp></a:graphicData></a:graphic>'
        "</wp:anchor></w:drawing></mc:Choice><mc:Fallback><w:pict>"
        f'<v:shape style="position:absolute;margin-left:{x_in * 72:g}pt;margin-top:{y_in * 72:g}pt;'
        f"width:{width_in * 72:g}pt;height:{height_in * 72:g}pt;mso-position-horizontal-relative:page;"
        f'mso-position-vertical-relative:page"><v:textbox>{content}</v:textbox></v:shape>'
        "</w:pict></mc:Fallback></mc:AlternateContent></w:r>"
    )


#: The text of objects_pages.docx's text box, alone on its page.
TEXTBOX_TEXT = "Poznámka v rámečku: fotografie budou doplněny později."


def scan_page_docx() -> bytes:
    """A report with a scanned page pasted in as a picture: page 2 has no text, only the
    picture (6.5 x 9.5 in on A4); pages 1 and 3 have text. Page 2 goes to the ATR, and the whole
    document with it, as a PDF page without text does (atrium-project#84 decision 3); the picture
    is a `figure` block (decision 6)."""
    body = (
        _p("Nálezová zpráva", style="Heading1")
        + _p("Na následující straně je naskenovaný plán sondy.")
        + _PAGE_BREAK
        + _picture("rId9", "plan.png", 6.5, 9.5, 1)
        + _PAGE_BREAK
        + _p("Závěr: sonda byla zasypána.")
    )
    return _picture_docx(body, _png(32, 48, 96))


#: A paragraph long enough to wrap onto several lines of an A4 page.
_LONG_PARAGRAPH = (
    "Sonda II byla položena v severní části zkoumané plochy a odkryla souvrství o mocnosti "
    "přibližně jednoho metru. Pod ornicí následovala hnědá hlinitá vrstva s četnými zlomky "
    "keramiky, mazanice a zvířecích kostí, v jejíž bázi se rýsoval obrys zahloubeného objektu. "
    "Výplň objektu tvořila tmavá humózní hlína s uhlíky, ze které pochází soubor nálezů "
    "datovaný předběžně do mladší doby bronzové."
)


def photo_text_docx() -> bytes:
    """One page: a long paragraph, a photo (3 x 2 in) and a short paragraph. The page has good
    text, so it does not go to the ATR for its photo (#9, point 5)."""
    body = (
        _p(_LONG_PARAGRAPH)
        + _picture("rId9", "foto.png", 3.0, 2.0, 1)
        + _p("Obr. 1: Pohled na sondu II od jihu.")
    )
    return _picture_docx(body, _png(30, 20, 160))


# ── v2.0.0-beta: equations, SmartArt and charts read from the DOCX's own XML ──

M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
C_NS = "http://schemas.openxmlformats.org/drawingml/2006/chart"
DGM_NS = "http://schemas.openxmlformats.org/drawingml/2006/diagram"
DSP_NS = "http://schemas.microsoft.com/office/drawing/2008/diagram"
_DRAWINGML = "application/vnd.openxmlformats-officedocument.drawingml."

OBJECTS_CONTENT_TYPES = CONTENT_TYPES.replace(
    "</Types>",
    f'<Override PartName="/word/charts/chart1.xml" ContentType="{_DRAWINGML}chart+xml"/>'
    f'<Override PartName="/word/diagrams/data1.xml" ContentType="{_DRAWINGML}diagramData+xml"/>'
    '<Override PartName="/word/diagrams/drawing1.xml" '
    'ContentType="application/vnd.ms-office.drawingml.diagramDrawing+xml"/>'
    "</Types>",
)

OBJECTS_DOC_RELS = DOC_RELS.replace(
    "</Relationships>",
    f'<Relationship Id="rId20" Type="{_REL}chart" Target="charts/chart1.xml"/>'
    f'<Relationship Id="rId21" Type="{_REL}diagramData" Target="diagrams/data1.xml"/>'
    '<Relationship Id="rId22" Type="http://schemas.microsoft.com/office/2007/relationships/'
    'diagramDrawing" Target="diagrams/drawing1.xml"/>'
    "</Relationships>",
)


def _m(text: str) -> str:
    return f"<m:r><m:t>{text}</m:t></m:r>"


#: S = πr² inline, and a display equation: x = (-b ± √(b² - 4ac)) / 2a.
_INLINE_EQUATION = (
    "<m:oMath>" + _m("S=π") + f"<m:sSup><m:e>{_m('r')}</m:e><m:sup>{_m('2')}</m:sup></m:sSup>"
    "</m:oMath>"
)
_DISPLAY_EQUATION = (
    "<m:oMathPara><m:oMath>"
    + _m("x=")
    + "<m:f><m:num>"
    + _m("-b±")
    + '<m:rad><m:radPr><m:degHide m:val="1"/></m:radPr><m:deg/><m:e>'
    + f"<m:sSup><m:e>{_m('b')}</m:e><m:sup>{_m('2')}</m:sup></m:sSup>"
    + _m("-4ac")
    + "</m:e></m:rad></m:num><m:den>"
    + _m("2a")
    + "</m:den></m:f></m:oMath></m:oMathPara>"
)

#: The three nodes of a SmartArt process, with the connector and presentation points a data part
#: also holds (they carry no text).
_SMARTART_NODES = ("Výkop sondy", "Dokumentace profilu", "Odběr vzorků")

OBJECTS_SMARTART_DATA = XML_DECL + (
    f'<dgm:dataModel xmlns:dgm="{DGM_NS}" xmlns:a="{A_NS}" xmlns:dsp="{DSP_NS}" xmlns:r="{R_NS}">'
    '<dgm:ptLst><dgm:pt modelId="{00000000-0000-0000-0000-000000000000}" type="doc">'
    "<dgm:prSet/><dgm:spPr/><dgm:t><a:bodyPr/><a:p><a:endParaRPr/></a:p></dgm:t></dgm:pt>"
    + "".join(
        f'<dgm:pt modelId="{{00000000-0000-0000-0000-00000000000{n}}}"><dgm:prSet/><dgm:spPr/>'
        f"<dgm:t><a:bodyPr/><a:lstStyle/><a:p><a:r><a:t>{text}</a:t></a:r></a:p></dgm:t></dgm:pt>"
        for n, text in enumerate(_SMARTART_NODES, start=1)
    )
    + '<dgm:pt modelId="{00000000-0000-0000-0000-000000000009}" type="parTrans"><dgm:prSet/>'
    "<dgm:spPr/><dgm:t><a:bodyPr/><a:p><a:endParaRPr/></a:p></dgm:t></dgm:pt>"
    "</dgm:ptLst><dgm:cxnLst/><dgm:bg/><dgm:whole/>"
    '<dgm:extLst><a:ext uri="http://schemas.microsoft.com/office/drawing/2008/diagram">'
    '<dsp:dataModelExt relId="rId22" minVer="http://schemas.openxmlformats.org/drawingml/2006/diagram"/>'
    "</a:ext></dgm:extLst></dgm:dataModel>"
)

#: The diagram as Word draws it, which LibreOffice renders: one box per node, side by side.
OBJECTS_SMARTART_DRAWING = XML_DECL + (
    f'<dsp:drawing xmlns:dsp="{DSP_NS}" xmlns:dgm="{DGM_NS}" xmlns:a="{A_NS}"><dsp:spTree>'
    '<dsp:nvGrpSpPr><dsp:cNvPr id="0" name=""/><dsp:cNvGrpSpPr/></dsp:nvGrpSpPr><dsp:grpSpPr/>'
    + "".join(
        f'<dsp:sp modelId="{{10000000-0000-0000-0000-00000000000{n}}}">'
        f'<dsp:nvSpPr><dsp:cNvPr id="{n}" name=""/><dsp:cNvSpPr/></dsp:nvSpPr>'
        f'<dsp:spPr><a:xfrm><a:off x="{(n - 1) * 1900000}" y="0"/><a:ext cx="1800000" cy="900000"/>'
        '</a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
        '<a:solidFill><a:srgbClr val="DDDDDD"/></a:solidFill></dsp:spPr>'
        '<dsp:txBody><a:bodyPr wrap="square" anchor="ctr"/><a:lstStyle/>'
        f'<a:p><a:pPr algn="ctr"/><a:r><a:rPr lang="cs-CZ" sz="1200"><a:solidFill><a:srgbClr val="000000"/>'
        f"</a:solidFill></a:rPr><a:t>{text}</a:t></a:r></a:p></dsp:txBody>"
        f'<dsp:txXfrm><a:off x="{(n - 1) * 1900000}" y="0"/><a:ext cx="1800000" cy="900000"/>'
        "</dsp:txXfrm></dsp:sp>"
        for n, text in enumerate(_SMARTART_NODES, start=1)
    )
    + "</dsp:spTree></dsp:drawing>"
)


def _str_cache(values: Sequence[str]) -> str:
    points = "".join(f'<c:pt idx="{i}"><c:v>{v}</c:v></c:pt>' for i, v in enumerate(values))
    return f'<c:strCache><c:ptCount val="{len(values)}"/>{points}</c:strCache>'


def _num_cache(values: Sequence[float]) -> str:
    points = "".join(f'<c:pt idx="{i}"><c:v>{v}</c:v></c:pt>' for i, v in enumerate(values))
    return f'<c:numCache><c:formatCode>General</c:formatCode><c:ptCount val="{len(values)}"/>{points}</c:numCache>'


def _rich(text: str) -> str:
    return f"<c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:r><a:t>{text}</a:t></a:r></a:p></c:rich></c:tx>"


_CHART_CATEGORIES = ("Keramika", "Kosti", "Mazanice")


def _chart_series(index: int, name: str, values: Sequence[float]) -> str:
    return (
        f'<c:ser><c:idx val="{index}"/><c:order val="{index}"/>'
        f"<c:tx><c:strRef><c:f>List1!$B${index + 1}</c:f>{_str_cache([name])}</c:strRef></c:tx>"
        f"<c:cat><c:strRef><c:f>List1!$A$2:$A$4</c:f>{_str_cache(_CHART_CATEGORIES)}</c:strRef></c:cat>"
        f"<c:val><c:numRef><c:f>List1!$B$2:$B$4</c:f>{_num_cache(values)}</c:numRef></c:val></c:ser>"
    )


#: A bar chart: a title, two series, three text categories, two axis titles, and numbers.
OBJECTS_CHART = XML_DECL + (
    f'<c:chartSpace xmlns:c="{C_NS}" xmlns:a="{A_NS}" xmlns:r="{R_NS}"><c:chart>'
    f'<c:title>{_rich("Nálezy podle sond")}<c:overlay val="0"/></c:title>'
    '<c:autoTitleDeleted val="0"/><c:plotArea><c:layout/>'
    '<c:barChart><c:barDir val="col"/><c:grouping val="clustered"/><c:varyColors val="0"/>'
    + _chart_series(0, "Sonda I", (12, 5, 3))
    + _chart_series(1, "Sonda II", (7, 9, 1))
    + '<c:axId val="111"/><c:axId val="222"/></c:barChart>'
    '<c:catAx><c:axId val="111"/><c:scaling><c:orientation val="minMax"/></c:scaling>'
    f'<c:delete val="0"/><c:axPos val="b"/><c:title>{_rich("Druh nálezu")}</c:title>'
    '<c:crossAx val="222"/></c:catAx>'
    '<c:valAx><c:axId val="222"/><c:scaling><c:orientation val="minMax"/></c:scaling>'
    f'<c:delete val="0"/><c:axPos val="l"/><c:title>{_rich("Počet kusů")}</c:title>'
    '<c:crossAx val="111"/></c:valAx></c:plotArea>'
    '<c:legend><c:legendPos val="r"/></c:legend><c:plotVisOnly val="1"/></c:chart></c:chartSpace>'
)


def _inline_graphic(uri: str, inner: str, pic_id: int, width_in: float, height_in: float) -> str:
    cx, cy = int(width_in * EMU_PER_INCH), int(height_in * EMU_PER_INCH)
    return (
        f'<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">'
        f'<wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{pic_id}" name="Objekt {pic_id}"/>'
        f'<a:graphic><a:graphicData uri="{uri}">{inner}</a:graphicData></a:graphic>'
        "</wp:inline></w:drawing></w:r>"
    )


def objects_docx() -> bytes:
    """An equation inline and one on its own line, a SmartArt process of three nodes (its data
    part, and the drawing LibreOffice renders) and a bar chart (title, axis titles, two series,
    three text categories): text that lives outside WordprocessingML runs, on one A4 page."""
    smartart = _inline_graphic(
        DGM_NS,
        f'<dgm:relIds xmlns:dgm="{DGM_NS}" r:dm="rId21" r:lo="" r:qs="" r:cs=""/>',
        1,
        6.0,
        1.2,
    )
    chart = _inline_graphic(C_NS, f'<c:chart xmlns:c="{C_NS}" r:id="rId20"/>', 2, 5.5, 3.0)
    body = (
        _p("Výpočty a přehledy", style="Heading1")
        + '<w:p><w:r><w:t xml:space="preserve">Plocha sondy je </w:t></w:r>'
        + _INLINE_EQUATION
        + '<w:r><w:t xml:space="preserve"> podle poloměru.</w:t></w:r></w:p>'
        + f"<w:p>{_DISPLAY_EQUATION}</w:p>"
        + _p("Postup výzkumu:")
        + f"<w:p>{smartart}</w:p>"
        + _p("Přehled nálezů:")
        + f"<w:p>{chart}</w:p>"
        + _p("Konec přehledu.")
    )
    document = XML_DECL + (
        f'<w:document xmlns:w="{W_NS}" xmlns:r="{R_NS}" xmlns:wp="{WP_NS}" '
        f'xmlns:a="{A_NS}" xmlns:m="{M_NS}"><w:body>{body}'
        '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" w:header="567" '
        'w:footer="567" w:gutter="0"/></w:sectPr></w:body></w:document>'
    )
    return _zip_parts(
        [
            ("[Content_Types].xml", OBJECTS_CONTENT_TYPES),
            ("_rels/.rels", ROOT_RELS),
            ("docProps/core.xml", CORE_PROPS),
            ("word/_rels/document.xml.rels", OBJECTS_DOC_RELS),
            ("word/document.xml", document),
            ("word/styles.xml", STYLES),
            ("word/charts/chart1.xml", OBJECTS_CHART),
            ("word/diagrams/data1.xml", OBJECTS_SMARTART_DATA),
            ("word/diagrams/drawing1.xml", OBJECTS_SMARTART_DRAWING),
        ]
    )


#: objects_pages.docx's header: a ruled paragraph with a small logo, repeated on every page.
_RULED_HEADER = (
    '<w:p><w:pPr><w:pBdr><w:bottom w:val="single" w:sz="8" w:space="1" w:color="000000"/></w:pBdr></w:pPr>'
    + '<w:r><w:t xml:space="preserve">Archeologický ústav – příloha zprávy </w:t></w:r>'
    + "</w:p>"
)


def objects_pages_docx() -> bytes:
    """Six A4 pages under a ruled running header with a small logo on every page: what an office
    page holds decides whether it goes to the ATR (atrium-project#84 decision 3, the PDF rule: a
    page with no text of its own that shows a picture):

    1. a picture only (a pasted scan), under the header → the ATR, a `figure` block;
    2. a table only → its own text;
    3. a chart only (its titles and series are its text) → its own text, a `figure` block;
    4. a text box only → its own text;
    5. nothing: the header's rule and logo alone → `empty`;
    6. running text → its own text.
    """
    logo = _picture("rId11", "logo.png", 0.6, 0.3, 50)
    header = XML_DECL + (
        f'<w:hdr xmlns:w="{W_NS}" xmlns:r="{R_NS}" xmlns:wp="{WP_NS}" xmlns:a="{A_NS}" '
        f'xmlns:pic="{PIC_NS}">{_RULED_HEADER}{logo}</w:hdr>'
    )
    table = (
        "<w:tbl>"
        '<w:tblPr><w:tblW w:w="9070" w:type="dxa"/><w:tblBorders>'
        '<w:top w:val="single" w:sz="4"/><w:bottom w:val="single" w:sz="4"/>'
        '<w:insideH w:val="single" w:sz="4"/><w:insideV w:val="single" w:sz="4"/>'
        "</w:tblBorders></w:tblPr>"
        '<w:tblGrid><w:gridCol w:w="4535"/><w:gridCol w:w="4535"/></w:tblGrid>'
        f"<w:tr>{_cell('Objekt')}{_cell('Datace')}</w:tr>"
        f"<w:tr>{_cell('Jáma 12')}{_cell('Halštat')}</w:tr>"
        f"<w:tr>{_cell('Žlab 3')}{_cell('Laténe')}</w:tr>"
        "</w:tbl>"
    )
    chart = _inline_graphic(C_NS, f'<c:chart xmlns:c="{C_NS}" r:id="rId20"/>', 2, 5.5, 3.0)
    body = (
        _picture("rId9", "sken.png", 6.0, 8.0, 1)
        + _PAGE_BREAK
        + table
        + _PAGE_BREAK
        + f"<w:p>{chart}</w:p>"
        + _PAGE_BREAK
        + "<w:p>"
        + _textbox_run(TEXTBOX_TEXT, 1.5, 3.0, 5.0, 0.6, 7)
        + "</w:p>"
        + _PAGE_BREAK
        + _PAGE_BREAK
        + _p("Závěrečné shrnutí výzkumu na šesté straně.")
        + '<w:sectPr><w:headerReference w:type="default" r:id="rId10"/>'
        '<w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" w:header="567" '
        'w:footer="567" w:gutter="0"/></w:sectPr>'
    )
    document = XML_DECL + (
        f'<w:document xmlns:w="{W_NS}" xmlns:r="{R_NS}" xmlns:wp="{WP_NS}" '
        f'xmlns:a="{A_NS}" xmlns:pic="{PIC_NS}" xmlns:mc="{MC_NS}" xmlns:wps="{WPS_NS}" '
        f'xmlns:v="{V_NS}"><w:body>{body}</w:body></w:document>'
    )
    content_types = _PICTURE_CONTENT_TYPES.replace(
        "</Types>",
        f'<Override PartName="/word/charts/chart1.xml" ContentType="{_DRAWINGML}chart+xml"/>'
        f'<Override PartName="/word/header1.xml" ContentType="{_CT}header+xml"/></Types>',
    )
    doc_rels = DOC_RELS.replace(
        "</Relationships>",
        f'<Relationship Id="rId9" Type="{_REL}image" Target="media/picture.png"/>'
        f'<Relationship Id="rId10" Type="{_REL}header" Target="header1.xml"/>'
        f'<Relationship Id="rId20" Type="{_REL}chart" Target="charts/chart1.xml"/>'
        "</Relationships>",
    )
    header_rels = XML_DECL + (
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="rId11" Type="{_REL}image" Target="media/logo.png"/>'
        "</Relationships>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=ZIP_COMPRESSION) as zf:
        for name, data in (
            ("[Content_Types].xml", content_types.encode("utf-8")),
            ("_rels/.rels", ROOT_RELS.encode("utf-8")),
            ("docProps/core.xml", CORE_PROPS.encode("utf-8")),
            ("word/_rels/document.xml.rels", doc_rels.encode("utf-8")),
            ("word/_rels/header1.xml.rels", header_rels.encode("utf-8")),
            ("word/document.xml", document.encode("utf-8")),
            ("word/styles.xml", STYLES.encode("utf-8")),
            ("word/header1.xml", header.encode("utf-8")),
            ("word/charts/chart1.xml", OBJECTS_CHART.encode("utf-8")),
            ("word/media/picture.png", _png(32, 44, 90)),
            ("word/media/logo.png", _png(12, 6, 40)),
        ):
            info = zipfile.ZipInfo(name, date_time=ZIP_EPOCH)
            info.compress_type = ZIP_COMPRESSION
            info.create_system = ZIP_CREATE_SYSTEM
            info.external_attr = 0o600 << 16
            zf.writestr(info, data)
    return buf.getvalue()


def sample_txt() -> bytes:
    return (
        "Nálezová zpráva\n"
        "Sonda II odkryla vrstvu ornice\n"
        "a pod ní hnědou hlinitou vrstvu.\n"
        "\n"
        "Nalezeny zlomky keramiky a kosti.\n"
        "\f"
        "Příloha 1: soupis nálezů.\n"
    ).encode("utf-8")


def sample_csv() -> bytes:
    return (
        "id;text;datace;poznamka\n"
        '1;Zlomek okraje hrnce;HB;"nalezen v sondě II, vrstva 2"\n'
        "2;Zvířecí kost;;\n"
        "3;Mazanice;HB;s otisky prutů\n"
    ).encode("utf-8")


def sample_tsv() -> bytes:
    return ("id\ttext\tdatace\n1\tZlomek okraje hrnce\tHB\n2\tZvířecí kost\t\n").encode("utf-8")


def sample_json() -> bytes:
    data = {
        "akce": "C-202212345",
        "sonda": {"nazev": "Sonda II", "hloubka_cm": 110},
        "nalezy": [
            {"popis": "Zlomek okraje hrnce", "pocet": 3},
            {"popis": "Zvířecí kost\nz výplně objektu", "pocet": 1},
        ],
    }
    return json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")


_SML = (
    'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
)


def _xlsx_cell(ref: str, value: object, style: int = 0, kind: str = "") -> str:
    """One SpreadsheetML cell: an inline string, or a value with its type and style."""
    if isinstance(value, str) and not kind:
        return f'<c r="{ref}" t="inlineStr"><is><t>{value}</t></is></c>'
    s = f' s="{style}"' if style else ""
    t = f' t="{kind}"' if kind else ""
    if isinstance(value, tuple):  # (formula, cached value)
        return f'<c r="{ref}"{s}{t}><f>{value[0]}</f><v>{value[1]}</v></c>'
    return f'<c r="{ref}"{s}{t}><v>{value}</v></c>'


def _xlsx_sheet(rows: List[List[object]]) -> str:
    """Rows of (value, style, type) or plain values; None leaves the cell out."""
    out = []
    for r, row in enumerate(rows, 1):
        cells = []
        for c, cell in enumerate(row):
            if cell is None:
                continue
            value, style, kind = (
                cell if isinstance(cell, tuple) and len(cell) == 3 else (cell, 0, "")
            )
            cells.append(_xlsx_cell(f"{'ABCDEFGHIJKL'[c]}{r}", value, style, kind))
        out.append(f'<row r="{r}">{"".join(cells)}</row>')
    return f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet {_SML}><sheetData>{"".join(out)}</sheetData></worksheet>'


def sample_xlsx() -> bytes:
    """A sheet of find records as AMČR receives them: the numbers and dates are the content
    (atrium-digital-convert#9). Styles: 1 `0.00`, 2 `#,##0`, 3 `0%`, 4 numFmt 14 (the locale's
    short date), 5 `d.m.yyyy`, 6 `h:mm`. 44270 is 2021-03-15 in the 1900 date system."""
    # fmt: off
    nalezy = _xlsx_sheet([
        ["Sonda", "Nález", "Počet", "Hloubka (m)", "Plocha (cm²)", "Podíl", "Datum výzkumu",
         "Datum zápisu", "Čas", "Ověřeno", "Celkem"],
        ["S3", "Zlomek okraje hrnce", (12, 0, ""), (1.5, 1, ""), (12345, 2, ""), (0.25, 3, ""),
         (44270, 4, ""), (44271, 5, ""), (0.5625, 6, ""), (1, 0, "b"), (("C2*2", 24), 0, "")],
        ["S4", "Zvířecí kost", (3, 0, ""), (0.3, 1, ""), None, None, None, None, None, (0, 0, "b")],
    ])
    # fmt: on
    souradnice = _xlsx_sheet([["Bod", "X", "Y"], ["B1", (-744123.45, 1, ""), (-1043210.5, 1, "")]])
    styles = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet {_SML}>'
        '<numFmts count="1"><numFmt numFmtId="164" formatCode="d\\.m\\.yyyy"/></numFmts>'
        '<fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills count="2"><fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill></fills>'
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="7"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        + "".join(
            f'<xf numFmtId="{n}" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
            for n in (2, 3, 9, 14, 164, 20)
        )
        + '</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
        "</styleSheet>"
    )
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    sheet_ct = "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"
    return _zip_parts(
        [
            (
                "[Content_Types].xml",
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                '<Default Extension="xml" ContentType="application/xml"/>'
                '<Override PartName="/xl/workbook.xml" '
                'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                f'<Override PartName="/xl/worksheets/sheet1.xml" ContentType="{sheet_ct}"/>'
                f'<Override PartName="/xl/worksheets/sheet2.xml" ContentType="{sheet_ct}"/>'
                '<Override PartName="/xl/styles.xml" '
                'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                "</Types>",
            ),
            (
                "_rels/.rels",
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                f'<Relationship Id="rId1" Type="{rel}/officeDocument" Target="xl/workbook.xml"/>'
                "</Relationships>",
            ),
            (
                "xl/workbook.xml",
                f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook {_SML}><sheets>'
                '<sheet name="Nálezy" sheetId="1" r:id="rId1"/>'
                '<sheet name="Souřadnice" sheetId="2" state="hidden" r:id="rId2"/>'
                "</sheets></workbook>",
            ),
            (
                "xl/_rels/workbook.xml.rels",
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                f'<Relationship Id="rId1" Type="{rel}/worksheet" Target="worksheets/sheet1.xml"/>'
                f'<Relationship Id="rId2" Type="{rel}/worksheet" Target="worksheets/sheet2.xml"/>'
                f'<Relationship Id="rId3" Type="{rel}/styles" Target="styles.xml"/>'
                "</Relationships>",
            ),
            ("xl/styles.xml", styles),
            ("xl/worksheets/sheet1.xml", nalezy),
            ("xl/worksheets/sheet2.xml", souradnice),
        ]
    )


# ── driver ───────────────────────────────────────────────────────────────────

# ── PDF: Dana's review of the AMČR samples (atrium-digital-convert#5, 2026-12-08) ──────────


def _image_at(x: float, y: float, w: float, h: float) -> bytes:
    """Draw /Im1 with its lower-left corner at (x, y), scaled to w x h pt."""
    return f"q {w} 0 0 {h} {x} {y} cm /Im1 Do Q".encode("ascii")


def shadow_heading_pdf() -> bytes:
    """Letters doubled by a shadowed font (#5, 12-08; CTX200802472 p. 201 in Dana's review).

    Line 1 is a 20 pt bold heading with a grey drop shadow 3.2 pt down and right, painted first. Its
    wide letters overlap their shadow by more than half and were read once already; its narrow ones
    ("i", "l") overlap by less and came out doubled. The offset every letter shares with its shadow
    reads them once. Line 2 is a doubled header font: each letter followed by a copy 0.8 of a letter
    to its right, on its baseline ("oobbddoobbnnee"), read letter pair by letter pair. Every letter of
    "obdobne" is 556/1000 em wide in Helvetica, so the pairs stay pairs. Line 3 is body text with real
    double letters ("Hall", "Mississippi", "1100") that stays as it is.
    """
    shadow = (
        b"0.6 g\n" + _text_at(75.2, 696.8, [b"Hostivice ilustrace"], font="F2", size=20) + b"\n0 g"
    )
    heading = _text_at(72, 700, [b"Hostivice ilustrace"], font="F2", size=20)
    first = _text_at(72, 640, [b"obdobne"], size=20)
    copy = _text_at(80.9, 640, [b"obdobne"], size=20)
    body = _text_at(72, 580, [b"Hall a Mississippi 1100, Ottawa a Tallinn."], size=12)
    return _build_pdf_ex([b"\n".join([shadow, heading, first, copy, body])])


def split_picture_pdf() -> bytes:
    """One photo as four tiles, and what else a page draws (#5, 12-08: "1 photo = 1 image").

    The photo is four 100 x 80 pt tiles that touch (as a photo's tiles do, 12-10): one picture of
    four images. A second photo stands 58 pt to the right: a picture of its own. A 30 pt logo in the
    top corner covers 0.2 % of the page: under FIGURE_MIN_IMAGE_SHARE, no picture. A 16 pt icon is
    no picture at any share.
    Inside the tiled photo are a label ("A1", left out) and a legend line long and in words (kept);
    the caption below the photo and the paragraph above it are the page's text.
    """
    tiles = [_image_at(x, y, 100, 80) for x in (72, 172) for y in (400, 480)]
    parts = [
        _text_at(72, 700, [b"Zprava o vyzkumu. Na obrazku jsou sondy a profily."]),
        *tiles,
        _image_at(330, 420, 150, 120),
        _image_at(540, 740, 30, 30),
        _image_at(40, 40, 16, 16),
        _text_at(180, 500, [b"A1"], size=8),
        _text_at(76, 410, [b"Legenda: zlute plochy jsou zahloubene objekty"], size=7),
        _text_at(72, 380, [b"Obr. 1 Sonda 3, pohled od severu."], size=10),
    ]
    return _build_pdf_ex([b"\n".join(parts)])


def structure_pdf() -> bytes:
    """Captions, list items and footnotes (#5, 12-10). Page 1: body text at 11 pt with a footnote
    reference (a 7 pt "1" raised by `Ts` right after a word); a list of three "- " items, the second
    wrapped onto an indented line; a lone "- " line further down (one marker line is no list); a
    photo with "Obr. 1 ..." just below it (its caption) and "1 m" beside it (no label: no caption);
    a sentence "Obr. 2 ukazuje ..." far from any picture (no caption); at the bottom, in 8 pt, "1 ..."
    (its reference is above: a footnote) and "2 ..." (the next number: a footnote too). Page 2: body
    text and, at the bottom in 8 pt, a legend "1 - novodoba navazka" with no reference: no footnote.
    """
    body = [
        b"Archeologicky vyzkum probehl v lete roku 2019 na plose budouci",
        b"stavby rodinneho domu. Odkryto bylo nekolik zahloubenych objektu",
        b"a vrstev, ktere byly zdokumentovany kresebne i fotograficky.",
    ]
    note_ref = b"\n".join(
        [
            b"BT",
            b"/F1 11 Tf",
            b"72 646 Td",
            b"(Nalezy byly predany do muzea) Tj /F1 7 Tf 4 Ts (1) Tj 0 Ts /F1 11 Tf ( v Jicine.) Tj",
            b"ET",
        ]
    )
    items = [
        _text_at(72, 616, [b"- 1 x valoun kremene; NK."], size=11),
        _text_at(72, 602, [b"- 2 x zlomky drtidel z pevneho piskovce, oba s otlucenou"], size=11),
        _text_at(80, 588, [b"hranou a stopami pouziti."], size=11),
        _text_at(72, 574, [b"- 15 x belavy kremenec; NK."], size=11),
    ]
    lone = _text_at(72, 540, [b"- jen jedna radka s pomlckou na zacatku."], size=11)
    photo = _image_at(150, 330, 300, 180)
    caption = _text_at(150, 314, [b"Obr. 1 Sonda 3, pohled od severu."], size=10)
    scale = _text_at(460, 335, [b"1 m"], size=9)
    later = _text_at(72, 270, [b"Obr. 2 ukazuje situaci po skryvce ornice v sonde 4."], size=11)
    notes = [
        _text_at(72, 90, [b"1 Muzeum a galerie v Jicine, prirustkove cislo 12/2019."], size=8),
        _text_at(72, 79, [b"2 Za pomoc pri vyzkumu dekuji kolegum z muzea."], size=8),
    ]
    first = b"\n".join(
        [
            _text_at(72, 730, [b"Nalezova zprava"], size=16),
            _text_at(72, 690, body, size=11, leading=14),
            note_ref,
            *items,
            lone,
            photo,
            caption,
            scale,
            later,
            *notes,
        ]
    )
    second = b"\n".join(
        [
            _text_at(72, 700, body + body, size=11, leading=14),
            _text_at(72, 90, [b"1 - novodoba navazka"], size=8),
        ]
    )
    return _build_pdf_ex([first, second])


def vector_plan_pdf() -> bytes:
    """A plan drawn as vectors (#5, 12-08; CTX202100048 pp. 52-53 in the demo samples).

    A quadrilateral with slanted sides, curves, a polyline and a diagonal line make one drawing over
    59 % of the page, and every word of the page is inside it: a figure-only page. Its 6 pt labels,
    dimensions and codes are left out; its title is kept as words, and with it, as the three longest
    lines, the coordinate line and the object number.
    """
    drawing = [
        b"0.5 w",
        b"60 120 m 552 140 l 540 700 l 70 680 l h S",
        b"150 300 m 200 400 250 350 300 450 c S",
        b"320 250 m 380 300 420 200 480 260 c S",
        b"100 500 m 160 560 l 220 520 l S",
        b"400 500 m 500 620 l S",
    ]
    labels = [
        _text_at(x, y, [text], size=6)
        for x, y, text in (
            (120, 200, b"A1"),
            (480, 200, b"B2"),
            (300, 160, b"15,30"),
            (260, 600, b"+0,000"),
            (420, 450, b"S-2"),
            (110, 420, b"R3"),
        )
    ]
    words = [
        _text_at(150, 660, [b"Plan sondy 3, situace vykopu a profily"], size=9),
        _text_at(300, 128, [b"M 1:50 / JTSK 744 123,45 / 1 045 678,90"], size=7),
        _text_at(250, 520, [b"Obj. 500 a 501"], size=8),
    ]
    return _build_pdf_ex([b"\n".join(drawing + labels + words)])


def logo_title_pdf() -> bytes:
    """A title page (#5, 12-08: pictures on title pages that hold none). A large title and a
    subtitle over a background image that fills the page, and a 40 pt logo in its corner: the
    background is over FIGURE_MAX_PAGE_SHARE and the logo under FIGURE_MIN_PAGE_SHARE, so the page
    shows no picture; its text is its own."""
    return _build_pdf_ex(
        [
            b"\n".join(
                [
                    FULL_PAGE_IMAGE,
                    _image_at(60, 720, 40, 40),
                    _text_at(100, 450, [b"NALEZOVA ZPRAVA"], font="F2", size=36),
                    _text_at(100, 400, [b"Archeologicky vyzkum v Hostivici, 2019"], size=14),
                ]
            )
        ]
    )


def _thin_frame(x: float, y: float, w: float, h: float, width: float = 0.5) -> bytes:
    """A border drawn as four filled rectangles `width` thick (as Word and Acrobat draw photo
    borders and table grids): ruled lines, not strokes (#5, 12-09)."""
    return (
        f"{x - width} {y - width} {width} {h + 2 * width} re f "
        f"{x + w} {y - width} {width} {h + 2 * width} re f "
        f"{x} {y + h} {w} {width} re f "
        f"{x} {y - width} {w} {width} re f"
    ).encode("ascii")


def chart_frame_pdf() -> bytes:
    """A chart in its drawn frame (CTX200802472 pp. 242-243 in Dana's notes, #5 12-09). The plot is
    an image; its values lie on it, its axis label, tick and title between the image and the
    unfilled frame drawn around it alone. The frame is the chart's: all five are its text. The
    caption below the frame and the paragraph above are the page's."""
    parts = [
        _text_at(72, 700, [b"Vysledky analyzy obilek."]),
        b"0.4 w 90 350 360 300 re S",
        _image_at(130, 420, 280, 180),
        _text_at(200, 500, [b"47"], size=8),
        _text_at(330, 520, [b"55"], size=8),
        _text_at(140, 400, [b"jecmen obecny"], size=8),
        _text_at(108, 590, [b"60"], size=8),
        _text_at(150, 620, [b"Zastoupeni obilnin"], size=10),
        _text_at(90, 330, [b"Graf 3"], font="F2", size=11),
    ]
    return _build_pdf_ex([b"\n".join(parts)])


def plate_frame_pdf() -> bytes:
    """A plate (CTX201600915 p. 90, #5 12-09): one frame around two pictures and the label block of
    the finds. A frame holding more than one picture is no picture's: the labels are the page's."""
    parts = [
        b"0.4 w 60 200 492 520 re S",
        _image_at(80, 480, 200, 150),
        _image_at(330, 260, 200, 150),
        _text_at(80, 690, [b"negativ 28", b"depozit 139"], size=10),
        _text_at(290, 480, [b"1"], size=8),
        _text_at(540, 270, [b"2"], size=8),
    ]
    return _build_pdf_ex([b"\n".join(parts)])


def _circle(cx: float, cy: float, r: float) -> bytes:
    k = 0.5523 * r
    return (
        f"{cx + r} {cy} m {cx + r} {cy + k} {cx + k} {cy + r} {cx} {cy + r} c "
        f"{cx - k} {cy + r} {cx - r} {cy + k} {cx - r} {cy} c "
        f"{cx - r} {cy - k} {cx - k} {cy - r} {cx} {cy - r} c "
        f"{cx + k} {cy - r} {cx + r} {cy - k} {cx + r} {cy} c S"
    ).encode("ascii")


def plan_sheet_pdf() -> bytes:
    """A plan sheet (CTX200802472 p. 282, #5 12-09): 60 features drawn as circles inside a frame over
    two thirds of the page, their labels beside them, and the title block at the bottom of the frame.
    A drawing sheet: every label and the title block are the plan's text. The figure number above
    the frame is the page's."""
    features = [_circle(90 + 75 * (i % 6), 200 + 45 * (i // 6), 6) for i in range(60)]
    labels = [
        _text_at(100 + 75 * (i % 6), 196 + 45 * (i // 6), [f"K{i + 1}".encode("ascii")], size=6)
        for i in range(0, 60, 7)
    ]
    parts = [
        b"0.4 w 40 100 532 600 re S",
        b"0.3 w",
        *features,
        *labels,
        _text_at(300, 130, [b"Hostivice - Sadova 2004"], font="F2", size=12),
        _text_at(300, 114, [b"celkovy plan - nahled 1:500"], size=9),
        _text_at(480, 720, [b"Obr. A1"], font="F2", size=11),
    ]
    return _build_pdf_ex([b"\n".join(parts)])


def photo_pair_pdf() -> bytes:
    """A photo table (CTX201303221 p. 189, #5 12-09): two photos that touch, each in a border drawn
    as 0.5 pt filled rectangles, their captions beside them and in the corner between them. The
    photos are one picture; its box covers both captions, but they lie on neither photo: they are
    the page's. The label in the second photo is the picture's."""
    parts = [
        _image_at(72, 520, 300, 220),
        _thin_frame(72, 520, 300, 220),
        _image_at(330, 300, 220, 225),
        _thin_frame(330, 300, 220, 225),
        _text_at(
            390, 640, [b"1: Praha 5 - Lipence 2009-2010.", b"Objekt 35. Celkovy pohled."], size=10
        ),
        _text_at(
            120, 420, [b"2: Praha 5 - Lipence 2009-2010.", b"Objekt 36. Celkovy pohled."], size=10
        ),
        _text_at(480, 450, [b"36"], font="F2", size=12),
    ]
    return _build_pdf_ex([b"\n".join(parts)])


def grid_table_pdf() -> bytes:
    """A table of finds whose grid is drawn with grey 0.5 pt filled rectangles (CTX201400303
    p. 177, #5 12-09). Lines drawn as rectangles are rules: no picture, and every cell is the
    page's text."""
    rows = [
        (b"cislo", b"sonda", b"sektor", b"SJ"),
        (b"338", b"2 (S profil)", b"10", b"130"),
        (b"342", b"2", b"SV", b"178"),
        (b"344", b"2 (S profil)", b"8,9", b"126"),
        (b"345", b"2 (S profil)", b"8,9", b"126"),
    ]
    xs, top, row_h = (72, 172, 302, 402, 502), 640, 22
    grid = [b"0.6 g"]
    for i in range(len(rows) + 1):
        grid.append(f"{xs[0]} {top - i * row_h} {xs[-1] - xs[0]} 0.5 re f".encode("ascii"))
    for x in xs:
        grid.append(f"{x} {top - len(rows) * row_h} 0.5 {len(rows) * row_h} re f".encode("ascii"))
    grid.append(b"0 g")
    cells = [
        _text_at(xs[j] + 4, top - (i + 1) * row_h + 7, [text], size=9)
        for i, row in enumerate(rows)
        for j, text in enumerate(row)
    ]
    return _build_pdf_ex([b"\n".join(grid + cells)])


def title_strips_pdf() -> bytes:
    """A title page (CTX201400303 p. 1, #5 12-09): a map, and under it the report's metadata, each
    row of it drawn over an image strip of its own. A strip its text covers a quarter or more of is
    the text's background: the metadata is the page's text, the map alone the picture, and the town
    name on the map its text."""
    rows = [
        b"Oznaceni vyzkumu (RMaG): ZAV 2012-03",
        b"Katastralni uzemi: Jicin [659541]",
        b"Okres: Jicin  Kraj: Kralovehradecky",
        b"Autor vyzkumu: Mgr. Radek Novak",
    ]
    parts = [_text_at(80, 740, [b"NALEZOVA ZPRAVA - svazek c. 1"], font="F2", size=18)]
    parts.append(_image_at(80, 420, 450, 300))
    parts.append(_text_at(300, 560, [b"JICIN"], font="F2", size=14))
    for i, row in enumerate(rows):
        y = 404 - 14 * i
        parts.append(_image_at(80, y, 300, 12))
        parts.append(_text_at(82, y + 2.5, [row], size=9))
    return _build_pdf_ex([b"\n".join(parts)])


def clipped_map_pdf() -> bytes:
    """A map cropped by its clipping path (CTX201800066 pp. 13 and 15, #5 12-09): placed over 400 x
    300 pt, shown over 300 x 200 pt. The caption lies on the cut-off part: the page's text. The
    label on the shown part is the map's."""
    parts = [
        b"q 72 400 300 200 re W n 400 0 0 300 72 300 cm /Im1 Do Q",
        _text_at(150, 500, [b"Sonda 1"], font="F2", size=10),
        _text_at(80, 350, [b"Mapa 3: Vyrez mapy ZM10 s vyznacenim lokality."], size=10),
    ]
    return _build_pdf_ex([b"\n".join(parts)])


def framed_photos_pdf() -> bytes:
    """Two photos shown through one frame on two pages (CTX202200566 pp. 42-56, #5 12-09): placed at
    different sizes, cut by the same clip to the same box. Two pictures, not a logo repeated at one
    place; each caption, on the cut-off part, is the page's."""
    pages = []
    for (w, h, x, y), caption in (
        ((400, 300, 72, 330), b"Obr. 1: Sonda 1, pohled od jihu."),
        ((360, 280, 90, 360), b"Obr. 2: Sonda 2, pohled od zapadu."),
    ):
        pages.append(
            b"\n".join(
                [
                    f"q 100 400 300 200 re W n {w} 0 0 {h} {x} {y} cm /Im1 Do Q".encode("ascii"),
                    _text_at(100, 380, [caption], size=10),
                ]
            )
        )
    return _build_pdf_ex(pages)


def _inline_image(x: float, y: float, w: float, h: float, shade: int) -> bytes:
    """A 2 x 2 grey image drawn inline (BI ... ID ... EI) at (x, y), scaled to w x h pt: each shade
    is a different image's data."""
    pixels = bytes([shade, shade + 1, shade + 2, shade + 3])
    head = f"q {w} 0 0 {h} {x} {y} cm BI /W 2 /H 2 /CS /G /BPC 8 ID ".encode("ascii")
    return head + pixels + b" EI Q"


def photo_plates_pdf() -> bytes:
    """Photo plates (CTX201703695 pp. 339-529, CTX201303221, CTX202200566; #5 12-10): three pages,
    each with a different photo at each of the template's two places and a caption under each, and
    the same banner (/Im1, 3.7 % of the page) at one place on every page. The photos are pictures;
    the banner is furniture."""
    pages = []
    for n in range(3):
        pages.append(
            b"\n".join(
                [
                    _image_at(156, 700, 300, 60),
                    _inline_image(72, 450, 230, 160, 16 + 32 * n),
                    _inline_image(322, 450, 230, 160, 32 + 32 * n),
                    _text_at(72, 435, [f"Obr. {2 * n + 1}: Sonda {n + 1}".encode("ascii")], size=9),
                    _text_at(
                        322, 435, [f"Obr. {2 * n + 2}: Sonda {n + 1}".encode("ascii")], size=9
                    ),
                ]
            )
        )
    return _build_pdf_ex(pages)


#: Helvetica's advance widths (per 1000 em; Adobe's metrics, as pdfminer has them), to lay out the
#: cells of `photo_list_pdf` exactly.
_HELVETICA = dict(
    zip(
        " .,:-0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
        [278, 278, 278, 278, 333, *[556] * 10]
        + [556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833]
        + [556, 556, 556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500]
        + [667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833]
        + [722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611],
        strict=True,
    )
)


def _width(text: str, size: float) -> float:
    return sum(_HELVETICA[ch] for ch in text) * size / 1000


def sparse_matrix_pdf() -> bytes:
    """A sparse ruled matrix and a ruled box round a caption (CTX201400303 p. 42 "Tabulka 4" and pp.
    169-177; CTX201303221's caption boxes; #5 12-10). The matrix, 8 rows by 12 columns, holds a
    header, the objects and 6 marks: 25 of its 96 cells, under the third a share of filled cells
    asked for. It is a table. The box (a photo's place over its caption) holds one text: no table,
    the caption stays in the text."""
    cols = [72 + 36 * i for i in range(13)]
    rows = [700 - 16 * i for i in range(9)]
    parts = [*_ruled_grid(cols, rows)]
    header = [
        "Objekt",
        "ker",
        "kost",
        "maz",
        "uhl",
        "kam",
        "sklo",
        "zel",
        "brus",
        "pres",
        "mince",
        "jine",
    ]
    for c, text in enumerate(header):
        parts.append(_text_at(cols[c] + 3, rows[0] - 12, [text.encode("ascii")], size=8))
    for r in range(1, 8):
        parts.append(_text_at(cols[0] + 3, rows[r] - 12, [f"Obj. {r}".encode("ascii")], size=8))
    for r, c in ((1, 1), (2, 3), (3, 2), (4, 7), (6, 5), (7, 10)):
        parts.append(_text_at(cols[c] + 15, rows[r] - 12, [b"x"], size=8))
    parts += [
        b"0.5 w 72 300 m 372 300 l S 72 400 m 372 400 l S 72 420 m 372 420 l S",
        b"72 300 m 72 420 l S 372 300 m 372 420 l S 222 400 m 222 420 l S",
        _text_at(78, 406, [b"Obr. 3: Sonda S2 od jihu."], size=8),
    ]
    return _build_pdf_ex([b"\n".join(parts)])


def photo_list_pdf() -> bytes:
    """A list of photographs without rules (CTX201900002 p. 30 in Dana's review; #5 12-10): six
    columns under a header of centred labels. The category is centred in its column, so its cells
    share no edge; one description is longer than 60 characters; one orientation runs 7.4 pt short
    of its plan, closer than a column gap, so the two read as one segment; one plan cell has a second
    line, and the last row has none. One 6 x 6 table, read row by row."""
    size = 8
    head = 700
    step = 20
    xs = {"foto": 40, "kat": 120, "popis": 175, "orient": 430, "plan": 525, "datum": 575}

    def centred(text: str, centre: float) -> float:
        return centre - _width(text, size) / 2

    parts = [_text_at(40, 740, [b"Popis fotografii vyzkumu."], size=10)]
    for text, x in (
        ("Foto", xs["foto"]),
        ("Kategorie", centred("Kategorie", xs["kat"])),
        ("Popis", centred("Popis", 290)),
        ("Orientace", xs["orient"]),
        ("Plany", xs["plan"]),
        ("Datum", xs["datum"]),
    ):
        parts.append(_text_at(x, head, [text.encode("ascii")], size=size))
    rows = [
        (
            "F01",
            "situacni",
            "Situace sondy S01 pred rozsirenim k jihu.",
            "pohled od jihu",
            ["P01"],
            "6.10.2017",
        ),
        (
            "F02",
            "pudorys",
            "Predzaklad obvodove zdi Z01 v sonde S01.",
            "pohled od jihu",
            ["P01"],
            "6.10.2017",
        ),
        (
            "F03",
            "rez",
            "Jizni cast rezu R01 v sonde S01 pred rozsirenim sondy k jihu.",
            "pohled od severozapadu",
            ["R01"],
            "9.10.2017",
        ),
        (
            "F04",
            "celkovy zaber",
            "Rez R02 v sonde S02.",
            "pohled od vychodu",
            ["P02", "R02"],
            "9.10.2017",
        ),
        ("F05", "zanr", "Archeologove nad sondou.", "pohled od jihu", [], "6.10.2017"),
    ]
    for r, (foto, kat, popis, orient, plans, datum) in enumerate(rows, 1):
        y = head - step * r
        parts += [
            _text_at(xs["foto"], y, [foto.encode("ascii")], size=size),
            _text_at(centred(kat, xs["kat"]), y, [kat.encode("ascii")], size=size),
            _text_at(xs["popis"], y, [popis.encode("ascii")], size=size),
            _text_at(xs["orient"], y, [orient.encode("ascii")], size=size),
            _text_at(xs["datum"], y, [datum.encode("ascii")], size=size),
        ]
        for k, plan in enumerate(plans):
            parts.append(_text_at(xs["plan"], y - 10 * k, [plan.encode("ascii")], size=size))
    parts.append(
        _text_at(40, head - step * 7, [b"Vsechny fotografie jsou ulozeny v archivu."], size=10)
    )
    return _build_pdf_ex([b"\n".join(parts)])


def label_values_pdf() -> bytes:
    """Label-value blocks (CTX201600915 p. 3, CTX201400303's title pages; #5 12-10). Page 1: a column
    of five labels ending with a colon, each value at a tab stop beside it, the last value on two
    lines; then two lines of two pairs each (label, value, label, value); then a title page's block:
    a pair, a label whose value is two lines set 7.5 pt above and below it (CTX201400303 p. 1), and a
    pair under it. Each label reads with its value. Page 2: two columns of prose, one left-column line ending with a colon beside a line of
    the right column: no label column, the columns read one after the other."""
    size = 10
    pairs = [
        ("Okres:", "Pardubice"),
        ("K. u.:", "Libisany"),
        ("Parc. c.:", "837/23"),
        ("Ulice:", "-"),
        ("Souradnice S-JTSK (y-x):", "647263, 1047353;"),
    ]
    parts = [_text_at(72, 760, [b"Zakladni udaje o akci"], size=14)]
    for r, (label, value) in enumerate(pairs):
        y = 720 - 16 * r
        parts.append(_text_at(72, y, [label.encode("ascii")], size=size))
        parts.append(_text_at(240, y, [value.encode("ascii")], size=size))
    parts.append(_text_at(240, 720 - 16 * 5, [b"647247, 1047360"], size=size))
    for r, (a, b, c, d) in enumerate(
        [
            ("Okres:", "Jicin", "Kraj:", "Kralovehradecky"),
            ("Autor:", "R. Novak", "Datum:", "duben 2013"),
        ]
    ):
        y = 600 - 16 * r
        for x, text in ((72, a), (150, b), (330, c), (400, d)):
            parts.append(_text_at(x, y, [text.encode("ascii")], size=size))
    for x, y, text in (
        (72, 540, b"Organizace:"),
        (240, 540, b"Muzeum v Jicine"),
        (240, 527.5, b"Mgr. R. Novak; Ing. L. Kovacikova;"),
        (72, 520, b"Autori zpravy:"),
        (240, 512.5, b"RNDr. J. Novak"),
        (72, 496, b"Datum NZ:"),
        (330, 496, b"8. listopadu 2013"),
    ):
        parts.append(_text_at(x, y, [text], size=size))
    first = b"\n".join(parts)
    left = [
        "Vyzkum probihal v lete roku",
        "dva tisice dvacet na plose",
        "Nalezy byly tyto:",
        "keramika, mazanice a kosti",
        "zvirat z mladsi doby",
        "kamenne a bronzove.",
    ]
    right = [
        "Druhy sloupec pokracuje",
        "popisem situace v sonde",
        "a vrstvy byly zdokumentovany",
        "kresebne i fotograficky",
        "podle platne metodiky",
        "archeologickeho vyzkumu.",
    ]
    second = b"\n".join(
        _text_at(x, 700 - 14 * r, [text.encode("ascii")], size=size)
        for column, x in ((left, 72), (right, 320))
        for r, text in enumerate(column)
    )
    return _build_pdf_ex([first, second])


def one_colour_pdf() -> bytes:
    """Images of one colour (CTX201006925's section layers, CTX200914045's coloured bars; #5 12-10).
    Page 1: a drawing of three curves with a stencil mask painted red as one of its layers and a
    grey image of one colour beside it: one picture, of vector strokes and fills, no raster. Page 2:
    a grey image and a white one, each of one colour, alone: no picture. Page 3: the two-tone /Im1
    alone, a picture."""
    drawing = b"\n".join(
        [
            b"0.5 w 100 500 m 160 640 220 520 300 650 c S",
            b"110 510 m 170 600 230 560 290 640 c S",
            b"120 505 m 180 580 240 540 280 600 c S",
            b"q 0.8 0.3 0.3 rg 150 0 0 60 120 520 cm BI /W 1 /H 1 /IM true /BPC 1 ID \x00 EI Q",
            b"q 40 0 0 40 305 560 cm BI /W 2 /H 2 /CS /G /BPC 8 ID @@@@ EI Q",
        ]
    )
    alone = b"\n".join(
        [
            b"q 150 0 0 100 100 500 cm BI /W 2 /H 2 /CS /G /BPC 8 ID @@@@ EI Q",
            b"q 100 0 0 50 300 300 cm BI /W 2 /H 2 /CS /G /BPC 8 ID \xff\xff\xff\xff EI Q",
        ]
    )
    return _build_pdf_ex([drawing, alone, _image_at(100, 500, 150, 100)])


def form_plan_pdf() -> bytes:
    """A plan placed as an embedded drawing (a Form XObject, #5 12-09): its strokes and its labels
    are the form's own objects. The label in the form's corner lies on no stroke, and is the plan's
    text by the form; the caption under the form is the page's."""
    form = b"\n".join(
        [
            b"0.5 w 50 50 m 250 60 l 240 150 l 60 140 l h S",
            b"80 80 m 120 120 160 90 200 130 c S",
            b"70 100 m 230 70 l S",
            _text_at(100, 100, [b"K12"], size=7),
            _text_at(180, 75, [b"Obj. 5"], size=7),
            _text_at(5, 185, [b"Sondy 2008"], size=7),
        ]
    )
    parts = [
        _text_at(72, 700, [b"Plan sondy je na obrazku."]),
        b"q 1 0 0 1 100 400 cm /Fm1 Do Q",
        _text_at(100, 380, [b"Obr. 2 Plan sondy"], size=10),
    ]
    return _build_pdf_ex([b"\n".join(parts)], forms={"Fm1": ("0 0 300 200", form)})


def rotated_clip_pdf() -> bytes:
    """A clipped image on a page turned by /Rotate 90 whose MediaBox does not start at 0 (#5,
    12-09): the clip, read by pypdfium2 before the turn, must land where pdfplumber reads the page.
    The label on the shown part is the image's; the one on the cut-off part is the page's."""
    parts = [
        b"q 150 450 200 150 re W n 300 0 0 300 100 400 cm /Im1 Do Q",
        _text_at(200, 500, [b"Sonda 7"], size=10),
        _text_at(110, 650, [b"Mapa 7"], size=10),
        _text_at(120, 200, [b"Text strany."], size=10),
    ]
    return _build_pdf_ex([b"\n".join(parts)], media_box="50 100 662 892", rotate=90)


BUILDERS = {
    "minimal.pdf": minimal_pdf,
    "enrichable.pdf": enrichable_pdf,
    "garbled.pdf": garbled_pdf,
    "minimal.docx": minimal_docx,
    "image_only.pdf": image_only_pdf,
    "blank_page.pdf": blank_page_pdf,
    "two_column.pdf": two_column_pdf,
    "ocr_layer.pdf": ocr_layer_pdf,
    "table.pdf": table_pdf,
    "rich.docx": rich_docx,
    "bare.docx": bare_docx,
    "font_switch.pdf": font_switch_pdf,
    "unmapped.pdf": unmapped_pdf,
    "stamped_scan.pdf": stamped_scan_pdf,
    "headings.pdf": headings_pdf,
    "small_caps.pdf": small_caps_pdf,
    "rotated.pdf": rotated_pdf,
    "bold_titles.pdf": bold_titles_pdf,
    "scan_page.docx": scan_page_docx,
    "scan_page.pdf": scan_page_pdf,
    "scan_page_rotated.pdf": scan_page_rotated_pdf,
    "scan_page_cropped.pdf": scan_page_cropped_pdf,
    "photo_text.docx": photo_text_docx,
    "sample.txt": sample_txt,
    "sample.csv": sample_csv,
    "sample.tsv": sample_tsv,
    "sample.json": sample_json,
    "sample.xlsx": sample_xlsx,
    "objects.docx": objects_docx,
    "objects_pages.docx": objects_pages_docx,
    "shadow_heading.pdf": shadow_heading_pdf,
    "split_picture.pdf": split_picture_pdf,
    "vector_plan.pdf": vector_plan_pdf,
    "logo_title.pdf": logo_title_pdf,
    "chart_frame.pdf": chart_frame_pdf,
    "plate_frame.pdf": plate_frame_pdf,
    "plan_sheet.pdf": plan_sheet_pdf,
    "photo_pair.pdf": photo_pair_pdf,
    "grid_table.pdf": grid_table_pdf,
    "title_strips.pdf": title_strips_pdf,
    "clipped_map.pdf": clipped_map_pdf,
    "framed_photos.pdf": framed_photos_pdf,
    "photo_plates.pdf": photo_plates_pdf,
    "sparse_matrix.pdf": sparse_matrix_pdf,
    "one_colour.pdf": one_colour_pdf,
    "photo_list.pdf": photo_list_pdf,
    "label_values.pdf": label_values_pdf,
    "structure.pdf": structure_pdf,
    "form_plan.pdf": form_plan_pdf,
    "rotated_clip.pdf": rotated_clip_pdf,
}

NOTES = {
    "minimal.pdf": "2 pages, 3 text blocks, no diacritics — happy path for bbox + group_id",
    "enrichable.pdf": "1 page, diacritic-free Czech archaeology — the LLM stage's input",
    "garbled.pdf": "WinAnsi declared over cp1250, no /ToUnicode — must trip decode-sanity",
    "minimal.docx": "heading + 2 paragraphs + 2x2 table + explicit page break",
    "image_only.pdf": "text page + image-only page + blank page — G1 needs_ocr; the blank page `blank` (D29)",
    "blank_page.pdf": "text page + blank verso + text page — the blank page routed `empty`, no ATR (D29)",
    "two_column.pdf": "2 pages, 2 columns, title, running header, page-number footer, roman labels",
    "ocr_layer.pdf": "page image + invisible (3 Tr) text on both pages — G7 OCR layer",
    "table.pdf": "ruled 3x2 table between two paragraphs",
    "rich.docx": "title/localized headings, ins/del, footnote, text box, header/footer, 4 pages",
    "bare.docx": "minimal.docx without the document.xml Override — G4 lenient open",
    "font_switch.pdf": "Czech letters from a second font subset mid-word; a Ts superscript (#5)",
    "unmapped.pdf": "codes StandardEncoding leaves undefined → (cid:N) → U+FFFD; both pages garbled: undecodable, lost letters (#5, again since 12-08)",
    "stamped_scan.pdf": "page number over a full-page image → none; text page; half-page image (#5)",
    "headings.pdf": "title, paragraphs and a table of smaller type; an OCR page's ',' — headings (#5)",
    "small_caps.pdf": "capitals then smaller capitals in one word; real spaces; a Ts capital (#5)",
    "rotated.pdf": "vertical table headers (ttb with a second subset, btt); a btt caption (#5)",
    "bold_titles.pdf": "bold section titles at the body size; bold lines that are not titles (#5)",
    "scan_page.docx": "text page, a page of one picture (a pasted scan), text page — the mixed DOCX: the picture page goes to the ATR, as a PDF page without text does (#84 decision 3); its picture a figure block (decision 6)",
    "scan_page.pdf": "text page, a page of one scanned picture, text page — the mixed PDF: only the picture page needs the ATR (#84 H4, H6)",
    "scan_page_rotated.pdf": "scan_page.pdf with its first text page turned by /Rotate 90: the displayed page the open ATR must measure too (#84, 13 December, answer 3)",
    "scan_page_cropped.pdf": "scan_page.pdf with its first text page cropped (/CropBox 540 x 720 pt): the displayed page the open ATR must measure too (#84, 13 December, answer 3)",
    "photo_text.docx": "a long paragraph, a photo, a caption on one page — visual lines; the page keeps its text, the photo a figure block (#9, #84 decision 6)",
    "sample.txt": "two paragraphs, a form feed, a second page — the textual workflow (#9)",
    "sample.csv": "a header row and rows with a text column among others — every column kept (#9)",
    "sample.tsv": "the CSV's rows as tab-separated values (#9)",
    "sample.json": "string values in objects and lists, with keys and numbers — every string kept (#9)",
    "sample.xlsx": "find records: counts, decimals, an area, a share, two dates, a time, a boolean, a formula, a hidden sheet — every cell as displayed (#9)",
    "objects.docx": "an inline and a display equation, a SmartArt of three nodes, a bar chart with titles, series and categories — read from the XML (v2.0.0-beta)",
    "objects_pages.docx": "a ruled header with a logo over six pages: a picture, a table, a chart, a text box, nothing, running text — only the picture page to the ATR, the fifth `empty`; figure blocks on the picture and chart pages (#84 decisions 3, 6)",
    "shadow_heading.pdf": "a heading over a drop shadow 3.2 pt off, a doubled header font as letter pairs, real double letters — each glyph read once (#5, 12-08)",
    "split_picture.pdf": "a photo as four tiles, a second photo, a corner logo, an icon; a label and a legend on the photo — two pictures, both lines the photo's text (#5, 12-08; 12-09)",
    "vector_plan.pdf": "a vector plan over most of the page, every word on it: every line the plan's text (#5, 12-08; 12-09)",
    "logo_title.pdf": "a title over a full-page background image, a corner logo — no picture (#5, 12-08)",
    "chart_frame.pdf": "a chart image in a drawn frame, its axis label, tick and title off the image inside the frame — all its text; the caption the page's (#5, 12-09)",
    "plate_frame.pdf": "one frame around two pictures and their labels — no picture's frame, the labels the page's (#5, 12-09)",
    "plan_sheet.pdf": "60 circles and their labels in a frame over two thirds of the page, a title block — a drawing sheet, all its text (#5, 12-09)",
    "photo_pair.pdf": "two touching photos in 0.5 pt rectangle borders, captions beside and between them — the captions the page's, the label the photo's (#5, 12-09)",
    "grid_table.pdf": "a table whose grid is grey 0.5 pt filled rectangles — no picture, every cell the page's (#5, 12-09)",
    "title_strips.pdf": "a map, and metadata rows each over an image strip — the strips the text's background, the map alone the picture (#5, 12-09)",
    "clipped_map.pdf": "an image cropped by its clip, the caption on the cut-off part — the page's; the label on the shown part the map's (#5, 12-09)",
    "framed_photos.pdf": "two photos placed at different sizes, shown through one frame on two pages — two pictures, not a repeat; the captions the page's (#5, 12-09)",
    "photo_plates.pdf": "three pages with a different photo at each of two template places and one banner repeated — six pictures, the banner furniture (#5, 12-10)",
    "one_colour.pdf": "a drawing with a stencil-mask layer and a one-colour image beside it; one-colour images alone; a two-tone image — fills, not rasters (#5, 12-10)",
    "sparse_matrix.pdf": "a ruled matrix with 25 of 96 cells filled and a ruled box round one caption — the matrix a table, the box none (#5, 12-10)",
    "photo_list.pdf": "an unruled list of photos: centred cells, a cell over 60 characters, two cells run together, a cell of two lines — one 6 x 6 table (#5, 12-10)",
    "label_values.pdf": "a column of labels with their values at a tab stop, a value of two lines, two rows of two pairs; two prose columns with one line ending in a colon — each label read with its value, the prose columns apart (#5, 12-10)",
    "structure.pdf": "a caption below a photo, a scale label beside it and a caption-like sentence far from it; a list of three items, one wrapped, and a lone dash line; a footnote with its raised reference and the next note, and a legend line without a reference — only the caption, the items and the two footnotes marked (#5, 12-10)",
    "form_plan.pdf": "a plan as a Form XObject with its labels, one on no stroke — all the plan's text by the form (#5, 12-09)",
    "rotated_clip.pdf": "a clipped image on a /Rotate 90 page with an offset MediaBox — the clip lands where pdfplumber reads (#5, 12-09)",
}


MANIFEST_NAME = "MANIFEST.json"

#: Fixture BYTES are not committed — only this generator and the manifest are. That is a
#: deliberate trade (no binaries in review), but it means the sha256s are inert unless
#: something regenerates and checks them; tests/test_digital_fixtures.py is what does.
DEFAULT_OUTDIR = Path(__file__).resolve().parent

#: THE canonical manifest: one fixed, committed, repo-relative path — `tests/fixtures/`,
#: alongside the other committed fixtures, NOT inside `digital/`.
#:
#: The original defect was that the generator wrote `outdir/MANIFEST.json` while the
#: committed manifest lived one directory up, so running the generator created a second
#: manifest git had never seen and left the committed one stale forever, read by nothing.
#: There are two ways to close that gap — move the committed file down, or make the
#: generator write where the committed file already is. This is the second, and it is the
#: better one for a reason beyond convenience:
#:
#: `--outdir` is a SCRATCH parameter. `--outdir /tmp/fx` means "put the bytes somewhere I can
#: poke at them", and it should never relocate the repo's canonical record of what those bytes
#: must be — otherwise `--verify --outdir /tmp/fx` silently verifies against a manifest it
#: just wrote, which is not a check at all. So the manifest path is now independent of
#: `--outdir` and overridable only by an explicit `--manifest`.
CANONICAL_MANIFEST = DEFAULT_OUTDIR.parent / MANIFEST_NAME


def build_all() -> Dict[str, bytes]:
    """Every fixture, generated in memory. The one source of truth for both modes."""
    return {name: build() for name, build in BUILDERS.items()}


def manifest_for(blobs: Dict[str, bytes]) -> Dict[str, Dict[str, object]]:
    return {
        name: {
            "sha256": hashlib.sha256(data).hexdigest(),
            "bytes": len(data),
            "note": NOTES[name],
        }
        for name, data in blobs.items()
    }


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Generate the deterministic digital-born golden fixtures for Issue #18.",
        epilog=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument(
        "--outdir",
        default=str(DEFAULT_OUTDIR),
        help="where to write/read the fixture BYTES. Scratch parameter — it does not move "
        "the canonical manifest (use --manifest for that).",
    )
    ap.add_argument(
        "--manifest",
        default=str(CANONICAL_MANIFEST),
        help=f"path to the committed manifest of sha256s (default: {CANONICAL_MANIFEST}).",
    )
    ap.add_argument(
        "--verify",
        action="store_true",
        help="regenerate in memory and fail on any drift from the manifest OR the on-disk bytes",
    )
    args = ap.parse_args(argv)
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    blobs = build_all()
    manifest = manifest_for(blobs)
    manifest_path = Path(args.manifest)

    if args.verify:
        drifted: List[str] = []
        # 1. Against the committed manifest. This is the check --verify advertised and did
        #    not perform: it only ever compared regenerated bytes to on-disk bytes, so with
        #    the fixtures absent (they are not committed) it compared nothing at all and the
        #    pinned sha256s were never read by any code path.
        if manifest_path.exists():
            recorded = json.loads(manifest_path.read_text(encoding="utf-8"))
            for name, entry in manifest.items():
                was = recorded.get(name)
                if was is None:
                    drifted.append(f"{name}: absent from {MANIFEST_NAME}")
                elif was.get("sha256") != entry["sha256"]:
                    drifted.append(
                        f"{name}: sha256 {was.get('sha256', '?')[:16]}… recorded, "
                        f"{entry['sha256'][:16]}… generated ({was.get('bytes')} -> {entry['bytes']} bytes)"
                    )
            for name in set(recorded) - set(manifest):
                drifted.append(f"{name}: in {MANIFEST_NAME} but no builder produces it")
        else:
            drifted.append(f"{manifest_path} is missing — nothing to verify against")

        # 2. Against any fixture bytes that happen to be on disk.
        for name, data in blobs.items():
            target = outdir / name
            if target.exists() and target.read_bytes() != data:
                drifted.append(f"{name}: on-disk bytes differ from the generator")

        if drifted:
            print("FIXTURE DRIFT:", file=sys.stderr)
            for line in drifted:
                print(f"  - {line}", file=sys.stderr)
            print(
                "\nIf the change is intended, regenerate and review the golden diffs "
                "deliberately:\n  python tests/fixtures/digital/make_fixtures.py",
                file=sys.stderr,
            )
            return 1
        print(f"fixtures and {MANIFEST_NAME} match the generator")
        return 0

    for name, data in blobs.items():
        (outdir / name).write_bytes(data)
        print(f"  {name:<14} {len(data):>6} bytes  {manifest[name]['sha256'][:16]}…")

    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {len(blobs)} fixtures to {outdir}")
    print(f"wrote {MANIFEST_NAME} to {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
