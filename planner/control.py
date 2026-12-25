"""Local identities, short-lived sessions and review permissions."""

import hashlib
import secrets
import time
from pathlib import Path

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import (
    URL,
    Column,
    Float,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    delete,
    insert,
    select,
    update,
)
from sqlalchemy.exc import IntegrityError

meta = MetaData()
accounts = Table(
    "na_accounts",
    meta,
    Column("name", String(32), primary_key=True),
    Column("role", String(16), nullable=False),
    Column("password", Text, nullable=False),
)
factors = Table(
    "na_factors",
    meta,
    Column("name", String(32), primary_key=True),
    Column("seed", String(64), nullable=False),
    Column("last", Integer, nullable=False),
)
sessions = Table(
    "na_sessions",
    meta,
    Column("digest", String(64), primary_key=True),
    Column("name", String(32), nullable=False),
    Column("expires", Float, nullable=False),
)
events = Table(
    "na_events",
    meta,
    Column("id", Integer, primary_key=True),
    Column("change_id", Integer),
    Column("at", Float, nullable=False),
    Column("actor", String(32), nullable=False),
    Column("action", String(48), nullable=False),
    Column("note", Text, nullable=False),
)
hasher = PasswordHasher()
DUMMY = hasher.hash(secrets.token_urlsafe(32))


class Rule(Exception):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def database(file=None):
    file = Path(file or "data/community.sqlite3")
    file.parent.mkdir(parents=True, exist_ok=True)
    url = URL.create("sqlite", database=str(file))
    engine = create_engine(url, pool_pre_ping=True, hide_parameters=True)
    meta.create_all(engine)
    return engine


def audit(db, name, action, note="", ref=None):
    db.execute(insert(events).values(change_id=ref, at=time.time(), actor=name, action=action, note=note))


def register(engine, name, role, password):
    import re

    if role not in ("engineer", "reviewer") or not re.fullmatch(r"[a-z][a-z0-9_-]{2,31}", name):
        raise ValueError("Use a lowercase account name and the engineer or reviewer role.")
    if not 15 <= len(password) <= 128 or not password.strip():
        raise ValueError("Use a unique passphrase of 15 to 128 characters.")
    try:
        with engine.begin() as db:
            db.execute(insert(accounts).values(name=name, role=role, password=hasher.hash(password)))
            audit(db, name, "ACCOUNT_CREATED", role)
    except IntegrityError:
        raise ValueError("Account name already exists.") from None


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def login(engine, name, password, code=""):
    now = time.time()
    with engine.connect() as db:
        blocked = db.execute(
            select(events.c.id)
            .where(events.c.actor == name, events.c.at > now - 60, events.c.action == "LOGIN_FAILED")
            .limit(5)
        ).all()
        if len(blocked) >= 5:
            raise Rule(429, "Wait a minute before trying again.")
        account = db.execute(select(accounts).where(accounts.c.name == name)).mappings().first()
    try:
        hasher.verify(account["password"] if account else DUMMY, password)
    except VerifyMismatchError:
        account = None
    token = secrets.token_urlsafe(36)
    with engine.begin() as db:
        db.execute(delete(sessions).where(sessions.c.expires <= now))
        seed = db.scalar(select(factors.c.seed).where(factors.c.name == name)) if account else None
        if seed:
            slot = int(now) // 30
            if not (
                code.isascii()
                and code.isdigit()
                and len(code) == 6
                and pyotp.TOTP(seed).verify(code, for_time=int(now))
                and db.execute(
                    update(factors).where(factors.c.name == name, factors.c.last < slot).values(last=slot)
                ).rowcount
                == 1
            ):
                account = None
        if not account:
            audit(db, name, "LOGIN_FAILED")
        else:
            db.execute(insert(sessions).values(digest=digest(token), name=name, expires=now + 1800))
            audit(db, name, "LOGIN")
    if not account:
        raise Rule(401, "Check your account, passphrase and authenticator code.")
    return dict(name=name, role=account["role"], token=token, expires=now + 1800)


def identify(engine, token):
    with engine.connect() as db:
        row = db.execute(
            select(accounts.c.name, accounts.c.role)
            .join(sessions, sessions.c.name == accounts.c.name)
            .where(sessions.c.digest == digest(token), sessions.c.expires > time.time())
        ).first()
    if not row:
        raise Rule(401, "Please sign in again.")
    return dict(name=row.name, role=row.role)


def logout(engine, user, token):
    with engine.begin() as db:
        db.execute(delete(sessions).where(sessions.c.digest == digest(token)))
        audit(db, user["name"], "LOGOUT")


def require(user, role):
    if user["role"] != role:
        raise Rule(403, f"This step requires the {role} role.")
