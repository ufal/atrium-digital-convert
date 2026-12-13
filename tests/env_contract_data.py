"""Repo-local declarations for tests/test_env_contract.py (atrium-project#60).

Never vendored, never in para-drift, never in docs/templates/ruff.toml's [format]
exclude — unlike test_env_contract.py itself, this file's SHAPE is per-repo by
design: what one repo deliberately withholds from its ledger is not the same set as
what another does. See the canonical test's module docstring for the full rationale.
"""

from __future__ import annotations

# Read by shipped code but deliberately absent from .env.example, each with a reason.
NOT_PUBLISHED: dict[str, str] = {
    "DOCLING_*": "read only by api_util/digital_docling.py, the command line's opt-in engines (the api image carries no "
    "Docling): DOCLING_ARTIFACTS_PATH (set by the Dockerfile's digital-docling stage), DOCLING_LAYOUT_MODEL and "
    "DOCLING_TABLE_MODE (`--engine docling`), and on the research branch DOCLING_VLM_MODEL, DOCLING_VLM_ENGINE, "
    "DOCLING_VLM_API_URL, DOCLING_VLM_API_MODEL, DOCLING_VLM_CONCURRENCY and DOCLING_VLM_TIMEOUT_S "
    "(`--engine docling-vlm`, tools/e2e_bench.py run; docs/configuration.md)",
    "DECISION_*": "defaults of the offline decision-model CLI (decision_client.py, vendored from page-classification; "
    "tools/decide_documents.py; #8): DECISION_MODEL_URL, DECISION_MODEL_NAME, DECISION_TIMEOUT_S. Not a service "
    "setting; the server's address stays out of the repository",
    "DESCRIBE_*": "read only by the research layers of /describe and --describe (api_util/describe_layers.py, "
    "research branch): DESCRIBE_EMBED_MODEL, the embeddings' encoder, and DESCRIBE_TOPIC_MODEL, a topic model "
    "tools/describe_corpus.py fitted. The api image carries no research stack (requirements_describe.txt)",
}

# In .env.example but read by no Python in this repo — each with a reason.
CONSUMED_ELSEWHERE: dict[str, str] = {
    "ATRIUM_VERSION": "read only by docker-compose.yaml to pick the image tag; no Python here reads it",
    "ATRIUM_UID": "read only by docker-compose.yaml (`user: ${ATRIUM_UID:-10001}:0`); no Python here reads it",
}

# service/README.md or .env.example cells whose value is prose rather than a literal
# the code-default resolver can compare against.
PROSE_DEFAULTS: dict[str, str] = {}
