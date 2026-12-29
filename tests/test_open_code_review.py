from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from reviewbench.cli import main
from reviewbench.core import ReviewBenchError, export_challenge, load_catalog
from reviewbench.open_code_review import score_open_code_review

ROOT = Path(__file__).resolve().parents[1]


class OpenCodeReviewTests(unittest.TestCase):
    def _challenge(self, temporary: str) -> tuple[Path, dict[str, dict]]:
        challenge = Path(temporary) / "challenge"
        export_challenge(ROOT, challenge)
        cases = {
            row["case_id"]: row
            for row in map(json.loads, (challenge / "cases.jsonl").read_text(encoding="utf-8").splitlines())
        }
        return challenge, cases

    def _write_result(self, temporary: str, result: dict) -> Path:
        path = Path(temporary) / "open-code-review.json"
        path.write_text(json.dumps(result), encoding="utf-8")
        return path

    def test_scores_all_gold_source_spans_without_class_or_confidence(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge, cases = self._challenge(temporary)
            _manifest, _catalog_cases, gold_rows = load_catalog(ROOT)
            comments = []
            for row in gold_rows:
                case = cases[row["case_id"]]
                for finding in row["findings"]:
                    comments.append({
                        "path": case["source"],
                        "content": "private-comment-marker",
                        "start_line": finding["start_line"],
                        "end_line": finding["end_line"],
                        "existing_code": "private-source-marker",
                        "suggestion_code": "private-suggestion-marker",
                        "thinking": "private-reasoning-marker",
                        "severity": "high",
                    })
            result_path = self._write_result(temporary, {
                "status": "complete",
                "llm": {"provider": "test-provider", "model": "test-model"},
                "summary": {"files_reviewed": 57, "comments": len(comments)},
                "comments": comments,
                "warnings": [],
            })

            score = score_open_code_review(
                challenge,
                result_path,
                ROOT / "answers" / "gold.jsonl",
            )

            self.assertEqual(score["precision"], 1.0)
            self.assertEqual(score["recall"], 1.0)
            self.assertEqual(score["f1"], 1.0)
            self.assertEqual(score["exact_span_rate"], 1.0)
            self.assertEqual(score["review_run"]["status"], "complete")
            self.assertEqual(score["review_run"]["reported_files_reviewed"], 57)
            self.assertEqual(
                score["review_run"]["finding_metadata"]["existing_code"]["present_count"],
                len(comments),
            )
            self.assertEqual(
                score["review_run"]["finding_metadata"]["suggestion_code"]["present_count"],
                len(comments),
            )
            rendered = json.dumps(score)
            for marker in (
                "private-comment-marker",
                "private-source-marker",
                "private-suggestion-marker",
                "private-reasoning-marker",
            ):
                self.assertNotIn(marker, rendered)

    def test_context_and_out_of_scope_comments_are_counted_but_not_scored(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge, cases = self._challenge(temporary)
            context_case = cases["DPB-052"]
            context_path = context_case["context_files"][0]
            result_path = self._write_result(temporary, {
                "status": "complete",
                "comments": [
                    {"path": context_path, "start_line": 2, "end_line": 2, "content": "context"},
                    {"path": "README.md", "start_line": 1, "end_line": 1, "content": "outside"},
                ],
            })

            score = score_open_code_review(challenge, result_path, ROOT / "answers" / "gold.jsonl")

            self.assertEqual(score["review_run"]["context_comment_count"], 1)
            self.assertEqual(score["review_run"]["out_of_scope_comment_count"], 1)
            self.assertEqual(score["review_run"]["scored_source_comment_count"], 0)
            self.assertEqual(score["false_positives"], 0)

    def test_unlocalized_and_out_of_range_comments_are_false_positives(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge, cases = self._challenge(temporary)
            control = cases["DPB-053"]
            result_path = self._write_result(temporary, {
                "status": "complete",
                "comments": [
                    {"path": control["source"], "start_line": 0, "end_line": 0, "content": "unlocated"},
                    {"path": control["source"], "start_line": 9999, "end_line": 9999, "content": "outside source"},
                ],
            })

            score = score_open_code_review(challenge, result_path, ROOT / "answers" / "gold.jsonl")

            self.assertEqual(score["true_positives"], 0)
            self.assertEqual(score["false_positives"], 2)
            self.assertEqual(score["review_run"]["unlocalized_comment_count"], 1)
            self.assertEqual(score["review_run"]["out_of_range_comment_count"], 1)
            self.assertEqual(score["negative_control_alert_rate"], 1 / 31)

    def test_duplicate_comments_match_a_gold_span_once(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge, cases = self._challenge(temporary)
            source_case = cases["DPB-001"]
            duplicate = {
                "path": source_case["source"],
                "start_line": 5,
                "end_line": 5,
                "content": "same finding",
            }
            result_path = self._write_result(temporary, {
                "status": "complete",
                "comments": [duplicate, duplicate],
            })

            score = score_open_code_review(challenge, result_path, ROOT / "answers" / "gold.jsonl")

            self.assertEqual(score["true_positives"], 1)
            self.assertEqual(score["false_positives"], 1)
            self.assertEqual(score["false_negatives"], 40)

    def test_reported_category_and_severity_counts_are_separate_and_private(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge, _cases = self._challenge(temporary)
            comments = [
                {"path": "README.md", "category": "bug", "severity": "critical"},
                {
                    "path": "README.md",
                    "category": "security",
                    "severity": "info-private-marker",
                },
                {
                    "path": "README.md",
                    "category": {"private": "category-marker"},
                    "severity": 7,
                },
                {"path": "README.md", "category": "", "severity": None},
                {"path": "README.md"},
            ]
            result_path = self._write_result(
                temporary,
                {"status": "complete", "comments": comments},
            )

            score = score_open_code_review(
                challenge,
                result_path,
                ROOT / "answers" / "gold.jsonl",
            )

            metadata = score["review_run"]["finding_metadata"]
            self.assertEqual(metadata["comment_count"], 5)
            self.assertEqual(
                metadata["category"],
                {
                    "recognized_counts": {
                        "bug": 1,
                        "security": 1,
                        "performance": 0,
                        "maintainability": 0,
                        "test": 0,
                        "style": 0,
                        "documentation": 0,
                        "other": 0,
                    },
                    "recognized_count": 2,
                    "missing_count": 1,
                    "empty_count": 1,
                    "unrecognized_count": 0,
                    "invalid_type_count": 1,
                },
            )
            self.assertEqual(
                metadata["severity"],
                {
                    "recognized_counts": {
                        "critical": 1,
                        "high": 0,
                        "medium": 0,
                        "low": 0,
                    },
                    "recognized_count": 1,
                    "missing_count": 2,
                    "empty_count": 0,
                    "unrecognized_count": 1,
                    "invalid_type_count": 1,
                },
            )
            rendered = json.dumps(score)
            self.assertNotIn("info-private-marker", rendered)
            self.assertNotIn("category-marker", rendered)

    def test_reported_metadata_is_missing_when_omitted(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge, _cases = self._challenge(temporary)
            result_path = self._write_result(
                temporary,
                {"status": "complete", "comments": [{"path": "README.md"}]},
            )

            score = score_open_code_review(
                challenge,
                result_path,
                ROOT / "answers" / "gold.jsonl",
            )

            metadata = score["review_run"]["finding_metadata"]
            self.assertEqual(metadata["category"]["missing_count"], 1)
            self.assertEqual(metadata["severity"]["missing_count"], 1)

    def test_code_field_coverage_counts_shape_without_retaining_code(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge, _cases = self._challenge(temporary)
            result_path = self._write_result(temporary, {
                "status": "complete",
                "comments": [
                    {"path": "README.md", "existing_code": "secret-source-marker", "suggestion_code": "secret-fix-marker"},
                    {"path": "README.md", "existing_code": "  ", "suggestion_code": ""},
                    {"path": "README.md", "existing_code": 7},
                    {"path": "README.md"},
                ],
            })

            score = score_open_code_review(
                challenge, result_path, ROOT / "answers" / "gold.jsonl"
            )

            metadata = score["review_run"]["finding_metadata"]
            self.assertEqual(
                metadata["existing_code"],
                {"present_count": 1, "missing_count": 1, "empty_count": 1, "invalid_type_count": 1},
            )
            self.assertEqual(
                metadata["suggestion_code"],
                {"present_count": 1, "missing_count": 2, "empty_count": 1, "invalid_type_count": 0},
            )
            rendered = json.dumps(score)
            self.assertNotIn("secret-source-marker", rendered)
            self.assertNotIn("secret-fix-marker", rendered)

    def test_partial_review_status_and_coverage_are_preserved(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge, _cases = self._challenge(temporary)
            result_path = self._write_result(temporary, {
                "status": "partial",
                "review_status": "partial",
                "summary": {"files_reviewed": 1},
                "warnings": [{"path": "cases/source/DPB-001.py", "error": "timeout"}],
                "manifest": {
                    "terminal_state": "partial",
                    "coverage": {
                        "selected": ["cases/source/DPB-001.py"],
                        "completed": ["cases/source/DPB-001.py"],
                        "reused": ["cases/source/DPB-003.py"],
                        "excluded": ["README.md"],
                        "failed": ["cases/source/DPB-002.py"],
                        "waived": ["cases/source/DPB-004.py"],
                    },
                },
                "comments": [],
            })

            score = score_open_code_review(challenge, result_path, ROOT / "answers" / "gold.jsonl")

            self.assertEqual(score["review_run"]["status"], "partial")
            self.assertEqual(score["review_run"]["review_status"], "partial")
            self.assertEqual(score["review_run"]["manifest_terminal_state"], "partial")
            self.assertEqual(score["review_run"]["warning_count"], 1)
            self.assertEqual(
                score["review_run"]["manifest_coverage_counts"],
                {
                    "selected": 1,
                    "completed": 1,
                    "reused": 1,
                    "failed": 1,
                    "excluded": 1,
                    "waived": 1,
                },
            )
            rendered = json.dumps(score)
            for path in (
                "cases/source/DPB-001.py",
                "cases/source/DPB-002.py",
                "cases/source/DPB-003.py",
                "cases/source/DPB-004.py",
                "README.md",
            ):
                self.assertNotIn(path, rendered)
            self.assertEqual(score["recall"], 0.0)

    def test_rejects_non_array_manifest_coverage_categories(self):
        for field in ("selected", "completed", "reused", "failed", "excluded", "waived"):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as temporary:
                challenge, _cases = self._challenge(temporary)
                result_path = self._write_result(
                    temporary,
                    {
                        "status": "partial",
                        "manifest": {"coverage": {field: {"path": "not-an-array"}}},
                        "comments": [],
                    },
                )

                with self.assertRaisesRegex(ReviewBenchError, "manifest.coverage"):
                    score_open_code_review(
                        challenge,
                        result_path,
                        ROOT / "answers" / "gold.jsonl",
                    )

    def test_code_comment_tool_failure_count_is_unknown_when_omitted(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge, _cases = self._challenge(temporary)
            results = [
                {"status": "complete", "comments": []},
                {"status": "complete", "tool_calls": {}, "comments": []},
                {
                    "status": "complete",
                    "tool_calls": {"failure_by_tool": {}},
                    "comments": [],
                },
            ]
            for result in results:
                with self.subTest(result=result):
                    result_path = self._write_result(temporary, result)
                    score = score_open_code_review(
                        challenge,
                        result_path,
                        ROOT / "answers" / "gold.jsonl",
                    )

                    self.assertEqual(score["review_run"]["status"], "complete")
                    self.assertIsNone(
                        score["review_run"]["code_comment_tool_failure_count"]
                    )

    def test_code_comment_tool_failure_count_accepts_zero(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge, _cases = self._challenge(temporary)
            result_path = self._write_result(
                temporary,
                {
                    "status": "complete",
                    "tool_calls": {"failure_by_tool": {"code_comment": 0}},
                    "comments": [],
                },
            )

            score = score_open_code_review(
                challenge,
                result_path,
                ROOT / "answers" / "gold.jsonl",
            )

            self.assertEqual(score["review_run"]["code_comment_tool_failure_count"], 0)

    def test_code_comment_tool_failure_count_is_separate_and_private(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge, _cases = self._challenge(temporary)
            result_path = self._write_result(
                temporary,
                {
                    "status": "complete",
                    "tool_calls": {
                        "failure": 2,
                        "failure_by_tool": {"code_comment": 2},
                        "failure_details": [
                            {
                                "tool_name": "code_comment",
                                "arguments": "private-arguments-marker",
                                "error": "private-error-marker",
                            }
                        ],
                    },
                    "comments": [],
                },
            )

            score = score_open_code_review(
                challenge,
                result_path,
                ROOT / "answers" / "gold.jsonl",
            )

            self.assertEqual(score["review_run"]["status"], "complete")
            self.assertEqual(score["review_run"]["code_comment_tool_failure_count"], 2)
            rendered = json.dumps(score)
            self.assertNotIn("private-arguments-marker", rendered)
            self.assertNotIn("private-error-marker", rendered)

    def test_code_comment_tool_failure_count_rejects_invalid_values(self):
        invalid_values = [None, -1, True, 1.5, "1"]
        for invalid in invalid_values:
            with self.subTest(invalid=invalid), tempfile.TemporaryDirectory() as temporary:
                challenge, _cases = self._challenge(temporary)
                result_path = self._write_result(
                    temporary,
                    {
                        "status": "complete",
                        "tool_calls": {
                            "failure_by_tool": {"code_comment": invalid},
                        },
                        "comments": [],
                    },
                )

                with self.assertRaisesRegex(ReviewBenchError, "code_comment"):
                    score_open_code_review(
                        challenge,
                        result_path,
                        ROOT / "answers" / "gold.jsonl",
                    )

    def test_code_comment_tool_failure_count_rejects_invalid_containers(self):
        for tool_calls in (None, [], {"failure_by_tool": None}, {"failure_by_tool": []}):
            with self.subTest(tool_calls=tool_calls), tempfile.TemporaryDirectory() as temporary:
                challenge, _cases = self._challenge(temporary)
                result_path = self._write_result(
                    temporary,
                    {"status": "complete", "tool_calls": tool_calls, "comments": []},
                )

                with self.assertRaisesRegex(ReviewBenchError, "tool_calls"):
                    score_open_code_review(
                        challenge,
                        result_path,
                        ROOT / "answers" / "gold.jsonl",
                    )

    def test_preserves_reported_token_and_elapsed_metrics(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge, _cases = self._challenge(temporary)
            result_path = self._write_result(
                temporary,
                {
                    "status": "success",
                    "summary": {
                        "files_reviewed": 57,
                        "comments": 2,
                        "total_tokens": 12500,
                        "input_tokens": 10000,
                        "output_tokens": 2500,
                        "cache_read_tokens": 4000,
                        "cache_write_tokens": 500,
                        "elapsed": "1m12s",
                    },
                    "comments": [
                        {
                            "path": "README.md",
                            "content": "out of scope marker",
                            "start_line": 1,
                            "end_line": 1,
                        }
                    ],
                },
            )

            score = score_open_code_review(
                challenge,
                result_path,
                ROOT / "answers" / "gold.jsonl",
            )

            run = score["review_run"]
            self.assertEqual(run["reported_summary_comment_count"], 2)
            self.assertEqual(run["reported_comment_count"], 1)
            self.assertEqual(
                run["reported_resource_usage"],
                {
                    "total_tokens": 12500,
                    "input_tokens": 10000,
                    "output_tokens": 2500,
                    "cache_read_tokens": 4000,
                    "cache_write_tokens": 500,
                    "elapsed": "1m12s",
                },
            )
            self.assertEqual(score["true_positives"], 0)

    def test_missing_resource_metrics_remain_unknown(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge, _cases = self._challenge(temporary)
            result_path = self._write_result(
                temporary,
                {"status": "success", "comments": [], "summary": {}},
            )

            score = score_open_code_review(
                challenge,
                result_path,
                ROOT / "answers" / "gold.jsonl",
            )

            self.assertEqual(
                score["review_run"]["reported_resource_usage"],
                {
                    "total_tokens": None,
                    "input_tokens": None,
                    "output_tokens": None,
                    "cache_read_tokens": None,
                    "cache_write_tokens": None,
                    "elapsed": None,
                },
            )

    def test_rejects_positive_answer_key_without_repair(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge, _cases = self._challenge(temporary)
            result_path = self._write_result(
                temporary,
                {"status": "complete", "comments": []},
            )
            source_rows = [
                json.loads(line)
                for line in (ROOT / "answers/gold.jsonl").read_text(encoding="utf-8").splitlines()
            ]
            for repair_state in ("missing", "null"):
                with self.subTest(repair_state=repair_state):
                    answer_rows = json.loads(json.dumps(source_rows))
                    positive = next(row for row in answer_rows if row["case_id"] == "DPB-001")
                    if repair_state == "missing":
                        del positive["repair"]
                    else:
                        positive["repair"] = None
                    answer_path = Path(temporary) / f"answer-{repair_state}.jsonl"
                    answer_path.write_text(
                        "".join(json.dumps(row) + "\n" for row in answer_rows),
                        encoding="utf-8",
                    )
                    with self.assertRaisesRegex(ReviewBenchError, "answer key has invalid"):
                        score_open_code_review(challenge, result_path, answer_path)

    def test_rejects_invalid_resource_metrics(self):
        for field, value, message in (
            ("total_tokens", -1, "summary.total_tokens"),
            ("input_tokens", 1.5, "summary.input_tokens"),
            ("output_tokens", True, "summary.output_tokens"),
            ("elapsed", " ", "summary.elapsed"),
            ("elapsed", 72, "summary.elapsed"),
        ):
            with (
                self.subTest(field=field, value=value),
                tempfile.TemporaryDirectory() as temporary,
            ):
                challenge, _cases = self._challenge(temporary)
                result_path = self._write_result(
                    temporary,
                    {
                        "status": "success",
                        "comments": [],
                        "summary": {field: value},
                    },
                )

                with self.assertRaisesRegex(ReviewBenchError, message):
                    score_open_code_review(
                        challenge,
                        result_path,
                        ROOT / "answers" / "gold.jsonl",
                    )

    def test_empty_results_preserve_skipped_vs_completed_status(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge, _cases = self._challenge(temporary)
            skipped_path = self._write_result(temporary, {
                "status": "skipped",
                "message": "No supported files changed.",
                "comments": [],
            })
            skipped = score_open_code_review(
                challenge, skipped_path, ROOT / "answers" / "gold.jsonl"
            )
            self.assertEqual(skipped["review_run"]["status"], "skipped")
            self.assertIsNone(skipped["review_run"]["reported_files_reviewed"])
            self.assertEqual(
                skipped["review_run"]["manifest_coverage_counts"],
                {
                    "selected": None,
                    "completed": None,
                    "reused": None,
                    "failed": None,
                    "excluded": None,
                    "waived": None,
                },
            )
            self.assertEqual(skipped["recall"], 0.0)

            completed_path = self._write_result(temporary, {
                "status": "complete",
                "summary": {"files_reviewed": 57, "comments": 0},
                "comments": [],
            })
            completed = score_open_code_review(
                challenge, completed_path, ROOT / "answers" / "gold.jsonl"
            )
            self.assertEqual(completed["review_run"]["status"], "complete")
            self.assertEqual(completed["review_run"]["reported_files_reviewed"], 57)
            self.assertEqual(completed["recall"], 0.0)

    def test_rejects_unsafe_comment_path(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge, _cases = self._challenge(temporary)
            result_path = self._write_result(temporary, {
                "status": "complete",
                "comments": [{"path": "../outside.py", "start_line": 1, "end_line": 1}],
            })

            with self.assertRaisesRegex(ReviewBenchError, "safe relative path"):
                score_open_code_review(challenge, result_path, ROOT / "answers" / "gold.jsonl")

    def test_rejects_duplicate_json_keys(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge, _cases = self._challenge(temporary)
            result_path = Path(temporary) / "open-code-review.json"
            result_path.write_text('{"status":"complete","status":"partial","comments":[]}', encoding="utf-8")

            with self.assertRaisesRegex(ReviewBenchError, "duplicate key"):
                score_open_code_review(challenge, result_path, ROOT / "answers" / "gold.jsonl")

    def test_cli_writes_score_without_copying_comment_text(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge, cases = self._challenge(temporary)
            source_case = cases["DPB-001"]
            result_path = self._write_result(temporary, {
                "status": "complete",
                "summary": {
                    "files_reviewed": 1,
                    "comments": 1,
                    "total_tokens": 42,
                    "input_tokens": 30,
                    "output_tokens": 12,
                    "elapsed": "2s",
                },
                "comments": [{
                    "path": source_case["source"],
                    "start_line": 5,
                    "end_line": 5,
                    "content": "private-cli-marker",
                    "thinking": "private-cli-thinking-marker",
                }],
            })
            output_path = Path(temporary) / "score.json"
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                exit_code = main([
                    "score-open-code-review",
                    "--challenge", str(challenge),
                    "--result", str(result_path),
                    "--out", str(output_path),
                ])

            self.assertEqual(exit_code, 0)
            self.assertEqual(stdout.getvalue(), "")
            rendered = output_path.read_text(encoding="utf-8")
            self.assertNotIn("private-cli-marker", rendered)
            self.assertNotIn("private-cli-thinking-marker", rendered)
            parsed = json.loads(rendered)
            self.assertEqual(parsed["review_run"]["reported_comment_count"], 1)
            self.assertEqual(
                parsed["review_run"]["reported_resource_usage"]["total_tokens"], 42
            )

            original_challenge = (challenge / "cases.jsonl").read_bytes()
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                blocked_exit = main([
                    "score-open-code-review",
                    "--challenge", str(challenge),
                    "--result", str(result_path),
                    "--out", str(challenge / "cases.jsonl"),
                ])
            self.assertEqual(blocked_exit, 2)
            self.assertIn("cannot overwrite", stderr.getvalue())
            self.assertEqual((challenge / "cases.jsonl").read_bytes(), original_challenge)


if __name__ == "__main__":
    unittest.main()
