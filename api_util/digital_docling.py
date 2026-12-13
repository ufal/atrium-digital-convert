"""
api_util/digital_docling.py — the heavyweight PDF engines of `digital_to_json.py` (`--engine docling`
and, on the research branch, `--engine docling-vlm`).

Opt-in, for when accuracy on a complex layout is worth a torch stack: Docling (MIT code;
layout model `docling-layout-heron`, Apache-2.0; table model TableFormer,
CDLA-Permissive-2.0) decides the page's STRUCTURE — reading order across columns, headings
and their levels, captions, page headers/footers, footnotes, and tables with or without
ruling. `pip install -r requirements_digital_docling.txt`. The light engine
(`api_util/digital_pdf.py`) stays the default: no models, no network, MIT/BSD/Apache.

Why a refinement and not a replacement. Docling's items are BLOCKS (a paragraph, a table
cell), each with one bbox; `lines[]` is a line-level plane, and the #18 plan's selling point
for the PDF path is exact native coordinates per line. So the light engine runs first and
Docling's structure is laid over its lines: a light line whose centre falls inside a Docling
item takes that item's reading position, `group_id` and style; an item no light line falls
into keeps Docling's own text with the block bbox; a light line no item claims is kept, in
its place by position, so the heavy engine can reorganise text but never lose it. Layer B
(decode sanity, grouping of the leftovers) then runs unchanged.

OCR stays off (`do_ocr=False`): a page without a text layer is flagged `needs_ocr` and
handed to the OCR originator (ocr-postprocess), exactly as on the light path. Docling
writing OCR text into a `digital-born-*` record would put OCR output under the wrong
originator.

The standard pipeline's two models are settings (#5, 12-13): `DOCLING_LAYOUT_MODEL` names a
layout preset (`LAYOUT_PRESETS`: Heron, the default, Heron-101, Egret medium/large/xlarge) and
`DOCLING_TABLE_MODE` TableFormer's mode (`accurate`, the default, or `fast`).

`--engine docling-vlm` (research, #5, 12-13): an end-to-end vision-language model reads each page
IMAGE into structure through Docling's `VlmPipeline` — the Docling family (SmolDocling,
Granite-Docling, Granite Docling V2 emitting DocLang) and other parsers Docling has presets for
(`VLM_PRESETS`), chosen with `DOCLING_VLM_MODEL` and run in process (transformers, vLLM) or against
an OpenAI-compatible server (`DOCLING_VLM_ENGINE=api`). Its structure is laid over the light lines
as above, with one difference that follows from the originator rule: text the model read from the
pixels is OCR, so it never enters the docproc (`own_text=False`). An item no light line falls into
is counted, not written; table cells without boxes take the light lines of the table's box by their
text. A page the model gave no boxes for keeps the light engine's structure. A page whose
generation stopped on its token budget, on repetition or on an error fails the run (D13): no
docproc. `--docling-ir-out` keeps Docling's own document and the per-page generation facts for the
benchmark (`tools/e2e_bench.py`); they hold the model's text and stay private research data.

The mapping reads Docling's exported dict (`DoclingDocument.export_to_dict()`), not its
objects, so a saved IR (`digital_born/sample.pdf_docling_ir.json`, schema 1.x) and a live
conversion share one code path and the tests need no Docling install.

Offline use: point `DOCLING_ARTIFACTS_PATH` at a directory prepared with
`docling-tools models download` (the Dockerfile's `digital-docling` stage does this at build
time); without it Docling fetches the weights from Hugging Face on first use. The other layout
presets and the VLMs come from the Hugging Face cache (`HF_HOME`, `HF_HUB_OFFLINE=1`).
"""

from __future__ import annotations

import json
import os
import re
import time
import unicodedata
from collections import Counter
from dataclasses import dataclass
from typing import Any, Dict, Iterator, List, Mapping, Optional, Tuple

from api_util.digital_ir import (
    REGION_FOOTER,
    REGION_FOOTNOTE,
    REGION_HEADER,
    DigitalDocument,
    DigitalInputError,
    DigitalLine,
    DigitalPage,
    DigitalTable,
    missing_dependency,
    renumber_lines,
    unmapped_to_replacement,
)

ARTIFACTS_ENV = "DOCLING_ARTIFACTS_PATH"
LAYOUT_ENV = "DOCLING_LAYOUT_MODEL"
TABLE_MODE_ENV = "DOCLING_TABLE_MODE"
VLM_MODEL_ENV = "DOCLING_VLM_MODEL"
VLM_ENGINE_ENV = "DOCLING_VLM_ENGINE"
VLM_API_URL_ENV = "DOCLING_VLM_API_URL"
VLM_API_MODEL_ENV = "DOCLING_VLM_API_MODEL"
VLM_CONCURRENCY_ENV = "DOCLING_VLM_CONCURRENCY"
VLM_TIMEOUT_ENV = "DOCLING_VLM_TIMEOUT_S"

#: The pip distribution of a module Docling imports only while it converts, for the advice
#: (`cv2` is TableFormer's OpenCV, an optional extra of docling-ibm-models; #5).
_DISTRIBUTION = {"cv2": "opencv-python-headless"}


class DoclingIncomplete(RuntimeError):
    """Docling is installed but a module it imports while converting is not (exit 2, like any
    missing dependency). Unlike missing weights, no environment can convert then: the live test
    fails on it instead of skipping."""


class DoclingSettingError(RuntimeError):
    """A `DOCLING_*` setting names no preset, engine or value this converter knows (exit 2, the
    command line's usage error, with the choices)."""


#: `para_config.txt` components a Docling run adds to the light engine's (the default layout).
COMPONENTS: Tuple[str, ...] = (
    "docling",
    "docling-parse",
    "docling-layout-heron",
    "docling-tableformer",
)

