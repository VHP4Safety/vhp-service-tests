"""Build the list of services under test from the VHP4Safety service catalogue.

The catalogue (github.com/VHP4Safety/cloud, docs/service/*.json) is the single source of truth
for which services exist. This script reads it and writes services.generated.json, marking each
entry as in scope (developed in VHP4Safety, or hosted on VHP4Safety/BiGCaT infrastructure) or as
link-check only (third-party tools listed in the catalogue).

It also records which state of the catalogue the list was built from, and the size of each
population, so that a count quoted from a run can be traced to the catalogue it was taken against:

- the catalogue commit, when the catalogue is a clean git clone of its own; otherwise a sha256
  digest over the record files, which identifies the same state without git. A clone with
  uncommitted changes under docs/ is not at its commit, so it is pinned by the digest, with the
  commit it started from recorded as base_commit and the changed paths listed;
- in_scope (developed_by_vhp + hosted_only), developed_by_vhp, hosted_only and link_check.

Usage:
    python scripts/build_service_list.py --catalogue path/to/cloud/docs/service
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

# Hosts run by the project or its partners. A service on one of these is tested even if the
# catalogue does not mark it as developed in VHP4Safety (e.g. CDKDepict, cplogd, Flame).
HOSTED = re.compile(r"(^|\.)(vhp4safety\.nl|bigcat-bioinformatics\.org|r-odaf\.nl|wikipathways\.org)$")


def first_instance(record: dict) -> dict:
    inst = record.get("instance") or {}
    if isinstance(inst, list):
        inst = inst[0] if inst else {}
    return inst if isinstance(inst, dict) else {}


def contact(record: dict) -> dict:
    prov = record.get("provider")
    if isinstance(prov, dict):
        c = prov.get("contact", prov)
        return c if isinstance(c, dict) else {}
    return {}


def summarise(record: dict) -> dict:
    inst = first_instance(record)
    url = inst.get("url") or record.get("url") or ""
    host = urlparse(url).hostname or ""
    dev = str(record.get("developed-by-VHP", "")).strip().lower() == "true"
    hosted = bool(HOSTED.search(host))
    return {
        "id": record["id"],
        "name": record.get("service", record["id"]),
        "url": url,
        "host": host,
        "instance_type": inst.get("type", ""),
        "version": str(inst.get("version") or "").strip(),
        "license": inst.get("license") or record.get("license", ""),
        "doi": record.get("doi", ""),
        "partner": contact(record).get("vhp-partner", ""),
        "developed_by_vhp": dev,
        "hosted_by_vhp": hosted,
        "scope": "full" if (dev or hosted) else "link-check",
    }


def _git(root: Path, *args: str) -> str | None:
    try:
        out = subprocess.run(
            ["git", "-C", str(root), *args], capture_output=True, text=True, check=True, timeout=30
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None


def _uncommitted(root: Path) -> list[str] | None:
    """Paths under docs/ that differ from the checked-out commit (modified, staged, deleted or
    untracked), or None if git could not tell, which is then treated as not clean."""
    try:
        out = subprocess.run(
            ["git", "-C", str(root), "status", "--porcelain", "--untracked-files=all", "--", "docs"],
            capture_output=True, text=True, check=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return sorted(line[3:] for line in out.stdout.splitlines() if line.strip())


def catalogue_root(service_dir: Path) -> Path:
    """The root of the catalogue checkout: two levels above docs/service, if laid out that way."""
    service_dir = service_dir.resolve()
    if service_dir.name == "service" and service_dir.parent.name == "docs":
        return service_dir.parent.parent
    return service_dir


def catalogue_state(service_dir: Path, record_files: list[Path]) -> dict:
    """Which state of the catalogue the records were read from.

    The commit is taken only if the catalogue root is itself the top of a git work tree. Without
    that check, a catalogue copied into this repository (or vendored without .git) would make git
    answer with this repository's commit, which says nothing about the catalogue.

    It is also taken only if the records match it: a clone with local edits or new files under
    docs/ would otherwise be quoted as a commit whose content it does not have. Such a state is
    pinned by the digest instead, and "commit" is left out so nothing can quote it by mistake.
    """
    root = catalogue_root(service_dir)
    state: dict = {"root": root.name, "records_dir": str(service_dir.resolve().relative_to(root))}
    toplevel = _git(root, "rev-parse", "--show-toplevel")
    is_clone = bool(toplevel) and Path(toplevel).resolve() == root
    changed = _uncommitted(root) if is_clone else []
    dirty = changed is None or bool(changed)
    if is_clone and not dirty:
        state["commit"] = _git(root, "rev-parse", "HEAD")
        state["commit_date"] = _git(root, "log", "-1", "--format=%cI")
        state["pinned_by"] = "git"
    else:
        digest = hashlib.sha256()
        for path in sorted(record_files, key=lambda p: p.name):
            digest.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
        state["sha256"] = digest.hexdigest()
        state["pinned_by"] = "sha256 of the record files"
        if dirty:
            state["base_commit"] = _git(root, "rev-parse", "HEAD")
            state["base_commit_date"] = _git(root, "log", "-1", "--format=%cI")
            state["uncommitted"] = changed if changed is not None else ["(git status failed)"]
            state["pinned_by"] += " (uncommitted changes on top of base_commit)"
    methods = root / "docs" / "methods"
    if methods.is_dir():
        state["method_records"] = len(list(methods.glob("*.json")))
    return state


def population_counts(services: list[dict]) -> dict:
    full = [s for s in services if s["scope"] == "full"]
    developed = sum(s["developed_by_vhp"] for s in full)
    return {
        "total": len(services),
        "in_scope": len(full),
        "developed_by_vhp": developed,
        "hosted_only": len(full) - developed,
        "link_check": len(services) - len(full),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--catalogue", required=True, type=Path, help="directory with the service JSON files")
    ap.add_argument("--out", default=Path("services.generated.json"), type=Path)
    args = ap.parse_args(argv)

    services, problems = [], []
    record_files = sorted(args.catalogue.glob("*.json"))
    for path in record_files:
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            problems.append(f"{path.name}: invalid JSON ({exc})")
            continue
        if not isinstance(record, dict) or not record.get("id"):
            problems.append(f"{path.name}: no id")
            continue
        services.append(summarise(record) | {"source_file": path.name})

    counts = population_counts(services)
    catalogue = catalogue_state(args.catalogue, record_files) | {"service_records": len(services)}
    document = {"catalogue": catalogue, "counts": counts, "services": services, "problems": problems}
    # Written to a temporary file and renamed, so a test session reading the list never sees half
    # of it.
    tmp = args.out.with_name(f".{args.out.name}.tmp")
    tmp.write_text(json.dumps(document, indent=2) + "\n")
    tmp.replace(args.out)
    pin = catalogue.get("commit") or f"sha256:{catalogue.get('sha256', '')[:12]}"
    if catalogue.get("uncommitted"):
        print(
            f"  warning: the catalogue has uncommitted changes on top of {catalogue.get('base_commit')}: "
            + ", ".join(catalogue["uncommitted"]),
            file=sys.stderr,
        )
    print(
        f"catalogue {pin}: {counts['total']} services, {counts['in_scope']} in scope "
        f"({counts['developed_by_vhp']} developed in the project, {counts['hosted_only']} hosted only), "
        f"{counts['link_check']} link-check only"
    )
    for p in problems:
        print(f"  catalogue problem: {p}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
