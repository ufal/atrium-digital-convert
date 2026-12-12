"""tests/test_describe_corpus.py — tools/describe_corpus.py, the batch describe layers (research branch).

One file per document and layer, the corpus files, and paradata that name every file read and written by file name
and SHA-512; a document whose inputs fail gets no file and makes the run exit 1; `search` reads only the run's own
embeddings.
"""

from __future__ import annotations

import hashlib
import json
import shutil

import pytest

pytest.importorskip("jsonschema")
pytest.importorskip("numpy")

from api_util import describe_embeddings as emb  # noqa: E402
from api_util import describe_items as di  # noqa: E402
from tests.describe_support import FIX, hash_factory  # noqa: E402
from tools import describe_corpus as dc  # noqa: E402


def _args(out, *extra):
    return [
        "--records",
        str(FIX / "records"),
        "--docproc",
        str(FIX / "docproc"),
        "--teitok",
        str(FIX / "teitok"),
        "--out-dir",
        str(out),
        *extra,
    ]


def _paradata(out):
    (path,) = list((out / "paradata").glob("*.json"))
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path):
    return hashlib.sha512(path.read_bytes()).hexdigest()


def test_items_and_repetition_over_the_fixtures(tmp_path):
    pytest.importorskip("datasketch")
    out = tmp_path / "out"
    assert dc.main(_args(out, "--layers", "items,repetition", "--boilerplate-min-docs", "2")) == 0
    names = sorted(p.name for p in out.iterdir() if p.is_file())
    assert names == sorted(
        [
            f"{d}.{layer}.json"
            for d in ("CTX000000003", "CTX000000004", "CTX000000031")
            for layer in ("items", "repetition")
        ]
        + ["repetition.clusters.json", "summary.json"]
    )
    para = _paradata(out)
    assert para["config"]["mode"] == "describe_corpus" and para["config"]["layers"] == [
        "items",
        "repetition",
    ]
    outputs = {(o["name"], o["sha512"]) for o in para["outputs"]}
    assert {(p.name, _sha(p)) for p in out.iterdir() if p.is_file()} == outputs
    assert all(o["stored"] is False for o in para["outputs"] + para["inputs"])
    assert {i["name"] for i in para["inputs"]} >= {
        "CTX000000004.document.json",
        "CTX000000004.atr.docproc.json",
    }
    repetition = json.loads((out / "CTX000000031.repetition.json").read_text(encoding="utf-8"))
    assert repetition["corpus"]["clusters"].startswith("repetition@")
    assert any(p["boilerplate"] for p in repetition["corpus"]["passages"])
    summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
    assert summary["documents"] == {"read": 3, "written": 3, "failed": 0}
    assert summary["repetition"]["boilerplate"] == 1


def test_a_document_that_fails_gets_no_file(tmp_path):
    pytest.importorskip("datasketch")
    records = tmp_path / "records"
    shutil.copytree(FIX / "records", records)
    broken = json.loads((records / "CTX000000031.document.json").read_text(encoding="utf-8"))
    broken["lines"][0]["block"] = "p9-b9"
    (records / "CTX000000031.document.json").write_text(json.dumps(broken), encoding="utf-8")
    out = tmp_path / "out"
    args = _args(out, "--layers", "items,repetition")
    args[1] = str(records)
    assert dc.main(args) == 1
    assert not list(out.glob("CTX000000031.*"))
    assert (out / "CTX000000004.items.json").is_file()
    (skip,) = _paradata(out)["skipped_files_detail"]
    assert skip["file"] == "CTX000000031.document.json" and di.MISMATCH in skip["reason"]


def test_embeddings_and_search_read_only_the_runs_files(tmp_path, monkeypatch):
    pytest.importorskip("datasketch")
    monkeypatch.setattr(emb, "load_encoder", hash_factory(window=40))
    out = tmp_path / "out"
    assert dc.main(_args(out, "--layers", "items,embeddings", "--embed-model", "hash-encoder")) == 0
    assert _paradata(out)["config"]["embed_model"] == "hash-encoder"
    hits = emb.search(out, "Sonda II objekt", top=3)
    assert len(hits) == 3 and hits[0]["score"] >= hits[-1]["score"]
    foreign = json.loads((out / "CTX000000003.embeddings.json").read_text(encoding="utf-8"))
    foreign["doc_id"] = "FOREIGN"
    (out / "FOREIGN.embeddings.json").write_text(json.dumps(foreign), encoding="utf-8")
    with pytest.raises(di.LayerInputError) as info:
        emb.search(out, "Sonda", top=3)
    assert "FOREIGN.embeddings.json" in info.value.detail


def test_bad_options_end_before_any_work(tmp_path, capsys):
    out = tmp_path / "out"
    for extra in (["--layers", "nonsense"], ["--layers", "topics"], ["--layers", "embeddings"]):
        args = _args(out, *extra)
        if "embeddings" in extra:
            args = args[:4] + args[6:]  # without --teitok
        with pytest.raises(SystemExit) as info:
            dc.main(args)
        assert info.value.code == 2
    assert not out.exists()
