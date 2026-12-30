"""Turns answers into a score, a letter grade, and a pass or fail."""

from __future__ import annotations

from dataclasses import replace

from .models import PUBLISHED, Quiz, QuizResult, now

# Lowest percentage for each letter, highest first.
GRADE_BANDS = [(90, "A"), (80, "B"), (70, "C"), (60, "D"), (0, "F")]


def letter_grade(percent: float) -> str:
    if not 0 <= percent <= 100:
        raise ValueError("A percentage must be from 0 to 100.")
    for cutoff, letter in GRADE_BANDS:
        if percent >= cutoff:
            return letter
    raise ValueError("No grade band matches this percentage.")


def score(quiz: Quiz, answers: list[int]) -> dict:
    """Compare answers with the answer key. Answers are positions, from 0."""
    if quiz.status != PUBLISHED:
        raise ValueError("Only a published quiz can be graded.")
    questions = quiz.approved_questions()
    if len(answers) != len(questions):
        raise ValueError("Every question needs an answer.")

    correct = 0
    for question, answer in zip(questions, answers):
        if answer == question.correct_index:
            correct += 1

    # Pass or fail uses the unrounded score, so 79.99 never passes at 80.
    percent = correct * 100 / len(questions)
    return {
        "correct": correct,
        "total": len(questions),
        "percent": round(percent, 2),
        "letter": letter_grade(percent),
        "passed": percent >= quiz.passing_score,
    }


def grade(quiz: Quiz, employee_id: str, answers: list[int]) -> QuizResult:
    """Grade a new attempt."""
    return QuizResult(quiz_id=quiz.quiz_id, employee_id=employee_id,
                      answers=answers, **score(quiz, answers))


def regrade(quiz: Quiz, results: list[QuizResult]) -> list[QuizResult]:
    """Grade saved attempts again, keeping the old score of any that change."""
    regraded = []
    for result in results:
        new_score = score(quiz, result.answers)
        old_score = {key: getattr(result, key) for key in new_score}
        if new_score != old_score:
            history = result.earlier_scores + [{**old_score, "replaced_at": now()}]
            result = replace(result, **new_score, earlier_scores=history)
        regraded.append(result)
    return regraded
