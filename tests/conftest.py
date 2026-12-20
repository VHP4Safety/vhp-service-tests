"""Fixtures shared by every layer.

The populations come from services.generated.json, which scripts/build_service_list.py writes from
the catalogue, so they are whatever the catalogue says at run time and never a number fixed here:

- ``service``: every service in scope (developed in the project, or a third-party tool hosted on
  project infrastructure). The contract and reference layers report against this population.
- ``developed_service``: the in-scope services developed in the project. The documentation
  criteria (licence, DOI, responsible partner, citation file, tutorial) report against this one,
  since documenting a hosted third-party tool is its upstream's business.
- ``linked_service``: the rest of the catalogue, checked only for a link that still resolves.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import pytest

from vhptests import LIVE_COUNTS, client, load_services, record_live_count

SERVICES = load_services()
FULL = [s for s in SERVICES if s["scope"] == "full"]
DEVELOPED = [s for s in FULL if s["developed_by_vhp"]]
LINKED = [s for s in SERVICES if s["scope"] == "link-check"]


def ids(services):
    return [s["id"] for s in services]


@pytest.fixture(scope="session")
def http():
    with client() as c:
        yield c


@pytest.fixture
def service_http(service, http):
    """The shared client, or one with the service's own read timeout if services.yaml sets one.

    A service that legitimately takes longer than the default to answer would otherwise fail as a
    timeout, which says nothing about whether its answer is right.
    """
    if "timeout" not in service["config"]:
        yield http
        return
    with client(service["id"]) as c:
        yield c


POPULATIONS = {"service": FULL, "developed_service": DEVELOPED, "linked_service": LINKED}


def pytest_sessionstart(session):
    """Start every run with an empty live-counts.json.

    record_live_count merges into the file, so without this a partial run (-k, one module, a run
    that dies in collection) would leave the previous run's counts in place under the new run's
    name. Only the controller clears it; xdist workers start after it has.
    """
    if hasattr(session.config, "workerinput") or session.config.option.collectonly:
        return
    LIVE_COUNTS.unlink(missing_ok=True)


def pytest_generate_tests(metafunc):
    for name, population in POPULATIONS.items():
        if name in metafunc.fixturenames:
            metafunc.parametrize(name, population, ids=ids(population))


# Per-service outcomes of the contract and metadata layers, summed at the end of the session into
# results/live-counts.json, so that a figure like "n of 28 services serve a valid OpenAPI
# document" is read from the run that measured it. Keyed by "<layer>.<test function>".
#
# Each entry carries two denominators. "denominator" is the whole population the check runs over
# (28 in scope, 24 developed, ...). detail.applicable is that population minus the services the
# check skipped as not applicable (a service with no OpenAPI document is not asked to serve a valid
# one). A pass rate is quoted against detail.applicable ("8 of the 8 services that publish an
# OpenAPI document"); the population denominator says how many services the check could reach at
# all. An xfail (a service refusing automated clients, say) stays applicable: the check applied but
# could not be decided.
_OUTCOMES: dict[str, dict[str, str]] = defaultdict(dict)
_POPULATION_OF: dict[str, str] = {}
_LAYERS = ("contract", "metadata")


def _layer_and_key(nodeid: str):
    path, _, rest = nodeid.partition("::")
    parts = Path(path).parts
    if len(parts) < 2 or parts[0] != "tests" or parts[1] not in _LAYERS or "[" not in rest:
        return None
    function, _, param = rest.partition("[")
    return f"{parts[1]}.{function}", param.rstrip("]")


def pytest_collection_modifyitems(items):
    for item in items:
        found = _layer_and_key(item.nodeid)
        callspec = getattr(item, "callspec", None)
        if found and callspec:
            name = next((n for n in POPULATIONS if n in callspec.params), None)
            if name:
                _POPULATION_OF[found[0]] = name


def pytest_runtest_logreport(report):
    found = _layer_and_key(report.nodeid)
    if not found:
        return
    key, param = found
    xfail = hasattr(report, "wasxfail")
    if report.when == "setup" and not report.passed:
        _OUTCOMES[key][param] = "xfailed" if xfail else ("skipped" if report.skipped else "error")
    elif report.when == "call":
        if report.passed:
            _OUTCOMES[key][param] = "xpassed" if xfail else "passed"
        elif report.skipped:
            _OUTCOMES[key][param] = "xfailed" if xfail else "skipped"
        else:
            _OUTCOMES[key][param] = "failed"


def pytest_sessionfinish(session):
    if hasattr(session.config, "workerinput"):  # a pytest-xdist worker; the controller records
        return
    for key, outcomes in sorted(_OUTCOMES.items()):
        population = POPULATIONS.get(_POPULATION_OF.get(key, ""), [])
        counts: dict[str, int] = defaultdict(int)
        for outcome in outcomes.values():
            counts[outcome] += 1
        complete = len(outcomes) == len(population)
        record_live_count(
            key,
            counts.get("passed", 0),
            denominator=len(population) or len(outcomes),
            detail={
                "population": _POPULATION_OF.get(key),
                "outcomes": dict(sorted(counts.items())),
                # Only meaningful when complete: a partial run (-k, one module) leaves services out.
                "applicable": len(outcomes) - counts.get("skipped", 0),
                "complete": complete,
                "not_passed": {p: o for p, o in sorted(outcomes.items()) if o != "passed"},
            },
        )
