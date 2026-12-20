"""Read a local save copy for Catalog's growth command. No game files are changed."""
import argparse
import json
from pathlib import Path
import re
import struct

from checkpoint import SIG, asset, city_maps, fields, number, read_copy, records, unpack


def field(data, name):
    p, = fields(data, name)
    return p


def scalar(data, name, fmt="<i"):
    p = field(data, name) + len(name) + 1
    if not data[p]:  # Literal type name instead of a reference.
        p += 4 + number(data, p+1)
    if number(data, p+1) or number(data, p+5) != struct.calcsize(fmt):
        raise ValueError("Unknown property layout for " + name)
    return struct.unpack_from(fmt, data, p+10)[0]


def nonzero(data, name):
    table = city_maps(data, field(data, name), "<f" if name == "RatioAbsences" else "<i")
    return {k: v for k, v in table.items() if v}


def growth(data):
    p = field(data, "GrowthLevelToSizeChangeRate")
    n = number(data, p+95)
    # The first PXChangeRate spells out Change, Interval and ScaledTicks.
    # Repeated tags occupy one byte in the following entries.
    rows = []
    if (n > 0 and number(data, p+86) == 120 + (n-1)*57 and not number(data, p+91)
            and data.startswith(b"Change\0", p+108) and data.startswith(b"ScaledTicks\0", p+183)
            and data.startswith(b"\0\x0f\0\0\0ComponentAdded\0", p+211+(n-1)*57)):
        for i in range(n):
            q = p+99 if not i else p+211+(i-1)*57
            rows.append(dict(threshold=number(data, q), amount=number(data, q+(26 if not i else 15)),
                             ticks=number(data, q+(106 if not i else 51))))
    flag = data[field(data, "IsUnlocked")+20]
    if flag not in (0, 16):
        raise ValueError("Unknown growth switch")
    return dict(level=scalar(data, "NaturalGrowthLevel"), progress=scalar(data, "Progress", "<f"),
                unlocked=bool(flag), savedRates=rows)


def unassigned(data):
    p = field(data, "UnassignedCommunitySizes")+56
    n = number(data, p+9)
    if n < 0 or number(data, p) != 8+24*n or number(data, p+5):
        raise ValueError("Unknown unassigned map")
    return {data[q+4:q+20]: number(data, q+20) for q in range(p+13, p+13+24*n, 24)}


def growth_entries(data):
    data = data.partition(b"ClassEffectEntries\0")[2].partition(b"ActiveModifiers\0")[0]
    # A city keeps inactive entries too. Read TotalCount, not just the reference.
    for m in re.finditer(rb"/Game/([^\0.:]+)\.\w+:([\w.]*PXNaturalGrowthModifierEffect_\d+)\0", data):
        p = m.end()
        count = number(data, p+11) if data[p] and data[p+1] and number(data, p+6) == 4 else None
        if data.startswith(b"\0\x0b\0\0\0TotalCount\0", p):
            count = scalar(data[p:p+60], "TotalCount")
        yield dict(path="Frostpunk2/Content/"+m[1].decode()+".uasset", chain=m[2].decode(), count=count)


def extract(path, key=None):
    info = read_copy(path)
    choices = {r["cityKey"]: r for r in info["cities"]}
    if key is None and len(choices) == 1:
        key, = choices
    if key not in choices:
        raise ValueError("Select --city-key from " + ", ".join(choices))
    city = choices[key]
    raw = path.read_bytes()
    b = b"".join(unpack(raw, raw.index(SIG)))
    kinds = (b"City|Community|EconomySize|Absence|AbsenceHolder|NaturalGrowth|"
             b"PeopleAllocationHolder|PeopleAllocation|Need|District|Building")
    parts = {}
    for owner, kind, guid, data in records(b, kinds):
        group = parts.setdefault(owner, {})
        if kind in group:
            raise ValueError("Ambiguous component " + kind.decode())
        group[kind] = (guid, data)
    actor, = (a for a,c in parts.items() if b"City" in c and c[b"City"][0].hex()[:8] == key)
    main = parts[actor]
    effects = [r for a,_,_,x in records(b, b"ModifierEffect") if a == actor for r in growth_entries(x)]
    holder, homes = main[b"PeopleAllocationHolder"]
    missing = unassigned(homes)
    absence = main[b"AbsenceHolder"][1]
    groups, providers = [], []
    for parts_of_actor in parts.values():
        if b"Community" in parts_of_actor:
            guid, data = parts_of_actor[b"Community"]
            if scalar(data, "parentCity", "<4x16s") != main[b"City"][0]:
                continue
            name, _ = asset(data, field(data, "Type")+34)
            work = parts_of_actor[b"EconomySize"][1]
            lost = parts_of_actor[b"Absence"][1]
            groups.append(dict(name=name, population=scalar(data, "Size"), unassigned=missing.get(guid),
                               absences=nonzero(lost, "Absences"), absent=scalar(lost, "TotalAbsence"),
                               economySize=scalar(work, "Size"), basePerSize=scalar(work, "BasePerSizeWorkforce"),
                               perSize=scalar(work, "PerSizeWorkforce")))
        if b"PeopleAllocation" in parts_of_actor:
            data = parts_of_actor[b"PeopleAllocation"][1]
            if scalar(data, "peopleAllocationHolderComponent", "<4x16s") != holder:
                continue
            capacity, occupied = scalar(data, "MaxLivingSpace"), scalar(data, "OccupantsCount")
            if not capacity and not occupied:
                continue
            kind, = (k for k in ("District", "Building") if k.encode() in parts_of_actor)
            unit = parts_of_actor[kind.encode()][1]
            need = parts_of_actor[b"Need"][1]
            providers.append(dict(kind=kind, id=scalar(unit, kind+"Id"), capacity=capacity,
                                  occupied=occupied, units=nonzero(need, "TotalNeeds").get("Shelter")))
    if sum(g["population"] for g in groups) != city["population"]:
        raise ValueError("Incomplete community list")
    return dict(source=dict(version=info["version"], ticks=info["ticks"], cityKey=key, city=city["CityType"]),
                population=city["population"], current=city["CurrentStatistics"], groups=groups, effects=effects,
                free=city.get("freeWorkers"), positive=city.get("positiveWorkforce"),
                absenceLimit=scalar(absence, "TotalMaxAbsence"),
                absences={k: nonzero(absence, k+"Absences") for k in ("Base", "Ratio", "Target", "Current")},
                shelterRatio=scalar(b, "CachedAverageCommunityShelterNeedRatio", "<f"),
                shelterSupply=city["NeedsFulfilled"]["Shelter"], shelterDemand=city["NeedsRequired"]["Shelter"],
                homelessField=scalar(homes, "HomelessCount"), unassigned=sum(missing.values()),
                providers=providers, **(growth(main[b"NaturalGrowth"][1]) if b"NaturalGrowth" in main else {}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("copy", type=Path)
    parser.add_argument("--city-key")
    args = parser.parse_args()
    try:
        print(json.dumps(extract(args.copy, args.city_key), allow_nan=False, indent=2))
    except (KeyError, ValueError, IndexError, struct.error, OSError) as error:
        parser.error(f"Cannot read these city fields from the copy. {error}")
