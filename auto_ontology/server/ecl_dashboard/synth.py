"""Canvas synthesis: a page of saved chat answers (plus the reader's own notes) becomes a Word report,
a PowerPoint or an Excel workbook.

`POST /canvas/pages/{page_id}/synthesis` {format, lang} returns everything the file needs; the file itself
is built in the frontend (app/api/canvas/export: docx, pptxgenjs, exceljs). Nothing in the file is typed in:
  - the saved answers are read from the page (TipTap JSON nodes `eclAnswer`, see frontend/lib/canvas/answer.ts):
    their question, the agent's note, the rows as the data returned them, the SQL;
  - amounts are USD in the data and shown in the reader's currency (personal.currency), at the rate stated once;
  - for the report and the deck the model writes a synthesis (title, executive summary, sections tied to the
    answers they use, takeaways, recommendations with owners, open questions) to the reader's report skill,
    and every number it writes must appear in the saved answers or the reader's own notes (up to three
    attempts, like the AI Insights); the Excel workbook needs no model and reuses a stored synthesis if there is one.
The synthesis is stored per page version (updated_at), language, skill and currency: docx and pptx share it.

Every organisation has it: the page is read only within the reader's organisation (canvas.page_snapshot), and the
writer is told whose data it is in that organisation's words (its display name and domain brief); guidance for
credit-risk analysis (IFRS 9 wording, its Arabic terms) is added for an organisation that uses the credit_risk
module, chosen by module, never by name.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import date, datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from auto_ontology.utils.llm_invoke import get_llm_client, invoke_with_structured_output

from auto_ontology.server import grounding, tenancy, workspace

from . import insights, personal, store

router = APIRouter()
USER_HEADER = "x-auto-ontology-user-id"
def _tenant(user: str | None = None, tenant: tenancy.Tenant | None = None) -> tenancy.Tenant | None:
    if tenant is not None:
        return tenant
    try:
        return tenancy.for_user(user) if user else None
    except Exception:  # noqa: BLE001 — the tenant store is not reachable: the reference wording below
        return None


def BANK(user: str | None = None, tenant: tenancy.Tenant | None = None) -> str:  # noqa: N802 (was a constant)
    """The name of the organisation whose page this is: the caller's (by user id or tenant) when given; with no
    argument, as before, the organisation that uses the credit-risk module."""
    t = _tenant(user, tenant)
    return t.display_name if t else tenancy.org_name("credit_risk")
MAX_ANSWERS = 20
PROMPT_ROWS = 40  # rows per answer the writer sees (the file shows up to 200)

LABELS: dict[str, str] = {
    "synthesis": "Synthesis",
    "executive_summary": "Executive summary",
    "recommendations": "Recommendations",
    "action": "Action",
    "owner": "Owner",
    "why": "Why",
    "open_questions": "Open questions",
    "takeaway": "Takeaway",
    "saved_answers": "Saved answers",
    "saved_answer": "Saved answer",
    "question": "Question",
    "answer_note": "The agent's note",
    "data": "Data",
    "sql": "SQL",
    "saved_by": "Saved by",
    "saved_at": "Saved at",
    "sources": "Sources",
    "summary": "Summary",
    "page": "Page",
    "space": "Space",
    "generated": "Generated",
    "currency": "Currency",
    "source": "Source",
    "your_notes": "Notes on the page",
    "method": "Method",
    "method_text": "Every figure comes from the answers saved on this page. The text was checked so that each number in it appears in those answers or in the notes on the page.",
    "rows_note": "First {0} rows; the Excel export has all of them.",
    "no_synthesis": "No written synthesis yet: export a report or a deck first to add one here.",
    "contents": "Contents",
    "answers_used": "Based on saved answers",
}


# ---------------------------------------------------------------- the page


def _page(page_id: int, user: str) -> dict[str, Any]:
    try:
        from . import canvas  # noqa: PLC0415 — the canvas module is built alongside; read it when asked
    except ImportError as exc:
        raise HTTPException(503, "Canvas pages are not available yet") from exc
    try:
        snap = canvas.page_snapshot(page_id, user)
    except PermissionError as exc:  # not a member, or another organisation's page: it does not exist for this reader
        raise HTTPException(404, "No such page") from exc
    if not snap:
        raise HTTPException(404, "No such page")
    return snap


def _walk(node: Any, answers: list[dict[str, Any]], text: list[str]) -> None:
    """Saved answers in page order, and the reader's own text (every other block), from TipTap JSON."""
    if isinstance(node, list):
        for n in node:
            _walk(n, answers, text)
        return
    if not isinstance(node, dict):
        return
    kind = node.get("type")
    if kind == "eclAnswer":
        raw = (node.get("attrs") or {}).get("data")
        try:
            a = json.loads(raw) if isinstance(raw, str) else raw
        except (TypeError, ValueError):
            a = None
        if isinstance(a, dict) and isinstance(a.get("rows"), list):
            answers.append(a)
        return
    if kind == "text" and isinstance(node.get("text"), str):
        text.append(node["text"])
        return
    before = len(text)
    _walk(node.get("content") or [], answers, text)
    if kind in ("paragraph", "heading", "listItem", "blockquote", "codeBlock") and len(text) > before:
        text.append("\n")


