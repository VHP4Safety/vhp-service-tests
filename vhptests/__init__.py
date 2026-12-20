"""Shared helpers for the VHP4Safety service tests."""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import httpx
import yaml

try:  # POSIX only; on other systems the live-count file is written without a lock.
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None

ROOT = Path(__file__).resolve().parent.parent
USER_AGENT = "vhp-service-tests (+https://github.com/VHP4Safety/vhp-service-tests)"
CONNECT_TIMEOUT = 10.0
DEFAULT_TIMEOUT = 30.0
TIMEOUT = httpx.Timeout(DEFAULT_TIMEOUT, connect=CONNECT_TIMEOUT)
CATALOGUE_SERVICE_DIR = ROOT / "catalogue" / "docs" / "service"
RESULTS_DIR = ROOT / "results"
LIVE_COUNTS = RESULTS_DIR / "live-counts.json"

# The date of the run, fixed when the suite starts so that every count recorded in one session
# carries the same date even if the run crosses midnight. VHP_RUN_DATE overrides it, for re-runs
# that should be filed under the date of the baseline they belong to.
RUN_DATE = os.environ.get("VHP_RUN_DATE") or datetime.now(timezone.utc).date().isoformat()


def load_config() -> dict:
    """Per-service test configuration: services.yaml plus any fragment in services.d/.

    Fragments let separate groups of reference tests be developed without all editing one file.
    A fragment extends a service's record key by key; it never replaces the whole record.
    """
    config = yaml.safe_load((ROOT / "services.yaml").read_text()) or {}
    frag_dir = ROOT / "services.d"
    for frag in sorted(frag_dir.glob("*.yaml")) if frag_dir.is_dir() else []:
        for service_id, entry in (yaml.safe_load(frag.read_text()) or {}).items():
            if not isinstance(entry, dict):
                raise ValueError(f"{frag.name}: entry for {service_id} is not a mapping")
            config.setdefault(service_id, {}).update(entry)
    return config


def load_generated() -> dict:
    """services.generated.json as written by scripts/build_service_list.py."""
    return json.loads((ROOT / "services.generated.json").read_text())


def load_services() -> list[dict]:
    """Services from the catalogue, merged with the per-service test configuration."""
    generated = load_generated()
    config = load_config()
    return [s | {"config": config.get(s["id"], {})} for s in generated["services"]]


def populations() -> dict[str, list[str]]:
    """The populations the suite reports on, read from the catalogue at run time.

    "in_scope" is every service the contract and reference layers test: developed in the project,
    or a third-party tool the project hosts. "developed_by_vhp" is the subset developed in the
    project, which is the population for the documentation criteria (citation file, DOI, licence,
    tutorial): a hosted third-party tool is the upstream's to document. "hosted_only" is the
    difference between the two, and "link_check" the rest of the catalogue.
    """
    services = load_generated()["services"]
    full = [s for s in services if s["scope"] == "full"]
    return {
        "in_scope": [s["id"] for s in full],
        "developed_by_vhp": [s["id"] for s in full if s["developed_by_vhp"]],
        "hosted_only": [s["id"] for s in full if not s["developed_by_vhp"]],
        "link_check": [s["id"] for s in services if s["scope"] == "link-check"],
    }


def service_config(service_id: str) -> dict:
    """The test configuration of one service, by catalogue id."""
    return load_config().get(service_id, {})


def catalogue_record(service_id: str) -> dict | None:
    """The raw catalogue record of one service, or None if the catalogue has no such record.

    Records are looked up through services.generated.json, which remembers the file each id came
    from, so a record whose file name differs from its id is still found.
    """
    source = next(
        (s.get("source_file") for s in load_generated()["services"] if s["id"] == service_id), None
    )
    path = CATALOGUE_SERVICE_DIR / (source or f"{service_id}.json")
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def catalogue_version(service_id: str) -> str | None:
    """The version the catalogue publishes for a service's running instance, or None.

    This is instance.version of the record (the first instance if there are several). The
    catalogue states it by hand, so it is a claim to compare with what the deployment says about
    itself, not a fact about the deployment.
    """
    record = catalogue_record(service_id)
    if not record:
        # No checkout of the catalogue: fall back on the version build_service_list.py recorded.
        entry = next((s for s in load_generated()["services"] if s["id"] == service_id), {})
        return entry.get("version") or None
    inst = record.get("instance") or {}
    if isinstance(inst, list):
        inst = inst[0] if inst else {}
    version = inst.get("version") if isinstance(inst, dict) else None
    version = str(version).strip() if version is not None else ""
    return version or None


