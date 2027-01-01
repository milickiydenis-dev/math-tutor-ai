"""Registration metadata and the entry point to the first adaptive assessment."""
import json
from typing import Literal

from pydantic import Field

from .diagnostics.sessions import Command
from .knowledge.graph import Schema

Language = Literal["ru","en","de"]
Interest = Literal["math","analysis","strategy","spatial","school"]


class Registration(Schema):
    nickname: str = Field(default="",max_length=40)
    age: int | None = Field(default=None,ge=5,le=19)
    school_year: int | None = Field(default=None,ge=1,le=13)
    ui: Language = "ru"
    learn: Language = "ru"
    explain: Language = "ru"
    minutes: Literal[10,15,20,25] = 15
    assessment_minutes: Literal[10,15,20,25] = 15
    interests: list[Interest] = Field(default_factory=list,max_length=5)


def read(db):
    row=db.execute("SELECT value FROM metadata WHERE key='onboarding'").fetchone()
    return json.loads(row[0]) if row else None


def start(sessions, registration, *, connection=None):
    return sessions.run(Command(action="start",level=2,minutes=registration.assessment_minutes,generated=True),
                        registration=registration.model_dump(),connection=connection)


def is_new(db):
    return not db.execute("""SELECT EXISTS(SELECT 1 FROM diagnostic_sessions)
        OR EXISTS(SELECT 1 FROM lessons) OR EXISTS(SELECT 1 FROM practice_evidence)
        OR EXISTS(SELECT 1 FROM academy_tasks) OR EXISTS(SELECT 1 FROM homework_assignments)
        OR EXISTS(SELECT 1 FROM metadata WHERE key='onboarding')""").fetchone()[0]


def state(sessions):
    sessions.run()
    with sessions.connection() as db:
        data=read(db)
        new=is_new(db)
        initial_id=data.get("diagnostic") if data else None
        row=db.execute("SELECT status FROM diagnostic_sessions WHERE id=?",(initial_id,)).fetchone()
        count=db.execute("SELECT COUNT(*) FROM diagnostic_evidence WHERE session_id=?",(initial_id,)).fetchone()[0]
        pending=db.execute("""SELECT COUNT(*) FROM homework_assignments h
            WHERE (SELECT COUNT(*) FROM homework_marks m WHERE m.assignment=h.id)
            < json_array_length(h.snapshot,'$.tasks')""").fetchone()[0]
    return dict(new=new,nickname=data["registration"]["nickname"] if data else "",
                initial_status=row[0] if row else None,initial_count=count,provisional=bool(row and row[0]=="complete"),
                pending_homework=pending)


def suspend_clock(sessions):
    # Timed assessments keep their deadline across an application restart.
    with sessions.connection() as db:
        db.execute("""UPDATE diagnostic_sessions SET status='paused',elapsed=elapsed+MAX(0,?-started),started=NULL
                      WHERE status='active' AND id NOT IN (
                        SELECT session_id FROM assessment_timing WHERE budget IS NOT NULL)""",(sessions.clock(),))
    sessions.run()
