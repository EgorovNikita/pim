"""Reopen a pinned Task Memory history on each authorized request."""
from pathlib import Path

from . import task
from ._dependency import number
from .core import require


def read(path: Path, pin: str, query, policy, journal, *, detail=None, session=None):
    """Trusted holder only. Supply current policy and journal even for past cuts.

    With a local task.Session, charge the usual request and packet against
    its remaining budget. Without one, this is a local, unmetered read.
    No answer or detail grants authority to write.
    """
    require(isinstance(path, Path) and type(pin) is str)
    require(type(query) is dict and type(policy) is dict)
    number(policy.get("now"))
    for key in ("as_of", "known_at"):
        number(query.get(key))
        require(query[key] <= policy["now"])

    history = task.receive(path, pin)
    if session is not None:
        require(type(session) is task.Session)
        return session.request(history, query, policy, journal, detail=detail)
    packet = task.prepare(history, query, policy, journal, detail=detail)
    return packet if "records" in packet else task.answer(packet)
