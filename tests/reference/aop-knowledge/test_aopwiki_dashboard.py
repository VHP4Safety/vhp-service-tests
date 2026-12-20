"""AOP-Wiki RDF Dashboard (catalogue id ``aopwiki_rdf_dashboard``).

The dashboard does not read the weekly reload. It reads quarterly snapshots of AOP-Wiki RDF from
its own multi-version endpoint, which makes its reference answers unusually strong: a past
snapshot is frozen history, so the entity counts at a named snapshot date must come back
*identical*, not merely close. Only the newest snapshot and the number of snapshots move.

Reference output: ``reference/aopwiki_rdf_dashboard/aop_entity_counts_absolute.json``, recorded
against snapshot 2026-10-01.
"""

from __future__ import annotations

import pytest

from aopknowledge_support import assert_release_not_older
from record_goldens import parse_export
from vhptests import load_golden, service_config

CONFIG = service_config("aopwiki_rdf_dashboard")
BASE = CONFIG["api_base"]
PLOT = CONFIG["reference_plot"]


@pytest.fixture(scope="module")
def golden():
    return load_golden("aopwiki_rdf_dashboard", f"{PLOT}.json")


@pytest.fixture(scope="module")
def export(http):
    resp = http.get(f"{BASE}/download/{PLOT}")
    assert resp.status_code == 200, f"/download/{PLOT} returned {resp.status_code}"
    assert resp.headers.get("content-type", "").startswith("text/csv"), (
        f"/download/{PLOT} returned {resp.headers.get('content-type')!r}, not CSV"
    )
    return parse_export(resp.text)


def test_versions_endpoint_lists_the_snapshot_series(http, golden):
    """The dashboard can only pin a figure to a snapshot if it publishes the series it holds."""
    resp = http.get(f"{BASE}/api/versions")
    assert resp.status_code == 200, f"/api/versions returned {resp.status_code}"
    series = resp.json()
    assert series["count"] == len(series["versions"]), "the version count and the list disagree"
    assert series["count"] >= golden["release"]["snapshots_available"], (
        f"the dashboard now offers {series['count']} snapshots, "
        f"{golden['release']['snapshots_available']} were recorded; snapshots do not disappear"
    )
    latest = series["versions"][0]
    assert_release_not_older(latest["version"], golden["release"]["snapshot"], "dashboard snapshot")
    assert latest["graph_uri"].endswith(latest["version"]), (
        f"snapshot {latest['version']} is served from graph {latest['graph_uri']}, which does not "
        f"name it; a figure pinned to the date would read the wrong graph"
    )


def test_export_header_names_its_data_source(export, golden):
    header, rows = export
    assert header.get("data_source") == golden["release"]["data_source"], (
        f"the export now says its data came from {header.get('data_source')!r}, recorded was "
        f"{golden['release']['data_source']!r}"
    )
    assert int(header["rows"]) == len(rows), "the row count in the header does not match the data"


def test_counts_at_a_past_snapshot_are_identical(export, golden):
    """A quarterly snapshot is frozen. If the counts at 2026-10-01 move, the dashboard is reading
    a different graph or recomputing history, and every published figure changes under readers."""
    _, rows = export
    snapshot = golden["release"]["snapshot"]
    live = {row["Entity"]: int(row["Count"]) for row in rows if row["version"] == snapshot}
    assert live, f"the export no longer carries any row for snapshot {snapshot}"
    assert live == golden["counts_at_snapshot"], (
        f"entity counts at the frozen snapshot {snapshot} changed: {live} live, "
        f"{golden['counts_at_snapshot']} recorded"
    )


def test_the_series_still_starts_where_it_did(export, golden):
    """The earliest snapshot is the start of the AOP-Wiki RDF record. Losing it silently shortens
    every trend the dashboard draws."""
    _, rows = export
    assert rows[0]["version"] == golden["earliest_snapshot"], (
        f"the series now starts at {rows[0]['version']}, recorded was {golden['earliest_snapshot']}"
    )
    entities = {row["Entity"] for row in rows}
    assert set(golden["counts_at_snapshot"]) <= entities, (
        f"entities dropped from the figure: {sorted(set(golden['counts_at_snapshot']) - entities)}"
    )


def test_plot_endpoint_returns_a_figure_carrying_the_same_entities(http, golden):
    """The rendered figure is what a reader sees. It has to name the same entities as the export
    behind it, otherwise the download and the plot tell different stories."""
    resp = http.get(f"{BASE}/api/plot/{PLOT}")
    assert resp.status_code == 200, f"/api/plot/{PLOT} returned {resp.status_code}"
    figure = resp.json()
    assert "html" in figure, f"/api/plot/{PLOT} returned {sorted(figure)}, expected an html figure"
    html = figure["html"]
    assert "plotly-graph-div" in html, "the figure is not a Plotly figure"
    for entity in golden["counts_at_snapshot"]:
        assert entity in html, f"the figure does not mention {entity}, which its export counts"
