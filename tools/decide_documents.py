#!/usr/bin/env python3
"""tools/decide_documents.py — the AMČR document type of documents, pages and figures (#8; ufal/atrium-project#83).

Parked during the AMČR pilot: not part of the pipeline or the service. An offline experiment CLI,
outside the service and its images. It renders each original, sends page images to a decision model
served at ``POST /v1/systemone`` (``decision_client.py``, vendored from atrium-page-classification)
and writes what the model chose from AMČR's ``dokument_typ`` list (``decisions/document_type.v4.json``).

**The input is images, and nothing else.** The type is the document's form, and form is read from
images; the text layer is never sent (ufal/atrium-project#83: the image tools decide form, the text
tools content). Three levels, each one request per item, each with its view of the list:

* **page** (view ``page``): one rendered page; ``group`` (6 options) and ``image_type``, the 25
  picture types and ``unspecified``, the abstain option, which is also the answer for a page of text.
* **figure** (view ``figure``): one picture, cut from its rendered page by the box of a figure block
  of the document's docproc: ``figure``, or ``image`` and ``chart`` as the ATR may type one, the
  blocks page-classification's page selection reads (``atrium_page_selection.FIGURE_TYPES``;
  atrium-project#84 decisions 4 and 6). ``--docproc`` is the stored docproc of either producer:
  digital-convert's, or the ATR's, which reads the same rendering when an office document has a page
  digital-convert cannot read (decision 3). A block holds where a picture is, never the picture (no
  ``imageRef``), so the crop is cut here; ``image_type``. A figure without a box is counted; its
  page's own ``image_type`` stands for it.
* **document** (view ``document``): the first ``--doc-pages`` pages (at most 4, a request's image
  limit); ``group`` and ``document_type``, all 32 types, the written genres included.

**The originals.** A PDF is rendered with pypdfium2. A DOCX, ODT or RTF is rendered to PDF by the
converter's own LibreOffice step (``api_util.office_render.render_pdf``), the PDF the docproc's page
numbers and boxes refer to; it is named in the paradata by SHA-512, not stored. An image (PNG, JPEG,
TIFF, WebP) is its own page, a multi-page TIFF one page per frame. A box maps to the rendered pixels by
the ratio of the image's size to the docproc page's ``width`` and ``height``, which holds for points,
the UserUnit, pixel pages and wrapped images alike.

**Formats.** In ``--out-dir``: ``document_type.v4.<view>.answers.jsonl``, one line per document and view
(``decisions/answers.schema.json``: the document by ``doc_id``, the file name's stem unless ``--doc-ids``
names it, and the original by file name and SHA-512; its pages by ``page_index``, its figures by
``page_index`` and docproc block id; the model's probabilities, nothing about the run). A record keeps
the ``doc_id`` its seed wrote and never takes it from a file name, so a run over AMČR originals names
them in ``--doc-ids`` (``file,doc_id``). ``DECIDE_PAGES.csv``, ``DECIDE_FIGURES.csv`` and
``DECIDE_DOCS.csv``, the evaluation views rebuilt from the answers and the gold at the end of every run
(whether a type falls in its group, the top three, the lanes); ``decide_documents.summary.json``; and the
paradata (3.0): what shaped the answers in ``config`` (the model, its revision, the image settings), the
views asked and the selection rule in ``parameters``, the document view's first pages in ``limits``
(``sampled``), every file read and written by name and SHA-512 (atrium-project#84 decisions 1, 2 and 4);
where the model was served is a fact of the run, in the summary. A document whose requests do not all
succeed gets no answers: it is listed in the paradata, the run goes on and exits 1, and ``--resume``
asks only the documents still missing. ``--gold`` (``file,document_type``) scores the documents and ``--page-gold``
(``file,page,document_type``) the pages; a type may be given as its id, its HES number or its Czech
label. Run it from the repository root::

    python3 tools/decide_documents.py --input <folder of originals> --docproc <folder of docprocs> \\
        --out-dir <dir> --model clef-oQ8e --served-on cluster-job       # URL from $DECISION_MODEL_URL
    python3 tools/decide_documents.py --input <pdf> --out-dir <dir> --level page

Which originals may be sent to which server is settled on ufal/atrium-project#83: the AMČR samples stay
on the cluster. Nothing reaches the docproc or a record: a ``document-type`` field waits for AMČR's
agreement.
"""

from __future__ import annotations

import argparse
import csv
import glob
import hashlib
import json
import os
import statistics
import sys
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterator, List, Mapping, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import decision_client as dc  # noqa: E402 — vendored from atrium-page-classification
from atrium_paradata import RENDERED_PDF_DISTRIBUTION  # noqa: E402

LIST = REPO_ROOT / "decisions" / "document_type.v4.json"
PROGRAM = "digital-convert"
SET_NAME = "document_type"
ANSWERS_FORMAT = "atrium-decisions/1"
LEVELS = ("page", "figure", "document")
LEVEL_CHOICES = LEVELS + ("all",)
SERVED_ON = ("cluster-job", "ufal-endpoint", "local", "other")
PDF_SUFFIXES = (".pdf",)
#: Office files the converter renders to PDF (``api_util.office_render.render_pdf``), by suffix.
OFFICE_KINDS = {".docx": "docx", ".odt": "odt", ".rtf": "rtf"}
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp")
TABLES = {"page": "DECIDE_PAGES.csv", "figure": "DECIDE_FIGURES.csv", "document": "DECIDE_DOCS.csv"}
SUMMARY_NAME = "decide_documents.summary.json"
#: The longest side a page is rendered at to cut its figures: enough for a small figure, bounded.
MAX_RENDER_SIDE = 6000


