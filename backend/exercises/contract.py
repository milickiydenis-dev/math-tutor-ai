from typing import Literal
from pydantic import Field
from ..knowledge.graph import Schema, Identifier, Text


class Exercise(Schema):
    id: Identifier
    version: Text
    seed: int
    skill: Identifier
    difficulty: int = Field(ge=1, le=3)
    language: Literal["ru", "de", "en"]
    prompt: Text
    answer_type: Literal["integer", "decimal", "fraction", "ratio", "unit", "choice"]
    options: list[str] = []
    solutions: list[Text] = Field(min_length=1)
    steps: list[Text] = Field(min_length=1)
    intermediate: str | None = None
    hints: list[Text] = Field(min_length=2)
    mistakes: dict[str, str]
    strategy: Identifier
    render: dict

    def public(self, hints=0, *, support=False):
        from ..pedagogy.visuals import VisualSpec, show
        visual = self.render.get("visual")
        from ..locales import generated_text
        return dict(id=self.id, skill=self.skill, level=self.difficulty, language=self.language,
                    translations=generated_text(self,hints),
                    prompt=self.prompt, options=self.options, answer_type=self.answer_type,
                    hints=self.hints[:hints], more=hints < len(self.hints),
                    intermediate=self.intermediate is not None,
                    render={k:v for k,v in self.render.items() if k!="visual"},
                    **({"visual":show(VisualSpec.model_validate(visual))} if support and visual else {}))

