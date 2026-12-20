"""The catalogue against the platform's case-study pages.

A user arrives at the platform through a case study, so a tool named on a case page but absent
from the catalogue cannot be found by anything that reads the catalogue -- the service cards, the
platform's own filters, or an agent querying it. The reverse gap matters too: a catalogued tool
that no case page names is not reachable through the platform's main route into the services.

Both sides are read live. The catalogue is the `catalogue/` clone of VHP4Safety/cloud as it
stands, service records from docs/service and assay and method records from docs/methods; the
case pages are the three configuration files in the public `VHP4Safety/ui-casestudy-config`
repository that drive them. It is a check over configuration, not over a running service: every
service can be up and the check still fail.

The gaps are live ratchets. The golden file keeps only the gaps known on the day it was recorded;
the gap itself is recomputed on every run. A known gap still open is an expected failure with the
live count; a known gap that has closed fails with "gap closed, re-record"; anything new fails as
a regression. A catalogue that has moved since the recording is the normal case on a weekly run
and is not by itself a failure; its commit is written to results/live-counts.json so a figure can
be traced to the catalogue it was measured on. Re-record with
`tests/reference/metadata/record_goldens.py consistency`.
"""

from __future__ import annotations

import warnings

import pytest

import consistency_live as live
from vhptests import load_golden, record_live_count

CFG = live.CFG
GOLDEN = load_golden("consistency", "case_catalogue_crosswalk.json")
RECORDED = GOLDEN["recorded"]
KNOWN = GOLDEN["known_gaps"]
CASES = list(CFG["case_studies"])
RECORD_IDS = sorted(live.catalogue_records())


# --------------------------------------------------------------------- what the pages offer

@pytest.mark.parametrize("case", CASES)
def test_case_page_still_names_the_recorded_tools(case, crosswalk):
    """Every catalogued tool the case page named at recording time is still named there.

    This is the regression direction that matters for the platform: a service dropping off a case
    page silently removes it from the route users take to reach it.
    """
    recorded = set(GOLDEN["named_by_case"][case])
    now = {t["id"] for t in crosswalk["case_tools"][case] if t["id"]}
    missing = sorted(recorded - now)
    assert not missing, (
        f"the {case} case page no longer names {missing}; recorded {RECORDED} against the "
        f"catalogue at {GOLDEN['release']['catalogue_commit']}"
    )


@pytest.mark.parametrize("case", CASES)
def test_case_page_tool_count_has_not_collapsed(case, crosswalk):
    """The page still offers roughly as many tools as were recorded.

    A tolerance rather than an equality: adding a tool to a case study is ordinary work. Losing
    several at once is the failure this guards against.
    """
    recorded = GOLDEN["case_tool_node_counts"][case]
    now = crosswalk["case_tool_node_counts"][case]
    assert now >= recorded - 2, (
        f"the {case} case page names {now} tool nodes, down from {recorded} at recording"
    )


def test_case_pages_carry_no_template_placeholders(crosswalk):
    """Template leftovers on a public case page.

    Nodes labelled `Tool A`, `Tool B` or `Placeholder` are the case-study template's own filler
    and are shown to visitors. Failing here rather than recording them as known: there is nothing
    to weigh up, they should go.
    """
    found = [live.item_key(o) for o in crosswalk["placeholders"]]
    assert not found, (f"{len(found)} of {crosswalk['tool_nodes']} tool nodes on the case pages "
                       "are template placeholders: " + "; ".join(found))


# ------------------------------------------------------------------ resources on the pages

def test_every_case_page_resource_has_a_catalogue_record(crosswalk):
    """Resources named on a case page with no catalogue record of any kind.

    Recomputed now from the pages and the catalogue: a node counts as catalogued when its id is a
    service record or an assay or method record. Template placeholders are counted apart, and a
    node whose label is the name of a catalogued service is stated by the next test instead.
    """
    live_gap = {live.item_key(o): f"{live.item_key(o)}"
                + (f" (id {o['declared_id']!r})" if o["declared_id"] else "")
                for o in crosswalk["orphans"]}
    live.ratchet_set(
        live=live_gap, known=set(KNOWN["orphans"]),
        what="resources named on a case page with no catalogue record",
        standing=(f"{len(live_gap)} of {crosswalk['tool_nodes']} tool nodes on the case pages "
                  "have no catalogue record today"),
        recorded=RECORDED)


def test_catalogued_tools_named_on_a_case_page_carry_their_id(crosswalk):
    """A case page names a catalogued service but does not carry its catalogue id.

    The record exists, so the tool is not missing from the catalogue; the page simply cannot link
    to it, and nothing reading the configuration can tell that the two are the same thing.
    """
    live_gap = {live.item_key(o): f"{live.item_key(o)} -> {o['catalogue_id']}"
                for o in crosswalk["named_without_id"]}
    live.ratchet_set(
        live=live_gap, known=set(KNOWN["named_without_id"]),
        what="catalogued services named on a case page without their id",
        standing=(f"{len(live_gap)} of {crosswalk['tool_nodes']} tool nodes name a catalogued "
                  "service without its id today"),
        recorded=RECORDED)


