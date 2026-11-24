"""Inert historical records derived from the world: close status/versions, close reconciliations, the plan
version register, targets, budget submissions, budget transfers and variance commentary drafts.

These are data only. No workflow, approval or notification logic exists anywhere in this package.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from ..util import add_months, cents, month_end, months, period, pick, rint, rnd, sha256_text, stable_json
from ..world.finance import UPSTREAM


def close_checksum(lines: list[dict[str, Any]]) -> str:
    agg: dict[tuple[str, str, str, str], list[int]] = defaultdict(lambda: [0, 0])
    for x in lines:
        a = agg[(x["entity"], x["acct"], x["cc"] or "", x["pc"] or "")]
        a[0] += x["amt"]
        a[1] += x["usd"]
    return sha256_text(stable_json(sorted((k + tuple(v)) for k, v in agg.items())))


def build(w: Any, nat: Any) -> dict[str, Any]:
    p = w.p
    out: dict[str, Any] = {}
    by_per: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for x in w.led.lines:
        by_per[f"{x['year']:04d}-{x['month']:02d}"].append(x)
    close, recon = [], []
    for mo in months(p.history_start, p.as_of):
        if month_end(mo) + timedelta(days=6) >= p.as_of:
            continue
        per = period(mo)
        cd = month_end(mo) + timedelta(days=6)
        close.append({"period": per, "closed_at": f"{cd.isoformat()}T18:00:00Z", "accepted_at": f"{cd.isoformat()}T20:00:00Z",
                      "close_version": f"ACT-{per}", "checksum": close_checksum(by_per[per]), "line_count": len(by_per[per])})
        ts = f"{cd.isoformat()}T17:00:00Z"
        for e in w.m["entity"]:
            recon.append({"recon_id": f"REC-{per}-{e['erp']}-TB", "period": per, "bukrs": e["id"], "kind": "TB_VS_GL", "partner": None,
                          "difference_c": 0, "status": "reconciled", "explanation": "TB equals aggregated GL", "evidence_doc": f"DOC-CLOSE-{per}",
                          "changed_at": ts})
        ar: dict[tuple[str, str], int] = defaultdict(int)
        for x in by_per[per]:
            if x["acct"] == "110200" and x["partner"]:
                ar[(x["entity"], x["partner"])] += x["usd"]
            if x["acct"] == "200200" and x["partner"]:
                ar[(x["partner"], x["entity"])] += x["usd"]
        for (s_, b_), diff in sorted(ar.items()):
            if diff:
                recon.append({"recon_id": f"REC-{per}-{nat.bukrs[s_]}-{nat.bukrs[b_]}-IC", "period": per, "bukrs": s_, "kind": "IC_MATCH",
                              "partner": b_, "difference_c": diff, "status": "explained",
                              "explanation": "invoice in transit: receiver books in the following period", "evidence_doc": f"DOC-CLOSE-{per}",
                              "changed_at": ts})
        sus = sum(x["usd"] for x in by_per[per] if x["acct"] == "599990")
        if sus:
            recon.append({"recon_id": f"REC-{per}-1500-SUSP", "period": per, "bukrs": "NEG-006", "kind": "UNALLOCATED", "partner": None,
                          "difference_c": sus, "status": "open - adjustment proposed", "explanation": "IT licence true-up on clearing 599990",
                          "evidence_doc": "DOC-MADJ-2026-10", "changed_at": ts})
    out["close"], out["recon"] = close, recon
    # Version register.
    vers = []
    for y in range(p.history_start.year, 2027):
        vers.append({"version": f"BUD-{y}", "kind": "budget", "year": y, "status": "approved", "locked": True,
                     "approved_at": f"{y - 1}-11-28T10:00:00Z", "approver": "PER-CFO", "deck": f"BUD{y % 100}",
                     "description": f"Approved budget {y}", "changed_at": f"{y - 1}-11-28T10:00:00Z"})
    for le in w.le_meta:
        cut = date(int(le["cutover"][:4]), int(le["cutover"][5:]), 1)
        at = month_end(cut) + timedelta(days=12)
        locked = le["status"] != "working"
        vers.append({"version": le["version"], "kind": "latest_estimate", "year": 2026, "status": le["status"], "locked": locked,
                     "approved_at": f"{at.isoformat()}T10:00:00Z" if locked else None, "approver": "PER-CFO" if locked else None,
                     "deck": le["deck"], "cutover": le["cutover"], "description": f"Latest estimate (actuals to {le['cutover']}, forecast after)",
                     "changed_at": f"{min(at, p.as_of - timedelta(days=2)).isoformat()}T10:00:00Z"})
    vers.append({"version": "BUD-2027-WRK", "kind": "budget", "year": 2027, "status": "working", "locked": False, "approved_at": None,
                 "approver": None, "deck": "PD27-BASE", "description": "Budget 2027 (working draft)", "changed_at": "2026-11-10T18:00:00Z"})
    vers.append({"version": "TGT-2027", "kind": "target", "year": 2027, "status": "approved", "locked": True,
                 "approved_at": "2026-09-30T10:00:00Z", "approver": "PER-CFO", "deck": "PD27-BASE", "description": "Approved 2027 targets",
                 "changed_at": "2026-09-30T10:00:00Z"})
    if "STRAT-2028-2030-WRK" in w.plans:
        vers.append({"version": "STRAT-2028-2030-WRK", "kind": "strategic", "year": 2028, "status": "working", "locked": False,
                     "approved_at": None, "approver": None, "deck": "STRAT28", "description": "Strategic plan 2028-2030 (working, demo/load)",
                     "changed_at": "2026-11-01T09:00:00Z"})
    out["versions"] = vers
    # Targets 2027 (entity level, top-down).
    line_of = w.line_of
    ebitda_acc = {a["erp"] for a in w.m["account"] if a["ebitda"]}
    agg: dict[tuple[str, str], int] = defaultdict(int)
    for r in w.plans["BUD-2027-WRK"]:
        if r["acct"] in ebitda_acc:
            agg[(r["entity"], "EBITDA_USD")] -= r["usd"]
        if r["acct"] == "150200":
            agg[(r["entity"], "CAPEX_USD")] += r["usd"]
        if line_of[r["acct"]].startswith("OPEX") or line_of[r["acct"]] in ("STAFF", "GA"):
            agg[(r["entity"], "OPEX_USD")] += r["usd"]
    tg = []
    for (e, metric), v in sorted(agg.items()):
        k = 1.03 + 0.03 * rnd("tgt", e, metric) if metric == "EBITDA_USD" else 0.95
        tg.append({"version": "TGT-2027", "entity": e, "metric": metric, "value": round(v / 100 * k, -5), "unit": "USD",
                   "changed_at": "2026-09-30T10:00:00Z"})
    for fid, f in w.ops.fields.items():
        boe = sum(w.ops.plan_month(fid, mo)["net_oil"] + w.ops.plan_month(fid, mo)["net_gas"] / 6 for mo in months(date(2027, 1, 1), date(2027, 12, 1)))
        tg.append({"version": "TGT-2027", "entity": f["entity"], "metric": f"PRODUCTION_BOED_{f['prod_code']}", "value": round(boe / 365 * 1.01),
                   "unit": "BOE/D", "changed_at": "2026-09-30T10:00:00Z"})
    out["targets"] = tg
    # Budget submissions (history only).
    subs = []
    reasons = ["exceeds target envelope", "driver support missing for maintenance line", "headcount above the HR plan"]
    for c in w.m["cost_centre"]:
        d1 = date(2025, 10, 3 + rint(0, 10, "s26", c["id"]))
        subs.append({"submission_id": f"SUB-26-{c['erp']}-1", "version": "BUD-2026", "cc": c["id"], "seq": 1, "submitted_at": f"{d1}T09:00:00Z",
                     "status": "accepted", "reason": None, "owner_persona": "PER-BUD-OWN", "reviewer_persona": "PER-FPA-ANL",
                     "changed_at": f"{d1 + timedelta(days=6)}T09:00:00Z"})
        d2 = date(2026, 10, 5 + rint(0, 9, "s27", c["id"]))
        returned = rnd("ret", c["id"]) < 0.25
        subs.append({"submission_id": f"SUB-27-{c['erp']}-1", "version": "BUD-2027-WRK", "cc": c["id"], "seq": 1, "submitted_at": f"{d2}T09:00:00Z",
                     "status": "returned" if returned else ("accepted" if rnd("acc", c["id"]) < 0.6 else "in_review"),
                     "reason": pick(reasons, "rr", c["id"]) if returned else None, "owner_persona": "PER-BUD-OWN",
                     "reviewer_persona": "PER-FPA-ANL", "changed_at": f"{d2 + timedelta(days=3)}T15:00:00Z"})
        if returned:
            d3 = d2 + timedelta(days=8)
            subs.append({"submission_id": f"SUB-27-{c['erp']}-2", "version": "BUD-2027-WRK", "cc": c["id"], "seq": 2,
                         "submitted_at": f"{d3}T09:00:00Z", "status": "in_review", "reason": None, "owner_persona": "PER-BUD-OWN",
                         "reviewer_persona": "PER-FPA-MGR", "changed_at": f"{d3}T09:00:00Z"})
    out["submissions"] = subs
    # In-year budget transfers 2026 (approved history with the DoA approver; open candidates; rejections).
    doa = sorted([d for d in w.m["doa"] if d["action"] == "budget_transfer"], key=lambda d: d["max_usd"] or 1e18)
    trf = []
    ccs = defaultdict(list)
    for c in w.m["cost_centre"]:
        ccs[c["entity"]].append(c["id"])
    ents = [e for e in ccs if len(ccs[e]) >= 2]
    for i in range(1, 31):
        e = pick(ents, "trfe", i)
        a, b = pick(ccs[e], "trfa", i), pick(ccs[e], "trfb", i)
        if a == b:
            b = ccs[e][(ccs[e].index(a) + 1) % len(ccs[e])]
        usd = round(50_000 * (160 ** rnd("trfamt", i)), -3)
        rule = next(d for d in doa if d["max_usd"] is None or usd <= d["max_usd"])
        req = add_months(date(2026, 2, 1), int(rnd("trfm", i) * 9)).replace(day=1 + rint(0, 20, "trfd", i))
        st = "approved" if i <= 22 else ("candidate" if i <= 27 else "rejected")
        trf.append({"transfer_id": f"TRF-2026-{i:03d}", "version": "BUD-2026", "from_cc": a, "to_cc": b, "hkont": "530200" if i % 3 else "510300",
                    "amount_c": cents(usd), "status": st, "requested_at": f"{req}T09:00:00Z",
                    "decided_at": f"{req + timedelta(days=4)}T16:00:00Z" if st != "candidate" else None,
                    "approver_persona": rule["approver_persona"] if st == "approved" else None, "doa_rule": rule["id"],
                    "reason": "re-phasing between cost centres" if st != "rejected" else "insufficient available funds",
                    "changed_at": f"{req + timedelta(days=4 if st != 'candidate' else 0)}T16:00:00Z"})
    out["transfers"] = trf
    # Variance commentary (template-generated drafts + owner comments) for Oct 2026 upstream.
    comments = []
    act: dict[tuple[str, str], int] = defaultdict(int)
    bud: dict[tuple[str, str], int] = defaultdict(int)
    for x in w.oct_actual():
        ml = line_of[x["acct"]]
        if w.bridge_of.get(ml):
            act[(x["entity"], ml)] -= x["usd"]
    for x in w.oct_budget():
        ml = line_of[x["acct"]]
        if w.bridge_of.get(ml):
            bud[(x["entity"], ml)] -= x["usd"]
    n = 0
    for k in sorted(set(act) | set(bud)):
        var = act.get(k, 0) - bud.get(k, 0)
        base = abs(bud.get(k, 0)) or 1
        if abs(var) < 200_000_000 and abs(var) / base < 0.05:
            continue
        n += 1
        e, ml = k
        txt = (f"{ml} at {nat.bukrs[e]} is {'above' if var > 0 else 'below'} budget by USD {abs(var) / 1e8:.1f}m "
               f"({var / base:+.1%}) in 2026-10. Records: GL period 2026-10 company code {nat.bukrs[e]}; plan BUD-2026.")
        comments.append({"comment_id": f"VC-2026-10-{n:03d}-D", "gjahr": 2026, "monat": 10, "entity": e, "mgmt_line": ml, "kind": "draft",
                         "author_persona": "PER-FPA-ANL", "comment_text": txt, "source_refs": f"ERP:bseg 2026-10 {nat.bukrs[e]};ERP:plan_lines BUD-2026",
                         "generated_by": "template (non-AI)", "changed_at": "2026-11-07T09:00:00Z"})
        if n % 2:
            ref = "INC-2026-UAEB-01" if e == "NEG-003" else "monthly operating report"
            comments.append({"comment_id": f"VC-2026-10-{n:03d}-O", "gjahr": 2026, "monat": 10, "entity": e, "mgmt_line": ml, "kind": "owner",
                             "author_persona": "PER-BUD-OWN", "comment_text": f"Owner confirms the variance; see {ref}.",
                             "source_refs": ref, "generated_by": "owner entry (synthetic)", "changed_at": "2026-11-08T14:00:00Z"})
    out["comments"] = comments
    return out


__all__ = ["build", "UPSTREAM"]
