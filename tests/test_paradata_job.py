"""The document's job crate (atrium-project#84 Q23) through `POST /reformat` and the command line.

`/reformat` takes the job crate as `paradata_job` and returns it with the call's run in digital-convert's block, every
other block as sent. `digital_to_json.py --paradata-dir` adds its run to the job crate `ATRIUM_PARADATA_JOB` names.
A command line and a service call of the conversion on the same original are one step: either replaces the other.
`/describe` is deprecated and parked: it does not take the part.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("pdfplumber")
pytest.importorskip("jsonschema")

from fastapi.testclient import TestClient  # noqa: E402

import atrium_openapi  # noqa: E402
import atrium_rocrate  # noqa: E402
from atrium_paradata import ParadataLogger  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tests" / "fixtures" / "digital"))
import make_fixtures  # noqa: E402

from api_util import digital_to_json as d2j  # noqa: E402
from service import api  # noqa: E402

client = TestClient(api.app)
_SPEC = atrium_openapi.load(REPO_ROOT / "service" / "openapi.json")
_PDF = make_fixtures.build_all()["minimal.pdf"]

pytestmark = [pytest.mark.filterwarnings("ignore::DeprecationWarning")]


def _job(tmp_path: Path, doc_id: str = "zprava") -> dict:
    """A job crate as a pipeline holds it before the conversion: one run of another service in its own block."""
    src = tmp_path / f"{doc_id}.seed.json"
    src.write_text("{}", encoding="utf-8")
    logger = ParadataLogger(
        "amcr-intake", {"script": "seed"}, paradata_dir=str(tmp_path / "earlier")
    )
    logger.add_input("atrium/document-json", path=str(src))
    record = json.loads(Path(logger.finalize()).read_text(encoding="utf-8"))
    return atrium_rocrate.put_block(atrium_rocrate.job_crate(doc_id), "amcr-intake", [record])


def _part(job: dict):
    return ("paradata-job.json", atrium_rocrate.to_json(job).encode("utf-8"), "application/json")


def _reformat(job=None, **data):
    files = {"file": ("zprava.pdf", _PDF, "application/pdf")}
    if job is not None:
        files["paradata_job"] = _part(job)
    return client.post("/reformat", files=files, data=data)


def test_reformat_returns_the_job_crate_with_its_run_added(tmp_path):
    job = _job(tmp_path)
    response = _reformat(job)
    assert response.status_code == 200, response.text
    body = response.json()
    atrium_openapi.validate_response(_SPEC, "/reformat", "post", 200, body)
    after = body["paradata_job"]
    assert atrium_rocrate.check_update(job, after, "digital-convert") == []
    assert body["paradata"] in atrium_rocrate.job_actions(after)
    assert sorted(atrium_rocrate.blocks_of(after)) == ["amcr-intake", "digital-convert"]


def test_without_the_part_the_answer_is_unchanged():
    response = _reformat()
    assert response.status_code == 200, response.text
    assert "paradata_job" not in response.json()


def test_a_rerun_follows_the_policy(tmp_path, monkeypatch):
    monkeypatch.delenv("ATRIUM_PARADATA_JOB_ON_RERUN", raising=False)
    first = _reformat(_job(tmp_path)).json()
    # Other settings on the same original are the same step: the later run replaces the earlier.
    again = _reformat(first["paradata_job"], markdown="true").json()
    (run,) = atrium_rocrate.blocks_of(again["paradata_job"])["digital-convert"]
    assert run["run_uuid"] == again["paradata"]["@id"] != first["paradata"]["@id"]
    monkeypatch.setenv("ATRIUM_PARADATA_JOB_ON_RERUN", "fail")
    refused = _reformat(again["paradata_job"])
    assert (refused.status_code, refused.json()["reason"]) == (409, "invalid_paradata_job")


@pytest.mark.parametrize(
    "raw",
    [b"not json", b"[]", b'{"@context": "https://w3id.org/ro/crate/1.2/context", "@graph": []}'],
)
def test_a_part_that_is_not_a_job_crate_is_422_before_the_conversion(raw):
    files = {
        "file": ("zprava.pdf", _PDF, "application/pdf"),
        "paradata_job": ("paradata-job.json", raw, "application/json"),
    }
    with patch.object(d2j, "prepare", side_effect=AssertionError("converted")) as prepare:
        response = client.post("/reformat", files=files)
    assert (response.status_code, response.json()["reason"]) == (422, "invalid_paradata_job")
    prepare.assert_not_called()


def test_describe_is_parked_and_takes_no_job_crate():
    operation = _SPEC["paths"]["/describe"]["post"]
    assert operation.get("deprecated") is True
    assert "paradata_job" not in json.dumps(operation)


def test_the_command_line_joins_the_job_crate_and_a_service_call_replaces_its_run(
    tmp_path, monkeypatch
):
    """With `--paradata-dir`, the run joins the job crate `ATRIUM_PARADATA_JOB` names. The service call on the same
    original is the same step whatever interface ran it, so it replaces the command line's run; the docproc each
    wrote is the same version."""
    monkeypatch.delenv("ATRIUM_PARADATA_JOB_ON_RERUN", raising=False)
    path = tmp_path / "zprava.job.json"
    path.write_text(atrium_rocrate.to_json(_job(tmp_path)), encoding="utf-8")
    monkeypatch.setenv("ATRIUM_PARADATA_JOB", str(path))
    src = tmp_path / "in" / "zprava.pdf"
    src.parent.mkdir()
    src.write_bytes(_PDF)
    out = tmp_path / "out"
    assert d2j.main([str(src), "--out-dir", str(out), "--paradata-dir", str(tmp_path / "pd")]) == 0
    cli_job = json.loads(path.read_text(encoding="utf-8"))
    (cli_run,) = atrium_rocrate.blocks_of(cli_job)["digital-convert"]
    assert cli_run["outputs"][0]["name"] == "atr/docproc-json"

    body = _reformat(cli_job).json()
    (run,) = atrium_rocrate.blocks_of(body["paradata_job"])["digital-convert"]
    assert run["run_uuid"] == body["paradata"]["@id"]
    assert run["outputs"][0]["sha512"] == cli_run["outputs"][0]["sha512"]


def test_a_conversion_without_a_paradata_file_joins_no_job_crate(tmp_path, monkeypatch):
    """A run that writes no paradata (no `--paradata-dir`, or a service call) never reads the variable."""
    path = tmp_path / "shared.job.json"
    monkeypatch.setenv("ATRIUM_PARADATA_JOB", str(path))
    src = tmp_path / "zprava.pdf"
    src.write_bytes(_PDF)
    assert d2j.main([str(src), "--out-dir", str(tmp_path / "out")]) == 0
    assert _reformat().status_code == 200
    assert not path.exists()
