from contextlib import asynccontextmanager
from pathlib import Path
from datetime import datetime, timezone
from time import perf_counter
from fastapi import Query

import asyncio
import sqlite3
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse, Response
from typing import Literal
from .providers import tutor, guided, assessment, session as tutor_session
from .academy import service as academy
from . import parents
from . import homework, homework_pdf
from . import onboarding
from .installation import DATA,parent_matches,initial_language
import subprocess
from .providers.text_mode import Manager
from fastapi.staticfiles import StaticFiles

from .diagnostics.engine import Engine
from .diagnostics.sessions import Command, Conflict, Sessions
from .diagnostics import report as diagnostic_report
from .exercises import store
from .knowledge.graph import KnowledgeMap, load_map
from .math_core import self_test
from .storage import initialize
from .pedagogy import lessons
from .pedagogy.visuals import laboratory, TutorAction
from .build_identity import OWNER_FLOW, identity

ROOT = Path(__file__).resolve().parents[1]


@asynccontextmanager
async def lifespan(app: FastAPI):
    directory = app.state.directory
    initialize(directory)
    self_test()
    app.state.knowledge = load_map()
    engine = Engine(app.state.knowledge.curriculum)
    app.state.profiles = parents.Profiles(directory, engine)
    app.state.sessions = app.state.profiles.sessions
    onboarding.suspend_clock(app.state.sessions)
    app.state.operations = 0
    app.state.manager = Manager(directory)
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)
app.state.directory = DATA


class ActiveLearnerGuard:
    # These routes use application-wide services. They do not read or write
    # the active learner database, so they cannot race a profile transition.
    GLOBAL_SERVICES = frozenset({
        "/api/build","/api/health","/api/guided/status","/api/beta/setup",
        "/api/speech","/api/voice/clip","/api/voice/profile",
        "/api/voice/visual","/api/visuals","/api/visuals/action",
    })

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            return await self.app(scope, receive, send)
        state = scope["app"].state
        path = scope["path"]
        headers = dict(scope["headers"])
        token = headers.get(b"x-learner-epoch")
        managed = getattr(state,"owner_mode",False) and path not in ("/api/health","/api/build","/api/guided/status")
        if managed and headers.get(b"x-owner-flow")!=OWNER_FLOW.encode():
            return await Response("Open the updated owner launcher.",status_code=426)(scope,receive,send)
        if (managed or token) and path!="/api/learner" and token!=state.profiles.epoch.encode():
            return await Response(status_code=409, headers={"X-Learner-Changed":"1"})(scope,receive,send)
        if path in self.GLOBAL_SERVICES:
            return await self.app(scope,receive,send)
        state.operations += 1
        try:
            await self.app(scope, receive, send)
        finally:
            state.operations -= 1


app.add_middleware(ActiveLearnerGuard)


def local_request(request: Request):
    if (request.url.hostname not in ("localhost","127.0.0.1","::1")
            or request.headers.get("origin",str(request.base_url).rstrip("/"))!=str(request.base_url).rstrip("/")):
        raise HTTPException(403,"Local requests only")


def parent_required(request: Request):
    local_request(request)
    manager=app.state.manager
    if not parent_matches(manager.key,request.headers.get("x-parent-key","")):
        raise HTTPException(403,"Parent authorization required")


@app.get("/api/learner")
def learner(request: Request):
    local_request(request)
    profiles = app.state.profiles
    sessions, identifier, epoch = profiles.sessions, profiles.active, profiles.epoch
    with sessions.connection() as db:
        prefs = parents.planner.preferences(db)
        needs_onboarding = onboarding.is_new(db)
    default=initial_language()
    return Response(content=parents.json.dumps(dict(id=identifier,epoch=epoch,
        name=profiles.names[identifier],needs_onboarding=needs_onboarding,
        languages={k:prefs.get(k,default) for k in ("ui","learn","explain") if k in prefs or default})),
        media_type="application/json", headers={"Cache-Control":"no-store"})


@app.get("/api/parent/dashboard")
def parent_dashboard(request: Request):
    parent_required(request)
    return parents.dashboard(app.state.profiles)


