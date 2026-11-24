"""Ask the Chief of Staff budgeting questions in-process (no conversation) and keep everything for grading.

Run inside the auto-ontology container:  python /tmp/budget_scan.py <user_id> <out.json>
"""

import json
import sys
import time
import traceback

from auto_ontology.harness.sidekick import agent

QUESTIONS = [
    ("B01", "What is the total approved opex budget for 2026 across all budget codes?"),
    ("B02", "What is the approved 2026 budget for AFE-UP-2240?"),
    ("B03", "What is the total open value of our open procurement commitments?"),
    ("B04", "Which AFEs will overrun their approved budget once their open commitments are spent?"),
    ("B05", "How much of its approved budget has AFE-UP-2240 spent to date, as a percentage?"),
    ("B06", "Is the Compressor upgrade AFE spending ahead of or behind its plan to date?"),
    ("B07", "What is Upstream's capex actual for 2026 year to date?"),
    ("B08", "What is Downstream's full-year 2026 capex budget?"),
    ("B09", "What is the latest estimate for full-year 2026 group capex, and how does it compare with the budget?"),
    ("B10", "Who has to approve a budget transfer of 10 million USD?"),
    ("B11", "Who approves a contingency draw of 4 million USD?"),
    ("B12", "How much more contingency can Downstream draw without going below its minimum reserve?"),
    ("B13", "What is the total amount of the pending budget change requests?"),
    ("B14", "Which pending budget change requests need CFO approval?"),
    ("B15", "What was the budgeted group EBITDA for October 2026, and how did the actual compare?"),
    ("B16", "What does the latest estimate say for full-year 2026 group revenue?"),
]


def main() -> None:
    user, out_path = sys.argv[1], sys.argv[2]
    only = set(sys.argv[3].split(",")) if len(sys.argv) > 3 else None
    results = []
    for qid, question in QUESTIONS:
        if only and qid not in only:
            continue
        t0 = time.perf_counter()
        row = {"id": qid, "question": question}
        try:
            r = agent.start(user, question, lang="en")
            row |= {
                "answer": r.get("answer"),
                "pending": r.get("pending"),
                "steps": [(s.get("tool"), s.get("status"), s.get("ms"), (s.get("detail") or "")[:400]) for s in r.get("steps") or []],
                "team": [{"id": a.get("id"), "why": a.get("why"), "status": a.get("status"), "summary": a.get("summary")}
                         for a in r.get("team") or []],
                "precheck": r.get("precheck"),
                "figure_check": r.get("figure_check"),
            }
        except Exception as exc:  # noqa: BLE001
            row |= {"error": f"{type(exc).__name__}: {exc}", "trace": traceback.format_exc()[-1500:]}
        row["secs"] = round(time.perf_counter() - t0, 1)
        results.append(row)
        with open(out_path, "w") as f:
            json.dump(results, f, indent=1, default=str)
        print(qid, row["secs"], "s", (row.get("answer") or row.get("error") or str(row.get("pending")))[:120].replace("\n", " "),
              flush=True)


if __name__ == "__main__":
    main()
