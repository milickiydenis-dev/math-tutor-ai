"""Local profiles and portable, versioned learner backups."""
from datetime import date, datetime, timedelta, timezone
import json
import secrets
from typing import Literal

from pydantic import Field
from .diagnostics.sessions import Sessions
from .academy.puzzles import SKILLS as ACADEMY_SKILLS
from .exercises.contract import Exercise
from .exercises.generate import FAMILIES, generate
from .exercises.validation import verify
from .knowledge.graph import Schema
from .pedagogy import lessons, planner
from .storage import initialize

Lang = Literal["ru", "en", "de"]
Track = Literal["math", "analysis", "strategy", "spatial", "school"]
TABLES = (
    "exercise_items", "diagnostic_sessions", "generated_sessions", "diagnostic_evidence",
    "practice_evidence", "practice_mistakes", "lessons", "lesson_events", "lesson_reservations",
    "tutor_turns", "tutor_metrics", "academy_tasks", "review_schedule",
    "homework_assignments","homework_marks",
    "assessment_timing","assessment_steps",
    "tutor_sessions","tutor_session_log",
    "assessment_responses",
)
HOMEWORK_TABLES = {"homework_assignments","homework_marks"}
ASSESSMENT_TABLES = {"assessment_timing","assessment_steps"}
TUTOR_SESSION_TABLES = {"tutor_sessions","tutor_session_log"}
ASSESSMENT_REVIEW_TABLES = {"assessment_responses"}


class Preferences(Schema):
    ui: Lang = "ru"
    learn: Lang = "ru"
    explain: Lang = "ru"
    minutes: Literal[10, 15, 20, 25] = 15
    tracks: list[Track] = Field(default_factory=list, max_length=5)
    skills: list[str] = Field(default_factory=list, max_length=79)


class ProfileCommand(Schema):
    action: Literal["create", "switch", "settings", "edit", "assessment"]
    profile: str = Field(default="", max_length=48)
    name: str = Field(default="", max_length=40)
    preferences: Preferences | None = None
    age: int | None = Field(default=None,ge=5,le=19)
    school_year: int | None = Field(default=None,ge=1,le=13)


class Backup(Schema):
    version: Literal[1,2,3,4]
    preferences: Preferences | None
    tables: dict[str, list[list[str | int | float | None]]]
    onboarding: dict | None = None


