---
name: analytics-pipeline-review
description: Review Python and SQL analytics or machine-learning pipelines for data leakage, invalid splits, join fanout, preprocessing errors, evaluation contamination, metric misuse, and lost lineage. Use when asked to audit or review data-pipeline code.
---

# Analytics Pipeline Review

Review code and its tests. Do not change files unless the user asks for a fix.

## Review method

1. Establish the task, the unit of analysis, the target, and the time at which each field becomes available. Read relevant contracts, schemas, pipeline code, and tests.
2. Trace how rows and fields move from source data through joins, feature creation, splitting, preprocessing, fitting, and evaluation. Follow helper functions and configuration when they affect this path.
3. Check for concrete failures: target or proxy leakage, future information, entity or duplicate overlap across splits, preprocessing fitted before the split, join fanout, invalid label construction, metric misuse, test-set reuse, and loss of required source identifiers.
4. Confirm each suspected defect with a minimal reproducible example, a failing invariant, or a focused test. Compare the behavior with the documented contract. Do not infer a defect from a code pattern alone when the contract or runtime evidence is missing.
5. Inspect nearby tests and clean controls. Report important coverage gaps separately from confirmed defects.

## Findings

For each confirmed finding, report:

- Severity and a short title.
- Exact file and line range.
- The violated data or evaluation contract.
- A short explanation of how the defect changes the result.
- Reproduction evidence and a focused repair direction.

Order findings by impact. Do not report duplicate symptoms as separate findings. Label uncertain risks as unconfirmed and state what evidence is missing. Do not claim that a clean review proves the pipeline is safe.

## Data handling

Use schemas, synthetic fixtures, and small sanitized examples. Do not copy private rows into logs, artifacts, prompts, or reports. Do not send project data to a hosted model or external service unless the user explicitly authorizes it. Keep any execution local when possible.

## Benchmark check

When this repository is available, run `reviewbench validate` and `reviewbench verify-cases` from its root. These commands check the benchmark's catalog and executable examples. They do not prove that a review agent will find every defect in a real repository. Use a blind export and an independent saved review to measure detection and false alarms; keep the answer key outside the agent workspace.
