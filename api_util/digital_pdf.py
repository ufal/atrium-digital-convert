"""
api_util/digital_pdf.py — the light PDF engine of `digital_to_json.py` (Layer A, Issue #18).

pdfplumber (MIT) for words, geometry, fonts and ruled tables; pypdfium2 (Apache-2.0 /
BSD-3-Clause, already a pdfplumber dependency) for the per-page census pdfplumber cannot
give: page labels and the text render mode that marks an OCR layer. Both are imported
lazily — the base install and the fast lane never pay for them.

What this module fixes, against the #10 §9 measurement (gap register G1, G2, G7):

* **Words, not characters (G2).** Lines used to be every char with the same `round(top)`,
  joined with "". Words separated by positioning rather than a space character came out
  glued (`MALASTRANA'SMFF`), and the two columns of a page merged into one line. Now words
  come from `extract_words()` (a gap wider than a fraction of the font size is a word
  break), a line is split wherever a column-sized gap opens, and a page is read band by
  band, column by column.
* **Pages without text (G1).** A page with no text layer is `text_layer = "none"`, which
  Layer B turns into `needs_ocr` with the reason "no extractable text layer" — naming what the
  page draws (images, vector paths: a scan, curves-for-letters) or that it draws nothing a
  parser can see. alto-postprocess #31 classifies such a page the same way.
* **OCR layers (G7).** Invisible text (render mode 3) over a page image is a prior OCR
  run's output: `text_layer = "ocr"`. The document-level decision (refuse or flag) is
  `digital_to_json`'s, mirroring atrium-alto-postprocess `default_source_origin` (#31).

And the layout cues the #18 mapping table promises: running headers and footers
(`style.region`), headings by font size (`style.heading_level`), ruled tables (`tables[]`,
the legacy `pdf_to_md` had them), PDF page labels (`iv`, `A-1`) as `pages[].page`.

The AMČR samples (atrium-digital-convert#5) added what born-digital reports from Word and
Acrobat do to words: a glyph painted twice or more at one place (a text shadow, fake bold) is
read once (`_overprints`); a font switch inside a word, small capitals set in two sizes, and text
on a 90° baseline are joined back into words (`_merge_split_words`); and headings are judged
against the body text of `digital` pages only (`_assign_headings`).

Coordinates stay pdfplumber's `top`/`bottom` pair — top-left origin, points — exactly what
`$defs/bbox` requires; the bottom-up `y0`/`y1` are never read.
"""

from __future__ import annotations

import ctypes
import dataclasses
import hashlib
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import (
    AbstractSet,
    Any,
    Callable,
    Dict,
    List,
    Mapping,
    NamedTuple,
    Optional,
    Sequence,
    Set,
    Tuple,
)

from api_util import digital_graphics
from api_util.digital_ir import (
    FIGURE_GROUP_PREFIX,
    GRAPHIC_MIN_SIDE,
    REGION_FIGURE,
    REGION_FOOTER,
    REGION_FOOTNOTE,
    REGION_HEADER,
    REPAIR_DOUBLED_GLYPHS,
    TABLE_GROUP_PREFIX,
    TEXT_LAYER_BLANK,
    TEXT_LAYER_DIGITAL,
    TEXT_LAYER_NONE,
    TEXT_LAYER_OCR,
    DigitalDocument,
    DigitalInputError,
    DigitalLine,
    DigitalPage,
    DigitalTable,
    PageFrame,
    PagePicture,
    font_flags,
    in_table,
    is_inverted,
    missing_dependency,
    renumber_lines,
    sha512_file,
    unmapped_to_replacement,
)
from api_util.pdf_coverage import FORM_DEPTH, image_coverage, object_box, to_page

#: A page without text is `blank` (D29: routed `empty`, not to the ATR) only when its rendering, at this
#: resolution, has no pixel darker than `BLANK_INK_LEVEL` (0 black, 255 white). Any mark keeps it `none`.
BLANK_RENDER_DPI = 50
BLANK_INK_LEVEL = 250

#: A gap wider than this share of the font size starts a new word. pdfplumber's default is
#: an absolute 3 pt, which glues words set with tight justification in small type and
#: splits letter-spaced headings in large type; a ratio holds across sizes.
WORD_GAP_RATIO = 0.2

#: The default of `FURNITURE_ONLY_IMAGE_COVERAGE` (tool_limits.py): the share of a page its
#: images must cover for a page whose only text is its running header or footer to be `none`.
#: Measured on the AMČR samples (#5): it catches the two pages there that are a page number over
#: a scan, and none of the 36 pages of one report that carry a running header over two figures.
FURNITURE_ONLY_IMAGE_COVERAGE = 0.85

#: Two neighbouring words on one baseline are one word set in two fonts (see
#: `_merge_split_words`) when the gap between them is at most this share of the font size —
#: the word-gap tolerance itself — and they overlap by at most `MERGE_OVERLAP_RATIO` of it.
FONT_SWITCH_GAP_RATIO = WORD_GAP_RATIO
MERGE_OVERLAP_RATIO = 0.25

#: Small capitals emulated by the producer (Word, Distiller): a full-size capital, then the rest
#: of the word in capitals of this share of its size, on its baseline, with no gap ("O" + "BRÁZEK",
#: #5). A drop cap is far larger than the word after it, a raised superscript sits above it.
SMALL_CAPS_MIN_RATIO = 0.6
SMALL_CAPS_MAX_RATIO = 0.9
#: How far the bottoms of the two seam characters may differ, as a share of the larger size: a
#: smaller size of one font differs by its descent (0.4 pt at 10 pt); a `Ts` rise by far more.
SMALL_CAPS_RISE_RATIO = 0.15

#: A glyph painted more than once at almost one place is one glyph (`_overprints`, #5): a text
#: shadow (a grey copy 1-2 pt off, painted first), fake bold (2-4 copies 0.3 pt apart), a glyph
#: painted again where two pieces of text meet. pdfplumber reads every copy ("HHoossttiivviiccee",
#: "Národní Národní"). Two characters are copies when their text and direction are the same, their
#: boxes overlap by at least this share of the narrower width and of the smaller height, and their
#: sizes are within `OVERPRINT_SIZE_RATIO` of each other; font and colour do not count. A header
#: repeated in three columns sits at three places and stays.
OVERPRINT_MIN_OVERLAP = 0.5
OVERPRINT_SIZE_RATIO = 1.15

#: A text shadow whose copy is offset by more than half a narrow glyph ("i", "l", "1": Dana's
#: doubled header font, #5 12-08) overlaps its glyph by less than `OVERPRINT_MIN_OVERLAP`. A shadow
#: moves every glyph the same way, so such a pair is still one glyph when the copy sits at most
#: `SHADOW_MAX_OFFSET` font sizes away, still overlapping its glyph, and at least `SHADOW_MIN_RUN`
#: pairs of at least `SHADOW_MIN_CHARS` different characters on the page share that offset (to 0.1
#: pt). On one baseline (less than `SHADOW_MIN_RISE` of the size apart) the copy must overlap at
#: least `SHADOW_MIN_OVERLAP` of the narrower glyph: letters side by side ("ll", "ss"), even set
#: tight, overlap less, and each letter pair sits at its own advance, not at one shared offset.
SHADOW_MAX_OFFSET = 0.3
SHADOW_MIN_RISE = 0.02
SHADOW_MIN_OVERLAP = 0.25
SHADOW_MIN_RUN = 3
SHADOW_MIN_CHARS = 2

#: A word read as letter pairs, each letter followed by a copy that overlaps it ("eexxaammppllee",
#: #5 12-08): a shadow painted beside its glyph rather than over it. At least `DOUBLED_MIN_PAIRS`
#: pairs of one letter or digit each, of at least two different characters, every copy overlapping
#: its glyph by at least `DOUBLED_MIN_OVERLAP` of its width, is read once ("example"). Letters side
#: by side do not overlap, so "Hall", "Mississippi" and "1100" stay as they are.
DOUBLED_MIN_PAIRS = 3
DOUBLED_MIN_OVERLAP = 0.1

#: Letter-spaced text (#5): a caption or a map label set with wide tracking ("F 1 2 - ř ez R 0 3")
#: falls apart into one word per letter, because every gap is wider than the word-gap tolerance.
#: A run of at least `LETTER_SPACING_MIN_RUN` words of one or two characters on one baseline, at
#: least `LETTER_SPACING_SINGLE_SHARE` of them single characters and at least two of their
#: characters letters, with every gap under `LETTER_SPACING_MAX_SPACE` font sizes, is one
#: letter-spaced phrase when its letter gaps are even (the widest at most
#: `LETTER_SPACING_GAP_SPREAD` times the narrowest). Its letters are joined into words; a gap of at
#: least `LETTER_SPACING_WORD_GAP` times the run's median gap stays a word space. A row of single
#: digits in a table (no letters), initials and abbreviations ("J. A.", "s. r. o.": two characters
#: each) and the one-letter words of Czech prose ("a", "v", "k", never four in a row with even gaps)
#: stay as they are.
LETTER_SPACING_MIN_RUN = 4
LETTER_SPACING_SINGLE_SHARE = 0.75
LETTER_SPACING_MAX_SPACE = 1.2
LETTER_SPACING_GAP_SPREAD = 1.5
LETTER_SPACING_WORD_GAP = 1.5

#: Unruled tables (#5): a table without rules is a run of lines whose words leave the same vertical
#: gutters free, and the reading-order pass took its columns for page columns, so it was read column
#: by column. A block (`_unruled_tables`) grows from a line of at least `UNRULED_MIN_COLS` segments
#: and two gutters, line by line, while no two lines are further apart than `UNRULED_MAX_ROW_GAP` line
#: heights and each line leaves every gutter free of words, at least `UNRULED_ALIGN_EM` font sizes
#: wide (a word space is about a quarter of one): a line that crosses one ends the table above it.
#: Its columns are the spans between the gutters, each word in the column of its centre: cells that
#: run together are split, centred cells line up, and a line with nothing in the first column is the
#: next line of the cells above when it holds text in fewer than half of the columns, else a row of
#: its own (12-10: in a real table such a line fills 1-3 of 7 columns; the second line of a catalogue
#: entry typed with tab stops fills 4-5 of 7). The block is a table, read row by row as a ruled one is,
#: when it has at least `UNRULED_MIN_ROWS` rows with text in two columns or more and at least
#: `UNRULED_MIN_COLS` columns, every column holds text in at least half of its rows (a ragged list
#: does not) and lines up: in at least half of its lines, and three, the text starts, ends or is
#: centred within `UNRULED_ALIGN_TOLERANCE` font sizes of one x, as tab stops and cell alignment place
#: it and as the labels of a drawing beside its legend are not (12-10: every unruled table of the 15
#: samples lines up in 75 % of its lines or more, the labels of a plan in 33 % or less). A column
#: whose lines mostly hold two runs of text a column's gap apart is two columns its first line had no
#: gutter between: no table starts there. Its cells read as table cells: at most `UNRULED_MAX_WORDS`
#: words a cell on average, or at least `UNRULED_NUMERIC_SHARE` of them numbers. Page columns of prose
#: hold longer lines; two columns are never taken for a table, since two columns of short prose lines
#: look like a two-column table.
UNRULED_MIN_ROWS = 3
UNRULED_MIN_COLS = 3
UNRULED_ALIGN_EM = 0.5
UNRULED_ALIGN_TOLERANCE = 0.5
UNRULED_MAX_ROW_GAP = 1.5
UNRULED_MAX_WORDS = 3.0
UNRULED_NUMERIC_SHARE = 0.3

#: A gap wider than this many font sizes splits a line into segments — a column gutter, a
#: tab stop. Word gaps, even in loosely justified text, stay well under one em.
SEGMENT_GAP_RATIO = 1.5

#: Label–value pairs (#5, 12-10): a form's labels ("Okres:", "K. ú.:") set in a column, each with its
#: value beside it on its line. The value starts past a column-sized gap, so label and value were two
#: segments, and the reading-order pass took the labels and the values for two page columns: it read
#: "Okres: | K. ú.: | Parc.č:" and only then "Pardubice | Libišany | 837/23" (374 labels on 6 of the 15
#: AMČR reports, their site data). A label is a segment ending with a colon; a label column is labels
#: on `LABEL_MIN_LINES` or more lines in a row, each starting within `UNRULED_ALIGN_TOLERANCE` font
#: sizes of the one above and no further below it than `LABEL_MAX_GAP` line heights (a form spaces
#: its lines wider than a table: 1.7 on a title page of the 15). On such a column's lines each label
#: is one segment with the segment after it (`_label_values`), so the pair reads as one line. A line
#: of prose ending with a colon beside another column is no column. A value set off its label's
#: baseline, on lines of its own beside the column that overlap the label, is the label's too.
LABEL_MIN_LINES = 2
LABEL_MAX_GAP = 3.0

#: Footnotes (#5, 12-10; `_mark_footnotes`): a block at the bottom of a page's text (no line at the
#: body size below it), set smaller than `FOOTNOTE_MAX_SIZE` of the document's body size, that opens
#: with a mark (a number of up to three digits, or asterisks) the page's text above it sets as a
#: reference: a word of the mark alone, smaller than `FOOTNOTE_MARK_SIZE` of the word it follows,
#: touching it (`FOOTNOTE_MARK_TOUCH` pt) and raised over its baseline (`FOOTNOTE_MARK_RAISE` pt). The
#: block and those after it in the same small type are footnotes, each opening with a referenced
#: mark, or with the number after the note before it, opening one. On the 15 AMČR reports a legend's
#: "1 - navážka", a height "204.326" or a scale's "3 cm" at the bottom of a page has no reference
#: above it (of 329 small blocks opening with a number, 13 have one: footnotes).
FOOTNOTE_MAX_SIZE = 0.95
FOOTNOTE_MARK_SIZE = 0.85
FOOTNOTE_MARK_TOUCH = 1.5
FOOTNOTE_MARK_RAISE = 1.0
FOOTNOTE_MARK = re.compile(r"^(\d{1,3}|\*{1,3})(?![\d*])")

#: A gutter is an x-strip at least this wide that (almost) no segment crosses, with at least
#: MIN_COLUMN_SEGMENTS segments wholly on each side of it.
GUTTER_MIN_WIDTH = 8.0
MIN_COLUMN_SEGMENTS = 2

#: Share of the page height treated as the header / footer band.
MARGIN_BAND = 0.10

#: A running header or footer repeats on at least this share of the pages (and on 2+).
FURNITURE_MIN_SHARE = 0.5

#: A line at least this much larger than the body size is a heading.
HEADING_SIZE_RATIO = 1.15
HEADING_MAX_CHARS = 160
MAX_HEADING_LEVEL = 3
#: A heading size sets a small part of a document's text. A size that sets `HEADING_MAX_SIZE_SHARE` of
#: it or more, and at least `HEADING_SECOND_BODY_MIN_CHARS` characters (about a page: a short
#: document's title can set a tenth of it), is a second body, however large (#5, 12-10). In the 15
#: AMČR reports a heading size sets 4.3 % at most. One report sets its prose in 12 pt, its catalogue
#: in 11 pt and an appendix in 9 pt. Once the catalogue's tables left the body count, 9 pt became
#: the body, and 11 and 12 pt (27 % and 14 % of the text) became "headings" (2,200 lines).
HEADING_MAX_SIZE_SHARE = 0.1
HEADING_SECOND_BODY_MIN_CHARS = 2000

