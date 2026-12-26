"""Reverse the legacy field mapping independently of migration."""

import json


def inline(h):
    if (
        set(h)
        != {"version", "requires", "selection", "tombstones", "extensions", "records"}
        or h["version"] != "0.1"
        or h["requires"]
        or set(h["extensions"]) != {"legacy.exported"}
    ):
        raise AssertionError("unexpected legacy envelope")
    rows = []
    origins = set()
    for r in h["records"]:
        if set(r) - {
            "ref",
            "kind",
            "topic",
            "scope",
            "actor",
            "body",
            "source",
            "recorded_at",
            "effective_at",
            "qualifiers",
            "outcome",
            "accepts",
            "supersedes",
            "verifies",
            "extensions",
        }:
            raise AssertionError("unexpected legacy field")
        if set(r["extensions"]) - {"legacy.provenance", "legacy.ancestors"}:
            raise AssertionError("unexpected legacy metadata")
        origin, entity, rev = r["ref"].split("/")
        origins.add(origin)
        x = dict(version="0.1", kind=r["kind"], topic=r["topic"])
        if r["kind"] == "observation":
            x.update(environment=r["qualifiers"]["environment"], outcome=r["outcome"])
        elif r["qualifiers"] != {}:
            raise AssertionError("legacy scope changed")
        links = [dict(rel="supported_by", type="file", target=r["source"])]
        for key in ("supersedes", "accepts", "verifies"):
            if key in r:
                store, target, pin = r[key].split("/")
                origins.add(store)
                links.append(dict(rel=key, type="memory", target=target, rev=pin))
        m = dict(
            identifier=entity,
            rev=rev,
            scope=r["scope"],
            media_type="text/plain",
            created_at=r["recorded_at"],
            valid_from=r["effective_at"],
            body=r["body"],
            provenance=[dict(r["extensions"]["legacy.provenance"], id=r["actor"])],
            links=links,
            x_decision=x,
        )
        if "legacy.ancestors" in r["extensions"]:
            m["ancestors"] = r["extensions"]["legacy.ancestors"]
        rows.append(m)
    (origin,) = origins
    return dict(
        protocol_version="0.6",
        origin=origin,
        exported_at=h["extensions"]["legacy.exported"],
        selection=h["selection"],
        intent="copy",
        extensions_required=["x_decision"],
        tombstones=h["tombstones"],
        memories=rows,
    )


def compare(original, h, legacy):
    recovered = inline(h) if legacy else h
    if json.dumps(original, sort_keys=True) != json.dumps(recovered, sort_keys=True):
        raise AssertionError("literal history mismatch")
