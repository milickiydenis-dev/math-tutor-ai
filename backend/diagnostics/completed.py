"""Verified item review for completed assessments only."""
from ..exercises import store
from ..locales import curated_text


def items(db,engine,session_id):
    complete = db.execute("SELECT status FROM diagnostic_sessions WHERE id=?",(session_id,)).fetchone()
    if not complete or complete["status"]!="complete":
        return []
    evidence = db.execute("""SELECT e.*,r.choice_index,r.answer,r.step FROM diagnostic_evidence e
        LEFT JOIN assessment_responses r ON r.evidence_id=e.id
        WHERE e.session_id=? ORDER BY e.id""",(session_id,))
    result = []
    for row in evidence:
        base = engine.bank.get(row["question_id"])
        curated = base is not None
        base = base if curated else store.load(db,row["question_id"])
        if base is None:
            continue
        languages = {}
        for lang in ("ru","en","de"):
            if curated:
                localized = (dict(prompt=base.prompt,options=base.options,hints=[base.hint]) if lang=="ru"
                             else curated_text(base,1)[lang])
                options = localized["options"]
                prompt,steps,solutions = localized["prompt"],localized["hints"],[options[base.key]]
            else:
                candidate = store.generate(base.skill,base.difficulty,base.seed,lang)
                if (candidate.id,candidate.version)!=(base.id,base.version):
                    if lang!=base.language:
                        continue
                    candidate = base
                options,prompt = candidate.options,candidate.prompt
                steps,solutions = candidate.steps,candidate.solutions
            choice = row["choice_index"]
            submitted = options[choice] if choice is not None and 0<=choice<len(options) else row["answer"]
            languages[lang] = dict(prompt=prompt,steps=steps,solutions=solutions,submitted=submitted,
                                   submitted_step=row["step"])
        result.append(dict(id=row["id"],skill=row["skill"],correct=bool(row["correct"]),
                           assisted=bool(row["hints_used"]),translations=languages))
    return result


def preferred(rows):
    return next((row for row in rows if not row["correct"]),
                next((row for row in rows if row["assisted"]),rows[0] if rows else None))

