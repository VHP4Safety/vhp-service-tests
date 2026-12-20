"""The catalogue against the platform's case-study pages.

A user arrives at the platform through a case study, so a tool named on a case page but absent
from the catalogue cannot be found by anything that reads the catalogue -- the service cards, the
platform's own filters, or an agent querying it. The reverse gap matters too: a catalogued tool
that no case page names and that claims no case study is not reachable through the platform's
main route into the services.

The comparison is between the catalogue records vendored in this repository and the three
case-study configuration files that drive the case pages, read from the public
`VHP4Safety/ui-casestudy-config` repository. It is a check over configuration, not over a running
service: every service here can be up and the check still fail.

Re-record with `tests/reference/metadata/record_goldens.py` when the catalogue or a case page
changes on purpose.
"""

from __future__ import annotations

import hashlib
import json

import pytest

from vhptests import ROOT, load_golden, service_config

CFG = service_config("consistency")
GOLDEN = load_golden("consistency", "case_catalogue_crosswalk.json")
CASES = list(CFG["case_studies"])
CASE_OF_FLAG = {"1": "kidney", "2": "parkinson", "3": "thyroid"}


def catalogue_records() -> dict[str, dict]:
    """The vendored catalogue records, keyed by id, as the crosswalk reads them."""
    out = {}
    for path in sorted((ROOT / CFG["catalogue_dir"]).glob("*.json")):
        record = json.loads(path.read_text())
        if record.get("id") and record["id"] != "template":
            out[record["id"]] = record
    return out


def claimed_cases(record: dict) -> list[str]:
    """Case studies a record claims through its regulatory-question flags."""
    flags = record.get("regulatory-question") or {}
    return sorted({CASE_OF_FLAG[k[0]] for k, v in flags.items()
                   if k[:1] in CASE_OF_FLAG and str(v).lower() == "true"})


RECORDS = catalogue_records()


