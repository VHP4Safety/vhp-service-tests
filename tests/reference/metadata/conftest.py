"""Session fixtures for the consistency layer: each live source is asked once per run.

The documentation criteria and the case-page crosswalk are computed here, over the whole
population, before any test reads them, so that every per-service test can quote the live count
over its denominator and the counts are written to results/live-counts.json even when the run is
narrowed to one test.
"""

from __future__ import annotations

import pytest

import consistency_live as live
from vhptests import record_live_count


@pytest.fixture(scope="session")
def documentation(http):
    """The live state of every documentation criterion, for every project-developed service."""
    rows = live.documentation_rows(http)
    commit = live.catalogue_commit()
    results = {name: {sid: live.criterion(row, name) for sid, row in rows.items()}
               for name in live.CRITERIA}
    # The tutorial count rests on two weaker kinds of evidence as well as a page that loads: a
    # page that refuses automated clients, and training material listed in TeSS. Which services
    # pass on each alone is written down, so a report can qualify the figure.
    tutorial_basis = {
        "met_on_a_refusing_page_only": sorted(
            sid for sid, row in rows.items() if row["tutorial"]["loads"]
            and set(row["tutorial"]["loads"]) <= set(row["tutorial"]["refused"])),
        "met_on_tess_only": sorted(
            sid for sid, row in rows.items() if not row["tutorial"]["loads"]
            and results["tutorial_page"][sid][0]),
    }
    for name, outcome in results.items():
        record_live_count(
            f"consistency.documentation.{name}",
            sum(1 for met, _ in outcome.values() if met),
            len(rows),
            {
                "criterion": live.CRITERIA[name],
                "population": "developed_by_vhp in services.generated.json",
                "missing": {sid: why for sid, (met, why) in sorted(outcome.items()) if met is False},
                "not_checked": {sid: why for sid, (met, why) in sorted(outcome.items())
                                if met is None},
                "catalogue": commit,
            } | (tutorial_basis if name == "tutorial_page" else {}),
        )
    return {"rows": rows, "results": results, "catalogue": commit}


@pytest.fixture(scope="session")
def crosswalk(http):
    """The catalogue against the three case pages, as both stand now."""
    x = live.crosswalk(http)
    nodes, records = x["tool_nodes"], len(x["record_ids"])
    named = records - len(x["not_on_a_case_page"])
    where = {"catalogue": x["catalogue_commit"], "case_tool_nodes": x["case_tool_node_counts"]}

    def items(key):
        return [live.item_key(o) for o in x[key]]

    record_live_count("consistency.case_pages.orphans", len(x["orphans"]), nodes,
                      where | {"what": "tool nodes on a case page with no catalogue record of "
                                       "any kind", "items": items("orphans")})
    record_live_count("consistency.case_pages.placeholders", len(x["placeholders"]), nodes,
                      where | {"what": "template placeholder nodes shown on a case page",
                               "items": items("placeholders")})
    record_live_count("consistency.case_pages.named_without_id", len(x["named_without_id"]), nodes,
                      where | {"what": "catalogued services named on a case page without their "
                                       "catalogue id",
                               "items": {live.item_key(o): o["catalogue_id"]
                                         for o in x["named_without_id"]}})
    record_live_count("consistency.case_pages.resolved_as_method", len(x["resolved_as_method"]),
                      nodes, where | {"what": "tool nodes carrying the id of an assay or method "
                                              "record (catalogued, not a gap)",
                                      "items": items("resolved_as_method")})
    record_live_count("consistency.case_pages.records_named_on_a_case_page", named, records,
                      where | {"what": "catalogue service records named on at least one case page",
                               "not_named_claiming_no_case": sorted(
                                   s for s, v in x["not_on_a_case_page"].items() if not v["claims"]),
                               "not_named_claiming_a_case": sorted(
                                   s for s, v in x["not_on_a_case_page"].items() if v["claims"])})
    record_live_count("consistency.case_pages.flag_mismatches", len(x["flag_mismatch"]), named,
                      where | {"what": "records named on a case page whose regulatory-question "
                                       "flags disagree with the pages that name them",
                               "items": x["flag_mismatch"]})
    return x
