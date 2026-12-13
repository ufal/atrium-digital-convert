# Describe layers (research branch)

The describe layers give a document Impresso's second layer: typed content items that point into the physical
layer, with enrichments keyed by item. They are on the `research` branch only and are not part of the AMČR pilot.
They change no record, docproc or paradata schema, write no record block, and feed no route.

## Impresso, and what is taken from it

Impresso keeps two JSON layers. Its **pages** are physical: regions, paragraphs, lines and tokens with coordinates,
and each region points to its content item (`pOf`). Its **issues** are logical: a list of typed content items. Each
enrichment (language, OCR quality, entities, topics, text reuse, embeddings) is a separate file keyed by the item id.

Since atrium-project#84 the physical layer here is the stored docproc (`atr/docproc-json`). The describe layers
add the logical one.

| Impresso                                       | Here                                                                                    |
|------------------------------------------------|-----------------------------------------------------------------------------------------|
| page as the physical unit                      | yes: every page of the record is an item, `<doc_id>:p<page_index>`                      |
| typed content items pointing into the pages    | yes: one item per docproc block that heads one, `<doc_id>:<block id>`, typed by meaning |
| article and section titles as index keys       | no                                                                                      |
| newspaper item types (`ad`, `weather`, …)      | no: the `content-item-type` scheme below                                                |
| enrichments as separate files keyed by item    | yes: `repetition`, `topics`, `embeddings`                                               |
| timestamps, model and run ids in content files | no: they are run data, in the run's paradata                                            |
| rebuilt full text with character offsets       | no: items name record lines (`page`, `line`) and TEITOK sentences (`<s>` ids)           |

**AMČR.** AMČR keeps each file's derivatives at `record/{ident_cely}/file/{uuid}/<namespace>/<format>`, with
`paradata/<namespace>/<format>` beside them, and ATRIUM's `doc_id` is that file. So each per-document layer is one
JSON per file, shaped to fit such a slot. Stand-in names, for discussion only: `atrium/items-json`,
`atrium/repetition-json`, `atrium/topics-json`, `atrium/embeddings-json`. None is a distribution until ARÚP decides.
The corpus files (the topic scheme, the repetition clusters) have no AMČR slot.

## The layers

Each layer is checked against its schema in [`schemas/describe/`](../../schemas/describe) before it is returned or
written. A layer holds content only.

### `items`

Built from the full record and its stored docproc, and from the TEITOK file when it is given
(`api_util/describe_items.py`).

- **Pages.** Every page of the record is an item, with its label, `content_status`, page category and facets,
  quality band, and the items on it.
- **Items.** Every docproc block heads an item, except that a block nested in another (`parent`) joins it unless it
  is a caption, and a block continuing one on an earlier page (`continuedFrom`) joins that one. A table over three
  pages is one item.
- **What an item holds:** its docproc blocks, its record lines as runs, its TEITOK sentences as runs, its
  language, line quality, entity count and the AMČR/TEATER concepts of its controlled keywords. A caption and its
  picture or table are linked both ways.
- **Nothing is left out.** Every record line and every docproc block lands in exactly one item. A record line
  naming a block the docproc lacks is refused (`layer_inputs_mismatch`). Lines of a record without blocks (legacy
  PCSS) belong to their page.

The `content-item-type` scheme ([`content-item-type.json`](../../schemas/describe/content-item-type.json)) reads a
type from the head block's docproc type and, for a picture, from the category page-classification gave its page.
It never reads the text. "Topics" and "Embeddings" are the selection rules.

