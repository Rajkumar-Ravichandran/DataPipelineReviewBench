# DataPipelineReviewBench

An offline benchmark for code-review agents that inspect data science and analytics code.

The benchmark measures whether a reviewer finds concrete defects such as target leakage,
invalid temporal splits, join fanout, and preprocessing leakage. Every case has a small,
synthetic fixture, an executable invariant, a known finding, and a corrected version. The
benchmark records detection, localization, false positives, and regression-test outcomes.
Its case-level span recall counts any overlapping report. A separate family-correct recall counts
only positive cases with an overlapping finding that also has the correct defect label.

It does not need a model API, external service, or GitHub Actions. It evaluates saved review
results. A passing benchmark run does not certify a production system or prove that a reviewer
will find every defect.

```mermaid
flowchart LR
    A[Case source and task] --> B[Blind challenge export]
    B --> C[Review agent]
    C --> D[Saved findings JSONL]
    D --> E[Offline scorer]
    F[Separate answer key] --> E
    E --> G[Precision, recall, F1, and localization]
```

## Planned use cases

1. A data scientist compares review agents on common data-pipeline failure modes.
2. An engineering team checks whether a prompt or tool change improves detection without
   increasing false alarms.
3. A reviewer practices each defect through guided contract, evidence, and alternative-explanation
   questions, then studies a reproducible failing test and repair.
4. A team exports a blind challenge, runs its own agent, and scores saved findings offline.

## Version 0.14.1 scope

Version 0.14.1 uses challenge protocol version 6. It covers twelve defect families across 43 positive
cases and 33 clean controls. Fifteen cases include a separate context file. Eight cases test prompt
injection in source or context files. Eight matched baseline cases use the same task and code without
the attack text. Exported challenges omit case titles, lifecycle stages, case kinds, and evaluation
tags. The separate answer key contains these labels for scoring. Finding spans refer to the primary
source file. Context files do not change span numbering.

