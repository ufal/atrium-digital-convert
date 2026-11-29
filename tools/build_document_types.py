#!/usr/bin/env python3
"""tools/build_document_types.py — the document-type list for decision models (#8; ufal/atrium-project#83).

A decision model gives each PDF page, and each document, a type chosen from a fixed list. That list
is AMČR's heslář ``dokument_typ`` (41 terms). This script generates it, so it is never written by
hand. The source is atrium-keyword-extract's vocabulary build, ``data_samples/vocab/amcr_flat.json``,
harvested from AMČR's OAI-PMH endpoint, CC0.

**A form list, asked from images only.** ``dokument_typ`` says what a document *is* (a report, a
site photograph, a trench plan, a map), not what it is about. Under the rule of
ufal/atrium-project#83, form is decided by the tools that see images (this repository and
atrium-page-classification) and never from text; the text-only tools decide content. So no view of
the list carries text: the text layer is never sent.

* **The 9 data-only types** are left out: those whose ``broader`` is ``HES-000217`` ("digitální
  soubor"), i.e. the ecofact-analysis, geodetic, geophysical, GNSS, fieldwork and vector-plan data and
  the three 3D types. A PDF page is none of them. The script fails unless exactly these 9 drop out.
* **The other 32** keep their ``api.aiscr.cz`` URI and Czech and English labels. Each gets an English
  slug and one of 6 coarse groups, from the table below (the #8 plan). A term the table does not map
  is an error: when AMČR adds a type, it is placed here on purpose.
* ``neurčený dokument`` (``unspecified``) is the abstain option.

The output, ``decisions/document_type.v4.json``, follows ``decisions/question_set.schema.json``:
its source (the vocabulary's repository, commit and SHA-512), the options with their AMČR URIs and
labels, and three views, each one request shape with its state and questions in the
``/v1/systemone`` wire format and their SHA-512 digest (``VIEWS``):

* ``page`` (one rendered page): ``group`` (6) and ``image_type``, the 25 picture types (photographs,
  aerial photographs, plans and maps, the object drawing) and the abstain option. A written page's
  genre is not asked: an inner page of a report rarely shows it.
* ``figure`` (one picture, cut from its page by the box of a docproc ``figure``, ``image`` or
  ``chart`` block): ``image_type``. A text page with a site photograph is ``text`` as a page, and its
  photograph is still typed.
* ``document`` (the first pages, at most 4, a request's image limit): ``group`` and
  ``document_type``, all 32 types, the 6 written genres included, which a title page shows.

The questions name no input ("this document"); the view's state says what the images are. v4
(2026-11-29) adds the figure view and the layout of ``question_set.schema.json``; v3 asked images only
with a view per level, v2 had a text view for atrium-keyword-extract, v1 one question set for both
tools, and v0 was never run. atrium-page-classification's track 2 (its #58) is the planned consumer
of the picture types. The list is a draft until AMČR agrees to it (ufal/atrium-project#83); nothing
reaches the docproc or the record before then.

    python3 tools/build_document_types.py --vocab ../atrium-keyword-extract/data_samples/vocab/amcr_flat.json
    python3 tools/build_document_types.py --vocab <file> --check     # exit 1 if the committed list differs
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from atrium_page_selection import FIGURE_TYPES  # noqa: E402

OUTPUT = REPO_ROOT / "decisions" / "document_type.v4.json"
VERSION = 4
SET_FORMAT = "atrium-decision-set/1"
AGREEMENT = "pending: AMČR's agreement to the list (ufal/atrium-project#83)"
DEFAULT_VOCAB = (
    REPO_ROOT.parent / "atrium-keyword-extract" / "data_samples" / "vocab" / "amcr_flat.json"
)

SCHEME = "dokument_typ"
DATA_ONLY_BROADER = "HES-000217"  # digitální soubor
EXPECTED_DATA_ONLY = 9
ABSTAIN = "unspecified"
#: The groups whose types an image of a single page can tell apart.
PICTURE_GROUPS = ("photograph", "aerial_photograph", "plan_or_map", "drawing")
#: The docproc block types a figure is cut from: those ``atrium_page_selection`` counts as a page's
#: figures (atrium-project#84 decisions 4 and 6), digital-convert's ``figure`` first.
FIGURE_BLOCK_TYPES = ("figure", *sorted(FIGURE_TYPES - {"figure"}))

GROUPS: Dict[str, Tuple[str, str]] = {
    "text": (
        "text",
        "a written document: a report, its annex, an expert or client report, a brief report or other text",
    ),
    "photograph": (
        "photograph",
        "a photograph taken on the ground: landscape, site, trench, feature, object, people",
    ),
    "aerial_photograph": (
        "aerial photograph",
        "a photograph taken from the air, of a landscape, site or crop marks",
    ),
    "plan_or_map": (
        "plan or map",
        "a plan of a region, site, excavation, trench or feature, or a map",
    ),
    "drawing": ("drawing", "a drawing of an object"),
    "unspecified": ("unspecified", "none of the above can be told"),
}

#: HES number -> (group, option id): the 32 types a PDF page can be (#8 plan, Phase A).
TYPE_MAP: Dict[str, Tuple[str, str]] = {
    "HES-001075": ("text", "fieldwork_report"),
    "HES-001076": ("text", "report_annex"),
    "HES-001077": ("text", "expert_report"),
    "HES-001079": ("text", "client_report"),
    "HES-001080": ("text", "brief_report"),
    "HES-001081": ("text", "other_text"),
    "HES-001088": ("photograph", "photo_landscape"),
    "HES-001089": ("photograph", "photo_site"),
    "HES-001090": ("photograph", "photo_excavation"),
    "HES-001091": ("photograph", "photo_person"),
    "HES-001092": ("photograph", "photo_event"),
    "HES-001093": ("photograph", "photo_fieldwork"),
    "HES-001094": ("photograph", "photo_feature"),
    "HES-001095": ("photograph", "photo_object"),
    "HES-001096": ("photograph", "microphotograph"),
    "HES-001097": ("photograph", "photo_conservation"),
    "HES-001098": ("aerial_photograph", "aerial_landscape"),
    "HES-001099": ("aerial_photograph", "aerial_site"),
    "HES-001100": ("aerial_photograph", "aerial_fieldwork"),
    "HES-001102": ("aerial_photograph", "aerial_vegetation_marks"),
    "HES-001103": ("aerial_photograph", "aerial_soil_marks"),
    "HES-001104": ("aerial_photograph", "aerial_snow_marks"),
    "HES-001105": ("aerial_photograph", "aerial_shadow_marks"),
    "HES-001116": ("aerial_photograph", "aerial_method"),
    "HES-001101": ("plan_or_map", "plan_region"),
    "HES-001106": ("plan_or_map", "plan_site"),
    "HES-001107": ("plan_or_map", "plan_fieldwork"),
    "HES-001108": ("plan_or_map", "plan_trench"),
    "HES-001109": ("plan_or_map", "plan_feature"),
    "HES-001111": ("plan_or_map", "map"),
    "HES-001110": ("drawing", "object_drawing"),
    "HES-001112": ("unspecified", ABSTAIN),
}

GROUP_INSTRUCTIONS = "What kind of document is this, broadly?"
TYPE_INSTRUCTIONS = "Which AMČR document type is this?"
IMAGE_TYPE_INSTRUCTIONS = (
    "If this is a photograph, an aerial photograph, a plan, a map or a drawing, which AMČR document "
    "type is it? Answer unspecified for written text, or when the type cannot be told."
)
FIGURE_TYPE_INSTRUCTIONS = (
    "Which AMČR document type is this picture? Answer unspecified when it is none of these, or when "
    "the type cannot be told."
)

#: The views, one per request shape, images only. ``groups``: the type groups the type question
#: offers (``None``: all), the abstain option always included; ``type_question``: its id;
#: ``group_question``: whether ``group`` is asked too.
VIEWS: Dict[str, Dict[str, Any]] = {
    "page": {
        "level": "page",
        "inputs": ["page_image"],
        "item": "the attached image of one page of a document from an archaeological archive",
        "group_question": True,
        "groups": PICTURE_GROUPS,
        "type_question": "image_type",
        "instructions": IMAGE_TYPE_INSTRUCTIONS,
    },
    "figure": {
        "level": "block",
        "inputs": ["figure_crop"],
        "block_types": list(FIGURE_BLOCK_TYPES),
        "item": "the attached image of one picture cut from a page of a document from an archaeological archive",
        "group_question": False,
        "groups": PICTURE_GROUPS,
        "type_question": "image_type",
        "instructions": FIGURE_TYPE_INSTRUCTIONS,
    },
    "document": {
        "level": "document",
        "inputs": ["document_pages"],
        "item": "the attached images of the first pages of one document from an archaeological archive, in order",
        "group_question": True,
        "groups": None,
        "type_question": "document_type",
        "instructions": TYPE_INSTRUCTIONS,
    },
}


def canonical_sha512(value: Any) -> str:
    """SHA-512 of the canonical JSON of *value*: sorted keys, no spaces, UTF-8."""
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha512(canonical.encode("utf-8")).hexdigest()


def sha512_file(path: Path) -> str:
    """SHA-512 of a file's bytes."""
    return hashlib.sha512(Path(path).read_bytes()).hexdigest()


