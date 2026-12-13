#!/usr/bin/env python3
"""make_describe_fixtures.py — the synthetic marks and TEITOK files of the describe-layer fixtures.

The records in `base/` are real tool output: ocr-postprocess `build_record.py --no-score` over the stored docprocs
in `docproc/` (README.md gives the commands and commits). What the later steps of the chain would add — line scores
and languages, page categories, KeyBERT-shaped keywords, entities, controlled terms and the TEITOK file — is written
here, deterministically, from the tables below. None of it is model output: the scores are a checksum of the line,
the lemma of a token is its lower-cased form, sentences are split by a naive rule. The marks only exercise the
describe layers (`api_util/describe_*.py`); they say nothing about how any tool does.

`CTX000000003` is not made here: its record and TEITOK file are the hub's chain sample, copied as they are.

    python3 tests/fixtures/describe/make_describe_fixtures.py            # write records/ and teitok/
    python3 tests/fixtures/describe/make_describe_fixtures.py --verify   # exit 1 when a committed file differs
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from xml.sax.saxutils import escape, quoteattr

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from api_util.digital_report import quality_band  # noqa: E402
from atrium_document import quality_summary, validate_document  # noqa: E402

DOCS: Dict[str, Dict[str, Any]] = {
    "CTX000000004": {
        "categories": {"6": ("PHOTO", 0.97), "7": ("DRAW", 0.94), "9": ("PHOTO", 0.96)},
        "keywords_document": [
            ("zahloubená stavba", 0.7112),
            ("sonda", 0.6804),
            ("keramiky", 0.6621),
            ("raný středověk", 0.6317),
            ("hradiště", 0.6105),
            ("kulturní vrstvy", 0.5822),
        ],
        "keywords_pages": {
            "3": [("záchranný výzkum", 0.7413), ("hradiště", 0.6907), ("metodika výzkumu", 0.6012)],
            "4": [("sonda", 0.7235), ("kulturní vrstvy", 0.6611), ("žlab", 0.6004)],
            "5": [
                ("kůlová jamka", 0.7021),
                ("zahloubená stavba", 0.6808),
                ("raný středověk", 0.6402),
            ],
            "8": [("železný nůž", 0.7118), ("keramika", 0.6903), ("zahloubená stavba", 0.6217)],
        },
        "entities": [
            ("Jan Novotný", "PER", "PERSON", "1", 5),
            ("Eva Procházková", "PER", "PERSON", "1", 6),
            ("Horní Mezí", "LOC", "GPE", "3", 3),
            ("Novotný", "PER", "PERSON", "8", 12),
        ],
        "terms": [
            ("4", 8, "žlab", "HES-000490"),
            ("5", 5, "jáma", "HES-000441"),
            ("8", 3, "keramika", "HES-000979"),
        ],
    },
    "CTX000000031": {
        "categories": {"1": ("TEXT_P", 0.95), "2": ("TEXT_P", 0.93), "3": ("TEXT_P", 0.96)},
        "keywords_document": [
            ("dolní lhota", 0.7003),
            ("keramiky", 0.6418),
            ("sídlištní objekty", 0.6012),
            ("metodika výzkumu", 0.5521),
        ],
        "keywords_pages": {
            "1": [("povrchové sběry", 0.7034), ("sídlištní objekty", 0.6611)],
            "2": [("keramiky", 0.6809), ("mladší doby bronzové", 0.6517)],
        },
        "entities": [("Dolní Lhotě", "LOC", "GPE", "1", 3)],
        "terms": [("2", 3, "keramika", "HES-000979")],
    },
}

_DIGITS_ONLY = re.compile(r"^\s*\d+\s*$")
_LEADERS = re.compile(r"\.{6,}")
_TOKEN = re.compile(r"\w+(?:[/:.\-–]\w+)*|\.{2,}|[^\w\s]")
_SENTENCE_END = {".", "!", "?"}


def _score(text: str) -> float:
    return round(0.9 + (zlib.crc32(text.encode("utf-8")) % 9) / 100, 4)


def mark_lines(record: Dict[str, Any]) -> None:
    """Line category, score and language, by rule: digits alone are `Non-text`, dot leaders `Noisy`."""
    for line in record["lines"]:
        text = line["text"]
        if _DIGITS_ONLY.match(text):
            line.update(categ="Non-text", quality_score=0.0)
            continue
        if _LEADERS.search(text):
            line.update(categ="Noisy", quality_score=0.62, lang="cs")
            continue
        line.update(categ="Clear", quality_score=_score(text), lang="cs")


def mark_pages(record: Dict[str, Any], categories: Dict[str, Tuple[str, float]]) -> None:
    by_page: Dict[str, List[Dict[str, Any]]] = {}
    for line in record["lines"]:
        by_page.setdefault(line["page"], []).append(line)
    for page in record["pages"]:
        rows = [
            r for r in by_page.get(page["page"], []) if r["categ"] in ("Clear", "Noisy", "Trash")
        ]
        if rows:
            counts = {
                c: sum(1 for r in rows if r["categ"] == c) for c in ("Clear", "Noisy", "Trash")
            }
            page["quality_score"] = round(sum(r["quality_score"] for r in rows) / len(rows), 4)
            page["quality_band"] = quality_band(counts["Clear"], counts["Noisy"], counts["Trash"])
        if page["page"] in categories:
            category, confidence = categories[page["page"]]
            page.update(category=category, category_confidence=confidence)
    record["page_categories"] = {label: cat for label, (cat, _) in sorted(categories.items())}


def _keywords(pairs: Sequence[Tuple[str, float]]) -> List[Dict[str, Any]]:
    return [
        {"keyword": kw, "score": score, "method": "keybert", "rank": rank}
        for rank, (kw, score) in enumerate(pairs, start=1)
    ]


def _line(record: Dict[str, Any], page: str, number: int) -> Dict[str, Any]:
    for line in record["lines"]:
        if line["page"] == page and line["line"] == number:
            return line
    raise SystemExit(f"{record['doc_id']}: no line {page}:{number}")


def mark_enrichment(record: Dict[str, Any], spec: Dict[str, Any]) -> None:
    text_pages = {line["page"] for line in record["lines"]}
    record["keywords"] = {
        "document": _keywords(spec["keywords_document"]),
        "pages": [
            {"page": page, "keywords": _keywords(spec["keywords_pages"][page])}
            for page in sorted(spec["keywords_pages"], key=int)
            if page in text_pages
        ],
    }
    entities = []
    for surface, coarse, onto, page, number in spec["entities"]:
        start = _line(record, page, number)["text"].index(surface)
        entities.append(
            {
                "surface": surface,
                "lemma": surface,
                "type_teitok": coarse,
                "type_onto": onto,
                "page": page,
                "line": number,
                "char_span": [start, start + len(surface)],
            }
        )
    record["entities"] = entities
    items = []
    for page, number, term, hes in spec["terms"]:
        text = _line(record, page, number)["text"]
        items.append(
            {
                "page": page,
                "line": number,
                "locator": text[:60],
                "teater_category": term,
                "teater_category_ids": [{"source": "amcr", "id": hes}],
                "confidence_score": 0.9,
            }
        )
    record["enrichment"] = {"items": items}


# ── TEITOK ──────────────────────────────────────────────────────────────────────────────────────


def _tokens(text: str) -> List[Tuple[str, bool]]:
    """(form, space_after) for one line; the line's last token has a space (the line break)."""
    out = []
    matches = list(_TOKEN.finditer(text))
    for i, m in enumerate(matches):
        nxt = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        out.append((m.group(0), i + 1 == len(matches) or nxt > m.end()))
    return out


