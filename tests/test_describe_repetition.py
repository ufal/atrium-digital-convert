"""tests/test_describe_repetition.py — the `repetition` layer (api_util/describe_repetition.py), research branch.

Running furniture by line, band and page count; duplicates by exact Jaccard inside a document; corpus clusters across
documents, the same on every run, a cluster over enough documents being boilerplate. Passages are items and line
runs, never copied text.
"""

from __future__ import annotations

import json

import pytest

pytest.importorskip("jsonschema")

from api_util import describe_items as di  # noqa: E402
from api_util import describe_layers as dl  # noqa: E402
from api_util import describe_repetition as rep  # noqa: E402
from tests.describe_support import DOCS, load  # noqa: E402


def _layer(doc_id, params=None):
    record, docproc, _ = load(doc_id)
    items = di.build_items(record, docproc)
    return items, record, rep.document_layer(items, record, params or rep.RepetitionParams())


def test_the_running_header_and_page_numbers_are_furniture():
    _, _, layer = _layer("CTX000000004")
    dl.validate("repetition", layer)
    top, bottom = layer["furniture"]
    assert top["band"] == "top" and top["text"] == "Hradiště u Horní Mezí — zpráva o výzkumu 2024"
    assert top["pages"] == [3, 4, 5, 6, 8, 9]
    # The page numbers differ, digits masked they are one line.
    assert bottom["band"] == "bottom" and bottom["pages"] == [3, 4, 5, 6, 8, 9]
    assert {x["page"] for x in bottom["lines"]} == {"3", "4", "5", "6", "8", "9"}
    assert layer["duplicates"] == []


def test_furniture_needs_its_number_of_pages():
    _, _, layer = _layer("CTX000000004", rep.RepetitionParams(furniture_min_pages=7))
    assert layer["furniture"] == []


def test_a_paragraph_repeated_in_a_document_is_a_duplicate():
    _, _, layer = _layer("CTX000000031")
    (dup,) = layer["duplicates"]
    assert dup["kind"] == "items" and dup["similarity"] == 1.0
    assert [m["item"] for m in dup["members"]] == ["CTX000000031:p2-b2", "CTX000000031:p3-b1"]
    assert dup["members"][1]["lines"] == [{"page": "3", "from": 3, "to": 4}]


def test_short_items_take_part_in_no_duplicate():
    _, _, layer = _layer("CTX000000031", rep.RepetitionParams(min_words=40))
    assert layer["duplicates"] == []


def test_shingles_ignore_case_and_spacing():
    assert (
        rep.jaccard(rep.shingles("Sonda  II, objekt 3"), rep.shingles("sonda ii objekt 3")) == 1.0
    )
    assert rep.jaccard(rep.shingles("objekt 1"), rep.shingles("objekt 2")) < 1.0


def test_corpus_clusters_are_boilerplate_across_documents_and_stable():
    pytest.importorskip("datasketch")
    docs = [_layer(d)[:2] for d in DOCS]
    params = rep.RepetitionParams(boilerplate_min_docs=2)
    clusters, refs = rep.corpus_clusters(docs, params)
    dl.validate("repetition-clusters", clusters)
    assert [c["id"] for c in clusters["clusters"]] == ["c00001", "c00002"]
    method, notice = clusters["clusters"]
    assert method["boilerplate"] and method["documents"] == 2
    assert [p["item"] for p in method["passages"]] == ["CTX000000004:p3-b2", "CTX000000031:p1-b2"]
    assert not notice["boilerplate"] and notice["documents"] == 1
    assert {r["cluster"] for r in refs["CTX000000031"]} == {"c00001", "c00002"}
    again, _ = rep.corpus_clusters(docs, params)
    assert json.dumps(again) == json.dumps(clusters)


def test_boilerplate_lines_leave_the_topics():
    pytest.importorskip("datasketch")
    docs = [_layer(d)[:2] for d in DOCS]
    _, refs = rep.corpus_clusters(docs, rep.RepetitionParams(boilerplate_min_docs=2))
    items, record, layer = _layer("CTX000000031")
    layer["corpus"] = {"clusters": "repetition@" + "0" * 16, "passages": refs["CTX000000031"]}
    dl.validate("repetition", layer)
    topics = dl.excluded_line_keys(record, layer, boilerplate=True)
    embeddings = dl.excluded_line_keys(record, layer, boilerplate=False)
    method = {("1", n) for n in range(5, 9)}
    assert method <= topics and not method & embeddings
    assert ("1", 1) in topics and ("1", 1) in embeddings  # the running header


def test_a_corpus_file_is_named_by_its_digest():
    ref = rep.scheme_ref("repetition", b"{}")
    assert ref.startswith("repetition@") and len(ref.split("@")[1]) == 16
