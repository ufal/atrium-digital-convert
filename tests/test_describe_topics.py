"""tests/test_describe_topics.py — the `topics` layer (api_util/describe_topics.py), research branch.

The vocabulary is the records' KeyBERT keywords; the selection leaves out furniture, boilerplate and unreadable
lines; the fit sample is deterministic. With BERTopic installed (`slow`): a fit on the fixtures saves a model and a
scheme that load again, and a document's distributions name only the scheme's topics.
"""

from __future__ import annotations

import pytest

pytest.importorskip("jsonschema")
pytest.importorskip("numpy")

from api_util import describe_items as di  # noqa: E402
from api_util import describe_layers as dl  # noqa: E402
from api_util import describe_repetition as rep  # noqa: E402
from api_util import describe_topics as top  # noqa: E402
from tests.describe_support import DOCS, HashEncoder, load  # noqa: E402


def _units(doc_id):
    record, docproc, _ = load(doc_id)
    items = di.build_items(record, docproc)
    repetition = rep.document_layer(items, record, rep.RepetitionParams())
    excluded = dl.excluded_line_keys(record, repetition, True)
    return record, items, top.units_for(items, record, excluded, dl.selected_types("topics"))


def test_the_vocabulary_is_the_records_keybert_keywords():
    records = [load(d)[0] for d in DOCS]
    vocab, documents = top.keybert_vocabulary(records)
    assert documents == 3
    assert "zahloubená stavba" in vocab and "náčrt sondy 1998" in vocab
    records[0]["keywords"]["document"][0]["method"] = "yake"
    assert "sondy 1998" in top.keybert_vocabulary(records)[0]  # still on its page list


def test_the_topics_read_selected_text_only():
    _, items, units = _units("CTX000000004")
    ids = {u.unit for u in units}
    types = {i["id"]: i["type"] for i in items["items"]}
    assert ids and all(types[u] in ("running_text", "caption") for u in ids)
    text = "\n".join(u.text for u in units)
    assert "Hradiště u Horní Mezí — zpráva o výzkumu 2024" not in text  # the running header
    assert "CTX000000004:p3-b3" not in ids  # a page number only


def test_the_fit_sample_is_deterministic():
    _, _, units = _units("CTX000000004")
    a, left = top.sample(units, 5)
    b, _ = top.sample(list(reversed(units)), 5)
    assert left == len(units) - 5 and {u.unit for u in a} == {u.unit for u in b}
    assert top.sample(units, 10_000) == (list(units), 0)


@pytest.mark.slow
def test_a_fit_saves_loads_and_assigns(tmp_path):
    pytest.importorskip("bertopic")
    pytest.importorskip("umap")
    units, records = [], []
    for doc_id in DOCS:
        record, _, doc_units = _units(doc_id)
        units += doc_units
        records.append(record)
    vocab, _ = top.keybert_vocabulary(records)
    encoder = HashEncoder(window=40)
    params = top.TopicParams(min_topic_size=2, umap_neighbors=5)
    model, scheme, _ = top.fit(units, vocab, encoder, params, encoder.window)
    dl.validate("topic-scheme", scheme)
    assert scheme["units"] == len(units) and scheme["topics"]
    for topic in scheme["topics"]:
        assert all(t["term"] in vocab for t in topic["terms"])
    model_dir, scheme_path = top.save(model, scheme, tmp_path)
    assert sorted(p.name for p in model_dir.iterdir()) == sorted(
        [
            "config.json",
            "ctfidf.safetensors",
            "ctfidf_config.json",
            "topic_embeddings.safetensors",
            "topic-scheme.json",
            "topics.json",
        ]
    )
    loaded = top.load(model_dir)
    record, items, doc_units = _units("CTX000000004")
    layer = top.assign(
        loaded[0], "CTX000000004", rep.scheme_ref("topics", loaded[2]), doc_units, params
    )
    dl.validate("topics", layer)
    known = {t["topic"] for t in scheme["topics"]}
    assert {d["topic"] for row in layer["items"] for d in row["topics"]} <= known
    assert all(sum(d["p"] for d in row["topics"]) <= 1.0001 for row in layer["items"])
    assert layer["scheme"] == rep.scheme_ref("topics", scheme_path.read_bytes())
