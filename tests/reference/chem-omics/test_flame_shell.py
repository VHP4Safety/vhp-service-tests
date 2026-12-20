"""Flame: the web client is served whole, which is as far as this instance can be tested.

Flame's hosted instance serves the Angular single-page client; the modelling back end it talks to
answers nothing under the catalogue host, so no model can be built and no prediction requested from
outside. That is recorded as a finding, not worked around.

What is worth asserting is that the shell is served complete. An Angular application whose script
bundles 404 still returns 200 for the document and still looks alive to an uptime check, while the
application does not start at all, so the bundles are the substance here. The bundle names carry
content hashes, which is also what pins this reference to a build: a rebuild renames them, and the
reference is then re-recorded on purpose.
"""

from __future__ import annotations

import re

import pytest

from vhptests import load_golden, service_config

SERVICE = "flame"
CONFIG = service_config(SERVICE)
GOLDEN = load_golden(SERVICE, "app_shell.json")


@pytest.fixture(scope="module")
def shell(http):
    resp = http.get(GOLDEN["url"])
    assert resp.status_code == 200, f"{GOLDEN['url']} returned {resp.status_code}"
    assert resp.headers.get("content-type", "").startswith("text/html"), (
        f"the catalogue URL does not serve HTML: {resp.headers.get('content-type')!r}"
    )
    return resp.text


def test_the_client_document_is_the_recorded_build(shell):
    title = re.findall(r"<title[^>]*>(.*?)</title>", shell, re.S)
    assert title and title[0].strip() == GOLDEN["title"], (
        f"the document title is {title!r}, recorded {GOLDEN['title']!r}"
    )
    assert GOLDEN["root_element"] in shell, (
        f"the Angular root element {GOLDEN['root_element']} is not in the document, so this is no "
        "longer the Flame client"
    )
    base = re.findall(r'<base[^>]*href="([^"]*)"', shell)
    assert base and base[0] == GOLDEN["base_href"], (
        f"the declared base href is {base!r}, recorded {GOLDEN['base_href']!r}; the bundle paths "
        "below are relative to it"
    )
    for bundle in GOLDEN["bundles"]:
        assert bundle in shell, (
            f"the document no longer asks for {bundle}; the build has changed, so re-record "
            f"reference/{SERVICE}/app_shell.json on purpose"
        )


def test_every_bundle_the_client_asks_for_is_served(http, shell):
    """The real check. A shell served without its bundles answers 200 and starts nothing."""
    for asset, expected_type in [(b, "javascript") for b in GOLDEN["bundles"]] + [
        (GOLDEN["stylesheet"], "text/css")
    ]:
        resp = http.get(GOLDEN["url"].rstrip("/") + asset)
        assert resp.status_code == 200, (
            f"{asset} returned {resp.status_code}; the client document asks for it, so the "
            "application does not start"
        )
        ctype = resp.headers.get("content-type", "")
        assert expected_type in ctype, f"{asset} came back as {ctype!r}, expected {expected_type}"
        assert len(resp.content) > 1000, (
            f"{asset} is {len(resp.content)} bytes, which is too small to be the real bundle"
        )


def test_the_modelling_api_is_still_unreachable_from_outside(http):
    """Documents the finding rather than skipping it: if any of these paths starts answering, the
    back end has been exposed and this group gains a service that can really be tested."""
    answered = {}
    for path in CONFIG["probed_api_paths"]:
        resp = http.get(GOLDEN["url"].rstrip("/") + path)
        if resp.status_code == 200:
            answered[path] = resp.headers.get("content-type", "")
    assert not answered, (
        f"Flame's API now answers at {answered}; reference/{SERVICE}/app_shell.json records it as "
        "unreachable, so write a real prediction test and re-record"
    )
