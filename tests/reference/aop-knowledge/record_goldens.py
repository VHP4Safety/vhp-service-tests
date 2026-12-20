"""Re-record the reference outputs of the AOP knowledge stack.

Not a test module: pytest does not collect it. Run it by hand when a data release moves and the
reference tests report counts outside tolerance, then review the diff before committing:

    .venv/bin/python tests/reference/aop-knowledge/record_goldens.py

Every golden file it writes carries the release it was taken from, so a later failure says whether
the data moved or the service broke.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from vhptests import client, golden_path, service_config  # noqa: E402

# The date stamped into every file this run writes. Overridable so that a re-recording of one
# service can be dated to the day it happened rather than to the rest of the baseline.
TODAY = os.environ.get("VHP_RECORD_DATE") or dt.date.today().isoformat()

RECORDERS = {}


def recorder(service_id: str):
    def register(func):
        RECORDERS[service_id] = func
        return func

    return register


def sparql(http, endpoint: str, query: str) -> list[dict]:
    resp = http.get(
        endpoint,
        params={"query": query},
        headers={"Accept": "application/sparql-results+json"},
    )
    resp.raise_for_status()
    return [{k: v["value"] for k, v in row.items()} for row in resp.json()["results"]["bindings"]]


def write(service_id: str, name: str, payload: dict) -> None:
    path = golden_path(service_id, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print(f"wrote {path}")


# --- AOP-Wiki RDF: SPARQL endpoint behind the Snorql UI -----------------------------------------

AOPWIKI_RELEASE = """
PREFIX pav: <http://purl.org/pav/>
SELECT ?version ?created_on WHERE {
  GRAPH <%(void_graph)s> {
    <%(void_dataset)s> pav:version ?version ; pav:createdOn ?created_on .
  }
}
"""

AOPWIKI_GRAPHS = "SELECT DISTINCT ?g WHERE { GRAPH ?g { ?s ?p ?o } } ORDER BY ?g"

AOPWIKI_COUNTS = """
PREFIX aopo: <http://aopkb.org/aop_ontology#>
SELECT (COUNT(DISTINCT ?aop) AS ?aops) (COUNT(DISTINCT ?ke) AS ?key_events)
       (COUNT(DISTINCT ?ker) AS ?kers)
