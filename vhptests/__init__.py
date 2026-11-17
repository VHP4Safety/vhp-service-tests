"""Shared helpers for the VHP4Safety service tests."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import yaml

ROOT = Path(__file__).resolve().parent.parent
USER_AGENT = "vhp-service-tests (+https://github.com/VHP4Safety/vhp-service-tests)"
TIMEOUT = httpx.Timeout(30.0, connect=10.0)


def load_services() -> list[dict]:
    """Services from the catalogue, merged with the per-service test configuration."""
    generated = json.loads((ROOT / "services.generated.json").read_text())
    config = yaml.safe_load((ROOT / "services.yaml").read_text()) or {}
    return [s | {"config": config.get(s["id"], {})} for s in generated["services"]]


def client() -> httpx.Client:
    return httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT, follow_redirects=True)
