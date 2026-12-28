"""Compare two prompt variants across paired local-model seeds."""

from __future__ import annotations

import hashlib
import json
import math
import random
from pathlib import Path
from typing import Any

from reviewbench.comparison import _aggregate, _case_rows, _percentile
from reviewbench.core import LIFECYCLE_STAGES, ReviewBenchError, _load_answer_key

_SHARED_FIELDS = (
    "benchmark",
    "benchmark_version",
    "catalog_version",
    "protocol_version",
    "challenge_sha256",
    "model_name",
    "model_id",
    "ollama_version",
    "temperature",
    "thinking",
    "endpoint_scope",
    "case_count",
    "context_case_count",
)
_METRICS = (
    "precision",
    "recall",
    "f1",
    "positive_case_span_recall",
    "positive_case_correct_family_recall",
    "negative_control_alert_rate",
    "confidence_brier_score",
)


def _read_object(path: Path) -> dict[str, Any]:
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ReviewBenchError(f"cannot read replicate input: {path}") from exc
    if not isinstance(result, dict):
        raise ReviewBenchError(f"replicate input must be a JSON object: {path}")
    return result


def _load_runs(directories: list[str | Path], label: str) -> list[dict[str, Any]]:
    runs = []
    for item in directories:
        directory = Path(item)
        metadata = _read_object(directory / "run.json")
        metrics = _read_object(directory / "metrics.json")
        cases = _case_rows(metrics)
        if metrics.get("case_count") != len(cases):
            raise ReviewBenchError(f"run case_count does not match per_case records: {directory}")
        answer_hash = metrics.get("answer_key_sha256")
        if not isinstance(answer_hash, str) or not answer_hash:
            raise ReviewBenchError(f"run needs an answer-key hash: {directory}")
        missing = [field for field in _SHARED_FIELDS if metadata.get(field) is None]
        if missing:
            raise ReviewBenchError(
                f"run metadata is missing required fields {', '.join(missing)}: {directory}"
            )
        string_fields = (
            "benchmark",
            "benchmark_version",
            "catalog_version",
            "challenge_sha256",
            "model_name",
            "model_id",
            "ollama_version",
            "endpoint_scope",
        )
        for field in string_fields:
            if not isinstance(metadata[field], str) or not metadata[field]:
                raise ReviewBenchError(f"run metadata needs a valid {field}: {directory}")
        for field in ("protocol_version", "case_count", "context_case_count"):
            value = metadata[field]
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or value < 0
                or (field == "case_count" and value == 0)
            ):
                raise ReviewBenchError(f"run metadata needs a valid {field}: {directory}")
        if not isinstance(metadata["thinking"], bool):
            raise ReviewBenchError(f"run metadata needs a boolean thinking setting: {directory}")
        temperature = metadata["temperature"]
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
            raise ReviewBenchError(
                f"run metadata needs a finite non-negative temperature: {directory}"
            )
        seed = metadata.get("seed")
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise ReviewBenchError(f"{label} run needs an integer seed: {directory}")
        if metadata.get("protocol_version") != metrics.get("protocol_version"):
            raise ReviewBenchError(f"run and metrics protocol versions differ: {directory}")
        if metadata.get("challenge_sha256") != metrics.get("challenge_sha256"):
            raise ReviewBenchError(f"run and metrics challenge hashes differ: {directory}")
        prompt_hash = metadata.get("prompt_template_sha256")
        if not isinstance(prompt_hash, str) or not prompt_hash:
            raise ReviewBenchError(f"run needs a prompt hash: {directory}")
        runs.append({
            "directory": directory,
            "metadata": metadata,
            "metrics": metrics,
            "cases": cases,
            "seed": seed,
            "scores": _aggregate([cases[key] for key in sorted(cases)]),
        })
    if len(runs) < 2:
        raise ReviewBenchError(f"{label} needs at least two repeated runs")
    seeds = [run["seed"] for run in runs]
    if len(set(seeds)) != len(seeds):
        raise ReviewBenchError(f"{label} runs must have unique seeds")
    return sorted(runs, key=lambda run: run["seed"])


