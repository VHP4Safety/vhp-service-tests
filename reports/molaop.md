# Molecular AOP services (group `molaop`)

Baseline run, 17 to 20 December 2026, from outside the hosting cluster. Four catalogued services:
molAOP Builder, molAOP Analyser, AOP-Suite and AOP-Builder. Forty-seven reference tests, all
passing; none is marked `heavy`.

An earlier, interrupted attempt at this group left tests, configuration, golden files and a draft
of this report on disk. All of it was checked against the live services again on 20 December and
kept: every pin it had recorded still holds, so nothing was re-recorded. What was added is listed
under "What was finished on 20 December" at the end.

These are software regression checks. Each one sends a fixed input and compares the answer with a
recorded reference, pinned to the software or data release behind it. Whether the mappings are
scientifically right is a curation question, answered by the confidence rubric inside the builder
and not by this suite.

| Service | Verdict | What is pinned |
| --- | --- | --- |
| molAOP Builder | pass | service 2.10.0, key-event snapshot 2026-12-09 (1611 events), KE 1115 in all three resources, AOP 472 coverage in all three resources, three GMT exports by export-revision and source-fingerprint |
| molAOP Analyser | warn | service 6.1.0, the 50-AOP inventory and its agreement with the builder, the four pages a user reaches |
| AOP-Suite | no-api | the bundled AOP-Wiki tables (525 AOPs, 1497 key events) by Last-Modified and digest, the Cytoscape canvas |
| AOP-Builder | unreachable | nothing: the catalogue record points at a source repository and no instance is served |

Request budget: the builder's own API documents a limit of 100 requests per hour per IP address. A
full run of this group makes about 36 requests to the builder, 8 to the analyser and 7 to
AOP-Suite, all sequential. Three runs within the hour would therefore cross the documented limit,
which the service does not currently enforce; a weekly run does not come close.

## molAOP Builder — pass

`https://molaop-builder.vhp4safety.nl/`, health at `/health`, read-only API at `/api/v1`, OpenAPI
document at `/api/v1/spec` (valid 3.0.3, `info.version: 1`), Swagger UI at `/api/docs`, GMT exports
at `/exports/gmt/{ke-wp,ke-go,ke-reactome}`.

Probed: the health endpoint, the four collection endpoints (`/mappings`, `/go-mappings`,
`/reactome-mappings`, `/aops`), the three resources for the reference key event, the kidney AOP's
coverage, the published API description, and all three GMT exports in full. Nothing was written:
the proposal, approval, export-regeneration and Zenodo routes were not touched.

Returned, at service version 2.10.0 on build `c243d03`:

- 455 KE-to-WikiPathways mappings, 358 KE-to-GO mappings and 13 KE-to-Reactome mappings, covering
  457 key events out of a 1611-event AOP-Wiki snapshot dated 2026-12-09; 380 of 548 AOPs carry at
  least one mapping.
- KE 1115 "Increase, Reactive oxygen species" maps to WP408 (Oxidative stress response) and WP5477
  (Molecular pathway for oxidative stress), to GO:0072593 and GO:1903409, and to R-HSA-3299685
  (Detoxification of Reactive Oxygen Species) — all at high confidence, all exactly as recorded.
- AOP 472 "DNA adduct formation leading to kidney failure", the case the deliverable's end-to-end
  test runs on, has 9 key events, 8 of them mapped: 8 with a WikiPathways mapping (20 mappings), 7
  with GO (8 mappings) and 7 with Reactome (10). Every identifier reproduced. The GO side is
  recorded key event by key event, for the reason in the next list, and its seven mapped key events
  were reconciled with the `go_ke_count` the builder reports in its AOP summary.
- The three GMT exports hold 455, 343 and 13 gene sets. KE 1115's sets came back with 33 genes for
  WP408, 49 for WP5477, 75 for GO:0072593, 15 for GO:1903409 and 37 for R-HSA-3299685, each
  reproducing its recorded digest over the sorted symbols.

Pinned, and where the pin comes from: the service version and the key-event snapshot date and size
from `/health`; the API version from the published description; for the exports, the builder's own
provenance lines — `export-revision`, a digest of the exported content, and `source-fingerprint`,
the count of approved mappings plus a digest over them plus the size and mtime of each annotation
file behind the genes. A changed mapping state or a reloaded annotation file moves the fingerprint,
so re-recording is deliberate and the failure message names which of the two moved. The `generated`
timestamp in the exports is deliberately not pinned: they are regenerated nightly whether or not
anything in them differs, and all three had been regenerated between 17 and 20 December with an
unchanged `export-revision`, which is the behaviour wanted.

The totals are checked within 20 per cent rather than exactly, because curation adds mappings. The
mappings of the reference key event and the identifiers of the kidney AOP are checked exactly: an
approved mapping is a curator's judgement and is not supposed to move on its own.

Found, worth recording rather than failing:

- **32 of the 455 KE-WP mappings name no proposer.** All were approved on or before 2026-03-03 and
  carry a bare username as approver (`marvinm2`) instead of the `github:`-prefixed identity used
  since; they predate the proposal workflow that records a proposer. The GO and Reactome sets are
  complete. The test holds 32 as a ceiling and additionally fails on any mapping approved after
  that date without a proposer, so the historical gap passes and a new one does not.
