# Chemistry and transcriptomics services: reference outputs

Group key `chem-omics`. Eight services: BridgeDb, CDK Depict, cpLogD, Flame, R-ODAF Shiny,
ArrayAnalysis, TXG-MAPr and xploreaop.

Baseline run **17 December 2026**; every service re-probed and every golden re-verified against the
live service on **20 December 2026**, which reproduced the 17 December result unchanged. Every probe
was read-only and made with the suite's own User-Agent, a handful of sequential requests per
service. No authentication was attempted anywhere, and no management endpoint was touched.

Tests: `tests/reference/chem-omics/`. Recorded outputs: `reference/<service id>/`. Extra
configuration: `services.d/chem-omics.yaml`.

    .venv/bin/python -m pytest tests/reference/chem-omics -q
    39 collected, 38 passed, 1 failed, 2 heavy deselected

The one failure is deliberate and is finding F1 below. The two heavy tests are deliberate failures
too: they carry the two gaps this group cannot close from outside.

### What was inherited and what changed on 20 December

The tests, goldens and configuration for all eight services were already on disk from the
17 December pass. They were re-read and re-run rather than rewritten: every recorded value was
checked against the live service and **none needed re-recording**, so no golden was touched for its
own sake. What changed:

- Flame's back end was re-probed over its catalogue URL's redirect to HTTPS (five paths, all 404),
  which confirms finding F2 rather than resting on the earlier pass's two paths.
- CDK Depict gained the catalogue-against-deployed version check that ArrayAnalysis fails, now that
  it is clear the front page names the application (`Depict v1.14`) separately from the toolkit
  (`CDK v2.12.`). It passes, which is the point: it makes F1 a finding about one catalogue record
  instead of a doubt about reading versions off a page. One new test, one golden extended.
- The catalogue's version field was checked for all eight services, which is where findings F9 and
  F10 came from.
- Verdicts are restated in the deliverable's own vocabulary (pass / warn / fail / no-api /
  unreachable), which the earlier table did not use.

## Verdicts

| Service | API | Status | What is tested |
| --- | --- | --- | --- |
| bridgedb | REST, OpenAPI | pass | a gene and a metabolite map to recorded cross-references; both batch shapes answer each input separately |
| cdkdepict | REST | pass | four molecules are drawn with the right bond and heteroatom-label counts; an unparseable SMILES is refused; the catalogue version matches the deployed one |
| cplogd | REST | pass | four compounds get the recorded conformal prediction; higher confidence widens the interval |
| flame | none reachable | warn | the Angular client is served whole, bundles included; the modelling back end is unreachable |
| r_odaf | none | no-api | the published fixed filter settings are the recorded ones; a session opens |
| arrayanalysis | none | **fail** | all four workflow stages and data routes are served, but the catalogue publishes the wrong version |
| txg_mapr | none | warn | the landing page and the login gate are served; nothing behind the login is reachable |
| xploreaop | none | no-api | the adverse outcomes and network variants it covers are the recorded ones; a session opens |

The status column uses the deliverable's vocabulary. Read it as a statement about what the platform
can evidence about each service from outside, not as a grade:

- **pass** — the service answered over a machine API and what it returned matched what was recorded.
- **warn** — the service is served, but the part of it that computes something cannot be reached:
  Flame's back end is not exposed at this address, TXG-MAPr's analysis is behind a login.
- **fail** — something checked is wrong and a person has to fix it. Here it is a catalogue record,
  not the running application.
- **no-api** — there is no machine API at all. R-ODAF and xploreaop are served and their recorded
  content matched, so nothing is broken; what the suite can asserts about them is page content
  rather than a computed result, and the status says so. Three of the eight are in this position,
  and Flame and TXG-MAPr make five.

None of these say anything about whether a service's answers are right against experimental data.
For the three with real APIs the reference tests are regression checks on the deployed model or
dataset, nothing more.

