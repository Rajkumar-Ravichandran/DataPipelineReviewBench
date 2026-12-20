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

## Current distinction

This project evaluates Python data-pipeline snippets. A positive case has an executable
invariant that fails on the defect and passes on a separate repair. The benchmark also has
clean controls, a blind export, source-span scoring, and deterministic local execution. It
does not call a model or make a language-independent claim.

This distinction is plausible, but it is not yet proven to be useful. Version 0.2 has 16
positive cases and eight negative controls. The cases are small and synthetic. They are a
broader protocol suite, not a representative benchmark. The project has no independent
annotation study. One local Qwen pilot is recorded in `RESULTS.md`; it is too small for a
general model claim.

## Evidence needed before a benchmark claim

1. Expand beyond the current suite. Target at least 40 carefully varied cases across all eight
   families, with several clean controls.
2. Use multi-file examples where the defect depends on data grain, prediction time, or split
   semantics documented outside the edited line.
3. Have another reviewer check labels and repairs. Resolve disagreements before scoring.
4. Add simple deterministic baselines and adversarial output tests. Report each failure mode.
5. Run several models on an expanded blind export, record model/runtime details, and publish
   raw predictions with each score. Do not infer model quality from the perfect synthetic
   test fixture or the single local pilot.

Until these gates pass, describe the repository as an offline protocol prototype.
