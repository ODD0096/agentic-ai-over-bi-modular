"""LLM pipelines: the AI Insights per tile (what stands out, why, what to do), and chat question suggestions.

Insight pipeline, in three steps:
  1. facts   — SQL builds an evidence pack (data.facts), formatted as text.
  2. reason  — the LLM writes findings and a recommendation from that text only.
  3. check   — every number in the answer must appear in the evidence text;
               on a miss the LLM gets one retry with the misses named, and what
               is still ungrounded is returned and shown, not hidden.
"""

from __future__ import annotations

import os
import json
import re
import threading
import time
from datetime import date, datetime, timezone
from typing import Any, Literal

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from auto_ontology.utils.llm_invoke import get_llm_client, invoke_with_structured_output

from auto_ontology.server import grounding

from . import data, store

# ---------------------------------------------------------------- formatting


def _m(v: float | None) -> str:
    if v is None:
        return "n/a"
    sign = "-" if v < 0 else ""
    v = abs(v)
    return f"{sign}${v / 1e6:,.1f}M" if v >= 1e7 else f"{sign}${v / 1e6:,.2f}M"


def _pct(v: float | None) -> str:
    return "n/a" if v is None else f"{v * 100:.1f}%"


def _d(iso: str | date) -> str:
    d = date.fromisoformat(iso) if isinstance(iso, str) else iso
    return d.strftime("%-d %b %Y")


TILES: dict[str, dict[str, str]] = {
    "overview": {"name": "Portfolio ECL", "focus": "the overall ECL level and its movement against the baseline"},
    "stages": {"name": "Exposure by stage", "focus": "the split of outstanding across IFRS 9 stages and how stage 2 and 3 shares developed"},
    "products": {"name": "High risk products", "focus": "which products hold the most stage 2 and 3 accounts and ECL"},
    "countries": {"name": "ECL by country", "focus": "which countries hold and drive ECL, and concentration"},
    "sectors": {"name": "Sector distribution", "focus": "which sectors hold and drive ECL, and concentration"},
    "migrations": {"name": "Stage migrations", "focus": "accounts moving between stages, by product, and the cure rate"},
    "exposures": {"name": "Largest stage 2/3 exposures", "focus": "the largest individual stage 2 and 3 accounts and the accounts adding most ECL"},
}


SRC_SNAP = "ecl_snapshot"


