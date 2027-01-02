# Changelog

## 2027-01-02

- Correct DPB-074 so its clean-control code explicitly averages within each source before it averages source means. Keep the existing v0.14.0 model run identified as historical because it used the previous control implementation.

## 2027-01-01

- Refresh the market scan with the v0.14.0 catalog and local-model results. Record the current false-alert and validation limits, plus the next evidence gaps.
- Add local Socratic practice. It asks for the contract, evidence, and alternative explanation
  before it grades a finding and shows the reference repair.
- Add blinded annotation templates and a gold-free agreement report for independent reviewers.

## 0.14.0

Date: 2027-01-01

- Add a temporal aggregation case and clean control. Require the latest in-window observation per source before calculating equal-weight story scores.
- Update review-score regression expectations for the expanded positive and clean-control counts.
- Record matched local Qwen 3.5 4B and Marlin 4B evaluations on the 76-case release. Both models missed the new positive case and flagged its clean control; save the challenge, separate answer key, run records, and paired bootstrap comparison.

## 0.13.0

- Add a positive case and a clean control for cross-source aggregation bias caused by polling frequency.
- Add an independent local Qwen evaluation for the expanded 74-case catalog.

## Unreleased

- Report precision, recall, F1, correct-family recall, and clean-control alert rates across a fixed confidence-cutoff grid. Re-match findings at each cutoff and retain invalid output as false positives.
- Preserve selected, completed, reused, failed, excluded, and waived Open Code Review manifest coverage counts without retaining file paths.
- Include descriptive before-and-after Python source-shape metrics in patch verification reports.
- Score primary finding locations from SARIF 2.1.0 exports without retaining finding text or fix contents.
- Compare confidence Brier scores by predicted defect family with case-clustered bootstrap intervals.
- Record per-case confidence outcomes by predicted defect so score reports can support this analysis.
- Report positive-case span recall and correct-family recall in score, paired comparison, and repeatability output.

## 0.10.0

- Add one validated lifecycle-stage label to each case.
- Report precision, recall, F1, positive-case span recall, and clean-control alert rate by stage.
- Add explicit coverage limits for model serving and live monitoring.
- Move the blind challenge protocol to version 4.

## 0.9.0

- Add semantic metric-contract cases and prompt-injection controls.
- Add saved-run scoring, confidence diagnostics, and local patch verification.
