"""MCT8 docking: the docking target is the recorded one, and a cheap ligand reproduces its
affinity.

The service has no version endpoint and no data release to quote, so the receptor and the binding
site it serves *are* the release: pinning their SHA-256 pins every affinity the service can report.
Whether a given affinity means a molecule inhibits MCT8 is a scientific question and not tested
here.
"""

from __future__ import annotations

import hashlib

import pytest

from vhptests import load_golden, service_config

SERVICE = "mct8-dock"
CONFIG = service_config(SERVICE)["reference"]


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def test_the_receptor_served_is_the_recorded_one(http):
    """GET /api/receptor returns the same MCT8 structure the goldens were recorded against."""
    golden = load_golden(SERVICE, "receptor_fingerprint.json")
    resp = http.get(CONFIG["receptor_endpoint"])
    assert resp.status_code == 200, f"receptor returned {resp.status_code}"
    body = resp.json()

    assert body["name"] == golden["name"], f"receptor renamed to {body['name']!r}"
    assert body["atoms"] == golden["atoms"], (
        f"the receptor now has {body['atoms']} atoms, recorded {golden['atoms']}; "
        "every affinity the service reports has changed with it"
    )
    pdb = body["pdb"]
    lines = pdb.strip().splitlines()  # the served document ends in blank lines
    assert len(lines) == golden["pdb_lines"], (
        f"the receptor PDB is {len(lines)} lines, recorded {golden['pdb_lines']}"
    )
    assert lines[0] == golden["first_line"], (
        f"the receptor PDB no longer starts with the recorded atom record: {lines[0]!r}"
    )
    assert lines[-1] == golden["last_line"], f"the PDB ends {lines[-1]!r}"
    assert sha256(pdb) == golden["pdb_sha256"], (
        "the receptor structure changed while keeping its atom count; re-record "
        f"reference/{SERVICE}/receptor_fingerprint.json on purpose and re-record the docking golden with it"
    )


def test_the_binding_site_served_is_the_recorded_one(http):
    """GET /api/binding_site returns the same search box the goldens were recorded against."""
    golden = load_golden(SERVICE, "binding_site.json")
    resp = http.get(CONFIG["binding_site_endpoint"])
    assert resp.status_code == 200, f"binding_site returned {resp.status_code}"
    body = resp.json()

    assert body["name"] == golden["name"], f"binding site renamed to {body['name']!r}"
    assert body["atoms"] == golden["atoms"], (
        f"the binding site now has {body['atoms']} atoms, recorded {golden['atoms']}"
    )
    assert sha256(body["pdb"]) == golden["pdb_sha256"], (
        "the binding-site coordinates moved; the docking box is no longer where the goldens "
        "were recorded"
    )


@pytest.mark.heavy
def test_ethanol_reproduces_the_recorded_affinity(http):
    """A docking run on the smallest ligand, at the lowest search settings, within tolerance.

    Marked heavy because docking is the service's expensive operation: a real ligand at the default
    settings takes two to four minutes. This probe is deliberately the cheap corner of that, and
    takes about two seconds.
    """
    golden = load_golden(SERVICE, "dock_ethanol.json")
    receptor = load_golden(SERVICE, "receptor_fingerprint.json")
    assert golden["receptor_sha256"] == receptor["pdb_sha256"], (
        "the docking golden was recorded against a different receptor than the one pinned in "
        "receptor_fingerprint.json; the two goldens have drifted apart"
    )

    resp = http.post(CONFIG["dock_endpoint"], json=golden["request"])
    assert resp.status_code == 200, f"docking returned {resp.status_code}: {resp.text[:300]}"
    body = resp.json()
    assert body["success"] is True, f"the service reported failure: {body}"
    assert body.get("invalid_smiles") == [], f"the service rejected its own probe SMILES: {body}"
    assert body["num_poses"] == golden["request"]["params"]["num_modes"], (
        f"asked for {golden['request']['params']['num_modes']} pose(s), got {body['num_poses']}"
    )

    pose = body["results"][0]
    assert pose["inchikey"] == golden["inchikey"], (
        f"ligand preparation now yields InChIKey {pose['inchikey']}, recorded {golden['inchikey']}"
    )
    assert pose["smiles"] == golden["standardized_smiles"], (
        f"ligand preparation changed: {golden['standardized_smiles']} -> {pose['smiles']}"
    )
    tol = golden["tolerance"]["affinity_abs"]
    want = golden["affinity"]["kcal_per_mol"]
    assert abs(pose["affinity"] - want) <= tol, (
        f"affinity {pose['affinity']:.3f} kcal/mol against the recorded {want} "
        f"(tolerance {tol}); the receptor, the binding site or the scoring function has moved"
    )
    assert pose["assessment"] == golden["affinity"]["assessment"], (
        f"the verdict on the same affinity changed from {golden['affinity']['assessment']!r} "
        f"to {pose['assessment']!r}, so the thresholds behind it have been rewritten"
    )
