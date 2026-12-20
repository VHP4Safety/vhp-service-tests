"""Make a run folder safe to commit: no local paths, no machine name.

pytest writes the machine's hostname into junit.xml and the absolute path of each test file into
skip reasons. Before a run is kept as results/baseline-<date>/ (or any run folder is committed),
this rewrites the repository root to a relative path, blanks the hostname attribute, and then
refuses, with exit status 1, if an absolute home path is still left in any file.

    python scripts/scrub_run.py results/baseline-2027-01-15
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOME_PATH = re.compile(r"(/home/|/Users/|[A-Z]:\\\\Users\\\\)[^\s\"'<>]*")


def scrub(folder: Path) -> list[str]:
    left = []
    root = str(ROOT) + "/"
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        try:
            text = path.read_text()
        except UnicodeDecodeError:
            continue
        new = text.replace(root, "").replace(str(ROOT), ".")
        if path.suffix == ".xml":
            new = re.sub(r'hostname="[^"]*"', 'hostname=""', new)
        if new != text:
            path.write_text(new)
        left += [f"{path}: {m.group(0)}" for m in HOME_PATH.finditer(new)]
    return left


def main(argv: list[str]) -> int:
    if len(argv) != 2 or not Path(argv[1]).is_dir():
        print(__doc__.strip(), file=sys.stderr)
        return 2
    left = scrub(Path(argv[1]))
    for line in left[:20]:
        print("still holds a local path:", line, file=sys.stderr)
    return 1 if left else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