def _source_commit(path: Path) -> str:
    """The commit of the repository holding *path*, with ``+dirty`` when the file differs from it."""
    try:
        head = subprocess.run(
            ["git", "-C", str(path.parent), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "-C", str(path.parent), "status", "--porcelain", "--", path.name],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return head + ("+dirty" if dirty else "")


def load_scheme(vocab: Path) -> List[Dict[str, Any]]:
    """The ``dokument_typ`` terms of the vocabulary build, in the heslář's order (``sort``, then HES)."""
    data = json.loads(vocab.read_text(encoding="utf-8"))
    terms = data["terms"]
    terms = list(terms.values()) if isinstance(terms, dict) else terms
    scheme = [t for t in terms if t.get("scheme") == SCHEME]
    return sorted(scheme, key=lambda t: (t.get("sort") or 0, t["source_id"]))


def view_options(
    types: Sequence[Mapping[str, Any]], groups: Optional[Sequence[str]] = None
) -> List[str]:
    """The type ids a view offers, in list order: those of *groups* (all when ``None``) and the abstain option."""
    return [t["id"] for t in types if groups is None or t["group"] in groups or t["id"] == ABSTAIN]


def view_questions(types: Sequence[Mapping[str, Any]], view: Mapping[str, Any]) -> Dict[str, Any]:
    """The questions of one view: ``group`` where the view asks it, then the type question. A type's
    criterion is the same text in every view."""
    by_id = {t["id"]: t for t in types}
    questions: Dict[str, Any] = {}
    if view["group_question"]:
        questions["group"] = {
            "type": "choice",
            "instructions": GROUP_INSTRUCTIONS,
            "criteria": {gid: f"{label}: {text}" for gid, (label, text) in GROUPS.items()},
        }
    questions[view["type_question"]] = {
        "type": "choice",
        "instructions": view["instructions"],
        "criteria": {
            tid: f"{by_id[tid]['en']} ({by_id[tid]['cs']})"
            for tid in view_options(types, view["groups"])
        },
    }
    return questions


def view_entry(types: Sequence[Mapping[str, Any]], view: Mapping[str, Any]) -> Dict[str, Any]:
    """One view as the list keeps it (``question_set.schema.json``): what the model sees, the state
    and the questions as sent, the abstain options and the digest of the request shape."""
    questions = view_questions(types, view)
    state = {"item": view["item"]}
    entry: Dict[str, Any] = {
        "level": view["level"],
        "modality": "image",
        "inputs": list(view["inputs"]),
    }
    if "block_types" in view:
        entry["block_types"] = list(view["block_types"])
    entry.update(
        {
            "state": state,
            "questions": questions,
            "abstain": {qid: ABSTAIN for qid in questions},
            "digest": canonical_sha512({"state": state, "questions": questions}),
        }
    )
    return entry


def build(vocab: Path, source_commit: Optional[str] = None) -> Dict[str, Any]:
    """The list as a JSON-ready dict; raises ``SystemExit`` when the vocabulary and the map disagree."""
    scheme = load_scheme(vocab)
    if not scheme:
        raise SystemExit(f"{vocab}: no terms of scheme {SCHEME!r}")
    excluded = [t for t in scheme if (t.get("broader") or [None])[0] == DATA_ONLY_BROADER]
    if len(excluded) != EXPECTED_DATA_ONLY:
        raise SystemExit(
            f"{len(excluded)} data-only terms (broader {DATA_ONLY_BROADER}), expected {EXPECTED_DATA_ONLY}"
        )
    kept = [t for t in scheme if t not in excluded]
    unmapped = sorted(t["source_id"] for t in kept if t["source_id"] not in TYPE_MAP)
    stale = sorted(set(TYPE_MAP) - {t["source_id"] for t in kept})
    if unmapped or stale:
        raise SystemExit(
            f"the type map and the vocabulary disagree: unmapped {unmapped}, not in the vocabulary {stale}"
        )

    types = []
    for t in kept:
        group, option = TYPE_MAP[t["source_id"]]
        types.append(
            {
                "id": option,
                "group": group,
                "hes": t["source_id"],
                "uri": t["uri"],
                "cs": t["cs"],
                "en": t["en"],
            }
        )
    picture_types = view_options(types, PICTURE_GROUPS)

    def option(t: Mapping[str, Any]) -> Dict[str, str]:
        return {"uri": t["uri"], "cs": t["cs"], "en": t["en"], "group": t["group"]}

    return {
        "format": SET_FORMAT,
        "name": "document_type",
        "version": VERSION,
        "status": "draft",
        "generated_by": "tools/build_document_types.py",
        "aspect": "form",
        "sources": [
            {
                "name": SCHEME,
                "repository": "ufal/atrium-keyword-extract",
                "path": "data_samples/vocab/amcr_flat.json",
                "commit": source_commit or _source_commit(vocab),
                "sha512": sha512_file(vocab),
                "license": "CC0 (AMČR heslář, OAI-PMH)",
                "description": (
                    f"AMČR's heslář {SCHEME}: {len(kept)} of its {len(scheme)} terms; the data-only ones are "
                    "left out (excluded)"
                ),
            }
        ],
        "options": {
            "group": {gid: {"en": label} for gid, (label, _text) in GROUPS.items()},
            "image_type": {t["id"]: option(t) for t in types if t["id"] in picture_types},
            "document_type": {t["id"]: option(t) for t in types},
        },
        "views": {name: view_entry(types, view) for name, view in VIEWS.items()},
        "agreement": AGREEMENT,
        "excluded": [
            {
                "hes": t["source_id"],
                "cs": t["cs"],
                "en": t["en"],
                "reason": f"data only (broader {DATA_ONLY_BROADER})",
            }
            for t in excluded
        ],
        "picture_groups": list(PICTURE_GROUPS),
    }


def without_commit(content: Mapping[str, Any]) -> Dict[str, Any]:
    """The list with its sources' commits left out: what ``--check`` compares (the SHA-512 stays)."""
    out = json.loads(json.dumps(content))
    for source in out.get("sources") or []:
        source.pop("commit", None)
    return out


def render(content: Mapping[str, Any]) -> str:
    """The list as the committed file holds it: indented JSON, non-ASCII kept, one final newline."""
    return json.dumps(content, indent=2, ensure_ascii=False) + "\n"


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Generate decisions/document_type.v4.json (#8).")
    parser.add_argument(
        "--vocab", type=Path, default=DEFAULT_VOCAB, help="atrium-keyword-extract's amcr_flat.json"
    )
    parser.add_argument(
        "--source-commit", help="the vocabulary's commit, when --vocab is not in a git checkout"
    )
    parser.add_argument("--out", type=Path, default=OUTPUT)
    parser.add_argument(
        "--check", action="store_true", help="compare with --out instead of writing it"
    )
    args = parser.parse_args(argv)
    if not args.vocab.is_file():
        parser.error(f"{args.vocab} not found; pass --vocab")
    content = build(args.vocab, args.source_commit)
    if args.check:
        committed = json.loads(args.out.read_text(encoding="utf-8"))
        same = without_commit(committed) == without_commit(content)
        print(
            "up to date"
            if same
            else f"{args.out} differs from what {args.vocab} gives; regenerate it"
        )
        return 0 if same else 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render(content), encoding="utf-8")
    print(
        f"wrote {args.out}: {len(content['options']['document_type'])} types in "
        f"{len(content['options']['group'])} groups, {len(content['excluded'])} left out; "
        + ", ".join(f"{name} {view['digest'][:12]}" for name, view in content["views"].items())
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
