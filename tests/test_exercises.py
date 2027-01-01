import re
import unittest
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.diagnostics.engine import Engine
from backend.diagnostics.sessions import Sessions, Command
from backend.exercises.generate import FAMILIES, generate
from backend.exercises.store import PracticeCommand, practice, summary, load
from backend.exercises.validation import accepts, expression, verify
from backend.knowledge.graph import load_map


class Exercises(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = Engine(load_map().curriculum)

    def test_registry_reproduction_and_levels(self):
        self.assertEqual(len(FAMILIES),22)
        self.assertEqual({self.engine.track[s] for s in FAMILIES},
                         {"math","strategy","spatial","analysis","school"})
        for skill in FAMILIES:
            for level in (1,2,3):
                for seed in range(12):
                    q = generate(skill,level,seed)
                    self.assertEqual(q, generate(skill,level,seed))
                    de = generate(skill,level,seed,"de")
                    self.assertEqual((q.id, q.difficulty),(de.id,level))
                    self.assertTrue(all(accepts(q,s) for s in de.solutions))
                    self.assertFalse(any("{" in text for text in [q.prompt,*q.hints,*de.hints,de.prompt]))
                    self.assertFalse({"solutions","steps","mistakes"} & q.public().keys())
                    if skill == "add":
                        a,b = map(int,re.findall(r"\d+",q.prompt))
                        self.assertEqual(len(str(a)),level+1)
                        self.assertTrue(accepts(q,str(a+b)))
                    if skill == "divide":
                        a,b = map(int,re.findall(r"\d+",q.prompt))
                        self.assertGreater(b,0)
                        self.assertEqual(a,b*int(q.solutions[0]))
                    if skill == "fracsum":
                        a,b,c,d = map(int,re.findall(r"\d+",q.prompt))
                        self.assertEqual(Fraction(q.solutions[0]),Fraction(a,b)+Fraction(c,d))
        for args in [("count",1),("area",0),("area",4)]:
            with self.assertRaises(ValueError):
                generate(*args,1)

    def test_equivalence_steps_and_safety(self):
        self.assertEqual(expression("2*(x+3)/4"),expression("0,5x + 1.5"))
        q = generate("variable",1,1)
        self.assertTrue(accepts(q,q.solutions[0],"("+q.intermediate+") + x - x"))
        self.assertFalse(accepts(q,q.solutions[0],"x + 1"))
        for raw in ["__import__('os')","x.__class__","1/0","1/(x-x)","1/x","x*x",
                    "2**50", "1e9","[1]","9"*100,"("*50+"1"+")"*50,"", "x;1", "sin(x)"]:
            with self.assertRaises(ValueError,msg=raw):
                expression(raw)
        for skill in ("priority","brackets","linear"):
            q = generate(skill,3,7)
            self.assertFalse(accepts(q,q.solutions[0],q.intermediate+"+1"))

    def test_types_and_invalid_data(self):
        q = generate("fracsum",2,4)
        value = Fraction(q.solutions[0])
        self.assertTrue(accepts(q,f"{2*value.numerator}/{2*value.denominator}"))
        self.assertFalse(accepts(q,"2/0"))
        q = generate("decsum",3,6)
        self.assertTrue(accepts(q,q.solutions[0].replace(",",".")))
        self.assertFalse(accepts(q,q.solutions[0]+"0"))
        q = generate("area",1,2)
        self.assertFalse(accepts(q,q.solutions[0].split()[0]+" км"))
        with self.assertRaises(ValueError):
            verify(q.model_copy(update={"render":{"sides":[-1,4]}}))
        q = generate("optimize",2,2)
        self.assertEqual(len(q.solutions),2)
        self.assertEqual(set(q.solutions),{o for o in q.options if accepts(q,o)})
        with self.assertRaises(ValueError):
            verify(q.model_copy(update={"solutions":q.solutions[:1]}))

    def test_isolation_and_persistence(self):
        with TemporaryDirectory(dir=Path(__file__).resolve().parents[1]) as folder:
            path = Path(folder)/"test.sqlite3"
            sessions = Sessions(path,self.engine)
            view = sessions.run(Command(action="start",generated=True,limit=3))
            seen = set()
            for i in range(3):
                sessions = Sessions(path,self.engine)
                self.assertEqual(sessions.run(),view)
                with sessions.connection() as db:
                    q = load(db,view["question_id"])
                self.assertNotIn(q.id,seen)
                seen.add(q.id)
                self.assertEqual(q.difficulty,2 if i<2 else 3)
                view = sessions.run(Command(action="answer",session_id=view["session_id"],
                                            question_id=q.id,answer=q.solutions[0]))
            self.assertEqual(view["status"],"complete")
            self.assertEqual(sessions.records()["add"].evidence_count,2)
            with sessions.connection() as db:
                for i in range(3):
                    item = practice(db,self.engine,PracticeCommand(action="start",skill="add",track="math"))
                    q = load(db,item["id"])
                    self.assertNotIn(q.id,seen)
                    seen.add(q.id)
                    self.assertEqual(q.difficulty,1 if i<2 else 2)
                    if i==2:
                        practice(db,self.engine,PracticeCommand(action="hint",exercise_id=q.id))
                    cmd = PracticeCommand(action="answer",exercise_id=q.id,answer=q.solutions[0])
                    self.assertTrue(practice(db,self.engine,cmd)["correct"])
                    self.assertIsNone(practice(db,self.engine,cmd))
                self.assertEqual(summary(db)["add"]["independent"],2)
                self.assertEqual(summary(db)["add"]["assisted"],1)
            self.assertEqual(sessions.records()["add"].evidence_count,2)

