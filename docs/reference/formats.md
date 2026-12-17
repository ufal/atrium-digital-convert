# Formats and what the docproc holds

Every input format, how it is recognised and read, and which layout cues reach which docproc field. The output is
docproc ([schemas/docproc/](../../schemas/docproc/README.md)), not the record; the development dict behind the
Markdown view keeps the older record-shaped names (`lines[].group_id`, `style`, `tables[]`), listed last in the table
below.

## Formats

The type is decided by the file's content. The extension only names the file, so a mislabelled
upload is read as what it is; for plain text it chooses the dialect (`.csv`, `.tsv`, `.json`).
Each type takes one of two workflows:

* **visual**: a document with pages. Every page gets a text-layer verdict, and a PDF page whose text cannot be
  used is routed `atr` with its reason, so the pipeline forces it to the ATR (docproc 1.1). An office document keeps
  its native text and takes its pages from a LibreOffice rendering (see below); a page of it with no text of its own
  that shows a picture is routed `atr` too, as a PDF page without text is. Each picture is a `figure` block: with the
  forced pages, the pages holding one are the ones for page-classification.
* **textual**: text with nothing to render, extracted as it is. It has no page geometry and never goes to the
  ATR, only straight to scoring.

| Input | Workflow | Recognised by                        | Text from                                                                   | format (≤ 1.0) | Pages                                                | Geometry                             |
|-------|----------|--------------------------------------|-----------------------------------------------------------------------------|----------------|------------------------------------------------------|--------------------------------------|
| PDF   | visual   | `%PDF-`                              | `digital_pdf.py` (pdfplumber, pypdfium2), or Docling (`--engine docling`)   | `pdf-digital`  | PDF pages, named by `/PageLabels` (`i`, `ii`, `A-1`) | exact boxes, points, top-left origin |
| DOCX  | visual   | ZIP with `word/document.xml`         | `digital_docx.py` (python-docx, lxml)                                       | `docx`         | the rendering's pages                                | boxes measured on the rendering      |
| DOC   | visual   | OLE2 with a `WordDocument` stream    | headless LibreOffice → DOCX → `digital_docx.py`                             | `doc`          | the rendering's pages (of the DOCX)                  | boxes measured on the rendering      |
| ODT   | visual   | ZIP, ODF `mimetype`                  | `text_formats.py`, the shared reader (vendored from atrium-ocr-postprocess) | `odt`          | the rendering's pages                                | boxes measured on the rendering      |
| RTF   | visual   | `{\rtf`                              | `text_formats.py`                                                           | `rtf`          | the rendering's pages                                | boxes measured on the rendering      |
| ODS   | textual  | ZIP, ODF `mimetype`                  | `text_formats.py`                                                           | `ods`          | one per sheet, labelled by the sheet name            | none                                 |
| XLSX  | textual  | ZIP with `xl/workbook.xml`           | headless LibreOffice, cs-CZ → ODS → `text_formats.py`                       | `xlsx`         | one per sheet, labelled by the sheet name            | none                                 |
| XLS   | textual  | OLE2 with a `Workbook`/`Book` stream | headless LibreOffice, cs-CZ → ODS → `text_formats.py`                       | `xls`          | one per sheet                                        | none                                 |
| TXT   | textual  | text, not one of the below           | `digital_text.py`, with the shared reader's decoding                        | `txt`          | form-feed sections                                   | none                                 |
| CSV   | textual  | text named `.csv`                    | `digital_text.py` (the standard `csv` module)                               | `csv`          | one                                                  | none                                 |
| TSV   | textual  | text named `.tsv`/`.tab`             | `digital_text.py`                                                           | `tsv`          | one                                                  | none                                 |
| JSON  | textual  | text named `.json`                   | `digital_text.py` (the standard `json` module)                              | `json`         | one                                                  | none                                 |

* **The format column** is what docproc's `sourceFormat` said until 1.1, which has none: the original's media type
  is the paradata's (`encodingFormat`), and `/reformat`'s `reader` says the workflow. A PDF was `pdf-scanned` when
  no page's text layer was used, else `pdf-digital`, a mixed PDF too.
