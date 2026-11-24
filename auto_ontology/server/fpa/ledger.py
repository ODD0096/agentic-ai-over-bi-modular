"""Whether an organisation's Budgeting & FP&A has its ledger part (owner, 20 Nov 2026: the FP&A cockpit merged into
Budgeting & FP&A as one package with two contract parts).

The ledger part (data/contract.yaml: general ledger, balance sheet, purchasing chain, positions) feeds the planning
engine, the /api/fpa screens, the W01–W07 workspaces and their data-scope guards, and the FP&A Home widgets. An
organisation whose binding provides only the cockpit part (e.g. Corvane, which has no balance sheet) uses the module's
cockpit dashboards, scenario planner and forecasts, and none of the ledger features: they would read data it does not
have.
"""

from __future__ import annotations

MODULE = "budgeting_fpa"
PART = "ledger"


def on(tenant_id: str) -> bool:
    """The organisation binds Budgeting & FP&A's ledger part (switched on or not: see ``tenant.has_module``)."""
    try:
        from modules._platform import registry  # noqa: PLC0415

        mod = registry.get(MODULE)
        return bool(mod and mod.binds(tenant_id, PART))
    except Exception:  # noqa: BLE001 — without the module registry nothing of the ledger part runs
        return False


def parts(tenant_id: str, module_ids: tuple[str, ...] | list[str]) -> dict[str, list[str]]:
    """The contract parts the organisation's binding provides, per module it uses (for the browser)."""
    out: dict[str, list[str]] = {}
    try:
        from modules._platform import registry  # noqa: PLC0415

        for mid in module_ids:
            mod = registry.get(mid)
            if mod and mod.binding(tenant_id):
                out[mid] = mod.parts_of(tenant_id)
    except Exception:  # noqa: BLE001
        pass
    return out


def offered(tenant_id: str, module_ids: tuple[str, ...] | list[str]) -> tuple[str, ...]:
    """The modules whose ledger-based content (process templates, widgets) the organisation is offered: Budgeting &
    FP&A only with its ledger part."""
    return tuple(m for m in module_ids if m != MODULE or on(tenant_id))
