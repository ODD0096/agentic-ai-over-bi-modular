"""Test cases: an expectation per case, run end to end on the caller's own organisation.

A case names what to try (a chat question, a dashboard tile's analysis, a headline figure on a dashboard) and
what must come out: the ground truth as SQL on the organisation's own warehouse, a tolerance, optionally a phrase.
Every organisation keeps its own cases, runs and ratings (tenant_id on the case and on the answer rating; a run
and its ratings belong to their case). A new organisation starts with cases drawn from its own dashboards and
catalog, so nothing here is written for one organisation.

How a case runs (on the server, the same way for every organisation):
  - the ground truth: the expected SQL, read only, on the organisation's warehouse (workspace.query);
  - chat: the question goes to the chat agent as the person who started the run (so it uses that person's
    organisation); its SQL is run again on the warehouse and its answer is read for the expected figures;
  - tile: the tile's saved analysis (the same one the dashboard pop-up shows) and its evidence;
  - kpi: the headline figure as the dashboard serves it.

User criteria (the rubric "from the users"): ten criteria, five P0 and five P1. After every run a model
scores each criterion that applies 1-5 with a one-line reason (the AI judge); people give their own
1-5 per criterion and a comment, on a test run or on any chat answer (RateAnswer in the chat). The
Tests screen compares both and says whether the answers meet the bar: every P0 average at least 4
and no single P0 rating below 3.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.request
from datetime import date, datetime, timezone
from typing import Any, Literal

import psycopg
from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, model_validator

from auto_ontology.server import tenancy, workspace

from . import store

router = APIRouter()
# a person's rating of a chat answer: part of every organisation's chat, not only of the test workspace
answers_router = APIRouter()
# the chat agent, called in-process as the person who started the run
CHAT_URL = os.environ.get("TESTS_CHAT_URL", "http://127.0.0.1:3001/api/chat/completions")
_running: set[int] = set()
_lock = threading.Lock()
_ready = False
_seeded: set[str] = set()


# ---------------------------------------------------------------- the organisation's default cases


def _esc(s: str) -> str:
    return str(s).replace("'", "''")


def _when(d: Any) -> str:
    try:
        return date.fromisoformat(str(d)[:10]).strftime("%-d %B %Y")
    except ValueError:
        return str(d)


def _num(v: Any) -> float | None:
    try:
        return None if v is None or isinstance(v, bool) else float(v)
    except (TypeError, ValueError):
        return None


def default_cases(t: tenancy.Tenant) -> list[dict[str, Any]]:
    """Starting cases for an organisation, from its own dashboards and catalog: a headline figure per dashboard
    (the expected SQL is the dashboard's own query for the default period, frozen when the case is made), one
    tile analysis, a chat question about a headline figure and a chat count on one of its tables."""
    from auto_ontology.server.packs import dashboards as D  # noqa: PLC0415
    from auto_ontology.server.packs import insights as PI  # noqa: PLC0415
    from auto_ontology.server.packs import tenantdb  # noqa: PLC0415

    pack = D.pack_for(t)
    period = D.default_period(pack)
    values = D.tile_values(t, pack, period, {}, None)
    profile = t.profile or {}
    out: list[dict[str, Any]] = []
    labels: set[str] = set()
    chat_kpi: dict[str, Any] | None = None
    tile_case: dict[str, Any] | None = None
    for d in D.visible_dashboards(t, pack, None)[:4]:
        tiles = [x for x in d.get("tiles", []) if D.applies(x, profile)]
        k = next((x for x in tiles if x.get("type") == "kpis"), None)
        if k:
            sql = D.render(D.with_shared(pack, k["sql"]), values)
            try:
                rows = workspace.query(t, sql)
            except Exception:  # noqa: BLE001 — a dashboard that cannot be read gives no case
                rows = []
            row = next((r for r in rows if r.get("label") and _num(r.get("value")) is not None
                        and str(r["label"]).lower() not in labels), None)
            if row:
                label = str(row["label"])
                labels.add(label.lower())
                expected = f"SELECT value FROM ({sql.strip().rstrip(';')}) AS dashboard_figures WHERE label = '{_esc(label)}'"
                out.append({"name": f"{d['title']}: {label}", "kind": "kpi", "input": label, "expected_sql": expected,
                            "tolerance_pct": 0.5, "expected_text": ""})
            # the chat question: the first amount among the headline figures (a sum the chat can make from rows)
            money = next((r for r in rows if r.get("label") and r.get("format") == "money" and _num(r.get("value")) is not None), None)
            if chat_kpi is None and money:
                chat_kpi = {"label": str(money["label"]),
                            "sql": f"SELECT value FROM ({sql.strip().rstrip(';')}) AS dashboard_figures WHERE label = '{_esc(money['label'])}'"}
        if tile_case is None:
            for x in tiles:
                if x.get("type") in ("kpis", "forecast") or not x.get("sql"):
                    continue
                sql = D.render(D.with_shared(pack, x["sql"]), values)
                try:
                    rows = workspace.query(t, sql)
                except Exception:  # noqa: BLE001
                    continue
                shown = PI._rows_for({**x, "rows": rows})
                nums = [r for r in shown if _num(r.get("value")) is not None]
                if not nums or len(rows) != len(shown):
                    continue
                tile_case = {"name": f"{x.get('title') or x['id']} analysis shows its largest figure", "kind": "tile",
                             "input": x.get("title") or x["id"],
                             "expected_sql": f"SELECT value FROM ({sql.strip().rstrip(';')}) AS tile_rows "
                                             "ORDER BY abs(value) DESC NULLS LAST LIMIT 1",
                             "tolerance_pct": 0.5, "expected_text": ""}
                break
    if tile_case:
        out.append(tile_case)
    if chat_kpi:
        w = D.period_values(t, pack, period)
        what = chat_kpi["label"] if chat_kpi["label"][:2].isupper() else chat_kpi["label"][:1].lower() + chat_kpi["label"][1:]
        ask = (f"What was the {what} on {_when(w.get('cur_end'))}?" if pack.get("period_basis") == "snapshot"
               else f"What was the total {what} from {_when(w.get('cur_start'))} to {_when(w.get('cur_end'))}?")
        out.append({"name": f"{chat_kpi['label']} in the chat", "kind": "chat", "input": ask, "expected_sql": chat_kpi["sql"],
                    "tolerance_pct": 0.5, "expected_text": ""})
    # a count on one of the tables its dashboards read: the chat answers it from the same rows
    used = {s.lower() for dd in pack.get("dashboards", []) for x in dd.get("tiles", []) for s in D._sources(x.get("sql") or "")}
    known = tenantdb.tables(t.catalog_database)
    for table in sorted(known):
        name = table.split(".")[-1]
        if name not in used and table not in used:
            continue
        try:
            n = workspace.query(t, f"SELECT count(*) AS n FROM {table}")[0]["n"]
        except Exception:  # noqa: BLE001
            continue
        if 2 <= int(n or 0) <= 500:
            thing = D.humanize_table(name).lower()
            thing = thing if thing.endswith("s") else thing[:-1] + "ies" if thing.endswith("y") else thing + "s"
            out.append({"name": f"Number of {thing}", "kind": "chat", "input": f"How many {thing} are there?",
                        "expected_sql": f"SELECT count(*) FROM {table}", "tolerance_pct": 0, "expected_text": ""})
            break
    return out


# ---------------------------------------------------------------- the user criteria rubric

RUBRIC: list[dict[str, str]] = [
    {"id": "relevance", "name": "Answer Relevance", "question": "Does the AI actually answer my question?", "priority": "P0"},
    {"id": "accuracy", "name": "Factual Accuracy", "question": "Are the information, figures and conclusions correct?", "priority": "P0"},
    {"id": "completeness", "name": "Completeness", "question": "Is my question fully answered, without missing important parts?", "priority": "P0"},
    {"id": "clarity", "name": "Clarity & Readability", "question": "Is the answer clear, logically structured and understandable?", "priority": "P0"},
    {"id": "actionability", "name": "Actionability", "question": "Can I do something concrete with the result?", "priority": "P0"},
    {"id": "visualization", "name": "Visualization Quality", "question": "Are the chosen charts, tables and other visuals fitting and clear?", "priority": "P1"},
    {"id": "transparency", "name": "Transparency & Sources", "question": "Can I see what the answer and conclusions are based on?", "priority": "P1"},
    {"id": "context", "name": "Context Awareness", "question": "Does the AI understand earlier questions, my preferences and the business context?", "priority": "P1"},
    {"id": "efficiency", "name": "Response Efficiency", "question": "Do I get a relevant answer quickly without unnecessary explanation?", "priority": "P1"},
    {"id": "insight", "name": "Insight Quality", "question": "Does the AI give valuable insights beyond repeating figures?", "priority": "P1"},
]
CRITERIA = [c["id"] for c in RUBRIC]
P0 = [c["id"] for c in RUBRIC if c["priority"] == "P0"]
# what a kind of test can be judged on; the rest is "n/a" for it
APPLIES: dict[str, list[str]] = {
    "chat": CRITERIA,
    "tile": ["relevance", "accuracy", "completeness", "clarity", "actionability", "transparency", "efficiency", "insight"],
    "kpi": ["accuracy", "clarity", "transparency", "efficiency"],
}
BAR_AVG, BAR_MIN = 4.0, 3  # meets the bar: every P0 average >= 4 and no single P0 rating below 3


def _ensure() -> None:
    global _ready
    if _ready:
        return
    store._ensure()
    store._q("""
        CREATE TABLE IF NOT EXISTS test_case (
            id bigserial PRIMARY KEY,
            name text NOT NULL,
            kind text NOT NULL,
            input text NOT NULL,
            expected_sql text NOT NULL DEFAULT '',
            tolerance_pct numeric NOT NULL DEFAULT 0.5,
            expected_text text NOT NULL DEFAULT '',
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now()
        );
        CREATE TABLE IF NOT EXISTS test_run (
            id bigserial PRIMARY KEY,
            case_id bigint NOT NULL REFERENCES test_case(id) ON DELETE CASCADE,
            status text NOT NULL,
            result jsonb,
            started_at timestamptz NOT NULL DEFAULT now(),
            finished_at timestamptz
        );
        CREATE INDEX IF NOT EXISTS test_run_case ON test_run (case_id, started_at DESC);
        ALTER TABLE test_run ADD COLUMN IF NOT EXISTS rubric jsonb;
        ALTER TABLE test_run ADD COLUMN IF NOT EXISTS user_id text;
        CREATE TABLE IF NOT EXISTS run_rating (
            run_id bigint NOT NULL REFERENCES test_run(id) ON DELETE CASCADE,
            user_id text NOT NULL,
            scores jsonb NOT NULL DEFAULT '{}',
            comment text NOT NULL DEFAULT '',
            updated_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (run_id, user_id)
        );
        CREATE TABLE IF NOT EXISTS answer_rating (
            message_id text NOT NULL,
            user_id text NOT NULL,
            question text NOT NULL DEFAULT '',
            answer_text text NOT NULL DEFAULT '',
            thumb text,
            scores jsonb NOT NULL DEFAULT '{}',
            comment text NOT NULL DEFAULT '',
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (message_id, user_id)
        );
        -- an organisation gets its default cases once; deleting them all does not bring them back
        CREATE TABLE IF NOT EXISTS test_case_seeded (
            tenant_id text PRIMARY KEY,
            seeded_at timestamptz NOT NULL DEFAULT now()
        );
    """)
    # the cases written before 8 Nov 2026 were the bank's (the only organisation with tests then); a chat answer's
    # rating belongs to the organisation of the person who gave it
    with psycopg.connect(store._dsn("ecl_narrator"), autocommit=True) as conn:
        workspace.add_tenant_column(conn, "test_case")
        workspace.add_tenant_column(conn, "answer_rating", "user_id")
        conn.execute("ALTER TABLE test_case ALTER COLUMN tenant_id SET NOT NULL")
        conn.execute("CREATE INDEX IF NOT EXISTS test_case_tenant ON test_case (tenant_id, id)")
        # "Flag as wrong" on a chat answer (audit 20 Nov 2026): a flag with the person's reason, kept apart from the score
        conn.execute("ALTER TABLE answer_rating ADD COLUMN IF NOT EXISTS flagged_wrong boolean NOT NULL DEFAULT false")
        conn.execute("ALTER TABLE answer_rating ADD COLUMN IF NOT EXISTS wrong_reason text NOT NULL DEFAULT ''")
        conn.execute("CREATE INDEX IF NOT EXISTS answer_rating_tenant ON answer_rating (tenant_id, updated_at DESC)")
        conn.execute("INSERT INTO test_case_seeded (tenant_id) SELECT DISTINCT tenant_id FROM test_case ON CONFLICT DO NOTHING")
    _ready = True


def _seed(t: tenancy.Tenant) -> None:
    """An organisation without cases starts with cases drawn from its own dashboards and catalog (once)."""
    _ensure()
    if t.tenant_id in _seeded:
        return
    if not store._q("SELECT 1 FROM test_case_seeded WHERE tenant_id=%s", (t.tenant_id,), one=True):
        try:
            cases = default_cases(t)
        except Exception:  # noqa: BLE001 — no default cases is not an error; people add their own
            cases = []
        claimed = store._q("INSERT INTO test_case_seeded (tenant_id) VALUES (%s) ON CONFLICT DO NOTHING RETURNING tenant_id",
                           (t.tenant_id,), one=True)
        if claimed:
            for c in cases:
                store._q("INSERT INTO test_case (tenant_id, name, kind, input, expected_sql, tolerance_pct, expected_text) "
                         "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                         (t.tenant_id, c["name"], c["kind"], c["input"], c["expected_sql"], c["tolerance_pct"], c["expected_text"]))
    _seeded.add(t.tenant_id)


def _tenant_by_id(tenant_id: str | None) -> tenancy.Tenant | None:
    return next((x for x in tenancy.all_tenants() if x.tenant_id == tenant_id), None)


def _case_of(t: tenancy.Tenant, case_id: int) -> dict[str, Any]:
    """A case of the caller's organisation, or 404 (another organisation's case does not exist for them)."""
    _ensure()
    row = store._q("SELECT * FROM test_case WHERE id=%s AND tenant_id=%s", (case_id, t.tenant_id), one=True)
    if not row:
        raise HTTPException(404, "No such test")
    return row


def _run_of(t: tenancy.Tenant, run_id: int) -> dict[str, Any]:
    _ensure()
    row = store._q("SELECT r.id FROM test_run r JOIN test_case c ON c.id = r.case_id WHERE r.id=%s AND c.tenant_id=%s",
                   (run_id, t.tenant_id), one=True)
    if not row:
        raise HTTPException(404, "No such run")
    return row


class Case(BaseModel):
    name: str
    kind: Literal["chat", "tile", "kpi"]
    input: str
    expected_sql: str = ""
    tolerance_pct: float = 0.5
    expected_text: str = ""


def _cases(t: tenancy.Tenant) -> list[dict[str, Any]]:
    _seed(t)
    rows = store._q("""
        SELECT c.*, r.id AS run_id, r.status AS last_status, r.started_at AS last_started, r.finished_at AS last_finished,
               r.result->'checks' AS last_checks, (r.result->>'seconds')::numeric AS last_seconds
          FROM test_case c
          LEFT JOIN LATERAL (SELECT * FROM test_run WHERE case_id = c.id ORDER BY started_at DESC LIMIT 1) r ON true
         WHERE c.tenant_id = %s
         ORDER BY c.id""", (t.tenant_id,))
    for r in rows:
        r["tolerance_pct"] = float(r["tolerance_pct"])
        r["running"] = r["id"] in _running
    return rows


# ---------------------------------------------------------------- figures as the app shows them

_MONTHS = "Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec"
_DATES = [re.compile(r"\b\d{4}-\d{2}-\d{2}\b"), re.compile(rf"\b\d{{1,2}} ({_MONTHS})[a-z]* \d{{4}}\b"),
          re.compile(rf"\b({_MONTHS})[a-z]* \d{{2,4}}\b")]
_FIGURE = re.compile(r"([−-])?(\$)?(\d[\d,]*(?:\.\d+)?)([KMB%])?(?!\w|\.\d)")  # a full stop after a figure ends the sentence
_UNIT = {"K": 1e3, "M": 1e6, "B": 1e9, "%": 0.01}


def displayed(text: str) -> list[dict[str, Any]]:
    """Figures as the app writes them ($3.6B, $412.3M, 9.3%, 1,234, −$2.1M), each with the rounding step of its display;
    dates are not figures."""
    clean = text or ""
    for d in _DATES:
        clean = d.sub(" ", clean)
    out = []
    for m in _FIGURE.finditer(clean):
        try:
            v = float(m.group(3).replace(",", ""))
        except ValueError:
            continue
        unit = m.group(4)
        v *= _UNIT.get(unit or "", 1)
        if m.group(1):
            v = -v
        decimals = len((m.group(3).split(".") + [""])[1])
        out.append({"raw": m.group(0).strip(), "value": v, "step": _UNIT.get(unit or "", 1) * 10 ** -decimals,
                    "amount": bool(m.group(2) or unit)})
    return out


def _close(a: float, b: float, tol_pct: float, step: float = 0) -> bool:
    return abs(a - b) <= max(abs(b) * (tol_pct / 100), step / 2 + 1e-9)


def _numbers_of(rows: list[dict[str, Any]]) -> list[float]:
    out = []
    for r in rows or []:
        for v in r.values():
            if isinstance(v, bool):
                continue
            n = _num(v) if isinstance(v, (int, float)) or (isinstance(v, str) and v.strip()) else None
            if n is not None and not (isinstance(v, str) and _DATES[0].fullmatch(v.strip())):
                out.append(n)
    return out


def _plain(rows: list[dict[str, Any]], n: int = 50) -> list[dict[str, Any]]:
    return json.loads(json.dumps((rows or [])[:n], default=str))


# ---------------------------------------------------------------- what the app gives, per kind


def _records(v: Any) -> list[dict[str, Any]]:
    """The chat agent's executed rows: usually a one-item list holding a JSON-records string."""
    if isinstance(v, list) and len(v) == 1 and isinstance(v[0], str):
        v = v[0]
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except ValueError:
            return []
    if isinstance(v, dict):
        v = v.get("rows") or v.get("data") or [v]
    return [r for r in v if isinstance(r, dict)] if isinstance(v, list) else []


