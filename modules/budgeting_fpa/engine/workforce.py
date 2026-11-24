"""Department-level FTE roll-forward (spec v2.0 D2.4; FIN-05), next to the entity-level workforce in statements.py.

``closing = opening + hires − exits + transfers_in − transfers_out`` and the next month opens at the previous close.
Pure and deterministic; counts only — costs are computed per entity by the statements engine (one calculation layer).
A missing month or a negative closing headcount is an error that names the department and the month.
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

MOVES = ("hires", "exits", "transfers_in", "transfers_out")


class WorkforceError(ValueError):
    pass


def rollforward(opening: Mapping[str, float], plan: Mapping[str, Mapping[str, Mapping[str, float]]],
                periods: Sequence[str]) -> dict[str, list[dict[str, Any]]]:
    """``opening``: department → FTE at the cutoff; ``plan``: department → period → moves. Returns department →
    [{period, opening_fte, hires, exits, transfers_in, transfers_out, closing_fte}] for every period."""
    out: dict[str, list[dict[str, Any]]] = {}
    for dept in sorted(set(opening) | set(plan)):
        cur = float(opening.get(dept, 0.0))
        rows = []
        for p in periods:
            mv = (plan.get(dept) or {}).get(p)
            if mv is None:
                raise WorkforceError(f"department {dept}: no workforce plan row for {p}")
            vals = {k: float(mv.get(k) or 0.0) for k in MOVES}
            if any(v < 0 for v in vals.values()):
                raise WorkforceError(f"department {dept} {p}: movements are non-negative counts")
            closing = cur + vals["hires"] - vals["exits"] + vals["transfers_in"] - vals["transfers_out"]
            if closing < -1e-9:
                raise WorkforceError(f"department {dept} {p}: closing FTE would be negative ({closing:.2f})")
            rows.append({"period": p, "opening_fte": round(cur, 4), **vals, "closing_fte": round(closing, 4)})
            cur = closing
        out[dept] = rows
    return out


def check(rows: Mapping[str, Sequence[Mapping[str, Any]]]) -> dict[str, Any]:
    """The roll-forward control: every month closes at opening + movements and the next opens at that close."""
    worst = 0.0
    where: list[str] = []
    for dept, rs in rows.items():
        prev = None
        for r in rs:
            calc = r["opening_fte"] + r["hires"] - r["exits"] + r["transfers_in"] - r["transfers_out"]
            d = abs(calc - r["closing_fte"]) + (abs(prev - r["opening_fte"]) if prev is not None else 0.0)
            if d > 1e-6:
                where.append(f"{dept} {r['period']}")
            worst = max(worst, d)
            prev = r["closing_fte"]
    return {"control_id": "fte_rollforward", "status": "PASS" if not where else "FAIL", "max_abs_diff": worst,
            "where": where[:10]}
