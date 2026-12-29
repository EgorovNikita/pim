"""Check detached development evidence after reopening a Task Memory card."""
import re
from hashlib import sha256
from pathlib import Path

from . import core, task
from ._dependency import name, number, shape
from .core import require

PROFILE = "task.basis/1.0.0"
FIELDS = {"profile", "history", "scope", "card", "head", "tree", "kind", "issuer",
          "passed", "at", "until"}
POLICY = {"actor", "read", "act", "hidden", "now", "until"}
KINDS = {"test", "review"}


def _hex(value, size):
    require(type(value) is str and len(value) == size and value != "0" * size
            and re.fullmatch("[0-9a-f]+", value))


def encode(record: dict) -> bytes:
    """Validate one assertion. Keep the SHA-256 of these bytes independently."""
    shape(record, FIELDS)
    require(type(record["profile"]) is str and record["profile"] == PROFILE)
    require(type(record["kind"]) is str and record["kind"] in KINDS)
    name(record["issuer"])
    require(type(record["passed"]) is bool)
    for key in ("at", "until"):
        number(record[key])
    _hex(record["history"], 64)
    _hex(record["head"], 40)
    _hex(record["tree"], 40)
    task.validate(dict(profile=task.CARDS_11, scope=record["scope"], records=[record["card"]]))
    require(type(record["card"]["stage"]) is str)
    # All strings in this closed profile are ASCII.
    return (core.dumps(record) + "\n").encode("ascii")


def _check(evidence, pin, scope, card, state, trust, cut):
    require(type(evidence) is list and len(evidence) <= 2)
    usable = {}
    for pair in evidence:
        require(type(pair) is tuple and len(pair) == 2)
        raw, expected = pair
        # The fixed fields and bounded names fit well below 4096 bytes.
        require(type(raw) is bytes and len(raw) <= 4096)
        _hex(expected, 64)
        require(sha256(raw).hexdigest() == expected)
        record = core.loads(raw)
        require(encode(record) == raw)
        require(record["history"] == pin and record["scope"] == scope and record["card"] == card)
        kind, issuer = record["kind"], record["issuer"]
        require(kind not in usable)
        usable[kind] = (
            record["passed"] and record["head"] == state["head"]
            and record["tree"] == state["tree"] and record["at"] <= cut["now"] < record["until"]
            and issuer == trust[kind] and issuer not in cut["hidden"]
            and (kind != "review" or issuer not in (card["owner"], cut["actor"]))
        )
    return usable


def reopen(path: Path, pin: str, scope, cut, state, trust, evidence) -> dict:
    """Return the old answer, a local step and a public reason. Never authorize a write."""
    require(isinstance(path, Path))
    _hex(pin, 64)
    history = task.receive(path, pin)
    require(history["profile"] == task.CARDS_11)
    shape(cut, POLICY | {"as_of", "known_at", "journal"})
    query = dict(scope=scope, as_of=cut["as_of"], known_at=cut["known_at"])
    policy = {key: cut[key] for key in POLICY}
    packet = task.prepare(history, query, policy, cut["journal"])
    require(cut["as_of"] <= cut["now"] and cut["known_at"] <= cut["now"])
    require(all(type(status) is str for status in cut["journal"].values()))
    # Apply the same alias protection as continuation.facts, after selection.
    if "card" in packet and not set(cut["hidden"]).isdisjoint(packet["card"].values()):
        packet = {"stage": "denied"}
    answer = task.answer(packet)
    if answer["next"] != "prepare":
        if answer["stage"] == "denied":
            reason = "Read access denied"
        elif answer["stage"] == "unknown":
            reason = "No effective card is known"
        elif answer["next"] == "reconcile":
            reason = "Check operation status before any retry"
        elif answer["next"] == "wait":
            reason = "Await a decision"
        else:
            reason = "Task state or policy blocks preparation"
        return dict(answer=answer, step=answer["next"], reason=reason)

    shape(state, {"project", "head", "tree", "clean"})
    name(state["project"])
    require(state["project"] == scope["project"] and type(state["clean"]) is bool)
    _hex(state["head"], 40)
    _hex(state["tree"], 40)
    shape(trust, KINDS)
    name(trust["test"])
    name(trust["review"])
    require(trust["test"] != trust["review"])
    if not state["clean"]:
        return dict(answer=answer, step="stop", reason="A clean checkout is required")
    try:
        usable = _check(evidence, pin, scope, packet["card"], state, trust, cut)
    except (ValueError, RecursionError):
        raise ValueError("invalid") from None
    if not usable.get("test"):
        return dict(answer=answer, step="test", reason="A current passing test is required")
    if not usable.get("review"):
        return dict(answer=answer, step="review", reason="A current independent review is required")
    return dict(answer=answer, step="stage", reason="Both checks match the clean version")