def _ask_chat(question: str, uid: str) -> dict[str, Any]:
    """The question through the chat agent, as this person (so on their organisation's data), without a conversation."""
    req = urllib.request.Request(CHAT_URL, data=json.dumps({"question": question}).encode(),
                                 headers={"Content-Type": "application/json", "Accept": "text/event-stream",
                                          tenancy.USER_HEADER: uid, "x-auto-ontology-source": "tests"})
    answer, error, last_sql = None, None, ""
    with urllib.request.urlopen(req, timeout=300) as resp:
        for raw in resp:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            body = line[5:].strip()
            if body == "[DONE]":
                break
            try:
                ev = json.loads(body)
            except ValueError:
                continue
            kind = ev.get("type")
            if kind == "sql":
                last_sql = str(ev.get("sql") or "") or last_sql
            elif kind == "result":
                answer = ev.get("answer") or {}
            elif kind == "error":
                error = str(ev.get("message") or "The chat agent failed")
    if answer is None:
        raise RuntimeError(error or "The chat agent gave no answer")
    return {"text": str(answer.get("response") or ""), "sql": str(answer.get("sql_code") or last_sql or ""),
            "rows": _records(answer.get("sql_response_from_db"))}


def _find_tile(t: tenancy.Tenant, uid: str, want: str, kind: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """The dashboard and tile (or headline row) a case names, on the organisation's own dashboards, default period."""
    from auto_ontology.server.packs import dashboards as D  # noqa: PLC0415

    pack = D.pack_for(t)
    w = want.strip().lower()
    for d in D.visible_dashboards(t, pack, uid):
        dash = D.dashboard(t, d["id"], None, {}, uid)
        for tile in dash["tiles"]:
            if kind == "kpi":
                if tile["type"] != "kpis":
                    continue
                row = next((r for r in tile.get("rows") or [] if str(r.get("label") or "").strip().lower() == w), None)
                if row:
                    return dash, {**tile, "row": row}
            elif tile["type"] != "kpis" and w in {str(tile.get("id") or "").lower(), str(tile.get("key") or "").lower(),
                                                    str(tile.get("title") or "").strip().lower()}:
                return dash, tile
    what = "headline figure" if kind == "kpi" else "tile"
    raise RuntimeError(f'No {what} called "{want}" on your dashboards')


def _execute(case: dict[str, Any], t: tenancy.Tenant, uid: str) -> dict[str, Any]:  # noqa: C901 (one case, its checks)
    """Run one case on the organisation's own data and return every check with its evidence."""
    from auto_ontology.server.packs import deck as DK  # noqa: PLC0415
    from auto_ontology.server.packs import insights as PI  # noqa: PLC0415

    started = time.time()
    checks: list[dict[str, Any]] = []
    evidence: dict[str, Any] = {}
    tol = float(case.get("tolerance_pct") or 0)
    kind = case["kind"]
    try:
        if kind == "chat":
            got = _ask_chat(case["input"], uid)
            ui = {"answer": got["text"], "sql": got["sql"], "rows": got["rows"]}
        elif kind == "tile":
            dash, tile = _find_tile(t, uid, case["input"], "tile")
            out = PI.get(t, uid, dash["id"], tile.get("key") or tile["id"], None, {}, False)
            answer = "\n".join([out["headline"]["text"]] + [f"{f['title']}: {f['text']}" for f in out["findings"]]
                               + [f"{a['owner']}: {a['text']}" for a in out["actions"]])
            parts = [out["headline"], *out["findings"], *out["actions"]]
            ui = {"answer": answer, "evidence": PI.evidence_text(out.get("evidence") or []), "parts": parts}
        else:
            dash, tile = _find_tile(t, uid, case["input"], "kpi")
            r = tile["row"]
            text = f"{r.get('label')}: {DK.fmt(r.get('value'), r.get('format'))}"
            if r.get("prev") is not None:
                text += f" (before {DK.fmt(r.get('prev'), r.get('format'))})"
            if r.get("how"):
                text += f" · {r['how']}"
            ui = {"answer": f"{dash['title']} — {text}", "figure": DK.fmt(r.get("value"), r.get("format"))}
        evidence.update({"answer_text": ui["answer"], "agent_sql": ui.get("sql") or None,
                         "evidence_text": ui.get("evidence")})

        expected = workspace.query(t, case["expected_sql"]) if (case.get("expected_sql") or "").strip() else []
        evidence["expected_rows"] = _plain(expected)
        exp_nums = _numbers_of(expected)
        shown_text = f"{ui['answer']}\n{ui.get('evidence') or ''}" if kind == "tile" else ui["answer"]
        shown = displayed(ui["figure"] if kind == "kpi" else shown_text)  # a headline figure: its value, not the one before
        if kind == "chat":  # the result table under the answer is shown too
            shown += [{"raw": str(n), "value": n, "step": 0, "amount": False} for n in _numbers_of(ui["rows"])]
        evidence["displayed_numbers"] = [d["raw"] for d in shown[:60]]

        if kind == "chat":
            if not ui["sql"]:
                checks.append({"name": "The agent shows its SQL", "pass": False, "detail": "The answer came without SQL."})
            else:
                checks.append({"name": "The agent shows its SQL", "pass": True, "detail": ui["sql"][:400]})
                try:
                    agent_rows = workspace.query(t, ui["sql"])
                    evidence["agent_rows"] = _plain(agent_rows)
                    agent_nums = _numbers_of(agent_rows)
                    miss = [e for e in exp_nums if not any(_close(a, e, tol) for a in agent_nums)]
                    checks.append({"name": "The agent's SQL returns the expected figures (run again on your data)",
                                   "pass": bool(exp_nums) and not miss,
                                   "detail": (f"Not found in the agent's result: {', '.join(f'{m:,.2f}' for m in miss[:5])}" if miss
                                              else f"{len(exp_nums)} expected figure(s) found within {tol:g}%")})
                except Exception as exc:  # noqa: BLE001
                    checks.append({"name": "The agent's SQL runs on your data", "pass": False, "detail": str(exc).splitlines()[0][:300]})
        if exp_nums:
            key = exp_nums[: 10 if kind == "chat" else 1]
            missing = [e for e in key if not any(_close(d["value"], e, tol, d["step"]) for d in shown)]
            checks.append({"name": "The evidence shows the expected figure" if kind == "tile" else "The screen shows the expected figure(s)",
                           "pass": not missing,
                           "detail": (f"Not shown: {', '.join(f'{m:,.2f}' for m in missing[:5])}" if missing
                                      else f"{len(key)} expected figure(s) shown, allowing for the display rounding")})
        if kind == "tile":
            bad = [n for p in ui["parts"] for n in p.get("ungrounded_numbers") or []]
            checks.append({"name": "Every figure in the findings is in the evidence", "pass": not bad,
                           "detail": f"Not in the evidence: {', '.join(bad[:5])}" if bad else "All figures traced to the evidence"})
        if case.get("expected_text"):
            ok = str(case["expected_text"]).lower() in shown_text.lower()
            checks.append({"name": f'The answer mentions "{case["expected_text"]}"', "pass": ok, "detail": "Found" if ok else "Not found"})
        status = "pass" if checks and all(c["pass"] for c in checks) else "fail"
        return {"status": status, "checks": checks, "evidence": evidence, "seconds": round(time.time() - started, 1)}
    except Exception as exc:  # noqa: BLE001 — a case that cannot run is a result, not a crash
        detail = exc.detail if isinstance(exc, HTTPException) else str(exc)
        return {"status": "error", "checks": checks, "evidence": evidence, "error": str(detail).splitlines()[0][:400] if detail else type(exc).__name__,
                "seconds": round(time.time() - started, 1)}


def _run(case_id: int, user_id: str) -> None:
    case = store._q("SELECT * FROM test_case WHERE id=%s", (case_id,), one=True)
    t = _tenant_by_id(case["tenant_id"]) if case else None
    if not case or t is None:
        return
    run = store._q("INSERT INTO test_run (case_id, status, user_id) VALUES (%s, 'running', %s) RETURNING id",
                   (case_id, user_id), one=True)
    result = _execute({**case, "tolerance_pct": float(case["tolerance_pct"])}, t, user_id)
    store._q("UPDATE test_run SET status=%s, result=%s, finished_at=now() WHERE id=%s",
             (result.get("status", "error"), json.dumps(result, default=str), run["id"]))
    if result.get("status") in ("pass", "fail"):
        judge_run(run["id"])  # the AI judge scores the user criteria (never fails the run)


def _start(ids: list[int], user_id: str) -> list[int]:
    with _lock:
        todo = [i for i in ids if i not in _running]
        _running.update(todo)

    def work():
        for i in todo:
            try:
                _run(i, user_id)
            finally:
                with _lock:
                    _running.discard(i)

    threading.Thread(target=work, daemon=True).start()
    return todo


def _who(request: Request) -> tuple[tenancy.Tenant, str]:
    """The caller and their organisation (401 without a user, 403 without an organisation)."""
    uid = _user(request) or ""
    return workspace.tenant_of(uid), uid


@router.get("/tests")
async def list_cases(request: Request) -> list:
    t, _ = _who(request)
    return json.loads(json.dumps(await run_in_threadpool(_cases, t), default=str))


@router.get("/tests/context")
async def context(request: Request) -> dict:
    """What a new case can name on the caller's own dashboards (tiles and headline figures) and an example SQL."""
    t, uid = _who(request)

    def go():
        from auto_ontology.server.packs import dashboards as D  # noqa: PLC0415

        pack = D.pack_for(t)
        profile = t.profile or {}
        tiles, labels = [], []
        for d in D.visible_dashboards(t, pack, uid):
            for x in d.get("tiles", []):
                if not D.applies(x, profile):
                    continue
                if x.get("type") == "kpis":
                    labels += [c for c in x.get("cards") or [] if c not in labels]
                elif x.get("type") != "forecast" and x.get("title") and x["title"] not in tiles:
                    tiles.append(x["title"])
        _seed(t)
        example = store._q("SELECT expected_sql FROM test_case WHERE tenant_id=%s AND expected_sql <> '' "
                           "ORDER BY length(expected_sql), id LIMIT 1", (t.tenant_id,), one=True)
        return {"organisation": t.display_name, "tiles": tiles[:30], "kpis": labels[:30],
                "sql_example": (example or {}).get("expected_sql") or "SELECT count(*) FROM …"}

    return await run_in_threadpool(go)


@router.post("/tests")
async def create_case(c: Case, request: Request) -> dict:
    t, _ = _who(request)
    await run_in_threadpool(_ensure)
    row = await run_in_threadpool(store._q, "INSERT INTO test_case (tenant_id, name, kind, input, expected_sql, tolerance_pct, expected_text) "
                                  "VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                                  (t.tenant_id, c.name, c.kind, c.input, c.expected_sql, c.tolerance_pct, c.expected_text), True)
    return {"id": row["id"]}


@router.put("/tests/{case_id}")
async def update_case(case_id: int, c: Case, request: Request) -> dict:
    t, _ = _who(request)
    await run_in_threadpool(_case_of, t, case_id)
    await run_in_threadpool(store._q, "UPDATE test_case SET name=%s, kind=%s, input=%s, expected_sql=%s, tolerance_pct=%s, expected_text=%s, "
                            "updated_at=now() WHERE id=%s AND tenant_id=%s",
                            (c.name, c.kind, c.input, c.expected_sql, c.tolerance_pct, c.expected_text, case_id, t.tenant_id))
    return {"id": case_id}


@router.delete("/tests/{case_id}")
async def delete_case(case_id: int, request: Request) -> dict:
    t, _ = _who(request)
    await run_in_threadpool(_case_of, t, case_id)
    await run_in_threadpool(store._q, "DELETE FROM test_case WHERE id=%s AND tenant_id=%s", (case_id, t.tenant_id))
    return {"deleted": case_id}


@router.post("/tests/{case_id}/run")
async def run_case(case_id: int, request: Request) -> dict:
    t, uid = _who(request)
    await run_in_threadpool(_case_of, t, case_id)
    return {"started": _start([case_id], uid)}


@router.post("/tests/run-all")
async def run_all(request: Request) -> dict:
    t, uid = _who(request)
    ids = [r["id"] for r in await run_in_threadpool(_cases, t)]
    return {"started": _start(ids, uid)}


@router.get("/tests/{case_id}/runs")
async def runs(case_id: int, request: Request, limit: int = 5) -> list:
    t, uid = _who(request)

    def go():
        _case_of(t, case_id)
        rows = store._q("""
            SELECT r.id, r.status, r.result, r.started_at, r.finished_at, r.rubric,
                   (SELECT jsonb_build_object('scores', rr.scores, 'comment', rr.comment, 'updated_at', rr.updated_at)
                      FROM run_rating rr WHERE rr.run_id = r.id AND rr.user_id = %s) AS my_rating,
                   (SELECT count(*) FROM run_rating rr WHERE rr.run_id = r.id) AS ratings
              FROM test_run r WHERE r.case_id=%s ORDER BY r.started_at DESC LIMIT %s""",
                        (uid or "", case_id, max(1, min(limit, 20))))
        for r in rows:
            r["user_scores"] = _user_averages("run_rating", "run_id", r["id"])
        return rows

    return json.loads(json.dumps(await run_in_threadpool(go), default=str))


@router.post("/tests/check-sql")
async def check_sql(body: dict, request: Request) -> dict:
    """Preview the ground truth of an expected SQL on the caller's own data (read only), while writing it."""
    t, _ = _who(request)
    sql = str(body.get("sql") or "").strip().rstrip(";")
    if not sql.lower().startswith(("select", "with")):
        raise HTTPException(400, "Only SELECT queries can be an expectation")
    try:
        rows = await run_in_threadpool(workspace.query, t, sql)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"The query failed: {str(exc).splitlines()[0][:300]}") from exc
    return {"rows": _plain(rows, 20)}


# ---------------------------------------------------------------- user criteria: AI judge and ratings


def _user(request: Request, required: bool = True) -> str | None:
    uid = request.headers.get("x-auto-ontology-user-id")
    if required and not uid:
        raise HTTPException(401, "No user")
    return uid


class Score(BaseModel):
    id: str = Field(description="The criterion id")
    score: int = Field(ge=1, le=5, description="1 fails, 2 weak, 3 acceptable, 4 good, 5 excellent")
    reason: str = Field(description="One short sentence on why, naming what in the answer led to the score")


class Judged(BaseModel):
    scores: list[Score]


JUDGE_SYSTEM = """You judge one answer of the analytics assistant of {org} the way its users would.
Whose data it is: {brief}
Score these criteria (score each one listed, 1-5, with one short reason):
{criteria}

How to score:
- Factual Accuracy follows the ground-truth checks: if a figure check failed, accuracy is at most 2; if all
  passed, judge the conclusions and wording around the figures.
- Response Efficiency weighs the response time (under 20 s is quick, over 60 s is slow) and needless words.
- Context Awareness: does the answer respect the reader's preferences and the business context given below.
- Transparency & Sources: can the reader see what it rests on (the SQL, the source table, the evidence).
- Insight Quality: does it say what matters or what drives the figures, beyond repeating them.
- Visualization Quality: judge the visual described (chart or table type and whether it fits the data);
  when nothing about a visual is known, score what the evidence shows and say so.
Be strict and concrete; a 5 is rare. Reasons in plain English, one sentence each."""


def _clip(rows: Any, n: int) -> str:
    try:
        return json.dumps((rows or [])[:n], default=str)[:2500]
    except Exception:  # noqa: BLE001
        return ""


def judge_run(run_id: int) -> dict[str, Any] | None:  # noqa: C901 (one prompt, one store)
    """Score a finished run on the criteria that apply to its kind; stored with the run."""
    _ensure()
    row = store._q("SELECT r.id, r.result, r.user_id, c.kind, c.input, c.expected_text, c.name, c.tenant_id FROM test_run r "
                   "JOIN test_case c ON c.id = r.case_id WHERE r.id=%s", (run_id,), one=True)
    if not row or not row.get("result"):
        return None
    res, kind = row["result"], row["kind"]
    t = _tenant_by_id(row.get("tenant_id"))
    applies = APPLIES.get(kind, CRITERIA)
    ev = res.get("evidence") or {}
    prefs = ""
    try:
        from . import personal  # noqa: PLC0415
        prefs = personal.persona_prompt(row.get("user_id")) if row.get("user_id") else ""
    except Exception:  # noqa: BLE001
        prefs = ""
    checks = "\n".join(f"- {'PASS' if c.get('pass') else 'FAIL'} {c.get('name')}: {c.get('detail')}" for c in res.get("checks") or [])
    what = {"chat": f"The question asked in the chat: {row['input']}",
            "tile": f"The AI analysis of the dashboard tile '{row['input']}' (shown in its pop-up)",
            "kpi": f"The headline figure '{row['input']}' as shown on the dashboard"}[kind]
    ask = (f"{what}\n\nWhat the user saw:\n{(ev.get('answer_text') or '')[:3000]}\n\n"
           f"Evidence shown with it:\n{(ev.get('evidence_text') or '—')[:1500]}\n\n"
           f"The agent's SQL:\n{ev.get('agent_sql') or '—'}\n\nThe agent's rows (first 15): {_clip(ev.get('agent_rows'), 15)}\n"
           f"Ground truth rows (first 10): {_clip(ev.get('expected_rows'), 10)}\n\n"
           f"Ground-truth checks:\n{checks or '—'}\n\nResponse time: {res.get('seconds', '?')} s\n\n"
           f"The reader's preferences and context:\n{prefs or 'none recorded'}")
    criteria = "\n".join(f"- {c['id']}: {c['name']} - {c['question']}" for c in RUBRIC if c["id"] in applies)
    out, rubric = None, None
    try:
        from langchain_core.messages import HumanMessage, SystemMessage  # noqa: PLC0415

        from auto_ontology.utils.llm_invoke import get_llm_client, invoke_with_structured_output  # noqa: PLC0415

        llm = get_llm_client(model=str(getattr(get_llm_client(), "model_name", "")) + "-fast", max_tokens=1500)
        out = invoke_with_structured_output(llm, [SystemMessage(content=JUDGE_SYSTEM.format(
            org=t.display_name if t else "the organisation", brief=workspace.brief(t) if t else "", criteria=criteria)),
                                                   HumanMessage(content=ask)], Judged)
    except Exception as exc:  # noqa: BLE001
        rubric = {"error": f"The judge could not run: {exc}", "applies": applies}
    if out is not None:
        got = {s.id: s for s in out.scores if s.id in applies}
        rubric = {
            "applies": applies,
            "scores": {cid: ({"score": got[cid].score, "reason": got[cid].reason.strip()} if cid in got else None)
                       for cid in applies},
            "na": [c for c in CRITERIA if c not in applies],
            "judged_at": datetime.now(timezone.utc).isoformat(),
        }
    elif rubric is None:
        rubric = {"error": "The judge gave no usable answer", "applies": applies}
    store._q("UPDATE test_run SET rubric=%s WHERE id=%s", (json.dumps(rubric), run_id))
    return rubric


def _clean_scores(scores: dict[str, Any]) -> dict[str, int]:
    out = {}
    for k, v in (scores or {}).items():
        if k in CRITERIA and v is not None:
            try:
                n = int(v)
            except (TypeError, ValueError):
                continue
            if 1 <= n <= 5:
                out[k] = n
    return out


def _user_averages(table: str, key_col: str, key: Any) -> dict[str, Any]:
    rows = store._q(f"SELECT scores FROM {table} WHERE {key_col}=%s", (key,)) or []
    agg: dict[str, list[int]] = {}
    for r in rows:
        for k, v in (r["scores"] or {}).items():
            agg.setdefault(k, []).append(int(v))
    return {k: {"avg": round(sum(v) / len(v), 2), "n": len(v)} for k, v in agg.items()}


@router.get("/tests/rubric/criteria")
async def rubric_criteria() -> dict:
    return {"criteria": RUBRIC, "applies": APPLIES, "bar": {"p0_avg": BAR_AVG, "p0_min": BAR_MIN}}


@router.post("/tests/runs/{run_id}/judge")
async def judge(run_id: int, request: Request) -> dict:
    t, _ = _who(request)
    await run_in_threadpool(_run_of, t, run_id)
    rubric = await run_in_threadpool(judge_run, run_id)
    if rubric is None:
        raise HTTPException(404, "No finished run with this id")
    return rubric


class RatingIn(BaseModel):
    scores: dict[str, int | None] = Field(default_factory=dict)
    comment: str = Field(default="", max_length=2000)


@router.put("/tests/runs/{run_id}/rating")
async def rate_run(run_id: int, body: RatingIn, request: Request) -> dict:
    t, uid = _who(request)

    def go():
        _run_of(t, run_id)
        scores = _clean_scores(body.scores)
        store._q("INSERT INTO run_rating (run_id, user_id, scores, comment) VALUES (%s,%s,%s,%s) "
                 "ON CONFLICT (run_id, user_id) DO UPDATE SET scores=EXCLUDED.scores, comment=EXCLUDED.comment, updated_at=now()",
                 (run_id, uid, json.dumps(scores), body.comment.strip()))
        return {"run_id": run_id, "scores": scores, "comment": body.comment.strip(),
                "user_scores": _user_averages("run_rating", "run_id", run_id)}

    return json.loads(json.dumps(await run_in_threadpool(go), default=str))


class AnswerRatingIn(BaseModel):
    question: str = Field(default="", max_length=4000)
    answer_text: str = Field(default="", max_length=20000)
    thumb: Literal["up", "down"] | None = None
    scores: dict[str, int | None] = Field(default_factory=dict)
    comment: str = Field(default="", max_length=2000)
    flagged_wrong: bool = False
    wrong_reason: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def _reason_with_flag(self) -> AnswerRatingIn:
        # a flag says what is wrong, so the answer can be checked; a flag is also a thumbs down
        if self.flagged_wrong:
            if not self.wrong_reason.strip():
                raise ValueError("Say what is wrong with the answer")
            self.thumb = "down"
        else:
            self.wrong_reason = ""
        return self


@answers_router.put("/tests/answers/{message_id}/rating")
async def rate_answer(message_id: str, body: AnswerRatingIn, request: Request) -> dict:
    uid = _user(request)
    if not message_id or len(message_id) > 200:
        raise HTTPException(400, "A message id is needed")

    def go():
        _ensure()
        scores = _clean_scores(body.scores)
        row = store._q("""
            INSERT INTO answer_rating (message_id, user_id, question, answer_text, thumb, scores, comment, tenant_id,
                                       flagged_wrong, wrong_reason)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (message_id, user_id) DO UPDATE SET
                question=CASE WHEN EXCLUDED.question <> '' THEN EXCLUDED.question ELSE answer_rating.question END,
                answer_text=CASE WHEN EXCLUDED.answer_text <> '' THEN EXCLUDED.answer_text ELSE answer_rating.answer_text END,
                thumb=EXCLUDED.thumb, scores=EXCLUDED.scores, comment=EXCLUDED.comment,
                flagged_wrong=EXCLUDED.flagged_wrong, wrong_reason=EXCLUDED.wrong_reason, updated_at=now()
            RETURNING message_id, thumb, scores, comment, flagged_wrong, wrong_reason, updated_at""",
                        (message_id, uid, body.question.strip(), body.answer_text.strip()[:20000], body.thumb,
                         json.dumps(scores), body.comment.strip(), workspace.tenant_id_of_user(uid) or tenancy.REFERENCE_TENANT,
                         body.flagged_wrong, body.wrong_reason.strip()),
                        one=True)
        return row

    return json.loads(json.dumps(await run_in_threadpool(go), default=str))


@answers_router.get("/tests/answers/ratings")
async def my_answer_ratings(request: Request, ids: str = "") -> dict:
    """The caller's ratings of these chat answers (comma-separated message ids), for the chat's buttons."""
    uid = _user(request)
    wanted = [i for i in ids.split(",") if i][:200]
    if not wanted:
        return {"ratings": {}}

    def go():
        _ensure()
        rows = store._q("SELECT message_id, thumb, scores, comment, flagged_wrong, wrong_reason, updated_at FROM answer_rating "
                        "WHERE user_id=%s AND message_id = ANY(%s)", (uid, wanted))
        return {"ratings": {r["message_id"]: r for r in rows}}

    return json.loads(json.dumps(await run_in_threadpool(go), default=str))


def _bar(per: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Every P0 average at least 4 and no single P0 rating below 3."""
    reasons, rated = [], False
    for cid in P0:
        p = per.get(cid) or {}
        if not p.get("n"):
            continue
        rated = True
        name = next(c["name"] for c in RUBRIC if c["id"] == cid)
        if p["avg"] < BAR_AVG:
            reasons.append(f"{name} averages {p['avg']} (below {BAR_AVG:g})")
        if p.get("min") is not None and p["min"] < BAR_MIN:
            reasons.append(f"{name} has a rating of {p['min']} (below {BAR_MIN})")
    missing = [next(c["name"] for c in RUBRIC if c["id"] == cid) for cid in P0 if not (per.get(cid) or {}).get("n")]
    return {"rated": rated, "meets": rated and not reasons and not missing, "reasons": reasons, "missing": missing}


@router.get("/tests/rubric")
async def rubric_summary(request: Request) -> dict:
    """Per criterion the AI judge's and the users' averages, the bar, and the rated answers and runs, of the caller's
    own organisation."""
    t, uid = _who(request)
    tid = t.tenant_id

    def go():
        _ensure()
        ai: dict[str, list[int]] = {}
        latest = store._q("""
            SELECT DISTINCT ON (r.case_id) r.id, r.case_id, r.rubric, r.status, r.started_at, c.name, c.kind, c.input
              FROM test_run r JOIN test_case c ON c.id = r.case_id
             WHERE r.rubric ? 'scores' AND c.tenant_id = %s ORDER BY r.case_id, r.started_at DESC""", (tid,)) or []
        for r in latest:
            for cid, v in (r["rubric"].get("scores") or {}).items():
                if v and v.get("score"):
                    ai.setdefault(cid, []).append(int(v["score"]))
        users: dict[str, list[int]] = {}
        run_rows = store._q("""
            SELECT rr.run_id, rr.user_id, rr.scores, rr.comment, rr.updated_at, c.name, c.kind, c.input, r.rubric
              FROM run_rating rr JOIN test_run r ON r.id = rr.run_id JOIN test_case c ON c.id = r.case_id
             WHERE c.tenant_id = %s ORDER BY rr.updated_at DESC LIMIT 100""", (tid,)) or []
        ans_rows = store._q("""SELECT message_id, user_id, question, answer_text, thumb, scores, comment, updated_at
                                 FROM answer_rating WHERE tenant_id = %s ORDER BY updated_at DESC LIMIT 100""", (tid,)) or []
        for r in list(run_rows) + list(ans_rows):
            for cid, v in (r["scores"] or {}).items():
                users.setdefault(cid, []).append(int(v))

        def stats(d: dict[str, list[int]]) -> dict[str, dict[str, Any]]:
            return {k: {"avg": round(sum(v) / len(v), 2), "n": len(v), "min": min(v)} for k, v in d.items() if v}

        ai_s, user_s = stats(ai), stats(users)
        items = []
        for r in ans_rows:
            items.append({"type": "answer", "id": r["message_id"], "title": r["question"] or "Chat answer",
                          "text": (r["answer_text"] or "")[:600], "thumb": r["thumb"], "scores": r["scores"],
                          "comment": r["comment"], "updated_at": r["updated_at"], "mine": r["user_id"] == uid})
        for r in run_rows:
            items.append({"type": "run", "id": r["run_id"], "title": r["name"], "text": r["input"], "kind": r["kind"],
                          "scores": r["scores"], "comment": r["comment"], "updated_at": r["updated_at"],
                          "ai": (r["rubric"] or {}).get("scores"), "mine": r["user_id"] == uid})
        for r in latest:
            if not any(i["type"] == "run" and i["id"] == r["id"] for i in items):
                items.append({"type": "run", "id": r["id"], "title": r["name"], "text": r["input"], "kind": r["kind"],
                              "scores": {}, "comment": "", "updated_at": r["started_at"],
                              "ai": (r["rubric"] or {}).get("scores"), "mine": False, "ai_only": True})
        items.sort(key=lambda i: str(i["updated_at"]), reverse=True)
        return {
            "criteria": RUBRIC,
            "ai": ai_s, "users": user_s,
            "bar": {"users": _bar(user_s), "ai": _bar(ai_s), "p0_avg": BAR_AVG, "p0_min": BAR_MIN},
            "counts": {"answers": len(ans_rows), "run_ratings": len(run_rows), "judged_runs": len(latest),
                       "thumbs_up": sum(1 for r in ans_rows if r["thumb"] == "up"),
                       "thumbs_down": sum(1 for r in ans_rows if r["thumb"] == "down")},
            "items": items[:80],
        }

    return json.loads(json.dumps(await run_in_threadpool(go), default=str))
