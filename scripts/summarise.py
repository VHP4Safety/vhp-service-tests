"""Turn one run of the suite into per-service results, and compare two runs.

Usage:

    python scripts/summarise.py                         # results/junit.xml -> results/summary.{json,md}
    python scripts/summarise.py RUN [--out DIR]         # RUN is a junit.xml, or a folder holding one
    python scripts/summarise.py RUN_A RUN_B             # per-service changes between two runs
    python scripts/summarise.py --show-mapping          # which reference module tests which service

A run folder holds ``junit.xml`` (``pytest --junitxml``) and, when they were kept with it,
``services.generated.json`` and ``live-counts.json``. Files kept with the run win over the ones in
the repository, so an old run is summarised against the catalogue it was run against.

What comes out is the table the deliverable prints (D1.3.3, Appendix A and section 10): one row per
service in full scope, one column per layer, each cell aggregated from the tests of that layer that
belong to that service:

    fail   if any test failed or errored
    xfail  else, if any test is an expected failure (a known, recorded gap)
    pass   else, if any test passed
    skip   else, if every test was skipped (not applicable to this service)
    -      no test of this layer belongs to the service

The last value is not a test outcome: it separates "not tested" from "tested and not applicable",
which the deliverable has to tell apart when it says how many services a layer covers.

The two populations are read from services.generated.json at run time and never from a golden
file: services in full scope (contract and reference tests) and, among them, the ones developed by
the project (documentation criteria). Both counts head the summary.

A test is matched to a service as follows. Contract and metadata tests are parametrised by service,
so the parameter id names it. Consistency tests (tests/reference/metadata/test_consistency_*) name
a service only when parametrised by one; the others check the platform as a whole and are listed as
unmapped with that reason. Reference tests are matched through their module, by reading its source:
the ``SERVICE = "<id>"`` constant where a module has one, otherwise the catalogue ids passed to
``service_config``, ``load_golden`` and ``golden_path`` in the test function, the fixtures it uses
and the module-level names it reads. A test that leads to several services, or to none, is listed
as unmapped rather than guessed. ``--show-mapping`` prints what was derived.

One limit of the input: pytest's JUnit report writes a non-strict XPASS as a pass. XPASS is only
counted where the report says so (a strict XPASS, or an ``xpassed`` property on the testcase).
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

LAYERS = ("contract", "metadata", "consistency", "reference")
OUTCOMES = ("passed", "failed", "errors", "xfailed", "xpassed", "skipped")

# Where each layer lives. A test module under tests/reference/ is a consistency check when its file
# name starts with CONSISTENCY_PREFIX (they check the catalogue against the case pages and the
# source repositories, not what one service returns); every other module there is a reference test.
LAYER_DIRS = {
    "tests/contract/": "contract",
    "tests/metadata/": "metadata",
    "tests/reference/": "reference",
}
CONSISTENCY_PREFIX = "test_consistency_"

# Helpers whose first argument is a catalogue id; used to read which service a reference test is for.
SERVICE_CALLS = {"service_config", "load_golden", "golden_path"}


# ---------------------------------------------------------------------------- populations


def _display(path: Path) -> str:
    """A path as it may appear in a published summary: relative to the repository, or the bare
    file name, never an absolute path of the machine the run was summarised on."""
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.name


def load_populations(path: Path) -> dict:
    """The two populations the deliverable reports, from services.generated.json."""
    data = json.loads(path.read_text())
    services = data["services"]
    full = [s for s in services if s.get("scope") == "full"]
    developed = [s for s in full if s.get("developed_by_vhp")]
    hosted_only = [s for s in full if not s.get("developed_by_vhp")]
    return {
        "source": _display(path),
        "catalogue_services": len(services),
        "full_scope": sorted(s["id"] for s in full),
        "developed_by_vhp": sorted(s["id"] for s in developed),
        "hosted_third_party": sorted(s["id"] for s in hosted_only),
        "link_check": sorted(s["id"] for s in services if s.get("scope") != "full"),
        "names": {s["id"]: s.get("name", s["id"]) for s in services},
    }


# ---------------------------------------------------------------------------- module -> service


def _call_name(node: ast.Call) -> str | None:
    func = node.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def _services_in(node: ast.AST, known: set[str], names: dict[str, set[str]]) -> set[str]:
    """Catalogue ids a piece of code points at: literal ids passed to the service helpers, and
    module-level names already resolved to services."""
    found: set[str] = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call) and _call_name(sub) in SERVICE_CALLS and sub.args:
            first = sub.args[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str) and first.value in known:
                found.add(first.value)
        elif isinstance(sub, ast.Name) and sub.id in names:
            found |= names[sub.id]
    return found


def _is_fixture(func: ast.FunctionDef) -> bool:
    for dec in func.decorator_list:
        target = dec.func if isinstance(dec, ast.Call) else dec
        if isinstance(target, ast.Attribute) and target.attr == "fixture":
            return True
        if isinstance(target, ast.Name) and target.id == "fixture":
            return True
    return False


def derive_module_map(path: Path, known: set[str]) -> dict:
    """Read one test module and work out which service each of its tests is about.

    Returns ``{"service": <id or None>, "module_services": [...], "functions": {name: [...]}}``:
    ``service`` is set when the module declares ``SERVICE = "<id>"`` and so belongs to one service
    whatever its tests touch on the side (the molAOP Analyser module reads the Builder's URL, for
    instance); ``functions`` lists, per test function, the services its code leads to.
    """
    tree = ast.parse(path.read_text(), filename=str(path))
    names: dict[str, set[str]] = {}
    declared = None
    for stmt in tree.body:
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
            value = stmt.value
            if value is None:
                continue
            found = _services_in(value, known, names)
            if isinstance(value, ast.Constant) and isinstance(value.value, str) and value.value in known:
                found.add(value.value)
            for target in targets:
                if isinstance(target, ast.Name):
                    names[target.id] = found
                    if target.id == "SERVICE" and len(found) == 1:
                        declared = next(iter(found))

    funcs = [s for s in tree.body if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef))]
    for cls in (s for s in tree.body if isinstance(s, ast.ClassDef)):
        funcs += [s for s in cls.body if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef))]

    direct = {f.name: _services_in(f, known, names) for f in funcs}
    params = {f.name: [a.arg for a in f.args.args] for f in funcs}
    fixtures = {f.name for f in funcs if _is_fixture(f)}

    def resolve(name: str, seen: frozenset = frozenset()) -> set[str]:
        out = set(direct.get(name, set()))
        for arg in params.get(name, []):
            if arg in fixtures and arg not in seen:
                out |= resolve(arg, seen | {name})
        return out

    functions = {f.name: sorted(resolve(f.name)) for f in funcs if f.name.startswith("test")}
    module_services = sorted(set().union(*names.values(), *direct.values()) if (names or direct) else set())
    return {"service": declared, "module_services": module_services, "functions": functions}


def derive_mapping(known: set[str], root: Path = ROOT) -> dict[str, dict]:
    """The derived mapping for every module under tests/reference/, keyed by repository path."""
    out = {}
    for path in sorted((root / "tests" / "reference").rglob("test_*.py")):
        out[path.relative_to(root).as_posix()] = derive_module_map(path, known)
    return out


# ---------------------------------------------------------------------------- reading the run


def _module_of(classname: str, name: str) -> tuple[str, str]:
    """Repository path of the test module, and the test name, from a JUnit testcase.

    pytest writes the node id's path with slashes turned into dots and ``.py`` dropped, followed by
    any class name. Directories in this repository never start with ``test_``, so the last part
    that does is the module. A collection error has an empty classname and the module in ``name``.
    """
    if not classname and "." in name:
        classname, name = name, "<collection>"
    parts = classname.split(".")
    idx = max((i for i, p in enumerate(parts) if p.startswith("test_")), default=len(parts) - 1)
    return "/".join(parts[: idx + 1]) + ".py", name


def _layer_of(module: str) -> str | None:
    for prefix, layer in LAYER_DIRS.items():
        if module.startswith(prefix):
            if layer == "reference" and Path(module).name.startswith(CONSISTENCY_PREFIX):
                return "consistency"
            return layer
    return None


def _param_service(name: str, known: set[str]) -> str | None:
    """The catalogue id inside a test's parameter brackets, if there is one."""
    if "[" not in name or not name.endswith("]"):
        return None
    param = name[name.index("[") + 1 : -1]
    if param in known:
        return param
    # Several stacked parameters are joined with '-', and some ids contain '-' themselves.
    hits = [sid for sid in known if param.startswith(sid + "-") or param.endswith("-" + sid)
            or f"-{sid}-" in param]
    return max(hits, key=len) if hits else None