#: Bold titles at the body size (`_bold_titles`; `BOLD_HEADING_MAX_SHARE` in tool_limits.py):
#: within this share of the body size, with at least this share of the characters bold, this
#: long, in a run of at most this many bold lines, and not the same bold line on this many pages.
BOLD_HEADING_SIZE_TOLERANCE = 0.06
BOLD_HEADING_MIN_BOLD_SHARE = 0.9
BOLD_HEADING_MIN_CHARS = 2
BOLD_HEADING_MAX_CHARS = 100
BOLD_HEADING_MAX_RUN = 2
BOLD_HEADING_RUNNING_PAGES = 3
#: The default of `BOLD_HEADING_MAX_SHARE` (tool_limits.py).
BOLD_HEADING_MAX_SHARE = 0.25
#: A list item, not a title: a bullet or dash and a space first.
_LIST_MARKER = re.compile(r"^[\u2022\u2023\u2043\u25aa\u25cf\u25e6\u2013\u2014\-*·]\s")
#: A title does not end mid-sentence or mid-word.
_NOT_A_TITLE_END = (",", ";", "-", "\u2010", "\u00ad")

#: A ruled grid covering this share of the page is a frame around it, not a table; one holding text
#: in fewer than `TABLE_MIN_FILLED_CELLS` of its cells is a box around one text (a caption, a panel).
#: A sparse matrix (finds by context, most cells empty) is a table however many of its cells are
#: empty: a share of filled cells turned Dana's "Tabulka 4" away (#5, 12-10).
TABLE_MAX_PAGE_SHARE = 0.85
TABLE_MIN_FILLED_CELLS = 2

#: Share of a page's text objects that must be invisible for it to be an OCR layer —
#: alto-postprocess's `PDF_OCR_LAYER_MIN_RATIO` default.
OCR_LAYER_MIN_RATIO = 0.5

_PAGE_NUMBER = re.compile(
    r"^[\s\-–—]*(?:(?:page|strana|str\.|s\.)\s*)?(?:\d{1,4}|[ivxlcdm]{1,7})"
    r"(?:\s*(?:/|z|of|ze)\s*\d{1,4})?[\s\-–—]*$",
    re.IGNORECASE,
)


@dataclass
class _Unit:
    """One placeable thing on a page: a text segment or a whole table."""

    x0: float
    top: float
    x1: float
    bottom: float
    words: List[Dict[str, Any]] = field(default_factory=list)
    table: Optional[Tuple[DigitalTable, List[DigitalLine]]] = None
    column: int = 0
    spanning: bool = False
    #: `REGION_HEADER` / `REGION_FOOTER` once `_mark_furniture` has judged it furniture.
    region: Optional[str] = None
    #: An unruled table's segments, row by row (`_table_unit`): on a picture such a "table" is the
    #: picture's labels, and is read as its segments again (`_figure_text`).
    cells: List["_Unit"] = field(default_factory=list)
    #: The index of the page's picture this unit is part of (`_figure_text`, #5 12-09), else None.
    picture: Optional[int] = None

    @property
    def text(self) -> str:
        return " ".join(w["text"] for w in self.words)


# ── words, lines, segments ────────────────────────────────────────────────────


class _Glyph(NamedTuple):
    """A character's text, direction and box, in the order `_overprints` sorts them by."""

    text: str
    upright: bool
    top: float
    x0: float
    x1: float
    bottom: float
    size: float
    index: int


def _one_glyph(a: _Glyph, b: _Glyph) -> bool:
    """Whether two characters of one text and direction are copies of one glyph: sizes within
    `OVERPRINT_SIZE_RATIO`, boxes overlapping by `OVERPRINT_MIN_OVERLAP` of the narrower width
    and of the smaller height."""
    small, large = min(a.size, b.size), max(a.size, b.size)
    if small <= 0 or large > OVERPRINT_SIZE_RATIO * small:
        return False
    across = min(a.x1, b.x1) - max(a.x0, b.x0)
    down = min(a.bottom, b.bottom) - max(a.top, b.top)
    return across >= OVERPRINT_MIN_OVERLAP * min(a.x1 - a.x0, b.x1 - b.x0) and (
        down >= OVERPRINT_MIN_OVERLAP * min(a.bottom - a.top, b.bottom - b.top)
    )


def _shadow_offset(a: _Glyph, b: _Glyph) -> Optional[Tuple[float, float]]:
    """The offset of the later-painted of two characters of one text and direction from the
    earlier, to 0.1 pt, when they may be a glyph and its shadow (`SHADOW_*`); else None."""
    small, large = min(a.size, b.size), max(a.size, b.size)
    if small <= 0 or large > OVERPRINT_SIZE_RATIO * small:
        return None
    first, last = (a, b) if a.index < b.index else (b, a)
    dx, dy = last.x0 - first.x0, last.top - first.top
    reach = SHADOW_MAX_OFFSET * large
    if abs(dx) > reach or abs(dy) > reach:
        return None
    across = min(a.x1, b.x1) - max(a.x0, b.x0)
    narrow = min(a.x1 - a.x0, b.x1 - b.x0)
    if abs(dy) < SHADOW_MIN_RISE * large:
        if narrow <= 0 or across < SHADOW_MIN_OVERLAP * narrow:
            return None
    elif across <= 0:
        return None
    return round(dx, 1), round(dy, 1)


def _overprints(chars: Sequence[Dict[str, Any]]) -> Tuple[Set[int], Set[int]]:
    """The characters a later copy of the same glyph paints over: `(drop, kept)`, by `id()`.

    Born-digital headings are drawn with a text shadow or as fake bold, and some producers paint a
    glyph again where two pieces of text meet: one glyph painted two or more times at almost the
    same place (#5: "HHoossttiivviiccee –– SSaaddoovváá", "Národní Národní" in table cells,
    "AKADEM MIE"). pdfplumber reads every copy. Two characters are copies when their text (not
    blank) and direction are the same and `_one_glyph` holds; font and colour do not count, since a
    shadow is grey and a copy may come from another subset of the font. Characters come in
    content-stream order, and the copy painted last is the one seen, so it stays and every earlier
    copy goes: of three or more, only the last. `drop` holds the copies to leave out, `kept` the
    characters that stay and had a copy. Distinct places stay distinct: a header repeated in three
    columns, "ll", "__", an accent over its letter (another text). A shadow offset by more than
    half a narrow glyph is caught by its offset instead (`_shadow_offset`): at least
    `SHADOW_MIN_RUN` pairs on the page with one offset.

    Sorted by text, direction, top and x0, a character is compared only with the later ones of
    its text that start above its bottom, and on its own line only until one starts right of it.
    That keeps the pass near linear in the page's characters: comparing every pair, or every pair
    on a line, grows with their square (a table of contents' dot leaders).
    """
    glyphs: List[_Glyph] = []
    for index, char in enumerate(chars):
        text = str(char.get("text") or "")
        if text.strip():
            glyphs.append(
                _Glyph(
                    text,
                    bool(char.get("upright", True)),
                    float(char["top"]),
                    float(char["x0"]),
                    float(char["x1"]),
                    float(char["bottom"]),
                    float(char.get("size") or 0.0),
                    index,
                )
            )
    glyphs.sort()
    # Where each glyph's line ends: the run of glyphs of one text, direction and top, by x0.
    line_end = list(range(1, len(glyphs) + 1))
    for k in range(len(glyphs) - 2, -1, -1):
        here, after = glyphs[k], glyphs[k + 1]
        if (here.text, here.upright, here.top) == (after.text, after.upright, after.top):
            line_end[k] = line_end[k + 1]
    painted_over: Set[int] = set()
    painted_last: Set[int] = set()
    shadows: Dict[Tuple[float, float], List[Tuple[int, int, str]]] = defaultdict(list)
    for at, glyph in enumerate(glyphs):
        k = at + 1
        while k < len(glyphs):
            other = glyphs[k]
            if (
                other.text != glyph.text
                or other.upright != glyph.upright
                or other.top >= glyph.bottom
            ):
                break
            if other.top == glyph.top and other.x0 > glyph.x1:
                k = line_end[k]  # the rest of this line lies further right
                continue
            pair = (min(glyph.index, other.index), max(glyph.index, other.index), glyph.text)
            if _one_glyph(glyph, other):
                painted_over.add(pair[0])
                painted_last.add(pair[1])
            offset = _shadow_offset(glyph, other)
            if offset is not None:
                shadows[offset].append(pair)
            k += 1
    for pairs in shadows.values():
        if len(pairs) >= SHADOW_MIN_RUN and len({text for _, _, text in pairs}) >= SHADOW_MIN_CHARS:
            for first, last, _ in pairs:
                painted_over.add(first)
                painted_last.add(last)
    return (
        {id(chars[i]) for i in painted_over},
        {id(chars[i]) for i in painted_last - painted_over},
    )


def _extract_words(page: Any, dropped: Optional[List[int]] = None) -> List[Dict[str, Any]]:
    """The page's words, overprinted copies left out, a word set in two fonts joined, each word's
    characters dropped.

    A glyph painted twice or more at one place (a text shadow, fake bold: `_overprints`) is read
    once, from its last copy; the copies left out are added to `dropped[0]` when it is given. A
    word most of whose characters had such a copy is `overprinted`, which reads as bold
    (`_line_from_words`). The page's tables take their cell text from these words, so they read
    each glyph once as well.

    pdfplumber groups a page's characters by `extra_attrs` before it looks at their spacing, so
    a font switch ends a word. PDF producers switch font INSIDE words: Acrobat Distiller sets the
    Czech letters outside WinAnsi (ě č ř ů ň ť ď) in a second subset of the face, and "Jičín"
    came out "Ji č ín" (#5: 12,029 such letters in one AMČR report, nearly 24,000 in fifteen).
    Grouping by size alone splits them as well, because pdfminer derives a character's size
    from its font's descent and two fonts at one point size differ by float noise
    (12.000000000000007 against 12.0). So the grouping stays as it was — font and size still
    decide bold, italic and headings — and `_merge_split_words` joins what a font switch split,
    capitals set as small caps ("O BRÁZEK"), and characters on a 90° baseline (`_vertical_runs`).

    Each word then keeps only what the engine reads (`_finish_word`): its majority font, an
    `inverted` flag, and its text with unmapped glyphs as U+FFFD. Dropping the per-character
    dicts, and closing each page after use (`extract_pdf`), keeps the memory of a long document
    from growing with its character count.
    """
    from pdfplumber.utils import extract_words  # noqa: PLC0415  (optional dependency)

    chars = page.chars
    order = {id(char): index for index, char in enumerate(chars)}
    drop, doubled = _overprints(chars)
    if drop:
        chars = [char for char in chars if id(char) not in drop]
        if dropped is not None:
            dropped[0] += len(drop)
    # pdfplumber's `Page.extract_words` is this call on all of the page's characters.
    words = extract_words(
        chars,
        x_tolerance_ratio=WORD_GAP_RATIO,
        extra_attrs=["fontname", "size"],
        return_chars=True,
    )
    out = []
    for word in _merge_split_words(words):
        left = _undouble(word, order)
        if left and dropped is not None:
            dropped[0] += left
        out.append(_finish_word(word, doubled))
    return out


def _undouble(word: Dict[str, Any], order: Mapping[int, int]) -> int:
    """Read a word of overlapping letter pairs once (`DOUBLED_*`, "eexxaammppllee" → "example"), in
    place, keeping of each pair the copy painted last; marks it `repaired`. Returns the copies left
    out (0 when the word is not such a word)."""
    chars = list(word.get("chars") or [])
    if len(chars) < 2 * DOUBLED_MIN_PAIRS or len(chars) % 2:
        return 0
    texts = [str(char.get("text") or "") for char in chars]
    if not all(len(text) == 1 and text.isalnum() for text in texts):
        return 0
    if len(set(texts[0::2])) < 2:
        return 0
    kept: List[Dict[str, Any]] = []
    for first, second in zip(chars[0::2], chars[1::2], strict=True):
        if first.get("text") != second.get("text"):
            return 0
        width = min(
            float(first["x1"]) - float(first["x0"]), float(second["x1"]) - float(second["x0"])
        )
        overlap = min(float(first["x1"]), float(second["x1"])) - max(
            float(first["x0"]), float(second["x0"])
        )
        if width <= 0 or overlap < DOUBLED_MIN_OVERLAP * width:
            return 0
        kept.append(max(first, second, key=lambda char: order.get(id(char), 0)))
    word["chars"] = kept
    word["text"] = "".join(str(char.get("text") or "") for char in kept)
    word["repaired"] = True
    return len(chars) - len(kept)


def _baseline(word: Dict[str, Any]) -> float:
    """The word's baseline in PDF user space (its first character's text matrix)."""
    chars = word.get("chars") or [{}]
    matrix = chars[0].get("matrix")
    if matrix and len(matrix) == 6:
        return round(float(matrix[5]), 1)
    return round(float(word.get("bottom") or 0.0), 1)


def _split_by_font(left: Dict[str, Any], right: Dict[str, Any]) -> bool:
    """Whether `right` continues `left`: one word that a font switch split.

    Same size (to float noise) at the seam, next to each other within the word-gap tolerance,
    and the characters at the seam differ in font or in raw size — the only reason pdfplumber
    split them. A superscript (another size, another baseline), a word after a space (a gap of
    a quarter em or more) and an overprinted duplicate in the same font (one `_overprints` did
    not take) all stay apart. The
    seam's characters decide, not the words' first ones: a word already joined across small
    caps ("S" + "OU") goes on across a font switch ("Ř" from a second subset).
    """
    last, first = (left.get("chars") or [{}])[-1], (right.get("chars") or [{}])[0]
    size = float(last.get("size") or left.get("size") or 0.0)
    other = float(first.get("size") or right.get("size") or 0.0)
    if not size or round(size, 2) != round(other, 2):
        return False
    gap = float(right["x0"]) - float(left["x1"])
    if not -MERGE_OVERLAP_RATIO * size <= gap <= FONT_SWITCH_GAP_RATIO * size:
        return False
    return last.get("fontname") != first.get("fontname") or last.get("size") != first.get("size")


