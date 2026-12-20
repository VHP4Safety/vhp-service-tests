# Chemistry and transcriptomics services: reference outputs

Group key `chem-omics`. Eight services: BridgeDb, CDK Depict, cpLogD, Flame, R-ODAF Shiny,
ArrayAnalysis, TXG-MAPr and xploreaop.

Baseline run **17 December 2026**; every service re-probed and every golden re-verified against the
live service on **20 December 2026**, which reproduced the 17 December result unchanged. Later on
20 December the tests that could only notice one kind of wrong answer were made two-sided; see
"One-sided tests made two-sided" below. A second review the same day found four more checks that
passed against a wrong answer; see "Second review" below. Every probe
was read-only and made with the suite's own User-Agent, a handful of sequential requests per
service. No authentication was attempted anywhere, and no management endpoint was touched.

Tests: `tests/reference/chem-omics/`. Recorded outputs: `reference/<service id>/`. Extra
configuration: `services.d/chem-omics.yaml`.

    .venv/bin/python -m pytest -p no:cacheprovider tests/reference/chem-omics -q -m "not heavy"
    1 failed, 43 passed, 2 deselected

The one failure is deliberate and is finding F1 below. The two heavy tests are deliberate failures
too: they carry the two gaps this group cannot close from outside. The 44 selected tests are five
more than on 17 December: R-ODAF gained a test that the settings on its analysis form agree with
its documentation, and CDK Depict a structure test for each of its four molecules.

**Populations.** All eight services are in the 28-service population the contract and reference
tests run on (`populations()["in_scope"]`, read from `services.generated.json` at run time). Five
are project-developed and so also in the 24-service population for the documentation criteria
(BridgeDb, R-ODAF, ArrayAnalysis, TXG-MAPr, xploreaop); three are third-party tools hosted on
project infrastructure (CDK Depict, cpLogD, Flame).

### One-sided tests made two-sided (20 December)

An adversarial review found tests here that would pass against one kind of wrong answer. Each was
rewritten to read the value off the live service and compare it exactly, and each fix was
mutation-checked: the reference (or, for page-side changes, a saved copy of the live page) was
altered in the way the old test missed, the new test was run and failed, and the file was restored
and compared byte for byte with a backup.

- **R-ODAF, `test_the_fixed_filter_settings_are_the_recorded_ones`.** It checked that each recorded
  `label: value` string occurred somewhere on the page. That misses a value that only grows
  ("Minimum CPM: 1" is still inside "Minimum CPM: 10", and the coverage threshold is still found
  if the page gains a zero) and misses a seventh threshold being added. It now reads the list under
  the Documentation tab's "Fixed analysis settings" heading and compares it item by item in both
  directions. Mutations that now fail: a recorded value that is a prefix of the live one; a
  setting on the page that is not recorded; on the saved page, CPM 1 to 10 and an added setting,
  both of which the old check passed.
- **R-ODAF, new `test_the_analysis_form_uses_the_documented_settings`.** The Analysis tab's sidebar,
  next to the Run analysis button, prints the same six thresholds with its own labels. It was not
  checked at all, so the form a run is started from could drift from the documentation unseen.
  Its six values are now read, compared with the reference, and compared with the Documentation
  tab from the same response. Mutations that fail: a changed form value, a dropped form setting, a
  form label mapped to the wrong documented threshold, and on the saved page the form's CPM alone
  changed to 10.
- **ArrayAnalysis, `test_the_deployed_version_is_the_recorded_one`.** It checked that
  "ArrayAnalysis version 0.1.5" occurred on the page, which an upgrade to 0.1.50 or 0.1.5.1 still
  satisfies. It now reads every version the page prints (twice today) and requires the set to be
  exactly `{0.1.5}`. Mutations that fail: recorded 0.1 (a prefix of the live 0.1.5), recorded 0.1.6,
  and on the saved page 0.1.50 and one of the two prints changed.
