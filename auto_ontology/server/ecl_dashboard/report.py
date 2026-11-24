"""PowerPoint report: what the deck shows for the current filters, in the reader's language.

The content endpoint returns everything the slides need and nothing the deck has to invent:
  - the figures, from the same queries the dashboard runs (data.py), formatted the way the AI Insights
    write them (insights._m / _pct), so a slide, the narrative and the dashboard read alike;
  - the narrative (executive summary, one takeaway per section, recommendations), written by the model
    to the reader's report skill from the dashboard's own AI Insights and their evidence, and checked:
    every number it writes must appear in that evidence (up to three attempts, like the insights);
  - sources and method: tables, columns, month-end snapshots and how each figure is calculated.
The narrative is stored per data version, scope, language, skill and the tile insights it was based on,
so the same report is not written twice. The deck itself is built in the frontend (pptxgenjs).
"""

from __future__ import annotations

import hashlib
import inspect
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from auto_ontology.utils.llm_invoke import get_llm_client, invoke_with_structured_output

from . import data, i18n, insights, personal, store

router = APIRouter()
USER_HEADER = "x-auto-ontology-user-id"
def BANK() -> str:  # noqa: N802 (was a constant)
    from auto_ontology.server import tenancy  # noqa: PLC0415

    return tenancy.org_name("credit_risk")
SECTIONS = ("stages", "countries", "products", "sectors", "trend")
TILE_OF = {"stages": "stages", "countries": "countries", "products": "products", "sectors": "sectors", "trend": "overview"}
DEFAULT_CHART = {"stages": "doughnut", "countries": "bar", "products": "bar", "sectors": "doughnut"}
AR_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]

# Every word the deck shows, in English; in Arabic mode each goes through the stored dictionary (i18n.translate).
LABELS: dict[str, str] = {
    "report_title": "ECL report",
    "executive_summary": "Executive summary",
    "stages": "ECL by IFRS 9 stage",
    "countries": "ECL by country",
    "products": "High-risk products",
    "sectors": "ECL by sector",
    "trend": "ECL over time",
    "recommendations": "Recommendations",
    "sources_method": "Sources and method",
    "source": "Source",
    "as_of": "As of",
    "compared_with": "Compared with",
    "owner": "Owner",
    "why": "Why",
    "prepared_by": "Prepared by ECL Narrator",
    "figures_usd": "Amounts in USD",
    "usd_m": "USD millions",
    "actual_ecl": "Actual ECL",
    "baseline": "Baseline at the first month's coverage",
    "ecl_now": "ECL now",
    "ecl_base": "ECL at the start",
    "stage2_accounts": "Stage 2 accounts",
    "stage3_accounts": "Stage 3 accounts",
    "accounts": "Accounts",
    "outstanding": "Outstanding",
    "ecl": "ECL",
    "ecl_change": "ECL change",
    "share": "Share of ECL",
    "stage": "Stage",
    "country": "Country",
    "product": "Product",
    "sector": "Sector",
    "table": "Table",
    "columns": "Columns",
    "used_for": "Used for",
    "figure": "Figure",
    "how": "How it is calculated",
    "snapshots": "Month-end snapshots",
    "database": "Database",
    "model": "Narrative written by",
    "skill": "Report skill",
    "skill_custom": "Your own report skill",
    "skill_default": "The default report skill",
    "grounded": "Every figure in the narrative was found in the data.",
    "not_grounded": "Figures in the narrative not found in the data",
    "evidence": "Evidence",
    "calculation": "Calculation",
    "scope": "Scope",
    "period": "Period",
    "period_mom": "Month on month",
    "period_3m": "Last three months",
    "period_qtd": "Quarter to date",
    "period_ytd": "Year to date",
    "all_regions": "All regions",
    "all_products": "All products",
    "vs": "vs",
    "pref_bar": "Bar charts chosen based on your preference.",
    "pref_donut": "Doughnut chart chosen based on your preference.",
    "pref_table": "Tables instead of charts, based on your preference.",
    "fallback": "The narrative is taken from the dashboard's AI Insights (the report writer was not reachable).",
    "Other": "Other",
    "Stage 1": "Stage 1",
    "Stage 2": "Stage 2",
    "Stage 3": "Stage 3",
    "kpi_ecl": "ECL",
    "kpi_outstanding": "Outstanding",
    "kpi_coverage": "Coverage",
    "kpi_stage2": "Stage 2 share",
    "kpi_stage3": "Stage 3 share",
    "kpi_to_s2": "Moved into stage 2 or 3",
    "kpi_to_s3": "Moved into stage 3",
    "kpi_cure": "Cure rate",
}

