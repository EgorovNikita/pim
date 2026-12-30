# Personal Intelligence Memory

**Replay what a team decided, when it became known, and which observation supports it.**

PIM is a working specification and a local Python reference implementation for exchanging decision histories. The receiver can answer a question about a past date using the knowledge available at a second date, with the permissions in force when the question is asked.

[Run the demo](#run-the-demo) · [Core and Decision Memory 0.1](docs/SPEC.md) · [JSON Schema](pim/schema.json) · [Verification](docs/VERIFICATION.md) · [Cite PIM](CITATION.cff)

See [Portability and migration](docs/PORTABILITY.md) for a local compatibility test,
profile limits and the decision on PIM 1.0.

## Resume a task

Can the current owner prepare a deployment after a delayed execution report?
After the [setup](#run-the-demo), change the knowledge tick while keeping
the effective date fixed at tick 2.

```sh
python -B -m pim.task_demo --known-at 3
python -B -m pim.task_demo --known-at 5
python -B -m pim.task_demo --actor bob
python -B -m pim.task_demo --deny
```

The first two runs reopen an exported file in a new process. The first
returns **prepare** with approval (341 input bytes). The second returns
**stop** with receipt (339 bytes). Changing owner or withdrawing access
also stops preparation. These are local synthetic reads. See
[Task Memory](docs/TASK.md) for evidence, budget accounting, API and tests.

To see a late cancellation followed by a change of owner, run

```sh
python -B -m pim.continuation_demo
python -B -m pim.continuation_demo --deny
```

Ada can prepare the blue deployment at tick 4. In a new process Bob
sees the late withdrawal `withdraw.blue` at 5. Only at 7 does the
previously announced `permit.green` take effect. An uncertain outcome
at 8 calls for reconciliation. With `--deny` all three receiving reads
stop without revealing a source. See [the pinned reader](docs/TASK.md#return-in-a-new-process)
for the code and the publication checks.

### Can I reuse the review?

Run `python -B -m pim.basis_demo` after setup. In this synthetic example
the decision still says **prepare** when the commit changes. The separate
step moves from **stage** to **test**, then **review** after a passing
retest, and back to **stage** after independent review. An uncommitted
edit gives **stop** even at the same commit.

The [development evidence reader](docs/BASIS.md) compares pinned assertions
to the visible card and the checkout reported by a trusted host. The host
must establish issuer identity and freshness. No result authorizes a write.

## One decision, two clocks

In the synthetic [Atlas project](examples/atlas.json), a team changes its search engine on October 10 and records the change on October 12. Ask which decision applied on October 11.

- With knowledge through **October 11**, the answer is the previous decision, `D1`.
- With knowledge through **October 16**, the answer is the replacement, `D2`.
- Now ask about October 15 with knowledge through October 16. Staging has an observation supporting `D2`. Production remains unverified. If staging observation `O2` is hidden, staging also becomes unverified. An older observation cannot fill that gap.

Keeping the effective date, registration date, superseded decision and source references makes these answers auditable. [Beacon](examples/beacon.json) illustrates a Boolean decision with a separate reason.

## Run the demo

Use CPython 3.12 from a clean checkout. The following commands use a POSIX shell. On Windows PowerShell, create the environment with `py -3.12 -m venv .venv` and activate it with `.\.venv\Scripts\Activate.ps1`. Install dependencies once, then run offline.

```sh
git clone https://github.com/EgorovNikita/pim.git
cd pim
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --only-binary=:all: --require-hashes -r requirements.txt
python -m pim demo
```

The demo transfers one history, opens it in a second process and prints six outcomes. To inspect the sources for a single answer, use the bundled [question](examples/query.json) and [local policy](examples/policy.json).

```sh
python -m pim validate examples/atlas.json
python -m pim replay examples/atlas.json examples/query.json examples/policy.json
```

Look for `status` equal to `confirmed`, `implementation` equal to `observed` and the evidence source `probe@2#L1`. The decision and its implementation have separate fields. Display both in an application.

## Integrate a reader

Export a complete synthetic history to a new directory.

```sh
python -m pim export omp examples/atlas.json atlas.omp
```

In the receiving process, open the artifact and replay the same query. The policy stays local.

```python
from pathlib import Path
from pim.exchange import read, receive
from pim.reader import replay

history = receive("omp", Path("atlas.omp"))
query = read(Path("examples/query.json"))
policy = read(Path("examples/policy.json"))
answer = replay(history, query, policy)
print(answer["implementation"], answer["evidence_source"])
```

This prints `observed probe@2#L1`. To persist the imported history as JSON, use a new filename on a filesystem that permits hard links. The JSON writer uses a hard link to avoid overwriting an existing file. In restricted environments, the in-memory route above works without that step.

```sh
python -m pim import omp atlas.omp accepted.json
python -m pim replay accepted.json examples/query.json examples/policy.json
```

For the other carriers, replace both occurrences of `omp` with `json` (file) or `portable` (directory) and use fresh paths. Check the [exchange rules](docs/EXCHANGE.md) for what each route preserves.

1. Validate the incoming history against the [specification](docs/SPEC.md) and authorize the request in your application.
2. Supply local review status and hidden source references on **every** read. Keep permissions separate from the history.
3. Inspect the structured response, including refusal states, sources and ordered trace. A successful process exit alone cannot establish that a decision was confirmed.

**Trust boundary.** Whole-history exports contain all scopes in plaintext. Send them only to a receiver authorized to hold the complete history. The demo policy is synthetic. PIM does not authenticate callers or operate a permission service.

## Check a shared dependency

The optional [compatibility profiles](docs/COMPAT.md) cover a single chain
and a local directed acyclic graph. In [Press](examples/press.json), layout
needs fonts 7 and preflight accepts fonts 6. The installed version is 6.
A temporary exception covers layout. Its withdrawal takes effect at tick
10 but is recorded at tick 14.

With the dependencies above installed, run this from a checkout. To install
the package for use elsewhere, run `python -m pip install .` first.
The installed package includes the Core schema and the compatibility
reader. Supply your own history to `pim.compat` outside the checkout.
Run `python -m pim demo` from the repository root because it opens
files in `examples/`. The offline sufficiency experiment and Lean
verification also need a source checkout with its `proof/` directory.

Use a trusted, stable parent directory with hard link support. The example
writes a new file one level above the checkout. Choose an unused name.

```sh
python -c "from pathlib import Path; from pim import compat; compat.export(compat.loads(Path('examples/press.json').read_bytes()), Path('../press.core.json'))"
```

In a new Python process, read the file once and apply the local policy
afresh for each request.

```python
from pathlib import Path
from pim import compat

history = compat.receive(Path("../press.core.json"))
for tick, hidden in [(13, []), (14, []), (14, ["ticket-9"]), (14, [])]:
    query = dict(qid="print", root="press", project="folio", as_of=12,
                 known_at=tick, local=dict(reviewed=True, hidden=hidden))
    print(compat.decide(history, query))
```

Expect `allow`, `block`, `denied`, `block`. Both branches cite the shared
installation only once. Denial includes no citations. Only a trusted holder
may open the file. Give a separate reader only the packet returned by
`compat.prepare(history, query)` for that request. It can call
`compat.answer(packet)`. Run the focused checks with
`python -m unittest tests.test_compat`.

## Evaluate the specification

The [public conformance cases](tests/gates/README.md) exercise 20 Atlas and 36 Beacon replies in a shuffled run. The [verification map](docs/VERIFICATION.md) separates the checks on transferred histories, exact answers and finite projections. The [head-selection theorem](docs/HEAD.md) and [replay model](docs/REPLAY.md) state their assumptions. The Python reader is compared with the model on exercised inputs.

For full verification on Windows AMD64 or Linux x86-64, install [Lean 4.24.0 with Std](docs/HEAD.md#reproduce-the-check), then run these commands from the repository root.

```sh
python -m pip install --only-binary=:all: --require-hashes -r requirements.txt -r conformance/solver.txt
python verify.py
```

For experiments on how much information a reader needs, see [Knowledge Transfer Benchmark](https://github.com/EgorovNikita/ktb). For research on when an agent should notify another participant, see [Agent Communication Benchmark](https://github.com/EgorovNikita/acb).

## Author, citation and license

Created by [Nikita Egorov](https://github.com/EgorovNikita). If you use PIM in research, cite **Nikita Egorov, *Personal Intelligence Memory*** and include the commit you studied and the profile version. The [citation file](CITATION.cff) provides machine-readable metadata.

Copyright 2026 Nikita Egorov. Original project materials are licensed under [Apache-2.0](LICENSE). Third-party materials and dependencies retain their respective licenses and notices.
