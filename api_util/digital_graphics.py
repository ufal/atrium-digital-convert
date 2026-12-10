"""
api_util/digital_graphics.py — the pictures a born-digital PDF page shows, their parts, and the text
that is part of them (atrium-digital-convert#5: Dana's review of the AMČR samples, 12-08; motyc's
note of 12-09).

The light engine used to make every raster image of at least 24 pt its own picture (a `figure`
block), and to see no vector drawing at all. On the AMČR reports that gave:

* **one picture as many.** A photo or a plan saved as tiles (5-47 images side by side on one page)
  came out as that many figures; a plan drawn as vectors came out as none.
* **pictures that are not there.** A background under a page's text, a scan under its OCR layer and
  a corner logo each counted as a picture.
* **a plan's labels as text.** Every label of a plan (room numbers, dimensions, axis ticks) was a
  line of the page's text, between its real paragraphs (1,783 lines on one plan page).

So a PDF page's pictures are now found in four steps (`page_candidates`, `keep_pictures`):

1. **Members.** The page's raster images, each where the page shows it (its placement cut by its
   clipping path, `digital_pdf`), and the strokes of its vector drawings (`drawing_members`): curves,
   diagonal lines and filled shapes. A rule is not a stroke: an axis-aligned line, a filled
   rectangle thinner than `RULE_MAX_THICKNESS` (a line drawn as a rectangle: table grids and photo
   borders are drawn so), an unfilled rectangle (a border, a frame, a table's cell), a white fill, a
   thin path across most of the page, a path on a ruled table or one covering most of the page. An
   unfilled rectangle over at least `SHEET_MIN_SHARE` of the page is kept aside as a possible drawing
   sheet's frame, and every visible unfilled rectangle as a possible drawn frame (`KIND_OUTLINE`).
   An image whose box its text covers at least `PICTURE_MAX_TEXT_SHARE` of is that text's background
   (a table row, a text box), not a member. An image of one colour (a stencil mask, or an image
   without a mask whose pixels are all alike) draws a filled rectangle, and is one: a fill
   (`fill_members`, 12-10), not a raster.
2. **Groups.** A **drawing sheet** comes first: a frame holding at least `SHEET_MIN_STROKES` curves
   and diagonal lines (a plan, its sections and its title block, drawn apart inside one frame, as on
   CTX202100048 pp. 52-53) is one picture with everything inside the frame, the frame its box. The
   other members that overlap or lie within the merge gap of each other (`FIGURE_MERGE_GAP_PT`, 10 pt
   by default) are one picture, on every page: its box is the union of their boxes, clipped to the
   page (`group_members`). Two raster images join only when they touch (`IMAGE_TOUCH_PT`, 12-10):
   the tiles of one photo touch, the photos of a plate are set 2-10 pt apart (124 pictures of 7
   reports had merged such photos). An image covering more than `FIGURE_MAX_PAGE_SHARE` of the page on its own
   stays alone (a background must not swallow the photo on it). Strokes alone are a drawing only when
   there are at least `DRAWING_MIN_MEMBERS` of them and one is a curve or a diagonal line: one
   rounded box, one underline, or shaded cells and panels are not drawings. A group at least
   `PICTURE_MAX_TEXT_SHARE` covered by text is that text's background (a watermark, a text box), not
   a picture.
3. **Repeats.** The same thing at the same place on several pages, covering less than
   `digital_ir.FURNITURE_GRAPHIC_MAX_SHARE` of its page, is furniture (a logo in the running header):
   the same image data and the same strokes (`Candidate.content`), placed where they are on the other
   page (before their clipping paths cut them, `Candidate.placed`). Different photos at one place of
   a page template (a photo plate, page after page) are a picture each; so are two photos shown
   through one frame. An image whose data could not be read is no repeat of any other.
4. **Size.** A group narrower or lower than `digital_ir.GRAPHIC_MIN_SIDE` is no picture (an icon, a
   bullet); a drawing covering less than `FIGURE_MIN_PAGE_SHARE` of the page is a corner logo, and
   so is a picture holding an image that covers less than `FIGURE_MIN_IMAGE_SHARE` (12-10: a photo
   of a plate of small photos is a picture; a repeated logo is dropped by step 3 whatever its size);
   one covering more than `FIGURE_MAX_PAGE_SHARE` is a background or a full-page scan (whose page
   the text-layer census still judges). The shares and the merge gap are settings (`tool_limits.py`).
   Size is judged after grouping: a picture cut into small tiles stays one picture, a logo is
   dropped whatever it is made of.

**A picture's parts** (`Candidate.areas`, `PagePicture.areas`), the places its text can lie on:
each of its images (where the page shows it); each of its drawings, the strokes within the merge
gap of each other boxed together; a drawing sheet's frame; and its **drawn frame** (`frame_pictures`):
the innermost visible unfilled rectangle around one of its parts, when that rectangle holds no
other picture, covers at most `FIGURE_MAX_PAGE_SHARE` of the page and is less than
`PICTURE_MAX_TEXT_SHARE` text (a chart's border, a map's frame; a plate framing several pictures
or a page border is none). The box of a merged picture is not a part: a caption between two
photos merged into one picture lies on neither.

**The text of a picture** (`holder`, applied by `digital_pdf`): a line whose centre lies on one of a
picture's parts, or that is a text object of an embedded drawing (a Form XObject that draws the
picture, `form_picture`), is part of the picture. It is kept, whatever it says: no length, word or
title rule decides, and the docproc writes it as its figure's text block. Everything else is the
page's text.

Boxes are pdfplumber's `[x0, top, x1, bottom]` in points, in the reader's frame. No optional
dependency is imported here: the page objects come from `digital_pdf`.
"""

