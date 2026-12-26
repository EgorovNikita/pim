"""Re-run the solver checks and replay their five mutant witnesses on real PIM."""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from copy import deepcopy
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import matrix as lib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def run(cmd):
    p = subprocess.run(
        [sys.executable, "-I", "-B", *cmd],
        check=False,
        capture_output=True,
        timeout=240,
    )
    if p.returncode:
        raise RuntimeError(p.stderr.decode("utf-8", "replace"))
    return p.stdout.decode("utf-8")


def rank_times(w, keys, first):
    # All timestamps are compared only by order and equality in these witnesses.
    vals = sorted({int(w[key]) for key in keys})
    return [lib.stamp(first + vals.index(int(w[name]))) for name in keys]


def replay_witnesses(root, receipt):
    sys.path.insert(0, str(root))
    from pim.core import Fault, validate
    from pim.exchange import export, ingest, receive
    from pim.reader import replay

    lib.Fault = Fault
    for name in ("core", "reader", "exchange"):
        lib.expect(
            Path(sys.modules["pim." + name].__file__).resolve()
            == root / "pim" / (name + ".py"),
            True,
            "package",
        )
    witnesses = {
        row["id"][:2]: row["witness"]
        for row in receipt["layer_checks"]
        if row["id"].endswith(".mutant")
    }
    p = lib.POLICY
    q = dict(lib.BASE["query"], as_of=lib.stamp(15), known_at=lib.stamp(15))
    h = deepcopy(lib.BASE["packet"])
    a, b = h["records"]
    a.pop("until")

    def tagged(t, v):
        return bool(int(v)) if t == "0" else int(v)

    w = witnesses["L1"]
    copies = [
        dict(a, value=tagged(w[tag], w[v]))
        for tag, v in [("tagA", "x"), ("tagB", "y"), ("tagC", "v")]
    ]
    g = dict(h, records=copies)
    lib.expect(replay(g, q, p), lib.empty("conflict"), "L1 typed collision")
    lib.refused(partial(validate, g), "L1 producer collision")
    print("L1 PASS | same reference with Boolean true and integer 1 rejected")

    w = witnesses["L2"]
    t, k, ea, ra, eb, rb = rank_times(w, ("t", "k", "a", "a_reg", "b", "b_reg"), 15)
    obs = []
    for i, (ev, reg) in enumerate([(ea, ra), (eb, rb)]):
        obs.append(
            {
                "ref": f"west/cert/{i}",
                "kind": "observation",
                "effective_at": ev,
                "recorded_at": reg,
                "actor": "lab",
                "scope": b["scope"],
                "topic": b["topic"],
                "qualifiers": {"environment": "staging"},
                "verifies": b["ref"],
                "source": f"test@{i}",
                "outcome": ["observed", "mismatch"][i],
            }
        )
    g = dict(h, records=[a, b, *obs])
    validate(g)
    hidden = [
        obs[i]["ref"]
        for i, tag in enumerate(["A_hidden", "B_hidden"])
        if w[tag] == "True"
    ]
    lib.expect(
        replay(g, dict(q, as_of=t, known_at=k), dict(p, hidden=hidden)),
        lib.decision(b, "denied"),
        "L2 denial",
    )
    print("L2 PASS | hidden newest observation blocks fallback")

    w = witnesses["L3"]
    t, k, e, r, u = rank_times(w, ("t", "k", "e", "r", "u"), 1)
    g = dict(
        h,
        records=[
            dict(a, until=e, end_derived_from=b["ref"]),
            dict(b, effective_at=e, recorded_at=r, until=u),
        ],
    )
    validate(g)
    lib.expect(
        replay(g, dict(q, as_of=t, known_at=k), p), lib.empty("unknown"), "L3 expiry"
    )
    print("L3 PASS | expired successor does not revive its predecessor")

    w = witnesses["L4"]
    lib.expect(
        [w["hasA"], w["hasB"], w["bodyB"] == w["default"]],
        ["False", "True", True],
        "L4 binding",
    )
    display = a["topic"] + " decision = true \u2014 " + a["reason"]
    for via in lib.ROUTES:
        with tempfile.TemporaryDirectory() as work:
            for i, one in enumerate([a, dict(a, body=display)]):
                item = dict(h, records=[one])
                dest = Path(work) / str(i)
                export(deepcopy(item), via, dest)
                lib.expect(receive(via, dest), item, "L4 body fidelity")
                if via != "json":
                    stream = dest / (
                        "memories.jsonl" if via == "omp" else "items/episode.jsonl"
                    )
                    record = json.loads(stream.read_bytes())
                    lib.expect(record["x_pim"]["has_body"], bool(i), "L4 carrier tag")
                    lib.expect(
                        record["body" if via == "omp" else "details"],
                        display,
                        "L4 display",
                    )
    print("L4 PASS | same display text, distinct body presence on three routes")

    w = witnesses["L5"]
    lib.expect(
        [w["exists"], w["ok1"], w["ok2"], w["first"] != w["retry"]],
        ["False", "True", "True", True],
        "L5 binding",
    )
    for via in lib.ROUTES:
        with tempfile.TemporaryDirectory() as work:
            target = Path(work) / "accepted"
            for i, token in enumerate([w["first"], w["retry"]]):
                item = dict(
                    h,
                    records=[dict(a, value="token:" + token)],
                    extensions={"lab.reviewed": w["metadata"] == "True"},
                )
                path = Path(work) / str(i)
                export(item, via, path)
                if i == 0:
                    ingest(via, path, target)
                    first = target.read_bytes()
                    lib.expect(json.loads(first), item, "L5 first commit")
                    reviewed = w["review"] == "True"
                    local = dict(p, reviewed=reviewed)
                    want = (
                        lib.decision(item["records"][0])
                        if reviewed
                        else lib.empty("unreviewed")
                    )
                    lib.expect(
                        replay(json.loads(first), q, local), want, "L5 receiver policy"
                    )
                else:
                    lib.refused(partial(ingest, via, path, target), "L5 no overwrite")
                    lib.expect(
                        first == target.read_bytes(), True, "L5 stable destination"
                    )
    print("L5 PASS | second valid packet cannot replace the first on three routes")