def _outcome(case: ET.Element) -> tuple[str, str]:
    """Outcome of one testcase and a one-line message (empty for a pass)."""
    for prop in case.iter("property"):
        if prop.get("name") == "xpassed" or (prop.get("name") == "outcome" and prop.get("value") == "xpassed"):
            return "xpassed", ""
    error = case.find("error")
    if error is not None:
        return "errors", (error.get("message") or "")
    failure = case.find("failure")
    if failure is not None:
        message = failure.get("message") or ""
        return "failed", message
    skipped = case.find("skipped")
    if skipped is not None:
        message = skipped.get("message") or ""
        if skipped.get("type") == "pytest.xfail":
            return "xfailed", message
        if message.startswith("xfail-marked test passes unexpectedly"):
            return "xpassed", message
        return "skipped", message
    return "passed", ""


def _short(message: str, limit: int = 200) -> str:
    line = message.strip().splitlines()[0] if message.strip() else ""
    return line if len(line) <= limit else line[: limit - 1] + "…"


def read_junit(path: Path) -> tuple[list[dict], dict]:
    root = ET.parse(path).getroot()
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    # The host name pytest records is left out: the summary is published with the repository.
    meta = {
        "junit": _display(path),
        "timestamp": next((s.get("timestamp") for s in suites if s.get("timestamp")), None),
        "duration_seconds": round(sum(float(s.get("time") or 0) for s in suites), 1),
    }
    cases = []
    for case in root.iter("testcase"):
        module, name = _module_of(case.get("classname") or "", case.get("name") or "")
        outcome, message = _outcome(case)
        cases.append({"module": module, "name": name, "outcome": outcome, "message": _short(message)})
    return cases, meta


