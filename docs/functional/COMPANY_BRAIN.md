# Company Brain — certified business facts — functional description

For finance users and anyone who asks the Chief of Staff a question. Design: `docs/architecture/COMPANY_BRAIN_MODULAR_PLATFORM_AND_ACCESS.md`;
technical evidence: `docs/architecture/IMPLEMENTATION_LEDGER.md`.

## 1. What it is for

One governed place where approved business figures can be found — by people and by AI agents — with where each came
from, which version it is, who approved it and whether it still holds. It is not a second ledger: every fact points
back to the record in its owning module.

## 2. What it holds today

**Accepted variance cases** (Budgeting & FP&A, WS4): when the Head of FP&A accepts a case at gate G1, the case becomes a
certified fact — the variance (USD m), entity, P&L line, month, budget version, the commentary, the drivers marked
supported or unexplained, the case revision, a fingerprint of the source figures and who accepted it.

## 3. How a fact reads

| Status | Meaning |
|---|---|
| **CERTIFIED** | accepted at G1 and the source figures are still the ones it was accepted on |
| **STALE** | the source has moved on since (e.g. a late posting wrote a new revision of the case): shown with the new revision and the current figure beside the accepted one, never as current; it needs acceptance again |
| **PROJECTION_PENDING** | accepted, but not yet written to the Brain (the approval itself stands); it is written on the next read |

Drafts (open cases) are not Brain facts. The Chief of Staff's variance agent reads both and labels them: "Accepted
variance (gate G1)" or "Open variance case (draft, not accepted)". Agents may draft commentary for a person; they never
accept.

## 4. Controls

- **Access before existence:** a person without the owning module (Budgeting & FP&A) sees no fact — no value, no count,
  no title; a fact asked for by id answers "not found".
- **Only approved records:** nothing is certified without its approval (G1); projecting the same approval twice
  changes nothing.
- Every projection is an audit event.

## 5. Where you see it

The Chief of Staff and its agents (read tool *Read the variances*); the API `GET /api/brain/facts`.

## 6. Known limitations

| Limitation | Effect for you | Fixed in |
|---|---|---|
| Only accepted variance cases are certified so far | budgets and forecasts are not yet in the Brain | M5–M7 (released outlook, budget versions) |
| No search across modules yet | facts are read by kind | M7 |
| Every change in the source makes a fact STALE, also an immaterial one | around close, small late postings ask for acceptance again | owner decision: keep a fact certified below materiality? |

## 7. Release notes

### M2 FF-V-09 — The first certified facts · 22 November 2026 · *released*
- **New:** an accepted variance case (G1) becomes a certified Company Brain fact, read by the Chief of Staff's variance
  agent and the API, with CERTIFIED / STALE / PROJECTION_PENDING and access by module.
- **Business review** (CFO / Head of FP&A perspective): the right line between draft and certified truth. Applied: a
  STALE fact is always given with its current figure, so an agent never quotes it as current. For an owner decision:
  should a change below materiality keep a fact certified?
