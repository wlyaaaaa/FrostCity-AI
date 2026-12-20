"""Read or compare local copies of 1.5.0, 1.5.1, 1.7.0 or 1.7.1 city saves. Prints selected historical state, never a gameplay command."""
import argparse
from collections import Counter
from contextlib import closing
from pathlib import Path
import hashlib
import json
import re
import sqlite3
import struct
import sys
import zlib

SIG = bytes.fromhex("c1832a9e22222222")


def number(buf, start):
    return struct.unpack_from("<i", buf, start)[0]


def unpack(data, pos):
    while pos < len(data):
        if not data.startswith(SIG, pos) or data[pos+16] != 3:
            raise ValueError("unexpected UE chunk")
        packed, size, packed2, size2 = struct.unpack_from("<4Q", data, pos+17)
        if packed != packed2 or size != size2 or size > 131072:
            raise ValueError("unexpected block size")
        pos += 49
        block = zlib.decompress(data[pos:pos+packed])
        if len(block) != size:
            raise ValueError("truncated block")
        yield block
        pos += packed


def fields(b, name):
    tag = b"\0" + struct.pack("<i", len(name)+1) + name.encode() + b"\0"
    return (m.start()+5 for m in re.finditer(re.escape(tag), b))


def city_maps(b, p, kind):
    # Empty maps have no asset path. Read the map and its two type tags first.
    pos = b.index(b"\0", p) + 1
    value_type = b"FloatProperty" if kind == "<f" else b"IntProperty"
    for name, arity in ((b"MapProperty", 2), (b"ObjectProperty", 0), (value_type, 0)):
        # A nonzero byte references a previously written type name.
        if b[pos] == 0:
            literal = struct.pack("<i", len(name)+1) + name + b"\0"
            if not b.startswith(literal, pos+1):
                raise ValueError("unexpected map type")
            pos += len(literal)
        if number(b, pos+1) != arity:
            raise ValueError("unexpected map type parameters")
        pos += 5
    size, flags, removed, n = struct.unpack_from("<iBii", b, pos)
    if n < 0 or n > 500 or size < 8 or flags or removed:
        raise ValueError("unrecognized map")
    start = pos+13
    row = {}
    for _ in range(n):
        length = number(b, start+4)
        end = start+8+length
        key = b[start+8:end-1].rsplit(b".",1)[-1]
        if number(b, start) or not b.startswith(b"/Game/", start+8) or not re.fullmatch(rb"DA_\w+",key) or b[end-1]:
            raise ValueError("unrecognized entry")
        row[key[3:].decode()] = round(struct.unpack_from(kind,b,end)[0], 4)
        start = end+4
    if start != pos+5+size or len(row) != n:
        raise ValueError("incomplete map")
    return row


def labour(b, p, q, row):
    row["freeWorkers"] = number(b,q+41)
    count = number(b,p+44)
    if p+48+20*count != q-5:
        raise ValueError("unknown workforce array")
    refs = {b[x+4:x+20] for x in range(p+48,q-5,20)}
    entries = {}
    for x in fields(b, "TotalWorkforce"):
        m = re.search(rb"\.PXWorkforceComponent_\d+\0(.{16})", b[x:x+820], re.S)
        if m and m[1] in refs:
            entries[m[1]] = number(b,x+41)
    # Negative component totals include idle workplaces. Only the holder gives actual spare labour.
    if len(entries)!=count:
        raise ValueError("unresolved labour components")
    row["positiveWorkforce"] = sum(v for v in entries.values() if v>0)


def cities(b, issues):
    rows, by_id = {}, {}
    for m in re.finditer(rb"PersistentLevel\.(\w+)\.PXCityComponent_\d+\0(.{16})", b, re.S):
        if m[1] not in rows:
            rows[m[1]] = by_id[m[2]] = dict(groups={}, cityKey=m[2].hex()[:8])
    for p in fields(b, "parentCity"):
        if b"\x05\0\0\0Size\0" not in b[p-48:p-20]:
            continue
        group = re.search(rb"\.(DA_\w+)$",b[p-180:p-46])
        city = by_id.get(b[p+25:p+41])
        if city is None or not group:
            issues.append("Unresolved population group")
            continue
        name = group[1].decode()
        city["groups"][name] = city["groups"].get(name, 0) + number(b,p-9)
    components = dict(CityType="City", NeedsFulfilled="Need", NeedsRequired="Need", Stock="Stockpile",
                      TargetSupply="Economy", TargetDemand="Economy", Workforces="Workforce",
                      CurrentStatistics="Statistic", TargetStatistics="Statistic",
                      CurrentTemperatureLevel="Temperature")
    for key, owner in components.items():
        suffix = owner + ("Component" if owner in ("Stockpile","Temperature","City") else "HolderComponent")
        for p in fields(b,key):
            m = re.search(rb"PersistentLevel\.(\w+)\.(\w+)_\d+\0",b[p:p+65536])
            if not m or m[1] not in rows or m[2].decode()!="PX"+suffix:
                continue
            try:
                if key=="Workforces":
                    q = b.index(b"TotalWorkforce\0",p,p+m.start())
                    labour(b,p,q,rows[m[1]])
                elif key in ("CurrentTemperatureLevel","CityType"):
                    value = re.search(rb"\.DA_(\w+)\0",b[p:p+245])
                    if value:
                        rows[m[1]][key] = value[1].decode()
                else:
                    rows[m[1]][key] = city_maps(b,p,"<f" if key=="CurrentStatistics" else "<i")
            except (IndexError, ValueError, struct.error):
                issues.append("Unresolved "+key)
    for row in rows.values():
        if row["groups"]:
            row["population"] = sum(row["groups"].values())
        if "NeedsRequired" in row and "NeedsFulfilled" in row:
            required, filled = row["NeedsRequired"], row["NeedsFulfilled"]
            row["needBalance"] = {k: filled[k] - required[k] for k in sorted(filled.keys() & required.keys())}
        missing = set(components).difference({"Workforces"}).union({"freeWorkers","population"}) - row.keys()
        if missing:
            issues.append(row["cityKey"]+" missing "+", ".join(sorted(missing)))
    if not rows:
        issues.append("No city could be decoded")
    return list(rows.values())


