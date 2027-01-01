"""Persist the next seven learning days using verified, profile-local evidence."""
from collections import Counter
from datetime import datetime, timedelta, timezone
import json

from ..exercises.generate import FAMILIES
from .content import TEACHING
from .planner import preferences

VERSION = 1
KEY = "learning_programme"


def current(db, engine, estimates, today):
    completed = db.execute("SELECT MAX(id) FROM diagnostic_sessions WHERE status='complete'").fetchone()[0]
    if completed is None:
        return None
    prefs = preferences(db)
    length = prefs.get("minutes",15)
    tracks, skills = prefs.get("tracks",[]), prefs.get("skills",[])
    eligible = [skill for skill in TEACHING if skill in FAMILIES]
    school = "school" in tracks or any(engine.track.get(s)=="school" for s in skills)
    latest = db.execute("SELECT data FROM lessons WHERE completed IS NOT NULL ORDER BY id DESC LIMIT 1").fetchone()
    previous = next((step["skill"] for step in json.loads(latest[0])["plan"] if step["phase"]=="concept"),None) if latest else None
    source = dict(assessment=completed, day=today.isoformat(), minutes=length, tracks=tracks,
                  skills=skills, estimates=estimates, previous=previous)
    saved = db.execute("SELECT value FROM metadata WHERE key=?",(KEY,)).fetchone()
    snapshot = json.loads(saved[0]) if saved else None
    if snapshot and snapshot["version"]==VERSION and snapshot["source"]==source:
        return snapshot["programme"]

    weak_prereqs = {p for skill in eligible if estimates.get(skill,{}).get("weak")
                    for p in engine.skills[skill].prerequisites
                    if estimates.get(p,{}).get("weak")}

    def rationale(skill, day):
        info = estimates.get(skill,{})
        if info.get("ready") and info.get("due") and info["due"] <= day.isoformat():
            return "review"
        if skill in weak_prereqs:
            return "prerequisite"
        if info.get("weak"):
            return "support"
        if skill in skills or engine.track[skill] in tracks:
            return "priority"
        if not info.get("count") or not info.get("ready"):
            return "probe"
        return "transfer"

    order = ("review","prerequisite","support","priority","probe","transfer")
    used = Counter()
    plan = []
    for index in range(7):
        day = today+timedelta(days=index)
        track = {1:"math",2:"analysis",3:"strategy",4:"spatial",5:"school" if school else "analysis"}.get(index)
        choices = [s for s in eligible if track is None or engine.track[s]==track] or eligible
        if not school and not (any(estimates.get(s,{}).get("weak") for s in choices if engine.track[s]=="school")):
            choices = [s for s in choices if engine.track[s]!="school"] or choices
        focus = min(choices,key=lambda s:(bool(used[s]), order.index(rationale(s,day)),
                    s==previous,
                    s not in skills, engine.track[s] not in tracks, estimates.get(s,{}).get("count",0),s))
        used[focus] += 1
        reason = rationale(focus,day)
        stats = estimates.get(focus,{})
        level = stats.get("level",1)
        plan.append(dict(date=day.isoformat(),skill=focus,track=engine.track[focus],reason=reason,
                         level=level,minutes=length,evidence=stats.get("count",0),
                         due=stats.get("due") if reason=="review" else None,
                         objective=engine.skills[focus].objective.model_dump(),
                         label=engine.skills[focus].labels.model_dump()))
    for day in plan[2:]:
        practice = next((entry for entry in plan[:2] if entry["skill"]!=day["skill"]),None)
        if practice:
            day["review"] = dict(skill=practice["skill"],label=practice["label"],
                                 after=practice["date"])
    result = dict(version=VERSION,revision=(snapshot["programme"]["revision"]+1 if snapshot else 1),
                  assessment=completed,school=school,minutes=length,days=plan)
    db.execute("INSERT OR REPLACE INTO metadata VALUES(?,?)",(KEY,json.dumps(
        dict(version=VERSION,source=source,programme=result),ensure_ascii=False)))
    return result


def today():
    return datetime.now(timezone.utc).date()
