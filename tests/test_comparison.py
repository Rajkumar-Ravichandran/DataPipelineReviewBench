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
         "false_negatives": 0},
        {"case_id": "p2", "kind": "positive", "gold_findings": 1,
         "predicted_findings": 1 if candidate else 0, "true_positives": int(candidate),
         "false_positives": 0, "false_negatives": int(not candidate)},
        {"case_id": "n1", "kind": "negative_control", "gold_findings": 0,
         "predicted_findings": 0, "true_positives": 0, "false_positives": 0,
         "false_negatives": 0},
        {"case_id": "n2", "kind": "negative_control", "gold_findings": 0,
         "predicted_findings": 0, "true_positives": 0, "false_positives": 0,
         "false_negatives": 0},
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
