# Predictive model services (group `models`)

Baseline run, 20 December 2026, from outside the hosting cluster. Five services: QSPRpred,
qAOP-App, MCT8 docking, SOM Prediction (sombie) and the OP PBK model. Sixteen reference tests,
all passing; one of them is marked `heavy` and runs on manual dispatch only.

The tests, the goldens and an earlier draft of this report were written on 17 December 2026 by an
attempt at this build that was interrupted, and are inherited here rather than rewritten. All
sixteen were re-run against the live services on 20 December, the heavy docking test included, and
all sixteen pass. **No golden was re-recorded**: every recorded value was checked against what the
service returns today and is still what it returns, so the numbers quoted below are unchanged from
the 17 December recording and a later group quoting them will get the same figures. Two things
were added: the qAOP-App dose and time windows, which the inherited test checked only for internal
consistency, are now recorded in `reference/qaop_app/ranges.json` and compared bound by bound; and
the QSPRpred inventory test now also asserts `applicability_domain_supported`, which the inherited
golden recorded but the test did not check. The findings are all still open — none of the five
services has changed, and none of the shared-file corrections has been made.

These are software regression checks. Each one sends a fixed input and compares the answer with a
recorded reference, pinned to the software or data release behind it. Whether the numbers are
scientifically right is Part A of the deliverable and is not tested here.

| Service | Verdict | What is pinned |
| --- | --- | --- |
| QSPRpred | pass | 9-model inventory, service 1.1.0 / QSPRpred 3.1.1, aspirin against both thyroid-receptor models |
| qAOP-App | pass | service 1.1.0, cisplatin 5 mg/kg at 672 h over four endpoints, the accepted and calibrated windows |
| MCT8 docking | pass | SHA-256 of the receptor and binding site, ethanol affinity (heavy) |
| SOM Prediction (sombie) | warn | SMARTCyp 2.4.2 / SPORES 1.3, toluene per-atom scores and ranking |
| OP PBK model | no-api | the compounds, organisms, routes, species and dosing bounds the served interface offers |

## QSPRpred — pass

`https://qsprpred.cloud.vhp4safety.nl/`, OpenAPI document at `/openapi.json` (valid), models at
`/api/v1/models`, predictions at `/api/v1/predict`.

