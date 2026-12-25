"""Enroll a local account from a private operator terminal."""

import argparse
import getpass
import sys
import time

import pyotp
from sqlalchemy import delete, insert, select

from enterprise.storage import connect
from planner import control


def set_factor(engine, name, seed=None, code=""):
    now = int(time.time())
    if seed and not (
        len(code) == 6
        and code.isascii()
        and code.isdigit()
        and pyotp.TOTP(seed).verify(code, for_time=now)
    ):
        raise ValueError("Code did not match. Enrollment unchanged.")
    with engine.begin() as db:
        if not db.scalar(select(control.accounts.c.name).where(control.accounts.c.name == name)):
            raise ValueError("Unknown account.")
        db.execute(delete(control.factors).where(control.factors.c.name == name))
        if seed:
            db.execute(insert(control.factors).values(name=name, seed=seed, last=now // 30))
        db.execute(delete(control.sessions).where(control.sessions.c.name == name))
        control.audit(db, "operator", "MFA_ENROLLED" if seed else "MFA_RESET", name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["enroll", "reset"])
    parser.add_argument("name")
    args = parser.parse_args()
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        parser.error("Use a private interactive terminal.")
    engine = connect()
    try:
        if args.action == "enroll":
            seed = pyotp.random_base32()
            print("Private authenticator setup key (time based, 6 digits, 30 seconds):", seed)
            set_factor(engine, args.name, seed, getpass.getpass("Current code: "))
            print("Enrolled. Wait for the next code before signing in. Close this terminal.")
        elif input("Type the account name to remove its authenticator: ") == args.name:
            set_factor(engine, args.name)
            print("Factor removed. Enroll a replacement immediately.")
    except ValueError as exc:
        parser.error(str(exc))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
