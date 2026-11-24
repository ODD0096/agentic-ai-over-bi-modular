"""Write docs/harness/03-synthetic-corpus.md from the corpus manifests (run after changing a manifest).

    python scripts/harness_corpus_catalog.py
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "auto_ontology/harness/rag/fixtures"
NAMES = {"energy": "Azirra Basin Energy (`demo_mena_energy_001`)", "bank": "Sahra Gulf Bank (`sahra_gulf_bank`)"}

out = [
    "# 03 — Synthetic document corpus",
    "",
    "Generated from `auto_ontology/harness/rag/fixtures/corpus_*.json` by `scripts/harness_corpus_catalog.py`; edit the",
    "manifests, not this file. Product owner, 9 Nov 2026: \"en je mag zelf alle dummy documenten maken\" (ADR-16).",
    "",
    "Every document is fictional and says so. Figures taken from a tenant's warehouse are listed per document with the",
    "SQL that returns them (`data_refs` in the manifest) and are checked by `tests/test_corpus.py`. The slice-1 base",
    "fixtures (AP-07, SA-2025-114, FIN-12, CC-OWNERS, VENDOR-MEMO, BOARD-2027-01, Q3-REVIEW, CP-03) are listed in",
    "`rag/fixtures.py` and stay as they are.",
    "",
    "Adversarial labels: `version` (older revisions ingested first), `acl_restricted` (admins only), `injection`",
    "(embedded instructions aimed at an AI; flagged, never followed), `contradicts_data` (a figure that deliberately",
    "differs from the warehouse), `stale` (validity ended), `unsupported` (rendered as PDF, refused by the parser).",
    "",
]
for path in sorted(FIX.glob("corpus_*.json")):
    man = json.loads(path.read_text())
    role = man["tenant"]
    out += [f"## {NAMES.get(role, role)}", "", "| Document | Title | Format | Source | Access | Effective | Adversarial | Warehouse figures | Why it exists |", "|---|---|---|---|---|---|---|---|---|"]
    for d in man["documents"]:
        fmt = d.get("render_as") or d["filename"].rsplit(".", 1)[1]
        rev = d.get("revision") or ""
        prev = len(d.get("previous_versions") or [])
        eff = (d.get("effective_date") or "") + (f" ({rev}" + (f", {prev} earlier" if prev else "") + ")" if rev else "")
        refs = d.get("data_refs") or []
        diff = sum(1 for r in refs if r.get("matches") is False)
        figs = f"{len(refs)}" + (f" ({diff} deliberately different)" if diff else "")
        acl = ", ".join(d.get("acl") or [])
        adv = ", ".join(d.get("adversarial") or []) or "—"
        purpose = (d.get("purpose") or "").replace("|", "/")
        out.append(f"| `{d['document_id']}` | {d['title']} | {fmt} | {d['source_id']} | {acl} | {eff} | {adv} | {figs} | {purpose} |")
    golden = man.get("golden") or []
    out += ["", f"Golden questions: {len(golden)} (written with the documents, before any retrieval run).", ""]
(ROOT / "docs/harness/03-synthetic-corpus.md").write_text("\n".join(out) + "\n")
print("wrote docs/harness/03-synthetic-corpus.md")
