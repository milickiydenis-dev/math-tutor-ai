"""Versioned paper assignments stored in the active learner's database."""
from datetime import datetime, timezone
import json
import re
import secrets
from typing import Literal

from pydantic import Field

from .academy import puzzles, service
from .exercises import store
from .exercises.contract import Exercise
from .exercises.validation import accepts
from .knowledge.graph import Schema
from .pedagogy.planner import evidence, preferences

BOARDS = puzzles.BOARDS
SKILLS = tuple(dict.fromkeys((*store.FAMILIES,*BOARDS)))
Language = Literal["ru","en","de"]


class AssignmentOptions(Schema):
    mode: Literal["auto","manual"] = "auto"
    length: int = Field(default=6,ge=2,le=24)
    skills: list[str] = Field(default_factory=list,max_length=24)
    level: Literal[0,1,2,3] = 0
    language: Language = "ru"
    monochrome: bool = True
    include_name: bool = False


class BoardTask(Schema):
    version: Literal[1] = 1
    id: str
    skill: Literal["knight","rook","backward","method"]
    difficulty: Literal[1,2,3]
    seed: int
    prompt: str
    board: dict
    paths: list[list[int]]


class Snapshot(Schema):
    version: Literal[1] = 1
    parameters: AssignmentOptions
    name: str = Field(default="",max_length=40)
    tasks: list[Exercise|BoardTask] = Field(min_length=2,max_length=24)
    guidance: list[str] = Field(default_factory=list,max_length=24)


class Mark(Schema):
    number: int = Field(ge=1,le=24)
    answer: str = Field(max_length=180)
    assistance: Literal["unknown","reported","none"] = "unknown"


