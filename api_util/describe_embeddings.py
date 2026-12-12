"""api_util/describe_embeddings.py — the `embeddings` layer: vectors of a document's sentences, for semantic search.

The text is the TEITOK file's: its `<s>` sentences (nlp-enrich's segmentation), each placed in a content item
(`describe_items.place_sentences`). A chunk is whole sentences of one item on one page, up to `chunk_tokens` tokens
of the model's own tokenizer. Nothing is truncated: every chunk is counted before it is encoded and must fit the
model's window (`max_seq_length`); a sentence over the window is split at word boundaries into parts that fit, and
the split is counted for the run's paradata (`limits`, effect `split`). A part that still does not fit raises
`ContentLimitError`: the document fails, nothing of it is written (atrium-project#84, D13).

Item and page vectors are the token-weighted mean of their chunks, normalised. Vectors are float32 little-endian,
base64, with `dim`. The model is not written into the layer: the run's paradata name it, and `search` reads it
there, refusing any file the run did not write.

The same chunker feeds the topic model's encoder (`describe_topics`), whose window is much shorter.
"""

from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

from atrium_limits import ContentLimitError

DEFAULT_MODEL = "BAAI/bge-m3"
DEFAULT_CHUNK_TOKENS = 512
ENCODING = "float32-le-base64"
#: The `/info`-style key the `split` notes and the window failure name.
WINDOW_LIMIT = "embed_window_tokens"


class Encoder:
    """What the layers need of an encoder: a name, a window and a token count, and normalised vectors."""

    name: str = ""
    revision: Optional[str] = None
    window: int = 0
    dim: int = 0

    def count(self, text: str) -> int:  # pragma: no cover - interface
        raise NotImplementedError

    def encode(self, texts: Sequence[str]) -> Any:  # pragma: no cover - interface
        raise NotImplementedError


