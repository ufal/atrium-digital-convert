"""api_util/describe_layers.py — the research layers of `/describe` and `--describe`, and of the batch tool.

A caller asks for any of `items`, `repetition`, `topics`, `embeddings` (`parse_layers`); a layer's dependencies are
computed, but only the layers asked for are returned. The inputs are outputs the other tools already wrote: the
full record (`atrium/document-json`), its stored docproc (`atr/docproc-json`) and nlp-enrich's TEITOK file
(`atr/teitok-xml`); the topics need a model the batch tool fitted on a corpus. Nothing here calls another service,
and nothing changes the record or the docproc (atrium-project#84: research branch only).

Every layer is checked against its JSON Schema in `schemas/describe/` before it is returned. A layer whose inputs
are missing, unreadable or do not belong together raises `LayerInputError` (the service's 422 with a `cause`); a
missing package, model or fitted topic model raises the converter's `missing_dependency`-style `RuntimeError`
(501); a chunk over the encoder's window raises `ContentLimitError`. No layer is ever returned in part.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from api_util import describe_embeddings as emb
from api_util import describe_items as di
from api_util import describe_repetition as rep
from api_util import describe_topics as top
from api_util.describe_items import INVALID, MISSING, UNKNOWN_LAYER, LayerInputError

LAYERS: Tuple[str, ...] = ("items", "repetition", "topics", "embeddings")
NEEDS: Dict[str, Tuple[str, ...]] = {
    "items": (),
    "repetition": ("items",),
    "topics": ("items", "repetition"),
    "embeddings": ("items", "repetition"),
}
#: Deployment settings, read only by these layers (tests/env_contract_data.py: NOT_PUBLISHED).
ENV_EMBED_MODEL = "DESCRIBE_EMBED_MODEL"
ENV_TOPIC_MODEL = "DESCRIBE_TOPIC_MODEL"
#: Component rows of para_config.txt for the default models (configparser lower-cases keys, so not the model ids).
MODEL_COMPONENTS = {emb.DEFAULT_MODEL: "bge_m3", top.DEFAULT_ENCODER: "keybert_model"}
SCHEMAS = {
    "items": "items.schema.json",
    "repetition": "repetition.schema.json",
    "topics": "topics.schema.json",
    "embeddings": "embeddings.schema.json",
    "topic-scheme": "topic-scheme.schema.json",
    "repetition-clusters": "repetition-clusters.schema.json",
}


def parse_layers(value: Any) -> List[str]:
    """The layers asked for, in their canonical order: a comma-separated string or a list; unknown names refused."""
    if value is None:
        return []
    parts = value.split(",") if isinstance(value, str) else list(value)
    names = [str(p).strip() for p in parts if str(p).strip()]
    unknown = sorted({n for n in names if n not in LAYERS})
    if unknown:
        raise LayerInputError(
            UNKNOWN_LAYER, f"unknown layer(s) {unknown}: ask for any of {list(LAYERS)}"
        )
    return [name for name in LAYERS if name in names]


def needed(layers: Sequence[str]) -> List[str]:
    out = set(layers)
    for name in layers:
        out |= set(NEEDS[name])
    return [name for name in LAYERS if name in out]


@lru_cache(maxsize=None)
def _validator(name: str):
    import jsonschema  # noqa: PLC0415

    schema = json.loads((di.SCHEMA_DIR / SCHEMAS[name]).read_text(encoding="utf-8"))
    return jsonschema.Draft202012Validator(schema)


def validate(name: str, data: Mapping[str, Any]) -> None:
    """A layer or corpus file against its schema; a failure is this code's error, never the caller's."""
    errors = sorted(_validator(name).iter_errors(data), key=lambda e: list(e.path))
    if errors:
        first = errors[0]
        raise RuntimeError(
            f"the {name} output fails its own schema at {list(first.path)}: {first.message}"
        )


def check_docproc(docproc: Mapping[str, Any]) -> None:
    """The stored docproc against digital-convert's docproc proposal schema (it admits the ATR's docproc)."""
    import jsonschema  # noqa: PLC0415

    from api_util.docproc_writer import PROPOSAL_SCHEMA  # noqa: PLC0415

    schema = json.loads(Path(PROPOSAL_SCHEMA).read_text(encoding="utf-8"))
    errors = list(jsonschema.Draft202012Validator(schema).iter_errors(docproc))
    if errors:
        raise LayerInputError(
            INVALID, f"the docproc is not a docproc document: {errors[0].message}"
        )


def selected_types(layer: str) -> List[str]:
    concepts = di.load_scheme()["concepts"]
    if layer == "topics":
        return [t for t, c in concepts.items() if c["topics"] is True]
    return [t for t, c in concepts.items() if c["embeddings"] in (True, "labels")]


def selection_statements(layers: Sequence[str]) -> Dict[str, str]:
    """The selection rules, for the paradata `parameters`: an item without topics or vectors was not selected."""
    excluded = ", ".join(di.load_scheme()["excluded_line_categories"])
    out = {
        "items": "every page of the record, and every docproc block that heads an item; every record line and "
        "every docproc block is in exactly one item",
    }
    if "repetition" in layers:
        out["repetition"] = (
            "furniture: one digit-masked line in the top or bottom band of at least the set number of pages; "
            "duplicates: items and pages of at least the set number of words, by exact Jaccard of 5-character "
            "shingles"
        )
    if "topics" in layers:
        out["topics"] = (
            f"items of the types {selected_types('topics')} and pages with lines of their own, without the lines "
            f"of running furniture, of boilerplate clusters and of the categories {excluded}; an item without "
            "topics was not selected or holds no term of the vocabulary"
        )
    if "embeddings" in layers:
        out["embeddings"] = (
            f"items of the types {selected_types('embeddings')} and pages holding sentences of their own, without "
            f"the sentences of running furniture and of the categories {excluded}; an item without a vector was "
            "not selected"
        )
    return out


@dataclass
class LayerSettings:
    """What shapes the layers. The models come from the deployment (`DESCRIBE_EMBED_MODEL`,
    `DESCRIBE_TOPIC_MODEL`) or the command line; tests pass their own encoder factory."""

    embed_model: str = emb.DEFAULT_MODEL
    topic_model: Optional[str] = None
    chunk_tokens: int = emb.DEFAULT_CHUNK_TOKENS
    repetition: rep.RepetitionParams = field(default_factory=rep.RepetitionParams)
    topics: top.TopicParams = field(default_factory=top.TopicParams)
    device: Optional[str] = None
    encoder_factory: Optional[Callable[..., emb.Encoder]] = None

    @classmethod
    def from_env(cls, **overrides: Any) -> "LayerSettings":
        values: Dict[str, Any] = {
            "embed_model": os.environ.get(ENV_EMBED_MODEL) or emb.DEFAULT_MODEL,
            "topic_model": os.environ.get(ENV_TOPIC_MODEL) or None,
        }
        values.update({k: v for k, v in overrides.items() if v is not None})
        return cls(**values)

    def config(self, layers: Sequence[str]) -> Dict[str, Any]:
        """The settings that shaped the layers asked for, for the paradata `config` (no path)."""
        out: Dict[str, Any] = {"layers": list(layers)}
        full = needed(layers)
        if "repetition" in full:
            out["repetition"] = self.repetition.as_config()
        if "topics" in layers:
            out["topics"] = {
                "min_p": self.topics.min_p,
                "window": self.topics.window,
                "stride": self.topics.stride,
            }
        if "embeddings" in layers:
            out["embed_model"] = self.embed_model
            out["chunk_tokens"] = self.chunk_tokens
        return out


@dataclass
class LayerResult:
    """The layers asked for, and what the run's paradata record of them."""

    layers: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    splits: int = 0
    window: Optional[int] = None
    components: List[Tuple[str, Optional[str]]] = field(default_factory=list)
    encoder_revision: Optional[str] = None
    topic_scheme: Optional[Tuple[str, bytes]] = None

    def record(self, run: Any, layers: Sequence[str]) -> None:
        """Into a `ParadataLogger`: the selection rules, the components, the `split` note, the topic scheme read."""
        if run is None:
            return
        run.set_parameter("describe_selection", selection_statements(needed(layers)))
        if self.encoder_revision:
            run.set_parameter("embed_revision", self.encoder_revision)
        for name, version in self.components:
            run.log_component(name, version=version)
        if self.splits:
            run.note_limit(
                emb.WINDOW_LIMIT,
                self.window,
                "split",
                self.splits,
                "a sentence over the encoder's window was encoded in parts that fit, at word boundaries",
            )
        if self.topic_scheme is not None:
            name, data = self.topic_scheme
            run.add_input(name, data, media_type="application/json", stored=False)


