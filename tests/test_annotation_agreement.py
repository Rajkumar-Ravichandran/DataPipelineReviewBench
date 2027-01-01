from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from reviewbench.annotation_agreement import (
    compare_annotations,
    create_annotation_template,
)
from reviewbench.cli import main
from reviewbench.core import ReviewBenchError, export_challenge

ROOT = Path(__file__).resolve().parents[1]


class AnnotationAgreementTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.challenge = self.root / "challenge"
        export_challenge(ROOT, self.challenge)
        self.reviewer_a = self.root / "reviewer-a"
        self.reviewer_b = self.root / "reviewer-b"
        create_annotation_template(self.challenge, self.reviewer_a)
        create_annotation_template(self.challenge, self.reviewer_b)
        self.case_ids = [
            json.loads(line)["case_id"]
            for line in (self.challenge / "cases.jsonl").read_text().splitlines()
        ]
        self.write_annotations(self.reviewer_a, {})
        self.write_annotations(self.reviewer_b, {})

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def write_annotations(
        self, reviewer: Path, findings_by_case: dict[str, list[dict[str, object]]]
    ) -> None:
        rows = [
            {
                "case_id": case_id,
                "findings": findings_by_case.get(case_id, []),
                "reviewed": True,
            }
            for case_id in self.case_ids
        ]
        (reviewer / "predictions.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
        )

    @staticmethod
    def finding(
        defect: str, start: int = 1, end: int | None = None
    ) -> dict[str, object]:
        return {"defect": defect, "start_line": start, "end_line": end or start}

    def test_template_is_complete_blinded_and_bound_to_challenge(self):
        template = self.root / "template-check"
        create_annotation_template(self.challenge, template)
        metadata = json.loads((template / "annotation.json").read_text())
        rows = [
            json.loads(line)
            for line in (template / "predictions.jsonl").read_text().splitlines()
        ]

        self.assertEqual(metadata["format"], "data-pipeline-reviewbench-annotation")
        self.assertEqual(len(rows), len(self.case_ids))
        self.assertTrue(all(row["findings"] == [] for row in rows))
        self.assertTrue(all(row["reviewed"] is False for row in rows))
        self.assertFalse((self.reviewer_a / "gold.jsonl").exists())

    def test_reports_case_presence_kappa_and_finding_agreement(self):
        self.write_annotations(
            self.reviewer_a,
            {
                "DPB-002": [self.finding("temporal_split", 4)],
                "DPB-003": [self.finding("target_leakage")],
                "DPB-001": [self.finding("group_split")],
            },
        )
        self.write_annotations(
            self.reviewer_b,
            {
                "DPB-002": [self.finding("temporal_split", 4)],
                "DPB-003": [self.finding("label_leakage")],
            },
        )

        report = compare_annotations(self.challenge, self.reviewer_a, self.reviewer_b)

        self.assertEqual(report["case_presence"]["both_with_findings"], 2)
        self.assertEqual(report["case_presence"]["reviewer_a_only"], 1)
        self.assertAlmostEqual(report["case_presence"]["cohen_kappa"], 0.79, places=2)
        self.assertEqual(report["finding_spans"]["overlapping_span_matches"], 2)
        self.assertEqual(report["finding_spans"]["same_family_matches"], 1)
        self.assertEqual(report["finding_spans"]["exact_span_matches"], 2)
        self.assertEqual(
            report["exact_annotation_agreement"]["matching_cases"],
            len(self.case_ids) - 2,
        )
        self.assertIn(
            {"case_id": "DPB-003", "reason": "defect_family"}, report["disagreements"]
        )
        self.assertNotIn("gold_findings", json.dumps(report))

    def test_reports_span_disagreement_when_ranges_overlap(self):
        self.write_annotations(
            self.reviewer_a, {"DPB-002": [self.finding("temporal_split", 4, 5)]}
        )
        self.write_annotations(
            self.reviewer_b, {"DPB-002": [self.finding("temporal_split", 5, 6)]}
        )

        report = compare_annotations(self.challenge, self.reviewer_a, self.reviewer_b)

        self.assertEqual(report["finding_spans"]["overlapping_span_matches"], 1)
        self.assertEqual(report["finding_spans"]["exact_span_matches"], 0)
        self.assertIn(
            {"case_id": "DPB-002", "reason": "source_span"}, report["disagreements"]
        )

    def test_one_reviewer_with_no_findings_gets_zero_overlap_f1(self):
        self.write_annotations(
            self.reviewer_a, {"DPB-002": [self.finding("temporal_split", 4)]}
        )

        report = compare_annotations(self.challenge, self.reviewer_a, self.reviewer_b)

        self.assertEqual(report["finding_spans"]["overlap_precision"], 0.0)
        self.assertIsNone(report["finding_spans"]["overlap_recall"])
        self.assertEqual(report["finding_spans"]["overlap_f1"], 0.0)

    def test_constant_case_presence_reports_undefined_kappa(self):
        report = compare_annotations(self.challenge, self.reviewer_a, self.reviewer_b)

        self.assertIsNone(report["case_presence"]["cohen_kappa"])
        self.assertEqual(report["case_presence"]["agreement_rate"], 1.0)

    def test_rejects_annotation_template_bound_to_another_challenge(self):
        metadata_path = self.reviewer_b / "annotation.json"
        metadata = json.loads(metadata_path.read_text())
        metadata["challenge_sha256"] = "0" * 64
        metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

        with self.assertRaisesRegex(ReviewBenchError, "does not match the challenge"):
            compare_annotations(self.challenge, self.reviewer_a, self.reviewer_b)

    def test_rejects_incomplete_duplicate_unknown_and_out_of_range_annotations(self):
        base_rows = [
            {"case_id": case_id, "findings": [], "reviewed": True}
            for case_id in self.case_ids
        ]
        cases = [
            base_rows[:-1],
            [*base_rows, base_rows[0]],
            [{**base_rows[0], "case_id": "UNKNOWN"}, *base_rows[1:]],
            [
                {
                    "case_id": "DPB-002",
                    "findings": [self.finding("temporal_split", 9999)],
                    "reviewed": True,
                },
                *base_rows[1:],
            ],
        ]
        expected_errors = (
            "do not cover case",
            "invalid case record",
            "invalid case record",
            "outside the source",
        )
        for rows, expected_error in zip(cases, expected_errors, strict=True):
            (self.reviewer_a / "predictions.jsonl").write_text(
                "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
            )
            with (
                self.subTest(error=expected_error),
                self.assertRaisesRegex(ReviewBenchError, expected_error),
            ):
                compare_annotations(self.challenge, self.reviewer_a, self.reviewer_b)

    def test_rejects_duplicate_findings_within_one_case(self):
        finding = self.finding("temporal_split", 4)
        self.write_annotations(self.reviewer_a, {"DPB-002": [finding, finding.copy()]})

        with self.assertRaisesRegex(ReviewBenchError, "duplicate finding"):
            compare_annotations(self.challenge, self.reviewer_a, self.reviewer_b)

    def test_rejects_unreviewed_template_case(self):
        rows = [
            {
                "case_id": case_id,
                "findings": [],
                "reviewed": case_id != "DPB-002",
            }
            for case_id in self.case_ids
        ]
        (self.reviewer_a / "predictions.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
        )

        with self.assertRaisesRegex(ReviewBenchError, "invalid case record"):
            compare_annotations(self.challenge, self.reviewer_a, self.reviewer_b)

    def test_rejects_same_template_used_for_both_reviewers(self):
        metadata_path = self.reviewer_b / "annotation.json"
        metadata_a = json.loads((self.reviewer_a / "annotation.json").read_text())
        metadata_b = json.loads(metadata_path.read_text())
        metadata_b["annotation_id"] = metadata_a["annotation_id"]
        metadata_path.write_text(json.dumps(metadata_b), encoding="utf-8")

        with self.assertRaisesRegex(ReviewBenchError, "separate annotation templates"):
            compare_annotations(self.challenge, self.reviewer_a, self.reviewer_b)

    def test_template_refuses_to_replace_existing_output(self):
        with self.assertRaisesRegex(ReviewBenchError, "already exists"):
            create_annotation_template(self.challenge, self.reviewer_a)

    def test_template_cannot_be_created_inside_the_challenge(self):
        with self.assertRaisesRegex(ReviewBenchError, "inside the challenge"):
            create_annotation_template(self.challenge, self.challenge / "reviewer")

    def test_cli_creates_and_writes_agreement_report(self):
        output = self.root / "agreement.json"

        status = main(
            [
                "compare-annotations",
                "--challenge",
                str(self.challenge),
                "--reviewer-a",
                str(self.reviewer_a),
                "--reviewer-b",
                str(self.reviewer_b),
                "--out",
                str(output),
            ]
        )

        self.assertEqual(status, 0)
        self.assertTrue(output.is_file())
        self.assertEqual(
            json.loads(output.read_text())["format"],
            "data-pipeline-reviewbench-annotation-agreement",
        )

    def test_cli_prepares_annotation_directory(self):
        output = self.root / "reviewer-c"

        status = main(
            [
                "prepare-annotations",
                "--challenge",
                str(self.challenge),
                "--out",
                str(output),
            ]
        )

        self.assertEqual(status, 0)
        self.assertTrue((output / "annotation.json").is_file())
        self.assertTrue((output / "predictions.jsonl").is_file())

    def test_cli_rejects_report_inside_blinded_input(self):
        status = main(
            [
                "compare-annotations",
                "--challenge",
                str(self.challenge),
                "--reviewer-a",
                str(self.reviewer_a),
                "--reviewer-b",
                str(self.reviewer_b),
                "--out",
                str(self.reviewer_a / "agreement.json"),
            ]
        )

        self.assertEqual(status, 2)
        self.assertFalse((self.reviewer_a / "agreement.json").exists())


if __name__ == "__main__":
    unittest.main()
