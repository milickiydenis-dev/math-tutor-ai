"""Bounded conversational teaching with server-owned facts and actions."""
import asyncio
import time
from . import grounding as g
from . import review
from . import guided
import json
import re
from pathlib import Path
from typing import Literal

from pydantic import Field

from ..exercises import store
from ..knowledge.graph import Schema
from ..pedagogy import lessons
from ..pedagogy.content import TEACHING,LOCAL_CARDS
from ..pedagogy.visuals import TutorAction, VisualSpec, show, teaching_action
from ..installation import ROOT

HERE=Path(__file__).parent
PROMPT=json.loads((HERE/"pedagogical-master.v1.json").read_bytes())
PHRASES=json.loads((HERE/"phrases.json").read_bytes())
CARDS=json.loads((ROOT/"frontend/src/i18n/teaching.json").read_bytes())


class Ask(Schema):
    lesson:int
    revision:int
    text:str=Field(min_length=1,max_length=360)
    language:Literal["ru","en","de"]
    learning:Literal["ru","en","de"]
    intent:Literal["progressive_hint","request_visualization","change_teaching_strategy"] | None=None
    guided:bool=False
    training:str|None=Field(default=None,max_length=96)
    previous:str|None=Field(default=None,max_length=96)


class Move(Schema):
    opening:str=Field(default="",max_length=270)
    action:str=Field(max_length=48)
    acknowledgement:str=Field(default="",max_length=180)
    question:str=Field(default="",max_length=180)


def history(db,skill):
    return [dict(row) for row in reversed(db.execute("""SELECT question,reply,action,mode,language
        FROM tutor_turns WHERE skill=? ORDER BY id DESC LIMIT 4""",(skill,)).fetchall())]


