"""R-ODAF Shiny: the published fixed filter settings are what can be checked from outside.

R-ODAF Shiny runs a deliberately locked DESeq2 workflow, and the lock is the point: every dataset
the platform processes is filtered on the same six thresholds, so results from different runs can
be put beside each other. There is no machine API, so no differential-expression result can be
requested over HTTP, but those six thresholds are printed on the application's own Documentation
tab, and they are worth watching more than the page's availability is. They decide how many genes
come out as differentially expressed. If one of them changes quietly, every DEG count the platform
has reported changes with it, and a report comparing two runs is comparing two pipelines.

The service's real regression baseline is the bundled human doxorubicin organoid example returning
655 differentially expressed genes. Reaching it needs a counts and metadata upload driven over the
Shiny websocket session, and the count is not printed on the served page either, so it cannot be
reached or read from outside. That is left as a documented gap rather than faked; see the heavy
test at the bottom and reference/r_odaf/app_shell.json.
"""

from __future__ import annotations

import pytest

from vhptests import load_golden, service_config

from _shiny import assert_session_assets_served, fetch_document, page_text

SERVICE = "r_odaf"
CONFIG = service_config(SERVICE)
GOLDEN = load_golden(SERVICE, "app_shell.json")


@pytest.fixture(scope="module")
def document(http):
    return fetch_document(http, GOLDEN["url"])


def test_the_landing_page_is_the_r_odaf_application(document):
    text = page_text(document)
    for phrase in GOLDEN["page_contains"]:
        assert phrase in text, (
            f"{phrase!r} is no longer on the page; this may not be R-ODAF Shiny any more"
        )
    missing = [tab for tab in GOLDEN["nav_tabs"] if tab not in text]
    assert not missing, f"the application lost navigation tabs: {missing}"


def test_the_fixed_filter_settings_are_the_recorded_ones(document):
    """The substance of this service's reference test.

    A changed threshold here changes every DEG count the platform produces, so it has to show up
    as a deliberate re-recording of the reference file, not as a quiet difference between runs.
    """
    text = page_text(document)
    changed = [s for s in GOLDEN["fixed_filter_settings"] if s not in text]
    assert not changed, (
        "the published fixed filter settings no longer read as recorded: "
        f"{changed}. These thresholds decide the DEG counts, so check whether the workflow was "
        f"re-parameterised before re-recording reference/{SERVICE}/app_shell.json."
    )


def test_a_session_can_be_opened(http, document):
    """A Shiny page served without its client bundle answers 200 and starts no session."""
    assert GOLDEN["session_can_open"] is True
    assert_session_assets_served(http, GOLDEN["url"], GOLDEN["session_assets"], SERVICE)


@pytest.mark.heavy
def test_the_bundled_example_returns_the_recorded_deg_count():
    """The baseline this service should be tested against, and cannot be from outside.

    The bundled human doxorubicin organoid example returns 655 differentially expressed genes under
    the fixed settings above. Driving it needs a counts and metadata upload over the Shiny
    websocket, which this suite does not do, and the count is not printed on the served page, so it
    cannot be read off it either. Kept as a failing heavy test so the gap stays visible in the
    manual-dispatch run instead of being forgotten.
    """
    gap = GOLDEN["heavy_gap"]
    pytest.fail(
        f"not automated: {gap['what']}. {gap['why_not_tested']}. {gap['also']}. "
        "Automating it means driving the Shiny websocket session (a browser driver), which is "
        "outside what this suite does today."
    )
