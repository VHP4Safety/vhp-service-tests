"""BridgeDb: a known identifier maps to the recorded cross-references, and a batch answers each
input separately.

The batch tests are the point of this module. BridgeDb has shipped a batch endpoint that returned
the same mapping set for every input, and that defect is invisible in a batch of one, invisible in
a batch whose inputs happen to map to the same thing, and invisible to any check that only looks at
the status code. Both batch shapes are exercised, because they are separate code paths and only one
of them was ever broken.

Everything is pinned to the mapping releases the service reports about itself, recorded in
reference/bridgedb/releases.json. A changed release is a reason to re-record the goldens on purpose,
in their own commit, not a failure of the service.
"""

from __future__ import annotations

import pytest

from vhptests import load_golden, service_config

SERVICE = "bridgedb"
CONFIG = service_config(SERVICE)
RELEASES = load_golden(SERVICE, "releases.json")


def parse_xrefs(text: str) -> list[tuple[str, str]]:
    """GET /xrefs returns `identifier<TAB>datasource` per line."""
    rows = []
    for line in text.strip().splitlines():
        identifier, _, datasource = line.partition("\t")
        rows.append((identifier.strip(), datasource.strip()))
    return rows


def parse_batch(text: str) -> dict[str, dict]:
    """A batch returns `queryId<TAB>sourceDatasource<TAB>code:id,code:id,...` per line."""
    out = {}
    for line in text.strip().splitlines():
        parts = line.split("\t")
        assert len(parts) == 3, f"batch line is not three columns: {line!r}"
        query, datasource, results = parts
        if results.strip() == "N/A":
            mapped = []
        else:
            mapped = [r.split(":", 1)[1] for r in results.split(",") if r.strip()]
        out[query] = {"datasource": datasource, "mapped": mapped}
    return out


# --- the releases everything below is pinned to ------------------------------------------------


def test_the_loaded_mapping_releases_are_the_recorded_ones(http):
    """If this fails, the goldens beside it describe a different dataset than the live service."""
    resp = http.get(CONFIG["config_endpoint"])
    assert resp.status_code == 200, f"/config returned {resp.status_code}"
    runtime = dict(
        line.split("\t", 1) for line in resp.text.strip().splitlines() if "\t" in line
    )
    for key, want in RELEASES["runtime"].items():
        assert runtime.get(key) == want, (
            f"{key} is {runtime.get(key)!r}, recorded {want!r}; re-record "
            "reference/bridgedb/releases.json on purpose"
        )

    resp = http.get(CONFIG["base"] + CONFIG["properties_path"])
    assert resp.status_code == 200, f"{CONFIG['properties_path']} returned {resp.status_code}"
    # The dump is `key<TAB>value` lines, one run per loaded mapping file, each run opening with
    # DATASOURCENAME. The runs are not separated by anything else, so that key is the delimiter.
    blocks: list[dict[str, str]] = []
    for line in resp.text.splitlines():
        if "\t" not in line:
            continue
        key, value = line.split("\t", 1)
        if key == "DATASOURCENAME" or not blocks:
            blocks.append({})
        blocks[-1][key] = value
    for which in ("gene_mapping_release", "metabolite_mapping_release"):
        want = RELEASES[which]
        matching = [
            b for b in blocks
            if b.get("DATASOURCENAME") == want["datasource"]
            and b.get("SERIES") == want["series"]
        ]
        assert matching, (
            f"no {want['datasource']} / {want['series']} mapping file is loaded any more; "
            f"the live service lists {sorted({b.get('DATASOURCENAME', '') for b in blocks})}"
        )
        loaded = matching[0]
        assert loaded.get("DATASOURCEVERSION") == want["version"], (
            f"{which} moved from {want['version']} to {loaded.get('DATASOURCEVERSION')}; "
            "re-record the goldens in this directory on purpose"
        )
        assert loaded.get("BUILDDATE") == want["builddate"], (
            f"{which} build date moved from {want['builddate']} to {loaded.get('BUILDDATE')}"
        )


# --- single lookups ------------------------------------------------------------------------