#: Docling's layout presets (`LayoutObjectDetectionOptions.from_preset`) → the `para_config.txt`
#: component of their weights, each a Hugging Face repository `docling-project/<component>`,
#: Apache-2.0 (checked on the model cards, 2026-12-13).
LAYOUT_DEFAULT = "layout_heron_default"
LAYOUT_PRESETS: Dict[str, str] = {
    "layout_heron_default": "docling-layout-heron",
    "layout_heron_101": "docling-layout-heron-101",
    "layout_egret_medium": "docling-layout-egret-medium",
    "layout_egret_large": "docling-layout-egret-large",
    "layout_egret_xlarge": "docling-layout-egret-xlarge",
}
TABLE_MODES: Tuple[str, ...] = ("accurate", "fast")


@dataclass(frozen=True)
class VlmPreset:
    """One model `--engine docling-vlm` can run.

    `component` is its `para_config.txt` row (the weights, with the licence of their model card),
    `repo` its Hugging Face repository. `docling` marks a preset Docling itself registers
    (`VlmConvertOptions.from_preset`); the others are built here from `response_format` and
    `prompt` and run only against a server (`api_only`). `boxes` says whether its output places
    elements on the page, which the mapping needs."""

    component: str
    repo: str
    boxes: bool = True
    docling: bool = True
    api_only: bool = False
    response_format: str = ""
    prompt: str = ""
    max_new_tokens: int = 8192


#: The presets the #5 benchmark measures (docling-slim 2.158.0; licences from the model cards,
#: 2026-12-13, in `para_config.txt`). PaddleOCR-VL has no Docling preset: it runs in its own
#: pipeline and `tools/e2e_bench.py collect` reads its output.
VLM_DEFAULT = "granite_docling_v2_500m"
VLM_PRESETS: Dict[str, VlmPreset] = {
    # The Docling family: DocTags (SmolDocling, Granite-Docling) and DocLang (Granite Docling V2).
    "smoldocling": VlmPreset("smoldocling-256m", "docling-project/SmolDocling-256M-preview"),
    "granite_docling": VlmPreset("granite-docling-258m", "ibm-granite/granite-docling-258M"),
    "granite_docling_v2_500m": VlmPreset(
        "granite-docling-v2-500m", "ibm-granite/granite-docling-v2-500m"
    ),
    "granite_docling_v2_2b": VlmPreset(
        "granite-docling-v2-2b", "ibm-granite/granite-docling-v2-2b"
    ),
    # Compact parsers with permissive weights.
    "mineru2_pro": VlmPreset("mineru2.5-pro-1.2b", "opendatalab/MinerU2.5-Pro-2604-1.2B"),
    "nemotron_parse_v3_5": VlmPreset("nemotron-3.5-parse", "nvidia/Nemotron-3.5-Parse"),
    "lightonocr3_08b": VlmPreset("lightonocr-3-0.8b", "lightonai/LightOnOCR-3-0.8B"),
    "lightonocr3_4b": VlmPreset("lightonocr-3-4b", "lightonai/LightOnOCR-3-4B"),
    "deepseek_ocr2": VlmPreset(
        "deepseek-ocr-2",
        "deepseek-ai/DeepSeek-OCR-2",
        docling=False,
        api_only=True,
        response_format="deepseekocr_markdown",
        prompt="<|grounding|>Convert the document to markdown.",
    ),
    # Restricted terms (research comparison only; the terms are recorded as they are).
    "chandra_ocr2": VlmPreset("chandra-ocr-2", "datalab-to/chandra-ocr-2"),
    "dots_mocr": VlmPreset("dots.mocr", "rednote-hilab/dots.mocr"),
    # A general VLM, the hub's default for a single-VLM route (atrium-project#22): no boxes.
    "qwen3_8_27b": VlmPreset(
        "qwen3.8-27b",
        "Qwen/Qwen3.8-27B",
        boxes=False,
        docling=False,
        api_only=True,
        response_format="markdown",
        prompt=(
            "Convert this page to Markdown. Keep the reading order, mark headings with #, write "
            "tables as HTML <table> elements and lists as Markdown lists. Copy the text exactly, "
            "with its diacritics; do not translate, summarise or add anything."
        ),
        max_new_tokens=16384,
    ),
}
#: The same model in FP8, for a 48 GB card (an A40 or L40 of the ÚFAL cluster; #5, 12-13).
VLM_PRESETS["qwen3_8_27b_fp8"] = VlmPreset(
    "qwen3.8-27b-fp8",
    "Qwen/Qwen3.8-27B-FP8",
    boxes=False,
    docling=False,
    api_only=True,
    response_format="markdown",
    prompt=VLM_PRESETS["qwen3_8_27b"].prompt,
    max_new_tokens=16384,
)
VLM_ENGINES: Tuple[str, ...] = ("transformers", "vllm", "api")
#: The `para_config.txt` component of an in-process engine's library.
_ENGINE_COMPONENT = {"transformers": "transformers", "vllm": "vllm"}
_API_CONCURRENCY = 4
#: Docling's default `settings.perf.page_batch_size`.
_DOCLING_PAGE_BATCH = 4
_API_TIMEOUT_S = 600.0

#: Generation stops that leave a page's reading incomplete (Docling's `VlmStopReason` values):
#: the token budget, repetition detection, a failed inference. D13: the run fails on any.
STOPS_INCOMPLETE: Tuple[str, ...] = ("length", "repetition", "inference_error")

_REGION_BY_LABEL = {
    "page_header": REGION_HEADER,
    "page_footer": REGION_FOOTER,
    "footnote": REGION_FOOTNOTE,
}
_TABLE_LABELS = frozenset({"table", "document_index"})
#: Slack when testing a light line's centre against a Docling box: the two parsers round
#: glyph boxes differently, by a point or two.
_TOLERANCE = 2.0
#: A VLM places its boxes on a grid (DocTags and DocLang: 500 steps per side, about 1.2 pt on A4)
#: from a rendered image, so its boxes get twice the slack.
_VLM_TOLERANCE = 4.0


