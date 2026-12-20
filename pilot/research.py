"""Read the player nation's research operation and modifier entries from a local save copy."""
import argparse
import json
from pathlib import Path
import re
import struct
import zlib

from checkpoint import SIG, fields, number, player, records, unpack


def scalar(data, name):
    # Either a literal FloatProperty or a local type reference.
    p = data.index(name+b"\0")+len(name)+1
    p += 19 if data[p] == 0 and data[p+5:p+19] == b"FloatProperty\0" else 1
    if number(data, p+4) != 4:
        raise ValueError("unrecognized float")
    return struct.unpack_from("<f", data, p+9)[0]


def path(ref):
    package, _, name = ref.partition(b".")
    if not package.startswith(b"/Game/") or package.split(b"/")[-1] != name.split(b":")[0]:
        raise ValueError("unrecognized object path")
    return "Frostpunk2/Content/" + package[6:].decode() + ".uasset"


def operation(b, scope):
    p, = fields(scope, "OutcomeInProgress")
    if number(scope, p+28) != 0:
        raise ValueError("unrecognized outcome")
    outcome = scope[p+36:scope.index(b"\0", p+36)]
    # The topic link next to the operation is distinct from previously completed outcomes.
    ref = scope[scope.rindex(b"/Game/", 0, p):p-110]
    if b"Operation\0" not in scope[p-49:p-21] or scope[p-110] or not outcome:
        raise ValueError("no recognized research operation")
    guid = scope[p-21:p-5]
    if not any(guid):
        raise ValueError("no current operation")
    end, = (m.start() for m in re.finditer(re.escape(guid), b)
            if re.search(rb"\.PXOperationComponent_\d+\0$", b[m.start()-54:m.start()]))
    o = b[b.rindex(b"OperationTime\0", b.rindex(b"PersistentLevel.", 0, end-110), end):end]
    elapsed = number(o, o.index(b"ScaledTicks\0")+38)
    duration = number(o, o.index(b"Duration\0\x02")+40)
    scale = scalar(o, b"ProgressScale")
    progress = scalar(o, b"Progress")
    if duration <= 0 or not 0 <= progress <= 1 or not scale > 0:
        raise ValueError("unexpected operation layout")
    return dict(topic=path(ref), outcome=path(outcome), progress=progress, baseTicks=duration,
                progressScale=scale, operationTicks=elapsed, speed=1/scale,
                weeksLeftAtSavedRate=(1-progress)*duration*scale/1680)


def actor_workforce(b, actor):
    i, = (m.start() for m in re.finditer(re.escape(actor), b)
          if re.search(rb"\.PXWorkforceComponent_\d+\0.{16}$", b[m.start()-64:m.start()], re.S))
    w = b[b.rindex(b"PersistentLevel.", 0, i-110):i]
    return dict(total=number(w, w.index(b"TotalWorkforce\0")+41),
                base=number(w, w.index(b"BaseWorkforce\0")+24))


def source_workforce(b, counter):
    # Local custom sources point back to their building via PXModifierSourceComponent.
    if len(counter) != 8+36*number(counter, 4):
        return
    for p in range(8, len(counter), 36):
        guid = counter[p+15:p+31]
        if not any(guid) or number(counter, p+11) != 1:
            continue
        link = rb"Source\0\0\x0f\0\0\0ObjectProperty\0.{13}" + re.escape(guid)
        for m in re.finditer(link, b, re.S):
            actor = re.search(rb"\.PXModifierSourceComponent_\d+\0.{16}(.{16})", b[m.end():m.end()+500], re.S)
            if actor:
                yield actor_workforce(b, actor[1])


def workforce(b, nation, source):
    # Bind the curve controller to this nation, then follow each target actor to its own workforce.
    key = source.split(b":")[0]+b"\0\0\x15\0\0\0CurrentModifierValue\0"
    p, = (m.start() for m in re.finditer(re.escape(key), b)
          if nation in b[b.rfind(b"HolderContext\0", 0, m.start()):m.start()])
    c = b[b.rindex(b"TargetActors\0", 0, p):p]
    end = c.index(b"AppliedModifiers\0")-5
    start = c.index(b"SetProperty\0")+26
    if number(c, start) or number(c, start+4)*20 != end-start-8:
        raise ValueError("unknown target set")
    return [actor_workforce(b, c[a+4:a+20]) for a in range(start+8, end, 20)]