def test_a_gene_symbol_maps_to_the_recorded_identifiers(http):
    golden = load_golden(SERVICE, "human_hgnc_tp53.json")
    query = golden["query"]
    base = f"{CONFIG['base']}{CONFIG['xrefs_path']}/{query['systemCode']}/{query['identifier']}"

    for code, want in golden["targets"].items():
        resp = http.get(f"{base}/{code}")
        assert resp.status_code == 200, f"{base}/{code} returned {resp.status_code}"
        rows = parse_xrefs(resp.text)
        assert rows, f"{query['identifier']} to {code} came back empty"
        datasources = {d for _, d in rows}
        assert datasources == {want["datasource"]}, (
            f"{code} results are labelled {sorted(datasources)}, recorded {want['datasource']!r}"
        )
        identifiers = [i for i, _ in rows]
        if "identifiers" in want:
            # One-to-one mappings: asserted exactly.
            assert sorted(identifiers) == sorted(want["identifiers"]), (
                f"{query['identifier']} to {code} returned {sorted(identifiers)}, "
                f"recorded {sorted(want['identifiers'])}"
            )
        else:
            # One-to-many (UniProt isoforms): the canonical accession exactly, the count loosely.
            missing = set(want["must_contain"]) - set(identifiers)
            assert not missing, (
                f"{query['identifier']} to {code} no longer returns {sorted(missing)}, which is "
                "the canonical accession and cannot go missing from a correct mapping"
            )
            assert abs(len(identifiers) - want["count"]) <= want["count_tolerance"], (
                f"{query['identifier']} to {code} returned {len(identifiers)} identifiers, "
                f"recorded {want['count']} (tolerance {want['count_tolerance']})"
            )

    resp = http.get(base)
    assert resp.status_code == 200, f"{base} returned {resp.status_code}"
    total = len(parse_xrefs(resp.text))
    assert abs(total - golden["total_xrefs_all_targets"]) <= golden["total_xrefs_tolerance"], (
        f"the unrestricted lookup returned {total} cross-references, recorded "
        f"{golden['total_xrefs_all_targets']} (tolerance {golden['total_xrefs_tolerance']}); a "
        "large drop means a mapping file failed to load"
    )


def test_a_metabolite_maps_to_the_recorded_identifiers(http):
    """Caffeine by ChEBI. Every recorded identifier was checked against its source database, so
    this asserts that the mapping is right and not only that it is unchanged. The comparison runs
    both ways: a cross-reference lost and one gained are both reported, since a gained one could be
    another compound's identifier attached to caffeine."""
    golden = load_golden(SERVICE, "human_chebi_caffeine.json")
    query = golden["query"]
    base = (
        f"{CONFIG['base']}{CONFIG['xrefs_path']}"
        f"/{query['systemCode']}/{query['identifier']}"
    )

    resp = http.get(base)
    assert resp.status_code == 200, f"{base} returned {resp.status_code}"
    live = {(i, d) for i, d in parse_xrefs(resp.text)}
    recorded = {(i, d) for i, d in golden["xrefs"]}
    missing = recorded - live
    assert not missing, (
        f"caffeine no longer maps to {sorted(missing)}; these were verified against their source "
        "databases, so a disappearance is a lost mapping file, not a correction"
    )
    extra = live - recorded
    assert not extra, (
        f"caffeine now also maps to {sorted(extra)}, which the reference does not have. The "
        "metabolite release is pinned above, so under the same release this is a mapping that "
        "appeared from nowhere, possibly another compound's; check each against its source "
        "database before adding it to the reference"
    )

    for code, want in golden["targets"].items():
        resp = http.get(f"{base}/{code}")
        assert resp.status_code == 200, f"{base}/{code} returned {resp.status_code}"
        identifiers = [i for i, _ in parse_xrefs(resp.text)]
        assert sorted(identifiers) == sorted(want), (
            f"caffeine to {code} returned {sorted(identifiers)}, recorded {sorted(want)}"
        )


# --- batches: the real regression risk ---------------------------------------------------------


def test_a_single_source_batch_answers_each_input_separately(http):
    """POST /Human/xrefsBatch/H/targetDs with bare symbols, one per line.

    Three symbols that map to three different genes. If every input comes back with the same set,
    or with the union of all three, the batch has regressed to the defect this service shipped once.
    """
    golden = load_golden(SERVICE, "human_hgnc_batch.json")["single_source"]
    body = "\n".join(golden["identifiers"]) + "\n"

    for code, want in golden["targets"].items():
        resp = http.post(
            CONFIG["base"] + CONFIG["batch_single_source_path"],
            params={"targetDs": code},
            content=body,
            headers={"Content-Type": "text/plain"},
        )
        assert resp.status_code == 200, (
            f"batch to {code} returned {resp.status_code}: {resp.text[:200]}"
        )
        rows = parse_batch(resp.text)

        assert sorted(rows) == sorted(golden["identifiers"]), (
            f"the batch answered for {sorted(rows)}, asked about {sorted(golden['identifiers'])}"
        )
        for query, mapped in want.items():
            assert sorted(rows[query]["mapped"]) == sorted(mapped), (
                f"{query} to {code} came back as {sorted(rows[query]['mapped'])}, "
                f"recorded {sorted(mapped)}"
            )
            assert rows[query]["datasource"] == golden["datasource"], (
                f"{query} is labelled source {rows[query]['datasource']!r}, "
                f"recorded {golden['datasource']!r}"
            )

        answers = [tuple(sorted(r["mapped"])) for r in rows.values()]
        assert len(set(answers)) == len(answers), (
            f"the batch gave the same answer to different inputs: {rows}. Three different genes "
            "cannot share one mapping; this is the batch defect, not a data change"
        )


