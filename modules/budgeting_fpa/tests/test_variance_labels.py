"""A variance case reads as a person reads it (audit V1, V2): the line, month and state as labels, never keys."""

from __future__ import annotations

from auto_ontology.server.fpa import variance


def test_variance_labels() -> None:
    assert variance.line_name("cogs") == "COGS"
    assert variance.line_name("other_opex") == "Other opex"
    assert variance.month_name("2026-10") == "Oct 2026"
    assert variance.state_name("open") == "Open"
