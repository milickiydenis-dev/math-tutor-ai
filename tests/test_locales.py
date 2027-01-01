import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import unittest

from backend.diagnostics.engine import Engine
from backend.diagnostics.sessions import Command, Sessions
from backend.exercises.generate import FAMILIES, generate
from backend.exercises.validation import accepts
from backend.knowledge.graph import load_map
from backend.locales import BANK, curated_text
from backend.pedagogy.content import TEACHING
from backend.pedagogy.lessons import run, LessonCommand

ROOT = Path(__file__).resolve().parents[1]


class Locales(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph=load_map().curriculum
        cls.engine=Engine(cls.graph)

    def test_ui_keys(self):
        subprocess.run(["node","tests/locale_keys.mjs"],cwd=ROOT,check=True)

    def test_graph_and_teaching(self):
        for row in self.graph.tracks+self.graph.domains+self.graph.strategies+self.graph.competencies:
            self.assertTrue(all(row.labels.model_dump().values()))
        self.assertEqual(len(self.graph.competencies),79)
        content=json.loads((ROOT/"frontend/src/i18n/teaching.json").read_bytes())
        for lang in ("en","de"):
            self.assertEqual(set(content[lang]),set(TEACHING))
            for card in content[lang].values():
                self.assertEqual(set(card),{"concept","misconception","question","hints","explanation","alternative"})
                self.assertTrue(all(card.values()))
                self.assertEqual(len(card["hints"]),2)
                self.assertNotRegex(str(card),r"[А-я]")

    def test_curated_and_hidden_hints(self):
        self.assertEqual(set(BANK),set(self.engine.bank))
        for q in self.engine.bank.values():
            for lang in ("en","de"):
                item=curated_text(q,True)[lang]
                self.assertTrue(item["prompt"] and item["hints"][0])
                self.assertEqual(len(set(item["options"])),3)
                self.assertNotRegex(str(item),r"[А-я]")
                self.assertFalse(curated_text(q,False)[lang]["hints"])
                if all(re.fullmatch(r"[0-9]+",s) for s in q.options):
                    self.assertEqual(item["options"][q.key],q.options[q.key])

    def test_exercise_identity(self):
        for family in FAMILIES:
            for level in (1,2,3):
                for seed in range(5):
                    item=generate(family,level,seed)
                    self.assertEqual(set(item.public()["translations"]),{"ru","en","de"})
                    for lang in ("en","de"):
                        q=generate(family,level,seed,lang)
                        self.assertEqual(q.id,item.id)
                        self.assertTrue(all(accepts(item,s) for s in q.solutions))
                        self.assertEqual(q.options,item.options)
                        self.assertNotRegex(str([q.prompt,q.hints]),r"[А-я]")

    def test_sessions(self):
        with TemporaryDirectory(dir=ROOT) as folder:
            service=Sessions(Path(folder)/"isolated.sqlite3",self.engine)
            assessment=service.run(Command(action="start",level=1))
            self.assertEqual(assessment["question"]["translations"]["en"]["prompt"],BANK["count_1"]["en"]["prompt"])
            lesson=run(service,LessonCommand(action="start"))
            # Opening the lesson reserves a different curated item before language changes.
            baseline=service.run()
            self.assertEqual(assessment["question_id"],baseline["question_id"])
            self.assertEqual(assessment["remaining"]-1,baseline["remaining"])
            for lang in ("de","ru","en"):
                self.assertTrue(lesson["skills"][lesson["plan"][0]["skill"]]["labels"][lang])
                self.assertEqual(service.run(),baseline)
                self.assertEqual(run(service)["revision"],lesson["revision"])
            self.assertFalse(service.records())