# ── settings ─────────────────────────────────────────────────────────────────


def standard_settings(env: Optional[Mapping[str, str]] = None) -> Dict[str, str]:
    """`--engine docling`'s two model settings, checked: the layout preset and TableFormer's mode."""
    env = os.environ if env is None else env
    layout = (env.get(LAYOUT_ENV) or LAYOUT_DEFAULT).strip()
    mode = (env.get(TABLE_MODE_ENV) or "accurate").strip().lower()
    if layout not in LAYOUT_PRESETS:
        raise DoclingSettingError(
            f"{LAYOUT_ENV}={layout!r} is not a layout preset; use one of {', '.join(LAYOUT_PRESETS)}"
        )
    if mode not in TABLE_MODES:
        raise DoclingSettingError(f"{TABLE_MODE_ENV}={mode!r}: use one of {', '.join(TABLE_MODES)}")
    return {"layout_model": layout, "table_mode": mode}


def vlm_settings(env: Optional[Mapping[str, str]] = None) -> Dict[str, Any]:
    """`--engine docling-vlm`'s settings, checked. `url` is the server's address: it goes to the
    engine, never into the paradata."""
    env = os.environ if env is None else env
    model = (env.get(VLM_MODEL_ENV) or VLM_DEFAULT).strip()
    preset = VLM_PRESETS.get(model)
    if preset is None:
        raise DoclingSettingError(
            f"{VLM_MODEL_ENV}={model!r} is not a preset of this benchmark; use one of "
            f"{', '.join(VLM_PRESETS)}"
        )
    engine = (env.get(VLM_ENGINE_ENV) or ("api" if preset.api_only else "transformers")).strip()
    if engine not in VLM_ENGINES:
        raise DoclingSettingError(
            f"{VLM_ENGINE_ENV}={engine!r}: use one of {', '.join(VLM_ENGINES)}"
        )
    if preset.api_only and engine != "api":
        raise DoclingSettingError(
            f"{model} runs only against a server: set {VLM_ENGINE_ENV}=api and {VLM_API_URL_ENV}"
        )
    settings: Dict[str, Any] = {"model": model, "repo": preset.repo, "engine": engine}
    if engine == "api":
        url = (env.get(VLM_API_URL_ENV) or "").strip()
        if not url:
            raise DoclingSettingError(
                f"{VLM_ENGINE_ENV}=api needs {VLM_API_URL_ENV}: an OpenAI-compatible chat completions "
                "endpoint, e.g. http://127.0.0.1:8000/v1/chat/completions of `vllm serve`"
            )
        settings["url"] = url
        settings["api_model"] = (env.get(VLM_API_MODEL_ENV) or "").strip() or None
        settings["concurrency"] = _positive(env, VLM_CONCURRENCY_ENV, _API_CONCURRENCY, int)
        # Docling hands the engine `page_batch_size` pages at a time (4 by default), so more requests in
        # flight than that need a larger batch.
        settings["page_batch_size"] = max(_DOCLING_PAGE_BATCH, settings["concurrency"])
        settings["timeout_s"] = _positive(env, VLM_TIMEOUT_ENV, _API_TIMEOUT_S, float)
    return settings


def _positive(env: Mapping[str, str], name: str, default: Any, kind: Any) -> Any:
    raw = (env.get(name) or "").strip()
    if not raw:
        return default
    try:
        value = kind(raw)
    except ValueError:
        value = 0
    if value <= 0:
        raise DoclingSettingError(f"{name}={raw!r}: a positive number")
    return value


def recorded_settings(settings: Mapping[str, Any]) -> Dict[str, Any]:
    """What the paradata `parameters` keep of the settings: no address (`url`)."""
    return {key: value for key, value in settings.items() if key != "url" and value is not None}


# ── running Docling ───────────────────────────────────────────────────────────


def _import_error(path: str, exc: ImportError) -> DoclingIncomplete:
    # Docling imports parts of its stack only when a page needs them: on 2026-10-09 the
    # models loaded and every PDF then failed on `cv2` (#5), under advice about models.
    module = getattr(exc, "name", None) or str(exc)
    package = _DISTRIBUTION.get(str(module), str(module))
    return DoclingIncomplete(
        f"Docling could not convert {os.path.basename(path)}: it imports {module!r}, which "
        f"is not installed ({type(exc).__name__}: {str(exc)[:200]}). Install the Docling "
        f"stack again: pip install -r requirements_digital_docling.txt (it holds {package}), "
        f"or use --engine light."
    )


def _apply_standard_settings(options: Any, settings: Mapping[str, str]) -> None:
    """Set a non-default layout preset or table mode; the defaults leave Docling's options as
    they are (the run of 12-11 and every earlier one)."""
    if settings["layout_model"] != LAYOUT_DEFAULT:
        from docling.datamodel.pipeline_options import (  # noqa: PLC0415
            LayoutObjectDetectionOptions,
        )

        options.layout_options = LayoutObjectDetectionOptions.from_preset(settings["layout_model"])
    if settings["table_mode"] != "accurate":
        from docling.datamodel.pipeline_options import TableFormerMode  # noqa: PLC0415

        options.table_structure_options.mode = TableFormerMode(settings["table_mode"])


