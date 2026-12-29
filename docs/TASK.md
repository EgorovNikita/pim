# What can the next owner safely prepare?

Task Memory 1.0.0 is a local, opt-in Core extension. Try the
[demo](../README.md#resume-a-task) or inspect the linked example in
[the tests](../tests/test_task.py). The compact and linked formats answer
one question about a task at two cutoffs. No reader grants permission to
commit a change.

## History and identity

Use one ordered history per exact (space, project, task). Write exactly
`profile`, `scope` (an object with those three keys) and `records` (an array
of 0 to 4096 entries). Scope values, identifiers, sources, owners and values
are nonempty ASCII names matching `[A-Za-z0-9._-]{1,96}`. Use integer ticks
and revisions from 0 to 9007199254740991 inclusive, without coercion.
All fields listed are mandatory. Unknown keys and profile versions fail.
See [Core](SPEC.md) for UTF-8, numeric and duplicate key rules.

* **taskstate/1.0.0** carries complete replacement cards. Each has rev,
  goal, owner, stage, source, since and seen. A source on an executed
  card attests the effect. Each revision has one content. Identical replay
  is harmless. Stages are proposed, approved, executed and cancelled.
  The named owner of a proposal has no authority from that proposal.
  The holder is responsible for a truthful snapshot and durable effect journal.
* **task.memory/1.0.0** represents evidence explicitly. Every record has
  id, kind, rev, goal, source, since and seen. IDs, sources and revisions
  are each unique in the task. Revisions may have gaps. All links point
  to a lower revision in the same goal, with both timestamps no later than
  the referring record. File order is immaterial to selection.

| Kind | Extra fields | Meaning |
| --- | --- | --- |
| goal | value | id equals goal |
| fact | about, value | about points to the goal |
| observation | about, value | observes a fact, decision or replacement |
| proposal | owner, intent, basis, value | identifies a goal and a fact or observation |
| decision | owner, accepts | accepts the current proposal |
| replacement | owner, accepts, supersedes | accepts a newer proposal and replaces the current accepted revision |
| execution | owner, decision, proof | names the current accepted revision and an observation of that revision with value observed |
| cancellation | owner, withdraws | closes the current proposal or accepted revision |

Validate all links before answering. Consider transitions per goal in revision
order. A proposal after acceptance leaves the accepted owner in place until
replacement. Competing branches, dangling references and reopening a closed
goal are invalid. Execution and cancellation retain the named owner's
identity. A different goal may supersede the task focus. A new accepted
revision alone does not certify execution. Evidence includes all transitive
links from the chosen state, including superseded decisions. Before a final
execution receipt, any visible observation with value observed about a
decision or replacement for that goal is also required. This includes
an earlier owner’s decision after a handover. The observation triggers
reconcile unless the current journal confirms completion. An observation
of a fact alone cannot attest an effect.

## Storage and requests

`pim.task.export(history, path)` publishes a fresh Core 0.1 JSON file using
the same storage assumptions as [compatibility](COMPAT.md#native-transfer).
It returns the SHA-256 of canonical UTF-8 `core.dumps(history)` without LF.
Keep this pin independently. Use `receive(path, pin)` in a new process.
The closed envelope has the Core header, empty records and one extension
`task.history.v1` with history and sha256. No local policy, requests or
journal travel with it. Core readers may preserve the extension verbatim.
Only the task reader interprets it.

For a validated history the encoder stores the entire typed tree at one
fixed key, with no field projection. JSON decoding restores every member
and array position because all allowed scalar types round-trip distinctly.
The decoder selects that same key and checks the independent identity.
Thus a successful unchanged export followed by import recovers the input
up to object member order. The digest alone cannot authenticate an editor.
Keep the carrier in trusted storage, separate from the answer reader.

```python
from pim import task
from pim.task_demo import example

h = example()
q = dict(scope=h["scope"], as_of=2, known_at=3)
p = dict(actor="ada", read=True, act=True, hidden=[], now=6, until=7)
session = task.Session(4096)
view = session.request(h, q, p, {})
detail = session.request(h, q, p, {}, detail=view["rev"])
assert session.requests == 2
assert detail["records"][0]["source"] == "approval"
```

The host supplies a trusted actor, current read and act flags, hidden source
list, current tick, exclusive action expiry and a fresh task-scoped journal
mapping goal to pending or done. Never accept these from an untrusted
requester. Reauthorize even historical queries and detail reads.
`prepare` selects the greatest state revision with since ≤ as_of and
seen ≤ known_at. A scope mismatch, stale detail revision, missing read
permission or hidden required support yields an empty denial. There is
no history search, arbitrary link traversal, prior response cache or
fallback. No authorized state gives unknown and wait. `answer` sees only
the gate packet. Pending takes priority and returns reconcile. Done,
execution and cancellation stop. A proposal waits. Only approval with
matching owner and current unexpired action permission yields prepare.
Recheck at the actual operation. A historical answer cannot establish
the present state. The host must protect packets from alteration or replay.
`audit` checks the whole answer against the trusted history and request.

A session charges canonical UTF-8 plus LF for the request (profile,
query, optional revision and instruction ID) and returned packet, as one
atomic exchange. Every attempted call increments requests. A rejected
exchange returns a missing marker and charges only that marker when it
fits. If even that fails the caller records the local error without
transmission. Reader code, policy evaluation, host storage and local
answer rendering are outside this meter. No tokenizer or model is used.
The compact answer suffices only for this decision and citations.
Use a new authorized detail read for record bodies.

## Checks and boundaries

Run `python -B -m unittest tests.test_task tests.test_task_bridge` for focused
checks and `python verify.py` for [full verification](VERIFICATION.md).
The separate chain adapter `pim.task_bridge.intake` bounds each byte string
to 16 MiB and restricts [compatibility](COMPAT.md) to depbridge/1.0.0.
Call compat.export, compat.receive and task_bridge.read with local requests.
The previous validator already enforces single waivers, integer bounds and
the below-minimum condition. No older behavior is relaxed.

The examples and negative tests exercise selected histories. Prior Lean
proofs cover their original profiles only. There is no proof of general
task safety, concurrent-write protection, process sandbox or application
performance here.
