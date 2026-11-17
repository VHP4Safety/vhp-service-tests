"""Contract layer: a service that publishes an API serves a valid description of it, and a cheap
example request returns what that description promises.

Availability itself is not tested here; tgx-monitor watches that continuously.
"""

from __future__ import annotations

import pytest
import yaml
from openapi_spec_validator import validate


def test_openapi_document_is_valid(service, http):
    url = service["config"].get("openapi")
    if not url:
        pytest.skip("no OpenAPI document configured")
    resp = http.get(url)
    assert resp.status_code == 200, f"{url} returned {resp.status_code}"
    spec = yaml.safe_load(resp.text)  # JSON is valid YAML
    assert isinstance(spec, dict), f"{url} did not return an OpenAPI object"
    validate(spec)


def test_example_request(service, http):
    example = service["config"].get("example")
    if not example:
        pytest.skip("no example request configured")
    resp = http.get(example["path"])
    assert resp.status_code == 200, f"{example['path']} returned {resp.status_code}"
    # Some hosts answer 200 on any path with an HTML shell, so the content type is the real check.
    ctype = resp.headers.get("content-type", "")
    assert ctype.startswith(example["content_type"]), f"expected {example['content_type']}, got {ctype}"
    if example["content_type"] == "application/json":
        resp.json()


def test_api_is_declared(service):
    """Every in-scope service either describes its API or says it has none (UI only)."""
    cfg = service["config"]
    declared = any(k in cfg for k in ("openapi", "docs", "sparql", "example")) or cfg.get("api") == "none"
    if not declared:
        pytest.xfail("no API information in services.yaml yet")
