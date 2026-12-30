"""The menus people see. All typing and printing happens here."""

from __future__ import annotations

import json
from pathlib import Path

from . import __version__
from .grading import grade, regrade
from .models import APPROVED, PUBLISHED, REJECTED, Question, Quiz
from .reports import completion_rows, load_roster, status_changes, write_report
from .storage import QuizStorage

LETTERS = "ABCDEF"


# ---------- small helpers for asking questions ----------

def ask_text(prompt: str) -> str:
    while True:
        answer = input(f"{prompt}: ").strip()
        if answer:
            return answer
        print("Please type something.")


def ask_number(prompt: str, low: int, high: int) -> int:
    while True:
        answer = input(f"{prompt} ({low}-{high}): ").strip()
        try:
            number = int(answer)
        except ValueError:
            number = None
        if number is not None and low <= number <= high:
            return number
        print(f"Please enter a whole number from {low} to {high}.")


def ask_letter(prompt: str, allowed: str) -> str:
    choices = "/".join(allowed)
    while True:
        answer = input(f"{prompt} ({choices}): ").strip().upper()
        if len(answer) == 1 and answer in allowed:
            return answer
        print(f"Please enter one of: {choices}")


def choose(title: str, options: list[str]) -> int:
    """Show a numbered list and return the chosen position, from 0."""
    print(f"\n{title}")
    for number, option in enumerate(options, start=1):
        print(f"  {number}. {option}")
    return ask_number("Choose", 1, len(options)) - 1


def show_question(question: Question, show_answer: bool = False) -> None:
    print(f"\n{question.text}")
    for position, option in enumerate(question.options):
        mark = "  <- marked correct" if show_answer and position == question.correct_index else ""
        print(f"  {LETTERS[position]}. {option}{mark}")


# ---------- the program ----------

