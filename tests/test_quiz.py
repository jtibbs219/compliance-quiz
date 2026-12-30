"""Run from the project folder with: python -m unittest"""

import contextlib
import csv
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from compliance_quiz.grading import grade, letter_grade, regrade
from compliance_quiz.menus import App
from compliance_quiz.models import APPROVED, PUBLISHED, REJECTED, Question, Quiz
from compliance_quiz.reports import completion_rows, load_roster, safe_cell, status_changes
from compliance_quiz.storage import QuizStorage

PROJECT = Path(__file__).resolve().parent.parent


def make_quiz(count=5, published=True, passing_score=80):
    questions = [Question(f"Question {n}", ["Right", "Wrong"], 0) for n in range(count)]
    quiz = Quiz("test-quiz", "Test quiz", passing_score, questions)
    if published:
        for question in questions:
            question.review(APPROVED, "Reviewer")
        quiz.publish()
    return quiz


class TempFolderTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)


class QuestionTests(unittest.TestCase):
    def test_bad_questions_are_refused(self):
        for text, options, correct in [
            ("", ["A", "B"], 0), ("Q", ["A"], 0), ("Q", ["A", " "], 0),
            ("Q", ["Same", "same"], 0), ("Q", ["A", "B"], 2), ("Q", ["A", "B"], -1),
        ]:
            with self.subTest(text=text, options=options, correct=correct):
                with self.assertRaises(ValueError):
                    Question(text, options, correct)


class ReviewTests(unittest.TestCase):
    def test_unreviewed_quiz_cannot_be_published(self):
        with self.assertRaises(ValueError):
            make_quiz(published=False).publish()

    def test_quiz_with_every_question_rejected_cannot_be_published(self):
        quiz = make_quiz(count=1, published=False)
        quiz.questions[0].review(REJECTED, "Reviewer")
        with self.assertRaises(ValueError):
            quiz.publish()

    def test_review_needs_a_name(self):
        with self.assertRaises(ValueError):
            make_quiz(published=False).questions[0].review(APPROVED, " ")

    def test_rejected_questions_are_not_graded(self):
        quiz = make_quiz(count=2, published=False)
        quiz.questions[0].review(APPROVED, "Reviewer")
        quiz.questions[1].review(REJECTED, "Reviewer")
        quiz.publish()
        self.assertEqual(grade(quiz, "E1", [0]).total, 1)


class GradingTests(unittest.TestCase):
    def test_letter_boundaries(self):
        for percent, letter in [(100, "A"), (90, "A"), (89.99, "B"), (80, "B"),
                                (70, "C"), (60, "D"), (59.99, "F"), (0, "F")]:
            self.assertEqual(letter_grade(percent), letter)

    def test_impossible_percentages_are_refused(self):
        for percent in (-1, 100.01):
            with self.assertRaises(ValueError):
                letter_grade(percent)

    def test_exact_passing_score_passes(self):
        self.assertTrue(grade(make_quiz(), "E1", [0, 0, 0, 0, 1]).passed)

    def test_just_below_passing_score_fails(self):
        # 2 of 3 is 66.67 after rounding, but 66.666... before it.
        quiz = make_quiz(count=3, passing_score=67)
        self.assertFalse(grade(quiz, "E1", [0, 0, 1]).passed)

    def test_unpublished_or_incomplete_attempts_are_refused(self):
        with self.assertRaises(ValueError):
            grade(make_quiz(published=False), "E1", [0] * 5)
        with self.assertRaises(ValueError):
            grade(make_quiz(), "E1", [0])


class StorageTests(TempFolderTest):
    def test_quiz_is_the_same_after_saving(self):
        storage, quiz = QuizStorage(self.folder), make_quiz()
        storage.save_quiz(quiz)
        self.assertEqual(storage.load_quiz(quiz.quiz_id), quiz)

    def test_same_title_gets_a_new_id(self):
        storage = QuizStorage(self.folder)
        storage.save_quiz(make_quiz())
        self.assertEqual(storage.new_quiz_id("Test Quiz"), "test-quiz-2")

    def test_ids_cannot_leave_the_folder(self):
        with self.assertRaises(ValueError):
            QuizStorage(self.folder).load_quiz("../secrets")

    def test_damaged_file_gives_a_clear_error(self):
        storage = QuizStorage(self.folder)
        (storage.quiz_folder / "broken.json").write_text("{oops", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "damaged"):
            storage.load_quiz("broken")


class ReportTests(TempFolderTest):
    def test_statuses_and_which_attempt_counts(self):
        quiz = make_quiz()
        roster = {i: {"employee_id": i, "name": i, "department": "Ops"}
                  for i in ("PASS", "FAIL", "NONE")}
        results = [
            grade(quiz, "PASS", [1] * 5), grade(quiz, "PASS", [0] * 5),
            grade(quiz, "PASS", [1] * 5), grade(quiz, "FAIL", [1] * 5),
        ]
        passed, failed, none = completion_rows(quiz, roster, results)
        self.assertEqual((passed["status"], passed["score_percent"], passed["attempts"]),
                         ("Passed", 100.0, 3))
        self.assertEqual((failed["status"], failed["completed_date"]), ("Failed", ""))
        self.assertEqual((none["status"], none["attempts"]), ("Not started", 0))

    def test_bad_rosters_are_refused(self):
        path = self.folder / "roster.csv"
        for text in ("employee_id,name\nE1,A\n",
                     "employee_id,name,department\nE1,A,X\nE1,B,X\n",
                     "employee_id,name,department\n,A,X\n"):
            path.write_text(text, encoding="utf-8")
            with self.assertRaises(ValueError):
                load_roster(path)

    def test_formulas_are_made_harmless(self):
        self.assertEqual(safe_cell("=1+1"), "'=1+1")


