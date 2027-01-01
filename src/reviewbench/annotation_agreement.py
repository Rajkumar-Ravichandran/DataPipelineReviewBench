"""Compare blinded human annotations without reading the answer key."""

from __future__ import annotations

import json
import shutil
import uuid
from collections import Counter
from pathlib import Path
from typing import Any

from reviewbench.core import (
    ReviewBenchError,
    _case_source,
    _json_bytes,
    _maximum_span_matching,
    _read_json,
    _read_jsonl,
    _sha256,
    _validate_challenge,
    _validate_finding,
)

ANNOTATION_FORMAT = "data-pipeline-reviewbench-annotation"
ANNOTATION_VERSION = 1


def create_annotation_template(
    challenge_dir: str | Path, output_dir: str | Path
) -> dict[str, Any]:
    """Create a complete reviewer template bound to one blind challenge."""
    challenge = Path(challenge_dir).resolve(strict=True)
    manifest = _read_json(challenge / "challenge.json")
    cases = _validate_challenge(challenge, manifest)
    if not cases:
        raise ReviewBenchError("annotation review needs a non-empty challenge")
    output = Path(output_dir).expanduser().absolute()
    if output.exists() or output.is_symlink():
        raise ReviewBenchError(f"annotation output already exists: {output}")
    if output.resolve().is_relative_to(challenge):
        raise ReviewBenchError("annotation output cannot be inside the challenge")
    challenge_hash = _sha256(_json_bytes(manifest))
    created = False
    try:
        output.mkdir(parents=True)
        created = True
        (output / "annotation.json").write_text(
            json.dumps(
                {
                    "format": ANNOTATION_FORMAT,
                    "version": ANNOTATION_VERSION,
                    "annotation_id": uuid.uuid4().hex,
                    "challenge_sha256": challenge_hash,
                },
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
        (output / "predictions.jsonl").write_text(
            "".join(
                json.dumps(
                    {"case_id": case["case_id"], "findings": [], "reviewed": False},
                    sort_keys=True,
                )
                + "\n"
                for case in cases
            ),
            encoding="utf-8",
        )
    except Exception:
        if created:
            shutil.rmtree(output, ignore_errors=True)
        raise
    return {
        "path": str(output),
        "case_count": len(cases),
        "challenge_sha256": challenge_hash,
        "answer_key_included": False,
    }


def _load_annotation_directory(
    path: str | Path,
    expected_challenge_hash: str,
    case_ids: set[str],
    source_line_counts: dict[str, int],
    reviewer: str,
) -> tuple[str, dict[str, list[dict[str, Any]]]]:
    directory = Path(path).resolve(strict=True)
    metadata = _read_json(directory / "annotation.json")
    if (
        set(metadata) != {"format", "version", "annotation_id", "challenge_sha256"}
        or metadata.get("format") != ANNOTATION_FORMAT
        or type(metadata.get("version")) is not int
        or metadata.get("version") != ANNOTATION_VERSION
        or not isinstance(metadata.get("annotation_id"), str)
        or len(metadata["annotation_id"]) != 32
        or any(char not in "0123456789abcdef" for char in metadata["annotation_id"])
        or metadata.get("challenge_sha256") != expected_challenge_hash
    ):
        raise ReviewBenchError(
            f"{reviewer} annotation metadata does not match the challenge"
        )
    return metadata["annotation_id"], _load_annotations(
        directory / "predictions.jsonl", case_ids, source_line_counts, reviewer
    )


def _load_annotations(
    path: str | Path,
    case_ids: set[str],
    source_line_counts: dict[str, int],
    reviewer: str,
) -> dict[str, list[dict[str, Any]]]:
    rows = _read_jsonl(Path(path))
    annotations: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        case_id = row.get("case_id")
        findings = row.get("findings")
        if (
            set(row) != {"case_id", "findings", "reviewed"}
            or not isinstance(case_id, str)
            or case_id not in case_ids
            or case_id in annotations
            or not isinstance(findings, list)
            or row.get("reviewed") is not True
        ):
            raise ReviewBenchError(
                f"{reviewer} annotations have an invalid case record"
            )
        clean_findings = []
        seen_findings = set()
        for finding in findings:
            if not isinstance(finding, dict) or set(finding) != {
                "defect",
                "start_line",
                "end_line",
            }:
                raise ReviewBenchError(
                    f"{reviewer} annotation for {case_id}: finding fields are invalid"
                )
            error = _validate_finding(
                finding,
                case_id,
                source_line_counts[case_id],
                allow_missing_summary=True,
            )
            if error:
                raise ReviewBenchError(f"{reviewer} annotation for {case_id}: {error}")
            signature = (
                finding["defect"],
                finding["start_line"],
                finding["end_line"],
            )
            if signature in seen_findings:
                raise ReviewBenchError(
                    f"{reviewer} annotation for {case_id}: duplicate finding"
                )
            seen_findings.add(signature)
            clean_findings.append(
                {
                    "defect": finding["defect"],
                    "start_line": finding["start_line"],
                    "end_line": finding["end_line"],
                }
            )
        annotations[case_id] = clean_findings
    if set(annotations) != case_ids:
        missing = sorted(case_ids - set(annotations))
        raise ReviewBenchError(f"{reviewer} annotations do not cover case {missing[0]}")
    return annotations


def _cohen_kappa(both: int, a_only: int, b_only: int, neither: int) -> float | None:
    total = both + a_only + b_only + neither
    if total == 0:
        return None
    observed = (both + neither) / total
    a_positive = both + a_only
    b_positive = both + b_only
    a_negative = b_only + neither
    b_negative = a_only + neither
    expected = (a_positive * b_positive + a_negative * b_negative) / (total * total)
    if expected == 1:
        return None
    return (observed - expected) / (1 - expected)


def compare_annotations(
    challenge_dir: str | Path,
    reviewer_a_path: str | Path,
    reviewer_b_path: str | Path,
) -> dict[str, Any]:
    """Measure two reviewers' agreement on the same complete blind challenge."""
    challenge = Path(challenge_dir).resolve(strict=True)
    manifest = _read_json(challenge / "challenge.json")
    cases = _validate_challenge(challenge, manifest)
    if not cases:
        raise ReviewBenchError("annotation comparison needs a non-empty challenge")
    challenge_hash = _sha256(_json_bytes(manifest))
    case_ids = {case["case_id"] for case in cases}
    source_lines = {
        case["case_id"]: len(
            _case_source(challenge, case)[1].decode("utf-8").splitlines()
        )
        for case in cases
    }
    annotation_id_a, reviewer_a = _load_annotation_directory(
        reviewer_a_path, challenge_hash, case_ids, source_lines, "reviewer A"
    )
    annotation_id_b, reviewer_b = _load_annotation_directory(
        reviewer_b_path, challenge_hash, case_ids, source_lines, "reviewer B"
    )
    if annotation_id_a == annotation_id_b:
        raise ReviewBenchError("reviewers must use separate annotation templates")

    both = a_only = b_only = neither = 0
    span_matches = exact_span_matches = family_matches = 0
    a_finding_count = b_finding_count = 0
    disagreements = []
    exact_annotation_cases = 0
    for case in cases:
        case_id = case["case_id"]
        findings_a = reviewer_a[case_id]
        findings_b = reviewer_b[case_id]
        a_present = bool(findings_a)
        b_present = bool(findings_b)
        if a_present and b_present:
            both += 1
        elif a_present:
            a_only += 1
        elif b_present:
            b_only += 1
        else:
            neither += 1

        matches = _maximum_span_matching(
            findings_a, findings_b, require_same_defect=False
        )
        span_matches += len(matches)
        exact_span_matches += sum(
            (
                Counter(
                    (finding["start_line"], finding["end_line"])
                    for finding in findings_a
                )
                & Counter(
                    (finding["start_line"], finding["end_line"])
                    for finding in findings_b
                )
            ).values()
        )
        family_matches += len(
            _maximum_span_matching(findings_a, findings_b, require_same_defect=True)
        )
        a_finding_count += len(findings_a)
        b_finding_count += len(findings_b)
        exact_case = sorted(
            (row["defect"], row["start_line"], row["end_line"]) for row in findings_a
        ) == sorted(
            (row["defect"], row["start_line"], row["end_line"]) for row in findings_b
        )
        exact_annotation_cases += exact_case
        if not exact_case:
            if len(findings_a) != len(findings_b):
                reason = "finding_count"
            elif Counter(row["defect"] for row in findings_a) != Counter(
                row["defect"] for row in findings_b
            ):
                reason = "defect_family"
            elif Counter(
                (row["start_line"], row["end_line"]) for row in findings_a
            ) != Counter((row["start_line"], row["end_line"]) for row in findings_b):
                reason = "source_span"
            else:
                reason = "family_span_assignment"
            disagreements.append({"case_id": case_id, "reason": reason})

    pair_precision = span_matches / a_finding_count if a_finding_count else None
    pair_recall = span_matches / b_finding_count if b_finding_count else None
    pair_f1 = (
        2 * span_matches / (a_finding_count + b_finding_count)
        if a_finding_count + b_finding_count
        else None
    )
    return {
        "format": "data-pipeline-reviewbench-annotation-agreement",
        "format_version": 1,
        "protocol_version": manifest["protocol_version"],
        "challenge_sha256": challenge_hash,
        "case_count": len(cases),
        "case_presence": {
            "reviewer_a_only": a_only,
            "reviewer_b_only": b_only,
            "both_with_findings": both,
            "both_without_findings": neither,
            "agreement_rate": (both + neither) / len(cases) if cases else None,
            "cohen_kappa": _cohen_kappa(both, a_only, b_only, neither),
        },
        "exact_annotation_agreement": {
            "matching_cases": exact_annotation_cases,
            "rate": exact_annotation_cases / len(cases) if cases else None,
        },
        "finding_spans": {
            "reviewer_a_findings": a_finding_count,
            "reviewer_b_findings": b_finding_count,
            "overlapping_span_matches": span_matches,
            "exact_span_matches": exact_span_matches,
            "same_family_matches": family_matches,
            "overlap_precision": pair_precision,
            "overlap_recall": pair_recall,
            "overlap_f1": pair_f1,
            "same_family_rate_among_overlaps": (
                family_matches / span_matches if span_matches else None
            ),
            "exact_span_rate_among_overlaps": (
                exact_span_matches / span_matches if span_matches else None
            ),
        },
        "disagreements": disagreements,
        "limits": [
            "Agreement does not show that either reviewer is correct.",
            "Cohen's kappa is calculated only for case-level finding presence.",
            "Finding spans match when their inclusive source-line ranges overlap.",
            "No answer key is read or needed by this command.",
        ],
    }
