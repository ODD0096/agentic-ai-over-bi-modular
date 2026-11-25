# Functional documentation

For finance users: CFO, Head of FP&A, FP&A analysts, controllers, budget owners and model owners. One document per
feature. Each starts with **what the feature does** — the business question, the data it uses, how it calculates, where
you see the result, the controls and the agreed definitions — and ends with **release notes**, newest first, in plain
business language: what changed for you in each release and what is still being fixed.

| Feature | Business question | Document |
|---|---|---|
| **Variance Engine** | Which variances against budget, forecast and prior year matter, why did they happen, are they explained? | [VARIANCE_ENGINE.md](VARIANCE_ENGINE.md) |
| **Predictive Forecasting Engine** | What will a business driver (production, prices, volumes) be in the coming months, and how much can we trust it? | [PREDICTIVE_FORECASTING_ENGINE.md](PREDICTIVE_FORECASTING_ENGINE.md) |
| **WS4 Variance & Commentary workspace** | Which variances are material this month, and is each one explained, reviewed and accepted? | [VARIANCE_COMMENTARY_WORKSPACE.md](VARIANCE_COMMENTARY_WORKSPACE.md) |
| **Company Brain** | Which approved figures can I rely on, where do they come from and do they still hold? | [COMPANY_BRAIN.md](COMPANY_BRAIN.md) |
| **Financial Forecasting Engine (three-statement)** | What do P&L, balance sheet and cash flow look like for the rest of the year, and is the released outlook stable? | [FINANCIAL_FORECASTING_ENGINE.md](FINANCIAL_FORECASTING_ENGINE.md) |
| **Jarvis platform guide** | How do I open the view and scope I want from anywhere in the platform? | [JARVIS_PLATFORM_GUIDE.md](JARVIS_PLATFORM_GUIDE.md) |

**Rule (CLAUDE.md, owner decision 22 November 2026):** every engine and every major feature has a document here, created
with its first change and updated in the same pull request as every later change.

**How to read a release note.** Each release names the roadmap step (e.g. *M1 FF-V-01*), the date, what changed for
you, and the status of the release (*in review* until its pull request is merged into the product, then *released*).
Technical evidence for every release is in `docs/architecture/IMPLEMENTATION_LEDGER.md`.

**Agreed definitions** that apply across engines are the owner decisions of 22 November 2026:
[OWNER_DECISIONS.md](../verification/2026-11-22-ff-v00-baseline/OWNER_DECISIONS.md).