# ── the list ───────────────────────────────────────────────────────────────────────────────────


def canonical_sha512(value: Any) -> str:
    """SHA-512 of the canonical JSON of *value*: sorted keys, no spaces, UTF-8."""
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha512(text.encode("utf-8")).hexdigest()


def sha512_file(path: Path) -> str:
    """SHA-512 of a file's bytes, read in blocks."""
    digest = hashlib.sha512()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def load_views(path: Path = LIST) -> Dict[str, Dict[str, Any]]:
    """The three views of the list, their questions checked and their digests recomputed."""
    content = json.loads(path.read_text(encoding="utf-8"))
    views: Dict[str, Dict[str, Any]] = {}
    for name, entry in content["views"].items():
        if entry["modality"] != "image":
            raise SystemExit(
                f"{path}: the {name} view is not image-only; this tool sends images only"
            )
        questions = dc.questions(entry["questions"])
        if canonical_sha512({"state": entry["state"], "questions": questions}) != entry["digest"]:
            raise SystemExit(
                f"{path}: the {name} view does not match its digest; regenerate the list"
            )
        type_question = next(qid for qid in questions if qid != "group")
        views[name] = {
            "name": name,
            "level": entry["level"],
            "state": entry["state"],
            "questions": questions,
            "type_question": type_question,
            "offered": list(questions[type_question]["criteria"]),
            "groups": list(questions["group"]["criteria"]) if "group" in questions else [],
            "block_types": list(entry.get("block_types") or []),
            "abstain": entry["abstain"][type_question],
            "version": content["version"],
            "options": content["options"],
            "picture_groups": list(content["picture_groups"]),
        }
    return views


def group_of(views: Mapping[str, Mapping[str, Any]]) -> Dict[str, str]:
    """Type id -> its group, over the whole list."""
    options = next(iter(views.values()))["options"]["document_type"]
    return {tid: option["group"] for tid, option in options.items()}


def type_lookup(views: Mapping[str, Mapping[str, Any]]) -> Dict[str, str]:
    """Id, HES number or Czech label (case-folded) -> type id."""
    options = next(iter(views.values()))["options"]["document_type"]
    out: Dict[str, str] = {}
    for tid, option in options.items():
        for key in (tid, option["uri"].rstrip("/").rsplit("/", 1)[-1], option["cs"]):
            out[str(key).casefold()] = tid
    return out


def read_gold(
    path: Path, views: Mapping[str, Mapping[str, Any]], pages: bool = False
) -> Dict[Tuple[str, ...], str]:
    """``(file,) -> type`` or, with *pages*, ``(file, page) -> type`` from a gold CSV."""
    lookup = type_lookup(views)
    gold: Dict[Tuple[str, ...], str] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            value = str(row.get("document_type", "")).strip()
            if not value:
                continue
            if value.casefold() not in lookup:
                raise SystemExit(f"{path}: {value!r} is not a type of the list")
            key = (
                (Path(row["file"]).stem, str(int(row["page"])))
                if pages
                else (Path(row["file"]).stem,)
            )
            gold[key] = lookup[value.casefold()]
    return gold


# ── the originals ──────────────────────────────────────────────────────────────────────────────


def kind_of(path: Path) -> Optional[str]:
    """``pdf``, ``office`` or ``image`` by the file's suffix; ``None`` for anything else."""
    suffix = path.suffix.lower()
    if suffix in PDF_SUFFIXES:
        return "pdf"
    if suffix in OFFICE_KINDS:
        return "office"
    if suffix in IMAGE_SUFFIXES:
        return "image"
    return None


def input_originals(path: Path) -> List[Path]:
    """*path* itself if it is a file, else every original under it at any depth, sorted."""
    if path.is_file():
        return [path]
    return sorted(p for p in path.rglob("*") if p.is_file() and kind_of(p))


def doc_ids_for(originals: Sequence[Path], csv_path: Optional[Path] = None) -> Dict[Path, str]:
    """Each original's ``doc_id``: its row of *csv_path* (``file,doc_id``, ``file`` the original's
    name), else its file name's stem. A record keeps the ``doc_id`` its seed wrote and never takes it
    from a file name, so a run over AMČR originals names them here. Rows for files not under
    ``--input`` are ignored. Raises ``ValueError``, before any request, when the CSV lacks a column,
    lists a file twice, gives an empty ``doc_id`` or misses an original, when two originals share a
    file name under a CSV, and when two originals would share one ``doc_id``."""
    if csv_path is None:
        ids = {path: path.stem for path in originals}
    else:
        given: Dict[str, str] = {}
        with Path(csv_path).open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            missing = {"file", "doc_id"} - set(reader.fieldnames or ())
            if missing:
                raise ValueError(
                    f"{Path(csv_path).name} has no {', '.join(sorted(missing))} column"
                )
            for row in reader:
                name = Path(str(row.get("file") or "").strip()).name
                doc_id = str(row.get("doc_id") or "").strip()
                if not name:
                    raise ValueError(f"line {reader.line_num} names no file")
                if name in given:
                    raise ValueError(f"{name} is listed twice")
                if not doc_id:
                    raise ValueError(f"{name} has an empty doc_id")
                given[name] = doc_id
        names = Counter(path.name for path in originals)
        shared = sorted(name for name, count in names.items() if count > 1)
        if shared:
            raise ValueError(
                f"two originals under --input are named {shared[0]}; a row names one file"
            )
        unlisted = [path.name for path in originals if path.name not in given]
        if unlisted:
            more = f" and {len(unlisted) - 3} more" if len(unlisted) > 3 else ""
            raise ValueError(f"no doc_id for {', '.join(unlisted[:3])}{more}")
        ids = {path: given[path.name] for path in originals}
    seen: Dict[str, Path] = {}
    for path, doc_id in ids.items():
        if doc_id in seen:
            hint = "" if csv_path else "; name them in --doc-ids"
            raise ValueError(f"{seen[doc_id].name} and {path.name} share doc_id {doc_id!r}{hint}")
        seen[doc_id] = path
    return ids


