"""
api_util/doc_to_visual_md.py — DOCX / PDF → visually-rich Markdown (dispatcher).

Single entry point for issue #10's document front-end: routes an input file to
the right converter by extension and returns page-sectioned Markdown enriched
with the visual-layout cues from ``layout_md.py`` (page borders, bounding boxes,
fonts, alignment, headers/footers, tables, …).

Meant to be used exactly like ``xml_to_md.py`` / ``flexiconv_convert.py``:
**pre-convert, then run**. Land the resulting ``.md`` in ``INPUT_DIR`` and the
document-level pipeline (``run_document_level()`` in llm_client_shared.py, which moved
to atrium-keyword-extract with the LLM code) picks it up with no dispatch change — the HTML-
comment cues are inert text that passes straight through to the LLM.

    python3 api_util/doc_to_visual_md.py report.docx --output INPUT_DIR/report.md
    python3 api_util/doc_to_visual_md.py report.pdf  --output INPUT_DIR/report.md

Scope: every born-digital kind the converter reads (PDF, DOCX, ODT, ODS, XLSX, RTF, DOC,
XLS), recognised by its content as ``digital_to_json.sniff()`` does, not by its extension
(atrium-project#72, the service–CLI alignment: ``POST /reformat`` took all eight while this
dispatcher took only ``.pdf`` and ``.docx``). Scanned / curve-only PDF pages are marked with
a ``NEEDS_OCR`` cue rather than transcribed; the OCR path is a benchmark-gated follow-up
(hub ``atrium-project#22``).

A fourth source joined the dispatcher later: ``*.document.json``, an
AtriumDocument record (issue #13's JSON plane), via ``json_to_md.py`` — the Markdown of a
consumer that holds only the record, not a stored TEITOK/PDF/DOCX file.

**One route (Issue #18 / #10 G8, 2026-09-25).** Every born-digital input goes through
``digital_to_json.build_development()`` (in memory) and then ``json_to_md.render_record()`` —
the same reading the docproc is written from, so the Markdown the model reads can no longer
differ from the layout that is kept (since atrium-project#84 digital-convert writes docproc,
not a record). A page without a usable text layer is marked ``NEEDS_OCR`` for the ATR; this
repository transcribes nothing (the older direct converters, with their Tesseract fallback,
are on the ``research`` branch since 2.1.0-beta).

``detail`` picks the cue profile (``full``, ``standard``, ``minimal``; ``layout_md.py``,
atrium-project#70).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_repo_root = str(Path(__file__).resolve().parent.parent)
if _repo_root not in sys.path:
    sys.path.insert(0, _repo_root)

from api_util import json_to_md  # noqa: E402
from api_util import layout_md as L  # noqa: E402
from api_util.digital_ir import DigitalInputError  # noqa: E402

#: The extensions a caller can expect the JSON route to take — the converter's own list, for
#: `is_supported()`'s quick check before a file is opened. `.json` is left to the content check:
#: the other tools' outputs share the suffix (`*.categories.json`), and JSON is read only when it
#: is one document (atrium-digital-convert#9).
CONVERTER_EXTENSIONS = frozenset(
    {".pdf", ".docx", ".odt", ".ods", ".xlsx", ".rtf", ".doc", ".xls", ".txt", ".csv", ".tsv"}
)

#: Bumped whenever the Markdown a given input renders to changes, so a cached rendering from
#: an older converter is not served as current (`llm_client_shared.prepare_document_input`,
#: now in atrium-keyword-extract).
CONVERTER_VERSION = "2026-09-30.detail-profiles"

#: Not a simple extension — checked separately (see is_supported/convert_to_visual_md).
_DOCUMENT_JSON_SUFFIX = ".document.json"


def is_supported(path: str | Path) -> bool:
    """Whether this file has a visual-MD converter: an AtriumDocument record
    (``*.document.json``), a born-digital extension, or a file whose content the converter
    recognises (``digital_to_json.sniff()``) under another name."""
    name = str(path).lower()
    if name.endswith(_DOCUMENT_JSON_SUFFIX) or Path(path).suffix.lower() in CONVERTER_EXTENSIONS:
        return True
    from api_util import digital_to_json  # noqa: PLC0415  (keeps this module's import light)

    try:
        digital_to_json.sniff(str(path))
    except DigitalInputError:
        return False
    return True


def convert_to_visual_md(
    path: str | Path,
    min_quality: float = 0.0,
    detail: str = L.DEFAULT_DETAIL,
) -> str:
    """Convert a born-digital document or an AtriumDocument JSON to visually-rich Markdown.

    Every kind the converter reads takes the JSON route (see the module docstring), chosen
    by the file's content. ``min_quality`` drops lines below that ``quality_score`` before
    rendering, and ``detail`` is the cue profile. Raises ``ValueError`` for an unsupported
    input (``DigitalInputError`` is one), an unknown ``detail`` or an unrenderable record,
    ``RuntimeError`` with install advice when a backing library is missing.
    """
    L.check_detail(detail)
    name = str(path).lower()
    if name.endswith(_DOCUMENT_JSON_SUFFIX):
        return json_to_md.convert(path, detail=detail, min_quality=min_quality)

    from api_util import digital_to_json  # noqa: PLC0415  (keeps this module's import light)

    ext = Path(path).suffix.lower()
    if ext not in CONVERTER_EXTENSIONS:
        # Another name: the converter decides by content (it would anyway, inside
        # build_development); a file it does not recognise is refused here, before any reader runs.
        try:
            digital_to_json.sniff(str(path))
        except DigitalInputError as exc:
            raise ValueError(
                f"Unsupported input '{ext or '(none)'}' ({exc.reason}). Supported: the born-digital "
                f"kinds {', '.join(sorted(CONVERTER_EXTENSIONS))} (by content), {_DOCUMENT_JSON_SUFFIX}."
            ) from exc
    development = digital_to_json.build_development(str(path))
    return json_to_md.render_record(
        development, title=Path(path).stem, detail=detail, min_quality=min_quality
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("input_file", type=Path)
    parser.add_argument(
        "--output", type=Path, default=None, help="Write to file instead of stdout."
    )
    parser.add_argument(
        "--min-quality",
        type=float,
        default=0.0,
        help="Drop lines below this quality_score.",
    )
    parser.add_argument(
        "--detail",
        choices=list(L.DETAIL_LEVELS),
        default=L.DEFAULT_DETAIL,
        help="Cue profile: full (default), standard or minimal.",
    )
    args = parser.parse_args()

    if not args.input_file.exists():
        print(f"Input file not found: {args.input_file}", file=sys.stderr)
        sys.exit(1)

    try:
        rendered = convert_to_visual_md(
            args.input_file, min_quality=args.min_quality, detail=args.detail
        )
    except DigitalInputError as exc:
        print(f"{exc.reason}: {exc}", file=sys.stderr)
        sys.exit(2)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        sys.exit(1)

    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
        print(f"-> {args.output}")
    else:
        print(rendered)
