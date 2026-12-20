"""OP PBK model: the served interface still offers the recorded compounds, species and controls.

This is a Shiny application. The model runs inside an R session driven over Shiny's own websocket
protocol, so there is no endpoint an HTTP client can call and no prediction to pin: a reference
test of the *output* is impossible from outside. What the served page does fix is the model's
offer - which organophosphates it carries, which organisms and routes it simulates, which species
it reports, and the bounds on the dosing controls. A change there is a change to the model, so
that is what is recorded.
"""

from __future__ import annotations

import re

import pytest

from vhptests import load_golden, service_config

SERVICE = "oppbk_model"
CONFIG = service_config(SERVICE)["reference"]
GOLDEN = "ui_inputs.json"

SELECT = re.compile(r'<select[^>]*id="([^"]+)"[^>]*>(.*?)</select>', re.S)
OPTION = re.compile(r'value="([^"]*)"')
NUMBER = re.compile(r'<input[^>]*id="([^"]+)"[^>]*>')
ATTR = re.compile(r'(type|value|min|step)="([^"]*)"')


@pytest.fixture(scope="module")
def page(http):
    resp = http.get(CONFIG["page"])
    assert resp.status_code == 200, f"{CONFIG['page']} returned {resp.status_code}"
    ctype = resp.headers.get("content-type", "")
    assert ctype.startswith("text/html"), f"expected an HTML page, got {ctype}"
    return resp.text


@pytest.fixture(scope="module")
def selects(page):
    return {name: OPTION.findall(body) for name, body in SELECT.findall(page)}


def test_the_page_served_is_the_model_and_not_a_holding_page(page):
    golden = load_golden(SERVICE, GOLDEN)
    title = re.search(r"<title>([^<]*)</title>", page)
    assert title and title.group(1).strip() == golden["title"], (
        f"the page title is {title.group(1).strip()!r} if present at all, recorded {golden['title']!r}"
    )
    assert "shiny" in page.lower(), (
        "the page carries no Shiny markup, so it is not the running application"
    )


def test_the_compounds_organisms_and_routes_on_offer_are_the_recorded_ones(selects):
    """What the model will simulate: a change here is a change to the model, not to the page."""
    golden = load_golden(SERVICE, GOLDEN)
    for control, recorded, what in (
        ("Examples", golden["example_compounds"], "example compounds"),
        ("Organism", golden["organisms"], "organisms"),
        ("Route", golden["routes"], "exposure routes"),
        ("CompoundsOrCompartments", golden["simulated_species"], "simulated species"),
    ):
        assert control in selects, f"the {what} control ({control}) has gone from the page"
        assert selects[control] == recorded, (
            f"{what} changed from {recorded} to {selects[control]}"
        )


def test_the_dosing_controls_keep_their_recorded_bounds(page):
    """Dose, number of doses, interval and simulation length, with their defaults and limits."""
    golden = load_golden(SERVICE, GOLDEN)
    numbers = {}
    for match in NUMBER.finditer(page):
        attrs = dict(ATTR.findall(match.group(0)))
        if attrs.get("type") == "number":
            numbers[match.group(1)] = attrs

    for control, recorded in golden["run_settings"].items():
        assert control in numbers, f"the {control} control has gone from the page"
        got = numbers[control]
        for field, want in recorded.items():
            assert got.get(field) == want, (
                f"{control}: {field} changed from {want!r} to {got.get(field)!r}"
            )


def test_there_is_still_no_machine_api_to_test_against(http):
    """Recorded as a limitation, and checked, so that an API appearing is noticed.

    If the application ever gains an HTTP endpoint, this test fails and the service can be given a
    real reference test instead of a check on its interface.
    """
    resp = http.get(CONFIG["page"].rstrip("/") + "/openapi.json")
    assert resp.status_code != 200 or not resp.headers.get("content-type", "").startswith(
        "application/json"
    ), (
        "the OP PBK model now serves an OpenAPI document; replace this interface check with a "
        "reference test of its predictions"
    )
