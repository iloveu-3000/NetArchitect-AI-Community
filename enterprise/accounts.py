"""Create a local designer identity with a private terminal prompt."""

import argparse
import getpass
import sys

from enterprise.storage import connect
from planner import control


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=["engineer", "reviewer"])
    parser.add_argument("name")
    args = parser.parse_args()
    if not sys.stdin.isatty():
        raise SystemExit("Use an interactive PowerShell window.")
    password = getpass.getpass("New account passphrase (15–128 characters): ")
    if password != getpass.getpass("Repeat passphrase: "):
        raise SystemExit("Passphrases differ.")
    db = connect()
    try:
        control.register(db, args.name, args.role, password)
    except ValueError as error:
        raise SystemExit(str(error)) from None
    finally:
        db.dispose()
    print("Team account created.")


if __name__ == "__main__":
    main()