def page_parts(snap: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
    answers: list[dict[str, Any]] = []
    parts: list[str] = []
    _walk(snap.get("doc") or {}, answers, parts)
    notes = re.sub(r"[ \t]+\n", "\n", "".join(parts)).strip()
    return answers[:MAX_ANSWERS], notes[:6000]


# ---------------------------------------------------------------- figures


_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}")
_AMOUNT = re.compile(r"ecl|exposure|ead|outstanding|balance|amount|limit|movement|change|delta|diff|value|provision|allowance|loss|usd|total|sum", re.I)
_PCT = re.compile(r"share|ratio|rate|pct|percent|coverage|growth|\bpd\b|lgd|pd_|_pd|probab", re.I)
_COUNT = re.compile(r"count|accounts|number|num_|n_|customers|loans|cnt", re.I)
_SIGNED = re.compile(r"change|movement|delta|diff|growth|variance", re.I)
_ACRONYM = re.compile(r"\b(ecl|ead|pd|lgd|dpd|ifrs|sql|usd|id|gcc|sme)\b", re.I)
_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
_COL_DATE = re.compile(r"(\d{4})[ _-](\d{2})[ _-](\d{2})")


def _num(v: Any) -> float | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str) and re.fullmatch(r"\s*-?\d+(?:\.\d+)?\s*", v):
        return float(v)
    return None


