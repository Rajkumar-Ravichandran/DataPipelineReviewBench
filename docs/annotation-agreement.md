# Independent annotation agreement

Date: 2027-01-01

## Purpose

ReviewBench can score saved findings against its answer key. That does not establish that the
answer key is clear or correct. This workflow lets two people label the same blind challenge
without exposing gold labels to either person, then measures where their labels agree.

The workflow addresses a known evidence gap: this project does not yet have an independent expert
annotation study. Creating templates or calculating agreement does not complete that study. The
reviewers must be independent of the original labels and must have relevant data-pipeline review
experience.

## Procedure

1. Export one blind challenge. Its manifest lists every challenge file by SHA-256.
2. Use `reviewbench prepare-annotations` twice to create two separate, challenge-bound templates.
3. Give each reviewer the same blind challenge and one template. Do not give them the answer key,
   each other's labels, or the original case labels.
4. Each reviewer records one row for every case in `predictions.jsonl`. Set `reviewed` to `true`
   only after checking the case. Use an empty `findings` list when no defect is present. Each
   finding uses an allowed defect family and a one-based, inclusive source-line span.
5. Run `reviewbench compare-annotations` on the challenge and both completed directories.
6. Review the listed disagreements. Keep adjudicated labels in a separate artifact. Do not replace
   the benchmark answer key until the adjudication record explains the decision and a maintainer
   reviews the change.

The annotation metadata stores the challenge hash and a unique template ID. The comparison rejects
the same template used twice, a template bound to a different challenge, and any unreviewed case. It
also rejects missing, duplicate, unknown, malformed, and out-of-range case findings. The comparison
code does not load or accept an answer-key path.

## Report measures

- **Case-presence agreement:** raw agreement on whether each case has one or more findings.
- **Cohen's kappa:** chance-adjusted agreement for the same binary case-presence decision. It is
  `null` when expected agreement is 1, which occurs when both reviewers use only one category.
- **Finding-span overlap:** one-to-one matching of inclusive line ranges that share at least one
  source line. The report gives overlap precision, recall, and F1 across the reviewers' findings.
- **Exact span matches:** matched findings with the same start and end lines.
- **Same-family matches:** matched findings with the same defect-family label.
- **Exact annotation agreement:** cases where both reviewers give the same complete set of defect
  families and spans.
- **Disagreement case IDs:** cases with different finding presence, counts, defect families, or
  source spans. The report does not include code, text, or reviewer identity.

The span F1 is symmetric. Overlap precision and recall depend on which reviewer is reviewer A or B.
A family match is counted only when the line spans overlap. Exact annotation agreement counts a case
only when both reviewers provide the same complete set of defect families and spans.

## Limits

- Agreement measures consistency, not correctness, completeness, or reviewer expertise.
- Kappa is only for the case-presence decision. The report does not calculate multi-label kappa for
  defect families or line spans.
- No uncertainty interval is reported. Treat the output as descriptive for the supplied challenge.
- Reviewers can share the same blind assumptions or miss the same defect. Adjudication still needs
  source evidence and executable invariants where available.
- The report does not score an agreed annotation against the hidden answer key. Run the ordinary
  scoring workflow only after the independent labels and adjudication are saved separately.

## Research fit

The current trend scan shows demand for agent evaluation and independent verification. NVIDIA's
[SkillEvaluator](https://github.com/NVIDIA/SkillEvaluator) separates static checks, harness
compatibility, security checks, and live agent impact. Cloudflare's
[security-audit skill](https://github.com/cloudflare/security-audit-skill) records independently
checked findings and separates confirmed results from unresolved leads. ReviewBench applies the
independence principle to benchmark-label review. It does not copy their scanners, agent workflows,
or CI setup. It runs locally and does not add GitHub Actions.
