# Reference-output tests

One module per WP1.3 group. Each test sends a fixed input and compares the output with a recorded
reference in `reference/<service>/`, pinned to the data release it was recorded against.

| Group | Services | Status |
| --- | --- | --- |
| `aop-stack` | AOP-Wiki SPARQL, API and Snorql; AOP-Wiki RDF dashboard; BridgeDb | to do |
| `molaop` | molAOP Builder, molAOP Analyser, AOP Suite | to do |
| `models` | QSPRpred, qAOP app, MCT8 docking | to do |
| `transcriptomics` | R-ODAF, ArrayAnalysis | to do |

Rules:

- A reference records *what the service returned when it was last known to be right*, plus the
  release of the data behind it. A changed release is a reason to re-record, not a failure.
- These are software regression checks. Whether a model's predictions are scientifically right is
  a different question, answered by validation against experimental data.
- Long computations (docking, full pipelines) are marked `@pytest.mark.heavy` and only run on
  manual dispatch.
