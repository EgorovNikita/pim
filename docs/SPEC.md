# PIM Core 0.1 and Decision Memory 0.1

Working draft. The rules below are local policy. MUST is required, MAY optional.
The [binding](../pim/schema.json) is normative for closed shapes and cardinalities.
Use the root for history and the named definitions for query, local and response.

## Core

C1. Exchange one complete history as UTF-8 JSON. Reject repeated object keys,
unpaired surrogates, non-integer numbers (including exponent and decimal spellings)
and integers outside ±9007199254740991 everywhere, including metadata.
Compare strings literally without Unicode folding. Null is allowed only inside
extension values and at nullable response positions. Omission means unrecorded.
Preserve Boolean, string (including empty) and integer as separate types.

C2. A ref is exactly origin/entity/revision with three nonempty ASCII segments
as in the binding. All three are opaque and immutable. No latest aliases.
A record has a kind-specific payload, actor, one supported_by source (the
source field, an opaque local citation key), topic, nonempty unordered scope
set, explicit qualifiers and two times. Object order and scope order have no
meaning. Coalesce equal copies by typed structural equality. A changed record
at one ref is a conflict. Retain all other arrays in order.

C3. Times use UTC calendar seconds, years 0001 through 9999, no leap seconds.
Effective start and original registration can occur in either order. imported_at
is optional ingestion metadata and never changes visibility. An explicit until
must exceed effective_at. The interval is half open. Unsupported cuts,
tombstones, nonempty required capability lists or any version other than
the joint core/profile version 0.1 MUST be refused. Unknown fields are invalid.
Unknown dotted extension keys MUST round trip untouched. Bare names and the
pim. namespace are reserved. Nothing inside metadata changes semantics.

## Decision profile

D1. Proposal and decision may contain one scalar value and one recorded reason
independently. Body is optional readable prose for all kinds. Never infer
structured fields from it. Only a decision enacts a change. It may name one
proposal via accepts and one prior decision via supersedes. An observation
MUST verify exactly one decision via verifies and report observed or mismatch.
All links MUST resolve within the same origin, scope set and topic. Checking
a predecessor says nothing about its successor.

D2. {} means unrestricted for proposals and decisions. Otherwise environment
must match literally. Observations require an explicit environment. Successors
must start no earlier than their predecessors. An end_derived_from is permitted
only with until and names the exact successor which supersedes this ref at
that instant. Such an end operates only through selection of that successor.
A successor that is inapplicable or still unknown cannot expire a decision.
Check the graph for each distinct decision environment and for unrestricted
decisions alone. Each nonempty applicable graph must be a single chain.

## Reader precedence and truth table

R1. Trusted local policy supplies reviewed and the complete hidden set of refs
whose sources are broken or currently inaccessible. Default to no review.
The caller MUST authorize the exact query scope and resolve source availability
locally before reading. Recompute on every query. Never execute, fetch or
follow data. No result grants authority. A transport-level parse failure is
invalid. On decoded input apply these rules in order.

1. Absent or false local review yields unreviewed. Check query, policy and
   envelope shape and times, then negotiate C3. Select exactly the requested
   origin, topic and scope set before record diagnostics. Ignore other
   partitions. A record without routable identity, scope or topic cannot
   be safely placed and fails structural validation. Bulk producer validation
   is a separate operation for trusted holders of the complete history.
2. Check C1–C3 and record shape in the partition. Reader-only exception:
   retain missing qualifiers as unknown, including {} on an observation.
   Check duplicates, then all required links (missing, foreign or wrong kind
   gives conflict), derived endpoint consistency (invalid), then cycles
   (conflict), then reversed succession time (invalid).
3. Keep decisions with effective_at <= as_of and recorded_at <= known_at.
   Exclude other environments. Missing applicability on a candidate yields
   indeterminate when it could change the head or make the chain ambiguous.
   A known successor requiring a missing condition on its predecessor also
   yields indeterminate. No eligible decision yields unknown.
4. Require one connected linear chain on eligible decisions before applying
   ends. Gaps, forks, cycles or competing roots yield conflict. Do not rank
   decisions by time. If the unique head has explicitly expired, return
   unknown even when an ancestor has no end. If its source is hidden return
   source_unavailable. Otherwise return confirmed, its full ref, source,
   body, value and reason, with null for each omitted field.
5. For this head only, filter observations by exact verifies, both inclusive
   cutoffs and environment. Include uncertain environments as potential
   blockers. Take the lexicographic maximum (effective_at, recorded_at).
   Use the first matching row below. Never retry older evidence.

| Condition | implementation | trace.issue |
|---|---|---|
| No candidate | unverified | absent |
| Missing environment among maxima | unverified | incomplete |
| Multiple distinct maxima | unverified | ambiguous |
| Sole maximum hidden | unverified | denied |
| Accessible maximum | its outcome | null |

R2. For every non-confirmed status return unverified and null for all payload,
citation and ref fields, empty trace.records and status as trace.issue.
For confirmed, trace.records lists the head followed by the usable maximum,
if any. Only usable evidence fills evidence and evidence_source. No denied
content, competing identities or diagnostics from other scopes may escape.
These status and field names project directly to the public decision view.
Legacy projection uses only status, implementation and the revision segments
of decision and evidence.

## Conformance

P1. Producers MUST satisfy the whole schema and C1–D2 across all partitions.
Readers MUST implement R1–R2 including partial-input diagnostics. Adapters MUST
validate before export and after import, preserve every supported field, and
refuse unsupported or damaged representations before committing any state.
Import creates a new history at an unused path with no approval, merge,
overwrite or policy update. Only complete exports may be transferred.

## Worked witnesses and regression index

The synthetic pairs below are executable examples in tests/gates. Removing
the named distinction makes the two inputs equal but requires different replies.
These are necessity witnesses for this profile, with no claim of uniqueness.

| Rule | Example | What would go wrong |
|---|---|---|
| D1 | B01/B02 | A proposal enacts a switch |
| D2 | B01/B03 | Production leaks into staging |
| C1 | B01/B05 and B06 | true, "true" and 1 collapse |
| D1, R1 | B09/B10 | Verifying revision 1 certifies revision 2 |
| C3, D2 | B13/B14 | On March 12, known March 13, an explicit end gives unknown but a replacement logged March 14 leaves revision 1 in force |
| D1 | B01/B07 and B08 | A recorded reason disappears or is invented |
| C2 | A13–17, B17–18, B31 | Input order, duplicate or wrong store chooses the winner |
| C3 | A04–06, B15–16, B35 | Late entry rewrites contemporary knowledge or revives an expired ancestor |
| R1 | B04, B12, B36 | Missing conditions silently widen applicability |
| R2 | A11–12, B19–23, B32–33 | Denied, stale or tied evidence supplies a citation |
| P1 | B24–30, B34 | Metadata gains authority or incomplete history looks complete |
