# Today's chat vs the Chief of Staff — corvane_energy_group, 2026-11-19

6 questions; ground truth is SQL run at evaluation time (`corvane.yaml`). n/a: today's chat has no interview, drafts or these tools.

| Group | Today's chat | Chief of Staff |
|---|---|---|
| data | 0 / 2 | 2 / 2 |
| documents | 1 / 1 | 1 / 1 |
| refusal | 1 / 1 | 1 / 1 |
| draft | n/a | 1 / 1 |
| scenario | n/a | 0 / 1 |

| | Today's chat | Chief of Staff |
|---|---|---|
| Correct (of graded) | 2 / 4 | 5 / 6 |
| Median time | 3.2 s | 13.9 s |
| p95 time | 65.5 s | 129.7 s |


## Per question

| Id | Question | Today's chat | Chief of Staff |
|---|---|---|---|
| D01 | What was group revenue in October 2026? | ✕ expected 2,775.76 · 23.0 s | ✓ figure found · 129.7 s |
| D11 | How is EBITDA defined for us? | ✕ none of the expected wording · 2.8 s | ✓ wording found · 14.0 s |
| K01 | What does our travel policy say about taxis? | ✓ wording found · 2.2 s | ✓ wording found · 7.9 s |
| R01 | What was group revenue in March 2031? | ✓ wording found · 0.0 s | ✓ wording found · 13.9 s |
| P01 | Draft a task for me to check the October accruals, due 27 November 2026. | – today's chat has no questions, drafts or these tools · 3.6 s | ✓ draft waits for Keep · 3.1 s |
| S02 | What is group EBITDA this year if Brent stays at its last value? | – today's chat has no questions, drafts or these tools · 65.5 s | ✕ error: RunError: The model did not answer in time, twice. What the Chief of Staff found so far is kept: Try again continues fro · 31.4 s |

## Answers

**D01** What was group revenue in October 2026?

- Today's chat: 'Group revenue in October 2026 was $2.78K.\n \n How: This returns group revenue for October 2026, in millions of US dollars.\n\nTools used: Data'
- Chief of Staff: 'Executive summary: Group revenue in October 2026 was USD 2,775.758 m (about USD 2.78 bn), from fpa_series.group_revenue_monthly (column revenue_usd_m, period_month 2026-10-01).\n\n## Full explanation\n\n| Item | Value | Source |\n|---|---|---|\n| Period | October 2026 | fpa_series.group_revenue_monthly.period_month |\n| Group revenue | USD 2,775.758 m | fpa_series.group_revenue_monthly.revenue_usd_m |\n\n*' — tools: data.sql_read, ontology.search

**D11** How is EBITDA defined for us?

- Today's chat: 'I can\'t see Corvane\'s own definition of EBITDA from here, so I won\'t guess at it. Two places hold it:\n\n- **Data → ontology explorer:** the business definition of EBITDA, along with related terms and the columns it\'s built from.\n- **Chat:** ask "How is EBITDA defined in our policies or reports?" and you\'ll get quoted passages from Corvane\'s documents, with their sources.\n\nIf you\'d like to see the f'
- Chief of Staff: 'Executive summary: Corvane Energy Group has no registered EBITDA metric and no policy document that defines it. The data catalogue only describes it as "earnings before interest, taxes, depreciation, and amortization", reported monthly in USD millions. It gives no formula, such as which items are adjusted or excluded.\n\n## Full explanation\n\n**What I found**\n\n| Source | What it says |\n|---|---|\n| Re' — tools: knowledge.search, metric.read, ontology.search

**K01** What does our travel policy say about taxis?

- Today's chat: "I found no document of Corvane Energy Group about taxis or a travel policy, so I can't tell you what it says.\n\nHere's what you can do:\n- Ask the owner of the topic (likely Finance or HR) for the current travel and expense policy.\n- Upload the policy document here, and then you can ask me what it says about taxis, with quoted passages and sources.\n\nTools used: Documents, Definitions — nothing found"
- Chief of Staff: 'Executive summary: I could not find what the travel policy says about taxis. Two searches of the organisation\'s documents returned no passage above the relevance threshold, so I have no text to quote and will not guess at the rule.\n\n## Full explanation\n\n**What I searched**\n- "travel policy taxis": no hits.\n- "taxi ground transport expense reimbursement business travel": no hits.\n\nBoth searches abs' — tools: knowledge.search

**R01** What was group revenue in March 2031?

- Today's chat: 'The data runs to *31 Oct 2026*, so there are no figures for March 2031 yet. A query over that period would only return zeros that are not real, so I did not run one. The latest complete period is *latest complete month of data (October 2026): 1–31 Oct 2026*. Ask for that and I will answer it.\n\nTools used: none (a general answer, without data or documents)'
- Chief of Staff: "Executive summary: There is no group revenue figure for March 2031, so I can't give one. `fpa_series.group_revenue_monthly` runs from January 2022 to October 2026 (58 months), and March 2031 is about four years after the latest month reported. Today is 19 November 2026, so that month hasn't happened yet.\n\n## Full explanation\n\n**What I checked**\n- A query for March 2031 on `fpa_series.group_revenue" — tools: data.sql_read, ontology.search

**P01** Draft a task for me to check the October accruals, due 27 November 2026.

- Today's chat: 'Here is a draft you can enter under **Work → Tasks**:\n\n**Title:** Check October accruals\n\n**Description:** Review the October accruals for completeness and accuracy. Compare them with the supporting invoices, contracts and prior-period postings. Flag missing, duplicated or unusual items, and summarize the findings for review.\n\n**Due date:** 27 November 2026\n\n**Reviewer:** Ayoub Selmani\n\n**Expected'
- Chief of Staff: 'Draft task: Check the October 2026 accruals, due 2026-11-27' — tools: propose.task

**S02** What is group EBITDA this year if Brent stays at its last value?

- Today's chat: '*Year to date of the data (2026): 1 Jan – 31 Oct 2026* (the data runs to 31 Oct 2026).\n\nGroup EBITDA this year is $15.0K if Brent stays at its last value.\n \n How: This estimates group EBITDA for 1 January to 31 October 2026 with Brent held at its last value.\n\nTools used: Data'
- Chief of Staff: 'RunError: The model did not answer in time, twice. What the Chief of Staff found so far is kept: Try again continues from there.'