@pytest.fixture(scope="module")
def case_tools(http):
    """The `type: tool` nodes of each case-study configuration, as the case pages read them."""
    out = {}
    for case in CASES:
        resp = http.get(f"{CFG['case_config_base']}{case}_content.json")
        assert resp.status_code == 200, (
            f"case-study configuration for {case} returned {resp.status_code}; "
            "the comparison cannot be made"
        )
        found: list[dict] = []

        def walk(node):
            if isinstance(node, dict):
                if node.get("type") == "tool":
                    found.append({"label": (node.get("label") or "").strip(),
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
        out[case] = unique
    return out


@pytest.mark.parametrize("case", CASES)
def test_case_page_still_names_the_recorded_tools(case, case_tools):
    """Every catalogued tool the case page named at recording time is still named there.

    This is the regression direction that matters for the platform: a service dropping off a case
    page silently removes it from the route users take to reach it.
    """
    records = set(GOLDEN["named_by_case"][case])
    now = {t["id"] for t in case_tools[case] if t["id"]}
    missing = sorted(records - now)
    assert not missing, (
        f"the {case} case page no longer names {missing}; recorded "
        f"{GOLDEN['recorded']} against vendored catalogue {GOLDEN['release']['catalogue_pin']}"
    )


@pytest.mark.parametrize("case", CASES)
def test_case_page_tool_count_has_not_collapsed(case, case_tools):
    """The page still offers roughly as many tools as were recorded.

    A tolerance rather than an equality: adding a tool to a case study is ordinary work. Losing
    several at once is the failure this guards against.
    """
    recorded = GOLDEN["case_tool_node_counts"][case]
    now = len(case_tools[case])
    assert now >= recorded - 2, (
        f"the {case} case page names {now} tool nodes, down from {recorded} at recording"
    )


def test_no_new_resource_is_named_without_a_catalogue_record(case_tools):
    """No tool is named on a case page that was not already a known gap.

    The known gaps are recorded, with the count frozen, so this test passes today and fails when
    the next unrecorded resource appears. It does not pretend the recorded gaps are acceptable:
    `test_recorded_orphans_are_still_open` states them.
    """
    known = {(o["case"], o["label"]) for o in GOLDEN["orphans"]}
    known |= {(o["case"], o["label"]) for o in GOLDEN["placeholders"]}
    known |= {(o["case"], o["label"]) for o in GOLDEN["named_without_id"]}
    known |= {(o["case"], o["label"]) for o in GOLDEN["resolved_as_method"]}
    catalogued = set(GOLDEN["method_ids"]) | {
        i for ids in GOLDEN["named_by_case"].values() for i in ids}

    new = []
    for case, tools in case_tools.items():
        for tool in tools:
            if tool["id"] and tool["id"] in catalogued:
                continue
            if (case, tool["label"]) not in known:
                new.append(f"{case}: {tool['label']} (id {tool['id']!r})")
    assert not new, "named on a case page with no catalogue record, and not a recorded gap: " + \
                    "; ".join(sorted(new))


def test_recorded_orphans_are_still_open():
    """State the gap found at the baseline run, so it is visible rather than merely recorded.

    Resources named on a case page with no catalogue record of any kind. Expected to fail until
    the records are added or the resources are taken off the pages; the count is the measure.
    """
    orphans = GOLDEN["orphans"]
    if not orphans:
        return
    pytest.xfail(
        f"{len(orphans)} resources are named on a case page with no catalogue record "
        f"(recorded {GOLDEN['recorded']}): "
        + "; ".join(f"{o['case']}/{o['label']}" for o in orphans[:8])
        + (" ..." if len(orphans) > 8 else "")
    )


def test_case_pages_carry_no_template_placeholders(case_tools):
    """Template leftovers on a public case page.

    Nodes labelled `Tool A`, `Tool B` or `Placeholder` are the case-study template's own filler
    and are shown to visitors. Failing here rather than recording it quietly: there is nothing to
    weigh up, they should go.
    """
    prefixes = tuple(CFG["placeholder_labels"])
    found = sorted(f"{case}: {t['label']}" for case, tools in case_tools.items()
                   for t in tools if t["label"].startswith(prefixes))
    assert not found, "template placeholder nodes shown on a case page: " + "; ".join(found)


def test_catalogued_tools_named_on_a_case_page_carry_their_id(case_tools):
    """A case page names a catalogued service but does not carry its catalogue id.

    The record exists, so the tool is not missing from the catalogue; the page simply cannot link
    to it, and nothing reading the configuration can tell that the two are the same thing.
    """
    recorded = sorted(f"{o['case']}: {o['label']} -> {o['catalogue_id']}"
                      for o in GOLDEN["named_without_id"])
    if recorded:
        pytest.xfail("named on a case page without the catalogue id of the record that exists: "
                     + "; ".join(recorded))


def test_the_catalogue_pin_matches_the_vendored_records():
    """The comparison's left-hand side is the catalogue copy that was recorded.

    Without this, a refreshed `catalogue/` silently changes what every other test in this module
    is comparing against, and the recorded orphan and unlinked counts stop meaning anything. The
    pin is a digest of the vendored records, because the build step clones the catalogue without
    keeping its git metadata.
    """
    digest = hashlib.sha256()
    paths = sorted((ROOT / CFG["catalogue_dir"]).glob("*.json"))
    for path in paths:
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    now = f"{len(paths)} files sha256:{digest.hexdigest()[:12]}"
    assert now == GOLDEN["release"]["catalogue_pin"], (
        f"the vendored catalogue is {now}, recorded against {GOLDEN['release']['catalogue_pin']}; "
        "re-record the reference outputs of this group after refreshing it"
    )


def test_no_further_catalogued_tool_has_dropped_out_of_every_case(case_tools):
    """The other direction: a catalogued tool that no case page names and that claims no case.

    Such a record is in the catalogue but off the route users take into the services -- nothing on
    the platform leads to it. Recomputed from the case configurations as they are served now and
    compared with the recorded set, so a tool that was reachable at the baseline run and is not
    reachable any more fails here.
    """
    named = {t["id"] for tools in case_tools.values() for t in tools
             if t["id"] and t["id"] in RECORDS}
    now = {sid for sid, record in RECORDS.items()
           if sid not in named and not claimed_cases(record)}
    newly = sorted(now - set(GOLDEN["unlinked"]))
    assert not newly, (
        f"catalogued tools reachable from a case page at the baseline run and no longer named on "
        f"any, nor claiming a case study: {newly}"
    )


def test_catalogued_tools_reachable_from_a_case_page():
    """How much of the catalogue the three case pages actually reach.

    Stated as an open gap with the figure, because it is the figure the deliverable reports: of
    the catalogue records, how many a visitor can arrive at through a case study. Not a defect in
    any one service, and not something a service being up would fix.
    """
    total = GOLDEN["catalogue_record_count"]
    named = len({i for ids in GOLDEN["named_by_case"].values() for i in ids})
    unlinked = len(GOLDEN["unlinked"])
    claimed_not_shown = len(GOLDEN["claimed_not_shown"])
    if unlinked:
        pytest.xfail(
            f"{named} of {total} catalogue records are named on a case page; {unlinked} are named "
            f"on none and claim no case study, and {claimed_not_shown} claim a case study whose "
            "page does not name them"
        )


def test_regulatory_question_flags_agree_with_the_case_pages():
    """A record's regulatory-question flags against the cases whose pages actually name it.

    The flags are what a catalogue query filters on, so a record flagged for the thyroid case but
    shown only on the Parkinson page is found by the wrong filter. Recorded as an open gap.
    """
    mismatches = GOLDEN["flag_mismatch"]
    if mismatches:
        pytest.xfail(
            f"{len(mismatches)} records whose regulatory-question flags disagree with the case "
            "pages that name them: "
            + "; ".join(f"{m['id']} named on {m['named_on']}, claims {m['claims']}"
                        for m in mismatches)
        )
