"""Strict single-stream directory subset of OMP 0.6."""

from datetime import datetime, timezone
from uuid import NAMESPACE_URL, uuid5

from .core import HEADER, dumps, loads, require, timestamp, validate
from .exchange import fields, inventory, presentation, read, write

STREAM = "memories.jsonl"
EDGES = ("accepts", "supersedes", "verifies")


def identifier(ref):
    return str(uuid5(NAMESPACE_URL, "pim:" + ref.rsplit("/", 1)[0]))


def wire(r):
    _, entity, rev = r["ref"].split("/")
    links = [dict(rel="supported_by", type="file", target=r["source"])]
    for key in EDGES:
        if key in r:
            links.append(
                dict(
                    rel=key,
                    type="memory",
                    target=identifier(r[key]),
                    rev=r[key].split("/")[-1],
                )
            )
    ext = fields(r, "kind topic qualifiers value reason outcome extensions")
    ext.update(entity=entity, has_body="body" in r, version="0.1")
    provenance = r.get("extensions", {}).get("legacy.provenance")
    if (
        isinstance(provenance, dict)
        and provenance.get("kind") in ("human", "system", "agent")
        and isinstance(provenance.get("contribution"), str)
    ):
        contributor = dict(
            kind=provenance["kind"],
            contribution=provenance["contribution"],
            id=r["actor"],
        )
    else:
        contributor = dict(kind="system", contribution="imported", id="pim/0.1")
        ext["actor"] = r["actor"]
    m = dict(
        identifier=identifier(r["ref"]),
        rev=rev,
        media_type="text/plain",
        body=presentation(r),
        scope=r["scope"],
        created_at=r["recorded_at"],
        valid_from=r["effective_at"],
        links=links,
        x_pim=ext,
        provenance=[contributor],
    )
    if "end_derived_from" in r:
        ext["derived"] = dict(at=r["until"], successor=r["end_derived_from"])
    elif "until" in r:
        m["valid_until"] = r["until"]
    return m


def manifest(h, exported):
    return dict(
        protocol_version="0.6",
        origin=h["records"][0]["ref"].split("/")[0],
        exported_at=exported,
        selection="history",
        intent="copy",
        extensions_required=["x_pim"],
        files=[dict(path=STREAM, kind="memories", count=len(h["records"]))],
        x_pim=dict(version="0.1", **fields(h, "extensions imported_at")),
    )


def encode(h, root):
    write(
        root / "manifest.json",
        manifest(
            h,
            datetime.now(timezone.utc)
            .isoformat(timespec="seconds")
            .replace("+00:00", "Z"),
        ),
    )
    with (root / STREAM).open("wb") as stream:
        for record in h["records"]:
            stream.write((dumps(wire(record)) + "\n").encode())


def decode(root):
    inventory(root, {"manifest.json", STREAM})
    m = read(root / "manifest.json")
    timestamp(m["exported_at"])
    require(
        m["protocol_version"] == "0.6"
        and m["selection"] == "history"
        and m["intent"] == "copy"
        and m["extensions_required"] == ["x_pim"]
        and m["x_pim"]["version"] == "0.1",
        "unsupported",
    )
    raw = (root / STREAM).read_bytes()
    require(raw.endswith(b"\n"))
    rows = [loads(line) for line in raw[:-1].split(b"\n")]
    refs = {}
    for item in rows:
        key = item["identifier"], item["rev"]
        require(key not in refs)
        refs[key] = "/".join([m["origin"], item["x_pim"]["entity"], item["rev"]])
    records = []
    for item in rows:
        ext = item["x_pim"]
        require(ext["version"] == "0.1", "unsupported")
        r = fields(ext, "kind topic qualifiers value reason outcome extensions")
        r.update(
            ref=refs[item["identifier"], item["rev"]],
            scope=item["scope"],
            actor=ext.get("actor", item["provenance"][0]["id"]),
            effective_at=item["valid_from"],
            recorded_at=item["created_at"],
        )
        if ext["has_body"]:
            r["body"] = item["body"]
        if "derived" in ext:
            r.update(
                until=ext["derived"]["at"], end_derived_from=ext["derived"]["successor"]
            )
        elif "valid_until" in item:
            r["until"] = item["valid_until"]
        for link in item["links"]:
            if link["rel"] == "supported_by":
                r["source"] = link["target"]
            else:
                require(link["rel"] in EDGES)
                r[link["rel"]] = refs[link["target"], link["rev"]]
        records.append(r)
    h = dict(HEADER, records=records, **fields(m["x_pim"], "extensions imported_at"))
    validate(h)
    require(dumps(m) == dumps(manifest(h, m["exported_at"])))
    require(dumps(rows) == dumps(list(map(wire, records))))
    return h
