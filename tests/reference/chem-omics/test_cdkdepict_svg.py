"""CDK Depict: a SMILES string is drawn as the molecule it names.

A depiction service is easy to test badly. The SVG bytes change with any layout or font change
without anything being wrong, so comparing the document is useless; comparing only the status code
tests nothing, because a renderer that lost its chemistry would still answer 200 with a picture.

What is asserted instead is the chemistry of the drawing. CDK marks every bond it draws with
class='bond' and every atom it labels with class='atom', so the drawing can be counted: the number
of bonds must equal the molecule's heavy-atom bond count, and the number of labelled atoms must
equal its heteroatom count, because carbon is drawn as a bare vertex.

Counts alone do not say which molecule was drawn: ethanol and ethylamine, or caffeine with one
nitrogen swapped for an oxygen, have the same bond and label counts. The atom labels are drawn as
outlined paths, not text, so the element cannot be read off the black-on-white drawing. Each
molecule is therefore drawn a second time in CDK's colour style, where every labelled atom is filled
with its element colour, and the elements are counted from those colours. The strokes of each bond
are counted as well, one line per order, so a double bond that became single is seen.

Elements and bond orders still do not fix the structure: ethanol and ethoxide differ only in a
charge, aspirin and its para isomer only in where the ring is substituted, caffeine and isocaffeine
only in which nitrogen carries a methyl. The connectivity is checked by drawing the molecule a third
time with a recorded SMARTS pattern highlighted. The pattern names every heavy atom with its element,
degree, hydrogen count and charge, and every bond between them, so a match that colours the whole
drawing means the service drew exactly that graph; a different molecule leaves the drawing, or part
of it, uncoloured. The match itself is done by the service's own SMARTS matcher. What the test reads
is the colour of every drawn bond and atom, and it checks the recorded pattern is complete before
using it, so a loosened pattern cannot turn the check into one that always passes. Stereochemistry
is not covered; none of the four molecules has any. Coordinates are deliberately left out of the
reference.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections import Counter

import pytest

from vhptests import catalogue_version, compare_versions, load_golden, service_config

SERVICE = "cdkdepict"
CONFIG = service_config(SERVICE)
GOLDEN = load_golden(SERVICE, "depictions.json")

BOND = re.compile(r"class='bond[ ']")
ATOM = re.compile(r"class='atom[ ']")


def front_page(http) -> str:
    resp = http.get(CONFIG["front_page"])
    assert resp.status_code == 200, f"front page returned {resp.status_code}"
    return resp.text


def test_the_renderer_release_is_the_recorded_one(http):
    """The CDK release is printed on the service's own front page; the counts below are pinned
    to it, because a different CDK can legitimately draw a different number of explicit atoms."""
    found = set(re.findall(r"CDK v[0-9.]+\.?", front_page(http)))
    assert found == {GOLDEN["renderer"]}, (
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

    The application version is read out of the page and compared exactly, so an upgrade to 1.140
    is noticed; the catalogue side is read at run time, not taken from the reference file.
    """
    deployed = set(re.findall(r"Depict v([0-9]+(?:\.[0-9]+)*)", front_page(http)))
    assert deployed == {GOLDEN["app_version"]}, (
        f"the front page names Depict {sorted(deployed) or 'no version'}, recorded "
        f"{GOLDEN['app_version']!r}. If Depict was upgraded, re-record "
        f"reference/{SERVICE}/depictions.json and update the catalogue record with it."
    )
    catalogue = catalogue_version(SERVICE)
    verdict = compare_versions(catalogue, GOLDEN["app_version"])
    assert verdict == "match", (
        f"the catalogue publishes version {catalogue!r} for CDK Depict, but the deployed "
        f"application prints Depict v{GOLDEN['app_version']} ({verdict})"
    )


