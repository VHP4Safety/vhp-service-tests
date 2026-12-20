"""cpLogD: four compounds get back the recorded logD predictions, and the conformal layer is still
there.

cpLogD is a conformal regressor, so for one model and one confidence level the answer is
deterministic and can be asserted to three decimals with a small tolerance for arithmetic drift.
The four compounds span the range of the endpoint rather than clustering at one value, and the
recorded reference carries their measured logD/logP, so it says the prediction is sensible and not
only that it is unchanged.

The second thing tested is the defining property of a conformal predictor: asking for higher
confidence must widen the interval around the same midpoint. A build that lost the conformal layer
and fell back to a point prediction would still return the right midpoint and would be caught only
by this.

These are regression checks on the deployed model. Whether cpLogD's predictions are right in
general is a validation question against experimental data, which is a different exercise.
"""

from __future__ import annotations

import pytest

from vhptests import load_golden, service_config

SERVICE = "cplogd"
CONFIG = service_config(SERVICE)
GOLDEN = load_golden(SERVICE, "predictions.json")
TOL = GOLDEN["tolerance"]


def predict(http, smiles: str, confidence: float) -> dict:
    resp = http.get(
        CONFIG["predict_endpoint"], params={"molecule": smiles, "confidence": confidence}
    )
    assert resp.status_code == 200, (
        f"predict({smiles}, {confidence}) returned {resp.status_code}: {resp.text[:200]}"
    )
    return resp.json()


def test_the_model_behind_the_endpoint_is_the_recorded_one(http):
    resp = http.get(CONFIG["model_info_endpoint"])
    assert resp.status_code == 200, f"modelInfo returned {resp.status_code}"
    info = resp.json()
    for key, want in GOLDEN["model"].items():
        assert info.get(key) == want, (
            f"{key} is {info.get(key)!r}, recorded {want!r}; the predictions below were recorded "
            f"against the recorded model, so re-record reference/{SERVICE}/predictions.json"
        )


@pytest.mark.parametrize(
    "case", GOLDEN["predictions"], ids=[p["name"] for p in GOLDEN["predictions"]]
)
def test_a_compound_gets_the_recorded_prediction(http, case):
    body = predict(http, case["smiles"], case["confidence"])

    assert body["modelName"] == GOLDEN["model"]["modelName"], (
        f"the answer came from {body['modelName']!r}, not {GOLDEN['model']['modelName']!r}"
    )
    assert body["confidence"] == pytest.approx(case["confidence"]), (
        f"asked for confidence {case['confidence']}, answered at {body['confidence']}"
    )
    assert body["predictionMidpoint"] == pytest.approx(case["predictionMidpoint"], abs=TOL), (
        f"{case['name']}: logD midpoint is {body['predictionMidpoint']}, recorded "
        f"{case['predictionMidpoint']} (measured {case['measured']}, tolerance {TOL})"
    )
    for bound in ("lower", "upper"):
        assert body[bound] == pytest.approx(case[bound], abs=TOL), (
            f"{case['name']}: {bound} bound of the conformal interval is {body[bound]}, "
            f"recorded {case[bound]}"
        )
    assert body["lower"] < body["predictionMidpoint"] < body["upper"], (
        f"{case['name']}: the midpoint {body['predictionMidpoint']} is not inside the interval "
        f"[{body['lower']}, {body['upper']}]"
    )


def test_asking_for_more_confidence_widens_the_interval(http):
    """The conformal layer, tested directly: same compound, two confidence levels."""
    case = GOLDEN["conformal_interval_widens"]
    narrow = predict(http, case["smiles"], case["narrow"]["confidence"])
    wide = predict(http, case["smiles"], case["wide"]["confidence"])

    assert wide["predictionMidpoint"] == pytest.approx(narrow["predictionMidpoint"], abs=TOL), (
        "the midpoint moved with the confidence level, which a conformal predictor's does not: "
        f"{narrow['predictionMidpoint']} at {case['narrow']['confidence']} against "
        f"{wide['predictionMidpoint']} at {case['wide']['confidence']}"
    )
    narrow_width = narrow["upper"] - narrow["lower"]
    wide_width = wide["upper"] - wide["lower"]
    assert wide_width > narrow_width, (
        f"the interval at confidence {case['wide']['confidence']} is {wide_width:.3f} wide and the "
        f"one at {case['narrow']['confidence']} is {narrow_width:.3f}; a conformal predictor cannot "
        "be more confident over a narrower interval, so the conformal layer is gone"
    )
    for level, live in (("narrow", narrow), ("wide", wide)):
        for bound in ("lower", "upper"):
            assert live[bound] == pytest.approx(case[level][bound], abs=TOL), (
                f"{level} interval {bound} bound is {live[bound]}, recorded {case[level][bound]}"
            )