## What each service serves, and what was pinned

### BridgeDb — the richest target in the group

A REST identifier-mapping service with an OpenAPI document at `/swagger.yaml`. Four endpoint
families were probed: `/config`, `/Human/properties`, `/Human/xrefs/...` and the two batch shapes.

Pinned to the mapping databases the service has loaded, read live and recorded in
`reference/bridgedb/releases.json`: **Ensembl 111, built 20241022** for genes and
**HMDB5.0.20260102-CHEBI247-WIKIDATA20260102, built 20260102** for metabolites, on bridgedb 3.0.31
with webservice 2.1.9. A release change is not a regression; the test that checks the release fails
first and says so, which keeps a dataset reload from looking like a mapping bug.

What is asserted:

- **TP53 by HGNC symbol.** Ensembl `ENSG00000141510` and Entrez Gene `7157` exactly, one-to-one.
  UniProt is one-to-many because every TP53 splice isoform has its own accession, so the canonical
  `P04637` is asserted exactly and the isoform count only within a tolerance of five; a new Ensembl
  release adds and drops isoforms without anything being wrong.
- **Caffeine by ChEBI** (`Ce/CHEBI:27732`), against the metabolite derby. Every recorded identifier
  was checked by hand against its source database, so this reference says the mapping is right and
  not only that it is unchanged: CAS 58-08-2, InChIKey RYYVLZVUVIJVGH-UHFFFAOYSA-N, PubChem CID
  2519, ChEMBL113, DrugBank DB00201, Wikidata Q60235, HMDB0001847, EPA CompTox DTXSID0020232 and
  KEGG C07481 are all caffeine.
- **Both batch shapes**, which is the point of testing this service at all.
  `POST /Human/xrefsBatch/H/{targetDs}` takes bare identifiers sharing one source;
  `POST /Human/xrefsBatch/{targetDs}` takes one `identifier<TAB>systemCode` per line. BridgeDb has
  shipped a batch that returned the union of every input's mappings for every input, and that
  defect is invisible in a batch of one and invisible in a batch whose inputs map to the same
  thing. So the batch reference uses three genes that map to three different things (TP53, INS,
  BRCA2) and asserts a different answer per input. **Both shapes answer each input separately
  today**; the bug is not present on this instance.
- **The same question asked three ways** — single lookup, single-source batch, per-line batch —
  gives the same answer. A batch that silently used a different mapping path would pass the
  per-input test and fail this one.
- **An unknown identifier comes back unmapped, not invented.** A nonsense identifier must return an
  empty mapping set rather than somebody else's.

### CDK Depict

A depiction service: `GET /depict/{style}/{format}?smi=<SMILES>`. Not in `services.yaml`; added in
the group fragment. Pinned to two versions, which the front page names separately and which mean
different things: **Depict v1.14**, the application, and **CDK v2.12**, the chemistry toolkit it
draws with. The catalogue publishes the application version, and for this service the catalogue and
the deployment agree, so the same catalogue-against-deployed check that ArrayAnalysis fails is
carried here and passes.

What is asserted is the chemistry of the drawing, not its pixels. CDK marks every bond with
`class="bond"` and every labelled atom with `class="atom"`, so the SVG can be counted: bond
elements must equal the molecule's heavy-atom bond count, and labelled atoms must equal its
heteroatom count, since carbon is drawn as a vertex and not a label. Ethanol (2 bonds, 1 label),
benzene (6, 0), aspirin (13, 4) and caffeine (15, 6). Coordinates are deliberately not recorded:
they move with any layout change while nothing is wrong, whereas a wrong bond count means the
structure came out wrong. An unparseable SMILES is refused with HTTP 400 and an `Invalid SMILES`
message rather than a blank image.

### cpLogD

A conformal regression API at `/api/v2/predict`, documented at `/api/v2`. Not in `services.yaml`;
added in the group fragment. Pinned to the model the service reports at `/api/v2/modelInfo`:
**cpLogD_v2, version 1.0.0+2023-12-07T10:35:33.800795Z**.

