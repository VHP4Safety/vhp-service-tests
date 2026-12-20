"""molAOP Analyser: the read-only surface of a session-based application.

The analyser has no machine API for its results, and this suite does not pretend otherwise. An
analysis starts with a POST of an expression table, runs server-side against a session, and the
answer is a rendered page; there is no way to ask it for the enrichment of a fixed input over HTTP
and get a stable document back. Starting one from a test would also be a real computation on a
shared service, which the rules for this suite rule out.

What can be tested without starting an analysis, and is worth testing:

- the service's own health and version,
- `/api/aops`, the one read-only JSON endpoint: the inventory of AOPs it offers for analysis,
  with the mapping coverage of each,
- that the inventory agrees with the builder, since both are views on the same curated mappings -
  the cross-check is the substantive test here, because a stale analyser serving an inventory the
  builder has moved past is the realistic failure,
- that the analysis entry points are still POST-only, so the surface has not quietly grown.

That the enrichment statistics themselves are right is not tested here and cannot be, from outside.
It is recorded as a gap in the group report.
"""

from __future__ import annotations

import time

import httpx
import pytest

from vhptests import load_golden, service_config

SERVICE = "molaopanalyser"
CONFIG = service_config(SERVICE)
REF = CONFIG["reference"]
BUILDER_API = service_config("molaopbuilder")["reference"]["api_base"]


@pytest.fixture(scope="module")
def inventory(http):
    """The AOP inventory, fetched with a client of this module's own.

    `/api/aops` took 19.1 s and 24.9 s when recorded, so the suite's shared 30 s timeout is not a
    safe margin for it; a longer one here keeps the test failing for the right reason instead of
    failing as a timeout. The response time itself is then asserted against a recorded budget, so
    the slowness is reported rather than worked around.
    """
    timeout = httpx.Timeout(float(REF["aops_timeout_seconds"]), connect=10.0)
    with httpx.Client(headers=http.headers, timeout=timeout, follow_redirects=True) as patient:
        started = time.monotonic()
        resp = patient.get(REF["aops_endpoint"])
        elapsed = time.monotonic() - started
    assert resp.status_code == 200, f"/api/aops returned {resp.status_code}"
    body = resp.json()
    assert isinstance(body, list), f"/api/aops returned a {type(body).__name__}, not a list"
    return body, elapsed


def test_the_aop_inventory_answers_inside_its_recorded_budget(inventory):
    """A finding kept visible: the inventory is slow enough that the suite's shared client times
    out on it in a bad run. The budget is what a reader of the deliverable should see move."""
    golden = load_golden(SERVICE, "api_aops.json")["response_time"]
    _, elapsed = inventory
    assert elapsed <= golden["budget_seconds"], (
        f"/api/aops answered in {elapsed:.1f} s, past the recorded budget of "
        f"{golden['budget_seconds']} s (it took {golden['recorded_seconds']} s when recorded)"
    )


def test_the_service_reports_the_recorded_version_and_a_live_database(http):
    golden = load_golden(SERVICE, "app_surface.json")
    resp = http.get(CONFIG["health"])
    assert resp.status_code == 200, f"/health returned {resp.status_code}"
    health = resp.json()
    assert health["status"] == golden["health"]["status"], (
        f"/health reports {health['status']!r}, recorded {golden['health']['status']!r}"
    )
    assert health["database"] is True, (
        "the analyser reports its database as unavailable, so no AOP network can be drawn"
    )
    assert health["version"] == golden["release"]["service_version"], (
        f"service version moved from {golden['release']['service_version']} to "
        f"{health['version']}; re-record reference/{SERVICE}/*.json on purpose"
    )


