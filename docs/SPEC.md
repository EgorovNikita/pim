# PIM Core 0.1 and Decision Memory 0.1

Normative working draft. MUST indicates a requirement and MAY an option.
Start here for the five layers. C1–C3 define L1, D1–D2 and R1.5/R2
define L2, R1.1–4 define L3, and P1 governs L4–L5. The
[route tables](EXCHANGE.md) complete P1. The
[evidence map](VERIFICATION.md) distinguishes arguments, models and tests.
A carrier may preserve a profile without interpreting it. Other profiles
must supply their own vocabulary, query, local policy and answer function.
No other profile is negotiated in 0.1.
The [binding](../pim/schema.json) is normative for closed shapes and cardinalities.
Use the root for history and the named definitions for query, local and response.

## L1 · Core and identity

A history $H=(m,[x_1,\ldots,x_n])$ is a finite sequence with an envelope.
The envelope requires version "0.1", selection "history", empty requires
and tombstones arrays, and the records list. It may add imported_at and
extensions. The schema describes successful shapes. C1 adds lexical
constraints, C3 calendar checks and D1–D2 relational constraints. R1
also defines results on incomplete or unsupported inputs.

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
is optional ingestion metadata and never changes visibility. Any until
must exceed effective_at. The interval is half open. Unsupported cuts,
tombstones, nonempty required capability lists or any version other than
the joint core/profile version 0.1 MUST be refused. Unknown fields are invalid.
Unknown dotted extension keys MUST round trip untouched. Bare names and the
pim. namespace are reserved. Nothing inside metadata changes semantics.

For a record $x$ with ref $i=(o,n,v)$ define its routing key
$\pi(x)=(o,\operatorname{set}(scope),topic)$. Each partition induces a
partial map $G_H$ from full refs to records with pinned labeled edges.
Scalar values belong to the disjoint union Bool + Int + String subject to C1.

**C2 folding.** Let $=_W$ denote typed tree equality ignoring object member order, retaining every array position, field presence and scalar tag. For logical records $=_R$ additionally normalize only the record's access scope to a set. A duplicate reference merges by the following rule.

$$
\operatorname{insert}(G,x)=
\begin{cases}
G[i\mapsto x] & i\notin\operatorname{dom}G\\
G & G(i)=_R x\\
\mathsf{conflict} & \text{otherwise.}
\end{cases}
$$

Conflict is absorbing within this fold. Keywise equality is an equivalence relation, so any ordering of well-shaped records yields the same map up to $=_R$ or the same conflict. This proves permutation invariance and duplicate idempotence for logical folding. Neither assertion permits dropping copies or reordering lists when claiming $=_W$.

**C2 isolation.** Producer validation checks all partitions and global reference uniqueness up to equal duplicates. A reader selects the partition for a locally authorized query before record diagnostics. For histories with identical admitted envelopes and routable records, if their selected partitions agree up to $=_R$ and multiplicity of identical copies, their full answers agree under the same query and policy. This assumes successful lexical parsing and valid routing fields throughout. A broken route cannot be assigned safely. Bulk producer failure remains possible even when a particular partition is readable.

The fold assumes successful shape and routing checks and compares all fields,
including extensions. In the isolation claim equal copies may vary in number
while each distinct record remains present. Only the selected map feeds R1.3–5,
and neither multiplicity nor scope ordering appears in the response.

## L2 · Decision profile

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

An asserted value can coexist with a mismatch or with no usable verification.
Each field is independently present or absent subject to the binding.
An observation has no until. A proposal's optional until does not expire
a decision linked by accepts. Only supersedes contributes predecessor edges.

## L3 · Reader precedence and temporal selection

R1. Trusted local policy supplies reviewed and the complete hidden set of refs
whose sources are broken or currently inaccessible. Default to no review.
The caller MUST authorize the exact query scope and resolve source availability
locally before reading. Recompute on every query. Never execute, fetch or
follow data. No result grants authority. A transport-level parse failure is
invalid. On decoded input apply these rules in order.

1. Unless local review is exactly Boolean true, return unreviewed. Check policy, query and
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
   If any such decision lacks qualifiers, return indeterminate before
   testing connectivity. This includes a predecessor required by a known
   successor. Exclude known nonmatching environments. No eligible decision
   yields unknown.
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

### R1 derivation and partial input

R1.1 checks the decoded policy, query (including both dates) and envelope,
in that order. A missing required envelope key, wrong primitive or container
type, extra key or malformed imported_at is invalid. With those checks
passed, a C3 capability mismatch is unsupported. Routing needs a valid full
ref, scope and nonempty topic everywhere. Within R1.2 check the entire
partition at each stage. A wrong record shape, calendar or nonpositive
interval is invalid before the duplicate fold (conflict). Only the stated
partial exceptions bypass shape requirements. A proposal without qualifiers
cannot select a decision. A missing observation condition participates in
R1.5. Broken graph links take precedence over uncertainty even outside the cut.

Write $P(x)$ for the immediate predecessor named by supersedes. Acyclicity
applies to this relation alone. Derived edges may legitimately point back.
Let $u(x)$ denote until, $p$ the trusted policy and $A(H,q,p)$ the complete
R1–R2 answer. Omission, null, false, zero and empty text remain distinct in
the history. R2 maps absent payload fields to null.

