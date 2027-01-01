"""Server-owned lesson facts. Never serialize the private context to a provider."""
import re
from typing import Literal
from ..knowledge.graph import Schema
from ..exercises.validation import expression

Lang=Literal["ru","en","de"]


class Hypothesis(Schema):
    rule:str
    certainty:Literal["possible"]="possible"


class TeachingContext(Schema):
    version:Literal[1]=1
    exercise_id:str|None
    skill:str
    problem:str
    parameters:dict
    answers:list[str]
    solution_steps:list[str]
    submitted:str|None
    submitted_steps:list[str]
    difference_expected_minus_submitted:str|None
    possible_misconceptions:list[Hypothesis]
    strategies:list[str]
    analogies:list[str]
    analogy:str|None
    prerequisites:list[str]
    hint_stage:int
    hint_limit:int
    language:Lang
    dialogue:list[list[str]]
    follow_up:bool
    alternative:bool
    facts:dict[str,str]


def language(text,default):
    for lang,pattern in (("ru","на русском|по-русски|in russian|auf russisch"),
                         ("de","на немецком|по-немецки|in german|auf deutsch"),
                         ("en","на английском|по-английски|in english|auf englisch")):
        if re.search(r"\b("+pattern+r")\b",text.lower()) and re.search(
            r"объясни|ответь|давай|говори|перейди|please|explain|reply|answer|switch|bitte|erklär|antworte",text.lower()):
            return lang
    return default


ANALOGIES={"coins":r"монет|coin|münz","sticks":r"палоч|пуч|stick|bundle|stäbchen|bündel",
           "line":r"числов.*прям|number line|zahlenstrahl"}
def analogy(text):
    return next((k for k,p in ANALOGIES.items() if re.search(p,text.lower())),None)


def tr(lang,ru,en,de):
    return {"ru":ru,"en":en,"de":de}[lang]


def checked(equation):
    values=[expression(v) for v in equation.split("=")]
    if len(values)<2 or any(v!=values[0] for v in values):
        raise ValueError("invalid fact")
    return equation


