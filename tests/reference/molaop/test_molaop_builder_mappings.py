"""molAOP Builder: the approved KE-to-pathway mappings its public API serves.

The builder is a curation application, so its content grows: every approved proposal adds a
mapping. A reference test that pinned the totals exactly would fail every time a curator did their
job. The split used here is the one the deliverable needs:

- the *totals* are checked within a stated fraction, so a collapse (an empty database, a half-loaded
  one, a resource that stopped being served) fails while ordinary curation does not;
- the mappings of one reference key event are checked *exactly*, identifier by identifier, because
  an approved mapping is not supposed to change or disappear;
- the key-event snapshot behind the mappings is pinned by date and size, which is the data release.

KE 1115 "Increase, Reactive oxygen species" is the reference key event: it is mapped in all three
resources at high confidence and it is a member of AOP 472, the kidney case the deliverable's
end-to-end test runs on.

Nothing here writes. The proposal, approval, export-regeneration and Zenodo routes are out of
bounds for this suite.
"""

from __future__ import annotations

import pytest
import yaml

from vhptests import load_golden, service_config

SERVICE = "molaopbuilder"
CONFIG = service_config(SERVICE)
API = CONFIG["reference"]["api_base"]

# Each resource names its identifier and title differently; the goldens record them normalised.
RESOURCES = {
    "wikipathways": ("mappings", "pathway_id", "pathway_title"),
    "go_bp": ("go-mappings", "go_term_id", "go_term_name"),
    "reactome": ("reactome-mappings", "reactome_id", "pathway_name"),
}


def test_the_api_describes_itself_where_the_reference_tests_read_it(http):
    """The builder does publish an OpenAPI document, at /api/v1/spec; /api/docs is the Swagger UI
    around it. The shared contract layer currently skips this service because services.yaml records
    only the UI, so the document is checked here until that is corrected."""
    golden = load_golden(SERVICE, "api_inventory.json")["release"]
    resp = http.get(CONFIG["openapi"])
    assert resp.status_code == 200, f"/api/v1/spec returned {resp.status_code}"
    spec = yaml.safe_load(resp.text)
    assert spec.get("openapi", "").startswith("3."), (
        f"the document declares openapi {spec.get('openapi')!r}"
    )
    assert spec["info"]["version"] == golden["api_version"], (
        f"the API version moved from {golden['api_version']} to {spec['info']['version']}"
    )
    for path in ("/mappings", "/go-mappings", "/reactome-mappings", "/aops"):
        assert path in spec["paths"], (
            f"{path} is not in the published description, but the reference tests read it"
        )
        assert set(spec["paths"][path]) <= {"get", "parameters"}, (
            f"the description now gives {path} a method other than GET: "
            f"{sorted(spec['paths'][path])}; this API is documented as read-only"
        )


@pytest.fixture(scope="module")
def health(http):
    resp = http.get(CONFIG["health"])
    assert resp.status_code == 200, f"/health returned {resp.status_code}"
    return resp.json()


def test_the_service_and_its_key_event_snapshot_are_the_recorded_release(health):
    """The pin. Service version plus the AOP-Wiki key-event snapshot the mappings are made against."""
    golden = load_golden(SERVICE, "api_inventory.json")["release"]
    assert health["status"] == "healthy", f"/health reports {health['status']!r}"
    assert health["version"] == golden["service_version"], (
        f"service version moved from {golden['service_version']} to {health['version']}; "
        f"re-record reference/{SERVICE}/*.json on purpose"
    )

    snapshot = health["services"]["services"]["ke_snapshot"]
    assert snapshot["snapshot_date"] == golden["ke_snapshot_date"], (
        f"the key-event snapshot moved from {golden['ke_snapshot_date']} to "
        f"{snapshot['snapshot_date']}; mappings are now made against a different AOP-Wiki release"
    )
    assert snapshot["snapshot_size"] == golden["ke_snapshot_size"], (
        f"the snapshot holds {snapshot['snapshot_size']} key events, recorded "
        f"{golden['ke_snapshot_size']}"
    )
    assert snapshot["checked"] is True, "the service no longer checks its mappings against a snapshot"


