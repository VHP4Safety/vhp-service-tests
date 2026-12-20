"""The documentation criteria, over the catalogue and the public repositories behind it.

Criteria from the consortium's requirement checklist and the Hackathon-7 completeness audit
(`VHP4Safety/vhp-service-completeness`): a service developed in the project has a source
repository carrying a README, a licence file and a CITATION.cff, a DOI that resolves, and a page
that teaches it.

These are checks over metadata and over GitHub, not over the live services: a service can be
running perfectly and fail every one of them. Services the project only hosts are out of scope --
the licence and the citation file of a third-party tool are the upstream's business.

The ordinary tests read what the catalogue says and compare it with the recorded baseline, so
they make no GitHub calls. The tests marked heavy re-ask GitHub and the DOI handle API; the
unauthenticated GitHub API allows sixty calls an hour, which is why they do not run by default.
"""

from __future__ import annotations

import json
import re

import pytest

from vhptests import ROOT, load_golden, service_config

CFG = service_config("consistency")
GOLDEN = load_golden("consistency", "documentation_criteria.json")
VHP_SERVICES = sorted(sid for sid, row in GOLDEN["services"].items() if row["developed_by_vhp"])

GITHUB_RE = re.compile(r"github\.com/([^/\s#?]+)/([^/\s#?]+)")
TUTORIAL_KEYS = ("intro", "workflow", "workflow2", "demo", "peertube")


def records() -> dict[str, dict]:
    out = {}
    for path in sorted((ROOT / CFG["catalogue_dir"]).glob("*.json")):
        record = json.loads(path.read_text())
        if record.get("id") and record["id"] != "template":
            out[record["id"]] = record
    return out


RECORDS = records()


def repo_of(record: dict) -> str | None:
    for value in [(record.get("instance") or {}).get("source"),
                  (record.get("instance") or {}).get("ins_source"),
                  record.get("url"), record.get("deployment_docs"), record.get("release_notes")]:
        match = GITHUB_RE.search(str(value or ""))
        if match:
            return f"{match.group(1)}/{match.group(2).removesuffix('.git')}"
    return None


def tutorial_of(record: dict) -> str | None:
    for key in TUTORIAL_KEYS:
        block = record.get(key)
        if isinstance(block, dict) and block.get("url"):
            return block["url"]
    return (record.get("ELIXIR") or {}).get("tess") or None


def tutorial_urls(value: str | None) -> list[str]:
    """The pages a tutorial field names.

    Several catalogue records put more than one page in the field, separated by a semicolon, so
    the raw value is not a URL. Fetching it whole is how a test fails for the wrong reason: the
    concatenation always 404s while both pages are fine.
    """
    parts = [p.strip() for p in str(value or "").split(";")]
    return [p for p in parts if p.startswith("http")]


def doi_of(record: dict) -> str | None:
    raw = (record.get("doi") or "").strip()
    return re.sub(r"^(https?://(dx\.)?doi\.org/)", "", raw).strip() or None


# ------------------------------------------------------------------ catalogue side, no network

@pytest.mark.parametrize("service_id", VHP_SERVICES)
def test_catalogue_still_points_at_the_recorded_repository(service_id):
    """A record that pointed at a source repository still does, and at the same one.

    The repository is where the README, the licence and the citation file are checked, so losing
    the pointer makes the service unverifiable even if nothing about it changed.
    """
    recorded = GOLDEN["services"][service_id]["repo"]
    if recorded is None:
        pytest.skip("no source repository recorded for this service")
    assert repo_of(RECORDS[service_id]) == recorded


@pytest.mark.parametrize("service_id", VHP_SERVICES)
def test_catalogue_still_carries_the_recorded_doi(service_id):
    recorded = GOLDEN["services"][service_id]["doi"]
    if recorded is None:
        pytest.skip("no DOI recorded for this service")
    assert doi_of(RECORDS[service_id]) == recorded


@pytest.mark.parametrize("service_id", VHP_SERVICES)
def test_catalogue_still_carries_a_tutorial_page(service_id):
    recorded = GOLDEN["services"][service_id]["tutorial"]
    if recorded is None:
        pytest.skip("no tutorial page recorded for this service")
    assert tutorial_of(RECORDS[service_id]), "the record no longer points at a page that teaches it"


def test_documentation_criteria_do_not_regress():
    """The number of services meeting each criterion does not fall below the baseline.

    One figure per criterion rather than a per-service pass: the deliverable reports the baseline
    and the re-run, and this is the number both runs report.
    """
    summary = GOLDEN["summary_developed_by_vhp"]
    now = {
        "records": len(VHP_SERVICES),
        "with_repo": sum(1 for s in VHP_SERVICES if repo_of(RECORDS[s])),
        "with_doi": sum(1 for s in VHP_SERVICES if doi_of(RECORDS[s])),
        "with_tutorial": sum(1 for s in VHP_SERVICES if tutorial_of(RECORDS[s])),
    }
    fallen = {k: (summary[k], v) for k, v in now.items() if v < summary[k]}
    assert not fallen, f"criteria met by fewer services than at the baseline run: {fallen}"