from __future__ import annotations

import hashlib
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
#: Two raster images are one picture only when they lie within this (pt) of each other, or the merge
#: gap if smaller (#5, 12-10): tiles of one photo touch (CTX200802472 pp. 223-234), photos of a
#: plate are set 2-10 pt apart (3 photos 6.5 pt apart, page after page, on one report). A stroke
#: joins an image, or another stroke, within the merge gap.
IMAGE_TOUCH_PT = 1.0
#: A drawing sheet (step 2 of the module docstring): an unfilled rectangle over at least this share
#: of the page, holding at least this many curves and diagonal lines.
SHEET_MIN_SHARE = 0.3
SHEET_MIN_STROKES = 50
#: Strokes alone make a drawing only when there are at least this many of them.
DRAWING_MIN_MEMBERS = 3
#: A group, an image or a drawn frame whose box is at least this share text is the text's
#: background (or a text frame), not a picture.
PICTURE_MAX_TEXT_SHARE = 0.25
#: A single path covering this share of the page is a background, not a stroke.
BACKGROUND_PATH_SHARE = 0.9
#: A line is diagonal when it runs more than this (pt) both ways; otherwise it is a rule.
AXIS_TOLERANCE = 1.0
#: How far (pt) a ruled table's box is widened when strokes on it are left out; also how far a
#: drawn frame may sit inside a part's box and still be around it.
TABLE_MARGIN = 2.0
#: The defaults of `FIGURE_MIN_PAGE_SHARE`, `FIGURE_MIN_IMAGE_SHARE` and `FIGURE_MAX_PAGE_SHARE`
#: (tool_limits.py). A picture holding an image has the lower floor (#5, 12-10): the photo plates of
#: one report set 25 photos at 1-3 % of the page each, which the drawings' floor dropped.
FIGURE_MIN_PAGE_SHARE = 0.03
FIGURE_MIN_IMAGE_SHARE = 0.01
FIGURE_MAX_PAGE_SHARE = 0.90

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
#: Not a stroke: a visible unfilled rectangle, a possible drawn frame (`frame_pictures`).
KIND_OUTLINE = "outline"

