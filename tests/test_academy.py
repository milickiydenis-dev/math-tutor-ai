"""MT-09A isolated deterministic checks."""
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from backend.academy.puzzles import BOARDS,SKILLS,EmptyBoard,generate,accepts
from backend.exercises.completion import ACADEMY
from backend.academy.service import TEXT,Command,recommend,run
from backend.diagnostics.engine import Engine
from backend.diagnostics.sessions import Sessions
from backend.knowledge.graph import load_map
from backend.pedagogy.planner import evidence
from backend.installation import ROOT
from backend.providers.text_mode import Manager


class Academy(unittest.IsolatedAsyncioTestCase):
    def test_piece_rules(self):
        moves=EmptyBoard().destinations
        self.assertEqual(set(moves("knight",8,0,{1,8})),{10,17})
        self.assertEqual(set(moves("knight",8,7,{13})),{22})
        self.assertEqual(len(moves("knight",8,27,set())),8)
        self.assertEqual(set(moves("rook",8,0,{3,16})),{1,2,8})
        self.assertFalse(moves("rook",8,-1,set()))
        self.assertFalse(moves("queen",8,0,set()))

    def test_seed_matrix(self):
        self.assertLessEqual(set(SKILLS),set(Engine(load_map().curriculum).skills))
        for k in SKILLS:
            if k in ACADEMY:continue  # Covered by the MT-09D suite.
            for level in range(1,4):
                for seed in range(25):
                    task,d,ans=generate(k,level,seed)
                    self.assertEqual(generate(k,level,seed),(task,d,ans))
                    for lang in ("ru","de","en"):
                        self.assertEqual(len(TEXT[lang][k]),6)
                        self.assertTrue(TEXT[lang][k][1].format(**d))
                    self.assertTrue(accepts(k,d,ans,ans))
                    self.assertFalse(accepts(k,d,ans,[[300]]))
                    self.assertFalse(accepts(k,d,ans,[ans[0]+ans[0]]))
                    if k in BOARDS:
                        # Independent breadth layers on (position, remaining checkpoints).
                        goals=tuple(d["targets"])
                        layer={(d["start"],goals)}
                        for _ in ans[0]:
                            self.assertNotIn((goals[-1],()),layer)
                            layer={(j,t[1:] if j==t[0] else t) for i,t in layer
                                   for j in d["edges"][i] if j not in t[1:]}
                        self.assertIn((goals[-1],()),layer)
                        if k=="method":
                            self.assertTrue(accepts(k,d,ans,ans[::-1]))
                            self.assertFalse(accepts(k,d,ans,[ans[0],ans[0]]))
                    if k=="optimize":
                        v=d["values"]
                        costs=[sum(v[i:i+level+1]) for i in range(0,len(v),level+1)]
                        self.assertEqual([i for i,x in enumerate(costs) if x==min(costs)],ans[0])
                    if k=="pattern":
                        a,b,c=d["values"]
                        self.assertEqual(ans,[[2*c-b]])
                    if k=="eliminate":
                        self.assertEqual(ans[0],[x for x in d["options"] if d["low"]<x<d["high"]
                            and x%d["divisor"]==d["rem"]])
                    if k=="cases":
                        self.assertEqual(ans[0],[i for i,p in enumerate(d["pairs"]) if sum(p)<=d["limit"]])
                    if k in ("mirror","turn"):
                        n=d["n"]
                        grid=[[y*n+x in d["source"] for x in range(n)] for y in range(n)]
                        result=list(zip(*grid[::-1])) if k=="turn" else [row[::-1] for row in grid]
                        self.assertEqual(ans[0],[y*n+x for y,row in enumerate(result) for x,v in enumerate(row) if v])

    async def test_persistence(self):
        with TemporaryDirectory(dir=ROOT/".tmp") as tmp:
            path=Path(tmp)/"test.db"
            engine=Engine(load_map().curriculum)
            sessions=Sessions(path,engine)
            manager=Manager(Path(tmp))
            for i,k in enumerate(("knight","rook","method","turn")):
                args=dict(skill=k,level=2,seed=i,language="de")
                async def send(action,entries=None):
                    return await run(sessions,manager,Command(action=action,entries=entries or [],**args))
                puzzle=await send("start")
                self.assertNotIn("example",puzzle)
                ans=generate(k,2,i)[2]
                if i==1:
                    self.assertTrue((await send("visual"))["highlight"])
                    self.assertEqual((await send("hint"))["hints"],2)
                if i==2:self.assertFalse((await send("check",[[99]]))["correct"])
                if i==3:self.assertEqual((await send("alternative"))["mode"],"fallback")
                result=await send("check",ans)
                self.assertTrue(result["correct"])
                self.assertEqual(result["independent"],i==0)
                await send("check",ans)
            sessions=Sessions(path,engine)
            with sessions.connection() as db:
                stats=evidence(db,date.today())
                self.assertEqual(stats["knight"]["independent"],1)
                self.assertEqual(stats["method"]["independent"],0)
                self.assertEqual(stats["rook"]["assisted"],1)
                self.assertEqual(sum(r["count"] for r in stats.values()),4)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM diagnostic_evidence").fetchone()[0],0)
            self.assertNotEqual(recommend(sessions)["skill"],"turn")
