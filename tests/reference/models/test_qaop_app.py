"""qAOP-App: the calibrated cisplatin in vivo point reproduces the recorded endpoint summaries.

The model is a Monte Carlo over posterior parameter draws with no seed, so the test compares means
within a stated relative tolerance rather than exactly. The service documents this itself, in
`uncertainty.reproducibility`, and the test asserts that the documentation is still there: a band
that silently stopped saying it is not a prediction interval would be the more dangerous
regression.
"""

from __future__ import annotations

import pytest

from vhptests import load_golden, service_config

SERVICE = "qaop_app"
CONFIG = service_config(SERVICE)["reference"]
GOLDEN = "predict_invivo_cisplatin_5mgkg_672h.json"


@pytest.fixture(scope="module")
def prediction(http):
    golden = load_golden(SERVICE, GOLDEN)
    resp = http.post(CONFIG["predict_endpoint"], json=golden["request"])
    assert resp.status_code == 200, f"predict returned {resp.status_code}: {resp.text[:300]}"
    return golden, resp.json()


def test_calibrated_in_vivo_point_reproduces_the_recorded_endpoints(prediction):
    golden, body = prediction
    rel = golden["tolerance"]["relative"]

    assert body["service"]["version"] == golden["release"]["version"], (
        f"service version moved from {golden['release']['version']} to {body['service']['version']};"
        f" re-record reference/{SERVICE}/{GOLDEN} on purpose"
    )
    assert body["request"]["simulations_succeeded"] == golden["request"]["simulation_count"], (
        f"{body['request']['simulations_succeeded']} of "
        f"{golden['request']['simulation_count']} Monte Carlo iterations survived; "
        "the summaries below rest on fewer draws than recorded"
    )
    assert body["warnings"] == [], (
        "the calibrated point came back with warnings, so the service no longer treats "
        f"5 mg/kg at 672 h as inside its calibrated domain: {body['warnings']}"
    )

    live = body["endpoints"]
    assert set(live) == set(golden["endpoints"]), (
        f"endpoints changed: {sorted(live)} against the recorded {sorted(golden['endpoints'])}"
    )
    for name, want in golden["endpoints"].items():
        for stat, key in (("final_mean", "mean"), ("final_median", "median")):
            got = live[name]["final_value"][key]
            drift = abs(got - want[stat]) / abs(want[stat])
            assert drift <= rel, (
                f"{name}: {key} of the final value is {got:.4f}, recorded {want[stat]:.4f} "
                f"({drift:.1%} off, tolerance {rel:.0%})"
            )
        points = live[name]["time_series"]["time_points"]
        assert len(points) == golden["time_points"], (
            f"{name}: time grid is {len(points)} points, recorded {golden['time_points']}"
        )
        assert points[-1] == pytest.approx(golden["request"]["time"], rel=1e-6), (
            f"{name}: the trajectory ends at {points[-1]} h, not the requested "
            f"{golden['request']['time']} h"
        )


def test_the_uncertainty_band_still_declares_what_it_is_not(prediction):
    """`is_prediction_interval` stays false and the caveats stay in the response."""
    _, body = prediction
    uncertainty = body["uncertainty"]
    assert uncertainty["is_prediction_interval"] is False, (
        "the service now reports its Monte Carlo band as a prediction interval; it is not one"
    )
    assert "no seed" in uncertainty["reproducibility"], (
        "the response no longer warns that results are unseeded and vary between runs: "
        f"{uncertainty['reproducibility']!r}"
    )


def test_the_accepted_and_calibrated_ranges_are_the_recorded_ones(http):
    """The dose and time windows the model will accept, and the narrower ones it was fitted in.

    These windows are the model's declared domain: narrowing or widening one is a recalibration,
    which is exactly the kind of change a reader of a prediction needs told about, so the numbers
    are pinned and not only their ordering.
    """
    golden = load_golden(SERVICE, GOLDEN)
    recorded = load_golden(SERVICE, "ranges.json")
    resp = http.get(CONFIG["ranges_endpoint"])
    assert resp.status_code == 200, f"ranges returned {resp.status_code}"
    body = resp.json()
    ranges = body["models"]

    assert body["service"]["version"] == recorded["release"]["version"], (
        f"service version moved from {recorded['release']['version']} to "
        f"{body['service']['version']}; re-record reference/{SERVICE}/ranges.json on purpose"
    )
    assert set(ranges) == set(recorded["models"]), (
        f"models on offer changed: {sorted(ranges)} against the recorded {sorted(recorded['models'])}"
    )
    for model, want in recorded["models"].items():
        for window in ("accepted", "calibrated"):
            for axis in ("dose", "time"):
                got = ranges[model][window][axis]
                for bound in ("min", "max", "unit"):
                    assert got[bound] == want[window][axis][bound], (
                        f"{model}: the {window} {axis} {bound} moved from "
                        f"{want[window][axis][bound]!r} to {got[bound]!r}, so the model's "
                        "declared domain has been changed"
                    )
    for bound, want in recorded["simulation_count"].items():
        assert body["simulation_count"][bound] == want, (
            f"the Monte Carlo {bound} moved from {want} to {body['simulation_count'][bound]}"
        )

    invivo = ranges["invivo"]
    assert invivo["calibrated"]["dose"]["max"] <= invivo["accepted"]["dose"]["max"], (
        "the calibrated dose window now reaches past the accepted one, which cannot be right"
    )
    probe = golden["request"]
    assert invivo["calibrated"]["dose"]["min"] <= probe["dose"] <= invivo["calibrated"]["dose"]["max"], (
        f"the recorded probe dose {probe['dose']} mg/kg has fallen outside the calibrated window "
        f"{invivo['calibrated']['dose']}"
    )
    assert probe["time"] <= invivo["calibrated"]["time"]["max"], (
        f"the recorded probe time {probe['time']} h has fallen outside the calibrated window "
        f"{invivo['calibrated']['time']}"
    )
