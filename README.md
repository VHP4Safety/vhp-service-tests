# vhp-service-tests

Automated tests for the services of the [VHP4Safety](https://vhp4safety.nl) Virtual Human
Platform. They check what comes out of each service, from outside the hosting cluster, so the
platform keeps being tested after the project ends.

The list of services comes from the platform's service catalogue
([VHP4Safety/cloud](https://github.com/VHP4Safety/cloud)). Availability and data freshness are
watched separately by the TGX monitor (status page: https://status.bigcat-bioinformatics.org/).

## What is tested

| Layer | What it checks | Where |
| --- | --- | --- |
| Contract | the service's OpenAPI document is valid, and an example request returns what it promises | `tests/contract/` |
| Reference outputs | a fixed input gives the recorded output, pinned to a data release (WP1.3 services) | `tests/reference/` |
| Metadata | the catalogue record has a working URL, licence, DOI and responsible partner | `tests/metadata/` |

## Running locally

    python -m venv .venv && . .venv/bin/activate
    pip install -r requirements.txt
    git clone --depth 1 https://github.com/VHP4Safety/cloud catalogue
    python scripts/build_service_list.py --catalogue catalogue/docs/service
    pytest

The tests run every Monday on GitHub Actions and can be started by hand from the Actions tab.

## Adding your service

1. Make sure your service has a record in the catalogue.
2. Add an entry to `services.yaml` with its OpenAPI URL and one cheap example request, or
   `api: none` if it has no machine API.
3. For a reference test, add a module under `tests/reference/` and record the expected output
   under `reference/<service id>/`.
