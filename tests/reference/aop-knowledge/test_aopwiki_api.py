"""AOP-Wiki API: the REST layer over the same store as the SPARQL endpoint (id ``aopwikiapi``).

The API is the route a service consumer takes when it does not want to write SPARQL, so the test
that matters most is that the two routes answer the same question the same way. Beyond that, the
key events and relationships of an endorsed AOP are asserted exactly, and the dataset totals
within tolerance.

Reference outputs: ``reference/aopwikiapi/dataset.json`` and
``reference/aopwikiapi/aop_42_key_events.json``, recorded at release 2026.12.14.
"""

from __future__ import annotations

import pytest

from aopknowledge_support import assert_close, assert_release_not_older, sparql
from record_goldens import AOPWIKI_COUNTS
from vhptests import load_golden, service_config

CONFIG = service_config("aopwikiapi")
BASE = CONFIG["api_base"]
AOP = CONFIG["reference_aop"]
TOLERANCE = CONFIG["count_tolerance"]


@pytest.fixture(scope="module")
def dataset_golden():
    return load_golden("aopwikiapi", "dataset.json")


@pytest.fixture(scope="module")
def aop_golden():
    return load_golden("aopwikiapi", f"aop_{AOP}_key_events.json")


def get(http, path: str):
    resp = http.get(f"{BASE}{path}")
    assert resp.status_code == 200, f"{path} returned {resp.status_code}"
    assert resp.headers.get("content-type", "").startswith("application/json"), (
        f"{path} returned {resp.headers.get('content-type')!r}, not JSON"
    )
    return resp


def test_dataset_describes_its_release_and_provenance(http, dataset_golden):
    """Every answer has to be attributable to a release, so the dataset endpoint and the
    X-Dataset-Version header have to agree and point at the recorded licence and endpoint."""
    resp = get(http, "/v1/dataset")
    body = resp.json()["data"]
    header = resp.headers.get("X-Dataset-Version")
    assert header, "no X-Dataset-Version header: a consumer cannot tell which release answered"
    assert header.startswith(body["version"]), (
        f"header {header!r} and body version {body['version']!r} disagree about the release"
    )
    assert_release_not_older(body["version"], dataset_golden["release"]["version"], "AOP-Wiki API")
    assert body["license"] == dataset_golden["license"]
    assert body["sparql_endpoint"] == dataset_golden["sparql_endpoint"]


def test_dataset_counts_within_tolerance(http, dataset_golden):
    resp = get(http, "/v1/dataset")
    counts = resp.json()["data"]["counts"]
    release = resp.json()["data"]["version"]
    for entity, expected in dataset_golden["counts"].items():
        assert entity in counts, f"the dataset endpoint stopped reporting {entity}"
        assert_close(int(counts[entity]), expected, TOLERANCE, f"API {entity}", release)


def test_api_and_sparql_agree_on_the_same_counts(http, dataset_golden):
    """Both read one store, so a disagreement means one of the two is stale or counting a
    different set. This is the check that an API consumer and a SPARQL consumer get one answer."""
    api = get(http, "/v1/dataset").json()["data"]["counts"]
    rdf = {k: int(v) for k, v in sparql(http, dataset_golden["sparql_endpoint"], AOPWIKI_COUNTS)[0].items()}
    for entity in ("aops", "key_events", "kers"):
        assert int(api[entity]) == rdf[entity], (
            f"{entity}: the API reports {api[entity]} and its own SPARQL endpoint {rdf[entity]}"
        )


def test_endorsed_aop_key_events_are_unchanged(http, aop_golden):
    """The key events of AOP 42 with their biological level and their role in the pathway."""
    resp = get(http, f"/v1/aops/{AOP}/key-events")
    body = resp.json()
    assert_release_not_older(body["meta"]["dataset_version"], aop_golden["release"], "AOP-Wiki API")
    assert body["meta"]["total"] == len(aop_golden["key_events"]), (
        f"AOP {AOP} now has {body['meta']['total']} key events, "
        f"{len(aop_golden['key_events'])} were recorded"
    )
    live = [
        {"id": ke["id"], "title": ke["title"].strip(), "level": ke["level"], "role": ke["role"]}
        for ke in sorted(body["data"], key=lambda ke: ke["id"])
    ]
    assert live == aop_golden["key_events"]


def test_endorsed_aop_relationships_are_unchanged(http, aop_golden):
    body = get(http, f"/v1/aops/{AOP}/kers").json()
    live = [
        {"id": ker["id"], "upstream": ker["upstream"]["id"], "downstream": ker["downstream"]["id"]}
        for ker in sorted(body["data"], key=lambda ker: ker["id"])
    ]
    assert live == aop_golden["key_event_relationships"]


def test_the_mie_of_the_endorsed_aop_is_reachable_from_the_key_event_route(http, aop_golden):
    """A second route to the same fact: the key event the AOP calls its MIE says so itself."""
    mie = next(ke for ke in aop_golden["key_events"] if ke["role"] == "mie")
    aops = get(http, f"/v1/key-events/{mie['id']}/aops").json()["data"]
    assert AOP in [entry["id"] for entry in aops], (
        f"KE {mie['id']} is the MIE of AOP {AOP} but /v1/key-events/{mie['id']}/aops does not "
        f"list that AOP"
    )