def prepare(sessions,ask):
    state=(guided.training_state(sessions,ask.training,ask.language)
           if ask.guided and ask.training else lessons.run(sessions))
    if ask.training and not ask.guided:
        raise lessons.InvalidAction()
    if (state["status"]!="active" or state["lesson"]!=ask.lesson or
            state["revision"]!=ask.revision or not ask.text.strip()):
        raise lessons.InvalidAction()
    step=state["plan"][state["index"]]
    skill=step["skill"]
    language=g.language(ask.text,ask.language)
    t=PHRASES[language]
    card=TEACHING.get(skill)
    stats=state["skills"][skill]["progress"] or {}
    task=state["task"]
    attempted=state.get("result")
    item=state.get("question") or {}
    prompt=item.get("translations",{}).get(ask.learning,item).get("prompt","")
    goal=state["skills"][skill]["goals"][language]
    visual=None
    with sessions.connection() as db:
        past=[dict(row) for row in reversed(db.execute("""SELECT question,reply,action,language
            FROM tutor_turns WHERE skill=? AND task IS ? AND (task IS NOT NULL OR lesson=?)
            ORDER BY id DESC LIMIT 4""",(skill,task,ask.lesson)).fetchall())]
        recent=[r[0] for r in db.execute("""SELECT mistake FROM lesson_events
            WHERE skill=? AND mistake IS NOT NULL ORDER BY id DESC LIMIT 2""",(skill,))]
        hints=db.execute("SELECT COUNT(*) FROM tutor_turns WHERE task=? AND action='progressive_hint'",
                         (task,)).fetchone()[0]
        generated=store.load(db,task) if task else None
        mistake=db.execute("SELECT mistake FROM lesson_events WHERE task=?",(task,)).fetchone()
        prior=None
        if ask.guided and ask.training and ask.previous and ask.previous!=task:
            prior=db.execute("""SELECT reply FROM tutor_turns WHERE lesson=0 AND task=?
                               ORDER BY id DESC LIMIT 1""",(ask.previous,)).fetchone()
        elif ask.guided and ask.lesson:
            prior=db.execute("""SELECT reply FROM tutor_turns WHERE lesson=? AND activity<?
                               ORDER BY id DESC LIMIT 1""",(ask.lesson,state["index"])).fetchone()
    questions=t["ask"].copy()
    content={"ask_guiding_question":goal,"explain_concept":goal,"uncertain":t["uncertain"]}
    if card and not task:
        if skill in LOCAL_CARDS:
            chosen=LOCAL_CARDS[skill][language]
            local=chosen.model_dump()
            local["explanation"]=chosen.example.explanation
        else:
            local=card.model_dump() if language=="ru" else CARDS[language][skill]
        questions.insert(0,local["question"])
        content["explain_concept"]=local["concept"]
        content["change_teaching_strategy"]=local["alternative"]
        content["present_worked_example"]=local["concept"]+" "+(
            card.example.explanation if language=="ru" else local["explanation"])
        visual=teaching_action(card)
        if skill in LOCAL_CARDS:
            content["present_worked_example"]=" ".join((chosen.example.problem,chosen.example.explanation,
                                                        chosen.example.answer))
    if task:
        if generated:
            from ..exercises.generate import generate
            translated=generate(skill,generated.difficulty,generated.seed,language)
            if translated.id!=task or translated.version!=generated.version:
                raise lessons.InvalidAction()
            available=translated.hints
            visual=generated.public(support=True).get("visual")
        else:
            available=[item["translations"][language]["hints"][0]] if item["hints"] and language!="ru" else []
            if not available:
                from ..locales import BANK
                available=[sessions.engine.bank[task].hint if language=="ru" else BANK[task][language]["hint"]]
        index=min(len(available)-1,max(hints,state["hints"]))
        content["progressive_hint"]=available[index]
        # A lesson card can describe a different exercise. Use only this task's data.
        content["change_teaching_strategy"]=available[index]
        content["explain_concept"]=available[index]
        if skill in LOCAL_CARDS:
            content["change_teaching_strategy"]=LOCAL_CARDS[skill][language].alternative
        if attempted and skill=="add" and re.search(
                r"another example|другой пример|anderes beispiel",ask.text.lower()):
            content["present_worked_example"]=""  # bound to the checked example in build()
    if visual:
        content["request_visualization"]=t["visual"]
    if attempted:
        if generated:
            verified=" · ".join(translated.steps)
            if not all(verified.endswith(s) for s in translated.solutions):
                verified+=" · "+" · ".join(translated.solutions)
            if skill=="decsum" and language=="en":
                verified=verified.replace(",",".")
        else:
            q=sessions.engine.bank[task]
            verified=item["translations"].get(language,item)["options"][q.key]
        content["verified_solution"]=t["solution"]+" — "+verified
        content["change_teaching_strategy"]=available[-1]+" "+content["verified_solution"]
        if not attempted["correct"]:
            content["highlight_mistake"]=t["mistake"]+" "+verified
            if mistake and mistake[0] in t["checks"]:
                content["highlight_mistake"]=t["checks"][mistake[0]]+" "+content["highlight_mistake"]
    if stats.get("count"):
        if attempted and skill in LOCAL_CARDS:
            selected=LOCAL_CARDS[skill][language]
            content["change_teaching_strategy"]=selected.alternative+" "+content["verified_solution"]
            if not attempted["correct"]:
                content["highlight_mistake"]=selected.misconception+" "+content["highlight_mistake"]
        content["retrieve_evidence"]=f'{t["evidence"]} — {stats["independent"]} {t["out"]} {min(stats["count"],5)}.'
    if skill in store.FAMILIES:
        content["generate_related_practice"]=t["practice"]
    if (not task or attempted) and state["index"]+1<len(state["plan"]):
        next_skill=state["plan"][state["index"]+1]["skill"]
        content["next_activity"]=t["next"]+" — "+state["skills"][next_skill]["labels"][language]+"."
    context=dict(language=language,skill=skill,objective=goal,exercise=prompt[:360],
                 attempted=bool(attempted),verified=content.get("verified_solution"),
                 evidence={k:stats.get(k) for k in ("independent","errors","assisted","uncertainty","repeated")},
                 recent_errors=recent,previous=[r["action"] for r in past[-3:]],
                 dialogue=[[r["question"][:150],r["reply"][:300]] for r in past[-4:]],
                 question=ask.text)
    if task:
        context.update(next_hint=available[index],hint_stage=index+1,
                       visual_kind=visual["visual"]["kind"] if visual else None)
    if attempted:
        context["correct"]=attempted["correct"]
        if generated and mistake and mistake[0] in t["checks"]:
            context["check"]=t["checks"][mistake[0]]

    if card and not task:
        context.update(concept=local["concept"],alternative=local["alternative"])
    actions=list(content)
    if ask.intent:
        actions=[ask.intent if ask.intent in content else
                 "explain_concept" if ask.intent=="progressive_hint" else "uncertain"]
    else:
        for pattern,name in (("zahlenstrahl|number line|числов.*прям|diagram|visual|модел|skizz","request_visualization"),
                             ("solution|lösung|решени","verified_solution"),
                             ("anders|differently|another way|иначе|другим способом","change_teaching_strategy"),
                             ("wrong|incorrect|mistake|falsch|fehler|невер|ошиб","highlight_mistake"),
                             ("hint|clue|tipp|hinweis|подсказ","progressive_hint")):
            if name in content and re.search(pattern,ask.text.lower()):
                actions=[name]
                break
    if not ask.intent and attempted:
        if re.search(r"another example|другой пример|anderes beispiel",ask.text.lower()) and "present_worked_example" in content:
            actions=["present_worked_example"]
        elif len(actions)>1 and "change_teaching_strategy" in content and (
                g.analogy(ask.text) or any(g.analogy(r["question"]) for r in past)
                or (past and past[-1]["action"]=="change_teaching_strategy" and
                    re.search("why|warum|почему",ask.text.lower()))):
            actions=["change_teaching_strategy"]
    reasoning=((guided.observed_addition(generated,ask.text,context["dialogue"],language) or
                guided.observed_step(translated,ask.text,language))
               if ask.guided and generated and not attempted and not ask.intent and actions!=["request_visualization"] else None)
    if reasoning:
        actions=["ask_guiding_question"]
        content["ask_guiding_question"]=reasoning["text"]
        questions.insert(0,g.tr(language,"Что останется в разряде единиц?",
            "What stays in the ones column?","Was bleibt an der Einerstelle?") if skill=="add" else
            g.tr(language,"Какой шаг будет следующим?","What step comes next?","Welcher Schritt kommt als Nächstes?"))
    teaching=g.build(context,state,sessions.engine,translated if generated else None,item,
                     mistake[0] if mistake else None,actions,content,len(available) if task else 0)
    if task:
        questions=list(dict.fromkeys([g.follow_up(teaching,actions,questions[0]),*questions]))
    return dict(teaching=teaching,content=content,visual=visual,skill=skill,context=context,
                reasoning=reasoning,previous_activity=prior[0][:220] if prior else None,
                attempted=bool(attempted),
                choices={"opening":t["open"],"action":actions,"question":questions})


