# ATRIUM digital-convert: born-digital documents into docproc layout

digital-convert reads a [born-digital](https://ufal.github.io/atrium-project/glossary/) document, one made on a
computer, such as a PDF, an office file, a spreadsheet or a text file. It writes the document's layout as docproc
(`atr/docproc-json`), the layout format that the ATR, AIS CR's text-recognition service, writes for scanned pages:
pages, blocks and lines in reading order, headings, tables and, for a PDF or an office document, exact positions. It
gives every page a verdict on its text layer, and marks a page whose text cannot be used for the ATR.
ocr-postprocess builds the ATRIUM document record from the docproc. digital-convert needs no OCR, no model and no
network.

Use it when a document was made on a computer rather than scanned, and you need its text in reading order with
headings, tables and positions, or need to know which of its pages still need text recognition.

[Releases](https://github.com/ufal/atrium-digital-convert/releases) · [MIT licence](LICENSE) ·
[ATRIUM documentation](https://ufal.github.io/atrium-project/workflows/digital-convert/)

## Inputs and outputs

| Input                                                                                        | Output                                                                                                                               |
|----------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------|
| **visual**: PDF; DOCX, DOC, ODT, RTF (native text on the pages of a LibreOffice rendering)   | docproc: pages, blocks with their `lines[]`, tables as `cellGrid`; validated against [its schema](schemas/docproc/README.md)         |
| **textual**: ODS, XLSX, XLS; TXT, CSV, TSV, JSON (extracted as they are; no pages to render) | per page, `textLayer` and, for a page the ATR must read, `needsAtr`; routing: every page, `text-layer`, `atr` or `empty`             |
| recognised by content; images are not inputs (they go to the ATR)                            | each picture as a `figure` block with its box; an office document's rendered PDF when it is read (named in the paradata, not stored) |
| optionally, AMČR's seed (`doc_id`, `source.sha512`), checked against the file                | on request, the document as annotated Markdown; the run's paradata: what it read and wrote, by distribution name and SHA-512         |

Two workflows:

- **Visual.** A PDF page whose text layer does not decode or loses letters to unmapped glyphs (5 % of its words or
  more), is an earlier OCR run, or has no text needs the ATR, and the whole document goes through the ATR once,
  with those pages forced. An office document is read as its own
  text, in full from its XML (tables, notes, text boxes, equations, SmartArt and chart text included), and placed on
  the pages LibreOffice renders, so it gets page numbers and boxes in pt like a PDF. The PDF rule holds for it too:
  a page with no text of its own (no line outside its running header and footer) that shows a picture, such as a
  pasted scan, needs the ATR; a page of a table, a chart or a text box alone keeps its text, and so does a page of
  text with a photo. Each picture a page shows (in a PDF, images and drawings within 10 pt of each other merged
  into one, images only when they touch, a photo from 1 % of the page and a drawing from 3 % up to 90 %, the text
  that is part of it kept as its own block; a chart, SmartArt
  diagram, shape or OLE object of a DOCX, boxed on the rendering) is a `figure` block in the docproc. With the
  forced pages, the pages holding one are the ones page-classification reads, from the PDF or from an office
  document's rendered PDF.
- **Textual.** Text with nothing to render: a spreadsheet's rows, a text file's lines, every CSV column, every JSON
  string. A sheet keeps every cell, numbers and dates as it displays them: an ODS as its file stored them, an XLSX
  or XLS as LibreOffice shows it in cs-CZ (`1,50`, `15.3.2021`). It has no geometry and never goes to the ATR, only
  straight to scoring. A line over 1000 characters is wrapped, and the wrap is recorded.

digital-convert writes no record, and it refuses no document for its pages: every page gets a verdict. Each format,
how it is read and what reaches the docproc: [docs/reference/formats.md](docs/reference/formats.md).

The service and the command line take the same inputs and give the same results:

| Result                             | Service                                                      | Command line (`api_util/digital_to_json.py`)      |
|------------------------------------|--------------------------------------------------------------|---------------------------------------------------|
| the docproc                        | `POST /reformat` → `docproc`                                 | `<doc_id>.docproc.json` (or `--docproc-out PATH`) |
| an office document's rendered PDF  | `rendered_pdf`, when the ATR or page-classification reads it | `--rendered-out PATH` (written only then)         |
| the document as annotated Markdown | `markdown=true` → `markdown`                                 | `--markdown` → `<doc_id>.md`                      |
| the seed (read only)               | the `document_json` part                                     | `--document-json`                                 |
| the run's paradata                 | `paradata`, a `CreateAction` in the answer                   | a file, with `--paradata-dir`                     |

Both run the same light engine. Every difference, and why:
[docs/usage.md](docs/usage.md#the-command-line-and-the-service).

## Quick start

**What you need:** Python 3.11 and a checkout, or Docker. No network and no GPU. Office documents (DOCX, DOC, ODT,
RTF) and XLSX and XLS files need LibreOffice, which the images carry; the sample below is a PDF and needs none.

Convert a small PDF generated from this repository's test fixtures:

```bash
git clone https://github.com/ufal/atrium-digital-convert.git && cd atrium-digital-convert
python3.11 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r requirements_digital.txt
python3 tests/fixtures/digital/make_fixtures.py --outdir out/fixtures --manifest out/fixtures/MANIFEST.json
python3 api_util/digital_to_json.py out/fixtures/minimal.pdf --out-dir out --markdown --paradata-dir out/paradata
```

The same as a service, from the published image. Start it in the background, wait until it is ready, call it, and
stop it:

```bash
docker run -d --name atrium-digital-convert -p 8000:8000 ghcr.io/ufal/atrium-digital-convert-api:<version>   # 2.0.0-beta or later, without its v
until curl -fsS localhost:8000/ready >/dev/null; do sleep 2; done
curl --fail-with-body -sS -X POST localhost:8000/reformat -F "file=@out/fixtures/minimal.pdf" --create-dirs -o out/minimal.json
docker rm -f atrium-digital-convert
```

Expected result (abridged): `out/minimal.docproc.json` from the command line, with `out/minimal.md` and the run's
paradata in `out/paradata/`; the same docproc under `docproc` in `out/minimal.json` from the service, with
`"limits_applied": []` and the run's `paradata`:

```json
{
  "version": "1.1",
  "sourceFormat": "pdf-digital",
  "pages": [{"pageNumber": 1, "width": 612.0, "height": 792.0, "coordinateUnit": "pt", "textLayer": "digital",
             "blocks": [{"id": "p1-b0", "type": "paragraph",
                         "lines": [{"text": "Excavation report, block one, line one.",
                                    "bbox": [72.0, 62.484, 275.436, 74.484], "bboxPrecision": "measured"}, …]}, …]}, …],
  "metadata": {"routing": {"pages": [{"page": 1, "route": "text-layer", "text_layer": true},
                                     {"page": 2, "route": "text-layer", "text_layer": true}]}}
}
```

Both pages have a text layer that decodes, so neither needs the ATR. Releases before 2.0.0-beta return a record
instead of docproc and are described by the README at their tag.

## How it works

Each page's text layer is checked before anything is trusted:

- `digital`: the layer decodes;
- `garbled`: it does not decode (broken font encodings, glyphs without a Unicode mapping). A layer that decodes but
  whose words lose some letters stays `digital`: whether its text reads is ocr-postprocess's scoring;
- `ocr`: it is an earlier OCR run;
- `none`: the page has no text, or its only text is a page number over a scan.

Every page that is not `digital` carries `needsAtr` with a reason and is routed `atr`. An empty page, with nothing on
it, is routed `empty`: it is listed in `metadata.routing` and left out of `pages[]`. A line whose text layer decodes
to wrong characters keeps the flag `decode:garbled` (`decode:inverted` for mirrored text): a verdict on its
characters, apart from the line quality ocr-postprocess scores. The rules, with an example:
[docs/how-it-works.md](docs/how-it-works.md).

## Where it fits in ATRIUM

For an AMČR upload that is born-digital, digital-convert is the first step. When no page needs the ATR, its docproc
is the one stored for the document, and ocr-postprocess builds the record from it. When a page needs the ATR, the
ATR's docproc is the stored one, and this one is an intermediate (`stored: false` in the paradata): ocr-postprocess
merges the two and keeps this docproc's exact lines on the pages that did not need the ATR. The record then goes on
to nlp-enrich and keyword-extract. In the AMČR deployment the pipeline's orchestrator (Temporal) chains the steps,
and `/reformat` calls no other service. The whole route: the hub's
[Pipelines](https://ufal.github.io/atrium-project/pipelines/#the-route-through-the-pipeline) page and this tool's
[workflow page](https://ufal.github.io/atrium-project/workflows/digital-convert/). Its SSH Open Marketplace record:
[Born-digital document converter: PDF and office files into structured text without OCR -
ATRIUM](https://marketplace.sshopencloud.eu/tool-or-service/jGxgQI).

## Limits and maturity

- **The docproc schema is ARÚP's.** digital-convert validates its output against its copy in
  [schemas/docproc/](schemas/docproc/README.md): the ATR's schema with block `lines[]` and the page verdict added. ARÚP
  versions the schema in its aiscr-docs-pipeline repository; a new version is copied here.
- **Uploads up to 250 MB by default.** AMČR's originals reach about 1.5 GB, so a deployment must raise
  `MAX_UPLOAD_MB` for them. Above 250 MB, memory, concurrency and timeouts are not yet tested, and the upload
  is held in memory ([Limits](service/README.md#limits)).
- **The textual workflow has no geometry.** PDFs and office documents have boxes, in points on the displayed page;
  spreadsheets and text files give pages and lines without positions ([formats](docs/reference/formats.md)).
- **An office document's pages are LibreOffice's.** They follow LibreOffice's layout with metric-compatible fonts,
  which can break pages differently from Word. The docproc and the rendered PDF use the same pages. Tracked
  changes are accepted in a DOCX, DOC and ODT before rendering, but not in an RTF. Text inside a picture on a page
  that has text of its own (a photo of a table beside a paragraph) is not read: only a page with no text of its own
  that shows a picture goes to the ATR (the PDF rule, above).
- **No partial output.** A step that cannot finish fails the job and writes nothing: a limit that would cut content
  (the ODF repeat cap) fails the conversion. On the command line the docproc is written before the rendered PDF and
  the Markdown, so a failure in those leaves it on disk, with paradata that say the run failed.
- **Tried on 15 AMČR excavation reports, with no accuracy figure.** The defects they showed were fixed or are
  listed below ([what they showed](docs/evaluation/amcr-samples.md)).
- **Known, not handled.** An unruled table of two columns is read by column (it cannot be told from two page
  columns of short lines), and Docling's own table cells keep doubled letters. Unruled tables of three or more
  columns (centred cells, cells that run together, cells of two lines), letter-spaced captions and doubled letters
  are repaired; a form's labels are read with their values, and captions, list items and footnotes are blocks of
  their own
  ([the AMČR samples](docs/evaluation/amcr-samples.md)).
- **Office documents, XLSX and XLS need LibreOffice; a PDF needs pypdfium2.** The images carry both. Without them a
  DOCX, DOC, ODT, RTF, XLSX or XLS, or a PDF, fails with `dependency_missing`, so use the image
  ([errors](service/README.md#errors)).
- **A sheet displays in cs-CZ.** An XLSX does not say how its numbers and default dates read, so LibreOffice shows
  it as a Czech sheet does (decimal comma, `15.3.2021`, `PRAVDA`), and the paradata name the locale
  (`spreadsheet_locale`).
- **`/describe` is deprecated.** It is parked during the pilot, deprecated in 2.1.0-beta and removed at the next
  major version; the per-page assessment continues on the `research` branch
  ([parked features](docs/reference/parked.md)).

## On the `research` branch

What left this tool's releases in 2.1.0-beta is on the
[`research` branch](https://github.com/ufal/atrium-digital-convert/tree/research), which has no CI, images or releases
([CONTRIBUTING](CONTRIBUTING.md#the-research-branch) says how it is kept in step):

- **The Docling engine** (`--engine docling`): [`api_util/digital_docling.py`](https://github.com/ufal/atrium-digital-convert/blob/research/api_util/digital_docling.py),
  [`requirements_digital_docling.txt`](https://github.com/ufal/atrium-digital-convert/blob/research/requirements_digital_docling.txt), the `digital-docling` image target and
  compose profile, `DOCLING_ARTIFACTS_PATH`, and its [sample docprocs](https://github.com/ufal/atrium-digital-convert/tree/research/data_samples/docproc/docling).
- **The direct Markdown converters** with their Tesseract fallback: [`api_util/pdf_to_md.py`](https://github.com/ufal/atrium-digital-convert/blob/research/api_util/pdf_to_md.py),
  [`api_util/docx_to_md.py`](https://github.com/ufal/atrium-digital-convert/blob/research/api_util/docx_to_md.py), [`requirements_docmd.txt`](https://github.com/ufal/atrium-digital-convert/blob/research/requirements_docmd.txt) and
  `doc_to_visual_md.py --legacy` and `--ocr`.
- **The document-type and decision-model tools** (#8, parked with atrium-project#83):
  [`tools/decide_documents.py`](https://github.com/ufal/atrium-digital-convert/blob/research/tools/decide_documents.py),
  [`tools/build_document_types.py`](https://github.com/ufal/atrium-digital-convert/blob/research/tools/build_document_types.py), `decision_client.py`,
  [`decisions/`](https://github.com/ufal/atrium-digital-convert/tree/research/decisions), `DECISION_*`.
- **The benchmark tools:** [`bench_compare.py`](https://github.com/ufal/atrium-digital-convert/blob/research/bench_compare.py), [`eval_metrics.py`](https://github.com/ufal/atrium-digital-convert/blob/research/eval_metrics.py),
  [`sample_stratify.py`](https://github.com/ufal/atrium-digital-convert/blob/research/sample_stratify.py) and the [benchmark page](https://github.com/ufal/atrium-digital-convert/blob/research/docs/evaluation/benchmark.md).
- **The samples report and the Phase 0 probes** (#5): [`tools/samples_report.py`](https://github.com/ufal/atrium-digital-convert/blob/research/tools/samples_report.py),
  [`digital_born/`](https://github.com/ufal/atrium-digital-convert/tree/research/digital_born).

`POST /describe` and `--describe` stay in 2.1.0-beta, deprecated, and go at the next major version (above).

## On the `research` branch

What left this tool's releases in 2.1.0-beta is on the
[`research` branch](https://github.com/ufal/atrium-digital-convert/tree/research), which has no CI, images or releases
([CONTRIBUTING](CONTRIBUTING.md#the-research-branch) says how it is kept in step):

- **The Docling engine** (`--engine docling`): [`api_util/digital_docling.py`](https://github.com/ufal/atrium-digital-convert/blob/research/api_util/digital_docling.py),
  [`requirements_digital_docling.txt`](https://github.com/ufal/atrium-digital-convert/blob/research/requirements_digital_docling.txt), the `digital-docling` image target and
  compose profile, `DOCLING_ARTIFACTS_PATH`, and its [sample docprocs](https://github.com/ufal/atrium-digital-convert/tree/research/data_samples/docproc/docling).
- **The direct Markdown converters** with their Tesseract fallback: [`api_util/pdf_to_md.py`](https://github.com/ufal/atrium-digital-convert/blob/research/api_util/pdf_to_md.py),
  [`api_util/docx_to_md.py`](https://github.com/ufal/atrium-digital-convert/blob/research/api_util/docx_to_md.py), [`requirements_docmd.txt`](https://github.com/ufal/atrium-digital-convert/blob/research/requirements_docmd.txt) and
  `doc_to_visual_md.py --legacy` and `--ocr`.
- **The document-type and decision-model tools** (#8, parked with atrium-project#83):
  [`tools/decide_documents.py`](https://github.com/ufal/atrium-digital-convert/blob/research/tools/decide_documents.py),
  [`tools/build_document_types.py`](https://github.com/ufal/atrium-digital-convert/blob/research/tools/build_document_types.py), `decision_client.py`,
  [`decisions/`](https://github.com/ufal/atrium-digital-convert/tree/research/decisions), `DECISION_*`.
- **The benchmark tools:** [`bench_compare.py`](https://github.com/ufal/atrium-digital-convert/blob/research/bench_compare.py), [`eval_metrics.py`](https://github.com/ufal/atrium-digital-convert/blob/research/eval_metrics.py),
  [`sample_stratify.py`](https://github.com/ufal/atrium-digital-convert/blob/research/sample_stratify.py) and the [benchmark page](https://github.com/ufal/atrium-digital-convert/blob/research/docs/evaluation/benchmark.md).
- **The samples report and the Phase 0 probes** (#5): [`tools/samples_report.py`](https://github.com/ufal/atrium-digital-convert/blob/research/tools/samples_report.py),
  [`digital_born/`](https://github.com/ufal/atrium-digital-convert/tree/research/digital_born).

`POST /describe` and `--describe` stay in 2.1.0-beta, deprecated, and go at the next major version (above).

## Documentation

| For                 | To                                                         | Read                                                               |
|---------------------|------------------------------------------------------------|--------------------------------------------------------------------|
| using it            | set it up, run the command line, the service, Docker       | [docs/usage.md](docs/usage.md)                                     |
|                     | read the document as annotated Markdown                    | [docs/reference/markdown.md](docs/reference/markdown.md)           |
|                     | look up the formats and the docproc fields                 | [docs/reference/formats.md](docs/reference/formats.md)             |
|                     | see the docproc schemas                                    | [schemas/docproc/README.md](schemas/docproc/README.md)             |
|                     | see the paradata                                           | [docs/reference/paradata.md](docs/reference/paradata.md)           |
|                     | see the components' licences                               | [docs/reference/licences.md](docs/reference/licences.md)           |
| running the service | deploy and operate it, read its errors and limits          | [service/README.md](service/README.md)                             |
|                     | see the API contract                                       | [service/openapi.json](service/openapi.json)                       |
|                     | set every option                                           | [docs/configuration.md](docs/configuration.md)                     |
| judging the results | see what the AMČR samples showed                           | [docs/evaluation/amcr-samples.md](docs/evaluation/amcr-samples.md) |
| changing the code   | understand the text layers, `needsAtr` and the routes      | [docs/how-it-works.md](docs/how-it-works.md)                       |
|                     | see what is parked during the pilot                        | [docs/reference/parked.md](docs/reference/parked.md)               |
|                     | set up, test, release; find the history                    | [docs/development.md](docs/development.md)                         |
|                     | follow the conventions                                     | [CONTRIBUTING.md](CONTRIBUTING.md)                                 |

Terms used across the tools are explained in the
[ATRIUM glossary](https://ufal.github.io/atrium-project/glossary/). The documentation follows the ATRIUM
[documentation style](https://github.com/ufal/atrium-project/blob/main/docs/documentation-style.md).

## Licence, citation and acknowledgements

The code is MIT ([LICENSE](LICENSE)). It reads PDFs with pdfplumber/pdfminer.six and pypdfium2, office files with
python-docx and lxml (and the reader shared with atrium-ocr-postprocess), the legacy formats through
[LibreOffice](https://www.libreoffice.org/) (MPL-2.0); the service runs on FastAPI and uvicorn, and [flexiconv](https://github.com/ufal/flexiconv) is an optional TEITOK
adapter (MIT). The inventory of components and their licences is [para_config.txt](para_config.txt). Each run lists
the components it used, each with its own licence or terms. No licence of an output is computed: the rights in an
output follow the source document ([docs/reference/paradata.md](docs/reference/paradata.md)). Cite with
[CITATION.cff](CITATION.cff).

Developed by [ÚFAL](https://ufal.mff.cuni.cz/), Charles University, with AMČR (the Archaeological Map of the Czech
Republic) as the pipeline partner. Funded by the European Union under Horizon Europe
([ATRIUM](https://atrium-research.eu/), GA 101132163), with the support of the LINDAT/CLARIAH-CZ (LM2023062) and AIS
CR (LM2023031) research infrastructures, funded by the Ministry of Education, Youth and Sports of the Czech Republic.
Contact: the [issue tracker](https://github.com/ufal/atrium-digital-convert/issues).

Formerly `atrium-llm-enrich`; its history is in [docs/development.md](docs/development.md#history-of-the-repository).
