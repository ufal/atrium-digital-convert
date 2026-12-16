"""Tests for the research engines of api_util/digital_docling.py (#5, 12-13): the standard pipeline's model
settings and `--engine docling-vlm`.

No model runs here: the VLM's reading is the real output of Granite Docling V2 500M and Granite-Docling-258M on
pages of the synthetic CTX000000004 (`tests/fixtures/e2e/`), or a stand-in result object. What is pinned:

* a VLM's text never enters the docproc, the light engine's text is never lost, table cells without boxes take
  the light lines of the table's box by their text, a page the model placed nothing on keeps its light structure;
* a page that stopped on its token budget, on repetition or on an error fails the run (D13), after the side
  files are written for the benchmark;
* the settings, their refusals, and what the paradata record (no server address).
"""

from __future__ import annotations

import json
import types
from pathlib import Path

import pytest

pytest.importorskip("pdfplumber")

from api_util import digital_docling as dd  # noqa: E402
from api_util import digital_to_json as d2j  # noqa: E402
from atrium_limits import ContentLimitError  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
PDF = REPO / "data_samples" / "pdf" / "CTX000000004.pdf"
FIX = REPO / "tests" / "fixtures" / "e2e"
V2 = FIX / "granite_docling_v2_500m"


def _ir(page: int, model: str = "granite_docling_v2_500m") -> dict:
    return json.loads(
        (FIX / model / f"CTX000000004.p{page}-{page}.docling.json").read_text(encoding="utf-8")
    )


def _merged(*pages: int) -> dict:
    """Two single-page Docling documents as one (texts and tables renumbered), as a whole-document run gives."""
    out = {
        "schema_name": "DoclingDocument",
        "pages": {},
        "texts": [],
        "tables": [],
        "pictures": [],
        "groups": [],
    }
    out["body"] = {"self_ref": "#/body", "children": []}
    out["furniture"] = {"self_ref": "#/furniture", "children": []}
    for page in pages:
        ir = _ir(page)
        out["pages"].update(ir["pages"])
        shift = {key: len(out[key]) for key in ("texts", "tables", "pictures", "groups")}

        def move(ref: str, shift: dict = shift) -> str:
            parts = ref.lstrip("#/").split("/")
            if len(parts) != 2 or parts[0] not in shift:
                return ref  # `#/body`, `#/furniture`
            return f"#/{parts[0]}/{int(parts[1]) + shift[parts[0]]}"

        for key in ("texts", "tables", "pictures", "groups"):
            for item in ir.get(key) or []:
                item = dict(item, self_ref=move(item["self_ref"]))
                item["children"] = [{"$ref": move(c["$ref"])} for c in item.get("children") or []]
                if item.get("parent"):
                    item["parent"] = {"$ref": move(item["parent"]["$ref"])}
                out[key].append(item)
        for root in ("body", "furniture"):
            out[root]["children"] += [
                {"$ref": move(c["$ref"])} for c in ir[root].get("children") or []
            ]
    return out


def _light():
    return d2j.extract_pdf(str(PDF), doc_id="CTX000000004")


def _texts(document, page):
    return sorted(line.text for line in document.pages[page - 1].lines)


# ── the mapping ───────────────────────────────────────────────────────────────


def test_a_vlm_reading_reorganises_the_light_lines_and_loses_none():
    light = _light()
    before = {p.page_index: sorted(ln.text for ln in p.lines) for p in light.pages}
    groups_p1 = [ln.group_id for ln in light.pages[0].lines]
    document = dd.docling_to_digital(_merged(4, 5), light, own_text=False)
    for page in document.pages:
        assert sorted(ln.text for ln in page.lines) == before[page.page_index]
    # Pages the model did not read keep the light engine's structure untouched.
    assert [ln.group_id for ln in document.pages[0].lines] == groups_p1
    assert document.engine == "docling-vlm"
    assert document.engine_params["vlm_mapping"] == {
        "items_unbacked": 0,
        "chars_unbacked": 0,
        "cells_unbacked": 0,
        "pages_unmapped": 7,
    }
    heading = next(ln for ln in document.pages[3].lines if ln.text.startswith("3. Popis"))
    assert heading.heading_level == 1
    header = document.pages[3].lines[0]
    assert header.region == "page_header"


def test_table_cells_without_boxes_take_the_light_lines_by_their_text():
    """DocLang and DocTags give the table's box only; "30–40" (light) and "30-40" (model) are one text."""
    document = dd.docling_to_digital(_ir(5), _light(), own_text=False)
    (table,) = document.pages[4].tables
    assert (table.n_rows, table.n_cols) == (6, 6)
    by_cell = {}
    for line in document.pages[4].lines:
        if line.group_id and line.group_id.startswith("tbl0-"):
            by_cell.setdefault(line.group_id, []).append(line.text)
    assert by_cell["tbl0-r0c3"] == ["Rozměry (cm)"]
    assert by_cell["tbl0-r3c2"] == ["zahloubená stavba"]
    assert len(by_cell) == 36