@app.get("/api/parent/profiles")
def learner_roster(request: Request, profile: str | None=None):
    parent_required(request)
    try:
        return app.state.profiles.roster(profile)
    except KeyError as exc:
        raise HTTPException(404,"Learner unavailable") from exc


@app.post("/api/parent/profile")
async def parent_profile(command: parents.ProfileCommand, request: Request):
    parent_required(request)
    if app.state.operations != 1:
        raise HTTPException(409,"Learner activity in progress")
    try:
        app.state.profiles.change(command)
        app.state.sessions = app.state.profiles.sessions
        return {"ok":True,"learner_id":app.state.profiles.active,
                "destination":"diagnostics" if command.action=="create" else "home"}
    except ValueError as exc:
        raise HTTPException(422,"Invalid profile preferences") from exc


@app.get("/api/parent/backup")
def learner_backup(request: Request):
    parent_required(request)
    return app.state.profiles.export()


@app.post("/api/parent/restore")
async def learner_restore(request: Request):
    parent_required(request)
    if request.headers.get("x-confirm-restore") != "overwrite":
        raise HTTPException(400,"Confirmation required")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 32 * 1024 * 1024:
            raise HTTPException(413,"Backup too large")
        body.extend(chunk)
    if app.state.operations != 1:
        raise HTTPException(409,"Learner activity in progress")
    try:
        app.state.profiles.restore(parents.Backup.model_validate_json(body))
    except (ValueError,TypeError,KeyError,IndexError,OverflowError,sqlite3.Error) as exc:
        raise HTTPException(422,"Invalid backup") from exc
    return {"ok":True}


@app.get("/api/speech")
def speech_status(request: Request):
    local_request(request)
    return {"allowed": False, "ready": False}


@app.get("/api/voice/profile")
def voice_profile(request: Request):
    local_request(request)
    return {"enabled": False}


@app.get("/api/tutor")
def conversation(request: Request):
    local_request(request)
    sessions=app.state.sessions
    state=lessons.run(sessions)
    if state["status"]!="active":
        return []
    with sessions.connection() as db:
        return tutor.history(db,state["plan"][state["index"]]["skill"])


@app.post("/api/tutor")
def ask_tutor(command: tutor.Ask,request: Request):
    local_request(request)
    sessions=app.state.sessions
    try:
        plan=tutor.prepare(sessions,command)
    except lessons.InvalidAction as exc:
        raise HTTPException(409,"Refresh lesson") from exc
    return StreamingResponse(tutor.respond(app.state.manager,sessions,command,plan),
                             media_type="application/x-ndjson",headers={"Cache-Control":"no-store"})


@app.get("/api/guided/status")
def guided_status(request: Request,language:Literal["ru","en","de"]):
    local_request(request)
    return {"model": False, "model_name": None, "state": "unavailable",
            "voice": False, "voice_provider": None, "voice_enabled": False,
            "teacher_runtime": None, "voice_fallback": False,
            "microphone_ready": False, "microphone": False}


@app.get("/api/tutor/session")
def saved_tutor_session(request:Request):
    local_request(request)
    return tutor_session.read(app.state.sessions)


@app.post("/api/tutor/session")
async def tutor_session_event(command:tutor_session.Event,request:Request):
    local_request(request)
    sessions,manager = app.state.sessions,app.state.manager
    if command.event=="question":
        job = asyncio.create_task(tutor_session.question(sessions,manager,command))
    else:
        if command.event=="observe":
            job = asyncio.create_task(tutor_session.observe_with_results(sessions,manager,command))
        else:
            profiles = app.state.profiles
            job = asyncio.create_task(asyncio.to_thread(tutor_session.lifecycle,sessions,command,
                                                        profiles.names[profiles.active]))
    try:
        while not job.done():
            await asyncio.wait([job],timeout=.2)
            if command.event in ("question","observe") and await request.is_disconnected():
                raise HTTPException(499,"Cancelled")
        result = job.result()
    except (lessons.InvalidAction,ValueError,KeyError) as exc:
        raise HTTPException(409,"Refresh tutor session") from exc
    finally:
        if not job.done():
            job.cancel()
            await asyncio.gather(job,return_exceptions=True)
    reply = result.get("response")
    if reply and reply.get("text") and "voice" not in reply:
        reply["voice"] = manager.voice.issue(reply["text"],reply.get("language",command.language))
    return result


