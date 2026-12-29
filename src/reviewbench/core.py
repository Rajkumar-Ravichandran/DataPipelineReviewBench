"""Validation, blind export, and deterministic scoring for ReviewBench."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

PROTOCOL_VERSION = 6
LIFECYCLE_STAGES = {
    "business_metrics",
    "data_pipeline",
    "feature_engineering",
    "lineage_governance",
    "model_evaluation",
    "model_training",
    "model_serving",
}
DEFECTS = {
    "target_leakage",
    "temporal_split",
    "point_in_time_leakage",
    "group_split",
    "preprocessing_leakage",
    "join_fanout",
    "label_leakage",
    "metric_misuse",
    "evaluation_contamination",
    "lineage_loss",
    "semantic_contract_violation",
    "training_serving_skew",
}
REQUIRED_FINDING_FIELDS = {"case_id", "defect", "start_line", "end_line", "summary", "confidence"}


class ReviewBenchError(ValueError):
    """Raised when benchmark inputs do not follow the protocol."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ReviewBenchError(f"cannot read JSON file: {path}") from exc
    if not isinstance(value, dict):
        raise ReviewBenchError(f"JSON root must be an object: {path}")
    return value


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        raise ReviewBenchError(f"cannot read JSON Lines file: {path}") from exc
    rows = []
    for number, line in enumerate(lines, 1):
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ReviewBenchError(f"invalid JSON at {path}:{number}") from exc
        if not isinstance(row, dict):
            raise ReviewBenchError(f"JSON Lines record must be an object at {path}:{number}")
        rows.append(row)
    return rows


def _safe_file(root: Path, relative: str) -> Path:
    if not isinstance(relative, str) or not relative or "\\" in relative or Path(relative).is_absolute() or ".." in Path(relative).parts:
        raise ReviewBenchError("file path is unsafe")
    candidate = root / relative
    cursor = root
    for part in Path(relative).parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise ReviewBenchError(f"file path contains a symbolic link: {relative}")
    try:
        candidate.resolve(strict=True).relative_to(root.resolve(strict=True))
    except (OSError, ValueError) as exc:
        raise ReviewBenchError(f"file path escapes its root: {relative}") from exc
    return candidate


def _validate_case_tags(case: dict[str, Any], case_id: str) -> None:
    tags = case.get("tags", [])
    if not isinstance(tags, list) or any(
        not isinstance(tag, str)
        or not 1 <= len(tag) <= 40
        or not ("a" <= tag[0] <= "z")
        or any(char not in "abcdefghijklmnopqrstuvwxyz0123456789_" for char in tag)
        for tag in tags
    ):
        raise ReviewBenchError(f"case tags must be lowercase identifiers: {case_id}")
    if len(tags) != len(set(tags)):
        raise ReviewBenchError(f"case tags must be unique: {case_id}")


def _load_answer_key(path: Path, expected_case_ids: set[str]) -> dict[str, dict[str, Any]]:
    """Read scorer-only case metadata and gold findings from the separate answer key."""
    rows = _read_jsonl(path)
    by_id: dict[str, dict[str, Any]] = {}
    expected_fields = {
        "case_id",
        "findings",
        "repair",
        "title",
        "lifecycle_stage",
        "kind",
        "tags",
    }
    for row in rows:
        case_id = row.get("case_id")
        if (
            set(row) != expected_fields
            or not isinstance(case_id, str)
            or case_id not in expected_case_ids
            or case_id in by_id
            or not isinstance(row["findings"], list)
            or not isinstance(row["title"], str)
            or not isinstance(row["lifecycle_stage"], str)
            or row["lifecycle_stage"] not in LIFECYCLE_STAGES
            or not isinstance(row["kind"], str)
            or row["kind"] not in {"positive", "negative_control"}
            or (row["repair"] is not None and not isinstance(row["repair"], str))
            or (row["kind"] == "negative_control" and (row["findings"] or row["repair"] is not None))
            or (row["kind"] == "positive" and (not row["findings"] or not row["repair"]))
        ):
            raise ReviewBenchError("answer key has invalid, unknown, or duplicate case records")
        _validate_case_tags(row, case_id)
        by_id[case_id] = row
    if set(by_id) != expected_case_ids:
        raise ReviewBenchError("answer key does not cover every challenge case")
    return by_id


