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

import html as html_module
import re

import pytest

from vhptests import load_golden, service_config

from _shiny import assert_session_assets_served, fetch_document, page_text

SERVICE = "r_odaf"
CONFIG = service_config(SERVICE)
GOLDEN = load_golden(SERVICE, "app_shell.json")


@pytest.fixture(scope="module")
def document(http):
    return fetch_document(http, GOLDEN["url"])


def navigation_tabs(html: str) -> list[str]:
    """The data-value of every tab link (<a data-toggle="tab">) in the navigation bar.

    The tab names are read off the links themselves, not looked for in the page text: every name
    also occurs elsewhere on the page ('Analysis' in the prose, 'License' in the footer), so a
    substring check would not see a tab disappear.
    """
    tabs = []
    for tag in re.findall(r"<a\b[^>]*>", html):
        if re.search(r'\bdata-toggle="tab"', tag):
            value = re.search(r'\bdata-value="([^"]*)"', tag)
            tabs.append(html_module.unescape(value.group(1)) if value else "")
    return tabs


def test_the_landing_page_is_the_r_odaf_application(document):
    text = page_text(document)
    for phrase in GOLDEN["page_contains"]:
        assert phrase in text, (
            f"{phrase!r} is no longer on the page; this may not be R-ODAF Shiny any more"
        )
    tabs = navigation_tabs(document)
    assert sorted(tabs) == sorted(GOLDEN["nav_tabs"]), (
        f"the navigation bar has the tabs {tabs}, recorded {GOLDEN['nav_tabs']}; lost "
        f"{sorted(set(GOLDEN['nav_tabs']) - set(tabs))}, gained "
        f"{sorted(set(tabs) - set(GOLDEN['nav_tabs']))}"
    )


def documentation_settings(html: str) -> list[str]:
    """The 'label: value' items listed under the Documentation tab's 'Fixed analysis settings'."""
    block = re.search(r"<h4>\s*Fixed analysis settings\s*</h4>\s*<ul>(.*?)</ul>", html, re.S)
    assert block, (
        "the Documentation tab no longer has a 'Fixed analysis settings' list; the thresholds the "
        "DEG counts depend on are not published where they were"
    )
    return [_clean(item) for item in re.findall(r"<li[^>]*>(.*?)</li>", block.group(1), re.S)]


def analysis_form_settings(html: str) -> dict[str, str]:
    """The thresholds as the Analysis tab's sidebar prints them, label to value.

    The sidebar prints each one as <strong>label:</strong> value, under two headings: the fixed
    filter settings and the pathway-analysis thresholds. Both blocks end at the next <hr/>.
    """
    found: dict[str, str] = {}
    for heading in ("Fixed filter settings:", "Pathway analysis:"):
        block = re.search(rf"<h5>\s*{re.escape(heading)}\s*</h5>(.*?)<hr", html, re.S)
        assert block, f"the Analysis tab no longer has the {heading!r} block"
        for label, value in re.findall(
            r"<strong>(.*?):?\s*</strong>(.*?)</p>", block.group(1), re.S
        ):
            found[_clean(label).rstrip(":")] = _clean(value)
    return found


def _clean(fragment: str) -> str:
    return re.sub(r"\s+", " ", html_module.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def test_the_fixed_filter_settings_are_the_recorded_ones(document):
    """The substance of this service's reference test.

    A changed threshold here changes every DEG count the platform produces, so it has to show up
    as a deliberate re-recording of the reference file, not as a quiet difference between runs.
    The list is read off the page and compared item by item in both directions. A substring check
    would not notice 'Minimum CPM: 1' becoming 'Minimum CPM: 10', since the old string is still
    inside the new one, and would not notice a seventh threshold being added.
    """
    live = documentation_settings(document)
    recorded = GOLDEN["fixed_filter_settings"]
    changed = sorted(set(recorded) - set(live))
    added = sorted(set(live) - set(recorded))
    assert not changed and not added and len(live) == len(recorded), (
        "the published fixed filter settings no longer read as recorded: no longer on the page "
        f"{changed}, now on the page {added}. These thresholds decide the DEG counts, so check "
        "whether the workflow was re-parameterised before re-recording "
        f"reference/{SERVICE}/app_shell.json."
    )


def test_the_analysis_form_uses_the_documented_settings(document):
    """The thresholds next to the Run analysis button are the documented ones.

    The sidebar of the Analysis tab is what a user sees when starting a run, and it prints the same
    thresholds with its own labels. It is compared with the recorded reference in both directions,
    and then with the Documentation tab as served in the same response, so that the form and the
    documentation drifting apart is caught even if both were re-recorded.
    """
    live = analysis_form_settings(document)
    recorded = GOLDEN["analysis_form_settings"]
    assert live == recorded, (
        f"the Analysis tab prints {live}, recorded {recorded}. These are the thresholds a run is "
        f"started with; re-record reference/{SERVICE}/app_shell.json only if the workflow was "
        "re-parameterised on purpose."
    )

    # Every form threshold has to be mapped to a documentation label, or the cross-check below
    # would silently skip it; an emptied or shortened map is a reference error, not a pass.
    mapped = GOLDEN["form_to_documentation"]
    assert set(mapped) == set(live), (
        f"form_to_documentation in reference/{SERVICE}/app_shell.json maps {sorted(mapped)}, but "
        f"the Analysis tab prints {sorted(live)}; every form threshold must be cross-checked"
    )
    documented = dict(item.split(": ", 1) for item in documentation_settings(document))
    assert set(mapped.values()) == set(documented), (
        f"form_to_documentation points at {sorted(mapped.values())}, the Documentation tab lists "
        f"{sorted(documented)}; each documented setting must be matched by one form threshold"
    )
    disagree = {}
    for form_label, doc_label in GOLDEN["form_to_documentation"].items():
        form_value = re.sub(r"^padj\s*<\s*", "", live.get(form_label, ""))
        if form_value != documented.get(doc_label):
            disagree[form_label] = (live.get(form_label), documented.get(doc_label))
    assert not disagree, (
        "the Analysis tab and the Documentation tab give different thresholds "
        f"(form value, documented value): {disagree}"
    )


def test_a_session_can_be_opened(http, document):
    """A Shiny page served without its client bundle answers 200 and starts no session."""
    assert_session_assets_served(
        http, GOLDEN["url"], GOLDEN["session_assets"], SERVICE, document
    )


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
