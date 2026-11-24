"""Native code dictionaries per source system and the MDM mapping rows (native -> master).

Each source keys the same business object differently. The MDM mapping store (runtime ``mdm/*.csv``) is the
only bridge; the canonical layer never joins on names or labels.
"""

from __future__ import annotations

from typing import Any

PRODUCT_NATIVE = {
    # master: (ERP matnr, COMM code, PROD historian stream)
    "PRD-CRUDE": ("M-100001", "CRD", "OIL"), "PRD-GAS": ("M-100002", "GAS", "GAS"), "PRD-NGL": ("M-100003", "NGL", "NGL"),
    "PRD-GASOLINE": ("M-200001", "MOGAS", None), "PRD-DIESEL": ("M-200002", "GASOIL", None), "PRD-JET": ("M-200003", "JET", None),
    "PRD-FUELOIL": ("M-200004", "FO", None), "PRD-NAPHTHA": ("M-200005", "NAP", None),
}
JV_NATIVE = {"JV-QAT": "QJV-ALPHA", "JV-UAE": "UJV-BRAVO"}
JV_PARTNER_NATIVE = {"NEG-010": "PTR-NERAVA-Q", "NEG-002": "PTR-NERAVA-U", "JVP-Q1": "PTR-Q1", "JVP-Q2": "PTR-Q2",
                     "JVP-U1": "PTR-U1", "JVP-U2": "PTR-U2"}
UNIT_NATIVE = {"BBL": "BBL", "MSCF": "MCF", "MMBTU": "MBT"}  # ERP unit codes differ for gas/energy
SERIES = {"BRENT": "BRT_DTD", "GAS_INDEX": "GAS_REG_IDX", "FX_EURUSD": "FX_EURUSD", "FX_GBPUSD": "FX_GBPUSD",
          "FX_AEDUSD": "FX_AEDUSD", "FX_OMRUSD": "FX_OMRUSD", "FX_QARUSD": "FX_QARUSD"}
JV_CAPITAL_WBS = {"NEG-WBS-JV-UAE-CAP": "W-JV-UAE-CAP"}