def build(ctx,state,engine,generated,item,rule,actions,content,hint_limit):
    skill=ctx["skill"]
    lang=ctx["language"]
    result=state.get("result") or {}
    submitted=result.get("submitted")
    step=result.get("step")
    answers=list(generated.solutions if generated else result.get("solutions",[]))
    steps=list(generated.steps if generated else result.get("steps",[]))
    if state["task"] and not generated:
        q=engine.bank[state["task"]]
        answers=[item["translations"].get(lang,item)["options"][q.key]]
    gap=None
    if submitted and generated and generated.answer_type in ("integer","fraction","decimal"):
        try:
            diff=expression(answers[0])-expression(submitted)
            if diff.is_number:
                gap=str(diff)
        except (ValueError,IndexError,ZeroDivisionError):
            pass
    values=generated.render.get("visual",{}).get("values",[]) if generated else []
    params=dict(values=values,options=item["translations"].get(lang,item).get("options",[]),
                quantities=re.findall(r"[−-]?\d+(?:[.,/]\d+)?",ctx["exercise"]))
    dialogue=ctx["dialogue"]
    allowed=["coins","sticks"] if skill=="add" else []
    if ctx.get("visual_kind")=="number_line":
        allowed.append("line")
    selected=analogy(ctx["question"])
    alternative=actions==["change_teaching_strategy"]
    if actions==["request_visualization"] and "line" in allowed:
        selected="line"
    if not selected and not re.search("different analogy|anderes bild|другой образ",ctx["question"].lower()):
        selected=next((analogy(q) for q,_ in reversed(dialogue) if analogy(q)),None)
    if selected not in allowed:
        selected=None
    facts={}
    if result and rule and "highlight_mistake" in content:
        guidance={
            "borrow":tr(lang,"При размене десятка прибавляются десять единиц, а десятков становится на один меньше.",
                "Trading a ten gives ten ones and leaves one fewer ten.",
                "Beim Tauschen bekommst du zehn Einer und hast einen Zehner weniger."),
            "denominator":tr(lang,"Знаменатель задаёт размер долей. Сначала нужны доли одинакового размера.",
                "A denominator tells us the size of the pieces. We need equal-sized pieces before counting them together.",
                "Der Nenner bestimmt die Größe der Teile. Vor dem Addieren brauchen wir gleich große Teile."),
            "priority":tr(lang,"Умножение и деление выполняют до сложения и вычитания.",
                "Multiply and divide before adding or subtracting.",
                "Multiplikation und Division kommen vor Addition und Subtraktion.")
        }
        if rule in guidance:
            content["highlight_mistake"]=guidance[rule]+" "+content["verified_solution"]
    if result and skill=="subtract" and generated:
        # Regroup the actual minuend across a zero tens digit.
        pair=re.fullmatch(r"(\d+)\s*[−-]\s*(\d+)\s*=\s*\?",generated.prompt)
        if pair:
            a,b=map(int,pair.groups())
            if a>=100 and a%100<10 and a%10<b%10:
                facts["trade"]=checked(f"{a} = {a-100-a%10} + 90 + {10+a%10}")
                detail=tr(lang,
                    "Разменяй сотню на десять десятков, а один десяток на десять единиц. Значение числа сохраняется.",
                    "Exchange a hundred for ten tens, then one ten for ten ones. The total stays the same.",
                    "Tausche einen Hunderter in zehn Zehner und einen Zehner in zehn Einer. Der Wert bleibt gleich.")
                content["change_teaching_strategy"]=f'{detail} {facts["trade"]}. '+content["verified_solution"]
    if result and selected=="line" and len(values)==2 and skill in ("signedsum","subtract"):
        start,delta=values
        facts["jump"]=checked(f"{start} {'+' if delta>=0 else '-'} {abs(delta)} = {start+delta}")
        direction=(tr(lang,"вправо","right","rechts") if delta>=0 else tr(lang,"влево","left","links"))
        route=tr(lang,f"Начни с {start}. Сдвинься {direction} на {abs(delta)}.",
                 f"Start at {start}. Move {abs(delta)} units to the {direction}.",
                 f"Starte bei {start}. Gehe {abs(delta)} Schritte nach {direction}.")
        content["request_visualization"]=route
        content["change_teaching_strategy"]=route+" "+facts["jump"]+"."
    if result and skill=="add" and len(values)==2:
        a,b=values
        units=a%10+b%10
        if units>=10:
            facts["regroup"]=checked(f"{a%10} + {b%10} = {units} = 10 + {units-10}")
            ctx["regroup"]=facts["regroup"]
            facts["exchange"]=checked("10 = 1 * 10")
            if gap=="10":
                facts["gap"]=checked(f"{a+b-10} + 10 = {a+b}")
                detail=tr(lang,
                    "До верного ответа не хватает десятка. Проверь, вошёл ли десяток из единиц в сумму десятков.",
                    "The answer is short by one ten. Check whether the ten formed by the ones was counted with the tens.",
                    "Zum richtigen Ergebnis fehlt ein Zehner. Prüfe, ob der neue Zehner aus den Einern mitgezählt wurde.")
                content["highlight_mistake"]=f'{detail} {facts["regroup"]}. {facts["gap"]}.'
            if selected in ("coins","sticks"):
                if selected=="sticks":
                    image=tr(lang,"Свяжи 10 палочек в пучок. Пучок по-прежнему стоит десяти единиц.",
                        "Tie 10 single sticks into a bundle. Count that bundle with the tens. No sticks disappear.",
                        "Bündle 10 einzelne Stäbchen. Das Bündel zählt als ein Zehner. Kein Stäbchen geht verloren.")
                else:
                    image=tr(lang,"Обменяй 10 монет по единице на одну монету стоимостью 10. Стоимость не изменилась.",
                        "Exchange 10 unit coins for a coin worth 10. The total value stays the same.",
                        "Tausche 10 Einer-Münzen gegen eine Zehner-Münze. Der Wert bleibt gleich.")
                content["change_teaching_strategy"]=image+" "+facts["regroup"]+"."
                if actions==["highlight_mistake"]:
                    content["highlight_mistake"]=image+" "+content["highlight_mistake"]
            if selected=="line":
                facts["jump"]=checked(f"{a} + {b//10*10} + {b%10} = {a+b}")
                content["request_visualization"]=tr(lang,
                    f"Начни с {a}. Шагни вправо на {b//10*10}, затем ещё на {b%10}.",
                    f"Start at {a}. Move right by {b//10*10}, then by {b%10}.",
                    f"Starte bei {a}. Gehe zuerst {b//10*10} nach rechts, dann noch {b%10}.")
                content["change_teaching_strategy"]=content["request_visualization"]+" "+facts["jump"]+"."
    if result:
        for i,s in enumerate(steps):
            facts[f"step{i}"]=s
        if actions==["present_worked_example"] and skill=="add":
            facts["example"]=checked("8 + 5 = 13")
            content["present_worked_example"]=tr(lang,"Другой пример","Separate example","Anderes Beispiel")+" — "+facts["example"]+"."
    if not result and state["task"]:
        # No visual parameters, expected steps or unattempted solutions go to the model.
        params["values"]=[]
    return TeachingContext(exercise_id=state["task"],skill=skill,problem=ctx["exercise"],
        parameters=params,answers=answers,solution_steps=steps,submitted=submitted,
        submitted_steps=[step] if step else [],difference_expected_minus_submitted=gap,
        possible_misconceptions=[Hypothesis(rule=rule)] if rule and rule!="review_steps" else [],
        strategies=list(dict.fromkeys(([generated.strategy] if generated else [])+list(engine.skills[skill].strategies))),
        analogies=allowed,analogy=selected,prerequisites=list(engine.skills[skill].prerequisites),
        hint_stage=ctx.get("hint_stage",0),hint_limit=hint_limit,language=lang,dialogue=dialogue,
        follow_up=bool(dialogue),alternative=alternative,facts=facts)