def _small_caps(left: Dict[str, Any], right: Dict[str, Any]) -> bool:
    """Whether `right` continues `left` as small capitals: "O" + "BRÁZEK" is "OBRÁZEK".

    Word and Distiller set small caps as a full-size capital and smaller capitals, and
    pdfplumber, grouping by size, splits the word there (#5: "O BRÁZEK" 212 times in one AMČR
    report, "T ABULKA", "N EGATIV"). Joined when the seam goes from an uppercase letter to
    capitals `SMALL_CAPS_MIN_RATIO`–`SMALL_CAPS_MAX_RATIO` of its size, with no gap and no rise.
    A real space ("P VI", "V PRŮBĚHU"), a drop cap and a raised capital stay apart.
    """
    last, first = (left.get("chars") or [{}])[-1], (right.get("chars") or [{}])[0]
    big, small = float(last.get("size") or 0.0), float(first.get("size") or 0.0)
    if not big or not small or not SMALL_CAPS_MIN_RATIO <= small / big <= SMALL_CAPS_MAX_RATIO:
        return False
    gap = float(right["x0"]) - float(left["x1"])
    if not -MERGE_OVERLAP_RATIO * small <= gap <= FONT_SWITCH_GAP_RATIO * small:
        return False
    rise = abs(float(first.get("bottom") or 0.0) - float(last.get("bottom") or 0.0))
    if rise > SMALL_CAPS_RISE_RATIO * big:
        return False
    seam, text = str(last.get("text", "")), str(right.get("text", ""))
    return (
        seam.isalpha()
        and seam.isupper()
        and any(char.isalpha() for char in text)
        and all(char.isupper() for char in text if char.isalpha())
    )


def _join(left: Dict[str, Any], right: Dict[str, Any]) -> Dict[str, Any]:
    """`left` and `right` as one word: `left`'s attributes, both texts and boxes, all chars."""
    return {
        **left,
        "text": str(left["text"]) + str(right["text"]),
        "x0": min(float(left["x0"]), float(right["x0"])),
        "x1": max(float(left["x1"]), float(right["x1"])),
        "top": min(float(left["top"]), float(right["top"])),
        "bottom": max(float(left["bottom"]), float(right["bottom"])),
        "chars": list(left.get("chars") or []) + list(right.get("chars") or []),
    }


