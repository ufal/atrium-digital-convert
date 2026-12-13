# Strategy — the describe layers: Impresso-style content items on `research` (`/describe`, `--describe`)

> _Written **2026-12-11**, approved the same day; context: [atrium-project#84](https://github.com/ufal/atrium-project/issues/84)'s two levels. Implemented as planned, with two changes found while building it: the KeyBERT-style topic terms are computed from the window-checked item vectors (BERTopic's `KeyBERTInspired` would truncate at the encoder's 128 tokens), and the topic scheme is `topics.model/topic-scheme.json` (BERTopic writes its own `topics.json`)._

## Context

Impresso keeps two JSON layers: physical **pages** (regions → paragraphs → lines → tokens with coordinates, each
region pointing to its content item by `pOf`) and logical **issues** (typed content items `i[].m`: `id`, `tp`, `lg`,
`pp`, `ro`). Every enrichment (language, OCR quality, entities, topics, text reuse, embeddings) is a separate file
keyed by the item id (`ci_id`).

Since atrium-project#84, ATRIUM has the physical layer: docproc (`atr/docproc-json`: pages → blocks `p3-b7` → lines,
boxes, reading order). The record (`atrium/document-json`) holds positional lines plus the tools' enrichments. What
is missing is the logical layer (typed content units referring into docproc and the record) and enrichment files
keyed by those units. This plan adds both on the **`research` branch of atrium-digital-convert**, built only from
outputs the other tools already write, with three NLP enrichments not tried yet: repetitive text, topics linked to
KeyBERT, and TEITOK embeddings for later semantic search. A caller opts into each layer per request, on
`POST /describe` and on `--describe` alike.

| Impresso                                              | Taken here?                                                                                     |
|-------------------------------------------------------|-------------------------------------------------------------------------------------------------|
| page as the physical unit                             | yes: `page_index`, docproc pages; every page is an item                                         |
| typed content items, positional ids, `pOf` back-links | yes: sub-page items typed by semantic meaning, each listing its docproc blocks and record lines |
| article and section titles as index keys              | no                                                                                              |
| newspaper item types (`ad`, `weather`, …)             | no: a `content-item-type` scheme for reports                                                    |
| enrichments as separate files keyed by item id        | yes: `repetition`, `topics`, `embeddings`                                                       |
| `ts`, `model_id`, run ids inside content files        | no: run data stays in paradata, per the ATRIUM contract                                         |
| rebuilt full text with char offsets                   | no: items reference record line keys (`page`, `line`) and TEITOK sentence ids                   |

**AMČR fit.** AMČR keeps each file's derivatives at `record/{ident_cely}/file/{uuid}/<namespace>/<format>` with
`paradata/<namespace>/<format>` beside them. ATRIUM's `doc_id` is that file. So each per-document layer is one JSON
per file, shaped to fit such a slot later. Stand-in names, for the meeting only: `atrium/items-json`,
`atrium/repetition-json`, `atrium/topics-json`, `atrium/embeddings-json`. Until ARÚP decides, none is a
distribution. Corpus outputs (topic scheme, repetition clusters) have no AMČR slot and stay research artifacts.

