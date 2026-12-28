from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from reviewbench.cli import main
from reviewbench.comparison import compare_run_metrics
from reviewbench.core import ReviewBenchError


def _metrics(candidate: bool = False) -> dict:
    cases = [
        {"case_id": "p1", "kind": "positive", "gold_findings": 1,
         "predicted_findings": 1, "true_positives": 1, "false_positives": 0,
         "false_negatives": 0, "source_span_hits": 1},
        {"case_id": "p2", "kind": "positive", "gold_findings": 1,
         "predicted_findings": 1 if candidate else 0, "true_positives": int(candidate),
         "false_positives": 0, "false_negatives": int(not candidate),
         "source_span_hits": int(candidate)},
        {"case_id": "n1", "kind": "negative_control", "gold_findings": 0,
         "predicted_findings": 0, "true_positives": 0, "false_positives": 0,
         "false_negatives": 0, "source_span_hits": 0},
        {"case_id": "n2", "kind": "negative_control", "gold_findings": 0,
         "predicted_findings": 0, "true_positives": 0, "false_positives": 0,
         "false_negatives": 0, "source_span_hits": 0},
    ]
    return {
        "protocol_version": 1,
        "challenge_sha256": "challenge-digest",
        "answer_key_sha256": "answer-digest",
        "case_count": len(cases),
        "true_positives": sum(row["true_positives"] for row in cases),
        "false_positives": sum(row["false_positives"] for row in cases),
        "false_negatives": sum(row["false_negatives"] for row in cases),
        "per_case": cases,
    }


class RunComparisonTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.baseline_path = self.root / "baseline.json"
        self.candidate_path = self.root / "candidate.json"
        self.baseline_path.write_text(json.dumps(_metrics()), encoding="utf-8")
        self.candidate_path.write_text(json.dumps(_metrics(candidate=True)), encoding="utf-8")

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_paired_stratified_comparison_is_deterministic(self) -> None:
        first = compare_run_metrics(self.baseline_path, self.candidate_path, draws=500, seed=11)
        second = compare_run_metrics(self.baseline_path, self.candidate_path, draws=500, seed=11)

        self.assertEqual(first, second)
        self.assertEqual(first["strata_counts"], {"positive": 2, "negative_control": 2})
        self.assertAlmostEqual(first["baseline"]["f1"], 2 / 3, places=6)
        self.assertEqual(first["candidate"]["f1"], 1.0)
        self.assertAlmostEqual(first["candidate_minus_baseline"]["f1"], 1 / 3, places=6)
        self.assertEqual(first["baseline"]["precision"], 1.0)
        self.assertEqual(first["candidate"]["recall"], 1.0)
        self.assertEqual(first["baseline"]["positive_case_span_recall"], 0.5)
        self.assertEqual(first["candidate"]["positive_case_span_recall"], 1.0)
        self.assertEqual(first["baseline"]["positive_case_correct_family_recall"], 0.5)
        self.assertEqual(first["candidate"]["positive_case_correct_family_recall"], 1.0)
        self.assertEqual(
            first["candidate_minus_baseline"]["positive_case_correct_family_recall"], 0.5
        )
        self.assertIn(
            "positive_case_correct_family_recall_difference",
            first["paired_bootstrap_95_percent_interval"],
        )
        recall_interval = first["paired_bootstrap_95_percent_interval"]["recall_difference"]
        self.assertLessEqual(recall_interval["lower"], 0.5)
        self.assertGreaterEqual(recall_interval["upper"], 0.5)
        f1_interval = first["paired_bootstrap_95_percent_interval"]["f1_difference"]
        self.assertLessEqual(f1_interval["lower"], first["candidate_minus_baseline"]["f1"])
        self.assertGreaterEqual(f1_interval["upper"], first["candidate_minus_baseline"]["f1"])
        self.assertEqual(
            first["paired_bootstrap_95_percent_interval"][
                "negative_control_alert_rate_difference"
            ],
            {"lower": 0.0, "upper": 0.0},
        )
        self.assertIn(
            "precision_difference", first["paired_bootstrap_95_percent_interval"]
        )
        self.assertTrue(any("model-run variability" in item for item in first["limits"]))
        self.assertEqual(first["selection_adjustment"]["status"], "insufficient_resamples")

    def test_paired_comparison_separates_overlapping_span_from_correct_family(self) -> None:
        baseline = _metrics()
        wrong_family_case = baseline["per_case"][1]
        wrong_family_case.update(
            predicted_findings=1,
            false_positives=1,
            source_span_hits=1,
        )
        baseline["false_positives"] += 1
        self.baseline_path.write_text(json.dumps(baseline), encoding="utf-8")

        report = compare_run_metrics(self.baseline_path, self.candidate_path, draws=500, seed=11)

        self.assertEqual(report["baseline"]["positive_case_span_recall"], 1.0)
        self.assertEqual(report["baseline"]["positive_case_correct_family_recall"], 0.5)
        self.assertEqual(report["candidate"]["positive_case_span_recall"], 1.0)
        self.assertEqual(report["candidate"]["positive_case_correct_family_recall"], 1.0)
        self.assertEqual(
            report["candidate_minus_baseline"]["positive_case_span_recall"], 0.0
        )
        self.assertEqual(
            report["candidate_minus_baseline"]["positive_case_correct_family_recall"], 0.5
        )

    def test_reports_familywise_adjusted_intervals_when_draws_are_sufficient(self) -> None:
        report = compare_run_metrics(self.baseline_path, self.candidate_path, draws=10_000, seed=11)

        adjustment = report["selection_adjustment"]
        self.assertEqual(adjustment["status"], "evaluated")
        self.assertEqual(adjustment["comparison_count"], 6)
        self.assertGreaterEqual(adjustment["expected_tail_draws"], 10)
        for metric, pointwise in report["paired_bootstrap_95_percent_interval"].items():
            adjusted = adjustment["intervals"][metric]
            self.assertLessEqual(adjusted["lower"], pointwise["lower"])
            self.assertGreaterEqual(adjusted["upper"], pointwise["upper"])

    def test_reports_when_bootstrap_is_too_small_for_familywise_intervals(self) -> None:
        report = compare_run_metrics(self.baseline_path, self.candidate_path, draws=100, seed=11)

        adjustment = report["selection_adjustment"]
        self.assertEqual(adjustment["status"], "insufficient_resamples")
        self.assertNotIn("intervals", adjustment)
        self.assertLess(adjustment["expected_tail_draws"], 10)

    def test_rejects_different_challenge_answer_key_or_case_set(self) -> None:
        candidate = _metrics(candidate=True)
        candidate["challenge_sha256"] = "different-challenge"
        self.candidate_path.write_text(json.dumps(candidate), encoding="utf-8")
        with self.assertRaisesRegex(ReviewBenchError, "same challenge"):
            compare_run_metrics(self.baseline_path, self.candidate_path, draws=100)

        candidate = _metrics(candidate=True)
        candidate["answer_key_sha256"] = "different-answer-key"
        self.candidate_path.write_text(json.dumps(candidate), encoding="utf-8")
        with self.assertRaisesRegex(ReviewBenchError, "same answer key"):
            compare_run_metrics(self.baseline_path, self.candidate_path, draws=100)

        candidate = _metrics(candidate=True)
        candidate["per_case"].pop()
        self.candidate_path.write_text(json.dumps(candidate), encoding="utf-8")
        with self.assertRaisesRegex(ReviewBenchError, "same case IDs"):
            compare_run_metrics(self.baseline_path, self.candidate_path, draws=100)

    def test_rejects_invalid_bootstrap_count_and_output_overwrite(self) -> None:
        with self.assertRaisesRegex(ReviewBenchError, "at least 100"):
            compare_run_metrics(self.baseline_path, self.candidate_path, draws=99)

        self.assertEqual(main([
            "compare-runs", str(self.baseline_path), str(self.candidate_path),
            "--bootstrap", "100", "--out", str(self.baseline_path),
        ]), 2)

    def test_rejects_malformed_case_rows(self) -> None:
        candidate = _metrics(candidate=True)
        candidate["per_case"][0]["kind"] = []
        self.candidate_path.write_text(json.dumps(candidate), encoding="utf-8")
        with self.assertRaisesRegex(ReviewBenchError, "kind is invalid"):
            compare_run_metrics(self.baseline_path, self.candidate_path, draws=100)

        candidate = _metrics(candidate=True)
        candidate["case_count"] = 5
        self.candidate_path.write_text(json.dumps(candidate), encoding="utf-8")
        with self.assertRaisesRegex(ReviewBenchError, "case_count"):
            compare_run_metrics(self.baseline_path, self.candidate_path, draws=100)

    def test_rejects_impossible_span_hit_counts(self) -> None:
        for case_index, hit_count in ((0, 2), (2, 1)):
            with self.subTest(case_index=case_index):
                candidate = _metrics(candidate=True)
                candidate["per_case"][case_index]["source_span_hits"] = hit_count
                self.candidate_path.write_text(json.dumps(candidate), encoding="utf-8")
                with self.assertRaisesRegex(ReviewBenchError, "source_span_hits"):
                    compare_run_metrics(self.baseline_path, self.candidate_path, draws=100)

    def test_rejects_aggregate_counts_that_disagree_with_case_records(self) -> None:
        candidate = _metrics(candidate=True)
        candidate["false_positives"] = 1
        self.candidate_path.write_text(json.dumps(candidate), encoding="utf-8")
        with self.assertRaisesRegex(ReviewBenchError, "false_positives.*per_case"):
            compare_run_metrics(self.baseline_path, self.candidate_path, draws=100)

    def test_rejects_true_positive_in_negative_control(self) -> None:
        candidate = _metrics(candidate=True)
        candidate["per_case"][-1]["true_positives"] = 1
        self.candidate_path.write_text(json.dumps(candidate), encoding="utf-8")
        with self.assertRaisesRegex(ReviewBenchError, "negative-control.*true positives"):
            compare_run_metrics(self.baseline_path, self.candidate_path, draws=100)

    def test_compares_confidence_brier_with_paired_case_bootstrap(self) -> None:
        baseline = _metrics()
        candidate = _metrics(candidate=True)
        baseline["per_case"][1].update(
            predicted_findings=1, true_positives=1, false_negatives=0,
            confidence_outcomes=[{"confidence": 0.8, "correct": True}],
        )
        baseline["per_case"][0]["confidence_outcomes"] = [
            {"confidence": 0.8, "correct": True}
        ]
        baseline["true_positives"] = 2
        baseline["false_negatives"] = 0
        candidate["per_case"][0]["confidence_outcomes"] = [
            {"confidence": 0.9, "correct": True}
        ]
        candidate["per_case"][1]["confidence_outcomes"] = [
            {"confidence": 0.9, "correct": True}
        ]
        for metrics in (baseline, candidate):
            for row in metrics["per_case"][2:]:
                row["confidence_outcomes"] = []
        self.baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
        self.candidate_path.write_text(json.dumps(candidate), encoding="utf-8")

        report = compare_run_metrics(self.baseline_path, self.candidate_path, draws=10_000, seed=7)

        self.assertEqual(report["baseline"]["confidence_brier_score"], 0.04)
        self.assertEqual(report["candidate"]["confidence_brier_score"], 0.01)
        self.assertEqual(report["candidate_minus_baseline"]["confidence_brier_score"], -0.03)
        self.assertEqual(report["confidence_brier_valid_draws"], 10_000)
        self.assertEqual(report["selection_adjustment"]["status"], "evaluated")
        self.assertEqual(report["selection_adjustment"]["comparison_count"], 7)
        interval = report["paired_bootstrap_95_percent_interval"][
            "confidence_brier_score_difference"
        ]
        self.assertEqual(interval, {"lower": -0.03, "upper": -0.03})
        self.assertEqual(
            report["selection_adjustment"]["intervals"]["confidence_brier_score_difference"],
            {"lower": -0.03, "upper": -0.03},
        )

    def test_rejects_confidence_evidence_only_in_one_run(self) -> None:
        baseline = _metrics()
        baseline["per_case"][0]["confidence_outcomes"] = []
        for row in baseline["per_case"][1:]:
            row["confidence_outcomes"] = []
        self.baseline_path.write_text(json.dumps(baseline), encoding="utf-8")

        with self.assertRaisesRegex(ReviewBenchError, "only one run"):
            compare_run_metrics(self.baseline_path, self.candidate_path, draws=100)

    def test_rejects_invalid_confidence_outcomes(self) -> None:
        baseline = _metrics()
        candidate = _metrics(candidate=True)
        for metrics in (baseline, candidate):
            for row in metrics["per_case"]:
                row["confidence_outcomes"] = []
        baseline["per_case"][0]["confidence_outcomes"] = [
            {"confidence": 0.8, "correct": 1}
        ]
        self.baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
        self.candidate_path.write_text(json.dumps(candidate), encoding="utf-8")

        with self.assertRaisesRegex(ReviewBenchError, "confidence outcome is invalid"):
            compare_run_metrics(self.baseline_path, self.candidate_path, draws=100)

    def test_compares_confidence_brier_by_defect_with_clustered_bootstrap(self) -> None:
        baseline = _metrics()
        candidate = _metrics(candidate=True)
        for metrics in (baseline, candidate):
            for row in metrics["per_case"]:
                row["confidence_outcomes"] = []
                row["confidence_outcomes_by_defect"] = {}
        baseline["per_case"][0]["confidence_outcomes"] = [
            {"confidence": 0.8, "correct": True}
        ]
        baseline["per_case"][0]["confidence_outcomes_by_defect"] = {
            "target_leakage": [{"confidence": 0.8, "correct": True}]
        }
        candidate["per_case"][0]["confidence_outcomes"] = [
            {"confidence": 0.9, "correct": True}
        ]
        candidate["per_case"][0]["confidence_outcomes_by_defect"] = {
            "target_leakage": [{"confidence": 0.9, "correct": True}]
        }
        candidate["per_case"][1]["confidence_outcomes"] = [
            {"confidence": 0.9, "correct": True}
        ]
        candidate["per_case"][1]["confidence_outcomes_by_defect"] = {
            "target_leakage": [{"confidence": 0.9, "correct": True}]
        }
        baseline["per_case"][2]["confidence_outcomes"] = [
            {"confidence": 0.7, "correct": False}
        ]
        baseline["per_case"][2]["confidence_outcomes_by_defect"] = {
            "lineage_loss": [{"confidence": 0.7, "correct": False}]
        }
        candidate["per_case"][2]["confidence_outcomes"] = [
            {"confidence": 0.6, "correct": False}
        ]
        candidate["per_case"][2]["confidence_outcomes_by_defect"] = {
            "lineage_loss": [{"confidence": 0.6, "correct": False}]
        }
        baseline["per_case"][2].update(predicted_findings=1, false_positives=1)
        candidate["per_case"][2].update(predicted_findings=1, false_positives=1)
        baseline["false_positives"] = 1
        candidate["false_positives"] = 1
        self.baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
        self.candidate_path.write_text(json.dumps(candidate), encoding="utf-8")

        report = compare_run_metrics(self.baseline_path, self.candidate_path, draws=10_000, seed=19)

        family = report["by_defect_confidence"]["families"]["target_leakage"]
        self.assertEqual(report["by_defect_confidence"]["status"], "available")
        self.assertEqual(family["baseline_prediction_count"], 1)
        self.assertEqual(family["candidate_prediction_count"], 2)
        self.assertEqual(family["baseline_brier_score"], 0.04)
        self.assertEqual(family["candidate_brier_score"], 0.01)
        self.assertEqual(family["candidate_minus_baseline_brier_score"], -0.03)
        self.assertGreaterEqual(family["valid_draws"], 100)
        self.assertEqual(
            family["pointwise_95_percent_interval"], {"lower": -0.03, "upper": -0.03}
        )
        self.assertEqual(family["status"], "evaluated")
        adjustment = report["by_defect_confidence"]["selection_adjustment"]
        self.assertEqual(adjustment["status"], "evaluated")
        self.assertEqual(adjustment["comparison_count"], 2)
        self.assertEqual(
            family["bonferroni_adjusted_95_percent_interval"],
            {"lower": -0.03, "upper": -0.03},
        )
        lineage = report["by_defect_confidence"]["families"]["lineage_loss"]
        self.assertEqual(lineage["candidate_minus_baseline_brier_score"], -0.13)
        self.assertEqual(lineage["status"], "evaluated")

    def test_family_confidence_comparison_marks_missing_predictions_and_legacy_data(self) -> None:
        report = compare_run_metrics(self.baseline_path, self.candidate_path, draws=500, seed=2)
        self.assertEqual(
            report["by_defect_confidence"]["status"], "unavailable_legacy_reports"
        )

        baseline = _metrics()
        candidate = _metrics(candidate=True)
        for metrics in (baseline, candidate):
            for row in metrics["per_case"]:
                row["confidence_outcomes"] = []
        for row in candidate["per_case"]:
            row["confidence_outcomes_by_defect"] = {}
        self.baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
        self.candidate_path.write_text(json.dumps(candidate), encoding="utf-8")
        report = compare_run_metrics(self.baseline_path, self.candidate_path, draws=500, seed=2)
        self.assertEqual(
            report["by_defect_confidence"]["status"], "unavailable_legacy_reports"
        )

        baseline = _metrics()
        candidate = _metrics(candidate=True)
        for metrics in (baseline, candidate):
            for row in metrics["per_case"]:
                row["confidence_outcomes"] = []
                row["confidence_outcomes_by_defect"] = {}
        candidate["per_case"][0]["confidence_outcomes"] = [
            {"confidence": 0.7, "correct": False}
        ]
        candidate["per_case"][0]["confidence_outcomes_by_defect"] = {
            "lineage_loss": [{"confidence": 0.7, "correct": False}]
        }
        self.baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
        self.candidate_path.write_text(json.dumps(candidate), encoding="utf-8")

        report = compare_run_metrics(self.baseline_path, self.candidate_path, draws=500, seed=2)
        family = report["by_defect_confidence"]["families"]["lineage_loss"]
        self.assertEqual(family["baseline_prediction_count"], 0)
        self.assertEqual(family["candidate_prediction_count"], 1)
        self.assertIsNone(family["candidate_minus_baseline_brier_score"])
        self.assertEqual(family["status"], "no_baseline_predictions")

    def test_rejects_family_confidence_that_does_not_match_overall_outcomes(self) -> None:
        baseline = _metrics()
        candidate = _metrics(candidate=True)
        for metrics in (baseline, candidate):
            for row in metrics["per_case"]:
                row["confidence_outcomes"] = []
                row["confidence_outcomes_by_defect"] = {}
        baseline["per_case"][0]["confidence_outcomes"] = [
            {"confidence": 0.8, "correct": True}
        ]
        baseline["per_case"][0]["confidence_outcomes_by_defect"] = {
            "unknown_family": [{"confidence": 0.8, "correct": True}]
        }
        self.baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
        self.candidate_path.write_text(json.dumps(candidate), encoding="utf-8")

        with self.assertRaisesRegex(ReviewBenchError, "unknown defect"):
            compare_run_metrics(self.baseline_path, self.candidate_path, draws=100)

    def test_cli_writes_reviewable_json(self) -> None:
        output = self.root / "nested" / "comparison.json"
        self.assertEqual(main([
            "compare-runs", str(self.baseline_path), str(self.candidate_path),
            "--bootstrap", "100", "--seed", "9", "--out", str(output),
        ]), 0)
        saved = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(saved["seed"], 9)
        self.assertEqual(saved["draws"], 100)


if __name__ == "__main__":
    unittest.main()