def test_a_per_line_batch_takes_the_source_from_each_line(http):
    """POST /Human/xrefsBatch/targetDs with `identifier<TAB>systemCode` lines.

    The other batch shape, and a stricter test of the same property: the two inputs are the same
    gene reached from two different source databases, so a batch that mixed its inputs would return
    both source labels for both lines.
    """
    golden = load_golden(SERVICE, "human_hgnc_batch.json")["per_line"]
    body = "".join(f"{identifier}\t{code}\n" for identifier, code in golden["lines"])

    for code, want in golden["targets"].items():
        resp = http.post(
            CONFIG["base"] + CONFIG["batch_per_line_path"],
            params={"targetDs": code},
            content=body,
            headers={"Content-Type": "text/plain"},
        )
        assert resp.status_code == 200, (
            f"per-line batch to {code} returned {resp.status_code}: {resp.text[:200]}"
        )
        rows = parse_batch(resp.text)

        assert sorted(rows) == sorted(i for i, _ in golden["lines"]), (
            f"the batch answered for {sorted(rows)}, asked about "
            f"{sorted(i for i, _ in golden['lines'])}"
        )
        for query, mapped in want.items():
            assert sorted(rows[query]["mapped"]) == sorted(mapped), (
                f"{query} to {code} came back as {sorted(rows[query]['mapped'])}, "
                f"recorded {sorted(mapped)}"
            )
        for query, datasource in golden["datasources"].items():
            assert rows[query]["datasource"] == datasource, (
                f"{query} was read as coming from {rows[query]['datasource']!r}, but the request "
                f"said {datasource!r}; the batch is not reading the per-line system code"
            )


def test_the_two_batch_shapes_agree_with_the_single_lookup(http):
    """The same question asked three ways gives the same answer.

    A batch that quietly answers from a different mapping file than the single lookup would pass
    both tests above and still be wrong. So TP53 is mapped to Entrez Gene three times against the
    live service, by single lookup, by single-source batch and by per-line batch, and the three
    live answers are compared with each other before any of them is compared with the reference.
    Comparing each with the reference alone would not test that the paths agree.
    """
    single = load_golden(SERVICE, "human_hgnc_tp53.json")
    recorded = sorted(single["targets"]["L"]["identifiers"])

    url = f"{CONFIG['base']}{CONFIG['xrefs_path']}/H/TP53/L"
    resp = http.get(url)
    assert resp.status_code == 200, f"{url} returned {resp.status_code}"
    from_single = sorted(i for i, _ in parse_xrefs(resp.text))

    resp = http.post(
        CONFIG["base"] + CONFIG["batch_single_source_path"],
        params={"targetDs": "L"},
        content="TP53\n",
        headers={"Content-Type": "text/plain"},
    )
    assert resp.status_code == 200, f"single-source batch of one returned {resp.status_code}"
    from_single_source = sorted(parse_batch(resp.text)["TP53"]["mapped"])

    resp = http.post(
        CONFIG["base"] + CONFIG["batch_per_line_path"],
        params={"targetDs": "L"},
        content="TP53\tH\n",
        headers={"Content-Type": "text/plain"},
    )
    assert resp.status_code == 200, f"per-line batch of one returned {resp.status_code}"
    from_per_line = sorted(parse_batch(resp.text)["TP53"]["mapped"])

    assert from_single == from_single_source == from_per_line, (
        f"TP53 to Entrez Gene: the single lookup returns {from_single}, the single-source batch "
        f"{from_single_source} and the per-line batch {from_per_line}; the three paths disagree"
    )
    assert from_single == recorded, (
        f"all three paths agree on {from_single} for TP53 to Entrez Gene, recorded {recorded}"
    )


@pytest.mark.parametrize("system_code", ["H", "En"])
def test_an_unknown_identifier_is_reported_as_unmapped_not_invented(http, system_code):
    """An identifier that does not exist must come back empty, not with somebody else's mappings.

    The service answers 204 No Content rather than 404, which is a defensible reading of "the
    identifier is valid, there is nothing to map"; the status is accepted either way and the body
    is the real check.
    """
    resp = http.get(f"{CONFIG['base']}{CONFIG['xrefs_path']}/{system_code}/NOTAGENE12345")
    assert resp.status_code in (200, 204, 404), f"unknown identifier returned {resp.status_code}"
    assert resp.text.strip() == "" or parse_xrefs(resp.text) == [], (
        f"an identifier that does not exist came back with cross-references: {resp.text[:200]}"
    )
