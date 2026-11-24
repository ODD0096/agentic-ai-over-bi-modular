"""The legacy Budgeting & FP&A experience switch (owner decision, 12 Nov 2026; docs/migration/FPA_LEGACY_DEPRECATION.md).

The old FP&A *presentation* — its four provider dashboards and their tiles, the FP&A "All dashboards" overview, the
Home blocks, the workspace wizard and panel, the inline workbench, Admin → FP&A settings and the tile-explaining
agents — is deprecated and switched off. What stays, untouched: the engines (``modules/budgeting_fpa/engine``), the
data contract and bindings, the W01–W07 process templates and their running instances, the ``fpa_*`` plan store, the
``/api/fpa`` service routes (the new Planning & Performance experience calls them), permissions and the audit ledger.

Off by default. ``FF_LEGACY_FPA_UI=1`` brings the old screens back unchanged (the rollback path, gate L-11).
"""

from __future__ import annotations

import os

FLAG = "FF_LEGACY_FPA_UI"
MODULE = "budgeting_fpa"
# agents whose only job was the old presentation (the tile ✦ Analyse of FP&A dashboards, the peer page)
LEGACY_AGENTS = ("finance_review", "peer_analyst")


def ui_enabled() -> bool:
    """Whether the old Budgeting & FP&A screens are shown (default: no)."""
    return os.environ.get(FLAG, "0").strip().lower() in ("1", "true", "on", "yes")


def state() -> dict[str, object]:
    """What the browser and Admin are told about the switch."""
    on = ui_enabled()
    return {
        "legacy_fpa_ui": on,
        "status": "ACTIVE_LEGACY" if on else "DEPRECATED_OFF",
        "flag": FLAG,
        "kept": ["engines", "data contract", "W01–W07 templates and instances", "fpa_* plan store", "/api/fpa services",
                 "audit ledger"],
    }
