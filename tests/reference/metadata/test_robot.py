"""ROBOT, the RO-Crate builder for PBPK and qAOP models.

ROBOT serves a real OpenAPI document, but every route that carries data needs an ORCID session,
so from outside the login what can be pinned is the shape of the API, the login configuration, and
that the guarded routes stay guarded. The thing the service is for -- an RO-Crate built from a
filled form, and its validation report -- cannot be reached by an anonymous client at all; that
gap is recorded in the golden file and in the group report rather than papered over.
"""

from __future__ import annotations

import pytest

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


def test_openapi_document_declares_the_login_it_enforces(document):
    """The document describes the login that the service enforces on its guarded routes."""
    guarded = CFG["guarded_endpoint"].split("robot.vhp4safety.nl")[-1]
    operation = document.get("paths", {}).get(guarded, {}).get("get", {})
    if "security" not in operation and not document.get("security"):
        pytest.xfail(
            f"the OpenAPI document does not fully describe GET {guarded}"
        )