For one model and one confidence level a conformal regressor is deterministic, so the prediction
midpoint is asserted to three decimals with a 0.05 tolerance for arithmetic drift. Four compounds
span the endpoint's range instead of clustering: ethanol (-0.31), aspirin (-1.79), nicotine (0.15),
testosterone (3.308). Each carries its measured logD or logP in the reference file, so the file
says the prediction is sensible as well as unchanged — though these are regression checks on the
deployed model, not a validation of cpLogD against experimental data.

One assertion is about the predictor rather than the numbers: asking for 0.9 confidence must give
a wider interval around the same midpoint than asking for 0.8. A build that lost the conformal
layer and fell back to a point prediction would return the right midpoint and would be caught by
nothing else.

### Flame — warn

The catalogue URL serves the Angular single-page client only. The modelling back end it talks to
answers nothing under this host: `/api/v1/models`, `/api/v1/` and `/flame.kh.svc/api/v1/models` all
return 404 from the application, not from the proxy. **No model can be built and no prediction
requested from outside**, so this service has no testable output at all, which is finding F2.

What is asserted instead is that the shell is served complete: the document plus every script
bundle and stylesheet it asks for, each over 1000 bytes and with the right content type. This is
the check an uptime monitor misses — an Angular shell whose bundles 404 still answers 200 for the
document and still looks alive, while the application does not start. The bundle names carry
content hashes, which is also the pin: a rebuild renames them and the reference is then re-recorded
on purpose.

The deployed `index.html` declares `<base href="/flame.kh.svc/">`, a prefix left over from another
deployment. It is recorded rather than asserted as correct, because the instance happens to serve
the bundles under both that prefix and the root, which is why the application works despite it.
If the prefix stops being served the shell breaks silently; that is finding F3.

A fourth test asserts that the API is *still* unreachable, so that exposing the back end makes the
suite fail and prompt a real prediction test rather than leaving the gap unnoticed.

### R-ODAF Shiny

A Shiny application with no machine API, so no differential-expression result can be requested over
HTTP. Pinned to the workflow's published fixed filter settings, which the application prints on its
own Documentation tab, and which are the thing worth watching here: they decide how many genes come
out as differentially expressed, so if one changes quietly then every DEG count the platform has
reported changes with it and a report comparing two runs is comparing two pipelines.

Recorded and asserted verbatim: minimum coverage per sample 5000000, minimum CPM 1, main DEG FDR
cutoff 0.01, outlier variance cutoff 20 per cent, pathway input DEG FDR cutoff 0.01, pathway result
FDR cutoff 0.05. The landing page prints the same six settings twice with different wording; the
Documentation tab's wording is the one matched, against the whitespace-normalised page text.

Beyond that: the six navigation tabs are present, and a session can open — the Shiny client bundles
the page asks for are fetched and must really be served, since a Shiny page served without them
answers 200 and starts nothing.

**The real regression baseline for this service is not reachable.** The bundled human doxorubicin
organoid example returns 655 differentially expressed genes under exactly the settings above, and
that is the number worth testing. Getting it needs a counts and metadata upload driven over the
Shiny websocket session, and the count is not printed on the served page either, so it can neither
be reached nor read off the page. It is left as a `@pytest.mark.heavy` test that fails with that
explanation, so the gap stays visible in the manual-dispatch run instead of being forgotten. This
is finding F4.

### ArrayAnalysis — fail

A Shiny application with no machine API. All four workflow stages (Upload, Pre-processing,
Statistical analysis, Gene set analysis) and all four input-data routes (raw counts, processed
counts, CEL files, processed intensities) are served and asserted; a deployment that came up with
half its modules missing would still answer 200.