class Native:
    def __init__(self, m: dict[str, list[dict[str, Any]]], capex: Any):
        self.ent = {e["id"]: e for e in m["entity"]}
        self.bukrs = {e["id"]: e["erp"] for e in m["entity"]}
        self.cc_erp = {c["id"]: c["erp"] for c in m["cost_centre"]}
        self.cc_hr = {c["id"]: c["hr"] for c in m["cost_centre"]}
        self.cc_proc = {c["id"]: c["proc"] for c in m["cost_centre"]}
        self.pc_erp = {p["id"]: p["erp"] for p in m["profit_centre"]}
        self.sup_proc = {s["id"]: s["proc"] for s in m["supplier"]}
        self.sup_erp = {s["id"]: s["erp"] for s in m["supplier"]}
        for e in m["entity"]:
            self.sup_erp[f"IC-{e['id']}"] = f"IC{e['erp']}"
        self.cus_comm = {c["id"]: c["comm"] for c in m["customer"]}
        self.cus_erp = {c["id"]: c["erp"] for c in m["customer"]}
        self.comm_seller = {e["id"]: f"CO-{e['erp']}" for e in m["entity"]}
        self.field_tag = {a["id"]: a["prod_code"] for a in m["asset"]}
        self.well_tag = {w["id"]: w["native"] for w in m["well"]}
        self.afe = {a["id"]: a["native"] for a in capex.afes}
        self.wbs = {a["wbs_master"]: a["wbs"] for a in capex.afes}
        self.wbs.update(JV_CAPITAL_WBS)
        self.m = m
        self.capex = capex

    def mdm_rows(self) -> dict[str, list[dict[str, str]]]:
        """Explicit mapping rows: (source_id, native_code) -> master_id, one CSV per object type."""
        m = self.m
        rows: dict[str, list[dict[str, str]]] = {k: [] for k in (
            "entity", "cost_centre", "profit_centre", "account", "supplier", "customer", "product", "asset", "well",
            "afe", "wbs", "jv", "jv_partner", "unit", "series")}
        def add(kind: str, src: str, native: str | None, master: str) -> None:
            if native is not None:
                rows[kind].append({"source_id": src, "native_code": str(native), "master_id": master})
        for e in m["entity"]:
            add("entity", "SRC-ERP", e["erp"], e["id"])
            add("entity", "SRC-HR", e["hr"], e["id"])
            add("entity", "SRC-PROC", e["proc"], e["id"])
            add("entity", "SRC-CAPEX", e["capex"], e["id"])
            add("entity", "SRC-COMM", self.comm_seller[e["id"]], e["id"])
            add("entity", "SRC-JV", JV_PARTNER_NATIVE.get(e["id"]), e["id"])
            add("entity", "SRC-DOC", e["id"], e["id"])
        for c in m["cost_centre"]:
            add("cost_centre", "SRC-ERP", c["erp"], c["id"])
            add("cost_centre", "SRC-HR", c["hr"], c["id"])
            add("cost_centre", "SRC-PROC", c["proc"], c["id"])
        for pc in m["profit_centre"]:
            add("profit_centre", "SRC-ERP", pc["erp"], pc["id"])
        for a in m["account"]:
            add("account", "SRC-ERP", a["erp"], a["id"])
            add("account", "SRC-PROC", a["erp"], a["id"])
        for s in m["supplier"]:
            add("supplier", "SRC-PROC", s["proc"], s["id"])
            add("supplier", "SRC-ERP", s["erp"], s["id"])
        for e in m["entity"]:
            add("supplier", "SRC-ERP", f"IC{e['erp']}", f"IC-{e['id']}")
        for c in m["customer"]:
            add("customer", "SRC-COMM", c["comm"], c["id"])
            add("customer", "SRC-ERP", c["erp"], c["id"])
        for pid, (erp, comm, prod) in PRODUCT_NATIVE.items():
            add("product", "SRC-ERP", erp, pid)
            add("product", "SRC-COMM", comm, pid)
            add("product", "SRC-PROD", prod, pid)
        for a in m["asset"]:
            add("asset", "SRC-PROD", a["prod_code"], a["id"])
            add("asset", "SRC-CAPEX", a["prod_code"], a["id"])
            add("asset", "SRC-COMM", f"TERM-{a['prod_code']}" if a["kind"] == "field" else a["prod_code"], a["id"])
        add("asset", "SRC-COMM", "NL1", "FAC-REF-NL")
        for j, n in JV_NATIVE.items():
            add("jv", "SRC-JV", n, j)
            fld = next(x["field"] for x in m["jv"] if x["id"] == j)
            add("asset", "SRC-JV", n, fld)
        for k, n in JV_PARTNER_NATIVE.items():
            add("jv_partner", "SRC-JV", n, k)
        for w in m["well"]:
            add("well", "SRC-PROD", w["native"], w["id"])
            add("well", "SRC-PROD", w["meter"], w["id"])
        for a in self.capex.afes:
            add("afe", "SRC-CAPEX", a["native"], a["id"])
            add("afe", "SRC-PROC", a["native"], a["id"])
            add("afe", "SRC-DOC", a["native"], a["id"])
            add("wbs", "SRC-CAPEX", a["wbs"], a["wbs_master"])
            add("wbs", "SRC-ERP", a["wbs"], a["wbs_master"])
            add("wbs", "SRC-PROC", a["wbs"], a["wbs_master"])
        for mst, nat in JV_CAPITAL_WBS.items():
            add("wbs", "SRC-ERP", nat, mst)
        for u in m["unit"]:
            add("unit", "SRC-ERP", UNIT_NATIVE.get(u["id"], u["id"]), u["id"])
            for src in ("SRC-COMM", "SRC-PROD", "SRC-JV", "SRC-HR"):
                add("unit", src, u["id"], u["id"])
        for k, n in SERIES.items():
            add("series", "SRC-MKT", n, k)
        return rows