def run_standard(
    path: str,
    settings: Optional[Mapping[str, str]] = None,
    page_range: Optional[Tuple[int, int]] = None,
) -> Any:
    """Docling's standard PDF pipeline with OCR off; Docling's `ConversionResult`."""
    settings = standard_settings() if settings is None else settings
    try:
        from docling.datamodel.base_models import InputFormat  # noqa: PLC0415
        from docling.datamodel.pipeline_options import PdfPipelineOptions  # noqa: PLC0415
        from docling.document_converter import DocumentConverter, PdfFormatOption  # noqa: PLC0415
    except ImportError as exc:
        raise missing_dependency("docling", "docling", "requirements_digital_docling.txt") from exc

    options = PdfPipelineOptions()
    options.do_ocr = False
    options.do_table_structure = True
    artifacts = os.environ.get(ARTIFACTS_ENV)
    if artifacts:
        options.artifacts_path = artifacts
    try:
        _apply_standard_settings(options, settings)
        converter = DocumentConverter(
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
        )
        if page_range is None:
            return converter.convert(path, raises_on_error=True)
        return converter.convert(path, raises_on_error=True, page_range=page_range)
    except ImportError as exc:
        raise _import_error(path, exc) from exc
    except Exception as exc:
        # The light engine has already read this PDF, so a failure here is Docling's
        # environment, and in practice its model weights: without DOCLING_ARTIFACTS_PATH it
        # fetches them from the Hugging Face Hub on first use. Advice, not a stack trace —
        # the same contract as any other missing dependency (exit 2).
        raise RuntimeError(
            f"Docling could not convert {os.path.basename(path)} "
            f"({type(exc).__name__}: {str(exc)[:200]}). Its layout and table models are "
            f"needed: run `docling-tools models download layout tableformer -o DIR` where "
            f"the Hugging Face Hub is reachable and set {ARTIFACTS_ENV}=DIR (the "
            f"digital-docling image does this at build time; another layout preset comes from "
            f"the Hugging Face cache), or use --engine light."
        ) from exc


def convert_with_docling(path: str) -> Dict[str, Any]:
    """Run Docling's standard PDF pipeline with OCR off; return the exported dict."""
    return run_standard(path).document.export_to_dict()


def api_params(preset_params: Mapping[str, Any], api_model: Optional[str]) -> Dict[str, Any]:
    """The request parameters the `api` engine sends. Docling uses a preset's own API parameters only
    when the caller passes none, so a served model name passed alone would drop them (DocLang's special
    tokens, LightOnOCR's sampling): with a name, the preset's parameters go along with it; without one,
    none are passed and Docling applies the preset's."""
    if not api_model:
        return {}
    return {**dict(preset_params), "model": api_model}


def _vlm_options(settings: Mapping[str, Any]) -> Any:
    """Docling's `VlmConvertOptions` for the preset and engine of `settings`."""
    from docling.datamodel.pipeline_options import VlmConvertOptions  # noqa: PLC0415
    from docling.datamodel.vlm_engine_options import (  # noqa: PLC0415
        ApiVlmEngineOptions,
        TransformersVlmEngineOptions,
        VllmVlmEngineOptions,
        VlmEngineType,
    )

    preset = VLM_PRESETS[settings["model"]]
    engine = settings["engine"]
    if engine == "api":
        preset_params: Dict[str, Any] = {"model": preset.repo}
        if preset.docling:
            spec = VlmConvertOptions.get_preset(settings["model"]).model_spec
            preset_params = dict(spec.get_api_config(VlmEngineType.API).params)
        params = api_params(preset_params, settings.get("api_model"))
        engine_options: Any = ApiVlmEngineOptions(
            engine_type=VlmEngineType.API,
            url=settings["url"],
            params=params,
            concurrency=settings["concurrency"],
            timeout=settings["timeout_s"],
        )
    elif preset.docling:
        trust = VlmConvertOptions.get_preset(settings["model"]).model_spec.trust_remote_code
        cls = TransformersVlmEngineOptions if engine == "transformers" else VllmVlmEngineOptions
        engine_options = cls(trust_remote_code=trust)
    else:  # pragma: no cover - vlm_settings() refuses it
        raise DoclingSettingError(f"{settings['model']} runs only against a server")
    if preset.docling:
        return VlmConvertOptions.from_preset(settings["model"], engine_options=engine_options)
    from docling.datamodel.pipeline_options_vlm_model import ResponseFormat  # noqa: PLC0415
    from docling.datamodel.stage_model_specs import VlmModelSpec  # noqa: PLC0415

    spec = VlmModelSpec(
        name=preset.component,
        default_repo_id=preset.repo,
        prompt=preset.prompt,
        response_format=ResponseFormat(preset.response_format),
        supported_engines={VlmEngineType.API},
        max_new_tokens=preset.max_new_tokens,
    )
    return VlmConvertOptions(model_spec=spec, engine_options=engine_options, scale=2.0)


def run_vlm(
    path: str,
    settings: Optional[Mapping[str, Any]] = None,
    page_range: Optional[Tuple[int, int]] = None,
) -> Tuple[Any, int]:
    """Docling's `VlmPipeline` over the PDF's page images: the `ConversionResult` (never raising on
    a page's failure: `page_facts` reads it) and the preset's token budget."""
    settings = vlm_settings() if settings is None else settings
    try:
        from docling.datamodel.base_models import InputFormat  # noqa: PLC0415
        from docling.datamodel.pipeline_options import VlmPipelineOptions  # noqa: PLC0415
        from docling.document_converter import DocumentConverter, PdfFormatOption  # noqa: PLC0415
        from docling.pipeline.vlm_pipeline import VlmPipeline  # noqa: PLC0415
    except ImportError as exc:
        raise missing_dependency(
            "docling (VLM pipeline)", "docling", "requirements_digital_docling_vlm.txt"
        ) from exc
    try:
        vlm = _vlm_options(settings)
        options = VlmPipelineOptions(vlm_options=vlm)
        if settings["engine"] == "api":
            options.enable_remote_services = True
        if settings.get("page_batch_size"):
            from docling.datamodel.settings import settings as docling_settings  # noqa: PLC0415

            docling_settings.perf.page_batch_size = int(settings["page_batch_size"])
        converter = DocumentConverter(
            format_options={
                InputFormat.PDF: PdfFormatOption(pipeline_cls=VlmPipeline, pipeline_options=options)
            }
        )
        kwargs: Dict[str, Any] = {"raises_on_error": False}
        if page_range is not None:
            kwargs["page_range"] = page_range
        result = converter.convert(path, **kwargs)
    except DoclingSettingError:
        raise
    except ImportError as exc:
        raise _import_error(path, exc) from exc
    except Exception as exc:
        raise RuntimeError(
            f"Docling's VLM pipeline could not convert {os.path.basename(path)} with "
            f"{settings['model']} ({settings['engine']}; {type(exc).__name__}: {str(exc)[:300]}). "
            f"The model's weights must be in the Hugging Face cache (huggingface-cli download "
            f"{settings['repo']}, then HF_HUB_OFFLINE=1), its engine installed "
            f"(requirements_digital_docling_vlm.txt; vLLM in its own environment), or its server "
            f"reachable; or use --engine light."
        ) from exc
    return result, int(vlm.model_spec.max_new_tokens)