# ------------------------------------------------------------- the catalogue, record by record

@pytest.mark.parametrize("record_id", RECORD_IDS)
def test_catalogued_tools_reachable_from_a_case_page(record_id, crosswalk):
    """Whether a visitor can arrive at this catalogue record through a case study.

    The figure the deliverable reports is how many records the three case pages reach. A record
    named on none is not a defect in the service, and not something its being up would fix; it is
    off the platform's main route. One test per record so the reached and the unreached can be
    told apart in the results table.
    """
    total = len(crosswalk["record_ids"])
    not_named = crosswalk["not_on_a_case_page"]
    claiming = sum(1 for v in not_named.values() if v["claims"])
    standing = (f"{total - len(not_named)} of {total} catalogue records are named on a case page "
                f"today; of the {len(not_named)} that are not, {len(not_named) - claiming} claim "
                f"no case study and {claiming} claim one whose page does not name them")
    if record_id in not_named:
        claims = not_named[record_id]["claims"]
        reason = ("named on no case page, though its flags claim " + ", ".join(claims)) if claims \
            else "named on no case page and claims no case study"
    else:
        reason = "named on " + ", ".join(crosswalk["named_on"][record_id])
    live.ratchet(gap=record_id in not_named, known=record_id in KNOWN["not_on_a_case_page"],
                 subject=record_id, reason=reason, standing=standing, recorded=RECORDED)


@pytest.mark.parametrize("record_id", RECORD_IDS)
def test_regulatory_question_flags_agree_with_the_case_pages(record_id, crosswalk):
    """A record's regulatory-question flags against the cases whose pages actually name it.

    The flags are what a catalogue query filters on, so a record flagged for the thyroid case but
    shown only on the Parkinson page is found by the wrong filter. Asked only of records that a
    case page names; for the others there is no page for the flags to disagree with.
    """
    named_on = crosswalk["named_on"][record_id]
    known = record_id in KNOWN["flag_mismatch"]
    if not named_on and not known:
        pytest.skip("named on no case page; the reachability test states it")
    mismatches = crosswalk["flag_mismatch"]
    named = len(crosswalk["record_ids"]) - len(crosswalk["not_on_a_case_page"])
    claims = crosswalk["claimed"][record_id]
    reason = (f"named on {', '.join(named_on) or 'no case page'}, flags claim "
              f"{', '.join(claims) or 'no case study'}")
    live.ratchet(gap=record_id in mismatches, known=known, subject=record_id, reason=reason,
                 standing=(f"{len(mismatches)} of the {named} records named on a case page carry "
                           "flags that disagree with the pages today"),
                 recorded=RECORDED)


def test_known_gaps_refer_to_records_still_in_the_catalogue():
    """A known gap for a record the catalogue no longer has cannot be checked by the tests above.

    They are parametrised over the records as they stand, so a record removed from the catalogue
    would take its known gap out of sight. That is a change to re-record, not a gap closed.
    """
    gone = sorted((set(KNOWN["not_on_a_case_page"]) | set(KNOWN["flag_mismatch"]))
                  - set(RECORD_IDS))
    assert not gone, f"known gaps recorded {RECORDED} for records no longer catalogued: {gone}"


# ---------------------------------------------------------------------------- the catalogue

def test_the_catalogue_commit_is_recorded(record_property):
    """Which catalogue this run read, written where the report and the junit output can see it.

    The catalogue is read live by design and moves under a weekly run, so a moved catalogue is
    not a failure: the commit is recorded, and a warning says it differs from the one the known
    gaps were recorded against. What does fail is a catalogue with no records, which would turn
    every per-record test above into an empty parametrisation that passes by not running.
    """
    commit = live.catalogue_commit()
    records, methods = len(RECORD_IDS), len(live.method_ids())
    recorded = GOLDEN["release"]["catalogue_commit"]
    record_property("catalogue_commit", commit)
    record_live_count("consistency.catalogue.commit", commit, None,
                      {"service_records": records, "method_records": methods,
                       "known_gaps_recorded_against": recorded})
    print(f"catalogue: {commit} ({records} service records, {methods} method records)")
    if commit != recorded:
        warnings.warn(f"the catalogue moved since the known gaps were recorded: read {commit}, "
                      f"recorded against {recorded}", stacklevel=1)
    assert records and methods, (
        f"the catalogue at {live.SERVICE_DIR.relative_to(live.ROOT)} carries {records} service "
        f"records and {methods} method records; clone VHP4Safety/cloud into catalogue/"
    )
