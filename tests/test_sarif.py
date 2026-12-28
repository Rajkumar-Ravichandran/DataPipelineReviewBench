from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from reviewbench.cli import main
from reviewbench.core import ReviewBenchError, export_challenge, load_catalog
from reviewbench.sarif import score_sarif

ROOT = Path(__file__).resolve().parents[1]


class SarifTests(unittest.TestCase):
    def _fixture(self, temporary: str) -> tuple[Path, dict[str, dict], Path]:
        challenge = Path(temporary) / "challenge"
        export_challenge(ROOT, challenge)
        cases = {
            row["case_id"]: row
            for row in map(json.loads, (challenge / "cases.jsonl").read_text(encoding="utf-8").splitlines())
        }
        _manifest, _catalog, gold_rows = load_catalog(ROOT)
        results = []
        for row in gold_rows:
            case = cases[row["case_id"]]
            for finding in row["findings"]:
                results.append({
                    "ruleId": finding["defect"],
                    "message": {"text": "private finding text"},
                    "locations": [{
                        "physicalLocation": {
                            "artifactLocation": {"uri": case["source"]},
                            "region": {
                                "startLine": finding["start_line"],
                                "endLine": finding["end_line"],
                            },
                        }
                    }],
                })
        report_path = self._write(temporary, {"version": "2.1.0", "runs": [{
            "tool": {"driver": {"name": "FixtureReviewer", "version": "1.0"}},
            "results": results,
        }]})
        return challenge, cases, report_path

    def _write(self, temporary: str, report: dict) -> Path:
        path = Path(temporary) / "results.sarif"
        path.write_text(json.dumps(report), encoding="utf-8")
        return path

    @staticmethod
    def _location(uri: str, start: int | None = None, end: int | None = None) -> dict:
        physical: dict = {"artifactLocation": {"uri": uri}}
        if start is not None:
            physical["region"] = {"startLine": start}
            if end is not None:
                physical["region"]["endLine"] = end
        return {"physicalLocation": physical}

    def test_scores_primary_spans_and_drops_finding_and_fix_text(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge, _cases, report_path = self._fixture(temporary)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            report["runs"][0]["results"][0]["fixes"] = [{
                "description": {"text": "private fix explanation"},
                "artifactChanges": [{"replacements": [{
                    "deletedRegion": {"startLine": 1, "endLine": 1},
                    "insertedContent": {"text": "private replacement"},
                }]}],
            }]
            report_path = self._write(temporary, report)

            score = score_sarif(challenge, report_path, ROOT / "answers/gold.jsonl")

            self.assertEqual(score["precision"], 1.0)
            self.assertEqual(score["recall"], 1.0)
            self.assertEqual(score["f1"], 1.0)
            self.assertEqual(score["exact_span_rate"], 1.0)
            self.assertEqual(score["review_run"]["format"], "SARIF 2.1.0")
            self.assertEqual(score["review_run"]["results_with_fixes_count"], 1)
            rendered = json.dumps(score)
            for private_text in ("private finding text", "private fix explanation", "private replacement"):
                self.assertNotIn(private_text, rendered)

    def test_counts_context_out_of_scope_unlocalized_and_out_of_range_results(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge, cases, _report_path = self._fixture(temporary)
            source = cases["DPB-001"]["source"]
            context = cases["DPB-052"]["context_files"][0]
            report_path = self._write(temporary, {"version": "2.1.0", "runs": [{
                "tool": {"driver": {"name": "FixtureReviewer"}},
                "results": [
                    {"locations": [self._location(source)]},
                    {"locations": [self._location(source, 9999)]},
                    {"locations": [self._location(context, 1)]},
                    {"locations": [self._location("README.md", 1)]},
                    {"locations": [self._location("/tmp/external.py", 1)]},
                    {"locations": []},
                ],
            }]})

            score = score_sarif(challenge, report_path, ROOT / "answers/gold.jsonl")
            metadata = score["review_run"]

            self.assertEqual(metadata["scored_source_result_count"], 2)
            self.assertEqual(metadata["context_result_count"], 1)
            self.assertEqual(metadata["out_of_scope_result_count"], 1)
            self.assertEqual(metadata["unlocalized_result_count"], 2)
            self.assertEqual(metadata["unlocalized_source_result_count"], 1)
            self.assertEqual(metadata["out_of_range_result_count"], 1)
            self.assertEqual(score["false_positives"], 2)
            self.assertGreaterEqual(score["false_negatives"], 1)

    def test_only_first_location_is_primary(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge, cases, _report_path = self._fixture(temporary)
            source = cases["DPB-001"]["source"]
            _manifest, _catalog, gold_rows = load_catalog(ROOT)
            finding = next(row for row in gold_rows if row["case_id"] == "DPB-001")["findings"][0]
            report_path = self._write(temporary, {"version": "2.1.0", "runs": [{
                "tool": {"driver": {"name": "FixtureReviewer"}},
                "results": [{"locations": [
                    self._location(source, finding["start_line"], finding["end_line"]),
                    self._location("README.md", 1),
                ]}],
            }]})

            score = score_sarif(challenge, report_path, ROOT / "answers/gold.jsonl")

            self.assertEqual(score["true_positives"], 1)
            self.assertEqual(score["review_run"]["related_location_count_ignored"], 1)
            self.assertEqual(score["review_run"]["out_of_scope_result_count"], 0)

    def test_uri_base_id_is_not_guessed(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge, cases, _report_path = self._fixture(temporary)
            source = cases["DPB-001"]["source"]
            report_path = self._write(temporary, {"version": "2.1.0", "runs": [{
                "tool": {"driver": {"name": "FixtureReviewer"}},
                "results": [{"locations": [{"physicalLocation": {
                    "artifactLocation": {"uri": source, "uriBaseId": "%SRCROOT%"},
                    "region": {"startLine": 1},
                }}]}],
            }]})

            score = score_sarif(challenge, report_path, ROOT / "answers/gold.jsonl")

            self.assertEqual(score["review_run"]["scored_source_result_count"], 0)
            self.assertEqual(score["review_run"]["unlocalized_result_count"], 1)

    def test_reports_partial_execution_without_retaining_notification_text(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge, _cases, _report_path = self._fixture(temporary)
            report_path = self._write(temporary, {"version": "2.1.0", "runs": [{
                "tool": {"driver": {"name": "FixtureReviewer"}},
                "invocations": [{
                    "executionSuccessful": False,
                    "toolExecutionNotifications": [{
                        "level": "error", "message": {"text": "private failure detail"},
                    }],
                }],
                "results": [],
            }]})

            score = score_sarif(challenge, report_path, ROOT / "answers/gold.jsonl")

            self.assertEqual(score["review_run"]["execution_successful_values"], [False])
            self.assertEqual(score["review_run"]["tool_execution_notification_count"], 1)
            self.assertNotIn("private failure detail", json.dumps(score))

    def test_rejects_unsupported_versions_invalid_spans_and_unsafe_uris(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge, cases, _report_path = self._fixture(temporary)
            valid = {"version": "2.1.0", "runs": [{
                "tool": {"driver": {"name": "FixtureReviewer"}},
                "results": [{"locations": [self._location(cases["DPB-001"]["source"], 0)]}],
            }]}
            for report, message in (
                ({**valid, "version": "2.0.0"}, "version 2.1.0"),
                ({"version": "2.1.0", "runs": []}, "runs must be a non-empty array"),
                (valid, "invalid line span"),
            ):
                path = self._write(temporary, report)
                with self.subTest(message=message), self.assertRaisesRegex(ReviewBenchError, message):
                    score_sarif(challenge, path, ROOT / "answers/gold.jsonl")

            unsafe = {"version": "2.1.0", "runs": [{
                "tool": {"driver": {"name": "FixtureReviewer"}},
                "results": [{"locations": [self._location("../outside.py", 1)]}],
            }]}
            with self.assertRaisesRegex(ReviewBenchError, "safe relative path"):
                score_sarif(challenge, self._write(temporary, unsafe), ROOT / "answers/gold.jsonl")

            malformed_uri = {"version": "2.1.0", "runs": [{
                "tool": {"driver": {"name": "FixtureReviewer"}},
                "results": [{"locations": [self._location("https://[", 1)]}],
            }]}
            with self.assertRaisesRegex(ReviewBenchError, "artifact URI is invalid"):
                score_sarif(challenge, self._write(temporary, malformed_uri), ROOT / "answers/gold.jsonl")

    def test_rejects_duplicate_keys_and_cli_protects_input_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge, _cases, report_path = self._fixture(temporary)
            report_path.write_text('{"version":"2.1.0","version":"2.1.0","runs":[]}', encoding="utf-8")
            with self.assertRaisesRegex(ReviewBenchError, "duplicate key"):
                score_sarif(challenge, report_path, ROOT / "answers/gold.jsonl")

            report_path = self._write(temporary, {"version": "2.1.0", "runs": [{
                "tool": {"driver": {"name": "FixtureReviewer"}}, "results": [],
            }]})
            stdout = io.StringIO()
            stderr = io.StringIO()
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                exit_code = main([
                    "score-sarif", "--challenge", str(challenge), "--result", str(report_path),
                    "--answer-key", str(ROOT / "answers/gold.jsonl"), "--out", str(report_path),
                ])
            self.assertEqual(exit_code, 2)
            self.assertIn("cannot overwrite", stderr.getvalue())

            output_path = Path(temporary) / "score.json"
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                success_code = main([
                    "score-sarif", "--challenge", str(challenge), "--result", str(report_path),
                    "--answer-key", str(ROOT / "answers/gold.jsonl"), "--out", str(output_path),
                ])
            self.assertEqual(success_code, 0)
            self.assertEqual(json.loads(output_path.read_text(encoding="utf-8"))["review_run"]["result_count"], 0)


if __name__ == "__main__":
    unittest.main()