def _version(module: str) -> Optional[str]:
    try:
        from importlib.metadata import version  # noqa: PLC0415

        return version(module)
    except Exception:  # noqa: BLE001 - a version is a nicety
        return None


def excluded_line_keys(
    record: Mapping[str, Any], repetition: Optional[Mapping[str, Any]], boilerplate: bool
) -> Set[Tuple[str, int]]:
    """Record lines the topics (`boilerplate=True`) or the embeddings leave out: running furniture, the scheme's
    excluded line categories and, for the topics, boilerplate passages."""
    categories = set(di.load_scheme()["excluded_line_categories"])
    keys = {
        (str(x["page"]), int(x["line"]))
        for x in record.get("lines") or []
        if isinstance(x, dict) and x.get("categ") in categories
    }
    if repetition:
        keys |= rep.furniture_keys(repetition.get("furniture") or [])
        if boilerplate:
            for p in (repetition.get("corpus") or {}).get("passages") or []:
                if p.get("boilerplate"):
                    keys |= set(di.run_keys(p.get("lines") or []))
    return keys


def embedding_units(
    items: Mapping[str, Any],
    record: Mapping[str, Any],
    sentences: Sequence[di.Sentence],
    owner: Mapping[str, str],
    excluded: Set[Tuple[str, int]],
) -> List[Tuple[str, List[emb.Segment]]]:
    """Per selected unit, its sentences in document order, without those of excluded lines.

    A sentence some record lines name is left out when all of them are excluded; one no line names, when every line
    of its item is."""
    types = set(selected_types("embeddings"))
    named: Dict[str, List[Tuple[str, int]]] = {}
    for line in record.get("lines") or []:
        if isinstance(line, dict) and line.get("teitok_ref"):
            named.setdefault(line["teitok_ref"], []).append((str(line["page"]), int(line["line"])))
    unit_lines = {
        u["id"]: di.run_keys(u.get("lines") or [])
        for u in list(items["items"]) + list(items["pages"])
    }
    keep = {u["id"] for u in items["items"] if u["type"] in types} | {
        p["id"] for p in items["pages"]
    }
    out: Dict[str, List[emb.Segment]] = {}
    for s in sentences:
        unit = owner[s.sid]
        if unit not in keep:
            continue
        keys = named.get(s.sid) or unit_lines.get(unit) or []
        if keys and all(k in excluded for k in keys):
            continue
        out.setdefault(unit, []).append(emb.Segment(s.sid, s.page_index, s.text))
    order = [u["id"] for u in items["items"]] + [p["id"] for p in items["pages"]]
    return [(u, out[u]) for u in order if u in out]


