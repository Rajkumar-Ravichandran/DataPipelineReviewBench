"""Score Open Code Review JSON findings against the blind span benchmark."""

from __future__ import annotations

import json
from pathlib import Path, PurePosixPath
from typing import Any

from .core import (
    ReviewBenchError,
    _load_answer_key,
    _maximum_span_matching,
    _read_json,
    _validate_challenge,
    _validate_finding,
)

MAX_RESULT_BYTES = 10 * 1024 * 1024
OCR_CATEGORIES = (
    "bug",
    "security",
    "performance",
    "maintainability",
    "test",
    "style",
    "documentation",
    "other",
)
OCR_SEVERITIES = ("critical", "high", "medium", "low")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ReviewBenchError(f"Open Code Review JSON has duplicate key: {key}")
        result[key] = value
    return result


def _read_result(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_RESULT_BYTES + 1)
        if len(raw) > MAX_RESULT_BYTES:
            raise ReviewBenchError(f"Open Code Review result exceeds {MAX_RESULT_BYTES} bytes")
        result = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
    except ReviewBenchError:
        raise
    except (OSError, UnicodeError, ValueError, RecursionError) as exc:
        raise ReviewBenchError(f"cannot read Open Code Review result: {path}") from exc
    if not isinstance(result, dict):
        raise ReviewBenchError("Open Code Review result must be a JSON object")
    status = result.get("status")
    review_status = result.get("review_status")
    comments = result.get("comments")
    if not isinstance(status, str) or not status.strip():
        raise ReviewBenchError("Open Code Review result status must be a non-empty string")
    if review_status is not None and (
        not isinstance(review_status, str) or not review_status.strip()
    ):
        raise ReviewBenchError("Open Code Review review_status must be a non-empty string")
    if not isinstance(comments, list):
        raise ReviewBenchError("Open Code Review result comments must be an array")
    if "warnings" in result and not isinstance(result["warnings"], list):
        raise ReviewBenchError("Open Code Review result warnings must be an array")
    return result


def _safe_review_path(value: Any) -> str:
    if not isinstance(value, str) or not value or "\\" in value:
        raise ReviewBenchError("Open Code Review comment path must be a safe relative path")
    path = PurePosixPath(value)
    if (
        path.is_absolute()
        or ".." in path.parts
        or (path.parts and ":" in path.parts[0])
    ):
        raise ReviewBenchError("Open Code Review comment path must be a safe relative path")
    return path.as_posix()


def _line_span(comment: dict[str, Any]) -> tuple[int | None, int | None]:
    has_start = "start_line" in comment
    has_end = "end_line" in comment
    if not has_start and not has_end:
        return None, None
    start = comment.get("start_line")
    end = comment.get("end_line")
    if type(start) is int and type(end) is int and start == end == 0:
        return None, None
    if (
        type(start) is not int
        or type(end) is not int
        or start < 1
        or end < start
    ):
        raise ReviewBenchError("Open Code Review comment has an invalid line span")
    return start, end


def _optional_count(value: Any, field: str) -> int | None:
    if value is None:
        return None
    if type(value) is not int or value < 0:
        raise ReviewBenchError(f"Open Code Review {field} must be a non-negative integer")
    return value


