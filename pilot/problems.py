"""Read six city statistics and their contributions from a 1.7.0 or 1.7.1 save copy."""
import argparse
import json
from pathlib import Path
import re
import struct

from checkpoint import SIG, asset, city_maps, fields, number, records, unpack

NAMES = ("Cold", "Crime", "Hunger", "Sickliness", "Squalor", "Tension")


def pos(data, name):
    p, = fields(data, name)
    return p


def ratios(d):
    start = pos(d, "StatisticRateRatios")
    end = pos(d, "StatisticComponents") - 5
    if (b"PXStatisticRateValue\0" not in d[start:start+112] or number(d, start+117)
            or start+117+number(d, start+112) != end):
        raise ValueError("unknown rate map")
    n, p, result = number(d, start+121), start+125, {}
    for i in range(n):
        key, p = asset(d, p)
        values = []
        for j, name in enumerate((b"IncreaseRateRatio", b"DecreaseRateRatio", b"None")):
            # The first struct names both directions. Later entries reuse the name indices.
            tag = bytes([11+j]) if i else b"\0"+struct.pack("<i", len(name)+1)+name+b"\0"
            if not d.startswith(tag, p):
                raise ValueError("unknown rate field")
            p += len(tag)
            if j < 2:
                if number(d, p+5) != 4 or d[p+9]:
                    raise ValueError("unknown rate value")
                values.append(struct.unpack_from("<f", d, p+10)[0])
                p += 14
        result[key] = dict(zip(("rise", "fall"), values))
    if p != end or len(result) != n:
        raise ValueError("incomplete rate map")
    return result


def readings(d):
    target = city_maps(d, pos(d, "TargetStatistics"), "<i")
    p = pos(d, "CurrentStatistics")
    # Keep the original floats for day-by-day accumulation near a threshold.
    count = len(city_maps(d, p, "<f"))
    p = d.index(b"FloatProperty\0", p, p+65)+31
    speeds, rows = ratios(d), {}
    for _ in range(count):
        key, p = asset(d, p)
        name = key.removeprefix("DA_")
        if name in NAMES:
            rows[name] = dict(current=struct.unpack_from("<f", d, p)[0], target=target[name], **speeds[key])
        p += 4
    return rows


def source(kind, d):
    if kind == b"Trait":
        name, _ = asset(d, pos(d, "TraitType")+20)
        old = pos(d, "PreviousTraitType")+28
        previous = asset(d, old)[0] if number(d, old) == 0 else None
        return dict(source=name, previous=previous, activationTicks=number(d, pos(d, "ScaledTicks")+38))
    district = kind == b"District"
    name, _ = asset(d, pos(d, "DistrictType" if district else "Type")+(42 if district else 15))
    row = dict(source=name)
    if kind in (b"District", b"Building"):
        row["unitId"] = number(d, pos(d, kind.decode()+"Id")+37)
    if kind == b"ResourceAllocation":
        row["level"] = number(d, pos(d, "Level")+16)
    return row


def activity(d):
    p = pos(d, "bIsLogicActive")
    if b"BoolProperty\0" not in d[p:p+42] or d[p+41] not in (0, 16):
        raise ValueError("unknown activity flag")
    reasons = re.findall(rb"\.(DA_DeactivationReason_\w+)\0", d)
    return dict(active=bool(d[p+41]), reasons=[x.decode() for x in reasons])


def breakdown(b):
    holders, components, switches, labels, city_ids = [], {}, {}, {}, {}
    kinds = b"StatisticHolder|Statistic|Activity|ResourceAllocation|NeedFulfilment|Building|District|Trait|City"
    for owner, kind, guid, d in records(b, kinds):
        if kind == b"StatisticHolder":
            holders.append((owner, guid, d))
        elif kind == b"City":
            city_ids[owner] = guid.hex()[:8]
        elif kind == b"Statistic":
            components[guid] = (owner, d)
        elif kind == b"Activity":
            switches[guid] = activity(d)
        else:
            labels.setdefault(owner, []).append(source(kind, d))
    if not holders:
        raise ValueError("no statistic holders")
    for city, holder, d in holders:
        stats = readings(d)
        p = pos(d, "StatisticComponents")
        n = number(d, p+53)
        if n < 0 or number(d, p+48) != 4+20*n:
            raise ValueError("unknown statistic component array")
        parts, seen = [], set()
        for q in range(p+57, p+57+20*n, 20):
            ref = d[q+4:q+20]
            owner, entry = components[ref]
            h = pos(entry, "TargetStatisticHolder")
            if ref in seen or number(d, q) != 1 or entry[h+55:h+71] != holder:
                raise ValueError("unresolved statistic component")
            seen.add(ref)
            a = pos(entry, "ActivityComponent")
            if number(entry, a+23) != 20 or number(entry, a+28) != 1:
                raise ValueError("unknown activity link")
            switch = entry[a+32:a+48]
            flag = switches[switch] if any(switch) else dict(active=True)
            label = labels.get(owner, [])
            info = label[0] if len(label) == 1 else dict(candidates=label)
            if owner == city:
                info = dict(source="citySubtotal")
            if "activationTicks" in info:
                name = info["source"].removeprefix("DA_").rsplit("_", 1)[0]
                if name in stats:
                    stats[name].update(trait=info["source"], previous=info["previous"],
                                       activationTicks=info["activationTicks"])
            total = city_maps(entry, pos(entry, "TotalStatistics"), "<i")
            base = city_maps(entry, pos(entry, "BaseStatistics"), "<i")
            keys = [k for k in stats if k in total or k in base]
            if keys:
                parts.append(dict(owner=owner.decode(), **info, **flag,
                                  total={k: total[k] for k in keys if k in total},
                                  base={k: base[k] for k in keys if k in base}))
        for k, row in stats.items():
            row["activeSum"] = sum(x["total"].get(k, 0) for x in parts if x["active"])
            row["unexplained"] = row["target"] - row["activeSum"]
        yield dict(cityKey=city_ids.get(city), stats=stats, parts=parts)


def read_copy(path):
    data = path.read_bytes()
    offset = data.index(SIG)
    version = re.search(rb"\x06\0\0\0(1\.7\.[01])\0", data[:offset])
    if not version:
        raise ValueError("expected a 1.7.0 or 1.7.1 save copy")
    b = b"".join(unpack(data, offset))
    p = b.index(b"currentGameTime\0")
    ticks = number(b, b.index(b"ScaledTicks\0", p, p+256)+38)
    return dict(saveVersion=version[1].decode(), ticks=ticks, cities=list(breakdown(b)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("copy", type=Path)
    try:
        print(json.dumps(read_copy(parser.parse_args().copy), allow_nan=False))
    except (KeyError, ValueError, IndexError, struct.error) as exc:
        parser.error(f"Cannot resolve saved city statistics ({type(exc).__name__}: {exc})")