class Original:
    """One original as pages: a PDF (or the PDF an office file renders to) or an image's frames."""

    def __init__(self, path: Path, workdir: str) -> None:
        self.path = Path(path)
        self.kind = kind_of(self.path)
        self.rendering: Optional[Dict[str, Any]] = None
        self._pdf = None
        self._image = None
        if self.kind is None:
            raise ValueError(f"not a PDF, an office file or an image: {self.path.name}")
        if self.kind == "office":
            from api_util.office_render import render_pdf  # noqa: PLC0415 — needs LibreOffice

            pdf, facts = render_pdf(str(self.path), OFFICE_KINDS[self.path.suffix.lower()], workdir)
            self.rendering = facts
            self._open_pdf(Path(pdf))
        elif self.kind == "pdf":
            self._open_pdf(self.path)
        else:
            from PIL import Image  # noqa: PLC0415

            self._image = Image.open(self.path)

    def _open_pdf(self, pdf: Path) -> None:
        import pypdfium2 as pdfium  # noqa: PLC0415 — optional dependency (requirements_digital.txt)

        self._pdf = pdfium.PdfDocument(str(pdf))

    @property
    def pages(self) -> int:
        if self._pdf is not None:
            return len(self._pdf)
        return int(getattr(self._image, "n_frames", 1) or 1)

    def page(self, index: int, long_side: int) -> Any:
        """Page *index* (1-based) as an RGB image whose long side is *long_side* px (an image file
        is never scaled up)."""
        if self._pdf is not None:
            page = self._pdf[index - 1]
            try:
                width, height = page.get_size()
                scale = long_side / max(width, height, 1.0)
                return page.render(scale=scale).to_pil().convert("RGB")
            finally:
                page.close()
        self._image.seek(index - 1)
        frame = self._image.convert("RGB")
        if max(frame.size) > long_side:
            frame.thumbnail((long_side, long_side))
        return frame

    def close(self) -> None:
        if self._pdf is not None:
            self._pdf.close()
        if self._image is not None:
            self._image.close()


def docproc_for(stem: str, folder: Optional[Path]) -> Optional[Path]:
    """The docproc named *stem* in *folder* (``<stem>.docproc.json`` or
    ``<stem>.<producer>.docproc.json``, the name matched as it is, glob characters included);
    ``None`` without one; two are an error."""
    if folder is None:
        return None
    found = sorted(folder.glob(f"{glob.escape(stem)}.*docproc.json"))
    if len(found) > 1:
        raise ValueError(f"two docprocs for {stem}: {', '.join(p.name for p in found)}")
    return found[0] if found else None


def figure_blocks(
    docproc: Mapping[str, Any], block_types: Sequence[str]
) -> Dict[int, List[Mapping[str, Any]]]:
    """Page number -> its blocks of *block_types*, boxed or not, in docproc order."""
    out: Dict[int, List[Mapping[str, Any]]] = {}
    for page in docproc.get("pages") or []:
        blocks = [b for b in page.get("blocks") or [] if b.get("type") in block_types]
        if blocks:
            out[int(page["pageNumber"])] = blocks
    return out


def crop_figures(
    original: Original,
    page: Mapping[str, Any],
    blocks: Sequence[Mapping[str, Any]],
    max_side: int,
) -> Iterator[Tuple[str, Any]]:
    """``(block id, picture)`` for each boxed block of one docproc *page*, cut from the page rendered
    large enough that the largest figure's long side reaches *max_side*. A box maps to pixels by the
    ratio of the rendered image to the page's ``width`` and ``height``."""
    boxed = [b for b in blocks if b.get("bbox")]
    width, height = float(page.get("width") or 0), float(page.get("height") or 0)
    if not boxed or width <= 0 or height <= 0:
        return
    largest = max(max(b["bbox"][2] - b["bbox"][0], b["bbox"][3] - b["bbox"][1]) for b in boxed)
    side = int(
        min(MAX_RENDER_SIDE, max(max_side, max_side * max(width, height) / max(largest, 1.0)))
    )
    image = original.page(int(page["pageNumber"]), side)
    sx, sy = image.width / width, image.height / height
    for block in boxed:
        x0, y0, x1, y1 = block["bbox"]
        box = (
            max(0, round(x0 * sx)),
            max(0, round(y0 * sy)),
            min(image.width, round(x1 * sx)),
            min(image.height, round(y1 * sy)),
        )
        if box[2] - box[0] >= 2 and box[3] - box[1] >= 2:
            yield str(block["id"]), image.crop(box)


