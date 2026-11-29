"""tests/test_document_types.py — the document-type list for decision models (#8; atrium-project#83).

The list is a form list, asked from images only (atrium-project#83: image tools decide form, text
tools content). The committed ``decisions/document_type.v4.json`` is checked on its own, and, when an
atrium-keyword-extract checkout sits next to this repository, against what
``tools/build_document_types.py`` generates from that checkout's vocabulary. That check is skipped
when the checkout is absent (CI), like the parity tests of the vendored files.
"""

import importlib.util
import json
import re
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
LIST = REPO_ROOT / "decisions" / "document_type.v4.json"
SIBLING_VOCAB = (
    REPO_ROOT.parent / "atrium-keyword-extract" / "data_samples" / "vocab" / "amcr_flat.json"
)
GROUPS = ["text", "photograph", "aerial_photograph", "plan_or_map", "drawing", "unspecified"]


def _builder():
    spec = importlib.util.spec_from_file_location(
        "build_document_types", REPO_ROOT / "tools" / "build_document_types.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def doc_types():
    return json.loads(LIST.read_text(encoding="utf-8"))


def test_the_list_has_32_types_in_6_groups(doc_types):
    types = doc_types["options"]["document_type"]
    assert len(types) == 32
    assert list(doc_types["options"]["group"]) == GROUPS
    assert len(doc_types["excluded"]) == 9
    assert "32 of its 41 terms" in doc_types["sources"][0]["description"]
    assert len({t["uri"] for t in types.values()}) == 32


def test_every_type_keeps_its_amcr_identity(doc_types):
    for tid, t in doc_types["options"]["document_type"].items():
        assert re.fullmatch(r"https://api\.aiscr\.cz/id/HES-\d{6}", t["uri"])
        assert t["cs"] and t["en"]
        assert t["group"] in GROUPS
        assert re.fullmatch(r"[a-z][a-z0-9_]*", tid)


def test_the_abstain_option_is_the_unspecified_document(doc_types):
    unspecified = doc_types["options"]["document_type"]["unspecified"]
    assert unspecified["uri"].endswith("HES-001112") and unspecified["group"] == "unspecified"
    for view in doc_types["views"].values():
        assert set(view["abstain"].values()) == {"unspecified"}


def test_the_data_only_types_are_out(doc_types):
    kept = {t["uri"].rsplit("/", 1)[-1] for t in doc_types["options"]["document_type"].values()}
    assert all(e["hes"] not in kept for e in doc_types["excluded"])
    assert {e["hes"] for e in doc_types["excluded"]} >= {
        "HES-001113",
        "HES-001114",
        "HES-001115",
    }  # the 3D types


def test_each_view_matches_the_list_and_its_digest(doc_types):
    builder = _builder()
    for name, view in doc_types["views"].items():
        questions = view["questions"]
        for question in questions.values():
            assert question["type"] == "choice" and 2 <= len(question["criteria"]) <= 255
        assert view["digest"] == builder.canonical_sha512(
            {"state": view["state"], "questions": questions}
        ), name
        if "group" in questions:
            assert list(questions["group"]["criteria"]) == GROUPS
    document = doc_types["views"]["document"]["questions"]
    assert list(document["document_type"]["criteria"]) == list(
        doc_types["options"]["document_type"]
    )


def test_every_view_is_image_only(doc_types):
    views = doc_types["views"]
    assert list(views) == ["page", "figure", "document"]
    assert doc_types["version"] == 4 and doc_types["aspect"] == "form"
    assert doc_types["agreement"].startswith("pending")
    for name, view in views.items():
        assert view["modality"] == "image", name
        assert "image" in view["state"]["item"]
    assert [v["level"] for v in views.values()] == ["page", "block", "document"]
    assert views["figure"]["block_types"] == ["figure", "chart", "image"]  # atrium_page_selection's


def test_a_page_and_a_figure_are_asked_the_picture_type_and_a_document_its_full_type(doc_types):
    page, figure, document = (doc_types["views"][v] for v in ("page", "figure", "document"))
    assert list(page["questions"]) == ["group", "image_type"]
    assert list(figure["questions"]) == ["image_type"]
    assert list(document["questions"]) == ["group", "document_type"]
    types = doc_types["options"]["document_type"]
    pictures = [tid for tid, t in types.items() if t["group"] in doc_types["picture_groups"]]
    offered = list(page["questions"]["image_type"]["criteria"])
    assert offered == pictures + ["unspecified"] and len(offered) == 26
    assert list(figure["questions"]["image_type"]["criteria"]) == offered
    assert list(doc_types["options"]["image_type"]) == offered
    written = {tid for tid, t in types.items() if t["group"] == "text"}
    assert len(written) == 6 and not written & set(offered)
    assert written <= set(document["questions"]["document_type"]["criteria"])
    # a type reads the same in every view
    page_criteria = page["questions"]["image_type"]["criteria"]
    document_criteria = document["questions"]["document_type"]["criteria"]
    assert all(page_criteria[k] == document_criteria[k] for k in offered)


def test_the_questions_name_no_input(doc_types):
    for view in doc_types["views"].values():
        for question in view["questions"].values():
            assert (
                "page" not in question["instructions"]
                and "attached" not in question["instructions"]
            )
    groups = doc_types["views"]["page"]["questions"]["group"]["criteria"]
    assert all("page" not in text for text in groups.values())


def test_only_one_version_of_the_list_is_committed():
    assert sorted(p.name for p in LIST.parent.glob("document_type.v*.json")) == [LIST.name]


def test_the_source_is_pinned_by_sha512(doc_types):
    (source,) = doc_types["sources"]
    assert source["repository"] == "ufal/atrium-keyword-extract"
    assert source["path"] == "data_samples/vocab/amcr_flat.json"
    assert re.fullmatch(r"[0-9a-f]{128}", source["sha512"]) and "sha256" not in json.dumps(
        doc_types
    )


@pytest.mark.skipif(
    not SIBLING_VOCAB.is_file(), reason="no atrium-keyword-extract checkout beside this repository"
)
def test_the_committed_list_is_what_the_vocabulary_gives(doc_types):
    builder = _builder()
    built = builder.build(SIBLING_VOCAB, source_commit=doc_types["sources"][0]["commit"])
    if built["sources"][0]["sha512"] != doc_types["sources"][0]["sha512"]:
        pytest.skip(
            "the sibling vocabulary is another version than the one the list was built from"
        )
    assert built == doc_types


def test_the_builder_refuses_an_unmapped_type(tmp_path):
    builder = _builder()
    data = (
        json.loads(SIBLING_VOCAB.read_text(encoding="utf-8")) if SIBLING_VOCAB.is_file() else None
    )
    if data is None:
        pytest.skip("no atrium-keyword-extract checkout beside this repository")
    terms = data["terms"]
    terms = list(terms.values()) if isinstance(terms, dict) else terms
    terms.append(
        {
            "scheme": "dokument_typ",
            "source_id": "HES-009999",
            "cs": "nový typ",
            "en": "new type",
            "uri": "https://api.aiscr.cz/id/HES-009999",
            "broader": ["HES-000230"],
            "sort": 99,
        }
    )
    data["terms"] = terms
    vocab = tmp_path / "amcr_flat.json"
    vocab.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(SystemExit, match="unmapped"):
        builder.build(vocab, source_commit="test")