def evidence(f: dict[str, Any], tile: str) -> list[dict[str, str]]:
    """Evidence as short paragraphs an executive can read: what, from where, how calculated."""
    k, s = f["kpis"], f["scope"]
    now, base = _d(s["as_of"]), _d(s["base_date"])
    scope = f"{'all regions' if s['region'] == 'all' else s['region']}, {'all products' if s['product'] == 'all' else s['product']}"
    out: list[dict[str, str]] = [{
        "title": "Scope and period",
        "text": f"This analysis covers {scope}. It compares {now} with {base} ({s['period'].upper()}).",
        "source": "ecl_snapshot.snapshot_date; region.region_name; product.product_name",
        "calc": "",
    }, {
        "title": "Portfolio ECL",
        "text": f"ECL is {_m(k['ecl'])} on outstanding of {_m(k['outstanding'])}, a coverage of {_pct(k['coverage'])}. "
                f"On {base} ECL was {_m(k['ecl_base'])}, so it moved by {_m(k['ecl_movement'])} ({_pct(k['ecl_growth'])}).",
        "source": f"{SRC_SNAP}.ecl_amount and outstanding_balance, summed per month-end",
        "calc": f"Movement = {_m(k['ecl'])} − {_m(k['ecl_base'])} = {_m(k['ecl_movement'])}; coverage = ECL ÷ outstanding",
    }, {
        "title": "Badges",
        "text": f"Risk level is {k['risk_level']} because stage 3 is {_pct(k['stage3_share'])} of outstanding. "
                f"Coverage band is {k['coverage_band']} because ECL grew {_pct(k['ecl_growth'])} in the period.",
        "source": f"{SRC_SNAP}.ifrs9_stage, outstanding_balance, ecl_amount",
        "calc": f"{f['badge_rules']['risk_level']}. {f['badge_rules']['coverage_band']}.",
    }]
    if tile in ("overview", "stages"):
        st = {r["stage"]: r for r in f["stages"]}
        out.append({
            "title": "Stages",
            "text": " ".join(
                f"Stage {n} holds {st[n]['accounts']} accounts and {_m(st[n]['outstanding'])} outstanding (was {_m(st[n]['outstanding_base'])}), with ECL {_m(st[n]['ecl'])}."
                for n in (1, 2, 3) if n in st),
            "source": f"{SRC_SNAP}.ifrs9_stage, outstanding_balance, ecl_amount",
            "calc": f"Stage 3 share = stage 3 outstanding ÷ total outstanding = {_pct(k['stage3_share'])}",
        })
        fl = data.stage_flows(f["_p"])
        if fl:
            sg = lambda v: ("+" if v >= 0 else "−") + _m(abs(v))  # noqa: E731
            lines = []
            for n in (3, 2):
                lines.append(
                    f"Stage {n} outstanding: {fl[f'in_{n}_n']} accounts moved in from another stage {sg(fl[f'in_{n}'])}, "
                    f"{fl[f'out_{n}_n']} moved out {sg(fl[f'out_{n}'])}, new accounts {sg(fl[f'new_{n}'])}, "
                    f"accounts that left {sg(fl[f'left_{n}'])}, balance change on accounts that stayed {sg(fl[f'stay_{n}'])}.")
            lines.append(f"The whole book went from {_m(fl['book_base'])} to {_m(fl['book'])}, which moves every share by itself.")
            out.append({
                "title": "Why the stage balances moved",
                "text": " ".join(lines),
                "source": f"{SRC_SNAP} per account_id on both dates",
                "calc": "Outstanding grouped by what happened to each account between the two dates",
            })
        out.append({
            "title": "Stage shares over time",
            "text": "Stage 2 and stage 3 share of outstanding by month-end: " + "; ".join(
                f"{_d(r['d'])} {_pct((r['os2'] or 0) / r['os'])} and {_pct((r['os3'] or 0) / r['os'])}" for r in f["stage_trend"][-6:]) + ".",
            "source": f"{SRC_SNAP}, grouped by snapshot_date",
            "calc": "Share = stage outstanding ÷ total outstanding at that month-end",
        })
    if tile == "overview":
        t = f["trend"]
        out.append({
            "title": "Actual against baseline",
            "text": f"Had coverage stayed at its {_d(t[0]['month'])} level, ECL on {now} would be {_m(t[-1]['baseline'])}. Actual ECL is {_m(t[-1]['actual'])}.",
            "source": f"{SRC_SNAP}.ecl_amount and outstanding_balance per month-end",
            "calc": f"Baseline = outstanding × coverage on {_d(t[0]['month'])}",
        })
        if f["latest_month_ecl_change"] is not None:
            z = f["latest_month_change_zscore_vs_prior_months"]
            out.append({
                "title": "Latest month",
                "text": f"ECL changed by {_m(f['latest_month_ecl_change'])} in the latest month"
                        + (f", {z:.1f} standard deviations away from the usual monthly change." if z is not None else "."),
                "source": f"{SRC_SNAP}.ecl_amount, month on month",
                "calc": "z-score = (latest monthly change − average of earlier monthly changes) ÷ their standard deviation",
            })
    if tile in ("products", "migrations"):
        out.append({
            "title": "Products in stage 2 and 3",
            "text": " ".join(
                f"{r['product']}: {r['stage2']} stage 2 and {r['stage3']} stage 3 accounts (was {r['stage2_base']} and {r['stage3_base']}), ECL {_m(r['ecl'])}."
                for r in f["products"][:6]),
            "source": f"{SRC_SNAP}.ifrs9_stage counted per product.product_name",
            "calc": "",
        })
    if tile in ("migrations", "products"):
        out.append({
            "title": "Migrations",
            "text": f"Since {base}, {k['migrations_to_s2']} accounts moved from stage 1 to stage 2 or 3 and {k['migrations_to_s3']} moved into stage 3. "
                    f"The cure rate from stage 2 back to stage 1 is {_pct(k['cure_rate'])}. By product: " + "; ".join(
                        f"{r['product']} {r['to_stage2']} into stage 2+, {r['to_stage3']} into stage 3, {r['cured']} improved"
                        for r in f["migrations_by_product"] if r["to_stage2"] + r["to_stage3"] + r["cured"]) + ".",
            "source": f"{SRC_SNAP} on {now} joined to {SRC_SNAP} on {base} by account_id",
            "calc": "Cure rate = accounts in stage 2 at the start that are in stage 1 now ÷ accounts in stage 2 at the start",
        })
    if tile in ("countries", "overview"):
        out.append({
            "title": "Countries",
            "text": " ".join(f"{c['country']} {_m(c['ecl'])} ({_pct(c['share'])} of ECL, was {_m(c['ecl_base'])})." for c in f["countries"][:6]),
            "source": f"{SRC_SNAP}.ecl_amount summed per region.country_name",
            "calc": "Share = country ECL ÷ total ECL",
        })
    if tile in ("sectors", "overview"):
        out.append({
            "title": "Sectors",
            "text": " ".join(f"{c['sector']} {_m(c['ecl'])} ({_pct(c['share'])} of ECL, was {_m(c['ecl_base'])})." for c in f["sectors"]),
            "source": f"{SRC_SNAP}.ecl_amount summed per customer.sector",
            "calc": "Share = sector ECL ÷ total ECL; top five sectors, the rest as Other",
        })
    for dim, rows, label in (("countries", f["countries"], "country"), ("sectors", f["sectors"], "sector")):
        if tile not in (dim, "overview"):
            continue
        drivers = _drivers(rows, label)
        if drivers:
            out.append(drivers)
            why = _why(f, rows, label)
            if why:
                out.append(why)
        conc = _concentration(rows, label, dim)
        if conc:
            out.append(conc)
    if tile in ("exposures", "overview", "countries", "sectors"):
        out.append({
            "title": "Accounts adding most ECL",
            "text": " ".join(
                f"{a['account_id']} {a['customer']} went from stage {a['stage_base']} to {a['stage_now']}; EAD {_m(a['ead'])}, ECL up {_m(a['ecl_change'])}, {a['dpd']} days past due."
                for a in f["top_ecl_increases_by_account"][:4]),
            "source": f"{SRC_SNAP} per account_id on both dates; customer.customer_name",
            "calc": "ECL increase = account ECL now − account ECL at the start",
        })
    if tile == "exposures":
        out.append({
            "title": "Largest stage 2 and 3 exposures",
            "text": " ".join(
                f"{r['account_id']} {r['customer']} ({r['product']}, {r['country']}), stage {r['stage']}, EAD {_m(r['ead'])}, ECL {_m(r['ecl'])}."
                for r in f["top_exposures"][:6]),
            "source": f"{SRC_SNAP}.exposure_at_default, stage 2 and 3, largest first",
            "calc": "",
        })
    return out


