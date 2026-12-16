"""api_util/docproc_writer.py — a born-digital document as docproc (`atr/docproc-json`, atrium-project#84).

Since ARÚP's output contract of 12 November 2026 digital-convert writes no record: it writes the
document's layout as docproc, the format the ATR writes for scanned pages, and ocr-postprocess
builds the record from it (#84 §1). The shape is docproc 1.1, the draft in
ARUP-CAS/aiscr-docs-pipeline#21 (pending #22): digital-convert reports what it finds on every page,
and the pipeline chooses the pages the ATR reads and assembles the stored docproc one source per
page. ``build_docproc()`` maps the converter's internal ``DigitalDocument`` (``api_util/digital_ir.py``)
to it:

* **pages** -- one per page digital-convert reads (routed ``digital-convert``), numbered by
  ``pageNumber`` (the page index, the record's ``page_index``). A page with nothing on it (a blank
  page, an empty section) has no entry: it is routed ``empty`` (H15). Nor has a page whose text cannot
  be used: it is routed ``atr``, and only the ATR's page of it is ever stored, so a reader that finds
  an ``atr`` page without a page knows the docproc was not assembled (``needs_atr``), and one with a
  page knows the page is the ATR's. A page carries its size in points when the reader knows one (a
  PDF, an office document's rendered page; never the textual workflow) and its ``rotation``.
* **blocks** -- one per paragraph group on a page (``lines[].group_id`` of the IR: a paragraph
  from the vertical gaps, a DOCX paragraph, a sheet, a TXT paragraph, a JSON string value), ids
  ``p{page}-b{n}`` (``n`` from 0), ``readingOrder``
  dense from 0. The type follows the line style: ``heading`` with ``level``, ``header``,
  ``footer``, ``footnote``, ``caption`` (since 12-10: linked to its figure or table, ``parentBlockId``
  on it and ``captionBlockId`` on the target), ``list_item`` (with its ``listMarker``), else
  ``paragraph``. A table is one ``table`` block with its
  ``cellGrid`` and its plain text (rows by line, cells by tab). A block's ``content`` is its
  lines joined by line breaks, its ``bbox`` the union of its line boxes. Each picture the page
  shows (``digital_ir.page_pictures``: a raster image of at least 24 pt that is not a repeated logo,
  or a chart, a SmartArt diagram, shapes or an OLE object of an office document) is a ``figure``
  block after the text and table blocks: its ``bbox`` where it is drawn, no ``lines``, no
  ``content`` and no ``imageRef`` (the docproc holds where a picture is, not the picture;
  atrium-project#84 decision 6, Ronald's answer 12 on aiscr-docs-pipeline#17). A drawing the
  rendering could not box is a ``figure`` without a ``bbox``.
* **lines** -- every text block carries its ``lines[]``: the text, the measured box, its
  ``bboxPrecision`` (``measured`` or ``absent``), and the decode verdict as ``flags``
  (``decode:garbled``, ``decode:inverted``: ``atrium_vocab.DECODE_FLAGS``; D18 rule 2). A line whose
  glyphs were painted twice and read once (a text shadow, fake bold, a doubled header font) also
  carries ``repair:doubled-glyphs`` (#5): how the text was read, not a verdict on it.
* **figures of a PDF** (``digital_graphics``, #5) -- images and drawings close together are one
  picture, its ``bbox`` their union (each image and stroke where its clipping path shows it, and a
  drawn frame around the picture when it has one); corner logos, backgrounds and full-page scans are
  none. Its ``flags`` say what it is made of (``source:raster``, ``source:vector``, ``source:mixed``)
  and how many images it merges (``images:<n>``, when more than one).
* **the text of a picture** (#5, 12-09) -- every line that is part of a picture (it lies on one of the
  picture's images, drawings, drawing sheet or drawn frame, or it is a text object of the embedded
  drawing that draws it; ``digital_pdf._figure_text``) is kept, and none is chosen by what it says. It
  is the figure's child block, as the schema writes the text found in a figure: ``p{page}-b{n}.t0``,
  ``type`` ``text``, ``parent`` the figure's id, with its ``content`` and ``lines`` like any text block,
  right after the figure, whose ``children`` names it, marked ``readingOrderRole: figure-text`` (1.1).
  It is not in the page's other blocks, so it changes none of their reading order, paragraphs or
  headings. A caption linked to its figure or table is marked ``readingOrderRole: caption``.
* **routing** -- ``metadata.routing.pages[]`` lists every page of the original once, ``pageCount``
  of them: ``page``, ``route`` (``digital-convert``, ``atr``, ``empty``), ``text_layer_verdict``
  (``digital`` on a page it reads, ``blank`` on an empty one, else the page's verdict: ``garbled``,
  ``ocr``, ``none``, or ``digital`` for an office page that shows only a picture), ``forced: false``
  (the pipeline forces pages, not digital-convert) and, on an ``atr`` page, ``reason``: its stable
  codes (``REASON_CODES`` of ``digital_to_json``) and, after a colon, why in words. Nothing else
  (atrium-project#84 decision 6: what a page shows is its ``figure`` and ``table`` blocks). The pages
  with ``figure`` blocks go with the forced pages to page-classification (decision 4; the hub's
  ``atrium_page_selection``). A rendered office page with no line outside its running header and
  footer that shows a picture is routed ``atr`` (decision 3).

No run data: no ``processedAt``, ``pipeline``, ``sourceFile``, ``sourceHash`` or ``sourceFormat`` (the
run, the original, its media type and its SHA-512 are the paradata's; ask 3). The output validates
against ``schemas/docproc/1.1/docproc.schema.json``, a verbatim copy of the draft. A document some of
whose pages or blocks have no geometry (a text-only input or a spreadsheet; an office drawing the
rendering could not box) cannot meet it, and validates against the same schema without the geometry
it requires (``docproc.flow.schema.json``, ``tools/docproc_flow.py``) until ARÚP decides (#17). A
PDF always meets the draft.

**Coordinates** (D28, ask 10): every box is on the displayed page, origin top-left of the CropBox,
after /Rotate, in points with the page's /UserUnit applied once (the draft: "coordinates already
include this scale"); a page's ``width`` and ``height`` are the displayed page's, and ``userUnit`` is
written, for information, when the PDF page's /UserUnit is not 1. Text set upright before a /Rotate
is read upright, in the order it was set (``PageFrame.read_rotation``). The reader's boxes are put there
with the page's frame (``digital_ir.PageFrame``) as the page is written; a page without a frame (a
flow document, a text-only input) keeps the reader's.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from api_util.digital_ir import (
    REGION_FOOTER,
    REGION_FOOTNOTE,
    REGION_HEADER,
    TABLE_GROUP_PREFIX,
    DigitalDocument,
    DigitalLine,
    DigitalPage,
    DigitalTable,
    PagePicture,
    page_pictures,
    text_layer_of,
)

#: The docproc version this writer emits: 1.1, the draft in ARUP-CAS/aiscr-docs-pipeline#21.
DOCPROC_VERSION = "1.1"

#: The AMČR distribution name of docproc (#84 §4).
DISTRIBUTION = "atr/docproc-json"

#: Routes of `metadata.routing.pages[].route` (docproc 1.1; #84 §7, H15).
ROUTE_DIGITAL = "digital-convert"
ROUTE_ATR = "atr"
ROUTE_EMPTY = "empty"

#: `text_layer_verdict` of a page digital-convert reads, and of an empty page (docproc 1.1).
VERDICT_DIGITAL = "digital"
VERDICT_BLANK = "blank"
VERDICT_NONE = "none"

#: digital-convert's decode verdicts, as line flags (`atrium_vocab.DECODE_FLAGS`).
DECODE_FLAGS: Tuple[str, ...] = ("decode:garbled", "decode:inverted")

#: How the light engine repaired a line's text, as line flags (`DigitalLine.repairs`, #5): a note
#: on how it was read, not a verdict on it.
REPAIR_FLAG_PREFIX = "repair:"

#: `sourceFormat` per input kind (`digital_to_json.sniff()`).
SOURCE_FORMATS: Dict[str, str] = {
    "docx": "docx",
    "odt": "odt",
    "ods": "ods",
    "xlsx": "xlsx",
    "rtf": "rtf",
    "doc": "doc",
    "xls": "xls",
    # the text-only inputs (atrium-digital-convert#9; ask 13 extended, tools/docproc_proposal.py)
    "txt": "txt",
    "csv": "csv",
    "tsv": "tsv",
    "json": "json",
}

_SCHEMAS = Path(__file__).resolve().parent.parent / "schemas" / "docproc"
#: The docproc 1.1 draft, verbatim (ARUP-CAS/aiscr-docs-pipeline@ad08eb2), and the same without the
#: geometry it requires, for documents that have none (`tools/docproc_flow.py`).
SCHEMA = _SCHEMAS / "1.1" / "docproc.schema.json"
FLOW_SCHEMA = _SCHEMAS / "1.1" / "docproc.flow.schema.json"
#: Before 1.1: the ATR's schema of 10 November 2026 and ÚFAL's proposal on it (history only).
PROPOSAL_SCHEMA = _SCHEMAS / "document.atrium-proposal.schema.json"
ACTUAL_SCHEMA = _SCHEMAS / "document.actual.schema.json"


class DocprocError(ValueError):
    """The docproc this writer built does not validate: a defect here, never written."""


def source_format(document: DigitalDocument) -> str:
    """`pdf-scanned` when no page's text layer is used, else `pdf-digital` (a mixed PDF too). Not in
    docproc 1.1 (no `sourceFormat`): the paradata and `/describe` still say it."""
    if document.kind == "pdf" or not document.kind:
        used = any(not page.needs_ocr and page.lines for page in document.pages)
        return "pdf-digital" if used else "pdf-scanned"
    return SOURCE_FORMATS.get(document.kind, document.kind)


def route(page: DigitalPage) -> str:
    """Where the page goes: the ATR when its text cannot be used, nowhere when it is empty."""
    if page.needs_ocr:
        return ROUTE_ATR
    if not page.lines:
        return ROUTE_EMPTY
    return ROUTE_DIGITAL


def verdict(page: DigitalPage) -> str:
    """The page's `text_layer_verdict` in the routing (docproc 1.1): `digital` when digital-convert
    reads it, `blank` when it is empty, else its own verdict (`digital_ir.text_layer_of`; a page the
    ATR reads is never `blank`: it shows something)."""
    where = route(page)
    if where == ROUTE_DIGITAL:
        return VERDICT_DIGITAL
    if where == ROUTE_EMPTY:
        return VERDICT_BLANK
    found = text_layer_of(page)
    return VERDICT_NONE if found == VERDICT_BLANK else found


def reason(page: DigitalPage) -> Optional[str]:
    """Why a page goes to the ATR: its codes, then a colon and why in words; None for any other page."""
    if route(page) != ROUTE_ATR:
        return None
    codes = ",".join(page.needs_ocr_codes) or "needs_atr"
    words = (page.needs_ocr_reason or "").strip()
    return f"{codes}: {words}" if words else codes


def _union(boxes: Sequence[Sequence[float]]) -> Optional[List[float]]:
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    return [
        round(min(b[0] for b in boxes), 3),
        round(min(b[1] for b in boxes), 3),
        round(max(b[2] for b in boxes), 3),
        round(max(b[3] for b in boxes), 3),
    ]


def _placer(page: DigitalPage) -> Callable[[Sequence[float]], List[float]]:
    """Puts a reader's box on the displayed page (D28): the page's frame, else as read; then clipped
    to the page. Text can start beyond an edge (outside the CropBox, or left of the MediaBox), and
    docproc 1.1 has no negative coordinate: the box keeps the part the page shows, the text stays
    whole. A page of unknown size is not clipped."""
    if page.frame is None or page.frame.is_identity:
        to_display: Callable[[Sequence[float]], List[float]] = lambda box: [float(v) for v in box]  # noqa: E731
    else:
        to_display = page.frame.to_display
    width, height = page.frame.size if page.frame is not None else (page.width, page.height)
    if not (width and height):
        return to_display
    width, height = float(width), float(height)

    def place(box: Sequence[float]) -> List[float]:
        x0, y0, x1, y1 = to_display(box)
        return [
            min(max(x0, 0.0), width),
            min(max(y0, 0.0), height),
            min(max(x1, 0.0), width),
            min(max(y1, 0.0), height),
        ]

    return place


def _line(line: DigitalLine, place: Callable[[Sequence[float]], List[float]]) -> Dict[str, Any]:
    out: Dict[str, Any] = {"text": line.text}
    if line.bbox:
        out["bbox"] = [round(float(v), 3) for v in place(line.bbox)]
        out["bboxPrecision"] = "measured"
    else:
        out["bboxPrecision"] = "absent"
    if line.lang and len(line.lang) == 2 and line.lang.isalpha():
        out["language"] = line.lang.lower()
    flags = []
    if line.decode and "decode:" + line.decode in DECODE_FLAGS:
        flags.append("decode:" + line.decode)
    flags.extend(REPAIR_FLAG_PREFIX + repair for repair in line.repairs)
    if flags:
        out["flags"] = flags
    return out


def _figure_flags(picture: PagePicture) -> List[str]:
    """A PDF picture's flags (#5): what it is made of and how many images it merges. None for an
    office document's drawings."""
    flags = []
    if picture.source:
        flags.append(f"source:{picture.source}")
    if picture.images > 1:
        flags.append(f"images:{picture.images}")
    return flags


