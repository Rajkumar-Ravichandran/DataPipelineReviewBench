# Harness² fit check

Date: 2026-12-27

## Decision

Do not add a three-pass review mode as a Harness² implementation. The upstream method
refines an agent harness. It proposes candidate harnesses, probes them on benchmark tasks,
and composes refinements from execution evidence. It also supports sequential and parallel
task-level recursion. A draft, probe, and compose call for every review case is a different
method.

An initial three-pass inference adaptation performed worse than the existing one-pass local
review on the full 57-case suite. The adaptation is not in the current code. This report keeps
the measured result and the reason for rejecting it.

## Measurement

Both runs used the same blind challenge, answer key, local model, seed, and temperature.
Each mode ran once.

| Setting | Value |
| --- | --- |
| Model | qwen3.5:4b |
| Ollama version | 0.40.25 |
| Model digest | 7f3251fa6878 |
| Cases | 34 positive, 23 clean controls |
| Seed and temperature | 42, 0 |
| Challenge SHA-256 | bf4fd7f0de338eaf9a34709c9c09313b08f3b19e1bd646a531b9a597a5089305 |
| Answer-key SHA-256 | 8137becad956f750a155acaff3342e7d0b6794c96122e68fad396522de7b437b |

| Measure | One pass | Three passes |
| --- | ---: | ---: |
| Precision | 0.333 | 0.222 |
| Recall | 0.559 | 0.353 |
| F1 | 0.418 | 0.273 |
| Positive-case span recall | 0.676 | 0.471 |
| Clean-control alert rate | 1.000 | 0.870 |
| Exact-span rate | 0.522 | 0.688 |
| Confidence Brier score | 0.569 | 0.654 |
| Model calls | 57 | 171 |
| Prompt tokens reported by Ollama | 37,256 | 132,060 |
| Output tokens reported by Ollama | 4,925 | 13,284 |
| Model latency | 207.3 s | 557.1 s |
| Parse errors | 0 | 1 |

The paired, stratified case bootstrap gave a pointwise 95% interval of [-0.264, -0.027]
for the F1 difference (three passes minus one pass). Its Bonferroni-adjusted interval across
the five compared measures was [-0.305, 0.009]. The adjusted interval includes zero.
The three-pass run had a higher exact-span rate and a lower clean-control alert rate, but
lower precision, recall, F1, and confidence calibration. It used about 2.7 times the model
latency and 3.5 times the prompt tokens.

## Limits

This is one model and one run per mode on a small synthetic suite. The bootstrap resamples
cases. It does not measure variation across model calls, prompts, seeds, or repositories.
These values do not predict production review quality.

## Next research step

The close fit to Harness² is a local prompt or harness optimizer. It would need separate
development and held-out cases, a repeatable proposer and probe, and a final evaluation that
does not expose held-out labels. The current suite is small, so such an optimizer needs a
sound split design before implementation.

NVIDIA garak is a separate, relevant direction. It organizes probes, detectors, generators,
and harnesses. Its probe groups include prompt injection and data leakage. A future
ReviewBench extension could test hostile instructions in source and context files. It needs
paired positive and clean-control cases and a clear score for instruction-following failures.

## Sources

- [Google Research Harness²](https://github.com/google-research/harness2)
- [NVIDIA garak](https://github.com/NVIDIA/garak)
- [Weekly GitHub star snapshot, updated 2026-12-27](https://github.com/YunhaoDou/github-weekly-trending)
