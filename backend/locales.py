"""Display-only translations. Grading always uses the stored task and option order."""
import json
from pathlib import Path

BANK = json.loads((Path(__file__).parent/"diagnostics/translations.json").read_text("utf8"))


def curated_text(question, shown):
    return {lang: dict(prompt=row["prompt"], options=row["options"],
                       hints=[row["hint"]] if shown else [])
            for lang,row in BANK[question.id].items()}


def generated_text(task, shown):
    from .exercises.generate import generate
    result = {}
    for lang in ("ru","de","en"):
        item = task if task.language==lang else generate(task.skill,task.difficulty,task.seed,lang)
        if item.id == task.id and item.version == task.version:
            result[lang] = dict(prompt=item.prompt,options=item.options,hints=item.hints[:shown])
    return result

