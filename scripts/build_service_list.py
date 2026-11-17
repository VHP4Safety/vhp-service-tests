"""Build the list of services under test from the VHP4Safety service catalogue.

The catalogue (github.com/VHP4Safety/cloud, docs/service/*.json) is the single source of truth
for which services exist. This script reads it and writes services.generated.json, marking each
entry as in scope (developed in VHP4Safety, or hosted on VHP4Safety/BiGCaT infrastructure) or as
link-check only (third-party tools listed in the catalogue).

Usage:
    python scripts/build_service_list.py --catalogue path/to/cloud/docs/service
"""

from __future__ import annotations

import argparse
import json
import re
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
        "license": inst.get("license") or record.get("license", ""),
        "doi": record.get("doi", ""),
        "partner": contact(record).get("vhp-partner", ""),
        "developed_by_vhp": dev,
        "hosted_by_vhp": hosted,
        "scope": "full" if (dev or hosted) else "link-check",
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--catalogue", required=True, type=Path, help="directory with the service JSON files")
    ap.add_argument("--out", default=Path("services.generated.json"), type=Path)
    args = ap.parse_args(argv)

    services, problems = [], []
    for path in sorted(args.catalogue.glob("*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            problems.append(f"{path.name}: invalid JSON ({exc})")
            continue
        if not isinstance(record, dict) or not record.get("id"):
            problems.append(f"{path.name}: no id")
            continue
        services.append(summarise(record) | {"source_file": path.name})

    args.out.write_text(json.dumps({"services": services, "problems": problems}, indent=2) + "\n")
    full = sum(s["scope"] == "full" for s in services)
    print(f"{len(services)} services, {full} in full scope, {len(services) - full} link-check only")
    for p in problems:
        print(f"  catalogue problem: {p}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
