"""Live sources for the consistency layer, shared by its tests and by record_goldens.py.

Every gap the consistency tests report is computed here at run time, from four live sources: the
catalogue records in `catalogue/` (a git clone of VHP4Safety/cloud, read as it stands), the public
source repositories behind them, the DOI handle API, and the case-study configuration files that
drive the platform's case pages. The golden files under `reference/consistency/` keep only the
list of gaps that were already known on the day they were recorded, so a test can tell a known gap
from a new one and from one that has closed; they never supply the gap itself.

Repository files are asked of raw.githubusercontent.com with HEAD requests, which the GitHub API's
sixty-calls-an-hour limit does not cover. The API is used only as a fallback, for a repository in
which none of the usual file names answered, and with a token when the environment has
GITHUB_TOKEN.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

import vhptests
from vhptests import ROOT, populations, service_config

CFG = service_config("consistency")
CATALOGUE = ROOT / "catalogue"
SERVICE_DIR = ROOT / CFG["catalogue_dir"]
METHOD_DIR = ROOT / CFG["methods_dir"]
RAW_BASE = "https://raw.githubusercontent.com/"
CASE_OF_FLAG = {"1": "kidney", "2": "parkinson", "3": "thyroid"}
GITHUB_RE = re.compile(r"github\.com/([^/\s#?]+)/([^/\s#?]+)")
TUTORIAL_KEYS = ("intro", "workflow", "workflow2", "demo", "peertube")

# raw.githubusercontent is case sensitive, so every spelling in use has to be asked for by name.
# PathVisio's readme is `readme.md`; VHP4Safety/glossary carries `LICENCE.md`; AOP-Suite carries
# `citation.cff`. A repository whose file is spelt some other way falls through to the API.
FILE_CANDIDATES = {
    "readme": ["README.md", "readme.md", "README.rst", "README.txt", "README", "Readme.md"],
    "licence": ["LICENSE", "LICENSE.md", "LICENSE.txt", "LICENCE", "LICENCE.md", "LICENCE.txt",
                "license", "license.md", "license.txt", "License", "License.md", "COPYING",
                "COPYING.md", "LICENSE.rst"],
    "citation_cff": ["CITATION.cff", "citation.cff"],
}

# The criteria of the documentation checks, in the order the report lists them.
CRITERIA = {
    "source_repository": "a public source repository named in the catalogue record",
    "readme": "a README in that repository",
    "licence_file": "a licence file in that repository",
    "citation_cff": "a CITATION.cff in that repository",
    "doi_in_catalogue": "a DOI in the catalogue record",
    "resolving_doi": "a DOI registered with the handle system",
    "tutorial_page": "a page that teaches the service, and that loads",
}


# ----------------------------------------------------------------------------- the populations

def documentation_population() -> list[str]:
    """The services the documentation criteria are asked of: developed in the project.

    Read from services.generated.json at run time, so a service that the catalogue starts or stops
    marking as developed in the project moves in or out of the population on the next run.
    """
    return sorted(populations()["developed_by_vhp"])


def hosted_only() -> list[str]:
    """Third-party tools the project hosts: in scope for contract tests, not for these criteria."""
    return sorted(populations()["hosted_only"])


# ----------------------------------------------------------------------------------- catalogue

def catalogue_records() -> dict[str, dict]:
    """Every real service record in the catalogue, keyed by id."""
    out = {}
    for path in sorted(SERVICE_DIR.glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(record, dict) and record.get("id") and record["id"] != "template":
            out[record["id"]] = record
    return out


def method_ids() -> set[str]:
    """Ids of the assay and method records in the same catalogue (docs/methods).

    A case page names assays as well as services, and an assay with a method record is catalogued,
    just not as a service. Without these ids every such assay would count as an orphan.
    """
    ids = set()
    for path in sorted(METHOD_DIR.glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        ids.add((record.get("id") if isinstance(record, dict) else None) or path.stem)
    return ids


def catalogue_commit() -> str:
    """Which catalogue the run read: the commit of the clone, or a digest of its records.

    `catalogue/` is a git clone of VHP4Safety/cloud. Git is asked only when the clone keeps its
    own `.git`: otherwise git walks up and answers with this repository's commit, which reads like
    a catalogue pin and is not one. Without one, the records themselves are digested.
    """
    if (CATALOGUE / ".git").exists():
        out = subprocess.run(["git", "-C", str(CATALOGUE), "rev-parse", "HEAD"],
                             capture_output=True, text=True, timeout=20, check=False)
        if out.returncode == 0 and out.stdout.strip():
            return f"commit {out.stdout.strip()}"
    digest = hashlib.sha256()
    paths = sorted(SERVICE_DIR.glob("*.json")) + sorted(METHOD_DIR.glob("*.json"))
    for path in paths:
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return f"{len(paths)} files sha256:{digest.hexdigest()[:12]}"


def repo_of(record: dict) -> str | None:
    """The public source repository a catalogue record points at, as `owner/name`."""
    instance = record.get("instance") or {}
    if isinstance(instance, list):
        instance = instance[0] if instance else {}
    for value in [instance.get("source"), instance.get("ins_source"), record.get("url"),
                  record.get("deployment_docs"), record.get("release_notes")]:
        match = GITHUB_RE.search(str(value or ""))
        if match:
            return f"{match.group(1)}/{match.group(2).removesuffix('.git')}"
    return None


def doi_of(record: dict) -> str | None:
    raw = str(record.get("doi") or "").strip()
    return re.sub(r"^(https?://(dx\.)?doi\.org/)", "", raw).strip() or None


def tutorial_of(record: dict) -> dict:
    """What a record offers as a page that teaches the service.

    `urls` gathers the intro, workflow, demo and recorded walk-through pages. Several records put
    more than one page in one field, separated by a semicolon, so the raw value is not a URL:
    fetched whole it always 404s while both pages are fine. `tess` is the record's ELIXIR TeSS
    identifier, a term rather than a URL, which leads to the training registry's material on it.
    """
    urls: list[str] = []
    for key in TUTORIAL_KEYS:
        block = record.get(key)
        if isinstance(block, dict) and block.get("url"):
            urls += [u for u in tutorial_urls(block["url"]) if u not in urls]
    tess = str((record.get("ELIXIR") or {}).get("tess") or "").strip() or None
    if tess and tess.startswith("http"):
        urls.append(tess)
        tess = None
    return {"urls": urls, "tess": tess}


def tutorial_urls(value: str | None) -> list[str]:
    """The pages a field names, splitting the semicolon-separated values some records carry."""
    return [p.strip() for p in str(value or "").split(";") if p.strip().startswith("http")]


def claimed_cases(record: dict) -> list[str]:
    """Case studies a record claims through its regulatory-question flags."""
    flags = record.get("regulatory-question") or {}
    if not isinstance(flags, dict):
        return []
    return sorted({CASE_OF_FLAG[k[0]] for k, v in flags.items()
                   if k[:1] in CASE_OF_FLAG and str(v).lower() == "true"})


# ------------------------------------------------------------------------------- live probing

def github_headers() -> dict[str, str]:
    token = os.environ.get("GITHUB_TOKEN")
    return {"Authorization": f"Bearer {token}"} if token else {}


def _request(http, method: str, url: str, **kwargs) -> httpx.Response | None:
    """One request, retried once on a transport error; None if both attempts fail."""
    for _ in range(2):
        try:
            return http.request(method, url, **kwargs)
        except httpx.HTTPError:
            continue
    return None


def _first_file(http, repo: str, names: list[str]) -> tuple[str | None, bool]:
    """The first of `names` present in the repository root, and whether every probe was answered.

    Only 200 says the file is there and only 404 says it is not. Anything else -- a rate limit
    (429), a server error, no answer at all -- says nothing about the file, so the probe counts as
    unanswered: the API listing is asked instead, and if that cannot confirm either, the criterion
    is reported as not checked rather than as a missing file.
    """
    answered = True
    for name in names:
        resp = _request(http, "HEAD", f"{RAW_BASE}{repo}/HEAD/{name}")
        if resp is not None and resp.status_code == 200:
            return name, True
        if resp is None or resp.status_code != 404:
            answered = False
    return None, answered


def repo_files(http, repo: str) -> dict:
    """Which of README, licence and CITATION.cff sit in the root of a public repository, now.

    Asked of raw.githubusercontent by file name. When no candidate answers for an asset, the
    repository root is listed once through the GitHub API, which sees every spelling; when the API
    refuses too (rate limit, no token), the asset is reported as not found and the reason says
    that the API could not confirm it.
    """
    found, notes, unanswered = {}, [], False
    for asset, names in FILE_CANDIDATES.items():
        name, answered = _first_file(http, repo, names)
        found[asset] = name
        unanswered |= not answered
    listing_status = None
    if not all(found.values()):
        resp = _request(http, "GET", f"{CFG['github_api']}{repo}/contents/",
                        headers=github_headers())
        listing_status = resp.status_code if resp is not None else None
        if resp is not None and resp.status_code == 200:
            names = [i["name"] for i in resp.json() if i.get("type") == "file"]
            lower = {n.lower(): n for n in names}
            if not found["readme"]:
                found["readme"] = next((n for k, n in lower.items() if k.startswith("readme")), None)
            if not found["licence"]:
                found["licence"] = next((n for k, n in lower.items()
                                         if k.startswith(("license", "licence", "copying"))), None)
            if not found["citation_cff"]:
                found["citation_cff"] = lower.get("citation.cff")
            notes.append("confirmed by the GitHub API listing")
        elif listing_status in (403, 429):
            notes.append(f"GitHub API answered {listing_status} (rate limit); raw probes only")
        elif listing_status == 404:
            notes.append("GitHub API answered 404: repository private or gone")
    public = any(found.values()) or (listing_status == 200)
    return {"repo": repo, "public": public, **found, "api_listing_status": listing_status,
            "unanswered_probes": unanswered, "notes": notes}


def doi_check(http, doi: str) -> dict:
    """Whether a DOI is registered, asked of the handle API rather than the publisher's page.

    Publisher landing pages answer 403 to automated clients; the handle API does not. It answers
    a registered DOI with responseCode 1 and an unknown one with 100 (and HTTP 404). An answer
    without a responseCode -- a rate limit or a server error -- says nothing
    about the DOI, so it is reported as not checked, never as unregistered.
    """
    resp = _request(http, "GET", f"{CFG['handle_api']}{doi}")
    if resp is None:
        return {"registered": None, "response_code": None, "status": None}
    body = {}
    if resp.headers.get("content-type", "").startswith("application/json"):
        try:
            body = resp.json()
        except ValueError:
            body = {}
    code = body.get("responseCode") if isinstance(body, dict) else None
    return {"registered": None if code is None else code == 1, "response_code": code,
            "status": resp.status_code}


# Statuses with which a page refuses automated clients: it is there, but will not be read by a
# script. Not evidence the page is gone, so such a page counts as present, the detail says it
# could not be read, and the live counts give how many services pass on that ground alone.
REFUSES_ROBOTS = (401, 403)


def page_answered(status: int | None) -> bool:
    """Whether a status says anything about the page: not a rate limit, not a server error."""
    return status is not None and status != 429 and status < 500


def _mentions(material: dict, phrases: list[str]) -> bool:
    attrs = material.get("attributes") or {}
    text = " ".join(str(attrs.get(k) or "") for k in ("title", "description", "url"))
    text += " " + " ".join(str(k) for k in attrs.get("keywords") or [])
    return any(p.lower() in text.lower() for p in phrases)


def tutorial_check(http, offered: dict, must_mention: list[str] | None = None) -> dict:
    """Whether a page the record offers loads, or TeSS lists training material for its term.

    A page answering 429 or a server error has not answered, and neither has TeSS when it does
    not answer 200; the criterion is then reported as not checked. `must_mention` narrows the
    TeSS hits for a record whose term is broader than the service (services.d/metadata.yaml,
    `tess_must_mention`): only materials whose title, description, address or keywords carry one
    of the phrases count, so that material on the wider resource does not stand in for material
    on the service.
    """
    pages = {}
    for url in offered["urls"]:
        resp = _request(http, "GET", url)
        pages[url] = resp.status_code if resp is not None else None
    loads = [u for u, s in pages.items()
             if page_answered(s) and (s < 400 or s in REFUSES_ROBOTS)]
    tess = None
    if offered["tess"]:
        resp = _request(http, "GET", CFG["tess_api"], params={"q": offered["tess"]},
                        headers={"Accept": "application/vnd.api+json"})
        if resp is not None and resp.status_code == 200:
            body = resp.json()
            data = body.get("data") or []
            listed = body.get("meta", {}).get("results-count")
            counted = listed if not must_mention else \
                sum(1 for d in data if _mentions(d, must_mention))
            tess = {"term": offered["tess"], "materials": listed, "counted": counted,
                    "must_mention": must_mention or None,
                    "titles": [(d.get("attributes") or {}).get("title") for d in data][:5]}
        else:
            tess = {"term": offered["tess"], "materials": None, "counted": None,
                    "must_mention": must_mention or None,
                    "status": resp.status_code if resp is not None else None}
    return {"pages": pages, "loads": loads, "tess": tess,
            "refused": [u for u, s in pages.items() if s in REFUSES_ROBOTS]}


def documentation_rows(http) -> dict[str, dict]:
    """The live state of every documentation criterion, for every service in the population."""
    records = catalogue_records()

    def one(sid: str) -> tuple[str, dict]:
        record = records.get(sid) or vhptests.catalogue_record(sid) or {}
        repo, doi, tutorial = repo_of(record), doi_of(record), tutorial_of(record)
        return sid, {
            "name": record.get("service", sid),
            "in_catalogue": bool(record),
            "repo": repo,
            "files": repo_files(http, repo) if repo else None,
            "doi": doi,
            "doi_check": doi_check(http, doi) if doi else None,
            "tutorial": tutorial_check(http, tutorial,
                                       (CFG.get("tess_must_mention") or {}).get(sid)),
        }

    with ThreadPoolExecutor(max_workers=8) as pool:
        return dict(pool.map(one, documentation_population()))


def criterion(row: dict, name: str) -> tuple[bool | None, str]:
    """Whether one service meets one criterion now, and the reason in words.

    True or False when the live sources answered; None when they could not be asked (a probe that
    timed out twice), in which case the test cannot tell a gap from a closed one and says so.
    """
    files, repo = row["files"], row["repo"]
    if name == "source_repository":
        if not repo:
            return False, "the catalogue record names no source repository"
        if files["public"]:
            return True, f"{repo}"
        if files["unanswered_probes"] and files["api_listing_status"] not in (200, 404):
            return None, f"neither raw.githubusercontent nor the GitHub API answered for {repo}"
        return False, f"{repo} is not readable as a public repository"
    if name in ("readme", "licence_file", "citation_cff"):
        asset, label = {"readme": ("readme", "README"), "licence_file": ("licence", "licence file"),
                        "citation_cff": ("citation_cff", "CITATION.cff")}[name]
        if not repo:
            return False, "no source repository named in the catalogue record"
        if files[asset]:
            return True, f"{files[asset]} in {repo}"
        if files["unanswered_probes"] and files["api_listing_status"] != 200:
            return None, f"raw.githubusercontent did not answer for {repo}"
        why = "; ".join(files["notes"])
        return False, f"no {label} in {repo}" + (f" ({why})" if why else "")
    if name == "doi_in_catalogue":
        return (True, row["doi"]) if row["doi"] else (False, "no DOI in the catalogue record")
    if name == "resolving_doi":
        if not row["doi"]:
            return False, "no DOI in the catalogue record"
        check = row["doi_check"]
        if check["registered"] is None:
            return None, f"the handle API did not answer for {row['doi']}"
        if check["registered"]:
            return True, f"{row['doi']} is registered"
        return False, f"{row['doi']} is not registered (handle responseCode {check['response_code']})"
    if name == "tutorial_page":
        tut = row["tutorial"]
        if tut["loads"]:
            refused = " (refuses automated clients, counted as present)" if \
                set(tut["loads"]) <= set(tut["refused"]) else ""
            return True, f"{tut['loads'][0]}{refused}"
        tess = tut["tess"]
        if tess and tess["counted"]:
            if tess["must_mention"]:
                return True, (f"TeSS lists {tess['counted']} of {tess['materials']} materials for "
                              f"{tess['term']!r} that mention {tess['must_mention']}")
            return True, f"TeSS lists {tess['materials']} training materials for {tess['term']!r}"
        if not tut["pages"] and not tess:
            return False, "the catalogue record names no page that teaches the service"
        if not all(page_answered(s) for s in tut["pages"].values()) or \
                (tess and tess["counted"] is None):
            return None, "no answer from " + ", ".join(
                [f"{u} ({s})" for u, s in tut["pages"].items() if not page_answered(s)]
                + ([f"TeSS for {tess['term']!r}"] if tess and tess["counted"] is None else []))
        said = [f"{u} -> {s}" for u, s in tut["pages"].items()]
        if tess and tess["must_mention"]:
            said.append(f"TeSS lists {tess['materials']} materials for {tess['term']!r}, none "
                        f"mentioning {tess['must_mention']} (the term is broader than the "
                        "service)")
        elif tess:
            said.append(f"TeSS lists no material for {tess['term']!r}")
        return False, "nothing the record offers teaches the service: " + ", ".join(said)
    raise KeyError(name)


# ------------------------------------------------------------------------------- case pages

def case_tools(http, case: str) -> list[dict]:
    """The `type: tool` nodes of one case-study configuration, once per label and id."""
    url = f"{CFG['case_config_base']}{case}_content.json"
    resp = _request(http, "GET", url)
    if resp is None or resp.status_code != 200:
        status = resp.status_code if resp is not None else "no answer"
        pytest.fail(f"case-study configuration for {case} returned {status}; "
                    "the comparison cannot be made")
    found: list[dict] = []

    def walk(node):
        if isinstance(node, dict):
            if node.get("type") == "tool":
                found.append({"label": str(node.get("label") or "").strip(),
                              "id": node.get("id") or None})
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(json.loads(resp.text))
    seen, unique = set(), []
    for tool in found:
        key = (tool["label"], tool["id"])
        if key not in seen:
            seen.add(key)
            unique.append(tool)
    return unique


def is_placeholder(label: str) -> bool:
    return label.startswith(tuple(CFG["placeholder_labels"]))


def crosswalk(http) -> dict:
    """The catalogue against the case pages, computed now from both live sides."""
    records = catalogue_records()
    methods = method_ids()
    cases = {case: case_tools(http, case) for case in CFG["case_studies"]}
    by_name = {str(r.get("service", "")).strip().lower(): sid for sid, r in records.items()}

    named_by_case: dict[str, list[str]] = {}
    orphans, placeholders, as_methods, named_without_id = [], [], [], []
    for case, tools in cases.items():
        ids = set()
        for tool in tools:
            if tool["id"] and tool["id"] in records:
                ids.add(tool["id"])
            elif tool["id"] and tool["id"] in methods:
                as_methods.append({"case": case, "label": tool["label"], "id": tool["id"]})
            elif is_placeholder(tool["label"]):
                placeholders.append({"case": case, "label": tool["label"]})
            elif by_name.get(tool["label"].lower()):
                # The record exists, but the node does not carry its id, so the page cannot link
                # to it. A different fault from a resource with no record at all.
                named_without_id.append({"case": case, "label": tool["label"],
                                         "declared_id": tool["id"],
                                         "catalogue_id": by_name[tool["label"].lower()]})
            else:
                orphans.append({"case": case, "label": tool["label"], "declared_id": tool["id"]})
        named_by_case[case] = sorted(ids)

    all_named = {i for ids in named_by_case.values() for i in ids}
    claimed = {sid: claimed_cases(r) for sid, r in records.items()}
    named_on = {sid: sorted(c for c, ids in named_by_case.items() if sid in ids) for sid in records}
    not_named = {sid: {"claims": claimed[sid]} for sid in sorted(records) if sid not in all_named}
    flag_mismatch = {sid: {"named_on": named_on[sid], "claims": claimed[sid]}
                     for sid in sorted(all_named) if named_on[sid] != claimed[sid]}

    def by_key(o):
        return (o["case"], o["label"])

    return {
        "catalogue_commit": catalogue_commit(),
        "record_ids": sorted(records),
        "method_record_count": len(methods),
        "case_tool_node_counts": {case: len(tools) for case, tools in cases.items()},
        "tool_nodes": sum(len(tools) for tools in cases.values()),
        "case_tools": cases,
        "named_by_case": named_by_case,
        "named_on": named_on,
        "claimed": claimed,
        "resolved_as_method": sorted(as_methods, key=by_key),
        "placeholders": sorted(placeholders, key=by_key),
        "named_without_id": sorted(named_without_id, key=by_key),
        "orphans": sorted(orphans, key=by_key),
        "not_on_a_case_page": not_named,
        "flag_mismatch": flag_mismatch,
    }


# ------------------------------------------------------------------------------ the ratchet

def ratchet(*, gap: bool | None, known: bool, subject: str, reason: str, standing: str,
            recorded: str) -> None:
    """Decide one live-ratchet outcome.

    gap is the live state (True: the criterion is not met now; None: it could not be asked).
    known is whether the golden lists it among the gaps known on `recorded`. A known gap still
    open is an expected failure, stated with the live figure; a known gap that has closed fails
    so that the golden is re-recorded and the closed gap cannot reopen unnoticed; a gap that is
    not known fails as a regression.
    """
    if gap is None:
        pytest.fail(f"{subject}: could not be checked live ({reason}); {standing}")
    if gap and known:
        pytest.xfail(f"{subject}: {reason}; {standing}; known gap since {recorded}")
    if gap:
        pytest.fail(f"regression, {subject}: {reason}; not among the gaps known on {recorded}; "
                    f"{standing}")
    if known:
        pytest.fail(f"gap closed, re-record: {subject} now meets it ({reason}); listed as a known "
                    f"gap on {recorded}; {standing}")


def ratchet_set(*, live: dict[str, str], known: set[str], what: str, standing: str,
                recorded: str) -> None:
    """The same decision for a gap that is a set of items rather than one per service.

    live maps each item in the gap now to a description. New items fail as regressions, items no
    longer there fail as closed gaps to re-record, and a gap exactly as known is an xfail.
    """
    new = sorted(set(live) - known)
    closed = sorted(known - set(live))
    if new:
        pytest.fail(f"regression, {what} not among the gaps known on {recorded}: "
                    + "; ".join(live[k] for k in new) + f"; {standing}")
    if closed:
        pytest.fail(f"gap closed, re-record: {what} listed on {recorded} and gone now: "
                    + "; ".join(closed) + f"; {standing}")
    if live:
        shown = [live[k] for k in sorted(live)]
        pytest.xfail(f"{standing}: " + "; ".join(shown[:10])
                     + (f" ... and {len(shown) - 10} more" if len(shown) > 10 else "")
                     + f"; known gap since {recorded}")


def item_key(item: dict) -> str:
    """The key a case-page item is known by in the golden: `case/label`."""
    return f"{item['case']}/{item['label']}"


# ------------------------------------------------------------------------- OpenAPI security

def declares_login(document: dict, path: str, method: str = "get") -> bool:
    """Whether an OpenAPI document declares that an operation needs a login.

    The operation's own `security` overrides the document's global one, so it is read first and
    the global list only when the operation has none. An empty list (`security: []`) is how a
    document marks an operation explicitly open, and an empty requirement object (`{}`) in the
    list makes the login optional; neither declares a login the service enforces. Shared by the
    ROBOT test and record_goldens.py so that both read the document the same way.
    """
    operation = (document.get("paths", {}).get(path) or {}).get(method) or {}
    security = operation["security"] if "security" in operation else document.get("security")
    return bool(security) and all(bool(requirement) for requirement in security)
