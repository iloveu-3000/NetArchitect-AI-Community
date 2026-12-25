"""Unit fixtures exercise rejection rules. No result from this module is field or elapsed-time evidence."""

import json

import pytest

from enterprise import __version__, soak


def test_no_shortcuts(tmp_path):
    path = tmp_path / "trial.jsonl"
    rev = "a" * 40
    start = dict(
        kind="sample",
        version=__version__,
        revision=rev,
        run="test",
        n=1,
        case=1,
        latency=0.1,
        design="a" * 64,
        utc="2026-01-01T00:00:00+00:00",
        elapsed=0,
        complete=False,
    )
    next_row = dict(start, n=2, case=2, elapsed=20, utc="2026-01-01T00:00:20+00:00")
    for update, message in [
        ({}, "Incomplete"),
        ({"complete": True}, "Incomplete"),
        ({"revision": "b" * 40}, "Wrong build"),
        ({"run": "other"}, "Different processes"),
        ({"n": 4}, "Missing"),
        ({"elapsed": 86401}, "Interrupted"),
        ({"utc": "2026-01-02T00:00:00+00:00"}, "Interrupted"),
        ({"latency": 19}, "Latency"),
        ({"kind": "failed"}, "failed sample"),
    ]:
        path.write_text(
            json.dumps(start) + "\n" + json.dumps(dict(next_row, **update)) + "\n", encoding="utf8"
        )
        with pytest.raises(ValueError, match=message):
            soak.verify(path, rev)
