# Paradata, licences and the output schema

What a run records about itself, the components it lists with their licences, and the schema its output follows.

## Paradata and provenance

Paradata schema 3.0. What a run read and wrote is named by AMČR distribution name and SHA-512, never by a path:

* **Inputs** (`object`): the uploaded file under the name the workflow passes (`original_name`, `--original-name`;
  `original` without one; atrium-project#84, 13 December: no step renames it), and the
  seed, when one was sent, as `atrium/document-json`.
* **Output** (`result`): the docproc as `atr/docproc-json`. When a page needs the ATR, the ATR's docproc is the
  stored one, so this one is `stored: false`, still named by its SHA-512. An office document's rendered PDF is an
  output too, for every office document: `rendered-pdf` (a stand-in name), `stored: false`, because the docproc's
  pages and boxes refer to it (atrium-project#84 decision 5); whether AMČR stores it is AMČR's to settle. It is named
  whether or not this run hands it over (`/reformat`'s `rendered_pdf`, the command line's `--rendered-out`, both only
  when the ATR or page-classification reads it). Its digest names this run's rendering: a rerun lays the pages out
  the same, so the docproc does not change, but the PDF's bytes may differ. The Markdown and the `/describe` report
  are not named.
* **Config**: the settings only, `engine` and on the service `endpoint`; never a file's name or path (decision 1:
  the original is the `original` input, by SHA-512).
* **Parameters**: the engine (`light`), the workflow (`visual`, `textual`); for the visual workflow, the
  smallest picture counted (`graphic_min_side_pt`: 24) and, when a DOCX drawing could not be boxed on the
  rendering, how many (`figures_without_box`); for an office document, the pinned LibreOffice export options
  (`render`); for an XLSX or XLS, the locale LibreOffice displayed its cells in (`spreadsheet_locale`: `cs-CZ`).
  For the visual workflow, the rule that reads a glyph painted twice or more once (`overprint`:
  `min_overlap` 0.5 of the narrower box, `size_ratio` 1.15) and, when it left copies out, how many
  (`overprinted_glyphs`; issue #5); since 2.1.0-beta the rule also names its shadow and letter-pair parts
  (`overprint.shadow`, `overprint.pairs`), and the lines a copy was left out of are counted (`doubled_glyph_lines`).
  When a page without text was found blank (routed `empty`), the render that decided it (`blank_page`:
  `render_dpi`, `ink_level`; D29). For a PDF since 2.1.0-beta (#5, 12-08; 12-09): the picture rule (`pictures`: the
  merge gap, the drawing-sheet frame, the page shares, the smallest side, the text share of a background, since
  12-09 `clipped`, `rule_max_thickness_pt`, `image_max_text_share` and the drawn `frame`'s guards, and since 12-10
  what a repeat is, `repeated`: the same image data and strokes at the same place, the floor of a picture holding
  an image, `min_image_share`, and the gap at which two images join, `image_gap_pt`) and the rule
  for the text of pictures (`figure_text`: the parts a line can belong to, how, and that it is written as the
  figure's `.t0` block); how many pictures the document shows (`spatial_images_num`) and, when not zero, how many
  images were merged into another's picture (`images_merged`), the groups left out as logos, backgrounds, repeats or
  text backgrounds (`figures_dropped_small`, `figures_dropped_background`, `figures_dropped_repeated`,
  `figures_dropped_under_text`), the images left out as their text's background (`images_text_background`), the
  images and strokes their clipping path cut or hid (`images_clipped`, `images_clipped_away`, `strokes_clipped`,
  `strokes_clipped_away`), the images whose clip could not be read (`images_clip_unread`), the drawn frames taken
  (`figure_frames`), and the lines that are part of a picture, all kept, by the part they lie on
  (`figure_text_lines`: `form`, `image`, `drawing`, `sheet`, `frame`), since 12-10 the images of one colour taken as
  fills (`images_one_colour`, the rule `pictures.one_colour_image`); and the lost-letter rule (`lost_letters`:
  `word_share`, `min_words`, and since 12-10 `scope`: the page's words, its running header and footer included,
  and `document_share`, the share of `garbled` text-layer pages at which the whole document goes); since 12-10 the
  rules for the text's structure (`structure`: `captions`, `list_items`, `footnotes`) and, when not zero, how many
  of each the docproc holds (`captions_num`, `list_items_num`, `footnotes_num`). These are rules of the reading, not limits: nothing is cut, and `limits` stays for
  splits.
* **Limits**: the splits the output rests on: `max_line_chars` when lines of a textual input were wrapped.
* **A failed conversion** writes no docproc, and its paradata say `action_status: failed` with the error. On the
  command line a failure after the docproc is written (the rendered PDF, the Markdown) leaves the docproc on disk.

Where it is:

* **The service.** Every `/reformat` response carries `paradata`: the run's RO-Crate `CreateAction`
  (`atrium_rocrate.action_from_paradata`), program `digital-convert`, and so does the parked, deprecated `/describe`.
* **The command line.** `--paradata-dir DIR` writes `YYMMDD-HHmmss-<8 hex digits of the run_uuid>_digital-convert.json`
  ([`atrium_paradata.py`](../../atrium_paradata.py)).
* **The samples.** The paradata of the runs that made the docprocs in `data_samples/docproc/light/` are in
  `data_samples/paradata/` ([data_samples/README.md](../../data_samples/README.md)).
* **The document's job crate** (atrium-project#84 Q23): one file per document with every tool's runs, one block
  per service, which the hub merges into each stored distribution's paradata. `/reformat` takes it as
  `paradata_job` and returns it with its run added ([service/README.md](../../service/README.md)). On the command
  line, a run with `--paradata-dir` adds its record to the job crate `ATRIUM_PARADATA_JOB` names; a run without it
  writes no paradata and joins none. A command line and a service call on the same original and seed are one step,
  so the later replaces the earlier (`ATRIUM_PARADATA_JOB_ON_RERUN`: `replace`, `keep` or `fail`).

Neither the docproc nor the paradata carry a run's history inside the output: no time stamp, no producer id, no
path in the docproc.

**The components a run lists.** Each run lists the components it used, each with its own licence or terms, as
declared in [`para_config.txt`](../../para_config.txt). No licence of an output is computed: the rights in an output
follow the source document, and whoever holds them states them; for the AMČR pilot, AMČR
([Licences and paradata](https://ufal.github.io/atrium-project/ecosystem/licences/)). The components and their
licences are in [licences.md](licences.md). The LibreOffice conversion and rendering are also reported beside the
output (`reader.conversion`, `reader.rendering`).

## The output schema

The output is docproc 1.1, validated against
[schemas/docproc/1.1/docproc.schema.json](../../schemas/docproc/README.md), a verbatim copy of the draft in
ARUP-CAS/aiscr-docs-pipeline#21, a document without page geometry included: it declares the absence
(`bboxPrecision: absent`), as the README there says. digital-convert writes no ATRIUM record; ocr-postprocess builds it from the
docproc.

The record schema and the other shared modules (`atrium_document.py`, `atrium_service.py`, `atrium_openapi.py`,
`atrium_limits.py`, `atrium_vocab.py`, `atrium_rocrate.py`, …) are still vendored from the hub, because the service
contract and the seed check use them. `atrium_assemble.py`, vendored with them, is the pipeline's assemble step for
a mixed PDF, which AMČR's worker imports: it stores this tool's docproc of such a document as `atr/docproc-json`,
`stored: false`, beside the ATR's `docproc-atr` (ARUP-CAS/aiscr-docs-pipeline#13). The `para-drift` workflow keeps them byte-identical, so they are never edited
here; the hub's `scripts/revendor_shared.sh` refreshes them. `doc-schema-v1` stays the frozen, published record
schema; 2.0 is published as `doc-schema-v2` once the pilot has proven it
([tests/test_schema_freeze.py](../../tests/test_schema_freeze.py)).
