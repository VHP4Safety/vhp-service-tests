"""molAOP Builder: the GMT gene-set exports, pinned to the builder's own provenance lines.

The exports are the output the rest of the workflow consumes: the analyser's enrichment step and
the deliverable's kidney end-to-end test both read gene sets from here. A gene set is a key event
plus a pathway or term plus the genes behind it, so three things can move independently - the
approved mappings, the annotation files the genes come from, and the exporter itself.

The builder already states all three at the top of every export:

    # resource: KE-WP
    # export-revision: <digest of the exported content>
    # source-fingerprint: <approved mappings>:<digest over them>|<annotation file>:<size>:<mtime>;...
    # generated: <timestamp>

Those are the pins used here, which is why this test does not need a release number invented for it:
a changed mapping state or a reloaded annotation file changes the fingerprint, and the failure names
which of the two moved. The `generated` timestamp changes on every regeneration and is deliberately
not pinned - the export is rebuilt nightly whether or not anything in it differs.

Gene membership is checked by a digest over the sorted gene symbols, so a reordered export passes
and a changed gene set does not.
"""

from __future__ import annotations

import hashlib

import pytest

from vhptests import load_golden, service_config

SERVICE = "molaopbuilder"
CONFIG = service_config(SERVICE)["reference"]
GOLDEN = load_golden(SERVICE, "gmt_exports.json")

# How the recorded gene_fingerprint is computed: SHA-256 over the sorted symbols, one per line.
FINGERPRINT_LENGTH = 16


def gene_fingerprint(genes) -> str:
    return hashlib.sha256("\n".join(sorted(genes)).encode()).hexdigest()[:FINGERPRINT_LENGTH]


def parse_gmt(text: str):
    """Split a GMT export into its provenance header and its gene sets."""
    provenance, gene_sets = {}, {}
    for line in text.splitlines():
        if not line.strip():
            continue
        if line.startswith("#"):
            if ":" in line:
                key, _, value = line[1:].partition(":")
                provenance.setdefault(key.strip(), value.strip())
            continue
        name, description, *genes = line.split("\t")
        gene_sets[name] = (description, genes)
    return provenance, gene_sets


@pytest.fixture(scope="module", params=sorted(GOLDEN["resources"]))
def export(request, http):
    resource = request.param
    resp = http.get(f"{CONFIG['gmt_base']}/{resource}")
    assert resp.status_code == 200, f"/exports/gmt/{resource} returned {resp.status_code}"
    assert resp.headers.get("content-type", "").startswith("text/plain"), (
        f"the GMT export came back as {resp.headers.get('content-type')!r}, not plain text"
    )
    provenance, gene_sets = parse_gmt(resp.text)
    return resource, GOLDEN["resources"][resource], provenance, gene_sets


def test_the_export_declares_the_recorded_mapping_state(export):
    """The pin itself: export revision and source fingerprint, as the builder states them."""
    resource, recorded, provenance, _ = export
    assert provenance.get("resource") == recorded["resource"], (
        f"{resource}: the export calls itself {provenance.get('resource')!r}, recorded "
        f"{recorded['resource']!r}"
    )
    assert provenance.get("export-revision") == recorded["export_revision"], (
        f"{resource}: export-revision is {provenance.get('export-revision')}, recorded "
        f"{recorded['export_revision']}; the exported content has changed, so re-record "
        f"reference/{SERVICE}/gmt_exports.json on purpose"
    )
    assert provenance.get("source-fingerprint") == recorded["source_fingerprint"], (
        f"{resource}: source-fingerprint is\n  {provenance.get('source-fingerprint')}\nrecorded\n  "
        f"{recorded['source_fingerprint']}\nthe leading number is the count of approved mappings "
        "and the rest identifies the annotation files behind the genes; whichever moved, the gene "
        "sets below rest on different data than when they were recorded"
    )
    assert provenance.get("generated"), f"{resource}: the export carries no generation timestamp"


