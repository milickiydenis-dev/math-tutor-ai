"""An evidence-only diagnostic profile alongside the living learning programme."""
from collections import Counter, defaultdict

from ..pedagogy import planner, programme
from .engine import profile
from . import completed


def read(sessions, session_id):
    sessions.run()
    with sessions.connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT status FROM diagnostic_sessions WHERE id=?",(session_id,)).fetchone()
        if not row or row["status"]!="complete":
            return None
        # Older completed assessments remain reproducible after a later check-in.
        history = db.execute("""SELECT e.*,s.strategy FROM diagnostic_evidence e
            LEFT JOIN assessment_steps s ON s.evidence_id=e.id
            WHERE e.session_id<=? ORDER BY e.id""",(session_id,)).fetchall()
        attempts = defaultdict(list)
        for evidence in history:
            attempts[evidence["skill"]].append(evidence)
        estimates = profile(history)
        tracks = {}
        skills = {}
        for skill, comp in sessions.engine.skills.items():
            track = sessions.engine.track[skill]
            group = tracks.setdefault(track,dict(tested=0,total=0,strengths=0,gaps=0))
            group["total"] += 1
            rows = attempts[skill]
            estimate = estimates.get(skill)
            status = estimate.estimate if estimate else "unassessed"
            levels = defaultdict(lambda:dict(independent=0,correct=0,assisted=0))
            for evidence in rows:
                level = levels[evidence["difficulty"]]
                if evidence["hints_used"]:
                    level["assisted"] += 1
                else:
                    level["independent"] += 1
                    level["correct"] += evidence["correct"]
            demonstrated = Counter(r["difficulty"] for r in rows[-3:] if r["correct"] and not r["hints_used"])
            # Two independent successful tasks at or above the reported level.
            level = sorted(demonstrated.elements(),reverse=True)[1] if status=="strength" else None
            skills[skill] = dict(track=track,label=comp.labels.model_dump(), status=status,count=len(rows),
                confidence=estimate.uncertainty if estimate else None, level=level,levels=dict(levels),
                assisted=sum(bool(r["hints_used"]) for r in rows),
                strategies=dict(Counter(r["strategy"] for r in rows if r["strategy"] and not r["hints_used"])))
            group["tested"] += bool(rows)
            group["strengths"] += status=="strength"
            group["gaps"] += status=="possible_gap"
        today = programme.today()
        plan = programme.current(db,sessions.engine,planner.evidence(db,today),today)
        return dict(version=1,session=session_id,skills=skills,tracks=tracks,
                    attempts=len(history),session_attempts=sum(r["session_id"]==session_id for r in history),
                    assessed=len(estimates),total=len(skills),programme=plan,
                    review_items=completed.items(db,sessions.engine,session_id),
                    track_labels={t.id:t.labels.model_dump() for t in sessions.engine.curriculum.tracks})