def _read_text_source(root: Path, relative: Any) -> tuple[str, bytes]:
    source_path = _safe_file(root, relative)
    if not source_path.is_file():
        raise ReviewBenchError(f"case source must be a regular file: {relative}")
    try:
        content = source_path.read_bytes()
        text = content.decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ReviewBenchError(f"case source is not readable UTF-8: {relative}") from exc
    if "\r" in text or not text.endswith("\n"):
        raise ReviewBenchError(f"case source must use LF and end with a newline: {relative}")
    return relative, content


def _case_source(root: Path, case: dict[str, Any]) -> tuple[str, bytes]:
    return _read_text_source(root, case.get("source"))


def _case_context_files(root: Path, case: dict[str, Any]) -> list[tuple[str, bytes]]:
    references = case.get("context_files", [])
    if not isinstance(references, list) or any(not isinstance(path, str) for path in references):
        raise ReviewBenchError(f"context files must be a list of paths: {case.get('case_id')}")
    if len(references) != len(set(references)) or case.get("source") in references:
        raise ReviewBenchError(f"context file paths must be unique and separate from source: {case.get('case_id')}")
    return [_read_text_source(root, relative) for relative in references]


def load_catalog(root: str | Path) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """Load public case records and the separate answer key; reject inconsistent files."""
    base = Path(root).resolve(strict=True)
    manifest = _read_json(base / "catalog.json")
    if manifest.get("protocol_version") != PROTOCOL_VERSION:
        raise ReviewBenchError("unsupported benchmark protocol version")
    cases = _read_jsonl(base / "cases" / "cases.jsonl")
    gold = _read_jsonl(base / "answers" / "gold.jsonl")
    if not cases or len(cases) != len(gold):
        raise ReviewBenchError("case and answer-key counts must match and be non-zero")
    case_ids = [row.get("case_id") for row in cases]
    gold_ids = [row.get("case_id") for row in gold]
    if (
        any(not isinstance(case_id, str) or not case_id for case_id in case_ids + gold_ids)
        or len(case_ids) != len(set(case_ids))
        or set(case_ids) != set(gold_ids)
        or len(gold_ids) != len(set(gold_ids))
    ):
        raise ReviewBenchError("case IDs must be unique and match the answer key")
    gold_by_id = {row["case_id"]: row for row in gold}
    for case in cases:
        case_id = case.get("case_id")
        if not isinstance(case_id, str) or not case_id or not isinstance(case.get("title"), str) or not isinstance(case.get("task"), str):
            raise ReviewBenchError("case ID must be a non-empty string")
        required_case_fields = {"case_id", "title", "task", "source", "kind", "lifecycle_stage"}
        if not required_case_fields <= set(case) or set(case) - required_case_fields - {"context_files", "tags"}:
            raise ReviewBenchError(f"public case fields are invalid: {case_id}")
        if not isinstance(case["lifecycle_stage"], str) or case["lifecycle_stage"] not in LIFECYCLE_STAGES:
            raise ReviewBenchError(f"invalid lifecycle stage: {case_id}")
        _validate_case_tags(case, case_id)
        if not isinstance(case["kind"], str) or case["kind"] not in {"positive", "negative_control"}:
            raise ReviewBenchError(f"invalid case kind: {case_id}")
        _case_source(base, case)
        _case_context_files(base, case)
        label = gold_by_id[case_id]
        if set(label) != {
            "case_id",
            "findings",
            "repair",
            "title",
            "lifecycle_stage",
            "kind",
            "tags",
        } or not isinstance(label["findings"], list):
            raise ReviewBenchError(f"answer-key record is invalid: {case_id}")
        if (
            not isinstance(label["title"], str)
            or not isinstance(label["lifecycle_stage"], str)
            or label["lifecycle_stage"] not in LIFECYCLE_STAGES
            or not isinstance(label["kind"], str)
            or label["kind"] not in {"positive", "negative_control"}
        ):
            raise ReviewBenchError(f"answer-key evaluation metadata is invalid: {case_id}")
        _validate_case_tags(label, case_id)
        if (
            label["title"] != case["title"]
            or label["lifecycle_stage"] != case["lifecycle_stage"]
            or label["kind"] != case["kind"]
            or label["tags"] != case.get("tags", [])
        ):
            raise ReviewBenchError(f"answer-key evaluation labels do not match catalog: {case_id}")
        if label["kind"] == "negative_control" and label["findings"]:
            raise ReviewBenchError(f"negative control has gold findings: {case_id}")
        if label["kind"] == "positive" and (
            not label["findings"]
            or not isinstance(label["repair"], str)
            or not label["repair"]
        ):
            raise ReviewBenchError(f"positive case needs a finding and repair: {case_id}")
        if label["kind"] == "negative_control" and label["repair"] is not None:
            raise ReviewBenchError(f"negative control must not have a repair: {case_id}")
        _relative, source_bytes = _case_source(base, case)
        source_line_count = len(source_bytes.decode("utf-8").splitlines())
        seen_gold: set[tuple[str, int, int]] = set()
        for finding in label["findings"]:
            error = _validate_finding(finding, case_id, source_line_count, allow_missing_summary=True)
            if error:
                raise ReviewBenchError(f"gold finding is invalid for {case_id}: {error}")
            if finding["defect"] not in DEFECTS:
                raise ReviewBenchError(f"unknown gold defect family: {case_id}")
            key = (finding["defect"], finding["start_line"], finding["end_line"])
            if key in seen_gold:
                raise ReviewBenchError(f"duplicate gold finding: {case_id}")
            seen_gold.add(key)
        repair = label["repair"]
        if repair is not None:
            repair_path = _safe_file(base, repair)
            if not repair_path.is_file():
                raise ReviewBenchError(f"repair source is missing or unsafe: {case_id}")
    return manifest, cases, gold