Pinned to the version the running application prints, which is the only place the deployed version
is visible from outside the cluster: **ArrayAnalysis version 0.1.5**, on Shiny 1.11.1.

The verdict is fail because the service catalogue publishes **0.1.2** for this instance, and the
running application is 0.1.5. The catalogue is the stale side. That is carried as a failing test
rather than a passing one, because what should make it pass is correcting the catalogue record.
This is finding F1 and is the group's one real failure.

### TXG-MAPr — warn

Partner-hosted at Leiden University and the only service in this group whose working parts the
suite cannot reach. The catalogue URL serves a static Quarto landing page (generator `quarto-1.9.38`);
the application itself is a ShinyProxy behind an email-and-password login. The suite holds no
account and does not probe authentication, so **no module eigengene score, no WGCNA module and no
uploaded-dataset result can be checked from outside**. That is finding F5. It did not refuse the
automated client — the landing page and the login form were both served normally to the suite's
User-Agent — it simply has nothing a client without an account can ask it.

What is asserted is the gate, plus the two things about it that are findings in their own right and
are both visible without logging in:

- the landing page carries a notice, *"We're migrating the TXG-MAPr server to new infrastructure."*
  (finding F6);
- `/login/` redirects twice off the catalogue host to
  `legacy.txg-mapr.lacdr.leidenuniv.nl/shinyproxy/login`, so the only route a platform user
  following the catalogue link is offered leads to a host named "legacy" (finding F7).

The login form is asserted to be served; the redirect target is recorded but **not** asserted,
because the announced migration is expected to move it. The migration notice is asserted, so that
the migration finishing is what makes the test fail and prompts a re-recording.

The landing page also names the test systems the application holds trained networks for, including
RPTEC/TERT1 and rat kidney, and those are asserted: they are why this service figures in the kidney
workflow at all.

A heavy test records what a real reference test here would check — a module eigengene score for a
known compound in a known test system — and fails with the reason it does not exist. Closing it
needs a test account from Leiden or an agreed read-only API, not a change to the tests.

### xploreaop

A Shiny AOP network explorer with no machine API, but unlike the others here it renders its select
inputs into the first HTML response rather than filling them over the websocket. That makes the
application's scope assertable from outside, and the scope is what is pinned: the adverse outcomes
it covers (**steatosis, cholestasis**) and the three biomarker network variants (biomarkers as
in-between nodes, as end nodes, none). A deployment whose data did not load would still serve a
page, with a shorter or empty outcome list, and nothing but this assertion separates the two. The
four inputs the application is driven through (`aop_type`, `network_type`, `chemical`,
`Node_select`) are asserted present; the chemical selector is filled only once the session is up,
so only its presence is checked.

One gotcha worth recording, since it would otherwise look like a broken deployment: requested cold,
this instance answers **404** for its versioned Shiny library paths (`/jquery-3.7.1/jquery.min.js`,
`/shiny-javascript-1.13.0/shiny.min.js`), and they only answer 200 once the document has been
requested on the same connection. The fixture therefore always loads the document first. A test
written the other way round would fail for entirely the wrong reason.

## Findings

