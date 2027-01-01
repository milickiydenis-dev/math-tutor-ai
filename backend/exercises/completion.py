"""MT-09D exercise families. All answer keys are derived from bounded parameters."""
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
from random import Random

from .contract import Exercise
from .validation import expression, verify
from ..pedagogy.visuals import example

DATA = json.loads(Path(__file__).with_name("completion.v1.json").read_bytes())
VERSION = "1.2.0"
EXAMPLE_SEED = -910
LANGS = ("ru", "en", "de")
ROWS = DATA["families"]
CARDS = {**ROWS, **DATA["existing"]}
FAMILIES = {skill: dict(skill=skill, type=row["type"], strategy=row["strategy"],
                        **{lang: row[lang][:3] for lang in LANGS})
            for skill, row in ROWS.items()}
ACADEMY = ("branch", "robust", "cover", "hypothesis", "tile", "net")


def relation(a, b):
    return "<" if a < b else ">" if a > b else "="


def rook_cover(points, size):
    """Minimum row/column cover. Any chosen row and column can share one rook."""
    rows, columns = {r for r,c in points}, {c for r,c in points}
    # Enumerate selected rows. Uncovered points force their columns.
    possibilities = []
    for count in range(len(rows)+1):
        for chosen in combinations(sorted(rows), count):
            missing = sorted({c for r,c in points if r not in chosen})
            possibilities.append((max(count, len(missing)), list(chosen), missing))
    length, rr, cc = min(possibilities)
    rr += [r for r in range(size) if r not in rr][:length-len(rr)]
    cc += [c for c in range(size) if c not in cc][:length-len(cc)]
    assert all(r in rr or c in cc for r,c in points)
    return list(zip(rr,cc))


