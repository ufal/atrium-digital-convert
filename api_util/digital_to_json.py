#!/usr/bin/env python3
"""
api_util/digital_to_json.py — born-digital documents → docproc (`atr/docproc-json`).

Every input takes one of two workflows (atrium-digital-convert#9):

  * **visual** — a document with pages, each given a text-layer verdict; a page whose text
    cannot be used is `needs_atr` and goes, with the whole document, to page-classification and
    the ATR. A PDF is read on its own pages by this repository's structural readers. An office
    document (DOCX, DOC, ODT, RTF) keeps its native text — DOCX with this repository's reader, ODT
    and RTF with the shared reader atrium-ocr-postprocess owns (`text_formats.py`, vendored; see
    `api_util/digital_text.py`), DOC through its LibreOffice DOCX — and takes its pages from a
    headless LibreOffice rendering (`api_util/office_render.py`): the native text is placed on the
    rendered pages (`api_util/render_place.py`), which gives it page numbers and boxes in pt. Its
    text is its own XML, read in full; a rendered page with no text of its own (no line outside its
    running header and footer) that shows a picture is `needs_atr` all the same, as a PDF page
    without text is: its text, if any, is in the picture (a pasted scan; atrium-project#84 decision
    3). Every picture a page shows is a `figure` block in the docproc (decision 6), and the pages
    with figure blocks go to page-classification beside the forced ones (decision 4). The rendered
    PDF is named in the paradata for every office document, not stored (decision 5), and is what the
    ATR and page-classification read (`--rendered-out`).
  * **textual** — text with no pages to render: spreadsheets, every non-empty cell as the sheet
    displays it (an ODS as its file stored it; an XLSX or XLS as LibreOffice displays it in
    cs-CZ, read as ODS, `api_util/digital_legacy.py`), and the text-only inputs (TXT, CSV, TSV,
    JSON), extracted as they are. Never the ATR; straight to scoring.

Images skip digital-convert and go to the ATR (H13). An AMČR seed's `source.sha512` is checked
against the bytes of the original before anything is read (`source_digest_mismatch`, see
`verify_seed_digest()`).

Since ARÚP's output contract of 12 November 2026 (atrium-project#84 §1) the output is docproc,
the layout format the ATR writes for scanned pages; since docproc 1.1 (the draft in
ARUP-CAS/aiscr-docs-pipeline#21) pages, blocks and lines, and every page's route, text-layer verdict and
reason in its routing (`api_util/docproc_writer.py`). digital-convert writes no record and refuses no
document: ocr-postprocess builds the record from docproc. The docproc of a document with pages that
need the ATR is an intermediate (`stored: false` in the paradata, H14): the pipeline forces those pages
and stores a docproc assembled one source per page.

Four layers, per §2 of llm-enrich's #18 plan (this repository's name before v1.0.0-beta; the plan was
not carried over to the new dev logs):

  A. **Extraction** — into the internal `DigitalDocument` (`api_util/digital_ir.py`).
     Three engines, chosen with `--engine`:

       * `light` (default): `api_util/digital_pdf.py` (pdfplumber + pypdfium2) for PDF,
         `api_util/digital_docx.py` (python-docx + lxml) for DOCX. MIT/BSD/Apache, no
         models, no network — `requirements_digital.txt`.
       * `docling` (opt-in, PDF only): `api_util/digital_docling.py` — Docling's layout and
         table models decide structure and reading order, the light engine's pdfplumber
         lines keep line-level geometry. For complex layouts, when accuracy is worth a
         torch stack — `requirements_digital_docling.txt`.
       * `docling-vlm` (research, PDF only): the same module — an end-to-end VLM (Granite
         Docling, MinerU, Nemotron Parse, …) reads the page images; its structure is laid
         over the light lines and its own text is never written —
         `requirements_digital_docling_vlm.txt`.

     Imported lazily, so the base install and the fast lane never pay for the heavy ones.
  B. **Normalization** — paragraph grouping from geometry, and the decode-sanity gate
     that turns "born-digital" into "born-digital and actually readable".
  C. **Serialization** — docproc (`api_util/docproc_writer.py`), and a record-shaped
     development dict (`development_dict()`) that the Markdown and `/describe` views read.
     No run data and no licence in either.
  D. **Validation & export** — the docproc is validated against the proposal schema
     (`schemas/docproc/`); a docproc that fails is never written. The run's paradata name
     the original read and the docproc written by SHA-512 (`record_run()`).

## Born-digital ≠ trustworthy text

The reason layer B exists at all. Issue #10's research pass found PDFs whose text layer
extracts *successfully* and *plausibly*, and is wrong: non-embedded WinAnsi Helvetica with
no `/ToUnicode` map, so CP1250 (Central European) bytes are read as CP1252 (Western).

    intended : Zpráva o sondě číslo 3. Nalezeny hřeby, vrstva ornice měla
    extracted: Zpráva o sondì èíslo 3. Nalezeny høeby, vrstva ornice mìla

No exception, no encoding error, no length change — and `Zpráva` survives intact, because
`á` sits at the same codepoint in both encodings. *Partially* correct output is what makes
this dangerous: a downstream reader has no signal that anything went wrong.

`CP1250_MISREADS` is derived from the two codecs at import time rather than typed out by
hand, so it is exactly the set of byte values where the two disagree *and* the CP1250
reading is a Czech letter — provably complete, and self-documenting about why `á`/`é` are
absent from it.

Detection feeds two outputs, and deliberately not a third:

  * the line flag **`decode:garbled`** (docproc `lines[].flags`; `decode:inverted` for mirrored
    text): the decode verdict, never a line category (D18 rule 2: categories are the record
    builder's), with the line's `decode_score`. `json_to_md` drops such a line from the Markdown
    view.
  * the page's route `atr` and its `reason` in docproc's routing (in the development dict
    `needs_ocr` and its reason) — the page goes to the ATR.
  * **Not** a silent repair. `decode_sanity()` returns the recovered string because it is
    the single most useful thing a human triaging the document can see, but this converter
    REPORTS; routing policy lives outside it. Rewriting text under the reader's feet would
    make the original's digest describe a document whose text no longer matches it.

The same hand-off carries three more page verdicts (Issue #18, 2026-09-25 — the #10 §9 gap
register): a page with no text layer but an image or vector paths on it (a scanned plate,
text drawn as curves), a text layer of U+FFFD/control characters (a subset font without
/ToUnicode; pdfminer's `(cid:N)` placeholders count, #5), and a text layer that is a prior OCR
run's invisible text over a page image. A page whose only text is its running header or footer,
over images that cover it, has no text layer either (#5). An office document's rendered page with
no text of its own (no line outside its running header and footer) that shows a picture goes to
the ATR too, by the same rule (atrium-project#84 decision 3, `_reason_picture_only`).
No document is refused for its pages (#84 §1): until #84 a PDF mostly of prior-OCR pages was
refused whole (`ocr_text_layer`).

## Layout cues (the #18 mapping table), as docproc carries them

  * pages — PDF pages (with their `/PageLabels`), an office document's rendered pages, a
    sheet, a form-feed section of a TXT; one page for a CSV, TSV or JSON;
  * blocks — PDF text blocks (per column), DOCX paragraphs (one block per page they reach), sheets,
    TXT paragraphs, JSON string values (the IR's `group_id`);
  * block types — `heading` with `level` (PDF: by size; DOCX: outline level or style name),
    `header`, `footer`, `footnote` (the IR's `region`), `paragraph`;
  * `table` blocks with `cellGrid` — DOCX tables and ruled PDF tables (Docling: any table);
  * line and block boxes, page sizes — PDF and rendered office documents.

## Coordinates

`$defs/bbox` is normative: **origin top-left, y increasing downwards**, in the unit named by
that page's `canvas.unit`. For pdfplumber that means `top`/`bottom` — never `y0`/`y1`, which
are PDF user space (origin bottom-left) and are the specific mistake the schema description
calls out. An office document's boxes are measured on its rendering, in the rendered PDF's
points. The textual workflow carries no box and no page size (the proposal schema allows it for
flow documents, ask 13).

## Exit codes

    0  docproc written
    2  a dependency is missing (advice printed, no traceback) — LibreOffice for an office
       document (DOCX, DOC, ODT, RTF) and an XLSX or XLS
    3  not an input this converter takes: unsupported format (an image among them), a seed
       whose source.sha512 is not the file's digest (source_digest_mismatch), or a
       --document-json seed that cannot be opened (invalid_record)
    4  the file is broken: empty, corrupt, encrypted, over the ZIP limits, a failed
       conversion or rendering, a reading that would skip content, or over a limit
       (MAX_PAGES, LIBREOFFICE_TIMEOUT_S, the ODF repeat cap)

Usage:
    python api_util/digital_to_json.py report.pdf --docproc-out report.docproc.json
    python api_util/digital_to_json.py report.docx --document-json seed.document.json --out-dir out/ \
        --rendered-out out/report.rendered.pdf
    python api_util/digital_to_json.py finds.csv --docproc-out finds.docproc.json
    python api_util/digital_to_json.py report.pdf --engine docling --paradata-dir paradata/
    DOCLING_VLM_MODEL=granite_docling_v2_500m python api_util/digital_to_json.py report.pdf \
        --engine docling-vlm --docling-ir-out ir/report.docling.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
import zipfile
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

# The vendored hub canonical modules live at the repo root; this file is in api_util/.
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

from api_util.describe_items import LayerInputError  # noqa: E402  (research: --layers)
from api_util.digital_ir import (  # noqa: E402  (re-exported: `d2j.DigitalLine` etc.)
    REGION_FOOTER,
    REGION_FOOTNOTE,
    REGION_HEADER,
    REGIONS,
    REPAIR_DOUBLED_GLYPHS,
    TEXT_LAYER_BLANK,
    TEXT_LAYER_DIGITAL,
    TEXT_LAYER_GARBLED,
    TEXT_LAYER_NONE,
    TEXT_LAYER_OCR,
    TEXT_LAYERS,
    DigitalDocument,
    DigitalInputError,
    DigitalLine,
    DigitalPage,
    DigitalTable,
    damaged_page_words,
    font_flags,
    in_table,
    is_inverted,
    missing_dependency,
    page_graphics,
    sha512_file,
    text_layer_of,
)
from atrium_document import (  # noqa: E402
    SCHEMA_VERSION,
    canonical_doc_id,
)
from atrium_limits import ContentLimitError, LimitExceeded  # noqa: E402

try:
    from atrium_paradata import (  # noqa: E402
        ORIGINAL_DISTRIBUTION,
        RENDERED_PDF_DISTRIBUTION,
        original_distribution,
    )
except ImportError:  # pragma: no cover - a bundle without the paradata module writes none
    RENDERED_PDF_DISTRIBUTION = "rendered-pdf"
    ORIGINAL_DISTRIBUTION = "original"

    def original_distribution(value: Any = None) -> str:
        return value or ORIGINAL_DISTRIBUTION


__all__ = [
    "REGION_FOOTER",
    "REGION_FOOTNOTE",
    "REGION_HEADER",
    "REGIONS",
    "TEXT_LAYER_BLANK",
    "TEXT_LAYER_DIGITAL",
    "TEXT_LAYER_GARBLED",
    "TEXT_LAYER_NONE",
    "TEXT_LAYER_OCR",
    "TEXT_LAYERS",
    "DigitalDocument",
    "DigitalInputError",
    "DigitalLine",
    "DigitalPage",
    "DigitalTable",
]

#: Kept for callers of the pre-split names.
_missing = missing_dependency
_font_flags = font_flags
_is_inverted = is_inverted

PROGRAM = "digital-convert"

#: `source.origin` values this converter writes. Both match an `ORIGIN_ORIGINATORS` prefix,
#: which is what routes the positional plane to this program. An origin the table has not
#: been taught makes `_assert_origin_consistent()` ABSTAIN rather than refuse — silently
#: switching §1a off for that document — so these strings are not cosmetic.
ORIGIN_PDF = "digital-born-pdf"
ORIGIN_DOCX = "digital-born-docx"

#: `--engine` values. `light` is the default and the only one the fast lane exercises.
#: `docling-vlm` (research, #5): an end-to-end VLM through Docling's VLM pipeline, its structure over
#: the light lines without its own text (`api_util/digital_docling.py`).
ENGINES: Tuple[str, ...] = ("light", "docling", "docling-vlm")
#: The engines that run Docling (PDF only).
DOCLING_ENGINES: Tuple[str, ...] = ("docling", "docling-vlm")

#: (`--docx-page-breaks` is gone since atrium-digital-convert#9: an office document's pages are its
#: rendering's; the native DOCX reading runs with explicit breaks only, `extract_docx()`.)

# ---------------------------------------------------------------------------
# Decode verdicts  (hub registry: atrium_vocab.DECODE_VERDICT_ORIGINATORS)
# ---------------------------------------------------------------------------
# The two verdicts this converter gives a line whose embedded text layer does not decode,
# and the only ones it gives. They are a system apart from line quality (D18 rules 2 and 3,
# atrium-project#84): carried as the docproc line flags `decode:garbled` and
# `decode:inverted` (`DECODE_FLAGS`), with the line's `decode_score`, never as a
# `lines[].categ` value (the record builder's five line-quality categories).
#
# The strings are TAKEN FROM the hub registry rather than typed here, so the declaration
# and the emission cannot drift apart unnoticed — but never at the cost of changing what
# this converter emits. `atrium_vocab.py` is a vendored copy and is legitimately absent
# in some execution contexts (a bare api_util/ next to a notebook, an image built before
# the vendor step), and a stale or re-ordered copy must not silently re-spell the
# contract. So the literals below are the floor: the registry is used only when it
# agrees with them, and a disagreement is REPORTED and then ignored. That follows the
# house idiom (atrium_document.py's origin check, alto-postprocess's text_util.py):
# abstain with a NOTE on stderr, never fatal. Silence means agreement.
_DECODE_FALLBACK: Tuple[str, ...] = ("garbled", "inverted")

try:
    from atrium_vocab import DECODE_VERDICT_ORIGINATORS as _VOCAB_DECODE_VERDICT_ORIGINATORS
except ImportError:  # registry not vendored here, or one from before 2026-11-16 — abstain
    _declared: Tuple[str, ...] = ()
else:
    _declared = tuple(sorted(_VOCAB_DECODE_VERDICT_ORIGINATORS.get(PROGRAM, ())))

if _declared and _declared != _DECODE_FALLBACK:
    print(
        f"[digital_to_json] NOTE - decode-verdict drift: this module emits "
        f"{list(_DECODE_FALLBACK)} but atrium_vocab declares {list(_declared)} for "
        f"originator {PROGRAM!r}. Emission is unchanged; reconcile the registry or this file.",
        file=sys.stderr,
    )

#: Sorted, so the comparison above and the unpacking here are order-independent — the
#: registry sorts its own verdicts the same way (`atrium_vocab.DECODE_VERDICTS`).
VERDICTS_EMITTED: Tuple[str, ...] = _declared if _declared == _DECODE_FALLBACK else _DECODE_FALLBACK

#: The two decode verdicts (`DigitalLine.decode`).
DECODE_GARBLED, DECODE_INVERTED = VERDICTS_EMITTED

#: How a verdict is spelled as a docproc line flag (`atrium_vocab.DECODE_FLAG_PREFIX`).
DECODE_FLAG_PREFIX = "decode:"

#: The line flags, `decode:garbled` and `decode:inverted` (`atrium_vocab.DECODE_FLAGS`).
DECODE_FLAGS: Tuple[str, ...] = tuple(DECODE_FLAG_PREFIX + verdict for verdict in VERDICTS_EMITTED)


def decode_flag(verdict: str) -> str:
    """The docproc line flag of a decode verdict: `garbled` → `decode:garbled`."""
    return DECODE_FLAG_PREFIX + verdict


#: Below this decode score a line is `garbled` — the density signal, for a line whose
#: diacritics are mostly wrong. (A decode threshold, whatever the historical name says: the
#: name is kept because ocr-postprocess's `text_formats.py` ports the rule and cites it.)
QUALITY_GARBAGE_BELOW = 0.90

#: ...and this many confusable characters condemn a line regardless of its length.
#:
#: A ratio ALONE provably cannot catch the real corruption. The observed line
#: "Zpráva o sondì èíslo 3. Nalezeny høeby, vrstva ornice mìla" carries 4 misreads across
#: 46 letters, which scores 0.913 — comfortably above any ratio cut loose enough not to
#: condemn clean text. Czech simply does not contain `ì`, `è`, `ø` or `ù`, so their presence
#: is not a density question: ONE may be a foreign word in a quotation, but TWO in a single
#: line is a systematic decode fault, which is exactly the shape of this failure.
#:
#: The two rules are kept separate rather than folded into one score because they answer
#: different questions — "how corrupt is this line?" (which `decode_score` must keep
#: reporting as a 0–1 axis) and "is this line trustworthy at all?".
GARBAGE_MIN_HITS = 2

#: Share of a line's visible characters that are U+FFFD or control / format / private-use /
#: unassigned code points above which the text layer does not decode at all — a subset font
#: without /ToUnicode. The threshold legacy `pdf_to_md` and alto-postprocess #31 use; the
#: JSON route had no such check, so switching the auto-convert to it would have regressed.
#: A glyph pdfminer cannot map arrives here as U+FFFD: the light engine turns its `(cid:N)`
#: placeholder into one (`digital_ir.unmapped_to_replacement`, #5), so a line whose glyphs are
#: mostly unmapped is `garbled`, and a line with a few (the letters outside WinAnsi of a font
#: without /ToUnicode) keeps them visible as U+FFFD without condemning its page.
GARBLE_CHAR_SHARE = 0.15

#: The default of `LOST_LETTER_WORD_SHARE` (tool_limits.py): a page whose words, its running header
#: and footer included (12-10), lose a letter to a glyph without a Unicode mapping (U+FFFD) in at
#: least this share, and in at least `LOST_LETTER_MIN_WORDS` words, needs the ATR
#: (`_reason_lost_letters`; #5, 12-08). Its lines decode, each under `GARBLE_CHAR_SHARE`, yet the
#: page's text is missing letters throughout.
LOST_LETTER_WORD_SHARE = 0.05
LOST_LETTER_MIN_WORDS = 2

#: The default of `LOST_LETTER_DOCUMENT_SHARE` (tool_limits.py): when at least this share of a PDF's
#: pages with a text layer are `garbled` (they do not decode, or they lose letters), every other page
#: of it with a text layer that holds a letter goes to the ATR too (`_assess_document`; #5, 12-10:
#: Dana asked for every page of CTX202000362, 76 of its 83 pages garbled; the next report of the 15
#: has 11 %). The others lost no letter (their fonts, a CID font and Consolas, map to Unicode); the
#: report is read by one engine rather than its last pages kept beside the ATR's reading of the rest.
#: Off by default since 12-16 (#5, ARUP-CAS/aiscr-docs-pipeline#22): the open ATR read the six table
#: pages it adds no better than the text layer, and lost the labels of a plan; the caller's routing
#: decides, and 0.5 is the setting that was tried.
LOST_LETTER_DOCUMENT_SHARE = 0.0

#: Captions of a PDF's figures and tables (#5, 12-10; `_mark_captions`): a block of at most
#: `CAPTION_MAX_LINES` lines that opens with a caption label and a number or a code ("Obr. 5",
#: "Obrázek 10:", "Tab. 01", "Foto 18:", "Obr. A1"), set directly below or above a figure or a table
#: of its page, within `CAPTION_MAX_GAP` of its line height and overlapping it across. On the 15 AMČR
#: reports 475 blocks; a label alone (a list of figures, a reference in the text) or the place alone
#: (a scale's "1 m", a plan's letter beside it) makes none.
CAPTION_LABEL = re.compile(
    r"^(?:Obr\.?|Obrázek|Tab\.?|Tabulka|Foto|Fotografie|Graf|Fig\.?|Figure)\s*(?:č\.\s*)?"
    r"(?:\d+|[IVXLC]+\b|[A-Z]\d+)"
)
CAPTION_MAX_LINES = 3
CAPTION_MAX_GAP = 1.5

#: List items of a PDF (#5, 12-10; `_mark_lists`): `LIST_MIN_ITEMS` or more lines that open, at one x,
#: with the same marker, one glyph that is no letter or digit ("–", "-", "•", a symbol font's bullet
#: in the private use area, U+FFFD) and a space before the item's text; each such line, with the lines
#: indented under it, is one item. A letter is no marker: Czech "o" opens sentences as well as Word's
#: second-level bullets.
LIST_MARKERS = "\ufffd\u2022\u25cf\u25aa\u25e6\u25a0\u2013-*\u00b7"
LIST_MIN_ITEMS = 2
#: Items lie within this many line heights of each other.
LIST_MAX_GAP = 1.5

#: The mojibake verdict needs positive evidence the line is Czech read through the wrong
#: code page, not merely one of the four misread letters — which are ordinary French and
#: Italian letters (`è`, `ù`, `ì`, `ò`). Ported from atrium-alto-postprocess
#: `text_formats.mojibake_line` (#31, Phase 4) so both tools judge a line alike: a letter
#: CP1250 and CP1252 share that Czech uses (so it survives the misread), and no letter only
#: French uses. "très complète" was garbled here before.
MOJIBAKE_SHARED_LETTERS = frozenset("áíúýšžÁÍÚÝŠŽ")
MOJIBAKE_FOREIGN_LETTERS = frozenset("àêûœÀÊÛŒ")

#: Paragraph splitting. Measured on tests/fixtures/digital/minimal.pdf: 2.0 pt between
#: lines of one paragraph, 34.0 pt between paragraphs (digital_born/README.md). A ratio
#: is used rather than an absolute, because the gap scales with the font.
PARAGRAPH_GAP_RATIO = 1.8

#: The two workflows an input takes (atrium-digital-convert#9). `visual`: a document with pages,
#: each given a verdict and described by what it shows (its pictures, `digital_ir.page_pictures`,
#: `figure` blocks in the docproc) — a PDF on its own pages, whose unusable pages go to the ATR,
#: and an office document as its native text placed on the pages of its rendering, whose pages with
#: no text of their own that show a picture go to the ATR (atrium-project#84 decision 3). `textual`: text extracted as it is,
#: with no pages to render, straight to scoring; never the ATR.
WORKFLOW_VISUAL = "visual"
WORKFLOW_TEXTUAL = "textual"

#: Office documents read as native text on rendered pages (`api_util/office_render.py`,
#: `api_util/render_place.py`).
RENDERED_KINDS: Tuple[str, ...] = ("docx", "doc", "odt", "rtf")

#: The text-only inputs, read as they are (`api_util/digital_text.py`).
TEXT_ONLY_KINDS: Tuple[str, ...] = ("txt", "csv", "tsv", "json")

#: Every input kind `sniff()` answers. Images are not among them: they skip digital-convert and
#: go to the ATR (H13).
KINDS: Tuple[str, ...] = (
    "pdf", "docx", "odt", "ods", "xlsx", "rtf", "doc", "xls", "txt", "csv", "tsv", "json",
)  # fmt: skip

#: The workflow of each kind (spreadsheets are tabular: textual, like CSV).
WORKFLOWS: Dict[str, str] = {
    kind: (WORKFLOW_VISUAL if kind == "pdf" or kind in RENDERED_KINDS else WORKFLOW_TEXTUAL)
    for kind in KINDS
}

#: Media types per kind, for a caller (the service's 415 `accepted`, its /info).
MEDIA_TYPES: Dict[str, str] = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "odt": "application/vnd.oasis.opendocument.text",
    "ods": "application/vnd.oasis.opendocument.spreadsheet",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "rtf": "application/rtf",
    "doc": "application/msword",
    "xls": "application/vnd.ms-excel",
    "txt": "text/plain",
    "csv": "text/csv",
    "tsv": "text/tab-separated-values",
    "json": "application/json",
}


def _czech_letters() -> frozenset:
    return frozenset("áčďéěíňóřšťúůýžÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ")


def _build_cp1250_misreads() -> Dict[str, str]:
    """Characters a CP1250 byte turns into when read as CP1252, where CP1250 meant Czech.

    Derived from the codecs, not hand-typed: for every high byte, decode it both ways and
    keep the pair only when the readings differ AND the CP1250 reading is a Czech letter.
    That makes the table provably complete for this failure mode, and explains its own
    omissions — `á` (0xE1) and `é` (0xE9) decode identically under both codecs, which is
    exactly why "Zpráva" survives a mis-decode while "sondě" does not.
    """
    czech = _czech_letters()
    table: Dict[str, str] = {}
    for byte in range(0x80, 0x100):
        try:
            western = bytes([byte]).decode("cp1252")
            eastern = bytes([byte]).decode("cp1250")
        except UnicodeDecodeError:  # undefined in one of the codecs
            continue
        if western != eastern and eastern in czech:
            table[western] = eastern
    return table


CP1250_MISREADS: Dict[str, str] = _build_cp1250_misreads()


# ──────────────────────────────────────────────────────────────────────────────
# Layer B — normalization and the decode-sanity gate  (pure; no optional deps)
# ──────────────────────────────────────────────────────────────────────────────


@dataclass
class DecodeReport:
    """What `decode_sanity()` concluded about one string."""

    score: float
    suspicious: int
    letters: int
    recovered: Optional[str] = None
    #: U+FFFD / control / format / private-use / unassigned characters among `chars`.
    bad: int = 0
    #: Visible (non-whitespace) characters.
    chars: int = 0
    #: The whole string is representable in CP1252 — a CP1250 byte string misread as CP1252
    #: always is; a string that also holds a correct `ě` or `ř` is not that failure.
    encodable: bool = True
    #: A letter only French uses (`à`, `ê`, `û`, `œ`) — evidence against the Czech reading.
    foreign: bool = False
    #: A letter Czech uses that survives the misread (`á`, `í`, `ú`, `ý`, `š`, `ž`).
    shared: bool = False

    @property
    def is_mojibake(self) -> bool:
        """CP1250 read as CP1252, on positive evidence (see `MOJIBAKE_SHARED_LETTERS`)."""
        systematic = self.suspicious >= GARBAGE_MIN_HITS or self.score < QUALITY_GARBAGE_BELOW
        return systematic and self.encodable and self.shared and not self.foreign

    @property
    def is_undecodable(self) -> bool:
        """Mostly U+FFFD or control characters: the text layer does not decode at all."""
        return bool(self.chars) and self.bad / self.chars > GARBLE_CHAR_SHARE

    @property
    def is_garbage(self) -> bool:
        """Either verdict condemns the line — see `GARBAGE_MIN_HITS` for why the mojibake
        rule needs a count as well as a ratio."""
        return self.is_mojibake or self.is_undecodable


def decode_sanity(text: str) -> DecodeReport:
    """Score 0..1 for "this text decoded correctly", plus the recovered reading.

    The score is the share of letters that are NOT a CP1250→CP1252 misread. It is
    deliberately a ratio, not a count: a caption of three words and a page of three hundred
    must be comparable, and a page's `decode_score` (their mean) is a 0–1 axis either way.

    `recovered` is offered only when the whole string round-trips — `encode("cp1252")` then
    `decode("cp1250")`. A string containing a character CP1252 cannot represent was never a
    CP1250 byte sequence read this way, so a partial guess there would be fabrication.
    """
    visible = [c for c in text if not c.isspace()]
    bad = sum(1 for c in visible if c == "�" or unicodedata.category(c) in ("Cc", "Cf", "Co", "Cn"))
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return DecodeReport(score=1.0, suspicious=0, letters=0, bad=bad, chars=len(visible))

    suspicious = sum(1 for c in letters if c in CP1250_MISREADS)
    score = 1.0 - (suspicious / len(letters))

    try:
        encoded = text.encode("cp1252")
        encodable = True
    except UnicodeEncodeError:
        encoded, encodable = b"", False

    recovered: Optional[str] = None
    if suspicious and encodable:
        try:
            candidate = encoded.decode("cp1250")
        except UnicodeDecodeError:
            candidate = None
        if candidate and candidate != text:
            recovered = candidate

    present = set(letters)
    return DecodeReport(
        score=score,
        suspicious=suspicious,
        letters=len(letters),
        recovered=recovered,
        bad=bad,
        chars=len(visible),
        encodable=encodable,
        foreign=bool(present & MOJIBAKE_FOREIGN_LETTERS),
        shared=bool(present & MOJIBAKE_SHARED_LETTERS),
    )


def classify_line(line: DigitalLine, report: DecodeReport) -> Optional[str]:
    """The decode verdict this line carries (`DigitalLine.decode`), or None when it decodes.

    Only the two verdicts of the `decode-verdict` scheme are ever produced. `inverted` wins
    over `garbled`: mirrored text is a rendering-level fault, and its extracted string is not
    evidence of anything, so a verdict on its characters would be noise.
    """
    if line.inverted:
        return DECODE_INVERTED
    if report.is_garbage:
        return DECODE_GARBLED
    return None


def assign_group_ids(lines: Sequence[DigitalLine], prefix: str = "p") -> None:
    """Group consecutive lines into paragraphs, in place, from vertical gaps.

    `lines[].group_id` is what `json_to_md` turns back into a blank line, so this is the
    only thing preserving paragraph structure through the JSON. Only lines with geometry and
    no group yet are grouped: DOCX paragraphs and table cells arrive grouped from Layer A,
    and inventing groups from nothing would be worse than the absence the schema allows.

    The threshold is relative (`PARAGRAPH_GAP_RATIO` × a low percentile of the gaps) so it
    holds for a 10 pt body and a 24 pt heading alike; an absolute cut tuned on one fixture
    would not. A change of column, of region (header, body, footer) or of heading level,
    and any upward jump, also start a new group whatever the gap says.

    `prefix` makes the ids unique per document (`p{page_index}-{n}`): a consumer may group
    lines by `group_id` across pages, and "lines sharing a group_id are contiguous".
    """
    positioned = [ln for ln in lines if ln.bbox and ln.group_id is None]
    if not positioned:
        return
    if len(positioned) == 1:
        positioned[0].group_id = f"{prefix}0"
        return

    gaps: List[float] = []
    for previous, current in zip(positioned, positioned[1:], strict=False):
        gaps.append(max(0.0, current.bbox[1] - previous.bbox[3]))

    # The baseline is a LOW PERCENTILE of the positive gaps, not their median: within-
    # paragraph leading is the common small value, and paragraph breaks are the rare large
    # one, so the median is dragged upward by them exactly when there are few lines. On the
    # measured fixture (gaps 2.0 and 34.0) the median is 34.0 and nothing ever splits — the
    # threshold would sit above the very break it exists to find. The 25th percentile also
    # resists a single freak sub-point gap, which a bare `min()` would not.
    ordered = sorted(g for g in gaps if g > 0)
    baseline = ordered[max(0, len(ordered) // 4)] if ordered else 0.0
    threshold = baseline * PARAGRAPH_GAP_RATIO if baseline else None

    group_index = 0
    positioned[0].group_id = f"{prefix}{group_index}"
    for gap, previous, current in zip(gaps, positioned[:-1], positioned[1:], strict=True):
        boundary = (
            (threshold is not None and gap > threshold)
            or current.column != previous.column
            or current.region != previous.region
            or current.heading_level != previous.heading_level
            or current.bbox[1] < previous.bbox[1] - 1.0
        )
        if boundary:
            group_index += 1
        current.group_id = f"{prefix}{group_index}"


#: Why a page goes to the ATR, as the stable codes docproc 1.1's routing `reason` starts with
#: (ARUP-CAS/aiscr-docs-pipeline#22): the pipeline passes them on as `forced_reason`, and the prose of
#: `needs_ocr_reason` follows them after a colon.
REASON_NO_TEXT_LAYER = "no_text_layer"
REASON_MOJIBAKE = "mojibake"
REASON_UNDECODABLE = "undecodable_text"
REASON_LOST_LETTERS = "lost_letters"
REASON_LOST_LETTERS_DOCUMENT = "lost_letters_document"
REASON_FURNITURE_ONLY = "furniture_only"
REASON_CENSUS_FAILED = "census_failed"
REASON_OCR_LAYER = "suspected_ocr_layer"
REASON_PICTURE_ONLY = "picture_only"
REASON_CODES = (
    REASON_NO_TEXT_LAYER,
    REASON_MOJIBAKE,
    REASON_UNDECODABLE,
    REASON_LOST_LETTERS,
    REASON_LOST_LETTERS_DOCUMENT,
    REASON_FURNITURE_ONLY,
    REASON_CENSUS_FAILED,
    REASON_OCR_LAYER,
    REASON_PICTURE_ONLY,
)


def _reason_no_text(page: DigitalPage) -> str:
    drawn = []
    if page.images:
        drawn.append(f"{page.images} image(s)")
    if page.vector_paths:
        drawn.append(f"{page.vector_paths} vector path(s)")
    if drawn:
        return (
            f"no extractable text layer: the page draws {' and '.join(drawn)} but carries no "
            f"text — a scanned page or text drawn as curves"
        )
    return (
        "no extractable text layer: the page draws nothing a parser can see — blank, or its "
        "content is out of the parser's reach; re-acquire it to be sure"
    )


def _reason_furniture_only(page: DigitalPage) -> str:
    furniture = " / ".join(line.text for line in page.lines)
    if len(furniture) > 60:
        furniture = furniture[:59] + "…"
    if page.image_coverage_error:
        return (
            f"the furniture-only check could not run ({page.image_coverage_error}): the page's "
            f"only text is its running header or footer ({furniture!r}) and the share of it "
            f"under images is unknown, so it goes to the ATR in case it is a scanned page"
        )
    coverage = f"{page.image_coverage:.0%}" if page.image_coverage is not None else "most"
    return (
        f"no text layer under the page furniture: images cover {coverage} of the page and its "
        f"only text is its running header or footer ({furniture!r}) — a scanned page that the "
        f"PDF's producer numbered or stamped"
    )


def _reason_census(page: DigitalPage) -> str:
    return (
        f"the OCR-layer census could not be taken on this page ({page.census_error}): whether its "
        f"text layer is a prior OCR run is unknown, so it goes to the ATR"
    )


def lost_letter_word_share() -> float:
    """The effective `LOST_LETTER_WORD_SHARE` (the setting, else the module default)."""
    try:
        import tool_limits  # noqa: PLC0415  (repo root)
    except ImportError:  # pragma: no cover - the repo root is on sys.path when the CLI runs
        return LOST_LETTER_WORD_SHARE
    return float(tool_limits.LOST_LETTER_WORD_SHARE.get())


def lost_letter_document_share() -> float:
    """The effective `LOST_LETTER_DOCUMENT_SHARE` (the setting, else the module default)."""
    try:
        import tool_limits  # noqa: PLC0415  (repo root)
    except ImportError:  # pragma: no cover - the repo root is on sys.path when the CLI runs
        return LOST_LETTER_DOCUMENT_SHARE
    return float(tool_limits.LOST_LETTER_DOCUMENT_SHARE.get())


def _reason_lost_letters(page: DigitalPage) -> str:
    """Why a page whose words lose letters goes to the ATR, or "" when it keeps its text.

    Counted on every line of the page, its running header and footer included (`damaged_page_words`;
    12-10): a word that lost a letter holds U+FFFD and a letter ("poh\ufffdební"); an unmapped symbol
    alone (a bullet) is no word. At least `LOST_LETTER_WORD_SHARE` of the words, and at least
    `LOST_LETTER_MIN_WORDS` of them (one odd glyph on a sparse page sends nothing). 0 switches the rule
    off."""
    share = lost_letter_word_share()
    if share <= 0:
        return ""
    damaged, words = damaged_page_words(page)
    if not words or damaged < LOST_LETTER_MIN_WORDS or damaged < share * words:
        return ""
    return (
        f"lost letters: {damaged} of {words} words ({damaged / words:.0%}) on the page, its running "
        f"header and footer included, lost a letter to a glyph "
        f"without a Unicode mapping (U+FFFD), at least {share:.0%} (LOST_LETTER_WORD_SHARE). The page "
        f"has a text layer; it is missing letters, so the ATR reads the page again."
    )


def _reason_picture_only(page: DigitalPage, pictures: int) -> str:
    """Why a rendered office page goes to the ATR (atrium-project#84 decision 3), or "" when it
    keeps its own text.

    The PDF rule: a page with no text of its own that shows a picture. "No text of its own" is no
    line outside the running header and footer (a header's or footer's line is page furniture, as
    in `_reason_furniture_only`); a footnote, a table cell or a chart's text is the page's text.
    "A picture" is one of `digital_ir.page_pictures` (a raster image of at least `GRAPHIC_MIN_SIDE`
    that is not a repeated logo, or a drawing). So a pasted scan goes, alone or under the running
    header; a page of a table, a chart or a text box alone keeps its text; a page with nothing on
    it stays `empty`. The same for DOCX, DOC, ODT and RTF.
    """
    if not pictures or any(
        line.region not in (REGION_HEADER, REGION_FOOTER) for line in page.lines
    ):
        return ""
    return (
        f"an office page with no text of its own (no line outside its running header or footer) "
        f"that shows {pictures} picture(s): its text, if any, is in the picture (a pasted scan); "
        f"read whole by the ATR, as a PDF page without text is (atrium-project#84 decision 3)"
    )


def assess_page(page: DigitalPage, textual: bool = False, pictures: int = 0) -> None:
    """Fill in the page's `decode_score`, `needs_ocr` and its reason, in place.

    A page of the textual workflow (`textual`: a text-only input or a spreadsheet,
    atrium-digital-convert#9 point 4) never needs the ATR: it has nothing to render. Its decode
    flags stay on its lines for scoring. A rendered office page (its `render_words` measured,
    `render_place`) keeps its text, which is its own XML read in full, and is judged by what it
    holds instead (`_reason_picture_only`, atrium-project#84 decision 3): a page with no line
    outside its running header and footer that shows `pictures` pictures (`digital_ir.page_pictures`)
    goes to the ATR, as a PDF page without text does: its text, if any, is in the picture.

    `needs_ocr_reason` is written whenever `needs_ocr` is, and never alone. The flag means
    different things on the two originator paths — "no text layer" for a scan, "a text
    layer that lies" here — and `json_to_md` emits the reason as a cue the model reads.
    Without it every digital-born page rendered "no extractable text layer", which is false
    for a page that has one.

    A page with no lines has no decode score: there is nothing the score could be about, and
    writing 1.0 for it is how an image-only page vanished (G1). A PDF page without text
    is flagged (Layer A's `text_layer == "none"`); an empty DOCX page (`blank`, two breaks in
    a row) is not — there is no page image for an OCR engine to read. A prior OCR layer is
    flagged whether or not any of its text became a line (a page whose words are all table
    cells has none), so the flag is exactly the `garbled`, `ocr` and `none` pages of
    `pages[].text_layer` (`digital_ir.text_layer_of`). That includes a `none` page that HAS lines:
    its only text is its running header or footer, over images that cover the page, or over images
    that could not be measured (`digital_pdf._mark_furniture_only`, #5); its lines are scored like
    any other.

    A page whose words lose letters to glyphs without a Unicode mapping (U+FFFD) but which decodes
    otherwise is flagged when at least `LOST_LETTER_WORD_SHARE` of its words lost one, its running
    header and footer included (12-10)
    (`_reason_lost_letters`; #5, 12-08: only the damaged pages are re-read, and a page losing
    letters is damaged). From atrium-digital-convert#9 (point 3, 11-13) until then it was left to
    ocr-postprocess's scoring; #5 had flagged it from 10-22, at `ROUTE_DAMAGED_WORD_SHARE`.
    """
    reasons: List[str] = []
    codes: List[str] = []
    if not page.lines:
        page.decode_score = None
        if page.text_layer == TEXT_LAYER_NONE:
            reasons.append(_reason_no_text(page))
            codes.append(REASON_NO_TEXT_LAYER)
    else:
        scored = [ln.decode_score for ln in page.lines if ln.decode_score is not None]
        page.decode_score = round(sum(scored) / len(scored), 4) if scored else 1.0

        garbled = [ln for ln in page.lines if ln.decode == DECODE_GARBLED]
        undecodable = [ln for ln in garbled if decode_sanity(ln.text).is_undecodable]
        mojibake = [ln for ln in garbled if ln not in undecodable]
        if mojibake:
            codes.append(REASON_MOJIBAKE)
            reasons.append(
                f"embedded text layer does not decode: {len(mojibake)} of {len(page.lines)} "
                f"lines carry CP1250 bytes read as CP1252 (mojibake diacritics), page "
                f"decode-sanity {page.decode_score:.2f}. The page has a text layer; it is "
                f"not trustworthy."
            )
        if undecodable:
            codes.append(REASON_UNDECODABLE)
            reasons.append(
                f"garbled text layer: {len(undecodable)} of {len(page.lines)} lines are over "
                f"{GARBLE_CHAR_SHARE:.0%} glyphs without a Unicode mapping (U+FFFD) or control "
                f"characters (a font without /ToUnicode?). The page has a text layer; it does "
                f"not decode."
            )
        if page.text_layer == TEXT_LAYER_DIGITAL and not reasons:
            lost = _reason_lost_letters(page)
            if lost:
                reasons.append(lost)
                codes.append(REASON_LOST_LETTERS)
        if page.text_layer == TEXT_LAYER_NONE:
            # The page's content has no text layer that can be trusted: its lines are a page number
            # or a running header, or its census could not be taken. A decode score of them would
            # vouch for a scan, so the page carries none.
            reasons.append(
                _reason_census(page) if page.census_error else _reason_furniture_only(page)
            )
            codes.append(REASON_CENSUS_FAILED if page.census_error else REASON_FURNITURE_ONLY)
            page.decode_score = None
    if page.text_layer == TEXT_LAYER_OCR:
        codes.append(REASON_OCR_LAYER)
        reasons.append(
            f"the text layer is a prior OCR run: {page.invisible_text_objects} of "
            f"{page.text_objects} text objects are invisible (render mode 3) over a page "
            f"image. Re-acquire the page through the OCR originator (ocr-postprocess, "
            f"source.origin ocr:pdf-text-layer)."
        )

    if textual:
        reasons, codes = [], []
    elif page.render_words is not None:
        picture = _reason_picture_only(page, pictures)
        reasons, codes = ([picture], [REASON_PICTURE_ONLY]) if picture else ([], [])
    page.needs_ocr = bool(reasons)
    page.needs_ocr_reason = " ".join(reasons)
    page.needs_ocr_codes = list(dict.fromkeys(codes))


def _assess_document(doc: DigitalDocument) -> None:
    """Send every page of a PDF missing letters throughout to the ATR, in place (#5, 12-10).

    The pages judged are those with a text layer of their own (`digital` by the census, not a
    rendered office page); a page of the textual workflow has nothing to render. When at least
    `LOST_LETTER_DOCUMENT_SHARE` of them are `garbled` (`assess_page`: they do not decode, or they
    lose letters), each of the others that holds a letter is `garbled` too, though its own words
    decode: the document is read by one engine. A page of digits alone keeps its text. 0 switches
    the rule off."""
    share = lost_letter_document_share()
    if share <= 0 or doc.workflow == WORKFLOW_TEXTUAL:
        return
    pages = [
        page
        for page in doc.pages
        if page.text_layer == TEXT_LAYER_DIGITAL and page.render_words is None
    ]
    garbled = sum(1 for page in pages if page.needs_ocr)
    if not garbled or garbled < share * len(pages):
        return
    for page in pages:
        if page.needs_ocr or not any(char.isalpha() for line in page.lines for char in line.text):
            continue
        page.needs_ocr = True
        page.needs_ocr_codes = [REASON_LOST_LETTERS_DOCUMENT]
        page.needs_ocr_reason = (
            f"lost letters in the document: {garbled} of its {len(pages)} pages with a text layer "
            f"do not decode or lose letters to glyphs without a Unicode mapping (U+FFFD), at least "
            f"{share:.0%} (LOST_LETTER_DOCUMENT_SHARE). This page's words decode; the ATR reads it "
            f"with the rest of the document."
        )


def structure_rule() -> Dict[str, Any]:
    """The rules for captions, list items and footnotes as the paradata record them
    (`parameters.structure`; #5, 12-10)."""
    from api_util import digital_pdf  # noqa: PLC0415

    return {
        "captions": {
            "label": CAPTION_LABEL.pattern,
            "max_lines": CAPTION_MAX_LINES,
            "max_gap_lines": CAPTION_MAX_GAP,
            "of": "the nearest figure or table above or below, overlapping it across",
        },
        "list_items": {
            "markers": "one glyph, no letter or digit, then a space",
            "min_items": LIST_MIN_ITEMS,
            "max_gap_lines": LIST_MAX_GAP,
        },
        "footnotes": {
            "max_size": digital_pdf.FOOTNOTE_MAX_SIZE,
            "mark": digital_pdf.FOOTNOTE_MARK.pattern,
            "reference_size": digital_pdf.FOOTNOTE_MARK_SIZE,
            "reference_touch_pt": digital_pdf.FOOTNOTE_MARK_TOUCH,
            "reference_raise_pt": digital_pdf.FOOTNOTE_MARK_RAISE,
            "where": "the bottom of the page's text, no line at the body size below it",
        },
    }


def _blocks(page: DigitalPage) -> List[List[DigitalLine]]:
    """The page's own text as its blocks: consecutive lines of one `group_id` with a box, neither
    furniture nor a table cell nor a picture's text."""
    blocks: List[List[DigitalLine]] = []
    for line in page.lines:
        if line.region is not None or line.picture is not None or in_table(line.group_id):
            continue
        if not line.bbox or line.group_id is None:
            continue
        if blocks and blocks[-1][-1].group_id == line.group_id:
            blocks[-1].append(line)
        else:
            blocks.append([line])
    return blocks


def _box(lines: Sequence[DigitalLine]) -> List[float]:
    return [
        min(float(ln.bbox[0]) for ln in lines),
        min(float(ln.bbox[1]) for ln in lines),
        max(float(ln.bbox[2]) for ln in lines),
        max(float(ln.bbox[3]) for ln in lines),
    ]


def _mark_captions(page: DigitalPage) -> int:
    """Mark the captions of a PDF page's figures and tables (`CAPTION_*`), in place: each line of a
    caption names its figure or table (`DigitalLine.caption`) and is no heading. A figure or table
    takes the nearest of its captions; the others stay as they are. Returns how many it marked."""
    targets: List[Tuple[str, List[float]]] = [
        (f"figure:{index}", [float(v) for v in picture.bbox])
        for index, picture in enumerate(page.pictures or [])
        if picture.bbox
    ]
    cells: Dict[str, List[DigitalLine]] = {}
    for line in page.lines:
        if in_table(line.group_id) and line.bbox:
            cells.setdefault(str(line.group_id).split("-", 1)[0], []).append(line)
    targets += [(f"table:{key}", _box(lines)) for key, lines in cells.items()]
    if not targets:
        return 0
    nearest: Dict[str, Tuple[float, List[DigitalLine]]] = {}
    for block in _blocks(page):
        if len(block) > CAPTION_MAX_LINES or not CAPTION_LABEL.match(block[0].text):
            continue
        x0, top, x1, bottom = _box(block)
        reach = CAPTION_MAX_GAP * (block[0].bbox[3] - block[0].bbox[1])
        found: Optional[Tuple[float, str]] = None
        for key, (tx0, ttop, tx1, tbottom) in targets:
            if min(x1, tx1) - max(x0, tx0) <= 0:
                continue
            for gap in (top - tbottom, ttop - bottom):
                if -2.0 <= gap <= reach and (found is None or abs(gap) < found[0]):
                    found = (abs(gap), key)
        if found is not None and (found[1] not in nearest or found[0] < nearest[found[1]][0]):
            nearest[found[1]] = (found[0], block)
    for key, (_, block) in nearest.items():
        for line in block:
            line.caption = key
            line.heading_level = None
    return len(nearest)


def _list_marker(line: DigitalLine) -> Optional[str]:
    head, _, rest = line.text.partition(" ")
    if len(head) != 1 or not rest.strip():
        return None
    if head in LIST_MARKERS or 0xE000 <= ord(head) <= 0xF8FF:
        return head
    return None


def _mark_lists(page: DigitalPage) -> int:
    """Mark a PDF page's list items (`LIST_*`), in place: each item, its marker's line and the lines
    under it (indented past the marker, or at its x when another item follows), is a block of its
    own (`group_id` `p{page}-li{n}`) whose lines carry the marker (`DigitalLine.list_marker`) and are
    no heading. Their text is kept as read, marker and all. Returns how many items it marked."""
    lines = [
        ln
        for ln in page.lines
        if ln.region is None and ln.picture is None and not in_table(ln.group_id) and ln.bbox
    ]
    marked = 0
    i = 0
    while i < len(lines):
        marker = _list_marker(lines[i])
        if marker is None:
            i += 1
            continue
        first = lines[i]
        x = float(first.bbox[0])
        items: List[List[DigitalLine]] = [[first]]
        pending: List[DigitalLine] = []
        j = i + 1
        while j < len(lines):
            line, previous = lines[j], (pending or items[-1])[-1]
            height = max(float(previous.bbox[3]) - float(previous.bbox[1]), 1.0)
            if (
                line.column != first.column
                or line.bbox[1] - previous.bbox[3] > LIST_MAX_GAP * height
            ):
                break
            if _list_marker(line) == marker and abs(float(line.bbox[0]) - x) <= 1.0:
                items[-1].extend(pending)
                pending = []
                items.append([line])
            elif _list_marker(line) is None and float(line.bbox[0]) > x + 1.0 and not pending:
                items[-1].append(line)
            elif _list_marker(line) is None and float(line.bbox[0]) >= x - 1.0:
                pending.append(line)
            else:
                break
            j += 1
        j -= len(pending)
        if len(items) < LIST_MIN_ITEMS:
            i += 1
            continue
        for item in items:
            group = f"p{page.page_index}-li{marked}"
            marked += 1
            for line in item:
                line.group_id = group
                line.list_marker = marker
                line.heading_level = None
        i = j
    return marked


def normalize(doc: DigitalDocument) -> DigitalDocument:
    """Run Layer B over an extracted document, in place, and return it.

    Two passes per page. The first judges every line on its own evidence. The second
    applies the page's verdict (G6): once a page is condemned for mojibake, a line with a
    single misread letter is not "one foreign word" any more — it is the same corruption
    at a lower density, and letting it through leaked 2 of `garbled.pdf`'s 3 bad lines.
    Only the shared-letter requirement is relaxed there; a French letter or a character
    CP1252 cannot hold still clears the line.
    """
    # The pictures each page shows (atrium-project#84 decision 3): counted once, across pages,
    # because a picture that recurs at the same place is furniture (`page_graphics`).
    shown_per_page = page_graphics(doc) if doc.workflow == WORKFLOW_VISUAL else [0] * len(doc.pages)
    for page, shown in zip(doc.pages, shown_per_page, strict=True):
        reports: Dict[int, DecodeReport] = {}
        for line in page.lines:
            report = decode_sanity(line.text)
            reports[id(line)] = report
            quality = report.score
            if report.chars:
                quality = min(quality, 1.0 - report.bad / report.chars)
            line.decode_score = round(quality, 4)
            verdict = classify_line(line, report)
            if verdict:
                line.decode = verdict
        condemned = any(
            line.decode == DECODE_GARBLED and reports[id(line)].is_mojibake for line in page.lines
        )
        if condemned:
            for line in page.lines:
                report = reports[id(line)]
                if (
                    line.decode is None
                    and report.suspicious >= 1
                    and report.encodable
                    and not report.foreign
                ):
                    line.decode = DECODE_GARBLED
        assign_group_ids(page.lines, prefix=f"p{page.page_index}-")
        if doc.kind == "pdf" and doc.workflow == WORKFLOW_VISUAL:
            # #5, 12-10: list items, then the captions of figures and tables.
            doc.structure_stats["list_items"] += _mark_lists(page)
            doc.structure_stats["captions"] += _mark_captions(page)
        assess_page(page, textual=doc.workflow == WORKFLOW_TEXTUAL, pictures=shown)
    _assess_document(doc)
    return doc


# ──────────────────────────────────────────────────────────────────────────────
# Layer A — extraction (lazy optional imports)
# ──────────────────────────────────────────────────────────────────────────────

_OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_OLE2_ENCRYPTED_STREAM = "EncryptedPackage".encode("utf-16-le")
#: OLE2 directory entry names (UTF-16LE) that tell a Word 97–2003 document from an Excel one.
_OLE2_WORD_STREAM = "WordDocument".encode("utf-16-le")
_OLE2_EXCEL_STREAMS = ("Workbook".encode("utf-16-le"), "Book".encode("utf-16-le"))
#: The `mimetype` member of an OpenDocument package, for the two types AMČR accepts.
_ODF_KINDS = {
    "application/vnd.oasis.opendocument.text": "odt",
    "application/vnd.oasis.opendocument.text-template": "odt",
    "application/vnd.oasis.opendocument.spreadsheet": "ods",
    "application/vnd.oasis.opendocument.spreadsheet-template": "ods",
}
_ACCEPTED = "PDF, DOCX, ODT, RTF, DOC (visual); ODS, XLSX, XLS, TXT, CSV, TSV or JSON (textual)"


def sniff(path: str) -> str:
    """The input's kind (one of `KINDS`), decided by content — the extension only names the file.

    A PDF header may sit anywhere in the first KB; an RTF file starts with `{\\rtf`. A ZIP is a
    Word package when its package relationship or members name WordprocessingML (so `.docm`,
    `.dotx`, `.dotm` and a mis-named `.zip` all qualify), an Excel one when it has
    `xl/workbook.xml`, an OpenDocument text or spreadsheet when its `mimetype` member says so.
    OLE2 is an encrypted OOXML package, a legacy Word document (`WordDocument` stream), a
    legacy Excel workbook (`Workbook`/`Book`), or another legacy Office file this converter
    does not take (PowerPoint). Everything else, presentations and e-books included, is not a
    born-digital type AMČR accepts.
    """
    try:
        with open(path, "rb") as handle:
            head = handle.read(1024)
    except OSError as exc:
        raise DigitalInputError("unsupported", f"unsupported input {path!r}: {exc}") from exc
    if not head:
        # An empty file is a broken one, as the service answers it (422 `corrupt`), not a
        # format this converter does not take.
        raise DigitalInputError("corrupt", f"the file {os.path.basename(path)!r} is empty")
    if b"%PDF-" in head:
        return "pdf"
    if head.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"{\\rtf"):
        return "rtf"
    if head.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(path) as zf:
                names = set(zf.namelist())
                mimetype = ""
                if "mimetype" in names:
                    mimetype = zf.read("mimetype")[:200].decode("ascii", "replace").strip()
        except (zipfile.BadZipFile, OSError) as exc:
            raise DigitalInputError("corrupt", f"not a readable ZIP package ({exc})") from exc
        if "word/document.xml" in names or (
            "_rels/.rels" in names and any(n.startswith("word/") for n in names)
        ):
            return "docx"
        if "xl/workbook.xml" in names:
            return "xlsx"
        if mimetype in _ODF_KINDS:
            return _ODF_KINDS[mimetype]
        raise DigitalInputError(
            "unsupported",
            f"unsupported input {path!r}: a ZIP package but not a born-digital document type "
            f"this converter reads (expected {_ACCEPTED})",
        )
    if head.startswith(_OLE2_MAGIC):
        with open(path, "rb") as handle:
            blob = handle.read(64 * 1024 * 1024)
        if _OLE2_ENCRYPTED_STREAM in blob:
            raise DigitalInputError("encrypted", "password-protected Office document")
        if _OLE2_WORD_STREAM in blob:
            return "doc"
        if any(stream in blob for stream in _OLE2_EXCEL_STREAMS):
            return "xls"
        raise DigitalInputError(
            "legacy_office_unsupported",
            f"unsupported input {path!r}: a legacy binary Office file that is neither a Word "
            f"document nor an Excel workbook (expected {_ACCEPTED})",
        )
    return _sniff_text(path)


def _sniff_text(path: str) -> str:
    """A text-only input's kind (`TEXT_ONLY_KINDS`), by the shared reader's detection: its content
    decides, its extension only chooses among plain-text dialects (atrium-digital-convert#9).

    An image is refused: images skip digital-convert and go to the ATR (H13). So is every other
    text format the shared reader knows (Markdown, JSON Lines, HTML, XML, ALTO, PAGE, hOCR, ...),
    and a compressed or binary file."""
    import text_formats as tf  # noqa: PLC0415  (repo root; vendored from ocr-postprocess)

    if tf.compression_of(path):
        raise DigitalInputError(
            "unsupported", f"unsupported input {path!r}: a compressed file; decompress it first"
        )
    try:
        kind = tf.sniff_kind(path, tf.DEFAULT_LIMITS, [])
    except tf.IngestError as exc:
        if exc.code == "image_needs_ocr":
            raise DigitalInputError(
                "unsupported",
                f"unsupported input {path!r}: an image. Images skip digital-convert and go to the "
                f"ATR (H13); digital-convert reads {_ACCEPTED}",
            ) from exc
        raise DigitalInputError(
            "unsupported", f"unsupported input {path!r}: {exc.message} (expected {_ACCEPTED})"
        ) from exc
    if kind in TEXT_ONLY_KINDS:
        return kind
    spec = tf.READERS.get(kind)
    label = spec.label if spec else kind
    raise DigitalInputError(
        "unsupported",
        f"unsupported input {path!r}: {label}, not a type digital-convert reads ({_ACCEPTED})",
    )


def open_record(baseline: Optional[str]) -> Optional[Dict[str, Any]]:
    """The record `--document-json` names, opened as the service opens its `document_json` part.

    None when there is none: no path, a missing file (rule 1: a first stage has no record) or an
    empty one. A record that cannot be opened at all is refused, `invalid_record` (exit 3; the
    service's 422): not UTF-8 JSON, not a JSON object, or a `schema_version` major newer than
    this tool reads. It used to end in a traceback. A record that opens but does not validate
    is returned: it is accreted onto, and reported (`inherited_schema_problem`).
    """
    if not baseline or not os.path.exists(baseline):
        return None
    with open(baseline, "rb") as handle:
        raw = handle.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DigitalInputError("invalid_record", f"{baseline!r} is not UTF-8 text") from exc
    if not text.strip():
        return None
    try:
        record = json.loads(text)
    except ValueError as exc:
        raise DigitalInputError("invalid_record", f"{baseline!r} is not valid JSON: {exc}") from exc
    if not isinstance(record, dict):
        raise DigitalInputError(
            "invalid_record", f"{baseline!r} is a JSON {type(record).__name__}, not an object"
        )
    version = record.get("schema_version")
    if version is not None:
        supported = int(str(SCHEMA_VERSION).split(".")[0])
        try:
            major = int(str(version).split(".")[0])
        except ValueError:
            raise DigitalInputError(
                "invalid_record",
                f"{baseline!r} has schema_version {version!r}, which is not a version",
            ) from None
        if major > supported:
            raise DigitalInputError(
                "invalid_record",
                f"{baseline!r} has schema_version {version}; this tool reads up to {supported}.x",
            )
    return record


def verify_seed_digest(input_path: str, baseline: Optional[str]) -> Optional[str]:
    """Refuse a seed whose `source.sha512` is not the digest of the file received.

    atrium-digital-convert#2 (accepted by AMČR 2026-09-30): the service holds the original's
    bytes, so it can check what the archive says they are. Done BEFORE anything is parsed, on
    the ORIGINAL bytes — for a DOC/XLS that is the file before LibreOffice converts it. A seed
    without `sha512` passes (the field is optional in the schema), as does a missing baseline.
    Returns the verified digest, or None when there was nothing to verify.
    """
    seed = open_record(baseline)
    if seed is None:
        return None
    source = seed.get("source") or {}
    expected = source.get("sha512") if isinstance(source, dict) else None
    if not isinstance(expected, str) or not expected.strip():
        return None
    actual = sha512_file(input_path)
    if actual != expected.strip().lower():
        raise DigitalInputError(
            "source_digest_mismatch",
            f"the record's source.sha512 ({expected.strip()[:16]}…) is not the SHA-512 of the file "
            f"received ({actual[:16]}…): the record would describe one file under another file's "
            f"identity. Send the original the seed was made for, or a seed made for this file.",
        )
    return actual


def _pdf_page_count(path: str) -> Optional[int]:
    """The PDF's page count from its page tree (pypdfium2), or None when it cannot be read."""
    try:
        import pypdfium2 as pdfium  # noqa: PLC0415  (optional dependency, imported on use)
    except ImportError:
        return None
    try:
        pdf = pdfium.PdfDocument(path)
    except Exception:
        return None
    try:
        return len(pdf)
    finally:
        pdf.close()


def check_page_count(pages: Optional[int], what: str = "The document") -> None:
    """Refuse a document over `MAX_PAGES` (422 `limit_exceeded`; CLI exit 4)."""
    if pages is None:
        return
    import tool_limits  # noqa: PLC0415  (repo root)

    tool_limits.MAX_PAGES.check(
        pages,
        detail=(
            f"{what} has {pages} pages; the limit is {tool_limits.MAX_PAGES.get()} (MAX_PAGES). "
            "Split it, or raise the limit."
        ),
    )


def extract_pdf(
    path: str, doc_id: Optional[str] = None, keep_vectors: bool = False
) -> DigitalDocument:
    """Layer A for PDF, light engine — `api_util/digital_pdf.py` (`keep_vectors` for an office
    document's rendering, whose drawings are boxed from its vector paths)."""
    from api_util.digital_pdf import extract_pdf as _extract  # noqa: PLC0415

    return _extract(path, doc_id or canonical_doc_id(path), ORIGIN_PDF, keep_vectors=keep_vectors)


def extract_docx(
    path: str, doc_id: Optional[str] = None, page_breaks: str = "explicit"
) -> DigitalDocument:
    """The native DOCX reading — `api_util/digital_docx.py`.

    `explicit` breaks by default: the pages of an office document are its rendering's, and Word's
    `lastRenderedPageBreak` (the `auto` mode) would only cut a line where Word once broke a page
    (atrium-digital-convert#9)."""
    from api_util.digital_docx import extract_docx as _extract  # noqa: PLC0415

    return _extract(path, doc_id or canonical_doc_id(path), ORIGIN_DOCX, page_breaks=page_breaks)


def extract(
    path: str,
    doc_id: Optional[str] = None,
    engine: str = "light",
    docling_ir_out: Optional[str] = None,
) -> DigitalDocument:
    """Dispatch on the content, by workflow. Unknown formats fail loudly rather than guessing.

    * PDF — the PDF engine on its own pages (visual);
    * DOCX, DOC, ODT, RTF — native text placed on the pages of the rendering (visual,
      `_extract_rendered`);
    * ODS — sheets through the shared reader; XLSX, XLS — displayed by LibreOffice and read as
      ODS (textual, every cell as the sheet displays it);
    * TXT, CSV, TSV, JSON — as they are (textual, `digital_text.extract_text_only`).

    `docling_ir_out` (the Docling engines): also write Docling's own document and the per-page
    generation facts there (`digital_docling.write_side_files`), for the benchmark.
    """
    if engine not in ENGINES:
        raise ValueError(f"engine must be one of {ENGINES}, got {engine!r}")
    kind = sniff(path)
    doc_id = doc_id or canonical_doc_id(path)
    if engine in DOCLING_ENGINES and kind != "pdf":
        print(
            f"[digital-convert] NOTE - --engine {engine} applies to PDF only: an office document's pages "
            "come from its rendering, read by the light engine. Using the light readers.",
            file=sys.stderr,
        )
    if kind == "pdf":
        check_page_count(_pdf_page_count(path), "The PDF")
        document = extract_pdf(path, doc_id=doc_id)
        if engine in DOCLING_ENGINES:
            try:
                from api_util import digital_docling  # noqa: PLC0415
            except ImportError as exc:  # pragma: no cover - the module itself has no hard deps
                raise missing_dependency(
                    "docling", "docling", "requirements_digital_docling.txt"
                ) from exc
            refine = (
                digital_docling.refine_with_docling
                if engine == "docling"
                else digital_docling.refine_with_docling_vlm
            )
            document = refine(path, document, ir_out=docling_ir_out)
        # No refusal (atrium-project#84 §1): a page whose text layer is a prior OCR run needs
        # the ATR like any page whose text cannot be used (`assess_page`, `needs_atr`). Until
        # #84 a PDF mostly of such pages was refused whole (422 `ocr_text_layer`).
    elif kind in RENDERED_KINDS:
        document = _extract_rendered(path, doc_id, kind)
    elif kind in ("xls", "xlsx"):
        from api_util.digital_legacy import extract_legacy  # noqa: PLC0415

        document = extract_legacy(
            path,
            doc_id,
            kind,
            read_converted=lambda converted, converted_kind: _read_native(
                converted, doc_id, converted_kind
            ),
        )
    elif kind in TEXT_ONLY_KINDS:
        from api_util.digital_text import extract_text_only  # noqa: PLC0415

        document = extract_text_only(path, doc_id, kind, max_file_mb=_upload_mb())
    else:
        document = _read_native(path, doc_id, kind)
    document.kind = document.kind or kind
    document.workflow = WORKFLOWS[kind]
    check_page_count(len(document.pages))
    return document


def _upload_mb() -> Optional[float]:
    try:
        import tool_limits  # noqa: PLC0415  (repo root)
    except ImportError:  # pragma: no cover
        return None
    return tool_limits.MAX_UPLOAD.get()


def _extract_rendered(path: str, doc_id: str, kind: str) -> DigitalDocument:
    """An office document: its native text on the pages of its rendering (atrium-digital-convert#9).

    The text is read natively (`digital_docx` for DOCX, and for a DOC through its DOCX; the shared
    reader for ODT and RTF); the document is rendered by LibreOffice (`office_render.render_pdf`,
    from a copy with its tracked changes accepted — a DOC from its converted DOCX, so both read
    the same text), the rendering is read by the light PDF engine, and `render_place.place` puts the
    native text on the rendered pages. The result keeps the ORIGINAL's identity; the rendering's
    facts and bytes go with it for the paradata and the visual steps."""
    import tempfile  # noqa: PLC0415

    from api_util.digital_legacy import MEDIA_TYPES as LEGACY_MEDIA  # noqa: PLC0415
    from api_util.digital_legacy import ORIGINS, convert_legacy  # noqa: PLC0415
    from api_util.office_render import render_pdf  # noqa: PLC0415
    from api_util.render_place import place  # noqa: PLC0415

    with tempfile.TemporaryDirectory(prefix="digital_render_") as workdir:
        if kind == "doc":
            converted, conversion = convert_legacy(path, kind, os.path.join(workdir, "convert"))
            native = _read_native(converted, doc_id, "docx")
            native.origin = ORIGINS[kind]
            native.media_type = LEGACY_MEDIA[kind]
            native.conversion = conversion
            native.notes.append(f"converted:{kind}->{conversion['to']}")
            source, source_kind = converted, "docx"
        else:
            native = _read_native(path, doc_id, kind)
            source, source_kind = path, kind
        pdf, facts = render_pdf(source, source_kind, os.path.join(workdir, "render"))
        facts["from"] = kind
        check_page_count(_pdf_page_count(pdf), "The rendered document")
        rendered = extract_pdf(pdf, doc_id=doc_id, keep_vectors=True)
        with open(pdf, "rb") as handle:
            rendered_bytes = handle.read()
    document = place(native, rendered)
    document.doc_id = doc_id
    document.sha512 = sha512_file(path)
    document.filename = os.path.basename(path)
    document.kind = kind
    facts["pages"] = len(rendered.pages)
    document.rendering = facts
    document.rendered_pdf = rendered_bytes
    document.use("libreoffice")
    return document


def _read_native(path: str, doc_id: str, kind: str) -> DigitalDocument:
    """DOCX through this repository's reader; ODT/ODS/RTF through the shared reader."""
    if kind == "docx":
        document = extract_docx(path, doc_id=doc_id)
        document.kind = "docx"
        return document
    from api_util.digital_text import extract_text_document  # noqa: PLC0415

    try:
        import tool_limits  # noqa: PLC0415  (repo root)

        max_file_mb, max_pages = tool_limits.MAX_UPLOAD.get(), tool_limits.MAX_PAGES.get()
    except ImportError:  # pragma: no cover
        max_file_mb, max_pages = None, None
    return extract_text_document(path, doc_id, kind, max_file_mb=max_file_mb, max_pages=max_pages)


# ──────────────────────────────────────────────────────────────────────────────
# Layer C — the development dict (the Markdown and /describe views) and docproc
# ──────────────────────────────────────────────────────────────────────────────


def _page_rows(doc: DigitalDocument) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for page in doc.pages:
        row: Dict[str, Any] = {"page": page.page, "page_index": page.page_index}
        # Absent, never null: a line-less page has nothing to decode. The decode score only:
        # the page's quality score and band are ocr-postprocess's (D18 rule 3).
        if page.decode_score is not None:
            row["decode_score"] = page.decode_score
        if page.width and page.height:
            row["canvas"] = {"width": page.width, "height": page.height, "unit": page.unit}
        if page.needs_ocr:
            row["needs_ocr"] = True
            row["needs_ocr_reason"] = page.needs_ocr_reason
        row["text_layer"] = text_layer_of(page)
        rows.append(row)
    return rows


def _line_rows(doc: DigitalDocument) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for line in doc.all_lines():
        row: Dict[str, Any] = {"page": line.page, "line": line.line, "text": line.text}
        if line.bbox:
            row["bbox"] = line.bbox
        if line.group_id is not None:
            row["group_id"] = line.group_id
        # The decode verdict is a flag, as on docproc lines (D18 rule 2): `json_to_md` drops
        # the line, and no line category or quality score is written (the record builder's).
        if line.decode:
            row["flags"] = [decode_flag(line.decode)]
        if line.decode_score is not None:
            row["decode_score"] = line.decode_score
        if line.lang:
            row["lang"] = line.lang
        # Semantic style only — bold/italic/heading_level, plus `region` for page furniture
        # and footnotes. Typeface and point size are deliberately dropped: a reader can act on
        # "this was a heading" and cannot act on "this was Helvetica 12pt".
        style: Dict[str, Any] = {}
        if line.bold:
            style["bold"] = True
        if line.italic:
            style["italic"] = True
        if line.heading_level:
            style["heading_level"] = line.heading_level
        if line.region:
            style["region"] = line.region
        if style:
            row["style"] = style
        rows.append(row)
    return rows


def _table_rows(doc: DigitalDocument) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for page in doc.pages:
        for table in page.tables:
            rows.append(
                {
                    "table_id": table.table_id,
                    "page": table.page,
                    "caption": table.caption,
                    "n_rows": table.n_rows,
                    "n_cols": table.n_cols,
                    "group_id": table.group_id,
                    "cells": table.cells,
                }
            )
    return rows


def _content_text(doc: DigitalDocument) -> str:
    """Reading-order text for search: no `garbled` line, no running headers or footers.

    Furniture repeats on every page and says nothing about the document's content; a
    footnote does, so it stays.
    """
    return "\n".join(
        line.text
        for line in doc.all_lines()
        if line.decode != DECODE_GARBLED and line.region not in (REGION_HEADER, REGION_FOOTER)
    )


#: `record_type` of the development dict: record-shaped, never a record (atrium-project#84).
DEVELOPMENT_RECORD_TYPE = "digital-convert-development"


def development_dict(doc: DigitalDocument) -> Dict[str, Any]:
    """The document as a record-shaped development dict: what `json_to_md` renders as Markdown
    and `/describe` assesses. It is not the ATRIUM record and is never stored: since record
    schema 2.0 (atrium-project#84) digital-convert writes docproc, and the record is built from
    it by ocr-postprocess. No run data and no licence; the layout cues (`group_id`, `style`,
    `tables`) and the page verdicts docproc carries are kept for the views."""
    return {
        "record_type": DEVELOPMENT_RECORD_TYPE,
        "doc_id": doc.doc_id,
        "source": {
            k: v
            for k, v in {
                "sha512": doc.sha512,
                "filename": doc.filename,
                "media_type": doc.media_type,
                "origin": doc.origin,
                "page_count": len(doc.pages),
            }.items()
            if v not in ("", None)
        },
        "pages": _page_rows(doc),
        "lines": _line_rows(doc),
        "content": {"text": _content_text(doc) or None, "reading_order": doc.reading_order},
        "tables": _table_rows(doc),
    }


def seed_doc_id(seed: Optional[Dict[str, Any]]) -> Optional[str]:
    """The seed's `doc_id` (AMČR's file id), which wins over one derived from a file name."""
    if not isinstance(seed, dict):
        return None
    value = seed.get("doc_id")
    return str(value) if isinstance(value, str) and value.strip() else None


def prepare(
    input_path: str,
    baseline: Optional[str] = None,
    doc_id: Optional[str] = None,
    engine: str = "light",
    docling_ir_out: Optional[str] = None,
) -> Tuple[DigitalDocument, Dict[str, Any]]:
    """Layers A–C for one file: the normalised document and its development dict.

    A seed (``baseline``) is read, never written: its `source.sha512` is verified against the
    original first (`verify_seed_digest`), so a mismatched seed never reaches a reader, and its
    `doc_id` names the document."""
    verify_seed_digest(input_path, baseline)
    doc_id = seed_doc_id(open_record(baseline)) or doc_id
    document = normalize(
        extract(input_path, doc_id=doc_id, engine=engine, docling_ir_out=docling_ir_out)
    )
    if not document.sha512:
        document.sha512 = sha512_file(input_path)
    document.use("jsonschema")  # the docproc gate runs on every output
    return document, development_dict(document)


def build_development(
    input_path: str,
    baseline: Optional[str] = None,
    doc_id: Optional[str] = None,
    engine: str = "light",
) -> Dict[str, Any]:
    """The development dict, written nowhere — for in-memory consumers.

    `api_util/doc_to_visual_md.py` renders PDF/DOCX to Markdown through this, so the LLM's
    diet and the docproc come from one reading (G8). A seed (`baseline`) is checked as for a
    conversion."""
    _, dev = prepare(input_path, baseline=baseline, doc_id=doc_id, engine=engine)
    return dev


# ──────────────────────────────────────────────────────────────────────────────
# Layer D — docproc, validated, and the run's paradata
# ──────────────────────────────────────────────────────────────────────────────

#: AMČR distribution names (atrium-project#84). The original's is whatever the workflow passes in
#: (`--original-name`, `/reformat`'s `original_name`), `original` without one (`ORIGINAL_DISTRIBUTION`,
#: from the shared `atrium_paradata`; atrium-project#84, 13 December): no step renames it.
RECORD_DISTRIBUTION = "atrium/document-json"
#: The rendered PDF of an office document (atrium-digital-convert#9): the pages the docproc's page
#: numbers and boxes refer to. Not stored: named in `result` by its SHA-512, `stored: false`, for
#: every office document, because the docproc is built on it (atrium-project#84 decision 5). It is
#: handed over when the ATR or page-classification reads it (`rendered_pdf_read`). Whether AMČR
#: stores it, and under which name, is AMČR's; the shared stand-in
#: (`atrium_paradata.RENDERED_PDF_DISTRIBUTION`) holds until then.
RENDERED_DISTRIBUTION = RENDERED_PDF_DISTRIBUTION


def rendered_pdf_read(document: DigitalDocument, docproc: Dict[str, Any]) -> bool:
    """Whether an office document's rendered PDF is read downstream (atrium-project#84 decisions
    4 and 5): by the ATR when a page is forced to it (the whole document goes there, as the
    rendered PDF, whose pages and boxes the docproc's are), or by page-classification when a page
    holds a `figure` block (decision 6). Only then is it handed over."""
    from api_util import docproc_writer  # noqa: PLC0415

    return document.rendered_pdf is not None and (
        docproc_writer.needs_atr(docproc) or bool(docproc_writer.figure_pages(docproc))
    )


def _paradata_logger(paradata_dir: str, config: Dict[str, Any]) -> Optional[Any]:
    try:
        from atrium_paradata import ParadataLogger  # noqa: PLC0415
    except ImportError:
        return None
    return ParadataLogger(PROGRAM, config, paradata_dir=paradata_dir, config_dir=REPO_ROOT)


def run_config(
    input_name: str,
    engine: str,
    markdown: bool = False,
    describe: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """The run's configuration as its paradata records it, for the command line and the service
    alike (atrium-project#72); the service adds the `endpoint` it was called on. Settings only
    (atrium-project#84 decision 1): the original is the paradata's `original` input, by SHA-512."""
    config: Dict[str, Any] = {"engine": engine}
    if markdown:
        config["markdown"] = True
    if describe is not None:
        config["describe"] = dict(describe)
    return config


def record_run(
    logger: Any,
    document: DigitalDocument,
    docproc: Dict[str, Any],
    original: Dict[str, Any],
    docproc_data: bytes,
    seed: Optional[Dict[str, Any]] = None,
    original_name: Optional[str] = None,
) -> None:
    """Paradata 3.0 of one conversion (atrium-project#84, H14): the original read (under
    `original_name`, the name the workflow passed, else `original`; and the seed if one was sent,
    by SHA-512), the docproc written (`atr/docproc-json`, marked
    `stored: false` when a page needs the ATR: the ATR's docproc is then the stored one), the
    parameters that shaped it, the splits it rests on, and the components used, as facts.

    An office document's rendering (atrium-digital-convert#9) adds the pinned export options to
    `parameters` and LibreOffice with its version to `components`; the rendered PDF itself is in
    `result` by SHA-512, `stored: false`, for every office document (atrium-project#84 decision 5:
    the docproc's pages and boxes are its), whether or not this run hands it over. A drawing that
    could not be boxed on the rendering is counted in `parameters.figures_without_box`. A visual
    input names the rule by which a glyph painted more than once is read once
    (`parameters.overprint`, #5), and counts the copies the PDF engine left out when there are any
    (`parameters.overprinted_glyphs`) and the lines they were left out of (`doubled_glyph_lines`).
    A PDF also names its picture rules and what they did (`pictures`, `figure_text`,
    `spatial_images_num` and the counts beside it, among them the lines that are part of a picture
    by the part they lie on, `figure_text_lines`; #5, 12-08 and 12-09) and the lost-letter rule
    (`lost_letters`). A text-only input's wrapped lines are `split` notes in `limits` (D13)."""
    from api_util import docproc_writer  # noqa: PLC0415

    logger.add_input(original_distribution(original_name), **original)
    if seed is not None:
        logger.add_input(RECORD_DISTRIBUTION, **seed)
    logger.add_output(
        docproc_writer.DISTRIBUTION,
        docproc_data,
        media_type="application/json",
        stored=not docproc_writer.needs_atr(docproc),
    )
    logger.set_parameter("engine", document.engine)
    logger.set_parameter("workflow", document.workflow)
    if document.conversion and document.conversion.get("locale"):
        # #9: the locale LibreOffice displayed a spreadsheet's numbers and dates in.
        logger.set_parameter("spreadsheet_locale", document.conversion["locale"])
    if document.workflow != WORKFLOW_TEXTUAL and any(
        page.text_layer == TEXT_LAYER_BLANK and not page.lines for page in document.pages
    ):
        # D29: what made a text-less page `blank` (routed `empty`) rather than one for the ATR.
        from api_util import digital_pdf  # noqa: PLC0415

        logger.set_parameter(
            "blank_page",
            {"render_dpi": digital_pdf.BLANK_RENDER_DPI, "ink_level": digital_pdf.BLANK_INK_LEVEL},
        )
    if document.workflow != WORKFLOW_TEXTUAL:
        # What a page shows (its `figure` blocks; atrium-project#84 decisions 3, 6): the smallest
        # image counted as a picture, and the drawings the rendering could not box.
        from api_util.digital_ir import GRAPHIC_MIN_SIDE  # noqa: PLC0415

        logger.set_parameter("graphic_min_side_pt", GRAPHIC_MIN_SIDE)
        unboxed = docproc_writer.figures_without_box(docproc)
        if unboxed:
            logger.set_parameter("figures_without_box", unboxed)
        # #5: a glyph painted twice or more (a text shadow, fake bold) is read once, from its last
        # copy; the rule, and how many copies it left out when there were any.
        from api_util import digital_pdf  # noqa: PLC0415

        logger.set_parameter(
            "overprint",
            {
                "min_overlap": digital_pdf.OVERPRINT_MIN_OVERLAP,
                "size_ratio": digital_pdf.OVERPRINT_SIZE_RATIO,
                # 12-08: a shadow offset by more than half a narrow glyph, and letter pairs
                "shadow": {
                    "max_offset_em": digital_pdf.SHADOW_MAX_OFFSET,
                    "min_rise_em": digital_pdf.SHADOW_MIN_RISE,
                    "min_overlap": digital_pdf.SHADOW_MIN_OVERLAP,
                    "min_run": digital_pdf.SHADOW_MIN_RUN,
                    "min_chars": digital_pdf.SHADOW_MIN_CHARS,
                },
                "pairs": {
                    "min_pairs": digital_pdf.DOUBLED_MIN_PAIRS,
                    "min_overlap": digital_pdf.DOUBLED_MIN_OVERLAP,
                },
            },
        )
        if document.overprinted_glyphs:
            logger.set_parameter("overprinted_glyphs", document.overprinted_glyphs)
        doubled_lines = sum(
            1 for line in document.all_lines() if REPAIR_DOUBLED_GLYPHS in line.repairs
        )
        if doubled_lines:
            logger.set_parameter("doubled_glyph_lines", doubled_lines)
    if document.workflow != WORKFLOW_TEXTUAL and any(
        page.pictures is not None for page in document.pages
    ):
        # #5 (12-08): a PDF's pictures (images and drawings close together merged, logos and
        # backgrounds left out) and the text inside them; the rules, and what they did.
        from api_util import digital_graphics  # noqa: PLC0415

        logger.set_parameter("pictures", digital_graphics.rule())
        logger.set_parameter("figure_text", digital_graphics.text_rule())
        stats = document.picture_stats
        logger.set_parameter("spatial_images_num", int(stats.get("pictures", 0)))
        for key, name in (
            ("images_merged", "images_merged"),
            ("dropped_small", "figures_dropped_small"),
            ("dropped_background", "figures_dropped_background"),
            ("dropped_repeated", "figures_dropped_repeated"),
            ("dropped_under_text", "figures_dropped_under_text"),
            ("images_text_background", "images_text_background"),
            ("images_one_colour", "images_one_colour"),
            ("images_clipped", "images_clipped"),
            ("images_clipped_away", "images_clipped_away"),
            ("images_clip_unread", "images_clip_unread"),
            ("strokes_clipped", "strokes_clipped"),
            ("strokes_clipped_away", "strokes_clipped_away"),
            ("frames", "figure_frames"),
        ):
            if stats.get(key):
                logger.set_parameter(name, int(stats[key]))
        # #5, 12-09: the lines that are part of a picture, kept, by the part they lie on.
        by_part = {
            part: int(stats[f"figure_text:{part}"])
            for part in digital_graphics.PARTS
            if stats.get(f"figure_text:{part}")
        }
        if by_part:
            logger.set_parameter("figure_text_lines", by_part)
    if document.kind == "pdf" and document.workflow != WORKFLOW_TEXTUAL:
        # #5 (12-08): a page losing letters to unmapped glyphs is re-read by the ATR.
        logger.set_parameter(
            "lost_letters",
            {
                "word_share": lost_letter_word_share(),
                "min_words": LOST_LETTER_MIN_WORDS,
                "scope": "the page's words, its running header and footer included",
                "document_share": lost_letter_document_share(),
            },
        )
        # #5 (12-10): the captions, list items and footnotes the text was found to hold, and how.
        logger.set_parameter("structure", structure_rule())
        for key in ("captions", "list_items", "footnotes"):
            if document.structure_stats.get(key):
                logger.set_parameter(f"{key}_num", int(document.structure_stats[key]))
    versions: Dict[str, str] = {}
    if document.rendering is not None:
        from api_util.office_render import CONVERT_TO  # noqa: PLC0415

        logger.add_output(
            RENDERED_DISTRIBUTION,
            sha512=document.rendering["sha512"],
            media_type="application/pdf",
            stored=False,
        )
        logger.set_parameter("render", CONVERT_TO)
        if document.rendering.get("version"):
            versions["libreoffice"] = str(document.rendering["version"])
    elif document.conversion and document.conversion.get("tool") == "libreoffice":
        from api_util.office_render import libreoffice_version  # noqa: PLC0415

        version = libreoffice_version()
        if version:
            versions["libreoffice"] = version
    for limit, value, count, detail in document.splits:
        logger.note_limit(limit, value, "split", count, detail)
    # The heavy engines' settings and counts (#5, 12-13): the layout preset and table mode, a VLM's
    # preset and engine, what its mapping left unbacked (`digital_docling`).
    for key, value in document.engine_params.items():
        logger.set_parameter(key, value)
    versions = {**document.component_versions, **versions}
    for name in document.components:
        logger.log_component(name, version=versions.get(name))


def docproc_bytes(docproc: Dict[str, Any]) -> bytes:
    """The bytes a docproc is written and named (SHA-512) by."""
    return (json.dumps(docproc, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def convert(
    input_path: str,
    out_path: Optional[str] = None,
    baseline: Optional[str] = None,
    doc_id: Optional[str] = None,
    out_dir: str = ".",
    engine: str = "light",
    paradata_dir: Optional[str] = None,
    rendered_out: Optional[str] = None,
    markdown_out: Optional[str] = None,
    describe_out: Optional[str] = None,
    include_text: bool = True,
    layers: Optional[str] = None,
    stored_docproc: Optional[str] = None,
    teitok: Optional[str] = None,
    embed_model: Optional[str] = None,
    topic_model: Optional[str] = None,
    docling_ir_out: Optional[str] = None,
    original_name: Optional[str] = None,
) -> str:
    """A → D for one file. Returns the written docproc's path (`<doc_id>.docproc.json` in
    `out_dir` unless `out_path` names one).

    With `paradata_dir`, the run also writes its paradata record there (`record_run()`), naming
    the original by `original_name`, the workflow's name for it (`original` without one;
    ValueError, before anything is read, for a name that cannot be the original's). A
    failed conversion writes no docproc, and its paradata say `failed` (D13).

    With `rendered_out`, an office document's rendered PDF is written there too when it is read
    downstream (`rendered_pdf_read`, atrium-project#84 decision 5): by the ATR when a page is forced
    to it, by page-classification when a page holds a `figure` block. A rendered PDF that is read
    but not asked for is not written, with a NOTE; LibreOffice's output differs per run, so a later
    step uses the bytes handed over, never a re-render. The paradata name it (`stored: false`) for
    every office document either way. A PDF or a textual input has none.

    The two views `POST /reformat` and `POST /describe` add, run by the same code
    (`service/describe.py`, atrium-project#72): `markdown_out` writes the development dict as
    annotated Markdown (`markdown=true`), `describe_out` the per-page assessment.

    Research branch: with `describe_out`, `layers` adds the describe layers to the assessment, as `/describe`'s
    `layers` does (`service.describe.describe_layers`): from the record (`baseline`, the full record), the stored
    docproc (`stored_docproc`; else the docproc of this run, when no page goes to the ATR) and the TEITOK file
    (`teitok`). They are built before anything is written, so a layer that fails leaves no file.

    Research branch: with a Docling engine, `docling_ir_out` also writes Docling's own document and its
    per-page facts (`digital_docling.write_side_files`) — written before D13 is checked, so a VLM reading
    that stopped short leaves them for the benchmark and no docproc.
    """
    from api_util import docproc_writer  # noqa: PLC0415
    from service import describe as views  # noqa: PLC0415

    requested = views.parse_layers(layers) if describe_out is not None else []
    settings = views.layer_settings(embed_model, topic_model) if requested else None
    original_name = original_distribution(original_name)
    logger = None
    if paradata_dir:
        config = run_config(
            input_path,
            engine,
            markdown=markdown_out is not None,
            describe=views.describe_config(include_text, requested, settings)
            if describe_out is not None
            else None,
        )
        logger = _paradata_logger(paradata_dir, config)
    try:
        # What the service checks before it converts, in its order: an empty file, then a seed
        # that cannot be opened (atrium-project#72).
        if os.path.isfile(input_path) and os.path.getsize(input_path) == 0:
            raise DigitalInputError(
                "corrupt", f"the file {os.path.basename(input_path)!r} is empty"
            )
        seed = open_record(baseline)
        if seed is None:
            baseline = None  # an empty file counts as none, as an empty part does
        document, dev = prepare(
            input_path,
            baseline=baseline,
            doc_id=doc_id,
            engine=engine,
            docling_ir_out=docling_ir_out,
        )
        docproc = docproc_writer.build_docproc(document)
        data = docproc_bytes(docproc)
        built = None
        if requested:
            stored = None
            if stored_docproc:
                with open(stored_docproc, encoding="utf-8") as fh:
                    stored = json.load(fh)
            built = views.describe_layers(
                requested,
                seed,
                views.layer_docproc(docproc, stored),
                teitok,
                run=logger,
                stored_docproc=stored_docproc,
                settings=settings,
            )
        written = out_path or os.path.join(out_dir, f"{document.doc_id}.docproc.json")
        _write_bytes(written, data)
        read = rendered_pdf_read(document, docproc)
        if rendered_out:
            if document.rendered_pdf is None:
                print(
                    f"[digital-convert] NOTE - --rendered-out: a {document.kind.upper()} is not rendered "
                    f"(only DOCX, DOC, ODT and RTF are); nothing written",
                    file=sys.stderr,
                )
            elif not read:
                print(
                    "[digital-convert] NOTE - --rendered-out: no page goes to the ATR and none holds a "
                    "figure, so nothing reads the rendered PDF; nothing written",
                    file=sys.stderr,
                )
            else:
                _write_bytes(rendered_out, document.rendered_pdf)
                print(f"[digital-convert] wrote {rendered_out}")
        elif read:
            print(
                "[digital-convert] NOTE - the ATR / page-classification need the rendered PDF: pass "
                "--rendered-out to write it",
                file=sys.stderr,
            )
        if markdown_out is not None or describe_out is not None:
            _write_views(
                document,
                dev,
                written,
                markdown_out,
                describe_out,
                include_text,
                logger,
                built,
            )
    except Exception as exc:
        if logger is not None:
            logger.fail(f"{getattr(exc, 'reason', type(exc).__name__)}: {exc}")
            logger.finalize(input_total=1, processed_total=0)
        raise
    if logger is not None:
        record_run(
            logger,
            document,
            docproc,
            {"path": input_path, "media_type": document.media_type},
            data,
            {"path": baseline, "media_type": "application/json"} if baseline else None,
            original_name=original_name,
        )
        logger.log_success("docproc_json")
        logger.log_document_success()
        logger.finalize(input_total=1)
    return written


def _write_bytes(path: str, data: bytes) -> None:
    """Write-then-rename."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp_path = f"{path}.tmp"
    with open(tmp_path, "wb") as fh:
        fh.write(data)
    os.replace(tmp_path, path)


def _write_json(path: str, data: Dict[str, Any]) -> None:
    """Write-then-rename."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp_path = f"{path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    os.replace(tmp_path, path)


def view_path(output_path: str, doc_id: str, requested: str, suffix: str) -> str:
    """The path of a view: the one asked for, or `<doc_id><suffix>` beside the docproc."""
    if requested:
        return requested
    return os.path.join(os.path.dirname(output_path) or ".", f"{doc_id}{suffix}")


def _write_views(
    document: DigitalDocument,
    data: Dict[str, Any],
    output_path: str,
    markdown_out: Optional[str],
    describe_out: Optional[str],
    include_text: bool,
    logger: Optional[Any],
    layers: Optional[Dict[str, Any]] = None,
) -> None:
    """`--describe` and `--markdown`: the service's two views, from the service's own code; `layers`, the research
    layers asked for, go into the assessment as `/describe` returns them."""
    from service import describe as views  # noqa: PLC0415

    doc_id = str(data["doc_id"])
    if describe_out is not None:
        assessed = views.describe_document(document, data, include_text=include_text)
        report = {
            "doc_id": doc_id,
            "reader": views.reader_info(document, data),
            "pages": assessed["pages"],
            "summary": assessed["summary"],
        }
        if layers is not None:
            report["layers"] = layers
        target = view_path(output_path, doc_id, describe_out, ".describe.json")
        _write_json(target, report)
        print(f"[digital-convert] wrote {target}")
        if logger is not None:
            logger.log_success("describe_json")
    if markdown_out is not None:
        target = view_path(output_path, doc_id, markdown_out, ".md")
        os.makedirs(os.path.dirname(target) or ".", exist_ok=True)
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(views.render_markdown(data))
        print(f"[digital-convert] wrote {target}")
        if logger is not None:
            logger.log_success("markdown")


# ──────────────────────────────────────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────────────────────────────────────


def build_parser() -> argparse.ArgumentParser:
    """Exposed separately so `--help` is testable in-process (repo convention I1)."""
    parser = argparse.ArgumentParser(
        prog="digital_to_json.py",
        description="Convert a born-digital document into docproc 1.1 (atr/docproc-json; "
        "atrium-project#84, ARUP-CAS/aiscr-docs-pipeline#21). Visual workflow: a PDF on its pages, a DOCX, "
        "DOC, ODT or RTF as its native text on the pages of its LibreOffice rendering; every page is routed "
        "(digital-convert, atr or empty) with its text-layer verdict, and an atr page with its reason. "
        "Textual workflow (no pages to render, never the "
        "ATR): ODS, XLSX, XLS, TXT, CSV, TSV, JSON, extracted as they are, every cell of a sheet as "
        "it displays (an XLSX or XLS through LibreOffice, in cs-CZ; atrium-digital-convert#9). "
        "The ATRIUM record is built from the docproc by ocr-postprocess.",
        epilog="Exit codes: 0 written; 2 dependency missing (LibreOffice for DOCX/DOC/ODT/RTF/XLSX/XLS); 3 "
        "not an input this converter takes (images go to the ATR), a seed whose source.sha512 does "
        "not match (source_digest_mismatch), or a --document-json seed that cannot be opened "
        "(invalid_record); 4 empty, corrupt, encrypted, over the ZIP limits, a failed "
        "conversion or rendering, a reading that would skip content, or over a limit (MAX_PAGES, "
        "LIBREOFFICE_TIMEOUT_S, ODF repeats).",
    )
    parser.add_argument(
        "input",
        help="path to the file (.pdf .docx .doc .odt .rtf; .ods .xlsx .xls .txt .csv .tsv .json)",
    )
    parser.add_argument(
        "--docproc-out",
        "--out",
        dest="out",
        default=None,
        help="output path for the docproc (default <out-dir>/<doc_id>.docproc.json). `--out` is an "
        "alias. Until atrium-project#84 this wrote the record (--document-json-out).",
    )
    parser.add_argument(
        "--document-json",
        default=None,
        help="the AMČR seed (or a record) of the document: its doc_id names the output, and its "
        "source.sha512 is checked against the file. Read only; missing is not an error",
    )
    parser.add_argument("--doc-id", default=None, help="override the derived doc_id")
    parser.add_argument("--out-dir", default=".", help="directory for the default output path")
    parser.add_argument(
        "--paradata-dir",
        default=None,
        help="also write this run's paradata record into DIR (paradata 3.0: the original read "
        "and the docproc written, by distribution name and SHA-512)",
    )
    parser.add_argument(
        "--engine",
        choices=ENGINES,
        default="light",
        help="light (default): pdfplumber / python-docx. docling: Docling layout + table "
        "models for PDF structure (DOCLING_LAYOUT_MODEL, DOCLING_TABLE_MODE) — pip install -r "
        "requirements_digital_docling.txt. docling-vlm (research): an end-to-end VLM through "
        "Docling's VLM pipeline (DOCLING_VLM_MODEL, DOCLING_VLM_ENGINE), its structure over the "
        "light lines, never its own text — requirements_digital_docling_vlm.txt",
    )
    parser.add_argument(
        "--docling-ir-out",
        default=None,
        metavar="PATH",
        help="with --engine docling or docling-vlm: also write Docling's own document (JSON; the "
        "model's text, private research data), its per-page facts (<PATH stem>.pages.jsonl) and "
        "the run's settings (<PATH stem>.run.json), for tools/e2e_bench.py. Written even when a "
        "VLM page stopped short and no docproc is",
    )
    parser.add_argument(
        "--rendered-out",
        default=None,
        metavar="PATH",
        help="also write an office document's rendered PDF (DOCX, DOC, ODT, RTF) when the ATR or "
        "page-classification reads it (a page forced to the ATR, a page with a figure block): the "
        "pages the docproc's page numbers and boxes refer to. Not stored; the paradata name it by "
        "SHA-512 for every office document",
    )
    parser.add_argument(
        "--original-name",
        default=None,
        metavar="NAME",
        help="the original file's AMČR distribution name, as the workflow stores it: the paradata "
        "name the original by it, unchanged (default: original; atrium-project#84)",
    )
    views = parser.add_argument_group(
        "views (what POST /reformat's markdown=true and POST /describe return)"
    )
    views.add_argument(
        "--markdown",
        nargs="?",
        const="",
        default=None,
        metavar="PATH",
        help="also write the document as annotated Markdown (default <doc_id>.md beside the docproc)",
    )
    views.add_argument(
        "--describe",
        nargs="?",
        const="",
        default=None,
        metavar="PATH",
        help="also write the per-page assessment of POST /describe (default <doc_id>.describe.json "
        "beside the docproc), from what the converter read; it calls no other tool",
    )
    views.add_argument(
        "--no-text",
        dest="include_text",
        action="store_false",
        help="with --describe: leave each page's text out of pages[].text",
    )
    research = parser.add_argument_group(
        "research layers (with --describe; what POST /describe's `layers` returns, api_util/describe_layers.py)"
    )
    research.add_argument(
        "--layers",
        default=None,
        help="a comma-separated subset of items, repetition, topics, embeddings; needs --document-json to be the "
        "full record built from this document",
    )
    research.add_argument(
        "--stored-docproc",
        default=None,
        metavar="PATH",
        help="the stored docproc the record was built from (needed when a page goes to the ATR)",
    )
    research.add_argument(
        "--teitok", default=None, metavar="PATH", help="nlp-enrich's TEITOK file (for embeddings)"
    )
    research.add_argument(
        "--embed-model",
        default=None,
        help="the embeddings' encoder (default $DESCRIBE_EMBED_MODEL, else BAAI/bge-m3)",
    )
    research.add_argument(
        "--topic-model",
        default=None,
        metavar="PATH",
        help="a topic model folder tools/describe_corpus.py --fit-topics wrote (default $DESCRIBE_TOPIC_MODEL)",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    research = (args.layers, args.stored_docproc, args.teitok, args.embed_model, args.topic_model)
    if args.describe is None and any(v is not None for v in research):
        parser.error(
            "--layers, --stored-docproc, --teitok, --embed-model and --topic-model go with --describe"
        )
    if args.docling_ir_out and args.engine not in DOCLING_ENGINES:
        parser.error("--docling-ir-out goes with --engine docling or docling-vlm")
    try:
        original_distribution(args.original_name)
    except ValueError as exc:
        parser.error(f"--original-name: {exc}")
    try:
        written = convert(
            args.input,
            out_path=args.out,
            baseline=args.document_json,
            doc_id=args.doc_id,
            out_dir=args.out_dir,
            engine=args.engine,
            paradata_dir=args.paradata_dir,
            rendered_out=args.rendered_out,
            markdown_out=args.markdown,
            describe_out=args.describe,
            include_text=args.include_text,
            layers=args.layers,
            stored_docproc=args.stored_docproc,
            teitok=args.teitok,
            embed_model=args.embed_model,
            topic_model=args.topic_model,
            docling_ir_out=args.docling_ir_out,
            original_name=args.original_name,
        )
    except LayerInputError as exc:
        # The research layers' inputs (api_util/describe_layers.py): missing, unreadable, or not of one document.
        print(f"[digital-convert] {exc.cause}: {exc.detail}", file=sys.stderr)
        return 3
    except DigitalInputError as exc:
        print(f"[digital-convert] {exc.reason}: {exc}", file=sys.stderr)
        return exc.exit_code
    except LimitExceeded as exc:
        print(f"[digital-convert] limit_exceeded: {exc.detail}", file=sys.stderr)
        return 4
    except ContentLimitError as exc:
        # D13 (atrium-project#84): a limit that would cut content fails the run; nothing written.
        print(f"[digital-convert] limit_exceeded: {exc}", file=sys.stderr)
        return 4
    except RuntimeError as exc:  # a missing optional dependency, reported as advice
        print(f"[digital-convert] {exc}", file=sys.stderr)
        return 2
    print(f"[digital-convert] wrote {written}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
