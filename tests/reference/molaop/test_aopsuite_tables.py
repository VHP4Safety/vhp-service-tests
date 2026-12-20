"""AOP-Suite: the bundled AOP-Wiki tables, which are its only machine-readable output.

The catalogue records AOP-Suite's access as "REST API, Flask". That is the framework, not an API a
client outside can use: every route that builds or queries a network (`/session/start`,
`/add_aop_network_data`, `/load_and_show_genes`, ...) requires a POST and a server-side session, and
the network comes back as rendered Cytoscape state. There is no OpenAPI document and no read-only
JSON endpoint. So the verdict for this service is no-api, and what is tested is what it does serve
read-only: the two AOP-Wiki derived tables bundled in the image, which decide which AOPs and key
events a user can pick at all.

Those tables are a snapshot of AOP-Wiki taken when the image was built, which makes them the data
release to pin. They carry no version of their own, so the pin is the `Last-Modified` header plus a
digest of the content: rebuilding the image against a newer AOP-Wiki release moves both, and the
reference is then re-recorded on purpose.
"""

from __future__ import annotations

import hashlib
import re

import pytest

from vhptests import load_golden, service_config

SERVICE = "aopsuite"
CONFIG = service_config(SERVICE)["reference"]
GOLDEN = load_golden(SERVICE, "bundled_aop_tables.json")

IDENTIFIER_PATTERNS = {
    "aopName.csv": re.compile(r'^"https://identifiers\.org/aop/\d+","'),
    "keName.csv": re.compile(r'^"https://identifiers\.org/aop\.events/\d+","'),
}


@pytest.fixture(scope="module", params=sorted(GOLDEN["files"]))
def table(request, http):
    name = request.param
    url = CONFIG["aop_table"] if name == "aopName.csv" else CONFIG["ke_table"]
    resp = http.get(url)
    assert resp.status_code == 200, f"{name} returned {resp.status_code}"
    return name, GOLDEN["files"][name], resp


def test_the_bundled_table_is_the_recorded_snapshot(table):
    """The pin: the image's build date, as the tables' Last-Modified, and a digest of the content."""
    name, recorded, resp = table
    assert resp.headers.get("last-modified") == recorded["last_modified"], (
        f"{name} was last modified {resp.headers.get('last-modified')}, recorded "
        f"{recorded['last_modified']}; the image has been rebuilt against another AOP-Wiki "
        f"snapshot, so re-record reference/{SERVICE}/bundled_aop_tables.json on purpose"
    )
    digest = hashlib.sha256(resp.content).hexdigest()[:16]
    assert digest == recorded["digest"], (
        f"{name} has the same Last-Modified but a different digest ({digest} against the recorded "
        f"{recorded['digest']}), which means the file changed without its date changing"
    )
    assert len(resp.content) == recorded["content_length"], (
        f"{name} is {len(resp.content)} bytes, recorded {recorded['content_length']}"
    )


def test_the_table_is_parseable_and_identifies_what_it_names(table):
    """The substance: every row is an identifiers.org IRI and a name. A truncated or re-headed
    table would still be served with 200 and would silently offer the user nothing to pick."""
    name, recorded, resp = table
    rows = resp.text.strip().splitlines()
    assert rows[0] == recorded["header"], (
        f"{name}: the header is {rows[0]!r}, recorded {recorded['header']!r}"
    )
    assert rows[1] == recorded["first_data_row"], (
        f"{name}: the first row is no longer the recorded one"
    )
    assert len(rows) - 1 == recorded["row_count"], (
        f"{name}: {len(rows) - 1} rows, recorded {recorded['row_count']}"
    )

    pattern = IDENTIFIER_PATTERNS[name]
    malformed = [row for row in rows[1:] if not pattern.match(row)]
    assert not malformed, (
        f"{name}: {len(malformed)} rows do not begin with an identifiers.org IRI and a name, "
        f"e.g. {malformed[:2]}"
    )


def test_the_network_builder_page_is_served_with_its_canvas(http):
    """The application itself. A Cytoscape application served without its container renders an
    empty page while still answering 200."""
    resp = http.get(CONFIG["base"])
    assert resp.status_code == GOLDEN["home_page"]["status"], (
        f"the landing page returned {resp.status_code}"
    )
    title = re.findall(r"<title[^>]*>(.*?)</title>", resp.text, re.S)
    assert title and title[0].strip() == GOLDEN["home_page"]["title"], (
        f"the page is titled {title!r}, recorded {GOLDEN['home_page']['title']!r}"
    )
    assert 'id="cy"' in resp.text, (
        "the Cytoscape container is not in the page, so no network can be drawn in it"
    )
    assert "cytoscape" in resp.text.lower(), "the page no longer loads Cytoscape at all"


@pytest.mark.parametrize("path", CONFIG["probed_api_paths"])
def test_no_machine_api_has_appeared(http, path):
    """Records the no-api verdict instead of asserting nothing. The catalogue says this service
    offers a REST API; it does not, and the day one appears, this test says so."""
    resp = http.get(CONFIG["base"].rstrip("/") + path)
    assert resp.status_code != 200 or "json" not in resp.headers.get("content-type", ""), (
        f"{path} now serves JSON; AOP-Suite has gained a machine API, so replace this test with a "
        "real reference test against it"
    )
