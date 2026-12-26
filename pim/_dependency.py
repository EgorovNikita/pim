"""Closed shapes and global constraints for the dependency profiles."""

import re
from graphlib import CycleError, TopologicalSorter

from .core import require

CHAIN = "depbridge/1.0.0"
DAG = "depgraph/1.0.0"
NAME = re.compile(r"[A-Za-z0-9._-]{1,96}")
COMMON = {"kind", "id", "source", "project", "since", "seen"}
# Each kind adds a tuple of identifiers and a tuple of natural numbers.
FIELDS = {
    "requires": (("parent", "child"), ("minimum",)),
    "version": (("component",), ("version",)),
    "waiver": (("rule",), ("accept", "until")),
    "revoke": (("waiver",), ()),
}


def shape(obj, fields):
    require(type(obj) is dict and obj.keys() == fields)


def name(value):
    require(type(value) is str and NAME.fullmatch(value))


def number(value):
    require(type(value) is int and 0 <= value < 2**53)


def _fact(row):
    require(type(row) is dict)
    kind = row.get("kind")
    require(type(kind) is str and kind in FIELDS)
    names, numbers = FIELDS[kind]
    shape(row, COMMON.union(names, numbers))
    for key in ("id", "source", *names):
        name(row[key])
    for key in ("since", "seen", *numbers):
        number(row[key])
    if kind == "requires":
        require(type(row["project"]) is str and row["project"] == "*")
    else:
        name(row["project"])


def check_facts(rows, *, chain=False, packet_root=None):
    """Return possible query roots and known sources. A cut may isolate its root."""
    require(type(rows) is list and len(rows) <= 4096)
    index, sources, edges = {}, set(), set()
    for row in rows:
        _fact(row)
        require(row["id"] not in index and row["source"] not in sources)
        index[row["id"]] = row
        sources.add(row["source"])
        if row["kind"] == "requires":
            parent, child = row["parent"], row["child"]
            require(parent != child and (parent, child) not in edges)
            edges.add((parent, child))

    order = TopologicalSorter()
    for parent, child in edges:
        order.add(child, parent)
    try:
        order.prepare()
    except CycleError:
        raise ValueError("invalid") from None

    parents = {p for p, _ in edges}
    children = {c for _, c in edges}
    nodes = parents | children
    roots = nodes
    if packet_root is None:
        require(nodes)
        if chain:
            roots = parents - children
            # One source and no fork or join in a finite DAG imply a single path.
            require(len(roots) == 1 and len(parents) == len(children) == len(edges) <= 8)
    else:
        nodes.add(packet_root)
        require(nodes - children == {packet_root})
        require(len({r["project"] for r in rows if r["kind"] != "requires"}) <= 1)

    waived, revoked = set(), set()
    for row in rows:
        if row["kind"] == "version":
            require(row["component"] in nodes)
        elif row["kind"] == "waiver":
            key = row["rule"], row["project"]
            require(index.get(row["rule"], {}).get("kind") == "requires")
            require(key not in waived and row["until"] > row["since"])
            waived.add(key)
        elif row["kind"] == "revoke":
            target = index.get(row["waiver"], {})
            require(target.get("kind") == "waiver" and target["project"] == row["project"])
            require(row["waiver"] not in revoked)
            revoked.add(row["waiver"])
    return roots, sources


def check_history(history):
    shape(history, {"protocol", "facts"})
    protocol = history["protocol"]
    require(type(protocol) is str and protocol in (CHAIN, DAG))
    return check_facts(history["facts"], chain=protocol == CHAIN)


def check_query(query, roots, sources):
    shape(query, {"qid", "root", "project", "as_of", "known_at", "local"})
    for key in ("qid", "root", "project"):
        name(query[key])
    require(query["root"] in roots)
    number(query["as_of"])
    number(query["known_at"])
    local = query["local"]
    shape(local, {"reviewed", "hidden"})
    require(type(local["reviewed"]) is bool)
    hidden = local["hidden"]
    require(type(hidden) is list and len(hidden) <= len(sources))
    for source in hidden:
        name(source)
        require(source in sources)
    require(len(hidden) == len(set(hidden)))
