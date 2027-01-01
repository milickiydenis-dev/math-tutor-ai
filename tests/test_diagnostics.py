import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.diagnostics.engine import Engine
from backend.diagnostics.sessions import Command, Conflict, Sessions
from backend.knowledge.graph import load_map, Mastery


class DiagnosticsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = Engine(load_map().curriculum)

    def setUp(self):
        temp = TemporaryDirectory(dir=Path(__file__).resolve().parents[1])
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "isolated.sqlite3"
        self.store = Sessions(self.path, self.engine)
        self.view = self.store.run()

    def send(self, action, **kwargs):
        cmd = Command(action=action, session_id=self.view.get("session_id"),
                      question_id=self.view.get("question_id"), **kwargs)
        self.view = self.store.run(cmd)
        return cmd

    def question(self):
        return self.engine.bank[self.view["question_id"]]

    def answer(self, right=True):
        return self.send("answer", choice=(self.question().key + int(not right)) % 3)

    def test_progression_and_stale_submission(self):
        self.send("start", level=2)
        first = self.question()
        self.assertEqual(first.difficulty, 2)
        stale = self.answer()
        self.assertEqual(first.skill, self.question().skill)
        self.assertNotEqual(first.id, self.question().id)
        with self.assertRaises(Conflict):
            self.store.run(stale)
        self.answer()
        self.assertEqual(self.question().difficulty, 3)
        result = self.store.records()[first.skill]
        self.assertEqual((result.estimate, result.evidence_count), ("strength", 2))

    def test_fallback_only_after_repeated_errors(self):
        self.send("start", level=3)
        skill = self.question().skill
        self.answer(False)
        self.assertEqual(self.question().skill, skill)
        self.assertEqual(self.store.records()[skill].state, Mastery.UNKNOWN)
        self.answer(False)
        self.assertIn(self.question().skill, self.engine.skills[skill].prerequisites)
        self.assertEqual(self.store.records()[skill].estimate, "possible_gap")

    def test_mixed_evidence(self):
        self.send("start", limit=3)
        skill = self.question().skill
        self.answer(False)
        self.answer()
        self.assertEqual(self.question().skill, skill)
        self.send("hint")
        self.answer()
        self.assertEqual(self.store.records()[skill].state, Mastery.UNKNOWN)

    def test_pause_resume_and_local_evidence(self):
        self.send("start", level=1, limit=1)
        self.assertNotIn("key", self.view["question"])
        self.assertIsNone(self.view["question"]["hint"])
        self.send("hint")
        self.send("pause")
        self.store = Sessions(self.path, self.engine)
        self.assertEqual(self.store.run(), self.view)
        with self.assertRaises(Conflict):
            self.answer()
        self.send("resume")
        self.assertTrue(self.view["question"]["hint"])
        self.send("answer", choice=1, confidence="maybe")
        self.assertEqual(self.view["status"], "complete")
        with self.store.connection() as db:
            row, = self.store.history(db)
        self.assertEqual((row["question_id"], row["difficulty"], row["correct"], row["attempts"],
                          row["hints_used"], row["confidence"]), ("count_1", 1, 1, 1, 1, "maybe"))
        self.assertGreaterEqual(row["response_ms"], 0)
        self.assertEqual(self.store.records()["count"].state, Mastery.UNKNOWN)

    def test_answer_key(self):
        # Independently computed and manually checked answers in item order.
        expected = {
            "count": [4+3+2, 5+4+2, 6+2+4],
            "plus": [1+5, 3+6, 2+3], "minus": [10-4, 7-2, 9-6],
            "bridge": [7+6, 15-7, 9+7],
            "sort": [8, 13, 4],
            "truth": ["Есть и чётное, и нечётное число", "Ни одно число не чётное", "Все числа чётные"],
            "infer": ["Оно чётное", "В группе три жетона", "Прямоугольную плитку"],
            "square": ["e3", "g5", "a6"], "rook": ["c4", "e6", "b5"],
            "shape": ["круг", "треугольник", "прямоугольник"], "turn": ["↑", "→", "↓"],
            "prompt": ["Хватит ли зажимов?", "7 и 4", "метры"],
            "check": [197*4, 160*5//100, "0,75"],
        }
        self.assertEqual(len(self.engine.bank), 39)
        for skill, answers in expected.items():
            for i, answer in enumerate(answers, 1):
                q = self.engine.bank[f"{skill}_{i}"]
                self.assertEqual(q.options[q.key], str(answer))

    def test_no_repeats_or_invented_results(self):
        seen = set()
        self.assertFalse(self.store.records())
        while self.view["remaining"]:
            self.send("start", limit=10)
            while self.view["status"] == "active":
                self.assertNotIn(self.question().id, seen)
                seen.add(self.question().id)
                self.answer()
        self.assertEqual(seen, set(self.engine.bank))
        self.assertEqual(len(self.store.records()), 13)
        with self.assertRaises(Conflict):
            self.send("start")