#: The parts of a picture a line of its text can lie on (`PagePicture.areas`), and the embedded
#: drawing whose own text objects are its text; the paradata count a picture's lines by them.
PART_FORM = "form"
PART_IMAGE = "image"
PART_DRAWING = "drawing"
PART_SHEET = "sheet"
PART_FRAME = "frame"
PARTS: Tuple[str, ...] = (PART_FORM, PART_IMAGE, PART_DRAWING, PART_SHEET, PART_FRAME)

#: A member: `(x0, top, x1, bottom, kind)`, its box where the page shows it. A member its clipping
#: path cuts carries the box it is placed at, `(x0, top, x1, bottom)`, as a sixth item (`placed`).
Member = Tuple[Any, ...]
#: A part: `(kind, [x0, top, x1, bottom])`.
Part = Tuple[str, List[float]]


def figure_min_page_share() -> float:
    """The effective `FIGURE_MIN_PAGE_SHARE` (the setting, else the module default)."""
    try:
        import tool_limits  # noqa: PLC0415  (repo root)
    except ImportError:  # pragma: no cover - the repo root is on sys.path when the CLI runs
        return FIGURE_MIN_PAGE_SHARE
    return float(tool_limits.FIGURE_MIN_PAGE_SHARE.get())


def figure_min_image_share() -> float:
    """The effective `FIGURE_MIN_IMAGE_SHARE` (the setting, else the module default)."""
    try:
        import tool_limits  # noqa: PLC0415  (repo root)
    except ImportError:  # pragma: no cover - the repo root is on sys.path when the CLI runs
        return FIGURE_MIN_IMAGE_SHARE
    return float(tool_limits.FIGURE_MIN_IMAGE_SHARE.get())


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


def rule(
    min_share: Optional[float] = None,
    max_share: Optional[float] = None,
    min_image_share: Optional[float] = None,
) -> Dict[str, Any]:
    """The picture rule as the paradata record it (`parameters.pictures`)."""
    max_share = figure_max_page_share() if max_share is None else max_share
    return {
        "gap_pt": figure_merge_gap(),
        # #5, 12-10: two raster images join only when they touch.
        "image_gap_pt": min(IMAGE_TOUCH_PT, figure_merge_gap()),
        "sheet_min_share": SHEET_MIN_SHARE,
        "sheet_min_strokes": SHEET_MIN_STROKES,
        "min_side_pt": GRAPHIC_MIN_SIDE,
        "min_page_share": figure_min_page_share() if min_share is None else min_share,
        # #5, 12-10: the floor of a picture that holds an image.
        "min_image_share": (
            figure_min_image_share() if min_image_share is None else min_image_share
        ),
        "max_page_share": max_share,
        "drawing_min_members": DRAWING_MIN_MEMBERS,
        "max_text_share": PICTURE_MAX_TEXT_SHARE,
        "repeated_max_share": FURNITURE_GRAPHIC_MAX_SHARE,
        # #5, 12-10: what a repeat is, and an image of one colour.
        "repeated": "the same image data and strokes at the same place",
        "one_colour_image": "a filled shape, as a vector fill (a stencil mask or an unmasked image)",
        # #5, 12-09: what a part of a picture is.
        "clipped": True,
        "rule_max_thickness_pt": RULE_MAX_THICKNESS,
        "image_max_text_share": PICTURE_MAX_TEXT_SHARE,
        "frame": {
            "single_picture": True,
            "max_page_share": max_share,
            "max_text_share": PICTURE_MAX_TEXT_SHARE,
        },
    }


