"""Native Core transfer and policy-scoped reads for dependency histories."""

from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from stat import S_ISREG

from . import core, exchange
from ._dependency import check_facts, check_history, check_query, name, shape
from .core import require

_EXTENSION = "compat.history.v1"


def loads(raw: bytes):
    """Apply Core lexical checks and the narrower scalar domain of this profile."""
    require(type(raw) is bytes)
    try:
        tree = core.loads(raw)
    except (ValueError, RecursionError):
        raise ValueError("invalid") from None
    pending = [tree]
    while pending:
        item = pending.pop()
        if isinstance(item, dict):
            pending.extend(item.values())
        elif isinstance(item, list):
            pending.extend(item)
        else:
            require(item is not None and (type(item) is not int or item >= 0))
    return tree


def validate(history):
    """Validate the entire history, without any visibility or policy filtering."""
    check_history(history)


def validate_batch(history, queries):
    roots, sources = check_history(history)
    require(type(queries) is list and 1 <= len(queries) <= 4096)
    seen = set()
    for query in queries:
        check_query(query, roots, sources)
        require(query["qid"] not in seen)
        seen.add(query["qid"])


def _digest(history):
    return sha256(core.dumps(history).encode("utf-8")).hexdigest()


def export(history, path: Path):
    """Publish a new Core file with the exact typed history, without policy."""
    validate(history)
    require(isinstance(path, Path))
    extension = {"history": history, "sha256": _digest(history)}
    document = dict(core.HEADER, records=[], extensions={_EXTENSION: extension})
    try:
        # Core validates before writing and compares a staged readback before linking.
        exchange.export(document, "json", path)
    except (OSError, ValueError, RecursionError):
        raise ValueError("invalid") from None


def receive(path: Path):
    """Accept only the closed native mapping and a validated, intact W."""
    try:
        require(isinstance(path, Path))
        info = path.lstat()
        require(S_ISREG(info.st_mode) and info.st_nlink == 1)
        doc = loads(path.read_bytes())
        shape(doc, core.HEADER.keys() | {"records", "extensions"})
        require(doc["records"] == [])
        core.validate(doc)
        shape(doc["extensions"], {_EXTENSION})
        extension = doc["extensions"][_EXTENSION]
        shape(extension, {"history", "sha256"})
        history = extension["history"]
        validate(history)
        require(extension["sha256"] == _digest(history))
        return history
    except (OSError, ValueError, RecursionError):
        raise ValueError("invalid") from None


def _versions(rows):
    installed = defaultdict(set)
    for row in rows:
        if row["kind"] == "version":
            installed[row["component"]].add(row["version"])
    return installed


def _support(rows, query):
    """Collect all evidence before any access decision. Visit each node once."""
    visible = [
        row
        for row in rows
        if row["since"] <= query["as_of"]
        and row["seen"] <= query["known_at"]
        and row["project"] in ("*", query["project"])
    ]
    outgoing = defaultdict(list)
    waivers = {}
    for row in visible:
        if row["kind"] == "requires":
            outgoing[row["parent"]].append(row)
        elif row["kind"] == "waiver" and query["as_of"] < row["until"]:
            waivers[row["rule"]] = row

    installed = _versions(visible)
    reached = {query["root"]}
    pending = [query["root"]]
    selected = set()
    while pending:
        for edge in outgoing[pending.pop()]:
            selected.add(edge["id"])
            child = edge["child"]
            if child not in reached:
                reached.add(child)
                pending.append(child)
            waiver = waivers.get(edge["id"])
            if (
                waiver
                and waiver["accept"] < edge["minimum"]
                and installed[child] == {waiver["accept"]}
            ):
                selected.add(waiver["id"])

    for row in visible:
        if row["kind"] == "version" and row["component"] in reached:
            selected.add(row["id"])
        elif row["kind"] == "revoke" and row["waiver"] in selected:
            selected.add(row["id"])
    return [row for row in visible if row["id"] in selected]


def prepare(history, query):
    """Trusted side only. Never return the hidden list or a partial denial."""
    check_query(query, *check_history(history))
    policy = query["local"]
    rows = _support(history["facts"], query)
    hidden = set(policy["hidden"])
    if not policy["reviewed"] or any(row["source"] in hidden for row in rows):
        return {"qid": query["qid"], "denied": True}
    return {
        "qid": query["qid"],
        "root": query["root"],
        "facts": [row.copy() for row in rows],
    }


def _status(rows, root):
    installed = _versions(rows)
    edges = {r["id"]: r for r in rows if r["kind"] == "requires"}
    nodes = {root} | {edge["child"] for edge in edges.values()}
    revoked = {r["waiver"] for r in rows if r["kind"] == "revoke"}
    waived = set()
    for waiver in rows:
        if waiver["kind"] == "waiver":
            edge = edges[waiver["rule"]]
            require(installed[edge["child"]] == {waiver["accept"]})
            require(waiver["accept"] < edge["minimum"])
            if waiver["id"] not in revoked:
                waived.add(edge["id"])

    if any(len(installed[node]) > 1 for node in nodes):
        return "conflict"
    if any(not installed[node] for node in nodes):
        return "unknown"
    for ref, edge in edges.items():
        (version,) = installed[edge["child"]]
        if version < edge["minimum"] and ref not in waived:
            return "block"
    return "allow"


def answer(packet):
    """Read one packet from a trusted gate. No access to W or local policy."""
    require(type(packet) is dict)
    name(packet.get("qid"))
    if "denied" in packet:
        shape(packet, {"qid", "denied"})
        require(packet["denied"] is True)
        return dict(qid=packet["qid"], status="denied", evidence=[], sources=[])
    shape(packet, {"qid", "root", "facts"})
    name(packet["root"])
    rows = packet["facts"]
    _, sources = check_facts(rows, packet_root=packet["root"])
    return dict(
        qid=packet["qid"],
        status=_status(rows, packet["root"]),
        evidence=sorted(row["id"] for row in rows),
        sources=sorted(sources),
    )


def decide(history, query):
    return answer(prepare(history, query))
