"""Reads the employee list and builds the completion report."""

from __future__ import annotations

import csv
from pathlib import Path

from .models import Quiz, QuizResult

ROSTER_COLUMNS = ["employee_id", "name", "department"]
REPORT_COLUMNS = [
    "employee_id", "name", "department", "quiz_id", "quiz_title",
    "status", "score_percent", "grade", "attempts", "completed_date", "regraded",
    "score_before_regrade",
]


def load_roster(path: Path) -> dict[str, dict]:
    """Read employees from a CSV into a dictionary keyed by employee id."""
    # utf-8-sig also accepts files saved from Excel.
    with open(path, newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        missing = [c for c in ROSTER_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"The roster is missing: {', '.join(missing)}")
        roster = {}
        for line, row in enumerate(reader, start=2):
            employee = {c: (row[c] or "").strip() for c in ROSTER_COLUMNS}
            employee_id = employee["employee_id"]
            if not employee_id:
                raise ValueError(f"Roster line {line} has no employee id.")
            if employee_id in roster:
                raise ValueError(f"Employee id {employee_id} is listed twice.")
            roster[employee_id] = employee
    return roster


def result_that_counts(attempts: list[QuizResult]) -> QuizResult | None:
    """The highest score. If attempts tie, the earliest one counts."""
    return max(attempts, key=lambda attempt: attempt.percent, default=None)


def first_pass_date(attempts: list[QuizResult]) -> str:
    """The day the employee first passed, or blank if they haven't."""
    for attempt in attempts:
        if attempt.passed:
            return attempt.completed_at[:10]
    return ""


def completion_status(attempts: list[QuizResult]) -> str:
    result = result_that_counts(attempts)
    if result is None:
        return "Not started"
    return "Passed" if result.passed else "Failed"


def status_changes(before: list[QuizResult], after: list[QuizResult]) -> dict[str, str]:
    """Employees whose overall status changed, with their new status."""
    changes = {}
    for employee_id in sorted({r.employee_id for r in before}):
        old = completion_status([r for r in before if r.employee_id == employee_id])
        new = completion_status([r for r in after if r.employee_id == employee_id])
        if old != new:
            changes[employee_id] = new
    return changes


def completion_rows(quiz: Quiz, roster: dict, results: list[QuizResult]) -> list[dict]:
    """One row for every employee, including those who haven't started."""
    rows = []
    for employee_id, employee in roster.items():
        attempts = [r for r in results if r.employee_id == employee_id]
        result = result_that_counts(attempts)
        rows.append({
            **employee,
            "quiz_id": quiz.quiz_id,
            "quiz_title": quiz.title,
            "status": completion_status(attempts),
            "score_percent": result.percent if result else "",
            "grade": result.letter if result else "",
            "attempts": len(attempts),
            # Only a pass completes the training.
            "completed_date": first_pass_date(attempts),
            "regraded": "Yes" if result and result.earlier_scores else "No",
            "score_before_regrade": (result.earlier_scores[0]["percent"]
                                     if result and result.earlier_scores else ""),
        })
    return rows


def safe_cell(value):
    """Stop a spreadsheet from running text as a formula."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def write_report(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=REPORT_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: safe_cell(value) for key, value in row.items()})
