import unittest

import quizlib

QUIZ_MD = """# 퀴즈

## Q1. 첫 문항
- A. a
- B. b

## Q2. 둘째 문항
- A. a
- B. b
"""
KEY_DATA = {"answers": {"1": "B", "2": "a"}, "explanations": {"1": "해설1", "2": "해설2"}}


class QuestionNumbersTest(unittest.TestCase):
    def test_reads_numbers_in_order(self):
        self.assertEqual(quizlib.question_numbers(QUIZ_MD), [1, 2])


class ParseAnswersTest(unittest.TestCase):
    def test_numbered_pairs(self):
        self.assertEqual(quizlib.parse_answers("/answer 1-B 2-c 3:A 4) d 5 B"),
                         {1: "B", 2: "C", 3: "A", 4: "D", 5: "B"})

    def test_positional_letters(self):
        self.assertEqual(quizlib.parse_answers("/answer BCADB"),
                         {1: "B", 2: "C", 3: "A", 4: "D", 5: "B"})

    def test_positional_with_spaces(self):
        self.assertEqual(quizlib.parse_answers("/answer b c a"), {1: "B", 2: "C", 3: "A"})

    def test_multiline(self):
        self.assertEqual(quizlib.parse_answers("/answer\n1-B\n2-C"), {1: "B", 2: "C"})

    def test_unreadable(self):
        self.assertIsNone(quizlib.parse_answers("/answer 잘 모르겠어요"))
        self.assertIsNone(quizlib.parse_answers("/answer"))
        self.assertIsNone(quizlib.parse_answers("답은 B"))

    def test_choice_out_of_range_not_taken(self):
        self.assertIsNone(quizlib.parse_answers("/answer 1-E"))


class GradeTest(unittest.TestCase):
    KEY = {1: "B", 2: "A", 3: "D"}

    def test_all_correct(self):
        self.assertEqual(quizlib.grade({1: "B", 2: "A", 3: "D"}, self.KEY), [])

    def test_wrong_and_missing(self):
        self.assertEqual(quizlib.grade({1: "B", 2: "C"}, self.KEY), [2, 3])

    def test_extra_answers_ignored(self):
        self.assertEqual(quizlib.grade({1: "B", 2: "A", 3: "D", 9: "A"}, self.KEY), [])


class ValidateKeyTest(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(quizlib.validate_key(KEY_DATA, [1, 2]), {1: "B", 2: "A"})

    def test_question_mismatch(self):
        with self.assertRaises(ValueError):
            quizlib.validate_key(KEY_DATA, [1, 2, 3])

    def test_missing_explanation(self):
        with self.assertRaises(ValueError):
            quizlib.validate_key({"answers": {"1": "A"}, "explanations": {}}, [1])

    def test_invalid_choice(self):
        with self.assertRaises(ValueError):
            quizlib.validate_key({"answers": {"1": "E"}, "explanations": {"1": "x"}}, [1])


class CryptoTest(unittest.TestCase):
    def test_round_trip(self):
        sealed = quizlib.encrypt_key(KEY_DATA, "pw-123")
        self.assertNotIn("해설1", sealed)
        self.assertEqual(quizlib.decrypt_key(sealed, "pw-123"), KEY_DATA)

    def test_wrong_passphrase_fails(self):
        sealed = quizlib.encrypt_key(KEY_DATA, "pw-123")
        with self.assertRaises(Exception):
            quizlib.decrypt_key(sealed, "other")


if __name__ == "__main__":
    unittest.main()