def test_text_the_model_read_that_no_light_line_holds_is_counted_never_written():
    ir = _ir(4)
    page_box = {"l": 300.0, "t": 600.0, "r": 500.0, "b": 650.0, "coord_origin": "TOPLEFT"}
    ir["texts"].append(
        {
            "self_ref": f"#/texts/{len(ir['texts'])}",
            "label": "text",
            "text": "Vymyšlený odstavec",
            "prov": [{"page_no": 4, "bbox": page_box, "charspan": [0, 18]}],
        }
    )
    ir["body"]["children"].append({"$ref": f"#/texts/{len(ir['texts']) - 1}"})
    document = dd.docling_to_digital(ir, _light(), own_text=False)
    assert "Vymyšlený odstavec" not in [ln.text for ln in document.all_lines()]
    assert document.engine_params["vlm_mapping"]["items_unbacked"] == 1
    assert document.engine_params["vlm_mapping"]["chars_unbacked"] == len("Vymyšlený odstavec")


def test_a_cell_no_light_line_reads_as_is_left_empty_and_counted():
    ir = _ir(5)
    cell = ir["tables"][0]["data"]["table_cells"][0]
    cell["text"] = "Objekt číslo"  # the light line reads "Objekt"
    document = dd.docling_to_digital(ir, _light(), own_text=False)
    assert document.engine_params["vlm_mapping"]["cells_unbacked"] == 1
    assert "Objekt" in _texts(document, 5)  # the line stays, as a stray


def test_the_standard_mapping_still_writes_docling_text_where_no_line_is():
    ir = _ir(4)
    ir["texts"].append(
        {
            "self_ref": f"#/texts/{len(ir['texts'])}",
            "label": "text",
            "text": "Docling text",
            "prov": [
                {
                    "page_no": 4,
                    "bbox": {"l": 300, "t": 600, "r": 500, "b": 650, "coord_origin": "TOPLEFT"},
                }
            ],
        }
    )
    ir["body"]["children"].append({"$ref": f"#/texts/{len(ir['texts']) - 1}"})
    document = dd.docling_to_digital(ir, _light())
    assert "Docling text" in [ln.text for ln in document.all_lines()]
    assert document.engine == "docling" and not document.engine_params


def test_squash_compares_what_texts_say():
    assert dd.squash("30–40 cm") == dd.squash("30-40  CM")
    assert dd.squash("Zpráva") != dd.squash("Zprava")


# ── settings ──────────────────────────────────────────────────────────────────


def test_the_standard_settings_default_to_the_runs_before_and_refuse_unknown_values():
    assert dd.standard_settings({}) == {
        "layout_model": "layout_heron_default",
        "table_mode": "accurate",
    }
    assert dd.standard_settings(
        {"DOCLING_LAYOUT_MODEL": "layout_egret_large", "DOCLING_TABLE_MODE": "FAST"}
    ) == {
        "layout_model": "layout_egret_large",
        "table_mode": "fast",
    }
    with pytest.raises(dd.DoclingSettingError, match="layout_heron_101"):
        dd.standard_settings({"DOCLING_LAYOUT_MODEL": "heron"})
    with pytest.raises(dd.DoclingSettingError):
        dd.standard_settings({"DOCLING_TABLE_MODE": "best"})


def test_the_vlm_settings_check_preset_engine_and_server():
    assert dd.vlm_settings({}) == {
        "model": "granite_docling_v2_500m",
        "repo": "ibm-granite/granite-docling-v2-500m",
        "engine": "transformers",
    }
    with pytest.raises(dd.DoclingSettingError, match="granite_docling_v2_2b"):
        dd.vlm_settings({"DOCLING_VLM_MODEL": "granite"})
    with pytest.raises(dd.DoclingSettingError, match="only against a server"):
        dd.vlm_settings({"DOCLING_VLM_MODEL": "qwen3_8_27b", "DOCLING_VLM_ENGINE": "transformers"})
    with pytest.raises(dd.DoclingSettingError, match="DOCLING_VLM_API_URL"):
        dd.vlm_settings({"DOCLING_VLM_MODEL": "qwen3_8_27b"})
    with pytest.raises(dd.DoclingSettingError, match="positive"):
        dd.vlm_settings(
            {
                "DOCLING_VLM_ENGINE": "api",
                "DOCLING_VLM_API_URL": "http://x/v1/chat/completions",
                "DOCLING_VLM_CONCURRENCY": "0",
            }
        )
    served = dd.vlm_settings(
        {
            "DOCLING_VLM_MODEL": "chandra_ocr2",
            "DOCLING_VLM_ENGINE": "api",
            "DOCLING_VLM_API_URL": "http://10.0.0.1:8000/v1/chat/completions",
            "DOCLING_VLM_API_MODEL": "chandra",
        }
    )
    assert served["concurrency"] == 4 and served["api_model"] == "chandra"
    assert "url" not in dd.recorded_settings(served), "a server's address never goes into paradata"


