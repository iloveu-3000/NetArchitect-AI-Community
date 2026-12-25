"""Repeat local calculations on fictional inventories, optionally via the loopback API."""

import argparse
import json
import time
from http.client import HTTPConnection
from math import ceil
from pathlib import Path
from statistics import median

from designer.models import Department
from enterprise import __version__
from enterprise.planning import plan_project
from enterprise.scenarios import build


def large():
    doc = build(98)
    doc.sites = [doc.sites[0].model_copy(deep=True) for _ in range(12)]
    for i, site in enumerate(doc.sites):
        site.name = f"Office {i + 1}"
        site.growth = 0
        site.mbps = 1000 if i == 0 else 60
        site.length = site.width = 0
        site.departments = [
            Department(name=f"Team {j}", items=[dict(kind="wired", name="Desktop", count=12)])
            for j in range(1, 33)
        ]
    return doc


def calculate(doc, web):
    doc.acknowledged = True
    started = time.perf_counter()
    if web:
        conn = HTTPConnection("127.0.0.1", 8060, timeout=30)
        try:
            conn.request(
                "POST",
                "/api/preview",
                doc.model_dump_json().encode(),
                {"Content-Type": "application/json"},
            )
            response = conn.getresponse()
            if response.status != 200:
                raise RuntimeError(
                    f"Preview returned {response.status}. Use a local guest test instance."
                )
            result = json.loads(response.read())
        finally:
            conn.close()
    else:
        result = plan_project(doc)
    elapsed = time.perf_counter() - started
    if (
        result["errors"]
        or result.get("planner_version") != __version__
        or not all(c["passed"] for c in result["audit"])
    ):
        raise RuntimeError("Plan failed or mismatched local software version.")
    return elapsed, result["simulation"]["design"], result["summary"]


def measure(web, count, hours):
    start = time.monotonic()
    baseline = {}
    for name, doc, limit in [("small", build(1), 2), ("medium", build(91), 5), ("capacity", large(), 15)]:
        samples = []
        for _ in range(3):
            duration, _, stats = calculate(doc, web)
            if duration >= limit:
                raise RuntimeError(f"{name} exceeded {limit} seconds.")
            samples.append(duration)
        baseline[name] = dict(
            devices=stats["devices"],
            sites=stats["sites"],
            departments=stats["departments"],
            worst_seconds=round(max(samples), 5),
            limit_seconds=limit,
        )
    elapsed = []
    known = {}
    started = time.monotonic()
    while len(elapsed) < count or time.monotonic() - started < hours * 3600:
        key = 1 + len(elapsed) % 100
        duration, design, stats = calculate(build(key), web)
        if known.setdefault(key, (design, stats)) != (design, stats):
            raise RuntimeError(f"Inconsistent calculation for fixture {key}.")
        elapsed.append(duration)
        if hours and time.monotonic() - started < hours * 3600:
            time.sleep(min(30, 3600 * hours / count))
    ordered = sorted(elapsed)
    return dict(
        version=__version__,
        mode="loopback HTTP" if web else "engine",
        baseline=baseline,
        repeated=len(elapsed),
        distinct=len(known),
        errors=0,
        median_ms=round(1000 * median(elapsed), 2),
        p95_ms=round(1000 * ordered[ceil(len(elapsed) * 0.95) - 1], 2),
        max_ms=round(1000 * max(elapsed), 2),
        duration_seconds=round(time.monotonic() - start, 3),
        target_hours=hours,
    )


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--web", action="store_true")
    args.add_argument("--hours", type=int, default=0, choices=range(25))
    args.add_argument("--runs", type=int, default=1000)
    args.add_argument("--report", type=Path)
    a = args.parse_args()
    if not 1 <= a.runs <= 100000 or (a.report and a.report.exists()):
        args.error("Use 1 to 100000 runs and a fresh report filename.")
    report = json.dumps(measure(a.web, a.runs, a.hours), indent=2)
    if a.report:
        with a.report.open("x", encoding="utf8") as f:
            f.write(report)
    print(report)
