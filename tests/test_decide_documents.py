"""tests/test_decide_documents.py — the document type of documents, pages and figures (#8; atrium-project#83).

No model or network: ``decision_client.FakeSystemOne`` answers on 127.0.0.1. The PDFs are written
here: pages with one line of text in their text layer and, where a figure is tested, a black box,
rendered by pypdfium2. The text layer is never sent: the type is the document's form, read from its
images (atrium-project#83). Office rendering is replaced by a stand-in: LibreOffice is not needed.
"""

import base64
import csv
import hashlib
import io
import json
from pathlib import Path

import pytest

pytest.importorskip("pypdfium2")
Image = pytest.importorskip("PIL.Image")
ImageStat = pytest.importorskip("PIL.ImageStat")

import atrium_page_selection  # noqa: E402
import decision_client as dc  # noqa: E402
from atrium_paradata import RENDERED_PDF_DISTRIBUTION  # noqa: E402
from tools import decide_documents as dd  # noqa: E402

_PAGE = (
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 400] /Contents {c} 0 R "
    "/Resources << /Font << /F1 9 0 R >> >> >>"
)
#: A figure on a 300 x 400 pt page, as docproc boxes it (top-left origin): x 30-150, y 50-200.
FIGURE_BOX = [30.0, 50.0, 150.0, 200.0]
RUN_FIELDS = {
    "model",
    "served_on",
    "status",
    "error",
    "lane",
    "latency_ms",
    "attempts",
    "input_tokens",
}


def _pdf(path: Path, lines, figure: bool = False) -> Path:
    """A minimal PDF, one page per line of text (Helvetica); with *figure*, page 1 also carries a
    black box at FIGURE_BOX. pdfium rebuilds the missing xref."""
    objects = ["<< /Type /Catalog /Pages 2 0 R >>"]
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(len(lines)))
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(lines)} >>")
    for i, line in enumerate(lines):
        stream = f"BT /F1 18 Tf 30 350 Td ({line}) Tj ET"
        if figure and i == 0:
            x0, y0, x1, y1 = FIGURE_BOX
            stream += f"\nq 0 0 0 rg {x0} {400 - y1} {x1 - x0} {y1 - y0} re f Q"
        objects.append(_PAGE.format(c=4 + 2 * i))
        objects.append(f"<< /Length {len(stream)} >> stream\n{stream}\nendstream")
    while len(objects) < 8:
        objects.append("<< >>")
    objects.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    body = "".join(f"{n} 0 obj {obj} endobj\n" for n, obj in enumerate(objects, start=1))
    path.write_bytes(f"%PDF-1.4\n{body}trailer << /Root 1 0 R >>\n%%EOF\n".encode("latin-1"))
    return path


def _docproc(path: Path, width=300.0, height=400.0, unit="pt", boxed=True) -> Path:
    """A docproc with one page: a text block, a figure at FIGURE_BOX (scaled to *width*) and a
    drawing the producer could not box."""
    scale = width / 300.0
    figure = {"id": "p1-b1", "type": "figure", "readingOrder": 1}
    if boxed:
        figure["bbox"] = [round(v * scale, 2) for v in FIGURE_BOX]
    page = {
        "pageNumber": 1,
        "width": width,
        "height": height,
        "coordinateUnit": unit,
        "blocks": [
            {"id": "p1-b0", "type": "paragraph", "readingOrder": 0, "bbox": [30, 30, 200, 48]},
            figure,
            {"id": "p1-b2", "type": "figure", "readingOrder": 2},
        ],
    }
    path.write_text(json.dumps({"version": "1.1", "pages": [page]}), encoding="utf-8")
    return path


def _client(fake):
    return dc.DecisionClient(fake.url, "fake-model", timeout_s=20, retries=0)


def _read(path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _answers(out_dir, view):
    return dd.read_answers(dd.answers_path(out_dir, view, 4))


def _keys(value):
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in _keys(v)}
    if isinstance(value, list):
        return {k for v in value for k in _keys(v)}
    return set()


def _image(data_uri):
    return Image.open(io.BytesIO(base64.b64decode(data_uri.split(",", 1)[1])))


@pytest.fixture()
def pdfs(tmp_path):
    folder = tmp_path / "in"
    folder.mkdir()
    _pdf(folder / "CTX1.pdf", ["Nalezova zprava", "Priloha 1"])
    _pdf(folder / "CTX2.pdf", ["Plan sondy"])
    return folder


