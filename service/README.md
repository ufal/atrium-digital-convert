# digital-convert API service

The HTTP service of the born-digital step (`api-digital`). It reads born-digital documents into docproc
(`atr/docproc-json`), the layout format the ATR, AIS CR's text-recognition service, writes for scanned pages;
ocr-postprocess builds the ATRIUM record from it. The version it reports is read from `para_config.txt`.

* **`POST /reformat`** — the production endpoint the AMČR route calls. File (and optionally the
  AMČR seed) in, docproc out; Markdown on request; run `paradata`. **Calls no other service** —
  in the AMČR deployment the pipeline's orchestrator (Temporal) chains the steps.
* **`POST /describe`** — parked during the AMČR pilot: a per-page assessment of what the converter read; calls
  no other service either ([parked features](../docs/reference/parked.md)).

Inputs, by content (the extension only names the file), in two workflows: **visual**, PDF and the office
documents DOCX, DOC, ODT and RTF (native text on the pages of a headless LibreOffice rendering); **textual**, ODS,
XLSX, XLS (displayed by LibreOffice in cs-CZ, every cell as the sheet shows it), TXT, CSV, TSV and JSON, extracted
as they are and never sent to the ATR. Images are not inputs: they go to the ATR. No model, no network, no GPU.

## Start

**At a glance:**

| Image                                               | CPU / GPU        | Memory                                                                                                      | Volumes                                   | Calls out to                                                                                                        | Ready after                                                                         |
|-----------------------------------------------------|------------------|-------------------------------------------------------------------------------------------------------------|-------------------------------------------|---------------------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------|
| `ghcr.io/ufal/atrium-digital-convert-api:<version>` | CPU only; no GPU | budget about 1 GB plus `MAX_UPLOAD_MB` per `MAX_CONCURRENT_JOBS` slot; the largest peak measured was 783 MB | none (compose mounts `./data` as `/data`) | nothing                                                                                                             | about 3 s from a checkout (no model to load); the health check allows 30 s to start |

The published image (2.0.0-beta or later, the release without its leading `v`) is what a deployment runs, and it
needs no checkout. Start it in the background and wait until it is ready:

```bash
docker run -d --name atrium-digital-convert -p 8000:8000 ghcr.io/ufal/atrium-digital-convert-api:<version>
until curl -fsS http://localhost:8000/ready >/dev/null; do sleep 2; done
```

From a checkout, with compose (`docker compose --profile api up -d`) or in a virtual environment, for development:

```bash
pip install -r service/requirements.txt          # the converter stack + the web server
python -m service.api                            # binds $HOST:$PORT (0.0.0.0:8000); RELOAD=true for auto-reload
```

Then, from a second terminal:

```bash
curl -F file=@report.pdf http://localhost:8000/reformat
curl -F file=@report.pdf -F markdown=true http://localhost:8000/reformat
curl -F file=@report.pdf -F document_json=@seed.json http://localhost:8000/reformat
```

The README's [quick start](../README.md#quick-start) generates a sample PDF and shows the expected docproc. Stop the
container with `docker rm -f atrium-digital-convert`.

## Models and caches

Nothing is downloaded at start or per request: the converter has no model and needs no network.

| What                                                               | From where                                       | Revision                           | Into          | Without egress                                                                |
|--------------------------------------------------------------------|--------------------------------------------------|------------------------------------|---------------|-------------------------------------------------------------------------------|
| LibreOffice and its fonts (office documents, XLSX, XLS)            | in the image                                     | the image's package                | —             | nothing needed; a deployment without it answers 501 for DOCX/DOC/ODT/RTF/XLS  |
| Docling (optional engine)                                          | a local build only, not the API image            | `requirements_digital_docling.txt` | its own cache | not part of the API image                                                     |

## Endpoints