# ── one document ───────────────────────────────────────────────────────────────────────────────


def answers_path(out_dir: Path, view: str, version: int) -> Path:
    """Where a run writes the answers of *view*: ``document_type.v<N>.<view>.answers.jsonl``."""
    return Path(out_dir) / f"{SET_NAME}.v{version}.{view}.answers.jsonl"


def answer_json(answer: dc.Answer) -> Dict[str, Any]:
    """One choice as ``decisions/answers.schema.json`` keeps it."""
    return {"choice": answer.choice, "probabilities": dict(answer.probabilities)}


@dataclass
class DocumentOutcome:
    """One document: its answers per view (``None`` where nothing was asked), the requests sent, the
    figures cut and those without a box, the office rendering, and why it failed."""

    doc_id: str
    filename: str
    sha512: str
    pages: int = 0
    rows: Dict[str, Any] = field(default_factory=dict)
    decisions: List[dc.Decision] = field(default_factory=list)
    figures_cut: int = 0
    figures_without_box: int = 0
    rendering: Optional[Dict[str, Any]] = None
    docproc: Optional[Path] = None
    failure: Optional[str] = None


def _ask(client, view, images, max_side, outcome) -> Optional[Dict[str, Any]]:
    d = client.decide(view["state"], view["questions"], images, max_side)
    outcome.decisions.append(d)
    if not d.ok:
        outcome.failure = f"{view['name']}: {d.status}: {d.error or 'no answer'}"
        return None
    return {qid: answer_json(d.answers[qid]) for qid in view["questions"]}


def decide_document(
    client: dc.DecisionClient,
    path: Path,
    views: Mapping[str, Mapping[str, Any]],
    levels: Sequence[str],
    max_side: int = 1024,
    doc_pages: int = dc.MAX_IMAGES,
    docproc_dir: Optional[Path] = None,
    doc_id: Optional[str] = None,
) -> DocumentOutcome:
    """Ask about one original at every level of *levels*, as *doc_id* (default: its stem). Its
    docproc is found under the ``doc_id``, else under the stem. Never raises for a server or input
    problem: the outcome carries it, and a failed document's answers are dropped whole."""
    outcome = DocumentOutcome(
        doc_id=doc_id or path.stem, filename=path.name, sha512=sha512_file(path)
    )
    with tempfile.TemporaryDirectory(prefix="decide-") as workdir:
        try:
            if "figure" in levels:
                for name in dict.fromkeys((outcome.doc_id, path.stem)):
                    outcome.docproc = docproc_for(name, docproc_dir)
                    if outcome.docproc is not None:
                        break
            original = Original(path, workdir)
        except Exception as exc:  # an original that cannot be opened or rendered fails the document
            outcome.failure = f"open: {type(exc).__name__}: {exc}"
            return outcome
        outcome.rendering = original.rendering
        outcome.pages = original.pages
        try:
            first: List[Any] = []
            if "page" in levels or "document" in levels:
                pages_rows = []
                for index in range(1, original.pages + 1):
                    if "page" not in levels and len(first) >= doc_pages:
                        break
                    image = original.page(index, max_side)
                    if len(first) < doc_pages:
                        first.append(image)
                    if "page" in levels:
                        answers = _ask(client, views["page"], [image], max_side, outcome)
                        if answers is None:
                            return outcome
                        pages_rows.append({"page_index": index, "answers": answers})
                if "page" in levels:
                    outcome.rows["page"] = pages_rows
            if "figure" in levels and outcome.docproc is not None:
                docproc = json.loads(outcome.docproc.read_text(encoding="utf-8"))
                by_page = {int(p["pageNumber"]): p for p in docproc.get("pages") or []}
                blocks_rows = []
                for number, blocks in figure_blocks(
                    docproc, views["figure"]["block_types"]
                ).items():
                    outcome.figures_without_box += sum(1 for b in blocks if not b.get("bbox"))
                    for block_id, picture in crop_figures(
                        original, by_page[number], blocks, max_side
                    ):
                        answers = _ask(client, views["figure"], [picture], max_side, outcome)
                        if answers is None:
                            return outcome
                        outcome.figures_cut += 1
                        blocks_rows.append(
                            {"page_index": number, "block": block_id, "answers": answers}
                        )
                outcome.rows["figure"] = blocks_rows
            if "document" in levels:
                answers = _ask(client, views["document"], first, max_side, outcome)
                if answers is None:
                    return outcome
                outcome.rows["document"] = {"answers": answers}
        except Exception as exc:  # a page pdfium cannot render, a docproc that does not parse
            outcome.failure = f"render: {type(exc).__name__}: {exc}"
        finally:
            original.close()
    return outcome


def answers_document(outcome: DocumentOutcome, view: str, version: int) -> Optional[Dict[str, Any]]:
    """The document's answers to *view* (``decisions/answers.schema.json``); ``None`` for a view with
    no row (no figure was cut)."""
    rows = outcome.rows.get(view)
    if not rows:
        return None
    document: Dict[str, Any] = {
        "format": ANSWERS_FORMAT,
        # The original by its file name next to its SHA-512 (atrium-project#84 decision 2).
        "subject": {
            "doc_id": outcome.doc_id,
            "source_filename": outcome.filename,
            "source_sha512": outcome.sha512,
        },
        "set": {"name": SET_NAME, "version": version, "view": view},
    }
    key = {"page": "pages", "figure": "blocks", "document": "document"}[view]
    document[key] = rows
    return document