def modifiers(b, scope):
    owner = scope.split(b"\0", 1)[0].split(b".")[-1]
    d, = (data for actor, _, _, data in records(b, b"ModifierEffect") if actor == owner)
    root = d.index(b"/Script/Frostpunk2.PXResearchTimeModifierEffect\0")
    start = d.index(b"PXModifierEffectEntry\0", root, root+180)+36
    v = d[start:start+number(d, start-5)]
    nation, = fields(b, "CurrentPlayerNation")
    result, q = [], 8
    for i in range(number(v, 4)):
        pointer = number(v, q)
        if pointer == 1:
            guid, q = v[q+4:q+20], q+20
            pos, = (m.start() for m in re.finditer(re.escape(guid), b)
                    if re.search(rb"\.PXResearchTimeModifierEffect_\d+\0$", b[m.start()-70:m.start()]))
            row = dict(dynamicValue=scalar(b[b.rindex(b"SpeedMultiplierChange\0", pos-2048, pos):pos],
                                           b"SpeedMultiplierChange"))
        elif pointer == 0:
            end = q+8+number(v, q+4)
            ref, q = v[q+8:end-1], end
            row = dict(effect=path(ref), object=ref.split(b".", 1)[1].replace(b":", b".").decode())
        else:
            raise ValueError("unknown research effect reference")
        # Type and property names are interned after the first entry.
        if not i:
            count = v.index(b"TotalCount\0", q, q+24)+37
            size = v.index(b"PXModifierSource\0", count, count+80)+31
        else:
            count, size = q+11, q+41
        row["count"] = number(v, count)
        q = size+5+number(v, size)+1
        counter = v[size+5:q-1]
        sources = re.findall(rb"/Game/[^\0]+", counter)
        row["sources"] = [path(x) for x in sources]
        try:
            if pointer and len(sources) == 1:
                row["binding"] = path(sources[0])
                row["workforce"] = workforce(b, b[nation+53:nation+69], sources[0])
            elif not sources:
                row["sourceWorkforce"] = list(source_workforce(b, counter))
        except (ValueError, struct.error):
            pass  # Workforce does not apply to all sources and controllers.
        result.append(row)
    if number(v, 0) or q != len(v) or any(r["count"] <= 0 for r in result):
        raise ValueError("incomplete modifier map")
    return result


def read_copy(file):
    data = file.read_bytes()
    start = data.index(SIG)
    play = re.search(rb"PlaythroughUID\0.{10}Guid\0.{9}/Script/CoreUObject\0\0\0\0\0\x10\0\0\0\x08(.{16})",
                     data[:start], re.S)
    b = b"".join(unpack(data, start))
    scope = player(b)[b"Research"]
    p = b.index(b"currentGameTime\0")
    result = dict(ticks=number(b, b.index(b"ScaledTicks\0", p, p+256)+38), issues=[])
    for key, fn in (("operation", operation), ("entries", modifiers)):
        try:
            result[key] = fn(b, scope)
        except (ValueError, IndexError, struct.error):
            result["issues"].append("No recognized research "+key)
    return result, play[1] if play else None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("copy", type=Path)
    parser.add_argument("after", nargs="?", type=Path)
    args = parser.parse_args()
    try:
        saved, play = read_copy(args.copy)
        report = dict(saved=saved)
        if args.after:
            after, other = read_copy(args.after)
            if not play or not any(play) or play != other or after["ticks"] <= saved["ticks"]:
                parser.error("Expected a later copy of the same playthrough")
            report["after"] = after
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, KeyError, IndexError, ValueError, struct.error, zlib.error) as exc:
        parser.error(str(exc))
