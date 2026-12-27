from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from reviewbench.cli import main
from reviewbench.core import ReviewBenchError
from reviewbench.local_model import _token_usage_summary, run_local_model
from reviewbench.repeatability import analyze_repeatability


def _write_run(
    root: Path,
    name: str,
    seed: int,
    *,
    f1: float,
    alert: bool,
    wrong_family: bool = False,
) -> Path:
    directory = root / name
    directory.mkdir()
    positive_true_positives = int(f1 > 0 and not wrong_family)
    positive_false_positives = int(wrong_family)
    positive_false_negatives = int(f1 == 0 or wrong_family)
    run = {
        "protocol_version": 1,
        "benchmark": "data-pipeline-reviewbench",
        "challenge_sha256": "challenge-hash",
        "prompt_template_sha256": "prompt-hash",
        "model_name": "local-model:tag",
        "model_id": "model-digest",
        "ollama_version": "ollama version test",
        "temperature": 0.2,
        "thinking": False,
        "seed": seed,
    }
    metrics = {
        "protocol_version": 1,
        "case_count": 2,
        "challenge_sha256": "challenge-hash",
        "answer_key_sha256": "answer-hash",
        "precision": 0.8,
        "recall": f1,
        "f1": f1,
        "negative_control_alert_rate": float(alert),
        "per_case": [
            {
                "case_id": "positive-1",
                "kind": "positive",
                "gold_findings": 1,
                "predicted_findings": positive_true_positives + positive_false_positives,
                "true_positives": positive_true_positives,
                "false_positives": positive_false_positives,
                "false_negatives": positive_false_negatives,
                "source_span_hits": int(f1 > 0 or wrong_family),
            },
            {
                "case_id": "control-1",
                "kind": "negative_control",
                "gold_findings": 0,
                "predicted_findings": int(alert),
                "true_positives": 0,
                "false_positives": int(alert),
                "false_negatives": 0,
                "source_span_hits": 0,
            },
        ],
    }
    (directory / "run.json").write_text(json.dumps(run), encoding="utf-8")
    (directory / "metrics.json").write_text(json.dumps(metrics), encoding="utf-8")
    return directory


class RepeatabilityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.first = _write_run(self.root, "first", 41, f1=0.5, alert=False)
        self.second = _write_run(self.root, "second", 42, f1=1.0, alert=True)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_reports_score_and_case_variation(self) -> None:
        report = analyze_repeatability([self.first, self.second])

        self.assertEqual(report["seeds"], [41, 42])
        self.assertEqual(report["metrics"]["f1"]["mean"], 0.75)
        self.assertEqual(report["metrics"]["f1"]["range"], 0.5)
        self.assertEqual(report["metrics"]["f1"]["sample_sd"], 0.353553)
        self.assertEqual(report["per_case"][0]["positive_detection_rate"], 1.0)
        self.assertEqual(report["per_case"][1]["alert_rate"], 0.5)
        self.assertEqual(
            [row["seed"] for row in report["per_case"][1]["finding_counts_by_seed"]],
            [41, 42],
        )
        self.assertTrue(any("not confidence intervals" in item for item in report["limits"]))

    def test_separates_overlapping_detection_from_correct_family_detection(self) -> None:
        wrong_family = _write_run(
            self.root,
            "wrong-family",
            43,
            f1=0.5,
            alert=False,
            wrong_family=True,
        )

        report = analyze_repeatability([self.first, wrong_family])

        self.assertEqual(
            report["metrics"]["positive_case_correct_family_recall"]["run_values"],
            [1.0, 0.0],
        )
        self.assertEqual(report["metrics"]["positive_case_span_recall"]["run_values"], [1.0, 1.0])
        self.assertEqual(report["per_case"][0]["positive_detection_rate"], 1.0)
        self.assertEqual(report["per_case"][0]["positive_family_detection_rate"], 0.5)

    def test_rejects_impossible_span_hit_counts(self) -> None:
        for case_index, hit_count in ((0, 2), (1, 1)):
            with self.subTest(case_index=case_index):
                invalid = _write_run(
                    self.root,
                    f"invalid-span-count-{case_index}",
                    43 + case_index,
                    f1=0.5,
                    alert=False,
                )
                metrics_path = invalid / "metrics.json"
                metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
                metrics["per_case"][case_index]["source_span_hits"] = hit_count
                metrics_path.write_text(json.dumps(metrics), encoding="utf-8")
                with self.assertRaisesRegex(ReviewBenchError, "source_span_hits"):
                    analyze_repeatability([self.first, invalid])

    def test_rejects_duplicate_seeds_and_mismatched_model_settings(self) -> None:
        duplicate = _write_run(self.root, "duplicate-seed", 41, f1=0.7, alert=False)
        with self.assertRaisesRegex(ReviewBenchError, "unique seeds"):
            analyze_repeatability([self.first, duplicate])

        changed = _write_run(self.root, "changed-temperature", 43, f1=0.7, alert=False)
        run_path = changed / "run.json"
        run = json.loads(run_path.read_text(encoding="utf-8"))
        run["temperature"] = 0.7
        run_path.write_text(json.dumps(run), encoding="utf-8")
        with self.assertRaisesRegex(ReviewBenchError, "same model, prompt"):
            analyze_repeatability([self.first, changed])

    def test_rejects_different_answer_keys_or_case_sets(self) -> None:
        changed = _write_run(self.root, "changed-answer", 43, f1=0.7, alert=False)
        metrics_path = changed / "metrics.json"
        metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
        metrics["answer_key_sha256"] = "other-answer"
        metrics_path.write_text(json.dumps(metrics), encoding="utf-8")
        with self.assertRaisesRegex(ReviewBenchError, "different answer_key_sha256"):
            analyze_repeatability([self.first, changed])

    def test_cli_writes_json_and_rejects_overwrite(self) -> None:
        output = self.root / "nested" / "report.json"
        self.assertEqual(
            main(
                ["analyze-repeatability", str(self.first), str(self.second), "--out", str(output)]
            ),
            0,
        )
        self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["run_count"], 2)
        self.assertEqual(
            main([
                "analyze-repeatability", str(self.first), str(self.second),
                "--out", str(self.first / "metrics.json"),
            ]),
            2,
        )

    def test_local_runner_rejects_bad_seed_and_temperature_before_network_access(self) -> None:
        with self.assertRaisesRegex(ReviewBenchError, "seed must be an integer"):
            run_local_model("unused", "unused", "unused", "unused", seed=True)
        with self.assertRaisesRegex(ReviewBenchError, "temperature must be a finite"):
            run_local_model("unused", "unused", "unused", "unused", temperature=float("nan"))
        with self.assertRaisesRegex(ReviewBenchError, "temperature must be a finite"):
            run_local_model("unused", "unused", "unused", "unused", temperature=10**1000)

    def test_token_totals_are_unknown_when_any_response_lacks_usage(self) -> None:
        summary = _token_usage_summary([
            {"prompt_eval_count": 12, "eval_count": 3},
            {"prompt_eval_count": None, "eval_count": 0},
        ])

        self.assertEqual(summary["prompt_eval_count"], None)
        self.assertEqual(summary["prompt_eval_count_available_case_count"], 1)
        self.assertEqual(summary["eval_count"], 3)
        self.assertEqual(summary["eval_count_available_case_count"], 2)


if __name__ == "__main__":
    unittest.main()
