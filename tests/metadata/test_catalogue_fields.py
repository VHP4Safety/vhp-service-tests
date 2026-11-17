"""Metadata layer: the catalogue record of every in-scope service is complete enough for a user
to find, cite and reuse the service.

Criteria follow the consortium's requirement checklist (VHP4Safety/platform-requirements) and the
Hackathon-7 completeness audit (VHP4Safety/vhp-service-completeness). Extend here, not in the
catalogue repo.
"""

from __future__ import annotations

import pytest


def test_has_reachable_url(service, http):
    url = service["url"]
    assert url, "catalogue record has no URL"
    resp = http.get(url)
    assert resp.status_code < 400, f"{url} returned {resp.status_code}"


def test_has_licence(service):
    assert service["license"], "no licence in the catalogue record"


def test_has_doi(service):
    if not service["developed_by_vhp"]:
        pytest.skip("third-party tool hosted by the project; DOI is the upstream's business")
    assert service["doi"], "no DOI in the catalogue record"


def test_has_partner(service):
    if not service["developed_by_vhp"]:
        pytest.skip("third-party tool hosted by the project")
    assert service["partner"], "no responsible VHP partner in the catalogue record"


def test_link_still_resolves(linked_service, http):
    url = linked_service["url"]
    if not url:
        pytest.skip("no URL")
    resp = http.get(url)
    if resp.status_code in (401, 403, 429):
        pytest.xfail(f"{url} refuses automated clients ({resp.status_code}); check by hand")
    assert resp.status_code < 400, f"{url} returned {resp.status_code}"
