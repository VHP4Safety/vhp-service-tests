"""AOP-Wiki RDF Explorer: the Snorql UI half of catalogue record ``aopwiki``.

The catalogue entry for this service is a browser interface and the endpoint behind it, and the
two fail separately. The endpoint can answer every query while the page that most users reach it
through has lost the scripts that make it a query editor, which is an HTTP 200 with nothing
working. These tests therefore fetch the page, fetch each script it depends on, and check the
curated example queries it offers, which the endpoint publishes as SHACL ``sh:select`` in a
``.well-known`` graph.

Reference output: ``reference/aopwiki/snorql_ui.json``, recorded on 20 December 2026 against
release 2026.12.19 of the endpoint behind the page. The page itself carries no release.
"""

from __future__ import annotations

import pytest

from aopknowledge_support import assert_close, assert_release_not_older, sparql
from record_goldens import AOPWIKI_EXAMPLES, AOPWIKI_RELEASE
from vhptests import load_golden, service_config

CONFIG = service_config("aopwiki")
UI = CONFIG["ui"]
TOLERANCE = CONFIG["count_tolerance"]

# Element ids the explorer's own scripts write into. Their absence means the served page is not
# the query interface, whatever it answers with.
REQUIRED_ELEMENTS = (
    'id="endpoint"',  # the endpoint box
    'id="querytext"',  # the query editor
    'id="query-button"',  # the button that sends the query
    'id="result"',  # where the answer is rendered
    'id="examples"',  # the example-query browser
)


@pytest.fixture(scope="module")
def golden():
    return load_golden("aopwiki", "snorql_ui.json")


@pytest.fixture(scope="module")
def page(http):
    resp = http.get(UI)
    assert resp.status_code == 200, f"{UI} returned {resp.status_code}"
    assert resp.headers.get("content-type", "").startswith("text/html"), (
        f"{UI} returned {resp.headers.get('content-type')!r}, not HTML"
    )
    return resp


def test_the_explorer_page_is_the_query_interface(page, golden):
    """The served page is the explorer, not a holding page or an error rendered with a 200."""
    assert golden["title"] in page.text, (
        f"{UI} no longer carries the title {golden['title']!r}; it begins "
        f"{page.text.lstrip()[:80]!r}"
    )
    missing = [element for element in REQUIRED_ELEMENTS if element not in page.text]
    assert not missing, (
        f"{UI} is served without the elements its query interface is built on: {missing}"
    )


def test_the_scripts_the_explorer_needs_are_served(http, page, golden):
    """A client-side page is only as deployed as its assets. Each script is declared in the page
    and fetched; a 404 or a near-empty body there leaves users a dead editor."""
    for asset, expected in golden["assets"].items():
        assert asset in page.text, f"{UI} no longer loads {asset}"
        resp = http.get(f"{UI.rstrip('/')}/{asset}")
        assert resp.status_code == 200, f"{asset} returned {resp.status_code}"
        assert "javascript" in resp.headers.get("content-type", ""), (
            f"{asset} is served as {resp.headers.get('content-type')!r}, not as JavaScript"
        )
        assert_close(
            len(resp.content), expected["bytes"], TOLERANCE, f"{asset} size in bytes", golden["recorded"]
        )


def test_the_curated_example_queries_are_still_published(http, golden):
    """The examples are the only guidance a newcomer to the endpoint gets, and they live in the
    store rather than in the page, so losing the graph empties the example browser silently."""
    live_release = sparql(http, CONFIG["sparql"], AOPWIKI_RELEASE % CONFIG)[0]["version"]
    assert_release_not_older(live_release, golden["release"]["version"], "AOP-Wiki RDF")
    examples = int(sparql(http, CONFIG["sparql"], AOPWIKI_EXAMPLES % CONFIG)[0]["examples"])
    assert examples, (
        f"the examples graph {CONFIG['examples_graph']} holds no sh:select query; the explorer's "
        f"example browser is empty"
    )
    assert_close(examples, golden["example_queries"], TOLERANCE, "curated example queries", live_release)