# ---------------------------------------------------------------------------- summarising


def _assign(case: dict, layer: str | None, known: set[str], mapping: dict) -> tuple[str | None, str]:
    """The service a testcase belongs to, or None and the reason it could not be placed."""
    if layer is None:
        return None, "outside the contract, metadata and reference layers"
    from_param = _param_service(case["name"], known)
    if from_param:
        return from_param, ""
    if layer in ("contract", "metadata"):
        return None, "not parametrised by a service"
    if layer == "consistency":
        return None, "platform-level consistency check; names no single service"
    entry = mapping.get(case["module"])
    if entry is None:
        return None, "module not in this checkout; cannot read which service it tests"
    if entry["service"]:
        return entry["service"], ""
    func = case["name"].split("[")[0]
    services = entry["functions"].get(func)
    if services is None:  # collection error, or a test generated under another name
        services = entry["module_services"]
    if not services:
        services = entry["module_services"]
    if len(services) == 1:
        return services[0], ""
    if not services:
        return None, "names no catalogue service"
    return None, "covers several services: " + ", ".join(services)


def aggregate(counts: Counter) -> str:
    """The cell value of one layer for one service (rule in the module docstring)."""
    if counts["failed"] or counts["errors"]:
        return "fail"
    if counts["xfailed"]:
        return "xfail"
    if counts["passed"] or counts["xpassed"]:
        return "pass"
    if counts["skipped"]:
        return "skip"
    return "-"


def _counts_dict(c: Counter) -> dict:
    return {k: c[k] for k in OUTCOMES} | {"total": sum(c[k] for k in OUTCOMES)}


