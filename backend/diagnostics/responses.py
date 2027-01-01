"""Store only the submitted mathematical payload needed for completed review."""
import re

MATH = re.compile(r"(?:[\d xX.,+*/():%≈−×·÷²³°€\-]|cm|km|см|км){1,96}")


def bounded(value):
    clean = value.strip()
    return clean if MATH.fullmatch(clean) else None


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS assessment_responses (
        evidence_id INTEGER PRIMARY KEY REFERENCES diagnostic_evidence(id),
        choice_index INTEGER, answer TEXT, step TEXT
    )""")


def record(db,evidence,question,command,curated):
    choice = command.choice if curated else (
        question.options.index(command.answer) if question.options else None)
    answer = bounded(command.answer) if choice is None else None
    step = bounded(command.step) if not curated else None
    db.execute("INSERT INTO assessment_responses VALUES(?,?,?,?)",(evidence,choice,answer,step))