def _drivers(rows: list[dict[str, Any]], label: str) -> dict[str, str] | None:
    """Which members drove the change in ECL, each with its share of the net change (computed here, not by the model)."""
    moved = [(r[label], (r.get("ecl") or 0) - (r.get("ecl_base") or 0)) for r in rows if r.get("ecl_base") is not None]
    net = sum(d for _, d in moved)
    if not moved or not net:
        return None
    top = sorted(moved, key=lambda x: abs(x[1]), reverse=True)[:3]
    parts = [f"{n} {'+' if d >= 0 else '−'}{_m(abs(d))} ({_pct(d / net)} of the net change)" for n, d in top]
    against = [n for n, d in moved if d and (d > 0) != (net > 0)]
    return {
        "title": f"What drove the change, by {label}",
        "text": f"The net change in ECL across {label}s is {'+' if net >= 0 else '−'}{_m(abs(net))}. Largest contributors: "
                + "; ".join(parts) + "." + (f" Moving the other way: {', '.join(against[:4])}." if against else ""),
        "source": f"{SRC_SNAP}.ecl_amount per {label}, now and at the start of the period",
        "calc": f"Contribution = {label} ECL now − at the start; share = contribution ÷ net change",
    }


def _why(f: dict[str, Any], rows: list[dict[str, Any]], label: str) -> dict[str, str] | None:
    """The largest driver's change split as IFRS 7 does: stage moves, remeasurement, new and departed accounts."""
    moved = [(r[label], (r.get("ecl") or 0) - (r.get("ecl_base") or 0)) for r in rows if r[label] != "Other"]
    if not moved:
        return None
    name, delta = max(moved, key=lambda x: abs(x[1]))
    if not delta:
        return None
    m = data.ecl_movement(f["_p"], label, name)
    if not m:
        return None
    sign = lambda v: ("+" if v >= 0 else "−") + _m(abs(v))  # noqa: E731
    parts = [
        (m["to_worse_stage"], f"{m['to_worse_stage_n']} accounts moving to a worse stage {sign(m['to_worse_stage'])}"),
        (m["to_better_stage"], f"{m['to_better_stage_n']} accounts improving their stage {sign(m['to_better_stage'])}"),
        (m["same_stage"], f"accounts staying in their stage (remeasured) {sign(m['same_stage'])}"),
        (m["new_accounts"], f"{m['new_accounts_n']} new accounts {sign(m['new_accounts'])}"),
        (m["left_accounts"], f"{m['left_accounts_n']} accounts that left (repaid or written off) {sign(m['left_accounts'])}"),
    ]
    parts = [t for v, t in sorted(parts, key=lambda x: abs(x[0]), reverse=True) if v]
    big = data.largest_move(f["_p"], label, name)
    single = ""
    if big and big["change"]:
        path = (f"stage {big['stage_base']} to {big['stage_now']}" if big["stage_base"] and big["stage_now"] and big["stage_base"] != big["stage_now"]
                else "a new account" if not big["stage_base"] else "an account that left" if not big["stage_now"] else f"stayed in stage {big['stage_now']}")
        single = f" The largest single move: {big['account_id']} {big['customer']} ({path}), ECL {sign(big['change'])}."
    return {
        "title": f"Why {name} moved",
        "text": f"{name}'s ECL moved {sign(delta)}: " + "; ".join(parts) + "." + single,
        "source": f"{SRC_SNAP} per account_id on both dates, for {label} {name}",
        "calc": "Each account's ECL now − at the start, grouped by what happened to it; the groups add up to the change",
    }


