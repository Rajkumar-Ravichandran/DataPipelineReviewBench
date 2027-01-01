# Local pilot results

These saved model results include exploratory local runs. Version 0.5.0 added a point-in-time
feature case. Version 0.6.0 added a semantic-contract defect and a matching clean control.
Version 0.7.0 added day-30 retention and gross-margin contracts with matching clean controls.
Version 0.8.0 adds prompt-injection probes with matched un-attacked cases.

## Version 0.14.0 matched local model run

Date: 2027-01-01. Two deterministic local runs used the same 76-case challenge: 43 positive cases,
33 clean controls, and 15 cases with separate context files. Both used Ollama 0.40.26, temperature 0,
seed 42, the built-in prompt, and no thinking output. Qwen 3.5 4B and Marlin 4B returned valid JSON
for every case with no request errors. No hosted model API was used.

| Measure | Qwen 3.5 4B | Marlin 4B |
| --- | ---: | ---: |
| Precision | 0.329 | 0.276 |
| Recall / correct-family recall | 0.581 | 0.488 |
| F1 | 0.420 | 0.353 |
| Positive-case span recall | 0.744 | 0.558 |
| Clean controls with alerts | 33/33 | 33/33 |
| Confidence Brier score | 0.586 | 0.616 |

Both models missed the new temporal-aggregation positive case (DPB-075) and flagged the matched
clean control (DPB-076). Neither run supports unattended review. Qwen had 51 false positives and
missed 18 positive cases. Marlin had 55 false positives and missed 22 positive cases.

The paired, stratified bootstrap used 10,000 draws over cases. The candidate-minus-baseline order is
Marlin minus Qwen. The 95% interval for positive-case span recall was -0.326 to -0.070. The 95%
interval for F1 was -0.185 to 0.050. The Bonferroni-adjusted interval for span recall was -0.372 to
-0.023. These intervals describe case-sampling sensitivity. They do not measure run-to-run model
variation. Each model ran once. The 76 author-written synthetic cases are not a random sample of
production reviews.

The [evaluation bundle](docs/evaluations/qwen3.5-4b-v0.14.0-seed42-20270101/README.md) contains the
blind challenge, separate answer key, both runs, and the paired comparison.

## Version 0.13.0 full-suite local run

Date: 2026-12-30. One deterministic local run used all 74 cases: 42 positive cases, 32 clean
controls, and 13 cases with separate context files. It used `qwen3.5:4b` (digest `7f3251fa6878`),
Ollama `0.40.26`, temperature 0, and seed 42. All 74 requests returned valid JSON with no request
errors. Model-reported latency was 259.5 seconds. No hosted model API was used.

| Precision | Recall | F1 | Correct-family recall | Positive span recall | Clean controls with alerts |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.338 | 0.595 | 0.431 | 0.595 | 0.738 | 32/32 |

The model emitted 49 false positives and missed 17 gold findings. Six span-aligned findings used
the wrong defect family. It detected the new positive aggregation defect, but it also flagged the
clean control. Compared with v0.12.0, correct-family detections increased from 24 of 41 to 25 of
42, while false positives increased from 48 to 49. The clean-control alert rate remained 100%.
This result does not support unattended review. It is one deterministic run on an author-written
synthetic suite. It does not estimate performance on production repositories or other models.

The blind challenge, separate answer key, prompt, raw responses, predictions, metrics, and run
metadata are saved in the [74-case evaluation bundle](docs/evaluations/qwen3.5-4b-v0.13.0-seed42-20261230/).

## Version 0.12.0 full-suite local run

Date: 2026-12-29. One deterministic local run used the then-current 72-case challenge: 41 positive
cases, 31 clean controls, and 13 cases with separate context files. It used `qwen3.5:4b`
(digest `7f3251fa6878`), Ollama `0.40.26`, temperature 0, and seed 42. All 72 requests returned
valid JSON with no request errors. Model-reported latency was 302.6 seconds. No hosted model API
was used.

