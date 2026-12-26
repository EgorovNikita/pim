# Verification

Run `python verify.py` from the repository root after installing both
Python locks and [the pinned Lean release](HEAD.md#reproduce-the-check).
The gate digests are literal constants in that driver. The independent
synthetic inputs, fixed expected projections and checker live in
[tests/gates](../tests/gates/README.md). Never update expectations from
reader output. Check a proposed correction separately with a counterexample.

**HEAD PROOF.** Before running the historical tests the driver checks
[the path theorem and generated module](HEAD.md) for D2 and R1.4.
The proof covers every finite folded acyclic selection, including gaps
and empty selections. Separate runtime checks exercise both callers,
cycle rejection and an independent path oracle on 70,831 acyclic cases.

The original gate checks the six collision pairs and the checker's own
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

## Five-layer evidence map

Install both hash locks as shown in the [quick start](../README.md).
The same `python verify.py` command runs the original gates, unit tests,
demo and [conformance suite](../conformance/check.py) offline. Each row
below is a required check. A successful run gives PASS only within the
listed domain. Record its commit and platform with the transcript. A
missing run provides no implementation evidence for that revision.

| Contract and domain | Independent oracle and defect witness | Product path and IMPLEMENTATION_TEST |
|---|---|---|
| L1 C1–C3, one key and three tagged payloads | Pairwise difference iff either fold conflicts. Erasing tags merges true and 1. | `pim/core.py` graph, partition and schema.json. Matrix group1 checks 49 ordered pairs, five lexical failures and foreign routing. |
| L2 D1–D2, R1.5/R2, two observations | Maximal set before denial equals the two-record branch procedure. Early filtering exposes an older observation. | `pim/reader.py` evidence and replay. Group2 fixes rank order before building 400 cases and two more denials. Fen checks every field, including a one-second knowledge boundary. |
| L3 R1.1–4, visible first decision and scoped successor with optional positive lifetime | Exactly one characteristic predicate holds and agrees with head-first selection. Early removal of an expired head revives its ancestor. | `pim/core.py` head and `pim/reader.py` read. Group3 compares 600 direct answers and 600 per route over 120 distinct histories per route, plus B13–15 and both March 11 cases. |
| L4 P1, one optional body and fixed display | A tag and text agree iff optional bodies agree. Omitted prose and explicit identical prose collide without the bit. | `pim/exchange.py`, `omp.py`, `portable.py`. Group4 checks 16 typed histories per route. Witness replay checks actual text and presence bits. |
| L5 P1, single writer and two attempts | First accepted payload persists and local review stays fixed. Overwrite changes the stored token. | `pim/exchange.py` export, receive and ingest. Group5 checks real destinations, refusal, retry, receiver policy, byte preservation and subsets on all routes. |
| CAL-01 C3/P1, six years and four fields per route | Raw strings must equal input instants. Unpadded 0999 violates the grammar. | `pim/portable.py` episode/extract/decode. Matrix dates requires 72 publications. Boundaries combines years 0001–0999 and rejects short, impossible and fractional expirations after recomputing all digests. |

**ARGUMENT.** [SPEC](SPEC.md) gives the structural premises for duplicate
folding, chain closure and uniqueness, stability under late additions,
query-relative projections and composition. The last two theorems assume
their premises. Pairwise tests cannot prove universal losslessness.

**SMT_MODEL.** [models.py](../conformance/models.py) uses quantifier-free
Boolean and linear integer formulas with an exactly-one pseudo-Boolean
constraint for L3. Each fragment has a satisfiable nontrivial instance,
an unsatisfiable domain-constrained negation and a satisfiable faulty-rule
witness. Times are integer order ranks, scalar tags distinguish Boolean,
safe integer and text, string and stored-content tokens preserve equality.
L2 encodes target, environment (other, exact or unknown), denial, times
and which observation is usable. L3 projects to unknown, first or second.
L4 checks equality of representations. L5 abstracts admission to a bit
and storage to an atomic transition. It omits the filesystem and assumes
policy stays local. These are models of fragments. No production function
is translated into logic.

[temporal.py](../conformance/temporal.py) translates only its own two
comparison functions. The seven QF_LIA questions are totality, uniqueness,
reader disagreement, faulty-reader disagreement, the fixed March witness,
the exact provenance ambiguity region and a shared answer after erasure.
The required results are U U U S S U U (U means unsat and S means sat).
The driver checks the two returned assignments against Python predicates.
For L1–L5 it evaluates every satisfiable formula in its model, then binds
each fault to concrete product inputs using the modeled tags, order ranks,
equality and flags. The checks compare typed JSON trees, including trace,
against [matrix.py](../conformance/matrix.py) templates and preassigned
expected outcomes. The templates never call the reader.

Z3 4.13.3.0 runs with default options plus 10,000 ms per check and 60 s
per standalone stream. The driver regenerates both SMT-LIB streams,
requires byte equality and pinned SHA-256, replays with the environment's
Z3 executable and checks the IDs and verdicts. Unknown, timeout, empty
live domain or stale files fail verification. To retain assignments run
`python -I -B conformance/models.py > receipt.json`. Trust includes the
formulas, translator, solver, Python, oracle, mappings and dependency locks.
A second invocation of Z3 is a reproducibility check with the same engine.

**EXHAUSTIVE_FRAGMENT.** Ranking the four times consecutively from the
smallest preserves every comparison including ties. There are 75 rank
tuples times two end origins. Registration-first selection fails 36 of 150.
Erasing provenance matters in 18 of 75 orders. The other 450 requests
sample a scope mismatch, a one-day successor lifetime and both together.
They do not exhaust arbitrary intervals or graphs.

**IMPLEMENTATION_TEST.** [boundaries.py](../conformance/boundaries.py)
also checks R1.3 precedence, stability and its broken-link counterexample.
Disposable mutations must fail for untyped symbolic equality and for
dropping the usable observation from an otherwise correct answer trace.
[wire.py](../conformance/wire.py) inspects raw carrier fields independently.
[chains.py](../conformance/chains.py) removes each sender before import.
For each direction require two full histories against the literal original
and six full final replies including changed local policy. To inspect both
runs use `python -I -B conformance/chains.py --repo . --save out` with an
unused directory. These tests exercise direct adapters and fresh CLI
processes. They make no claim about third-party converters or all possible
inputs.