def _concentration(rows: list[dict[str, Any]], label: str, plural: str) -> dict[str, str] | None:
    """The fewest members that together hold half of the ECL."""
    tot = sum(r.get("ecl") or 0 for r in rows)
    if not tot or len(rows) < 3:
        return None
    ranked = sorted(rows, key=lambda r: r.get("ecl") or 0, reverse=True)
    acc, names = 0.0, []
    for r in ranked:
        acc += r.get("ecl") or 0
        names.append(r[label])
        if acc / tot >= 0.5:
            break
    tot_b = sum(r.get("ecl_base") or 0 for r in rows)
    acc_b = sum(r.get("ecl_base") or 0 for r in rows if r[label] in names)
    then = f", against {_pct(acc_b / tot_b)} at the start of the period" if tot_b else ""
    return {
        "title": f"Concentration by {label}",
        "text": f"{len(names)} of {len(rows)} {plural} ({', '.join(names)}) hold {_pct(acc / tot)} of ECL{then}.",
        "source": f"{SRC_SNAP}.ecl_amount per {label}",
        "calc": f"The largest {plural} by ECL, added until they hold at least half of the total",
    }


def evidence_text(paras: list[dict[str, str]]) -> str:
    return "\n".join(f"{p['title']}: {p['text']}" + (f" [{p['calc']}]" if p["calc"] else "") for p in paras)


def build_facts(p: dict[str, Any]) -> dict[str, Any]:
    f = data.facts(p)
    countries = data.ecl_by_country(p)
    tot = sum(c["ecl"] for c in countries) or 1
    f["countries"] = [{**c, "share": c["ecl"] / tot} for c in countries]
    f["sectors"] = data.sector_distribution(p)
    f["products"] = data.high_risk_products(p)
    f["top_exposures"] = data.top_exposures(p)
    f["stage_trend"] = data.stage_trend(p)
    f["_p"] = p  # the query parameters as dates, for follow-up queries such as the driver breakdown
    return f


# ---------------------------------------------------------------- grounding

_NUM = re.compile(r"(?<![A-Za-z0-9])[-+]?\d[\d,]*(?:\.\d+)?")

# Domain words with a digit in them that are labels, not figures: the 12-month PD horizon (the IFRS 9 stage names
# are read as names by grounding.py itself).
LABELS = ("12-month", "12 month", "12-months")


