"""Command-line interface for DataPipelineReviewBench."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from reviewbench.annotation_agreement import (
    compare_annotations,
    create_annotation_template,
)
from reviewbench.comparison import compare_run_metrics
from reviewbench.core import (
    ReviewBenchError,
    export_challenge,
    load_catalog,
    score_predictions,
    verify_cases,
)
from reviewbench.local_model import run_local_model
from reviewbench.ocr_suggestion_verification import verify_open_code_review_suggestions
from reviewbench.open_code_review import score_open_code_review
from reviewbench.patch_verification import verify_patches
from reviewbench.practice import practice_cases
from reviewbench.repeatability import analyze_repeatability
from reviewbench.replicate_comparison import compare_replicates
from reviewbench.sarif import score_sarif


def _default_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _same_input_file(left: Path, right: Path) -> bool:
    """Return whether two paths name the same existing file, including hard links."""
    if left.resolve() == right.resolve():
        return True
    try:
        return left.exists() and right.exists() and left.samefile(right)
    except OSError:
        return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="reviewbench")
    commands = parser.add_subparsers(dest="command", required=True)
    validate = commands.add_parser("validate", help="validate catalog and source files")
    validate.add_argument("--root", type=Path, default=_default_root())
    verify = commands.add_parser("verify-cases", help="reproduce each defect and check its repair")
    verify.add_argument("--root", type=Path, default=_default_root())
    practice = commands.add_parser(
        "practice", help="practice code review with local Socratic prompts and feedback"
    )
    practice.add_argument("--root", type=Path, default=_default_root())
    practice.add_argument("--rounds", type=int, default=1)
    practice.add_argument("--seed", type=int, default=42)
    practice.add_argument(
        "--case",
        action="append",
        dest="case_ids",
        help="practice a selected case ID; repeat to select multiple cases",
    )
    verify_patches_parser = commands.add_parser(
        "verify-patches",
        help="run submitted source replacements in restricted Docker containers",
    )
    verify_patches_parser.add_argument("--challenge", type=Path, required=True)
    verify_patches_parser.add_argument("--patches", type=Path, required=True)
    verify_patches_parser.add_argument(
        "--answer-key", type=Path, default=_default_root() / "answers" / "gold.jsonl"
    )
    verify_patches_parser.add_argument("--image", default="python:3.15-slim")
    verify_patches_parser.add_argument("--timeout", type=float, default=5.0)
    verify_patches_parser.add_argument("--out", type=Path, help="optional JSON output path")
    verify_ocr_suggestions = commands.add_parser(
        "verify-open-code-review-suggestions",
        help="test exact Open Code Review code suggestions in restricted Docker containers",
    )
    verify_ocr_suggestions.add_argument("--challenge", type=Path, required=True)
    verify_ocr_suggestions.add_argument("--result", type=Path, required=True)
    verify_ocr_suggestions.add_argument(
        "--answer-key", type=Path, default=_default_root() / "answers" / "gold.jsonl"
    )
    verify_ocr_suggestions.add_argument("--image", default="python:3.15-slim")
    verify_ocr_suggestions.add_argument("--timeout", type=float, default=5.0)
    verify_ocr_suggestions.add_argument("--out", type=Path, help="optional JSON output path")
    export = commands.add_parser("export", help="write a blind challenge without answer labels")
    export.add_argument("--root", type=Path, default=_default_root())
    export.add_argument("--out", type=Path, required=True)
    score = commands.add_parser("score", help="score saved review findings")
    score.add_argument("--challenge", type=Path, required=True)
    score.add_argument("--predictions", type=Path, required=True)
    score.add_argument("--answer-key", type=Path, required=True)
    score.add_argument("--out", type=Path)
    annotation_template = commands.add_parser(
        "prepare-annotations",
        help="create a blinded reviewer template bound to an exported challenge",
    )
    annotation_template.add_argument("--challenge", type=Path, required=True)
    annotation_template.add_argument("--out", type=Path, required=True)
    annotation_compare = commands.add_parser(
        "compare-annotations",
        help="measure agreement between two blinded reviewer annotation sets",
    )
    annotation_compare.add_argument("--challenge", type=Path, required=True)
    annotation_compare.add_argument("--reviewer-a", type=Path, required=True)
    annotation_compare.add_argument("--reviewer-b", type=Path, required=True)
    annotation_compare.add_argument("--out", type=Path)
    score_ocr = commands.add_parser(
        "score-open-code-review",
        help="score saved Open Code Review JSON comments by source-span localization",
    )
    score_ocr.add_argument("--challenge", type=Path, required=True)
    score_ocr.add_argument("--result", type=Path, required=True, help="Open Code Review JSON result")
    score_ocr.add_argument("--answer-key", type=Path, default=_default_root() / "answers" / "gold.jsonl")
    score_ocr.add_argument("--out", type=Path, help="optional JSON output path")
    score_sarif_parser = commands.add_parser(
        "score-sarif",
        help="score SARIF 2.1.0 primary finding locations against the blind benchmark",
    )
    score_sarif_parser.add_argument("--challenge", type=Path, required=True)
    score_sarif_parser.add_argument("--result", type=Path, required=True, help="SARIF 2.1.0 result")
    score_sarif_parser.add_argument("--answer-key", type=Path, default=_default_root() / "answers" / "gold.jsonl")
    score_sarif_parser.add_argument("--out", type=Path, help="optional JSON output path")
    compare = commands.add_parser(
        "compare-runs", help="compare two saved runs with paired bootstrap intervals"
    )
    compare.add_argument("baseline", type=Path)
    compare.add_argument("candidate", type=Path)
    compare.add_argument(
        "--bootstrap", type=int, default=10_000,
        help="paired bootstrap draws; minimum 100",
    )
    compare.add_argument("--seed", type=int, default=42)
    compare.add_argument("--out", type=Path, help="optional JSON output path")
    replicate_compare = commands.add_parser(
        "compare-replicates",
        help="compare prompt variants across paired local-model seeds",
    )
    replicate_compare.add_argument(
        "--baseline", type=Path, action="append", required=True,
        help="baseline run directory; repeat once per seed",
    )
    replicate_compare.add_argument(
        "--candidate", type=Path, action="append", required=True,
        help="candidate run directory; repeat once per matching seed",
    )
    replicate_compare.add_argument("--bootstrap", type=int, default=10_000)
    replicate_compare.add_argument("--seed", type=int, default=42)
    replicate_compare.add_argument(
        "--answer-key",
        type=Path,
        help="answer key to verify lifecycle-stage labels saved in the runs",
    )
    replicate_compare.add_argument("--out", type=Path, help="optional JSON output path")
    local_run = commands.add_parser("run-local", help="run and score a challenge with local Ollama")
    local_run.add_argument("--challenge", type=Path, required=True)
    local_run.add_argument("--model", required=True)
    local_run.add_argument("--answer-key", type=Path, default=_default_root() / "answers" / "gold.jsonl")
    local_run.add_argument("--prompt-file", type=Path, help="optional saved system prompt for a controlled prompt comparison")
    local_run.add_argument("--seed", type=int, default=42, help="Ollama generation seed")
    local_run.add_argument("--temperature", type=float, default=0.0, help="Ollama temperature (default: deterministic 0)")
    local_run.add_argument("--out", type=Path, required=True)
    repeat = commands.add_parser(
        "analyze-repeatability", help="summarize variation across repeated matching local runs"
    )
    repeat.add_argument("run_dirs", nargs="+", type=Path, help="run-local output directories")
    repeat.add_argument("--out", type=Path, help="optional JSON output path")
    args = parser.parse_args(argv)
    try:
        if args.command == "validate":
            manifest, cases, _ = load_catalog(args.root)
            result = {"status": "valid", "catalog_version": manifest["catalog_version"], "cases": len(cases)}
        elif args.command == "verify-cases":
            result = verify_cases(args.root)
        elif args.command == "practice":
            if args.case_ids and args.rounds != 1:
                raise ReviewBenchError("practice --rounds cannot be combined with --case")
            result = practice_cases(
                args.root, rounds=args.rounds, seed=args.seed, case_ids=args.case_ids
            )
        elif args.command == "verify-patches":
            if args.out:
                if args.out.is_symlink():
                    raise ReviewBenchError(
                        "patch report output cannot be a symbolic link"
                    )
                output_path = args.out.resolve()
                challenge_path = args.challenge.resolve()
                patches_path = args.patches.resolve()
                answer_key_path = args.answer_key.resolve()
                challenge_files = [path for path in challenge_path.rglob("*") if path.is_file()]
                patch_files = [path for path in patches_path.rglob("*") if path.is_file()]
                protected_inputs = [answer_key_path, *challenge_files, *patch_files]
                if (
                    output_path.is_relative_to(challenge_path)
                    or output_path.is_relative_to(patches_path)
                    or any(_same_input_file(output_path, item) for item in protected_inputs)
                ):
                    raise ReviewBenchError(
                        "patch report cannot overwrite challenge, patch, or answer-key inputs"
                    )
            result = verify_patches(
                args.challenge,
                args.patches,
                answer_key_path=args.answer_key,
                image=args.image,
                timeout=args.timeout,
            )
        elif args.command == "verify-open-code-review-suggestions":
            if args.out:
                if args.out.is_symlink():
                    raise ReviewBenchError(
                        "suggestion verification output cannot be a symbolic link"
                    )
                output_path = args.out.resolve()
                challenge_path = args.challenge.resolve()
                challenge_files = [path for path in challenge_path.rglob("*") if path.is_file()]
                protected_inputs = [
                    args.result.resolve(), args.answer_key.resolve(), *challenge_files
                ]
                if (
                    output_path.is_relative_to(challenge_path)
                    or any(_same_input_file(output_path, item) for item in protected_inputs)
                ):
                    raise ReviewBenchError(
                        "suggestion verification output cannot overwrite challenge, result, or answer-key inputs"
                    )
            result = verify_open_code_review_suggestions(
                args.challenge,
                args.result,
                answer_key_path=args.answer_key,
                image=args.image,
                timeout=args.timeout,
            )
        elif args.command == "export":
            result = export_challenge(args.root, args.out)
        elif args.command == "prepare-annotations":
            result = create_annotation_template(args.challenge, args.out)
        elif args.command == "compare-annotations":
            if args.out:
                output_path = args.out.resolve()
                input_directories = (
                    args.challenge.resolve(),
                    args.reviewer_a.resolve(),
                    args.reviewer_b.resolve(),
                )
                if any(output_path.is_relative_to(path) for path in input_directories):
                    raise ReviewBenchError(
                        "agreement output cannot overwrite or enter an input directory"
                    )
            result = compare_annotations(
                args.challenge, args.reviewer_a, args.reviewer_b
            )
        elif args.command == "run-local":
            result = run_local_model(
                args.challenge, args.out, args.model, args.answer_key,
                prompt_file=args.prompt_file, seed=args.seed, temperature=args.temperature,
            )
        elif args.command == "score-open-code-review":
            if args.out:
                output_path = args.out.resolve()
                challenge_path = args.challenge.resolve()
                input_paths = (args.result.resolve(), args.answer_key.resolve(), challenge_path / "challenge.json")
                if output_path in input_paths or output_path.is_relative_to(challenge_path):
                    raise ReviewBenchError("score output cannot overwrite an input or a challenge file")
            result = score_open_code_review(args.challenge, args.result, args.answer_key)
        elif args.command == "score-sarif":
            if args.out:
                output_path = args.out.resolve()
                challenge_path = args.challenge.resolve()
                input_paths = (args.result.resolve(), args.answer_key.resolve(), challenge_path / "challenge.json")
                if output_path in input_paths or output_path.is_relative_to(challenge_path):
                    raise ReviewBenchError("SARIF score output cannot overwrite an input or a challenge file")
            result = score_sarif(args.challenge, args.result, args.answer_key)
        elif args.command == "analyze-repeatability":
            result = analyze_repeatability(args.run_dirs)
        elif args.command == "compare-runs":
            result = compare_run_metrics(
                args.baseline, args.candidate, draws=args.bootstrap, seed=args.seed
            )
        elif args.command == "compare-replicates":
            result = compare_replicates(
                args.baseline,
                args.candidate,
                draws=args.bootstrap,
                seed=args.seed,
                answer_key_path=args.answer_key,
            )
        else:
            result = score_predictions(args.challenge, args.predictions, args.answer_key)
        rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
        if getattr(args, "out", None) and args.command in {
            "score", "score-open-code-review", "score-sarif", "verify-patches", "compare-runs",
            "verify-open-code-review-suggestions", "compare-replicates", "analyze-repeatability",
            "compare-annotations",
        }:
            if args.command in {
                "compare-runs", "compare-replicates", "analyze-repeatability",
                "compare-annotations",
            }:
                if args.command == "compare-runs":
                    input_paths = (args.baseline, args.candidate)
                elif args.command == "compare-annotations":
                    input_paths = (
                        args.challenge / "challenge.json",
                        args.reviewer_a / "annotation.json",
                        args.reviewer_a / "predictions.jsonl",
                        args.reviewer_b / "annotation.json",
                        args.reviewer_b / "predictions.jsonl",
                    )
                elif args.command == "compare-replicates":
                    input_paths = tuple(
                        file
                        for path in args.baseline + args.candidate
                        for file in (path / "run.json", path / "metrics.json")
                    ) + ((args.answer_key,) if args.answer_key else ())
                else:
                    input_paths = tuple(
                        file
                        for path in args.run_dirs
                        for file in (path / "run.json", path / "metrics.json")
                    )
                for input_path in input_paths:
                    try:
                        matches_input = args.out.samefile(input_path)
                    except OSError:
                        matches_input = args.out.resolve() == input_path.resolve()
                    if matches_input:
                        operation = (
                            "comparison"
                            if args.command == "compare-runs"
                            else "annotation agreement report"
                            if args.command == "compare-annotations"
                            else "replicate comparison"
                            if args.command == "compare-replicates"
                            else "repeatability analysis"
                        )
                        raise ReviewBenchError(
                            f"{operation} output cannot overwrite an input file"
                        )
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(rendered, encoding="utf-8")
        else:
            sys.stdout.write(rendered)
        return 0
    except (ReviewBenchError, OSError) as exc:
        print(f"reviewbench: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
