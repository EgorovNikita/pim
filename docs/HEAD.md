# Selecting a revision in Decision Memory 0.1

The checked claim covers the choice in [D2 and R1.4](SPEC.md) once the
caller has folded duplicates, excluded cycles and selected the applicable
decisions. Both `validate` and `replay` use `pim.core.head`. Normal users
need only the shipped Python package and its runtime dependencies.

## Reproduce the check

Install the two Python locks as in the [quick start](../README.md).
For verification also install the official Lean 4.24.0 release with its
bundled Std, commit `797c613eb9b6d4ec95db23e3e00af9ac6657f24b`.
No Lake project, mathlib, external solver or network is needed for the
head proof. Install outside the checkout in a fresh directory.

On Linux x86-64 with curl, GNU tar and zstd, run the following in a shell.

```sh
tools=$(mktemp -d) &&
(
  cd "$tools" || exit 1
  archive=lean-4.24.0-linux.tar.zst
  curl --fail --location --retry 3 -o "$archive" "https://github.com/leanprover/lean4/releases/download/v4.24.0/$archive" || exit 1
  echo "b14f5e5159219dd1a1956c3b806813319f5e94ccd5bdfd56f54520609a5bb5ec  $archive" | sha256sum --check || exit 1
  tar --zstd -xf "$archive"
) && export PATH="$tools/lean-4.24.0-linux/bin:$PATH"
```

On Windows AMD64, use PowerShell with a short, unused extraction path.

```powershell
$tools = Join-Path $env:TEMP ('lean-' + [guid]::NewGuid().ToString('N').Substring(0,8))
New-Item -ItemType Directory -Path $tools -ErrorAction Stop | Out-Null
$archive = Join-Path $tools 'lean-4.24.0-windows.zip'
Invoke-WebRequest -Uri 'https://github.com/leanprover/lean4/releases/download/v4.24.0/lean-4.24.0-windows.zip' -OutFile $archive -ErrorAction Stop
if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne 'c2fcf1cba1089e526e184de2a6f6763a6e15596a2991f096dfacd4a6e3ce2cdd') { throw 'Lean archive mismatch' }
tar.exe -xf $archive -C $tools
if ($LASTEXITCODE -ne 0) { throw 'Lean extraction failed' }
$env:PATH = "$tools\lean-4.24.0-windows\bin;$env:PATH"
```

From the repository root run `python verify.py` offline. This includes
both of the following focused checks before the historical regressions.

```sh
python -I -B proof/check.py
python -I -B proof/runtime.py
```

The first check joins [Head.lean](../proof/Head.lean) and
[Audit.lean](../proof/Audit.lean) in a new temporary directory. Lean
checks the theorem and generates the module there. Missing or wrong Lean,
a timeout (120 seconds per invocation), diagnostics, missing dependency
reports, unexpected axioms and any byte difference from the committed
[module](../pim/_head.py) fail the check. To intentionally regenerate
after changing the proof source use `python -I -B proof/check.py --write`,
review the diff and rerun full verification. Verification never rewrites
the committed module.

## What Lean checks

`i` lists each full reference in the finite selection exactly once.
`p : String → Option String` is read only at those refs. It can name
any string, including a ref outside the selection. `Follows` compares
each parent with the next list element and the last parent with absence.
`Covers i p x` requires such a list starting at x to be a permutation of i.
`Spec` requires Empty for the empty selection, Head x for a covering
path, and Conflict for any other nonempty selection.

`Acyclic` uses the finite DAG characterization that each nonempty induced
subgraph has a vertex with no incoming edge from that subgraph. A cycle
violates it on its own vertices. Conversely, following incoming edges
within a finite subset without such a vertex must repeat a vertex.
`ranked` also proves this condition from a strictly decreasing rank on
internal edges. After the partition cycle check, distance to a terminal
decision supplies such a rank even when the subsequent projection drops
vertices. The Lean examples admit gaps, forks and competing roots.

