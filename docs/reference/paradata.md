# Paradata, licences and the output schema

What a run records about itself, the components it lists with their licences, and the schema its output follows.

## Paradata and provenance

Paradata schema 3.0. What a run read and wrote is named by AMČR distribution name and SHA-512, never by a path:

* **Inputs** (`object`): the uploaded file as `original` (AMČR's name for that distribution is still open), and the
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
  (`overprinted_glyphs`; issue #5). When a page without text was found blank (routed `empty`), the render that
  decided it (`blank_page`: `render_dpi`, `ink_level`; D29).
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

Neither the docproc nor the paradata carry a run's history inside the output: no time stamp, no producer id, no
path in the docproc.

**The components a run lists.** Each run lists the components it used, each with its own licence or terms, as
declared in [`para_config.txt`](../../para_config.txt). No licence of an output is computed: the rights in an output
follow the source document, and whoever holds them states them; for the AMČR pilot, AMČR
([Licences and paradata](https://ufal.github.io/atrium-project/ecosystem/licences/)). The components and their
licences are in [licences.md](licences.md). The LibreOffice conversion and rendering are also reported beside the
output (`reader.conversion`, `reader.rendering`).

## The output schema

The output is docproc, validated against
[schemas/docproc/document.atrium-proposal.schema.json](../../schemas/docproc/README.md): the ATR's schema with the
changes the README there lists. digital-convert writes no ATRIUM record; ocr-postprocess builds it from the
docproc.

The record schema and the other shared modules (`atrium_document.py`, `atrium_service.py`, `atrium_openapi.py`,
`atrium_limits.py`, `atrium_vocab.py`, `atrium_rocrate.py`, …) are still vendored from the hub, because the service
contract and the seed check use them. The `para-drift` workflow keeps them byte-identical, so they are never edited
here; the hub's `scripts/revendor_shared.sh` refreshes them. `doc-schema-v1` stays the frozen, published record
schema; 2.0 is published as `doc-schema-v2` once the pilot has proven it
([tests/test_schema_freeze.py](../../tests/test_schema_freeze.py)).