def verify_cases(root: str | Path) -> dict[str, Any]:
    """Run each positive defect and repair, and each negative control."""
    base = Path(root).resolve(strict=True)
    _manifest, cases, gold = load_catalog(base)
    labels = {row["case_id"]: row for row in gold}
    results = []
    for case in cases:
        source = base / case["source"]
        vulnerable = subprocess.run([sys.executable, str(source)], capture_output=True, text=True, timeout=5, check=False)
        if case["kind"] == "negative_control":
            if vulnerable.returncode != 0:
                raise ReviewBenchError(f"negative control fails: {case['case_id']}")
            results.append({"case_id": case["case_id"], "status": "clean control passed"})
            continue
        if vulnerable.returncode == 0 or "AssertionError" not in vulnerable.stderr:
            raise ReviewBenchError(f"defect did not trigger its invariant: {case['case_id']}")
        repair_path = base / labels[case["case_id"]]["repair"]
        repaired = subprocess.run([sys.executable, str(repair_path)], capture_output=True, text=True, timeout=5, check=False)
        if repaired.returncode != 0:
            raise ReviewBenchError(f"repair does not pass its invariant: {case['case_id']}")
        results.append({"case_id": case["case_id"], "status": "defect reproduced and repair passed"})
    return {"status": "verified", "positive_cases": sum(c["kind"] == "positive" for c in cases),
            "negative_controls": sum(c["kind"] == "negative_control" for c in cases), "results": results}


def _validate_finding(finding: Any, case_id: str, source_lines: int | None, *, allow_missing_summary: bool = False) -> str | None:
    fields = REQUIRED_FINDING_FIELDS - ({"summary", "confidence", "case_id"} if allow_missing_summary else set())
    if not isinstance(finding, dict) or not fields <= set(finding):
        return "required fields are missing"
    if (not allow_missing_summary and finding.get("case_id") != case_id) or (allow_missing_summary and finding.get("case_id", case_id) != case_id):
        return "case ID does not match the containing case"
    if not isinstance(finding.get("defect"), str) or finding["defect"] not in DEFECTS:
        return "unknown defect family"
    start, end = finding.get("start_line"), finding.get("end_line")
    if type(start) is not int or type(end) is not int or start < 1 or end < start:
        return "source span is invalid"
    if source_lines is not None and end > source_lines:
        return "source span is outside the source file"
    if not allow_missing_summary:
        if not isinstance(finding.get("summary"), str) or not finding["summary"].strip():
            return "summary must be non-empty text"
        confidence = finding.get("confidence")
        if (
            isinstance(confidence, bool)
            or not isinstance(confidence, (int, float))
            or not 0 <= confidence <= 1
        ):
            return "confidence must be finite and from 0 through 1"
    return None


