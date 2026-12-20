"""VHP4Safety Glossary (catalogue id ``vhp_glossary``).

The glossary has no query API: it is a static site plus one ontology file served next to the
rendered pages, so there is nothing to ask a question of. What can be tested is the file every
other VHP4Safety component dereferences. Each service record in the catalogue annotates itself
with glossary identifiers for its stage and substage, and the platform renders those labels, so
the file is a real dependency and not only documentation.

The file carries no version. It is pinned by Last-Modified and ETag, recorded in
``reference/vhp_glossary/ontology.json``.

One test in this module fails on purpose: the file is served with the wrong content type. See
``reports/aop-knowledge.md``.
"""

from __future__ import annotations

import re

import pytest

from aopknowledge_support import assert_close
from record_goldens import parse_glossary
from vhptests import ROOT, load_golden, service_config

CONFIG = service_config("vhp_glossary")
TOLERANCE = CONFIG["count_tolerance"]
TURTLE_TYPES = ("text/turtle", "application/x-turtle")
CATALOGUE = ROOT / "catalogue" / "docs" / "service"
GLOSSARY_REFERENCE = re.compile(r"glossary#(VHP\d+)")


@pytest.fixture(scope="module")
def golden():
    return load_golden("vhp_glossary", "ontology.json")


@pytest.fixture(scope="module")
def ontology(http):
    resp = http.get(CONFIG["ontology"])
    assert resp.status_code == 200, f"{CONFIG['ontology']} returned {resp.status_code}"
    return resp


def test_ontology_file_is_turtle_and_parses(ontology):
    """Whatever the headers say, the bytes have to be the Turtle the rest of the file assumes."""
    text = ontology.text
    assert text.lstrip().startswith("@prefix"), (
        f"{CONFIG['ontology']} does not begin with Turtle prefixes; it begins "
        f"{text.lstrip()[:60]!r}"
    )
    for prefix in ("owl:", "rdfs:", "dct:"):
        assert f"@prefix {prefix}" in text, f"the ontology declares no {prefix} prefix"
    assert parse_glossary(text), "no owl:Class with a label could be read out of the file"


def test_ontology_content_type_matches_the_serialisation(ontology, golden):
    """Known defect, recorded at the reference run: the file is named .owl and served as
    application/rdf+xml, but its content is Turtle. Any client that trusts the content type, or
    the extension, fails to parse it. Expected to fail until the service is fixed."""
    declared = ontology.headers.get("content-type", "").split(";")[0].strip()
    assert declared in TURTLE_TYPES, (
        f"{CONFIG['ontology']} serves Turtle but declares {declared!r}. Recorded at the reference "
        f"run as {golden['release']['content_type']!r}; serve it as text/turtle, or publish the "
        f"file as glossary.ttl alongside a real RDF/XML glossary.owl"
    )


def test_ontology_is_pinnable(ontology, golden):
    """A file with no version needs validators, or no consumer can tell a reload from an edit."""
    assert ontology.headers.get("ETag"), "the ontology file is served without an ETag"
    assert ontology.headers.get("Last-Modified"), (
        "the ontology file is served without Last-Modified; it cannot be pinned at all"
    )
    if ontology.headers.get("ETag") != golden["release"]["etag"]:
        pytest.xfail(
            f"the glossary was edited since the reference run: ETag {ontology.headers['ETag']} "
            f"against the recorded {golden['release']['etag']}, Last-Modified "
            f"{ontology.headers.get('Last-Modified')}. Re-record to pin the new edition."
        )


def test_class_count_within_tolerance(ontology, golden):
    terms = parse_glossary(ontology.text)
    assert_close(
        len(terms), golden["classes"], TOLERANCE, "glossary classes", golden["release"]["etag"]
    )
    vhp = sum(1 for term in terms if term.startswith("VHP"))
    assert_close(
        vhp, golden["vhp_identifiers"], TOLERANCE, "VHP-numbered classes", golden["release"]["etag"]
    )


def test_pinned_terms_keep_their_labels(ontology, golden):
    """The stage and substage every catalogue record uses. Their labels are rendered in the
    platform's service pages, so a silent rewording changes what the platform says a service does."""
    terms = parse_glossary(ontology.text)
    for identifier, expected in golden["terms"].items():
        assert identifier in terms, f"glossary term {identifier} has disappeared"
        assert terms[identifier]["label"] == expected["label"], (
            f"{identifier} is now labelled {terms[identifier]['label']!r}, recorded was "
            f"{expected['label']!r}"
        )
        assert terms[identifier]["abbreviation"] == expected["abbreviation"]


def test_every_glossary_identifier_used_by_the_catalogue_resolves(ontology):
    """The catalogue is the other half of this dependency: each service record points at glossary
    identifiers for its stage and substage. An identifier the glossary does not define renders as
    a blank annotation on the platform."""
    used = set()
    for record in sorted(CATALOGUE.glob("*.json")):
        used |= set(GLOSSARY_REFERENCE.findall(record.read_text()))
    assert used, f"no glossary references found in {CATALOGUE}; the catalogue may not be vendored"
    missing = sorted(used - set(parse_glossary(ontology.text)))
    assert not missing, (
        f"the catalogue annotates services with glossary identifiers the glossary does not "
        f"define: {missing}"
    )


def test_the_glossary_has_no_query_api(http):
    """Recorded rather than assumed: a per-term URI does not dereference, so the only
    machine-readable route to the glossary is downloading the whole file."""
    assert CONFIG["api"] == "none", "services.d says the glossary has an API; this test is stale"
    term = next(iter(service_config("vhp_glossary")["reference_terms"]))
    resp = http.get(f"{CONFIG['page'].rstrip('/')}/{term}")
    assert resp.status_code == 404, (
        f"{CONFIG['page']}{term} now answers {resp.status_code}: the glossary has gained a "
        f"per-term route and this group's tests should query it instead of parsing the file"
    )
