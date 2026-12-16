# Parked features

Two features of digital-convert are parked during the AMČR pilot. They are kept, tested and described here, but
they are not part of the pipeline: the per-page assessment (`POST /describe` and `--describe`), and the offline
tools that ask a decision model the document type of documents, their pages and their figures. What the pipeline runs is in the
[README](../../README.md) and [usage](../usage.md).

## The per-page assessment: `/describe` and `--describe`

Parked during the AMČR pilot: not part of the pipeline. The service still answers `POST /describe`.

`/describe` runs the conversion of `/reformat` and then answers, page by page, from what the converter itself read:

* can the embedded text be used as it is?
* do its characters decode?
* where should the page go next?

It calls no other tool (since v2.0.0-beta). What kind of page it is, and whether its text reads, are answered by
page-classification and ocr-postprocess, which the pipeline runs as its own steps. Nothing the assessment finds
reaches the docproc.

### Asking for it

The service takes the fields of `/reformat` without `markdown` and `rendered`, plus `include_text` (`false` to
leave `pages[].text` out).

```bash
curl -F file=@report.pdf http://localhost:8000/describe
```

The command line gives the same report with `--describe` (`<doc_id>.describe.json`, beside the docproc):

| Option              | Meaning                                                                                             |
|---------------------|-----------------------------------------------------------------------------------------------------|
| `--describe [PATH]` | also write the per-page assessment: `reader`, `pages`, `summary` (default `<doc_id>.describe.json`) |
| `--no-text`         | with `--describe`: leave `pages[].text` out (`include_text=false`)                                  |

```bash
python3 api_util/digital_to_json.py report.pdf --out-dir out/ --describe
```

`--describe` runs the service's own code (`service/describe.py`), so a file gives the same assessment on both sides.

**Before v2.0.0-beta** `/describe` also asked page-classification and ocr-postprocess, when their URLs were set
(`stages`, `classify_pages`, `STAGE_TIMEOUT_S`, `ROUTE_TRASH_SHARE`, the answer's `stages[]` and the pages'
`category` and `quality`). That is gone: a deployment that still sets `PAGE_CLASSIFICATION_URL` or
`OCR_POSTPROCESS_URL` changes nothing, and a client that still sends `stages` gets the assessment without them.

### What it returns

An excerpt for the `garbled.pdf` test fixture (a PDF whose font encoding turns Czech diacritics into mojibake):

```json
{
  "pages": [{
    "page": "1", "page_index": 1,
    "text_layer": "garbled",
    "needs_atr": true,
    "needs_atr_reason": "embedded text layer does not decode: 3 of 3 lines carry CP1250 bytes read as CP1252 (mojibake diacritics), …",
    "decode": {"decode_score": 0.9356, "lines_by_flag": {"decode:garbled": 3}, "lines_decoded": 0},
    "route": "ocr",
    "route_reason": "the text layer does not decode; page type unknown (page-classification not run): default to ATR",
    "layout": {"canvas": {"width": 612.0, "height": 792.0, "unit": "pt"}, "lines": 3, "blocks": 1,
               "tables": 0, "headings": 0, "columns": 1, "images": 0, "vector_paths": 0,
               "regions": {"page_header": 0, "page_footer": 0, "footnote": 0},
               "words": 16, "damaged_words": 0},
    "text": "Zpráva o sondì èíslo 3.\n…"
  }],
  "summary": {"pages": 1, "routes": {"nlp": 0, "ocr": 1, "htr": 0, "none": 0},
              "needs_atr_pages": [1], "reacquire_pages": [1], "document_route": "ocr"}
}
```

The response is `/reformat`'s plus `document` (the converter's development dict) and:

* `pages[]`, one per page:
  * `page`, `page_index`;
  * `text_layer`: `digital` (decodes), `garbled` (a layer that does not decode: mojibake, or lines over 15 % glyphs
    without a Unicode mapping), `ocr` (a prior OCR run), `none` (no text layer: a scan, text drawn as curves, a page
    that draws nothing, or a page whose only text is its running header or footer over images covering at least
    `FURNITURE_ONLY_IMAGE_COVERAGE` of it, or over images that cannot be measured), `blank` (an empty page: nothing
    on a page of a format without page images, or nothing rendered on a PDF page);
  * `needs_atr`, `needs_atr_reason` (docproc's routing: route `atr` and its `reason`);
  * `decode`: the converter's decode check: `decode_score` (how the characters decode, not how the text reads),
    `lines_by_flag` (`decode:garbled`, `decode:inverted`), `lines_decoded`;
  * `route` and `route_reason`, below;
  * `layout`: `canvas`, `lines`, `blocks`, `tables`, `headings`, `regions`, `columns`, `images`, `vector_paths`,
    `words` (of the body text, outside the running header and footer), `damaged_words` (those of them that lost a
    letter to a glyph without a Unicode mapping, U+FFFD);
  * `text`, the page's text in reading order.
* `summary`: `pages`, `routes` (pages per route), `needs_atr_pages`, `reacquire_pages`, `document_route` (`nlp`,
  `ocr`, `htr`, `none` or `mixed`). `reacquire_pages` is the pages routed `ocr` or `htr`.

### Routes

Deterministic (`api_util/digital_report.py`), from the converter's own signals:

| The page                                        | Route  |
|-------------------------------------------------|--------|
| its text layer decodes                          | `nlp`  |
| no usable text layer (`garbled`, `ocr`, `none`) | `ocr`  |
| `none` and nothing drawn                        | `none` |
| blank                                           | `none` |

Words that lose a letter to a glyph without a Unicode mapping route nothing: they are counted, and their quality is
scoring's question.

`route_page` in the same module also holds the rules for a caller that has page-classification's and
ocr-postprocess's answers (`tools/samples_report.py` re-applies them to the runs of
[the samples](../evaluation/amcr-samples.md)): a page type sends a page without a usable text layer to `htr`
(handwritten only), `ocr` (printed, typed or tabular) or `none` (graphical only); a decoding page goes to `ocr` when
the quality model calls more than half of its prose lines `Trash` (at least 5 of them); and a decoding page whose only
text is its running header or footer goes where a text-bearing page type (`DRAW_L`, `PHOTO_L`, `TEXT_*`, `LINE_*`)
sends it. Categories are read through the page-category facets of `atrium_vocab.COLLECTIONS`, so a category added to
the registry is routed without a code change.

In the pipeline no route is taken from this report: digital-convert's docproc routes the pages that need the ATR
(`atr`, with a reason), and the pipeline's own steps classify the pages and score the lines.

### The describe layers (research branch)

On request (`layers` on `/describe`, `--layers` with `--describe`), the answer also carries the describe layers:
the document's content items, its repeated text, its topics and its sentence vectors, built from the outputs the
other tools wrote (the full record, the stored docproc, the TEITOK file). They add no route and change no docproc.
[Describe layers](describe-layers.md) has the formats, the arguments and the batch tool for a corpus.

## Document types for decision models (offline)

Parked during the AMČR pilot: not part of the pipeline or the service.