def _block_type(lines: Sequence[DigitalLine]) -> Tuple[str, Optional[int]]:
    first = lines[0]
    if first.region == REGION_HEADER:
        return "header", None
    if first.region == REGION_FOOTER:
        return "footer", None
    if first.region == REGION_FOOTNOTE:
        return "footnote", None
    if first.caption:
        return "caption", None
    if first.list_marker:
        return "list_item", None
    if first.heading_level:
        return "heading", max(1, min(6, int(first.heading_level)))
    return "paragraph", None


def _table_key(group_id: Optional[str]) -> Optional[str]:
    """`tbl3` for a cell line `tbl3-r0c1` (`digital_ir.TABLE_GROUP_PREFIX`), else None."""
    if not group_id or not str(group_id).startswith(TABLE_GROUP_PREFIX):
        return None
    return str(group_id).split("-", 1)[0]


def _table_block(table: Optional[DigitalTable], lines: Sequence[DigitalLine]) -> Dict[str, Any]:
    """A table: its `cellGrid` from the IR's grid, the cells' text from their lines."""
    by_cell: Dict[str, List[str]] = {}
    for line in lines:
        by_cell.setdefault(str(line.group_id), []).append(line.text)
    rows: List[Dict[str, Any]] = []
    if table is not None and table.cells:
        grid: Dict[int, Dict[int, Dict[str, Any]]] = {}
        for cell in table.cells:
            text = " ".join(by_cell.get(str(cell.get("group_id")), []))
            entry: Dict[str, Any] = {"text": text}
            if cell.get("is_header"):
                entry["isHeader"] = True
            grid.setdefault(int(cell.get("row", 0)), {})[int(cell.get("col", 0))] = entry
        for r in sorted(grid):
            rows.append({"cells": [grid[r][c] for c in sorted(grid[r])]})
    else:  # no grid known: one row per line, as read
        rows = [{"cells": [{"text": line.text}]} for line in lines]
    content = "\n".join("\t".join(cell["text"] for cell in row["cells"]) for row in rows)
    block: Dict[str, Any] = {"type": "table", "content": content, "cellGrid": {"rows": rows}}
    if table is not None and table.caption:
        block["caption"] = table.caption
    return block


