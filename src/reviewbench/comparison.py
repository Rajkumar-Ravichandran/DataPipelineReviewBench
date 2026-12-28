"""Compare saved ReviewBench runs with a paired, stratified case bootstrap."""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

from reviewbench.core import DEFECTS, ReviewBenchError


def _load_metrics(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ReviewBenchError(f"cannot read run metrics: {path}") from exc
    if not isinstance(value, dict):
        raise ReviewBenchError(f"run metrics must be a JSON object: {path}")
    return value


def _case_rows(metrics: dict[str, Any]) -> dict[str, dict[str, Any]]:
    rows = metrics.get("per_case")
    if not isinstance(rows, list) or not rows:
        raise ReviewBenchError("run metrics need non-empty per_case records")
    result: dict[str, dict[str, Any]] = {}
    required = {
        "case_id", "kind", "gold_findings", "predicted_findings",
        "true_positives", "false_positives", "false_negatives", "source_span_hits",
    }
    for row in rows:
        if not isinstance(row, dict) or not required.issubset(row):
            raise ReviewBenchError("per_case record is invalid")
        case_id = row["case_id"]
        if not isinstance(case_id, str) or not case_id or case_id in result:
            raise ReviewBenchError("per_case IDs must be unique non-empty strings")
        if not isinstance(row["kind"], str) or row["kind"] not in {"positive", "negative_control"}:
            raise ReviewBenchError("per_case kind is invalid")
        for field in required - {"case_id", "kind"}:
            value = row[field]
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ReviewBenchError(f"per_case {field} must be a non-negative integer")
        if row["kind"] == "positive" and row["gold_findings"] == 0:
            raise ReviewBenchError("positive per_case records need gold findings")
        if row["kind"] == "negative_control" and row["gold_findings"] != 0:
            raise ReviewBenchError("negative-control per_case records cannot have gold findings")
        if row["source_span_hits"] > row["predicted_findings"] or row["source_span_hits"] > row["gold_findings"]:
            raise ReviewBenchError(
                "per_case source_span_hits cannot exceed prediction or gold finding counts"
            )
        if row["kind"] == "negative_control" and (
            row["true_positives"] != 0
            or row["false_negatives"] != 0
        ):
            raise ReviewBenchError(
                "negative-control per_case records cannot have true positives or false negatives"
            )
        if row["predicted_findings"] != row["true_positives"] + row["false_positives"]:
            raise ReviewBenchError("per_case prediction counts are inconsistent")
        if row["gold_findings"] != row["true_positives"] + row["false_negatives"]:
            raise ReviewBenchError("per_case gold counts are inconsistent")
        result[case_id] = row
    if not any(row["kind"] == "positive" for row in result.values()):
        raise ReviewBenchError("run metrics need at least one positive case")
    if not any(row["kind"] == "negative_control" for row in result.values()):
        raise ReviewBenchError("run metrics need at least one negative control")
    _validate_aggregate_counts(metrics, result.values())
    confidence_presence = ["confidence_outcomes" in row for row in result.values()]
    if any(confidence_presence) and not all(confidence_presence):
        raise ReviewBenchError("confidence outcomes must be present for every case or none")
    family_presence = ["confidence_outcomes_by_defect" in row for row in result.values()]
    if any(family_presence) and not all(family_presence):
        raise ReviewBenchError(
            "per-defect confidence outcomes must be present for every case or none"
        )
    for row in result.values():
        if "confidence_outcomes_by_defect" in row and "confidence_outcomes" not in row:
            raise ReviewBenchError(
                "per-defect confidence outcomes require overall confidence outcomes"
            )
        if "confidence_outcomes" not in row:
            continue
        outcomes = row["confidence_outcomes"]
        if not isinstance(outcomes, list):
            raise ReviewBenchError("per_case confidence_outcomes must be a list")
        if len(outcomes) > row["predicted_findings"]:
            raise ReviewBenchError("per_case confidence outcomes exceed predicted findings")
        for outcome in outcomes:
            if not isinstance(outcome, dict):
                raise ReviewBenchError("per_case confidence outcome is invalid")
            confidence = outcome.get("confidence")
            if (
                isinstance(confidence, bool)
                or not isinstance(confidence, (int, float))
                or not 0 <= confidence <= 1
                or not isinstance(outcome.get("correct"), bool)
            ):
                raise ReviewBenchError("per_case confidence outcome is invalid")
        if "confidence_outcomes_by_defect" not in row:
            continue
        grouped = row["confidence_outcomes_by_defect"]
        if not isinstance(grouped, dict):
            raise ReviewBenchError("per_case confidence_outcomes_by_defect must be an object")
        flattened: list[tuple[float, bool]] = []
        for defect, defect_outcomes in grouped.items():
            if defect not in DEFECTS:
                raise ReviewBenchError("per_case confidence outcome has an unknown defect")
            if not isinstance(defect_outcomes, list):
                raise ReviewBenchError("per-defect confidence outcomes must be lists")
            for outcome in defect_outcomes:
                if not isinstance(outcome, dict):
                    raise ReviewBenchError("per-defect confidence outcome is invalid")
                confidence = outcome.get("confidence")
                correct = outcome.get("correct")
                if (
                    isinstance(confidence, bool)
                    or not isinstance(confidence, (int, float))
                    or not 0 <= confidence <= 1
                    or not isinstance(correct, bool)
                ):
                    raise ReviewBenchError("per-defect confidence outcome is invalid")
                flattened.append((float(confidence), correct))
        overall = [
            (float(outcome["confidence"]), outcome["correct"])
            for outcome in row["confidence_outcomes"]
        ]
        if sorted(flattened) != sorted(overall):
            raise ReviewBenchError(
                "per-defect confidence outcomes do not match overall confidence outcomes"
            )
    return result


def _validate_aggregate_counts(
    metrics: dict[str, Any], rows: Any
) -> None:
    """Reject run reports whose top-level counts disagree with per-case evidence."""
    totals = {
        "true_positives": sum(row["true_positives"] for row in rows),
        "false_positives": sum(row["false_positives"] for row in rows),
        "false_negatives": sum(row["false_negatives"] for row in rows),
    }
    for metric, total in totals.items():
        value = metrics.get(metric)
        if isinstance(value, bool) or not isinstance(value, int) or value != total:
            raise ReviewBenchError(
                f"run {metric} does not match per_case records"
            )


def _aggregate(rows: list[dict[str, Any]]) -> dict[str, float | None]:
    true_positives = sum(row["true_positives"] for row in rows)
    false_positives = sum(row["false_positives"] for row in rows)
    false_negatives = sum(row["false_negatives"] for row in rows)
    precision = true_positives / (true_positives + false_positives) if true_positives + false_positives else 0.0
    recall = true_positives / (true_positives + false_negatives) if true_positives + false_negatives else 0.0
    f1 = (
        2 * true_positives / (2 * true_positives + false_positives + false_negatives)
        if 2 * true_positives + false_positives + false_negatives else 0.0
    )
    controls = [row for row in rows if row["kind"] == "negative_control"]
    alert_rate = sum(row["predicted_findings"] > 0 for row in controls) / len(controls)
    positives = [row for row in rows if row["kind"] == "positive"]
    span_recall = sum(row["source_span_hits"] > 0 for row in positives) / len(positives)
    family_correct_rate = sum(row["true_positives"] > 0 for row in positives) / len(positives)
    scores: dict[str, float | None] = {
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "positive_case_span_recall": span_recall,
        "positive_case_correct_family_recall": family_correct_rate,
        "negative_control_alert_rate": alert_rate,
    }
    if rows and all("confidence_outcomes" in row for row in rows):
        outcomes = [outcome for row in rows for outcome in row["confidence_outcomes"]]
        scores["confidence_brier_score"] = (
            sum((outcome["confidence"] - float(outcome["correct"])) ** 2 for outcome in outcomes)
            / len(outcomes)
            if outcomes
            else None
        )
    return scores


def _family_outcomes(rows: list[dict[str, Any]], defect: str) -> list[dict[str, Any]]:
    return [
        outcome
        for row in rows
        for outcome in row.get("confidence_outcomes_by_defect", {}).get(defect, [])
    ]


def _brier_score(outcomes: list[dict[str, Any]]) -> float | None:
    if not outcomes:
        return None
    return sum(
        (outcome["confidence"] - float(outcome["correct"])) ** 2
        for outcome in outcomes
    ) / len(outcomes)


def _percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def compare_run_metrics(
    baseline_path: str | Path,
    candidate_path: str | Path,
    *,
    draws: int = 10_000,
    seed: int = 42,
) -> dict[str, Any]:
    """Compare same-case runs; resample cases within positive and control strata."""
    if isinstance(draws, bool) or not isinstance(draws, int) or draws < 100:
        raise ReviewBenchError("bootstrap draws must be an integer of at least 100")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ReviewBenchError("bootstrap seed must be an integer")

    baseline = _load_metrics(Path(baseline_path))
    candidate = _load_metrics(Path(candidate_path))
    protocol_version = baseline.get("protocol_version")
    candidate_protocol_version = candidate.get("protocol_version")
    if (
        isinstance(protocol_version, bool)
        or not isinstance(protocol_version, int)
        or isinstance(candidate_protocol_version, bool)
        or not isinstance(candidate_protocol_version, int)
        or protocol_version != candidate_protocol_version
    ):
        raise ReviewBenchError("run protocol versions do not match")
    challenge_hash = baseline.get("challenge_sha256")
    answer_key_hash = baseline.get("answer_key_sha256")
    if (
        not isinstance(challenge_hash, str)
        or not challenge_hash
        or challenge_hash != candidate.get("challenge_sha256")
    ):
        raise ReviewBenchError("runs do not use the same challenge")
    if (
        not isinstance(answer_key_hash, str)
        or not answer_key_hash
        or answer_key_hash != candidate.get("answer_key_sha256")
    ):
        raise ReviewBenchError("runs do not use the same answer key")

    base_cases = _case_rows(baseline)
    candidate_cases = _case_rows(candidate)
    if base_cases.keys() != candidate_cases.keys():
        raise ReviewBenchError("runs do not contain the same case IDs")
    if (
        isinstance(baseline.get("case_count"), bool)
        or isinstance(candidate.get("case_count"), bool)
        or not isinstance(baseline.get("case_count"), int)
        or not isinstance(candidate.get("case_count"), int)
        or baseline.get("case_count") != len(base_cases)
        or candidate.get("case_count") != len(candidate_cases)
    ):
        raise ReviewBenchError("run case_count does not match per_case records")
    for case_id, base_row in base_cases.items():
        other = candidate_cases[case_id]
        if (
            base_row["kind"] != other["kind"]
            or base_row["gold_findings"] != other["gold_findings"]
        ):
            raise ReviewBenchError(f"case definition differs between runs: {case_id}")
    baseline_has_confidence = all("confidence_outcomes" in row for row in base_cases.values())
    candidate_has_confidence = all("confidence_outcomes" in row for row in candidate_cases.values())
    if baseline_has_confidence != candidate_has_confidence:
        raise ReviewBenchError("confidence evidence is present in only one run")
    baseline_has_family_confidence = all(
        "confidence_outcomes_by_defect" in row for row in base_cases.values()
    )
    candidate_has_family_confidence = all(
        "confidence_outcomes_by_defect" in row for row in candidate_cases.values()
    )
    family_confidence_available = (
        baseline_has_family_confidence and candidate_has_family_confidence
    )

    case_ids = sorted(base_cases)
    strata = {
        kind: [case_id for case_id in case_ids if base_cases[case_id]["kind"] == kind]
        for kind in ("positive", "negative_control")
    }
    base_rows = [base_cases[case_id] for case_id in case_ids]
    candidate_rows = [candidate_cases[case_id] for case_id in case_ids]
    baseline_scores = _aggregate(base_rows)
    candidate_scores = _aggregate(candidate_rows)

    rng = random.Random(seed)
    differences = {metric: [] for metric in baseline_scores if metric != "confidence_brier_score"}
    confidence_differences: list[float] = []
    family_names = sorted({
        defect
        for cases in (base_cases, candidate_cases)
        for row in cases.values()
        for defect, outcomes in row.get("confidence_outcomes_by_defect", {}).items()
        if outcomes
    }) if family_confidence_available else []
    family_differences: dict[str, list[float]] = {defect: [] for defect in family_names}
    for _ in range(draws):
        sampled_ids = [
            rng.choice(strata[kind])
            for kind in ("positive", "negative_control")
            for _ in strata[kind]
        ]
        sampled_base = [base_cases[case_id] for case_id in sampled_ids]
        sampled_candidate = [candidate_cases[case_id] for case_id in sampled_ids]
        sampled_baseline_scores = _aggregate(sampled_base)
        sampled_candidate_scores = _aggregate(sampled_candidate)
        for metric, values in differences.items():
            values.append(
                sampled_candidate_scores[metric] - sampled_baseline_scores[metric]
            )
        if baseline_has_confidence:
            baseline_brier = sampled_baseline_scores["confidence_brier_score"]
            candidate_brier = sampled_candidate_scores["confidence_brier_score"]
            if baseline_brier is not None and candidate_brier is not None:
                confidence_differences.append(candidate_brier - baseline_brier)
        for defect in family_names:
            baseline_family_brier = _brier_score(_family_outcomes(sampled_base, defect))
            candidate_family_brier = _brier_score(_family_outcomes(sampled_candidate, defect))
            if baseline_family_brier is not None and candidate_family_brier is not None:
                family_differences[defect].append(
                    candidate_family_brier - baseline_family_brier
                )

    def interval(values: list[float]) -> dict[str, float]:
        return {
            "lower": round(_percentile(values, 0.025), 6),
            "upper": round(_percentile(values, 0.975), 6),
        }

    interval_values = dict(differences)
    if baseline_has_confidence and len(confidence_differences) >= 100:
        interval_values["confidence_brier_score"] = confidence_differences
    family_size = len(interval_values)
    family_draws = min((len(values) for values in interval_values.values()), default=0)
    expected_tail_draws = family_draws * 0.05 / (2 * family_size) if family_size else 0.0
    selection_adjustment: dict[str, Any] = {
        "method": "Bonferroni-corrected paired stratified case-bootstrap percentiles",
        "familywise_confidence_level": 0.95,
        "comparison_count": family_size,
        "minimum_expected_tail_draws": 10,
    }
    if family_size < 2:
        selection_adjustment.update(
            status="not_needed",
            reason="fewer than two metrics have evaluable intervals",
        )
    elif expected_tail_draws < 10:
        selection_adjustment.update(
            status="insufficient_resamples",
            expected_tail_draws=round(expected_tail_draws, 6),
            reason="increase --bootstrap to estimate adjusted interval tails",
        )
    else:
        confidence_level = 1 - 0.05 / family_size
        tail_probability = (1 - confidence_level) / 2
        selection_adjustment.update(
            status="evaluated",
            expected_tail_draws=round(expected_tail_draws, 6),
            intervals={
                f"{metric}_difference": {
                    "lower": round(_percentile(values, tail_probability), 6),
                    "upper": round(_percentile(values, 1 - tail_probability), 6),
                }
                for metric, values in interval_values.items()
            },
        )

    result: dict[str, Any] = {
        "schema_version": 1,
        "method": "paired stratified case bootstrap percentile interval",
        "challenge_sha256": baseline["challenge_sha256"],
        "answer_key_sha256": baseline["answer_key_sha256"],
        "case_count": len(case_ids),
        "strata_counts": {kind: len(ids) for kind, ids in strata.items()},
        "draws": draws,
        "seed": seed,
        "baseline": {
            metric: round(value, 6) if value is not None else None
            for metric, value in baseline_scores.items()
        },
        "candidate": {
            metric: round(value, 6) if value is not None else None
            for metric, value in candidate_scores.items()
        },
        "candidate_minus_baseline": {
            metric: round(candidate_scores[metric] - baseline_scores[metric], 6)
            for metric in differences
        },
        "paired_bootstrap_95_percent_interval": {
            f"{metric}_difference": interval(values)
            for metric, values in differences.items()
        },
        "selection_adjustment": selection_adjustment,
        "limits": [
            "Intervals resample benchmark cases within positive and negative-control strata.",
            ("Intervals describe case-sampling sensitivity only; they do not measure "
             "model-run variability."),
            "The synthetic benchmark cases are not a random sample of production reviews.",
        ],
    }
    if baseline_has_confidence:
        baseline_brier = baseline_scores["confidence_brier_score"]
        candidate_brier = candidate_scores["confidence_brier_score"]
        result["baseline"]["confidence_brier_score"] = (
            round(baseline_brier, 6) if baseline_brier is not None else None
        )
        result["candidate"]["confidence_brier_score"] = (
            round(candidate_brier, 6) if candidate_brier is not None else None
        )
        if baseline_brier is not None and candidate_brier is not None:
            result["candidate_minus_baseline"]["confidence_brier_score"] = round(
                candidate_brier - baseline_brier, 6
            )
        result["paired_bootstrap_95_percent_interval"]["confidence_brier_score_difference"] = (
            interval(confidence_differences) if len(confidence_differences) >= 100 else None
        )
        result["confidence_brier_valid_draws"] = len(confidence_differences)
    if not family_confidence_available:
        result["by_defect_confidence"] = {
            "status": "unavailable_legacy_reports",
            "reason": (
                "rescore both runs with a version that records per-case confidence by predicted defect"
            ),
            "families": {},
        }
    else:
        family_reports: dict[str, dict[str, Any]] = {}
        evaluable_families = [
            defect for defect in family_names if len(family_differences[defect]) >= 100
        ]
        adjusted_family_size = len(evaluable_families)
        adjusted_tail_draws = min(
            (
                len(family_differences[defect]) * 0.05 / (2 * adjusted_family_size)
                for defect in evaluable_families
            ),
            default=0.0,
        )
        adjusted_status = (
            "not_needed" if adjusted_family_size < 2
            else "insufficient_resamples" if adjusted_tail_draws < 10
            else "evaluated"
        )
        adjusted_tail_probability = (
            0.05 / (2 * adjusted_family_size) if adjusted_family_size else 0.025
        )
        for defect in family_names:
            baseline_outcomes = _family_outcomes(base_rows, defect)
            candidate_outcomes = _family_outcomes(candidate_rows, defect)
            baseline_family_brier = _brier_score(baseline_outcomes)
            candidate_family_brier = _brier_score(candidate_outcomes)
            valid_draws = len(family_differences[defect])
            pointwise_interval = (
                interval(family_differences[defect]) if valid_draws >= 100 else None
            )
            adjusted_interval = (
                {
                    "lower": round(
                        _percentile(family_differences[defect], adjusted_tail_probability), 6
                    ),
                    "upper": round(
                        _percentile(family_differences[defect], 1 - adjusted_tail_probability), 6
                    ),
                }
                if adjusted_status in {"evaluated", "not_needed"} and valid_draws >= 100
                else None
            )
            status = (
                "no_baseline_predictions" if baseline_family_brier is None
                else "no_candidate_predictions" if candidate_family_brier is None
                else "insufficient_valid_draws" if valid_draws < 100
                else "evaluated"
            )
            family_reports[defect] = {
                "baseline_case_count": sum(
                    bool(row.get("confidence_outcomes_by_defect", {}).get(defect))
                    for row in base_rows
                ),
                "candidate_case_count": sum(
                    bool(row.get("confidence_outcomes_by_defect", {}).get(defect))
                    for row in candidate_rows
                ),
                "baseline_prediction_count": len(baseline_outcomes),
                "candidate_prediction_count": len(candidate_outcomes),
                "baseline_brier_score": (
                    round(baseline_family_brier, 6)
                    if baseline_family_brier is not None else None
                ),
                "candidate_brier_score": (
                    round(candidate_family_brier, 6)
                    if candidate_family_brier is not None else None
                ),
                "candidate_minus_baseline_brier_score": (
                    round(candidate_family_brier - baseline_family_brier, 6)
                    if baseline_family_brier is not None and candidate_family_brier is not None
                    else None
                ),
                "valid_draws": valid_draws,
                "pointwise_95_percent_interval": pointwise_interval,
                "bonferroni_adjusted_95_percent_interval": adjusted_interval,
                "status": status,
            }
        result["by_defect_confidence"] = {
            "status": "available" if family_reports else "no_scored_findings",
            "method": "paired stratified case bootstrap; findings stay clustered by case",
            "minimum_valid_draws": 100,
            "selection_adjustment": {
                "method": "Bonferroni correction across evaluable defect-family Brier differences",
                "familywise_confidence_level": 0.95,
                "comparison_count": adjusted_family_size,
                "minimum_expected_tail_draws": 10,
                "status": adjusted_status,
                "expected_tail_draws": round(adjusted_tail_draws, 6),
            },
            "families": family_reports,
        }
    return result