def text_rule() -> Dict[str, Any]:
    """The rule for the text of pictures as the paradata record it (`parameters.figure_text`):
    which parts a line can belong to, how, and where it is written. Nothing is left out."""
    return {
        "parts": list(PARTS),
        "position": "line centre on a part; an embedded drawing's own text objects",
        "written_as": "figure child block (.t0)",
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


def _table_areas(tables: Sequence[Sequence[float]]) -> List[Tuple[float, float, float, float]]:
    """The boxes of a page's ruled tables, widened by `TABLE_MARGIN`."""
    return [
        (
            float(t[0]) - TABLE_MARGIN,
            float(t[1]) - TABLE_MARGIN,
            float(t[2]) + TABLE_MARGIN,
            float(t[3]) + TABLE_MARGIN,
        )
        for t in tables
    ]


def _centre_on(areas: Sequence[Sequence[float]], b: Sequence[float]) -> bool:
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    return any(a[0] <= cx <= a[2] and a[1] <= cy <= a[3] for a in areas)


def fill_members(
    page: Any,
    fills: Sequence[Tuple[Sequence[float], Sequence[float], bool]],
    tables: Sequence[Sequence[float]] = (),
) -> List[Member]:
    """Images of one colour as the filled shapes they draw (#5, 12-10; `digital_pdf`): each fill is
    `(box, placed, white)`, its box where the page shows it and the box it is placed at. A vector
    fill's rules apply: a white one is nothing (an eraser), one thinner than `RULE_MAX_THICKNESS` a
    rule, one on a ruled table or over `BACKGROUND_PATH_SHARE` of the page none of a drawing's."""
    area = float(page.width or 0.0) * float(page.height or 0.0)
    areas = _table_areas(tables)
    out: List[Member] = []
    for box, at, white in fills:
        b = tuple(float(v) for v in box[:4])
        if white or min(b[2] - b[0], b[3] - b[1]) < RULE_MAX_THICKNESS:
            continue
        if (area and _area(b) >= BACKGROUND_PATH_SHARE * area) or _centre_on(areas, b):
            continue
        member: Member = (*b, KIND_FILL)
        placed_at = tuple(float(v) for v in at[:4])
        if placed_at != b:
            member = (*member, placed_at)
        out.append(member)
    return out


def drawing_members(page: Any, tables: Sequence[Sequence[float]] = ()) -> List[Member]:
    """The strokes of a pdfplumber page's vector drawings: its curves, diagonal lines and filled
    non-white rectangles at least `RULE_MAX_THICKNESS` thick, without rules (see the module
    docstring); its large unfilled rectangles, as `KIND_FRAME`, the frames a drawing sheet may have;
    and its visible unfilled rectangles, as `KIND_OUTLINE`, the frames a picture may be drawn in.
    `tables` are the boxes of the page's ruled tables: their borders and shaded cells are the
    table's, not a drawing's."""
    width, height = float(page.width or 0.0), float(page.height or 0.0)
    area = width * height
    areas = _table_areas(tables)

    def background(b: Tuple[float, float, float, float]) -> bool:
        return bool(area) and (b[2] - b[0]) * (b[3] - b[1]) >= BACKGROUND_PATH_SHARE * area

    def on_table(b: Tuple[float, float, float, float]) -> bool:
        return _centre_on(areas, b)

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
        b = _box(obj)
        if not obj.get("fill") or _white(obj.get("non_stroking_color")):
            # a border, a frame, a cell: a rule; or a white eraser. A large one may be a drawing
            # sheet's frame (`page_candidates`), a visible one a picture's drawn frame
            # (`frame_pictures`).
            if obj.get("fill"):
                continue
            if area and _area(b) >= SHEET_MIN_SHARE * area:
                out.append((*b, KIND_FRAME))
            if (
                obj.get("stroke", True)
                and not _white(obj.get("stroking_color"))
                and b[2] - b[0] >= GRAPHIC_MIN_SIDE
                and b[3] - b[1] >= GRAPHIC_MIN_SIDE
                and not on_table(b)
            ):
                out.append((*b, KIND_OUTLINE))
            continue
        if min(b[2] - b[0], b[3] - b[1]) < RULE_MAX_THICKNESS:
            continue  # a line drawn as a filled rectangle: a rule, however long (#5, 12-09)
        if background(b) or on_table(b):
            continue
        out.append((*b, KIND_FILL))
    return out


def outlines(strokes: Sequence[Member]) -> List[List[float]]:
    """The boxes of a page's possible drawn frames (`KIND_OUTLINE` members)."""
    return [
        [float(m[0]), float(m[1]), float(m[2]), float(m[3])]
        for m in strokes
        if m[4] == KIND_OUTLINE
    ]


# ── groups ─────────────────────────────────────────────────────────────────────


def group_members(
    boxes: Sequence[Sequence[Any]],
    gap: float = PICTURE_GAP,
    image_gap: Optional[float] = None,
) -> List[List[int]]:
    """The boxes that overlap or lie within `gap` of each other, transitively, as groups of their
    indices: union-find over a grid, so a plan of thousands of strokes is not compared pairwise.
    Two members of kind `KIND_IMAGE` (a fifth item) join within `image_gap` instead, when given (no
    further than `gap`). Groups come in the order of their first box."""
    parent = list(range(len(boxes)))
    near = gap if image_gap is None else min(float(image_gap), gap)

    def image(box: Sequence[Any]) -> bool:
        return len(box) > 4 and box[4] == KIND_IMAGE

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
                    g = near if image(box) and image(b) else gap
                    if (
                        x0 - g <= float(b[2])
                        and float(b[0]) - g <= x1
                        and top - g <= float(b[3])
                        and float(b[1]) - g <= bottom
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


def placed(member: Sequence[Any]) -> List[float]:
    """Where a member is placed: the box its clipping path cut (its sixth item), else its box."""
    box = member[5] if len(member) > 5 else member[:4]
    return [float(v) for v in box]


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
    images and strokes it holds, the share of its box the page's text covers, its parts (`areas`:
    `(PART_*, box)`), and what the repeat rule compares: where its members are placed (`placed`:
    before their clipping paths cut them; its box when none was cut) and what they are (`content`:
    a digest of its images' data and its strokes; None when an image's data is unknown, and then it
    is no repeat)."""

    __slots__ = ("areas", "bbox", "content", "images", "placed", "strokes", "text_share")

    def __init__(
        self,
        bbox: List[float],
        images: int,
        strokes: int,
        text_share: float = 0.0,
        areas: Optional[List[Part]] = None,
        placed: Optional[List[float]] = None,
        content: Optional[str] = None,
    ) -> None:
        self.bbox = bbox
        self.images = images
        self.strokes = strokes
        self.text_share = text_share
        self.areas = list(areas or [])
        self.placed = list(placed) if placed is not None else list(bbox)
        self.content = content

    @property
    def source(self) -> str:
        if self.images and self.strokes:
            return SOURCE_MIXED
        return SOURCE_RASTER if self.images else SOURCE_VECTOR


def _content(within: Sequence[Member], data: Dict[int, Optional[str]]) -> Optional[str]:
    """What a group is made of, for the repeat rule: the data of its images (`data`, by member) and
    its strokes and frame where they are drawn (to 0.1 pt). None when an image's data is unknown."""
    images: List[str] = []
    strokes: List[Tuple[Any, ...]] = []
    for member in within:
        if member[4] == KIND_IMAGE:
            digest = data.get(id(member))
            if digest is None:
                return None
            images.append(digest)
        else:
            strokes.append((member[4], *(round(v, 1) for v in placed(member))))
    return hashlib.sha1(repr((sorted(images), sorted(strokes))).encode("utf-8")).hexdigest()


def _parts(
    frame: Optional[Member], group: Sequence[Member], width: float, height: float, gap: float
) -> List[Part]:
    """A group's parts: a drawing sheet's frame; else each image's box and each drawing's box (its
    strokes within `gap` of each other, boxed together). Clipped to the page."""
    if frame is not None:
        boxes: List[Part] = [(PART_SHEET, list(frame[:4]))]
    else:
        boxes = [(PART_IMAGE, list(m[:4])) for m in group if m[4] == KIND_IMAGE]
        strokes = [m for m in group if m[4] in (KIND_CURVE, KIND_LINE, KIND_FILL)]
        for cluster in group_members(strokes, gap):
            boxes.append((PART_DRAWING, _union([strokes[i] for i in cluster])))
    out: List[Part] = []
    for kind, box in boxes:
        clipped = _clip(box, width, height)
        if clipped is not None:
            out.append((kind, clipped))
    return out


def page_candidates(
    width: float,
    height: float,
    rasters: Sequence[Sequence[float]],
    strokes: Sequence[Member],
    text_boxes: Sequence[Sequence[float]] = (),
    max_share: Optional[float] = None,
    gap: Optional[float] = None,
    stats: Optional[Counter] = None,
    placements: Optional[Sequence[Sequence[float]]] = None,
    identities: Optional[Sequence[Optional[str]]] = None,
) -> List[Candidate]:
    """One page's groups that may be pictures (steps 1-2 of the module docstring), each with the
    share of its box `text_boxes` (the page's words) cover, which `keep_pictures` judges, its parts,
    and what the repeat rule compares: where its members are placed (`placements`: one per raster,
    where it is placed before its clipping path cut it, by default where it is shown; a stroke's own
    sixth item) and what they are (`identities`: one per raster, a digest of its data; an image
    without one is no repeat of any other).

    An image its text covers `PICTURE_MAX_TEXT_SHARE` of is the text's background, not a member
    (`stats["images_text_background"]`). A drawing sheet first: a frame (`KIND_FRAME`) holding at
    least `SHEET_MIN_STROKES` curves and diagonal lines takes every member inside it, the larger frame
    first. An image covering more than `max_share` of the page on its own (a background, a full-page
    scan) is a candidate alone: grouped, it would take every picture drawn on it down with it. The
    rest is grouped within `gap` (`FIGURE_MERGE_GAP_PT`), two images within `IMAGE_TOUCH_PT` (they
    touch: a photo's tiles; a plate's photos stay apart). Strokes alone are a drawing only when there
    are at least `DRAWING_MIN_MEMBERS` of them and one is a curve or a diagonal line (filled boxes
    alone are shaded cells or panels). Icons narrower or lower than `GRAPHIC_MIN_SIDE` are left out.
    `KIND_OUTLINE` members are never grouped: they are frames for `frame_pictures`."""
    max_share = figure_max_page_share() if max_share is None else float(max_share)
    gap = figure_merge_gap() if gap is None else float(gap)
    stats = Counter() if stats is None else stats
    area = width * height
    alone: List[Member] = []
    members: List[Member] = []
    data: Dict[int, Optional[str]] = {}
    for i, r in enumerate(rasters):
        member: Member = (float(r[0]), float(r[1]), float(r[2]), float(r[3]), KIND_IMAGE)
        if placements is not None:
            at = tuple(float(v) for v in placements[i][:4])
            if at != member[:4]:
                member = (*member, at)
        data[id(member)] = identities[i] if identities is not None else None
        if area > 0 and _area(member) > max_share * area:
            alone.append(member)
        elif text_boxes and text_share(member, text_boxes) >= PICTURE_MAX_TEXT_SHARE:
            stats["images_text_background"] += 1
        else:
            members.append(member)
    frames = sorted((tuple(m) for m in strokes if m[4] == KIND_FRAME), key=_area, reverse=True)
    members.extend(tuple(m) for m in strokes if m[4] not in (KIND_FRAME, KIND_OUTLINE))  # type: ignore[misc]
    groups: List[Tuple[Optional[Member], List[Member]]] = []
    for frame in frames:
        inside = [m for m in members if _centre_in(m, frame)]
        if sum(1 for m in inside if m[4] in (KIND_CURVE, KIND_LINE)) >= SHEET_MIN_STROKES:
            groups.append((frame, inside))  # type: ignore[arg-type]
            taken = {id(m) for m in inside}
            members = [m for m in members if id(m) not in taken]
    groups += [
        (None, [members[i] for i in group])
        for group in group_members(members, gap, image_gap=IMAGE_TOUCH_PT)
    ]
    groups += [(None, [member]) for member in alone]
    out: List[Candidate] = []
    for frame, group in groups:
        images = sum(1 for m in group if m[4] == KIND_IMAGE)
        n_strokes = sum(1 for m in group if m[4] != KIND_IMAGE)
        if not images and (
            n_strokes < DRAWING_MIN_MEMBERS
            or not any(m[4] in (KIND_CURVE, KIND_LINE) for m in group)
        ):
            continue
        within = [frame, *group] if frame is not None else group
        bbox = _clip(_union(within), width, height)
        if bbox is None:
            continue
        if bbox[2] - bbox[0] < GRAPHIC_MIN_SIDE or bbox[3] - bbox[1] < GRAPHIC_MIN_SIDE:
            continue
        out.append(
            Candidate(
                bbox,
                images,
                n_strokes,
                text_share(bbox, text_boxes) if text_boxes else 0.0,
                _parts(frame, group, width, height, gap),
                _union([placed(m) for m in within]),
                _content(within, data),
            )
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
    min_image_share: Optional[float] = None,
) -> List[List[PagePicture]]:
    """Each page's pictures from its candidates (steps 2-4 of the module docstring): repeated
    furniture (the same content placed at the same place on another page: `Candidate.content`,
    `Candidate.placed`), groups outside the size shares and text backgrounds left out, the rest in
    reading order (top, then x0), each with its parts. `pages` are `(width, height, candidates)`.
    The floor is `min_image_share` for a group holding an image, `min_share` for a drawing alone.
    `stats`
    counts `pictures`, `images_merged` (raster images that joined another's picture),
    `dropped_repeated`, `dropped_small`, `dropped_background` and `dropped_under_text`."""
    min_share = figure_min_page_share() if min_share is None else float(min_share)
    min_image_share = (
        figure_min_image_share() if min_image_share is None else float(min_image_share)
    )
    max_share = figure_max_page_share() if max_share is None else float(max_share)
    stats = Counter() if stats is None else stats

    def key(c: Candidate) -> Optional[Tuple[Any, ...]]:
        if c.content is None:
            return None
        return (*(int(round(float(v) / 4.0)) for v in c.placed), c.content)

    pages_at: Counter = Counter()
    for width, height, candidates in pages:
        area = width * height
        for found in {
            key(c)
            for c in candidates
            if area <= 0 or _area(c.bbox) < FURNITURE_GRAPHIC_MAX_SHARE * area
        }:
            if found is not None:
                pages_at[found] += 1
    repeated = {found for found, n in pages_at.items() if n > 1}

    out: List[List[PagePicture]] = []
    for width, height, candidates in pages:
        area = width * height
        kept: List[PagePicture] = []
        for c in candidates:
            share = _area(c.bbox) / area if area > 0 else 0.0
            if key(c) in repeated and (area <= 0 or share < FURNITURE_GRAPHIC_MAX_SHARE):
                stats["dropped_repeated"] += 1
                continue
            if area > 0 and share < (min_image_share if c.images else min_share):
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
                    areas=[(kind, list(box)) for kind, box in c.areas],
                )
            )
            stats["pictures"] += 1
            stats["images_merged"] += max(0, c.images - 1)
        kept.sort(key=lambda p: (float(p.bbox[1]), float(p.bbox[0])) if p.bbox else (0.0, 0.0))
        out.append(kept)
    return out