def generate(skill, level, seed, language):
    rng = Random(f"{VERSION}:{skill}:{level}:{seed}")
    row = ROWS[skill]
    pick = rng.randint
    high = (9, 20, 45)[level-1]
    a,b,c = (pick(2,high) for _ in range(3))
    parameters = {}
    choices = []
    steps = []
    render = {"kind": "text"}

    def equal(calc, expected):
        if expression(calc) != expression(str(expected)):
            raise ValueError("Invalid solution")
        steps.append(f"{calc} = {expected}")

    def compare(x,y):
        choices.extend("<=>")
        result = relation(x,y)
        steps.append(f"{x} {result} {y}")
        return result

    if skill == "compare":
        a = pick(0,20)
        b = pick(0,20) if level == 1 else max(0,min(20,a+pick(-level,level)))
        result = compare(a,b)
    elif skill == "tens":
        a = pick(10,99)
        b = pick(0,4*level)
        result = a//10+b
        equal(f"{a//10} * 10 + {a%10}",a)
        equal(f"{a//10} + {b}",result)
    elif skill == "place":
        power = 10**(level+1)
        a = pick(1,9)*power*100 + pick(0,9)*power + pick(0,9)
        b = a + rng.choice((-1,0,1))*pick(1,9)*power
        result = compare(a,b)
    elif skill == "groups":
        b,c = pick(2,2*level+2),pick(2,high)
        a = " + ".join([str(c)]*b)
        result = f"{b} × {c}"
        choices = [result,f"{b} + {c}",f"{b+1} × {c}"]
        equal(a,b*c)
        equal(f"{b} * {c}",b*c)
    elif skill == "table":
        a = pick(0,10) if level==1 else pick(3,10)
        b = pick(0,5) if level==1 else pick(5,10)
        result = a*b
        equal(f"{a} * {b}",result)
    elif skill in ("parts","fractional"):
        b = pick(2,4 if skill=="parts" else 4+2*level)
        a = 1 if level==1 and skill=="parts" else pick(1,b-1)
        result = Fraction(a,b)
        equal(f"{a}/{b}",result)
        render["figure"] = {"type":"fraction" if skill=="parts" else "segment","divisions":b,"marked":a}
    elif skill == "line":
        a = -a
        b = pick(a,0) if level>1 else b
        if level>1 and rng.randrange(2):a,b=b,a
        result = compare(a,b)
        render["figure"] = {"type":"signed","points":[a,b]}
    elif skill == "absolute":
        a = -a if level>1 or rng.randrange(2) else a
        result = abs(a) if level==1 else -a
        parameters["mode"] = level
        steps.extend([f"|{a}| = {abs(a)}",f"−({a}) = {-a}"])
        render["figure"] = {"type":"signed","points":[a,0]}
    elif skill == "change":
        percent = rng.choice(((10,20,50),(15,25,40),(12,18,35))[level-1])
        a = 100*pick(1,level+2)
        b = a + rng.choice((-1,1))*a*percent//100
        result = (b-a)*100//a
        equal(f"{b} - {a}",b-a)
        equal(f"({b} - {a}) * 100 / {a}",result)
    elif skill == "missing":
        if level == 1:
            c = a+b
            parameters["equation"] = f"{a} + □ = {c}"
            result = b
        elif level == 2:
            parameters["equation"] = f"{a+b} − □ = {a}"
            result = b
        else:
            parameters["equation"] = f"□ − {b} = {a}"
            result = a+b
        equal(f"{a} + {b}",a+b)
        equal(f"{a+b} - {a}",b)
    elif skill == "length":
        a = pick(0,level*8)
        b = a+10*pick(1,level*3)
        result = (b-a)//10
        equal(f"{b} - {a}",b-a)
        equal(f"({b} - {a}) / 10",result)
        render["figure"] = {"type":"signed","points":[a,b]}
    elif skill == "angle":
        a = rng.choice(((30,60,90),(45,75,105,135),(20,50,110,140,170))[level-1])
        # Five-degree graduations. No measure is printed next to the ray.
        result = a
        steps.append(f"{a}°")
        steps.append(f"0° < {a}° < 90°" if a<90 else "90°" if a==90 else f"90° < {a}° < 180°")
        render["figure"] = {"type":"angle","degrees":a}
    elif skill == "story":
        c = a+b
        result = c if level==1 else b
        choices = [f"{a} + {b}", f"{a+b} - {a}", f"{a+b} + {a}"]
        result = choices[0 if level==1 else 1]
        equal(f"{a} + {b}",c)
        equal(f"{c} - {a}",b)
    elif skill == "model":
        x = pick(2,high)
        c = a*x+b
        result = x
        equal(f"({c} - {b}) / {a}",result)
        equal(f"{a} * {x} + {b}",c)
    elif skill == "hypothesis":
        a = pick(2,high)
        b = pick(2,5+level)
        # Rules agree only on an initial domain of sample inputs.
        sample = list(range(1,level+2))
        cutoff = sample[-1]
        c = cutoff + pick(1,3)
        parameters.update(sample=", ".join(map(str,sample)), other=c)
        choices = [str(x) for x in (*sample[:2],c)]
        result = str(c)
        equal(f"{a} * {c}",a*c)
        equal(f"{a} * {c} + {b}",a*c+b)
        parameters["cutoff"] = cutoff
    elif skill == "branch":
        a,b = pick(1,level+2),pick(level+3,level+6)
        c = pick(2,high)
        left = [a*c+i for i in range(1,level+3)]
        right = [b*c+i for i in range(1,level+3)]
        if level>1:
            right[0]=left[-1]
        parameters.update(left=", ".join(map(str,left)),right=", ".join(map(str,right)))
        result = ", ".join(map(str,sorted(set(left+right))))
        choices = [result,parameters["left"],parameters["right"]]
        steps.append(f"{{{parameters['left']}}} ∪ {{{parameters['right']}}} = {{{result}}}")
    elif skill == "robust":
        target = pick(5+level,high+level+5)
        rows = [(target+1,target-1),(target+rng.randrange(4),target+rng.randrange(3)),
                (target-1,target+2)]
        rng.shuffle(rows)
        choices = list("ABC")
        result = choices[next(i for i,values in enumerate(rows) if min(values)>=target)]
        parameters.update(target=target, outcomes=" · ".join(f"{letter}: {x}/{y}" for letter,(x,y) in zip(choices,rows)))
        steps.extend(f"{letter}: min({x}, {y}) = {min(x,y)}" for letter,(x,y) in zip(choices,rows))
    elif skill == "cover":
        size = level+3
        points = sorted(rng.sample([(r,c) for r in range(size) for c in range(size)],size+level))
        rooks = rook_cover(points,size)
        result = len(rooks)
        steps.append(", ".join(f"{chr(65+c)}{r+1}" for r,c in rooks))
        checked=[]
        for count in (result-1,result):
            uncovered=min(sum(i not in rr and j not in cc for i,j in points)
                          for rr in combinations(range(size),count)
                          for cc in combinations(range(size),count))
            checked.append(uncovered)
        if checked[-1]!=0 or any(gap==0 for gap in checked[:-1]):
            raise ValueError("Unverified rook minimum")
        steps.append(f"k = {result-1} → {checked[-2]} > 0; k = {result} → 0")
        parameters["marks"] = ", ".join(f"{chr(65+c)}{r+1}" for r,c in points)
        parameters["size"] = size
        render["figure"] = {"type":"board","size":size,"marks":[r*size+c for r,c in points]}
    elif skill == "tile":
        a = level+1
        b,c = pick(2,level+3),pick(2,level+4)
        width,height = a*b,c
        result = f"{width} × {height}"
        choices = [result, f"{width} × {height+1}", f"{width-1} × {height}"]
        parameters["count"] = b*c
        equal(f"{a} * {b*c}",width*height)
        equal(f"{width} / {a}",b)
    elif skill == "net":
        labels = list("ABCDEF")
        rng.shuffle(labels)
        a,b,c,d,e,f = labels
        # The four squares in a strip wrap around the sides; tabs cap it.
        pairs = [(a,c),(b,d),(e,f)]
        question = rng.choice(labels)
        result = next(y if x==question else x for x,y in pairs if question in (x,y))
        choices = [x for x in labels if x!=question]
        parameters.update(strip="–".join(labels[:4]), tab=b, top=e,bottom=f,face=question)
        steps.append(" · ".join(f"{x} ↔ {y}" for x,y in pairs))
        render["figure"] = {"type":"net","labels":labels,"rotation":pick(0,level-1)}
    elif skill == "explain":
        c = a*b+pick(1,b-1)
        quotient, rest = divmod(c,b)
        parameters.update(items=c,capacity=b)
        result = f"{quotient+1}: {rest} > 0"
        choices = [result, f"{quotient}: {rest} > 0", f"{quotient+1}: {rest} = 0"]
        equal(f"{quotient} * {b} + {rest}",c)
        equal(f"{quotient} + 1",quotient+1)
    else:
        raise ValueError("Unsupported family")

    parameters.update(a=a,b=b,c=c)
    localized = row["modes"][language][level-1] if "modes" in row else row[language][0]
    prompt = localized.format(**parameters)
    # Derive semantic identity from the English question and problem figure, independent of language.
    english = row["modes"]["en"][level-1] if "modes" in row else row["en"][0]
    identity = [english.format(**parameters),sorted(choices),render]
    digest = sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()[:24]
    rng.shuffle(choices)
    return verify(Exercise(id=f"gen_{skill}_{digest}",version=VERSION,seed=seed,
        skill=skill,difficulty=level,language=language,prompt=prompt,answer_type=row["type"],
        options=choices,solutions=[str(result)],steps=steps,strategy=row["strategy"],
        hints=[text.format(**parameters) for text in row[language][1:3]],
        mistakes={"*":"review_steps"},render=render))