class Grade(Schema):
    marks: list[Mark] = Field(min_length=1,max_length=24)


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS homework_assignments(
            id TEXT PRIMARY KEY, created TEXT NOT NULL, snapshot TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS homework_marks(
            assignment TEXT NOT NULL REFERENCES homework_assignments(id), number INTEGER NOT NULL,
            answer TEXT NOT NULL, correct INTEGER NOT NULL CHECK(correct IN (0,1)),
            assistance TEXT NOT NULL CHECK(assistance IN ('unknown','reported','none')),
            stamp TEXT NOT NULL, PRIMARY KEY(assignment,number));
    """)


def stamp():
    return datetime.now(timezone.utc).isoformat()


def coordinate(size, cell):
    return chr(97+cell%size)+str(size-cell//size)


def printable_board(skill, level, seed, language):
    task, board, paths = puzzles.generate(skill,level,seed)
    return BoardTask(id=task,skill=skill,difficulty=level,seed=seed,
        prompt=service.TEXT[language][skill][1],board=board,paths=paths)


def create(sessions, options, name=""):
    if set(options.skills)-set(SKILLS) or options.mode=="manual" and not options.skills:
        raise ValueError("Invalid skill selection")
    with sessions.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        metrics=evidence(db,datetime.now(timezone.utc).date())
        priorities=preferences(db)
        def rank(skill):
            state=metrics.get(skill,{})
            return (not state.get("overdue"),not state.get("weak"),
                    skill not in priorities.get("skills",[]),
                    sessions.engine.track[skill] not in priorities.get("tracks",[]),
                    state.get("ready",False),state.get("count",0))
        if options.mode=="manual":
            pool=list(dict.fromkeys(options.skills))
        else:
            pool=sorted(SKILLS,key=rank)[:min(5,options.length)]
        tasks=[]
        known=set()
        for row in db.execute("SELECT snapshot FROM homework_assignments"):
            known.update(task["id"] for task in json.loads(row[0])["tasks"])
        for index in range(options.length):
            order=pool[index%len(pool):]+pool[:index%len(pool)]
            for skill in order:
                level=options.level or metrics.get(skill,{}).get("level",1)
                task=None
                if skill in BOARDS:
                    for _ in range(24):
                        candidate=printable_board(skill,level,secrets.randbelow(2**31),options.language)
                        if candidate.id not in known:
                            task=candidate
                            break
                else:
                    task=store.fresh(db,skill,level,options.language,"homework")
                if task:
                    known.add(task.id)
                    tasks.append(task)
                    break
            else:
                raise ValueError("Selected families are exhausted")
        from .pedagogy.content import LOCAL_CARDS
        explanations=[]
        for task in tasks:
            if isinstance(task,BoardTask):
                explanations.append("")
            else:
                card=LOCAL_CARDS.get(task.skill,{}).get(options.language)
                explanations.append(card.concept if card else " ".join(task.hints))
        snapshot=Snapshot(parameters=options,name=name if options.include_name else "",
                          tasks=tasks,guidance=explanations)
        identifier=secrets.token_hex(16)
        db.execute("INSERT INTO homework_assignments VALUES(?,?,?)",(identifier,stamp(),snapshot.model_dump_json()))
    return identifier


def load(db, identifier):
    row=db.execute("SELECT snapshot FROM homework_assignments WHERE id=?",(identifier,)).fetchone()
    if not row:
        raise KeyError(identifier)
    return Snapshot.model_validate_json(row[0])


def history(sessions):
    with sessions.connection() as db:
        rows=db.execute("""SELECT a.*,COUNT(m.number) marked FROM homework_assignments a
            LEFT JOIN homework_marks m ON m.assignment=a.id GROUP BY a.id ORDER BY a.created DESC""")
        return [dict(id=row["id"],created=row["created"],marked=row["marked"],
                     length=len(data["tasks"]),language=data["parameters"]["language"],
                     skills=list(dict.fromkeys(task["skill"] for task in data["tasks"])))
                for row in rows if (data:=json.loads(row["snapshot"]))]


def detail(sessions, identifier):
    with sessions.connection() as db:
        snapshot=load(db,identifier)
        marks={r["number"]:dict(r) for r in db.execute(
            "SELECT number,answer,correct,assistance FROM homework_marks WHERE assignment=?",(identifier,))}
    return [dict(number=i,prompt=task.prompt,options=task.options if isinstance(task,Exercise) else [],
                 board=isinstance(task,BoardTask),mark=marks.get(i)) for i,task in enumerate(snapshot.tasks,1)]


def grade_board(task, answer):
    size=task.board["n"]
    groups=answer.lower().split(";")
    entries=[]
    for group in groups:
        coords=re.split(r"[\s,→-]+",group.strip())
        if not coords or any(not re.fullmatch(r"[a-h][1-8]",c) for c in coords):
            return False
        path=[(size-int(c[1]))*size+ord(c[0])-97 for c in coords if ord(c[0])-97<size and int(c[1])<=size]
        if len(path)!=len(coords):
            return False
        if path and path[0]==task.board["start"]:
            path=path[1:]
        entries.append(path)
    return puzzles.accepts(task.skill,task.board,task.paths,entries)


def mark(sessions, identifier, grades):
    with sessions.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        snapshot=load(db,identifier)
        numbers={entry.number for entry in grades.marks}
        if len(numbers)!=len(grades.marks) or max(numbers)>len(snapshot.tasks):
            raise ValueError("Invalid item number")
        for entry in grades.marks:
            task=snapshot.tasks[entry.number-1]
            answer=entry.answer.strip()
            correct=grade_board(task,answer) if isinstance(task,BoardTask) else accepts(task,answer)
            db.execute("""INSERT INTO homework_marks VALUES(?,?,?,?,?,?)
                ON CONFLICT(assignment,number) DO UPDATE SET answer=excluded.answer,correct=excluded.correct,
                assistance=excluded.assistance,stamp=excluded.stamp""",
                (identifier,entry.number,answer,int(correct),entry.assistance,stamp()))


def validate_restore(db):
    for row in db.execute("SELECT id,snapshot FROM homework_assignments"):
        snapshot=Snapshot.model_validate_json(row["snapshot"])
        if (not re.fullmatch(r"[0-9a-f]{32}",row["id"]) or len(snapshot.tasks)!=snapshot.parameters.length
                or snapshot.guidance and len(snapshot.guidance)!=len(snapshot.tasks)):
            raise ValueError("Invalid homework snapshot")
        for task in snapshot.tasks:
            if isinstance(task,BoardTask):
                if task!=printable_board(task.skill,task.difficulty,task.seed,snapshot.parameters.language):
                    raise ValueError("Invalid board snapshot")
            elif task!=store.generate(task.skill,task.difficulty,task.seed,task.language):
                raise ValueError("Invalid exercise snapshot")
        for entry in db.execute("SELECT * FROM homework_marks WHERE assignment=?",(row["id"],)):
            if not 1<=entry["number"]<=len(snapshot.tasks):
                raise ValueError("Invalid homework mark")
            task=snapshot.tasks[entry["number"]-1]
            correct=grade_board(task,entry["answer"]) if isinstance(task,BoardTask) else accepts(task,entry["answer"])
            if correct!=bool(entry["correct"]):
                raise ValueError("Invalid homework grade")