**L3.1 · Visibility.** For $q=(\pi,g,t,k)$, where $t$ is effective time and $k$ is knowledge cutoff,

$$
V_q(H)=\{x\in G_H\mid \pi(x)=\pi,\ effective(x)\le t,\ recorded(x)\le k\}.
$$

Read $x\in G_H$ as ranging over records. The cutoffs are independent. Ingestion time plays no role. An item can be registered before or after taking effect. Apply both cutoffs to decisions and observations.

Compare times as integer UTC seconds. Fixed-width valid UTC dates have
the same lexical order. After R1.3 let $D$ be the matching visible
decisions. For the producer use each D2 environment projection without cuts.

For a set $D$ of eligible decisions, let $I_D$ contain their references and $J_D$ their stated predecessor references. A nonempty acyclic graph with at most one predecessor per node forms the required single chain precisely when

$$
J_D\subseteq I_D\quad\land\quad |I_D\setminus J_D|=1.
$$

Proof. A missing predecessor violates closure. In a finite acyclic graph every node lies on a path from some head along predecessor edges. With one head and at most one predecessor, all these nodes lie on the same path. A single chain conversely has exactly one such head. Check the full producer graph separately for every named decision environment and the unrestricted-only projection. A selected time cut can still expose a gap.

**R1.3 precedence witness.** On producer-valid histories qualifiers are
mandatory. Given an otherwise valid visible chain, including an uncertain
decision either changes the head or breaks linearity. A new non-head in a
single chain would have to be a predecessor already required on its path.
Outside the partition or either cut a missing condition alone has no effect.
The earlier wording “could change the head” does not settle mixed faults.
With two visible unrestricted roots and a third independent visible root
lacking qualifiers, both completing it as matching and excluding it yield
conflict. A rule requiring different outcomes across completions would give
conflict already on the partial input. Version 0.1 preserves its conservative
staging. Indeterminate precedes that chain check. A broken pinned link still
gives conflict earlier at R1.2. No completion search is part of replay.

**R1.5 evidence set.** From visible observations targeting the head, keep
matching or uncertain environments. Let $B$ be the distinct records in this
set with no strictly greater time pair. The table applies to $B$ in row
order. Denial changes no rank, so it cannot promote a lower pair. This
requires access to the existence, target, rank and applicability of a hidden
observation. Omitted records carry no such guarantee.

**L3.4 · Two-decision lemma.** Assume D1 already visible, D2 its only successor, matching partition and environment, reviewed access, accessible sources, no D2 end and $e=u(D1)=effective(D2)$. Let $r=recorded(D2)$ and $d$ mean derived expiry. Then

$$
\begin{aligned}
D2 &\iff e\le t\land r\le k\\
D1 &\iff t<e\lor(d\land k<r)\\
unknown &\iff e\le t\land k<r\land\neg d.
\end{aligned}
$$

Here D1 and D2 denote records, distinct from the profile rule labels. The predicates partition the input domain. Explicit and derived histories disagree exactly on $e\le t\land k<r$. For $t<e$ only D1 holds. Otherwise $r\le k$ selects only D2. In the remaining region $d$ selects D1 and its negation selects unknown. This gives totality and uniqueness.

**L3.5 · Extension stability.** For a sequence of admitted additions of fresh records with $recorded(x)>k$, keeping the envelope, local policy, routing, old records and all required validation outcomes fixed, $A(H,q,p)$ is invariant. Each step adds no element to $V_q$, so induction yields the result for every finite such sequence. This reasoning excludes changed old records, unresolvable links, invalid whole graphs, policy changes and deletions. It is a property of successive snapshots. It does not introduce a synchronization API.

The stability assumptions matter. Adding a late row with a dangling
supersedes edge changes a confirmed answer to conflict before visibility.

## P1 · Conformance

P1. Producers MUST satisfy the whole schema and C1–D2 across all partitions.
Readers MUST implement R1–R2 including partial-input diagnostics. Adapters MUST
validate before export and after import, preserve every supported field, and
refuse unsupported or damaged representations before committing any state.
Import creates a new history at an unused path with no approval, merge,
overwrite or policy update. Only complete exports may be transferred.

For bulk validation process the C1 tree and envelope, then route records
in input order, rejecting any repeated ref assigned to another partition
as conflict. Check partitions by first occurrence, applying R1.2 without
partial exceptions, then D2 connectivity. On export validate first, then
reject an occupied destination as invalid, then check route restrictions.
On import check the carrier before the destination. Unsupported modes and
subsets give unsupported, Core identity and link conflicts give conflict, and
malformed inventories, inconsistent mappings and failed readback give
invalid. The receive operation treats an unreadable carrier as invalid,
including an OS error while reading the source or staged artifact. OS
errors outside receive (for example during publication or direct CLI
input reads) are operational failures. See the ordered
[carrier checks](EXCHANGE.md).

## L4 · Representations