class App:
    def __init__(self, project_folder: Path):
        self.samples = project_folder / "sample_data"
        self.reports = project_folder / "reports"
        self.storage = QuizStorage(project_folder / "data")
        self.roster = load_roster(self.samples / "employees.csv")

    def run(self) -> None:
        print(f"COMPLIANCE QUIZ TOOL (version {__version__})")
        while True:
            pick = choose("Who are you?", ["HR", "Employee", "Quit"])
            if pick == 0:
                self.hr_menu()
            elif pick == 1:
                self.attempt(self.take_quiz)
            else:
                print("Goodbye.")
                return

    def hr_menu(self) -> None:
        actions = [
            ("Load the sample quiz", self.load_sample),
            ("Create a quiz", self.create_quiz),
            ("Review draft questions", self.review_quiz),
            ("Publish a quiz", self.publish_quiz),
            ("Correct a published answer and regrade", self.correct_quiz),
            ("Create a completion report", self.create_report),
        ]
        labels = [label for label, _ in actions] + ["Back"]
        while True:
            pick = choose("HR menu", labels)
            if pick == len(actions):
                return
            self.attempt(actions[pick][1])

    @staticmethod
    def attempt(action) -> None:
        """Run a menu choice and explain problems instead of crashing."""
        try:
            action()
        except PermissionError as error:
            print(f"Can't write {error.filename}. Is it open in another program?")
        except (ValueError, OSError) as error:
            print(f"Problem: {error}")

    def pick_quiz(self, title: str, published: bool) -> Quiz | None:
        quizzes = [q for q in self.storage.list_quizzes()
                   if (q.status == PUBLISHED) == published]
        if not quizzes:
            print("There are no published quizzes." if published
                  else "There are no unpublished quizzes.")
            return None
        return quizzes[choose(title, [f"{q.title} ({q.quiz_id})" for q in quizzes])]

    # ---------- HR ----------

    def load_sample(self) -> None:
        text = (self.samples / "sample_quiz.json").read_text(encoding="utf-8")
        data = json.loads(text)
        quiz = Quiz(
            quiz_id=self.storage.new_quiz_id(data["title"]),
            title=data["title"],
            passing_score=data["passing_score"],
            questions=[Question(**q) for q in data["questions"]],
        )
        self.storage.save_quiz(quiz)
        print(f"Loaded '{quiz.title}' with {len(quiz.questions)} draft questions.")

    def create_quiz(self) -> None:
        title = ask_text("Quiz title")
        passing_score = ask_number("Passing score", 1, 100)
        questions = []
        while True:
            try:
                questions.append(self.ask_question())
            except ValueError as error:
                print(f"Question not added: {error}")
            if questions and ask_letter("Add another question?", "YN") == "N":
                break
        quiz = Quiz(self.storage.new_quiz_id(title), title, passing_score, questions)
        self.storage.save_quiz(quiz)
        print(f"Saved '{title}'. Its questions need review before publishing.")

    @staticmethod
    def ask_question() -> Question:
        text = ask_text("\nQuestion")
        count = ask_number("How many options", 2, len(LETTERS))
        options = [ask_text(f"Option {LETTERS[i]}") for i in range(count)]
        correct = ask_letter("Correct answer", LETTERS[:count])
        reference = ask_text("Policy section this comes from")
        return Question(text, options, LETTERS.index(correct), reference)

    def review_quiz(self) -> None:
        quiz = self.pick_quiz("Which quiz do you want to review?", published=False)
        if quiz is None:
            return
        drafts = quiz.draft_questions()
        if not drafts:
            print("Every question has been reviewed.")
            return
        reviewer = ask_text("Your name (saved with each decision)")
        for number, question in enumerate(drafts, start=1):
            print(f"\n--- Draft {number} of {len(drafts)} ---")
            show_question(question, show_answer=True)
            print(f"Policy section: {question.policy_reference}")
            # Numbers, not letters, so a decision can't be mistaken for an answer.
            decision = choose("What do you want to do?", [
                "Approve it as shown",
                "Change the correct answer, then approve it",
                "Reject it",
                "Stop for now",
            ])
            if decision == 3:
                break
            if decision == 1:
                allowed = LETTERS[:len(question.options)]
                question.correct_index = LETTERS.index(ask_letter("Correct answer", allowed))
            question.review(REJECTED if decision == 2 else APPROVED, reviewer)
            self.storage.save_quiz(quiz)  # save each decision as it's made
            if question.status == APPROVED:
                position = question.correct_index
                print(f"Approved. Correct answer: "
                      f"{LETTERS[position]}. {question.options[position]}")
            else:
                print("Rejected. Employees won't see this question.")
        print(f"\nApproved: {len(quiz.approved_questions())}. "
              f"Still waiting: {len(quiz.draft_questions())}.")

    def publish_quiz(self) -> None:
        quiz = self.pick_quiz("Which quiz do you want to publish?", published=False)
        if quiz is None:
            return
        quiz.publish()
        self.storage.save_quiz(quiz)
        print(f"Published '{quiz.title}'. Employees can take it now.")

    def correct_quiz(self) -> None:
        quiz = self.pick_quiz("Which quiz has the wrong answer?", published=True)
        if quiz is None:
            return
        questions = quiz.approved_questions()
        question = questions[choose("Which question?", [q.text for q in questions])]
        show_question(question, show_answer=True)
        print(f"Policy section: {question.policy_reference}")
        allowed = LETTERS[:len(question.options)]
        new_index = LETTERS.index(ask_letter("New correct answer", allowed))
        person = ask_text("Your name")
        reason = ask_text("Reason for the correction")
        quiz.correct_answer_key(question, new_index, person, reason)

        # Work out the effect first. Nothing is saved until HR says yes.
        before = self.storage.load_results(quiz.quiz_id)
        after = regrade(quiz, before)
        changed = sum(old != new for old, new in zip(before, after))
        print(f"\nNew correct answer: {LETTERS[new_index]}. {question.options[new_index]}")
        print(f"Attempts with a new score: {changed} of {len(before)}")
        for old, new in zip(before, after):
            if old != new:
                print(f"  {new.employee_id}, attempt on {new.completed_at[:10]}: "
                      f"{old.percent}% -> {new.percent}%")
        changes = status_changes(before, after)
        for employee_id, status in changes.items():
            name = self.roster.get(employee_id, {}).get("name", "not on roster")
            print(f"  {employee_id} ({name}) changes to {status}")
        if not changes:
            print("  Nobody's pass or fail status changes.")
        if ask_letter("Save the correction and new scores?", "YN") == "N":
            print("Nothing was changed.")
            return
        self.storage.save_correction(quiz, after)
        print("Saved. The original scores are kept in the results file.")

    def create_report(self) -> None:
        quiz = self.pick_quiz("Which quiz is the report for?", published=True)
        if quiz is None:
            return
        rows = completion_rows(quiz, self.roster, self.storage.load_results(quiz.quiz_id))
        path = self.reports / f"{quiz.quiz_id}-completion.csv"
        write_report(path, rows)
        for status in ("Passed", "Failed", "Not started"):
            print(f"{status}: {sum(row['status'] == status for row in rows)}")
        print(f"Saved to {path}")

    # ---------- employees ----------

    def take_quiz(self) -> None:
        employee = self.roster.get(ask_text("Employee id (try E1001)").upper())
        if employee is None:
            print("That employee id isn't on the roster.")
            return
        print(f"Welcome, {employee['name']}.")
        quiz = self.pick_quiz("Which quiz?", published=True)
        if quiz is None:
            return
        questions = quiz.approved_questions()
        answers = []
        for question in questions:
            show_question(question)
            allowed = LETTERS[:len(question.options)]
            answers.append(LETTERS.index(ask_letter("Your answer", allowed)))

        result = grade(quiz, employee["employee_id"], answers)
        self.storage.save_result(result)
        print(f"\nScore: {result.correct} of {result.total} "
              f"({result.percent}%, {result.letter})")
        print("You passed." if result.passed
              else f"You need {quiz.passing_score}% to pass. You can try again.")
        for question, answer in zip(questions, answers):
            if answer != question.correct_index:
                print(f"Review {question.policy_reference}: {question.text}")
