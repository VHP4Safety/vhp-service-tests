"""ArrayAnalysis: a Shiny application with no machine API, checked on its served content.

ArrayAnalysis offers four workflow stages and four routes into them, one per kind of input data.
There is no machine API, so no normalised matrix and no statistical result can be requested over
HTTP. What can be asserted is that the application is served whole and still offers all four stages
and all four data routes: a deployment that came up with half its modules missing would still
answer 200 and would still pass an uptime check.

The version is read off the page, which is the only place the deployed version is visible from
outside the cluster, and it does not agree with the service catalogue. That disagreement is
recorded and asserted, because the catalogue is what the platform publishes about this service.
"""

from __future__ import annotations

import json

import pytest

from vhptests import ROOT, load_golden, service_config

from _shiny import assert_session_assets_served, fetch_document, page_text

SERVICE = "arrayanalysis"
CONFIG = service_config(SERVICE)
GOLDEN = load_golden(SERVICE, "app_shell.json")


@pytest.fixture(scope="module")
def document(http):
    return fetch_document(http, GOLDEN["url"])


def test_the_application_offers_every_workflow_stage(document):
    text = page_text(document)
    for phrase in GOLDEN["page_contains"]:
        assert phrase in text, f"{phrase!r} is no longer on the page"
    missing_stages = [s for s in GOLDEN["workflow_stages"] if s not in text]
    assert not missing_stages, (
        f"the application is served without these workflow stages: {missing_stages}. The page "
        "still answers 200, so only this test would notice."
    )
    missing_routes = [r for r in GOLDEN["data_routes"] if r not in text]
    assert not missing_routes, (
        f"these input-data routes are gone: {missing_routes}; the application accepts less than it "
        "did when the reference was recorded"
    )


def test_the_deployed_version_is_the_recorded_one(document):
    text = page_text(document)
    assert GOLDEN["version_on_page"] in text, (
        f"the page no longer prints {GOLDEN['version_on_page']!r}. If ArrayAnalysis was upgraded, "
        f"re-record reference/{SERVICE}/app_shell.json and update the catalogue record with it."
    )


def test_the_catalogue_version_matches_the_deployed_one(document):
    """A finding carried as a failing test: the catalogue record is stale.

    The service catalogue is what the platform publishes about this service, and it gives a version
    the running application does not print. The catalogue is the stale side, so this test fails on
    purpose until the record is corrected, rather than being written to pass.
    """
    catalogue = json.loads(
        (ROOT / "catalogue" / "docs" / "service" / "arrayanalysis.json").read_text()
    )
    catalogue_version = catalogue["instance"]["version"]
    assert catalogue_version == GOLDEN["catalogue_version"], (
        f"the catalogue now says {catalogue_version!r}, the reference recorded "
        f"{GOLDEN['catalogue_version']!r}; re-record reference/{SERVICE}/app_shell.json"
    )
    assert f"version {catalogue_version}" in page_text(document), (
        f"the catalogue publishes version {catalogue_version} for ArrayAnalysis, but the deployed "
        f"application prints {GOLDEN['version_on_page']!r}. The catalogue record is stale; this "
        "test fails until it is corrected in VHP4Safety/cloud."
    )


def test_a_session_can_be_opened(http, document):
    assert GOLDEN["session_can_open"] is True
    assert_session_assets_served(http, GOLDEN["url"], GOLDEN["session_assets"], SERVICE)
