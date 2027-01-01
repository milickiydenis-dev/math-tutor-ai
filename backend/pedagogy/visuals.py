"""Numerical visual protocol. No markup, source code or expression fields."""
from fractions import Fraction
from typing import Annotated, Literal

from pydantic import Field, model_validator

from ..knowledge.graph import Schema, Identifier

Small = Annotated[int, Field(ge=-100000,le=100000)]
# Parameter bounds and supported learning objectives are part of protocol v2.
LIMITS = {
    "number_line": ([-10000,10000],[-10000,10000]),
    "fraction": ([0,35],[1,35],[0,35],[1,35]),
    "array": ([1,10000],[1,100]),
    "place": ([0,9999],[0,9999]),
    "balance": ([1,30],[-30,30],[-1000,1000]),
    "geometry": ([1,30],[1,30],[0,1]),
    "coordinate": ([-5,5],[-10,10],[-8,8]),
    "pattern": ([-50,50],[-30,30]),
    "rotation": ([-30,30],[-30,30],[-1,1]),
    "paths": ([1,8],[1,6]),
}
OBJECTIVES = {
    "number_line": ("signedsum","add","subtract","left"),
    "fraction": ("fracsum","equiv","common"),
    "array": ("multiply","divide","cases"),
    "place": ("decsum",),
    "balance": ("linear","equation"),
    "geometry": ("area","perimeter"),
    "coordinate": ("variable",),
    "pattern": ("pattern",),
    "rotation": ("turn",),
    "paths": ("optimize",),
}
DEFAULTS = {
    "number_line":[-4,7], "fraction":[2,3,1,6], "array":[4,6], "place":[175,68],
    "balance":[3,2,14], "geometry":[8,5,0], "coordinate":[2,1,3], "pattern":[3,4],
    "rotation":[3,2,1], "paths":[5,3],
}


class VisualSpec(Schema):
    version: Literal[1,2]
    kind: Literal["number_line","fraction","array","place","balance","geometry",
                  "coordinate","pattern","rotation","paths","ordering"]
    values: list[Small] = Field(min_length=2,max_length=12)
    objective: Identifier
    interaction: Literal["step","inspect","explore"]

    @model_validator(mode="after")
    def check(self):
        v,k = self.values,self.kind
        if self.version==1:
            if (k not in ("number_line","array","ordering","rotation","paths")
                    or self.interaction=="explore" or max(map(abs,v))>1000
                    or len(v)!={"paths":4,"ordering":3}.get(k,2)):
                raise ValueError("Invalid legacy spec")
            if k in ("array","paths") and min(v)<=0:
                raise ValueError("Positive values required")
            if k=="ordering" and not v[0]>v[1]>v[2]:
                raise ValueError("Invalid order")
            return self
        if self.objective not in OBJECTIVES.get(k,()):
            raise ValueError("Unsupported objective")
        bounds = LIMITS[k]
        if k=="paths" and len(v) in (4,6,9,12):
            bounds = [[1,160]]*len(v)
        if len(v)!=len(bounds) or any(not lo<=n<=hi for n,(lo,hi) in zip(v,bounds)):
            raise ValueError("Parameter out of bounds")
        if k=="fraction" and (v[0]>v[1] or v[2]>v[3]):
            raise ValueError("Improper part")
        if k=="rotation" and not v[2]:
            raise ValueError("Invalid direction")
        if self.objective=="divide" and v[0]%v[1]:
            raise ValueError("Inexact grouping")
        return self

    def result(self):
        v,k = self.values,self.kind
        a,b = v[:2]
        if k=="rotation":
            return str((b,-a) if len(v)==2 or v[2]==1 else (-b,a))
        if k=="paths":
            if len(v)==2:
                return str(a+b)
            width = 2 if len(v)==4 else len(v)//3
            return str(min(sum(v[i:i+width]) for i in range(0,len(v),width)))
        if k=="ordering":
            return "A > C"
        if k=="fraction":
            if self.objective=="common":
                x,y=a*v[3],b*v[2]
                return "<" if x<y else ">" if x>y else "="
            if self.objective=="equiv":return str(Fraction(a,b))
            return str(Fraction(a,b)+Fraction(v[2],v[3]))
        if k=="balance":
            return str(Fraction(v[2]-b,a))
        if k=="pattern":
            return str(a+3*b)
        if k=="place":
            return f"{(a+b)//100},{(a+b)%100:02d}"
        if k=="geometry":
            if self.objective=="perimeter":
                if v[2]:
                    from sympy import sqrt
                    return str(a+b+sqrt(a*a+b*b))
                return str(2*(a+b))
            return str(Fraction(a*b,1+v[2]))
        if k=="coordinate":
            return str(a*v[2]+b)
        if k=="array":
            return str(a//b if self.objective=="divide" else a*b)
        return str(a+b)


class TutorAction(Schema):
    version: Literal[1,2] = 1
    skill: Identifier
    action: Literal["explain_concept","ask_guiding_question","present_worked_example",
                    "request_visualization","highlight_mistake","generate_related_practice",
                    "change_teaching_strategy","retrieve_evidence","verified_solution",
                    "progressive_hint","next_activity","show","change","highlight","next","manipulate",
                    "predict","reset","switch"]
    visual: VisualSpec | None = None
    index: Annotated[int,Field(ge=0,le=11)] | None = None
    value: Small | None = None

    @model_validator(mode="after")
    def check(self):
        v = self.visual
        op = self.action
        if op=="request_visualization" and v and "version" not in self.model_fields_set:
            self.version = v.version
        controls = ("show","change","highlight","next","manipulate","predict","reset","switch")
        if op in controls and self.version!=2:
            raise ValueError("Requires v2")
        if (op in (*controls,"request_visualization")) != bool(v):
            raise ValueError("Unexpected visual payload")
        if v and (v.objective!=self.skill or v.version!=self.version):
            raise ValueError("Mismatched visual")
        if (op in ("change","highlight")) != (self.index is not None) or (op=="change")!=(self.value is not None):
            raise ValueError("Unexpected arguments")
        if self.index is not None and self.index>=len(v.values):
            raise ValueError("Invalid target")
        if op=="change":
            if v.interaction!="explore":
                raise ValueError("Fixed example")
            values = v.values.copy()
            values[self.index] = self.value
            VisualSpec.model_validate({**v.model_dump(),"values":values})
        return self


def show(spec):
    return TutorAction(version=2,skill=spec.objective,action="show",visual=spec).model_dump(exclude_none=True)


def laboratory():
    return [show(VisualSpec(version=2,kind=k,objective=OBJECTIVES[k][0],values=v,interaction="explore"))
            for k,v in DEFAULTS.items()]


def example(skill, values):
    kind = next(k for k,skills in OBJECTIVES.items() if skill in skills)
    return VisualSpec(version=2,kind=kind,objective=skill,values=values,interaction="step")


def teaching_action(template):
    v = template.visual
    if v is None:return None
    if v.version==2:
        return show(v)
    if template.skill not in ("add","subtract","cases","turn","optimize","pattern"):
        return None
    values = {"turn":[*v.values,1],"pattern":[5,3]}.get(template.skill,v.values)
    spec = example(template.skill,values)
    if spec.result()!=template.example.answer:
        raise ValueError("Inconsistent teaching visual")
    return show(spec)

