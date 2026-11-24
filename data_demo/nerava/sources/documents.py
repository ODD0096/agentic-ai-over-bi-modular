"""SRC-DOC content: fabricated but real files (Markdown) rendered from templates with seeded IDs, amounts and
dates, each linked to the source records it evidences."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from .. import settings
from ..util import month_end, months, period, sha256_text, stable_json
from .native import JV_NATIVE

TPL = Path(__file__).resolve().parents[1] / "templates" / "docs"


def _t(name: str, **kw: Any) -> str:
    return (TPL / f"{name}.md.tmpl").read_text(encoding="utf-8").format(**kw)


def _usd(c: int) -> str:
    return f"{c / 100:,.2f}"


def build_documents(w: Any, nat: Any, close: list[dict[str, Any]], recon: list[dict[str, Any]]) -> list[dict[str, Any]]:
    p = w.p
    docs: list[dict[str, Any]] = []
    n = [0]

    def add(doc_type: str, title: str, body: str, created: date, refs: list[tuple[str, str, str]], effective: date | None = None,
            status: str = "final", version: int = 1, doc_id: str | None = None, ts: str | None = None) -> dict[str, Any]:
        if doc_id is None:
            n[0] += 1
            doc_id = f"DOC-{created.year}-{n[0]:06d}"
        d = {"doc_id": doc_id, "version": version, "doc_type": doc_type, "title": title, "body": body, "created": created,
             "effective": effective or created, "status": status, "refs": refs,
             "changed_at": ts or f"{created.isoformat()}T12:00:00Z", "label": "SYNTHETIC DEMO"}
        docs.append(d)
        return d

    # Close memos (one per closed month).
    by_period = defaultdict(lambda: [0, set(), 0])
    for x in w.led.lines:
        k = f"{x['year']:04d}-{x['month']:02d}"
        by_period[k][0] += 1
        by_period[k][1].add((x["entity"], x["belnr"]))
        if x["usd"] > 0:
            by_period[k][2] += x["usd"]
    for c in close:
        per = c["period"]
        items = [r for r in recon if r["period"] == per]
        ri = "\n".join(f"- {r['recon_id']}: {r['kind']} {r['bukrs']}{'/' + r['partner'] if r['partner'] else ''} difference USD "
                       f"{_usd(r['difference_c'])} — {r['status']} ({r['explanation']})" for r in items) or "- none"
        exc = "- unallocated clearing account 599990 at company code 1500 (MJ-2026-10-0042) — proposal DOC-MADJ-2026-10" \
            if per == "2026-10" else "- none"
        lines, ndocs, deb = by_period[per][0], len(by_period[per][1]), by_period[per][2]
        add("close_memo", f"Close memo {per}", _t("close_memo", period=per, doc_id=f"DOC-CLOSE-{per}", version=1,
            persona="PER-FIN-CTRL", closed_at=c["closed_at"], accepted_at=c["accepted_at"], close_version=c["close_version"],
            docs=ndocs, lines=lines, debits_usd=_usd(deb), credits_usd=_usd(deb), checksum=c["checksum"], recon_items=ri,
            exceptions=exc, refs=f"SRC-ERP close_versions {c['close_version']}"),
            date.fromisoformat(c["accepted_at"][:10]), [("SRC-ERP", "close_version", c["close_version"]), ("SRC-ERP", "period", per)],
            doc_id=f"DOC-CLOSE-{per}")
    # AFE approvals.
    for a in w.capex.afes:
        if a["approved_on"] > p.as_of - timedelta(days=1):
            continue
        rule = "DOA-AFE-1" if a["baseline_usd"] <= 2e6 else ("DOA-AFE-2" if a["baseline_usd"] <= 25e6 else "DOA-AFE-3")
        appr = {"DOA-AFE-1": "PER-BU-HEAD", "DOA-AFE-2": "PER-CFO", "DOA-AFE-3": "BOARD"}[rule]
        note = ("Expensed intervention following incident INC-2026-UAEB-01; posted to account 510200 with the WBS."
                if a["expensed"] else "Capital AFE; spend is collected on the WBS in assets under construction.")
        add("afe_approval", f"AFE approval {a['native']}", _t("afe_approval", afe_no=a["native"], doc_id=f"DOC-AFE-{a['native']}",
            version=1, project=a["project"], title=a["title"], company=nat.ent[a["entity"]]["capex"], afe_type=a["type"],
            expense="expensed" if a["expensed"] else "capital", baseline=f"{a['baseline_usd']:,.2f}", approved_on=a["approved_on"],
            approver=appr, doa_rule=rule, wbs=a["wbs"], note=note),
            a["approved_on"], [("SRC-CAPEX", "afe", a["native"]), ("SRC-ERP", "wbs", a["wbs"])], doc_id=f"DOC-AFE-{a['native']}")
    # JV partner statements.
    for inv in w.jv.partner_invoices:
        y, mth = int(inv["period"][:4]), int(inv["period"][5:])
        if date(y, mth, 1) < p.history_start:
            continue
        jvm = next(j for j in w.m["jv"] if j["id"] == inv["jv"])
        wi_app = next(x["wi"] for x in w.jv.wi_published if x["jv"] == inv["jv"] and x["period"] == inv["period"])
        note = ""
        if inv["jv"] == "JV-QAT" and wi_app != 0.325 and inv["period"] >= "2026-07":
            note = "NEG records an open WI-mismatch dispute (DSP-QJV-2026-01): effective WI is 32.5% from 2026-07-01."
        if inv["jv"] == "JV-UAE" and inv["period"] == "2026-09":
            note = "Includes workover WO-U-0917 disputed by NEG (DSP-UJV-2026-02)."
        jid = f"DOC-JVS-{JV_NATIVE[inv['jv']]}-{inv['period']}"
        add("jv_statement", f"JV statement {JV_NATIVE[inv['jv']]} {inv['period']}", _t("jv_statement", jv=JV_NATIVE[inv["jv"]],
            period=inv["period"], doc_id=jid, operator=jvm["operator_name"], partner="Nerava (DEMO)", billed=_usd(inv["billed_c"]),
            called=_usd(inv["cash_call_applied_c"]), net=_usd(inv["net_due_c"]), wi_applied=wi_app, invoice=inv["invoice_no"], note=note),
            inv["invoice_date"], [("SRC-JV", "jib_invoice", inv["invoice_no"]), ("SRC-ERP", "xblnr", f"JIB-{jvm['operator']}-{inv['period'].replace('-', '')}")],
            doc_id=jid)
    # Shutdown / incident logs.
    for ev in w.ops.events:
        rows = []
        for d in (ev["start"] + timedelta(days=i) for i in range((ev["end"] - ev["start"]).days + 1)):
            r = w.ops.fd.get((ev["field"], d))
            if r:
                co, _ = w.ops.cap(ev["field"], d)
                rows.append(f"| {d} | {r['availability']} | {r['gross_oil_bbl']:,} | {int(round(co)):,} |")
        inc = ev["incident"] or ev["event_id"]
        refs = [("SRC-PROD", "event", ev["event_id"]), ("SRC-PROD", "field", nat.field_tag[ev["field"]])]
        if ev["incident"]:
            afe = w.capex.by_key("FX-INT-UAEB")
            refs += [("SRC-CAPEX", "afe", afe["native"]), ("SRC-PROC", "po_text", "INC-2026-UAEB-01")]
        add("shutdown_log", f"Field shutdown log {inc}", _t("shutdown_log", incident=inc, doc_id=f"DOC-INC-{inc}", field=nat.field_tag[ev["field"]],
            cause=ev["cause"], rows="\n".join(rows), deferred=f"{ev['deferred_gross_oil_bbl']:,}",
            refs=", ".join(f"{s}:{t}:{r}" for s, t, r in refs)), ev["end"] + timedelta(days=1), refs, doc_id=f"DOC-INC-{inc}")
    # Pricing approvals.
    for dk in w.mk.decks:
        if not dk["approved_at"]:
            continue
        rows = "\n".join(f"| {x['series']} | {x['period']} | {x['value']} | {x['unit']} |" for x in dk["points"] if x["series"] in
                         ("BRENT", "FX_EURUSD", "FX_GBPUSD", "OSP_ALPHA-BLEND", "GAS_CONTRACT_ADJ"))
        add("pricing_approval", f"Pricing approval {dk['deck_id']} v{dk['version']}", _t("pricing_approval", deck_id=dk["deck_id"],
            deck_version=dk["version"], doc_id=f"DOC-PRC-{dk['deck_id']}-v{dk['version']}", scenario=dk["scenario"], purpose=dk["purpose"], approved_at=dk["approved_at"],
            approver=dk["approved_by_persona"], effective_from=dk["effective_from"], as_of=dk["as_of"], rows=rows),
            date.fromisoformat(dk["approved_at"]), [("SRC-MKT", "deck", f"{dk['deck_id']}_v{dk['version']}")],
            doc_id=f"DOC-PRC-{dk['deck_id']}-v{dk['version']}")
    # Budget assumption registers (2026 approved; 2027 v1 and revised v2 in the incremental).
    def reg(title: str, deck: str, year: int, version: int, created: date, status: str, ts: str | None, extra: float) -> None:
        rows = [f"| Brent | {w.mk.deck_value(deck, 'BRENT', year)} | USD/bbl | SRC-MKT deck {deck} |",
                f"| EUR/USD planning rate | {w.mk.deck_value(deck, 'FX_EURUSD', year)} | USD/EUR | SRC-MKT deck {deck} |",
                f"| GBP/USD planning rate | {w.mk.deck_value(deck, 'FX_GBPUSD', year)} | USD/GBP | SRC-MKT deck {deck} |",
                f"| Cost escalation | {3.0 + extra:.1f} | % p.a. | plan input |", "| Planned uptime | 98.5 | % | SRC-PROD production plan |",
                "| Payroll fill rate | 96 | % | SRC-HR payroll plan |"]
        add("budget_assumptions", title, _t("budget_assumptions", title=title, doc_id=f"DOC-BAR-{year}", version=version, status=status,
            effective=date(year, 1, 1), rows="\n".join(rows), approver="PER-CFO" if status == "approved" else "PER-FPA-MGR (draft)"),
            created, [("SRC-MKT", "deck", deck), ("SRC-ERP", "plan_version", f"BUD-{year}" if year < 2027 else "BUD-2027-WRK")],
            doc_id=f"DOC-BAR-{year}", version=version, status=status, ts=ts)
    reg("Budget 2026 assumptions", "BUD26", 2026, 1, date(2025, 10, 22), "approved", None, 0.0)
    reg("Budget 2027 assumptions (working)", "PD27-BASE", 2027, 1, date(2026, 10, 20), "draft", None, 0.0)
    reg("Budget 2027 assumptions (working)", "PD27-BASE", 2027, 2, date(2026, 11, 12), "draft", "2026-11-12T15:00:00Z", 0.5)
    # Management variance note for fixture A.
    c = w.calibration["result"]
    afe = w.capex.by_key("FX-INT-UAEB")
    add("variance_note", "Management variance note Upstream EBITDA 2026-10", _t("variance_note", period="2026-10", doc_id="DOC-MVN-2026-10",
        version=1, persona="PER-FPA-ANL", status="draft for owner review", budget=f"{c['budget_ebitda'] / 1e6:.1f}",
        actual=f"{c['actual_ebitda'] / 1e6:.1f}", variance=f"{c['variance'] / 1e6:.1f}", price=f"{c['price'] / 1e6:+.1f}",
        volume=f"{c['volume'] / 1e6:+.1f}", lift=f"{c['lift_interv'] / 1e6:+.1f}", fx=f"{c['fx'] / 1e6:+.1f}", other=f"{c['other'] / 1e6:+.1f}",
        refs=f"ERP plan_version BUD-2026; ERP close_version ACT-2026-10; PROD event INC-2026-UAEB-01; CAPEX {afe['native']}; MKT mkt_2026-10"),
        date(2026, 11, 9), [("SRC-ERP", "plan_version", "BUD-2026"), ("SRC-ERP", "close_version", "ACT-2026-10"),
                            ("SRC-CAPEX", "afe", afe["native"]), ("SRC-PROD", "incident", "INC-2026-UAEB-01")], doc_id="DOC-MVN-2026-10")
    # Management adjustment proposal (inert) for the unallocated line.
    susp = [x for x in w.led.lines if x["acct"] == "599990"]
    if susp:
        s = susp[0]
        add("mgmt_adjustment", "Management adjustment proposal MJ-2026-10-0042", _t("mgmt_adjustment", ref="MJ-2026-10-0042",
            doc_id="DOC-MADJ-2026-10", period="2026-10", bukrs=nat.bukrs[s["entity"]], persona="PER-FIN-CTRL", status="proposed",
            amount=_usd(s["amt"]), belnr=s["belnr"], cc=nat.cc_erp["CC-NEG-006-IT"], doa="DOA-ADJ-1"),
            date(2026, 11, 5), [("SRC-ERP", "xblnr", "MJ-2026-10-0042"), ("SRC-ERP", "zuonr", "UNALLOC-IT-2610")], doc_id="DOC-MADJ-2026-10")
    # Finance data contract register.
    rows = "\n".join(f"| {sid} | {s['owner']} | {s['kind']} | {s['freshness_sla_hours']} | config/data_contracts/{sid}.yaml |"
                     for sid, s in settings.sources().items())
    add("data_contract", "Finance data contract register", _t("data_contract", doc_id="DOC-CONTRACTS", version=1, rows=rows),
        date(2026, 9, 30), [(sid, "contract", sid) for sid in settings.sources()], doc_id="DOC-CONTRACTS")
    for d in docs:
        d["sha256"] = sha256_text(d["body"])
    docs.sort(key=lambda d: (d["doc_id"], d["version"]))
    return docs


def doc_months(p: settings.Params) -> list[str]:
    return [period(mo) for mo in months(p.history_start, p.as_of) if month_end(mo) < p.as_of]


__all__ = ["build_documents", "stable_json"]
