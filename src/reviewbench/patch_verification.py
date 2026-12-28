"""Verify submitted benchmark repairs in a restricted Docker container."""

from __future__ import annotations

import ast
import json
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from reviewbench.core import (
    ReviewBenchError,
    _json_bytes,
    _load_answer_key,
    _read_json,
    _sha256,
    _validate_challenge,
)
from reviewbench.static_quality import compare_python_sources

_MAX_PATCH_BYTES = 256 * 1024
_RUNNER = """import subprocess, sys
command = [sys.executable, '-I', '/candidate.py']
try:
    result = subprocess.run(
        command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        timeout=float(sys.argv[1]), check=False,
    )
    print('REVIEWBENCH_PATCH_EXIT:' + str(result.returncode), flush=True)
except subprocess.TimeoutExpired:
    print('REVIEWBENCH_PATCH_TIMEOUT', flush=True)
"""


def _read_candidate(path: Path, case_id: str) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise ReviewBenchError(f"patch source must be a regular file: {case_id}")
    try:
        content = path.read_bytes()
        text = content.decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ReviewBenchError(f"patch source must be readable UTF-8: {case_id}") from exc
    if len(content) > _MAX_PATCH_BYTES:
        raise ReviewBenchError(f"patch source exceeds 256 KiB: {case_id}")
    if "\r" in text or not text.endswith("\n"):
        raise ReviewBenchError(f"patch source must use LF and end with a newline: {case_id}")
    return content


def _top_level_assertions(source: bytes, case_id: str) -> tuple[str, ...]:
    try:
        tree = ast.parse(source.decode("utf-8"))
    except (SyntaxError, UnicodeDecodeError) as exc:
        raise ReviewBenchError(f"patch source is not valid Python: {case_id}") from exc
    return tuple(sorted(
        ast.dump(node, include_attributes=False)
        for node in tree.body
        if isinstance(node, ast.Assert)
    ))


def _run_in_container(content: bytes, *, image: str, timeout: float) -> tuple[int, bool]:
    # VM-backed Docker runtimes commonly share the user's home but not the
    # host's system temporary directory. Keep the bind-mounted file in home so
    # both native and VM-backed runtimes can resolve its path.
    with tempfile.TemporaryDirectory(
        prefix="reviewbench-patch-",
        dir=Path.home(),
    ) as temporary:
        source = Path(temporary) / "candidate.py"
        container_id_file = Path(temporary) / "container-id"
        source.write_bytes(content)
        source.chmod(0o644)
        Path(temporary).chmod(0o755)
        mount = f"type=bind,src={source},dst=/candidate.py,readonly"
        command = [
            "docker", "run", "--cidfile", str(container_id_file), "--rm", "--pull=never",
            "--network=none", "--read-only",
            "--cap-drop=ALL", "--security-opt=no-new-privileges", "--pids-limit=32",
            "--memory=128m", "--cpus=0.5", "--user=65534:65534",
            "--tmpfs=/tmp:rw,noexec,nosuid,size=16m", "--mount", mount,
            "--workdir=/tmp", "--entrypoint=python", image, "-I", "-c", _RUNNER,
            str(timeout),
        ]
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=timeout + 15,
                check=False,
            )
        except FileNotFoundError as exc:
            raise ReviewBenchError("Docker CLI is required to verify submitted patch code") from exc
        except subprocess.TimeoutExpired as exc:
            if container_id_file.is_file():
                try:
                    container_id = container_id_file.read_text(encoding="ascii").strip()
                except (OSError, UnicodeDecodeError) as read_error:
                    raise ReviewBenchError(
                        "Docker timed out and its container ID could not be read for cleanup"
                    ) from read_error
                if not re.fullmatch(r"[a-f0-9]{12,64}", container_id):
                    raise ReviewBenchError(
                        "Docker timed out and returned an invalid container ID"
                    ) from exc
                try:
                    cleanup = subprocess.run(
                        ["docker", "rm", "--force", container_id],
                        capture_output=True,
                        text=True,
                        timeout=10,
                        check=False,
                    )
                except (FileNotFoundError, subprocess.TimeoutExpired) as cleanup_error:
                    raise ReviewBenchError(
                        "Docker timed out and container cleanup did not complete"
                    ) from cleanup_error
                if cleanup.returncode != 0:
                    raise ReviewBenchError(
                        "Docker timed out and container cleanup failed"
                    ) from exc
            raise ReviewBenchError("Docker did not stop the patch container within the safety timeout") from exc
        marker = completed.stdout.strip()
        if completed.returncode != 0:
            raise ReviewBenchError("Docker could not start or complete the patch container")
        if marker == "REVIEWBENCH_PATCH_TIMEOUT":
            return 124, True
        prefix = "REVIEWBENCH_PATCH_EXIT:"
        if not marker.startswith(prefix):
            raise ReviewBenchError("patch container returned no valid result marker")
        try:
            return_code = int(marker[len(prefix):])
        except ValueError as exc:
            raise ReviewBenchError("patch container returned an invalid exit code") from exc
        if not -255 <= return_code <= 255:
            raise ReviewBenchError("patch container returned an invalid exit code")
        return return_code, False


