"""Check docs/reference-tests.md against the reference tests that exist.

The page is written by hand from the tests and their golden files, so it drifts the moment a test is
added, renamed or removed. This fails with exit status 1 and names the difference, so a pull request
that changes the reference layer cannot quietly leave the page behind. It checks names only, not what
the page says about each test.

    python scripts/check_reference_doc.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "docs" / "reference-tests.md"
# The consistency tests live under tests/reference/metadata/ but are described in the deliverable's
# section 10, not on this page; it summarises them in one row.
CONSISTENCY = ("test_consistency_",)


def tests_on_disk() -> set[str]:
    """Distinct reference test names. Fewer than the 131 definitions the deliverable counts: a few
    names (test_the_deployed_version_is_the_recorded_one and the like) are defined once per service."""
    found = set()
    for path in sorted((ROOT / "tests" / "reference").rglob("test_*.py")):
        if path.name.startswith(CONSISTENCY):
            continue
        found |= set(re.findall(r"^def (test_\w+)", path.read_text(), re.M))
    return found


def main() -> int:
    if not PAGE.exists():
        print(f"{PAGE.relative_to(ROOT)} is missing", file=sys.stderr)
        return 1
    page = PAGE.read_text()
    disk = tests_on_disk()
    missing = sorted(t for t in disk if t not in page)
    # Module names (test_robot.py) and bare module references are prose, not test functions.
    modules = {path.stem for path in (ROOT / "tests").rglob("test_*.py")}
    named = set(re.findall(r"\btest_\w+", page)) - modules
    gone = sorted(t for t in named if t not in disk)
    for name in missing:
        print(f"not on the page: {name}", file=sys.stderr)
    for name in gone:
        print(f"on the page but not in the suite: {name}", file=sys.stderr)
    if not missing and not gone:
        print(f"{len(disk)} distinct reference test names, all on the page")
    return 1 if missing or gone else 0


if __name__ == "__main__":
    sys.exit(main())
