# docproc schemas

digital-convert writes the document's layout as docproc (`atr/docproc-json`), the layout format the ATR, AIS CR's
text-recognition service, writes for scanned pages. ocr-postprocess builds the ATRIUM record from it. The schema is
ARÚP's: ARÚP versions it under an ARUP-CAS identifier in its aiscr-docs-pipeline repository, where the outputs are
validated; the ATR's team and ÚFAL propose changes, and ARÚP decides.

| File                                   | What it is                                                                                                                                                                                    |
|----------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `1.1/docproc.schema.json`              | docproc 1.1, the draft in [ARUP-CAS/aiscr-docs-pipeline#21](https://github.com/ARUP-CAS/aiscr-docs-pipeline/pull/21) at `ad08eb2`, verbatim: what digital-convert's docproc validates against |
| `1.1/docproc.flow.schema.json`         | the same draft without the page sizes and block boxes it requires, for documents that have none (`tools/docproc_flow.py`)                                                                     |
| `1.1/examples/mixed-six-pages.json`    | the draft's example of an assembled mixed PDF, verbatim                                                                                                                                       |
| `document.actual.schema.json`          | the ATR's schema as its team delivered it on 10 November 2026, verbatim (history)                                                                                                             |
| `document.atrium-proposal.schema.json` | that schema with ÚFAL's asks 3, 5, 10, 13 and answer 12 applied (`tools/docproc_proposal.py`; history: 1.1 took them up)                                                                      |

**docproc 1.1 is a draft.** Kate and Ronald are asked to confirm it in
[ARUP-CAS/aiscr-docs-pipeline#22](https://github.com/ARUP-CAS/aiscr-docs-pipeline/issues/22); until then the
November agreement on the route stands. The copy is never edited here: a new revision is copied from
aiscr-docs-pipeline, and `tests/test_docproc_writer.py` pins its digest, so a copy that drifts fails the tests.

**What digital-convert writes in 1.1:**

- `version` `1.1` and `pageCount`, the number of pages of the original; no run data (`processedAt`, `pipeline`,
  `sourceFile`, `sourceHash`) and no `sourceFormat`: the run, the original, its media type and its SHA-512 are the
  paradata's.
- `metadata.routing.pages[]`: every page once, `page`, `route` (`digital-convert`, `atr`, `empty`),
  `text_layer_verdict` and `forced: false`. A page digital-convert reads is `digital`, an empty page `blank`; a page
  it cannot read keeps its own verdict (`garbled`, `ocr`, `none`, or `digital` for an office page that shows only a
  picture) and carries `reason`: stable codes (`no_text_layer`, `suspected_ocr_layer`, `undecodable_text`,
  `mojibake`, `lost_letters`, `lost_letters_document`, `furniture_only`, `census_failed`, `picture_only`) and, after
  a colon, why in words. digital-convert forces nothing: the pipeline chooses the pages the ATR reads, by default
  those routed `atr`, and passes the codes on as `forced_reason`.
- `pages[]`: the pages digital-convert reads (`digital-convert`). A page routed `empty` or `atr` is in the routing
  only: only the ATR's page of an `atr` page is ever stored, so a reader that finds an `atr` page without a page
  knows the docproc was not assembled, and one with a page knows it is the ATR's.
- Blocks: ids `p{page}-b{n}`, dense `readingOrder`, `cellGrid` tables. Each picture a page shows is a `figure` block
  with its `bbox`, no `lines`, no `content` and no `imageRef`; a PDF's picture says what it is made of in `flags`
  (`source:raster`, `source:vector`, `source:mixed`). The text that is part of a PDF's picture
  (atrium-digital-convert#5) is the figure's child block: `<figure id>.t0`, `type` `text`,
  `readingOrderRole: figure-text`, `parent` the figure, right after it, whose `children` names it. A caption linked to
  its figure or table is `readingOrderRole: caption` with `parentBlockId`, the target naming it in `captionBlockId`.
- Lines: `text`, `bbox` and `bboxPrecision` (`measured`, or `absent` without a box), `language`, and `flags`
  (`decode:garbled`, `decode:inverted`, `repair:doubled-glyphs`).

**One coordinate space**: every box is on the displayed page, origin top-left of the CropBox, after `/Rotate`, in
points with the page's `/UserUnit` applied once. A page carries `rotation` (the original's `/Rotate`) and, for
information, `userUnit` when a PDF page's `/UserUnit` is not 1. A box is clipped to the page: text that starts beyond an edge (outside the CropBox, or left of
the MediaBox) keeps all its text, and its box keeps the part the page shows. The draft has no negative coordinate.

**Documents without geometry.** The draft requires every page's size and every block's box. A text-only input or a
spreadsheet (nothing is rendered) and an office drawing the LibreOffice rendering could not box have none, and none
is made up: such a docproc validates against `docproc.flow.schema.json`, the draft with only those requirements
dropped. A PDF always validates against the draft. Whether 1.1 should cover them is on the list for ARÚP
([aiscr-docs-pipeline#17](https://github.com/ARUP-CAS/aiscr-docs-pipeline/issues/17)).