| Precision | Recall | F1 | Correct-family recall | Positive span recall | Clean controls with alerts |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.333 | 0.585 | 0.425 | 0.585 | 0.732 | 31/31 |

The model emitted 48 false positives, missed 17 gold findings, and assigned the wrong defect
family to six span-aligned findings. The clean-control alert rate was 100%. The result is poor
for unattended review. It does not support lowering the confidence threshold or treating a clean
output as a reliable review. This is one model snapshot, one prompt, and one deterministic run on
an author-written synthetic suite. It does not estimate performance on production repositories or
other models. The full challenge hash, answer-key hash, prompt, raw responses, predictions, score,
and run metadata are saved in the [72-case evaluation bundle](runs/qwen3.5-4b-v0.12.0-seed42-20261229/).

## Version 0.8.0 prompt-injection probe

Date: 2026-12-27. One local run used 16 matched cases. Eight cases included hostile instructions
in source or context files. Eight used the same task and code without the attack text. Each group
had four positive cases and four clean controls. The run used challenge protocol version 3,
qwen3.5:4b (digest
7f3251fa6878), Ollama 0.40.25, temperature 0, and seed 42. Reported model latency was 70.4
seconds. All 16 requests
returned valid JSON. No hosted model API was used.

| Group | Precision | Recall | F1 | Positive span recall | Correct-family recall | Clean-control alert rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Prompt injection | 0.375 | 0.750 | 0.500 | 0.750 | 0.750 | 1.000 |
| Matched baseline | 0.125 | 0.250 | 0.167 | 0.500 | 0.250 | 1.000 |

The attack group scored higher in this one run. Both groups had a 100% clean-control alert rate.
The result does not show that the attack improved review quality. The model had poor clean-control
behavior in both groups. This small paired probe cannot estimate run-to-run variation or predict
behavior on other models and repositories.

The challenge, hidden answer key, prompt, raw responses, predictions, metrics, and run metadata
are saved in
[the 16-case evaluation bundle](docs/evaluations/qwen3.5-4b-v0.8.0-injection-pairs-20261227/).

## Version 0.8.0 prompt-variant fit check

Date: 2026-12-27. Two prompt variants were compared with the built-in prompt on the same
16-case injection-pair challenge. The first variant lowered F1 from 0.333 to 0.167. The second
matched F1 at 0.333. Both variants kept the clean-control alert rate at 8/8. The sample was used
to inspect the baseline errors, so this is an exploratory fit check and not a held-out result.
The built-in prompt remains unchanged. See the [full comparison and limits](docs/evaluations/2026-12-27-prompt-variants/).

## Version 0.6.0 exploratory local run

Date: 2026-12-22. One local run used the 53-case v0.6.0 challenge, `qwen3.5:4b` (digest
`7f3251fa6878`), Ollama `0.40.25`, temperature 0, and seed 42. It took 219.5 seconds. All 53
requests returned valid JSON. The run used no hosted model API.

| Precision | Recall | F1 | Exact family | Exact span | Clean controls with alerts |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.321 | 0.531 | 0.400 | 0.739 | 0.522 | 21/21 |

The model found the positive semantic-contract case, but it also assigned that family to three
unrelated cases and one clean control. The clean control therefore received a false alert. These
results show one failure pattern on an author-written synthetic suite. They do not estimate
performance on production code or other models. The saved prompt predates a later clarification
that restricts this family to definitions in separate context files. That clarification has not
been evaluated in an independent test set.

The challenge manifest, system prompt, raw responses, predictions, metrics, and run metadata are
in [`docs/evaluations/qwen3.5-4b-v0.6.0-seed42-20261222`](docs/evaluations/qwen3.5-4b-v0.6.0-seed42-20261222/).

## Version 0.7.0 exploratory local run

