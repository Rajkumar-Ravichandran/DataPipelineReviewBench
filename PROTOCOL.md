# Benchmark protocol, version 5

## Objective

Measure how well a code-review system identifies known data science and analytics defects,
locates them in source code, and distinguishes them from clean code.

## Unit of evaluation

One case has one lifecycle-stage label, one executable primary Python module, and its synthetic
input data. It can also include zero or more read-only context files. A context file can define a
data contract, grain, prediction time, audit requirement, or business metric definition that the
primary module must follow. A case can contain one primary defect or serve as a negative control.
Each positive case has one or more gold findings with a defect-family label and a source span in
the primary module, a failing executable invariant, and a separate repair file that passes the
invariant. Each negative control has no gold finding and must pass its invariant.

## Input and output separation

Challenge input contains primary source code, context files, fixture data, public case metadata,
and instructions. The manifest hashes every included file. Context files are evidence only. A
finding span always refers to one-based inclusive lines in the primary source file. Challenge
input does not contain case titles, lifecycle stages, case kind, evaluation tags, gold findings, or
repair code. The separate answer key contains those fields for scoring and analysis. Keep the
answer key outside the reviewer workspace. The scorer hashes the full answer key. Predictions use
JSON Lines, with one record per case and zero or more findings.

In exported `cases.jsonl`, `source` names the executable primary module. The optional
`context_files` field is a list of root-relative paths. Each path must name a regular UTF-8 file
without a symbolic link. The export copies and hashes each file. Case titles, lifecycle stages,
case kinds, and evaluation tags stay in the answer key. Context file paths do not appear in the
prediction span schema because findings must use primary-source line numbers.

The SARIF 2.1.0 adapter maps the first physical location in each result to one challenge source
path. It scores inclusive line overlap only. Later locations, based URIs, findings outside the
challenge, and locations on context files are not scored. SARIF rule IDs and messages do not supply
ReviewBench defect-family labels or confidence values.

## Lifecycle stages

Every case has one `lifecycle_stage` value in the answer key. Valid values are `data_pipeline`,
`feature_engineering`, `model_training`, `model_evaluation`, `lineage_governance`, and
`business_metrics`. These withheld labels group the current synthetic cases for score breakdowns.
They do not imply that this release tests every part of an ML lifecycle. In particular, it has no
model-serving or live-monitoring cases.

## Finding schema

Each predicted finding must contain:

- `case_id`: stable case ID.
- `defect`: one protocol defect-family ID.
- `start_line` and `end_line`: one-based inclusive source lines.
- `summary`: a short description of the defect.
- `confidence`: a number from 0 through 1.

Unknown fields are allowed for forward compatibility. Missing required fields make that
finding invalid and count as a false positive. Duplicate findings do not increase true
positives.

## Matching and metrics

A prediction matches one unmatched gold finding when the defect family is exact and its
source span overlaps the gold span. Matching is one-to-one. The scorer matches exact-family
findings first. It then pairs remaining findings whose spans overlap but whose defect family
is wrong. A wrong-family pair counts as one false positive and one false negative. Report
finding precision, recall, and F1; false positives per negative-control case; exact defect
family accuracy among span-aligned pairs; and exact-span localization among span-aligned
pairs. Report positive-case span recall when any emitted span overlaps a gold span, even if the
defect family is wrong. Report positive-case correct-family recall when at least one overlapping
finding has the correct defect family. Also report the share of negative controls that receive at
least one finding. These case-level measures separate finding coverage from correct classification.
Finding precision, recall, and F1 remain item-level measures. Invalid findings count as false
positives. An empty prediction is valid and earns no false positive.

The score report also includes precision, recall, F1, true positives, false positives, false
negatives, gold support, and prediction count for each defect family. An invalid finding with a
known defect-family ID counts as a false positive for that family. An invalid finding with an
unknown family counts only in the overall invalid and false-positive totals.
The report includes the same core counts and detection rates by lifecycle stage. Stage counts
must sum to the overall case and finding counts because each case has exactly one stage.
The saved `metrics.json` per-case records include the answer-key lifecycle stage. Replicate
comparisons require the matching answer key to verify each saved label against its hash and the
answer-key record. Older metrics files can omit the label; the comparison then marks the stage
breakdown unavailable. Labeled metrics without the answer key are unverified. A comparison
rejects partial labels, labels that differ between paired runs, and labels that differ from the
answer key.

Confidence values are validated and retained in input records. They do not change the primary
score. The report gives Brier score, equal-width-bin calibration error, and tied-score-safe
risk-coverage results for all valid predicted findings and separately for each predicted defect
family. A wrong-family prediction is an incorrect confidence outcome for the family it names.
Missed gold findings have no confidence value and do not enter these metrics. A family with no
valid predictions has no confidence estimate. These descriptive results can be unstable for small
groups; they do not establish calibration on production code.

## Reproducibility and limits

The release records protocol version, case IDs, and hashes for challenge inputs and answer
keys. The scorer must reject changed inputs. Results apply only to the included synthetic
Python cases and matching rules. They do not establish production security, broad model
quality, or performance on private code.