* `necessary` shows that the path's predecessor list is its tail up to
  order. All parents are selected and exactly x is missing from them.
* `build` removes the sole vertex x with no incoming edge. Closure persists
  since no vertex names x. If any vertices remain, each source among them
  must have been named by x. There is at least one by acyclicity and at
  most one since x has only one parent. Induction constructs the suffix.
* `criterion` gives the exact identity equivalence and `cardinality` gives
  path existence iff all stated parents belong to i and exactly one
  member of i is absent from the parent set. `unique` identifies the same
  first ref for every covering path.
* `correct` proves `program.eval i p = a ↔ Spec i p a` for **each** answer.
  `order` proves equality under every permutation. Lean checks termination
  of the executable definitions by structural recursion over finite syntax
  and lists. No search limit or input-size bound enters the theorem.

The audit fixes these types and checks transitive axiom dependencies via
`#print axioms`. Only Lean's standard propositional extensionality, classical
choice and quotient soundness are allowed. The emitted code executes no
proof search. The separate [replay proof](REPLAY.md) composes this result with
time, evidence and the public response. The head proof alone excludes parsing, folding, authorization,
the graph guard, visibility, time, expiry, incomplete conditions,
observations, transports or the rest of the response.

## From the theorem to the Python call

There is one decision program, `Head.program`, in a restricted language.
Lean's interpreter supplies its semantics. The generator walks **that same
syntax tree** to produce Python. No prewritten Python decision function is
an input to generation. The following is the trusted translation argument.

| Lean operation | Python realization and invariant |
|---|---|
| Selected refs and predecessor lookup | After folding, the adapter builds one dictionary entry per full ref. Keys preserve the complete string. Missing `supersedes` maps to `None`. Explicit null was rejected by the schema. |
| Selected and predecessor sets | Keys and all non-None values become sets. Even a value outside the dictionary remains in the parent set. Lean uses duplicate elimination on present parents. |
| Difference, emptiness and subset | Set subtraction retains exactly members absent on the right. Truth of an empty set is false. Set `<=` requires membership for every left member. `distinct_values` proves all interpreted set expressions have distinct elements. |
| Branch | The yes arm is indented under its test and returns on every path. Falling through evaluates the no arm. This follows by induction from the returning leaves. |
| Singleton | Only a set of size one is iterated to retrieve its sole member. Any other cardinality gives Conflict. |
| Empty, Head x, Conflict | The generated return values are `(True, None)`, `(True, x)` and `(False, None)`. The adapter returns None or the unchanged x, or raises `Fault("conflict")`. |

Trust includes the statement and domain mapping, the pinned Lean kernel
and library, Lean compilation and execution for generation, the small
syntax-directed Python emitter, the adapter and its preconditions, the
verification driver, CPython and its built-in dictionary, set, string and
iteration semantics. This assumes ordinary decoded data, unmodified
imports and sufficient resources. The emitter and CPython are outside
the machine proof. Byte comparison checks delivery of the translation.
It cannot prove the translator correct.

## Falsification

[Runtime checks](../proof/runtime.py) observe both caller paths after
folding, inject Conflict into both and change the selected identity for
replay. A singleton with an external parent would pass a test counting
only heads. A detached two-cycle plus a singleton passes both set tests
on its own. The full graph rejects the cycle before either call.

The independent traversal enumerates 280,392 assignments through six
vertices, excludes 209,561 cyclic assignments and requires exact answers
on 873 chains, 69,957 conflicts and one empty selection. Separate checks
exercise long chains, gaps, independent external refs, forks and roots.
These bounded checks supplement the universal theorem.

For negative controls use a fresh disposable copy per edit. In `program`,
replace the subset test's left operand with `.selected`. The theorem and
gap example must fail. In the generated module alone change the singleton
result to `(True, None)`. The binding check must fail after a valid proof.
In each caller separately bypass `head` on a valid two-decision history.
The corresponding call-count check must fail even with a correct answer.