def _nums(text: str) -> set[str]:
    """LEGACY digits-only reading (no sign, unit or scale), kept for callers that compare number sets
    (agent_tasks draft e-mails, skill_evals). It is NOT a grounding check: use ``ungrounded``."""
    out = set()
    for t in _NUM.findall(re.sub(r"SGB-\d+", "", text)):
        t = t.replace(",", "").lstrip("+-")
        try:
            out.add(f"{float(t):.4g}")
        except ValueError:
            continue
    return out


def facts_text(paras: list[dict[str, str]]) -> str:
    """The evidence without its calculation notes: what a figure may be grounded in."""
    return "\n".join(f"{p['title']}: {p['text']}" for p in paras)


def ungrounded(answer: str, evidence: str | grounding.Evidence) -> list[str]:
    """The figures of the answer that the evidence does not hold (value, sign, unit and scale; see grounding.py)."""
    return grounding.ungrounded(answer, evidence, labels=LABELS)


# ---------------------------------------------------------------- insights


KINDS = ("change", "driver", "concentration", "outlier", "threshold", "no_change")
OWNERS = ("CRO", "Credit risk", "Collections", "Underwriting", "Finance", "Model risk", "Risk committee")
# how the owners read in Arabic (the app's Arabic layer shows the same words)
OWNERS_AR = {"CRO": "رئيس المخاطر", "Credit risk": "إدارة مخاطر الائتمان", "Collections": "إدارة التحصيل",
             "Underwriting": "إدارة الاكتتاب الائتماني", "Finance": "الإدارة المالية", "Model risk": "مخاطر النماذج",
             "Risk committee": "لجنة المخاطر"}


class Finding(BaseModel):
    kind: Literal["change", "driver", "concentration", "outlier", "threshold", "no_change"] = Field(
        description="change = a period movement; driver = what caused a movement, with its share of it; concentration = "
                    "a few names holding much; outlier = far from the usual; threshold = against a limit or band; "
                    "no_change = nothing material moved")
    title: str = Field(description="2-4 words, no numbers")
    text: str = Field(description="At most 28 words: the fact with its comparison (vs the start of the period, a limit or "
                                  "the usual), then why it matters. Figures copied exactly from the evidence")
    severity: Literal["high", "medium", "low"]


class Action(BaseModel):
    action: str = Field(description="Imperative, at most 18 words: what to decide or check, on which name")
    owner: Literal["CRO", "Credit risk", "Collections", "Underwriting", "Finance", "Model risk", "Risk committee"]


class Insight(BaseModel):
    headline: str = Field(description="At most 16 words: the so-what first, with its figure and what it is compared with")
    findings: list[Finding] = Field(description="Exactly 3 findings, most material first; at least one driver when a driver "
                                                "paragraph is in the evidence")
    actions: list[Action] = Field(description="2 or 3 concrete actions, each with one owner")


SYSTEM = """You are a senior IFRS 9 credit risk analyst writing for a CRO who has ten seconds.
You explain one dashboard tile: why it is flagged and what to do. Use ONLY the evidence.
Rules:
- Every number you write must appear in the evidence exactly as written there ($ amounts, % with one decimal, counts). Never compute, round or estimate new numbers.
- Write dates as in the evidence (e.g. 30 Jun 2026). Do not repeat the scope in every sentence.
- Be short and concrete: name the product, country, sector or account. No filler, no hedging.
- Findings must be about the tile's focus; use the rest of the evidence only to explain it.
- Lead with the so-what. Every figure has its comparison: against the start of the period, a limit or the usual.
- Attribute a movement to its drivers with their share of it when the evidence gives them ("driven by X, 62.0% of the net change"); never write "various factors".
- Judge materiality honestly: when nothing moved materially, say so (kind no_change) instead of making it sound dramatic.
- A driver finding says WHY it moved when the evidence has a "Why … moved" paragraph: accounts moving stage,
  remeasurement, new or departed accounts, with their amounts.
- Rank by severity within the tile's focus. On the Portfolio ECL and Exposure by stage tiles a limit breach (the Badges
  paragraph) leads. On other tiles, mention a portfolio limit only when this tile's names drive it.
- Say each figure once: the headline carries the main figure; findings add new facts and do not restate the headline.
- Say the direction in words and drop the sign: "fell by $2.76M", never "fell −$2.76M" or "reduced −$3.60M".
- The headline is a full sentence with a verb, and says why it matters.
- Stay consistent: a finding never contradicts the headline or another finding; quote a share with its comparison.
- Every action follows from a finding above it and names what to decide or check, and the accounts, products or
  countries it is about when the evidence names them; no action about a name the findings do not mention.
- The owner fits the action: Collections works defaulted and overdue accounts; Credit risk reviews ratings, staging
  and limits; Underwriting changes new lending; Finance books provisions and disclosures; Model risk reviews models;
  the Risk committee decides limits and appetite (never ask it to escalate to itself); the CRO decides what goes up.
- On the Exposure by stage tile, explain a share movement with the stage flows in the evidence (accounts moving in or
  out, new or departed accounts) and say how much the change in the whole book moved the shares.
- No filler ("it is worth noting", "notably", "significantly", "may potentially", "overall"). One owner per action, never "management".
- Write only the final text. Never mention the evidence, these rules, corrections or your own process."""