def validate_move(raw,plan,*,generated=False):
    move=Move.model_validate_json(raw)
    move.question=review.normalize(move.question)
    move.opening=move.opening.strip()
    move.acknowledgement=" ".join(move.acknowledgement.split())
    for name,value in move.model_dump().items():
        if name=="acknowledgement":
            continue
        if generated and name!="action":
            continue
        if value not in plan["choices"][name]:
            raise ValueError("action")
    if generated:
        review.validate(move,plan)
    if move.action=="uncertain":
        return move,None
    spec=None
    if move.action=="request_visualization":
        spec=VisualSpec.model_validate(plan["visual"]["visual"])
    action=TutorAction(version=2,skill=plan["skill"],action=move.action,visual=spec)
    return move,action


def fallback(plan):
    text=plan["context"]["question"].lower()
    choices=plan["choices"]
    rules=[("visual|diagram|draw|модел|рисун|покаж|bild|zeig|skizz","request_visualization"),
           ("another|anders|иначе|друг","change_teaching_strategy"),
           ("solution|lösung|решени","verified_solution"),
           ("mistake|fehler|ошиб","highlight_mistake"),
           ("practice|üben|тренир","generate_related_practice"),
           ("hint|tipp|hinweis|подсказ","progressive_hint")]
    preferred=next((a for pattern,a in rules if re.search(pattern,text) and a in choices["action"]),None)
    default="progressive_hint" if "progressive_hint" in choices["action"] else "explain_concept"
    if plan["context"]["attempted"]:
        default="highlight_mistake" if "highlight_mistake" in choices["action"] else "verified_solution"
    action=preferred or default
    if len(choices["action"])==1:
        action=choices["action"][0]
    history=plan["teaching"].dialogue
    question=next((q for q in choices["question"] if not any(q in r for _,r in history)),choices["question"][0])
    return validate_move(json.dumps(dict(opening=choices["opening"][0],action=action,
                                         question=question)),plan)


