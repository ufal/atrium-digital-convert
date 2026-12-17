# 📓 atrium-digital-convert — agent_dev_logs/DEVLOG.md (timeline index)
> _**Since 2026-10-01 this is `ufal/atrium-digital-convert`, the born-digital stage** (file → `atrium_document`
> record; `POST /reformat`, `POST /describe`). The repository started as `atrium-llm-enrich`; its keyword/LLM stage
> moved to atrium-keyword-extract (#1, closed 2026-10-07). Open issues: **#5** (Dana's 15 AMČR PDFs; the samples synthetic since #15, 11-19; motyc 11-10: OK to close after the meeting) and **#8** (a document type per page from AMČR's `dokument_typ`, opened 2026-11-06; a sub-issue of atrium-project#83; parked during the pilot phase since 2026-11-11) and **#9** (inputs and the first-pass page check, opened 2026-11-12; done on `test` with #10–#12 and #14, answered 11-19; points 2 and 5 settled by atrium-project#84's answers and released in v2.0.0-beta; the decisions comment, then the close: `digests/9.digest.md`). This repository's part of doc-schema-v2 (atrium-project#84, opened 2026-11-12): `plans/doc-schema-v2.plan.md` — a docproc producer from 12 November. **#4** (PDF/DOCX
> inputs, W1–W6) is closed; #1 and #2 closed on 2026-10-07, #3 and #6 on 2026-10-15 (the pairs of #2, #3, #4 and #6 removed 2026-11-19; #1's stays, cited by README.md, CONTRIBUTING.md and production-image.json). Entries up to
> 2026-09-30 use the old llm-enrich numbers.
> Releases: **v1.0.0-beta** (2026-10-01, the transitional llm-enrich snapshot) · **v1.1.0-beta** and
> **v1.1.1-beta** (2026-10-05, `fe494cd`) · **v1.1.2-beta** (2026-10-15, `8358f90`: #5's R, R2 and R3, #6's
> escaping) · **v1.2.0-beta** (#5's G, F, H) to **v1.2.2-beta** (images certified, atrium-project#81) ·
> **v1.3.0-beta** (2026-10-26, the CLI gives what the service gives) · **v1.4.0-beta** to **v1.4.2-beta** (10-29 to
> 11-03) · **Starting set of the pilot phase: v1.4.4-beta** (`fac54b1`, 2026-11-04; immutable, with `images.json`; atrium-project#77);
> **v1.4.5-beta** (11-06, the Galaxy entry point) · **v1.4.7-beta** (11-08, atrium-project#10's fixes) · **v2.0.0-beta** (2026-11-28, `27f94a5`: record 2.0,
> docproc, atrium-project#84's decisions; immutable, with `images.json`); v1.4.3-beta and v1.4.6-beta were
> tagged, not released; then **v2.0.1-beta** (12-02) and **v2.0.2-beta** (12-04). `test` = `main` = `ed89a87`: the
> research split (#28, #29), unreleased until 2.1.0-beta, and a merge of an older history; `research` holds the
> experiments and takes the files `test` updated by name at each tag release. Hub workflows pinned to `0ba471d` (`v1`).
> Latest entry: 2026-12-10, second round (#5: Dana's open points and the 15-PDF residues; the cluster job; not pushed)._
>
> _The header below is the llm-enrich timeline's, kept as it was on 2026-09-26:_

## (historical header)
> _LLM-driven enrichment of archaeological documents (local multi-GPU + remote-as-a-service). 6 open
> issues (#10, #11, #13, #18, #24, #25); #8 closed. AMČR baseline (atrium-project#67, 2026-09-26): #10 finish ·
> #13, #18 close · #11 defer · #24, #25 stop. `test` = `79b857d` (2026-09-26) · **v0.7.0**
> (2026-09-16, `f7b0ecf`). Everything since — the 2026-09-24 round-4 fixes, the 2026-09-25 #18 converter and the
> 2026-09-26 freeze files — is on `test`, not yet released._
> _Per-issue detail: `digests/{id}.digest.md` · `plans/{id}.plan.md` · `issues/` exports
> (source of truth). Cross-repo/hub history (DU benchmark hub#22, this repo's spin-out from
> hub#24) lives in `ufal/atrium-project/agent_dev_logs/DEVLOG.md` (deduplicated out of this file).
> Note: this repo's own **#24 "Application of olmOCR"** (opened 09-03) is a different,
> coincidentally-numbered issue — not the hub spin-out issue of the same number._

## 2026-07-12
- **#8 LLM applications to data — initialization of repository** — Opened by K4TEL as the repo-side
  continuation of hub [ufal/atrium-project#24](https://github.com/ufal/atrium-project/issues/24):
  spin the LLM-only subtasks out of the NameTag3/UDPipe-entangled `atrium-nlp-enrich` into a focused
  sibling repo. Engine copied byte-identical; the actual new work is `openrouter_client.py`,
  `ollama_client.py`, `api_util/xml_to_md.py`, and the torch-free `llm_client_shared.py`.
- **#8 (repo)** — **Document-Understanding scripts** landed (`f2ec956`): `eval_metrics.py` (CER/WER,
  normalized edit distance, entity F1, optional TEDS) and `sample_stratify.py` (quality-stratified
  80/10/10 page sampling) — the hub **#22** benchmark primitives. Licenses test `tests/test_para_licenses.py`
  (`83d7480`), GHA version bumps, dependabot merges (transformers ≥4.57.6, pydantic 2.13.4). Issue #8
  logs + digest/plan added and renamed from the `24.*` hub pair (`1b94264`, `c259453`). Suite at **83
  `def test_`** across 5 files; ruff clean.

## 2026-07-13 → 2026-07-15
- **#8 (repo)** — Test infrastructure hardened: test reqs + formatting (`3779460`); fixtures and tests
  imported from `nlp-enrich` with the `pandas` dependency (`2a09efe`, `43259a4`) — the suite grows well
  past the 83 baseline; `pytest` requirement bumped `>=8.0 → >=9.1.1` (PR #9, `fde9334`); version bump
  (`2540ad9`).

## 2026-07-16
- **#8 / hub #22 (repo)** — DU next steps and test-coverage/reqs updates (`9267382`, `dd90b13`); issue
  logs refreshed (`19e6a03`).

## 2026-07-17
- **#10 PDF and DOCX inputs handling for DU** — Opened by K4TEL: process input PDFs of three kinds
  (curves-instead-of-letters / scanned images / digital-born-with-text), add DOCX as an alternative
  input, and consider DOCX/HTML as intermediate formats on the PDF→LLM path.
- **#11 Decide on inputs of LLMs based on benchmarks existing for DU** — Opened by K4TEL (`question`,
  `development`): a format × detail-level matrix (PDF / InDesign XML / HTML+CSS / DOCX / Page-ALTO XML
  / MD / TXT); find the format used in DU benchmarks toward a FAIR standard; consider
  `ufal/atrium-page-classification` and **Grobid** for PDF processing.
- **#8 (repo)** — Large-model-on-CPU run notes updated (`90a8762`).

## 2026-07-19 → 2026-07-20
- **#10** — **Research pass** (survey + routing, no code): three PDF classes collapse to two paths via
  a cheap `pdffonts`/PyMuPDF font+char+image census (digital-born → extract; curves+scans → render+OCR),
  with a decode-sanity guard for the garbled-diacritics (no-`/ToUnicode`) case. Permissive-first tool
  survey; recommendation to reuse the repo's **Markdown** (doc-level) or **TEITOK** (line-level) targets,
  not a new format. Digest+plan added (`5ee844f`). **Blocker** noted: flexiconv's license is undeclared
  upstream (`para_config.txt:32-33`). (Resolved since: flexiconv is GPL-3.0, recorded in `para_config.txt` as a
  conditional component; see the TEITOK / flexiconv entry below.)
- **#11** — Deep-research report (Gemini) on agentic, roadmap-driven FAIR document navigation added as
  `digests/11.digest.md` (`59f0ddb`, `f88b216`); issue logs refreshed (`752ac64`).

## 2026-07-21
- **#10** — K4TEL added two comments steering the issue to implementation: use PDF-to-MD / DOCX-to-MD
  tools and record **page borders + as many visual layout cues as possible as HTML comments inside the
  Markdown**, and made "the list of all possible visual layout pieces" — an **exhaustive taxonomy** of
  cues with their exact MD/HTML encodings (`<!-- PAGE_BREAK -->`, `<!-- BBOX -->`, `<!-- FONT -->`,
  `<!-- HEADER_START -->`, `~~strike~~`, footnotes, tables, `<!-- WATERMARK -->`, …).

## 2026-07-22

* **#10** — **First implementation landed** (`3e7a909`): a visually-rich Markdown converter for **DOCX + digital-born PDF**.
* New `api_util/` modules introduced: `layout_md.py` (dependency-free cue vocabulary + `CUE_SCHEMA`), `docx_to_md.py`,
`pdf_to_md.py`, and `doc_to_visual_md.py`.
* Pipeline creates a `.md` in `INPUT_DIR`, which is consumed unchanged by `run_document_level()` — HTML-comment cues
pass through as inert text.
* The scanned/curve-only **OCR path stays deferred** (pages flagged `NEEDS_OCR`; tool choice benchmark-gated under hub #22).

## 2026-07-23

* **#10** — Implementation updated on the `test` branch: unified schema via `api_util/xml_to_md.py --format layout`
now emits identical cues for TEITOK/ALTO based on coordinate sets.
* The opt-in OCR path is enabled via `--ocr`, resolving pages with `pypdfium2` and transcribing with Tesseract `ces`,
tagged explicitly with `<!-- OCR: engine=tesseract, lang=ces -->`.
* Pipeline integration auto-converts `.pdf`/`.docx` files dropped into `INPUT_DIR` via openrouter/ollama clients,
fetching citations natively via the `page` field.
* **#11** — Decision drafted: the ingestion diet is annotated Markdown, utilizing HTML comments as low-token positional
hints, bypassing HTML and keeping TEITOK as the spatial truth.
* Slated a bake-off through the #22 harness with Docling/Marker for robust table processing and token cost analyses.
* **#13 The intermediate steps - data format to use** — Opened by K4TEL to solidify intermediate candidates: MD with
HTML for forms/tables as LLM input, TEITOK.XML for correct layout, and JSON for search and metadata storage.
* Drafted a systemic approach allocating separate authority for each plane: Reading (Annotated Markdown),
Layout/preservation (TEITOK.XML), and Search/knowledge (`AtriumDocument` JSON).

## 2026-07-24

* **#13** — Opus 5 ultracode refinements proposed preventing the pipeline from being forced into full monolithic
runs by relying entirely on a deterministic merger.
* Transient images and thumbnail paths were entirely dropped from references to restrict linkages solely to persistent
items like original inputs or output artifacts.
* Proposed a dedicated stateless pure function service called `atrium-aggregate` to assemble the `AtriumDocument` via `POST /aggregate`.

## 2026-07-25

* **#10** — Concluded that MD equipped with visual info inside comments supplies LLM input, whereas JSON defines
the overarching document schema per Issue #13, and TEITOK.XML acts as the visually accurate record alongside NLP enrichment capabilities.
* **#13** — Adopted the paradata-pair model where every tool receives a document JSON, modifies its owned blocks,
and emits an updated JSON byte-identical to untouched parameters.
* `atrium_document.py` and `atrium_document.schema.json` defined as hub-canonical shared files within the ecosystem.
* `alto-postprocess` refined internally to remove redundant langID values and coordinate closely with the `atrium_document`
draft added initially to `atrium-project` and `llm-enrich` (commit `4175b06`).

## 2026-07-26

* **#13** — `AtriumDocument` ecosystem integration expanded: the JSON schema draft landed on `atrium-nlp-enrich`,
`atrium-page-classification`, and `atrium-translator`.
* `para-drift` GHA check added to the `atrium-project` hub.
* Component beta releases shipped: `atrium-alto-postprocess` (v1.3.0-beta), `atrium-page-classification`
(v1.7.0-beta), `atrium-nlp-enrich` (v0.18.0), and `atrium-translator` (v0.10.0).
* `atrium-llm-enrich` integrated the schema at the API and `llm_run` levels (Commit `c565e1a`), pending decisions
approval for a formal release.

## 2026-07-31

* **#13** — Alignment pass completed by Sonnet uncovering and resolving critical pipeline bugs.
* `atrium-nlp-enrich` `run_document_hook()` rewritten with real ALTO+CoNLL-U integration testing after failing to
produce entities natively in production due to key errors.
* `atrium-alto-postprocess` switched from `set_blocks` to `merge_blocks` for field-split outputs, preventing
downstream overwrites.
* `atrium-translator` logic cleaned up by stripping dead entity translation code and enforcing correct schema boundaries.
* `atrium-llm-enrich` introduced `api_util/json_to_md.py` to regenerate the annotated-Markdown diet efficiently
straight from the JSON record, rather than re-requesting a TEITOK or PDF file.

## 2026-08-01

* **#13** — E2E-related pipeline smoke achieved CLI convergence: `--document-json`/`--document-json-out` file-pair
flags successfully added to `atrium-page-classification`, `atrium-translator`, `atrium-alto-postprocess`,
`atrium-nlp-enrich`, and `atrium-llm-enrich`.
* `openrouter_client.py` within `atrium-llm-enrich` fully supports the converged flag structure for single-file scoping.
* A silent baseline dropping bug triggered by a mismatch in `doc_id` derivation between the translator file output and
`nlp-enrich` expectations was permanently fixed.

## 2026-08-02

* **#13** — Identified the necessity to build a PDF and DOCX to JSON converter explicitly to service digital-born
documents appropriately, mapping required actions back to the criteria in Issue #10.
* **#8** — Closed: the repo-initialization work this issue tracked (engine copy, `openrouter_client.py`/
`ollama_client.py`, torch-free `llm_client_shared.py`) has been done and superseded by #10/#11/#13 since July.
* **#18 Build explicit PDF/DOCX-2-JSON converter — digital-born documents** — Opened by K4TEL: supersedes/extends
#10. The Markdown-with-HTML-comments intermediate format is now deprecated in favor of `atrium_document` JSON as
the first-class canonical IR; a new `api_util/digital_to_json.py` must ingest digital-born PDF/DOCX directly into
the schema, mapping the #10 layout-cue taxonomy onto JSON nodes instead of Markdown comments.

## 2026-08-03 – 2026-08-04

* **#18** — Architecture defined and largely built same week: block-ownership decided (`BLOCK_OWNERS` gains tuple
values; `source.origin` selects the originator per document) — three defects this surfaced are fixed. A 08-04
review pass found the §1a "one originator per block" contract itself **escapable in five ways**; all five fixed
and tested. Digital-born converter scripts land (`4c28020`) alongside a large GHA infrastructure copy (dependabot,
CodeQL, api-contract, docker workflows — the standard five-repo template); doc-related dependencies added
(`054288d`); `atrium_document.py` re-aligned to the hub template repeatedly (`070908e`, `0f231ca`, `abbac79`,
`a02eee6`, `30c1c99`, `9ef2ae6`, `bd8ea39`, `8381b13`) as the shared contract kept moving underneath. Suite reaches
382 passed / 6 skipped / 0 failed by the end of this window.

## 2026-08-06

* **v0.6.0 — first release of the `digital-convert` originator.** `api_util/digital_to_json.py` (807 lines) plus
`tests/test_digital_to_json.py` (404 lines) land (`796c795`), completing #18's core task: a four-layer born-digital
PDF/DOCX converter with a **decode-sanity gate** that catches a text layer extracting *successfully and wrongly*
(CP1250 bytes misread as CP1252), reporting `needs_ocr` rather than silently rewriting text that `source.sha256`
still describes as unchanged. **Real defect fixed**: DOCX tables previously lost their text entirely —
`extract_docx()` now walks paragraphs and tables in document order (reusing `docx_to_md.py`'s existing in-order
walker), so cell text reaches both `lines[]` and `cells[].group_id`; before this, every table's text existed only
in `tables[].cells[].text`, invisible to `json_to_md`, nlp-enrich and the translator, with the documented join
resolving to nothing. Degenerate grids are now omitted rather than raising a Layer D violation on the converter's
own output. Also: a further "LLM review+fix round by Opus" (`f5418f3`), `ruff.toml` hardening (`f58e24c`), one more
`atrium_document.py` fix pass (`ce95280`), the version bump (`6c71425`), GHA test-coverage req fixes (`d475a78`),
and a Docker GHA update (`57d8073`).

## 2026-08-18 – 2026-08-20

* **The AMCR + TEATER vocabulary work ported over from `atrium-nlp-enrich`'s issue #6** (no dedicated issue here —
tracked purely through commits): `45d2668` aligns the vocabulary with nlp-enrich's harvest, `05aec39` fixes the
union, `8331b2e` fixes it again for the E2E GHA run. **v0.6.1** ships (08-19): vocabulary expanded and aligned,
explicitly flagged "work-in-progress in terms of the vocabulary definition" — llm-enrich is following nlp-enrich's
governance rulings (see that repo's DEVLOG, Phases 4-8) rather than making its own. Further GHA hardening
(`d52e0d7`, `3699c42` — another Opus-reviewed round touching GHA/template/converters) and a `vllm`-related
requirements fix (`549afa6`).

## 2026-09-03

* **#24 Application of olmOCR** — Opened by K4TEL: flags the LLM-based OCR system described in a blog post
(structure + coordinates, no comments yet) as worth reading about — a candidate for the still-deferred
scanned/curve-only OCR path from #10.
* Routine action bump (`d1b6bdd`); issue logs refreshed.

## 2026-09-04

* Vocabulary work continues in lockstep with nlp-enrich's #6 Phase 9-10 (see that repo's DEVLOG): `806efad` adds
the `vocab_sources.py` util here, `a92b6e6` brings over the decision-package docs (`6.D-eval.decision-package.md`,
`6.O3O4.decision-package.md`) and the new `vocab-drift.yml`/`vocab-refresh.yml` workflows, `5468e29` rebuilds the
vocab files from the flat harvest. Version bumped (`e5a674c`).

## 2026-09-06

* **v0.6.2** ships. Vocabulary and prompts brought fully in step with nlp-enrich's shipped state (`609c247`,
`084dda9`); `bef7fae` fixes the Docker build for the GHA digital-born e2e run; `ee16913` fixes GHA-related code in
`llm_client_shared.py`/`ollama_client.py`/`openrouter_client.py` with a new `tests/test_llm_client_shared.py`
(78 lines). Issue logs refreshed same day.

## 2026-09-07

* **State**: 5 open issues (#10, #11, #13, #18, #24); #8 closed. `test` and `main` both at `ee16913`, **v0.6.2**.
Confirmed live: the hub reusable-workflow reference is pinned to `@v1`. The document-format architecture (#10/#11/
#13) is implemented and stable; #18's core converter shipped in v0.6.0 with the DOCX-table defect it was built to
avoid already caught and fixed. The active thread is the vocabulary/prompt alignment with `nlp-enrich`'s #6 — this
repo has no issue of its own for that work, so its state should be read alongside nlp-enrich's DEVLOG rather than
this repo's issue tracker. #24 (olmOCR) is a fresh, unstarted lead on the still-deferred OCR path from #10.

## 2026-09-07 → 2026-09-17 (added 2026-09-24 from the changelog and commit subjects)

* **v0.6.3** (`2f2ebe2`, 09-07): born-digital `enrichment`-block parity (CLI and API agree when a consulted-but-empty
result still contributes a block; hub #49); Docker `HEALTHCHECK` and graceful `SIGTERM` for Kubernetes (hub #55). Its
changelog row says it closes #18; the issue stayed open (see `digests/18.digest.md`).
* **Hub standards rolled in** (09-08 → 09-15): SKOS view of the vocabulary (hub #51), RO-Crate module (hub #54),
`$PORT`/`HOST` (hub #58), `.env.example` + env contract (hub #60), logging contract (hub #61), 12-factor GHA edits, a
Docker test for GHA, `flexiconv` pinned to `@v0.3.10` (hub #62; it had resolved to the default branch).
* **v0.7.0** (`f7b0ecf`, 09-16): `entities[].pid` populated for the first time (`vocab_manager.concept_index()` /
`resolve_pid()`, `amcr` and `aat` only, merged as the `pid` field alone so nlp-enrich's rows survive); `union.skos.ttl`
from the raw harvest; all four SKOS mapping relations harvested; TEATER `quotes[]` as `dcterms:source`.
* **#25 opened** (09-17): archivatorium as a VLM OCR backend for #10's render+OCR path — see
`digests/25.digest.md`. uvicorn bump (#26) on 09-23.

## 2026-09-23

* **TEITOK / flexiconv (nlp-enrich #9/#10/#28 umbrella, Stage 5; branch `claude/inspiring-cerf-2gdtd1`, local).**
  * `api_util/teitok_read.py` and `api_util/flexiconv_convert.py` are re-vendored verbatim from atrium-nlp-enrich,
    together with `requirements_flexiconv.txt`, `tests/test_flexiconv_convert.py` and the real flexiconv v0.3.10
    fixtures. `tests/test_vendored_teitok_parity.py` pins their SHA-256 and compares them with a sibling nlp-enrich
    checkout when one exists.
  * The reader now handles flexiconv output (no `<s>`) and text-faithful spacing. It also ignores `<dtok>` and no
    longer takes UPOS from `@type`; `tests/test_teitok_read.py` was adapted accordingly (first `<pb>` = page 1).
  * The stale `api_util/teitok_alto.py` writer fork, its copied tests and their CoNLL-U fixtures are deleted.
  * `xml_to_md.py` uses `sentence_text()` / `pb_page_number()` and reads documents without `<s>`.
  * `para_config.txt` records flexiconv as GPL-3.0 (conditional); README / CONTRIBUTING updated.
  * `pytest -m "not slow"`: 935 passed, 18 environment-only skips. #10/#13 dev logs updated.

## 2026-09-24

* **TEITOK round 4 (atrium-nlp-enrich umbrella plan, Stage 7) — audit, dev logs.** The 09-23 Stage-5 work above is on
  `test` as `f62921c` (the branch name in that entry is historical). Re-checked this round:
  * the ten vendored TEITOK files still hash-equal nlp-enrich `3654e73` (v0.21.0, format 2);
  * **a `.teitok.xml` given as line-level input enriches zero lines** — `read_input_rows()` scores every TEITOK row 0.0
    and the line filter turns that into "Trash" (`tests/conftest.py`'s `stub_llm` hides it); a CSV without a
    `quality_score` column is hit the same way;
  * the GPU path calls `_should_process_line` with 6 of its 7 arguments (`llm_utils.py:2059`, `:2301`);
  * `xml_to_md.py` ignores the writer's bbox origin; the #13 design's "JSON → TEITOK re-projection already exists" was
    never true.
  * The hub's `agent_dev_logs/{digests,plans}/13.*` held this repo's #13 design (hub #13 is the CAA paper); the design
    content moved into `digests/13.digest.md` §2, and the hub pair was rewritten.
  * #10 and #13 digests/plans refreshed; fixes are planned with nlp-enrich's round 4 (#13 plan P5).
* **TEITOK round 4 — implemented the same day (#13 plan P5; delivered as files, then pushed as `951db5e`).**
  * `llm_client_shared.row_quality()` / `llm_utils._row_quality()`: a missing quality score is "unknown" (None) and
    skips the quality bands; the output record carries `"quality_score": null`; both GPU call sites pass it;
    `tests/conftest.py`'s `stub_llm` no longer patches the filter. TEITOK input now enriches its rows.
  * Re-vendored from nlp-enrich's round 4: `api_util/teitok_read.py` (lines numbered per page, a sentence crossing a
    `<pb/>` split into page parts, `page_idx`/`page_label`), `api_util/flexiconv_convert.py` (exit 3 / 1) and
    `tests/test_flexiconv_convert.py`; pins updated; nlp-enrich's released `CTX000000002` (a `<pb/>` inside s-5)
    vendored as `tests/fixtures/teitok/writer/CTX000000002.teitok.xml`.
  * `xml_to_md.py`'s TEITOK layout reader rebuilt on the reader's page model: one line per page part, lines numbered
    per page, `## Page <label>`, `DOC_META … origin=printspace` when the writer says so.
  * README, CONTRIBUTING (the "`llm_utils.py` copied verbatim" claim corrected; v0.5.2 row fixed; Unreleased row),
    `para_config.txt`, the `vocab-drift.yml` header; the #24-vs-#13 test comments.
  * `pytest -m "not slow"`: 947 passed, 18 environment-only skips; `ruff` clean.
* **#10** — stranak asked (09-23 22:56) which route to Markdown to take: markitdown, flexiconv or the custom
  converters. The digest and plan (§9) carry a draft answer from the code and the §5 measurements (flexiconv writes
  no Markdown; markitdown keeps no layout cues); the decision and the reply are the user's. _(Decided and posted the same day, 11:20 — next entry.)_
* #25 (archivatorium as a VLM OCR backend) was opened on 09-17 and had no digest/plan yet _(written in round 5, next entry)_.


## 2026-09-24 (later): round 4 on `test`; #10 answered; round 5 — dev logs and README

* **Pushed:** `951db5e` (round 4: TEITOK input enriched again, GPU path fixed, re-vendored reader, `xml_to_md` page
model) and `08dff48` (#10 digest and plan: the G1–G8 gap register and the work plan); `test` = `main`, CI green. The hub's
E2E ran with it the same day (run 35990199050, green, format 2) and so did the digital-born smoke (35990199010).
* **#10 answered on the issue** (11:20, 5813071038): c) our converters, kept narrow to the JSON route and one cue layer;
b) flexiconv for the TEITOK side; not a) markitdown. Next: close G1–G8, switch the clients' auto-convert to the JSON
route, delete the legacy converters.
* **Round 5 (dev logs and docs only here):** README *TEITOK input, in short* (where the format and its composition are
described, format 2's page model, how to recognise files with UDPipe-chunk pages); CONTRIBUTING Unreleased row.
Dev logs: #10 (answer posted), #11 (the 08-02 validation task and its state; the "nothing lost" criterion re-scoped),
#13 (pushed), #18 (converter shipped in v0.6.0; three of four boxes done, layout cues open), #24 (milestone, sibling
#25), **new #25 pair**; milestones relabelled on 2026-09-08 are in every pair.

## 2026-09-25: defect V-1 fixed (found by atrium-alto-postprocess#31)

* **Found:** the hub's `docs/skos_strategy.md` recorded the V-1 fix as taken on 2026-09-16 (F1, "pinned by
  `test_convert_drops_trash_lines_on_the_ocr_path`"), but `api_util/json_to_md.py` still had
  `DROP_CATEGORIES = frozenset({"Garbage", "Inverted"})` on `test` and `main`, and that test did not exist. So every
  alto-postprocess `Trash` line still reached the model on the OCR path — now also the lines of every non-ALTO input
  alto-postprocess's text-lines method reads.
* **Fixed:** `DROP_CATEGORIES = frozenset(atrium_vocab.UNTRUSTWORTHY_LINE_CATEGORIES)` (Garbage, Inverted, Trash) and the
  comment over it; `tests/test_json_to_md.py::test_convert_drops_trash_lines_on_the_ocr_path` pins it (Clear, Noisy and
  Non-text are kept; each originator's untrustworthy label is dropped). **Behaviour change:** what the model is shown on
  every OCR document. CONTRIBUTING Unreleased row.
* The hub's canonical `atrium_vocab.py` comments and the schema's `categ` description say the same now; re-vendor them
  with the hub's next `v1`.
* `pytest tests/test_json_to_md.py tests/test_digital_to_json.py tests/test_atrium_vocab.py`: 65 passed, 10 skipped; the
  fast suite with the hub's new `atrium_document.py`/`.schema.json`/`atrium_vocab.py` swapped in: 923 passed, as before.
  Not pushed: files delivered in chat.

## 2026-09-25 (later): #18 finished in the working tree — layout cues, one route, #10's G1–G8

* **Asked (K4TEL):** make llm-enrich contain everything #18 needs; light libraries by default, a heavyweight method on
  request; research the sibling repos first (all six `test` HEADs fetched); fix every problem found; deliver full files
  in chat with the repo path in the file name.
* **Decided in session:** Docling as the opt-in heavy engine (TableFormer's CDLA-Permissive-2.0 logged as is);
  `lines[].style.region` for page furniture and footnotes (additive); switch the route, delete nothing.
* **Done** (`plans/18.plan.md` §0e, `plans/10.plan.md` §11): Layer A split
  into `api_util/digital_pdf.py` (words, columns, ruled tables, headings, running headers/footers, `/PageLabels`,
  pypdfium2 census), `digital_docx.py` (pages as alto-postprocess #31 counts them, tracked changes, lenient package,
  headings, headers/footers, footnotes), `digital_docling.py` (`--engine docling`) over `digital_ir.py`; Layer B garble,
  foreign-letter and condemned-page rules; OCR-layer PDFs refused; content sniffing, exit codes 2/3/4, `build_record()`,
  `--paradata-dir`; `json_to_md` renders headings, emphasis, header/footer cues, footnotes, GFM tables and text-less
  pages; `doc_to_visual_md` goes through the JSON route (`--legacy`, `--ocr` reach the deprecated converters); cache
  sidecar. Six new fixtures, `tests/test_digital_parity.py`, `tests/test_digital_docling.py`.
* **Problems fixed on the way:** digital-born records never carried their components' licence (CC BY-NC 4.0 default;
  now MIT); the `-digital` image installed docling (torch) and docx2python unused (requirements split, new
  `digital-docling` stage, not published); `.docm`/`.dotx` never opened; stale manifest-path and licence claims in the
  #18 plan and `digital_born/README.md`.
* `pytest -m "not slow"`: 1013 passed, 19 environment-only skips; `ruff` clean; fixtures and vendored files unchanged
  against the manifest and the hub. Docling's live run not verified here (model download 403); its mapping is tested.
  **Not pushed: files delivered in chat.** Hub follow-ups: rank CDLA-Permissive-2.0 in `para_licenses.py`, declare
  `style.region` in the canonical schema, add DOCX and two-column stages to `e2e-digital-smoke.yml`.

## 2026-09-25 (round 2): #18's hub follow-ups, the re-vendor, and the sibling docs

* **Asked (K4TEL):** fetch `test` (`c3575f5`: the #18 round as delivered, tables re-padded) and deliver the cross-repo
  work left; issue comments as raw Markdown in chat.
* **Hub (delivered as files):**
  * `para_licenses.py` ranks CDLA-Permissive-2.0 at 1.
  * The canonical schema declares `lines[].style.region` as a closed enum: the first additive change after the freeze
    tag `doc-schema-v1`.
  * `e2e_assert.py --expect-layout`.
  * `e2e-digital-smoke.yml` Cases 4–6 (`rich.docx`, `two_column.pdf`, `ocr_layer.pdf` → exit 3). They are gated on
    the image's `--help` because `main` already has the new fixtures while `:latest` is v0.7.0.
  * `document_schema.md` changelog and `quality_score` fix; docs-site page marked unreleased.
* **Here (after `scripts/revendor_shared.sh`):**
  * The vendored schema, `para_licenses.py` and `tests/test_para_licenses.py`.
  * `test_heavy_engine_licence_is_recorded_truthfully` now pins MIT with nothing unknown, and fails against the old
    `para_licenses.py`.
  * The "not ranked yet" and "hub follow-up" text is removed from `para_config.txt`,
    `requirements_digital_docling.txt`, the README and `digital_ir.py`.
  * `CONTRIBUTING.md` Unreleased; `plans/18.plan.md` §0f.
* **alto-postprocess:** `docs/text_inputs.md`, `text_split.py` and `document_hook.py` no longer say this converter reads
  a DOCX as one page or has no column detection or mojibake guard.
* `pytest -m "not slow"`: 1016 passed, 19 environment-only skips (+3: the new licence cases); `ruff` clean; fixtures
  `--verify` clean. **Not pushed: files delivered in chat.**

## 2026-09-26: AMČR baseline (atrium-project#67) — every digest+plan pair refreshed

* **What arrived (motyc, 2026-09-26):** [atrium-project#67](https://github.com/ufal/atrium-project/issues/67), AMČR's
  bucket for every open issue, and five comments here: #10 16:11 (the born-digital path for the pilot), #24 16:13 and
  #25 16:14 (stop: OCR stays outside the tool repositories), #13 16:18 (close as completed), #18 16:19 (close with the
  release that carries `c3575f5`). **Adopted by ÚFAL as binding.**
* **Earlier the same day (K4TEL):** #10 05:30 (steps 1–2 of the 09-24 plan done), #18 05:29 (all four tasks done) and
  16:03 (the freeze made traceable in every repository; MANIFEST 17 → 19). `test` = `79b857d`: the freeze files
  (`atrium_document.schema.doc-schema-v1.json`, `tests/test_schema_freeze.py`), README and `CITATION.cff` naming
  `doc-schema-v1`, and the re-vendored freeze test (blob `7c35fbf1`) that turned para-drift green again.
* **Dev logs:**
  * `10.*` ✅ **finish** — plan §12: `api-digital` (W1), every AMČR born-digital type incl. DOC/XLS via LibreOffice
    (W2), one reader and one quality model with alto-postprocess (W3; needs one additive origin-check rule so
    alto-postprocess may score born-digital lines), the OCR hand-off into the same record (W4; the page-subset merge
    is missing), TEITOK from `lines[].bbox` + `pages[].canvas` for nlp-enrich (W5), keep refusing OCR-layer PDFs (W6),
    Docling/MinerU here as Phase 6 (W7). The OCR-engine choice and flexiconv for the long tail are struck.
  * `13.*` 🔒 **close-out** — leftovers: one LLM input/client → #67 R7; token-cost bake-off → hub #22; `--detail`,
    reserved cues, JSON→TEITOK back-projection, `entities[].translation_en` → a new "Deferred record extensions" issue
    (body in chat).
  * `18.*` 🔒 **close-out** — close with the release carrying `c3575f5` (proposed v0.8.0); plan §0g.
  * `11.*` ⏸️ **defer** — with hub #22; K4TEL's 09-25 status added.
  * `24.*`, `25.*` ⛔ **stop** — close as not planned; olmOCR → AMČR's backup-OCR evaluation; the Jan Švec contact kept
    for shared evaluation data.
* **Found:** `llm_client_shared.py:1248,1319` returns the path named after the filename-derived id while `finalize()`
  writes under the seed's id, so the API (`service/api.py:351-398`) returns an AMČR seed unenriched when the two ids
  differ; `/extract_keywords_text` hardcodes `doc_id="inline_text"` (`service/api.py:516`). Read, not reproduced —
  hub #67 plan §B.

  **Not pushed: files delivered in chat.**

## 2026-09-30 (after the meeting): this repository becomes the born-digital converter (#29); `api-digital` (#28)

* **What arrived:** the meeting with AMČR renamed this tool's service `/reformat` (the report's §2.2 row) and gave its
  keyword code to a new repository (nlp-enrich#40, 13:50); K4TEL opened #29 at 13:53: *turn this repo into
  atrium-digital-born-convertor*.
* **Dev logs:**
  * `29.*` 🆕 — the design options: rename in place (recommended; the open issues and the last two releases are the
    converter's), one service `api-digital` with `/reformat`, no service-to-service calls (Temporal chains the page
    classification and the scoring), the record as the "per-page blocks", LibreOffice for DOC/XLS inside the image,
    names (spelling to confirm before the first GHCR package), what stays and what leaves, and the renderer both need
    (vendored with pins).
  * `28.*` ✍️ **rewritten** in the house format (the draft of `c83f6e2` had no evidence or status): W1–W7 under the
    post-meeting names; the service built now, beside the LLM service, with its final service id and its own spec
    asset, so the rename never trips the release gate; `source.sha512` checked against the bytes.
  * `10.*` 🔄 §13: the steps are unchanged except for the names; #10 closes with #28.
  * `11.*` 🧭 banner: follows the LLM engine to keyword-extractor (transfer once it exists).
* **Found:** the base stage copies the whole repository (`Dockerfile:66`, `COPY . .`), so the LLM images carry the
  converter and research scripts and the `digital` image the LLM code; the hub's release gate would reject a changed
  service id under the old spec asset.

  **Not pushed: files delivered in chat.**

## 2026-09-30 — atrium-project#72 round 1: the production image declared; review tools off the images
* `.github/production-image.json` (today's `api` target; the converter's files and the renderer listed as core, the
  TEITOK reader and `bbox_scale.py` as nlp-enrich's pinned copies), checked by the hub's `tools/ci/image_closure.py`.
* `.dockerignore` keeps `bench_compare.py`, `eval_metrics.py`, `sample_stratify.py`, `corpus_review.py` and
  `vocab_review.py` out of every image — no published entrypoint reaches them (checked with the hub's closure walker);
  README notes they run from a checkout.
* `.github/workflows/para-drift.yml`: `vendored-from: atrium-nlp-enrich` — the pin tests now also compare the copies
  with nlp-enrich's `test` in CI. `docker.yml` names today's production target and what replaces it (#28, #29).
* Revendored the three declared-rename files. Tag draft: `v0.9.0`. **Not pushed: files delivered in chat.**

## 2026-10-04 — v1.1.0-beta prepared: `/reformat` + `/describe` (#2), the LLM code out (#1), the format matrix (#4 W2)

* **What arrived:** motyc's 2 Oct questions on #2 (the identity; whether `ocr_text_layer` refuses a whole document or
  flags pages; how the re-OCR'd pages are merged). The maintainer's decisions (4 Oct):
  * a **separate `/describe`** endpoint, so that `/reformat` stays a pure converter (the 30 Sep agreement);
  * the record plus a per-page report;
  * full scope: the API, the LLM removal and DOC/XLS/ODT/ODS/XLSX/RTF;
  * the release number **v1.1.0-beta**;
  * the page-classification and ocr-postprocess changes `/describe` needs are in scope too.
* **Code (working tree):**
  * `service/api.py` is rewritten as `atrium-digital-convert` (`previous=atrium-llm-enrich`).
  * `POST /reformat`: the record, Markdown on request, `paradata`; no calls.
  * `POST /describe`: the record plus `pages[]` (`text_layer`, `category`, `quality`, `route` nlp/ocr/htr/none,
    `layout`, `text`), `summary` and `stages[]`.
  * The stage clients (`service/stages.py`) never raise. Each returned record is adopted only past a guard (same
    document, the converter's fields intact). A stage that is not configured or not running is reported; the
    request still succeeds.
  * `tools/stage_stub.py` stands in for both stages (tests, compose profile `stub`).
  * The seed's `source.sha512` is checked before parsing (`source_digest_mismatch`, 422 / exit 3, registered at
    runtime until the hub's registry carries it).
  * `OCR_LAYER_DOCUMENT_SHARE` and `MAX_PAGES` became settings.
  * ODT/ODS/XLSX/RTF are read through ocr-postprocess's `text_formats.py` (vendored, SHA-pinned, in para-drift).
  * DOC/XLS go through headless LibreOffice (private profile, timeout). It is declared in `para_config.txt` and
    never logged, so a record's licence stays MIT.
* **Removed (#1):**
  * the LLM clients and engine, prompts, vocabulary tooling and data, `requirements_llm/remote`;
  * the GPU compose file, the `gpu-inference`/`vocab-*` workflows and their tests;
  * the `remote`/`llm` images.
  The transfer manifest for keyword-extract is in `digests/1.digest.md`; the files are recoverable from
  `v1.0.0-beta`.
* **Identity:**
  * images `ghcr.io/ufal/atrium-digital-convert-{api,digital}`;
  * `para_config.txt` (`digital-convert`, v1.1.0-beta), CITATION, compose, `.env.example`;
  * `.github/production-image.json` (closure check clean: 15 core, 8 shared, 3 vendored);
  * docker/security/para-drift/dependabot updated;
  * README, CONTRIBUTING and `service/README.md` rewritten.
* **Adjacent stages (same round, their own working trees):**
  * page-classification `v1.9.2-beta` (drafted as `v1.10.0-beta`): `pages` on `/predict_document`, categories under the record's own labels
    (`page_index`), `page_label`;
  * ocr-postprocess `v1.9.0-beta`: `POST /score_record` with `document_hook.write_scores()`;
  * the hub: `SCORING_FIELDS` in the canonical `atrium_document.py` (a scoring merge is noted, adds no row, and is
    stamped `contribution: "scoring"`; the fan-in and `e2e_assert.py` read it); re-vendored with
    `revendor_shared.sh`, which gained a sibling-owned row for `text_formats.py`; `k8s_deployment.md`, the schema doc
    and the docs site updated.
  * Live smoke: the real page-classification and ocr-postprocess apps (stand-in models) plus `/describe` on a PDF
    labelled `i, ii, 1, 2` routed `nlp / ocr / htr / none`; the categories landed on labels `1` and `2`.
* **Dev logs:**
  * `2.*` ✍️ rewritten for the two endpoints, the report, the route rules and the stage contract;
  * `1.*` 🔄 executed, with the transfer manifest;
  * `4.*` 🧭 banner: W1/W2/W6 land in v1.1.0-beta.
* **Checks:**
  * digital-convert 751 passed, 4 skipped (docling, flexiconv, Tesseract absent); ruff clean; spec current;
    fixtures verified; closure clean;
  * page-classification 710 passed; ocr-postprocess 2005 passed; hub 641 passed;
  * the canonical originator test passes in all six repositories (73 each);
  * a real LibreOffice DOC/XLS round trip.
  * One hub test fails locally only: Table B against keyword-extract's ledger, until keyword-extract#2.
* **Found:**
  * **The release gate.** `v1.0.0-beta` is the repository's only release and a full one carrying the LLM spec, so
    `openapi-compat` fails until it is marked a **pre-release** (the push-time job as well as the tag). Maintainer
    step.
  * **`blocks.lines.program`.** After ocr-postprocess scores a digital record, the merged block's `program` is
    `ocr-postprocess` (rule 4), which the fan-in check would have read as a mixed plane. Hence the stamp's
    `contribution: "scoring"`, honoured by `merge_document_records()` and `e2e_assert.py`.
  * **The original program still stamped in some places.** `bench_compare.py` still writes paradata as program
    `llm-enrich` (a research tool, #3, left as it is).

  Files delivered in chat; pushed by the maintainer the same day as `20dabd8` and `b1cbb0c`.

## 2026-10-04 (evening) — `test` re-read: the image smoke test's log check, stale references
* **`test` heads:**
  * digital-convert `b1cbb0c` (the code in `20dabd8`, the shared module in `b1cbb0c`);
  * page-classification `41c84ca` (as `v1.9.2-beta`), ocr-postprocess `648aae7`, hub `fc06875` (= `v1`);
  * nlp-enrich `5065929`, keyword-extract `dffe368`, translator `561d4a6` carry the re-vendored shared module.
* **Docker api smoke (red on `b1cbb0c`).**
  * After the container turned healthy, the hub's probe found no log record in the agreed
    `%(asctime)s %(levelname)s %(name)s %(message)s` shape at the default `LOG_LEVEL` (atrium-project#61).
  * uvicorn's lines have their own format, and a clean start of this service logged nothing else; the LLM service
    used to log its warmup.
  * **Fix:** `lifespan` logs one INFO record on a clean start: the version, whether LibreOffice was found, and the
    `/describe` stages configured (their names, never their URLs).
  * `tests/test_startup_log.py` (4) runs the real lifespan and matches the formatted record against the probe's
    pattern. Without the fix, 3 of them fail.
  * Live, `python -m service.api`:
    * printed the line;
    * served the committed spec, and `/info` `openapi_sha256` matched it;
    * exited 143 on SIGTERM;
    * with `LOG_LEVEL=WARNING`, did not print the line.
* **API Meta-Contract `openapi-compat` (red):** expected until `v1.0.0-beta` is marked a pre-release (entry above).
* **Stale references fixed:**
  * page-classification's release is `v1.9.2-beta`, not the drafted `v1.10.0-beta`: `tools/stage_stub.py`, this
    file, `digests/2`, `plans/2`;
  * tag `v1.0.0-beta` is commit `31534d5`, not `770ab3f`: `digests/1`, `digests/2`, `plans/1`;
  * `service/__init__.py` named the old service;
  * three converter docstrings pointed at `llm_client_shared.py` / `llm_utils.py` as if they were still here.
* **CONTRIBUTING:** the v1.1.0-beta row now also names `MAX_CONCURRENT_JOBS`, the two reader caps, the
  `MAX_UPLOAD_MB` default (10 → 50) and the startup record.
* **Checks:** a clean export of `test` with these files: 744 passed, 15 skipped (11 of them need an nlp-enrich
  checkout beside it); ruff clean; spec current.

  Files delivered in chat; pushed by the maintainer as `f64c6df`.

## 2026-10-05 — Alignment with the rest of the ecosystem
* Part of the hub's 2026-10-05 sweep of the eight ATRIUM repositories:
  * `text_formats.py` re-vendored from atrium-ocr-postprocess (docstrings now name this repository as the owner of
    the mirrored thresholds) with its new pin in `tests/test_vendored_reader_parity.py`. Push it together with
    ocr-postprocess: para-drift compares against ocr-postprocess's `test`.
  * `.github/workflows/release.yml`: the images are tagged without the leading `v` (`:1.1.0-beta`), as the README
    says; the header comment said `:v1.1.0-beta`.
* Elsewhere: nlp-enrich's and llm-enrich's READMEs and the hub's docs now say the LLM code went to
  atrium-keyword-extract and that this repository reads eight formats.

  Files delivered in chat; pushed by the maintainer as `f64c6df`.


## 2026-10-05 — `pages[].text_layer` in the record; `source_digest_mismatch` canonical; the W4 hand-off re-vendored
* **Why:** both were proposed on atrium-project#71 after v1.1.0-beta and taken in this round without new issues: a
  route step should read the text-layer verdict as a value, not from `needs_ocr_reason`'s prose; and the reason code
  AMČR accepted on #2 belongs in the shared registry, so every service publishes it.
* **Code:**
  * `api_util/digital_ir.py` holds `TEXT_LAYER_GARBLED`, `TEXT_LAYERS` and `text_layer_of()` (moved from
    `digital_report.py`, which imports them), so the record and `/describe` share one verdict.
  * `digital_to_json._page_rows()` writes `text_layer` on every page; the hub schema declares it as a closed enum.
  * `assess_page()` flags a prior-OCR page even when none of its words became a line (all table cells), so
    `needs_ocr` is exactly the `garbled`, `ocr` and `none` pages.
  * `service/stages.py`: the `/describe` guard holds `text_layer` (`CONVERTER_PAGE_FIELDS`).
  * `service/api.py`: the `REASON_CODES.setdefault(...)` registration is gone; the code comes from the vendored
    `service/atrium_service.py` with the same wording and status (the spec's reason table is unchanged).
* **Shared modules (re-vendored, hub round of 2026-10-05):** the OCR hand-off per page (W4; ocr-postprocess
  `v1.9.1-beta` replaces a flagged page's lines and leaves the rest of this record alone), `text_layer` in the schema
  and the dc grant, `source_digest_mismatch` in the registry. `service/openapi.json` regenerated: the record schema
  gains `text_layer`; compatible with `v1.1.0-beta`.
* **Tests:** `test_digital_to_json.py` (+3: every page's `text_layer` and the `needs_ocr` invariant, the
  table-only OCR page, the garbled fixture's record), `test_describe.py` (guard), `test_api_contract.py` (the
  canonical code). Full suite 774 passed, 4 skipped.
* **Docs:** README, `service/README.md`, `digital_born/README.md`, CONTRIBUTING row; `para_config.txt` and
  `CITATION.cff` at `v1.1.1-beta`.

  Files delivered in chat; pushed by the maintainer as `fe494cd` and released as `v1.1.1-beta`.

## 2026-10-05 (evening) — Issue logs refreshed after the two releases
* **Pairs:**
  * #1 and #2: rewritten for `v1.1.0-beta` / `v1.1.1-beta`. The hub E2E re-runs of 11:40 UTC cover the
    `v1.1.1-beta` code (born-digital 37304422187; the dispatch on `-digital:latest`, 37305992407, too). The 24-file
    list is now on atrium-keyword-extract#2 (11:37 UTC).
  * #4: a W-items table. W1–W4 and W6 are released; W5 (nlp-enrich) has no issue; W7 stays with atrium-project#22.
    The 2026-10-02 evidence table is brought to `2040ce1`. `/describe` is named as the one route that calls other
    services.
* **Docs** (in `2040ce1`):
  * version numbers in `api_util/digital_report.py` and `service/README.md`: `v1.2.0-beta` → `v1.1.1-beta`, and
    ocr-postprocess `v1.10.0-beta` → `v1.9.1-beta`;
  * the `v1.1.1` row of CONTRIBUTING;
  * the issue link in `api_util/layout_md.py` (→ #4).
* **Not a file:** the `v1.1.1-beta` release notes still cite ocr-postprocess `v1.10.0-beta`.
* **DEVLOG:** the 2026-10-04/05 entries name the commits that shipped (`f64c6df`, `fe494cd`).

  Files delivered in chat; the maintainer pushed the pairs as `0b10e07` (#4) and `d9a3b1b` (#1, #2).

## 2026-10-07 — The OCR originator's name in `needs_ocr_reason`
* `api_util/digital_to_json.py`: the reason for a prior OCR layer names `ocr-postprocess` (was `alto-postprocess`);
  the same wording in the docstrings of `api_util/digital_docling.py` and `api_util/doc_to_visual_md.py` (#2, plan
  H.6). References to the predecessor's history stay.
* **For #2 and #4:** the hub's digital E2E has its `-api` lane (Case 7); H.1 is met once it is green on `latest`.
  ocr-postprocess has the W4 API tests (H.4).
* **Checks:** `test_digital_to_json.py`, `test_describe.py`, `test_digital_formats.py`, `test_doc_to_visual_md.py`:
  121 passed; ruff clean.

  Files delivered in chat.

## 2026-10-07 (evening) — The stress suite for the Markdown renderers (#3)
* **`tests/test_md_stress.py` (42 tests),** the suite plan 3 §6 names and #3's done criteria lean on, over both
  renderers at every detail profile:
  * **JSON route:** one record that uses everything the renderer reads (four pages labelled `i`, `ii`, `A-1`, `4`;
    a page flagged for OCR with no lines; an OCR page with Trash, Garbage and Inverted lines; a running header and
    footer; a heading; bold and italic; a footnote; a 2×2 table; paragraph groups; boxes and canvases; text in five
    scripts). Asserted: no exception; each page once and in order, with its `PAGE_BREAK`; each surviving line once and
    each dropped one never; the text stream identical in all three profiles and the cue sets nesting
    (`minimal ⊂ standard ⊂ full`, `LAYOUT_MARGIN` only in `full`); the promised cues, with their values; grouped
    structure and region order; the output independent of the input's line and page order; Unicode byte for byte.
  * **TEITOK route:** nlp-enrich's format-2 fixture (`CTX000000002`, four pages, a sentence running over a page
    break): the 52 source tokens are the body's characters, in order, once; pages and breaks; boxes well-formed and
    inside the page.
  * **Both:** only catalogued cues, in the same forms; `enrichment` never reaches the Markdown (a sentinel only the
    block carries), and a record with nothing but `enrichment` is refused, not rendered; `convert()` from a file equals
    `render_record()` from memory; the output is the same on every run and across three `PYTHONHASHSEED` values, in
    fresh interpreters.
  * **Mutation-checked:** dropping nothing by category, reversing the page order, losing the blank line at a group
    change, and printing one line twice each fail tests (3, 3, 1 and 4).
* **Found while writing it, not changed:**
  * On the TEITOK/ALTO route `standard` is `minimal` plus `DOC_META`: it boxes a block (rows sharing a `group_id`),
    and those rows carry none. Documented in `layout_md.BBOX_SCOPE`; it matters for #22's profile comparison on
    scanned documents. The suite pins it.
  * A line whose text contains a cue (`<!-- PAGE_BREAK: pg_99 -->`) or a page heading (`## Page 7`) is rendered
    verbatim, so a document can forge the markers a page-citation verifier reads.
* **README (§ Record → annotated Markdown):** annotated Markdown stated as the single model-facing representation,
  with what that excludes; and a corrected sentence: keyword-extract does not vendor the renderer (its
  `api_util/` holds `teitok_read.py` and `bbox_scale.py`); its batch clients read `.md` files, its service works line
  by line. How the renderer is shared stays open (plan 3 D).
* **Checks:** full suite 820 tests, 0 failures, 4 skipped; ruff clean.
* **For #3:** done criteria 1–7 now have a test or a README line behind them; 8 is #22's, after the pilot.
* **Dev logs:** the pairs of #3 and #4 refreshed. #1 and #2 were closed today; their pairs can be deleted. #5 (Dana's
  15 PDFs) was opened at 14:19 and has no pair yet.

  Files delivered in chat.

## 2026-10-08 — Digest and plan for #5 and #6
* **#5** (Dana's 15 PDFs): what the 10-08 comment established, with code references (the limits, the in-memory
  upload, the `none`/`ocr`/`garbled` verdicts), and the case nothing flags: a little real text over a full-page
  image is `digital`, and `/describe` routes it to NLP. The plan: the run over the 15 documents with the JSONs and a
  per-document table, then the case measured on their pages before any rule ships.
* **#6** (line text can forge cues): reproduced on `a5a1e38` at all three profiles (two `PAGE_BREAK` and three
  `## Page` lines for a two-page record). The plan escapes `<!--`, `-->` and a line-leading `#` where raw text
  enters a row, before the record route's own markup, so ordinary output stays byte-identical.
* **Dev logs:** `digests/5.digest.md`, `plans/5.plan.md`, `digests/6.digest.md`, `plans/6.plan.md`.

  Files delivered in chat.

## 2026-10-09 — Shared modules re-vendored (atrium-project#73, atrium-nlp-enrich#41)
* `atrium_document.py`, `atrium_document.schema.json`, `service/atrium_service.py`,
  `tests/test_document_originators.py` and `tests/test_schema_freeze.py` re-vendored from the hub: the record's
  `keywords` and `quality_summary` blocks and the reason `upstream_unavailable`. A born-digital record gets its
  `quality_summary` from ocr-postprocess's `/score_record`, not from this repository. `service/openapi.json`
  regenerated. No behaviour change, no release.
* **Checks:** 829 passed, 4 skipped; ruff check and format clean; spec current; image closure OK.

  Files delivered in chat.

## 2026-10-09 — #5: the run over Dana's PDFs prepared
* **The job.** `issue5_samples_job.sh` is cluster-side and not tracked, like ocr-postprocess's issue30 jobs. It runs every
  stage of this repository over `/lnet/work/projects/atrium/digital_born_samples` on one node, GPU or CPU-only:
  * the command line, light and Docling, with time and peak memory;
  * the refusals;
  * the Markdown at three profiles;
  * the service contract on the real files (413 at the default limit, 200 at the pilot one, 429 with one slot, seed
    digests);
  * `/reformat` on a fresh server per file, for its peak memory;
  * `/describe` without stages, with page-classification and ocr-postprocess served on the node, and with
    `classify_pages=all`.

  `stage()` markers make a re-submit resume, `FORCE`/`ONLY`/`DOCS` select, and scancel or Ctrl-C stops the stage's
  services. With paths set, it runs on the laptop too.
* **`tools/samples_report.py`** (new, research tooling, out of the image like all of `tools/`):
  * `inventory`: sizes, pages, digest, producer, pages over page-classification's pixel cap; a `.env` the job sets
    its limits from;
  * `measure`: rc, time and peak memory of one command;
  * `report`: the per-document table, a CLI = service parity check, per-page signals of the unflagged case (image
    coverage over the crop box, Form XObjects included; body and header/footer characters), candidates with
    thumbnails and a threshold grid, `limits.md`, and `deliver/` (one record and one report per document).

  `tests/test_samples_report.py` has 9 tests, among them a stamp over a full-page image (the candidate), an image
  nested in two forms, and a whole small run.
* **Found while preparing it:** `/describe` meets the stages' own defaults before its `STAGE_TIMEOUT_S` matters.
  * page-classification takes 10 MB per part, and 11 of the 15 files are larger. It classifies 50 pages per call, and
    one page over 178,956,970 px at 300 dpi fails the whole call.
  * ocr-postprocess takes a 25 MB record.
  * A 413 there is the stage's `error`. So the pilot limits are four services' settings.
* **Dry run** (`STAGES=stub`, the fixtures, `sample.pdf`, a stamp page, a 53.6 MB scan):
  * every stage and every check passes; the stamp page and the scan are the only candidates;
  * resume, `FORCE` and a wrong path (exit 2) work, and both signals stop the job and its services;
  * shellcheck is clean.
* **Checks:** 838 passed, 4 skipped; ruff check and format clean.
* **Dev logs:** `digests/5.digest.md` (the files' sizes, the stages' limits, the experiments) and `plans/5.plan.md`
  (setup, the run on GPU or CPU, the gap's measurement, limits, delivery) refreshed.

  Files delivered in chat: the repository files as one zip, the job separately.

## 2026-10-13 — Shared modules re-vendored (atrium-project#51, atrium-nlp-enrich#41)
* `atrium_rocrate.py`, `atrium_vocab.py`, `atrium_document.schema.json`, `service/atrium_service.py`,
  `tests/test_atrium_rocrate.py` and `tests/test_schema_freeze.py` re-vendored from the hub:
  * the crate names AMČR/TEATER concepts by their source URIs, from `teater_category_ids`, and no longer mints
    `w3id.org/atrium/theme/<label>`;
  * the schema declares `enrichment.items[].teater_category_ids`;
  * the registry's theme maps follow keyword-extract's taxonomy;
  * the shared 502 text says when to retry.
* `service/openapi.json` regenerated (the record schema and its sha, the 502 description). No behaviour change, no
  release.
* **Checks:** the API-contract and vendored shared tests, 226 passed; spec current.

  Files delivered in chat.

## 2026-10-14 — #5: what the AMČR samples show, fixed in the converter
* **Read:** the 10-10 comment (the cluster job's log) and the draft results in `data_samples/`.
  * All 15 documents converted. 10 of them mix `digital` with `none` or `ocr` pages.
  * Two defects passed as `digital`/Clear text, and the decode check never fired on any document:
    * **Split words:** words split at the Czech letters outside WinAnsi (ě č ř ů ň ť ď). Nearly 24,000 letters, almost all in 5 documents. Acrobat Distiller sets those letters in a second font subset, and `extract_words(extra_attrs=["fontname","size"])` ended a word at each font switch. Reproduced with pdfplumber 0.11.10; grouping by size alone splits them too, on float noise.
    * **Unmapped glyphs:** pdfminer writes `(cid:N)` for a glyph without a Unicode mapping. 87 pages in 3 documents, some 89–100 %.
* **`api_util/digital_pdf.py`:**
  * `_merge_split_words` joins neighbouring words on one baseline that a font switch split. A superscript, a space and a same-font overprint stay apart.
  * Pages are closed after reading, and words keep no character dicts. A synthetic 180-page, 1.3-million-character PDF peaked at 0.2 GB instead of 2.7 GB (51 s instead of 68 s), with the same lines. On `digital_born/sample.pdf` the lines and layout are the same; 56 lines differ in whitespace only.
* **`api_util/digital_ir.py` `unmapped_to_replacement`:** `(cid:N)` (and docling-parse's `GLYPH<…>`) become U+FFFD, in the light engine and on Docling's own text. The 0.15 share rule then makes 18 pages `garbled`. Partly unmapped pages stay `digital` (K4TEL: share rule only).
* **A page number over a scan:**
  * `none` with `needs_ocr`, when a page's only text is its running header or footer and its images cover at least `FURNITURE_ONLY_IMAGE_COVERAGE` (new POLICY limit, 0.85). In the samples that is CTX201703695 pp. 67–68.
  * The page keeps its page number in `lines[]` and carries no score.
  * Coverage comes from `api_util/pdf_coverage.py`, moved from `tools/samples_report.py`.
  * K4TEL chose the record mark; the design review would have waited, because the schema calls `none` "no text layer".
* **`MAX_UPLOAD_MB` default: 50 → 200** (K4TEL). Changed in `tool_limits.py`, `.env.example`, both READMEs' tables, and the memory note.
* **`.dockerignore` excludes `data_samples/`,** which had put 92 MB into every image built since `3156ca8`.
* **`service/openapi.json`:** the `PageReport.text_layer` description, regenerated.
* **`tools/samples_report.py`:**
  * a "Text defects" table and per-page signals, which reproduce the measurement on the committed samples;
  * Docling's own failure text instead of `dependency_missing`;
  * memory per job;
  * the 200 MB default.
* **Fixtures** (generated; existing bytes unchanged):
  * `font_switch.pdf`: a second subset with a deeper descent, and a `Ts` superscript;
  * `unmapped.pdf`;
  * `stamped_scan.pdf`.

  Parity rows, unit and report tests added.
* **The cluster run's own failures:**
  * `01_tests`: a stale `../atrium-nlp-enrich`;
  * page-classification did not start (`v1.8.0-beta` checkout, no `fastapi` in its venv), so stage 62 never ran;
  * the job's arithmetic on an empty value (line 587);
  * Docling exited 2 on all 15. Its live test skips on failure, so "passed" was unproven.

* **The job (`issue5_samples_job.sh`, cluster-side, delivered separately):**
  * checkouts reported against their upstream, `PULL=1` to fast-forward them;
  * each stage venv checked for its imports before the service starts;
  * service logs read per start;
  * `01_tests` with `-rs`, the sibling comparison as a warning;
  * Docling probed on the smallest file, with its error printed;
  * runs a re-submit can fix left undone;
  * the contract check takes the default limit from `/info` and checks the 413 below the largest file.

  Dry runs pass with the stage stub, and on the failure paths and a re-submit; shellcheck is clean. Docling's cause waits for the `.err`.
* **CI:** `.github/production-image.json` declares `api_util/pdf_coverage.py`; the hub's `image_closure.py` failed `workflow-lint` without it, and passes locally now.
* **Docs:**
  * README: a new section, "Born-digital PDFs in practice (the AMČR samples)", and `garbled`/`none` in the per-page assessment;
  * `service/README.md`: large documents and the stages' limits;
  * `data_samples/README.md`: the draft's known defects.
* **Checks:** 860 passed, 3 skipped. Ruff clean; fixtures and spec current.
* **Dev logs:** `digests/5.digest.md` rewritten around the run; `plans/5.plan.md` re-phased (R done; C re-run, B review, D limits, E delivery).

  Files delivered in chat.

## 2026-10-14 (later) — #5: Docling's cause on the cluster
* **The `.err` of `20_cli_docling`:** `ModuleNotFoundError: No module named 'cv2'`, after the models had loaded.
  * `docling-slim[models-local]` brings `docling-ibm-models`, which imports OpenCV when it builds a table but declares it only as its own extra.
  * The full `docling` gets OpenCV through its OCR extras, which our slim install leaves out.
  * So Docling failed on all 15 PDFs. `convert_with_docling` called it a model problem, and `test_live_docling_conversion` skipped (the cluster's 9 skips).
* **Fix:**
  * `requirements_digital_docling.txt` adds `docling-ibm-models[opencv-python-headless]>=4.0.2,<5` (Apache-2.0; the record's licence stays MIT; the Dockerfile's `digital-docling` stage installs the same file).
  * `api_util/digital_docling.py`: an `ImportError` during conversion is `DoclingIncomplete` (a `RuntimeError`, still exit 2), naming the module and its package.
  * The live test fails on `DoclingIncomplete` instead of skipping.
  * Two tests: the cluster's failure simulated without Docling, and the requirement pinned.
* **Cluster side** (delivered separately):
  * the job checks `docling`, `cv2` and `torch` before stage 20;
  * `issue5_trash_lines.py` adds a count of lines with a word split at a Czech letter, by quality category, for the pages the quality model moved to OCR and the ones it kept.
* **Checks:** 862 passed, 3 skipped; ruff clean; shellcheck clean.

  Files delivered in chat.

## 2026-10-14 (evening) — #5: the re-run read, its defects fixed (R2)
* **Job 7100515** (an A40 node, 1 h 35 min) ran every stage over the 15 PDFs: all passed. Its results are `data_samples/` on `test`. It confirmed the morning's fixes and showed six new problems:
  * ocr-postprocess's quality model sent 612 of the 1,981 born-digital pages to OCR, for table cells, codes, coordinates and contents lines;
  * CTX202000362 loses ř, ě, č and ů on 29 pages, a median of 19 % of their words, and they stayed `nlp`;
  * paragraphs became headings in table-heavy reports (1,939 against Docling's 192);
  * small capitals were split ("O BRÁZEK");
  * vertical table headers were read one letter per line;
  * page-classification's Hub loader left three of its five models on the CPU.
* **Routing (`api_util/digital_report.py`, `service/stages.py`, `service/api.py`):**
  * the quality rule counts prose lines only (`line_kind`, `MIN_PROSE_LINES`): 612 → 0;
  * a `digital` page whose body text loses letters to U+FFFD goes to `ocr` (new POLICY `ROUTE_DAMAGED_WORD_SHARE` 0.05): 29 pages;
  * `layout.words`/`damaged_words`, `quality.prose_lines_*`;
  * `STAGE_TIMEOUT_S` 360.
* **The light engine (`api_util/digital_pdf.py`):**
  * headings judged on body text of `digital` pages only;
  * `_small_caps`;
  * `_vertical_runs`;
  * three new fixtures, each failing on the old code. The 13 existing fixtures and `sample.pdf` convert as before.
* **`tools/samples_report.py`:** per-stage columns, the candidates and near misses, measured limits, the "Quality model on born-digital text" table.
* **Against AMČR's grounding report:**
  * `/describe`'s `summary.reacquire_pages` is the page list for ATR, documented as such: the lost-letter pages are in it, not in `needs_ocr`;
  * `OCR_LAYER_DOCUMENT_SHARE` can be lowered so any document with a prior OCR layer goes to OCR whole;
  * originals reach about 1.5 GB against the 200 MB default;
  * the 36 header-only figure pages include 6 drawings with a legend.
* **Docs:** README, `service/README.md`, `.env.example`, `data_samples/README.md` (the known defects of the committed files).
* **page-classification** (its repository): `load_from_hub` moves the model to the device; a failing model is logged once, and the ensemble says how many models answered.
* **The job (cluster-side):**
  * a code-state guard;
  * `STRICT`;
  * requirement and import pre-flight;
  * page-classification failures read from its log;
  * the CPU model;
  * `PYTHONPYCACHEPREFIX`;
  * each stage service's GPU peak. 10-14's 24.8 GB was a snapshot after ocr-postprocess scored every page, and 6.7 GB at rest. AMČR plans one 24 GB card for three services.
* **Checks:** 913 passed, 3 skipped (with #6's tests); ruff clean; fixtures and spec current; an offline re-score of 7100515 gives routes 1,952 / 434 / 128.
* **Dev logs:**
  * `digests/5.digest.md`: the re-run, plus a table against AMČR's requirements;
  * `plans/5.plan.md`: R, C, B, R2 done; C2 a clean re-run; D limits; E delivery; F outside the repo.

  Files delivered in chat. The maintainer pushed them as `c3eb0df` (14 October), with the fixture generator and
  manifest in `6ac7a3e`; page-classification's part is its `f6c1aeb`.

## 2026-10-14 (evening) — #6: line text and labels can no longer forge cues
* **Option (a), escaping, widened by the refresh:**
  * a PDF's page labels and the values inside cues (`needs_ocr_reason`, font names, watermarks) could forge too;
  * escaping in `_read_alto_rows` would have reached `--format text`;
  * a `\#` added to rows would have shown in table cells.
* **Code:**
  * **`api_util/layout_md.py`:** `escape_cue_delimiters`, `escape_line_start`, `escape_text`, `cue_value`; every cue body through `cue_value`.
  * **`json_to_md.py`:** the delimiters per row; the leading `#` after the tables, before the heading marks; the `content.text` fallback.
  * **`xml_to_md.py`:** the layout readers and `rows_to_markdown`; page labels and titles. Plain text stays raw.
  * **The deprecated `docx_to_md.py` and `pdf_to_md.py`.**
* **Tests:** 18, each failing on the old code: the helpers, forged lines on both routes at every profile, the issue's reproduction, a forged label and reason, table cells, the deprecated renderers.
* **Ordinary output:** 126 renders byte-identical, among them #5's 15 AMČR records at three profiles. None of their 188,264 lines holds cue syntax.
* **Docs:** README "Text never forges a cue"; `digests/6.digest.md` and `plans/6.plan.md` refreshed.

  Files delivered in chat; pushed with #5's R2 as `c3eb0df`.

## 2026-10-15 — Issue logs after the push of 14 October
* **On `test`:**
  * `c3eb0df` carries #5's R2 and #6's escaping;
  * `6ac7a3e` adds what `c3eb0df` lacked: `tests/fixtures/MANIFEST.json` and `make_fixtures.py` for the three new
    fixtures (`headings.pdf`, `rotated.pdf`, `small_caps.pdf`). Without them, `build / test` failed 8 tests.

  All seven workflows are green on `6ac7a3e`. Nothing is tagged since `v1.1.1-beta`.
* **#3, closes.** The stress suite (`tests/test_md_stress.py`: 32 functions, 53 tests, with #6's) has been on `test`
  since 10-08. Plan §12's criterion 6 is checked in keyword-extract: its whole-document clients read this renderer's
  Markdown and pin `json_to_md@1.1` (`llm_client_shared.py:1126`), with no renderer of their own. #5's run supplies
  the Docling evidence the 09-25 comment was missing. The empirical comparison is hub #22's. The pair is
  consolidated to the closure and the invariants that stay binding.
* **#5:** R2 marked as pushed. C2, the clean re-run of `6ac7a3e` + page-classification `f6c1aeb`, is next. The
  pilot limits have been unanswered since 10-08.
  * The sharing question (`data_samples/` holds the full text of the 15 documents; the two zips on the thread) went
    to the data owner on hub #16. C2's results wait for that answer before they replace `data_samples/`.
* **#6:** fixed on `test`, open until `v1.1.2-beta` (maintainer's call), with a closing comment drafted for the tag.
  * New open point: whether `CONVERTER_ID` moves from `json_to_md@1.1`. Only lines that hold cue syntax render
    differently, and keyword-extract pins the same id.
* **Checked here:** `tests/test_md_stress.py` and `tests/test_layout_md.py`, 77 passed.
* **Dev logs:** this header (the open issues, the releases, the `test` head); `digests/` and `plans/` of #3
  (consolidated), #5 and #6 (status after the push).

  Files delivered in chat.

## 2026-10-15 — #5: the clean re-run (C2) read, plans with labels in the image routed by page type
* **Job 7104676** (10-14 evening, an A40 node, 1 h 36 min) ran every stage on `6ac7a3e`, `01_tests` included (903 passed). Its results replaced `data_samples/` (`691f04f`). Every expectation was met but one:
  * quality moves 0; 29 lost-letter pages routed `ocr`; routes 1,952 / 434 / 128 as predicted;
  * stages 61 and 62 agree on all 533 non-digital pages (21 differed before page-classification's fix);
  * split letters 484 → 41; no small-caps split; CTX201703695's vertical headers whole (432 → 1);
  * headings: the false ones gone (5,892 → 827), but bold body-size section titles are not headings (CTX201202683 19, Docling 192): a follow-up (K4TEL).
* **What else it showed:**
  * the 6 DRAW_L header-only pages of CTX202000362 are excavation plans whose labels and title block are part of the image, routed `nlp` with only the running header;
  * ocr-postprocess peaks at 23.3 GB of GPU memory while scoring (`PPL_BATCH_LINES` 128, Qwen2.5-0.5B's vocabulary, logits copied up to three times), page-classification at 4.0 GB: over AMČR's shared 24 GB card;
  * ocr-postprocess bands 625 of the 1,981 born-digital pages `Trash` (tables and captions).
* **R3, plans with labels in the image (K4TEL: classify and OCR):**
  * `digital_report.furniture_only`; `route_page` routes a `digital` page whose only text is a running header or footer by a page type that carries text (`ocr`, or `htr` for handwriting); the category mapping in `_route_by_category`;
  * `/describe` asks page-classification about such pages by default (`service/api.py`; the spec's description);
  * over C2's reports: 1,946 / 434 / 134, only the 6 plans change.
* **Report and job:** `summary.md`'s Markdown columns say characters (`30_markdown` logs bytes); the near-miss text. The job's `OP_PPL_BATCH_LINES` sets ocr-postprocess's `PPL_BATCH_LINES`, to measure a smaller batch.
* **Docs:** both READMEs' route tables; the AMČR section's figure pages and bold titles; `data_samples/README.md` rewritten for C2.
* **Checks:** 924 passed, 3 skipped (11 new tests); ruff clean; fixtures and spec current; the job's dry runs with a stand-in ocr-postprocess.
* **Dev logs:**
  * `digests/5.digest.md`: a C2 section, the AMČR table updated, R3;
  * `plans/5.plan.md`: C2 and R3 done; E the release next; F ocr-postprocess's GPU and band; G bold titles.

  Files delivered in chat. Pushed as `993d33a` and released as `v1.1.2-beta` (`8358f90`). The log refresh `74169fd`,
  written against `6ac7a3e`, had put back #5's digest and plan of 10-14 and dropped this entry; restored here, with
  that refresh's facts kept (the release, hub #16, page-classification unreleased).


## 2026-10-15 (afternoon) — #5: the release's run (C3) read; ocr-postprocess out of GPU memory
* **Job 7108263** (13:39–15:09, an A30 node, 24 GB) ran every stage on `993d33a`, the code of `v1.1.2-beta`
  (`01_tests` 914 passed). K4TEL put its results in `data_samples/` (`14099ce`).
  * routes 1,946 / 434 / 134 as predicted: the 6 excavation plans of CTX202000362 went `nlp` → `ocr` (DRAW_L), and
    nothing else moved;
  * 569 pages classified in stage 61; stages 61 and 62 agree on all of them; no page type changed;
  * the Markdown is byte-identical to C2's, and the records differ only in their run stamps.
* **ocr-postprocess on 24 GB next to page-classification:**
  * 10 perplexity batches of 128 lines failed (1,280 lines in 6 documents, scored 99999). The service answered 200,
    and the stage read `ok`: only its paradata (`limits_applied`: `ppl_batch_lines`, `skipped`) said so;
  * page-classification took 4.0 GB, ocr-postprocess 20.1 GB at its peak; C2 on the A40 had no failed batch;
  * its log (shared later that day): 36 out-of-memory allocations, 10 of them fatal to their batch, each one more
    copy of a batch's logits (4.1–7.75 GiB at 128 lines) while the service held 14.4 GiB;
  * 155 lines lost their band, and one page band changed (CTX202200566 p. 3); no route.
* **Cluster-side:** `copy_results_to_data_samples.sh` copies a finished run into `data_samples/`:
  * all or nothing, after checking that each file is done, rc 0 or HTTP 200, parses, and holds no failed stage or
    failed perplexity batch;
  * `DRY_RUN`, `ALLOW_PARTIAL`; it warns on a run made by another code state, and leaves the README alone.

  Tested on fake run directories made from C2's and C3's samples; shellcheck clean. On C3, it refuses the 6
  reports with failed batches.
* **Docs:** `data_samples/README.md` for C3 (routes, the plans, the failed line scores). The `v1.1.2-beta` row
  in CONTRIBUTING now names R3, which the release notes also lack.
* **Dev logs:**
  * `digests/5.digest.md`: the status and a C3 section;
  * `plans/5.plan.md`: C3 done; E6 is stage 61 again with `OP_PPL_BATCH_LINES=32`; F gets the silent failed
    batch.

  Files delivered in chat.

## 2026-10-15 (evening) — #5: stage 61 at 32 lines a batch (C3b); ocr-postprocess's default 32
* **Job 7109859** (18:38–18:59, an A40) re-ran `61_describe_stages` on `9f584d6` with `OP_PPL_BATCH_LINES=32`.
  K4TEL put its reports in `data_samples/reports/describe/stages/` (`53fff01`).
  * No failed batch and no out-of-memory event (C3 at 128: 36, 10 fatal).
  * Routes 1,946 / 434 / 134, 625 `Trash` pages and no page band changed against C2 (an A40 at 128); 1 line of
    177,473 changed category.
  * ocr-postprocess peaked at 9.5 GB (23.3 GB at 128) and page-classification at 4.0 GB: 13.6 GB on a 24 GB
    card. Scoring took 374 s over the 15 PDFs (301 s at 128).
* **ocr-postprocess (K4TEL: change the default):** `PPL_BATCH_LINES` is 32 in its `tool_limits.py`,
  `.env.example` and service README, the three places its contract tests compare. Its batch pipeline keeps
  `[CLASSIFY].BATCH_SIZE` 128, and it ships with its next tag. 78 contract tests passed; delivered in chat.
* **Docs:**
  * `data_samples/README.md`: the two runs it holds; the failed line scores dropped;
  * `service/README.md`: the stages' GPU, and ocr-postprocess's time at 32 lines.
* **Dev logs:** `digests/5.digest.md` (status, a C3b section, the AMČR GPU row ✅); `plans/5.plan.md` (E6 done,
  E7 the comment, D's GPU budget, F updated). The cluster job's header names the service's default instead of
  128.

  Files delivered in chat, with the comment for the thread.

## 2026-10-18 — #5 round 2: bold titles as headings, unscored lines, the report's placeholders; v1.2.0-beta
* **G — bold section titles** (`api_util/digital_pdf.py`; the C2 follow-up): a bold body-size line that reads as a
  title is a heading one level below the size-based ones. The tests: ±6 % of the body size, ≥ 90 % of its
  characters bold (`DigitalLine.bold_share`, internal), 2–100 characters with a letter, no trailing `,` `;` or
  hyphen, no list marker, a run of at most two bold lines, and not the same bold text on three pages (the running
  lines of CTX201400303). New policy limit `BOLD_HEADING_MAX_SHARE` (0.25; 0 = off): the rule stands aside when
  bold body-size text is over it, which keeps `font_switch.pdf`'s output. New fixture `bold_titles.pdf`; the
  parity table, the xref test and the manifest know it; the 16 earlier fixtures are unchanged.
* **F — lines ocr-postprocess could not score** (`service/stages.py`): since its `v1.12.0-beta` such a line has
  perplexity 99999, reads `Trash` and is noted only in `limits_applied`. It now keeps the converter's
  `categ`/`quality_score`/`lang`, its page's `quality_score`/`quality_band` are recomputed from the scored lines
  (ocr-postprocess's own formula; the converter's values where none was), it leaves the report, and the stage is
  `partial` with the new `lines_unscored` (`error`, record not written, when nothing could be scored).
* **H — the report** (`summarize_quality`): `score`, `lang` and `lines_scored` count the lines the model judged
  (Clear/Noisy/Trash), not the pre-filter's `Non-text`/`Empty` (0.0, `N/A`). Routing is unchanged (`_judged`).
* **Docs:** `service/README.md` (stage statuses, the unscored lines, the GPU note, the quality fields, the
  limit), README (the settings table, the AMČR section's bold titles), `.env.example`, `PageQuality` and
  `StageOutcomeModel` descriptions.
* **Release `v1.2.0-beta`:** `para_config.txt`, `CITATION.cff`, the spec (compare: compatible), the CONTRIBUTING
  row. The tag waits for C4. The notes mention R3 once, which `v1.1.2-beta`'s notes left out.
* **Checks:** 938 passed, 4 skipped; ruff clean; `check_version` OK.
* **Cluster:** C4 is the samples job again in a fresh folder; `issue5_extras_job.sh` (new) checks nlp-enrich#42 on
  CTX201100348 and hub #72's rasteriser labels, PDF by PDF in parts of 40 pages.
* **Dev logs:** `{5}` (R4, C4), `{4}` (ready to close: W5 is nlp-enrich#42, W7 hub #22).

  Files delivered in chat, with the comments for #5 and #4.

## 2026-10-19 — #5: C4 read; the 10-19 export
* **C4** (`a4d3d4d`, the 15 PDFs on `v1.2.0-beta`): headings 827 → 1,217 against Docling's 1,597.
  - CTX201202683's titles are found (19 → 119); CTX201400303 stays under Docling (76/109).
  - CTX200802472 (235/190), CTX200914045 (62/47) and CTX202000362 (65/55) are now above it.
  - The rule stays on; `BOLD_HEADING_MAX_SHARE=0` would switch it off.
  - Routes 1,946 / 434 / 134 and the flags unchanged.
* **F and H not exercised:** C4's services were ocr-postprocess 1.11.0-beta and page-classification 1.9.3-beta (every stage `ok`, no `lines_unscored`). They wait for a run on `v1.12.0-beta`/`v1.9.4-beta`.
* **`600cd59`:** the issue exports of 10-19 (#4 closed, its export dropped; #5 with the 10-18 comment). `{4}` marked closed.
* **Dev logs:** `{5}` (C4), `{4}` (closed).

  The #5 comment drafted in chat; it says `v1.2.0-beta` came out before C4.

## 2026-10-19 (evening) — v1.2.1-beta: the service README as a runbook (atrium-project#77)
* **`service/README.md`** gets the five runbook sections of the hub's outline:
  - Start: the published image first;
  - Models and caches: none; LibreOffice for DOC/XLS; the two stages of `/describe`; Docling only in a local build;
  - a "What to do" column on all ten error rows;
  - Partial results: `needs_ocr`, `reacquire_pages`, stage statuses;
  - Known limits: headings without a layout model; boxes only for PDF; lost-letter pages; unruled tables; uploads held in memory.

  The hub's `tools/runbook_check.py` passes for this repository.
* **Why now:** AMČR's "production-runnable by 31 October" for `/reformat`; an operator starts from this README.
* **Release `v1.2.1-beta`:** no code change. `para_config.txt`, `CITATION.cff`, the spec (version only;
  compatible), the CONTRIBUTING row.

  Files delivered in chat.

## 2026-10-21 — The adopted owner commits in the pin tests (atrium-project#82)
* `tests/test_vendored_reader_parity.py`: `ADOPTED` names atrium-ocr-postprocess `2464756…` (first released in
  `v1.9.0-beta`), the commit whose `text_formats.py` has the pinned digest; the comment naming `6707320` is gone.
  `tests/test_vendored_teitok_parity.py`: `ADOPTED` names atrium-nlp-enrich `6726124…` (`v1.1.0-beta`). Each file
  tests that `ADOPTED` is a full commit SHA.
* `CONTRIBUTING.md`: the re-vendor bullet follows the hub's `docs/shared_components.md`.
  `.github/production-image.json`: the `_comment` says where the pins live.
* Every pinned file matches its owner at the adopted commit (the hub's `tools/ci/vendored_pins.py`, prepared for
  para-drift's `vendored-parity` job; it lands after motyc's OK on #82).
* **Checks:** the two parity modules pass.

## 2026-10-21 (round 2) — The agent-skill branch gets a skill of its own (atrium-project#77 C)
* The branch carried llm-enrich's skill. Removed: its client, its LLM modules and config, its frontend and its
  samples (12 files). New: `SKILL.md` (`atrium-digital-convert`), the client `scripts/atrium_convert.py`
  (`/reformat`, `/describe`, `--seed`, `--markdown`, `--out-dir`; the 502 rule; usage errors exit 1),
  `scripts/server.sh` (the release image named by `para_config.txt`, built from the checkout when it cannot be
  pulled; `--local` in `venv-dc`; waits for `/ready`), three samples from `tests/fixtures/digital/make_fixtures.py`,
  the branch README, and `service/README.md` as this repo's runbook minus what the branch trims.
* **Checks:** the client against a local server on the three samples (text layers, `/describe` routes, the
  refusals 415 and 422 `source_digest_mismatch`, unreachable → 2); the hub's skill-validate steps 1–4a; the drift
  check aligned. Delivered as `atrium-digital-convert-agent-skill.zip`, not pushed.

## 2026-10-21 (round 3) — Closed pairs removed; the old plan references named; the TEITOK adoption prepared
* **Dev logs:** the pairs of the closed #2, #3, #4 and #6 are removed. #1's stays: `README.md`, `CONTRIBUTING.md`
  and `.github/production-image.json` cite its transfer manifest.
* `tests/test_digital_parity.py` and `api_util/digital_to_json.py` cited `agent_dev_logs/plans/10.plan.md` and
  `18.plan.md`, which are llm-enrich's plans from before the rename and were not carried over; they now say so
  (also on `agent-skill`).
* **The adoption of nlp-enrich's owner headers (atrium-project#82), prepared:** `api_util/teitok_read.py` and
  `api_util/flexiconv_convert.py` from nlp-enrich `477f68c`, `VENDORED` re-pinned, `ADOPTED` =
  `477f68c` / `v1.1.3-beta` (on `test` and `agent-skill`). Delivered as a separate archive, to push after
  nlp-enrich's `v1.1.3-beta` is released. `tests/test_vendored_teitok_parity.py`: 24 passed.

## 2026-10-22 (round 4) — Lost letters in the record, 250 MB, the release that certifies its images (#5, atrium-project#81, #79)
* **Why:** motyc on #5 (10-22): the default upload 250 MB, AMČR's setting, with 1.5 GB unverified; the 29
  damaged-text pages of CTX202000362 flagged `needs_ocr` in the record itself, with a reason and a consistent
  `text_layer`, and a regression test for the OCR hand-off; keep sample-derived outputs private. On
  atrium-project#81 (10-22): a release certifies its `-api` image by digest, promotion waits for the probe, shown
  here first; one issue per failing scheduled lane. On atrium-project#79: the README restructuring continues here.
* **Lost letters:** `assess_page` flags a `digital` page whose body words lose a letter to U+FFFD at
  `ROUTE_DAMAGED_WORD_SHARE` (0.05) or more: `needs_ocr`, the reason with the damaged words, `lost_letters`, so
  `text_layer_of` gives `garbled`, as for the other flagged pages. The count (`damaged_body_words`, body text only)
  moved to `digital_ir.py`, so the record and `/describe` use one. `route_page` keeps such a `garbled` page on
  `ocr` whatever its page type (5 of the 29 are drawings or photos). Tests: the `unmapped.pdf` fixture's page 2
  flagged and in `atrium_document.ocr_handoff_pages()`, not below the share; a running header that loses a letter
  flags nothing; four tests that pinned the old behaviour flipped; the docs that said "the record keeps such a page
  `digital`" rewritten; `openapi.json` regenerated (one description).
* **250 MB:** `tool_limits.py`, `.env.example`, both READMEs, `tools/samples_report.py` and its test.
* **#81:** `release.yml` runs the image job (`docker-tool.reusable.yml@v1`, `release-gate: true`), needs it, writes
  and attaches `images.json` (+ `.sha256`) and puts the digests in the notes; a dispatch input
  `simulate-probe-failure`. `docker.yml` lost its tag and `release:` triggers. The demonstration: a dispatched dry
  run with the input (nothing published), one without (green), then the `v1.2.2-beta` tag. Needs the hub's new
  `v1`. `scheduled-smoke.yml` reports through the hub's lane action.
* **#79:** README 655 → 112 lines on the skeleton; `docs/usage.md`, `configuration.md`, `how-it-works.md`,
  `reference/` (formats, markdown, paradata), `evaluation/` (the AMČR samples, the benchmark), `development.md`;
  headings plain in every Markdown file; the hub's `plans/79.digital-convert_relocation_map.md`. `docs_check`: OK.
* **atrium-project#82:** the rollback check's three files (`25cc2a8^`: the copies and the pins of nlp-enrich
  `6726124` / `v1.1.0-beta`) are prepared for a temporary branch; they match the owner at that commit.
* **v1.2.2-beta prepared:** `para_config.txt`, `CITATION.cff`, `service/openapi.json`, the runbook's example, the
  CONTRIBUTING row. Re-vendored `atrium_vocab.py` and its two tests (atrium-project#51).
* **#5, sharing:** later sample runs stay off the repository (`data_samples/README.md`); their results reach the
  thread as counts. The chunking question is answered there, not built. Dev logs `{5}` updated.
* **Checks:** 949 passed, 4 skipped; `ruff`; `check_version.py`; `workflow_lint.py` against the new hub and
  actionlint; `make_fixtures.py --verify`.

## 2026-10-25 — The ORCID and the licence wording (atrium-project#13, #6); a link into nlp-enrich's new docs
* **Shared modules (hub re-vendor, atrium-project#13, #6, #79):** `atrium_rocrate.py` writes David Novák's
  correct ORCID (`0000-0001-6592-6291`) as a tool creator in every crate; `atrium_document.schema.json` describes
  `provenance.license*` as calculated from the components, not the output's licence (descriptions only, no
  `POST_FREEZE_CHANGES` entry); an `atrium_vocab.py` comment names page-classification's new categories page.
  `service/openapi.json` regenerated: description-only, and the `x-atrium-record-schema` digest.
* **`CITATION.cff`:** the ORCID corrected; each author's affiliation in its ROR name (Charles University;
  Czech Academy of Sciences, Institute of Archaeology, Prague). Authors unchanged until they confirm (#13).
* **atrium-project#79:** `docs/reference/markdown.md` links nlp-enrich's TEITOK page in its new `docs/`.
* **atrium-project#81:** this repository's dispatched dry runs (one with `simulate-probe-failure`) are the
  demonstration the other five wait for; the comment of 10-22 cited a run that had not been made.
* **Checks:** 948 passed, 3 skipped; OpenAPI check current.


## 2026-10-25 (evening) — CONTRIBUTING links the two checklists; the documentation check in CI (atrium-project#79, #81)
* **CONTRIBUTING (atrium-project#79, #81):** the "Repository Documentation Management" section links the
  hub's documentation style guide and `ci_policy.md#changing-ci`, the questions a new or changed CI check
  answers, as the hub's CONTRIBUTING template does. Nothing else in the file changed.
* **The documentation check in CI (atrium-project#79 E):** Workflow Policy Lint runs the hub's
  `tools/docs_check.py` over this repository, advisory until the newcomer review, from the pin to the hub commit
  that carries it (atrium-project#72 step B). It passes today.
* **Quick start:** every endpoint, field, flag and sample file it shows exists at `v1.2.2-beta`, the release it
  names (a static check; running it needs Docker and the Hugging Face Hub or LINDAT).


## 2026-10-25 (night) — The hub's reusables by commit (atrium-project#72)
* **Hub by commit (atrium-project#72 E.4):** every hub reusable caller (8) and hub-action step (1) runs at
  `@18f06680dfb6…  # v1`; `para-drift` and `workflow-lint` read the hub at the same `hub-ref`, and the lint has
  `require-sha-pins: true`, so a caller or action left at `@v1` fails it. A hub change reaches this repository only
  through a pin move (`scripts/pin_hub_reusables.py` in the hub).
* **The documentation check (atrium-project#79 E)** comes with this hub commit: Workflow Policy Lint now runs
  `docs_check.py` over this repository, advisory.

---
_Timeline index refreshed 2026-09-26 (AMČR baseline entry and header); earlier 2026-09-07 against live `test`/`main` HEAD, the `CONTRIBUTING.md` changelog table, and
open-issue state via the GitHub API; header and the 2026-09-24 entries refreshed 2026-09-24 against `test` `122915c`, then `c1ad762`, and after the push against `08dff48` (with the 09-07 → 09-17 gap filled). Nothing removed from the issues themselves (per hub #29); this file is a
derived reading aid in `agent_dev_logs/`._

## 2026-10-26 — Triage (atrium-project): the README's SSHOMP record; #5's last step
* **README** ("Where it fits in ATRIUM"): links the SSH Open Marketplace record `jGxgQI`, created on 10-24
  (atrium-project#4); the hub's workflow page names it in its **Record** row too.
* **#5:** both asks are released (`v1.2.2-beta`) and chunking waits for after the pilot; what is owed is C5's routing
  counts. For it, a CPU job (delivered in chat, cluster-side like the samples job) compares the new run's
  `61_describe_stages/` with C4's reports in `data_samples/reports/describe/stages/` and writes counts only. Tested
  here on a modified copy of C4: the 29 `digital` → `garbled` pages and a stage's `partial` with `lines_unscored`
  are counted. Dev logs `{5}` updated.

## 2026-10-26 — atrium-project#72: the command line gives what the service gives (`v1.3.0-beta`, prepared)
* **Gap closed:** the CLI had no counterpart of `/describe` and wrote no Markdown in one step. `digital_to_json.py`
  now takes `--describe [PATH]` (`--stages`, `--classify-pages`, `--no-text`, the stage URLs) and `--markdown [PATH]`;
  both run the new FastAPI-free `service/describe.py`, which `/describe` and `/reformat` call too (the stage loop,
  the adoption guard, the Markdown view, `reader_info`). `doc_to_visual_md.py` decides by content (`sniff()`), so it
  takes all eight kinds, not only `.pdf`/`.docx`.
* **Kept apart, documented:** Docling (CLI, local build), flexiconv (CLI adapter), paradata as a file vs a
  `CreateAction`. `tests/test_cli_service_parity.py` pins record, Markdown and assessment parity.
* **Citation:** the schema reference goes back to 1.0 (2026-09-25) with the hub's authors (atrium-project#13).
* README, `docs/usage.md`, `docs/configuration.md`, `docs/reference/markdown.md`, `service/README.md` refreshed;
  the spec changes only its version; `production-image.json` lists `service/describe.py`.

## 2026-10-28 — Documentation review: the licence label, no decorative emoji (atrium-project#79, #6)

* `docs/reference/paradata.md`: "Licence of a record" becomes "The licence label of a record", with the wording agreed
  on 22 October in atrium-project#6 (`provenance.license` summarises the components a run used; it is not the licence
  of the record).
* `service/README.md`: the `HOST` warning takes the runbook template's `> **Note:**` form, without the emoji;
  CONTRIBUTING's footer ©.
* No release (documentation only); it rides the next tag. `docs_check.py` and `runbook_check.py` OK.

## 2026-10-28 — v1.4.0-beta: the command line and the service end alike (atrium-project#72, #77)

* **How it was checked:** a scratch harness (not committed) ran `digital_to_json.main()` and `/reformat` /
  `/describe` on the same files: PDF, DOCX, ODT, RTF, DOC, XLSX, ODS and XLS made with LibreOffice, a name with
  diacritics and spaces, an empty file, a broken package; `docx_page_breaks` in all three modes; no seed, a seed, a
  mismatched digest, an unreadable record, a newer schema, an invalid inherited record; the record alone, with
  Markdown, and `/describe` with no stage, one and both (`tools/stage_stub.py`), both `classify_pages` values, with
  and without the text. 240 cases. The record, the Markdown and the assessment were already equal in every
  successful case; the edges were not.
* **Fixed (CLI):** an empty file is `corrupt`, exit 4 (it was `unsupported`, exit 3); a `--document-json` record
  that cannot be opened is `invalid_record`, exit 3 (a `JSONDecodeError` or `ValueError` traceback), checked in the
  service's order (empty file, record, digest); an inherited record that does not validate is accreted onto with a
  warning and written (the CLI raised at its gate; the service answers 200 with `document_json_schema_error`).
  `d2j.open_record`, `d2j.inherited_schema_problem` and `d2j.gate` serve both.
* **Fixed (service):** the paradata's `config` is `d2j.run_config`'s (`input`, `markdown`, `describe`, plus the
  service's `endpoint`), and its counts are the CLI's (`document_json`, `markdown`, `describe_json`; it said
  `json`). `/describe` closes the run after the assessment, as the CLI's `--describe` run does.
* **After:** only `endpoint` differs (documented). `tests/test_cli_service_parity.py` pins the refusals, the
  inherited invalid record and the paradata.
* **Seen, not changed:** a baseline whose `pages` is not a list (`"pages": "x"`) makes the hub's
  `atrium_document.merge_block` raise `AttributeError`: a 500 from the service, a traceback from the CLI. The fix
  belongs to the hub's canonical module (a type check before the merge, as `invalid_record`).
* **Docs:** `docs/usage.md`'s new section "The command line and the service" (every input and setting, the same
  or why not); the exit codes; `docs/configuration.md`'s limits row (`MAX_PAGES` applies to both, `MAX_UPLOAD_MB`
  in the CLI's shared reader too); the README's Quick start (`--describe` with stages adopts their writes); the
  service README's input check and its link to the table; this log's flexiconv blocker marked resolved.
* **Release:** v1.4.0-beta in `CITATION.cff` (2026-10-28), `para_config.txt`, the regenerated spec; CONTRIBUTING
  row.

## 2026-10-29 (evening) — v1.4.1-beta: a record that cannot be added to is refused, from both entry points (atrium-project#72)

* **Shared modules** (re-vendored from the hub with `scripts/revendor_shared.sh`): `atrium_document.py` raises
  `InvalidRecordError` when a list block the merge adds rows to is not a list of objects, before anything is written,
  and `service/atrium_service.py` answers it with 422 `invalid_record`. Here that is `pages` and `lines`: the case
  "seen, not changed" in the 10-28 entry above, now fixed where it belongs. The spec's registry text names the case,
  and the `invalid_record` row of `service/README.md` names `pages` and `lines`.
* **CLI:** `digital_to_json.main` turns `InvalidRecordError` into exit 3 `invalid_record`, as the service's 422;
  `--help`'s epilogue, the module docstring, `digital_ir.EXIT_CODES`' comment, `docs/usage.md` (the exit codes and a
  parity-table row) and the service README's step 4 say so. `tests/test_cli_service_parity.py` gains two cases
  (`pages` a string, `lines` an object), which failed with the `AttributeError` before the fix.
* **v1.4.0-beta's notes** say an invalid inherited record "is added to with a warning". That holds unless a list block
  is not a list, which crashed; recorded here and in v1.4.1-beta's notes, not by editing the published release (the
  maintainer's call, atrium-project#72).
* **CI:** the hub's workflows are pinned to the commit that carries the modules (the maintainer's pin move; the Trivy
  database retry of `b07090f` is already in).
* **Release:** v1.4.1-beta in `CITATION.cff`, `para_config.txt`, the spec's version; CONTRIBUTING row; the service
  README's version example.
* **Checks:** 970 passed, 3 skipped; pre-commit clean.

## 2026-11-02 — flexiconv v0.3.11, declared MIT (atrium-project#6)

* **Re-vendored:** `requirements_flexiconv.txt` from nlp-enrich (the v0.3.11 pin); its digest in
  `tests/test_vendored_teitok_parity.py`. `ADOPTED` names the nlp-enrich commit once that is pushed.
* **`para_config.txt`:** `flexiconv = MIT`; README and `docs/usage.md` follow.
* **The calculated licence:** `docs/reference/paradata.md`'s "licence label of a record" becomes "The components a
  record lists", without "a record says MIT"; `how-it-works.md` and the runbook follow (motyc, 10-29).
* **Checks:** 971 passed, 4 skipped; with flexiconv v0.3.11, 973 passed, 2 skipped, as with v0.3.10.

## 2026-11-02 — atrium-project#79 phase F, tool round: the docs for each kind of reader

Documentation only; no code, test or configuration change.
* **F3:** `docs/development.md` § Working records is the one Markdown pointer into `agent_dev_logs/`; other pages cite
  the issue. CONTRIBUTING's documentation table follows the hub template.
* **F4:** the opening is about 70 words; the former-name history moved to `docs/development.md`; the documentation map is grouped by reader.
* **F5:** the runbook follows the template's order, with "At a glance" under Start and "Shutdown behaviour"; tracker
  shorthand and version history are out of its running text. The error table's columns read Meaning and What to do.
* **F6/F7:** task headings and a task list on `docs/usage.md`; "In short" on `evaluation/{amcr-samples,benchmark}`.
* **Map:** the hub's `agent_dev_logs/plans/79.F-relocation_map.md` § atrium-digital-convert (every moved block, corrected facts,
  renamed anchors).
* **Checks:** `docs_check` and `runbook_check` pass; 971 passed, 4 skipped, as at the head.

## 2026-11-02 — Para-drift red after the flexiconv pin: `ADOPTED` moved

* The `Verify Vendored Copies Against Their Owners` job checks nlp-enrich out at `ADOPTED["commit"]`, still
  `477f68c`, so the re-vendored `requirements_flexiconv.txt` (v0.3.11) did not match it. `ADOPTED` now names
  nlp-enrich `ba81709` (the pin's commit) and `v1.3.2-beta`, the release that will first carry it.
* **Checks:** `tests/test_vendored_teitok_parity.py` 24 passed against nlp-enrich fetched at `ba81709`, as the job does.

## 2026-11-03 — What the green CI runs on the 11-02 `test` head hid (atrium-project, CI audit)

* **uvicorn gets the configured log level:** `uvicorn.run(…, log_level=…)` in `service/api.py`. Under `LOG_LEVEL=WARNING` uvicorn still logged its start-up lines and the access log, and the hub's probe, which read only the service's own format, reported none.
* **pre-commit:** ruff v0.4.4 → v0.15.18, with `ruff-check` (the tree passes unchanged).
* **`scheduled-smoke.yml`:** installs Tesseract (`tesseract-ocr tesseract-ocr-ces`) and `requirements_docmd.txt`, and a flexiconv install failure now fails the lane (no `|| echo`).
* **Checks:** 971 passed, 4 skipped, as at the head; started with `LOG_LEVEL=WARNING`, no INFO line (10 before).
* **Open:** `main` is red until `test` is merged into it: its para-drift still runs `055cc21`, before the `ADOPTED` fix.

## 2026-11-03 — v1.4.2-beta

* **Version:** v1.4.1-beta → v1.4.2-beta in `para_config.txt`, `CITATION.cff`, `service/openapi.json`, the version examples in `docs/usage.md` and `service/README.md`. `CITATION.cff` `date-released` 2026-11-03.
* **CONTRIBUTING.md:** the release row. It covers the 11-02 licence wording (atrium-project#6), the documentation
  round (#79) and the 11-03 CI fixes, with the hub's workflows pinned to `6a10787` (the pin sweep, committed
  before this one).

## 2026-11-03 (evening) — The hub pin moves again

* **Hub pin:** the callers move to the hub commit that turns the build cache off on tags (a tag run cannot read
  the `test` caches, and its export took minutes) and lists each CRITICAL and HIGH finding in the scan summary.
  No file of this repository changes otherwise.

## 2026-11-04 — v1.4.3-beta prepared: no licence asserted on a crate (atrium-project#6)

* **Shared modules (atrium-project#6, step 1 of the rights proposal; re-vendored from the hub, byte-identical):**
  * `atrium_rocrate.py`: a document or run crate's root `license` names `#no-licence-asserted`, a contextual
    entity that asserts nothing (the rights depend on the source and on AMČR's permission). The calculated
    licence is no longer exported as the crate's. A fragment carries no licence entity; `--wrap` gives its stub
    root `#no-licence-asserted`.
  * `atrium_document.py` and the schema: a record marks its calculated `provenance.license` with
    `provenance.license_basis: "calculated"` (declared, optional, `calculated` only; registered in
    `tests/test_schema_freeze.py`). `service/openapi.json` carries the new record schema.
  * `para_licenses.py`: the notes list the components and say that no output licence is asserted; the
    "Effective output license is X, the most restrictive among N" sentence is gone.
  * Tests: `tests/test_atrium_rocrate.py`, `tests/test_document_originators.py`, `tests/test_schema_freeze.py`.
* **Docs:** `docs/reference/paradata.md` says the record marks the calculated field.
* **Version v1.4.3-beta** (prepared, not tagged): `para_config.txt`, `CITATION.cff` (`date-released` 2026-11-04), `service/openapi.json`, the version examples in `service/README.md`, `docs/usage.md`; the `CONTRIBUTING.md` row.
* **Yours:** push the hub first and move `v1` to it; then, in this repository, run
  `python3 scripts/pin_hub_reusables.py --sha <that commit>` from the hub so the pins and these copies land in one
  commit (para-drift compares them with the hub at the pin); then tag.
* **Checks:** the suite on Python 3.11 with `requirements-test.txt` (the release lane, no torch): 980 passed, 4 skipped; `tests/test_openapi_contract.py` 12 of 12 against the app; `check_version.py --tag` agrees; the shared selftests pass; ruff clean.

## 2026-11-04 (after the push) — v1.4.3-beta: no release run was created

* The tag `v1.4.3-beta` is at `c4587c1`, but its push created no event, so `release.yml` never ran and there is no
  release. The `test` push of the same commit created none either; the `main` push ran, and every run is green,
  para-drift included.
* A dispatch of `release.yml` is the dry run and publishes nothing. **To publish:** an admin deletes `v1.4.3-beta`
  (the `v*` ruleset refuses everyone else; GitHub logs the bypass) and pushes it again at `c4587c1`, on its own. A
  push that carries more than three tags creates no tag events.

## 2026-11-04 (later) — v1.4.4-beta prepared: v1.4.3-beta released under the next number

* **Why:** v1.4.3-beta was tagged but not released: its tag push created no workflow run (a dispatch of `release.yml` is only a dry run). The maintainer's decision: release the same code as v1.4.4-beta
  rather than repair the v1.4.3-beta tag (the `v*` ruleset lets only an admin move or delete it).
* **Version v1.4.4-beta** (prepared, not tagged): `para_config.txt`, `CITATION.cff`, `service/openapi.json` (version only), `service/README.md`, `docs/usage.md`; the `CONTRIBUTING.md` row. No code changes against v1.4.3-beta.
* **Hub:** the CVE gate now runs once more after a 30 s pause, and the report-only scan's retry waits 30 s
  (atrium-project#81). Both reach this repository with the pin sweep committed with this version.
* **Yours:** push the hub and move `v1`; here, `python3 scripts/pin_hub_reusables.py --sha <v1>` from the hub, committed
  with these files; push `test`; then push the tag `v1.4.4-beta` on its own.

## 2026-11-04 (afternoon) — The pilot release out; records and comments aligned

* **Released:** v1.4.4-beta (11:03Z, release run 41817612617), the pilot release (atrium-project#77). v1.4.3-beta stays a tag without a release; its CONTRIBUTING row now says so.
* **#6 wording:** `digital_born/README.md`, `requirements_digital.txt` and `digital_born/probe_pdf_geometry.py` call `provenance.license` a calculated label, not the output's licence, and no longer say it goes to catalogue export as one.
* **Records:** the header names the open issue (#5) and the pilot release.

## 2026-11-05 — A document type for PDF pages: a plan (page-classification#58)

* **New:** `plans/decision_models.plan.md`. This repository's part of the decision-model plan anchored on
  page-classification#58.
* **The work:** an opt-in `document-type` stage for `/describe` and the CLI.
  * A decision model reads each rendered page (pypdfium2) with its text and layout counts.
  * It answers a group (6) and a type (32), from AMČR's heslář `dokument_typ` (41 terms; the 9 data-only ones are
    left out). The document gets one answer of its own.
* **Where answers go:** the report only. `route_page()`, the default stage set and the record do not change, until a
  `document-type` scheme is agreed with AMČR and atrium-project#71 grants a field.
* **Evaluation:** on the 15 AMČR PDFs, counts only.
  * Gold: the catalogue type per document, and 300 annotated pages.
  * Inputs compared: text only, image only, and both.
* Not pushed: files delivered in chat.

## 2026-11-06 — v1.4.5-beta prepared: the batch image starts Galaxy's job script (atrium-project#66)

* **Why:** Galaxy starts a tool's container as `docker run … IMAGE /bin/sh tool_script.sh` in the job's working
  directory. The old relative ENTRYPOINT passed `/bin/sh` to the program as an argument (exit 2) and failed outside `/app`.
* **Change:** the hub-canonical `container_entrypoint.py` and its shared test, vendored by `revendor_shared.sh`; the
  ENTRYPOINT names the program by its absolute path: `digital` and `digital-docling` → `/app/api_util/digital_to_json.py`. Arguments still go to the program; a first argument
  naming `sh`, `bash`, `dash`, `python` or `python3` runs as given. The positional input is safe: only interpreters run, an executable PDF is still converted.
  `tests/test_batch_entrypoint.py` pins the stages; `ruff.toml` excludes the two vendored files from formatting.
* **Version v1.4.5-beta** (prepared, not tagged): `CITATION.cff`, `para_config.txt`, `service/openapi.json`, the version
  examples in the docs; the `CONTRIBUTING.md` row; a paragraph on the entry point in `docs/usage.md`.
* **Yours:** push the hub commit with `container_entrypoint.py` and move `v1`; here, `python3 ../atrium-project/scripts/pin_hub_reusables.py --sha <v1>` committed with these files (para-drift checks the copy only at a pin that has it); push `test`; then `python3 ../atrium-project/scripts/tag_release.py v1.4.5-beta`, which tags the pushed HEAD only and pushes that one tag.

## 2026-11-06 (evening) — #8: the document-type list v0, generated (atrium-project#83)

* **Read:** the push of 16:55 (`6a93e5c`: `8.plan.md`, `8.digest.md`); #8, opened 16:38 under atrium-project#83;
  keyword-extract's `amcr_flat.json` (41 `dokument_typ` terms).
* **Written (not pushed):** `tools/build_document_types.py`, which writes `decisions/document_type.v0.json`, with
  `tests/test_document_types.py` (7).
  * 32 types in 6 groups, each with its `api.aiscr.cz` URI.
  * The 9 data-only types are derived from `broader` `HES-000217` and are not listed by hand.
  * Provenance: keyword-extract `24f9e6b` and the file's SHA-256.
  * The two questions in the wire format, with their digest.
* **Checked:**
  * the new tests with `test_env_contract.py`: 19 passed;
  * `--check` against the sibling checkout;
  * ruff;
  * the hub's image closure, unchanged.
* **Records:** the #8 export; `plans/8.plan.md` and `digests/8.digest.md`.
* **Yours:** push; the fixed #8 body and the comment for @DanaKriv (the catalogue types of the 15 PDFs, the annotators),
  delivered in chat.
* Not pushed: files delivered as per-repo zips.

## 2026-11-08 — #8: the type list v1, shared with keyword-extract (atrium-project#83)

* **Asked (K4TEL, in session):** the document type, from the archive system's list, is still a question for AMČR;
  keyword-extract asks it too, from the same list.
* **Written (not pushed):**
  * **`tools/build_document_types.py`** writes `decisions/document_type.v1.json`; v0 is removed (never run):
    * input-neutral questions ("this document"; the `text` group is "a written document");
    * `states` (`pdf_page`, `document_text`), the item each consumer puts in its state;
    * `shared_with: ["ufal/atrium-keyword-extract"]`;
    * the same 32 types, 6 groups and abstain option; digest `6c5e8abb…`; provenance keyword-extract `f450496`.
  * **Tests:** `tests/test_document_types.py` (9).
* **Checked:**
  * the full suite: 1,006 passed, 4 skipped;
  * `--check` against the sibling checkout: up to date;
  * ruff.
* **Records:** `plans/8.plan.md`, `digests/8.digest.md`.
* **Yours:** unpack and push. Then record this commit in keyword-extract's `ADOPTED` for the list: it stays `None`
  there until the commit exists.
* Not pushed: files delivered as per-repo archives.

## 2026-11-08 (round 2) — #8: the page image by default, the list v2, the CLI; v1.4.6-beta prepared (atrium-project#83)

* **Asked (K4TEL):** digital-convert can take both inputs but by default only the page image; keyword-extract only
  text. Fix the GHA failures; prepare a release for keyword-extract's pin.
* **CI on `2bb3f3c`:** everything green but API Meta-Contract. Its 504 is GitHub's: release downloads failed
  everywhere on 11-08, reproduced. Re-run it once they are back.
* **Written (not pushed):**
  * **The list:** `tools/build_document_types.py` writes `decisions/document_type.v2.json`, v1 removed.
    * `pdf_page`: the image always, the text on request; `group` + 32 types; digest `6c5e8abb…`, unchanged.
    * `document_text`: OCR text only; the 6 written types and `unspecified`; digest `34d45440…`.
    * Tests: `tests/test_document_types.py` (10).
  * **`tools/decide_documents.py`:**
    * pages and documents, image-only by default, `--with-text`;
    * `DECIDE_PAGES.csv`, `DECIDE_DOCS.csv`, a summary and paradata; gold scoring; `--resume`.
    * Tests: `tests/test_decide_documents.py` (9), on PDFs the tests write.
  * **The client:**
    * `decision_client.py` from page-classification `39a7bea` (`v1.13.0-beta`), pinned in
      `tests/test_vendored_decision_parity.py`;
    * `vendored-from` gains `atrium-page-classification`;
    * `ruff.toml`; `DECISION_*` under `NOT_PUBLISHED`; `decision_model` in `para_config.txt`.
  * **Version v1.4.6-beta:** `CITATION.cff`, `para_config.txt`, `service/openapi.json`, the version examples, the
    `CONTRIBUTING.md` row.
* **Checked:** the full suite; `check_version.py`; `build_document_types.py --check`; the pin test with
  page-classification at `39a7bea` beside it; ruff.
* **Records:** `plans/8.plan.md`, `digests/8.digest.md`.
* **Yours:**
  1. delete `decisions/document_type.v1.json`;
  2. push before keyword-extract;
  3. tag `v1.4.6-beta` once GitHub's release downloads work;
  4. then keyword-extract re-vendors v2.
* Not pushed: files delivered as per-repo archives.

## 2026-11-08 (round 3) — #8: review fixes; v1.4.7-beta prepared (atrium-project#83)

* **Asked (K4TEL):** the review's fixes to #8's tools, and a release in place of v1.4.6-beta.
* **v1.4.6-beta** is tagged on `427b690` and not released: every download from GitHub's release storage answered
  504, so the release job could not install Trivy and stopped before its CVE gate, with no finding. Tags are
  protected and never moved.
* **Written (not pushed):**
  * **`tools/decide_documents.py`:** `parser.error` for a threshold outside 0 to 1, a `--review-below` above
    `--accept-at` (`lane()` raised only at the first answer, after a paid call) and a `--doc-pages` outside 1 to 4
    (clamped, while the paradata recorded the value given). `run()` still clamps for programmatic callers.
  * **Docstrings** for the public functions of `tools/decide_documents.py` and `tools/build_document_types.py`.
  * **Tests:** `tests/test_decide_documents.py` (+12): the refusals (exit 2), thresholds in range and the recorded
    `--doc-pages`, and `--image-style`'s four wire forms.
  * **Docs:** `docs/usage.md`, "Document types for decision models (offline)": the list and its two views, both
    tools' options, the lanes, the outputs. A pointer in `README.md`; item 6 of the layout in
    `docs/development.md`.
  * **`.github/workflows/para-drift.yml`:** the comment said the drift job compares the copies with the owners'
    `test` head; the reusable compares them with the owner at the adopted commit. Comment only.
  * **Version v1.4.7-beta:** `CITATION.cff` (date kept), `para_config.txt`, `service/openapi.json`, the version
    examples. `CONTRIBUTING.md`: a v1.4.7-beta row, the v1.4.6-beta row marked tagged, not released (and given
    its missing Status cell).
* **Checked:**
  * the suite without `slow`: 1,031 passed, 3 skipped (flexiconv, Tesseract);
  * `check_version.py --tag v1.4.7-beta --require-tag`;
  * ruff; the hub's `docs_check.py`.
* **Yours:** re-pin the hub's reusables (Trivy from its ghcr.io image, the OpenAPI baseline through the GitHub API)
  in the same push; once its runs are green, tag `v1.4.7-beta`. keyword-extract's list pin names that release.
* Committed locally, not pushed.

## 2026-11-09 — #8: the document type from page images only; the list v3 (atrium-project#83)

* **Asked (K4TEL):** terms about a document's form and terms about its content are two groups, never mixed. This
  repository gets images and no text; keyword-extract gets text and no image, so it decides content only. The
  schemes are to suit a historical documentary archive.
* **Decided in session:** a written genre is asked of a document, from its first page images; a page gets its medium
  and, for a picture, its picture type. keyword-extract drops its document type.
* **Written (not pushed):**
  * **`tools/build_document_types.py` → `decisions/document_type.v3.json`** (v2 deleted, never run). `scope` says
    form, from page images only. Views: `pdf_page`, `group` + `image_type` (25 picture types and `unspecified`;
    digest `a7e3cf74…`); `pdf_document`, `group` + `document_type` (32; digest `6c5e8abb…`, v2's page questions).
    Both have `inputs.text: none`. `shared_with` is empty; `picture_groups` is new.
  * **`tools/decide_documents.py`:** `--with-text`, `--max-chars` and `_text_layer()` removed; `load_views()`; pages
    ask `pdf_page`, documents `pdf_document`; a `consistent` column; a written genre as a page's gold scores the
    group only (`type_rows`); a view that sends text is refused; the paradata records each view's digest and
    `inputs: images only`.
  * **Tests:** `tests/test_document_types.py`, `tests/test_decide_documents.py`.
  * **Docs:** `docs/usage.md` (the section), `docs/development.md` item 6, `README.md`.
* **Checked:** the full suite, 1,034 passed, 4 skipped; `build_document_types.py --check` against the sibling
  vocabulary (`810e7b7`, same SHA-256); ruff check and format.
* **Records:** `plans/8.plan.md`, `digests/8.digest.md`.
* **No release:** no repository pins the list now. page-classification's track 2 will need one with v3.
* Committed locally, not pushed; files delivered as per-repo archives.

## 2026-11-10 — flexiconv v0.3.12 (ufal/flexiconv#1, atrium-project#6)

* **Asked (K4TEL):** align the tools with the maintainer's 11-09 answer on ufal/flexiconv#1.
* **Re-vendored from nlp-enrich:** `requirements_flexiconv.txt` pins v0.3.12 (`5cfc483`). Its `pyproject.toml` now
  says MIT too, so `pip show` reports MIT. v0.3.12 writes the same TEITOK as v0.3.11 for every format this
  repository reads, so the shared fixtures stand; `teitok_read.py`, `flexiconv_convert.py` and `bbox_scale.py`
  are unchanged.
* **`tests/test_vendored_teitok_parity.py`:** the new digest of `requirements_flexiconv.txt`; `ADOPTED["release"]`
  is v1.3.5-beta. `ADOPTED["commit"]` still names `ba81709`.
* **`para_config.txt`:** the flexiconv comment drops "pyproject still says GPL" and points to flexiconv's
  CITATION.cff.
* **Header:** the hub pin is `4435ffb`, and the latest entry is this one.
* **Checked:** the suite with `requirements-test.txt` and the pinned flexiconv: 1,036 passed, 2 skipped (docling,
  Tesseract); the parity test 24 of 24, with the byte comparison against `../atrium-nlp-enrich`.
* **Yours:** commit nlp-enrich first; then set `ADOPTED["commit"]` here to that commit
  (`git -C ../atrium-nlp-enrich rev-parse HEAD`) in the same commit as these files. Otherwise para-drift's owner
  check stays red.
* **No release.** Files delivered as per-repo archives.

## 2026-11-11 — The output contract: this repository's part of doc-schema-v2 (atrium-project, issue to be opened)

* **Asked (K4TEL):** the logs after the meeting of 11 November (ARÚP's output contract,
  [meeting digest](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/digests/project_state_1111.md)):
  this repository's slice of the consolidated schema issue, #5 and #8 refreshed, superseded statements marked.
* **Decided in session:** plans only this round; the schema issue is not opened yet (placeholder name
  `doc-schema-v2`); page classification runs on every PDF and image, bundled with the ATR call; this repository's
  text-layer verdicts become a marker set of their own (`decode`, `decode_score`), and `categ` is ocr-postprocess's
  only.
* **Found:**
  * inputs are PDF and seven office formats (`KINDS`, `api_util/digital_to_json.py:312`): no images, no CSV or TXT;
  * `/describe` calls page-classification and ocr-postprocess when their URLs are set (`service/stages.py`); under
    the contract this repository calls no other tool (H11);
  * lines are numbered from 0 (`digital_ir.renumber_lines()`), their rows carry no `page_index`, and their
    `categ`/`quality_score` are decode verdicts, not text quality;
  * `source.sha256` comes from `sha256_file()`; `license_detail_for()` computes a licence (D2);
  * the vendored reader's `ODF_REPEAT_CAP` writes a `trimmed` note, which D13 turns into a refusal.
* **Written here (not pushed):**
  * **`plans/doc-schema-v2.plan.md`:** new; the fields written here, eight tasks with their code, the paradata, what
    it depends on (hub tasks, Q1, Q5), the superseded statements (closed issues' files listed, not edited), what is
    parked.
  * **`plans/5.plan.md`, `digests/5.digest.md`:** refreshed; C5 and closing are still what is left; `/describe`'s
    stage calls, `reacquire_pages`, F's unscored lines, C3's `skipped` note and the post-pilot chunking issue marked
    superseded.
  * **`plans/8.plan.md`, `digests/8.digest.md`:** parked during the pilot phase; the timing, the stage, `regenerable`
    and the list's SHA-256 marked superseded; the existing content kept as the record.
  * **`DEVLOG.md`:** the header (open issues, the starting set of the pilot phase, the latest entry) and this entry.
* **Not posted:** nothing on #5 or #8; the questions are in the hub plan's list (Q1, Q5).
* Plans only; no code changed. Files delivered as full files.

## 2026-11-12 — atrium-project#84: digital-convert becomes a docproc producer; #16 on `data_samples/`

* **Asked (K4TEL):** align the logs with ARÚP's output contract of 12 November (the .docx of that day, replacing the
  meeting document of 10 November) and with David Novák's comments of 11-12 (atrium-project#84 opened, #13, #16,
  #78); `test` fetched first (all seven working branches = `test`).
  Anchor: contract digest · [hub plan of #84](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md).
* **Decided in session:** the tool slices are named `plans/84.plan.md`; the translator keeps `amcr-fields.txt` as a
  documented example that nothing loads (no default list, D34); the hub's #84 plan carries a reply draft agreeing on
  points 1 and 2.
* **Found:**
  * the `ocr_text_layer` refusal (`api_util/digital_to_json.py:909`, called at 952) contradicts H12 ("never refuses a
    document");
  * `PDF_OBJECT_CAP` (`text_formats.py:2762-2850`) stops counting a page's objects at 20,000 and notes
    `pdf_objects_capped`: the page verdict then rests on a sample (H12);
  * no UserUnit, CropBox or `/Rotate` handling in `api_util/digital_pdf.py` (D28);
  * the hub's Galaxy test PDFs built from this repository are synthetic (`tests/fixtures/digital/make_fixtures.py`).
* **Written here (not pushed):**
  * **`plans/84.plan.md`** (was `plans/doc-schema-v2.plan.md`, rewritten): docproc with lines, verdicts and
    `needs_atr`; no refusal, no sampling; images skip it; the decode flag; one coordinate space; paradata per H14;
  * **`plans/5.plan.md`, `digests/5.digest.md`:** 11-12 sections: `data_samples/` not approved (atrium-project#16)
    and replaced by synthetic outputs; the 29 pages `needs_atr` in docproc's routing; the refusal superseded;
  * **`DEVLOG.md`:** the header and this entry.
* **Not posted:** nothing on GitHub; questions stay on the hub's list for the next meeting.
* Plans only; no code changed. Files delivered as full files.

## 2026-11-13 — atrium-project#84 round 2: docproc in place of the record

* **Asked (K4TEL):** adapt the tool repositories to the hub side of doc-schema-v2, on the re-vendored shared
  modules; every new or edited file delivered, the vendored ones excepted. Decided: adapt plus the tasks that need
  no docproc answer from ARÚP; windows as `split`, prompt budgets as `sampled`, every other cut fails (D13).
* **Done (local branch, delivered as an archive):** docproc 1.1 against the ATRIUM proposal schema (comment 1 plus asks 3 and 13); no refusal, pages routed `atr`; decode verdicts as line flags; paradata per H14.
* **Checked:** the full test suite; ruff; the regenerated spec; the local chain check (the docproc of a two-column PDF).
* **Detail and what is deferred:** `plans/doc-schema-v2.plan.md`, "Status — round 2". Hub: [plan of #84](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md).
* **Not posted; not pushed.**
* **Merged 11-14** as #10 (`a95a5bb`).

## 2026-11-13 — atrium-project#84 round 4: the push checked; #9 points 1–3

* **Asked (K4TEL):** fetch the pushed branches and the comments since 12 November, and bring the logs up to them, and make #9 points 1–3.
* **Found:** the push of 11-13 on `doc-schema-v2` left out the docproc writer, its schemas, `tools/docproc_proposal.py` and their test, and lacks the addendum's re-vendored shared files; `.github/production-image.json` did not declare the writer (the hub's image-closure test). Restored; then #9 points 1–3 (a page whose words lose letters is no longer sent to the ATR, `ROUTE_DAMAGED_WORD_SHARE` removed, `garbled` narrowed): 959 pass, ruff clean, the spec regenerated, the local chain passes.
* **Written here (not pushed):** `digests/9.digest.md`, `plans/9.plan.md` (new); `plans/doc-schema-v2.plan.md` (the round-1 text in place of the 11-11 one, the round-2 status, the push, #9, Q15); `plans/5.plan.md`, `digests/5.digest.md` (#5's lost-letters route superseded). This file: the round-2 entry of 11-13 and this one.
* **Detail:** `plans/doc-schema-v2.plan.md`, "Status — round 2"; hub: [plan of #84](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md).
* **Not posted; not pushed.**
* **Merged 11-14** as #10 (`a95a5bb`).

## 2026-11-14 — atrium-project#84 round 5: the PR's checks

* **Asked (K4TEL):** check the doc-schema-v2 PRs and fix their problems.
* **Found:** [atrium-digital-convert#10](https://github.com/ufal/atrium-digital-convert/pull/10) fails drift (the hub pin at `v1`) and api-contract (record major 1.0 → 2.0, no major version yet); check-drift (vendored): `tests/test_vendored_teitok_parity.py` named nlp-enrich `ba81709` (flexiconv v0.3.11) while `requirements_flexiconv.txt` pins v0.3.12; api-contract also reports `document_json` gone from `/describe` and `/reformat`.
* **Written here (not pushed):** the re-vendored `atrium_rocrate.py` and `tests/test_atrium_rocrate.py` (`#no-licence-asserted` on the crate root again), `tests/test_vendored_teitok_parity.py`, `digests/9.digest.md`; `plans/doc-schema-v2.plan.md`, "Status — PR".
* **Checked:** the full suite, 961 passed.
* **Next:** the pin commit after the hub's PR merges; the major version at the release. Hub: [plan of #84](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md), "Status — PRs".
* **Not posted; not pushed.**
* **Merged 11-14** as #10 (`a95a5bb`).

## 2026-11-14 (afternoon) — atrium-project#84 round 6: the rest of this repository's part

* **Asked (K4TEL):** complete the doc-schema-v2 update in every repository.
* **Done (local, not pushed):** `atrium_document.py`, its schema and `tests/test_document_originators.py` re-vendored: rows may carry `lines[].unit: "block"` (rule 5, written by ocr-postprocess only), and `quality_summary.lines` counts them as `block_units`. `v2.0.0-beta` as the unreleased version: `para_config.txt`, `CITATION.cff`, `service/openapi.json` (re-exported) and a CONTRIBUTING.md row marked Unreleased; api-contract passes with it; No object sampling (#84: "never samples"): `text_formats.py` re-vendored from ocr-postprocess, which judges a PDF page on all its objects; `PDF_OBJECT_CAP` gone from `tool_limits.py`, `.env.example` and the service README; `api_util/pdf_coverage.py`'s `IMAGE_CAP` gone; The reader pin (`tests/test_vendored_reader_parity.py`) carries the new digest; its `ADOPTED["commit"]` is set to ocr-postprocess's merge commit of #11 on `test` once it exists (a squash merge drops the branch commits); The hub's born-digital E2E lane now runs this image's `--docproc-out` and `/reformat` and builds the record with ocr-postprocess (atrium-project task 7).
* **Checked:** the full suite, 962 passed; the spec export; `compare` against the latest release: compatible at v2.0.0-beta.
* **Next:** the hub's second PR for #84, then the pins; then this PR. Hub: [plan of #84](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md), "Status — round 6".
* **Not posted; not pushed.**
* **Merged 11-14** as #10 (`a95a5bb`).

## 2026-11-14 (evening) — #9 points 4 and 5: visual and textual inputs

* **Asked (K4TEL):** route visually rich and textual inputs to different workflows: render the office documents,
  extract the contents of CSV and TXT. Decided with K4TEL: spreadsheets textual; CSV/TSV/JSON as they are; office
  documents as native text on rendered pages.
* **Done (local, not pushed):**
  * `api_util/office_render.py`, `api_util/render_place.py`; the text-only readers in `api_util/digital_text.py`;
  * the workflow registry in `api_util/digital_to_json.py`, with `--rendered-out` and the coverage rule;
  * `/reformat`'s `rendered` and `rendered_pdf`, and `/info`'s `workflows`;
  * `RENDER_TEXT_COVERAGE` and `MAX_LINE_CHARS`; `sourceFormat` `txt`/`csv`/`tsv`/`json` in the proposal;
  * fonts in the image; LibreOffice in the CI test job; six new fixtures;
  * `--docx-page-breaks` removed.
* **Checked:** the full suite with LibreOffice and without it (the rendering tests skip); records built from the
  new docprocs by ocr-postprocess's `build_record.py`.
* **Detail and the meeting items:** [`plans/9.plan.md`](plans/9.plan.md), "Status — 11-14".
* **Not posted; not pushed.**
* **Merged 11-15** as #11 (`35acca4`).

## 2026-11-15 — #9 round 2: the checks of #11

* **Asked (K4TEL):** read the checks of the `multiformat` PRs and make the next round.
* **Found:** one test red. Two LibreOffice renderings of `rich.docx` on the Ubuntu runner differed in bytes, not in
  layout: the parity test built one docproc from them.
* **Done (local, not pushed):**
  * the test checks the layout a rerun keeps, and the docs no longer promise a stable digest;
  * LibreOffice runs with `TZ=UTC`;
  * a real DOC test;
  * the `rendered_pdf` size note in the service README.
* **Checked:** the suite with LibreOffice and without it.
* **Detail:** [`plans/9.plan.md`](plans/9.plan.md), "Status — round 2".
* **Not posted; not pushed.**
* **Merged 11-15** as #11 (`35acca4`).

## 2026-11-16 — atrium-project#84 round 7: one coordinate space, empty pages

* **Asked (K4TEL):** close the doc-schema-v2 gaps left at the `test` heads, against ARÚP's contract of 12 November.
* **Found:** pdfplumber applies `/Rotate` but measures from the MediaBox and ignores the CropBox; its own `page.cropbox`
  is wrong on pages rotated 180 or 270 with an offset box (probed against pdfium's rendering). A blank PDF page was
  `none`, so one blank verso sent a whole born-digital document to the ATR.
* **Done (local, not pushed):**
  * D28: `digital_ir.PageFrame` maps the reader's boxes onto the displayed page (CropBox top-left, after `/Rotate`,
    1/72 inch × UserUnit) when the docproc is written; `userUnit` written when it is not 1. Internals unchanged;
  * D29: a text-less PDF page whose 50 dpi render has no pixel darker than 250 is `blank` and routed `empty`; any mark
    keeps it `none`; the threshold is the paradata parameter `blank_page`;
  * the proposal schema: routing `forced`/`forced_reason` (ask 5), the page's `pixelRatio` (ask 10);
  * `blank_page.pdf` in the fixtures; `tests/test_docproc_coordinates.py` checks every box against pdfium's ink on
    rotated, cropped and offset pages; README, how-it-works, schemas README, CONTRIBUTING.
* **Checked:** the full suite (1029 passed); the local chain with ocr-postprocess's merge.
* **Detail:** `plans/doc-schema-v2.plan.md`, "Status — round 7"; hub: [plan of #84](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md).
* **Not posted; not pushed.**
* **Merged 11-16** as #12 (`93a3afa`).

## 2026-11-16 (night) — atrium-project#84 round 8: the meeting's follow-ups

* **Asked (K4TEL):** the follow-ups of #84 that the meeting decided and need no outside answer; per-repository archives.
* **Written here (not pushed):** decode verdicts apart (`decode:garbled`, `decode:inverted`, `decode_score`, no band); `/describe` in the record's names (`needs_atr`), its `quality` ocr-postprocess's only and a `decode` check beside it; the stages read the siblings' new names. 1028 passed.
* **Detail:** `plans/doc-schema-v2.plan.md`, "Status — the meeting's follow-ups"; hub: [plan of #84](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/84.plan.md), "Status — round 8 (implemented)".
* **Not posted; not pushed.**
* **Merged 11-16** as #13 (`0307c60`).

## 2026-11-16 (night, later) — atrium-digital-convert#13's checks

* **Found:** `test_the_assessment_is_the_same_from_the_cli_and_from_describe[minimal.docx]` failed on CI: the CLI's
  and `/describe`'s `reader.rendering.sha512` differed, as two LibreOffice renderings can (11-15).
* **Written here (not pushed):** the test compares the reader without that per-run digest and checks each side
  names a SHA-512; with a digest forced to differ per run, the old test fails and the new one passes.
* **Not posted; not pushed.**
* **Merged 11-16** as #13 (`0307c60`).

## 2026-11-19 — #9: every cell of a sheet (motyc, 11-18)

* **Asked:** motyc on #9 (11-18): spreadsheets keep every non-empty cell, numbers and dates in the form the sheet
  displays them, as the CSV path does; PPTX and ODP need no change. K4TEL (11-19): LibreOffice displays an XLSX or
  XLS, in cs-CZ.
* **Written here (not pushed):**
  * `text_formats.py` re-vendored from ocr-postprocess (an ODS keeps every cell as displayed), with its pins;
  * `api_util/digital_legacy.py`: an XLSX or XLS is converted to ODS, its profile set to `SPREADSHEET_LOCALE`
    (cs-CZ). `digital_to_json`: the dispatch, the `spreadsheet_locale` parameter, and LibreOffice's version for a
    conversion. `digital_text` no longer reads an XLSX directly;
  * `sample.xlsx` fixture; tests (an ODS without LibreOffice, the plumbing and the profile's locale through the fake,
    `dependency_missing`, the real conversion of `sample.xlsx`); CI installs `libreoffice-calc`;
  * docs: README, `docs/reference/formats.md`, `paradata.md`, `how-it-works.md`, the service README, configuration,
    CONTRIBUTING.
* **Checked:** the suite with LibreOffice and without it; the probe and `sample.xlsx` through the CLI (paradata:
  `spreadsheet_locale: cs-CZ`, LibreOffice 24.2.7.2).
* **Detail:** `plans/9.plan.md`, "Status — 11-19".
* **Not posted; not pushed.**
* **Merged 11-19** as #14 (`60a9d12`).

## 2026-11-19 — atrium-project#16: the AMČR samples replaced (#15)

* **Asked (motyc, atrium-project#16, 11-18):** replace the copies of AMČR documents and their outputs in
  `data_samples/` with synthetic samples; the git history can stay.
* **Merged 11-19** as #15 (`88137dd`): `data_samples/` holds three invented PDFs (`CTX000000004`–`006`), their
  generator `data_samples/pdf/make_synthetic_pdfs.py`, and their docproc, Markdown and reports, regenerated with the
  current code (page-classification `1.9.10-beta`, ocr-postprocess `1.12.1-beta`); each of the 17 pages gets the
  verdict it was built for. K4TEL's answer on atrium-project#16 (11:43).

## 2026-11-19 (round) — the threads since 16 November, Ronald's answers, the pilot dates

* **Asked (K4TEL):** the log round of 11-19: `test` heads, open issues' threads and the ARÚP issues they link.
* **Fetched:** `test` = `main` = `88137dd`; the hub `a7e440b`, `v1` = `02cbd01`.
* **Found:**
  * #9: motyc's last gap (every cell, 11-18) merged as #14 and answered by K4TEL (11-19 11:19); the export's 11-16
    comment refreshed to its edited text (16:45). Closing is motyc's.
  * #5: motyc's comment of 11-10 20:45 (OK to close after the meeting), missed by the earlier refreshes; the samples
    replaced (#15).
  * Ronald's answers (aiscr-docs-pipeline#17, 11-17): page categories not sent to the ATR; per-page forcing only in
    the open variant; the ATR's text-layer fast path measures the MediaBox without `/Rotate`, so a rotated or cropped
    mixed document fails the merge in ocr-postprocess until the open variant. aiscr-docs-pipeline#5 (this step)
    still describes ALTO and `/convert`: a meeting question.
  * `scheduled-smoke.yml` (weekly) is a scheduled run the agreement of 11-12 drops (atrium-project#40).
* **Written here:** the export of #9; `digests/9.digest.md`, `plans/9.plan.md`; `digests/5.digest.md`,
  `plans/5.plan.md` (the generator's real path); `plans/doc-schema-v2.plan.md` ("Status — 11-19"); the hub links
  `doc-schema-v2.*` → `84.*`; `Merged` lines on the entries of 11-13 to 11-19; this header. Removed: the pairs of #2,
  #3, #4 and #6 (closed; nothing outside the logs cites them).
* **Next:** #9 and #5 closed by motyc; the release batch with `v2.0.0-beta` (atrium-project#77); the CI-trigger PR
  (atrium-project#40).
* Logs only; no code changed. Files delivered as full files.

## 2026-11-22 — atrium-project#79: documentation and CI triggers, merged as #16

* **Merged 11-22** as #16 (`9e336f7`), squash: this repository's documentation round for atrium-project#79 and the CI
  trigger change of atrium-project#40. Its last commit re-pinned the hub reusables to `fbffe25` (`v1`, the merge of
  atrium-project#93), so Workflow Policy Lint now refuses a branch push and a schedule outside `codeql` and
  `security`.
* **Checked after the merge:** the merged pull request's `docker.yml` run (its `closed` event) passed on the new
  reusable. `docs_check.py` and `runbook_check.py` pass on `test`.
* **Not yet in effect:** GitHub reads `schedule:` and `dependabot.yml` from the default branch, `main`, which still
  has the old workflows: `scheduled-smoke.yml` keep their schedules there, and Dependabot its version updates, until
  `test` is merged into it with the 2.0.0-beta release batch (atrium-project#77).
* **Follow-ups the PR left:** the `service/stages.py` docstring still describes the old 99999/`partial` handling; a
  `docker-compose.yaml` comment shows the removed `--document-json-out`; the command line's `--classify-pages` takes
  `needs_ocr`, while the service's default is `needs_atr`.
* **Detail:** hub [plan of #79](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/79.plan.md),
  "Where it stands — 2026-11-22";
  [plan of #40](https://github.com/ufal/atrium-project/blob/test/agent_dev_logs/plans/40.plan.md).
* Logs only; not pushed.

## 2026-11-24 → 2026-11-25 — v2.0.0-beta release prep (#17): the office route, samples

* **PR #17** (`v2-beta-prep` → `test`, head `3737cb2`), release prep with #9's last decisions:
  * `/describe` calls no other tool: `service/stages.py`, `tools/stage_stub.py`, the stage fields, flags and
    settings removed (`772a523`, `fc992ee`).
  * A DOCX's text in full: equations, SmartArt and chart text (`772a523`; `objects.docx`, `b931d06`).
  * An office document never goes to the ATR (`RENDER_TEXT_COVERAGE` gone); every page's routing says `graphics`
    and `tables` (proposal ask 14); `/reformat` returns `rendered_pdf` when a page shows graphics; `scan_page.pdf`
    is the mixed fixture (`73c0f6e`).
  * Samples made with this version: the light and Docling docproc, the `/reformat` and `/describe` reports
    (`73c0f6e`, `3737cb2`); the 1.x-stage `/describe` reports removed (`4a6a841`).
* **Checked 11-25:** CI green on #17. Regenerated at the head, the light docproc is byte-identical, the reports and
  Markdown the same (paradata aside), and all six docproc samples pass the proposal schema. The hub's born-digital
  lane, replayed on `3737cb2` with hub `814cb7e`: 13 CLI cases, the mixed stand-in and 5 service cases pass.
* **Route question with ARÚP** ([#84](https://github.com/ufal/atrium-project/issues/84), K4TEL 11-24, updated 11-25): page-classification also on the
  pages with graphics, and whether AMČR stores the rendered PDF (`rendered-pdf`, `stored: false` today). Until then
  the agreed route.
* **Written here (not pushed):** the docs the source changes left stale: README (the `rendered_pdf` row, the
  office-page limit), `service/README.md` (`rendered`), the OpenAPI description (docproc, not the record), the CLI,
  test and fixture docstrings, the Dockerfile's Docling example, `tools/samples_report.py` (reads 1.x runs).
* **Open:** text inside a picture pasted into an office document is not read.
* Logs only; not pushed.

## 2026-11-27 — atrium-project#84: the non-A options prepared (ARÚP's answers pending)

* **3b:** `assess_page` routes a rendered office page `atr` when it has no running text (`digital_ir.running_text`: no line outside furniture, footnotes, tables and object text) and shows an object: graphics (`page_graphics`), a table or object text (`DigitalLine.object_text`, set for chart, SmartArt and text-box lines in `digital_docx`). Vector paths alone do not count (R2); ODT/RTF only with no line and a picture (R3). `text_layer_of` keeps a rendered page's census.
* **6c and 4b:** `build_docproc` writes `page`, `route`, `text_layer` only; `graphics_pages()` moved to `digital_ir`; `/reformat` returns `graphics_pages`, the CLI writes `--graphics-pages-out`. `tools/docproc_proposal.py` drops ask 14; the regenerated proposal schema equals the pre-#17 one.
* **5b:** `rendered_pdf_read()`; `/reformat` hands the PDF over and names it, stored, when read; the CLI writes it with `--rendered-out` only then and names it only when written (R5, a NOTE otherwise); the `rendered` form field is gone; `/describe` (parked) is not extended.
* **Fixtures:** `scan_page.docx` page 2 is a scan with its caption in an anchored text box (R8); `objects_pages.docx` (picture, table, chart, empty page under a ruled header with a logo, running text). New tests for 3b, R2, R3 (an ODT converted at test time) and R5.
* **Checked:** 1038 passed (1032 at the pristine `test` head), with LibreOffice; openapi regenerated; ruff clean; the hub's lane replayed locally.
* **Shared:** the re-vendored `atrium_paradata.py` (`name_only`, `start --config-name`, `RENDERED_PDF_DISTRIBUTION`), `atrium_document.schema.json` (H3 descriptions: the forced pages and the pages showing graphics) and `atrium_rocrate.py` (a docstring), byte-identical to the hub's; the pin moves to the hub's squash commit before the PR opens.
* **Not in the PR:** the committed samples, regenerated from the merged code before the tags.
* The change is `atrium-digital-convert.decisions-84.zip`, these logs `atrium-digital-convert.agent_dev_logs.zip`.
* Logs only; not pushed.

## 2026-11-27 (evening) — atrium-project#84: ARÚP's answers, #18 adjusted

* **ARÚP (comment 7, motyc 16:25):** 1(c), 2(b), 3(b) pictures only, 4(b) with the rule in `parameters`, 5(a) named
  and not stored, 6(c) with `figure` blocks.
* **Decision 3:** `_reason_picture_only`: a rendered office page is `atr` when it has no line outside its header and
  footer and shows a picture (`page_graphics` > 0), DOCX, DOC, ODT and RTF alike. `running_text`,
  `DigitalLine.object_text` and the DOCX object-text marking go.
* **Decision 6:** `page_pictures()`; `build_docproc` writes one `figure` block per picture or drawing (`bbox`, no
  `lines`, no `imageRef`), on both engines. Drawings are boxed on the rendering from their DOCX size; one without a
  match keeps no box and is counted in `parameters.figures_without_box`. `graphics_pages`, `--graphics-pages-out` and
  the `/describe` override go. The proposal schema no longer requires `imageRef` (Ronald's answer 12).
* **Decision 5:** `rendered-pdf` named for every office document, `stored: false`; handed over when the ATR or
  page-classification reads it (a forced page or a figure block).
* **Decision 1:** `run_config` without `input`; `bench_compare.py` names its manifest, gold, predictions and reports
  as file entries.
* **Fixtures:** `scan_page.docx` page 2 a picture only again; `objects_pages.docx` asserts that table-, chart- and
  text-box-only pages stay `text-layer`.
* The change is `atrium-digital-convert.decisions-84.zip` (deliverables `answers-84/`), these logs
  `atrium-digital-convert.agent_dev_logs.zip`.
* **Verified:** 1048 passed, 8 skipped; the light samples regenerated with Python 3.11 (`figure` blocks on the photo,
  plan and scan pages, no `graphics`/`tables` in the routing, `config` without the file name; the Markdown
  unchanged); the hub lane's fixtures through the CLI and `/reformat`.
* Not pushed.

## 2026-11-28 — atrium-project#84: merged, v2.0.0-beta released

* **Merged:** #17 (release prep, `0d090be`, 11-25) and #18 (`ff556fa`, 11-28: ARÚP's answers, decisions 1, 3, 5, 6),
  squash. Before the merge #18 was re-pinned to the hub's `ff0a8ea` (`v1`, atrium-project#95's merge; 10 references)
  and got its samples.
* **Released:** `v2.0.0-beta` on `27f94a5` (#18 plus `CITATION.cff` `date-released: 2026-11-28`), published 11:52 UTC,
  immutable, "Record Schema 2.0 update of `atrium_document`", the curated notes above the generated part. Release run
  46141418199 green: tests, smoke, build and push with Trivy, the CVE gate and the promotion to the scanned digest,
  the OpenAPI checks, the assets (`images.json`, `openapi.json`). `main` = `test` = the tag; `CITATION.cff`,
  `service/openapi.json` and `para_config.txt` say 2.0.0-beta.
* **Samples:** the Docling docprocs of `CTX000000004`–`6` made again on the cluster (3, 4 and 0 `figure` blocks, no
  routing keys); the light docprocs and the service reports are those of 11-27 (made here, same code).
* **#9:** points 2 and 5 are settled by ARÚP's answers and released; the comment promised on 11-25 is drafted (posted
  by K4TEL), then the close (`digests/9.digest.md`).
* **Not yet, in the hub:** both E2E lanes on the `2.0.0-beta` images; `doc-schema-v2`'s tag, asked of motyc on
  atrium-project#84.
* Logs only; not pushed.

## 2026-11-28 (later) — atrium-project#84 / #10: the check after v2.0.0-beta

* **Asked (K4TEL):** after the release, crucial problems in the code and docs; the command line and the service
  aligned once more on record 2.0 and paradata 3.0; `agent-skill` aligned with `test`.
* **Found and changed:** `README.md`'s limits still said an office document never goes to the ATR,
  against ARÚP's 3(b), the README's own route section and the released `_reason_picture_only`. The vendored TEITOK
  writer sample was atrium-nlp-enrich's `afc5aaf` copy, older than its v2.0.0-beta sample (the sibling check failed
  locally; CI skips it): re-vendored from `328da74`, pins updated.
* **The command line and the service:** no divergence found in what they write. `test_cli_service_parity.py` now also
  compares their paradata: parameters, inputs and outputs by name, SHA-512 and `stored` (the rendered PDF named, not
  stored, on both), components, limits.
* **Left as is:** the parked `/describe` still returns its development dict (record-shaped, never stored); removing
  it is a breaking API change for a parked endpoint.
* **Tests:** 1052 passed, 8 skipped; coverage 74.1 % (floor 61).
* **Pushed (11-29):** #19 (`v2-beta-post` → `test`) and #20 (`agent-skill-v2-beta` → `agent-skill`), with the hub's
  atrium-project#96 (atrium-project#84); #20 got a follow-up commit for the deletions the first one missed. The
  `gh-pages` card is deployed. CI: checks green on the first commits, but #19's `build / test`, which failed on an
  Ubuntu mirror outage (`python3-uno`) before any test ran and was re-run.

## 2026-11-29 — #8: the document types for decision models re-based on record 2.0 (atrium-project#83, parked)

* **Asked (K4TEL):** adapt the DM issue and command line to record 2.0 and paradata 3.0, with better JSON schemas for
  the answers; inputs: PDF, office files and images; then align them with atrium-project#84's decisions (motyc,
  comment 7). Parked: nothing asked of ARÚP or ARÚB, nothing run.
* **Changed:**
  * `decisions/document_type.v4.json` replaces v3 (`tools/build_document_types.py`): the set layout, its source by
    SHA-512, option URIs, and a `figure` view; `decisions/question_set.schema.json`, `decisions/answers.schema.json`,
    three examples, `tests/test_decision_schemas.py`.
  * `tools/decide_documents.py`: PDFs, office files (the converter's LibreOffice rendering, named `rendered-pdf`, not
    stored, decision 5) and images; figures cropped from the rendering by the box of the blocks
    `atrium_page_selection.FIGURE_TYPES` counts, in either producer's docproc (decisions 3, 6); answers per view (the
    `doc_id` with the original's file name and SHA-512, `page_index`, block id; no run data); the CSVs rebuilt from
    them; fail-fast per document, `--resume`.
  * Paradata: `config` only what shaped the answers (`served_on` moved to the summary); every file by name and
    SHA-512; `parameters.selection`; a document longer than `--doc-pages` a `sampled` note in `limits`.
  * `docs/reference/parked.md`, `docs/development.md` and CONTRIBUTING's Unreleased row.
* **Tests:** 59 DM tests; the suite (`-m "not slow" --cov`) 1073 passed, 7 skipped, coverage 74.7 % (floor 61); ruff
  0.15.18 check and format clean; `build_document_types.py --check` clean.
* **Left as is:** `decision_client.py` (byte-identical); an image's EXIF rotation is not applied (read as stored).
* **Not pushed;** no release. The files and the rewritten issue body delivered for review.
* **Addendum, after the review of the pushed branch (`dm-v2-beta`, PR #21):** `--doc-ids` (`file,doc_id`) names
  the documents, since a record never takes its `doc_id` from a file name; without it, the stem. A missing row, a
  file listed twice, an empty `doc_id`, two originals with one `doc_id` (or, under the CSV, one file name) exit 2
  before any request. `--resume` and the docproc lookup (`<doc_id>`, then the stem, glob characters escaped) use the
  `doc_id`; the tables gain a `doc_id` column and join the gold on the original's stem; the CSV is a paradata input
  and `parameters.doc_id` says how the ids were given. 69 DM tests (10 new); the suite here 999 passed, 24 skipped
  (optional dependencies absent), coverage 69.7 % (floor 61); ruff 0.15.18 clean; `--check` clean. Not pushed.

## 2026-11-30 — #5 three text repairs; atrium-project#6, #16, #22, #67, #83, #84, #14

* **#5:** the light engine reads a glyph painted twice or more once (text shadows, fake bold: "HHoossttiivviiccee",
  "Národní Národní"), joins letter-spaced captions and labels ("F 1 2 - ř ez R 0 3"), and reads unruled tables of
  three or more columns row by row (`api_util/digital_pdf.py`); `DigitalDocument.overprinted_glyphs`; the paradata
  `parameters.overprint` and `overprinted_glyphs`; `tests/test_digital_text_repairs.py` (22);
  `docs/evaluation/amcr-samples.md`.
* **atrium-project#6:** `LICENSE` holder UFAL; the comments in `requirements_digital*.txt`, the `Dockerfile` and
  `digital_born/probe_pdf_geometry.py` no longer describe the calculated licence record 2.0 removed.
* **atrium-project#16:** `.gitattributes` keeps `agent_dev_logs/` out of the release archives.
* **atrium-project#22:** `docs/evaluation/benchmark.md` links the hub's DU note.
* **atrium-project#67 R7 / #83:** `.dockerignore` leaves `decision_client.py` and `decisions/` out of the image.
* **atrium-project#84:** `atrium_paradata.py` (file names `<run_id>-<8 hex>_<program>.json`), `docs/reference/paradata.md`.
* **atrium-project#14:** `.coveragerc` floor 70 (the test lane measured 74.46 % on 11-29).
* **Tests:** the suite (`-m "not slow" --cov`, Python 3.13 with the service's packages) 1105 passed, 7 skipped,
  coverage 75.09 % (floor 70); ruff check and format clean; `tools/docs_check.py` OK; `image_closure.py` clean.
* **Not pushed;** no release. Per-PR archives with their descriptions delivered.

## 2026-12-01 — #22 (`v2-beta-fix`): the limits follow the repairs

* `README.md` and `service/README.md` list only what #5's repairs leave: two-column unruled tables, footnotes, and
  Docling's own table cells.
* `docs/reference/markdown.md`: the two real hub scans the profile table measured are named no more (they left the
  hub with atrium-project#16); a synthetic scan's row is added.
* **Not pushed.**

## 2026-12-01 (later) — #22: a flaky parity check made deterministic

* `build / test` failed on #22's docs-only head in `test_the_paradata_name_the_same_run_on_both_sides[rich.docx]`
  (CI only: it needs LibreOffice). The test compared the `rendered-pdf` SHA-512 of two separate LibreOffice
  renderings, whose bytes differ from run to run (atrium-project#84, 11-15); the docproc SHA-512 matched.
  `tests/test_cli_service_parity.py`: `_distributions()` compares a re-rendered PDF by name and `stored`, after
  checking each run names it by a SHA-512; a new deterministic test covers the comparison.
* **Not pushed;** delivered with the v2.0.1-beta archive (A2).

## 2026-12-01 (A2) — #22: v2.0.1-beta

* Built on `1340da6`, the re-pin commit that points the hub's reusables at `v1` = `8d0742d`
  (atrium-project#98).
* `CITATION.cff` 2.0.1-beta, `date-released` 2026-12-02 (the planned tag day); `para_config.txt` `v2.0.1-beta`;
  `service/openapi.json` re-exported (`info.version` only).
* `CONTRIBUTING.md`: the Unreleased row is now v2.0.1-beta, with #5's repairs and this PR's smaller changes
  added; its parity sentence follows the fix above.
* **Checks:** the suite (`-m "not slow" --cov`) 1106 passed, 7 skipped, coverage 75.09 % (floor 70); `check_version.py
  --tag v2.0.1-beta --require-tag` OK; the hub's `workflow_lint.py` OK.
* **Not pushed.**

## 2026-12-02 — v2.0.1-beta, round 5: DOCX tables and the furniture check fail closed; samples made again

* **The 2.1.0 work folded into v2.0.1-beta** (decided 12-01): the D13 sweep's digital-convert findings (27, 35).
  Implemented by a delegated agent, reviewed here.
* **27:** a body table whose rows (or, without `w:tblGrid`, cells) python-docx cannot read raises
  `DigitalInputError("corrupt")`. Not as briefed for header, footer and note tables: `Table.rows` raises for every
  one of them (those parts are parsed with plain lxml), so they are read cell by cell as header, footer or note
  lines; their text was dropped before. Kept here.
* **35:** a page whose only text is its running header or footer, and whose image coverage cannot be measured, is
  `none` (`DigitalPage.image_coverage_error`, the reason names the failed check). The OCR-layer census still fails
  open without pypdfium2: open, for a decision (it would route every page with text).
* **Samples:** `CTX000000004`'s light docproc and three Markdown files made again with this version (the
  letter-spaced caption on page 4 is joined); the six service reports (`/reformat`, `/describe`) made again through
  the app, so their paradata say v2.0.1-beta. The Docling docproc stays v2.0.0-beta's (no Docling here);
  `data_samples/README.md` says so.
* **Docs (here, earlier today):** `docs/reference/licences.md`; README fixture command and counts, Docling on a CPU,
  PDF coordinates moved to `docs/reference/formats.md`, the benchmark marked as after the pilot. **CI:** `max-skips:
  23` in `docker.yml` and `release.yml`; the release's test job installs LibreOffice; `security.yml` lost its dead
  `release:` trigger.
* **Checks:** the suite 1111 passed, 7 skipped, coverage 75.18 % (floor 70); ruff clean.
* **Not pushed.**

* `date-released` is 2026-12-03, the planned tag day (was 2026-12-02).

## 2026-12-03 — atrium-project#84: the OCR-layer census fails closed (`v2-beta-d13`)

* **The open item of round 5:** `digital_pdf._census()` returned "no invisible text" without pypdfium2, for a PDF
  it could not open and for a page it could not read, so every such page with words became `digital`. Now:
  `missing_dependency("pypdfium2")` (exit 2, 501); `_open_error()` for a PDF pypdfium2 cannot open (exit 4, 422);
  `corrupt` when pypdfium2 and pdfplumber count different pages; a page whose census fails is `none` with
  `DigitalPage.census_error`, and `digital_to_json._reason_census()` names it in `needs_ocr_reason`.
* **Tests:** `tests/test_digital_to_json.py`: no pypdfium2 (exit 2), an unopenable PDF (exit 4), a page-count
  mismatch, a page whose census fails; the furniture-only test's unreadable-PDF case now fails only that check's
  own open. The four new tests fail on v2.0.1-beta.
* **Docs:** `docs/reference/formats.md`, `service/README.md` (501); the CONTRIBUTING row for the next release.
* **Not pushed.**

## 2026-12-04 — #5, #9; atrium-project#84: docs follow v2; the locale tested

* **Asked (the user, 12-03):** close what the audit of the open issues found (atrium-project#67 as the umbrella).
* **Changed:** `docs/evaluation/amcr-samples.md` (the 1.x runs' `/describe`, `ROUTE_DAMAGED_WORD_SHARE` and
  `ROUTE_TRASH_SHARE` as past, and what v2 does); `docs/reference/paradata.md` (`overprint`, `overprinted_glyphs`,
  `blank_page`); `docs/usage.md` and README (pypdfium2 beside LibreOffice); `/describe` marked parked in
  `docker.yml` and `docker-compose.yaml`; the vendored `atrium_limits.py`; the CONTRIBUTING `v2.0.2-beta` row.
* **Tests:** `test_an_xlsx_runs_paradata_name_the_locale_it_was_read_in` (#9; runs LibreOffice). 1115 passed.
* **Not pushed.**

## 2026-12-04 — v2.0.2-beta prepared

* **Asked (the user, 12-04):** release notes for the tools ready to tag, and the version bump.
* **Merged before it:** #24 and #26 (the `v2-beta-d13` round and the audit round).
* **Changed:** `CITATION.cff` (`2.0.2-beta`, 2026-12-04), `para_config.txt`, `service/openapi.json`
  re-exported (the version only). The CONTRIBUTING `v2.0.2-beta` row: the audit round's text had gone into the
  Status column; it now follows the d13 text in Highlights, and Status is empty, as for a released row.
* **Samples:** `data_samples/reports/` made again (`/reformat`, `/describe`); only their run data differ. The light
  docprocs made again are byte-identical, so they stay.
* **Checks:** `check_version.py --tag v2.0.2-beta --require-tag` passes; the fast suite passes.
* **Not pushed.**

## 2026-12-06 — the research split: Docling, the direct converters and the decision-model tools leave `test`

* **Asked (the user, 12-04):** the default branches carry the production tool only; experimental code and docs
  live on a `research` branch in every tool repository (motyc on atrium-keyword-extract#2, `7411504181`; the user,
  `7411736657`). Here: the calls of ATR and other tools, the decision models, the research tools and Docling.
* **Moved to `research`:**
  * the ATR/OCR tool calls: `api_util/pdf_to_md.py` (Tesseract, `--ocr`), `api_util/docx_to_md.py`,
    `requirements_docmd.txt`, `doc_to_visual_md.py --legacy/--ocr`, the smoke lane's Tesseract install, their tests;
  * the decision models (#8, atrium-project#83): `decision_client.py`, `decisions/`, `tools/decide_documents.py`,
    `tools/build_document_types.py`, their tests and the parity pin, `DECISION_*`, the `decision_model` row,
    `parked.md`'s section;
  * the research tools: `tools/samples_report.py`, `bench_compare.py`, `eval_metrics.py`, `sample_stratify.py`,
    `docs/evaluation/benchmark.md`, `digital_born/`, their tests;
  * Docling: `api_util/digital_docling.py`, `requirements_digital_docling.txt`, the `digital-docling` target and
    compose profile, `--engine` (both command lines), `DOCLING_ARTIFACTS_PATH`, its `para_config.txt` rows, the
    dependabot entry, `data_samples/docproc/docling/`.
* **Deprecated, stays:** `POST /describe` (`deprecated: true` in the spec), `--describe`/`--no-text`,
  `digital_report.py`, `service/describe.py`, `data_samples/reports/describe/`; removed at the next major.
* **Stays:** `/reformat`, the light engine, the Markdown renderers, `doc_to_visual_md.py` (JSON route only), the
  flexiconv adapter, `scripts/detail_budget.py`, `tools/docproc_proposal.py`, `docs/evaluation/amcr-samples.md`. The
  paradata keep `engine: light`.
* **Shared:** the hub pin `0ba471d`; `atrium_document.schema.json`, `atrium_rocrate.py`, `tests/test_atrium_rocrate.py`
  re-vendored (atrium-project#104); `service/openapi.json` re-exported (the deprecation; this service returns no
  record, so the schema does not reach the spec).
* **Docs:** README, usage, configuration, how-it-works, development, the references (formats, licences, markdown,
  paradata, parked), the service README, `data_samples/README.md`, `docs/evaluation/amcr-samples.md`, CONTRIBUTING
  (the `research` row and section; the `v2.1.0-beta` row); plan 8's status.
* **CI:** `max-skips` 23 → 18: the decision-model, document-type and Tesseract tests that skipped are gone.
* **Branch:** `research` is cut from `test` before this pull request merges; afterwards it takes fixes from `test`
  file by file, never by merge or rebase.
* **Not pushed.**

## 2026-12-06 — before 2.1.0-beta: a resurrected test removed, the moved parts named with their links

* **Asked (the user, 12-06):** review `test`, `main` and `research` and close the gaps before 2.1.0-beta; `research`
  never tracks `test` and takes the files `test` updated by name at each tag release.
* **Found:** `test` = `main` = `ed89a87`, a merge of an older, unrelated history (`7d3aa7b`, root `904923f`) into
  `test` and `main`, pushed without a pull request. Its only change to the tree brings back
  `test_a_strict_run_accepts_an_amcr_seed_and_stamps_the_run`, which #10 (record 2.0) removed and which fails:
  `convert()` has no `strict`. `research` (`e2953a4`) is synced from `6dcca4c` and lost no file.
* **Fixed:** the test is removed again; `tests/test_digital_to_json.py` equals `6dcca4c`'s. Merging this pull request
  gives `test` a checked commit for the tag. The extra history stays: nothing is force-pushed.
* **Docs:** the README's "On the `research` branch" section names every moved part with a link;
  `data_samples/README.md` names the Docling docprocs; the `v2.1.0-beta` row links the branch; CONTRIBUTING's research
  section says how it is synced.
* **Logs:** Status lines in plans and digests 5, 8 and 9; a note in `doc-schema-v2.plan.md` (the engine is light only).
* **The sync at each tag:** the pull request carries this repository's script, rehearsed with this branch standing in
  for `v2.1.0-beta`.
* **Not pushed.**

## 2026-12-07 — #5, #9: the user's answers before the meeting with Dana (12-08)

* **Decided (the user, 12-07):**
  * **Office documents:** the field reports uploaded to AMČR now are office documents, and this repository has met
    only invented ones, so real samples are needed: the formats in use and about 15 reports, kept private. Asked
    through David Novák.
  * **Limits:** originals over 3,500 pages are unrealistic; `MAX_UPLOAD_MB` stays at 250. Open: `MAX_PAGES` is
    2,000, so a report of 2,001–3,500 pages is refused today.
  * **Missing Czech letters:** search matters; how often it happens is asked of Dana before a remedy is chosen.
* **Drafted for the meeting:** plans drawn as vectors (asked of David too), text inside pictures and office
  documents in detail. PDFs OCR'd before upload go to David instead. After the user's review, also: how often
  letters are lost and pages are rotated or cropped, and how typical the reports read by the ATR in full are.
* **Posted (the user, 12-07):** the questions for Dana at 19:36
  ([comment](https://github.com/ufal/atrium-digital-convert/issues/5#issuecomment-7493760158)); the list for David on
  atrium-project#84 at 19:44.
* **Found:** `docs/evaluation/amcr-samples.md` names the removed `OCR_LAYER_DOCUMENT_SHARE` (line 24), and its counts
  on lines 20–22 are the 1.x results re-sorted, not a v2 run; both are fixed with the re-run of the 15 PDFs.
* **Logs:** Status lines in plans 5 and 9; "Where it stands — 2026-12-07" in 5.
* **Not pushed.**

## 2026-12-09 — #5: Dana's review of the samples (12-08), for 2.1.0-beta

* **Asked (the user, 12-08/09):** Dana's notes on the demo samples (4 PDFs, private) and the meeting's answers:
  one photo is one picture; no logos or backgrounds as pictures (a 3 % floor, a 90 % ceiling); images closer than
  10 pt merged on every page; text inside pictures kept only when long and not a batch of letters and numbers, a
  figure-only page keeping its three longest lines; doubled letters of a shadowed font fixed with a note in the
  output; only the damaged pages re-read, a page losing letters among them; tables low priority; PDFs only.
* **Found:** each raster of 24 pt or more was its own figure, a PDF's vector drawings were only counted, text inside
  pictures was never filtered, `_overprints` missed shadows offset by more than half a narrow letter and left no
  note in the docproc, and lost-letter pages stayed `digital` (#9 point 3).
* **Built:** `api_util/digital_graphics.py` (members, groups, drawing sheets, repeats, sizes; the text rule),
  called from `extract_pdf` after the furniture passes, so a picture never decides a page's text layer; the shadow
  and letter-pair rules in `_overprints` and `_undouble`, with `DigitalLine.repairs`; the lost-letter rule in
  `assess_page`; four settings (`LOST_LETTER_WORD_SHARE`, `FIGURE_MIN_PAGE_SHARE`, `FIGURE_MAX_PAGE_SHARE`,
  `FIGURE_MERGE_GAP_PT`); the figure flags and the line flag in the writer; the rules and their counts in the
  paradata `parameters`, as the overprint rule's are. No schema change: Block and Line `flags` are an open
  vocabulary.
* **Tests:** four synthetic fixtures (`shadow_heading.pdf`, `split_picture.pdf`, `vector_plan.pdf`,
  `logo_title.pdf`; manifest regenerated), `tests/test_digital_graphics.py`; the lost-letter tests and the two
  figure tests whose full-page scans are no figures any more rewritten. Fast lane: 980 passed, 6 skipped,
  with fastapi installed; `ruff check` clean, the touched files `ruff format`ted; `atrium_openapi.py check` current.
* **Checked on the demo zip:** locally, outputs in the scratchpad only (see `plans/5.plan.md`).
* **Docs:** `docs/reference/formats.md`, `docs/how-it-works.md`, `docs/reference/paradata.md`,
  `docs/configuration.md`, `.env.example`, `service/README.md`, `docs/evaluation/amcr-samples.md`, `README.md`,
  the `v2.1.0-beta` row of `CONTRIBUTING.md`.
* **Not pushed.**

## 2026-12-09 — atrium-project#84 Q23: the job crate through `/reformat`

* **Asked (the user, 12-08/09):** every service operation that returns paradata takes and returns the hub's job
  crate (one block per service, merged into `paradata/<distribution>`). `/describe` stays parked.
* **Found (#35's checks):** the re-vendored modules read `ATRIUM_PARADATA_JOB` and `ATRIUM_PARADATA_JOB_ON_RERUN`,
  and `service/openapi.json` lacked the new reason code. So the env contract, the API contract and the docker smoke
  failed.
* **Done (not pushed):**
  * `/reformat` takes `paradata_job` (a form part, checked before the conversion) and returns it with the call's run
    in digital-convert's block.
    * A part that is not a job crate gets 422 `invalid_paradata_job`.
    * A re-run under `ATRIUM_PARADATA_JOB_ON_RERUN=fail` gets 409, which the operation declares.
    * `service/openapi.json` is re-exported. `/describe` is unchanged.
  * The command line joins the job crate with `--paradata-dir`. A command-line run and a call on the same original
    are one step (the hub's follow-up keys a re-run on the record type and the inputs), so the later replaces the
    earlier.
  * `scripts/revendor_shared.sh` is removed: a stale copy covering 9 of the 27 shared files. The hub's
    `scripts/revendor_shared.sh` replaces it.
  * `.env.example` documents the two variables.
  * Docs:
    * `service/README.md`: the field, the answer, the errors and the setting. Its "What a page shows" paragraph
      was still #9's (no vector figures in a PDF) and now says what #5 does;
    * `docs/reference/paradata.md`;
    * the CONTRIBUTING `v2.1.0-beta` row.
* **Tests:** `tests/test_paradata_job.py`, 9 cases:
  * the answer, and the unchanged answer without the part;
  * the re-run policy (other settings on the same original replace; `fail` gives 409);
  * a part that is not a job crate, refused before the conversion;
  * `/describe` takes no part;
  * the command line joins the job crate, and a call then replaces its run (the same docproc);
  * a run without a paradata file joins none.
  * The fast lane gives 1025 passed, 6 skipped.
* **Not pushed;** the pins move after the hub merges.

## 2026-12-10 — #5: motyc's note (12-09): the text of pictures kept and labelled; repeats by content

* **Asked:**
  * motyc (12-09): a rule should be grounded or simple; no hard limit such as "its 3 longest lines stay as the
    title";
  * the user (12-09/10):
    * nothing is skipped: the text that is part of a plan or a graphic is labelled as the picture's;
    * a picture's boundary comes from the page's own elements: parts, drawn frames, embedded drawings, clips;
    * a line inside the box of merged pictures only is page text;
    * only digital-convert's `/reformat` output counts (no page-classification, no ocr-postprocess);
    * a repeat is the same content at the same place (12-10).
* **Found on the 15 PDFs (12-09 run, then locally):**
  * the 12-08 text rule left out 8,053 lines;
  * thin filled rectangles counted as strokes, so tables drawn with them were pictures (1,091 lines lost on 8
    pages); images under text were picture parts, and clips were ignored;
  * the 12-08 repeat rule ("at the same place on more than one page") dropped the photos of photo plates: 3,303.
    A probe found different image data in 3,615 placements at repeated places, the same in 12;
  * once clips counted, two photos shown through one frame looked like a repeat (fixed by where they are
    placed);
  * the same code gives different table cells on Python 3.11 and 3.13 (two tables), so the comparisons ran on
    3.11, the service's.
* **Built (not pushed):**
  * `digital_graphics.py`:
    * a picture's parts (`PagePicture.areas`), its drawn frame (`frame_pictures`: one picture inside, at most
      90 % of the page, under 25 % text), thin filled rectangles as rules, images under text as its background;
    * `holder` and `form_picture`;
    * repeats by `Candidate.placed` and `Candidate.content`;
    * the text rule (`keeps_figure_text`, `figure_only`, `FIGURE_TEXT_*`) is gone;
  * `digital_pdf.py`:
    * the census reads image placements and visible boxes, clipped paths and embedded drawings with pypdfium2
      (`_page_graphics`), carried to pdfplumber's frame (`_reader_frame`);
    * `_shown_images`, `_clip_strokes`, `_image_data`;
    * `_figure_text` marks the picture's lines (`_Unit.picture`) and drops none; they are written after the body,
      in region `figure`;
  * `docproc_writer.py`: the figure's `.t0` child block and `children`; `labels-dropped` is gone;
  * `layout_md.py`, `json_to_md.py`: the `FIGURE_TEXT` cues. `CONVERTER_ID` stays `json_to_md@1.1`: records never
    carry the region, and the cue is additive;
  * `digital_to_json.py`: the paradata (`figure_text_lines` by part, the clip counters, `figure_frames`,
    `images_text_background`, the `repeated` rule; `figure_text_lines_dropped` and `figure_only_pages` gone);
  * `pdf_coverage.py`: `to_page`, `object_box`;
  * `digital_ir.py`: `REGION_FIGURE`, `FIGURE_GROUP_PREFIX`, `DigitalLine.picture`, `PagePicture.areas`.
* **Tests:**
  * 11 synthetic fixtures (`chart_frame`, `plate_frame`, `plan_sheet`, `photo_pair`, `grid_table`, `title_strips`,
    `clipped_map`, `framed_photos`, `photo_plates`, `form_plan`, `rotated_clip`); the manifest is regenerated;
  * `tests/test_digital_graphics.py`, `test_json_to_md.py`, `test_layout_md.py`;
  * the fast lane gives 1044 passed, 6 skipped, on Python 3.13 and 3.11. `ruff` is clean,
    `make_fixtures.py --verify` passes, `atrium_openapi.py check` is current and `check_version.py` agrees.
* **Checked on the 15 PDFs** (Python 3.11, against the unchanged head; outputs in the scratchpad only):
  * no word is missing, 11,433 words are back, and no page changes its route;
  * 6,984 lines of picture text on 175 pages: drawing 3,500, sheet 3,089, image 390, form 4, frame 1;
  * pictures 993 → 3,807; repeats 3,303 → 500; headings 879 → 870;
  * the command line equals `/reformat` byte for byte on 3 documents;
  * Dana's pages are in `plans/5.plan.md`.
* **Docs:** `docs/reference/formats.md`, `docs/how-it-works.md`, `docs/reference/paradata.md`,
  `docs/reference/markdown.md`, `schemas/docproc/README.md`, `service/README.md`, `README.md`,
  `docs/evaluation/amcr-samples.md`, the CONTRIBUTING `v2.1.0-beta` row; `data_samples/` is made again.
* **Not pushed.**

## 2026-12-10 (second round) — #5: Dana's open points and the residues of the 15-PDF check

* **Asked:**
  * the user (12-10): solve the remaining problems of the 15 samples and of Dana's notes (12-08);
  * the user's decisions: lost letters keep 5 % and two words, but count the running header and footer; an image
    of exactly one colour is a fill (a 95 % share would have dropped 47 raster line drawings and a bitonal scan);
    headings need a letter; office repeats compare content;
  * later the same day: a broader cluster job (every page, `/reformat`'s request setups, the settings of the rules,
    a counts archive and a files archive, the branch fetched first); Dana's pages for quick checks; the zip of the
    changes and a fuller description for the pull request (atrium-digital-convert#37, `test-digital`).
* **Found (read-only probes on the 15 PDFs):**
  * Python 3.11 against 3.13: pdfplumber's grids are the same, but 22 merged positions of 2 tables have their
    centre on a cell edge, and one bit of the edge (3.12's compensated `sum()`) decides the owner;
  * ruled tables: the fill share (34 %) left out 12 real tables (CTX201400303 p. 42 "Tabulka 4" and pp. 169–177,
    CTX201703695 p. 183) and 6 caption boxes; "text in two cells or more" keeps the 12 and drops the 6 and 2 more;
  * unruled tables: CTX201900002 p. 30's columns are the bands every line leaves free (gutters 6–156 pt, word
    spaces 2–2.6 pt). Two refinements came from the plan sheets and a catalogue:
    * columns must line up: real tables in 75 % of their lines or more, plan labels beside a legend in 33 % or
      less (CTX201303221 p. 377 was a 113 × 3 "table"); and in three lines at least, since two labels of a small
      block line up by chance (pp. 300, 308);
    * CTX201703695 pp. 25–57 are a catalogue typed with tab stops: an entry's second line fills 4–5 of 7 columns,
      a real table's continuation 1–3. Such a line is now a row of its own;
    * a header whose first cell sits on lines of its own (CTX201006925 pp. 67–69) gave a table with "S01-001 S01"
      in one cell: a column that mostly holds two runs of text is two columns, and no table starts there;
    * a header centred over a column split its gutter (CTX201900002 p. 30 lost its header row): a gutter now stays
      open while any of its bands does;
  * headings: 31 of 870 hold no letter. Once the catalogue's tables left the body count, CTX201703695's body size
    became its 9 pt appendix, and 2,200 lines of 11 and 12 pt "headings" (27 % and 14 % of its text) appeared;
    real heading sizes set 4.3 % of a report's text at most;
  * fills: 101 images are exactly one colour (stencil masks; flat colours in CTX201006925 and CTX200914045);
    decoding every image costs 25 s over the 15 (231 JPEG 2000 photos of CTX201800066 alone 11 s), and the one-colour
    ones take 339 bytes at most;
  * speed: the 0.01 pt rounding in the cell test, run 30 million times on one report, slowed the 15 from 319 s to
    426 s.
* **Built (not pushed), `api_util/digital_pdf.py` unless said:**
  * `_q`, `_centre`, `_cell_box`: positions to 0.01 pt, each word's and cell's once; `_covering` gives an edge to the
    first cell in reading order;
  * `_plausible_table`: `TABLE_MIN_FILLED_CELLS` (2) replaces `TABLE_MIN_FILL`;
  * `_unruled_tables`, `_unruled_block`, `_narrow`, `_unruled_cells`, `_lined_up`, `_table_unit`: tables by gutters
    (`UNRULED_*`; `UNRULED_ALIGN_TOLERANCE` new, `UNRULED_MAX_CELL` gone); `_figure_text` reads an unruled table most
    of whose segments lie on a picture as those segments;
  * `_one_colour`, `_masked`, `ONE_COLOUR_*`; `digital_graphics.fill_members`: an image of one colour is a fill
    member; the paradata count `images_one_colour` and name the rule `pictures.one_colour_image`;
  * `_assign_headings`: a letter, and `HEADING_MAX_SIZE_SHARE` with `HEADING_SECOND_BODY_MIN_CHARS`;
  * `digital_ir.damaged_page_words` (header and footer counted), `DigitalPage.image_data`, `_raster_pictures` by
    content; `render_place.place` carries the digests; `digital_to_json.py`, `digital_report.py`: the reason, the
    report and the paradata (`lost_letters.scope`).
* **Tests:** fixtures `sparse_matrix`, `photo_list`, `one_colour` (the manifest regenerated); new tests for the
  photo list, the sparse matrix, the edge owner, a header centred over its column, plan labels beside a legend, a
  header without its first cell, a catalogue's second line, one-colour images (and the size gate), lost letters in
  the footer, headings with a letter and a second body, office photos at one place.
* **Checked on the 15 PDFs** (here; outputs in the scratchpad only):
  * the docprocs and Markdown are identical on Python 3.11 and 3.13;
  * against `067456c` (3.11): no text is missing (9 words counted twice there are counted once); CTX202000362 has 76
    of 83 pages on the ATR (40 more), no other route changes; tables 747 → 798 on 73 pages; pictures 3,807 → 3,793
    (CTX200914045's coloured bars); headings 870 → 833; 274 s instead of 319 s;
  * Dana's pages: CTX201400303 p. 42 holds "Tabulka 4" (20 × 31) beside the 12 × 19 table; CTX201900002 p. 30 is
    15 × 8 with its header; CTX202000362 sends 76 of 83 pages to the ATR;
  * the command line equals `/reformat` byte for byte in every request setup (the cluster job, run here on 3 and on
    4 documents).
* **Residues:** CTX201400303's title pages (the volume title on a decoration image); the 3 % floor (2 pictures);
  CTX202100048 p. 52's title band; the tab-typed catalogue reads as small tables where 2–3 entries share their
  wording; CTX201703695's 7 bold titles at its catalogue's size are no headings.
* **The cluster job** (`digital_born_job.sh`, delivered whole): `test-digital`'s head fetched first; every page,
  or Dana's alone (`PAGES=dana`); `/reformat` as `markdown`, `amcr` and `bare` with three refusals; 14 settings of
  the rules; Dana's pages one by one; a counts archive and a files archive.
* **Not pushed.**

## 2026-12-10 (third round) — #5: the gaps after the cluster run, for 2.1.0-beta

* **Asked:**
  * the user (12-10): find what remains from the PDFs, Dana's notes and the cluster run on `test` after
    atrium-digital-convert#37 (`e3d2206`, job 7639673), and plan how to solve it;
  * the user's decisions: an image floor of 1 % with drawings at 3 %; CTX202000362's lost letters decided for the
    whole document; fixes first, then the `research` sync and one cluster run with every engine; captions, list
    items and footnotes included.
* **Found (read-only probes on the run and the PDFs):** 374 labels read apart from their values on 6 reports;
  CTX202000362's 7 pages without a damaged word; 25 photos under the 3 % floor; 124 pictures of 7 reports merging
  photos set 1.5–10 pt apart (2,173 pairs of images touch or overlap, 2 more within 1 pt, none between 1 and
  1.5 pt); 54 captions typed as headings; symbol bullets; footnotes never marked.
* **Changed:**
  * `digital_pdf._label_values` (`LABEL_MIN_LINES`, `LABEL_MAX_GAP`): a label column's labels joined to the segment
    after them, and to the value lines beside the column that overlap them; such a line does not break the column;
  * `digital_to_json._assess_document` (`LOST_LETTER_DOCUMENT_SHARE`, 0.5, a setting): when half of a PDF's
    text-layer pages are `garbled`, its other text-layer pages with a letter are too; paradata
    `lost_letters.document_share`;
  * `digital_graphics`: `FIGURE_MIN_IMAGE_SHARE` (0.01, a setting) for a picture holding an image;
    `IMAGE_TOUCH_PT` (1 pt) for two images in `group_members`; paradata `pictures.min_image_share`,
    `pictures.image_gap_pt`;
  * captions (`CAPTION_*`, `_mark_captions`), list items (`LIST_*`, `_mark_lists`) in `normalize`, footnotes
    (`FOOTNOTE_*`, `_mark_footnotes`, `_references`) in `digital_pdf`; `DigitalLine.caption`, `list_marker`;
    `DigitalDocument.structure_stats`; `docproc_writer` writes `caption` (`parentBlockId`, `captionBlockId`),
    `list_item` (`listMarker`) and `footnote`; `json_to_md._note_id` reads a PDF note's mark; paradata
    `structure`, `captions_num`, `list_items_num`, `footnotes_num`.
* **Tests:** fixtures `label_values` (a value off its label's baseline) and `structure`; `split_picture`'s tiles
  touch; new tests for the document rule, the image floor, the touch rule, the label column, captions, list
  markers and footnotes; each fails without its rule.
* **Checked on the 15 PDFs** (here; outputs in the scratchpad only):
  * the docprocs and Markdown are identical on Python 3.11 and 3.13;
  * against `e3d2206`: no word missing or added; CTX202000362 82 of 83 pages on the ATR (p. 81 is coordinates
    only); pictures 3,793 → 4,030; headings 833 → 810; 440 captions, 212 list items, 26 footnotes; lines that are a
    label alone 812 → 545; tables unchanged (798);
  * renders of the changed pictures: plates of photos and drawings split into their photos, a cover collage into
    its 3 photos; title-page logos of 1–3 % are pictures now;
  * the new passes cost 0.27 s on a 431-page report.
* **Residues:** captions beside a figure or further than 1.5 line heights; "o" bullets; a value run into the next
  label in one segment.
* **Not pushed.**

## 2026-12-11 — research: the describe layers (Impresso's second layer), and the sync check

* **Sync:** `test` is still at `c2bbe5a` (#38), which `research` took in #41; every vendored shared file matches the
  hub. Nothing to bring over.
* **The layers** (`plans/describe-layers.plan.md`): `items` (pages and typed content items from the stored docproc
  and the record, `schemas/describe/content-item-type.json`), `repetition` (furniture, duplicates; corpus MinHash
  clusters, boilerplate), `topics` (BERTopic on the records' KeyBERT keywords, KeyBERT-style terms from untruncated
  item vectors) and `embeddings` (bge-m3 over TEITOK sentences, window-checked chunks, `split` noted).
* **Asked for** with `layers` on `/describe` and `--layers` with `--describe` (one code path,
  `service/describe.describe_layers`), and over a corpus with `tools/describe_corpus.py` (`--fit-topics`, `search`).
  Without `layers` both answer as before. Refusals: 422 with a `cause`, 501 `dependency_missing`.
* **Fixtures:** `tests/fixtures/describe/` (the mixed `CTX000000004` built by ocr-postprocess over the hub's ATR
  stand-in, `CTX000000031` with planted boilerplate, the hub's chain `CTX000000003`); `make_describe_fixtures.py
  --verify`.
* **Not pushed.** Delivered as a zip with its PR description.

## 2026-12-13 — #5: end-to-end models on `research` (stacked on #42)

* **Asked (the user):** try more end-to-end models (page image → structure) on #5's PDFs. Docling's own models come
  in several fine-tuned versions and sizes; read what was published on Docling and DocLang first.
* **The user's decisions:**
  * stacked on `research-describe`, with its own pull request;
  * a harness for every model, plus `--engine docling-vlm`;
  * inference chosen per model;
  * all four groups of models: the Docling family, compact permissive parsers, restricted ones and a 27B general
    VLM;
  * Docling's layout presets and table modes as settings.
* **Found** (checked against Docling 2.158.0's source and the model cards):
  * DocLang is DocTags' successor (LF AI & Data, since 9 June). Granite Docling V2 500M and 2B (30 November) write
    it; Czech is not among their card's languages.
  * Docling 2.155 or later has presets and parsers for the zoo: MinerU2.5-Pro, Nemotron 3.5 Parse, LightOnOCR-3,
    Chandra OCR 2, dots.mocr and others.
  * It has five layout presets and two TableFormer modes.
  * Its `VlmPrediction` gives tokens, seconds and a stop reason per page. Under transformers the stop reason stays
    `unspecified`, so a reply of the whole budget is read as `length`.
* **Changed:**
  * `digital_docling`:
    * `DOCLING_LAYOUT_MODEL`, `DOCLING_TABLE_MODE`;
    * `--engine docling-vlm` (`VLM_PRESETS`; `DOCLING_VLM_*`; a VLM's text never written; cells matched to light
      lines by text; pages without boxes left alone; D13 on `length`, `repetition` and `inference_error`);
    * `--docling-ir-out` (Docling's document, `.pages.jsonl`, `.run.json`).
  * `digital_to_json`: engine parameters and component versions in the paradata.
  * `tools/e2e_bench.py`: `pages`, `render`, `run`, `collect`, `score`.
  * `para_config.txt`: the weights' terms.
  * Docling 2.158.0; `requirements_digital_docling_vlm.txt`, `requirements_e2e.txt`.
  * `docs/evaluation/e2e-models.md`.
* **Tests:** `test_digital_docling_vlm.py` and `test_e2e_bench.py`, on real readings of synthetic pages by Granite
  Docling V2 500M and Granite-Docling-258M (`tests/fixtures/e2e/`).
* **Checked here** (CPU, 4 cores; synthetic CTX000000004 only):
  * both models read pages 4 and 5 without a wrong letter, the 6 × 6 table included;
  * `--engine docling-vlm` over all 9 pages took 150 s:
    * every light line was kept, and the table's 36 cells got their lines;
    * the 7 labels the model read off the plan image were counted, not written;
    * the table of contents was read as a 7 × 2 table whose 14 cells match no light line (the light engine
      reads each entry with its dot leader as one line);
  * `--engine docling` with `layout_egret_medium` wrote its docproc;
  * `e2e_bench run` read 3 sampled pages;
  * `score` gives the same numbers with rapidfuzz and with eval_metrics.py.
  * The live tests pass under Docling 2.158.0 (`-m slow`).
* **Found while checking:** Docling gives every page of a batch the batch's generation time. A page's cost is
  therefore the run's wall time over its pages (`collect`), and the facts keep `generation_seconds`.
* **Not pushed.** Delivered as a zip, with this PR's description and #42's refined.

## 2026-12-13 (round 2) — #5: CI on research PRs, refinements, the cluster job

* **Asked (the user):**
  * fetch `research` and #43, refine them;
  * run GitHub Actions on research PRs;
  * a SLURM job for the ÚFAL cluster that runs every model on the 15 PDFs and packs counts plus only the best
    results.
* **Samples:** 10 of the 15 PDFs and Dana's review of 12-08 are here, in the scratchpad only.
* **The user's decisions:** CI in #43; the best per family; every page and every model; one 48 GB job.
* **Found:**
  * #43 is round 1 rebased onto `research` (#42 squash-merged), with three tables realigned.
  * Docling's API engine drops a preset's API parameters when any are passed.
  * Docling sends 4 pages at a time whatever the concurrency.
  * vLLM 0.35 pins torch 2.14 and transformers below 5.26.
  * `Qwen/Qwen3.8-27B-FP8` exists.
  * The ÚFAL cards with 48 GB are `gpuram48G` (A40, L40).
* **Changed:**
  * `research` in the `pull_request` branches of the 7 PR workflows, with CONTRIBUTING and the README;
  * `digital_docling`: `api_params`, `page_batch_size`, the `qwen3_8_27b_fp8` preset;
  * `e2e_bench`: `pages --include`, `score --focus` and `--families` (`per_document.csv`, `ranking.csv`,
    `best.json`), and `rank`.
* **Tests:** the API parameters, the page batch, the FP8 preset, the ranking, the focus pages, per-document rows,
  the included pages.
* **Checked here** (CPU; outputs in the scratchpad only):
  * the light engine read all 10 reports: 796 pages, 520 of them with a trusted text layer;
  * Docling (Heron) read 3 reports in 85, 55 and 233 s;
  * Granite Docling V2 500M read 14 sampled pages, Dana's CTX201900002 pp. 25 and 30 among them, at 37.5 s a page,
    none stopped short;
  * on the 11 scored pages: V2 500M has word recall 95.9 % and precision 97.9 %, with 18.3 absent words per 1,000
    (8.8 of them a misread accent); Docling has 97.7 % and 99.8 %, with none absent; 3 tables paired for each;
  * the job script ran locally on one report (`SYNC=0`, no GPU, no vLLM) with one Docling setting, Granite
    Docling V2 500M in process and SmolDocling through the fallback (no server found). Every stage passed:
    * the fast lane and the live tests;
    * Docling in 44 s, and V2 500M over the 36-page report in 607 s;
    * SmolDocling stopped short on a page (exit 4: its document kept, no docproc), so it is not its family's best;
    * the counts archive holds no document text (510 words of the document checked);
    * the files archive holds the light engine and the two best (Docling Heron accurate, V2 500M).
* **The job** (`cluster__lnet_atrium_GITHUB__e2e_models_job.sh`, delivered whole):
  * stages: environments built or skipped with their reason; the models fetched once; the light engine; Docling's
    10 settings; every model, its vLLM server started and stopped by the job; PaddleOCR-VL; the scores with Dana's
    pages; the best per family;
  * packs: the counts, checked for document text, and privately the files of the light engine and each family's
    best.
* **Not pushed.**

## 2026-12-13 (round 2, later) — #43's first CI run on a research PR

* **Found:** two checks failed on `970b96a`. Neither failure was in the e2e code; both were `research`'s own state,
  never checked on a PR before:
  * `workflow-lint`'s image closure: `service/api.py` reaches the describe layers (`api_util/describe_*.py`, #42),
    and `.github/production-image.json` did not declare them;
  * `build / test`: 28 tests skipped against a ceiling of 23. Five of them were the describe layers' repetition
    tests, which skip without `datasketch`.
* **Changed:**
  * the five modules are now in the declaration's `core`, with a note (checked with the hub's
    `tools/ci/image_closure.py` at the pinned commit: 36 files, 25 core);
  * `requirements-test-research.txt` (`datasketch`) is installed by the test job, and the five tests run and pass
    (23 skipped in CI by count; locally 1,339 passed, 8 skipped). The ceiling stays.

## 2026-12-14 — atrium-project#84: ARÚP's answers of 13 December; #5 and #9

* **Answered (motyc, 12-13, [atrium-project#84](https://github.com/ufal/atrium-project/issues/84#issuecomment-7677181580)):**
  3 (c), the open ATR measures the displayed page, a rotated and a cropped page to check once it is connected;
  6 (a), the names kept, the original's name is whatever the workflow passes in; 8 (b) proposed, drawings are
  pictures, their pages stay in page classification with their labels linked to the figure (to answer on
  aiscr-docs-pipeline#22 Q4); 9 (a), AMČR adds no OCR, ClearScan-type OCR untested; 10 (b), about 15 real office
  reports from Dana in January, invented samples until then; 2 (a), no invented content on a real id.
* **Also on 12-13:** on #9, motyc asked whether any of the five points needs a fix; K4TEL: none does, closing is
  fine (point 3 is touched by #5's lost-letter rule, unreleased). On #5, motyc asked for an ATR run on
  CTX202000362's pages 32, 34, 79, 80, 82, 83 (page 81 as control), for Dana to compare in January, and to keep the
  document-wide lost-letter rule experimental (aiscr-docs-pipeline#22). **Logged only (the user, 12-14):** both go
  to a later #5 round.
* **Built (not pushed):**
  * `original_name` on `/reformat` and `--original-name` on the command line (`digital_to_json.convert`,
    `record_run`): the paradata name the original by it, `original` without one; a name that cannot be the
    original's is refused before the conversion (422 `invalid_original_name`; exit 2). `service/openapi.json`
    re-exported.
  * `scan_page_rotated.pdf` (page 1 turned by `/Rotate 90`, displayed 792 × 612 pt) and `scan_page_cropped.pdf`
    (page 1 cropped to 540 × 720 pt): page 2 goes to the ATR, page 1 is measured as displayed (`_build_pdf_ex`'s
    `page_extra`; the manifest regenerated).
  * The fixtures are labelled invented (the module docstring): a builder that names an AMČR page names the layout
    it imitates. `docs/evaluation/amcr-samples.md` labels its counts as test results.
  * Known limits: ClearScan-type OCR untested, office documents tested on invented samples until January (README,
    `docs/reference/formats.md`, the samples page). `docs/reference/paradata.md`, `service/README.md`, the
    CONTRIBUTING row. The shared modules re-vendored.
* **Answer 8 checked:** `vector_plan.pdf` and `plan_sheet.pdf` give one figure page each, the labels in the figure's
  `.t0` block; ocr-postprocess keeps that block id on every label line (its new test, and the hub's digital lane).
* **Tests:** `tests/test_original_name.py`; `tests/test_docproc_writer.py` (the two pages measured as displayed).
  The fast lane gives 1106 passed, 6 skipped; ruff is clean; `make_fixtures.py --verify` passes.
* **Not pushed;** the pins move after the hub merges.

## 2026-12-14 (second round) — docproc 1.1 (ARUP-CAS/aiscr-docs-pipeline#21, #22)

* **Asked (motyc, 12-13, aiscr-docs-pipeline#17 and #22):** can the pipeline build the docproc 1.1 draft from our
  output, can ocr-postprocess read it; can digital-convert tell when the only text beside a figure is a header,
  footer or caption. **The user (12-14):** move the tools, the hub docs, GHP, GHA and tests to 1.1; the PRs merge
  before the cluster checks run.
* **Built (not pushed):**
  * `schemas/docproc/1.1/docproc.schema.json`, a verbatim copy of the draft at `ad08eb2` (its example beside it),
    and `docproc.flow.schema.json`, the same without the page sizes and block boxes it requires
    (`tools/docproc_flow.py`), for a text-only input, a spreadsheet or an office drawing the rendering could not
    box. A PDF always meets the draft (`validate(strict=True)`).
  * The writer: `pageCount`; routing `{page, route: digital-convert|atr|empty, text_layer_verdict, forced: false,
    reason}` with stable reason codes (`digital_to_json.REASON_CODES`, then the words); no `sourceFormat`, no
    `routing.counts`, no page `textLayer`/`needsAtr`; `rotation`; `.t0` figure text `readingOrderRole: figure-text`,
    linked captions `readingOrderRole: caption`. An `atr` page is in the routing only: a listed `atr` page is
    always the ATR's, so an unassembled docproc cannot pass for a stored one.
  * `service/api.py` descriptions, `service/openapi.json` re-exported; README, the schema README, the formats,
    paradata, parked and how-it-works pages, `service/README.md`; the samples regenerated (the three superseded
    paradata files removed).
* **Open, for the meeting (not GitHub):** whether 1.1 should cover documents without geometry (#17).
* **Tests:** the fast lane is green; `tests/test_docproc_writer.py` pins the copy's digest and the flow profile.
* **Also:** the hub's shared modules re-vendored (docproc 1.1's page selection, the `docproc-atr` stand-in name).

## 2026-12-15 — docproc 1.1: boxes clipped to the page

* **Found (the cluster checks of 12-14, `cf28aaf`):** one of Dana's 15 PDFs (401 pages) failed with exit 1, the 14
  others did not. A line that starts beyond an edge of the displayed page (outside the CropBox, or left of the
  MediaBox) is placed with a negative coordinate, and the draft's `BBox` has `minimum: 0`. The 1.0 proposal schema
  allowed it, so the strict check of 1.1 (`validate(strict=True)` for a PDF) made the document fail.
* **Built (not pushed):** `docproc_writer._placer` clips every box it places (lines, blocks, figures, figure text,
  tables) to the displayed page. The text stays whole and `bboxPrecision` stays `measured`. A page of unknown size
  is not clipped. The schema README says so.
* **Tests:** `tests/test_docproc_coordinates.py`: a word left of the CropBox, left of the MediaBox, above the page,
  and left of the CropBox on a page turned by `/Rotate 90`. The four fail without the fix (`DocprocError`). The fast
  lane gives 1010 passed, 26 skipped here (1006 and the same skips without the fix); ruff is clean.
* **To confirm on the cluster:** that the document's log names this error (the JSON path of a `bbox`), then its
  docproc and the 11 December totals (599 by the page rule, 605 with the document rule).

## 2026-12-15 — tool ids of unreleased builds (ARUP-CAS/aiscr-docs-pipeline#13)

* **Re-vendored from the hub:** `atrium_rocrate.py` and `tests/test_atrium_rocrate.py`. A run's tool is its release
  page only for a released version; a build whose version names its commit (`git-<sha>`, `0.1.0.dev0+<sha>`) is
  `<repository>/tree/<sha>`, any other development version its repository. The cluster run of 15 December had named
  the ATR's dev build and the hub's assemble step by release pages that do not exist. No logic of this tool changes.
* **Not pushed;** the hub pins move with the copies once the hub commit exists.

## 2026-12-15 (second round) — before v2.1.0-beta: the ATR's run in the job crate

* **Re-vendored from the hub:** `atrium_paradata.py`, `atrium_rocrate.py` and `tests/test_atrium_rocrate.py`.
  `atrium_rocrate.py --job-add-atr CRATE --atr-output FILE [--atr-stored] [--original-sha512 HEX]` adds the open
  ATR's run to a document's job crate from the ATR's own RO-Crate (`atrium_paradata.atr_run_record`): the ATR and
  its components with their own licences, a dated run, the original by name and SHA-512, and the exact bytes it
  wrote as `atr/docproc-json` (stored) or `docproc-atr` (not stored). The stored docproc's paradata no longer name
  an "unidentified" ATR run (aiscr-docs-pipeline#13).
* **Release row:** `CONTRIBUTING.md`'s `v2.1.0-beta` row names the docproc 1.1 and ATR work.
* **Version:** `2.1.0-beta` in `CITATION.cff` (`date-released` 2026-12-15), `para_config.txt` and
  `service/openapi.json` (re-exported); `check_version.py --tag v2.1.0-beta --require-tag` passes. The samples are
  regenerated, so their paradata say `2.1.0-beta`; the three `2.0.2-beta` paradata files are removed.
* **Not pushed;** the hub pins move with the copies once the hub commit exists.

## 2026-12-16 — #50 merged: rotated pages upright, the UserUnit once, the document rule off

* **Merged** into `test` and `main` at 19:23 (`2e7e019`), every check green, Docker included: text set upright before a
  `/Rotate` read in its own frame, `/UserUnit` applied once (`PageFrame.read_rotation`, `scale`), and
  `LOST_LETTER_DOCUMENT_SHARE` 0 by default. The research sync of the afternoon is #49.
* **Cluster run 7678818** started at 19:03 on `6d40b70`, before this merge: its rotation and UserUnit faults are the
  ones #50 fixes.

## 2026-12-17 — the round `test-schema-adapt`: docproc 1.1 at `7ce06fc`, `atrium_assemble.py`

* **aiscr-docs-pipeline#21 (motyc, 12-17, `7ce06fc`):** a block without a box declares `bboxPrecision: absent`;
  every docproc validates against the vendored draft; the flow profile removed. Tests: the draft's explicit absence,
  a page without size valid only when declared, the four text inputs valid against the draft.
* **Re-vendored:** `atrium_assemble.py` and its test (aiscr-docs-pipeline#13), registered in `ruff.toml`. The test's
  schema check runs here (the repository has the draft).
* **Docs:** `schemas/docproc/README.md` (the draft's rule for documents without geometry), `docs/reference/formats.md`,
  `docs/reference/paradata.md`, the `/reformat` description.
* **Logs:** `5.*` (motyc's answer; the engines verdict; the rule off settled), `doc-schema-v2.plan.md`, the #5 export.
* **Checked:** 1138 passed, 6 skipped (the 12 vendored-parity tests run with sibling checkouts; 18 skips without, the
  ceiling); ruff clean. **Not pushed;** `git rm` of the two flow files is listed with the delivery.

## 2026-12-17 (research) — research: sync from test a941eaf

* **Taken from `test`** by the hub's research-branch rule (`LAST` = `6d40b70`, #49), before the next tag:
  - #50: text set upright before a `/Rotate` is read in its own frame; `/UserUnit` applied once;
    `LOST_LETTER_DOCUMENT_SHARE` 0 by default;
  - #51: docproc 1.1 at `7ce06fc`, `bboxPrecision: absent` on a block without a box, `atrium_assemble.py` re-vendored.

  18 files are as on `test`. 22 were merged by hand (3-way against `6d40b70`), keeping the Docling engines and the describe layers.
* **Removed as on `test`:** the flow profile (`schemas/docproc/1.1/docproc.flow.schema.json`, `tools/docproc_flow.py`).
  `test`'s `tests/test_docproc_writer.py` checks it is gone, and `7ce06fc` keeps one schema.
* **Why now:** the cluster job's engines lane compares this branch's engines with `test`'s light engine.
* **Checked:** 1371 passed, 31 skipped; ruff clean; the light engine's docproc byte-identical to
  `test` `a941eaf` on the 15 AMČR PDFs, the synthetic samples and nine geometry PDFs (rotated, cropped, UserUnit, A1, A0). Docling is not installed here; the engines lane runs it.
  **Not pushed.**
