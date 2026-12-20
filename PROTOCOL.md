# Benchmark protocol

## Objective

Measure how well a code-review system identifies known data science and analytics defects,
locates them in source code, and distinguishes them from clean code.

## Unit of evaluation

One case is one self-contained Python module and its synthetic input data. A case can contain
one primary defect or serve as a negative control. Each positive case has one or more gold
findings with a defect-family label and source span, a failing executable invariant, and a
separate repair file that passes the invariant. Each negative control has no gold finding and
must pass its invariant.

## Input and output separation

Challenge input contains source code, fixture data, case metadata, and instructions. It does
not contain gold findings, repair code, or answer labels. Gold files stay in a separate answer
key directory. Predictions use JSON Lines, with one record per case and zero or more findings.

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
pairs. Also report positive-case span recall and the share of negative controls that receive at
least one finding. This separates defect detection from defect classification. Invalid
findings count as false positives. An empty prediction is valid and earns no false positive.

The score report also includes precision, recall, F1, true positives, false positives, false
negatives, gold support, and prediction count for each defect family. An invalid finding with a
known defect-family ID counts as a false positive for that family. An invalid finding with an
unknown family counts only in the overall invalid and false-positive totals.

Confidence values are validated and retained in input records. They do not change the primary
score. Calibration claims require a separate, sufficiently large evaluation.

## Reproducibility and limits

The release records protocol version, case IDs, and hashes for challenge inputs and answer
keys. The scorer must reject changed inputs. Results apply only to the included synthetic
Python cases and matching rules. They do not establish production security, broad model
quality, or performance on private code.
