SYNTHETIC DEMO DOCUMENT — fictional bank (Sahra Gulf Bank). Not a real standard; for a governed retrieval demo only. To be rendered as a Word document by the fixture loader.

# Model Risk Management and Validation Standard — MG-MRM-01

Document id: SGB-MG-MRM-01. Owner: Head of Model Validation. Approved by: Model Risk Committee. Effective date: 1 March 2026. Revision: rev 4.

## 1 Purpose and scope

This standard governs the development, validation, approval, use and retirement of every model that feeds the bank's financial statements or regulatory capital, including the IFRS 9 PD, LGD and EAD models, the staging logic, and the portfolio ECL forecasting model.

## 2 Model tiering

| Tier | Definition | Validation cycle |
|---|---|---|
| Tier 1 | Feeds reported ECL or capital directly | Full validation before use, then annually |
| Tier 2 | Informs management decisions (forecasts, limits) | Full validation before use, then every two years |
| Tier 3 | Analytical tools without a direct reporting effect | Light-touch review before use |

## 3 Model inventory (ECL)

| Model | Version | Tier | Status |
|---|---|---|---|
| Retail PD scorecard | v3.0 | Tier 1 | Validated, in use |
| Wholesale and SME PD rating model | v2.3 | Tier 1 | Validated, in use |
| LGD calibration by product | v1.4 | Tier 1 | Validated, recalibration due Q1 2027 |
| Portfolio ECL forecast | v2.1 | Tier 2 | Validated, approved for publication |

## 4 Validation requirements

Independent validation covers conceptual soundness, data quality, outcome analysis (back-testing against realised defaults and losses), sensitivity to the macro scenarios, and implementation testing. The validator may not have built or used the model.

## 5 Approval of forecasts for publication

A forecast produced by a model may be published to management only when the model version is validated and a named approver has authorised the run. The approved portfolio ECL forecast currently published is forecast run 1, model version v2.1, prediction as of 1 November 2026, baseline scenario. For the target date 31 December 2026 the predicted portfolio ECL is 191,236,614.52 currency units, with an 80 % interval of 184,600,512.00 to 198,094,016.00. Forecast outputs are shown with their interval and are never presented as booked ECL.

## 6 Model changes

A material change (new variables, re-estimation, a change of scenario weights or of the staging logic) needs re-validation and Model Risk Committee approval. A non-material change (code refactoring without a change in outputs above 1 % of ECL) needs a validator's sign-off only.

## 7 Monitoring

Every Tier 1 model has quarterly performance monitoring: PD discrimination (Gini), calibration (predicted against observed default rates by rating grade), and stability of the population. Two consecutive amber results trigger an ad-hoc validation; a red result triggers a management overlay under RP-PMA-04 until the model is fixed.

## 8 Retirement

A retired model version is kept, with its validation report and its outputs, for at least seven years.
