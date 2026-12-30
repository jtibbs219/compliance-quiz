"""The things the program works with: questions, quizzes, and results."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime

# A question starts as a draft and needs a person to approve it.
DRAFT = "draft"
APPROVED = "approved"
REJECTED = "rejected"

# A quiz is hidden from employees until it is published.
UNPUBLISHED = "unpublished"
PUBLISHED = "published"


def now() -> str:
    """Current local date and time, with its UTC offset, as text."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


@dataclass
class Question:
    text: str
    options: list[str]
    correct_index: int  # position in options, counting from 0
    policy_reference: str = ""
    status: str = DRAFT
    reviewed_by: str = ""
    reviewed_at: str = ""

    def __post_init__(self):
        if not self.text.strip():
            raise ValueError("A question needs some text.")
        if len(self.options) < 2:
            raise ValueError("A question needs at least 2 options.")
        cleaned = [option.strip().lower() for option in self.options]
        if "" in cleaned:
            raise ValueError("Options can't be blank.")
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("Two options are the same.")
        if not 0 <= self.correct_index < len(self.options):
            raise ValueError("The correct answer must be one of the options.")

    def review(self, decision: str, reviewer: str) -> None:
        """Record who approved or rejected this question, and when."""
        if decision not in (APPROVED, REJECTED):
            raise ValueError("The decision must be approved or rejected.")
        if not reviewer.strip():
            raise ValueError("A reviewer name is required.")
        self.status = decision
        self.reviewed_by = reviewer.strip()
        self.reviewed_at = now()


@dataclass
class Quiz:
    quiz_id: str
    title: str
    passing_score: int = 80
    questions: list[Question] = field(default_factory=list)
    status: str = UNPUBLISHED
    corrections: list[dict] = field(default_factory=list)

    def __post_init__(self):
        if not self.title.strip():
            raise ValueError("A quiz needs a title.")
        if not 1 <= self.passing_score <= 100:
            raise ValueError("The passing score must be from 1 to 100.")

    def approved_questions(self) -> list[Question]:
        return [q for q in self.questions if q.status == APPROVED]

    def draft_questions(self) -> list[Question]:
        return [q for q in self.questions if q.status == DRAFT]

    def publish_problems(self) -> list[str]:
        """Everything that blocks publishing. An empty list means ready."""
        problems = []
        if self.status == PUBLISHED:
            problems.append("This quiz is already published.")
        waiting = len(self.draft_questions())
        if waiting:
            problems.append(f"{waiting} question(s) still need review.")
        if not self.approved_questions():
            problems.append("There are no approved questions.")
        return problems

    def publish(self) -> None:
        problems = self.publish_problems()
        if problems:
            raise ValueError(" ".join(problems))
        self.status = PUBLISHED

    def correct_answer_key(self, question: Question, new_index: int,
                           person: str, reason: str) -> None:
        """Fix a wrong answer after publishing, and log who, when, and why."""
        if self.status != PUBLISHED:
            raise ValueError("Only a published quiz needs a correction.")
        if not person.strip() or not reason.strip():
            raise ValueError("A correction needs a name and a reason.")
        if not 0 <= new_index < len(question.options):
            raise ValueError("The correct answer must be one of the options.")
        if new_index == question.correct_index:
            raise ValueError("That is already the correct answer.")
        self.corrections.append({
            "question": question.text,
            "old_answer": question.options[question.correct_index],
            "new_answer": question.options[new_index],
            "corrected_by": person.strip(),
            "reason": reason.strip(),
            "corrected_at": now(),
        })
        question.correct_index = new_index

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> Quiz:
        questions = [Question(**q) for q in data["questions"]]
        return cls(**{**data, "questions": questions})


@dataclass
class QuizResult:
    quiz_id: str
    employee_id: str
    correct: int
    total: int
    percent: float
    letter: str
    passed: bool
    answers: list[int]
    completed_at: str = field(default_factory=now)
    # Scores from before each regrade, oldest first.
    earlier_scores: list[dict] = field(default_factory=list)