Probed: the model inventory, and one POST predicting aspirin (`CC(=O)OC1=CC=CC=C1C(=O)O`, the
service's own example molecule) against the two thyroid-receptor models.

Returned: nine models at service version 1.1.0 on QSPRpred 3.1.1 — two docking-based XGBoost
classifiers for the Parkinson's case study, five archived random-forest regressors, and the two
thyroid random forests. Aspirin came back at 5.9989 for TRalpha and 6.3613 for TRbeta, both as
pChEMBL values, with no warnings. Random-forest inference is deterministic, so these are recorded
to within 0.05 and reproduced exactly.

Pinned: the service version, the QSPRpred library version behind the models, and the per-model
task, algorithm, unit, case study, the two capability flags and whether an applicability domain is
supported. A retrained model or a new descriptor version has to be re-recorded deliberately.

Worth recording rather than failing:

- Two of the nine models (`4or2_final`, `8t6j_b_final`) cannot be used over the batch API at all,
  because they need a docking step first. The service refuses them with HTTP 400 and the error
  code `model_not_available_via_api`, naming the model. A test asserts that refusal, because a
  service that quietly returned nothing instead would be the worse failure.
- Five of the nine report `applicability_domain_supported: false`, so a caller gets a number with
  no indication of whether the molecule is in the training domain. All five are in the `archived`
  case study.
- Aspirin is *outside* the applicability domain of TRbeta and the service still returns a value,
  flagged. That is the documented behaviour and the flag is asserted, so a silent change of the
  verdict fails the test.

## qAOP-App — pass

`https://qaop.vhp4safety.nl/`, OpenAPI document at `/openapi.json` (valid), health at
`/api/v1/health`, predictions at `/api/v1/predict`, the dose and time windows at `/api/v1/ranges`.

Probed: one POST at the calibrated in vivo point — cisplatin 5 mg/kg at 672 h, 250 Monte Carlo
iterations — and a GET of the accepted and calibrated ranges.

Returned: four endpoint trajectories (DNA damage, inflammation, necrosis, kidney failure) on a
100-point time grid ending at the requested hour, all 250 iterations surviving, no warnings. 5
mg/kg at 672 h is the only in vivo dose at which histopathology was scored, which is why the
request comes back clean.

Pinned: the service version and the final mean and median of each endpoint, within 15 per cent
relative. The model is a Monte Carlo over posterior parameter draws with no seed, so an exact
comparison is not available; five repeated 250-iteration requests on the day of recording spread
by 1.1 to 3.6 per cent, and 15 per cent leaves headroom while still catching a structural change.

Also pinned, in `reference/qaop_app/ranges.json`: the dose and time windows themselves. The in vivo
model accepts 0.1 to 10 mg/kg and 1 to 2160 h but was calibrated only on 1 to 7.5 mg/kg and up to
672 h; the in vitro model accepts 0.001 to 150 μM and 0.1 to 168 h against a calibrated 0.1 to
50 μM and up to 72 h. Narrowing or widening either window is a recalibration and not a software
fix, so each bound is compared value by value rather than only checked for internal consistency.
The test still also checks that the calibrated window stays inside the accepted one, and that the
recorded probe is inside the calibrated window.

Two further assertions are about honesty rather than numbers. The service states in its own
response that the band around its trajectories is not a prediction interval and that results are
unseeded; the tests assert both statements are still there, because a band that silently started
presenting itself as a prediction interval would mislead a reader far more than a drifted mean.

Nothing found broken.

## MCT8 docking — pass

`https://mct8-docking.vhp4safety.nl/`. No OpenAPI document, but a JSON API documented in the
Documentation tab of its own front page: `POST /api`, `GET /api/receptor`, `GET /api/binding_site`,
`GET /api/pose/{id}`.

Probed: the receptor, the binding site, and five docking runs of ethanol at the lowest search
settings the documentation offers (one pose, exhaustiveness 2) to measure the run-to-run spread.

Returned: an 8333-atom MCT8 structure, a 23-atom binding site, and an ethanol affinity around
-2.4 kcal/mol with the verdict "Unlikely Inhibitor". The five runs gave -2.467, -2.379, -2.381,
-2.380 and -2.384 kcal/mol; Gnina's search is unseeded, hence a 0.5 kcal/mol tolerance.

Pinned: the SHA-256 of both the receptor PDB and the binding-site PDB, their atom counts and the
first and last records of the receptor. There is no version endpoint and no release to quote, so
the structures *are* the release — a change to either changes every affinity the service can
report, and the docking golden records the receptor hash it was recorded against so that the two
cannot drift apart unnoticed.

The docking test is marked `heavy` per the suite's convention, even though this particular probe
finishes in about 1.5 seconds; a real ligand at the default settings takes two to four minutes, as
the interface itself says. It was run explicitly for this baseline
(`pytest tests/reference/models -m heavy`) and passed.

Found: `services.yaml` records this service as `api: none`, which is wrong — it serves the JSON
API above. Left uncorrected because that file is shared; see "Changes needed in shared files".

## SOM Prediction (sombie) — warn

The catalogue record points only at a Google Colab notebook
(`tutorials/sombie/site_of_metabolism_prediction.ipynb` in `VHP4Safety/vhp4safety-docs`). A Colab
notebook cannot be tested from outside: nothing runs until a reader opens it and starts a session.

What is testable is the REST service that notebook calls, `https://sombie.cloud.vhp4safety.nl`,
which the catalogue record does not mention at all. It is an MDStudio SMARTCyp deployment with a
Swagger 2.0 document at `/swagger.json` and a UI at `/ui`, serving `/smartcyp`, `/smartcyp_info`,
`/spores`, `/spores_info`, `/som_prediction`, `/plants_docking` and three docking helpers.

Probed: `/smartcyp_info`, `/spores_info`, and one POST of toluene (`Cc1ccccc1`) to `/smartcyp`.

Returned: SMARTCyp 2.4.2 over CYP3A4, CYP2C9 and CYP2D6, SPORES 1.3 behind the structure
preparation, and per-atom scores for all seven carbons of toluene. The benzylic methyl (C.1)
comes back as the most readily metabolised atom at a score of 55.82, which is the expected site;
SMARTCyp is a deterministic 2D rule-based score, so the tolerance of 0.5 absorbs rounding only.

Pinned: both software versions, the CYP models on offer, every atom's score and all three
rankings, and that the lowest-scoring atom is ranked first. A third test checks that the notebook
the catalogue points at still exists and still calls this service, which is the limit of what can
be said about the catalogue's own entry point.

Verdict is **warn** for the record, not the software: the service answers correctly and
reproducibly, but a user following the catalogue is sent to a notebook rather than to the API, and
the catalogue carries neither a licence nor a DOI for it (the suite's metadata layer already fails
`test_has_licence[sombie]` and `test_has_doi[sombie]`). The group guidance anticipated that
sombie would be Colab-only and untestable; it is not, and that is the finding.

## OP PBK model — no-api

`http://oppbk.cloud.vhp4safety.nl/`, which redirects to HTTPS. A Shiny application: the model runs
in an R session driven over Shiny's websocket protocol, so there is no HTTP endpoint to call and
no prediction an outside client can obtain. There is no API to invent a test around, and none was
invented.

Probed: the served page.

Returned: the running application (title "OP PBK model", Shiny markup present) offering twelve
named organophosphates plus a custom compound, two organisms (rat, human), two routes (oral, IV),
three simulated species (main compound, oxon metabolite, urinary metabolite), and about sixty
numeric controls.

Pinned: the compound list, organisms, routes and simulated species, and the defaults, minima and
step sizes of the four dosing controls (dose, number of doses, interval, simulation length). These
are the model's *offer*: a change to which organophosphates it carries, or to the bounds on a
dose, is a change to the model and not to the page. A fourth test asserts that no OpenAPI document
has appeared, so that the day the application does gain a machine API, this interface check fails
and can be replaced by a real reference test.

Found: the catalogue URL is `http://`, not `https://`; the service redirects, so nothing breaks,
but the record should be updated. The catalogue carries no licence for it either
(`test_has_licence[oppbk_model]` already fails in the metadata layer).

## Changes needed in shared files

Not made here, because these paths belong to the suite as a whole.

1. `services.yaml` records `mct8-dock` as `api: none`. It serves a documented JSON API; the entry
   should carry `docs: https://mct8-docking.vhp4safety.nl/#documentation` and the example request
   `GET /api/binding_site`, which is in `services.d/models.yaml` as a stopgap.
2. `services.yaml` has no entry for `sombie` or `oppbk_model`, although both are in-scope
   catalogue services. Their group, API posture and example requests are in
   `services.d/models.yaml` meanwhile.
3. `sombie` publishes Swagger 2.0, not OpenAPI 3. The contract layer's `openapi` key implies the
   newer document, so the fragment records the URL under `swagger` and the contract test skips it.
   Either the validator call in `tests/contract/test_openapi.py` should accept both, or the key
   should be named for what it holds.
4. Catalogue records, in `VHP4Safety/cloud` rather than this repository: `sombie` and
   `oppbk_model` have no licence, `sombie`, `qaop_app` and `mct8-dock` have no DOI, the `sombie`
   URL points at a notebook rather than at the service, and the `oppbk_model` URL is `http://`.

## Re-run

Re-recording any golden is a deliberate act in its own commit. What would legitimately force one:
a retrained QSPRpred model or a new QSPRpred library version; a recalibrated qAOP model, including
a moved dose or time window; a new MCT8 receptor structure or binding site; a SMARTCyp or SPORES
upgrade; a new organophosphate in the PBK model.

Nothing in this group was re-recorded between 17 and 20 December 2026. Anyone citing a number from
this report is citing the 17 December recording, confirmed live on 20 December.