def test_the_views_are_image_only_one_per_level():
    views = dd.load_views()
    assert set(views) == {"page", "figure", "document"}
    assert {v["level"] for v in views.values()} == {"page", "block", "document"}
    assert list(views["page"]["questions"]) == ["group", "image_type"]
    assert list(views["figure"]["questions"]) == ["image_type"]
    assert list(views["document"]["questions"]) == ["group", "document_type"]
    # the blocks page-classification's page selection counts as figures (atrium-project#84 decision 6)
    assert views["figure"]["block_types"][0] == "figure"
    assert set(views["figure"]["block_types"]) == set(atrium_page_selection.FIGURE_TYPES)
    assert (
        views["figure"]["offered"] == views["page"]["offered"]
        and len(views["page"]["offered"]) == 26
    )
    assert len(views["document"]["offered"]) == 32
    assert all(set(v["state"]) == {"item"} for v in views.values())
    assert "with_text" not in dd.build_parser().format_help()


def test_a_view_that_does_not_match_its_digest_is_refused(tmp_path):
    content = json.loads(dd.LIST.read_text(encoding="utf-8"))
    content["views"]["page"]["questions"]["group"]["instructions"] = "What is this?"
    tampered = tmp_path / "list.json"
    tampered.write_text(json.dumps(content), encoding="utf-8")
    with pytest.raises(SystemExit):
        dd.load_views(tampered)


def test_an_original_gives_its_pages_as_images(pdfs, tmp_path):
    original = dd.Original(pdfs / "CTX1.pdf", str(tmp_path))
    try:
        assert original.kind == "pdf" and original.pages == 2 and original.rendering is None
        assert max(original.page(1, 200).size) == 200
    finally:
        original.close()
    assert dd.kind_of(Path("a.DOCX")) == "office" and dd.kind_of(Path("a.tif")) == "image"
    assert dd.kind_of(Path("a.xlsx")) is None


def test_a_run_asks_pages_and_documents_with_images_only(pdfs, tmp_path):
    views = dd.load_views()
    out = tmp_path / "out"
    with dc.FakeSystemOne() as fake:
        outcome = dd.run(
            _client(fake), dd.input_originals(pdfs), out, views, ["page", "document"], max_side=200
        )
        requests = fake.requests
    assert outcome.answered == 2 and not outcome.failed and len(requests) == 5
    assert all(set(r["state"]) == {"item"} for r in requests)
    asked = [list(r["questions"]) for r in requests]
    assert asked == [["group", "image_type"]] * 2 + [["group", "document_type"]] + [
        ["group", "image_type"],
        ["group", "document_type"],
    ]
    assert sorted(len(r["images"]) for r in requests) == [1, 1, 1, 1, 2]
    pages, documents = _answers(out, "page"), _answers(out, "document")
    assert [len(d["pages"]) for d in pages] == [2, 1] and [
        d["subject"]["doc_id"] for d in documents
    ] == ["CTX1", "CTX2"]
    for document in pages + documents:
        subject = document["subject"]
        assert subject["source_filename"] == f"{subject['doc_id']}.pdf"  # the name next to the hash
        assert (
            subject["source_sha512"]
            == hashlib.sha512((pdfs / subject["source_filename"]).read_bytes()).hexdigest()
        )
        assert not _keys(document) & RUN_FIELDS
    rows = dd.table_rows("page", pages, views)
    assert list(
        dd.write_table(out / "p.csv", views["page"], rows).read_text().splitlines()[0].split(",")
    ) == dd.columns(views["page"])
    assert all(r["image_type"] in views["page"]["offered"] for r in rows)
    assert {r["consistent"] for r in rows} <= {0, 1}


