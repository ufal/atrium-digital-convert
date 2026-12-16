# How digital-convert works

What the converter decides about each page, and how a page reaches the ATR, AIS CR's text-recognition service. The
formats and the docproc's fields are in [reference/formats.md](reference/formats.md); the service's fields and errors
in [../service/README.md](../service/README.md).

## docproc and the route to the record

```
AMČR upload ──► seed (doc_id, source.sha512, filename, media_type)
                   │
                   ▼
   born-digital? ──yes──► digital-convert  /reformat ──► docproc ──► ocr-postprocess builds the record
                   │        visual: PDF;                 │                ──► nlp-enrich, keyword-extract, …
                   │        DOCX/DOC/ODT/RTF rendered    │
                   │        textual: sheets, TXT,        ├─ pages routed `atr` ──► the ATR (whole document: the PDF or
                   │        CSV, TSV, JSON (never ATR)   │                         the rendered PDF, those pages forced;
                   │                                     │                         its docproc stored)
                   no (an image)                         └─ forced pages + figure pages ────► page-classification
                   ▼                                                    (those pages of the PDF or the rendered PDF)
                  ATR
```

**Two workflows:**

* **Visual.** A PDF is read on its own pages. An office document (DOCX, DOC, ODT, RTF) keeps its native text and
  takes its pages from a LibreOffice rendering: each native line is matched word by word to the rendered PDF, cut
  where the rendering breaks it and given the box of its rendered words (`api_util/render_place.py`). Its text is
  what its XML holds, read in full. The PDF rule holds for it too: a page with no text of its own (no line outside
  its running header and footer) that shows a picture, a pasted scan the usual case, goes to the ATR, and the whole
  document with it (atrium-project#84 decision 3). A page of a table, a chart or a text box alone keeps its text, and
  a rule or a repeated logo sends no page. Each picture is a `figure` block with its box (decision 6): an image of
  24 pt or more that is not a repeated logo, or a DOCX's chart, SmartArt diagram, shape or OLE object, boxed on the
  rendering from its size in the DOCX. The rendered PDF is the page source of the ATR and page-classification for an
  office document, so its page numbers and boxes are the docproc's. The paradata name it for every office document
  by SHA-512, not stored, and it is handed over when one of them reads it (decision 5).
* **Textual.** A spreadsheet or a text-only file (TXT, CSV, TSV, JSON) has no pages to render. Its text is
  extracted as it is, it carries no geometry, and it goes straight to scoring. Its pages are never routed `atr`.
  A sheet keeps every non-empty cell, numbers and dates in the form the sheet displays them: an ODS stores
  that text itself, and an XLSX or XLS is displayed by LibreOffice in cs-CZ and read as the ODS it makes.

digital-convert writes the layout as docproc and no record; ocr-postprocess builds the record from it.

* **The AMČR seed.** With a seed (`document_json`), the docproc is named by the seed's `doc_id`. The seed's
  `source.sha512` is checked against the uploaded bytes before anything is parsed: a mismatch is
  `source_digest_mismatch` (HTTP 422, CLI exit 3), so nothing is produced for the wrong file. The seed is read,
  never written, and the run's paradata name it as an input.
* **Pages the converter cannot vouch for** are routed `atr` in `metadata.routing.pages[]` (docproc 1.1) with a
  `reason` (stable codes, then why in words), and their `text_layer_verdict` says why (`garbled`, `ocr`, `none`):
  * no text layer (a scan, text drawn as curves): `none`;
  * a text layer that does not decode (broken font encodings, replacement characters): `garbled`;
  * since 2.1.0-beta, a layer that decodes but whose words lose letters to unmapped glyphs, in 5 % of the page's
    words or more, its running header and footer included (`LOST_LETTER_WORD_SHARE`): `garbled` too;
  * only when a deployment sets `LOST_LETTER_DOCUMENT_SHARE` (off by default since 12-16; 0.5 was tried), every
    other page with a text layer and a letter of a PDF whose text-layer pages are `garbled` in that share: `garbled`
    too, so one engine reads that document;
  * a prior OCR run: `ocr`.
  An office page needs the ATR for its objects (above), never for its layer. Those pages are routed `atr` in
  `metadata.routing.pages[]`. An empty page is routed `empty` and is not in
  `pages[]`. A PDF page without text counts as empty only when its rendering shows nothing at all: no pixel of a
  50 dpi render darker than 250 of 255 (`BLANK_RENDER_DPI`, `BLANK_INK_LEVEL` in `api_util/digital_pdf.py`, named in
  the paradata as `blank_page`); any mark keeps it `none`, for the ATR. No document is refused for its pages. When a
  page needs the ATR, the ATR's docproc is the stored one, so this one is recorded as an intermediate
  (`stored: false`); ocr-postprocess keeps this docproc's exact lines on the other pages when it builds the record
  from both.
* **Pictures and their text** (a PDF, since 2.1.0-beta; [formats](reference/formats.md)): images and drawings
  within 10 pt of each other are one picture, a drawing sheet's frame holds one; logos under 3 % of the page,
  backgrounds over 90 % and the same image or drawing repeated at the same place on several pages are none (a
  different photo at the same place of a photo plate is a picture). An image or a stroke counts where its clipping
  path shows it, a line drawn as a thin rectangle is a rule, and an image its text covers a quarter of is that
  text's background. A line that lies on one of a picture's parts (an image, a drawing, its sheet or its own drawn
  frame), or belongs to the embedded drawing that draws it, is the picture's text: kept, never chosen by what it
  says, and written as the figure's `.t0` block, apart from the page's reading order. A glyph painted twice is
  read once, and the line says so (`repair:doubled-glyphs`).
* **The legacy DOC and XLS** are read through LibreOffice: it converts a DOC to DOCX first, which is then rendered
  like any office document, and an XLS, like an XLSX, to ODS. LibreOffice is among the components a run lists, with
  its version, as a fact; see [Paradata and provenance](reference/paradata.md#paradata-and-provenance).

The per-page assessment of `/describe`, which goes further than `needsAtr`, is parked during the AMČR pilot and
deprecated in 2.1.0-beta:
[parked features](reference/parked.md).
