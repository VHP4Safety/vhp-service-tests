"""SOM Prediction (sombie): toluene reproduces the recorded SMARTCyp scores and atom ranking.

The catalogue lists this service only as a Google Colab notebook, and a notebook cannot be tested
from outside: Colab runs it in a session nobody but the reader starts. What *is* testable is the
REST service the notebook calls, https://sombie.cloud.vhp4safety.nl, which the catalogue does not
mention at all. The tests below use that service, and check separately that the notebook the
catalogue does point at is still there and still calls it.
"""

from __future__ import annotations

from vhptests import load_golden, service_config

SERVICE = "sombie"
CONFIG = service_config(SERVICE)["reference"]
GOLDEN = "smartcyp_toluene.json"

# The service returns capitalised keys; the golden records the lower-case names SMARTCyp's own
# documentation uses for the same columns.
SCORE_KEYS = {"score": "Score", "ranking": "Ranking", "2Cranking": "2Cranking", "2D6ranking": "2D6ranking"}


def test_the_software_behind_the_predictions_is_the_recorded_release(http):
    """SMARTCyp and SPORES versions are pinned: a new version is a reason to re-record."""
    golden = load_golden(SERVICE, GOLDEN)
    release = golden["release"]

    resp = http.get(CONFIG["info_endpoint"])
    assert resp.status_code == 200, f"smartcyp_info returned {resp.status_code}"
    info = resp.json()
    assert info["version"] == release["smartcyp_version"], (
        f"SMARTCyp moved from {release['smartcyp_version']} to {info['version']}; "
        f"re-record reference/{SERVICE}/{GOLDEN} on purpose"
    )
    assert info["models"] == release["models"], (
        f"the CYP models on offer changed from {release['models']} to {info['models']}"
    )

    resp = http.get(CONFIG["spores_info_endpoint"])
    assert resp.status_code == 200, f"spores_info returned {resp.status_code}"
    assert resp.json()["version"] == release["spores_version"], (
        f"SPORES, which prepares the structures, moved from {release['spores_version']} "
        f"to {resp.json()['version']}"
    )


def test_toluene_reproduces_the_recorded_sites_of_metabolism(http):
    """The per-atom scores and rankings for toluene come back as recorded."""
    golden = load_golden(SERVICE, GOLDEN)
    tol = golden["tolerance"]["score_abs"]

    resp = http.post(CONFIG["smartcyp_endpoint"], data=golden["request"])
    assert resp.status_code == 200, f"smartcyp returned {resp.status_code}: {resp.text[:300]}"
    live = resp.json()["result"]

    assert set(live) == set(golden["atoms"]), (
        f"the atoms scored changed: {sorted(live)} against the recorded {sorted(golden['atoms'])}"
    )
    for atom, want in golden["atoms"].items():
        got = live[atom]
        assert abs(got[SCORE_KEYS["score"]] - want["score"]) <= tol, (
            f"{atom}: SMARTCyp score {got[SCORE_KEYS['score']]}, recorded {want['score']} "
            f"(tolerance {tol})"
        )
        for recorded_key, live_key in SCORE_KEYS.items():
            if recorded_key == "score":
                continue
            assert got[live_key] == want[recorded_key], (
                f"{atom}: {live_key} changed from {want[recorded_key]} to {got[live_key]}"
            )

    best = min(live, key=lambda a: live[a][SCORE_KEYS["score"]])
    assert best == golden["top_ranked_atom"], (
        f"the most readily metabolised atom is now {best}, recorded {golden['top_ranked_atom']}; "
        "for toluene that should be the benzylic methyl"
    )
    assert live[best][SCORE_KEYS["ranking"]] == 1, (
        f"{best} has the lowest score but is ranked {live[best][SCORE_KEYS['ranking']]}"
    )


def test_the_notebook_the_catalogue_points_at_still_calls_this_service(http):
    """The catalogue's entry point is a Colab notebook; it has to exist and still use the API.

    This is the limit of what can be tested about the catalogue record: Colab executes nothing
    until a reader opens it, so there is no run to check from outside.
    """
    resp = http.get(CONFIG["notebook_url"])
    assert resp.status_code == 200, f"the notebook returned {resp.status_code}"
    notebook = resp.json()
    assert notebook.get("nbformat") == 4, f"not a Jupyter notebook: {sorted(notebook)[:5]}"
    source = "".join("".join(cell.get("source", [])) for cell in notebook["cells"])
    assert CONFIG["smartcyp_endpoint"].rsplit("/", 1)[0] in source, (
        "the notebook no longer points at the REST service the tests above probe, so the two have "
        "come apart"
    )
    assert "smartcyp" in source.lower(), "the notebook no longer mentions the SMARTCyp endpoint"