def test_figures_are_cut_from_their_page_by_the_docproc_box(tmp_path):
    folder, docprocs = tmp_path / "in", tmp_path / "docproc"
    folder.mkdir()
    docprocs.mkdir()
    _pdf(folder / "CTX3.pdf", ["Obr. 1", "Text"], figure=True)
    _docproc(docprocs / "CTX3.atr.docproc.json")
    with dc.FakeSystemOne() as fake:
        outcome = dd.run(
            _client(fake),
            [folder / "CTX3.pdf"],
            tmp_path / "out",
            dd.load_views(),
            ["figure"],
            512,
            4,
            docprocs,
        )
        requests = fake.requests
    assert (outcome.figures_cut, outcome.figures_without_box, len(requests)) == (1, 1, 1)
    assert list(requests[0]["questions"]) == ["image_type"]
    crop = _image(requests[0]["images"][0])
    assert abs(crop.width / crop.height - 120 / 150) < 0.02 and max(crop.size) <= 512
    assert ImageStat.Stat(crop.convert("L")).mean[0] < 40  # the black box, not the page
    (document,) = _answers(tmp_path / "out", "figure")
    assert document["blocks"] == [
        {"page_index": 1, "block": "p1-b1", "answers": document["blocks"][0]["answers"]}
    ]


def test_an_image_is_its_own_page_and_its_figures_map_by_the_page_size(tmp_path):
    folder, docprocs = tmp_path / "in", tmp_path / "docproc"
    folder.mkdir()
    docprocs.mkdir()
    picture = Image.new("RGB", (600, 800), "white")
    for x in range(60, 300):
        for y in range(100, 400):
            picture.putpixel((x, y), (0, 0, 0))
    picture.save(folder / "CTX4.png")
    _docproc(docprocs / "CTX4.docproc.json")  # the ATR wraps the image into a 300 x 400 pt page
    with dc.FakeSystemOne() as fake:
        outcome = dd.run(
            _client(fake),
            [folder / "CTX4.png"],
            tmp_path / "out",
            dd.load_views(),
            ["page", "figure"],
            512,
            4,
            docprocs,
        )
        requests = fake.requests
    assert outcome.answered == 1 and outcome.figures_cut == 1 and len(requests) == 2
    crop = _image(requests[1]["images"][0])
    assert ImageStat.Stat(crop.convert("L")).mean[0] < 40


def test_an_office_original_is_rendered_by_the_converter_and_named_not_stored(
    tmp_path, monkeypatch
):
    import api_util.office_render as office_render

    folder = tmp_path / "in"
    folder.mkdir()
    (folder / "CTX5.docx").write_bytes(b"not really a docx: the rendering is stood in")
    rendered = _pdf(tmp_path / "rendered.pdf", ["Zprava"])
    digest = hashlib.sha512(rendered.read_bytes()).hexdigest()
    calls = []

    def fake_render(path, kind, workdir):
        calls.append(kind)
        return str(rendered), {
            "tool": "soffice",
            "version": "test",
            "from": kind,
            "to": "pdf",
            "sha512": digest,
        }

    monkeypatch.setattr(office_render, "render_pdf", fake_render)
    out = tmp_path / "run"
    with dc.FakeSystemOne() as fake:
        code = dd.main(
            ["--input", str(folder), "--out-dir", str(out), "--url", fake.url, "--model", "m"]
        )
    assert code == 0 and calls == ["docx"]
    (record_path,) = (out / "paradata").glob("*.json")
    record = json.loads(record_path.read_text(encoding="utf-8"))
    # the stand-in name of atrium-project#84 decision 5, by SHA-512, not stored
    (entry,) = [e for e in record["inputs"] if e["name"] == RENDERED_PDF_DISTRIBUTION]
    assert entry["sha512"] == digest and entry["stored"] is False
    assert any(c["name"] == "libreoffice" for c in record["components"])
    (document,) = _answers(out, "document")
    original = folder / "CTX5.docx"  # the subject is the original, not its rendering
    assert document["subject"] == {
        "doc_id": "CTX5",
        "source_filename": original.name,
        "source_sha512": hashlib.sha512(original.read_bytes()).hexdigest(),
    }


def test_a_failed_request_drops_the_whole_document_and_resume_asks_it_again(pdfs, tmp_path):
    out = tmp_path / "run"

    def fail_two_page_requests(request):  # CTX1's document request carries its two pages
        if len(request.get("images") or []) == 2:
            return 500, {"error": "down"}
        return dc.default_responder(request)

    with dc.FakeSystemOne(fail_two_page_requests) as fake:
        assert (
            dd.main(
                ["--input", str(pdfs), "--out-dir", str(out), "--url", fake.url, "--model", "m"]
            )
            == 1
        )
    assert [d["subject"]["doc_id"] for d in _answers(out, "page")] == ["CTX2"]
    assert [d["subject"]["doc_id"] for d in _answers(out, "document")] == ["CTX2"]
    (record_path,) = (out / "paradata").glob("*.json")
    (skipped,) = json.loads(record_path.read_text(encoding="utf-8"))["skipped_files_detail"]
    assert skipped["file"] == "CTX1.pdf" and skipped["reason"].startswith("document: error")
    with dc.FakeSystemOne() as fake:
        code = dd.main(
            [
                "--input",
                str(pdfs),
                "--out-dir",
                str(out),
                "--url",
                fake.url,
                "--model",
                "m",
                "--resume",
            ]
        )
        assert code == 0 and len(fake.requests) == 3  # CTX1 only: two pages and the document
    assert sorted(d["subject"]["doc_id"] for d in _answers(out, "page")) == ["CTX1", "CTX2"]


