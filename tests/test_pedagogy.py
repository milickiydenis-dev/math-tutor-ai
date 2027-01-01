import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import ValidationError

from backend.diagnostics.engine import Engine
from backend.diagnostics.sessions import Sessions
from backend.exercises.store import FAMILIES, load
from backend.knowledge.graph import load_map
from backend.pedagogy.content import TEACHING, VisualSpec, TutorAction, ReviewRules
from backend.pedagogy.lessons import InvalidAction, LessonCommand, run
from backend.pedagogy.planner import build, estimate


def attempts(days,level=2,ok=True,hints=0):
    return [dict(task=str(i),stamp=f"2026-01-{day:02}",level=level,ok=ok,hints=hints,
                 guided=False,mistake=None) for i,day in enumerate(days)]


class Pedagogy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = Engine(load_map().curriculum)

    def test_mastery_needs_multiple_variants_and_retrieval(self):
        today = date(2026,1,6)
        for observations in (attempts([1]*5),attempts([1,2,2,6],1),
                             attempts([1,2,2,6],hints=1),attempts([1])*5):
            self.assertNotEqual(estimate(observations,today)["state"],"mastered")
        self.assertEqual(estimate(attempts([1,2,2,6]),today)["state"],"mastered")
        self.assertEqual(estimate(attempts([1],ok=False),today)["state"],"unknown")

    def test_spacing(self):
        rows = attempts([1,2,6])
        rules = ReviewRules(version=1,intervals=[1,3,7],retention_days=3)
        state = estimate(rows,date(2026,1,13),rules)
        self.assertEqual((state["due"],state["retained"],state["state"]),
                         ("2026-01-13","2026-01-06","review_required"))
        rows.append(dict(attempts([13],ok=False)[0],task="new"))
        self.assertEqual(estimate(rows,date(2026,1,13),rules)["due"],"2026-01-14")

    def test_readiness_and_priorities(self):
        today = date(2026,1,1)
        good = estimate(attempts([1,1]),today)
        plan = build(self.engine,{"sort":good,"count":good},[],15,False)
        self.assertEqual(plan[1]["skill"],"pattern")
        self.assertEqual(plan[1]["reason"],"ready")
        self.assertEqual(build(self.engine,{},[],10,True)[1]["skill"],"check")
        weak = estimate(attempts([1,1],ok=False),today)
        warm = build(self.engine,{"divide":weak},[],10,False)[0]
        self.assertEqual((warm["skill"],warm["reason"]),("divide","prerequisite"))
        overdue = estimate(attempts([1,1]),date(2026,1,4))
        self.assertEqual(build(self.engine,{"area":overdue},[],10,False)[0]["skill"],"area")

    def test_coverage_and_contracts(self):
        for minutes in (10,15,20,25):
            plan = build(self.engine,{},[],minutes,False)
            self.assertEqual(len(plan),6+(minutes-10)//5)
            self.assertTrue(all(x["skill"] in FAMILIES for x in plan))
            self.assertIn(plan[1]["skill"],TEACHING)
        for t in TEACHING.values():
            TutorAction(skill=t.skill,action="request_visualization",visual=t.visual)
        with self.assertRaises(ValidationError):
            VisualSpec(version=1,kind="script",values=[],objective="turn",interaction="step")

    def test_session_and_feedback(self):
        with TemporaryDirectory(dir=Path(__file__).resolve().parents[1]) as folder:
            path = Path(folder)/"lesson.sqlite3"
            sessions = Sessions(path,self.engine)
            view = run(sessions,LessonCommand(action="start",minutes=10))
            def send(action,**kwargs):
                nonlocal view
                cmd = LessonCommand(action=action,lesson=view["lesson"],revision=view["revision"],**kwargs)
                view = run(sessions,cmd)
                return cmd
            pause = send("pause")
            sessions = Sessions(path,self.engine)
            self.assertEqual(run(sessions)["status"],"paused")
            with self.assertRaises(InvalidAction):
                run(sessions,pause)
            send("resume")
            send("skip")
            send("next",feedback="easy")
            self.assertEqual(view["plan"][2]["level"],2)
            for _ in range(12):
                if view["status"]=="complete":
                    break
                if view.get("question"):
                    with sessions.connection() as db:
                        q = load(db,view["task"])
                    send("answer",answer=q.solutions[0])
                send("next")
            self.assertEqual(view["status"],"complete")
            self.assertGreater(view["summary"]["independent"],0)
            self.assertEqual(run(sessions)["recommendation"],view["recommendation"])
            self.assertEqual(sessions.records(),{})
            with sessions.connection() as db:
                self.assertGreater(db.execute("SELECT COUNT(*) FROM review_schedule").fetchone()[0],0)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM practice_evidence").fetchone()[0],0)