- **CDK Depict, `test_a_molecule_is_drawn_with_the_right_bonds_and_labels`.** Bond and label
  counts do not identify a molecule. Changing the recorded ethanol to ethylamine (`CCN`) or
  ethanethiol (`CCS`), or aspirin's ester oxygen to an amide nitrogen, keeps both counts and the
  old test passed all three. The atom labels are drawn as outlined paths, not text, so the element
  cannot be read off the black-on-white drawing. Each molecule is now drawn a second time in CDK's
  colour style (`/depict/cow/svg`), where every labelled atom is filled with its element colour,
  and the labelled atoms are counted per element (ethanol O 1, benzene none, aspirin O 4, caffeine
  N 4 and O 2). The colour table is recorded in the reference for this CDK release. All three
  mutations now fail, as do recording caffeine as N 3 and O 3 and drawing pyridine for benzene.
  This closes heteroatom swaps only; the second review showed that bond order, charge and
  connectivity were still invisible to it, and they are now checked as well (see below).
- **CDK Depict, the two version tests.** The renderer test accepted the recorded CDK release among
  any others the page named, and the catalogue test checked that "Depict v1.14" occurred in the
  page, which "Depict v1.140" would satisfy. Both now read the version out and compare exactly.
- **ArrayAnalysis and CDK Depict, the catalogue comparison.** Both compared the catalogue with a
  catalogue version recorded in the reference first, so correcting the catalogue would have failed
  the test with "re-record" instead of passing it. They now read the catalogue at run time with
  `vhptests.catalogue_version()` and compare it with the version the page prints at run time with
  `vhptests.compare_versions()`. ArrayAnalysis still fails (0.1.2 against 0.1.5, F1); CDK Depict
  still passes (1.14 against 1.14).

Found in the same read of the group and fixed because it was cheap:

- **xploreaop**, the scope test, checked that "steatosis" and "cholestasis" occurred somewhere in
  the page text. An adverse outcome added to the explorer went unnoticed, and a removed one could
  have been masked by the word appearing elsewhere on the page. The options are now read out of
  the `aop_type` and `network_type` selectors and compared as sets. Mutations that fail: a recorded
  list missing an outcome or a network variant, and on the saved page an added outcome.
- **Flame**, the build test, checked that each recorded bundle was named in the document, and the
  bundle test fetched only the recorded bundles, so a module bundle added to the document would be
  neither noticed nor fetched although the test is named for "every bundle the client asks for".
  The document's non-`nomodule` scripts and local stylesheets are now read and compared with the
  reference in both directions. Mutations that fail: a bundle missing from the reference, a
  changed stylesheet hash.
- **BridgeDb**, the caffeine test, only reported cross-references that disappeared. A gained one,
  which could be another compound's identifier attached to caffeine, passed. It now fails both
  ways (mutation: one of the 16 recorded cross-references removed from the reference).
- **BridgeDb**, `test_the_two_batch_shapes_agree_with_the_single_lookup`, compared one live batch
  answer with two reference files and never asked the single lookup or the per-line batch, so
  despite its name it did not test that the paths agree. It now asks all three live and compares
  them with each other before the reference (mutation: an extra identifier injected into the
  per-line answer fails it).
- **Shiny session assets** (R-ODAF, ArrayAnalysis, xploreaop): the recorded bundles were fetched
  without checking the page still asks for them, so after a Shiny upgrade an old library path that
  stayed served would keep the test green while the page loaded a different one. The helper now
  first checks that the document still asks for every recorded asset (mutation: a recorded
  `shiny-javascript-1.12.0` path fails it).
- Four assertions that compared a reference value with a constant (`session_can_open is True`
  twice, `asset_paths_need_the_document_first is True`, `account_held_by_suite is False`) could not
  fail against the live service and were removed; the facts they recorded stay in the reference
  files and docstrings.

