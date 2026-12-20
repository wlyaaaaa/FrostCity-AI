"""Extract per-city needs, allocations and timed effects from an offline FP2 1.7 save copy."""
import argparse
import json
import re
import struct
from pathlib import Path

from checkpoint import SIG, cities, city_maps, fields, number, records, unpack


def timers(b, start):
    """Read the two struct halves of TimedModifiers. Names are interned within the stream."""
    names = [None]
    p = start-5

    def integer():
        nonlocal p
        p += 4
        return number(b, p-4)

    def name():
        nonlocal p
        tag = b[p]
        p += 1
        if tag:
            return names[tag]
        size = integer()
        if not 1 <= size <= 1024 or b[p+size-1]:
            raise ValueError("unknown timer name")
        names.append(b[p:p+size-1].decode())
        p += size
        return names[-1]

    def prop(key):
        nonlocal p
        tags, pending = [], 1
        while pending:
            tags.append(name())
            pending += integer()-1
            if not 0 <= pending <= 8:
                raise ValueError("unknown timer tag")
        size = integer()
        p += 1
        end = p+size
        if key == "TimedModifiers":
            if integer():
                raise ValueError("removed timer entries")
            value = [(record()["Modifier"], record()["Instances"]) for _ in range(integer())]
        elif key == "Instances":
            value = [record() for _ in range(integer())]
        elif key in ("ActivationTime", "Source", "Context") and tags[0] == "StructProperty":
            value = record()
        elif key == "Modifier":
            if integer():
                raise ValueError("timer without a package reference")
            value = b[p+4:end-1].decode()
            p = end
        elif key == "ScaledTicks":
            value = integer()
        else:
            value = b[p:end]
            p = end
        if p != end:
            raise ValueError("unknown timer payload")
        return value

    def record():
        row = {}
        while (key := name()) != "None":
            row[key] = prop(key)
        return row

    return prop(name())


def effects(data):
    """A reference locates the effect, TotalCount tells how often it occurs."""
    block = data[data.find(b"ClassEffectEntries\0"):data.find(b"ActiveModifiers\0")]
    pattern = rb"(/Game/[^\0:]+:[^\0]*?PX(?:EconomySize|Community|Need)ModifierEffect_\d+)\0"
    count = rb"(?:\0\x0b\0\0\0TotalCount\0\0\x0c\0\0\0IntProperty\0|[^\0][^\0])\0{4}\x04\0{4}(.{4})"
    for m in re.finditer(pattern, block):
        value = re.match(count, block[m.end():m.end()+64], re.S)
        yield dict(ref=m[1].decode(), count=number(value[1], 0) if value else None)


def rates(data, key):
    pos = next(fields(data, key))
    values = city_maps(data, pos, "<f")
    # Keep small increments such as 0.00015 that the four-place display would round.
    for need in values:
        pos = data.index(b".DA_"+need.encode()+b"\0", pos)+len(need)+5
        values[need] = round(struct.unpack_from("<f", data, pos)[0], 7)
    return values


def read_copy(file):
    data = file.read_bytes()
    start = data.index(SIG)
    version = re.search(rb"\x06\0\0\0(1\.7\.[01])\0", data[:start])
    if not version:
        raise ValueError("expected an FP2 1.7 save copy")
    b = b"".join(unpack(data, start))
    ticks = number(b, b.index(b"ScaledTicks\0", b.index(b"currentGameTime\0"))+38)
    issues, labels, timed = [], {}, []
    rows = {c["cityKey"]: c for c in cities(b, issues)}
    parts = list(records(b, b"City|NeedHolder|Community|EconomySize|EconomySizeHolder|Need|ResourceAllocation|ModifierEffect"))
    comps = {(owner, kind): d for owner, kind, _, d in parts}
    owners = {o: g.hex()[:8] for o, k, g, _ in parts if k == b"City"}
    holders = {g: owners[o] for o, k, g, _ in parts if k == b"NeedHolder" and o in owners}
    for city in rows.values():
        city.update(communities=[], allocations={}, effects=[])
    for owner, key in owners.items():
        rows[key]["effects"] = list(effects(comps.get((owner, b"ModifierEffect"), b"")))
    for o, kind, guid, d in parts:
        try:
            if kind == b"Community":
                p = next(fields(d, "parentCity"))
                path = re.search(rb"(/Game/[^\0]+)\.(DA_\w+)\0", d[:p])
                key = d[p+25:p+41].hex()[:8]
                labels[guid] = path[2].decode()
                size = comps[o, b"EconomySize"]
                rows[key]["communities"].append(dict(path=path[1].decode(), people=number(d, p-9),
                    perSize=rates(size, "PerSizeNeeds"), base=rates(size, "BasePerSizeNeeds"),
                    effects=list(effects(comps.get((o, b"ModifierEffect"), b"")))))
            elif kind == b"Need":
                p = next(fields(d, "TargetNeedHolder"))
                if (key := holders.get(d[p+50:p+66])) is None:
                    continue
                total = city_maps(d, next(fields(d, "TotalNeeds")), "<i")
                if (o, b"EconomySizeHolder") in comps:
                    rows[key]["sizeNeeds"] = total
                elif o in owners:
                    rows[key]["cityNeeds"] = total
                elif (a := comps.get((o, b"ResourceAllocation"))) is not None:
                    p = next(fields(a, "ResourceUsage"))
                    path = re.search(rb"(/Game/[^\0]+)\.(DA_\w+)\0", a[:p])[1].decode()
                    rows[key]["allocations"][path] = dict(usage=number(a, p+40),
                        level=number(a, next(fields(a, "Level"))+16), total=total)
        except (KeyError, TypeError, ValueError, StopIteration, IndexError, struct.error):
            issues.append("unresolved "+kind.decode()+" on "+o.decode())
    for p in fields(b, "TimedModifiers"):
        try:
            for ref, instances in timers(b, p):
                for entry in instances:
                    refs = {**entry["Context"], "AdditionalTarget": entry.get("AdditionalTarget")}
                    context = {k: v[4:].hex()[:8] for k, v in refs.items() if isinstance(v, bytes)
                               and len(v) == 20 and number(v, 0) == 1 and any(v[4:])}
                    community = entry["Context"].get("Community", b"")[4:]
                    timed.append(dict(ref=ref, activation=entry["ActivationTime"]["ScaledTicks"],
                                      context=context, community=labels.get(community)))
        except (KeyError, TypeError, ValueError, IndexError, struct.error):
            issues.append("unresolved TimedModifiers at "+str(p))
    return dict(version=version[1].decode(), ticks=ticks, cities=list(rows.values()), timers=timed, issues=issues)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("copy", type=Path)
    print(json.dumps(read_copy(parser.parse_args().copy)))
