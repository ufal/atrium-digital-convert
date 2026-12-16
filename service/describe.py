"""
service/describe.py — the per-page assessment and the Markdown view, shared by the service and the CLI.

`POST /describe` and `api_util/digital_to_json.py --describe` run the same code: the report of
`api_util/digital_report.py` over what the converter read. `POST /reformat`'s `markdown=true` and
the CLI's `--markdown` render the development dict through the same function. The module imports
no FastAPI, so the CLI image runs it as it is (atrium-project#72).

Since atrium-project#84 digital-convert writes docproc, not a record, and `/describe` is parked
(not part of the pilot, H11): it works on the converter's development dict
(`digital_to_json.development_dict()`), record-shaped but no record. Since v2.0.0-beta it calls no
other tool: the assessment rests on what the converter itself read from the file. A page's type
and the quality of its text come from page-classification and ocr-postprocess, which the
pipeline runs as its own steps.

Research branch: a caller may also ask for the describe layers (`layers`: `items`, `repetition`,
`topics`, `embeddings`; `api_util/describe_layers.py`), built from outputs the other tools wrote
and sent with the request: the full record, the stored docproc and the TEITOK file. They call no
other tool either, and nothing they find reaches the docproc or the route.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from api_util.digital_ir import DigitalDocument
from api_util.digital_report import build_report


def render_markdown(record: Dict[str, Any]) -> str:
    """The development dict as annotated Markdown, the `full` profile of `api_util/json_to_md.py`.

    A document without text still gets its title line, so the answer is never empty.
    """
    from api_util import json_to_md  # noqa: PLC0415

    try:
        return json_to_md.render_record(record, title=str(record["doc_id"]))
    except ValueError:
        return f"# {record['doc_id']}\n"  # nothing to render: a document without text


def reader_info(document: DigitalDocument, record: Dict[str, Any]) -> Dict[str, Any]:
    """Which reader read the file: kind, workflow, media type, origin, engine, pages, any conversion
    or rendering (atrium-digital-convert#9)."""
    source = record.get("source") or {}
    return {
        "kind": document.kind,
        "media_type": source.get("media_type") or document.media_type,
        "origin": source.get("origin") or document.origin,
        "engine": document.engine,
        "pages": len(document.pages),
        "workflow": document.workflow,
        "conversion": document.conversion,
        "rendering": document.rendering,
        "notes": list(document.notes),
    }


def describe_document(
    document: DigitalDocument, record: Dict[str, Any], include_text: bool = True
) -> Dict[str, Any]:
    """The assessment of `/describe`: the development dict (`document`), `pages`, `summary`."""
    report = build_report(document, include_text=include_text)
    return {"document": record, "pages": report["pages"], "summary": report["summary"]}


# ── the research layers ──────────────────────────────────────────────────────────────────────────


def layer_settings(embed_model: Optional[str] = None, topic_model: Optional[str] = None) -> Any:
    """The layers' settings: the deployment's (`DESCRIBE_EMBED_MODEL`, `DESCRIBE_TOPIC_MODEL`), or the CLI's."""
    from api_util import describe_layers as dl  # noqa: PLC0415

    return dl.LayerSettings.from_env(embed_model=embed_model, topic_model=topic_model)


def parse_layers(value: Any) -> List[str]:
    """The layers asked for (an unknown name raises `LayerInputError`, cause `unknown_layer`)."""
    from api_util import describe_layers as dl  # noqa: PLC0415

    return dl.parse_layers(value)


def describe_config(include_text: bool, layers: Sequence[str], settings: Any) -> Dict[str, Any]:
    """The `describe` entry of the run's `config`: the layers and what shaped them only when some are asked for,
    so a request without layers records what it recorded before."""
    config: Dict[str, Any] = {"include_text": include_text}
    if layers:
        config.update(settings.config(layers))
    return config


def layer_docproc(own: Dict[str, Any], stored: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """The docproc the layers read: the stored one when sent; else the one this run wrote, which is the stored one
    only when no page goes to the ATR (atrium-project#84 H4)."""
    from api_util.describe_items import MISSING, LayerInputError  # noqa: PLC0415

    if stored is not None:
        return stored
    routing = ((own.get("metadata") or {}).get("routing") or {}).get("pages") or []
    if any(entry.get("route") == "atr" for entry in routing) or any(
        page.get("needsAtr") for page in own.get("pages") or []
    ):
        raise LayerInputError(
            MISSING,
            "pages of this document go to the ATR, so its stored docproc is the ATR's: send it (docproc_json, --stored-docproc)",
        )
    return own


def describe_layers(
    layers: Sequence[str],
    record: Optional[Dict[str, Any]],
    docproc: Dict[str, Any],
    teitok: Any = None,
    *,
    run: Any = None,
    stored_docproc: Any = None,
    settings: Any = None,
) -> Dict[str, Dict[str, Any]]:
    """The layers asked for, the same on both sides; into the run's paradata: the stored docproc and the TEITOK file
    read (`atr/docproc-json`, `atr/teitok-xml`, as bytes or a path), the selection rules, the components and any
    `split`. The record is the run's `document_json` input already."""
    from api_util import describe_layers as dl  # noqa: PLC0415

    result = dl.build_layers(layers, record, docproc, teitok, settings or layer_settings())
    if run is not None:
        for name, source, media_type in (
            ("atr/docproc-json", stored_docproc, "application/json"),
            ("atr/teitok-xml", teitok, "application/xml"),
        ):
            if source is None:
                continue
            if isinstance(source, (bytes, bytearray)):
                run.add_input(name, bytes(source), media_type=media_type)
            else:
                run.add_input(name, path=str(source), media_type=media_type)
        result.record(run, layers)
    return result.layers