def _value(obj: Any) -> Any:
    return getattr(obj, "value", obj)


def page_facts(result: Any, max_new_tokens: Optional[int] = None) -> List[Dict[str, Any]]:
    """One row per page of a Docling conversion: the VLM's tokens, generation time and stop reason.
    Under transformers Docling leaves the stop reason `unspecified`, so a reply of the full token
    budget counts as stopped on `length`. Docling generates pages in batches and gives each page its
    batch's time (`generation_seconds`): a page's cost is the run's wall time over its pages
    (`.run.json`), not this."""
    rows: List[Dict[str, Any]] = []
    for page in getattr(result, "pages", None) or []:
        predictions = getattr(page, "predictions", None)
        reply = getattr(predictions, "vlm_response", None)
        row: Dict[str, Any] = {"page": int(page.page_no)}
        if reply is not None:
            stop = str(_value(getattr(reply, "stop_reason", None)) or "unspecified")
            tokens = getattr(reply, "num_tokens", None)
            if stop == "unspecified" and max_new_tokens and tokens and tokens >= max_new_tokens:
                stop = "length"
            seconds = getattr(reply, "generation_time", None)
            row.update(
                {
                    "tokens": tokens,
                    "generation_seconds": round(float(seconds), 3)
                    if seconds is not None and seconds >= 0
                    else None,
                    "stop_reason": stop,
                    "error": getattr(reply, "error_message", None),
                }
            )
        rows.append(row)
    return rows


def incomplete_pages(facts: List[Dict[str, Any]]) -> List[Tuple[int, str]]:
    """The pages whose generation stopped short, with the reason."""
    return [
        (row["page"], row["stop_reason"])
        for row in facts
        if row.get("stop_reason") in STOPS_INCOMPLETE
    ]


def _expected_pages(path: str, page_range: Optional[Tuple[int, int]]) -> List[int]:
    if page_range is not None:
        return list(range(page_range[0], page_range[1] + 1))
    import pypdfium2  # noqa: PLC0415

    pdf = pypdfium2.PdfDocument(path)
    try:
        return list(range(1, len(pdf) + 1))
    finally:
        pdf.close()


def check_complete(
    path: str,
    facts: List[Dict[str, Any]],
    result: Any,
    page_range: Optional[Tuple[int, int]] = None,
) -> None:
    """D13 for a VLM reading: a page stopped short, a page missing from the result, or a failed
    conversion fails the run (exit 4), naming the pages; nothing partial is written."""
    from atrium_limits import ContentLimitError  # noqa: PLC0415

    stopped = incomplete_pages(facts)
    errors = [
        str(getattr(e, "error_message", e))[:160] for e in getattr(result, "errors", None) or []
    ]
    missing = sorted(set(_expected_pages(path, page_range)) - {row["page"] for row in facts})
    if any(reason == "inference_error" for _, reason in stopped) or errors or missing:
        failed = [f"p. {p}" for p, reason in stopped if reason == "inference_error"]
        failed += [f"p. {p} not read" for p in missing]
        raise DigitalInputError(
            "conversion_failed",
            f"the VLM reading of {os.path.basename(path)} failed: "
            + "; ".join(failed + errors)[:600],
        )
    if stopped:
        raise ContentLimitError(
            "vlm_max_new_tokens",
            "stopped",
            len(stopped),
            "generation stopped short on "
            + ", ".join(f"p. {p} ({reason})" for p, reason in stopped),
        )


def _strip_images(ir: Dict[str, Any]) -> Dict[str, Any]:
    """The exported dict without the page and picture images Docling embeds as data URIs."""
    out = dict(ir)
    pages = {}
    for key, page in (ir.get("pages") or {}).items():
        page = dict(page)
        if isinstance(page.get("image"), dict):
            page["image"] = {k: v for k, v in page["image"].items() if k != "uri"}
        pages[key] = page
    out["pages"] = pages
    pictures = []
    for picture in ir.get("pictures") or []:
        picture = dict(picture)
        if isinstance(picture.get("image"), dict):
            picture["image"] = {k: v for k, v in picture["image"].items() if k != "uri"}
        pictures.append(picture)
    out["pictures"] = pictures
    return out


def side_paths(ir_out: str) -> Tuple[str, str]:
    """`X.docling.json` → (`X.docling.pages.jsonl`, `X.docling.run.json`)."""
    stem = ir_out[:-5] if ir_out.endswith(".json") else ir_out
    return f"{stem}.pages.jsonl", f"{stem}.run.json"