def test_consistent_reads_a_text_page_without_a_picture_type_as_agreeing():
    page, document = dd.load_views()["page"], dd.load_views()["document"]
    assert dd.consistent("photograph", "photo_site", "photograph", page)
    assert not dd.consistent("photograph", "plan_site", "plan_or_map", page)
    assert dd.consistent("text", "unspecified", "unspecified", page)
    assert not dd.consistent("text", "map", "plan_or_map", page)
    assert not dd.consistent("text", "unspecified", "unspecified", document)


def test_a_document_request_holds_at_most_four_pages(tmp_path):
    folder = tmp_path / "in"
    folder.mkdir()
    _pdf(folder / "LONG.pdf", [f"Strana {i}" for i in range(6)])
    with dc.FakeSystemOne() as fake:
        outcome = dd.run(
            _client(fake),
            [folder / "LONG.pdf"],
            tmp_path / "out",
            dd.load_views(),
            ["document"],
            doc_pages=4,
        )
        requests = fake.requests
    assert len(requests) == 1 and len(requests[0]["images"]) == dc.MAX_IMAGES
    assert outcome.documents_sampled == 1  # the paradata's `limits` note


def test_gold_scores_documents_and_pages(pdfs, tmp_path):
    gold, page_gold = tmp_path / "gold.csv", tmp_path / "page_gold.csv"
    gold.write_text(
        "file,document_type\nCTX1.pdf,nálezová zpráva\nCTX2,HES-001108\n", encoding="utf-8"
    )
    page_gold.write_text("file,page,document_type\nCTX2,1,plan_trench\n", encoding="utf-8")
    out = tmp_path / "run"
    with dc.FakeSystemOne() as fake:
        code = dd.main(
            ["--input", str(pdfs), "--out-dir", str(out), "--url", fake.url, "--model", "m"]
            + ["--gold", str(gold), "--page-gold", str(page_gold)]
        )
    assert code == 0
    docs = {r["file"]: r for r in _read(out / dd.TABLES["document"])}
    assert docs["CTX1"]["gold_type"] == "fieldwork_report" and docs["CTX1"]["gold_group"] == "text"
    assert docs["CTX2"]["gold_type"] == "plan_trench"
    summary = json.loads((out / dd.SUMMARY_NAME).read_text(encoding="utf-8"))
    assert summary["documents"]["gold"]["rows"] == 2 and summary["pages"]["gold"]["type_rows"] == 1


def _doc_ids(tmp_path, text):
    path = tmp_path / "doc_ids.csv"
    path.write_text(text, encoding="utf-8")
    return path


