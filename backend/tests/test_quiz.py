import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from services.quiz_engine import Question


class TestQuiz(unittest.TestCase):
    def test_browser_answer(self):
        question = Question(question="Which animal jumps over the dog?",
                            options=["Cat", "Fox", "Mouse", "Wolf"], correct_index=1,
                            explanation="The quick brown fox jumps over the lazy dog.")
        self.assertEqual(question.for_browser()["correct_answer"], "Fox")

    def test_invalid_index(self):
        with self.assertRaises(ValueError):
            Question(question="Which animal?", options=["Cat", "Fox", "Mouse", "Wolf"],
                     correct_index=4, explanation="Out of range")


if __name__ == "__main__":
    unittest.main()
