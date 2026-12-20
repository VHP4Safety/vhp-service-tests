"""CDK Depict: a SMILES string is drawn as the molecule it names.

A depiction service is easy to test badly. The SVG bytes change with any layout or font change
without anything being wrong, so comparing the document is useless; comparing only the status code
tests nothing, because a renderer that lost its chemistry would still answer 200 with a picture.

What is asserted instead is the chemistry of the drawing. CDK marks every bond it draws with
class='bond' and every atom it labels with class='atom', so the drawing can be counted: the number
of bonds must equal the molecule's heavy-atom bond count, and the number of labelled atoms must
equal its heteroatom count, because carbon is drawn as a bare vertex. Coordinates are deliberately
left out of the reference.
"""

from __future__ import annotations

import json
import re

import pytest

from vhptests import ROOT, load_golden, service_config

SERVICE = "cdkdepict"
CONFIG = service_config(SERVICE)
GOLDEN = load_golden(SERVICE, "depictions.json")

BOND = re.compile(r"class='bond[ ']")
ATOM = re.compile(r"class='atom[ ']")


def test_the_renderer_release_is_the_recorded_one(http):
    """The CDK release is printed on the service's own front page; the counts below are pinned
    to it, because a different CDK can legitimately draw a different number of explicit atoms."""
    resp = http.get(CONFIG["front_page"])
    assert resp.status_code == 200, f"front page returned {resp.status_code}"
    found = set(re.findall(r"CDK v[0-9.]+\.?", resp.text))
    assert GOLDEN["renderer"] in found, (
        f"the front page names {sorted(found) or 'no CDK release'}, recorded "
        f"{GOLDEN['renderer']!r}; re-record reference/{SERVICE}/depictions.json on purpose"
    )


def test_the_catalogue_version_matches_the_deployed_one(http):
    """The same check ArrayAnalysis fails, on a service where it passes.

    The front page names two versions and they mean different things: 'Depict v1.14' is the
    application, 'CDK v2.12.' the toolkit it draws with. The catalogue publishes the application
    version, and here the catalogue and the deployment agree. Having this check pass somewhere is
    what makes the ArrayAnalysis failure a finding about that record, rather than a doubt about
    whether a version can be read off a page at all.
    """
    catalogue = json.loads(
        (ROOT / "catalogue" / "docs" / "service" / "cdkdepict.json").read_text()
    )
    catalogue_version = catalogue["instance"]["version"]
    assert catalogue_version == GOLDEN["catalogue_version"], (
        f"the catalogue now says {catalogue_version!r}, the reference recorded "
        f"{GOLDEN['catalogue_version']!r}; re-record reference/{SERVICE}/depictions.json"
    )

    resp = http.get(CONFIG["front_page"])
    assert resp.status_code == 200, f"front page returned {resp.status_code}"
    assert GOLDEN["app_version_on_page"] in resp.text, (
        f"the front page no longer prints {GOLDEN['app_version_on_page']!r}. If Depict was "
        f"upgraded, re-record reference/{SERVICE}/depictions.json and update the catalogue record "
        "with it."
    )
    assert GOLDEN["app_version_on_page"].endswith(catalogue_version), (
        f"the catalogue publishes version {catalogue_version} for CDK Depict, but the deployed "
        f"application prints {GOLDEN['app_version_on_page']!r}"
    )


@pytest.mark.parametrize("molecule", GOLDEN["molecules"], ids=[m["name"] for m in GOLDEN["molecules"]])
def test_a_molecule_is_drawn_with_the_right_bonds_and_labels(http, molecule):
    resp = http.get(CONFIG["depict_endpoint"], params={"smi": molecule["smiles"]})
    assert resp.status_code == 200, (
        f"{molecule['name']} returned {resp.status_code}: {resp.text[:200]}"
    )
    ctype = resp.headers.get("content-type", "")
    assert ctype.startswith("image/svg+xml"), f"expected SVG, got {ctype!r}"
    svg = resp.text
    assert svg.lstrip().startswith("<?xml") or "<svg" in svg, "the body is not an SVG document"

    bonds = len(BOND.findall(svg))
    assert bonds == molecule["bonds"], (
        f"{molecule['name']} ({molecule['smiles']}) was drawn with {bonds} bonds, and the molecule "
        f"has {molecule['bonds']}; the structure came out wrong, not just the layout"
    )
    labelled = len(ATOM.findall(svg))
    assert labelled == molecule["labelled_atoms"], (
        f"{molecule['name']} was drawn with {labelled} labelled atoms, recorded "
        f"{molecule['labelled_atoms']} ({molecule['heteroatoms']}); carbon is drawn as a vertex, "
        "so this count is the heteroatoms"
    )


def test_an_unparseable_smiles_is_refused_and_says_why(http):
    """A renderer that answered 200 with an empty canvas for bad input would silently put blank
    pictures into every workflow downstream of it."""
    bad = GOLDEN["invalid_smiles"]
    resp = http.get(CONFIG["depict_endpoint"], params={"smi": bad["input"]})
    assert resp.status_code == bad["status"], (
        f"an unparseable SMILES returned {resp.status_code}, recorded {bad['status']}"
    )
    assert bad["body_contains"] in resp.text, (
        f"the refusal does not say {bad['body_contains']!r}: {resp.text[:200]}"
    )