def test_a_served_model_name_keeps_the_presets_api_parameters():
    """Docling drops a preset's API parameters when the caller passes any: a name alone would lose DocLang's
    `skip_special_tokens`, so the preset's go along with it."""
    preset = {"model": "ibm-granite/granite-docling-v2-500m", "skip_special_tokens": False}
    assert dd.api_params(preset, None) == {}
    assert dd.api_params(preset, "granite") == {"model": "granite", "skip_special_tokens": False}


def test_more_requests_in_flight_raise_doclings_page_batch():
    env = {
        "DOCLING_VLM_ENGINE": "api",
        "DOCLING_VLM_API_URL": "http://127.0.0.1:8000/v1/chat/completions",
    }
    assert dd.vlm_settings(env)["page_batch_size"] == 4
    assert dd.vlm_settings({**env, "DOCLING_VLM_CONCURRENCY": "16"})["page_batch_size"] == 16
    assert "page_batch_size" not in dd.vlm_settings({})


def test_the_27b_model_has_an_fp8_preset_for_a_48_gb_card():
    preset = dd.VLM_PRESETS["qwen3_8_27b_fp8"]
    assert (preset.repo, preset.api_only, preset.boxes) == ("Qwen/Qwen3.8-27B-FP8", True, False)


def test_every_preset_has_its_weights_terms_in_para_config():
    config = (REPO / "para_config.txt").read_text(encoding="utf-8")
    rows = {
        line.split("=")[0].strip()
        for line in config.splitlines()
        if "=" in line and not line.startswith("#")
    }
    for preset in dd.VLM_PRESETS.values():
        assert preset.component in rows, preset.component
    for component in dd.LAYOUT_PRESETS.values():
        assert component in rows, component


# ── per-page facts and D13 ────────────────────────────────────────────────────


def _result(rows, ir=None, errors=()):
    """A stand-in `ConversionResult`: pages with a `vlm_response`, a document, errors."""
    pages = []
    for page, tokens, stop in rows:
        reply = types.SimpleNamespace(
            num_tokens=tokens,
            generation_time=1.5,
            stop_reason=types.SimpleNamespace(value=stop),
            error_message=None,
        )
        pages.append(
            types.SimpleNamespace(
                page_no=page, predictions=types.SimpleNamespace(vlm_response=reply)
            )
        )
    document = types.SimpleNamespace(export_to_dict=lambda: ir or {})
    return types.SimpleNamespace(pages=pages, document=document, errors=list(errors))


def test_a_reply_of_the_whole_budget_counts_as_stopped_on_length():
    facts = dd.page_facts(
        _result([(1, 100, "unspecified"), (2, 8192, "unspecified"), (3, 50, "repetition")]), 8192
    )
    assert [f["stop_reason"] for f in facts] == ["unspecified", "length", "repetition"]
    assert dd.incomplete_pages(facts) == [(2, "length"), (3, "repetition")]


def test_a_page_that_stopped_short_fails_the_run():
    facts = dd.page_facts(_result([(1, 10, "end_of_sequence"), (2, 99, "length")]))
    with pytest.raises(ContentLimitError, match=r"p\. 2 \(length\)"):
        dd.check_complete(str(PDF), facts, _result([]), page_range=(1, 2))


def test_a_failed_inference_or_a_page_never_read_is_a_failed_conversion():
    facts = dd.page_facts(_result([(1, 0, "inference_error")]))
    with pytest.raises(d2j.DigitalInputError) as caught:
        dd.check_complete(str(PDF), facts, _result([]), page_range=(1, 2))
    assert caught.value.reason == "conversion_failed" and "p. 2 not read" in str(caught.value)


def _fake_run_vlm(monkeypatch, stops):
    ir = _merged(4, 5)

    def fake(path, settings, page_range=None):
        rows = [(p, 100, stops.get(p, "end_of_sequence")) for p in range(1, 10)]
        return _result(rows, ir), 8192

    monkeypatch.setattr(dd, "run_vlm", fake)


