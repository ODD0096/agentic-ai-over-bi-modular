"""Master data: entities, hierarchy, cost/profit centres, chart of accounts, suppliers, customers, wells.

Every master row carries the stable master ID plus the native code each source system uses for it, so
mapping tables can be emitted explicitly (``map_*``) and nothing is ever joined on a text label.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from .. import settings
from ..util import pick, rint, rnd

# Cost-centre functions per entity role. (code, name, cost-category weight bucket)
CC_TEMPLATES: dict[str, list[tuple[str, str]]] = {
    "NEG-001": [("EXEC", "Executive office"), ("BOARD", "Board & governance"), ("FIN", "Group finance")],
    "NEG-002": [("OPS", "Field operations"), ("MAINT", "Maintenance"), ("WELLS", "Well services"),
                ("HSE", "HSE"), ("ADMIN", "Site administration"), ("JVMGT", "Non-operated JV management")],
    "NEG-003": [("OPS", "Offshore operations"), ("MAINT", "Offshore maintenance"), ("WELLS", "Well services"),
                ("MARINE", "Marine & logistics"), ("HSE", "HSE"), ("ADMIN", "Site administration")],
    "NEG-004": [("PLANT", "Gas plant operations"), ("PIPE", "Pipelines"), ("ADMIN", "Administration")],
    "NEG-005": [("TRADE", "Trading desk"), ("ADMIN", "Administration")],
    "NEG-006": [("FIN", "Finance shared services"), ("IT", "IT"), ("HR", "Human resources"),
                ("PROC", "Procurement"), ("LEGAL", "Legal")],
    "NEG-007": [("EXPL", "Exploration & G&G"), ("ADMIN", "Administration")],
    "NEG-008": [("OPS", "Field operations"), ("MAINT", "Maintenance"), ("WELLS", "Well services"),
                ("HSE", "HSE"), ("ADMIN", "Site administration")],
    "NEG-009": [("PIPE", "Pipeline operations"), ("ADMIN", "Administration")],
    "NEG-010": [("JVMGT", "JV management"), ("ADMIN", "Administration")],
    "NEG-011": [("GASOPS", "Gas operations"), ("ADMIN", "Administration")],
    "NEG-012": [("TREAS", "Treasury planning")],
    "NEG-013": [("SERV", "Field services"), ("ADMIN", "Administration")],
    "NEG-014": [("PROJ", "Project delivery"), ("ADMIN", "Administration")],
    "NEG-015": [("REFOPS", "Refinery operations"), ("REFMAINT", "Refinery maintenance"), ("HSE", "HSE"),
                ("ADMIN", "Administration")],
    "NEG-016": [("SALES", "Product sales"), ("LOGIST", "Logistics"), ("ADMIN", "Administration")],
}

# ERP operating chart of accounts (one CoA "NEGC" for all company codes).
# (saknr, name, kind PL/BS, management line, group account)
ACCOUNTS: list[tuple[str, str, str, str]] = [
    ("100100", "Bank - operating", "BS", "BS_CASH"),
    ("110100", "Trade receivables", "BS", "BS_AR"),
    ("110200", "Intercompany receivables", "BS", "BS_IC_AR"),
    ("130100", "JV cash-call advances", "BS", "BS_JV_ADV"),
    ("150100", "PP&E - producing assets", "BS", "BS_PPE"),
    ("150200", "Assets under construction", "BS", "BS_AUC"),
    ("150900", "Accumulated DD&A", "BS", "BS_PPE"),
    ("200100", "Trade payables - operating", "BS", "BS_AP"),
    ("200110", "Trade payables - capital", "BS", "BS_AP_CAPEX"),
    ("200200", "Intercompany payables", "BS", "BS_IC_AP"),
    ("200300", "GR/IR clearing - operating", "BS", "BS_GRIR"),
    ("200310", "GR/IR clearing - capital", "BS", "BS_GRIR_CAPEX"),
    ("200400", "Accrued payroll and interest", "BS", "BS_ACCR"),
    ("210100", "Borrowings", "BS", "BS_DEBT"),
    ("300100", "Share capital", "BS", "BS_EQUITY"),
    ("300200", "Retained earnings", "BS", "BS_EQUITY"),
    ("400100", "Crude oil sales - third party", "PL", "REV_OIL"),
    ("400110", "Crude oil sales - intercompany", "PL", "REV_OIL"),
    ("400200", "Natural gas sales - third party", "PL", "REV_GAS"),
    ("400210", "Natural gas sales - intercompany", "PL", "REV_GAS"),
    ("400300", "Refined product sales - third party", "PL", "REV_PRODUCTS"),
    ("400310", "Refined product sales - intercompany", "PL", "REV_PRODUCTS"),
    ("400400", "Tariff and processing income - third party", "PL", "REV_TARIFF"),
    ("400410", "Tariff income - intercompany", "PL", "REV_TARIFF"),
    ("400500", "Services revenue - third party", "PL", "REV_SERVICES"),
    ("400510", "Services revenue - intercompany", "PL", "REV_SERVICES"),
    ("400600", "Marketing fee income - intercompany", "PL", "REV_OTHER"),
    ("400700", "Management fee income - intercompany", "PL", "REV_OTHER"),
    ("400800", "NGL sales - third party", "PL", "REV_NGL"),
    ("500100", "Crude purchases - third party", "PL", "COGS"),
    ("500110", "Crude purchases - intercompany", "PL", "COGS"),
    ("500200", "Product purchases - intercompany", "PL", "COGS"),
    ("500300", "Gas purchases - intercompany", "PL", "COGS"),
    ("510100", "Lifting cost - contractor services", "PL", "OPEX_LIFTING"),
    ("510110", "Lifting cost - chemicals and consumables", "PL", "OPEX_LIFTING"),
    ("510120", "Lifting cost - power and fuel", "PL", "OPEX_LIFTING"),
    ("510200", "Well intervention and workover", "PL", "OPEX_INTERVENTION"),
    ("510300", "Maintenance", "PL", "OPEX_MAINTENANCE"),
    ("510400", "JV operated costs (operator billing)", "PL", "OPEX_JV"),
    ("510500", "Transportation and terminal fees - third party", "PL", "OPEX_TRANSPORT"),
    ("510510", "Transportation tariffs - intercompany", "PL", "OPEX_TRANSPORT"),
    ("510600", "Marketing fee - intercompany", "PL", "OPEX_MARKETING"),
    ("510700", "Refinery operating cost", "PL", "OPEX_REFINING"),
    ("510800", "Processing and pipeline operating cost", "PL", "OPEX_MIDSTREAM"),
    ("510900", "Services cost of delivery", "PL", "OPEX_SERVICES"),
    ("520100", "Staff cost - salaries", "PL", "STAFF"),
    ("520110", "Staff cost - allowances and benefits", "PL", "STAFF"),
    ("530100", "G&A - IT and software", "PL", "GA"),
    ("530200", "G&A - professional fees", "PL", "GA"),
    ("530300", "G&A - insurance", "PL", "GA"),
    ("530400", "G&A - office and facilities", "PL", "GA"),
    ("530500", "Management fee - intercompany", "PL", "GA"),
    ("530600", "Incident response and environmental", "PL", "OTHER_OPEX"),
    ("540100", "Exploration expense", "PL", "EXPLORATION"),
    ("599990", "Unallocated cost - clearing", "PL", "UNALLOCATED"),
    ("600100", "Depreciation, depletion and amortisation", "PL", "DDA"),
    ("610100", "Interest expense", "PL", "FINANCE"),
    ("610200", "Dividend income - intercompany", "PL", "FINANCE"),
]

# Management P&L lines: sign +1 = income, -1 = cost (presentation sign); ebitda flag; bridge category.
MGMT_LINES: list[dict[str, Any]] = [
    {"id": "REV_OIL", "name": "Crude oil revenue", "sign": 1, "ebitda": True, "bridge": "REVENUE", "order": 10},
    {"id": "REV_GAS", "name": "Gas revenue", "sign": 1, "ebitda": True, "bridge": "REVENUE", "order": 11},
    {"id": "REV_NGL", "name": "NGL revenue", "sign": 1, "ebitda": True, "bridge": "OTHER", "order": 12},
    {"id": "REV_PRODUCTS", "name": "Refined product revenue", "sign": 1, "ebitda": True, "bridge": "OTHER", "order": 13},
    {"id": "REV_TARIFF", "name": "Tariff and processing revenue", "sign": 1, "ebitda": True, "bridge": "OTHER", "order": 14},
    {"id": "REV_SERVICES", "name": "Services revenue", "sign": 1, "ebitda": True, "bridge": "OTHER", "order": 15},
    {"id": "REV_OTHER", "name": "Other operating income", "sign": 1, "ebitda": True, "bridge": "OTHER", "order": 16},
    {"id": "COGS", "name": "Cost of purchased crude, gas and products", "sign": -1, "ebitda": True, "bridge": "OTHER", "order": 20},
    {"id": "OPEX_LIFTING", "name": "Lifting cost", "sign": -1, "ebitda": True, "bridge": "LIFT_INTERV", "order": 30},
    {"id": "OPEX_INTERVENTION", "name": "Well intervention", "sign": -1, "ebitda": True, "bridge": "LIFT_INTERV", "order": 31},
    {"id": "OPEX_MAINTENANCE", "name": "Maintenance", "sign": -1, "ebitda": True, "bridge": "LIFT_INTERV", "order": 32},
    {"id": "OPEX_JV", "name": "JV operated costs", "sign": -1, "ebitda": True, "bridge": "LIFT_INTERV", "order": 33},
    {"id": "OPEX_TRANSPORT", "name": "Transportation", "sign": -1, "ebitda": True, "bridge": "OTHER", "order": 34},
    {"id": "OPEX_MARKETING", "name": "Marketing fees", "sign": -1, "ebitda": True, "bridge": "OTHER", "order": 35},
    {"id": "OPEX_REFINING", "name": "Refining opex", "sign": -1, "ebitda": True, "bridge": "OTHER", "order": 36},
    {"id": "OPEX_MIDSTREAM", "name": "Midstream opex", "sign": -1, "ebitda": True, "bridge": "OTHER", "order": 37},
    {"id": "OPEX_SERVICES", "name": "Services delivery cost", "sign": -1, "ebitda": True, "bridge": "OTHER", "order": 38},
    {"id": "STAFF", "name": "Staff cost", "sign": -1, "ebitda": True, "bridge": "OTHER", "order": 40},
    {"id": "GA", "name": "General and administrative", "sign": -1, "ebitda": True, "bridge": "OTHER", "order": 41},
    {"id": "OTHER_OPEX", "name": "Incident and environmental", "sign": -1, "ebitda": True, "bridge": "OTHER", "order": 42},
    {"id": "EXPLORATION", "name": "Exploration expense", "sign": -1, "ebitda": True, "bridge": "OTHER", "order": 43},
    {"id": "UNALLOCATED", "name": "Unallocated (needs reclassification)", "sign": -1, "ebitda": True, "bridge": "OTHER", "order": 49},
    {"id": "DDA", "name": "DD&A", "sign": -1, "ebitda": False, "bridge": None, "order": 60},
    {"id": "FINANCE", "name": "Net finance cost", "sign": -1, "ebitda": False, "bridge": None, "order": 70},
]

SUPPLIER_CATS: list[tuple[str, str, int]] = [
    # (category, label, count)
    ("CONTRACTOR", "Oilfield contractor services", 18),
    ("CHEMICALS", "Production chemicals", 6),
    ("POWER", "Power and fuel", 4),
    ("MAINT", "Maintenance services", 10),
    ("WELLSVC", "Well services and workover", 8),
    ("VESSEL", "Marine vessels", 4),
    ("SUBSEA", "Subsea services", 4),
    ("TERMINAL", "Export terminal operator", 3),
    ("IT", "IT and software", 6),
    ("PROF", "Professional services", 8),
    ("INSUR", "Insurance", 3),
    ("FACIL", "Office and facilities", 6),
    ("SEISMIC", "Seismic and G&G", 4),
    ("DRILL", "Drilling contractor", 6),
    ("EPC", "EPC contractor", 8),
    ("REFCHEM", "Refinery catalysts and chemicals", 5),
    ("ENVIRO", "Incident response and environmental", 3),
    ("LOGIST", "Logistics", 5),
]
SUPPLIER_COUNTRY = {"VESSEL": "NL", "SUBSEA": "GB", "REFCHEM": "NL", "LOGIST": "NL"}
COUNTRY_CCY = {"AE": "AED", "OM": "OMR", "QA": "QAR", "GB": "GBP", "NL": "EUR"}


def build(p: settings.Params) -> dict[str, list[dict[str, Any]]]:
    cfg = settings.company()
    m: dict[str, list[dict[str, Any]]] = {}
    m["country"] = [dict(c) for c in cfg["countries"]]
    m["currency"] = [dict(c) for c in cfg["currencies"]]
    m["segment"] = [dict(s) for s in cfg["segments"]]
    m["business_unit"] = [dict(b) for b in cfg["business_units"]]
    m["entity"] = [dict(e) for e in cfg["entities"]]
    m["ownership"] = [dict(o, to=o.get("to")) for o in cfg["ownership"]]
    ent = {e["id"]: e for e in m["entity"]}

    # Hierarchy: GROUP -> segment -> region(country) -> entity (management view).
    hier = [{"node": "NEG", "parent": None, "level": "group", "name": "Nerava Energy Group"}]
    for s in m["segment"]:
        hier.append({"node": s["id"], "parent": "NEG", "level": "segment", "name": s["name"]})
    seen: set[str] = set()
    for e in m["entity"]:
        reg = f"{e['segment']}-{e['country']}"
        if reg not in seen:
            seen.add(reg)
            hier.append({"node": reg, "parent": e["segment"], "level": "region", "name": f"{e['country']} region"})
        hier.append({"node": e["id"], "parent": reg, "level": "entity", "name": e["name"]})
    m["hierarchy"] = hier

    # Cost centres with three native codes (ERP, HR, PROC).
    ccs = []
    for e in m["entity"]:
        for i, (fn, name) in enumerate(CC_TEMPLATES[e["id"]], start=1):
            ccs.append({"id": f"CC-{e['id']}-{fn}", "entity": e["id"], "fn": fn, "name": f"{e['name']} - {name}",
                        "erp": f"00{e['erp']}{i:02d}00", "hr": f"{e['hr']}-{fn}", "proc": f"{e['proc']}/{fn}",
                        "owner_persona": "PER-BUD-OWN"})
    m["cost_centre"] = ccs

    # Profit centres: one per producing field / facility, plus one general per entity.
    pcs = []
    for e in m["entity"]:
        pcs.append({"id": f"PC-{e['id']}-GEN", "entity": e["id"], "asset": None, "erp": f"P{e['erp']}00",
                    "name": f"{e['name']} - general"})
    for i, f in enumerate(cfg["fields"], start=1):
        pcs.append({"id": f"PC-{f['id']}", "entity": f["entity"], "asset": f["id"],
                    "erp": f"P{ent[f['entity']]['erp']}{i:02d}", "name": f"{f['name']} profit centre"})
    for i, f in enumerate(cfg["facilities"], start=1):
        pcs.append({"id": f"PC-{f['id']}", "entity": f["entity"], "asset": f["id"],
                    "erp": f"P{ent[f['entity']]['erp']}{50 + i:02d}", "name": f"{f['name']} profit centre"})
    m["profit_centre"] = pcs

    mgmt = {x["id"]: x for x in MGMT_LINES}
    m["mgmt_line"] = [dict(x) for x in MGMT_LINES]
    m["account"] = [{"id": f"NEG-GA-{a[0]}", "erp": a[0], "name": a[1], "kind": a[2], "mgmt_line": a[3],
                     "ebitda": bool(mgmt.get(a[3], {}).get("ebitda", False))} for a in ACCOUNTS]

    # Assets: fields + facilities; WI effective-dated per field.
    assets, interests = [], []
    for f in cfg["fields"]:
        assets.append({"id": f["id"], "name": f["name"], "kind": "field", "entity": f["entity"],
                       "operated": f["operated"], "operator": f["operator"], "prod_code": f["prod_code"],
                       "grade": f["grade"], "segment": "SEG-UP"})
        for w in f["wi"]:
            interests.append({"asset": f["id"], "holder": f["entity"], "share": w["share"],
                              "from": w["from"], "to": w.get("to")})
    for f in cfg["facilities"]:
        assets.append({"id": f["id"], "name": f["name"], "kind": f["kind"], "entity": f["entity"],
                       "operated": True, "operator": f["entity"], "prod_code": f["id"].replace("FAC-", ""),
                       "grade": None, "segment": ent[f["entity"]]["segment"]})
        interests.append({"asset": f["id"], "holder": f["entity"], "share": 1.0, "from": "2018-01-01", "to": None})
    m["asset"] = assets
    m["asset_interest"] = interests

    # Wells for operated fields (count scaled by profile, at least 2 per field).
    wells = []
    for f in cfg["fields"]:
        if not f["operated"]:
            continue
        n = max(2, round(f["wells"] * float(p.prof["well_scale"])))
        for i in range(1, n + 1):
            wells.append({"id": f"WEL-{f['prod_code']}-{i:03d}", "field": f["id"], "native": f"{f['prod_code'][:2]}-{f['prod_code'][2:]}-{i:03d}",
                          "weight": 0.5 + rnd("wellw", f["id"], i), "spud_year": 2008 + rint(0, 14, "spud", f["id"], i),
                          "meter": f"MTR-{f['prod_code']}-{i:03d}", "cum0": rint(400_000, 6_000_000, "cum0", f["id"], i)})
    m["well"] = wells

    m["product"] = [dict(x) for x in cfg["products"]]
    m["unit"] = [dict(x) for x in cfg["units"]]
    m["unit_conversion"] = [dict(x) for x in cfg["unit_conversions"]]

    # Suppliers with PROC and ERP native ids (different numbering schemes).
    sups = []
    n = 0
    for cat, label, count in SUPPLIER_CATS:
        for j in range(1, count + 1):
            n += 1
            country = SUPPLIER_COUNTRY.get(cat) or pick(["AE", "AE", "AE", "OM", "QA", "GB", "NL"], "supc", cat, j)
            sups.append({"id": f"NEG-SUP-{n:04d}", "name": f"{label} supplier {j:02d} (DEMO)", "category": cat,
                         "country": country, "ccy": COUNTRY_CCY[country], "proc": f"S-{10000 + n * 7}",
                         "erp": f"{400000 + n * 3:010d}"})
    for sid, name, country, ccy in [("NEG-SUP-OPR-Q", "Operator Q (DEMO) - JV operator billing", "QA", "USD"),
                                    ("NEG-SUP-OPR-U", "Operator U (DEMO) - JV operator billing", "AE", "USD"),
                                    ("NEG-SUP-CRD01", "Crude seller 01 (DEMO)", "GB", "USD"),
                                    ("NEG-SUP-CRD02", "Crude seller 02 (DEMO)", "NL", "USD"),
                                    ("NEG-SUP-CRD03", "Crude seller 03 (DEMO)", "AE", "USD")]:
        n += 1
        sups.append({"id": sid, "name": name, "category": "JVOP" if "OPR" in sid else "CRUDE", "country": country, "ccy": ccy,
                     "proc": f"S-{10000 + n * 7}", "erp": f"{400000 + n * 3:010d}"})
    m["supplier"] = sups

    # Customers: crude buyers, gas buyers, product customers, shippers, service clients, + IC entities.
    cus = []
    def add_c(cid: str, name: str, kind: str, country: str) -> None:
        k = len(cus) + 1
        cus.append({"id": cid, "name": name, "kind": kind, "country": country, "ic_entity": None,
                    "comm": f"C-{10000 + k * 11}", "erp": f"{100000 + k * 5:010d}"})
    for i in range(1, 9):
        add_c(f"NEG-CUS-CRD{i:02d}", f"Crude buyer {i:02d} (DEMO)", "crude", pick(["NL", "GB", "AE"], "cc", i))
    add_c("CUS-GAS-OM", "Gas offtaker OM (DEMO)", "gas", "OM")
    add_c("CUS-GAS-QA", "LNG feed buyer QA (DEMO)", "gas", "QA")
    add_c("CUS-GAS-AE", "Gas buyer AE (DEMO)", "gas", "AE")
    add_c("CUS-GAS-RES", "Residue gas buyer AE (DEMO)", "gas", "AE")
    add_c("CUS-NGL-01", "NGL buyer (DEMO)", "ngl", "AE")
    for i in range(1, 7):
        add_c(f"NEG-CUS-PRD{i:02d}", f"Product customer {i:02d} (DEMO)", "products", "NL")
    for i in range(1, 4):
        add_c(f"NEG-CUS-SHP{i:02d}", f"Pipeline shipper {i:02d} (DEMO)", "shipper", "OM")
    for i in range(1, 5):
        add_c(f"NEG-CUS-SVC{i:02d}", f"Services client {i:02d} (DEMO)", "services", "GB")
    add_c("CUS-QA-TOLL", "Gas tolling client QA (DEMO)", "services", "QA")
    for e in m["entity"]:
        cus.append({"id": f"IC-{e['id']}", "name": f"{e['name']} (intercompany)", "kind": "intercompany",
                    "country": e["country"], "ic_entity": e["id"], "comm": f"IC-{e['erp']}", "erp": f"IC{e['erp']}"})
    m["customer"] = cus

    jvs, partners = [], []
    for j in cfg["jv"]:
        jvs.append({k: j[k] for k in ("id", "name", "field", "operator", "operator_name", "neg_entity", "opex_usd_per_boe")})
        for pt in j["partners"]:
            for w in pt["wi"]:
                partners.append({"jv": j["id"], "partner": pt["id"], "name": pt["name"], "share": w["share"],
                                 "from": w["from"], "to": w.get("to")})
    m["jv"] = jvs
    m["jv_partner_interest"] = partners
    m["persona"] = [dict(x) for x in cfg["personas"]]
    m["doa"] = [dict(x) for x in cfg["doa"]]
    m["materiality"] = [dict(x) for x in cfg["materiality"]]
    return m


def wi_on(m: dict[str, list[dict[str, Any]]], asset: str, d: date) -> float:
    """The holder's working interest in an asset on a date (effective-dated, inclusive bounds)."""
    iso = d.isoformat()
    for r in m["asset_interest"]:
        if r["asset"] == asset and r["from"] <= iso and (r["to"] is None or iso <= r["to"]):
            return float(r["share"])
    raise KeyError(f"no WI for {asset} on {d}")
