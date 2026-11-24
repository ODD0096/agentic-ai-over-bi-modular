"""The label an answer shows is the stored verification's, never the caller's (ADR-15, the render path).

Whatever renders a figure answer (chat, evidence panel, OpenUI, a deck) asks :func:`labels` for the verification it
cites and shows exactly what comes back: the answer's state and each claim's status. :func:`check` is the gate for a
renderer that already has a label in hand: it raises :class:`~auto_ontology.harness.verify.LabelError` when the label
is stronger than the stored record allows (only ``verified`` may say verified). An unknown verification, or one made
for another user or tenant, has no label at all: the answer is shown as ``unverified``.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Callable

from auto_ontology.harness.contracts import ServerContext

UNVERIFIED = "unverified"

Fetcher = Callable[[ServerContext, str], dict | None]


def _default_fetch(ctx: ServerContext, verification_id: str) -> dict | None:
    from auto_ontology.harness.rag.store import fetch_verification  # noqa: PLC0415

    return fetch_verification(ctx, verification_id)


def labels(
    ctx: ServerContext, verification_id: str, *, fetch: Fetcher | None = None
) -> dict[str, Any]:
    """``{"state": ..., "claims": {claim_ref: status}, "found": bool}`` from the stored record."""
    row = (fetch or _default_fetch)(ctx, verification_id)
    if row is None:
        return {
            "verification_id": verification_id,
            "found": False,
            "state": UNVERIFIED,
            "claims": {},
        }
    return {
        "verification_id": verification_id,
        "found": True,
        "state": row["state"],
        "claims": {c["claim"]: c["status"] for c in row.get("claims") or []},
    }


def check(
    ctx: ServerContext,
    verification_id: str,
    label: str,
    *,
    claim_id: str | None = None,
    fetch: Fetcher | None = None,
) -> str:
    """Raise LabelError unless ``label`` is what the stored record allows; returns the allowed label."""
    from auto_ontology.harness.verify import LabelError, assert_label, claim_ref  # noqa: PLC0415

    got = labels(ctx, verification_id, fetch=fetch)
    if claim_id is None:
        state = got["state"]
    else:
        state = got["claims"].get(claim_ref(claim_id), UNVERIFIED)
    if not got["found"] and label != UNVERIFIED:
        raise LabelError(
            "no stored verification for this answer: it shows as unverified"
        )
    assert_label(SimpleNamespace(state=state), label)  # type: ignore[arg-type]
    return state
