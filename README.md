# Personal Intelligence Memory

PIM Core 0.1 and Decision Memory Profile 0.1 · working draft

What did the team decide, what was known at the time, and was that exact
revision checked in staging? PIM answers these questions offline from a
complete history and a receiving application's local access decision.

## Quick start

From a clean checkout with Python 3.12, use a local virtual environment.
On Windows PowerShell run the following.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --only-binary=:all: --require-hashes -r requirements.txt -r conformance/solver.txt
python -m pim demo
```

On Linux use `python3.12 -m venv .venv` and `. .venv/bin/activate` before the
same pip and Python commands. Only installation needs the network. The
Portable Memory SDK is loaded only on its adapter path and in its tests.
Omit the second lock for ordinary product use. For full verification on
Windows AMD64 or Linux x86-64 install both locks and
[Lean 4.24.0 with Std](docs/HEAD.md#reproduce-the-check), then run
`python verify.py`. This checks the general head-selection theorem,
regenerates and compares the Python kernel, exercises both public paths
and runs the historical gates and solver checks. It compares the full
[replay model](docs/REPLAY.md) with the reader and executes
[the finite projection check](docs/VERIFICATION.md#finite-projections)
directly in Lean. The worked example shows how a missing registration
date changes which questions a representation can answer.

Read the [five contracts](docs/SPEC.md) and [verification map](docs/VERIFICATION.md)
for the formal scope, executable checks and limits of each claim.

### Atlas

The demo exports a search-engine history once and opens the directory in a
second process. The team changed its decision on October 10 and logged it on
October 12. The two October 11 queries therefore have different answers.

| Effective date | Known through | Environment | Decision | Implementation |
|---|---|---|---|---|
| Oct 11 | Oct 11 | staging | D1 | unverified |
| Oct 11 | Oct 16 | staging | D2 | unverified |
| Oct 13 | Oct 16 | staging | D2 | mismatch |
| Oct 15 | Oct 16 | staging | D2 | observed |
| Oct 15 | Oct 16 | production | D2 | unverified |
| Oct 15 | Oct 16 | staging, O2 denied | D2 | unverified |

These synthetic 2026 queries use noon UTC. The final row cannot fall back
to O1. Atlas contains readable prose only. See [Beacon](examples/beacon.json)
for a Boolean decision with a separately recorded reason.

### Individual commands

Use new output names. For another route replace both occurrences of
`omp` with `json` (file) or `portable` (directory).

```sh
python -m pim validate examples/atlas.json
python -m pim export omp examples/atlas.json atlas.omp
python -m pim import omp atlas.omp accepted.json
python -m pim replay accepted.json examples/query.json examples/policy.json
```

Replay emits a structured response even for a domain refusal. Validation
and transfer fail with a nonzero exit. The caller must authorize the query,
review the local history and supply current source denials by full ref.
The example policy is only for synthetic data. Keep it outside the transfer.
A successful import confers no permissions. Whole-history files contain
all scopes in plaintext. Share only with a recipient allowed to hold them.

- [Normative rules and regression index](docs/SPEC.md)
- [JSON Schema 2020-12](pim/schema.json)
- [Mapping, historical pins and limitations](docs/EXCHANGE.md)
- [Verification and measurements](docs/VERIFICATION.md)