WHERE {
  { ?aop a aopo:AdverseOutcomePathway } UNION { ?ke a aopo:KeyEvent }
  UNION { ?ker a aopo:KeyEventRelationship }
}
"""

AOP_MEMBERSHIP = """
PREFIX aopo: <http://aopkb.org/aop_ontology#>
PREFIX dc: <http://purl.org/dc/elements/1.1/>
SELECT ?ke ?label WHERE {
  <https://identifiers.org/aop/%(aop)s> aopo:has_key_event ?ke .
  OPTIONAL { ?ke dc:title ?label }
} ORDER BY ?ke
"""

AOP_ANCHORS = """
PREFIX aopo: <http://aopkb.org/aop_ontology#>
PREFIX dc: <http://purl.org/dc/elements/1.1/>
SELECT ?title ?mie ?ao WHERE {
  <https://identifiers.org/aop/%(aop)s> dc:title ?title ;
    aopo:has_molecular_initiating_event ?mie ; aopo:has_adverse_outcome ?ao .
}
"""

AOP_KERS = """
PREFIX aopo: <http://aopkb.org/aop_ontology#>
SELECT ?ker ?upstream ?downstream WHERE {
  <https://identifiers.org/aop/%(aop)s> aopo:has_key_event_relationship ?ker .
  ?ker aopo:has_upstream_key_event ?upstream ; aopo:has_downstream_key_event ?downstream .
} ORDER BY ?ker
"""

AOPWIKI_EXAMPLES = """
PREFIX sh: <http://www.w3.org/ns/shacl#>
SELECT (COUNT(DISTINCT ?example) AS ?examples) WHERE {
  GRAPH <%(examples_graph)s> { ?example sh:select ?query }
}
"""

LOCAL = re.compile(r"[^/]+$")
TITLE = re.compile(r"<title>(.*?)</title>", re.S)


def local(iri: str) -> int:
    return int(LOCAL.search(iri).group(0))


def record_snorql_ui(http) -> None:
    """The browser half of the same catalogue record: the Snorql explorer and the assets it needs.

    Recorded separately from the endpoint's own goldens because the page and its example-query
    graph can break while SPARQL keeps answering, and because the page carries no release of its
    own: the release stamped here is the one the endpoint behind it was serving.
    """
    config = service_config("aopwiki")
    release = sparql(http, config["sparql"], AOPWIKI_RELEASE % config)[0]
    page = http.get(config["ui"])
    page.raise_for_status()
    assets = {}
    for asset in config["ui_assets"]:
        resp = http.get(f"{config['ui'].rstrip('/')}/{asset}")
        resp.raise_for_status()
        assets[asset] = {
            "content_type": resp.headers.get("Content-Type", "").split(";")[0].strip(),
            "bytes": len(resp.content),
        }
    examples = int(
        sparql(http, config["sparql"], AOPWIKI_EXAMPLES % config)[0]["examples"]
    )

    write(
        "aopwiki",
        "snorql_ui.json",
        {
            "ui": config["ui"],
            "recorded": TODAY,
            "release": release,
            "title": TITLE.search(page.text).group(1).strip(),
            "bytes": len(page.content),
            "assets": assets,
            "examples_graph": config["examples_graph"],
            "example_queries": examples,
            "tolerance": {"relative": config["count_tolerance"]},
        },
    )


@recorder("aopwiki")
def record_aopwiki(http) -> None:
    config = service_config("aopwiki")
    endpoint = config["sparql"]
    aop = config["reference_aop"]
    release = sparql(http, endpoint, AOPWIKI_RELEASE % config)[0]
    graphs = [row["g"] for row in sparql(http, endpoint, AOPWIKI_GRAPHS)]
    counts = {k: int(v) for k, v in sparql(http, endpoint, AOPWIKI_COUNTS)[0].items()}

    write(
        "aopwiki",
        "endpoint_shape.json",
        {
            "endpoint": endpoint,
            "recorded": TODAY,
            "release": release,
            "named_graphs": graphs,
            "counts": counts,
            "tolerance": {"relative": config["count_tolerance"]},
        },
    )

    anchors = sparql(http, endpoint, AOP_ANCHORS % {"aop": aop})[0]
    kes = {
        local(row["ke"]): row.get("label", "").strip()
        for row in sparql(http, endpoint, AOP_MEMBERSHIP % {"aop": aop})
    }
    kers = {
        local(row["ker"]): [local(row["upstream"]), local(row["downstream"])]
        for row in sparql(http, endpoint, AOP_KERS % {"aop": aop})
    }
    record_snorql_ui(http)

    write(
        "aopwiki",
        f"aop_{aop}_structure.json",
        {
            "endpoint": endpoint,
            "recorded": TODAY,
            "release": release,
            "aop": aop,
            "title": anchors["title"],
            "molecular_initiating_event": local(anchors["mie"]),
            "adverse_outcome": local(anchors["ao"]),
            "key_events": {str(k): v for k, v in sorted(kes.items())},
            "key_event_relationships": {str(k): v for k, v in sorted(kers.items())},
        },
    )


# --- AOP-Wiki API --------------------------------------------------------------------------------


@recorder("aopwikiapi")
def record_aopwikiapi(http) -> None:
    config = service_config("aopwikiapi")
    base = config["api_base"]
    aop = config["reference_aop"]

    dataset = http.get(f"{base}/v1/dataset")
    dataset.raise_for_status()
    body = dataset.json()["data"]
    write(
        "aopwikiapi",
        "dataset.json",
        {
            "endpoint": f"{base}/v1/dataset",
            "recorded": TODAY,
            "release": {
                "version": body["version"],
                "created_on": body["created_on"],
                "header": dataset.headers["X-Dataset-Version"],
            },
            "counts": body["counts"],
            "license": body["license"],
            "sparql_endpoint": body["sparql_endpoint"],
            "tolerance": {"relative": config["count_tolerance"]},
        },
    )

    kes = http.get(f"{base}/v1/aops/{aop}/key-events")
    kes.raise_for_status()
    kers = http.get(f"{base}/v1/aops/{aop}/kers")
    kers.raise_for_status()
    write(
        "aopwikiapi",
        f"aop_{aop}_key_events.json",
        {
            "endpoint": f"{base}/v1/aops/{aop}",
            "recorded": TODAY,
            "release": kes.json()["meta"]["dataset_version"],
            "aop": aop,
            "key_events": [
                {"id": ke["id"], "title": ke["title"].strip(), "level": ke["level"], "role": ke["role"]}
                for ke in sorted(kes.json()["data"], key=lambda ke: ke["id"])
            ],
            "key_event_relationships": [
                {"id": ker["id"], "upstream": ker["upstream"]["id"], "downstream": ker["downstream"]["id"]}
                for ker in sorted(kers.json()["data"], key=lambda ker: ker["id"])
            ],
        },
    )


# --- AOP-Wiki RDF dashboard ------------------------------------------------------------------------


def parse_export(text: str) -> tuple[dict, list[dict]]:
    header, rows, columns = {}, [], None
    for line in text.splitlines():
        if line.startswith("#"):
            if ":" in line:
                key, _, value = line[1:].partition(":")
                header[key.strip().lower().replace(" ", "_")] = value.strip()
            continue
        if not line.strip():
            continue
        fields = [f.strip() for f in line.split(",")]
        if columns is None:
            columns = fields
            continue
        rows.append(dict(zip(columns, fields)))
    return header, rows


@recorder("aopwiki_rdf_dashboard")
def record_dashboard(http) -> None:
    config = service_config("aopwiki_rdf_dashboard")
    base = config["api_base"]
    plot = config["reference_plot"]

    versions = http.get(f"{base}/api/versions")
    versions.raise_for_status()
    series = versions.json()
    latest = series["versions"][0]

    export = http.get(f"{base}/download/{plot}")
    export.raise_for_status()
    header, rows = parse_export(export.text)
    pinned = {row["Entity"]: int(row["Count"]) for row in rows if row["version"] == latest["version"]}

    write(
        "aopwiki_rdf_dashboard",
        f"{plot}.json",
        {
            "endpoint": f"{base}/download/{plot}",
            "recorded": TODAY,
            "release": {
                "snapshot": latest["version"],
                "graph_uri": latest["graph_uri"],
                "snapshots_available": series["count"],
                "data_source": header.get("data_source"),
            },
            "plot": plot,
            "rows": int(header["rows"]),
            "counts_at_snapshot": pinned,
            "earliest_snapshot": rows[0]["version"],
        },
    )


# --- WikiPathways AOP portal -------------------------------------------------------------------


WP_RELEASE = """
PREFIX void: <http://rdfs.org/ns/void#>
PREFIX pav: <http://purl.org/pav/>
PREFIX dcterms: <http://purl.org/dc/terms/>
SELECT ?dataset ?title ?created WHERE {
  GRAPH <%(void_graph)s> {
    ?dataset a void:Dataset ; pav:createdOn ?created .
    OPTIONAL { ?dataset dcterms:title ?title }
  }
}
"""

WP_COLLECTION = """
PREFIX wp: <http://vocabularies.wikipathways.org/wp#>
SELECT (COUNT(DISTINCT ?pathway) AS ?pathways) WHERE {
  ?pathway a wp:Pathway ; wp:ontologyTag wp:Curation:AOP .
}
"""

WP_PATHWAY = """
PREFIX wp: <http://vocabularies.wikipathways.org/wp#>
PREFIX dc: <http://purl.org/dc/elements/1.1/>
PREFIX dcterms: <http://purl.org/dc/terms/>
SELECT ?pathway ?title ?organism (COUNT(DISTINCT ?node) AS ?data_nodes)
       (COUNT(DISTINCT ?interaction) AS ?interactions)