def _normalise_version(version: str) -> str:
    v = str(version).strip().lower()
    return v[1:] if v.startswith("v") and v[1:2].isdigit() else v


def compare_versions(catalogue: str | None, deployed: str | None) -> str:
    """Compare the catalogue's version of a service with the one its deployment reports.

    Returns "match", "mismatch", or "unknown" when either side states no version. A leading "v"
    and surrounding white space are ignored ("v1.2.0" matches "1.2.0"); nothing else is, so a
    version the catalogue rounds ("1.2" for "1.2.3") is reported as a mismatch to look at.
    """
    if not catalogue or not deployed or not str(catalogue).strip() or not str(deployed).strip():
        return "unknown"
    return "match" if _normalise_version(catalogue) == _normalise_version(deployed) else "mismatch"


@contextmanager
def _locked(path: Path):
    """Hold an exclusive lock on path for the duration, where the platform supports it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as handle:
        if fcntl is not None:
            fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            if fcntl is not None:
                fcntl.flock(handle, fcntl.LOCK_UN)


def record_live_count(key: str, value, denominator=None, detail=None) -> dict:
    """Record a number measured live, for the report, in results/live-counts.json.

    The report quotes counts that only a live run can produce (how many services serve a citation
    file today, how many key events a reference AOP has in this week's release). Tests call this to
    leave each such count behind with its denominator and the date of the run, so a number in the
    report can be traced to the run that measured it. An entry is { value, denominator, detail,
    run_date }; recording a key again replaces its entry. Writes are serialised with a file lock
    and made atomic with a rename, so tests in one session (or parallel workers) can all call it.
    """
    entry = {"value": value, "denominator": denominator, "detail": detail, "run_date": RUN_DATE}
    with _locked(RESULTS_DIR / ".live-counts.lock"):
        try:
            counts = json.loads(LIVE_COUNTS.read_text()) if LIVE_COUNTS.exists() else {}
        except json.JSONDecodeError:
            counts = {}
        counts[key] = entry
        tmp = LIVE_COUNTS.with_name(f".{LIVE_COUNTS.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(counts, indent=2, sort_keys=True, default=str) + "\n")
        tmp.replace(LIVE_COUNTS)
    return entry


def golden_path(service_id: str, name: str) -> Path:
    """Where a recorded reference output lives."""
    return ROOT / "reference" / service_id / name


def load_golden(service_id: str, name: str):
    """Read a recorded reference output. JSON is parsed; anything else comes back as text.

    A golden file records what a service returned at a named data release. When the release moves,
    the file is re-recorded on purpose, in its own commit, so the change is visible in review.
    """
    path = golden_path(service_id, name)
    if not path.exists():
        raise FileNotFoundError(f"no reference output recorded at {path.relative_to(ROOT)}")
    text = path.read_text()
    return json.loads(text) if path.suffix == ".json" else text


def service_timeout(service_id: str | None) -> float:
    """Read timeout in seconds for one service: its "timeout" key in services.yaml, or the default.

    Most services answer in well under a second. A few compute their answer on request (the molAOP
    Analyser builds its AOP inventory on a cold call), and for those a slow answer is the service
    working, not failing, so their budget is raised per service rather than for everyone.
    """
    if not service_id:
        return DEFAULT_TIMEOUT
    value = service_config(service_id).get("timeout")
    return float(value) if value else DEFAULT_TIMEOUT


def client(service_id: str | None = None, timeout: float | None = None) -> httpx.Client:
    """An HTTP client that names the suite in its User-Agent and follows redirects.

    With a service id, the read timeout is that service's configured one (see service_timeout);
    an explicit timeout overrides both.
    """
    seconds = timeout if timeout is not None else service_timeout(service_id)
    return httpx.Client(
        headers={"User-Agent": USER_AGENT},
        timeout=httpx.Timeout(seconds, connect=CONNECT_TIMEOUT),
        follow_redirects=True,
    )