def test_every_vhp_service_has_a_citation_file():
    """CITATION.cff in the source repository of every service the project developed.

    The weakest of the criteria at the baseline run, and the one that decides whether a user can
    cite the service without reading its paper. Stated as an open gap, with the services named.
    """
    summary = GOLDEN["summary_developed_by_vhp"]
    missing = sorted(sid for sid in VHP_SERVICES
                     if not (GOLDEN["services"][sid].get("repo_assets") or {}).get("citation_cff"))
    if missing:
        pytest.xfail(
            f"{summary['with_citation_cff']} of {summary['records']} services developed in the "
            f"project carry a CITATION.cff; missing or unverifiable for: {', '.join(missing)}"
        )


def test_every_vhp_service_has_a_resolving_doi():
    """A registered DOI for every service the project developed."""
    summary = GOLDEN["summary_developed_by_vhp"]
    missing = sorted(sid for sid in VHP_SERVICES if not GOLDEN["services"][sid]["doi"])
    if missing:
        pytest.xfail(
            f"{summary['with_doi']} of {summary['records']} services developed in the project "
            f"carry a DOI in the catalogue; missing for: {', '.join(missing)}"
        )


def test_every_vhp_service_has_a_licence_file():
    summary = GOLDEN["summary_developed_by_vhp"]
    missing = sorted(sid for sid in VHP_SERVICES
                     if not (GOLDEN["services"][sid].get("repo_assets") or {}).get("license"))
    if missing:
        pytest.xfail(
            f"{summary['with_licence_file']} of {summary['records']} services developed in the "
            f"project carry a licence file in their repository; missing or unverifiable for: "
            f"{', '.join(missing)}"
        )


# ----------------------------------------------------------------------- live side, heavy

@pytest.mark.heavy
def test_recorded_repository_assets_are_still_there(http):
    """Re-ask GitHub for the README, licence and citation file of every recorded repository.

    Heavy because it is one request per repository, and the unauthenticated API allows sixty an
    hour. Only the assets recorded as present are re-checked: an asset that appears is good news
    and belongs in a re-recording, not in a failure.
    """
    gone = []
    for sid in VHP_SERVICES:
        assets = GOLDEN["services"][sid].get("repo_assets") or {}
        repo = GOLDEN["services"][sid]["repo"]
        if not assets.get("reachable"):
            continue
        for asset, filenames in (("readme", ["README.md", "readme.md", "README.rst", "README"]),
                                 # Both spellings and both extensions: VHP4Safety/glossary carries
                                 # LICENCE.md, which a list of only the American spellings misses,
                                 # and the test then reports a licence that is there as gone.
                                 ("license", ["LICENSE", "LICENSE.md", "LICENSE.txt", "license",
                                              "LICENCE", "LICENCE.md", "LICENCE.txt", "COPYING"]),
                                 ("citation_cff", ["CITATION.cff", "citation.cff"])):
            if not assets.get(asset):
                continue
            if not any(http.head(f"https://raw.githubusercontent.com/{repo}/HEAD/{name}")
                       .status_code == 200 for name in filenames):
                gone.append(f"{sid} ({repo}): {asset}")
    assert not gone, "recorded repository assets no longer found: " + "; ".join(gone)


@pytest.mark.heavy
def test_recorded_dois_still_resolve(http):
    """Every DOI recorded as registered is still registered.

    Asked of the DOI handle API rather than the publisher's landing page, which answers 403 to
    automated clients.
    """
    unregistered = []
    for sid in VHP_SERVICES:
        doi = GOLDEN["services"][sid]["doi"]
        if not doi or not (GOLDEN["services"][sid].get("doi_check") or {}).get("registered"):
            continue
        resp = http.get(f"{CFG['handle_api']}{doi}")
        body = resp.json() if resp.headers.get("content-type", "").startswith("application/json") \
            else {}
        if body.get("responseCode") != 1:
            unregistered.append(f"{sid}: {doi} (responseCode {body.get('responseCode')})")
    assert not unregistered, "DOIs that no longer resolve: " + "; ".join(unregistered)


@pytest.mark.heavy
def test_recorded_tutorial_pages_still_load(http):
    """Every page recorded as teaching a service still answers."""
    broken = []
    for sid in VHP_SERVICES:
        for url in tutorial_urls(GOLDEN["services"][sid]["tutorial"]):
            resp = http.get(url)
            if resp.status_code in (401, 403, 429):
                continue  # refuses automated clients; not evidence that the page is gone
            if resp.status_code >= 400:
                broken.append(f"{sid}: {url} returned {resp.status_code}")
    assert not broken, "tutorial pages that no longer load: " + "; ".join(broken)
