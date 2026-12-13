"""
tests/test_cli_service_parity.py
================================
The command line and the service read the same inputs and give the same results
(atrium-project#72, the service–CLI alignment of 2026-10-26).

`api_util/digital_to_json.py` and `POST /reformat` / `POST /describe` run one converter, and since
v1.3.0-beta the two views as well: `--markdown` is `markdown=true`, `--describe` is `/describe`,
both through `service/describe.py`. What differs on purpose is pinned here too: the paradata is a
file on the command line and a `CreateAction` in the response (hub #71).

v1.4.0-beta: the paradata's parameters and counts are the same (`d2j.run_config`; the service adds
`endpoint`); an empty file and a seed that cannot be opened end alike on both sides
(`d2j.open_record`). Since atrium-project#84 both write docproc, not a record.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("pdfplumber")
pytest.importorskip("jsonschema")

from fastapi.testclient import TestClient  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tests" / "fixtures" / "digital"))
import make_fixtures  # noqa: E402

from api_util import digital_to_json as d2j  # noqa: E402
from service import api  # noqa: E402
from tests.office_support import needs_libreoffice  # noqa: E402

client = TestClient(api.app)
FIXTURES = make_fixtures.build_all()


def _cli(tmp_path: Path, name: str, *flags: str) -> Path:
    src = tmp_path / "in" / name
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_bytes(FIXTURES[name])
    out = tmp_path / "out"
    assert d2j.main([str(src), "--out-dir", str(out), *flags]) == 0
    return out


def _service(endpoint: str, name: str, **form) -> dict:
    files = {"file": (name, FIXTURES[name], "application/octet-stream")}
    response = client.post(endpoint, files=files, data=form)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize(
    "name",
    [
        "minimal.pdf",
        "table.pdf",
        "garbled.pdf",
        pytest.param("rich.docx", marks=needs_libreoffice),
        "headings.pdf",
    ],
)
def test_the_docproc_is_the_same_from_the_cli_and_from_reformat(tmp_path, name):
    """Byte for byte: the docproc carries no run data (atrium-project#84, ask 3)."""
    out = _cli(tmp_path, name)
    stem = Path(name).stem
    cli_bytes = (out / f"{stem}.docproc.json").read_bytes()
    body = _service("/reformat", name)
    assert json.loads(cli_bytes) == body["docproc"]
    assert cli_bytes == d2j.docproc_bytes(body["docproc"])


@pytest.mark.parametrize(
    "name", ["minimal.pdf", pytest.param("rich.docx", marks=needs_libreoffice)]
)
def test_markdown_is_the_same_from_the_cli_and_from_reformat(tmp_path, name):
    out = _cli(tmp_path, name, "--markdown")
    stem = Path(name).stem
    body = _service("/reformat", name, markdown="true")
    assert (out / f"{stem}.md").read_text(encoding="utf-8") == body["markdown"]


def _without_rendering_digest(reader: dict) -> dict:
    """`reader` with `rendering.sha512` left out, once checked to be a SHA-512. The digest names
    the PDF this run handed over (D23), and two runs' PDFs can differ in bytes while laying the
    document out the same (2026-11-15; the rerun test in `test_office_render.py`): it is per run."""
    rendering = reader.get("rendering")
    if not rendering:
        return reader
    digest = rendering["sha512"]
    assert len(digest) == 128 and all(c in "0123456789abcdef" for c in digest), digest
    return {**reader, "rendering": {k: v for k, v in rendering.items() if k != "sha512"}}


@pytest.mark.parametrize(
    "name", ["garbled.pdf", pytest.param("minimal.docx", marks=needs_libreoffice)]
)
def test_the_assessment_is_the_same_from_the_cli_and_from_describe(tmp_path, name):
    out = _cli(tmp_path, name, "--describe")
    stem = Path(name).stem
    report = json.loads((out / f"{stem}.describe.json").read_text(encoding="utf-8"))
    body = _service("/describe", name)
    for key in ("pages", "summary"):
        assert report[key] == body[key], key
    assert _without_rendering_digest(report["reader"]) == _without_rendering_digest(body["reader"])
    assert "stages" not in report and "stages" not in body


def test_the_describe_options_mean_the_same_on_both_sides(tmp_path):
    out = _cli(tmp_path, "minimal.pdf", "--describe", "--no-text")
    report = json.loads((out / "minimal.describe.json").read_text(encoding="utf-8"))
    body = _service("/describe", "minimal.pdf", include_text="false")
    assert report["pages"] == body["pages"]
    assert all(page.get("text") is None for page in report["pages"])


def test_the_old_stage_options_are_gone_from_both(tmp_path, capsys):
    """v2.0.0-beta: `--stages`, `--classify-pages` and the two stage URLs are no CLI options, and
    the service no longer reads `stages`; a client that still sends it gets the local assessment."""
    src = tmp_path / "minimal.pdf"
    src.write_bytes(FIXTURES["minimal.pdf"])
    for flag in (
        "--stages",
        "--classify-pages",
        "--page-classification-url",
        "--ocr-postprocess-url",
    ):
        with pytest.raises(SystemExit) as caught:
            d2j.main([str(src), "--describe", flag, "x"])
        assert caught.value.code == 2, flag
    body = _service("/describe", "minimal.pdf", stages="page-classification")
    assert "stages" not in body


def test_paradata_is_a_file_on_the_cli_and_a_create_action_in_the_service(tmp_path):
    """Kept apart on purpose (hub #71): the command line writes the run's record beside its
    outputs, the service returns it as the answer's `paradata`."""
    para = tmp_path / "paradata"
    _cli(tmp_path, "minimal.pdf", "--markdown", "--paradata-dir", str(para))
    (written,) = list(para.glob("*_digital-convert.json"))
    record = json.loads(written.read_text(encoding="utf-8"))
    assert record["config"]["markdown"] is True
    body = _service("/reformat", "minimal.pdf", markdown="true")
    assert body["paradata"]["@type"] == "CreateAction"
    served = body["paradata"]["paradataRecord"]
    assert served["config"] == {**record["config"], "endpoint": "/reformat"}
    assert (
        served["statistics"]["output_counts_by_type"]
        == record["statistics"]["output_counts_by_type"]
    )


@pytest.mark.parametrize(
    ("content", "seed", "code", "reason"),
    [
        (b"", None, 4, "corrupt"),
        (None, b"{not json", 3, "invalid_record"),
        (None, b'{"schema_version": "9.0", "doc_id": "x"}', 3, "invalid_record"),
    ],
)
def test_an_empty_file_or_an_unreadable_record_ends_alike(
    tmp_path, capsys, content, seed, code, reason
):
    data = FIXTURES["minimal.pdf"] if content is None else content
    src = tmp_path / "minimal.pdf"
    src.write_bytes(data)
    flags = ["--out-dir", str(tmp_path / "out")]
    files = {"file": ("minimal.pdf", data, "application/pdf")}
    if seed is not None:
        (tmp_path / "seed.json").write_bytes(seed)
        flags += ["--document-json", str(tmp_path / "seed.json")]
        files["document_json"] = ("seed.json", seed, "application/json")
    assert d2j.main([str(src), *flags]) == code
    assert f"] {reason}:" in capsys.readouterr().err
    response = client.post("/reformat", files=files)
    assert response.status_code == 422
    assert reason in (response.json().get("reason"), response.json().get("cause"))


def test_a_seed_is_read_alike_and_written_by_neither(tmp_path):
    """Since atrium-project#84 nothing is accreted onto the seed: its doc_id names the output on
    both sides, and neither writes a record."""
    seed = {"doc_id": "C-1", "source": {"filename": "zprava.pdf"}}
    (tmp_path / "seed.json").write_text(json.dumps(seed), encoding="utf-8")
    out = _cli(tmp_path, "minimal.pdf", "--document-json", str(tmp_path / "seed.json"))
    assert [p.name for p in out.iterdir()] == ["C-1.docproc.json"]
    response = client.post(
        "/reformat",
        files={
            "file": ("minimal.pdf", FIXTURES["minimal.pdf"], "application/pdf"),
            "document_json": ("seed.json", json.dumps(seed).encode(), "application/json"),
        },
    )
    assert response.status_code == 200 and response.json()["doc_id"] == "C-1"
    assert "document_json" not in response.json()


def _named(entries) -> list:
    return sorted((e["name"], e.get("sha512"), e.get("stored", True)) for e in entries)


#: An office document's rendered PDF is made afresh by LibreOffice in each run, and its bytes differ from one run to
#: the next (atrium-project#84 noted on 2026-11-15 that the PDF's bytes do not survive a rerun, while the layout, and
#: so the docproc, does). Two runs are compared on its name and `stored`; each must still name it by a SHA-512.
_RERENDERED = ("rendered-pdf",)


def _distributions(entries) -> list:
    """The distributions a run names (`original`, `rendered-pdf` and the `type/subtype` names) as (name, SHA-512,
    stored), the SHA-512 of a re-rendered one left out of the comparison once it is checked to be there."""
    rows = [e for e in _named(entries) if "/" in e[0] or e[0] in ("original", *_RERENDERED)]
    for name, sha, _stored in rows:
        assert isinstance(sha, str) and len(sha) == 128, (
            f"{name} is named without a SHA-512: {sha!r}"
        )
    return [(name, None if name in _RERENDERED else sha, stored) for name, sha, stored in rows]


def test_a_rendered_pdf_is_compared_by_name_and_stored_not_by_its_bytes():
    """Two renderings of one office document differ in bytes, not in name or `stored`; the docproc must match."""
    docproc = {"name": "atr/docproc-json", "sha512": "a" * 128, "stored": True}
    first = [docproc, {"name": "rendered-pdf", "sha512": "b" * 128, "stored": False}]
    second = [docproc, {"name": "rendered-pdf", "sha512": "c" * 128, "stored": False}]
    assert _distributions(first) == _distributions(second)
    assert _distributions(first) != _distributions(
        [docproc, {"name": "rendered-pdf", "sha512": "c" * 128, "stored": True}]
    )
    assert _distributions(first) != _distributions(
        [{"name": "atr/docproc-json", "sha512": "d" * 128, "stored": True}, first[1]]
    )
    with pytest.raises(AssertionError, match="without a SHA-512"):
        _distributions([{"name": "rendered-pdf", "stored": False}])


@pytest.mark.parametrize(
    "name",
    [
        "minimal.pdf",
        "garbled.pdf",
        "headings.pdf",
        pytest.param("rich.docx", marks=needs_libreoffice),
    ],
)
def test_the_paradata_name_the_same_run_on_both_sides(tmp_path, name):
    """atrium-project#84: one conversion, two entry points -- the same parameters, the same inputs and
    outputs by distribution name, SHA-512 and `stored` (an office document's `rendered-pdf` named,
    not stored, on both, its SHA-512 per run: `_distributions`), the same components and the same limits."""
    para = tmp_path / "paradata"
    _cli(tmp_path, name, "--paradata-dir", str(para))
    (written,) = list(para.glob("*_digital-convert.json"))
    cli = json.loads(written.read_text(encoding="utf-8"))
    served = _service("/reformat", name)["paradata"]["paradataRecord"]
    assert cli["parameters"] == served["parameters"]

    assert _distributions(cli["inputs"]) == _distributions(served["inputs"])
    assert _distributions(cli["outputs"]) == _distributions(served["outputs"])
    assert sorted(c["name"] for c in cli["components"]) == sorted(
        c["name"] for c in served["components"]
    )
    assert cli["limits"] == served["limits"]
    assert cli["action_status"] == served["action_status"] == "completed"


def test_the_research_layers_are_the_same_on_both_sides(tmp_path, monkeypatch):
    """Research branch: `--describe --layers` is `/describe`'s `layers`, the same layers and the same paradata."""
    pytest.importorskip("numpy")
    from api_util import describe_embeddings as emb  # noqa: PLC0415
    from tests.describe_support import FIX, hash_factory  # noqa: PLC0415

    monkeypatch.setattr(emb, "load_encoder", hash_factory(window=12))
    pdf = REPO_ROOT / "data_samples" / "pdf" / "CTX000000004.pdf"
    record = FIX / "records" / "CTX000000004.document.json"
    stored = FIX / "docproc" / "CTX000000004.atr.docproc.json"
    teitok = FIX / "teitok" / "CTX000000004.teitok.xml"
    layers = "items,repetition,embeddings"
    para = tmp_path / "paradata"
    out = tmp_path / "out"
    assert (
        d2j.main(
            [
                str(pdf),
                "--out-dir",
                str(out),
                "--describe",
                "--layers",
                layers,
                "--document-json",
                str(record),
                "--stored-docproc",
                str(stored),
                "--teitok",
                str(teitok),
                "--paradata-dir",
                str(para),
            ]
        )
        == 0
    )
    report = json.loads((out / "CTX000000004.describe.json").read_text(encoding="utf-8"))
    files = {"file": (pdf.name, pdf.read_bytes(), "application/pdf")}
    for part, path in (("document_json", record), ("docproc_json", stored), ("teitok_xml", teitok)):
        files[part] = (path.name, path.read_bytes(), "application/octet-stream")
    response = client.post("/describe", files=files, data={"layers": layers})
    assert response.status_code == 200, response.text
    body = response.json()
    assert report["layers"] == body["layers"]
    (written,) = list(para.glob("*_digital-convert.json"))
    cli = json.loads(written.read_text(encoding="utf-8"))
    served = body["paradata"]["paradataRecord"]
    assert cli["config"]["describe"] == served["config"]["describe"]
    assert cli["parameters"] == served["parameters"]
    assert _distributions(cli["inputs"]) == _distributions(served["inputs"])
    assert cli["limits"] == served["limits"]