* **A PDF page for the ATR** (routed `atr`, with its reason's codes): no text layer, a prior OCR layer (invisible text), a
  layer that does not decode (`garbled`: mojibake, or lines over 15 % unmapped glyphs), and since 2.1.0-beta a page
  whose words lose letters to unmapped glyphs (U+FFFD) in at least `LOST_LETTER_WORD_SHARE` of them (5 %, two words
  or more; `garbled`, reason `lost letters: …`), counted over all of its lines, its running header and footer
  included (since 12-10). Only the damaged pages are flagged, unless a deployment sets `LOST_LETTER_DOCUMENT_SHARE`
  (off by default; 0.5 was tried) and that share of the PDF's pages with a text layer are `garbled`: then every
  page of it with a text layer that holds a letter is `garbled` too (reason `lost letters in the document: …`),
  so one engine reads the document (since 12-10). A page of a mixed PDF that is born-digital keeps its text.
* **OCR with visible text** (Acrobat's ClearScan and the like: the scan replaced by text drawn as text) has no
  image under its text, so it reads as a born-digital text layer. AMČR adds no OCR at upload, and such a PDF
  has not been tested (atrium-project#84, 13 December).
* **A PDF's pictures** (`digital_graphics.py`, since 2.1.0-beta, #5):
  * Raster images and vector drawings (curves, diagonal lines, filled shapes; never rules, borders, table grids
    or white boxes) that overlap or lie within `FIGURE_MERGE_GAP_PT` (10 pt) of each other are **one picture**,
    on every page, its `bbox` the union of theirs: a photo or a plan saved as tiles is one `figure` block. Two
    raster images join only when they touch (within 1 pt, since 12-10): a photo's tiles touch, the photos of a
    plate set 2-10 pt apart are a `figure` each. A drawing sheet (an unfilled frame over 30 % of the page holding 50 curves and diagonal lines or more) is one
    picture with everything inside its frame.
  * An image or a stroke is where the page shows it: its placement cut by its clipping path (a picture cropped in
    Word, map tiles shown in part). A line drawn as a filled rectangle thinner than 1.5 pt is a rule, however long
    (table grids, photo borders). An image its text covers a quarter or more of is that text's background (a table
    row drawn as an image strip, a text box), not a picture. An image of one colour (a stencil mask, or an image
    without a mask whose pixels are all alike: the coloured layer of a section, a coloured bar) draws a filled
    rectangle and counts as one (since 12-10): a fill of the drawing it lies in, alone no picture.
  * A drawing covering less than `FIGURE_MIN_PAGE_SHARE` (3 %) of its page is a corner logo, and so is a picture
    holding an image that covers less than `FIGURE_MIN_IMAGE_SHARE` (1 %, since 12-10); one covering more
    than `FIGURE_MAX_PAGE_SHARE` (90 %) a background or a full-page scan: neither is a `figure` block (the
    scan's page still goes to the ATR by its text layer). Neither is a picture under 24 pt either way, one
    repeated at the same place on several pages (a logo in the running header), or one at least a quarter
    covered by text (a watermark, a text box). A repeat is the same image data and the same strokes at the
    same place (since 12-10): a page template that shows a different photo at the same place on every page (a
    photo plate) shows a picture there on every page.
  * A picture drawn inside its own frame (an unfilled rectangle around it that holds no other picture, covers at
    most 90 % of the page and is less than a quarter text: a chart's border, a map's frame) has that frame as its
    `bbox` and as one of its parts.
  * A `figure` block's `flags` say what it is made of (`source:raster`, `source:vector`, `source:mixed`) and how
    many images it merges (`images:<n>`, when more than one).
* **The text of a PDF's pictures** (since 2.1.0-beta, #5; 12-09): every line is kept, and none is chosen by what it
  says. A line is part of a picture when it lies (by its centre) on one of the picture's parts: one of its images
  where it is shown, one of its drawings (its strokes within the merge gap of each other, boxed together), its
  drawing sheet, or its drawn frame; or when it is a text object of an embedded drawing (a Form XObject) that
  draws the picture. The box of pictures merged together is not a part: a caption set between two photos is the
  page's text. Such a line is the figure's child block `p{page}-b{n}.t0` (`type: text`, `parent` the figure, the
  figure's `children` naming it), right after the figure; it takes no part in the page's reading order, paragraphs
  or headings. In the Markdown it follows the page's body, between `FIGURE_TEXT_START` and `FIGURE_TEXT_END`.
  Running headers and footers and ruled tables stay the page's. Only pages whose text layer is `digital` are read
  so.
* **Doubled letters** (since 2.1.0-beta, #5): a glyph painted twice (a text shadow, fake bold, a doubled header
  font: "eexxaammppllee") is read once, including a shadow offset by more than half a narrow letter and letter
  pairs whose copies overlap. The line carries the flag `repair:doubled-glyphs`.
* **A PDF's text structure** (since 12-10, #5):
  * **Labels with their values.** On two or more lines in a row whose first segment ends with a colon at one x
    (a form's "Okres:", "K. ú.:"), each label is read with the segment after it on its line ("Okres: Pardubice"),
    and with the lines of a value set off its baseline beside the column, when they overlap it. Before, the
    labels and the values were read as two page columns, one after the other.
  * **Captions**: a block of up to 3 lines that opens with "Obr.", "Obrázek", "Tab.", "Tabulka", "Foto",
    "Fotografie", "Graf" or "Fig." and a number or a code ("Obr. A1"), set directly below or above a figure or
    a table (within 1.5 of its line height, overlapping it across), is its `caption` block (`parentBlockId`;
    the figure or table names it in `captionBlockId`), and no heading. A label alone or the place alone makes
    none.
  * **List items**: two or more lines that open, at one x, with the same marker (one glyph that is no letter or
    digit: "–", "-", "•", a symbol font's bullet, U+FFFD) are `list_item` blocks (`listMarker`), each with the
    lines indented under it; the text keeps its marker. "o" is no marker.
  * **Footnotes**: a block at the foot of the page's text, set under 95 % of the body size, that opens with a
    mark the text above sets as a reference (the mark alone, smaller than the word it follows, touching it and
    raised over it), is a `footnote` block, and so is each note after it opening with a referenced mark or the
    next number. A legend's "1 - navážka" or a height at the foot of a plan has no reference: no footnote.
* **Refused with a reason:**
  * images: `unsupported`, HTTP 415. Images skip digital-convert and go to the ATR;
  * PPTX, ODP, EPUB, Markdown, JSON Lines, HTML, XML (ALTO, PAGE, hOCR among them), compressed files and any other
    type: `unsupported`, HTTP 415, which lists the accepted types;
  * an encrypted file: `encrypted`;
  * a broken one: `corrupt`. This includes a CSV with a quoting error, a JSON that is not one document, a DOCX
    table whose rows or cells cannot be read, a PDF that pypdfium2 cannot open or whose pages pypdfium2 and
    pdfplumber count differently, and a reading the shared reader would only make by skipping content;
  * a ZIP bomb: `zip_limits_exceeded`.
* **Office documents: native text on rendered pages** (`office_render.py`, `render_place.py`).
  * The text is the native reader's. It reads the document as written: headings, notes, tables, tracked changes
    accepted.
  * A DOCX is read in full from its XML, including text outside its runs: an equation (Office Math) joins its
    paragraph as linear text (`x^2`, `a/b`, `√x`); a SmartArt diagram's node text and a chart's titles, axis
    titles, series names and text categories follow their anchor paragraph, as a text box does. A chart's numbers
    are not read: the rendering draws them. Comments stay out, as in the rendering. An embedded OLE object (an
    Equation 3.0 formula, a pasted workbook) has no text in the XML; it counts among the page's graphics. A table
    in a header, footer or note gives its cells' text as lines of that region, without a table block.
  * The pages are LibreOffice's rendering of the document, read by the light PDF engine. The rendering is made from
    a copy with the tracked changes accepted (DOCX and ODT; a DOC from its converted DOCX), because LibreOffice
    draws deletions.
  * Each native line is matched word by word to the rendering, in reading order, and cut where the rendering breaks
    it. A line of the docproc is therefore a visual line of the native text, with the box of its rendered words
    (`measured`).
  * A native line the rendering does not show, such as hidden text or a text box with no size, keeps its text on
    the page of the line before it, with `bboxPrecision: absent`. It is never dropped.
  * Each page then gets the PDF page's decode verdicts as flags, but its text is what the XML holds: a layer that
    does not decode never sends an office page to the ATR. What does is the PDF rule (atrium-project#84 decision
    3): a page with **no text of its own that shows a picture**, that is no line outside its running header and
    footer, and at least one picture (24 pt or more, not a repeated logo, or a drawing). Such a page is routed `atr`
    (`picture_only`), and the ATR reads it from the rendered PDF: a scan pasted into a report is the usual case. Its
    `text_layer_verdict` stays the rendering's. A page of a table, a chart or a text box alone keeps its
    text (they are the page's own text); a rule, a page border or a repeated logo sends no page; a page with nothing
    on it is `empty`. ODT and RTF follow the same rule; their headers and footers are not read.
  * Each picture a page shows is a `figure` block after its text and table blocks (decision 6): a raster image of
    the rendering, or a DOCX's chart, SmartArt diagram, shape or OLE object. A drawing is boxed on the rendering:
    its size comes from the DOCX (`wp:extent`, a VML shape's style, an OLE object's original size), and the box is
    the rendering's image of that size (an OLE preview) or the vector paths of that size nearest its anchor, on the
    anchor's page or the page before. A drawing not found keeps no box, and the paradata count it
    (`figures_without_box`). A figure block has no `lines`, `content` or `imageRef`.
  * Text inside a picture on a page with text (a photo of a page beside a paragraph, a caption paragraph under a
    scan) is not read: the page keeps its text, and its figure block puts it among the pages for
    page-classification.
  * The rendered PDF is what the ATR and page-classification read for an office document: page-classification
    takes PDFs only, and the page numbers of both must be the docproc's. It comes back as `rendered_pdf` from
    `/reformat` whenever one of them reads it: a page is forced to the ATR or holds a figure block. The command
    line writes it then with `--rendered-out`.
  * The paradata name it for every office document by SHA-512 in `result`, as `rendered-pdf` with `stored: false`
    (a stand-in name; decision 5): the docproc is built on it, whether or not anything reads it. A rerun lays the
    pages out the same, so the docproc does not change, but the PDF's own bytes may differ: a later step uses the
    bytes handed over, never a re-render.
* **The textual workflow: extracted as it is.**
  * A TXT keeps its physical lines; a blank line ends a paragraph (one block).
  * A CSV or TSV row is one line of its non-empty cells joined by a tab, the header row and every column included
    (the shared reader would keep only a `text` column).
  * A JSON gives every string value, in document order, one block each. Keys, numbers, booleans and null are
    structure.
  * The decoding is the shared reader's: BOM, UTF-8, then the archive's code pages (cp1250 first). Undecodable bytes
    become U+FFFD and stay for scoring to judge.
  * A line longer than `MAX_LINE_CHARS` (1000) is wrapped at a word boundary, as ocr-postprocess's own text path
    does. Each wrap is a `split` in the paradata `limits` and in `limits_applied`.
  * Decode flags (`decode:garbled`) stay on the lines, but a textual page never needs the ATR.
* **No geometry is fabricated.** The textual workflow's docproc pages carry no size and their blocks no `bbox`, as
  the schema allows for flow documents.
* **Spreadsheets: every cell, as the sheet displays it.** In AMČR's sheets the numbers and dates are the content.
  * A row's non-empty cells become one line, joined by a tab, as a CSV row does: text, numbers, dates, times,
    percentages, currency, booleans, and a formula as its cached result.
  * An ODS stores the text each cell displayed, and that text is read. A typed cell without it keeps its stored
    value (`1.5`, `2021-03-15`), counted in the note `ods_values_as_stored`.
  * An XLSX or XLS stores raw values and number formats, and how they read depends on the viewer's locale. So
    LibreOffice displays the sheet in cs-CZ (`SPREADSHEET_LOCALE` in `api_util/digital_legacy.py`, set in the run's
    throw-away profile) and the ODS it makes is read: `12`, `1,50`, `12 345`, `25 %`, `15.3.2021`, `13:30`, `PRAVDA`.
    The digit groups' no-break space is read as a space. The paradata name the locale (`spreadsheet_locale`).
  * Every sheet is read, hidden ones too, and each sheet is one block, so a consumer keeps a sheet together. A
    repeated cell or row past `ATRIUM_TEXT_INGEST_ODF_REPEAT_CAP` fails the conversion rather than dropping content.
    Spreadsheet cell grids are a follow-up.
* **The shared reader.** ODT, ODS and RTF, and an XLSX or XLS as the ODS LibreOffice makes of it, go through
  atrium-ocr-postprocess's reader (the hub's "one document reader"), not a second fork.
  `tests/test_vendored_reader_parity.py` pins the copy by its SHA-256. The para-drift workflow
  compares it with ocr-postprocess's `test` head, and the hub's `scripts/revendor_shared.sh`
  refreshes it.
* **LibreOffice** (conversion and rendering):
  * LibreOffice runs headless, with a private, throw-away profile and a time limit
    (`LIBREOFFICE_TIMEOUT_S`). `LIBREOFFICE_BIN` names the binary (default: `soffice` or
    `libreoffice` on `PATH`).
  * The paradata name the original file by its SHA-512, so the run describes the file that
    was uploaded, not the converted or rendered one, with its media type.
  * LibreOffice is listed among the run's components with its version, as a fact.
  * A spreadsheet's conversion sets the profile's locale (cs-CZ, above); a rendering sets none.
  * Without LibreOffice an office document, an XLSX or an XLS fails with `dependency_missing` (HTTP 501, CLI exit
    2). PDF, ODS and the text-only inputs still work.
* **The OCR-layer census of a PDF** (pypdfium2) decides whether a page's text layer is a prior OCR run. It fails
  closed: without pypdfium2 a PDF fails with `dependency_missing` (HTTP 501, CLI exit 2), and a page whose census
  cannot be taken keeps its words and goes to the ATR (`none`, routed `atr`, its reason `census_failed`). Until
  v2.0.2-beta such a page passed as born-digital text.

## What the docproc holds

| Layout cue                | PDF (light engine)                                                  | DOCX, DOC                                                          | ODT / RTF                | ODS / XLSX / XLS | TXT / CSV / TSV / JSON                     | docproc field (development dict)                                         |
|---------------------------|---------------------------------------------------------------------|--------------------------------------------------------------------|--------------------------|------------------|--------------------------------------------|--------------------------------------------------------------------------|
| Pages                     | PDF pages, named by `/PageLabels`                                   | the rendering's pages                                              | the rendering's pages    | sheets           | form-feed sections (TXT); one              | `pages[].pageNumber`, routing (`pages[]`: `page`, `page_index`)          |
| Text blocks / paragraphs  | vertical gaps, per column                                           | one per paragraph and page, one per table cell                     | paragraph, table cell    | sheet            | paragraph (TXT), file, string value (JSON) | `blocks[]` with `lines[]` (`lines[].group_id`)                           |
| Lines                     | visual lines                                                        | visual lines of the native text                                    | the same                 | rows             | physical lines, rows; wrapped at 1000      | `blocks[].lines[]`                                                       |
| Reading order             | words, columns (column-major), headers first                        | document order; text boxes, SmartArt and charts after their anchor | document order           | row order        | file order                                 | `readingOrder` (`lines[]` order)                                         |
| Headings                  | size over body, not a 2nd body; bold title; a letter                | outline level, then style name (`Heading N`, `Nadpis N`)           | —                        | —                | —                                          | `type: heading`, `level` (`style.heading_level`)                         |
| Bold / italic             | font name                                                           | run → character style → paragraph style                            | —                        | —                | —                                          | — (`style.bold` / `.italic`)                                             |
| Running header / footer   | margin lines repeated across pages, page numbers                    | each section's header and footer                                   | —                        | —                | —                                          | `type: header` / `footer` (`style.region`)                               |
| Footnotes                 | small type at the foot, a raised mark above it (12-10); Docling too | footnotes and endnotes                                             | —                        | —                | —                                          | `type: footnote` (`style.region = footnote`)                             |
| Captions                  | "Obr. 1", "Tab. 2"… just above or below (12-10)                     | —                                                                  | —                        | —                | —                                          | `type: caption`, `parentBlockId`; the target's `captionBlockId`          |
| List items                | 2+ lines opening with one bullet glyph (12-10)                      | —                                                                  | —                        | —                | —                                          | `type: list_item` with `listMarker`, the text as read                    |
| Tables                    | ruled; unruled of 3+ lined-up columns (gutters); Docling: any       | tables, merged cells, one per page they reach                      | cells as lines           | — (follow-up)    | — (rows as lines)                          | `type: table`, `cellGrid` (`tables[]` + `cells[].group_id`)              |
| Bounding boxes, page size | exact, points, top-left origin                                      | measured on the rendering, points                                  | the same                 | none             | none                                       | block and line `bbox`, `bboxPrecision`, page `width`/`height` (`canvas`) |
| Graphics                  | photos 1-90 %, drawings 3-90 % of the page, merged                  | pictures; charts, SmartArt, shapes, OLE, boxed                     | the rendering's pictures | —                | —                                          | `figure` blocks with their `bbox`, no `imageRef` (decision 6)            |
| Untrustworthy text        | mojibake, unmapped glyphs, lost letters, no layer, OCR              | decode flag only (never routed `atr`)                              | the same                 | decode flag only | decode flag only                           | line `flags: [decode:garbled]`; routing `text_layer_verdict`, `atr`      |
| A page for the ATR        | no usable text layer                                                | no text of its own, and a picture                                  | the same                 | never            | never                                      | routing `atr` with its `reason` (codes, then why)                        |

* **Engines.**
  * `--engine light` (default) uses `requirements_digital.txt`: permissive licences, no models, no
    network.
  * `--engine docling` is opt-in and PDF only (`requirements_digital_docling.txt`). Docling's layout
    and table models decide reading order, headings, furniture, footnotes and tables on complex
    pages, and the light engine's lines keep their exact geometry.
  * Docling needs torch and its model weights: `docling-tools models download layout tableformer -o DIR` and
    `DOCLING_ARTIFACTS_PATH=DIR`. The Docker target `digital-docling` does this at build time; it is
    built locally, never published. It runs on a CPU (install torch's CPU wheels first, as
    `requirements_digital_docling.txt` says) and a GPU is optional. OCR stays off in both engines.
* **Coordinates.** A PDF's boxes are on the displayed page: the origin is the top-left corner of the CropBox, after
  /Rotate, in points with the page's /UserUnit applied (`userUnit` is written, for information, when it is not 1).
  Text set upright on a page later turned by /Rotate is read upright, in the order it was set. The boxes are
  checked against pdfium's rendering of rotated, cropped and offset pages. The Docling engine lays its
  structure over the same lines; text it reads that no line holds keeps Docling's own box, which is not checked
  on a page whose CropBox or MediaBox is offset.
* **Output gate.** A docproc is never written if it fails any of these:
  * the docproc 1.1 draft (`schemas/docproc/1.1/docproc.schema.json`), a document without page geometry included:
    a page without size has no `width`, `height` or `coordinateUnit`, and a block without a box declares
    `bboxPrecision: absent`;
  * the seed digest check.
