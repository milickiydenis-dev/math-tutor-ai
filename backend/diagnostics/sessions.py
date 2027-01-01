import sqlite3
import json
from contextlib import closing, contextmanager, nullcontext
from datetime import datetime, timezone
from pathlib import Path
from time import time
from typing import Literal

from pydantic import Field

from ..locales import curated_text
from ..knowledge.graph import Identifier, Schema
from ..exercises import store
from ..pedagogy import lessons
from ..exercises.validation import accepts, expression
from .engine import Engine, Question, profile
from . import responses


class Command(Schema):
    generated: bool = False
    answer: str = Field(default="", max_length=96)
    step: str = Field(default="", max_length=96)
    action: Literal["start", "pause", "resume", "finish", "hint", "answer", "time_remaining"]
    session_id: int | None = None
    question_id: Identifier | None = None
    level: int = Field(default=2, ge=1, le=3)
    limit: int = Field(default=6, ge=1, le=12)
    minutes: Literal[10,15,20,25] | None = None
    choice: int | None = Field(default=None, ge=0, le=2)
    confidence: Literal["unsure", "maybe", "sure"] | None = None


class Conflict(Exception):
    pass


class Sessions:
    def __init__(self, path: Path, engine: Engine, *, clock=time):
        self.path = path
        self.engine = engine
        self.clock = clock
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS diagnostic_sessions (
                    id INTEGER PRIMARY KEY, status TEXT NOT NULL, question_id TEXT,
                    start_level INTEGER NOT NULL, question_limit INTEGER NOT NULL,
                    hints_used INTEGER NOT NULL DEFAULT 0, started REAL, elapsed REAL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS diagnostic_evidence (
                    id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL REFERENCES diagnostic_sessions(id),
                    skill TEXT NOT NULL, question_id TEXT UNIQUE NOT NULL, difficulty INTEGER NOT NULL,
                    correct INTEGER NOT NULL, attempts INTEGER NOT NULL, hints_used INTEGER NOT NULL,
                    response_ms INTEGER NOT NULL, confidence TEXT, answered_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS assessment_timing (
                    session_id INTEGER PRIMARY KEY REFERENCES diagnostic_sessions(id),
                    budget INTEGER, elapsed REAL NOT NULL DEFAULT 0, active_since REAL,
                    completed REAL, reason TEXT
                );
                CREATE TABLE IF NOT EXISTS assessment_steps (
                    evidence_id INTEGER PRIMARY KEY REFERENCES diagnostic_evidence(id),
                    strategy TEXT NOT NULL
                );
            """)
            responses.initialize(db)
            store.initialize(db, engine)
            lessons.initialize(db)
            from .. import homework
            homework.initialize(db)
            from ..providers import session
            session.initialize(db)
            # The old onboarding stored a duration but never passed it to diagnostics.
            # Carry forward recorded working time and keep the pending item for explicit resume.
            db.execute("""
                INSERT OR IGNORE INTO assessment_timing(session_id,budget,elapsed)
                SELECT s.id,60*COALESCE(json_extract(m.value,'$.registration.assessment_minutes'),
                    json_extract(m.value,'$.registration.minutes'),15),
                    s.elapsed+COALESCE((SELECT SUM(e.response_ms)/1000.0 FROM diagnostic_evidence e
                        WHERE e.session_id=s.id),0)
                FROM metadata m JOIN diagnostic_sessions s ON s.id=json_extract(m.value,'$.diagnostic')
                WHERE m.key='onboarding' AND s.status<>'complete'
                AND NOT EXISTS(SELECT 1 FROM assessment_timing t WHERE t.session_id=s.id)
            """)
            db.execute("""UPDATE diagnostic_sessions SET status='paused',started=NULL
                WHERE status='active' AND id IN (
                    SELECT session_id FROM assessment_timing WHERE budget IS NOT NULL AND active_since IS NULL)""")

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            yield db

    @staticmethod
    def history(db):
        return db.execute("SELECT * FROM diagnostic_evidence ORDER BY id").fetchall()

    def records(self):
        with self.connection() as db:
            return profile(self.history(db))

    @staticmethod
    def latest(db):
        return db.execute("SELECT * FROM diagnostic_sessions ORDER BY id DESC LIMIT 1").fetchone()

    @staticmethod
    def timing(db, session_id):
        return db.execute("SELECT * FROM assessment_timing WHERE session_id=?",(session_id,)).fetchone()

    @staticmethod
    def elapsed(timing, ts):
        return timing["elapsed"] + (max(0,ts-timing["active_since"]) if timing["active_since"] is not None else 0)

    def finish(self, db, s, ts, reason):
        timing = self.timing(db,s["id"])
        spent = self.elapsed(timing,ts) if timing else 0
        if timing and timing["budget"] is not None:
            spent = min(spent,timing["budget"])
        db.execute("""INSERT INTO assessment_timing(session_id,elapsed,completed,reason) VALUES(?,?,?,?)
            ON CONFLICT(session_id) DO UPDATE SET elapsed=excluded.elapsed, active_since=NULL,
                completed=excluded.completed, reason=excluded.reason""",(s["id"],spent,ts,reason))
        db.execute("""UPDATE diagnostic_sessions SET status='complete',question_id=NULL,started=NULL
            WHERE id=?""",(s["id"],))
        today = lessons.programme.today()
        lessons.programme.current(db,self.engine,lessons.evidence(db,today),today)

    def expire(self, db, s, ts):
        if s and s["status"]!="complete":
            timing = self.timing(db,s["id"])
            if timing and timing["budget"] is not None and self.elapsed(timing,ts)>=timing["budget"]:
                self.finish(db,s,ts,"time")
                return True
        return False

    def view(self, db):
        s = self.latest(db)
        history = self.history(db)
        result = dict(remaining=len(self.engine.bank.keys() - {r["question_id"] for r in history} - store.reserved(db)),
                      coverage=len(self.engine.coverage), generated_count=len(store.FAMILIES),
                      total=len(self.engine.skills), status="idle")
        if not s:
            return result
        done = sum(r["session_id"] == s["id"] for r in history)
        result.update(status=s["status"], session_id=s["id"], done=done,
                      limit=s["question_limit"], question_id=s["question_id"])
        timing = self.timing(db,s["id"])
        if timing:
            budget = timing["budget"]
            spent = self.elapsed(timing,self.clock())
            result.update(budget=budget,elapsed=min(spent,budget) if budget is not None else spent,
                          reason=timing["reason"])
        if s["status"] == "active":
            timed = bool(timing and timing["budget"])
            result["assisted"] = bool(s["hints_used"])
            hints = 0 if timed else s["hints_used"]
            q = self.engine.bank.get(s["question_id"])
            if q:
                result["question"] = dict(prompt=q.prompt, options=q.options,
                                          translations=curated_text(q,hints),
                                          hint=q.hint if hints else None)
            else:
                result["question"] = store.load(db,s["question_id"]).public(hints)
                if timed:
                    result["question"]["more"] = False
        return result

    def run(self, cmd: Command | None = None, *, registration=None, connection=None):
        with (self.connection() if connection is None else nullcontext(connection)) as db:
            if connection is None:
                db.execute("BEGIN IMMEDIATE")
            ts = self.clock()
            s = self.latest(db)
            expired = self.expire(db,s,ts)
            if cmd is None:
                return self.view(db)
            if expired or (s and s["status"]=="complete" and cmd.session_id==s["id"]
                           and cmd.action in ("answer","hint","pause","resume","finish")
                           and self.timing(db,s["id"])):
                return self.view(db)
            now = datetime.fromtimestamp(ts,timezone.utc)
            if cmd.action == "start":
                if s and s["status"] != "complete":
                    raise Conflict()
                if registration is not None and (s or db.execute("""SELECT
                    EXISTS(SELECT 1 FROM metadata WHERE key='onboarding')
                    OR EXISTS(SELECT 1 FROM lessons) OR EXISTS(SELECT 1 FROM practice_evidence)
                    OR EXISTS(SELECT 1 FROM academy_tasks) OR EXISTS(SELECT 1 FROM homework_assignments)
                    """).fetchone()[0]):
                    raise Conflict()
                history = self.history(db)
                first = (store.select_diagnostic(db,self.engine,history,-1,cmd.level,
                                                 breadth=bool(cmd.minutes))
                         if cmd.generated else self.engine.choose(history, -1, cmd.level,reserved=store.reserved(db)))
                if not first:
                    raise Conflict()
                limit = cmd.limit if cmd.generated else min(cmd.limit,self.view(db)["remaining"])
                cursor = db.execute("""INSERT INTO diagnostic_sessions
                    (status, question_id, start_level, question_limit, started)
                    VALUES ('active',?,?,?,?)""",
                    (first.id, cmd.level, limit, ts))
                if cmd.generated:
                    db.execute("INSERT INTO generated_sessions VALUES(?)",(cursor.lastrowid,))
                if cmd.minutes:
                    db.execute("INSERT INTO assessment_timing(session_id,budget,active_since) VALUES(?,?,?)",
                               (cursor.lastrowid,cmd.minutes*60,self.clock()))
                if registration is not None:
                    prefs=lessons.preferences(db)
                    prefs.update({key:registration[key] for key in ("ui","learn","explain","minutes")})
                    if not prefs.get("tracks"):
                        prefs["tracks"]=registration["interests"]
                    db.executemany("INSERT OR REPLACE INTO metadata VALUES (?,?)",[
                        ("onboarding",json.dumps(dict(registration=registration,diagnostic=cursor.lastrowid))),
                        ("parent_preferences",json.dumps(prefs)),
                    ])
                return self.view(db)
            if cmd.action=="finish":
                if not s or s["id"]!=cmd.session_id or s["status"] not in ("active","paused"):
                    raise Conflict()
                self.finish(db,s,ts,"finished")
                return self.view(db)
            if cmd.action=="time_remaining":
                if not s or s["id"]!=cmd.session_id or s["status"] not in ("active","paused"):
                    raise Conflict()
                previous = self.timing(db,s["id"])
                if not previous or previous["budget"] is None:
                    db.execute("""INSERT INTO assessment_timing(session_id,budget,active_since) VALUES(?,?,?)
                        ON CONFLICT(session_id) DO UPDATE SET budget=excluded.budget,active_since=excluded.active_since""",
                        (s["id"],(cmd.minutes or 15)*60,ts if s["status"]=="active" else None))
                    db.execute("UPDATE diagnostic_sessions SET elapsed=0,started=? WHERE id=?",
                               (ts if s["status"]=="active" else None,s["id"]))
                return self.view(db)
            if (not s or s["id"] != cmd.session_id or s["question_id"] != cmd.question_id
                    or s["status"] != ("paused" if cmd.action == "resume" else "active")):
                raise Conflict()
            if cmd.action == "resume":
                db.execute("UPDATE diagnostic_sessions SET status='active', started=? WHERE id=?",
                           (ts, s["id"]))
                db.execute("UPDATE assessment_timing SET active_since=? WHERE session_id=?",(ts,s["id"]))
            elif cmd.action == "pause":
                db.execute("""UPDATE diagnostic_sessions SET status='paused', started=NULL,
                           elapsed=elapsed+? WHERE id=?""", (max(0, ts-s["started"]), s["id"]))
                timing = self.timing(db,s["id"])
                if timing:
                    db.execute("UPDATE assessment_timing SET elapsed=?,active_since=NULL WHERE session_id=?",
                               (self.elapsed(timing,ts),s["id"]))
            elif cmd.action == "hint":
                count = 1 if s["question_id"] in self.engine.bank else min(2,s["hints_used"]+1)
                db.execute("UPDATE diagnostic_sessions SET hints_used=? WHERE id=?", (count,s["id"]))
            else:
                q = self.engine.bank.get(s["question_id"])
                if q:
                    if cmd.choice is None:
                        raise Conflict()
                    correct = cmd.choice == q.key
                else:
                    q = store.load(db,s["question_id"])
                    if not cmd.answer.strip() or (q.options and cmd.answer not in q.options):
                        raise Conflict()
                    correct = accepts(q,cmd.answer,cmd.step)
                elapsed = s["elapsed"] + max(0, ts-s["started"])
                row = db.execute("""INSERT INTO diagnostic_evidence
                    (session_id, skill, question_id, difficulty, correct, attempts, hints_used,
                     response_ms, confidence, answered_at) VALUES (?,?,?,?,?,1,?,?,?,?)""",
                    (s["id"], q.skill, q.id, q.difficulty, correct, s["hints_used"],
                     round(elapsed * 1000), cmd.confidence, now.isoformat()))
                responses.record(db,row.lastrowid,q,cmd,isinstance(q,Question))
                if not isinstance(q,Question) and cmd.step.strip() and q.intermediate:
                    try:
                        verified = expression(cmd.step)==expression(q.intermediate)
                    except (ValueError,ArithmeticError):
                        verified = False
                    if verified:
                        db.execute("INSERT INTO assessment_steps VALUES(?,?)",(row.lastrowid,q.strategy))
                history = self.history(db)
                done = sum(r["session_id"] == s["id"] for r in history)
                nxt = None
                timing = self.timing(db,s["id"])
                if self.expire(db,s,self.clock()):
                    return self.view(db)
                timed = bool(timing and timing["budget"])
                if timed or done < s["question_limit"]:
                    if db.execute("SELECT id FROM generated_sessions WHERE id=?",(s["id"],)).fetchone():
                        initial=db.execute("SELECT json_extract(value,'$.diagnostic') FROM metadata WHERE key='onboarding'").fetchone()
                        nxt = store.select_diagnostic(db,self.engine,history,s["id"],s["start_level"],
                                                      breadth=timed or bool(initial and initial[0]==s["id"]))
                    else:
                        nxt = self.engine.choose(history,s["id"],s["start_level"],reserved=store.reserved(db))
                issued = self.clock()
                if not self.expire(db,s,issued):
                    if nxt:
                        db.execute("""UPDATE diagnostic_sessions SET question_id=?,started=?,
                            elapsed=0,hints_used=0 WHERE id=?""",(nxt.id,issued,s["id"]))
                    else:
                        self.finish(db,s,issued,"exhausted" if timed else "limit")
            return self.view(db)