| Type           | Facet      | From                                                       | Topics | Embeddings |
|----------------|------------|------------------------------------------------------------|--------|------------|
| `running_text` | textual    | `text`, `paragraph`, `list`, `list_item`                   | yes    | yes        |
| `heading`      | structural | `heading`, `title`                                         | no     | yes        |
| `table`        | tabular    | `table`                                                    | no     | yes        |
| `photo`        | graphical  | `figure`, `image` on a `PHOTO` or `PHOTO_L` page           | —      | labels     |
| `drawing`      | graphical  | `figure`, `image`, `chart` on a `DRAW` or `DRAW_L` page    | —      | labels     |
| `figure`       | graphical  | `figure`, `image`, `chart` on any other page               | —      | labels     |
| `caption`      | apparatus  | `caption`                                                  | yes    | yes        |
| `footnote`     | apparatus  | `footnote`                                                 | no     | yes        |
| `reference`    | apparatus  | `reference`                                                | no     | yes        |
| `toc`          | apparatus  | `toc`                                                      | no     | no         |
| `furniture`    | furniture  | `header`, `footer`                                         | no     | no         |
| `other`        | textual    | `formula`, `code`, `form_field`, `other`                   | no     | yes        |

"labels" means the text inside a picture (the ATR's figure OCR), when there is any. Lines the line-quality model
calls `Trash` or `Empty` stay out of the topics and the embeddings. The scheme is a draft that awaits a domain
review.

### `repetition`

Built per document (`api_util/describe_repetition.py`):

- **Running furniture:** one line, with its digits masked, in the top or bottom band of at least
  `--furniture-min-pages` pages. This catches the running headers and page numbers of an ATR docproc, whose blocks
  are plain text.
- **Duplicates:** items, and whole pages, of at least `--min-words` words whose character 5-gram shingles overlap
  by at least `--dup-threshold` (exact Jaccard).

Across a corpus (the batch tool only), MinHash LSH proposes pairs of items, exact Jaccard confirms them, and the
pairs join into clusters in `repetition.clusters.json`. A cluster over at least `--boilerplate-min-docs` documents
is boilerplate, such as a method paragraph several reports share. A document's `corpus.passages` name its clusters,
and `corpus.clusters` names the file as `repetition@<first 16 hex of its SHA-512>`. Passages are items with line
runs, never copied text.

### `topics`

The topic model is fitted once per corpus by the batch tool (`--fit-topics`, `api_util/describe_topics.py`). It is
tied to keyword-extract's KeyBERT keywords in three ways:

- **Vocabulary:** the c-TF-IDF vocabulary is the records' KeyBERT keywords (`keywords`, `method: keybert`).
- **Encoder:** keyword-extract's KeyBERT model, `paraphrase-multilingual-MiniLM-L12-v2`.
- **Representation:** each topic's candidate terms are reranked by cosine to the topic's centroid, KeyBERT's idea.
  BERTopic's own `KeyBERTInspired` is not used: it re-embeds whole documents through the encoder, which truncates
  them at 128 tokens. Here the centroid is the mean of the items' own vectors, made from chunks that fit the window.

The fit uses UMAP with a fixed seed and scikit-learn's HDBSCAN. It is saved as `topics.model/` with BERTopic's
safetensors serialization (no pickle), with `topic-scheme.json` beside it: each topic's id, size and terms.

A document is assigned with `approximate_distribution`, which reads only the c-TF-IDF and needs no encoder. The
result is sparse `{topic, p}` lists (p ≥ `--min-p`) for each item, page and the document, with `scheme` naming
`topic-scheme.json` as `topics@<sha16>`. An item without topics was not selected, or holds no vocabulary term.

### `embeddings`

The layer embeds the TEITOK file's `<s>` sentences with BAAI/bge-m3 (`api_util/describe_embeddings.py`).

- **Placement.** A sentence's item is the item of the record line that names it (`lines[].teitok_ref`). A sentence
  no line names goes with the sentence before it on its page.
- **Chunks.** A chunk is whole sentences of one item and one page, up to `--chunk-tokens`, counted with the model's
  own tokenizer.
- **No truncation.** A sentence over the model's window is split at word boundaries, and the paradata count it as
  `split`. A chunk that still does not fit fails the document.
- **Vectors.** Each chunk has a vector; each item and page has the token-weighted, normalised mean of its chunks.
  Vectors are float32 little-endian base64, with `dim`.

The model is named only in the run's paradata. `search` reads it there and refuses any `*.embeddings.json` that is
not an output of that run by file name and SHA-512, since its vectors may come from another model.

## Asking for them

`POST /describe` takes `layers`, a comma-separated subset of `items,repetition,topics,embeddings`, and these parts:

- `document_json`: the full record;
- `docproc_json`: the stored docproc, needed when a page goes to the ATR;
- `teitok_xml`: the TEITOK file, needed for embeddings.

The answer carries `layers`, holding only the layers asked for. `--describe` on the command line takes the same,
as `--layers`, `--document-json`, `--stored-docproc` and `--teitok`, and writes the same into
`<doc_id>.describe.json`. The encoders come from `DESCRIBE_EMBED_MODEL` (`--embed-model`) and the topic model
from `DESCRIBE_TOPIC_MODEL` (`--topic-model`). Without `layers`, both answer exactly as on `test`.

```bash
pip install -r requirements_describe.txt          # only for corpus repetition, topics and embeddings
curl -F file=@report.pdf -F document_json=@report.document.json -F docproc_json=@report.atr.docproc.json \
     -F teitok_xml=@report.teitok.xml -F layers=items,repetition,embeddings http://localhost:8000/describe
python3 api_util/digital_to_json.py report.pdf --out-dir out/ --describe --layers items,repetition \
    --document-json report.document.json --stored-docproc report.atr.docproc.json
```

| Refusal                             | When                                                                                        |
|-------------------------------------|---------------------------------------------------------------------------------------------|
| 422, `cause: unknown_layer`         | a layer name that is not one of the four                                                    |
| 422, `cause: layer_inputs_missing`  | a seed instead of the full record; no stored docproc when a page goes to the ATR; no TEITOK |
| 422, `cause: layer_inputs_invalid`  | a docproc or TEITOK file that cannot be read                                                |
| 422, `cause: layer_inputs_mismatch` | a record, docproc and TEITOK file that are not of one document                              |
| 422, `reason: limit_exceeded`       | a chunk over the encoder's window even after splitting                                      |
| 501, `cause: dependency_missing`    | no research stack, an encoder not in the local cache, no fitted topic model                 |

On the command line these are exit codes 3, 4 and 2.

### Over a corpus: `tools/describe_corpus.py`

```bash
python3 tools/describe_corpus.py --records R/ --docproc D/ --teitok T/ --out-dir out/ \
    --layers items,repetition,topics,embeddings --fit-topics
python3 tools/describe_corpus.py search --run out/ --query "zahloubený objekt s keramikou" --top 10
```

It reads records (any `*.json`), docprocs (`<doc_id>.docproc.json` or `<doc_id>.<producer>.docproc.json`) and
TEITOK files (`<doc_id>.teitok.xml`). It is the path for scans and images, which `/describe` does not take.

It writes:

- `<doc_id>.<layer>.json` for each document and layer asked for;
- `repetition.clusters.json`;
- `topics.model/`, with `topic-scheme.json` in it;
- a counts-only `summary.json`;
- the run's paradata in `paradata/`.

The paradata hold:

- `config`: the layers, models and thresholds;
- `parameters`: the selection rules as statements;
- `limits`: `sampled` when the fit took a deterministic sample (`--fit-max-items`), and `split`;
- every file read and written, by file name and SHA-512, `stored: false`;
- the components, each with its own terms.

A document whose inputs fail gets no file; it is listed among the skipped files, and the run exits 1.

## For the next meeting

- Should the per-file layers become AMČR distributions (the stand-in names above), or a record block? This is
  ARÚP's decision.
- A domain review of the `content-item-type` scheme by ARÚP/ARÚB staff.
- Do embeddings and topics derived from LINDAT outputs (the TEITOK file) fall under atrium-project#78 if they are
  published later?
