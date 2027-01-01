"""MT-09B. Integer and rational constructions only. No user expressions."""
from fractions import Fraction as F
from hashlib import sha256
import json
from math import gcd,lcm,isqrt
from pathlib import Path
from random import Random

from .contract import Exercise
from .validation import verify,expression
from ..pedagogy.visuals import example

DATA=json.loads(Path(__file__).with_name("extension.v1.json").read_bytes())
VERSION=DATA["version"]
EXAMPLE_SEED=-909
LANGS=("ru","en","de")
ROWS=DATA["skills"]
FAMILIES={k:dict(skill=k,type=row["type"],strategy=row["strategy"],
                 **{lang:row[lang][:3] for lang in LANGS}) for k,row in ROWS.items()}


def fixed(n):
    return f"{n//100},{n%100:02d}"


def prime(n):
    return n>=2 and all(n%d for d in range(2,isqrt(n)+1))


def generate(skill,level,seed,lang):
    if (skill not in ROWS or type(level) is not int or level not in (1,2,3) or lang not in LANGS
            or type(seed) is not int or not -(2**63)<=seed<2**63):
        raise ValueError("Invalid exercise parameters")
    row=ROWS[skill]
    rng=Random(f"{VERSION}:{skill}:{level}:{seed}")
    pick=rng.randint
    high=(7,14,28)[level-1]
    a,b,c=[pick(2,high) for _ in range(3)]
    p={}
    options=[]
    steps=[]
    render={"kind":"text"}
    visual=None
    def fact(calc,value):
        if expression(calc)!=expression(str(value)):raise ValueError("Invalid solution step")
        steps.append(calc.replace("*","×")+" = "+str(value))

    if skill=="round":
        b=10**level
        a=pick(2,20*level)*b+pick(1,b-1)
        low=a//b*b
        result=low+b if 2*(a-low)>=b else low
        fact(f"{a} - {low}",a-low)
        fact(f"{low+b} - {a}",low+b-a)
        steps.append(f"{a} ≈ {result}")
    elif skill=="remainder":
        a=pick(3,high*level)*b+pick(0,b-1)
        q,result=divmod(a,b)
        fact(f"{q} * {b} + {result}",a)
        steps.append(f"0 ≤ {result} < {b}")
    elif skill=="longdiv":
        result=pick(1,9)*10**(level+1)+pick(1,9)
        a=result*b
        fact(f"{a-b*(result%10)} / {b}",result-result%10)
        fact(f"{a} / {b}",result)
        fact(f"{result} * {b}",a)
    elif skill=="left":
        a=10**level*pick(2,8)+pick(1,9)
        b=pick(1,10**level)
        c=b+pick(1,high)
        result=a-b+c
        fact(f"{a} - {b}",a-b)
        fact(f"{a-b} + {c}",result)
        visual=[a-b,c]
    elif skill=="equiv":
        scale=pick(2,level+2)
        b=pick(2,min(35//scale,(6,10,16)[level-1]))
        a=pick(1,b-1)
        a,b=a*scale,b*scale
        g=gcd(a,b)
        result=F(a,b)
        fact(f"{a} / {g}",a//g)
        fact(f"{b} / {g}",b//g)
        fact(f"{a}/{b}",result)
        visual=[a,b,result.numerator,result.denominator]
    elif skill in ("common","fracmul","fracdiv"):
        b,d=rng.sample(range(2,high+1),2)
        a,c=pick(1,b-1),pick(1,d-1)
        p.update(d=d)
        if skill=="common":
            m=lcm(b,d)
            x,y=a*(m//b),c*(m//d)
            fact(f"{a}/{b}",f"{x}/{m}")
            fact(f"{c}/{d}",f"{y}/{m}")
            options=["<","=",">"]
            result=options[1+(x>y)-(x<y)]
            steps.append(f"{x} {result} {y}")
            visual=[a,b,c,d]
        else:
            u,v=(c,d) if skill=="fracmul" else (d,c)
            result=F(a*u,b*v)
            if skill=="fracdiv":fact(f"({a}/{b}) / ({c}/{d})",f"{a*u}/{b*v}")
            fact(f"({a}/{b}) * ({u}/{v})",f"{a*u}/{b*v}")
            fact(f"{a*u}/{b*v}",result)
    elif skill=="decimal":
        x=pick(1,high*level)*10
        y=x+rng.choice([-1,1])*pick(0,(9,5,2)[level-1])
        a,b=fixed(x)[:-1],fixed(y)
        options=["<","=",">"]
        result=options[1+(x>y)-(x<y)]
        steps=[f"{a} = {fixed(x)}",f"{x} {result} {y}"]
    elif skill=="decmul":
        x,y=pick(2,high*2),pick(2,high)
        divide=level==3 or level==2 and rng.randrange(2)
        a,b=fixed(x*y if divide else x*10),fixed(y*10)
        p["op"]="÷" if divide else "×"
        result=fixed(x*10 if divide else x*y)
        if divide:fact(f"{x*y} / {y*10}",result)
        else:fact(f"{x} * {y}",x*y)
        fact(f"{a} {'/' if divide else '*'} {b}",result)
    elif skill=="signedmul":
        a=-a
        if level>1 and rng.randrange(2):b=-b
        if level==3:
            a*=abs(b)
            result=a//b
            p["op"]="÷"
            fact(f"{a} / ({b})",result)
        else:
            result=a*b
            p["op"]="×"
            fact(f"{a} * ({b})",result)
    elif skill=="rate":
        speed=pick(2,high)
        c=a+pick(1,high)
        b=a*speed
        offset=0 if level==1 else pick(1,high)*level
        p.update(start=offset,end=offset+b)
        result=c*speed
        fact(f"{offset+b} - {offset}",b)
        fact(f"{b} / {a}",speed)
        fact(f"{speed} * {c}",result)
    elif skill=="hundred":
        total=rng.choice(((10,20),(20,25,50),(50,100))[level-1])
        a=pick(1,total-2)
        b=pick(1,total-a-1)
        c=total-a-b
        result=(a+b)*100//total
        fact(f"{a} + {b} + {c}",total)
        fact(f"({a} + {b}) / {total}",F(a+b,total))
        fact(f"({a} + {b}) * 100 / {total}",result)
    elif skill=="base":
        a=rng.choice(((10,25,50),(15,30,40,75),(12,32,45,65))[level-1])
        result=pick(2,high)*100//gcd(a,100)
        b=result*a//100
        fact(f"{b} * 100 / {a}",result)
        fact(f"{result} * {a} / 100",b)
    elif skill=="equation":
        a=pick(2,3+level)
        result=pick(1,12) if level==1 else pick(-10,10)
        b=pick(1,30//a)*(-1 if level==3 else 1)
        c=a*(result+b)
        fact(f"{c} / {a}",result+b)
        fact(f"{result+b} - ({b})",result)
        fact(f"{a} * ({result} + ({b}))",c)
        visual=[a,a*b,c]
        b=f"+ {b}" if b>0 else f"− {-b}"
    elif skill in ("perimeter","volume","steps"):
        if skill=="perimeter":
            result=2*(a+b)
            fact(f"{a} + {b} + {a} + {b}",result)
            visual=[a,b,0]
        elif skill=="volume":
            result=a*b*c
            fact(f"{a} * {b}",a*b)
            fact(f"{a*b} * {c}",result)
        else:
            a=pick(1,level+1)
            b=pick(2,3+level)
            c=pick(2,min(high*level,(100*a-1)//b))
            result=100*a-b*c
            fact(f"{a} * 100",a*100)
            fact(f"{b} * {c}",b*c)
            fact(f"{a*100} - {b*c}",result)
        result=f"{result} "+("см" if lang=="ru" else "cm")+("³" if skill=="volume" else "")
    elif skill=="counter":
        lo,hi=((3,30),(31,99),(101,299))[level-1]
        primes=[n for n in range(lo,hi+1,2) if prime(n)]
        result=rng.choice([n for n in range(lo,hi+1,2) if not prime(n)])
        divisor=next(i for i in range(3,isqrt(result)+1,2) if result%i==0)
        options=list(map(str,[*rng.sample(primes,2+level),result]))
        fact(f"{divisor} * {result//divisor}",result)
    elif skill=="invariant":
        a=pick(6+level,high*2)
        b=pick(1,a-1)
        result=rng.choice([i for i in range(a+1) if (i-b)%2])
        options=list(map(str,[*rng.sample([i for i in range(a+1) if not (i-b)%2],level+2),result]))
        steps=["Δ ∈ {−2, 0, +2}",f"{b} ≡ {b%2} (mod 2)",f"{result} ≡ {result%2} (mod 2)"]
    else:raise ValueError(skill)

    p.update(a=a,b=b,c=c)
    prompt,h1,h2=[s.format(**p) for s in row[lang][:3]]
    if options:rng.shuffle(options)
    identity=[row["en"][0].format(**p),sorted(options)]
    digest=sha256(json.dumps(identity).encode()).hexdigest()[:24]
    if visual:
        spec=example(skill,visual)
        if spec.result()!=str(result).split()[0]:raise ValueError("Visual mismatch")
        render["visual"]=spec.model_dump()
    if lang=="en":
        prompt=prompt.replace(",",".") if skill in ("decimal","decmul") else prompt
        steps=[s.replace(",",".") for s in steps] if skill in ("decimal","decmul") else steps
    return verify(Exercise(id=f"gen_{skill}_{digest}",version=VERSION,seed=seed,skill=skill,
        difficulty=level,language=lang,prompt=prompt,answer_type=row["type"],options=options,
        solutions=[str(result).replace(",",".") if lang=="en" else str(result)],steps=steps,
        hints=[h1,h2],mistakes={"*":"review_steps"},strategy=row["strategy"],render=render))