def test_every_mapped_key_event_is_still_in_the_snapshot_or_named_as_missing(health):
    """Key events retired from AOP-Wiki leave mappings pointing nowhere. The service counts them;
    the test asserts the count stays small, because a jump means a snapshot that no longer fits."""
    snapshot = health["services"]["services"]["ke_snapshot"]
    missing = snapshot["missing_from_snapshot"]
    mapped = snapshot["mapped_key_events"]
    assert mapped > 400, f"only {mapped} key events carry a mapping; the database looks truncated"
    assert len(missing) <= 0.05 * mapped, (
        f"{len(missing)} of {mapped} mapped key events are absent from the "
        f"{snapshot['snapshot_date']} snapshot: {missing}"
    )


def test_the_three_resources_still_serve_mappings_in_the_recorded_order_of_magnitude(http):
    golden = load_golden(SERVICE, "api_inventory.json")
    tolerance = golden["tolerance"]["total_fraction"]
    live = {}
    for endpoint in ("mappings", "go-mappings", "reactome-mappings", "aops"):
        resp = http.get(f"{API}/{endpoint}", params={"per_page": 1})
        assert resp.status_code == 200, f"/{endpoint} returned {resp.status_code}"
        live[endpoint] = resp.json()["pagination"]["total"]

    for endpoint, recorded in golden["totals"].items():
        if endpoint not in live:
            continue
        got = live[endpoint]
        assert got > 0, f"/{endpoint} serves nothing; it served {recorded} when recorded"
        drift = abs(got - recorded) / recorded
        assert drift <= tolerance, (
            f"/{endpoint} serves {got} records against the recorded {recorded} ({drift:.0%} off, "
            f"tolerance {tolerance:.0%}); curation explains growth, a drop needs a reason"
        )

    mapped_only = http.get(f"{API}/aops", params={"mapped_only": "true", "per_page": 1})
    assert mapped_only.status_code == 200
    mapped_total = mapped_only.json()["pagination"]["total"]
    assert mapped_total < live["aops"], (
        "every AOP now reports a mapping, which would mean the mapped_only filter stopped filtering"
    )
    assert abs(mapped_total - golden["totals"]["aops_mapped_only"]) / golden["totals"][
        "aops_mapped_only"
    ] <= tolerance, (
        f"{mapped_total} AOPs carry at least one mapping, recorded "
        f"{golden['totals']['aops_mapped_only']}"
    )


@pytest.mark.parametrize("resource", sorted(RESOURCES))
def test_the_reference_key_event_returns_its_recorded_mappings(http, resource):
    """Exact. KE 1115's approved mappings in one resource, identifier, title and confidence."""
    golden = load_golden(SERVICE, "ke1115_mappings.json")
    ke_id = golden["ke_id"]
    endpoint, id_field, title_field = RESOURCES[resource]

    resp = http.get(f"{API}/{endpoint}", params={"ke_id": ke_id, "per_page": 50})
    assert resp.status_code == 200, f"/{endpoint}?ke_id={ke_id} returned {resp.status_code}"
    body = resp.json()
    recorded = golden[resource]

    assert body["pagination"]["total"] == recorded["total"], (
        f"{ke_id} has {body['pagination']['total']} {resource} mappings, recorded "
        f"{recorded['total']}"
    )
    live = {
        entry[id_field]: (entry[title_field], entry["confidence_level"], entry["ke_name"])
        for entry in body["data"]
    }
    for want in recorded["mappings"]:
        assert want["id"] in live, (
            f"the approved {resource} mapping {ke_id} -> {want['id']} "
            f"({want['title']}) is no longer served"
        )
        title, confidence, ke_name = live[want["id"]]
        assert title == want["title"], (
            f"{want['id']} is titled {title!r}, recorded {want['title']!r}"
        )
        assert confidence == want["confidence_level"], (
            f"{ke_id} -> {want['id']} is now {confidence!r} confidence, recorded "
            f"{want['confidence_level']!r}; a confidence level is a curator's judgement and does "
            "not drift on its own"
        )
        assert ke_name == want["ke_name"], f"{ke_id} is now named {ke_name!r}"


