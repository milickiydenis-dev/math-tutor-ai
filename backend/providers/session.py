"""Profile-local tutor sessions. Only server-owned educational tools execute."""
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from typing import Literal

from pydantic import Field

from . import assessment, assessment_review, guided, tutor
from .. import onboarding
from ..diagnostics import report
from ..diagnostics.sessions import Command as DiagnosticCommand, Conflict
from ..exercises import store
from ..knowledge.graph import Identifier, Schema
from ..pedagogy import lessons, planner, programme

COPY = json.loads(Path(__file__).with_name("session.json").read_bytes())
Page = Literal["home","diagnostics","learning","practice","academy","lab","homework","progress"]


class Activity(Schema):
    lesson: int = Field(default=0,ge=0)
    revision: int = Field(default=0,ge=0)
    training: Identifier | None = None
    skill: Identifier | None = None
    seed: int | None = Field(default=None,ge=0,le=2147483647)
    level: Literal[1,2,3] | None = None
    model: Identifier | None = None
    assignment: str | None = Field(default=None,pattern=r"^[a-f0-9]{32}$")
    task_number: int | None = Field(default=None,ge=1,le=24)
    review: int | None = Field(default=None,ge=1)


class Event(Schema):
    event: Literal["activate","ready","visit","observe","question","pause","finish","enroll"]
    page: Page = "home"
    session: int = Field(default=0,ge=0)
    language: Literal["ru","en","de"]
    learning: Literal["ru","en","de"]
    activity: Activity = Field(default_factory=Activity)
    text: str = Field(default="",max_length=360)
    intent: Literal["progressive_hint","request_visualization","change_teaching_strategy"] | None = None
    registration: onboarding.Registration | None = None
    silent: bool = False


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS tutor_sessions (
            id INTEGER PRIMARY KEY, created TEXT NOT NULL, ended TEXT,
            status TEXT NOT NULL, workspace TEXT NOT NULL, last_event TEXT, objective TEXT
        );
        CREATE TABLE IF NOT EXISTS tutor_session_log (
            id INTEGER PRIMARY KEY, session INTEGER NOT NULL REFERENCES tutor_sessions(id),
            kind TEXT NOT NULL, language TEXT NOT NULL, mode TEXT NOT NULL,
            question TEXT, reply TEXT NOT NULL
        );
    """)


def stamp():
    return datetime.now(timezone.utc).isoformat()


def latest(db):
    return db.execute("SELECT * FROM tutor_sessions ORDER BY id DESC LIMIT 1").fetchone()


def transcript(db, sid):
    return [dict(row) for row in reversed(db.execute("""SELECT id,kind,language,mode,question,reply
        FROM tutor_session_log WHERE session=? ORDER BY id DESC LIMIT 18""",(sid,)).fetchall())]


def label(engine, skill, language):
    return engine.skills[skill].labels.model_dump()[language] if skill in engine.skills else ""


def memory(db, engine, language):
    recent = db.execute("""SELECT skill FROM (
        SELECT skill,answered_at stamp FROM diagnostic_evidence
        UNION ALL SELECT skill,answered_at FROM practice_evidence WHERE correct IS NOT NULL
        UNION ALL SELECT skill,stamp FROM lesson_events WHERE ok IS NOT NULL
        UNION ALL SELECT skill,stamp FROM academy_tasks WHERE ok IS NOT NULL
    ) ORDER BY julianday(stamp) DESC LIMIT 1""").fetchone()
    return label(engine,recent[0],language) if recent else ""


def proposal(sessions, db, language):
    registration = onboarding.read(db)
    diagnostic = sessions.latest(db)
    row = db.execute("SELECT data FROM lessons ORDER BY id DESC LIMIT 1").fetchone()
    lesson = json.loads(row[0]) if row else None
    if diagnostic and diagnostic["status"] in ("paused","active"):
        clock = sessions.timing(db,diagnostic["id"])
        duration = clock["budget"]//60 if clock and clock["budget"] else None
        return "diagnostics","resume_check",str(duration) if duration else ""
    if lesson and lesson["status"] in ("paused","active"):
        skill = lesson["plan"][lesson["index"]]["skill"]
        return "learning","resume_lesson",label(sessions.engine,skill,language)
    if not any((registration,diagnostic,row,db.execute("""SELECT 1 FROM practice_evidence
            WHERE correct IS NOT NULL UNION ALL SELECT 1 FROM academy_tasks WHERE ok IS NOT NULL LIMIT 1""").fetchone())):
        return "home","first", ""
    stats = planner.evidence(db,programme.today())
    steps = lessons.recommend(db,sessions.engine,stats,planner.preferences(db).get("minutes",15),False)
    return "learning","plan",label(sessions.engine,steps[1]["skill"],language)


def snapshot(db, row):
    return dict(session=row["id"],status=row["status"],workspace=row["workspace"],
                objective=row["objective"],turns=transcript(db,row["id"]))


def add(db, sid, cmd, answer, kind=None):
    if not answer or not answer.get("text"):
        return
    db.execute("""INSERT INTO tutor_session_log(session,kind,language,mode,question,reply)
        VALUES(?,?,?,?,?,?)""",(sid,kind or cmd.event,answer.get("language",cmd.language),
        answer["mode"],cmd.text.strip() if cmd.event=="question" else None,answer["text"]))
    db.execute("""DELETE FROM tutor_session_log WHERE session=? AND id NOT IN
        (SELECT id FROM tutor_session_log WHERE session=? ORDER BY id DESC LIMIT 24)""",(sid,sid))


def note(text, **payload):
    return {"text":text,"mode":"deterministic",**payload}


def summary(sessions,db,row,lang):
    c = COPY[lang]
    evidenced = db.execute("""SELECT skill,ok,assisted,stamp FROM (
        SELECT skill,correct ok,hints_used>0 assisted,answered_at stamp FROM diagnostic_evidence
        UNION ALL SELECT skill,correct,hints>0,answered_at FROM practice_evidence WHERE correct IS NOT NULL
        UNION ALL SELECT skill,ok,hints>0 OR guided>0,stamp FROM lesson_events WHERE ok IS NOT NULL
        UNION ALL SELECT skill,ok,hints>0 OR guided>0,stamp FROM academy_tasks WHERE ok IS NOT NULL
    ) WHERE julianday(stamp)>=julianday(?) ORDER BY julianday(stamp) DESC""",(row["created"],)).fetchall()
    if not evidenced:
        return c["nothing"]
    last = label(sessions.engine,evidenced[0]["skill"],lang)
    return c["summary"].format(total=len(evidenced),last=last,
        independent=sum(r["ok"] and not r["assisted"] for r in evidenced),
        assisted=sum(r["ok"] and r["assisted"] for r in evidenced))


def read(sessions):
    with sessions.connection() as db:
        row = latest(db)
        return snapshot(db,row) if row else dict(status="idle",turns=[])


def lifecycle(sessions,cmd,preferred_name=""):
    c = COPY[cmd.language]
    if cmd.event in ("activate","ready"):
        sessions.run()
    with sessions.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row = latest(db)
        reply = None
        if cmd.event=="enroll":
            if cmd.page not in ("home","diagnostics") or not cmd.registration or not onboarding.is_new(db):
                raise lessons.InvalidAction()
            if not cmd.silent and (not row or (row["id"],row["status"],row["workspace"])!=(
                    cmd.session,"active",cmd.page)):
                raise lessons.InvalidAction()
            registration = cmd.registration
            if not registration.nickname.strip():
                registration = registration.model_copy(update={"nickname":preferred_name})
            try:
                state = onboarding.start(sessions,registration,connection=db)
            except Conflict as exc:
                raise lessons.InvalidAction() from exc
            if cmd.silent:
                return dict(status="idle",turns=[],response=dict(navigate="diagnostics"),diagnostic=state)
            db.execute("UPDATE tutor_sessions SET workspace='diagnostics',last_event=NULL WHERE id=?",(row["id"],))
            return dict(**snapshot(db,latest(db)),response=dict(navigate="diagnostics"),diagnostic=state)
        if cmd.event=="activate":
            new = not row or row["status"]=="complete"
            if new:
                sid = db.execute("INSERT INTO tutor_sessions(created,status,workspace) VALUES(?,'offered',?)",
                                 (stamp(),cmd.page)).lastrowid
                db.execute("DELETE FROM tutor_session_log WHERE session<? AND kind<>'finish'",(max(1,sid-3),))
            else:
                sid = row["id"]
                db.execute("UPDATE tutor_sessions SET status='offered',last_event=NULL WHERE id=?",(sid,))
            path,key,focus = proposal(sessions,db,cmd.language)
            if cmd.page=="diagnostics":
                key,focus = "assessment_offer",""
            name = (onboarding.read(db) or {}).get("registration",{}).get("nickname","").strip() or preferred_name
            recent = memory(db,sessions.engine,cmd.language)
            opening = c["return" if recent or row else "hello"]
            words = [opening.format(name=f", {name}" if name else "")]
            if recent:
                words.append(c["recall"].format(topic=recent))
            upcoming = db.execute("""SELECT skill FROM review_schedule WHERE due<=? AND state='review_required'
                ORDER BY due,skill LIMIT 1""",(programme.today().isoformat(),)).fetchone()
            if upcoming:
                words.append(c["due"].format(topic=label(sessions.engine,upcoming[0],cmd.language)))
            words.extend([c[key].format(topic=focus),c["ready"]])
            reply = note(" ".join(words))
            db.execute("UPDATE tutor_sessions SET objective=? WHERE id=?",(focus or c[key].format(topic=focus),sid))
        else:
            if not row or row["id"]!=cmd.session or row["status"]=="complete":
                raise lessons.InvalidAction()
            sid = row["id"]
            if cmd.event=="ready" and row["status"] in ("offered","paused"):
                path,key,focus = proposal(sessions,db,cmd.language)
                if cmd.page=="diagnostics":
                    path,key,focus = "diagnostics","assessment_offer",""
                if path=="learning":
                    state = lessons.run(sessions,connection=db)
                    if state["status"]=="paused":
                        lessons.run(sessions,lessons.LessonCommand(action="resume",lesson=state["lesson"],
                                    revision=state["revision"]),connection=db)
                    elif state["status"] in ("idle","complete"):
                        lessons.run(sessions,lessons.LessonCommand(action="start",minutes=state["minutes"],
                                    school=state["school"]),connection=db)
                elif path=="diagnostics":
                    state = sessions.run(connection=db)
                    if state["status"] in ("paused","active") and not state.get("budget"):
                        state = sessions.run(DiagnosticCommand(action="time_remaining",
                            session_id=state["session_id"]),connection=db)
                    if state["status"]=="paused":
                        sessions.run(DiagnosticCommand(action="resume",session_id=state["session_id"],
                                     question_id=state["question_id"]),connection=db)
                reply = note(c["begin"].format(topic=focus) if focus and path=="learning" else
                             c["welcome_"+path],navigate=path)
                db.execute("UPDATE tutor_sessions SET status='active',workspace=?,last_event=NULL WHERE id=?",(path,sid))
            elif cmd.event=="visit" and row["status"]=="active":
                if cmd.page!=row["workspace"]:
                    db.execute("UPDATE tutor_sessions SET workspace=?,last_event=NULL WHERE id=?",(cmd.page,sid))
                    if cmd.page in ("homework","lab","diagnostics"):
                        reply = note(c["welcome_"+cmd.page])
            elif cmd.event=="pause" and row["status"] in ("active","offered"):
                if row["workspace"]=="learning":
                    state = lessons.run(sessions,connection=db)
                    if state["status"]=="active":
                        lessons.run(sessions,lessons.LessonCommand(action="pause",lesson=state["lesson"],
                                    revision=state["revision"]),connection=db)
                elif row["workspace"]=="diagnostics":
                    state = sessions.run(connection=db)
                    if state["status"]=="active":
                        sessions.run(DiagnosticCommand(action="pause",session_id=state["session_id"],
                                     question_id=state["question_id"]),connection=db)
                db.execute("UPDATE tutor_sessions SET status='paused' WHERE id=?",(sid,))
                reply = note(c["paused"])
            elif cmd.event=="finish" and row["status"] in ("active","paused","offered"):
                reply = note(summary(sessions,db,row,cmd.language))
                db.execute("UPDATE tutor_sessions SET status='complete',ended=? WHERE id=?",(stamp(),sid))
            elif cmd.event!="visit":
                raise lessons.InvalidAction()
        add(db,sid,cmd,reply)
        return dict(**snapshot(db,latest(db)),response=reply)


def checked_activity(sessions,cmd):
    ref = cmd.activity
    if cmd.page=="learning" and ref.lesson:
        state = lessons.run(sessions)
        if (state["status"],state.get("lesson"),state.get("revision"))!=("active",ref.lesson,ref.revision):
            raise lessons.InvalidAction()
        return state
    if cmd.page=="practice" and ref.training:
        return guided.training_state(sessions,ref.training,cmd.language)
    return None


def observe(sessions,cmd):
    c = COPY[cmd.language]
    state = checked_activity(sessions,cmd)
    reply = None
    key = None
    objective = None
    if state:
        skill = state["plan"][state["index"]]["skill"]
        objective = state["skills"][skill]["goals"][cmd.language]
        key = f'{cmd.page}:{state["task"] or (state["lesson"],state["index"])}:{bool(state["result"])}'
        reply = note(c["reflect"] if state["result"] else c["approach"].format(topic=label(sessions.engine,skill,cmd.language)),
                     suggestion="next" if state["result"] or not state["task"] else None)
    elif cmd.page=="academy" and cmd.activity.seed is not None:
        with sessions.connection() as db:
            puzzle = db.execute("""SELECT task,ok FROM academy_tasks WHERE skill=? AND level=? AND seed=?""",
                (cmd.activity.skill,cmd.activity.level,cmd.activity.seed)).fetchone()
        if not puzzle:
            raise lessons.InvalidAction()
        objective = label(sessions.engine,cmd.activity.skill,cmd.language)
        key = f'academy:{puzzle["task"]}:{puzzle["ok"]==1}'
        reply = note(c["reasoning_done"] if puzzle["ok"]==1 else c["reasoning"].format(topic=objective))
    elif cmd.page=="diagnostics":
        diagnostic = sessions.run()
        if diagnostic["status"]=="complete":
            key = f'diagnostic:{diagnostic["session_id"]}'
            reply = note(c["results"],suggestion="results")
        elif diagnostic["status"]=="active":
            key = f'diagnostic:{diagnostic["session_id"]}:intro'
            question = diagnostic["question"]["translations"][cmd.language]["prompt"]
            duration = (diagnostic.get("budget") or 0)//60
            reply = note(c["first_task"].format(task=question,
                duration=assessment.procedural(assessment.Request(session=diagnostic["session_id"],
                    language=cmd.language,event="help",topic="time"),diagnostic) if duration else ""))
    with sessions.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row = latest(db)
        if not row or (row["id"],row["status"],row["workspace"])!=(cmd.session,"active",cmd.page):
            raise lessons.InvalidAction()
        if key and key!=row["last_event"]:
            db.execute("UPDATE tutor_sessions SET last_event=?,objective=COALESCE(?,objective) WHERE id=?",
                       (key,objective,row["id"]))
            add(db,row["id"],cmd,reply)
        else:
            reply = None
        return dict(**snapshot(db,latest(db)),response=reply)


async def observe_with_results(sessions,manager,cmd):
    observed = await asyncio.to_thread(observe,sessions,cmd)
    reply = observed.get("response") or {}
    if reply.get("suggestion")!="results":
        return observed
    diagnostic = await asyncio.to_thread(sessions.run)
    data = await asyncio.to_thread(report.read,sessions,diagnostic["session_id"])
    if data is None:
        return observed
    narration = await assessment.narrate(manager,data,cmd.language)
    introduction = assessment_review.start(data["review_items"],cmd.language)
    reply.update(text=" ".join(filter(None,(reply["text"],narration["text"],introduction))),mode=narration["mode"])
    with sessions.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row = latest(db)
        if (row["id"],row["status"],row["workspace"],row["last_event"])!=(
                cmd.session,"active","diagnostics",f'diagnostic:{diagnostic["session_id"]}'):
            raise lessons.InvalidAction()
        db.execute("""UPDATE tutor_session_log SET mode=?,reply=? WHERE id=?
            AND session=? AND kind='observe'""",
            (reply["mode"],reply["text"],observed["turns"][-1]["id"],cmd.session))
        return dict(**snapshot(db,row),response=reply)


async def educational_reply(sessions, manager, cmd):
    c = COPY[cmd.language]
    ref = cmd.activity
    if cmd.page=="diagnostics":
        diagnostic = sessions.run()
        if diagnostic["status"]=="complete":
            with sessions.connection() as db:
                exists = db.execute("SELECT 1 FROM diagnostic_evidence WHERE session_id=? LIMIT 1",
                                    (diagnostic["session_id"],)).fetchone()
            if exists:
                return await assessment_review.discuss(sessions,manager,cmd,diagnostic["session_id"])
            data = report.read(sessions,diagnostic["session_id"])
            return dict(**await assessment.narrate(manager,data,cmd.language),suggestion="results")
        if "session_id" in diagnostic:
            return await assessment.converse(manager,diagnostic,cmd.language,cmd.text[:240])
        return note(c["welcome_diagnostics"])
    if cmd.page=="homework":
        from ..homework import history, load
        if ref.assignment and ref.task_number:
            with sessions.connection() as db:
                worksheet = load(db,ref.assignment)
            if ref.task_number>len(worksheet.tasks):
                raise lessons.InvalidAction()
            task = worksheet.tasks[ref.task_number-1]
            translated = store.generate(task.skill,task.difficulty,task.seed,cmd.language) if isinstance(task,store.Exercise) else None
            tip = translated.hints[0] if translated and translated.id==task.id and translated.version==task.version else c["lab_help"]
            return note(c["paper_tip"].format(number=ref.task_number,topic=label(sessions.engine,task.skill,cmd.language),tip=tip))
        pending = sum(row["marked"]<row["length"] for row in history(sessions))
        return note(c["homework"].format(count=pending))
    if cmd.page=="lab":
        from ..pedagogy.visuals import laboratory
        match = next((x for x in laboratory() if x["skill"]==ref.model),None)
        return note(c["lab_help"],visual=match)
    if cmd.page=="academy" and ref.seed is not None:
        from ..academy.service import Command, run
        result = await run(sessions,manager,Command(action="alternative" if cmd.intent=="change_teaching_strategy"
            else "visual" if cmd.intent=="request_visualization" else "coach",skill=ref.skill,
            level=ref.level,seed=ref.seed,question=cmd.text[:240],language=cmd.language))
        return note(result["message"],mode=result.get("mode","deterministic"),visual=result["data"].get("visual"))
    state = checked_activity(sessions,cmd)
    if state:
        if not cmd.intent and re.match(r"^(my (final )?answer is|мой (окончательный )?ответ|meine (endgültige )?antwort ist)\b",
                                       cmd.text.strip(),re.IGNORECASE):
            return note(c["final"])
        if not cmd.intent and re.search(r"\b(easier|harder|проще|сложнее|leichter|schwieriger)\b",cmd.text,re.IGNORECASE):
            step = state["plan"][state["index"]]
            skill = step["skill"]
            if skill in store.FAMILIES:
                level = (state.get("question") or {}).get("level",step.get("level",2))
                offset = -1 if re.search(r"easier|проще|leichter",cmd.text,re.IGNORECASE) else 1
                level = max(1,min(3,level+offset))
                return note(c["difficulty"].format(level=level),suggestion="practice",
                            practice=dict(skill=skill,level=level))
        ask = tutor.Ask(lesson=ref.lesson,revision=ref.revision,training=ref.training, text=cmd.text,
            language=cmd.language,learning=cmd.learning,intent=cmd.intent,guided=True)
        plan = tutor.prepare(sessions,ask)
        with sessions.connection() as db:
            recent = memory(db,sessions.engine,cmd.language)
            tracks = planner.preferences(db).get("tracks",[])
            plan["learning_priorities"] = [t.labels.model_dump()[cmd.language]
                                           for t in sessions.engine.curriculum.tracks if t.id in tracks]
        if recent and not plan["previous_activity"]:
            plan["previous_activity"] = c["recall"].format(topic=recent)
        reply = dict(text="")
        async for part in tutor.respond(manager,sessions,ask,plan):
            event = json.loads(part)
            if event.get("status")=="stale":
                raise lessons.InvalidAction()
            if "mode" in event:
                reply.update({k:event[k] for k in ("mode","language","voice","outcome")})
            if "delta" in event:
                reply["text"] += event["delta"]
            if event.get("status")=="done":
                reply["visual"] = event["visual"]
                reply["suggestion"] = {"next_activity":"next","generate_related_practice":"practice"}.get(event["action"])
                if reply["suggestion"]=="practice":
                    reply["practice"] = dict(skill=plan["skill"],level=0)
        return reply
    if re.search(r"review|повтор|wiederhol",cmd.text,re.IGNORECASE):
        return note(c["review"],suggestion="learning")
    return note(c["help"])


async def question(sessions,manager,cmd):
    with sessions.connection() as db:
        row = latest(db)
        if not row or (row["id"],row["status"],row["workspace"])!=(cmd.session,"active",cmd.page) or not cmd.text.strip():
            raise lessons.InvalidAction()
    reply = await educational_reply(sessions,manager,cmd)
    with sessions.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row = latest(db)
        if not row or (row["id"],row["status"],row["workspace"])!=(cmd.session,"active",cmd.page):
            raise lessons.InvalidAction()
        kind = reply.pop("kind",None)
        metrics = reply.pop("metrics",None)
        if kind:
            diagnostic = sessions.latest(db)
            if not diagnostic or diagnostic["status"]!="complete" or int(kind.split(":")[1])!=diagnostic["id"]:
                raise lessons.InvalidAction()
        if metrics:
            db.execute("INSERT INTO tutor_metrics VALUES(NULL,?,?,?,?,?)",
                (tutor.PROMPT["generation"],json.dumps(metrics["reasons"]),metrics["repairs"],
                 reply["mode"]=="fallback",metrics["elapsed"]))
        add(db,row["id"],cmd,reply,kind=kind)
        return dict(**snapshot(db,row),response=reply)
