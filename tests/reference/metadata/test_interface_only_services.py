"""The services of this group whose only public surface is an interface.

Llemy, ToxTempAssistant, PathVisio and the O-QT assistant have no machine API that can be asked a
question and answer it. For these, a reference test can only pin what is served: that the page is
up and still carries the content the catalogue promises. Each test says which it is, so the
deliverable does not read a served page as if it were a tested prediction.

ROBOT and ExpoPortal have their own modules in this directory.
"""

from __future__ import annotations

import re

import pytest

from vhptests import load_golden, service_config


def title_of(html: str) -> str | None:
    match = re.search(r"<title>(.*?)</title>", html, re.S)
    return match.group(1) if match else None


# ------------------------------------------------------------------------------- Llemy

LLEMY = service_config("llemy")["reference"]
LLEMY_GOLDEN = load_golden("llemy", "served_app.json")


def test_llemy_app_server_answers_its_health_endpoint(http):
    """Streamlit's own health endpoint, which is the only thing Llemy answers over HTTP.

    Not an assertion about the assistant: it says the app process is running and serving, nothing
    about what it would answer. The gap is recorded in the golden file and in the group report.
    """
    resp = http.get(LLEMY["health"])
    assert resp.status_code == 200, f"health endpoint returned {resp.status_code}"
    assert resp.text.strip() == LLEMY_GOLDEN["health_body"], (
        f"health endpoint said {resp.text.strip()!r}, recorded {LLEMY_GOLDEN['health_body']!r}"
    )


def test_llemy_serves_the_streamlit_runtime(http):
    """The served page is still the Streamlit shell that loads the app.

    Asserted on the markers of the shell rather than on any content of the tool, because the HTML
    carries none: the title is the framework default and the body is an empty root element.
    """
    resp = http.get(LLEMY["page"])
    assert resp.status_code == 200, f"{LLEMY['page']} returned {resp.status_code}"
    for marker in LLEMY_GOLDEN["page_markers"]:
        assert marker in resp.text, f"the served page no longer carries {marker!r}"
    host = http.get(LLEMY["page"].rstrip("/") + "/_stcore/host-config")
    assert host.status_code == 200
    assert set(LLEMY_GOLDEN["host_config_keys"]) <= set(host.json()), (
        "the Streamlit host configuration lost keys that were recorded"
    )


def test_llemy_page_title_is_still_the_framework_default(http):
    """Recorded as a finding, not as a pass.

    The page is served with Streamlit's own title, so a browser tab, a bookmark and a search
    engine all call the service "Streamlit". One line of app configuration fixes it. The test
    xfails while the default is there, and starts failing once it is set, at which point the
    golden is re-recorded with the real title.
    """
    title = title_of(http.get(LLEMY["page"]).text)
    if title == "Streamlit":
        pytest.xfail("the served page is titled 'Streamlit'; the app sets no page title of its own")
    assert title == LLEMY_GOLDEN["page_title"]


# --------------------------------------------------------------------- ToxTempAssistant

TOXTEMP = service_config("toxtemp_assistant")["reference"]
TOXTEMP_GOLDEN = load_golden("toxtemp_assistant", "landing_page.json")


def test_toxtemp_landing_page_describes_the_tool(http):
    """The server-rendered landing page still carries what the tool is and how to sign in.

    Everything behind the login is out of reach of an anonymous client, and the drafting step is a
    language model whose output is not reproducible, so this is the whole of what can be pinned.
    """
    resp = http.get(TOXTEMP["page"])
    assert resp.status_code == 200, f"{TOXTEMP['page']} returned {resp.status_code}"
    missing = [m for m in TOXTEMP_GOLDEN["page_markers"] if m not in resp.text]
    assert not missing, f"the landing page no longer carries {missing}"
    assert title_of(resp.text) == TOXTEMP_GOLDEN["page_title"]


def test_toxtemp_login_form_is_still_served(http):
    """The sign-in form is rendered by the server, which is what makes the page checkable at all."""
    text = http.get(TOXTEMP["page"]).text
    assert 'id="id_username"' in text and 'id="id_password"' in text, (
        "the landing page no longer renders the sign-in form"
    )


# --------------------------------------------------------------------------- PathVisio

PATHVISIO = service_config("pathvisio")["reference"]
PATHVISIO_GOLDEN = load_golden("pathvisio", "site_pages.json")


def test_pathvisio_site_carries_the_pages_the_criteria_need(http):
    """Downloads, documentation, tutorials, a citation page and an FAQ, linked from the home page.

    PathVisio is desktop software, so the catalogue URL is its project website. These are the
    pages the completeness criteria ask of a service; the test checks they are still linked.
    """
    resp = http.get(PATHVISIO["page"])
    assert resp.status_code == 200, f"{PATHVISIO['page']} returned {resp.status_code}"
    assert title_of(resp.text) == PATHVISIO_GOLDEN["pages"]["home"]["title"]
    missing = [link for link in PATHVISIO_GOLDEN["required_links"] if link not in resp.text]
    assert not missing, f"the home page no longer links to {missing}"


def test_pathvisio_tutorials_page_lists_its_tutorials(http):
    resp = http.get(PATHVISIO["tutorials"])
    assert resp.status_code == 200, f"{PATHVISIO['tutorials']} returned {resp.status_code}"
    missing = [h for h in PATHVISIO_GOLDEN["tutorial_headings"] if h not in resp.text]
    assert not missing, f"the tutorials page no longer lists {missing}"


def test_pathvisio_tutorials_still_serve_their_content(http):
    """Each tutorial linked from the tutorials page still serves the tutorial itself.

    The hrefs are written relative to the site root with the GitHub Pages path left in
    (`/pathvisio.github.io/tutorials/...`), which looks wrong on the pathvisio.org domain; they do
    resolve, and the recorded page title is what proves it is the tutorial being served and not a
    soft 404. An earlier draft of this suite recorded them as broken links, which they are not.
    """
    wrong = []
    for entry in PATHVISIO_GOLDEN["tutorial_pages"]:
        resp = http.get("https://pathvisio.org" + entry["href"])
        title = title_of(resp.text)
        if resp.status_code != entry["status"] or title != entry["title"]:
            wrong.append(f"{entry['href']} -> {resp.status_code} {title!r}, recorded "
                         f"{entry['status']} {entry['title']!r}")
    assert not wrong, "tutorial pages that changed: " + "; ".join(wrong)


# ------------------------------------------------------------------------- O-QT assistant

OQT = service_config("oqt_assistant")["reference"]
OQT_GOLDEN = load_golden("oqt_assistant", "repository.json")


def test_oqt_assistant_repository_still_documents_the_tool(http):
    """The O-QT assistant has no deployed instance: the catalogue URL is its repository.

    So the repository is what a test can read. This is not a service being down; there is nothing
    to be up. Recorded as no-api in the group report.
    """
    resp = http.get(OQT["readme"])
    assert resp.status_code == 200, f"the README returned {resp.status_code}"
    missing = [m for m in OQT_GOLDEN["readme_markers"] if m.lower() not in resp.text.lower()]
    assert not missing, f"the README no longer mentions {missing}"
    headings = re.findall(r"^#{1,3} (.+)$", resp.text, re.M)
    assert headings[:3] == OQT_GOLDEN["readme_headings"][:3], (
        f"the README's opening sections changed: {headings[:3]} against "
        f"{OQT_GOLDEN['readme_headings'][:3]}"
    )
