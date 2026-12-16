#!/usr/bin/env python3
"""tools/e2e_bench.py — end-to-end PDF models against the light engine, page by page (#5, 12-13).

Research tooling, run from a checkout and never part of an image (`.dockerignore` excludes `tools/`).
It measures what an end-to-end model (page image → structure) makes of born-digital pages whose text
layer is trusted, so the text layer itself is the reference for the words, and the light engine's
reading the reference for the structure. Neither is a gold set: the structure scores are agreement
with the light engine, not accuracy (hub atrium-project#22 keeps the gold-set benchmark).

    pages    the PDFs' light docprocs → `manifest.csv` (bench_compare.py's columns plus page facts)
             and the reference of every page whose text layer is `digital`; all pages, or a sample
             stratified by document and tier (`--sample N --seed S`, a `sampled` limit in paradata)
    render   the manifest's pages as PNG at a scale, for a tool that takes images (PaddleOCR-VL)
    run      the manifest's pages through Docling (`--engine docling` with a layout preset and table
             mode, or `--engine docling-vlm` with a VLM preset) as contiguous page ranges; Docling's
             document per range, its per-page generation facts and the run's settings
    collect  one source (Docling's documents, docprocs, PaddleOCR-VL's JSON, legacy pdf_to_md
             Markdown) → one element list per page and its body text (bench_compare.py's layout)
    score    every collected source against the reference: words, characters, structure, tables and
             cost per page (`scores/pages.csv`), per source and tier (`scores/summary.csv`), and
             `report.md` — counts and rates only, never a page's text, so they can be shared

The run directory:

    manifest.csv, reference/<doc>/<doc>-<page>.json|.txt      `pages`
    images/<doc>-<page>.png, images/render.json                 `render`
    sources/<label>/<doc>.p<a>-<b>.docling.json (+ .pages.jsonl, .run.json)   `run`
    collected/<label>/<doc>/<doc>-<page>.json|.txt, collected/<label>/source.json   `collect`
    scores/pages.csv, scores/summary.csv, report.md             `score`
    paradata/                                                   every subcommand's run

Docling's documents and the collected pages hold the models' own text: private research data for
AMČR documents. `report.md` and `scores/` hold none.

    python tools/e2e_bench.py pages --pdfs PDFS --docprocs LIGHT --run RUN [--sample 300 --seed 5]
    python tools/e2e_bench.py run --pdfs PDFS --run RUN --engine docling-vlm --model granite_docling_v2_500m
    python tools/e2e_bench.py collect --run RUN --source granite_docling_v2_500m=docling-ir:RUN/sources/granite_docling_v2_500m
    python tools/e2e_bench.py collect --run RUN --source light=docproc:LIGHT --source docling=docproc:DOCLING
    python tools/e2e_bench.py score --run RUN
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import re
import statistics
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

PROGRAM = "digital-convert"
TIERS: Tuple[str, ...] = ("text", "table", "picture", "mixed", "atr")
#: Element types of the normalised page. `header`, `footer`, `picture` and `picture_text` are not body.
ELEMENT_TYPES: Tuple[str, ...] = (
    "heading",
    "paragraph",
    "list_item",
    "caption",
    "footnote",
    "formula",
    "table",
    "picture",
    "picture_text",
    "header",
    "footer",
)
BODY_TYPES = frozenset(
    {"heading", "paragraph", "list_item", "caption", "footnote", "formula", "table"}
)
FURNITURE_TYPES = frozenset({"header", "footer"})
#: The structure counted per page (and compared with the reference's).
STRUCTURE: Tuple[str, ...] = ("heading", "table", "picture", "caption", "list_item", "footnote")
SOURCE_KINDS: Tuple[str, ...] = ("docling-ir", "docproc", "paddleocr-vl", "markdown")
#: Generation stops that leave a page incomplete (Docling's `VlmStopReason`).
INCOMPLETE = frozenset({"length", "repetition", "inference_error"})

MANIFEST = "manifest.csv"
MANIFEST_FIELDS = [
    "file",
    "page_num",
    "tier",
    "split",
    "text_layer",
    "needs_atr",
    "body_words",
    "tables",
    "pictures",
    "headings",
]


# ── small helpers ─────────────────────────────────────────────────────────────


def _json(path: Path) -> Any:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _write_csv(path: Path, rows: List[Dict[str, Any]], fields: Sequence[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(fields), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: _cell(row.get(k)) for k in fields})


def _cell(value: Any) -> Any:
    if isinstance(value, float):
        return f"{value:.4f}"
    if isinstance(value, bool):
        return int(value)
    return "" if value is None else value


def page_rel(doc: str, page: int, suffix: str) -> str:
    """bench_compare.py's layout: `<doc>/<doc>-<page><suffix>`."""
    return f"{doc}/{doc}-{page}{suffix}"


def doc_of(name: str) -> str:
    """`CTX201202683.docproc.json`, `CTX201202683.p1-40.docling.json` → `CTX201202683`."""
    return name.split(".", 1)[0]


def _paradata(run_dir: Path, config: Dict[str, Any]) -> Any:
    from atrium_paradata import ParadataLogger  # noqa: PLC0415

    return ParadataLogger(
        PROGRAM,
        config,
        paradata_dir=str(run_dir / "paradata"),
        output_types=["json", "csv", "md"],
        config_dir=str(REPO_ROOT),
    )


# ── text ──────────────────────────────────────────────────────────────────────

_FOLD = str.maketrans(
    {
        "–": "-",
        "—": "-",
        "−": "-",
        "­": None,
        "„": '"',
        "“": '"',
        "”": '"',
        "’": "'",
        "‘": "'",
        " ": " ",
        " ": " ",
    }
)
_HYPHEN_BREAK = re.compile(r"(\w)-\n(?=[a-zà-ž])")
_WORD = re.compile(r"\w+", re.UNICODE)


def clean(text: str) -> str:
    """NFC, dashes/quotes/spaces folded, a word broken at a line end joined, whitespace collapsed."""
    text = unicodedata.normalize("NFC", text or "").translate(_FOLD)
    text = _HYPHEN_BREAK.sub(r"\1", text)
    return " ".join(text.split())