def verify_patches(
    challenge_dir: str | Path,
    patches_dir: str | Path,
    *,
    answer_key_path: str | Path | None = None,
    image: str = "python:3.15-slim",
    timeout: float = 5.0,
) -> dict[str, Any]:
    """Run full-file source replacements in a network-disabled Docker container.

    Files use the names ``<case_id>.py``. Positive cases without a submitted file are
    unattempted. Clean controls run their original source unless a candidate file is present.
    Docker reduces exposure to untrusted code. It is not a perfect security boundary.
    """
    challenge = Path(challenge_dir).resolve(strict=True)
    challenge_manifest = _read_json(challenge / "challenge.json")
    cases = _validate_challenge(challenge, challenge_manifest)
    answer_key = (
        Path(answer_key_path).expanduser()
        if answer_key_path is not None
        else Path(__file__).resolve().parents[2] / "answers" / "gold.jsonl"
    )
    answer_by_id = _load_answer_key(answer_key, {case["case_id"] for case in cases})
    patch_root = Path(patches_dir).resolve(strict=True)
    if not patch_root.is_dir():
        raise ReviewBenchError("patch input must be a directory")
    if not isinstance(image, str) or not image or image.startswith("-") or any(
        char.isspace() for char in image
    ):
        raise ReviewBenchError("Docker image must be a non-empty image reference")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 0.1 <= timeout <= 60:
        raise ReviewBenchError("patch timeout must be between 0.1 and 60 seconds")

    try:
        inspected = subprocess.run(
            ["docker", "image", "inspect", image],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except FileNotFoundError as exc:
        raise ReviewBenchError("Docker CLI is required to verify submitted patch code") from exc
    except subprocess.TimeoutExpired as exc:
        raise ReviewBenchError("Docker image inspection timed out") from exc
    if inspected.returncode != 0:
        raise ReviewBenchError(
            f"Docker image is unavailable locally: {image}. Pull and inspect it before use"
        )
    try:
        image_records = json.loads(inspected.stdout)
    except json.JSONDecodeError as exc:
        raise ReviewBenchError("Docker image inspection returned invalid JSON") from exc
    if (
        not isinstance(image_records, list)
        or len(image_records) != 1
        or not isinstance(image_records[0], dict)
        or not isinstance(image_records[0].get("Id"), str)
        or not image_records[0]["Id"].startswith("sha256:")
    ):
        raise ReviewBenchError("Docker image inspection did not return one image digest")
    image_id = image_records[0]["Id"]
    image_digests = image_records[0].get("RepoDigests", [])
    if not isinstance(image_digests, list) or any(not isinstance(item, str) for item in image_digests):
        raise ReviewBenchError("Docker image inspection returned invalid repository digests")

    rows: list[dict[str, Any]] = []
    cases = [
        {**case, "kind": answer_by_id[case["case_id"]]["kind"]} for case in cases
    ]
    positives = [case for case in cases if case["kind"] == "positive"]
    controls = [case for case in cases if case["kind"] == "negative_control"]
    attempted_positive = 0
    repaired_positive = 0
    patched_controls = 0
    control_regressions = 0
    control_failures = 0
    for case in cases:
        case_id = case["case_id"]
        candidate_path = patch_root / f"{case_id}.py"
        if candidate_path.is_symlink():
            raise ReviewBenchError(f"patch path cannot be a symbolic link: {case_id}")
        if candidate_path.exists():
            candidate = _read_candidate(candidate_path, case_id)
            patch_sha = _sha256(candidate)
            original = (challenge / case["source"]).read_bytes()
            changed = candidate != original
            if case["kind"] == "positive":
                attempted_positive += 1
            else:
                patched_controls += 1
        elif case["kind"] == "negative_control":
            original = (challenge / case["source"]).read_bytes()
            candidate = original
            patch_sha = None
            changed = False
        else:
            rows.append({
                "case_id": case_id,
                "kind": case["kind"],
                "status": "not_submitted",
                "patch_sha256": None,
                "source_changed": False,
            })
            continue

        original_assertions = _top_level_assertions(original, case_id)
        static_quality = compare_python_sources(original, candidate)
        try:
            candidate_assertions = _top_level_assertions(candidate, case_id)
        except ReviewBenchError:
            candidate_assertions = None
        if candidate_assertions != original_assertions:
            status = "invalid_python" if candidate_assertions is None else "invariant_changed"
            if case["kind"] == "negative_control":
                if changed:
                    control_regressions += 1
                else:
                    control_failures += 1
            rows.append({
                "case_id": case_id,
                "kind": case["kind"],
                "status": status,
                "patch_sha256": patch_sha,
                "source_changed": changed,
                "invariant_preserved": False,
                "container_exit_code": None,
                "timed_out": False,
                "static_quality": static_quality,
            })
            continue

        return_code, timed_out = _run_in_container(
            candidate, image=image, timeout=float(timeout)
        )
        passed = return_code == 0
        if case["kind"] == "positive":
            if passed:
                repaired_positive += 1
            status = "repair_passed" if passed else "repair_failed"
        elif passed:
            status = "control_passed"
        else:
            if changed:
                control_regressions += 1
                status = "control_regression"
            else:
                control_failures += 1
                status = "control_failed"
        if timed_out:
            status = "timed_out"
        rows.append({
            "case_id": case_id,
            "kind": case["kind"],
            "status": status,
            "patch_sha256": patch_sha,
            "source_changed": changed,
            "invariant_preserved": True,
            "container_exit_code": return_code,
            "timed_out": timed_out,
            "static_quality": static_quality,
        })

    return {
        "format": "data-pipeline-reviewbench-patch-verification",
        "challenge_sha256": _sha256(_json_bytes(challenge_manifest)),
        "answer_key_sha256": _sha256(answer_key.read_bytes()),
        "docker_image": image,
        "docker_image_id": image_id,
        "docker_image_repo_digests": image_digests,
        "network_disabled": True,
        "case_count": len(cases),
        "positive_case_count": len(positives),
        "positive_patch_count": attempted_positive,
        "positive_repair_pass_count": repaired_positive,
        "positive_repair_pass_rate": repaired_positive / attempted_positive if attempted_positive else None,
        "negative_control_count": len(controls),
        "negative_control_pass_count": len(controls) - control_regressions - control_failures,
        "negative_control_patch_count": patched_controls,
        "negative_control_regression_count": control_regressions,
        "negative_control_failure_count": control_failures,
        "results": rows,
    }
