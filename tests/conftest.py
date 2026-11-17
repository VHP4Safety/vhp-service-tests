from __future__ import annotations

import pytest

from vhptests import client, load_services

SERVICES = load_services()
FULL = [s for s in SERVICES if s["scope"] == "full"]


def ids(services):
    return [s["id"] for s in services]


@pytest.fixture(scope="session")
def http():
    with client() as c:
        yield c


def pytest_generate_tests(metafunc):
    if "service" in metafunc.fixturenames:
        metafunc.parametrize("service", FULL, ids=ids(FULL))
    if "linked_service" in metafunc.fixturenames:
        rest = [s for s in SERVICES if s["scope"] == "link-check"]
        metafunc.parametrize("linked_service", rest, ids=ids(rest))