- **Seven mapped key events are absent from the current snapshot** (KE 1306, KE 134, KE 1419,
  KE 2405, KE 2408, KE 2410, KE 2412). The service detects and reports this itself in `/health`,
  which is the right behaviour; the test holds the number under 5 per cent of mapped key events.
- **`/go-mappings` cannot be filtered by AOP, and says nothing when asked to.** `/mappings` and
  `/reactome-mappings` both document and honour an `aop_id` parameter; `/go-mappings` documents no
  such parameter and ignores it, answering HTTP 200 with the whole 358-record collection. A client
  asking for one AOP's GO mappings therefore receives every mapping in the service and no warning,
  and a careless caller would report them as that AOP's. This is the one defect found that could put
  a wrong number in a report. The GO coverage of the kidney case is pinned per key event instead,
  and a test holds the current behaviour so that implementing the filter fails with instructions to
  re-record rather than passing silently.
- **Two Reactome gene sets carry non-human symbols.** `KE149_Increase_Inflammation_R-HSA-449147`
  ("Signaling by Interleukins") begins with a member literally named `8`, and
  `KE149_Increase_Inflammation_R-HSA-622312` ("Inflammasomes") ends with `fliC`, `fljB`, `hly` and
  `prgJ`, which are bacterial. They come from Reactome's own participant lists, so this is
  upstream, but an enrichment run against a human expression table will never match them. Both are
  now recorded as the known exceptions and a test fails on a new one, so an upstream fix passes.
- The shared contract layer **skips this service**, because `services.yaml` records `/api/docs`
  (the Swagger UI, HTML) under `docs:` and no `openapi:` URL. The document exists and validates;
  it is at `/api/v1/spec` and is served as `application/x-yaml`. Listed under shared changes needed;
  until it is made, the reference tests here check the document themselves.

## molAOP Analyser — warn

`https://molaop-analyser.vhp4safety.nl/`, health at `/health`, AOP inventory at `/api/aops`.
`services.yaml` records `api: none`, which is nearly right and is left alone.

The analyser is a session-based web application and has **no machine API for its results**. An
analysis starts with a POST of an expression table, runs server-side against a session, and comes
back as a rendered page; there is no way to ask it for the enrichment of a fixed input over HTTP
and receive a stable document. Starting one from a test would also be a real computation on a
shared service. So the enrichment statistics themselves — Fisher's exact and GSEA, FDR-corrected —
are **not tested here and cannot be, from outside**. That is the main gap in this group's coverage
and it is the reason for the warn verdict rather than a pass.

Probed: `/health`; `/api/aops`; the four pages a user reaches (`/`, `/documentation`, `/about`,
`/demos`); and a GET against each of the three analysis entry points (`/analyze`, `/preview`,
`/batch/analyze`) to confirm they remain POST-only. No analysis was started and no data was sent.

Returned, at service version 6.1.0 on build `0653caa`: a healthy service with a live database, and
an inventory of 50 AOPs ordered by mapping coverage, each with its key-event count and per-resource
coverage. AOP:472 came back as 9 key events, 8 mapped, with 8 WikiPathways, 7 GO_BP and 7 Reactome
— identical to what the builder reports for AOP 472, which is the substantive check here: both
services are views on the same curated mappings, and a stale analyser serving an inventory the
builder has moved past is the realistic failure. All four pages were served at their recorded size.

Pinned: the service version, the inventory's length and entry shape, three reference entries in
full (AOP:377, AOP:464, AOP:472), the ordering invariant, and the recorded page sizes with a
50 per cent floor so that a page which turned into an error page fails.

Found:

- **`/api/aops` is slow: 19.1 s and 24.9 s on two consecutive calls**, which is past the 30 s
  timeout of the suite's shared HTTP client in a bad run — one run of this group did fail that way
  before the test was given a client of its own. Later calls answered in about a second, so there is
  a cache and the cost is paid when it is cold. The test now uses a 90 s client and asserts the
  response time against a recorded budget of 45 s, so the slowness is reported rather than hidden.
  For a 50-row inventory derived from 826 mappings this is slow enough to be worth a look.
- The catalogue record claims `access.API: REST`. Two read-only JSON endpoints is a thin reading of
  that; everything a user actually does needs a session and a POST.

## AOP-Suite — no-api

`https://aopsuite.cloud.vhp4safety.nl/`. Catalogue record claims `access.API: "REST API, Flask"`.

That is the framework, not an API a client outside can use. Every route that builds or queries a
network (`/session/start`, `/add_aop_network_data`, `/load_and_show_genes`, …) needs a POST and a
server-side session, and the result comes back as rendered Cytoscape state. There is no OpenAPI
document, no version endpoint and no read-only JSON endpoint; `/openapi.json`, `/swagger.json`,
`/api/docs` and `/api/v1/aops` all return something other than JSON. Hence the no-api verdict,
asserted rather than assumed: a test fails the day any of those four starts serving JSON.

Probed: the landing page, the two bundled tables, and those four candidate API paths.

