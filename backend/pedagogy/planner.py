from collections import Counter, defaultdict
from datetime import date, timedelta
import json

from ..exercises.generate import FAMILIES
from .content import RULES, TEACHING


def estimate(rows, today, rules=RULES):
    # Each row represents a distinct task. Only a delayed unaided retrieval
    # can advance the review interval. Same-day practice never advances it.
    unique = {r["task"]: r for r in rows}
    evidence = sorted(unique.values(), key=lambda r:r["stamp"].replace(" ","T"))
    due = last = retained = None
    stage = 0
    for r in evidence:
        day = date.fromisoformat(r["stamp"][:10])
        success = r["ok"] and not r["hints"] and not r["guided"]
        if not success:
            stage = 0
            due = day + timedelta(days=rules.intervals[0])
        elif last is None or day >= due:
            if last and (day-last).days >= rules.retention_days and r["level"] >= 2:
                retained = day
            if last and day > last:
                stage = min(stage+1,len(rules.intervals)-1)
            due = day + timedelta(days=rules.intervals[stage])
        last = day
    recent = evidence[-5:]
    good = [r for r in recent if r["ok"] and not r["hints"] and not r["guided"]]
    mistakes = Counter(r["mistake"] for r in recent if r["mistake"] not in (None,"review_steps"))
    repeated = next((k for k,n in mistakes.items() if n>=2),None)
    errors = sum(not r["ok"] for r in recent)
    assisted = sum(bool(r["hints"]) for r in recent)
    weak = errors>=2 or assisted>=2 or bool(repeated)
    ready = len(good)>=2 and not weak
    mastered = (ready and len(good)>=4 and sum(r["level"]>=2 for r in good)>=2
                and retained is not None and retained >= date.fromisoformat(recent[0]["stamp"][:10])
                and recent[-1] in good)
    overdue = bool(due and today>=due)
    state = ("review_required" if overdue and ready else "mastered" if mastered else
             "practicing" if ready else "learning" if weak else "unknown")
    streak = len(recent)>=2 and all(r in good for r in recent[-2:])
    level = 1 if weak or not good else min(3,good[-1]["level"]+int(streak))
    return dict(state=state,ready=ready,weak=weak,level=level,independent=len(good),
                count=len(evidence),assisted=assisted,repeated=repeated,errors=errors,
                uncertainty="low" if mastered else "moderate" if len(recent)>=3 and (ready or weak) else "high",
                due=due.isoformat() if due else None,overdue=overdue,stage=stage,
                retained=retained.isoformat() if retained else None)


def preferences(db):
    row = db.execute("SELECT value FROM metadata WHERE key='parent_preferences'").fetchone()
    return json.loads(row[0]) if row else {}


def observations(db):
    return db.execute("""
        SELECT question_id task,skill,difficulty level,correct ok,hints_used hints,0 guided,
               answered_at stamp,NULL mistake FROM diagnostic_evidence
        UNION ALL
        SELECT p.exercise_id,p.skill,p.level,p.correct,p.hints,0,p.answered_at,m.code
        FROM practice_evidence p LEFT JOIN practice_mistakes m ON p.exercise_id=m.exercise_id
        WHERE p.correct IS NOT NULL
        UNION ALL
        SELECT task,skill,level,ok,hints,guided,stamp,mistake FROM lesson_events WHERE ok IS NOT NULL
        UNION ALL
        SELECT task,skill,level,ok,hints,guided,stamp,NULL FROM academy_tasks WHERE ok IS NOT NULL
        ORDER BY stamp
    """)


def evidence(db, today):
    groups = defaultdict(list)
    for r in observations(db):
        groups[r["skill"]].append(r)
    estimates = {s:estimate(group,today) for s,group in groups.items()}
    for skill,x in estimates.items():
        db.execute("""INSERT INTO review_schedule(skill,due,stage,retained,state) VALUES(?,?,?,?,?)
            ON CONFLICT(skill) DO UPDATE SET due=excluded.due,stage=excluded.stage,
            retained=excluded.retained,state=excluded.state""",
            (skill,x["due"],x["stage"],x["retained"],x["state"]))
    return estimates


