# Module access — who may use a business module — functional description

For administrators of an organisation, the CFO and everyone who works in a module (Budgeting & FP&A, Credit Risk, the
Executive and operations modules). Design: `docs/architecture/COMPANY_BRAIN_MODULAR_PLATFORM_AND_ACCESS.md` §6;
technical evidence: `docs/architecture/IMPLEMENTATION_LEDGER.md`.

## 1. What it is for

An organisation switches on the modules it uses. Inside the organisation, not everyone should see every module: a
budget owner of one business unit has no business in Credit Risk, and someone in HSE no business in the plan. Module
access decides, per person, which of the organisation's switched-on modules they may use.

## 2. The rule (deny-default, owner decision 26 Nov 2026)

A person may use a switched-on module when **one** of these holds:

| Who | How they get it |
|---|---|
| A person named for the module | Admin → Modules → the module → Who has access → People |
| A person of a business function named for the module | Admin → Modules → Who has access → Business functions (the person's functions are set under People) |
| The **CFO** (the Work role CFO) | always, for every switched-on module, without a grant |
| An **administrator** of the organisation | always, for every switched-on module, without a grant |

**Nobody else** — also not someone who joins the organisation later, and also not when nobody at all was named for a
module. A module the organisation has not switched on stays closed to everyone, the CFO and administrators included.

What module access does **not** give: it is the first gate, not the last. Inside a module the data scope still applies
(an FP&A analyst sees only the entities or business units assigned to them, the CFO included), and so do the roles that
approve, the separation of duties and the HR-detail rule. The CFO and administrators get to see a module, not to
approve their own proposals or read salary detail.

## 3. Where it is enforced

Checked on every request, so a grant or a withdrawal applies at once:

- **Dashboards** — a module's dashboards are not in the toggle bar or All dashboards for a person without access.
- **The module's pages and APIs** — every Budgeting & FP&A read and action (plan, statements, WS4, WS5, scenarios) and
  every route of a module answers "Your administrator has not given you access" and records the refusal.
- **Work** — a person without access is not offered a step of the module's workspaces, cannot own one and cannot read
  its evidence.
- **Company Brain** — certified facts of the module (accepted variances, the released outlook) are not found.
- **The Chief of Staff** — the module's agents are not called for a person without access.

## 4. The change to deny-default and its transition

Until 26 November 2026 a module nobody had been named for was open to the whole organisation. On that day every
switched-on module without a grant was granted, by name, to every person who was a member then (script
`dev_tools/module_access_transition.py`, each grant in the organisation's admin audit as *module access migrated*), so
nobody lost access. From then on a new member gets no module until an administrator grants it.

In Admin → Modules → Who has access, **Give everyone today access** names every current member at once; it does not
open the module to people who join later. Saving with nobody selected leaves the module to the CFO and the
administrators.

## 5. Known limitations

- Document search (RAG) over module documents, cross-module search and artifact downloads are not yet tied to module
  access per document; they follow the M7 slices B-01/B-05 and the M9 artifact work.
- Groups of people other than business functions (user groups) do not exist yet; grant by function or by name.

## Release notes

### M7 B-04 — module access closed by default — 26 Nov 2026 — *in review*

- A module is no longer open to the whole organisation when nobody was named for it: only the people and business
  functions granted it, the CFO and the administrators may use it.
- The CFO now has every switched-on module without a grant (before: only when the module was open or they were named).
- Everyone who was a member on 26 November keeps the access they had: they were granted each module by name.
- Budgeting & FP&A reads and Work steps of a module now check the grant too (before: only the module's own routes and
  dashboards did).
- Admin → Modules shows "CFO and administrators only" when nobody is named, and **Give everyone today access** replaces
  "Open to everyone".
