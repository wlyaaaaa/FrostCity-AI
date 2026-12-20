"""Export a local save copy's heating accounts for Catalog. No live game access."""
import argparse
import json
import re
from pathlib import Path

from checkpoint import SIG, asset, city_maps, fields, number, records, unpack


def read(b, key, kind="int"):
    p, = fields(b, key)
    p += len(key)+1
    # The first type tag is literal, later ones use a one-byte index.
    p += 1 if b[p] else 5+number(b, p+1)
    if kind == "order" and number(b, p) == 1:
        p += 5
    if number(b, p):
        raise ValueError("unrecognized type for "+key)
    size, flags, p = number(b, p+4), b[p+8], p+9
    if kind == "bool" and size == 0 and flags in (0, 16):
        return bool(flags)
    if kind == "int" and size == 4 and not flags:
        return number(b, p)
    if kind == "link" and size == 20 and number(b, p) == 1:
        return b[p+4:p+20]
    if kind == "order":
        end, items = p+size, []
        count, p = number(b, p), p+4
        for _ in range(count):
            name, p = asset(b, p)
            items.append(name)
        if p == end and count == len(set(items)):
            return items
    if kind == "asset":
        name, end = asset(b, p)
        if end == p+size:
            return name
    raise ValueError("unrecognized field "+key)


def amounts(b, key):
    pos, = fields(b, key)
    return city_maps(b, pos, "<i")


def snapshot(b):
    kinds = b"City|District|Generator|HeatAllocationHolder|HeatAllocation|HeatLevel|Need|NeedHolder|Temperature"
    actors, owners = {}, {}
    for actor, kind, guid, record in records(b, kinds):
        if kind in actors.setdefault(actor, {}) or guid in owners:
            raise ValueError("ambiguous component")
        actors[actor][kind] = record
        owners[guid] = (actor, kind)

    def linked(data, key, kind):
        actor, actual = owners[read(data, key, "link")]
        if actual != kind:
            raise ValueError("unresolved "+key)
        return actor

    cities = []
    for owner, parts in actors.items():
        if b"HeatAllocationHolder" not in parts:
            continue
        h = parts[b"HeatAllocationHolder"]
        g = actors[linked(h, "Generator", b"Generator")][b"Generator"]
        districts, city = [], None
        for actor, unit in actors.items():
            a = unit.get(b"HeatAllocation")
            if not a or linked(a, "holder", b"HeatAllocationHolder") != owner:
                continue
            d, l = unit[b"District"], unit[b"HeatLevel"]
            parent = linked(d, "parentCity", b"City")
            if (city and city != parent) or linked(l, "heatAllocation", b"HeatAllocation") != actor:
                raise ValueError("inconsistent district")
            city = parent
            need = amounts(actors[linked(a, "need", b"Need")][b"Need"], "TotalNeeds")
            districts.append(dict(id=read(d, "DistrictId"), type=read(d, "DistrictType", "asset"),
                                  level=read(l, "CurrentHeatLevel", "asset"), warmth=need.get("Warmth", 0),
                                  allocation=read(a, "Allocation"), needed=read(a, "AllocationsNeeded"),
                                  heat=read(a, "HeatAllocated"), priority=read(a, "Priority"),
                                  alwaysAuto=read(a, "AlwaysAutoAllocate", "bool"),
                                  ignoreRequirements=read(a, "IgnoreHeatAllocationRequirements", "bool")))
        if not city:
            continue
        unallocated = []
        for unit in actors.values():
            d = unit.get(b"District")
            if d and b"HeatAllocation" not in unit and read(d, "parentCity", "link") in owners:
                if linked(d, "parentCity", b"City") == city and b"Need" in unit:
                    warmth = amounts(unit[b"Need"], "TotalNeeds").get("Warmth")
                    if warmth:
                        unallocated.append(dict(id=read(d, "DistrictId"), type=read(d, "DistrictType", "asset"), warmth=warmth))
        c = actors[city]
        needs = c[b"NeedHolder"]
        saved = {k: read(g, k) for k in ("PowerProduced", "FuelProduced", "FullPotentialPower", "SupplyPotentialPower", "PowerLimit")}
        saved.update({k: read(h, k) for k in ("HeatAllocated", "PowerAllocated", "HeatBatchesLeftover", "HeatBatchesFromSupplyLeftover")})
        for key in ("NeedsRequired", "NeedsFulfilled"):
            saved[key] = {k:v for k,v in amounts(needs, key).items() if k in ("Heating", "Warmth")}
        saved.update(auto=read(h, "AutoAllocate", "bool"), overdrive=read(g, "IsOverdriveActive", "bool"),
                     unlimited=read(g, "IsPowerProductionUnlimited", "bool"),
                     intake={"DA_"+k:v for k,v in amounts(g, "CurrentIntake").items()})
        cities.append(dict(city=read(c[b"City"], "CityType", "asset"), generator=read(g, "Type", "asset"),
                           temperature=read(c[b"Temperature"], "CurrentTemperatureLevel", "asset"),
                           holder=read(h, "HolderType", "asset"), mode=read(g, "CurrentMode", "asset"),
                           powerPerBatch=read(h, "PowerToHeatLevelRatio"), warmthPerBatch=read(h, "HeatToHeatLevelRatio"),
                           order=read(g, "ResourcesOrder", "order"), saved=saved, withoutAllocation=unallocated,
                           districts=sorted(districts, key=lambda row:row["id"])))
    if not cities:
        raise ValueError("no populated heating account")
    return dict(cities=cities)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("copy", type=Path)
    data = parser.parse_args().copy.read_bytes()
    start, length = data.index(SIG), number(data, 4)
    header = data[8+max(length, -2*length):start]
    version = re.search(rb"\x06\0\0\0(\d\.\d\.\d)\0", header[:220])
    output = snapshot(b"".join(unpack(data, start)))
    output["snapshot"] = dict(version=version[1].decode() if version else None,
                              week=number(header, header.index(b"CreatedOnWeek\0")+40))
    print(json.dumps(output, indent=2))