def available(db,engine):
    used = {r[0] for r in db.execute("""SELECT question_id FROM diagnostic_evidence
        UNION SELECT question_id FROM diagnostic_sessions WHERE status!='complete'
        UNION SELECT task FROM lesson_reservations""")}
    return [q for q in engine.bank.values() if q.id not in used and q.skill not in FAMILIES]


def paper_review(db):
    # Parent-transcribed answers can suggest review. They do not update mastery or independent evidence.
    return {row[0] for row in db.execute("""
        SELECT json_extract(task.value,'$.skill') FROM homework_assignments a
        JOIN homework_marks m ON m.assignment=a.id
        JOIN json_each(a.snapshot,'$.tasks') task ON task.key=m.number-1
        WHERE m.correct=0 AND trim(m.answer)<>'' AND julianday(m.stamp)>=julianday('now','-7 days')
        GROUP BY 1 HAVING COUNT(DISTINCT json_extract(task.value,'$.id'))>=2
    """)}


def build(engine, estimates, curated, minutes, school, feedback=None, offset=0, priorities=None, paper=(), planned=None):
    feedback = feedback or {}
    priorities = priorities or {}
    def priority(s):
        return (s not in priorities.get("skills", []), engine.track[s] not in priorities.get("tracks", []))
    pool = list(FAMILIES) + sorted({q.skill for q in curated})
    capacities = Counter(q.skill for q in curated)
    base = estimate([],date.min)
    def info(s):
        return estimates.get(s,base)
    def prerequisites(s):
        return engine.skills[s].prerequisites
    def ready(s):
        return all(info(p)["ready"] for p in prerequisites(s))
    weak_dependencies = {p for s in pool for p in prerequisites(s) if info(p)["weak"]}
    def rank(s):
        x = info(s)
        return (feedback.get(s)=="boring",not x["overdue"],s not in weak_dependencies,
                not x["weak"],s not in paper,*priority(s),not (school and engine.track[s]=="school"),
                not ready(s),x["ready"],x["uncertainty"]!="high",x["count"],
                (pool.index(s)-offset)%len(pool))

    available_focus = [s for s in TEACHING if feedback.get(s)!="boring"] or list(TEACHING)
    focus = min(available_focus,key=rank)
    if school and not paper and not priorities.get("skills") and not priorities.get("tracks") and not any(info(s)["overdue"] or info(s)["weak"] for s in available_focus):
        focus = "check" if "check" in available_focus else focus
    if planned:
        focus = planned["skill"]
    steps = []
    def add(phase,skill,reason):
        x = info(skill)
        level = x["level"]
        if feedback.get(skill)=="easy":
            level = min(level+1,3)
        if feedback.get(skill)=="hard":
            level = max(level-1,1)
        steps.append(dict(phase=phase,skill=skill,level=level,reason=reason))
        if phase not in ("concept","reflect") and skill not in FAMILIES:
            capacities[skill]-=1

    def choose(phase,candidates):
        options = [s for s in candidates if s in FAMILIES or capacities[s]>0]
        used = {x["skill"] for x in steps}
        skill = min(options,key=lambda s:(s in used,rank(s)))
        why = ("review" if info(skill)["overdue"] else "prerequisite" if skill in weak_dependencies
               else "support" if info(skill)["weak"] else "paper" if skill in paper
               else "explore" if not info(skill)["count"] else "ready" if ready(skill) else "explore")
        add(phase,skill,why)

    choose("warm",[s for s in pool if s!=focus or info(s)["overdue"] or info(s)["weak"]])
    known_reason = {"priority":"ready","probe":"explore","transfer":"stretch"}
    add("concept",focus,known_reason.get(planned["reason"],planned["reason"]) if planned else
        "paper" if focus in paper and not info(focus)["weak"] and not info(focus)["overdue"]
        else "ready" if ready(focus) else "support")
    add("guided",focus,"support")
    add("independent",focus,"apply")
    for i in range((minutes-10)//5):
        choose("independent",pool)
    reasoning = [s for s in FAMILIES if engine.track[s] in ("analysis","strategy","spatial")]
    choose("challenge",reasoning)
    add("reflect",focus,"reflect")
    return steps