class SentenceTransformerEncoder(Encoder):
    """A sentence-transformers model, loaded once (`load_encoder`). The window is the model's `max_seq_length`;
    tokens are counted with its own tokenizer, special tokens included, so a chunk that fits is never cut."""

    def __init__(self, name: str, device: Optional[str] = None) -> None:
        from api_util.digital_ir import missing_dependency  # noqa: PLC0415

        try:
            from sentence_transformers import SentenceTransformer  # noqa: PLC0415
        except ImportError as exc:
            raise missing_dependency(
                "sentence-transformers", "sentence_transformers", "requirements_describe.txt"
            ) from exc
        try:
            self._model = SentenceTransformer(name, device=device)
        except Exception as exc:  # weights not in the cache, offline, or no such model
            raise RuntimeError(
                f"the encoder {name} is required to convert this input but cannot be loaded ({exc}). "
                "Put its weights in the Hugging Face cache (HF_HOME) first."
            ) from exc
        self.name = name
        self.window = int(self._model.max_seq_length)
        dimension = (
            getattr(self._model, "get_embedding_dimension", None)
            or self._model.get_sentence_embedding_dimension
        )
        self.dim = int(dimension())
        config = getattr(getattr(self._model[0], "auto_model", None), "config", None)
        self.revision = getattr(config, "_commit_hash", None)
        self.device = str(self._model.device)

    def count(self, text: str) -> int:
        return len(
            self._model.tokenizer(text, add_special_tokens=True, truncation=False)["input_ids"]
        )

    def encode(self, texts: Sequence[str]) -> Any:
        import numpy as np  # noqa: PLC0415

        vectors = self._model.encode(
            list(texts),
            batch_size=16,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return np.asarray(vectors, dtype=np.float32)


_ENCODERS: Dict[Tuple[str, Optional[str]], Encoder] = {}


def load_encoder(name: str, device: Optional[str] = None) -> Encoder:
    """One encoder per model and device in a process (the service keeps it between requests)."""
    key = (name, device)
    if key not in _ENCODERS:
        _ENCODERS[key] = SentenceTransformerEncoder(name, device=device)
    return _ENCODERS[key]


# ── chunks ─────────────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Segment:
    """A unit of text that is never cut unless it alone is over the window: a TEITOK sentence (embeddings) or a
    record line (topics)."""

    sid: str
    page_index: int
    text: str


@dataclass
class Chunk:
    unit: str
    page_index: int
    first: str
    last: str
    text: str
    part: Optional[Tuple[int, int]] = None
    tokens: int = 0


@dataclass
class Chunking:
    chunks: List[Chunk] = field(default_factory=list)
    splits: int = 0


def _split_words(text: str, encoder: Encoder) -> List[str]:
    words = text.split()
    parts: List[str] = []
    current: List[str] = []
    for word in words:
        trial = " ".join(current + [word])
        if current and encoder.count(trial) > encoder.window:
            parts.append(" ".join(current))
            current = [word]
        else:
            current.append(word)
        if len(current) == 1 and encoder.count(word) > encoder.window:
            raise ContentLimitError(
                WINDOW_LIMIT,
                "stopped",
                1,
                f"one word is longer than the encoder's window of {encoder.window} tokens",
            )
    if current:
        parts.append(" ".join(current))
    return parts


def _flush(out: Chunking, unit: str, current: List[Segment]) -> None:
    """The segments gathered so far as one chunk, and an empty gathering."""
    if current:
        text = " ".join(s.text for s in current)
        out.chunks.append(Chunk(unit, current[0].page_index, current[0].sid, current[-1].sid, text))
        current.clear()


def chunk_units(
    units: Sequence[Tuple[str, Sequence[Segment]]], encoder: Encoder, chunk_tokens: int
) -> Chunking:
    """Chunks of whole segments of one unit and one page, up to `chunk_tokens` tokens; a segment over the window
    is split into parts (a `split`). Every chunk is checked against the window before it is returned."""
    out = Chunking()
    budget = min(chunk_tokens, encoder.window)
    for unit, segments in units:
        current: List[Segment] = []
        for seg in segments:
            text = seg.text.strip()
            if not text:
                continue
            seg = Segment(seg.sid, seg.page_index, text)
            if encoder.count(text) > encoder.window:
                _flush(out, unit, current)
                parts = _split_words(text, encoder)
                out.splits += 1
                for k, part in enumerate(parts, start=1):
                    out.chunks.append(
                        Chunk(unit, seg.page_index, seg.sid, seg.sid, part, (k, len(parts)))
                    )
                continue
            if current and (
                current[0].page_index != seg.page_index
                or encoder.count(" ".join([s.text for s in current] + [text])) > budget
            ):
                _flush(out, unit, current)
            current.append(seg)
        _flush(out, unit, current)
    for chunk in out.chunks:
        chunk.tokens = encoder.count(chunk.text)
        if chunk.tokens > encoder.window:
            raise ContentLimitError(
                WINDOW_LIMIT,
                "trimmed",
                1,
                f"a chunk of {chunk.tokens} tokens is over the window of {encoder.window}",
            )
    return out


def encode_chunks(chunks: Sequence[Chunk], encoder: Encoder) -> Any:
    import numpy as np  # noqa: PLC0415

    if not chunks:
        return np.zeros((0, encoder.dim), dtype=np.float32)
    return np.asarray(encoder.encode([c.text for c in chunks]), dtype=np.float32)


def weighted_means(
    chunks: Sequence[Chunk], vectors: Any, key: Callable[[Chunk], Any]
) -> Dict[Any, Any]:
    """The token-weighted, normalised mean vector of the chunks under each key."""
    import numpy as np  # noqa: PLC0415

    sums: Dict[Any, Any] = {}
    for chunk, vec in zip(chunks, vectors, strict=True):
        k = key(chunk)
        sums[k] = sums.get(k, 0) + float(chunk.tokens) * vec
    out = {}
    for k, total in sums.items():
        norm = float(np.linalg.norm(total))
        out[k] = (total / norm if norm else total).astype(np.float32)
    return out


def to_b64(vector: Any) -> str:
    import numpy as np  # noqa: PLC0415

    return base64.b64encode(np.asarray(vector, dtype="<f4").tobytes()).decode("ascii")


def from_b64(text: str, dim: int) -> Any:
    import numpy as np  # noqa: PLC0415

    vec = np.frombuffer(base64.b64decode(text), dtype="<f4")
    if vec.shape != (dim,):
        raise ValueError(f"a vector of {vec.shape[0]} values where {dim} were expected")
    return vec


def build_layer(
    doc_id: str,
    units: Sequence[Tuple[str, Sequence[Segment]]],
    encoder: Encoder,
    chunk_tokens: int = DEFAULT_CHUNK_TOKENS,
) -> Tuple[Dict[str, Any], int]:
    """`(embeddings layer, splits)` for the units' sentences."""
    chunking = chunk_units(units, encoder, chunk_tokens)
    vectors = encode_chunks(chunking.chunks, encoder)
    items = weighted_means(chunking.chunks, vectors, lambda c: c.unit)
    pages = weighted_means(chunking.chunks, vectors, lambda c: c.page_index)
    order = [u for u, _ in units if u in items]
    chunk_rows = []
    for chunk, vec in zip(chunking.chunks, vectors, strict=True):
        row: Dict[str, Any] = {
            "item": chunk.unit,
            "page_index": chunk.page_index,
            "sentences": [chunk.first, chunk.last],
        }
        if chunk.part:
            row["part"] = list(chunk.part)
        row["vector"] = to_b64(vec)
        chunk_rows.append(row)
    layer = {
        "doc_id": doc_id,
        "dim": int(encoder.dim),
        "encoding": ENCODING,
        "chunks": chunk_rows,
        "items": [{"item": u, "vector": to_b64(items[u])} for u in order],
        "pages": [{"page_index": p, "vector": to_b64(pages[p])} for p in sorted(pages)],
    }
    return layer, chunking.splits


# ── search ─────────────────────────────────────────────────────────────────────────────────────


def _sha512(path: Path) -> str:
    return hashlib.sha512(path.read_bytes()).hexdigest()


def run_outputs(run_dir: Path) -> Tuple[Dict[str, Any], Set[Tuple[str, str]]]:
    """The run's paradata record (the one file in `<run>/paradata/`) and its outputs as (name, SHA-512)."""
    files = sorted((run_dir / "paradata").glob("*.json"))
    if len(files) != 1:
        raise ValueError(
            f"{run_dir}/paradata holds {len(files)} paradata files; search needs the one of the run"
        )
    record = json.loads(files[0].read_text(encoding="utf-8"))
    outputs = {(o.get("name"), o.get("sha512")) for o in record.get("outputs") or []}
    return record, outputs


def search(
    run_dir: Path,
    query: str,
    top: int = 10,
    level: str = "items",
    encoder_factory: Optional[Callable[[str], Encoder]] = None,
) -> List[Dict[str, Any]]:
    """The `top` items (or pages, or chunks) of a run's embeddings closest to `query` (cosine).

    The encoder is the one the run's paradata name (`config.embed_model`), and every `*.embeddings.json` read must
    be an output of that run by file name and SHA-512; any other file is refused, since its vectors may be in
    another model's space."""
    import numpy as np  # noqa: PLC0415

    from api_util.describe_items import MISMATCH, LayerInputError  # noqa: PLC0415

    record, outputs = run_outputs(run_dir)
    model = (record.get("config") or {}).get("embed_model")
    if not model:
        raise LayerInputError(
            MISMATCH, "the run's paradata name no embedding model: it wrote no embeddings"
        )
    rows: List[Tuple[Dict[str, Any], Any]] = []
    for path in sorted(run_dir.glob("*.embeddings.json")):
        if (path.name, _sha512(path)) not in outputs:
            raise LayerInputError(
                MISMATCH,
                f"{path.name} is not an output of this run: its vectors may be another model's",
            )
        layer = json.loads(path.read_text(encoding="utf-8"))
        dim = int(layer["dim"])
        for row in layer[level]:
            hit = {"doc_id": layer["doc_id"], **{k: v for k, v in row.items() if k != "vector"}}
            rows.append((hit, from_b64(row["vector"], dim)))
    if not rows:
        return []
    encoder = (encoder_factory or load_encoder)(model)
    q = np.asarray(encoder.encode([query]), dtype=np.float32)[0]
    matrix = np.stack([v for _, v in rows])
    scores = matrix @ q
    order = sorted(range(len(rows)), key=lambda i: (-float(scores[i]), i))[:top]
    return [{**rows[i][0], "score": round(float(scores[i]), 4)} for i in order]