def active_quests(b):
    p = next(fields(b, "ActiveQuests"))
    start = b.index(b"ObjectProperty\0",p,p+90)+24
    count = number(b,start)
    if count < 0 or number(b,start-5) != count*20+4:
        raise ValueError("unknown quest layout")
    names = {m[2]:m[1].decode() for m in re.finditer(
        rb":PXQuestSubsystem_\d+\.(\w+)_C_\d+\0(.{16})",b,re.S)}
    return [names.get(b[q+4:q+20], "unresolved") for q in range(start+4,start+4+20*count,20)]


def research(b, scope):
    active = []
    for p in fields(scope, "OutcomeInProgress"):
        if scope[p+28:p+32] != bytes(4):
            continue
        outcome = re.match(rb"/Game/[^\0]*\.(\w+)\0",scope[p+36:p+512])
        if not outcome:
            continue
        row = dict(outcome=outcome[1].decode())
        active.append(row)
        guid = scope[p-21:p-5]
        if not any(guid) or b"Operation\0" not in scope[p-49:p-21]:
            continue
        for q in re.finditer(re.escape(guid), b):
            end = q.start()
            if not re.search(rb"\.PXOperationComponent_\d+\0$",b[end-54:end]):
                continue
            start = b.rfind(b"OperationTime\0",max(0,end-8192),end)
            if start>0:
                m = re.search(rb"Progress\0\0\x0e\0\0\0FloatProperty\0.{9}(.{4})",b[start:end],re.S)
                if m:
                    row["progress"] = round(struct.unpack("<f",m[1])[0],5)
    return active


def construction(b):
    for m in re.finditer(rb"EPXConstructionState::InProgress\0",b):
        p = m.end()
        pos = b.find(b"PersistentLevel.",p,p+8192)
        instance = re.match(rb"PersistentLevel\.(\w+_C)_\d+\.PXConstructionComponent_",b[pos:pos+240])
        yield instance[1].decode() if instance else "unresolved"


def death_summary(events):
    # Multiple groups can have identical counts at the same tick. Retain each row.
    weeks = {}
    for row in events:
        week = row["week"]
        group = weeks.setdefault(week, dict(week=week, entries=0, count=0))
        group["entries"] += 1
        group["count"] += row["count"]
    result = dict(entries=len(events), events=events, byWeek=list(weeks.values()))
    if events:
        result.update(firstTicks=events[0]["ticks"], lastTicks=events[-1]["ticks"],
                      sumCounts=sum(row["count"] for row in events))
    return result


