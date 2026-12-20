"""Record the reference outputs of the `metadata` group.

Run by hand from the repository root, never from the test session:

    .venv/bin/python tests/reference/metadata/record_goldens.py

It rewrites the golden files under `reference/` that the tests in this directory compare
against. Re-recording is deliberate: the diff of a golden file is the record of what changed in
the catalogue, on a case-study page, in a public repository or on a served page.

For the consistency group it records only the gaps known today, which the tests use as their
ratchet; the gaps themselves are recomputed live by the tests on every run, through the same
functions (`consistency_live.py`). Repository files are asked of raw.githubusercontent, which the
GitHub API's sixty-an-hour limit does not cover; the API is a fallback for a repository in which
no usual file name answered, and is sent GITHUB_TOKEN when the environment has one.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import consistency_live as live  # noqa: E402
from vhptests import client, service_config  # noqa: E402

TODAY = dt.date.today().isoformat()
CFG = service_config("consistency")
github_headers = live.github_headers


# ------------------------------------------------------------------- catalogue vs case pages

def record_crosswalk(http) -> dict:
    """The gaps between the catalogue and the case pages known today, for the ratchet tests.

    The tests recompute every gap live; this golden keeps only which gaps were already known, so
    that a test can tell a known gap from a new one and from one that has closed. Placeholders
    are not recorded: their test fails on any, because there is nothing to weigh up about them.
    """
    x = live.crosswalk(http)
    return {
        "_comment": [
            f"The gaps between the catalogue and the platform's three case pages known on {TODAY}. "
            "The tests recompute every gap at run time from the catalogue clone in catalogue/ and "
            "the case-study configuration files in VHP4Safety/ui-casestudy-config; this file "
            "supplies only the list of gaps already known, the ratchet, never the gap itself.",
            "`orphans`: a tool node on a case page with no catalogue record of any kind, keyed "
            "`case/label`. `named_without_id`: a node whose label is the name of a catalogued "
            "service but which does not carry its id, keyed `case/label`, valued with the id. "
            "`not_on_a_case_page`: a catalogue record that no case page names, with the cases its "
            "regulatory-question flags claim. `flag_mismatch`: a record named on a case page "
            "whose flags disagree with the pages that name it.",
            "`named_by_case` and `case_tool_node_counts` are what the pages offered at recording, "
            "for the tests that guard against a tool dropping off a page. `not_gaps` lists the "
            "nodes that carry the id of an assay or method record: catalogued, so not orphans.",
            "Template placeholder nodes are not recorded: their test fails on any.",
        ],
        "recorded": TODAY,
        "release": {
            "catalogue_commit": x["catalogue_commit"],
            "case_config_source": CFG["case_config_base"],
            "case_studies": list(CFG["case_studies"]),
        },
        "catalogue_record_count": len(x["record_ids"]),
        "method_record_count": x["method_record_count"],
        "case_tool_node_counts": x["case_tool_node_counts"],
        "named_by_case": x["named_by_case"],
        "known_gaps": {
            "orphans": {live.item_key(o): {"declared_id": o["declared_id"]}
                        for o in x["orphans"]},
            "named_without_id": {live.item_key(o): o["catalogue_id"]
                                 for o in x["named_without_id"]},
            "not_on_a_case_page": x["not_on_a_case_page"],
            "flag_mismatch": x["flag_mismatch"],
        },
        "not_gaps": {"resolved_as_method": {live.item_key(o): o["id"]
                                            for o in x["resolved_as_method"]}},
    }


# ----------------------------------------------------------------- documentation criteria

def record_criteria(http) -> dict:
    """The documentation gaps known today, per criterion and service, for the ratchet tests.

    Refuses to record when a live source could not be asked: a gap recorded because a probe
    timed out would be a known gap that is not one.
    """
    rows = live.documentation_rows(http)
    results = {name: {sid: live.criterion(row, name) for sid, row in rows.items()}
               for name in live.CRITERIA}
    unchecked = {f"{name}/{sid}": why for name, outcome in results.items()
                 for sid, (met, why) in outcome.items() if met is None}
    if unchecked:
        raise RuntimeError(f"not recorded, live sources did not answer: {unchecked}")
    rate_limited = sorted({row["repo"] for row in rows.values() if row["files"]
                           and row["files"]["api_listing_status"] in (403, 429)})
    if rate_limited:
        print("  the GitHub API refused the fallback listing (rate limit) for "
              f"{', '.join(rate_limited)}; their missing files rest on the raw probes alone")
    records = live.catalogue_records()

    def plain(why: str) -> str:
        # The note about the API fallback describes this run, not the gap.
        return re.sub(r" \((GitHub API|confirmed by).*\)$", "", why)

    return {
        "_comment": [
            f"The documentation gaps known on {TODAY}, per criterion, for the services that "
            "services.generated.json marks developed_by_vhp. The tests recompute every criterion "
            "at run time, from the catalogue clone, raw.githubusercontent, the DOI handle API, the "
            "tutorial pages and TeSS; this file supplies only which gaps were already known, the "
            "ratchet, never the gap itself. The reason beside each is for the reader.",
            "Criteria from the consortium requirement checklist and the Hackathon-7 completeness "
            "audit. The third-party tools the project hosts are not in the population: their "
            "licence, citation file, DOI and documentation are the upstream's business.",
            "`baseline` is the number of services meeting each criterion at recording, the floor "
            "for test_documentation_criteria_do_not_regress. `catalogue_pointers` is the "
            "repository and DOI each record named at recording, so a changed pointer is visible.",
        ],
        "recorded": TODAY,
        "release": {
            "catalogue_commit": live.catalogue_commit(),
            "population": "developed_by_vhp in services.generated.json",
        },
        "population": sorted(rows),
        "criteria": live.CRITERIA,
        "baseline": {name: sum(1 for met, _ in outcome.values() if met)
                     for name, outcome in results.items()},
        "known_gaps": {name: {sid: plain(why) for sid, (met, why) in sorted(outcome.items())
                              if met is False}
                       for name, outcome in results.items()},
        "catalogue_pointers": {sid: {"repo": live.repo_of(records.get(sid) or {}),
                                     "doi": live.doi_of(records.get(sid) or {})}
                               for sid in sorted(rows)},
    }


# --------------------------------------------------------------------------- served pages

def record_llemy(http) -> dict:
    cfg = service_config("llemy")["reference"]
    page = http.get(cfg["page"])
    health = http.get(cfg["health"])
    host = http.get(cfg["page"].rstrip("/") + "/_stcore/host-config")
    return {
        "_comment": [
            f"GET the served page, /_stcore/health and /_stcore/host-config of Llemy, {TODAY}.",
            "Llemy is a Streamlit app. The HTML it serves is Streamlit's own shell: the title is the "
            "framework default and the body is an empty root div, so there is nothing of the tool in "
            "it. Everything the tool does happens over a websocket session the suite does not drive. "
            "What can be checked from outside is that the app server is up and answering its health "
            "endpoint, and that it is still the Streamlit runtime being served.",
            "This is recorded as a gap, not as a pass: no question put to Llemy can be asked over "
            "HTTP, so no reference answer can be pinned.",
        ],
        "recorded": TODAY,
        "release": {"runtime": "streamlit", "note": "the app declares no version of its own"},
        "page_status": page.status_code,
        "page_title": (re.search(r"<title>(.*?)</title>", page.text, re.S) or [None, None])[1],
        "page_markers": ["<div id=\"root\"></div>", "static/js/index"],
        "health_status": health.status_code,
        "health_body": health.text.strip(),
        "host_config_status": host.status_code,
        "host_config_keys": sorted(host.json().keys()) if host.status_code == 200 else [],
        "gap": {
            "what": "a recorded answer to a fixed question put to the assistant",
            "why_not_tested": "the app has no HTTP request/response surface; the session is a websocket",
            "status": "documented gap, not automated",
        },
    }


def record_toxtemp(http) -> dict:
    cfg = service_config("toxtemp_assistant")["reference"]
    page = http.get(cfg["page"])
    text = page.text
    return {
        "_comment": [
            f"GET the landing page of ToxTempAssistant, {TODAY}.",
            "The service is a Django application behind a login, so the landing page is the login "
            "page. It is server-rendered and carries what the tool is for, which is the part a test "
            "outside the login can assert. Nothing of a drafted ToxTemp can be reached without an "
            "account.",
            "The markers are asserted as substrings of the served HTML; they are the title, the "
            "strapline, the two sign-in affordances and the funding line.",
        ],
        "recorded": TODAY,
        "release": {"note": "the landing page carries no version string"},
        "page_status": page.status_code,
        "page_title": (re.search(r"<title>(.*?)</title>", text, re.S) or [None, None])[1],
        "page_markers": [
            "ToxTemp",
            "Draft ToxTemp test method descriptions from your documents",
            "About ToxTempAssistant",
            "Email or ORCID iD",
            "Supported by",
        ],
        "login_required": "id_password" in text and "id_username" in text,
        "gap": {
            "what": "a ToxTemp drafted from a fixed document, compared with a recorded draft",
            "why_not_tested": "every working route needs an account; there is no anonymous route, and "
                              "the drafting step is a language model whose output is not reproducible",
            "status": "documented gap, not automated",
        },
    }


def record_pathvisio(http) -> dict:
    cfg = service_config("pathvisio")["reference"]
    pages = {}
    for name, url in (("home", cfg["page"]), ("tutorials", cfg["tutorials"])):
        resp = http.get(url)
        pages[name] = {
            "url": url,
            "status": resp.status_code,
            "title": (re.search(r"<title>(.*?)</title>", resp.text, re.S) or [None, None])[1],
            "links": sorted({m for m in re.findall(r'href="([^"]+)"', resp.text)
                             if m.startswith("http") or m.startswith("/")}),
        }
    tutorial_pages = []
    for href in pages["tutorials"]["links"]:
        if href.startswith("/pathvisio.github.io/tutorials/"):
            resp = http.get("https://pathvisio.org" + href)
            tutorial_pages.append({
                "href": href,
                "status": resp.status_code,
                "title": (re.search(r"<title>(.*?)</title>", resp.text, re.S)
                          or [None, None])[1],
            })
    return {
        "_comment": [
            f"GET pathvisio.org and pathvisio.org/tutorials, {TODAY}.",
            "PathVisio is desktop software; the catalogue URL is its project website, which is a "
            "static GitHub Pages site. There is no machine API to probe, so what is pinned is that "
            "the site is served and still carries the pages the catalogue and the completeness "
            "criteria depend on: downloads, documentation, tutorials, a citation page and an FAQ.",
            "The tutorial links are written relative to the site root with the GitHub Pages path "
            "left in (`/pathvisio.github.io/tutorials/...`). They do resolve on the pathvisio.org "
            "domain and serve the tutorial itself, which is what `tutorial_pages` records: the "
            "href, the status and the page title each one serves. An earlier draft of this "
            "recording called them broken; they are not.",
        ],
        "recorded": TODAY,
        "release": {"note": "a static site; it carries no release identifier"},
        "pages": pages,
        "required_links": [
            "https://pathvisio.github.io/downloads",
            "https://pathvisio.github.io/documentation",
            "https://pathvisio.github.io/tutorials",
            "https://pathvisio.github.io/cite",
            "https://pathvisio.github.io/faq",
            "https://github.com/PathVisio",
        ],
        "tutorial_headings": [
            "Introduction to pathway modeling",
            "Getting started with PathVisio",
            "Basic tutorials",
            "Advanced tutorials",
        ],
        "tutorial_pages": tutorial_pages,
    }


def record_oqt(http) -> dict:
    cfg = service_config("oqt_assistant")["reference"]
    resp = http.get(cfg["readme"])
    text = resp.text
    repo = "VHP4Safety/O-QT-OECD-QSAR-Toolbox-AI-assistant"
    listing = http.get(f"{CFG['github_api']}{repo}/contents/", headers=github_headers())
    names = sorted(item["name"] for item in listing.json()) if listing.status_code == 200 else []
    return {
        "_comment": [
            f"GET the README of {repo} and the root listing of the repository, {TODAY}.",
            "The catalogue record of the O-QT assistant points at a source repository, not at a "
            "deployed instance: there is nothing running to probe. What can be checked is that the "
            "repository is public and still documents the tool, which is also what the documentation "
            "criteria ask of it.",
            "Recorded as no-api on purpose: this is not a service that is down, it is a service that "
            "is not deployed.",
        ],
        "recorded": TODAY,
        "release": {"repository": repo, "branch": "main"},
        "readme_status": resp.status_code,
        "readme_markers": sorted({m for m in ["QSAR Toolbox", "VHP4Safety", "Installation", "Usage"]
                                  if m.lower() in text.lower()}),
        "readme_headings": re.findall(r"^#{1,3} (.+)$", text, re.M)[:12],
        "root_files": names,
    }


def record_robot(http) -> dict:
    cfg = service_config("robot")["reference"]
    doc = http.get(cfg["openapi"]).json()
    operations = sorted(
        f"{method.upper()} {path}"
        for path, item in doc.get("paths", {}).items()
        for method in item
        if method.lower() in {"get", "post", "put", "patch", "delete"}
    )
    auth = http.get(cfg["auth_config"]).json()
    guarded = http.get(cfg["guarded_endpoint"])
    ui = http.get(cfg["ui"])
    existing = json.loads((ROOT / "reference" / "robot" / "api_surface.json").read_text())
    path = urlparse(cfg["guarded_endpoint"]).path
    declared = live.declares_login(doc, path)
    known_gaps = {}
    if guarded.status_code == 401 and not declared:
        known_gaps["openapi_document_incomplete"] = {
            "recorded": TODAY,
            "what": f"the OpenAPI document does not fully describe GET {path}",
        }
    return existing | {
        "known_gaps": known_gaps,
        "recorded": TODAY,
        "release": {
            "openapi": doc.get("openapi"),
            "api_title": doc.get("info", {}).get("title"),
            "api_version": doc.get("info", {}).get("version"),
        },
        "operation_count": len(operations),
        "operations": operations,
        "auth_config": {k: auth.get(k) for k in existing["auth_config"]},
        "guarded_endpoint_status": guarded.status_code,
        "guarded_endpoint_detail": (guarded.json() or {}).get("detail")
        if guarded.headers.get("content-type", "").startswith("application/json") else None,
        "ui_page_status": ui.status_code,
    }


# ------------------------------------------------------------------------ ExpoPortal

SPARQL_ACRONYMS = """PREFIX omv: <http://omv.ontoware.org/2005/05/ontology#>
SELECT ?a WHERE { ?o a <http://data.bioontology.org/metadata/Ontology> ; omv:acronym ?a }
ORDER BY ?a"""

SPARQL_METADATA_COUNTS = """PREFIX meta: <http://data.bioontology.org/metadata/>
SELECT ?t (COUNT(*) AS ?n) WHERE {
  VALUES ?t { meta:Ontology meta:OntologySubmission meta:Metrics meta:MappingCount
              meta:SubmissionStatus meta:OntologyFormat meta:OntologyType }
  ?s a ?t
} GROUP BY ?t ORDER BY DESC(?n)"""

SPARQL_AOPO_CLASSES = """SELECT ?g (COUNT(*) AS ?n) WHERE {
  GRAPH ?g { ?s a <http://www.w3.org/2002/07/owl#Class> }
  FILTER(CONTAINS(STR(?g), "/AOPO/"))
} GROUP BY ?g ORDER BY ?g"""


def _submission_number(binding: dict) -> int:
    tail = binding["g"]["value"].rstrip("/").rsplit("/", 1)[-1]
    return int(tail) if tail.isdigit() else -1


def ask(http, endpoint: str, query: str) -> list[dict]:
    resp = http.post(endpoint, data={"query": query},
                     headers={"Accept": "application/sparql-results+json"})
    resp.raise_for_status()
    return resp.json()["results"]["bindings"]


def record_expoportal(http) -> dict:
    cfg = service_config("expoportal")["reference"]
    endpoint = cfg["sparql"]
    acronyms = sorted(b["a"]["value"] for b in ask(http, endpoint, SPARQL_ACRONYMS))
    counts = {b["t"]["value"].rsplit("/", 1)[-1]: int(b["n"]["value"])
              for b in ask(http, endpoint, SPARQL_METADATA_COUNTS)}
    # Newest submission first, by its number: sorting the graph names as text would put
    # .../submissions/10 before .../submissions/2.
    aopo = sorted(ask(http, endpoint, SPARQL_AOPO_CLASSES),
                  key=_submission_number, reverse=True)
    rest_root = http.get(cfg["rest_api"])
    rest_data = http.get(cfg["rest_api"].rstrip("/") + "/ontologies")
    existing = json.loads((ROOT / "reference" / "expoportal" / "sparql_ontologies.json").read_text())
    return {
        "_comment": [
            f"SPARQL over {endpoint}, recorded {TODAY}.",
            "ExpoPortal is an OntoPortal instance. Its REST API wants an account key, and the web "
            "interface builds its ontology list in the browser, so the triple store behind it is the "
            "only surface a test can read; it answers SPARQL without a key.",
            "The acronym set is the content pin and the per-type entity counts are the release pin: "
            "an OntoPortal instance carries no version number of its own, so the size of its "
            "metadata graph is what stands in for one.",
            "Acronyms are asserted as a subset and counts within a tolerance, because loading one "
            "more ontology submission is ordinary operation and should not break the suite.",
            "The AOPO class count is the one assertion that reaches ontology content rather than "
            "metadata: it is read from the submission graph named in `release`.",
            "`rest_api` records the portal's own REST API: its root answers without credentials and "
            "returns the JSON-LD context, while every route carrying data answers 401 without an "
            "account key. No credential is sent; the status is recorded as the reason the SPARQL "
            "endpoint is the surface the tests read.",
        ],
        "recorded": TODAY,
        "release": {
            "metadata_entity_counts": counts,
            "aopo_submission_graph": aopo[0]["g"]["value"] if aopo else None,
        },
        "tolerance": {"ontology_count_abs": 5, "entity_counts_rel": 0.25, "aopo_classes_abs": 2},
        "ontology_count": len(acronyms),
        "acronyms": acronyms,
        "must_contain": existing["must_contain"],
        "aopo_class_count": int(aopo[0]["n"]["value"]) if aopo else 0,
        "rest_api": {
            "root_status": rest_root.status_code,
            "root_context_keys": sorted((rest_root.json().get("@context") or {}))[:6]
            if rest_root.headers.get("content-type", "").startswith("application/json") else [],
            "ontologies_status_without_key": rest_data.status_code,
        },
        "gap": {
            "what": "a term search or a mapping lookup over the portal's own REST API",
            "why_not_tested": "the REST API answers 401 without an account key, and the suite holds "
                              "no credentials",
            "status": "documented gap, not automated",
        },
    }


def main(selection: list[str] | None = None) -> None:
    """Record every golden file of the group, or only those named on the command line.

    Naming one keeps a re-recording to the service that changed, instead of rewriting goldens that
    nothing has moved under.
    """
    written = []
    with client() as http:
        for service_id, name, builder in [
            ("consistency", "case_catalogue_crosswalk.json", record_crosswalk),
            ("consistency", "documentation_criteria.json", record_criteria),
            ("llemy", "served_app.json", record_llemy),
            ("toxtemp_assistant", "landing_page.json", record_toxtemp),
            ("pathvisio", "site_pages.json", record_pathvisio),
            ("oqt_assistant", "repository.json", record_oqt),
            ("robot", "api_surface.json", record_robot),
            ("expoportal", "sparql_ontologies.json", record_expoportal),
        ]:
            if selection and service_id not in selection:
                continue
            path = ROOT / "reference" / service_id / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(builder(http), indent=2) + "\n")
            written.append(str(path.relative_to(ROOT)))
            print("wrote", written[-1])
    print(f"{len(written)} golden files recorded")


if __name__ == "__main__":
    main(sys.argv[1:] or None)
