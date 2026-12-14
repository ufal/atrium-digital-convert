"""The original file's distribution name (atrium-project#84, 13 December): whatever the workflow passes in.

`POST /reformat` takes it as `original_name`, the command line as `--original-name`; the paradata name
the original by it, unchanged, and by `original` without one. A name that cannot be the original's
(another AMČR distribution's, with whitespace or `://`) is refused before the conversion: 422
`invalid_original_name` from the service, exit 2 from the command line. The command line and the
service give the same action under the same name.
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

import atrium_openapi  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tests" / "fixtures" / "digital"))
import make_fixtures  # noqa: E402

from api_util import digital_to_json as d2j  # noqa: E402
from service import api  # noqa: E402

client = TestClient(api.app)
_SPEC = atrium_openapi.load(REPO_ROOT / "service" / "openapi.json")
_PDF = make_fixtures.build_all()["minimal.pdf"]

pytestmark = [pytest.mark.filterwarnings("ignore::DeprecationWarning")]


def _reformat(**data):
    return client.post(
        "/reformat", files={"file": ("zprava.pdf", _PDF, "application/pdf")}, data=data
    )


def _object_names(action: dict) -> list:
    return [entry.get("name") for entry in action.get("object") or []]


def test_without_a_name_the_original_is_original():
    response = _reformat()
    assert response.status_code == 200, response.text
    assert _object_names(response.json()["paradata"]) == ["original"]


def test_the_name_the_workflow_passed_is_kept():
    response = _reformat(original_name="soubor/pdf")
    assert response.status_code == 200, response.text
    body = response.json()
    atrium_openapi.validate_response(_SPEC, "/reformat", "post", 200, body)
    assert _object_names(body["paradata"]) == ["soubor/pdf"]


@pytest.mark.parametrize("name", ["atr/docproc-json", "a b", "https://x", "x" * 129])
def test_a_name_that_cannot_be_the_originals_is_a_422(name):
    response = _reformat(original_name=name)
    assert response.status_code == 422, response.text
    assert response.json()["reason"] == "invalid_original_name"


def test_the_command_line_names_it_as_the_service_does(tmp_path):
    pdf = tmp_path / "zprava.pdf"
    pdf.write_bytes(_PDF)
    paradata = tmp_path / "paradata"
    argv = [
        str(pdf),
        "--out-dir",
        str(tmp_path),
        "--paradata-dir",
        str(paradata),
        "--original-name",
        "soubor/pdf",
    ]
    assert d2j.main(argv) == 0
    (record,) = [json.loads(p.read_text(encoding="utf-8")) for p in paradata.glob("*.json")]
    assert [entry["name"] for entry in record["inputs"]] == ["soubor/pdf"]
    with pytest.raises(SystemExit) as exc:
        d2j.main([str(pdf), "--out-dir", str(tmp_path), "--original-name", "atrium/document-json"])
    assert exc.value.code == 2
