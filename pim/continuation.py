"""Reopen a pinned Task Memory history on each authorized request."""
from pathlib import Path

from . import task
from ._dependency import number
from .core import require


def _reopen(path, pin, query, policy):
    require(isinstance(path, Path) and type(pin) is str)
    require(type(query) is dict and type(policy) is dict)
    number(policy.get("now"))
    for key in ("as_of", "known_at"):
        number(query.get(key))
        require(query[key] <= policy["now"])

    return task.receive(path, pin)


def facts(path: Path, pin: str, query, policy, journal, *, full=False) -> list[dict] | None:
    """Local taskstate/1.1.0 cards only. Stop on None. An empty cut gives []."""
    require(type(full) is bool)
    history = _reopen(path, pin, query, policy)
    require(history["profile"] == task.CARDS_11, "unsupported")
    # Gate the winner before filtering history. Never promote an older card.
    packet = task.prepare(history, query, policy, journal)
    if "stage" in packet:
        return [] if packet["stage"] == "unknown" else None
    hidden = set(policy["hidden"])
    card = packet["card"]
    # A withheld source key could also be used as an owner or goal.
    if not hidden.isdisjoint(card.values()):
        return None
    if not full:
        return [card]
    rows = (r for r in history["records"]
            if r["since"] <= query["as_of"] and r["seen"] <= query["known_at"]
            and hidden.isdisjoint(r.values()))
    return sorted(rows, key=lambda r: r["rev"])


def read(path: Path, pin: str, query, policy, journal, *, detail=None, session=None):
    """Trusted holder only. Supply current policy and journal even for past cuts.

    With a local task.Session, charge the usual request and packet against
    its remaining budget. Without one, this is a local, unmetered read.
    No answer or detail grants authority to write.
    """
    history = _reopen(path, pin, query, policy)
    if session is not None:
        require(type(session) is task.Session)
        return session.request(history, query, policy, journal, detail=detail)
    packet = task.prepare(history, query, policy, journal, detail=detail)
    return packet if "records" in packet else task.answer(packet)