# ── the run ────────────────────────────────────────────────────────────────────────────────────


@dataclass
class RunOutcome:
    """What one run did. The requests' statuses, latencies and input tokens are this run's only."""

    statuses: Counter = field(default_factory=Counter)
    latencies: List[float] = field(default_factory=list)
    tokens: List[float] = field(default_factory=list)
    answered: int = 0
    resumed: int = 0
    figures_cut: int = 0
    figures_without_box: int = 0
    documents_without_docproc: int = 0
    #: Documents longer than ``--doc-pages``, of which the document view saw the first pages only.
    documents_sampled: int = 0
    failed: List[Tuple[Path, str]] = field(default_factory=list)
    renderings: List[Dict[str, Any]] = field(default_factory=list)
    docprocs: List[Path] = field(default_factory=list)
    written: List[Path] = field(default_factory=list)


def done_documents(out_dir: Path, levels: Sequence[str], version: int) -> set:
    """The documents already answered in *out_dir* (``--resume``). A document's views are written
    together, so its page or document line marks it; a figure-only run reads the figure answers."""
    marks = [lv for lv in ("page", "document") if lv in levels] or ["figure"]
    found = []
    for level in marks:
        path = answers_path(out_dir, level, version)
        ids = set()
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    ids.add(json.loads(line)["subject"]["doc_id"])
        found.append(ids)
    return set.intersection(*found)


def run(
    client: dc.DecisionClient,
    originals: Sequence[Path],
    out_dir: Path,
    views: Mapping[str, Mapping[str, Any]],
    levels: Sequence[str] = LEVELS,
    max_side: int = 1024,
    doc_pages: int = dc.MAX_IMAGES,
    docproc_dir: Optional[Path] = None,
    resume: bool = False,
    progress: bool = False,
    doc_ids: Optional[Mapping[Path, str]] = None,
) -> RunOutcome:
    """Ask about every original, each as its ``doc_id`` in *doc_ids* (default: its stem); a
    document's answers are appended to the views' files once all its requests have succeeded. A
    failed document gets none and the run goes on."""
    out_dir = Path(out_dir)
    version = next(iter(views.values()))["version"]
    paths = {level: answers_path(out_dir, level, version) for level in levels}
    if not resume and any(p.exists() for p in paths.values()):
        raise SystemExit(
            f"{out_dir} already holds answers; pass --resume or choose another --out-dir"
        )
    out_dir.mkdir(parents=True, exist_ok=True)
    done = done_documents(out_dir, levels, version) if resume else set()
    outcome = RunOutcome(written=list(paths.values()))
    for number, path in enumerate(originals, start=1):
        doc_id = (doc_ids or {}).get(path, path.stem)
        if doc_id in done:
            outcome.resumed += 1
            continue
        doc = decide_document(
            client, path, views, levels, max_side, doc_pages, docproc_dir, doc_id=doc_id
        )
        for d in doc.decisions:
            outcome.statuses[d.status] += 1
            if d.ok and d.latency_ms is not None:
                outcome.latencies.append(float(d.latency_ms))
            if d.input_tokens is not None:
                outcome.tokens.append(float(d.input_tokens))
        if doc.rendering:
            outcome.renderings.append(doc.rendering)
        if doc.docproc is not None:
            outcome.docprocs.append(doc.docproc)
        elif "figure" in levels:
            outcome.documents_without_docproc += 1
        if doc.failure:
            outcome.failed.append((path, doc.failure))
            shown = doc.failure
        else:
            for level in levels:
                document = answers_document(doc, level, version)
                if document is not None:
                    with paths[level].open("a", encoding="utf-8") as handle:
                        handle.write(json.dumps(document, ensure_ascii=False) + "\n")
            outcome.answered += 1
            outcome.figures_cut += doc.figures_cut
            outcome.figures_without_box += doc.figures_without_box
            if "document" in levels and doc.pages > doc_pages:
                outcome.documents_sampled += 1
            shown = "answered"
        if progress:
            print(f"[{number}/{len(originals)}] {path.name}: {shown}", file=sys.stderr)
    return outcome


# ── the evaluation views, rebuilt from the answers ─────────────────────────────────────────────


def read_answers(path: Path) -> List[Dict[str, Any]]:
    """Every answers document of one file; none when it does not exist."""
    if not path.is_file():
        return []
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def consistent(group: str, kind: str, kind_group: str, view: Mapping[str, Any]) -> bool:
    """Whether the two answers agree: the type falls in the chosen group, or, on a page, a page of
    text (or of no telling) has no picture type."""
    if kind_group == group:
        return True
    return view["type_question"] == "image_type" and group == "text" and kind == view["abstain"]