async def completion(provider,instruction,data,properties):
    schema=dict(type="object",additionalProperties=False,required=list(properties),properties=properties)
    messages=[dict(role="system",content=instruction),
              dict(role="user",content=data if isinstance(data,str) else json.dumps(data,ensure_ascii=False))]
    raw=""
    async for delta in provider.stream(messages,schema):
        raw+=delta
        if len(raw)>1200:
            raise ValueError("Budget exceeded")
    return raw


async def select(manager,plan,trace):
    tc=plan["teaching"]
    actions=plan["choices"]["action"]
    facts={a:plan["content"][a] for a in actions}
    data=dict(language=tc.language,problem=tc.problem,objective=plan["context"]["objective"],
              analogy=tc.analogy,alternative=tc.alternative,prerequisites=tc.prerequisites,
              strategies=tc.strategies,stage=tc.hint_stage,dialogue=tc.dialogue,
              request=plan["context"]["question"],anchors=facts,verified=tc.facts)
    if plan["context"]["attempted"]:
        data.update(difference=tc.difference_expected_minus_submitted,
                    possible_only=[h.rule for h in tc.possible_misconceptions],
                    observed=[v for v in [tc.submitted,*tc.submitted_steps] if v and
                              re.fullmatch(r"[0-9., +*/:()−×x=-]{1,48}",v)])
    reasoning=plan.get("reasoning")
    data["focus"]=reasoning["focus"] if reasoning else g.focus(tc,actions)
    if plan.get("previous_activity"):
        data["previous_activity"]=plan["previous_activity"]
    if plan.get("phase"):
        data["phase"]=plan["phase"]
    if plan.get("anchor_description"):
        # The renderer already has the complete, verified calculation. Give the
        # dialogue generator a description of its role to avoid inviting it to
        # restate the equation or supply the transfer exercise's answer.
        data["anchors"]={actions[0]:plan["anchor_description"]}
        data.pop("observed",None)
        data["problem"]=re.sub(r"\d+(?:[.,]\d+)?","□",tc.problem)
        data["dialogue"]=[[re.sub(r"\d+(?:[.,]\d+)?","□",turn) for turn in pair] for pair in tc.dialogue]
    if plan.get("learning_priorities"):
        data["learning_priorities"]=plan["learning_priorities"]
    if actions==["progressive_hint"] and not plan["context"]["attempted"]:
        data["problem"]=re.sub(r"\d+", "□",tc.problem)
        # A first hint only needs the active anchor and the current focus.
        data.pop("prerequisites")
        data.pop("strategies")
        data.pop("objective")
    data={name:value for name,value in data.items() if value not in (None,"",[],{})}
    reviewed={}
    async with manager.lease() as provider, asyncio.timeout(90):
        for attempt in range(2):
            trace["repairs"]=attempt
            instruction=" ".join((PROMPT["instruction"],PROMPT["contract"],PROMPT["languages"][tc.language]))
            raw=await completion(provider,instruction,data,
                dict(action=dict(type="string",enum=actions),acknowledgement=dict(type="string"),
                     question=dict(type="string")))
            try:
                try:
                    move,action=validate_move(raw,plan,generated=True)
                except ValueError as rejected:
                    if not plan.get("anchor_description") or str(rejected) not in review.CATEGORY:
                        raise
                    draft = Move.model_validate_json(raw)
                    safe_sentences = []
                    for sentence in re.split(r"(?<=[.!?])\s+",draft.acknowledgement):
                        if not sentence:
                            continue
                        try:
                            review.acknowledgement(sentence,tc,True)
                        except ValueError:
                            continue
                        safe_sentences.append(sentence)
                    safe_ack = " ".join(safe_sentences)
                    alternatives = ((safe_ack,draft.question),("",draft.question),(safe_ack,""))
                    for ack,question in alternatives:
                        if (ack,question)==(draft.acknowledgement,draft.question) or not (ack or question):
                            continue
                        projected = draft.model_copy(update=dict(acknowledgement=ack,question=question))
                        try:
                            move,action = validate_move(projected.model_dump_json(),plan,generated=True)
                        except ValueError:
                            continue
                        trace["reasons"].append(str(rejected))
                        break
                    else:
                        raise rejected
                if not action:
                    raise ValueError("unsupported")
                if not move.acknowledgement and review.certified(move,tc):
                    return move,action
                key=(move.action,move.acknowledgement.casefold(),move.question.casefold())
                if key not in reviewed:
                    trace["reviews"]+=1
                    verdict=await completion(provider,PROMPT["review"],dict(language=tc.language,
                        exercise=data.get("problem"),attempted=plan["context"]["attempted"],anchor=facts[move.action],
                        analogy=tc.analogy,focus=data["focus"],request=data["request"],
                        acknowledgement=move.acknowledgement,question=move.question),
                        dict(verdict=dict(type="string",enum=["allow","reject"])))
                    reviewed[key]=json.loads(verdict)=={"verdict":"allow"}
                if not reviewed[key]:
                    raise ValueError("review")
                return move,action
            except ValueError as exc:
                code=str(exc) if str(exc) in review.CATEGORY else "schema"
                trace["reasons"].append(code)
                if attempt or code=="unsupported":
                    raise
                data["repair"]=g.repair(tc.language,code)


