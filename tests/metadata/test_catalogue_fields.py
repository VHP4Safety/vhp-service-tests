"""Metadata layer: the catalogue record of every in-scope service is complete enough for a user
to find, cite and reuse the service.

Criteria follow the consortium's requirement checklist (VHP4Safety/platform-requirements) and the
Hackathon-7 completeness audit (VHP4Safety/vhp-service-completeness). Extend here, not in the
catalogue repo.

Two populations, both read from the catalogue at run time (see tests/conftest.py): a reachable URL
is asked of every service in scope, developed or hosted; the documentation criteria (licence, DOI,
responsible partner) only of the services developed in the project, since a hosted third-party
tool is documented by its upstream. A failure here is fixed in the catalogue record in
VHP4Safety/cloud (docs/service/<id>.json), not in this repository or in the service.
"""

from __future__ import annotations

import pytest

CATALOGUE_FIX = "catalogue fix: add it to docs/service/{file} in VHP4Safety/cloud"


def test_has_reachable_url(service, service_http):
    """The catalogue URL of an in-scope service answers below 400.

    Fetched with the service's own timeout from services.yaml where it sets one, so a slow but
    working service is not reported as unreachable.
    """
    url = service["url"]
    assert url, "catalogue record has no URL; " + CATALOGUE_FIX.format(file=service["source_file"])
    resp = service_http.get(url)
    assert resp.status_code < 400, f"{url} returned {resp.status_code}"


def test_has_licence(developed_service):
    assert developed_service["license"], (
        "no licence in the catalogue record; " + CATALOGUE_FIX.format(file=developed_service["source_file"])
    )


def test_has_doi(developed_service):
    """A developed service carries a DOI in its catalogue record, so that it can be cited.

    Whether the DOI resolves and what it points at is checked by the consistency layer in
    tests/reference/metadata/; this test only asks the catalogue.
    """
    assert developed_service["doi"], (
        "no DOI in the catalogue record; " + CATALOGUE_FIX.format(file=developed_service["source_file"])
    )


def test_has_partner(developed_service):
    assert developed_service["partner"], (
        "no responsible VHP partner in the catalogue record; "
        + CATALOGUE_FIX.format(file=developed_service["source_file"])
    )


def test_link_still_resolves(linked_service, http):
    url = linked_service["url"]
    if not url:
        pytest.skip("no URL")
    resp = http.get(url)
    if resp.status_code in (401, 403, 429):
        pytest.xfail(f"{url} refuses automated clients ({resp.status_code}); check by hand")
    assert resp.status_code < 400, f"{url} returned {resp.status_code}"