def summarise(junit: Path, services_json: Path, live_counts: Path | None = None, root: Path = ROOT) -> dict:
    """Per-service results of one run. ``root`` is the checkout whose test modules are read to place
    the reference tests; it is the repository itself except in the script's own tests."""
    pops = load_populations(services_json)
    known = set(pops["names"])
    full = set(pops["full_scope"])
    mapping = derive_mapping(known, root)
    cases, meta = read_junit(junit)

    per_service: dict[str, dict[str, Counter]] = {sid: {l: Counter() for l in LAYERS} for sid in full}
    per_layer: dict[str, Counter] = {l: Counter() for l in LAYERS}
    per_layer["other"] = Counter()
    overall: Counter = Counter()
    outside: dict[str, Counter] = defaultdict(Counter)
    unmapped = []
    tests = []

    for case in cases:
        layer = _layer_of(case["module"])
        service, reason = _assign(case, layer, known, mapping)
        overall[case["outcome"]] += 1
        per_layer[layer or "other"][case["outcome"]] += 1
        test_id = f"{case['module']}::{case['name']}"
        record = {"test": test_id, "layer": layer, "service": service, "outcome": case["outcome"]}
        if case["outcome"] != "passed" and case["message"]:
            record["message"] = case["message"]
        tests.append(record)
        if service is None:
            unmapped.append(record | {"reason": reason})
        elif service in full and layer in LAYERS:
            per_service[service][layer][case["outcome"]] += 1
        else:
            outside[service][case["outcome"]] += 1

    rows = []
    for sid in sorted(full):
        layers = per_service[sid]
        total = sum((layers[l] for l in LAYERS), Counter())
        rows.append({
            "service": sid,
            "name": pops["names"].get(sid, sid),
            "developed_by_vhp": sid in pops["developed_by_vhp"],
            "cells": {l: aggregate(layers[l]) for l in LAYERS},
            "counts": {l: _counts_dict(layers[l]) for l in LAYERS} | {"all": _counts_dict(total)},
        })

    no_fail = [r["service"] for r in rows if "fail" not in r["cells"].values()]
    tested_no_fail = [r["service"] for r in rows
                      if "fail" not in r["cells"].values() and r["counts"]["all"]["total"] > 0]
    summary = {
        "run": meta,
        "populations": {k: v for k, v in pops.items() if k != "names"}
        | {"full_scope_count": len(pops["full_scope"]), "developed_by_vhp_count": len(pops["developed_by_vhp"])},
        "totals": {"overall": _counts_dict(overall)}
        | {l: _counts_dict(per_layer[l]) for l in (*LAYERS, "other") if l != "other" or per_layer[l]},
        "services_without_failing_layer": no_fail,
        "services_tested_without_failing_layer": tested_no_fail,
        "services": rows,
        "outside_full_scope": {sid: _counts_dict(c) for sid, c in sorted(outside.items())},
        "unmapped": unmapped,
        "tests": tests,
        "reference_module_map": mapping,
    }
    if live_counts and live_counts.exists():
        summary["live_counts"] = json.loads(live_counts.read_text())
    return summary


# ---------------------------------------------------------------------------- rendering

ABBREV = (("passed", "P"), ("failed", "F"), ("errors", "E"), ("xfailed", "X"), ("xpassed", "XP"), ("skipped", "S"))


def _short_counts(c: dict) -> str:
    return " ".join(f"{c[k]}{a}" for k, a in ABBREV if c.get(k)) or "0"


