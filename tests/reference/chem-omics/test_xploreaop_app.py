"""xploreaop: a Shiny AOP explorer whose scope is readable from its initial HTML.

xploreaop has no machine API, but unlike the other Shiny applications in this group it renders its
select inputs into the first HTML response rather than filling them over the websocket. That makes
the application's scope assertable from outside after all: which adverse outcomes it covers, and
which biomarker network variants it offers. Those are the thing worth watching. A deployment that
came up without its data would still serve a page, and would serve it with a shorter or empty
outcome list, which no uptime check distinguishes from a healthy one.

The chemical selector is filled only once the session is up, so only its presence is asserted.
"""

from __future__ import annotations

import re

import pytest

from vhptests import load_golden, service_config

from _shiny import assert_session_assets_served, document_title, fetch_document, page_text

SERVICE = "xploreaop"
CONFIG = service_config(SERVICE)
GOLDEN = load_golden(SERVICE, "app_shell.json")


@pytest.fixture(scope="module")
def document(http):
    return fetch_document(http, GOLDEN["url"])


def test_the_page_is_the_xploreaop_explorer(document):
    title = document_title(document)
    assert title == GOLDEN["title"], f"the document title is {title!r}, recorded {GOLDEN['title']!r}"
    text = page_text(document)
    for phrase in GOLDEN["page_contains"]:
        assert phrase in text, f"{phrase!r} is no longer on the page"


def test_every_input_the_application_drives_is_rendered(document):
    missing = [
        name
        for name in GOLDEN["inputs_present"]
        if not re.search(rf'(?:id|name)="{re.escape(name)}"', document)
    ]
    assert not missing, (
        f"these inputs are not in the served document: {missing}; the application cannot be driven "
        "without them"
    )


def test_the_adverse_outcomes_and_network_variants_are_the_recorded_ones(document):
    """The substance: what the explorer actually covers, not that it answers.

    The options are rendered server-side, so a deployment whose data did not load serves a page
    with a shorter list. Only this assertion separates that from a healthy deployment.
    """
    text = page_text(document)
    missing_aops = [a for a in GOLDEN["aop_options"] if a not in text]
    assert not missing_aops, (
        f"the adverse outcomes {missing_aops} are no longer offered; the explorer covers less than "
        f"when the reference was recorded, or its data did not load. Re-record "
        f"reference/{SERVICE}/app_shell.json only if the scope changed on purpose."
    )
    missing_networks = [n for n in GOLDEN["network_type_options"] if n not in text]
    assert not missing_networks, f"these network variants are gone: {missing_networks}"


def test_a_session_can_be_opened(http, document):
    """Fetched after the document, with the same client: see the reference file.

    Requested cold, this instance answers 404 for its versioned library paths, and they only answer
    200 once the document has been requested on the same connection. The fixture guarantees that
    order, so a failure here means the bundles really are not served.
    """
    assert GOLDEN["asset_paths_need_the_document_first"] is True
    assert_session_assets_served(http, GOLDEN["url"], GOLDEN["session_assets"], SERVICE)
