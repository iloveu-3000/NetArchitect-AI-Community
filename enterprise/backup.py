"""Create an encrypted snapshot or verify it by restoring a new SQLite file."""

import argparse
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from enterprise.storage import DATABASE

LIMIT = 64 * 1024 * 1024
MAGIC = b"NA-COMMUNITY-1\n"


def exclusive(path, content):
    with open(path, "xb", opener=lambda name, flags: os.open(name, flags, 0o600)) as f:
        f.write(content)
        f.flush()
        os.fsync(f.fileno())


def keyfile(path):
    exclusive(path, Fernet.generate_key())


def check(db):
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("SQLite integrity check failed.")
    required = {"na_accounts", "na_sessions", "design_projects", "design_revisions", "design_events"}
    if not required.issubset(
        row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
    ):
        raise ValueError("This is not a Community project database.")
    if db.execute(
        "SELECT 1 FROM design_projects p LEFT JOIN design_revisions r ON p.id=r.project_id AND p.latest=r.number WHERE r.number IS NULL LIMIT 1"
    ).fetchone():
        raise ValueError("A project has no current revision.")


def cipher(key):
    if Path(key).stat().st_size != 44:
        raise ValueError("Invalid key size.")
    return Fernet(Path(key).read_bytes())


def snapshot(source, target, key):
    crypto = cipher(key)
    with (
        closing(sqlite3.connect(Path(source).resolve().as_uri() + "?mode=ro", uri=True)) as original,
        closing(sqlite3.connect(":memory:")) as copy,
    ):

        def progress(status, remaining, total):
            if total * size > LIMIT:
                raise ValueError("Database exceeds the 64 MiB backup limit.")

        size = original.execute("PRAGMA page_size").fetchone()[0]
        original.backup(copy, pages=128, progress=progress)
        check(copy)
        copy.execute("DELETE FROM na_sessions")
        copy.commit()
        copy.execute("VACUUM")
        raw = copy.serialize()
        if len(raw) > LIMIT:
            raise ValueError("Database exceeds the 64 MiB backup limit.")
        exclusive(target, crypto.encrypt(MAGIC + raw))


def restore(source, target, key):
    if Path(source).stat().st_size > 2 * LIMIT:
        raise ValueError("Archive too large.")
    try:
        data = cipher(key).decrypt(Path(source).read_bytes())
    except InvalidToken:
        raise ValueError("Wrong key or damaged backup.") from None
    if not data.startswith(MAGIC) or len(data) > LIMIT + len(MAGIC):
        raise ValueError("Unsupported backup.")
    raw = data[len(MAGIC) :]
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(raw)
        check(db)
        if db.execute("SELECT 1 FROM na_sessions LIMIT 1").fetchone():
            raise ValueError("Unexpected live sessions.")
    if any(Path(str(target) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
        raise ValueError("Choose a fresh destination without SQLite side files.")
    exclusive(target, raw)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("key").add_argument("path", type=Path)
    create = actions.add_parser("create")
    create.add_argument("path", type=Path)
    create.add_argument("--source", type=Path, default=DATABASE)
    read = actions.add_parser("restore")
    read.add_argument("path", type=Path)
    read.add_argument("--out", type=Path, required=True)
    for p in [create, read]:
        p.add_argument("--key", type=Path, required=True)
    a = parser.parse_args()
    try:
        if a.action == "key":
            keyfile(a.path)
        elif a.action == "create":
            snapshot(a.source, a.path, a.key)
        else:
            restore(a.path, a.out, a.key)
    except (OSError, sqlite3.Error, ValueError) as exc:
        parser.error(str(exc))
    print("Created a new file. Keep keys separate from encrypted backups.")


if __name__ == "__main__":
    main()
