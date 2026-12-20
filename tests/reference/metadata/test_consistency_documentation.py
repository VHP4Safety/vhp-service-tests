"""The documentation criteria, over the catalogue and the public repositories behind it.

Criteria from the consortium's requirement checklist and the Hackathon-7 completeness audit
(`VHP4Safety/vhp-service-completeness`): a service developed in the project names a public source
repository that carries a README, a licence file and a CITATION.cff; it has a DOI, and the DOI is
registered; and something teaches it -- a tutorial, workflow or demo page that loads, or training
material listed under its TeSS identifier.

The population is every service that services.generated.json marks `developed_by_vhp`, read at
run time (24 on 20 December 2026). The four third-party tools the project hosts and tests for
their contract (CDKDepict, cplogd, ExpoPortal, Flame) are left out on purpose: their licence,
citation file, DOI and documentation belong to their upstream projects, and the project could not
close a gap there by its own work. So the documentation criteria run over 24 services, and the
contract and reference layers over 28.

Every test here is a live ratchet. The state of the criterion is asked now: the catalogue as it
stands in the `catalogue/` clone, the repository files from raw.githubusercontent, the DOI from
the handle API, the tutorial pages and TeSS by fetching them. The golden file holds only the gaps
that were known on the day it was recorded. A known gap that is still open is an expected failure,
stated with the live count over its denominator; a known gap that has closed fails with "gap
closed, re-record", so the improvement is written down and cannot quietly regress; a gap that is
not known fails as a regression. Re-record with `tests/reference/metadata/record_goldens.py
consistency`.

These are checks over metadata and over GitHub, not over the running services: a service can be
up and fail every one of them.
"""

from __future__ import annotations

import pytest

import consistency_live as live
from vhptests import load_golden

GOLDEN = load_golden("consistency", "documentation_criteria.json")
RECORDED = GOLDEN["recorded"]
KNOWN = GOLDEN["known_gaps"]
POPULATION = live.documentation_population()
RECORDS = live.catalogue_records()


def check(documentation, name: str, service_id: str) -> None:
    """One service against one criterion, through the ratchet."""
    met, reason = documentation["results"][name][service_id]
    meeting = sum(1 for ok, _ in documentation["results"][name].values() if ok)
    standing = (f"{meeting} of {len(documentation['results'][name])} project-developed services "
                f"meet it today ({live.CRITERIA[name]})")
    joined = "" if service_id in GOLDEN["population"] else \
        " [not in the population when the golden was recorded]"
    live.ratchet(gap=None if met is None else not met, known=service_id in KNOWN[name],
                 subject=f"{service_id}{joined}", reason=reason, standing=standing,
                 recorded=RECORDED)


# ------------------------------------------------------------------- one test per criterion

@pytest.mark.parametrize("service_id", POPULATION)
def test_every_vhp_service_names_a_source_repository(service_id, documentation):
    """The catalogue record names a public repository, where the other files can be looked for."""
    check(documentation, "source_repository", service_id)


@pytest.mark.parametrize("service_id", POPULATION)
def test_every_vhp_service_has_a_readme(service_id, documentation):
    check(documentation, "readme", service_id)


@pytest.mark.parametrize("service_id", POPULATION)
def test_every_vhp_service_has_a_licence_file(service_id, documentation):
    """A licence file in the repository root, under any of the spellings in use."""
    check(documentation, "licence_file", service_id)


@pytest.mark.parametrize("service_id", POPULATION)
def test_every_vhp_service_has_a_citation_file(service_id, documentation):
    """CITATION.cff in the repository root.

    The weakest of the criteria at the baseline run, and the one that decides whether a user can
    cite the service without reading its paper.
    """
    check(documentation, "citation_cff", service_id)


@pytest.mark.parametrize("service_id", POPULATION)
def test_every_vhp_service_has_a_doi_in_the_catalogue(service_id, documentation):
    check(documentation, "doi_in_catalogue", service_id)


