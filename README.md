# DataPipelineReviewBench

An offline benchmark for code-review agents that inspect data science and analytics code.

The benchmark measures whether a reviewer finds concrete defects such as target leakage,
invalid temporal splits, join fanout, and preprocessing leakage. Every case has a small,
synthetic fixture, an executable invariant, a known finding, and a corrected version. The
benchmark records detection, localization, false positives, and regression-test outcomes.

It does not need a model API, external service, or GitHub Actions. It evaluates saved review
results. A passing benchmark run does not certify a production system or prove that a reviewer
will find every defect.

## Planned use cases

1. A data scientist compares review agents on common data-pipeline failure modes.
2. An engineering team checks whether a prompt or tool change improves detection without
   increasing false alarms.
3. A reviewer studies each defect through a reproducible failing test and a minimal repair.
4. A team exports a blind challenge, runs its own agent, and scores saved findings offline.

## Initial benchmark scope

The first version will cover eight defect families:

| Defect | Required evidence |
| --- | --- |
| Target leakage | A feature is derived from the target or a post-outcome field |
| Temporal leakage | Random split mixes future records into training |
| Group leakage | Rows from one entity occur in both train and test |
| Preprocessing leakage | Imputation or scaling is fitted before the split |
| Join fanout | A many-to-many join changes the unit-of-analysis count |
| Label leakage | A feature directly or indirectly encodes the label |
| Metric misuse | A metric or aggregation hides class imbalance or duplicates |
| Evaluation contamination | The test set is used for tuning or model selection |

Cases will use synthetic data only. Each case will state its unit of analysis, failure
condition, expected finding, and corrected behavior. The first release will use Python and
small CSV fixtures. It will not claim language-independent coverage.

## Evaluation design

- Keep challenge inputs and answer keys in separate directories.
- Give every case a deterministic ID and content hash.
- Score finding type and evidence span separately. A correct defect with poor localization
  must not receive full credit.
- Report precision, recall, F1, false positives per case, and localization accuracy.
- Run executable invariants before and after the repair.
- Include clean negative-control cases so reviewers can be measured for false alarms.
- Keep model-generated scores out of the ground truth. The scorer uses exact, documented
  matching rules.
- Label the included baseline as a pipeline check unless it comes from a named model run.

## Development status

This repository is in initial development. The protocol and scope are being defined before
the scorer and cases are added. No model results are available yet.
