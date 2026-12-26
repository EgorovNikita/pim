# Dependency compatibility profiles 1.0.0

This document defines an opt-in reader and native JSON mapping for
`depbridge/1.0.0` (one chain) and `depgraph/1.0.0` (a local DAG).
The following rules are normative for [pim.compat](../pim/compat.py).
[Core and Decision Memory 0.1](SPEC.md) keep their existing meanings.

## Closed data model

Each object below requires exactly the stated keys. Decode strict UTF-8
JSON without a BOM. Reject duplicate keys at every level, unpaired
surrogates, null, fractions, exponent notation, non-finite numbers and
out-of-range integers. Every number is an integer from 0 through
9007199254740991 inclusive. Booleans are distinct and allowed only where
specified. Each identifier, component name, project and source must match
`[A-Za-z0-9._-]{1,96}` in full. Compare literally, including case.
The only wildcard is the mandatory project `*` on requirements.

The whole history W has `protocol` equal to one of the two exact version
strings above and `facts`, an ordered array of 1–4096 objects. Each fact
has `id`, `source`, `project`, `since`, `seen` and `kind`. IDs and source
keys must each be unique in their own namespace. Both times are integer
ticks in a common epoch. The following table lists all additional fields.

| kind | Identifiers | Integers | Meaning |
| --- | --- | --- | --- |
| requires | parent, child | minimum | Directed edge from parent to child |
| version | component | version | Installation in a single project |
| waiver | rule | accept, until | Exception for the referenced requirement and exact installed version |
| revoke | waiver | | Withdrawal of the referenced waiver in the same project |

Validate all facts before filtering, including future and unrelated facts.
Resolve references by exact fact ID and kind in either array direction.
Allow at most one waiver per (rule, project) and one revoke per waiver.
Require `until > since`. The requirement endpoints define all nodes.
Reject self edges, repeated directed pairs, cycles and versions outside the
topology. A component may lack any version. The chain profile requires one
connected path of 1–8 edges with the first parent as query root. The DAG
profile allows branching, joins, disconnected components and a query
root at any node, including a leaf. Neither profile orders facts by time.

Each query has `qid`, `root`, `project`, `as_of`, `known_at` and `local`.
The root must be in the topology. A project may have no facts. Both cuts
are integer ticks. Local policy has a Boolean `reviewed` and a list
`hidden` of distinct source keys present in W. A batch has 1–4096 queries
with unique qids. Validate the entire batch before emitting rows in order.
Invalid input fails with a generic error without identifiers, even on a
refused request. No business status represents malformed data.

## Read and disclose

1. Reauthorize locally for each request. The trusted holder validates W
   and the query, including the current local policy. Filter by
   `since <= as_of` **and** `seen <= known_at`. These cuts are independent.
   Use global requirements and only the requested project for other facts.
2. Start with the root. Follow every visible outgoing edge of every
   reached node, including when a version is missing or a branch fails.
   Include every traversed requirement and every visible version of every
   reached node. Union support by fact ID at joins. Count distinct version
   numbers per node while retaining all supporting facts.
3. For each traversed edge with exactly one distinct child version below
   its minimum, include its visible waiver only if `accept` equals that
   version and `as_of < until`. Include any visible revoke targeting that
   included waiver. Such a revoke disables the exception. Exclude both
   records for compatible, missing or ambiguous child versions, and for
   inapplicable waivers. Evaluate shared children separately for each edge.
4. If review is false or any required source is hidden, release only
   `{"qid":…,"denied":true}`. Never retry after removing a hidden fact.
   Otherwise release a fresh object with `qid`, `root` and `facts`, containing
   the complete selected support in original order. Give the answer reader
   only one such packet at a time. Never include a policy, other queries,
   unused facts or a previous answer. The holder must protect this channel.
5. The reader returns exactly `qid`, `status`, `evidence` and `sources`.
   A denial gives `denied` and two empty arrays. Otherwise use the first
   applicable row below. Return all supporting fact IDs and all their
   source keys as independently sorted unique arrays in ASCII order.
   Equal statuses alone do not establish equal answers.

| Condition | Status |
| --- | --- |
| Any reached node has multiple distinct versions | conflict |
| Any reached node lacks a version | unknown |
| Any minimum fails without an included, unrevoked waiver | block |
| All other authorized cases | allow |

## Native transfer

Export a [Core 0.1 JSON history](EXCHANGE.md) with exactly these members.
In the illustration, W stands for the entire object and digest for a string.

```text
{"version":"0.1","selection":"history","requires":[],"tombstones":[],
 "records":[],"extensions":{"compat.history.v1":{"history":W,"sha256":digest}}}
```

The digest is lowercase hexadecimal SHA-256 over UTF-8 bytes of
`pim.core.dumps(W)` (sorted keys, compact separators, no final newline).
The file writer uses the same canonical serialization for the envelope
and appends LF. Preserve all scalar types, presence, IDs, integer ticks
and array positions. Object member order and whitespace are immaterial.
Never convert ticks to calendar dates. No query, policy, output or extra
metadata travels in W or in the envelope.

Use a trusted, stable local parent directory on a filesystem that supports
hard links and reports link counts. Keep paths and contents stable during
each operation. Concurrent replacements are outside this contract.
Check the profile before export. Use Core validation, staged readback and
no-overwrite publication to a new file. After publication and staging
cleanup, the destination must be its only name. On receipt reject symbolic
links, non-regular files and files with a link count other than one.
Validate the exact envelope, Core, profile and digest, then return W.
Every successful round trip must reproduce W with typed tree equality.
Other readers may preserve the opaque extension. Decision Memory sees
zero records and cannot infer a dependency answer. Select this reader
explicitly. The directory carriers are outside this mapping.

## API and limits

- `loads(bytes)` performs lexical checks. Use `validate(history)` and
  `validate_batch(history, queries)` for the structural and semantic rules.
- `export(history, path)` publishes the file. `receive(path)` returns the
  recovered history. Use `pathlib.Path` values.
- `decide(history, query)` is `answer(prepare(history, query))`.
  Only the trusted side may call `prepare` on W. The packet reader can
  check internal consistency but cannot detect omitted support by itself.
- Input and carrier errors raise `ValueError`. No method grants access.
  Keep plaintext W restricted to authorized holders. Resolve local
  permissions in the host application on every read.

A digest detects accidental changes. An editor can replace W and recompute
the digest. Pin an identity independently when provenance matters.
Tests cover selected histories, refusals and process boundaries. They do
not prove general correctness, host isolation or authenticity. Existing
Lean results on Decision Memory do not establish this profile's semantics.