@pytest.mark.parametrize("service_id", POPULATION)
def test_every_vhp_service_has_a_resolving_doi(service_id, documentation):
    """A DOI in the record that the handle system knows.

    Asked of the DOI handle API rather than the publisher's landing page, which answers 403 to
    automated clients. A service with no DOI fails this as well as the catalogue criterion.
    """
    check(documentation, "resolving_doi", service_id)


@pytest.mark.parametrize("service_id", POPULATION)
def test_every_vhp_service_has_a_tutorial_page(service_id, documentation):
    """Something that teaches the service: a page that loads, or material listed in TeSS.

    A page that answers 401, 403 or 429 refuses automated clients rather than being gone, and is
    counted as present; the reason says so.
    """
    check(documentation, "tutorial_page", service_id)


# ----------------------------------------------------------------------- the whole population

def test_the_population_is_the_recorded_one():
    """The services the criteria are asked of are the ones the known gaps were recorded for.

    The catalogue decides who is developed in the project. When that set moves, the denominator
    of every figure here moves with it and the known gaps of a service that left can no longer be
    checked, so the golden is re-recorded rather than compared across two populations.
    """
    left = sorted(set(GOLDEN["population"]) - set(POPULATION))
    joined = sorted(set(POPULATION) - set(GOLDEN["population"]))
    assert not left and not joined, (
        f"the developed-in-the-project population moved since {RECORDED}: left {left}, joined "
        f"{joined}; now {len(POPULATION)} services, recorded {len(GOLDEN['population'])}. "
        "Re-record the known gaps"
    )


def test_documentation_criteria_do_not_regress(documentation):
    """No criterion is met by fewer services than at the recording.

    One figure per criterion: the deliverable reports the baseline and the re-run, and this is the
    number both runs report. Counted live; the per-service tests say which service moved. A
    service whose sources did not answer is neither met nor missing: if the count is short of the
    baseline only by such services, the test fails as not checked rather than as a fall.
    """
    results = documentation["results"]
    now = {name: sum(1 for ok, _ in outcome.values() if ok) for name, outcome in results.items()}
    unchecked = {name: sum(1 for ok, _ in outcome.values() if ok is None)
                 for name, outcome in results.items()}
    fallen = {name: f"{now[name]} now, {count} on {RECORDED}"
              for name, count in GOLDEN["baseline"].items()
              if now.get(name, 0) + unchecked.get(name, 0) < count}
    assert not fallen, f"criteria met by fewer services than at the recording: {fallen}"
    undecided = {name: f"{now[name]} met and {unchecked[name]} not checked now, {count} met on "
                       f"{RECORDED}"
                 for name, count in GOLDEN["baseline"].items() if now.get(name, 0) < count}
    if undecided:
        pytest.fail(f"could not be checked live: {undecided}")


# --------------------------------------------------------------- the catalogue's own pointers

@pytest.mark.parametrize("service_id", POPULATION)
def test_catalogue_still_points_at_the_recorded_repository(service_id):
    """A record that pointed at a source repository still does, and at the same one.

    The repository is where the README, the licence and the citation file are looked for, so a
    changed pointer changes what every file criterion is measured on. A record that named none
    is stated by the source-repository criterion, not here.
    """
    recorded = (GOLDEN["catalogue_pointers"].get(service_id) or {}).get("repo")
    if recorded is None:
        pytest.skip("no source repository recorded for this service")
    assert live.repo_of(RECORDS.get(service_id) or {}) == recorded


@pytest.mark.parametrize("service_id", POPULATION)
def test_catalogue_still_carries_the_recorded_doi(service_id):
    recorded = (GOLDEN["catalogue_pointers"].get(service_id) or {}).get("doi")
    if recorded is None:
        pytest.skip("no DOI recorded for this service")
    assert live.doi_of(RECORDS.get(service_id) or {}) == recorded
