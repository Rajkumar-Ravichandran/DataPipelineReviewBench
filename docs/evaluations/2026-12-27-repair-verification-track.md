# Repair verification track

## Why this change

The benchmark measured whether a reviewer found a data-pipeline defect. It already ran the
benchmark author's repair to check each positive case. It did not measure whether a reviewer's
own proposed repair passed the executable invariant or caused a clean-control regression.

Cloudflare's open `security-audit-skill` is a current, high-visibility example of a review flow
that separates a reported finding from an independent check. The repository had 90.5k stars when
checked on 2026-12-27. Its documented workflow can reproduce findings in a sandbox and warns that
review findings are leads, not proof. GitHub's ReviewBench also describes a broad real-PR corpus,
multiple finding sources, and an independent review process. These projects establish useful
evaluation patterns. They do not validate this benchmark's cases or this feature's results.

## Implemented scope

`reviewbench verify-patches` accepts complete replacement source files named by case ID and a
separate answer key. It runs each supplied replacement and every clean control in a Docker
container. Positive cases without a replacement are reported as unsubmitted. The output keeps the
challenge and answer-key hashes, patch hashes, and invariant outcomes. It does not save output text
from candidate code. The verifier rejects source changes that alter or remove an original top-level
`assert` statement.

The container has no network, a read-only root filesystem, a non-root user, dropped capabilities,
no-new-privileges, and process, memory, and CPU limits. The image must exist locally, so the check
does not pull an image while it handles candidate code. The report includes the image ID and any
registry digests. If the outer Docker command times out after it starts a container, the tool reads
the container ID file and requests forced cleanup.

## Verification evidence

The automated tests use a mocked Docker CLI. They check the command restrictions, passing repair,
failed repair, clean-control regression, missing patch, timeout, image failure, missing Docker,
outer-timeout container cleanup, symlink rejection, and patch-size limit. They do not prove that
Docker itself isolates a process on every host. A real Docker run is required to verify host
integration.

## Limits

- The invariant checks one small synthetic behavior. It does not prove general correctness,
  preserve all behavior, or establish production safety.
- A successful container run does not prove that a patch was necessary or that it addressed the
  review finding.
- Assertion preservation does not prevent every way to game a visible synthetic fixture. A
  passing result remains a narrow invariant check.
- Docker reduces exposure to candidate code. It is not a perfect host security boundary.
- The track does not replace the finding precision, recall, localization, or clean-control metrics.
- The benchmark remains a synthetic Python protocol suite. This work does not expand its language
  coverage or establish real-repository validity.

## Sources

- [Cloudflare security-audit-skill](https://github.com/cloudflare/security-audit-skill)
- [GitHub ReviewBench](https://github.com/review-bench/ReviewBench)
- [GitHub's ReviewBench design note](https://blog.github.com/ai-and-ml/github-copilot/reviewbench-an-open-benchmark-for-ai-code-review/)
