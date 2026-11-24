"""The embedder the document index uses: the app's own (``utils.embedding.embed_texts``), passage vs query kept.

``embed`` is a module attribute so tests can swap in a deterministic embedder; production never changes it.
"""

from __future__ import annotations

from typing import Literal

Kind = Literal["passage", "query"]

# Spec 2.1: a search embeds its question within the knowledge.search timeout (45 s), retry included, so a slow or dead
# embedder ends as a failed search the chat can name, not as a capability timeout. Ingestion keeps the long budget.
QUERY_TIMEOUT_S = 15.0
QUERY_RETRIES = 1
PASSAGE_TIMEOUT_S = 60.0
PASSAGE_RETRIES = 1


def query_budget_s() -> float:
    """The longest a query embedding can take, retries included."""
    return QUERY_TIMEOUT_S * (1 + QUERY_RETRIES)


def _app_embed(texts: list[str], kind: Kind) -> list[list[float]]:
    from auto_ontology.utils.embedding import embed_texts, get_embed_params  # noqa: PLC0415

    if kind == "query":
        timeout, retries = QUERY_TIMEOUT_S, QUERY_RETRIES
    else:
        timeout, retries = PASSAGE_TIMEOUT_S, PASSAGE_RETRIES
    vectors = embed_texts(texts, get_embed_params(), kind, timeout=timeout, retries=retries)
    if any(v is None for v in vectors):
        raise ValueError("a text could not be embedded (blank)")
    return [list(map(float, v)) for v in vectors]  # type: ignore[arg-type]


def _app_model_name() -> str:
    from auto_ontology.utils.embedding import get_embed_params  # noqa: PLC0415

    return get_embed_params().model_name


embed = _app_embed
model_name = _app_model_name


def to_halfvec(vector: list[float]) -> str:
    return "[" + ",".join(f"{x:.6g}" for x in vector) + "]"
