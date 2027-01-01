"""Server-owned guided announcements and bounded checks of observed reasoning."""
import json
import re
from typing import Literal

from pydantic import Field

from . import grounding as g
from .spoken_math import normalize
from ..installation import ROOT
from ..exercises import store
from ..exercises.validation import expression
from ..knowledge.graph import Identifier, Schema
from ..pedagogy import lessons

COPY=json.loads((ROOT/"frontend/src/i18n/guided.json").read_bytes())


class Announcement(Schema):
    lesson:int=0
    revision:int=0
    training:Identifier|None=None
    language:Literal["ru","en","de"]
    event:Literal["intro","result","summary"]
    transition:bool=False
    completed:list[Identifier]=Field(default_factory=list,max_length=24)


def training_state(sessions, identifier, language):
    with sessions.connection() as db:
        row=db.execute("""SELECT p.hints,p.correct FROM practice_evidence p
            JOIN exercise_items e ON p.exercise_id=e.id
            WHERE p.exercise_id=? AND e.source='training'""",(identifier,)).fetchone()
        if row is None:
            raise lessons.InvalidAction()
        item=store.load(db,identifier)
    competency=sessions.engine.skills[item.skill]
    return dict(lesson=0,revision=0,status="active",index=0,task=identifier,hints=row["hints"],
        plan=[dict(skill=item.skill)],skills={item.skill:dict(labels=competency.labels.model_dump(),
            goals=competency.objective.model_dump(),progress=None)},
        question=item.public(row["hints"]),result=None if row["correct"] is None else dict(correct=bool(row["correct"])))


def announce(sessions, manager, cmd):
    t=COPY[cmd.language]
    state=training_state(sessions,cmd.training,cmd.language) if cmd.training else lessons.run(sessions)
    if not cmd.training and (state.get("lesson"),state.get("revision"))!=(cmd.lesson,cmd.revision):
        raise lessons.InvalidAction()
    if cmd.event=="intro":
        if state["status"]!="active":raise lessons.InvalidAction()
        q=state.get("question")
        topic=(q["translations"][cmd.language]["prompt"] if q else
            state["skills"][state["plan"][state["index"]]["skill"]]["goals"][cmd.language])
        message=f'{t["transition" if cmd.transition else "intro"]} {topic} {t["invite"]}'
    elif cmd.event=="result":
        result=state.get("result")
        if not result:raise lessons.InvalidAction()
        message=t["correct" if result["correct"] else "check"]
    else:
        if cmd.training:
            with sessions.connection() as db:
                rows=[db.execute("""SELECT p.correct,p.hints FROM practice_evidence p
                    JOIN exercise_items e ON p.exercise_id=e.id WHERE p.exercise_id=?
                    AND p.correct IS NOT NULL AND e.source='training'""",(identifier,)).fetchone()
                    for identifier in dict.fromkeys(cmd.completed)]
            rows=[row for row in rows if row]
            summary=dict(attempted=len(rows),independent=sum(row["correct"] and not row["hints"] for row in rows),
                         assisted=sum(row["correct"] and bool(row["hints"]) for row in rows))
        else:
            summary=state.get("summary",dict(attempted=0,independent=0,assisted=0))
        message=t["summary"].format(**summary)
    return dict(text=message,voice=manager.voice.issue(message,cmd.language),language=cmd.language)


def observed_addition(item, question, previous, lang):
    """Recognize only a complete small addition claim about this task's ones."""
    values=(item.render.get("visual") or {}).get("values",[])
    if item.skill!="add" or len(values)!=2:return None
    ones=sorted(x%10 for x in values)
    expected=sum(ones)
    segments=re.split(r"[.!?;]",question.lower())[:5]
    prefixes=r"^(?:so |then |first |i added |i add |i got |i |сначала |потом |я сложил[а]? |я |zuerst |dann |ich addiere |ich )+"
    separators=r"\b(?:and got|and get|is|makes|gives|получилось|получается|будет|ist gleich|ist|ergibt|und bekomme)\b"
    for sentence in segments:
        candidate=re.sub(prefixes,"",sentence.strip())
        candidate=re.sub(separators,"=",candidate)
        claim=normalize(candidate,lang)
        match=re.fullmatch(r"(\d{1,2})\+(\d{1,2})=(\d{1,2})",claim or "")
        if not match:continue
        a,b,stated=map(int,match.groups())
        if sorted([a,b])!=ones:continue
        if stated!=expected:
            return dict(text=g.tr(lang,
                f"Проверь сумму единиц: {a} + {b}. Можно начать с большего числа и досчитать.",
                f"Check the ones: {a} + {b}. Start with the larger number and count on.",
                f"Prüfe die Einer: {a} + {b}. Zähle von der größeren Zahl aus weiter."),
                focus=g.tr(lang,"Спроси как пересчитать единицы.","Ask how to recount the ones.","Frage nach dem Nachzählen der Einer."))
        return dict(text=g.tr(lang,
            f"Да, {a} + {b} = {expected}. Раздели сумму единиц на десяток и оставшиеся единицы.",
            f"Yes, {a} + {b} = {expected}. Split the ones into a ten and the remaining ones.",
            f"Ja, {a} + {b} = {expected}. Teile die Einer in einen Zehner und die übrigen Einer."),
            focus=g.tr(lang,"Спроси, куда записать оставшиеся единицы.","Ask what stays in the ones column.","Frage, was an der Einerstelle bleibt."))
    carry=re.search(r"carry|regroup|перенос|размен|übertrag|bündel",question.lower())
    if carry and expected>=10 and any(re.search(rf"=\s*{expected}\b",reply) for _,reply in previous):
        return dict(text=g.tr(lang,
            f"Из {expected} единиц можно собрать один десяток. Он идёт в разряд десятков.",
            f"You can regroup {expected} ones as one ten and the leftover ones. The new ten goes in the tens column.",
            f"Aus {expected} Einern kannst du einen Zehner bündeln. Er kommt an die Zehnerstelle."),
            focus=g.tr(lang,"Спроси, что остаётся в разряде единиц.","Ask what remains in the ones column.","Frage, was an der Einerstelle bleibt."))
    return None


def observed_step(item, question, lang):
    if not item.intermediate:
        return None
    pattern = g.tr(lang,r"^(?:на промежуточном шаге|сначала) (?:я )?(?:получил[а]?|получилось) (.+)$",
        r"^(?:my intermediate step is|first i got) (.+)$",
        r"^(?:mein zwischenschritt ist|zuerst bekomme ich) (.+)$")
    match = re.match(pattern,question.strip(),re.IGNORECASE)
    if not match:
        return None
    raw = match[1].strip().rstrip(".!?")
    value = normalize(raw,lang) or raw
    try:
        correct = expression(value)==expression(item.intermediate)
    except (ValueError,ArithmeticError):
        return None
    text = (g.tr(lang,"Этот промежуточный шаг верен. Теперь свяжи его с тем, что нужно найти.",
        "That intermediate step is correct. Now connect it to what the problem asks for.",
        "Dieser Zwischenschritt stimmt. Verbinde ihn jetzt mit dem, was gesucht ist.") if correct else
        g.tr(lang,"Проверь, какое действие нужно выполнить на этом шаге.",
        "Check which operation belongs in that intermediate step.",
        "Prüfe, welche Rechenoperation in diesen Zwischenschritt gehört."))
    return dict(text=text,focus=g.tr(lang,"Спроси о следующем шаге, не называя результат.",
        "Ask about the next step without giving the result.","Frage nach dem nächsten Schritt, ohne das Ergebnis zu nennen."))
