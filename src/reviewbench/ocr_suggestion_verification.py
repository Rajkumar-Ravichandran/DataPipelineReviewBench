"""Verify Open Code Review code suggestions against executable case invariants."""

from __future__ import annotations

import tempfile
from collections import Counter, defaultdict
from itertools import pairwise
from pathlib import Path
from typing import Any

from reviewbench.core import ReviewBenchError, _read_json, _validate_challenge
from reviewbench.open_code_review import _line_span, _read_result, _safe_review_path
from reviewbench.patch_verification import verify_patches


def _assemble_suggestions(
    challenge: Path, result: dict[str, Any]
) -> tuple[dict[str, bytes], list[dict[str, Any]], dict[str, int]]:
    manifest = _read_json(challenge / "challenge.json")
    cases = _validate_challenge(challenge, manifest)
    source_to_case: dict[str, dict[str, Any]] = {}
    for case in cases:
        if case["source"] in source_to_case:
            raise ReviewBenchError("challenge source path belongs to more than one case")
        source_to_case[case["source"]] = case
    edits_by_case: dict[str, list[dict[str, Any]]] = defaultdict(list)
    case_comment_counts: Counter[str] = Counter()
    comment_statuses: Counter[str] = Counter()
    context_paths = {
        path for case in cases for path in case.get("context_files", [])
    }
    context_count = out_of_scope_count = source_count = 0

    for comment in result["comments"]:
        if not isinstance(comment, dict):
            raise ReviewBenchError("Open Code Review comment must be an object")
        path = _safe_review_path(comment.get("path"))
        case = source_to_case.get(path)
        if case is None:
            if path in context_paths:
                context_count += 1
            else:
                out_of_scope_count += 1
            continue

        source_count += 1
        case_id = case["case_id"]
        case_comment_counts[case_id] += 1
        start, end = _line_span(comment)
        if start is None or end is None:
            comment_statuses["unlocalized"] += 1
            continue

        source_path = challenge / path
        source = source_path.read_text(encoding="utf-8")
        source_lines = source.splitlines(keepends=True)
        if end > len(source_lines):
            comment_statuses["out_of_range"] += 1
            continue

        existing = comment.get("existing_code")
        suggestion = comment.get("suggestion_code")
        if not isinstance(existing, str) or not existing or not isinstance(suggestion, str):
            comment_statuses["missing_code_pair"] += 1
            continue
        if "\r" in existing or "\r" in suggestion:
            comment_statuses["invalid_line_endings"] += 1
            continue

        selected = "".join(source_lines[start - 1 : end])
        comparable = selected[:-1] if selected.endswith("\n") and not existing.endswith("\n") else selected
        if comparable != existing:
            comment_statuses["source_mismatch"] += 1
            continue

        replacement = suggestion
        if selected.endswith("\n") and replacement and not replacement.endswith("\n"):
            replacement += "\n"
        edits_by_case[case_id].append({
            "start_line": start,
            "end_line": end,
            "replacement": replacement,
        })

    candidates: dict[str, bytes] = {}
    case_rows: list[dict[str, Any]] = []
    case_by_id = {case["case_id"]: case for case in cases}
    for case_id, comments in sorted(case_comment_counts.items()):
        edits = sorted(edits_by_case.get(case_id, []), key=lambda edit: (edit["start_line"], edit["end_line"]))
        overlap = any(
            right["start_line"] <= left["end_line"]
            for left, right in pairwise(edits)
        )
        if overlap:
            comment_statuses["overlapping_suggestions"] += len(edits)
            ready_count = 0
            assembly_status = "overlapping_suggestions"
        elif not edits:
            ready_count = 0
            assembly_status = "no_applicable_suggestion"
        else:
            source = (challenge / case_by_id[case_id]["source"]).read_text(encoding="utf-8")
            source_lines = source.splitlines(keepends=True)
            for edit in reversed(edits):
                replacement_lines = edit["replacement"].splitlines(keepends=True)
                source_lines[edit["start_line"] - 1 : edit["end_line"]] = replacement_lines
            candidate = "".join(source_lines).encode("utf-8")
            candidates[case_id] = candidate
            ready_count = len(edits)
            comment_statuses["candidate_ready"] += ready_count
            assembly_status = "candidate_ready"

        case_rows.append({
            "case_id": case_id,
            "source_path": case_by_id[case_id]["source"],
            "comment_count": comments,
            "candidate_suggestion_count": ready_count,
            "assembly_status": assembly_status,
        })

    counts = {
        "review_comment_count": len(result["comments"]),
        "source_comment_count": source_count,
        "context_comment_count": context_count,
        "out_of_scope_comment_count": out_of_scope_count,
        "suggestion_status_counts": dict(sorted(comment_statuses.items())),
    }
    return candidates, case_rows, counts


def verify_open_code_review_suggestions(
    challenge_dir: str | Path,
    result_path: str | Path,
    *,
    answer_key_path: str | Path | None = None,
    image: str = "python:3.15-slim",
    timeout: float = 5.0,
) -> dict[str, Any]:
    """Apply exact line-matched suggestions, then test them in the patch sandbox."""
    challenge = Path(challenge_dir).resolve(strict=True)
    result = _read_result(Path(result_path))
    candidates, assembly_rows, counts = _assemble_suggestions(challenge, result)
    answer_key = (
        Path(answer_key_path)
        if answer_key_path is not None
        else Path(__file__).resolve().parents[2] / "answers" / "gold.jsonl"
    )

    with tempfile.TemporaryDirectory(prefix="reviewbench-ocr-suggestions-") as temporary:
        patch_dir = Path(temporary) / "patches"
        patch_dir.mkdir(mode=0o755)
        for case_id, candidate in candidates.items():
            patch_path = patch_dir / f"{case_id}.py"
            patch_path.write_bytes(candidate)
            patch_path.chmod(0o644)
        verification = verify_patches(
            challenge,
            patch_dir,
            answer_key_path=answer_key,
            image=image,
            timeout=timeout,
        )

    verification_by_id = {
        row["case_id"]: row for row in verification["results"]
    }
    for row in assembly_rows:
        verified = verification_by_id[row["case_id"]]
        row["verification_status"] = verified["status"]
        row["patch_sha256"] = verified["patch_sha256"]
        row["invariant_preserved"] = verified.get("invariant_preserved")
        row["container_exit_code"] = verified.get("container_exit_code")
        row["static_quality"] = verified.get("static_quality")

    return {
        "format": "data-pipeline-reviewbench-open-code-review-suggestion-verification",
        **counts,
        "candidate_case_count": len(candidates),
        "verification": verification,
        "case_results": assembly_rows,
    }