def _optional_text(value: Any, field: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ReviewBenchError(f"Open Code Review {field} must be non-empty text")
    return value


def _coverage_count(coverage: dict[str, Any], field: str) -> int | None:
    value = coverage.get(field)
    if value is None:
        return None
    if not isinstance(value, list):
        raise ReviewBenchError(f"Open Code Review manifest.coverage.{field} must be an array")
    return len(value)


def _code_comment_failure_count(result: dict[str, Any]) -> int | None:
    """Read the optional count of rejected Open Code Review comment tool calls."""
    if "tool_calls" not in result:
        return None
    tool_calls = result["tool_calls"]
    if not isinstance(tool_calls, dict):
        raise ReviewBenchError("Open Code Review tool_calls must be an object")
    if "failure_by_tool" not in tool_calls:
        return None
    failures = tool_calls["failure_by_tool"]
    if not isinstance(failures, dict):
        raise ReviewBenchError("Open Code Review tool_calls.failure_by_tool must be an object")
    if "code_comment" not in failures:
        return None
    if failures["code_comment"] is None:
        raise ReviewBenchError(
            "Open Code Review tool_calls.failure_by_tool.code_comment must be a non-negative integer"
        )
    return _optional_count(
        failures["code_comment"],
        "tool_calls.failure_by_tool.code_comment",
    )


def _reported_label_counts(
    comments: list[Any], field: str, allowed_values: tuple[str, ...]
) -> dict[str, Any]:
    """Count documented review labels without retaining untrusted raw values."""
    counts = {value: 0 for value in allowed_values}
    missing = unrecognized = invalid_type = empty = 0
    for comment in comments:
        if not isinstance(comment, dict) or field not in comment or comment[field] is None:
            missing += 1
            continue
        value = comment[field]
        if not isinstance(value, str):
            invalid_type += 1
            continue
        if not value.strip():
            empty += 1
            continue
        if value not in counts:
            unrecognized += 1
            continue
        counts[value] += 1
    recognized = sum(counts.values())
    return {
        "recognized_counts": counts,
        "recognized_count": recognized,
        "missing_count": missing,
        "empty_count": empty,
        "unrecognized_count": unrecognized,
        "invalid_type_count": invalid_type,
    }


def _reported_text_field_counts(comments: list[Any], field: str) -> dict[str, int]:
    """Report presence of code fields without retaining their contents."""
    present = missing = empty = invalid_type = 0
    for comment in comments:
        if not isinstance(comment, dict) or field not in comment or comment[field] is None:
            missing += 1
            continue
        value = comment[field]
        if not isinstance(value, str):
            invalid_type += 1
        elif not value.strip():
            empty += 1
        else:
            present += 1
    return {
        "present_count": present,
        "missing_count": missing,
        "empty_count": empty,
        "invalid_type_count": invalid_type,
    }


def score_open_code_review(
    challenge_dir: str | Path,
    result_path: str | Path,
    answer_key_path: str | Path,
) -> dict[str, Any]:
    """Score comment localization without inferring defect labels or confidence."""
    challenge = Path(challenge_dir).resolve(strict=True)
    manifest = _read_json(challenge / "challenge.json")
    cases = _validate_challenge(challenge, manifest)
    case_by_id = {case["case_id"]: case for case in cases}
    source_to_case: dict[str, str] = {}
    context_to_case: dict[str, str] = {}
    for case in cases:
        case_id = case["case_id"]
        source = case["source"]
        if source in source_to_case:
            raise ReviewBenchError("challenge source path belongs to more than one case")
        source_to_case[source] = case_id
        for context_path in case.get("context_files", []):
            if context_path in context_to_case:
                raise ReviewBenchError("challenge context path belongs to more than one case")
            context_to_case[context_path] = case_id

    result = _read_result(Path(result_path))
    predictions: dict[str, list[dict[str, int | None]]] = {
        case_id: [] for case_id in case_by_id
    }
    context_comments = 0
    out_of_scope_comments = 0
    for comment in result["comments"]:
        if not isinstance(comment, dict):
            raise ReviewBenchError("Open Code Review comment must be an object")
        path = _safe_review_path(comment.get("path"))
        case_id = source_to_case.get(path)
        if case_id is None:
            if path in context_to_case:
                context_comments += 1
            else:
                out_of_scope_comments += 1
            continue
        start, end = _line_span(comment)
        predictions[case_id].append({"start_line": start, "end_line": end})

    expected_ids = set(case_by_id)
    answer_by_id = _load_answer_key(Path(answer_key_path), expected_ids)
    gold_by_id = {case_id: row["findings"] for case_id, row in answer_by_id.items()}
    kind_by_id = {case_id: row["kind"] for case_id, row in answer_by_id.items()}
    for case_id, row in answer_by_id.items():
        source = (challenge / case_by_id[case_id]["source"]).read_text(encoding="utf-8")
        for finding in row["findings"]:
            error = _validate_finding(
                finding,
                case_id,
                len(source.splitlines()),
                allow_missing_summary=True,
            )
            if error:
                raise ReviewBenchError(f"answer-key finding is invalid for {case_id}: {error}")

    true_positives = false_positives = false_negatives = exact_span = 0
    unlocalized_comments = out_of_range_comments = 0
    per_case = []
    for case_id in sorted(case_by_id):
        source = (challenge / case_by_id[case_id]["source"]).read_text(encoding="utf-8")
        source_line_count = len(source.splitlines())
        valid_spans = []
        invalid_count = 0
        for finding in predictions[case_id]:
            start = finding["start_line"]
            end = finding["end_line"]
            if start is None or end is None:
                unlocalized_comments += 1
                invalid_count += 1
            elif end > source_line_count:
                out_of_range_comments += 1
                invalid_count += 1
            else:
                valid_spans.append({"defect": None, "start_line": start, "end_line": end})

        gold_spans = [
            {
                "defect": None,
                "start_line": finding["start_line"],
                "end_line": finding["end_line"],
            }
            for finding in gold_by_id[case_id]
        ]
        matches = _maximum_span_matching(
            valid_spans,
            gold_spans,
            require_same_defect=True,
        )
        case_tp = len(matches)
        case_fp = len(predictions[case_id]) - case_tp
        case_fn = len(gold_spans) - case_tp
        case_exact = sum(
            valid_spans[prediction_index]["start_line"]
            == gold_spans[gold_index]["start_line"]
            and valid_spans[prediction_index]["end_line"]
            == gold_spans[gold_index]["end_line"]
            for prediction_index, gold_index in matches.items()
        )
        true_positives += case_tp
        false_positives += case_fp
        false_negatives += case_fn
        exact_span += case_exact
        per_case.append(
            {
                "case_id": case_id,
                "kind": kind_by_id[case_id],
                "gold_findings": len(gold_spans),
                "predicted_findings": len(predictions[case_id]),
                "true_positives": case_tp,
                "false_positives": case_fp,
                "false_negatives": case_fn,
                "exact_span_matches": case_exact,
            }
        )

    positive_cases = [row for row in per_case if row["kind"] == "positive"]
    controls = [row for row in per_case if row["kind"] == "negative_control"]
    precision = true_positives / (true_positives + false_positives) if true_positives + false_positives else 0.0
    recall = true_positives / (true_positives + false_negatives) if true_positives + false_negatives else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0

    summary = result.get("summary", {})
    if not isinstance(summary, dict):
        raise ReviewBenchError("Open Code Review result summary must be an object")
    files_reviewed = _optional_count(summary.get("files_reviewed"), "summary.files_reviewed")
    summary_comments = _optional_count(summary.get("comments"), "summary.comments")
    resource_usage: dict[str, int | str | None] = {
        field: _optional_count(summary.get(field), f"summary.{field}")
        for field in (
            "total_tokens",
            "input_tokens",
            "output_tokens",
            "cache_read_tokens",
            "cache_write_tokens",
        )
    }
    resource_usage["elapsed"] = _optional_text(
        summary.get("elapsed"), "summary.elapsed"
    )
    llm = result.get("llm", {})
    if llm is not None and not isinstance(llm, dict):
        raise ReviewBenchError("Open Code Review result llm must be an object")
    llm = llm or {}
    for field in ("provider", "model"):
        if llm.get(field) is not None and not isinstance(llm[field], str):
            raise ReviewBenchError(f"Open Code Review llm.{field} must be a string")
    raw_manifest = result.get("manifest", {})
    if raw_manifest is not None and not isinstance(raw_manifest, dict):
        raise ReviewBenchError("Open Code Review result manifest must be an object")
    coverage = (raw_manifest or {}).get("coverage", {})
    if coverage is not None and not isinstance(coverage, dict):
        raise ReviewBenchError("Open Code Review manifest.coverage must be an object")
    coverage = coverage or {}
    terminal_state = (raw_manifest or {}).get("terminal_state")
    if terminal_state is not None and (
        not isinstance(terminal_state, str) or not terminal_state.strip()
    ):
        raise ReviewBenchError("Open Code Review manifest.terminal_state must be a non-empty string")
    coverage_counts = {
        field: _coverage_count(coverage, field)
        for field in ("selected", "completed", "reused", "failed", "excluded", "waived")
    }
    warnings = result.get("warnings", [])
    code_comment_failure_count = _code_comment_failure_count(result)
    finding_metadata = {
        "comment_count": len(result["comments"]),
        "category": _reported_label_counts(
            result["comments"], "category", OCR_CATEGORIES
        ),
        "severity": _reported_label_counts(
            result["comments"], "severity", OCR_SEVERITIES
        ),
        "existing_code": _reported_text_field_counts(
            result["comments"], "existing_code"
        ),
        "suggestion_code": _reported_text_field_counts(
            result["comments"], "suggestion_code"
        ),
    }

    return {
        "schema_version": 1,
        "evaluation": "source-span localization only; label counts describe reported metadata and do not score its correctness",
        "review_run": {
            "status": result["status"],
            "review_status": result.get("review_status"),
            "manifest_terminal_state": terminal_state,
            "provider": llm.get("provider"),
            "model": llm.get("model"),
            "reported_files_reviewed": files_reviewed,
            "reported_summary_comment_count": summary_comments,
            "reported_comment_count": len(result["comments"]),
            "code_comment_tool_failure_count": code_comment_failure_count,
            "finding_metadata": finding_metadata,
            "reported_resource_usage": resource_usage,
            "warning_count": len(warnings),
            "manifest_coverage_counts": coverage_counts,
            "scored_source_comment_count": sum(len(items) for items in predictions.values()),
            "context_comment_count": context_comments,
            "out_of_scope_comment_count": out_of_scope_comments,
            "unlocalized_comment_count": unlocalized_comments,
            "out_of_range_comment_count": out_of_range_comments,
        },
        "case_count": len(per_case),
        "positive_case_count": len(positive_cases),
        "negative_control_count": len(controls),
        "true_positives": true_positives,
        "false_positives": false_positives,
        "false_negatives": false_negatives,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "exact_span_matches": exact_span,
        "exact_span_rate": exact_span / true_positives if true_positives else 0.0,
        "positive_case_detection_rate": sum(row["true_positives"] > 0 for row in positive_cases) / len(positive_cases) if positive_cases else None,
        "negative_control_alert_rate": sum(row["predicted_findings"] > 0 for row in controls) / len(controls) if controls else None,
        "per_case": per_case,
        "limits": [
            "The score checks whether comments overlap a labelled source span. It does not score the comment's meaning or defect-family label.",
            "Category and severity counts describe labels supplied by Open Code Review. They do not establish whether those labels are correct.",
            "Existing-code and suggested-code counts measure field availability only. They do not measure patch correctness, safety, or usefulness.",
            "Missing, empty, invalid-type, and unrecognized category or severity values are counted without retaining their raw text.",
            "Comments on context files and files outside the challenge source set are counted but are not scored.",
            "Open Code Review does not provide finding confidence in its documented JSON output, so confidence calibration is not measured.",
            "The benchmark uses synthetic data-pipeline cases and does not prove review quality on production repositories.",
        ],
    }
