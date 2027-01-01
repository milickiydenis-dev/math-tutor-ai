"""Server-owned puzzles, bounded assistance, and one evidence row per distinct challenge."""
import asyncio
from datetime import datetime,timezone
import json
import secrets
from typing import Annotated,Literal
from pydantic import Field,StrictInt
from ..knowledge.graph import Schema
from ..pedagogy.planner import evidence, preferences
from ..providers import tutor
from ..installation import ROOT
from ..providers.grounding import TeachingContext
from .puzzles import generate,accepts,SKILLS,BOARDS
from ..exercises import completion

TEXT=json.loads((ROOT/"frontend/src/i18n/puzzles.json").read_bytes())
Entry=Annotated[list[StrictInt],Field(max_length=64)]


class Command(Schema):
    action:Literal["start","check","hint","visual","coach","alternative"]
    skill:str=Field(max_length=16)
    level:Literal[1,2,3]
    seed:int|None=Field(default=None,ge=0,le=2147483647)
    language:Literal["en","ru","de"]="en"
    entries:list[Entry]=Field(default_factory=list,max_length=2)
    question:str=Field(default="",max_length=240)


def recommend(sessions):
    with sessions.connection() as db:
        stats=evidence(db,datetime.now(timezone.utc).date())
        prefs=preferences(db)
        recent=db.execute("SELECT skill FROM academy_tasks WHERE ok IS NOT NULL ORDER BY stamp DESC LIMIT 1").fetchone()
        def rank(k):
            x=stats.get(k,{})
            return (bool(recent and k==recent[0]),not x.get("overdue"),not x.get("weak"),
                    k not in prefs.get("skills",[]),sessions.engine.track[k] not in prefs.get("tracks",[]),
                    x.get("ready",False),x.get("count",0))
        skill=min(SKILLS,key=rank)
        return dict(skill=skill,levels={k:stats.get(k,{}).get("level",1) for k in SKILLS},
                    independent={k:stats.get(k,{}).get("independent",0) for k in SKILLS})


async def coach(manager,engine,cmd,task,data,lines,stage):
    k=cmd.skill
    alt=cmd.action=="alternative"
    action="change_teaching_strategy" if alt else "progressive_hint"
    anchor=lines[4] if alt else lines[1+stage]
    problem=data["prompts"][cmd.language] if "prompts" in data else lines[1].format(**data)
    context={key:v for key,v in data.items() if key not in ("edges","visual")}
    tc=TeachingContext(exercise_id=task,skill=k,problem=problem,parameters=context,answers=[],
        solution_steps=[],submitted=None,submitted_steps=[],difference_expected_minus_submitted=None,
        possible_misconceptions=[],strategies=engine.skills[k].strategies,analogies=[],analogy=None,
        prerequisites=engine.skills[k].prerequisites,hint_stage=stage,hint_limit=2,language=cmd.language,
        dialogue=[],follow_up=False,alternative=alt,facts={"strategy":anchor})
    plan=dict(teaching=tc,skill=k,choices=dict(action=[action]),content={action:anchor},
        context=dict(question=cmd.question or lines[5],attempted=False,
                     objective=lines[0]+" "+json.dumps(context)))
    try:
        move,_=await tutor.select(manager,plan,dict(reviews=0,repairs=0,reasons=[]))
        if move.action!=action:raise ValueError()
        return dict(message=" ".join(filter(None,(move.acknowledgement,anchor,move.question))),mode="local")
    except (OSError,ValueError,RuntimeError,KeyError,TimeoutError,asyncio.IncompleteReadError):
        return dict(message=anchor+" "+lines[5],mode="fallback")


async def run(sessions,manager,cmd):
    k,level,seed=cmd.skill,cmd.level,cmd.seed
    if k not in SKILLS or k not in sessions.engine.skills:raise ValueError()
    if seed is None and cmd.action!="start":raise ValueError()
    with sessions.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        for _ in range(32):
            chosen=secrets.randbelow(2**31) if seed is None else seed
            task,d,answer=generate(k,level,chosen)
            if k in completion.ACADEMY and task==completion.generate(k,2,completion.EXAMPLE_SEED,"en").id:
                if seed is not None:raise ValueError()
                continue
            row=db.execute("SELECT * FROM academy_tasks WHERE task=?",(task,)).fetchone()
            if not row and db.execute("SELECT 1 FROM exercise_items WHERE id=?",(task,)).fetchone():
                if seed is not None:raise ValueError()
                continue
            if seed is not None or not row:break
        else:
            raise ValueError("No unused puzzle")
        if not row:
            if cmd.action!="start":raise ValueError()
            db.execute("INSERT INTO academy_tasks(task,skill,level,seed) VALUES(?,?,?,?)",(task,k,level,chosen))
            row=db.execute("SELECT * FROM academy_tasks WHERE task=?",(task,)).fetchone()
        hints,tries,guided,ok=row["hints"],row["attempts"],row["guided"],row["ok"]
        lines=TEXT[cmd.language][k]
        result=dict(skill=k,level=level,seed=chosen,data=d)
        if cmd.action=="check":
            if not cmd.entries or not all(cmd.entries):raise ValueError()
            correct=accepts(k,d,answer,cmd.entries)
            if ok!=1:
                tries+=1
                guided=int(bool(guided or tries>1))
                ok=int(correct)
                db.execute("UPDATE academy_tasks SET attempts=?,guided=?,ok=?,stamp=? WHERE task=?",
                           (tries,guided,ok,datetime.now(timezone.utc).isoformat(),task))
                evidence(db,datetime.now(timezone.utc).date())
            result.update(correct=correct,independent=bool(correct and not guided and not hints and tries==1))
            if correct:
                result["example"]=answer
        elif cmd.action!="start":
            hints=min(2,hints+1)
            if ok!=1:
                db.execute("UPDATE academy_tasks SET hints=?,guided=1 WHERE task=?",(hints,task))
            if cmd.action=="hint":result["message"]=lines[1+hints]
            if cmd.action=="visual":
                result["message"]=lines[2]
                if k in BOARDS:result["highlight"]=d["edges"][d["start"]]
                elif k=="eliminate":result["highlight"]=[x for x in d["options"] if d["low"]<x<d["high"]]
                elif k=="cases":result["highlight"]=[i for i,p in enumerate(d["pairs"]) if d["labels"][0] in p]
                elif k in ("mirror","turn"):result["highlight"]=answer[0][:1]
                else:result["highlight"]=[]
        result["hints"]=hints
        if k in BOARDS and hints==2:result["minimum"]=len(answer[0])
    if cmd.action in ("coach","alternative"):
        result.update(await coach(manager,sessions.engine,cmd,task,d,lines,hints))
    if "message" in result:result["voice"]=manager.voice.issue(result["message"],cmd.language)
    return result
