import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from pydantic import ValidationError

from backend.diagnostics.engine import Engine
from backend.diagnostics.sessions import Sessions, Command
from backend.exercises.generate import FAMILIES, generate
from backend.knowledge.graph import load_map
from backend.pedagogy.content import TEACHING
from backend.pedagogy.visuals import VisualSpec, TutorAction, laboratory, teaching_action

ROOT = Path(__file__).resolve().parents[1]


class VisualTests(unittest.TestCase):
    def test_examples(self):
        actions = [TutorAction.model_validate(a) for a in laboratory()]
        self.assertEqual(len(actions),10)
        self.assertEqual([a.visual.result() for a in actions],
                         ["3","5/6","24","2,43","4","40","7","15","(2, -3)","8"])
        self.assertEqual(sum(bool(teaching_action(t)) for t in TEACHING.values()),12)
        self.assertEqual(len(TEACHING),14)

    def test_invalid_requests(self):
        for command in laboratory():
            for change in ({"kind":"script"},{"version":3},{"values":[-100001,0]},
                           {"html":"<svg/>"},{"interaction":"execute"},{"values":[True,False]}):
                with self.assertRaises(ValidationError):
                    VisualSpec.model_validate({**command["visual"],**change})
        item = laboratory()[1]
        for request in (dict(action="change",index=1,value=0),dict(action="highlight",index=10),
                        dict(action="eval"),dict(action="next",value=3),dict(skill="add")):
            with self.assertRaises(ValidationError):
                TutorAction.model_validate({**item,**request})

    def test_solution_binding(self):
        covered=set()
        for skill in FAMILIES:
            for level in range(1,4):
                for seed in range(20):
                    q=generate(skill,level,seed,"de" if seed%2 else "ru")
                    self.assertNotIn("visual",q.public(2))
                    if "visual" not in q.render:
                        if skill=="subtract":
                            self.assertGreater(int(q.prompt.split()[0]),10000)
                        continue
                    covered.add(skill)
                    v=TutorAction.model_validate(q.public(1,support=True)["visual"]).visual
                    if skill=="optimize":
                        paths=q.render["paths"]
                        self.assertEqual({name for name,path in zip("ABC",paths)
                                          if sum(path)==int(v.result())},set(q.solutions))
                    elif skill=="area":
                        self.assertEqual(v.result(),q.solutions[0].split()[0])
                    else:
                        self.assertEqual(v.result(),q.solutions[0])
        self.assertEqual(len(covered),13)

    def test_no_diagnostic_leak(self):
        with TemporaryDirectory(dir=ROOT) as folder:
            service=Sessions(Path(folder)/"test.sqlite3",Engine(load_map().curriculum))
            state=service.run(Command(action="start",generated=True))
            for _ in range(2):
                state=service.run(Command(action="hint",session_id=state["session_id"],
                                          question_id=state["question_id"]))
                self.assertFalse({"solutions","steps","visual"} & state["question"].keys())
                self.assertNotIn("visual",state["question"]["render"])

    def test_typescript_controls(self):
        subprocess.run(["node","tests/visual_state.mjs"],cwd=ROOT,check=True)

