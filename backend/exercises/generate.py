import json
from hashlib import sha256
from math import gcd
from pathlib import Path
from random import Random

from sympy import Rational
from .contract import Exercise
from . import extension, completion
from ..pedagogy.visuals import example, LIMITS
from .validation import expression, verify

REGISTRY = json.loads(Path(__file__).with_name("registry.v1.json").read_text("utf8"))
FAMILIES = {f["skill"]: f for f in REGISTRY["families"]}
for name, text in json.loads(Path(__file__).with_name("english.json").read_bytes()).items():
    FAMILIES[name]["en"] = text
VERSION = REGISTRY["version"]
for module in (extension,completion):
    if FAMILIES.keys() & module.FAMILIES.keys():
        raise ValueError("Duplicate exercise family")
    FAMILIES.update(module.FAMILIES)
    REGISTRY["families"].extend(module.FAMILIES.values())


def decimal(n):
    return f"{n//100},{n%100:02d}"


def generate(skill: str, level: int, seed: int, lang="ru") -> Exercise:
    if type(level) is not int or type(seed) is not int or not -(2**63)<=seed<2**63:
        raise ValueError("Invalid generator parameters")
    if skill not in FAMILIES or level not in (1, 2, 3) or lang not in ("ru", "de", "en"):
        raise ValueError("Unsupported family, level or language")
    if skill in extension.ROWS:
        return extension.generate(skill,level,seed,lang)
    if skill in completion.ROWS:
        return completion.generate(skill,level,seed,lang)
    f = FAMILIES[skill]
    rng = Random(f"{VERSION}:{skill}:{level}:{seed}")
    pick = rng.randint
    lo, hi = [(2, 6), (7, 13), (14, 30)][level-1]
    a, b, c = [pick(lo, hi) for _ in range(3)]
    d = pick(1, c-1)
    args = {}
    options, solutions, steps = [], [], []
    mistakes = {}
    render = {"kind": "text"}
    intermediate = None
    unit = ""
    semantic = None
    calc = None

    if skill == "add":
        a, b = [pick(10**level, 10**(level+1)-1) for _ in range(2)]
        a, b = a//10*10+pick(5,9), b//10*10+pick(5,9)
        result, calc = a+b, f"{a} + {b}"
        mistakes[str(result-10)] = "carry"
        semantic = sorted([a,b])
    elif skill == "subtract":
        a = pick(2,9)*10**(level+1) + pick(0,3)
        b = pick(1, a//10-1)*10 + pick(4,9)
        result, calc = a-b, f"{a} - {b}"
        mistakes[str(result+10)] = "borrow"
    elif skill == "multiply":
        a, b = pick(10**level,10**(level+1)-1), pick(11, 20*level+9)
        result, calc = a*b, f"{a} * {b//10*10} + {a} * {b%10}"
        semantic = sorted([a,b])
    elif skill == "divide":
        result = a
        a *= b
        calc = f"{a} / {b}"
    elif skill == "priority":
        args["n"] = b*d
        result, calc = a+b*c-d, f"{a} + {b*c} - {d}"
        intermediate = str(b*c)
        mistakes[str((a+b)*c-d)] = "priority"
    elif skill == "brackets":
        result, calc = a*(b+c-d), f"{a} * ({b} + {c-d})"
        intermediate = str(c-d)
    elif skill == "fracsum":
        d = b + pick(1,level+2)
        a, c = pick(1,b-1), pick(1,d-1)
        result, calc = Rational(a,b)+Rational(c,d), f"({a*d} + {b*c}) / {b*d}"
        semantic = sorted([str(Rational(a,b)), str(Rational(c,d))])
        mistakes[f"{a+c}/{b+d}"] = "denominator"
    elif skill == "decsum":
        x, y = 100*a+10*pick(1,9), 100*b+pick(1,9)*10+pick(1,9)
        a,b = decimal(x)[:-1],decimal(y)
        result,calc = decimal(x+y), f"({x} + {y}) / 100"
    elif skill == "signedsum":
        result,calc = b-a, f"-{a} + {b}"
        mistakes[str(-a-b)] = "sign"
    elif skill == "ratioform":
        a,b = a*c, (b+1 if a==b else b)*c
        k = gcd(a,b)
        solutions = [f"{a//k}:{b//k}"]
        steps = [f"{a} ÷ {k} = {a//k}", f"{b} ÷ {k} = {b//k}", solutions[0]]
        mistakes[f"{a}:{b}"] = "reduce"
    elif skill == "proportion":
        c = b*c
        result,calc = a*c//b, f"{a} * ({c} / {b})"
    elif skill == "share":
        a = rng.choice([[10,50,25],[15,30,45],[12,37,63]][level-1])
        b *= 100
        result,calc = a*b//100, f"{a} * {b} / 100"
    elif skill == "variable":
        result,calc = (a+b)*c, f"({a} + {b}) * {c}"
        intermediate = f"{a+b}*x"
        steps.append(f"{a}·x + {b}·x = {intermediate}")
        semantic = [*sorted([a,b]),c]
    elif skill == "linear":
        result = c if level < 3 else -c
        c = a*result+b
        calc = f"({c} - {b}) / {a}"
        intermediate = str(c-b)
        steps.append(f"{a}·x = {c} − {b} = {c-b}")
    elif skill in ("area", "motion", "cases"):
        result,calc = a*b, f"{a} * {b}"
        if skill == "area":
            unit = " см²" if lang == "ru" else " cm²"
            semantic = sorted([a,b])
            render = {"kind":"rectangle","sides":[a,b]}
            mistakes[f"{2*(a+b)} cm²"] = "perimeter"
        elif skill == "motion":
            unit = " км" if lang == "ru" else " km"
        else:
            mistakes[str(a+b)] = "product"
    elif skill == "pattern":
        diff = b
        b,c = a+diff,a+2*diff
        result,calc = c+diff,f"{c} + ({b} - {a})"
    elif skill == "infer":
        order = rng.sample("ABCDEFGH", level+2)
        links = [f"{x} > {y}" for x,y in zip(order,order[1:])]
        rng.shuffle(links)
        args["chain"] = ", ".join(links)
        x,y,z = order[0],order[1],order[-1]
        options = [f"{x} > {z}",f"{z} > {y}",f"{y} > {x}"]
        solutions = [options[0]]
        semantic = order
        steps = [" > ".join(order), solutions[0]]
    elif skill == "optimize":
        routes = [[pick(lo,hi) for _ in range(level+1)] for _ in range(3)]
        if seed % 2 == 0:
            routes[1] = routes[0][::-1]
            routes[2][-1] += sum(routes[0])
        else:
            routes[2][-1] += max(map(sum,routes))
        rng.shuffle(routes)
        options = list("ABC")
        costs = list(map(sum,routes))
        solutions = [name for name,cost in zip(options,costs) if cost==min(costs)]
        parts = [name+" = "+" + ".join(map(str,row)) for name,row in zip(options,routes)]
        args["routes"] = ", ".join(parts)
        steps = [f"{part} = {cost}" for part,cost in zip(parts,costs)]
        render = {"kind":"routes","paths":routes}
        semantic = sorted(sorted(row) for row in routes)
    elif skill == "turn":
        if level > 1:
            a = -a
        if level == 3:
            b = -b
        clockwise = rng.choice([True,False])
        args["direction"] = (("по часовой стрелке","против часовой стрелки") if lang=="ru"
                             else ("clockwise","counterclockwise") if lang=="en"
                             else ("im Uhrzeigersinn","gegen den Uhrzeigersinn"))[not clockwise]
        right,left = (b,-a),(-b,a)
        options = [str(right),str(left),str((-a,-b))]
        solutions = [str(right if clockwise else left)]
        steps = ["(x, y) → (y, −x)" if clockwise else "(x, y) → (−y, x)",
                 f"({a}, {b}) → {solutions[0]}"]
        render = {"kind":"point","coordinates":[a,b]}
        semantic = [a,b,clockwise]
    elif skill == "check":
        b = b*10+rng.choice([1,2,3,4,6,7,8,9])
        rounded = (b+5)//10*10
        result = a*rounded
        options = [f"{k} €" for k in (result, result+10, result-10)]
        solutions = [options[0]]
        steps = [f"{b} ≈ {rounded}", f"{a} × {rounded} = {result} €"]
    else:
        raise ValueError(skill)

    if calc:
        if expression(calc) != expression(str(result)):
            raise ValueError("Inconsistent solution")
        solutions = [str(result)+unit]
        steps.append(f"{calc} = {result}{unit}")
    if options:
        rng.shuffle(options)
    args.update(a=a,b=b,c=c,d=d)
    if skill=="decsum" and lang=="en":
        semantic = dict(a=a,b=b)
        args.update(a=a.replace(",","."),b=b.replace(",","."))
    prompt, *hints = [s.format(**args) for s in f[lang]]
    if "{" in prompt or not a or not b:
        raise ValueError("Invalid parameters")
    if skill == "linear" and a*result+b != c:
        raise ValueError("Equation substitution failed")
    if skill == "proportion" and result*b != a*c:
        raise ValueError("Proportion check failed")
    if skill == "divide" and result*b != a:
        raise ValueError("Division check failed")
    if skill == "infer":
        valid = [o for o in options if order.index(o[0]) < order.index(o[-1])]
        if valid != solutions:
            raise ValueError("Ambiguous deduction")
    if semantic is None:
        semantic = {k:v for k,v in args.items() if "{"+k+"}" in f["ru"][0]}
    digest = sha256(json.dumps(semantic,sort_keys=True).encode()).hexdigest()[:24]
    models = {
        "add":[a,b],
        "multiply":[a,b], "cases":[a,b], "divide":[a,b],
        "fracsum":[a,b,c,d], "linear":[a,b,c], "area":[a,b,0],
    }
    if skill=="subtract" and a<=LIMITS["number_line"][0][1]:
        models[skill]=[a,-b]
    elif skill=="decsum":
        models[skill]=[x,y]
    elif skill=="signedsum":
        models[skill]=[-a,b]
    elif skill=="pattern":
        models[skill]=[a,diff]
    elif skill=="turn":
        models[skill]=[a,b,1 if clockwise else -1]
    elif skill=="optimize":
        models[skill]=sum(routes,[])
    if skill in models:
        spec = example(skill,models[skill])
        target = str(min(costs)) if skill=="optimize" else solutions[0].split(" ")[0] if unit else solutions[0]
        if spec.result()!=target:
            raise ValueError("Unverified visual")
        render["visual"] = spec.model_dump()
    mistakes = {k:v for k,v in mistakes.items() if k not in solutions}
    mistakes["*"] = "review_steps"
    return verify(Exercise(id=f"gen_{skill}_{digest}", version=VERSION, seed=seed, skill=skill,
        difficulty=level, language=lang, prompt=prompt, answer_type=f["type"], options=options,
        solutions=solutions, steps=steps, intermediate=intermediate, hints=hints,
        mistakes=mistakes, strategy=f["strategy"], render=render))

