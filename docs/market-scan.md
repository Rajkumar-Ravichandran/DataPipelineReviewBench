# Market scan and scope check

Checked on 2026-12-22. This note records the adjacent projects that affect the benchmark
design. Star counts change. They are not evidence of product quality.

## Related projects

| Project | Published focus | Design implication |
| --- | --- | --- |
| [Agentic Awesome Skills](https://github.com/sickn33/agentic-awesome-skills) | A cross-agent catalog with 3,899+ skills, local discovery, agent selection, stack validation, and plan preview | Catalog size and structural validity do not show task benefit. Compare a skill-assisted prompt with its baseline across paired seeds and report limits. The catalog also includes third-party skills with separate terms. |
| [NVIDIA SkillEvaluator](https://github.com/NVIDIA/SkillEvaluator) | Static skill checks, harness compatibility, security checks, and live agent evaluation | Keep skill-file quality separate from measured task lift. ReviewBench scores saved task outcomes and does not claim general skill safety or harness compatibility. |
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

On 2026-12-22, GitHub Trending listed Agentic Awesome Skills first for the day and displayed
753 stars gained. A third-party daily snapshot reported this figure from GitHub's own display.
Its README describes a 3,899+ skill catalog and a local selection workflow. The project states
that structural validation does not certify semantic fit or safety. This benchmark therefore
tests measured task outcomes. Its repeated-prompt comparison pairs matching generation seeds
and reports seed-level intervals, while `compare-runs` retains case-sampling intervals. Five
paired runs are required before the comparison emits intervals. This evaluation does not prove
that one skill catalog or prompt generalizes to other models or repositories.

Sources checked on 2026-12-22 include the [daily GitHub Trending digest](https://luongnv.com/news/trending/index.html),
the [Agentic Awesome Skills README](https://github.com/sickn33/agentic-awesome-skills#readme), and
[NVIDIA SkillEvaluator](https://github.com/NVIDIA/SkillEvaluator). GitHub's API returned 5,101
stars for SkillEvaluator on this check. The count is a moving visibility signal, not evidence of
evaluation quality.

## Current distinction

This project evaluates Python data-pipeline snippets. A positive case has an executable
invariant that fails on the defect and passes on a separate repair. The benchmark also has
clean controls, a blind export, source-span scoring, and deterministic local execution. Three
cases now need a separate context file for a table contract, lineage requirement, or feature
availability rule. This is a
small protocol probe, not evidence of broad repository-level review ability. It does not call a
model or make a language-independent claim.

This distinction is plausible, but it is not yet proven to be useful. Version 0.5.0 has 31
positive cases and 20 negative controls. The new point-in-time case adds one defect family to the
context-based tests. The cases are small and synthetic. They are a broader protocol suite, not a
representative benchmark. The project has no independent annotation study. The local Qwen pilot
in `RESULTS.md` used an earlier suite and does not measure the three context cases.

## Evidence needed before a benchmark claim

1. Expand multi-file cases across more defect families and add an independent review of the
   context, gold spans, invariants, and repairs. The new case does not satisfy this review gate.
2. Have another reviewer check labels and repairs. Resolve disagreements before scoring.
3. Add simple deterministic baselines and adversarial output tests. Report each failure mode.
4. Run several models on an expanded blind export, record model/runtime details, and publish
   raw predictions with each score. Do not infer model quality from the perfect synthetic
   test fixture or the single local pilot.

Until these gates pass, describe the repository as an offline protocol prototype.
