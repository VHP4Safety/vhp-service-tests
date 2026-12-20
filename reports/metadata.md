# Metadata, consistency and the interface-only services

Baseline run, 20 December 2026. Tests in `tests/reference/metadata/`, reference outputs under
`reference/<service id>/`, configuration in `services.d/metadata.yaml`. Re-record with
`.venv/bin/python tests/reference/metadata/record_goldens.py [service ...]`.

This group has two halves. The larger one is the consistency layer: the service catalogue against
the platform's case-study pages, and the catalogued tools against the documentation criteria from
the consortium requirement checklist and the Hackathon-7 completeness audit. Those are checks over
metadata and over public repositories, so every service can be up and they still fail. The smaller
half is six services whose only public surface is an interface or a page; for those a reference
test pins what is served and the report says plainly where there is no machine API to test.

    .venv/bin/python -m pytest tests/reference/metadata -q
    1 failed, 80 passed, 22 skipped, 3 deselected (heavy), 10 xfailed

    .venv/bin/python -m pytest tests/reference/metadata -q -m heavy
    3 passed

The one failure is deliberate and is the finding below about template placeholders on live case
pages. The ten xfails each state an open gap in words, with the figure the deliverable reports; an
xfail turns into a failure the moment the gap is closed, which is when the golden is re-recorded.
The 22 skips are per-service parametrised checks for records that carry no repository, DOI or
tutorial to compare against.

One of four runs during this session took 36 seconds instead of 8 and failed three Llemy tests on
timeouts; the next run, and a direct probe, found the app answering normally. Recorded because an
intermittently slow response is the kind of thing a weekly run will hit again, not because
anything was found wrong with the service.

## What was inherited and what changed

An earlier attempt had already written the four modules for the consistency layer, ROBOT and the
interface-only services, the recording script, and seven of the eight golden files. That work is
sound and has been kept. What this run changed:

- **ExpoPortal had a golden file but no test module.** Written now
  (`test_expoportal.py`, six tests). The golden on disk was a draft from 17 December whose release
  block held counts from a query the recorder no longer makes; it has been re-recorded, and the
  ontology list is unchanged except that the portal's own `OntoPortal` metadata entry is no longer
  returned (135 acronyms then, 134 now).
- **The catalogue pin was wrong.** `catalogue_commit()` asked git for the commit of `catalogue/`.
  The build step clones the catalogue with `--depth 1` and does not keep its `.git`, so git walked
  up and answered with *this* repository's commit — a value that read like a catalogue pin and was
  not one. It is now a digest of the vendored records (`54 files sha256:76a78d8ce612`), the two
  goldens carry the corrected value, and a new test fails if the vendored catalogue moves under the
  recorded comparison.
- **PathVisio's tutorial links were recorded as broken and are not.** The draft recorded five
  links under `broken_tutorial_links` and described them as resolving to nothing; all five answer
  200, and four of them serve the tutorial itself. Re-recorded as `tutorial_pages` with the page
  title each one serves, and the test now asserts that title, which is what distinguishes a served
  tutorial from a soft 404.
- **Two heavy tests failed for the wrong reason.** The licence re-check knew only the American
  spelling, so `VHP4Safety/glossary`, which carries `LICENCE.md`, was reported as having lost its
  licence. And several catalogue records put two pages in one tutorial field separated by a
  semicolon; the test fetched the concatenation, which always 404s while both pages are fine. Both
  fixed; the heavy tests now pass.
- **The second half of the catalogue crosswalk had no test.** The recording held `unlinked` and
  `claimed_not_shown` — catalogued tools that no case page reaches — but nothing asserted them.
  Two tests added: one recomputes the unlinked set from the case configurations as they are served
  now and fails if a tool that was reachable has stopped being reachable, the other states the
  coverage figure.
- `record_goldens.py` now takes service ids on the command line, so a re-recording touches only
  the service that moved.

## The consistency layer

### Catalogue against the case-study pages

Compared: the 53 service records vendored in `catalogue/docs/service` against the `type: tool`
nodes of the three case-study configuration files in `VHP4Safety/ui-casestudy-config`, which drive
the pages a visitor arrives through. Tool nodes found: 29 on kidney, 7 on Parkinson, 23 on thyroid.

