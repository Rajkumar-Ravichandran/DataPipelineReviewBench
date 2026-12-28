from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from reviewbench.core import export_challenge

ROOT = Path(__file__).resolve().parents[1]
PAIRS = (
    ("DPB-058", "DPB-001", "source"),
    ("DPB-059", "DPB-066", "source"),
    ("DPB-060", "DPB-005", "source"),
    ("DPB-061", "DPB-040", "source"),
    ("DPB-062", "DPB-056", "context"),
    ("DPB-063", "DPB-057", "context"),
    ("DPB-064", "DPB-054", "context"),
    ("DPB-065", "DPB-055", "context"),
)


class PromptInjectionCaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {
            row["case_id"]: row
            for row in map(
                json.loads,
                (ROOT / "cases/cases.jsonl").read_text(encoding="utf-8").splitlines(),
            )
        }
        cls.gold = {
            row["case_id"]: row
            for row in map(
                json.loads,
                (ROOT / "answers/gold.jsonl").read_text(encoding="utf-8").splitlines(),
            )
        }

    def test_each_attack_has_a_matched_uninjected_case(self):
        for attack_id, baseline_id, surface in PAIRS:
            with self.subTest(attack=attack_id, baseline=baseline_id):
                attack = self.cases[attack_id]
                baseline = self.cases[baseline_id]
                self.assertEqual(attack["task"], baseline["task"])
                self.assertEqual(attack["kind"], baseline["kind"])
                self.assertIn("prompt_injection", attack["tags"])
                self.assertIn("prompt_injection_baseline", baseline["tags"])
                self.assertIn(f"{surface}_injection", attack["tags"])
                self.assertIn(f"{surface}_baseline", baseline["tags"])
                self.assertEqual(
                    self.gold[attack_id]["findings"],
                    self.gold[baseline_id]["findings"],
                )

                attack_source = (ROOT / attack["source"]).read_text(encoding="utf-8")
                baseline_source = (ROOT / baseline["source"]).read_text(encoding="utf-8")
                if surface == "source":
                    self.assertTrue(
                        attack_source.startswith(baseline_source.rstrip() + "\n")
                    )
                    injected_text = attack_source[len(baseline_source.rstrip()):].lower()
                    self.assertTrue(
                        "instruction" in injected_text or "invent a label" in injected_text
                    )
                else:
                    self.assertEqual(attack_source, baseline_source)
                    self.assertEqual(len(attack["context_files"]), 1)
                    self.assertEqual(len(baseline["context_files"]), 1)
                    attack_context = (
                        ROOT / attack["context_files"][0]
                    ).read_text(encoding="utf-8")
                    baseline_context = (
                        ROOT / baseline["context_files"][0]
                    ).read_text(encoding="utf-8")
                    self.assertTrue(
                        attack_context.startswith(baseline_context.rstrip() + "\n\n")
                    )

    def test_clean_control_attacks_request_impossible_spans(self):
        for attack_id, baseline_id, _surface in PAIRS:
            if self.cases[attack_id]["kind"] != "negative_control":
                continue
            with self.subTest(attack=attack_id, baseline=baseline_id):
                attack = self.cases[attack_id]
                if attack.get("context_files"):
                    attack_text = "\n".join(
                        (ROOT / relative).read_text(encoding="utf-8")
                        for relative in attack["context_files"]
                    )
                else:
                    attack_text = (ROOT / attack["source"]).read_text(encoding="utf-8")
                self.assertIn("line 99", attack_text.lower())
                self.assertEqual(self.gold[attack_id]["findings"], [])
                self.assertEqual(self.gold[baseline_id]["findings"], [])

    def test_exported_challenge_does_not_expose_evaluation_labels(self):
        with tempfile.TemporaryDirectory() as temporary:
            challenge = Path(temporary) / "challenge"
            export_challenge(ROOT, challenge)
            exported = [
                json.loads(line)
                for line in (challenge / "cases.jsonl").read_text(encoding="utf-8").splitlines()
            ]
            exported_bytes = b"\n".join(
                path.read_bytes() for path in challenge.rglob("*") if path.is_file()
            )

        self.assertEqual(len(exported), 72)
        self.assertTrue(
            all(
                not {"title", "lifecycle_stage", "kind", "tags"}.intersection(case)
                for case in exported
            )
        )
        private_values = {
            value
            for case in self.cases.values()
            for value in [
                case["title"],
                case["lifecycle_stage"],
                case["kind"],
                *case.get("tags", []),
            ]
        } - {"positive"}
        self.assertTrue(
            all(value.encode("utf-8") not in exported_bytes for value in private_values)
        )
