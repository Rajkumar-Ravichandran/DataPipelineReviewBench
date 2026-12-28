"""Score standard SARIF 2.1.0 finding locations against the blind benchmark."""

from __future__ import annotations

import json
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import unquote, urlsplit

from .core import (
    ReviewBenchError,
    _load_answer_key,
    _maximum_span_matching,
    _read_json,
    _validate_challenge,
    _validate_finding,
)

MAX_RESULT_BYTES = 10 * 1024 * 1024
MAX_RUNS = 128
MAX_RESULTS = 100_000


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ReviewBenchError(f"SARIF JSON has duplicate key: {key}")
        result[key] = value
    return result


def _read_sarif(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as stream:
            raw = stream.read(MAX_RESULT_BYTES + 1)
        if len(raw) > MAX_RESULT_BYTES:
            raise ReviewBenchError(f"SARIF result exceeds {MAX_RESULT_BYTES} bytes")
        report = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
    except ReviewBenchError:
        raise
    except (OSError, UnicodeError, ValueError, RecursionError) as exc:
        raise ReviewBenchError(f"cannot read SARIF result: {path}") from exc
    if not isinstance(report, dict) or report.get("version") != "2.1.0":
        raise ReviewBenchError("SARIF result must be an object with version 2.1.0")
    runs = report.get("runs")
    if not isinstance(runs, list) or not runs or len(runs) > MAX_RUNS:
        raise ReviewBenchError(f"SARIF runs must be a non-empty array of at most {MAX_RUNS} items")
    total_results = 0
    for run in runs:
        if not isinstance(run, dict):
            raise ReviewBenchError("SARIF run must be an object")
        tool = run.get("tool")
        if not isinstance(tool, dict) or not isinstance(tool.get("driver"), dict):
            raise ReviewBenchError("SARIF run tool.driver must be an object")
        if not isinstance(tool["driver"].get("name"), str) or not tool["driver"]["name"].strip():
            raise ReviewBenchError("SARIF run tool.driver.name must be non-empty text")
        results = run.get("results", [])
        if not isinstance(results, list):
            raise ReviewBenchError("SARIF run results must be an array")
        total_results += len(results)
        if total_results > MAX_RESULTS:
            raise ReviewBenchError(f"SARIF result has more than {MAX_RESULTS} findings")
        for result in results:
            if not isinstance(result, dict):
                raise ReviewBenchError("SARIF result entry must be an object")
            locations = result.get("locations", [])
            if not isinstance(locations, list):
                raise ReviewBenchError("SARIF result locations must be an array")
            if any(not isinstance(location, dict) for location in locations):
                raise ReviewBenchError("SARIF result location must be an object")
    return report


def _relative_uri(value: Any, *, has_base: bool) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value:
        raise ReviewBenchError("SARIF artifactLocation.uri must be non-empty text")
    if has_base:
        return None
    try:
        parsed = urlsplit(value)
    except ValueError as exc:
        raise ReviewBenchError("SARIF artifact URI is invalid") from exc
    if parsed.scheme or parsed.netloc or parsed.query or parsed.fragment:
        return None
    decoded = unquote(parsed.path)
    if not decoded or "\\" in decoded or "\x00" in decoded:
        raise ReviewBenchError("SARIF artifact URI must be a safe relative path")
    path = PurePosixPath(decoded)
    if path.is_absolute() or (path.parts and ":" in path.parts[0]):
        return None
    if ".." in path.parts:
        raise ReviewBenchError("SARIF artifact URI must be a safe relative path")
    return path.as_posix()


def _primary_location(result: dict[str, Any]) -> tuple[str | None, int | None, int | None]:
    """Read the first SARIF location; later locations are related evidence."""
    locations = result.get("locations", [])
    if not locations:
        return None, None, None
    physical = locations[0].get("physicalLocation")
    if physical is None:
        return None, None, None
    if not isinstance(physical, dict):
        raise ReviewBenchError("SARIF physicalLocation must be an object")
    artifact = physical.get("artifactLocation")
    if artifact is None:
        return None, None, None
    if not isinstance(artifact, dict):
        raise ReviewBenchError("SARIF artifactLocation must be an object")
    has_base = "uriBaseId" in artifact
    if has_base and not isinstance(artifact["uriBaseId"], str):
        raise ReviewBenchError("SARIF artifactLocation.uriBaseId must be text")
    uri = _relative_uri(artifact.get("uri"), has_base=has_base)
    region = physical.get("region")
    if region is None:
        return uri, None, None
    if not isinstance(region, dict):
        raise ReviewBenchError("SARIF region must be an object")
    start = region.get("startLine")
    end = region.get("endLine", start)
    if start is None:
        return uri, None, None
    if type(start) is not int or type(end) is not int or start < 1 or end < start:
        raise ReviewBenchError("SARIF region has an invalid line span")
    return uri, start, end


def score_sarif(
    challenge_dir: str | Path,
    result_path: str | Path,
    answer_key_path: str | Path,
) -> dict[str, Any]:
    """Score SARIF finding locations without retaining messages or fix content."""
    challenge = Path(challenge_dir).resolve(strict=True)
    cases = _validate_challenge(challenge, _read_json(challenge / "challenge.json"))
    case_by_id = {case["case_id"]: case for case in cases}
    source_to_case: dict[str, str] = {}
    context_paths: set[str] = set()
    for case in cases:
        case_id = case["case_id"]
        source = case["source"]
        if source in source_to_case:
            raise ReviewBenchError("challenge source path belongs to more than one case")
        source_to_case[source] = case_id
        context_paths.update(case.get("context_files", []))

    report = _read_sarif(Path(result_path))
    predictions: dict[str, list[dict[str, int | None]]] = {
        case_id: [] for case_id in case_by_id
    }
    tool_names: list[str] = []
    tool_versions: list[str] = []
    execution_statuses: list[bool] = []
    missing_invocation_count = tool_notification_count = 0
    total_results = context_results = out_of_scope_results = unlocalized_results = 0
    related_location_count = fix_result_count = 0
    for run in report["runs"]:
        driver = run["tool"]["driver"]
        name = driver["name"]
        if name not in tool_names:
            tool_names.append(name)
        version = driver.get("version")
        if version is not None:
            if not isinstance(version, str):
                raise ReviewBenchError("SARIF tool.driver.version must be text")
            if version not in tool_versions:
                tool_versions.append(version)
        invocations = run.get("invocations", [])
        if not isinstance(invocations, list):
            raise ReviewBenchError("SARIF run invocations must be an array")
        if not invocations:
            missing_invocation_count += 1
        for invocation in invocations:
            if not isinstance(invocation, dict):
                raise ReviewBenchError("SARIF invocation must be an object")
            successful = invocation.get("executionSuccessful")
            if successful is not None:
                if type(successful) is not bool:
                    raise ReviewBenchError("SARIF invocation executionSuccessful must be a boolean")
                execution_statuses.append(successful)
            notifications = invocation.get("toolExecutionNotifications", [])
            if not isinstance(notifications, list):
                raise ReviewBenchError("SARIF invocation notifications must be an array")
            if any(not isinstance(item, dict) for item in notifications):
                raise ReviewBenchError("SARIF tool execution notification must be an object")
            tool_notification_count += len(notifications)
        for result in run.get("results", []):
            total_results += 1
            locations = result.get("locations", [])
            related_location_count += max(0, len(locations) - 1)
            fixes = result.get("fixes", [])
            if fixes is not None and not isinstance(fixes, list):
                raise ReviewBenchError("SARIF result fixes must be an array")
            if fixes:
                fix_result_count += 1
            uri, start, end = _primary_location(result)
            if uri is None:
                unlocalized_results += 1
                continue
            case_id = source_to_case.get(uri)
            if case_id is None:
                if uri in context_paths:
                    context_results += 1
                else:
                    out_of_scope_results += 1
                continue
            predictions[case_id].append({"start_line": start, "end_line": end})

    expected_ids = set(case_by_id)
    answer_by_id = _load_answer_key(Path(answer_key_path), expected_ids)
    for case_id, answer in answer_by_id.items():
        source = (challenge / case_by_id[case_id]["source"]).read_text(encoding="utf-8")
        for finding in answer["findings"]:
            error = _validate_finding(
                finding,
                case_id,
                len(source.splitlines()),
                allow_missing_summary=True,
            )
            if error:
                raise ReviewBenchError(f"answer-key finding is invalid for {case_id}: {error}")

    true_positives = false_positives = false_negatives = exact_matches = 0
    unlocalized_source_results = out_of_range_results = 0
    per_case: list[dict[str, Any]] = []
    for case_id in sorted(case_by_id):
        source = (challenge / case_by_id[case_id]["source"]).read_text(encoding="utf-8")
        source_lines = len(source.splitlines())
        valid: list[dict[str, int | None]] = []
        for finding in predictions[case_id]:
            start, end = finding["start_line"], finding["end_line"]
            if start is None or end is None:
                unlocalized_source_results += 1
            elif end > source_lines:
                out_of_range_results += 1
            else:
                valid.append({"defect": None, "start_line": start, "end_line": end})
        gold = [
            {"defect": None, "start_line": item["start_line"], "end_line": item["end_line"]}
            for item in answer_by_id[case_id]["findings"]
        ]
        matches = _maximum_span_matching(valid, gold, require_same_defect=True)
        case_tp = len(matches)
        case_fp = len(predictions[case_id]) - case_tp
        case_fn = len(gold) - case_tp
        case_exact = sum(
            valid[prediction_index]["start_line"] == gold[gold_index]["start_line"]
            and valid[prediction_index]["end_line"] == gold[gold_index]["end_line"]
            for prediction_index, gold_index in matches.items()
        )
        true_positives += case_tp
        false_positives += case_fp
        false_negatives += case_fn
        exact_matches += case_exact
        per_case.append({
            "case_id": case_id,
            "kind": answer_by_id[case_id]["kind"],
            "gold_findings": len(gold),
            "predicted_findings": len(predictions[case_id]),
            "true_positives": case_tp,
            "false_positives": case_fp,
            "false_negatives": case_fn,
            "exact_span_matches": case_exact,
        })

    positives = [row for row in per_case if row["kind"] == "positive"]
    controls = [row for row in per_case if row["kind"] == "negative_control"]
    precision = true_positives / (true_positives + false_positives) if true_positives + false_positives else 0.0
    recall = true_positives / (true_positives + false_negatives) if true_positives + false_negatives else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "schema_version": 1,
        "evaluation": "SARIF 2.1.0 primary-location localization only; finding text, rules, and fixes are not scored or retained",
        "review_run": {
            "format": "SARIF 2.1.0",
            "tool_names": tool_names,
            "tool_versions": tool_versions,
            "execution_successful_values": execution_statuses,
            "runs_without_invocation": missing_invocation_count,
            "tool_execution_notification_count": tool_notification_count,
            "result_count": total_results,
            "scored_source_result_count": sum(len(items) for items in predictions.values()),
            "context_result_count": context_results,
            "out_of_scope_result_count": out_of_scope_results,
            "unlocalized_result_count": unlocalized_results,
            "unlocalized_source_result_count": unlocalized_source_results,
            "out_of_range_result_count": out_of_range_results,
            "related_location_count_ignored": related_location_count,
            "results_with_fixes_count": fix_result_count,
        },
        "case_count": len(per_case),
        "positive_case_count": len(positives),
        "negative_control_count": len(controls),
        "true_positives": true_positives,
        "false_positives": false_positives,
        "false_negatives": false_negatives,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "exact_span_matches": exact_matches,
        "exact_span_rate": exact_matches / true_positives if true_positives else 0.0,
        "positive_case_detection_rate": sum(row["true_positives"] > 0 for row in positives) / len(positives) if positives else None,
        "negative_control_alert_rate": sum(row["predicted_findings"] > 0 for row in controls) / len(controls) if controls else None,
        "per_case": per_case,
        "limits": [
            "Only the first SARIF location is treated as the primary finding location; later locations are counted but not scored.",
            "SARIF artifact URIs must be relative paths that match exported challenge paths. URIs with uriBaseId, schemes, or paths outside the challenge are not scored.",
            "The score checks span overlap only. It does not score finding text, rule IDs, severity, defect family, confidence, or fix correctness.",
            "Results on context files and paths outside the challenge source set are counted but not scored.",
            "The benchmark uses synthetic data-pipeline cases and does not prove review quality on production repositories.",
        ],
    }
