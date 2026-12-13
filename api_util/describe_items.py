"""api_util/describe_items.py — the `items` layer: the content items of one document (research branch).

Impresso keeps two layers: physical pages (regions, lines, tokens with coordinates) and logical content items that
point into them. Since atrium-project#84 the physical layer here is the stored docproc (`atr/docproc-json`); this
module builds the logical one from it and its record (`atrium/document-json`):

* every page of the record is an item, `<doc_id>:p<page_index>`, the page being the unit of information;
* every docproc block heads an item, `<doc_id>:<block id>`, unless it belongs to another one: a block nested in
  another (`parent`) joins it, unless it is a caption, and a block continuing one on a previous page
  (`continuedFrom`) joins that one, so a table over three pages is one item;
* an item's type comes from its head block's docproc type and, for a picture, from the category
  page-classification gave its page (`schemas/describe/content-item-type.json`); never from its text;
* an item lists its docproc blocks and its record lines (the record's line key, `page` and `line`), and, with the
  TEITOK file, its sentences (`<s>` ids); a caption and its picture or table are linked both ways.

Nothing is dropped: every line of the record and every block of the docproc lands in exactly one item, and a
record that names a block the docproc does not have is refused (`LayerInputError`, `layer_inputs_mismatch`),
since its lines would otherwise belong to nothing. Content only: no run data (atrium-project#84 §2).
"""

from __future__ import annotations

import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_DIR = REPO_ROOT / "schemas" / "describe"
SCHEME_PATH = SCHEMA_DIR / "content-item-type.json"

#: The causes a layer's inputs are refused with (the service's 422 `cause`, `reason: null`).
MISSING = "layer_inputs_missing"
INVALID = "layer_inputs_invalid"
MISMATCH = "layer_inputs_mismatch"
UNKNOWN_LAYER = "unknown_layer"

#: Line categories whose text is judged (the page score's lines, `quality.mean`).
JUDGED = ("Clear", "Noisy", "Trash")


class LayerInputError(ValueError):
    """A layer's inputs are missing, cannot be read, or do not belong together. `cause` is one of
    `layer_inputs_missing`, `layer_inputs_invalid`, `layer_inputs_mismatch`, `unknown_layer`."""

    def __init__(self, cause: str, detail: str) -> None:
        super().__init__(detail)
        self.cause = cause
        self.detail = detail


@lru_cache(maxsize=1)
def load_scheme() -> Dict[str, Any]:
    """The `content-item-type` scheme (`schemas/describe/content-item-type.json`)."""
    return json.loads(SCHEME_PATH.read_text(encoding="utf-8"))


def concept_uri(notation: str) -> str:
    """The research URI of a content-item type, as `atrium_vocab.concept_uri` would mint it."""
    import atrium_vocab  # noqa: PLC0415  (vendored, repo root)

    return atrium_vocab.concept_uri("content-item-type", notation)


def page_item_id(doc_id: str, page_index: int) -> str:
    return f"{doc_id}:p{page_index}"


def block_item_id(doc_id: str, block_id: str) -> str:
    return f"{doc_id}:{block_id}"


def line_runs(keys: Iterable[Tuple[str, int]]) -> List[Dict[str, Any]]:
    """Record line keys, in the order given, as runs of consecutive lines of one page."""
    runs: List[Dict[str, Any]] = []
    for page, line in keys:
        if runs and runs[-1]["page"] == page and runs[-1]["to"] + 1 == line:
            runs[-1]["to"] = line
        else:
            runs.append({"page": page, "from": line, "to": line})
    return runs


def run_keys(runs: Iterable[Mapping[str, Any]]) -> List[Tuple[str, int]]:
    """The line keys of `line_runs()` again."""
    return [(r["page"], n) for r in runs for n in range(int(r["from"]), int(r["to"]) + 1)]


# ── TEITOK ───────────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Sentence:
    """One `<s>` of a TEITOK file: its local id, the page it starts on and its text."""

    sid: str
    page_index: int
    page_label: str
    text: str