| Method | Path        | Purpose                                                                                                    |
|--------|-------------|------------------------------------------------------------------------------------------------------------|
| GET    | `/info`     | identity, version, endpoints, limits and settings, capabilities                                            |
| GET    | `/health`   | liveness; `?deep=true` checks the readers and the record schema                                            |
| GET    | `/ready`    | readiness: 503 before start-up checks pass and while draining                                              |
| POST   | `/reformat` | born-digital file → docproc (+ Markdown on request)                                                        |
| POST   | `/describe` | parked: born-digital file → docproc + per-page assessment ([parked features](../docs/reference/parked.md)) |

### `POST /reformat` (multipart form)

| Field           | Required | Meaning                                                                                                                                                                         |
|-----------------|----------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `file`          | yes      | the document                                                                                                                                                                    |
| `document_json` | no       | the AMČR seed (`doc_id`, `source.sha512`, `filename`, `media_type`), read only; an empty part counts as none                                                                    |
| `markdown`      | no       | `true` to also get the document rendered as annotated Markdown (`json_to_md`; a development view)                                                                               |
| `paradata_job`  | no       | the document's job crate (atrium-project#84 Q23), checked before the conversion; returned as `paradata_job` with this call's run added                                          |
| `original_name` | no       | the original file's AMČR distribution name, as the workflow stores it; the paradata name the original by it, unchanged (`original` without one; atrium-project#84, 13 December) |

The response:

| Field            | Meaning                                                                                                                                                                                                                                                                   |
|------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `service`        | `atrium-digital-convert`                                                                                                                                                                                                                                                  |
| `doc_id`         | the seed's `doc_id`, else derived from the file name (`atrium_document.canonical_doc_id`)                                                                                                                                                                                 |
| `docproc`        | the docproc: pages, blocks with their `lines[]`, a `figure` block per picture, `metadata.routing` ([schemas/docproc](../schemas/docproc/README.md))                                                                                                                       |
| `reader`         | how the file was read: `kind`, `workflow` (`visual`, `textual`), `media_type`, `origin`, `engine`, `pages`, `conversion` (DOC/XLS/XLSX; a spreadsheet's with its `locale`), `rendering` (office documents: `tool`, `version`, `from`, `to`, `pages`, `sha512`), `notes`   |
| `rendered_pdf`   | an office document's rendered PDF (`media_type`, `sha512`, base64 `data`), when the ATR (a page routed `atr`) or page-classification (a page with a `figure` block) reads it. The docproc's pages and boxes are its pages. Not stored; use these bytes, never a re-render |
| `markdown`       | only with `markdown=true`                                                                                                                                                                                                                                                 |
| `limits_applied` | the splitting the result rests on: lines of a textual input wrapped at `MAX_LINE_CHARS` (`split`). Nothing is sampled; a limit that would cut content fails the call                                                                                                      |
| `paradata`       | the call's Process Run Crate `CreateAction` (paradata 3.0, below). No paradata file is written                                                                                                                                                                            |
| `paradata_job`   | only when one was sent: the job crate with this call's run in digital-convert's block, every other block as sent (below)                                                                                                                                                  |

**The seed.** Read, never written: its `doc_id` names the result, and its `sha512` is compared with the
uploaded bytes **before anything is read** (for a DOC/XLS, before the LibreOffice conversion). A mismatch is
refused (422 `source_digest_mismatch`), so nothing is produced for the wrong file.

**`paradata`** (paradata schema 3.0): `object` names the upload as `original` and the seed as
`atrium/document-json`, `result` the docproc as `atr/docproc-json`, each by SHA-512. When a page needs the ATR
the docproc is an intermediate, `stored: false`: the ATR's docproc is the stored one. An office document's
rendered PDF is in `result` too, returned or not, as `rendered-pdf` with `stored: false` (a stand-in name; whether
AMČR stores it is AMČR's to settle): the docproc's pages and boxes are its. The pinned export options are among the
`parameters`. `graphic_min_side_pt` is the smallest image counted as a picture, and `figures_without_box` counts the
drawings the rendering could not box, when there are any. `paradataRecord` lists the components used, each with its
own terms and LibreOffice with its version; no licence of the output is computed.

**`paradata_job`** (atrium-project#84 Q23): the document's job crate, an RO-Crate with one block per service, which
the hub merges into each stored distribution's paradata. The call adds its `paradata` to digital-convert's block
(`atrium_service.job_with_action`) and leaves every other block as sent. A part that is not a job crate is refused
before the conversion (422 `invalid_paradata_job`). A re-run of the conversion on the same original and seed follows
`ATRIUM_PARADATA_JOB_ON_RERUN`: `replace` (the default) keeps the later run, `keep` the earlier one, and `fail`
answers 409. A call never reads `ATRIUM_PARADATA_JOB`; the command line adds its run to that file with
`--paradata-dir`. `/describe` (parked) does not take it.

**The text layer.** Every page of the original has its entry in `metadata.routing.pages[]` (docproc 1.1, the draft
in ARUP-CAS/aiscr-docs-pipeline#21): its `route`, its `text_layer_verdict`, `forced: false` and, for a page routed
`atr`, its `reason`. The converter's verdict is:

* `digital`: the layer decodes;
* `garbled`: the layer does not decode (CP1250 read as CP1252, U+FFFD and control characters);
* `ocr`: a prior OCR run;
* `none`: no text layer.

A PDF's `garbled`, `ocr` and `none` pages are routed `atr` with their `reason` (codes such as `no_text_layer`,
`suspected_ocr_layer`, `undecodable_text`, `lost_letters`, then why); a page digital-convert reads is routed
`digital-convert` (`digital`), an empty one `empty` (`blank`), and is not in `pages[]`. No document is refused for
its pages. An office document (DOCX, DOC, ODT, RTF) keeps its own text, read in full from its XML, but the PDF rule
holds for it too: a page with no text of its own (no line outside its running header and footer) that shows a
picture goes to the ATR, a pasted scan the usual case. A page of a table, a chart or a text box alone keeps its text.
Its `text_layer_verdict` stays the rendering's (`digital` or `none`), its reason `picture_only`. A rule, a page border or a repeated logo alone sends no
page, and a page with nothing on it is `empty`.

**What a page shows.** Each picture is a `figure` block after the page's text and table blocks. In a PDF, raster
images and vector drawings (curves and diagonal lines, a chart or a plan) closer than `FIGURE_MERGE_GAP_PT` are one
picture (two images only when they touch), and one covering less than `FIGURE_MIN_PAGE_SHARE` (a drawing) or
`FIGURE_MIN_IMAGE_SHARE` (holding an image), or more than `FIGURE_MAX_PAGE_SHARE` of its page (a logo, a
background, a full-page scan) is not a figure; neither is one under 24 pt either way or a logo that recurs
at the same place on other pages, the same image there ([formats](../docs/reference/formats.md)). In a DOCX, each chart, SmartArt
diagram, shape and embedded object is one, boxed on the rendering from its size in the DOCX. A figure block has a
`bbox` and no `lines`, `content` or `imageRef`: the docproc holds where a picture is, not the picture
(atrium-project#84 decision 6). A drawing the rendering cannot box keeps no `bbox`. In a PDF, an image or a stroke
counts where its clipping path shows it, and the text that is part of a picture (it lies on one of its images,
drawings, its drawing sheet or its own drawn frame, or belongs to the embedded drawing that draws it) is kept as the
figure's child block `<id>.t0`, none of it chosen by what it says ([formats](../docs/reference/formats.md)). With
the pages routed `atr`, the pages holding a figure block are the pages page-classification reads (decision 4).

### `POST /describe` (parked)

Parked during the AMČR pilot: not part of the pipeline. The service still answers it: the conversion of `/reformat`,
then a per-page assessment of what the converter read. It calls no other tool (since v2.0.0-beta). Its fields and
routes are in [parked features](../docs/reference/parked.md).

Research branch: `layers` (`items`, `repetition`, `topics`, `embeddings`) adds the describe layers, built from the
full record (`document_json`), the stored docproc (`docproc_json`) and the TEITOK file (`teitok_xml`). A layer's
inputs that are missing, unreadable or not of one document are refused with 422, `reason: null` and a `cause`
(`unknown_layer`, `layer_inputs_missing`, `layer_inputs_invalid`, `layer_inputs_mismatch`); the research stack, an
encoder not in the local Hugging Face cache, or no fitted topic model (`DESCRIBE_TOPIC_MODEL`) is a 501
`dependency_missing`. Set `HF_HUB_OFFLINE=1` so a request never downloads a model. The formats and the selection rules:
[describe layers](../docs/reference/describe-layers.md).

## Errors

Every error has one JSON body, `{status, reason, detail}`, the same in every ATRIUM service (`ErrorBody` in
[`openapi.json`](openapi.json)).
`reason` is a registered code or `null`, and refusals of a born-digital input name the converter's finer
cause in `cause`. Each row gives the status, the cause and what to do.

| Status | `reason`                 | Meaning                                                                                                                                                                                                        | What to do                                                                         |
|--------|--------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------|
| 409    | `invalid_paradata_job`   | the `paradata_job` already holds a run of the conversion on the same inputs, and `ATRIUM_PARADATA_JOB_ON_RERUN` is `fail`                                                                                      | send the job crate as the last step returned it, or change the policy              |
| 413    | `limit_exceeded`         | a part over `MAX_UPLOAD_MB`                                                                                                                                                                                    | raise `MAX_UPLOAD_MB` for large originals (see Large documents), or split the file |
| 415    | `unsupported_media_type` | not a type the converter reads, an image among them (`cause`: `unsupported`, `legacy_office_unsupported`; `accepted` lists the types)                                                                          | send a type in `accepted`; an image or a scanned document goes to the ATR          |
| 422    | `source_digest_mismatch` | the seed's `source.sha512` is not the uploaded file's                                                                                                                                                          | send the file the seed was made for, or a new seed                                 |
| 422    | `invalid_record`         | `document_json` cannot be opened (not UTF-8 JSON, not an object, a newer schema major)                                                                                                                         | send the seed AMČR made; update this service if the record is newer                |
| 422    | `invalid_paradata_job`   | the `paradata_job` part is not a job crate (not JSON, not an RO-Crate, or edited outside its blocks)                                                                                                           | send the job crate as the last step returned it                                    |
| 422    | `invalid_original_name`  | `original_name` holds whitespace, a control character or `://`, is over 128 characters, or is another AMČR distribution's name                                                                                 | send the name AMČR stores the original under, or none                              |
| 422    | `limit_exceeded`         | over `MAX_PAGES` or `LIBREOFFICE_TIMEOUT_S`; a repeated ODF cell or row past the repeat cap (`limit.effect` `trimmed`: no content is cut)                                                                      | raise the setting `limit.env` names, or split the document                         |
| 422    | `null`                   | an empty or broken file (`cause`: `corrupt` — a CSV/JSON that does not parse, a reading that would skip content —, `encrypted`, `zip_limits_exceeded`, `conversion_failed` — a failed conversion or rendering) | repair or decrypt the file `cause` names                                           |
| 429    | `busy`                   | `MAX_CONCURRENT_JOBS` conversions already running; retry after `Retry-After`                                                                                                                                   | retry after `Retry-After`; raise `MAX_CONCURRENT_JOBS` if memory allows            |
| 501    | `null`                   | an office document (DOCX, DOC, ODT, RTF), an XLSX or an XLS with no LibreOffice, or a PDF with no pypdfium2, in this deployment (`cause`: `dependency_missing`)                                                | use the image (it has LibreOffice)                                                 |
| 503    | `null`                   | the service is shutting down; retry against a live replica                                                                                                                                                     | retry on another replica                                                           |

`source_digest_mismatch` is in the shared registry (`service/atrium_service.py`, vendored from the hub),
so every ATRIUM service's spec publishes it.

## Limits

Every limit and setting is an environment variable, declared in
`tool_limits.py`. `GET /info` reports its current value (`limits`), and `limits_meta` says which variable
sets it and whether the value came from the environment or the default. A
malformed value stops the service at startup, naming the variable. `tests/test_limits_contract.py`
checks this table against `tool_limits.py` and `.env.example`.

| Key (`/info`)                   | Variable                            | Default | Unit    | Over the limit                                                                                                                          |
|---------------------------------|-------------------------------------|---------|---------|-----------------------------------------------------------------------------------------------------------------------------------------|
| `max_upload_mb`                 | `MAX_UPLOAD_MB`                     | 250     | MB      | 413 `limit_exceeded` — per part (the file, `document_json`)                                                                             |
| `max_pages`                     | `MAX_PAGES`                         | 2000    | pages   | 422 `limit_exceeded` — split the document                                                                                               |
| `max_concurrent_jobs`           | `MAX_CONCURRENT_JOBS`               | 2       | jobs    | 429 `busy` with `Retry-After`                                                                                                           |
| `libreoffice_timeout_s`         | `LIBREOFFICE_TIMEOUT_S`             | 120     | s       | 422 `limit_exceeded` — LibreOffice did not convert a DOC/XLS/XLSX, or render an office document, in time                                |
| `furniture_only_image_coverage` | `FURNITURE_ONLY_IMAGE_COVERAGE`     | 0.85    | share   | policy: a PDF page with only header or footer text is `none` (`needsAtr`) when its images cover this share of it, or cannot be measured |
| `bold_heading_max_share`        | `BOLD_HEADING_MAX_SHARE`            | 0.25    | share   | policy: a bold body-size line that reads as a title is a heading while bold body-size text is at most this share; 0 = off               |
| `lost_letter_word_share`        | `LOST_LETTER_WORD_SHARE`            | 0.05    | share   | policy: a PDF page whose words (header and footer too) lose a letter (U+FFFD) in this share, two or more, is `garbled`; 0 = off         |
| `lost_letter_document_share`    | `LOST_LETTER_DOCUMENT_SHARE`        | 0       | share   | policy: when this share of a PDF's text-layer pages are `garbled`, its other text-layer pages with a letter are too; 0 = off            |
| `figure_min_page_share`         | `FIGURE_MIN_PAGE_SHARE`             | 0.03    | share   | policy: a PDF picture (images and drawings close together merged) covering less of its page is a logo: no `figure` block                |
| `figure_min_image_share`        | `FIGURE_MIN_IMAGE_SHARE`            | 0.01    | share   | policy: a PDF picture holding a raster image covering less of its page gets no `figure` block (drawings: the 0.03 above)                |
| `figure_max_page_share`         | `FIGURE_MAX_PAGE_SHARE`             | 0.9     | share   | policy: a PDF picture covering more of its page is a background or a full-page scan: no `figure` block                                  |
| `figure_merge_gap_pt`           | `FIGURE_MERGE_GAP_PT`               | 10      | pt      | policy: PDF images and drawings closer than this on a page are one picture, one `figure` block                                          |
| `max_line_chars`                | `MAX_LINE_CHARS`                    | 1000    | chars   | a longer line of a text-only input or a spreadsheet row is wrapped; each wrap is a `split` in the paradata `limits`; 0 = never          |
| `odf_repeat_cap`                | `ATRIUM_TEXT_INGEST_ODF_REPEAT_CAP` | 100     | repeats | the shared reader expands a repeated ODF cell or row at most this often                                                                 |

**Large documents** (measured on 15 AMČR excavation reports, up to 156 MB and 529 pages;
[what they showed](../docs/evaluation/amcr-samples.md)):

* **Upload.** The upload is held in memory, so the 250 MB default (AMČR's operational setting)
  accepts every sample. AMČR's originals reach about 1.5 GB. A deployment can raise `MAX_UPLOAD_MB`
  for them, but above 250 MB memory, concurrency and timeouts are not yet tested (measured up to
  156 MB). The orchestration can instead split the file by pages. The 413 names the setting.
* **Memory follows the text, not the file size.** The server's peak reached 783 MB, for a 282-page
  report, and 560 MB for the 156 MB one. Budget about 1 GB plus `MAX_UPLOAD_MB` per
  `MAX_CONCURRENT_JOBS` slot.
* **An office document's rendered PDF travels in the answer.** `rendered_pdf` is base64, about 4/3 of the
  PDF's size, so a DOCX full of photographs gives a large response: it comes whenever a page goes to the ATR or
  holds a figure block, and the rendering keeps the images' resolution for the ATR and page-classification.
* **Time.** `/reformat` took 3–58 s per document; `/describe` takes the same, as it calls no other tool.

## Partial results

A limit that would cut content fails the call: nothing partial is returned. Read these before using the result:

- Pages routed `atr`: a PDF's pages with no usable text layer, and an office document's pages with no text of
  their own that show a picture. The pipeline forces them to the ATR and stores a docproc assembled one source per
  page; this docproc is then an intermediate (`stored: false` in the paradata).
- An office page with text keeps its text as the XML holds it: text inside a picture on such a page (a photo of a
  page beside a paragraph, a scan with a caption) is not read; the picture is a figure block, for
  page-classification.
- `limits_applied` lists the splitting the result rests on: lines of a textual input wrapped at `MAX_LINE_CHARS`
  (`split`), each in full. It is `[]` when nothing was split.

## Known limits

- Headings come from font size and bold body-size titles, not from a layout model, so a complex layout
  gets fewer headings than a layout model finds; `BOLD_HEADING_MAX_SHARE=0` switches the bold-title rule
  off.
- PDFs and office documents give line boxes; spreadsheets and text files give pages and lines without positions.
- A PDF page whose fonts do not map to Unicode for some letters goes to the ATR when 5 % of its words, two or more,
  lost a letter (`LOST_LETTER_WORD_SHARE`, its running header and footer counted); below that it keeps its text
  layer, the lost letters shown as U+FFFD. A layer that does not decode at all is `garbled` and goes to the ATR
  (routed `atr`). Only the damaged pages go: the rule that sends all of a PDF's text-layer pages once a share of
  them is `garbled` (`LOST_LETTER_DOCUMENT_SHARE`) is off unless a deployment sets it.
- An unruled table of two columns is read by column, and Docling's own table cells keep doubled letters; unruled
  tables of three or more columns (centred cells, cells that run together and cells of two lines included),
  letter-spaced captions and doubled letters are repaired.
  Since 12-10 a form's labels are read with their values, and captions ("Obr. 1" by a figure or table), list
  items (lines opening with one bullet glyph) and footnotes (with a raised reference above them) are their own
  blocks
  ([the AMČR samples](../docs/evaluation/amcr-samples.md)).
- The upload is held in memory: the default 250 MB accepts most reports, and larger originals need
  `MAX_UPLOAD_MB` raised per deployment; above 250 MB that is not yet tested (see Large documents).

## Configuration (environment)

| Variable                       | Default   | Meaning                                                                                                  |
|--------------------------------|-----------|----------------------------------------------------------------------------------------------------------|
| `PORT`                         | `8000`    | port the service **binds**, and the one `service/healthcheck.py` probes                                  |
| `HOST`                         | `0.0.0.0` | bind address; see the note below                                                                         |
| `GRACEFUL_SHUTDOWN_S`          | `20`      | seconds uvicorn waits for in-flight requests                                                             |
| `RELOAD`                       | `false`   | filesystem auto-reload — development only                                                                |
| `LOG_LEVEL`                    | `INFO`    | root logger level for the `python -m service.api` start path                                             |
| `ALLOWED_ORIGINS`              | `*`       | CSV of CORS origins                                                                                      |
| `LIBREOFFICE_BIN`              | —         | the LibreOffice binary for DOC/XLS/XLSX and the renderings; unset → `soffice` or `libreoffice` on `PATH` |
| `ATRIUM_PARADATA_JOB_ON_RERUN` | `replace` | a re-run of a step on the same inputs in a `paradata_job`: `keep` the earlier run, `fail` with 409       |

Every limit and setting — `MAX_UPLOAD_MB`, `MAX_PAGES`, `MAX_LINE_CHARS` and the rest — is
listed under [Limits](#limits); `.env.example` is the complete ledger.

> **Note:** `HOST=127.0.0.1` yields a container that reports **healthy** and serves nobody:
> `service/healthcheck.py` always probes loopback by design and never reads `HOST`.

## How it works

`/reformat` runs the same converter as the command line
(`api_util/digital_to_json.py`), in a worker thread, inside one of `MAX_CONCURRENT_JOBS` slots:

1. **Input check** — an empty file (`corrupt`), a seed that cannot be opened (`invalid_record`), then the
   seed's `source.sha512` against the original's bytes.
2. **Read** — PDF and DOCX with this repository's structural readers (`digital_pdf.py`: words,
   lines, columns, running headers and footers, headings, ruled tables, the per-page census;
   `digital_docx.py`), ODT/ODS/RTF with the shared reader atrium-ocr-postprocess owns
   (`text_formats.py`, vendored byte-identical; `digital_text.py`), DOC after a headless
   LibreOffice conversion with a throw-away profile (`digital_legacy.py`), and an XLSX or XLS as
   the ODS LibreOffice makes of it, displayed in cs-CZ (every cell as the sheet shows it).
3. **Check the text layer** — decode sanity per line, a route and its reason per page; no document is refused for its pages.
4. **Build and gate the docproc** — `api_util/docproc_writer.py`, validated against its schema
   (`schemas/docproc/`); a docproc that fails is never returned. The paradata name the original and the docproc by SHA-512 and list the
   components that ran, each with its own terms (`para_config.txt`).
5. The parked `/describe` only: the **report** (`api_util/digital_report.py`), run from `service/describe.py`.

The command line runs the same steps, the same output gate and the same Markdown view (`--markdown` is
`markdown=true`). It refuses the same inputs (an empty file exit 4, an unreadable seed exit 3) and records the same
paradata parameters. What differs, and why: [docs/usage.md](../docs/usage.md#the-command-line-and-the-service).
`tests/test_cli_service_parity.py` holds the two sides to the same docproc (byte for byte), Markdown and refusals.

## Shutdown behaviour

On SIGTERM `/ready` turns 503 at once, so the load balancer stops routing. New conversions are
refused with 503, and in-flight ones finish within `GRACEFUL_SHUTDOWN_S`. `/health` stays 200, so
a liveness probe does not kill a draining pod.

## OpenAPI (the typed contract)

`service/openapi.json` is committed and attached to every release; `/info` reports its digest as
`openapi_sha256`. The spec declares the service id `atrium-digital-convert` and its former id
`atrium-llm-enrich` (`x-atrium-service-previous`), and publishes the reason codes under
`x-atrium-reason-codes`. Regenerate it after an API change:

```bash
python atrium_openapi.py export --app service.api:app --out service/openapi.json
python atrium_openapi.py check  --app service.api:app --spec service/openapi.json
```

## Tests

```bash
pytest tests/test_api_contract.py tests/test_openapi_contract.py   # the contract
pytest tests/test_describe.py tests/test_digital_report.py         # the parked /describe and its routes
pytest tests/test_digital_formats.py tests/test_digital_to_json.py # the converter
pytest tests/test_cli_service_parity.py                            # the CLI and the service agree
```

`tests/test_describe.py` also checks that `/describe` opens no connection to another service.