WHERE {
  ?pathway a wp:Pathway ; dc:title ?title ; wp:organismName ?organism ;
           wp:ontologyTag wp:Curation:AOP .
  FILTER(STRSTARTS(STR(?pathway), "https://identifiers.org/wikipathways/%(wp)s"))
  OPTIONAL { ?node dcterms:isPartOf ?pathway ; a wp:DataNode }
  OPTIONAL { ?interaction dcterms:isPartOf ?pathway ; a wp:Interaction }
} GROUP BY ?pathway ?title ?organism
"""


@recorder("wikipathways_aop")
def record_wikipathways(http) -> None:
    config = service_config("wikipathways_aop")
    endpoint = config["sparql"]
    release = sparql(http, endpoint, WP_RELEASE % config)[0]
    collection = int(sparql(http, endpoint, WP_COLLECTION)[0]["pathways"])

    pathways = {}
    for wp in [config["reference_pathway"], config["kidney_pathway"]]:
        row = sparql(http, endpoint, WP_PATHWAY % {"wp": wp})[0]
        revision = row["pathway"].rsplit("_", 1)[-1]
        pathways[wp] = {
            "iri": row["pathway"],
            "revision": revision,
            "title": row["title"],
            "organism": row["organism"],
            "data_nodes": int(row["data_nodes"]),
            "interactions": int(row["interactions"]),
        }

    stub = http.get(config["portal"])
    write(
        "wikipathways_aop",
        "aop_collection.json",
        {
            "endpoint": endpoint,
            "recorded": TODAY,
            "release": release,
            "portal": {
                "url": config["portal"],
                "status_code": stub.status_code,
                "redirects_to": config["community_page"],
                "bytes": len(stub.content),
            },
            "collection_tag": "http://vocabularies.wikipathways.org/wp#Curation:AOP",
            "pathways_in_collection": collection,
            "pathways": pathways,
            "tolerance": {"relative": config["count_tolerance"]},
        },
    )


# --- VHP4Safety glossary --------------------------------------------------------------------------

SUBJECT = re.compile(r"^<https://vhp4safety\.github\.io/glossary#(?P<id>[^>]+)>\s*$")
LABEL = re.compile(r'rdfs:label\s+"(?P<label>(?:[^"\\]|\\.)*)"')
ABBREV = re.compile(r'ncit:C42610\s+"(?P<abbrev>(?:[^"\\]|\\.)*)"')


def glossary_blocks(text: str):
    """Yield (identifier, block text) for every glossary subject in the Turtle serialisation.

    Line based rather than one regex over the whole file: the predicate lines are indented and
    the blocks are separated by blank lines, so a block ends at the first line that is blank or
    starts in column zero.
    """
    lines = text.splitlines()
    index = 0
    while index < len(lines):
        match = SUBJECT.match(lines[index])
        index += 1
        if not match:
            continue
        body = []
        while index < len(lines) and lines[index].strip() and lines[index][:1].isspace():
            body.append(lines[index])
            index += 1
        yield match.group("id"), "\n".join(body)


def parse_glossary(text: str) -> dict[str, dict]:
    terms = {}
    for identifier, body in glossary_blocks(text):
        if "owl:Class" not in body:
            continue
        label = LABEL.search(body)
        abbrev = ABBREV.search(body)
        terms[identifier] = {
            "label": label.group("label") if label else None,
            "abbreviation": abbrev.group("abbrev") if abbrev else None,
        }
    return terms


@recorder("vhp_glossary")
def record_glossary(http) -> None:
    config = service_config("vhp_glossary")
    resp = http.get(config["ontology"])
    resp.raise_for_status()
    terms = parse_glossary(resp.text)
    pinned = {term: terms[term] for term in config["reference_terms"]}

    write(
        "vhp_glossary",
        "ontology.json",
        {
            "endpoint": config["ontology"],
            "recorded": TODAY,
            "release": {
                "last_modified": resp.headers.get("Last-Modified"),
                "etag": resp.headers.get("ETag"),
                "content_type": resp.headers.get("Content-Type"),
                "serialisation": "text/turtle",
            },
            "classes": len(terms),
            "vhp_identifiers": sum(1 for term in terms if term.startswith("VHP")),
            "terms": pinned,
            "tolerance": {"relative": config["count_tolerance"]},
        },
    )


def main() -> None:
    """Re-record every service, or only those named on the command line."""
    wanted = sys.argv[1:] or list(RECORDERS)
    unknown = [name for name in wanted if name not in RECORDERS]
    if unknown:
        raise SystemExit(f"unknown service(s): {', '.join(unknown)}; known: {', '.join(RECORDERS)}")
    with client() as http:
        for name in wanted:
            RECORDERS[name](http)


if __name__ == "__main__":
    main()