@pytest.mark.parametrize("endpoint", ["mappings", "go-mappings", "reactome-mappings"])
def test_every_served_mapping_can_be_traced_back_to_an_approval(http, endpoint):
    """What makes the API citable: who proposed a mapping, who approved it and when. A mapping
    served without that is a mapping nobody can trace back to a curator.

    One gap is known and recorded: 32 of the KE-WP mappings, all approved on or before 2026-03-03,
    carry no proposer because they predate the workflow that records one. The test holds that
    number as a ceiling, so the historical gap passes and a new one fails.
    """
    golden = load_golden(SERVICE, "provenance_completeness.json")["resources"][endpoint]
    entries, page = [], 1
    while page <= 10:
        resp = http.get(f"{API}/{endpoint}", params={"per_page": 200, "page": page})
        assert resp.status_code == 200, f"/{endpoint} page {page} returned {resp.status_code}"
        body = resp.json()
        entries += body["data"]
        if not body["pagination"]["next"]:
            break
        page += 1

    assert len({entry["uuid"] for entry in entries}) == len(entries), (
        f"/{endpoint}: served mappings do not all have a distinct identifier of their own"
    )

    no_proposer, cutoff = [], golden.get("legacy_approval_cutoff", "")
    for entry in entries:
        provenance = entry.get("provenance") or {}
        identifier = entry.get("pathway_id") or entry.get("go_term_id") or entry.get("reactome_id")
        for field in ("approved_by", "approved_at"):
            assert provenance.get(field), (
                f"mapping {entry['ke_id']} -> {identifier} carries no {field}: {provenance}"
            )
        if not provenance.get("proposed_by"):
            no_proposer.append((entry["ke_id"], identifier, provenance.get("approved_at", "")[:10]))

    assert len(no_proposer) <= golden["missing_proposed_by"], (
        f"/{endpoint}: {len(no_proposer)} mappings name no proposer, recorded "
        f"{golden['missing_proposed_by']}; the newest is "
        f"{max(entry[2] for entry in no_proposer)}"
    )
    late = [entry for entry in no_proposer if cutoff and entry[2] > cutoff]
    assert not late, (
        f"/{endpoint}: mappings approved after {cutoff} with no proposer recorded: {late}; the "
        "known gap is historical, and this is not part of it"
    )


def test_the_kidney_aop_has_the_recorded_mapping_coverage(http):
    """AOP 472, the kidney case. Its per-resource coverage is what section 8 of the deliverable
    builds on, so both the summary counts and the mapped identifiers are pinned."""
    golden = load_golden(SERVICE, "aop472_kidney_coverage.json")
    aop_id = golden["aop"]["aop_id"]

    resp = http.get(f"{API}/aops", params={"q": "kidney failure"})
    assert resp.status_code == 200, f"/aops search returned {resp.status_code}"
    hits = {entry["aop_id"]: entry for entry in resp.json()["data"]}
    assert aop_id in hits, (
        f"searching the builder for 'kidney failure' no longer finds {aop_id}: {sorted(hits)}"
    )
    summary = hits[aop_id]
    for field, want in golden["aop"].items():
        assert summary[field] == want, (
            f"{aop_id}: {field} is {summary[field]}, recorded {want}"
        )

    for resource, recorded in golden["per_resource"].items():
        endpoint, id_field, _ = RESOURCES[resource]
        resp = http.get(f"{API}/{endpoint}", params={"aop_id": aop_id, "per_page": 100})
        assert resp.status_code == 200, f"/{endpoint}?aop_id={aop_id} returned {resp.status_code}"
        entries = resp.json()["data"]
        assert len(entries) == recorded["mapping_count"], (
            f"{aop_id} has {len(entries)} {resource} mappings, recorded "
            f"{recorded['mapping_count']}"
        )
        assert sorted(e[id_field] for e in entries) == recorded["identifiers"], (
            f"{aop_id}: the {resource} identifiers mapped to its key events have changed"
        )
        assert sorted({e["ke_id"] for e in entries}) == recorded["key_events"], (
            f"{aop_id}: the set of key events carrying a {resource} mapping has changed"
        )