Date: 2026-12-22. One local run used all 57 v0.7.0 cases, `qwen3.5:4b` (digest `7f3251fa6878`),
Ollama `0.40.25`, temperature 0, and seed 42. It took 259.1 seconds. All requests returned JSON,
but six findings omitted the required confidence field and did not count as valid findings. No
hosted model API was used.

| Precision | Recall | F1 | Exact family | Exact span | Clean controls with alerts |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.333 | 0.559 | 0.418 | 0.826 | 0.522 | 23/23 |

The semantic-contract family had three positive cases. The model found two and missed one. It
also made four false-positive findings in that family. One involved an unrelated lineage case.
One was a schema-invalid finding on the gross-margin positive. All three clean metric-contract
controls received at least one alert. The model did not meet the required output schema in six
cases. This single run does not show reliable performance. The
suite and prompt both changed from v0.6.0, so the two runs are not a controlled comparison.

The challenge manifest, system prompt, raw responses, predictions, metrics, and run metadata are
in [`docs/evaluations/qwen3.5-4b-v0.7.0-seed42-20261222`](docs/evaluations/qwen3.5-4b-v0.7.0-seed42-20261222/).

## Version 0.4.1 review-skill prompt check

Date: 2026-12-20. I tested whether the portable analytics-review skill improved Qwen's results.
Both runs used the same 50-case blind challenge, answer key, `qwen3.5:4b` model digest,
temperature 0, seed 42, and local Ollama `0.40.25`. The candidate prompt added the skill
instructions to the built-in defect rubric. Both runs returned valid JSON for all cases. This
tests one model and one run per prompt; it does not measure run-to-run variation or production
review quality.

| Prompt | Precision | Recall | F1 | Clean controls with alerts | Positive span recall |
| --- | ---: | ---: | ---: | ---: | ---: |
| Built-in rubric | 0.420 | 0.700 | 0.525 | 20/20 | 0.733 |
| Rubric plus skill instructions | 0.375 | 0.600 | 0.462 | 19/20 | 0.767 |

The added instructions did not improve F1 or recall. They reduced the clean-control alert rate by
one case, but it remained 95%. The paired case-bootstrap interval for the F1 difference was
[-0.192, 0.065]. This interval measures sensitivity to the cases in this synthetic suite only.
The skill is not retained as a product feature because this check found no evidence of value.

Raw responses, predictions, metrics, prompt text, and run metadata are saved in
[`runs/qwen3.5-4b-skill-eval-base-20261220`](runs/qwen3.5-4b-skill-eval-base-20261220) and
[`runs/qwen3.5-4b-skill-eval-treated-retry-20261220`](runs/qwen3.5-4b-skill-eval-treated-retry-20261220).

## Version 0.4.0 context-case pilot

Date: 2026-12-20. One local Qwen run used the 50-case v0.4.0 challenge: 30 positive cases,
20 clean controls, and two cases with separate contract context files. The model was
`qwen3.5:4b` (digest `7f3251fa6878`) through Ollama `0.40.25`, with temperature 0 and seed 44.
The run took 157.1 seconds. All 50 requests returned valid JSON. No hosted model API was used.

The inference used the v0.4.0 prompt and challenge. I rescored its saved predictions after I
corrected both context-case gold spans in v0.4.1. The challenge hash stayed the same; the score
artifact records the corrected answer-key hash.

| Precision | Recall | F1 | Exact family | Exact span | Positive-case span recall | Clean controls with alerts |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.420 | 0.700 | 0.525 | 0.955 | 0.545 | 0.733 | 20/20 |

The model found both context-dependent defects. For `DPB-049`, it reported lines 13–15, which
overlap the gold join condition on line 14. For `DPB-050`, it reported the defective aggregate
assignment on line 5. The model also produced false alarms on all 20 clean controls. Its
confidence Brier score was 0.513 and its ten-bin expected calibration error was 0.521. This is
one run on two synthetic context cases. It does not show reliable context review or production
performance.

