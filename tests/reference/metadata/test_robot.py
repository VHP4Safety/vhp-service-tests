"""ROBOT, the RO-Crate builder for PBPK and qAOP models.

ROBOT serves a real OpenAPI document, but every route that carries data needs an ORCID session,
so from outside the login what can be pinned is the shape of the API, the login configuration, and
that the guarded routes stay guarded. The thing the service is for -- an RO-Crate built from a
filled form, and its validation report -- cannot be reached by an anonymous client at all; that
gap is recorded in the golden file and in the group report rather than papered over.

Whether the document describes the login the service enforces is a live ratchet: both are asked on
every run, and the golden lists a known gap under `known_gaps` with the date it was recorded.
"""

from __future__ import annotations

from urllib.parse import urlparse

import pytest

from consistency_live import declares_login
from vhptests import load_golden, service_config

CFG = service_config("robot")["reference"]
GOLDEN = load_golden("robot", "api_surface.json")


@pytest.fixture(scope="module")
def document(http):
    resp = http.get(CFG["openapi"])
    assert resp.status_code == 200, f"the OpenAPI document returned {resp.status_code}"
    return resp.json()


def test_openapi_document_identifies_the_service(document):
    release = GOLDEN["release"]
    assert document.get("openapi") == release["openapi"]
    assert document["info"]["title"] == release["api_title"]
    assert document["info"]["version"] == release["api_version"], (
        f"the API version moved from {release['api_version']} to {document['info']['version']}; "
        "re-record the reference output"
    )


def test_every_recorded_operation_is_still_declared(document):
    """No route recorded at the baseline run has disappeared from the document.

    One-directional on purpose: a new route is ordinary development and belongs in a re-recording,
    a route that vanishes breaks whatever was calling it.
    """
    now = {f"{method.upper()} {path}"
           for path, item in document.get("paths", {}).items()
           for method in item
           if method.lower() in {"get", "post", "put", "patch", "delete"}}
    gone = sorted(set(GOLDEN["operations"]) - now)
    assert not gone, f"operations no longer declared: {gone}"


def test_the_api_still_covers_both_model_kinds(document):
    """The form specifications for PBPK and for qAOP models, which are what ROBOT builds crates of."""
    paths = set(document.get("paths", {}))
    for required in ("/v1/form-spec/pbpk", "/v1/form-spec/qaop"):
        assert required in paths, f"{required} is no longer declared"


def test_login_configuration_is_unchanged(http):
    """The ORCID configuration ROBOT hands to its own interface.

    Asserted because a change here -- the sandbox turned on, a different redirect, another cookie
    domain -- silently breaks every sign-in while the service looks healthy from outside.
    """
    resp = http.get(CFG["auth_config"])
    assert resp.status_code == 200, f"the auth configuration returned {resp.status_code}"
    body = resp.json()
    for key, value in GOLDEN["auth_config"].items():
        assert body.get(key) == value, f"{key} is {body.get(key)!r}, recorded {value!r}"


def test_guarded_endpoint_is_still_guarded(http):
    """A documented read route answers 401 without a session.

    Read-only and anonymous: the point is that the service does not serve draft data to an
    unauthenticated client, not whether any credential works.
    """
    resp = http.get(CFG["guarded_endpoint"])
    assert resp.status_code == GOLDEN["guarded_endpoint_status"], (
        f"{CFG['guarded_endpoint']} returned {resp.status_code}, recorded "
        f"{GOLDEN['guarded_endpoint_status']}"
    )


def test_ui_page_describes_both_builders(http):
    """The sign-in page a user lands on still says what the service builds."""
    resp = http.get(CFG["ui"])
    assert resp.status_code == 200, f"{CFG['ui']} returned {resp.status_code}"
    missing = [m for m in GOLDEN["ui_page_contains"] if m not in resp.text]
    assert not missing, f"the interface page no longer carries {missing}"


def test_openapi_document_declares_the_login_it_enforces(document, http):
    """The document declares the login that the service enforces on its guarded routes.

    Both halves are asked live on every run -- the route without a session, and the
    document for a non-empty security requirement on the operation or, failing that, globally (an
    explicit `security: []` marks the route open and does not count) -- and the outcome is a
    ratchet against the gap recorded in the golden. A known gap still open is an expected
    failure. If the document starts declaring a scheme, the gap has closed and the test fails
    until it is re-recorded. If the route stops answering 401, the premise of the gap has
    changed and the test fails saying so, rather than staying an expected failure about a login
    that is no longer there.
    """
    path = urlparse(CFG["guarded_endpoint"]).path
    resp = http.get(CFG["guarded_endpoint"])
    declared = declares_login(document, path)
    schemes = sorted((document.get("components") or {}).get("securitySchemes") or {})
    recorded = GOLDEN["recorded"]
    if resp.status_code != GOLDEN["guarded_endpoint_status"]:
        pytest.fail(
            f"the premise changed: GET {path} without a session answered {resp.status_code}, "
            f"recorded {GOLDEN['guarded_endpoint_status']} on {recorded}, so there is no enforced "
            f"login for the document to declare (document declares one: {declared}); check "
            "test_guarded_endpoint_is_still_guarded and re-record"
        )
    known = "openapi_document_incomplete" in GOLDEN.get("known_gaps", {})
    if not declared and known:
        pytest.xfail(
            f"the OpenAPI document does not fully describe GET {path}; known gap since {recorded}"
        )
    if not declared:
        pytest.fail(
            f"regression: the OpenAPI document does not fully describe GET {path}; not a gap known "
            f"on {recorded}"
        )
    if known:
        pytest.fail(
            f"gap closed, re-record: the document now declares a security requirement for {path} "
            f"(schemes: {schemes or 'none in components'}); listed as a known gap on {recorded}"
        )