Left as they are, on purpose: TXG-MAPr's test systems and landing-page phrases are presence checks
(a test system added to the page is not a fault); BridgeDb's UniProt isoform count keeps its
tolerance of five; cpLogD's predictions were already compared both ways within a tolerance.

### Second review (20 December)

An adversarial review of the fixes above found four checks that still passed against a wrong
answer, and two smaller gaps. All six are fixed. Each fix was mutation-checked in the same way as
above, with the live responses rewritten at request time (through an httpx plugin loaded only for
the check) for the page-side cases, and every reference file restored and compared byte for byte
with a backup.

- **CDK Depict, the molecule test still passed for different molecules.** Elements and bond and
  label counts let through acetaldehyde, vinyl alcohol and ethoxide for ethanol, cyclohexane for
  benzene, aspirin's para isomer, and isocaffeine. Two checks were added. The existing test now
  also counts each bond's strokes (one per order; aromatic rings are drawn in Kekule form) against
  a recorded tally: ethanol two single; benzene three single and three double; aspirin eight and
  five; caffeine eleven and four. A new test, `test_the_drawn_molecule_has_the_recorded_structure`,
  draws each molecule with a recorded SMARTS pattern highlighted. The pattern brackets every heavy
  atom with its element, degree, hydrogen count and charge and writes out every bond, so a match
  that colours every bond and labelled atom means the drawn graph is exactly the recorded one. The
  match is done by the service's own matcher; the test reads the colour of each drawn bond and atom.
  Before use, the pattern is checked for completeness (only bracketed atoms, each with D, H and
  charge, no wildcard, 'or' or 'not', and as many bonds as recorded). Without that check a pattern
  re-recorded as `*~*` would colour any drawing. Mutations that fail, sent as input: CC=O, C=CO,
  CC[O-], CCN and CCS for ethanol; C1CCCCC1 for benzene; the para isomer and the amide for aspirin;
  isocaffeine for caffeine. In the reference: cyclohexane or CC=O recorded as the SMILES, the
  pattern loosened to `*~*~*`, its D primitives dropped, an 'or' added, an atom dropped, the pattern
  rewritten to the para isomer, the highlight colour changed, benzene recorded as six single
  bonds, caffeine as N 3 and O 3. In the response: one bond left uncoloured, the highlight ignored,
  a double bond drawn single. Stereochemistry is still not checked; none of the four molecules has
  any.
- **R-ODAF, the navigation tabs.** The tab names were looked for in the page text, where each
  also occurs outside the navigation bar, so removing the Analysis, Tutorial and License tabs still
  passed. The test now reads the `data-value` of every tab link and compares the set with the
  reference in both directions. Reading the links showed a seventh tab, "Contact / Help", which
  the earlier list did not name; it was added to the reference. Mutations that fail: the three tab
  links removed from the response, an eighth tab link added, the seventh tab dropped from the
  reference.
- **ArrayAnalysis, the workflow stages.** Each stage name occurs once per data route, so a stage
  gone from three of the four routes still passed. The test now builds the stage-by-route matrix:
  for each of the 16 pairs the page must carry a tab link `panel_<stage>_<route>` with the stage's
  label, no other `panel_` link, and a tab panel with that `data-value` containing the stage's own
  heading. Mutations that fail: the Gene set analysis link removed from three routes, the
  Pre-processing link removed from one, one link relabelled, one panel removed with its link kept,
  one panel's heading removed, an extra stage link, an upload panel without its upload form; in the
  reference, a route or a stage dropped and a stage label changed.
- **R-ODAF, the form-against-documentation cross-check** iterated over the reference's map from
  form labels to documentation labels, so an emptied map passed. The map must now cover every form
  threshold and every documented setting before the values are compared (mutations: map emptied,
  one entry dropped).
- **Flame, local stylesheets** were collected only when the href started with '/', so a relative
  stylesheet (resolved through `<base href>` to the same server) went unnoticed. Every stylesheet
  link not on another host now counts, in either quoting (mutations: a relative, a single-quoted and
  a leading-slash stylesheet added all fail; an added stylesheet on another host still passes, as
  intended).
