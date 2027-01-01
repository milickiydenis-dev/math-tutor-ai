"""Procedural assessment dialogue and grounded post-assessment narration."""
import asyncio
import json
from pathlib import Path
import re
from typing import Literal

from pydantic import Field

from ..diagnostics import report
from ..knowledge.graph import Schema
from . import tutor

COPY = json.loads(Path(__file__).with_name("assessment.json").read_bytes())


class Request(Schema):
    session: int = Field(ge=1)
    language: Literal["ru","en","de"]
    event: Literal["intro","help","completion","results"]
    topic: Literal["time","pause","input","task"] = "task"
    question: str = Field(default="",max_length=240)


def procedural(command, state):
    words = command.question.casefold()
    topic = command.topic
    if words:
        patterns = {
            "time":r"minute|time|long|sekund|dauer|zeit|minut|минут|времен|сколько.*ост",
            "pause":r"pause|break|resume|finish|stop|weiter|abbruch|paus|перерыв|пауз|законч|продолж",
            "input":r"typing|type|enter|submit|answer box|eingeb|tipp|absend|поле|ввест|печат|отправ",
        }
        topic = next((name for name,pattern in patterns.items() if re.search(pattern,words)),"task")
    copy = COPY[command.language]
    minutes = (state.get("budget") or 0)//60
    key = {"intro":"intro","completion":"completed"}.get(command.event,topic)
    return copy[key].format(minutes=minutes,limit=state["limit"],
        length=copy["timed"].format(minutes=minutes) if minutes else copy["limited"].format(limit=state["limit"]))


async def converse(manager,state,language,text):
    """Classify an assessment request without sending answer keys or trusting math advice."""
    request = Request(session=state["session_id"],event="help",language=language,question=text)
    copy = COPY[language]
    ones = re.search(
        {"ru":r"складыва\w*\s+(?:разряд\s+)?единиц\w*", "en":r"\badd(?:ing|ed)?\s+(?:the\s+)?ones\b",
         "de":r"\b(?:addier\w*\s+(?:die\s+)?einer|einer\s+addier\w*)\b"}[language],text,re.IGNORECASE)
    if ones:
        # Acknowledge the learner's observed approach without validating it or
        # giving any mathematical direction during an independent assessment.
        close = "continue"
        mode = "fallback"
        if manager.enabled:
            try:
                async with manager.lease() as provider, asyncio.timeout(25):
                    raw = await tutor.completion(provider,
                        "A learner described adding the ones during an independent assessment. "
                        "Choose how to acknowledge this without judging the method. "
                        "Use record to invite writing that thought down, or continue to invite submitting independently.",
                        dict(language=language,observed_method="adding the ones",request=text),
                        {"follow_up":{"type":"string","enum":["record","continue"]}})
                output = json.loads(raw)
                if output not in ({"follow_up":"record"},{"follow_up":"continue"}):
                    raise ValueError("Invalid reasoning follow-up")
                close = output["follow_up"]
                mode = "local_grounded"
            except (OSError,ValueError,TypeError,RuntimeError,TimeoutError,KeyError,asyncio.IncompleteReadError):
                pass
        return dict(text=copy["ones"]+" "+copy["reasoning_"+close],mode=mode)
    if not manager.enabled:
        return dict(text=procedural(request,state),mode="fallback")
    choices = ("time","pause","input","repeat","reasoning","task")
    prompt = (state.get("question") or {}).get("translations",{}).get(language,{}).get("prompt","")
    try:
        async with manager.lease() as provider, asyncio.timeout(25):
            output = await tutor.completion(provider,
                "Classify the learner's request during independent assessment. "
                "Use reasoning when the learner describes a calculation or a way of thinking. "
                "Use repeat when they ask to read the task again. Use task when asked for mathematical help "
                "or the answer. Only choose time, pause or input for explicit questions about those controls. "
                "'First' can describe a mathematical step. Return only the topic.",
                dict(language=language,public_task=prompt,request=text),
                {"topic":{"type":"string","enum":list(choices)}})
        value = json.loads(output)
        if not isinstance(value,dict) or set(value)!={"topic"} or value["topic"] not in choices:
            raise ValueError("Invalid assessment interaction")
        topic = value["topic"]
        if topic=="repeat" and prompt:
            response = copy["repeat"].format(task=prompt)
        elif topic=="reasoning":
            response = copy["reasoning"]
        else:
            request.question = ""
            request.topic = topic if topic in ("time","pause","input") else "task"
            response = procedural(request,state)
        return dict(text=response,mode="local_grounded")
    except (OSError,ValueError,TypeError,RuntimeError,TimeoutError,KeyError,asyncio.IncompleteReadError):
        return dict(text=procedural(request,state),mode="fallback")


def facts(profile, language):
    choices = {"coverage":COPY[language]["coverage"].format(assessed=profile["assessed"],total=profile["total"])}
    for skill,data in profile["skills"].items():
        if data["status"] in ("strength","possible_gap"):
            choices[skill] = COPY[language][data["status"]].format(label=data["label"][language])
    return choices


def model_context(profile, language):
    return dict(version=1, language=language, assessed=profile["assessed"], total=profile["total"],
        tracks=profile["tracks"], programme=profile["programme"]["days"][0],
        competencies={skill:{**{key:data[key] for key in ("track","status","count","confidence","level",
                        "levels","assisted","strategies")},"label":data["label"][language]}
                      for skill,data in profile["skills"].items() if data["count"]},
        unassessed=[skill for skill,data in profile["skills"].items() if not data["count"]])


async def narrate(manager, profile, language):
    copy = COPY[language]
    options = facts(profile,language)
    mode = "deterministic"
    # The model interprets what to foreground. Only the server can verbalize a claim,
    # and every referenced ID must come from this learner's verified profile.
    focus = next((s for s in options if s!="coverage"),"coverage")
    framing = "next"
    if manager.enabled and profile["attempts"]:
        options_schema = {"focus":{"enum":list(options)},"framing":{"enum":["next","curious","steady"]}}
        try:
            async with manager.lease() as provider, asyncio.timeout(45):
                raw = await tutor.completion(provider,
                    "You are a supportive mathematics tutor. Interpret this verified learner profile. "
                    "Choose the strongest evidence worth mentioning to this learner and the appropriate "
                    "framing for the next lesson. Pick only from the provided schema. "
                    "If evidence is insufficient, choose coverage. Never infer abilities beyond the data.",
                    model_context(profile,language),options_schema)
            selected = json.loads(raw)
            if (not isinstance(selected,dict) or set(selected)!={"focus","framing"}
                    or selected["focus"] not in options or selected["framing"] not in ("next","curious","steady")):
                raise ValueError("Invalid profile narration")
            focus,framing = selected["focus"],selected["framing"]
            mode = "local_grounded"
        except (RuntimeError, ValueError, TimeoutError, OSError, TypeError):
            pass
    first = profile["programme"]["days"][0]["label"][language]
    content = [options["coverage"]]
    if focus!="coverage":
        content.append(options[focus])
    content.append(copy[framing].format(label=first))
    return dict(text=" ".join(content),mode=mode,focus=focus)
