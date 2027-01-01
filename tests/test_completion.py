"""Independent solution checks, translation invariants, and Academy integration."""
from fractions import Fraction
from itertools import combinations
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

from backend.academy import puzzles, service
from backend.diagnostics.engine import Engine
from backend.diagnostics.sessions import Sessions
from backend.exercises.completion import ACADEMY, CARDS, ROWS, LANGS, VERSION
from backend.exercises.generate import generate, FAMILIES
from backend.exercises.validation import accepts
from backend.knowledge.graph import load_map
from backend.pedagogy.content import LOCAL_CARDS, TEACHING
from backend.installation import ROOT
from backend.providers.text_mode import Manager


def rel(x,y):
    return "<" if x<y else ">" if x>y else "="


def solve(item):
    skill=item.skill
    text=item.prompt.replace("−","-")
    numbers=list(map(int,re.findall(r"-?\d+",text)))
    fig=item.render.get("figure") or {}
    options=item.options
    if skill in ("compare","place","line"):
        return rel(*numbers)
    if skill=="tens":return str((numbers[0]+numbers[1]*10)//10)
    if skill=="groups":
        terms=text.split(" as ")[0].removeprefix("Write ").split(" + ")
        assert len(set(terms))==1
        return f"{len(terms)} × {terms[0]}"
    if skill=="table":return str(numbers[0]*numbers[1])
    if skill in ("parts","fractional"):
        n,a=fig["divisions"],fig["marked"]
        assert 0<a<n<=10
        return str(Fraction(a,n))
    if skill=="absolute":
        return str(-numbers[0] if "opposite" in text else abs(numbers[0]))
    if skill=="change":
        a,b=numbers
        return str(Fraction(b-a,a)*100)
    if skill=="missing":
        equation=re.search(r"in (.+)\.",text)[1]
        left,right=equation.split(" = ")
        # Search over all possible integer substitutions in this affine equation.
        answer=[]
        for x in range(100):
            terms=left.replace("□",str(x)).split()
            y=int(terms[0])+int(terms[2]) if terms[1]=="+" else int(terms[0])-int(terms[2])
            if y==int(right):answer.append(x)
        assert len(answer)==1
        return str(answer[0])
    if skill=="length":return str((numbers[1]-numbers[0])//10)
    if skill=="angle":
        assert fig["degrees"] in {20,30,45,50,60,75,90,105,110,135,140,170}
        return str(fig["degrees"])
    if skill=="story":
        total,part=numbers
        return f"{total} + {part}" if "total" in text else f"{total} - {part}"
    if skill=="model":
        fixed,unit,total=numbers
        return str(next(x for x in range(100) if fixed+unit*x==total))
    if skill=="hypothesis":
        a,a2,b,cutoff=numbers
        out=[v for v in options if a*int(v)!=a2*int(v)+(b if int(v)>cutoff else 0)]
    elif skill=="branch":
        out=[v for v in options if list(map(int,v.split(", ")))==sorted(set(numbers))]
    elif skill=="robust":
        needed,*scores=numbers
        out=[label for i,label in enumerate("ABC") if all(x>=needed for x in scores[2*i:2*i+2])]
    elif skill=="cover":
        size=fig["size"]
        # Search row/column bit masks, independent of generator's selected-row construction.
        points=[divmod(i,size) for i in fig["marks"]]
        for k in range(size+1):
            masks=[sum(1<<j for j in c) for c in combinations(range(size),k)]
            if any(all((r>>i)&1 or (c>>j)&1 for i,j in points) for r in masks for c in masks):
                return str(k)
        raise AssertionError
    elif skill=="tile":
        count,unit,width=numbers
        assert unit==1
        out=[]
        for option in options:
            x,y=map(int,option.split(" × "))
            if x*y==count*width and (x%width==0 or y%width==0):out.append(option)
    elif skill=="net":
        # Fold the strip by successively rotating its outward faces.
        labels=fig["labels"]
        normals=dict(zip(labels,[(0,0,1),(1,0,0),(0,0,-1),(-1,0,0),(0,1,0),(0,-1,0)]))
        asked=re.search(r"opposite ([A-F])",text)[1]
        out=[letter for letter,n in normals.items() if n==tuple(-i for i in normals[asked])]
    elif skill=="explain":
        n,cap=numbers
        boxes=(n+cap-1)//cap
        out=[v for v in options if v==f"{boxes}: {n%cap} > 0"]
    else:raise AssertionError(skill)
    assert len(out)==1,(skill,out)
    return out[0]


class Completion(unittest.IsolatedAsyncioTestCase):
    def test_seed_matrix(self):
        for skill in ROWS:
            for level in (1,2,3):
                for seed in range(20):
                    item=generate(skill,level,seed,"en")
                    self.assertEqual(item.solutions,[solve(item)],item.prompt)
                    self.assertEqual(item.version,VERSION)
                    for lang in LANGS:
                        other=generate(skill,level,seed,lang)
                        self.assertEqual((item.id,item.options,item.solutions,item.render),
                                         (other.id,other.options,other.solutions,other.render))
                        self.assertTrue(accepts(other,item.solutions[0]))
                        self.assertTrue(all(not accepts(other,invalid) for invalid in ("x.__class__","1/0","9"*97)))
                        for choice in item.options:
                            self.assertEqual(accepts(other,choice),choice==item.solutions[0])
                        self.assertTrue(other.prompt and "{" not in other.prompt and len(other.hints)==2)

    def test_coverage_and_cards(self):
        engine=Engine(load_map().curriculum)
        self.assertEqual(set(engine.skills),FAMILIES.keys() | set(engine.coverage) | set(puzzles.SKILLS))
        self.assertEqual(len(FAMILIES),64)
        self.assertEqual(len(TEACHING),64)
        for skill in CARDS:
            for language in LANGS:
                card=LOCAL_CARDS[skill][language]
                self.assertIn(card.strategy,engine.skills[skill].strategies)
                self.assertTrue(card.application and card.example.explanation and card.alternative)
                q=generate(skill,2,-910,language)
                self.assertEqual(card.example.answer,q.solutions[0])
                self.assertEqual(set(q.public()["translations"]),set(LANGS))
                self.assertNotIn("solutions",q.public())

    async def test_academy(self):
        with TemporaryDirectory(dir=ROOT/".tmp") as tmp:
            directory=Path(tmp)
            sessions=Sessions(directory/"test.db",Engine(load_map().curriculum))
            manager=Manager(directory)
            for index,skill in enumerate(ACADEMY):
                fields=dict(skill=skill,seed=5,level=2,language="de")
                started=await service.run(sessions,manager,service.Command(action="start",**fields))
                self.assertIn("de",started["data"]["prompts"])
                self.assertNotIn("example",started)
                if index==0:
                    await service.run(sessions,manager,service.Command(action="coach",**fields))
                _,data,solution=puzzles.generate(skill,2,5)
                graded=await service.run(sessions,manager,service.Command(action="check",entries=solution,**fields))
                self.assertTrue(graded["correct"])
                self.assertEqual(graded["independent"],index!=0)
            with sessions.connection() as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM academy_tasks WHERE ok=1").fetchone()[0],6)
