# Strategy — [atrium-project#84](https://github.com/ufal/atrium-project/issues/84) (doc-schema-v2): digital-convert's part

> _**Refreshed 2026-12-06 (evening)**: from 2.1.0-beta the engine is light only; Docling, named below, is on `research`._
> _**Refreshed 2026-11-30** (Status — 11-30: the paradata file names, for v2.0.1-beta)._
>
> _**Refreshed 2026-11-29**: Status — 11-29 (the command line aligned with the service once more, #19; the skill branch, #20; in review)._
> _**Refreshed 2026-11-28**: Status — 11-28 (merged and released as `v2.0.0-beta`; the hub's lanes, the chain sample at the tags and `doc-schema-v2` next)._
> _**Refreshed 2026-11-27 (evening)**: Status — 11-27 (evening) (ARÚP's answers on atrium-project#84, comment 7; the PR adjusted)._
> _**Refreshed 2026-11-27**: Status — 11-27 (the non-A options of atrium-project#84 prepared, not pushed)._
> _**Refreshed 2026-11-25**: Status — 11-25 (the v2.0.0-beta release prep)._
> _**Refreshed 2026-11-19**: "Status — 11-19": rounds 7–9 merged, Ronald's answers, the tag after the cluster run._
> _**Refreshed 2026-11-14 (afternoon)**: "Status — round 6 (11-14)": the hub merged, the pins moved, round 6._
> _**Refreshed 2026-11-14**: "Status — PR (11-14)": the PR's checks and round 5's fixes._
> _**Refreshed 2026-11-13**: "Status — round 2" (the code, pushed 11-13 to `doc-schema-v2`) and round 4's notes. The file keeps
> the name `doc-schema-v2.plan.md` (it was `84.plan.md` on 11-12 and 11-13)._
> _**Refreshed 2026-11-12** on ARÚP's output contract of 12 November and atrium-project#84 (motyc, 11-12), at this
> checkout's head `6e49dec` (= `test`). The hub carries the whole change:
> [plan](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md) ·
> [digest](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/digests/84.digest.md) (the docproc schema
> of #84's comment 1) · contract digest.
> This file is the repository's slice only; its 11-11 version (written before the
> issue existed), in which digital-convert wrote the born-digital record, read images and CSV, and kept the
> `ocr_text_layer` refusal — all superseded below._

**Status (2026-12-14)**: 🟡 **ARÚP's answers of 13 December (atrium-project#84), built here (not pushed): `original_name` on `/reformat` and `--original-name`; `scan_page_rotated.pdf` and `scan_page_cropped.pdf` for the open ATR's check; fixtures labelled invented, samples' counts as test results; ClearScan and office documents named untested. The pins move after the hub merges. See DEVLOG 12-14.**

**Status (2026-11-30)**: 🟡 **Prepared for v2.0.1-beta (not pushed): the hub's `atrium_paradata.py` with paradata file names that cannot collide (`<run_id>-<8 hex>_<program>.json`). See "Status — 11-30".**

**Status (2026-11-29)**: 🟡 **After the release, the command line aligned with the service once more on record 2.0 and
paradata 3.0 (atrium-project#84, atrium-project#10): the README's office rule (a page holding only a picture goes to
the ATR); the parity test compares paradata; the TEITOK writer sample re-vendored from nlp-enrich's release. In
review: #19 (`v2-beta-post` → `test`), then #20 (`agent-skill-v2-beta` → `agent-skill`); the `gh-pages` card deployed.
No release in this round (a v2.0.1-beta to be proposed after the merges); `doc-schema-v2` waits for motyc on #84.**

**Status (2026-11-28)**: 🟢 **Released as `v2.0.0-beta` (`27f94a5`, 11-28): #18 squash-merged (`ff556fa`, atrium-project#84's decisions 1, 3, 5, 6) after the re-pin to the hub's `ff0a8ea` (`v1`), with the Docling docprocs from the cluster; the release run is green and the images are certified. Next, in the hub: both E2E lanes on the `2.0.0-beta` images, and `doc-schema-v2`'s tag (motyc is asked on atrium-project#84). #9's points 2 and 5 are settled as released; the comment there is drafted, then the close. See the DEVLOG entry of 11-28.** _(superseded 11-29: the alignment after the release)_

**Status (2026-11-27, evening)**: 🟡 **ARÚP answered atrium-project#84 (comment 7). #18 is adjusted: an office page with no line outside its header and footer that shows a picture goes to the ATR, every office format alike (decision 3); each picture or drawing is a `figure` block with a `bbox` and no `imageRef`, and the `graphics_pages` hand-over goes (decision 6); `rendered-pdf` is named for every office document, `stored: false` (decision 5); no file names in `config` (decision 1). See the DEVLOG entry of 11-27 (evening).** _(superseded 11-28: merged and released)_

**Status (2026-11-27)**: 🟡 **The non-A options of atrium-project#84 prepared (not pushed; ARÚP has not answered): an office page with no running text that shows an object goes to the ATR (decision 3); the pages that show graphics are handed over with the run (`graphics_pages`), `graphics`/`tables` leave the docproc and ask 14 is withdrawn (decisions 4, 6); the rendered PDF is stored when the ATR or page-classification reads it (decision 5). One PR, after the hub's. See the DEVLOG entry of 11-27.** _(superseded 11-27 evening: ARÚP answered)_

**Status (2026-11-25)**: 🟡 **v2.0.0-beta release prep in #17 (`v2-beta-prep` → `test`): office documents never go to the ATR, every page says what it shows (`graphics`, `tables`), `/describe` calls no other tool, the samples are this version's. Tag 26 November after the merge; the route question (pages with graphics to page-classification, the rendered PDF stored or not) is ARÚP's on atrium-project#84. See the DEVLOG entry of 11-25.** _(superseded 11-28: tagged `v2.0.0-beta` on 11-28, after ARÚP's answers)_

**Status (2026-11-19)**: 🟡 **Everything of this repository's part is on `test` (#10–#14), pinned to the hub's
`02cbd01`. Kate's and Ronald's answers are in. Ronald's ask 10 leaves one risk on the ATR's side (a rotated or
cropped mixed document fails until the open variant); nothing to change here. The record-2.0 release
(`v2.0.0-beta`) waits for the release batch (atrium-project#77); doc-schema-v2's tag for the pilot run on the cluster.
See "Status — 11-19".** _(superseded 11-25: the release prep)_

**Status (2026-11-14, afternoon)**: 🟡 **The hub's PR is merged and this repository is pinned to it: drift is green.
Round 6 completes this repository's part where no answer is pending; see "Status — round 6". The release (v2.0.0-beta)
is cut at K4TEL's cadence.** _(superseded 11-19: rounds 7–9 merged, the answers in)_

**Status (2026-11-14)**: 🟡 **[atrium-digital-convert#10](https://github.com/ufal/atrium-digital-convert/pull/10) is open
(`doc-schema-v2` into `test`); see "Status — PR". Drift clears once the hub's PR merges and the pins move; the
record-major check clears at this tool's next release, which raises its major version.** _(superseded 11-14 afternoon)_

**Status (2026-11-13)**: 🟡 **Implemented, pushed 11-13 to `doc-schema-v2`; see "Status — round 2". Deferred items are listed there.** _(superseded 11-14: the PR is open)_

**Status (2026-11-12)**: 📋 **Planned, plans only. digital-convert becomes a docproc producer: it runs first on every
PDF and office file, gives a verdict for every page, never refuses a document and never decides from a sample; a
page it cannot use is `needs_atr` (D20, H4, H12). It no longer writes the record: ocr-postprocess builds it from
docproc. Its docproc is the stored one when no page needs ATR (H14). Code starts after Kate's and Ronald's answers
on the two-level contract (16–20 November) and Ronald's additive schema changes (ask 13).**

**Status (2026-11-11)**: 📋 Planned: the born-digital record writer on every input, with decode markers.
_(superseded 11-12)_

## What it writes

**In the pipeline: `atr/docproc-json`** (ARÚP's schema, #84 comment 1, with the additive changes of Ronald's ask 13).
The record is ocr-postprocess's; the Markdown view stays a development output (contract §4).

| docproc part                                                                               | Written here                                                                                                                    | Note                                                                                                              |
|--------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------|
| `version`, `sourceFormat`, `documentLanguage`                                              | yes                                                                                                                             | `sourceFormat` gains ODT and spreadsheets (ask 13); the producer is named in the paradata, not in `pipeline`      |
| `metadata.routing.pages[]`                                                                 | one entry for **every** page: the text-layer verdict (`digital`, `garbled`, `ocr`, `none`, `blank`), `needs_atr` and its reason | today's `pages[].text_layer`, `needs_ocr`, `needs_ocr_reason` move here (D27); an empty page routed `empty` (D29) |
| `pages[]`                                                                                  | `pageNumber`, `width`, `height` (pt), UserUnit factor; no entry for an empty page                                               | one coordinate space: CropBox origin, after `/Rotate`, 1/72 inch × UserUnit (D28)                                 |
| `blocks[]`                                                                                 | paragraph-level blocks with `id`, `type`, `bbox`, `readingOrder`, `confidence` 1.0; tables with `cellGrid`                      | from today's lines, groups and tables                                                                             |
| `blocks[].lines[]`                                                                         | each line's text, box and box precision (`measured`)                                                                            | optional in the schema (ask 13); these are the exact lines H6 keeps                                               |
| line flag                                                                                  | the decode verdict (`Garbage`, `Inverted`) as a flag scoring may read                                                           | rule 2; never in `categ`                                                                                          |
| `imageRef`, `imageData`, `pipeline`, `processedAt`, `sourceFile`, `sourceHash`, `warnings` | not stored                                                                                                                      | asks 3, 12; the original by SHA-512 in the paradata                                                               |

**No longer written:** the record (`source`, `pages`, `content`, `lines`, `tables`), `categ`, `quality_score`,
`lang`, `quality_band`, `source.sha256`, the licence detail.

## Tasks (next rounds)

1. **A docproc writer** (D20). From the internal `DigitalDocument` (`api_util/digital_ir.py`): pages, paragraph
   blocks with their lines, tables as `cellGrid`, reading order; validated against the shared docproc schema once
   it is in aiscr-docs-pipeline (D30). `POST /reformat` (`service/api.py:668`) returns docproc; the record writer
   (`api_util/digital_to_json.py`, `normalize()`) and `json_to_md.render_record()` (498) remain for development
   output only. Line numbering from 1 (`renumber_lines()`, `digital_ir.py:327`).
2. **A verdict for every page, no refusal** (H12, D27). `_refuse_ocr_layer()` (`digital_to_json.py:909`, called at
   952; 422 `ocr_text_layer`, threshold `OCR_LAYER_DOCUMENT_SHARE` 0.5, `tool_limits.py:58-63`) goes: an earlier OCR
   layer makes its pages `needs_atr`, and the document goes through the ATR whole (H4). A page that cannot be
   opened or decoded is `needs_atr`, not an error. `needs_ocr`/`needs_ocr_reason` (written at 569-647, 1009) become
   `needs_atr` and its reason in routing. Limits that are not about content stay refusals (`MAX_PAGES`, 879-887;
   the upload size): the whole job fails (D13). _(11-13, #9 point 3: a page whose words lose letters is not
   `needs_atr`; that is scoring's question. Done in round 4.)_
3. **No decision from a sample** (H12). `PDF_OBJECT_CAP` (`tool_limits.py:114`; `text_formats.py:2762-2850`) stops
   counting a page's objects at 20,000 and notes `pdf_objects_capped`; the text is read in full, but the page's
   verdict (invisible text, images, mirrored and rotated runs) then rests on the first objects only. Either count all
   objects for the verdict, or make a capped page `needs_atr`. Likewise `ODF_REPEAT_CAP` (`sheet_repeat_capped`,
   vendored from ocr-postprocess): a capped sheet fails or is read whole, never trimmed.
4. **The decode flag** (rule 2). `classify_line()` (`digital_to_json.py:457`) and `decode_sanity()` (408) keep
   their logic; their verdict becomes the docproc line flag. The page mean and the bands go; scoring is
   ocr-postprocess's (rule 3).
5. **One coordinate space** (D28). No UserUnit, CropBox or `/Rotate` handling exists in `api_util/digital_pdf.py`
   today (pdfplumber boxes, top-left, 495-511): add it, and record the UserUnit factor on the page. Docling's boxes
   go through the same conversion (`top_left()`).
6. **Inputs** (H12, H13). Every PDF and office file (`KINDS`, `digital_to_json.py:312`: PDF, DOCX, ODT, ODS, XLSX,
   RTF, DOC, XLS; `sniff()`, 709). Images skip digital-convert (H13): the 11-11 task "add images" is withdrawn. CSV,
   TSV and TXT are not named by the contract: the hub's Q9. _(11-13, #9 point 4: they skip the visual steps and go
   straight to scoring; who reads them into the record is still Q9.)_ _(11-14: digital-convert extracts TXT, CSV,
   TSV and JSON as they are, the textual workflow with the spreadsheets; [`9.plan.md`](9.plan.md).)_
7. **SHA-512** (#84 §4): `sha256_file()` (`digital_ir.py:148`) leaves the output; the original is named in the
   paradata by its SHA-512 (`sha512_file()`, 152); `verify_seed_digest()` (`digital_to_json.py:833`) stays.
8. **No licence, no run data** (D1, D2): `license_detail_for()` (`digital_to_json.py:1167`, calls at 1184, 1217)
   goes; nothing of the run in docproc.
9. **`/describe` has no role** (H11). It stays a people's endpoint (`service/api.py:737`); its stage calls
   (`service/stages.py`, `PAGE_CLASSIFICATION_URL`/`OCR_POSTPROCESS_URL` 71-72) are out of the pipeline. Parked:
   not extended.
10. **Office files rendered for page geometry** (#9 point 5, 11-13): DOCX and the other office files are rendered,
    so their pages and lines get boxes in pt as a PDF's do; only the pages that need the ATR go to page-classification
    and the ATR, not every page with an embedded image. Ask 13's "flow document without a page size" then concerns
    the text-only inputs alone. Detail: [`9.plan.md`](9.plan.md). _(11-14: implemented, native text placed on the
    rendered pages; the rendered PDF named `stored: false`.)_ _(11-27: decision 4 —
    page-classification also reads the pages with `figure` blocks; decision 5 — the rendered PDF named for
    every office document, not stored; released 11-28 in v2.0.0-beta.)_

## Paradata (H14; #84 §4)

One action per run:

- **Its docproc is stored** (no page needs ATR): in `paradata/atr/docproc-json`; object = the original
  (distribution name, SHA-512); result = `atr/docproc-json` (SHA-512).
- **A page needs ATR** (its docproc is not stored): in `paradata/atrium/document-json`; result = its docproc by
  SHA-512, **marked not stored** (D23). The record builder names the same SHA-512 as an input of the merge.
- **Parameters:** the engine (light or Docling) and what shaped the verdicts. **Limits:** `split` only (no sampling,
  H12). **Components** (`para_config.txt`), facts with their terms: LibreOffice (MPL-2.0), pdfplumber (MIT), pypdfium2,
  Docling (MIT; its model weights with their own terms), flexiconv (MIT), and the rest as listed; never merged.

## Status — round 2 (11-13)

Local branch from `test`, on the re-vendored shared modules (record 2.0, paradata 3.0,
`ContentLimitError`); delivered as an archive with the commands to run; pushed 11-13 (below). Nothing posted.

- **Task 1, docproc:** `api_util/docproc_writer.py` writes docproc 1.1 and validates it against
  `schemas/docproc/document.atrium-proposal.schema.json`. That file is #84 comment 1's schema
  (`document.actual.schema.json`, kept verbatim) with asks 3 and 13 applied by `tools/docproc_proposal.py`; a test
  pins that the two differ by those asks only. `/reformat` returns docproc; the CLI writes it (`--docproc-out`). The
  Markdown and `/describe` read a development dict, not a record.
- **Task 2:** no refusal (`ocr_text_layer`, `OCR_LAYER_DOCUMENT_SHARE` gone): such pages are `needsAtr` with a
  reason; `metadata.routing.pages[]` lists every page (`text-layer`, `atr`, `empty`).
- **Task 3, in part:** `ODF_REPEAT_CAP` raises. **Open:** `PDF_OBJECT_CAP` still judges a page with over 20,000
  objects on its first ones (`sampled`). _(gone 11-14, round 6)_
- **Task 4:** the decode verdict is a line flag (`Garbage`, `Inverted`); no bands.
- **Task 5, deferred:** UserUnit, CropBox, `/Rotate` (ask 10, D28). _(done 11-16, round 7)_
- **Tasks 6–8:** images get `415 unsupported_media_type` (H13); CSV and TXT unchanged (Q9); SHA-512 only; no licence
  and no run data in docproc.
- **Task 9:** `/describe` parked; its call to `/score_record` no longer has a record to send (noted, not fixed).
- **Paradata (H14):** `object`: `original` and the seed; `result`: `atr/docproc-json`, `stored: false` when a page
  needs the ATR.
- **Tests:** 959 passed.
- **Pushed** to `doc-schema-v2` (11-13) without `api_util/docproc_writer.py`, `schemas/docproc/`,
  `tools/docproc_proposal.py` and `tests/test_docproc_writer.py` (a conversion failed without the writer). Round 4
  adds them, declares the writer in `.github/production-image.json` and re-vendors the addendum's shared files.
- **[#9](https://github.com/ufal/atrium-digital-convert/issues/9) points 1–3 (round 4):** a page whose words lose
  letters to unmapped glyphs is no longer routed to the ATR, and `ROUTE_DAMAGED_WORD_SHARE` goes with that route;
  `/describe` still counts the damaged words but routes nothing on them; the README's `garbled` means a layer that
  does not decode. The suite passes (959). Points 4 and 5: [`9.plan.md`](9.plan.md).
- **Q15 (hub, 11-13):** Kate's reply on atrium-project#84 has the stored docproc written by the ATR. Until that is
  answered, `stored` stays as H14 says (`true` when no page needs the ATR).

## Status — PR (11-14)

[atrium-digital-convert#10](https://github.com/ufal/atrium-digital-convert/pull/10), head `fd5951d`. Failing checks:
check-drift (canonical), because the callers read the hub at `v1` (`4435ffb`) while the copies are v2; api-contract,
because the record schema went from 1.0 to 2.0 without a major version; check-drift (vendored):
`tests/test_vendored_teitok_parity.py` named nlp-enrich `ba81709` (flexiconv v0.3.11) while `requirements_flexiconv.txt`
pins v0.3.12; api-contract also reports `document_json` gone from `/describe` and `/reformat`. The causes across all
seven PRs:
[hub plan of #84](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md),
"Status — PRs".

Round 5 (not pushed):

- `atrium_rocrate.py` and `tests/test_atrium_rocrate.py` re-vendored: a crate root that asserts no licence names
  `#no-licence-asserted` again (RO-Crate 1.2 requires a root licence; atrium-project#6, motyc 11-12). The hub's PR
  failed its RO-Crate check without it.
- the TEITOK pin names nlp-enrich `c9e94ee` (2026-11-10, flexiconv v0.3.12): all 11 copies match it, and the pin test
  passes against a checkout at that commit.
- `digests/9.digest.md`, left out of the push, added back.

The suite passes: 961. After the hub's PR merges, `v1` moves to its merge commit and
`scripts/pin_hub_reusables.py --sha` pins this repository's callers to it: drift clears. The record-major check stays
red until the release, which raises the major version in `para_config.txt` (`v1.4.7-beta` now), `CITATION.cff` and
`service/openapi.json`'s `info.version`.

## Status — round 6 (11-14)

The hub's PR (atrium-project#86) merged; `v1` moved to it and K4TEL pinned this repository's callers: drift green. Round
6 (local, delivered as an archive):

- `atrium_document.py`, its schema and `tests/test_document_originators.py` re-vendored: rows may carry
  `lines[].unit: "block"` (rule 5, written by ocr-postprocess only), and `quality_summary.lines` counts them as
  `block_units`. `v2.0.0-beta` as the unreleased version: `para_config.txt`, `CITATION.cff`, `service/openapi.json`
  (re-exported) and a CONTRIBUTING.md row marked Unreleased; api-contract passes with it.
- No object sampling (#84: "never samples"): `text_formats.py` re-vendored from ocr-postprocess, which judges a PDF page
  on all its objects; `PDF_OBJECT_CAP` gone from `tool_limits.py`, `.env.example` and the service README;
  `api_util/pdf_coverage.py`'s `IMAGE_CAP` gone.
- The reader pin (`tests/test_vendored_reader_parity.py`) carries the new digest; its `ADOPTED["commit"]` is set to
  ocr-postprocess's merge commit of #11 on `test` once it exists (a squash merge drops the branch commits).
- The hub's born-digital E2E lane now runs this image's `--docproc-out` and `/reformat` and builds the record with
  ocr-postprocess (atrium-project task 7).

The suite passes: 962. Next: the hub's second PR for #84 (the E2E lanes, rule 5's mark), then `v1` and the pins again;
then this PR. Hub:
[plan of #84](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md),
"Status — round 6".

## Status — round 7 (11-16)

Task 5 (D28) is done at write time (`digital_ir.PageFrame`, `userUnit`), checked against pdfium's rendering; the
Docling engine's own boxes for text no light line holds stay unchecked on offset pages. Blank PDF pages are `blank`
and routed `empty` (D29). The proposal adds asks 5 (`forced`, `forced_reason`) and 10 (`pixelRatio`). Ronald's ask 10
is still open for the ATR's side. Hub: "Status — round 7".

## Status — the meeting's follow-ups (11-16 night)

atrium-project#84 round 8 (comment 3's update): `forms` gone, decode verdicts apart, one line key, the services' JSON in the record's names. Paradata per distribution waits for the next meeting (Q23). Not pushed.

- **Decode verdicts apart (D18 rules 2 and 3).** docproc line flags `decode:garbled`/`decode:inverted` (the shared `decode-verdict` scheme); the development dict's `decode_score` (was `quality_score`), no band: `BAND_CLEAR_AT`/`BAND_NOISY_AT` gone; IR `DigitalLine.decode`/`decode_score`, `DigitalPage.decode_score`. `/describe`: `quality` is ocr-postprocess's only, `decode` the converter's check. `tools/stage_stub.py` scores every line, as ocr-postprocess does.
- **The record's names.** `/describe`: `needs_atr`, `needs_atr_reason`, `needs_atr_pages`, `classify_pages=needs_atr` (`needs_ocr` accepted, deprecated); `service/stages.py` reads page-classification's `page_index` and ocr-postprocess's `categ`, and the older names.
- **Kept:** `QUALITY_GARBAGE_BELOW` and `GARBAGE_MIN_HITS` (the SHA-pinned `text_formats.py` cites them); the IR's and the development dict's `needs_ocr` (internal).
- Re-vendored shared modules; `service/openapi.json` and the docproc proposal regenerated; README, how-it-works, reference pages, CONTRIBUTING.
- **Checked:** 1028 passed (not slow); the hub's local chain (garbled PDF flagged `decode:garbled`).
- **Next:** the hub's PR first; then this repository's, with the pins moved to it.

## Status — 11-19: the answers and what they leave

- **On `test`:** rounds 7 and 8 (#12, #13), #9's inputs (#11) and every cell of a sheet (#14); `main` = `test`.
- **Ronald's answers (11-17,** [hub digest](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/digests/84.digest.md#-2026-11-19--ronalds-answers-the-open-atrs-draft-the-storage-contract)**):**
  - ask 4: every page in routing, empty pages included: as written here (D29);
  - ask 5: the current ATR service forces only whole documents; per-page `forced`/`forced_reason` comes with the open
    variant. Until then `needs_atr` sends the whole document through recognition and ocr-postprocess keeps this
    converter's lines on the text pages (D21);
  - ask 6: page categories are not sent to the ATR (D33 resolved); nothing here sent them;
  - ask 10: the displayed page, in pt, as this converter measures it (`digital_ir.PageFrame`, `userUnit`); the
    ATR's text-layer fast path still uses the MediaBox without `/Rotate` or `UserUnit`, fixed in the open variant and
    checked in aiscr-docs-pipeline#20. A mixed document with a rotated or cropped text page fails the merge in
    ocr-postprocess (`coordinate_mismatch`) until then: fail-fast, a pilot risk (hub Q25);
  - ask 13: `lines[]` with derived positions first; this converter's measured lines stay valid.
- **The open ATR's draft** (aiscr-atr PR #5) names fields this converter writes differently (`bboxPrecision`,
  `pixelRatio`, `footer`); aligned on aiscr-docs-pipeline#17 first (hub Q24).
- **aiscr-docs-pipeline#5** (this step) still describes ALTO, `needs_ocr` and `/convert`, before #12's route: a
  question for the meeting, not posted.
- **The tag:** AMČR's storage contract (11-19) releases record 2.0 after the pilot run on the cluster (2/2027).

## Status — 11-30: paradata file names (v2.0.1-beta)

- `atrium_paradata.py`: byte-identical to the hub's canonical module with `ParadataLogger.file_stem`; two runs of
  the converter in one second wrote one paradata file before. `docs/reference/paradata.md` names the pattern. The
  hub-ref pin moves after the hub's PR merges.

## Status — 12-17: docproc 1.1 at `7ce06fc`, the round `test-schema-adapt`

- **aiscr-docs-pipeline#21 (motyc, 12-17):** missing geometry is declared, not profiled. Built: the vendored draft at
  `7ce06fc` (its digest pinned in `tests/test_docproc_writer.py`); a block without a box writes
  `bboxPrecision: absent` (text and table blocks of the textual workflow, an office drawing the rendering could not
  box, a figure's text without boxes); every docproc validates against the draft (`docproc_writer.validate`), so
  `FLOW_SCHEMA`, `schema_of`, `has_geometry`, `schemas/docproc/1.1/docproc.flow.schema.json` and
  `tools/docproc_flow.py` are gone (`git rm`); `service/openapi.json` re-exported for the `/reformat` description.
- **Re-vendored:** `atrium_assemble.py` and `tests/test_atrium_assemble.py` (aiscr-docs-pipeline#13), with the
  `ruff.toml` lines; the pins move after the hub's merge.
- **Run 7678818:** its geometry faults (on `6d40b70`) are #50's; positions on large plan sheets for
  aiscr-docs-pipeline#20 are measured in the cluster helper's session.
- **Checked:** 1118 passed, 18 skipped (the ceiling); the lane's ten born-digital cases hold against `7ce06fc`.

## Depends on

_(11-19: Kate's answer (11-12) and Ronald's (11-17) are given; asks 3, 4, 10 and 13 accepted, ask 5 for the open
variant only. Still open: the open ATR's schema (hub Q24), Q9's remainder and Q10.)_

- Kate's answer on #84 (16 November) and Ronald's on aiscr-docs-pipeline#17: D20, D24; asks 3 (run data out),
  4 (routing of every page), 5 (forced pages echoed), 10 (coordinates), 13 (optional `lines[]`, the verdict,
  `needs_atr`, `sourceFormat`, the `pipeline` pattern).
- Hub tasks 2 (no licence), 3 (`file_entity` with SHA-512 and the not-stored mark), 4 (`atrium_limits`), 7 (docproc
  fixtures; `e2e-digital-smoke.yml`); re-vendoring.
- ocr-postprocess's slice: the record builder reads this docproc and keeps its exact lines (H6).
- Hub questions Q9 (CSV/TXT) and Q10 (the unstored docproc of a mixed document).

## Superseded in this repository's logs

Marked in place in open issues' files (` _(superseded 11-12: …)_`); closed issues' files are not edited.

- This file's 11-11 version (replaced): the record writer on every input, images and CSV/TXT as inputs, the
  `ocr_text_layer` refusal kept, `lines[].decode` in the record, `pages[].origin`, `group_id`/`style` in the record.
- `plans/5.plan.md`, `digests/5.digest.md` (11-12 section): the 29 lost-letter pages flagged "in the record" → in
  docproc's routing (D27); the `ocr_text_layer` refusal → pages `needs_atr` (H12); the sample outputs in
  `data_samples/` → replaced (atrium-project#16, 11-12).
- `plans/8.plan.md`, `digests/8.digest.md`: parked (atrium-project#83), unchanged.

## Not in scope

- `/describe` in the pipeline (H11); the decision models of #8 (parked).
- The route and the ATR (the pipeline's and ARÚP's); page classification (beside the ATR, on the forced and `figure` pages,
  decision 4).
- Chunking and page rendering (the cluster side, D3, H1); `forms` (D19); full-text translation.
