# What can the next owner safely prepare?

Task Memory is a local, opt-in Core extension. Try the
[demo](../README.md#resume-a-task) or inspect the linked example in
[the tests](../tests/test_task.py). The compact and linked formats answer
one question about a task at two cutoffs. No reader grants permission to
commit a change.

## History and identity

Use one ordered history per exact (space, project, task). Write exactly
`profile`, `scope` (an object with those three keys) and `records` (an array
of 0 to 4096 entries). Scope values, identifiers, sources, owners and values
are nonempty ASCII names matching `[A-Za-z0-9._-]{1,96}` except for the
unassigned proposal below. Use integer ticks and revisions from 0 to
9007199254740991 inclusive, without coercion. Revision 0 is reserved
in taskstate/1.1.0.
All fields listed are mandatory. Unknown keys and profile versions fail.
See [Core](SPEC.md) for UTF-8, numeric and duplicate key rules.

* **taskstate/1.0.0** carries complete replacement cards. Each has rev,
  goal, owner, stage, source, since and seen. A source on an executed
  card attests the effect. Each revision has one content. Identical replay
  is harmless. Stages are proposed, approved, executed and cancelled.
  The named owner of a proposal has no authority from that proposal.
  The holder is responsible for a truthful snapshot and durable effect journal.
* **taskstate/1.1.0** (`task.CARDS_11`) uses the same fields with positive
  revisions and allows `owner: null` only for `proposed`. The owner key
  remains mandatory. An unassigned proposal has no actor and cannot
  authorize preparation. Named proposals remain valid. Choose this profile
  explicitly before export. Older readers reject the unknown version.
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

See [Portability](PORTABILITY.md) for the explicit conversion between the two
card profiles on their shared domain.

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
permission or hidden required support yields an empty denial. This includes
an exact match of a hidden key to any string value on the selected row or
a required support row. For example, a former source key can be reused
as an owner. Earlier ordinary and detail reads checked only source fields,
which could expose the withheld key. The gate now denies the whole packet
even for an incidental match. Use separate namespaces and keep secrets
out of names. The gate does no substring or semantic matching. There is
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

## Return in a new process

Run `python -B -m pim.continuation_demo` after [setup](../README.md#run-the-demo).
The [producer](../pim/continuation_demo.py) first publishes revisions 1 and
3. Revision 3 was announced at tick 3 for tick 7. A cancellation effective
at tick 2 arrives at 5. The producer publishes the complete updated history
to a fresh file and passes the location and pin to a new Python process.
The child supplies its own policy and journal. Inspect `answer.sources`
as well as `answer.next` in the four output lines.

| Tick | Actor | Revision | Source | Next |
|---|---|---|---|---|
| 4 | ada | 1 | permit.blue | prepare |
| 5 | bob | 2 | withdraw.blue | stop |
| 7 | bob | 3 | permit.green | prepare |
| 8 | bob | 3 | permit.green | reconcile |

Try `--actor ada` to keep the original actor. The new approval at 7
belongs to Bob. Try `--deny` to revoke reading in the child.

For your own data, keep the current path and independent pin with a
trusted holder. A minimal receiving function is

```python
from pathlib import Path
from pim import continuation

def resume(path, pin, scope, policy, journal):
    tick = policy["now"]
    query = dict(scope=scope, as_of=tick, known_at=tick)
    try:
        view = continuation.read(Path(path), pin, query, policy, journal)
    except ValueError:
        return "invalid", []  # stop and check the carrier, pin and request
    return view["next"], view["sources"]
```

`continuation.read` reopens any of these profiles through `task.receive`
on every call, including `detail=rev`. It applies `task.prepare` with
fresh local inputs and returns the ordinary answer or authorized
`{"records": [...]}`. Check for a denial before using detail records.
Read permission controls disclosure. Action permission requires both
`act` and `now < until`. The two independent cutoffs can refer to the past
but neither may exceed `now`. Invalid inputs and unavailable files
raise `ValueError`. A historical answer describes that cut only.

For a bounded exchange create a local `meter = task.Session(1024)` once
and pass `session=meter` on every call, including details. A `missing`
marker cannot justify preparation. Carrier and cutoff checks occur before
the session receives a request. Without a session the read is local and
unmetered. The carrier contains no session, subscriptions or permissions.
The host must preserve any outstanding budget, supply a current pin
and a complete journal across restarts, and keep inputs stable during
each read. An older valid file together with its old pin cannot identify
a newer publication.

### Give a reader the facts

For `taskstate/1.1.0`, call `continuation.facts` in the trusted host. Each
call reopens the file, checks the external pin and applies the same current
request checks as `read`. The result contains only existing cards with
their sources. Keep the path, pin, hidden keys, journal and deterministic
answer local. This call is unmetered. Budget any downstream message
separately.

* Stop on `ValueError` (including an unsupported profile) or `None`
  (denied). Never retry with an earlier revision.
* `[]` means an authorized cut with no known effective card.
* Otherwise the list contains the greatest eligible revision. With
  `full=True` it contains all eligible, disclosed cards in ascending
  revision order, including identical replays. A hidden source key
  matching any string value on the winning card denies both modes.
  The same exact match on an older card excludes that card. Names
  are opaque. The host must prevent secrets embedded inside longer names.

Try this with the deployment example. At tick 4 Bob's card is known but
has yet to take effect. At tick 7 the reader sees the new owner even
when the journal still needs reconciliation.

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from pim import continuation, task
from pim.continuation_demo import example

h = dict(example(), profile=task.CARDS_11)
q = dict(scope=h["scope"], as_of=4, known_at=4)
p = dict(actor="bob", read=True, act=True, hidden=[], now=7, until=9)
with TemporaryDirectory() as work:
    path = Path(work) / "history.json"
    pin = task.export(h, path)
    assert continuation.facts(path, pin, q, p, {})[0]["owner"] == "ada"
    q.update(as_of=7, known_at=7)
    journal = {"green": "pending"}
    cards = continuation.facts(path, pin, q, p, journal)
    assert cards == [h["records"][1]]
    assert continuation.read(path, pin, q, p, journal)["next"] == "reconcile"
    p.update(hidden=["permit.green"])
    assert continuation.facts(path, pin, q, p, journal, full=True) is None
```

Run `python -B -m unittest tests.test_facts` for a fresh-process read,
revocation and checks against a reordered or edited publication. The
pin covers the original record order, even when two reads would return
identical cards. These tests do not extend any prior formal proof.

For a separate check of a passing test and independent review against
a clean Git version, see [development evidence](BASIS.md). This optional
reader uses the same winning card and preserves the task answer.

### Publication checks

Use a private, stable local directory with hard links and accurate link
counts. The JSON writer validates a staged readback before publishing
with a single no-overwrite hard link. Two writers may compete for a new
filename. During staging the final name is absent. While both names
exist `task.receive` refuses the file. After cleanup the winner has one
name. There is no fallback copy into the destination.

An occupied name or invalid stage can raise `ValueError`. A losing link
or a filesystem failure can raise `OSError`. If completion is uncertain,
compare the destination with the independently retained
`task.identity(history)` via `task.receive` before deciding how to
recover. Never overwrite or remove a competing result. This protocol
does not cover hostile path replacement, crash durability or effect
deduplication at a separate service.

Run `python -B -m unittest -v tests.test_continuation tests.test_task_publication`.
The tests compare canonical typed histories in fresh processes, change
cutoffs and permissions, remove linked evidence and reseal altered
sources. The publication tests synchronize two writers at the real
filesystem link, inspect intermediate states and inject failures before
and after publication.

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
