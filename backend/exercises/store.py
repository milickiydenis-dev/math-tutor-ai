from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal

from pydantic import Field

from ..knowledge.graph import Identifier, Schema
from .contract import Exercise
from .generate import FAMILIES, REGISTRY, generate
from .validation import accepts
from .extension import EXAMPLE_SEED,ROWS
from . import completion


class PracticeCommand(Schema):
    action: Literal["start","answer","hint"]
    skill: Identifier | None = None
    track: Identifier | None = None
    level: int = Field(default=0, ge=0, le=3)
    language: Literal["ru","de","en"] = "ru"
    exercise_id: Identifier | None = None
    answer: str = Field(default="", max_length=96)
    step: str = Field(default="", max_length=96)


@dataclass
class Candidate:
    skill: str
    difficulty: int
    id: str = "pending"


def initialize(db, engine):
    if (set(FAMILIES) - engine.skills.keys() or len(FAMILIES) != len(REGISTRY["families"])
            or any(len(f[lang]) != 3 for f in FAMILIES.values() for lang in ("ru","de"))):
        raise ValueError("Invalid exercise mapping")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS exercise_items (
            id TEXT PRIMARY KEY, source TEXT NOT NULL, content TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS generated_sessions (
            id INTEGER PRIMARY KEY REFERENCES diagnostic_sessions(id)
        );
        CREATE TABLE IF NOT EXISTS practice_evidence (
            id INTEGER PRIMARY KEY, exercise_id TEXT UNIQUE NOT NULL REFERENCES exercise_items(id),
            skill TEXT NOT NULL, level INTEGER NOT NULL, hints INTEGER DEFAULT 0,
            correct INTEGER, answered_at TEXT
        );
    """)


def load(db, question_id):
    row = db.execute("SELECT content FROM exercise_items WHERE id=?", (question_id,)).fetchone()
    return Exercise.model_validate_json(row[0]) if row else None


def fresh(db, skill, level, language, source):
    start = db.execute("SELECT count(*) FROM exercise_items").fetchone()[0]
    reserved_id=(generate(skill,2,EXAMPLE_SEED).id if skill in ROWS else
                 generate(skill,2,completion.EXAMPLE_SEED).id if skill in completion.CARDS else None)
    for seed in range(start, start+64):
        q = generate(skill,level,seed,language)
        if q.id==reserved_id:continue
        if skill in completion.ACADEMY and db.execute("SELECT 1 FROM academy_tasks WHERE task=?",(q.id,)).fetchone():
            continue
        if db.execute("INSERT OR IGNORE INTO exercise_items VALUES(?,?,?)",
                      (q.id,source,q.model_dump_json())).rowcount:
            return q
    return None


def reserved(db):
    return {r[0] for r in db.execute("SELECT task FROM lesson_reservations")}


def select_diagnostic(db, engine, history, sid, level, *, breadth=False):
    pool = [Candidate(skill, difficulty) for skill in FAMILIES for difficulty in (1,2,3)]
    current = [r for r in history if r["session_id"] == sid]
    if breadth:
        visited={engine.track[r["skill"]] for r in current}
        unvisited=[candidate for candidate in pool if engine.track[candidate.skill] not in visited]
        if unvisited and len(current)<len(set(engine.track.values())):
            pool=unvisited
        elif len(current)==len(set(engine.track.values())):
            # Confirm a sampled skill rather than introducing a sixth unrelated topic.
            sampled={r["skill"] for r in current if not r["hints_used"]}
            pool=[candidate for candidate in pool if candidate.skill in sampled] or pool
    if current:
        # Prerequisites without generators may be probed using the curated bank.
        last = current[-1]["skill"]
        prior = [r for r in history if r["skill"] == last][-3:]
        if sum(not r["correct"] and not r["hints_used"] for r in prior) >= 2:
            for dep in engine.skills[last].prerequisites:
                if dep not in FAMILIES:
                    pool.extend(q for q in engine.bank.values() if q.skill == dep)
        if last not in FAMILIES:
            pool.extend(q for q in engine.bank.values() if q.skill == last)
    while pool:
        selected = engine.choose(history,sid,level,pool,reserved(db))
        if not isinstance(selected,Candidate):
            if selected:
                return selected
            break
        item = fresh(db,selected.skill,selected.difficulty,"ru","diagnostic")
        if item:
            return item
        pool.remove(selected)
    return engine.choose(history,sid,level,reserved=reserved(db))


def summary(db):
    rows = db.execute("""SELECT skill, count(*) AS total,
        sum(correct AND hints=0) AS independent, sum(correct AND hints>0) AS assisted
        FROM practice_evidence WHERE correct IS NOT NULL GROUP BY skill""")
    return {r["skill"]: dict(r) for r in rows}


def practice(db, engine, cmd):
    if cmd.action == "start":
        skills = [s for s in FAMILIES if engine.track[s] == cmd.track and
                  (cmd.skill is None or s == cmd.skill)]
        totals = summary(db)
        skills.sort(key=lambda s: totals.get(s,{}).get("total",0))
        for skill in skills:
            recent = db.execute("""SELECT level,correct,hints FROM practice_evidence
                WHERE skill=? AND correct IS NOT NULL ORDER BY id DESC LIMIT 2""",(skill,)).fetchall()
            level = recent[0]["level"] if recent else 1
            if len(recent)==2 and recent[1]["level"] == level:
                if all(r["correct"] and not r["hints"] for r in recent):
                    level = min(3,level+1)
                elif all(not r["correct"] for r in recent):
                    level = max(1,level-1)
            q = fresh(db,skill,cmd.level or level,cmd.language,"training")
            if q:
                db.execute("INSERT INTO practice_evidence(exercise_id,skill,level) VALUES(?,?,?)",
                           (q.id,skill,q.difficulty))
                return q.public()
        return None

    row = db.execute("""SELECT * FROM practice_evidence
        WHERE exercise_id=? AND correct IS NULL""",(cmd.exercise_id,)).fetchone()
    if row is None:
        return None
    q = load(db,cmd.exercise_id)
    if cmd.action == "hint":
        count = min(len(q.hints),row["hints"]+1)
        db.execute("UPDATE practice_evidence SET hints=? WHERE exercise_id=?",(count,q.id))
        return q.public(count,support=True)
    if not cmd.answer.strip() or (q.options and cmd.answer not in q.options):
        return None
    correct = accepts(q,cmd.answer,cmd.step)
    db.execute("""UPDATE practice_evidence SET correct=?, answered_at=?
                  WHERE exercise_id=?""",(correct,datetime.now(timezone.utc).isoformat(),q.id))
    mistake = None if correct else q.mistakes.get(cmd.answer.strip(),q.mistakes["*"])
    if mistake:
        db.execute("INSERT INTO practice_mistakes VALUES(?,?)",(q.id,mistake))
    return dict(**q.public(row["hints"],support=True),correct=correct,assisted=bool(row["hints"]),
                steps=q.steps,solutions=q.solutions,mistake=mistake)