def strip_diacritics(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    return unicodedata.normalize(
        "NFC", "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    )


def words(text: str) -> List[str]:
    """Case-folded word tokens: letters and digits (a hyphen or a stop splits)."""
    return [w.casefold() for w in _WORD.findall(clean(text))]


def lines_text(lines: Iterable[str]) -> str:
    """Lines as one text: a line ending in a hyphen before a lower-case letter joins the next."""
    return clean("\n".join(line for line in lines if line))


def _distance(a: str, b: str) -> int:
    try:
        from rapidfuzz.distance import Levenshtein  # noqa: PLC0415

        return int(Levenshtein.distance(a, b))
    except ImportError:
        from eval_metrics import levenshtein  # noqa: PLC0415

        return levenshtein(a, b)


def distance_backend() -> str:
    try:
        import rapidfuzz  # noqa: F401, PLC0415

        return "rapidfuzz"
    except ImportError:
        return "eval_metrics"


def char_scores(ref: str, hyp: str) -> Dict[str, float]:
    """CER (distance / reference length), NED (distance / longer length) and CER without diacritics,
    on texts cleaned alike (eval_metrics.py's definitions; rapidfuzz's distance when installed), and the
    distance and reference length themselves."""
    ref, hyp = clean(ref), clean(hyp)
    if not ref:
        return {
            "cer": 0.0 if not hyp else 1.0,
            "ned": 0.0 if not hyp else 1.0,
            "cer_nodia": 0.0 if not hyp else 1.0,
            "edits": len(hyp),
            "ref_chars": 0,
        }
    dist = _distance(ref, hyp)
    plain_ref, plain_hyp = strip_diacritics(ref), strip_diacritics(hyp)
    return {
        "cer": dist / len(ref),
        "ned": dist / max(len(ref), len(hyp)),
        "cer_nodia": _distance(plain_ref, plain_hyp) / len(plain_ref),
        # For the CER over all characters (`cer_all`): one short page cannot outweigh the rest.
        "edits": dist,
        "ref_chars": len(ref),
    }


def word_scores(ref: str, hyp: str, layer: str) -> Dict[str, Any]:
    """Word recall and precision as multisets, and the words of `hyp` found nowhere in `layer` (the
    page's whole text layer: body, furniture and pictures' text) — words the model wrote that the PDF
    does not hold, an exact hallucination proxy on a born-digital page."""
    ref_w, hyp_w = Counter(words(ref)), Counter(words(hyp))
    common = sum((ref_w & hyp_w).values())
    n_ref, n_hyp = sum(ref_w.values()), sum(hyp_w.values())
    layer_w = set(words(layer))
    layer_plain = {strip_diacritics(w) for w in layer_w}
    absent = sum(n for w, n in hyp_w.items() if w not in layer_w)
    # Of those, the words the layer holds once accents are set aside: a Czech letter misread.
    diacritic = sum(
        n for w, n in hyp_w.items() if w not in layer_w and strip_diacritics(w) in layer_plain
    )
    return {
        "ref_words": n_ref,
        "hyp_words": n_hyp,
        "words_missing": n_ref - common,
        "word_recall": common / n_ref if n_ref else (1.0 if not n_hyp else 0.0),
        "word_precision": common / n_hyp if n_hyp else (1.0 if not n_ref else 0.0),
        "words_absent": absent,
        "words_absent_diacritic": diacritic,
    }


# ── elements ──────────────────────────────────────────────────────────────────


def element(
    kind: str,
    text: str = "",
    level: Optional[int] = None,
    rows: Optional[List[List[str]]] = None,
    bbox: Optional[List[float]] = None,
) -> Dict[str, Any]:
    item: Dict[str, Any] = {"type": kind, "text": text}
    if level is not None:
        item["level"] = level
    if rows is not None:
        item["rows"] = rows
    if bbox is not None:
        item["bbox"] = [round(float(v), 2) for v in bbox]
    return item


def table_text(rows: List[List[str]]) -> str:
    return "\n".join(" ".join(cell for cell in row if cell) for row in rows)


def element_text(item: Dict[str, Any]) -> str:
    if item["type"] == "table":
        return table_text(item.get("rows") or [])
    return item.get("text") or ""


def page_texts(elements: List[Dict[str, Any]]) -> Dict[str, str]:
    """The page's body, furniture and pictures' text, each in reading order."""
    parts: Dict[str, List[str]] = {"body": [], "furniture": [], "picture_text": []}
    for item in elements:
        kind = item["type"]
        key = (
            "body"
            if kind in BODY_TYPES
            else "furniture"
            if kind in FURNITURE_TYPES
            else "picture_text"
        )
        if kind == "picture":
            continue
        parts[key].append(element_text(item))
    return {key: lines_text(value) for key, value in parts.items()}


def structure_counts(elements: List[Dict[str, Any]]) -> Dict[str, int]:
    counts = Counter(item["type"] for item in elements)
    return {kind: int(counts.get(kind, 0)) for kind in STRUCTURE}


# ── sources → elements ───────────────────────────────────────────────────────


def docproc_elements(page: Dict[str, Any]) -> List[Dict[str, Any]]:
    """A docproc page's blocks (light, Docling, docling-vlm) as elements, in reading order."""
    out = []
    blocks = sorted(
        page.get("blocks") or [], key=lambda b: (b.get("readingOrder", 0), str(b.get("id")))
    )
    for block in blocks:
        kind = block.get("type")
        lines = [ln.get("text") or "" for ln in block.get("lines") or []]
        text = lines_text(lines) if lines else clean(block.get("content") or "")
        bbox = block.get("bbox")
        if kind == "table":
            grid = block.get("cellGrid") or {}
            rows = [
                [clean(c.get("text") or "") for c in row.get("cells") or []]
                for row in grid.get("rows") or []
            ]
            if not rows and block.get("content"):
                rows = [
                    [clean(c) for c in line.split("\t")]
                    for line in str(block["content"]).split("\n")
                ]
            out.append(element("table", rows=rows, bbox=bbox))
        elif kind == "figure":
            out.append(element("picture", bbox=bbox))
        elif kind == "text" and block.get("parent"):
            out.append(element("picture_text", text, bbox=bbox))
        elif kind == "heading":
            out.append(element("heading", text, level=block.get("level"), bbox=bbox))
        elif kind in ("header", "footer", "caption", "list_item", "footnote"):
            out.append(element(kind, text, bbox=bbox))
        else:
            out.append(element("paragraph", text, bbox=bbox))
    return out


_DOCLING_TYPES = {
    "title": "heading",
    "section_header": "heading",
    "caption": "caption",
    "footnote": "footnote",
    "page_header": "header",
    "page_footer": "footer",
    "list_item": "list_item",
    "formula": "formula",
    "table": "table",
    "document_index": "table",
    "picture": "picture",
    "chart": "picture",
}


def docling_pages(ir: Dict[str, Any]) -> Dict[int, List[Dict[str, Any]]]:
    """Docling's exported document → elements per page (boxes in points, origin top-left)."""
    from api_util.digital_docling import iter_items, top_left  # noqa: PLC0415

    heights = {
        int(k): float((v.get("size") or {}).get("height") or 0.0)
        for k, v in (ir.get("pages") or {}).items()
    }
    out: Dict[int, List[Dict[str, Any]]] = {page: [] for page in heights}
    for item in iter_items(ir):
        label = str(item.get("label") or "text")
        kind = _DOCLING_TYPES.get(label, "paragraph")
        parent = str((item.get("parent") or {}).get("$ref") or "")
        if kind == "paragraph" and parent.startswith("#/pictures/"):
            kind = "picture_text"
        level = None
        if label == "title":
            level = 1
        elif label == "section_header":
            level = int(item.get("level") or 1)
        rows = None
        if kind == "table":
            data = item.get("data") or {}
            n_rows, n_cols = int(data.get("num_rows") or 0), int(data.get("num_cols") or 0)
            grid = [["" for _ in range(n_cols)] for _ in range(n_rows)]
            for cell in data.get("table_cells") or []:
                r, c = (
                    int(cell.get("start_row_offset_idx", 0)),
                    int(cell.get("start_col_offset_idx", 0)),
                )
                if r < n_rows and c < n_cols:
                    grid[r][c] = clean(str(cell.get("text") or ""))
            rows = grid
        provs = item.get("prov") or [{}]
        for prov in provs:
            page = int(prov.get("page_no") or 0)
            if page not in out:
                out[page] = []
            box = top_left(prov["bbox"], heights.get(page, 0.0)) if prov.get("bbox") else None
            text = str(item.get("text") or "")
            span = prov.get("charspan")
            if span and len(provs) > 1:
                text = text[int(span[0]) : int(span[1])]
            out[page].append(
                element(kind, clean(text) if kind != "table" else "", level, rows, box)
            )
    return out


class _TableParser(HTMLParser):
    """An HTML table's rows of cell texts (colspan cells repeated as empty cells)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: List[List[str]] = []
        self._cell: Optional[List[str]] = None
        self._span = 1

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        if tag == "tr":
            self.rows.append([])
        elif tag in ("td", "th"):
            self._cell = []
            span = dict(attrs).get("colspan") or "1"
            self._span = int(span) if span.isdigit() else 1
        elif tag == "br" and self._cell is not None:
            self._cell.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self._cell is not None:
            if not self.rows:
                self.rows.append([])
            self.rows[-1].append(clean("".join(self._cell)))
            self.rows[-1].extend([""] * (self._span - 1))
            self._cell = None

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)


def html_table_rows(markup: str) -> List[List[str]]:
    parser = _TableParser()
    parser.feed(markup)
    return [row for row in parser.rows if row]


_PADDLE_TYPES = {
    "doc_title": "heading",
    "paragraph_title": "heading",
    "table": "table",
    "image": "picture",
    "chart": "picture",
    "seal": "picture",
    "header_image": "picture",
    "footer_image": "picture",
    "figure_title": "caption",
    "table_title": "caption",
    "chart_title": "caption",
    "header": "header",
    "footer": "footer",
    "number": "footer",
    "footnote": "footnote",
    "vision_footnote": "footnote",
    "formula": "formula",
    "display_formula": "formula",
    "list": "list_item",
}


def paddle_elements(result: Dict[str, Any], scale: float) -> List[Dict[str, Any]]:
    """PaddleOCR-VL's `save_to_json` page (`parsing_res_list`, in reading order) as elements; its
    boxes are pixels of the image it read, `scale` pixels per point."""
    result = result.get("res", result)
    out = []
    blocks = result.get("parsing_res_list") or []
    for block in blocks:
        label = str(block.get("block_label") or "text")
        kind = _PADDLE_TYPES.get(label, "paragraph")
        content = str(block.get("block_content") or "")
        box = block.get("block_bbox")
        bbox = [float(v) / scale for v in box[:4]] if box and len(box) >= 4 else None
        if kind == "table":
            out.append(element("table", rows=html_table_rows(content), bbox=bbox))
        elif kind == "picture":
            out.append(element("picture", bbox=bbox))
        else:
            level = 1 if label == "doc_title" else 2 if label == "paragraph_title" else None
            out.append(element(kind, clean(re.sub(r"<[^>]+>", " ", content)), level, bbox=bbox))
    return out


_MD_PAGE = re.compile(r"^## Page (\d+)\s*$", re.M)
_MD_COMMENT = re.compile(r"<!--.*?-->", re.S)
_MD_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_MD_LIST = re.compile(r"^\s*(?:[-*+•]|\d+[.)])\s+(.*)$")
_MD_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_MD_HTML_TABLE = re.compile(r"<table.*?</table>", re.S | re.I)


def markdown_elements(markdown: str) -> List[Dict[str, Any]]:
    """Markdown (a page's part of legacy `pdf_to_md` output, or a model's) as elements: headings,
    list items, pipe and HTML tables, images; the rest paragraphs, one per blank-line block."""
    out: List[Dict[str, Any]] = []
    text = _MD_COMMENT.sub("", markdown)
    tables: Dict[str, List[List[str]]] = {}

    def keep_table(match: "re.Match[str]") -> str:
        key = f"\x00T{len(tables)}\x00"
        tables[key] = html_table_rows(match.group(0))
        return f"\n\n{key}\n\n"

    text = _MD_HTML_TABLE.sub(keep_table, text)
    for chunk in re.split(r"\n\s*\n", text):
        lines = [ln for ln in chunk.split("\n") if ln.strip()]
        if not lines:
            continue
        if lines[0].strip() in tables:
            out.append(element("table", rows=tables[lines[0].strip()]))
            continue
        if all(ln.strip().startswith("|") for ln in lines):
            rows = [
                [clean(c) for c in ln.strip().strip("|").split("|")]
                for ln in lines
                if not re.fullmatch(r"\s*\|?[\s:|-]+\|?\s*", ln)
            ]
            out.append(element("table", rows=rows))
            continue
        para: List[str] = []
        for line in lines:
            if _MD_IMAGE.search(line):
                out.append(element("picture"))
                line = _MD_IMAGE.sub("", line)
                if not line.strip():
                    continue
            heading = _MD_HEADING.match(line.strip())
            listed = _MD_LIST.match(line)
            if heading or listed:
                if para:
                    out.append(element("paragraph", lines_text(para)))
                    para = []
                if heading:
                    out.append(
                        element(
                            "heading", clean(heading.group(2).strip("# ")), len(heading.group(1))
                        )
                    )
                else:
                    out.append(element("list_item", clean(listed.group(1))))
            else:
                para.append(re.sub(r"[*_`]{1,3}", "", line))
        if para:
            out.append(element("paragraph", lines_text(para)))
    return out


def markdown_pages(markdown: str) -> Dict[int, List[Dict[str, Any]]]:
    """Legacy `pdf_to_md` output split at its `## Page N` headings."""
    parts = _MD_PAGE.split(markdown)
    return {int(parts[i]): markdown_elements(parts[i + 1]) for i in range(1, len(parts) - 1, 2)}


# ── tables ────────────────────────────────────────────────────────────────────


def _cells(rows: List[List[str]]) -> Counter:
    return Counter(c.casefold() for row in rows for c in row if c)


def table_agreement(
    ref_tables: List[List[List[str]]], hyp_tables: List[List[List[str]]]
) -> Dict[str, Any]:
    """Each reference table paired with the unpaired hypothesis table that shares most cell texts:
    shape equal (rows × columns of non-empty rows), and cell-text F1 over the pairs (cells unpaired
    on either side count as misses)."""
    free = list(range(len(hyp_tables)))
    shapes = 0
    common = n_ref = n_hyp = 0
    paired = 0
    for ref in ref_tables:
        ref_cells = _cells(ref)
        n_ref += sum(ref_cells.values())
        best, best_overlap = None, 0
        for index in free:
            overlap = sum((ref_cells & _cells(hyp_tables[index])).values())
            if overlap > best_overlap:
                best, best_overlap = index, overlap
        if best is None:
            continue
        free.remove(best)
        paired += 1
        common += best_overlap
        hyp = hyp_tables[best]
        if _shape(ref) == _shape(hyp):
            shapes += 1
    for index in range(len(hyp_tables)):
        n_hyp += sum(_cells(hyp_tables[index]).values())
    precision = common / n_hyp if n_hyp else 0.0
    recall = common / n_ref if n_ref else 0.0
    return {
        "tables_paired": paired,
        "table_shape_equal": shapes,
        "cell_f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
    }


def _shape(rows: List[List[str]]) -> Tuple[int, int]:
    kept = [row for row in rows if any(row)]
    return len(kept), max((len(row) for row in kept), default=0)


# ── pages ─────────────────────────────────────────────────────────────────────


def routed_pages(docproc: Dict[str, Any]) -> List[Tuple[Dict[str, Any], Dict[str, Any]]]:
    """Every page of a docproc with its routing entry, in page order. Since docproc 1.1 a page the ATR
    reads is in `metadata.routing.pages[]` only, not in `pages[]`; it comes back with no blocks."""
    pages = {int(page["pageNumber"]): page for page in docproc.get("pages") or []}
    routing = {
        int(entry["page"]): entry
        for entry in ((docproc.get("metadata") or {}).get("routing") or {}).get("pages") or []
    }
    return [
        (pages.get(number, {"pageNumber": number, "blocks": []}), routing.get(number, {}))
        for number in sorted(set(pages) | set(routing))
    ]


def text_layer(page: Dict[str, Any], entry: Dict[str, Any]) -> Optional[str]:
    """The page's text-layer verdict: the routing's (docproc 1.1), else the page's own (1.0)."""
    return entry.get("text_layer_verdict", page.get("textLayer"))


def goes_to_atr(page: Dict[str, Any], entry: Dict[str, Any]) -> bool:
    """Whether the page is the ATR's: routed `atr` (docproc 1.1), else `needsAtr` (1.0)."""
    return entry.get("route") == "atr" if entry else bool(page.get("needsAtr"))


def page_tier(
    page: Dict[str, Any], elements: List[Dict[str, Any]], entry: Optional[Dict[str, Any]] = None
) -> str:
    entry = entry or {}
    if text_layer(page, entry) != "digital" or goes_to_atr(page, entry):
        return "atr"
    kinds = {item["type"] for item in elements}
    if "table" in kinds and "picture" in kinds:
        return "mixed"
    if "table" in kinds:
        return "table"
    if "picture" in kinds:
        return "picture"
    return "text"


def sample_rows(rows: List[Dict[str, Any]], n: int, seed: int) -> List[Dict[str, Any]]:
    """`n` pages stratified by (document, tier): each stratum gets its share, at least one page,
    by a seeded shuffle; deterministic for a seed."""
    if n >= len(rows):
        return rows
    strata: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        strata[(row["file"], row["tier"])].append(row)
    rng = random.Random(seed)
    picked: List[Dict[str, Any]] = []
    total = len(rows)
    for key in sorted(strata):
        group = sorted(strata[key], key=lambda r: r["page_num"])
        rng.shuffle(group)
        share = max(1, round(n * len(group) / total))
        picked.extend(group[:share])
    rng.shuffle(picked)
    picked = picked[:n] if len(picked) > n else picked
    return sorted(picked, key=lambda r: (r["file"], r["page_num"]))


def cmd_pages(args: argparse.Namespace) -> int:
    run_dir = Path(args.run)
    docprocs = sorted(Path(args.docprocs).glob("*.docproc.json"))
    wanted = set(args.docs.split(",")) if args.docs else None
    pdfs = {doc_of(p.name): p for p in Path(args.pdfs).glob("*.pdf")} if args.pdfs else {}
    logger = _paradata(
        run_dir, {"mode": "e2e_bench pages", "sample": args.sample, "seed": args.seed}
    )
    rows: List[Dict[str, Any]] = []
    references: Dict[Tuple[str, int], Dict[str, Any]] = {}
    used: List[Path] = []
    for path in docprocs:
        doc = doc_of(path.name)
        if wanted is not None and doc not in wanted:
            continue
        if pdfs and doc not in pdfs:
            logger.log_skip(path.name, "no PDF of this docproc in --pdfs")
            continue
        used.append(path)
        for page, entry in routed_pages(_json(path)):
            number = int(page["pageNumber"])
            elements = docproc_elements(page)
            texts = page_texts(elements)
            tier = page_tier(page, elements, entry)
            counts = structure_counts(elements)
            rows.append(
                {
                    "file": doc,
                    "page_num": number,
                    "tier": tier,
                    "split": "test",
                    "text_layer": text_layer(page, entry),
                    "needs_atr": goes_to_atr(page, entry),
                    "body_words": len(words(texts["body"])),
                    "tables": counts["table"],
                    "pictures": counts["picture"],
                    "headings": counts["heading"],
                }
            )
            references[(doc, number)] = {
                "doc": doc,
                "page": number,
                "tier": tier,
                "width": page.get("width"),
                "height": page.get("height"),
                "texts": texts,
                "structure": counts,
                "tables": [item["rows"] for item in elements if item["type"] == "table"],
            }
    if not rows:
        print("e2e_bench pages: no docproc pages found", file=sys.stderr)
        return 2
    selected = sample_rows(rows, args.sample, args.seed) if args.sample else rows
    if args.include:
        # Pages a sample must hold whatever it draws (Dana's pages in a quick check).
        include = parse_focus(args.include)
        chosen = {(r["file"], r["page_num"]) for r in selected}
        extra = [
            r
            for r in rows
            if in_focus(include, r["file"], r["page_num"])
            and (r["file"], r["page_num"]) not in chosen
        ]
        selected = sorted(selected + extra, key=lambda r: (r["file"], r["page_num"]))
    if len(selected) < len(rows):
        logger.note_limit(
            "e2e_sample_pages",
            args.sample,
            "sampled",
            len(rows) - len(selected),
            f"stratified by document and tier, seed {args.seed}"
            + (f", with {args.include}" if args.include else ""),
        )
    _write_csv(run_dir / MANIFEST, selected, MANIFEST_FIELDS)
    written = [run_dir / MANIFEST]
    for row in selected:
        ref = references[(row["file"], row["page_num"])]
        if row["tier"] == "atr":
            continue
        base = run_dir / "reference" / page_rel(row["file"], row["page_num"], "")
        _write_json(base.with_name(base.name + ".json"), ref)
        _write_text(base.with_name(base.name + ".txt"), ref["texts"]["body"] + "\n")
        written += [base.with_name(base.name + ".json"), base.with_name(base.name + ".txt")]
    logger.add_input_files(*used, media_type="application/json")
    logger.add_output_files(*written)
    tiers = Counter(r["tier"] for r in selected)
    logger.set_parameter("tiers", dict(sorted(tiers.items())))
    logger.log_success("csv")
    logger.finalize(input_total=len(rows), processed_total=len(selected))
    print(
        f"e2e_bench pages: {len(selected)} of {len(rows)} page(s) → {run_dir / MANIFEST} ({dict(sorted(tiers.items()))})"
    )
    return 0


def read_manifest(run_dir: Path) -> List[Dict[str, Any]]:
    with open(run_dir / MANIFEST, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    for row in rows:
        row["page_num"] = int(row["page_num"])
    return rows


def manifest_pages(rows: List[Dict[str, Any]]) -> Dict[str, List[int]]:
    pages: Dict[str, List[int]] = defaultdict(list)
    for row in rows:
        pages[row["file"]].append(int(row["page_num"]))
    return {doc: sorted(set(numbers)) for doc, numbers in sorted(pages.items())}


def ranges(numbers: List[int]) -> List[Tuple[int, int]]:
    """[1, 2, 3, 7, 9, 10] → [(1, 3), (7, 7), (9, 10)]."""
    out: List[Tuple[int, int]] = []
    for number in sorted(set(numbers)):
        if out and number == out[-1][1] + 1:
            out[-1] = (out[-1][0], number)
        else:
            out.append((number, number))
    return out


# ── render ────────────────────────────────────────────────────────────────────


def cmd_render(args: argparse.Namespace) -> int:
    import pypdfium2  # noqa: PLC0415

    run_dir = Path(args.run)
    out_dir = run_dir / "images"
    rows = read_manifest(run_dir)
    written = 0
    for doc, numbers in manifest_pages(rows).items():
        pdf_path = Path(args.pdfs) / f"{doc}.pdf"
        pdf = pypdfium2.PdfDocument(str(pdf_path))
        try:
            for number in numbers:
                target = out_dir / f"{doc}-{number}.png"
                if target.exists() and not args.force:
                    continue
                image = pdf[number - 1].render(scale=args.scale).to_pil()
                target.parent.mkdir(parents=True, exist_ok=True)
                image.save(target)
                written += 1
        finally:
            pdf.close()
    _write_json(out_dir / "render.json", {"scale": args.scale, "naming": "<doc>-<page>.png"})
    print(f"e2e_bench render: {written} image(s) at scale {args.scale} → {out_dir}")
    return 0


# ── run ───────────────────────────────────────────────────────────────────────


def run_env(args: argparse.Namespace) -> Dict[str, str]:
    """The `DOCLING_*` settings of a run: the environment, overridden by the command line."""
    from api_util import digital_docling as dd  # noqa: PLC0415

    env = {k: v for k, v in os.environ.items() if k.startswith("DOCLING_")}
    for flag, name in (
        ("layout", dd.LAYOUT_ENV),
        ("table_mode", dd.TABLE_MODE_ENV),
        ("model", dd.VLM_MODEL_ENV),
        ("backend", dd.VLM_ENGINE_ENV),
        ("api_url", dd.VLM_API_URL_ENV),
        ("api_model", dd.VLM_API_MODEL_ENV),
        ("concurrency", dd.VLM_CONCURRENCY_ENV),
    ):
        value = getattr(args, flag, None)
        if value:
            env[name] = str(value)
    return env


def cmd_run(args: argparse.Namespace) -> int:
    from api_util import digital_docling as dd  # noqa: PLC0415
    from api_util.digital_ir import DigitalInputError  # noqa: PLC0415
    from atrium_limits import ContentLimitError  # noqa: PLC0415

    run_dir = Path(args.run)
    env = run_env(args)
    if args.engine == "docling":
        settings: Dict[str, Any] = dd.standard_settings(env)
        label = (
            args.label
            or f"docling-{settings['layout_model'].replace('layout_', '')}-{settings['table_mode']}"
        )
        components = [
            "docling",
            "docling-parse",
            dd.LAYOUT_PRESETS[settings["layout_model"]],
            "docling-tableformer",
        ]
    else:
        settings = dd.vlm_settings(env)
        label = args.label or settings["model"]
        preset = dd.VLM_PRESETS[settings["model"]]
        components = ["docling", "docling-parse", preset.component]
        if settings["engine"] in ("transformers", "vllm"):
            components.append(settings["engine"])
    out_dir = run_dir / "sources" / label
    rows = read_manifest(run_dir)
    if args.docs:
        rows = [r for r in rows if r["file"] in set(args.docs.split(","))]
    logger = _paradata(
        run_dir,
        {
            "mode": "e2e_bench run",
            "engine": args.engine,
            "label": label,
            **dd.recorded_settings(settings),
        },
    )
    failed: List[str] = []
    done = 0
    pdfs: List[Path] = []
    for doc, numbers in manifest_pages(rows).items():
        pdf_path = Path(args.pdfs) / f"{doc}.pdf"
        if not pdf_path.is_file():
            logger.log_skip(f"{doc}.pdf", "not in --pdfs")
            failed.append(f"{doc}: no PDF")
            continue
        pdfs.append(pdf_path)
        for start, end in ranges(numbers):
            target = out_dir / f"{doc}.p{start}-{end}.docling.json"
            _, run_path = dd.side_paths(str(target))
            if target.exists() and Path(run_path).exists() and not args.force:
                if _json(Path(run_path)).get("complete"):
                    continue
            started = time.monotonic()
            try:
                if args.engine == "docling":
                    result = dd.run_standard(str(pdf_path), settings, (start, end))
                    facts = dd.page_facts(result)
                    dd.write_side_files(
                        str(target),
                        result.document.export_to_dict(),
                        facts,
                        {
                            **dd.run_facts(settings, time.monotonic() - started, "docling"),
                            "complete": True,
                        },
                    )
                else:
                    dd.convert_with_docling_vlm(str(pdf_path), settings, (start, end), str(target))
                    _mark_complete(Path(run_path), True)
                done += end - start + 1
            except (ContentLimitError, DigitalInputError) as exc:
                _mark_complete(Path(run_path), False, str(exc))
                failed.append(f"{doc} p. {start}-{end}: {exc}")
            print(
                f"[e2e_bench] {label} {doc} p. {start}-{end}: {time.monotonic() - started:.1f} s",
                flush=True,
            )
    for name in components:
        logger.log_component(name)
    logger.add_input_files(*pdfs, media_type="application/pdf")
    if failed:
        logger.set_parameter("ranges_failed", len(failed))
        for line in failed:
            print(f"e2e_bench run: FAILED {line}", file=sys.stderr)
    logger.log_success("json", count=done)
    logger.finalize(
        input_total=sum(len(v) for v in manifest_pages(rows).values()), processed_total=done
    )
    print(f"e2e_bench run: {label}: {done} page(s) read, {len(failed)} range(s) failed → {out_dir}")
    return 1 if failed else 0


def _mark_complete(run_path: Path, complete: bool, error: str = "") -> None:
    data = _json(run_path) if run_path.exists() else {}
    data["complete"] = complete
    if error:
        data["error"] = error[:600]
    _write_json(run_path, data)


# ── collect ───────────────────────────────────────────────────────────────────


def parse_source(spec: str) -> Tuple[str, str, Path]:
    """`LABEL=KIND:PATH`."""
    if "=" not in spec or ":" not in spec.split("=", 1)[1]:
        raise argparse.ArgumentTypeError(f"--source {spec!r}: use LABEL=KIND:PATH")
    label, rest = spec.split("=", 1)
    kind, path = rest.split(":", 1)
    if kind not in SOURCE_KINDS:
        raise argparse.ArgumentTypeError(
            f"--source {spec!r}: KIND is one of {', '.join(SOURCE_KINDS)}"
        )
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", label):
        raise argparse.ArgumentTypeError(
            f"--source {spec!r}: LABEL of letters, digits, '_', '.', '-'"
        )
    return label, kind, Path(path)


def _facts(pages_path: Path) -> Dict[int, Dict[str, Any]]:
    if not pages_path.exists():
        return {}
    out = {}
    for line in pages_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            out[int(row["page"])] = row
    return out


def collect_source(
    kind: str, path: Path, wanted: Dict[str, List[int]], scale: Optional[float]
) -> Tuple[Dict[Tuple[str, int], Dict[str, Any]], List[Path]]:
    """Elements and facts per (doc, page) of one source, for the manifest's pages; the files read."""
    pages: Dict[Tuple[str, int], Dict[str, Any]] = {}
    read: List[Path] = []
    if kind == "docling-ir":
        for ir_path in sorted(path.glob("*.docling.json")):
            doc = doc_of(ir_path.name)
            if doc not in wanted:
                continue
            read.append(ir_path)
            stem = str(ir_path)[: -len(".json")]
            facts = _facts(Path(f"{stem}.pages.jsonl"))
            run_path = Path(f"{stem}.run.json")
            run = _json(run_path) if run_path.exists() else {}
            read_pages = docling_pages(_json(ir_path))
            # A page's cost: the run's wall time over the pages it read (Docling gives every page
            # of a batch the batch's generation time, so that is no page's own).
            per_page = (
                float(run["seconds"]) / len(read_pages)
                if run.get("seconds") and read_pages
                else None
            )
            for number, elements in read_pages.items():
                if number in wanted[doc]:
                    page_facts = dict(facts.get(number, {}))
                    page_facts["seconds"] = round(per_page, 3) if per_page is not None else None
                    pages[(doc, number)] = {
                        "elements": elements,
                        "facts": page_facts,
                        "run": run.get("settings"),
                    }
    elif kind == "docproc":
        for dp_path in sorted(path.glob("*.docproc.json")):
            doc = doc_of(dp_path.name)
            if doc not in wanted:
                continue
            read.append(dp_path)
            for page, _entry in routed_pages(_json(dp_path)):
                number = int(page["pageNumber"])
                if number in wanted[doc]:
                    pages[(doc, number)] = {"elements": docproc_elements(page), "facts": {}}
    elif kind == "paddleocr-vl":
        if scale is None:
            render = path / "render.json"
            scale = float(_json(render)["scale"]) if render.exists() else None
        if not scale:
            raise SystemExit(
                "e2e_bench collect: paddleocr-vl needs --scale (the images' pixels per point)"
            )
        for res_path in sorted(path.rglob("*_res.json")):
            match = re.fullmatch(r"(.+)-(\d+)_res\.json", res_path.name)
            if not match:
                continue
            doc, number = match.group(1), int(match.group(2))
            if doc in wanted and number in wanted[doc]:
                read.append(res_path)
                pages[(doc, number)] = {
                    "elements": paddle_elements(_json(res_path), scale),
                    "facts": {},
                }
    elif kind == "markdown":
        for md_path in sorted(path.glob("*.md")):
            doc = doc_of(md_path.name)
            if doc not in wanted:
                continue
            read.append(md_path)
            for number, elements in markdown_pages(md_path.read_text(encoding="utf-8")).items():
                if number in wanted[doc]:
                    pages[(doc, number)] = {"elements": elements, "facts": {}}
    return pages, read


def cmd_collect(args: argparse.Namespace) -> int:
    run_dir = Path(args.run)
    wanted = manifest_pages(read_manifest(run_dir))
    status = 0
    for spec in args.source:
        label, kind, path = parse_source(spec)
        logger = _paradata(run_dir, {"mode": "e2e_bench collect", "label": label, "kind": kind})
        pages, read = collect_source(kind, path, wanted, args.scale)
        out_dir = run_dir / "collected" / label
        written: List[Path] = []
        for (doc, number), data in sorted(pages.items()):
            base = out_dir / page_rel(doc, number, "")
            texts = page_texts(data["elements"])
            _write_json(base.with_name(base.name + ".json"), {"doc": doc, "page": number, **data})
            _write_text(base.with_name(base.name + ".txt"), texts["body"] + "\n")
            written += [base.with_name(base.name + ".json"), base.with_name(base.name + ".txt")]
        expected = sum(len(v) for v in wanted.values())
        _write_json(
            out_dir / "source.json",
            {"label": label, "kind": kind, "pages": len(pages), "expected": expected},
        )
        logger.add_input_files(*read)
        logger.add_output_files(*written)
        logger.log_success("json", count=len(pages))
        logger.finalize(input_total=expected, processed_total=len(pages))
        print(
            f"e2e_bench collect: {label} ({kind}): {len(pages)} of {expected} page(s) → {out_dir}"
        )
        if not pages:
            status = 1
    return status


# ── score ─────────────────────────────────────────────────────────────────────

PAGE_FIELDS = [
    "source",
    "file",
    "page_num",
    "tier",
    "status",
    "cer",
    "ned",
    "cer_nodia",
    "edits",
    "ref_chars",
    "ref_words",
    "hyp_words",
    "words_missing",
    "word_recall",
    "word_precision",
    "words_absent",
    "words_absent_diacritic",
    *[f"{k}" for k in STRUCTURE],
    *[f"ref_{k}" for k in STRUCTURE],
    "ref_tables_n",
    "tables_paired",
    "table_shape_equal",
    "cell_f1",
    "tokens",
    "seconds",
    "stop_reason",
    "boxes",
]

SUMMARY_FIELDS = [
    "source",
    "tier",
    "pages",
    "pages_scored",
    "pages_missing",
    "pages_incomplete",
    "cer_all",
    "cer_mean",
    "cer_median",
    "ned_mean",
    "cer_nodia_mean",
    "word_recall",
    "word_precision",
    "words_missing",
    "words_absent_per_1k",
    "words_absent_diacritic_per_1k",
    *[f"{k}" for k in STRUCTURE],
    *[f"ref_{k}" for k in STRUCTURE],
    "tables_paired",
    "table_shape_equal",
    "cell_f1_mean",
    "seconds_per_page",
    "tokens_per_page",
    "boxed_share",
]


def score_page(
    ref: Optional[Dict[str, Any]], data: Optional[Dict[str, Any]], tier: str
) -> Dict[str, Any]:
    """One source's page against the reference (None on an `atr` page: only its cost and counts)."""
    if data is None:
        return {"status": "missing"}
    elements = data["elements"]
    facts = data.get("facts") or {}
    row: Dict[str, Any] = {
        "tokens": facts.get("tokens"),
        "seconds": facts.get("seconds"),
        "stop_reason": facts.get("stop_reason"),
        "boxes": any(item.get("bbox") for item in elements),
        **structure_counts(elements),
    }
    row["status"] = "incomplete" if facts.get("stop_reason") in INCOMPLETE else "ok"
    if ref is None or tier == "atr":
        row["status"] = "unscored" if row["status"] == "ok" else row["status"]
        return row
    texts = page_texts(elements)
    layer = " ".join(ref["texts"][k] for k in ("body", "furniture", "picture_text"))
    row.update(char_scores(ref["texts"]["body"], texts["body"]))
    row.update(word_scores(ref["texts"]["body"], texts["body"], layer))
    row.update({f"ref_{k}": v for k, v in ref["structure"].items()})
    row["ref_tables_n"] = len(ref["tables"])
    if ref["tables"]:
        row.update(
            table_agreement(
                ref["tables"], [item["rows"] for item in elements if item["type"] == "table"]
            )
        )
    return row


def _mean(values: List[float]) -> Optional[float]:
    return sum(values) / len(values) if values else None


def summarise(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    scored = [r for r in rows if r.get("status") in ("ok", "incomplete") and "cer" in r]
    present = [r for r in rows if r.get("status") != "missing"]
    ref_words = sum(int(r.get("ref_words") or 0) for r in scored)
    hyp_words = sum(int(r.get("hyp_words") or 0) for r in scored)
    missing_words = sum(int(r.get("words_missing") or 0) for r in scored)
    common = ref_words - missing_words
    edits = sum(int(r.get("edits") or 0) for r in scored)
    ref_chars = sum(int(r.get("ref_chars") or 0) for r in scored)
    out: Dict[str, Any] = {
        "pages": len(rows),
        "pages_scored": len(scored),
        "pages_missing": sum(1 for r in rows if r.get("status") == "missing"),
        "pages_incomplete": sum(1 for r in rows if r.get("status") == "incomplete"),
        "cer_all": edits / ref_chars if ref_chars else None,
        "cer_mean": _mean([r["cer"] for r in scored]),
        "cer_median": statistics.median([r["cer"] for r in scored]) if scored else None,
        "ned_mean": _mean([r["ned"] for r in scored]),
        "cer_nodia_mean": _mean([r["cer_nodia"] for r in scored]),
        "word_recall": common / ref_words if ref_words else None,
        "word_precision": common / hyp_words if hyp_words else None,
        "words_missing": missing_words,
        "words_absent_per_1k": 1000
        * sum(int(r.get("words_absent") or 0) for r in scored)
        / hyp_words
        if hyp_words
        else None,
        "words_absent_diacritic_per_1k": 1000
        * sum(int(r.get("words_absent_diacritic") or 0) for r in scored)
        / hyp_words
        if hyp_words
        else None,
        "tables_paired": sum(int(r.get("tables_paired") or 0) for r in scored),
        "table_shape_equal": sum(int(r.get("table_shape_equal") or 0) for r in scored),
        "cell_f1_mean": _mean([r["cell_f1"] for r in scored if r.get("ref_tables_n")]),
        "seconds_per_page": _mean(
            [float(r["seconds"]) for r in present if r.get("seconds") is not None]
        ),
        "tokens_per_page": _mean(
            [float(r["tokens"]) for r in present if r.get("tokens") is not None]
        ),
        "boxed_share": _mean([1.0 if r.get("boxes") else 0.0 for r in present]),
    }
    for kind in STRUCTURE:
        out[kind] = sum(int(r.get(kind) or 0) for r in present)
        out[f"ref_{kind}"] = sum(int(r.get(f"ref_{kind}") or 0) for r in scored)
    return out


def _fmt(value: Any, kind: str = "") -> str:
    if value is None:
        return "—"
    if kind == "pct":
        return f"{100 * value:.1f} %"
    if kind == "f3":
        return f"{value:.3f}"
    if kind == "f1":
        return f"{value:.1f}"
    return str(value)


def render_report(summary: List[Dict[str, Any]], labels: List[str], meta: Dict[str, Any]) -> str:
    """`report.md`: counts and rates only, deterministic (no timestamps; paradata carry the time)."""
    overall = {r["source"]: r for r in summary if r["tier"] == "all"}
    lines = [
        "# End-to-end models against the light engine",
        "",
        f"{meta['pages']} page(s) of {meta['docs']} document(s) in the manifest; "
        f"{meta['reference_pages']} with a trusted text layer are scored, the {meta['atr_pages']} the ATR reads are not "
        "(OCR is AMČR's). The reference is the text layer as the light engine reads it; the structure "
        "columns are agreement with the light engine, not accuracy. Distances: "
        f"{meta['distance']}.",
        "",
        "## Text (pages with a trusted text layer)",
        "",
        "| source | scored | missing | stopped short | CER, all characters | CER mean | CER median | CER, no diacritics | NED | word recall | word precision | words missing | absent words / 1k | of them, a letter's accent / 1k |",
        "|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|",
    ]
    for label in labels:
        r = overall.get(label)
        if not r:
            continue
        lines.append(
            f"| {label} | {r['pages_scored']} | {r['pages_missing']} | {r['pages_incomplete']} | "
            f"{_fmt(r['cer_all'], 'pct')} | {_fmt(r['cer_mean'], 'pct')} | {_fmt(r['cer_median'], 'pct')} | "
            f"{_fmt(r['cer_nodia_mean'], 'pct')} | "
            f"{_fmt(r['ned_mean'], 'f3')} | {_fmt(r['word_recall'], 'pct')} | {_fmt(r['word_precision'], 'pct')} | "
            f"{r['words_missing']} | {_fmt(r['words_absent_per_1k'], 'f1')} | "
            f"{_fmt(r['words_absent_diacritic_per_1k'], 'f1')} |"
        )
    lines += [
        "",
        "## Structure (all pages of the manifest; the reference's counts on scored pages in brackets)",
        "",
        "| source | "
        + " | ".join(STRUCTURE)
        + " | tables paired | same shape | cell F1 | pages with boxes |",
        "|---|" + "--:|" * (len(STRUCTURE) + 4),
    ]
    for label in labels:
        r = overall.get(label)
        if not r:
            continue
        counts = " | ".join(f"{r[k]} ({r[f'ref_{k}']})" for k in STRUCTURE)
        lines.append(
            f"| {label} | {counts} | {r['tables_paired']} | {r['table_shape_equal']} | "
            f"{_fmt(r['cell_f1_mean'], 'f3')} | {_fmt(r['boxed_share'], 'pct')} |"
        )
    lines += [
        "",
        "## Cost",
        "",
        "Seconds are a run's wall time over the pages it read (loading the model included); tokens are the "
        "model's reply.",
        "",
        "| source | seconds / page | tokens / page |",
        "|---|--:|--:|",
    ]
    for label in labels:
        r = overall.get(label)
        if r:
            lines.append(
                f"| {label} | {_fmt(r['seconds_per_page'], 'f1')} | {_fmt(r['tokens_per_page'], 'f1')} |"
            )
    lines += [
        "",
        "## Word recall by tier",
        "",
        "| source | " + " | ".join(TIERS[:-1]) + " |",
        "|---|" + "--:|" * (len(TIERS) - 1),
    ]
    by = {(r["source"], r["tier"]): r for r in summary}
    for label in labels:
        cells = [_fmt((by.get((label, t)) or {}).get("word_recall"), "pct") for t in TIERS[:-1]]
        lines.append(f"| {label} | " + " | ".join(cells) + " |")
    lines.append("")
    return "\n".join(lines)


FOCUS_FIELDS = [
    "source",
    "file",
    "page_num",
    "tier",
    "status",
    "cer",
    "word_recall",
    "word_precision",
    "words_absent",
    *STRUCTURE,
    *[f"ref_{k}" for k in STRUCTURE],
    "tables_paired",
    "table_shape_equal",
    "cell_f1",
    "stop_reason",
]
DOCUMENT_FIELDS = [
    "source",
    "family",
    "file",
    "pages",
    "pages_scored",
    "pages_missing",
    "pages_incomplete",
    "cer_all",
    "cer_mean",
    "word_recall",
    "word_precision",
    "words_missing",
    "words_absent_per_1k",
    *STRUCTURE,
    *[f"ref_{k}" for k in STRUCTURE],
    "table_shape_equal",
    "cell_f1_mean",
    "seconds_per_page",
]
RANKING_FIELDS = [
    "family",
    "rank",
    "source",
    "complete",
    "pages_missing",
    "pages_incomplete",
    "word_f1",
    "cell_f1_mean",
    "cer_all",
    "seconds_per_page",
]
#: The family of a source the families file does not name.
UNASSIGNED = "unassigned"
#: Families that are never "best": the reference itself, and docprocs whose text is the light engine's.
UNRANKED = frozenset({"reference", "mapped"})


def parse_focus(spec: str) -> Dict[str, Optional[set]]:
    """`"CTX201900002:25,30 CTX202000362:all"` → {doc: {25, 30}, doc: None (every page)}; ranges as `3-7`."""
    out: Dict[str, Optional[set]] = {}
    for item in (spec or "").split():
        doc, _, pages = item.partition(":")
        if not doc:
            continue
        if pages in ("", "all"):
            out[doc] = None
            continue
        numbers: set = set()
        for part in pages.split(","):
            first, _, last = part.partition("-")
            if not first.strip().isdigit() or (last and not last.strip().isdigit()):
                raise argparse.ArgumentTypeError(f"--focus {item!r}: pages as 25,30 or 3-7 or all")
            numbers.update(range(int(first), int(last or first) + 1))
        out[doc] = numbers
    return out


def in_focus(focus: Dict[str, Optional[set]], doc: str, page: int) -> bool:
    if doc not in focus:
        return False
    return focus[doc] is None or page in focus[doc]


def read_families(path: Optional[str]) -> Dict[str, str]:
    """`label<TAB>family` lines (`#` comments and blank lines ignored)."""
    if not path:
        return {}
    families: Dict[str, str] = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) != 2:
            raise argparse.ArgumentTypeError(f"--families: `label family` per line, not {line!r}")
        families[parts[0]] = parts[1]
    return families


def word_f1(row: Dict[str, Any]) -> Optional[float]:
    recall, precision = row.get("word_recall"), row.get("word_precision")
    if recall in (None, "") or precision in (None, ""):
        return None
    recall, precision = float(recall), float(precision)
    return 2 * recall * precision / (recall + precision) if recall + precision else 0.0


def rank_sources(
    summary: List[Dict[str, Any]], families: Dict[str, str]
) -> Tuple[List[Dict[str, Any]], Dict[str, str]]:
    """The sources of each family, best first, and the best of each family.

    The keys, in order: every page of the manifest read (none missing, none stopped short); word F1 on
    the pages with a trusted text layer, higher first; table cell F1, higher first; the CER over all
    characters (`cer_all`: one short page cannot outweigh the rest), lower first;
    seconds per page, lower first; the label. A source that is not complete is never a family's best.
    The `reference` and `mapped` families are listed, never ranked."""

    def num(value: Any, default: float) -> float:
        return default if value in (None, "") else float(value)

    rows = []
    for row in summary:
        if row.get("tier") != "all":
            continue
        family = families.get(row["source"], UNASSIGNED)
        missing = int(num(row.get("pages_missing"), 0))
        incomplete = int(num(row.get("pages_incomplete"), 0))
        rows.append(
            {
                "family": family,
                "source": row["source"],
                "complete": missing == 0 and incomplete == 0,
                "pages_missing": missing,
                "pages_incomplete": incomplete,
                "word_f1": word_f1(row),
                "cell_f1_mean": None
                if row.get("cell_f1_mean") in (None, "")
                else float(row["cell_f1_mean"]),
                "cer_all": None if row.get("cer_all") in (None, "") else float(row["cer_all"]),
                "seconds_per_page": None
                if row.get("seconds_per_page") in (None, "")
                else float(row["seconds_per_page"]),
            }
        )

    def key(r: Dict[str, Any]) -> Tuple:
        return (
            not r["complete"],
            -(r["word_f1"] if r["word_f1"] is not None else -1.0),
            -(r["cell_f1_mean"] if r["cell_f1_mean"] is not None else -1.0),
            r["cer_all"] if r["cer_all"] is not None else float("inf"),
            r["seconds_per_page"] if r["seconds_per_page"] is not None else float("inf"),
            r["source"],
        )

    ranking: List[Dict[str, Any]] = []
    best: Dict[str, str] = {}
    for family in sorted({r["family"] for r in rows}):
        members = sorted((r for r in rows if r["family"] == family), key=key)
        for position, row in enumerate(members, start=1):
            row["rank"] = position if family not in UNRANKED else ""
            ranking.append(row)
        if family not in UNRANKED and members and members[0]["complete"]:
            best[family] = members[0]["source"]
    return ranking, best


def render_ranking(ranking: List[Dict[str, Any]], best: Dict[str, str]) -> str:
    lines = [
        "## Best per family",
        "",
        "Within a family: every page read first (none missing or stopped short), then word F1 on the pages with a "
        "trusted text layer, table cell F1, the CER over all characters and seconds per page. A family whose sources "
        "all miss or stop on a "
        "page has no best.",
        "",
        "| family | rank | source | complete | word F1 | cell F1 | CER, all characters | seconds / page |",
        "|---|--:|---|---|--:|--:|--:|--:|",
    ]
    for r in ranking:
        mark = " **(best)**" if best.get(r["family"]) == r["source"] else ""
        lines.append(
            f"| {r['family']} | {r['rank']} | {r['source']}{mark} | {'yes' if r['complete'] else 'no'} | "
            f"{_fmt(r['word_f1'], 'pct')} | {_fmt(r['cell_f1_mean'], 'f3')} | {_fmt(r['cer_all'], 'pct')} | "
            f"{_fmt(r['seconds_per_page'], 'f1')} |"
        )
    lines.append("")
    return "\n".join(lines)


def render_focus(rows: List[Dict[str, Any]], labels: List[str]) -> str:
    """The pages of interest, per document and source: counts only."""
    lines = [
        "## Pages of interest",
        "",
        "Per document, each source over the pages named: pages read, word recall, absent words and the structure "
        "beside the light engine's (in brackets). One row per page and source is in `scores/focus.csv`.",
        "",
        "| document | pages | source | read | word recall | absent words | headings | tables | same shape | pictures |",
        "|---|--:|---|--:|--:|--:|--:|--:|--:|--:|",
    ]
    for doc in sorted({r["file"] for r in rows}):
        for label in labels:
            mine = [r for r in rows if r["file"] == doc and r["source"] == label]
            if not mine:
                continue
            read = [r for r in mine if r.get("status") != "missing"]
            scored = [r for r in read if "cer" in r]
            ref_words = sum(int(r.get("ref_words") or 0) for r in scored)
            missing = sum(int(r.get("words_missing") or 0) for r in scored)
            recall = (ref_words - missing) / ref_words if ref_words else None
            total = {k: sum(int(r.get(k) or 0) for r in read) for k in STRUCTURE}
            ref = {k: sum(int(r.get(f"ref_{k}") or 0) for r in scored) for k in STRUCTURE}
            lines.append(
                f"| {doc} | {len(mine)} | {label} | {len(read)} | {_fmt(recall, 'pct')} | "
                f"{sum(int(r.get('words_absent') or 0) for r in scored)} | {total['heading']} ({ref['heading']}) | "
                f"{total['table']} ({ref['table']}) | {sum(int(r.get('table_shape_equal') or 0) for r in scored)} | "
                f"{total['picture']} ({ref['picture']}) |"
            )
    lines.append("")
    return "\n".join(lines)


def cmd_score(args: argparse.Namespace) -> int:
    run_dir = Path(args.run)
    manifest = read_manifest(run_dir)
    collected = run_dir / "collected"
    labels = (
        args.sources.split(",")
        if args.sources
        else sorted(p.name for p in collected.iterdir() if p.is_dir())
    )
    logger = _paradata(
        run_dir,
        {
            "mode": "e2e_bench score",
            "sources": labels,
            "distance": distance_backend(),
            "focus": args.focus or "",
        },
    )
    page_rows: List[Dict[str, Any]] = []
    read: List[Path] = []
    for label in labels:
        for entry in manifest:
            doc, number, tier = entry["file"], entry["page_num"], entry["tier"]
            ref_path = run_dir / "reference" / page_rel(doc, number, ".json")
            ref = _json(ref_path) if ref_path.exists() else None
            data_path = collected / label / page_rel(doc, number, ".json")
            data = _json(data_path) if data_path.exists() else None
            if data is not None:
                read.append(data_path)
            row = score_page(ref, data, tier)
            page_rows.append(
                {"source": label, "file": doc, "page_num": number, "tier": tier, **row}
            )
    summary: List[Dict[str, Any]] = []
    for label in labels:
        mine = [r for r in page_rows if r["source"] == label]
        summary.append({"source": label, "tier": "all", **summarise(mine)})
        for tier in TIERS:
            part = [r for r in mine if r["tier"] == tier]
            if part:
                summary.append({"source": label, "tier": tier, **summarise(part)})
    scores = run_dir / "scores"
    families = read_families(args.families)
    focus = parse_focus(args.focus) if args.focus else {}
    documents = []
    for label in labels:
        for doc in sorted({e["file"] for e in manifest}):
            mine = [r for r in page_rows if r["source"] == label and r["file"] == doc]
            documents.append(
                {
                    "source": label,
                    "family": families.get(label, UNASSIGNED),
                    "file": doc,
                    **summarise(mine),
                }
            )
    focus_rows = [r for r in page_rows if in_focus(focus, r["file"], r["page_num"])]
    ranking, best = rank_sources(summary, families)
    _write_csv(scores / "pages.csv", page_rows, PAGE_FIELDS)
    _write_csv(scores / "summary.csv", summary, SUMMARY_FIELDS)
    _write_csv(scores / "per_document.csv", documents, DOCUMENT_FIELDS)
    _write_csv(scores / "ranking.csv", ranking, RANKING_FIELDS)
    _write_json(scores / "best.json", best)
    if focus:
        _write_csv(scores / "focus.csv", focus_rows, FOCUS_FIELDS)
    meta = {
        "pages": len(manifest),
        "docs": len({e["file"] for e in manifest}),
        "reference_pages": sum(1 for e in manifest if e["tier"] != "atr"),
        "atr_pages": sum(1 for e in manifest if e["tier"] == "atr"),
        "distance": distance_backend(),
    }
    report = render_report(summary, labels, meta)
    if families:
        report += "\n" + render_ranking(ranking, best)
    if focus_rows:
        report += "\n" + render_focus(focus_rows, labels)
    _write_text(run_dir / "report.md", report)
    logger.add_input_files(*read)
    written = [
        scores / name
        for name in ("pages.csv", "summary.csv", "per_document.csv", "ranking.csv", "best.json")
    ]
    if focus:
        written.append(scores / "focus.csv")
    logger.add_output_files(*written, run_dir / "report.md")
    logger.log_success("csv", count=2)
    logger.log_success("md")
    logger.finalize(input_total=len(manifest) * len(labels), processed_total=len(page_rows))
    print(
        f"e2e_bench score: {len(labels)} source(s) × {len(manifest)} page(s) → {run_dir / 'report.md'}"
    )
    return 0


def cmd_rank(args: argparse.Namespace) -> int:
    """The ranking of `score --families`, again, without scoring: from `scores/summary.csv`."""
    run_dir = Path(args.run)
    with open(run_dir / "scores" / "summary.csv", newline="", encoding="utf-8") as fh:
        summary = list(csv.DictReader(fh))
    ranking, best = rank_sources(summary, read_families(args.families))
    _write_csv(run_dir / "scores" / "ranking.csv", ranking, RANKING_FIELDS)
    _write_json(run_dir / "scores" / "best.json", best)
    for family in sorted({r["family"] for r in ranking}):
        print(f"e2e_bench rank: {family}: {best.get(family, '— (none complete or not ranked)')}")
    return 0


# ── CLI ───────────────────────────────────────────────────────────────────────


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="e2e_bench.py",
        description="End-to-end PDF models against the light engine (atrium-digital-convert#5).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("pages", help="the manifest and the reference, from the light docprocs")
    p.add_argument(
        "--docprocs", required=True, help="folder of <doc>.docproc.json from --engine light"
    )
    p.add_argument(
        "--pdfs", default=None, help="folder of <doc>.pdf; docprocs without a PDF are skipped"
    )
    p.add_argument("--run", required=True, help="the run directory")
    p.add_argument("--docs", default=None, help="comma-separated doc ids (default: all)")
    p.add_argument(
        "--sample",
        type=int,
        default=0,
        help="pages to sample, stratified by document and tier (0: all)",
    )
    p.add_argument("--seed", type=int, default=5)
    p.add_argument(
        "--include",
        default=None,
        help='pages a sample always holds, e.g. "CTX201900002:25,30" (the syntax of score --focus)',
    )
    p.set_defaults(func=cmd_pages)

    p = sub.add_parser("render", help="the manifest's pages as PNG")
    p.add_argument("--pdfs", required=True)
    p.add_argument("--run", required=True)
    p.add_argument("--scale", type=float, default=2.0, help="pixels per point (2.0: 144 DPI)")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_render)

    p = sub.add_parser(
        "run", help="the manifest's pages through Docling (a layout preset or a VLM)"
    )
    p.add_argument("--pdfs", required=True)
    p.add_argument("--run", required=True)
    p.add_argument("--engine", choices=("docling", "docling-vlm"), required=True)
    p.add_argument("--label", default=None, help="the source's name (default: the preset)")
    p.add_argument("--layout", default=None, help="docling: DOCLING_LAYOUT_MODEL")
    p.add_argument("--table-mode", default=None, help="docling: DOCLING_TABLE_MODE")
    p.add_argument("--model", default=None, help="docling-vlm: DOCLING_VLM_MODEL")
    p.add_argument(
        "--backend", default=None, help="docling-vlm: DOCLING_VLM_ENGINE (transformers, vllm, api)"
    )
    p.add_argument("--api-url", default=None, help="docling-vlm: DOCLING_VLM_API_URL")
    p.add_argument(
        "--api-model", default=None, help="docling-vlm: DOCLING_VLM_API_MODEL (the served name)"
    )
    p.add_argument("--concurrency", default=None, help="docling-vlm: DOCLING_VLM_CONCURRENCY")
    p.add_argument("--docs", default=None, help="comma-separated doc ids (default: the manifest's)")
    p.add_argument("--force", action="store_true", help="read ranges again that are complete")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("collect", help="normalise sources into elements per page")
    p.add_argument("--run", required=True)
    p.add_argument(
        "--source",
        action="append",
        required=True,
        help=f"LABEL=KIND:PATH, KIND one of {', '.join(SOURCE_KINDS)}; repeatable",
    )
    p.add_argument(
        "--scale",
        type=float,
        default=None,
        help="paddleocr-vl: pixels per point of the images it read",
    )
    p.set_defaults(func=cmd_collect)

    p = sub.add_parser("score", help="score the collected sources; write scores/ and report.md")
    p.add_argument("--run", required=True)
    p.add_argument(
        "--sources", default=None, help="comma-separated labels (default: all collected)"
    )
    p.add_argument(
        "--families",
        default=None,
        help="a file of `label family` lines: per-document rows and the best per family (ranking.csv, best.json)",
    )
    p.add_argument(
        "--focus",
        default=None,
        help='pages of interest, e.g. "CTX201900002:25,30 CTX202000362:all": focus.csv and a report section',
    )
    p.set_defaults(func=cmd_score)

    p = sub.add_parser("rank", help="the best per family again, from scores/summary.csv")
    p.add_argument("--run", required=True)
    p.add_argument("--families", required=True, help="a file of `label family` lines")
    p.set_defaults(func=cmd_rank)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except argparse.ArgumentTypeError as exc:
        parser.error(str(exc))
    except RuntimeError as exc:  # a missing dependency or a bad DOCLING_* setting: advice
        print(f"e2e_bench: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