def read_teitok_sentences(source: Any) -> Tuple[Optional[str], List[Sentence]]:
    """`(title, sentences)` of a TEITOK file (a path or its bytes), sentences in document order.

    The page of a sentence is the `<pb>` in force where it starts: the k-th `<pb>` of the document opens page k
    (`page_label` is its `n`). Uses the vendored reader's own parsing and sentence text
    (`api_util/teitok_read.py`), unchanged."""
    from api_util import teitok_read  # noqa: PLC0415

    try:
        if isinstance(source, (bytes, bytearray)):
            text, _ = teitok_read.fix_name_close_tags(bytes(source).decode("utf-8"))
            root = ET.fromstring(text)
        else:
            root = teitok_read.parse_teitok(source)
    except (ET.ParseError, UnicodeDecodeError) as exc:
        raise LayerInputError(INVALID, f"the TEITOK file cannot be read: {exc}") from exc
    title = None
    for el in root.iter():
        if _local(el.tag) == "title" and (el.text or "").strip():
            title = el.text.strip()
            break
    sentences: List[Sentence] = []
    page_index, label = 0, ""
    seen = set()

    def walk(el: ET.Element) -> None:
        nonlocal page_index, label
        tag = _local(el.tag)
        if tag in ("teiHeader", "facsimile", "standOff"):
            return
        if tag == "pb":
            page_index += 1
            label = el.get("n") or str(page_index)
            return
        if tag == "s":
            sid = el.get("id") or el.get("{http://www.w3.org/XML/1998/namespace}id")
            if not sid:
                raise LayerInputError(INVALID, "a TEITOK <s> has no id")
            if sid in seen:
                raise LayerInputError(INVALID, f"the TEITOK file has two <s id={sid!r}>")
            seen.add(sid)
            sentences.append(
                Sentence(sid, max(page_index, 1), label or "1", teitok_read.sentence_text(el))
            )
            # A <pb> inside the sentence opens the next page for what follows it.
            for sub in el.iter():
                if sub is not el and _local(sub.tag) == "pb":
                    page_index += 1
                    label = sub.get("n") or str(page_index)
            return
        for child in el:
            walk(child)

    walk(root)
    return title, sentences


def _local(tag: Any) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


# ── the layer ─────────────────────────────────────────────────────────────────────────────────


def _blocks(docproc: Mapping[str, Any]) -> Dict[str, Tuple[int, Dict[str, Any]]]:
    out: Dict[str, Tuple[int, Dict[str, Any]]] = {}
    for page in docproc.get("pages") or []:
        number = int(page["pageNumber"])
        for block in page.get("blocks") or []:
            if block["id"] in out:
                raise LayerInputError(INVALID, f"the docproc has two blocks {block['id']!r}")
            out[block["id"]] = (number, block)
    return out


def _head(block_id: str, blocks: Mapping[str, Tuple[int, Dict[str, Any]]]) -> str:
    """The block whose item `block_id` belongs to: up `parent` (a caption stays its own) and back
    `continuedFrom`, to the first block that is neither nested nor a continuation."""
    seen = []
    current = block_id
    while True:
        if current in seen:
            raise LayerInputError(
                MISMATCH, f"the docproc's blocks {seen} nest or continue in a cycle"
            )
        seen.append(current)
        _, block = blocks[current]
        nxt = None
        parent = block.get("parent")
        if parent and _block_type(block) != "caption":
            nxt = parent
        elif block.get("continuedFrom"):
            nxt = block["continuedFrom"]
        if nxt is None:
            return current
        if nxt not in blocks:
            raise LayerInputError(
                MISMATCH, f"docproc block {current!r} points to {nxt!r}, which the docproc lacks"
            )
        current = nxt


def _block_type(block: Mapping[str, Any]) -> str:
    if block.get("readingOrderRole") == "caption":
        return "caption"
    return str(block.get("type") or "other")


def item_type(
    block: Mapping[str, Any], page_category: Optional[str], scheme: Mapping[str, Any]
) -> str:
    """The content-item type of a head block, by the scheme's tables."""
    kind = _block_type(block)
    if kind in scheme["picture_block_types"]:
        return scheme["picture_by_page_category"].get(
            page_category or "", scheme["picture_default"]
        )
    return scheme["block_types"].get(kind, "other")


def _facets(category: Optional[str]) -> List[str]:
    if not category:
        return []
    from api_util.digital_report import page_category_collections  # noqa: PLC0415

    return sorted(
        name for name, members in page_category_collections().items() if category in members
    )


