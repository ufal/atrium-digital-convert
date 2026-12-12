#!/usr/bin/env python3
"""tools/describe_corpus.py — the describe layers over a corpus of chain outputs (research branch).

The per-document layers of `/describe` and `--describe` (`api_util/describe_layers.py`), for many documents at
once, from the outputs the other tools wrote, with the two steps that need a corpus:

* **corpus repetition**: near-duplicate items across documents (MinHash LSH, checked by exact Jaccard), a cluster
  over at least `--boilerplate-min-docs` documents being boilerplate (`repetition.clusters.json`);
* **the topic fit** (`--fit-topics`): BERTopic over the selected items of every document, with the records' KeyBERT
  keywords as the vocabulary (`topics.model/`, with `topic-scheme.json` in it), which `/describe` then loads
  (`DESCRIBE_TOPIC_MODEL`).

It is also the path for scans and images, which `/describe` does not take. Inputs, by `doc_id`: the records
(`--records`, any `*.json`), their stored docprocs (`--docproc`: `<doc_id>.docproc.json` or
`<doc_id>.<producer>.docproc.json`) and TEITOK files (`--teitok`: `<doc_id>.teitok.xml`). Outputs in `--out-dir`:
`<doc_id>.<layer>.json` per document and layer asked for, the corpus files, a counts-only `summary.json`, and the
run's paradata in `paradata/`: every file read and written by file name and SHA-512, `stored: false`
(atrium-project#84 decisions 1 and 2), the selection rules in `parameters`, `sampled` and `split` in `limits`.

A document whose inputs fail gets no file at all; it is listed among the paradata's skipped files, the run goes on,
and it exits 1 at the end.

    python3 tools/describe_corpus.py --records R/ --docproc D/ --teitok T/ --out-dir out/ \\
        --layers items,repetition,topics,embeddings --fit-topics
    python3 tools/describe_corpus.py search --run out/ --query "zahloubený objekt s keramikou" --top 10
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from api_util import describe_embeddings as emb  # noqa: E402
from api_util import describe_items as di  # noqa: E402
from api_util import describe_layers as dl  # noqa: E402
from api_util import describe_repetition as rep  # noqa: E402
from api_util import describe_topics as top  # noqa: E402
from atrium_limits import ContentLimitError  # noqa: E402

PROGRAM = "digital-convert"
CLUSTERS_FILE = "repetition.clusters.json"
SUMMARY_FILE = "summary.json"


@dataclass
class Doc:
    doc_id: str
    record_path: Path
    record: Dict[str, Any]
    docproc_path: Optional[Path] = None
    teitok_path: Optional[Path] = None
    items: Optional[Dict[str, Any]] = None
    files: List[Path] = field(default_factory=list)


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, data: Any) -> Path:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    return path


def discover(
    records: Path, docproc: Optional[Path], teitok: Optional[Path]
) -> Tuple[List[Doc], List[Tuple[Path, str]]]:
    """The documents by `doc_id`, with their docproc and TEITOK files; and the inputs that cannot be used."""
    docs: Dict[str, Doc] = {}
    bad: List[Tuple[Path, str]] = []
    for path in sorted(records.glob("*.json")):
        try:
            record = _json(path)
            doc_id = str(record["doc_id"])
        except (ValueError, KeyError, TypeError) as exc:
            bad.append((path, f"not a record: {exc}"))
            continue
        if doc_id in docs:
            raise SystemExit(
                f"two records carry doc_id {doc_id!r}: {docs[doc_id].record_path.name}, {path.name}"
            )
        doc = Doc(doc_id, path, record)
        if docproc is not None:
            found = sorted(
                {*docproc.glob(f"{doc_id}.docproc.json"), *docproc.glob(f"{doc_id}.*.docproc.json")}
            )
            if len(found) > 1:
                bad.append((path, f"{len(found)} docprocs for {doc_id}: name the stored one only"))
                continue
            doc.docproc_path = found[0] if found else None
        if teitok is not None:
            candidate = teitok / f"{doc_id}.teitok.xml"
            doc.teitok_path = candidate if candidate.is_file() else None
        docs[doc_id] = doc
    return list(docs.values()), bad


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="describe_corpus.py", description=__doc__.split("\n\n")[0])
    p.add_argument(
        "--records", type=Path, required=True, help="a folder of records (atrium/document-json)"
    )
    p.add_argument("--docproc", type=Path, help="a folder of stored docprocs, by doc_id")
    p.add_argument(
        "--teitok", type=Path, help="a folder of TEITOK files, by doc_id (needed for embeddings)"
    )
    p.add_argument("--out-dir", type=Path, required=True)
    p.add_argument(
        "--layers",
        default="items,repetition",
        help=f"a comma-separated subset of {','.join(dl.LAYERS)}",
    )
    g = p.add_mutually_exclusive_group()
    g.add_argument(
        "--fit-topics",
        action="store_true",
        help="fit the topic model on this corpus (topics.model/)",
    )
    g.add_argument("--topic-model", help="a topic model folder a run with --fit-topics wrote")
    p.add_argument(
        "--embed-model",
        default=None,
        help=f"the encoder of the embeddings (default ${dl.ENV_EMBED_MODEL}, else {emb.DEFAULT_MODEL})",
    )
    p.add_argument(
        "--device", default=None, help="the encoders' device (default: the library's choice)"
    )
    p.add_argument("--chunk-tokens", type=int, default=emb.DEFAULT_CHUNK_TOKENS)
    p.add_argument("--furniture-min-pages", type=int, default=3)
    p.add_argument(
        "--band",
        type=float,
        default=0.12,
        help="the share of a page's height that is its top or bottom band",
    )
    p.add_argument("--dup-threshold", type=float, default=0.8)
    p.add_argument("--min-words", type=int, default=8)
    p.add_argument("--boilerplate-min-docs", type=int, default=3)
    p.add_argument("--topic-encoder", default=top.DEFAULT_ENCODER)
    p.add_argument("--topic-min-size", type=int, default=10)
    p.add_argument("--umap-neighbors", type=int, default=15)
    p.add_argument("--min-p", type=float, default=0.05)
    p.add_argument("--fit-max-items", type=int, default=200_000)
    p.add_argument("--seed", type=int, default=42)
    return p


def search_main(argv: Sequence[str]) -> int:
    p = argparse.ArgumentParser(
        prog="describe_corpus.py search", description="The items closest to a query."
    )
    p.add_argument(
        "--run", type=Path, required=True, help="the --out-dir of a run that wrote embeddings"
    )
    p.add_argument("--query", required=True)
    p.add_argument("--top", type=int, default=10)
    p.add_argument("--level", choices=("items", "pages", "chunks"), default="items")
    args = p.parse_args(argv)
    try:
        hits = emb.search(args.run, args.query, args.top, args.level)
    except (di.LayerInputError, ValueError) as exc:
        print(f"search: {exc}", file=sys.stderr)
        return 1
    for hit in hits:
        print(json.dumps(hit, ensure_ascii=False))
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["search"]:
        return search_main(argv[1:])
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        layers = dl.parse_layers(args.layers)
    except di.LayerInputError as exc:
        parser.error(str(exc))
    if not layers:
        parser.error("--layers names no layer")
    if "topics" in layers and not (args.fit_topics or args.topic_model):
        parser.error("the topics need --fit-topics or --topic-model")
    if "embeddings" in layers and args.teitok is None:
        parser.error("the embeddings need --teitok")
    if not args.records.is_dir():
        parser.error(f"--records {args.records} is not a folder")
    args.out_dir.mkdir(parents=True, exist_ok=True)

    repetition = rep.RepetitionParams(
        furniture_min_pages=args.furniture_min_pages,
        band=args.band,
        dup_threshold=args.dup_threshold,
        min_words=args.min_words,
        boilerplate_min_docs=args.boilerplate_min_docs,
        seed=1,
    )
    topic_params = top.TopicParams(
        encoder=args.topic_encoder,
        min_topic_size=args.topic_min_size,
        umap_neighbors=args.umap_neighbors,
        seed=args.seed,
        min_p=args.min_p,
        fit_max_items=args.fit_max_items,
    )
    settings = dl.LayerSettings.from_env(
        embed_model=args.embed_model,
        chunk_tokens=args.chunk_tokens,
        repetition=repetition,
        topics=topic_params,
        device=args.device,
    )
    config: Dict[str, Any] = {"mode": "describe_corpus", **settings.config(layers)}
    if args.fit_topics:
        config["topic_fit"] = {"encoder": args.topic_encoder, **topic_params.as_config()}

    from atrium_paradata import ParadataLogger  # noqa: PLC0415

    run = ParadataLogger(
        PROGRAM,
        config,
        paradata_dir=str(args.out_dir / "paradata"),
        output_types=["json"],
        config_dir=str(REPO_ROOT),
    )
    docs, bad = discover(args.records, args.docproc, args.teitok)
    for path, reason in bad:
        run.log_skip(str(path), reason)
    failed: Dict[str, str] = {}
    written: List[Path] = []
    full = dl.needed(layers)

    # Phase A: the items of every document.
    for doc in docs:
        try:
            if "embeddings" in layers and doc.teitok_path is None:
                raise di.LayerInputError(di.MISSING, f"no {doc.doc_id}.teitok.xml in --teitok")
            docproc = _json(doc.docproc_path) if doc.docproc_path else None
            if docproc is not None:
                dl.check_docproc(docproc)
            doc.items = di.build_items(doc.record, docproc)
        except (di.LayerInputError, ValueError, KeyError) as exc:
            failed[doc.doc_id] = f"{getattr(exc, 'cause', type(exc).__name__)}: {exc}"
    live = [d for d in docs if d.doc_id not in failed]

    # Phase B: corpus repetition.
    corpus_refs: Dict[str, Dict[str, Any]] = {}
    clusters_summary: Dict[str, int] = {}
    if "repetition" in full and live:
        clusters, refs = rep.corpus_clusters([(d.items, d.record) for d in live], repetition)
        dl.validate("repetition-clusters", clusters)
        data = (json.dumps(clusters, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        path = args.out_dir / CLUSTERS_FILE
        path.write_bytes(data)
        written.append(path)
        ref = rep.scheme_ref("repetition", data)
        corpus_refs = {
            d.doc_id: {"clusters": ref, "passages": refs.get(d.doc_id, [])} for d in live
        }
        clusters_summary = {
            "clusters": len(clusters["clusters"]),
            "boilerplate": sum(1 for c in clusters["clusters"] if c["boilerplate"]),
        }
        run.log_component("datasketch", version=dl._version("datasketch"))

    # Phase C: the topic model.
    topic_model = None
    topics_summary: Dict[str, Any] = {}
    splits = 0
    window = None
    if "topics" in layers:
        if args.fit_topics:
            units: List[top.Unit] = []
            for d in live:
                repetition_layer = {
                    "furniture": rep.furniture(d.record, repetition),
                    "corpus": corpus_refs.get(d.doc_id),
                }
                excluded = dl.excluded_line_keys(d.record, repetition_layer, True)
                units += top.units_for(d.items, d.record, excluded, dl.selected_types("topics"))
            vocabulary, vocab_docs = top.keybert_vocabulary([d.record for d in live])
            fit_units, left_out = top.sample(units, args.fit_max_items)
            encoder = emb.load_encoder(args.topic_encoder, args.device)
            try:
                model, scheme, fit_splits = top.fit(
                    fit_units, vocabulary, encoder, topic_params, encoder.window
                )
            except (ValueError, ContentLimitError) as exc:
                run.fail(f"topic fit: {exc}")
                run.finalize(input_total=len(docs), processed_total=0)
                print(f"describe_corpus: the topic fit failed: {exc}", file=sys.stderr)
                return 1
            dl.validate("topic-scheme", scheme)
            model_dir, scheme_path = top.save(model, scheme, args.out_dir)
            written.append(model_dir)
            splits += fit_splits
            window = encoder.window
            topic_model = (model, scheme, scheme_path.read_bytes())
            run.set_parameter(
                "topic_vocabulary", {"terms": len(vocabulary), "documents": vocab_docs}
            )
            if left_out:
                run.note_limit(
                    "fit_max_items",
                    args.fit_max_items,
                    "sampled",
                    left_out,
                    f"the topics were fitted on {len(fit_units)} of {len(units)} items, a deterministic sample by "
                    "the SHA-1 of the item id; every item is assigned",
                )
            topics_summary = {
                "topics": len(scheme["topics"]),
                "fitted_on": scheme["units"],
                "outliers": scheme["outliers"],
            }
            for name, module in (
                ("bertopic", "bertopic"),
                ("umap_learn", "umap-learn"),
                ("scikit_learn", "scikit-learn"),
            ):
                run.log_component(name, version=dl._version(module))
            run.log_component(
                dl.MODEL_COMPONENTS.get(args.topic_encoder, args.topic_encoder),
                version=encoder.revision,
            )
        else:
            topic_model = top.load(Path(args.topic_model))
            run.add_input_files(Path(args.topic_model) / top.SCHEME_FILE)

    # Phase D: the layers of every document.
    by_type: Dict[str, int] = {}
    counts = {"furniture": 0, "duplicates": 0, "chunks": 0}
    last: Optional[dl.LayerResult] = None
    for d in live:
        try:
            result = dl.build_layers(
                layers,
                d.record,
                _json(d.docproc_path) if d.docproc_path else None,
                d.teitok_path,
                settings,
                corpus=corpus_refs.get(d.doc_id),
                topic_model=topic_model,
            )
        except (di.LayerInputError, ContentLimitError, ValueError, KeyError) as exc:
            failed[d.doc_id] = f"{getattr(exc, 'cause', type(exc).__name__)}: {exc}"
            continue
        for name, layer in result.layers.items():
            written.append(_write(args.out_dir / f"{d.doc_id}.{name}.json", layer))
        splits += result.splits
        window = result.window or window
        last = result
        for t, n in d.items["summary"]["by_type"].items():
            by_type[t] = by_type.get(t, 0) + n
        if "repetition" in result.layers:
            counts["furniture"] += len(result.layers["repetition"]["furniture"])
            counts["duplicates"] += len(result.layers["repetition"]["duplicates"])
        if "embeddings" in result.layers:
            counts["chunks"] += len(result.layers["embeddings"]["chunks"])

    for doc_id, reason in sorted(failed.items()):
        doc = next(x for x in docs if x.doc_id == doc_id)
        run.log_skip(str(doc.record_path), reason)
    ok = [d for d in live if d.doc_id not in failed]
    summary = {
        "documents": {"read": len(docs), "written": len(ok), "failed": len(failed) + len(bad)},
        "layers": layers,
        "items_by_type": dict(sorted(by_type.items())),
        "repetition": {
            **(
                {"furniture": counts["furniture"], "duplicates": counts["duplicates"]}
                if "repetition" in layers
                else {}
            ),
            **clusters_summary,
        },
        "topics": topics_summary,
        "embeddings": {"chunks": counts["chunks"]} if "embeddings" in layers else {},
    }
    written.append(_write(args.out_dir / SUMMARY_FILE, summary))

    # The paradata: every file read and written, by file name and SHA-512.
    run.set_parameter("describe_selection", dl.selection_statements(full))
    if last is not None:
        if last.encoder_revision:
            run.set_parameter("embed_revision", last.encoder_revision)
        for name, version in last.components:
            run.log_component(name, version=version)
    if splits:
        run.note_limit(
            emb.WINDOW_LIMIT,
            window,
            "split",
            splits,
            "a sentence or line over the encoder's window was encoded in parts that fit, at word boundaries",
        )
    run.add_input_files(*[d.record_path for d in docs])
    run.add_input_files(*[d.docproc_path for d in docs if d.docproc_path])
    run.add_input_files(*[d.teitok_path for d in docs if d.teitok_path])
    run.add_output_files(*written)
    run.log_success("json", len(ok))
    run.finalize(input_total=len(docs), processed_total=len(ok))
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if failed or bad:
        print(
            f"{len(failed) + len(bad)} document(s) failed; see the paradata's skipped files",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
