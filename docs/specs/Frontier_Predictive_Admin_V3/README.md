# Frontier Finance Predictive Intelligence Admin v3 — Interactive reference + Claude prompt

## Deliverables

- `Frontier_Predictive_Intelligence_Admin_React_Reference.html` — **offline standalone React HTML**; double-click to open, no server/CDN/install required. All data synthetic; screens interactive but never call production APIs.
- `src/app.tsx` + `src/styles.css` — editable React TSX/CSS reference.
- `CLAUDE_IMPLEMENTATION_PROMPT_EN.md` — detailed implementation prompt for Claude Code, with exact existing paths and acceptance tests.
- `SCREEN_OUTLINE_EN.md` — English outline, UI rules, risk/threshold semantics, source and limitations.
- `previews/*.png` — Chromium screenshots for documentation, including Overview, Test/Drivers, driver lineage, external datasets, AutoGluon pretest and responsive mobile.
- `qa_v3.py` — Playwright QA reference script; may require a running Chromium/Playwright environment.

## Quick start

Open the HTML file, adjust the policy controls on Overview, visit Test & Drivers to see overfit/bias/dependence checks, use **Driver sources** for illustrated per-table lineage, **04 / External datasets** for curated source search, and **Compare models** for the conditional AutoGluon pre-test design. Click Quick Help's vertical lifecycle stages to navigate.

## Rebuild (only needed when editing TSX)

```bash
tsc src/app.tsx --jsx react --jsxFactory React.createElement --jsxFragmentFactory Fragment --target ES2018 --module none --outDir /tmp/frontier-compiled --pretty false
cp /tmp/frontier-compiled/app.js src/app.compiled.js
python build_html.py
```

For portability only, the offline demo embeds a legacy MIT-licensed React UMD; never copy the React bundle or the mock in-memory state into the production Next.js app. Use the production repository's existing React version and component system.

## Critical truthfulness

- **AutoGluon:** planned integration; the current reviewed engine catalog says `Not installed`. HTML protocol is a design, not a trained model run.
- **Model metrics, owner names and internal database/table names:** all fictional examples.
- **External data:** official source links are real, but the HTML's dataset search is local filtering of a curated list plus an external search-engine link. No live connector, license-verification or model integration happens in the prototype.
- **Threshold modifications/approvals/publication:** in-memory simulation only; real RBAC, policy versioning, validation and server workflows must be implemented in the actual repo.
