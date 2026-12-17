# Per-group test configuration

Fragments merged into `services.yaml` by `vhptests.load_config()`, one file per group of
reference tests, so that groups can be developed separately. A fragment extends a service's
record key by key and never replaces the whole record; put a setting here only if it is not
already in `services.yaml`.
