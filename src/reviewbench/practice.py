"""Socratic, local practice for data-pipeline code review cases."""

from __future__ import annotations

import random
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from reviewbench.core import (
    DEFECTS,
    ReviewBenchError,
    _maximum_span_matching,
    _validate_finding,
    load_catalog,
)

Ask = Callable[[str], str]
Say = Callable[[str], None]
_ANSWER = re.compile(r"([a-z_]+)\s+(\d+)(?:-(\d+))?\Z")


def _display_case(root: Path, case: dict[str, Any], say: Say) -> int:
    source = (root / case["source"]).read_text(encoding="utf-8")
    lines = source.splitlines()
    say(f"Task: {case['task']}")
    say(f"Primary source: {case['source']}")
    for number, line in enumerate(lines, 1):
        say(f"{number:>4}: {line}")
    for relative in case.get("context_files", []):
        say(f"Context: {relative}")
        context = (root / relative).read_text(encoding="utf-8")
        for number, line in enumerate(context.splitlines(), 1):
            say(f"{number:>4}: {line}")
    return len(lines)


def _read_prediction(
    case_id: str,
    source_lines: int,
    ask: Ask,
    say: Say,
) -> list[dict[str, Any]]:
    allowed = ", ".join(sorted(DEFECTS))
    for attempt in range(3):
        response = ask(
            "Final answer: defect family and line or range (example: target_leakage 5-6), "
            "or none: "
        ).strip()
        if response.lower() in {"none", "n", "no defect"}:
            return []
        match = _ANSWER.fullmatch(response)
        if not match or match.group(1) not in DEFECTS:
            say(
                f"Enter one allowed family ({allowed}) and a source line range, or none."
            )
            continue
        start = int(match.group(2))
        end = int(match.group(3) or start)
        finding = {
            "case_id": case_id,
            "defect": match.group(1),
            "start_line": start,
            "end_line": end,
            "summary": "Learner practice finding.",
            "confidence": 1.0,
        }
        error = _validate_finding(finding, case_id, source_lines)
        if error:
            say(f"The finding is invalid: {error}.")
            continue
        return [finding]
    say("No valid finding was entered. The reference answer follows.")
    return []


def _grade(
    predictions: list[dict[str, Any]], gold: list[dict[str, Any]]
) -> dict[str, bool]:
    family_matches = _maximum_span_matching(predictions, gold, require_same_defect=True)
    span_matches = _maximum_span_matching(predictions, gold, require_same_defect=False)
    exact_matches = sum(
        predictions[prediction_index]["start_line"] == gold[gold_index]["start_line"]
        and predictions[prediction_index]["end_line"] == gold[gold_index]["end_line"]
        for prediction_index, gold_index in family_matches.items()
    )
    correct = (
        not predictions
        if not gold
        else len(predictions) == len(gold) and len(family_matches) == len(gold)
    )
    return {
        "correct": correct,
        "exact_span": bool(gold)
        and exact_matches == len(gold)
        and len(predictions) == len(gold),
        "right_location": bool(span_matches),
    }


def practice_cases(
    root: str | Path,
    *,
    rounds: int = 1,
    seed: int = 42,
    case_ids: list[str] | None = None,
    ask: Ask | None = None,
    say: Say | None = None,
) -> dict[str, Any]:
    """Run local guided practice and reveal each reference only after an answer."""
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ReviewBenchError("practice seed must be an integer")
    base = Path(root).resolve(strict=True)
    _manifest, cases, answer_rows = load_catalog(base)
    cases_by_id = {case["case_id"]: case for case in cases}
    answers_by_id = {row["case_id"]: row for row in answer_rows}
    if case_ids is not None:
        if not case_ids or len(case_ids) != len(set(case_ids)):
            raise ReviewBenchError("practice case IDs must be non-empty and unique")
        unknown = sorted(set(case_ids) - set(cases_by_id))
        if unknown:
            raise ReviewBenchError(f"unknown practice case ID: {unknown[0]}")
        selected = [cases_by_id[case_id] for case_id in case_ids]
    else:
        if (
            isinstance(rounds, bool)
            or not isinstance(rounds, int)
            or not 1 <= rounds <= len(cases)
        ):
            raise ReviewBenchError(f"practice rounds must be from 1 to {len(cases)}")
        selected = random.Random(seed).sample(cases, rounds)

    ask_fn = ask or input
    say_fn = say or print
    correct_cases = 0
    exact_spans = 0
    right_locations = 0
    positive_cases = 0
    clean_controls = 0
    completed = 0

    for index, case in enumerate(selected, 1):
        say_fn(f"\nCase {index} of {len(selected)}")
        try:
            source_lines = _display_case(base, case, say_fn)
            ask_fn("1. What contract or unit of analysis matters here? ")
            ask_fn(
                "2. Which values or rows move through the code? What evidence supports your view? "
            )
            ask_fn(
                "3. Could a valid interpretation explain this behavior? What assumption decides it? "
            )
            predictions = _read_prediction(
                case["case_id"], source_lines, ask_fn, say_fn
            )
        except EOFError:
            say_fn("Input ended. Practice stopped before this case was graded.")
            break

        reference = answers_by_id[case["case_id"]]
        gold = reference["findings"]
        grade = _grade(predictions, gold)
        completed += 1
        correct_cases += grade["correct"]
        exact_spans += grade["exact_span"]
        right_locations += grade["right_location"]
        if reference["kind"] == "positive":
            positive_cases += 1
        else:
            clean_controls += 1

        if grade["correct"]:
            say_fn(
                "Result: correct defect family and source location."
                if gold
                else "Result: correct. This is a clean control."
            )
        elif grade["right_location"]:
            say_fn(
                "Result: your source location overlaps the reference. Check the defect family."
            )
        else:
            say_fn("Result: review the reference evidence and source location.")

        if gold:
            for finding in gold:
                say_fn(
                    f"Reference: {finding['defect']} at lines "
                    f"{finding['start_line']}-{finding['end_line']}."
                )
            say_fn(f"Case: {reference['title']}")
            repair = reference.get("repair")
            if repair:
                say_fn(f"Reference repair: {repair}")
                for line_number, line in enumerate(
                    (base / repair).read_text(encoding="utf-8").splitlines(), 1
                ):
                    say_fn(f"{line_number:>4}: {line}")
        else:
            say_fn("Reference: no defect is labeled for this clean control.")
        try:
            ask_fn(
                "After the reference, what change or check best protects the contract? "
            )
        except EOFError:
            pass

    say_fn(
        f"\nPractice summary: {correct_cases}/{completed} cases correct; "
        f"{exact_spans}/{completed} exact-span answers; "
        f"{positive_cases} positive cases and {clean_controls} clean controls completed."
    )
    return {
        "status": "complete" if completed == len(selected) else "stopped",
        "seed": seed,
        "case_ids": [case["case_id"] for case in selected],
        "selected_cases": len(selected),
        "completed_cases": completed,
        "correct_cases": correct_cases,
        "exact_span_cases": exact_spans,
        "right_location_cases": right_locations,
        "positive_cases": positive_cases,
        "clean_controls": clean_controls,
    }
