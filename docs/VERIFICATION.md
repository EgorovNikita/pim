# Verification

Run `python verify.py` from the repository root after installing the lock.
The gate digests are literal constants in that driver. The independent
synthetic inputs, fixed expected projections and checker live in
[tests/gates](../tests/gates/README.md). Never update expectations from
reader output. Check a proposed correction separately with a counterexample.

The driver first checks the six collision pairs and the checker's own
negative controls. It then requires all 20 Atlas and 36 Beacon replies
in a single shuffled run (seed 20261226). Each route has **two** separate
denominators of 15. The checker compares replies. The bridge independently
compares recovered histories to the original literal records, reversing
legacy migration for Atlas. Each distinct input is exported once per route
and reopened for each request in a fresh interpreter. The child receives
only the artifact path, route and local request. It runs in a temporary
directory containing the production package and receiver entry point,
without examples, gate inputs, parent working directory or PYTHONPATH. It imports before reading
the request and returns its recovered history for the parent to check.

Additional tests cover schema and graph errors, two independently predicted
histories (Cove and Dune), redaction, UTF-8, strict typing, changed citations,
missing inventory, damaged links, SDK-valid semantic loss, failed and repeated
imports, quick start and the demonstration. The SHA, clean-run logs, reviewer
verdict and remote CI are separate evidence. A successful local run alone
does not establish publication or independent certification.

## Historical context and future handoff

The earlier KTB 0.6.0 comparison motivated six distinctions in the
[rule index](SPEC.md). Both designs distinguish the role of a claim, its
applicability, scalar type, evidence target, end provenance and rationale.
PIM narrows the task to one linear decision profile and scoped observations.
It has no action grants, model scoring or dependency on benchmark software.
Historical agreement and a reported converter inventory loss are background
observations only. No prior scores count toward this implementation.

For a future external interoperability run, give an independent KTB-side
implementer the frozen schema, mapping and the three exports of a new
synthetic two-revision history with a late successor and a staging check.
Freeze the four local queries and expected histories separately before
delivery. Compare the entire typed history and source bindings, then both
knowledge cuts, production and a denied latest staging check. Record
refusals separately. No benchmark integration or certification is included.
