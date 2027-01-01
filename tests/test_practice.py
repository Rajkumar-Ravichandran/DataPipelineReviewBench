from __future__ import annotations

import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from reviewbench.cli import main
from reviewbench.core import ReviewBenchError
from reviewbench.practice import practice_cases

ROOT = Path(__file__).resolve().parents[1]


class PracticeTests(unittest.TestCase):
    def run_practice(self, case_id: str, answer: str):
        responses = iter(
            [
                "The task requires a time-ordered split.",
                "The shuffled weeks break that contract.",
                "A random split could be valid for a different estimand.",
                answer,
                "The repair must keep later weeks out of training.",
            ]
        )
        output: list[str] = []
        result = practice_cases(
            ROOT,
            case_ids=[case_id],
            ask=lambda _prompt: next(responses),
            say=output.append,
        )
        return result, "\n".join(output)

    def test_guided_practice_grades_and_then_reveals_positive_case(self):
        result, output = self.run_practice("DPB-002", "temporal_split 4")

        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["correct_cases"], 1)
        self.assertEqual(result["exact_span_cases"], 1)
        self.assertIn("Reference: temporal_split at lines 4-4.", output)
        self.assertIn("Reference repair: answers/repairs/DPB-002.py", output)

    def test_clean_control_accepts_no_finding(self):
        result, output = self.run_practice("DPB-010", "none")

        self.assertEqual(result["correct_cases"], 1)
        self.assertEqual(result["exact_span_cases"], 0)
        self.assertEqual(result["clean_controls"], 1)
        self.assertIn("Reference: no defect is labeled", output)

    def test_invalid_answer_can_be_corrected_before_reference(self):
        responses = iter(
            [
                "contract",
                "evidence",
                "alternative",
                "not_a_family 1",
                "none",
                "reflection",
            ]
        )
        output: list[str] = []
        result = practice_cases(
            ROOT,
            case_ids=["DPB-010"],
            ask=lambda _prompt: next(responses),
            say=output.append,
        )

        self.assertEqual(result["correct_cases"], 1)
        self.assertIn("Enter one allowed family", "\n".join(output))

    def test_seed_selection_is_repeatable(self):
        first = practice_cases(
            ROOT,
            rounds=4,
            seed=19,
            ask=lambda _prompt: "none",
            say=lambda _message: None,
        )
        second = practice_cases(
            ROOT,
            rounds=4,
            seed=19,
            ask=lambda _prompt: "none",
            say=lambda _message: None,
        )

        self.assertEqual(first["case_ids"], second["case_ids"])

    def test_invalid_case_and_round_count_are_rejected(self):
        with self.assertRaises(ReviewBenchError):
            practice_cases(ROOT, case_ids=["DPB-999"], say=lambda _message: None)
        with self.assertRaises(ReviewBenchError):
            practice_cases(ROOT, rounds=0, say=lambda _message: None)

    def test_end_of_input_stops_without_grading_partial_case(self):
        def end_input(_prompt: str) -> str:
            raise EOFError

        output: list[str] = []
        result = practice_cases(
            ROOT, case_ids=["DPB-002"], ask=end_input, say=output.append
        )

        self.assertEqual(result["status"], "stopped")
        self.assertEqual(result["completed_cases"], 0)
        self.assertIn(
            "Practice stopped before this case was graded.", "\n".join(output)
        )

    def test_end_of_input_after_grade_does_not_undo_completed_case(self):
        responses = iter(["contract", "evidence", "alternative", "temporal_split 4"])

        def ask(prompt: str) -> str:
            if prompt.startswith("After the reference"):
                raise EOFError
            return next(responses)

        result = practice_cases(
            ROOT, case_ids=["DPB-002"], ask=ask, say=lambda _message: None
        )

        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["correct_cases"], 1)

    def test_cli_starts_practice_without_model_or_network(self):
        output = StringIO()
        responses = ["contract", "evidence", "alternative", "none", "reflection"]

        with patch("builtins.input", side_effect=responses), redirect_stdout(output):
            exit_code = main(["practice", "--case", "DPB-010"])

        self.assertEqual(exit_code, 0)
        self.assertIn("Result: correct. This is a clean control.", output.getvalue())
        self.assertIn('"clean_controls": 1', output.getvalue())

    def test_cli_rejects_case_selection_with_round_count(self):
        error = StringIO()

        with redirect_stderr(error):
            exit_code = main(["practice", "--case", "DPB-010", "--rounds", "2"])

        self.assertEqual(exit_code, 2)
        self.assertIn("cannot be combined", error.getvalue())


if __name__ == "__main__":
    unittest.main()