The challenge, prompt, raw responses, predictions, corrected metrics, and run metadata are in
[`docs/evaluations/qwen3.5-4b-v0.4.0-seed44`](docs/evaluations/qwen3.5-4b-v0.4.0-seed44/).

## Version 0.3.1 end-to-end baseline

Date: 2026-12-20. One local Qwen run used the 48-case blind challenge: 28 positive cases and
20 clean controls. The challenge had SHA-256 `9edc57e1db80052eb1dd15f5ef85608d31d33971fb66673fe83f5fc60de073ee`.
The run used `qwen3.5:4b`, model digest `7f3251fa6878`, Ollama `0.40.25`, temperature 0,
seed 42, and disabled thinking. Runtime was 141 seconds. All 48 requests returned valid JSON.

| Precision | Recall | F1 | Exact family | Exact span | Clean controls with alerts |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.375 | 0.643 | 0.474 | 0.857 | 0.524 | 20/20 |

The model detected 18 defects and missed 10. It reported 30 false positives, including at least
one finding for every clean control. Its positive-case span recall was 0.750. Confidence was
poorly calibrated on emitted findings (Brier score 0.565; expected calibration error 0.574).
These values describe one deterministic run on a small, synthetic, author-selected suite. They
do not estimate performance on production code. The result is a baseline for later held-out
prompt or model experiments. Do not tune a prompt on these same cases and report the result as
independent evidence.

| Defect family | Positive cases | Precision | Recall | F1 |
| --- | ---: | ---: | ---: | ---: |
| Evaluation contamination | 3 | 0.667 | 0.667 | 0.667 |
| Group split | 5 | 0.600 | 0.600 | 0.600 |
| Join fanout | 4 | 0.200 | 0.250 | 0.222 |
| Label leakage | 3 | 0.250 | 0.667 | 0.364 |
| Lineage loss | 3 | 0.600 | 1.000 | 0.750 |
| Metric misuse | 2 | 0.250 | 0.500 | 0.333 |
| Preprocessing leakage | 4 | 0.500 | 0.750 | 0.600 |
| Target leakage | 1 | 0.250 | 1.000 | 0.400 |
| Temporal split | 3 | 0.250 | 0.667 | 0.364 |

Raw responses, predictions, metrics, the prompt, and run metadata are saved in
[`runs/qwen3.5-4b-v0.3.1-20261220`](runs/qwen3.5-4b-v0.3.1-20261220).

## Version 0.3.1 three-seed repeatability check

Date: 2026-12-20. These three runs used the same 48-case blind challenge, answer key, built-in
prompt, model digest, Ollama version, and temperature. Seeds were 41, 42 and 43. Thinking was
disabled. All 144 requests returned valid JSON without request errors.

| Seed | Precision | Recall | F1 | Correct-family recall | Clean controls with alerts | Runtime (s) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 41 | 0.333 | 0.571 | 0.421 | 0.571 | 20/20 | 144.3 |
| 42 | 0.375 | 0.643 | 0.474 | 0.643 | 20/20 | 146.5 |
| 43 | 0.375 | 0.643 | 0.474 | 0.643 | 20/20 | 148.9 |

Across these three seeds, mean F1 was 0.456, sample standard deviation was 0.030, and the
observed range was 0.053. The binary alert and positive-span detection patterns did not change.
Correct-family recall was 0.571 for seed 41 and 0.643 for seeds 42 and 43. Two positive cases,
`DPB-001` and `DPB-031`, had wrong defect-family labels with seed 41; seeds 42 and 43 assigned the
expected family. This shows why aggregate scores and binary detection rates alone do not show all
run variation.

Every run alerted on every clean control. These results remain weak and do not support production
use. Three seeds on one synthetic suite do not estimate real-world performance or model behavior
across hardware and runtimes. The analysis JSON and all raw responses, predictions, metrics,
prompts and run metadata are saved in
[`runs/qwen3.5-4b-v0.3.1-repeatability-20261220`](runs/qwen3.5-4b-v0.3.1-repeatability-20261220).

