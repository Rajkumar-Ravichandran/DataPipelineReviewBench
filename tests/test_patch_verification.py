from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from reviewbench.cli import main
from reviewbench.core import ReviewBenchError, export_challenge
from reviewbench.patch_verification import _RUNNER, verify_patches
from reviewbench.static_quality import compare_python_sources, measure_python_source

ROOT = Path(__file__).resolve().parents[1]


class PatchVerificationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.challenge = self.root / "challenge"
        self.patches = self.root / "patches"
        self.answer_key = ROOT / "answers/gold.jsonl"
        self.answer_kinds = {
            row["case_id"]: row["kind"]
            for row in map(json.loads, self.answer_key.read_text(encoding="utf-8").splitlines())
        }
        self.patches.mkdir()
        export_challenge(ROOT, self.challenge)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def _fake_docker(self, passing_sources: set[bytes]):
        commands: list[list[str]] = []

        def run(command, **kwargs):
            commands.append(command)
            if command[:3] == ["docker", "image", "inspect"]:
                return subprocess.CompletedProcess(
                    command, 0, '[{"Id":"sha256:test","RepoDigests":[]}]', ""
                )
            self.assertEqual(command[:2], ["docker", "run"])
            mount = command[command.index("--mount") + 1]
            mounted_file = Path(mount.removeprefix("type=bind,src=").split(",dst=", 1)[0])
            source = mounted_file.read_bytes()
            exit_code = 0 if source in passing_sources else 1
            output = f"REVIEWBENCH_PATCH_EXIT:{exit_code}\n"
            return subprocess.CompletedProcess(command, 0, output, "")

        return run, commands

    def test_repair_replacement_passes_and_container_has_restrictions(self):
        original_positive = (self.challenge / "cases/source/DPB-001.py").read_bytes()
        repair = original_positive.replace(b'    "resolved_within_30d": outcomes,\n', b"")
        (self.patches / "DPB-001.py").write_bytes(repair)
        challenge_cases = [
            json.loads(line)
            for line in (self.challenge / "cases.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        clean_sources = {
            (self.challenge / case["source"]).read_bytes()
            for case in challenge_cases
            if self.answer_kinds[case["case_id"]] == "negative_control"
        }
        fake_run, commands = self._fake_docker(clean_sources | {repair})

        with patch("reviewbench.patch_verification.subprocess.run", side_effect=fake_run):
            result = verify_patches(self.challenge, self.patches)

        self.assertEqual(result["positive_patch_count"], 1)
        self.assertEqual(result["positive_repair_pass_count"], 1)
        self.assertEqual(result["positive_repair_pass_rate"], 1.0)
        self.assertEqual(result["negative_control_pass_count"], result["negative_control_count"])
        self.assertEqual(result["negative_control_regression_count"], 0)
        row = next(row for row in result["results"] if row["case_id"] == "DPB-001")
        self.assertEqual(row["static_quality"]["scope"], "primary Python source file")
        self.assertEqual(
            row["static_quality"]["after"]["source_lines"],
            row["static_quality"]["before"]["source_lines"] - 1,
        )
        self.assertEqual(row["static_quality"]["delta"]["source_lines"], -1)
        self.assertIn("not a quality score", row["static_quality"]["interpretation"])
        self.assertTrue(result["network_disabled"])
        self.assertEqual(result["docker_image_id"], "sha256:test")
        run_commands = [command for command in commands if command[1] == "run"]
        self.assertEqual(len(run_commands), result["negative_control_count"] + 1)
        mount = run_commands[0][run_commands[0].index("--mount") + 1]
        source_path = Path(
            mount.removeprefix("type=bind,src=").split(",dst=", 1)[0]
        )
        self.assertTrue(source_path.is_relative_to(Path.home()))
        for option in (
            "--network=none", "--read-only", "--cap-drop=ALL",
            "--security-opt=no-new-privileges", "--pids-limit=32", "--memory=128m",
            "--user=65534:65534",
        ):
            self.assertIn(option, run_commands[0])

    def test_bad_patch_fails_and_clean_control_regression_is_counted(self):
        unchanged_positive = (self.challenge / "cases/source/DPB-001.py").read_bytes()
        (self.patches / "DPB-001.py").write_bytes(unchanged_positive)
        clean_control = (self.challenge / "cases/source/DPB-053.py").read_text(encoding="utf-8")
        regressing_control = clean_control.replace(
            "return gross_revenue - refunded", "return gross_revenue + refunded"
        )
        (self.patches / "DPB-053.py").write_text(regressing_control, encoding="utf-8")
        challenge_cases = [
            json.loads(line)
            for line in (self.challenge / "cases.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        clean_sources = {
            (self.challenge / case["source"]).read_bytes()
            for case in challenge_cases
            if self.answer_kinds[case["case_id"]] == "negative_control"
        }
        fake_run, _commands = self._fake_docker(clean_sources)

        with patch("reviewbench.patch_verification.subprocess.run", side_effect=fake_run):
            result = verify_patches(self.challenge, self.patches)

        self.assertEqual(result["positive_repair_pass_count"], 0)
        self.assertEqual(result["negative_control_patch_count"], 1)
        self.assertEqual(result["negative_control_regression_count"], 1)
        statuses = {row["case_id"]: row["status"] for row in result["results"]}
        self.assertEqual(statuses["DPB-001"], "repair_failed")
        self.assertEqual(statuses["DPB-053"], "control_regression")

    def test_rejects_patch_that_removes_or_changes_invariant(self):
        original = (self.challenge / "cases/source/DPB-001.py").read_text(encoding="utf-8")
        (self.patches / "DPB-001.py").write_text(
            original.replace(
                'assert "resolved_within_30d" not in model_features, "post-outcome feature entered model inputs"\n',
                "",
            ),
            encoding="utf-8",
        )
        clean_sources = {
            (self.challenge / case["source"]).read_bytes()
            for case in map(
                json.loads,
                (self.challenge / "cases.jsonl").read_text(encoding="utf-8").splitlines(),
            )
            if self.answer_kinds[case["case_id"]] == "negative_control"
        }
        fake_run, commands = self._fake_docker(clean_sources)
        with patch("reviewbench.patch_verification.subprocess.run", side_effect=fake_run):
            result = verify_patches(self.challenge, self.patches)
        status = next(row for row in result["results"] if row["case_id"] == "DPB-001")
        self.assertEqual(status["status"], "invariant_changed")
        self.assertFalse(status["invariant_preserved"])
        run_commands = [command for command in commands if command[1] == "run"]
        self.assertEqual(len(run_commands), result["negative_control_count"])

    def test_positive_without_patch_is_unattempted(self):
        challenge_cases = [
            json.loads(line)
            for line in (self.challenge / "cases.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        clean_sources = {
            (self.challenge / case["source"]).read_bytes()
            for case in challenge_cases
            if self.answer_kinds[case["case_id"]] == "negative_control"
        }
        fake_run, _commands = self._fake_docker(clean_sources)

        with patch("reviewbench.patch_verification.subprocess.run", side_effect=fake_run):
            result = verify_patches(self.challenge, self.patches)

        self.assertEqual(result["positive_patch_count"], 0)
        self.assertIsNone(result["positive_repair_pass_rate"])
        self.assertEqual(result["results"][0]["status"], "not_submitted")

    def test_static_metrics_count_branches_and_exact_duplicate_bodies(self):
        source = (
            b"def first(value):\n"
            b"    if value and value > 0:\n"
            b"        return value\n"
            b"    return 0\n"
            b"\n"
            b"def second(value):\n"
            b"    if value and value > 0:\n"
            b"        return value\n"
            b"    return 0\n"
        )
        metrics = measure_python_source(source)
        self.assertEqual(metrics["function_count"], 2)
        self.assertEqual(metrics["branch_points"], 4)
        self.assertEqual(metrics["max_function_lines"], 4)
        self.assertEqual(metrics["exact_duplicate_function_bodies"], 1)

    def test_static_metrics_return_no_candidate_metrics_for_invalid_python(self):
        comparison = compare_python_sources(b"value = 1\n", b"def broken(:\n")
        self.assertIsNone(comparison["after"])
        self.assertIsNone(comparison["delta"])

    def test_rejects_symlink_and_oversized_patch(self):
        source = ROOT / "answers/repairs/DPB-001.py"
        (self.patches / "DPB-001.py").symlink_to(source)
        inspect = subprocess.CompletedProcess(
            ["docker"], 0, '[{"Id":"sha256:test","RepoDigests":[]}]', ""
        )
        with (
            patch("reviewbench.patch_verification.subprocess.run", return_value=inspect),
            self.assertRaisesRegex(ReviewBenchError, "symbolic link"),
        ):
            verify_patches(self.challenge, self.patches)
        (self.patches / "DPB-001.py").unlink()
        (self.patches / "DPB-001.py").write_bytes(b"x" * (256 * 1024 + 1))
        with (
            patch("reviewbench.patch_verification.subprocess.run", return_value=inspect),
            self.assertRaisesRegex(ReviewBenchError, "256 KiB"),
        ):
            verify_patches(self.challenge, self.patches)

    def test_rejects_missing_docker_and_unavailable_image(self):
        with (
            patch("reviewbench.patch_verification.subprocess.run", side_effect=FileNotFoundError),
            self.assertRaisesRegex(ReviewBenchError, "Docker CLI"),
        ):
            verify_patches(self.challenge, self.patches)
        missing_image = subprocess.CompletedProcess(["docker"], 1, "", "missing")
        with (
            patch("reviewbench.patch_verification.subprocess.run", return_value=missing_image),
            self.assertRaisesRegex(ReviewBenchError, "unavailable locally"),
        ):
            verify_patches(self.challenge, self.patches)

    def test_requires_a_complete_answer_key_for_patch_classification(self):
        with self.assertRaisesRegex(ReviewBenchError, "cannot read JSON Lines"):
            verify_patches(
                self.challenge,
                self.patches,
                answer_key_path=self.root / "missing-answer-key.jsonl",
            )

    def test_runner_timeout_has_a_distinct_status(self):
        compile(_RUNNER, "<reviewbench-docker-runner>", "exec")

        def fake_run(command, **kwargs):
            if command[:3] == ["docker", "image", "inspect"]:
                return subprocess.CompletedProcess(
                    command, 0, '[{"Id":"sha256:test","RepoDigests":[]}]', ""
                )
            return subprocess.CompletedProcess(command, 0, "REVIEWBENCH_PATCH_TIMEOUT\n", "")

        original = (self.challenge / "cases/source/DPB-001.py").read_bytes()
        candidate = original.replace(b'    "resolved_within_30d": outcomes,\n', b"")
        (self.patches / "DPB-001.py").write_bytes(candidate)
        with patch("reviewbench.patch_verification.subprocess.run", side_effect=fake_run):
            result = verify_patches(self.challenge, self.patches)
        statuses = {row["case_id"]: row["status"] for row in result["results"]}
        self.assertEqual(statuses["DPB-001"], "timed_out")
        self.assertTrue(next(row for row in result["results"] if row["case_id"] == "DPB-001")["timed_out"])

    def test_outer_docker_timeout_removes_started_container(self):
        commands = []

        def fake_run(command, **kwargs):
            commands.append(command)
            if command[:3] == ["docker", "image", "inspect"]:
                return subprocess.CompletedProcess(
                    command, 0, '[{"Id":"sha256:test","RepoDigests":[]}]', ""
                )
            if command[1] == "run":
                cidfile = Path(command[command.index("--cidfile") + 1])
                cidfile.write_text("0123456789abcdef\n", encoding="ascii")
                raise subprocess.TimeoutExpired(command, kwargs["timeout"])
            return subprocess.CompletedProcess(command, 0, "", "")

        with (
            patch("reviewbench.patch_verification.subprocess.run", side_effect=fake_run),
            self.assertRaisesRegex(ReviewBenchError, "did not stop"),
        ):
            verify_patches(self.challenge, self.patches)
        self.assertEqual(commands[-1][:3], ["docker", "rm", "--force"])
        self.assertEqual(commands[-1][3], "0123456789abcdef")

    def test_cli_writes_json_and_blocks_input_overwrite(self):
        report_path = self.root / "report.json"
        fake_run, _commands = self._fake_docker(set())
        arguments = [
            "verify-patches", "--challenge", str(self.challenge),
            "--patches", str(self.patches), "--answer-key", str(self.answer_key),
            "--out", str(report_path),
        ]
        with patch("reviewbench.patch_verification.subprocess.run", side_effect=fake_run):
            self.assertEqual(main(arguments), 0)
        report = json.loads(report_path.read_text(encoding="utf-8"))
        self.assertEqual(report["format"], "data-pipeline-reviewbench-patch-verification")
        self.assertRegex(report["answer_key_sha256"], r"^[a-f0-9]{64}$")
        self.assertEqual(main([*arguments[:-2], "--out", str(self.patches / "report.json")]), 2)
        self.assertFalse((self.patches / "report.json").exists())
        self.assertEqual(main([*arguments[:-2], "--out", str(self.answer_key)]), 2)

    def test_cli_blocks_hardlink_aliases_to_challenge_and_patch_inputs(self):
        challenge_input = self.challenge / "challenge.json"
        patch_input = self.patches / "DPB-001.py"
        patch_input.write_text("candidate = True\n", encoding="utf-8")
        arguments = [
            "verify-patches", "--challenge", str(self.challenge),
            "--patches", str(self.patches), "--answer-key", str(self.answer_key),
        ]

        for label, source in (("challenge", challenge_input), ("patch", patch_input)):
            with self.subTest(input=label):
                alias = self.root / f"{label}-hardlink.json"
                os.link(source, alias)
                original = source.read_bytes()
                self.assertEqual(main([*arguments, "--out", str(alias)]), 2)
                self.assertEqual(source.read_bytes(), original)

        symlink = self.root / "challenge-symlink.json"
        symlink.symlink_to(challenge_input)
        original = challenge_input.read_bytes()
        self.assertEqual(main([*arguments, "--out", str(symlink)]), 2)
        self.assertEqual(challenge_input.read_bytes(), original)

    @unittest.skipUnless(shutil.which("docker"), "Docker CLI is not installed")
    def test_real_docker_integration_when_image_is_available(self):
        inspected = subprocess.run(
            ["docker", "image", "inspect", "python:3.15-slim"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if inspected.returncode != 0:
            self.skipTest("python:3.15-slim is not available locally")
        original = (self.challenge / "cases/source/DPB-001.py").read_bytes()
        candidate = original.replace(b'    "resolved_within_30d": outcomes,\n', b"")
        (self.patches / "DPB-001.py").write_bytes(candidate)
        result = verify_patches(self.challenge, self.patches)
        self.assertEqual(result["positive_repair_pass_count"], 1)


if __name__ == "__main__":
    unittest.main()
