# Which histories can I move?

**Keep PIM as a working draft. Withhold a general 1.0 recommendation.**
The tested readers can help a trusted local holder resume a task. They
depend on an authoritative current pin, policy and journal. The two card
versions already have inputs that cannot cross the version boundary
without inventing data. The other profiles lack a common independent
round trip across implementations. A version on an extension describes
that extension alone.

## Try a return with fewer rights

After [runtime setup](../README.md#run-the-demo), run from this checkout
in a private directory on a filesystem with hard links.

```sh
python -B -m pim.continuation_demo
python -B -m pim.continuation_demo --deny
python -B -m unittest -v tests.test_portability
```

Look at tick 7. Bob can prepare the green deployment in the first run.
In the second, the child must stop with stage `denied`, null revision,
goal and owner, and no sources. The first call at tick 4 precedes the
revocation. A caller must discard old answers, including detail records.
A missing eligible card gives `unknown` and wait. A cancellation effective
at 2 but recorded at 5 changes the answer for tick 4 only when the
knowledge cutoff reaches 5. An unavailable winner never revives a prior
approval. A hidden key reused as a goal also blocks disclosure.

## Changing the card profile

Use this only inside the trusted holder. Keep the old file and pin while
checking the new publication. The target must be the other card version.
Both validators must accept the same records, so every revision must be
positive and every owner named. Changing only the profile preserves the
entire sequence, including repeated identical records, clocks, scope and
sources. The profile participates in the identity.

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from pim import task
from pim.continuation_demo import example

with TemporaryDirectory() as work:
    original = example()
    source, target = Path(work, "old"), Path(work, "new")
    pin = task.export(original, source)
    revised = task.migrate_cards(source, pin, task.CARDS_11)
    new_pin = task.export(revised, target)
    assert new_pin != pin
    assert task.migrate_cards(target, new_pin, task.CARDS) == original
```

Stop on failure. Never renumber revision zero for 1.1 or assign an
owner to a null-owner proposal for 1.0. Keep the original with its
compatible reader. A caller must obtain the new pin independently of
the received file, bind any development evidence anew and resolve
current local rights again. Refresh the authoritative history before
acting. An old file with its own valid pin cannot reveal a later update.

## Evidence by layer

| Layer | Invariant and applicable profile | Evidence and limits |
|---|---|---|
| 1. Identity | Core 0.1 folds equal typed records at a full ref. Task histories pin the ordered typed tree. Conflicting revisions fail. | [C2](SPEC.md) and [matrix group 1](VERIFICATION.md#five-layer-evidence-map), plus the resealed scope, order and deletion tests in [portability](../tests/test_portability.py). A digest alone cannot establish provenance. |
| 2. Decisions | Only a decision enacts a Core change. Evidence targets one revision. A task replacement can change owner while the effect remains pending. | [Replay](REPLAY.md), [linked cases](../tests/test_task.py) and [basis](../tests/test_basis.py). A test or approval cannot stand in for an execution receipt. |
| 3. Reading | Apply both inclusive cuts and current rights. Task action permission ends at equality. Deny a hidden winner without fallback. | [Portability](../tests/test_portability.py), [facts](../tests/test_facts.py) and [R1](SPEC.md). Lean replay starts after parsing, routing, folding and graph checks on a reviewed partition. It does not resolve permissions. |
| 4. Representation | A task answer may omit times and prior cards for its fixed query. A history must retain every field, type, record and position. | [Finite projections](VERIFICATION.md#finite-projections) prove a criterion on supplied tables. A different question, policy or cutoff may distinguish histories with identical summaries. |
| 5. Exchange and chains | Each lossless hop must admit the input and preserve its typed tree. The receiver supplies policy. | [Exchange](EXCHANGE.md), [chains](../conformance/chains.py) and [publication](../tests/test_task_publication.py). Composition assumes each hop succeeds. SMT storage models an atomic transition. Real competing file creators are tested separately. |

## Where to use each reader

* **Core and Decision Memory 0.1** support local replay and native JSON.
  OMP and Portable Memory require their pinned directory subsets, one
  origin, nonempty records and unique refs. Atlas inline migration is a
  separate one-way mapping. The literal reverse check covers the A05
  fixture with its link order. Keep the original for other dialects.
* **taskstate/1.0.0 and 1.1.0** support local card reads and the overlap
  above. Use 1.1 for fact reads and **task.basis/1.0.0**. The host checks
  the checkout and authenticates issuers. Even `stage` grants no write.
* **task.memory/1.0.0** supports local linked evidence and replacement.
  Flattening to a card would lose its proof links. Keep the linked file.
* **depbridge/1.0.0 and depgraph/1.0.0** have separate [native JSON
  tests](COMPAT.md). Only the chain enters the task bridge. Keep dependency
  histories and their local authorization separate from card migration.

## Reproduce the checks

Portability cases v1 are hand-selected regressions in
[tests/test_portability.py](../tests/test_portability.py). They reuse
the public synthetic deployment, linked task and Atlas A05 fixtures
and introduce policy changes, alias collisions and malformed transfers.
Run all six methods. Require every asserted output, refusal and comparison
to pass. The cases share histories and give no population estimate.
No model or external account is involved. Record the Git revision and
Python version. For the whole suite install the [verification tools](HEAD.md#reproduce-the-check)
and run `python verify.py`.

For a separate interoperability check, use a checkout of
[KTB](https://github.com/EgorovNikita/ktb) containing `ktb.portability`
with this PIM installed in the environment. From the KTB root run
`python -B -m ktb.portability --pim` for full histories and
`python -B -m ktb.basis --pim` for the decision example. If a reader
lacks the required profile, keep the compatible version and source.
Agreement on answers alone cannot demonstrate preservation of history.

Original examples and tests by Nikita Egorov, [Apache-2.0](../LICENSE).
See [citation metadata](../CITATION.cff).