SOURCES = [
    ("ecl_snapshot", "snapshot_date, outstanding_balance, exposure_at_default, ifrs9_stage, pd_12m, ecl_amount",
     "Month-end balances, IFRS 9 stages and ECL per account"),
    ("account", "account_id, customer_id, product_id", "Links each account to its borrower and product"),
    ("customer", "customer_name, sector, region_id", "Borrower names and sectors"),
    ("product", "product_name, segment", "Product names"),
    ("region", "region_name, country_name", "Regions and countries"),
]

METHOD = [
    ("ECL", "Sum of ecl_amount at the as-of month-end; per account ECL = EAD × PD × LGD"),
    ("ECL change", "ECL at the as-of month-end minus ECL at the start of the period"),
    ("Coverage", "ECL ÷ outstanding"),
    ("Stage 2 share", "Stage 2 outstanding ÷ total outstanding (stage 3 alike)"),
    ("Moved into stage 2 or 3", "Accounts in stage 1 at the start that are in stage 2 or 3 now"),
    ("Cure rate", "Accounts in stage 2 at the start that are in stage 1 now ÷ accounts in stage 2 at the start"),
    ("Share of ECL", "Country or sector ECL ÷ total ECL; the five largest sectors, the rest as Other"),
    ("Baseline", "Outstanding × the coverage of the first month-end"),
]


# ---------------------------------------------------------------- formatting

_m, _pct = insights._m, insights._pct


def _signed(v: float | None, fmt=_m) -> str:
    if v is None:
        return "n/a"
    if abs(v) < 5e3:  # rounds to $0.00M: no sign
        return fmt(0.0)
    return ("+" if v > 0 else "") + fmt(v)


def _pp(v: float) -> str:
    if round(v * 100, 1) == 0:
        return "0.0 pp"
    return f"{'+' if v > 0 else ''}{v * 100:.1f} pp"


def _date(d: date | str, lang: str, day: bool = True) -> str:
    d = date.fromisoformat(d) if isinstance(d, str) else d
    if lang == "ar":
        return f"{d.day} {AR_MONTHS[d.month - 1]} {d.year}" if day else f"{AR_MONTHS[d.month - 1]} {d.year}"
    return d.strftime("%-d %b %Y") if day else d.strftime("%b %Y")


def _mn(v: float | None) -> float:
    """USD millions for chart values (the deck's axis unit), three decimals."""
    return round((v or 0) / 1e6, 3)


# ---------------------------------------------------------------- the figures