def columns(view: Mapping[str, Any]) -> List[str]:
    """The header of a view's table: the key (the ``doc_id``, ``file``, the original's stem the gold
    CSVs name, and the page and block), the answers with one ``P_group_*`` column per group and one
    ``P_type_*`` per offered type, the lane, and the gold where the view has one."""
    key = ["doc_id", "file"] + {"page": ["page"], "figure": ["page", "block"], "document": []}[
        view["name"]
    ]
    groups = ["group"] + [f"P_group_{g}" for g in view["groups"]] if view["groups"] else []
    middle = [view["type_question"], "type_group"] + (["consistent"] if view["groups"] else [])
    gold = ["gold_type", "gold_group"] if view["name"] != "figure" else []
    return (
        key
        + groups
        + middle
        + ["confidence", "top3", "lane"]
        + gold
        + [f"P_type_{t}" for t in view["offered"]]
    )


def answer_fields(
    answers: Mapping[str, Any],
    view: Mapping[str, Any],
    groups: Mapping[str, str],
    gold_type: str = "",
    accept_at: Optional[float] = None,
    review_below: Optional[float] = None,
) -> Dict[str, Any]:
    """The answer columns of one row: the group and the type with their probabilities, whether they
    agree, the top three types, the lane when both thresholds are given, and the gold."""
    type_question = view["type_question"]
    group, kind = answers.get("group"), answers[type_question]
    row: Dict[str, Any] = {}
    if view["groups"]:
        row["group"] = group["choice"] if group else ""
        for g in view["groups"]:
            row[f"P_group_{g}"] = group["probabilities"].get(g, "") if group else ""
    row[type_question] = kind["choice"]
    row["type_group"] = groups.get(kind["choice"], "")
    if view["groups"]:
        row["consistent"] = (
            int(consistent(row["group"], kind["choice"], row["type_group"], view)) if group else ""
        )
    confidence = max(kind["probabilities"].values())
    row["confidence"] = confidence
    best = sorted(kind["probabilities"].items(), key=lambda item: -item[1])[:3]
    row["top3"] = "|".join(f"{k}:{p:.4f}" for k, p in best)
    row["lane"] = (
        dc.lane(confidence, accept_at, review_below)
        if accept_at is not None and review_below is not None
        else ""
    )
    if view["name"] != "figure":
        row["gold_type"] = gold_type
        row["gold_group"] = groups.get(gold_type, "")
    for t in view["offered"]:
        row[f"P_type_{t}"] = kind["probabilities"].get(t, "")
    return row


def table_rows(
    level: str,
    documents: Sequence[Mapping[str, Any]],
    views: Mapping[str, Mapping[str, Any]],
    gold: Optional[Mapping[Tuple[str, ...], str]] = None,
    accept_at: Optional[float] = None,
    review_below: Optional[float] = None,
) -> List[Dict[str, Any]]:
    """The rows of one view's table, from its answers documents. The gold is joined on the
    original's stem (``file``), the name the gold CSVs give, whatever the ``doc_id``."""
    view, groups = views[level], group_of(views)
    rows: List[Dict[str, Any]] = []
    for document in documents:
        subject = document["subject"]
        doc_id = subject["doc_id"]
        stem = Path(subject.get("source_filename") or doc_id).stem
        base = {"doc_id": doc_id, "file": stem}
        if level == "document":
            items = [(base, document["document"]["answers"], (gold or {}).get((stem,), ""))]
        elif level == "page":
            items = [
                (
                    {**base, "page": r["page_index"]},
                    r["answers"],
                    (gold or {}).get((stem, str(r["page_index"])), ""),
                )
                for r in document["pages"]
            ]
        else:
            items = [
                ({**base, "page": r["page_index"], "block": r["block"]}, r["answers"], "")
                for r in document["blocks"]
            ]
        for key, answers, gold_type in items:
            rows.append(
                {**key, **answer_fields(answers, view, groups, gold_type, accept_at, review_below)}
            )
    return rows


def write_table(path: Path, view: Mapping[str, Any], rows: Sequence[Mapping[str, Any]]) -> Path:
    """One view's table, rewritten whole: a view of the answers, never appended to."""
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns(view), extrasaction="ignore", restval="")
        writer.writeheader()
        writer.writerows(rows)
    return path


# ── the summary ────────────────────────────────────────────────────────────────────────────────


def _pct(values: List[float], q: float) -> Optional[float]:
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, int(round(q * (len(ordered) - 1))))], 1)


def summarise(rows: Sequence[Mapping[str, Any]], view: Mapping[str, Any]) -> Dict[str, Any]:
    """The answers' spread and, where gold is given, group and type accuracy. On a page, the type is
    scored only where the gold is a picture type: a written genre's page scores its group."""
    type_question = view["type_question"]
    out: Dict[str, Any] = {
        "rows": len(rows),
        "types": dict(Counter(r[type_question] for r in rows)),
        "unspecified": round(sum(r[type_question] == view["abstain"] for r in rows) / len(rows), 4)
        if rows
        else None,
    }
    if view["groups"]:
        out["groups"] = dict(Counter(r["group"] for r in rows))
        out["inconsistent"] = sum(str(r.get("consistent")) in ("0", "False") for r in rows)
    graded = [r for r in rows if r.get("gold_type")]
    if graded:
        typed = (
            [r for r in graded if r["gold_group"] in view["picture_groups"]]
            if type_question == "image_type"
            else graded
        )
        out["gold"] = {
            "rows": len(graded),
            "group_accuracy": round(
                sum(r["group"] == r["gold_group"] for r in graded) / len(graded), 4
            ),
            "type_rows": len(typed),
            "type_accuracy": round(
                sum(r[type_question] == r["gold_type"] for r in typed) / len(typed), 4
            )
            if typed
            else None,
        }
    return out