def _groups(page: DigitalPage) -> List[Tuple[str, List[DigitalLine]]]:
    """The page's lines as blocks in reading order: `(kind, lines)`, kind `table` or `text`.

    Consecutive lines of one `group_id` are one block; every cell line of one table is that
    table's block, placed where its first cell line is. The text of a picture is its figure's block
    (`_page`), not one of these."""
    groups: List[Tuple[str, List[DigitalLine]]] = []
    tables: Dict[str, List[DigitalLine]] = {}
    previous: Optional[str] = None
    for line in page.lines:
        if line.picture is not None:
            continue
        key = _table_key(line.group_id)
        if key is not None:
            if key not in tables:
                tables[key] = []
                groups.append(("table:" + key, tables[key]))
            tables[key].append(line)
            previous = None
            continue
        group = str(line.group_id) if line.group_id is not None else None
        if (
            groups
            and not groups[-1][0].startswith("table:")
            and group is not None
            and group == previous
        ):
            groups[-1][1].append(line)
        else:
            groups.append(("text", [line]))
        previous = group
    return groups


def _figure_text_block(
    figure: Dict[str, Any],
    lines: Sequence[DigitalLine],
    reading_order: int,
    place: Callable[[Sequence[float]], List[float]],
) -> Dict[str, Any]:
    """The text of a picture as its figure's child block (#5, 12-09; the schema's `.t0` child):
    after the figure in reading order, the figure's `children` naming it."""
    child_id = f"{figure['id']}.t0"
    figure["children"] = [child_id]
    block: Dict[str, Any] = {"id": child_id, "type": "text"}
    bbox = _union([place(line.bbox) for line in lines if line.bbox])
    if bbox is not None:
        block["bbox"] = bbox
    block["readingOrder"] = reading_order
    block["confidence"] = 1.0  # native text extraction, as every other text block
    block["readingOrderRole"] = "figure-text"  # docproc 1.1: a figure's labels, kept out of prose
    block["parent"] = figure["id"]
    block["content"] = "\n".join(line.text for line in lines)
    block["lines"] = [_line(line, place) for line in lines]
    return block