def render_md(s: dict) -> str:
    pops = s["populations"]
    run = s["run"]
    out = [
        "# Per-service results of one test run",
        "",
        f"Run: {run.get('timestamp') or 'unknown time'}, {run.get('duration_seconds', 0)} s."
        f" Input: `{run['junit']}`; services from `{pops['source']}`.",
        "",
        f"- Services in the catalogue: {pops['catalogue_services']}",
        f"- In full scope (contract and reference tests): **{pops['full_scope_count']}**",
        f"- Developed by the project (documentation criteria): **{pops['developed_by_vhp_count']}**"
        f"; the other {len(pops['hosted_third_party'])} in full scope are third-party tools hosted on"
        f" project infrastructure ({', '.join(pops['hosted_third_party'])})",
        f"- Link check only: {len(pops['link_check'])}",
        "",
        "## Totals",
        "",
        "| Layer | passed | failed | errors | xfailed | xpassed | skipped | total |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for layer, c in s["totals"].items():
        out.append(f"| {layer} | " + " | ".join(str(c[k]) for k in (*OUTCOMES, "total")) + " |")
    rows = s["services"]
    out += [
        "",
        f"Services in full scope with no failing layer: {len(s['services_without_failing_layer'])}"
        f" of {len(rows)}; of these, {len(s['services_tested_without_failing_layer'])} ran at least"
        " one test in this run.",
        "",
        "## Per service",
        "",
        "Cell: fail (a test failed or errored), xfail (known gap), pass, skip (not applicable),"
        " - (no test of this layer for the service in this run). Counts: P passed, F failed,"
        " E errors, X xfailed, XP xpassed, S skipped.",
        "",
        "| Service | Developed | Contract | Metadata | Consistency | Reference | Counts |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        cells = " | ".join(r["cells"][l] for l in LAYERS)
        dev = "yes" if r["developed_by_vhp"] else "hosted"
        out.append(f"| {r['service']} | {dev} | {cells} | {_short_counts(r['counts']['all'])} |")

    if s["unmapped"]:
        out += ["", "## Tests not placed on a service", ""]
        grouped: dict[tuple, Counter] = defaultdict(Counter)
        for u in s["unmapped"]:
            grouped[(u["test"].split("::")[0], u["reason"])][u["outcome"]] += 1
        out += ["| Module | Reason | Outcomes |", "| --- | --- | --- |"]
        for (module, reason), c in sorted(grouped.items()):
            out.append(f"| `{module}` | {reason} | {_short_counts(_counts_dict(c))} |")
    if s["outside_full_scope"]:
        total = sum((Counter(c) for c in s["outside_full_scope"].values()), Counter())
        out += ["", f"Tests of {len(s['outside_full_scope'])} services outside full scope (link check):"
                f" {_short_counts(dict(total))}."]
    if "live_counts" in s:
        out += ["", "## Live counts", "", "From `live-counts.json`, kept with this run.", ""]
        live = s["live_counts"]
        if isinstance(live, dict):
            for key, value in live.items():
                text = value if isinstance(value, (str, int, float)) else json.dumps(value, ensure_ascii=False)
                out.append(f"- {key}: `{text}`" if not isinstance(value, (int, float)) else f"- {key}: {value}")
        else:
            out.append(f"`{json.dumps(live, ensure_ascii=False)}`")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------- comparing two runs


def load_run(arg: str, services: str | None = None, root: Path = ROOT) -> dict:
    """A summary from a run folder, a summary.json, or a junit.xml (summarised on the fly)."""
    path = Path(arg)
    if path.is_dir():
        if (path / "summary.json").exists() and services is None:
            return json.loads((path / "summary.json").read_text())
        junit = path / "junit.xml"
    elif path.suffix == ".json":
        return json.loads(path.read_text())
    else:
        junit = path
    if not junit.exists():
        raise SystemExit(f"no junit.xml or summary.json in {arg}")
    folder = junit.parent
    svc = Path(services) if services else (
        folder / "services.generated.json" if (folder / "services.generated.json").exists()
        else ROOT / "services.generated.json")
    return summarise(junit, svc, folder / "live-counts.json", root)


def compare(a: dict, b: dict, label_a: str = "A", label_b: str = "B") -> str:
    """The per-service changes from run A to run B, as Markdown."""
    out = [f"# Changes from {label_a} to {label_b}", ""]
    out.append(f"Runs: {a['run'].get('timestamp')} -> {b['run'].get('timestamp')}")
    pa, pb = a["populations"], b["populations"]
    for key in ("full_scope", "developed_by_vhp"):
        if pa[key] != pb[key]:
            gone, new = sorted(set(pa[key]) - set(pb[key])), sorted(set(pb[key]) - set(pa[key]))
            out.append(f"- {key}: {len(pa[key])} -> {len(pb[key])}"
                       + (f"; left: {', '.join(gone)}" if gone else "") + (f"; joined: {', '.join(new)}" if new else ""))
    out += ["", "## Totals", "", "| Layer | " + " | ".join(OUTCOMES) + " |", "| --- |" + " ---: |" * len(OUTCOMES)]
    for layer in dict.fromkeys([*a["totals"], *b["totals"]]):
        ta, tb = a["totals"].get(layer, {}), b["totals"].get(layer, {})
        cells = []
        for k in OUTCOMES:
            x, y = ta.get(k, 0), tb.get(k, 0)
            cells.append(f"{x} -> {y}" if x != y else str(y))
        out.append(f"| {layer} | " + " | ".join(cells) + " |")
    out += ["", f"Services with no failing layer: {len(a['services_without_failing_layer'])} ->"
            f" {len(b['services_without_failing_layer'])}"]

    rows_a = {r["service"]: r for r in a["services"]}
    rows_b = {r["service"]: r for r in b["services"]}
    tests_a = {t["test"]: t for t in a.get("tests", [])}
    tests_b = {t["test"]: t for t in b.get("tests", [])}
    out += ["", "## Per service", ""]
    changed = 0
    for sid in sorted(set(rows_a) | set(rows_b)):
        ra, rb = rows_a.get(sid), rows_b.get(sid)
        if ra is None or rb is None:
            out.append(f"- **{sid}**: {'only in ' + label_b if ra is None else 'only in ' + label_a}")
            changed += 1
            continue
        moves = [f"{l} {ra['cells'][l]} -> {rb['cells'][l]}" for l in LAYERS if ra["cells"][l] != rb["cells"][l]]
        ca, cb = ra["counts"]["all"], rb["counts"]["all"]
        count_move = "" if ca == cb else f"counts {_short_counts(ca)} -> {_short_counts(cb)}"
        flips = sorted(
            f"`{t.split('::', 1)[1]}` {tests_a[t]['outcome'] if t in tests_a else 'absent'} -> "
            f"{tests_b[t]['outcome'] if t in tests_b else 'absent'}"
            for t in set(tests_a) | set(tests_b)
            if (tests_a.get(t) or tests_b.get(t))["service"] == sid
            and (tests_a.get(t, {}).get("outcome") != tests_b.get(t, {}).get("outcome"))
        )
        if moves or count_move or flips:
            changed += 1
            out.append(f"- **{sid}**: " + "; ".join(moves + ([count_move] if count_move else [])))
            out += [f"  - {f}" for f in flips]
    if not changed:
        out.append("No service changed.")
    ua = {(u["test"], u["outcome"]) for u in a["unmapped"]}
    ub = {(u["test"], u["outcome"]) for u in b["unmapped"]}
    if ua != ub:
        out += ["", "## Tests not placed on a service", ""]
        out += [f"- {t}: {o} (only in {label_a})" for t, o in sorted(ua - ub)]
        out += [f"- {t}: {o} (only in {label_b})" for t, o in sorted(ub - ua)]
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------- command line


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("runs", nargs="*", help="one run to summarise, or two to compare")
    parser.add_argument("--out", help="folder for summary.json and summary.md (default: the run's folder)")
    parser.add_argument("--services", help="services.generated.json to use instead of the one kept with the run")
    parser.add_argument("--show-mapping", action="store_true", help="print the derived reference-module mapping")
    args = parser.parse_args(argv)

    if args.show_mapping:
        pops = load_populations(Path(args.services) if args.services else ROOT / "services.generated.json")
        for module, entry in derive_mapping(set(pops["names"])).items():
            if entry["service"]:
                print(f"{module}: {entry['service']} (SERVICE constant)")
                continue
            print(f"{module}: module names {entry['module_services'] or 'no service'}")
            for func, services in entry["functions"].items():
                print(f"    {func}: {services or 'none'}")
        return 0

    if len(args.runs) == 2:
        a, b = (load_run(r, args.services) for r in args.runs)
        print(compare(a, b, Path(args.runs[0]).name, Path(args.runs[1]).name), end="")
        return 0
    if len(args.runs) > 2:
        parser.error("give one run to summarise or two to compare")

    run = Path(args.runs[0]) if args.runs else ROOT / "results"
    junit = run / "junit.xml" if run.is_dir() else run
    if not junit.exists():
        parser.error(f"no JUnit report at {junit}")
    folder = junit.parent
    services = Path(args.services) if args.services else (
        folder / "services.generated.json" if (folder / "services.generated.json").exists()
        else ROOT / "services.generated.json")
    summary = summarise(junit, services, folder / "live-counts.json")
    out = Path(args.out) if args.out else folder
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
    (out / "summary.md").write_text(render_md(summary))
    print(f"wrote {out / 'summary.json'} and {out / 'summary.md'}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