def test_doc_ids_name_the_documents_and_the_gold_still_joins_on_the_file(pdfs, tmp_path):
    """A record keeps its seed's doc_id and never takes it from a file name (record 2.0)."""
    doc_ids = _doc_ids(tmp_path, "file,doc_id\nCTX1.pdf,C-TX-0001\nCTX2.pdf,C-TX-0002\nX.pdf,C9\n")
    gold = tmp_path / "gold.csv"
    gold.write_text("file,document_type\nCTX1.pdf,nálezová zpráva\n", encoding="utf-8")
    out = tmp_path / "run"
    with dc.FakeSystemOne() as fake:
        code = dd.main(
            ["--input", str(pdfs), "--out-dir", str(out), "--url", fake.url, "--model", "m"]
            + ["--doc-ids", str(doc_ids), "--gold", str(gold)]
        )
    assert code == 0
    for view in ("page", "document"):
        subjects = [d["subject"] for d in _answers(out, view)]
        assert [(s["doc_id"], s["source_filename"]) for s in subjects] == [
            ("C-TX-0001", "CTX1.pdf"),
            ("C-TX-0002", "CTX2.pdf"),
        ]
    docs = _read(out / dd.TABLES["document"])
    assert list(docs[0])[:2] == ["doc_id", "file"]
    assert [(r["doc_id"], r["file"]) for r in docs] == [
        ("C-TX-0001", "CTX1"),
        ("C-TX-0002", "CTX2"),
    ]
    assert docs[0]["gold_type"] == "fieldwork_report" and docs[1]["gold_type"] == ""
    assert {r["doc_id"] for r in _read(out / dd.TABLES["page"])} == {"C-TX-0001", "C-TX-0002"}
    (record_path,) = (out / "paradata").glob("*.json")
    record = json.loads(record_path.read_text(encoding="utf-8"))
    assert record["parameters"]["doc_id"] == "doc-ids CSV"
    (entry,) = [e for e in record["inputs"] if e["name"] == "doc_ids.csv"]
    assert entry["sha512"] == hashlib.sha512(doc_ids.read_bytes()).hexdigest()
    with dc.FakeSystemOne() as fake:
        code = dd.main(
            ["--input", str(pdfs), "--out-dir", str(out), "--url", fake.url, "--model", "m"]
            + ["--doc-ids", str(doc_ids), "--resume"]
        )
        assert code == 0 and fake.requests == []  # both answered under their doc_id
    summary = json.loads((out / dd.SUMMARY_NAME).read_text(encoding="utf-8"))
    assert summary["this_run"]["resumed"] == 2


def test_without_doc_ids_the_stem_is_the_doc_id_and_the_paradata_say_so(pdfs, tmp_path):
    out = tmp_path / "run"
    with dc.FakeSystemOne() as fake:
        code = dd.main(
            ["--input", str(pdfs), "--out-dir", str(out), "--url", fake.url, "--model", "m"]
            + ["--level", "document"]
        )
    assert code == 0
    assert [(r["doc_id"], r["file"]) for r in _read(out / dd.TABLES["document"])] == [
        ("CTX1", "CTX1"),
        ("CTX2", "CTX2"),
    ]
    (record_path,) = (out / "paradata").glob("*.json")
    assert (
        json.loads(record_path.read_text(encoding="utf-8"))["parameters"]["doc_id"] == "file stem"
    )


@pytest.mark.parametrize(
    "rows, message",
    [
        ("file,doc_id\nCTX1.pdf,C1\n", "no doc_id for CTX2.pdf"),
        ("file,doc_id\nCTX1.pdf,C1\nCTX2.pdf,C1\n", "share doc_id 'C1'"),
        ("file,doc_id\nCTX1.pdf,C1\nCTX2.pdf, \n", "CTX2.pdf has an empty doc_id"),
        ("file,doc_id\nCTX1.pdf,C1\nCTX1.pdf,C2\nCTX2.pdf,C3\n", "CTX1.pdf is listed twice"),
        ("file,id\nCTX1.pdf,C1\n", "has no doc_id column"),
    ],
    ids=["missing row", "repeated doc_id", "empty doc_id", "file twice", "no column"],
)
def test_doc_ids_are_refused_before_any_request(pdfs, tmp_path, capsys, rows, message):
    out = tmp_path / "run"
    with dc.FakeSystemOne() as fake:
        with pytest.raises(SystemExit) as refused:
            dd.main(
                ["--input", str(pdfs), "--out-dir", str(out), "--url", fake.url, "--model", "m"]
                + ["--doc-ids", str(_doc_ids(tmp_path, rows))]
            )
        assert fake.requests == []
    assert refused.value.code == 2 and message in capsys.readouterr().err
    assert not out.exists()


def test_two_originals_with_one_stem_are_refused_without_doc_ids(pdfs, tmp_path, capsys):
    Image.new("RGB", (40, 60), "white").save(pdfs / "CTX1.png")
    out = tmp_path / "run"
    with dc.FakeSystemOne() as fake:
        with pytest.raises(SystemExit) as refused:
            dd.main(
                ["--input", str(pdfs), "--out-dir", str(out), "--url", fake.url, "--model", "m"]
            )
        assert fake.requests == []
    assert refused.value.code == 2
    assert "CTX1.pdf and CTX1.png share doc_id 'CTX1'; name them in --doc-ids" in (
        capsys.readouterr().err
    )
    # under --doc-ids the two get their own ids
    doc_ids = _doc_ids(tmp_path, "file,doc_id\nCTX1.pdf,C1\nCTX1.png,C1-photo\nCTX2.pdf,C2\n")
    assert dd.doc_ids_for(dd.input_originals(pdfs), doc_ids) == {
        pdfs / "CTX1.pdf": "C1",
        pdfs / "CTX1.png": "C1-photo",
        pdfs / "CTX2.pdf": "C2",
    }


