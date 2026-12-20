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

import html as html_module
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


def select_options(document: str, input_id: str) -> list[str]:
    """The option values of one server-rendered <select>, in page order.

    Every <option> counts. One without a value attribute submits its text, as a browser does, so
    an option added without value= is seen too.
    """
    pattern = rf'<select[^>]*\bid="{re.escape(input_id)}"[^>]*>(.*?)</select>'
    block = re.search(pattern, document, re.S)
    assert block, f"the {input_id!r} selector is not in the served document"
    values = []
    for attributes, text in re.findall(r"<option\b([^>]*)>(.*?)(?=<option\b|</option>|$)", block.group(1), re.S):
        value = re.search(r"""\bvalue=(?:"([^"]*)"|'([^']*)')""", attributes)
        raw = (value.group(1) if value.group(1) is not None else value.group(2)) if value else text
        values.append(html_module.unescape(raw if value else re.sub(r"\s+", " ", raw).strip()))
    return values


def test_the_adverse_outcomes_and_network_variants_are_the_recorded_ones(document):
    """The substance: what the explorer actually covers, not that it answers.

    The options are rendered server-side, so a deployment whose data did not load serves a page
    with a shorter list. The options are read out of the two selectors and compared with the
    reference in both directions: an outcome that disappeared and one that was added both mean the
    explorer covers something other than what was recorded.
    """
    aops = select_options(document, "aop_type")
    assert sorted(aops) == sorted(GOLDEN["aop_options"]), (
        f"the explorer offers the adverse outcomes {aops}, recorded {GOLDEN['aop_options']}; it "
        "covers something else than when the reference was recorded, or its data did not load. "
        f"Re-record reference/{SERVICE}/app_shell.json only if the scope changed on purpose."
    )
    networks = select_options(document, "network_type")
    assert sorted(networks) == sorted(GOLDEN["network_type_options"]), (
        f"the network variants offered are {networks}, recorded {GOLDEN['network_type_options']}"
    )


def test_a_session_can_be_opened(http, document):
    """Fetched after the document, with the same client: see the reference file.

    Requested cold, this instance answers 404 for its versioned library paths, and they only answer
    200 once the document has been requested on the same connection. The fixture guarantees that
    order, so a failure here means the bundles really are not served.
    """
    assert_session_assets_served(
        http, GOLDEN["url"], GOLDEN["session_assets"], SERVICE, document
    )
