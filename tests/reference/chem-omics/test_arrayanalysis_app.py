"""ArrayAnalysis: a Shiny application with no machine API, checked on its served content.

ArrayAnalysis offers four workflow stages and four routes into them, one per kind of input data.
There is no machine API, so no normalised matrix and no statistical result can be requested over
HTTP. What can be asserted is that the application is served whole: every stage is offered on every
data route, as a navigation link with a panel behind it. A deployment that came up with half its
modules missing would still answer 200 and would still pass an uptime check. Each stage is checked
per route, not by its name occurring somewhere on the page: the names are repeated once per route,
so a stage gone from three of the four routes would still be found by a substring check.

The version is read off the page, which is the only place the deployed version is visible from
outside the cluster, and it does not agree with the service catalogue. That disagreement is
recorded and asserted, because the catalogue is what the platform publishes about this service.
"""

from __future__ import annotations

import re

import pytest

from vhptests import catalogue_version, compare_versions, load_golden, service_config

from _shiny import assert_session_assets_served, fetch_document, page_text

SERVICE = "arrayanalysis"
CONFIG = service_config(SERVICE)
GOLDEN = load_golden(SERVICE, "app_shell.json")


@pytest.fixture(scope="module")
def document(http):
    return fetch_document(http, GOLDEN["url"])


def stage_links(document: str) -> dict[str, str]:
    """Navigation tab links whose data-value is panel_<stage>_<route>, as data-value to label."""
    links: dict[str, str] = {}
    for tag, label in re.findall(r"(<a\b[^>]*>)(.*?)</a>", document, re.S):
        if not re.search(r'\bdata-toggle="tab"', tag):
            continue
        value = re.search(r'\bdata-value="(panel_[^"]+)"', tag)
        if value:
            links[value.group(1)] = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", label)).strip()
    return links


def stage_panels(document: str) -> dict[str, str]:
    """Tab panels by data-value, each with the markup up to the next panel."""
    starts = [
        (m.start(), m.group(1))
        for m in re.finditer(r'<div\b[^>]*class="tab-pane\b[^"]*"[^>]*\bdata-value="([^"]+)"', document)
    ]
    ends = [start for start, _ in starts[1:]] + [len(document)]
    return {value: document[start:end] for (start, value), end in zip(starts, ends)}


def test_the_application_offers_every_workflow_stage(document):
    """Every stage on every data route: a link with the stage's label and a panel behind it.

    The reference records the stages (key, label, and a phrase the stage's panel carries) and the
    data routes (key and the label the home page offers for it). The links found on the page must
    be exactly the stage-by-route matrix, in both directions, and each link's panel must be served
    with its stage's content in it.
    """
    text = page_text(document)
    for phrase in GOLDEN["page_contains"]:
        assert phrase in text, f"{phrase!r} is no longer on the page"
    missing_routes = [r["label"] for r in GOLDEN["data_routes"] if r["label"] not in text]
    assert not missing_routes, (
        f"these input-data routes are no longer offered on the home page: {missing_routes}; the "
        "application accepts less than it did when the reference was recorded"
    )

    expected = {
        f"panel_{stage['key']}_{route['key']}": stage["label"]
        for stage in GOLDEN["workflow_stages"]
        for route in GOLDEN["data_routes"]
    }
    links = stage_links(document)
    missing = sorted(set(expected) - set(links))
    extra = sorted(set(links) - set(expected))
    relabelled = {k: links[k] for k in set(expected) & set(links) if links[k] != expected[k]}
    assert not missing and not extra and not relabelled, (
        f"the stage-by-route links are not the recorded {len(expected)}: missing {missing}, not "
        f"recorded {extra}, relabelled {relabelled}. The page still answers 200, so only this "
        "test would notice."
    )

    panels = stage_panels(document)
    content = {stage["key"]: stage["panel_contains"] for stage in GOLDEN["workflow_stages"]}
    empty = []
    for value in sorted(expected):
        stage_key = value[len("panel_"):].split("_", 1)[0]
        if value not in panels or content[stage_key] not in panels[value]:
            empty.append(value)
    assert not empty, (
        f"these stages have a link but no panel with the stage in it: {empty}; the link leads "
        "nowhere"
    )


def versions_on_page(document: str) -> set[str]:
    """Every version the page prints as 'ArrayAnalysis version <x>'."""
    return set(re.findall(r"ArrayAnalysis version\s+([0-9][0-9A-Za-z.+-]*)", page_text(document)))


def test_the_deployed_version_is_the_recorded_one(document):
    """Read the version off the page and compare it exactly.

    Checking that the recorded string occurs somewhere on the page would not notice an upgrade to
    0.1.50 or 0.1.5.1, because the recorded string is still inside the new one; reading the version
    out and comparing it does.
    """
    found = versions_on_page(document)
    assert found == {GOLDEN["deployed_version"]}, (
        f"the page prints ArrayAnalysis version {sorted(found) or 'none'}, recorded "
        f"{GOLDEN['deployed_version']!r}. If ArrayAnalysis was upgraded, re-record "
        f"reference/{SERVICE}/app_shell.json and update the catalogue record with it."
    )


def test_the_catalogue_version_matches_the_deployed_one(document):
    """A finding carried as a failing test: the catalogue record is stale.

    The service catalogue is what the platform publishes about this service, and it gives a version
    the running application does not print. The catalogue is the stale side, so this test fails on
    purpose until the record is corrected, rather than being written to pass. Both sides are read
    at run time, the catalogue from the checked-out VHP4Safety/cloud and the deployed version from
    the page, so correcting the record is what makes it pass and no re-recording is involved.
    """
    catalogue = catalogue_version(SERVICE)
    deployed = versions_on_page(document)
    assert len(deployed) == 1, (
        f"the page prints {sorted(deployed) or 'no'} ArrayAnalysis version(s); expected exactly one"
    )
    (deployed_version,) = deployed
    verdict = compare_versions(catalogue, deployed_version)
    assert verdict == "match", (
        f"the catalogue publishes version {catalogue!r} for ArrayAnalysis, but the deployed "
        f"application prints {deployed_version!r} ({verdict}). The catalogue record is stale; this "
        "test fails until it is corrected in VHP4Safety/cloud."
    )


def test_a_session_can_be_opened(http, document):
    assert_session_assets_served(
        http, GOLDEN["url"], GOLDEN["session_assets"], SERVICE, document
    )
