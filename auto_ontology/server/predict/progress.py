"""Where one prediction stands on the five studio steps (Predictive Admin V3): the step ribbon follows the selected
prediction, not the whole workspace. Each step is done, current (the first one not done) or to do, with one line of what
the stored rows say. Read only: nothing here moves a prediction on."""

from __future__ import annotations

from typing import Any

from . import store

STEPS = ("discover", "configure", "experiments", "approvals", "widgets")
IN_FLOW = ("submitted", "validated", "approved", "deployed")


def _facts(tenant_id: str, spec_id: int) -> dict[str, Any] | None:
    spec = store.q(
        "SELECT id, name, status, created_at FROM pi_spec WHERE id=%s AND tenant_id=%s",
        (spec_id, tenant_id),
        one=True,
    )
    if not spec:
        return None
    exps = store.q(
        "SELECT status FROM pi_experiment WHERE spec_id=%s AND tenant_id=%s",
        (spec_id, tenant_id),
    )
    versions = store.q(
        "SELECT status FROM pi_model_version WHERE spec_id=%s AND tenant_id=%s AND NOT is_baseline",
        (spec_id, tenant_id),
    )
    deployed = store.q(
        "SELECT 1 FROM pi_deployment WHERE spec_id=%s AND tenant_id=%s AND status='active' LIMIT 1",
        (spec_id, tenant_id),
        one=True,
    )
    try:
        widgets = store.q(
            "SELECT count(*) AS n FROM pi_widget WHERE spec_id=%s AND tenant_id=%s AND status='published'",
            (spec_id, tenant_id),
            one=True,
        )["n"]
    except Exception:  # noqa: BLE001 — the widget table is created on first use
        widgets = 0
    return {
        "spec": spec,
        "experiments": [e["status"] for e in exps],
        "versions": [v["status"] for v in versions],
        "deployed": bool(deployed),
        "widgets": int(widgets),
    }


def steps(f: dict[str, Any]) -> list[dict[str, Any]]:
    """The five steps from the facts of one prediction: done flags, then the first step not done is current."""
    spec, exps, vers = f["spec"], f["experiments"], f["versions"]
    done_exps = sum(1 for s in exps if s == "done")
    in_flow = [s for s in vers if s in IN_FLOW]
    rows = [
        ("discover", True, "Configured from the ontology scan."),
        (
            "configure",
            spec["status"] == "approved",
            "Specification approved."
            if spec["status"] == "approved"
            else "The specification waits for an administrator's approval.",
        ),
        (
            "experiments",
            bool(in_flow),
            f"{len(in_flow)} version(s) submitted."
            if in_flow
            else (
                f"{done_exps} experiment(s) run; no version submitted yet."
                if done_exps
                else "No experiment run yet."
            ),
        ),
        (
            "approvals",
            f["deployed"],
            "A version is authorised and in production."
            if f["deployed"]
            else (
                f"{len(in_flow)} version(s) in the approval flow."
                if in_flow
                else "Nothing in the approval flow yet."
            ),
        ),
        (
            "widgets",
            f["widgets"] > 0,
            f"Published as {f['widgets']} widget(s)."
            if f["widgets"]
            else (
                "Ready to publish."
                if f["deployed"]
                else "Publishing needs a version in production."
            ),
        ),
    ]
    out, current = [], None
    for tab, done, detail in rows:
        state = "done" if done else ("current" if current is None else "todo")
        if state == "current":
            current = tab
        out.append({"tab": tab, "state": state, "detail": detail})
    return out


def of(tenant_id: str, spec_id: int) -> dict[str, Any]:
    f = _facts(tenant_id, spec_id)
    if not f:
        raise LookupError("No such prediction in your organisation.")
    return {"spec_id": spec_id, "name": f["spec"]["name"], "steps": steps(f)}
