"""Portable Memory 1.2 full episode bundles. SDK imports stay here."""

from datetime import datetime, timedelta

import portable_memory as pm

from .core import HEADER, dumps, loads, require, timestamp, validate
from .exchange import fields, inventory, presentation, read

STREAM = "items/episode.jsonl"
EXTRA = (
    "kind scope qualifiers value reason outcome accepts supersedes verifies extensions"
)


class _WireTime(datetime):
    """Keep the SDK's UTC conversions but avoid platform-dependent %Y."""

    def strftime(self, fmt):
        if fmt == "%Y-%m-%dT%H:%M:%SZ":
            return _utc_text(self)
        return super().strftime(fmt)


def _utc_text(value):
    # The SDK normalizes both parsed and serialized datetimes to UTC.
    require(value.utcoffset() == timedelta(0))
    require(value.microsecond == 0)
    return value.isoformat(timespec="seconds").removesuffix("+00:00") + "Z"


def episode(r, index, h):
    # Both original input and reconstruction pass Core validation first.
    ext = dict(version="0.1", position=index, has_body="body" in r, **fields(r, EXTRA))
    if index == 0:
        ext["history"] = fields(h, "extensions imported_at")
    if "end_derived_from" in r:
        ext["derived"] = dict(at=r["until"], successor=r["end_derived_from"])
    recorded = _WireTime.fromisoformat(r["recorded_at"])
    e = pm.PortableEpisode(
        id=r["ref"],
        event_time=_WireTime.fromisoformat(r["effective_at"]),
        mention_time=recorded,
        ingestion_time=_WireTime.fromisoformat(h.get("imported_at", r["recorded_at"])),
        source_type="pim",
        source_id=r["source"],
        actors=[r["actor"]],
        summary=r["topic"],
        details=presentation(r),
        sensitivity="private",
        metadata={},
        categories=[],
        importance=0.0,
        confidence=0.0,
        lifecycle_state="active",
        extraction_state="pending",
        access_count=0,
        pinned=False,
        vault_refs=[],
        expiration_date=_WireTime.fromisoformat(r["until"])
        if "until" in r and "derived" not in ext
        else None,
    )
    return e, dumps({"x_pim": ext})


def encode(h, root):
    require(pm.__version__ == "0.5.0", "unsupported")
    store = pm.InMemoryStore(generator="pim/0.1")
    for pos, r in enumerate(h["records"]):
        store.import_episode(*episode(r, pos, h))
    pm.BundleExporter().export(store, root)


def extract(e, ext):
    require(ext["version"] == "0.1", "unsupported")
    r = fields(ext, EXTRA)
    r.update(
        ref=e.id,
        topic=e.summary,
        actor=e.actors[0],
        source=e.source_id,
        effective_at=_utc_text(e.event_time),
        recorded_at=_utc_text(e.mention_time),
    )
    if ext["has_body"]:
        r["body"] = e.details
    if "derived" in ext:
        r.update(
            until=ext["derived"]["at"], end_derived_from=ext["derived"]["successor"]
        )
    elif e.expiration_date is not None:
        r["until"] = _utc_text(e.expiration_date)
    return r


def decode(root):
    require(pm.__version__ == "0.5.0", "unsupported")
    inventory(root, {"manifest.json", STREAM, "CHECKSUMS"})
    m = read(root / "manifest.json")
    require(m["format"] == "1.2.0" and m["exportMode"] == "full", "unsupported")
    require(len(m["files"]) == 1 and m["files"][0]["path"] == STREAM)
    timestamp(m["createdAt"])
    raw = (root / STREAM).read_bytes()
    require(raw.endswith(b"\n"))
    rows = [loads(line) for line in raw[:-1].split(b"\n")]
    for row in rows:
        for field in ("eventTime", "mentionTime", "ingestionTime"):
            timestamp(row[field])
        if "expirationDate" in row:
            timestamp(row["expirationDate"])
    require(dumps(m["counts"]) == dumps({"episode": len(rows)}))
    require(len({row["id"] for row in rows}) == len(rows))
    caps = [
        "bitemporal",
        "tombstones",
        "redaction",
        "evidence-pack",
        "ext",
        "ext:all-kinds",
        "passthrough",
    ]
    require(m["capabilities"] == caps, "unsupported")
    times = [row["eventTime"] for row in rows]
    digest = pm.sha256_hex(raw)
    checksums = (digest + "  " + STREAM + "\n").encode()
    require((root / "CHECKSUMS").read_bytes() == checksums)
    expected_manifest = dict(
        format="1.2.0",
        specURL=pm.MemFormat.SPEC_URL,
        generator="pim/0.1",
        schemaVersion=0,
        capabilities=caps,
        createdAt=m["createdAt"],
        conformanceLevel="L2",
        exportMode="full",
        embeddingModel="",
        embeddingDim=0,
        embeddingsIncluded=False,
        files=[dict(path=STREAM, bytes=len(raw), sha256=digest)],
        counts={"episode": len(rows)},
        bundleDigest=pm.sha256_hex(checksums),
        coverage={"from": min(times), "to": max(times)},
    )
    require(dumps(m) == dumps(expected_manifest))
    try:
        require(pm.BundleValidator().validate(root).ok)
        store = pm.InMemoryStore()
        report = pm.BundleImporter().import_bundle(store, root, reembed=False)
    except pm.MemImportError as exc:
        raise ValueError("invalid") from exc
    require(report.applied == m["counts"] and not report.warnings)
    extras = store.export_episode_ext()
    restored = {}
    for e in store.export_episodes():
        ext = loads(extras[e.id])["x_pim"]
        pos = ext["position"]
        require(type(pos) is int and pos not in restored)
        restored[pos] = extract(e, ext), ext
    records = [restored[i][0] for i in range(len(rows))]
    h = dict(
        HEADER,
        records=records,
        **fields(restored[0][1]["history"], "extensions imported_at"),
    )
    validate(h)
    expected = []
    for pos, r in enumerate(records):
        ep, ext = episode(r, pos, h)
        expected.append(loads(pm.merge_episode_ext(pm.to_line(ep).encode(), ext)))
    require(dumps(rows) == dumps(sorted(expected, key=lambda row: row["id"])))
    return h
