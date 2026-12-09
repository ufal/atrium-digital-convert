"""
api_util/digital_graphics.py — the pictures a born-digital PDF page shows, and the text inside them
(atrium-digital-convert#5: Dana's review of the AMČR samples, 12-08).

The light engine used to make every raster image of at least 24 pt its own picture (a `figure`
block), and to see no vector drawing at all. On the AMČR reports that gave:

* **one picture as many.** A photo or a plan saved as tiles (5-47 images side by side on one page)
  came out as that many figures; a plan drawn as vectors came out as none.
* **pictures that are not there.** A background under a page's text, a scan under its OCR layer and
  a corner logo each counted as a picture.
* **a plan's labels as text.** Every label of a plan (room numbers, dimensions, axis ticks) was a
  line of the page's text, between its real paragraphs (1,783 lines on one plan page).

So a PDF page's pictures are now found in four steps (`page_candidates`, `keep_pictures`):

1. **Members.** The page's raster images, and the strokes of its vector drawings
   (`drawing_members`): curves, diagonal lines and filled shapes. A rule is not a stroke: an
   axis-aligned line, an unfilled rectangle (a border, a frame, a table's cell), a white fill, a
   thin path across most of the page, a path on a ruled table or one covering most of the page.
   An unfilled rectangle over at least `SHEET_MIN_SHARE` of the page is kept aside as a possible
   drawing sheet's frame.
2. **Groups.** A **drawing sheet** comes first: a frame holding at least `SHEET_MIN_STROKES` curves
   and diagonal lines (a plan, its sections and its title block, drawn apart inside one frame, as on
   CTX202100048 pp. 52-53) is one picture with everything inside the frame, the frame its box. The
   other members that overlap or lie within the merge gap of each other (`FIGURE_MERGE_GAP_PT`, 10 pt
   by default) are one picture, on every page: its box is the union of their boxes, clipped to the
   page (`group_members`). An image
   covering more than `FIGURE_MAX_PAGE_SHARE` of the page on its own stays alone (a background must
   not swallow the photo on it). Strokes alone are a drawing only when there are at least
   `DRAWING_MIN_MEMBERS` of them and one is a curve or a diagonal line: one rounded box, one
   underline, or shaded cells and panels are not drawings. A group at least
   `PICTURE_MAX_TEXT_SHARE` covered by text is that text's background (a watermark, a text box), not
   a picture.
3. **Repeats.** A group at the same place on several pages covering less than
   `digital_ir.FURNITURE_GRAPHIC_MAX_SHARE` of its page is furniture (a logo in the running header):
   the rule images had, now applied to the merged picture.
4. **Size.** A group narrower or lower than `digital_ir.GRAPHIC_MIN_SIDE` is no picture (an icon, a
   bullet); one covering less than `FIGURE_MIN_PAGE_SHARE` of the page is a corner logo, and one
   covering more than `FIGURE_MAX_PAGE_SHARE` a background or a full-page scan (whose page the
   text-layer census still judges). Both shares and the merge gap are settings (`tool_limits.py`).
   Size is judged after
   grouping: a picture cut into small tiles stays one picture, a logo is dropped whatever it is made of.

**Text inside a picture** (`keeps_figure_text`, applied by `digital_pdf`): a line whose centre lies
in a picture is written only when it is long (`FIGURE_TEXT_MIN_CHARS`) and reads as words: tokens of
at least `FIGURE_WORD_MIN_LETTERS` letters with a vowel make at least `FIGURE_TEXT_MIN_WORD_SHARE`
of its characters. Labels, dimensions, axis ticks and codes ("A1", "15,30", "+0,000", "S-2") drop
out; titles, legends and captions stay. On a **figure-only page** (`figure_only`: its pictures cover
at least `FIGURE_ONLY_MIN_SHARE` of it and hold at least `FIGURE_ONLY_MIN_TEXT_SHARE` of its
characters) the `FIGURE_TEXT_KEEP_LONGEST` longest lines inside pictures are kept anyway: a plan's
title block.

Boxes are pdfplumber's `[x0, top, x1, bottom]` in points, in the reader's frame. No optional
dependency is imported here: the page objects come from `digital_pdf`.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, List, Optional, Sequence, Tuple

from api_util.digital_ir import (
    FURNITURE_GRAPHIC_MAX_SHARE,
    GRAPHIC_MIN_SIDE,
    PICTURE_DRAWING,
    PICTURE_IMAGE,
    RULE_MAX_THICKNESS,
    RULE_MIN_SHARE,
    PagePicture,
)

#: The default of `FIGURE_MERGE_GAP_PT` (tool_limits.py): members closer than this (pt) are one
#: picture. Tiles of one photo touch or nearly touch; two photos on one page are set further apart.
PICTURE_GAP = 10.0
#: A drawing sheet (step 2 of the module docstring): an unfilled rectangle over at least this share
#: of the page, holding at least this many curves and diagonal lines.
SHEET_MIN_SHARE = 0.3
SHEET_MIN_STROKES = 50
#: Strokes alone make a drawing only when there are at least this many of them.
DRAWING_MIN_MEMBERS = 3
#: A group whose box is at least this share text is the text's background, not a picture.
PICTURE_MAX_TEXT_SHARE = 0.25
#: A single path covering this share of the page is a background, not a stroke.
BACKGROUND_PATH_SHARE = 0.9
#: A line is diagonal when it runs more than this (pt) both ways; otherwise it is a rule.
AXIS_TOLERANCE = 1.0
#: How far (pt) a ruled table's box is widened when strokes on it are left out.
TABLE_MARGIN = 2.0
#: The defaults of `FIGURE_MIN_PAGE_SHARE` and `FIGURE_MAX_PAGE_SHARE` (tool_limits.py).
FIGURE_MIN_PAGE_SHARE = 0.03
FIGURE_MAX_PAGE_SHARE = 0.90

#: Text inside a picture: what a kept line needs, and what a figure-only page keeps anyway.
FIGURE_TEXT_MIN_CHARS = 20
FIGURE_TEXT_MIN_WORD_SHARE = 0.5
FIGURE_WORD_MIN_LETTERS = 3
FIGURE_ONLY_MIN_SHARE = 0.5
FIGURE_ONLY_MIN_TEXT_SHARE = 0.8
FIGURE_TEXT_KEEP_LONGEST = 3

#: What a picture is made of: the `source:<kind>` flag of its `figure` block.
SOURCE_RASTER = "raster"
SOURCE_VECTOR = "vector"
SOURCE_MIXED = "mixed"

#: Member kinds: a raster image, and the three strokes of a vector drawing.
KIND_IMAGE = "image"
KIND_CURVE = "curve"
KIND_LINE = "line"
KIND_FILL = "fill"
#: Not a stroke: an unfilled rectangle large enough to be a drawing sheet's frame.
KIND_FRAME = "frame"

#: A member: `(x0, top, x1, bottom, kind)`.
Member = Tuple[float, float, float, float, str]

_WORD = re.compile(r"[^\W\d_]+")
_VOWELS = frozenset("aeiouyáéěíóúůýäëïöüàâèêìîòôùûåæøœ")


def figure_min_page_share() -> float:
    """The effective `FIGURE_MIN_PAGE_SHARE` (the setting, else the module default)."""
    try:
        import tool_limits  # noqa: PLC0415  (repo root)
    except ImportError:  # pragma: no cover - the repo root is on sys.path when the CLI runs
        return FIGURE_MIN_PAGE_SHARE
    return float(tool_limits.FIGURE_MIN_PAGE_SHARE.get())


def figure_max_page_share() -> float:
    """The effective `FIGURE_MAX_PAGE_SHARE` (the setting, else the module default)."""
    try:
        import tool_limits  # noqa: PLC0415  (repo root)
    except ImportError:  # pragma: no cover - the repo root is on sys.path when the CLI runs
        return FIGURE_MAX_PAGE_SHARE
    return float(tool_limits.FIGURE_MAX_PAGE_SHARE.get())


def figure_merge_gap() -> float:
    """The effective `FIGURE_MERGE_GAP_PT` (the setting, else the module default)."""
    try:
        import tool_limits  # noqa: PLC0415  (repo root)
    except ImportError:  # pragma: no cover - the repo root is on sys.path when the CLI runs
        return PICTURE_GAP
    return float(tool_limits.FIGURE_MERGE_GAP_PT.get())


def rule(min_share: Optional[float] = None, max_share: Optional[float] = None) -> Dict[str, Any]:
    """The picture rule as the paradata record it (`parameters.pictures`)."""
    return {
        "gap_pt": figure_merge_gap(),
        "sheet_min_share": SHEET_MIN_SHARE,
        "sheet_min_strokes": SHEET_MIN_STROKES,
        "min_side_pt": GRAPHIC_MIN_SIDE,
        "min_page_share": figure_min_page_share() if min_share is None else min_share,
        "max_page_share": figure_max_page_share() if max_share is None else max_share,
        "drawing_min_members": DRAWING_MIN_MEMBERS,
        "max_text_share": PICTURE_MAX_TEXT_SHARE,
        "repeated_max_share": FURNITURE_GRAPHIC_MAX_SHARE,
    }


def text_rule() -> Dict[str, Any]:
    """The rule for text inside pictures as the paradata record it (`parameters.figure_text`)."""
    return {
        "min_chars": FIGURE_TEXT_MIN_CHARS,
        "min_word_share": FIGURE_TEXT_MIN_WORD_SHARE,
        "word_min_letters": FIGURE_WORD_MIN_LETTERS,
        "figure_only_min_share": FIGURE_ONLY_MIN_SHARE,
        "figure_only_min_text_share": FIGURE_ONLY_MIN_TEXT_SHARE,
        "keep_longest": FIGURE_TEXT_KEEP_LONGEST,
    }


# ── members ────────────────────────────────────────────────────────────────────


def _white(color: Any) -> bool:
    """Whether a fill colour is white (an eraser, a page-coloured box): gray, RGB or CMYK."""
    if isinstance(color, (int, float)):
        color = (color,)
    if not isinstance(color, (tuple, list)) or not color:
        return False
    try:
        values = [float(v) for v in color]
    except (TypeError, ValueError):
        return False
    if len(values) == 4:
        return all(v <= 0.05 for v in values)
    return all(v >= 0.95 for v in values)


def _box(obj: Dict[str, Any]) -> Tuple[float, float, float, float]:
    return float(obj["x0"]), float(obj["top"]), float(obj["x1"]), float(obj["bottom"])


def drawing_members(page: Any, tables: Sequence[Sequence[float]] = ()) -> List[Member]:
    """The strokes of a pdfplumber page's vector drawings: its curves, diagonal lines and filled
    non-white rectangles, without rules (see the module docstring); and its large unfilled
    rectangles, as `KIND_FRAME`, the frames a drawing sheet may have. `tables` are the boxes of the
    page's ruled tables: their borders and shaded cells are the table's, not a drawing's."""
    width, height = float(page.width or 0.0), float(page.height or 0.0)
    area = width * height
    areas = [
        (
            float(t[0]) - TABLE_MARGIN,
            float(t[1]) - TABLE_MARGIN,
            float(t[2]) + TABLE_MARGIN,
            float(t[3]) + TABLE_MARGIN,
        )
        for t in tables
    ]

    def background(b: Tuple[float, float, float, float]) -> bool:
        return bool(area) and (b[2] - b[0]) * (b[3] - b[1]) >= BACKGROUND_PATH_SHARE * area

    def on_table(b: Tuple[float, float, float, float]) -> bool:
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        return any(a[0] <= cx <= a[2] and a[1] <= cy <= a[3] for a in areas)

    def long_rule(b: Tuple[float, float, float, float]) -> bool:
        w, h = b[2] - b[0], b[3] - b[1]
        return min(w, h) < RULE_MAX_THICKNESS and (
            (width and w >= RULE_MIN_SHARE * width) or (height and h >= RULE_MIN_SHARE * height)
        )

    out: List[Member] = []
    for obj in page.curves:
        b = _box(obj)
        if background(b) or on_table(b) or long_rule(b):
            continue
        if obj.get("fill") and not obj.get("stroke") and _white(obj.get("non_stroking_color")):
            continue
        out.append((*b, KIND_CURVE))
    for obj in page.lines:
        b = _box(obj)
        if b[2] - b[0] <= AXIS_TOLERANCE or b[3] - b[1] <= AXIS_TOLERANCE:
            continue  # horizontal or vertical: a rule
        if background(b) or on_table(b):
            continue
        out.append((*b, KIND_LINE))
    for obj in page.rects:
        if not obj.get("fill") or _white(obj.get("non_stroking_color")):
            # a border, a frame, a cell: a rule; or a white eraser. A large one may be a drawing
            # sheet's frame (`page_candidates`).
            b = _box(obj)
            if area and not obj.get("fill") and _area(b) >= SHEET_MIN_SHARE * area:
                out.append((*b, KIND_FRAME))
            continue
        b = _box(obj)
        if background(b) or on_table(b) or long_rule(b):
            continue
        out.append((*b, KIND_FILL))
    return out


