"""api_util/describe_topics.py — the `topics` layer: topics fitted on a corpus, linked to KeyBERT (research branch).

The link to keyword-extract's KeyBERT keywords is threefold:

* **the vocabulary** of the c-TF-IDF is the records' own KeyBERT keywords (`keywords.document`,
  `keywords.pages[].keywords`, `method: keybert`), so a topic is described only in terms keyword-extract wrote;
* **the encoder** is keyword-extract's KeyBERT model by default (`paraphrase-multilingual-MiniLM-L12-v2`), so the
  topics live in the space the keywords were chosen in;
* **the representation** is KeyBERT's idea: a topic's c-TF-IDF candidate terms are reranked by their cosine to the
  topic's centroid. BERTopic's own `KeyBERTInspired` would re-embed representative documents through the encoder,
  which truncates silently at its 128-token window; here the centroid is the mean of the items' own vectors, made
  from window-checked chunks (`describe_embeddings.chunk_units`), so nothing is cut (atrium-project#84, D13).

The model is fitted once per corpus by the batch tool (UMAP with a fixed seed, scikit-learn's HDBSCAN) and saved
with BERTopic's safetensors serialization, never a pickle. A document is assigned with `approximate_distribution`,
which reads only the c-TF-IDF and needs no encoder: sparse `{topic, p}` lists (p ≥ `min_p`) per item, page and
document, over the scheme the corpus `topic-scheme.json` describes.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

from api_util.describe_embeddings import (
    Encoder,
    Segment,
    chunk_units,
    encode_chunks,
    weighted_means,
)

DEFAULT_ENCODER = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
MODEL_DIR = "topics.model"
SCHEME_FILE = "topic-scheme.json"


@dataclass(frozen=True)
class TopicParams:
    encoder: str = DEFAULT_ENCODER
    min_topic_size: int = 10
    umap_neighbors: int = 15
    umap_components: int = 5
    seed: int = 42
    min_p: float = 0.05
    candidates: int = 30
    terms: int = 10
    window: int = 4
    stride: int = 1
    fit_max_items: int = 200_000

    def as_config(self) -> Dict[str, Any]:
        return {k: getattr(self, k) for k in self.__dataclass_fields__ if k != "encoder"}


@dataclass
class Unit:
    """A selected item (or blockless page) with its text, as record-line segments."""

    unit: str
    segments: List[Segment]

    @property
    def text(self) -> str:
        return "\n".join(s.text for s in self.segments)


def _bertopic():
    from api_util.digital_ir import missing_dependency  # noqa: PLC0415

    try:
        import bertopic  # noqa: PLC0415, F401
        import sklearn  # noqa: PLC0415, F401
        import umap  # noqa: PLC0415, F401
    except ImportError as exc:
        raise missing_dependency(
            "bertopic, umap-learn and scikit-learn",
            exc.name or "bertopic",
            "requirements_describe.txt",
        ) from exc
    from bertopic import BERTopic  # noqa: PLC0415

    return BERTopic


def keybert_vocabulary(records: Sequence[Mapping[str, Any]]) -> Tuple[List[str], int]:
    """The KeyBERT keywords of the records, lower-cased and deduplicated, and how many records had any."""
    vocab = set()
    documents = 0
    for record in records:
        kw = record.get("keywords") or {}
        rows = list(kw.get("document") or [])
        for page in kw.get("pages") or []:
            rows.extend(page.get("keywords") or [])
        found = {
            " ".join(str(r["keyword"]).lower().split())
            for r in rows
            if isinstance(r, dict)
            and r.get("method") == "keybert"
            and str(r.get("keyword") or "").strip()
        }
        if found:
            documents += 1
            vocab |= found
    return sorted(vocab), documents


def _backend(encoder: Encoder):
    from bertopic.backend import BaseEmbedder  # noqa: PLC0415

    class _Backend(BaseEmbedder):
        """BERTopic's view of our encoder; the fit is given the item vectors, so BERTopic never embeds documents."""

        def embed(self, documents, verbose=False):  # noqa: ARG002
            return encoder.encode(list(documents))

    return _Backend()


