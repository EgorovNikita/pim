"""Task Memory. Only the trusted holder handles the complete history."""
import stat
from hashlib import sha256
from pathlib import Path

from . import core, exchange
from ._dependency import name, number, shape
from .core import require

PROFILE = "task.memory/1.0.0"
CARDS = "taskstate/1.0.0"
CARDS_11 = "taskstate/1.1.0"
EXTENSION = "task.history.v1"
SCOPE = {"space", "project", "task"}
CARD = {"rev", "stage", "goal", "owner", "source", "since", "seen"}
STAGES = ("approved", "proposed", "executed", "cancelled")
# Every reference is local to this history and must point backwards in revision order.
LINKS = {
    "goal": {},
    "fact": {"about": ("goal",)},
    "observation": {"about": ("fact", "decision", "replacement")},
    "proposal": {"intent": ("goal",), "basis": ("fact", "observation")},
    "decision": {"accepts": ("proposal",)},
    "replacement": {"accepts": ("proposal",), "supersedes": ("decision", "replacement")},
    "execution": {"decision": ("decision", "replacement"), "proof": ("observation",)},
    "cancellation": {"withdraws": ("proposal", "decision", "replacement")},
}
STATE = dict(proposal="proposed", decision="approved", replacement="approved",
             execution="executed", cancellation="cancelled")
BASE = {"id", "rev", "kind", "goal", "since", "seen", "source"}


def _scope(scope):
    shape(scope, SCOPE)
    for value in scope.values():
        name(value)


def _card(row, *, profile=None):
    shape(row, CARD)
    for key in ("since", "seen", "rev"):
        number(row[key])
    for key in ("goal", "source"):
        name(row[key])
    require(row["stage"] in STAGES)
    # A reader packet has no profile tag. Validate the union of card
    # domains here and enforce the exact profile at history intake.
    if row["owner"] is None:
        require(profile != CARDS and row["stage"] == "proposed")
    else:
        name(row["owner"])
    if profile == CARDS_11 or row["owner"] is None:
        require(row["rev"] > 0)


def _records(rows):
    by_id = {}
    sources = set()
    for r in rows:
        require(type(r) is dict)
        kind = r.get("kind")
        require(type(kind) is str and kind in LINKS)
        fields = BASE.union(LINKS[kind])
        if kind in STATE:
            fields.add("owner")
        if kind in ("goal", "fact", "observation", "proposal"):
            fields.add("value")
        shape(r, fields)
        for key in fields:
            (number if key in ("since", "seen", "rev") else name)(r[key])
        require(r["id"] not in by_id and r["source"] not in sources, "conflict")
        sources.add(r["source"])
        by_id[r["id"]] = r

    current = {}
    for r in sorted(rows, key=lambda x: x["rev"]):
        kind, goal = r["kind"], r["goal"]
        for field, kinds in LINKS[kind].items():
            parent = by_id.get(r[field])
            require(parent and parent["kind"] in kinds and parent["goal"] == goal)
            require(parent["rev"] < r["rev"] and parent["since"] <= r["since"]
                    and parent["seen"] <= r["seen"])
        if kind == "goal":
            require(goal == r["id"])
        if kind == "replacement":
            require(by_id[r["accepts"]]["rev"] > by_id[r["supersedes"]]["rev"])
        if kind == "cancellation":
            require(r["owner"] == by_id[r["withdraws"]]["owner"])
        if kind == "execution":
            proof = by_id[r["proof"]]
            require(proof["about"] == r["decision"] and proof["value"] == "observed")
            require(r["owner"] == by_id[r["decision"]]["owner"])
        if kind in STATE:
            previous = current.get(goal)
            if kind == "proposal":
                # A new intention does not silently reopen a resolved goal.
                require(previous is None or previous["kind"] in ("decision", "replacement"))
                if previous:
                    continue
            else:
                key = {"decision": "accepts", "replacement": "supersedes",
                       "execution": "decision", "cancellation": "withdraws"}[kind]
                require(previous and previous["id"] == r[key], "conflict")
            current[goal] = r
    return by_id


def validate(history):
    shape(history, {"profile", "scope", "records"})
    require(history["profile"] in (PROFILE, CARDS, CARDS_11), "unsupported")
    _scope(history["scope"])
    rows = history["records"]
    require(type(rows) is list and len(rows) <= 4096)
    revisions = {}
    for r in rows:
        require(type(r) is dict)
        number(r.get("rev"))
        if history["profile"] in (CARDS, CARDS_11):
            _card(r, profile=history["profile"])
        require(revisions.setdefault(r["rev"], r) == r, "conflict")
    if history["profile"] == PROFILE:
        require(len(revisions) == len(rows), "conflict")
        _records(rows)


def identity(history):
    validate(history)
    return sha256(core.dumps(history).encode()).hexdigest()


def export(history, path):
    """Return a separate pin for the caller to retain on a trusted channel."""
    pin = identity(history)
    body = {"history": history, "sha256": pin}
    exchange.export(dict(core.HEADER, records=[], extensions={EXTENSION: body}), "json", path)
    return pin


def receive(path: Path, pin: str):
    try:
        info = path.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
        doc = exchange.receive("json", path)
        shape(doc, core.HEADER.keys() | {"records", "extensions"})
        require(doc["records"] == [])
        shape(doc["extensions"], {EXTENSION})
        body = doc["extensions"][EXTENSION]
        shape(body, {"history", "sha256"})
        require(identity(body["history"]) == body["sha256"] == pin)
        return body["history"]
    except (OSError, ValueError, RecursionError):
        raise ValueError("invalid") from None


