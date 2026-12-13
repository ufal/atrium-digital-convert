"""tests/test_describe_embeddings.py — the `embeddings` layer (api_util/describe_embeddings.py), research branch.

On a deterministic fake encoder with a small window: chunks are whole sentences of one item and one page; a
sentence over the window is split and counted (`split`), never truncated; a word over the window fails the
document; furniture and page numbers get no vector; the vectors decode to unit length.
"""

from __future__ import annotations

import pytest

pytest.importorskip("jsonschema")
np = pytest.importorskip("numpy")

from api_util import describe_embeddings as emb  # noqa: E402
from api_util import describe_items as di  # noqa: E402
from api_util import describe_layers as dl  # noqa: E402
from atrium_limits import ContentLimitError  # noqa: E402
from atrium_paradata import ParadataLogger  # noqa: E402
from tests.describe_support import REPO_ROOT, HashEncoder, hash_factory, load  # noqa: E402


def _seg(sid, page, words):
    return emb.Segment(sid, page, " ".join(f"w{sid}{i}" for i in range(words)))


def test_chunks_keep_sentences_whole_within_the_budget_and_the_page():
    enc = HashEncoder(window=12)
    units = [("U", [_seg("s-1", 1, 3), _seg("s-2", 1, 3), _seg("s-3", 1, 6), _seg("s-4", 2, 2)])]
    out = emb.chunk_units(units, enc, chunk_tokens=10)
    assert [(c.first, c.last, c.page_index) for c in out.chunks] == [
        ("s-1", "s-2", 1),
        ("s-3", "s-3", 1),
        ("s-4", "s-4", 2),
    ]
    assert out.splits == 0 and all(c.tokens <= enc.window for c in out.chunks)


def test_a_sentence_over_the_window_is_split_and_counted():
    enc = HashEncoder(window=6)
    out = emb.chunk_units([("U", [_seg("s-1", 1, 11)])], enc, chunk_tokens=6)
    assert out.splits == 1
    assert [c.part for c in out.chunks] == [(1, 3), (2, 3), (3, 3)]
    assert " ".join(c.text for c in out.chunks) == _seg("s-1", 1, 11).text  # nothing lost


def test_a_word_over_the_window_fails():
    class OneTokenWindow(HashEncoder):
        def count(self, text):
            return len(text) // 2

    with pytest.raises(ContentLimitError):
        emb.chunk_units(
            [("U", [emb.Segment("s-1", 1, "x" * 40 + " y")])], OneTokenWindow(window=5), 5
        )


def test_the_layer_from_the_fixture():
    record, docproc, teitok = load("CTX000000004")
    settings = dl.LayerSettings(encoder_factory=hash_factory(window=12), chunk_tokens=10)
    result = dl.build_layers(["embeddings"], record, docproc, teitok, settings)
    layer = result.layers["embeddings"]
    dl.validate("embeddings", layer)
    items = {c["item"] for c in layer["chunks"]}
    # Page numbers (running furniture) and the pictures without text get no vector; the plan's labels do.
    assert "CTX000000004:p3-b3" not in items and "CTX000000004:p6-b2" not in items
    assert "CTX000000004:p7-b0" in items
    assert result.splits > 0 and result.window == 12
    for row in layer["items"] + layer["pages"]:
        vec = emb.from_b64(row["vector"], layer["dim"])
        assert abs(float(np.linalg.norm(vec)) - 1.0) < 1e-5
    assert [p["page_index"] for p in layer["pages"]] == sorted(
        {c["page_index"] for c in layer["chunks"]}
    )


def test_the_split_is_a_limit_note_in_the_paradata(tmp_path):
    record, docproc, teitok = load("CTX000000004")
    settings = dl.LayerSettings(encoder_factory=hash_factory(window=12), chunk_tokens=10)
    result = dl.build_layers(["embeddings"], record, docproc, teitok, settings)
    run = ParadataLogger(
        "digital-convert", {"mode": "test"}, paradata_dir=None, config_dir=str(REPO_ROOT)
    )
    result.record(run, ["embeddings"])
    (note,) = run.limits
    assert (
        note["limit"] == emb.WINDOW_LIMIT
        and note["effect"] == "split"
        and note["count"] == result.splits
    )
    assert "embeddings" in run._parameters["describe_selection"]


def test_embeddings_need_the_teitok_file():
    record, docproc, _ = load("CTX000000004")
    with pytest.raises(di.LayerInputError) as info:
        dl.build_layers(
            ["embeddings"], record, docproc, None, dl.LayerSettings(encoder_factory=hash_factory())
        )
    assert info.value.cause == di.MISSING


def test_vectors_round_trip():
    vec = np.arange(4, dtype=np.float32)
    assert np.array_equal(emb.from_b64(emb.to_b64(vec), 4), vec)
    with pytest.raises(ValueError):
        emb.from_b64(emb.to_b64(vec), 5)