def elements_drawn(svg: str) -> Counter:
    """Count the labelled atoms of a colour-style drawing by element.

    CDK sets the most common label colour once on an enclosing group and only overrides it where
    an atom differs, either on the atom element itself or on the paths inside an atom group (an
    'NH' label is a group of two paths, each filled blue). So the fill every drawn path ends up
    with is inherited down the tree, and an atom counts under the colour most of its paths are
    drawn in. A colour missing from the recorded table is counted under its own hex value, which
    cannot match the reference and so fails the comparison with the colour in the message.
    """
    colours = {k.upper(): v for k, v in GOLDEN["element_colours"].items()}
    counts: Counter = Counter()

    def drawn_fills(element, fill) -> list[str]:
        fill = element.get("fill", fill)
        children = list(element)
        if not children:
            return [fill or ""]
        return [f for child in children for f in drawn_fills(child, fill)]

    def walk(element, fill):
        fill = element.get("fill", fill)
        if "atom" in (element.get("class") or "").split():
            colour = Counter(f.upper() for f in drawn_fills(element, fill)).most_common(1)[0][0]
            counts[colours.get(colour, f"unknown colour {colour or 'none'}")] += 1
            return
        for child in element:
            walk(child, fill)

    walk(ET.fromstring(svg.encode()), None)
    return counts


def bond_orders(svg: str) -> dict[str, int]:
    """How many drawn bonds have one stroke, two strokes, three strokes.

    CDK draws a single bond as one <line class='bond'> and a double or triple bond as a
    <g class='bond'> holding one line per stroke; an aromatic ring is drawn in Kekule form, so
    benzene has three of each. Keys are strings so the result compares with the JSON reference.
    """
    tally: Counter = Counter()
    for element in ET.fromstring(svg.encode()).iter():
        if "bond" not in (element.get("class") or "").split():
            continue
        strokes = sum(1 for e in element.iter() if e.tag.rsplit("}", 1)[-1] == "line")
        tally[str(strokes)] += 1
    return dict(tally)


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
    orders = bond_orders(svg)
    assert orders == molecule["bond_orders"], (
        f"{molecule['name']} ({molecule['smiles']}) was drawn with bonds of order {orders} "
        f"(order: how many), recorded {molecule['bond_orders']}; the same number of bonds with a "
        "different number of strokes is a different molecule, e.g. acetaldehyde for ethanol or "
        "cyclohexane for benzene"
    )
    labelled = len(ATOM.findall(svg))
    assert labelled == molecule["labelled_atoms"], (
        f"{molecule['name']} was drawn with {labelled} labelled atoms, recorded "
        f"{molecule['labelled_atoms']} ({dict(molecule['elements_drawn'])}); carbon is drawn as "
        "a vertex, so this count is the heteroatoms"
    )

    style = GOLDEN["element_style"]
    coloured_endpoint = CONFIG["depict_endpoint"].replace("/bow/", f"/{style}/")
    assert coloured_endpoint != CONFIG["depict_endpoint"], (
        f"cannot derive the {style!r} drawing from {CONFIG['depict_endpoint']}"
    )
    resp = http.get(coloured_endpoint, params={"smi": molecule["smiles"]})
    assert resp.status_code == 200, (
        f"{molecule['name']} in the {style!r} style returned {resp.status_code}: {resp.text[:200]}"
    )
    coloured = resp.text
    assert len(BOND.findall(coloured)) == molecule["bonds"], (
        f"the {style!r} drawing of {molecule['name']} has a different bond count from the recorded "
        "one, so the two drawings are not of the same molecule"
    )
    drawn = dict(elements_drawn(coloured))
    assert drawn == molecule["elements_drawn"], (
        f"{molecule['name']} ({molecule['smiles']}) was drawn with labelled atoms {drawn}, "
        f"recorded {molecule['elements_drawn']}; the counts above can agree while a heteroatom "
        "was swapped for another element"
    )


SMARTS_ATOM = re.compile(r"\[[^\]]*\]")


def assert_pattern_is_complete(molecule: dict) -> None:
    """The recorded pattern has to pin every atom, or a full highlight proves nothing.

    The argument that a full highlight means the same molecule rests on every atom of the pattern
    carrying its degree (D), hydrogen count (H) and charge: then every neighbour of a matched atom is
    matched too, so one match covers the whole connected molecule, atom for atom and bond for bond.
    A pattern with an unbracketed atom, a wildcard or an 'or' would match more loosely, and '*~*'
    would colour any drawing. So the pattern is checked before it is used, and its bond count
    (atoms minus one, plus one per ring closure) must equal the recorded one.
    """
    smarts = molecule["whole_molecule_smarts"]
    atoms = SMARTS_ATOM.findall(smarts)
    rest = SMARTS_ATOM.sub("", smarts)
    assert atoms and re.fullmatch(r"[-=#:~()0-9]*", rest), (
        f"the recorded pattern for {molecule['name']} has something outside bracket atoms, bonds, "
        f"branches and ring closures ({rest!r}); every atom must be written out in brackets"
    )
    loose = [
        a for a in atoms
        if not (re.search(r"D[0-9]", a) and re.search(r"H[0-9]", a) and re.search(r"[+-][0-9]", a))
        or re.search(r"[*,!]", a)
    ]
    assert not loose, (
        f"these atoms of the recorded pattern for {molecule['name']} do not fix degree, hydrogen "
        f"count and charge, or use a wildcard, 'or' or 'not': {loose}"
    )
    closures = len(re.findall(r"[0-9]", rest))
    assert closures % 2 == 0, f"unbalanced ring closures in the pattern for {molecule['name']}"
    assert len(atoms) - 1 + closures // 2 == molecule["bonds"], (
        f"the recorded pattern for {molecule['name']} has {len(atoms) - 1 + closures // 2} bonds, "
        f"the molecule {molecule['bonds']}; the pattern does not describe the whole molecule"
    )