def write_side_files(
    ir_out: str, ir: Dict[str, Any], facts: List[Dict[str, Any]], run: Dict[str, Any]
) -> None:
    """Docling's document (the model's own text: private research data, not a paradata output),
    one line of generation facts per page, and the run's settings and timing."""
    pages_path, run_path = side_paths(ir_out)
    os.makedirs(os.path.dirname(ir_out) or ".", exist_ok=True)
    for target, text in (
        (ir_out, json.dumps(_strip_images(ir), ensure_ascii=False, indent=1) + "\n"),
        (pages_path, "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in facts)),
        (run_path, json.dumps(run, ensure_ascii=False, indent=2) + "\n"),
    ):
        tmp = f"{target}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, target)


def _versions(*names: str) -> Dict[str, str]:
    from importlib import metadata  # noqa: PLC0415

    found = {}
    for name in names:
        try:
            found[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            continue
    return found


def model_revision(repo: str) -> Optional[str]:
    """The snapshot of `repo` in the local Hugging Face cache, if there is one."""
    try:
        from huggingface_hub import snapshot_download  # noqa: PLC0415

        return os.path.basename(snapshot_download(repo, local_files_only=True))
    except Exception:
        return None


def cuda_peak_mb() -> Optional[float]:
    """Peak CUDA memory torch allocated in this process (in-process engines), if torch is loaded."""
    import sys  # noqa: PLC0415

    torch = sys.modules.get("torch")
    try:
        if torch is not None and torch.cuda.is_available():
            return round(torch.cuda.max_memory_allocated() / 2**20, 1)
    except Exception:
        return None
    return None


def run_facts(settings: Mapping[str, Any], seconds: float, engine: str) -> Dict[str, Any]:
    """The `.run.json` of `--docling-ir-out`: settings (no address), versions, time, GPU peak."""
    run = {
        "engine": engine,
        "settings": recorded_settings(settings),
        "versions": _versions(
            "docling-slim", "docling", "docling-core", "transformers", "vllm", "torch"
        ),
        "seconds": round(seconds, 3),
        "cuda_peak_mb": cuda_peak_mb(),
    }
    if "repo" in settings:
        run["revision"] = model_revision(str(settings["repo"]))
    return run


def convert_with_docling_vlm(
    path: str,
    settings: Optional[Mapping[str, Any]] = None,
    page_range: Optional[Tuple[int, int]] = None,
    ir_out: Optional[str] = None,
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Run the VLM pipeline; return Docling's exported dict and the per-page facts.

    With `ir_out` both are written first, with the run's facts, so a benchmark keeps a reading
    that then fails D13 (`check_complete`)."""
    settings = vlm_settings() if settings is None else settings
    started = time.monotonic()
    result, budget = run_vlm(path, settings, page_range)
    facts = page_facts(result, budget)
    document = getattr(result, "document", None)
    ir = document.export_to_dict() if document is not None else {}
    if ir_out:
        run = run_facts(settings, time.monotonic() - started, "docling-vlm")
        run["max_new_tokens"] = budget
        write_side_files(ir_out, ir, facts, run)
    check_complete(path, facts, result, page_range)
    return ir, facts


# ── reading the exported dict ─────────────────────────────────────────────────


def _resolve(ir: Dict[str, Any], ref: str) -> Optional[Dict[str, Any]]:
    """`#/texts/3` → the item."""
    parts = ref.lstrip("#/").split("/")
    if len(parts) != 2 or not parts[1].isdigit():
        return None
    items = ir.get(parts[0]) or []
    index = int(parts[1])
    return items[index] if 0 <= index < len(items) else None


def iter_items(ir: Dict[str, Any]) -> Iterator[Dict[str, Any]]:
    """Every content item in Docling's reading order: the body tree, then the furniture tree.

    Groups (lists, inline groups) are transparent; a picture's or table's children (its
    caption, text inside a figure) follow it. Each item is yielded once even when two
    trees reference it.
    """
    seen = set()

    def walk(node: Dict[str, Any]) -> Iterator[Dict[str, Any]]:
        for child in node.get("children") or []:
            item = _resolve(ir, child.get("$ref", "")) if isinstance(child, dict) else None
            if item is None or item.get("self_ref") in seen:
                continue
            seen.add(item.get("self_ref"))
            if not item.get("self_ref", "").startswith("#/groups/"):
                yield item
            yield from walk(item)

    for root in ("body", "furniture"):
        yield from walk(ir.get(root) or {})


def _page_height(ir: Dict[str, Any], page_no: int) -> float:
    page = (ir.get("pages") or {}).get(str(page_no)) or {}
    return float((page.get("size") or {}).get("height") or 0.0)


def top_left(box: Dict[str, Any], height: float) -> List[float]:
    """A Docling bbox as `$defs/bbox`: [x0, top, x1, bottom], origin top-left, y down."""
    left, t, right, b = (float(box.get(k, 0.0)) for k in ("l", "t", "r", "b"))
    if str(box.get("coord_origin", "TOPLEFT")).upper() == "BOTTOMLEFT":
        t, b = height - t, height - b
    top, bottom = min(t, b), max(t, b)
    return [round(min(left, right), 3), round(top, 3), round(max(left, right), 3), round(bottom, 3)]


def _centre_in(line: DigitalLine, box: List[float], tolerance: float = _TOLERANCE) -> bool:
    if not line.bbox:
        return False
    cx = (line.bbox[0] + line.bbox[2]) / 2
    cy = (line.bbox[1] + line.bbox[3]) / 2
    return (
        box[0] - tolerance <= cx <= box[2] + tolerance
        and box[1] - tolerance <= cy <= box[3] + tolerance
    )


def _heading_level(item: Dict[str, Any]) -> Optional[int]:
    label = item.get("label")
    if label == "title":
        return 1
    if label == "section_header":
        try:
            level = int(item.get("level") or 1)
        except (TypeError, ValueError):
            level = 1
        return max(1, min(level, 6))
    return None


def boxed_pages(ir: Dict[str, Any]) -> set:
    """The pages where at least one item carries a box: the pages a mapping can lay out."""
    return {
        int(prov.get("page_no") or 0)
        for item in iter_items(ir)
        for prov in item.get("prov") or []
        if prov.get("bbox")
    }


# ── the refinement ────────────────────────────────────────────────────────────


def _claim(
    pool: List[DigitalLine], box: List[float], tolerance: float = _TOLERANCE
) -> List[DigitalLine]:
    """Take the light lines whose centre lies in `box` out of `pool`, top to bottom."""
    taken = [line for line in pool if _centre_in(line, box, tolerance)]
    for line in taken:
        pool.remove(line)
    return sorted(taken, key=lambda ln: (ln.bbox[1], ln.bbox[0]))


#: Characters a model and a text layer write differently for the same glyph.
_FOLD = str.maketrans(
    {
        "–": "-",
        "—": "-",
        "−": "-",
        "­": None,
        "„": '"',
        "“": '"',
        "”": '"',
        "’": "'",
        "‘": "'",
        " ": " ",
    }
)


def squash(text: str) -> str:
    """Text compared by what it says: NFC, dashes and quotes folded, no whitespace, case-folded."""
    folded = unicodedata.normalize("NFC", text).translate(_FOLD)
    return re.sub(r"\s+", "", folded).casefold()


def _match(area: List[DigitalLine], text: str) -> List[DigitalLine]:
    """The light lines of a table's box that read as a cell's text: one line equal to it, or
    consecutive lines (in reading order) whose joined text is. Conservative: no partial match."""
    target = squash(text)
    if not target:
        return []
    ordered = sorted(area, key=lambda ln: (ln.bbox[1], ln.bbox[0]) if ln.bbox else (0.0, 0.0))
    for line in ordered:
        if squash(line.text) == target:
            area.remove(line)
            return [line]
    for start, first in enumerate(ordered):
        head = squash(first.text)
        if not head or not target.startswith(head):
            continue
        taken, joined = [first], head
        for line in ordered[start + 1 :]:
            piece = squash(line.text)
            if piece and target.startswith(joined + piece):
                taken.append(line)
                joined += piece
            if joined == target:
                for done in taken:
                    area.remove(done)
                return taken
    return []


def _table(
    item: Dict[str, Any],
    number: int,
    page: DigitalPage,
    pool: List[DigitalLine],
    height: float,
    own_text: bool = True,
    table_box: Optional[List[float]] = None,
    counts: Optional[Counter] = None,
) -> Tuple[DigitalTable, List[DigitalLine]]:
    data = item.get("data") or {}
    group = f"tbl{number}"
    grid = DigitalTable(
        table_id=f"t{number}",
        page=page.page,
        n_rows=int(data.get("num_rows") or 0),
        n_cols=int(data.get("num_cols") or 0),
        group_id=group,
    )
    counts = Counter() if counts is None else counts
    # A VLM's table: its lines are those of the table's box, handed to cells by box or by text;
    # the lines no cell takes go back to the page (strays: kept, never lost).
    area = _claim(pool, table_box, _VLM_TOLERANCE) if not own_text and table_box else pool
    lines: List[DigitalLine] = []
    owners: Dict[Tuple[int, int], Dict[str, Any]] = {}
    cells = (
        sorted(
            data.get("table_cells") or [],
            key=lambda c: (
                int(c.get("start_row_offset_idx", 0)),
                int(c.get("start_col_offset_idx", 0)),
            ),
        )
        if not own_text
        else data.get("table_cells") or []
    )
    for cell in cells:
        r0, c0 = int(cell.get("start_row_offset_idx", 0)), int(cell.get("start_col_offset_idx", 0))
        r1 = int(cell.get("end_row_offset_idx", r0 + 1))
        c1 = int(cell.get("end_col_offset_idx", c0 + 1))
        cell_group = f"{group}-r{r0}c{c0}"
        entry: Dict[str, Any] = {
            "row": r0,
            "col": c0,
            "is_header": bool(cell.get("column_header")),
            "group_id": cell_group,
        }
        if r1 - r0 > 1:
            entry["rowspan"] = r1 - r0
        if c1 - c0 > 1:
            entry["colspan"] = c1 - c0
        box = top_left(cell["bbox"], height) if cell.get("bbox") else None
        text = unmapped_to_replacement(str(cell.get("text") or "").strip())
        if box:
            entry["bbox"] = box
            claimed = _claim(area, box, _TOLERANCE if own_text else _VLM_TOLERANCE)
        elif not own_text:
            claimed = _match(area, text)
        else:
            claimed = []
        if not claimed and text:
            if own_text:
                claimed = [DigitalLine(page=page.page, line=0, text=text, bbox=box)]
            else:
                counts["cells_unbacked"] += 1
        for line in claimed:
            line.group_id = cell_group
            line.heading_level = None
            line.region = None
        lines.extend(claimed)
        for r in range(r0, max(r1, r0 + 1)):
            for c in range(c0, max(c1, c0 + 1)):
                owners[(r, c)] = entry
    if area is not pool:
        pool.extend(area)
    for (r, c), owner in sorted(owners.items()):
        if (r, c) == (owner["row"], owner["col"]):
            grid.cells.append(owner)
        else:
            grid.cells.append(
                {"row": r, "col": c, "is_header": owner["is_header"], "group_id": owner["group_id"]}
            )
    grid.n_rows = max(grid.n_rows, max((r for r, _ in owners), default=-1) + 1)
    grid.n_cols = max(grid.n_cols, max((c for _, c in owners), default=-1) + 1)
    return grid, lines


def docling_to_digital(
    ir: Dict[str, Any], light: DigitalDocument, own_text: bool = True
) -> DigitalDocument:
    """Lay Docling's structure over the light engine's lines. See the module docstring.

    `light` supplies everything Docling does not describe — the page census (text layer,
    images, labels, sizes) and the line geometry — and is modified in place and returned.

    `own_text=False` (a VLM's reading, `--engine docling-vlm`): an item or table cell that no
    light line backs writes nothing and is counted (`items_unbacked`, `chars_unbacked`,
    `cells_unbacked`); a page the model placed nothing on keeps the light structure
    (`pages_unmapped`). The counts go to `light.engine_params["vlm_mapping"]`.
    """
    pages = {page.page_index: page for page in light.pages}
    pools = {index: list(page.lines) for index, page in pages.items()}
    ordered: Dict[int, List[DigitalLine]] = {index: [] for index in pages}
    tables: Dict[int, List[DigitalTable]] = {index: [] for index in pages}
    table_count = 0
    counts: Counter = Counter()
    tolerance = _TOLERANCE if own_text else _VLM_TOLERANCE
    mapped = set(pages) if own_text else boxed_pages(ir) & set(pages)

    for number, item in enumerate(iter_items(ir)):
        label = item.get("label")
        if label == "picture":
            continue
        for prov in item.get("prov") or []:
            page_no = int(prov.get("page_no") or 0)
            page = pages.get(page_no)
            if page is None or not prov.get("bbox"):
                continue
            height = _page_height(ir, page_no) or page.height
            box = top_left(prov["bbox"], height)
            if label in _TABLE_LABELS:
                grid, lines = _table(
                    item, table_count, page, pools[page_no], height, own_text, box, counts
                )
                table_count += 1
                if grid.n_rows and grid.n_cols and grid.cells:
                    tables[page_no].append(grid)
                    ordered[page_no].extend(lines)
                else:
                    pools[page_no].extend(lines)
                continue
            claimed = _claim(pools[page_no], box, tolerance)
            if not claimed:
                text = str(item.get("text") or "")
                span = prov.get("charspan")
                if span and len(item.get("prov") or []) > 1:
                    text = text[int(span[0]) : int(span[1])]
                text = unmapped_to_replacement(" ".join(text.split()))
                if not text:
                    continue
                if not own_text:
                    counts["items_unbacked"] += 1
                    counts["chars_unbacked"] += len(text)
                    continue
                claimed = [DigitalLine(page=page.page, line=0, text=text, bbox=box)]
            for line in claimed:
                line.group_id = f"d{number}"
                line.heading_level = _heading_level(item)
                line.region = _REGION_BY_LABEL.get(label)
                line.column = 0
            ordered[page_no].extend(claimed)

    for index, page in pages.items():
        if index not in mapped:
            counts["pages_unmapped"] += 1
            continue  # the light engine's structure stays: the model placed nothing here
        lines = ordered[index]
        # Light lines no Docling item claimed: kept, each before the first ordered line
        # that starts below it — text is never dropped for want of a layout label.
        for stray in sorted(pools[index], key=lambda ln: ln.bbox[1] if ln.bbox else 0.0):
            stray.group_id = None
            top = stray.bbox[1] if stray.bbox else float("inf")
            at = next(
                (i for i, ln in enumerate(lines) if ln.bbox and ln.bbox[1] > top + _TOLERANCE),
                len(lines),
            )
            lines.insert(at, stray)
        page.lines = lines
        page.tables = tables[index]

    if own_text:
        light.engine = "docling"
        light.use(*COMPONENTS)
    else:
        light.engine = "docling-vlm"
        light.engine_params["vlm_mapping"] = {
            key: int(counts.get(key, 0))
            for key in ("items_unbacked", "chars_unbacked", "cells_unbacked", "pages_unmapped")
        }
    renumber_lines(light)
    return light


def refine_with_docling(
    path: str, light: DigitalDocument, ir_out: Optional[str] = None
) -> DigitalDocument:
    """`digital_to_json.extract()`'s entry point for `--engine docling`."""
    settings = standard_settings()
    started = time.monotonic()
    result = run_standard(path, settings)
    ir = result.document.export_to_dict()
    if ir_out:
        write_side_files(
            ir_out,
            ir,
            page_facts(result),
            run_facts(settings, time.monotonic() - started, "docling"),
        )
    document = docling_to_digital(ir, light)
    component = LAYOUT_PRESETS[settings["layout_model"]]
    if component != "docling-layout-heron":
        document.components.remove("docling-layout-heron")
        document.use(component)
    document.engine_params["docling"] = dict(settings)
    document.component_versions.update(_versions("docling-slim"))
    if "docling-slim" in document.component_versions:
        document.component_versions["docling"] = document.component_versions.pop("docling-slim")
    return document


def refine_with_docling_vlm(
    path: str, light: DigitalDocument, ir_out: Optional[str] = None
) -> DigitalDocument:
    """`digital_to_json.extract()`'s entry point for `--engine docling-vlm`."""
    settings = vlm_settings()
    ir, facts = convert_with_docling_vlm(path, settings, ir_out=ir_out)
    document = docling_to_digital(ir, light, own_text=False)
    preset = VLM_PRESETS[settings["model"]]
    # docling-parse renders the page images the model reads; the weights are the model's.
    document.use("docling", "docling-parse", preset.component)
    engine_component = _ENGINE_COMPONENT.get(settings["engine"])
    if engine_component:
        document.use(engine_component)
    versions = _versions("docling-slim", "transformers", "vllm")
    if "docling-slim" in versions:
        versions["docling"] = versions.pop("docling-slim")
    revision = model_revision(preset.repo)
    if revision:
        versions[preset.component] = revision
    document.component_versions.update(versions)
    document.engine_params["docling_vlm"] = recorded_settings(settings)
    document.engine_params["vlm_pages"] = {
        "pages": len(facts),
        "tokens": sum(int(row.get("tokens") or 0) for row in facts),
    }
    return document