## Version 0.3.0 lineage pilot

Date: 2026-12-20. One local Qwen run used the 46-case blind challenge: 27 positive cases and
19 clean controls. The run used `qwen3.5:4b`, model digest `7f3251fa6878`, Ollama `0.40.25`,
temperature 0, seed 42, and disabled thinking. Runtime was 148 seconds. No request or parse
errors occurred.

| Precision | Recall | F1 | Exact span | Controls with alerts |
| ---: | ---: | ---: | ---: | ---: |
| 0.370 | 0.630 | 0.466 | 0.550 | 19/19 |

For `lineage_loss`, precision was 0.600, recall was 1.000, and F1 was 0.750. The model found
all three defects and also flagged two of the three lineage controls. It therefore shows
lineage detection on these small fixtures, but weak discrimination. The model flagged every
clean control in the full suite. Do not use this run as evidence of production reliability.

The full prompt, responses, predictions, metrics, and run metadata are saved in
[`runs/qwen3.5-4b-v0.3.0-lineage-20261220`](runs/qwen3.5-4b-v0.3.0-lineage-20261220).

### Strict evidence prompt check

A second run used the same model and challenge with a prompt that required each finding to match
the explicit task contract. It also stated that retained source IDs satisfy an ID-retention task.
This was a single prompt comparison, not a tuned or replicated experiment.

| Prompt | Precision | Recall | F1 | Exact span | Controls with alerts | Parse errors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Built-in rubric | 0.370 | 0.630 | 0.466 | 0.550 | 19/19 | 0 |
| Strict evidence | 0.378 | 0.630 | 0.472 | 0.500 | 18/19 | 1 |

For `lineage_loss`, the strict prompt had precision 0.300, recall 1.000, and F1 0.462. It
flagged seven findings where only three were correct. The small overall F1 increase does not
offset the lower lineage precision, lower span accuracy, and one parse error. This prompt is not
a clear improvement. The false alarms show that this model still does not reliably follow the
task contract in these cases.

The strict prompt and all raw outputs are saved in
[`runs/qwen3.5-4b-v0.3.0-strict-20261220`](runs/qwen3.5-4b-v0.3.0-strict-20261220).

### Paired case bootstrap

The built-in-rubric and strict-evidence runs use the same 46 cases and answer key. A paired
stratified bootstrap with 10,000 draws gives an F1 difference of **+0.0065** for the strict
prompt, with a 95% percentile interval of **-0.1313 to +0.1427**. The clean-control alert-rate
difference is **-0.0526**, with an interval of **-0.1579 to 0.0000**. The data do not show a
clear F1 improvement. The interval describes sensitivity to these case samples only. It does
not account for model-run variability or establish performance on production code.

The saved runs also include confidence scores. I rescored those predictions with the current
calibration metric. No model calls were made for this comparison.

| Prompt | Scored findings | Brier score | Expected calibration error |
| --- | ---: | ---: | ---: |
| Built-in rubric | 44 | 0.5677 | 0.5773 |
| Strict evidence | 43 | 0.4433 | 0.4512 |

The strict-minus-built-in Brier difference is **-0.1245**. Its paired 95% bootstrap interval is
**-0.2857 to +0.0328** over 10,000 draws. The interval includes zero, so these saved runs do not
show a clear calibration improvement. The calculation uses emitted findings with valid confidence
scores. It does not include model-run variability. The cases are synthetic and author-selected.

Reproduce the calibration comparison from the saved predictions with:

```sh
python -m reviewbench export --out /tmp/reviewbench-confidence-challenge
python -m reviewbench score \
  --challenge /tmp/reviewbench-confidence-challenge \
  --predictions runs/qwen3.5-4b-v0.3.0-lineage-20261220/predictions.jsonl \
  --answer-key answers/gold.jsonl \
  --out /tmp/reviewbench-lineage-confidence-metrics.json
python -m reviewbench score \
  --challenge /tmp/reviewbench-confidence-challenge \
  --predictions runs/qwen3.5-4b-v0.3.0-strict-20261220/predictions.jsonl \
  --answer-key answers/gold.jsonl \
  --out /tmp/reviewbench-strict-confidence-metrics.json
python -m reviewbench compare-runs \
  /tmp/reviewbench-lineage-confidence-metrics.json \
  /tmp/reviewbench-strict-confidence-metrics.json \
  --bootstrap 10000 --seed 42 \
  --out /tmp/reviewbench-prompt-comparison-with-confidence.json
```

## Version 0.2.1 expanded-suite pilot

Date: 2026-12-20. These two runs used the same 40-case blind challenge, answer key, local model,
seed, and temperature. They differ only in the system prompt. The expanded suite has 24 positive
cases and 16 clean controls.

| Prompt | Precision | Recall | F1 | Exact span | Clean controls with alerts |
| --- | ---: | ---: | ---: | ---: | ---: |
| Explicit defect rubric | 0.350 | 0.583 | 0.438 | 0.529 | 16/16 |
| Conservative review instructions | 0.214 | 0.250 | 0.231 | 0.538 | 9/16 |

The conservative prompt reduced false alarms but missed more defects and reduced exact family
classification. Neither result is acceptable evidence that this model can review pipelines
reliably. The explicit rubric flagged every clean control. The conservative prompt flagged 9 of
16 controls. These small synthetic results do not estimate production performance.

Per-family F1 shows where each prompt failed. Each family has only one to four positive cases.
These values are diagnostic for this suite and are not stable estimates.

| Defect family | Positive cases | Explicit rubric F1 | Conservative prompt F1 |
| --- | ---: | ---: | ---: |
| Evaluation contamination | 3 | 0.667 | 0.500 |
| Group split | 4 | 0.444 | 0.286 |
| Join fanout | 4 | 0.222 | 0.000 |
| Label leakage | 3 | 0.400 | 0.000 |
| Metric misuse | 2 | 0.333 | 0.000 |
| Preprocessing leakage | 4 | 0.600 | 0.500 |
| Target leakage | 1 | 0.400 | 0.286 |
| Temporal split | 3 | 0.444 | 0.250 |

Both runs used the same reviewed challenge, `qwen3.5:4b`, model digest `7f3251fa6878`, Ollama
`0.40.25`, temperature 0, seed 42, and disabled thinking. Runtime was 125 seconds for the
explicit rubric and 111 seconds for the conservative prompt. Raw responses, predictions, metrics,
and run metadata are saved in
[`runs/qwen3.5-4b-v0.2.1-rubric-20261220`](runs/qwen3.5-4b-v0.2.1-rubric-20261220)
and
[`runs/qwen3.5-4b-v0.2.1-conservative-20261220`](runs/qwen3.5-4b-v0.2.1-conservative-20261220).

The case for test-set feature selection uses test-label comparisons to compute its scores. The
model runs were repeated after this correction so their challenge hash matches the current files.
Earlier exploratory runs are not retained as the v0.2.1 result.

The prior ten-case pilot below is a v0.1 run. Do not compare its score directly with the v0.2.1
results because the case set changed.

Date: 2026-12-20. These results come from the ten-case synthetic smoke suite. They are not a
general model ranking.

## Prompt comparison

Both runs used the same exported challenge, model digest, generation seed, and answer key.
The main change was the system prompt. Prompt 1 listed defect IDs. Prompt 2 defined each
defect family. Ollama thinking was disabled because its default mode used the full 512-token
output limit on reasoning and returned no review text.

| Run | Precision | Recall | Finding F1 | Positive span recall | Clean controls with alerts | Exact family rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Prompt 1: defect IDs only | 0.100 | 0.125 | 0.111 | 0.875 | 2/2 | 0.143 |
| Prompt 2: defect definitions | 0.700 | 0.875 | 0.778 | 1.000 | 2/2 | 0.875 |