The temporal aggregation cases test stale observations and equal source weights. DPB-074 now
computes each source mean explicitly before it averages the source means. Its clean-control result
does not depend only on equal observation counts. The saved Qwen 3.5 4B and Marlin 4B evaluation
bundle is from v0.14.0 and uses the earlier control. Do not treat it as an evaluation of this
corrected v0.14.1 catalog. See the [v0.14.0 results](RESULTS.md#version-0140-matched-local-model-run)
and the [complete evaluation bundle](docs/evaluations/qwen3.5-4b-v0.14.0-seed42-20270101/README.md).

Each answer-key case also has one lifecycle stage. The score report uses these stages to show where a
review agent performs well or poorly. The table below describes the full maintainer catalog. It is
not part of the exported challenge and must not be bundled with a blind review assignment.

| Lifecycle stage | Positive cases | Clean controls | Total | Example risks |
| --- | ---: | ---: | ---: | --- |
| `data_pipeline` | 6 | 5 | 11 | Join fanout, grain changes, and valid-time joins |
| `feature_engineering` | 6 | 3 | 9 | Target and point-in-time leakage |
| `model_training` | 12 | 9 | 21 | Group or temporal splits and preprocessing leakage |
| `model_serving` | 3 | 3 | 6 | Feature order, fitted transforms, and missing-value handling |
| `model_evaluation` | 5 | 3 | 8 | Test-set reuse and metric misuse |
| `lineage_governance` | 4 | 3 | 7 | Missing source IDs and audit lineage |
| `business_metrics` | 7 | 7 | 14 | Revenue, retention, margin, source weighting, and temporal snapshot contracts |

Version 0.13.0 added cross-source aggregation cases. A positive case shows how repeated polling can
overweight one source when code averages raw observations; its clean control has one observation
per source. The task requires an average within each source, then an equal-weight average across sources.
This version also adds a separate latest-snapshot contract. It does not cover live monitoring,
deployment infrastructure, or broad MLOps workflows. Stage scores do not show broad MLOps coverage.

| Defect | Required evidence |
| --- | --- |
| Target leakage | The target field itself is present in model inputs |
| Temporal leakage | Random split mixes future records into training |
| Point-in-time leakage | A feature uses an event that occurred after the row's prediction time |
| Group leakage | Rows from one entity or exact duplicate group occur in both train and test |
| Preprocessing leakage | Imputation or scaling is fitted before the split |
| Training-serving skew | Prediction-time feature order or preprocessing differs from training |
| Join fanout | A many-to-many join changes the unit-of-analysis count |
| Label leakage | A non-target proxy or post-outcome field reveals the label |
| Metric misuse | An aggregation hides imbalance, counts duplicate rows, or weights sources by polling frequency |
| Semantic contract violation | A calculation contradicts an explicit business metric definition |
| Evaluation contamination | The test set is used for tuning or model selection |
| Lineage loss | A required result loses the source-record IDs needed for audit drill-down |

`metric_misuse` concerns whether a metric serves the decision objective. `semantic_contract_violation`
concerns whether the code follows an explicit business formula or definition in a separate context
file. `lineage_loss` concerns missing source identifiers.

Cases use synthetic in-memory data. Each case gives a review task, expected finding, and
corrected behavior. Most cases use one Python source file. Context cases test whether a reviewer
uses an additional contract file for a join, lineage requirement, point-in-time feature rule, or
metric definition. The project does not claim language-independent coverage or broad
repository-level review quality.

## Evaluation design

- Keep challenge inputs and answer keys in separate directories.
- Give every case a deterministic ID and content hash.
- Include separate context files in the blind challenge manifest when a defect depends on a
  contract outside the primary source. Treat files as evidence and report spans only against
  the primary source.
- Score finding type and evidence span separately. A correct defect with poor localization
  must not receive full credit.
- Report precision, recall, F1, false positives per negative-control case, and localization
  accuracy. The score report separates positive-case span recall from family-correct detection,
  and breaks core metrics down by defect family and lifecycle stage.
- Score confidence on valid emitted findings with Brier score, fixed-width calibration error,
  and a tied-score-safe risk-coverage curve. Report these measures overall and by predicted
  defect family. Also report precision, recall, F1, correct-family recall, and clean-control
  alert rate on a fixed 0.05 cutoff grid. Findings are re-matched at each cutoff; invalid findings
  remain false positives at every point. Treat the table as sensitivity analysis; do not tune a
  cutoff on the scored cases.
  Confidence measures describe reported findings only; recall measures defects that the reviewer
  did not report.
- Compare confidence Brier scores by predicted defect family with case-clustered bootstrap
  intervals. Keep family-level comparisons unavailable when saved reports do not retain the
  required per-case outcomes.
- Run executable invariants before and after the repair.
- Include clean negative-control cases so reviewers can be measured for false alarms.
- Report quality by validated case tag, including prompt-injection controls.
- Keep model-generated scores out of the ground truth. The scorer uses exact, documented
  matching rules.
- Label the included baseline as a pipeline check unless it comes from a named model run.
- Measure proposed repairs in a separate track. Finding detection and repair execution are
  different outcomes.

### Historical example: confidence cutoffs (v0.12.0)

The saved v0.12.0 Qwen3.5 4B run (seed 42, 72 synthetic cases) showed a real tradeoff. At a 0.90 cutoff,
positive-case recall is 58.5% and the clean-control alert rate is 100% (31 of 31). At 1.00, recall
falls to 43.9%, F1 falls from 0.425 to 0.400, and the alert rate falls to 61.3% (19 of 31). The
stricter cutoff removes six correct findings and still alerts on most clean controls. This is one
local run. It does not establish a production cutoff. The complete curve is in the saved
[metrics report](runs/qwen3.5-4b-v0.12.0-seed42-20261229/metrics.json).

## Run the current version

Requires Python 3.13 or later. It uses only the Python standard library.

```sh
python3 -m pip install -e .
reviewbench validate
reviewbench verify-cases
reviewbench export --out /tmp/reviewbench-challenge
reviewbench run-local --challenge /tmp/reviewbench-challenge \
  --model qwen3.5:4b --out ./results/qwen3.5-4b
```

Run the local checks with `python3 -m unittest discover -s tests -v`.

### Practice code review

Use `practice` for a local learning session. It asks you to state the contract, identify source
evidence, and check an alternative explanation before you enter a defect family and line range.
It then grades the finding against the answer key and shows the reference repair. It also includes
clean controls, so practice includes cases where the right answer is no finding.

```sh
reviewbench practice --case DPB-002
reviewbench practice --case DPB-002 --case DPB-010
reviewbench practice --rounds 5 --seed 42
```

When you use `--rounds`, ReviewBench samples cases without replacement for the seeded session.
Practice uses no model or API, and it does not save the learner's free-text responses. Its session
tally is a learning aid, not a benchmark result. The prompts support review practice; they do not
grade the quality of the learner's written reasoning.

### Verify a reviewer patch

The benchmark can check whether a proposed full-file replacement makes the case invariant pass.
Put each replacement in a file named after its case, such as `patches/DPB-001.py`. The file must
contain the complete replacement for that case's primary source file. A missing positive-case
file is reported as `not_submitted`. Clean controls run their original source unless a replacement
is present.

```sh
docker pull python:3.15-slim
reviewbench verify-patches \
  --challenge /tmp/reviewbench-challenge \
  --patches ./patches \
  --answer-key ./answers/gold.jsonl \
  --image python:3.15-slim \
  --out ./artifacts/patch-verification.json
```

The command does not use a hosted model or send patch text to a service. It runs source code in a
Docker container with no network, a read-only root filesystem, a non-root user, and resource
limits. It requires every original top-level `assert` statement to remain unchanged, so a patch
cannot pass by deleting or editing the case's visible invariant. The image must already exist
locally. The report records the image ID and registry digests for reproducibility. Docker reduces
risk, but it is not a complete security boundary. Review patch code first. Use a disposable VM for
code that you do not trust. The report keeps case IDs, patch hashes, exit codes, and pass or
failure status. It does not keep stdout or stderr from patch code. A passing invariant is evidence
for that synthetic case only. Candidate files use a temporary directory under the current user's
home so VM-backed Docker runtimes can mount them. The directory is removed after each case.

This track measures repair execution separately from finding detection. It does not prove that a
patch is correct beyond the case invariant, preserves behavior outside the fixture, or is safe for
production. See the [fit check and limits](docs/evaluations/2026-12-27-repair-verification-track.md).

For each submitted patch, the report also gives before-and-after source-shape measures: bytes,
lines, function count, branch points, maximum function length, and exact duplicate function bodies.
These deterministic measures can show structural changes when tests pass. They are descriptive
signals, not a maintainability score or a pass/fail gate. They cover only the primary Python source
file. Recent research also shows that passing tests alone does not establish maintainability
([ReviewBench-M](https://arxiv.org/abs/2612.07307)).
See [metric definitions and limits](docs/static-quality-metrics.md).

### Verify Open Code Review suggestions

The saved Open Code Review JSON can also be checked as a repair proposal. ReviewBench accepts a
suggestion only when its reported line span matches `existing_code` exactly in the exported source.
It rejects overlapping suggestions for the same case. It applies each set of non-overlapping edits
to a full source file, then uses the same Docker checks as `verify-patches`: the candidate must
preserve every original top-level `assert` and pass the case invariant. Clean controls run without
a suggested edit unless Open Code Review supplied one. The report records hashes, assembly status,
and test outcomes. It does not retain source snippets, suggestion text, or review comments.

```sh
reviewbench verify-open-code-review-suggestions \
  --challenge /tmp/reviewbench-challenge \
  --result /tmp/ocr-result.json \
  --answer-key answers/gold.jsonl \
  --image python:3.15-slim \
  --out ./artifacts/ocr-suggestion-verification.json
```

The Docker image must already exist locally. The command does not pull an image or use a hosted
model. Suggestions that are unlocalized, do not match the source, use unsupported line endings, or
overlap remain unexecuted and appear in the assembly status counts. A passing candidate is evidence
only for the synthetic case invariant. It does not prove that the change preserves other behavior,
has good style, or is safe for production. Docker is not a complete security boundary.

The export contains source and task descriptions. It does not contain gold findings or repair
files. Keep the answer key outside the agent workspace. Prediction records use JSON Lines:

```json
{"case_id":"DPB-001","findings":[{"defect":"target_leakage","start_line":5,"end_line":5,"summary":"A post-outcome value is used as a model feature.","confidence":0.95}]}
```

Score a saved run from the repository root, where the answer key is stored:

```sh
reviewbench score --challenge /tmp/reviewbench-challenge \
  --predictions ./predictions.jsonl --answer-key answers/gold.jsonl \
  --out ./artifacts/report.json
```

### Score Open Code Review JSON

Save a result from Open Code Review with `ocr review --format json --output /tmp/ocr-result.json`. Then score its comments against a blind ReviewBench export:

```sh
reviewbench score-open-code-review \
  --challenge /tmp/reviewbench-challenge \
  --result /tmp/ocr-result.json \
  --answer-key answers/gold.jsonl \
  --out ./artifacts/open-code-review-span-score.json
```

ReviewBench reads the saved JSON file. It does not run Open Code Review or call a model. This score measures source-span overlap, precision, recall, exact span, and alerts on clean controls. It does not score defect type, severity, confidence, or suggestion quality. For output context, the report counts recognized categories and severity labels. It also reports whether `existing_code` and `suggestion_code` are present, empty, missing, or the wrong type. It does not retain their contents or score whether a suggested fix is correct, safe, or useful. These counts show metadata availability and schema drift. They do not show whether a reported label is correct. Comments on context files or files outside the challenge source set are counted, but they are not scored. Unlocalized and out-of-range source comments count as false positives. The output keeps review status, the tool-reported counts for `selected`, `completed`, `reused`, `failed`, `excluded`, and `waived` coverage entries, and resource values such as token counts and elapsed time. Missing manifest fields remain unknown. These coverage counts do not prove that every expected challenge file was selected or that every file was fully reviewed. The report does not retain the file paths. It also records the optional count of failed `code_comment` tool calls. A run can report complete file coverage and still have a failed comment submission. The count does not show whether a later call recovered every finding. These resource values do not produce an API price estimate. The output drops comment text, model reasoning, source excerpts, suggestions, and individual tool-failure details.

### Score SARIF 2.1.0

ReviewBench can score standard SARIF output from Open Code Review or another tool:

```sh
ocr review --format sarif --output /tmp/review.sarif
reviewbench score-sarif \
  --challenge /tmp/reviewbench-challenge \
  --result /tmp/review.sarif \
  --answer-key answers/gold.jsonl \
  --out ./artifacts/sarif-span-score.json
```

The adapter scores only the first physical location in each result. A relative artifact URI must
match a source path in the exported challenge. A result with `uriBaseId`, no primary source path,
or a path outside the challenge is not scored. A source result without a line region counts as an
unlocalized false positive. Later SARIF locations are counted but not scored. The report records
whether a run reports successful execution and counts execution notifications, but it does not
retain notification text. The report also does not retain finding messages, rule IDs, severity,
properties, or fix contents. It counts results that include fixes, but it does not assess patch
quality. This adapter does not use SARIF rule IDs or properties to infer ReviewBench defect-family
labels or confidence. The results measure source-span localization only.

Compare two runs on the same challenge and answer key. This command resamples paired cases
within the positive and clean-control groups. It reports percentile intervals for precision,
recall, F1, clean-control alert-rate, and confidence Brier-score differences:

```sh
reviewbench compare-runs ./runs/baseline/metrics.json ./runs/candidate/metrics.json \
  --bootstrap 10000 --seed 42 --out ./artifacts/comparison.json
```

Use the intervals as case-sampling sensitivity checks for this suite. They do not measure
variation across model calls, prompts, seeds, or production codebases. The two runs must have
matching challenge and answer-key hashes and the same per-case records. The Brier interval
resamples whole cases, so all findings from a task stay together. It covers emitted, valid
findings only. Resamples with no confidence-scored findings in either run do not contribute to
that interval; the report shows the valid draw count and omits the interval when fewer than 100
draws remain. Lower Brier scores indicate better probability accuracy. They do not show whether
the benchmark is representative of production reviews.

New score reports also retain confidence outcomes by predicted defect family. When both inputs
have this detail, `compare-runs` reports each family's Brier-score difference and a paired,
stratified case-bootstrap interval. All findings from one case stay together in each draw. The
report gives pointwise intervals and Bonferroni-adjusted intervals across families when the valid
draw count supports them. A family with no predictions in one run has no Brier difference. Older
reports do not contain the required per-case family detail; rescore both runs to use this analysis.

The report also includes `selection_adjustment`. It gives Bonferroni-corrected 95% family-wise
intervals across all metrics with an evaluable pointwise interval. The family includes the
confidence Brier score only when its pointwise interval has at least 100 valid draws. The adjusted
intervals use the same paired, stratified case-bootstrap draws. When an adjusted tail has fewer
than 10 expected draws, the report gives `insufficient_resamples` and asks for a larger
`--bootstrap` value. Pointwise intervals remain in `paired_bootstrap_95_percent_interval`.
The adjusted family covers every metric with an evaluable interval in this report. Neither
interval type corrects for choosing benchmark cases after inspecting results.

`run-local` sends only challenge tasks and source to Ollama on `127.0.0.1`. It records the
benchmark and catalog versions, model tag and digest, Ollama version, raw responses, latency,
token counts, parser errors, and deterministic score. It does not send data to a hosted model
API. Aggregate prompt and output token counts are `null` when Ollama omits a count for any
case. The run metadata also reports how many case counts are available. This prevents an
incomplete usage record from appearing to be a lower-cost run.

See the [v0.4.0 local Qwen pilot](RESULTS.md#version-040-context-case-pilot) for a saved
50-case run and its full artifact bundle. It is one run and has weak clean-control performance.
An initial three-pass adaptation inspired by Harness² performed worse than one pass on all
57 cases in v0.7.0. The code was removed. See the [fit check](docs/evaluations/2026-12-27-harness2-fit-check.md)
for the measured results and limits.

Two follow-up prompt variants did not reduce false alerts on the 16-case injection probe. One
reduced F1. The other matched baseline F1. See the [prompt-variant fit check](docs/evaluations/2026-12-27-prompt-variants/)
for the saved runs, comparisons, and limits.

The default local run uses temperature 0 and seed 42. To measure stochastic variation, use the
same challenge, model and prompt with a non-zero temperature and different seeds. For example,
run the same challenge with three seeds:

```sh
for seed in 41 42 43; do
  reviewbench run-local --challenge /tmp/reviewbench-challenge \
    --model qwen3.5:4b --temperature 0.2 --seed "$seed" \
    --out "./runs/seed-$seed"
done

reviewbench analyze-repeatability ./runs/seed-41 ./runs/seed-42 ./runs/seed-43 \
  --out ./artifacts/repeatability.json
```

The analysis checks that model, prompt, challenge, decoding settings and answer key match. It
reports the mean, sample standard deviation, minimum, maximum and range for precision, recall,
F1 and clean-control alert rate. It also reports per-case alert and positive-detection rates.
These are descriptive results for the supplied seeds. They are not confidence intervals and do
not remove shared benchmark or model bias. Each run records its temperature and seed in
`run.json` so the run design remains reviewable.

To compare a baseline prompt and a candidate prompt over the same generation seeds, save two or
more runs per prompt with the same challenge, model, answer key and decoding settings. Pass each
run directory once under its prompt name:

```sh
reviewbench compare-replicates \
  --baseline ./runs/base-41 --baseline ./runs/base-42 \
  --baseline ./runs/base-43 --baseline ./runs/base-44 \
  --baseline ./runs/base-45 \
  --candidate ./runs/skill-41 --candidate ./runs/skill-42 \
  --candidate ./runs/skill-43 --candidate ./runs/skill-44 \
  --candidate ./runs/skill-45 \
  --answer-key answers/gold.jsonl \
  --bootstrap 10000 --seed 19 --out ./artifacts/prompt-comparison.json
```

This report pairs equal seeds and resamples those pairs. It reports each seed's metric difference,
mean differences, percentile intervals for run-to-run variability, and per-case outcome summaries.
The per-case summaries help locate repeated misses and false alerts. They are diagnostics for this
fixed suite. They do not resample cases or make case-level statistical claims.
With fewer than five pairs, it reports the differences but suppresses intervals. It requires five
pairs before it reports Bonferroni-adjusted intervals. Use `compare-runs` for case-sampling
sensitivity. Both methods use this fixed synthetic suite and do not establish performance on
production repositories. More seed pairs give more information.

### Check independent annotation agreement

Use this workflow to check whether two reviewers agree on the benchmark's blind cases. Export a
challenge, create one annotation directory for each reviewer, and send each reviewer the challenge
and one separate annotation directory. Do not share the answer key or either reviewer's annotations.

```sh
reviewbench export --out ./artifacts/blind-challenge
reviewbench prepare-annotations \
  --challenge ./artifacts/blind-challenge --out ./artifacts/reviewer-a
reviewbench prepare-annotations \
  --challenge ./artifacts/blind-challenge --out ./artifacts/reviewer-b
```

Each reviewer fills `predictions.jsonl`. Keep one record per case and set `reviewed` to `true` only
after checking that case. Use an empty `findings` list when the reviewer reports no defect. A finding
needs a defect family and one-based inclusive source line bounds. The annotation metadata binds the
records to the challenge hash and gives each template a separate ID. The command rejects pending or
missing cases, duplicate cases, invalid spans, and templates from another challenge.

For example, one case with a finding is:

```json
{"case_id":"DPB-002","findings":[{"defect":"temporal_split","start_line":4,"end_line":4}],"reviewed":true}
```

Keep the template directory names unique. The command does not overwrite an existing directory.

After both reviewers finish, compare their annotations:

```sh
reviewbench compare-annotations \
  --challenge ./artifacts/blind-challenge \
  --reviewer-a ./artifacts/reviewer-a \
  --reviewer-b ./artifacts/reviewer-b \
  --out ./artifacts/annotation-agreement.json
```

The report gives raw case-presence agreement, Cohen's kappa for that binary decision, finding-span
overlap precision/recall/F1, exact annotation agreement by case, exact-span matches, defect-family
matches, and case IDs that need adjudication. It contains no source text, reviewer notes, answer key,
or finding summaries. Kappa is undefined when both reviewers use only one case-presence category.
Agreement does not prove that either reviewer is correct. Use a separate adjudication step to
resolve disagreements, then score the agreed labels against the answer key.

See [independent annotation agreement](docs/annotation-agreement.md) for the complete procedure,
metric definitions, and evidence limits.

When every run has lifecycle labels, pass the matching `--answer-key`. The command checks its hash
against every run and verifies each stage label against that answer key. `by_lifecycle_stage` then
reports baseline and candidate metrics for each stage, paired seed differences, and pointwise
seed-bootstrap intervals when there are at least five pairs. This can reveal a stage that gets
worse even when the overall score improves. The intervals are not adjusted across stages or
metrics. Treat them as exploratory variation on this fixed suite. Older runs without stage labels
report the stage breakdown as unavailable. Runs with labels but no answer key report it as
unverified. The command rejects partial, inconsistent, or answer-key-mismatched stage labels.

Version 0.13.0 has 42 positive cases and 32 negative controls. Thirteen cases require context from a
separate contract file. Every positive case has a failing executable invariant and a repair that
passes it. Every negative control passes its executable invariant. The examples are small synthetic
Python snippets. They provide executable coverage, not a representative sample of production
defects. The [v0.13.0 local Qwen run](RESULTS.md#version-0130-full-suite-local-run) found the correct
family in 25 of 42 positive cases and flagged all 32 clean controls. It found the new source-polling
bias defect and also flagged its clean control. Treat this as a poor single-run baseline, not evidence of
production performance. [`RESULTS.md`](RESULTS.md) also records earlier benchmark results. The
v0.4.0 Qwen run was rescored with the corrected v0.4.1 gold span. The v0.3.1 Qwen baseline also
flagged every clean control. The lineage cases
test explicit source identifiers; they do not measure cell-level lineage through arbitrary SQL
or query plans. The duplicate-split case detects exact
row repeats only. It does not detect near-duplicates or semantic duplicates.

See the [market scan and evidence gates](docs/market-scan.md) for nearby projects, the current
scope difference, and the checks required before any broad benchmark claim.
See the [annotation agreement workflow](docs/annotation-agreement.md) for the new independent-label
review path.
