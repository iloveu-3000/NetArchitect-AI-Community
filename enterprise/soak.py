"""Continuous local HTTP release trial, isolated from the user's normal project library."""

import argparse
import json
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import uvicorn

from enterprise import __version__
from enterprise.endurance import calculate
from enterprise.scenarios import build
from enterprise.server import create_app

DAY = 86400
INTERVAL = 20
MAX_GAP = 45


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def verify(path, revision):
    """Review every sample, never infer uptime from only the first and last timestamps."""
    first = prior = None
    designs = {}
    finished = False
    with path.open(encoding="utf8") as f:
        for index, line in enumerate(f):
            current = json.loads(line)
            require(not finished and current["kind"] == "sample", "Unexpected or failed sample")
            require(current["version"] == __version__ and current["revision"] == revision, "Wrong build")
            require(
                current["n"] == index + 1 and current["case"] == 1 + index % 100,
                "Missing or reordered samples",
            )
            require(0 <= current["latency"] < 15, "Latency outside the acceptance limit")
            require(
                re.fullmatch("[a-f0-9]{64}", current["design"])
                and designs.setdefault(current["case"], current["design"]) == current["design"],
                "Inconsistent plan",
            )
            if first is None:
                first = current
            if prior:
                require(first["run"] == current["run"], "Different processes")
                seconds = current["elapsed"] - prior["elapsed"]
                wall = (
                    datetime.fromisoformat(current["utc"]) - datetime.fromisoformat(prior["utc"])
                ).total_seconds()
                require(
                    0 < seconds <= MAX_GAP and 0 < wall <= MAX_GAP and abs(seconds - wall) < 3,
                    "Interrupted sample stream",
                )
            prior = current
            finished = current["complete"] is True
    require(bool(prior and finished and len(designs) == 100), "Incomplete stability window")
    real = (datetime.fromisoformat(prior["utc"]) - datetime.fromisoformat(first["utc"])).total_seconds()
    runtime = prior["elapsed"] - first["elapsed"]
    require(min(real, runtime) >= DAY and prior["n"] >= DAY // MAX_GAP + 1, "Less than 24 hours")
    return dict(
        status="passed",
        version=__version__,
        revision=revision,
        samples=prior["n"],
        start=first["utc"],
        end=prior["utc"],
        duration_seconds=runtime,
        errors=0,
    )


def monitor(path, revision, smoke):
    require(re.fullmatch("[a-f0-9]{40}", revision), "Supply a full source commit")
    with TemporaryDirectory() as tmp, path.open("x", encoding="utf8", buffering=1) as stream:
        app = create_app(Path(tmp) / "soak.sqlite3")
        server = uvicorn.Server(
            uvicorn.Config(app, host="127.0.0.1", port=8060, log_level="error", access_log=False)
        )
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        try:
            for _ in range(200):
                if server.started or not thread.is_alive():
                    break
                time.sleep(0.05)
            require(server.started and thread.is_alive(), "Isolated HTTP server failed to start")
            run = uuid4().hex
            designs = {}
            n = 0
            first = previous = None
            while True:
                case = 1 + n % 100
                latency, design, _ = calculate(build(case), True)
                require(thread.is_alive() and latency < 15, "Server stopped or exceeded 15 seconds")
                require(
                    designs.setdefault(case, design) == design, "Inconsistent repeated project result"
                )
                mono = time.monotonic()
                utc = timestamp()
                wall = datetime.fromisoformat(utc).timestamp()
                if first is None:
                    first = (mono, wall)
                if previous:
                    interval = mono - previous[0]
                    real = wall - previous[1]
                    require(
                        0 < interval <= MAX_GAP and 0 < real <= MAX_GAP and abs(interval - real) < 3,
                        "Timing gap or clock discontinuity. Restart a full window.",
                    )
                previous = (mono, wall)
                n += 1
                elapsed = mono - first[0]
                done = not smoke and min(elapsed, wall - first[1]) >= DAY
                entry = dict(
                    kind="sample",
                    n=n,
                    case=case,
                    run=run,
                    revision=revision,
                    version=__version__,
                    utc=utc,
                    elapsed=elapsed,
                    latency=latency,
                    design=design,
                    complete=done,
                )
                stream.write(json.dumps(entry) + "\n")
                if done or n == 1 or n % 30 == 0:
                    print(utc, "samples", n, "seconds", round(elapsed), flush=True)
                if done or smoke and n >= 3:
                    break
                time.sleep(0.1 if smoke else INTERVAL)
        except Exception as error:
            stream.write(
                json.dumps(dict(kind="failed", utc=timestamp(), reason=type(error).__name__)) + "\n"
            )
            raise
        finally:
            server.should_exit = True
            thread.join(timeout=10)
    if not smoke:
        print(json.dumps(verify(path, revision)), flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=("run", "verify", "smoke"))
    cli.add_argument("journal", type=Path)
    cli.add_argument("--revision", required=True)
    args = cli.parse_args()
    if args.mode == "verify":
        print(json.dumps(verify(args.journal, args.revision)))
    else:
        monitor(args.journal, args.revision, args.mode == "smoke")
