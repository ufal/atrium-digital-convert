---
name: atrium-digital-convert
description: Reads born-digital documents (PDF, DOCX, DOC, ODT, RTF; ODS, XLSX, XLS, TXT, CSV, TSV, JSON) into the docproc layout (atr/docproc-json) - pages, blocks and lines with their boxes - with a verdict and a route for every page; a page without usable text sends the whole document to text recognition (the ATR). Use this skill for born-digital archival documents, to find which pages need the ATR, or to turn a document into annotated Markdown. The ATRIUM record is built from the docproc by ocr-postprocess.
---

# ATRIUM digital-convert Skill 📄

This skill gives agents access to the **ATRIUM digital-convert** service: the first step of the ATRIUM route for
born-digital files. It reads a document's own text instead of running text recognition on it, and says, page by
page, whether that text can be used. It writes the **docproc layout** (`atr/docproc-json`, release 2.0.1-beta); the
ATRIUM document record is built from it by ocr-postprocess. It follows a **server-client** design: a FastAPI
server (in `service/`) does the conversion, and a zero-dependency client script (`scripts/atrium_convert.py`) is
the only thing the agent calls directly.

## Operational Requirements ⚙️

- **Server**: a running instance is required. Default `http://localhost:8000`; override with `--base-url` or the
  `ATRIUM_DC_URL` environment variable. The service calls no other service.
- **Client dependencies**: none - Python 3 standard library only.
- **Server dependencies**: Docker (recommended, compose `api` profile; the image includes LibreOffice) or a
  Python venv with `service/requirements.txt`. Office documents and XLSX/XLS need LibreOffice (`soffice`), and a PDF
  needs pypdfium2; without them a local server answers 501.
- **First launch**: no model and no download; the first Docker start pulls or builds the image.
- **Limits**: 250 MB per file (`MAX_UPLOAD_MB`), 2,000 pages (`MAX_PAGES`), 2 conversions at once
  (`MAX_CONCURRENT_JOBS`; HTTP 429 with `Retry-After` when busy).
- **Readiness**: `GET /health` is liveness; `GET /ready` is the readiness probe; `GET /info` reports the version,
  the limits, the accepted types and whether LibreOffice is present.

## Pages and routes 📄

Every page of the original is listed in the docproc's `metadata.routing.pages`, with its `route`:

| `route`      | Meaning                                                                                                                                                      |
|--------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `text-layer` | the page's own text is used                                                                                                                                  |
| `atr`        | the page needs text recognition: no text layer, text that does not decode, an earlier OCR run's text, or a page of an office document holding only a picture |
| `empty`      | nothing to read; the page has no `pages[]` entry                                                                                                             |

A page in `pages[]` carries `textLayer` (`digital`, `garbled`, `ocr`, `none`, `blank`), and `needsAtr` with
`needsAtrReason` when it needs the ATR. **If any page is routed `atr`, the whole document goes through the ATR**,
with those pages forced; nothing is refused for its pages. Pictures, charts and drawings are `figure` blocks.

## Workflows 🪄

### 1. Ensure the server is running

```bash
bash scripts/server.sh          # Docker Compose api profile (or the local fallback)
bash scripts/server.sh --local  # force a local server in venv-dc (no Docker)
```

Idempotent: exits at once if `GET /ready` already answers 200.

### 2. Convert

```bash
# One PDF: one row per page (route, text layer, lines, needs the ATR or not)
python3 scripts/atrium_convert.py small_data_samples/enrichable.pdf

# A text page, a scanned page and a blank page: routed text-layer, atr and empty
python3 scripts/atrium_convert.py small_data_samples/image_only.pdf

# A DOCX, with the docproc and annotated Markdown written to a directory
python3 scripts/atrium_convert.py small_data_samples/minimal.docx --markdown --out-dir out/

# With the AMČR seed, which names the document and its digest
python3 scripts/atrium_convert.py report.pdf --seed report.seed.json --out-dir out/

# Discover capabilities and limits
python3 scripts/atrium_convert.py --info
```

### 3. Interpret the output

- **Table and CSV** (`--format csv`): FILE, PAGE, ROUTE, TEXT_LAYER, LINES, NEEDS_ATR and REASON, one row per page
  of the original. The table cuts the last column to 70 characters; CSV and JSON keep it whole.
- **JSON** (`--format json`): the server's whole answer per document, keyed by `doc_id`: the `docproc`, the reader
  details (`reader`), the `markdown` when asked, an office document's `rendered_pdf` when the ATR or
  page-classification will read it, and the call's provenance (`paradata`).
- **Files** (`--out-dir`): `<doc_id>.docproc.json`, `<doc_id>.md` with `--markdown`, and `<doc_id>.rendered.pdf`
  when the server returned the rendering (not stored; the docproc's page numbers and boxes refer to it).
- One summary line per document goes to stderr; stdout stays clean for CSV and JSON.

## Agent Guidelines 🤖

1. **Route by the verdict, not by the file type.** If any page is routed `atr`, send the whole document to the
   ATR, with those pages forced. Otherwise hand the docproc to ocr-postprocess, which builds the record.
2. Prefer `--format json` when the result feeds further processing; pass the docproc on with `--out-dir`.
3. For full request and response schemas, fetch `GET /openapi.json` from the running server (Swagger UI at
   `/docs`); `service/README.md` is the runbook.
4. Exit code `2` (unreachable): start the server (`bash scripts/server.sh`) and retry once. Exit code `3` (server
   error): the client has already retried a 503 or 504, and a 502 that is not final, three times. Read the hint
   printed under the error, check `GET /health?deep=true` and the server log, and do not loop.
5. **Refusals name their fix.** 415: not a type this service reads (an image goes to the ATR). 422
   `source_digest_mismatch`: the seed was made for another file. 422 `limit_exceeded`: a reading would leave
   content out, which fails the call rather than returning part of it. 422 with `cause` `corrupt` or `encrypted`:
   a file that cannot be read whole, such as a DOCX table whose rows cannot be read or a PDF pypdfium2 cannot open.
   501: no LibreOffice (an office document) or no pypdfium2 (a PDF) on this server. 429: wait for `Retry-After`.
6. **Size:** files over 250 MB are refused by default. Ask the operator to raise `MAX_UPLOAD_MB`, or split the
   document, and tell the user which you did.
7. Do not bypass the API by importing the converter directly. Every call returns its provenance as `paradata`, a
   Process Run Crate `CreateAction` naming the original and the docproc by SHA-512; the service writes no
   paradata file.

## Acknowledgements & Citations 🙏

Developed within the [ATRIUM](https://atrium-research.eu/) project at ÚFAL, Charles University, for the
Archaeological Map of the Czech Republic (AMČR). If you use this service for research, cite the repository's
`CITATION.cff`.