# ── drawn frames ───────────────────────────────────────────────────────────────


def _around(outline: Sequence[float], part: Sequence[float]) -> bool:
    """Whether `outline` is drawn around `part`: it holds the part's box (to `TABLE_MARGIN`) and is
    not the part's own border (one of its sides lies further out than that)."""
    holds = (
        outline[0] - TABLE_MARGIN <= part[0]
        and outline[1] - TABLE_MARGIN <= part[1]
        and outline[2] + TABLE_MARGIN >= part[2]
        and outline[3] + TABLE_MARGIN >= part[3]
    )
    wider = (
        part[0] - outline[0] > TABLE_MARGIN
        or part[1] - outline[1] > TABLE_MARGIN
        or outline[2] - part[2] > TABLE_MARGIN
        or outline[3] - part[3] > TABLE_MARGIN
    )
    return holds and wider


def frame_pictures(
    width: float,
    height: float,
    pictures: List[PagePicture],
    frames: Sequence[Sequence[float]],
    text_boxes: Sequence[Sequence[float]] = (),
    max_share: Optional[float] = None,
    stats: Optional[Counter] = None,
) -> None:
    """Give each of a page's pictures its drawn frame, in place: the innermost of `frames` (the
    page's `outlines`) around one of its parts that holds no other picture's centre, covers at most
    `max_share` of the page and is less than `PICTURE_MAX_TEXT_SHARE` text. The frame becomes one of
    the picture's parts (`PART_FRAME`) and widens its box. `stats["frames"]` counts them."""
    max_share = figure_max_page_share() if max_share is None else float(max_share)
    stats = Counter() if stats is None else stats
    area = width * height
    for index, picture in enumerate(pictures):
        parts = [box for kind, box in picture.areas if kind != PART_SHEET]
        candidates = sorted(
            (f for f in frames if any(_around(f, part) for part in parts)), key=_area
        )
        for frame in candidates:
            if area > 0 and _area(frame) > max_share * area:
                continue
            if any(
                other.bbox and _centre_in(other.bbox, frame)
                for j, other in enumerate(pictures)
                if j != index
            ):
                continue
            if text_boxes and text_share(frame, text_boxes) >= PICTURE_MAX_TEXT_SHARE:
                continue
            box = _clip(frame, width, height)
            if box is None:
                continue
            picture.areas.append((PART_FRAME, box))
            if picture.bbox:
                picture.bbox = _clip(_union([picture.bbox, box]), width, height) or picture.bbox
            stats["frames"] += 1
            break