ARABIC = """
- Write the headline, the finding titles and texts, the actions and the owners in Modern Standard Arabic, as a Gulf
  bank's risk team writes. Keep every figure exactly as the evidence writes it (Western digits, $, M or B, % with one
  decimal, dates as written); the app shows them in Arabic numerals. Keep account ids (SGB-00143) as they are.
- Do not repeat the full ECL term in every sentence: after its first use, refer back with a pronoun where Arabic allows.
- Write month names in Arabic (30 نوفمبر 2026) and every sentence, the headline too, with a verb, in the natural
  phrasing of a Gulf bank's risk committee papers, not a translation.
- IFRS 9 terms: ECL = الخسائر الائتمانية المتوقعة, Stage = المرحلة, exposure at default = التعرض عند التعثر,
  outstanding = الرصيد القائم, coverage = نسبة التغطية, cure rate = معدل التعافي, migration = الانتقال بين المراحل."""

_cache: dict[tuple, dict[str, Any]] = {}
_META = re.compile(r"\b(correction|corrected|evidence figures|the evidence (says|shows|states)|as instructed|per the rules)\b|\.\.\.", re.I)
_lock = threading.Lock()


def _key(p: dict[str, Any], tile: str) -> tuple:
    return (tile, p["region"], p["product"], p["period"], p["asof"].isoformat())


# The PowerPoint decks (the dashboard report and a page's slides) are written by Claude Opus 5.5; the
# rest of the app stays on the default model. The proxy maps any model name holding "opus" to Opus 5.5.
SLIDES_MODEL = os.environ.get("SLIDES_MODEL", "openai/opus-cli")
# The AI Insights are written by Opus 5.5 too: on Sonnet they kept falling short of the skill tests' bar.
INSIGHTS_MODEL = os.environ.get("INSIGHTS_MODEL", SLIDES_MODEL)


def _model_label(llm: Any) -> str:
    name = str(getattr(llm, "model_name", None) or getattr(llm, "model", None) or "")
    if "opus" in name:
        return "Claude Opus 5.5 (Claude CLI)"
    return "Claude Sonnet (Claude CLI)" if "sonnet" in name else name or "the model"


FILLER = re.compile(r"\b(it is worth noting|worth noting|notably|it should be noted|significantly|may potentially|"
                    r"various factors|overall,|in conclusion|management should)\b", re.I)


def style_problems(out: "Insight", lang: str = "en") -> list[str]:
    """Checks a good insight passes, in code: a short headline with its figure, no filler."""
    problems = []
    words = len(out.headline.split())
    no_change = all(f.kind == "no_change" for f in out.findings)
    if lang == "en" and words > 18:
        problems.append(f"The headline has {words} words; keep it to 16.")
    if not no_change and not re.search(r"\d", out.headline):
        problems.append("The headline has no figure; lead with the figure that matters and its comparison.")
    text = " ".join([out.headline] + [f.text for f in out.findings] + [a.action for a in out.actions])
    filler = sorted({m.group(0).lower() for m in FILLER.finditer(text)})
    if filler:
        problems.append("Remove filler: " + ", ".join(filler) + ".")
    return problems


