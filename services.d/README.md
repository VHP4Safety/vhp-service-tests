# Per-group test configuration

Fragments merged into `services.yaml` by `vhptests.load_config()`, one file per group of
reference tests, so that groups can be developed separately. A fragment extends a service's
record key by key and never replaces the whole record.

The file name is the group key (`aop-knowledge`, `chem-omics`, `models`, `molaop`, `metadata`),
which is also the service's `group:` in `services.yaml` and the directory of its tests under
`tests/reference/`.

What goes where:

- `services.yaml` carries everything the contract layer reads, for every service in scope:
  `group`, `api`, `openapi`, `docs`, `sparql`, `example`, `timeout`.
- A fragment carries only what that group's reference tests read: endpoints to probe, reference
  inputs, tolerances, pinned identifiers. Put a setting here only if it is not already in
  `services.yaml`, and never repeat a contract key, since the fragment would silently win.