class CorrectionTests(TempFolderTest):
    def setUp(self):
        super().setUp()
        self.quiz = make_quiz()  # the key says 0 is right for every question
        self.results = [
            grade(self.quiz, "UP", [1, 0, 0, 0, 1]),    # 60, becomes 80
            grade(self.quiz, "DOWN", [0, 0, 0, 0, 1]),  # 80, becomes 60
            grade(self.quiz, "SAME", [1, 1, 1, 1, 1]),  # 0, becomes 20
        ]

    def fix_first_question(self):
        self.quiz.correct_answer_key(self.quiz.questions[0], 1, "Jordan", "Key was wrong")

    def test_regrade_moves_scores_both_ways_and_keeps_the_old_ones(self):
        self.fix_first_question()
        after = regrade(self.quiz, self.results)
        self.assertEqual([r.percent for r in after], [80, 60, 20])
        self.assertEqual([r.earlier_scores[0]["percent"] for r in after], [60, 80, 0])
        self.assertEqual([r.completed_at for r in after],
                         [r.completed_at for r in self.results])
        self.assertEqual(status_changes(self.results, after),
                         {"UP": "Passed", "DOWN": "Failed"})
        self.assertEqual(regrade(self.quiz, after), after)  # twice changes nothing more

    def test_report_shows_the_best_attempt_after_a_regrade(self):
        # Found by hand: both attempts pass after the regrade, and the report
        # used to show the first (80) instead of the better one (100).
        attempts = [grade(self.quiz, "E1", [1, 0, 0, 0, 1]),   # 60, becomes 80
                    grade(self.quiz, "E1", [1, 0, 0, 0, 0])]   # 80, becomes 100
        self.fix_first_question()
        roster = {"E1": {"employee_id": "E1", "name": "A", "department": "Ops"}}
        row = completion_rows(self.quiz, roster, regrade(self.quiz, attempts))[0]
        self.assertEqual((row["score_percent"], row["score_before_regrade"], row["regraded"]),
                         (100, 80, "Yes"))

    def test_correction_is_logged(self):
        self.fix_first_question()
        entry = self.quiz.corrections[0]
        self.assertEqual((entry["old_answer"], entry["new_answer"], entry["corrected_by"]),
                         ("Right", "Wrong", "Jordan"))

    def test_bad_corrections_are_refused(self):
        question = self.quiz.questions[0]
        for index, person, reason in [(0, "J", "R"), (5, "J", "R"), (1, "", "R"), (1, "J", " ")]:
            with self.assertRaises(ValueError):
                self.quiz.correct_answer_key(question, index, person, reason)
        self.assertEqual(self.quiz.corrections, [])

    def test_failed_save_leaves_the_old_answer_key(self):
        storage = QuizStorage(self.folder)
        storage.save_quiz(self.quiz)
        self.fix_first_question()
        real_write = storage._write

        def broken_write(path, data):
            if path.parent == storage.result_folder:
                raise PermissionError("locked")
            real_write(path, data)

        with patch.object(storage, "_write", broken_write):
            with self.assertRaises(PermissionError):
                storage.save_correction(self.quiz, [])
        self.assertEqual(storage.load_quiz("test-quiz").questions[0].correct_index, 0)

    def test_results_saved_by_the_first_version_still_load(self):
        storage = QuizStorage(self.folder)
        storage.save_result(self.results[0])
        path = storage.result_folder / "test-quiz.json"
        saved = json.loads(path.read_text(encoding="utf-8"))
        del saved[0]["earlier_scores"]
        path.write_text(json.dumps(saved), encoding="utf-8")
        self.assertEqual(storage.load_results("test-quiz"), [self.results[0]])


class WholeProgramTest(TempFolderTest):
    def test_from_sample_quiz_to_report(self):
        shutil.copytree(PROJECT / "sample_data", self.folder / "sample_data")
        typed = [
            "1", "1",                                     # HR, load sample
            "4", "1",                                     # publishing is blocked
            "3", "1", "Jordan", "1", "1",                 # approve questions 1 and 2
            "A", "2", "A", "1", "1",                      # "A" is refused; fix question 3
            "4", "1", "7",                                # publish, back
            "2", "nope",                                  # unknown employee
            "2", "e1001", "1", "B", "x", "C", "A", "D", "A",   # one typo, all correct
            "2", "E1002", "1", "A", "A", "A", "A", "A",   # 2 of 5
            "1", "6", "1", "7", "3",                      # report, back, quit
        ]
        screen = io.StringIO()
        with patch("builtins.input", side_effect=typed), contextlib.redirect_stdout(screen):
            App(self.folder).run()

        self.assertIn("5 question(s) still need review", screen.getvalue())
        self.assertIn("isn't on the roster", screen.getvalue())
        self.assertIn("Correct answer: A. Within 1 hour of noticing", screen.getvalue())
        quiz = QuizStorage(self.folder / "data").load_quiz("information-security-basics")
        self.assertEqual(quiz.status, PUBLISHED)
        self.assertEqual(quiz.questions[2].reviewed_by, "Jordan")
        report = self.folder / "reports" / "information-security-basics-completion.csv"
        with open(report, newline="", encoding="utf-8") as file:
            rows = list(csv.DictReader(file))
        self.assertEqual([row["status"] for row in rows],
                         ["Passed", "Failed"] + ["Not started"] * 3)
        self.assertEqual([row["score_percent"] for row in rows[:2]], ["100.0", "40.0"])


if __name__ == "__main__":
    unittest.main()