def generate(p: dict[str, Any], tile: str, lang: str = "en", skill: str = "") -> dict[str, Any]:
    if tile not in TILES:
        raise ValueError(f"Unknown tile {tile}")
    paras = evidence(build_facts(p), tile)
    ev = evidence_text(paras)
    llm = get_llm_client(model=INSIGHTS_MODEL, max_tokens=2048)
    t = TILES[tile]
    system = SYSTEM + (ARABIC if lang == "ar" else "")
    if skill:
        # the AI Insights skill (Personalisation): audience, emphasis and voice; the rules above still hold
        system += "\n\nHOUSE STYLE (the AI Insights skill; the rules above win where they conflict):\n" + skill
    messages = [SystemMessage(content=system), HumanMessage(content=(
        f"Tile: {t['name']}. Focus: {t['focus']}.\n\nEvidence:\n{ev}\n\nWrite the headline, three findings and the actions."))]
    started = time.time()
    out = invoke_with_structured_output(llm, messages, Insight)
    if out is None:
        raise RuntimeError("The language model gave no usable answer")

    def all_text(o: Insight) -> str:
        return " ".join([o.headline] + [x.text for x in o.findings] + [a.action for a in o.actions])

    check_ev = grounding.Evidence(facts_text(paras), labels=LABELS)  # the facts, not the calculation notes
    attempts = 1
    # Up to two more attempts, each a fresh request naming the problems of the draft before.
    while attempts < 3:
        misses = ungrounded(all_text(out), check_ev)
        meta = _META.search(all_text(out))
        style = style_problems(out, lang)
        if not misses and not meta and not style:
            break
        attempts += 1
        problems = list(style)
        if misses:
            problems.append("These numbers are not in the evidence: " + ", ".join(misses)
                            + " (do not add, subtract or combine figures; quote them as written).")
        if meta:
            problems.append("The text talks about corrections or the evidence itself; write only the final analysis.")
        retry = invoke_with_structured_output(llm, messages[:2] + [HumanMessage(content=(
            "Avoid these problems from an earlier draft: " + " ".join(problems)
            + " Use only numbers that appear in the evidence exactly."))], Insight)
        if retry is not None and not _META.search(all_text(retry)):
            out = retry
    if _META.search(all_text(out)):
        raise RuntimeError("The model's answer contained self-corrections; try Refresh again")

    def grade(text: str) -> dict[str, Any]:
        bad = ungrounded(text, check_ev)
        return {"text": text, "grounded": not bad, "ungrounded_numbers": bad}

    result = {
        "tile": tile,
        "tile_name": t["name"],
        "headline": grade(out.headline),
        "findings": [{"title": x.title, "kind": x.kind, "severity": x.severity, **grade(x.text)} for x in out.findings[:3]],
        "actions": [{"owner": a.owner, **grade(a.action)} for a in out.actions[:3]],
        "evidence": paras,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "seconds": round(time.time() - started, 1),
        "attempts": attempts,
        "model": _model_label(llm),
    }
    return result


def insight_key(tile: str, lang: str = "en", skill_hash: str = "") -> str:
    """How an analysis is stored: per tile, language and (when not the default) AI Insights skill."""
    return tile + ("@ar" if lang == "ar" else "") + (f"~{skill_hash}" if skill_hash else "")


def get(p: dict[str, Any], tile: str = "overview", refresh: bool = False, lang: str = "en",
        user_id: str | None = None) -> dict[str, Any]:
    """Stored analysis for this tile and scope. Generate only when none exists, or on
    refresh when the data has changed since the stored one was made."""
    version = data.data_version()
    from . import personal  # noqa: PLC0415 (personal imports nothing from here)

    skill = personal.skill_text(user_id, "insights")
    key = insight_key(tile, lang, personal.skill_hash(user_id, "insights"))  # per language and skill
    row = store.latest(p, key)
    if row and _META.search(json.dumps([row["payload"].get(k) for k in ("headline", "findings", "actions")])):
        row = None  # a stored answer that slipped through with self-corrections is never served
    if row and any("kind" not in f for f in row["payload"].get("findings") or []):
        row = None  # written before findings had a kind (driver, concentration, threshold …): write it again
    if row and "opus" in INSIGHTS_MODEL and "Opus" not in str(row["payload"].get("model", "")):
        row = None  # written by the earlier model: write it again with Opus 5.5
    if row and (not refresh or row["data_version"] == version):
        return {**row["payload"], "id": row["id"], "stored": True,
                "data_changed": row["data_version"] != version,
                "refresh_result": "unchanged" if refresh else None}
    result = generate(p, tile, lang, skill)
    result["lang"] = lang
    result["id"] = store.save(p, key, version, result)
    return {**result, "stored": False, "data_changed": False, "refresh_result": "regenerated" if refresh else "new"}


