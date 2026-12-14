# Parked features

One feature of digital-convert is parked during the AMČR pilot: the per-page assessment (`POST /describe` and
`--describe`). It is kept, tested and described here, but it is not part of the pipeline, and it is deprecated in
2.1.0-beta: it is removed at the next major version and continues on the `research` branch. What the pipeline runs is
in the [README](../../README.md) and [usage](../usage.md). The offline document-type and decision-model tools are on
the [`research` branch](https://github.com/ufal/atrium-digital-convert/tree/research) since 2.1.0-beta.

## The per-page assessment: `/describe` and `--describe`

Parked during the AMČR pilot: not part of the pipeline. Deprecated in 2.1.0-beta (its OpenAPI operation says
`deprecated: true`); the service still answers `POST /describe` until the next major version.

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
ocr-postprocess's answers (`tools/samples_report.py`, on the `research` branch, re-applies them to the runs of
[the samples](../evaluation/amcr-samples.md)): a page type sends a page without a usable text layer to `htr`
(handwritten only), `ocr` (printed, typed or tabular) or `none` (graphical only); a decoding page goes to `ocr` when
the quality model calls more than half of its prose lines `Trash` (at least 5 of them); and a decoding page whose only
text is its running header or footer goes where a text-bearing page type (`DRAW_L`, `PHOTO_L`, `TEXT_*`, `LINE_*`)
sends it. Categories are read through the page-category facets of `atrium_vocab.COLLECTIONS`, so a category added to
the registry is routed without a code change.

In the pipeline no route is taken from this report: digital-convert's docproc routes the pages that need the ATR
(`atr`, with a reason), and the pipeline's own steps classify the pages and score the lines.
