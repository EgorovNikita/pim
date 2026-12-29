# Can the next owner reuse a passing check?

Run `python -B -m pim.basis_demo` after [setup](../README.md#run-the-demo).
The [example](../pim/basis_demo.py) uses synthetic commit and tree IDs,
issuers and pins. It publishes and reopens a real Task Memory file.
Its five reads all recover the approved goal `wrap` from `decision.1`.

| Checkout | Test | Review | answer.next | step |
|---|---|---|---|---|
| Original | Original | Original | prepare | stage |
| Changed | Original | Original | prepare | test |
| Changed | Changed | Original | prepare | review |
| Changed | Changed | Changed | prepare | stage |
| Changed with local edits | Changed | Changed | prepare | stop |

## Receiving a task

Use [Task Memory](TASK.md) with `taskstate/1.1.0`. Keep detached assertions
and the entire history private to the trusted holder. Keep the current
pins on a separate trusted channel. Do not copy policy or issuer authority
from an assertion. The holder calls the local unmetered reader on every
return, including after a restart.

```python
from pim import basis

def resume(path, pin, scope, cut, state, trust, evidence):
    try:
        result = basis.reopen(path, pin, scope, cut, state, trust, evidence)
    except ValueError:
        return "stop", "Invalid input"
    return result["step"], result["reason"]
```

All inputs below must stay stable for the duration of a call.

* `path` is a Path to a fresh `task.export` publication. `pin` is its
  returned history identity. `scope` specifies space, project and task.
* `cut` combines `as_of` and `known_at` with the current `actor`, Boolean
  `read` and `act`, list of `hidden` names, `now`, exclusive action expiry
  `until` and complete task `journal` mapping goal to pending or done.
  Neither cutoff may exceed now.
* `state` contains `project`, `head`, `tree` and Boolean `clean`. Bind the
  project to one repository independently. Observe its actual commit,
  root tree, index, working files and relevant untracked or external
  inputs. Stop if uncertain. The host must inspect the change and establish
  its relationship to the task. IDs alone cannot prove the intended fix.
* `trust` maps `test` and `review` to distinct current issuer names.
  The host defines one required test and one independent review for
  this task. It authenticates each issuer and result, checks what ran
  on the stated clean checkout, ensures reviewer independence including
  aliases, and supplies only current pins from that authority. Revoke
  obsolete pins when the procedure, outcome or authorization changes.
* `evidence` is a list of zero to two `(bytes, pin)` tuples, one per
  available kind in either order. The holder compares each pin to
  the SHA-256 of those exact bytes. Deriving a replacement pin from
  received data would allow an editor to change both.

## Issuing task.basis/1.0.0

Produce one separate immutable assertion per check with
`raw = basis.encode(record)`. Retain `sha256(raw).hexdigest()` independently
at issuance. In contrast with the [history pin](TASK.md#storage-and-requests),
this digest covers a final LF. Bytes are ASCII JSON with sorted object
keys, compact separators, unique keys and exactly one LF. All keys in
this example are mandatory and exhaustive.

```python
record = dict(profile="task.basis/1.0.0", history=pin, scope=scope,
              card=winning_card, head=state["head"], tree=state["tree"],
              kind="test", issuer="ci", passed=True, at=4, until=7)
```

Use the entire selected card including source and both timestamps.
`history` binds even record order and identical replays. A new history
pin requires a fresh binding. Names and ticks follow [Task Memory](TASK.md).
Use opaque names without secrets, prose or access tokens. Head and tree
are nonzero 40-digit lowercase hex values and both pins are nonzero
64-digit lowercase hex. Kind is `test` or `review`. Passed is Boolean.
The host supplies a common trusted tick scale. Assertion validity uses
`at <= now < until` even for historical queries.

## How to interpret a read

1. Recover `answer` through the Task Memory gate. The greatest known,
   effective revision wins before disclosure checks. As with
   `continuation.facts`, any hidden name reused on that card denies
   disclosure. Denied gives stop, an authorized empty cut gives wait.
   Neither discloses a source. Pending requires reconciliation even if
   a test once passed. Done stops a repeat. Whenever `next` differs
   from prepare, return that step without inspecting development inputs.
2. For prepare, require valid project state and trust. A dirty checkout
   stops before assertion checks. Otherwise validate **all** supplied
   assertions, even if a test is missing. A pin, scope or card mismatch,
   duplicate kind, malformed input or unsupported version fails the read.
   Keep invalid input private. Never retry with an earlier revision.
3. Count only passed assertions from currently trusted, visible issuers
   within their validity interval for the exact current commit and tree.
   An owner or actor cannot review their own task. Request a missing or
   unusable test first, then a review. Only two qualifying checks give
   stage. Treat `reason` as display text.

Stage means local readiness only. A past approval may have been superseded.
Before acting, refresh the authoritative decision, policy, journal, Git
state and checks and obtain independent authority for the operation.
This reader neither runs Git nor provides signatures, atomic snapshots,
durable receipts or write access.

## What was checked

Run `python -B -m unittest -v tests.test_basis`. The usual `python verify.py`
discovers [these tests](../tests/test_basis.py). The five layers below
describe implementation tests for this adapter. Earlier Lean and SMT
results retain their [original scope](VERIFICATION.md).

| Layer | Property | Check | Limit |
|---|---|---|---|
| Identity | Exact history, scope and typed card including source | Replay, conflict and resealed wrong subject | Pins require a trusted channel |
| Decision | Goal, accepted stage, operation status and check results remain separate | Pending and done, failed test, self-review | Host supplies a complete journal and authentic checks |
| Reading | Two time cuts and fresh rights precede evidence use | Late arrival, announced change, hidden winner, exclusive expiry | Snapshot only |
| Representation | One closed canonical byte string per assertion | Alternate escaping, duplicate key, Boolean as integer and unsupported profile rejected | Detached assertions only |
| Transfer | Independent pins checked on reopening with local policy | Replaced history, swapped assertion pin and fresh process | Stable private storage under [publication assumptions](TASK.md#publication-checks) |
