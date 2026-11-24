"""Compare today's chat with the Chief of Staff on one question set (ADR-21 §6).

Every question goes to both paths for the same person: today's chat through the real API (``/api/chat/completions``,
signed identity, no conversation) and the Chief of Staff in-process (``sidekick.agent.start``). Ground truth is SQL
run now on the organisation's warehouse (or the platform's approved forecast); nothing is typed into the set.

For today's chat the organisation's "Chief of Staff on" setting is switched off for the run and put back to what it
was afterwards; both changes are written to the admin audit with the reason. Drafts are recorded as proposals only —
nothing is kept or created.

    python -m auto_ontology.harness.eval.compare --user <user id> [--questions corvane.yaml] [--only D01,F01]
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import statistics
import time
from datetime import date
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).parent
_NUM = re.compile(r"(?<![\w.])[-−–]?\$?\s?(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?\s*(%|bn|billion|b\b|million|mn|m\b|k\b|thousand)?",
                  re.I)


# --------------------------------------------------------------------------- ground truth


def truth(q: dict[str, Any], tenant_id: str, database: str) -> list[Any]:
    """The acceptable values for a figure or text question, from the data now."""
    from auto_ontology.server.packs import tenantdb  # noqa: PLC0415

    exp = q["expect"]
    out: list[Any] = []
    if exp.get("sql"):
        rows = tenantdb.query(database, exp["sql"])
        if rows:
            out.append(next(iter(rows[0].values())))
    if exp.get("forecast_card"):
        from auto_ontology.server.predict import approved  # noqa: PLC0415

        card = approved.card(tenant_id, int(exp["forecast_card"]))
        if card:
            out.append(card["next"]["value"] if exp["kind"] == "figure" else str(card["approved_by"]).split(" · ")[0])
    return out


# --------------------------------------------------------------------------- grading


def numbers(text: str) -> list[float]:
    """Every number written in *text*, with a scaled reading too when a unit word follows (2.8 billion → 2800)."""
    out: list[float] = []
    for m in _NUM.finditer(text or ""):
        whole = float(m.group(1).replace(",", "") + ("." + m.group(2) if m.group(2) else ""))
        out.append(whole)
        unit = (m.group(3) or "").lower()
        if unit in ("bn", "billion", "b"):
            out.append(whole * 1000)
        if unit in ("k", "thousand"):
            out.append(whole / 1000)
    return out


def figure_ok(text: str, expected: list[Any], tol_pct: float) -> bool:
    for e in expected:
        try:
            v = abs(float(e))
        except (TypeError, ValueError):
            continue
        for n in numbers(text):
            n = abs(n)
            # small values (rates, ratios) get no absolute slack beyond the relative tolerance
            if math.isclose(n, v, rel_tol=tol_pct / 100.0, abs_tol=0.05 if v >= 5 else 0.0) or (v >= 10 and abs(n - v) <= 0.5):
                return True
    return False


def grade(q: dict[str, Any], out: dict[str, Any], expected: list[Any], path: str) -> tuple[str, str]:
    """('pass' | 'fail' | 'n/a', why)."""
    exp = q["expect"]
    kind = exp["kind"]
    text = out.get("answer") or ""
    if out.get("error"):
        return "fail", f"error: {out['error'][:120]}"
    if kind in ("asks", "draft", "tool") and path == "chat":
        return "n/a", "today's chat has no questions, drafts or these tools"
    pending0 = out.get("pending") or {}
    if kind in ("figure", "text_sql", "contains") and pending0.get("kind") == "question":
        return "asked", "asked first instead of answering"
    if kind == "figure":
        if not expected:
            return "fail", "no ground truth"
        return ("pass", "figure found") if figure_ok(text, expected, float(exp.get("tolerance_pct", 1))) else \
            ("fail", f"expected {', '.join(_fmt(e) for e in expected)}")
    if kind == "text_sql":
        hit = any(str(e).casefold() in text.casefold() for e in expected if e)
        return ("pass", "named") if hit else ("fail", f"expected one of {expected}")
    if kind == "contains":
        hit = any(p.casefold() in text.casefold() for p in exp["any"])
        return ("pass", "wording found") if hit else ("fail", "none of the expected wording")
    pending = out.get("pending") or {}
    if kind == "asks":
        return ("pass", "asked") if pending.get("kind") == "question" else ("fail", "did not ask")
    if kind == "draft":
        ok = pending.get("kind") == "approval" and pending.get("proposal_kind") == exp["draft"]
        if not ok and pending.get("kind") == "question":
            return "pass", "asked first (the draft follows the answer)"
        return ("pass", "draft waits for Keep") if ok else ("fail", f"no {exp['draft']} draft")
    if kind == "tool":
        return ("pass", "tool used") if exp["tool"] in (out.get("tools_tried") or []) else ("fail", f"{exp['tool']} not tried")
    return "fail", f"unknown expectation {kind}"


def _fmt(v: Any) -> str:
    try:
        return f"{float(v):,.2f}"
    except (TypeError, ValueError):
        return str(v)


# --------------------------------------------------------------------------- the two paths


def _wait_healthy(api: str, seconds: int = 300) -> None:
    """Wait for the API to answer again (a restart of the local stack during a run is not the chat's fault)."""
    import httpx  # noqa: PLC0415

    end = time.time() + seconds
    while time.time() < end:
        try:
            if httpx.get(f"{api}/api/health", timeout=5).status_code < 500:
                return
        except Exception:  # noqa: BLE001
            pass
        time.sleep(5)


def run_chat(question: str, user_id: str, api: str) -> dict[str, Any]:
    """Today's chat, once more after the API is back when the stack itself was down (marked ``retried``)."""
    out = _run_chat(question, user_id, api)
    if out.get("error") and ("ConnectError" in out["error"] or "RemoteProtocolError" in out["error"]):
        _wait_healthy(api)
        out = {**_run_chat(question, user_id, api), "retried": out["error"][:80]}
    return out


def _run_chat(question: str, user_id: str, api: str) -> dict[str, Any]:
    import httpx  # noqa: PLC0415

    from auto_ontology.server.identity import signed_headers  # noqa: PLC0415

    t0 = time.perf_counter()
    answer, sql, error = "", None, None
    try:
        with httpx.stream("POST", f"{api}/api/chat/completions", json={"question": question},
                          headers={**signed_headers(user_id), "x-auto-ontology-source": "eval"}, timeout=300) as r:
            if r.status_code != 200:
                error = f"HTTP {r.status_code}: {r.read().decode()[:200]}"
            for line in r.iter_lines():
                if not line.startswith("data: {"):
                    continue
                ev = json.loads(line[6:])
                if ev.get("type") == "result":
                    answer = ev["answer"].get("response") or ""
                    sql = ev["answer"].get("sql_code")
                elif ev.get("type") == "error":
                    error = ev.get("message") or "error"
    except Exception as exc:  # noqa: BLE001
        error = f"{type(exc).__name__}: {exc}"
    return {"answer": answer, "sql": sql, "error": error, "ms": int((time.perf_counter() - t0) * 1000)}


def run_cos(question: str, user_id: str) -> dict[str, Any]:
    """The Chief of Staff, once more when the model proxy timed out (marked ``retried``)."""
    out = _run_cos(question, user_id)
    if out.get("error") and "Timeout" in out["error"]:
        out = {**_run_cos(question, user_id), "retried": out["error"][:80]}
    return out


def _run_cos(question: str, user_id: str) -> dict[str, Any]:
    from auto_ontology.harness.sidekick import agent  # noqa: PLC0415

    t0 = time.perf_counter()
    try:
        r = agent.start(user_id, question)
    except Exception as exc:  # noqa: BLE001
        return {"answer": "", "error": f"{type(exc).__name__}: {exc}", "ms": int((time.perf_counter() - t0) * 1000)}
    pending = r.get("pending")
    text = r.get("answer") or ""
    if pending and pending.get("kind") == "question":
        text = pending.get("question", "")
    elif pending:
        text = pending.get("summary", "")
    return {"answer": text, "pending": pending, "tools_used": r.get("tools_used"),
            "tools_tried": sorted({s["tool"] for s in r.get("steps") or []}), "steps": len(r.get("steps") or []),
            "error": None, "ms": int((time.perf_counter() - t0) * 1000)}


# --------------------------------------------------------------------------- report


def _p95(xs: list[int]) -> int:
    xs = sorted(xs)
    return xs[max(0, math.ceil(0.95 * len(xs)) - 1)] if xs else 0


def report(rows: list[dict[str, Any]], meta: dict[str, Any]) -> str:
    groups = sorted({r["group"] for r in rows}, key=lambda g: [r["group"] for r in rows].index(g))
    lines = [f"# Today's chat vs the Chief of Staff — {meta['tenant']}, {meta['date']}", "",
             *( [f"Run in {meta['batches']} batches (memory of the local stack)."] if meta.get("batches") else [] ),
             *( [f"Regraded {meta['regraded']} on the stored answers (no new run).", ""] if meta.get("regraded") else [] ),
             f"{len(rows)} questions; ground truth is SQL run at evaluation time (`{meta['questions']}`). "
             "n/a: today's chat has no interview, drafts or these tools.", "",
             "| Group | Today's chat | Chief of Staff |", "|---|---|---|"]  # noqa: E501
    for g in groups:
        rs = [r for r in rows if r["group"] == g]

        def score(path: str) -> str:
            graded = [r for r in rs if r[path]["grade"] not in ("n/a", "asked")]
            asked = sum(r[path]["grade"] == "asked" for r in rs)
            if not graded:
                return f"asked {asked}" if asked else "n/a"
            return f"{sum(r[path]['grade'] == 'pass' for r in graded)} / {len(graded)}" + (f" (+{asked} asked first)" if asked else "")
        lines.append(f"| {g} | {score('chat')} | {score('cos')} |")
    for path in ("chat", "cos"):
        ms = [r[path]["ms"] for r in rows if not r[path].get("error")]
        graded = [r for r in rows if r[path]["grade"] not in ("n/a", "asked")]
        meta.setdefault("totals", {})[path] = {
            "passed": sum(r[path]["grade"] == "pass" for r in graded), "graded": len(graded),
            "median_s": round(statistics.median(ms) / 1000, 1) if ms else None,
            "p95_s": round(_p95(ms) / 1000, 1) if ms else None}
    t = meta["totals"]
    lines += ["", "| | Today's chat | Chief of Staff |", "|---|---|---|",
             f"| Correct (of graded) | {t['chat']['passed']} / {t['chat']['graded']} | {t['cos']['passed']} / {t['cos']['graded']} |",
             f"| Median time | {t['chat']['median_s']} s | {t['cos']['median_s']} s |",
             f"| p95 time | {t['chat']['p95_s']} s | {t['cos']['p95_s']} s |", "",
             "", "## Per question", "", "| Id | Question | Today's chat | Chief of Staff |", "|---|---|---|---|"]
    for r in rows:
        def cell(path: str) -> str:
            o = r[path]
            mark = {"pass": "✓", "fail": "✕", "n/a": "–", "asked": "?"}[o["grade"]]
            return f"{mark} {o['why']} · {o['ms'] / 1000:.1f} s" + (" · retried" if o.get("retried") else "")
        lines.append(f"| {r['id']} | {r['question']} | {cell('chat')} | {cell('cos')} |")
    lines += ["", "## Answers", ""]
    for r in rows:
        lines += [f"**{r['id']}** {r['question']}", "",
                  f"- Today's chat: {(r['chat'].get('answer') or r['chat'].get('error') or '')[:400]!r}",
                  f"- Chief of Staff: {(r['cos'].get('answer') or r['cos'].get('error') or '')[:400]!r}"
                  + (f" — tools: {', '.join(r['cos'].get('tools_tried') or [])}" if r['cos'].get('tools_tried') else ""),
                  ""]
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- main


def _switch(tenant_id: str, on: bool, why: str) -> bool:
    from auto_ontology.harness.sidekick import settings  # noqa: PLC0415

    before = bool(settings.get(tenant_id, "sidekick.enabled"))
    if before != on:
        settings.change(tenant_id, "compare-runner", {"sidekick.enabled": on}, why)
    return before


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", required=True)
    ap.add_argument("--questions", default=str(HERE / "questions" / "corvane.yaml"))
    ap.add_argument("--only", default="")
    ap.add_argument("--api", default=os.environ.get("AO_EVAL_API", "http://auto-ontology:3001"))
    ap.add_argument("--out", default="docs/harness/results")
    ap.add_argument("--regrade", default="", help="grade the answers of an earlier run's JSON again (no new run)")
    ap.add_argument("--tag", default="", help="a suffix for the report's file name (a batch of a larger run)")
    ap.add_argument("--merge", nargs="*", default=None, help="JSON files of batches to combine into one report")
    args = ap.parse_args(argv)
    if args.regrade:
        return _regrade(Path(args.regrade), Path(args.questions))
    if args.merge:
        return _merge([Path(p) for p in args.merge], Path(args.out), args.tag or "merged")
    spec = yaml.safe_load(Path(args.questions).read_text())
    tenant, database = spec["tenant"], spec["database"]
    qs = [q for q in spec["questions"] if not args.only or q["id"] in args.only.split(",")]
    rows: list[dict[str, Any]] = []
    for q in qs:
        rows.append({"id": q["id"], "group": q["group"], "question": q["question"], "expected": truth(q, tenant, database)})
    # The run switches the Chief of Staff off and on for the whole organisation. The value from before the run is
    # kept in a marker file first: a run killed midway (19 Nov 2026, out of memory) leaves the marker, and the next
    # run restores that value instead of taking the half-way state as "what it was".
    marker = Path(args.out) / f".sidekick-enabled-before-run.{tenant}"
    if marker.exists():
        original = marker.read_text().strip() == "true"
        _switch(tenant, False, "comparison run: today's chat answers this part (ADR-21 §6)")
    else:
        original = _switch(tenant, False, "comparison run: today's chat answers this part (ADR-21 §6)")
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("true" if original else "false")
    try:
        for r, q in zip(rows, qs):
            out = run_chat(q["question"], args.user, args.api)
            out["grade"], out["why"] = grade(q, out, r["expected"], "chat")
            r["chat"] = out
            print(f"chat {q['id']}: {out['grade']} ({out['ms']} ms)", flush=True)
        _switch(tenant, True, "comparison run: the Chief of Staff answers this part (ADR-21 §6)")
        for r, q in zip(rows, qs):
            out = run_cos(q["question"], args.user)
            out["grade"], out["why"] = grade(q, out, r["expected"], "cos")
            r["cos"] = out
            print(f"cos  {q['id']}: {out['grade']} ({out['ms']} ms)", flush=True)
    finally:
        _switch(tenant, original, "comparison run finished: the setting is back to what it was")
        marker.unlink(missing_ok=True)
    meta = {"tenant": tenant, "date": date.today().isoformat(), "questions": Path(args.questions).name}
    md = report(rows, meta)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"compare-{tenant}-{meta['date']}" + (f"-{args.tag}" if args.tag else "")
    (out_dir / f"{stem}.json").write_text(json.dumps({"meta": meta, "rows": rows}, indent=2, default=str))
    (out_dir / f"{stem}.md").write_text(md)
    print(md)
    return 0


def _merge(paths: list[Path], out_dir: Path, tag: str) -> int:
    """One report from the batches of a larger run (same questions file, same day)."""
    rows: list[dict[str, Any]] = []
    meta: dict[str, Any] = {}
    for p in paths:
        data = json.loads(p.read_text())
        meta = meta or {k: v for k, v in data["meta"].items() if k != "totals"}
        rows += data["rows"]
    meta["batches"] = len(paths)
    stem = f"compare-{meta['tenant']}-{meta['date']}-{tag}"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{stem}.json").write_text(json.dumps({"meta": meta, "rows": rows}, indent=2, default=str))
    (out_dir / f"{stem}.md").write_text(report(rows, meta))
    print((out_dir / f"{stem}.md").read_text()[:2000])
    return 0


def _regrade(path: Path, questions: Path) -> int:
    """Grade the stored answers again with the current question set; the answers themselves are not touched."""
    data = json.loads(path.read_text())
    spec = {q["id"]: q for q in yaml.safe_load(questions.read_text())["questions"]}
    for r in data["rows"]:
        q = spec[r["id"]]
        for p in ("chat", "cos"):
            r[p]["grade"], r[p]["why"] = grade(q, r[p], r["expected"], p)
    meta = data["meta"]
    meta.pop("totals", None)
    meta["regraded"] = date.today().isoformat()
    path.write_text(json.dumps(data, indent=2, default=str))
    path.with_suffix(".md").write_text(report(data["rows"], meta))
    print(path.with_suffix(".md").read_text()[:1600])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
