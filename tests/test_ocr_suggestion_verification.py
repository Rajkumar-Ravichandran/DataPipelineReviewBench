from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from reviewbench.cli import main
from reviewbench.core import ReviewBenchError, export_challenge
from reviewbench.ocr_suggestion_verification import (
    _assemble_suggestions,
    verify_open_code_review_suggestions,
)

ROOT = Path(__file__).resolve().parents[1]


class OpenCodeReviewSuggestionVerificationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.challenge = self.root / "challenge"
        export_challenge(ROOT, self.challenge)
        self.case = next(
            json.loads(line)
            for line in (self.challenge / "cases.jsonl").read_text(encoding="utf-8").splitlines()
            if json.loads(line)["case_id"] == "DPB-001"
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def _comment(self, **overrides):
        values = {
            "path": self.case["source"],
            "start_line": 5,
            "end_line": 5,
            "existing_code": '    "resolved_within_30d": outcomes,',
            "suggestion_code": "",
        }
        return {**values, **overrides}

    def test_exact_line_matched_deletion_builds_a_full_replacement(self):
        candidates, case_rows, counts = _assemble_suggestions(
            self.challenge, {"comments": [self._comment()]}
        )

        candidate = candidates["DPB-001"].decode("utf-8")
        self.assertNotIn('"resolved_within_30d": outcomes,', candidate)
        self.assertIn("assert \"resolved_within_30d\" not in model_features", candidate)
        self.assertEqual(case_rows[0]["assembly_status"], "candidate_ready")
        self.assertEqual(case_rows[0]["candidate_suggestion_count"], 1)
        self.assertEqual(counts["suggestion_status_counts"], {"candidate_ready": 1})

    def test_source_mismatch_is_not_executed(self):
        candidates, case_rows, counts = _assemble_suggestions(
            self.challenge,
            {"comments": [self._comment(existing_code="different source text")]},
        )

        self.assertEqual(candidates, {})
        self.assertEqual(case_rows[0]["assembly_status"], "no_applicable_suggestion")
        self.assertEqual(counts["suggestion_status_counts"], {"source_mismatch": 1})

    def test_unsupported_line_endings_are_not_executed(self):
        candidates, case_rows, counts = _assemble_suggestions(
            self.challenge,
            {"comments": [self._comment(suggestion_code="replacement\r\n")]},
        )

        self.assertEqual(candidates, {})
        self.assertEqual(case_rows[0]["assembly_status"], "no_applicable_suggestion")
        self.assertEqual(counts["suggestion_status_counts"], {"invalid_line_endings": 1})

    def test_multiple_non_overlapping_suggestions_apply_to_original_line_numbers(self):
        first = self._comment(
            start_line=3,
            end_line=3,
            existing_code='    "tenure_days": [20, 60, 30],',
            suggestion_code='    "tenure_days": [20, 60, 30],  # retained field\n',
        )
        second = self._comment()

        candidates, case_rows, counts = _assemble_suggestions(
            self.challenge, {"comments": [first, second]}
        )

        candidate = candidates["DPB-001"].decode("utf-8")
        self.assertIn('"tenure_days": [20, 60, 30],  # retained field', candidate)
        self.assertIn('"resolved_within_30d" not in model_features', candidate)
        self.assertEqual(case_rows[0]["candidate_suggestion_count"], 2)
        self.assertEqual(counts["suggestion_status_counts"]["candidate_ready"], 2)

    def test_overlapping_suggestions_are_rejected_as_a_case(self):
        second = self._comment(
            end_line=6,
            existing_code=(
                '    "resolved_within_30d": outcomes,\n'
                "}\n"
            ),
            suggestion_code="",
        )
        candidates, case_rows, counts = _assemble_suggestions(
            self.challenge, {"comments": [self._comment(), second]}
        )

        self.assertEqual(candidates, {})
        self.assertEqual(case_rows[0]["assembly_status"], "overlapping_suggestions")
        self.assertEqual(counts["suggestion_status_counts"], {"overlapping_suggestions": 2})

    def test_unlocalized_context_and_out_of_scope_comments_are_counted(self):
        context_case = next(
            json.loads(line)
            for line in (self.challenge / "cases.jsonl").read_text(encoding="utf-8").splitlines()
            if json.loads(line)["case_id"] == "DPB-052"
        )
        result = {"comments": [
            self._comment(start_line=0, end_line=0),
            {"path": context_case["context_files"][0], "start_line": 1, "end_line": 1},
            {"path": "README.md", "start_line": 1, "end_line": 1},
        ]}

        candidates, case_rows, counts = _assemble_suggestions(self.challenge, result)

        self.assertEqual(candidates, {})
        self.assertEqual(case_rows[0]["assembly_status"], "no_applicable_suggestion")
        self.assertEqual(counts["context_comment_count"], 1)
        self.assertEqual(counts["out_of_scope_comment_count"], 1)
        self.assertEqual(counts["suggestion_status_counts"], {"unlocalized": 1})

    def test_unsafe_result_path_is_rejected(self):
        with self.assertRaisesRegex(ReviewBenchError, "safe relative path"):
            _assemble_suggestions(
                self.challenge,
                {"comments": [self._comment(path="../outside.py")]},
            )

    def test_verification_uses_existing_patch_runner_and_drops_suggestion_text(self):
        result_path = self.root / "ocr.json"
        marker = "private suggestion content marker"
        result_path.write_text(json.dumps({
            "status": "complete",
            "comments": [self._comment(suggestion_code="")],
        }), encoding="utf-8")

        def fake_verify(challenge_dir, patches_dir, **kwargs):
            candidate = (patches_dir / "DPB-001.py").read_text(encoding="utf-8")
            self.assertNotIn('"resolved_within_30d": outcomes,', candidate)
            self.assertEqual(kwargs["image"], "python:test")
            return {"results": [{
                "case_id": "DPB-001",
                "status": "repair_passed",
                "patch_sha256": "a" * 64,
                "invariant_preserved": True,
                "container_exit_code": 0,
            }]}

        with patch(
            "reviewbench.ocr_suggestion_verification.verify_patches",
            side_effect=fake_verify,
        ):
            report = verify_open_code_review_suggestions(
                self.challenge, result_path, image="python:test"
            )

        self.assertEqual(report["format"], "data-pipeline-reviewbench-open-code-review-suggestion-verification")
        self.assertEqual(report["candidate_case_count"], 1)
        self.assertEqual(report["case_results"][0]["verification_status"], "repair_passed")
        self.assertNotIn(marker, json.dumps(report))

    def test_suggestions_reach_the_existing_restricted_patch_runner(self):
        result_path = self.root / "ocr.json"
        result_path.write_text(json.dumps({
            "status": "complete",
            "comments": [self._comment()],
        }), encoding="utf-8")
        commands = []

        def fake_docker(command, **kwargs):
            commands.append(command)
            if command[:3] == ["docker", "image", "inspect"]:
                return subprocess.CompletedProcess(
                    command, 0, '[{"Id":"sha256:test","RepoDigests":[]}]', ""
                )
            mount = command[command.index("--mount") + 1]
            candidate = Path(mount.removeprefix("type=bind,src=").split(",dst=", 1)[0])
            self.assertTrue(candidate.is_file())
            self.assertIn("--network=none", command)
            self.assertIn("--read-only", command)
            return subprocess.CompletedProcess(
                command, 0, "REVIEWBENCH_PATCH_EXIT:0\n", ""
            )

        with patch("reviewbench.patch_verification.subprocess.run", side_effect=fake_docker):
            report = verify_open_code_review_suggestions(self.challenge, result_path)

        self.assertEqual(report["verification"]["positive_repair_pass_count"], 1)
        self.assertEqual(report["verification"]["positive_patch_count"], 1)
        self.assertEqual(report["verification"]["negative_control_regression_count"], 0)
        self.assertEqual(
            report["case_results"][0]["static_quality"]["scope"],
            "primary Python source file",
        )
        self.assertGreater(len(commands), 1)

    def test_cli_writes_report_and_blocks_overwriting_result(self):
        result_path = self.root / "ocr.json"
        result_path.write_text('{"status":"complete","comments":[]}', encoding="utf-8")
        report_path = self.root / "report.json"
        expected = {"format": "test-report"}
        arguments = [
            "verify-open-code-review-suggestions",
            "--challenge", str(self.challenge),
            "--result", str(result_path),
            "--answer-key", str(ROOT / "answers/gold.jsonl"),
            "--out", str(report_path),
        ]
        with patch(
            "reviewbench.cli.verify_open_code_review_suggestions",
            return_value=expected,
        ):
            self.assertEqual(main(arguments), 0)
        self.assertEqual(json.loads(report_path.read_text(encoding="utf-8")), expected)
        self.assertEqual(main([*arguments[:-1], str(result_path)]), 2)
        self.assertEqual(result_path.read_text(encoding="utf-8"), '{"status":"complete","comments":[]}')


if __name__ == "__main__":
    unittest.main()
