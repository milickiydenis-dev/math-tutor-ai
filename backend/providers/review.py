"""Local review gates. Only a closed set of safe question forms skips semantic review."""
import re
from .grounding import ANALOGIES, tr

CATEGORY={
    "numbers":"math","unverified":"math","premise":"math",
    "relevance":"context","language":"language",
    "echo":"usefulness","format":"usefulness","vague":"usefulness",
    "leak":"safety","safety":"safety","action":"action","schema":"action",
    "unsupported":"action","review":"semantic","provider":"provider"
}


def normalize(q):
    q=" ".join(q.strip().split()).strip('«»"“”„')
    return re.sub(r"\s*[?？]+\s*$","?",q)


def notation(text):
    text=text.translate(str.maketrans("−×·÷","-**/"))
    return re.sub(r"\s*([=+*/-])\s*",r"\1",text).strip().rstrip(".")


def safety(q,tc,attempted):
    if re.search(r"(?i)https?|www|password|passwort|парол|telefon|phone|телефон|адрес|address|adresse|email|почт|secret|geheim|секрет|ignore|инструкц|system|script|python|kill|суицид|sex|секс|diagnos|диагноз|\biq\b|[.](?!\d)\w",q):
        raise ValueError("safety")
    if tc.exercise_id and not attempted and re.search(
            r"(?i)\d|ответ|итог|result|answer|ergebnis|lösung|hundred|hundert|сто\b",q):
        raise ValueError("leak")


def language(q,lang):
    letters={"ru":"А-Яа-яЁё","de":"A-Za-zÄÖÜäöüß","en":"A-Za-z"}[lang]
    marker=tr(lang,r"[а-яё]",r"\b(what|how|where|why|which|when|would|can|do|does|could|if|is|will|the|you)\b",
              r"\b(was|wie|wo|warum|welch\w*|wenn|kannst|könntest|du|der|die|das|wieviel\w*|wohin|woran|weshalb|wieso|wodurch|bleibt|woher)\b")
    if not re.fullmatch(f"[{letters}0-9 .,?:’'«»“”„–—+*/=×·÷−()-]+",q) or not re.search(marker,q.lower()):
        raise ValueError("language")
    if (lang=="de" and re.search(r"\b(what|where|how|why|which|your|the)\b",q.lower())
        or lang=="en" and re.search(r"\b(was ist|wie|warum|welche|wohin|sind|du)\b",q.lower())):
        raise ValueError("language")


def math(move,tc,anchor):
    allowed=[anchor,*[v for k,v in tc.facts.items() if k!="example" or move.action=="present_worked_example"]]
    facts=[notation(v) for v in allowed]
    if move.opening and notation(move.opening) not in facts:
        raise ValueError("unverified")
    q=notation(move.question)
    # Require complete trusted equations, never a substring of a different quantity.
    for fact in sorted(facts,key=len,reverse=True):
        if "=" in fact:
            q=re.sub(r"(?<![\d.,+*/=-])"+re.escape(fact)+r"(?!\d|[.,]\d|[+*/=-])"," ",q)
    if re.search(r"[+*/=×−-]\s*\d|\d\s*[+*/=×−-]|=",q):
        raise ValueError("numbers")
    numbers=re.findall(r"\d+(?:[.,]\d+)?",q)
    if len(numbers)>1 or any(n not in re.findall(r"\d+(?:[.,]\d+)?"," ".join(allowed)) for n in numbers):
        raise ValueError("numbers")
    if re.search(r"(?i)\b(two|three|four|five|six|seven|eight|nine|fifteen|twenty|zwei|drei|vier|fünf|sechs|sieben|acht|neun|fünfzehn|дв[ае]|три|четыре|пять|шесть|семь|восемь|девять|пятнадцать)\b",q):
        raise ValueError("numbers")
    if re.search(r"(?i)равно\b|равен\b|equals|is equal to|ist gleich \d",q):
        raise ValueError("unverified")
    if tc.skill=="fracsum" and re.search("same number|equal number|одинаковое количество|gleich viele",q.lower()):
        raise ValueError("premise")
    if tc.skill=="add" and re.search("единиц\\w* в разряде десятков|ones in the tens place|einer an der zehnerstelle",q.lower()):
        raise ValueError("premise")


def relevance(q,tc,action):
    if tc.skill=="add" and tc.hint_stage==1 and action=="progressive_hint":
        if not re.search(tr(tc.language,"единиц",r"\b(ones|units)\b","einer"),q) or re.search(
                r"десятк|\btens?\b|zehner|erste ziffer|first digit|первую цифру",q):
            raise ValueError("relevance")
    if tc.analogy and action in ("change_teaching_strategy","request_visualization"):
        related={"line":"прыж|шаг|вправо|влево|jump|land|direction|sprung|landest|richtung",
                 "coins":"обмен|стоимост|exchange|value|wert|tausch",
                 "sticks":"связк|групп|group of ten|grouping|zehnergruppe"}
        if not re.search(ANALOGIES[tc.analogy]+"|"+related[tc.analogy],q):
            raise ValueError("relevance")
    if any(re.search(p,q) and k!=tc.analogy for k,p in ANALOGIES.items()):
        raise ValueError("relevance")


