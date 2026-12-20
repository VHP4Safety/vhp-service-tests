"""QSPRpred: a fixed molecule against the two thyroid-receptor models gives recorded pChEMBL
values.

The models are random forests, so inference is deterministic and the recorded values should come
back unchanged until a model is retrained or a descriptor version moves. What is *not* tested here
is whether those values are right; that is the business of Part A of the deliverable.
"""

from __future__ import annotations

from vhptests import load_golden, service_config

SERVICE = "qsprpred"
CONFIG = service_config(SERVICE)["reference"]


def test_model_inventory_matches_the_recorded_release(http):
    """The models on offer, and the service version behind them, are the recorded ones."""
    golden = load_golden(SERVICE, "models.json")
    resp = http.get(CONFIG["models_endpoint"])
    assert resp.status_code == 200, f"{CONFIG['models_endpoint']} returned {resp.status_code}"
    body = resp.json()

    assert body["service"]["version"] == golden["release"]["version"], (
        f"service version moved from {golden['release']['version']} to "
        f"{body['service']['version']}; re-record reference/{SERVICE}/models.json on purpose"
    )
    assert body["service"]["qsprpred_version"] == golden["release"]["qsprpred_version"], (
        "the QSPRpred library version behind the models moved from "
        f"{golden['release']['qsprpred_version']} to {body['service']['qsprpred_version']}"
    )

    live = {m["name"]: m for m in body["models"]}
    recorded = {m["name"]: m for m in golden["models"]}
    assert set(live) == set(recorded), (
        f"models added: {sorted(set(live) - set(recorded))}; "
        f"models withdrawn: {sorted(set(recorded) - set(live))}"
    )
    for name, want in recorded.items():
        got = live[name]
        for field in ("task", "algorithm", "requires_docking", "supports_batch_api",
                      "applicability_domain_supported", "target_property_name", "unit"):
            assert got[field] == want[field], f"{name}: {field} changed from {want[field]!r} to {got[field]!r}"
        assert got["case_study"]["id"] == want["case_study"], (
            f"{name}: case study changed from {want['case_study']} to {got['case_study']['id']}"
        )


def test_aspirin_against_the_thyroid_receptors(http):
    """The recorded prediction for aspirin comes back, value by value."""
    golden = load_golden(SERVICE, "predict_aspirin_thyroid_receptors.json")
    tol = golden["tolerance"]["value_abs"]

    resp = http.post(CONFIG["predict_endpoint"], json=golden["request"])
    assert resp.status_code == 200, f"predict returned {resp.status_code}: {resp.text[:300]}"
    body = resp.json()
    assert body["warnings"] == [], f"unexpected warnings: {body['warnings']}"
    assert len(body["results"]) == 1, f"one molecule in, {len(body['results'])} results out"

    result = body["results"][0]
    assert result["valid"] is True, "the service could not parse a SMILES it ships as its own example"
    assert result["standardized_smiles"] == golden["standardized_smiles"], (
        f"standardisation changed: {golden['standardized_smiles']} -> {result['standardized_smiles']}"
    )

    live = {p["model"]: p for p in result["predictions"]}
    assert set(live) == set(golden["predictions"]), (
        f"predicted models {sorted(live)} differ from the recorded {sorted(golden['predictions'])}"
    )
    for model, want in golden["predictions"].items():
        got = live[model]
        assert abs(got["value"] - want["value"]) <= tol, (
            f"{model}: predicted {got['value']} {got['unit']}, recorded {want['value']} "
            f"(tolerance {tol})"
        )
        assert got["unit"] == want["unit"], f"{model}: unit changed to {got['unit']!r}"
        assert got["value_type"] == want["value_type"], f"{model}: value type changed"
        assert got["applicability_domain"] == want["applicability_domain"], (
            f"{model}: applicability-domain verdict changed from {want['applicability_domain']} "
            f"to {got['applicability_domain']}"
        )


def test_docking_models_are_refused_over_the_batch_api(http):
    """A model marked supports_batch_api: false is rejected with the documented error code.

    This is the caveat a user most needs to be told accurately: two of the nine models cannot be
    used over the API at all, and the service has to say so rather than quietly returning nothing.
    """
    golden = load_golden(SERVICE, "models.json")
    docking = [m["name"] for m in golden["models"] if not m["supports_batch_api"]]
    assert docking, "the recorded inventory has no batch-incapable model to check this against"

    resp = http.post(CONFIG["predict_endpoint"],
                     json={"models": docking[:1], "smiles": [CONFIG["probe_smiles"]]})
    assert resp.status_code == 400, f"expected a 400 for {docking[0]}, got {resp.status_code}"
    error = resp.json()["error"]
    assert error["code"] == "model_not_available_via_api", (
        f"expected error code model_not_available_via_api, got {error['code']!r}"
    )
    assert docking[0] in error["details"]["models"], (
        f"the error does not name the rejected model: {error['details']}"
    )
