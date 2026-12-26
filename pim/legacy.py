"""Explicit migration for the inline Atlas x_decision 0.1 dialect only."""

from .core import HEADER, require, shape, timestamp


def migrate(packet):
    origin = packet["origin"]
    require(
        set(packet)
        == {
            "origin",
            "protocol_version",
            "intent",
            "selection",
            "extensions_required",
            "tombstones",
            "exported_at",
            "memories",
        }
    )
    require(
        packet["protocol_version"] == "0.6"
        and packet["intent"] == "copy"
        and packet["selection"] == "history"
        and packet["tombstones"] == []
        and packet["extensions_required"] == ["x_decision"],
        "unsupported",
    )
    timestamp(packet["exported_at"])
    shape("id", origin)
    require(isinstance(packet["memories"], list) and packet["memories"])
    records = []
    aliases = {}
    for m in packet["memories"]:
        x = m["x_decision"]
        require(x["version"] == "0.1", "unsupported")
        require(
            set(m)
            <= {
                "identifier",
                "rev",
                "scope",
                "media_type",
                "created_at",
                "valid_from",
                "body",
                "provenance",
                "links",
                "x_decision",
                "ancestors",
            }
        )
        require(m["media_type"] == "text/plain" and len(m["provenance"]) == 1)
        ref = "/".join([origin, m["identifier"], m["rev"]])
        require(aliases.setdefault(m["rev"], ref) == ref)
        require(
            isinstance(m["provenance"], list) and isinstance(m["provenance"][0], dict)
        )
        require(isinstance(m["links"], list))
        actor = dict(m["provenance"][0])
        require(
            set(actor) == {"kind", "contribution", "id"}
            and actor["kind"] in ("human", "system", "agent")
            and isinstance(actor["contribution"], str)
            and actor["contribution"]
        )
        extra = {"legacy.provenance": actor}
        if "ancestors" in m:
            require(isinstance(m["ancestors"], list))
            for ancestor in m["ancestors"]:
                shape("id", ancestor)
            extra["legacy.ancestors"] = m["ancestors"]
        r = dict(
            ref=ref,
            scope=m["scope"],
            topic=x["topic"],
            kind=x["kind"],
            body=m["body"],
            actor=actor.pop("id"),
            recorded_at=m["created_at"],
            effective_at=m["valid_from"],
            qualifiers={},
            extensions=extra,
        )
        if x["kind"] == "observation":
            require(set(x) == {"version", "kind", "topic", "environment", "outcome"})
            r.update(qualifiers={"environment": x["environment"]}, outcome=x["outcome"])
        else:
            require(set(x) == {"version", "kind", "topic"})
        for link in m["links"]:
            key = link["rel"]
            if key == "supported_by":
                require(link["type"] == "file" and "source" not in r and len(link) == 3)
                r["source"] = link["target"]
            else:
                require(
                    key in ("supersedes", "accepts", "verifies")
                    and key not in r
                    and link["type"] == "memory"
                    and len(link) == 4
                )
                r[key] = "/".join([origin, link["target"], link["rev"]])
        records.append(r)
    return {
        **HEADER,
        "records": records,
        "extensions": {"legacy.exported": packet["exported_at"]},
    }