def test_the_kidney_aop_go_coverage_is_recorded_per_key_event(http):
    """The GO side of AOP 472, which `/go-mappings` cannot be asked for as an AOP.

    The other two resources take an `aop_id` filter, so the test above pins them in one request
    each. `/go-mappings` does not, so the GO mappings of this case are pinned key event by key
    event: term, name and confidence for each of the eight key events of AOP 472 that carry any
    mapping. The per-key-event counts are then reconciled with the `go_ke_count` the builder
    reports for the AOP, which is the check that matters - a summary count and the records behind
    it disagreeing is how a coverage figure quoted in the deliverable goes wrong.
    """
    golden = load_golden(SERVICE, "aop472_kidney_coverage.json")
    recorded = golden["go_bp_by_key_event"]

    with_go, mapping_count = 0, 0
    for ke_id, want in recorded["mappings"].items():
        resp = http.get(f"{API}/go-mappings", params={"ke_id": ke_id, "per_page": 50})
        assert resp.status_code == 200, f"/go-mappings?ke_id={ke_id} returned {resp.status_code}"
        live = sorted(
            [entry["go_term_id"], entry["go_term_name"], entry["confidence_level"]]
            for entry in resp.json()["data"]
        )
        assert live == sorted(want), (
            f"{ke_id}: the builder now serves {live} GO mappings, recorded {sorted(want)}"
        )
        mapping_count += len(live)
        with_go += 1 if live else 0

    assert with_go == recorded["key_events_with_go"], (
        f"{with_go} of the kidney AOP's mapped key events carry a GO mapping, recorded "
        f"{recorded['key_events_with_go']}"
    )
    assert mapping_count == recorded["mapping_count"], (
        f"{mapping_count} GO mappings across the kidney AOP, recorded {recorded['mapping_count']}"
    )

    resp = http.get(f"{API}/aops", params={"q": "kidney failure"})
    summary = {entry["aop_id"]: entry for entry in resp.json()["data"]}[golden["aop"]["aop_id"]]
    assert summary["go_ke_count"] == with_go, (
        f"the builder summarises AOP 472 as {summary['go_ke_count']} key events with a GO mapping "
        f"while {with_go} of them actually serve one; the summary and the records disagree"
    )


def test_the_go_endpoint_still_cannot_be_filtered_by_aop(http):
    """A finding kept visible rather than only written down.

    `/mappings` and `/reactome-mappings` document and honour an `aop_id` filter; `/go-mappings`
    documents no such parameter and silently ignores it, answering 200 with the whole collection.
    A client asking for one AOP's GO mappings therefore gets all of them and no warning. The test
    asserts the current behaviour so that implementing the filter fails here and says to re-record
    the GO block above as a single per-AOP query.
    """
    golden = load_golden(SERVICE, "aop472_kidney_coverage.json")
    aop_id = golden["aop"]["aop_id"]
    unfiltered = http.get(f"{API}/go-mappings", params={"per_page": 1})
    assert unfiltered.status_code == 200
    whole_collection = unfiltered.json()["pagination"]["total"]

    resp = http.get(f"{API}/go-mappings", params={"aop_id": aop_id, "per_page": 1})
    assert resp.status_code == 200, (
        f"/go-mappings?aop_id={aop_id} returned {resp.status_code}; it used to answer 200 with the "
        "filter ignored, so the endpoint's handling of an unknown parameter has changed"
    )
    filtered = resp.json()["pagination"]["total"]
    assert filtered == whole_collection, (
        f"/go-mappings?aop_id={aop_id} now returns {filtered} of {whole_collection} records, so the "
        "AOP filter has been implemented; re-record go_bp_by_key_event in "
        f"reference/{SERVICE}/aop472_kidney_coverage.json as a per-AOP query and drop this test"
    )

    for endpoint in ("mappings", "reactome-mappings"):
        resp = http.get(f"{API}/{endpoint}", params={"aop_id": aop_id, "per_page": 1})
        assert resp.status_code == 200, f"/{endpoint} returned {resp.status_code}"
        total = resp.json()["pagination"]["total"]
        assert 0 < total == golden["per_resource"][
            "wikipathways" if endpoint == "mappings" else "reactome"
        ]["mapping_count"], (
            f"/{endpoint}?aop_id={aop_id} reports {total} records, which no longer matches the "
            "recorded coverage of the kidney case"
        )