def build_layers(
    requested: Sequence[str],
    record: Optional[Mapping[str, Any]],
    docproc: Optional[Mapping[str, Any]],
    teitok: Any = None,
    settings: Optional[LayerSettings] = None,
    corpus: Optional[Mapping[str, Any]] = None,
    topic_model: Any = None,
) -> LayerResult:
    """The layers `requested` of one document.

    `teitok` is a path or the file's bytes; `corpus` the document's corpus repetition (`{"clusters": ref,
    "passages": [...]}`, batch tool only); `topic_model` a loaded `(model, topic-scheme.json, its bytes)`, else
    `settings.topic_model` is loaded."""
    settings = settings or LayerSettings()
    result = LayerResult()
    layers = parse_layers(requested)
    if not layers:
        return result
    full = needed(layers)
    if record is None or not record.get("pages") or not record.get("doc_id"):
        raise LayerInputError(
            MISSING, "the layers need the full record (its pages and lines), not a seed"
        )
    if docproc is not None:
        check_docproc(docproc)
    built: Dict[str, Dict[str, Any]] = {}
    items = di.build_items(record, docproc)
    sentences: List[di.Sentence] = []
    owner: Dict[str, str] = {}
    if teitok is not None:
        title, sentences = di.read_teitok_sentences(teitok)
        owner = di.place_sentences(items, record, title, sentences)
    elif "embeddings" in layers:
        raise LayerInputError(
            MISSING, "the embeddings are made from the TEITOK file: send it (teitok_xml, --teitok)"
        )
    built["items"] = items
    if "repetition" in full:
        repetition = rep.document_layer(items, record, settings.repetition)
        if corpus:
            repetition["corpus"] = dict(corpus)
        built["repetition"] = repetition
    if "topics" in layers:
        model, _, data = topic_model or _load_topics(settings.topic_model)
        ref = rep.scheme_ref("topics", data)
        units = top.units_for(
            items,
            record,
            excluded_line_keys(record, built.get("repetition"), True),
            selected_types("topics"),
        )
        built["topics"] = top.assign(model, items["doc_id"], ref, units, settings.topics)
        result.topic_scheme = (top.SCHEME_FILE, data)
        result.components += [
            ("bertopic", _version("bertopic")),
            ("scikit_learn", _version("scikit-learn")),
        ]
    if "embeddings" in layers:
        factory = settings.encoder_factory or emb.load_encoder
        encoder = factory(settings.embed_model, settings.device)
        units = embedding_units(
            items,
            record,
            sentences,
            owner,
            excluded_line_keys(record, built.get("repetition"), False),
        )
        built["embeddings"], result.splits = emb.build_layer(
            items["doc_id"], units, encoder, settings.chunk_tokens
        )
        result.window = encoder.window
        result.encoder_revision = getattr(encoder, "revision", None)
        component = MODEL_COMPONENTS.get(settings.embed_model, settings.embed_model)
        result.components += [
            ("sentence_transformers", _version("sentence-transformers")),
            ("torch", _version("torch")),
            (component, getattr(encoder, "revision", None)),
            ("numpy", _version("numpy")),
        ]
    for name in layers:
        validate(name, built[name])
        result.layers[name] = built[name]
    return result


def _load_topics(path: Optional[str]) -> Tuple[Any, Dict[str, Any], bytes]:
    if not path:
        raise RuntimeError(
            f"a fitted topic model is required to convert this input: set {ENV_TOPIC_MODEL} (or --topic-model) to "
            "a folder the batch tool wrote (tools/describe_corpus.py --fit-topics)"
        )
    return top.load(Path(path))
