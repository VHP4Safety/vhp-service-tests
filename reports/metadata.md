# Metadata, consistency and the interface-only services

Baseline run, 20 December 2026; the consistency layer rewritten as live ratchets the same day.
Tests in `tests/reference/metadata/`, reference outputs under `reference/<service id>/`,
configuration in `services.d/metadata.yaml`. Re-record with
`.venv/bin/python tests/reference/metadata/record_goldens.py [service ...]`
(`consistency robot` for the gaps described here).

This group has two halves. The larger one is the consistency layer: the service catalogue against
the platform's case-study pages, and the services developed in the project against the
documentation criteria from the consortium requirement checklist and the Hackathon-7 completeness
audit. Those are checks over metadata and over public repositories, so every service can be up and
they still fail. The smaller half is six services whose only public surface is an interface or a
page; for those a reference test pins what is served and the report says plainly where there is
no machine API to test.

    .venv/bin/python -m pytest tests/reference/metadata -q
    1 failed, 188 passed, 56 skipped, 115 xfailed

The one failure is deliberate and is the finding below about template placeholders on live case
pages. The 115 xfails are known gaps, each computed live on the run and stated with the live
count over its denominator: 112 in the consistency layer (62 service-by-criterion gaps, 39
catalogue records no case page names, 9 flag mismatches, the orphan set, the named-without-id set)
and one each for Llemy, ExpoPortal and ROBOT. The 56 skips are 39 flag checks for records no case
page names (nothing for the flags to disagree with; the reachability test states them) and 17
pointer checks for records that named no repository or no DOI at recording (the criteria tests
state those). No test in the group is marked heavy any more.

The live counts of every run are written to `results/live-counts.json` under the keys
`consistency.documentation.*`, `consistency.case_pages.*` and `consistency.catalogue.commit`, each
with its denominator, the missing services or items, and the catalogue commit it was measured on.

## How the consistency tests decide: live ratchets

The first version of this layer read each gap out of its golden file and declared an expected
failure on it. An adversarial check showed nine of those tests to be vacuous: emptying the
recorded gap made them pass, because nothing was asked of the live state. All nine have been
rewritten, and the rest of the layer with them, on one pattern.

1. The gap is computed on every run from live sources: the catalogue as it stands in the
   `catalogue/` clone of VHP4Safety/cloud (service records and, now, the 21 assay and method
   records in `docs/methods`), the repository files from raw.githubusercontent.com (HEAD
   requests, not subject to the GitHub API's sixty calls an hour; the API is a fallback for a
   repository in which no usual file name answered, sent `GITHUB_TOKEN` when there is one), the
   DOI handle API, the tutorial pages and the ELIXIR TeSS registry, and the three case-study
   configuration files.
2. The golden keeps only which gaps were known on the date it was recorded: `known_gaps` in
   `reference/consistency/documentation_criteria.json`, `case_catalogue_crosswalk.json` and
   `reference/robot/api_surface.json`.
3. A gap that is open and known is an xfail naming the service and the live count over the
   denominator. A known gap that has closed fails with "gap closed, re-record", so the
   improvement is written into the golden and cannot quietly reopen. A gap that is open and not
   known fails as a regression. A source that did not answer twice fails as "could not be
   checked" rather than counting either way. Only a definite answer decides: for a repository
   file, 200 means present and 404 absent, and a rate limit (429), a server error or no answer
   is not an answer (the API listing is asked instead, and if it cannot confirm either the
   criterion is not checked); for a DOI, only a handle-API body with a responseCode decides; for
   a tutorial page, 429 and server errors are not answers. The aggregate "do not regress" test
   likewise fails as not checked, not as a fall, when the shortfall is made of unanswered
   services.
4. Per service, or per catalogue record, wherever the criterion is per service, so that a
   results table can be read off the junit output.