def unit_vectors(units: Sequence[Unit], encoder: Encoder, chunk_tokens: int) -> Tuple[Any, int]:
    """One vector per unit, the token-weighted mean of its window-checked chunks, and the number of splits."""
    import numpy as np  # noqa: PLC0415

    chunking = chunk_units([(u.unit, u.segments) for u in units], encoder, chunk_tokens)
    vectors = encode_chunks(chunking.chunks, encoder)
    means = weighted_means(chunking.chunks, vectors, lambda c: c.unit)
    return np.stack([means[u.unit] for u in units]), chunking.splits


def sample(units: Sequence[Unit], limit: int) -> Tuple[List[Unit], int]:
    """A deterministic sample of at most `limit` units (by the SHA-1 of their ids), and how many were left out of
    the fit (they are still assigned)."""
    if len(units) <= limit:
        return list(units), 0
    ranked = sorted(units, key=lambda u: hashlib.sha1(u.unit.encode("utf-8")).hexdigest())
    kept = {u.unit for u in ranked[:limit]}
    return [u for u in units if u.unit in kept], len(units) - limit


def fit(
    units: Sequence[Unit],
    vocabulary: Sequence[str],
    encoder: Encoder,
    params: TopicParams,
    chunk_tokens: int,
) -> Tuple[Any, Dict[str, Any], int]:
    """`(model, topic-scheme.json, splits)`: BERTopic fitted on the units' vectors with the KeyBERT vocabulary."""
    import numpy as np  # noqa: PLC0415

    BERTopic = _bertopic()
    from sklearn.cluster import HDBSCAN  # noqa: PLC0415
    from sklearn.feature_extraction.text import CountVectorizer  # noqa: PLC0415
    from umap import UMAP  # noqa: PLC0415

    if not vocabulary:
        raise ValueError(
            "no record carries KeyBERT keywords (keywords, method keybert): the topics have no vocabulary"
        )
    n = len(units)
    if n < max(3, params.min_topic_size):
        raise ValueError(
            f"{n} items are too few to fit topics of at least {params.min_topic_size} items"
        )
    embeddings, splits = unit_vectors(units, encoder, chunk_tokens)
    longest = max(len(term.split()) for term in vocabulary)
    model = BERTopic(
        embedding_model=_backend(encoder),
        umap_model=UMAP(
            n_neighbors=max(2, min(params.umap_neighbors, n - 1)),
            n_components=max(2, min(params.umap_components, n - 2)),
            min_dist=0.0,
            metric="cosine",
            random_state=params.seed,
            init="spectral" if n >= 100 else "random",
        ),
        hdbscan_model=HDBSCAN(min_cluster_size=params.min_topic_size),
        vectorizer_model=CountVectorizer(
            vocabulary=list(vocabulary),
            ngram_range=(1, longest),
            lowercase=True,
            token_pattern=r"(?u)\b\w+\b",
        ),
        calculate_probabilities=False,
        verbose=False,
    )
    labels, _ = model.fit_transform([u.text for u in units], embeddings=embeddings)
    labels = np.asarray(labels)
    topics = sorted(int(t) for t in set(labels.tolist()) if t >= 0)
    if not topics:
        raise ValueError(
            "the fit found no topic: every item is an outlier (lower --topic-min-size)"
        )
    described = []
    for t in topics:
        members = embeddings[labels == t]
        centroid = members.mean(axis=0)
        centroid = centroid / (np.linalg.norm(centroid) or 1.0)
        candidates = [term for term, _ in (model.get_topic(t) or [])[: params.candidates] if term]
        weights = encoder.encode(candidates) @ centroid if candidates else []
        ranked = sorted(
            zip(candidates, weights, strict=True), key=lambda tw: (-float(tw[1]), tw[0])
        )[: params.terms]
        described.append(
            {
                "topic": t,
                "size": int((labels == t).sum()),
                "terms": [{"term": term, "weight": round(float(w), 4)} for term, w in ranked],
            }
        )
    scheme = {"units": n, "outliers": int((labels < 0).sum()), "topics": described}
    return model, scheme, splits


