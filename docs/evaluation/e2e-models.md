# End-to-end models on born-digital pages (research)

**In short:** this page describes how end-to-end models are tried on the born-digital PDFs of
[#5](https://github.com/ufal/atrium-digital-convert/issues/5), not a result. These models read a page image and
return its structure. One engine of the converter (`--engine docling-vlm`) and one tool (`tools/e2e_bench.py`)
run them and compare them with the light engine, page by page. Both are on the `research` branch only: in no image,
release or AMČR route.

## Why

On 11 December the 15 AMČR reports of #5 were read by the light engine, by Docling's standard pipeline and by the
legacy `pdf_to_md`. Neither alternative read them better than the light engine: Docling lost table text and read
the 20 × 31 "Tabulka 4" as 1 × 20. Docling's own models come in several fine-tuned versions and sizes, and a
newer generation of end-to-end parsers reads a page image straight into structure. This page covers how both are
measured on the same pages.

## The Docling family and DocLang

- **SmolDocling** (256M, March 2025) and **Granite-Docling** (258M, September 2025) write **DocTags**: a page's
  elements, each with its box, tables in OTSL.
- **DocLang** is DocTags' successor: an open XML markup for document content, Apache-2.0, kept since June 2026 by a
  working group of the LF AI & Data Foundation (IBM, NVIDIA, Red Hat). Its spec is at v0.12.
- **Granite Docling V2** (500M and 2B, 30 November 2026) writes DocLang. Its model card names 12 languages; Czech
  is not among them.
- **Docling 2.155 or later** runs all of these, and has presets for the other parsers below, which it reads into
  one document model. That is why `--engine docling-vlm` goes through Docling: every model's reading arrives in
  one form, with boxes where the model gives them.
- **Docling's standard pipeline** has five layout models (Heron, Heron-101, Egret medium, large and xlarge) and two
  TableFormer modes (accurate, fast). They are settings of `--engine docling` (`DOCLING_LAYOUT_MODEL`,
  `DOCLING_TABLE_MODE`).

## The models

Sizes, licences and languages come from the model cards, and presets and engines from Docling 2.158.0's source,
both checked on 13 December 2026. The licence column gives each model's terms as a fact; a run's paradata list
them the same way.

| Preset (`DOCLING_VLM_MODEL`)            | Weights                                                 | Size           | Licence                                                                               | Output                        | Boxes | Engines           |
|-----------------------------------------|---------------------------------------------------------|----------------|---------------------------------------------------------------------------------------|-------------------------------|-------|-------------------|
| `smoldocling`                           | `docling-project/SmolDocling-256M-preview`              | 0.26B          | CDLA-Permissive-2.0                                                                   | DocTags                       | yes   | all               |
| `granite_docling`                       | `ibm-granite/granite-docling-258M`                      | 0.26B          | Apache-2.0                                                                            | DocTags                       | yes   | all               |
| `granite_docling_v2_500m` (the default) | `ibm-granite/granite-docling-v2-500m`                   | 0.58B          | Apache-2.0                                                                            | DocLang                       | yes   | all               |
| `granite_docling_v2_2b`                 | `ibm-granite/granite-docling-v2-2b`                     | 2.7B           | Apache-2.0                                                                            | DocLang                       | yes   | all               |
| `mineru2_pro`                           | `opendatalab/MinerU2.5-Pro-2604-1.2B`                   | 1.2B           | Apache-2.0 (weights)                                                                  | MinerU blocks                 | yes   | transformers, api |
| `nemotron_parse_v3_5`                   | `nvidia/Nemotron-3.5-Parse`                             | 0.63B          | OpenMDW-1.1                                                                           | Nemotron Parse                | yes   | transformers, api |
| `lightonocr3_08b`, `lightonocr3_4b`     | `lightonai/LightOnOCR-3-0.8B`, `-4B`                    | 0.85B, 4.5B    | Apache-2.0                                                                            | Markdown with block grounding | yes   | all               |
| `deepseek_ocr2`                         | `deepseek-ai/DeepSeek-OCR-2`                            | 3.4B           | Apache-2.0                                                                            | Markdown with grounding       | yes   | api               |
| `chandra_ocr2`                          | `datalab-to/chandra-ocr-2`                              | 5.3B           | modified OpenRAIL-M: research and personal use, not in competition with Datalab's API | HTML with layout              | yes   | all               |
| `dots_mocr`                             | `rednote-hilab/dots.mocr` (now `dots-studio/dots.mocr`) | 3.0B           | MIT on the card, plus an agreement in the repository                                  | JSON with boxes               | yes   | all               |
| `qwen3_8_27b`                           | `Qwen/Qwen3.8-27B`                                      | 28B            | Apache-2.0                                                                            | Markdown, tables in HTML      | no    | api               |
| `qwen3_8_27b_fp8`                       | `Qwen/Qwen3.8-27B-FP8`                                  | 28B            | Apache-2.0                                                                            | Markdown, tables in HTML      | no    | api               |
| — (its own pipeline)                    | `PaddlePaddle/PaddleOCR-VL-1.8`                         | 0.96B + layout | Apache-2.0                                                                            | JSON blocks, tables in HTML   | yes   | PaddleOCR         |

Notes:

- The shortlist starts from the hub's [research note on DU benchmarks and models](https://github.com/ufal/atrium-project/blob/test/docs/evaluation/du-benchmarks-and-models.md)
  (atrium-project#22) and adds the Docling family and Granite Docling V2.
- `deepseek_ocr2` and `qwen3_8_27b` have no Docling preset. `qwen3_8_27b_fp8` is the same model in FP8, for a
  48 GB card. The engine builds their specification itself, and they
  run only against a server. Whether DeepSeek-OCR 2's grounding output reads with Docling's DeepSeek-OCR parser is
  checked on the first run.
- PaddleOCR-VL runs in PaddleOCR's own pipeline (its layout model, then its VLM). The harness reads its JSON.
- Left out:
  - olmOCR 2: it went to AMČR's backup-OCR evaluation (atrium-project#22, 27 September);
  - Surya OCR 2.5: restricted terms, and its card warns that transformers 5.18 or later can corrupt accented
    characters;
  - HunyuanOCR and Dolphin: their licences;
  - Nanonets-OCR2: no licence on its card.
- No public benchmark covers Czech. Published scores are context only; this run is the measure.

## What is measured

`tools/e2e_bench.py` scores pages whose text layer the light engine trusts (`digital`). On such a page the PDF holds
the exact text, so the text needs no gold set:

- **Text:** the character error rate (CER) and the normalised edit distance (NED) of the page's body text, the CER
  with diacritics removed, word recall (the words missing) and word precision. A source's CER is given three ways:
  over all characters (`cer_all`: every edit over every reference character), and the mean and median of its pages.
  The mean can mislead: on the cluster's first run one page with a 7-word reference reached 875 % and lifted
  Granite Docling V2 500M's mean to 49.6 %, with a median of 1.8 %.
- **Words absent:** words the model wrote that the page's text layer does not hold anywhere (body, furniture or
  pictures). On a born-digital page this is an exact count of invented or misread words. Those the layer holds
  once accents are set aside are counted apart: a Czech letter misread.
- **Structure:** headings, tables, pictures, captions, list items and footnotes per page, beside the light engine's.
  For each table the light engine found, the model's table with most cells in common, whether its shape is the
  same, and the cell-text F1. This is agreement with the light engine, not accuracy.
- **Cost:** seconds per page (a run's wall time over its pages, loading included) and tokens per page, the pages that stopped short (token budget, repetition, error), and
  whether the model gave boxes.
- **Not scored:** pages the ATR reads. They have no trusted text, and OCR is AMČR's. The harness counts only what
  a model wrote on them and how long it took.
- **Not yet measured:**
  - reading order across columns, beyond what CER sees;
  - TEDS, until `table_teds.py` is vendored ([benchmark](benchmark.md));
  - anything that needs a gold set: that stays with atrium-project#22.

`score --focus "CTX201900002:25,30 CTX202000362:all"` adds the pages of interest (Dana's) page by page
(`scores/focus.csv`) and per document in the report. `score --families FILE` (a `label family` line per source) adds
each source's rows per document (`scores/per_document.csv`) and the best of each family (`scores/ranking.csv`,
`scores/best.json`; `rank` recomputes them from `scores/summary.csv`). Within a family the keys are, in order:

1. every page of the manifest read: none missing, none stopped short. A source that misses a page is never best;
2. word F1 on the pages with a trusted text layer, higher first;
3. table cell F1 against the light engine's tables, higher first;
4. the CER over all characters (`cer_all`), lower first: one short page cannot outweigh the rest;
5. seconds per page, lower first.

The families `reference` (the light engine) and `mapped` (a docproc, whose text is the light engine's) are listed,
never ranked.

## The converter engine

`--engine docling-vlm` runs one preset over a whole PDF (`DOCLING_VLM_MODEL`, `DOCLING_VLM_ENGINE`; see
[configuration](../configuration.md)). Like `--engine docling`, it lays the model's structure over the light
engine's lines. The model reads pixels, which makes its text OCR, so a docproc never holds it:

- an item no light line falls into is counted (`vlm_mapping.items_unbacked`), not written;
- a table cell without a box takes the light lines of the table's box by their text, or is counted
  (`cells_unbacked`);
- a page the model placed nothing on keeps the light engine's structure (`pages_unmapped`);
- a page that stopped on its token budget, on repetition or on an error fails the run (exit 4). No docproc is
  written.

`--docling-ir-out PATH` also writes Docling's own document, with the model's text, plus one line of generation
facts per page and the run's settings. The harness reads these files. They are written even when the run fails,
and they are not paradata outputs.

## How to run it

```bash
pip install -r requirements_e2e.txt                     # pages, render, collect, score
pip install -r requirements_digital_docling_vlm.txt     # run, and --engine docling-vlm (torch first)

python api_util/digital_to_json.py X.pdf --out-dir LIGHT/              # the light docprocs, per PDF
python tools/e2e_bench.py pages --docprocs LIGHT --pdfs PDFS --run RUN  # add --sample 300 for a sample
python tools/e2e_bench.py run --pdfs PDFS --run RUN --engine docling-vlm --model granite_docling_v2_500m
python tools/e2e_bench.py run --pdfs PDFS --run RUN --engine docling --layout layout_egret_large
python tools/e2e_bench.py collect --run RUN --source light=docproc:LIGHT \
    --source granite_docling_v2_500m=docling-ir:RUN/sources/granite_docling_v2_500m
python tools/e2e_bench.py score --run RUN
```

The models of the `api` engine run behind a server (`vllm serve <repo> --served-model-name <repo>`), each in its own
environment, with `--backend api --api-url http://127.0.0.1:8000/v1/chat/completions`. A served model name keeps the
preset's own request parameters, and `DOCLING_VLM_CONCURRENCY` also sets how many pages Docling hands the engine at
a time (Docling's own default is 4). PaddleOCR-VL reads the pages `tools/e2e_bench.py render` writes, and
`collect --source paddle=paddleocr-vl:DIR` reads its `*_res.json`.

On the ÚFAL cluster a job script, kept beside the checkout and not in the repository, runs the whole comparison on a
48 GB card: the light engine, Docling's 10 standard settings, every model above over every page, PaddleOCR-VL, the
scores with Dana's pages as the focus, and the best per family. Before any model runs, it checks that each
environment's torch reaches the GPU with a small computation, and stops with the cause when it does not. It also
calls `/reformat` in its four setups and `/describe` with and without text, against the command line, and checks
the refusals, the describe layers' included. It packs the counts of every source (checked to hold no document text)
and, privately, the files of the light engine and of each family's best.

## What stays private

Docling's documents (`RUN/sources/`) and the collected pages (`RUN/collected/`) hold the models' text. For AMČR
documents they stay on the cluster and go to AMČR directly, as agreed on #5 (22 October). `report.md` and
`scores/` hold counts and rates only, never a page's text, so they can be posted on the issue.

## Sources

- DocLang: the [specification](https://github.com/doclang-project/doclang) (v0.12, read 13 December 2026) and the
  [LF AI & Data announcement](https://www.linuxfoundation.org/press/lf-ai-data-foundation-launches-doclang-specification-working-group-to-advance-an-open-standard-for-ai-native-documents)
  (9 June 2026).
- Granite Docling V2: the [technical report](https://arxiv.org/abs/2611.37727) (27 November 2026) and the
  [2B](https://huggingface.co/ibm-granite/granite-docling-v2-2b) and
  [500M](https://huggingface.co/ibm-granite/granite-docling-v2-500m) model cards.
- Docling: [SmolDocling](https://arxiv.org/abs/2503.11576), [Granite-Docling-258M](https://huggingface.co/ibm-granite/granite-docling-258M),
  the [layout models report](https://arxiv.org/abs/2509.11720), and the presets in Docling 2.158.0
  (`docling/datamodel/stage_model_specs.py`).
- The other models: their Hugging Face model cards, linked from the weights in the table above. The DeepSeek-OCR 2
  and Qwen specifications are this repository's (`api_util/digital_docling.py`, `VLM_PRESETS`).