Checked by mutation on copies of the goldens, restored byte for byte afterwards: with every
`known_gaps` list emptied, all 111 consistency xfails of the first rewrite and the ROBOT xfail
turn into regression failures and none is left as an xfail; with a fake known gap planted for a
service that meets the criterion (one per criterion, and one per case-page gap kind), each of
those eleven tests fails as "gap closed". Pointing the ROBOT check at an open route makes it fail
as "the premise changed" rather than stay an xfail. A second round, with live answers patched in
memory, checked how unanswered sources are told apart: raw.githubusercontent answering 503 or 429
for every file turns all 76 repository-file tests into "could not be checked" (none into a
regression or a closed gap); the handle API answering 503 does the same to the 12 DOI tests, and
an answer of responseCode 100 for every DOI fails all 12 as regressions and the aggregate as a
fall; tutorial pages answering 429 turn into "could not be checked" the 8 services whose record has
no TeSS material to fall back on, while the other 10 still pass on TeSS;
TeSS listing a material on the AOP portal fails WikiPathways AOP's known tutorial gap as closed,
and removing that gap from the golden fails it as a regression.

What else moved with the rewrite:

- **The population comes from the catalogue at run time.** The documentation criteria are asked
  of every service `services.generated.json` marks `developed_by_vhp`: 24 today. The four
  third-party tools the project hosts (CDKDepict, cplogd, ExpoPortal, Flame) are in scope for
  the contract and reference layers, making 28 there, but not for these criteria: their licence,
  citation file, DOI and documentation belong upstream. A change in the population fails
  `test_the_population_is_the_recorded_one`, because every denominator moves with it.
- **The catalogue is a git clone and is read live by design.** The digest pin and its test are
  gone; `test_the_catalogue_commit_is_recorded` writes the commit it read (26993f32, 2 December
  2026) to the live counts and the junit properties, warns when it differs from the one the known
  gaps were recorded against, and fails only if the catalogue carries no records at all, which
  would empty every per-record parametrisation. A moved catalogue is the normal case on a weekly
  run.
- **Method ids are read from `docs/methods` in the catalogue clone**, not from the GitHub contents API;
  `methods_listing` is gone from `services.d/metadata.yaml`.