def test_the_command_line_writes_the_docproc_side_files_and_paradata(monkeypatch, tmp_path):
    _fake_run_vlm(monkeypatch, {})
    monkeypatch.setenv("DOCLING_VLM_MODEL", "granite_docling_v2_500m")
    ir_out = tmp_path / "ir" / "CTX000000004.docling.json"
    code = d2j.main(
        [
            str(PDF),
            "--engine",
            "docling-vlm",
            "--out-dir",
            str(tmp_path),
            "--docling-ir-out",
            str(ir_out),
            "--paradata-dir",
            str(tmp_path / "paradata"),
        ]
    )
    assert code == 0
    docproc = json.loads((tmp_path / "CTX000000004.docproc.json").read_text(encoding="utf-8"))
    # docproc 1.1: every page is routed once; a page the ATR reads is in the routing only.
    assert docproc["pageCount"] == 9 and len(docproc["metadata"]["routing"]["pages"]) == 9
    assert ir_out.exists()
    facts = [
        json.loads(x)
        for x in ir_out.with_name("CTX000000004.docling.pages.jsonl").read_text().splitlines()
    ]
    assert len(facts) == 9 and facts[0]["tokens"] == 100
    run = json.loads(ir_out.with_name("CTX000000004.docling.run.json").read_text())
    assert run["settings"]["model"] == "granite_docling_v2_500m" and run["max_new_tokens"] == 8192
    (paradata,) = list((tmp_path / "paradata").glob("*.json"))
    record = json.loads(paradata.read_text(encoding="utf-8"))
    assert record["parameters"]["engine"] == "docling-vlm"
    assert record["parameters"]["docling_vlm"]["model"] == "granite_docling_v2_500m"
    assert record["parameters"]["vlm_mapping"]["items_unbacked"] == 0
    components = {c["name"]: c for c in record["components"]}
    assert components["granite-docling-v2-500m"]["license"] == "Apache-2.0"
    assert "transformers" in components and "docling" in components
    assert [o["name"] for o in record["outputs"]] == ["atr/docproc-json"], (
        "the side files are no paradata output"
    )


def test_a_page_stopped_short_leaves_the_side_files_and_no_docproc(monkeypatch, tmp_path, capsys):
    _fake_run_vlm(monkeypatch, {5: "length"})
    ir_out = tmp_path / "CTX000000004.docling.json"
    code = d2j.main(
        [
            str(PDF),
            "--engine",
            "docling-vlm",
            "--out-dir",
            str(tmp_path),
            "--docling-ir-out",
            str(ir_out),
        ]
    )
    assert code == 4
    assert "p. 5 (length)" in capsys.readouterr().err
    assert ir_out.exists() and not (tmp_path / "CTX000000004.docproc.json").exists()


def test_docling_ir_out_goes_with_a_docling_engine(capsys):
    with pytest.raises(SystemExit):
        d2j.main([str(PDF), "--docling-ir-out", "x.json"])
    assert "--docling-ir-out goes with --engine docling" in capsys.readouterr().err


def test_a_bad_setting_is_advice_with_exit_2(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("DOCLING_VLM_MODEL", "no_such_model")
    assert d2j.main([str(PDF), "--engine", "docling-vlm", "--out-dir", str(tmp_path)]) == 2
    assert "DOCLING_VLM_MODEL" in capsys.readouterr().err


def test_without_docling_the_vlm_engine_names_its_requirements():
    try:
        import docling  # noqa: F401
    except ImportError:
        with pytest.raises(RuntimeError, match="requirements_digital_docling_vlm.txt"):
            dd.run_vlm(str(PDF), dd.vlm_settings({}))
    else:
        pytest.skip("Docling is installed here")


def test_a_layout_preset_replaces_heron_among_the_components(monkeypatch):
    monkeypatch.setenv("DOCLING_LAYOUT_MODEL", "layout_egret_large")
    result = types.SimpleNamespace(
        document=types.SimpleNamespace(export_to_dict=lambda: _ir(4)), pages=[], errors=[]
    )
    monkeypatch.setattr(dd, "run_standard", lambda path, settings, page_range=None: result)
    document = dd.refine_with_docling(str(PDF), _light())
    assert "docling-layout-egret-large" in document.components
    assert "docling-layout-heron" not in document.components
    assert document.engine_params["docling"] == {
        "layout_model": "layout_egret_large",
        "table_mode": "accurate",
    }


@pytest.mark.slow
def test_live_granite_docling_v2_on_a_synthetic_page(tmp_path):
    """Needs Docling 2.158 with transformers and the model in the Hugging Face cache (or the Hub)."""
    pytest.importorskip("docling")
    settings = dd.vlm_settings({"DOCLING_VLM_MODEL": "granite_docling_v2_500m"})
    try:
        ir, facts = dd.convert_with_docling_vlm(
            str(PDF), settings, (4, 4), str(tmp_path / "x.docling.json")
        )
    except RuntimeError as exc:
        pytest.skip(f"model unavailable here: {exc}")
    assert facts[0]["page"] == 4 and facts[0]["tokens"]
    labels = {item["label"] for item in ir["texts"]}
    assert "section_header" in labels