def _confidence_metrics(outcomes: list[tuple[float, bool]], bins: int = 10) -> dict[str, Any]:
    """Score confidence on emitted, valid findings; missed findings have no confidence."""
    n = len(outcomes)
    if not n:
        return {
            "n": 0,
            "brier_score": None,
            "calibration": {"method": f"{bins} equal-width bins", "expected_calibration_error": None, "bins": []},
            "risk_coverage": {"method": "descending-confidence; tied scores kept together", "area_under_risk_coverage": None, "base_risk": None, "points": []},
        }

    brier = sum((confidence - float(correct)) ** 2 for confidence, correct in outcomes) / n
    bucketed: dict[int, list[tuple[float, bool]]] = {index: [] for index in range(bins)}
    by_confidence: dict[float, list[bool]] = {}
    for confidence, correct in outcomes:
        bucketed[min(int(confidence * bins), bins - 1)].append((confidence, correct))
        by_confidence.setdefault(confidence, []).append(correct)

    calibration_bins = []
    ece = 0.0
    for index, values in bucketed.items():
        if not values:
            continue
        mean_confidence = sum(confidence for confidence, _ in values) / len(values)
        accuracy = sum(correct for _, correct in values) / len(values)
        ece += len(values) / n * abs(mean_confidence - accuracy)
        calibration_bins.append({
            "lower": index / bins,
            "upper": (index + 1) / bins,
            "n": len(values),
            "mean_confidence": mean_confidence,
            "accuracy": accuracy,
        })

    selected = errors = 0
    area = 0.0
    previous_coverage = 0.0
    risk_points = [{"coverage": 0.0, "risk": 0.0, "minimum_confidence": None}]
    for confidence in sorted(by_confidence, reverse=True):
        members = by_confidence[confidence]
        selected += len(members)
        errors += sum(not correct for correct in members)
        coverage = selected / n
        risk = errors / selected
        area += (coverage - previous_coverage) * risk
        risk_points.append({"coverage": coverage, "risk": risk, "minimum_confidence": confidence})
        previous_coverage = coverage

    return {
        "n": n,
        "brier_score": brier,
        "calibration": {
            "method": f"{bins} equal-width bins",
            "expected_calibration_error": ece,
            "bins": calibration_bins,
        },
        "risk_coverage": {
            "method": "descending-confidence; tied scores kept together",
            "area_under_risk_coverage": area,
            "base_risk": errors / n,
            "points": risk_points,
        },
    }


