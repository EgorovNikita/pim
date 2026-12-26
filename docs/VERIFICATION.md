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

**REPLAY PROOF.** [Replay verification](REPLAY.md) composes the path
criterion with both time cuts, evidence ranking, refusal precedence and
every public field. It compares a checked Lean execution with the actual
reader and exercises four isolated mutations.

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

## Finite projections

From a clean checkout with the same Python environment and
[Lean installation](HEAD.md#reproduce-the-check), run
`python -I -B proof/projections.py`. The offline Linux workflow runs
this check through `python verify.py`. Ordinary reading and exchange
continue to require neither Lean nor a solver.

### Example

Here the successor is known at both cuts. Registering its predecessor
on October 17 leaves a gap at the first cut only. Erasing that date
creates a collision. Run this Python snippet from the repository root.

```python
from copy import deepcopy
from pathlib import Path
from pim.core import dumps, loads
from pim.sufficiency import measure

def example(name):
    return loads(Path("examples", name + ".json").read_bytes())

def erase(history):
    projection = deepcopy(history)
    del projection["records"][0]["recorded_at"]
    return dumps(projection).encode()

a, q, p = map(example, ("atlas", "query", "policy"))
b = deepcopy(a)
b["records"][0]["recorded_at"] = "2026-10-17T12:00:00Z"
later = dict(q, known_at="2026-10-17T12:00:00Z")
family = [(later, p), (q, p)]
r = measure([a, b], family, erase, explain=True)
print(r["witness"], [x["status"] for x in r["counterexample"]["replies"]])
print(measure([a, b], family[:1], erase)["sufficient"])
print(measure([a, b], family, erase, history=True, explain=True)["counterexample"]["path"])
```

Expect `[0, 1, 1] ['confirmed', 'conflict']`, then `True`, then
`['records', 0, 'recorded_at']`. The first pair shares a full reply at
the later cut. The narrower guarantee leaves a field unrecoverable.

### Measurement contract

* [measure](../pim/sufficiency.py) validates producer histories, supported
  queries and local policies. Supply a pure function from a history to
  bytes. It runs once per input on a separate copy before replay. A
  changed tree, non-byte result or inconsistent code on a repeated
  history fails. The caller must enforce determinism and exclude outside
  information. The code need only be meaningful in its fixed regime.
* Each vector holds complete `pim.reader.replay` outputs on the original
  data with the given receiver policy at each cut. `history=True` uses
  a single original typed tree instead. For precomputed vectors use
  `check(codes, vectors)`. Supply one list of C1 values per code with a
  common positive width. This lower-level API checks the supplied table
  and cannot attest the provenance of its entries. For multiple tables,
  `check_many(tables)` takes a nonempty iterable of (codes, vectors)
  and returns a report per table in order, sharing one Lean invocation.
  Each experiment has its own row labels and work list.
* Both return `codes`, `vectors`, row count `n`, distinct code count
  `classes`, count of nonconstant classes `bad`, uniform exact-vector
  ceiling numerator `best`, Boolean `sufficient` and `witness`. A positive
  verdict has no witness. On failure `[i, j, k]` indexes the two rows
  and a differing column from zero. The choice can change with row order.
  With `explain=True`, `measure` adds `counterexample` containing both
  histories, the common bytes and either the question, local policy and
  both replies or a differing key/index path. It is null on success.
  These private diagnostics contain originals and belong only with an
  authorized evaluator. Never send them through an exchange route.

### What Lean checks

In [Sufficiency.lean](../proof/Sufficiency.lean), `factor` constructs
a decoder on the image using choice of a preimage, and proves necessity
by congruence. `table_factor` specializes the result to table members.
`Constant` quantifies over any two members independently of traversal.
`exact_result` proves that `scan` returns none iff this condition holds
by sorting complete code tokens and comparing adjacent vectors.
For equal codes at two positions, sortedness forces every intermediate
code to be equal. Induction along adjacent equalities then gives equal
vectors. Sorting is a permutation, so this covers every original pair.
`witness` proves
that every reported pair belongs to the table, has equal code and
differs at the computed position. Unequal lengths are distinguished at
or before the first missing entry. `in_family` puts that position within
the common width on a rectangular table. Empty tables satisfy the
mathematical condition vacuously and are refused as experiments.
`order`, `duplicate` and `relabel` establish invariance of the verdict
under permutation, repetition and changes of labels preserving the set
of code/vector pairs. `work_size` proves exactly `n - 1` adjacent pairs
on a nonempty table. For fixed token and vector widths Lean's merge sort
uses O(n log n) code comparisons, followed by at most n − 1 full vector
comparisons. Live storage is linear plus the input. Variable sizes also
charge for bytes read and common prefixes compared. The comparison and
storage bounds are algorithmic arguments. Only the work-list length is
machine proved. The proof has no row limit.

### Binding and limits

The adapter writes the proof and [audit](../proof/SufficiencyAudit.lean)
as one source in a fresh directory. It calls pinned Lean 4.24.0 directly
with warnings treated as errors and `--run`. It evaluates `scan` as
`search (workload rows)`, sharing the work list with the size counter.
`question` determines the distinguishing column. The driver checks the toolchain commit,
all requested axiom reports and the exact output shape. Only propositional
extensionality, classical choice and quotient soundness are allowed.
Missing Lean, wrong version, timeout (120 seconds per invocation),
diagnostics or disagreement abort the measurement. No generated kernel
or precompiled project module is substituted.

Each row contains a decimal position, the complete code and one token per
answer, separated by spaces. Each data token has a dot prefix and standard
Base64 of its bytes. This keeps empty codes distinct from missing tokens
and preserves arbitrary bytes. Answers use compact sorted UTF-8 JSON with
C1 validation. Decoding recovers the original typed tree up to member
order. Arrays, repetitions, absent keys, nulls, strings, Booleans and
integers remain distinct. The code comparison ignores row positions.
Python computes class counts after execution from full frozen values
using dictionaries with equality checks. A second pass sorts the original
(code, vector) tuples and counts contiguous runs. It checks all four
statistics, including the sum of the largest multiplicities within each
code. Neither path treats hash equality as data equality. Python checks
the verdict and witness against the frozen data.

Trust includes the statement, toolchain and execution, IO and table
adapter, CPython, C1 serialization, policy inputs, sample coverage and
the mapping of questions to columns. Sample counts and decoder behavior
remain outside this proof. Replay semantics, time conversion, visibility,
access and evidence ranking are tested separately. The existing head
proof applies only after its own preconditions. Finite agreement cannot
establish general replay correctness or authorize a P1 projection.

[Runtime checks](../proof/projections.py) inspect the actual table before
Lean runs, trace replay and kernel calls, and inject a reversed valid
witness to verify consumption. Predetermined full replies cover a late
predecessor, unanimous tie, both faulty tie breakers, hidden latest
observation with an older candidate, hidden head and withdrawn review.
In disposable copies the probe requires rejection of a forged verdict, a
caller bypass with the correct pair, omission of the only distinguishing
pair, an additional axiom and a search skipping the last adjacent pair.
Each rejection must match its expected diagnostic.

The small independent oracle checks every distinguishing triple, so the
implementation may choose a different valid witness. Its fixtures include
one class, all distinct codes, near prefixes, duplicates, types, reversed
orders and a late differing column. Empty and ragged tables fail admission.

### Measuring the scan

Run `python -I -B proof/benchmark.py` for JSON lines, or append `--smoke`
for eight-row controls. The driver uses one fresh Python process per case.
The measured `check` uses the ordinary audited Lean path. For each of 320,
1,280 and 5,120 rows it checks both a constant table and a last-row,
last-column collision. All four columns have fixed width. Equal codes
exercise the full vector comparison on every adjacent pair. The small
[control](../proof/PairOracle.lean) materializes all ordered pairs on
identical input bytes only up to 320 rows. The driver checks counts,
verdict and witness, including the stable last pair on the sorted path.

* `work_pairs` is the actual work-list length. A negative search can stop
  before the end of the list. This counter excludes merge comparisons.
  `table_bytes` includes the labels and encoded input.
* `lean_input_ns` includes reading and parsing. `kernel_ns` measures
  constructing the work list, finding and formatting the verdict and
  counting the list. `lean_process_ns` includes process startup, checking
  source, IO and execution. `version_ns` is the separate toolchain check.
  `total_ns` includes the Python call, serialization, temporary files,
  measurement overhead, Lean, recount, witness check and decoding.
  It excludes fixture generation and starting the Python worker.
* `lean_peak_bytes` is the child high-water RSS on Linux, including the
  small version probe in the per-worker maximum. Windows samples Lean's
  peak working set at 5 ms intervals and may miss a final increase.
  This measures the Lean process separately from the Python parent.

The pair control shares the proof source but has a smaller audit. Compare
kernel timings for algorithm cost and whole-call timings for user cost.
Single observations can include startup noise. The work bound and
correctness checks do not depend on a timing threshold.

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
query-relative projections and composition. The
[projection theorem](#finite-projections) has a separate Lean proof.
Composition assumes the stated route premises. Pairwise tests cannot
prove universal losslessness.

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

## Dependency profiles

The existing Verify job runs [the profile tests](../tests/test_compat.py)
through unittest discovery. Run `python -m unittest tests.test_compat -v`
for this subset alone. The tests cover exact citations and denials,
two independent time cuts, shared children and the native Core mapping.
They also check publication failures, damaged artifacts, a fresh receiver
and separate one-packet readers. These checks exercise the
[profile contract](COMPAT.md) independently of the Lean replay results.
