"""Differential checks against independent predicates and typed response templates."""

import argparse
import json
import sys
import tempfile
from copy import deepcopy
from datetime import datetime, timedelta
from functools import partial
from hashlib import sha256
from itertools import product
from pathlib import Path

HOME = Path(__file__).resolve().parent
SEED = json.loads((HOME / "cases.json").read_text(encoding="utf-8"))
BASE = SEED[0]["input"]
POLICY = {"reviewed": True, "hidden": []}
ROUTES = ("json", "omp", "portable")
D1, D2 = [x["ref"] for x in BASE["packet"]["records"]]
ORIGIN = datetime(2026, 3, 1)
REPORT = {}


def stamp(offset):
    return (ORIGIN + timedelta(days=offset)).isoformat() + "Z"


def literal(obj):
    # Comparison via bytes of a typed JSON tree, without production normalization.
    return json.dumps(
        obj, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False
    )


def expect(got, wanted, label):
    if literal(got) != literal(wanted):
        raise AssertionError(f"{label}: got {literal(got)}, expected {literal(wanted)}")


def refused(f, label):
    try:
        f()
    except Fault as fault:
        if str(fault) not in {"unsupported", "invalid", "conflict"}:
            raise AssertionError(label + " wrong refusal") from fault
        return
    raise AssertionError(label + " was accepted")


def empty(status):
    return {
        "status": status,
        "decision": None,
        "body": None,
        "value": None,
        "reason": None,
        "implementation": "unverified",
        "evidence": None,
        "decision_source": None,
        "evidence_source": None,
        "trace": {"records": [], "issue": status},
    }


def decision(row, issue="absent", obs=None):
    if row is None:
        return empty("unknown")
    reply = empty("confirmed")
    reply.update(
        decision=row["ref"],
        decision_source=row["source"],
        body=row.get("body"),
        value=row.get("value"),
        reason=row.get("reason"),
        trace={"records": [row["ref"]], "issue": issue},
    )
    if obs is not None:
        reply.update(
            implementation=obs["outcome"],
            evidence=obs["ref"],
            evidence_source=obs["source"],
        )
        reply["trace"] = {"records": [row["ref"], obs["ref"]], "issue": None}
    return reply


def group1():
    # Literal identity is distinct from Python's True == 1 and False == 0.
    h = deepcopy(BASE["packet"])
    q = deepcopy(BASE["query"])
    q.update(as_of=stamp(15), known_at=stamp(15))
    a = h["records"][0]
    del a["until"]
    values = [True, 1, "true", False, 0, "0", ""]
    n = 0
    for i, j in product(range(len(values)), repeat=2):
        x = dict(a, value=values[i])
        y = dict(a, value=values[j], scope=a["scope"][::-1])
        inp = dict(h, records=[x, y])
        expected = decision(x) if i == j else empty("conflict")
        expect(replay(inp, q, POLICY), expected, f"L1/values/{i}/{j}")
        if i != j:
            refused(partial(validate, inp), "L1/conflicting identity")
        else:
            validate(inp)
        n += 1
    other = dict(a, ref="east/switch/1", value=False)
    expect(replay(dict(h, records=[other, a]), q, POLICY), decision(a), "L1/partition")
    for raw in [b'{"v":1,"v":true}', b"1.0", b"1e0", b"9007199254740992", b"NaN"]:
        try:
            loads(raw)
        except ValueError:
            continue
        raise AssertionError("L1/non-domain JSON accepted")
    REPORT["L1"] = {
        "ordered_value_pairs": n,
        "partition_controls": 1,
        "lexical_rejections": 5,
    }


