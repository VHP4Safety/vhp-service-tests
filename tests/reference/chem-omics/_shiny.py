"""Shared helpers for the Shiny applications in this group.

Four of the eight chem-omics services are Shiny or static web applications with no machine API.
From outside the cluster the only honest checks are that the document is served, that it still
carries the content the application is supposed to offer, and that the client bundles a session
needs are served too. The last one is the part an uptime check misses: a Shiny page whose client
bundle 404s still answers 200 for the document and still looks alive, while no session can open.
"""

from __future__ import annotations

import html as html_module
import re


def page_text(html: str) -> str:
    """The visible text of an HTML document, whitespace collapsed.

    Reference strings are recorded as they read on the page, not as they are laid out in the
    markup, so the assertions run against this rather than against the raw HTML. Script and style
    bodies are dropped first: a SMILES or a parameter value inside a JavaScript bundle is not the
    page saying it.
    """
    stripped = re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.S | re.I)
    return re.sub(r"\s+", " ", html_module.unescape(re.sub(r"<[^>]+>", " ", stripped))).strip()


def document_title(html: str) -> str | None:
    found = re.findall(r"<title[^>]*>(.*?)</title>", html, re.S)
    return html_module.unescape(found[0]).strip() if found else None


def fetch_document(http, url: str) -> str:
    resp = http.get(url)
    assert resp.status_code == 200, f"{url} returned {resp.status_code}"
    ctype = resp.headers.get("content-type", "")
    assert ctype.startswith("text/html"), f"{url} does not serve HTML: {ctype!r}"
    assert len(resp.text) > 2000, (
        f"{url} served {len(resp.text)} bytes, too small to be the application page"
    )
    return resp.text


def assert_session_assets_served(
    http, base: str, assets: list[str], service_id: str, document: str
) -> None:
    """Every recorded client bundle is still asked for by the document, and is really served.

    The first half matters as much as the second: after a Shiny upgrade an old versioned library
    path can stay served while the page has moved on to a new one, and fetching only the recorded
    paths would then test bundles nobody loads.

    Call only after the document itself has been fetched with the same client: at least one of
    these services answers 404 for its library paths until the document has been requested on the
    same connection.
    """
    asked_for = {
        src.lstrip("./") for src in re.findall(r'<script[^>]*\bsrc="([^"]+)"', document)
    }
    not_asked = [a for a in assets if a.lstrip("/") not in asked_for]
    assert not not_asked, (
        f"the document no longer asks for {not_asked}; the client bundles changed, so re-record "
        f"reference/{service_id}/ on purpose"
    )
    for asset in assets:
        resp = http.get(base.rstrip("/") + asset)
        assert resp.status_code == 200, (
            f"{asset} returned {resp.status_code}; the page asks for it, so no session can open. "
            f"If the application was upgraded, re-record reference/{service_id}/."
        )
        assert len(resp.content) > 10000, (
            f"{asset} is {len(resp.content)} bytes, too small to be the real client bundle"
        )