def _figures(p: dict[str, Any], lang: str) -> dict[str, Any]:
    k = data.kpis(p)
    stages = data.by_stage(p)
    countries = data.ecl_by_country(p)
    products = data.high_risk_products(p)
    sectors = data.sector_distribution(p)
    trend = data.trend(p)
    os_base = sum(r["outstanding_base"] for r in stages) or 0
    st = {r["stage"]: r for r in stages}

    def share_base(n: int) -> float:
        return (st[n]["outstanding_base"] / os_base) if (n in st and os_base) else 0.0

    kpis = [
        {"key": "ecl", "label": "kpi_ecl", "display": _m(k["ecl"]), "delta_display": _signed(k["ecl_movement"]),
         "base_display": _m(k["ecl_base"]), "source": "ecl_snapshot.ecl_amount", "calc": "Sum of ecl_amount at the month-end"},
        {"key": "outstanding", "label": "kpi_outstanding", "display": _m(k["outstanding"]),
         "delta_display": _signed(k["outstanding"] - (os_base or k["outstanding"])), "base_display": _m(os_base),
         "source": "ecl_snapshot.outstanding_balance", "calc": "Sum of outstanding_balance at the month-end"},
        {"key": "coverage", "label": "kpi_coverage", "display": _pct(k["coverage"]),
         "delta_display": _pp(k["coverage"] - (k["ecl_base"] / os_base if os_base else 0)),
         "base_display": _pct(k["ecl_base"] / os_base if os_base else 0),
         "source": "ecl_snapshot.ecl_amount, outstanding_balance", "calc": "ECL ÷ outstanding"},
        {"key": "stage2_share", "label": "kpi_stage2", "display": _pct(k["stage2_share"]),
         "delta_display": _pp(k["stage2_share"] - share_base(2)), "base_display": _pct(share_base(2)),
         "source": "ecl_snapshot.ifrs9_stage, outstanding_balance", "calc": "Stage 2 outstanding ÷ total outstanding"},
        {"key": "stage3_share", "label": "kpi_stage3", "display": _pct(k["stage3_share"]),
         "delta_display": _pp(k["stage3_share"] - share_base(3)), "base_display": _pct(share_base(3)),
         "source": "ecl_snapshot.ifrs9_stage, outstanding_balance", "calc": "Stage 3 outstanding ÷ total outstanding"},
        {"key": "migrations_to_s2", "label": "kpi_to_s2", "display": f"{k['migrations_to_s2']:,}", "delta_display": "",
         "base_display": "", "source": "ecl_snapshot on both dates, by account_id",
         "calc": "Accounts in stage 1 at the start that are in stage 2 or 3 now"},
        {"key": "migrations_to_s3", "label": "kpi_to_s3", "display": f"{k['migrations_to_s3']:,}", "delta_display": "",
         "base_display": "", "source": "ecl_snapshot on both dates, by account_id",
         "calc": "Accounts below stage 3 at the start that are in stage 3 now"},
        {"key": "cure_rate", "label": "kpi_cure", "display": _pct(k["cure_rate"]), "delta_display": "", "base_display": "",
         "source": "ecl_snapshot on both dates, by account_id",
         "calc": "Stage 2 at the start and stage 1 now ÷ stage 2 at the start"},
    ]

    tot = sum(c["ecl"] for c in countries) or 1
    sections: dict[str, dict[str, Any]] = {
        "stages": {
            "chart": {"type": "doughnut", "unit": "usd_m", "categories": [f"Stage {r['stage']}" for r in stages],
                      "series": [{"name": "ecl_now", "values": [_mn(r["ecl"]) for r in stages]}]},
            "table": {"columns": ["stage", "accounts", "outstanding", "ecl", "ecl_change"],
                      "rows": [[f"Stage {r['stage']}", f"{r['accounts']:,}", _m(r["outstanding"]), _m(r["ecl"]),
                                _signed(r["ecl"] - r["ecl_base"])] for r in stages]},
            "source": "ecl_snapshot.ifrs9_stage, outstanding_balance, ecl_amount",
        },
        "countries": {
            "chart": {"type": "bar", "unit": "usd_m", "categories": [c["country"] for c in countries],
                      "series": [{"name": "ecl_now", "values": [_mn(c["ecl"]) for c in countries]},
                                 {"name": "ecl_base", "values": [_mn(c["ecl_base"]) for c in countries]}]},
            "table": {"columns": ["country", "ecl", "share", "ecl_change"],
                      "rows": [[c["country"], _m(c["ecl"]), _pct(c["ecl"] / tot), _signed(c["ecl"] - c["ecl_base"])]
                               for c in countries]},
            "source": "ecl_snapshot.ecl_amount summed per region.country_name",
        },
        "products": {
            "chart": {"type": "bar", "unit": "count", "categories": [r["product"] for r in products[:8]],
                      "series": [{"name": "stage2_accounts", "values": [r["stage2"] for r in products[:8]]},
                                 {"name": "stage3_accounts", "values": [r["stage3"] for r in products[:8]]}]},
            "table": {"columns": ["product", "stage2_accounts", "stage3_accounts", "ecl", "ecl_change"],
                      "rows": [[r["product"], f"{r['stage2']:,}", f"{r['stage3']:,}", _m(r["ecl"]),
                                _signed(r["ecl"] - r["ecl_base"])] for r in products[:8]]},
            "source": "ecl_snapshot.ifrs9_stage counted per product.product_name",
        },
        "sectors": {
            "chart": {"type": "doughnut", "unit": "usd_m", "categories": [s["sector"] for s in sectors],
                      "series": [{"name": "ecl_now", "values": [_mn(s["ecl"]) for s in sectors]}]},
            "table": {"columns": ["sector", "ecl", "share", "ecl_change"],
                      "rows": [[s["sector"], _m(s["ecl"]), _pct(s["share"]), _signed(s["ecl"] - s["ecl_base"])] for s in sectors]},
            "source": "ecl_snapshot.ecl_amount summed per customer.sector",
        },
        "trend": {
            "chart": {"type": "line", "unit": "usd_m", "categories": [_date(t["month"], lang, day=False) for t in trend],
                      "series": [{"name": "actual_ecl", "values": [_mn(t["actual"]) for t in trend]},
                                 {"name": "baseline", "values": [_mn(t["baseline"]) for t in trend]}]},
            "table": {"columns": [], "rows": []},
            "source": "ecl_snapshot.ecl_amount and outstanding_balance per month-end",
        },
    }
    # the figures a slide shows, as one evidence paragraph the narrative may quote from
    shown = "Report figures: " + "; ".join(
        f"{LABELS[x['label']]} {x['display']}" + (f" (change {x['delta_display']}, was {x['base_display']})" if x["delta_display"] else "")
        for x in kpis) + ". " + " ".join(
        " ".join(" ".join(row) + "." for row in sec["table"]["rows"]) for sec in sections.values())
    return {"kpis": kpis, "sections": sections, "shown": shown}


