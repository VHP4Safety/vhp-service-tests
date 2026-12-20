"""Tests of scripts/summarise.py, on a made-up JUnit report. No network.

Not collected with the service tests (pytest.ini collects tests/ only); run it explicitly:

    python -m pytest -p no:cacheprovider scripts/test_summarise.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest  # noqa: E402

import summarise  # noqa: E402

SERVICES = {
    "services": [
        {"id": "qsprpred", "name": "QSPRpred", "scope": "full", "developed_by_vhp": True},
        {"id": "mct8-dock", "name": "MCT8 docking", "scope": "full", "developed_by_vhp": True},
        {"id": "llemy", "name": "Llemy", "scope": "full", "developed_by_vhp": True},
        {"id": "toxtemp_assistant", "name": "ToxTemp", "scope": "full", "developed_by_vhp": True},
        {"id": "molaopanalyser", "name": "molAOP Analyser", "scope": "full", "developed_by_vhp": True},
        {"id": "molaopbuilder", "name": "molAOP Builder", "scope": "full", "developed_by_vhp": True},
        {"id": "cdkdepict", "name": "CDK Depict", "scope": "full", "developed_by_vhp": False},
        {"id": "google", "name": "Google", "scope": "link-check", "developed_by_vhp": False},
    ],
    "problems": [],
}


def case(classname, name, child=""):
    return f'<testcase classname="{classname}" name="{name}" time="0.1">{child}</testcase>'


FAIL = '<failure message="AssertionError: boom">trace</failure>'
ERROR = '<error message="failed on setup with &quot;ConnectError&quot;">trace</error>'
XFAIL = '<skipped type="pytest.xfail" message="known gap" />'
SKIP = '<skipped type="pytest.skip" message="no OpenAPI document configured">x</skipped>'

RUN_A = [
    case("tests.contract.test_openapi", "test_openapi_document_is_valid[qsprpred]"),
    case("tests.contract.test_openapi", "test_openapi_document_is_valid[mct8-dock]", SKIP),
    case("tests.contract.test_openapi", "test_api_is_declared[mct8-dock]"),
    case("tests.metadata.test_catalogue_fields", "test_has_doi[mct8-dock]", FAIL),
    case("tests.metadata.test_catalogue_fields", "test_has_doi[cdkdepict]", SKIP),
    case("tests.metadata.test_catalogue_fields", "test_link_still_resolves[google]"),
    case("tests.reference.models.test_qsprpred", "test_models_endpoint_lists_the_recorded_models"),
    case("tests.reference.models.test_mct8_dock", "test_receptor_is_unchanged", ERROR),
    case("tests.reference.metadata.test_interface_only_services",
         "test_llemy_page_title_is_still_the_framework_default", XFAIL),
    case("tests.reference.metadata.test_interface_only_services",
         "test_toxtemp_landing_page_describes_the_tool"),
    case("tests.reference.molaop.test_molaop_analyser", "test_health_reports_the_recorded_version"),
    case("tests.reference.metadata.test_consistency_documentation",
         "test_catalogue_still_carries_the_recorded_doi[qsprpred]", XFAIL),
    case("tests.reference.metadata.test_consistency_documentation",
         "test_every_vhp_service_has_a_citation_file", XFAIL),
    case("", "tests.reference.models.test_gone", '<error message="collection failure">x</error>'),
]


# A small checkout of reference modules, in the three shapes the real ones take, so that these tests
# do not depend on the modules of the live suite.
MODULES = {
    "tests/reference/models/test_qsprpred.py": '''
SERVICE = "qsprpred"
CONFIG = service_config(SERVICE)["reference"]
def test_models_endpoint_lists_the_recorded_models(http):
    golden = load_golden(SERVICE, "models.json")
''',
    "tests/reference/models/test_mct8_dock.py": '''
SERVICE = "mct8-dock"
def test_receptor_is_unchanged(http):
    pass
''',
    "tests/reference/metadata/test_interface_only_services.py": '''
LLEMY = service_config("llemy")["reference"]
LLEMY_GOLDEN = load_golden("llemy", "served_app.json")
def test_llemy_page_title_is_still_the_framework_default(http):
    http.get(LLEMY["page"])
TOXTEMP = service_config("toxtemp_assistant")["reference"]
@pytest.fixture(scope="module")
def toxtemp_page(http):
    return http.get(TOXTEMP["page"])
def test_toxtemp_landing_page_describes_the_tool(toxtemp_page):
    assert toxtemp_page
def test_both(http):
    return LLEMY, TOXTEMP
''',
    "tests/reference/molaop/test_molaop_analyser.py": '''
SERVICE = "molaopanalyser"
CONFIG = service_config(SERVICE)
BUILDER_API = service_config("molaopbuilder")["reference"]["api_base"]
def test_health_reports_the_recorded_version(http):
    http.get(BUILDER_API)
''',
    "tests/reference/metadata/test_consistency_documentation.py": '''
CFG = service_config("consistency")
def test_catalogue_still_carries_the_recorded_doi(service_id):
    pass
def test_every_vhp_service_has_a_citation_file():
    pass
''',
}


@pytest.fixture
def checkout(tmp_path):
    root = tmp_path / "checkout"
    for rel, source in MODULES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source)
    return root


def write_run(folder: Path, cases: list[str]) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    xml = ('<?xml version="1.0" encoding="utf-8"?><testsuites name="pytest tests">'
           '<testsuite name="pytest" timestamp="2026-12-20T10:00:00" hostname="some-laptop" time="12.0">'
           + "".join(cases) + "</testsuite></testsuites>")
    (folder / "junit.xml").write_text(xml)
    (folder / "services.generated.json").write_text(json.dumps(SERVICES))
    return folder


def run_summary(tmp_path, root, cases=RUN_A, name="a"):
    folder = write_run(tmp_path / name, cases)
    return summarise.summarise(folder / "junit.xml", folder / "services.generated.json", root=root)


def rows(summary):
    return {r["service"]: r for r in summary["services"]}


def test_populations_come_from_the_service_list(tmp_path, checkout):
    s = run_summary(tmp_path, checkout)
    assert s["populations"]["full_scope_count"] == 7
    assert s["populations"]["developed_by_vhp_count"] == 6
    assert s["populations"]["hosted_third_party"] == ["cdkdepict"]
    assert len(s["services"]) == 7


def test_cells_follow_the_aggregation_rule(tmp_path, checkout):
    r = rows(run_summary(tmp_path, checkout))
    assert r["qsprpred"]["cells"] == {"contract": "pass", "metadata": "-", "consistency": "xfail",
                                      "reference": "pass"}
    # a failure beats a pass; an error counts as a failure; a skip alone is "not applicable"
    assert r["mct8-dock"]["cells"]["contract"] == "pass"
    assert r["mct8-dock"]["cells"]["metadata"] == "fail"
    assert r["mct8-dock"]["cells"]["reference"] == "fail"
    assert r["mct8-dock"]["counts"]["reference"]["errors"] == 1
    assert r["cdkdepict"]["cells"]["metadata"] == "skip"
    assert r["llemy"]["cells"]["reference"] == "xfail"


def test_reference_tests_are_placed_through_their_module(tmp_path, checkout):
    r = rows(run_summary(tmp_path, checkout))
    # one module covering four services: each test goes to the service its own code names
    assert r["toxtemp_assistant"]["cells"]["reference"] == "pass"
    # the Analyser module also reads the Builder's URL; its SERVICE constant decides
    assert r["molaopanalyser"]["cells"]["reference"] == "pass"
    assert r["molaopbuilder"]["cells"]["reference"] == "-"


def test_what_cannot_be_placed_is_listed_not_guessed(tmp_path, checkout):
    s = run_summary(tmp_path, checkout)
    reasons = {u["test"]: u["reason"] for u in s["unmapped"]}
    assert "platform-level" in reasons[
        "tests/reference/metadata/test_consistency_documentation.py::test_every_vhp_service_has_a_citation_file"]
    assert "not in this checkout" in reasons["tests/reference/models/test_gone.py::<collection>"]
    assert s["outside_full_scope"]["google"]["passed"] == 1


def test_totals_count_every_testcase_once(tmp_path, checkout):
    s = run_summary(tmp_path, checkout)
    overall = s["totals"]["overall"]
    assert overall["total"] == len(RUN_A)
    assert (overall["passed"], overall["failed"], overall["errors"], overall["xfailed"], overall["skipped"]) == (
        6, 1, 2, 3, 2)
    layers = [k for k in s["totals"] if k != "overall"]
    assert sum(s["totals"][k]["total"] for k in layers) == overall["total"]
    assert "mct8-dock" not in s["services_without_failing_layer"]
    assert "qsprpred" in s["services_without_failing_layer"]


def test_the_published_summary_carries_no_host_name_or_absolute_path(tmp_path, checkout):
    s = run_summary(tmp_path, checkout)
    text = json.dumps(s) + summarise.render_md(s)
    assert "some-laptop" not in text
    assert str(tmp_path) not in text


def test_hyphenated_ids_in_stacked_parameters():
    known = {"mct8-dock", "aop-builder", "aopwiki"}
    assert summarise._param_service("test_x[mct8-dock]", known) == "mct8-dock"
    assert summarise._param_service("test_x[aop-builder-https://example.org]", known) == "aop-builder"
    assert summarise._param_service("test_x[WP4945]", known) is None


def test_derived_mapping_of_the_three_module_shapes(checkout):
    known = {s["id"] for s in SERVICES["services"]}
    mapping = summarise.derive_mapping(known, checkout)
    assert mapping["tests/reference/molaop/test_molaop_analyser.py"]["service"] == "molaopanalyser"
    shared = mapping["tests/reference/metadata/test_interface_only_services.py"]
    assert shared["service"] is None
    assert shared["functions"]["test_toxtemp_landing_page_describes_the_tool"] == ["toxtemp_assistant"]
    assert shared["functions"]["test_both"] == ["llemy", "toxtemp_assistant"]


def test_a_test_touching_several_services_is_unmapped(tmp_path, checkout):
    s = run_summary(tmp_path, checkout, cases=[case(
        "tests.reference.metadata.test_interface_only_services", "test_both")])
    assert s["unmapped"][0]["reason"] == "covers several services: llemy, toxtemp_assistant"


def test_two_runs_are_compared_per_service(tmp_path, checkout):
    fixed = [c.replace(FAIL, "") if "test_has_doi[mct8-dock]" in c else c for c in RUN_A]
    fixed = [c.replace(ERROR, "") if "test_receptor_is_unchanged" in c else c for c in fixed]
    write_run(tmp_path / "a", RUN_A)
    write_run(tmp_path / "b", fixed)
    a = summarise.load_run(str(tmp_path / "a"), root=checkout)
    b = summarise.load_run(str(tmp_path / "b"), root=checkout)
    report = summarise.compare(a, b, "baseline", "re-run")
    assert "**mct8-dock**: metadata fail -> pass; reference fail -> pass" in report
    assert "`test_has_doi[mct8-dock]` failed -> passed" in report
    assert "qsprpred" not in report.split("## Per service")[1]


def test_command_line_writes_both_files(tmp_path):
    folder = write_run(tmp_path / "run", RUN_A)
    out = tmp_path / "out"
    assert summarise.main([str(folder), "--out", str(out)]) == 0
    assert json.loads((out / "summary.json").read_text())["populations"]["full_scope_count"] == 7
    assert "| mct8-dock | yes | pass | fail |" in (out / "summary.md").read_text()