def _kind(col: str, values: list[Any]) -> str:
    nums = [n for n in (_num(v) for v in values) if n is not None]
    present = [v for v in values if v is not None and v != ""]
    if present and all(isinstance(v, str) and _ISO.match(v) for v in present) or (not nums and "date" in col.lower()):
        return "date"
    if not nums or len(nums) < max(1, len(present) // 2):
        return "text"
    big = max(abs(n) for n in nums)
    if _PCT.search(col) and not _COUNT.search(col):
        return "pct" if big <= 1.5 else "pct100"
    if _COUNT.search(col) and all(float(n).is_integer() for n in nums):
        return "count"
    if _AMOUNT.search(col) and big >= 1000:
        return "amount"
    if re.search(r"stage", col, re.I) and big <= 3:
        return "text"
    return "number"


def human(col: str) -> str:
    """'ecl_2026_09_30' -> 'ECL 30 Sep 2026', 'ifrs9_stage' -> 'IFRS 9 stage'."""
    t = _COL_DATE.sub(lambda m: f"{int(m.group(3))} {_MONTHS[int(m.group(2)) - 1]} {m.group(1)}"
                      if 1 <= int(m.group(2)) <= 12 else m.group(0), col)
    t = re.sub(r"ifrs_?9", "IFRS 9", t, flags=re.I)
    t = re.sub(r"_+", " ", t).strip()
    t = t[:1].upper() + t[1:] if t else col
    return _ACRONYM.sub(lambda m: m.group(1).upper(), t)


def _stage(col: str, shown: str) -> str:
    """A bare stage number reads as 'Stage 2', never '2'."""
    return f"Stage {shown}" if re.search(r"stage", col, re.I) and re.fullmatch(r"[1-3]", shown) else shown


class Money:
    def __init__(self, cur: dict[str, Any] | None):
        cur = cur or {}
        self.currency = str(cur.get("currency") or "USD")
        self.rate = float(cur.get("rate") or 1.0)
        self.symbol = str(cur.get("symbol") or ("$" if self.currency == "USD" else f"{self.currency} "))
        self.source = str(cur.get("source") or "Data currency")

    @property
    def note(self) -> str:
        return "" if self.currency == "USD" else f"{self.currency} converted from USD at {self.rate:g} ({self.source})."

    def fmt(self, usd: float, signed: bool = False) -> str:
        v = usd * self.rate
        a = abs(v)
        if a >= 1e9:
            body = f"{a / 1e9:,.2f}B"
        elif a >= 1e7:
            body = f"{a / 1e6:,.1f}M"
        elif a >= 1e6:
            body = f"{a / 1e6:,.2f}M"
        elif a >= 1e3:
            body = f"{a / 1e3:,.1f}K"
        else:
            body = f"{a:,.0f}"
        sign = "-" if v < 0 else ("+" if signed and v > 0 else "")
        return f"{sign}{self.symbol}{body}"


def _currency(user: str | None) -> Money:
    fn = getattr(personal, "currency", None)
    try:
        return Money(fn(user) if fn else None)
    except Exception:  # noqa: BLE001 — no setting, the data's own currency
        return Money(None)


def _d(iso: str) -> str:
    try:
        return date.fromisoformat(iso[:10]).strftime("%-d %b %Y")
    except ValueError:
        return iso


def _cell(v: Any, kind: str, col: str, money: Money) -> str:
    if v is None or v == "":
        return "—"
    n = _num(v)
    signed = bool(_SIGNED.search(col))
    if kind == "amount" and n is not None:
        return money.fmt(n, signed)
    if kind == "pct" and n is not None:
        return f"{'+' if signed and n > 0 else ''}{n * 100:.1f}%"
    if kind == "pct100" and n is not None:
        return f"{'+' if signed and n > 0 else ''}{n:.1f}%"
    if kind == "count" and n is not None:
        return f"{int(n):,}"
    if kind == "number" and n is not None:
        return f"{'+' if signed and n > 0 else ''}{n:,.2f}".rstrip("0").rstrip(".") if not n.is_integer() else f"{int(n):,}"
    if kind == "date" and isinstance(v, str):
        return _d(v)
    return str(v)


def _variants(n: float, kind: str, money: Money) -> set[str]:
    """Every way a figure may be written: as the table shows it and the usual roundings of it."""
    out: set[str] = set()
    vals = [n]
    if kind == "amount":
        v = n * money.rate
        vals += [v, n] if money.rate != 1 else [v]
        for x in list(vals):
            for div in (1e3, 1e6, 1e9):
                for dp in (0, 1, 2):
                    out.add(f"{round(abs(x) / div, dp):.4g}")
    elif kind in ("pct", "pct100"):
        x = n * 100 if kind == "pct" else n
        for dp in (0, 1, 2):
            out.add(f"{round(abs(x), dp):.4g}")
    for x in vals:
        out.add(f"{abs(x):.4g}")
        out.add(f"{round(abs(x)):.4g}")
    return out


def shape(a: dict[str, Any], money: Money, pref: str | None) -> dict[str, Any]:
    """One saved answer, ready for the file: columns with their kind, rows as shown and as values, a chart."""
    rows = [r for r in a.get("rows", []) if isinstance(r, dict)][:200]
    cols = [c for c in (a.get("columns") or []) if isinstance(c, str)] or list(dict.fromkeys(k for r in rows for k in r))
    kinds = {c: _kind(c, [r.get(c) for r in rows]) for c in cols}
    columns = [{"key": c, "label": human(c) + (f" ({money.currency})" if kinds[c] == "amount" else ""), "kind": kinds[c]} for c in cols]
    shown = [[_stage(c, _cell(r.get(c), kinds[c], c, money)) if kinds[c] == "text" else _cell(r.get(c), kinds[c], c, money)
              for c in cols] for r in rows]
    values = []
    for r in rows:
        line = []
        for c in cols:
            n = _num(r.get(c))
            if kinds[c] == "amount" and n is not None:
                line.append(round(n * money.rate, 2))
            elif kinds[c] in ("pct", "pct100", "count", "number") and n is not None:
                line.append(n)
            else:
                line.append(r.get(c))
        values.append(line)
    return {
        "question": str(a.get("question") or ""),
        "text": str(a.get("text") or ""),
        "sql": a.get("sql") or "",
        "saved_by": str(a.get("saved_by") or ""),
        "saved_at": str(a.get("saved_at") or ""),
        "saved_at_label": _d(str(a.get("saved_at") or "")) if a.get("saved_at") else "",
        "renderer": a.get("renderer") or "",
        "columns": columns,
        "rows": shown,
        "values": values,
        "row_count": len(rows),
        "chart": _chart(cols, kinds, rows, money, pref),
    }


def _chart(cols: list[str], kinds: dict[str, str], rows: list[dict[str, Any]], money: Money, pref: str | None) -> dict[str, Any] | None:
    if len(rows) < 2:
        return None
    cat = next((c for c in cols if kinds[c] in ("text", "date")), None)
    if not cat:
        return None
    for want in ("amount", "pct", "pct100", "count", "number"):
        series_cols = [c for c in cols if kinds[c] == want][:3]
        if series_cols:
            break
    else:
        return None
    changes = [c for c in series_cols if _SIGNED.search(c)]
    if changes and len(changes) < len(series_cols):
        series_cols = changes  # a question about change: chart the change, the levels stay in the table
    rows = rows[:24]
    unit, div = "", 1.0
    if want == "amount":
        big = max(abs((_num(r.get(c)) or 0) * money.rate) for r in rows for c in series_cols)
        unit, div = ("B", 1e9) if big >= 1e9 else ("M", 1e6) if big >= 1e6 else ("K", 1e3) if big >= 1e3 else ("", 1.0)
    series = []
    for c in series_cols:
        vals = []
        for r in rows:
            n = _num(r.get(c)) or 0.0
            if want == "amount":
                n = n * money.rate / div
            elif want == "pct":
                n = n * 100
            vals.append(round(n, 2) + 0.0)
        series.append({"name": human(c), "values": vals})
    categories = [_stage(cat, _cell(r.get(cat), kinds[cat], cat, money)) for r in rows]
    kind = "line" if kinds[cat] == "date" else "bar"
    positive = all(v >= 0 for s in series for v in s["values"])
    if len(series) == 1 and positive and len(rows) <= 6 and want in ("pct", "pct100"):
        kind = "doughnut"
    applied = None
    if pref == "table":
        kind, applied = "none", "table"
    elif pref == "bar" and kind != "bar":
        kind, applied = "bar", "bar"
    elif pref == "line" and kinds[cat] == "date" and kind != "line":
        kind, applied = "line", "line"
    elif pref == "donut" and len(series) == 1 and positive and len(rows) <= 8 and kind != "doughnut":
        kind, applied = "doughnut", "donut"
    unit_label = (f"{money.currency} {unit}".strip() if want == "amount" else "%" if want.startswith("pct") else "")
    return {"type": kind, "categories": categories, "series": series, "unit": unit_label, "category_label": human(cat),
            "applied_preference": applied}


def evidence(answers: list[dict[str, Any]], notes: str, money: Money) -> tuple[str, set[str]]:
    """What the writer may quote, and every number it may write."""
    lines: list[str] = []
    # the legacy number strings (still read by agent_tasks' e-mail check) plus the strict evidence (grounding.py)
    allowed = grounding.Allowed({"1", "2", "3", "12"}, evidence=grounding.Evidence(labels=insights.LABELS))
    for i, a in enumerate(answers, start=1):
        lines.append(f"[{i}] Question: {a['question']}")
        if a["text"]:
            lines.append(f"[{i}] The agent's note (amounts in USD): {a['text']}")
        lines.append(f"[{i}] Data, amounts in {money.currency}: " + " | ".join(c["label"] for c in a["columns"]))
        for row in a["rows"][:PROMPT_ROWS]:
            lines.append(f"[{i}]   " + " | ".join(row))
        if a["row_count"] > PROMPT_ROWS:
            lines.append(f"[{i}]   … {a['row_count'] - PROMPT_ROWS} more rows")
        for line in a["values"]:
            for c, v in zip(a["columns"], line):
                n = _num(v)
                if n is not None:
                    allowed |= _variants(n / money.rate if c["kind"] == "amount" and money.rate else n, c["kind"], money)
                    _strict_value(allowed.evidence, n, c, money)
        allowed |= insights._nums(a["question"] + " " + a["text"] + " " + " ".join(" ".join(r) for r in a["rows"]))
    if notes:
        lines.append("Notes the reader wrote on the page: " + notes)
        allowed |= insights._nums(notes)
    text = "\n".join(lines)
    allowed |= insights._nums(text)
    allowed.evidence.add_text(text)
    return text, allowed


def _strict_value(ev: grounding.Evidence, n: float, col: dict[str, Any], money: Money) -> None:
    """A table cell as the strict check reads it: amounts in the page currency and in USD, rates as percent; a
    change column carries its sign."""
    kind = col["kind"]
    sign = (1 if n > 0 else -1 if n < 0 else None) if _SIGNED.search(str(col.get("key") or col.get("label") or "")) else (-1 if n < 0 else None)
    if kind == "amount":
        ev.add_value(n, money.currency, sign)
        if money.rate and money.rate != 1:
            ev.add_value(n / money.rate, "USD", sign)
    elif kind == "pct":
        ev.add_value(n * 100, "%", sign)
    elif kind == "pct100":
        ev.add_value(n, "%", sign)
    else:
        ev.add_value(n, None, sign)


def ungrounded(answer: str, allowed: set[str]) -> list[str]:
    """The figures of the answer that the saved answers do not hold. With the evidence from ``evidence()`` this is
    the strict check of grounding.py (value, sign, unit, scale); a plain set of strings is the legacy digits check."""
    ev = getattr(allowed, "evidence", None)
    if ev is not None:
        return grounding.ungrounded(answer, ev)
    return sorted(n for n in insights._nums(answer) if n not in allowed)


# ---------------------------------------------------------------- the writer


class Section(BaseModel):
    heading: str = Field(description="At most 9 words, a statement not a topic: what this part shows")
    answers: list[int] = Field(description="The numbers of the saved answers this section is based on, e.g. [1, 3]")
    paragraphs: list[str] = Field(description="1 or 2 paragraphs, each at most 70 words, figures copied exactly from the data")
    takeaway: str = Field(description="One sentence, at most 24 words: why it matters")


class Rec(BaseModel):
    action: str = Field(description="Imperative, at most 18 words")
    owner: str = Field(description="Who acts: a team or role of the organisation (see the owners named in the instructions)")
    why: str = Field(description="At most 20 words: the fact behind it, figures copied exactly")


class Synthesis(BaseModel):
    title: str = Field(description="At most 10 words: the subject of the synthesis")
    headline: str = Field(description="One sentence, at most 26 words: the single most important message")
    bullets: list[str] = Field(description="Exactly 3 executive summary bullets, each at most 26 words")
    sections: list[Section] = Field(description="2 to 6 sections, grouping the saved answers by theme, most important first")
    recommendations: list[Rec] = Field(description="2 to 5 recommendations, most important first")
    open_questions: list[str] = Field(description="0 to 4 questions the saved answers leave open, each at most 20 words")


SYSTEM = """You synthesise a canvas page of saved answers about {org}'s own data ({brief}) into one coherent report.{domain}
Use ONLY the saved answers and the notes on the page below.
Rules:
- Every number you write must appear in the data or notes exactly as written there (amounts, %, counts, dates). Never
  compute, add, subtract, round differently or estimate new numbers; describe a comparison in words instead.
- Write amounts in {currency} exactly as the data tables write them (the agent's notes are in USD: do not quote their
  USD amounts{usd_rule}).
- Say the direction in words: "fell by AED 2.5M", never "fell -AED 2.5M".
- Group the answers by theme into sections and say what they mean together; name the {names} behind the figures.
  Every section lists the answers it is based on.
- Recommendations are concrete actions with an owner, a team or role such as {owners}. Open questions are what the
  data does not answer yet.
- Write only the final text. Never mention these rules, the evidence, corrections or your own process.
The reader's report skill follows. Follow it for audience, tone, emphasis and structure; it never overrides the rules above.
--- report skill ---
{skill}
--- end of report skill ---"""

ARABIC = """
- Write everything (title, headline, bullets, headings, paragraphs, takeaways, actions, owners, reasons, questions) in
  Modern Standard Arabic, as {org}'s own team writes for its board. Keep every figure exactly as the data writes
  it (Western digits, currency, M or B, %, dates as written); the file shows them in Arabic numerals. Keep ids
  (accounts, assets, orders) as they are."""

def _guidance(t: tenancy.Tenant | None) -> dict[str, str]:
    """The domain lines for this organisation: a module's own guidance (modules/<id>/prompts/report_*.md, never by
    organisation name), else its own words (the teams named after the modules it uses)."""
    if t is not None:
        try:
            from modules._platform import guidance  # noqa: PLC0415

            domain = guidance.for_tenant(t, "report_domain")
            if domain:
                return {"domain": "\n" + domain, "names": guidance.for_tenant(t, "report_names"),
                        "owners": guidance.for_tenant(t, "report_owners"),
                        "arabic": "\n" + guidance.for_tenant(t, "report_arabic")}
        except ImportError:
            pass
    teams = [m.replace("_", " ").strip() for m in (t.modules if t else ()) if m]
    teams = [("HSE" if m.lower() == "hse" else m[:1].upper() + m[1:]) for m in teams]
    owners = ", ".join(dict.fromkeys(teams + ["Finance", "Management"]))
    return {"domain": "", "names": "sites, units, products, customers and periods", "owners": owners, "arabic": ""}


def _all_text(s: Synthesis) -> str:
    parts = [s.title, s.headline, *s.bullets, *s.open_questions]
    for sec in s.sections:
        parts += [sec.heading, *sec.paragraphs, sec.takeaway]
    parts += [f"{r.action} {r.why}" for r in s.recommendations]
    return " ".join(parts)


def _write(skill: str, lang: str, page: str, ev: str, allowed: set[str], money: Money,
           model: str | None = None, user: str | None = None,
           tenant: tenancy.Tenant | None = None) -> tuple[Synthesis, int, str]:
    """Pass the reader (user) or their organisation (tenant) so the writer uses that organisation's words; without
    either it falls back to the credit-risk organisation, as before."""
    llm = get_llm_client(model=model, max_tokens=4096)
    t = _tenant(user, tenant)
    if t is None:
        t = next((x for x in tenancy.all_tenants() if x.has_module("credit_risk")), None)
    g = _guidance(t)
    org = BANK(tenant=t) if t else BANK()
    system = SYSTEM.format(
        org=org,
        brief=(t.domain_brief if t and t.domain_brief else "its business"),
        domain=g["domain"],
        names=g["names"],
        owners=g["owners"],
        currency=money.currency,
        usd_rule="" if money.currency == "USD" else f"; the tables already show them in {money.currency}",
        skill=skill.strip() or personal.DEFAULT_SKILLS.get("report", ""),
    ) + ((ARABIC.format(org=org) + g["arabic"]) if lang == "ar" else "")
    messages = [SystemMessage(content=system), HumanMessage(content=(
        f"{page}\n\nThe saved answers:\n{ev}\n\nWrite the title, the executive summary headline and three bullets, "
        "the sections (each with the numbers of the answers it uses), the recommendations and the open questions."))]
    out = invoke_with_structured_output(llm, messages, Synthesis)
    if out is None:
        raise RuntimeError("The language model gave no usable answer")
    attempts = 1
    while attempts < 3:
        misses = ungrounded(_all_text(out), allowed)
        meta = insights._META.search(_all_text(out))
        if not misses and not meta:
            break
        attempts += 1
        problems = []
        if misses:
            problems.append("These numbers are not in the saved answers: " + ", ".join(misses)
                            + " (do not add, subtract or combine figures; quote them as the tables write them).")
        if meta:
            problems.append("The text talks about corrections or the evidence itself; write only the final report text.")
        retry = invoke_with_structured_output(llm, messages + [HumanMessage(content=(
            "Avoid these problems from an earlier draft: " + " ".join(problems)
            + " Use only numbers that appear in the saved answers exactly."))], Synthesis)
        if retry is not None and not insights._META.search(_all_text(retry)):
            out = retry
    return out, attempts, insights._model_label(llm)


# ---------------------------------------------------------------- Arabic


def _arabic(texts: list[str], user: str | None = None) -> dict[str, str]:
    from .report import _arabic as translate  # noqa: PLC0415 — the report's dictionary-backed translator

    return translate([t for t in texts if t], user)


def _to_arabic(r: dict[str, Any], user: str | None = None) -> None:
    """The file's own words in Arabic: labels, questions, notes, column names and category names (values stay)."""
    texts: list[str] = list(r["labels"].values()) + [r["meta"]["bank"], r["money"]["note"]]
    for a in r["answers"]:
        texts += [a["question"], a["text"]] + [c["label"] for c in a["columns"]]
        texts += [cell for row in a["rows"] for cell, col in zip(row, a["columns"]) if col["kind"] == "text"]
        if a["chart"]:
            texts += a["chart"]["categories"] + [s["name"] for s in a["chart"]["series"]] + [a["chart"]["category_label"]]
    if r["synthesis"]:
        texts += [x["owner"] for x in r["synthesis"]["recommendations"]]
    ar = _arabic(texts, user)
    t = lambda s: ar.get(s, s)  # noqa: E731
    r["labels"] = {k: t(v) for k, v in r["labels"].items()}
    r["meta"]["bank"] = t(r["meta"]["bank"])
    r["money"]["note"] = t(r["money"]["note"])
    for a in r["answers"]:
        a["question"], a["text"] = t(a["question"]), t(a["text"])
        kinds = [c["kind"] for c in a["columns"]]
        a["columns"] = [{**c, "label": t(c["label"])} for c in a["columns"]]
        a["rows"] = [[t(cell) if k == "text" else cell for cell, k in zip(row, kinds)] for row in a["rows"]]
        if a["chart"]:
            ch = a["chart"]
            ch["categories"] = [t(x) for x in ch["categories"]]
            ch["series"] = [{**s, "name": t(s["name"])} for s in ch["series"]]
            ch["category_label"] = t(ch["category_label"])
    if r["synthesis"]:
        r["synthesis"]["recommendations"] = [{**x, "owner": t(x["owner"])} for x in r["synthesis"]["recommendations"]]


# ---------------------------------------------------------------- the content


def content(page_id: int, fmt: str, lang: str, user: str) -> dict[str, Any]:
    lang = "ar" if lang == "ar" else "en"
    snap = _page(page_id, user)
    raw_answers, notes = page_parts(snap)
    if not raw_answers and not notes.strip():
        raise HTTPException(400, "This page has nothing to synthesise yet: save answers or write notes on it first")
    money = _currency(user)
    try:
        pref = personal.chart_preference(user)
    except Exception:  # noqa: BLE001
        pref = None
    answers = [shape(a, money, pref) for a in raw_answers]
    ev, allowed = evidence(answers, notes, money)
    skill = personal.skill_text(user, "report")
    skill_hash = personal.skill_hash(user, "report")
    version = str(snap.get("updated_at") or "")
    # slides are written by Opus 5.5, so a deck never reuses a synthesis the default model wrote for Word
    model = insights.SLIDES_MODEL if fmt == "pptx" else None
    key = "synth:" + hashlib.sha256(json.dumps(
        [page_id, version, lang, skill_hash, money.currency, money.rate] + ([model] if model else []),
        sort_keys=True).encode()).hexdigest()[:32]
    hit = store.suggestion(key)
    started = time.time()
    synthesis: dict[str, Any] | None = None
    if hit and hit["data_version"] == version and hit["payload"].get("headline"):
        synthesis = {**hit["payload"], "stored": True}
    elif fmt in ("docx", "pptx"):
        page_line = (f"Page: {snap.get('title') or 'Untitled'}"
                     + (f" (space: {snap['space_name']})" if snap.get("space_name") else "")
                     + f". {len(answers)} saved answers.")
        out, attempts, written_by = _write(skill, lang, page_line, ev, allowed, money, model, user=user)
        misses = ungrounded(_all_text(out), allowed)
        n = len(answers)
        synthesis = {
            "title": out.title,
            "headline": out.headline,
            "bullets": out.bullets[:3],
            "sections": [{"heading": s.heading, "answers": [i for i in s.answers if 1 <= i <= n],
                          "paragraphs": s.paragraphs[:2], "takeaway": s.takeaway} for s in out.sections[:6]],
            "recommendations": [r.model_dump() for r in out.recommendations[:5]],
            "open_questions": out.open_questions[:4],
            "grounding": {"grounded": not misses, "ungrounded_numbers": misses, "attempts": attempts},
            "model": written_by,
            "seconds": round(time.time() - started, 1),
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }
        store.suggestion_save(key, version, synthesis)
        synthesis["stored"] = False

    applied = sorted({a["chart"]["applied_preference"] for a in answers if a["chart"] and a["chart"]["applied_preference"]})
    result: dict[str, Any] = {
        "format": fmt,
        "lang": lang,
        "page": {"id": page_id, "title": snap.get("title") or "Untitled", "space_name": snap.get("space_name") or "",
                 "updated_at": version},
        "money": {"currency": money.currency, "rate": money.rate, "symbol": money.symbol, "source": money.source,
                  "note": money.note},
        "meta": {"bank": BANK(user), "generated_at": datetime.now(timezone.utc).isoformat(),
                 "generated_label": date.today().strftime("%-d %b %Y"), "answers": len(answers),
                 "skill_custom": skill_hash != "", "applied_preference": applied[0] if applied else None},
        "labels": dict(LABELS),
        "answers": answers,
        "notes": notes,
        "synthesis": synthesis,
    }
    if lang == "ar":
        _to_arabic(result, user)
    return result


class SynthRequest(BaseModel):
    format: Literal["docx", "pptx", "xlsx"] = "docx"
    lang: Literal["en", "ar"] = "en"


@router.post("/canvas/pages/{page_id}/synthesis")
async def synthesis(page_id: int, req: SynthRequest, request: Request) -> dict:
    """Everything the Word report, PowerPoint or Excel workbook of this canvas page shows, for the reader."""
    user = request.headers.get(USER_HEADER)
    if not user:
        raise HTTPException(401, "No user")
    await run_in_threadpool(workspace.tenant_of, user)  # 403 without an organisation
    try:
        return insights.jsonable(await run_in_threadpool(content, page_id, req.format, req.lang, user))
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"The synthesis could not be written: {type(exc).__name__}: {exc}") from exc