| # | Service | Finding | Where it shows |
| --- | --- | --- | --- |
| F1 | arrayanalysis | The catalogue publishes version 0.1.2; the deployed application prints 0.1.5. The catalogue record is stale. | failing test `test_the_catalogue_version_matches_the_deployed_one` |
| F2 | flame | The modelling back end is not reachable under the catalogue host, so the hosted instance has no testable output. Only the web client is served. | `test_the_modelling_api_is_still_unreachable_from_outside` |
| F3 | flame | `index.html` declares `<base href="/flame.kh.svc/">`, a prefix from another deployment. It works only because the instance serves the bundles under both that prefix and the root. | recorded in `reference/flame/app_shell.json` |
| F4 | r_odaf | The service's real baseline (the bundled doxorubicin organoid example returning 655 DEGs) cannot be reached over HTTP and is not printed on the page. Documented gap. | heavy test, fails with the reason |
| F5 | txg_mapr | Nothing behind the login can be tested; the suite holds no account. Not a refusal of automated clients — there is simply nothing to ask without one. | heavy test, fails with the reason |
| F6 | txg_mapr | The landing page announces a server migration that was still pending at both probes. | asserted, so finishing it makes the test fail |
| F7 | txg_mapr | The catalogue link's only login route redirects off-host to `legacy.txg-mapr.lacdr.leidenuniv.nl`. | recorded, not asserted (the migration will move it) |
| F8 | xploreaop | Versioned Shiny library paths answer 404 until the document has been requested on the same connection. Harmless for browsers, a trap for tests. | recorded, with the fixture ordered around it |
| F9 | bridgedb | The catalogue publishes version 2.3.3, which matches nothing the running service reports about itself (bridgedb 3.0.31, webservice 2.1.9). | reported here, not asserted; see below |
| F10 | catalogue | `xploreaop` carries the same version string as `bridgedb` (2.3.3) and `r_odaf` carries an empty one, so the field cannot be relied on across this group. | reported here, not asserted |

F9 and F10 are reported rather than carried as failing tests, which is a judgement worth stating.
The catalogue's `instance.version` field is checked against the deployment for the two services
where its meaning is unambiguous and readable from outside: ArrayAnalysis, where it is wrong (F1),
and CDK Depict, where it is right. For BridgeDb the field's meaning is not clear enough to fail a
test on. The running service reports a software version (3.0.31) and a webservice version (2.1.9),
and neither is 2.3.3, but what the catalogue intends by "version" for a mapping service might be
something this suite is not looking at. Since `xploreaop` publishes the same 2.3.3 and `r_odaf`
publishes an empty string, the likeliest reading is that the field was filled in once and not
maintained. That is a question for whoever maintains `VHP4Safety/cloud`, and failing BridgeDb's
reference tests over it would mis-state a working service.

Half the group — Flame, R-ODAF, ArrayAnalysis, TXG-MAPr — has no machine API, and xploreaop makes
five of eight. For four of those five the application's own served content still carries something
worth asserting: published workflow parameters, offered workflow stages, covered adverse outcomes.
Flame is the one where it does not, because the part of Flame that computes anything is not exposed
at this address.

## What a re-run should look at

- Whether the ArrayAnalysis catalogue record has been corrected to 0.1.5 (F1).
- Whether the TXG-MAPr migration has completed, which changes both F6 and F7 and needs
  `reference/txg_mapr/landing_page.json` re-recorded.
- Whether BridgeDb's gene mappings have moved off Ensembl 111; if so, re-record the three gene
  goldens in their own commit rather than reading it as a regression.
- Whether Flame's back end has been exposed, which the suite will report as a failure on purpose.
- Whether the catalogue's version field has been tidied for BridgeDb, xploreaop and R-ODAF (F9,
  F10). If BridgeDb's is corrected to something the service reports about itself, the check can be
  asserted there too, as it already is for CDK Depict.

## Changes needed outside this group's paths

None were made. Two are worth considering, both in shared files:

- `services.yaml` has `cdkdepict`, `cplogd`, `flame`, `txg_mapr` and `xploreaop` missing entirely,
  and `r_odaf`/`arrayanalysis` present only as `api: none` with no page to check. Their test
  configuration currently lives in `services.d/chem-omics.yaml`, which works, but the group file is
  documented as carrying only what `services.yaml` does not; the `api`, `group` and `example` keys
  for those five belong in `services.yaml` itself.
- `services.yaml` groups `r_odaf` and `arrayanalysis` under `group: transcriptomics` and BridgeDb
  under `group: aop-stack`, while this work used the group key `chem-omics`. The fragment adds a
  separate `reference_group` key so nothing is overwritten, but the two naming schemes should be
  reconciled before the suite is published.