def _apply_preference(sections: dict[str, dict[str, Any]], pref: str | None) -> dict[str, Any] | None:
    """The reader's remembered chart preference, for the category charts (time stays a line)."""
    if pref == "bar":
        changed = [s for s, t in DEFAULT_CHART.items() if t != "bar"]
        for s in changed:
            sections[s]["chart"]["type"] = "bar"
    elif pref == "donut":
        changed = ["countries"]  # one series a doughnut can show; products compare two series and stay bars
        sections["countries"]["chart"]["type"] = "doughnut"
        sections["countries"]["chart"]["series"] = sections["countries"]["chart"]["series"][:1]
    elif pref == "table":
        changed = list(DEFAULT_CHART)
        for s in changed:
            sections[s]["chart"]["type"] = "table"
    else:
        return None
    if not changed:
        return None
    return {"preference": pref, "sections": changed, "note": f"pref_{pref}"}


# ---------------------------------------------------------------- the narrative


class Takeaway(BaseModel):
    section: Literal["stages", "countries", "products", "sectors", "trend"]
    text: str = Field(description="One sentence, at most 24 words, one message: what this slide shows, with its figure, and why it matters")


class Recommendation(BaseModel):
    action: str = Field(description="Imperative, at most 20 words, ending with when: e.g. 'before the next risk committee'")
    owner: str = Field(description="Who acts: e.g. Credit risk, Collections, Underwriting, Finance, Risk committee")
    why: str = Field(description="At most 18 words: the fact behind the action, figures copied exactly from the evidence")


class Narrative(BaseModel):
    headline: str = Field(description="One sentence, at most 20 words: the single most important message, with its figure; one point only")
    bullets: list[str] = Field(description="Exactly 3 executive summary bullets, each at most 26 words")
    takeaways: list[Takeaway] = Field(description="Exactly one per section, in this order: stages, countries, products, sectors, trend")
    recommendations: list[Recommendation] = Field(description="3 recommendations, most important first")


SYSTEM = """You write the narrative of a board-ready IFRS 9 ECL report (a PowerPoint deck) for {org}.
Use ONLY the dashboard's AI Insights and the evidence below; the report must agree with them.
Rules:
- Every number you write must appear in the evidence exactly as written there ($ amounts, % with one decimal, pp, counts, dates).
  Never compute, round, add or estimate new numbers.
- Say the direction in words and drop the sign: "fell by $2.76M (1.5%)", never "fell -$2.76M" or "down -1.5%".
- Name the products, countries, sectors and accounts that drive the picture. Be short and concrete; no filler.
- One message per sentence: the headline and every takeaway make ONE point with its figure; no lists joined by "and".
- Every recommendation names its owner, the action and when (e.g. "before the next risk committee", "this quarter").
- Plain board language: write "stage 2 or 3", never "stage 2+"; no abbreviations a board member must look up.
- The three summary bullets are: what happened, why it happened, and what it means for the board (the so-what, e.g.
  ECL falling while stage 3 rises means provisions may lag the credit risk). No baseline or counterfactual figure
  unless the bullet says in plain words what it is.
- Write only the final text. Never mention the evidence, these rules, corrections, the dashboard or your own process.
The reader's report skill follows. Follow it for audience, tone, emphasis and structure; it never overrides the rules above.
--- report skill ---
{skill}
--- end of report skill ---"""

