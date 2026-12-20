"""Read the district's ability states from a local 1.7.1 save copy."""
import argparse
import json
import re
from pathlib import Path

from checkpoint import SIG, asset, city_maps, completed, fields, number, player, policies, records, unpack


def pos(data, name):
    p, = fields(data, name)
    return p


def flag(data, name):
    p = pos(data, name) + len(name) + 1
    if not data[p]:
        if not data.startswith(b"\0\r\0\0\0BoolProperty\0", p):
            raise ValueError("Unsupported bool tag")
        p += 17
    if data[p+1:p+9] != bytes(8) or data[p+9] not in (0, 16):
        raise ValueError("Unsupported bool flags")
    return bool(data[p+9])


def ref(data, name, literal=False):
    p = pos(data, name) + len(name) + (34 if literal else 15)
    if number(data, p-4) != 1:
        raise ValueError("Expected component link")
    return data[p:p+16]


def state(d):
    phase, = re.findall(rb"EPXAbilityPhase::(\w+)\0", d)
    activated = number(d, pos(d, "ScaledTicks")+38)
    finished = number(d, pos(d, "TimeFinished")+44)
    return dict(phaseName=phase.decode(), activatedTicks=activated, finishedTicks=finished,
                visible=flag(d, "VisibilityRequirementsMet"), requirementsMet=flag(d, "RequirementsMet"),
                pendingDeactivation=flag(d, "PendingDeactivation"), executionFailed=flag(d, "ExecutionFailed"),
                noCooldown=flag(d, "NoCooldown"), retryWhenMet=flag(d, "TryActivateWhenRequirementsPassed"))


def saved_roots(b, d, name):
    # Match each handle by both ID and PXRequirementComponent GUID.
    maps = {g: r for _, _, g, r in records(b, b"Requirement")}
    out = {}
    for slot, key, offset, back in ((12, "RequirementHandle", 132, 33),
                                    (13, "VisibilityRequirementHandle", 78, 19),
                                    (20, "FailRequirementHandle", 72, 19)):
        p = pos(d, key)+offset
        guid, rid = d[p:p+16], d[p-back:p-back+4]
        data = maps.get(guid, b"")
        marker = rid+b"\x09\x0a"+bytes(4)+b"\x14"+bytes(4)+b"\x01"+bytes(3)+guid+b"\x0b\x01\x0c\x01"+bytes(3)+b"\x0a"+bytes(4)
        index = data.find(marker)
        if index < 0:
            continue
        q = index + len(marker)
        array = data[q+9:q+5+number(data, q)]
        names = re.findall(rb"\."+re.escape(name.encode())+rb":(\w+)\0", array)
        if len(names) == number(data, q+5):
            out[slot] = [n.decode() for n in names]
    return out


def district(b, district_id, ability=None):
    parts = list(records(b, b"District|Ability|AbilityHolder|Activity|Building|OngoingAction|OngoingActionSpread|City|StatisticHolder"))
    (owner, guid, data), = ((o, g, d) for o, k, g, d in parts if k == b"District"
                            and number(d, pos(d, "DistrictId")+37) == district_id)
    holder, = (g for o, k, g, _ in parts if k == b"AbilityHolder" and o == owner)
    activities = {g: d for _, k, g, d in parts if k == b"Activity"}
    def active(d):
        return flag(activities[ref(d, "ActivityComponent")], "bIsLogicActive")

    tick = b.index(b"currentGameTime\0")
    rows, buildings, actions = {}, [], []
    selected = {}
    types = {g: asset(d, pos(d, "Type")+15)[0] for _, k, g, d in parts if k == b"OngoingAction"}
    for _, k, _, d in parts:
        if k == b"Building" and ref(d, "OwningDistrict", True) == guid:
            buildings.append(dict(id=asset(d, pos(d, "Type")+15)[0], active=active(d)))
        if k == b"OngoingActionSpread" and ref(d, "District") == guid:
            parent = ref(d, "ParentOngoinAction", True)
            phase, = re.findall(rb"EPXOngoingActionState::(\w+)\0", d)
            actions.append(dict(id=types[parent], phase=phase.decode()))
        if k == b"Ability" and ref(d, "AbilityHolder", True) == holder:
            p = pos(d, "Ability")+18
            name, end = asset(d, p)
            path = "Frostpunk2/Content/" + d[p+14:end-1].decode().split(".")[0] + ".uasset"
            if path in rows:
                raise ValueError("Ambiguous ability on this holder")
            rows[path] = dict(id=name, **state(d))
            if ability in (name, path):
                selected[path] = d
    result = dict(districtId=district_id, district=asset(data, pos(data, "DistrictType")+42)[0],
                  now=number(b, b.index(b"ScaledTicks\0", tick, tick+256)+38), districtActive=active(data),
                  buildings=buildings, spreads=actions, active=[r["id"] for r in rows.values() if r["phaseName"] == "Active"])
    if ability is None:
        return dict(**result, components=list(rows.values()))
    if len(selected) != 1:
        raise ValueError("Expected one matching ability on this holder. Omit the ability to list components.")
    path, = selected
    rows[path]["roots"] = saved_roots(b, selected[path], rows[path]["id"])
    nation = player(b)
    result.update(ability=path, observed=rows[path], policies=list(policies(nation[b"Policy"]).values()),
                  outcomes=completed(nation[b"Research"]))
    city, = (o for o, k, g, _ in parts if k == b"City" and g == ref(data, "parentCity"))
    for o, k, _, d in parts:
        if k == b"StatisticHolder" and o == city:
            result["statistics"] = city_maps(d, pos(d, "CurrentStatistics"), "<f")
    if all(a["phase"] == "InProgress" for a in actions):
        result["ongoing"] = [a["id"] for a in actions]
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("save", type=Path)
    parser.add_argument("district", type=int)
    parser.add_argument("ability", nargs="?", help="Exact DA_ name or catalog path. Omit to list components.")
    args = parser.parse_args()
    raw = args.save.read_bytes()
    start = raw.index(SIG)
    if b"\x06\0\0\0" + b"1.7.1\0" not in raw[:start]:
        parser.error("Expected a 1.7.1 save copy")
    try:
        print(json.dumps(district(b"".join(unpack(raw, start)), args.district, args.ability)))
    except (ValueError, KeyError, IndexError) as exc:
        parser.error(f"Check district, ability and save layout. {exc}")