@app.post("/api/guided/announce")
def guided_announcement(command:guided.Announcement,request:Request):
    local_request(request)
    try:
        result=guided.announce(app.state.sessions,app.state.manager,command)
        return result
    except (lessons.InvalidAction,KeyError) as exc:
        raise HTTPException(409,"Refresh activity") from exc


@app.get("/api/visuals")
def visual_laboratory():
    return laboratory()


@app.post("/api/visuals/action")
def validate_visual_action(action: TutorAction):
    return action.model_dump(exclude_none=True)


@app.get("/api/academy")
def academy_plan(request:Request):
    local_request(request)
    return academy.recommend(app.state.sessions)


@app.post("/api/academy")
async def academy_play(command:academy.Command,request:Request):
    local_request(request)
    try:
        return await academy.run(app.state.sessions,app.state.manager,command)
    except ValueError as exc:
        raise HTTPException(422,"Invalid academy request") from exc


@app.get("/api/health")
def health():
    return {"status": "ok", "app": "math-tutor-ai"}


@app.get("/api/build")
def application_build(request: Request):
    local_request(request)
    return Response(parents.json.dumps(identity()),media_type="application/json",
                    headers={"Cache-Control":"no-store"})


@app.get("/api/knowledge", response_model=KnowledgeMap)
def knowledge() -> KnowledgeMap:
    sessions = app.state.sessions
    with sessions.connection() as db:
        return app.state.knowledge.model_copy(update={
            "progression": lessons.evidence(db,datetime.now(timezone.utc).date()),
            "coverage": sorted(set(sessions.engine.coverage) | store.FAMILIES.keys()),
            "generated": list(store.FAMILIES), "practice": store.summary(db),
            "profile": sessions.records(),
        })


@app.get("/api/lesson")
def daily_lesson(minutes: int | None = Query(None,ge=10,le=25,multiple_of=5), school: bool | None = None):
    return lessons.run(app.state.sessions,minutes=minutes,school=school)


@app.post("/api/lesson")
def update_lesson(command: lessons.LessonCommand):
    try:
        return lessons.run(app.state.sessions,command)
    except lessons.InvalidAction as exc:
        raise HTTPException(409,"Refresh lesson") from exc


@app.post("/api/training")
def training(command: store.PracticeCommand,explanation:Literal["ru","en","de"]="ru"):
    sessions = app.state.sessions
    with sessions.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        result = store.practice(db,sessions.engine,command)
        if result is None:
            raise HTTPException(409, "Unavailable exercise")
        if command.action=="hint":
            hints=result["translations"].get(explanation,{}).get("hints",[])
            if hints:
                result["voice"]=app.state.manager.voice.issue(hints[-1],explanation)
        elif command.action=="answer":
            from .pedagogy.content import LOCAL_CARDS
            if result["skill"] in LOCAL_CARDS:
                card=LOCAL_CARDS[result["skill"]][explanation]
                result["reflection"]=card.question
                if not result["correct"]:
                    result["guidance"]=card.misconception+" "+card.alternative
            spoken=". ".join(result["steps"])
            if not any(spoken.endswith(s) for s in result["solutions"]):
                spoken+=". "+" / ".join(result["solutions"])
            result["voice"]=app.state.manager.voice.issue(spoken,explanation)
        return result


@app.get("/api/diagnostic")
def diagnostic():
    return app.state.sessions.run()


@app.post("/api/diagnostic")
def change_diagnostic(command: Command):
    try:
        if command.action=="start" and getattr(app.state,"owner_mode",False):
            with app.state.sessions.connection() as db:
                if onboarding.is_new(db):
                    raise Conflict()
        return app.state.sessions.run(command)
    except Conflict as exc:
        raise HTTPException(409, "Refresh session") from exc