ARABIC = """
- Write everything (headline, bullets, takeaways, actions, owners, reasons) in Modern Standard Arabic, as a Gulf bank's
  risk team writes for its board. Keep every figure exactly as the evidence writes it (Western digits, $, M or B, %, pp,
  dates as written); the deck shows them in Arabic numerals. Keep account ids (SGB-00143) as they are.
- IFRS 9 terms: ECL = الخسائر الائتمانية المتوقعة, Stage = المرحلة, exposure at default = التعرض عند التعثر,
  outstanding = الرصيد القائم, coverage = نسبة التغطية, cure rate = معدل التعافي, migration = الانتقال بين المراحل."""


def _tile_insight(p: dict[str, Any], tile: str, lang: str, user: str | None) -> dict[str, Any] | None:
    kwargs: dict[str, Any] = {"lang": lang}
    if "user_id" in inspect.signature(insights.get).parameters:
        kwargs["user_id"] = user  # the reader's insights skill, when the insights pipeline takes one
    try:
        return insights.get(p, tile, **kwargs)
    except Exception:  # noqa: BLE001 — a missing tile analysis leaves its evidence, which is enough
        return None


def _insight_text(name: str, ins: dict[str, Any]) -> str:
    lines = [f"[{name}] {ins['headline']['text']}"]
    lines += [f"- {f['title']}: {f['text']}" for f in ins.get("findings", []) if f.get("grounded", True)]
    lines += [f"- Action ({a['owner']}): {a['text']}" for a in ins.get("actions", []) if a.get("grounded", True)]
    return "\n".join(lines)


WHEN = re.compile(r"\b(before|by|within|this (quarter|month|week)|next (quarter|month|week|committee|board|meeting)|"
                  r"end of|Q[1-4]|immediately|quarter-end|month-end|year-end)\b|قبل|خلال|بنهاية|هذا الربع|الربع القادم|فوراً", re.I)


def style_problems(out: "Narrative", lang: str = "en") -> list[str]:
    """What a board deck must have, checked in code: three recommendations each with its timing, a short headline."""
    problems = []
    if len(out.recommendations) != 3:
        problems.append(f"Give exactly three recommendations, not {len(out.recommendations)}.")
    late = [r.action for r in out.recommendations if not WHEN.search(r.action)]
    if late:
        problems.append("Say when for every recommendation (e.g. 'before the next risk committee'): " + "; ".join(late))
    if lang == "en" and len(out.headline.split()) > 22:
        problems.append("Keep the headline to one point in at most 20 words.")
    filler = sorted({m.group(0).lower() for m in insights.FILLER.finditer(_all_text(out))})
    if filler:
        problems.append("Remove filler: " + ", ".join(filler) + ".")
    return problems


def _write(skill: str, lang: str, scope: str, tiles_text: str, ev: str) -> tuple[Narrative, int, str]:
    llm = get_llm_client(model=insights.SLIDES_MODEL, max_tokens=3072)
    system = SYSTEM.format(org=BANK(), skill=skill.strip() or personal.DEFAULT_SKILLS["report"]) + (ARABIC if lang == "ar" else "")
    messages = [SystemMessage(content=system), HumanMessage(content=(
        f"{scope}\n\nThe dashboard's AI Insights:\n{tiles_text}\n\nEvidence:\n{ev}\n\n"
        "Write the executive summary headline, three bullets, one takeaway per section "
        "(stages, countries, products, sectors, trend) and the recommendations."))]
    out = invoke_with_structured_output(llm, messages, Narrative)
    if out is None:
        raise RuntimeError("The language model gave no usable answer")
    attempts = 1
    while attempts < 3:
        misses = insights.ungrounded(_all_text(out), ev)
        meta = insights._META.search(_all_text(out))
        style = style_problems(out, lang)
        if not misses and not meta and not style:
            break
        attempts += 1
        problems = list(style)
        if misses:
            problems.append("These numbers are not in the evidence: " + ", ".join(misses)
                            + " (do not add, subtract or combine figures; quote them as written).")
        if meta:
            problems.append("The text talks about corrections or the evidence itself; write only the final report text.")
        retry = invoke_with_structured_output(llm, messages + [HumanMessage(content=(
            "Avoid these problems from an earlier draft: " + " ".join(problems)
            + " Use only numbers that appear in the evidence exactly."))], Narrative)
        if retry is not None and not insights._META.search(_all_text(retry)):
            out = retry
    return out, attempts, insights._model_label(llm)