def run_figures(outcome: RunOutcome) -> Dict[str, Any]:
    """This run's requests and documents. Measured here and kept here only: no answer carries them."""
    return {
        "requests": sum(outcome.statuses.values()),
        "statuses": dict(outcome.statuses),
        "answered": outcome.answered,
        "resumed": outcome.resumed,
        "failed": len(outcome.failed),
        "figures_cut": outcome.figures_cut,
        "figures_without_box": outcome.figures_without_box,
        "documents_without_docproc": outcome.documents_without_docproc,
        "documents_sampled": outcome.documents_sampled,
        "latency_ms_p50": _pct(outcome.latencies, 0.5),
        "latency_ms_p95": _pct(outcome.latencies, 0.95),
        "input_tokens_mean": round(statistics.fmean(outcome.tokens), 1) if outcome.tokens else None,
    }


def selection(levels: Sequence[str], doc_pages: int) -> Dict[str, str]:
    """The selection rule and its statement, for the paradata ``parameters``."""
    parts = []
    if "page" in levels:
        parts.append("every page of every original")
    if "figure" in levels:
        parts.append(
            "every figure, image or chart block with a box in the original's docproc (a block without one, "
            "or an original without a docproc, is asked nothing: its page's own image_type stands for it)"
        )
    if "document" in levels:
        parts.append(f"each document, from its first {doc_pages} pages")
    parts.append(
        "a page, figure or document without an answer was not selected, or its document failed and is "
        "listed among the skipped files"
    )
    return {"rule": "+".join(levels), "statement": "; ".join(parts)}


def served_on(url: Optional[str], given: Optional[str] = None) -> str:
    """Where the pages went, for the summary's ``this_run``, never the URL: the internal endpoint is not
    published. A fact of the run, not a setting that shaped the answers: not in the paradata `config`."""
    if given:
        return given
    from urllib.parse import urlsplit  # noqa: PLC0415

    host = urlsplit(url or "").hostname or ""
    return "local" if host in ("127.0.0.1", "localhost", "::1") else "other"