def _case_diagnostics(
    baseline: list[dict[str, Any]], candidate: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Summarize paired outcomes for each fixed case without case-level inference."""
    diagnostics = []
    case_ids = sorted(baseline[0]["cases"])
    for case_id in case_ids:
        base_rows = [run["cases"][case_id] for run in baseline]
        candidate_rows = [run["cases"][case_id] for run in candidate]
        kind = base_rows[0]["kind"]
        base_tp = [row["true_positives"] for row in base_rows]
        candidate_tp = [row["true_positives"] for row in candidate_rows]
        base_fp = [row["false_positives"] for row in base_rows]
        candidate_fp = [row["false_positives"] for row in candidate_rows]
        base_fn = [row["false_negatives"] for row in base_rows]
        candidate_fn = [row["false_negatives"] for row in candidate_rows]
        paired = list(zip(base_rows, candidate_rows, strict=True))
        entry: dict[str, Any] = {
            "case_id": case_id,
            "kind": kind,
            "gold_findings": base_rows[0]["gold_findings"],
            "baseline_mean": {
                "true_positives": round(sum(base_tp) / len(base_tp), 6),
                "false_positives": round(sum(base_fp) / len(base_fp), 6),
                "false_negatives": round(sum(base_fn) / len(base_fn), 6),
            },
            "candidate_mean": {
                "true_positives": round(sum(candidate_tp) / len(candidate_tp), 6),
                "false_positives": round(sum(candidate_fp) / len(candidate_fp), 6),
                "false_negatives": round(sum(candidate_fn) / len(candidate_fn), 6),
            },
            "candidate_minus_baseline_mean": {
                "true_positives": round(
                    (sum(candidate_tp) - sum(base_tp)) / len(base_tp), 6
                ),
                "false_positives": round(
                    (sum(candidate_fp) - sum(base_fp)) / len(base_fp), 6
                ),
                "false_negatives": round(
                    (sum(candidate_fn) - sum(base_fn)) / len(base_fn), 6
                ),
            },
        }
        if "lifecycle_stage" in base_rows[0]:
            entry["lifecycle_stage"] = base_rows[0]["lifecycle_stage"]
        if kind == "positive":
            entry["candidate_tp_outcomes"] = {
                "better_seed_count": sum(
                    cand["true_positives"] > base["true_positives"] for base, cand in paired
                ),
                "equal_seed_count": sum(
                    cand["true_positives"] == base["true_positives"] for base, cand in paired
                ),
                "worse_seed_count": sum(
                    cand["true_positives"] < base["true_positives"] for base, cand in paired
                ),
            }
        else:
            base_alerts = [row["predicted_findings"] > 0 for row in base_rows]
            candidate_alerts = [row["predicted_findings"] > 0 for row in candidate_rows]
            entry["negative_control_alert_rate"] = {
                "baseline": round(sum(base_alerts) / len(base_alerts), 6),
                "candidate": round(sum(candidate_alerts) / len(candidate_alerts), 6),
                "candidate_fewer_alerts_seed_count": sum(
                    base and not cand
                    for base, cand in zip(base_alerts, candidate_alerts, strict=True)
                ),
                "candidate_equal_alerts_seed_count": sum(
                    base == cand
                    for base, cand in zip(base_alerts, candidate_alerts, strict=True)
                ),
                "candidate_more_alerts_seed_count": sum(
                    not base and cand
                    for base, cand in zip(base_alerts, candidate_alerts, strict=True)
                ),
            }
        diagnostics.append(entry)
    return diagnostics


def _stage_metrics(rows: list[dict[str, Any]]) -> dict[str, float | None]:
    """Aggregate one lifecycle stage without inventing empty-group rates."""
    true_positives = sum(row["true_positives"] for row in rows)
    false_positives = sum(row["false_positives"] for row in rows)
    false_negatives = sum(row["false_negatives"] for row in rows)
    positives = [row for row in rows if row["kind"] == "positive"]
    controls = [row for row in rows if row["kind"] == "negative_control"]
    precision = (
        true_positives / (true_positives + false_positives)
        if true_positives + false_positives
        else 0.0
    )
    recall = (
        true_positives / (true_positives + false_negatives)
        if positives
        else None
    )
    f1 = (
        2 * precision * recall / (precision + recall)
        if recall is not None and precision + recall
        else 0.0 if recall is not None else None
    )
    outcomes = [
        outcome
        for row in rows
        for outcome in row.get("confidence_outcomes", [])
    ]
    return {
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "positive_case_span_recall": (
            sum(row["source_span_hits"] > 0 for row in positives) / len(positives)
            if positives
            else None
        ),
        "positive_case_correct_family_recall": (
            sum(row["true_positives"] > 0 for row in positives) / len(positives)
            if positives
            else None
        ),
        "negative_control_alert_rate": (
            sum(row["predicted_findings"] > 0 for row in controls) / len(controls)
            if controls
            else None
        ),
        "confidence_brier_score": (
            sum((item["confidence"] - float(item["correct"])) ** 2 for item in outcomes)
            / len(outcomes)
            if outcomes
            else None
        ),
    }


def _lifecycle_stage_report(
    baseline: list[dict[str, Any]],
    candidate: list[dict[str, Any]],
    *,
    draws: int,
    seed: int,
    answer_key_path: str | Path | None,
) -> dict[str, Any]:
    runs = baseline + candidate
    all_rows = [row for run in runs for row in run["cases"].values()]
    labels_present = ["lifecycle_stage" in row for row in all_rows]
    if not any(labels_present):
        return {
            "status": "unavailable",
            "reason": "per-case metrics do not include lifecycle_stage labels",
            "stages": {},
        }
    if not all(labels_present):
        raise ReviewBenchError(
            "lifecycle_stage must be present on every per_case record or none"
        )

    for run in runs:
        for case_id, row in run["cases"].items():
            stage = row["lifecycle_stage"]
            if not isinstance(stage, str) or stage not in LIFECYCLE_STAGES:
                raise ReviewBenchError(f"per_case lifecycle_stage is invalid: {case_id}")
    if answer_key_path is None:
        return {
            "status": "unverified",
            "reason": "provide the answer key to verify per-case lifecycle_stage labels",
            "stages": {},
        }

    expected_case_ids = set(baseline[0]["cases"])
    try:
        answer_key_bytes = Path(answer_key_path).read_bytes()
    except OSError as exc:
        raise ReviewBenchError(f"cannot read lifecycle answer key: {answer_key_path}") from exc
    answer_key_hash = hashlib.sha256(answer_key_bytes).hexdigest()
    if any(
        run["metrics"].get("answer_key_sha256") != answer_key_hash
        for run in runs
    ):
        raise ReviewBenchError(
            "lifecycle answer key does not match the hash saved in every run"
        )
    answer_rows = _load_answer_key(Path(answer_key_path), expected_case_ids)
    reference_stages = {
        case_id: answer_rows[case_id]["lifecycle_stage"]
        for case_id in expected_case_ids
    }
    for run in runs:
        for case_id, stage in reference_stages.items():
            case = run["cases"][case_id]
            answer = answer_rows[case_id]
            if case.get("lifecycle_stage") != stage:
                raise ReviewBenchError(
                    f"per_case lifecycle_stage does not match the answer key or paired runs: {case_id}"
                )
            if (
                case["kind"] != answer["kind"]
                or case["gold_findings"] != len(answer["findings"])
            ):
                raise ReviewBenchError(
                    f"per_case kind or gold_findings does not match the answer key: {case_id}"
                )

    rng = random.Random(seed)
    stage_reports: dict[str, Any] = {}
    for stage in sorted(set(reference_stages.values())):
        baseline_scores = [
            _stage_metrics([
                row
                for row in run["cases"].values()
                if row["lifecycle_stage"] == stage
            ])
            for run in baseline
        ]
        candidate_scores = [
            _stage_metrics([
                row
                for row in run["cases"].values()
                if row["lifecycle_stage"] == stage
            ])
            for run in candidate
        ]
        available = [
            metric
            for metric in _METRICS
            if all(
                isinstance(scores.get(metric), (int, float))
                and not isinstance(scores.get(metric), bool)
                and math.isfinite(float(scores[metric]))
                for scores in baseline_scores + candidate_scores
            )
        ]
        differences = {
            metric: [
                float(candidate_scores[index][metric]) - float(baseline_scores[index][metric])
                for index in range(len(baseline))
            ]
            for metric in available
        }
        intervals: dict[str, dict[str, float]] = {}
        if len(baseline) >= 5:
            samples = {metric: [] for metric in available}
            for _ in range(draws):
                indices = [rng.randrange(len(baseline)) for _ in baseline]
                for metric in available:
                    values = [differences[metric][index] for index in indices]
                    samples[metric].append(sum(values) / len(values))
            intervals = {
                metric: {
                    "lower": round(_percentile(values, 0.025), 6),
                    "upper": round(_percentile(values, 0.975), 6),
                }
                for metric, values in samples.items()
            }

        rows = [
            row for row in baseline[0]["cases"].values()
            if row["lifecycle_stage"] == stage
        ]
        base_means = {
            metric: round(
                sum(float(scores[metric]) for scores in baseline_scores) / len(baseline_scores),
                6,
            )
            for metric in available
        }
        candidate_means = {
            metric: round(
                sum(float(scores[metric]) for scores in candidate_scores) / len(candidate_scores),
                6,
            )
            for metric in available
        }
        stage_reports[stage] = {
            "case_count": len(rows),
            "positive_case_count": sum(row["kind"] == "positive" for row in rows),
            "negative_control_count": sum(row["kind"] == "negative_control" for row in rows),
            "baseline_mean": base_means,
            "candidate_mean": candidate_means,
            "candidate_minus_baseline_mean": {
                metric: round(sum(values) / len(values), 6)
                for metric, values in differences.items()
            },
            "paired_seed_differences": {
                metric: [round(value, 6) for value in values]
                for metric, values in differences.items()
            },
            "paired_seed_bootstrap_95_percent_interval": intervals,
            "interval_status": (
                "evaluated" if intervals else "insufficient_replicates"
                if len(baseline) < 5 else "no_evaluable_metrics"
            ),
        }
    return {
        "status": "available",
        "method": "pointwise paired generation-seed bootstrap percentile intervals",
        "replicate_count": len(baseline),
        "draws": draws,
        "seed": seed,
        "intervals_are_adjusted_for_multiple_comparisons": False,
        "stages": stage_reports,
    }


def compare_replicates(
    baseline_dirs: list[str | Path],
    candidate_dirs: list[str | Path],
    *,
    draws: int = 10_000,
    seed: int = 42,
    answer_key_path: str | Path | None = None,
) -> dict[str, Any]:
    """Compare prompt variants with a paired bootstrap over generation seeds.

    Each bootstrap draw resamples paired seeds. It estimates run-to-run sensitivity on the
    fixed case suite and does not resample cases or support production-level claims.
    """
    if isinstance(draws, bool) or not isinstance(draws, int) or draws < 100:
        raise ReviewBenchError("bootstrap draws must be an integer of at least 100")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ReviewBenchError("bootstrap seed must be an integer")

    baseline = _load_runs(baseline_dirs, "baseline")
    candidate = _load_runs(candidate_dirs, "candidate")
    baseline_seeds = [run["seed"] for run in baseline]
    candidate_seeds = [run["seed"] for run in candidate]
    if baseline_seeds != candidate_seeds:
        raise ReviewBenchError("baseline and candidate must have the same paired seeds")

    first_base = baseline[0]
    first_candidate = candidate[0]
    for label, runs in (("baseline", baseline), ("candidate", candidate)):
        reference = runs[0]["metadata"]
        reference_cases = runs[0]["cases"]
        for run in runs:
            if any(
                run["metadata"].get(field) != reference.get(field)
                for field in _SHARED_FIELDS
            ):
                raise ReviewBenchError(f"{label} repeats use different run configurations")
            if (
                run["metadata"].get("prompt_template_sha256")
                != reference.get("prompt_template_sha256")
            ):
                raise ReviewBenchError(f"{label} repeats use different prompts")
            if (
                run["metrics"].get("answer_key_sha256")
                != runs[0]["metrics"].get("answer_key_sha256")
            ):
                raise ReviewBenchError(f"{label} repeats use different answer keys")
            if set(run["cases"]) != set(runs[0]["cases"]):
                raise ReviewBenchError(f"{label} repeats use different case IDs")
            if any(
                (
                    run["cases"][case_id]["kind"],
                    run["cases"][case_id]["gold_findings"],
                )
                != (
                    reference_cases[case_id]["kind"],
                    reference_cases[case_id]["gold_findings"],
                )
                for case_id in reference_cases
            ):
                raise ReviewBenchError(f"{label} repeats use different gold case definitions")
    for field in _SHARED_FIELDS:
        if first_base["metadata"].get(field) != first_candidate["metadata"].get(field):
            raise ReviewBenchError(f"baseline and candidate use different {field}")
    for field in ("challenge_sha256", "answer_key_sha256"):
        if first_base["metrics"].get(field) != first_candidate["metrics"].get(field):
            raise ReviewBenchError(f"baseline and candidate use different {field}")
    if set(first_base["cases"]) != set(first_candidate["cases"]):
        raise ReviewBenchError("baseline and candidate use different case IDs")
    if any(
        (
            first_base["cases"][case_id]["kind"],
            first_base["cases"][case_id]["gold_findings"],
        )
        != (
            first_candidate["cases"][case_id]["kind"],
            first_candidate["cases"][case_id]["gold_findings"],
        )
        for case_id in first_base["cases"]
    ):
        raise ReviewBenchError("baseline and candidate use different gold case definitions")

    available_metrics = []
    omitted_metrics = []
    for metric in _METRICS:
        values = [run["scores"].get(metric) for run in baseline + candidate]
        if all(
            not isinstance(value, bool)
            and isinstance(value, (int, float))
            and math.isfinite(float(value))
            for value in values
        ):
            available_metrics.append(metric)
        else:
            omitted_metrics.append(metric)

    baseline_means = {
        metric: sum(float(run["scores"][metric]) for run in baseline) / len(baseline)
        for metric in available_metrics
    }
    candidate_means = {
        metric: sum(float(run["scores"][metric]) for run in candidate) / len(candidate)
        for metric in available_metrics
    }
    seed_differences = {
        metric: [
            float(cand["scores"][metric]) - float(base["scores"][metric])
            for base, cand in zip(baseline, candidate, strict=True)
        ]
        for metric in available_metrics
    }
    rng = random.Random(seed)
    bootstrap_differences = {metric: [] for metric in available_metrics}
    sampled_seed_sets: set[tuple[int, ...]] = set()
    for _ in range(draws):
        indices = tuple(rng.randrange(len(baseline)) for _ in baseline)
        sampled_seed_sets.add(indices)
        for metric in available_metrics:
            sampled = [seed_differences[metric][index] for index in indices]
            bootstrap_differences[metric].append(sum(sampled) / len(sampled))

    intervals = (
        {
            metric: {
                "lower": round(_percentile(values, 0.025), 6),
                "upper": round(_percentile(values, 0.975), 6),
            }
            for metric, values in bootstrap_differences.items()
        }
        if len(baseline) >= 5
        else {}
    )
    family_size = len(bootstrap_differences)
    expected_tail_resamples = (
        len(sampled_seed_sets) * 0.05 / (2 * family_size) if family_size else 0.0
    )
    adjusted: dict[str, Any] = {
        "method": "Bonferroni-adjusted paired generation-seed bootstrap percentiles",
        "familywise_confidence_level": 0.95,
        "comparison_count": family_size,
        "minimum_replicates": 5,
        "minimum_expected_tail_resamples": 10,
        "expected_tail_seed_resamples": expected_tail_resamples,
        "distinct_seed_resamples": len(sampled_seed_sets),
    }
    if family_size < 2:
        adjusted["status"] = "not_required"
    elif len(baseline) < 5:
        adjusted["status"] = "insufficient_replicates"
    elif expected_tail_resamples < 10:
        adjusted["status"] = "insufficient_resamples"
    else:
        tail = 0.05 / (2 * family_size)
        adjusted["status"] = "evaluated"
        adjusted["intervals"] = {
            metric: {
                "lower": round(_percentile(values, tail), 6),
                "upper": round(_percentile(values, 1 - tail), 6),
            }
            for metric, values in bootstrap_differences.items()
        }

    lifecycle_stage_report = _lifecycle_stage_report(
        baseline,
        candidate,
        draws=draws,
        seed=seed,
        answer_key_path=answer_key_path,
    )
    limits = [
        "Intervals resample paired generation seeds on this fixed case suite.",
        "These intervals do not measure case-sampling uncertainty or production performance.",
        "Small replicate counts give coarse and unstable intervals.",
    ]
    if lifecycle_stage_report["status"] == "available":
        limits.append(
            "Lifecycle-stage intervals are pointwise and are not adjusted across stages or metrics."
        )

    return {
        "schema_version": 1,
        "method": "paired generation-seed bootstrap percentile intervals",
        "replicate_count": len(baseline),
        "seeds": baseline_seeds,
        "draws": draws,
        "seed": seed,
        "configuration": {
            field: first_base["metadata"].get(field) for field in _SHARED_FIELDS
        },
        "baseline_prompt_sha256": first_base["metadata"]["prompt_template_sha256"],
        "candidate_prompt_sha256": first_candidate["metadata"]["prompt_template_sha256"],
        "baseline_mean": {key: round(value, 6) for key, value in baseline_means.items()},
        "candidate_mean": {key: round(value, 6) for key, value in candidate_means.items()},
        "candidate_minus_baseline_mean": {
            metric: round(sum(seed_differences[metric]) / len(seed_differences[metric]), 6)
            for metric in available_metrics
        },
        "paired_seed_results": [
            {
                "seed": base["seed"],
                "baseline": {
                    metric: round(float(base["scores"][metric]), 6)
                    for metric in available_metrics
                },
                "candidate": {
                    metric: round(float(cand["scores"][metric]), 6)
                    for metric in available_metrics
                },
                "candidate_minus_baseline": {
                    metric: round(
                        float(cand["scores"][metric]) - float(base["scores"][metric]), 6
                    )
                    for metric in available_metrics
                },
            }
            for base, cand in zip(baseline, candidate, strict=True)
        ],
        "paired_seed_differences": {
            metric: [round(value, 6) for value in values]
            for metric, values in seed_differences.items()
        },
        "per_case_diagnostics": _case_diagnostics(baseline, candidate),
        "interval_status": "evaluated" if len(baseline) >= 5 else "insufficient_replicates",
        "paired_seed_bootstrap_95_percent_interval": intervals,
        "selection_adjustment": adjusted,
        "by_lifecycle_stage": lifecycle_stage_report,
        "omitted_metrics": omitted_metrics,
        "limits": limits,
    }