@app.get("/api/diagnostic/results/{session_id}")
def assessment_results(session_id:int,request:Request):
    local_request(request)
    result = diagnostic_report.read(app.state.sessions,session_id)
    if result is None:
        raise HTTPException(409,"Assessment is unfinished")
    return result


@app.post("/api/diagnostic/tutor")
async def assessment_tutor(command:assessment.Request,request:Request):
    local_request(request)
    sessions,manager = app.state.sessions,app.state.manager
    state = await asyncio.to_thread(sessions.run)
    if command.session!=state.get("session_id") or (state["status"]=="complete")!=(command.event in ("completion","results")):
        raise HTTPException(409,"Refresh assessment")
    if command.event=="results":
        profile = await asyncio.to_thread(diagnostic_report.read,sessions,command.session)
        if not profile:
            raise HTTPException(409,"Assessment is unfinished")
        result = await assessment.narrate(manager,profile,command.language)
    else:
        result = dict(text=assessment.procedural(command,state),mode="procedural")
    return dict(**result,voice=manager.voice.issue(result["text"],command.language))


@app.get("/api/homework")
def homework_history(request: Request):
    local_request(request)
    return homework.history(app.state.sessions)


@app.get("/api/beta/setup")
def beta_setup(request: Request):
    local_request(request)
    return {"installed": False}


@app.get("/api/onboarding")
def onboarding_status(request: Request):
    local_request(request)
    return onboarding.state(app.state.sessions)


@app.post("/api/onboarding")
def onboarding_start(registration: onboarding.Registration, request: Request):
    local_request(request)
    if getattr(app.state,"owner_mode",False):
        raise HTTPException(409,"Use guided onboarding")
    try:
        return onboarding.start(app.state.sessions,registration)
    except Conflict as exc:
        raise HTTPException(409,"Learner already started") from exc


@app.post("/api/homework")
def homework_create(options: homework.AssignmentOptions, request: Request):
    local_request(request)
    if options.mode=="manual" or options.include_name or options.skills:
        parent_required(request)
    profiles=app.state.profiles
    try:
        identifier=homework.create(profiles.sessions,options,profiles.names[profiles.active])
    except ValueError as exc:
        raise HTTPException(422,"Could not create assignment") from exc
    return {"id":identifier}


@app.get("/api/homework/{identifier}/pdf")
def homework_download(identifier: str, request: Request, key: bool=False):
    local_request(request)
    if key:
        parent_required(request)
    try:
        with app.state.sessions.connection() as db:
            snapshot=homework.load(db,identifier)
        data=homework_pdf.pdf(identifier,snapshot,key)
    except KeyError as exc:
        raise HTTPException(404,"Assignment unavailable") from exc
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        raise HTTPException(503,"Local PDF renderer unavailable") from exc
    filename=f"homework-{identifier[:8]}"+("-key" if key else "")+".pdf"
    return Response(data,media_type="application/pdf",headers={
        "Cache-Control":"no-store","Content-Disposition":f'attachment; filename="{filename}"'})


@app.get("/api/homework/{identifier}/mark")
def homework_mark_view(identifier: str, request: Request):
    parent_required(request)
    try:
        return homework.detail(app.state.sessions,identifier)
    except KeyError as exc:
        raise HTTPException(404,"Assignment unavailable") from exc


@app.post("/api/homework/{identifier}/mark")
def homework_mark(identifier: str, grades: homework.Grade, request: Request):
    parent_required(request)
    sessions=app.state.sessions
    try:
        homework.mark(sessions,identifier,grades)
        return homework.detail(sessions,identifier)
    except KeyError as exc:
        raise HTTPException(404,"Assignment unavailable") from exc
    except ValueError as exc:
        raise HTTPException(422,"Invalid paper assessment") from exc


class AppFiles(StaticFiles):
    async def get_response(self,path,scope):
        response = await super().get_response(path,scope)
        if path in (".","index.html"):
            response.headers["Cache-Control"] = "no-store"
        return response


app.mount("/", AppFiles(directory=ROOT / "frontend" / "dist", html=True))