def meter_log(b, saved_ticks):
    p, = fields(b, "Death Event Log")
    count = number(b, p+237)
    size = number(b, p+232)
    if (count < 0 or count > 100000 or b"F_S2F_DeathEvent\0" not in b[p:p+120]
            or size != (241+count*84 if count else 4) or p+237+size > len(b)):
        raise ValueError("unknown death log")
    events = []
    for i in range(count):
        # First row names TimeStamp and Count. Later rows reuse their name indexes.
        if i == 0:
            t = b.index(b"ScaledTicks\0", p+241, p+400)+38
            if b"TimeStamp_" not in b[p+241:t] or b"Count_" not in b[t:t+70]:
                raise ValueError("unknown event fields")
            n = t+70
        else:
            t = p+594+(i-1)*84
            n = t+16
        ticks, people = number(b, t), number(b, n)
        if (number(b, t-5) != 4 or number(b, n-5) != 4 or people <= 0
                or not 0 <= ticks <= saved_ticks or (events and ticks < events[-1]["ticks"])):
            raise ValueError("unknown death event")
        events.append(dict(ticks=ticks, week=ticks//1680, count=people))
    return death_summary(events)


def special_causes(b):
    p, = fields(b, "Special Cause Deaths")
    return city_maps(b, p, "<i")


def asset(b, p):
    size = number(b, p+4)
    end = p+8+size
    m = re.fullmatch(rb"/Game/[^\0]*/(\w+)\.\1\0", b[p+8:end])
    if number(b, p) or size <= 0 or end > len(b) or not m:
        raise ValueError("unknown asset")
    return m[1].decode(), end


def assets(b, p, pairs=False):
    # p is the property size, followed by flags, an optional removal count and the count.
    end = p+5+number(b, p)
    if end > len(b) or b[p+4] or (pairs and number(b, p+5)):
        raise ValueError("unexpected collection")
    q = p + (9 if pairs else 5)
    count = number(b, q)
    q += 4
    items = []
    for _ in range(count):
        key, q = asset(b, q)
        if pairs:
            value, q = asset(b, q)
            items.append((key, value))
        else:
            items.append(key)
    result = dict(items) if pairs else sorted(set(items))
    if q != end or len(result) != count:
        raise ValueError("incomplete or ambiguous collection")
    return result, end


def completed(b):
    p, = fields(b, "TopicsState")
    q = b.index(b"/Script/Frostpunk2\0", p, p+160)+23
    if b"PXResearchTopicState\0" not in b[p:q] or b[q+4] or number(b, q+5):
        raise ValueError("unexpected topics")
    end, count = q+5+number(b, q), number(b, q+9)
    q += 13
    outcomes = []
    for i in range(count):
        _, q = asset(b, q)
        # The first topic spells out the tags. Later entries use name indexes.
        if i == 0:
            q = b.index(b"ResearchedOutcomes\0", q, q+96)+47
            marker = b"\0\x05\0\0\0None\0"
        else:
            if not b.startswith(b"\x0c\x0d", q) or not b.startswith(b"\x0e\x0f\x01\0\0\0\x02\0\0\0\0", q+11):
                raise ValueError("unexpected topic tags")
            q += 22
            marker = b"\x10"
        row, q = assets(b, q)
        outcomes.extend(row)
        if not b.startswith(marker, q):
            raise ValueError("unexpected topic end")
        q += len(marker)
    if not count or q != end or len(set(outcomes)) != len(outcomes):
        raise ValueError("incomplete topic map")
    return sorted(outcomes)


def records(b, names):
    # A component's property stream ends with its own class, name and full path.
    pattern = rb"PersistentLevel\.(\w+)\.PX("+names+rb")Component_\d+\0(.{16})"
    for m in re.finditer(pattern, b, re.S):
        record = b[b.rfind(b"PersistentLevel.", 0, m.start()):m.start()]
        if b"/Script/Frostpunk2.PX"+m[2]+b"Component\0" in record:
            yield m[1], m[2], m[3], record


def player(b):
    p, = fields(b, "CurrentPlayerNation")
    if number(b, p+44) != 20 or number(b, p+49) != 1:
        raise ValueError("unknown player")
    parts = list(records(b, b"Nation|Research|Policy"))
    actor, = (owner for owner, kind, guid, _ in parts
              if kind == b"Nation" and guid == b[p+53:p+69])
    result = {}
    for owner, kind, _, data in parts:
        if owner == actor:
            if kind in result:
                raise ValueError("ambiguous player component")
            result[kind] = data
    return result


def policies(b):
    p, = fields(b, "ActivePolicies")
    if b"MapProperty\0" not in b[p:p+65] or b"ObjectProperty\0" not in b[p:p+65]:
        raise ValueError("unknown policies")
    return assets(b, p+65, pairs=True)[0]


def finished(b):
    states, units = {}, {}
    for owner, kind, _, data in records(b, b"District|Building|Construction"):
        if kind == b"Construction":
            state, = re.findall(rb"EPXConstructionState::(\w+)\0", data)
            if owner in states:
                raise ValueError("ambiguous construction")
            states[owner] = state
            continue
        district = kind == b"District"
        p, = fields(data, "DistrictType" if district else "Type")
        name, _ = asset(data, p+(42 if district else 15))
        q, = fields(data, kind.decode()+"Id")
        if owner in units or b"IntProperty\0" not in data[q:q+37]:
            raise ValueError("ambiguous unit")
        units[owner] = (kind, number(data, q+37), name)
    counts = {}
    for kind in ("District", "Building"):
        items = {idx: (name, states[owner]) for owner, (k, idx, name) in units.items()
                 if k == kind.encode()}
        if not items or len(items) != len(list(fields(b, kind+"Id"))):
            raise ValueError("incomplete inventory")
        total, underway = Counter(), Counter()
        for name, state in items.values():
            if state == b"Finished":
                total[name] += 1
            elif state == b"InProgress":
                underway[name] += 1
            else:
                raise ValueError("unknown construction state")
        counts["finished"+kind+"s"] = dict(sorted(total.items()))
        counts["unfinished"+kind+"s"] = dict(sorted(underway.items()))
    return counts


def frostland(b):
    states, links = Counter(), Counter()
    posts = set()
    for owner, kind, _, data in records(b, b"TerritoryExploration|Outpost"):
        if kind == b"TerritoryExploration":
            # InitialState on the territory definition can repeat a real state.
            state, = re.findall(rb"EPXTerritoryState::(\w+)\0", data)
            states[state.decode()] += 1
        else:
            posts.add(owner)
            p, = fields(data, "CurrentConnection")
            if data[p+28:p+48] == b"\x01"+bytes(19):
                continue
            link, _ = asset(data, p+28)
            q, = fields(data, "Type")
            name, _ = asset(data, q+34)
            links[name+"/"+link] += 1
    if not states or sum(states.values()) != len(list(fields(b, "InitialState"))):
        raise ValueError("incomplete territories")
    if not posts or len(posts) != len(list(fields(b, "CurrentConnection"))):
        raise ValueError("incomplete Frostland")
    return dict(territoryStates=dict(states), outpostConnections=dict(links))


def history(b, field, struct_name):
    p, = fields(b, field)
    q = b.index(struct_name+b"\0", p, p+160)+len(struct_name)+10
    end = q+5+number(b, q)
    if end > len(b) or b[q+4] or end < q+9:
        raise ValueError("unexpected history")
    return b[q:end]


def active_imprints(record):
    data = history(record, "Imprints", b"PXImprintState")
    if number(data, 5) or number(data, 9) < 0:
        raise ValueError("unknown imprint map")
    pos, result = 13, []
    for i in range(number(data, 9)):
        name, pos = asset(data, pos)
        # The first state spells out Active, IndicateUpcomingStateChange and
        # Progress. Later states reuse all three property and type names.
        if not i:
            active = bool_field(data[pos:pos+129], "Active")
            pos += 129
        else:
            if (data[pos+2:pos+10] != bytes(8) or data[pos+10] not in (0, 16)
                    or data[pos+1] != data[pos+12] or number(data, pos+28) != 4):
                raise ValueError("unknown imprint flags")
            active = bool(data[pos+10])
            pos += 38
        if active:
            result.append(name)
    if pos != len(data):
        raise ValueError("incomplete imprint map")
    return sorted(result)


def community_names(b, imprints=None):
    names = {}
    for _, _, guid, record in records(b, b"Community"):
        p, = fields(record, "Type")
        names[guid] = asset(record, p+34)[0]
        if imprints is not None:
            try:
                imprints[names[guid]] = active_imprints(record)
            except (ValueError, IndexError, struct.error):
                pass  # Omit this list rather than claim there were no active imprints.
    return names


def community_actions(b):
    names = community_names(b)
    data = history(b, "ExecutionHistory", b"PXCommunityActionWithCommunity")
    # Tag names can be literal on first use or references to earlier names.
    rows, p = [], 9
    for i in range(number(data, 5)):
        literal = data.startswith(b"\0\x07\0\0\0Action\0", p)
        action, q = asset(data, p+(41 if literal else 11))
        if literal:
            guid = data[q+29:q+45]
            t = data.index(b"ScaledTicks\0", q, q+150)+38
            p = t+15
        else:
            guid = data[q+15:q+31]
            t = q+(81 if data.startswith(b"\0\x0e\0\0\0ExecutionTime\0", q+31) else 63)
            p = t+6
        if number(data, t-5) != 4:
            raise ValueError("unknown action time")
        rows.append(dict(ticks=number(data, t), action=action, community=names.get(guid)))
    if p != len(data):
        raise ValueError("incomplete action history")
    return rows


def votes(b):
    data = history(b, "VotingHistory", b"PXVotingHistoryItem")
    result = []
    for i, m in enumerate(re.finditer(rb"/Game/", data)):
        start = m.start()
        policy, q = asset(data, start-8)
        t = start-(50 if data[start-30:start-18] == b"\0\x07\0\0\0Policy\0" else 39)
        if i == 0 and (t != 55 or not data.startswith(b"\0\x07\0\0\0Passed\0", q)):
            raise ValueError("unknown voting layout")
        flag = data[q+(21 if i == 0 else 10)]
        p = q+(66 if i == 0 else 43)
        if flag not in (0, 16) or any(number(data, j-5) != 4 for j in (t, p, p+15, p+30)):
            raise ValueError("unknown vote")
        result.append(dict(ticks=number(data, t), policy=policy, passed=bool(flag),
                           aye=number(data, p), nay=number(data, p+15), other=number(data, p+30)))
    if len(result) != number(data, 5):
        raise ValueError("incomplete voting history")
    return result


class Checkpoint(dict):
    """Keep representative identities in memory for pairing, outside the JSON report."""
    representatives = None
    vote_issue = "The saved council session could not be identified."


def bool_field(data, name):
    p, = fields(data, name)
    q = p+len(name)+1
    # BoolProperty may be a literal type name or a one-byte reference.
    if data[q] == 0:
        if not data.startswith(b"\0\r\0\0\0BoolProperty\0", q):
            raise ValueError("unknown boolean type")
        q += 17
    if data[q+9] not in (0, 16):
        raise ValueError("unknown boolean flags")
    return bool(data[q+9])


def vote_observation(b, p):
    end = p+62+number(b, p+57)
    details = b[p+62:end]
    attitude, = re.findall(rb"EPXVoteAttitude::(\w+)\0", details)
    t, = fields(details, "ResultTooltip")
    text = details[t+41:t+41+number(details, t+36)]
    # Empty FText differs from an unreadable key. Never export the text itself.
    key = None
    if text != bytes(4)+b"\xff"+bytes(4):
        m = re.match(rb"\0{5}\x01\0{4}\x21\0{3}([0-9A-Fa-f]{32})\0", text)
        if not m:
            raise ValueError("unknown result tooltip")
        key = m[1].decode()
    # AyeChance and SeatScore belong to the representative, outside the details.
    if not b.startswith(b"\0\x0a\0\0\0AyeChance\0", end) or number(b, end+38) != 4:
        raise ValueError("unknown chance field")
    chance, = struct.unpack_from("<f", b, end+43)
    if not 0 <= chance <= 1:
        raise ValueError("unknown chance scale")
    if not b.startswith(b"\0\x0a\0\0\0SeatScore\0", end+47) or number(b, end+67) != 4:
        raise ValueError("unknown seat score field")
    return key, attitude.decode(), bool_field(details, "CanNegotiate"), chance, number(b, end+72)


def representatives(b, observations=None, imprints=None):
    names = community_names(b, imprints)
    seats = {}
    for p in fields(b, "voteResult"):
        if not b.startswith(b"Community\0", p-64):
            raise ValueError("unknown representative layout")
        community = names.get(b[p-21:p-5])
        result = re.match(rb"EPXVoteResult::(\w+)\0", b[p+116:p+180])
        seed = number(b, b.index(b"MeshesData\0", p)-9)
        q = b.index(b"VoteResultDetails\0", p)
        voted = b[b.index(b"Voted\0", q)+15]
        t = b.index(b"LastTimeGenerated\0", q)
        born = number(b, b.index(b"ScaledTicks\0", t)+22)
        obj = re.search(rb"PXRepresentative_(\d+)\0", b[t:t+512])
        if not result or not obj or voted not in (0, 16):
            raise ValueError("unknown representative fields")
        key = (community, obj[1], seed, born)
        if key in seats:
            raise ValueError("duplicate representative")
        seats[key] = (result[1].decode().lower(), bool(voted))
        if observations is not None:
            try:
                observations[key] = vote_observation(b, q)
            except (ValueError, IndexError, struct.error):
                pass  # Count missing details separately. The recorded vote is still usable.
    return seats


def council_session(b):
    p, = fields(b, "VotingHistory")
    return b[b.rindex(b"currentPhase\0", 0, p):p]


def session_agenda(session):
    # The enum EPXSessionPhase::Agenda can also contain the string "Agenda".
    p, = fields(session, "Agenda")
    return assets(session, p+22, pairs=True)[0]


def session_info(b, session):
    phase, = re.findall(rb"EPXSessionPhase::(\w+)\0", session)
    result = dict(phase=phase.decode(), finished=bool_field(session, "HasFinishedVote"),
                  agenda=session_agenda(session))
    try:
        info = session[session.index(b"CurrentSessionInfo\0"):session.index(b"NextSessionInfo\0")]
        p, = fields(info, "RequestedByCommunity")
        guid = info[p+35:p+51]
        q, = fields(info, "RequestedPolicy")
        policy = None if info[q+26:q+46] == b"\x01"+bytes(19) else asset(info, q+26)[0]
        requester = community_names(b).get(guid, "unresolved") if any(guid) else None
        result.update(requested=bool_field(info, "Requested"), forced=bool_field(info, "Forced"),
                      requestedByCommunity=requester, requestedPolicy=policy)
    except (ValueError, IndexError, struct.error):
        result["requestIssue"] = "Could not read the current session request."
    return result


def session_issue(session, vote):
    if not bool_field(session, "HasFinishedVote"):
        return "The council has no finished vote for this session."
    if list(session_agenda(session).values()) != [vote["policy"]]:
        return "The council agenda no longer matches the last vote."
    for field, key in ((b"AyeCount", "aye"), (b"NayCount", "nay"), (b"HesitateCount", "other")):
        if number(session, session.index(field+b"\0")+len(field)+11) != vote[key]:
            return "The council counts differ from the last recorded vote."
    return None


def latest_vote(before, after, vote, retained=None):
    totals = {k: vote[k] for k in ("aye", "nay", "other")}
    size = sum(totals.values())
    result = dict(vote, status="unavailable", byCommunity=[], unknown=size, unassigned=totals)
    issue = getattr(after, "vote_issue", Checkpoint.vote_issue)
    if issue:
        return dict(result, reason=issue)
    seats = after.representatives
    if not seats or len(seats) != size:
        return dict(result, reason="The representative list does not match the vote size.")
    # Only a pre-vote copy on the ballot tick can identify the groups of replaced members.
    original = getattr(before, "representatives", None) if before and before["ticks"] == vote["ticks"] else None
    roster = original if original and len(original) == size else seats
    # Some complete saves retain explicit results with Voted unset. Require every
    # result to reconcile in that case. Never substitute Attitude or AyeChance.
    explicit = Counter(choice for choice, _ in seats.values())
    complete = explicit == Counter(totals) and all(key[-1] <= vote["ticks"] for key in seats)
    remaining = totals.copy()
    groups = {}
    for key in roster:
        community, _, _, born = key
        if not community or born > vote["ticks"]:
            continue
        row = groups.setdefault(community, dict(community=community, aye=0, nay=0, other=0, unknown=0))
        choice, voted = seats.get(key, (None, False))
        if choice not in totals or not (voted or complete):
            row["unknown"] += 1
            continue
        row[choice] += 1
        remaining[choice] -= 1
        if retained is not None:
            retained[key] = choice
    if min(remaining.values()) < 0:
        return dict(result, reason="The representative votes exceed a recorded count.")
    unknown = sum(remaining.values())
    if unknown == size:
        return dict(result, reason="No retained vote could be linked to its community.")
    result.update(status="partial" if unknown else "complete", unknown=unknown,
                  unassigned=remaining, byCommunity=[groups[k] for k in sorted(groups)])
    if unknown:
        result["reason"] = "Some original representatives, results or community identities are missing."
    return result


def saved_choices(b, report, ballot=False):
    for key, fn in (("communityActions", community_actions), ("votingHistory", votes)):
        try:
            rows = fn(b)
            times = [row["ticks"] for row in rows]
            if times != sorted(times) or (times and not 0 <= times[0] <= times[-1] <= report["ticks"]):
                raise ValueError("unknown timeline")
            report[key] = rows
        except (ValueError, IndexError, struct.error):
            report["issues"].append("Unresolved "+key)
    try:
        report.observations = {} if ballot else None
        report.imprints = {} if ballot else None
        report.representatives = representatives(b, report.observations, report.imprints)
        session = council_session(b)
        if report.get("votingHistory"):
            report.vote_issue = session_issue(session, report["votingHistory"][-1])
        if ballot:
            report.session = session_info(b, session)
    except (ValueError, IndexError, struct.error):
        if report.representatives is None:
            report.vote_issue = "The representative records could not be read."
    try:
        parts = player(b)
    except (ValueError, struct.error):
        parts = {}
        report["issues"].append("Unresolved player nation")
    for key, kind, fn in (("activePolicies", b"Policy", policies),
                          ("researchedOutcomes", b"Research", completed)):
        try:
            report[key] = fn(parts[kind])
        except (KeyError, ValueError, IndexError, struct.error):
            report["issues"].append("Unresolved "+key)
    try:
        if len(report["cities"]) != 1:
            raise ValueError("city count")
        report.update(finished(b))
    except (KeyError, ValueError, IndexError, struct.error):
        report["issues"].append("Unresolved single-city inventory")
    try:
        report.update(frostland(b))
    except (ValueError, IndexError, struct.error):
        report["issues"].append("Unresolved Frostland")
    challenges = list(fields(b, "CurrentChallenges"))
    if challenges:
        try:
            p, = challenges
            report["currentChallenges"] = assets(b, p+46)[0]
        except (ValueError, IndexError, struct.error):
            report["issues"].append("Unresolved currentChallenges")
    if b"Research" in parts:
        report["researchInProgress"] = research(b, parts[b"Research"])
    else:
        report["issues"].append("Unresolved researchInProgress")


def dlc_names(header, key):
    """Decode a name array only if each entry is an explicit identifier."""
    p, = fields(header, key)
    tag = b"NameProperty\0" + bytes(4)
    q = header.index(tag, p, p+75) + len(tag)
    end = q+5+number(header, q)
    if header[q+4] or end > len(header) or end < q+9:
        raise ValueError("unknown DLC array")
    n = number(header, q+5)
    q += 9
    names = []
    for _ in range(n):
        length = number(header, q+1)
        value = header[q+5:q+5+length]
        if header[q] or not re.fullmatch(rb"[\w.-]+\0", value):
            raise ValueError("unknown DLC ID")
        names.append(value[:-1].decode())
        q += 5+length
    if q != end or len(names) != n:
        raise ValueError("incomplete DLC list")
    return names


def read_copy(file, *, ballot=False):
    data = file.read_bytes()
    pos = data.index(SIG)
    length = number(data,4)
    header = data[8+max(length,-2*length):pos]
    version = re.search(rb"\x06\0\0\0(1\.[57]\.[01])\0", header[:220])
    if not version:
        raise ValueError("Unsupported save version. Saved state unknown.")
    b = b"".join(unpack(data,pos))
    report = Checkpoint(key=hashlib.sha256(data[pos:]).hexdigest()[:10], version=version[1].decode(),
                        week=number(header,header.index(b"CreatedOnWeek\0")+40), issues=[])
    for name, field in (("enabledDlc", "EnabledDLC"), ("requiredDlcIds", "RequiredDlcIds")):
        try:
            report[name] = dlc_names(header, field)
        except (ValueError, IndexError, struct.error):
            report["issues"].append("Unresolved "+name)
    for name, pattern in dict(type=rb"EPXSaveType::(\w+)\0", startup=rb"/DA_(\w+StartupConfig)[.\0]").items():
        m = re.search(pattern,header)
        if m:
            report[name] = m[1].decode()
    ident = re.search(rb"PlaythroughUID\0.{10}Guid\0.{9}/Script/CoreUObject\0\0\0\0\0\x10\0\0\0\x08(.{16})", header, re.S)
    if ident and any(ident[1]):
        report["playthrough"] = ident[1].hex()
    else:
        report["issues"].append("Unresolved playthrough")
    p = b.index(b"currentGameTime\0")
    report["ticks"] = number(b,b.index(b"ScaledTicks\0",p,p+256)+38)
    report["cities"] = cities(b,report["issues"])
    report["constructionInProgress"] = list(construction(b))
    saved_choices(b, report, ballot)
    for key, fn in (("activeQuestIds", active_quests), ("specialCauseDeaths", special_causes),
                    ("deathEventLog", lambda data: meter_log(data, report["ticks"]))):
        try:
            report[key] = fn(b)
        except (ValueError, IndexError, StopIteration, struct.error):
            report["issues"].append("Unresolved "+key)
    return report


def compare(before, after):
    def summary(r):
        keys = ("version", "playthrough", "key", "week", "ticks", "startup", "type", "enabledDlc",
                "requiredDlcIds", "researchInProgress", "constructionInProgress", "specialCauseDeaths", "issues")
        result = {k: r[k] for k in keys if k in r}
        if "deathEventLog" in r:
            result["deathEventLog"] = {k: v for k, v in r["deathEventLog"].items()
                                       if k not in ("events", "byWeek")}
        return result

    result = dict(before=summary(before), after=summary(after))
    if not before.get("playthrough") or not after.get("playthrough"):
        return dict(result, status="unknownPlaythrough")
    if before["playthrough"] != after["playthrough"]:
        return dict(result, status="differentPlaythrough")
    if (before["version"], after["version"]) == ("1.7.0", "1.7.1"):
        result["versionWarning"] = ("1.7.0 to 1.7.1. Compare shared readings only. "
                                    "Loading or patch changes can also affect the values.")
    elif before["version"] != after["version"]:
        return dict(result, status="differentVersion")
    if before["key"] == after["key"]:
        return dict(result, status="sameBody")
    if before["ticks"] > after["ticks"]:
        return dict(result, status="reversedTicks")

    changes, skipped = {}, []
    for key in ("communityActions", "votingHistory", "deathEventLog"):
        if key not in before or key not in after:
            skipped.append(key)
            continue
        a, b = before[key], after[key]
        if key == "deathEventLog":
            a, b = a["events"], b["events"]
        # A vanished community may lose its name. Compare the other retained fields.
        conflict = any(x[k] != y[k] for x, y in zip(a, b) for k in x
                       if x[k] is not None and y[k] is not None)
        if conflict or len(a) > len(b) or any(row["ticks"] < before["ticks"] for row in b[len(a):]):
            return dict(result, status="historyMismatch", history=key)
        added = b[len(a):]
        if key != "deathEventLog":
            changes[key] = added
            if key == "votingHistory" and added:
                changes["latestVote"] = latest_vote(before, after, added[-1])
        elif before["ticks"] == after["ticks"]:
            skipped.append(key)
        else:
            start, end = before["ticks"], after["ticks"]
            changes[key] = dict(afterTicks=start, throughTicks=end,
                                **death_summary([row for row in added if row["ticks"] > start]))
            boundary = [row for row in added if row["ticks"] == start]
            if boundary:
                changes[key]["atStartTick"] = boundary
    for key in ("activeQuestIds", "currentChallenges", "researchedOutcomes"):
        if key not in before or key not in after or "unresolved" in before[key] + after[key]:
            skipped.append(key)
            continue
        a, b = Counter(before[key]), Counter(after[key])
        changes[key] = dict(added=sorted((b-a).elements()), removed=sorted((a-b).elements()))
    for key in ("finishedDistricts", "finishedBuildings", "unfinishedDistricts", "unfinishedBuildings", "activePolicies",
                "territoryStates", "outpostConnections"):
        if key not in before or key not in after:
            skipped.append(key)
            continue
        a, b = before[key], after[key]
        names = a.keys() | b.keys()
        if key == "activePolicies":
            skipped.extend("activePolicies."+k for k in sorted(a.keys() ^ b.keys()))
            names = a.keys() & b.keys()
        changes[key] = {k: [a.get(k, 0), b.get(k, 0)] for k in sorted(names) if a.get(k) != b.get(k)}
    if len(before["cities"]) == len(after["cities"]) == 1:
        a, b = before["cities"][0], after["cities"][0]
        if a.get("CityType") and a["CityType"] == b.get("CityType"):
            city = changes["city"] = {}
            partial = "Unresolved population group" in before["issues"] + after["issues"]
            for name in ("population", "groups", "freeWorkers", "Stock", "NeedsRequired", "NeedsFulfilled",
                         "needBalance", "TargetSupply", "TargetDemand", "CurrentStatistics", "TargetStatistics",
                         "CurrentTemperatureLevel"):
                if partial and name in ("groups", "population"):
                    skipped.append(name)
                elif name not in a or name not in b:
                    skipped.append(name)
                elif isinstance(a[name], dict):
                    x, y = a[name], b[name]
                    skipped.extend(name+"."+k for k in sorted(x.keys() ^ y.keys()))
                    for k in sorted(x.keys() & y.keys()):
                        if x[k] != y[k]:
                            city[name+"."+k] = [x[k], y[k]]
                elif a[name] != b[name]:
                    city[name] = [a[name], b[name]]
    if "city" not in changes:
        skipped.append("city")
    status = "sameTick" if before["ticks"] == after["ticks"] else "compared"
    return dict(result, status=status, elapsedTicks=after["ticks"]-before["ticks"], changes=changes, skipped=skipped)


def ballot_observations(after, retained, groups):
    def votes_for(count):
        return dict(seats=count.total(), actual={k: count[k] for k in ("aye", "nay", "other", "unknown")})

    counts, chances = {}, {}
    for identity, choice in retained.items():
        name = identity[0]
        if identity not in after.observations:
            group = groups[name]
            group["unreadableDetails"] = group.get("unreadableDetails", 0)+1
            continue
        signature = name, after.observations[identity], after.representatives[identity][1]
        counts.setdefault(signature, Counter())[choice] += 1
    for (name, (key, attitude, can, chance, score), voted), count in counts.items():
        groups[name]["observed"].append(dict(
            resultTooltipKey=key, attitude=attitude, canNegotiate=can, ayeChance=chance, seatScore=score,
            savedVoted=voted, **votes_for(count)))
        chances.setdefault(chance, Counter()).update(count)
    return [dict(ayeChance=c, **votes_for(chances[c])) for c in sorted(chances, reverse=True)]


def ballot_report(before, after, community):
    """Use only retained, reconciled votes for the Catalog ballot comparison."""
    if not hasattr(after, "session"):
        raise ValueError("Could not identify the saved council session")
    out = dict(after.session, snapshotTicks=after["ticks"], ticks=None, current=None, currentSource=None)
    if before:
        pair = compare(before, after)
        if pair["status"] not in ("compared", "sameTick"):
            raise ValueError("Cannot pair ballot saves: "+pair["status"])
        added = pair["changes"].get("votingHistory")
        out["newVotes"] = len(added) if added is not None else None
        out["earlierTicks"] = before["ticks"]
    if len(out["agenda"]) == 1:
        (law, proposed), = out["agenda"].items()
        active = after.get("activePolicies", {}).get(law)
        out.update(law=law, proposed=proposed, activeAtSave=active)
        # A successful vote can already have changed the active policy.
        if not out["finished"]:
            out.update(current=active, currentSource="sessionSave" if active else None)
        elif out.get("newVotes") == 1:
            policy = before.get("activePolicies", {}).get(law)
            out.update(current=policy, currentSource="earlierSave" if policy else None)

    seats = after.representatives
    groups = {name: dict(community=name, seatsAtSave=n, observed=[])
              for name, n in Counter(k[0] for k in seats if k[0]).items()}
    if not out["finished"]:
        # During negotiations even explicit results and tooltip keys can belong to the last vote.
        out.update(status="unfinished", reason="Check the negotiation panel for the current forecast.")
    elif not after.get("votingHistory") or after.vote_issue:
        out.update(status="unavailable", reason=after.vote_issue)
    else:
        vote = after["votingHistory"][-1]
        retained = {}
        source = before if out.get("newVotes") == 1 else None
        tally = latest_vote(source, after, vote, retained)
        out.update(ticks=vote["ticks"], status=tally["status"])
        out["council"] = {k: v for k, v in tally.items() if k not in ("byCommunity", "status")}
        if tally["status"] != "unavailable":
            for row in tally["byCommunity"]:
                name = row["community"]
                group = groups.setdefault(name, dict(community=name, seatsAtSave=0, observed=[]))
                group["actual"] = {k: row[k] for k in ("aye", "nay", "other", "unknown")}
            later = Counter(k[0] for k in seats if k[-1] > vote["ticks"])
            for name, group in groups.items():
                group["generatedAfterVote"] = later[name]
            out["council"]["byAyeChance"] = ballot_observations(after, retained, groups)
    for name, group in groups.items():
        if name in after.imprints:
            group["activeImprints"] = after.imprints[name]
        if before and before.imprints and name in before.imprints:
            group["earlierActiveImprints"] = before.imprints[name]
    if community == "*":
        return dict(out, byCommunity=[groups[k] for k in sorted(groups)])
    if community not in groups:
        raise ValueError("No matching community. Use --ballot without an ID to list groups.")
    return dict(out, **groups[community])


def fact_names(file):
    """Read only unique titles from a local Catalog facts database."""
    uri = Path(file).resolve().as_uri() + "?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True)) as db:
            rows = db.execute("""
                SELECT kind, id, name FROM cards WHERE kind IN ('community', 'policy')
                GROUP BY kind, id HAVING count(*) = 1 AND trim(name) <> ''
                    AND name <> id AND name NOT LIKE '%{%'
            """)
            return {(kind, key): name for kind, key, name in rows}
    except sqlite3.Error as exc:
        raise argparse.ArgumentTypeError(f"Cannot read Catalog facts database: {exc}") from exc


def add_fact_names(data, names):
    """Annotate output only after comparing the original saved IDs."""
    def label(row, kind):
        if title := names.get((kind, row.get(kind))):
            row[kind + "Name"] = title

    for row in data.get("communityActions", []):
        label(row, "community")
    for vote in data.get("votingHistory", []):
        label(vote, "policy")
    if latest := data.get("latestVote"):
        label(latest, "policy")
        for row in latest["byCommunity"]:
            label(row, "community")
    if "agenda" in data:
        for row in data.get("byCommunity", [data]):
            label(row, "community")
        if title := names.get(("community", data.get("requestedByCommunity"))):
            data["requestedByCommunityName"] = title
        for key in ("current", "proposed", "activeAtSave", "requestedPolicy"):
            if title := names.get(("policy", data.get(key))):
                data[key+"Name"] = title


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("copy", type=Path)
    parser.add_argument("after", nargs="?", type=Path, help="second copy from the same playthrough")
    parser.add_argument("--facts", type=fact_names, metavar="DB", help="add policy and community names from Catalog")
    parser.add_argument("--ballot", nargs="?", const="*", metavar="COMMUNITY",
                        help="inspect council observations, optionally export one community for Catalog")
    args = parser.parse_args()
    try:
        if args.ballot is not None:
            before = read_copy(args.copy, ballot=True) if args.after else None
            report = ballot_report(before, read_copy(args.after or args.copy, ballot=True), args.ballot)
        elif args.after:
            report = compare(read_copy(args.copy), read_copy(args.after))
        else:
            report = read_copy(args.copy)
        if args.facts:
            add_fact_names(report.get("changes", report), args.facts)
            sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps(report, indent=2, allow_nan=False, ensure_ascii=not args.facts))
    except (OSError, ValueError, IndexError, zlib.error, struct.error) as exc:
        parser.error(str(exc))