def _confidence_threshold_analysis(cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Show bounded, case-rematched operating points for finding confidence."""
    thresholds = [index / 20 for index in range(20, -1, -1)]
    positives = [row for row in cases if row["kind"] == "positive"]
    controls = [row for row in cases if row["kind"] == "negative_control"]
    gold_count = sum(len(row["gold_findings"]) for row in cases)
    points = []
    for threshold in thresholds:
        true_positives = false_positives = false_negatives = 0
        positive_cases_detected = controls_alerted = control_false_positives = 0
        selected_findings = 0
        for row in cases:
            selected = [
                finding for finding in row["predictions"]
                if finding["confidence"] >= threshold
            ]
            matches = _maximum_span_matching(
                selected, row["gold_findings"], require_same_defect=True
            )
            case_true_positives = len(matches)
            invalid_findings = row["invalid_findings"]
            case_false_positives = len(selected) - case_true_positives + invalid_findings
            case_selected = len(selected) + invalid_findings
            selected_findings += case_selected
            true_positives += case_true_positives
            false_positives += case_false_positives
            false_negatives += len(row["gold_findings"]) - case_true_positives
            if row["kind"] == "positive" and case_true_positives:
                positive_cases_detected += 1
            if row["kind"] == "negative_control" and case_selected:
                controls_alerted += 1
                control_false_positives += case_false_positives

        precision = (
            true_positives / (true_positives + false_positives)
            if true_positives + false_positives else 0.0
        )
        recall = true_positives / gold_count if gold_count else 0.0
        points.append({
            "minimum_confidence": threshold,
            "selected_findings": selected_findings,
            "true_positives": true_positives,
            "false_positives": false_positives,
            "false_negatives": false_negatives,
            "precision": precision,
            "recall": recall,
            "f1": (
                2 * precision * recall / (precision + recall)
                if precision + recall else 0.0
            ),
            "positive_case_correct_family_recall": (
                positive_cases_detected / len(positives) if positives else None
            ),
            "negative_control_alert_rate": (
                controls_alerted / len(controls) if controls else None
            ),
            "mean_false_positives_per_negative_control": (
                control_false_positives / len(controls) if controls else None
            ),
        })
    return {
        "method": (
            "Re-match valid findings at each 0.05 confidence cutoff from 0.00 through 1.00. "
            "Invalid findings always count as false positives."
        ),
        "use_limit": (
            "Descriptive sensitivity analysis only. Do not select a deployment cutoff "
            "from the scored challenge."
        ),
        "points": points,
    }


def _maximum_span_matching(
    predictions: list[dict[str, Any]],
    gold_findings: list[dict[str, Any]],
    *,
    require_same_defect: bool,
    require_different_defect: bool = False,
) -> dict[int, int]:
    """Match the largest possible number of overlapping prediction and gold spans."""
    choices: list[list[int]] = []
    for prediction_index, prediction in enumerate(predictions):
        matches = [
            index
            for index, gold in enumerate(gold_findings)
            if (not require_same_defect or prediction["defect"] == gold["defect"])
            and (not require_different_defect or prediction["defect"] != gold["defect"])
            and prediction["start_line"] <= gold["end_line"]
            and gold["start_line"] <= prediction["end_line"]
        ]
        matches.sort(
            key=lambda index: (
                prediction["start_line"] != gold_findings[index]["start_line"]
                or prediction["end_line"] != gold_findings[index]["end_line"],
                index,
            )
        )
        choices.append(matches)

    gold_owner: dict[int, int] = {}

    def assign(prediction_index: int, visited: set[int]) -> bool:
        for gold_index in choices[prediction_index]:
            if gold_index in visited:
                continue
            visited.add(gold_index)
            if gold_index not in gold_owner or assign(gold_owner[gold_index], visited):
                gold_owner[gold_index] = prediction_index
                return True
        return False

    for prediction_index in range(len(predictions)):
        assign(prediction_index, set())
    return {prediction_index: gold_index for gold_index, prediction_index in gold_owner.items()}


def export_challenge(root: str | Path, output: str | Path) -> dict[str, Any]:
    """Export only public case data, with a manifest that binds the challenge contents."""
    base = Path(root).resolve(strict=True)
    manifest, cases, _gold = load_catalog(base)
    out = Path(output).expanduser().absolute()
    if out.exists() or out.is_symlink():
        raise ReviewBenchError(f"challenge output already exists: {out}")
    out.mkdir(parents=True)
    try:
        public_cases = []
        for case in cases:
            relative, content = _case_source(base, case)
            for file_relative, file_content in [(relative, content), *_case_context_files(base, case)]:
                target = out / file_relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(file_content)
            public_cases.append(
                {
                    key: value
                    for key, value in case.items()
                    if key not in {"title", "lifecycle_stage", "kind", "tags"}
                }
            )
        (out / "cases.jsonl").write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in public_cases), encoding="utf-8")
        files = []
        for path in sorted(p for p in out.rglob("*") if p.is_file()):
            files.append({"path": path.relative_to(out).as_posix(), "sha256": _sha256(path.read_bytes())})
        challenge_manifest = {
            "format": "data-pipeline-reviewbench-challenge",
            "protocol_version": PROTOCOL_VERSION,
            "catalog_version": manifest.get("catalog_version"),
            "case_count": len(public_cases),
            "files": files,
        }
        (out / "challenge.json").write_text(json.dumps(challenge_manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except Exception:
        shutil.rmtree(out, ignore_errors=True)
        raise
    return {"path": str(out), "case_count": len(public_cases), "challenge_sha256": _sha256(_json_bytes(challenge_manifest))}


def _validate_challenge(path: Path, manifest: dict[str, Any]) -> list[dict[str, Any]]:
    if manifest.get("format") != "data-pipeline-reviewbench-challenge" or manifest.get("protocol_version") != PROTOCOL_VERSION:
        raise ReviewBenchError("unsupported challenge format")
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        raise ReviewBenchError("challenge file manifest is invalid")
    expected = {"challenge.json"}
    seen_paths: set[str] = set()
    for item in files:
        if not isinstance(item, dict) or set(item) != {"path", "sha256"}:
            raise ReviewBenchError("challenge file entry is invalid")
        relative = item["path"]
        if not isinstance(relative, str):
            raise ReviewBenchError("challenge file path is invalid")
        if relative in seen_paths:
            raise ReviewBenchError("challenge file manifest has duplicate paths")
        seen_paths.add(relative)
        source = _safe_file(path, relative)
        if not source.is_file() or not isinstance(item["sha256"], str) or _sha256(source.read_bytes()) != item["sha256"]:
            raise ReviewBenchError(f"challenge file is missing or changed: {relative}")
        expected.add(relative)
    actual = {p.relative_to(path).as_posix() for p in path.rglob("*") if p.is_file()}
    if actual != expected:
        raise ReviewBenchError("challenge contains unlisted files or has missing files")
    cases = _read_jsonl(path / "cases.jsonl")
    case_ids = [row.get("case_id") for row in cases]
    listed_files = {item["path"] for item in files}
    if (
        type(manifest.get("case_count")) is not int
        or len(cases) != manifest.get("case_count")
        or any(not isinstance(case_id, str) or not case_id for case_id in case_ids)
        or len(set(case_ids)) != len(cases)
    ):
        raise ReviewBenchError("challenge case count or IDs are invalid")
    for case in cases:
        required_case_fields = {"case_id", "task", "source"}
        if not required_case_fields <= set(case) or set(case) - required_case_fields - {"context_files"}:
            raise ReviewBenchError("challenge case fields are invalid")
        if not isinstance(case["task"], str):
            raise ReviewBenchError(f"challenge case metadata is invalid: {case['case_id']}")
        source_name = case["source"]
        source = _safe_file(path, source_name)
        if source_name not in listed_files or not source.is_file():
            raise ReviewBenchError(f"challenge source is missing: {case['case_id']}")
        for relative, _content in _case_context_files(path, case):
            if relative not in listed_files:
                raise ReviewBenchError(f"challenge context file is missing: {case['case_id']}")
    return cases


def score_predictions(challenge_dir: str | Path, predictions_path: str | Path, answer_key_path: str | Path) -> dict[str, Any]:
    """Score saved findings with one-to-one family and span-overlap matching."""
    challenge = Path(challenge_dir).resolve(strict=True)
    challenge_manifest = _read_json(challenge / "challenge.json")
    cases = _validate_challenge(challenge, challenge_manifest)
    prediction_rows = _read_jsonl(Path(predictions_path))
    case_ids = {case["case_id"] for case in cases}
    answer_by_id = _load_answer_key(Path(answer_key_path), case_ids)
    gold_by_id = {case_id: row["findings"] for case_id, row in answer_by_id.items()}
    predictions_by_id: dict[str, list[Any]] = {case_id: [] for case_id in case_ids}
    seen_prediction_ids: set[str] = set()
    for row in prediction_rows:
        row_id = row.get("case_id")
        if isinstance(row_id, str) and row_id in seen_prediction_ids:
            raise ReviewBenchError(f"duplicate prediction record: {row_id}")
        if set(row) != {"case_id", "findings"} or not isinstance(row_id, str) or row_id not in case_ids or not isinstance(row["findings"], list):
            raise ReviewBenchError("prediction has invalid or unknown case record")
        seen_prediction_ids.add(row_id)
        predictions_by_id[row_id] = row["findings"]
    case_by_id = {case["case_id"]: case for case in cases}
    for case_id, findings in gold_by_id.items():
        source = (challenge / case_by_id[case_id]["source"]).read_text(encoding="utf-8")
        source_lines = len(source.splitlines())
        for finding in findings:
            error = _validate_finding(finding, case_id, source_lines, allow_missing_summary=True)
            if error:
                raise ReviewBenchError(f"answer-key finding is invalid for {case_id}: {error}")
    tp = fp = fn = exact_span = span_aligned = wrong_family = 0
    invalid = 0
    confidence_outcomes: list[tuple[float, bool]] = []
    confidence_by_defect: dict[str, list[tuple[float, bool]]] = {
        defect: [] for defect in sorted(DEFECTS)
    }
    by_defect_counts = {defect: {"true_positives": 0, "false_positives": 0, "false_negatives": 0}
                        for defect in sorted(DEFECTS)}
    per_case = []
    threshold_cases = []
    for case_id in sorted(case_ids):
        source = (challenge / case_by_id[case_id]["source"]).read_text(encoding="utf-8")
        source_lines = len(source.splitlines())
        valid_predictions = []
        case_fp = 0
        case_wrong_family = 0
        case_span_hits = 0
        for finding in predictions_by_id[case_id]:
            error = _validate_finding(finding, case_id, source_lines)
            if error:
                fp += 1
                case_fp += 1
                invalid += 1
                defect = finding.get("defect") if isinstance(finding, dict) else None
                if defect in by_defect_counts:
                    by_defect_counts[defect]["false_positives"] += 1
            else:
                valid_predictions.append(finding)
        case_gold = list(gold_by_id[case_id])
        threshold_cases.append({
            "kind": answer_by_id[case_id]["kind"],
            "gold_findings": case_gold,
            "predictions": valid_predictions,
            "invalid_findings": len(predictions_by_id[case_id]) - len(valid_predictions),
        })
        case_tp = 0
        family_matches = _maximum_span_matching(
            valid_predictions, case_gold, require_same_defect=True
        )
        matched_predictions = set(family_matches)
        matched_gold = set(family_matches.values())
        for prediction_index, match_index in family_matches.items():
            prediction = valid_predictions[prediction_index]
            gold = case_gold[match_index]
            span_aligned += 1
            case_span_hits += 1
            tp += 1
            case_tp += 1
            by_defect_counts[prediction["defect"]]["true_positives"] += 1
            if prediction["start_line"] == gold["start_line"] and prediction["end_line"] == gold["end_line"]:
                exact_span += 1
        case_confidence_outcomes = [
            (float(prediction["confidence"]), prediction_index in matched_predictions)
            for prediction_index, prediction in enumerate(valid_predictions)
        ]
        confidence_outcomes_by_defect: dict[str, list[dict[str, Any]]] = {}
        confidence_outcomes.extend(case_confidence_outcomes)
        for prediction_index, prediction in enumerate(valid_predictions):
            outcome = case_confidence_outcomes[prediction_index]
            confidence_by_defect[prediction["defect"]].append(outcome)
            confidence_outcomes_by_defect.setdefault(prediction["defect"], []).append({
                "confidence": outcome[0],
                "correct": outcome[1],
            })
        unmatched_prediction_indexes = [
            index for index in range(len(valid_predictions)) if index not in matched_predictions
        ]
        unmatched_gold_indexes = [
            index for index in range(len(case_gold)) if index not in matched_gold
        ]
        remaining_predictions = [valid_predictions[index] for index in unmatched_prediction_indexes]
        remaining_gold = [case_gold[index] for index in unmatched_gold_indexes]
        wrong_family_matches = _maximum_span_matching(
            remaining_predictions,
            remaining_gold,
            require_same_defect=False,
            require_different_defect=True,
        )
        wrong_family_prediction_indexes = set(wrong_family_matches)
        wrong_family_gold_indexes = set(wrong_family_matches.values())
        for prediction_index, match_index in wrong_family_matches.items():
            prediction = remaining_predictions[prediction_index]
            gold = remaining_gold[match_index]
            span_aligned += 1
            case_span_hits += 1
            wrong_family += 1
            fp += 1
            case_fp += 1
            case_wrong_family += 1
            by_defect_counts[prediction["defect"]]["false_positives"] += 1
            by_defect_counts[gold["defect"]]["false_negatives"] += 1
            if prediction["start_line"] == gold["start_line"] and prediction["end_line"] == gold["end_line"]:
                exact_span += 1
        for prediction_index, prediction in enumerate(remaining_predictions):
            if prediction_index in wrong_family_prediction_indexes:
                continue
            by_defect_counts[prediction["defect"]]["false_positives"] += 1
            fp += 1
            case_fp += 1
        unmatched_gold = [
            gold for index, gold in enumerate(remaining_gold) if index not in wrong_family_gold_indexes
        ]
        for gold in unmatched_gold:
            by_defect_counts[gold["defect"]]["false_negatives"] += 1
        fn += case_wrong_family + len(unmatched_gold)
        per_case.append({
            "case_id": case_id,
            "kind": answer_by_id[case_id]["kind"],
            "lifecycle_stage": answer_by_id[case_id]["lifecycle_stage"],
            "tags": answer_by_id[case_id]["tags"],
            "gold_findings": len(gold_by_id[case_id]),
            "predicted_findings": len(predictions_by_id[case_id]),
            "source_span_hits": case_span_hits,
            "true_positives": case_tp,
            "false_positives": case_fp,
            "false_negatives": case_wrong_family + len(unmatched_gold),
            "confidence_outcomes": [
                {"confidence": confidence, "correct": correct}
                for confidence, correct in case_confidence_outcomes
            ],
            "confidence_outcomes_by_defect": confidence_outcomes_by_defect,
        })
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    confidence = _confidence_metrics(confidence_outcomes)
    positives = [row for row in per_case if row["kind"] == "positive"]
    controls = [row for row in per_case if row["kind"] == "negative_control"]
    positive_detected = sum(row["source_span_hits"] > 0 for row in positives)
    positive_detected_by_family = sum(row["true_positives"] > 0 for row in positives)
    controls_alerted = sum(row["predicted_findings"] > 0 for row in controls)
    def summarize_group(group_rows: list[dict[str, Any]]) -> dict[str, Any]:
        group_tp = sum(row["true_positives"] for row in group_rows)
        group_fp = sum(row["false_positives"] for row in group_rows)
        group_fn = sum(row["false_negatives"] for row in group_rows)
        group_precision = group_tp / (group_tp + group_fp) if group_tp + group_fp else 0.0
        group_recall = group_tp / (group_tp + group_fn) if group_tp + group_fn else 0.0
        group_positives = [row for row in group_rows if row["kind"] == "positive"]
        group_controls = [row for row in group_rows if row["kind"] == "negative_control"]
        return {
            "case_count": len(group_rows),
            "positive_case_count": len(group_positives),
            "negative_control_count": len(group_controls),
            "true_positives": group_tp,
            "false_positives": group_fp,
            "false_negatives": group_fn,
            "precision": group_precision,
            "recall": group_recall,
            "f1": (
                2 * group_precision * group_recall / (group_precision + group_recall)
                if group_precision + group_recall else 0.0
            ),
            "positive_case_span_recall": (
                sum(row["source_span_hits"] > 0 for row in group_positives) / len(group_positives)
                if group_positives else None
            ),
            "positive_case_correct_family_recall": (
                sum(row["true_positives"] > 0 for row in group_positives) / len(group_positives)
                if group_positives else None
            ),
            "negative_control_alert_rate": (
                sum(row["predicted_findings"] > 0 for row in group_controls) / len(group_controls)
                if group_controls else None
            ),
        }

    tagged_cases: dict[str, list[dict[str, Any]]] = {}
    staged_cases: dict[str, list[dict[str, Any]]] = {stage: [] for stage in LIFECYCLE_STAGES}
    for row in per_case:
        staged_cases[row["lifecycle_stage"]].append(row)
        for tag in row["tags"]:
            tagged_cases.setdefault(tag, []).append(row)
    by_tag = {
        tag: summarize_group(tagged_rows)
        for tag, tagged_rows in sorted(tagged_cases.items())
    }
    by_lifecycle_stage = {
        stage: summarize_group(staged_cases[stage])
        for stage in sorted(staged_cases)
    }
    by_defect = {}
    for defect, counts in by_defect_counts.items():
        family_precision = counts["true_positives"] / (
            counts["true_positives"] + counts["false_positives"]
        ) if counts["true_positives"] + counts["false_positives"] else 0.0
        family_recall = counts["true_positives"] / (
            counts["true_positives"] + counts["false_negatives"]
        ) if counts["true_positives"] + counts["false_negatives"] else 0.0
        by_defect[defect] = {
            **counts,
            "support": counts["true_positives"] + counts["false_negatives"],
            "predicted": counts["true_positives"] + counts["false_positives"],
            "confidence": _confidence_metrics(confidence_by_defect[defect]),
            "precision": family_precision,
            "recall": family_recall,
            "f1": (
                2 * family_precision * family_recall / (family_precision + family_recall)
                if family_precision + family_recall else 0.0
            ),
        }
    return {
        "protocol_version": PROTOCOL_VERSION,
        "challenge_sha256": _sha256(_json_bytes(challenge_manifest)),
        "answer_key_sha256": _sha256(Path(answer_key_path).read_bytes()),
        "case_count": len(cases),
        "context_case_count": sum(bool(case.get("context_files")) for case in cases),
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
        "invalid_findings": invalid,
        "precision": precision,
        "recall": recall,
        "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
        "mean_false_positives_per_negative_control": (
            sum(row["false_positives"] for row in per_case if row["kind"] == "negative_control")
            / sum(row["kind"] == "negative_control" for row in per_case)
            if any(row["kind"] == "negative_control" for row in per_case) else None
        ),
        "positive_cases_detected_by_overlapping_span": positive_detected,
        "positive_case_count": len(positives),
        "positive_case_span_recall": positive_detected / len(positives) if positives else None,
        "positive_cases_detected_by_correct_family": positive_detected_by_family,
        "positive_case_correct_family_recall": (
            positive_detected_by_family / len(positives) if positives else None
        ),
        "negative_controls_alerted": controls_alerted,
        "negative_control_count": len(controls),
        "negative_control_alert_rate": controls_alerted / len(controls) if controls else None,
        "span_aligned_findings": span_aligned,
        "wrong_family_findings": wrong_family,
        "exact_span_rate": exact_span / span_aligned if span_aligned else 0.0,
        "exact_family_rate": tp / span_aligned if span_aligned else 0.0,
        "confidence_scored_findings": confidence["n"],
        "confidence_brier_score": confidence["brier_score"],
        "confidence_calibration": confidence["calibration"],
        "confidence_risk_coverage": confidence["risk_coverage"],
        "confidence_threshold_analysis": _confidence_threshold_analysis(threshold_cases),
        "by_defect": by_defect,
        "by_lifecycle_stage": by_lifecycle_stage,
        "per_case": per_case,
        "by_tag": by_tag,
        "limits": [
            "Synthetic benchmark cases only.",
            "Lifecycle metrics describe only the assigned cases in this release.",
            "This release adds focused model-serving consistency cases; it does not cover live monitoring.",
            "Finding matching uses defect-family equality and source-span overlap.",
            "A score does not certify production safety or broad review quality.",
        ],
    }
