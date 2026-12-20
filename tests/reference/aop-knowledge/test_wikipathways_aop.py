"""WikiPathways AOP Portal (catalogue id ``wikipathways_aop``).

The catalogue URL ``https://aop.wikipathways.org/`` is not the portal: it is a six-line redirect
stub that sends a browser to the WikiPathways AOP community page. There is no API at that host, so
the machine-readable route to the same content is the WikiPathways SPARQL endpoint, where the
collection is the set of pathways tagged ``wp:Curation:AOP``. Both are tested: the stub for still
pointing where the catalogue means, the endpoint for the content.

Reference output: ``reference/wikipathways_aop/aop_collection.json``, recorded against WikiPathways
RDF release 20261210.
"""

from __future__ import annotations

import pytest

from aopknowledge_support import assert_close, assert_release_not_older, sparql
from record_goldens import WP_COLLECTION, WP_PATHWAY, WP_RELEASE
from vhptests import load_golden, service_config

CONFIG = service_config("wikipathways_aop")
ENDPOINT = CONFIG["sparql"]
TOLERANCE = CONFIG["count_tolerance"]
PATHWAYS = [CONFIG["reference_pathway"], CONFIG["kidney_pathway"]]


@pytest.fixture(scope="module")
def golden():
    return load_golden("wikipathways_aop", "aop_collection.json")


@pytest.fixture(scope="module")
def live_release(http, golden):
    rows = sparql(http, ENDPOINT, WP_RELEASE % CONFIG)
    assert rows, f"no void:Dataset with a creation date in {CONFIG['void_graph']}"
    return rows[0]


def test_catalogue_url_still_points_at_the_community_page(http, golden):
    """The catalogue sends users to a subdomain that only redirects. If the target moves and the
    stub is not updated, the catalogue entry is a dead end with an HTTP 200."""
    resp = http.get(CONFIG["portal"])
    assert resp.status_code == 200, f"{CONFIG['portal']} returned {resp.status_code}"
    target = golden["portal"]["redirects_to"]
    assert target in resp.text, (
        f"the stub at {CONFIG['portal']} no longer points at {target}; the catalogue URL for this "
        f"service leads nowhere"
    )
    landing = http.get(target)
    assert landing.status_code == 200, f"{target} returned {landing.status_code}"
    assert "Adverse Outcome Pathway" in landing.text, (
        f"{target} no longer presents itself as the AOP community page"
    )


def test_release_is_dated_and_moves_forward(live_release, golden):
    """WikiPathways RDF is published as dated releases; the VoID graph is where a consumer reads
    which one answered."""
    live = live_release["created"][:10]
    assert_release_not_older(live, golden["release"]["created"][:10], "WikiPathways RDF")
    assert live_release["dataset"].startswith("https://data.wikipathways.org/"), (
        f"the release names itself {live_release['dataset']!r}, which is not a WikiPathways dump"
    )


def test_aop_collection_size_within_tolerance(http, golden, live_release):
    """How many pathways carry the AOP curation tag. Curators add to this, so it is checked
    loosely, but a collapse to a handful means the tag or the query broke."""
    live = int(sparql(http, ENDPOINT, WP_COLLECTION)[0]["pathways"])
    assert_close(
        live,
        golden["pathways_in_collection"],
        TOLERANCE,
        "pathways tagged Curation:AOP",
        live_release["created"][:10],
    )


@pytest.mark.parametrize("wp", PATHWAYS)
def test_reference_pathway_content(http, golden, wp, live_release):
    """One pathway of the collection, by identifier. The title and the organism are fixed; the node
    and interaction counts move when a curator edits the pathway, so they are checked within
    tolerance and the revision is reported rather than asserted."""
    expected = golden["pathways"][wp]
    rows = sparql(http, ENDPOINT, WP_PATHWAY % {"wp": wp})
    assert len(rows) == 1, (
        f"{wp} resolved to {len(rows)} pathways in the AOP collection, expected one; it may have "
        f"lost the Curation:AOP tag"
    )
    row = rows[0]
    assert row["title"] == expected["title"], (
        f"{wp} is now titled {row['title']!r}, recorded was {expected['title']!r}"
    )
    assert row["organism"] == expected["organism"]
    revision = row["pathway"].rsplit("_", 1)[-1]
    release = f"{live_release['created'][:10]} ({revision}, recorded {expected['revision']})"
    assert_close(int(row["data_nodes"]), expected["data_nodes"], TOLERANCE, f"{wp} data nodes", release)
    assert_close(
        int(row["interactions"]), expected["interactions"], TOLERANCE, f"{wp} interactions", release
    )


def test_the_kidney_pathway_is_in_the_collection(http):
    """D1.3.3 uses the kidney strand, so the kidney member of the collection is named explicitly
    rather than left to whichever pathway happens to be first. Asked of the live endpoint: the
    configured identifier must still be in the AOP collection and still be the Fanconi syndrome
    pathway."""
    wp = CONFIG["kidney_pathway"]
    rows = sparql(http, ENDPOINT, WP_PATHWAY % {"wp": wp})
    assert len(rows) == 1, f"{wp} resolved to {len(rows)} pathways in the AOP collection, expected one"
    assert "Fanconi syndrome" in rows[0]["title"], (
        f"{wp} is configured as the kidney AOP pathway but is titled {rows[0]['title']!r}"
    )