# ── groups ─────────────────────────────────────────────────────────────────────


def group_members(boxes: Sequence[Sequence[float]], gap: float = PICTURE_GAP) -> List[List[int]]:
    """The boxes that overlap or lie within `gap` of each other, transitively, as groups of their
    indices: union-find over a grid, so a plan of thousands of strokes is not compared pairwise.
    Groups come in the order of their first box."""
    parent = list(range(len(boxes)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    cell = 32.0
    grid: Dict[Tuple[int, int], List[int]] = {}
    for i, box in enumerate(boxes):
        x0, top, x1, bottom = (float(v) for v in box[:4])
        for gx in range(int((x0 - gap) // cell), int((x1 + gap) // cell) + 1):
            for gy in range(int((top - gap) // cell), int((bottom + gap) // cell) + 1):
                bucket = grid.setdefault((gx, gy), [])
                for j in bucket:
                    b = boxes[j]
                    if (
                        x0 - gap <= float(b[2])
                        and float(b[0]) - gap <= x1
                        and top - gap <= float(b[3])
                        and float(b[1]) - gap <= bottom
                    ):
                        parent[find(i)] = find(j)
                bucket.append(i)
    groups: Dict[int, List[int]] = {}
    for i in range(len(boxes)):
        groups.setdefault(find(i), []).append(i)
    return sorted(groups.values(), key=lambda members: members[0])


def _union(boxes: Sequence[Sequence[float]]) -> List[float]:
    return [
        min(float(b[0]) for b in boxes),
        min(float(b[1]) for b in boxes),
        max(float(b[2]) for b in boxes),
        max(float(b[3]) for b in boxes),
    ]


def _clip(box: Sequence[float], width: float, height: float) -> Optional[List[float]]:
    if not width or not height:
        return [round(float(v), 2) for v in box]
    x0, top = max(0.0, float(box[0])), max(0.0, float(box[1]))
    x1, bottom = min(width, float(box[2])), min(height, float(box[3]))
    if x1 <= x0 or bottom <= top:
        return None
    return [round(x0, 2), round(top, 2), round(x1, 2), round(bottom, 2)]


def _area(box: Sequence[float]) -> float:
    return max(0.0, float(box[2]) - float(box[0])) * max(0.0, float(box[3]) - float(box[1]))


def text_share(box: Sequence[float], text_boxes: Sequence[Sequence[float]]) -> float:
    """The share of `box` its text covers: the words whose centre lies in it, clipped to it."""
    area = _area(box)
    if not area:
        return 0.0
    covered = 0.0
    for t in text_boxes:
        cx, cy = (float(t[0]) + float(t[2])) / 2, (float(t[1]) + float(t[3])) / 2
        if box[0] <= cx <= box[2] and box[1] <= cy <= box[3]:
            covered += _area(
                (max(box[0], t[0]), max(box[1], t[1]), min(box[2], t[2]), min(box[3], t[3]))
            )
    return covered / area


class Candidate:
    """A group of members that may be a picture: its box (clipped to the page), how many raster
    images and strokes it holds, and the share of its box the page's text covers."""

    __slots__ = ("bbox", "images", "strokes", "text_share")

    def __init__(
        self, bbox: List[float], images: int, strokes: int, text_share: float = 0.0
    ) -> None:
        self.bbox = bbox
        self.images = images
        self.strokes = strokes
        self.text_share = text_share

    @property
    def source(self) -> str:
        if self.images and self.strokes:
            return SOURCE_MIXED
        return SOURCE_RASTER if self.images else SOURCE_VECTOR


def page_candidates(
    width: float,
    height: float,
    rasters: Sequence[Sequence[float]],
    strokes: Sequence[Member],
    text_boxes: Sequence[Sequence[float]] = (),
    max_share: Optional[float] = None,
    gap: Optional[float] = None,
) -> List[Candidate]:
    """One page's groups that may be pictures (steps 1-2 of the module docstring), each with the
    share of its box `text_boxes` (the page's words) cover, which `keep_pictures` judges.

    A drawing sheet first: a frame (`KIND_FRAME`) holding at least `SHEET_MIN_STROKES` curves and
    diagonal lines takes every member inside it, the larger frame first. An image covering more than
    `max_share` of the page on its own (a background, a full-page scan) is a candidate alone: grouped,
    it would take every picture drawn on it down with it. The rest is grouped within `gap`
    (`FIGURE_MERGE_GAP_PT`). Strokes alone are a drawing only when there are at least
    `DRAWING_MIN_MEMBERS` of them and one is a curve or a diagonal line (filled boxes alone are shaded
    cells or panels). Icons narrower or lower than `GRAPHIC_MIN_SIDE` are left out."""
    max_share = figure_max_page_share() if max_share is None else float(max_share)
    gap = figure_merge_gap() if gap is None else float(gap)
    area = width * height
    alone: List[Member] = []
    members: List[Member] = []
    for r in rasters:
        member = (float(r[0]), float(r[1]), float(r[2]), float(r[3]), KIND_IMAGE)
        (alone if area > 0 and _area(member) > max_share * area else members).append(member)
    frames = sorted((tuple(m) for m in strokes if m[4] == KIND_FRAME), key=_area, reverse=True)
    members.extend(tuple(m) for m in strokes if m[4] != KIND_FRAME)  # type: ignore[misc]
    groups: List[List[Member]] = []
    for frame in frames:
        inside = [m for m in members if _centre_in(m, frame)]
        if sum(1 for m in inside if m[4] in (KIND_CURVE, KIND_LINE)) >= SHEET_MIN_STROKES:
            groups.append([frame, *inside])  # type: ignore[list-item]
            taken = {id(m) for m in inside}
            members = [m for m in members if id(m) not in taken]
    groups += [[members[i] for i in group] for group in group_members(members, gap)]
    groups += [[member] for member in alone]
    out: List[Candidate] = []
    for group in groups:
        images = sum(1 for m in group if m[4] == KIND_IMAGE)
        n_strokes = sum(1 for m in group if m[4] not in (KIND_IMAGE, KIND_FRAME))
        if not images and (
            n_strokes < DRAWING_MIN_MEMBERS
            or not any(m[4] in (KIND_CURVE, KIND_LINE) for m in group)
        ):
            continue
        bbox = _clip(_union(group), width, height)
        if bbox is None:
            continue
        if bbox[2] - bbox[0] < GRAPHIC_MIN_SIDE or bbox[3] - bbox[1] < GRAPHIC_MIN_SIDE:
            continue
        out.append(
            Candidate(bbox, images, n_strokes, text_share(bbox, text_boxes) if text_boxes else 0.0)
        )
    return out


def _centre_in(box: Sequence[float], frame: Sequence[float]) -> bool:
    cx, cy = (float(box[0]) + float(box[2])) / 2, (float(box[1]) + float(box[3])) / 2
    return float(frame[0]) <= cx <= float(frame[2]) and float(frame[1]) <= cy <= float(frame[3])


def keep_pictures(
    pages: Sequence[Tuple[float, float, List[Candidate]]],
    min_share: Optional[float] = None,
    max_share: Optional[float] = None,
    stats: Optional[Counter] = None,
) -> List[List[PagePicture]]:
    """Each page's pictures from its candidates (steps 2-4 of the module docstring): repeated
    furniture, groups outside the size shares and text backgrounds left out, the rest in reading
    order (top, then x0). `pages` are `(width, height, candidates)`. `stats` counts `pictures`,
    `images_merged` (raster images that joined another's picture), `dropped_repeated`,
    `dropped_small`, `dropped_background` and `dropped_under_text`."""
    min_share = figure_min_page_share() if min_share is None else float(min_share)
    max_share = figure_max_page_share() if max_share is None else float(max_share)
    stats = Counter() if stats is None else stats

    def place(box: Sequence[float]) -> Tuple[int, ...]:
        return tuple(int(round(float(v) / 4.0)) for v in box)

    pages_at: Counter = Counter()
    for width, height, candidates in pages:
        area = width * height
        for key in {
            place(c.bbox)
            for c in candidates
            if area <= 0 or _area(c.bbox) < FURNITURE_GRAPHIC_MAX_SHARE * area
        }:
            pages_at[key] += 1
    repeated = {key for key, n in pages_at.items() if n > 1}

    out: List[List[PagePicture]] = []
    for width, height, candidates in pages:
        area = width * height
        kept: List[PagePicture] = []
        for c in candidates:
            share = _area(c.bbox) / area if area > 0 else 0.0
            if place(c.bbox) in repeated and (area <= 0 or share < FURNITURE_GRAPHIC_MAX_SHARE):
                stats["dropped_repeated"] += 1
                continue
            if area > 0 and share < min_share:
                stats["dropped_small"] += 1
                continue
            if area > 0 and share > max_share:
                stats["dropped_background"] += 1
                continue
            if c.text_share >= PICTURE_MAX_TEXT_SHARE:
                stats["dropped_under_text"] += 1
                continue
            kept.append(
                PagePicture(
                    PICTURE_IMAGE if c.images else PICTURE_DRAWING,
                    list(c.bbox),
                    images=c.images,
                    source=c.source,
                )
            )
            stats["pictures"] += 1
            stats["images_merged"] += max(0, c.images - 1)
        kept.sort(key=lambda p: (float(p.bbox[1]), float(p.bbox[0])) if p.bbox else (0.0, 0.0))
        out.append(kept)
    return out


# ── text inside pictures ───────────────────────────────────────────────────────


def reads_as_words(text: str) -> bool:
    """Whether at least `FIGURE_TEXT_MIN_WORD_SHARE` of the text's non-space characters are in
    words: runs of at least `FIGURE_WORD_MIN_LETTERS` letters holding a vowel. "Obývací pokoj 25,3
    m²" does; "A1 B2 C3", "+0,000 -1,250" and "XJ3 QW7" do not."""
    chars = sum(1 for ch in text if not ch.isspace())
    if not chars:
        return False
    in_words = sum(
        len(token)
        for token in _WORD.findall(text)
        if len(token) >= FIGURE_WORD_MIN_LETTERS and any(ch.casefold() in _VOWELS for ch in token)
    )
    return in_words >= FIGURE_TEXT_MIN_WORD_SHARE * chars


def keeps_figure_text(text: str) -> bool:
    """Whether a line inside a picture is written: long (`FIGURE_TEXT_MIN_CHARS`) and words
    (`reads_as_words`), not a label, a dimension or a code."""
    text = text.strip()
    return len(text) >= FIGURE_TEXT_MIN_CHARS and reads_as_words(text)


def figure_only(
    width: float, height: float, pictures: Sequence[PagePicture], inside_chars: int, all_chars: int
) -> bool:
    """Whether a page is a figure-only page: its pictures cover at least `FIGURE_ONLY_MIN_SHARE`
    of it and hold at least `FIGURE_ONLY_MIN_TEXT_SHARE` of its body characters."""
    area = width * height
    if area <= 0 or all_chars <= 0:
        return False
    covered = min(area, sum(_area(p.bbox) for p in pictures if p.bbox))
    return (
        covered >= FIGURE_ONLY_MIN_SHARE * area
        and inside_chars >= FIGURE_ONLY_MIN_TEXT_SHARE * all_chars
    )


def holder(box: Sequence[float], pictures: Sequence[PagePicture]) -> Optional[int]:
    """The index of the picture whose box holds `box`'s centre, else None."""
    cx, cy = (float(box[0]) + float(box[2])) / 2, (float(box[1]) + float(box[3])) / 2
    for index, picture in enumerate(pictures):
        b = picture.bbox
        if b and b[0] <= cx <= b[2] and b[1] <= cy <= b[3]:
            return index
    return None


__all__ = [
    "DRAWING_MIN_MEMBERS",
    "FIGURE_MAX_PAGE_SHARE",
    "FIGURE_MIN_PAGE_SHARE",
    "FIGURE_ONLY_MIN_SHARE",
    "FIGURE_ONLY_MIN_TEXT_SHARE",
    "FIGURE_TEXT_KEEP_LONGEST",
    "FIGURE_TEXT_MIN_CHARS",
    "FIGURE_TEXT_MIN_WORD_SHARE",
    "FIGURE_WORD_MIN_LETTERS",
    "PICTURE_GAP",
    "PICTURE_MAX_TEXT_SHARE",
    "SOURCE_MIXED",
    "SOURCE_RASTER",
    "SOURCE_VECTOR",
    "SHEET_MIN_SHARE",
    "SHEET_MIN_STROKES",
    "Candidate",
    "drawing_members",
    "figure_max_page_share",
    "figure_merge_gap",
    "figure_min_page_share",
    "figure_only",
    "group_members",
    "holder",
    "keep_pictures",
    "keeps_figure_text",
    "page_candidates",
    "reads_as_words",
    "rule",
    "text_rule",
    "text_share",
]