def negative_controls():
    # One change per disposable copy. Require the precise reason for rejection.
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        shutil.copytree(HERE, target / "conformance")
        shutil.copytree(ROOT / "pim", target / "pim")
        for file, good, bad, check, reason in [
            (
                "conformance/models.py",
                "forward != conflict",
                "naive != conflict",
                "models.py",
                "L1.identity.refute expected unsat got sat",
            ),
            (
                "pim/reader.py",
                'answer["trace"]["records"].append(check["ref"])',
                "pass",
                "boundaries.py",
                "AssertionError: Fen/equality",
            ),
        ]:
            path = target / file
            source = path.read_text(encoding="utf-8")
            lib.expect(source.count(good), 1, "mutation site")
            path.write_text(source.replace(good, bad), encoding="utf-8")
            try:
                run([target / "conformance" / check])
            except RuntimeError as err:
                if reason not in str(err):
                    raise
            else:
                raise AssertionError("surviving mutation in " + file)
            path.write_text(source, encoding="utf-8")
            print("REJECTED", file, reason)


def main():
    lib.expect(
        hashlib.sha256((HERE / "cases.json").read_bytes()).hexdigest(),
        "92f79c688a3f5a1a97a55aed6ee17d9c2b806c21af79eaa4c6fa036ac57473a2",
        "temporal fixtures",
    )
    print(run([HERE / "temporal.py"]).strip())
    receipt = json.loads(run([HERE / "models.py"]))
    lib.expect(
        [r["result"] for r in receipt["layer_checks"]],
        ["sat", "unsat", "sat"] * 5,
        "unexpected solver checks",
    )
    print("PASS 7 temporal and 15 layer verdicts", json.dumps(receipt))
    replay_witnesses(ROOT, receipt)
    print(run([HERE / "boundaries.py"]).strip())
    negative_controls()
    print(run([HERE / "chains.py", "--repo", ROOT]).strip())
    result = json.loads(run([HERE / "matrix.py", "--repo", ROOT]))
    routes = lib.ROUTES
    expected = {
        "L1": {
            "ordered_value_pairs": 49,
            "partition_controls": 1,
            "lexical_rejections": 5,
        },
        "L2": {
            "two_observations": 400,
            "additional_denials": 2,
            "outcomes": {
                "absent": 144,
                "incomplete": 132,
                "ambiguous": 4,
                "denied": 60,
                "mismatch": 28,
                "observed": 32,
            },
        },
        "L3": {
            "direct": {"base": 150, "scoped": 150, "expiry": 150, "both": 150},
            "unique_exports_per_route": 120,
            "imported_replies": dict.fromkeys(routes, 600),
            "seed_selections": 3,
            "march11": 2,
        },
        "L4": {"typed_histories": dict.fromkeys(routes, 16)},
        "L5": {
            "refuse_retry_policy_no_overwrite_and_subset": dict.fromkeys(routes, "PASS")
        },
    }
    for key, counts in expected.items():
        lib.expect(result[key], counts, key + " inventory")
        print(key, result[key])
    lib.expect(result["date_failures"], 0, "calendar failures")
    lib.expect(
        result["dates"],
        [
            {
                "field": field,
                "year": year,
                "via": via,
                "status": "PASS",
                "published": True,
            }
            for field in ("effective_at", "recorded_at", "imported_at", "until")
            for year in (1, 99, 999, 1000, 2026, 9999)
            for via in routes
        ],
        "calendar inventory",
    )
    print("PASS calendar 72/72 (24 per route)")


if __name__ == "__main__":
    main()
