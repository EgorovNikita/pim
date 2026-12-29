"""Trusted chain-only batch intake. Policy is never written to the carrier."""
from . import compat
from ._dependency import CHAIN
from .core import require


def decode(raw):
    require(type(raw) is bytes and 0 < len(raw) <= 16 * 1024 * 1024)
    return compat.loads(raw)


def intake(facts, queries):
    history, requests = decode(facts), decode(queries)
    compat.validate_batch(history, requests)
    require(history["protocol"] == CHAIN)
    return history, requests


def read(history, queries):
    """Call after compat.receive. Obtain requests from the authorized caller."""
    compat.validate_batch(history, queries)
    require(history["protocol"] == CHAIN)
    return [compat.answer(compat.prepare(history, q)) for q in queries]