# ---------------------------------------------------------------- chat suggestions


class Suggestions(BaseModel):
    questions: list[str] = Field(description="Questions the user can ask next, each under 70 characters")


SUGGEST_SYSTEM = """You suggest questions a finance user can ask a text-to-SQL assistant over the database described below.
Only suggest questions this database can answer with its tables, columns and values. Use the exact names of
products, regions, countries and dates that appear in the description. Vary them: a ranking, a breakdown with
a chart, a movement between two dates, a drill-down. Each question is short, specific and in English."""

_schema_cache: dict[str, Any] = {}


def schema_text() -> str:
    if "text" in _schema_cache and time.time() - _schema_cache["at"] < 600:
        return _schema_cache["text"]
    cols = data.q("""SELECT c.table_name, c.column_name, c.data_type,
                            col_description(format('%%I', c.table_name)::regclass, c.ordinal_position) cmt,
                            obj_description(format('%%I', c.table_name)::regclass) tcmt
                       FROM information_schema.columns c
                      WHERE c.table_schema='public' ORDER BY c.table_name, c.ordinal_position""")
    tables: dict[str, list[str]] = {}
    tcm: dict[str, str] = {}
    for c in cols:
        tables.setdefault(c["table_name"], []).append(c["column_name"] + (f" ({c['cmt']})" if c["cmt"] else ""))
        if c["tcmt"]:
            tcm[c["table_name"]] = c["tcmt"]
    f = data.filters()
    text = "\n".join(f"- {t}: {', '.join(cs)}" + (f". {tcm[t]}" if t in tcm else "") for t, cs in tables.items())
    text += (f"\nRegions: {', '.join(f['regions'])}. Products: {', '.join(f['products'])}. "
             f"Month-end snapshot dates: {', '.join(f['snapshots'])}.")
    _schema_cache.update(text=text, at=time.time())
    return text


def suggest(history: list[dict[str, str]], count: int = 4, lang: str = "en") -> dict[str, Any]:
    """Suggested questions, stored: the same conversation state on the same data is never generated twice."""
    history = [h for h in history if h.get("question")][-4:]
    import hashlib
    key = "s:" + hashlib.sha256(json.dumps([history, count, lang], sort_keys=True).encode()).hexdigest()[:32]
    version = data.data_version()
    hit = store.suggestion(key)
    if hit and hit["data_version"] == version and hit["payload"].get("questions"):
        return {**hit["payload"], "stored": True}
    out = _suggest(history, count, lang)
    if out["questions"]:
        store.suggestion_save(key, version, out)
    return {**out, "stored": False}


def warm_starters() -> None:
    """Generate the empty chat's starter questions ahead of the first visitor (after a data change)."""
    try:
        suggest([], 4)
        suggest([], 4, "ar")
    except Exception:  # noqa: BLE001
        pass


def _suggest(history: list[dict[str, str]], count: int = 4, lang: str = "en") -> dict[str, Any]:
    llm = get_llm_client(max_tokens=1024)
    if history:
        convo = "\n\n".join(
            f"Q: {h['question']}\nA: {(h.get('answer') or '')[:1500]}" for h in history)
        ask = (f"The conversation so far:\n{convo}\n\nSuggest {count} follow-up questions that build on the last answer: "
               "drill into what it showed, compare, explain a change, or chart it. Do not repeat a question already asked.")
        kind = "follow_up"
    else:
        ask = f"Suggest {count} good first questions for someone exploring this data."
        kind = "starter"
    out = invoke_with_structured_output(
        llm, [SystemMessage(content=SUGGEST_SYSTEM + (
            "\nWrite every question in Modern Standard Arabic as a Gulf bank's finance team would ask it; keep product, region "
            "and country names in Arabic too, and dates as 30 June 2026 in Arabic words with Western digits." if lang == "ar" else "")
            + "\n\nDatabase:\n" + schema_text()), HumanMessage(content=ask)], Suggestions)
    qs = [s.strip() for s in (out.questions if out else []) if s.strip()][:count]
    return {"kind": kind, "questions": qs}


def jsonable(o: Any) -> Any:
    return json.loads(json.dumps(o, default=lambda v: v.isoformat() if isinstance(v, (date, datetime)) else str(v)))