| What | Count | Verdict |
| --- | --- | --- |
| Catalogue records named on at least one case page | 15 of 53 | reported |
| Resources named on a case page with no catalogue record | 25 | open gap (xfail) |
| Labels resolving to the assay and method catalogue, not the service catalogue | 8 | not a fault |
| Template placeholder nodes shown on a public case page | 4 | **fail** |
| Catalogued services named without their catalogue id | 2 | open gap (xfail) |
| Records named on no case page and claiming no case study | 32 | open gap (xfail) |
| Records claiming a case study whose page does not name them | 6 | reported |
| Records whose regulatory-question flags disagree with the pages naming them | 9 | open gap (xfail) |

The hard failure is the four template leftovers: `Tool A - Short description` and
`Tool B - Short description` on the kidney page, `Placeholder 10` and `Placeholder text` on the
thyroid page. They come from the case-study template and are shown to visitors. There is nothing
to weigh up about them, which is why this one fails rather than being recorded quietly.

The 25 orphans are mostly kidney-case assays and data sets — `CalceinAM Assay`, `Lactate assay`,
`MitoSox RED assay`, `Cell viability data`, `Clinical data`, `PBK cisplatin model` and so on. They
are named on the page and nothing that reads the catalogue can find them. The eight labels counted
separately do carry an id, but one belonging to the assay and method records in the same
repository rather than to the service catalogue; they are listed so they do not inflate the orphan
count.

The two named without an id are `Farmacotherapeutisch Kompas` on the kidney page (record
`farmacokompas`) and `QSPRpred` on the thyroid page (record `qsprpred`): the records exist, the
page simply cannot link to them. The nine flag mismatches run in both directions — `qaop_app` is
named on the kidney and thyroid pages and claims no case at all, `aopwiki` is named on Parkinson
and claims thyroid — so a catalogue query filtered by regulatory question returns a different set
of services from the one the pages show.

### Documentation criteria

Of the 53 records, 24 are for services developed in the project; for a third-party tool the
project only hosts, the licence and the citation file are the upstream's business and are out of
scope. Against those 24:

| Criterion | Met | Missing or unverifiable |
| --- | --- | --- |
| Source repository named in the record | 19 | 5 |
| README in that repository | 19 | 5 |
| Licence file | 15 | 9 |
| CITATION.cff | 11 | 13 |
| DOI in the record | 12 | 12 |
| DOI that resolves (handle API) | 12 of 12 | none |
| A page that teaches the service | 19 | 5 |

Named, so the deliverable does not have to quote a bare figure. No CITATION.cff: `aopwiki`,
`aopwikiapi`, `arrayanalysis`, `llemy`, `mct8-dock`, `oppbk_model`, `oqt_assistant`, `qaop_app`,
`r_odaf`, `sombie`, `txg_mapr`, `vhp_glossary`, `wikipathways_aop`. No DOI: `aop-builder`,
`aopsuite`, `aopwiki_rdf_dashboard`, `aopwikiapi`, `mct8-dock`, `molaopanalyser`, `molaopbuilder`,
`qaop_app`, `r_odaf`, `robot`, `sombie`, `xploreaop`. No licence file: `aop-builder`, `aopsuite`,
`arrayanalysis`, `llemy`, `oppbk_model`, `r_odaf`, `sombie`, `txg_mapr`, `wikipathways_aop`.

Every DOI that is in the catalogue resolves, which is the one criterion with no gap. The weakest
is the citation file, and it is the one that decides whether a user can cite a service without
reading its paper.

The catalogue side of these checks makes no network calls: it compares the vendored records with
the recording. The GitHub and DOI lookups are marked heavy and run on manual dispatch, because the
unauthenticated GitHub API allows sixty calls an hour and the recording took 28 of them.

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
service. The thing ROBOT is for — a crate built from a
filled form and its validation report — cannot be reached by an anonymous client, so it is
recorded as a gap. No credential was sent and no attempt was made to get past the login.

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
| Catalogue consistency | fail | 4 template placeholders on live case pages; 25 orphans, 32 unreachable records, 9 flag mismatches |
| Documentation criteria | warn | 24 project services: 11 with CITATION.cff, 12 with a DOI (all resolving), 15 with a licence file |

## For the next run

The numbers to re-take after the fixes are the four placeholder nodes (these should be zero), the
25 orphans, the 11 CITATION.cff files and the 12 DOIs. Nothing else in this group needs a service
to change: the two warns are a page title and an incomplete OpenAPI document, and both are a one-line
fix in the service's own repository.