def _page(page: DigitalPage, pictures: Sequence[PagePicture] = ()) -> Dict[str, Any]:
    place = _placer(page)
    tables = {str(t.group_id or t.table_id): t for t in page.tables}
    blocks: List[Dict[str, Any]] = []
    # #5, 12-10: what each caption captions (`DigitalLine.caption`), and the block of each target.
    captions: List[Tuple[Dict[str, Any], str]] = []
    targets: Dict[str, Dict[str, Any]] = {}
    for kind, lines in _groups(page):
        n = len(blocks)
        if kind.startswith("table:"):
            block = _table_block(tables.get(kind.split(":", 1)[1]), lines)
        else:
            block_type, level = _block_type(lines)
            block = {"type": block_type, "content": "\n".join(line.text for line in lines)}
            if level is not None:
                block["level"] = level
            if block_type == "list_item":
                block["listMarker"] = lines[0].list_marker
            block["lines"] = [_line(line, place) for line in lines]
        bbox = _union([place(line.bbox) for line in lines if line.bbox])
        ordered: Dict[str, Any] = {"id": f"p{page.page_index}-b{n}", "type": block["type"]}
        if bbox is not None:
            ordered["bbox"] = bbox
        ordered["readingOrder"] = n
        ordered["confidence"] = 1.0  # native text extraction (the schema's own convention)
        ordered.update({k: v for k, v in block.items() if k != "type"})
        blocks.append(ordered)
        if kind.startswith("table:"):
            targets["table:" + kind.split(":", 1)[1]] = ordered
        elif block["type"] == "caption":
            captions.append((ordered, str(lines[0].caption)))
    # Block ids count the page's blocks, a figure's text block (`.t0`) not among them, as the ATR
    # numbers them; `readingOrder` counts every block.
    for index, picture in enumerate(pictures):
        n = len(blocks)
        number = sum(1 for block in blocks if "parent" not in block)
        figure: Dict[str, Any] = {"id": f"p{page.page_index}-b{number}", "type": "figure"}
        if picture.bbox:
            figure["bbox"] = [round(float(v), 3) for v in place(picture.bbox)]
        figure["readingOrder"] = n
        figure["confidence"] = 1.0
        flags = _figure_flags(picture)
        if flags:
            figure["flags"] = flags
        blocks.append(figure)
        targets[f"figure:{index}"] = figure
        own = [line for line in page.lines if line.picture == index]
        if own:
            blocks.append(_figure_text_block(figure, own, len(blocks), place))

    for caption, key in captions:
        target = targets.get(key)
        if target is not None:
            caption["readingOrderRole"] = "caption"
            caption["parentBlockId"] = target["id"]
            target["captionBlockId"] = caption["id"]
        else:  # its figure or table is not written: a paragraph again
            caption["type"] = "paragraph"

    out: Dict[str, Any] = {"pageNumber": page.page_index}
    width, height = page.frame.size if page.frame is not None else (page.width, page.height)
    if width and height:
        out["width"] = round(float(width), 3)
        out["height"] = round(float(height), 3)
        out["coordinateUnit"] = "pt" if page.unit in ("pt", "", None) else "px"
        rotation = getattr(page.frame, "rotation", None) if page.frame is not None else None
        if rotation in (0, 90, 180, 270):
            out["rotation"] = int(rotation)
        if page.user_unit:
            out["userUnit"] = page.user_unit
    out["blocks"] = blocks
    return out


