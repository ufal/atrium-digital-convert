"""tests/describe_support.py — shared helpers of the describe-layer tests (research branch).

`load()` reads a document of `tests/fixtures/describe/`; `HashEncoder` is a deterministic stand-in for a
sentence-transformers model (a token per word, two special tokens, vectors from word hashes) with a window small
enough to make chunks and splits happen; `mini_doc()` writes a docproc and a record-shaped dict for block layouts the
fixtures do not have.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from api_util.describe_embeddings import Encoder

REPO_ROOT = Path(__file__).resolve().parent.parent
FIX = REPO_ROOT / "tests" / "fixtures" / "describe"
DOCS = ("CTX000000003", "CTX000000004", "CTX000000031")


def load(doc_id: str) -> Tuple[Dict[str, Any], Dict[str, Any], Path]:
    record = json.loads((FIX / "records" / f"{doc_id}.document.json").read_text(encoding="utf-8"))
    docproc = json.loads(
        (FIX / "docproc" / f"{doc_id}.atr.docproc.json").read_text(encoding="utf-8")
    )
    return record, docproc, FIX / "teitok" / f"{doc_id}.teitok.xml"


class HashEncoder(Encoder):
    """Words → summed hash vectors, normalised. `count` is the words plus two special tokens."""

    def __init__(self, window: int = 12, dim: int = 16, name: str = "hash-encoder") -> None:
        self.window = window
        self.dim = dim
        self.name = name
        self.revision = "fake-revision"

    def count(self, text: str) -> int:
        return len(text.split()) + 2

    def encode(self, texts: Sequence[str]) -> Any:
        out = []
        for text in texts:
            vec = np.zeros(self.dim, dtype=np.float32)
            for word in text.lower().split():
                digest = hashlib.sha256(word.encode("utf-8")).digest()
                vec += np.frombuffer(digest[: self.dim], dtype=np.uint8).astype(np.float32) - 127.5
            norm = float(np.linalg.norm(vec))
            out.append(vec / norm if norm else vec)
        return np.stack(out) if out else np.zeros((0, self.dim), dtype=np.float32)


def hash_factory(window: int = 12):
    encoder = HashEncoder(window=window)
    return lambda name, device=None: encoder


def mini_doc(
    blocks: Sequence[Dict[str, Any]],
    categories: Optional[Dict[int, str]] = None,
    pages: int = 2,
    doc_id: str = "MINI",
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """A docproc and its record from `blocks`: each `{"id", "type", "page", "lines": [text, …], **extra}`.

    Record lines are numbered from 1 per page in the order given and keyed to their block; a block without lines
    gets none (a picture)."""
    categories = categories or {}
    dp_pages: Dict[int, List[Dict[str, Any]]] = {n: [] for n in range(1, pages + 1)}
    lines: List[Dict[str, Any]] = []
    numbers: Dict[int, int] = {}
    for order, spec in enumerate(blocks):
        page = int(spec["page"])
        block = {k: v for k, v in spec.items() if k not in ("page", "lines")}
        block.setdefault("bbox", [10.0, 100.0 + order, 400.0, 120.0 + order])
        block.setdefault("readingOrder", len(dp_pages[page]))
        if spec.get("lines"):
            block.setdefault("content", "\n".join(spec["lines"]))
        dp_pages[page].append(block)
        for text in spec.get("lines") or []:
            numbers[page] = numbers.get(page, 0) + 1
            lines.append(
                {
                    "page": str(page),
                    "line": numbers[page],
                    "text": text,
                    "block": block["id"],
                    "text_source": "atr",
                    "bbox_precision": "derived",
                    "bbox": block["bbox"],
                    "categ": "Clear",
                    "quality_score": 0.95,
                    "lang": "cs",
                }
            )
    docproc = {
        "version": "1.0",
        "pipeline": "pipeline-e2e/atrium-stand-in",
        "processedAt": "2026-12-11T00:00:00Z",
        "pages": [
            {"pageNumber": n, "width": 595.0, "height": 842.0, "coordinateUnit": "pt", "blocks": b}
            for n, b in dp_pages.items()
        ],
    }
    record = {
        "schema_version": "2.0",
        "record_type": "atrium-document",
        "doc_id": doc_id,
        "source": {"origin": "atr", "page_count": pages},
        "pages": [
            {
                "page_index": n,
                "page": str(n),
                "content_status": "text" if numbers.get(n) else "empty",
                "canvas": {"width": 595.0, "height": 842.0, "unit": "pt"},
                **({"category": categories[n]} if n in categories else {}),
            }
            for n in range(1, pages + 1)
        ],
        "lines": lines,
    }
    return record, docproc
