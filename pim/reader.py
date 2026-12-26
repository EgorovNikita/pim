"""Replay a single authorized view. No storage, clocks or remote calls."""

from .core import (
    Fault,
    applies,
    data,
    envelope,
    graph,
    head,
    partition,
    shape,
    timestamp,
)


def empty(status):
    return dict(
        status=status,
        decision=None,
        body=None,
        value=None,
        reason=None,
        implementation="unverified",
        evidence=None,
        decision_source=None,
        evidence_source=None,
        trace=dict(records=[], issue=status),
    )


def _visible(rows, query):
    return [
        r
        for r in rows
        if r["effective_at"] <= query["as_of"] and r["recorded_at"] <= query["known_at"]
    ]


def _checks(rows, decision, env):
    return [
        r
        for r in rows
        if r.get("verifies") == decision
        and r.get("qualifiers", {}).get("environment", env) == env
    ]


def _latest(checks):
    def rank(r):
        return r["effective_at"], r["recorded_at"]

    best = max(map(rank, checks))
    return [r for r in checks if rank(r) == best]


def evidence(answer, rows, env, hidden):
    checks = _checks(rows, answer["decision"], env)
    if not checks:
        return "absent"
    latest = _latest(checks)
    if any(not r.get("qualifiers") for r in latest):
        return "incomplete"
    if len(latest) != 1:
        return "ambiguous"
    check = latest[0]
    if check["ref"] in hidden:
        return "denied"
    answer["trace"]["records"].append(check["ref"])
    answer.update(
        evidence=check["ref"],
        evidence_source=check["source"],
        implementation=check["outcome"],
    )
    return None


def read(history, query, local):
    if not isinstance(local, dict) or local.get("reviewed") is not True:
        return empty("unreviewed")
    data([query, local])
    shape("local", local)
    shape("query", query)
    timestamp(query["as_of"])
    timestamp(query["known_at"])
    if isinstance(history, dict):
        data({k: v for k, v in history.items() if k != "records"})
    envelope(history)
    key = query["origin"], frozenset(query["scope"]), query["topic"]
    rows = [r for r in history["records"] if partition(r) == key]
    data(rows)
    index = graph(rows, partial=True)
    visible = _visible(index.values(), query)
    env = query["environment"]
    decisions = [r for r in visible if r["kind"] == "decision"]
    if any("qualifiers" not in r for r in decisions):
        return empty("indeterminate")
    ref = head([r for r in decisions if applies(r, env)])
    if not ref:
        return empty("unknown")
    selected = index[ref]
    if (
        "until" in selected
        and "end_derived_from" not in selected
        and selected["until"] <= query["as_of"]
    ):
        return empty("unknown")
    if ref in local["hidden"]:
        return empty("source_unavailable")
    answer = empty("confirmed")
    answer.update(
        decision=ref,
        decision_source=selected["source"],
        **{k: selected.get(k) for k in ("body", "reason", "value")},
    )
    answer["trace"]["records"].append(ref)
    answer["trace"]["issue"] = evidence(answer, visible, env, local["hidden"])
    return answer


def replay(history, query, local=None):
    try:
        return read(history, query, local)
    except Fault as fault:
        return empty(str(fault))
    except (ValueError, TypeError, RecursionError):
        return empty("invalid")