def write_teitok(record: Dict[str, Any]) -> str:
    """A TEITOK file in nlp-enrich's format 2 (`<pb>`, `<div type="TextBlock">`, `<s>`, `<lb>`, `<tok>`),
    one `<div>` per docproc block; sets each line's `teitok_ref` to the `<s>` of its first token."""
    doc_id = record["doc_id"]
    lines_by_page: Dict[str, List[Dict[str, Any]]] = {}
    for line in record["lines"]:
        lines_by_page.setdefault(line["page"], []).append(line)
    body: List[str] = []
    w = s = 0
    for page in record["pages"]:
        label, index = page["page"], page["page_index"]
        body.append(f'      <pb n={quoteattr(label)} id="pb-{index}"/>')
        blocks: List[List[Dict[str, Any]]] = []
        for line in lines_by_page.get(label, []):
            if blocks and blocks[-1][0].get("block") == line.get("block"):
                blocks[-1].append(line)
            else:
                blocks.append([line])
        for k, block_lines in enumerate(blocks, start=1):
            stream = []  # (line, form, space_after, first_of_line)
            for line in block_lines:
                for j, (form, space) in enumerate(_tokens(line["text"])):
                    stream.append((line, form, space, j == 0))
            sentences: List[List[Tuple[Dict[str, Any], str, bool, bool]]] = [[]]
            for i, tok in enumerate(stream):
                sentences[-1].append(tok)
                form = tok[1]
                nxt = stream[i + 1][1] if i + 1 < len(stream) else ""
                prev = stream[i - 1][1] if i > 0 else ""
                if form in _SENTENCE_END and nxt[:1].isupper() and len(prev) > 3:
                    sentences.append([])
            body.append(f'      <div type="TextBlock" id="b-{index}.{k}">')
            for sentence in (x for x in sentences if x):
                s += 1
                sid = f"s-{s}"
                parts, text_parts = [], []
                for line, form, space, first in sentence:
                    if first:
                        line["teitok_ref"] = sid
                        parts.append(f'<lb id="lb-{index}.{line["line"]}"/>')
                    w += 1
                    kind = "w" if form[0].isalnum() else "pc"
                    upos = "PUNCT" if kind == "pc" else ("NUM" if form.isdigit() else "X")
                    join = "" if space else ' join="right"'
                    parts.append(
                        f'<tok id="w-{w}" type="{kind}" lemma={quoteattr(form.lower())} upos="{upos}"{join}>'
                        f"{escape(form)}</tok>" + (" " if space else "")
                    )
                    text_parts.append(form + (" " if space else ""))
                text = "".join(text_parts).strip()
                body.append(
                    f"        <s id={quoteattr(sid)} text={quoteattr(text)}>{''.join(parts).rstrip()}</s>"
                )
            body.append("      </div>")
    header = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<TEI xmlnsoff="http://www.tei-c.org/ns/1.0" lang="cs">\n'
        "  <teiHeader>\n"
        "    <fileDesc>\n"
        f"      <titleStmt><title>{escape(doc_id)}</title></titleStmt>\n"
        "      <publicationStmt><p>Unpublished</p></publicationStmt>\n"
        f'      <notesStmt><note n="orgfile">{escape(doc_id)}.document.json</note></notesStmt>\n'
        "      <sourceDesc><p>Synthetic test fixture of atrium-digital-convert (tests/fixtures/describe): "
        "naive sentence split, lemma = the lower-cased form. Not nlp-enrich output.</p></sourceDesc>\n"
        "    </fileDesc>\n"
        "  </teiHeader>\n"
        "  <text>\n"
        "    <body>\n"
    )
    return header + "\n".join(body) + "\n    </body>\n  </text>\n</TEI>\n"


def build(doc_id: str) -> Tuple[str, str]:
    """(record JSON, TEITOK XML) for one document, as written to records/ and teitok/."""
    spec = DOCS[doc_id]
    record = copy.deepcopy(
        json.loads((HERE / "base" / f"{doc_id}.document.json").read_text(encoding="utf-8"))
    )
    mark_lines(record)
    mark_pages(record, spec["categories"])
    mark_enrichment(record, spec)
    teitok = write_teitok(record)
    record["quality_summary"] = quality_summary(record)
    validate_document(record)
    return json.dumps(record, ensure_ascii=False, indent=2) + "\n", teitok


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--verify", action="store_true", help="compare with the committed files, write nothing"
    )
    args = parser.parse_args(argv)
    stale = []
    for doc_id in DOCS:
        record, teitok = build(doc_id)
        for path, text in (
            (HERE / "records" / f"{doc_id}.document.json", record),
            (HERE / "teitok" / f"{doc_id}.teitok.xml", teitok),
        ):
            if args.verify:
                if not path.exists() or path.read_text(encoding="utf-8") != text:
                    stale.append(path.relative_to(HERE).as_posix())
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8")
    if stale:
        print("stale: " + ", ".join(stale), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