def test_the_export_holds_the_recorded_number_of_gene_sets(export):
    resource, recorded, _, gene_sets = export
    assert len(gene_sets) == recorded["gene_set_count"], (
        f"{resource}: {len(gene_sets)} gene sets, recorded {recorded['gene_set_count']}"
    )


def test_the_reference_gene_sets_hold_the_recorded_genes(export):
    """KE 1115's gene sets in this resource: description, size and a digest over the symbols."""
    resource, recorded, _, gene_sets = export
    for name, want in recorded["reference_gene_sets"].items():
        assert name in gene_sets, (
            f"{resource}: the gene set {name} is gone from the export; its mapping was approved, "
            "so it should still be exported"
        )
        description, genes = gene_sets[name]
        assert description == want["description"], (
            f"{name}: described as {description!r}, recorded {want['description']!r}"
        )
        assert len(genes) == want["gene_count"], (
            f"{name}: {len(genes)} genes, recorded {want['gene_count']}; the annotation behind "
            "this term has changed"
        )
        assert gene_fingerprint(genes) == want["gene_fingerprint"], (
            f"{name}: the gene symbols differ from the recorded set; the digest over the sorted "
            f"symbols is {gene_fingerprint(genes)}, recorded {want['gene_fingerprint']}"
        )
        for sentinel in want["sentinel_genes"]:
            assert sentinel in genes, f"{name}: {sentinel} is no longer in the gene set"


def test_every_gene_set_is_usable_as_a_gene_set(export):
    """A GMT line with no genes, or with a name that does not carry its key event, is not usable
    by the enrichment step downstream. Both have to hold for every line, not only the reference
    ones, because a partial export is the failure that would otherwise pass unnoticed."""
    resource, _, _, gene_sets = export
    empty = [name for name, (_, genes) in gene_sets.items() if not genes]
    assert not empty, f"{resource}: {len(empty)} gene sets are empty, e.g. {empty[:5]}"

    unnamed = [name for name in gene_sets if not name.startswith("KE")]
    assert not unnamed, (
        f"{resource}: {len(unnamed)} gene-set names do not start with their key event, so they "
        f"cannot be traced back to one: {unnamed[:5]}"
    )
    singletons = [name for name, (_, genes) in gene_sets.items() if len(genes) < 3]
    assert len(singletons) <= 0.05 * len(gene_sets), (
        f"{resource}: {len(singletons)} of {len(gene_sets)} gene sets hold fewer than three "
        f"genes, which no enrichment test can use: {singletons[:5]}"
    )


def test_the_exported_symbols_are_human_gene_symbols(export):
    """What the gene sets are made of. Downstream these are matched against a human expression
    table, so a member that is not a human symbol can never match and quietly shrinks the set that
    the enrichment test is really run on.

    Two Reactome sets carry such members today, from Reactome's own participant lists. They are
    recorded as the known exceptions rather than pinned as correct: this test allows them and fails
    on any new one, so fixing them upstream passes and a new leak does not. A symbol counts as
    suspect when it does not begin with an upper-case letter, which leaves C9orf72 and its kind
    alone.
    """
    resource, _, _, gene_sets = export
    known = GOLDEN["non_human_symbols"]["known"][resource]
    suspect = {
        name: sorted(g for g in genes if not g[:1].isupper())
        for name, (_, genes) in gene_sets.items()
    }
    suspect = {name: genes for name, genes in suspect.items() if genes}

    new = {name: genes for name, genes in suspect.items() if name not in known}
    assert not new, (
        f"{resource}: {len(new)} gene sets carry members that are not human gene symbols and were "
        f"not recorded as known: {dict(list(new.items())[:3])}"
    )
    grown = {
        name: sorted(set(genes) - set(known[name])) for name, genes in suspect.items()
    }
    grown = {name: genes for name, genes in grown.items() if genes}
    assert not grown, (
        f"{resource}: a known gene set has gained further non-human members: {grown}"
    )
