# Market scan and scope check

## Current benchmark state, checked 2027-01-01

The current public release is v0.14.0. It has 76 synthetic cases: 43 positive cases and 33 clean
controls across twelve defect families. Fifteen cases include separate context files. The current
release has one saved local run each for Qwen 3.5 4B and Marlin 4B. Both runs missed the new
temporal-aggregation defect in DPB-075 and reported a finding on the clean control DPB-076. Both
also reported findings on all 33 clean controls. These are single runs on author-written cases.
They show a high false-alert rate in this experiment. They do not support unattended review or
claims about production performance. See the [v0.14.0 results](../RESULTS.md#version-0140-matched-local-model-run).

The weekly AI repository snapshot for Dec. 25, 2026 through Jan. 1, 2027 lists [Agent-Reach](https://github.com/Panniantong/Agent-Reach)
at 8,409 gained stars, [ECC](https://github.com/affaan-m/ECC) at 4,462,
[Graphify](https://github.com/Graphify-Labs/graphify) at 2,946, and [Jane Street's agent skills](https://github.com/janestreet/agent_skills)
at 1,916. These are third-party tracker counts and discovery signals. The projects focus on agent
access to web sources, coding-agent workflows, AST-based code graphs, and reusable skills. Their
growth does not establish benchmark validity. ReviewBench already has broad agent-result import
support; a new adapter or skill pack would not address its main evidence gap. The current priority
is a deterministic, auditable reviewer baseline and independent review of the case labels,
invariants, and clean controls. [Weekly snapshot](https://meetnewai.com/github-ai).

## Earlier market scan

Checked through 2026-12-28. This note records the adjacent projects that affect the benchmark
design. Star counts change. They are not evidence of product quality.

## Agent-evaluation platform growth, checked 2026-12-28

The [Dec. 27 GitHub Trending archive](https://github.com/jastfan/github-trending/blob/main/archives/2026-12/2026-12-27.md)
listed [future-agi/future-agi](https://github.com/future-agi/future-agi) at 6,988 stars, with
674 gained that day. Its [current repository description](https://github.com/future-agi/future-agi)
positions it as a platform for evaluating, observing, and improving LLM and agent applications.
This growth supports interest in agent evaluation. It does not show that a specific metric or
product is effective.

## Evaluation tooling growth, checked 2026-12-28

The [Dec. 28 weekly trend board](https://githubtrending.today/weekly/) reports
[mlflow/mlflow](https://github.com/mlflow/mlflow) gained 1,320 stars in the prior week. Its
repository describes evaluation, tracing, and monitoring for agents, LLMs, and ML models. Star
growth is a discovery signal, not evidence that a metric is valid. TraceBench already supports
MLflow trace and evaluation data, so this work improves the user's benchmark instead of adding a
duplicate adapter. ReviewBench now preserves confidence outcomes by predicted defect family and
compares family Brier scores with case-clustered, paired bootstrap intervals. It reports pointwise
and Bonferroni-adjusted intervals only when the valid draw count supports them.

ReviewBench already compares prompt variants across paired model seeds. Version 0.11.0 also
groups those paired outcomes by lifecycle stage. It verifies stage, case-kind, and gold-count
labels against the answer key saved with each run. It reports pointwise seed intervals as
unadjusted exploratory results. This adds diagnostic depth to the fixed synthetic suite; it does
not reproduce a full tracing or evaluation platform.

## Hybrid code-review growth, checked 2026-12-28

The [Dec. 28 GitHub trend archive](https://ageshio.dev/archive/2026-12-28/) lists
[alibaba/open-code-review](https://github.com/alibaba/open-code-review) with 2,532 new stars that
day. Its repository describes a hybrid design with deterministic checks, an LLM agent, and
line-level comments. ReviewBench already imports its JSON result and scores source-span overlap.
That format does not provide per-finding confidence. This change therefore adds Brier score,
calibration error, and risk-coverage results by predicted defect family for compatible review
outputs that do include confidence. It does not infer confidence for Open Code Review or score a
finding's semantic explanation.

## Repository-grounded MLOps evaluation, checked 2026-12-27

[MLOps-Bench](https://arxiv.org/abs/2610.23506) evaluates repository-native lifecycle changes
across 31 repositories and seven task groups. It reports executable fail-to-pass and pass-to-pass
tests, oracle patches, and provenance for each task. Its abstract reports a 31.2% task solve rate
for the best evaluated system, which shows why plausible diffs need behavioral checks.

ReviewBench has a narrower scope. Its cases are synthetic Python snippets with executable
invariants and clean controls. Version 0.12.0 adds focused training-serving consistency cases for
feature order, fitted transforms, and missing-value handling. This does not make the cases
repository-native or add live-monitoring coverage. A future expansion should add repository-level
tasks only when the source snapshot, license, oracle, and pass-to-pass behavior can be audited.

[TML-Bench](https://arxiv.org/abs/2603.05764) also reports results across repeated runs and time
budgets. ReviewBench reports lifecycle grouping in both single-run and paired-seed comparisons.
Do not treat stage-level results from this small suite as population estimates.

## Related projects

| Project | Published focus | Design implication |
| --- | --- | --- |
| [Agentic Awesome Skills](https://github.com/sickn33/agentic-awesome-skills) | A cross-agent catalog with 3,899+ skills, local discovery, agent selection, stack validation, and plan preview | Catalog size and structural validity do not show task benefit. Compare a skill-assisted prompt with its baseline across paired seeds and report limits. The catalog also includes third-party skills with separate terms. |
| [NVIDIA SkillEvaluator](https://github.com/NVIDIA/SkillEvaluator) | Static skill checks, harness compatibility, security checks, and live agent evaluation | Keep skill-file quality separate from measured task lift. ReviewBench scores saved task outcomes and does not claim general skill safety or harness compatibility. |
| [NVIDIA Auto Ontology](https://github.com/NVIDIA/auto-ontology) | Drafts and serves a semantic layer from data schemas and metadata, with reviewed business terms and metric definitions | Review code against an explicit metric contract. Keep the case executable and require a separate clean control so the scorer tests both contract use and false alarms. |
| [Alibaba Open Code Review](https://github.com/alibaba/open-code-review) | Hybrid deterministic and agent review, with line-level findings and multi-language rules | Do not build another general code-review agent. Measure a narrow failure domain. |
| [Cloudflare Security Audit Skill](https://github.com/cloudflare/security-audit-skill) | Multi-phase security audit with independently checked findings | Reproduction and independent checks matter more than a long list of model-written comments. |
| [LLM-SRE-Bench](https://github.com/PhyByte/LLM-SRE-Bench) | Includes 52 seeded code-review cases in each of four languages | ReviewBench remains a smaller, single-language benchmark for executable data-pipeline defects. It does not claim broad code-review coverage. |
| [AACR-Bench](https://github.com/alibaba/aacr-bench) | Expert-reviewed repository-level review data across ten languages | Repository context and reviewed labels are an established direction. |
| [leakage-detection-bench](https://github.com/initiative1972/leakage-detection-bench) | Thirty-six ML task specifications with leakage detection, type, and localization scoring | Leakage reasoning is already covered at the task-specification level. A code benchmark must use executable pipeline behavior to add value. |
| [Context Mode](https://github.com/mksglu/context-mode) | Local tool-output reduction with a [66-scenario benchmark](https://github.com/mksglu/context-mode/blob/main/bench/README.md) and repeated-run summaries | Measure answer and evidence quality with context savings. Do not use byte reduction alone as a quality score. |
| [AgenticDataBench](https://github.com/AgenticDataBench/AgenticDataBench) | Broad data-science agent tasks and skills | Workflow breadth is useful, but it does not replace executable checks for specific pipeline defects. |
| [Google Research Harness²](https://github.com/google-research/harness2) | Recursive harness refinement through benchmark-task evidence | ReviewBench evaluated and rejected a three-pass inference adaptation. A closer fit would optimize prompts or harnesses across tasks with held-out cases. |
| [NVIDIA garak](https://github.com/NVIDIA/garak) | Model probes, detectors, generators, and harnesses, including prompt-injection and data-leakage probes | ReviewBench uses paired source and context injection cases, then reports results by risk tag. |

The Dec 26 GitHub trend roundup listed Alibaba Open Code Review among the rising repositories.
Its JSON result includes reported token usage and elapsed time. ReviewBench now retains these
values as reported metadata and does not infer API prices. The same scan found Harness² as a
fast-growing research project. An initial three-pass inference adaptation was evaluated and
rejected because it lowered F1 and recall on the local model. The upstream Harness² method
refines agent harnesses across tasks. It is not a three-pass inference recipe. See the
[fit check](evaluations/2026-12-27-harness2-fit-check.md) for measured results and limits.

Sources checked on 2026-12-26 include the [GitHub trend roundup](https://tcdock.com/en/trending),
[Alibaba Open Code Review](https://github.com/alibaba/open-code-review), its
[CLI output reference](https://github.com/alibaba/open-code-review/blob/main/pages/src/content/docs/en/cli-reference.md#output),
and the [Harness² repository](https://github.com/google-research/harness2). Star and trend
counts change and do not establish quality.

The [weekly trending snapshot updated on 2026-12-27](https://github.com/YunhaoDou/github-weekly-trending)
listed Harness² at +3,219 stars and NVIDIA garak at +2,811 for the week. garak separates
probes, detectors, generators, and harnesses. Its probe groups include prompt injection and
data leakage. ReviewBench now has eight tagged synthetic cases for hostile instructions in
source and context files, plus eight matched cases without attack text. The scorer reports
precision, recall, F1, positive span recall, and clean-control alert rate by tag. This is a
targeted probe set, not broad prompt-injection coverage.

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

## Open Code Review result support, checked 2026-12-27

A third-party daily tracker ranked [Alibaba Open Code Review](https://github.com/alibaba/open-code-review)
second in its 2026-12-26 GitHub trending list and reported 469 stars gained that day. Star counts
are a visibility signal, not proof of review quality. Open Code Review documents deterministic
file selection, agent review, and JSON output with comment paths and source-line ranges. Its
documented output does not include finding confidence. See the
[CLI output contract](https://github.com/alibaba/open-code-review/blob/main/pages/src/content/docs/en/cli-reference.md#output)
and the [daily trend snapshot](https://tcdock.com/en/trending).

ReviewBench now accepts saved Open Code Review JSON. It scores line-span overlap on synthetic
data-pipeline cases. The adapter records status, coverage, resource counts, and the optional
number of failed `code_comment` tool calls. File coverage can be complete while comment delivery
still has failures. The count does not prove that a later call recovered every finding. For
metadata observability, it counts the documented category and severity labels and reports missing,
empty, invalid-type, and unrecognized values. These counts describe availability and schema drift.
They do not score label correctness. The adapter does not run the review tool, score suggestions,
or call a model. It drops comment text, source excerpts, reasoning, and individual tool-failure
details. Comments on context files and out-of-scope paths remain visible as counts and do not
affect the source-span score. This makes the tool testable without OCR credentials or a hosted
service. The feature does not reproduce Open Code Review's implementation.

The new family-correct case recall closes a scoring gap for line-level review outputs. Span recall
answers whether a report overlaps a defect. Family-correct recall answers whether at least one
overlapping report also names the correct defect family. The distinction is available in
single-run, paired-run, and repeated-seed reports. It does not change item-level precision, recall,
or F1.

The current CLI output contract also reports aggregate total, input, output, and cached token
counts, plus elapsed time. ReviewBench preserves those run-level values beside its span scores.
This makes a basic quality-and-resource comparison possible from saved output. Missing values
remain null, and ReviewBench does not estimate provider cost. Token totals can use different
accounting rules across providers. The adapter reports category and severity metadata coverage,
but it does not score label correctness or measure model-call variance. See the
[current CLI output contract](https://github.com/alibaba/open-code-review/blob/main/pages/src/content/docs/en/cli-reference.md#output).

## Manifest coverage fields, checked 2026-12-29

The current [Open Code Review CLI reference](https://github.com/alibaba/open-code-review/blob/main/pages/src/content/docs/en/cli-reference.md#json)
lists six manifest coverage groups: `selected`, `completed`, `reused`, `failed`, `excluded`, and
`waived`. ReviewBench now preserves a count for each group and does not copy file paths into its
score report. These counts describe the tool's manifest. They do not prove that every expected
challenge file was selected or fully reviewed. Older or skipped results can omit these fields, so
the report keeps each missing count as unknown.

Sources checked on 2026-12-22 include the [daily GitHub Trending digest](https://luongnv.com/news/trending/index.html),
the [Agentic Awesome Skills README](https://github.com/sickn33/agentic-awesome-skills#readme), and
[NVIDIA SkillEvaluator](https://github.com/NVIDIA/SkillEvaluator). GitHub's API returned 5,101
stars for SkillEvaluator on this check. The count is a moving visibility signal, not evidence of
evaluation quality.

On 2026-12-22, GitHub's API returned 20,799 stars for [NVIDIA Auto Ontology](https://github.com/NVIDIA/auto-ontology),
and its repository metadata showed a push on the same date. Its published design grounds business
terms and measures in source data. This benchmark adapts the useful review question to a
dependency-free case format. It does not call Auto Ontology or copy its implementation.

## Trend check, 2027-01-01

The [January 1 GitHub trend board](https://trend.ondo.sh/github/r/en.html) placed
[NVIDIA SkillEvaluator](https://github.com/NVIDIA/SkillEvaluator) in its weekly agent-skill
ranking. Its current README separates skill validation, harness compatibility, security scans, and
live task-impact evaluation. It also states that static checks do not prove publication readiness
or task benefit. The trend board reported 473 new stars in seven days. This is an attention signal,
not evidence that the project or its methods are correct.

[Cloudflare's security-audit skill](https://github.com/cloudflare/security-audit-skill) describes a
separate reviewer that checks each finding and distinguishes confirmed results from leads that need
more validation. ReviewBench already has executable case invariants, repair checks, and model-score
comparisons. The missing high-value evidence is independent review of the benchmark's own labels.
The new `prepare-annotations` and `compare-annotations` commands create challenge-bound reviewer
templates and report case-presence kappa, line-span overlap, exact spans, defect-family agreement,
and cases to adjudicate. The report does not read the answer key. It does not claim that agreement
proves correctness. It adds no model service, scanner, hosted data path, or GitHub Actions.

This workflow prepares a study; it does not provide the study results. Two qualified, independent
reviewers and a documented adjudication pass are still required before the benchmark can claim
independent expert validation. See [annotation agreement](annotation-agreement.md) for the
procedure and metric limits.

## Historical distinction, checked 2026-12-28

Version 0.12.0 evaluates Python data-pipeline snippets. The validated catalog has 41 positive
cases and 31 clean controls across twelve defect families. Each positive case has an executable
invariant that fails on the defect and passes on a separate repair. Thirteen cases include a
separate context file. Eight prompt-injection cases have eight matched cases without attack text.
The project has blind export, source-span scoring, paired comparisons, repeated-seed analysis,
and deterministic local execution.

The saved model runs use only `qwen3.5:4b`. Repeated runs test seed and prompt variation for
that model. They do not establish performance across model families. The cases remain small,
synthetic, and author-selected. There is no independent expert annotation study, and the saved
model results do not evaluate the current version 0.12.0 catalog. This is a protocol benchmark;
it does not establish repository-level review ability or production performance.

## Evidence still needed before a broad benchmark claim

1. Obtain independent expert review of task context, gold spans, invariants, and repairs.
2. Repeat runs across multiple model families and seeds. The v0.14.0 results contain one run per
   family, so they do not measure run-to-run variation.
3. Add a deterministic reviewer baseline and report its results beside model runs.
4. Improve or replace clean controls only after an independent reviewer confirms a labeling or
   task-design problem. Do not weaken controls because a model reports a false finding.
5. Add audited repository-level tasks before making claims about repository-level review quality.

The current saved pilot results do not show that the attack text caused errors or that a model is
robust to prompt injection. Keep these limits in project descriptions until the evidence above
exists.
