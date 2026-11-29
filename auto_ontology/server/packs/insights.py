"""The Analyse pop-up of a pack dashboard tile: why it is flagged and what to do, written by the model from the tile's
own rows. The evidence is built in code from those rows (every figure formatted as the dashboard shows it); the model
may only quote figures that are in it, and every sentence is checked. An analysis is saved per tile, period and
filter, and written again only when the tile's rows have changed."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import time
from datetime import date, datetime, timezone
from typing import Any, Iterator

import psycopg
from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from auto_ontology.server import ai_budget, grounding, tenancy

from . import custom
from . import dashboards as D
from . import deck as DK
from . import tenantdb

router = APIRouter()

MAX_ROWS = 24

DDL = """
CREATE TABLE IF NOT EXISTS pack_tile_insight (
    id bigserial PRIMARY KEY,
    tenant_id text NOT NULL,
    scope text NOT NULL,
    data_version text NOT NULL,
    payload jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS pack_tile_insight_scope ON pack_tile_insight (tenant_id, scope, created_at DESC);
"""
_ready = False

# Model drafts per analysis: the first plus retries that name the ungrounded figures of the best draft so far.
MAX_ATTEMPTS = max(1, int(os.environ.get("AI_TILE_ANALYSIS_ATTEMPTS", "3")))
# How long a second request for an analysis that is being written waits for it before giving up with a "try again".
DEDUP_WAIT_S = float(os.environ.get("AI_DEDUP_WAIT_S", "90"))
BEING_WRITTEN = "This analysis is being written for someone else right now; try again in a moment."


def _conn() -> psycopg.Connection:
    from psycopg.rows import dict_row

    return psycopg.connect(tenancy._dsn(tenancy.DB), autocommit=True, row_factory=dict_row)


def _ensure() -> None:
    global _ready
    if not _ready:
        with _conn() as c:
            c.execute(DDL)
        _ready = True


# ----------------------------------------------------------------------------------------------- evidence


def _d(iso: Any) -> str:
    try:
        return date.fromisoformat(str(iso)[:10]).strftime("%-d %b %Y")
    except ValueError:
        return str(iso)


def _label(r: dict[str, Any]) -> str:
    parts = [str(r[k]) for k in ("label", "series", "row", "step", "target", "title") if r.get(k) not in (None, "")]
    if r.get("x") not in (None, ""):
        parts.append(DK.month(r["x"]))
    if r.get("col") not in (None, ""):
        parts.append(DK.month(r["col"]))
    return " · ".join(parts)


def _against(r: dict[str, Any], tile: dict[str, Any]) -> str | None:
    """What a row's ``prev`` is: the tile's ``prev_label`` (budget, target, peer median …), a headline figure's own
    ``vs``, or None when it is the previous period."""
    return tile.get("prev_label") or r.get("vs") or None


#: the window a driver analysis opens on (``DriverAnalysis`` in packs/charts.tsx): its analysis leads with it
DRIVER_WINDOW = "12 months"


def _t_crit(n: int) -> float:
    """The two-sided 5% critical t for n observations (n − 2 degrees of freedom), as ``tCrit`` in packs/charts.tsx."""
    for top, t in ((4, 4.3), (5, 3.18), (6, 2.78), (8, 2.45), (12, 2.23), (24, 2.07)):
        if n <= top:
            return t
    return 2.03


def _driver_sentence(r: dict[str, Any]) -> str:
    """A driver analysis row as the chart shows it: the driver, the window, the lag, r and its t-test; or the driver
    model's sensitivity. Without this the rows read "Value: 0.91", with no driver and no window."""
    v = r.get("value")
    if r.get("kind") == "sens":
        return f"Driver model sensitivity (all months), {r.get('driver')}: {DK.fmt(v, 'number2')} for a rise of one standard deviation"
    lag = int(r.get("lag") or 0)
    when = "same month" if not lag else f"driver {lag} month{'s' if lag > 1 else ''} ahead"
    n, t = int(r.get("n") or 0), r.get("t")
    sig = isinstance(t, (int, float)) and abs(t) >= _t_crit(n)
    test = f"n {n}, t {DK.fmt(t, 'number2')}, {'significant' if sig else 'not significant'} at 5%" if isinstance(t, (int, float)) else f"n {n}"
    return f"{r.get('window')} window, {r.get('driver')}: correlation {'+' if (v or 0) > 0 else ''}{DK.fmt(v, 'number2')} ({when}; {test})"


def _model_sentence(r: dict[str, Any]) -> str:
    """A model health row as the chart shows it: the deployed model's engine, its back-test accuracy and WAPE, and the
    best other candidate. Without this the rows read "Group EBITDA: —" (no ``value``) and the analysis said no model
    had a back-test score."""
    acc, wape, n = r.get("accuracy"), r.get("wape"), r.get("n")
    text = f"{r.get('label')}: deployed model {r.get('engine')}"
    text += f", back-test accuracy {DK.fmt(acc, 'number1')}%" if isinstance(acc, (int, float)) else ", no back-test score"
    if isinstance(wape, (int, float)):
        text += f" (WAPE {DK.fmt(wape, 'number2')}%" + (f", {int(n)} origins)" if isinstance(n, (int, float)) else ")")
    if r.get("best_engine") and isinstance(r.get("best_accuracy"), (int, float)):
        text += f"; best other candidate {r['best_engine']} at {DK.fmt(r['best_accuracy'], 'number1')}%"
    return text


def _row_sentence(r: dict[str, Any], tile: dict[str, Any]) -> str:
    if tile.get("type") == "driver_analysis" and r.get("driver"):
        return _driver_sentence(r)
    if tile.get("type") == "model_health" and r.get("engine"):
        return _model_sentence(r)
    if tile.get("ai_kv"):
        # a tile of several kinds of rows (parts) read for one metric: every column by its name
        def val(k: str, v: Any) -> Any:
            if k in ("vs_plan", "vs_prior") and isinstance(v, (int, float)):
                return DK.fmt(v, "pct")
            return DK.fmt(v, "number2") if isinstance(v, float) else v

        return "; ".join(f"{k.replace('_', ' ')}: {val(k, v)}" for k, v in r.items() if k not in ("o",))
    if "value" not in r and isinstance(r.get("actual"), (int, float)):
        # a bullet tile's row is actual against plan (or target, budget): read as value and comparison, never as an
        # empty "—" (screen audit 20 Nov 2026: "Field A: — USD/boe" made Home's lead card say no values were shown)
        ref = next((k for k in ("plan", "target", "budget") if isinstance(r.get(k), (int, float))), None)
        r = {**r, "value": r["actual"], **({"prev": r[ref], "vs": r.get("vs") or ref} if ref else {})}
    f = r.get("format") or tile.get("format")
    cols = tile.get("columns") or []
    if cols:
        return "; ".join(f"{c['label']}: {DK.fmt(r.get(c['key']), c.get('format')) if c.get('format') not in (None, 'text', 'date') else r.get(c['key'])}"
                         for c in cols if r.get(c["key"]) is not None)
    unit = f" {r['unit']}" if r.get("unit") and f not in ("money", "money2", "pct", "pct2") else ""
    text = f"{_label(r) or 'Value'}: {DK.fmt(r.get('value'), f)}{unit}"
    v, p = r.get("value"), r.get("prev")
    against = _against(r, tile)
    if isinstance(v, (int, float)) and isinstance(p, (int, float)) and against:
        # a comparison with something other than the previous period: said as "higher / lower than the <what>"
        text += f" (the {against} is {DK.fmt(p, f)}{unit}"
        if f in ("pct", "pct2"):
            text += f"; {abs(v - p) * 100:.1f} pp {'higher than' if v > p else 'lower than' if v < p else 'level with'} the {against})"
        elif p:
            ch = v / p - 1 if p > 0 else None
            text += (f"; {abs(ch) * 100:.1f}% {'higher than' if ch > 0 else 'lower than' if ch < 0 else 'level with'} the {against})"
                     if ch is not None else ")")
        else:
            text += ")"
    elif isinstance(v, (int, float)) and isinstance(p, (int, float)):
        text += f" (previous period {DK.fmt(p, f)}{unit}"
        if f in ("pct", "pct2"):
            text += f", {abs(v - p) * 100:.1f} pp {'higher' if v > p else 'lower' if v < p else 'unchanged'})"
        elif p:
            ch = v / p - 1
            text += f", {'up' if ch > 0 else 'down' if ch < 0 else 'unchanged'} {abs(ch) * 100:.1f}%)"
        else:
            text += ")"
    if r.get("detail"):
        text += f". {r['detail']}"
    return text


def _rows_for(tile: dict[str, Any]) -> list[dict[str, Any]]:
    rows = tile.get("rows") or []
    if tile.get("type") == "driver_analysis":
        # the window the chart opens on first, then the model's sensitivity, then the other windows: every row fits
        # (the general limit cut the 12-month window and the sensitivity, and the analysis quoted the 6-month r)
        lead = [r for r in rows if r.get("kind") == "corr" and r.get("window") == DRIVER_WINDOW]
        sens = [r for r in rows if r.get("kind") == "sens"]
        rest = [r for r in rows if r.get("kind") == "corr" and r.get("window") != DRIVER_WINDOW]
        return (lead + sens + rest)[: int(tile.get("ai_max_rows") or 3 * MAX_ROWS)]
    if tile["type"] in ("line", "stacked") and len(rows) > MAX_ROWS:
        xs = sorted({str(r.get("x")) for r in rows})[-6:]
        keep = [r for r in rows if str(r.get("x")) in xs]
        # a series that has no point in the last six months (closed actuals before a forecast) keeps its last
        # three points, so the evidence never reads as if the series were missing
        seen = {str(r.get("series")) for r in keep}
        for name in dict.fromkeys(str(r.get("series")) for r in rows):
            if name not in seen:
                own = sorted((r for r in rows if str(r.get("series")) == name), key=lambda r: str(r.get("x")))
                keep = own[-3:] + keep
        rows = keep
    return rows[: int(tile.get("ai_max_rows") or MAX_ROWS)]


_TYPE_WORDS = {"line": "a line chart over months", "stacked": "a stacked chart over months",
               "bars": "a bar chart, one bar per item", "columns": "a column chart, one column per item",
               "donut": "a donut chart of shares of a total", "kpis": "a row of headline figures",
               "table": "a table", "exceptions": "a list of findings sorted by risk, each with its amount and a "
                                                 "suggested fix for a person to decide", "waterfall": "a bridge (waterfall) from a start to an end figure",
               "sankey": "a Sankey of the income statement: each row is a flow from a source to a target with its "
                         "value (revenue accounts into revenue, costs out, what is left on to EBITDA and net income)",
               "boxplot": "box plots, one per metric: the industry's P10, P25, median, P75 and P90, and the company's "
                          "own value against them (better says which direction is favourable)",
               "heatmap": "a heat map", "pareto": "a Pareto chart of causes",
               "driver_analysis": "a driver analysis: per driver its correlation with the metric (Pearson r at the "
                                  "best lag of 0-2 months, with a 5% t-test) and the driver model's sensitivity",
               "burn_down": "a budget burn-down: per budget code its budget, spend, commitments, spend pace and when "
                            "the budget runs out, over the code's own window (a project's planned start to end, an "
                            "opex code's calendar year)",
               "project_progress": "a table of projects: spend against physical completion",
               "contingency_pool": "the contingency pool per entity: approved, used, pending and balance against "
                                   "its minimum reserve"}


def _series(tile: dict[str, Any]) -> list[str]:
    """The series a line tile draws, in the tile's order."""
    names = [str(n) for n in (tile.get("order") or [])]
    for r in tile.get("rows") or []:
        if r.get("series") not in (None, "") and str(r["series"]) not in names:
            names.append(str(r["series"]))
    return [n for n in names if any(str(r.get("series")) == n for r in tile.get("rows") or [])]


def reading(tile: dict[str, Any]) -> str:
    """How to read the tile: its type, what each series and the comparison (``prev``) mean, and its subtitle, so the
    model never calls a budget tick "the previous period" or says a drawn series is missing."""
    parts = [f"The tile is {_TYPE_WORDS.get(tile.get('type', ''), tile.get('type') or 'a chart')}."]
    if tile.get("subtitle"):
        parts.append(f"Its subtitle reads: {str(tile['subtitle']).rstrip('.')}.")
    names = _series(tile) if tile.get("type") in ("line", "stacked") else []
    if names:
        spans = []
        for n in names:
            xs = sorted(str(r.get("x")) for r in tile.get("rows") or [] if str(r.get("series")) == n)
            spans.append(f"{n} ({DK.month(xs[0])} to {DK.month(xs[-1])})" if xs and xs[0] != xs[-1] else
                         f"{n} ({DK.month(xs[0])})" if xs else n)
        parts.append("It draws these series, all present: " + "; ".join(spans) + ".")
        dashed = [d for d in tile.get("dashed") or [] if d in names]
        if dashed:
            parts.append(f"Drawn dashed: {', '.join(dashed)}.")
    if tile.get("prev_label"):
        parts.append(f"Each item's comparison figure is the {tile['prev_label']} (drawn as a tick), "
                     "not the previous period and not last year.")
    elif tile.get("type") == "kpis":
        vs = sorted({str(r["vs"]) for r in tile.get("rows") or [] if r.get("vs")})
        if vs:
            parts.append(f"Headline figures are compared with the {' or '.join(vs)} where the figures say so.")
    cols = [c.get("label") for c in tile.get("columns") or [] if c.get("label")]
    if cols:
        parts.append(f"Its columns are: {', '.join(cols)}.")
    if tile.get("type") == "driver_analysis":
        parts.append(f"Each driver has its strongest correlation per window (6, 12, 24 months and all months); the "
                     f"chart opens on the {DRIVER_WINDOW} window, so lead with it, name the driver of every figure and "
                     "say the window whenever a figure is from another one. Correlation is not cause.")
    return " ".join(parts)


def _facts(tile: dict[str, Any]) -> tuple[str, list[str]]:
    """The code-written headline and facts of a tile. A tile whose comparison is not the previous period (a budget,
    target or peer-median tick; a headline figure "vs budget") is said as "higher / lower than the <what>"; any other
    tile keeps the deck's story."""
    rows = [r for r in tile.get("rows") or [] if isinstance(r.get("value"), (int, float))
            and isinstance(r.get("prev"), (int, float)) and _against(r, tile)]
    if not rows:
        story = DK.story_for(tile, "")
        return (story.title if story.facts else ""), list(story.facts)
    f0 = tile.get("format")
    moves = []
    for r in rows:
        f = r.get("format") or f0
        v, p = float(r["value"]), float(r["prev"])
        if f in ("pct", "pct2"):
            size, gap = abs(v - p), f"{abs(v - p) * 100:.1f} pp"
        elif p > 0:
            size, gap = abs(v / p - 1), f"{abs(v / p - 1) * 100:.1f}%"
        else:
            continue
        good = (v >= p) == (r.get("better", tile.get("better", "up")) != "down")
        word = "higher than" if v > p else "lower than" if v < p else "level with"
        label = r.get("label") or _label(r) or "Value"
        text = (f"{label} is {gap} {word} the {_against(r, tile)} ({DK.fmt(v, f)} against {DK.fmt(p, f)})"
                if v != p else f"{label} is level with the {_against(r, tile)} at {DK.fmt(v, f)}")
        moves.append((good, -size, text))
    if not moves:
        story = DK.story_for(tile, "")
        return (story.title if story.facts else ""), list(story.facts)
    moves.sort()
    facts = [m[2] for m in moves[:6]]
    return facts[0], facts


def _plain_row(r: dict[str, Any], formats: dict[str, str]) -> str:
    parts = []
    for k, v in r.items():
        if v is None:
            continue
        f = formats.get(k)
        text = DK.fmt(v, f) if f and f not in ("text", "date") else (DK.fmt(v) if isinstance(v, float) else str(v))
        parts.append(f"{k.replace('_', ' ')}: {text}")
    return "; ".join(parts)


def extra_evidence(tenant: tenancy.Tenant, raw_tile: dict[str, Any] | None, values: dict[str, Any],
                   pack: dict[str, Any] | None = None) -> list[dict[str, str]]:
    """A tile's own evidence queries (`evidence:` in the pack: title, sql, formats, calc), e.g. why a figure moved."""
    out = []
    for ev in (raw_tile or {}).get("evidence", []):
        try:
            rows = tenantdb.query(tenant.catalog_database, D.render(D.with_shared(pack or {}, ev["sql"]), values))[:MAX_ROWS]
        except Exception:  # noqa: BLE001 — evidence that cannot be read is left out
            continue
        if rows:
            out.append({"title": ev["title"], "text": " ".join(_plain_row(r, ev.get("formats") or {}) + "." for r in rows),
                        "source": ", ".join(D._sources(ev["sql"])), "calc": ev.get("calc", "")})
    return out


_LAST_YEAR = ("last year", "prior year", "previous year", "same period")


def scope_text(w: dict[str, Any], tile: dict[str, Any], division_label: str) -> str:
    """The period an analysis covers, as the tile compares it. The window of the previous period is named only when
    the tile's figures are compared with it: a tile compared with a budget, target or peer median (or not compared
    at all) is about the current period only, so the model never reads last year's dates as the analysed period."""
    head = f"This analysis covers {division_label}"
    if not w.get("cur_start"):
        return head + "."
    cur = f"{_d(w.get('cur_start'))} – {_d(w.get('cur_end'))}"
    rows = tile.get("rows") or []
    against = tile.get("prev_label") or next((r["vs"] for r in rows if r.get("vs")), None)
    compared = any(isinstance(r.get("prev"), (int, float)) for r in rows)
    if against and not any(x in str(against).lower() for x in _LAST_YEAR):
        return f"{head}, for {cur}. Each figure is compared with the {against} for the same period, not with last year."
    if not compared or not w.get("prev_start"):
        return f"{head}, for {cur}."
    return f"{head}. It compares {cur} with {_d(w.get('prev_start'))} – {_d(w.get('prev_end'))}."


def evidence(dash: dict[str, Any], tile: dict[str, Any], division_label: str) -> list[dict[str, str]]:
    w = dash.get("windows") or {}
    sources = ", ".join(s.get("label") or s.get("table", "") for s in tile.get("source_labels") or []) or ", ".join(tile.get("sources") or [])
    paras = [{
        "title": "Scope and period",
        "text": scope_text(w, tile, division_label),
        "source": "The dashboard's period and filters",
        "calc": "",
    }]
    paras.append({"title": "Reading the tile", "text": reading(tile), "source": "The tile's own layout", "calc": ""})
    _, facts = _facts(tile)
    if facts:
        against = tile.get("prev_label") or next((r["vs"] for r in tile.get("rows") or [] if r.get("vs")), None)
        calc = (f"Gap = value ÷ {against} − 1 (percentages: the difference in pp)" if against
                else "Change = this period ÷ previous period − 1; shares = item ÷ total")
        paras.append({"title": "What stands out", "text": " ".join(x.rstrip(".") + "." for x in facts),
                      "source": sources, "calc": calc})
    rows = _rows_for(tile)
    if rows:
        paras.append({"title": tile.get("title") or "The figures", "text": " ".join(_row_sentence(r, tile).rstrip(".") + "." for r in rows),
                      "source": sources, "calc": ""})
    if tile.get("target_metric"):
        for t in dash.get("targets") or []:
            if t["metric_id"] == tile["target_metric"]:
                paras.append({"title": "Target", "text": f"{'At most' if t['direction'] == 'at_most' else 'At least'} "
                              f"{t['target_value']} {t['unit']}, for {t['applies_to']}, set by {t['set_by']}. {t.get('note') or ''}".strip(),
                              "source": "Policy targets", "calc": ""})
    for g in dash.get("glossary") or []:
        if g["metric_id"] in (tile.get("metrics") or []):
            calc = f"{g['numerator']}" + (f" ÷ {g['denominator']}" if g.get("denominator") else "") if g.get("numerator") else ""
            paras.append({"title": f"Definition: {g['metric_name']}", "text": (g.get("notes") or f"Measured in {g.get('unit')}, per {g.get('grain')}.").strip(),
                          "source": f"Metric definition, owner {g.get('owner')}", "calc": calc})
    return paras


def evidence_text(paras: list[dict[str, str]]) -> str:
    return "\n".join(f"{p['title']}: {p['text']}" + (f" ({p['calc']})" if p.get("calc") else "") for p in paras)


def facts_text(paras: list[dict[str, str]]) -> str:
    """The evidence without its calculation notes: what a figure may be grounded in."""
    return "\n".join(f"{p['title']}: {p['text']}" for p in paras)


def check_evidence(paras: list[dict[str, str]], tile: dict[str, Any] | None = None) -> grounding.Evidence:
    """The strict figure check's evidence: the facts, and the number of items each paragraph lists (the tile's rows,
    an evidence query's rows): counts the text may say ("all eight names")."""
    counts = {len(_rows_for(tile))} if tile and tile.get("rows") else set()
    for p in paras:
        if p["title"] not in ("Scope and period", "Target", "Reading the tile") and not p["title"].startswith("Definition"):
            counts |= grounding.list_counts(p["text"])
    return grounding.Evidence(facts_text(paras), counts=counts)


def fallback_headline(tile: dict[str, Any]) -> str:
    """The code-written headline (the tile's story title, figures formatted from its rows)."""
    return _facts(tile)[0]


def grade(payload: dict[str, Any], ev: grounding.Evidence, fallback: str = "") -> dict[str, Any]:
    """Check every sentence of an analysis against the evidence. A headline that is not grounded is replaced by the
    code-written one when that is grounded; otherwise it is flagged like any other sentence. Returns the payload with
    each sentence's flag, ``headline_grounded`` and the summary ``grounding``."""

    def g(text: str) -> dict[str, Any]:
        bad = grounding.ungrounded(text, ev)
        return {"text": text, "grounded": not bad, "ungrounded_numbers": bad}

    head = g(payload["headline"]["text"])
    head["written_by"] = payload["headline"].get("written_by", "model")
    if not head["grounded"] and fallback and grounding.grounded(fallback, ev):
        head = {**g(fallback), "written_by": "code", "model_text": head["text"], "model_ungrounded_numbers": head["ungrounded_numbers"]}
    findings = [{**f, **g(f["text"])} for f in payload["findings"]]
    actions = [{**a, **g(a["text"])} for a in payload["actions"]]
    misses = sorted(dict.fromkeys(n for x in [head, *findings, *actions] for n in x["ungrounded_numbers"]))
    return {**payload, "headline": head, "findings": findings, "actions": actions, "headline_grounded": head["grounded"],
            "grounding": {**(payload.get("grounding") or {}), "grounded": not misses, "ungrounded_numbers": misses,
                          "headline_fallback": head["written_by"] == "code"}}


# ----------------------------------------------------------------------------------------------- the quality gate

_TERMS = {"budget": ("budget",), "actual": ("actual",), "forecast": ("forecast",), "target": ("target",),
          "plan": ("plan", "budget"), "last year": ("last year", "prior year")}
_TERM = r"(budgets?|actuals?|forecasts?|targets?|plan|last year|prior year)"
_ENDS = r"(?=\s*(?:[.,;:)]|$|\s(?:is|are|was|were|to|for|on|in|shown|available|given|against|here|yet)\b))"
_MISSING = [
    re.compile(rf"\bno {_TERM}(?: (?:comparison|figures?|data|line|series|months?|values?))?{_ENDS}", re.I),
    re.compile(rf"\bwithout (?:a |an |any |the )?{_TERM}(?: (?:comparison|figures?|data|line|series))?{_ENDS}", re.I),
    re.compile(rf"\b{_TERM}(?: (?:comparison|figures?|data|line|series|months?))? (?:is|are) (?:missing|absent|"
               r"not (?:shown|available|drawn|included|given)|unavailable)\b", re.I),
]
_ONLY = [re.compile(rf"\b{_TERM}(?: months| figures| values| data)? only\b", re.I),
         re.compile(rf"\b(?:shows?|has|contains|covers|draws?|includes?) only (?:the )?{_TERM}", re.I)]
_YEAR = re.compile(r"\b(?:same period last year|last year|prior year|previous year|a year (?:ago|earlier)|"
                   r"year[- ]on[- ]year|yoy)\b", re.I)
_PERIOD = re.compile(r"\b(?:previous|prior|last) (?:period|quarter|month)\b", re.I)
_DANGLING = re.compile(r"(?:[,:;–—-]|\b(?:and|or|but|to|the|of|by|with|a|an|for|in|on|at|from|than|vs|as|is|are|"
                       r"which|that|while|because))\s*$", re.I)
_FINAL = re.compile(r"[.!?)\"”’…؟۔%]\s*$")
# garbled prose the deterministic check rejects: a comparative piled on "only slightly" ("112.1% less only
# slightly"), a colon or dash that closes a clause with nothing after it, a word said twice, an unbalanced bracket,
# a size adverb ("slightly", "marginally") next to a large share, and a share above 100% said to be "less"
_PILED = re.compile(r"\b(?:more|less|higher|lower|above|below|over|under)\s+only\s+(?:slightly|marginally|a little)\b", re.I)
_COLON_END = re.compile(r"[:;–—]\s*[.!?]?\s*$")
_TWICE = re.compile(r"\b([a-z]{2,})\s+\1\b", re.I)
_PCT = r"(\d+(?:[.,]\d+)?)\s?%"
# a share that is a change ("by 31%", "31% higher"), not a level ("a margin of 41%")
_CHG = (rf"(?:\b(?:by|up|down)\s+[−-]?{_PCT}|[−-]?{_PCT}\s+(?:more|less|higher|lower|above|below|over|under)\b)")
_SLIGHT = r"\b(?:slightly|marginally|a little|barely)\b"
_SMALL_NEAR = [re.compile(rf"{_SLIGHT}(?:\W+\w+){{0,4}}?\W+{_CHG}", re.I),
               re.compile(rf"{_CHG}(?:\W+\w+){{0,4}}?\W+{_SLIGHT}", re.I)]
_LESS = re.compile(rf"{_PCT}\s+(?:less|fewer|lower|below|under)\b", re.I)


def garbled(text: str) -> list[str]:
    """Why a sentence does not read as a sentence (empty when it does). Deterministic; no model."""
    t = text.strip()
    if not t:
        return []
    out: list[str] = []
    if _PILED.search(t):
        out.append('piles a comparison on "only slightly"')
    if _COLON_END.search(t):
        out.append("ends on a colon or dash with nothing after it")
    m = _TWICE.search(t)
    if m and m.group(1).lower() not in ("that", "had", "is"):
        out.append(f'says "{m.group(1)}" twice')
    if t.count("(") != t.count(")") or t.count("[") != t.count("]") or t.count('"') % 2:
        out.append("has an unbalanced bracket or quote")
    for rx in _SMALL_NEAR:
        for mm in rx.finditer(t):
            share = next(g for g in mm.groups() if g)
            if float(share.replace(",", ".")) >= 25:
                out.append(f"calls a change of {share}% slight")
                break
    for mm in _LESS.finditer(t):
        if float(mm.group(1).replace(",", ".")) > 100:
            out.append(f"says {mm.group(1)}% less, which is more than all of it")
    return list(dict.fromkeys(out))


def _key(term: str) -> str:
    t = term.lower()
    return "last year" if t in ("last year", "prior year") else t.rstrip("s") if t != "plan" else t


def _tile_text(tile: dict[str, Any]) -> str:
    """Everything the tile says it shows, in lower case: title, subtitle, series, comparison and columns."""
    bits = [tile.get("title"), tile.get("subtitle"), tile.get("prev_label"), *(tile.get("order") or []),
            *(c.get("label") for c in tile.get("columns") or [])]
    for r in tile.get("rows") or []:
        bits += [r.get("series"), r.get("vs")]
    return " ".join(str(b) for b in bits if b).lower()


def contradictions(text: str, tile: dict[str, Any]) -> list[str]:
    """The claims of one sentence that the tile's own metadata contradicts: a series or comparison said to be missing
    that the tile draws; "<series> only" on a tile with more; "last year" or "previous period" for a comparison the
    tile labels otherwise (budget, target, peer median); a sentence cut off mid-way. Deterministic keyword checks."""
    out: list[str] = []
    shown = _tile_text(tile)
    has = lambda term: any(w in shown for w in _TERMS[_key(term)])  # noqa: E731
    for rx in _MISSING:
        for m in rx.finditer(text):
            if has(m.group(1)):
                out.append(f"says there is no {m.group(1).lower()}, but the tile shows it")
    many = len(_series(tile)) > 1 or bool(tile.get("prev_label"))
    for rx in _ONLY:
        for m in rx.finditer(text):
            if many:
                out.append(f"says the tile shows only {m.group(1).lower()}, but it shows more")
    against = tile.get("prev_label")
    if against and not any(w in str(against).lower() for w in ("last year", "prior year")):
        if _YEAR.search(text) and "last year" not in shown and "prior year" not in shown:
            out.append(f"compares with last year, but the comparison is the {against}")
        if _PERIOD.search(text):
            out.append(f"compares with the previous period, but the comparison is the {against}")
    if _DANGLING.search(text.strip()):
        out.append("the sentence is cut off")
    out += garbled(text)
    return list(dict.fromkeys(out))


def quality_problems(headline: str, findings: list[str], actions: list[str], tile: dict[str, Any]) -> dict[str, list[str]]:
    """Each sentence's contradictions (see ``contradictions``); a finding must also end with final punctuation (a
    headline and an action may be written without a full stop). Keyed by the sentence, only those with problems."""
    out: dict[str, list[str]] = {}
    for kind, text in [("headline", headline), *(("finding", x) for x in findings), *(("action", x) for x in actions)]:
        bad = contradictions(text, tile)
        if kind == "finding" and text.strip() and not _FINAL.search(text) and "the sentence is cut off" not in bad:
            bad.append("the sentence is cut off")
        if bad:
            out[text] = bad
    return out


# ----------------------------------------------------------------------------------------------- the model


class Finding(BaseModel):
    title: str = Field(description="2-4 words, no numbers")
    text: str = Field(description="At most 28 words: the fact with its comparison (previous period, target or the rest), "
                                  "then why it matters. Figures copied exactly from the evidence")
    severity: str = Field(description="high, medium or low")


class Action(BaseModel):
    action: str = Field(description="Imperative, at most 18 words: what to decide or check, on which name")
    owner: str = Field(description="The team that acts, 1-3 words, e.g. Operations, Finance, Maintenance, Commercial, HSE, Supply chain")


class Insight(BaseModel):
    headline: str = Field(description="At most 16 words, a full sentence with a verb: the so-what first, with its figure and comparison")
    findings: list[Finding] = Field(description="Exactly 3 findings, most material first")
    actions: list[Action] = Field(description="2 or 3 concrete actions, each with one owner")


SYSTEM = """You are a senior analyst writing for the management team of {org}, who have ten seconds.
{brief}
You explain one dashboard tile: what stands out, why it matters and what to do. Use ONLY the evidence.
Rules:
- Every number you write must appear in the evidence exactly as written there. Never compute, round or estimate new numbers.
- Keep each figure's unit, scale and direction as the evidence gives them. Write counts and multiples in words
  ("two sites", "double", "three times", "four in ten") only when the evidence states them.
- Be short and concrete: name the site, product, unit or cause. No filler, no hedging.
- Lead with the so-what. Every figure has its comparison: the previous period, a target or the rest of the list.
- Judge materiality honestly: when nothing moved materially, say so instead of making it sound dramatic.
- Say each figure once; findings add new facts and do not restate the headline.
- Say the direction in words and drop the sign ("fell by 4.2%", never "fell −4.2%").
- Every action follows from a finding and names what to decide or check. One owner per action, never "management".
- No filler ("it is worth noting", "notably", "significantly", "may potentially", "overall").
- Write only the final text. Never mention the evidence, these rules or your own process."""


def _llm_and_tools() -> tuple[Any, Any, Any]:
    from auto_ontology.server.ecl_dashboard import insights as E  # noqa: PLC0415 (same grounding check and model)
    from auto_ontology.utils.llm_invoke import get_llm_client, invoke_with_structured_output  # noqa: PLC0415

    return get_llm_client(model=E.INSIGHTS_MODEL, max_tokens=2048), invoke_with_structured_output, E


def generate(tenant: tenancy.Tenant, dash: dict[str, Any], tile: dict[str, Any], division_label: str,
             lang: str = "en", skill: str = "", extra: list[dict[str, str]] | None = None) -> dict[str, Any]:
    paras = evidence(dash, tile, division_label) + list(extra or [])
    ev = evidence_text(paras)
    llm, invoke, E = _llm_and_tools()
    system = SYSTEM.format(org=tenant.display_name, brief=(tenant.domain_brief or "").strip()[:800])
    # the module's own guidance for analysing its tiles (modules/<id>/prompts/analysis.md, analysis_ar.md)
    module = dash.get("module")
    guide = guide_ar = ""
    try:
        from modules._platform import registry  # noqa: PLC0415

        from . import library  # noqa: PLC0415

        m = registry.get(module) if module else None
        if m is not None:
            p, pa = m.path / "prompts" / "analysis.md", m.path / "prompts" / "analysis_ar.md"
            # the organisation's own version of a prompt (Admin → Prompts) wins over the shipped one
            guide = library.prompt_text(tenant.tenant_id, f"{module}/analysis", p.read_text().strip() if p.exists() else "")
            guide_ar = library.prompt_text(tenant.tenant_id, f"{module}/analysis_ar", pa.read_text().strip() if pa.exists() else "")
    except ImportError:
        pass
    if guide:
        system += "\n" + guide
    if lang == "ar" and guide_ar:
        system += "\n" + guide_ar
    if lang == "ar":
        system += """
- Write the headline, the finding titles and texts, the actions and the owners in Modern Standard Arabic, as a Gulf
  company's management papers do. Keep every figure exactly as the evidence writes it (Western digits, $, M or B, %
  with one decimal, dates as written); the app shows them in Arabic numerals."""
    from . import library  # noqa: PLC0415

    org_skill = library.content_for(tenant.tenant_id, "tile_analysis")
    if org_skill:
        # the organisation's content skill for this tool (Admin → Tools); a reader's own skill below refines it
        system += "\n\nORGANISATION STYLE (the tile analysis skill; the rules above win where they conflict):\n" + org_skill
    if skill:
        # the reader's AI Insights skill (Personalisation): audience, emphasis and voice; the rules above still hold
        system += "\n\nHOUSE STYLE (the AI Insights skill; the rules above win where they conflict):\n" + skill
    messages = [SystemMessage(content=system), HumanMessage(content=(
        f"Dashboard: {dash.get('title')}. Tile: {tile.get('title') or 'Headline figures'}.\n\nEvidence:\n{ev}\n\n"
        "Write the headline, three findings and the actions."))]
    started = time.time()
    out = invoke(llm, messages, Insight)
    if out is None:
        raise RuntimeError("The language model gave no usable answer")

    def all_text(o: Insight) -> str:
        return " ".join([o.headline] + [x.text for x in o.findings] + [a.action for a in o.actions])

    check_ev = check_evidence(paras, tile)

    def misses_of(o: Insight) -> list[str]:
        return grounding.ungrounded(all_text(o), check_ev)

    def quality_of(o: Insight) -> dict[str, list[str]]:
        return quality_problems(o.headline, [x.text for x in o.findings[:3]], [a.action for a in o.actions[:3]], tile)

    def worse(m: list[str], q: dict[str, list[str]], than_m: list[str], than_q: dict[str, list[str]]) -> bool:
        # a contradiction of the tile weighs more than an ungrounded figure
        return (len(q), len(m)) >= (len(than_q), len(than_m))

    # Up to two more attempts, each naming the problems of the best draft so far; a retry replaces it only when it
    # is better (fewer contradictions of the tile, then fewer ungrounded figures), so a worse retry never overwrites
    # a better draft.
    attempts = 1
    best, best_misses, best_meta, best_q = out, misses_of(out), bool(E._META.search(all_text(out))), quality_of(out)
    while attempts < MAX_ATTEMPTS and (best_misses or best_meta or best_q):
        attempts += 1
        problems = []
        if best_misses:
            problems.append("These numbers are not in the evidence: " + ", ".join(best_misses)
                            + " (do not add, subtract or combine figures; quote them as written, with their unit, "
                              "scale and direction).")
        if best_meta:
            problems.append("The text talks about corrections or the evidence itself; write only the final analysis.")
        for text, bad in best_q.items():
            problems.append(f'"{text}" {"; ".join(bad)} (read "Reading the tile"; write complete sentences).')
        try:
            retry = invoke(llm, messages[:2] + [HumanMessage(content="Avoid these problems from an earlier draft: " + " ".join(problems))], Insight)
        except ai_budget.AIGateError:
            break  # over the limit or busy: keep the best draft so far (its misses stay flagged)
        if retry is None or E._META.search(all_text(retry)):
            continue
        m, q = misses_of(retry), quality_of(retry)
        if best_meta or not worse(m, q, best_misses, best_q):
            best, best_misses, best_meta, best_q = retry, m, False, q
    out = best

    sev = lambda s: s.lower() if s.lower() in ("high", "medium", "low") else "medium"  # noqa: E731
    # what still contradicts the tile after the attempts is never shown: a headline is replaced by the code-written
    # one, a finding or action is left out; what was left out is kept in "quality"
    rejected = [{"text": t, "problems": b} for t, b in best_q.items()]
    headline = out.headline
    if out.headline in best_q:
        headline = fallback_headline(tile) or headline
    draft = {
        "headline": {"text": headline, **({"written_by": "code"} if headline != out.headline else {})},
        "findings": [{"title": x.title, "severity": sev(x.severity), "text": x.text} for x in out.findings[:3]
                     if x.text not in best_q],
        "actions": [{"owner": a.owner.strip()[:30], "text": a.action} for a in out.actions[:3] if a.action not in best_q],
        "quality": {"passed": not best_q, "rejected": rejected},
        "evidence": paras,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "seconds": round(time.time() - started, 1),
        "attempts": attempts,
        "model": E._model_label(llm),
        "grounding": {"attempts": attempts},
    }
    # what still is not grounded after the attempts is never shown as grounded: the headline falls back to the
    # code-written one, every other sentence carries its flag
    return grade(draft, check_ev, fallback_headline(tile))


def _shape(tile: dict[str, Any]) -> str:
    """What the tile draws, apart from its figures: type, title, subtitle, series, comparison label and columns."""
    shape = {k: tile.get(k) for k in ("type", "title", "subtitle", "prev_label", "order", "dashed", "format")}
    shape["series"] = _series(tile)
    shape["columns"] = [(c.get("key"), c.get("label"), c.get("format")) for c in tile.get("columns") or []]
    shape["vs"] = sorted({str(r["vs"]) for r in tile.get("rows") or [] if r.get("vs")})
    if tile.get("type") == "driver_analysis":
        # the evidence names driver, window and test since 26 Nov 2026: analyses written before are written once more
        shape["evidence"] = "drivers-named-1"
    if tile.get("type") == "model_health":  # the evidence reads the accuracy since 26 Nov 2026: written once more
        shape["evidence"] = "model-health-1"
    return hashlib.sha256(json.dumps(shape, sort_keys=True, default=str).encode()).hexdigest()[:8]


def _version(tile: dict[str, Any]) -> str:
    """``<shape>.<rows>``: a saved analysis is stale when the tile's figures change, and is written again (without a
    refresh) when the tile's shape changes, since it may describe series or comparisons the tile no longer has."""
    rows = hashlib.sha256(json.dumps(tile.get("rows") or [], sort_keys=True, default=str).encode()).hexdigest()[:16]
    return f"{_shape(tile)}.{rows}"


def _same_shape(stored_version: str, version: str) -> bool:
    """A version saved before the shape was part of it (no "<shape>.") never matches: it is written again once."""
    return "." in stored_version and stored_version.split(".", 1)[0] == version.split(".", 1)[0]


def serve_stored(stored_version: str, version: str, refresh: bool, stored_ok: bool, stored_only: bool) -> bool:
    """Whether a read serves the saved analysis instead of writing one. It is served while the tile's figures are the
    ones it was written on (on a refresh only when it was grounded). Once they changed (a daily load, a late posting)
    it is written again on this read, never shown out of date with figures that no longer hold: the AI refresh does
    not write the detail tiles opened from a KPI, so this is where they catch up. Only a reader that asked for the
    stored analysis alone (the FP&A cockpit pop-up) is shown a saved one of the same shape, flagged out of date."""
    if stored_version == version:
        return not refresh or stored_ok
    return stored_only and _same_shape(stored_version, version)


def _lock_key(tenant_id: str, scope: str) -> int:
    """The advisory-lock key of one analysis scope (a signed 64-bit hash)."""
    digest = hashlib.sha256(f"pack_tile_insight|{tenant_id}|{scope}".encode()).digest()
    return int.from_bytes(digest[:8], "big", signed=True)


@contextlib.contextmanager
def _single_writer(tenant_id: str, scope: str, wait_s: float | None = None) -> Iterator[None]:
    """Hold the scope's Postgres advisory lock for the block, so one analysis of a scope is written at a time.

    A second caller polls for the lock up to *wait_s* seconds (then a 503 "try again"); once it has the lock it reads
    the row the first one stored instead of writing its own (see ``get``). The lock is per session: the connection
    is held for the block and the lock is given back when the block ends or the connection closes.
    """
    key = _lock_key(tenant_id, scope)
    deadline = time.monotonic() + (DEDUP_WAIT_S if wait_s is None else wait_s)
    with _conn() as c:
        while not c.execute("SELECT pg_try_advisory_lock(%s) AS ok", (key,)).fetchone()["ok"]:
            if time.monotonic() >= deadline:
                raise HTTPException(503, BEING_WRITTEN)
            time.sleep(0.5)
        try:
            yield
        finally:
            c.execute("SELECT pg_advisory_unlock(%s)", (key,))


def _latest(tenant_id: str, scope: str) -> dict[str, Any] | None:
    with _conn() as c:
        return c.execute("SELECT id, data_version, payload FROM pack_tile_insight WHERE tenant_id=%s AND scope=%s "
                         "ORDER BY created_at DESC, id DESC LIMIT 1", (tenant_id, scope)).fetchone()


def _stored(row: dict[str, Any], tile: dict[str, Any], version: str, refresh: bool,
            result: str | None = None, current: list[dict[str, str]] | None = None) -> dict[str, Any]:
    payload = row["payload"]
    changed = row["data_version"] != version
    if payload.get("evidence") and payload.get("headline"):
        # a saved analysis is checked again on every read, so one saved under a looser check is flagged too; once the
        # tile's figures changed it is checked against the tile as it is now, so a figure that no longer holds is
        # flagged instead of passing against the evidence it was written from (VE-P1-06)
        against = current if changed and current else payload["evidence"]
        payload = grade(payload, check_evidence(against, tile), fallback_headline(tile))
    grounded = (payload.get("grounding") or {}).get("grounded", True)
    return {**payload, "id": row["id"], "stored": True, "data_changed": changed,
            # an analysis of figures that have changed since is out of date: shown as such and never signed off
            "stale": changed, "for_signoff": grounded and not changed,
            "refresh_result": result or ("unchanged" if refresh else None)}


def _skill(uid: str | None) -> tuple[str, str]:
    try:
        from auto_ontology.server.ecl_dashboard import personal  # noqa: PLC0415

        return personal.skill_text(uid, "insights"), personal.skill_hash(uid, "insights")
    except Exception:  # noqa: BLE001 — the default voice
        return "", ""


def money_symbol(pack: dict[str, Any], dash_id: str) -> str:
    """The money symbol of a dashboard: its own currency (a provider module's), else the pack's, else "$"."""
    d = next((x for x in pack.get("dashboards", []) if x.get("id") == dash_id), {})
    return ((d.get("currency") or pack.get("currency") or {}).get("symbol")) or "$"


def reader_scope(tenant: tenancy.Tenant, uid: str | None, pack: dict[str, Any], dash_id: str) -> list[str]:
    """The extra part of an analysis's scope for a dashboard whose rows depend on the reader's data scope (a provider
    module's, e.g. FP&A): an analysis written for one data scope is never shown to a reader with another."""
    d = next((x for x in pack.get("dashboards", []) if x.get("id") == dash_id), {})
    if not d.get("provider"):
        return []
    return [f"who~{D.provider(d['provider']).scope_key(tenant, uid)}"]


def get(tenant: tenancy.Tenant, uid: str, dash_id: str, tile_id: str, period: str | None, filters: dict[str, str],
        refresh: bool, lang: str = "en", stored_only: bool = False, focus: str | None = None) -> dict[str, Any]:
    pack = D.pack_for(tenant)
    token = DK.MONEY.set(money_symbol(pack, dash_id))
    try:
        return _get(tenant, uid, pack, dash_id, tile_id, period, filters, refresh, lang, stored_only, focus)
    finally:
        DK.MONEY.reset(token)


def _get(tenant: tenancy.Tenant, uid: str, pack: dict[str, Any], dash_id: str, tile_id: str, period: str | None,
         filters: dict[str, str], refresh: bool, lang: str = "en", stored_only: bool = False,
         focus: str | None = None) -> dict[str, Any]:
    period = period or D.default_period(pack)
    filters = {k: v for k, v in filters.items() if v and v != "all"}
    if dash_id.startswith("mine:") and dash_id[5:].isdigit():
        dash = custom.render_dashboard(tenant, uid, int(dash_id[5:]), period, filters)
    else:
        dash = D.dashboard(tenant, dash_id, period, filters, uid)
    # the period the figures were read for: a dashboard with its own periods answers a period it does not offer with
    # its own default, and the analysis is stored under the period its figures cover, never the one asked for
    period = dash.get("period") or period
    tile = next((t for t in dash["tiles"] if tile_id in (t.get("key"), t.get("id"))), None)
    if tile is None:
        raise HTTPException(404, "No such tile on this dashboard.")
    if focus:
        # one metric of a tile that holds several (rows with a `prediction`): the analysis reads that metric's rows only
        # and is stored apart from the whole tile's
        tile = {**tile, "title": f"{tile.get('title') or tile_id} · {focus}",
                "rows": [r for r in tile.get("rows") or [] if r.get("prediction") == focus]}
        # a tile may name the parts of its rows the analysis reads (`ai_parts`); the rest stay on the screen only
        d0 = next((x for x in pack.get("dashboards", []) if x["id"] == dash_id), {})
        spec = next((t for t in d0.get("tiles", []) if t.get("id") == tile_id), {})
        parts = spec.get("ai_parts")
        if parts:
            # in the order the tile names them, the series it skips left out, each row without its empty columns
            skip = set(spec.get("ai_skip_series") or [])
            rows = [r for r in tile["rows"] if r.get("part") in parts and r.get("series") not in skip]
            rows.sort(key=lambda r: parts.index(r["part"]))
            tile["rows"] = [{k: v for k, v in r.items() if v is not None} for r in rows]
            tile["ai_kv"] = True
        if spec.get("ai_max_rows"):
            tile["ai_max_rows"] = int(spec["ai_max_rows"])
    if not tile.get("rows") or tile["type"] == "forecast":
        raise HTTPException(422, "This tile has no rows to analyse for this period.")
    labels = []
    for f in pack.get("filters", []):
        chosen = filters.get(f["id"], "all")
        labels.append(f.get("all_label", "all").lower() if chosen == "all" else next(
            (o["label"] for o in D._options(tenant, f) if o["value"] == chosen), chosen))
    division_label = ", ".join(labels) or "the whole organisation"
    skill, skill_hash = _skill(uid)
    _ensure()
    from . import library  # noqa: PLC0415

    library.require_tool(tenant.tenant_id, "tile_analysis")
    org_stamp = library.stamp(tenant.tenant_id, "tile_analysis")
    scope = "|".join([dash_id, tile_id, period, *(f"{k}={v}" for k, v in sorted(filters.items())), *([f"focus={focus}"] if focus else []), *(["kv"] if tile.get("ai_kv") else []),
                      *(["ar"] if lang == "ar" else []), *([f"~{skill_hash}"] if skill_hash else []), f"org~{org_stamp}",
                      *reader_scope(tenant, uid, pack, dash_id)])
    version = _version(tile)
    row = _latest(tenant.tenant_id, scope)
    stored_ok = bool(row) and (row["payload"].get("grounding") or {}).get("grounded", True)
    if row and serve_stored(row["data_version"], version, refresh, stored_ok, stored_only):
        return _stored(row, tile, version, refresh, current=evidence(dash, tile, division_label))
    if stored_only:
        # the reader asked for the stored analysis only (the FP&A cockpit pop-up): none is written on this read
        return {"stored": False, "none": True}
    # One writer per scope: two people opening the same tile (or a refresh racing a click) write it once; the second
    # waits for the first and reads what it stored.
    with _single_writer(tenant.tenant_id, scope):
        now = _latest(tenant.tenant_id, scope)
        if now and (row is None or now["id"] != row["id"]):
            return _stored(now, tile, version, refresh, "regenerated" if refresh else None,
                           current=evidence(dash, tile, division_label))
        raw = None
        if not dash_id.startswith("mine:"):
            d = next((x for x in pack["dashboards"] if x["id"] == dash_id), {})
            raw = next((t for t in d.get("tiles", []) if t.get("id") == tile_id), None)
        extra = extra_evidence(tenant, raw, D.tile_values(tenant, pack, period, filters, uid), pack) if raw else []
        # every model call below is counted and limited for this organisation ("refresh" when a refresh runs it)
        # the module's own tile analyst writes its tiles' analyses; else the default tile analyst
        from auto_ontology.server import agents_registry  # noqa: PLC0415

        with ai_budget.for_tenant(tenant.tenant_id, ai_budget.feature_for(tenant.tenant_id, "tile_analysis"),
                                  agent=agents_registry.module_agent_id(dash.get("module"), "tile_analysis")
                                  or "tile_analyst", subject=("tile", f"{dash_id}/{tile_id}")):
            result = generate(tenant, dash, tile, division_label, lang, skill, extra)
        with _conn() as c:
            rid = c.execute("INSERT INTO pack_tile_insight (tenant_id, scope, data_version, payload) VALUES (%s,%s,%s,%s) RETURNING id",
                            (tenant.tenant_id, scope, version, json.dumps(result, default=str))).fetchone()["id"]
    grounded = (result.get("grounding") or {}).get("grounded", True)
    return {**result, "id": rid, "stored": False, "data_changed": False, "stale": False, "for_signoff": grounded,
            "refresh_result": "regenerated" if refresh and row else "new"}


@router.get("/packs/dashboards/{dash_id}/tiles/{tile_id}/insight")
async def tile_insight(dash_id: str, tile_id: str, request: Request, period: str | None = None, lang: str = "en",
                       refresh: bool = False, stored_only: bool = False, focus: str | None = None) -> dict[str, Any]:
    """Why a tile is flagged and what to do: a saved analysis of the tile's own rows, every figure checked against them.
    `focus` narrows a tile that holds several metrics to one metric's rows."""
    tenant = await run_in_threadpool(tenancy.require, request)
    uid = request.headers.get(tenancy.USER_HEADER) or ""
    try:
        pack = await run_in_threadpool(D.pack_for, tenant)
        return await run_in_threadpool(get, tenant, uid, dash_id, tile_id, period, D.filters_from(pack, request.query_params),
                                       refresh, "ar" if lang == "ar" else "en", stored_only and not refresh, focus)
    except HTTPException:
        raise
    except ai_budget.AIGateError as exc:  # over the organisation's AI limit, or no free slot: a message, never a 500
        raise ai_budget.http_error(exc) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"The analysis could not be written: {str(exc).splitlines()[0][:200]}") from exc
