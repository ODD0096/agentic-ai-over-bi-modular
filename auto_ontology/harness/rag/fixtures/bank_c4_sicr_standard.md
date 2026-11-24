SYNTHETIC DEMO DOCUMENT — fictional bank (Sahra Gulf Bank). Not a real standard; for a governed retrieval demo only.

# Significant Increase in Credit Risk Standard — RP-SICR-02

Document id: SGB-RP-SICR-02. Owner: Head of Credit Risk Analytics. Effective date: 1 April 2026. Revision: rev 2. Parent policy: Credit Policy CP-03 (IFRS 9 staging criteria). Where this standard and CP-03 differ, CP-03 prevails.

## 1 Purpose

This standard specifies how a significant increase in credit risk (SICR) since initial recognition is identified, so that an exposure moves from Stage 1 (12-month ECL) to Stage 2 (lifetime ECL). It operationalises the triggers in CP-03 and adds the quantitative PD test used by the monthly staging run.

## 2 Quantitative triggers

An exposure is in Stage 2 when **any** of the following is true at the snapshot date:

1. **Days past due backstop** — the exposure is more than 30 days past due (CP-03 §1). This backstop is never rebutted.
2. **Rating downgrade** — the obligor's internal rating has fallen by three notches or more since origination (CP-03 §1). For Wholesale and SME obligors the rating scale is AA, A, BBB, BB, B.
3. **Relative PD increase** — the current lifetime PD is at least 2.5 times the lifetime PD at origination **and** the absolute increase is at least 50 basis points. The absolute floor stops very low-risk exposures from migrating on noise.

## 3 Qualitative triggers

An exposure is also in Stage 2 when:

- it is placed on the watch list by the Credit Review Committee (CP-03 §1);
- it is granted a forbearance measure that does not make it credit-impaired;
- the obligor is in a sector placed on the sector watch list (currently Construction and Real Estate in the Wholesale book), unless the relationship manager documents why the obligor is not affected and the Head of Credit Risk Analytics agrees.

## 4 Stage 3 (credit-impaired)

An exposure is in Stage 3 when it is more than 90 days past due or credit-impaired (CP-03 §2), including bankruptcy, distressed restructuring or a fraud-related loss.

## 5 Cure and probation

- **Stage 2 to Stage 1:** after a probation period of three months in which no trigger in section 2 or 3 applies (CP-03 §3).
- **Stage 3 to Stage 2:** after six consecutive months of contractual payments with no arrears, and the obligor no longer meets the definition of default.

A cured exposure that hits any trigger again during probation returns to its former stage immediately.

## 6 Monitoring and evidence

The monthly staging run records the stage and the days past due for every account in the ECL staging table. At the 30 November 2026 snapshot, 101 accounts were in Stage 2. Across every snapshot to date, Stage 2 accounts have shown between 31 and 89 days past due, which is consistent with the 30-day backstop and the 90-day default threshold.

Model Validation back-tests the SICR triggers once a year: the share of Stage 3 defaults that passed through Stage 2 first is the key metric, with a target of at least 80 %.
