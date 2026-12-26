# Decision Memory acceptance protocol

The public test interface below decouples the examples from the normative PIM encoding. Each line in `vectors.jsonl` contains an ID, an English description, an input and a manually fixed expected result. The checker sends only the input. The fixtures are synthetic. Cases exercise the semantics of a single query with local policy supplied by a trusted caller. No operation authorizes an external action.

## Run locally

Use Python 3.10+ for the checker. The development agent supplies the command after `--` in the repository. The name `tests.pim_gate` and the `--via` flags below illustrate that contract. Run from the repository after setting `$kit` to the extracted bundle directory.

```powershell
python "$kit/gates/check.py" selftest
python "$kit/gates/check.py" run --cases B09,B10,B11,B13,B14 -- python -m tests.pim_gate
python "$kit/gates/check.py" run --shuffle 20261226 -- python -m tests.pim_gate
$routes = 'A05,A08,A09,B01,B05,B06,B07,B09,B10,B11,B13,B14,B15,B16,B25'
python "$kit/gates/check.py" run --cases $routes -- python -m tests.pim_gate --via json
python "$kit/gates/check.py" run --cases $routes -- python -m tests.pim_gate --via omp
python "$kit/gates/check.py" run --cases $routes -- python -m tests.pim_gate --via portable
```

Check each exit code. The optional timeout defaults to 120 seconds per local command. The reader receives UTF-8 JSON Lines on standard input and writes one JSON object per line in order on standard output. Put diagnostics on standard error. Expected domain failures are normal structured replies with process exit 0. Operational errors or mismatches fail the test. The checker rejects extra, missing or duplicate keys, missing or extra replies, and wrong JSON types. An ordinary JSON number must remain distinct from a Boolean and a string. Every candidate reply must be computed through the shipped implementation. Keep the fixture adapter thin. Tests may translate names and references but cannot select decisions, repair missing input, override statuses or read the answers. The public checker provides regression coverage. It assumes a trusted local executable. It cannot certify independence.

### Input boundary

- `fixture` selects an input vocabulary. Both groups use `packet` for imported, untrusted data. The harness independently supplies `query` and `local` for the receiving process. Keep local review and current source availability outside all transmitted memories.
- `query` selects the exact scope set, topic, requested environment and two inclusive time cutoffs. The view also names an origin. Query scope elements are unordered. `local.reviewed` authorizes reading only. `local.hidden` identifies records whose supporting source cannot be read. Treat source references as inert, local test identifiers.
- For a transfer test, materialize the packet before revealing the query to the receiving process. Transfer each unique history once where practical, then query it repeatedly. No result, sender-side lookup table, local authorization, cached object or caller-specific hint may travel alongside it. The receiver may know the published profile and adapter version.
- Inspect `id`, `name` and `expected` only from the test driver. Keep IDs and ordering out of product decisions. Use additional independently selected examples to detect fixture-specific logic.

### Group A · 20 Atlas history cases

The original Decision Memory 0.1 example uses a small inline vocabulary named `x_decision`. The English rendition preserves the original identifiers, revisions, relations, cutoffs, variants and four expected result fields. Each variant is materialized in full. An unknown extension version in A18 must be refused. Treat the inline form as a legacy fixture, separate from the strict directory transport.

In this explicitly selected legacy vocabulary, a decision applies to its topic inside its exact access scope. Environment is carried on observations. Do not infer this legacy convention for a new packet. Keep bodies as prose and proposal relationships as links. Never synthesize structured reasons or values by parsing the English text. The history contains one origin and unique revision aliases for output and hidden-source simulation. Full internal identity still includes origin and identifier.

Responses contain exactly the following keys.

- `status` is the decision status. The vocabulary includes `unreviewed`, `unsupported`, `unknown`, `conflict`, `source_unavailable` and `confirmed`.
- `decision` is the selected revision alias or null.
- `implementation` is `observed`, `mismatch` or `unverified`.
- `evidence` is the decisive observation alias or null.

A05 and A04 ask about the same effective date under different knowledge cutoffs. A08 and A09 ask about different environments. A10 belongs to another space. A11 and A12 test denial without fallback. A13–A20 cover graph errors, invariance, version negotiation and ambiguous or stale evidence.

### Group B · 36 Beacon profile cases

The test-only `decision-view` uses readable labels of the form `origin/entity/revision`. It represents a list of claims with a subject key (`topic` here), access scope, applicability, kind, author, source, times and kind-specific data. These field names and labels impose no storage layout, identifier syntax or namespace on PIM. References use the entire label. `hidden` similarly uses the whole reference. A decision or proposal may include a typed value and a separately asserted reason.

An omitted `until` is open-ended. A supplied `until` is exclusive and explicit unless the record also identifies the successor from which that endpoint was derived. In B13–B15 the successor takes effect March 12 but is registered March 14. An explicit expiry operates on March 12. A derived end acts only through a visible successor. Check that the successor exists, supersedes the right assertion and starts at the stated endpoint. B34 deliberately violates this. Preserve the original registration time across import.

An explicit empty `qualifiers` object records an unrestricted decision. An environment constraint must match exactly. A missing restriction object for a potentially decisive claim is uncertain. This includes a successor that might have displaced an earlier decision. Verification in this profile requires a positive match to the requested environment and exact decision identity. An observation with missing applicability cannot establish implementation. The `actor` and `source` strings are synthetic labels. A reference records attribution, without certifying the honesty of its issuer.

Use the same four output keys, with full reference labels. Add exactly `value`, `reason`, `decision_source` and `evidence_source`. Use null for absent information. If the decision is unavailable, all reference and payload fields must be null and implementation must be `unverified`. An inaccessible observation suppresses its own evidence while preserving the separately available decision. Missing rationale means no rationale can be cited. It need not erase a known decision. Additional decision statuses are `indeterminate` for insufficient applicability information and `invalid` for structurally impossible input. These strings are test projections. Publish an unambiguous mapping from the product's typed results.

The six controlled information losses in `check.py` require exactly equal projected inputs and distinct expected outputs. No deterministic reader receiving only the reduced input could be right on both members. This is a local necessity argument conditional on the requested outputs, absence of side channels and the specific erasure. It says nothing about the uniqueness of a serialization, overall benchmark performance or the best format for an LLM.

## Evidence beyond reply matching

For each of the 15 valid route cases in the command above, compare the complete normalized history and source bindings after import in a fresh process. This includes an unselected proposal, supersession edges, original and derived time meaning, qualifiers, author, evidence target, explicit reason, scalar type and optional extension data. Compare equivalent timestamps or identifiers only under a documented reversible mapping. Do not compare two values produced by the same lossy normalizer. Start from the literal source records and have a test or reviewer inspect the resulting carrier independently.

Mutate a stored artifact after export, then re-import. Test at least a missing mandatory carrier inventory, a changed target or source, and deletion of a semantically necessary extension. A structural fault must be rejected. A valid semantic change must alter the corresponding claim, status or fidelity result. A reader cannot be expected to recognize a well-formed forgery without an independent trusted reference. Keep these tests separate from the original response counts.
