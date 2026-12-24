"""One local installation is one shared team."""

from pathlib import Path

from designer import records
from planner import control


def connect(file=None):
    db = control.database(file or Path(__file__).resolve().parents[1] / "data" / "community.sqlite3")
    records.schema.create_all(db)
    return db
