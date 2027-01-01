from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Annotated

from pydantic import Field, TypeAdapter

from ..knowledge.graph import (
    Curriculum, Identifier, Mastery, Observation, Schema, SkillRecord, Text,
)


class Question(Schema):
    id: Identifier
    skill: Identifier
    difficulty: Annotated[int, Field(ge=1, le=3)]
    prompt: Text
    options: Annotated[list[Text], Field(min_length=3, max_length=3)]
    key: Annotated[int, Field(ge=0, le=2)]
    hint: Text


class Engine:
    def __init__(self, graph: Curriculum):
        self.curriculum = graph
        source = Path(__file__).with_name("questions.ru.json")
        questions = TypeAdapter(list[Question]).validate_json(source.read_bytes())
        self.bank = {q.id: q for q in questions}
        self.skills = {c.id: c for c in graph.competencies}
        tracks = {d.id: d.track for d in graph.domains}
        self.track = {c.id: tracks[c.domain] for c in graph.competencies}
        counts = Counter(q.skill for q in questions)
        if (len(self.bank) != len(questions) or len({q.prompt for q in questions}) != len(questions)
                or not counts or min(counts.values()) < 2 or counts.keys() - self.skills.keys()
                or any(len(set(q.options)) != 3 for q in questions)
                or {self.track[s] for s in counts} != set(tracks.values())):
            raise ValueError("Invalid diagnostic bank")
        self.coverage = list(counts)

    def choose(self, history, session_id: int, level: int, pool=None, reserved=()):
        # Never reuse an answered item, including across sessions.
        used = {r["question_id"] for r in history}
        used.update(reserved)
        available = [q for q in (self.bank.values() if pool is None else pool) if q.id not in used]
        if not available:
            return None
        current = [r for r in history if r["session_id"] == session_id]
        visited = Counter(self.track[r["skill"]] for r in current)
        seen = Counter(r["skill"] for r in history)
        if current:
            last = current[-1]["skill"]
            observations = [r for r in history if r["skill"] == last][-3:]
            misses = sum(not r["correct"] and not r["hints_used"] for r in observations)
            successes = sum(r["correct"] and not r["hints_used"] for r in observations)
            level = current[-1]["difficulty"]
            if misses >= 2:
                for prereq in self.skills[last].prerequisites:
                    prior = [r for r in history if r["skill"] == prereq][-3:]
                    if sum(r["correct"] and not r["hints_used"] for r in prior) < 2:
                        candidate = min((q for q in available if q.skill == prereq),
                                        key=lambda q: abs(q.difficulty-max(1,level-1)), default=None)
                        if candidate:
                            return candidate
                level = max(1, level - 1)
            elif successes >= 2:
                level = min(3, level + 1)
            else:
                confirmation = min((q for q in available if q.skill == last),
                                   key=lambda q: abs(q.difficulty-level), default=None)
                if confirmation:
                    return confirmation
        # Prefer fresh skills and less visited tracks at the requested level.
        return min(available, key=lambda q: (
            abs(q.difficulty - level), q.skill == (current[-1]["skill"] if current else None),
            seen[q.skill] >= 2,
            visited[self.track[q.skill]], seen[q.skill],
        ))


def profile(history) -> dict[str, SkillRecord]:
    grouped = defaultdict(list)
    for row in history:
        grouped[row["skill"]].append(Observation(
            task_id=row["question_id"], observed_at=datetime.fromisoformat(row["answered_at"]),
            correct=bool(row["correct"]), independent=not row["hints_used"],
            hints_used=row["hints_used"], strategies=[],
        ))
    records = {}
    for skill, attempts in grouped.items():
        independent = sum(a.correct and a.independent for a in attempts[-3:])
        misses = sum(not a.correct and a.independent for a in attempts[-3:])
        estimate, state = "insufficient", Mastery.UNKNOWN
        if independent >= 2:
            estimate, state = "strength", Mastery.PRACTICING
        elif misses >= 2:
            estimate, state = "possible_gap", Mastery.LEARNING
        records[skill] = SkillRecord(
            state=state, observations=attempts, estimate=estimate, evidence_count=len(attempts),
            uncertainty="moderate" if len(attempts) >= 3 and (independent == 3 or misses == 3)
            else "high",
        )
    return records