Two research tools ask a decision model which AMČR document type (`dokument_typ`) a document, a page or a picture
is. Neither is in an image or in the service, and nothing they find reaches the docproc or the record. The list of
types is a draft until AMČR agrees to it ([atrium-project#83](https://github.com/ufal/atrium-project/issues/83)).

**Images only.** A document type is the document's form: a report, a site photograph, a trench plan, a map. Form
is read from images, by this repository and atrium-page-classification, and never from text; the tools that read
text (keyword-extract, ocr-postprocess) decide content and text quality. So a request carries images and nothing
else: the text layer is never sent.

### The list of types

`tools/build_document_types.py` generates `decisions/document_type.v4.json` from atrium-keyword-extract's
vocabulary build (`data_samples/vocab/amcr_flat.json`, AMČR's heslář, CC0), so the list is never written by hand.
Of the 41 `dokument_typ` terms, the 9 data-only ones (geodetic, geophysical and GNSS data, 3D models and the like)
are left out. Each of the other 32 keeps its AMČR URI and labels and gets an English id and one of 6 groups:
`text`, `photograph`, `aerial_photograph`, `plan_or_map`, `drawing` and `unspecified`. `unspecified`
(`neurčený dokument`) is the abstain option. The file follows
[decisions/question_set.schema.json](../../decisions/question_set.schema.json): its source (the vocabulary's
repository, commit and SHA-512), the options with their URIs and labels, and one view per request shape, each with
its state and questions as sent and their SHA-512 digest:

| View       | Level    | What the model sees                                                       | Questions                                                                                              |
|------------|----------|---------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------|
| `page`     | page     | one rendered page                                                         | `group` (6 options) and `image_type`: the 25 picture types and `unspecified`, also the answer for text |
| `figure`   | block    | one picture, cut from its page by the box of a docproc figure block       | `image_type`                                                                                           |
| `document` | document | the first rendered pages, at most 4                                       | `group` and `document_type`: all 32 types, the 6 written genres among them                             |

A page is not asked its written genre (field report, annex, expert or client report, brief report, other text):
an inner page of a report rarely shows it, while a title page does. A text page with a site photograph is `text`
as a page, and its photograph is typed as a figure. No other repository uses the list today;
atrium-page-classification is to take the picture types
([atrium-page-classification#58](https://github.com/ufal/atrium-page-classification/issues/58)).

```bash
python3 tools/build_document_types.py --vocab ../atrium-keyword-extract/data_samples/vocab/amcr_flat.json
python3 tools/build_document_types.py --vocab <file> --check     # exit 1 if the committed list differs
```

`--out` writes elsewhere, and `--source-commit` names the vocabulary's commit when `--vocab` is not in a git
checkout; `--check` compares everything but that commit. The script stops when the vocabulary and its type table
disagree: when other than 9 terms are data-only, or a term has no group. A type AMČR adds is therefore placed on
purpose.

### Ask a decision model: `tools/decide_documents.py`

The tool turns each original into page images and sends them to a decision model served at
`POST /v1/systemone`, through `decision_client.py` (vendored from atrium-page-classification). It asks at three
levels, one request per item:

* **page:** one rendered page, the `page` questions;
* **figure:** one picture of the document's docproc (`--docproc`), cut from its rendered page by its box, the
  `figure` question. The pictures are the blocks page-classification's page selection reads as figures
  (`atrium_page_selection.FIGURE_TYPES`: `figure`, which this repository writes, and `image` and `chart`, which the
  ATR may write; [atrium-project#84](https://github.com/ufal/atrium-project/issues/84) decisions 4 and 6). A block
  holds where a picture is, never the picture (no `imageRef`), so the crop is cut here. A figure the producer could
  not box is counted and not asked: its page's own `image_type` stands for it. A document without a docproc is asked
  no figure;
* **document:** the first `--doc-pages` pages, at most 4, the `document` questions.

The originals: a PDF is rendered with pypdfium2; a DOCX, ODT or RTF is rendered to PDF by this repository's own
LibreOffice step, the PDF the docproc's page numbers and boxes refer to (named in the paradata as `rendered-pdf`,
the stand-in name of decision 5, by SHA-512, not stored); an image (PNG, JPEG, TIFF, WebP) is its own page, a
multi-page TIFF one page per frame. The docproc can come from either producer, this repository or the ATR:
`<name>.docproc.json` or `<name>.<producer>.docproc.json`, where the name is the document's `doc_id`, else its file
name's stem. An office document with a page this repository cannot read goes whole to the ATR, which reads the
same rendering (decision 3), so its stored docproc is the ATR's and its boxes still refer to that rendering; the
SHA-512 in the two paradata shows whether both read the same one. A box is mapped to the rendered pixels by the
ratio of the image to the docproc page's `width` and `height`, so points, the UserUnit, pixel pages and wrapped
images all map the same way. An image rotated only by its EXIF tag is read as stored.

The answers of the three levels are never merged: which is right is what the evaluation is to find out. It needs
`requirements_digital.txt` (pypdfium2, and Pillow through pdfplumber), LibreOffice for office files, and a server.
Run it from the repository root:

```bash
export DECISION_MODEL_URL=...      # the server; never recorded
python3 tools/decide_documents.py --input <folder of originals> --docproc <folder of docprocs> --out-dir <dir> \
    --model clef-oQ8e --served-on cluster-job
python3 tools/decide_documents.py --input <pdf> --out-dir <dir> --level page
```

| Option                          | Meaning                                                                                                                      |
|---------------------------------|------------------------------------------------------------------------------------------------------------------------------|
| `--input`                       | an original, or a folder: every PDF, DOCX, ODT, RTF and image under it (required)                                            |
| `--out-dir`                     | where the answers, the tables, the summary and the paradata go (required)                                                    |
| `--docproc`                     | a folder of docprocs, one per original, for the figures, named by the `doc_id` or the file name's stem                       |
| `--doc-ids`                     | a CSV of `file,doc_id`, one row per original: each document's `doc_id` (default: the file name's stem)                       |
| `--level`                       | `page`, `figure`, `document` or `all` (default; without `--docproc`, all but `figure`)                                       |
| `--max-side`                    | the long side of a sent image, in pixels (default 1024)                                                                      |
| `--doc-pages`                   | the pages of a document request, from the first: 1 to 4 (default 4); a longer document is a `sampled` note                   |
| `--gold`                        | a CSV of `file,document_type` to score the documents; a type as its id, its HES number or its Czech label                    |
| `--page-gold`                   | a CSV of `file,page,document_type` to score the pages, the same way; a written genre scores the page's group only            |
| `--accept-at`, `--review-below` | the tables' lane thresholds, both or neither (below)                                                                         |
| `--resume`                      | continue `--out-dir`, asking only the documents that have no answers yet; without it, a folder with answers stops the run    |
| `--url`, `--model`              | the server and the model (default `DECISION_MODEL_URL`, `DECISION_MODEL_NAME`)                                               |
| `--model-revision`              | the served build or Hugging Face revision, for the paradata                                                                  |
| `--served-on`                   | where the images go: `cluster-job`, `ufal-endpoint`, `local` or `other`, in the summary (default `local` for loopback)       |
| `--timeout`, `--retries`        | per request: seconds (default `DECISION_TIMEOUT_S`, else 120) and retries (default 2)                                        |
| `--image-style`                 | how the images travel: `data_uri` (default), `base64`, `url` or `image_url`; which one a server reads is the server's choice |
| `--no-proxy`                    | ignore the proxy variables for this server                                                                                   |

**The lanes.** With both thresholds, each table row gets a `lane` from its type's confidence: `accept` at or above
`--accept-at`, `review` below `--review-below`, `escalate` in between. Each threshold is between 0 and 1, and
`--review-below` is not above `--accept-at`. The thresholds belong to one model revision and one question wording,
so set them on dev data. They are recorded in the paradata, and the answers do not depend on them.

**The `doc_id`.** A record keeps the `doc_id` its seed wrote and never takes it from a file name, so a run over
AMČR originals names them in `--doc-ids`. The CSV's `file` is an original's file name; rows for other files are
ignored. Without the CSV, a document's `doc_id` is its file name's stem.

A bad option ends the run before the first request, with exit code 2: a threshold out of range or without the
other, a `--doc-pages` outside 1 to 4, `--level figure` without `--docproc`, no original at `--input`, a
`--doc-ids` that misses an original, lists a file twice or gives an empty `doc_id`, two originals that would share
a `doc_id` (or, under `--doc-ids`, a file name), or no server or model.

It writes into `--out-dir`:

* `document_type.v4.page.answers.jsonl`, `…figure…` and `…document…`: one line per document and level, in the
  format of [decisions/answers.schema.json](../../decisions/answers.schema.json). A line names the document as its
  record does (`doc_id`, the file name's stem unless `--doc-ids` names it, and the original by its file name and
  SHA-512), its pages by `page_index` and its figures by `page_index` and docproc block id, and holds the model's
  probabilities with the most probable option. It holds nothing about the run: no model, server, status, latency
  or path.
* `DECIDE_PAGES.csv`, `DECIDE_FIGURES.csv` and `DECIDE_DOCS.csv`: the evaluation views, rebuilt from the answers
  and the gold at the end of every run. A row is keyed by the `doc_id` and `file`, the original's stem, on which
  the gold joins (with the page, and the block of a figure). It holds the chosen `group` (pages and documents) and
  type with every option's probability (`P_group_*`, `P_type_*`), `type_group` (the chosen type's group),
  `consistent` (whether the type falls in the chosen group; on a page, `unspecified` also agrees with `text`),
  `confidence`, `top3`, `lane` and the gold.
* `decide_documents.summary.json`: per level, the spread of groups and types, the `unspecified` share and the
  inconsistent rows; with gold, the group accuracy and the type accuracy (on pages, over the rows whose gold is a
  picture type, `type_rows`); and this run's requests: where they were served (`--served-on`), their statuses,
  latency and input tokens, the documents answered, resumed and failed, the figures cut and those without a box, and
  the documents longer than `--doc-pages`.
* `paradata/`, the run's paradata record, as atrium-project#84 decisions 1, 2 and 4 set it: program
  `digital-convert`; `config` holds only what shaped the answers (the model and its revision, the image style,
  `--max-side` and `--doc-pages`); `parameters` the views asked, the lanes, the selection rule with its
  statement, so an item without an answer reads as not selected, not as a gap, and `doc_id` (`doc-ids CSV` or
  `file stem`); `limits` a `sampled` note when a document was longer than `--doc-pages`; `inputs` and `outputs` name
  every file the run read and wrote by file name and SHA-512, the list, the originals, the `--doc-ids` CSV, the
  docprocs and the office renderings among them; components
  `decision_model`, `pypdfium2` and, for office files, `libreoffice`. The server's URL is recorded nowhere.

A document whose requests do not all succeed, or whose original cannot be opened or rendered, gets no answers at any
level. It is listed among the paradata's skipped files, the run goes on, and it exits 1 at the end; `--resume` asks
only the documents still missing.