def _language(document: DigitalDocument) -> Optional[str]:
    counts: Dict[str, int] = {}
    for line in document.all_lines():
        if line.lang and len(line.lang) == 2 and line.lang.isalpha():
            counts[line.lang.lower()] = counts.get(line.lang.lower(), 0) + 1
    return max(counts, key=counts.get) if counts else None


def build_docproc(document: DigitalDocument) -> Dict[str, Any]:
    """The document as docproc (see the module docstring); validated, else `DocprocError`."""
    shown = (
        page_pictures(document)
        if getattr(document, "workflow", "visual") == "visual"
        else [[] for _ in document.pages]
    )
    pages = [
        _page(page, pictures)
        for page, pictures in zip(document.pages, shown, strict=True)
        if route(page) == ROUTE_DIGITAL
    ]
    routing = []
    for page in document.pages:
        entry: Dict[str, Any] = {
            "page": page.page_index,
            "route": route(page),
            "text_layer_verdict": verdict(page),
            "forced": False,  # the pipeline forces pages (aiscr-docs-pipeline#22), not digital-convert
        }
        why = reason(page)
        if why:
            entry["reason"] = why
        routing.append(entry)
    out: Dict[str, Any] = {"version": DOCPROC_VERSION, "pageCount": len(document.pages)}
    language = _language(document)
    if language:
        out["documentLanguage"] = language
    out["metadata"] = {"routing": {"pages": routing}}
    out["pages"] = pages
    validate(out, strict=document.kind == "pdf")
    return out


