# vhp-service-tests

Automated tests for the services of the [VHP4Safety](https://vhp4safety.nl) Virtual Human
Platform. They check what comes out of each service, from outside the hosting cluster, so the
platform keeps being tested after the project ends.

The list of services comes from the platform's service catalogue
([VHP4Safety/cloud](https://github.com/VHP4Safety/cloud)). Availability and data freshness are
watched separately by the TGX monitor (status page: https://status.bigcat-bioinformatics.org/).

## What is tested

Which services are in scope is read from the catalogue at run time, never fixed in the tests. At
catalogue commit `26993f3` (2 December 2026) that is 28 of its 54 services: 24 developed in the
project, and 4 third-party tools hosted on project infrastructure (CDK Depict, cpLogD, ExpoPortal,
Flame). The other 26 are checked only for a link that still resolves. The contract and reference
layers report against the 28; the documentation criteria (licence, DOI, responsible partner,
citation file, tutorial) against the 24, because a hosted third-party tool is documented by its
upstream. `services.generated.json` records the catalogue commit and the size of each population
for every run.

| Layer | What it checks | Where |
| --- | --- | --- |
| Contract | the API each service declares in `services.yaml` is there: an OpenAPI document (3.x or Swagger 2.0) that validates, a SPARQL endpoint that answers, and an example request that returns what it promises | `tests/contract/` |
| Metadata | the catalogue record has a working URL, and a developed service a licence, DOI and responsible partner | `tests/metadata/` |
| Reference outputs | a fixed input gives the recorded output, pinned to a data release, in five groups (see `tests/reference/README.md`) | `tests/reference/<group>/` |
| Consistency | the catalogue against the platform's case-study pages, and the catalogued tools against their public repositories (README, licence, citation file, DOI, tutorial); it checks the catalogue and the repositories, not a running service | `tests/reference/metadata/` |

Every run writes `results/junit.xml` and `results/live-counts.json`, the counts measured live (how
many services passed each check, out of which population, on which date). Run outputs are not
committed; a run kept as a baseline for a report is copied into `results/baseline-<date>/` and
then scrubbed with `python scripts/scrub_run.py results/baseline-<date>`, which removes the local
paths and the machine name that pytest writes into `junit.xml`.

## Running locally

    python -m venv .venv && . .venv/bin/activate
    pip install -r requirements.txt
    git clone https://github.com/VHP4Safety/cloud catalogue
    python scripts/build_service_list.py --catalogue catalogue/docs/service
    pytest

The catalogue is cloned whole, with its history, for two reasons. The consistency layer reads
`docs/methods` as well as `docs/service`, and `build_service_list.py` records the catalogue commit
it read in `services.generated.json`, so a run can be traced to the state of the catalogue it was
taken against. To repeat a baseline, check out the commit it records before building the list:

    git -C catalogue checkout <commit from results/baseline-<date>/services.generated.json>

A catalogue copied without its `.git` directory still works; the list then records a sha256 digest
of the record files instead of a commit. The same happens when the clone has uncommitted changes
under `docs/`: the list then records the digest, the commit the changes sit on as `base_commit`,
and the changed paths, and no `commit`, so a run is never quoted against a commit whose content it
did not read.

Every reference test is listed in [`docs/reference-tests.md`](docs/reference-tests.md) with its input,
the output it compares, what that output is pinned to and its outcome in the baseline run. It is written
by hand; `python scripts/check_reference_doc.py` fails if a test is missing from it or named there and
gone from the suite. The page is Appendix B of VHP4Safety deliverable D1.3.3.

The tests run every Monday on GitHub Actions and can be started by hand from the Actions tab.

## Adding your service

1. Make sure your service has a record in the catalogue.
2. Add an entry to `services.yaml` with its group, and either its OpenAPI URL and one cheap
   example request, `api: json` with an example request if it serves read-only JSON without an
   OpenAPI document, `api: sparql` with its endpoint, or `api: none` if it has no machine API. The
   header of `services.yaml` lists the keys.
3. For a reference test, add a module under `tests/reference/<group>/`, put the settings only it
   reads in `services.d/<group>.yaml`, and record the expected output under
   `reference/<service id>/`.
