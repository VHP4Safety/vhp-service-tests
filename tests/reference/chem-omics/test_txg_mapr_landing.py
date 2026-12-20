"""TXG-MAPr: partner-hosted and behind a login, so only the gate can be checked.

TXG-MAPr is the one service in this group whose working parts this suite cannot reach. It is hosted
by Leiden University, the catalogue URL serves a static Quarto landing page, and the application
itself is a ShinyProxy behind an email-and-password login. The suite holds no account, and probing
authentication is out of scope, so no module eigengene score, no WGCNA module and no uploaded
dataset result can be checked from outside. That is a finding about what the platform can evidence
about this service, not a gap in the tests.

What is asserted instead is the gate, because two things about it matter and both are visible
without logging in. The landing page carries a notice announcing a server migration, and /login/
redirects off the catalogue host to a host named 'legacy', which is the only route a platform user
following the catalogue link is offered. The redirect target is recorded but not asserted: the
migration is expected to move it, and when it does this reference is re-recorded.
"""

from __future__ import annotations

import pytest

from vhptests import load_golden, service_config

from _shiny import document_title, fetch_document, page_text

SERVICE = "txg_mapr"
CONFIG = service_config(SERVICE)
GOLDEN = load_golden(SERVICE, "landing_page.json")


@pytest.fixture(scope="module")
def landing(http):
    return fetch_document(http, GOLDEN["url"])


def test_the_landing_page_still_describes_the_application(landing):
    title = document_title(landing)
    assert title and GOLDEN["title"] in title, (
        f"the document title is {title!r}, expected to contain {GOLDEN['title']!r}"
    )
    assert GOLDEN["serves"]["generator_meta"] in landing, (
        "the landing page is no longer the recorded Quarto build; if the migration has happened, "
        f"re-record reference/{SERVICE}/landing_page.json"
    )
    text = page_text(landing)
    for phrase in GOLDEN["page_contains"]:
        assert phrase in text, f"{phrase!r} is no longer on the landing page"


def test_the_test_systems_the_catalogue_promises_are_still_listed(landing):
    """The nearest thing to substance reachable without an account.

    The landing page names the test systems the application holds trained networks for. Two of them
    are kidney systems, which is why this service appears in the kidney workflow at all, so a page
    that stopped listing them would matter to the deliverable.
    """
    text = page_text(landing)
    missing = [s for s in GOLDEN["test_systems_listed_on_page"] if s not in text]
    assert not missing, (
        f"the landing page no longer lists these test systems: {missing}; the application may now "
        "hold a different set of trained networks"
    )


def test_the_migration_notice_is_still_on_the_page(landing):
    """Carried as a test so that the migration finishing is what makes it fail."""
    assert GOLDEN["maintenance_notice"] in page_text(landing), (
        "the server-migration notice is gone from the TXG-MAPr landing page. If the migration "
        f"finished, re-record reference/{SERVICE}/landing_page.json and retest the login route, "
        "which pointed at a host named 'legacy'."
    )


def test_the_login_gate_is_served_and_the_suite_cannot_pass_it(http):
    """The gate is reachable; nothing behind it is tested, and no credential is sent.

    Only that the login form is served is asserted. Where it redirects to is recorded, not asserted:
    the announced migration is expected to move it.
    """
    assert GOLDEN["login_gate"]["account_held_by_suite"] is False
    resp = http.get(GOLDEN["url"].rstrip("/") + GOLDEN["login_gate"]["path"])
    assert resp.status_code == GOLDEN["login_gate"]["status"], (
        f"the login route returned {resp.status_code}; TXG-MAPr cannot be reached by a platform "
        "user following the catalogue link"
    )
    text = page_text(resp.text)
    for phrase in GOLDEN["login_gate"]["page_contains"]:
        assert phrase in text, (
            f"{phrase!r} is not on the login page; the gate may have changed, so re-record "
            f"reference/{SERVICE}/landing_page.json"
        )


@pytest.mark.heavy
def test_a_module_score_matches_a_recorded_value():
    """What a reference test for TXG-MAPr would check, and why it does not exist.

    The service's testable substance is a module eigengene score for a known compound in a known
    test system. Every route to it is behind the login, the suite holds no account, and this suite
    does not probe authentication. Kept as a failing heavy test so the gap is visible in the
    manual-dispatch run rather than silently absent.
    """
    pytest.fail(
        "not automated: TXG-MAPr's analysis results are behind a ShinyProxy login and this suite "
        "holds no account. Closing this gap needs a test account from Leiden University, or an "
        "agreed read-only API, not a change to the tests."
    )