def group2():
    q = dict(BASE["query"], as_of=stamp(18), known_at=stamp(18))
    identity = deepcopy(BASE["packet"])
    head = identity["records"][1]
    states = ("match", "predecessor", "other_env", "missing", "later_registration")
    count = 0
    counts = {}
    # Rank order is specified before the records are made.
    patterns = [
        ((14, 14), (15, 15), 1),
        ((16, 14), (15, 16), 0),
        ((15, 15), (15, 15), None),
        ((15, 14), (15, 15), 1),
    ]
    for left, right in product(states, repeat=2):
        tags = [left, right]
        for x, y, winner in patterns:
            obs = []
            for n, (tag, (t, k)) in enumerate(zip(tags, (x, y))):
                o = {
                    "kind": "observation",
                    "ref": "west/probe/" + str(n + 1),
                    "verifies": D1 if tag == "predecessor" else D2,
                    "actor": "witness",
                    "scope": head["scope"],
                    "topic": head["topic"],
                    "source": "probe@" + str(n + 1),
                    "effective_at": stamp(t),
                    "recorded_at": stamp(21 if tag == "later_registration" else k),
                    "outcome": ["mismatch", "observed"][n],
                }
                if tag != "missing":
                    o["qualifiers"] = {
                        "environment": "production" if tag == "other_env" else "staging"
                    }
                obs.append(o)
            eligible = [i for i in range(2) if tags[i] in ("match", "missing")]
            best = [winner] if len(eligible) == 2 and winner is not None else eligible
            h = dict(identity, records=identity["records"] + obs[::-1])
            for denial in range(4):
                p = dict(
                    POLICY,
                    hidden=[o["ref"] for i, o in enumerate(obs) if denial & (1 << i)],
                )
                if not best:
                    ans = decision(head)
                elif any(tags[i] == "missing" for i in best):
                    ans = decision(head, "incomplete")
                elif len(best) > 1:
                    ans = decision(head, "ambiguous")
                elif denial & (1 << best[0]):
                    ans = decision(head, "denied")
                else:
                    ans = decision(head, obs=obs[best[0]])
                expect(replay(h, q, p), ans, f"L2/{tags}/{x}/{y}/{denial}")
                issue = ans["trace"]["issue"] or ans["implementation"]
                counts[issue] = counts.get(issue, 0) + 1
                count += 1
    expect(
        replay(identity, q, dict(POLICY, hidden=[D2])),
        empty("source_unavailable"),
        "L2/no fallback",
    )
    expect(
        replay(identity, q, dict(POLICY, reviewed=False)),
        empty("unreviewed"),
        "L2/local policy",
    )
    REPORT["L2"] = {
        "two_observations": count,
        "outcomes": counts,
        "additional_denials": 2,
    }


def group3():
    orders = [
        v for v in product(range(1, 5), repeat=4) if set(v) == set(range(1, max(v) + 1))
    ]
    expect(len(orders), 75, "L3/order inventory")
    counts = {kind: 0 for kind in ("base", "scoped", "expiry", "both")}
    cache = {}
    replays = {via: 0 for via in ROUTES}
    with tempfile.TemporaryDirectory() as tmp:
        for (t, k, e, r), derived, exclude, expires in product(
            orders, (False, True), (False, True), (False, True)
        ):
            packet = deepcopy(BASE["packet"])
            a, b = packet["records"]
            a["until"] = b["effective_at"] = stamp(e)
            b["recorded_at"] = stamp(r)
            if derived:
                a["end_derived_from"] = D2
            if exclude:
                b["qualifiers"] = {"environment": "production"}
            if expires:
                b["until"] = stamp(e + 1)
            q = dict(BASE["query"], as_of=stamp(t), known_at=stamp(k))
            # Direct characteristic predicates, independent of graph functions.
            second = not exclude and e <= t and r <= k
            first = t < e or (derived and (exclude or k < r))
            if first and second:
                raise AssertionError("overlapping decision predicates")
            target = (
                a if first else b if second and (not expires or t < e + 1) else None
            )
            expected = decision(target)
            label = str((t, k, e, r, derived, exclude, expires))
            validate(packet)
            expect(replay(packet, q, POLICY), expected, "L3/direct/" + label)
            group = ("base", "scoped", "expiry", "both")[
                int(exclude) + 2 * int(expires)
            ]
            counts[group] += 1
            key = literal(packet)
            if key not in cache:
                restored = {}
                for via in ROUTES:
                    path = Path(tmp) / (via + str(len(cache)))
                    export(deepcopy(packet), via, path)
                    got = receive(via, path)
                    expect(got, packet, "L3/" + via + "/history")
                    restored[via] = got
                cache[key] = restored
            for via in ROUTES:
                expect(
                    replay(cache[key][via], q, POLICY),
                    expected,
                    "L3/" + via + "/" + label,
                )
                replays[via] += 1
    for seed in SEED:
        item = seed["input"]
        expect(
            replay(item["packet"], item["query"], item["local"])["decision"],
            seed["expected"]["decision"],
            seed["id"],
        )
    query = dict(BASE["query"], as_of=stamp(10), known_at=stamp(13))
    for seed in SEED[:2]:
        expect(
            replay(seed["input"]["packet"], query, POLICY),
            decision(seed["input"]["packet"]["records"][0]),
            "L3/March11",
        )
    REPORT["L3"] = {
        "direct": counts,
        "unique_exports_per_route": len(cache),
        "imported_replies": replays,
        "seed_selections": 3,
        "march11": 2,
    }


