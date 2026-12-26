"""Inspect carrier fields directly, without calling the adapters or SDK."""

import json
from hashlib import sha256
from uuid import NAMESPACE_URL, uuid5


def inspect_artifact(path, route, history, expect):
    if route == "json":
        expect(json.loads(path.read_bytes()), history, "native wire")
        return
    manifest = json.loads((path / "manifest.json").read_bytes())
    portable = route == "portable"
    name = "items/episode.jsonl" if portable else "memories.jsonl"
    raw = (path / name).read_bytes()
    rows = [json.loads(line) for line in raw.split(b"\n")[:-1]]
    indexed = list(enumerate(history["records"]))
    expect(len(rows), len(indexed), "wire count")
    if portable:
        indexed.sort(key=lambda pair: pair[1]["ref"])
        events = [r["effective_at"] for _, r in indexed]
        expect(
            manifest["coverage"], {"from": min(events), "to": max(events)}, "coverage"
        )
        digest = sha256(raw).hexdigest()
        checks = f"{digest}  {name}\n".encode()
        expect(
            manifest["files"],
            [{"path": name, "bytes": len(raw), "sha256": digest}],
            "file digest",
        )
        expect((path / "CHECKSUMS").read_bytes() == checks, True, "checksums")
        expect(manifest["bundleDigest"], sha256(checks).hexdigest(), "bundle digest")
    else:
        expect(
            manifest["x_pim"].get("imported_at"),
            history.get("imported_at"),
            "import date",
        )
        expect(manifest["origin"], indexed[0][1]["ref"].split("/")[0], "origin")
    for row, (position, r) in zip(rows, indexed, strict=True):
        ext = row["x_pim"]
        expect(ext["has_body"], "body" in r, "presence")
        expect(ext.get("value"), r.get("value"), "scalar")
        if "end_derived_from" in r:
            derived = {"at": r["until"], "successor": r["end_derived_from"]}
            expect(ext["derived"], derived, "derived endpoint")
        else:
            expect("derived" in ext, False, "invented endpoint")
        expiry = "expirationDate" if portable else "valid_until"
        explicit = "until" in r and "end_derived_from" not in r
        expect(expiry in row, explicit, "explicit end presence")
        if explicit:
            expect(row[expiry], r["until"], "expiration")
        if portable:
            expect(ext["position"], position, "source order")
            expect(row["id"], r["ref"], "episode id")
            expect(row["eventTime"], r["effective_at"], "event")
            expect(row["mentionTime"], r["recorded_at"], "mention")
            expect(
                row["ingestionTime"],
                history.get("imported_at", r["recorded_at"]),
                "ingestion",
            )
            expect(row["sourceID"], r["source"], "episode source")
            for link in ("accepts", "supersedes", "verifies"):
                expect(ext.get(link), r.get(link), link)
        else:
            expect(row["valid_from"], r["effective_at"], "valid from")
            expect(row["created_at"], r["recorded_at"], "creation")
            links = [{"rel": "supported_by", "type": "file", "target": r["source"]}]
            for link in ("accepts", "supersedes", "verifies"):
                if link in r:
                    key, rev = r[link].rsplit("/", 1)
                    target = str(uuid5(NAMESPACE_URL, "pim:" + key))
                    links.append(
                        {"rel": link, "type": "memory", "target": target, "rev": rev}
                    )
            expect(row["links"], links, "pinned edges")