- **xploreaop, the select options** were read from `value="..."` only, so an option without a value
  attribute was invisible. An option without one now counts by its text, as a browser submits it
  (mutations: an option with and one without `value=` added, an option dropped).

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
| cdkdepict | REST | pass | four molecules are drawn with the recorded structure (bonds and their orders, labelled elements, and a full highlight of a whole-molecule pattern); an unparseable SMILES is refused; the catalogue version matches the deployed one |
| cplogd | REST | pass | four compounds get the recorded conformal prediction; higher confidence widens the interval |
| flame | none reachable | warn | the Angular client is served whole, bundles included; the modelling back end is unreachable |
| r_odaf | none | no-api | the published fixed filter settings are exactly the recorded ones, and the analysis form uses them; a session opens |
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
benzene (6, 0), aspirin (13, 4) and caffeine (15, 6). Counts do not say which molecule it is, so
three more things are read from the drawings. Each bond's strokes give its order. Each molecule is
drawn in the colour style, and its labelled atoms are counted by element colour (ethanol O 1,
aspirin O 4, caffeine N 4 and O 2). Each is also drawn with a recorded whole-molecule SMARTS pattern
highlighted, and every bond and atom must come out highlighted, which fixes connectivity, hydrogen
counts and charges. Isomers and ions with the same counts fail it; see "Second review" above.
Stereochemistry is not covered. Coordinates are deliberately not recorded:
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

Recorded and asserted exactly, read item by item off the Documentation tab's list and compared in
both directions: minimum coverage per sample 5000000, minimum CPM 1, main DEG FDR cutoff 0.01,
outlier variance cutoff 20 per cent, pathway input DEG FDR cutoff 0.01, pathway result FDR cutoff
0.05. The Analysis tab's sidebar prints the same six with its own labels; those are read and
compared too, with the reference and with the Documentation tab, so the form a run starts from
cannot drift from its documentation unseen.

Beyond that: the navigation bar has exactly the seven recorded tabs, read off the tab links, and a
session can open — the Shiny client bundles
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

A Shiny application with no machine API. Each of the four workflow stages (Upload, Pre-processing,
Statistical analysis, Gene set analysis) is checked on each of the four input-data routes (raw
counts, processed counts, CEL files, processed intensities): 16 tab links, each with a panel that
carries the stage's own heading. A deployment that came up with half its modules missing would
still answer 200, and this test fails if a stage is missing from even one route.

Pinned to the version the running application prints, which is the only place the deployed version
is visible from outside the cluster: **ArrayAnalysis version 0.1.5**, on Shiny 1.11.1.

The verdict is fail because the service catalogue publishes **0.1.2** for this instance, and the
running application is 0.1.5. The catalogue is the stale side. That is carried as a failing test
rather than a passing one, because what should make it pass is correcting the catalogue record.
Both sides are read at run time, the catalogue through `vhptests.catalogue_version()` and the page
version read out exactly, so correcting the record makes the test pass without re-recording.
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
in-between nodes, as end nodes, none), read out of the two selectors and compared as sets. A
deployment whose data did not load would still serve a page, with a shorter or empty outcome list,
and nothing but this assertion separates the two. The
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

For the record, two more catalogue versions in the group cannot be checked from outside: cpLogD's
record says 2.0.0 while its `/api/v2/modelInfo` reports the model as
`1.0.0+2023-12-07T10:35:33.800795Z` (the record may mean the API, which is v2), and Flame's says
1.2.0 while the served client prints no version. Neither is asserted.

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

None were made. The two raised on 17 December have since been settled in the shared files:
`services.yaml` now carries all eight services with `group: chem-omics`, so the group key and the
`api` and `example` keys live where the rest of the suite expects them. The version comparisons
here use the shared `vhptests.catalogue_version()` and `vhptests.compare_versions()` rather than a
local reading of the catalogue file.
