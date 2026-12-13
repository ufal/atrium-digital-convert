"""tests/test_e2e_bench.py — tools/e2e_bench.py, end-to-end models against the light engine (#5, 12-13).

On the synthetic samples only (`data_samples/`, `tests/fixtures/e2e/`): the manifest and its tiers, a sample that
is stratified and deterministic, every source kind normalised to elements, scores that see a model's real reading
(Granite Docling V2 500M reads pages 4 and 5 without an error), a report with no page text and the same bytes on a
second run, and `run` resuming, failing a range and exiting 1. No model runs here.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from tools import e2e_bench as eb

REPO = Path(__file__).resolve().parent.parent
LIGHT = REPO / "data_samples" / "docproc" / "light"
DOCLING = REPO / "data_samples" / "docproc" / "docling"
PDFS = REPO / "data_samples" / "pdf"
FIX = REPO / "tests" / "fixtures" / "e2e"


def _pages(run, *extra):
    assert (
        eb.main(["pages", "--docprocs", str(LIGHT), "--pdfs", str(PDFS), "--run", str(run), *extra])
        == 0
    )
    with open(run / "manifest.csv", newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _collect(run, *specs, scale=None):
    args = ["collect", "--run", str(run)]
    for spec in specs:
        args += ["--source", spec]
    if scale:
        args += ["--scale", str(scale)]
    return eb.main(args)


def _summary(run):
    with open(run / "scores" / "summary.csv", newline="", encoding="utf-8") as fh:
        return {(r["source"], r["tier"]): r for r in csv.DictReader(fh)}


# ── pages ─────────────────────────────────────────────────────────────────────


def test_the_manifest_tiers_the_pages_and_only_trusted_pages_get_a_reference(tmp_path):
    rows = _pages(tmp_path)
    assert len(rows) == 17
    tiers = {(r["file"], int(r["page_num"])): r["tier"] for r in rows}
    assert tiers[("CTX000000004", 5)] == "table"
    assert tiers[("CTX000000004", 6)] == "picture"
    assert tiers[("CTX000000004", 7)] == "atr"  # the scanned plan
    assert {t for (doc, _), t in tiers.items() if doc in ("CTX000000005", "CTX000000006")} == {
        "atr"
    }
    assert (tmp_path / "reference" / "CTX000000004" / "CTX000000004-5.json").exists()
    assert not (tmp_path / "reference" / "CTX000000004" / "CTX000000004-7.json").exists()
    ref = json.loads(
        (tmp_path / "reference" / "CTX000000004" / "CTX000000004-5.json").read_text(
            encoding="utf-8"
        )
    )
    assert ref["tables"][0][0][:2] == ["Objekt", "Sonda"]
    assert "Hradiště" in ref["texts"]["furniture"] and "Hradiště" not in ref["texts"]["body"]


def test_a_sample_is_stratified_deterministic_and_recorded(tmp_path):
    first = _pages(tmp_path / "a", "--sample", "6", "--seed", "3")
    second = _pages(tmp_path / "b", "--sample", "6", "--seed", "3")
    assert first == second and len(first) == 6
    assert {r["tier"] for r in first} >= {"atr", "text"}
    (paradata,) = list((tmp_path / "a" / "paradata").glob("*.json"))
    limits = json.loads(paradata.read_text(encoding="utf-8"))["limits"]
    assert limits[0]["limit"] == "e2e_sample_pages" and limits[0]["effect"] == "sampled"
    assert limits[0]["count"] == 11


def test_ranges_group_consecutive_pages():
    assert eb.ranges([9, 1, 2, 3, 7, 10]) == [(1, 3), (7, 7), (9, 10)]


# ── sources ───────────────────────────────────────────────────────────────────


def test_a_docling_document_becomes_elements_with_boxes_and_facts(tmp_path):
    _pages(tmp_path)
    assert _collect(tmp_path, f"v2=docling-ir:{FIX / 'granite_docling_v2_500m'}") == 0
    page = json.loads(
        (tmp_path / "collected" / "v2" / "CTX000000004" / "CTX000000004-5.json").read_text("utf-8")
    )
    kinds = [e["type"] for e in page["elements"]]
    assert kinds[:2] == ["header", "heading"] and "table" in kinds
    table = next(e for e in page["elements"] if e["type"] == "table")
    assert len(table["rows"]) == 6 and table["rows"][1][2] == "jáma"
    assert all(len(e["bbox"]) == 4 for e in page["elements"])
    assert page["facts"]["tokens"] == 243
    assert page["facts"]["seconds"] == 19.8, (
        "a page's cost is its run's wall time over the run's pages"
    )
    source = json.loads((tmp_path / "collected" / "v2" / "source.json").read_text())
    assert source == {"label": "v2", "kind": "docling-ir", "pages": 2, "expected": 17}


def test_paddleocr_vl_boxes_are_pixels_turned_into_points(tmp_path):
    _pages(tmp_path)
    assert _collect(tmp_path, f"paddle=paddleocr-vl:{FIX / 'paddleocr_vl'}") == 0
    page = json.loads(
        (tmp_path / "collected" / "paddle" / "CTX000000004" / "CTX000000004-5.json").read_text(
            "utf-8"
        )
    )
    kinds = [e["type"] for e in page["elements"]]
    assert kinds == ["header", "heading", "caption", "table", "footer"]
    assert page["elements"][1]["bbox"] == [70.0, 79.0, 191.0, 94.0]
    assert page["elements"][3]["rows"][3][2] == "zahloubená stavba"


def test_markdown_splits_at_its_page_headings(tmp_path):
    pages = eb.markdown_pages((FIX / "markdown" / "CTX000000004.md").read_text(encoding="utf-8"))
    assert sorted(pages) == [4, 5]
    kinds = [e["type"] for e in pages[5]]
    assert kinds == ["heading", "paragraph", "table", "list_item", "list_item", "picture"]
    assert pages[5][2]["rows"] == [
        ["Objekt", "Sonda", "Typ"],
        ["1", "II", "jáma"],
        ["2", "II", "kůlová jamka"],
    ]
    assert "BBOX" not in json.dumps(pages[4])


def test_a_source_spec_is_checked():
    with pytest.raises(Exception, match="LABEL=KIND:PATH"):
        eb.parse_source("nolabel")
    with pytest.raises(Exception, match="KIND is one of"):
        eb.parse_source("x=pdf:/tmp")


# ── scores ────────────────────────────────────────────────────────────────────


def test_text_scores_see_words_the_pdf_does_not_hold():
    layer = "Sonda II odkryla val. Hradiště u Horní Mezí"
    scores = eb.word_scores("Sonda II odkryla val.", "Sonda II odkryla hrad.", layer)
    assert scores["words_missing"] == 1 and scores["words_absent"] == 1
    assert scores["words_absent_diacritic"] == 0
    accent = eb.word_scores("Hradiště", "Hradiste", "Hradiště u Horní Mezí")
    assert accent["words_absent"] == 1 and accent["words_absent_diacritic"] == 1
    assert eb.char_scores("archeolo-\ngický nález", "archeologický nález")["cer"] == 0.0
    assert eb.char_scores("Zpráva", "Zprava")["cer_nodia"] == 0.0


def test_tables_pair_by_shared_cells():
    ref = [[["a", "b"], ["1", "2"]], [["x", "y", "z"]]]
    hyp = [[["x", "y", "z"]], [["a", "b"], ["1", "2"], ["", ""]]]
    out = eb.table_agreement(ref, hyp)
    assert out["tables_paired"] == 2 and out["table_shape_equal"] == 2 and out["cell_f1"] == 1.0
    assert eb.table_agreement(ref, [])["tables_paired"] == 0


def test_the_report_scores_every_source_holds_no_text_and_is_stable(tmp_path):
    _pages(tmp_path)
    assert (
        _collect(
            tmp_path,
            f"light=docproc:{LIGHT}",
            f"docling=docproc:{DOCLING}",
            f"granite_docling_v2_500m=docling-ir:{FIX / 'granite_docling_v2_500m'}",
            f"paddle=paddleocr-vl:{FIX / 'paddleocr_vl'}",
            f"legacy=markdown:{FIX / 'markdown'}",
        )
        == 0
    )
    assert eb.main(["score", "--run", str(tmp_path)]) == 0
    report = (tmp_path / "report.md").read_text(encoding="utf-8")
    summary = _summary(tmp_path)
    light = summary[("light", "all")]
    assert float(light["cer_mean"]) == 0.0 and float(light["cer_all"]) == 0.0
    assert float(light["word_recall"]) == 1.0
    v2 = summary[("granite_docling_v2_500m", "all")]
    assert (v2["pages_scored"], v2["pages_missing"]) == ("2", "15")
    assert float(v2["word_recall"]) == 1.0 and float(v2["words_absent_per_1k"]) == 0.0
    assert v2["table_shape_equal"] == "1"
    # Docling's standard pipeline spells the letter-spaced caption of page 6 out letter by letter.
    with open(tmp_path / "scores" / "pages.csv", newline="", encoding="utf-8") as fh:
        rows = {
            (r["source"], r["page_num"]): r
            for r in csv.DictReader(fh)
            if r["file"] == "CTX000000004"
        }
    assert int(rows[("docling", "6")]["words_absent"]) > 0
    assert rows[("light", "7")]["status"] == "unscored"
    for word in ("Sonda", "zahloubená", "Objekt"):
        assert word not in report
    first = report
    assert eb.main(["score", "--run", str(tmp_path)]) == 0
    assert (tmp_path / "report.md").read_text(encoding="utf-8") == first


# ── run ───────────────────────────────────────────────────────────────────────


def test_run_reads_ranges_resumes_and_fails_a_range(tmp_path, monkeypatch):
    from api_util import digital_docling as dd
    from atrium_limits import ContentLimitError

    _pages(tmp_path, "--docs", "CTX000000004")
    calls = []

    def fake(path, settings, page_range, ir_out):
        calls.append(page_range)
        dd.write_side_files(ir_out, {}, [], {"settings": dd.recorded_settings(settings)})
        raise ContentLimitError("vlm_max_new_tokens", "stopped", 1, "p. 9 (length)")

    monkeypatch.setattr(dd, "convert_with_docling_vlm", fake)
    args = [
        "run",
        "--pdfs",
        str(PDFS),
        "--run",
        str(tmp_path),
        "--engine",
        "docling-vlm",
        "--model",
        "smoldocling",
    ]
    assert eb.main(args) == 1
    assert calls == [(1, 9)]
    run = json.loads(
        (tmp_path / "sources" / "smoldocling" / "CTX000000004.p1-9.docling.run.json").read_text()
    )
    assert run["complete"] is False and "p. 9" in run["error"]
    assert eb.main(args) == 1 and calls == [(1, 9), (1, 9)], "an incomplete range is read again"


def test_run_skips_complete_ranges(tmp_path, monkeypatch):
    from api_util import digital_docling as dd

    _pages(tmp_path, "--docs", "CTX000000004")
    calls = []

    def fake(path, settings, page_range, ir_out):
        calls.append(page_range)
        dd.write_side_files(ir_out, {}, [], {})
        return {}, []

    monkeypatch.setattr(dd, "convert_with_docling_vlm", fake)
    args = [
        "run",
        "--pdfs",
        str(PDFS),
        "--run",
        str(tmp_path),
        "--engine",
        "docling-vlm",
        "--label",
        "m",
    ]
    assert eb.main(args) == 0
    assert eb.main(args) == 0
    assert calls == [(1, 9)]
    runs = [
        json.loads(p.read_text())
        for p in sorted((tmp_path / "paradata").glob("*.json"))
        if json.loads(p.read_text())["config"]["mode"] == "e2e_bench run"
    ]
    assert len(runs) == 2
    record = runs[0]
    assert "granite-docling-v2-500m" in {c["name"] for c in record["components"]}
    assert [i["name"] for i in record["inputs"]] == ["CTX000000004.pdf"]


# ── focus pages, per document, the best per family ───────────────────────────


def test_focus_pages_parse_ranges_lists_and_whole_documents():
    focus = eb.parse_focus("CTX200802472:201,223-225 CTX202000362:all")
    assert focus == {"CTX200802472": {201, 223, 224, 225}, "CTX202000362": None}
    assert eb.in_focus(focus, "CTX202000362", 17) and not eb.in_focus(focus, "CTX200802472", 222)
    with pytest.raises(Exception, match="pages as"):
        eb.parse_focus("CTX1:x")


def test_the_cer_over_all_characters_is_not_led_by_one_short_page():
    long_page = {"status": "ok", **eb.char_scores("a" * 1000, "a" * 990), "ref_words": 1}
    short_page = {
        "status": "ok",
        **eb.char_scores("abc", "abcdefghijklmnopqrstuvwxyz"),
        "ref_words": 1,
    }
    assert (long_page["edits"], long_page["ref_chars"]) == (10, 1000)
    assert short_page["cer"] > 7
    out = eb.summarise([long_page, short_page])
    assert out["cer_mean"] > 3.5, "the mean is led by the 3-character page"
    assert out["cer_all"] == pytest.approx((10 + 23) / 1003)


def _summary_row(
    source, recall, precision, missing=0, incomplete=0, cell=None, seconds=None, cer=0.1
):
    return {
        "source": source,
        "tier": "all",
        "word_recall": recall,
        "word_precision": precision,
        "pages_missing": missing,
        "pages_incomplete": incomplete,
        "cell_f1_mean": cell,
        "cer_all": cer,
        "seconds_per_page": seconds,
    }


def test_the_best_of_a_family_read_every_page_then_has_the_best_words():
    summary = [
        _summary_row("fast_but_stopped", 1.0, 1.0, incomplete=1),
        _summary_row("good", 0.98, 0.99, cell=0.9, seconds=2.0),
        _summary_row("good_slower", 0.98, 0.99, cell=0.9, seconds=3.0),
        _summary_row("good_more_edits", 0.98, 0.99, cell=0.9, seconds=1.0, cer=0.2),
        _summary_row("worse", 0.90, 0.99),
        _summary_row("light", 1.0, 1.0),
        _summary_row("only_stopped", 1.0, 1.0, missing=3),
        _summary_row("stray", 0.5, 0.5),
    ]
    families = {
        "fast_but_stopped": "vlm",
        "good": "vlm",
        "good_slower": "vlm",
        "good_more_edits": "vlm",
        "worse": "vlm",
        "light": "reference",
        "only_stopped": "general",
    }
    ranking, best = eb.rank_sources(summary, families)
    assert best == {"vlm": "good", "unassigned": "stray"}, (
        "an incomplete source is never best; ties go by time"
    )
    order = [r["source"] for r in ranking if r["family"] == "vlm"]
    assert order == ["good", "good_slower", "good_more_edits", "worse", "fast_but_stopped"], (
        "the CER over all characters comes before time"
    )
    assert next(r for r in ranking if r["source"] == "light")["rank"] == ""


def test_score_writes_per_document_rows_the_ranking_and_the_focus_pages(tmp_path):
    _pages(tmp_path)
    _collect(
        tmp_path,
        f"light=docproc:{LIGHT}",
        f"docling=docproc:{DOCLING}",
        f"v2=docling-ir:{FIX / 'granite_docling_v2_500m'}",
    )
    families = tmp_path / "families.tsv"
    families.write_text(
        "# label family\nlight reference\ndocling docling-standard\nv2 docling-vlm\n"
    )
    assert (
        eb.main(
            [
                "score",
                "--run",
                str(tmp_path),
                "--families",
                str(families),
                "--focus",
                "CTX000000004:5-6",
            ]
        )
        == 0
    )
    best = json.loads((tmp_path / "scores" / "best.json").read_text())
    assert best == {"docling-standard": "docling"}, "v2 read 2 of 17 pages: complete sources only"
    with open(tmp_path / "scores" / "per_document.csv", newline="", encoding="utf-8") as fh:
        docs = list(csv.DictReader(fh))
    assert {(r["source"], r["family"]) for r in docs} >= {
        ("v2", "docling-vlm"),
        ("light", "reference"),
    }
    assert len(docs) == 3 * 3
    with open(tmp_path / "scores" / "focus.csv", newline="", encoding="utf-8") as fh:
        focus = list(csv.DictReader(fh))
    assert {(r["page_num"]) for r in focus} == {"5", "6"} and len(focus) == 6
    report = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "## Best per family" in report and "## Pages of interest" in report
    assert eb.main(["rank", "--run", str(tmp_path), "--families", str(families)]) == 0
    assert json.loads((tmp_path / "scores" / "best.json").read_text()) == best


def test_a_sample_always_holds_the_pages_it_must(tmp_path):
    rows = _pages(tmp_path, "--sample", "3", "--seed", "1", "--include", "CTX000000004:5,9")
    pages = {(r["file"], int(r["page_num"])) for r in rows}
    assert {("CTX000000004", 5), ("CTX000000004", 9)} <= pages and len(rows) <= 5
