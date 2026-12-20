"""Record the reference outputs of the `metadata` group.

Run by hand from the repository root, never from the test session:

    .venv/bin/python tests/reference/metadata/record_goldens.py

It rewrites the golden files under `reference/` that the tests in this directory compare
against. Re-recording is deliberate: the diff of a golden file is the record of what changed in
the catalogue, on a case-study page, in a public repository or on a served page.

The GitHub part uses the unauthenticated API (60 requests an hour). Set GITHUB_TOKEN to raise
that; the script reports how many calls it made.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from vhptests import client, service_config  # noqa: E402

TODAY = dt.date.today().isoformat()
CFG = service_config("consistency")


# --------------------------------------------------------------------------- catalogue reading

def catalogue_records() -> dict[str, dict]:
    """Every real service record in the vendored catalogue, keyed by id."""
    out = {}
    for path in sorted((ROOT / CFG["catalogue_dir"]).glob("*.json")):
        record = json.loads(path.read_text())
        if not record.get("id") or record["id"] == "template":
            continue
        out[record["id"]] = record
    return out


def case_tools(http, case: str) -> list[dict]:
    """The `type: tool` nodes of one case-study configuration, in the order the page shows them."""
    url = f"{CFG['case_config_base']}{case}_content.json"
    resp = http.get(url)
    resp.raise_for_status()
    found: list[dict] = []

    def walk(node):
        if isinstance(node, dict):
            if node.get("type") == "tool":
                found.append({"label": (node.get("label") or "").strip(), "id": node.get("id") or None})
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(json.loads(resp.text))
    # The same tool is named at several workflow steps; keep one entry per label+id.
    seen, unique = set(), []
    for tool in found:
        key = (tool["label"], tool["id"])
        if key not in seen:
            seen.add(key)
            unique.append(tool)
    return unique


CASE_OF_FLAG = {"1": "kidney", "2": "parkinson", "3": "thyroid"}


def claimed_cases(record: dict) -> list[str]:
    """Case studies a catalogue record claims through its regulatory-question flags."""
    flags = record.get("regulatory-question") or {}
    return sorted({CASE_OF_FLAG[k[0]] for k, v in flags.items()
                   if k[:1] in CASE_OF_FLAG and str(v).lower() == "true"})


# ------------------------------------------------------------------- catalogue vs case pages

def method_ids(http) -> tuple[set[str], str]:
    """Ids of the assay and method records in the same catalogue repository.

    The suite's build step vendors only docs/service, and the catalogue's published sitemap covers
    only the service pages, so the method ids have to come from a listing. The GitHub contents API
    gives one but allows sixty calls an hour unauthenticated; when it refuses, fall back to a
    sibling checkout of the catalogue, and failing that keep what the golden already carries.
    """
    resp = http.get(CFG["methods_listing"], headers=github_headers())
    if resp.status_code == 200:
        return ({item["name"].removesuffix(".json") for item in resp.json()
                 if item["name"].endswith(".json")}, "github-contents-api")

    local = Path(CFG["catalogue_dir"]).name
    sibling = ROOT.parent / "cloud" / "docs" / "methods"
    if sibling.is_dir():
        return ({p.stem for p in sibling.glob("*.json")}, f"local checkout beside {local}")

    previous = ROOT / "reference" / "consistency" / "case_catalogue_crosswalk.json"
    if previous.exists():
        recorded = json.loads(previous.read_text()).get("method_ids")
        if recorded:
            print(f"  methods listing returned {resp.status_code}; keeping the recorded ids")
            return (set(recorded), "kept from the previous recording")
    raise RuntimeError(f"methods listing returned {resp.status_code} and no fallback is available")


def github_headers() -> dict[str, str]:
    token = os.environ.get("GITHUB_TOKEN")
    return {"Authorization": f"Bearer {token}"} if token else {}


def is_placeholder(label: str) -> bool:
    return any(label.startswith(p) for p in CFG["placeholder_labels"])


def record_crosswalk(http) -> dict:
    records = catalogue_records()
    methods, methods_source = method_ids(http)
    cases = {case: case_tools(http, case) for case in CFG["case_studies"]}

    named_by_case: dict[str, list[str]] = {}
    orphans: list[dict] = []
    placeholders: list[dict] = []
    as_methods: list[dict] = []
    for case, tools in cases.items():
        ids = []
        for tool in tools:
            if tool["id"] and tool["id"] in records:
                ids.append(tool["id"])
            elif tool["id"] and tool["id"] in methods:
                as_methods.append({"case": case, "label": tool["label"], "id": tool["id"]})
            elif is_placeholder(tool["label"]):
                placeholders.append({"case": case, "label": tool["label"]})
            else:
                orphans.append({"case": case, "label": tool["label"], "declared_id": tool["id"]})
        named_by_case[case] = sorted(set(ids))

    # An orphan whose label is the name of a catalogued service is a different fault from one with
    # no record at all: the record exists, but the case page does not carry its id, so the page
    # cannot link to it.
    by_name = {r.get("service", "").strip().lower(): sid for sid, r in records.items()}
    named_without_id, true_orphans = [], []
    for orphan in orphans:
        sid = by_name.get(orphan["label"].strip().lower())
        (named_without_id if sid else true_orphans).append(
            {**orphan, "catalogue_id": sid} if sid else orphan)
    orphans = true_orphans

    all_named = {i for ids in named_by_case.values() for i in ids}
    claimed = {sid: claimed_cases(r) for sid, r in records.items()}

    unlinked = sorted(sid for sid in records if sid not in all_named and not claimed[sid])
    claimed_not_shown = sorted(sid for sid in records if sid not in all_named and claimed[sid])
    flag_mismatch = []
    for sid in sorted(all_named):
        named_on = sorted(c for c, ids in named_by_case.items() if sid in ids)
        if named_on != claimed[sid]:
            flag_mismatch.append({"id": sid, "named_on": named_on, "claims": claimed[sid]})

    return {
        "_comment": [
            f"Catalogue records in {CFG['catalogue_dir']} against the `type: tool` nodes of the three "
            "case-study configuration files that drive the platform's case pages, recorded "
            f"{TODAY}.",
            "The case configurations are read from the public ui-casestudy-config repository, so the "
            "comparison runs anywhere; the catalogue side is the copy vendored in this repository, so "
            "the left-hand side is fixed until the vendored catalogue is refreshed.",
            "Three mismatches are recorded. `orphans`: a tool named on a case page with no catalogue "
            "record of any kind, so no query over the catalogue can find it. `unlinked`: a catalogue "
            "record that no case page names and that claims no case study through its "
            "regulatory-question flags. `claimed_not_shown`: a record that claims a case study but is "
            "named on no case page.",
            "`flag_mismatch` holds the records whose regulatory-question flags disagree with the "
            "cases that actually name them, in either direction.",
            "`resolved_as_method` is not a fault: those labels carry an id that belongs to the assay "
            "and method catalogue in the same repository rather than to the service catalogue. They "
            "are listed so the orphan count is not inflated by them.",
            "`placeholders` are template leftovers still shown on a case page. `named_without_id` "
            "is a label that matches the name of a catalogued service, on a node that carries no id: "
            "the record exists but the page cannot link to it.",
        ],
        "recorded": TODAY,
        "release": {
            "catalogue_pin": catalogue_pin(),
            "case_config_source": CFG["case_config_base"],
            "case_studies": list(CFG["case_studies"]),
        },
        "catalogue_record_count": len(records),
        "method_record_count": len(methods),
        "method_ids": sorted(methods),
        "method_ids_source": methods_source,
        "case_tool_node_counts": {case: len(tools) for case, tools in cases.items()},
        "named_by_case": named_by_case,
        "resolved_as_method": sorted(as_methods, key=lambda o: (o["case"], o["label"])),
        "placeholders": sorted(placeholders, key=lambda o: (o["case"], o["label"])),
        "named_without_id": sorted(named_without_id, key=lambda o: (o["case"], o["label"])),
        "orphans": sorted(orphans, key=lambda o: (o["case"], o["label"])),
        "unlinked": unlinked,
        "claimed_not_shown": claimed_not_shown,
        "flag_mismatch": flag_mismatch,
    }


def catalogue_pin() -> str:
    """A pin for the vendored catalogue, so the left-hand side of the comparison is fixed.

    The build step clones the catalogue with `--depth 1` and the clone's `.git` is not kept, so
    there is no commit to read: asking git inside `catalogue/` walks up and answers with this
    repository's own commit, which looks like a catalogue pin and is not one. The pin is therefore
    a digest of the vendored records themselves, which is what the comparison actually reads.
    """
    import hashlib
    import subprocess

    if (ROOT / "catalogue" / ".git").exists():
        out = subprocess.run(
            ["git", "-C", str(ROOT / "catalogue"), "rev-parse", "--short=12", "HEAD"],
            capture_output=True, text=True, timeout=20, check=False,
        )
        if out.stdout.strip():
            return f"commit {out.stdout.strip()}"

    digest = hashlib.sha256()
    paths = sorted((ROOT / CFG["catalogue_dir"]).glob("*.json"))
    for path in paths:
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return f"{len(paths)} files sha256:{digest.hexdigest()[:12]}"


# ----------------------------------------------------------------- documentation criteria

GITHUB_RE = re.compile(r"github\.com/([^/\s#?]+)/([^/\s#?]+)")
TUTORIAL_KEYS = ("intro", "workflow", "workflow2", "demo", "peertube")


def repo_of(record: dict) -> str | None:
    """The public source repository a catalogue record points at, as `owner/name`."""
    candidates = [
        (record.get("instance") or {}).get("source"),
        (record.get("instance") or {}).get("ins_source"),
        record.get("url"),
        record.get("deployment_docs"),
        record.get("release_notes"),
    ]
    for value in candidates:
        match = GITHUB_RE.search(str(value or ""))
        if match:
            return f"{match.group(1)}/{match.group(2).removesuffix('.git')}"
    return None


def tutorial_of(record: dict) -> str | None:
    """A page that teaches the service: its intro, workflow, demo or recorded walk-through."""
    for key in TUTORIAL_KEYS:
        block = record.get(key)
        if isinstance(block, dict) and block.get("url"):
            return block["url"]
    tess = (record.get("ELIXIR") or {}).get("tess")
    return tess or None


def doi_of(record: dict) -> str | None:
    raw = (record.get("doi") or "").strip()
    if not raw:
        return None
    return re.sub(r"^(https?://(dx\.)?doi\.org/)", "", raw).strip()


RAW_BASE = "https://raw.githubusercontent.com/"
# raw.githubusercontent is case sensitive where the contents API is not, so the lower-case
# spellings are probed too; PathVisio's readme really is `readme.md`.
RAW_CANDIDATES = {
    "readme": ["README.md", "readme.md", "README.rst", "README.txt", "README"],
    "license": ["LICENSE", "LICENSE.md", "LICENSE.txt", "license", "license.md",
                "LICENCE", "LICENCE.md", "COPYING"],
    "citation_cff": ["CITATION.cff", "citation.cff"],
}


def repo_assets(http, repo: str, calls: list[int]) -> dict:
    """Which of README, LICENSE and CITATION.cff sit in the root of a public repository.

    The contents API answers in one call and sees every file name, so it is tried first. When it
    refuses -- a private repository, or the sixty-an-hour limit reached -- fall back to asking
    raw.githubusercontent for the usual file names, which is not rate limited but only sees the
    names it is told to ask for.
    """
    resp = http.get(f"{CFG['github_api']}{repo}/contents/", headers=github_headers())
    calls.append(1)
    if resp.status_code == 200:
        names = {item["name"].lower() for item in resp.json() if item.get("type") == "file"}
        return {
            "reachable": True,
            "status": 200,
            "source": "contents-api",
            "readme": any(n.startswith("readme") for n in names),
            "license": any(n.startswith("license") or n.startswith("licence") or n == "copying"
                           for n in names),
            "citation_cff": "citation.cff" in names,
        }

    found = {}
    for asset, filenames in RAW_CANDIDATES.items():
        hit = None
        for filename in filenames:
            probe = http.head(f"{RAW_BASE}{repo}/HEAD/{filename}")
            if probe.status_code == 200:
                hit = filename
                break
        found[asset] = hit
    if not any(found.values()):
        # Nothing at all came back: the repository is private or gone, which the API status says.
        return {"reachable": resp.status_code != 404 and None or False,
                "status": resp.status_code, "source": "contents-api"}
    return {
        "reachable": True,
        "status": resp.status_code,
        "source": "raw-probe",
        "readme": bool(found["readme"]),
        "license": bool(found["license"]),
        "citation_cff": bool(found["citation_cff"]),
        "files_seen": {k: v for k, v in found.items() if v},
    }


def doi_resolves(http, doi: str) -> dict:
    """Whether a DOI is registered, asked of the handle API rather than the publisher's page."""
    resp = http.get(f"{CFG['handle_api']}{doi}")
    body = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
    return {"response_code": body.get("responseCode"), "registered": body.get("responseCode") == 1}