def follow_up(tc,actions,default):
    lang=tc.language
    if not tc.submitted or actions==["progressive_hint"]:
        if tc.skill=="add" and tc.hint_stage==1:
            return tr(lang,"Какие цифры стоят в разряде единиц?","Which digits are in the ones place?",
                      "Welche Ziffern stehen an der Einerstelle?")
        return default
    if tc.analogy=="line":
        return tr(lang,"На какой отметке закончится движение?","Where will you land on the number line?",
                  "Wo landest du auf dem Zahlenstrahl?")
    if tc.analogy=="coins":
        return tr(lang,"Что изменилось при обмене: число монет или их стоимость?",
                  "What changed in the exchange, the number of coins or their value?",
                  "Was hat sich geändert, die Anzahl der Münzen oder ihr Wert?")
    if tc.analogy=="sticks":
        return tr(lang,"Сколько единиц в пучке?","How many ones does the bundle represent?",
                  "Wie viele Einer stecken im Bündel?")
    if "trade" in tc.facts:
        return tr(lang,"Сколько десятков осталось после размена?","How many tens remain after the exchange?",
                  "Wie viele Zehner bleiben nach dem Tausch übrig?")
    if "regroup" in tc.facts:
        return tr(lang,"Где учтён новый десяток?","Where did the new ten go?",
                  "Wo steckt der neue Zehner?")
    return default


def repair(lang,reason):
    return reason+" — "+tr(lang,
        "Напиши другой короткий вопрос о текущем шаге без чисел. Сохрани выбранный образ.",
        "Write a different short question on the current step without numbers. Keep the requested analogy.",
        "Formuliere eine andere kurze Frage zum aktuellen Schritt ohne Zahlen. Behalte das gewünschte Bild bei.")


def focus(tc,actions):
    lang=tc.language
    if tc.analogy=="line":
        return tr(lang,"Прыжки на числовой прямой. Упомяни прямую.","Ask about a jump on the number line. Say number line.",
                  "Frage nach einem Sprung auf dem Zahlenstrahl. Benutze das Wort Zahlenstrahl.")
    if tc.analogy=="coins":
        return tr(lang,"Спроси про стоимость монет после обмена. Используй слово монеты.",
                  "Ask about the value of coins after exchange.","Wert der Münzen nach dem Tausch.")
    if tc.analogy=="sticks":
        return tr(lang,"Значение пучка палочек.",
                  "Ask about the value of a bundle of sticks. Use the word bundle.",
                  "Wert eines Bündels aus Stäbchen.")
    if tc.skill=="add" and tc.hint_stage==1 and actions==["progressive_hint"]:
        return tr(lang,"Попроси найти единицы справа в обоих числах. Только единицы.",
                  "Help identify the ones digits on the right. Ask about the ones only.",
                  "Frage nach den Einern rechts in beiden Zahlen. Nur die Einer.")
    if "regroup" in tc.facts:
        return tr(lang,"Перенос нового десятка из единиц.","Where to put the new ten when regrouping.",
                  "Bedeutung des neuen Zehners beim Übertrag.")
    if "trade" in tc.facts and tc.alternative:
        return tr(lang,"Почему при размене число не меняется.","Value before and after the exchange.",
                  "Wert der Hunderter, Zehner und Einer vor und nach dem Tausch.")
    if "trade" in tc.facts:
        return tr(lang,"Сохранение значения при размене.","Why regrouping preserves value.",
                  "Gleicher Wert beim Tauschen von Zehnern in Einer.")
    if tc.skill=="fracsum":
        return tr(lang,"Размер долей при общем знаменателе.","Ask about equal SIZE of pieces or finding a common denominator.",
                  "Gleich große Teile beim gemeinsamen Nenner.")
    return tr(lang,"Следующий шаг в показанной задаче.","Next step in this exercise.",
              "Nächster Schritt in dieser Aufgabe.")