**L4.1 · Lossless contract.** For each codec $c$, define an admitted input domain $\mathcal D_c$, carrier space $W_c$, encoder $E_c$ and decoder $D_c$. Any valid choice of incidental timestamp or ordering must satisfy

$$
\forall H\in\mathcal D_c,\quad D_c(E_c(H))=_W H.
$$

Require encoding success on the declared domain under stated resource and platform assumptions. An always-rejecting codec fails. A separate safety law states that every successful reconstruction satisfies the producer invariants. Test domain coverage separately from equality after success. No requirement equates compressed bytes, object member order or generated carrier timestamps.

**L4.2 · Optional content.** For generated presentation $g$ and optional original body $b$, encode $(present(b), b\text{ if present else }g)$. Decode by the bit. Erasing it equates absence with a supplied body equal to $g$. Identical display text does not imply identical history. The same discipline applies to optional reasons, Boolean versus integer values and explicit versus derived ends.

**L4.3 · Restricted projections.** For any fixed supported query and local policy family $F$, define $H\sim_F H'$ iff all complete answers agree for all $(q,p)\in F$. A projection $C$ supports a well-defined answer function on its image exactly when

$$
C(H)=C(H')\ \Longrightarrow\ H\sim_F H'.
$$

Necessity follows because one input cannot determine two different answers. For sufficiency, take the common answer of the preimages of a projected value. The implication makes this choice well-defined. The theorem does not supply an efficient decoder. It assumes no outside channel. This weaker promise cannot replace $=_W$ on a declared lossless route. B13/B14 witness a violation if end provenance disappears.

For a finite measurement, freeze a nonempty ordered family of supported
query and local policy pairs before evaluating a nonempty sample. Use
one deterministic code per history across the family. For each history
form the vector of full R1–R2 replies, including all nulls, original
citations, payloads, trace issue and ordered trace records. Compare
codes by exact bytes and replies by typed tree equality. Require the
implication above for every pair of rows, including nonadjacent pairs.
For a violation give both histories, their common bytes, the differing
question with local policy and both replies. For a history target use
the original C2 tree as the sole answer and identify a differing field.

R1.3 can hide a predecessor whose successor remains visible. R1.4 then
reports conflict. Erasing only that registration can therefore preserve
every reply at one knowledge cut and lose a distinction at another.
R1.5 makes ties and inaccessible maxima observable even if all outcomes
agree. R2 constrains all remaining fields. Policy always comes from the
receiver. Projections in this [experiment](VERIFICATION.md#finite-projections)
have no standing as P1 carriers or inputs to replay.

For a sample of $n$ equally weighted rows let $n_{cy}$ count code $c$
paired with vector $y$. A decoder seeing only $c$ can recover at most
$\sum_c \max_y n_{cy}$ vectors. For each code, returning a most frequent
vector attains that count given the distribution. A randomized choice
independent of the hidden row conditional on the code gives a convex
combination of counts bounded by the same maximum. Divide by $n$ for
the success probability. Repeating rows can change these weights while
leaving the implication unchanged. This ceiling concerns whole vectors
on the sample. Actual decoder accuracy requires a separate run.

## L5 · Exchange and composition

**L5.1 · Admitted routes.** Native JSON covers producer-valid histories. The OMP directory and Portable Memory routes additionally require nonempty, single-origin histories without duplicate references, their pinned inventories and lossless mappings. Use the complete field mappings in `docs/EXCHANGE.md`. The 0.1 time domain includes years 0001–9999. Assume sufficient resources, representable nesting depth, collision-free mapped identifiers and the pinned SDK.

**L5.2 · Publication.** Model a destination as $s=(x,p)$, where $x$ is absent or contains an accepted history and $p$ is the receiver's current policy. Let $ok$ denote complete admission, including strict inventory, decoding, validation, supported domain and required readback. The transition for an incoming history $h$ under a stable local directory, single writer and supported atomic publication primitive is

$$
T((x,p),h,ok)=
\begin{cases}
((h,p),success) & x=\bot\land ok\\
((x,p),refusal) & \text{otherwise.}
\end{cases}
$$

A refusal leaves the destination and policy unchanged. Retry after a failed attempt may succeed. A subsequent attempt at an occupied destination must refuse and preserve the original bytes. Repeating an accepted import is idempotent on stored state, although the operation status changes. If a failure happens after publication and the outcome is uncertain, inspect the destination before retrying. This model assumes no concurrent writer, crash, path substitution or forged issuer. It makes no claim of authentication or crash durability.

**L5.3 · Composition theorem.** Along any finite sequence of successful routes, assume every input belongs to the next admitted domain and each transfer preserves $=_W$. Then the terminal history equals the initial one under $=_W$, by induction and transitivity. For a fixed admissible query and policy, deterministic replay yields the same full answer. If access changes, re-evaluate under the receiving policy. A more restrictive policy may correctly change the answer. Transmitting an earlier authorization is never a substitute.

Thus for every admitted $H$, authorized $q$ and fixed policy $p$, the
obligation is a successful round trip and
$Read(D_c(E_c(H)),q,p)=_W A(H,q,p)$, where $A$ is R1–R2.
Byte identity is required for an occupied destination across refusal.
It is stronger than tree equality and unnecessary across separate exports.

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
