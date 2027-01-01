from pathlib import Path
from typing import Annotated, Literal
from .visuals import VisualSpec, TutorAction

from pydantic import Field, model_validator

from ..knowledge.graph import Schema, Identifier, Text
from ..exercises.validation import expression
from ..exercises.generate import FAMILIES, generate
from ..exercises import extension, completion

ROOT = Path(__file__).parent


class Example(Schema):
    problem: Text
    answer: Text
    explanation: Text


class Template(Schema):
    skill: Identifier
    concept: Text
    misconception: Text
    strategy: Identifier
    question: Text
    hints: list[Text] = Field(min_length=2)
    example: Example
    alternative: Text
    visual: VisualSpec

    @model_validator(mode="after")
    def verify(self):
        e = self.example
        v = self.visual
        if self.skill != v.objective or v.result()!=e.answer or self.skill not in FAMILIES:
            raise ValueError("Invalid template")
        if v.kind=="ordering":
            valid = e.problem == "A > B > C"
        elif v.kind=="rotation":
            valid = e.problem == f"{tuple(v.values)} ↻ 90°"
        else:
            valid = min(expression(term) for term in e.problem.split(";")) == expression(e.answer)
        if not valid:
            raise ValueError("Inconsistent example")
        return self


class Library(Schema):
    version: Literal[1,2]
    templates: list[Template]


class ReviewRules(Schema):
    version: Literal[1]
    intervals: list[Annotated[int,Field(ge=1,le=365)]] = Field(min_length=1)
    retention_days: int = Field(ge=1,le=365)


LIBRARY = Library.model_validate_json((ROOT/"teaching.ru.v1.json").read_bytes())
VISUAL_LIBRARY = Library.model_validate_json((ROOT/"visual-teaching.ru.v2.json").read_bytes())
TEACHING = {t.skill:t for t in LIBRARY.templates+VISUAL_LIBRARY.templates}


class GeneratedCard(Schema):
    skill: Identifier
    concept: Text
    misconception: Text
    strategy: Identifier
    question: Text
    hints: list[Text] = Field(min_length=2)
    example: Example
    alternative: Text
    visual: VisualSpec | None
    application: Text | None = None
    figure: dict | None = None


def worked(skill,lang):
    row=extension.ROWS.get(skill) or completion.CARDS[skill]
    _,first,second,concept,mistake,alternative,question,*applications=row[lang]
    seed=extension.EXAMPLE_SEED if skill in extension.ROWS else completion.EXAMPLE_SEED
    item=generate(skill,2,seed,lang)
    problem=item.prompt+("  "+" · ".join(item.options) if item.options else "")
    explanation=" → ".join(item.steps)
    if skill in ("equiv","common"):
        from math import gcd,lcm
        a,b,c,d=item.render["visual"]["values"]
        if skill=="equiv":
            label={"ru":"НОД","en":"GCD","de":"ggT"}[lang]
            calculation=f"{label}({a}, {b}) = {gcd(a,b)}"
        else:
            label={"ru":"НОК","en":"LCM","de":"kgV"}[lang]
            calculation=f"{label}({b}, {d}) = {lcm(b,d)}"
        explanation=calculation+" → "+explanation
    return GeneratedCard(skill=skill,strategy=item.strategy,concept=concept,misconception=mistake,
        question=question,hints=[first,second],alternative=alternative,visual=item.render.get("visual"),
        application=applications[0] if applications else None,figure=item.render.get("figure"),
        example=Example(problem=problem,answer=item.solutions[0],explanation=explanation))


LOCAL_CARDS={skill:{lang:worked(skill,lang) for lang in extension.LANGS}
             for skill in dict.fromkeys([*extension.ROWS,*completion.CARDS])}
TEACHING.update({skill:cards["ru"] for skill,cards in LOCAL_CARDS.items()})
RULES = ReviewRules.model_validate_json((ROOT/"review.v1.json").read_bytes())

