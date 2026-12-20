# AOP knowledge stack (group `aop-knowledge`)

Baseline run for D1.3.3, completed 20 December 2026 from outside the hosting cluster. The AOP-Wiki
and WikiPathways reference outputs were recorded on 17 December and re-checked today; the
glossary and the Snorql explorer were recorded on 20 December. Five services: the AOP-Wiki RDF
SPARQL endpoint behind the Snorql UI, the AOP-Wiki REST API, the AOP-Wiki RDF Dashboard, the
WikiPathways AOP Portal and the VHP4Safety Glossary. Thirty-two reference tests, thirty-one
passing and one failing on purpose; none is marked `heavy`.

These are software regression checks. Each sends a fixed input and compares the answer with a
recorded reference, pinned to the data release behind it. Whether the content is scientifically
right is Part A of the deliverable and is not tested here.

Three of the five services sit on data that is reloaded on a schedule, so every reference output
records the release it was taken from and the tests say which part of an answer may move:

- fixed, asserted exactly: the named graphs of an endpoint, the key events and relationships of an
  OECD-endorsed AOP, the entity counts at a past quarterly snapshot, the labels of named glossary
  terms, the title and organism of a named pathway;
- moving, asserted within a 10% tolerance and against a release that may not go backwards: dataset
  totals, the size of the WikiPathways AOP collection, the node and interaction counts of a
  pathway that curators still edit.

The weekly reload moved while this group was being built, which is the proof that the pinning
works: the goldens were recorded at AOP-Wiki RDF release 2026.12.14 and the tests pass unchanged
against 2026.12.19, the release live today. The only count that moved at all was the number of
genes in the API's dataset summary, 2758 at the reference run and 2759 today, which is inside the
10% tolerance and outside it would have been a real finding.

| Service | Verdict | What is pinned |
| --- | --- | --- |
| AOP-Wiki Snorql UI + SPARQL endpoint | pass | release 2026.12.14, five named graphs, 604 AOPs / 1611 KEs / 2393 KERs, the full structure of AOP 42; the explorer page, its three scripts and its 61 curated example queries at release 2026.12.19 |
| AOP-Wiki API | pass | release 2026.12.14-ff4e699, six entity counts, licence and SPARQL endpoint, the 8 KEs and 12 KERs of AOP 42 |
| AOP-Wiki RDF Dashboard | pass | snapshot 2026-10-01 of 35, the frozen counts at that snapshot, the series start 2018-04-01 |
| WikiPathways AOP Portal | warn | WikiPathways RDF 20261210, 125 pathways tagged `Curation:AOP`, WP4945 and the kidney WP4944 |
| VHP4Safety Glossary | warn (one deliberate failure) | the file's ETag and Last-Modified, 477 classes, the two terms every catalogue record uses |

Configuration: `services.d/aop-knowledge.yaml`. Reference outputs: `reference/<service id>/`.
Re-record with `.venv/bin/python tests/reference/aop-knowledge/record_goldens.py [<service id> ...]`.

## AOP-Wiki Snorql UI + SPARQL endpoint — pass

`https://aopwiki.rdf.bigcat-bioinformatics.org/`, SPARQL at `/sparql`.

Probed: the VoID graph for the release, the list of named graphs, the three entity counts, and the
molecular initiating event, adverse outcome, key events and key event relationships of AOP 42.

Returned: release 2026.12.14 (created 2026-12-14) at the reference run, 2026.12.19 when the tests
were written. Five named graphs, including the service description and the
`.well-known/sparql-examples` graph the Snorql UI reads its example queries from. 604 AOPs, 1611
key events and 2393 key event relationships, unchanged across the reload. AOP 42, "Inhibition of
Thyroperoxidase and Subsequent Adverse Neurodevelopmental Outcomes in Mammals", came back with
8 key events and 12 relationships, MIE 279 (Thyroperoxidase, Inhibition) and AO 402 (Cognitive
function, decreased).

Pinned: AOP 42 is OECD endorsed and out of curation, so its membership is a fixed answer that a
weekly reload must not touch; it is asserted exactly, labels included. A fifth test checks the
recorded answer against itself — every relationship has to join two key events of the same AOP —
so the exact comparisons cannot pass by being wrong in the same way as the reference.

