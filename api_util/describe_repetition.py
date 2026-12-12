"""api_util/describe_repetition.py — the `repetition` layer: repeated text, in a document and across a corpus.

Impresso's text-reuse layer keys passages by content item and groups them into clusters. Here:

* **running furniture** (per document): one line, its digits masked (`Strana 3` = `Strana 4`), on at least
  `furniture_min_pages` pages, each time in the top or the bottom band of its page. The producer may not have typed
  it a header or footer (the ATR writes blocks of plain text), so this reads the record's lines and boxes;
* **duplicates** (per document): items, and whole pages, whose character 5-gram shingle sets overlap by at least
  `dup_threshold` (exact Jaccard; a document is small enough to compare every pair);
* **corpus clusters** (the batch tool only): MinHash LSH over the items of many documents, each candidate pair
  checked by exact Jaccard, joined into clusters; a cluster over at least `boilerplate_min_docs` documents is
  boilerplate (legal and method paragraphs, an organisation's template).

Passages are items with their line runs; no text is copied but a furniture line's own, so a consumer joins through
the record. Items shorter than `min_words` words take part in no duplicate or cluster: a selection rule, stated in
the run's paradata, not a cut (atrium-project#84, D13).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

from api_util.describe_items import line_runs, normalise, record_pages, run_keys

SHINGLE = 5


@dataclass(frozen=True)
class RepetitionParams:
    furniture_min_pages: int = 3
    band: float = 0.12
    dup_threshold: float = 0.8
    min_words: int = 8
    boilerplate_min_docs: int = 3
    num_perm: int = 128
    seed: int = 1

    def as_config(self) -> Dict[str, Any]:
        return {
            "furniture_min_pages": self.furniture_min_pages,
            "band": self.band,
            "dup_threshold": self.dup_threshold,
            "min_words": self.min_words,
            "boilerplate_min_docs": self.boilerplate_min_docs,
            "shingle_chars": SHINGLE,
            "num_perm": self.num_perm,
            "seed": self.seed,
        }


def shingles(text: str) -> Set[str]:
    norm = normalise(text)
    if len(norm) <= SHINGLE:
        return {norm} if norm else set()
    return {norm[i : i + SHINGLE] for i in range(len(norm) - SHINGLE + 1)}


def jaccard(a: Set[str], b: Set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


class _Union:
    def __init__(self, keys: Iterable[Any]) -> None:
        self.parent = {k: k for k in keys}

    def find(self, k: Any) -> Any:
        while self.parent[k] != k:
            self.parent[k] = self.parent[self.parent[k]]
            k = self.parent[k]
        return k

    def union(self, a: Any, b: Any) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)

    def groups(self) -> List[List[Any]]:
        out: Dict[Any, List[Any]] = {}
        for k in self.parent:
            out.setdefault(self.find(k), []).append(k)
        return [sorted(v) for v in out.values() if len(v) > 1]


def _lines_by_key(record: Mapping[str, Any]) -> Dict[Tuple[str, int], Dict[str, Any]]:
    return {
        (str(line["page"]), int(line["line"])): line
        for line in record.get("lines") or []
        if isinstance(line, dict)
    }


def item_texts(layer: Mapping[str, Any], record: Mapping[str, Any]) -> Dict[str, str]:
    """Each item's (and blockless page's) text: its record lines in order, one per line."""
    by_key = _lines_by_key(record)
    out: Dict[str, str] = {}
    for unit in list(layer["items"]) + list(layer["pages"]):
        keys = run_keys(unit.get("lines") or [])
        if keys:
            out[unit["id"]] = "\n".join(str(by_key[k].get("text") or "") for k in keys)
    return out


def furniture(record: Mapping[str, Any], params: RepetitionParams) -> List[Dict[str, Any]]:
    """Lines repeated, digits masked, in the same band of at least `furniture_min_pages` pages."""
    doc_id = str(record["doc_id"])
    pages, labels = record_pages(record)
    height = {
        int(p["page_index"]): float((p.get("canvas") or {}).get("height") or 0) for p in pages
    }
    groups: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for line in record.get("lines") or []:
        box = line.get("bbox")
        index = labels.get(str(line.get("page")))
        if not box or index is None or not height.get(index):
            continue
        h = height[index]
        band = (
            "top"
            if float(box[1]) <= params.band * h
            else "bottom"
            if float(box[3]) >= (1 - params.band) * h
            else None
        )
        key = normalise(str(line.get("text") or ""), mask_digits=True)
        if band and key:
            groups.setdefault((band, key), []).append(line)
    out = []
    for (band, _), rows in groups.items():
        found = sorted({labels[str(r["page"])] for r in rows})
        if len(found) < max(2, params.furniture_min_pages):
            continue
        rows = sorted(rows, key=lambda r: (labels[str(r["page"])], int(r["line"])))
        out.append(
            {
                "band": band,
                "text": str(rows[0]["text"]),
                "pages": found,
                "lines": [{"page": str(r["page"]), "line": int(r["line"])} for r in rows],
            }
        )
    out.sort(key=lambda f: (f["pages"][0], f["lines"][0]["line"], f["band"]))
    for n, row in enumerate(out, start=1):
        row["id"] = f"{doc_id}:f{n}"
    return [{"id": r["id"], **{k: r[k] for k in ("band", "text", "pages", "lines")}} for r in out]


def furniture_keys(rows: Sequence[Mapping[str, Any]]) -> Set[Tuple[str, int]]:
    return {(str(x["page"]), int(x["line"])) for row in rows for x in row["lines"]}


def _words(text: str) -> int:
    return len(normalise(text).split())


def duplicates(
    layer: Mapping[str, Any], record: Mapping[str, Any], params: RepetitionParams
) -> List[Dict[str, Any]]:
    """Items, then pages, whose shingles overlap by at least `dup_threshold` (exact Jaccard, every pair)."""
    doc_id = layer["doc_id"]
    texts = item_texts(layer, record)
    out: List[Dict[str, Any]] = []
    units = {
        u["id"]: u
        for u in layer["items"]
        if u["id"] in texts and _words(texts[u["id"]]) >= params.min_words
    }
    out.extend(_dup_clusters("items", {k: shingles(texts[k]) for k in units}, params, layer=layer))
    page_text: Dict[int, List[str]] = {}
    for unit in list(layer["items"]) + list(layer["pages"]):
        if unit["id"] not in texts:
            continue
        for index in unit["pages"] if "pages" in unit else [unit["page_index"]]:
            page_text.setdefault(index, []).append(texts[unit["id"]])
    pages = {
        i: "\n".join(t) for i, t in page_text.items() if _words("\n".join(t)) >= params.min_words
    }
    out.extend(
        _dup_clusters("pages", {i: shingles(t) for i, t in pages.items()}, params, layer=layer)
    )
    for n, row in enumerate(out, start=1):
        row["id"] = f"{doc_id}:d{n}"
    return [
        {"id": r["id"], "kind": r["kind"], "similarity": r["similarity"], "members": r["members"]}
        for r in out
    ]


def _dup_clusters(
    kind: str, sets: Mapping[Any, Set[str]], params: RepetitionParams, layer: Mapping[str, Any]
) -> List[Dict[str, Any]]:
    keys = sorted(sets, key=lambda k: (str(type(k)), k))
    union = _Union(keys)
    sims: Dict[Tuple[Any, Any], float] = {}
    for i, a in enumerate(keys):
        for b in keys[i + 1 :]:
            sim = jaccard(sets[a], sets[b])
            if sim >= params.dup_threshold:
                union.union(a, b)
                sims[(a, b)] = sim
    lines = {u["id"]: u.get("lines") or [] for u in layer["items"]}
    out = []
    for group in union.groups():
        pair_sims = [s for (a, b), s in sims.items() if a in group and b in group]
        if kind == "items":
            members = [{"item": k, "lines": lines[k]} for k in group]
        else:
            members = [{"page_index": k} for k in group]
        out.append({"kind": kind, "similarity": round(min(pair_sims), 4), "members": members})
    return out


def document_layer(
    layer: Mapping[str, Any], record: Mapping[str, Any], params: RepetitionParams
) -> Dict[str, Any]:
    """The per-document `repetition` layer: furniture and duplicates."""
    return {
        "doc_id": layer["doc_id"],
        "furniture": furniture(record, params),
        "duplicates": duplicates(layer, record, params),
    }


# ── corpus ─────────────────────────────────────────────────────────────────────────────────────


def corpus_clusters(
    documents: Sequence[Tuple[Mapping[str, Any], Mapping[str, Any]]], params: RepetitionParams
) -> Tuple[Dict[str, Any], Dict[str, List[Dict[str, Any]]]]:
    """Near-duplicate items across documents: `(clusters file, {doc_id: passages})`.

    `documents` holds `(items layer, record)` pairs. MinHash LSH (datasketch) proposes pairs, exact Jaccard keeps
    those at `dup_threshold` or above; clusters are their connected components. Cluster ids `c00001`… follow the
    sort order of each cluster's first passage, so the file is the same on every run over the same inputs."""
    try:
        from datasketch import MinHash, MinHashLSH  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover - exercised without the extra
        from api_util.digital_ir import missing_dependency  # noqa: PLC0415

        raise missing_dependency("datasketch", "datasketch", "requirements_describe.txt") from exc
    passages: Dict[Tuple[str, str], Set[str]] = {}
    lines_of: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for layer, record in documents:
        texts = item_texts(layer, record)
        for item in layer["items"]:
            text = texts.get(item["id"])
            if text and _words(text) >= params.min_words:
                key = (layer["doc_id"], item["id"])
                passages[key] = shingles(text)
                lines_of[key] = item.get("lines") or []
    lsh = MinHashLSH(threshold=params.dup_threshold, num_perm=params.num_perm)
    hashes = {}
    for key in sorted(passages):
        mh = MinHash(num_perm=params.num_perm, seed=params.seed)
        for s in sorted(passages[key]):
            mh.update(s.encode("utf-8"))
        hashes[key] = mh
        lsh.insert(f"{key[0]}\t{key[1]}", mh)
    union = _Union(sorted(passages))
    sims: Dict[Tuple[Any, Any], float] = {}
    for key in sorted(passages):
        for other in lsh.query(hashes[key]):
            o = tuple(other.split("\t", 1))
            if o <= key:
                continue
            sim = jaccard(passages[key], passages[o])
            if sim >= params.dup_threshold:
                union.union(key, o)
                sims[(key, o)] = sim
    clusters = []
    for group in sorted(union.groups()):
        docs = sorted({d for d, _ in group})
        pair_sims = [s for (a, b), s in sims.items() if a in group and b in group]
        clusters.append(
            {
                "size": len(group),
                "documents": len(docs),
                "boilerplate": len(docs) >= params.boilerplate_min_docs,
                "similarity": round(min(pair_sims), 4),
                "passages": [{"doc_id": d, "item": i, "lines": lines_of[(d, i)]} for d, i in group],
            }
        )
    refs: Dict[str, List[Dict[str, Any]]] = {}
    for n, cluster in enumerate(clusters, start=1):
        cluster_id = f"c{n:05d}"
        cluster["id"] = cluster_id
        for p in cluster["passages"]:
            refs.setdefault(p["doc_id"], []).append(
                {
                    "cluster": cluster_id,
                    "item": p["item"],
                    "boilerplate": cluster["boilerplate"],
                    "lines": p["lines"],
                }
            )
    ordered = [
        {
            "id": c["id"],
            **{k: c[k] for k in ("size", "documents", "boilerplate", "similarity", "passages")},
        }
        for c in clusters
    ]
    return {"clusters": ordered}, refs


def scheme_ref(name: str, data: bytes) -> str:
    """`<name>@<first 16 hex of the SHA-512>`: how a document's layer names a corpus file, the way the job crate
    names versions (`#<distribution>@<sha16>`)."""
    return f"{name}@{hashlib.sha512(data).hexdigest()[:16]}"


def excluded_keys(repetition: Optional[Mapping[str, Any]]) -> Set[Tuple[str, int]]:
    """Record line keys the topics leave out: running furniture, and the lines of boilerplate items."""
    keys: Set[Tuple[str, int]] = set()
    if repetition:
        keys |= furniture_keys(repetition.get("furniture") or [])
        for p in (repetition.get("corpus") or {}).get("passages") or []:
            if p.get("boilerplate"):
                keys |= set(run_keys(p.get("lines") or []))
    return keys


__all__ = [
    "RepetitionParams",
    "corpus_clusters",
    "document_layer",
    "duplicates",
    "excluded_keys",
    "furniture",
    "furniture_keys",
    "item_texts",
    "jaccard",
    "line_runs",
    "scheme_ref",
    "shingles",
]
