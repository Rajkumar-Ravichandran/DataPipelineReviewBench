from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from reviewbench.cli import main
from reviewbench.core import ReviewBenchError
from reviewbench.replicate_comparison import compare_replicates


def _write_run(root: Path, arm: str, seed: int, *, candidate: bool) -> Path:
    directory = root / f"{arm}-{seed}"
    directory.mkdir()
    positive_hit = candidate and seed % 2 == 1
    negative_alert = candidate and seed == 3
    cases = [
        {
            "case_id": "positive-1",
            "kind": "positive",
            "gold_findings": 1,
            "predicted_findings": 1,
            "true_positives": 1,
            "false_positives": 0,
            "false_negatives": 0,
            "source_span_hits": 1,
            "confidence_outcomes": [{"confidence": 0.9, "correct": True}],
        },
        {
            "case_id": "positive-2",
            "kind": "positive",
            "gold_findings": 1,
            "predicted_findings": int(positive_hit),
            "true_positives": int(positive_hit),
            "false_positives": 0,
            "false_negatives": int(not positive_hit),
            "source_span_hits": int(positive_hit),
            "confidence_outcomes": (
                [{"confidence": 0.8, "correct": True}] if positive_hit else []
            ),
        },
        {
            "case_id": "control-1",
            "kind": "negative_control",
            "gold_findings": 0,
            "predicted_findings": int(negative_alert),
            "true_positives": 0,
            "false_positives": int(negative_alert),
            "false_negatives": 0,
            "source_span_hits": 0,
            "confidence_outcomes": (
                [{"confidence": 0.7, "correct": False}] if negative_alert else []
            ),
        },
        {
            "case_id": "control-2",
            "kind": "negative_control",
            "gold_findings": 0,
            "predicted_findings": 0,
            "true_positives": 0,
            "false_positives": 0,
            "false_negatives": 0,
            "source_span_hits": 0,
            "confidence_outcomes": [],
        },
    ]
    run = {
        "benchmark": "data-pipeline-reviewbench",
        "benchmark_version": "0.10.0",
        "catalog_version": "0.10.0",
        "protocol_version": 4,
        "challenge_sha256": "challenge-hash",
        "prompt_template_sha256": f"{arm}-prompt-hash",
        "model_name": "qwen3.5:4b",
        "model_id": "model-digest",
        "ollama_version": "ollama version test",
        "temperature": 0.0,
        "thinking": False,
        "endpoint_scope": "localhost only",
        "case_count": len(cases),
        "context_case_count": 0,
        "seed": seed,
    }
    metrics = {
        "protocol_version": 4,
        "challenge_sha256": "challenge-hash",
        "answer_key_sha256": "answer-hash",
        "case_count": len(cases),
        "true_positives": sum(row["true_positives"] for row in cases),
        "false_positives": sum(row["false_positives"] for row in cases),
        "false_negatives": sum(row["false_negatives"] for row in cases),
        "per_case": cases,
    }
    (directory / "run.json").write_text(json.dumps(run), encoding="utf-8")
    (directory / "metrics.json").write_text(json.dumps(metrics), encoding="utf-8")
    return directory


def _refresh_aggregate_counts(metrics: dict[str, object]) -> None:
    cases = metrics["per_case"]
    for field in ("true_positives", "false_positives", "false_negatives"):
        metrics[field] = sum(row[field] for row in cases)


class ReplicateComparisonTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.baseline = [
            _write_run(self.root, "baseline", seed, candidate=False)
            for seed in (1, 2, 3, 4, 5)
        ]
        self.candidate = [
            _write_run(self.root, "candidate", seed, candidate=True)
            for seed in (1, 2, 3, 4, 5)
        ]

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def _apply_stage_effect_fixture(self) -> None:
        stages = {
            "positive-1": "data_pipeline",
            "positive-2": "business_metrics",
            "control-1": "business_metrics",
            "control-2": "model_training",
        }
        answer_rows = [
            {
                "case_id": case_id,
                "findings": (
                    [
                        {"defect": "target_leakage"}
                        for _ in range(2 if case_id == "positive-2" else 1)
                    ]
                    if kind == "positive"
                    else []
                ),
                "repair": "synthetic repair" if kind == "positive" else None,
                "title": case_id,
                "lifecycle_stage": stage,
                "kind": kind,
                "tags": [],
            }
            for case_id, stage, kind in (
                ("positive-1", "data_pipeline", "positive"),
                ("positive-2", "business_metrics", "positive"),
                ("control-1", "business_metrics", "negative_control"),
                ("control-2", "model_training", "negative_control"),
            )
        ]
        encoded_answer_key = "".join(json.dumps(row) + "\n" for row in answer_rows).encode()
        self.answer_key = self.root / "gold.jsonl"
        self.answer_key.write_bytes(encoded_answer_key)
        answer_key_hash = hashlib.sha256(encoded_answer_key).hexdigest()
        for candidate, directories in ((False, self.baseline), (True, self.candidate)):
            for directory in directories:
                metrics_path = directory / "metrics.json"
                metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
                metrics["answer_key_sha256"] = answer_key_hash
                for row in metrics["per_case"]:
                    row["lifecycle_stage"] = stages[row["case_id"]]
                    if row["case_id"] == "positive-2":
                        row.update(
                            gold_findings=2,
                            predicted_findings=2 if candidate else 0,
                            true_positives=2 if candidate else 0,
                            false_negatives=0 if candidate else 2,
                            source_span_hits=1 if candidate else 0,
                            confidence_outcomes=(
                                [
                                    {"confidence": 0.8, "correct": True},
                                    {"confidence": 0.7, "correct": True},
                                ]
                                if candidate
                                else []
                            ),
                        )
                    elif row["case_id"] == "positive-1" and candidate:
                        row.update(
                            predicted_findings=0,
                            true_positives=0,
                            false_negatives=1,
                            source_span_hits=0,
                            confidence_outcomes=[],
                        )
                _refresh_aggregate_counts(metrics)
                metrics_path.write_text(json.dumps(metrics), encoding="utf-8")

    def test_paired_seed_bootstrap_is_deterministic_and_reports_replicates(self) -> None:
        first = compare_replicates(self.baseline, self.candidate, draws=10_000, seed=9)
        second = compare_replicates(self.baseline, self.candidate, draws=10_000, seed=9)

        self.assertEqual(first, second)
        self.assertEqual(first["seeds"], [1, 2, 3, 4, 5])
        self.assertEqual(first["replicate_count"], 5)
        self.assertEqual(first["baseline_mean"]["f1"], 0.666667)
        self.assertEqual(first["baseline_mean"]["positive_case_span_recall"], 0.5)
        self.assertEqual(first["candidate_mean"]["positive_case_span_recall"], 0.8)
        self.assertEqual(first["candidate_mean"]["negative_control_alert_rate"], 0.1)
        self.assertEqual(first["candidate_minus_baseline_mean"]["f1"], 0.16)
        self.assertEqual(first["baseline_mean"]["positive_case_correct_family_recall"], 0.5)
        self.assertEqual(first["candidate_mean"]["positive_case_correct_family_recall"], 0.8)
        self.assertEqual(
            first["candidate_minus_baseline_mean"]["positive_case_correct_family_recall"],
            0.3,
        )
        self.assertEqual(first["selection_adjustment"]["status"], "evaluated")
        self.assertEqual(len(first["paired_seed_differences"]["f1"]), 5)
        self.assertIn("confidence_brier_score", first["baseline_mean"])
        diagnostics = {row["case_id"]: row for row in first["per_case_diagnostics"]}
        self.assertEqual(
            diagnostics["positive-2"]["candidate_tp_outcomes"],
            {"better_seed_count": 3, "equal_seed_count": 2, "worse_seed_count": 0},
        )
        self.assertEqual(
            diagnostics["control-1"]["negative_control_alert_rate"]["candidate"],
            0.2,
        )
        self.assertEqual(
            diagnostics["control-1"]["negative_control_alert_rate"][
                "candidate_more_alerts_seed_count"
            ],
            1,
        )
        self.assertEqual(first["by_lifecycle_stage"]["status"], "unavailable")

    def test_stage_report_shows_help_and_harm_when_overall_f1_improves(self) -> None:
        self._apply_stage_effect_fixture()
        report = compare_replicates(
            self.baseline,
            self.candidate,
            draws=1_000,
            seed=7,
            answer_key_path=self.answer_key,
        )
        repeated = compare_replicates(
            self.baseline,
            self.candidate,
            draws=1_000,
            seed=7,
            answer_key_path=self.answer_key,
        )

        stages = report["by_lifecycle_stage"]["stages"]
        self.assertEqual(report["by_lifecycle_stage"], repeated["by_lifecycle_stage"])
        self.assertGreater(report["candidate_minus_baseline_mean"]["f1"], 0)
        self.assertLess(
            stages["data_pipeline"]["candidate_minus_baseline_mean"]["f1"], 0
        )
        self.assertGreater(
            stages["business_metrics"]["candidate_minus_baseline_mean"]["f1"], 0
        )
        self.assertEqual(stages["data_pipeline"]["case_count"], 1)
        self.assertEqual(stages["business_metrics"]["positive_case_count"], 1)
        self.assertEqual(stages["business_metrics"]["negative_control_count"], 1)
        self.assertNotIn("recall", stages["model_training"]["candidate_mean"])
        self.assertEqual(
            stages["business_metrics"]["interval_status"], "evaluated"
        )
        self.assertFalse(
            report["by_lifecycle_stage"][
                "intervals_are_adjusted_for_multiple_comparisons"
            ]
        )

    def test_stage_intervals_need_five_paired_seeds(self) -> None:
        self._apply_stage_effect_fixture()
        report = compare_replicates(
            self.baseline[:3],
            self.candidate[:3],
            draws=500,
            seed=8,
            answer_key_path=self.answer_key,
        )
        stage = report["by_lifecycle_stage"]["stages"]["data_pipeline"]
        self.assertEqual(stage["interval_status"], "insufficient_replicates")
        self.assertEqual(stage["paired_seed_bootstrap_95_percent_interval"], {})

    def test_rejects_partial_or_changed_lifecycle_stage_labels(self) -> None:
        first_path = self.baseline[0] / "metrics.json"
        first = json.loads(first_path.read_text(encoding="utf-8"))
        first["per_case"][0]["lifecycle_stage"] = "data_pipeline"
        first_path.write_text(json.dumps(first), encoding="utf-8")
        with self.assertRaisesRegex(ReviewBenchError, "present on every per_case"):
            compare_replicates(self.baseline, self.candidate, draws=100)

        self._apply_stage_effect_fixture()
        first_path = self.baseline[1] / "metrics.json"
        first = json.loads(first_path.read_text(encoding="utf-8"))
        first["per_case"][0]["lifecycle_stage"] = "unknown_stage"
        first_path.write_text(json.dumps(first), encoding="utf-8")
        with self.assertRaisesRegex(ReviewBenchError, "lifecycle_stage is invalid"):
            compare_replicates(self.baseline, self.candidate, draws=100)

    def test_consistent_relabeling_is_rejected_against_answer_key(self) -> None:
        self._apply_stage_effect_fixture()
        for directory in self.baseline + self.candidate:
            metrics_path = directory / "metrics.json"
            metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
            next(row for row in metrics["per_case"] if row["case_id"] == "positive-1")[
                "lifecycle_stage"
            ] = "feature_engineering"
            metrics_path.write_text(json.dumps(metrics), encoding="utf-8")
        with self.assertRaisesRegex(ReviewBenchError, "does not match the answer key"):
            compare_replicates(
                self.baseline,
                self.candidate,
                draws=100,
                answer_key_path=self.answer_key,
            )

    def test_consistent_case_kind_change_is_rejected_against_answer_key(self) -> None:
        self._apply_stage_effect_fixture()
        for directory in self.baseline + self.candidate:
            metrics_path = directory / "metrics.json"
            metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
            row = next(
                item for item in metrics["per_case"] if item["case_id"] == "positive-1"
            )
            row.update(
                kind="negative_control",
                gold_findings=0,
                true_positives=0,
                false_negatives=0,
                false_positives=row["predicted_findings"],
                source_span_hits=0,
            )
            _refresh_aggregate_counts(metrics)
            metrics_path.write_text(json.dumps(metrics), encoding="utf-8")
        with self.assertRaisesRegex(ReviewBenchError, "kind or gold_findings"):
            compare_replicates(
                self.baseline,
                self.candidate,
                draws=100,
                answer_key_path=self.answer_key,
            )

    def test_consistent_gold_count_change_is_rejected_against_answer_key(self) -> None:
        self._apply_stage_effect_fixture()
        for directory in self.baseline + self.candidate:
            metrics_path = directory / "metrics.json"
            metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
            row = next(
                item for item in metrics["per_case"] if item["case_id"] == "positive-2"
            )
            row["gold_findings"] = 3
            row["false_negatives"] = 3 - row["true_positives"]
            _refresh_aggregate_counts(metrics)
            metrics_path.write_text(json.dumps(metrics), encoding="utf-8")
        with self.assertRaisesRegex(ReviewBenchError, "kind or gold_findings"):
            compare_replicates(
                self.baseline,
                self.candidate,
                draws=100,
                answer_key_path=self.answer_key,
            )

    def test_rejects_answer_key_with_a_different_saved_hash(self) -> None:
        self._apply_stage_effect_fixture()
        wrong_answer_key = self.root / "wrong-gold.jsonl"
        wrong_answer_key.write_bytes(self.answer_key.read_bytes() + b"\n")
        with self.assertRaisesRegex(ReviewBenchError, "does not match the hash"):
            compare_replicates(
                self.baseline,
                self.candidate,
                draws=100,
                answer_key_path=wrong_answer_key,
            )

    def test_stage_labels_without_answer_key_are_not_reported_as_verified(self) -> None:
        self._apply_stage_effect_fixture()
        report = compare_replicates(self.baseline, self.candidate, draws=100)
        self.assertEqual(report["by_lifecycle_stage"]["status"], "unverified")

    def test_cli_verifies_stages_and_protects_answer_key_from_overwrite(self) -> None:
        self._apply_stage_effect_fixture()
        output = self.root / "stage-report.json"
        arguments = ["compare-replicates"]
        for path in self.baseline:
            arguments.extend(("--baseline", str(path)))
        for path in self.candidate:
            arguments.extend(("--candidate", str(path)))
        arguments.extend(("--answer-key", str(self.answer_key)))
        self.assertEqual(
            main([*arguments, "--bootstrap", "100", "--out", str(output)]), 0
        )
        report = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(report["by_lifecycle_stage"]["status"], "available")
        original_answer_key = self.answer_key.read_bytes()
        self.assertEqual(
            main(
                [
                    *arguments,
                    "--bootstrap",
                    "100",
                    "--out",
                    str(self.answer_key),
                ]
            ),
            2,
        )
        self.assertEqual(self.answer_key.read_bytes(), original_answer_key)

    def test_rejects_stage_changes_between_replicates(self) -> None:
        self._apply_stage_effect_fixture()
        metrics_path = self.candidate[0] / "metrics.json"
        metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
        metrics["per_case"][0]["lifecycle_stage"] = "feature_engineering"
        metrics_path.write_text(json.dumps(metrics), encoding="utf-8")
        with self.assertRaisesRegex(ReviewBenchError, "answer key or paired runs"):
            compare_replicates(
                self.baseline,
                self.candidate,
                draws=100,
                answer_key_path=self.answer_key,
            )

    def test_marks_fewer_than_five_replicates_insufficient(self) -> None:
        report = compare_replicates(
            self.baseline[:3], self.candidate[:3], draws=2_000, seed=5
        )

        self.assertEqual(report["selection_adjustment"]["status"], "insufficient_replicates")
        self.assertEqual(report["interval_status"], "insufficient_replicates")
        self.assertEqual(report["paired_seed_bootstrap_95_percent_interval"], {})
        self.assertNotIn("intervals", report["selection_adjustment"])
        self.assertEqual(report["selection_adjustment"]["distinct_seed_resamples"], 27)

    def test_rejects_unpaired_seed_sets(self) -> None:
        other = _write_run(self.root, "candidate-other", 4, candidate=True)
        with self.assertRaisesRegex(ReviewBenchError, "same paired seeds"):
            compare_replicates(self.baseline, [self.candidate[0], self.candidate[1], other])

    def test_rejects_prompt_changes_within_an_arm(self) -> None:
        run_path = self.baseline[1] / "run.json"
        run = json.loads(run_path.read_text(encoding="utf-8"))
        run["prompt_template_sha256"] = "changed-prompt"
        run_path.write_text(json.dumps(run), encoding="utf-8")
        with self.assertRaisesRegex(ReviewBenchError, "baseline repeats use different prompts"):
            compare_replicates(self.baseline, self.candidate, draws=100)

    def test_rejects_non_finite_or_unbounded_temperature(self) -> None:
        run_path = self.baseline[0] / "run.json"
        run = json.loads(run_path.read_text(encoding="utf-8"))
        run["temperature"] = 10**1000
        run_path.write_text(json.dumps(run), encoding="utf-8")
        with self.assertRaisesRegex(ReviewBenchError, "finite non-negative temperature"):
            compare_replicates(self.baseline, self.candidate, draws=100)

    def test_rejects_duplicate_seeds(self) -> None:
        with self.assertRaisesRegex(ReviewBenchError, "unique seeds"):
            compare_replicates(
                [self.baseline[0], self.baseline[0]],
                [self.candidate[0], self.candidate[1]],
                draws=100,
            )

    def test_rejects_model_or_challenge_mismatch(self) -> None:
        for directory in self.candidate:
            run_path = directory / "run.json"
            run = json.loads(run_path.read_text(encoding="utf-8"))
            run["model_id"] = "other-model"
            run_path.write_text(json.dumps(run), encoding="utf-8")
        with self.assertRaisesRegex(ReviewBenchError, "different model_id"):
            compare_replicates(self.baseline, self.candidate, draws=100)

    def test_rejects_different_case_strata(self) -> None:
        metrics_path = self.candidate[0] / "metrics.json"
        metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
        metrics["per_case"][0]["kind"] = "negative_control"
        metrics["per_case"][0].update(
            gold_findings=0,
            true_positives=0,
            false_positives=1,
            false_negatives=0,
            source_span_hits=0,
            confidence_outcomes=[{"confidence": 0.9, "correct": False}],
        )
        metrics["true_positives"] -= 1
        metrics["false_positives"] += 1
        metrics_path.write_text(json.dumps(metrics), encoding="utf-8")
        with self.assertRaisesRegex(ReviewBenchError, "different gold case definitions"):
            compare_replicates(self.baseline, self.candidate, draws=100)

    def test_rejects_output_overwrite(self) -> None:
        output = self.root / "report.json"
        arguments = ["compare-replicates"]
        for path in self.baseline:
            arguments.extend(("--baseline", str(path)))
        for path in self.candidate:
            arguments.extend(("--candidate", str(path)))
        result = main([*arguments, "--bootstrap", "100", "--out", str(output)])
        self.assertEqual(result, 0)
        self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["replicate_count"], 5)
        self.assertEqual(
            main([
                *arguments,
                "--bootstrap",
                "100",
                "--out",
                str(self.baseline[0] / "metrics.json"),
            ]),
            2,
        )


if __name__ == "__main__":
    unittest.main()