The Snorql explorer itself, which is the half of this catalogue record a person rather than a
program reaches, is probed separately (`test_aopwiki_snorql_ui.py`, reference output
`reference/aopwiki/snorql_ui.json`). The page at the catalogue URL is "AOP-Wiki RDF Explorer",
10,274 bytes, and it is a client-side application: its endpoint box, query editor, send button,
result panel and example browser are empty elements that three scripts fill in
(`assets/js/sparql.js`, `assets/js/examples-index.js`, `assets/codemirror/sparql.js`, all served
as `text/javascript`). All three are fetched and their sizes checked, because an endpoint that
answers every query behind a page that has lost its assets is an HTTP 200 with nothing working,
and nothing else in the suite would see it. The explorer's example queries are not in the page:
the endpoint publishes 61 of them as SHACL `sh:select` in its
`.well-known/sparql-examples` graph, so they are counted over SPARQL. Losing that graph empties
the example browser without any other symptom.

Worth recording rather than failing:

- The endpoint answers a SPARQL query over GET without a content negotiation quirk and returns
  `application/sparql-results+json` as asked. Nothing in this group had to fall back to POST.
- The explorer page carries no release of its own; the version it shows is fetched from the
  endpoint by script. The reference output therefore stamps the endpoint's release, 2026.12.19,
  next to a page whose own identity is only its title and its assets.

## AOP-Wiki API — pass

`https://aopwiki.rdf.bigcat-bioinformatics.org/api/`, OpenAPI 3.1.0 document at
`/api/openapi.json` (35 paths, validates), interactive docs at `/api/docs`.

Probed: `/v1/dataset`, `/v1/aops/42/key-events`, `/v1/aops/42/kers`, and `/v1/key-events/279/aops`
as a second route to the same fact.

Returned: release 2026.12.14 in the body and `2026.12.14-ff4e699` in the `X-Dataset-Version`
header, with the generating commit, the CC BY-SA 4.0 licence and the SPARQL endpoint named in the
payload. Six entity counts: 604 AOPs, 1611 key events, 2393 KERs, 443 chemicals, 2758 genes,
768 stressors. AOP 42 came back with the same 8 key events as the SPARQL route, each carrying its
biological level and its role in the pathway (mie, ke, ao), and the same 12 relationships.

Pinned: the key events exactly, with level and role; the relationships exactly as upstream and
downstream pairs; the licence and endpoint strings exactly; the counts within tolerance.

The test that matters most for the platform is `test_api_and_sparql_agree_on_the_same_counts`: the
API and its own SPARQL endpoint read one store, and a consumer should get one answer from either.
They agree exactly.

Worth recording rather than failing:

- The catalogue record for this service has no DOI, and the shared metadata test fails on it
  (`test_has_doi[aopwikiapi]`). The API is new enough that this is plausibly just not minted yet.
- Every response carries an `ETag` and `Cache-Control`, so conditional requests work; the suite
  does not use them, but a downstream service could.

## AOP-Wiki RDF Dashboard — pass

`https://aopwiki-dashboard.vhp4safety.nl/`, figures at `/api/plot/<name>`, the data behind a
figure at `/download/<name>`, the snapshot series at `/api/versions`.

Probed: the version series, the rendered figure for `aop_entity_counts_absolute`, and the CSV
export behind it.

Returned: 35 quarterly snapshots from 2018-04-01 to 2026-10-01, each with the named graph it is
served from. The export carries a commented header naming its data source
(`https://aopwiki-multirdf.vhp4safety.nl/sparql`, the dashboard's own multi-version endpoint, not
the weekly reload) and 140 rows; at snapshot 2026-10-01 it gives 599 AOPs, 1602 KEs, 2381 KERs and
757 stressors. `/api/plot/<name>` returns JSON with an `html` key holding a Plotly figure.

Pinned: this is the strongest reference in the group. A past quarterly snapshot is frozen history,
so the counts at 2026-10-01 are asserted *identical*, not merely close — if they move, the
dashboard is reading a different graph or recomputing the past under its readers. The start of the
series, 2018-04-01, is asserted too, because losing it silently shortens every trend drawn.

Worth recording rather than failing:

- The dashboard's newest snapshot (2026-10-01) lags the live AOP-Wiki RDF release (2026.12.19) by
  a quarter, by design. A reader comparing a dashboard figure with a SPARQL count will find them
  different; the two are pinned separately here for exactly that reason.
- The catalogue record has no DOI, and the shared metadata test fails on it
  (`test_has_doi[aopwiki_rdf_dashboard]`).
- The rendered figure is checked only for being a Plotly figure that names the same entities as
  its own export. Comparing the plotted values with the export would mean parsing the embedded
  JSON out of the HTML, which is more coupling to Plotly's output than a regression test should
  carry.

## WikiPathways AOP Portal — warn

Catalogue URL `https://aop.wikipathways.org/`; machine-readable route
`https://sparql.wikipathways.org/sparql`.

Probed: the catalogue URL, the page it points at, the VoID graph for the release, the size of the
AOP collection, and two named pathways.

Returned: the catalogue URL is **not the portal**. It serves a 605-byte redirect stub whose only
content is a canonical link, a `location=` script and a meta refresh, all pointing at
`https://wikipathways.org/communities/aop.html`. There is no API at that host at all. The
community page itself answers 200 with the AOP collection on it. Over SPARQL: WikiPathways RDF
release 20261210, 125 pathways tagged `wp:Curation:AOP`. WP4945 ("Mitochondrial complex I
inhibition leading to parkinsonian motor deficits", revision r137837) has 16 data nodes and 17
interactions; WP4944 ("Mitochondrial complex I inhibition leading to chemical-induced Fanconi
syndrome", r129304), the kidney member of the collection and the one the kidney strand of D1.3.3
uses, has 20 data nodes and 22 interactions.

Pinned: the release; the collection size and the per-pathway node and interaction counts within
tolerance, because curators still edit these; the titles and organisms exactly. The pathway
revision is recorded and reported in the failure message but not asserted, since an edit moves it
legitimately.

Findings:

- **The catalogue URL is a client-side redirect stub.** Anything that follows HTTP redirects —
  `curl`, an RDF client, this suite's own client with `follow_redirects=True` — stays on the stub
  and sees a 200 with no content. Only a browser that runs the script or honours the meta refresh
  reaches the portal. A server-side 301 at `aop.wikipathways.org` would fix it for every client;
  short of that, the catalogue record should point directly at
  `https://wikipathways.org/communities/aop.html`. This is why the verdict is warn and not pass:
  the service is fine, its catalogue entry is not.
- The stub still carries the comment it was copied from: `replace daphnia in the next 6 HTML lines
  to state the new subdomain`. Cosmetic, upstream at WikiPathways, not ours to fix.
- The catalogue record names "SPARQL endpoint" as this service's API but gives no URL for it. The
  endpoint is in `services.d/aop-knowledge.yaml` instead.

## VHP4Safety Glossary — warn, with one test left failing

`https://glossary.vhp4safety.nl/`, ontology file at `/glossary.owl`.

Probed: the front page, the ontology file, and a per-term URI (`/VHP0000023`).

Returned: no query API, as the catalogue says. The front page is a 788 KB static rendering of the
whole glossary; a per-term URI answers 404, so the only machine-readable route is downloading the
file. The file holds 477 `owl:Class` terms, 419 of them with VHP identifiers, each with an
`rdfs:label`, usually a description and a contributor. Both terms every catalogue service record
dereferences resolve: VHP0000156 "Toxicodynamics (Process Flow Step)" as stage and VHP0000023
"Adverse Outcome Pathway" (abbreviation AOP) as substage.

Pinned: the file carries no version, so the reference is pinned by `Last-Modified`
(Thu, 19 Nov 2026 10:49:24 GMT) and `ETag`. An edit to the glossary makes `test_ontology_is_pinnable`
xfail with the new validators rather than fail, so a legitimate edit reads as "re-record me" and
not as a broken service. The class counts are checked within tolerance and the two pinned labels
exactly.

Findings:

- **The ontology file is served with the wrong content type and the wrong extension.** The bytes
  are Turtle — it begins `@prefix biopax: ...` — but the file is named `glossary.owl` and served as
  `application/rdf+xml`. Any client that trusts either signal fails to parse it; `rdflib` guessing
  the format from the URL or the header gets RDF/XML and raises. `glossary.ttl` does not exist
  (404). `test_ontology_content_type_matches_the_serialisation` is **left failing** to track this:
  it is the only failing test in the group, and it fails with a message saying what to change.
  The fix is one line of server configuration, or publishing the file as `glossary.ttl`.
- The glossary mints identifiers in two styles in one namespace: 419 terms are `VHP0000123`, and
  58 are Wikibase-style `Q4848`, `Q80`, `Q2026`. They are not a separate vocabulary — both sit
  under `https://vhp4safety.github.io/glossary#`. Worth a question to the glossary curators; it
  makes "is this a VHP term?" an unanswerable question from the identifier alone. The count of
  each is recorded, so a drift in the ratio shows up.
- No per-term dereferencing, which is recorded as an assertion (`test_the_glossary_has_no_query_api`
  asserts the 404) so that gaining one is noticed rather than missed. Every catalogue record points
  at `https://vhp4safety.github.io/glossary#VHP...`, a GitHub Pages URI with a fragment, so the
  identifiers are not resolvable to a machine-readable description of one term anywhere.
- `test_every_glossary_identifier_used_by_the_catalogue_resolves` checks the other half of the
  dependency: all 13 glossary identifiers used across the vendored catalogue records are defined
  in the glossary. They are, today.

## What was inherited and what changed today

An earlier, interrupted run of this build left the configuration fragment, the five test modules,
the recorder script, this report and six of the seven reference outputs on disk. All of it was
read before anything was written, and it was checked rather than taken on trust:

- Every recorded value was re-probed live today. The AOP-Wiki RDF release has moved from the
  2026.12.14 the goldens were recorded at to 2026.12.19, and every test still passes against it,
  so **no golden file was re-recorded**. The counts, the five named graphs, the structure of
  AOP 42, the frozen dashboard snapshot, the WikiPathways release and collection size and the
  glossary's ETag and Last-Modified are all exactly as recorded.
- The findings the inherited report states were verified independently: `aop.wikipathways.org`
  still answers 200 with the same 605-byte redirect stub, `glossary.owl` is still Turtle served as
  `application/rdf+xml`, and the two missing-DOI failures in the shared metadata test are real
  (`test_has_doi[aopwikiapi]`, `test_has_doi[aopwiki_rdf_dashboard]`).
- The gap that was filled: nothing probed the Snorql explorer, although the catalogue record for
  `aopwiki` is the explorer as much as the endpoint. `test_aopwiki_snorql_ui.py`, the
  `snorql_ui.json` reference output, a `record_snorql_ui` recorder and the `ui_assets` and
  `examples_graph` keys in the configuration fragment are new today; three tests, all passing.
- The inherited report was dated to the 17 December probing run and counted twenty-nine tests. It
  now reads as the baseline completed today, thirty-two tests, and names the one count that drifted
  between the two releases.

## Shared-file changes this group worked around

None of these were made; they are listed for whoever owns the shared files.

1. `services.yaml` puts `aopwiki`, `aopwikiapi`, `aopwiki_rdf_dashboard` and `bridgedb` in a group
   called `aop-stack`, which does not match the reference-test groups actually built
   (`aop-knowledge`, `chem-omics`, ...). BridgeDb is tested by `chem-omics`, and the glossary and
   the WikiPathways portal are not in `services.yaml` at all. The `group:` keys and the table at
   the top of `tests/reference/README.md` both need reconciling with the groups as built.
2. `services.yaml` does not give the AOP-Wiki API its OpenAPI document; this group added
   `openapi: .../api/openapi.json` in `services.d/aop-knowledge.yaml`, and with it the shared
   contract test now validates that document (it passes). The URL belongs in `services.yaml`
   next to the `docs:` entry already there.
3. The catalogue records for `aopwikiapi` and `aopwiki_rdf_dashboard` have no DOI, so
   `tests/metadata/test_catalogue_fields.py::test_has_doi` fails for both. That is a catalogue fix
   (`VHP4Safety/cloud`), not a suite fix.
4. The catalogue record for `wikipathways_aop` should point at
   `https://wikipathways.org/communities/aop.html` rather than at the redirect stub, and should
   carry the SPARQL endpoint URL under `access.API`.