# ── CLI ────────────────────────────────────────────────────────────────────────────────────────


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name) or default)
    except ValueError:
        return default


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--input",
        type=Path,
        required=True,
        help="an original or a folder of them (PDF, DOCX, ODT, RTF, images)",
    )
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument(
        "--docproc",
        type=Path,
        help="a folder of docprocs (<doc_id or stem>.docproc.json, <…>.<producer>.docproc.json)",
    )
    parser.add_argument(
        "--doc-ids",
        type=Path,
        help="the documents' doc_id: file,doc_id, one row per original (default: the file stem)",
    )
    parser.add_argument("--level", choices=LEVEL_CHOICES, default="all")
    parser.add_argument(
        "--max-side", type=int, default=1024, help="the long side of a sent image, px"
    )
    parser.add_argument(
        "--doc-pages", type=int, default=dc.MAX_IMAGES, help="pages per document request (1 to 4)"
    )
    parser.add_argument("--gold", type=Path, help="documents: file,document_type")
    parser.add_argument("--page-gold", type=Path, help="pages: file,page,document_type")
    parser.add_argument(
        "--accept-at",
        type=float,
        help="lane threshold of the tables, 0 to 1 (set on dev; with --review-below)",
    )
    parser.add_argument(
        "--review-below",
        type=float,
        help="lane threshold of the tables, 0 to --accept-at (set on dev)",
    )
    parser.add_argument(
        "--resume", action="store_true", help="continue --out-dir, asking only missing documents"
    )
    server = parser.add_argument_group("server")
    server.add_argument(
        "--url", default=os.environ.get("DECISION_MODEL_URL"), help="($DECISION_MODEL_URL)"
    )
    server.add_argument(
        "--model", default=os.environ.get("DECISION_MODEL_NAME"), help="($DECISION_MODEL_NAME)"
    )
    server.add_argument(
        "--model-revision", default="", help="the served build or HF revision, for the paradata"
    )
    server.add_argument(
        "--served-on", choices=SERVED_ON, help="where the pages go (default: local for loopback)"
    )
    server.add_argument("--timeout", type=float, default=_env_float("DECISION_TIMEOUT_S", 120.0))
    server.add_argument("--retries", type=int, default=2)
    server.add_argument("--image-style", default="data_uri", choices=dc.IMAGE_STYLES)
    server.add_argument("--no-proxy", action="store_true")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    # Refused here, before any request: a bad pair of lanes, a clamped --doc-pages or a figure run
    # without docprocs would otherwise show only after paid model calls.
    if (args.accept_at is None) != (args.review_below is None):
        parser.error("--accept-at and --review-below go together")
    if args.accept_at is not None:
        for flag, value in (("--accept-at", args.accept_at), ("--review-below", args.review_below)):
            if not 0.0 <= value <= 1.0:
                parser.error(f"{flag} is a probability, between 0 and 1 (got {value})")
        if args.review_below > args.accept_at:
            parser.error(
                f"--review-below ({args.review_below}) must not exceed --accept-at ({args.accept_at})"
            )
    if not 1 <= args.doc_pages <= dc.MAX_IMAGES:
        parser.error(
            f"--doc-pages is 1 to {dc.MAX_IMAGES}, a request's image limit (got {args.doc_pages})"
        )
    if args.max_side < 1:
        parser.error("--max-side must be a positive number of pixels")
    levels = list(LEVELS) if args.level == "all" else [args.level]
    if args.docproc is None and args.level == "figure":
        parser.error("--level figure needs --docproc")
    if args.docproc is not None and not args.docproc.is_dir():
        parser.error(f"--docproc {args.docproc} is not a folder")
    if args.docproc is None and "figure" in levels:
        levels.remove("figure")
    originals = input_originals(args.input)
    if not originals:
        parser.error(f"no PDF, office file or image at {args.input}")
    try:
        doc_ids = doc_ids_for(originals, args.doc_ids)
    except (OSError, ValueError) as exc:
        parser.error(f"--doc-ids: {exc}" if args.doc_ids else str(exc))
    client = dc.DecisionClient(
        args.url,
        args.model,
        timeout_s=args.timeout,
        retries=args.retries,
        image_style=args.image_style,
        use_env_proxy=not args.no_proxy,
    )
    if not client.endpoint or not client.model:
        parser.error("set --url/--model (or DECISION_MODEL_URL/DECISION_MODEL_NAME)")
    views = load_views()
    version = views["page"]["version"]
    gold = read_gold(args.gold, views) if args.gold else None
    page_gold = read_gold(args.page_gold, views, pages=True) if args.page_gold else None

    from atrium_paradata import ParadataLogger  # noqa: PLC0415

    # Only what shaped the answers in `config` (atrium-project#84 decision 1); the list, the originals,
    # the docprocs, the renderings and the gold are `inputs` by file name and SHA-512 (decision 2).
    paradata = ParadataLogger(
        PROGRAM,
        {
            "mode": "decide_documents",
            "decision_model": args.model,
            "decision_revision": args.model_revision,
            "image_style": args.image_style,
            "max_side": args.max_side,
            "doc_pages": args.doc_pages,
        },
        paradata_dir=str(args.out_dir / "paradata"),
        output_types=["jsonl"],
        config_dir=REPO_ROOT,
    )
    paradata.log_component("decision_model")
    paradata.log_component("pypdfium2")
    paradata.set_parameter(
        "sets", [{"name": SET_NAME, "version": version, "view": lv} for lv in levels]
    )
    paradata.set_parameter("selection", selection(levels, args.doc_pages))
    paradata.set_parameter("doc_id", "doc-ids CSV" if args.doc_ids else "file stem")
    if args.accept_at is not None:
        paradata.set_parameter(
            "lanes", {"accept_at": args.accept_at, "review_below": args.review_below}
        )
    paradata.add_input_files(LIST, *originals)
    for extra in (args.doc_ids, args.gold, args.page_gold):
        if extra:
            paradata.add_input_files(extra)

    outcome = run(
        client,
        originals,
        args.out_dir,
        views,
        levels,
        args.max_side,
        args.doc_pages,
        args.docproc,
        args.resume,
        progress=True,
        doc_ids=doc_ids,
    )
    if outcome.docprocs:
        paradata.add_input_files(*sorted(set(outcome.docprocs)))
    # An office document's rendering, which the docproc's pages and boxes refer to and the crops are
    # cut from: by its SHA-512, not stored, under the stand-in name (atrium-project#84 decision 5).
    for facts in outcome.renderings:
        paradata.add_input(
            RENDERED_PDF_DISTRIBUTION,
            sha512=facts["sha512"],
            media_type="application/pdf",
            stored=False,
        )
    if outcome.renderings:
        paradata.log_component("libreoffice")
    for path, reason in outcome.failed:
        paradata.log_skip(str(path), reason)
    if outcome.documents_sampled:
        # A specified selection, recorded in `limits` as `sampled` (atrium-project#84 §4).
        paradata.note_limit(
            "doc_pages",
            args.doc_pages,
            "sampled",
            outcome.documents_sampled,
            f"the document question was asked from the first {args.doc_pages} pages of each longer "
            f"document (a request takes at most {dc.MAX_IMAGES} images)",
        )

    summary: Dict[str, Any] = {"max_side": args.max_side, "doc_pages": args.doc_pages}
    tables = []
    for level in levels:
        documents = read_answers(answers_path(args.out_dir, level, version))
        level_gold = page_gold if level == "page" else gold if level == "document" else None
        rows = table_rows(level, documents, views, level_gold, args.accept_at, args.review_below)
        tables.append(write_table(args.out_dir / TABLES[level], views[level], rows))
        summary[{"page": "pages", "figure": "figures", "document": "documents"}[level]] = summarise(
            rows, views[level]
        )
    summary["this_run"] = {"served_on": served_on(args.url, args.served_on), **run_figures(outcome)}
    summary_path = args.out_dir / SUMMARY_NAME
    summary_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    paradata.add_output_files(*(p for p in outcome.written if p.exists()), *tables, summary_path)
    paradata.log_success("jsonl", outcome.answered)
    paradata.finalize(
        input_total=len(originals), processed_total=outcome.answered + outcome.resumed
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    if outcome.failed:
        print(
            f"{len(outcome.failed)} document(s) failed; --resume asks them again", file=sys.stderr
        )
    return 1 if outcome.failed else 0


if __name__ == "__main__":
    sys.exit(main())
