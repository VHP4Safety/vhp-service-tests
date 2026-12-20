# Run reports

One file per group, written while the reference tests were built: which services were probed,
what each returned, what was pinned, and anything found broken. These are working notes behind
the figures in VHP4Safety deliverable D1.3.3.

The machine-readable results live in `results/`: `junit.xml` with the outcome of every test, and
`live-counts.json` with the counts measured live, each with its denominator and the date of the
run (written through `vhptests.record_live_count`; the contract and metadata layers add a pass
count per check at the end of every session). Those per-check entries carry two denominators:
`denominator` is the population the check runs over (the services in scope, or the developed
ones), and `detail.applicable` leaves out the services the check skipped as not applicable, such as
a service with no OpenAPI document. A pass rate is quoted against `detail.applicable`, and only from
an entry with `detail.complete` true, since a partial run overwrites the counts. A number quoted in the deliverable comes from a
committed baseline, `results/baseline-<date>/`, together with the `services.generated.json` that
names the catalogue commit it was measured against; a number found only in these notes is a
working observation, not a result.
