"""Academy v1. Cells are row-major from the upper left. No opponent or capture."""
from collections import deque
from hashlib import sha256
from itertools import combinations
import json
from random import Random
from typing import Protocol

from ..pedagogy.visuals import example,show
from ..exercises import completion

BOARDS=("knight","rook","backward","method")
SKILLS=(*BOARDS,"optimize","pattern","eliminate","cases","turn","mirror",*completion.ACADEMY)


class Movement(Protocol):
    def destinations(self,piece:str,side:int,cell:int,blocked:set[int])->list[int]: ...


class EmptyBoard:
    """Replaceable single-piece movement. Full position engines use knowledge.graph.ChessEngine."""
    def destinations(self,piece,side,cell,blocked):
        if piece not in ("knight","rook","walk") or not 0<=cell<side**2 or cell in blocked:
            return []
        r,c=divmod(cell,side)
        directions=([(a,b) for a in (-2,-1,1,2) for b in (-2,-1,1,2) if abs(a)+abs(b)==3]
                    if piece=="knight" else [(0,1),(0,-1),(1,0),(-1,0)])
        out=[]
        for dr,dc in directions:
            for d in range(1,side if piece=="rook" else 2):
                y,x=r+dr*d,c+dc*d
                j=y*side+x
                if not (0<=y<side and 0<=x<side) or j in blocked:break
                out.append(j)
        return out


def shortest(edges,start,goal,avoid=None):
    queue=deque([(start,[])])
    seen={start}
    while queue:
        at,path=queue.popleft()
        if at==goal:return path
        for to in edges[at]:
            if to not in seen and (path or to!=avoid):
                seen.add(to)
                queue.append((to,path+[to]))
    return []


def board(rng,k,level,rules:Movement):
    piece=k if k in ("knight","rook") else "walk"
    n=8 if piece!="walk" else 4+level
    cells=list(range(n*n))
    for _ in range(100):
        start,goal,via,*walls=rng.sample(cells,3+level*2)
        blocked=set(walls)
        edges=[rules.destinations(piece,n,i,blocked) for i in cells]
        targets=[via,goal] if k=="backward" else [goal]
        path=[]
        at=start
        for target in targets:
            leg=shortest(edges,at,target)
            if not leg:break
            path.extend(leg)
            at=target
        if at!=goal or len(path)<(2 if piece!="walk" else level+3):continue
        if piece=="knight" and len(path)!=level+1:continue
        if piece=="rook" and len(path)<(3 if level==3 else 2):continue
        if k=="backward" and (goal in path[:-1] or len(path)>16):continue
        answers=[path]
        if k=="method":
            other=shortest(edges,start,goal,path[0])
            if len(other)!=len(path):continue
            answers.append(other)
        return dict(n=n,start=start,targets=targets,walls=sorted(walls),edges=edges,piece=piece),answers
    # Finite search fallback with open central lanes and fixed corner barriers.
    n=8
    walls=[7,56]
    edges=[rules.destinations(piece,n,i,set(walls)) for i in range(n*n)]
    start=0
    goal=next(i for i in range(1,64) if len(shortest(edges,start,i))==level+1) if k=="knight" else 36
    targets=[4,goal] if k=="backward" else [goal]
    path=shortest(edges,start,targets[0])
    if len(targets)>1:path+=shortest(edges,4,goal)
    routes=[path]
    if k=="method":routes.append(shortest(edges,start,goal,path[0]))
    return dict(n=n,start=start,targets=targets,walls=walls,edges=edges,piece=piece),routes


def valid_path(data,path,length):
    at=data["start"]
    targets=list(data["targets"])
    if len(path)!=length:return False
    for index,cell in enumerate(path):
        if cell not in data["edges"][at]:return False
        if cell==targets[0]:targets.pop(0)
        elif cell in targets:return False
        at=cell
        if not targets:return index==length-1
    return False


def accepts(k,data,solution,entries):
    if k in BOARDS:
        return (len(entries)==len(solution)
                and all(valid_path(data,p,len(solution[0])) for p in entries)
                and len({p[0] for p in entries})==len(entries))
    return len(entries)==1 and sorted(entries[0])==solution[0]


def generate(k,level,seed):
    if k not in SKILLS or level not in (1,2,3):raise ValueError()
    if k in completion.ACADEMY:
        item=completion.generate(k,level,seed,"en")
        solution=item.options.index(item.solutions[0]) if item.options else int(item.solutions[0])
        data=dict(prompts={lang: completion.generate(k,level,seed,lang).prompt for lang in completion.LANGS},
                  figure=item.render.get("figure"),choices=item.options,
                  options=list(range(len(item.options))),numeric=not item.options)
        return item.id,data,[[solution]]
    rng=Random(f"academy-v1/{k}/{level}/{seed}")
    if k in BOARDS:
        data,solution=board(rng,k,level,EmptyBoard())
    elif k=="pattern":
        a=rng.randint(1,12*level)
        b=rng.randint(1+level,level*6)*(-1 if level==3 else 1)
        data=dict(values=[a,a+b,a+2*b],visual=show(example(k,[a,b])))
        solution=[[a+3*b]]
    elif k=="optimize":
        width=level+1
        values=[rng.randint(1,level*12) for _ in range(3*width)]
        totals=[sum(values[i:i+width]) for i in range(0,len(values),width)]
        best=totals.index(min(totals))
        for i in range(3):
            if i!=best and totals[i]==totals[best]:values[i*width]+=1
        data=dict(values=values,visual=show(example(k,values)))
        solution=[[best]]
    elif k=="eliminate":
        divisor=level+2
        a=rng.randrange(1,15*level)
        options=list(range(a,a+divisor*2))
        low=rng.randint(a-1,a+divisor-1)
        rem=rng.randrange(divisor)
        data=dict(options=options,low=low,high=low+divisor+1,divisor=divisor,rem=rem)
        solution=[[x for x in options if low<x<low+divisor+1 and x%divisor==rem]]
        if len(solution[0])!=1:raise ValueError()
    elif k=="cases":
        labels=rng.sample(list(range(1,10)),level+3)
        limit=rng.randint(8,12)
        pairs=list(combinations(labels,2))
        if not 1<=sum(sum(p)<=limit for p in pairs)<len(pairs):
            limit=min(map(sum,pairs))
        data=dict(labels=labels,limit=limit,pairs=pairs)
        solution=[[i for i,p in enumerate(pairs) if sum(p)<=limit]]
    else:
        n=level+3
        def transform(i):
            r,c=divmod(i,n)
            return c*n+n-1-r if k=="turn" else r*n+n-1-c
        for _ in range(32):
            source=sorted(rng.sample(range(n*n),level+2))
            target=sorted(map(transform,source))
            if source!=target:break
        else:
            source=list(range(level+2))
            target=sorted(map(transform,source))
        data=dict(n=n,source=source)
        solution=[target]
    if not accepts(k,data,solution,solution):raise ValueError("Invalid puzzle")
    digest=sha256(json.dumps([k,data],sort_keys=True).encode()).hexdigest()[:24]
    return "academy-v1-"+digest,data,solution
