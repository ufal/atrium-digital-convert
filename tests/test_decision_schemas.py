"""tests/test_decision_schemas.py — the decision-model formats of decisions/ (#8; ufal/atrium-project#83).

Parked during the AMČR pilot: tools/decide_documents.py's type list and answers. Both schemas are
valid Draft 2020-12; the committed list and every example answers file pass their schema; the keys
resolve through the vendored record schema 2.0 (``atrium_document.schema.json``) and this
repository's docproc proposal schema; and the examples mean what the list asks.
"""

import json
from pathlib import Path

import pytest

jsonschema = pytest.importorskip("jsonschema")
referencing = pytest.importorskip("referencing")

from tools import build_document_types as bdt  # noqa: E402
from tools import decide_documents as dd  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
DECISIONS = REPO_ROOT / "decisions"
EXAMPLES = sorted((DECISIONS / "examples").glob("*.answers.json"))
KEYED_BY = {"page": "pages", "figure": "blocks", "document": "document"}


def _load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _validator(schema_name):
    registry = referencing.Registry()
    for path in (
        REPO_ROOT / "atrium_document.schema.json",
        REPO_ROOT / "schemas" / "docproc" / "document.atrium-proposal.schema.json",
    ):
        schema = _load(path)
        registry = registry.with_resource(schema["$id"], referencing.Resource.from_contents(schema))
    return jsonschema.Draft202012Validator(_load(DECISIONS / schema_name), registry=registry)


def _errors(validator, document):
    return [f"{list(e.absolute_path)}: {e.message}" for e in validator.iter_errors(document)]


@pytest.mark.parametrize("name", ["question_set.schema.json", "answers.schema.json"])
def test_the_schemas_are_valid_draft_2020_12(name):
    schema = _load(DECISIONS / name)
    jsonschema.Draft202012Validator.check_schema(schema)
    assert schema["$id"] == f"https://github.com/ufal/atrium-digital-convert/decisions/{name}"


def test_the_committed_list_is_the_only_set_and_passes_its_schema():
    assert [p.name for p in DECISIONS.glob("*.v*.json")] == [bdt.OUTPUT.name]
    content = _load(bdt.OUTPUT)
    assert _errors(_validator("question_set.schema.json"), content) == []
    for view in content["views"].values():
        assert view["digest"] == bdt.canonical_sha512(
            {"state": view["state"], "questions": view["questions"]}
        )
        assert set(view["abstain"]) == set(view["questions"])
    source = content["sources"][0]
    assert len(source["sha512"]) == 128 and "sha256" not in json.dumps(content)


def test_the_list_regenerates_unchanged_from_its_vocabulary():
    if not bdt.DEFAULT_VOCAB.is_file():
        pytest.skip(
            "atrium-keyword-extract's vocabulary build is not checked out beside this repository"
        )
    committed = _load(bdt.OUTPUT)
    assert bdt.without_commit(bdt.build(bdt.DEFAULT_VOCAB, "test")) == bdt.without_commit(committed)


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.name)
def test_every_example_passes_the_answers_schema(path):
    assert _errors(_validator("answers.schema.json"), _load(path)) == []


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.name)
def test_every_example_answers_its_views_questions(path):
    document = _load(path)
    view = _load(bdt.OUTPUT)["views"][document["set"]["view"]]
    rows = document[KEYED_BY[document["set"]["view"]]]
    for row in rows if isinstance(rows, list) else [rows]:
        assert set(row["answers"]) == set(view["questions"])
        for qid, answer in row["answers"].items():
            assert list(answer["probabilities"]) == list(view["questions"][qid]["criteria"])
            assert abs(sum(answer["probabilities"].values()) - 1) < 1e-3
            assert answer["choice"] == max(answer["probabilities"], key=answer["probabilities"].get)


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda d: d.update(model="clef"), "Additional properties"),
        (lambda d: d["blocks"][0].update(block="figure-1"), "does not match"),
        (lambda d: d["subject"].pop("source_sha512"), "is a required property"),
        (lambda d: d["subject"].pop("source_filename"), "is a required property"),
        (lambda d: d["subject"].update(source_filename="in/CTX000000003.pdf"), "does not match"),
        (
            lambda d: d.update(pages=[{"page_index": 1, "answers": d["blocks"][0]["answers"]}]),
            "should not be valid",
        ),
    ],
    ids=[
        "run data",
        "a block id docproc would refuse",
        "no original",
        "a hash without its file's name",
        "a path",
        "two views in one document",
    ],
)
def test_the_answers_schema_refuses_run_data_and_bad_keys(change, message):
    document = _load(DECISIONS / "examples" / "document_type.v4.figure.answers.json")
    change(document)
    assert any(message in error for error in _errors(_validator("answers.schema.json"), document))


def test_a_runs_answers_pass_the_schema(tmp_path):
    import decision_client as dc
    from tests.test_decide_documents import _docproc, _pdf

    (tmp_path / "in").mkdir()
    (tmp_path / "docproc").mkdir()
    _pdf(tmp_path / "in" / "CTX9.pdf", ["Obr. 1"], figure=True)
    _docproc(tmp_path / "docproc" / "CTX9.docproc.json")
    with dc.FakeSystemOne() as fake:
        client = dc.DecisionClient(fake.url, "fake-model", timeout_s=20, retries=0)
        dd.run(
            client,
            [tmp_path / "in" / "CTX9.pdf"],
            tmp_path / "out",
            dd.load_views(),
            list(dd.LEVELS),
            256,
            4,
            tmp_path / "docproc",
        )
    validator = _validator("answers.schema.json")
    for view in dd.LEVELS:
        (document,) = dd.read_answers(dd.answers_path(tmp_path / "out", view, 4))
        assert _errors(validator, document) == []
