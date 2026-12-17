# Configuration

Every setting of the converter and the service.

Every setting is an environment variable. [`.env.example`](../.env.example) is the complete ledger
(`tests/test_env_contract.py` keeps it complete).

| Variable                                            | Default                   | Meaning                                                                                                                                  |
|-----------------------------------------------------|---------------------------|------------------------------------------------------------------------------------------------------------------------------------------|
| `MAX_UPLOAD_MB`, `MAX_PAGES`, `MAX_CONCURRENT_JOBS` | 250, 2000, 2              | limits: `MAX_PAGES` on both sides; `MAX_UPLOAD_MB` in the service, and in the CLI's shared reader; `MAX_CONCURRENT_JOBS` the service's   |
| `FURNITURE_ONLY_IMAGE_COVERAGE`                     | 0.85                      | a page with only header/footer text over images covering this much, or whose images cannot be measured, is `none`                        |
| `BOLD_HEADING_MAX_SHARE`                            | 0.25                      | bold body-size titles are headings up to this share of bold text; 0 = off                                                                |
| `LOST_LETTER_WORD_SHARE`                            | 0.05                      | a PDF page whose words (header and footer too) lose a letter (U+FFFD) in this share, two or more, is `garbled`, re-read; 0 = off         |
| `LOST_LETTER_DOCUMENT_SHARE`                        | 0                         | when this share of a PDF's text-layer pages are `garbled`, its other text-layer pages with a letter are too, re-read; 0 = off            |
| `FIGURE_MIN_PAGE_SHARE`, `FIGURE_MAX_PAGE_SHARE`    | 0.03, 0.9                 | a PDF picture (images and drawings close together merged) is a `figure` only between these shares of its page: logos and backgrounds not |
| `FIGURE_MIN_IMAGE_SHARE`                            | 0.01                      | the lower floor of a PDF picture that holds a raster image (a photo); `FIGURE_MIN_PAGE_SHARE` stays for drawings alone                   |
| `FIGURE_MERGE_GAP_PT`                               | 10                        | PDF images and drawings closer than this (pt) on a page are one picture                                                                  |
| `MAX_LINE_CHARS`                                    | 1000                      | text-only inputs and spreadsheet rows: longer lines are wrapped, each wrap a `split` in the paradata; 0 = never                          |
| `LIBREOFFICE_BIN`, `LIBREOFFICE_TIMEOUT_S`          | `soffice`, 120 s          | DOC/XLS/XLSX conversion and the rendering of every office document (DOCX, DOC, ODT, RTF)                                                 |
| `DOCLING_ARTIFACTS_PATH`                            | unset                     | Docling's model directory (`--engine docling`)                                                                                           |
| `DOCLING_LAYOUT_MODEL`                              | `layout_heron_default`    | `--engine docling`'s layout preset: `layout_heron_101`, `layout_egret_medium`, `_large`, `_xlarge` from the Hugging Face cache           |
| `DOCLING_TABLE_MODE`                                | `accurate`                | `--engine docling`'s TableFormer mode: `accurate` or `fast`                                                                              |
| `DOCLING_VLM_MODEL`                                 | `granite_docling_v2_500m` | research: `--engine docling-vlm`'s model ([end-to-end models](evaluation/e2e-models.md))                                                 |
| `DOCLING_VLM_ENGINE`                                | `transformers`            | research: `transformers` or `vllm` in process, `api` against an OpenAI-compatible server (two models run only there)                     |
| `DOCLING_VLM_API_URL`, `DOCLING_VLM_API_MODEL`      | unset                     | research, with `api`: the server's chat completions address (never recorded) and the name it serves the model under                      |
| `DOCLING_VLM_CONCURRENCY`, `DOCLING_VLM_TIMEOUT_S`  | 4, 600 s                  | research, with `api`: requests in flight (and pages per Docling batch), and the time one page may take                                   |
| `DESCRIBE_EMBED_MODEL`                              | `BAAI/bge-m3`             | research: the encoder of the `embeddings` layer, from the local Hugging Face cache ([describe layers](reference/describe-layers.md))     |
| `DESCRIBE_TOPIC_MODEL`                              | unset                     | research: a topic model folder `tools/describe_corpus.py --fit-topics` wrote; without it `/describe` answers `topics` with 501           |

The full table of limits, with what happens over each one, is in
[the runbook's limits](../service/README.md#limits). `GET /info` reports the value in force.
[Parked features](reference/parked.md) describes `/describe`.