def test_the_aop_inventory_has_the_recorded_shape_and_reference_entries(inventory):
    golden = load_golden(SERVICE, "api_aops.json")
    inventory, _ = inventory
    assert len(inventory) == golden["entry_count"], (
        f"/api/aops offers {len(inventory)} AOPs, recorded {golden['entry_count']}"
    )
    assert sorted(inventory[0]) == golden["entry_keys"], (
        f"an inventory entry now carries {sorted(inventory[0])}, recorded {golden['entry_keys']}"
    )

    by_id = {entry["aop_id"]: entry for entry in inventory}
    for aop_id, want in golden["reference_entries"].items():
        assert aop_id in by_id, f"{aop_id} has dropped out of the analyser's inventory"
        assert by_id[aop_id] == want, (
            f"{aop_id}: the analyser now reports {by_id[aop_id]}, recorded {want}"
        )

    coverage = [entry["mapped_ke_count"] for entry in inventory]
    assert coverage == sorted(coverage, reverse=True), (
        "the inventory is no longer ordered by mapping coverage, so the AOPs a user is offered "
        "first are no longer the best-mapped ones"
    )
    assert all(
        entry["mapped_ke_count"] <= entry["ke_count"] for entry in inventory
    ), "an AOP reports more mapped key events than it has key events"


def test_the_inventory_agrees_with_the_builder_on_the_kidney_aop(http, inventory):
    """Both services read the same curated mappings. If they disagree, one of them is stale, and a
    user comparing the builder's coverage with the analyser's gets two different answers."""
    golden = load_golden(SERVICE, "api_aops.json")
    inventory, _ = inventory
    aop_id = "AOP:472"
    analyser = {entry["aop_id"]: entry for entry in inventory}[aop_id]

    resp = http.get(f"{BUILDER_API}/aops", params={"q": "kidney failure"})
    assert resp.status_code == 200, f"the builder's /aops returned {resp.status_code}"
    builder = {entry["aop_id"]: entry for entry in resp.json()["data"]}[aop_id.replace(":", " ")]

    assert analyser["title"] == builder["aop_title"], (
        f"{aop_id} is titled {analyser['title']!r} by the analyser and "
        f"{builder['aop_title']!r} by the builder"
    )
    for field, builder_field in (
        ("ke_count", "ke_count"),
        ("mapped_ke_count", "mapped_ke_count"),
    ):
        assert analyser[field] == builder[builder_field], (
            f"{aop_id}: the analyser reports {field}={analyser[field]}, the builder "
            f"{builder[builder_field]}; one of the two is serving a stale mapping state"
        )
    for resource, builder_field in (
        ("WikiPathways", "wikipathways_ke_count"),
        ("GO_BP", "go_ke_count"),
        ("Reactome", "reactome_ke_count"),
    ):
        assert analyser["mapped_ke_by_resource"][resource] == builder[builder_field], (
            f"{aop_id}: {resource} coverage is {analyser['mapped_ke_by_resource'][resource]} in "
            f"the analyser and {builder[builder_field]} in the builder"
        )
    assert analyser == golden["reference_entries"][aop_id], (
        "both services agree with each other but no longer with the recorded reference"
    )


def test_the_pages_a_user_reaches_are_all_served(http):
    """A session application that serves its landing page and 404s its documentation still looks
    alive to an uptime check. The recorded sizes catch a page that became an error page."""
    golden = load_golden(SERVICE, "app_surface.json")
    for path, want in golden["pages"].items():
        resp = http.get(REF["base"].rstrip("/") + path)
        assert resp.status_code == want["status"], (
            f"{path} returned {resp.status_code}, recorded {want['status']}"
        )
        assert resp.headers.get("content-type", "").startswith(want["content_type"]), (
            f"{path} came back as {resp.headers.get('content-type')!r}"
        )
        assert len(resp.text) >= 0.5 * want["length"], (
            f"{path} is {len(resp.text)} bytes against the recorded {want['length']}; a page that "
            "lost half its content is an error page, not the page"
        )


def test_the_analysis_entry_points_are_still_post_only(http):
    """Read-only by construction: a GET is enough to see that these need a POST. Nothing is sent,
    so no analysis is started. If one of them starts answering a GET, the surface has grown and
    this group gains an endpoint that can really be tested."""
    for path in REF["post_only_paths"]:
        resp = http.get(REF["base"].rstrip("/") + path)
        assert resp.status_code == 405, (
            f"GET {path} returned {resp.status_code}, not 405; the analyser's read-only surface "
            f"has changed, so reference/{SERVICE}/app_surface.json needs revisiting"
        )
        allow = resp.headers.get("allow", "")
        assert "POST" in allow, f"{path} refuses GET but does not declare POST either: {allow!r}"
