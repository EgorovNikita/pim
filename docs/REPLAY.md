# Executable replay verification

Run `python -I -B proof/verify_replay.py` from the repository root with
[Lean 4.24.0](HEAD.md#reproduce-the-check) and the project environment.
The same check runs under `python verify.py`. Ordinary reading uses no
Lean, solver or network service.

## Model boundary

[Replay.lean](../proof/Replay.lean) starts at R1.3, after these premises.

* The caller has reviewed the exact authorized partition and supplied a
  complete current hidden set. No source resolution takes place in Lean.
* C1 parsing, closed shapes, calendar checks, supported features, routing,
  typed duplicate folding and the R1.2 partial graph checks have succeeded.
  Every admitted ref occurs once and the lookup gives that exact row.
  Edges, kinds, times, source bindings, qualifiers, expiry provenance and
  payload presence are faithful. Opaque payloads retain scalar tags.
* The table contains every row of the selected partition, including hidden
  and later rows. Missing qualifiers remain explicit. A known unrestricted
  decision and a missing decision condition have different flags. A missing
  observation condition and an empty one both have unknown environment.
* The selected decision refs are distinct and acyclic. Filtering preserves
  distinctness and the full graph's decreasing rank on internal edges.
  A filtered-out predecessor can still be named. The path theorem tests
  closure and connectivity rather than assuming either.

The proof concerns finite tables under those premises. Full producer
validation separately checks all partitions, global identities, complete
qualifiers and all decision environments. A partial read can diagnose a
condition or ignore an unrelated malformed payload when validation fails.

## What the proof says

1. `missing_exact` and `eligible_exact` give both inclusive comparisons.
   Unknown decision applicability wins before connectivity. `correct`
   uses [Head.correct](HEAD.md) to relate the same executable program to a
   covering path, the empty set or a conflict. The head's explicit end
   takes precedence over access. A derived end acts through the successor.
2. `candidate_exact` requires the head's exact ref as observation target,
   both time cuts, and a matching or unknown environment. `leaders_exact`
   proves that taking all greatest effective times then all greatest
   registrations within them gives precisely the lexicographic maxima.
   Neither filter receives policy information.
3. `refusal_order` and `selected` characterize all five findings.
   An empty candidate set gives absent. An unknown environment among
   maxima gives incomplete. Multiple known maxima give ambiguous even
   with identical outcomes or hidden sources (`tie`). A single known
   maximum can be denied or used. `no_promotion` makes every usable
   observation the unique maximum across all candidates.
4. `correct` relates the public reply to the head specification and
   the evidence conditions. `order` proves equality of the whole reply
   under permutations of refs with lookup and policy fixed.
   `redaction` enumerates all public fields independently. A blank
   reply has only a permitted status, its issue and unverified. A
   confirmation can copy the accessible live head. Only an accessible
   known unique maximum can add an outcome, citation and trace ref.
   This is a provenance property. It allows reporting denial and makes
   no secrecy claim about coincident text already in accessible fields.

## Differential binding

[The driver](../proof/replay.py) invokes `pim.reader.replay` and temporarily
wraps the real visibility, head, candidate and maximum calls. It checks
selected rows against the entire folded records by typed equality. Lean
receives the **pre-cut** folded partition, both query times, environment
and hidden refs. The driver compares all executed intermediate selections,
head result and every public field, including the order of trace refs.
The checked Lean program runs directly from Head, Replay and
[ReplayAudit](../proof/ReplayAudit.lean) in a fresh directory. It checks
the same toolchain and axiom allowlist as the projection proof. Missing
execution, diagnostics, missing cases or disagreements fail verification.

The internal test transport uses decimal UTC digits, preserving the
order of validated fixed-width timestamps. ASCII refs exclude the list
and field separators. Optional data uses a separate absence marker and
dot-prefixed Base64 of compact sorted UTF-8 C1 JSON. No user data is
compiled as source. This transport is private to the verifier.

In a single-threaded isolated verifier, `proof.replay.verify(cases)`
accepts a nonempty iterable of reviewed, admitted (history, query, local)
triples. It returns `checked`, `input_sha256` and `output_sha256`. Each
digest covers the ordered concatenation of UTF-8 `pim.core.dumps` plus LF,
respectively on three-element arrays and full public responses.
Digests bind a transcript for comparison. Equality checks use the values.

[The probes](../proof/verify_replay.py) vary the cuts independently, access,
environment, qualifiers, order, duplicate rows and scalar types. They
include competing successors, a visible gap, expiry and unknown decisions.
Separate precondition tests cover review, capability, routing, graph and
validation precedence. Four disposable Python copies change the knowledge
boundary, evidence rank, access decision and evidence citation. Each must
fail at its specified field against the original checked Lean execution.

The Lean kernel, library, compiler, runtime, IO, Python interpreter,
projection to tokens, trace wrappers, graph validation and local policy
remain trusted. Python correspondence is differential on those probes
and any additional supplied cases. This does not prove arbitrary Python
execution correct or grant action privileges.