def group4():
    count = {}
    for via in ROUTES:
        n = 0
        with tempfile.TemporaryDirectory() as tmp:
            for scalar in (
                False,
                0,
                True,
                1,
                "true",
                "",
                9007199254740991,
                -9007199254740991,
            ):
                packet = deepcopy(BASE["packet"])
                a, b = packet["records"]
                packet["records"] = [b, a]
                a["value"] = scalar
                a["extensions"] = {"lab.list": [None, True, 1, "1"]}
                packet["extensions"] = {
                    "lab.note": {"reviewed": True, "test": "caf\u00e9\u2028"}
                }
                # Identical human-readable presentation, different body presence.
                display = (
                    a["topic"]
                    + " decision = "
                    + literal(scalar)
                    + " \u2014 "
                    + a["reason"]
                )
                for present in (False, True):
                    if present:
                        a["body"] = display
                    p = Path(tmp) / str(n)
                    before = literal(packet)
                    export(packet, via, p)
                    expect(literal(receive(via, p)), before, "L4/" + via + "/body bit")
                    n += 1
        count[via] = n
    REPORT["L4"] = {"typed_histories": count}


def group5():
    source = deepcopy(BASE["packet"])
    q = dict(BASE["query"], as_of=stamp(15), known_at=stamp(15))
    result = {}
    for via in ROUTES:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            packet = root / "input"
            target = root / "accepted.json"
            export(source, via, packet)
            bad = root / "bad"
            if via == "json":
                bad.write_bytes(b'{"version":"0.1","version":"0.1"}')
            else:
                bad.mkdir()
                (bad / "manifest.json").write_bytes(b"{}")
            refused(partial(ingest, via, bad, target), "L5/bad input")
            expect(target.exists(), False, "L5/refused residue")
            ingest(via, packet, target)
            before = target.read_bytes()
            got = json.loads(before)
            expect(got, source, "L5/retry")
            expect(replay(got, q, None), empty("unreviewed"), "L5/authority")
            expect(replay(got, q, POLICY), decision(source["records"][1]), "L5/review")
            different = deepcopy(source)
            different["records"][1]["value"] = "different"
            other = root / "other"
            export(different, via, other)
            refused(partial(ingest, via, other, target), "L5/overwrite")
            expect(before == target.read_bytes(), True, "L5/changed destination")
            mixed = deepcopy(source)
            mixed["records"].append(dict(mixed["records"][0], ref="east/switch/1"))
            if via == "json":
                export(mixed, via, root / "mixed")
                expect(receive(via, root / "mixed"), mixed, "L5/multi-origin JSON")
            else:
                refused(
                    partial(export, mixed, via, root / "mixed"),
                    "L5/multi-origin directory",
                )
                expect(
                    (root / "mixed").exists(), False, "L5/unsupported export residue"
                )
            result[via] = "PASS"
    REPORT["L5"] = {"refuse_retry_policy_no_overwrite_and_subset": result}


def dates():
    sys.path.insert(0, str(HOME))
    from wire import inspect_artifact

    # All rows are valid PIM Core 0.1. Do not bend the expected date range.
    result = []
    for field in ("effective_at", "recorded_at", "imported_at", "until"):
        for year in (1, 99, 999, 1000, 2026, 9999):
            h = deepcopy(BASE["packet"])
            a = h["records"][0]
            h["records"] = [a]
            a.pop("until")
            text = f"{year:04}-02-01T00:00:00Z"
            if field == "until":
                a["effective_at"] = f"{year:04}-01-01T00:00:00Z"
            (h if field == "imported_at" else a)[field] = text
            before = literal(h)
            validate(h)
            with tempfile.TemporaryDirectory() as tmp:
                for via in ROUTES:
                    p = Path(tmp) / via
                    try:
                        export(deepcopy(h), via, p)
                        inspect_artifact(p, via, h, expect)
                        expect(literal(receive(via, p)), before, "date changed")
                        status = "PASS"
                    except Fault as err:
                        status = "FAIL:" + str(err)
                    result.append(
                        {
                            "field": field,
                            "year": year,
                            "via": via,
                            "status": status,
                            "published": p.exists(),
                        }
                    )
    REPORT["dates"] = result
    return sum(row["status"] != "PASS" for row in result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--only", choices=["laws", "dates", "all"], default="all")
    args = parser.parse_args()
    root = args.repo.resolve()
    sys.path.insert(0, str(root))
    global loads, validate, Fault, replay, export, ingest, receive
    from pim.core import Fault, loads, validate
    from pim.exchange import export, ingest, receive
    from pim.reader import replay

    for name in ("core", "reader", "exchange"):
        expect(
            Path(sys.modules["pim." + name].__file__).resolve()
            == root / "pim" / (name + ".py"),
            True,
            "wrong checkout",
        )
    if args.only != "dates":
        for group in (group1, group2, group3, group4, group5):
            group()
    failures = dates() if args.only != "laws" else 0
    REPORT["date_failures"] = failures if args.only != "laws" else None
    REPORT["tested_files"] = {
        p.name: sha256(p.read_bytes()).hexdigest()
        for p in sorted((root / "pim").glob("*.py"))
    }
    print(json.dumps(REPORT, sort_keys=True, indent=2))
    if failures:
        sys.exit(f"FAIL {failures} date transfers")


if __name__ == "__main__":
    main()
