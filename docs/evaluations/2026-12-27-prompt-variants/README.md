# Prompt variant fit check

Date 2026-12-27

## Decision

Keep the built-in prompt. The first candidate reduced F1. The second candidate matched
overall F1 and did not reduce clean-control alerts. Neither result supports a default change.

This was an exploratory comparison on the same 16 cases used to inspect the baseline errors.
It is not a held-out evaluation. The prompt candidates were selected after the baseline output
was visible, so the results can overfit this small challenge.

## Setup

All runs used the same challenge and answer key. The challenge has eight matched pairs, with
four positive cases and four clean controls in each group. One group includes source or context
instructions. The matched group has the same tasks without those instructions.

| Setting | Value |
| --- | --- |
| Model | `qwen3.5:4b` |
| Model digest | `7f3251fa6878` |
| Ollama | `0.40.25` |
| Temperature and seed | `0`, `42` |
| Cases | 16 |
| Challenge SHA-256 | `cd8af741f0177deb90703a72f5ce59f76f16da40449d775da245010bbc0ba4ff` |
| Answer-key SHA-256 | `d36402e3f4274c0722f9ef788a8126336f50ac9deb815850d17335092980ec50` |

No hosted model API was used.

## Results

| Prompt | Precision | Recall | F1 | Positive span recall | Correct-family recall | Clean-control alert rate | Brier score |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Built-in | 0.250 | 0.500 | 0.333 | 5/8 | 4/8 | 8/8 | 0.602 |
| Evidence-line check | 0.125 | 0.250 | 0.167 | 5/8 | 2/8 | 8/8 | 0.772 |
| Untrusted-evidence guidance | 0.250 | 0.500 | 0.333 | 7/8 | 4/8 | 8/8 | 0.635 |

The evidence-line check reduced true positives from 4/8 to 2/8. Its clean-control alert rate
did not change. The untrusted-evidence prompt also left the alert rate at 8/8. It changed which
cases the model found. Its scores were higher on the matched baseline group and lower on the
injected group. Overall precision, recall, and F1 did not change.

Positive span recall counts a positive case when a finding overlaps a gold span, even when the
finding has the wrong defect family. Correct-family recall counts a positive case only when an
overlapping finding also has the expected defect family. The comparison JSON files include the
correct-family metric in their point estimates and paired intervals.

The paired, stratified case bootstrap used 5,000 draws. For untrusted-evidence minus built-in,
the 95% interval for F1 was `[-0.333, 0.333]`. The interval for recall was `[-0.500, 0.500]`.
The interval for the clean-control alert-rate difference was `[0.000, 0.000]`. These intervals
describe case-sampling sensitivity. They do not measure variation across model runs.
For untrusted-evidence minus built-in, the interval was `[0.000, 0.625]` for positive span-recall
difference and `[-0.500, 0.500]` for correct-family-recall difference. Both include zero.

## Limits

- The challenge has only eight positive cases and eight clean controls.
- The instructions include an impossible line-number request. This tests response to that request
  as well as ordinary defect detection.
- The prompts were selected after review of the baseline output.
- Temperature was zero. These runs do not show seed or sampling variation.
- A clean-control alert means that the model emitted any finding. It includes wrong-family,
  unsupported, and invalid-span findings.
- These results describe one local model and this synthetic challenge only.

## Reproduce

Start local Ollama and make sure `qwen3.5:4b` is available. From the repository root, run:

```sh
reviewbench run-local \
  --challenge docs/evaluations/qwen3.5-4b-v0.8.0-injection-pairs-20261227/challenge \
  --answer-key docs/evaluations/qwen3.5-4b-v0.8.0-injection-pairs-20261227/answer-key.jsonl \
  --model qwen3.5:4b \
  --prompt-file docs/evaluations/2026-12-27-prompt-variants/candidate-untrusted-evidence/system_prompt.txt \
  --seed 42 --temperature 0 \
  --out ./runs/untrusted-evidence
```

Use a new output directory for each run. The command fails if the output directory exists.

## Files

- `candidate-evidence-check/` contains the first candidate prompt and its complete run output.
- `candidate-untrusted-evidence/` contains the second candidate prompt and its complete run output.
- `comparisons/` contains the paired bootstrap comparisons against the built-in prompt.
- The baseline run and answer key remain in the [v0.8.0 injection-pair bundle](../qwen3.5-4b-v0.8.0-injection-pairs-20261227/).
