"""MT-09B. Independently solve the displayed tasks and check all localized variants."""
from fractions import Fraction as F
import math
import re
import unittest

from backend.exercises.generate import generate
from backend.exercises.extension import LANGS,ROWS,VERSION,EXAMPLE_SEED
from backend.exercises.validation import accepts
from backend.pedagogy.content import LOCAL_CARDS,TEACHING
from backend.pedagogy.visuals import teaching_action
from backend.knowledge.graph import load_map


def relation(x,y):
    return "<" if x<y else ">" if x>y else "="


def solve(q):
    k=q.skill
    s=q.prompt
    nums=[int(t) for t in re.findall(r"\d+",s)]
    if k=="round":
        a,b=nums
        return str((a+b//2)//b*b)
    if k=="remainder":return str(nums[0]%nums[1])
    if k=="longdiv":
        a,b=nums
        assert a%b==0 and "0" in str(a//b)[1:-1]
        return str(a//b)
    if k=="left":
        a,b,c=nums
        return str(a+c-b)
    if k=="equiv":return str(F(*nums))
    if k in ("common","fracmul","fracdiv"):
        x,y=F(*nums[:2]),F(*nums[2:])
        return relation(x,y) if k=="common" else str(x*y if k=="fracmul" else x/y)
    if k in ("decimal","decmul"):
        x,y=map(F,re.findall(r"\d+\.\d+",s))
        if k=="decimal":return relation(x,y)
        cents=(x*y if "×" in s else x/y)*100
        assert cents.denominator==1
        return f"{int(cents)//100}.{int(cents)%100:02d}"
    if k=="signedmul":
        x,y=map(int,re.findall(r"-?\d+",s))
        return str(F(x,y) if "÷" in s else x*y)
    if k=="rate":
        zero,start,t,end,minutes=nums
        return str(F(end-start,t-zero)*minutes)
    if k=="hundred":return str(100-F(nums[2]*100,sum(nums)))
    if k=="base":return str(F(nums[1]*100,nums[0]))
    if k=="equation":
        a,b,c=map(int,re.findall(r"-?\d+",s.replace("− ","-")))
        matches=[x for x in range(-100,101) if a*(x+b)==c]
        assert len(matches)==1
        return str(matches[0])
    if k=="perimeter":return f"{sum(nums)*2} cm"
    if k=="volume":return f"{math.prod(nums[:3])} cm³"
    if k=="steps":
        a,b,c=nums
        return f"{100*a-b*c} cm"
    if k=="counter":
        options=list(map(int,q.options))
        assert all(x>1 and x%2 for x in options)
        out=[x for x in options if any(x%i==0 for i in range(2,x))]
    elif k=="invariant":
        a,b=nums
        reachable={b}
        for _ in range(a):
            reachable.update({x+d for x in reachable for d in (-2,2) if 0<=x+d<=a})
        out=[x for x in map(int,q.options) if x not in reachable]
    else:raise AssertionError(k)
    assert len(out)==1
    return str(out[0])


def canonical(s):
    return s.replace(",",".").replace("см","cm")


class Expansion(unittest.TestCase):
    def test_seed_matrix(self):
        for k in ROWS:
            for level in (1,2,3):
                for seed in range(20):
                    q=generate(k,level,seed,"en")
                    self.assertEqual(q.solutions,[solve(q)],(k,level,seed))
                    self.assertEqual(generate(k,level,seed,"en"),q)
                    self.assertEqual(q.version,VERSION)
                    for lang in LANGS:
                        v=generate(k,level,seed,lang)
                        self.assertEqual((q.id,q.options,q.render),(v.id,v.options,v.render))
                        self.assertEqual(q.solutions[0],canonical(v.solutions[0]))
                        self.assertEqual(list(map(canonical,q.steps)),list(map(canonical,v.steps)))
                        self.assertTrue(accepts(v,v.solutions[0]))
                        self.assertFalse(accepts(v,"999999999"))
                        self.assertNotIn("{",v.prompt)
                        self.assertEqual(len(set(v.hints)),2)
                        for option in v.options:
                            self.assertEqual(accepts(v,option),option==q.solutions[0])

    def test_teaching_and_protection(self):
        graph={s.id:s for s in load_map().curriculum.competencies}
        for k in ROWS:
            self.assertIn(k,TEACHING)
            for lang in LANGS:
                card=LOCAL_CARDS[k][lang]
                item=generate(k,2,EXAMPLE_SEED,lang)
                self.assertEqual(card.example.answer,item.solutions[0])
                self.assertIn(item.prompt,card.example.problem)
                self.assertIn(card.strategy,graph[k].strategies)
                self.assertEqual(len(set(ROWS[k][lang])),7)
                public=item.public()
                self.assertEqual(set(public["translations"]),set(LANGS))
                self.assertFalse({"solutions","steps","visual","mistakes"} & public.keys())
                self.assertFalse(public["hints"])
                if card.visual:
                    self.assertEqual(teaching_action(card)["visual"],item.render["visual"])
                    self.assertEqual(card.visual.result(),item.solutions[0].split()[0])

    def test_bounds_and_units(self):
        for args in [("round",0,1),("rate",4,1),("left",True,1),("left",1,2**64),
                     ("prime",1,1),("common",2,3,"fr")]:
            with self.assertRaises(ValueError):generate(*args)
        for k in ROWS:
            q=generate(k,2,1)
            for raw in ("","9"*97,"1/0","2**30","x.__class__","<script>","1+1"):
                self.assertFalse(accepts(q,raw))
        v=generate("volume",1,3)
        n=v.solutions[0].split()[0]
        self.assertTrue(accepts(v,n+"cm3"))
        self.assertFalse(accepts(v,n+" cm²"))
        self.assertFalse(accepts(generate("equiv",1,3),"2/4"))
        d=generate("decmul",3,4)
        self.assertFalse(accepts(d,d.solutions[0]+"0"))