**Guardrails.** Research branch only: no CI, image or release. No change to the record, docproc or paradata schemas;
no record block. No routing: `/describe`'s `route`/`route_reason` stay as they are and nothing new feeds them. No
decision models (#83). docproc `form_field` gets no form semantics. No translation. Layers built on LINDAT outputs
(TEITOK) fall under #78. With no `layers` requested, `/describe` and `--describe` answer exactly as today.

## The layers

Content only: no timestamps, paths, model ids or run ids. Each is checked against its JSON Schema before it is
returned or written.

**`items` — the logical layer.** Built from the full record, the stored docproc, and the TEITOK file when given.
Ids: page `CTX000000004:p5`; sub-page item `CTX000000004:p5-b2` (its head docproc block). A block nested in a figure
or table (`parent`) joins that item; a table continued across pages (`continuedFrom`/`continuedTo`) is one item over
several pages; a caption is its own item, linked both ways. Lines of a record without blocks (legacy PCSS) belong to
their page item.

```json
{"doc_id": "CTX000000004",
 "summary": {"pages": 9, "items": 31, "by_type": {"running_text": 14, "drawing": 1, "...": 0}},
 "pages": [{"id": "CTX000000004:p5", "page_index": 5, "page": "5", "content_status": "text", "category": "DRAW",
            "facets": ["graphical"], "quality_band": "Clear", "items": ["CTX000000004:p5-b0", "CTX000000004:p5-b2"]}],
 "items": [{"id": "CTX000000004:p5-b2", "type": "drawing", "pages": [5], "blocks": ["p5-b2", "p5-b2.t0"],
            "lines": [{"page": "5", "from": 4, "to": 6}], "sentences": [["s-41", "s-43"]],
            "caption": "CTX000000004:p5-b3", "lang": "cs", "quality": {"mean": 0.91, "by_categ": {"Clear": 3}},
            "entities": 2, "concepts": ["https://api.aiscr.cz/id/HES-…"]}]}
```

The `content-item-type` scheme is research-local, SKOS-shaped like `atrium_vocab` (ATRIUM-minted URIs under
`SKOS_BASE`, facets as collections). Types come from docproc block types and page categories, never from text.
"Topics" and "Embeddings" are the selection rules, recorded in paradata `parameters`.

| Type           | Facet      | From                                                                       | Topics | Embeddings |
|----------------|------------|----------------------------------------------------------------------------|--------|------------|
| `running_text` | textual    | `text`, `paragraph`, `list`, `list_item`                                   | yes    | yes        |
| `heading`      | structural | `heading`, `title`                                                         | no     | yes        |
| `table`        | tabular    | `table`                                                                    | no     | yes        |
| `photo`        | graphical  | `figure`/`image` on a `PHOTO`/`PHOTO_L` page                               | —      | labels     |
| `drawing`      | graphical  | `figure`/`image`/`chart` on a `DRAW`/`DRAW_L` page (plans, maps, sections) | —      | labels     |
| `figure`       | graphical  | `figure`/`image`/`chart` on any other or unclassified page                 | —      | labels     |
| `caption`      | apparatus  | `caption` (target from `parentBlockId`)                                    | yes    | yes        |
| `footnote`     | apparatus  | `footnote`                                                                 | no     | yes        |
| `reference`    | apparatus  | `reference`                                                                | no     | yes        |
| `toc`          | apparatus  | `toc`                                                                      | no     | no         |
| `furniture`    | furniture  | `header`, `footer`                                                         | no     | no         |
| `other`        | textual    | `formula`, `code`, `form_field`, `other`                                   | no     | yes        |

Page `facets` come from `atrium_vocab.COLLECTIONS["page-category"]`. Lines the line-quality model calls `Trash` or
`Empty` stay out of topics and embeddings, as they stay out of keyword-extract; repeated furniture and corpus
boilerplate (below) stay out of topics.

**`repetition` — repetitive text.** Per document: running furniture (one digit-masked line on at least
`--furniture-min-pages` pages, in the top or bottom band of the canvas) and near-duplicate items or pages (exact
Jaccard of character 5-gram shingles ≥ `--dup-threshold`). Corpus (batch tool only): MinHash LSH (datasketch) over
items of at least `--min-words` words, verified by exact Jaccard, clustered; a cluster spread over at least
`--boilerplate-min-docs` documents is boilerplate (legal and method paragraphs, organisation templates). Passages
are `item` plus a line range, never copied text. A document's corpus refs name the cluster file as
`repetition@<sha16>` (the first 16 hex of its SHA-512), the way the job crate names versions.

**`topics` — linked to KeyBERT.** Fitted once per corpus by the batch tool (BERTopic): the encoder is
keyword-extract's KeyBERT model (`paraphrase-multilingual-MiniLM-L12-v2`), the c-TF-IDF vocabulary is the records'
own KeyBERT keywords (`keywords.document`, `keywords.pages[]`, `method: keybert`), and the representation is
`KeyBERTInspired`. Topics are therefore described in the terms keyword-extract wrote. UMAP with a fixed seed;
scikit-learn's `HDBSCAN` at fit time. Assignment, per document, uses `approximate_distribution`, so no cluster
prediction is needed: sparse `{topic, p}` lists (p ≥ `--min-p`) per item, page and document. The corpus
`topics.json` holds each topic's id, size and weighted terms; a document's file names it as `topics@<sha16>`. The
fitted model (`topics.model/`) is saved with BERTopic's safetensors serialization, never as a pickle, since the
service loads it from a deployment path.

**`embeddings` — for semantic search.** BAAI/bge-m3 (MIT, 1024-d) over the TEITOK file's `<s>` sentences. A
sentence's item is its record line's (`lines[].teitok_ref` → line → item); a sentence no line names goes with the
one before it on its page; without a record, the `<pb>` page item. Chunks are whole sentences of one item, up to
`--chunk-tokens` (default 512) counted with the model's tokenizer. A sentence over the model's window is split, and
counted as `split`. Nothing is truncated: every chunk is checked before encoding. Per chunk: item, `page_index`,
sentence range, vector. Item and page vectors are the token-weighted, normalised mean of their chunks. Vectors are
float32 little-endian base64 with `dim`. The model is named only in the run's paradata; `search` refuses any file
that is not an output of the run whose paradata it reads.

## How a caller asks

**`POST /describe` (research).** New optional request arguments: `layers` (a comma-separated subset of `items`,
`repetition`, `topics`, `embeddings`); `docproc_json` (the stored docproc; without it, the docproc this call
produced is used, which is only allowed when no page needs the ATR); `teitok_xml`. The existing `document_json` part
carries the full record (a seed is refused when layers are asked, `layer_inputs_missing`). A layer's dependencies are computed, but only the
layers asked for are returned, under `layers`. Deployment settings, read only by the research layers:
`DESCRIBE_EMBED_MODEL` (default `BAAI/bge-m3`) and `DESCRIBE_TOPIC_MODEL` (a model folder fitted by the batch tool).
Repetition here is per document; corpus clusters come only from the batch tool.

**`--describe` (CLI, `api_util/digital_to_json.py`).** The same arguments: `--layers`, `--stored-docproc`,
`--teitok`, `--document-json` (the record), `--embed-model`, `--topic-model`. Same code, same answer: the layers go
into `<doc_id>.describe.json` exactly as the service returns them.

**Batch (`tools/describe_corpus.py`).** Over folders of chain outputs (records; docprocs named
`<doc_id>.docproc.json` or `<doc_id>.<producer>.docproc.json`; TEITOK files). This is the only path for scans and
images, which `/describe` does not take. It writes one file per layer per document (`<doc_id>.items.json`,
`.repetition.json`, `.topics.json`, `.embeddings.json`), the corpus files (`repetition.clusters.json`, `topics.json`
with the fitted `topics.model/`), and a counts-only `summary.json`.

```bash
pip install -r requirements_describe.txt
python3 tools/describe_corpus.py --records R/ --docproc D/ --teitok T/ --out-dir out/ \
    --layers items,repetition,topics,embeddings --fit-topics
python3 tools/describe_corpus.py search --run out/ --query "zahloubený objekt s keramikou" --top 10
curl -F file=@report.pdf -F document_json=@report.document.json -F layers=items,repetition http://localhost:8000/describe
```

## Implementation

**Step 0: sync `research` from `test` (part of the deliverable).** Repeat #41's procedure. Today `research` is
aligned with `test` at `c2bbe5a` (#38), and every vendored shared file matches the hub
(`scripts/revendor_shared.sh --hub ../atrium-project --check`). At implementation time: `git fetch`. If `test` has
moved, then for each file changed since `c2bbe5a`:

- take `test`'s version where `research` has not changed the file;
- merge three-way (base `c2bbe5a`) where both changed it;
- keep research's own files, and delete nothing.

Run the suite before Step 1. If nothing moved, the PR description says so.

**New files (`test` never has them, so later syncs keep them):**

| File                                                                                             | Role                                                                                              |
|--------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------|
| `api_util/describe_layers.py`                                                                    | reads and cross-checks the inputs; runs the requested layers and their dependencies; schema gates |
| `api_util/describe_items.py`                                                                     | the items layer; loads the scheme; coverage checks                                                |
| `api_util/describe_repetition.py`                                                                | furniture, duplicates in a document, corpus MinHash LSH clusters                                  |
| `api_util/describe_topics.py`                                                                    | BERTopic fit and assignment with the KeyBERT vocabulary (lazy imports)                            |
| `api_util/describe_embeddings.py`                                                                | TEITOK sentences → checked chunks → vectors; base64 encoding; search                              |
| `tools/describe_corpus.py`                                                                       | the batch CLI and `search`; one paradata per run                                                  |
| `schemas/describe/content-item-type.json`                                                        | the scheme: concepts, definitions, facets, block-type and page-category mappings                  |
| `schemas/describe/{items,repetition,topics,embeddings}.schema.json`                              | the output gates                                                                                  |
| `requirements_describe.txt`                                                                      | numpy, datasketch, sentence-transformers, torch, bertopic, umap-learn, scikit-learn               |
| `docs/reference/describe-layers.md`                                                              | the Impresso mapping, the formats, the arguments, the meeting questions                           |
| `tests/test_describe_{items,repetition,topics,embeddings,corpus}.py`, `tests/fixtures/describe/` | the tests below                                                                                   |
| `agent_dev_logs/plans/describe-layers.plan.md`                                                   | this plan, in the repository's plan format                                                        |

**Edited files that `test` also has (merged three-way at later syncs, as research's Docling edits are):**

- the API and CLI: `service/api.py`, `service/describe.py` (one call into `describe_layers`),
  `service/openapi.json` (regenerated), and `api_util/digital_to_json.py` (the `--describe` options; `run_config`
  records the layers);
- tests: `tests/test_describe.py`, `tests/test_cli_service_parity.py`, and `tests/env_contract_data.py` (the two
  variables under `NOT_PUBLISHED`, like `DOCLING_ARTIFACTS_PATH`);
- docs and config: `para_config.txt` (conditional component rows, each with its licence), `docs/configuration.md`,
  `docs/reference/parked.md`, `service/README.md`, `README.md`'s research section, and one `agent_dev_logs/DEVLOG.md`
  entry.

**Reused, not rewritten:**

- the record: `atrium_document.load_document`, `validate_document` and `line_key_problems`;
- docproc: `atrium_page_selection.FIGURE_TYPES`, and `api_util/docproc_writer.PROPOSAL_SCHEMA` as the gate;
- page facets and bands: `api_util/digital_report.page_category_collections` and `quality_band`;
- TEITOK: `api_util/teitok_read.parse_teitok`, `pb_page_number`, `sentence_text` and `doc_id_from_path`. The vendored
  reader is not changed; its parity test pins it.
- refusals and paradata: `api_util/digital_ir.missing_dependency` (the 501 path); `ParadataLogger`, through
  `run_config(describe=…)`, `add_input`/`add_input_files`, `add_output_files`, `set_parameter`, `note_limit`,
  `log_component` and `log_skip`;
- the batch pattern of `tools/decide_documents.py`: a failed document is skipped and the run exits 1;
- atrium-keyword-extract's window check, `keybert_window` and `_fit_to_window`: the approach is re-implemented, not
  vendored.

**Paradata (3.0, program `digital-convert`).**

- `config`: the layers, the models and their revisions, seeds and thresholds.
- `parameters`: the selection rules, each with a statement, so an item without topics or vectors reads as "not
  selected".
- `limits`: `split` for over-window sentences; `sampled` when the topic fit takes a deterministic sample
  (`--fit-max-items`).
- Service inputs: the stored docproc, the record version read and the TEITOK file, as `atr/docproc-json`,
  `atrium/document-json` and `atr/teitok-xml` with their SHA-512.
- Command-line files and the topic model's `topics.json`: by file name and SHA-512, `stored: false`.
- Components with their own terms; no licence is computed.

**Refusals and failures.** Nothing partial is ever returned or written.

- Service: 422 with `reason: null` and a `cause` (the existing pattern for unregistered causes, like `corrupt`):
  - `unknown_layer`;
  - `layer_inputs_missing`: a seed where the full record is needed, no TEITOK for embeddings, or no stored docproc
    when a page needs the ATR;
  - `layer_inputs_mismatch`: a record line whose `block` is not in the docproc, page sets that differ, a
    `teitok_ref` with no `<s>`, or another `doc_id`.
- Service: 501 `dependency_missing` when the ML stack, a model in the local cache, or `DESCRIBE_TOPIC_MODEL` is
  missing.
- The layer itself fails, never returns part of its output, when a line is in no item or in two, a sentence is
  placed nowhere, or a chunk is still over the window after splitting (`ContentLimitError`).
- Batch: the document is listed as skipped, nothing of it is written, and the run exits 1.

**Tests.**

- Fixtures (synthetic world only, with a README):
  - `CTX000000004`: its light docproc copied in (9 pages: title, contents, headers and footers, table, photos, a
    plan, captions, references), with a record built by ocr-postprocess `build_record.py --no-score`;
  - added to that record, marked synthetic: scores, page categories, KeyBERT-shaped keywords, entities,
    `teitok_ref`, and a TEITOK file in nlp-enrich's format;
  - the hub chain sample `CTX000000003` (a real record, docproc and TEITOK);
  - a second document with planted boilerplate.
- Unit tests (fast lane):
  - items: every block and line covered once, the type table, nesting, continued tables, captions, a legacy
    record;
  - repetition: furniture, planted duplicates, a two-document cluster (`importorskip` datasketch);
  - embeddings: a deterministic fake encoder with a tiny window, for chunking, the `split` note and the
    no-truncation guard;
  - topics: `importorskip` bertopic, marked `slow`.
- API and CLI:
  - with no `layers`, the answer has today's fields and values (the paradata's run id and times aside);
  - each refusal is tested;
  - parity: `--describe --layers …` equals `/describe` with `layers` on the fake encoder;
  - no network (`test_describe_calls_no_other_tool` still holds).
- Batch: every file in paradata by SHA-512; skip and exit 1; `search` refuses a foreign file.

## Deliverable

No push, no PR, no comment (your rule). One zip, sent with SendUserFile:
`/home/user/deliverables/atrium-digital-convert__research__describe-layers.zip`. Unpacked into the folder that holds
your checkout, it lays the files over a checkout of `research`:

```
atrium-digital-convert/<every synced, added or edited file at its in-repo path>
PR_DESCRIPTION.md     # beside the repository folder, not inside it
FILES.txt             # each path marked S (synced from test), A (added) or M (edited); nothing deleted
```

`PR_DESCRIPTION.md` follows #41's style, short and readable:

- a context line: base `research`, head `research-describe-layers`, and the `test` commit synced;
- **Sync**: what was taken, merged or kept, or "nothing to bring over";
- **What changes**: the four layers, the scheme, the arguments, the batch tool;
- **Checks**: the commands and their counts;
- **Not in this PR**: no record block, no AMČR distribution, no publication of LINDAT-derived layers, no corpus
  run on real AMČR files;
- the Claude Code footer.

## Verification

1. After Step 0: `pytest -m "not slow"`, `ruff check` and `ruff format --check`, with `service/requirements.txt` and
   `requirements-test.txt` installed (FastAPI is not installed here yet).
2. After Step 1:
   - the new and edited tests;
   - `python atrium_openapi.py check`, with the spec regenerated;
   - `make_fixtures.py --verify`;
   - the batch tool on `tests/fixtures/describe/` with `--layers items,repetition`: no models needed, the files
     validate, and the paradata name each file by SHA-512.
3. With `requirements_describe.txt` (CPU torch):
   - the full batch run with `--fit-topics` on the fixtures, then `search` finding the planted passages;
   - `/describe` with all four layers;
   - if the models cannot be fetched here (huggingface.co), this step waits for the cluster and the PR
     description says so.
4. `unzip -l` the archive. Unpack it into a fresh clone of `research` and rerun step 2 there.

## For the next meeting (batched, not posted)

- Should the per-file layers become AMČR distributions (stand-in names above), or a record block? ARÚP's call.
- A domain review of the `content-item-type` scheme by ARÚP/ARÚB staff, asked through David Novák.
- Do LINDAT-derived embeddings and topics fall under #78 if they are published later?