Returned: the landing page is titled "AOP Network Builder", loads Cytoscape and carries its `cy`
container. `/static/data/aopName.csv` holds 525 AOPs (63,261 bytes) and
`/static/data/keName.csv` holds 1497 key events (121,272 bytes), both as an identifiers.org IRI
and a name per row, both last modified 2 December 2026 15:59:12 GMT. Every row in both files
matches its expected IRI pattern.

Pinned: these tables are a snapshot of AOP-Wiki taken when the image was built, and they decide
which AOPs and key events a user can pick at all, so they are the data release of this service.
They carry no version of their own, so the pin is `Last-Modified` plus a SHA-256 digest of the
content and the exact row count. A rebuild against a newer AOP-Wiki release moves all three, and
the reference is re-recorded on purpose. The digest is checked separately from the date, so a file
that changed without its date changing fails with that said plainly.

Found:

- No version endpoint and no version in the catalogue record, so the only identity this deployment
  has is its bundled tables' timestamp. Everything else about it is unversioned from outside.
- Its table holds 525 AOPs against the builder's 548, and 1497 key events against the builder's
  1611-event snapshot of 9 December. The two services are built on AOP-Wiki releases a few weeks
  apart, which is visible to a user moving between them.
- No licence in the catalogue record (the shared metadata layer fails on this too).

## AOP-Builder — unreachable

Catalogued at `https://github.com/VHP4Safety/aop-builder`, with `instance.url` giving the same
repository and `instance.version: 1.0`. Partner: Hogeschool Utrecht.

There is no deployed instance. The record names a source repository in both fields, so there is
nothing to send a fixed input to and no output to record. The repository itself is public and
answers.

The evidence behind the unreachable verdict is the TLS certificate: a host that is really served
presents a certificate for its own name, and none of the candidate hosts under the platform domain
does. The test is written so that a handshake which starts succeeding fails it.

Found:

- The catalogue lists as a platform service something that is a repository, with no deployment and
  no DOI. For a catalogue a user browses to find services, that is a record that cannot be acted
  on. Either an instance is deployed, or the record says plainly that this is software to run
  yourself.

## Coverage gaps in this group

Stated so the deliverable does not read these tests as more than they are:

- The analyser's enrichment statistics are untested, for the reason given above. Testing them needs
  either a machine API that takes an expression table and returns a result document, or a test that
  runs inside the cluster.
- AOP-Suite's network assembly is untested for the same reason: session routes only.
- Nothing here tests whether a mapping is scientifically correct. The builder's confidence rubric
  and its curator-and-admin approval are the mechanism for that, and the tests check only that an
  approved mapping keeps being served with the confidence level and provenance it was approved with.

## Shared changes these tests need

Not made, because `services.yaml` and the shared layers belong to the whole suite:

1. `services.yaml`, `molaopbuilder`: add `openapi: https://molaop-builder.vhp4safety.nl/api/v1/spec`
   so the contract layer stops skipping this service. The document is a valid OpenAPI 3.0.3 and is
   served as `application/x-yaml`; `test_openapi_document_is_valid` parses with `yaml.safe_load`
   already, so no other change is needed.
2. `vhptests.client()`: the shared 30 s timeout is below the analyser's cold `/api/aops` response.
   Worked around here with a client of this module's own. A longer shared timeout, or a
   per-service timeout read from the configuration, would remove the workaround.
3. `services.yaml`, `molaopanalyser`: `api: none` is not quite right now that `/health` and
   `/api/aops` are served. A value between "none" and "REST" — the record is used by the contract
   layer to decide what to skip — would describe this service and others like it better.

## What was finished on 20 December

The group was inherited part-built. Everything already on disk was re-checked against the live
services and nothing was re-recorded: the builder still reports version 2.10.0 and the 2026-12-09
snapshot of 1611 key events, all three GMT exports still carry the recorded `export-revision` and
`source-fingerprint` (they had been regenerated overnight, at 01:05 on 20 December, with the
revision unchanged, which is the behaviour wanted), the analyser still reports 6.1.0 and its
50-AOP inventory, and AOP-Suite's two tables are unchanged since 2 December. Forty-two tests passed
as inherited.

Added:

1. **The GO coverage of the kidney AOP, which the draft had left out.** The report claimed every
   identifier of AOP 472 was reproduced, but only WikiPathways and Reactome were recorded; the
   `per_resource` block carried no GO entry. The cause turned out to be the `/go-mappings` filter
   defect above, which would have made a per-AOP query return the whole collection. The GO mappings
   of the case are now pinned per key event (eight mappings over seven of the eight mapped key
   events), reconciled with the summary count the builder publishes.
2. **A test that holds the `/go-mappings` filter behaviour**, so that the defect is recorded in the
   suite rather than only in this report, and so that fixing it is a named failure.
3. **A test over the gene symbols in every export**, allowing the two known Reactome sets with
   non-human members and failing on a new one.
Every value in the new GO block was read back from the service per key event rather than taken from
the collection-wide listing, which is paginated and does not show every key event on its first page.

Five tests, taking the group to 47. No golden file recorded before 20 December was changed; the two
that gained content gained new keys only.