def _all_text(n: Narrative) -> str:
    return " ".join([n.headline, *n.bullets, *(t.text for t in n.takeaways),
                     *(f"{r.action} {r.why}" for r in n.recommendations)])


def _fallback(tiles: dict[str, dict[str, Any] | None]) -> dict[str, Any] | None:
    """When the writer is not reachable: the dashboard's own (grounded) AI Insights, as they are."""
    ov = tiles.get("overview")
    if not ov:
        return None
    return {
        "headline": ov["headline"]["text"],
        "bullets": [f["text"] for f in ov.get("findings", [])][:3],
        "takeaways": {s: (tiles.get(TILE_OF[s]) or {}).get("headline", {}).get("text", "") for s in SECTIONS},
        "recommendations": [{"action": a["text"], "owner": a["owner"], "why": ""} for a in ov.get("actions", [])][:5],
    }


# ---------------------------------------------------------------- Arabic


_TOKEN = re.compile(
    r"(\d{1,2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{4})"  # a date
    r"|([A-Z]{2,}-\d+)"  # an account id
    r"|([−+-]?\$?\d[\d,]*(?:\.\d+)?(?: ?pp|[KMB%])?)"  # a figure
)
_MON = {m: i for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])}


def _template(text: str) -> tuple[str, list[str]]:
    """'ECL is $165.7M on 30 Jun 2026' -> ('ECL is {0} on {1}', ['$165.7M', '30 يونيو 2026']): one stored
    translation serves every figure (a lone single digit stays: it names a stage)."""
    values: list[str] = []

    def sub(m: re.Match) -> str:
        if m.group(3) and re.fullmatch(r"\d", m.group(3)):
            return m.group(0)
        v = m.group(0)
        if m.group(1):
            day, mon, year = v.split(" ")
            v = f"{day} {AR_MONTHS[_MON[mon[:3]]]} {year}"
        values.append(v)
        return "{" + str(len(values) - 1) + "}"

    return _TOKEN.sub(sub, text), values


def _fill(tpl: str, values: list[str]) -> str:
    return re.sub(r"\{(\d+)\}", lambda m: values[int(m.group(1))] if int(m.group(1)) < len(values) else "", tpl)


def _arabic(texts: list[str], user: str | None) -> dict[str, str]:
    """Arabic for each text through the reader's organisation's dictionary; a text it cannot translate stays
    English (and all of it without an organisation)."""
    from auto_ontology.server import tenancy  # noqa: PLC0415

    pairs = {t: _template(t) for t in dict.fromkeys(texts) if t and re.search(r"[A-Za-z]", t)}
    try:
        tenant = tenancy.for_user(user)
        # the deck's own notes are the organisation's content, longer than interface words: not limited
        got = i18n.translate(tenant.tenant_id, list({tpl for tpl, _ in pairs.values()}), strict=False) if tenant else {}
    except Exception:  # noqa: BLE001
        got = {}
    return {t: _fill(got[tpl], vals) if tpl in got else t for t, (tpl, vals) in pairs.items()}


# ---------------------------------------------------------------- the content


