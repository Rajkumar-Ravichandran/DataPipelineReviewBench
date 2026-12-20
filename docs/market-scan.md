# Market scan and scope check

Checked on 2026-12-20. This note records the adjacent projects that affect the benchmark
design. Star counts change. They are not evidence of product quality.

## Related projects

| Project | Published focus | Design implication |
| --- | --- | --- |
| [Alibaba Open Code Review](https://github.com/alibaba/open-code-review) | Hybrid deterministic and agent review, with line-level findings and multi-language rules | Do not build another general code-review agent. Measure a narrow failure domain. |
| [Cloudflare Security Audit Skill](https://github.com/cloudflare/security-audit-skill) | Multi-phase security audit with independently checked findings | Reproduction and independent checks matter more than a long list of model-written comments. |
| [LLM-SRE-Bench](https://github.com/PhyByte/LLM-SRE-Bench) | Includes 52 seeded code-review cases in each of four languages | A ten-case, one-language project cannot claim broad code-review coverage. |
| [AACR-Bench](https://github.com/alibaba/aacr-bench) | Expert-reviewed repository-level review data across ten languages | Repository context and reviewed labels are an established direction. |
| [leakage-detection-bench](https://github.com/initiative1972/leakage-detection-bench) | Thirty-six ML task specifications with leakage detection, type, and localization scoring | Leakage reasoning is already covered at the task-specification level. A code benchmark must use executable pipeline behavior to add value. |
| [Context Mode](https://github.com/mksglu/context-mode) | Local tool-output reduction with a [66-scenario benchmark](https://github.com/mksglu/context-mode/blob/main/bench/README.md) and repeated-run summaries | Measure answer and evidence quality with context savings. Do not use byte reduction alone as a quality score. |
| [AgenticDataBench](https://github.com/AgenticDataBench/AgenticDataBench) | Broad data-science agent tasks and skills | Workflow breadth is useful, but it does not replace executable checks for specific pipeline defects. |

The [weekly trending snapshot for 2026-12-20](https://tierlist.tech/daily/) lists Context Mode
with about 5,515 stars gained that week. This is a third-party tracker estimate, not a measure
of product quality. Its
benchmark design supports testing repeated runs and reporting variability. This project now
supports repeated local model runs with distinct seeds and reports run-to-run variation in
scores and per-case alerts. The analysis is descriptive for the supplied seeds. It does not
produce confidence intervals or remove shared model and benchmark bias. The existing paired
case bootstrap still measures case-sampling sensitivity only.

## Current distinction

This project evaluates Python data-pipeline snippets. A positive case has an executable
invariant that fails on the defect and passes on a separate repair. The benchmark also has
clean controls, a blind export, source-span scoring, and deterministic local execution. It
does not call a model or make a language-independent claim.

This distinction is plausible, but it is not yet proven to be useful. Version 0.3.1 has 28
positive cases and 20 negative controls. The cases are small and synthetic. They are a
broader protocol suite, not a representative benchmark. The project has no independent
annotation study. The local Qwen pilot in `RESULTS.md` used the earlier v0.3.0 suite; it is too
small for a general model claim and does not measure the new duplicate-split case.

## Evidence needed before a benchmark claim

1. Use multi-file examples where the defect depends on data grain, prediction time, or split
   semantics documented outside the edited line.
2. Have another reviewer check labels and repairs. Resolve disagreements before scoring.
3. Add simple deterministic baselines and adversarial output tests. Report each failure mode.
4. Run several models on an expanded blind export, record model/runtime details, and publish
   raw predictions with each score. Do not infer model quality from the perfect synthetic
   test fixture or the single local pilot.

Until these gates pass, describe the repository as an offline protocol prototype.
