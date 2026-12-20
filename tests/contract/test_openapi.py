"""Contract layer: a service that publishes an API serves a valid description of it, and a cheap
example request returns what the service promises.

What a service's API is, is declared in services.yaml (see the header there):

- an OpenAPI document (openapi:), OpenAPI 3.x or Swagger 2.0, which is fetched and validated
  against the version it declares;
- a SPARQL endpoint (api: sparql), which must answer a trivial ASK query;
- read-only JSON endpoints without an OpenAPI document (api: json), for which the example request
  is the whole contract;
- an API described in prose only (api: rest), checked through its example request;
- no machine API at all (api: none), which is recorded and not failed.

Availability itself is not tested here; tgx-monitor watches that continuously.
"""

from __future__ import annotations

import copy

import pytest
import yaml
from openapi_spec_validator import validate
from openapi_spec_validator.versions.exceptions import OpenAPIVersionNotFound
from openapi_spec_validator.versions.shortcuts import get_spec_version

API_KINDS = {"none", "sparql", "json", "rest"}
# The keys that give the contract layer something to check. A docs: link alone is not among them:
# it says where a person reads about the API, but no test here can fetch or validate anything from
# it, so a service with only docs: would pass every contract test without being tested.
TESTABLE_KEYS = ("openapi", "sparql", "example")


def _without_swagger2_file_responses(spec: dict) -> dict:
    """A copy of a Swagger 2.0 document with root "file" response schemas made plain binary.

    Swagger 2.0 allows a response schema whose root type is "file" (Response Object, "schema":
    "As an extension to the Schema Object, its root type value may also be 'file'"), but the
    validator checks response schemas as plain JSON Schema and rejects it. Rewriting just that case
    to the equivalent string/binary keeps every other part of the document under validation.
    """
    spec = copy.deepcopy(spec)

    def fix(responses):
        for response in (responses or {}).values():
            schema = response.get("schema") if isinstance(response, dict) else None
            if isinstance(schema, dict) and schema.get("type") == "file":
                response["schema"] = {"type": "string", "format": "binary"}

    fix(spec.get("responses"))
    for path_item in (spec.get("paths") or {}).values():
        for operation in (path_item or {}).values():
            if isinstance(operation, dict):
                fix(operation.get("responses"))
    return spec


def _kind(cfg: dict) -> str:
    """The kind of API a service declares, for skip messages."""
    return cfg.get("api") or ("openapi" if cfg.get("openapi") else "undeclared")


def test_api_is_declared(service):
    """Every in-scope service says what kind of API it has, and the declaration is coherent.

    services.yaml carries an entry for every service in scope, so a service without one is a new
    catalogue record that nobody has looked at yet, and that is reported as a failure. A
    declaration is either an api: kind or a key the contract layer can test (openapi:, sparql:,
    example:); a docs: link on its own is not one, because nothing here can check it.
    """
    cfg = service["config"]
    api = cfg.get("api")
    if api is None:
        testable = [k for k in TESTABLE_KEYS if cfg.get(k)]
        hint = " (docs: alone is not a declaration)" if cfg.get("docs") else ""
        assert testable, (
            f"services.yaml has no API declaration for {service['id']}{hint}: give it openapi:, "
            "sparql: or example:, or say api: none / rest / json / sparql"
        )
        return
    assert api in API_KINDS, f"api: {api!r} is not one of {sorted(API_KINDS)}"
    if api == "none":
        configured = [k for k in ("openapi", "sparql", "example") if k in cfg]
        assert not configured, f"declared api: none but configures {', '.join(configured)}"
    elif api == "sparql":
        assert cfg.get("sparql"), "declared api: sparql but gives no sparql: endpoint"
    elif api == "json":
        assert cfg.get("example"), "declared api: json but gives no example: request to check"
        assert "openapi" not in cfg, "declared api: json (no OpenAPI document) but gives openapi:"
    elif api == "rest":
        assert cfg.get("docs") or cfg.get("example"), "declared api: rest but gives no docs: or example:"


def test_openapi_document_is_valid(service, service_http):
    url = service["config"].get("openapi")
    if not url:
        pytest.skip(f"no OpenAPI document (api: {_kind(service['config'])})")
    resp = service_http.get(url)
    assert resp.status_code == 200, f"{url} returned {resp.status_code}"
    ctype = resp.headers.get("content-type", "")
    try:
        spec = yaml.safe_load(resp.text)  # JSON is valid YAML
    except yaml.YAMLError as exc:
        # An HTML page (a Swagger UI, a landing page) is the usual cause: say so, not just where
        # the parser stopped.
        pytest.fail(f"{url} is neither JSON nor YAML (content-type {ctype!r}): {exc.__class__.__name__}")
    assert isinstance(spec, dict), (
        f"{url} did not return an OpenAPI object (content-type {ctype!r}, got {type(spec).__name__})"
    )
    try:
        version = get_spec_version(spec)
    except OpenAPIVersionNotFound:
        pytest.fail(f"{url} declares neither 'openapi: 3.x' nor 'swagger: \"2.0\"'")
    if version.keyword == "swagger":
        spec = _without_swagger2_file_responses(spec)
    validate(spec, base_uri=url)


def test_sparql_endpoint_answers(service, service_http):
    """A declared SPARQL endpoint answers a trivial ASK with a SPARQL JSON result."""
    endpoint = service["config"].get("sparql")
    if not endpoint:
        pytest.skip(f"no SPARQL endpoint (api: {_kind(service['config'])})")
    resp = service_http.get(
        endpoint,
        params={"query": "ASK { ?s ?p ?o }"},
        headers={"Accept": "application/sparql-results+json"},
    )
    assert resp.status_code == 200, f"{endpoint} returned {resp.status_code}"
    body = resp.json()
    assert body.get("boolean") is True, f"{endpoint} answered ASK with {body!r}, expected true"


def test_example_request(service, service_http):
    example = service["config"].get("example")
    if not example:
        pytest.skip(f"no example request configured (api: {_kind(service['config'])})")
    resp = service_http.get(example["path"])
    assert resp.status_code == 200, f"{example['path']} returned {resp.status_code}"
    # Some hosts answer 200 on any path with an HTML shell, so the content type is the real check.
    ctype = resp.headers.get("content-type", "")
    assert ctype.startswith(example["content_type"]), f"expected {example['content_type']}, got {ctype}"
    if example["content_type"] == "application/json":
        resp.json()
