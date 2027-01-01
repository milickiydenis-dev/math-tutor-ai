import json
from enum import StrEnum
from graphlib import CycleError, TopologicalSorter
from pathlib import Path
from typing import Annotated, Literal, Protocol, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, model_validator

SOURCE = Path(__file__).with_name("curriculum.v2.json")
SCHOOL = SOURCE.with_name("school.v1.json")
Version = Annotated[str, Field(pattern=r"^\d+\.\d+\.\d+$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Identifier = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]*$")]
Grade = Annotated[int, Field(ge=1, le=11)]
Items = Annotated[list[Text], Field(min_length=1)]


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Labels(Schema):
    en: Text
    ru: Text
    de: Text


class Topic(Schema):
    id: Identifier
    labels: Labels


class Domain(Topic):
    track: Identifier


class Competency(Topic):
    domain: Identifier
    objective: Labels
    strategies: Annotated[list[Identifier], Field(min_length=2)]
    interaction: Literal["chess", "visual"] | None = None
    difficulty: Annotated[int, Field(ge=1, le=5)]
    prerequisites: list[Identifier]
    mastery_criteria: Text
    misconceptions: Items
    teaching_approach: Text
    exercise_types: Items


class SchoolMapping(Schema):
    schema_version: Literal[1]
    version: Version
    grades: dict[Identifier, Annotated[list[Grade], Field(min_length=2, max_length=2)]]

    @model_validator(mode="after")
    def check_ranges(self) -> Self:
        if any(low > high for low, high in self.grades.values()):
            raise ValueError("Reversed grade range")
        return self


class Curriculum(Schema):
    schema_version: Literal[2]
    version: Version
    tracks: Annotated[list[Topic], Field(min_length=1)]
    strategies: Annotated[list[Topic], Field(min_length=1)]
    domains: Annotated[list[Domain], Field(min_length=1)]
    competencies: Annotated[list[Competency], Field(min_length=1)]

    @model_validator(mode="after")
    def validate_graph(self) -> Self:
        domains = {d.id for d in self.domains}
        tracks = {t.id for t in self.tracks}
        strategies = {s.id for s in self.strategies}
        if len(tracks) != len(self.tracks) or len(strategies) != len(self.strategies):
            raise ValueError("Duplicate ID in catalog")
        if {d.track for d in self.domains} != tracks:
            raise ValueError("Unknown or empty track")
        if {c.domain for c in self.competencies} != domains:
            raise ValueError("Unknown or empty domain")
        graph = {c.id: c.prerequisites for c in self.competencies}
        if len(domains | graph.keys()) != len(self.domains) + len(self.competencies):
            raise ValueError("Duplicate ID")
        for c in self.competencies:
            if len(set(c.strategies)) != len(c.strategies) or set(c.strategies) - strategies:
                raise ValueError(f"{c.id}: invalid strategies")
            if len(set(c.prerequisites)) != len(c.prerequisites):
                raise ValueError(f"{c.id}: duplicate prerequisite")
            if missing := set(c.prerequisites) - graph.keys():
                raise ValueError(f"{c.id}: missing prerequisites {missing}")
        try:
            TopologicalSorter(graph).prepare()
        except CycleError as error:
            raise ValueError(f"Cycle: {error.args[1]}") from error
        return self


class Mastery(StrEnum):
    UNKNOWN = "unknown"
    LEARNING = "learning"
    PRACTICING = "practicing"
    MASTERED = "mastered"
    REVIEW_REQUIRED = "review_required"


class Observation(Schema):
    task_id: Identifier
    observed_at: AwareDatetime
    correct: bool
    independent: bool
    hints_used: Annotated[int, Field(ge=0)]
    strategies: list[Identifier]
    # A delayed or unfamiliar attempt provides evidence, including when incorrect.
    retention_interval_days: Annotated[int, Field(gt=0)] | None = None
    unfamiliar_context: bool | None = None


class SkillRecord(Schema):
    estimate: Literal["insufficient", "strength", "possible_gap"] = "insufficient"
    evidence_count: int = Field(default=0, ge=0)
    uncertainty: Literal["high", "moderate"] = "high"
    state: Mastery = Mastery.UNKNOWN
    observations: list[Observation] = Field(default_factory=list)

    @model_validator(mode="after")
    def require_evidence(self) -> Self:
        if self.state != Mastery.UNKNOWN and not self.observations:
            raise ValueError("Mastery requires observations")
        return self


class KnowledgeMap(Schema):
    progression: dict[Identifier, dict] = Field(default_factory=dict)
    generated: list[Identifier] = Field(default_factory=list)
    practice: dict[Identifier, dict[str, int | str]] = Field(default_factory=dict)
    coverage: list[Identifier] = Field(default_factory=list)
    curriculum: Curriculum
    school: SchoolMapping | None = None
    profile: dict[Identifier, SkillRecord] = Field(default_factory=dict)

    @model_validator(mode="after")
    def check_references(self) -> Self:
        skills = {c.id for c in self.curriculum.competencies}
        if self.school and self.school.grades.keys() - skills:
            raise ValueError("Unknown mapped competency")
        if self.profile.keys() - skills:
            raise ValueError("Unknown profile competency")
        strategies = {s.id for s in self.curriculum.strategies}
        for record in self.profile.values():
            for attempt in record.observations:
                if set(attempt.strategies) - strategies:
                    raise ValueError("Unknown observed strategy")
        return self


class ChessEngine(Protocol):
    def legal_moves(self, position_fen: str) -> list[str]: ...


class VisualExercise(Protocol):
    def scene(self, task_id: str) -> dict[str, object]: ...
    def apply_action(self, scene: dict[str, object], action: dict[str, object]) -> dict[str, object]: ...


def load_map() -> KnowledgeMap:
    data = json.loads(SOURCE.read_bytes())
    english = json.loads(SOURCE.with_name("english.json").read_bytes())
    for group,entries in english.items():
        for item in data[group]:
            text = entries[item["id"]]
            if group=="competencies":
                text, item["objective"]["en"] = text
            item["labels"]["en"] = text
    curriculum = Curriculum.model_validate(data)
    school = SchoolMapping.model_validate_json(SCHOOL.read_bytes()) if SCHOOL.exists() else None
    return KnowledgeMap(curriculum=curriculum, school=school)