# ── the text of pictures ───────────────────────────────────────────────────────


def holder(box: Sequence[float], pictures: Sequence[PagePicture]) -> Optional[Tuple[int, str]]:
    """The picture whose part holds `box`'s centre, as `(index, part kind)`, else None. A part of any
    picture comes before a drawn frame; the box of a merged picture is no part."""
    cx, cy = (float(box[0]) + float(box[2])) / 2, (float(box[1]) + float(box[3])) / 2
    for frames in (False, True):
        for index, picture in enumerate(pictures):
            for kind, b in picture.areas:
                if (kind == PART_FRAME) == frames and b[0] <= cx <= b[2] and b[1] <= cy <= b[3]:
                    return index, kind
    return None


def form_picture(box: Sequence[float], pictures: Sequence[PagePicture]) -> Optional[int]:
    """The picture an embedded drawing with box `box` (a Form XObject) draws: the one whose box
    overlaps it most; None when none does."""
    best, best_overlap = None, 0.0
    for index, picture in enumerate(pictures):
        b = picture.bbox
        if not b:
            continue
        overlap = _area(
            (max(b[0], box[0]), max(b[1], box[1]), min(b[2], box[2]), min(b[3], box[3]))
        )
        if overlap > best_overlap:
            best, best_overlap = index, overlap
    return best


__all__ = [
    "DRAWING_MIN_MEMBERS",
    "FIGURE_MAX_PAGE_SHARE",
    "FIGURE_MIN_IMAGE_SHARE",
    "FIGURE_MIN_PAGE_SHARE",
    "IMAGE_TOUCH_PT",
    "KIND_OUTLINE",
    "PARTS",
    "PART_DRAWING",
    "PART_FORM",
    "PART_FRAME",
    "PART_IMAGE",
    "PART_SHEET",
    "PICTURE_GAP",
    "PICTURE_MAX_TEXT_SHARE",
    "SOURCE_MIXED",
    "SOURCE_RASTER",
    "SOURCE_VECTOR",
    "SHEET_MIN_SHARE",
    "SHEET_MIN_STROKES",
    "Candidate",
    "drawing_members",
    "fill_members",
    "figure_max_page_share",
    "figure_merge_gap",
    "figure_min_image_share",
    "figure_min_page_share",
    "form_picture",
    "frame_pictures",
    "group_members",
    "holder",
    "keep_pictures",
    "outlines",
    "page_candidates",
    "placed",
    "rule",
    "text_rule",
    "text_share",
]