def figure_pages(docproc: Dict[str, Any]) -> List[int]:
    """The pages holding a `figure` block, by page number (atrium-project#84 decisions 4, 6)."""
    return sorted(
        int(page["pageNumber"])
        for page in docproc.get("pages") or []
        if any(block.get("type") == "figure" for block in page.get("blocks") or [])
    )


def figures_without_box(docproc: Dict[str, Any]) -> int:
    """How many `figure` blocks have no `bbox`: drawings the rendering could not box."""
    return sum(
        1
        for page in docproc.get("pages") or []
        for block in page.get("blocks") or []
        if block.get("type") == "figure" and not block.get("bbox")
    )


def needs_atr(docproc: Dict[str, Any]) -> bool:
    """Whether any page goes to the ATR: this docproc is then not the stored one (H14)."""
    return any(entry.get("route") == ROUTE_ATR for entry in docproc["metadata"]["routing"]["pages"])


def atr_pages(docproc: Dict[str, Any]) -> Dict[int, str]:
    """The pages routed `atr`, each with its reason codes (the part of `reason` before the colon): what
    the pipeline forces by default."""
    return {
        int(entry["page"]): str(entry.get("reason") or "needs_atr").split(":", 1)[0]
        for entry in docproc["metadata"]["routing"]["pages"]
        if entry.get("route") == ROUTE_ATR
    }


def has_geometry(docproc: Dict[str, Any]) -> bool:
    """Whether every page has its size and every block its box: what the 1.1 draft requires."""
    return all(
        page.get("width")
        and page.get("height")
        and all("bbox" in block for block in page.get("blocks") or [])
        for page in docproc.get("pages") or []
    )


def schema_of(docproc: Dict[str, Any]) -> Path:
    """The schema a docproc validates against: the 1.1 draft, or the flow profile without geometry."""
    return SCHEMA if has_geometry(docproc) else FLOW_SCHEMA


@lru_cache(maxsize=2)
def _validator(path: str):
    import jsonschema  # noqa: PLC0415  (requirements.txt; the gate never passes without it)

    schema = json.loads(Path(path).read_text(encoding="utf-8"))
    return jsonschema.Draft202012Validator(schema)


def problems(docproc: Dict[str, Any], schema: Optional[Path] = None) -> List[str]:
    """Every schema problem of `docproc` against `schema` (by default `schema_of(docproc)`)."""
    return [
        f"{error.json_path}: {error.message}"
        for error in _validator(str(schema or schema_of(docproc))).iter_errors(docproc)
    ]


def validate(docproc: Dict[str, Any], strict: bool = False) -> None:
    """Raise `DocprocError` when `docproc` does not validate: against the 1.1 draft when `strict` (a PDF)
    or when it has its geometry, else against the flow profile."""
    found = problems(docproc, SCHEMA if strict else None)
    if found:
        raise DocprocError("the docproc does not validate: " + "; ".join(found[:5]))


__all__ = [
    "ACTUAL_SCHEMA",
    "DISTRIBUTION",
    "DOCPROC_VERSION",
    "FLOW_SCHEMA",
    "PROPOSAL_SCHEMA",
    "ROUTE_ATR",
    "ROUTE_DIGITAL",
    "ROUTE_EMPTY",
    "SCHEMA",
    "DocprocError",
    "atr_pages",
    "build_docproc",
    "figure_pages",
    "figures_without_box",
    "has_geometry",
    "needs_atr",
    "problems",
    "reason",
    "route",
    "schema_of",
    "source_format",
    "validate",
    "verdict",
]