def _concepts(enrichment_rows: Sequence[Mapping[str, Any]]) -> List[str]:
    """The AMČR/TEATER concepts the controlled keywords of an item's lines name, as their own URIs."""
    import atrium_vocab  # noqa: PLC0415

    out = set()
    for row in enrichment_rows:
        groups = [row.get("teater_category_ids")]
        extra = row.get("additional_category_ids")
        if isinstance(extra, list):
            groups.extend(extra)
        for refs in groups:
            for ref in refs if isinstance(refs, list) else []:
                if (
                    isinstance(ref, dict)
                    and ref.get("source") in ("amcr", "teater")
                    and ref.get("id")
                ):
                    out.add(atrium_vocab.NS[ref["source"]] + str(ref["id"]))
    return sorted(out)


def _majority_lang(lines: Sequence[Mapping[str, Any]]) -> Optional[str]:
    weight: Dict[str, int] = {}
    for line in lines:
        lang = line.get("lang")
        if isinstance(lang, str) and lang:
            weight[lang] = weight.get(lang, 0) + len(str(line.get("text") or ""))
    if not weight:
        return None
    return sorted(weight.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]


def _quality(lines: Sequence[Mapping[str, Any]]) -> Optional[Dict[str, Any]]:
    rated = [line for line in lines if isinstance(line.get("categ"), str)]
    if not rated:
        return None
    by_categ: Dict[str, int] = {}
    for line in rated:
        by_categ[line["categ"]] = by_categ.get(line["categ"], 0) + 1
    scored = [
        float(line["quality_score"])
        for line in rated
        if line["categ"] in JUDGED
        and line.get("unit") != "block"
        and isinstance(line.get("quality_score"), (int, float))
    ]
    out: Dict[str, Any] = {
        "mean": round(sum(scored) / len(scored), 4) if scored else None,
        "by_categ": by_categ,
    }
    units = sum(1 for line in rated if line.get("unit") == "block")
    if units:
        out["block_units"] = units
    return out


def record_pages(record: Mapping[str, Any]) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """The record's page rows in page order, and its page labels → `page_index` (the line key's page)."""
    pages = sorted(
        (p for p in record.get("pages") or [] if isinstance(p, dict)),
        key=lambda p: int(p["page_index"]),
    )
    labels: Dict[str, int] = {}
    for page in pages:
        label = str(page.get("page", page["page_index"]))
        if label in labels:
            raise LayerInputError(
                MISMATCH,
                f"two pages of the record carry the label {label!r}: its line keys are ambiguous",
            )
        labels[label] = int(page["page_index"])
    return pages, labels


