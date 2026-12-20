"""AOP-Builder: catalogued as a service, but nothing is deployed to test.

The catalogue record for `aop-builder` gives `https://github.com/VHP4Safety/aop-builder` as both the
service URL and the instance URL. It is a source repository, so there is no running instance to send
a fixed input to and no output to record. The verdict for this service is unreachable, and this
module exists to keep that verdict honest rather than silent: it fails the day a deployment appears
and the day the repository stops being public.

The evidence is the TLS certificate: a host that is really served presents a certificate for its
own name, and the candidate hosts below do not.
"""

from __future__ import annotations

import httpx
import pytest

from vhptests import load_services, service_config

SERVICE = "aop-builder"
CONFIG = service_config(SERVICE)
CANDIDATE_HOSTS = [
    "https://aop-builder.vhp4safety.nl/",
    "https://aop-builder.cloud.vhp4safety.nl/",
    "https://aopbuilder.cloud.vhp4safety.nl/",
]


def test_the_catalogue_still_points_at_a_repository_rather_than_an_instance(http):
    """What the catalogue promises. The record is not wrong about the software existing; it is
    wrong, for the purposes of a platform service catalogue, about there being a service."""
    record = next((s for s in load_services() if s["id"] == SERVICE), None)
    assert record, f"{SERVICE} is no longer in the catalogue"
    assert record["url"] == CONFIG["repository"], (
        f"the catalogue record now gives {record['url']!r} as the service URL, not the repository "
        f"{CONFIG['repository']}; a deployment may have been catalogued"
    )
    resp = http.get(record["url"])
    assert resp.status_code == 200, (
        f"the catalogued URL {CONFIG['repository']} returns {resp.status_code}; the record points "
        "at a repository, and now not even that resolves"
    )
    assert "github.com" in str(resp.url), (
        f"the catalogued URL now redirects to {resp.url}, which may mean a service has appeared"
    )


@pytest.mark.parametrize("url", CANDIDATE_HOSTS)
def test_no_instance_is_served_under_the_platform_domain(url):
    """A deployment would present a valid certificate for its own host. None of these do, which is
    the evidence behind the unreachable verdict. Verification is left on deliberately: a handshake
    that starts succeeding is exactly the signal wanted here."""
    with httpx.Client(
        headers={"User-Agent": "vhp-service-tests (+https://github.com/VHP4Safety/vhp-service-tests)"},
        timeout=httpx.Timeout(15.0, connect=10.0),
    ) as client:
        try:
            resp = client.get(url)
        except httpx.ConnectError:
            return
        except httpx.TimeoutException:
            return
    pytest.fail(
        f"{url} answered with {resp.status_code} over a valid certificate; an AOP-Builder instance "
        "may now be deployed, so write a real reference test for it and update the group report"
    )