def test_two_originals_with_one_name_are_refused_under_doc_ids(pdfs, tmp_path):
    (pdfs / "sub").mkdir()
    _pdf(pdfs / "sub" / "CTX1.pdf", ["Kopie"])
    with pytest.raises(ValueError, match="two originals under --input are named CTX1.pdf"):
        dd.doc_ids_for(
            dd.input_originals(pdfs), _doc_ids(tmp_path, "file,doc_id\nCTX1.pdf,C1\nCTX2.pdf,C2\n")
        )


def test_the_docproc_is_found_under_the_doc_id_before_the_stem(tmp_path):
    folder, docprocs = tmp_path / "in", tmp_path / "docproc"
    folder.mkdir()
    docprocs.mkdir()
    _pdf(folder / "scan [1].pdf", ["Obr. 1"], figure=True)
    _docproc(docprocs / "C-TX-0003.docproc.json")
    _docproc(docprocs / "scan [1].atr.docproc.json", boxed=False)
    views = dd.load_views()
    with dc.FakeSystemOne() as fake:
        by_id = dd.decide_document(
            _client(fake), folder / "scan [1].pdf", views, ["figure"], 256, 4, docprocs, "C-TX-0003"
        )
        by_stem = dd.decide_document(
            _client(fake), folder / "scan [1].pdf", views, ["figure"], 256, 4, docprocs
        )
    assert by_id.doc_id == "C-TX-0003" and by_id.docproc.name == "C-TX-0003.docproc.json"
    assert by_id.figures_cut == 1
    # the stem holds glob characters, matched as they are
    assert by_stem.doc_id == "scan [1]" and by_stem.docproc.name == "scan [1].atr.docproc.json"
    assert (by_stem.figures_cut, by_stem.figures_without_box) == (0, 2)


def test_main_end_to_end_names_files_by_sha512_and_keeps_settings_apart(pdfs, tmp_path):
    out, docprocs = tmp_path / "run", tmp_path / "docproc"
    docprocs.mkdir()
    _docproc(docprocs / "CTX1.docproc.json")
    with dc.FakeSystemOne() as fake:
        code = dd.main(
            ["--input", str(pdfs), "--out-dir", str(out), "--url", fake.url, "--model", "m"]
            + ["--docproc", str(docprocs), "--model-revision", "r1"]
        )
    assert code == 0
    (record_path,) = (out / "paradata").glob("*.json")
    text = record_path.read_text(encoding="utf-8")
    record = json.loads(text)
    assert fake.url not in text and "sha256" not in text
    assert record["config"] == {
        "mode": "decide_documents",
        "decision_model": "m",
        "decision_revision": "r1",
        "image_style": "data_uri",
        "max_side": 1024,
        "doc_pages": 4,
    }  # only what shaped the answers (atrium-project#84 decision 1)
    assert record["limits"] == []  # two short documents: the document view saw every page
    params = record["parameters"]
    assert [s["view"] for s in params["sets"]] == ["page", "figure", "document"]
    assert params["selection"]["rule"] == "page+figure+document"
    inputs = {e["name"] for e in record["inputs"]}
    assert {"document_type.v4.json", "CTX1.pdf", "CTX2.pdf", "CTX1.docproc.json"} <= inputs
    outputs = {e["name"] for e in record["outputs"]}
    assert {
        "document_type.v4.page.answers.jsonl",
        "document_type.v4.figure.answers.jsonl",
    } <= outputs
    assert {"DECIDE_PAGES.csv", "DECIDE_FIGURES.csv", "DECIDE_DOCS.csv", dd.SUMMARY_NAME} <= outputs
    assert all(
        len(e["sha512"]) == 128 and e["stored"] is False
        for e in record["inputs"] + record["outputs"]
    )
    summary = json.loads((out / dd.SUMMARY_NAME).read_text(encoding="utf-8"))
    # CTX1's docproc boxes one figure (cut, though the test page draws none) and leaves one unboxed
    assert (summary["this_run"]["figures_cut"], summary["this_run"]["figures_without_box"]) == (
        1,
        1,
    )
    assert summary["this_run"]["documents_without_docproc"] == 1  # CTX2
    assert (
        summary["this_run"]["served_on"] == "local"
    )  # where it ran: this run's fact, not a setting


