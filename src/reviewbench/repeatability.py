"""Summarize run-to-run variation for identical local benchmark configurations."""

from __future__ import annotations

import json
import math
import statistics
from pathlib import Path
from typing import Any

from reviewbench.core import ReviewBenchError

_CONFIG_FIELDS = (
    "benchmark",
    "challenge_sha256",
    "prompt_template_sha256",
    "model_name",
    "model_id",
    "ollama_version",
    "temperature",
    "thinking",
)
_METRICS = ("precision", "recall", "f1", "negative_control_alert_rate")


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ReviewBenchError(f"cannot read repeatability input: {path}") from exc
    if not isinstance(value, dict):
        raise ReviewBenchError(f"repeatability input must be a JSON object: {path}")
    return value


def _finite_metric(metrics: dict[str, Any], name: str, path: Path) -> float:
    value = metrics.get(name)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ReviewBenchError(f"run metric {name} must be finite: {path}")
    try:
        number = float(value)
    except OverflowError as exc:
        raise ReviewBenchError(f"run metric {name} must be finite: {path}") from exc
    if not math.isfinite(number):
        raise ReviewBenchError(f"run metric {name} must be finite: {path}")
    if not 0 <= number <= 1:
        raise ReviewBenchError(f"run metric {name} must be between 0 and 1: {path}")
    return number


def analyze_repeatability(run_dirs: list[str | Path]) -> dict[str, Any]:
    """Describe score and per-case alert variation across repeated matching runs.

    Each input is a run directory produced by ``run-local``. Runs must use the same challenge,
    answer key, model, prompt and decoding settings. Seeds must be unique. Results are descriptive
    statistics across the supplied runs; they are not confidence intervals or production claims.
    """
    if len(run_dirs) < 2:
        raise ReviewBenchError("repeatability analysis needs at least two run directories")

    runs: list[tuple[Path, dict[str, Any], dict[str, Any]]] = []
    for item in run_dirs:
        directory = Path(item)
        run = _read_json(directory / "run.json")
        metrics = _read_json(directory / "metrics.json")
        runs.append((directory, run, metrics))

    reference_dir, reference_run, reference_metrics = runs[0]
    required_config = _CONFIG_FIELDS + ("protocol_version",)
    if any(field not in reference_run for field in required_config):
        raise ReviewBenchError("run metadata is missing required repeatability fields")
    if not isinstance(reference_run["model_name"], str) or not reference_run["model_name"]:
        raise ReviewBenchError("run metadata needs a model name")
    if not isinstance(reference_run["model_id"], str) or not reference_run["model_id"]:
        raise ReviewBenchError("run metadata needs a model digest")
    prompt_digest = reference_run["prompt_template_sha256"]
    if not isinstance(prompt_digest, str) or not prompt_digest:
        raise ReviewBenchError("run metadata needs a prompt digest")
    temperature = reference_run["temperature"]
    try:
        valid_temperature = (
            not isinstance(temperature, bool)
            and isinstance(temperature, (int, float))
            and math.isfinite(float(temperature))
            and temperature >= 0
        )
    except OverflowError:
        valid_temperature = False
    if not valid_temperature:
        raise ReviewBenchError("run metadata needs a finite non-negative temperature")
    if not isinstance(reference_run["thinking"], bool):
        raise ReviewBenchError("run metadata needs a boolean thinking setting")
    for directory, run, metrics in runs:
        if run.get("protocol_version") != reference_run["protocol_version"]:
            raise ReviewBenchError("repeatability runs use different protocol versions")
        if any(run.get(field) != reference_run.get(field) for field in _CONFIG_FIELDS):
            raise ReviewBenchError(
                "repeatability runs must use the same model, prompt, challenge, and decoding settings"
            )
        for field in ("challenge_sha256", "answer_key_sha256"):
            value = metrics.get(field)
            if not isinstance(value, str) or not value:
                raise ReviewBenchError(f"run metrics need a valid {field}: {directory}")
            if value != reference_metrics.get(field):
                raise ReviewBenchError(f"repeatability runs use different {field}")
        if metrics.get("challenge_sha256") != run.get("challenge_sha256"):
            raise ReviewBenchError(f"run and metrics challenge hashes differ: {directory}")
        if metrics.get("protocol_version") != run.get("protocol_version"):
            raise ReviewBenchError(f"run and metrics protocol versions differ: {directory}")
        case_rows = metrics.get("per_case")
        if not isinstance(case_rows, list) or metrics.get("case_count") != len(case_rows):
            raise ReviewBenchError(
                f"run metrics case_count does not match per_case records: {directory}"
            )
        _validate_cases(reference_metrics, metrics, reference_dir, directory)

    seeds = [run.get("seed") for _, run, _ in runs]
    if any(isinstance(seed, bool) or not isinstance(seed, int) for seed in seeds):
        raise ReviewBenchError("each run must record an integer seed")
    if len(set(seeds)) != len(seeds):
        raise ReviewBenchError("repeatability runs must use unique seeds")

    metric_summary = {}
    for name in _METRICS:
        values = [_finite_metric(metrics, name, directory) for directory, _, metrics in runs]
        metric_summary[name] = {
            "mean": round(statistics.mean(values), 6),
            "sample_sd": round(statistics.stdev(values), 6),
            "minimum": round(min(values), 6),
            "maximum": round(max(values), 6),
            "range": round(max(values) - min(values), 6),
            "run_values": [round(value, 6) for value in values],
        }

    span_detection_values = []
    family_detection_values = []
    for directory, _, metrics in runs:
        positive_rows = [row for row in metrics["per_case"] if row["kind"] == "positive"]
        span_detection_values.append(
            sum(row["source_span_hits"] > 0 for row in positive_rows) / len(positive_rows)
        )
        family_detection_values.append(
            sum(row["true_positives"] > 0 for row in positive_rows) / len(positive_rows)
        )
    metric_summary["positive_case_span_recall"] = {
        "mean": round(statistics.mean(span_detection_values), 6),
        "sample_sd": round(statistics.stdev(span_detection_values), 6),
        "minimum": round(min(span_detection_values), 6),
        "maximum": round(max(span_detection_values), 6),
        "range": round(max(span_detection_values) - min(span_detection_values), 6),
        "run_values": [round(value, 6) for value in span_detection_values],
    }
    metric_summary["positive_case_correct_family_recall"] = {
        "mean": round(statistics.mean(family_detection_values), 6),
        "sample_sd": round(statistics.stdev(family_detection_values), 6),
        "minimum": round(min(family_detection_values), 6),
        "maximum": round(max(family_detection_values), 6),
        "range": round(max(family_detection_values) - min(family_detection_values), 6),
        "run_values": [round(value, 6) for value in family_detection_values],
    }

    per_case = reference_metrics["per_case"]
    case_summaries = []
    for reference_case in per_case:
        case_id = reference_case["case_id"]
        records = [
            next(row for row in metrics["per_case"] if row["case_id"] == case_id)
            for _, _, metrics in runs
        ]
        alert_rate = sum(row["predicted_findings"] > 0 for row in records) / len(records)
        if reference_case["kind"] == "positive":
            detected_rate = sum(
                row.get("source_span_hits", 0) > 0 for row in records
            ) / len(records)
            family_detected_rate = sum(row["true_positives"] > 0 for row in records) / len(records)
        else:
            detected_rate = None
            family_detected_rate = None
        finding_counts = [
            {
                "seed": run["seed"],
                "predicted_findings": row["predicted_findings"],
                "true_positives": row["true_positives"],
                "false_positives": row["false_positives"],
                "false_negatives": row["false_negatives"],
                "source_span_hits": row["source_span_hits"],
            }
            for (_, run, _), row in zip(runs, records, strict=True)
        ]
        case_summaries.append({
            "case_id": case_id,
            "kind": reference_case["kind"],
            "alert_rate": round(alert_rate, 6),
            "positive_detection_rate": (
                round(detected_rate, 6) if detected_rate is not None else None
            ),
            "positive_family_detection_rate": (
                round(family_detected_rate, 6) if family_detected_rate is not None else None
            ),
            "finding_counts_by_seed": finding_counts,
        })

    return {
        "schema_version": 1,
        "method": "descriptive repeated-run variability",
        "run_count": len(runs),
        "seeds": seeds,
        "configuration": {
            **{field: reference_run[field] for field in _CONFIG_FIELDS},
            "answer_key_sha256": reference_metrics["answer_key_sha256"],
        },
        "metrics": metric_summary,
        "per_case": case_summaries,
        "limits": [
            "Run-level statistics describe only the supplied seeds and fixed benchmark cases.",
            "They are not confidence intervals, and they do not measure production variability.",
            "Repeated calls can share model, prompt, hardware, and benchmark biases.",
        ],
    }