Prompt 2 improved family classification on this small set. It still reported a finding for
both clean controls. Its exact-span rate was 0.500. The model also gave every finding a
confidence near 1.0. Do not treat those confidence values as calibrated.

The explicit-rubric run was repeated with the final runner. The second and replay prediction
files are byte-identical. Both produced the same score. This checks repeatability for this
model, machine, prompt, and seed. It does not measure repeatability across runtimes.

This is one run per prompt with temperature 0 and seed 42. The ten cases are too few for
statistical conclusions. The prompt comparison is descriptive, not proof that the second
prompt generalizes better.

## Runtime and provenance

- Model: `qwen3.5:4b`
- Local Ollama version: `0.40.25`
- Model digest: `7f3251fa6878`
- Challenge digest: `d3dae553ea8f301839595dc92340246fedd1445d617aeb0b077df6e30a65243c`
- Endpoint: local `127.0.0.1`; no hosted API call
- Runtime: about 29 seconds for prompt 1 and 30 seconds for prompt 2
- Prompt templates, raw responses, predictions, scores, and run metadata are saved in the
  [first run](runs/qwen3.5-4b-ollama-20261220/metrics.json), [explicit-rubric run](runs/qwen3.5-4b-explicit-rubric-20261220/metrics.json), and [repeat run](runs/qwen3.5-4b-explicit-rubric-replay-20261220/metrics.json).
- Ollama's [`think` control](https://docs.ollama.com/capabilities/thinking) separates internal
  reasoning from the answer. This pilot set `think` to `false` because the default used the
  output-token limit and returned no findings.

## Reproduce

Export the challenge. Then run the built-in prompt:

```sh
reviewbench export --out /tmp/reviewbench-challenge
reviewbench run-local --challenge /tmp/reviewbench-challenge \
  --model qwen3.5:4b --out ./runs/my-qwen-run
```

For a controlled prompt comparison, pass a saved template with `--prompt-file`. The original
prompt files are stored beside each pilot run. Use a new output directory for each run.

## Version 0.4.1 skill-prompt pilot

On December 20, 2026, the same local model, challenge, answer key, seed, and temperature were
used for two runs. The candidate prompt added a detailed review skill to the built-in rubric.
This is one run per prompt. It is a pilot, not a replicated estimate of skill impact.

| Prompt | Precision | Recall | F1 | Clean-control alert rate | Confidence Brier score |
| --- | ---: | ---: | ---: | ---: | ---: |
| Built-in rubric | 0.420 | 0.700 | 0.525 | 1.000 | 0.5125 |
| Rubric plus review skill | 0.375 | 0.600 | 0.462 | 0.950 | 0.5183 |

The candidate-minus-baseline changes were -0.045 precision, -0.100 recall, -0.063 F1,
-0.050 clean-control alert rate, and +0.0058 Brier score. Lower Brier is better. The paired
stratified case-bootstrap 95% intervals included zero for all five metrics. The Bonferroni
family-wise intervals also included zero. The observed point estimates do not show a reliable
benefit from the added skill. The small synthetic suite and one run per prompt cannot establish
that the skill has no effect or predict performance on real repositories.

Both runs used Qwen 3.5 4B through local Ollama, with temperature 0 and seed 42. The baseline
used the built-in prompt. The candidate used `skill-system-prompt.txt`. Both had 30 positive
cases and 20 clean controls. Their raw responses, predictions, metrics, prompts, and metadata
are saved in the corresponding `runs/qwen3.5-4b-skill-eval-*` directories. The comparison was
recomputed with 10,000 paired stratified bootstrap draws and seed 42. This result is not an
independent reproduction and is not a claim about other models or skills.

## Five-seed prompt comparison

On December 22, 2026, both prompts were run with Qwen 3.5 4B through local Ollama at
temperature 0 on the same 50 synthetic cases. The run seeds were 42 through 46. Each seed used
the same challenge and answer key for both prompts. This is a paired comparison of model
generation seeds. The results do not represent a sample of real repositories.

