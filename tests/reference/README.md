# Reference-output tests

One directory per group. Each test sends a fixed input and compares the output with a recorded
reference in `reference/<service>/`, pinned to the data release it was recorded against. A group's
key is the same in three places: `group:` in `services.yaml`, its fragment `services.d/<group>.yaml`
(settings only its reference tests read), and its directory here. Each group's findings are in
`reports/<group>.md`.

| Group | Services | Status |
| --- | --- | --- |
| `aop-knowledge` | AOP-Wiki SPARQL and Snorql UI, AOP-Wiki API, AOP-Wiki RDF dashboard, WikiPathways AOP portal, VHP4Safety glossary | built |
| `chem-omics` | BridgeDb, CDK Depict, cpLogD, Flame, R-ODAF, ArrayAnalysis, xploreaop, TXG-MAPr | built |
| `models` | QSPRpred, qAOP app, MCT8 docking, SOM Prediction (sombie), OP PBK model | built |
| `molaop` | molAOP Builder, molAOP Analyser, AOP-Suite, AOP-Builder (not deployed) | built |
| `metadata` | ROBOT, ExpoPortal, Llemy, ToxTempAssistant, PathVisio, O-QT assistant; and the consistency layer, which checks the catalogue against the case-study pages and the public repositories rather than a running service | built |

Rules:

- A reference records *what the service returned when it was last known to be right*, plus the
  release of the data behind it. A changed release is a reason to re-record, not a failure.
- These are software regression checks. Whether a model's predictions are scientifically right is
  a different question, answered by validation against experimental data.
- Long computations (docking, full pipelines) are marked `@pytest.mark.heavy` and only run on
  manual dispatch.
