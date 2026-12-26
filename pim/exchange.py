"""Publish only fully validated histories. Never export into an existing bundle."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory

from .core import Fault, dumps, loads, require, validate


def read(path):
    return loads(path.read_bytes())


def write(path, obj):
    path.write_bytes((dumps(obj) + "\n").encode())


def subset(h):
    rows = h["records"]
    require(
        rows
        and len({r["ref"].split("/")[0] for r in rows}) == 1
        and len({r["ref"] for r in rows}) == len(rows),
        "unsupported",
    )


def fields(mapping, names):
    return {k: mapping[k] for k in names.split() if k in mapping}


def presentation(r):
    if "body" in r:
        return r["body"]
    text = r["topic"] + " " + r["kind"]
    if "value" in r:
        text += " = " + dumps(r["value"])
    return text + " — " + r.get("reason", r.get("outcome", r["source"]))


def inventory(root, files):
    require(not root.is_symlink() and not root.is_junction() and root.is_dir())
    paths = list(root.iterdir())
    names = set()
    for path in paths:
        require(not path.is_symlink() and not path.is_junction())
        if path.is_dir():
            if (
                path == root / "audit"
                and "CHECKSUMS" in files
                and not any(path.iterdir())
            ):
                continue
            require(
                path == root / "items" and any(n.startswith("items/") for n in files)
            )
            paths.extend(path.iterdir())
        else:
            require(path.is_file())
            names.add(path.relative_to(root).as_posix())
    require(names == set(files))


def adapter(via):
    if via == "omp":
        from . import omp

        return omp
    if via == "portable":
        from . import portable

        return portable
    raise Fault("unsupported")


def receive(via, path):
    try:
        if via == "json":
            return validate(read(path))
        h = adapter(via).decode(path)
        validate(h)
        subset(h)
        return h
    except Fault:
        raise
    except (
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
        OverflowError,
        RecursionError,
        OSError,
    ) as exc:
        raise Fault("invalid") from exc


def export(h, via, path):
    validate(h)
    path = Path(path)
    require(not os.path.lexists(path))
    with TemporaryDirectory(dir=path.parent) as tmp:
        stage = Path(tmp) / "artifact"
        if via == "json":
            write(stage, h)
        else:
            subset(h)
            stage.mkdir()
            adapter(via).encode(h, stage)
        require(dumps(receive(via, stage)) == dumps(h))
        if via == "json":
            os.link(stage, path)
        else:
            require(not os.path.lexists(path))
            stage.rename(path)


def ingest(via, path, destination):
    export(receive(via, path), "json", destination)
