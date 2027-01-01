import sqlite3
from contextlib import closing
from pathlib import Path


def initialize(directory: Path) -> None:
    directory.mkdir(exist_ok=True)
    with closing(sqlite3.connect(directory / "tutor.sqlite3")) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT)")
        db.execute("INSERT OR IGNORE INTO metadata VALUES ('schema_version', '1')")