def content(p: dict[str, Any], lang: str, user: str | None, instruction: str = "", fresh: bool = False) -> dict[str, Any]:
    """The report's content; `instruction` carries an approver's requested changes (Automation Center)."""
    lang = "ar" if lang == "ar" else "en"
    fig = _figures(p, lang)
    sections = fig["sections"]
    try:
        pref = personal.chart_preference(user)
    except Exception:  # noqa: BLE001 — no memory, no preference
        pref = None
    applied = _apply_preference(sections, pref)

    # the dashboard's AI Insights for the tiles the deck covers, and the evidence behind them
    tiles = ("overview", "stages", "countries", "products", "sectors")
    with ThreadPoolExecutor(max_workers=len(tiles)) as pool:
        got = dict(zip(tiles, pool.map(lambda t: _tile_insight(p, t, lang, user), tiles)))
    facts = insights.build_facts(p)
    paras: dict[str, list[dict[str, str]]] = {t: insights.evidence(facts, t) for t in tiles}
    seen, ev_paras = set(), []
    for t in tiles:
        for para in paras[t]:
            if para["title"] not in seen:
                seen.add(para["title"])
                ev_paras.append(para)
    ev = insights.evidence_text(ev_paras) + "\n" + fig["shown"]
    tiles_text = "\n\n".join(_insight_text(insights.TILES[t]["name"], ins) for t, ins in got.items() if ins)
    scope = (f"Scope: {'all regions' if p['region'] == 'all' else p['region']}, "
             f"{'all products' if p['product'] == 'all' else p['product']}. "
             f"As of {insights._d(p['asof'])}, compared with {insights._d(p['base'])} ({p['period'].upper()}).")

    skill = personal.skill_text(user, "report")
    skill_hash = personal.skill_hash(user, "report")
    if instruction.strip():
        skill += ("\n\nCHANGES REQUESTED BY THE APPROVER FOR THIS VERSION (apply them; the rules above still hold):\n"
                  + instruction.strip())
        skill_hash = hashlib.sha1(((skill_hash or "") + "|" + instruction.strip()).encode()).hexdigest()[:8]
    version = data.data_version()
    ids = {t: (ins or {}).get("id") for t, ins in got.items()}
    key = "report:" + hashlib.sha256(json.dumps(
        [p["region"], p["product"], p["period"], p["asof"].isoformat(), lang, skill_hash, ids], sort_keys=True,
    ).encode()).hexdigest()[:32]
    hit = store.suggestion(key)
    started = time.time()
    if not fresh and hit and hit["data_version"] == version and hit["payload"].get("headline"):
        narrative, stored = hit["payload"], True
    else:
        stored = False
        try:
            out, attempts, model = _write(skill, lang, scope, tiles_text, ev)
            by = {t.section: t.text for t in out.takeaways}
            misses = insights.ungrounded(_all_text(out), ev)
            narrative = {
                "headline": out.headline,
                "bullets": out.bullets[:3],
                "takeaways": {s: by.get(s) or (got.get(TILE_OF[s]) or {}).get("headline", {}).get("text", "") for s in SECTIONS},
                "recommendations": [r.model_dump() for r in out.recommendations[:3]],
                "grounding": {"grounded": not misses, "ungrounded_numbers": misses, "attempts": attempts},
                "model": model,
                "fallback": False,
                "seconds": round(time.time() - started, 1),
                "generated_at": datetime.now(timezone.utc).isoformat(),
            }
            store.suggestion_save(key, version, narrative)
        except Exception as exc:  # noqa: BLE001
            fb = _fallback(got)
            if fb is None:
                raise RuntimeError(f"The report could not be written: {exc}") from exc
            narrative = {**fb, "grounding": {"grounded": True, "ungrounded_numbers": [], "attempts": 0},
                         "model": "", "fallback": True, "seconds": round(time.time() - started, 1),
                         "generated_at": datetime.now(timezone.utc).isoformat()}

    # speaker notes: the evidence behind each slide, and how its figures are calculated
    notes = {s: [{"title": x["title"], "text": x["text"], "calc": x["calc"], "source": x["source"]} for x in paras[TILE_OF[s]]]
             for s in SECTIONS}
    notes["summary"] = [{"title": x["title"], "text": x["text"], "calc": x["calc"], "source": x["source"]} for x in paras["overview"]]
    snaps = data.snapshots()
    labels = dict(LABELS)
    region_label = "all_regions" if p["region"] == "all" else None
    product_label = "all_products" if p["product"] == "all" else None
    meta = {
        "bank": BANK(),
        "lang": lang,
        "as_of": p["asof"].isoformat(),
        "base_date": p["base"].isoformat(),
        "as_of_label": _date(p["asof"], lang),
        "base_label": _date(p["base"], lang),
        "period": p["period"],
        "period_label": labels[f"period_{p['period']}"],
        "region": labels[region_label] if region_label else p["region"],
        "product": labels[product_label] if product_label else p["product"],
        "database": "mena_ecl (PostgreSQL)",
        "snapshots": {"first": _date(snaps[0], lang), "last": _date(snaps[-1], lang), "count": len(snaps)},
        "data_version": version,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "skill": {"custom": skill.strip() != personal.DEFAULT_SKILLS["report"].strip(), "hash": skill_hash},
        "stored": stored,
    }
    result: dict[str, Any] = {
        "meta": meta,
        "labels": labels,
        "kpis": fig["kpis"],
        "sections": {s: {**sections[s], "title": s, "takeaway": narrative["takeaways"].get(s, ""), "notes": notes[s]} for s in SECTIONS},
        "summary": {"headline": narrative["headline"], "bullets": narrative["bullets"], "notes": notes["summary"]},
        "recommendations": narrative["recommendations"],
        "grounding": narrative["grounding"],
        "model": narrative.get("model", ""),
        "narrative_fallback": narrative.get("fallback", False),
        "applied_preference": applied,
        "money": personal.currency(user),  # the reader's display currency; the deck converts at this rate
        "sources": [{"table": t, "columns": c, "use": u} for t, c, u in SOURCES],
        "method": [{"figure": f, "how": h} for f, h in METHOD],
    }
    if lang == "ar":
        _to_arabic(result, user)
    return result