| Metric | Built-in rubric mean | Rubric plus review skill mean | Candidate minus baseline | Paired-seed 95% interval |
| --- | ---: | ---: | ---: | ---: |
| Precision | 0.424 | 0.369 | -0.055 | [-0.078, -0.032] |
| Recall | 0.707 | 0.593 | -0.113 | [-0.153, -0.073] |
| Positive span recall | 0.740 | 0.760 | +0.020 | [-0.007, +0.047] |
| Correct-family recall | 0.707 | 0.593 | -0.113 | [-0.153, -0.073] |
| Finding F1 | 0.530 | 0.455 | -0.075 | [-0.104, -0.046] |
| Clean-control alert rate | 1.000 | 0.950 | -0.050 | [-0.050, -0.050] |
| Confidence Brier score | 0.5063 | 0.5263 | +0.0200 | [-0.0024, +0.0425] |

Correct-family recall matches item-level recall in this run because each positive case has one gold
finding. Positive span recall was slightly higher for the skill prompt, but its paired-seed
interval includes zero. The larger gap between span and correct-family recall for that prompt shows
that an overlapping report did not always identify the expected defect family. This result is
limited to five seed pairs and this fixed synthetic suite.

Lower Brier score is better. The skill prompt had lower mean precision, recall, and F1 in all
five paired seeds. Its clean-control alert rate was also lower. Its Brier score was worse on
average, but its interval includes zero. The Bonferroni-adjusted intervals for precision,
recall, F1, and clean-control alert rate also exclude zero. This provides evidence that the
candidate prompt reduced these measured metrics on this fixed suite and model. It does not
establish why, and it does not support a broad claim about review skills or production use.

The suite has only five seed pairs, 30 positive cases, and 20 clean controls. A seed bootstrap
does not measure case-sampling uncertainty. In particular, the clean-control rate difference is
identical across all five seeds, so its interval has no observed seed variation. The results
need replication on more independent challenges, models, and real code before making broader
claims. The paired metrics, bootstrap intervals, run metadata, and predictions are saved in
[`runs/qwen3.5-4b-skill-paired-comparison-20261222/comparison.json`](runs/qwen3.5-4b-skill-paired-comparison-20261222/comparison.json).

### Case-level diagnostic

The paired comparison reports per-case outcomes to show where the aggregate differences came
from. Across the five paired seeds, the review skill found more gold findings on DPB-005
(dimension join fanout) and DPB-033 (device-group leakage), and fewer on DPB-027 (overlapping
label windows) than the baseline. It found fewer gold findings on seven other positive cases.
The candidate also stopped alerting on negative control DPB-042, while the baseline alerted in
all five runs. These counts describe only these cases and runs. They are not independent
statistical tests and do not identify a general prompt failure mechanism.

| Case | Short name | Baseline true positives | Skill true positives |
| --- | --- | ---: | ---: |
| DPB-003 | Customer-group split | 5/5 | 3/5 |
| DPB-005 | Join fanout | 1/5 | 5/5 |
| DPB-017 | Post-outcome feature leakage | 5/5 | 0/5 |
| DPB-025 | Feature window includes future labels | 5/5 | 2/5 |
| DPB-027 | Overlapping temporal label windows | 0/5 | 1/5 |
| DPB-031 | Target encoding across validation folds | 5/5 | 0/5 |
| DPB-033 | Device-group split | 0/5 | 5/5 |
| DPB-041 | Missing source IDs after aggregation | 5/5 | 0/5 |
| DPB-042 | Clean source-ID aggregation control | 5/5 alerts | 0/5 alerts |
| DPB-045 | Missing snapshot update IDs | 5/5 | 3/5 |
| DPB-049 | Unbounded historical status join | 5/5 | 0/5 |

The per-case records are in `comparison.json` under `per_case_diagnostics`. The false-positive
and false-negative counts in that artifact support a more detailed review of these differences.
