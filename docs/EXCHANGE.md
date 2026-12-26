# Exchange subsets 0.1

Native JSON retains the complete history including record order. Both
directory routes require a nonempty, single-origin history with one copy per
ref. They use the joint 0.1 profile and preserve scope order as supplied.
Only the specified layouts are accepted. Use a stable local directory and
a single writer. Export stages the result beside the destination, validates
a readback, compares typed history and publishes a new file via hard link
or a new directory via rename. The filesystem must support those operations.
Import validates in memory and publishes native JSON by the same procedure.
No credentials, local policy or answers are exported.

Errors are closed. Unsupported versions, semantic modes and capabilities
are refused. A missing required extension, count mismatch, extra field,
noncanonical mapping or unresolved endpoint fails validation. Link and
identity conflicts can also return conflict. The receiver reconstructs each
wire record to check agreement of native fields and extensions. An internally
consistent edit may be a valid *different* claim. Neither carrier proves
authenticity. Keep trusted references separately.

## OMP directory

[Editor's draft 0.6.1, sections 1, 3, 4 and 6](https://github.com/The-AI-Disclosures-Project/Open-Memory-Protocol/blob/e3cbca8eaab9277ae515436591eabc0b427482c0/core-protocol/SPEC.md)
has SHA-256 `831998b6c95079b88e7d823f567a889f471d696fa489873db26d9ea0ea3cc5ed`.

- manifest.json declares protocol_version 0.6, origin, exported_at in UTC,
  selection history, intent copy and extensions_required [x_pim]. Its x_pim
  holds version 0.1 and optional imported_at and history extensions.
  The mandatory files array contains exactly one object with path
  memories.jsonl, kind memories and integer count. One UTF-8 object per
  LF-terminated line. No inline records, archives, stubs or deletion stream.
- identifier is lowercase UUIDv5 in the URL namespace over the UTF-8 string
  `pim:` followed by origin/entity. x_pim.entity preserves the original
  identifier. rev is unchanged. Resolve links by (identifier, rev) inside
  the manifest origin. Keep original order and reject duplicate wire keys.
- scope, created_at and valid_from carry scope, recorded_at and effective_at.
  Explicit ends use valid_until. Derived ends use x_pim.derived with at and
  successor to avoid unconditional expiration. Body uses text/plain. A
  has_body bit distinguishes original prose from generated display text.
- The first link is supported_by, type file, with an inert source key as
  target. Then come accepts, supersedes and verifies where present, type
  memory with target and rev. Legacy provenance with a known contributor
  kind and contribution carries actor as id. Otherwise the system contributor
  records the adapter import and x_pim.actor preserves the original label.
- Per-record x_pim also holds version, kind, topic, qualifiers, optional
  typed value, reason, outcome and extensions. All names are literal.
  Missing inventory is always a refusal, including on an artifact returned
  by an external converter. No recovery heuristic or indirect route is used.

## Portable Memory

[Format 1.2, sections 1–3 and 10](https://github.com/MacPaw/portable-memory/blob/0a995b91b142bd0119a161a407a8a303eff0bc39/Spec/portable-memory-spec.md)
has SHA-256 `b880749be89c3cd016a16dc0f697c7a12d2e54a8518ce1087baf0f3b65d61848`.
[SDK 0.5.0](https://pypi.org/project/portable-memory/0.5.0/) wheel SHA-256
is `0dafd3a3548b1544384fe0dd388180f2ead35e0e7e86be3fae08ca22d30416be`.

- Use BundleExporter on an InMemoryStore, full unsigned L2 format 1.2.0
  with generator pim/0.1, SDK defaults, manifest.json, CHECKSUMS,
  items/episode.jsonl and optional empty audit directory. Check exact
  manifest, inventory, counts and checksums, run BundleValidator and then
  BundleImporter into a new store with reembedding disabled. Read back
  accepted episodes and their SDK extension maps. No other kinds, delta,
  signature, embeddings, evidence pack or tombstones are supported.
- Episode id is the entire ref. Use summary for topic, details for original
  body or display text, actors for the one actor and sourceID for source.
  Map effective_at, recorded_at and imported_at to eventTime, mentionTime
  and ingestionTime respectively. With no import time use registration as
  the carrier placeholder. Only an explicit until sets expirationDate.
- The foreign x_pim field has version 0.1, original zero-based position
  (the SDK sorts by id), has_body, kind, scope, qualifiers, optional value,
  reason, outcome, extensions and typed links under their PIM names.
  Derived endpoints use the same derived object as OMP. Position zero
  alone carries history containing optional extensions and imported_at.
  No scope defaults are inferred from carrier context or sensitivity.
  Keep bundle access restricted until a PIM-aware reader enforces scope.

## Legacy migration

Run `python -m pim migrate inline.json migrated.json` only for Atlas
x_decision 0.1 nonempty inline copy histories. The origin, identifier and unique
revision alias form the ref. Preserve text/plain prose, one contributor,
supported_by and pinned links. Store the original export instant,
contributor attributes and optional ancestors in legacy.* metadata.
Original created_at is registration. Only this input dialect explicitly
makes decisions unrestricted inside their exact scope, with environment
on observations. No rationale extraction or inferred structured values.
The strict OMP reader never treats an inline migration as a directory.