def record_criteria(http) -> dict:
    records = catalogue_records()
    calls: list[int] = []
    rows = {}
    for sid, record in sorted(records.items()):
        repo = repo_of(record)
        doi = doi_of(record)
        row = {
            "name": record.get("service", sid),
            "developed_by_vhp": str(record.get("developed-by-VHP")).lower() == "true",
            "repo": repo,
            "doi": doi,
            "tutorial": tutorial_of(record),
        }
        if repo:
            row["repo_assets"] = repo_assets(http, repo, calls)
        if doi:
            row["doi_check"] = doi_resolves(http, doi)
        rows[sid] = row

    vhp = [r for r in rows.values() if r["developed_by_vhp"]]

    def count(predicate) -> int:
        return sum(1 for r in vhp if predicate(r))

    return {
        "_comment": [
            "Documentation criteria over the catalogue and the public repositories behind it, "
            f"recorded {TODAY}. Criteria from the consortium requirement checklist and the "
            "Hackathon-7 completeness audit: a source repository carrying a README, a licence file "
            "and a CITATION.cff, a DOI that resolves, and a page that teaches the service.",
            "These are checks over the catalogue and over GitHub, not over the live services. A "
            "service can be up and still fail them.",
            "Only records with developed-by-VHP true are summarised: for a third-party tool the "
            "project hosts, the citation file and the licence are the upstream's business.",
            "The GitHub and DOI lookups are re-made only by the tests marked heavy, because the "
            "unauthenticated GitHub API allows sixty requests an hour; the ordinary tests compare "
            "the catalogue side against what is recorded here.",
        ],
        "recorded": TODAY,
        "release": {"catalogue_pin": catalogue_pin(),
                    "github_api_calls_when_recorded": len(calls)},
        "summary_developed_by_vhp": {
            "records": len(vhp),
            "with_repo": count(lambda r: r["repo"]),
            "with_readme": count(lambda r: r.get("repo_assets", {}).get("readme")),
            "with_licence_file": count(lambda r: r.get("repo_assets", {}).get("license")),
            "with_citation_cff": count(lambda r: r.get("repo_assets", {}).get("citation_cff")),
            "with_doi": count(lambda r: r["doi"]),
            "with_resolving_doi": count(lambda r: r.get("doi_check", {}).get("registered")),
            "with_tutorial": count(lambda r: r["tutorial"]),
        },
        "services": rows,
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
    return existing | {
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

SPARQL_METADATA_COUNTS = """SELECT ?t (COUNT(*) AS ?n) WHERE {
  ?s a ?t FILTER(STRSTARTS(STR(?t), "http://data.bioontology.org/metadata/"))
} GROUP BY ?t ORDER BY DESC(?n)"""

SPARQL_AOPO_CLASSES = """SELECT ?g (COUNT(*) AS ?n) WHERE {
  GRAPH ?g { ?s a <http://www.w3.org/2002/07/owl#Class> }
  FILTER(CONTAINS(STR(?g), "/AOPO/"))
} GROUP BY ?g ORDER BY ?g"""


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
    aopo = ask(http, endpoint, SPARQL_AOPO_CLASSES)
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
