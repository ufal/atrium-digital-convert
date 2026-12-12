# Describe-layer fixtures (synthetic)

Everything here is invented, in the world of the synthetic `CTX000000001`–`6` samples. These are no AMČR documents
and say nothing about how any tool does on real reports.

| Document       | What it is                                                                                                                          |
|----------------|-------------------------------------------------------------------------------------------------------------------------------------|
| `CTX000000004` | `data_samples/pdf/CTX000000004.pdf` on the mixed route: page 7 (a scanned plan) goes to the ATR, so the stored docproc is the ATR's |
| `CTX000000031` | three typewritten pages, all to the ATR; its method paragraph is `CTX000000004`'s, and a notice paragraph repeats on pages 2 and 3  |
| `CTX000000003` | the hub's chain sample: a real record, docproc and TEITOK file of the four-tool chain                                               |

## Where each file comes from

- `docproc/CTX000000004.atr.docproc.json`: the hub's ATR stand-in (atrium-project `74a9537`,
  `tools/e2e/atr_standin.py`) over `data_samples/docproc/light/CTX000000004.docproc.json`, with
  `--ocr-text 7=<the plan's six labels>`.
- `docproc/CTX000000031.atr.docproc.json`: written by hand in the stand-in's shape.
- `base/*.document.json`: atrium-ocr-postprocess `b51dd5a`, `build_record.py --no-score`. `CTX000000004` was built
  with `--text-layer-docproc data_samples/docproc/light/CTX000000004.docproc.json`, so its text-layer lines are kept
  and linked to the ATR's blocks.
- `records/CTX000000004.document.json`, `records/CTX000000031.document.json` and their `teitok/` files:
  [`make_describe_fixtures.py`](make_describe_fixtures.py) from `base/`. It adds the marks of the later steps by
  rule, not by any model: line scores, page categories, KeyBERT-shaped keywords, entities, controlled terms, and a
  TEITOK file with a naive sentence split. `--verify` checks that the committed files are current
  (`tests/test_describe_items.py` runs it).
- `records/CTX000000003.document.json`, `teitok/CTX000000003.teitok.xml` and `docproc/CTX000000003.atr.docproc.json`:
  copies of atrium-project `fixtures/chain/CTX000000003/records/4_kw.json`, its TEITOK file and
  `fixtures/e2e/docproc/CTX000000003.atr.docproc.json` (at `74a9537`). The chain sample's LINDAT outputs are
  format samples only (atrium-project#78).

```bash
python3 tests/fixtures/describe/make_describe_fixtures.py            # write records/ and teitok/ again
python3 tests/fixtures/describe/make_describe_fixtures.py --verify
```