class Profiles:
    def __init__(self, directory, engine):
        self.directory = directory
        self.engine = engine
        self.catalog = directory / "learners.json"
        if self.catalog.exists():
            saved = json.loads(self.catalog.read_bytes())
            self.names = saved["profiles"]
            self.active = saved["active"]
        else:
            self.names = {"default": ""}
            self.active = "default"
        self.sessions = self.open(self.active)
        self.epoch = secrets.token_hex(16)

    def open(self, identifier):
        folder = self.directory if identifier == "default" else self.directory / "learners" / identifier
        folder.mkdir(parents=True, exist_ok=True)
        initialize(folder)
        return Sessions(folder / "tutor.sqlite3", self.engine)

    def change(self, command):
        if command.action=="assessment":
            from .diagnostics.sessions import Command
            with self.sessions.connection() as db:
                db.execute("BEGIN IMMEDIATE")
                state = self.sessions.run(connection=db)
                if state["status"] in ("paused","active"):
                    self.sessions.run(Command(action="finish",session_id=state["session_id"]),connection=db)
            return
        if command.action == "settings":
            if command.preferences is None:
                raise ValueError()
            with self.sessions.connection() as db:
                self.save_preferences(db, command.preferences)
            return
        names = self.names.copy()
        identifier = command.profile
        if command.action in ("create","edit"):
            name = command.name.strip()
            if not name or command.action=="create" and len(names)>=30:
                raise ValueError()
            if command.action=="create":
                identifier = secrets.token_hex(16)
            elif identifier not in names:
                raise ValueError()
            names[identifier] = name
        if identifier not in names:
            raise ValueError()
        sessions = self.open(identifier)
        if command.action in ("create","edit"):
            with sessions.connection() as db:
                if command.action=="create":
                    self.save_preferences(db, Preferences())
                from .onboarding import read
                identity = dict(nickname=name,age=command.age,school_year=command.school_year)
                registration = read(db)
                if registration:
                    registration["registration"].update(identity)
                    db.execute("INSERT OR REPLACE INTO metadata VALUES('onboarding',?)",(json.dumps(registration),))
                db.execute("INSERT OR REPLACE INTO metadata VALUES('learner_identity',?)",(json.dumps(identity),))
        if command.action=="edit":
            sessions,identifier = self.sessions,self.active
        temporary = self.catalog.with_suffix(".tmp")
        temporary.write_text(json.dumps({"profiles": names, "active": identifier}, ensure_ascii=False), "utf8")
        temporary.replace(self.catalog)
        self.sessions, self.names, self.active = sessions, names, identifier
        self.epoch = secrets.token_hex(16)

    def roster(self, identifier=None):
        from .onboarding import read
        identifier = identifier or self.active
        if identifier not in self.names:
            raise KeyError(identifier)
        sessions = self.sessions if identifier==self.active else self.open(identifier)
        with sessions.connection() as db:
            saved = (read(db) or {}).get("registration",{})
            identity = db.execute("SELECT value FROM metadata WHERE key='learner_identity'").fetchone()
            info = saved or (json.loads(identity[0]) if identity else {})
        return dict(active=self.active,profiles=self.names,selected=identifier,
                    name=info.get("nickname") or self.names[identifier],
                    age=info.get("age"),school_year=info.get("school_year"))

    def save_preferences(self, db, preferences):
        if not set(preferences.skills) <= self.engine.skills.keys():
            raise ValueError()
        db.execute("INSERT OR REPLACE INTO metadata VALUES ('parent_preferences',?)",
                   (preferences.model_dump_json(),))

    def export(self):
        with self.sessions.connection() as db:
            db.execute("BEGIN")
            preferences = planner.preferences(db) or None
            from .onboarding import read
            return dict(version=4, preferences=preferences, onboarding=read(db), tables={
                table: [list(row) for row in db.execute(f"SELECT * FROM {table}")]
                for table in TABLES
            })

    def restore(self, backup):
        expected = set(TABLES)
        if backup.version<4:
            expected -= ASSESSMENT_REVIEW_TABLES
        if backup.version<3:
            expected -= TUTOR_SESSION_TABLES
        if backup.version<2:
            expected -= ASSESSMENT_TABLES
        if set(backup.tables) not in (expected,expected-HOMEWORK_TABLES):
            raise ValueError()
        with self.sessions.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            for table in reversed(TABLES):
                db.execute(f"DELETE FROM {table}")
            for table in TABLES:
                columns = list(db.execute(f"PRAGMA table_info({table})"))
                rows=backup.tables.get(table,[])
                for row in rows:
                    if len(row) != len(columns):
                        raise ValueError()
                    for value, column in zip(row, columns):
                        kind = column["type"]
                        if value is None:
                            if column["notnull"] or column["pk"]:
                                raise ValueError()
                            continue
                        if ((kind == "TEXT" and type(value) is not str)
                                or (kind == "INTEGER" and type(value) is not int)
                                or (kind == "REAL" and type(value) not in (int, float))):
                            raise ValueError()
                        if column["name"] == "skill" and value not in self.engine.skills:
                            raise ValueError()
                        if column["name"] in ("ok", "correct", "guided") and value not in (0, 1):
                            raise ValueError()
                placeholders = ",".join("?" for _ in columns)
                db.executemany(f"INSERT INTO {table} VALUES ({placeholders})", rows)
            if db.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError()
            for row in db.execute("SELECT status,workspace FROM tutor_sessions"):
                if (row["status"] not in ("offered","active","paused","complete")
                        or row["workspace"] not in ("home","diagnostics","learning","practice","academy","lab","homework","progress")):
                    raise ValueError("Invalid tutor session")
            for row in db.execute("SELECT language,mode,question,reply FROM tutor_session_log"):
                if (row["language"] not in ("ru","en","de") or row["mode"] not in
                        ("deterministic","local","local_grounded","fallback")
                        or len(row["question"] or "")>360 or len(row["reply"])>2400):
                    raise ValueError("Invalid tutor turn")
            for row in db.execute("SELECT id,content FROM exercise_items"):
                item = Exercise.model_validate_json(row["content"])
                if item.id != row["id"] or item.skill not in FAMILIES:
                    raise ValueError()
                verify(item)
                expected = generate(item.skill,item.difficulty,item.seed,item.language)
                if (item.id,item.version,item.prompt,item.options,item.solutions,item.steps,item.render) != (
                        expected.id,expected.version,expected.prompt,expected.options,expected.solutions,
                        expected.steps,expected.render):
                    raise ValueError()
            known = self.engine.bank.keys() | {r[0] for r in db.execute("SELECT id FROM exercise_items")}
            for row in db.execute("SELECT status,question_id,start_level FROM diagnostic_sessions"):
                if (row["status"] not in ("active","paused","complete") or row["start_level"] not in (1,2,3)
                        or row["status"] != "complete" and row["question_id"] not in known):
                    raise ValueError()
            for row in db.execute("SELECT question_id FROM diagnostic_evidence"):
                if row[0] not in known:
                    raise ValueError()
            for row in db.execute("""SELECT t.*,s.status FROM assessment_timing t
                    JOIN diagnostic_sessions s ON s.id=t.session_id"""):
                if (row["budget"] not in (None,600,900,1200,1500) or not 0<=row["elapsed"]<=1e9
                        or row["budget"] and row["elapsed"]>row["budget"]
                        or (row["status"]=="active")!=(row["active_since"] is not None)
                        or (row["status"]=="complete")!=(row["completed"] is not None)
                        or row["reason"] not in (None,"time","finished","limit","exhausted")):
                    raise ValueError("Invalid assessment clock")
            for row in db.execute("""SELECT a.strategy,i.content FROM assessment_steps a
                    JOIN diagnostic_evidence e ON e.id=a.evidence_id
                    LEFT JOIN exercise_items i ON i.id=e.question_id"""):
                if not row["content"]:
                    raise ValueError("Invalid assessment step")
                item = Exercise.model_validate_json(row["content"])
                if not item.intermediate or row["strategy"]!=item.strategy:
                    raise ValueError("Invalid assessment strategy")
            from .diagnostics.responses import bounded
            from .exercises import store
            for row in db.execute("""SELECT r.*,e.question_id FROM assessment_responses r
                    JOIN diagnostic_evidence e ON e.id=r.evidence_id"""):
                item = self.engine.bank.get(row["question_id"]) or store.load(db,row["question_id"])
                if (row["choice_index"] is not None and
                        (row["answer"] is not None or not 0<=row["choice_index"]<len(item.options)) or
                        any(value is not None and bounded(value)!=value for value in (row["answer"],row["step"]))):
                    raise ValueError("Invalid assessment response")
            for row in db.execute("SELECT id,data FROM lessons"):
                state = json.loads(row["data"])
                if (state["lesson"] != row["id"] or state["status"] not in ("active","paused","complete")
                        or not 0 <= state["index"] <= len(state["plan"])
                        or any(step["skill"] not in self.engine.skills for step in state["plan"])):
                    raise ValueError()
                if state["task"] is not None and state["task"] not in known:
                    raise ValueError()
                if not all(type(state["summary"][key]) is int and state["summary"][key]>=0
                           for key in ("attempted","independent","assisted","skipped")):
                    raise ValueError()
            db.execute("DELETE FROM metadata WHERE key='parent_preferences'")
            if backup.preferences:
                self.save_preferences(db, backup.preferences)
            db.execute("DELETE FROM metadata WHERE key='onboarding'")
            if backup.onboarding:
                from .onboarding import Registration
                initial=backup.onboarding["diagnostic"]
                registration=Registration.model_validate(backup.onboarding["registration"])
                if type(initial) is not int or not db.execute("SELECT 1 FROM diagnostic_sessions WHERE id=?",(initial,)).fetchone():
                    raise ValueError("Invalid initial assessment")
                db.execute("INSERT INTO metadata VALUES ('onboarding',?)",
                    (json.dumps(dict(diagnostic=initial,registration=registration.model_dump())),))
            from .homework import validate_restore
            validate_restore(db)
            db.execute("DELETE FROM metadata WHERE key='learning_programme'")
            lessons.run(self.sessions, connection=db)
        self.epoch = secrets.token_hex(16)