def _merge_split_words(words: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Join the words a font switch (`_split_by_font`) or small caps (`_small_caps`) split, per
    baseline, left to right; then the characters on a 90° baseline (`_vertical_runs`).

    By baseline, not by pdfplumber's line clustering: a second font with another descent puts
    its letters' `top` a few points off the line (`ř` in "Přílohy"), and pdfplumber then
    clusters them into a line of their own.
    """
    rows: Dict[float, List[Dict[str, Any]]] = {}
    merged: List[Dict[str, Any]] = []
    rotated: List[Dict[str, Any]] = []
    for word in words:
        if word.get("upright", True):
            rows.setdefault(_baseline(word), []).append(word)
        else:
            rotated.append(word)
    for row in rows.values():
        row.sort(key=lambda w: float(w["x0"]))
        joined: List[Dict[str, Any]] = []
        current = row[0]
        for word in row[1:]:
            if _split_by_font(current, word) or _small_caps(current, word):
                current = _join(current, word)
            else:
                joined.append(current)
                current = word
        joined.append(current)
        merged.extend(_letter_spaced(joined))
    return merged + _vertical_runs(rotated)


def _gap(left: Dict[str, Any], right: Dict[str, Any]) -> float:
    return float(right["x0"]) - float(left["x1"])


def _letter_spaced(row: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Join the letters of letter-spaced phrases on one baseline (`LETTER_SPACING_*`, #5); every other
    word stays as it is. `row` is sorted by x0."""
    out: List[Dict[str, Any]] = []
    i = 0
    while i < len(row):
        j = i
        while j + 1 < len(row) and _letter_token(row[j]) and _letter_token(row[j + 1]):
            size = (
                max(float(row[j].get("size") or 0.0), float(row[j + 1].get("size") or 0.0)) or 10.0
            )
            if not 0 <= _gap(row[j], row[j + 1]) <= LETTER_SPACING_MAX_SPACE * size:
                break
            j += 1
        run = row[i : j + 1]
        if j > i and _is_letter_spaced(run):
            out.extend(_join_letter_spaced(run))
            i = j + 1
        else:
            out.append(row[i])
            i += 1
    return out


def _letter_token(word: Dict[str, Any]) -> bool:
    return 0 < len(str(word.get("text", "")).strip()) <= 2


def _is_letter_spaced(run: List[Dict[str, Any]]) -> bool:
    if len(run) < LETTER_SPACING_MIN_RUN:
        return False
    texts = [str(w.get("text", "")).strip() for w in run]
    if sum(len(t) == 1 for t in texts) < LETTER_SPACING_SINGLE_SHARE * len(run):
        return False
    if sum(ch.isalpha() for t in texts for ch in t) < 2:
        return False
    gaps = sorted(_gap(a, b) for a, b in zip(run, run[1:], strict=False))
    median = gaps[len(gaps) // 2]
    letter_gaps = [g for g in gaps if g < LETTER_SPACING_WORD_GAP * median] or gaps
    even = max(letter_gaps) <= LETTER_SPACING_GAP_SPREAD * max(min(letter_gaps), 0.01)
    return even and len(letter_gaps) >= LETTER_SPACING_MIN_RUN - 1


def _join_letter_spaced(run: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    gaps = sorted(_gap(a, b) for a, b in zip(run, run[1:], strict=False))
    median = gaps[len(gaps) // 2]
    words = [run[0]]
    for prev, word in zip(run, run[1:], strict=False):
        if _gap(prev, word) >= LETTER_SPACING_WORD_GAP * median and _gap(prev, word) > median:
            words.append(word)
        else:
            words[-1] = _join(words[-1], word)
    return words


def _run_direction(char: Dict[str, Any]) -> Optional[str]:
    """`ttb` or `btt` for a character on a 90° baseline (by its text matrix), else None."""
    matrix = char.get("matrix")
    if not matrix or len(matrix) != 6:
        return None
    a, b = float(matrix[0]), float(matrix[1])
    if abs(b) <= abs(a):
        return None
    return "ttb" if b < 0 else "btt"


def _vertical_runs(words: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Words of characters set on a 90° baseline, one per run, read along it.

    A column header set vertically in a table, a caption along a page edge: pdfminer gives a
    rotated character its advance as its `size`, so pdfplumber, grouping by size, made a word
    of nearly every character, and the engine a line of each ("K_číslo" read as K / _ / č / í s /
    l o, #5: 432 such lines on 77 pages of one AMČR report). The characters of such words are
    grouped by direction (`_run_direction`) and by their vertical baseline (the matrix `e`, the
    same across a second font subset), ordered along it, and split where the gap is a word or a
    segment gap. Each run becomes one word, marked `vertical`. Characters on another slant keep
    pdfplumber's words.
    """
    kept: List[Dict[str, Any]] = []
    groups: Dict[Tuple[str, float], List[Dict[str, Any]]] = {}
    for word in words:
        chars = word.get("chars") or []
        directions = {_run_direction(char) for char in chars}
        if not chars or None in directions or len(directions) != 1:
            kept.append(word)
            continue
        direction = directions.pop()
        for char in chars:
            groups.setdefault((direction, round(float(char["matrix"][4]), 1)), []).append(char)
    if not groups:
        return kept

    from pdfplumber.utils.text import LIGATURES  # noqa: PLC0415  (optional dependency)

    runs: List[Dict[str, Any]] = []
    for (direction, _), chars in groups.items():
        ttb = direction == "ttb"
        chars.sort(key=lambda c: float(c["top"]) if ttb else -float(c["bottom"]))
        parts: List[List[Dict[str, Any]]] = [[chars[0]]]
        for previous, char in zip(chars, chars[1:], strict=False):
            size = float(char["x1"]) - float(char["x0"]) or 10.0
            if ttb:
                gap = float(char["top"]) - float(previous["bottom"])
            else:
                gap = float(previous["top"]) - float(char["bottom"])
            if gap > SEGMENT_GAP_RATIO * size:
                runs.append(_vertical_word(parts, direction, LIGATURES))
                parts = [[char]]
            elif gap > WORD_GAP_RATIO * size:
                parts.append([char])
            else:
                parts[-1].append(char)
        runs.append(_vertical_word(parts, direction, LIGATURES))
    return kept + runs


def _vertical_word(
    parts: List[List[Dict[str, Any]]], direction: str, ligatures: Mapping[str, str]
) -> Dict[str, Any]:
    """One vertical run (its words, each a list of characters) as a pdfplumber-style word."""
    chars = [char for part in parts for char in part]
    text = " ".join(
        "".join(ligatures.get(str(c.get("text", "")), str(c.get("text", ""))) for c in part)
        for part in parts
    )
    fonts = Counter(str(char.get("fontname") or "") for char in chars)
    return {
        "text": text,
        "x0": min(float(c["x0"]) for c in chars),
        "x1": max(float(c["x1"]) for c in chars),
        "top": min(float(c["top"]) for c in chars),
        "bottom": max(float(c["bottom"]) for c in chars),
        # The font's size across the baseline (the characters' box width), not their advance.
        "size": max(float(c["x1"]) - float(c["x0"]) for c in chars),
        "fontname": fonts.most_common(1)[0][0],
        "upright": False,
        "direction": direction,
        "vertical": True,
        "chars": chars,
    }


def _finish_word(word: Dict[str, Any], doubled: AbstractSet[int] = frozenset()) -> Dict[str, Any]:
    """Keep what the engine reads of a word, in place: majority font, `inverted`,
    `overprinted`, the text.

    A word set in two fonts takes the font most of its characters carry ("Jičín" with its `č`
    in a second subset is in the first font, and bold only if most of it is). Its size stays
    pdfplumber's, the first character's. It is `overprinted` when more than half of its
    characters are in `doubled` (`_overprints`' kept copies) or it was read as letter pairs
    (`_undouble`): fake bold or a shadow, read as bold. It is `repaired` when any of its characters
    had a copy left out, which its line reports (`DigitalLine.repairs`). The characters themselves
    are dropped.
    """
    chars = word.pop("chars", None) or []
    fonts = Counter(str(char.get("fontname") or "") for char in chars)
    if fonts:
        word["fontname"] = fonts.most_common(1)[0][0]
    word["inverted"] = any(is_inverted(char.get("matrix")) for char in chars)
    copies = sum(1 for char in chars if id(char) in doubled)
    word["overprinted"] = 2 * copies > len(chars) or bool(word.get("repaired"))
    word["repaired"] = bool(word.get("repaired")) or copies > 0
    word["text"] = unmapped_to_replacement(str(word.get("text", "")))
    return word


def _cluster_lines(words: List[Dict[str, Any]]) -> List[List[Dict[str, Any]]]:
    """Words into visual lines: same baseline band, tolerance tied to the font size."""
    lines: List[List[Dict[str, Any]]] = []
    for word in sorted(words, key=lambda w: (round(float(w["top"]), 1), float(w["x0"]))):
        tolerance = max(2.0, 0.5 * float(word.get("size") or 10.0))
        if lines and abs(float(lines[-1][0]["top"]) - float(word["top"])) <= tolerance:
            lines[-1].append(word)
        else:
            lines.append([word])
    return [sorted(line, key=lambda w: float(w["x0"])) for line in lines]


def _segments(line: List[Dict[str, Any]]) -> List[_Unit]:
    """Split one visual line wherever a column-sized gap opens."""
    units: List[_Unit] = []
    for word in line:
        size = float(word.get("size") or 10.0)
        if units and float(word["x0"]) - units[-1].x1 <= SEGMENT_GAP_RATIO * size:
            unit = units[-1]
            unit.words.append(word)
            unit.x1 = max(unit.x1, float(word["x1"]))
            unit.top = min(unit.top, float(word["top"]))
            unit.bottom = max(unit.bottom, float(word["bottom"]))
        else:
            units.append(
                _Unit(
                    x0=float(word["x0"]),
                    top=float(word["top"]),
                    x1=float(word["x1"]),
                    bottom=float(word["bottom"]),
                    words=[word],
                )
            )
    return units


def _is_label(seg: _Unit) -> bool:
    return bool(seg.words) and seg.text.rstrip().endswith(":")


def _label_values(rows: List[List[_Unit]]) -> List[List[_Unit]]:
    """A page's lines of segments, top to bottom, with each label of a label column's lines joined to
    the segment after it on its line (`LABEL_*`): a line of the column holds its other pairs too (a
    second column of labels further right, "Okres: Jicin  Kraj: Kralovehradecky"). A label followed by
    another label stays as it is.

    A value set off its label's baseline (a title page's "Autori zpravy:" with its two lines of
    names set 7 pt above and below it, CTX201400303): a line wholly beside the label column, of one
    segment, is the value of the column's label it overlaps (the most, when two), if that label ends
    its own line; a label takes every such line, in their order, when they start at one x. Such a
    line does not break the column either: the labels above and below it are still neighbours."""

    def tolerance(seg: _Unit) -> float:
        return UNRULED_ALIGN_TOLERANCE * float(seg.words[0].get("size") or 10.0)

    def beside(row: List[_Unit], seg: _Unit) -> bool:
        return bool(row) and all(u.x0 > seg.x1 for u in row)

    def near(r: int, k: int) -> bool:
        upper, lower = (rows[k], rows[r]) if k < r else (rows[r], rows[k])
        height = max(max(u.bottom - u.top for u in upper), 1.0)
        return min(u.top for u in lower) - max(u.bottom for u in upper) <= LABEL_MAX_GAP * height

    def aligned(r: int, seg: _Unit, step: int) -> bool:
        k = r + step
        while 0 <= k < len(rows) and rows[k] and near(r, k):
            at = [u for u in rows[k] if abs(u.x0 - seg.x0) <= tolerance(seg)]
            if at:
                return _is_label(at[0])
            if not beside(rows[k], seg):
                return False
            k += step
        return False

    def overlap(a: _Unit, b: _Unit) -> float:
        return min(a.bottom, b.bottom) - max(a.top, b.top)

    in_column = [
        bool(row)
        and any(_is_label(seg) and (aligned(r, seg, -1) or aligned(r, seg, 1)) for seg in row)
        for r, row in enumerate(rows)
    ]
    # Values set off their label's baseline: each one-segment line beside a column's label that ends
    # its line and that it overlaps, to the label it overlaps the most.
    taken: Dict[int, List[int]] = {}
    for k, row in enumerate(rows):
        if len(row) != 1:
            continue
        best: Optional[Tuple[float, int]] = None
        for r in (k - 1, k + 1):
            if not 0 <= r < len(rows) or not in_column[r] or not _is_label(rows[r][-1]):
                continue
            label = rows[r][-1]
            if beside(row, label) and overlap(row[0], label) > 0:
                if best is None or overlap(row[0], label) > best[0]:
                    best = (overlap(row[0], label), r)
        if best is not None:
            taken.setdefault(best[1], []).append(k)
    for r, values in list(taken.items()):
        first = rows[values[0]][0]
        if any(abs(rows[k][0].x0 - first.x0) > tolerance(first) for k in values):
            del taken[r]
    moved = {k for values in taken.values() for k in values}

    out: List[List[_Unit]] = []
    for r, row in enumerate(rows):
        if r in moved:
            continue
        joined: List[_Unit] = []
        k = 0
        while k < len(row):
            seg = row[k]
            nxt = row[k + 1] if k + 1 < len(row) else None
            if in_column[r] and nxt is not None and _is_label(seg) and not _is_label(nxt):
                joined.append(
                    _Unit(
                        x0=seg.x0,
                        top=min(seg.top, nxt.top),
                        x1=max(seg.x1, nxt.x1),
                        bottom=max(seg.bottom, nxt.bottom),
                        words=seg.words + nxt.words,
                    )
                )
                k += 2
                continue
            if nxt is None and r in taken:
                parts = [seg, *sorted((rows[v][0] for v in taken[r]), key=lambda u: u.top)]
                seg = _Unit(
                    x0=seg.x0,
                    top=min(u.top for u in parts),
                    x1=max(u.x1 for u in parts),
                    bottom=max(u.bottom for u in parts),
                    words=[w for u in parts for w in u.words],
                )
            joined.append(seg)
            k += 1
        out.append(joined)
    return out


def _gutters(units: Sequence[_Unit]) -> List[Tuple[float, float]]:
    """Vertical strips almost no segment crosses, with text on both sides.

    Coverage-based rather than gap-based, so two columns whose baselines do not line up
    (the usual case once a heading shifts one column) are still found. A full-width title
    or a centred page number crosses the strip once; `allowed` tolerates that.
    """
    text_units = [u for u in units if u.table is None]
    if len(text_units) < 2 * MIN_COLUMN_SEGMENTS:
        return []
    lo = int(min(u.x0 for u in text_units))
    hi = int(max(u.x1 for u in text_units)) + 1
    coverage = [0] * (hi - lo + 1)
    for unit in text_units:
        for x in range(int(unit.x0) - lo, int(unit.x1) - lo + 1):
            coverage[x] += 1
    allowed = max(1, len(text_units) // 10)

    strips: List[Tuple[float, float]] = []
    start: Optional[int] = None
    for i, count in enumerate(coverage + [allowed + 1]):
        if count <= allowed and start is None:
            start = i
        elif count > allowed and start is not None:
            g0, g1 = lo + start, lo + i - 1
            if g1 - g0 >= GUTTER_MIN_WIDTH:
                # Sides are judged against the WHOLE strip: with a tolerance of `allowed`
                # crossings the strip can start inside the longest line of the left column,
                # so "ends before g0" would miss that column's own lines.
                left = sum(1 for u in text_units if u.x0 < g0 and u.x1 <= g1)
                right = sum(1 for u in text_units if u.x1 > g1 and u.x0 >= g0)
                if left >= MIN_COLUMN_SEGMENTS and right >= MIN_COLUMN_SEGMENTS:
                    strips.append((float(g0), float(g1)))
            start = None
    return strips


def _reading_order(units: List[_Unit], gutters: List[Tuple[float, float]]) -> List[_Unit]:
    """Band by band, then column by column inside a band, top to bottom inside a column.

    A unit that crosses a gutter is full-width: it closes the band above it and is read on
    its own — a title over two columns, a wide table, a centred footer.
    """
    for unit in units:
        crossing = [g for g in gutters if unit.x0 < g[0] + 1 and unit.x1 > g[1] - 1]
        unit.spanning = bool(crossing)
        centre = (unit.x0 + unit.x1) / 2
        unit.column = 0 if unit.spanning else sum(1 for g in gutters if centre > (g[0] + g[1]) / 2)

    ordered: List[_Unit] = []
    band: List[_Unit] = []
    for unit in sorted(units, key=lambda u: (u.top, u.x0)):
        if unit.spanning:
            ordered.extend(sorted(band, key=lambda u: (u.column, u.top, u.x0)))
            band = []
            ordered.append(unit)
        else:
            band.append(unit)
    ordered.extend(sorted(band, key=lambda u: (u.column, u.top, u.x0)))
    return ordered


def _bold_word(word: Dict[str, Any]) -> bool:
    """A word set in a bold face, or painted over itself as fake bold (`overprinted`, #5)."""
    return bool(word.get("overprinted")) or font_flags(str(word.get("fontname", "")))[0]


def _line_from_words(words: List[Dict[str, Any]], page_label: str) -> DigitalLine:
    sizes = Counter(round(float(w.get("size") or 0.0), 1) for w in words)
    fontname = str(words[0].get("fontname", ""))
    italic = font_flags(fontname)[1]
    bold = _bold_word(words[0])
    chars = sum(len(w["text"]) for w in words)
    bold_chars = sum(len(w["text"]) for w in words if _bold_word(w))
    return DigitalLine(
        page=page_label,
        line=0,
        text=" ".join(w["text"] for w in words),
        bbox=[
            round(min(float(w["x0"]) for w in words), 3),
            round(min(float(w["top"]) for w in words), 3),
            round(max(float(w["x1"]) for w in words), 3),
            round(max(float(w["bottom"]) for w in words), 3),
        ],
        font=fontname,
        size=sizes.most_common(1)[0][0] if sizes else 0.0,
        bold=bold,
        italic=italic,
        inverted=any(w.get("inverted") for w in words),
        vertical=any(w.get("vertical") for w in words),
        bold_share=round(bold_chars / chars, 3) if chars else 0.0,
        repairs=[REPAIR_DOUBLED_GLYPHS] if any(w.get("repaired") for w in words) else [],
        words=[
            (
                str(w["text"]),
                [float(w["x0"]), float(w["top"]), float(w["x1"]), float(w["bottom"])],
            )
            for w in words
        ],
    )


# ── tables ────────────────────────────────────────────────────────────────────


def _q(value: float) -> float:
    """A coordinate to 0.01 pt for the cell tests (`_inside`, `_covering`). pdfplumber places a cell's
    edge at the mean of the rules it snapped together, and from Python 3.12 on `sum()` adds floats
    with compensated summation: the edge can move by its last bit between Python versions, and a
    word or a merged position whose centre lies on it went to another cell (#5, 12-10)."""
    return round(float(value), 2)


def _centre(word: Dict[str, Any]) -> Tuple[float, float]:
    """A word's centre to 0.01 pt (`_q`), worked out once per word for the cell tests."""
    return (
        _q((float(word["x0"]) + float(word["x1"])) / 2),
        _q((float(word["top"]) + float(word["bottom"])) / 2),
    )


def _cell_box(box: Sequence[float]) -> Tuple[float, float, float, float]:
    """A cell's box to 0.01 pt (`_q`), worked out once per cell."""
    return (_q(box[0]), _q(box[1]), _q(box[2]), _q(box[3]))


def _inside(centre: Tuple[float, float], box: Tuple[float, float, float, float]) -> bool:
    """Whether a word's centre (`_centre`) lies in a cell's box (`_cell_box`)."""
    return box[0] <= centre[0] <= box[2] and box[1] <= centre[1] <= box[3]


def _covering(
    real: Dict[Tuple[int, int], Tuple[float, ...]],
    col_boxes: List[Any],
    rows: List[Any],
    r: int,
    c: int,
) -> Optional[Tuple[int, int]]:
    """The real cell whose box holds the centre of grid position (r, c) — the owner of a
    position pdfplumber reports as `None` because a merged cell covers it. A centre on the edge
    between two cells goes to the first in reading order, whatever the edge's last bit (`_q`)."""
    if c >= len(col_boxes):
        return None
    cx = _q((float(col_boxes[c][0]) + float(col_boxes[c][2])) / 2)
    cy = _q((float(rows[r].bbox[1]) + float(rows[r].bbox[3])) / 2)
    for key, box in real.items():
        if _q(box[0]) <= cx <= _q(box[2]) and _q(box[1]) <= cy <= _q(box[3]):
            return key
    return None


def _plausible_table(
    table: Any,
    real: Dict[Tuple[int, int], Tuple[float, ...]],
    words: List[Dict[str, Any]],
    page_area: float,
) -> bool:
    """Whether a ruled grid pdfplumber found is a table and not a layout frame.

    The line strategy finds any grid of rules, and designed documents draw them around
    whole pages and panels: a designed sample (`digital_born/sample.pdf`, on the `research`
    branch) yields a 7x11 "table" covering 100% of its first page with 19 of 77 cells filled,
    which would put the page's prose into cells.
    A grid that is (nearly) the page (`TABLE_MAX_PAGE_SHARE`), or holds text in fewer than
    `TABLE_MIN_FILLED_CELLS` of its cells (a box around a caption), is left to the reading-order
    pass; its words stay in the flow. A sparse matrix is a table (#5, 12-10).
    """
    x0, top, x1, bottom = (float(v) for v in table.bbox)
    if page_area and (x1 - x0) * (bottom - top) >= TABLE_MAX_PAGE_SHARE * page_area:
        return False
    centres = [_centre(w) for w in words]
    filled = 0
    for box in real.values():
        cell = _cell_box(box)
        if any(_inside(centre, cell) for centre in centres):
            filled += 1
            if filled >= TABLE_MIN_FILLED_CELLS:
                return True
    return False


def _extract_tables(
    page: Any, words: List[Dict[str, Any]], label: str, counter: List[int]
) -> Tuple[List[_Unit], List[Dict[str, Any]]]:
    """Ruled tables (pdfplumber's default line strategy) as units; returns the words left over.

    Cell text becomes `lines[]` rows grouped per cell (`tbl{n}-r{r}c{c}`); the grid shape
    goes to `tables[]` with each cell's bbox. A merged area is reported by pdfplumber as
    `None` at every covered position, which is resolved to the covering cell's group — the
    same "repeat the join key" convention the DOCX adapter uses for python-docx's repeats.
    """
    try:
        found = page.find_tables()
    except Exception:  # a malformed path must not take the whole page's text with it
        return [], words
    units: List[_Unit] = []
    remaining = list(words)
    centres = {id(w): _centre(w) for w in words}
    page_area = float(page.width or 0.0) * float(page.height or 0.0)
    for table in found:
        rows = list(table.rows)
        n_cols = max((len(r.cells) for r in rows), default=0)
        if len(rows) < 2 or n_cols < 2:
            continue
        real: Dict[Tuple[int, int], Tuple[float, ...]] = {}
        for r, row in enumerate(rows):
            for c, box in enumerate(row.cells):
                if box is not None:
                    real[(r, c)] = tuple(float(v) for v in box)
        if not _plausible_table(table, real, remaining, page_area):
            continue
        number = counter[0]
        counter[0] += 1
        group = f"{TABLE_GROUP_PREFIX}{number}"
        grid = DigitalTable(
            table_id=f"t{number}",
            page=label,
            n_rows=len(rows),
            n_cols=n_cols,
            group_id=group,
        )
        try:
            col_boxes = [col.bbox for col in table.columns]
        except Exception:
            col_boxes = []

        covered: Dict[Tuple[int, int], set] = {}
        lines: List[DigitalLine] = []
        for r in range(len(rows)):
            for c in range(n_cols):
                owner = (r, c) if (r, c) in real else _covering(real, col_boxes, rows, r, c)
                if owner is None:
                    continue
                covered.setdefault(owner, set()).add((r, c))
                cell: Dict[str, Any] = {
                    "row": r,
                    "col": c,
                    "is_header": r == 0,
                    "group_id": f"{group}-r{owner[0]}c{owner[1]}",
                }
                if owner == (r, c):
                    box = real[owner]
                    cell["bbox"] = [round(v, 3) for v in box]
                    inside = _cell_box(box)
                    cell_words, rest = [], []
                    for w in remaining:
                        (cell_words if _inside(centres[id(w)], inside) else rest).append(w)
                    remaining = rest
                    for line_words in _cluster_lines(cell_words):
                        line = _line_from_words(line_words, label)
                        line.group_id = cell["group_id"]
                        lines.append(line)
                grid.cells.append(cell)
        for cell in grid.cells:
            positions = covered.get((cell["row"], cell["col"]))
            if "bbox" in cell and positions and len(positions) > 1:
                rowspan = len({r for r, _ in positions})
                colspan = len({c for _, c in positions})
                if rowspan > 1:
                    cell["rowspan"] = rowspan
                if colspan > 1:
                    cell["colspan"] = colspan
        x0, top, x1, bottom = (float(v) for v in table.bbox)
        units.append(_Unit(x0=x0, top=top, x1=x1, bottom=bottom, table=(grid, lines)))
    return units, remaining


def _unruled_tables(
    segments: List[_Unit], label: str, counter: List[int]
) -> Tuple[List[_Unit], List[_Unit]]:
    """Unruled tables among a page's text segments (`UNRULED_*`, #5), as table units of the shape
    `_extract_tables` gives a ruled one: a `DigitalTable` grid and the lines of each cell, grouped
    `tbl{n}-r{r}c{c}`. Returns the table units and the segments left."""
    if not segments:
        return [], segments
    rows: List[List[_Unit]] = []
    for seg in sorted(segments, key=lambda u: (u.top, u.x0)):
        if rows:
            first = rows[-1][0]
            height = max(first.bottom - first.top, 1.0)
            if abs((seg.top + seg.bottom) / 2 - (first.top + first.bottom) / 2) <= 0.5 * height:
                rows[-1].append(seg)
                continue
        rows.append([seg])
    for row in rows:
        row.sort(key=lambda u: u.x0)

    units: List[_Unit] = []
    taken: set = set()
    i = 0
    while i < len(rows):
        block, gutters = _unruled_block(rows, i)
        cells = _unruled_cells(block, gutters) if block else None
        if cells is not None:
            units.append(_table_unit(block, cells, label, counter))
            taken.update(id(seg) for row in block for seg in row)
            i += len(block)
        else:
            i += 1
    return units, [seg for seg in segments if id(seg) not in taken]


def _em(segs: Sequence[_Unit]) -> float:
    sizes = sorted(float(w.get("size") or 0.0) for seg in segs for w in seg.words) or [10.0]
    return sizes[len(sizes) // 2] or 10.0


def _narrow(
    bands: List[Tuple[float, float]], row: Sequence[_Unit], width: float
) -> List[Tuple[float, float]]:
    """The parts of `bands` that no word of `row` covers and that stay at least `width` wide."""
    out: List[Tuple[float, float]] = []
    words = sorted((float(w["x0"]), float(w["x1"])) for seg in row for w in seg.words)
    for a, b in bands:
        cursor = a
        for x0, x1 in words:
            if x1 <= cursor or x0 >= b:
                continue
            if x0 - cursor >= width:
                out.append((cursor, x0))
            cursor = max(cursor, x1)
        if b - cursor >= width:
            out.append((cursor, b))
    return out


def _unruled_block(
    rows: List[List[_Unit]], i: int
) -> Tuple[List[List[_Unit]], List[Tuple[float, float]]]:
    """The block of lines from `rows[i]` that leaves the gutters of its first line open (`UNRULED_*`),
    and those gutters; no block when `rows[i]` has fewer than `UNRULED_MIN_COLS` segments or two
    gutters."""
    first = rows[i]
    if len(first) < UNRULED_MIN_COLS:
        return [], []
    width = UNRULED_ALIGN_EM * _em(first)
    gutters = [[band] for band in _narrow([(first[0].x0, first[-1].x1)], first, width)]
    if len(gutters) < UNRULED_MIN_COLS - 1:
        return [], []
    block = [first]
    for row in rows[i + 1 :]:
        above = block[-1]
        height = max(max(u.bottom - u.top for u in above), 1.0)
        if min(u.top for u in row) - max(u.bottom for u in above) > UNRULED_MAX_ROW_GAP * height:
            break
        # A line joins when it leaves every gutter open: narrower, or split round a word into bands
        # of which one stays free (a header centred over a column whose cells start further left).
        # One that crosses a gutter (a footer, a line of prose, a caption) ends the table above it.
        narrowed = [_narrow(bands, row, width) for bands in gutters]
        if not all(narrowed):
            break
        gutters = narrowed
        block.append(row)
    return block, [band for bands in gutters for band in bands]


def _lined_up(spans: Sequence[Tuple[float, float]], tolerance: float) -> bool:
    """Whether at least half of a column's lines (`spans`, the x-extent of each line's words in it),
    and at least `UNRULED_MIN_ROWS`, start, end or are centred within `tolerance` of one of them
    (`UNRULED_ALIGN_TOLERANCE`): two labels of a plan line up by chance more easily than three."""
    need = max(UNRULED_MIN_ROWS, (len(spans) + 1) // 2)
    for xs in ([a for a, _ in spans], [b for _, b in spans], [(a + b) / 2 for a, b in spans]):
        if any(sum(1 for y in xs if abs(y - x) <= tolerance) >= need for x in xs):
            return True
    return False


_NUMERIC_CELL = re.compile(r"^[\d\s.,:;/%+\-–×x()]+$")


def _unruled_cells(
    block: List[List[_Unit]], gutters: List[Tuple[float, float]]
) -> Optional[List[List[List[Dict[str, Any]]]]]:
    """A block's cells, row by row and column by column (the words of each), when it is a table
    (`UNRULED_*`); else None. A line with nothing in the first column, and text in fewer than half
    of the columns, continues the row above."""
    if len(block) < UNRULED_MIN_ROWS:
        return None
    bounds = [(a + b) / 2 for a, b in gutters]
    n_cols = len(bounds) + 1
    rows: List[List[List[Dict[str, Any]]]] = []
    spans: List[List[Tuple[float, float]]] = [[] for _ in range(n_cols)]
    two_runs = [0] * n_cols
    for line in block:
        cells: List[List[Dict[str, Any]]] = [[] for _ in range(n_cols)]
        runs: List[set] = [set() for _ in range(n_cols)]
        for s, seg in enumerate(line):
            for word in seg.words:
                cx = (float(word["x0"]) + float(word["x1"])) / 2
                c = sum(1 for x in bounds if cx > x)
                cells[c].append(word)
                runs[c].add(s)
        for c, cell in enumerate(cells):
            if cell:
                spans[c].append(
                    (min(float(w["x0"]) for w in cell), max(float(w["x1"]) for w in cell))
                )
                two_runs[c] += len(runs[c]) > 1
        # A line with nothing in the first column is the next line of the cells above, when it holds
        # text in fewer than half of the columns (a long cell or two wrapped). A line across half of
        # them or more is a row of its own: the next line of an entry typed with tab stops (12-10).
        if rows and not cells[0] and 2 * sum(1 for cell in cells if cell) < n_cols:
            for c in range(n_cols):
                rows[-1][c].extend(cells[c])
        else:
            rows.append(cells)
    if n_cols < UNRULED_MIN_COLS:
        return None
    if sum(1 for row in rows if sum(1 for cell in row if cell) >= 2) < UNRULED_MIN_ROWS:
        return None
    if any(2 * sum(1 for row in rows if row[c]) < len(rows) for c in range(n_cols)):
        return None
    # A cell holds one run of text a line. A column most of whose lines hold two runs a column's gap
    # apart (`SEGMENT_GAP_RATIO`) is two columns the first line had no gutter between (a header whose
    # first cell sits on other lines): no table starts there, and a later line may start one (12-10).
    if any(2 * two_runs[c] > len(spans[c]) for c in range(n_cols)):
        return None
    tolerance = UNRULED_ALIGN_TOLERANCE * _em([seg for line in block for seg in line])
    if not all(_lined_up(column, tolerance) for column in spans):
        return None
    texts = [" ".join(w["text"] for w in cell) for row in rows for cell in row if cell]
    words = sum(len(text.split()) for text in texts) / len(texts)
    numeric = sum(1 for text in texts if _NUMERIC_CELL.match(text)) / len(texts)
    if words > UNRULED_MAX_WORDS and numeric < UNRULED_NUMERIC_SHARE:
        return None
    return rows


def _table_unit(
    block: List[List[_Unit]],
    rows: List[List[List[Dict[str, Any]]]],
    label: str,
    counter: List[int],
) -> _Unit:
    """An unruled table as a unit: its grid (every position a cell, an empty one boxed by its
    column and row), the lines of each cell, and the block's segments (`_Unit.cells`)."""
    number = counter[0]
    counter[0] += 1
    group = f"{TABLE_GROUP_PREFIX}{number}"
    n_cols = len(rows[0])
    grid = DigitalTable(
        table_id=f"t{number}", page=label, n_rows=len(rows), n_cols=n_cols, group_id=group
    )
    columns = [[w for row in rows for w in row[c]] for c in range(n_cols)]
    col_x = [
        (min(float(w["x0"]) for w in col), max(float(w["x1"]) for w in col)) if col else (0.0, 0.0)
        for col in columns
    ]
    lines: List[DigitalLine] = []
    for r, row in enumerate(rows):
        row_words = [w for cell in row for w in cell]
        top = min(float(w["top"]) for w in row_words)
        bottom = max(float(w["bottom"]) for w in row_words)
        for c, cell in enumerate(row):
            gid = f"{group}-r{r}c{c}"
            if cell:
                box = (
                    min(float(w["x0"]) for w in cell),
                    min(float(w["top"]) for w in cell),
                    max(float(w["x1"]) for w in cell),
                    max(float(w["bottom"]) for w in cell),
                )
            else:
                box = (col_x[c][0], top, col_x[c][1], bottom)
            grid.cells.append(
                {
                    "row": r,
                    "col": c,
                    "is_header": r == 0,
                    "group_id": gid,
                    "bbox": [round(v, 3) for v in box],
                }
            )
            for line_words in _cluster_lines(cell) if cell else []:
                line = _line_from_words(line_words, label)
                line.group_id = gid
                lines.append(line)
    segs = [seg for line in block for seg in line]
    return _Unit(
        x0=min(u.x0 for u in segs),
        top=min(u.top for u in segs),
        x1=max(u.x1 for u in segs),
        bottom=max(u.bottom for u in segs),
        table=(grid, lines),
        cells=segs,
    )


# ── the page census (pypdfium2) ───────────────────────────────────────────────

#: A box in the PDF's user space or in the reader's frame: `(x0, y0, x1, y1)` / `[x0, top, x1, bottom]`.
_Box = Tuple[float, float, float, float]


class _PageGraphics(NamedTuple):
    """What pypdfium2 tells of a page's pictures and pdfplumber cannot (#5, 12-09), in the PDF's user
    space (carried out of their forms, `pdf_coverage.to_page`): each image's placement and the part
    of it its clipping path shows (None when it shows none of it); each path its clip cuts, its
    bounds and the part shown; and each embedded drawing (a Form XObject that draws paths or images)
    with the boxes of its own text objects. `error` says why they could not be read (None when they
    were): the page's images then keep their placement, which the paradata count."""

    images: List[Tuple[_Box, Optional[_Box]]]
    clipped_paths: List[Tuple[_Box, Optional[_Box]]]
    forms: List[Tuple[_Box, List[_Box]]]
    error: Optional[str] = None


def _clip_box(obj: Any, pdfium_c: Any) -> Optional[_Box]:
    """The box of a pypdfium2 object's clipping path, in the object's own space: the intersection
    of its paths' boxes (an empty one when they do not meet); None when it has no clipping path."""
    clip = pdfium_c.FPDFPageObj_GetClipPath(obj.raw)
    if not clip:
        return None
    box: Optional[_Box] = None
    for i in range(max(0, pdfium_c.FPDFClipPath_CountPaths(clip))):
        xs: List[float] = []
        ys: List[float] = []
        for j in range(max(0, pdfium_c.FPDFClipPath_CountPathSegments(clip, i))):
            segment = pdfium_c.FPDFClipPath_GetPathSegment(clip, i, j)
            x, y = ctypes.c_float(), ctypes.c_float()
            if segment and pdfium_c.FPDFPathSegment_GetPoint(
                segment, ctypes.byref(x), ctypes.byref(y)
            ):
                xs.append(x.value)
                ys.append(y.value)
        if not xs:
            continue
        b = (min(xs), min(ys), max(xs), max(ys))
        box = (
            b
            if box is None
            else (max(box[0], b[0]), max(box[1], b[1]), min(box[2], b[2]), min(box[3], b[3]))
        )
    return box


def _shown(box: _Box, clip: Optional[_Box]) -> Optional[_Box]:
    """The part of `box` a clip box shows: `box` without a clip, None when it shows none of it."""
    if clip is None:
        return box
    shown = (max(box[0], clip[0]), max(box[1], clip[1]), min(box[2], clip[2]), min(box[3], clip[3]))
    return shown if shown[2] > shown[0] and shown[3] > shown[1] else None


#: An image of one colour carries nothing but its colour, so a filter that compresses stores it in
#: a few bytes a row: `_one_colour` decodes an image only when its encoded data takes at most
#: `ONE_COLOUR_MAX_BITS` bits a pixel, or `ONE_COLOUR_MIN_BYTES` bytes whatever its size (a small
#: image's headers). In the 15 samples (12-10) the 101 images of one colour take 1 or 339 bytes (0.09
#: bits a pixel at most) and 99 in 100 of the others more than a quarter of a bit; decoding every
#: image cost 25 s, up to 170 ms a JPEG 2000 photo, and the gate leaves 0.2 s. An image the gate
#: passes by is a raster, as before the rule.
ONE_COLOUR_MAX_BITS = 0.25
ONE_COLOUR_MIN_BYTES = 1024


def _one_colour(obj: Any, pdfium_c: Any) -> Optional[bytes]:
    """The colour of an image whose pixels are all one colour, as its bitmap's first pixel; None
    when they are not, when its data is too large for one colour (`ONE_COLOUR_*`), or when it cannot
    be decoded (#5, 12-10). Row by row, so a photo that gets this far stops at its first row."""
    try:
        width, height = (int(v) for v in obj.get_px_size())
        encoded = int(pdfium_c.FPDFImageObj_GetImageDataRaw(obj.raw, None, 0))
    except Exception:
        return None
    if encoded > max(ONE_COLOUR_MIN_BYTES, ONE_COLOUR_MAX_BITS * width * height / 8):
        return None
    try:
        bitmap = obj.get_bitmap(render=False)
        width, height = int(bitmap.width), int(bitmap.height)
        channels, stride = int(bitmap.n_channels), int(bitmap.stride)
        pixels = memoryview(bitmap.buffer).cast("B")
    except Exception:
        return None
    if width <= 0 or height <= 0:
        return None
    first = bytes(pixels[:channels])
    row = first * width
    for r in range(height):
        if bytes(pixels[r * stride : r * stride + width * channels]) != row:
            return None
    return first


def _page_graphics(objects: Sequence[Any], pdfium_c: Any, page_area: float = 0.0) -> _PageGraphics:
    """A pypdfium2 page's `_PageGraphics` from its objects (forms included, `FORM_DEPTH` deep). An
    image that may be a picture (at least `GRAPHIC_MIN_SIDE` both ways, under the page share of a
    background) carries its colour when it has one only (`_one_colour`)."""
    images: List[Tuple[_Box, Optional[_Box], Optional[bytes]]] = []
    max_share = digital_graphics.figure_max_page_share()
    clipped: List[Tuple[_Box, Optional[_Box]]] = []
    forms: Dict[int, Tuple[Any, List[_Box], List[bool]]] = {}
    for obj in objects:
        kind = obj.type
        if kind == pdfium_c.FPDF_PAGEOBJ_FORM:
            forms.setdefault(id(obj), (obj, [], [False]))
        if kind not in (
            pdfium_c.FPDF_PAGEOBJ_IMAGE,
            pdfium_c.FPDF_PAGEOBJ_PATH,
            pdfium_c.FPDF_PAGEOBJ_TEXT,
        ):
            continue
        own = object_box(obj)
        container = obj.container
        if container is not None:
            entry = forms.setdefault(id(container), (container, [], [False]))
            if kind == pdfium_c.FPDF_PAGEOBJ_TEXT:
                entry[1].append(to_page(obj, own))
            else:
                entry[2][0] = True
        if kind == pdfium_c.FPDF_PAGEOBJ_TEXT:
            continue
        clip = _clip_box(obj, pdfium_c)
        shown = _shown(own, clip)
        visible = to_page(obj, shown) if shown is not None else None
        if kind == pdfium_c.FPDF_PAGEOBJ_IMAGE:
            placed = to_page(obj, own)
            w, h = abs(placed[2] - placed[0]), abs(placed[3] - placed[1])
            colour = None
            if (
                w >= GRAPHIC_MIN_SIDE
                and h >= GRAPHIC_MIN_SIDE
                and (not page_area or w * h < max_share * page_area)
            ):
                colour = _one_colour(obj, pdfium_c)
            images.append((placed, visible, colour))
        elif clip is not None and (shown is None or shown != own):
            clipped.append((to_page(obj, own), visible))
    drawings = [
        (to_page(form, object_box(form)), texts)
        for form, texts, draws in forms.values()
        if draws[0] and texts
    ]
    return _PageGraphics(images, clipped, drawings)


def _census(
    path: str, n_pages: int
) -> Tuple[List[str], List[Tuple[int, int]], List[Optional[str]], List[_PageGraphics]]:
    """Page labels, (text objects, invisible text objects) per page, per page why its census
    could not be taken (None when it was), and what each page's objects tell of its pictures
    (`_PageGraphics`: images where their clip shows them, paths their clip cuts, embedded drawings
    and their text; #5, 12-09).

    pypdfium2 because pdfplumber (pdfminer) exposes neither the /PageLabels tree nor the
    text render mode. Ported from atrium-alto-postprocess `text_formats.read_pdf` (#31) so
    the two tools classify a page the same way.

    The census decides whether a page's text layer is a prior OCR run, so it fails closed (D13,
    atrium-project#84). It used to degrade to "no invisible text", which made every page with words
    `digital`: a page under an earlier OCR layer then passed as born-digital text and never reached
    the ATR. Now:

    * without pypdfium2 the conversion stops (`missing_dependency`: exit 2, 501), as without
      pdfplumber; it is part of the converter stack (`requirements_digital.txt`);
    * a PDF pypdfium2 cannot open, or whose page count differs from pdfplumber's, is refused
      (`corrupt` or `encrypted`: exit 4, 422);
    * a page whose census cannot be taken keeps its text and goes to the ATR (`extract_pdf` makes
      it `none`, and `digital_to_json` names the census in its reason), as a page the
      furniture-only check cannot measure does.

    A page label that cannot be read keeps the page's physical number: a label is not content. The
    pictures' graphics are read on the same pass; a page whose graphics cannot be read keeps its
    census, and its images their placements (`_PageGraphics.error`).
    """
    labels = [str(i + 1) for i in range(n_pages)]
    try:
        import pypdfium2 as pdfium  # noqa: PLC0415  (imported on use, as pdfplumber is)
        import pypdfium2.raw as pdfium_c  # noqa: PLC0415
    except ImportError as exc:
        raise missing_dependency("pypdfium2", "pypdfium2") from exc
    try:
        pdf = pdfium.PdfDocument(path)
    except Exception as exc:
        raise _open_error(exc) from exc
    counts: List[Tuple[int, int]] = []
    errors: List[Optional[str]] = []
    graphics: List[_PageGraphics] = []
    try:
        if len(pdf) != n_pages:
            raise DigitalInputError(
                "corrupt",
                f"PDF could not be read: pypdfium2 reads {len(pdf)} page(s) and pdfplumber {n_pages}",
            )
        for i in range(n_pages):
            try:
                labels[i] = pdf.get_page_label(i) or labels[i]
            except Exception:
                pass
            n_text = n_invisible = 0
            error = None
            page = None
            page_graphics = _PageGraphics([], [], [], None)
            try:
                page = pdf[i]
                objects = list(page.get_objects(max_depth=FORM_DEPTH))
                for obj in objects:
                    if obj.type != pdfium_c.FPDF_PAGEOBJ_TEXT:
                        continue
                    n_text += 1
                    mode = pdfium_c.FPDFTextObj_GetTextRenderMode(obj.raw)
                    if mode == pdfium_c.FPDF_TEXTRENDERMODE_INVISIBLE:
                        n_invisible += 1
                try:
                    page_graphics = _page_graphics(
                        objects, pdfium_c, float(page.get_width()) * float(page.get_height())
                    )
                except Exception as exc:  # the census stands; the images keep their placement
                    page_graphics = _PageGraphics([], [], [], f"{type(exc).__name__}: {exc}")
            except Exception as exc:  # one unreadable page goes to the ATR, not a failed PDF
                n_text = n_invisible = 0
                error = f"{type(exc).__name__}: {exc}"
                page_graphics = _PageGraphics([], [], [], error)
            finally:
                if page is not None:
                    page.close()
            counts.append((n_text, n_invisible))
            errors.append(error)
            graphics.append(page_graphics)
    finally:
        pdf.close()
    return labels, counts, errors, graphics


# ── document-level passes ────────────────────────────────────────────────────


def _furniture_key(text: str) -> str:
    return re.sub(r"\d+", "#", re.sub(r"\s+", " ", text.strip().lower()))


def _mark_furniture(pages: List[Tuple[DigitalPage, List[_Unit]]]) -> None:
    """Running headers/footers: margin-band lines that repeat across pages, and page numbers.

    Repetition is judged on the digit-normalised text, so "Strana 3" and "Strana 4" are the
    same furniture line; a lone page number in a margin band is furniture on its own.
    """
    n_pages = sum(1 for page, _ in pages if page.height)
    seen: Dict[Tuple[str, str], int] = Counter()
    for page, units in pages:
        if not page.height:
            continue
        keys = set()
        for unit in units:
            if unit.table is not None:
                continue
            band = _band(unit, page.height)
            if band:
                keys.add((band, _furniture_key(unit.text)))
        for key in keys:
            seen[key] += 1

    for page, units in pages:
        if not page.height:
            continue
        for unit in units:
            if unit.table is not None:
                continue
            band = _band(unit, page.height)
            if not band:
                continue
            repeats = seen[(band, _furniture_key(unit.text))]
            if (
                n_pages >= 2 and repeats >= 2 and repeats >= FURNITURE_MIN_SHARE * n_pages
            ) or _PAGE_NUMBER.match(unit.text):
                unit.region = band


def bold_heading_max_share() -> float:
    """The effective `BOLD_HEADING_MAX_SHARE` (the setting, else the module default)."""
    try:
        import tool_limits  # noqa: PLC0415  (repo root)
    except ImportError:  # pragma: no cover - the repo root is on sys.path when the CLI runs
        return BOLD_HEADING_MAX_SHARE
    return float(tool_limits.BOLD_HEADING_MAX_SHARE.get())


def furniture_only_image_coverage() -> float:
    """The effective `FURNITURE_ONLY_IMAGE_COVERAGE` (the setting, else the module default)."""
    try:
        import tool_limits  # noqa: PLC0415  (repo root)
    except ImportError:  # pragma: no cover - the repo root is on sys.path when the CLI runs
        return FURNITURE_ONLY_IMAGE_COVERAGE
    return float(tool_limits.FURNITURE_ONLY_IMAGE_COVERAGE.get())


def _pdf_box(value: Any) -> Optional[Tuple[float, float, float, float]]:
    try:
        x0, x1 = sorted((float(value[0]), float(value[2])))
        y0, y1 = sorted((float(value[1]), float(value[3])))
    except (TypeError, ValueError, IndexError):
        return None
    return x0, y0, x1, y1


def _page_frame(page: Any) -> Optional[PageFrame]:
    """The page's frame (D28): MediaBox, CropBox clipped to it (as viewers do), /Rotate. None when the
    page names no usable MediaBox; the boxes then stay in the reader's frame."""
    try:
        from pdfplumber.utils import resolve_all  # noqa: PLC0415  (optional dependency)

        attrs = page.page_obj.attrs
        mediabox = _pdf_box(resolve_all(attrs.get("MediaBox")))
        cropbox = _pdf_box(resolve_all(attrs.get("CropBox"))) or mediabox
        rotation = int(page.rotation or 0) % 360
    except Exception:
        return None
    if mediabox is None or cropbox is None or rotation not in (0, 90, 180, 270):
        return None
    clipped = (
        max(cropbox[0], mediabox[0]),
        max(cropbox[1], mediabox[1]),
        min(cropbox[2], mediabox[2]),
        min(cropbox[3], mediabox[3]),
    )
    if clipped[2] <= clipped[0] or clipped[3] <= clipped[1]:
        clipped = mediabox  # a CropBox outside the MediaBox: viewers fall back to the MediaBox
    return PageFrame(
        mediabox=mediabox, cropbox=clipped, rotation=rotation, scale=_user_unit(page) or 1.0
    )


#: The share of a page's characters that must run one way for `_upright_rotation` to read the page
#: turned: a page with vertical table headers or a rotated label among upright text stays as it is.
UPRIGHT_MAJORITY = 0.5


def _char_turn(char: Dict[str, Any]) -> Optional[int]:
    """How far a character's baseline is turned clockwise from upright on the page as read, in
    quarter turns (0-3); None for a slanted or degenerate one. pdfminer's matrix is in device space,
    y up: upright text runs (1, 0), text turned a quarter clockwise runs (0, -1)."""
    matrix = char.get("matrix")
    if not matrix or len(matrix) < 2:
        return None
    a, b = float(matrix[0]), float(matrix[1])
    if abs(a) < 1e-9 and abs(b) < 1e-9:
        return None
    if abs(b) <= abs(a) * 0.01:
        return 0 if a > 0 else 2
    if abs(a) <= abs(b) * 0.01:
        return 1 if b < 0 else 3
    return None


def _upright_rotation(page: Any) -> int:
    """The rotation to read a /Rotate page under so that most of its text is upright (#84, 12-16:
    text set upright on a page later turned by /Rotate came out in reverse line order at 90 and
    270 and with its letters reversed at 180, since pdfplumber reads the displayed page). The
    page's own rotation unless more than `UPRIGHT_MAJORITY` of its characters run one other way."""
    rotation = int(page.rotation or 0) % 360
    turns: Counter = Counter()
    for char in page.chars:
        if str(char.get("text", "")).strip():
            turn = _char_turn(char)
            if turn is not None:
                turns[turn] += 1
    total = sum(turns.values())
    if not total:
        return rotation
    turn, count = turns.most_common(1)[0]
    if turn == 0 or count <= total * UPRIGHT_MAJORITY:
        return rotation
    return (rotation - 90 * turn) % 360


def _read_turned(pdf: Any, page: Any, rotation: int) -> Any:
    """`page` read again by pdfplumber as if its /Rotate were `rotation`: its objects then sit in that
    frame, which the page's `PageFrame.read_rotation` undoes. Only the parsed page object is changed,
    never the file."""
    import pdfplumber  # noqa: PLC0415  (optional dependency)

    page_obj = page.page_obj
    page.close()
    page_obj.rotate = rotation
    page_obj.attrs["Rotate"] = rotation
    return pdfplumber.page.Page(
        pdf, page_obj, page_number=page.page_number, initial_doctop=page.initial_doctop
    )


def _user_unit(page: Any) -> Optional[float]:
    """The page's /UserUnit when it is a positive number other than 1 (D28)."""
    try:
        from pdfplumber.utils import resolve_all  # noqa: PLC0415  (optional dependency)

        value = float(resolve_all(page.page_obj.attrs.get("UserUnit")) or 1.0)
    except Exception:
        return None
    return value if value > 0 and value != 1.0 else None


def _darkest(bitmap: Any) -> int:
    """The darkest byte of a pypdfium2 bitmap's pixels (row padding left out); 255 for no pixel."""
    raw = bytes(bitmap.buffer)
    row = bitmap.width * bitmap.n_channels
    darkest = 255
    for y in range(bitmap.height):
        start = y * bitmap.stride
        darkest = min(darkest, min(raw[start : start + row], default=255))
        if darkest < BLANK_INK_LEVEL:
            break
    return darkest


def _mark_blank(path: str, pages: List[Tuple[DigitalPage, List[_Unit]]]) -> None:
    """A page with no text whose rendering shows nothing is `blank` (D29, atrium-project#84).

    It is routed `empty` (no docproc `pages[]` entry, a record row with `content_status: empty`)
    instead of `none`, which sends the page — and the whole document (H4) — to the ATR. Only a
    rendering without any pixel darker than `BLANK_INK_LEVEL` counts: a speck, a faint pencil mark,
    a white image with a grey edge keep the page `none`, so a scan is never lost. pdfium renders the
    displayed page (the CropBox, after /Rotate) with its annotations. Without pypdfium2, or when a
    page cannot be rendered, the page stays `none`.
    """
    candidates = [page for page, units in pages if page.text_layer == TEXT_LAYER_NONE and not units]
    if not candidates:
        return
    try:
        import pypdfium2 as pdfium  # noqa: PLC0415  (optional dependency, imported on use)

        pdf = pdfium.PdfDocument(path)
    except Exception:
        return
    try:
        for page in candidates:
            if not 1 <= page.page_index <= len(pdf):
                continue
            handle = None
            try:
                handle = pdf[page.page_index - 1]
                bitmap = handle.render(
                    scale=BLANK_RENDER_DPI / 72, grayscale=True, draw_annots=True
                )
                darkest = _darkest(bitmap)
                bitmap.close()
            except Exception:  # an unrenderable page keeps `none`: the ATR reads it
                continue
            finally:
                if handle is not None:
                    handle.close()
            if darkest >= BLANK_INK_LEVEL:
                page.text_layer = TEXT_LAYER_BLANK
    finally:
        pdf.close()


def _mark_furniture_only(path: str, pages: List[Tuple[DigitalPage, List[_Unit]]]) -> None:
    """A page whose only text is its running header or footer, over images: `none` (#5).

    A scanned page inserted into a born-digital report and then numbered or stamped by the
    PDF's producer (Acrobat's "Add Header & Footer", Bates numbers) has a text layer: the page
    number. It used to be `digital` and went to NLP with nothing to read, while its content,
    the scan, was never offered to OCR. When every text unit of a `digital` page is furniture
    (no body text, no table) and its images cover at least `FURNITURE_ONLY_IMAGE_COVERAGE` of
    the page, the page's content has no text layer: it is `none`, and Layer B flags it with a
    reason that says so (`digital_to_json._reason_furniture_only`). Its furniture lines stay.

    Coverage is measured only for such pages (`api_util/pdf_coverage.py`, the measurement
    the `research` branch's `tools/samples_report.py` reports for every page). A page it cannot be measured for (no
    pypdfium2, a PDF or a page pypdfium2 cannot read) is `none` too, the failure in
    `image_coverage_error` for its reason (D13): it used to keep `digital`, and a scan under its
    page number never reached the ATR.
    """
    candidates = [
        page
        for page, units in pages
        if page.text_layer == TEXT_LAYER_DIGITAL
        and units
        and all(unit.table is None and unit.region for unit in units)
    ]
    if not candidates:
        return
    try:
        import pypdfium2 as pdfium  # noqa: PLC0415  (optional dependency, imported on use)

        pdf = pdfium.PdfDocument(path)
    except Exception as exc:
        for page in candidates:
            _coverage_unmeasured(page, f"{type(exc).__name__}: {exc}")
        return
    threshold = furniture_only_image_coverage()
    try:
        for page in candidates:
            if not 1 <= page.page_index <= len(pdf):
                _coverage_unmeasured(page, f"pypdfium2 reads {len(pdf)} page(s)")
                continue
            handle = None
            try:
                handle = pdf[page.page_index - 1]
                _, coverage = image_coverage(handle)
            except Exception as exc:  # one unreadable page goes to the ATR, not a failed PDF
                _coverage_unmeasured(page, f"{type(exc).__name__}: {exc}")
                continue
            finally:
                if handle is not None:
                    handle.close()
            page.image_coverage = round(coverage, 4)
            if coverage >= threshold:
                page.text_layer = TEXT_LAYER_NONE
    finally:
        pdf.close()


def _coverage_unmeasured(page: DigitalPage, error: str) -> None:
    """A page whose only text is furniture and whose image coverage could not be measured: `none`
    (D13), and why (`digital_to_json._reason_furniture_only` names the failed check)."""
    page.text_layer = TEXT_LAYER_NONE
    page.image_coverage_error = error


def _band(unit: _Unit, height: float) -> Optional[str]:
    if unit.bottom <= MARGIN_BAND * height:
        return REGION_HEADER
    if unit.top >= (1 - MARGIN_BAND) * height:
        return REGION_FOOTER
    return None


def _heading_candidate(page: DigitalPage, line: DigitalLine) -> bool:
    """A line that counts for the body size and may be a heading (`_assign_headings`)."""
    return (
        page.text_layer == TEXT_LAYER_DIGITAL
        and line.region is None
        and not in_table(line.group_id)
        and not line.vertical
        and bool(line.size)
    )


def _has_letter(text: str) -> bool:
    return any(ch.isalpha() for ch in text)


def _references(lines: Sequence[DigitalLine]) -> List[Tuple[str, float]]:
    """The footnote references set in `lines`: `(mark, top)` of each word that is a mark alone,
    smaller than the word before it, touching it and raised over it (`FOOTNOTE_MARK_*`)."""
    found: List[Tuple[str, float]] = []
    for line in lines:
        for (before, box_before), (word, box) in zip(line.words, line.words[1:], strict=False):
            mark = FOOTNOTE_MARK.match(word)
            if mark is None or mark.group(1) != word or not before:
                continue
            height, height_before = box[3] - box[1], box_before[3] - box_before[1]
            if (
                height < FOOTNOTE_MARK_SIZE * height_before
                and -1.0 <= box[0] - box_before[2] <= FOOTNOTE_MARK_TOUCH
                and box_before[3] - box[3] > FOOTNOTE_MARK_RAISE
                and (before[-1].isalpha() or before[-1] in '.,;:)"\u201c\u201d')
            ):
                found.append((word, float(box[1])))
    return found


def _mark_footnotes(document: DigitalDocument, body: float) -> int:
    """Mark the footnotes of each `digital` page (`FOOTNOTE_*`), in place: their lines are
    `REGION_FOOTNOTE`, no heading, one group per footnote (`fn{mark}-p{page}`, the Markdown's
    `[^mark]`). Returns how many footnotes it marked."""
    marked = 0
    for page in document.pages:
        if page.text_layer != TEXT_LAYER_DIGITAL:
            continue
        lines = [
            line
            for line in page.lines
            if line.region is None
            and line.picture is None
            and not in_table(line.group_id)
            and line.bbox
            and line.size
        ]
        references = _references(lines)
        if not references:
            continue
        small = [line.size < FOOTNOTE_MAX_SIZE * body for line in lines]
        start = None
        for i, line in enumerate(lines):
            mark = FOOTNOTE_MARK.match(line.text)
            if (
                small[i]
                and mark is not None
                and any(m == mark.group(1) and top < line.bbox[1] for m, top in references)
                and not any(
                    not small[k] and other.bbox[1] > line.bbox[1] for k, other in enumerate(lines)
                )
            ):
                start = i
                break
        if start is None:
            continue
        group = None
        previous: Optional[str] = None
        seen: Counter = Counter()
        for line in lines[start:]:
            if line.size >= FOOTNOTE_MAX_SIZE * body:
                break
            mark = FOOTNOTE_MARK.match(line.text)
            if mark is not None and (
                any(m == mark.group(1) for m, _ in references)
                or (
                    previous is not None
                    and previous.isdigit()
                    and mark.group(1) == str(int(previous) + 1)
                )
            ):
                previous = mark.group(1)
                seen[mark.group(1)] += 1
                suffix = f".{seen[mark.group(1)]}" if seen[mark.group(1)] > 1 else ""
                group = f"fn{mark.group(1)}{suffix}-p{page.page_index}"
                marked += 1
            line.region = REGION_FOOTNOTE
            line.group_id = group
            line.heading_level = None
    return marked


def _assign_headings(document: DigitalDocument) -> None:
    """Heading levels by font size against the document's body size (char-weighted mode).

    A heading holds a letter: a page number, a year, a sheet number or a north arrow ("±") set
    large is none, and its size makes no heading level (#5, 12-10: 31 such "headings" in the 15
    AMČR reports). The bold titles' rule asks the same (`_bold_titles`). A size that sets a tenth
    of the text, and about a page of it, is a second body, not a heading size
    (`HEADING_MAX_SIZE_SHARE`, `HEADING_SECOND_BODY_MIN_CHARS`).

    Only the body lines of `digital` pages count, both for the body size and as headings. A
    table's small type would otherwise become the "body" and every paragraph a heading (#5: 1,927
    of 30,938 lines in a table-heavy AMČR report, Docling finding 192); a prior OCR layer's
    invisible text has sizes of its own (a lone "," became a heading), and a vertical run or the
    running header is never one. `garbled` is decided later (Layer B), so its pages still count.
    """
    candidates = [
        line for page in document.pages for line in page.lines if _heading_candidate(page, line)
    ]
    weights: Counter = Counter()
    for line in candidates:
        weights[line.size] += len(line.text)
    if not weights:
        return
    body = weights.most_common(1)[0][0]
    total = sum(weights.values())
    heading_sizes = sorted(
        {
            line.size
            for line in candidates
            if line.size >= HEADING_SIZE_RATIO * body
            and not (
                weights[line.size] >= HEADING_MAX_SIZE_SHARE * total
                and weights[line.size] >= HEADING_SECOND_BODY_MIN_CHARS
            )
            and len(line.text) <= HEADING_MAX_CHARS
            and _has_letter(line.text)
        },
        reverse=True,
    )
    levels = {size: min(i + 1, MAX_HEADING_LEVEL) for i, size in enumerate(heading_sizes)}
    for line in candidates:
        if line.size in levels and len(line.text) <= HEADING_MAX_CHARS and _has_letter(line.text):
            line.heading_level = levels[line.size]
    _bold_titles(document, body, min(len(heading_sizes) + 1, MAX_HEADING_LEVEL))
    # #5, 12-10: footnotes, by the same body size.
    document.structure_stats["footnotes"] += _mark_footnotes(document, body)


def _bold_titles(document: DigitalDocument, body: float, level: int) -> None:
    """Bold titles set at the body size become headings, one `level` below the size-based ones.

    AMČR reports set their section titles in bold at the body size, so the size rule alone left
    them body text (atrium-digital-convert#5). A body line is a title when nearly all of it is
    bold, it is 2-100 characters with a letter in it, does not end in a comma, semicolon or
    hyphen, is no list item, stands in a run of at most two bold lines (more is a bold
    paragraph), and the same bold text is not on three or more pages (a running line set in
    the body area). None of it applies when bold body-size text is over `BOLD_HEADING_MAX_SHARE`
    of the document's body text, or when that setting is 0.
    """
    limit = bold_heading_max_share()
    if limit <= 0:
        return
    tolerance = BOLD_HEADING_SIZE_TOLERANCE * body
    runs: List[List[DigitalLine]] = []
    body_chars = bold_chars = 0
    pages_of: Dict[str, set] = defaultdict(set)
    for page in document.pages:
        run: List[DigitalLine] = []
        for line in page.lines:
            if not _heading_candidate(page, line):
                continue
            at_body_size = line.heading_level is None and abs(line.size - body) <= tolerance
            if at_body_size:
                body_chars += len(line.text)
            if at_body_size and line.bold_share >= BOLD_HEADING_MIN_BOLD_SHARE:
                bold_chars += len(line.text)
                pages_of[_furniture_key(line.text)].add(page.page_index)
                run.append(line)
            elif run:
                runs.append(run)
                run = []
        if run:
            runs.append(run)
    if not body_chars or bold_chars > limit * body_chars:
        return
    for run in runs:
        if len(run) > BOLD_HEADING_MAX_RUN:
            continue
        for line in run:
            text = line.text.strip()
            if (
                BOLD_HEADING_MIN_CHARS <= len(text) <= BOLD_HEADING_MAX_CHARS
                and _has_letter(text)
                and not text.endswith(_NOT_A_TITLE_END)
                and not _LIST_MARKER.match(text)
                and len(pages_of[_furniture_key(text)]) < BOLD_HEADING_RUNNING_PAGES
            ):
                line.heading_level = level


# ── pictures (atrium-digital-convert#5, 12-08; the parts and the text of pictures, 12-09) ─────

#: How far (pt) a pypdfium2 box carried to the reader's frame may lie from pdfplumber's for the two
#: to be one image, and how far a stroke may stick out of a clipped path's bounds and still be one of
#: its pieces: float noise and pdfplumber's rounding, under the width of a hairline.
CLIP_MATCH_PT = 1.5


def _reader_frame(page: Any) -> Callable[[Sequence[float]], List[float]]:
    """How a box in the PDF's user space (pypdfium2's, y up) is a box in the reader's frame
    (pdfplumber's `[x0, top, x1, bottom]`): pdfminer's /Rotate transform over the page's MediaBox,
    then pdfplumber's offsets (`Page.mediabox`, `Page.height`), as pdfplumber places its objects."""
    x0, y0, x1, y1 = (float(v) for v in page.page_obj.mediabox)
    rotation = int(page.rotation or 0) % 360
    if rotation == 90:
        ctm = (0.0, -1.0, 1.0, 0.0, -y0, x1)
    elif rotation == 180:
        ctm = (-1.0, 0.0, 0.0, -1.0, x1, y1)
    elif rotation == 270:
        ctm = (0.0, 1.0, -1.0, 0.0, y1, -x0)
    else:
        ctm = (1.0, 0.0, 0.0, 1.0, -x0, -y0)
    a, b, c, d, e, f = ctm
    ox, oy = float(page.mediabox[0]), float(page.mediabox[1])
    height = float(page.height)

    def convert(box: Sequence[float]) -> List[float]:
        xs, ys = [], []
        for x in (float(box[0]), float(box[2])):
            for y in (float(box[1]), float(box[3])):
                xs.append(a * x + c * y + e)
                ys.append(b * x + d * y + f)
        return [min(xs) + ox, height - max(ys) + oy, max(xs) + ox, height - min(ys) + oy]

    return convert


def _area(box: Sequence[float]) -> float:
    return max(0.0, float(box[2]) - float(box[0])) * max(0.0, float(box[3]) - float(box[1]))


def _masked(image: Dict[str, Any]) -> bool:
    """Whether an image has a soft or an explicit mask (`SMask`, `Mask`): its shape is the mask's, so
    one colour under it draws a shape, not a rectangle. A stencil mask (`imagemask`) is painted in
    the fill colour where its bits say, so a uniform one is a rectangle."""
    attrs = getattr(image.get("stream"), "attrs", None) or {}
    return bool(attrs.get("SMask") or attrs.get("Mask"))


def _image_data(image: Dict[str, Any]) -> Optional[str]:
    """A digest of an image's data as the PDF stores it, and of its size in pixels (#5, 12-10): two
    placements with the same digest show the same image, however many times the PDF stores it (the
    repeat rule, `digital_graphics.keep_pictures`). None when the data cannot be read."""
    stream = image.get("stream")
    try:
        data = stream.get_rawdata()
        if data is None:
            data = stream.get_data()
    except Exception:
        return None
    if not data:
        return None
    digest = hashlib.sha1(bytes(data))
    digest.update(repr(image.get("srcsize")).encode("ascii"))
    return digest.hexdigest()


def _shown_images(
    placements: List[List[float]],
    graphics: _PageGraphics,
    convert: Callable[[Sequence[float]], List[float]],
    stats: Counter,
) -> List[Tuple[int, List[float]]]:
    """The images a page shows, as `(index, box, colour)`: the index of each in `placements`
    (pdfplumber's, `page.images`), its box cut to what its clipping path shows (#5, 12-09) and its
    colour when it has one only (`_one_colour`, 12-10). Each is matched to pypdfium2's image at its
    place (`CLIP_MATCH_PT`). An image its clip shows nothing of is left out (`images_clipped_away`);
    one it cuts is counted (`images_clipped`); one without a match keeps its placement
    (`images_clip_unread`) and no colour."""
    found = [
        (convert(box), convert(shown) if shown is not None else None, colour)
        for box, shown, colour in graphics.images
    ]
    used: Set[int] = set()
    out: List[Tuple[int, List[float], Optional[bytes]]] = []
    for index, box in enumerate(placements):
        match = next(
            (
                j
                for j, (at, _, _) in enumerate(found)
                if j not in used
                and all(abs(at[k] - float(box[k])) <= CLIP_MATCH_PT for k in range(4))
            ),
            None,
        )
        if match is None:
            stats["images_clip_unread"] += 1
            out.append((index, list(box), None))
            continue
        used.add(match)
        visible = found[match][1]
        if visible is None:
            stats["images_clipped_away"] += 1
            continue
        shown = [
            max(float(box[0]), visible[0]),
            max(float(box[1]), visible[1]),
            min(float(box[2]), visible[2]),
            min(float(box[3]), visible[3]),
        ]
        if shown[2] <= shown[0] or shown[3] <= shown[1]:
            stats["images_clipped_away"] += 1
            continue
        if _area(shown) < _area(box) - CLIP_MATCH_PT * CLIP_MATCH_PT:
            stats["images_clipped"] += 1
        out.append((index, [round(v, 2) for v in shown], found[match][2]))
    return out


def _clip_strokes(
    members: List[digital_graphics.Member],
    clipped: Sequence[Tuple[List[float], Optional[List[float]]]],
    stats: Counter,
) -> List[digital_graphics.Member]:
    """A page's strokes cut to what their clipping paths show (#5, 12-09): a stroke lying within the
    bounds of a path its clip cuts (`CLIP_MATCH_PT`; the smallest such path) is one of its pieces, cut
    to the part shown (`strokes_clipped`; it carries where it is drawn, `digital_graphics.placed`) or
    left out when none of it is (`strokes_clipped_away`)."""
    if not clipped:
        return members
    cell = 64.0
    grid: Dict[Tuple[int, int], List[int]] = defaultdict(list)
    for i, (bounds, _) in enumerate(clipped):
        for gx in range(int(bounds[0] // cell), int(bounds[2] // cell) + 1):
            for gy in range(int(bounds[1] // cell), int(bounds[3] // cell) + 1):
                grid[(gx, gy)].append(i)
    out: List[digital_graphics.Member] = []
    for member in members:
        x0, top, x1, bottom = (float(v) for v in member[:4])
        near = grid.get((int(((x0 + x1) / 2) // cell), int(((top + bottom) / 2) // cell)), [])
        holders = [
            i
            for i in near
            if clipped[i][0][0] - CLIP_MATCH_PT <= x0
            and clipped[i][0][1] - CLIP_MATCH_PT <= top
            and clipped[i][0][2] + CLIP_MATCH_PT >= x1
            and clipped[i][0][3] + CLIP_MATCH_PT >= bottom
        ]
        if not holders:
            out.append(member)
            continue
        visible = clipped[min(holders, key=lambda i: _area(clipped[i][0]))][1]
        if visible is None:
            stats["strokes_clipped_away"] += 1
            continue
        shown = (
            max(x0, visible[0]),
            max(top, visible[1]),
            min(x1, visible[2]),
            min(bottom, visible[3]),
        )
        if shown[2] < shown[0] or shown[3] < shown[1]:
            stats["strokes_clipped_away"] += 1
            continue
        if shown == (x0, top, x1, bottom):
            out.append(member)
            continue
        stats["strokes_clipped"] += 1
        out.append((*shown, member[4], tuple(digital_graphics.placed(member))))
    return out


def _strokes(
    page: Any,
    tables: Sequence[_Unit],
    keep_vectors: bool,
    clipped: Sequence[Tuple[List[float], Optional[List[float]]]] = (),
    stats: Optional[Counter] = None,
    fills: Sequence[Tuple[Sequence[float], Sequence[float], bool]] = (),
) -> List[digital_graphics.Member]:
    """A PDF page's vector-drawing strokes, without the rules of its ruled `tables`, cut to what
    their clipping paths show (`_clip_strokes`), and its images of one colour as the fills they draw
    (`digital_graphics.fill_members`, 12-10); none for an office document's rendering
    (`keep_vectors`), whose drawings `digital_ir.page_pictures` finds."""
    if keep_vectors:
        return []
    boxes = [(u.x0, u.top, u.x1, u.bottom) for u in tables if u.table is not None]
    try:
        members = digital_graphics.drawing_members(page, boxes)
    except Exception as exc:
        raise _open_error(exc) from exc
    members = _clip_strokes(members, clipped, Counter() if stats is None else stats)
    return members + digital_graphics.fill_members(page, fills, boxes)


def _text_boxes(units: Sequence[_Unit]) -> List[Tuple[float, float, float, float]]:
    """The boxes of a page's text: its words, and its table cells' lines."""
    boxes: List[Tuple[float, float, float, float]] = []
    for unit in units:
        if unit.table is not None:
            boxes.extend(tuple(line.bbox) for line in unit.table[1] if line.bbox)  # type: ignore[misc]
        else:
            boxes.extend(
                (float(w["x0"]), float(w["top"]), float(w["x1"]), float(w["bottom"]))
                for w in unit.words
            )
    return boxes


#: An embedded drawing on a page (a Form XObject that draws paths or images), in the reader's frame:
#: its box and the boxes of its own text objects.
_Form = Tuple[List[float], List[List[float]]]


def _pictures(
    document: DigitalDocument,
    pages: List[Tuple[DigitalPage, List[_Unit]]],
    strokes: List[List[digital_graphics.Member]],
    forms: Optional[List[List[_Form]]] = None,
    stats: Optional[Counter] = None,
    placements: Optional[List[Optional[List[List[float]]]]] = None,
    identities: Optional[List[Optional[List[Optional[str]]]]] = None,
) -> None:
    """Each page's pictures (`DigitalPage.pictures`, `digital_graphics`) with their parts and drawn
    frames, and on a `digital` page the text that is part of them (`_figure_text`); what the rules
    did goes to `document.picture_stats`. `placements` and `identities` are each page's image
    placements and the digests of their data (`_image_data`), in the order of its `image_boxes`
    (`_shown_images`): where the repeat rule compares them, and what.

    After the furniture passes, so that what a page's pictures hold never decides its text layer:
    a plan page keeps its verdict, and its labels are read as the plan's text."""
    stats = Counter() if stats is None else stats
    forms = forms if forms is not None else [[] for _ in pages]
    placements = placements if placements is not None else [None for _ in pages]
    identities = identities if identities is not None else [None for _ in pages]
    boxes = [_text_boxes(units) for _, units in pages]
    candidates = [
        (
            page.width,
            page.height,
            digital_graphics.page_candidates(
                page.width,
                page.height,
                page.image_boxes,
                page_strokes,
                text,
                stats=stats,
                placements=page_placed,
                identities=page_data,
            ),
        )
        for (page, _), page_strokes, text, page_placed, page_data in zip(
            pages, strokes, boxes, placements, identities, strict=True
        )
    ]
    kept = digital_graphics.keep_pictures(candidates, stats=stats)
    for (page, units), page_strokes, text, page_forms, pictures in zip(
        pages, strokes, boxes, forms, kept, strict=True
    ):
        if pictures:
            digital_graphics.frame_pictures(
                page.width,
                page.height,
                pictures,
                digital_graphics.outlines(page_strokes),
                text,
                stats=stats,
            )
        page.pictures = pictures
        if pictures and page.text_layer == TEXT_LAYER_DIGITAL:
            units[:] = _figure_text(page, units, pictures, page_forms, stats)
    document.picture_stats = {key: int(value) for key, value in sorted(stats.items()) if value}


def _figure_text(
    page: DigitalPage,
    units: List[_Unit],
    pictures: List[PagePicture],
    forms: Sequence[_Form],
    stats: Counter,
) -> List[_Unit]:
    """A page's units, those that are part of a picture marked with its index (`_Unit.picture`).

    Nothing is left out and nothing is chosen by what it says (motyc, #5 12-09). A body segment is
    part of a picture when it is a text object of the embedded drawing that draws the picture
    (`digital_graphics.form_picture`), else when its centre lies on one of the picture's parts
    (`digital_graphics.holder`: an image where it is shown, a drawing, a drawing sheet, a drawn
    frame); the box of a merged picture is no part. An unruled "table" most of whose segments lie on
    a picture is the picture's labels lined up (12-10: a plan's labels leave gutters too): it is read
    as its segments, each judged alone. Running headers and footers and
    ruled tables stay the page's. `stats` counts the lines by part (`figure_text:<part>`)."""

    drawings = [
        (index, texts)
        for box, texts in forms
        if (index := digital_graphics.form_picture(box, pictures)) is not None
    ]

    def owner(unit: _Unit) -> Optional[Tuple[int, str]]:
        cx, cy = (unit.x0 + unit.x1) / 2, (unit.top + unit.bottom) / 2
        for index, texts in drawings:
            if any(t[0] <= cx <= t[2] and t[1] <= cy <= t[3] for t in texts):
                return index, digital_graphics.PART_FORM
        return digital_graphics.holder((unit.x0, unit.top, unit.x1, unit.bottom), pictures)

    expanded: List[_Unit] = []
    for unit in units:
        if (
            unit.table is not None
            and unit.cells
            and unit.region is None
            and 2 * sum(1 for cell in unit.cells if owner(cell) is not None) > len(unit.cells)
        ):
            expanded.extend(unit.cells)
        else:
            expanded.append(unit)
    for unit in expanded:
        if unit.table is not None or unit.region is not None:
            continue
        found = owner(unit)
        if found is not None:
            unit.picture = found[0]
            stats[f"figure_text:{found[1]}"] += 1
    return expanded


# ── entry point ───────────────────────────────────────────────────────────────


def _open_error(exc: Exception) -> DigitalInputError:
    text = f"{type(exc).__name__}: {exc}"
    if "password" in text.lower() or "encrypt" in text.lower():
        return DigitalInputError("encrypted", f"password-protected PDF ({text})")
    return DigitalInputError("corrupt", f"PDF could not be read ({text})")


def extract_pdf(path: str, doc_id: str, origin: str, keep_vectors: bool = False) -> DigitalDocument:
    """Layer A for PDF. Returns pages in reading order, lines not yet normalised (Layer B).

    With `keep_vectors` (an office document's rendering) each page also keeps the boxes of its vector
    paths (`DigitalPage.vector_boxes`), from which its drawings are boxed (`digital_ir.page_pictures`).
    Without it (a PDF), each page's pictures are found as it is read (`_pictures`,
    `digital_graphics`: images and drawings close together are one picture, each image and stroke
    where its clipping path shows it; logos and backgrounds are none), and the text that is part of
    a picture is kept, apart from the page's own: after its body, in the picture's group, region
    `REGION_FIGURE` (`_figure_text`, #5)."""
    try:
        import pdfplumber  # noqa: PLC0415  (optional dependency, imported on use)
    except ImportError as exc:
        raise missing_dependency("pdfplumber", "pdfplumber") from exc

    document = DigitalDocument(
        doc_id=doc_id,
        origin=origin,
        media_type="application/pdf",
        sha512=sha512_file(path),
        filename=os.path.basename(path),
    )
    document.use("pdfplumber", "pdfminer.six")

    try:
        pdf = pdfplumber.open(path)
    except Exception as exc:
        raise _open_error(exc) from exc

    staged: List[Tuple[DigitalPage, List[_Unit]]] = []
    # Each page's vector-drawing strokes (`digital_graphics.drawing_members`) and embedded drawings,
    # for its pictures; and what clipping paths did to its images and strokes.
    strokes: List[List[digital_graphics.Member]] = []
    forms: List[List[_Form]] = []
    placements: List[Optional[List[List[float]]]] = []
    identities: List[Optional[List[Optional[str]]]] = []
    clip_stats: Counter = Counter()
    table_counter = [0]
    overprinted = [0]
    with pdf:
        try:
            n_pages = len(pdf.pages)
        except Exception as exc:
            raise _open_error(exc) from exc
        labels, counts, census_errors, graphics = _census(path, n_pages)
        if any(n for n, _ in counts):
            document.use("pypdfium2")
        for index, page in enumerate(pdf.pages):
            label = labels[index]
            current = DigitalPage(
                page=label,
                # 1-BASED: the schema types page_index as `minimum: 1` and documents it as
                # the "1-based physical position". A 0-based value fails validation.
                page_index=index + 1,
                width=float(page.width or 0.0),
                height=float(page.height or 0.0),
                unit="pt",
            )
            current.frame = _page_frame(page)
            current.user_unit = _user_unit(page)
            if current.frame is not None and current.frame.rotation:
                read = _upright_rotation(page)
                if read != current.frame.rotation:
                    page = _read_turned(pdf, page, read)
                    current.frame = dataclasses.replace(current.frame, read_rotation=read)
                    current.width, current.height = (
                        float(page.width or 0.0),
                        float(page.height or 0.0),
                    )
            current.text_objects, current.invisible_text_objects = counts[index]
            try:
                words = _extract_words(page, overprinted)
                current.images = len(page.images)
                current.image_boxes = [
                    [round(float(im[k]), 2) for k in ("x0", "top", "x1", "bottom")]
                    for im in page.images
                ]
                page_data: Optional[List[Optional[str]]] = None
                current.vector_paths = len(page.curves) + len(page.lines) + len(page.rects)
                page_clips: List[Tuple[List[float], Optional[List[float]]]] = []
                page_forms: List[_Form] = []
                page_placed: Optional[List[List[float]]] = None
                page_fills: List[Tuple[List[float], List[float], bool]] = []
                if keep_vectors:
                    # #5, 12-10: what each image is, for the office path's repeat rule.
                    current.image_data = [_image_data(im) for im in page.images]
                    current.vector_boxes = [
                        [round(float(obj[k]), 2) for k in ("x0", "top", "x1", "bottom")]
                        for obj in (*page.curves, *page.lines, *page.rects)
                    ]
                else:
                    # #5, 12-09: an image or a stroke is where its clipping path shows it.
                    convert = _reader_frame(page)
                    # #5, 12-10: what each image is, for the repeat rule; an image of one colour is
                    # the fill it draws.
                    data = [_image_data(im) for im in page.images]
                    shown = []
                    for i, box, colour in _shown_images(
                        current.image_boxes, graphics[index], convert, clip_stats
                    ):
                        if colour is not None and not _masked(page.images[i]):
                            white = not page.images[i].get("imagemask") and min(colour[:3]) >= 242
                            page_fills.append((box, current.image_boxes[i], white))
                            clip_stats["images_one_colour"] += 1
                        else:
                            shown.append((i, box))
                    page_placed = [current.image_boxes[i] for i, _ in shown]
                    page_data = [data[i] for i, _ in shown]
                    current.image_boxes = [box for _, box in shown]
                    page_clips = [
                        (convert(bounds), convert(shown) if shown is not None else None)
                        for bounds, shown in graphics[index].clipped_paths
                    ]
                    page_forms = [
                        (convert(box), [convert(t) for t in texts])
                        for box, texts in graphics[index].forms
                    ]
            except Exception as exc:
                raise _open_error(exc) from exc
            words = [w for w in words if str(w.get("text", "")).strip()]

            if not words:
                # No text at all: `none`, whatever is drawn — alto-postprocess #31's rule
                # (`classify_text_layer`, fewer than 3 characters), and the #10 plan's G1. A
                # page that draws nothing a parser can see is flagged too: its image may sit
                # where no parser looks, and re-acquiring it costs one OCR call while missing a
                # scanned one loses its text. The reason tells them apart. Only a page whose
                # rendering shows nothing at all becomes `blank` afterwards (`_mark_blank`, D29).
                current.text_layer = TEXT_LAYER_NONE
                staged.append((current, []))
                strokes.append(_strokes(page, [], keep_vectors, page_clips, clip_stats, page_fills))
                forms.append(page_forms)
                placements.append(page_placed)
                identities.append(page_data)
                page.close()
                continue
            n_text, n_invisible = counts[index]
            if census_errors[index]:
                # Whether this text layer is a prior OCR run is unknown: the page goes to the ATR
                # with its words kept (D13), its reason naming the census (`digital_to_json`).
                current.text_layer = TEXT_LAYER_NONE
                current.census_error = census_errors[index]
            elif n_text and n_invisible / n_text >= OCR_LAYER_MIN_RATIO:
                current.text_layer = TEXT_LAYER_OCR
            else:
                current.text_layer = TEXT_LAYER_DIGITAL

            table_units, words = _extract_tables(page, words, label, table_counter)
            strokes.append(
                _strokes(page, table_units, keep_vectors, page_clips, clip_stats, page_fills)
            )
            forms.append(page_forms)
            placements.append(page_placed)
            identities.append(page_data)
            flat = [w for w in words if not w.get("vertical")]
            rows = _label_values([_segments(line) for line in _cluster_lines(flat)])
            segments = [seg for row in rows for seg in row]
            unruled, segments = _unruled_tables(segments, label, table_counter)
            units = table_units + unruled + segments
            # A vertical run is a line of its own: clustered by `top` it would join whatever
            # horizontal line its first character happens to sit beside.
            units += [
                _Unit(
                    x0=float(w["x0"]),
                    top=float(w["top"]),
                    x1=float(w["x1"]),
                    bottom=float(w["bottom"]),
                    words=[w],
                )
                for w in words
                if w.get("vertical")
            ]
            staged.append((current, units))
            # pdfplumber keeps a page's layout and character dicts until the page is closed, and
            # the words no longer point at them: a 500-page report no longer holds every page.
            page.close()
    document.overprinted_glyphs = overprinted[0]

    _mark_furniture(staged)
    _mark_furniture_only(path, staged)
    _mark_blank(path, staged)
    if not keep_vectors:
        _pictures(document, staged, strokes, forms, clip_stats, placements, identities)

    for page, units in staged:
        headers = sorted(
            (u for u in units if u.region == REGION_HEADER), key=lambda u: (u.top, u.x0)
        )
        footers = sorted(
            (u for u in units if u.region == REGION_FOOTER), key=lambda u: (u.top, u.x0)
        )
        # The text of a picture is read apart (#5, 12-09): it moves no column, paragraph or heading
        # of the page's own text, and it is read picture by picture, top to bottom, left to right.
        body = [u for u in units if u.region is None and u.picture is None]
        ordered = _reading_order(body, _gutters(body))
        on_pictures = sorted(
            (u for u in units if u.region is None and u.picture is not None),
            key=lambda u: (u.picture, u.top, u.x0),
        )
        for region, group in (
            (REGION_HEADER, headers),
            (None, ordered),
            (REGION_FIGURE, on_pictures),
            (REGION_FOOTER, footers),
        ):
            for unit in group:
                if unit.table is not None:
                    grid, lines = unit.table
                    for line in lines:
                        line.column = unit.column
                    page.lines.extend(lines)
                    page.tables.append(grid)
                    continue
                line = _line_from_words(unit.words, page.page)
                line.region = region
                line.column = unit.column if region is None else 0
                if region == REGION_FIGURE:
                    line.picture = unit.picture
                    line.group_id = f"{FIGURE_GROUP_PREFIX}{page.page_index}-{unit.picture}"
                page.lines.append(line)
        document.pages.append(page)

    _assign_headings(document)
    renumber_lines(document)
    return document
