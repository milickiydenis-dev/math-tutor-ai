import json
from contextlib import nullcontext
from datetime import datetime, timezone
from typing import Literal

from pydantic import Field

from ..locales import curated_text
from ..exercises import store
from ..exercises.validation import accepts
from ..knowledge.graph import Schema
from .content import TEACHING,LOCAL_CARDS
from .visuals import teaching_action
from .planner import available, build, evidence, preferences, paper_review
from . import programme


class LessonCommand(Schema):
    action: Literal["start","pause","resume","hint","answer","next","skip"]
    minutes: Literal[10,15,20,25] = 15
    school: bool = False
    programme_revision: int | None = Field(default=None,ge=1)
    revision: int = 0
    lesson: int = 0
    answer: str = Field(default="",max_length=96)
    step: str = Field(default="",max_length=96)
    feedback: Literal["easy","hard","boring"] | None = None


class InvalidAction(Exception):
    pass


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS academy_tasks(
            task TEXT PRIMARY KEY, skill TEXT NOT NULL, level INTEGER NOT NULL, seed INTEGER NOT NULL,
            attempts INTEGER DEFAULT 0, hints INTEGER DEFAULT 0, guided INTEGER DEFAULT 0,
            ok INTEGER, stamp TEXT);
        CREATE TABLE IF NOT EXISTS lessons(
            id INTEGER PRIMARY KEY, created TEXT, completed TEXT, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS lesson_events(
            id INTEGER PRIMARY KEY, lesson INTEGER REFERENCES lessons(id), stamp TEXT,
            skill TEXT, task TEXT UNIQUE, level INTEGER, ok INTEGER, hints INTEGER,
            guided INTEGER DEFAULT 0, mistake TEXT, feedback TEXT, decision TEXT);
        CREATE TABLE IF NOT EXISTS lesson_reservations(task TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS tutor_metrics(
            id INTEGER PRIMARY KEY, version INTEGER, reasons TEXT,
            repairs INTEGER, fallback INTEGER, latency_ms INTEGER);
        CREATE TABLE IF NOT EXISTS tutor_turns(
            id INTEGER PRIMARY KEY, lesson INTEGER, activity INTEGER, skill TEXT,
            task TEXT, language TEXT, question TEXT, reply TEXT, action TEXT, mode TEXT,
            created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS practice_mistakes(exercise_id TEXT PRIMARY KEY,code TEXT);
        CREATE TABLE IF NOT EXISTS review_schedule(
            skill TEXT PRIMARY KEY,due TEXT,stage INTEGER,retained TEXT,state TEXT);
    """)


def recommend(db,engine,stats,minutes,school):
    feedback = dict(db.execute("""SELECT skill,feedback FROM lesson_events
        WHERE feedback IS NOT NULL ORDER BY id""").fetchall())
    offset = db.execute("SELECT COUNT(*) FROM lessons WHERE completed IS NOT NULL").fetchone()[0]
    plan = programme.current(db,engine,stats,programme.today())
    return build(engine,stats,available(db,engine),minutes,school,feedback,offset,preferences(db),paper_review(db),
                 planned=plan["days"][0] if plan else None)


def prepare(db,engine,state):
    item = state["plan"][state["index"]]
    state.update(hints=0,task=None,result=None)
    if item["phase"] in ("concept","reflect"):
        return
    skill = item["skill"]
    if skill not in store.FAMILIES:
        q = next((q for q in available(db,engine) if q.skill==skill),None)
        if q:
            db.execute("INSERT INTO lesson_reservations VALUES(?)",(q.id,))
            state["task"] = q.id
            item["level"] = q.difficulty
            return
    for candidate in dict.fromkeys([skill,*store.FAMILIES]):
        if candidate not in store.FAMILIES:
            continue
        q = store.fresh(db,candidate,item["level"],"ru","lesson")
        if q:
            if skill!=candidate:
                item.update(skill=candidate,reason="replacement")
            state["task"] = q.id
            return
    raise InvalidAction()


def adapt(db,engine,state,stats,feedback):
    index = state["index"]
    plan = state["plan"]
    item = plan[index]
    skill = item["skill"]
    x = stats.get(skill,{})
    decision = "continue"
    if item["phase"]=="reflect":
        return decision
    future = [s for s in plan[index+1:] if s["phase"] not in ("concept","reflect")]
    same = [s for s in future if s["skill"]==skill]
    if state["summary"]["independent"]>=2 and not x.get("weak") and feedback is None:
        for s in future:
            if s["phase"]=="challenge" and not stats.get(s["skill"],{}).get("weak"):
                s.update(level=max(2,s["level"]),reason="stretch")
                decision="stretch"
    if feedback=="boring":
        for s in same:
            s.update(skill=next(k for k in TEACHING if k!=skill and k not in
                                [v["skill"] for v in future]),reason="switch")
        return "switch"
    if x.get("weak") or feedback=="hard":
        for s in same:
            s.update(level=max(1,s["level"]-1),reason="support")
        deps = engine.skills[skill].prerequisites
        playable = set(store.FAMILIES) | {q.skill for q in available(db,engine)}
        candidates = [p for p in deps if p in playable and not stats.get(p,{}).get("ready")]
        if candidates and not state["revisited"]:
            target = min(candidates,key=lambda p:not stats.get(p,{}).get("weak"))
            plan.insert(index+1,dict(phase="guided",skill=target,level=1,reason="prerequisite"))
            state["revisited"] = True
            return "prerequisite"
        decision = "support"
    elif feedback=="easy" or (x.get("ready") and x["level"]>item["level"]):
        for s in same:
            s.update(level=min(3,s["level"]+1),reason="stretch")
        decision = "stretch"
    return decision


def view(db,engine,state,stats,minutes,school):
    response = dict(status="idle",minutes=minutes,school=school,
                    backlog=sorted(set(engine.skills)-set(engine.coverage)-store.FAMILIES.keys()),
                    teaching=list(TEACHING))
    if state:
        response.update(state)
    if not state or state["status"]=="complete":
        response["recommendation"] = recommend(db,engine,stats,minutes,school)
        if state:
            response.update(minutes=minutes,school=school)
    elif state["status"]=="active":
        item = state["plan"][state["index"]]
        skill = item["skill"]
        template = TEACHING.get(skill)
        if skill in LOCAL_CARDS:
            response["localized_cards"]={lang:card.model_dump() for lang,card in LOCAL_CARDS[skill].items()}
        if template and item["phase"] in ("concept","guided","reflect"):
            response["teaching_card"] = template.model_dump()
            if item["phase"]=="concept":
                response["visual"] = teaching_action(template)
        task = state["task"]
        if task:
            curated = engine.bank.get(task)
            n = state["hints"]
            if curated:
                response["question"] = dict(id=task,prompt=curated.prompt,options=curated.options,
                    translations=curated_text(curated,n),
                    hints=[curated.hint] if n else [],more=not n,language="ru",skill=skill,
                    level=curated.difficulty,intermediate=False)
            else:
                response["question"] = store.load(db,task).public(n,support=bool(n or state["result"]))
    ids = {s["skill"] for s in response.get("plan",[]) + response.get("recommendation",[])}
    response["skills"] = {s:dict(label=engine.skills[s].labels.ru,objective=engine.skills[s].objective.ru,
                                 labels=engine.skills[s].labels.model_dump(),goals=engine.skills[s].objective.model_dump(),
                                 progress=stats.get(s)) for s in ids}
    return response


def run(sessions,cmd=None,minutes=None,school=None,*,connection=None):
    engine = sessions.engine
    now = datetime.now(timezone.utc)
    stamp = now.isoformat()
    with (sessions.connection() if connection is None else nullcontext(connection)) as db:
        if connection is None:
            db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT data FROM lessons ORDER BY id DESC LIMIT 1").fetchone()
        state = json.loads(row[0]) if row else None
        preferred_minutes = preferences(db).get("minutes")
        stats = evidence(db,now.date())
        if minutes is None:
            minutes = (preferred_minutes if not state or state["status"]=="complete" else None) or (state["minutes"] if state else 15)
        if school is None:
            school = state["school"] if state else False
        if cmd is None:
            return view(db,engine,state,stats,minutes,school)
        action = cmd.action
        if action=="start":
            if state and state["status"]!="complete":
                raise InvalidAction()
            minutes,school = cmd.minutes,cmd.school
            if cmd.programme_revision is not None:
                programme_state = programme.current(db,engine,stats,now.date())
                if not programme_state or programme_state["revision"]!=cmd.programme_revision:
                    raise InvalidAction()
                minutes,school = programme_state["minutes"],programme_state["school"]
            plan = recommend(db,engine,stats,minutes,school)
            key = db.execute("INSERT INTO lessons(created,data) VALUES(?, '{}')",(stamp,)).lastrowid
            state = dict(lesson=key,minutes=minutes,school=school,plan=plan,status="active",
                         index=0,revision=0,revisited=False,alternative=None,
                         summary=dict(independent=0,assisted=0,attempted=0,skipped=0))
            prepare(db,engine,state)
        else:
            if (not state or state["lesson"]!=cmd.lesson or state["revision"]!=cmd.revision or
                    state["status"]!=("paused" if action=="resume" else "active")):
                raise InvalidAction()
            item = state["plan"][state["index"]]
            skill,task = item["skill"],state["task"]
            summary = state["summary"]
            if action in ("pause","resume"):
                state["status"] = "paused" if action=="pause" else "active"
            elif action in ("hint","answer"):
                if not task or state["result"]:
                    raise InvalidAction()
                curated = engine.bank.get(task)
                q = curated or store.load(db,task)
                if action=="hint":
                    state["hints"] = min(state["hints"]+1,1 if curated else len(q.hints))
                else:
                    if not cmd.answer.strip() or (q.options and cmd.answer not in q.options):
                        raise InvalidAction()
                    correct = cmd.answer==q.options[q.key] if curated else accepts(q,cmd.answer,cmd.step)
                    mistake = None if curated or correct else q.mistakes.get(cmd.answer.strip())
                    guided = item["phase"]=="guided" or bool(db.execute(
                        "SELECT 1 FROM tutor_turns WHERE task=? LIMIT 1",(task,)).fetchone())
                    hints = state["hints"]
                    db.execute("""INSERT INTO lesson_events
                        (lesson,stamp,skill,task,level,ok,hints,guided,mistake,decision)
                        VALUES(?,?,?,?,?,?,?,?,?,?)""",(state["lesson"],stamp,skill,task,item["level"],
                        correct,hints,guided,mistake,item["reason"]))
                    summary["attempted"]+=1
                    if correct:
                        summary["assisted" if guided or hints else "independent"]+=1
                    stats = evidence(db,now.date())
                    state["result"] = dict(correct=correct,submitted=cmd.answer.strip(),step=cmd.step.strip(),
                                           solutions=[q.options[q.key]] if curated else q.solutions,
                                           steps=[] if curated else q.steps)
                    if stats[skill]["weak"]:
                        state["alternative"] = (TEACHING[skill].alternative if skill in TEACHING
                                                else engine.skills[skill].teaching_approach)
                        if stats[skill]["repeated"] and skill in TEACHING:
                            state["alternative"] = TEACHING[skill].misconception + ". " + state["alternative"]
            else:
                if (action=="next" and task and not state["result"]) or (action=="skip" and state["result"]):
                    raise InvalidAction()
                if action=="skip":
                    summary["skipped"]+=1
                decision = adapt(db,engine,state,stats,cmd.feedback)
                db.execute("""INSERT INTO lesson_events(lesson,stamp,skill,feedback,decision)
                    VALUES(?,?,?,?,?)""",(state["lesson"],stamp,skill,cmd.feedback,
                                         "skip" if action=="skip" else decision))
                state["index"]+=1
                state["alternative"]=None
                if state["index"]==len(state["plan"]):
                    state.update(status="complete",task=None,result=None)
                else:
                    prepare(db,engine,state)
                    if decision=="support" and skill in TEACHING and state["plan"][state["index"]]["skill"]==skill:
                        state["alternative"]=TEACHING[skill].alternative
        state["revision"]+=1
        db.execute("UPDATE lessons SET data=?,completed=? WHERE id=?",
                   (json.dumps(state,ensure_ascii=False),stamp if state["status"]=="complete" else None,
                    state["lesson"]))
        return view(db,engine,state,stats,minutes,school)