- **A TeSS identifier is checked, not just read.** Three records (PathVisio, R-ODAF, WikiPathways
  AOP) offer no tutorial URL but name a TeSS term. The old test counted the non-empty field; the
  new one asks the TeSS API and counts it only if TeSS lists training material under it (4, 1 and
  5 materials today). WikiPathways AOP's term is "WikiPathways", which names the pathway database
  rather than the AOP portal: the five materials are WikiPathways Academy, the BiGCaT SPARQL
  endpoints and similar, none on the portal. For such a record `services.d/metadata.yaml`
  (`tess_must_mention`) lists phrases a material must carry to count ("AOP portal",
  "aop.wikipathways.org"), so WikiPathways AOP is now a known tutorial gap, and the gap closes by
  itself once TeSS lists material on the portal. PathVisio's and R-ODAF's materials are about
  the service itself (R-ODAF's is the VHP4Safety tutorial for the Shiny app) and still count.
- **README and source repository became criteria of their own**, so the three heavy tests
  (repository files, DOIs, tutorial pages) are covered by the default run in full and have been
  deleted. Two aggregate case-page tests were deleted for the same reason: the "no new resource
  without a record" check is the regression direction of the orphan and named-without-id
  ratchets, and the "no further tool dropped out of every case" check is the regression direction
  of the per-record reachability ratchet.

## What was inherited and what changed

An earlier attempt had already written the four modules for the consistency layer, ROBOT and the
interface-only services, the recording script, and seven of the eight golden files. That work is
sound and has been kept. What this run changed:

- **ExpoPortal had a golden file but no test module.** Written now
  (`test_expoportal.py`, six tests). The golden on disk was a draft from 17 December whose release
  block held counts from a query the recorder no longer makes; it has been re-recorded, and the
  ontology list is unchanged except that the portal's own `OntoPortal` metadata entry is no longer
  returned (135 acronyms then, 134 now).
- **The catalogue pin was wrong.** It asked git for the commit of `catalogue/` when the clone kept
  no `.git`, so git walked up and answered with this repository's own commit. It was replaced by a
  digest of the vendored records, and that in turn by the commit of the clone, now that
  `catalogue/` is a real git clone (see above).
- **PathVisio's tutorial links were recorded as broken and are not.** The draft recorded five
  links under `broken_tutorial_links` and described them as resolving to nothing; all five answer
  200, and four of them serve the tutorial itself. Re-recorded as `tutorial_pages` with the page
  title each one serves, and the test now asserts that title, which is what distinguishes a served
  tutorial from a soft 404.
- **Two heavy tests failed for the wrong reason.** The licence re-check knew only the American
  spelling, so `VHP4Safety/glossary`, which carries `LICENCE.md`, was reported as having lost its
  licence. And several catalogue records put two pages in one tutorial field separated by a
  semicolon; the test fetched the concatenation, which always 404s while both pages are fine. Both
  fixes are kept in the live checks that replaced the heavy tests.
- **The second half of the catalogue crosswalk had no test.** The recording held the catalogued
  tools that no case page reaches, but nothing asserted them. That is now the per-record
  reachability ratchet.
- `record_goldens.py` now takes service ids on the command line, so a re-recording touches only
  the service that moved.

## The consistency layer

All figures in this section were measured live on 20 December 2026 against catalogue commit
`26993f32` (2 December 2026), and are the values in `results/live-counts.json`.

### Catalogue against the case-study pages

Compared: the 54 service records in `catalogue/docs/service` (and the 21 assay and method records
in `catalogue/docs/methods`) against the `type: tool` nodes of the three case-study configuration
files in `VHP4Safety/ui-casestudy-config`, which drive the pages a visitor arrives through. Tool
nodes found, once per label and id: 29 on kidney, 7 on Parkinson, 23 on thyroid, 59 in all.

| What | Count | Verdict |
| --- | --- | --- |
| Catalogue records named on at least one case page | 15 of 54 | per-record ratchet: 15 pass, 39 xfail |
| ... of the 39 not named, claiming no case study | 32 | |
| ... of the 39 not named, claiming a case whose page does not name them | 7 | |
| Tool nodes with no catalogue record of any kind (orphans) | 25 of 59 | ratchet, xfail |
| Tool nodes carrying the id of an assay or method record | 8 of 59 | not a fault |
| Template placeholder nodes shown on a public case page | 4 of 59 | **fail** |
| Catalogued services named without their catalogue id | 2 of 59 | ratchet, xfail |
| Records named on a page whose regulatory-question flags disagree with the pages | 9 of 15 | per-record ratchet, xfail |

Against the first recording the only change is the catalogue itself: it gained one record,
`aopwiki_database`, which claims the thyroid case and is named on no page, so the reachable share
went from 15 of 53 to 15 of 54 and the records claiming a case they are not shown on from 6 to 7.
The pages name the same records as before.

The hard failure is the four template leftovers: `Tool A - Short description` and
`Tool B - Short description` on the kidney page, `Placeholder 10` and `Placeholder text` on the
thyroid page. They come from the case-study template and are shown to visitors. There is nothing
to weigh up about them, which is why this one fails on any rather than keeping a known list.

The 25 orphans are mostly kidney-case assays and data sets: `CalceinAM Assay`, `Lactate assay`,
`MitoSox RED assay`, `Cell viability data`, `Clinical data`, `PBK cisplatin model` and so on. They
are named on the page and nothing that reads the catalogue can find them. The eight nodes counted
apart carry an id, but one belonging to the assay and method records rather than to the service
catalogue. Three of the 25 orphans (`Immunofluorescent detection of collagen-1`, `Lactate assay`,
`Resazurine assay`) have a method record whose name matches the label; the node simply carries no
id. They are counted as orphans here, the same definition as at the first recording, so the two
figures stay comparable; counted the other way there would be 22 orphans and 5 nodes naming a
catalogued resource without its id.

The two services named without an id are `Farmacotherapeutisch Kompas` on the kidney page (record
`farmacokompas`) and `QSPRpred` on the thyroid page (record `qsprpred`): the records exist, the
page simply cannot link to them. The nine flag mismatches run in both directions: `qaop_app` is
named on the kidney and thyroid pages and claims no case at all, `aopwiki` is named on Parkinson
and claims thyroid. A catalogue query filtered by regulatory question therefore returns a
different set of services from the one the pages show.

### Documentation criteria

The population is the 24 services `services.generated.json` marks as developed in the project,
read at run time. The four hosted third-party tools are left out: their licence, citation file,
DOI and documentation are the upstream's business. Against those 24:

| Criterion | Met, of 24 | Missing |
| --- | --- | --- |
| Public source repository named in the record | 19 | 5 |
| README in that repository | 19 | 5 |
| Licence file | 15 | 9 |
| CITATION.cff | 11 | 13 |
| DOI in the record | 12 | 12 |
| DOI registered with the handle system | 12 (all 12 that have one) | 12 |
| Something that teaches the service: a page that loads, or TeSS material on the service | 18 | 6 |

The figures are the same as at the first recording except the tutorial one, and each is now
measured rather than read back: the files with HEAD requests on raw.githubusercontent, confirmed
for every repository with a missing file by a listing of its root through the GitHub API; the
DOIs through the handle API; the tutorial pages by fetching them (all answered 200, so no service
passes on a page that merely refuses automated clients); and two services through TeSS alone,
which lists training material for PathVisio (4) and R-ODAF (1). The tutorial figure was 19 under
the first reading, which counted the five broad "WikiPathways" materials for WikiPathways AOP;
it is 18 under the stricter rule above. `results/live-counts.json` names the services that pass
on TeSS alone (`met_on_tess_only`) and on a refusing page alone
(`met_on_a_refusing_page_only`, empty today), so a report can qualify the figure.

Named, so the deliverable does not have to quote a bare figure. No source repository in the
record (and so no README, licence or citation file to find): `llemy`, `oppbk_model`, `sombie`,
`txg_mapr`, `wikipathways_aop`. No CITATION.cff besides those: `aopwiki`, `aopwikiapi`,
`arrayanalysis`, `mct8-dock`, `oqt_assistant`, `qaop_app`, `r_odaf`, `vhp_glossary`. No licence
file besides those: `aop-builder`, `aopsuite`, `arrayanalysis`, `r_odaf`. No DOI: `aop-builder`,
`aopsuite`, `aopwiki_rdf_dashboard`, `aopwikiapi`, `mct8-dock`, `molaopanalyser`,
`molaopbuilder`, `qaop_app`, `r_odaf`, `robot`, `sombie`, `xploreaop`. Nothing that teaches the
service: `aop-builder`, `oppbk_model`, `txg_mapr`, `vhp_glossary`, `xploreaop`, and
`wikipathways_aop`, whose TeSS term finds only material on the wider WikiPathways.

Every DOI that is in the catalogue resolves, which is the one criterion with no gap among the
services that have one. The weakest is the citation file, and it is the one that decides whether a
user can cite a service without reading its paper.

The whole group runs in under 20 seconds. The repository probes go to raw.githubusercontent and
are not limited; the GitHub API is asked at most once per repository with a missing file (ten
today), which fits inside the unauthenticated sixty an hour but can be refused when other jobs
share the address. A refused listing leaves the decision to the raw probes, and the reason says
so.

## The six services

### Llemy — warn

Probed: the served page, `/_stcore/health`, `/_stcore/host-config`. A Streamlit app. The health
endpoint answers `ok` and the host configuration carries its seven keys, so the app server is up.
The served HTML is Streamlit's own shell: an empty root div and the framework's default
`<title>Streamlit</title>`. Everything the assistant does happens over a websocket session, so
there is no HTTP request that puts a question to it and no answer to pin; the golden records that
as a gap rather than dressing a 200 up as a tested prediction. Separately, the default page title
means a browser tab, a bookmark and a search engine all call this service "Streamlit"; one line of
app configuration fixes it, and the test xfails until it is set.

### ToxTempAssistant — no-api

Probed: the landing page. A Django app; the page is server-rendered and carries what the tool is
("Draft ToxTemp test method descriptions from your documents"), the About section, the sign-in
form and the funder block, all of which the test asserts. Everything that does work is behind an
account, and the drafting step is a language model whose output is not reproducible, so a recorded
ToxTemp compared against a fresh one is not a test that could pass. No version string is served,
so there is nothing to pin a release to.

### ROBOT RO-Crate builder — warn

Probed: `/openapi.json`, `/v1/auth/config`, `/ui`, and one documented read route. A real OpenAPI
3.1.0 document, "PBPK FAIR Platform API (v1)" version 0.1.0, declaring 52 operations including the
form specifications for both model kinds (`/v1/form-spec/pbpk`, `/v1/form-spec/qaop`). Pinned: the
API version, the full operation list (one-directional — a route that vanishes fails, a new one is
ordinary development), the ORCID configuration it hands its own interface (live `orcid.org`, not
the sandbox, with its redirect URI and cookie domain), and the content of the sign-in page.

Every route carrying data answers 401 without an ORCID session. The warn is that the OpenAPI
document does not fully describe those routes, which is a defect in the document and not in the
service. The test compares the two on every run and is an expected failure while the gap is open; a
corrected document fails it as a closed gap to re-record, and a route that stops answering 401 fails
it as a changed premise.

The thing ROBOT is for, a crate built from a filled form and its validation report, cannot be
reached by an anonymous client, so it is recorded as a gap. No credential was sent and no attempt
was made to get past the login.

### O-QT OECD QSAR Toolbox AI Assistant — no-api

There is no deployed instance; the catalogue URL is the source repository, so the repository is
what a test can read. The README answers 200 and still documents the tool, including the critical
requirement for a running OECD QSAR Toolbox API. This is not a service that is down — there is
nothing to be up. One imprecision worth noting rather than fixing: the recorded heading list
includes shell comments from inside fenced code blocks, because the heading regex does not skip
them; the test asserts only the first three headings, which are genuine.

### PathVisio — pass

Desktop software, so the catalogue URL is its project website, a static GitHub Pages site. The
home page is served with its own title and links to all six pages the completeness criteria ask
for: downloads, documentation, tutorials, a citation page, an FAQ and the source organisation. The
tutorials page lists its four sections, and each of the four tutorials linked from it serves the
tutorial itself, asserted on the page title. There is no machine API and there is no reason for
there to be one.

### ExpoPortal — pass

An OntoPortal instance for exposure science. It has a machine API in two parts and only one of
them is open: the REST API's root answers without credentials and returns the JSON-LD context,
while `/ontologies` and the term search answer 401 without an account key, which the suite does
not hold. The triple store behind the portal answers SPARQL without a key, and that is the surface
the tests read.

Pinned at this recording: 134 ontology acronyms, asserted both as a set that must still contain
the eleven the portal exists for (AOPO, CHEBI, CHEMINF, DOID, ECTO, EDAM, EFO, GO, NCIT, OBI,
PATO) and as a count within five of the recording; the 42 OWL classes of the AOPO submission graph
`.../ontologies/AOPO/submissions/2`, which is the one assertion reaching ontology content rather
than portal metadata; and the size of the metadata graph within 25 per cent, which stands in for a
release number because an OntoPortal instance publishes none. The recorded 401 on the REST API is
asserted as an xfail, so the deliverable can say the documented API is not usable anonymously
rather than leaving it to look untested.

## Verdicts

| Service | Verdict | What was tested |
| --- | --- | --- |
| Llemy | warn | app server up and serving the Streamlit runtime; no HTTP surface for a question, framework default page title |
| ToxTempAssistant | no-api | server-rendered landing page and sign-in form; everything else behind an account |
| ROBOT | warn | OpenAPI document, 52 operations, ORCID configuration, guarded routes stay guarded; document does not fully describe them |
| O-QT assistant | no-api | not deployed; the repository README is what exists |
| PathVisio | pass | project website serves the criteria pages and four working tutorials |
| ExpoPortal | pass | 134 ontologies over SPARQL, AOPO class count, metadata graph size; REST API needs a key |
| Catalogue consistency | fail | 4 of 59 tool nodes are template placeholders; 25 of 59 orphans; 15 of 54 records reachable from a case page; 9 of 15 flag mismatches |
| Documentation criteria | warn | of 24 project services: 11 with CITATION.cff, 12 with a DOI (all resolving), 15 with a licence file, 18 with a tutorial (2 of them through TeSS alone) |

## For the next run

Nothing needs re-recording by hand to take the next figures: every run measures them and writes
them to `results/live-counts.json`. When a gap closes, its test fails with "gap closed,
re-record"; re-run `record_goldens.py consistency` (or `robot`) and commit the golden diff, which
is then the record of what improved. The figures to watch after the fixes are the four
placeholder nodes (these should be zero), the 25 orphans, the 11 CITATION.cff files and the 12
DOIs. Nothing else in this group needs a service to change: the two warns are a page title and an
incomplete OpenAPI document, and both are a one-line fix in the service's own repository.