def migrate_cards(path: Path, pin: str, target: str):
    """Reopen a trusted publication and change only the card profile on the overlap."""
    history = receive(path, pin)
    require(type(target) is str and
            (history["profile"], target) in ((CARDS, CARDS_11), (CARDS_11, CARDS)),
            "unsupported")
    migrated = dict(history, profile=target)
    validate(migrated)
    return migrated


def _select(history, effective, known):
    rows = history["records"]
    visible = sorted((r for r in rows if r["since"] <= effective and r["seen"] <= known),
                     key=lambda r: r["rev"], reverse=True)
    if history["profile"] in (CARDS, CARDS_11):
        return (visible[0], [visible[0]], False) if visible else (None, [], False)
    index = {r["id"]: r for r in visible}
    for r in visible:
        if r["kind"] not in STATE:
            continue
        if r["kind"] == "proposal" and any(
            x["goal"] == r["goal"] and x["kind"] in ("decision", "replacement")
            for x in visible
        ):
            continue
        # An observation of a decision's effect can precede its final receipt.
        # The business key survives reassignment and replacement.
        unresolved = [
            x for x in visible
            if r["kind"] != "execution" and x["kind"] == "observation"
            and x["goal"] == r["goal"] and x["value"] == "observed"
            and index[x["about"]]["kind"] in ("decision", "replacement")
        ]
        evidence, pending = {}, [*unresolved, r]
        while pending:
            item = pending.pop()
            if item["id"] not in evidence:
                evidence[item["id"]] = item
                pending.extend(index[item[k]] for k in LINKS[item["kind"]])
        card = {k: r[k] for k in CARD - {"stage"}}
        card["stage"] = STATE[r["kind"]]
        return card, list(evidence.values()), bool(unresolved)
    return None, [], False


def prepare(history, query, policy, journal, *, detail=None):
    """Trusted request boundary. Obtain fresh policy and journal on every call."""
    validate(history)
    shape(query, {"scope", "as_of", "known_at"})
    _scope(query["scope"])
    number(query["as_of"])
    number(query["known_at"])
    shape(policy, {"actor", "read", "act", "now", "until", "hidden"})
    name(policy["actor"])
    for k in ("now", "until"):
        number(policy[k])
    for k in ("read", "act"):
        require(type(policy[k]) is bool)
    require(type(policy["hidden"]) is list)
    for ref in policy["hidden"]:
        name(ref)
    require(type(journal) is dict)
    for goal, result in journal.items():
        name(goal)
        require(result in ("pending", "done"))
    if detail is not None:
        number(detail)
    denied = {"stage": "denied"}
    if not policy["read"] or query["scope"] != history["scope"]:
        return denied
    card, rows, unresolved = _select(history, query["as_of"], query["known_at"])
    if detail is not None and (not card or card["rev"] != detail):
        return denied
    if not card:
        return {"stage": "unknown"}
    # A withheld source key may recur as a name elsewhere in the proof.
    # Check after selection so denial never promotes an older revision.
    hidden = set(policy["hidden"])
    if any(not hidden.isdisjoint(r.values()) for r in rows):
        return denied
    if detail is not None:
        return {"records": [r.copy() for r in rows]}
    keys = sorted({r["source"] for r in rows})
    outcome = journal.get(card["goal"], "pending" if unresolved else None)
    return dict(card=card.copy(), sources=keys, outcome=outcome,
                assigned=card["owner"] == policy["actor"],
                permitted=policy["act"] and policy["now"] < policy["until"])


def answer(packet):
    """Consume only the gate's current packet. This function never performs a write."""
    require(type(packet) is dict)
    if "stage" in packet:
        shape(packet, {"stage"})
        require(packet["stage"] in ("unknown", "denied"))
        return dict(rev=None, goal=None, owner=None, sources=[], stage=packet["stage"],
                    next="wait" if packet["stage"] == "unknown" else "stop")
    shape(packet, {"card", "sources", "outcome", "assigned", "permitted"})
    card = packet["card"]
    _card(card)
    sources = packet["sources"]
    require(type(sources) is list and card["source"] in sources)
    for key in sources:
        name(key)
    require(sources == sorted(set(sources)))
    require(type(packet["assigned"]) is bool and type(packet["permitted"]) is bool)
    require(packet["outcome"] in (None, "pending", "done"))
    step = "stop"
    if packet["outcome"] == "pending":
        step = "reconcile"
    elif packet["outcome"] != "done":
        if card["stage"] == "proposed":
            step = "wait"
        if card["stage"] == "approved" and packet["assigned"] and packet["permitted"]:
            step = "prepare"
    return dict(rev=card["rev"], stage=card["stage"], goal=card["goal"],
                owner=card["owner"], sources=sources.copy(), next=step)


class Session:
    """One bounded reader session. Caller owns the history and live authorization."""
    def __init__(self, budget=4096):
        number(budget)
        self.remaining = budget
        self.requests = 0

    def request(self, history, query, policy, journal, *, detail=None):
        self.requests += 1
        packet = prepare(history, query, policy, journal, detail=detail)
        frames = [dict(profile=history["profile"], query=query, detail=detail,
                       instruction="task.read/1"), packet]
        size = sum(len(core.dumps(f).encode()) + 1 for f in frames)
        if size > self.remaining:
            error = {"missing": ["support" if detail is None else "records"]}
            # Overflow is local control flow if even the error frame cannot fit.
            failure_size = len(core.dumps(error).encode()) + 1
            if failure_size <= self.remaining:
                self.remaining -= failure_size
            return error
        self.remaining -= size
        if "records" in packet:
            return packet
        return answer(packet)


def audit(history, query, policy, journal, result):
    """Hold against the independent source history even after a result is resealed."""
    expected = answer(prepare(history, query, policy, journal))
    require(core.dumps(expected) == core.dumps(result), "mismatch")
