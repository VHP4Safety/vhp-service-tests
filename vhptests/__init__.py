"""Shared helpers for the VHP4Safety service tests."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import yaml

ROOT = Path(__file__).resolve().parent.parent
USER_AGENT = "vhp-service-tests (+https://github.com/VHP4Safety/vhp-service-tests)"
TIMEOUT = httpx.Timeout(30.0, connect=10.0)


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


def load_services() -> list[dict]:
    """Services from the catalogue, merged with the per-service test configuration."""
    generated = json.loads((ROOT / "services.generated.json").read_text())
    config = load_config()
    return [s | {"config": config.get(s["id"], {})} for s in generated["services"]]


def service_config(service_id: str) -> dict:
    """The test configuration of one service, by catalogue id."""
    return load_config().get(service_id, {})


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


def client() -> httpx.Client:
    return httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT, follow_redirects=True)
