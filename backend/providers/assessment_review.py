"""Pedagogical dialogue over one immutable, already graded assessment item."""
import asyncio
import re
import time

from ..diagnostics import completed
from ..exercises import store
from ..pedagogy.lessons import InvalidAction
from . import grounding as g, review, tutor
from .spoken_math import normalize


def start(rows,language):
    selected = completed.preferred(rows)
    if not selected:
        return g.tr(language,"Можно обсудить план обучения или сразу начать урок.",
                    "We can talk about your plan or start the lesson.",
                    "Wir können deinen Lernplan besprechen oder mit der Lektion anfangen.")
    item = selected["translations"].get(language)
    if not item:
        return ""
    counts = dict(right=sum(r["correct"] for r in rows),wrong=sum(not r["correct"] for r in rows),
                  helped=sum(r["assisted"] for r in rows))
    return g.tr(language,
        "Верных ответов: {right}, неверных: {wrong}. Ответов с помощью: {helped}. Вернёмся к заданию: {task} Как ты начал решать его?",
        "Correct answers: {right}; incorrect: {wrong}. Answers with help: {helped}. Let’s revisit: {task} How did you start?",
        "Richtig: {right}, noch nicht richtig: {wrong}. Mit Hilfe: {helped}. Schauen wir noch einmal auf diese Aufgabe: {task} Wie hast du angefangen?"
    ).format(task=item["prompt"].rstrip() + ("" if item["prompt"].rstrip().endswith((".","?","!")) else "."),**counts)


