"""The only part of the program that reads or writes saved data.

Keeping it in one place means JSON files could be swapped for a database
later without changing the rest of the program.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict
from pathlib import Path

from .models import Quiz, QuizResult


class QuizStorage:
    def __init__(self, folder: Path):
        self.quiz_folder = Path(folder) / "quizzes"
        self.result_folder = Path(folder) / "results"
        self.quiz_folder.mkdir(parents=True, exist_ok=True)
        self.result_folder.mkdir(parents=True, exist_ok=True)

    def new_quiz_id(self, title: str) -> str:
        """Make an id from the title that no saved quiz is using."""
        base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:50] or "quiz"
        quiz_id, number = base, 2
        while self._path(self.quiz_folder, quiz_id).exists():
            quiz_id = f"{base}-{number}"
            number += 1
        return quiz_id

    def save_quiz(self, quiz: Quiz) -> None:
        self._write(self._path(self.quiz_folder, quiz.quiz_id), quiz.to_dict())

    def load_quiz(self, quiz_id: str) -> Quiz:
        return Quiz.from_dict(self._read(self._path(self.quiz_folder, quiz_id)))

    def list_quizzes(self) -> list[Quiz]:
        paths = sorted(self.quiz_folder.glob("*.json"))
        return [Quiz.from_dict(self._read(path)) for path in paths]

    def save_result(self, result: QuizResult) -> None:
        """Add an attempt. Earlier attempts are always kept."""
        path = self._path(self.result_folder, result.quiz_id)
        saved = self._read(path) if path.exists() else []
        saved.append(asdict(result))
        self._write(path, saved)

    def save_correction(self, quiz: Quiz, results: list[QuizResult]) -> None:
        """Save a corrected quiz and its regraded results together."""
        old_quiz = self.load_quiz(quiz.quiz_id)
        self.save_quiz(quiz)
        try:
            self._write(self._path(self.result_folder, quiz.quiz_id),
                        [asdict(result) for result in results])
        except OSError:
            # Put the old quiz back so the answer key and scores still match.
            self.save_quiz(old_quiz)
            raise

    def load_results(self, quiz_id: str) -> list[QuizResult]:
        path = self._path(self.result_folder, quiz_id)
        if not path.exists():
            return []
        return [QuizResult(**item) for item in self._read(path)]

    @staticmethod
    def _path(folder: Path, quiz_id: str) -> Path:
        # Stops an id like "../../secrets" from reaching other folders.
        if not re.fullmatch(r"[a-z0-9-]+", quiz_id):
            raise ValueError("That quiz id is not valid.")
        return folder / f"{quiz_id}.json"

    @staticmethod
    def _read(path: Path):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise ValueError(f"{path.name} is damaged and can't be read.") from error

    @staticmethod
    def _write(path: Path, data) -> None:
        # Write a temporary file first, so a crash can't leave half a file.
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
        temporary.replace(path)
