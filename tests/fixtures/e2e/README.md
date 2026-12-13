# End-to-end model fixtures (synthetic)

Pages of `data_samples/pdf/CTX000000004.pdf`, the invented report of the synthetic samples: no AMČR document.
`tests/test_e2e_bench.py` and `tests/test_digital_docling_vlm.py` read them; nothing here needs a model.

| Folder                     | What it is                                                                                                                      |
|----------------------------|---------------------------------------------------------------------------------------------------------------------------------|
| `granite_docling_v2_500m/` | pages 4 and 5 read by Granite Docling V2 500M (DocLang) through Docling 2.158.0's VLM pipeline, transformers on CPU, 2026-12-13 |
| `granite_docling/`         | page 5 read by Granite-Docling-258M (DocTags), the same way                                                                     |
| `paddleocr_vl/`            | page 5 written by hand in the shape of PaddleOCR-VL's `save_to_json` (PaddleOCR 3.8 docs), boxes in pixels at scale 2           |
| `markdown/`                | pages 4 and 5 written by hand in the shape of legacy `pdf_to_md` output (`## Page N`, HTML-comment cues)                        |

The Docling documents are `DoclingDocument.export_to_dict()` with the page images left out
(`digital_docling._strip_images`); each `.pages.jsonl` holds the page's generation facts as the run printed them, and each `.run.json` the
run's settings and wall time (model loading included; the 258M model's first run downloaded it).
