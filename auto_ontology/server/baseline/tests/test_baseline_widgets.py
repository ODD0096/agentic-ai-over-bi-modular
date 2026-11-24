"""BASE-01…03 through the widget registry (Step 05 §10; BL-047, BL-069, BL-071): the widget reads the stored
package, never recomputes; access is re-checked on every read, also from the cache."""

from __future__ import annotations

import uuid

from auto_ontology.server.baseline import service as SV
from auto_ontology.server.widgets import execute, registry


def _eval(q, user, lid, cfg=None):
    t = q["tenant"]
    _st, rev = registry.readable(t, q[user], lid)
    return execute.evaluate(
        q["tenants"][t], q[user], lid, rev, cfg or {}, use_cache=True
    ).model_dump()


def test_not_ready_without_a_package_is_calm(bl):
    execute.invalidate()
    r = _eval(bl, "head", "BASE-01")
    assert r["data_status"] == "NOT_READY" and "No financial baseline" in r["reason"]


def test_bl069_bl047_same_package_hash_and_scope_on_every_read(bl):
    execute.invalidate()
    t = bl["tenant"]
    p = SV.prepare(
        t,
        bl["analyst"],
        {"project_id": bl["project"], "idempotency_key": f"k-{uuid.uuid4().hex}"},
    )
    k = _eval(bl, "head", "BASE-01")
    assert (
        k["data_status"] == "QUALIFIED"
        and k["data_product_versions"]["finance.baseline"]["content_hash"]
        == p["content_hash"]
    )
    pkg = SV.get(t, bl["head"], p["baseline_id"])
    ebitda = next(x for x in pkg["results"]["kpis"] if x["kpi"] == "ebitda")
    row = next(x for x in k["rows"] if x["label"] == "EBITDA")
    assert (
        row["value"] == ebitda["value"] and row["prev"] == ebitda["budget_ytd"]
    )  # no second calculation
    assert any(
        "full-year" in x for x in k["limitations"]
    )  # BL-071: no synthetic year-end figure
    py = _eval(bl, "head", "BASE-01", {"comparison": "prior_year"})
    assert (
        next(x for x in py["rows"] if x["label"] == "EBITDA")["prev"]
        == ebitda["prior_ytd"]
    )
    c = _eval(bl, "head", "BASE-02")
    assert c["data_status"] == "READY" and len(c["rows"]) == len(pkg["controls"])
    d = _eval(bl, "head", "BASE-03")
    assert d["rows"] and d["rows"][0]["finding"]
    # the entity-scoped reader is refused the group package, cached or not
    assert _eval(bl, "entity_user", "BASE-01")["data_status"] == "ACCESS_DENIED"
    assert _eval(bl, "bu_user", "BASE-01")["data_status"] == "ACCESS_DENIED"