def event(**data):
    return json.dumps(data,ensure_ascii=False)+"\n"


async def respond(manager,sessions,ask,plan):
    start=time.monotonic()
    trace=dict(repairs=0,reasons=[],reviews=0)
    yield event(status="thinking")
    try:
        move,action=await select(manager,plan,trace)
        mode="local"
    except (OSError,ValueError,RuntimeError,KeyError,TimeoutError,asyncio.IncompleteReadError):
        if len(trace["reasons"])<=trace["repairs"]:
            trace["reasons"].append("provider")
        move,action=fallback(plan)
        mode="fallback"
    text=plan["content"][move.action]
    if move.opening and review.notation(text)==review.notation(move.opening):
        text=""
    if action:
        text=" ".join(filter(None,[move.opening,move.acknowledgement,text,move.question]))
    with sessions.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        if ask.training:
            pending=db.execute("SELECT correct FROM practice_evidence WHERE exercise_id=?",
                               (ask.training,)).fetchone()
            stale=pending is None or (pending[0] is not None)!=plan["attempted"]
            state=dict(index=0,task=ask.training)
        else:
            state=json.loads(db.execute("SELECT data FROM lessons ORDER BY id DESC LIMIT 1").fetchone()[0])
            stale=(state["lesson"],state["revision"])!=(ask.lesson,ask.revision)
        if not stale:
            if ask.training and action and pending[0] is None:
                db.execute("UPDATE practice_evidence SET hints=max(1,hints) WHERE exercise_id=?",
                           (ask.training,))
            db.execute("""INSERT INTO tutor_turns
                (lesson,activity,skill,task,language,question,reply,action,mode)
                VALUES(?,?,?,?,?,?,?,?,?)""",(ask.lesson,state["index"],plan["skill"],state["task"],
                plan["teaching"].language,ask.text,text,move.action,mode))
            db.execute("INSERT INTO tutor_metrics VALUES(NULL,?,?,?,?,?)",
                (PROMPT["generation"],json.dumps(trace["reasons"]),trace["repairs"],mode=="fallback",
                 round((time.monotonic()-start)*1000)))
    if stale:
        yield event(status="stale")
        return
    # Never forward unvalidated model tokens, even when streaming.
    outcome="deterministic" if mode=="fallback" else "repaired" if trace["repairs"] else "direct"
    yield event(mode=mode,language=plan["teaching"].language,outcome=outcome,
                voice=manager.voice.issue(text,plan["teaching"].language),
                reviews=trace["reviews"],categories=[review.CATEGORY[r] for r in trace["reasons"]])
    for chunk in re.findall(r"\S+\s*",text):
        yield event(delta=chunk)
        await asyncio.sleep(.025)
    yield event(status="done",action=move.action,
                visual=show(action.visual) if action and action.visual else None)

