# Strategy — end-to-end models on born-digital PDFs, on `research` (#5)

> _Written **2026-12-13**, approved the same day. Context: #5's run of 12-11 (light, Docling, legacy `pdf_to_md`:
> neither alternative read the 15 AMČR reports better than the light engine). Implemented as planned, with three
> changes found while building it: the settings that are not read by the service are declared under `DOCLING_*` in
> `tests/env_contract_data.py` instead of `.env.example`; the harness's distances use rapidfuzz when installed
> (`requirements_e2e.txt`), since eval_metrics.py's pure-Python Levenshtein is too slow for whole pages; and
> `score` writes the report itself (no separate `report` step)._

## Context

- The user (12-13): Docling's models come in several fine-tuned versions and sizes; try more end-to-end models
  (page image → structure) on the same pages, against the current model zoo, after reading what was published on
  Docling and DocLang.
- Found (checked against Docling 2.158.0's source and the Hugging Face model cards on 12-13):
  - DocLang is DocTags' successor, an Apache-2.0 XML markup kept by an LF AI & Data working group since 9 June 2026.
    Granite Docling V2 (500M and 2B, 30 November 2026) writes it. Czech is not among its card's 12 languages.
  - Docling 2.155 or later has presets for the zoo, and parsers that read each model's output into one document
    model, with boxes where the model gives them. It runs them in process (transformers, vLLM) or against an
    OpenAI-compatible server.
  - The standard pipeline has five layout presets (Heron, Heron-101, Egret medium/large/xlarge) and two TableFormer
    modes.
- Rules that shape it:
  - research only (hub #22, motyc 11-18): the pilot contract stays;
  - OCR is AMČR's, so a model's text never enters a docproc;
  - D13: a page that stopped short fails the run;
  - outputs of AMČR documents stay private, and only counts go to #5;
  - paradata name files by SHA-512, and model weights with their own terms.

## Decisions (the user, 12-13)

- Stacked on `research-describe` (#42); its own pull request, retargeted to `research` once #42 is merged.
- A harness for every model, plus `--engine docling-vlm` in the converter.
- Inference chosen per model: in process where the pins allow, a vLLM server otherwise, PaddleOCR-VL in its own
  pipeline.
- Models: the Docling family (SmolDocling, Granite-Docling, Granite Docling V2 500M and 2B); compact permissive
  parsers (PaddleOCR-VL-1.8, MinerU2.5-Pro, Nemotron 3.5 Parse, LightOnOCR-3 0.8B and 4B, DeepSeek-OCR 2);
  restricted ones (Chandra OCR 2, dots.mocr); a general VLM (Qwen3.8-27B).
- Docling's layout presets and table modes are settings of `--engine docling`. One Docling version (2.158.0) for
  both engines; the baseline is measured again under it.

## Built

- `api_util/digital_docling.py`:
  - `standard_settings` (`DOCLING_LAYOUT_MODEL`, `DOCLING_TABLE_MODE`), `run_standard`;
  - `VLM_PRESETS`, `vlm_settings`, `run_vlm`, `page_facts`, `check_complete`, `convert_with_docling_vlm`,
    `write_side_files`;
  - `docling_to_digital(own_text=False)`, with cells matched by text (`squash`, `_match`) and pages without boxes
    left alone;
  - `refine_with_docling_vlm`.
- `api_util/digital_to_json.py`: `ENGINES` with `docling-vlm`, `--docling-ir-out`, and the engine's parameters and
  component versions in the paradata (`DigitalDocument.engine_params`, `component_versions`).
- `tools/e2e_bench.py`: `pages`, `render`, `run`, `collect` (docling-ir, docproc, paddleocr-vl, markdown), `score`.
- `para_config.txt`: rows for the layout presets, the in-process engines and every model's weights.
- Requirements: `requirements_digital_docling.txt` at 2.158.0, `requirements_digital_docling_vlm.txt`,
  `requirements_e2e.txt`.
- Docs: `docs/evaluation/e2e-models.md`, `docs/configuration.md`, the README's research section, CONTRIBUTING,
  `benchmark.md`.
- Tests: `tests/test_digital_docling_vlm.py`, `tests/test_e2e_bench.py`, and fixtures in `tests/fixtures/e2e/`
  (real readings by Granite Docling V2 500M and Granite-Docling-258M of synthetic pages).

## Round 2 (13 December, the same day)

- **Asked:** refine #43; run the checks on research PRs; a SLURM job that runs the experiments on the 15 PDFs and
  packs counts and the best results. 10 of the 15 PDFs and Dana's review of 12-08 are here to check on.
- **The user's decisions:**
  - CI is turned on in #43 itself;
  - the best result per family goes into the files archive;
  - every page, every model;
  - one job on a 48 GB card (A40, L40: `gpuram48G`).
- **Built:**
  - `research` in the `pull_request` branches of the 7 PR workflows (publishing stays on `test` merges and tags);
  - `api_params`: a served model name keeps the preset's API parameters;
  - `page_batch_size` follows `DOCLING_VLM_CONCURRENCY` (Docling batches 4 pages by default);
  - the `qwen3_8_27b_fp8` preset;
  - `e2e_bench`: `pages --include`, `score --focus` and `--families` (`per_document.csv`, `ranking.csv`,
    `best.json`), and `rank`.
- **The job** (`cluster__lnet_atrium_GITHUB__e2e_models_job.sh`, cluster-side, delivered whole), in stages:
  1. environments, inventory, models fetched once;
  2. the light engine (the reference) and the pages;
  3. Docling's 10 standard settings, every model (vLLM servers started and stopped by the job), PaddleOCR-VL;
  4. the scores with Dana's pages as the focus, the best per family;
  5. two archives: the counts (checked to hold no document text), and the light engine's files plus each family's
     best (private).

## Next

- The run on the cluster; a counts-only reply on #5.
- After it, check:
  - that DeepSeek-OCR 2's grounding output reads with Docling's DeepSeek-OCR parser;
  - the token budgets of the densest pages (up to 12,900 characters on one page of the samples);
  - PaddleOCR-VL's own GPU build on the cluster.