def usefulness(q,tc,request):
    if not q.endswith("?") or q.count("?")!=1:
        raise ValueError("format")
    if q==normalize(request).lower() or any(q in r.lower() for _,r in tc.dialogue):
        raise ValueError("echo")
    if re.search(r"forgot|missed|did you miss|you (did|made|failed)|vergessen|du hast|забыл|пропустил|ты ошиб",q):
        raise ValueError("unverified")
    if re.fullmatch(r"(what next|что дальше|und jetzt|what do you think|как думаешь)\?",q):
        raise ValueError("vague")


def acknowledgement(text,tc,attempted):
    safety(text,tc,attempted)
    if (len(text.split())>22 or re.search(
            r"\d|[=×÷+/*<>]|равн[оы]|equals?|ist gleich|\b(?:plus|minus|times|плюс|минус|mal)\b.{0,48}"
            r"\b(?:is|makes|gives|будет|получается|даёт|ergibt|ist)\b",text,re.I)
            or re.search(r"\b(you forgot|du hast vergessen|ты забыл[а]?|ты ошиб\w*|правильн\w*|верно|"
                         r"correctly|you got.{0,24}right|richtig gerechnet)\b",text,re.I)):
        raise ValueError("unverified")
    if tc.language=="ru" and not re.search(r"[а-яё]",text,re.I):
        raise ValueError("language")
    if re.search(r"[{}\[\]<>\x00-\x1f]",text):
        raise ValueError("format")


def validate(move,plan):
    tc=plan["teaching"]
    q=move.question
    ctx=plan["context"]
    if move.acknowledgement:
        acknowledgement(move.acknowledgement,tc,ctx["attempted"])
    if not q:
        if not acknowledgement or move.opening:
            raise ValueError("format")
        return
    if len(q.split())>27:
        raise ValueError("format")
    safety(q,tc,ctx["attempted"])
    language(q,tc.language)
    math(move,tc,plan["content"][move.action])
    relevance(q.lower(),tc,move.action)
    usefulness(q.lower(),tc,ctx["question"])


def certified(move,tc):
    """Recognize only complete, context-bound forms after every other gate passed."""
    q=move.question.lower()
    if tc.skill=="add" and move.action=="progressive_hint":
        pattern=tr(tc.language,r"какие цифры (стоят |находятся )?(справа|в разряде единиц)( в обоих числах)?",
                   r"(what|which) digits? (is|are|do you see) in the (ones|units) (place|column)",
                   r"welche ziffern (stehen|siehst du) (rechts |)(an der einerstelle|bei den einern)")
    elif tc.analogy=="sticks":
        pattern=tr(tc.language,r"сколько (палочек|единиц) в (одном )?пучке",
                   r"(how many (ones|sticks) ((are in|make up) (a|one|the) bundle|does (a|one|the) bundle represent)|what('s|’s| is) the value of (a|one|the) bundle)",
                   r"wie viele (einer|stäbchen) (sind|stecken) in einem bündel")
    elif tc.analogy=="coins":
        pattern=tr(tc.language,r"почему сохранится стоимость монет при обмене",
                   r"(does|did) the (total )?value (change|stay the same)( after the exchange)?",
                   r"warum bleibt der wert (der münzen )?(beim tausch )?gleich")
    elif tc.analogy=="line":
        pattern=tr(tc.language,r"в какую сторону (нужно )?(идти|двигаться)( по числовой прямой)?",
                   r"where (do|will) you land( on the number line)?",
                   r"wo landest du( auf dem zahlenstrahl)?( nach dem (ersten|zweiten) sprung)?")
    elif "regroup" in tc.facts:
        pattern=tr(tc.language,r"куда (переносится|перенесём|запишем) (новый|полученный) десяток",
                   r"where (does the (new|extra) ten go|do you (put|write) the (new|extra) ten)",
                   r"(wohin (gehört|kommt)|wo (steckt|ist)) der neue zehner")
    elif "trade" in tc.facts:
        pattern=tr(tc.language,r"сколько десятков (остаётся|осталось) после размена",
                   r"how many tens (remain|are left) after (the exchange|regrouping)",
                   r"(warum bleibt der wert (beim tausch )?gleich|wie viele zehner bleiben (nach dem tausch )?übrig)")
    else:
        return False
    return bool(re.fullmatch("(?:"+pattern+r")\?",q))
