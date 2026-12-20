"""ExpoPortal, the exposure-science ontology repository (an OntoPortal instance).

ExpoPortal has a machine API in two parts, and only one of them is open. The portal's own REST API
answers 401 to anything carrying data without an account key, and the web interface builds its
ontology list in the browser, so neither can be read by an anonymous client. The triple store
behind the portal answers SPARQL without a key, and that is what these tests read.

The questions put to it are fixed: which ontologies the portal holds, and how many OWL classes the
AOP Ontology submission carries. The answers are recorded in the golden file together with the
release they were taken at -- an OntoPortal instance publishes no version number, so the size of
its metadata graph and the named AOPO submission graph stand in for one.

Re-record with `tests/reference/metadata/record_goldens.py expoportal`.
"""

from __future__ import annotations

import pytest

from vhptests import load_golden, service_config

CFG = service_config("expoportal")["reference"]
GOLDEN = load_golden("expoportal", "sparql_ontologies.json")

ACRONYMS = """PREFIX omv: <http://omv.ontoware.org/2005/05/ontology#>
SELECT ?a WHERE { ?o a <http://data.bioontology.org/metadata/Ontology> ; omv:acronym ?a }
ORDER BY ?a"""

# Only the types that describe ontologies and their submissions. The store holds other
# OntoPortal types too; they are not part of what a user comes for and are not pinned.
METADATA_COUNTS = """PREFIX meta: <http://data.bioontology.org/metadata/>
SELECT ?t (COUNT(*) AS ?n) WHERE {
  VALUES ?t { meta:Ontology meta:OntologySubmission meta:Metrics meta:MappingCount
              meta:SubmissionStatus meta:OntologyFormat meta:OntologyType }
  ?s a ?t
} GROUP BY ?t ORDER BY DESC(?n)"""

AOPO_CLASSES = """SELECT (COUNT(*) AS ?n) WHERE {
  GRAPH <%s> { ?s a <http://www.w3.org/2002/07/owl#Class> }
}"""


def ask(http, query: str) -> list[dict]:
    """One SPARQL query over the public endpoint. POST is how this endpoint takes a query."""
    resp = http.post(CFG["sparql"], data={"query": query},
                     headers={"Accept": "application/sparql-results+json"})
    assert resp.status_code == 200, f"the SPARQL endpoint returned {resp.status_code}"
    return resp.json()["results"]["bindings"]


@pytest.fixture(scope="module")
def acronyms(http) -> set[str]:
    return {b["a"]["value"] for b in ask(http, ACRONYMS)}


def test_the_portal_still_holds_the_ontologies_a_user_comes_for(acronyms):
    """The ontologies the portal is for, named explicitly rather than counted.

    AOPO, CHEBI, CHEMINF, ECTO and the rest are what makes this instance an exposure-science
    portal rather than an empty OntoPortal; if one is unloaded, a term lookup against it stops
    resolving while the service looks healthy.
    """
    missing = sorted(set(GOLDEN["must_contain"]) - acronyms)
    assert not missing, f"the portal no longer holds {missing}"


def test_no_recorded_ontology_has_been_unloaded(acronyms):
    """Every acronym recorded at the baseline run is still served.

    One-directional: loading another ontology is ordinary operation and belongs in a re-recording,
    one disappearing breaks whatever was querying it.
    """
    gone = sorted(set(GOLDEN["acronyms"]) - acronyms)
    assert not gone, f"ontologies no longer served: {gone}"


def test_the_ontology_count_is_within_tolerance_of_the_recording(acronyms):
    recorded = GOLDEN["ontology_count"]
    allowed = GOLDEN["tolerance"]["ontology_count_abs"]
    assert abs(len(acronyms) - recorded) <= allowed, (
        f"the portal serves {len(acronyms)} ontologies, recorded {recorded} "
        f"(tolerance {allowed}); re-record if this is deliberate"
    )


def test_the_aop_ontology_submission_still_carries_its_classes(http):
    """The one assertion that reaches ontology content rather than portal metadata.

    The number of OWL classes in the AOPO submission graph recorded at the baseline run. It is the
    ontology this project cares about most, and a submission that parsed badly or loaded
    partially shows up here as a class count that has dropped.
    """
    graph = GOLDEN["release"]["aopo_submission_graph"]
    assert graph, "no AOPO submission graph was recorded"
    rows = ask(http, AOPO_CLASSES % graph)
    now = int(rows[0]["n"]["value"])
    recorded = GOLDEN["aopo_class_count"]
    allowed = GOLDEN["tolerance"]["aopo_classes_abs"]
    assert abs(now - recorded) <= allowed, (
        f"{graph} carries {now} OWL classes, recorded {recorded} (tolerance {allowed})"
    )


def test_the_metadata_graph_is_the_size_it_was_recorded_at(http):
    """The portal's own metadata, which stands in for a release number.

    An OntoPortal instance publishes no version, so what is pinned is the shape of its metadata:
    how many ontologies, submissions, metrics and mapping records it holds. A wide tolerance,
    because a new submission moves several of these at once; the point is to notice a reload that
    halved the store, not to forbid growth.
    """
    recorded = GOLDEN["release"]["metadata_entity_counts"]
    now = {b["t"]["value"].rsplit("/", 1)[-1]: int(b["n"]["value"])
           for b in ask(http, METADATA_COUNTS)}
    tolerance = GOLDEN["tolerance"]["entity_counts_rel"]
    off = {}
    for kind, count in recorded.items():
        if kind not in now:
            off[kind] = f"gone (was {count})"
        elif abs(now[kind] - count) > max(1, count * tolerance):
            off[kind] = f"{now[kind]} against {count}"
    assert not off, (
        f"the metadata graph moved beyond {tolerance:.0%} of the recording: {off}; re-record if "
        "the portal was reloaded on purpose"
    )


def test_the_rest_api_is_still_the_part_that_needs_a_key(http):
    """Why the tests above read SPARQL and not the portal's own API.

    The root answers without credentials and returns the JSON-LD context; every route carrying
    data answers 401. Recorded so the deliverable can say that ExpoPortal's documented REST API is
    not usable anonymously, rather than leaving it to look untested. No credential is sent.
    """
    recorded = GOLDEN["rest_api"]
    root = http.get(CFG["rest_api"])
    assert root.status_code == recorded["root_status"], (
        f"the REST root returned {root.status_code}, recorded {recorded['root_status']}"
    )
    context = root.json().get("@context") or {}
    missing = [k for k in recorded["root_context_keys"] if k not in context]
    assert not missing, f"the REST root's JSON-LD context lost {missing}"

    data = http.get(CFG["rest_api"].rstrip("/") + "/ontologies")
    if data.status_code == recorded["ontologies_status_without_key"]:
        pytest.xfail(
            f"the portal's REST API answers {data.status_code} without an account key, so the "
            "ontology list and the term search cannot be tested from outside; the SPARQL endpoint "
            "is the surface these tests read"
        )
    assert data.status_code == 200, (
        f"the REST API now returns {data.status_code}, neither the recorded "
        f"{recorded['ontologies_status_without_key']} nor an open 200"
    )


def test_the_web_interface_is_served(http):
    """The page a person lands on. Asserted on its content, not on the status alone.

    The ontology list on it is built in the browser, so this is as far as an HTTP client gets.
    """
    resp = http.get(CFG["page"])
    assert resp.status_code == 200, f"{CFG['page']} returned {resp.status_code}"
    text = resp.text
    assert "ExpoPortal" in text, "the landing page no longer names the portal"
    assert "ontolog" in text.lower(), "the landing page says nothing about ontologies"