def save(model: Any, scheme: Mapping[str, Any], out_dir: Path) -> Tuple[Path, Path]:
    """`topics.model/` (safetensors, the c-TF-IDF kept, no encoder) with `topic-scheme.json` in it, in `out_dir`."""
    model_dir = out_dir / MODEL_DIR
    model.save(
        str(model_dir), serialization="safetensors", save_ctfidf=True, save_embedding_model=False
    )
    scheme_path = model_dir / SCHEME_FILE
    scheme_path.write_text(
        json.dumps(scheme, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return model_dir, scheme_path


_LOADED: Dict[str, Tuple[Any, Dict[str, Any], bytes]] = {}


def load(model_dir: Path) -> Tuple[Any, Dict[str, Any], bytes]:
    """`(model, topic-scheme.json, its bytes)` of a fitted model folder; once per folder in a process."""
    key = str(Path(model_dir).resolve())
    if key not in _LOADED:
        BERTopic = _bertopic()
        scheme_path = Path(model_dir) / SCHEME_FILE
        if not scheme_path.is_file():
            raise RuntimeError(
                f"a fitted topic model is required to convert this input, and {model_dir} holds no {SCHEME_FILE}"
            )
        data = scheme_path.read_bytes()
        model = BERTopic.load(str(model_dir))
        _LOADED[key] = (model, json.loads(data), data)
    return _LOADED[key]


def _sparse(row: Any, min_p: float) -> List[Dict[str, Any]]:
    total = float(row.sum())
    if total <= 0:
        return []
    dist = row / total
    keep = [(int(t), float(p)) for t, p in enumerate(dist) if p >= min_p]
    return [{"topic": t, "p": round(p, 4)} for t, p in sorted(keep, key=lambda tp: (-tp[1], tp[0]))]


def assign(
    model: Any, doc_id: str, scheme_ref: str, units: Sequence[Unit], params: TopicParams
) -> Dict[str, Any]:
    """The `topics` layer of one document: item, page and document distributions."""
    import numpy as np  # noqa: PLC0415

    layer: Dict[str, Any] = {
        "doc_id": doc_id,
        "scheme": scheme_ref,
        "document": [],
        "pages": [],
        "items": [],
    }
    if not units:
        return layer
    distr, _ = model.approximate_distribution(
        [u.text for u in units],
        window=params.window,
        stride=params.stride,
        use_embedding_model=False,
    )
    distr = np.asarray(distr, dtype=np.float64)
    rows = []
    for unit, row in zip(units, distr, strict=True):
        total = float(row.sum())
        rows.append(row / total if total > 0 else row)
        layer["items"].append({"item": unit.unit, "topics": _sparse(row, params.min_p)})
    page_sum: Dict[int, Any] = {}
    doc_sum = 0
    for unit, row in zip(units, rows, strict=True):
        for seg in unit.segments:
            weight = len(seg.text)
            page_sum[seg.page_index] = page_sum.get(seg.page_index, 0) + weight * row
            doc_sum = doc_sum + weight * row
    layer["pages"] = [
        {"page_index": p, "topics": _sparse(np.asarray(v), params.min_p)}
        for p, v in sorted(page_sum.items())
    ]
    layer["document"] = _sparse(np.asarray(doc_sum), params.min_p)
    return layer


def units_for(
    layer: Mapping[str, Any],
    record: Mapping[str, Any],
    excluded: Any,
    selected_types: Sequence[str],
) -> List[Unit]:
    """The units the topics read: items of a selected type, and pages with lines of their own, each with its
    record lines minus the excluded ones (furniture, boilerplate, `Trash` and `Empty`)."""
    from api_util.describe_items import record_pages, run_keys  # noqa: PLC0415

    _, labels = record_pages(record)
    by_key = {
        (str(x["page"]), int(x["line"])): x
        for x in record.get("lines") or []
        if isinstance(x, dict)
    }
    units = []
    candidates = [u for u in layer["items"] if u["type"] in selected_types] + [
        p for p in layer["pages"] if p.get("lines")
    ]
    for unit in candidates:
        segments = [
            Segment(f"{page}:{line}", labels[page], str(by_key[(page, line)].get("text") or ""))
            for page, line in run_keys(unit.get("lines") or [])
            if (page, line) not in excluded and str(by_key[(page, line)].get("text") or "").strip()
        ]
        if segments:
            units.append(Unit(unit["id"], segments))
    return units


__all__ = [
    "DEFAULT_ENCODER",
    "TopicParams",
    "Unit",
    "assign",
    "fit",
    "keybert_vocabulary",
    "load",
    "sample",
    "save",
    "unit_vectors",
    "units_for",
]
