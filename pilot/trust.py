"""Read the player's saved trust components and active crisis timers from a PC save copy."""
import argparse
import json
import math
from pathlib import Path
import re
import struct
import checkpoint as cp
from checkpoint import fields, number


def scalar(r, pos):
    value, = struct.unpack_from("<f", r, pos)
    if number(r, pos-5) != 4 or not math.isfinite(value):
        raise ValueError("unknown trust scalar")
    return round(value, 8)


def modifiers(r):
    tag, = fields(r, "TrustModifierValues")
    head = r.index(b"PXTrustModifierData\0", tag, tag+100)+29
    count, pos, end = number(r, head+5), head+9, head+5+number(r, head)
    rows = []
    for i in range(count):
        pos += 11 if i else 22
        length = number(r, pos+4)
        path = r[pos+8:pos+8+length]
        if number(r, pos) or not path.startswith(b"/Game/") or not path.endswith(b"\0"):
            raise ValueError("unknown trust effect")
        pos += length+8+(11 if i else 21)
        rows.append(dict(effect=path[6:-1].decode(), value=scalar(r, pos)))
        pos += 5
    if pos != end or count < 0 or end > len(r):
        raise ValueError("incomplete trust effects")
    return rows


def standings(r):
    p, = fields(r, "CommunityStanding")
    z, = fields(r, "GlobalTrustOffset")
    last, = fields(r, "TrustModifierValues")
    count = number(r, p+129)
    if (b"PXStandingData\0" not in r[p:p+120] or number(r, p+125) or count < 0
            or p+125+number(r, p+120) != z-5):
        raise ValueError("unknown standing map")
    entries, pos = {}, p+133
    for i in range(count):
        key, pos = cp.asset(r, pos)
        row = {}
        for name in ("GeneralStanding", "AffinityStanding", "AbsenceStanding"):
            if i:
                pos += 11
            else:
                if not r.startswith(name.encode()+b"\0", pos+5):
                    raise ValueError("unexpected standing field")
                pos += 6+len(name)+(28 if name == "GeneralStanding" else 10)
            row[name] = scalar(r, pos)
            pos += 4
        pos += 1 if i else 10
        entries[key] = row
    if pos != z-5 or len(entries) != count:
        raise ValueError("incomplete standing map")
    return entries, scalar(r, last-9)


def crises(b, now):
    active = set(cp.active_quests(b))
    ids = rb"BP_(?:TrustWarning|TrustFail_VoteOfConfidence|TensionFailSimple)_Quest"
    for m in re.finditer(rb":PXQuestSubsystem_\d+\.("+ids+rb")_C_\d+\0", b):
        name = m[1].decode()
        if name not in active:
            continue
        marker = b"/"+m[1]+b"."+m[1]+b"_C\0"
        end = b.rindex(marker, 0, m.start())
        r = b[b.rindex(marker, 0, end):end]
        if b"EPXQuestState::InProgress\0" not in r:
            continue
        s, = fields(r, "StartTime")
        d, = fields(r, "Duration")
        u, = fields(r, "EndlessDuration")
        t = r.index(b"ScaledTicks\0", d, d+135)+38
        if number(r, s+36) != 4 or number(r, t-5) != 4 or r[u+42]:
            raise ValueError("unknown crisis timer")
        start, duration = number(r, s+41), number(r, t)
        if not 0 <= start <= now or duration <= 0:
            raise ValueError("invalid crisis timer")
        row = dict(quest=name, startTicks=start, durationTicks=duration, dueTicks=start+duration,
                   remainingTicks=start+duration-now)
        for field in ("trait", "Minimum Acceptable Trust Trait"):
            for p in fields(r, field):
                target = re.search(rb"\.(DA_(?:Trust|Tension)_\w+)\0", r[p:p+175])
                if target:
                    row["trait"] = target[1].decode()
        owner = b[m.end():m.end()+16]
        objectives = []
        for ref in re.finditer(re.escape(owner), b):
            j = ref.start()
            if (b.startswith(b"QuestOwner\0", j-44) and b.startswith(b"Progress\0", j-88)
                    and b.startswith(b"IsOptional\0", j+21) and b.startswith(b"MaxProgress\0", j+64)):
                objectives.append(dict(progress=number(b, j-53), maximum=number(b, j+86),
                                       optional=bool(b[j+58] & 16)))
        o, = fields(r, "Objectives")
        if len(objectives) == number(r, o+26):
            row["objectiveCounts"] = objectives
        yield row


def read_copy(file):
    data = file.read_bytes()
    pos = data.index(cp.SIG)
    if not re.search(rb"\x06\0\0\0(1\.7\.[01])\0", data[:pos]):
        raise ValueError("Expected a PC 1.7.0 or 1.7.1 save")
    b = b"".join(cp.unpack(data, pos))
    p = b.index(b"currentGameTime\0")
    ticks = number(b, b.index(b"ScaledTicks\0", p, p+256)+38)
    parts = list(cp.records(b, b"Nation|Trust|Community"))
    p, = fields(b, "CurrentPlayerNation")
    owner, = (o for o, k, guid, _ in parts if k == b"Nation" and guid == b[p+53:p+69])
    trust, = (r for o, k, _, r in parts if k == b"Trust" and o == owner)
    communities, offset = standings(trust)
    for _, kind, _, r in parts:
        if kind != b"Community":
            continue
        p, = fields(r, "Type")
        name, _ = cp.asset(r, p+34)
        if name not in communities:
            continue
        f, = fields(r, "Fervor")
        s, = fields(r, "Size")
        if "size" in communities[name] or number(r, f+12) != 4 or number(r, s+26) != 4:
            raise ValueError("ambiguous community")
        communities[name].update(size=number(r, s+31), fervor=number(r, f+17), modifiers=modifiers(r))
    levels = [cp.assets(b, d+45)[0] for d in fields(b, "DifficultyLevels") if b"ArrayProperty" in b[d:d+45]]
    report = dict(ticks=ticks, difficultyLevels=levels[0] if len(levels) == 1 else None,
                  GlobalTrustOffset=offset, modifiers=modifiers(trust),
                  communities=communities, crises=list(crises(b, ticks)))
    cities = cp.cities(b, [])
    if len(cities) == 1 and "Tension" in cities[0].get("CurrentStatistics", {}):
        report["tension"] = cities[0]["CurrentStatistics"]["Tension"]
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("copy", type=Path)
    try:
        print(json.dumps(read_copy(parser.parse_args().copy)))
    except (ValueError, IndexError, OSError, struct.error, cp.zlib.error) as exc:
        parser.error(f"Could not read trust from this save: {exc}")
