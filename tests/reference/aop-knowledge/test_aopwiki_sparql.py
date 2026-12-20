"""AOP-Wiki RDF: the SPARQL endpoint behind the Snorql UI (catalogue id ``aopwiki``).

The endpoint is reloaded weekly, so these tests separate the two kinds of answer it gives. The
shape of the store (which named graphs it holds, which release it declares) and the membership of
an OECD-endorsed AOP are fixed, and are asserted exactly. The totals grow with every reload and
are asserted against the recorded value within tolerance.

Reference outputs: ``reference/aopwiki/endpoint_shape.json`` and
``reference/aopwiki/aop_42_structure.json``, both recorded at release 2026.12.14.
"""

from __future__ import annotations

import pytest

from aopknowledge_support import assert_close, assert_release_not_older, sparql
from record_goldens import (
    AOP_ANCHORS,
    AOP_KERS,
    AOP_MEMBERSHIP,
    AOPWIKI_COUNTS,
    AOPWIKI_GRAPHS,
    AOPWIKI_RELEASE,
    local,
)
from vhptests import load_golden, service_config

CONFIG = service_config("aopwiki")
ENDPOINT = CONFIG["sparql"]
AOP = CONFIG["reference_aop"]
TOLERANCE = CONFIG["count_tolerance"]


@pytest.fixture(scope="module")
def shape():
    return load_golden("aopwiki", "endpoint_shape.json")


@pytest.fixture(scope="module")
def structure():
    return load_golden("aopwiki", f"aop_{AOP}_structure.json")


@pytest.fixture(scope="module")
def live_release(http):
    rows = sparql(http, ENDPOINT, AOPWIKI_RELEASE % CONFIG)
    assert rows, (
        f"the VoID graph {CONFIG['void_graph']} declares no pav:version for "
        f"{CONFIG['void_dataset']}; nothing downstream can pin a release"
    )
    return rows[0]


def test_release_is_declared_and_moves_forward(live_release, shape):
    """The endpoint publishes the release it is serving, and it is not older than the reference."""
    assert_release_not_older(live_release["version"], shape["release"]["version"], "AOP-Wiki RDF")
    assert live_release["created_on"], "the release carries no pav:createdOn date"


def test_named_graphs_are_still_served(http, shape):
    """Every graph the reference run found is still there. A missing graph breaks every query
    written against it, which is how a half-finished reload shows itself."""
    live = {row["g"] for row in sparql(http, ENDPOINT, AOPWIKI_GRAPHS)}
    missing = sorted(set(shape["named_graphs"]) - live)
    assert not missing, f"named graphs gone from the endpoint since the reference run: {missing}"


def test_entity_counts_within_tolerance(http, shape, live_release):
    """AOPs, key events and key event relationships, against the recorded totals."""
    counts = {k: int(v) for k, v in sparql(http, ENDPOINT, AOPWIKI_COUNTS)[0].items()}
    for entity, expected in shape["counts"].items():
        assert_close(counts[entity], expected, TOLERANCE, f"AOP-Wiki {entity}", live_release["version"])


def test_endorsed_aop_structure_is_unchanged(http, structure):
    """AOP 42 is OECD endorsed and out of curation, so its key events and the edges between them
    are a fixed answer. A reload that changes them has changed the data, not the AOP."""
    anchors = sparql(http, ENDPOINT, AOP_ANCHORS % {"aop": AOP})
    assert len(anchors) == 1, f"AOP {AOP} resolved to {len(anchors)} descriptions, expected one"
    assert anchors[0]["title"] == structure["title"]
    assert local(anchors[0]["mie"]) == structure["molecular_initiating_event"]
    assert local(anchors[0]["ao"]) == structure["adverse_outcome"]

    live_kes = {
        str(local(row["ke"])): row.get("label", "").strip()
        for row in sparql(http, ENDPOINT, AOP_MEMBERSHIP % {"aop": AOP})
    }
    assert live_kes == structure["key_events"], (
        f"the key events of AOP {AOP} differ from the reference recorded at release "
        f"{structure['release']['version']}"
    )

    live_kers = {
        str(local(row["ker"])): [local(row["upstream"]), local(row["downstream"])]
        for row in sparql(http, ENDPOINT, AOP_KERS % {"aop": AOP})
    }
    assert live_kers == structure["key_event_relationships"], (
        f"the key event relationships of AOP {AOP} differ from the reference"
    )


def test_every_edge_of_the_endorsed_aop_joins_two_of_its_key_events(http):
    """The endpoint's own answer is consistent: the upstream and downstream ends of each
    relationship it returns for the AOP are key events it returns for the same AOP. Asked of the
    live endpoint and not of the recording, so a reload that left dangling relationships fails here
    even if the recording were re-made from it."""
    members = {str(local(row["ke"])) for row in sparql(http, ENDPOINT, AOP_MEMBERSHIP % {"aop": AOP})}
    kers = sparql(http, ENDPOINT, AOP_KERS % {"aop": AOP})
    assert members and kers, f"AOP {AOP} returned {len(members)} key events and {len(kers)} relationships"
    for row in kers:
        ker, upstream, downstream = local(row["ker"]), local(row["upstream"]), local(row["downstream"])
        assert str(upstream) in members, f"KER {ker} starts outside AOP {AOP}: KE {upstream}"
        assert str(downstream) in members, f"KER {ker} ends outside AOP {AOP}: KE {downstream}"