def test_main_refuses_an_unconfigured_server(pdfs, monkeypatch):
    monkeypatch.delenv("DECISION_MODEL_URL", raising=False)
    with pytest.raises(SystemExit):
        dd.main(["--input", str(pdfs), "--out-dir", "x", "--url", "", "--model", "m"])


@pytest.mark.parametrize(
    "flags, message",
    [
        (["--accept-at", "0.9"], "--accept-at and --review-below go together"),
        (["--accept-at", "1.5", "--review-below", "0.5"], "--accept-at is a probability"),
        (["--accept-at", "0.9", "--review-below", "-0.1"], "--review-below is a probability"),
        (["--accept-at", "0.5", "--review-below", "0.8"], "must not exceed --accept-at"),
        (["--doc-pages", "0"], "--doc-pages is 1 to 4"),
        (["--doc-pages", "5"], "--doc-pages is 1 to 4"),
        (["--level", "figure"], "--level figure needs --docproc"),
    ],
)
def test_main_refuses_bad_settings_before_any_request(pdfs, tmp_path, capsys, flags, message):
    out = tmp_path / "run"
    with dc.FakeSystemOne() as fake:
        with pytest.raises(SystemExit) as refused:
            dd.main(
                ["--input", str(pdfs), "--out-dir", str(out), "--url", fake.url, "--model", "m"]
                + flags
            )
        assert not fake.requests
    assert refused.value.code == 2
    assert message in capsys.readouterr().err
    assert not out.exists()


def test_main_takes_thresholds_in_range_and_records_them(pdfs, tmp_path):
    out = tmp_path / "run"
    with dc.FakeSystemOne() as fake:
        code = dd.main(
            ["--input", str(pdfs), "--out-dir", str(out), "--url", fake.url, "--model", "m"]
            + ["--level", "document", "--doc-pages", "1", "--accept-at", "1", "--review-below", "1"]
        )
        assert all(len(r["images"]) == 1 for r in fake.requests)
    assert code == 0
    docs = _read(out / dd.TABLES["document"])
    assert {r["lane"] for r in docs} <= {"accept", "review"}  # equal thresholds: no escalate lane
    (record,) = (out / "paradata").glob("*.json")
    content = json.loads(record.read_text(encoding="utf-8"))
    assert content["config"]["doc_pages"] == 1 and content["parameters"]["lanes"] == {
        "accept_at": 1.0,
        "review_below": 1.0,
    }
    # CTX1 has two pages, of which the document question saw one: `sampled` (atrium-project#84 §4)
    (note,) = content["limits"]
    assert (note["limit"], note["value"], note["effect"], note["count"]) == (
        "doc_pages",
        1,
        "sampled",
        1,
    )


def _data_uri(image, style):
    """The data URI inside one image as *style* puts it on the wire."""
    if style == "base64":
        assert not image.startswith("data:")
        return "data:image/jpeg;base64," + image
    if style == "url":
        return image["url"]
    if style == "image_url":
        assert image["type"] == "image_url"
        return image["image_url"]["url"]
    return image


@pytest.mark.parametrize("style", dc.IMAGE_STYLES)
def test_image_style_sets_how_the_images_travel(pdfs, tmp_path, style):
    with dc.FakeSystemOne() as fake:
        code = dd.main(
            ["--input", str(pdfs), "--out-dir", str(tmp_path / "run"), "--url", fake.url]
            + ["--model", "m", "--level", "page", "--max-side", "100", "--image-style", style]
        )
        images = [image for request in fake.requests for image in request["images"]]
    assert code == 0 and len(images) == 3
    for image in images:
        uri = _data_uri(image, style)
        assert uri.startswith("data:image/jpeg;base64,")
        assert dc.image_on_wire(uri, style) == image


def test_image_style_refuses_a_style_it_does_not_know(pdfs, capsys):
    with pytest.raises(SystemExit) as refused:
        dd.main(["--input", str(pdfs), "--out-dir", "x", "--model", "m", "--image-style", "png"])
    assert refused.value.code == 2 and "--image-style" in capsys.readouterr().err