def uncoloured_parts(svg: str, colour: str) -> tuple[int, int, list[str]]:
    """Walk the drawing; return the bonds and atoms seen, and the ids of those not in colour.

    CDK highlights by colouring: when everything matches it sets the colour on the enclosing
    group, otherwise it sets it on each matched bond line (stroke) and atom path (fill). Colours are
    inherited down the tree, so every drawn line of a bond and every path of an atom label is
    followed to the colour it ends up with.
    """
    colour = colour.upper()
    bonds = atoms = 0
    uncoloured: list[str] = []

    def drawn(element, attribute, inherited) -> list[str]:
        value = element.get(attribute, inherited)
        children = list(element)
        if not children:
            return [(value or "").upper()]
        return [v for child in children for v in drawn(child, attribute, value)]

    def walk(element, stroke, fill):
        nonlocal bonds, atoms
        stroke = element.get("stroke", stroke)
        fill = element.get("fill", fill)
        classes = (element.get("class") or "").split()
        if "bond" in classes:
            bonds += 1
            if any(v != colour for v in drawn(element, "stroke", stroke)):
                uncoloured.append(element.get("id", "a bond"))
            return
        if "atom" in classes:
            atoms += 1
            if any(v != colour for v in drawn(element, "fill", fill)):
                uncoloured.append(element.get("id", "an atom"))
            return
        for child in element:
            walk(child, stroke, fill)

    walk(ET.fromstring(svg.encode()), None, None)
    return bonds, atoms, uncoloured


@pytest.mark.parametrize("molecule", GOLDEN["molecules"], ids=[m["name"] for m in GOLDEN["molecules"]])
def test_the_drawn_molecule_has_the_recorded_structure(http, molecule):
    """Connectivity, hydrogen counts and charges, read from a highlighted drawing.

    The molecule is drawn with its recorded whole-molecule SMARTS pattern highlighted. If every
    bond and every labelled atom comes out in the highlight colour, the service drew exactly the
    recorded graph. The isomers and the ion that pass the bond, label and element counts above do
    not: the para isomer of aspirin, isocaffeine, ethoxide, acetaldehyde for ethanol, cyclohexane
    for benzene all leave the drawing uncoloured.
    """
    assert_pattern_is_complete(molecule)
    style = GOLDEN["highlight"]
    endpoint = CONFIG["depict_endpoint"].replace("/bow/", f"/{style['style']}/")
    resp = http.get(
        endpoint, params={"smi": molecule["smiles"], "sma": molecule["whole_molecule_smarts"]}
    )
    assert resp.status_code == 200, (
        f"{molecule['name']} with its pattern highlighted returned {resp.status_code}: "
        f"{resp.text[:200]}"
    )
    bonds, atoms, uncoloured = uncoloured_parts(resp.text, style["colour"])
    assert (bonds, atoms) == (molecule["bonds"], molecule["labelled_atoms"]), (
        f"the highlighted drawing of {molecule['name']} has {bonds} bonds and {atoms} labelled "
        f"atoms, recorded {molecule['bonds']} and {molecule['labelled_atoms']}"
    )
    assert not uncoloured, (
        f"{molecule['name']} ({molecule['smiles']}) was drawn with {len(uncoloured)} of "
        f"{bonds + atoms} bonds and labelled atoms outside the recorded structure "
        f"{molecule['whole_molecule_smarts']} ({uncoloured[:6]}); the service drew a different "
        "molecule with the same counts, such as an isomer"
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