def dashboard(profiles):
    sessions = profiles.sessions
    today = datetime.now(timezone.utc).date()
    def counts(rows):
        return dict(attempts=len(rows),
                    independent=sum(bool(r["ok"] and not r["hints"] and not r["guided"]) for r in rows),
                    assisted=sum(bool(r["ok"] and (r["hints"] or r["guided"])) for r in rows))
    with sessions.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        metrics = planner.evidence(db, today)
        history = {}
        for row in planner.observations(db):
            history.setdefault(row["skill"], []).append(row)
        weekly = [r for rows in history.values() for r in rows
                  if today - timedelta(days=6) <= date.fromisoformat(r["stamp"][:10]) <= today]
        lesson_history = []
        completed_week = 0
        for row in db.execute("SELECT created,completed,data FROM lessons ORDER BY id DESC"):
            state = json.loads(row["data"])
            if row["completed"] and date.fromisoformat(row["completed"][:10]) >= today - timedelta(days=6):
                completed_week += 1
            if len(lesson_history) < 30:
                lesson_history.append(dict(created=row["created"], completed=row["completed"],
                                           summary=state["summary"], status=state["status"]))
        prefs = Preferences.model_validate(planner.preferences(db)).model_dump()
        recommendations = lessons.recommend(db, sessions.engine, metrics, prefs["minutes"], False)
    return dict(profiles=profiles.names, active=profiles.active, preferences=prefs,
                tracks=[t.model_dump() for t in sessions.engine.curriculum.tracks],
                weekly=dict(**counts(weekly), lessons=completed_week), lessons=lesson_history,
                recommendation=recommendations,
                competencies=[dict(id=k, labels=s.labels.model_dump(), track=sessions.engine.track[k],
                    available=k in FAMILIES or k in ACADEMY_SKILLS or k in sessions.engine.coverage,
                    metrics=metrics.get(k), history=[dict(day=r["stamp"][:10], **counts([r])) for r in history.get(k, [])])
                    for k,s in sessions.engine.skills.items()])