def build_items(record: Mapping[str, Any], docproc: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """The `items` layer of a record and its stored docproc (None for a record whose lines name no block)."""
    scheme = load_scheme()
    doc_id = str(record["doc_id"])
    pages, labels = record_pages(record)
    if not pages:
        raise LayerInputError(MISSING, "the record has no pages: send the full record, not a seed")
    lines = [line for line in record.get("lines") or [] if isinstance(line, dict)]
    blocks = _blocks(docproc) if docproc is not None else {}
    categories = {int(p["page_index"]): p.get("category") for p in pages}

    for number in sorted({n for n, _ in blocks.values()}):
        if number not in categories:
            raise LayerInputError(MISMATCH, f"docproc page {number} is not a page of the record")
    for line in lines:
        if line.get("page") not in labels:
            raise LayerInputError(
                MISMATCH,
                f"record line {line.get('page')}:{line.get('line')} is on no page of the record",
            )
        block = line.get("block")
        if block is not None and block not in blocks:
            what = (
                "the record names docproc blocks but no docproc was given"
                if docproc is None
                else (
                    f"record line {line['page']}:{line['line']} names block {block!r}, which the docproc lacks: "
                    "the record was not built from this docproc"
                )
            )
            raise LayerInputError(MISMATCH if docproc is not None else MISSING, what)

    # Items, by their head block, in page and reading order.
    order = sorted(
        blocks, key=lambda b: (blocks[b][0], int(blocks[b][1].get("readingOrder", 0)), b)
    )
    head_of = {b: _head(b, blocks) for b in order}
    members: Dict[str, List[str]] = {}
    for b in order:
        members.setdefault(head_of[b], []).append(b)
    heads = [b for b in order if head_of[b] == b]

    lines_of: Dict[str, List[Dict[str, Any]]] = {h: [] for h in heads}
    page_lines: Dict[int, List[Dict[str, Any]]] = {}
    for line in lines:
        if line.get("block") is None:
            page_lines.setdefault(labels[line["page"]], []).append(line)
        else:
            lines_of[head_of[line["block"]]].append(line)

    entities_at: Dict[Tuple[str, int], int] = {}
    for ent in record.get("entities") or []:
        if isinstance(ent, dict) and ent.get("line") is not None:
            key = (str(ent.get("page")), int(ent["line"]))
            entities_at[key] = entities_at.get(key, 0) + 1
    terms_at: Dict[Tuple[str, int], List[Mapping[str, Any]]] = {}
    for row in (record.get("enrichment") or {}).get("items") or []:
        if isinstance(row, dict) and row.get("line") is not None:
            terms_at.setdefault((str(row.get("page")), int(row["line"])), []).append(row)

    items: List[Dict[str, Any]] = []
    by_head: Dict[str, Dict[str, Any]] = {}
    for head in heads:
        number, block = blocks[head]
        own = lines_of[head]
        keys = [(line["page"], int(line["line"])) for line in own]
        item: Dict[str, Any] = {
            "id": block_item_id(doc_id, head),
            "type": item_type(block, categories.get(number), scheme),
            "pages": sorted({blocks[m][0] for m in members[head]} | {labels[p] for p, _ in keys}),
            "blocks": members[head],
            "lines": line_runs(keys),
        }
        lang = _majority_lang(own)
        if lang:
            item["lang"] = lang
        quality = _quality(own)
        if quality:
            item["quality"] = quality
        entities = sum(entities_at.get(k, 0) for k in keys)
        if entities:
            item["entities"] = entities
        concepts = _concepts([row for k in keys for row in terms_at.get(k, [])])
        if concepts:
            item["concepts"] = concepts
        items.append(item)
        by_head[head] = item

    # Captions, both ways: a caption's `parentBlockId`, a picture's or table's `captionBlockId`.
    for head in heads:
        _, block = blocks[head]
        pairs = []
        if _block_type(block) == "caption" and block.get("parentBlockId"):
            pairs.append((head, block["parentBlockId"]))
        if block.get("captionBlockId"):
            pairs.append((block["captionBlockId"], head))
        for caption, target in pairs:
            if caption not in blocks or target not in blocks:
                raise LayerInputError(
                    MISMATCH,
                    f"docproc caption link {caption!r} → {target!r} names a block the docproc lacks",
                )
            cap_item, tgt_item = by_head[head_of[caption]], by_head[head_of[target]]
            if cap_item is tgt_item:
                continue
            cap_item.setdefault("caption_of", tgt_item["id"])
            tgt_item.setdefault("caption", cap_item["id"])

    page_rows: List[Dict[str, Any]] = []
    for page in pages:
        index = int(page["page_index"])
        row: Dict[str, Any] = {
            "id": page_item_id(doc_id, index),
            "page_index": index,
            "page": str(page.get("page", index)),
            "content_status": page.get("content_status")
            or ("text" if index in page_lines else "empty"),
        }
        if page.get("category"):
            row["category"] = page["category"]
            row["facets"] = _facets(page["category"])
        if page.get("quality_band"):
            row["quality_band"] = page["quality_band"]
        row["items"] = [item["id"] for item in items if index in item["pages"]]
        if index in page_lines:
            row["lines"] = line_runs(
                (line["page"], int(line["line"])) for line in page_lines[index]
            )
        page_rows.append(row)

    _check_coverage(doc_id, lines, items, page_rows, blocks)
    by_type: Dict[str, int] = {}
    for item in items:
        by_type[item["type"]] = by_type.get(item["type"], 0) + 1
    return {
        "doc_id": doc_id,
        "summary": {
            "pages": len(page_rows),
            "items": len(items),
            "by_type": dict(sorted(by_type.items())),
        },
        "pages": page_rows,
        "items": items,
    }


def _check_coverage(
    doc_id: str,
    lines: Sequence[Mapping[str, Any]],
    items: Sequence[Mapping[str, Any]],
    pages: Sequence[Mapping[str, Any]],
    blocks: Mapping[str, Any],
) -> None:
    """Every record line in exactly one item or page, every docproc block in exactly one item."""
    placed: Dict[Tuple[str, int], int] = {}
    for unit in list(items) + list(pages):
        for key in run_keys(unit.get("lines") or []):
            placed[key] = placed.get(key, 0) + 1
    expected = {(str(line["page"]), int(line["line"])) for line in lines}
    lost = sorted(expected - set(placed))
    twice = sorted(k for k, n in placed.items() if n > 1)
    if lost or twice or len(expected) != len(lines):
        raise LayerInputError(
            MISMATCH,
            f"{doc_id}: the items do not cover the record's lines once each "
            f"(in none: {lost[:5]}, in two: {twice[:5]}, repeated line keys: {len(lines) - len(expected)})",
        )
    seen = [b for item in items for b in item["blocks"]]
    if sorted(seen) != sorted(blocks):
        raise LayerInputError(
            MISMATCH, f"{doc_id}: the items do not cover the docproc's blocks once each"
        )


# ── sentences ───────────────────────────────────────────────────────────────────────────────────


def place_sentences(
    layer: Dict[str, Any],
    record: Mapping[str, Any],
    title: Optional[str],
    sentences: Sequence[Sentence],
) -> Dict[str, str]:
    """Each TEITOK sentence's item, and the items' (and blockless pages') `sentences` runs, in place.

    A sentence is the item's of the record line that names it (`lines[].teitok_ref`: the `<s>` of the line's head
    token). A sentence no line names goes with the sentence before it on its page, else with the next named one on
    its page, else with its page. Without record lines (a record of empty pages) every sentence goes with its page.
    Returns `{sid: item id}`; every sentence is placed exactly once."""
    doc_id = layer["doc_id"]
    if title and title != doc_id:
        raise LayerInputError(MISMATCH, f"the TEITOK file is {title!r}, the record {doc_id!r}")
    _, labels = record_pages(record)
    owner_of_line: Dict[Tuple[str, int], str] = {}
    for unit in list(layer["items"]) + list(layer["pages"]):
        for key in run_keys(unit.get("lines") or []):
            owner_of_line[key] = unit["id"]
    known = {s.sid for s in sentences}
    named: Dict[str, str] = {}
    for line in record.get("lines") or []:
        ref = line.get("teitok_ref")
        if not ref:
            continue
        if ref not in known:
            raise LayerInputError(
                MISMATCH,
                f"record line {line['page']}:{line['line']} names TEITOK <s id={ref!r}>, which the file lacks",
            )
        named.setdefault(ref, owner_of_line[(str(line["page"]), int(line["line"]))])
    page_ids = {int(p["page_index"]): p["id"] for p in layer["pages"]}
    owner: Dict[str, str] = {}
    for i, s in enumerate(sentences):
        if s.sid in named:
            owner[s.sid] = named[s.sid]
            continue
        prev = sentences[i - 1] if i else None
        if prev is not None and prev.page_index == s.page_index:
            owner[s.sid] = owner[prev.sid]
            continue
        later = next(
            (t for t in sentences[i + 1 :] if t.page_index == s.page_index and t.sid in named), None
        )
        if later is not None:
            owner[s.sid] = named[later.sid]
        elif s.page_index in page_ids:
            owner[s.sid] = page_ids[s.page_index]
        else:
            raise LayerInputError(
                MISMATCH,
                f"TEITOK <s id={s.sid!r}> is on page {s.page_index}, which the record lacks",
            )
    runs: Dict[str, List[List[str]]] = {}
    previous: Optional[str] = None
    for s in sentences:
        unit = owner[s.sid]
        bucket = runs.setdefault(unit, [])
        if bucket and previous == unit:
            bucket[-1][1] = s.sid
        else:
            bucket.append([s.sid, s.sid])
        previous = unit
    for unit in list(layer["items"]) + list(layer["pages"]):
        if unit["id"] in runs:
            unit["sentences"] = runs[unit["id"]]
    return owner


def normalise(text: str, mask_digits: bool = False) -> str:
    """Case- and width-folded text with punctuation and spacing reduced to single spaces; digits to `#` on
    request (a running footer's page number)."""
    text = unicodedata.normalize("NFKC", text).casefold()
    if mask_digits:
        text = re.sub(r"\d+", "#", text)
    text = re.sub(r"[^\w#]+", " ", text)
    return text.strip()
