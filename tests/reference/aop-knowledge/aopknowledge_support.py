"""Helpers shared by the reference tests of the AOP knowledge stack.

The data behind these five services is reloaded on a schedule, so a reference test has to say
which part of an answer is fixed and which part is allowed to move:

- *fixed*: the membership of an endorsed AOP, the named graphs of an endpoint, the counts of a
  historical snapshot, the label of a glossary term. A change there is a regression.
- *moving*: the totals of a dataset that grows with every reload. Those are checked against the
  recorded value within the tolerance in ``services.d/aop-knowledge.yaml``, and the release the
  recorded value came from is checked not to have gone backwards.
"""

from __future__ import annotations

import datetime as dt

RELEASE_FORMATS = ("%Y.%m.%d", "%Y-%m-%d")


def sparql(http, endpoint: str, query: str) -> list[dict]:
    """Run a SPARQL SELECT and return its bindings as plain dictionaries of lexical values."""
    resp = http.get(
        endpoint,
        params={"query": query},
        headers={"Accept": "application/sparql-results+json"},
    )
    assert resp.status_code == 200, f"{endpoint} returned {resp.status_code} for a SELECT query"
    ctype = resp.headers.get("content-type", "")
    assert "sparql-results+json" in ctype or "application/json" in ctype, (
        f"{endpoint} answered a SPARQL query with {ctype!r}"
    )
    return [{k: v["value"] for k, v in row.items()} for row in resp.json()["results"]["bindings"]]


def within(actual: float, expected: float, tolerance: float) -> bool:
    """Is a live count close enough to the recorded one? One unit of slack for small numbers."""
    return abs(actual - expected) <= max(1.0, abs(expected) * tolerance)


def assert_close(actual: int, expected: int, tolerance: float, what: str, release: str) -> None:
    assert within(actual, expected, tolerance), (
        f"{what}: {actual} live, {expected} recorded at release {release}, "
        f"outside the {tolerance:.0%} tolerance. Either the data moved a long way (re-record with "
        f"tests/reference/aop-knowledge/record_goldens.py) or the service is answering wrongly."
    )


def parse_release(value: str) -> dt.date:
    """A release string as a date. Accepts 2026.12.14, 2026-12-14 and 2026.12.14-<commit>."""
    stem = value.split("-", 1)[0] if value.count("-") and "." in value else value
    for fmt in RELEASE_FORMATS:
        try:
            return dt.datetime.strptime(stem, fmt).date()
        except ValueError:
            continue
    raise AssertionError(f"release {value!r} is not a date in any of {RELEASE_FORMATS}")


def assert_release_not_older(live: str, recorded: str, what: str) -> None:
    """A reload moves a release forward. Going backwards means a stale or wrong reload."""
    live_date, recorded_date = parse_release(live), parse_release(recorded)
    assert live_date >= recorded_date, (
        f"{what}: live release {live} is older than the recorded {recorded}; the service is "
        f"serving data from before the reference run"
    )