def _validate_cases(
    reference: dict[str, Any], candidate: dict[str, Any], reference_path: Path, candidate_path: Path
) -> None:
    reference_cases = reference.get("per_case")
    candidate_cases = candidate.get("per_case")
    if not isinstance(reference_cases, list) or not isinstance(candidate_cases, list):
        raise ReviewBenchError("repeatability metrics need per_case records")
    def index(rows: list[Any], path: Path) -> dict[str, dict[str, Any]]:
        result = {}
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("case_id"), str):
                raise ReviewBenchError(f"invalid per_case record: {path}")
            if row["case_id"] in result:
                raise ReviewBenchError(f"duplicate per_case ID: {path}")
            if row.get("kind") not in {"positive", "negative_control"}:
                raise ReviewBenchError(f"invalid per_case kind: {path}")
            for field in (
                "gold_findings",
                "predicted_findings",
                "true_positives",
                "false_positives",
                "false_negatives",
                "source_span_hits",
            ):
                value = row.get(field)
                if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                    raise ReviewBenchError(f"invalid per_case {field}: {path}")
            result[row["case_id"]] = row
            if row["predicted_findings"] != row["true_positives"] + row["false_positives"]:
                raise ReviewBenchError(f"inconsistent predicted finding counts: {path}")
            if row["gold_findings"] != row["true_positives"] + row["false_negatives"]:
                raise ReviewBenchError(f"inconsistent gold finding counts: {path}")
            if (
                row["source_span_hits"] > row["predicted_findings"]
                or row["source_span_hits"] > row["gold_findings"]
            ):
                raise ReviewBenchError(f"invalid per_case source_span_hits: {path}")
        return result
    left = index(reference_cases, reference_path)
    right = index(candidate_cases, candidate_path)
    if left.keys() != right.keys():
        raise ReviewBenchError("repeatability runs must contain the same case IDs")
    if not left or not any(row["kind"] == "positive" for row in left.values()):
        raise ReviewBenchError("repeatability metrics need positive cases")
    if not any(row["kind"] == "negative_control" for row in left.values()):
        raise ReviewBenchError("repeatability metrics need negative controls")
    if any(
        left[key]["kind"] != right[key]["kind"]
        or left[key]["gold_findings"] != right[key]["gold_findings"]
        for key in left
    ):
        raise ReviewBenchError("repeatability case definitions differ")