def _to_arabic(r: dict[str, Any], user: str | None = None) -> None:
    """Every word of the deck in Arabic: labels, category names, notes, sources and method (figures stay as values)."""
    texts: list[str] = list(r["labels"].values()) + [r["meta"]["bank"], r["meta"]["region"], r["meta"]["product"]]
    for sec in r["sections"].values():
        texts += sec["chart"]["categories"] + [row[0] for row in sec["table"]["rows"]] + [sec["source"]]
        texts += [x for n in sec["notes"] for x in (n["title"], n["text"], n["calc"], n["source"])]
    texts += [x for n in r["summary"]["notes"] for x in (n["title"], n["text"], n["calc"], n["source"])]
    texts += [s["use"] for s in r["sources"]] + [x for m in r["method"] for x in (m["figure"], m["how"])]
    texts += [x["owner"] for x in r["recommendations"]]  # the writer sometimes keeps an owner in English
    ar = _arabic(texts, user)
    t = lambda s: ar.get(s, s)  # noqa: E731
    r["labels"] = {k: t(v) for k, v in r["labels"].items()}
    for key in ("bank", "region", "product", "period_label"):
        r["meta"][key] = t(r["meta"][key]) if key != "period_label" else r["labels"][f"period_{r['meta']['period']}"]
    for sec in r["sections"].values():
        sec["chart"]["categories"] = [t(c) for c in sec["chart"]["categories"]]
        for row in sec["table"]["rows"]:
            row[0] = t(row[0])
        sec["source"] = t(sec["source"])
        sec["notes"] = [{k: t(v) for k, v in n.items()} for n in sec["notes"]]
    r["summary"]["notes"] = [{k: t(v) for k, v in n.items()} for n in r["summary"]["notes"]]
    r["recommendations"] = [{**x, "owner": t(x["owner"])} for x in r["recommendations"]]
    r["sources"] = [{**s, "use": t(s["use"])} for s in r["sources"]]
    r["method"] = [{"figure": t(m["figure"]), "how": t(m["how"])} for m in r["method"]]


# ---------------------------------------------------------------- route


class ReportRequest(BaseModel):
    region: str = "all"
    product: str = "all"
    period: Literal["mom", "3m", "qtd", "ytd"] = "qtd"
    lang: Literal["en", "ar"] = "en"
    asof: str | None = None


@router.post("/ecl-dashboard/report/content")
async def report_content(req: ReportRequest, request: Request) -> dict:
    """Everything the PowerPoint report shows for these filters, for the reader in the header."""
    user = request.headers.get(USER_HEADER) or None
    try:
        p = data.params(req.region, req.product, req.period, req.asof)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(503, f"ECL data is not reachable: {exc}") from exc
    try:
        return insights.jsonable(await run_in_threadpool(content, p, req.lang, user))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"{type(exc).__name__}: {exc}") from exc
