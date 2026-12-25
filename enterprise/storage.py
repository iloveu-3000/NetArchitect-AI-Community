"""One local installation is one shared team."""

from pathlib import Path

from designer import records
from planner import control

DATABASE = Path(__file__).resolve().parents[1] / "data" / "community.sqlite3"


def connect(file=None):
    db = control.database(file or DATABASE)
    records.schema.create_all(db)
    return db