def prepare(sessions,command,assessment_id):
    lang = g.language(command.text,command.language)
    with sessions.connection() as db:
        rows = completed.items(db,sessions.engine,assessment_id)
        item = (next((r for r in rows if r["id"]==command.activity.review),None)
                if command.activity.review else completed.preferred(rows))
        if not item:
            raise InvalidAction()
        values = item["translations"].get(lang)
        if not values:
            raise InvalidAction()
        key = f'review:{assessment_id}:{item["id"]}'
        past = db.execute("""SELECT question,reply FROM tutor_session_log
            WHERE session=? AND kind=? ORDER BY id DESC LIMIT 3""",(command.session,key)).fetchall()
        dialogue = [[r["question"][:150],r["reply"][:360]] for r in reversed(past)]
        raw = db.execute("SELECT question_id FROM diagnostic_evidence WHERE id=? AND session_id=?",
                         (item["id"],assessment_id)).fetchone()
        task = store.load(db,raw[0])
    skill = item["skill"]
    objective = sessions.engine.skills[skill].objective.model_dump()[lang]
    expected = values["solutions"]
    steps = values["steps"]
    answer = values["submitted"]
    results = " / ".join(expected)
    verified = " ".join(step.rstrip(". ")+"." for step in steps)
    worked = verified if results in verified else verified+" "+g.tr(lang,
        "Ответ: "+results+".","Answer: "+results+".","Ergebnis: "+results+".")
    compare = ""
    if not item["correct"] and answer and re.fullmatch(r"[+-]?[0-9]{1,9}",answer):
        compare = g.tr(lang,f"В диагностике ты записал {answer}. ",f"Your assessment answer was {answer}. ",
                        f"Bei der Überprüfung hast du {answer} eingetragen. ")
    alternative = worked
    check = g.tr(lang,"Попробуй объяснить, чем можно проверить этот способ.",
                    "Try explaining how you could check that method.",
                    "Erkläre, wie du diesen Lösungsweg prüfen könntest.")
    check_prompt = ""
    if task and skill=="add":
        a,b = task.render["visual"]["values"]
        u,v = a%10,b%10
        tens = a-u+b-v
        verified = g.tr(lang,
            f"Сложим единицы: {u} + {v} = {u+v}. Сумма остальных разрядов — {tens}. Вместе: {tens} + {u+v} = {a+b}.",
            f"Add the ones: {u} + {v} = {u+v}. The other place values sum to {tens}. Together: {tens} + {u+v} = {a+b}.",
            f"Addiere die Einer: {u} + {v} = {u+v}. Die übrigen Stellen ergeben zusammen {tens}. Insgesamt: {tens} + {u+v} = {a+b}.")
        worked = verified
        if task.mistakes.get(answer)=="carry" and u+v>=10:
            verified += " "+g.tr(lang,"Разница ровно в десяток. Возможно, он потерялся при переносе.",
                                 "The difference is exactly one ten. A regrouped ten may have been left out.",
                                 "Die Differenz ist genau ein Zehner. Vielleicht fehlt der übertragene Zehner.")
        shift = 10-b%10
        alternative = g.tr(lang,
            f"Можно округлить второе слагаемое вверх: {a} + {b+shift} = {a+b+shift}. Затем вычтем лишнее: {a+b+shift} − {shift} = {a+b}.",
            f"Round the second addend up: {a} + {b+shift} = {a+b+shift}. Then subtract what you added: {a+b+shift} − {shift} = {a+b}.",
            f"Runde den zweiten Summanden auf: {a} + {b+shift} = {a+b+shift}. Ziehe dann den Überschuss ab: {a+b+shift} − {shift} = {a+b}.")
        check_prompt = "28 + 17"
        check = g.tr(lang,f"Проверим на новом примере: {check_prompt}. Расскажи, как учтёшь перенос.",
                       f"Try another one: {check_prompt}. Explain how you will handle regrouping.",
                       f"Probiere es mit {check_prompt}. Erkläre, wie du den Übertrag berücksichtigst.")
        if dialogue and check_prompt in dialogue[-1][1]:
            candidate = re.fullmatch(r"(?:получилось |ответ |i got |the answer is |ich bekomme |ergebnis )?(.+)",
                                     command.text.strip().rstrip(".!?").lower())
            spoken = normalize(candidate[1],lang) if candidate else None
            if spoken and re.fullmatch(r"[+-]?[0-9]{1,8}",spoken):
                check = (g.tr(lang,"Да, 28 + 17 = 45.","Yes, 28 + 17 = 45.","Ja, 28 + 17 = 45.")
                         if int(spoken)==28+17 else
                         g.tr(lang,"Проверь сумму единиц и перенос.", "Check the ones and the regrouping.",
                              "Überprüfe die Einer und den Übertrag."))
    content = dict(highlight_mistake=compare+verified,verified_solution=worked,
                   change_teaching_strategy=alternative,ask_guiding_question=check)
    if item["correct"]:
        content["highlight_mistake"]=worked
    visual = task.public(support=True).get("visual") if task else None
    if visual:
        content["request_visualization"] = g.tr(lang,"Сравним с моделью.","Let’s compare with the model.",
                                               "Schauen wir auf das Modell.")
    text = command.text.casefold()
    if command.intent=="request_visualization" and visual:
        action = "request_visualization"
    elif command.intent=="change_teaching_strategy" or re.search(
            r"по.другому|иначе|другой способ|another (way|explanation)|differently|anders|andere[ns]? (weg|methode)",text):
        action = "change_teaching_strategy"
    elif re.search(r"провер|попробую|дай пример|check me|test me|another problem|prüf|eine neue aufgabe",text) or (
            check_prompt and dialogue and check_prompt in dialogue[-1][1]):
        action = "ask_guiding_question"
    elif item["correct"]:
        action = "verified_solution"
    else:
        action = "highlight_mistake"
    coping = g.tr(lang,"Как ты проверяешь каждый шаг?", "How would you check each step?",
                   "Wie würdest du jeden Schritt überprüfen?")
    comp = sessions.engine.skills[skill]
    tc = g.TeachingContext(exercise_id=raw[0],skill=skill,problem=values["prompt"],parameters={},
        answers=expected,solution_steps=steps,submitted=answer,submitted_steps=[],
        difference_expected_minus_submitted=None,possible_misconceptions=[],strategies=comp.strategies,
        analogies=[],analogy=None,prerequisites=comp.prerequisites,hint_stage=0,hint_limit=0,
        language=lang,dialogue=dialogue,follow_up=bool(dialogue),alternative=action=="change_teaching_strategy",facts={})
    descriptions = {
        "highlight_mistake": "Compare the submitted result with the verified steps, phrasing a likely misconception tentatively.",
        "change_teaching_strategy": "Introduce an independently verified different method for this task.",
        "ask_guiding_question": "Offer a checked new exercise or a specific way for the learner to check their thinking.",
        "verified_solution": "Explain the steps that match the already graded exercise.",
        "request_visualization": "Invite the learner to look at the verified visual.",
    }
    if skill=="add":
        descriptions.update(highlight_mistake="Start from the learner's addition of the ones. The explanation shows where "
            "the new ten comes from and where it goes.",change_teaching_strategy="Respond to the request for another method "
            "with rounding and compensating for the extra amount.",ask_guiding_question="Invite the learner to try the new "
            "addition problem in the anchor and explain a step about the tens or ones.")
    plan = dict(teaching=tc,content=content,visual=visual,skill=skill,phase="completed_assessment_review",
        anchor_description=descriptions[action],
        context=dict(attempted=True,question=command.text,objective=objective),
        reasoning=dict(focus=descriptions[action]),
        choices=dict(action=[action],opening=[""],question=[coping]))
    return plan,key


async def discuss(sessions,manager,command,assessment_id):
    plan,key = prepare(sessions,command,assessment_id)
    started = time.monotonic()
    trace = dict(repairs=0,reasons=[],reviews=0)
    try:
        move,action = await tutor.select(manager,plan,trace)
        mode = "local"
    except (OSError,ValueError,RuntimeError,KeyError,TimeoutError,asyncio.IncompleteReadError):
        if not trace["reasons"]:
            trace["reasons"].append("provider")
        move,action = tutor.fallback(plan)
        mode = "fallback"
    text = " ".join(filter(None,(move.acknowledgement,plan["content"][move.action],move.question)))
    return dict(text=text,language=plan["teaching"].language,mode=mode,kind=key,
                action=move.action,visual=tutor.show(action.visual) if action and action.visual else None,
                metrics=dict(repairs=trace["repairs"],reasons=trace["reasons"],
                             elapsed=round((time.monotonic()-started)*1000)))

