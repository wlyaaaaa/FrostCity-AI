"""Decision support for the pilot. No input, I/O or scheduling.

Call assess(snapshot, previous_snapshot_or_empty_dict) on successive observations
of the same game, then brief(snapshot) for the decision view. For full readings,
item refs and action eligibility inspect the underlying sections. The monitor
owns freshness, latching and history. Announce edge events once on observation,
other ids on first appearance, reappearance or escalation. A missing observation
never proves resolution. Disappearance never proves completion.

Severity bands are attention heuristics, not game rules or death predictions.
Stock and its change per period, supply and demand, and actual need coverage
are distinct readings. A falling stock alone never establishes a shortage.
reserveDaysAtLastChange assumes an unchanged net draw at the reported update
interval, with no phase correction. The observed 1.7 clock uses 1,680 ticks
per week. Check ambiguous queue exits against the current panel and output.
"""

from hashlib import blake2s
import re


def _map(value):
    return value if isinstance(value, dict) else {}


def _rows(value):
    return value if isinstance(value, list) else []


def _by(rows, key="ref"):
    return {r[key]: r for r in _rows(rows) if r.get(key) is not None}


def _pick(row, keys):
    return {k: row[k] for k in keys.split() if row.get(k) is not None}


def _num(n):
    return type(n) in (int, float)


def _risk(city):
    """Use raw values at native breakpoints. A target describes direction, not current danger."""
    result = {}
    for name in ("Cold", "Hunger", "Crime", "Squalor", "Sickliness"):
        n = city.get("current", {}).get(name)
        t = city.get("target", {}).get(name)
        if not _num(n):
            continue
        stage = sum(n >= k for k in (10, 30, 50, 80))
        data = dict(current=n, target=t, stage=stage)
        if _num(t):
            data["towardTarget"] = "rising" if t > n else "falling" if t < n else "steady"
        if name in ("Hunger", "Crime"):
            data["directDeathBand"] = stage >= 2
        result[name] = data
    return result


def _key(value):
    # Short, stable within a run even when a TArray changes order.
    s = str(value)
    return blake2s(s.encode(), digest_size=8).hexdigest() if "/" in s else s


def _tag(row):
    return row.get("name") or row.get("label") or row.get("target") or row.get(
        "type") or row.get("class") or row.get("id") or _key(row.get("ref", "?"))


def _event(key, summary, severity="act", *, edge=False, **facts):
    event = dict(id=key, summary=summary, severity=severity, **facts)
    if edge:
        event["edge"] = True
    return event


def _changed(old, new, fields):
    return [k for k in fields.split() if old.get(k) is not None
            and new.get(k) is not None and old[k] != new[k]]


def _resources(row, res):
    resources = {}
    for alias, item in _map(row.get("stock")).items():
        name = item.get("resourceId", alias)
        if res and not item.get("resourceId"):
            continue
        resources[name] = _pick(item, "stock change periodDays")
        if "limit" in item:
            resources[name]["limits"] = item["limit"]
    for field in ("stock", "change", "periodDays", "limits", "supply", "demand", "sampleDelta",
                  "stockpileDemand", "targetBalance", "affects"):
        for name, value in _map(res.get(field)).items():
            resources.setdefault(name, {})[field] = value
    for name, item in resources.items():
        count, change, period = item.get("stock"), item.get("change"), item.get("periodDays")
        if not (_num(count) and count > 0 and _num(change) and change < 0):
            continue
        item["fullUpdatesCovered"] = int(count // -change)
        item["coverageBasis"] = "reported update interval, constant net draw"
        if not _num(period) or period <= 0:
            # All five deductions in the recorded 1.7 food trace fit daily settlement.
            if name != "Core_FoodResource":
                item["coverageBasis"] = "net draw per update, duration unknown"
                continue
            period = 1
            item["coverageBasis"] = "estimated daily settlement from 1.7 food samples"
        item["reserveDaysAtLastChange"] = round(count * period / -change, 2)
        item["riskWindowTicks"] = [round((item["fullUpdatesCovered"]+i)*period*240) for i in (0,1)]
    return resources


def _food_timing(food, ref, world):
    """Compare a projected draw with a queue milestone. No future production is credited."""
    window = food.get("riskWindowTicks")
    if not window:
        return
    tick = _map(world.get("time")).get("gameTimeTicks")
    if _num(tick):
        food["gapWeekRange"] = [round((tick + t) / 1680, 3) for t in window]
    builds = (job for job in _rows(world.get("construction"))
              if job.get("city") == ref and job.get("state") == "InProgress"
              and job.get("paused") is False and _num(job.get("weeksLeft")) and job["weeksLeft"] > 0)
    job = min(builds, key=lambda j: j["weeksLeft"], default=None)
    if job:
        food["nextBuild"] = dict(_pick(job, "target weeksLeft"),
                                 gapMinusBuildDays=[round(t/240 - job["weeksLeft"]*7, 3) for t in window])


def _cities(w):
    # Join by the actual component ref. Types can repeat across colonies.
    shell = _map(w.get("cities"))
    cities = {}
    for section in ("cities", "population", "needs", "statistics", "resources"):
        for ref, row in _by((shell if section == "cities" else w).get(section)).items():
            cities.setdefault(ref, {})[section] = row
    for ref, parts in cities.items():
        row = parts.get("cities", {})
        pop = parts.get("population", {})
        c = _pick(row, "id name cityType index main selected kind population workforce relocatingOut")
        c.update(_pick(next(iter(parts.values())), "cityType"))
        c.update(_pick(pop, "homeless absent temperatureC temperatureLevel generator growth"))
        if "population" not in c and "population" in pop:
            c["population"] = pop["population"]
        if "needs" in parts:
            c["needs"] = {k:dict(v) for k,v in _map(parts["needs"].get("needs")).items()}
            for need in c["needs"].values():
                if _num(need.get("required")) and need["required"]>0 and _num(need.get("fulfilled")):
                    need["coveragePct"] = round(100*need["fulfilled"]/need["required"],2)
        if "statistics" in parts:
            c.update(_pick(parts["statistics"], "current target"))
            c["risk"] = _risk(c)
        if "resources" in parts or row.get("stock"):
            c["resources"] = _resources(row, parts.get("resources", {}))
            food = c["resources"].get("Core_FoodResource")
            if food:
                balance = c.get("needs", {}).get("Nourishment", {}).get("balance")
                if _num(balance) and balance < 0:
                    # A partial ration can precede the final stock deduction.
                    food["unmetNow"] = -balance
                    for key in ("riskWindowTicks", "reserveDaysAtLastChange", "fullUpdatesCovered", "coverageBasis"):
                        food.pop(key, None)
                else:
                    _food_timing(food, ref, w)
            if "sampleTicks" in parts.get("resources", {}):
                c["sampleTicks"] = parts["resources"]["sampleTicks"]
        yield ref, c


def _city_events(ref, city, old, week, opening):
    prefix = "city:" + _key(ref) + ":"
    label = city.get("name") or city.get("id") or city.get("cityType") or _key(ref)

    def report(key, msg, severity="act", **detail):
        return _event(prefix + key, f"{label} | {msg}", severity, city=ref, **detail)

    for k in ("population", "temperatureC"):
        n, before = city.get(k), old.get(k)
        if _num(n) and _num(before) and n < before:
            yield report(k, f"{k} fell {before:g} -> {n:g}", edge=True)
        elif k=="population" and _num(n) and _num(before) and n>before:
            yield report(k, f"Population rose {before:g} -> {n:g}.", edge=True)
    homeless = city.get("homeless")
    temp = city.get("temperatureC")
    first = None
    modes = opening.get("modes",{})
    if (city.get("main") is True and city.get("cityType")=="S3_City_SandboxTesla_Startup"
            and opening.get("builder")=="Utopia"
            and modes.get("TeslaGeneratorSwitcher") is True and _num(temp)):
        first = 25 if temp <= -30 else 30 if temp == -20 else None
    exposed = first is not None and _num(week) and week >= first
    if _num(homeless) and homeless > 0:
        message = f"Housing allocation reports {homeless:g} without a home. Check actual exposure and shelter balance."
        if first is not None:
            message += f" Pilot outdoor frost review point: W{first} at {temp:g} C. Rule applicability unconfirmed."
        else:
            message += " Outdoor frost timing unknown."
        yield report("homeless", message, "urgent" if exposed else "act", pressure=homeless,
                     temperatureC=temp, reviewWeek=first)
    for name, need in city.get("needs", {}).items():
        n = need.get("balance")
        if _num(n) and n < 0:
            yield report("need:" + name, f"{name} unmet {-n:g}", "act",
                         pressure=-n, need=need)
    current, target = _map(city.get("current")), _map(city.get("target"))
    for k in ("Cold", "Homelessness", "Hunger", "Sickliness", "Crime", "Squalor",
              "Tension", "ColonyUnrest"):
        n, t = current.get(k), target.get(k)
        if not _num(n):
            continue
        peak = max(n, t) if _num(t) else n
        if peak <= 0 or (k in ("ColonyUnrest", "Tension") and peak < 50):
            continue
        level = "urgent" if n >= 75 else "act" if peak >= 50 or k in (
            "Cold", "Homelessness", "Hunger") else "info"
        band = city.get("risk", {}).get(k, {})
        if band:
            level = "urgent" if band.get("directDeathBand") or band["stage"] >= 3 else "act"
        elif k=="Homelessness":
            level = "act"
        msg = f"{k} {n:g}" + (f" (target {t:g})" if _num(t) else "")
        if band.get("directDeathBand"):
            msg += " Direct mortality check possible."
        yield report("stat:" + k, msg, level, pressure=n, target=t, trendOnly=True, risk=band)
        was = _map(old.get("current")).get(k)
        if band and _num(was) and (passed := [b for b in (10,30,50,80) if was < b <= n]):
            yield report("rising:" + k, f"{k} crossed {passed[-1]} upward", level, edge=True)
    for k, item in city.get("resources", {}).items():
        count, change = item.get("stock"), item.get("change")
        prior = _map(old.get("resources")).get(k, {})
        was = prior.get("stock")
        # A limit alone can predate both availability and the first stock entry.
        if old.get("resources"):
            first = [f"{field} {item[field]:g}" for field in ("stock", "supply", "demand")
                     if (item.get(field) or 0) > 0 and (prior.get(field) or 0) <= 0]
            if "targetBalance" in item and "targetBalance" not in prior:
                first.append("listed")
            if not first and "stock" in item and "stock" not in prior:
                first.append(f"stock {count}")
            if first:
                yield report("available:" + k, f"{k} now observed: " + ", ".join(first),
                             edge=True, resource=item)
            if (prior.get("supply") or 0) > 0 and item.get("supply") == 0:
                yield report("supply:" + k, f"{k} supply fell to zero", edge=True, resource=item)
        if count == 0 and _num(was) and was > 0:
            yield report("empty:" + k, f"{k} city stock depleted. Check supply and demand.",
                         edge=True, resource=item)
        elif (_num(count) and count > 0 and _num(was) and count < was and (change or 0) >= 0
              and (prior.get("sampleDelta") or 0) >= 0):
            yield report("draw:" + k, f"{k} stock fell {was:g} -> {count:g}", "info", edge=True, resource=item)
        if _num(change) and change < 0 and _num(count) and count > 0 and not item.get("unmetNow"):
            days = item.get("reserveDaysAtLastChange")
            left = days if days is not None else count / -change
            unit = "days" if days is not None else "stock updates"
            if k == "Core_FoodResource" and days is not None and days <= 56:
                # A food district took four weeks in the 1.7 trace. Escalate by
                # coverage band, not on each deduction. Never infer a delivery.
                band = sum(days <= d for d in (56, 28, 14, 7))
                interval = "day" if item.get("periodDays") == 1 else "update"
                message = f"Food {count:g}, net {change:g}/{interval} (~{days:g} days if unchanged)."
                required = city.get("needs", {}).get("Nourishment", {}).get("required")
                if _num(item.get("supply")) and _num(required):
                    message += f" Supply {item['supply']:g}, need {required:g}."
                if gap := item.get("gapWeekRange"):
                    message += f" First possible gap W{gap[0]:g}–{gap[1]:g}."
                next_build = item.get("nextBuild")
                at_risk = False
                if next_build:
                    low, high = next_build["gapMinusBuildDays"]
                    at_risk = low <= 0
                    target = next_build.get("target", "construction")
                    if high < 0:
                        message += f" About {-high:g}–{-low:g} days before {target} finishes."
                    elif low > 0:
                        message += f" About {low:g}–{high:g} days after {target} finishes."
                    else:
                        message += f" Overlaps estimated {target} finish."
                yield report("stock:" + k, message, pressure=2*band + int(at_risk), resource=item)
            elif left <= 14:
                level = "act" if left <= 7 else "info"
                window = item.get("riskWindowTicks")
                # Warn before settlement. A projected gap is separate from unmet needs.
                detail = f" Supply at risk in {window[0]}–{window[1]} ticks." if window else ""
                yield report("stock:" + k,
                             f"{k} reserve {count:g} (~{left:.1f} {unit} if net {change:g} persists).{detail}",
                             level, resource=item)
            elif _num(prior.get("change")) and prior["change"] >= 0:
                yield report("draw:" + k, f"{k} net change now {change:g}", "info", edge=True, resource=item)
    free = _map(city.get("workforce")).get("available")
    last = _map(old.get("workforce")).get("available")
    if _num(free) and free < 0:
        yield report("labor", f"Available workforce {free:g}")
    elif _num(last) and _num(free) and last <= 0 < free:
        yield report("workers", f"Workers available again: {free:g}", edge=True)


def _weeks(text):
    match = re.fullmatch(r"\s*(?:(\d+(?:\.\d+)?)\s*(?:周|weeks?))?\s*"
                         r"(?:(\d+(?:\.\d+)?)\s*(?:天|日|days?))?\s*", text or "", re.I)
    if match and any(match.groups()):
        return float(match[1] or 0) + float(match[2] or 0) / 7


def _special_timers(data):
    world = _map(data.get("world"))
    known = {(q.get("widget"), q.get("name")) for q in _rows(world.get("quests")) if _num(q.get("weeksLeft"))}
    timers = {}
    plague = _map(_map(world.get("casualties")).get("plague"))
    for alert in _rows(data.get("alerts")):
        if (alert.get("widget"), alert.get("summary")) in known:
            continue
        key = "plague" if alert.get("widget") == "WBP_DLC1_PlagueTracker_SpecialQuestEntry_C" else alert.get("id")
        left = [_weeks(text) for text in _rows(alert.get("remaining"))]
        if key and (weeks := min((v for v in left if v is not None), default=None)) is not None:
            timers[key] = (alert.get("summary") or key, weeks)
    if (left := _weeks(plague.get("timeLeft"))) is not None:
        timers["plague"] = (plague.get("header") or "Plague", left)
    if "plague" in timers:
        title, left = timers["plague"]
        timers["plague"] = (title + " (main city spread/lead-in, not patient survival)", left)
    return known, timers


def _objective(row):
    """Separate an explicit HUD failure countdown from the objective it qualifies."""
    shape = _pick(row, "name id max target")
    name = shape.get("name") or ""
    match = re.search(r"(?:（([^（）]+)后任务失败）|\(([^()]+) left before failure\))\s*$", name, re.I)
    left = _weeks(match[1] or match[2]) if match else None
    if left is not None:
        shape.update(name=name[:match.start()].rstrip(), failureTimer=True)
    return shape, left


def _timers(rows, previous, kind):
    def index(items):
        return {str(r.get("community", "")) + ":" + _key(
            r.get("id") or r.get("ref") or r.get("class") or _tag(r)): r
                for r in _rows(items)}

    new, old = index(rows), index(previous)
    for rid, row in new.items():
        label = f"{kind} {row.get('class') or rid.lstrip(':')}"
        if kind == "promise":
            label += "".join(" | " + o["name"] for o in _rows(row.get("objectives")) if o.get("name"))
        key = kind + ":" + rid
        left = row.get("weeksLeft")
        if _num(left) and not row.get("endless"):
            level = "urgent" if left <= 2 else "act" if left <= 10 else "info"
            yield _event(key, f"{label}: {left:g} weeks left", level, weeksLeft=left, **_pick(row, "timeSource"))
        if isinstance(previous, list) and rid not in old:
            yield _event(key + ":new", f"New {label}", edge=True)
        prior = _rows(old.get(rid, {}).get("objectives"))
        items = _rows(row.get("objectives"))
        before_steps = [_objective(o)[0] for o in prior]
        steps = []
        for i, item in enumerate(items):
            shape, left = _objective(item)
            steps.append(shape)
            done, goal = item.get("progress"), item.get("max", item.get("target"))
            if left is None or item.get("finished") or (_num(done) and _num(goal) and done >= goal > 0):
                continue
            level = "urgent" if left <= 2 else "act" if left <= 10 else "info"
            yield _event(f"{key}:objective:{i}:failure", f"{label} | {shape['name']}: {left:g} weeks left before failure",
                         level, weeksLeft=left, objective=item)
        if prior and items and before_steps != steps:
            yield _event(key + ":steps", f"{label} objectives changed", edge=True, objectives=items)
        for i, (before, after) in enumerate(zip(prior, items)):
            if before_steps[i] != steps[i]:
                continue
            limit = after.get("max", after.get("target"))
            a, b = before.get("progress"), after.get("progress")
            if _changed(before, after, "finished"):
                yield _event(f"{key}:objective:{i}", f"{label} objective #{i+1} finished: {after['finished']}",
                             edge=True)
            elif all(_num(x) for x in (a, b, limit)) and limit > 0 and (
                    min(a, b) <= 0 < max(a, b) or min(4, int(a * 4 / limit)) != min(4, int(b * 4 / limit))):
                yield _event(f"{key}:objective:{i}", f"{label} objective #{i+1}: {b:g}/{limit:g}",
                             edge=True, objective=after)
    if isinstance(rows, list):
        for rid in old.keys() - new.keys():
            yield _event(f"{kind}:{rid}:gone",
                         f"{kind} {old[rid].get('class') or rid.lstrip(':')} no longer listed. Verify outcome.",
                         edge=True)


def _observations(now, prev):
    w, last = _map(now.get("world")), _map(now.get("timeline"))
    prior = _map(prev.get("timeline"))
    ticks = _map(w.get("time")).get("gameTimeTicks")
    if last.get("ticks", 0) < prior.get("ticks", 0):
        prior = {}
    if w.get("quests"):
        yield from _timers(w["quests"], prior.get("quests", _map(prev.get("world")).get("quests")), "quest")
    elif last.get("quests") and _num(ticks):
        seen = last["questTicks"] / 1680
        timers = []
        for e in _timers(last["quests"], None, "quest"):
            start = seen if e.get("timeSource") == "quest" else int(seen)
            timers.append((start + e["weeksLeft"], e["summary"]))
        title = f"Quest list unavailable. Last seen W{seen:.2f}. Recheck city HUD."
        near = False
        if timers:
            end, summary = min(timers)
            title += f" Then: {summary} (~W{end:.2f})."
            near = end - ticks/1680 <= 2
        yield _event("quest:check" if near else "quest:hidden", title, gameTimeTicks=ticks)
    health = _map(w.get("casualties"))
    plague = _map(health.get("plague"))
    before = _map(prior.get("plague"))
    if not plague and last.get("plague") and _num(ticks):
        seen = last["plagueTicks"]/1680
        text = last["plague"].get("timeLeft") or "unknown"
        yield _event("plague:hidden", f"Main city spread/lead-in last seen W{seen:.2f}: {text}. Recheck HUD.",
                     gameTimeTicks=ticks)
    if plague and before:
        a, b = _weeks(before.get("timeLeft")), _weeks(plague.get("timeLeft"))
        if plague.get("header") != before.get("header") or (a is not None and b is not None and b > a):
            yield _event("plague:cycle", "Main city spread/lead-in changed. Recheck patient cohorts separately.",
                         edge=True, gameTimeTicks=ticks, current=plague)
    for ref, city in _by(health.get("cities")).items():
        entry = last.get("cities", {}).get(ref, {})
        infected = city.get("absences", {}).get("DLC1_Contaminated_AbsenceType", {}).get("population")
        if not infected or not _num(ticks) or "firstTicks" not in entry:
            continue
        message = f"{city.get('id') or _key(ref)}: infected {infected}, first seen W{entry['firstTicks']/1680:.2f}."
        key = "infection:" + _key(ref)
        if "lastZeroTicks" not in entry or "clearedTicks" in entry:
            yield _event(key + ":unknown", message + " Current onset unknown. Check cohorts now.", city=ref)
            continue
        early = entry["lastZeroTicks"]/1680 + 50
        message += f" First wave risk estimate from W{early:.2f} (workers W{early+10:.2f}). Verify treatment."
        left = early - ticks/1680
        yield _event(key + (":soon" if left <= 10 else ""), message,
                     "urgent" if left <= 2 else "act", city=ref, estimated=True)


def _casualties(now, prev):
    scope = ("counterRef","counterStartTicks","counterScope")
    comparable = now.get("counterStartTicks") is not None and not any(
        now.get(k)!=prev.get(k) for k in scope)
    prior = _map(prev.get("byCause")) if comparable else {}
    for cause, count in _map(now.get("byCause")).items():
        before = prior.get(cause)
        if _num(before) and _num(count) and count > before:
            yield _event("death-count:"+cause, f"{cause} death counter rose {before:g} -> {count:g}",
                         "urgent", edge=True, gameTimeTicks=now.get("gameTimeTicks"))
    for row in _rows(now.get("observations")):
        kind = row.get("kind", "unknown")
        if kind=="deathBreakdown":
            continue
        identity = tuple(row.get(k) for k in ("ref","kind","cause","count","city","district","districtName","text"))
        key = "health-notice:"+_key(identity)
        level = "urgent" if kind=="death" else "info" if kind=="healing" else "act"
        yield _event(key, f"Visible {kind} report. Inspect the source before attributing losses.",
                     level, observation=row, gameTimeTicks=now.get("gameTimeTicks"))
    for city, item in _by(now.get("cities")).items():
        for cause,values in _map(item.get("absences")).items():
            n = _map(values).get("population")
            if _num(n) and n > 0:
                yield _event("absence:"+_key(city)+":"+cause, f"{cause} absences: {n:g}",
                             pressure=n, trendOnly=True, city=city, gameTimeTicks=now.get("gameTimeTicks"))


def _world(w, old):
    before = dict(_cities(old))
    clock = _map(w.get("time"))
    week = clock.get("week")
    if week is None and _num(clock.get("gameTimeTicks")):
        week = clock["gameTimeTicks"] // 1680
    for ref, city in _cities(w):
        yield from _city_events(ref, city, before.get(ref, {}), week, _map(w.get("opening")))
    jobs = w.get("construction")
    if isinstance(jobs, list):
        previous, current = _by(old.get("construction")), _by(jobs)
        for ref in previous.keys() - current.keys():
            job = previous[ref]
            yield _event("queue:left:" + _key(ref), f"{_tag(job)} left queue. Verify outcome.",
                         edge=True, previous=job)
        for ref, job in current.items():
            key, left, stage = "queue:" + _key(ref), job.get("weeksLeft"), job.get("state")
            if _num(left) and 0 <= left <= 1:
                yield _event(key + ":soon", f"{_tag(job)}: {left:g} weeks left", "info", ref=ref)
            if _changed(previous.get(ref, {}), job, "state"):
                yield _event(key + ":stage", f"{_tag(job)} state: {stage}", edge=True, ref=ref)
            if job.get("paused") or any(s in str(stage).lower() for s in ("pause", "stall", "block", "stop")):
                yield _event(key + ":blocked", f"{_tag(job)}: {stage}", ref=ref)
    yield from _casualties(_map(w.get("casualties")), _map(old.get("casualties")))
    weather = _map(w.get("weather"))
    for ref, r in _by(weather.get("cities")).items():
        if r.get("storm") is True:
            yield _event("storm:" + _key(ref), "Storm active", "urgent", city=ref)
    for kind in ("whiteout", "change"):
        group = [r for r in _rows(weather.get("forecast")) if r.get("kind") == kind]
        if not group:
            continue
        nearest = min(group, key=lambda r: r["weeksLeft"] if _num(r.get("weeksLeft")) else float("inf"))
        weeks = nearest.get("weeksLeft")
        soon = _num(weeks) and weeks <= 2
        level = ("urgent" if soon else "act") if kind == "whiteout" else ("act" if soon else "info")
        msg = f"Weather forecast: {kind}" + (f" in ~{weeks:g} weeks" if _num(weeks) else "")
        yield _event("forecast:" + kind, msg, level, forecast=nearest)


def _utopia(name, now, old):
    key = "utopia:" + name
    points = now.get("availablePoints")
    if now.get("pointAvailable"):
        balance = f": {points:g}" if _num(points) else ""
        yield _event(key, f"{name}: Utopia points available{balance}", current=now)
    # The badge can stay lit across additional awards and spending.
    changes = _changed(old, now, "availablePoints pointsEarned pointsUsed")
    if changes and not (now.get("pointAvailable") and not old.get("pointAvailable")):
        detail = ", ".join(f"{k} {old[k]} -> {now[k]}" for k in changes)
        yield _event(key + ":balance", f"{name}: Utopia {detail}", edge=True, current=now)
    if now.get("scoreReached"):
        yield _event(key + ":score", f"{name}: Utopia score reached. Score alone cannot confirm eligibility to enact.", current=now)
    elif now.get("scoreReached") is False and old.get("scoreReached"):
        yield _event(key + ":below", f"{name}: Utopia score no longer reached.", edge=True, current=now)
    if _changed(old, now, "dominant"):
        yield _event(key + ":dominant", f"{name}: dominant Utopia faction: {now['dominant']}",
                     edge=True, current=now)


def _politics(p, old):
    if p.get("reachedCornerstone") and p.get("reachedCornerstone") != old.get("reachedCornerstone"):
        yield _event("cornerstone", f"Cornerstone reached: {p['reachedCornerstone']}", edge=True)
    r, before = _map(p.get("research")), _map(old.get("research"))
    if r and r.get("supported") is not False:
        left = r.get("weeksLeft")
        name = r.get("topic") or r.get("outcome") or "Research"
        if r.get("active") and r.get("anyInProgress") is False:
            yield _event("research:idle", "No research in progress.",
                         previousTopic=before.get("topic"))
        elif r.get("active") is False and r.get("anyInProgress"):
            yield _event("research:inactive", "Research in progress but inactive. Check the panel.")
        elif r.get("active") and _num(left) and 0 <= left <= 1:
            yield _event("research:soon", f"{name}: {left:g} weeks left", "info")
        if _changed(before, r, "topic outcome"):
            yield _event("research:changed", f"Check research outcome for {before.get('topic', '?')}",
                         edge=True, current=r)
    council, last = _map(p.get("council")), _map(old.get("council"))
    if council.get("active") and council.get("hasVoted") is False:
        yield _event("council:active", "Council active, no vote yet. Check the agenda.",
                     "urgent" if council.get("forced") else "act")
    changed = _changed(last, council, "phase session active agenda hasVoted forced")
    if council.get("agenda") and last and "agenda" not in last:
        changed.append("agenda")
    if changed:
        yield _event("council:change", "Council changed: " + ", ".join(changed),
                     edge=True, current=council)
    ticks, prior = council.get("minTicksToNextSession"), last.get("minTicksToNextSession")
    if _num(ticks) and _num(prior) and prior > 0 >= ticks:
        yield _event("council:timer", "Session timer elapsed. Check council availability.", edge=True)
    yield from _timers(p.get("promises"), old.get("promises"), "promise")
    communities = _by(old.get("communities"), "community")
    for name, community in _by(p.get("communities"), "community").items():
        prior = communities.get(name, {})
        share = community.get("share")
        yield from _utopia(name, _map(community.get("utopia")), _map(prior.get("utopia")))
        if _num(share) and share >= .5:
            yield _event("half:" + name, f"{name}: {share:.1%} population share")
        if _changed(prior, community, "fervor"):
            yield _event("fervor:" + name, f"{name} fervor: {community['fervor']}", edge=True)
        earlier = _by(prior.get("actions"), "id")
        for action, row in _by(community.get("actions"), "id").items():
            key, label = f"action:{name}:{action}", f"{name} | {action}"
            cooldown = row.get("cooldownWeeks")
            last = earlier.get(action, {})
            # The first list is in the brief. A prior use can predate this session.
            appeared = isinstance(prior.get("actions"), list) and action not in earlier
            if row.get("possible") is True and (last.get("possible") is False or appeared):
                again = " again" if not appeared and row.get("everExecuted") else ""
                yield _event(key + ":ready", f"{label} now listed as possible{again}", edge=True)
            elif _num(cooldown) and 0 < cooldown <= 1:
                yield _event(key + ":soon", f"{label} cooldown: {cooldown:g} weeks", "info")
            elif (_num(last.get("cooldownEndTicks")) and _num(p.get("gameTimeTicks"))
                  and last["cooldownEndTicks"] <= p["gameTimeTicks"] and not cooldown):
                yield _event(key + ":check", f"{label} cooldown elapsed. Check eligibility.", edge=True)


def _map_label(item):
    # Different pins can have identical captions, even within one territory.
    title = item.get("name") or item.get("type") or "Unnamed territory"
    point = _map(item.get("point"))
    x, y = point.get("X"), point.get("Y")
    return f"{title} ({x:.0f},{y:.0f})" if _num(x) and _num(y) else title


_LOCAL_WEATHER = ("weather weatherLevel storm siteWeather siteWeatherLevel siteStorm "
                  "choiceWeather choiceWeatherLevel choiceStorm choiceDeactivationReasons "
                  "siteDeactivationReasons deactivationReasons")


def _frontier_weather(w, old):
    # Group a moving front by transition, keeping each pin's identity. A
    # weather tag alone does not prove that a particular action is disabled.
    changes = {}
    for group in ("territories", "sites"):
        prior = _by(old.get(group))
        for ref, row in _by(w.get(group)).items():
            if row.get("state") in ("Hidden", "None"):
                continue
            first, label = prior.get(ref, {}), _map_label(row)
            key = group + ":" + _key(ref)
            if group == "territories":
                if row.get("explored") is False and row.get("inProgress") is False:
                    progress = row.get("progress")
                    if _num(progress) and progress > 0 and row.get("storm") is False:
                        yield _event(key + ":resume", f"{label}: unfinished exploration, local storm clear. "
                                     "Not in progress. Resuming may require manual dispatch.", ref=ref, progress=progress)
                hint = ("Clear local weather alone cannot confirm expedition eligibility."
                        if row.get("storm") is False else "Check expedition status.")
            else:
                hint = "Recheck site controls."
                if row.get("built"):
                    hint = ("Check automatic restart, output and route." if row.get("storm") is False
                            else "Check stop reasons, output and route.")
                for field, source in (("siteDeactivationReasons", "site"), ("deactivationReasons", "outpost"),
                                      ("choiceDeactivationReasons", "choice")):
                    blocked = "DeactivationReason_BlockedByStorm"
                    reasons = row.get(field)
                    if not isinstance(reasons, list):
                        continue
                    if blocked in reasons:
                        yield _event(key + ":" + source + ":blocked", f"{label}: {source} blocked by storm.",
                                     ref=ref, reasons=reasons)
                    elif blocked in _rows(first.get(field)):
                        status = hint if source == "outpost" else "Recheck site controls."
                        if reasons:
                            status = "Other stops remain."
                        yield _event(key + ":" + source + ":released", f"{label}: {source} storm block lifted. "
                                     + status, edge=True, ref=ref, reasons=reasons, production=row.get("production"))
            for field, flag in (("weather", "storm"), ("siteWeather", "siteStorm"), ("choiceWeather", "choiceStorm")):
                before, after = first.get(field), row.get(field)
                if before == after:
                    continue
                if field == "weather" and row.get("outpost") != first.get("outpost"):
                    before = None
                    if after is None:
                        continue
                if before is None and not row.get(flag):
                    continue
                source = "Territory" if group == "territories" else "Site"
                if field == "weather" and row.get("outpost"):
                    source = "Outpost"
                elif field == "choiceWeather":
                    source = "Choice"
                note = "Recheck site controls." if field == "siteWeather" else hint
                if after is None:
                    note = "Local reading lost. Check the map."
                ident = source, before, after, note
                changes.setdefault(ident, []).append((label, ref))
    descriptions = dict(_map(w.get("weatherDescriptions")))
    for (source, before, after, hint), pins in changes.items():
        labels = ", ".join(label for label, _ in pins)
        change = f"{before} -> {after or 'unknown'}" if before is not None else f"observed {after}"
        description = descriptions.pop(after, "")
        if description:
            hint += f" Weather HUD: {description}"
        yield _event("weather:" + _key(str((source, after, pins))), f"{source} weather {change}: "
                     f"{labels}. {hint}", edge=True, refs=[ref for _, ref in pins])


def _wilds(w, old):
    yield from _frontier_weather(w, old)
    now, prior = _map(w.get("teams")), _map(old.get("teams"))
    free, last = now.get("free"), prior.get("free")
    if _num(free) and free > 0:
        yield _event("teams:free", f"Free teams: {free:g}", "info")
        if _num(last) and free > last:
            yield _event("teams:more", f"Free teams {last:g} -> {free:g}", edge=True)
    n, before = w.get("constructing"), old.get("constructing")
    if _num(n) and _num(before) and n < before:
        yield _event("trails:queue", f"Trails in progress {before:g} -> {n:g}. Check outcome.",
                     edge=True)
    territories = _by(w.get("territories"))
    for group in ("territories", "trails", "sites"):
        rows = w.get(group)
        if not isinstance(rows, list):
            continue
        prior, current = _by(old.get(group)), _by(rows)
        for ref, item in current.items():
            first = prior.get(ref, {})
            key, label = group + ":" + _key(ref), _tag(item)
            marked = item.get("objective")
            if group == "territories" and marked is not None and marked != first.get("objective", False):
                change = "marked" if marked else "unmarked"
                yield _event(key + ":objective", f"Map objective {change}: {_map_label(item)}",
                             edge=True, ref=ref, current=_pick(item, "name objective point explored inProgress difficulty"))
            if group == "sites":
                if item.get("state") in ("Hidden", "None"):
                    continue
                area = territories.get(item.get("territory"), {}).get("name")
                label = f"{area} | {_map_label(item)}" if area else _map_label(item)
                if item.get("built"):
                    weeks = item.get("extractionWeeksLeft")
                    if item.get("connected") is False and item.get("requiresTrail") is not False:
                        yield _event(key + ":off", f"{label}: built but no trail to checked city", ref=ref,
                                     networkCity=item.get("networkCity"))
                    if item.get("networkError"):
                        yield _event(key + ":unknown", f"{label}: trail connection unknown", ref=ref,
                                     error=item["networkError"])
                    if item.get("deactivationReasons"):
                        yield _event(key + ":inactive", f"{label}: deactivation reasons",
                                     reasons=item["deactivationReasons"], ref=ref)
                    if item.get("depleted") is True:
                        yield _event(key + ":depleted", f"{label}: deposit depleted", ref=ref)
                    elif _num(weeks) and 0 < weeks <= 5:
                        yield _event(key + ":low", f"{label}: {weeks:g} extraction weeks left", ref=ref)
                if _changed(first, item, "built state type connected upgrading outpostType territory") or (
                        isinstance(old.get(group), list) and ref not in prior):
                    yield _event(key, f"Site update: {label}", edge=True, ref=ref,
                                 territoryName=area, current=_pick(item, "name territory point state built type "
                                                                  "connected upgrading outpostType"))
            elif (group == "territories" and (first.get("explored") is False or first.get("inProgress"))
                  and item.get("explored")):
                yield _event(key, f"Explored: {label}", edge=True, ref=ref)
            elif group == "territories" and first.get("inProgress") and item.get("inProgress") is False:
                condition = item.get("weather", "local weather unknown")
                yield _event(key, f"{_map_label(item)}: exploration stopped ({condition}). "
                             "Resuming may require manual dispatch.", edge=True, ref=ref,
                             current=_pick(item, "progress explored difficulty " + _LOCAL_WEATHER))
            elif first.get("inProgress") and item.get("inProgress") is False:
                yield _event(key, f"{group} | {label} stopped. Check outcome.", edge=True, ref=ref)
            elif _changed(first, item, "charted difficulty"):
                yield _event(key, f"Exploration conditions changed: {label}", edge=True, ref=ref)
        for ref in prior.keys() - current.keys():
            if prior[ref].get("inProgress") is True:
                yield _event(group + ":" + _key(ref), f"{group} | {_tag(prior[ref])} no longer listed."
                             " Check outcome.", edge=True, ref=ref)
    def routes(rows):
        return {(_key(r["source"]), _key(r["target"])): r for r in _rows(rows)
                if r.get("source") and r.get("target")}

    if isinstance(w.get("trade"), list):
        current, prior = routes(w["trade"]), routes(old.get("trade"))
        for path, line in current.items():
            key = "trade:" + ":".join(path)
            if line.get("shortage") or line.get("deactivationReasons"):
                yield _event(key, "Trade route supply or activation issue", route=line)
            if _changed(prior.get(path, {}), line, "exists sending unlocked"):
                yield _event(key + ":change", "Trade route availability changed.", edge=True, route=line)
            was, people = prior.get(path, {}).get("people"), line.get("people")
            if _num(was) and _num(people) and was > 0 and people == 0:
                yield _event(key + ":people", "Transfer no longer in progress. Verify arrival.",
                             edge=True, route=line)
        for path in prior.keys() - current.keys():
            yield _event("trade:" + ":".join(path), "Trade route no longer listed. Check transport.",
                         edge=True, previous=prior[path])


def _districts(rows, previous):
    old = _by(previous)
    for ref, row in _by(rows).items():
        prior = old.get(ref, {})
        key, label = "district:" + _key(ref), _tag(row)
        if prior.get("underConstruction") is True and row.get("underConstruction") is False:
            yield _event(key + ":done", f"{label} out of construction. Check district.", edge=True)
        if _changed(prior, row, "buildings"):
            yield _event(key + ":buildings", f"{label} building list changed", edge=True,
                         buildings=row["buildings"])
        location = _pick(row, "city ref")
        reasons = _rows(row.get("deactivationReasons"))
        if reasons:
            names = [v.removeprefix("DeactivationReason_") for v in reasons]
            level = "info" if set(names) <= {"PlayerChoice", "NotConstructed", "UnderConstruction", "Deconstruction"} else "act"
            yield _event(key + ":inactive:" + ",".join(names), f"{label} inactive: {', '.join(names)}",
                         level, reasons=reasons, **location)
        elif "deactivationReasons" in row and prior.get("deactivationReasons") and not prior.get("underConstruction"):
            yield _event(key + ":recheck", f"{label} no stop reasons listed. Verify output.", edge=True, **location)
        deposits = _rows(row.get("deposits"))
        if deposits and all(d.get("amount") == 0 for d in deposits) and "DeactivationReason_NoDeposit" not in reasons:
            yield _event(key + ":empty", f"{label} all listed deposits at zero. Check extraction.", **location)
        wear = row.get("wearProgress")
        if row.get("broken"):
            yield _event(key + ":broken", f"{label} broken. Check repair.", "urgent", **location)
        elif _num(wear) and wear >= .5:
            level = "urgent" if wear >= .9 else "act" if wear >= .75 else "info"
            yield _event(key + ":wear", f"{label} wear {wear:.1%}", level, wearProgress=wear, **location)
        for field, effect in (("contaminated", "contamination"), ("doomsayers", "Doomsayer gathering")):
            if row.get(field):
                yield _event(key + ":" + field, f"{label} | {effect}", **location)
            elif row.get(field) is False and prior.get(field):
                yield _event(key + ":" + field + ":gone", f"{label} | {effect} no longer shown.",
                             "info", edge=True, **location)
        pct = row.get("efficiencyPct")
        if pct == 0 and row.get("underConstruction") is False:
            yield _event(key + ":off", f"{label} efficiency zero", "info")
        if _changed(prior, row, "efficiencyLevel"):
            yield _event(key + ":efficiency", f"{label} -> {row['efficiencyLevel']}", "info", edge=True)


def _abilities(now, prev):
    def city(data):
        rows = data["abilities"]
        return rows[0].get("city") if rows else _map(_map(data.get("world")).get("cities")).get("selected")

    if not all(isinstance(data.get("abilities"), list) for data in (now, prev)) or city(now) != city(prev):
        return
    old, current = _by(prev["abilities"]), _by(now["abilities"])
    for ref, owner in (old | current).items():
        prior = _by(old.get(ref, {}).get("abilities"), "id")
        shown = _by(current.get(ref, {}).get("abilities"), "id")
        for name in prior.keys() ^ shown.keys():
            status = "now visible" if name in shown else "no longer listed"
            yield _event(f"ability:{_key(ref)}:{name}", f"{owner.get('owner')} | {name} {status}.",
                         edge=True, city=owner.get("city"), current=shown.get(name))
        for name, row in shown.items():
            changed = _changed(prior.get(name, {}), row, "phase phaseName active")
            if changed:
                state = _pick(row, "phase phaseName active")
                yield _event(f"ability:{_key(ref)}:{name}",
                             f"{owner.get('owner', '?')} | {name} changed. Check eligibility.",
                             "act" if changed != ["active"] else "info", edge=True, current=state)


def _energy(e, old, stopped):
    city = e.get("city")
    main = e.get("main") is True and e.get("cityType")=="S3_City_SandboxTesla_Startup"
    prefix = "energy:" + _key(city) + ":"
    heat, gen = _map(e.get("heat")), _map(e.get("generator"))
    hud = heat.get("hudBalance")
    if _num(hud) and hud < 0:
        # The Tesla HUD includes spare requests from cold workplaces. Opening a
        # full-screen panel hides that figure. Its return does not mean a home
        # just lost heat. Occupied cold districts still interrupt below.
        level = "act" if main and heat.get("allocations") and not heat.get("levelsIncomplete") else "urgent"
        yield _event(prefix+"hud-heat", f"Heat HUD balance {hud:g}", level,
                     city=city, pressure=-hud, hudText=heat.get("hudText"))
    need, have = heat.get("totalPowerNeeded"), heat.get("totalPowerAllocated")
    if _num(need) and _num(have) and need > have:
        yield _event(prefix + "heat", f"Allocated power {have:g}/{need:g}. Check HUD and district levels.",
                     "act", city=city, spareBatches=heat.get("unallocatedHeatBatches"), pressure=need-have)
    for unit in _rows(heat.get("allocations"))+_rows(heat.get("unallocatedDistricts")):
        need, have = unit.get("needed"), unit.get("allocation")
        index = unit.get("levelIndex")
        label = unit.get("district", "?")
        kind = unit.get("kind") or label.split("#")[0]
        key = _key(unit.get("districtRef") or label)
        if _num(index) and 1 <= index <= 4:
            shelter = (unit.get("housing") or unit.get("hasShelter") or "Housing" in kind
                       or kind == "S3_MainDistrict" or (unit.get("residents") or 0)>0)
            work = kind.startswith(("Production", "Extraction"))
            level = unit.get("level",str(index))
            if shelter and index <= 3:
                weeks, chance = {3:(12,50),2:(8,80),1:(4,100)}[index]
                cycle = f" every {weeks} weeks" if main else ""
                yield _event(prefix+"housing:"+key,
                             f"{label} at {level}. Check frost deaths{cycle} if occupied.",
                             "urgent" if unit.get("residents") != 0 else "act", city=city,
                             pressure=4-index, district=label, residents=unit.get("residents"),
                             cycleWeeks=weeks if main else None, districtChancePct=chance if main else None,
                             exposure="residents")
            elif work and index <= 3:
                weeks, share = {3:(18,8),2:(12,10),1:(6,15)}[index]
                cycle = f" every {weeks} weeks" if main else ""
                yield _event(prefix+"work:"+key, f"{label} at {level}. Check work injuries{cycle}.",
                             city=city, pressure=4-index, district=label, workforce=unit.get("workforce"),
                             cycleWeeks=weeks if main else None, workforceBasePct=share if main else None,
                             exposure="workers")
            else:
                yield _event(prefix+"chill:"+key, f"{label} at {level}. Verify exposure.",
                             "info" if index==4 else "act", city=city, district=label, pressure=5-index)
        if _num(need) and _num(have) and have<need:
            if index == 0 and (city, unit.get("districtRef")) in stopped:
                continue
            label = unit.get("district", "?")
            yield _event(prefix+"district:"+_key(unit.get("ref") or label),
                         f"{label} heat allocation {have:g}/{need:g}. Check actual warmth.",
                         "act", city=city, pressure=need-have, district=label, level=unit.get("level"))
    if gen.get("broken"):
        yield _event(prefix + "broken", "Generator broken", "urgent", city=city)
    wear = gen.get("wear")
    if _num(wear) and (gen.get("wearIncreasing") or wear >= 75):
        level = "urgent" if wear >= 90 else "act" if wear >= 75 else "info"
        yield _event(prefix + "wear", f"Generator wear {wear:.1f}%", level,
                     city=city, increasing=gen.get("wearIncreasing"))
    if city == old.get("city"):
        if _changed(_map(old.get("generator")), gen, "overdriveActive mode"):
            yield _event(prefix + "mode", "Generator mode or overdrive changed.", edge=True,
                         city=city, current=_pick(gen, "overdriveActive mode"))
    previous = _by(old.get("dome"), "district") if city == old.get("city") else {}
    for ident, row in _by(e.get("dome"), "district").items():
        if row.get("broken"):
            yield _event(f"{prefix}dome:{ident}", f"Dome #{ident} broken", "urgent", city=city)
        elif _changed(previous.get(ident, {}), row, "kind level building broken"):
            yield _event(f"{prefix}dome:{ident}", f"Dome #{ident} changed.", edge=True, city=city)
    grid = _map(e.get("grid"))
    if heat.get("incomplete") or heat.get("levelsIncomplete") or grid.get("incomplete") or grid.get("networkError"):
        yield _event(prefix + "incomplete", "Partial heat or grid reading. Check missing nodes.", city=city)
    for net in _rows(grid.get("networks")):
        reserve, balance = net.get("ChargeStockpile"), net.get("ChargeBalance")
        if _num(balance) and balance < 0:
            network = net.get("network")
            key = f"{prefix}network:{_key(net.get('grid'))}:{network}"
            yield _event(key, f"Grid {network} balance {balance:g}. Check local reserves.",
                         "act" if reserve == 0 else "info", city=city, network=net)
    for node in _rows(grid.get("nodes")):
        key = prefix + _key(node.get("ref") or node.get("district"))
        district = node.get("district", "?")
        load, cap = node.get("load"), node.get("capacity")
        if "TeslaMast" in node.get("kind", ""):
            known = _num(load) and _num(cap) and cap > 0
            critical = node.get("overcharged") or (known and load >= cap)
            if critical or (known and load >= cap * .9) or node.get("loadStatus") == "High":
                reading = f"{load:g}/{cap:g}" if known else "high or overcharged"
                yield _event(key + ":load", f"Tesla mast #{district} load {reading}",
                             "urgent" if critical else "act", city=city, network=node.get("network"),
                             status=node.get("loadStatus"), overcharged=node.get("overcharged"))
        if "stockpile" in node:
            count, delta = node.get("stockpile"), node.get("change")
            if _num(count) and _num(delta) and delta < 0 and count <= -delta * 7:
                yield _event(key + ":battery", f"Grid node #{district} reserve {count:g}, change {delta:g}",
                             city=city, network=node.get("network"))


def _issues(now):
    def message(value):
        return str(value).split("\n")[0][:220]

    def visit(row, path):
        for key, value in _map(row).items():
            if not value:
                continue
            where = f"{path}.{key}"
            if key == "errors" and isinstance(value, dict):
                for part, err in value.items():
                    yield f"{where}.{part}", message(err)
            elif key in ("issues", "depositIssue") or key.endswith("Error"):
                yield where, [message(v) for v in value] if isinstance(value, list) else message(value)
            elif isinstance(value, dict):
                yield from visit(value, where)
            elif isinstance(value, list):
                for i, item in enumerate(value):
                    yield from visit(item, f"{where}[{i}]")
    for row in _rows(now.get("districts")):
        yield from visit(row, "districts." + _tag(row))
    for section in ("world", "politics", "energy", "wilds"):
        yield from visit(now.get(section), section)


def assess(now, prev):
    """Return persistent signals and observed edges, most urgent first."""
    signals = list(_observations(now, prev))
    quests, timers = _special_timers(now)
    for key, (label, left) in timers.items():
        level = "urgent" if left <= 2 else "act" if left <= 10 else "info"
        signals.append(_event("timer:" + key, f"{label}: {left:g} weeks left", level, weeksLeft=left))
    previous = _by(prev.get("alerts"), "id")
    for ident, alert in _by(now.get("alerts"), "id").items():
        if (alert.get("kind") == "deadline" and not alert.get("almostTimeout")
                and not alert.get("blocking") and not alert.get("choices")
                and (ident in timers or (alert.get("widget"), alert.get("summary")) in quests)):
            continue
        key = "alert:" + str(ident)
        level = "urgent" if alert.get("blocking") or alert.get("almostTimeout") else "act"
        prompt = _pick(alert,"kind widget text choices choicesPending closeOnlyVisible economy remaining almostTimeout front")
        signals.append(_event(key, alert.get("summary") or str(ident), level, alertId=ident, prompt=prompt))
        old = previous.get(ident, {})
        def body(row):
            parts = [s for s in row.get("text",[]) if s not in row.get("remaining",[])]
            if row.get("kind") == "story":
                # Live counters remain in the brief. Do not interrupt every time a count ticks.
                return [re.sub(r"\d[\d,.]*", "#", s) for s in parts]
            return parts
        if old and (body(alert)!=body(old) or alert.get("economy")!=old.get("economy")):
            signals.append(_event(key + ":text", "Visible prompt changed.", level, edge=True,
                                  alertId=ident, prompt=prompt))
        if "choices" in old and "choices" in alert:
            def options(row):
                return {k: v.get("enabled") for k, v in _by(row["choices"], "id").items()}
            current = options(alert)
            if current != options(old):
                # All buttons briefly disable while the selected prompt closes.
                # A remaining modal still blocks orders in Monitor.guard.
                changed = level if any(current.values()) or alert.get("almostTimeout") else "act"
                # A panel temporarily masks the same HUD icon. Its expiry remains urgent,
                # but an enabled-state flip isn't a new deadline, with the clock stopped or running.
                if (alert.get("kind") == "tracker" and not alert.get("blocking")
                        and current.keys() == options(old).keys()):
                    changed = "act"
                signals.append(_event(key + ":choices", "Available choices changed.", changed,
                                      edge=True, alertId=ident, prompt=prompt))
    for name, fn in (("world", _world), ("politics", _politics), ("wilds", _wilds), ("energy", _energy)):
        section = _map(now.get(name))
        if name=="world" and now.get("opening"):
            section = dict(section,opening=now["opening"])
        if name=="energy":
            def energy_rows(data):
                return _by([data]+_rows(data.get("otherCities")), "city")
            old_cities = energy_rows(_map(prev.get(name)))
            stopped = {(d["city"], d["ref"]) for d in _rows(now.get("districts"))
                       if d.get("city") and d.get("ref") and
                       d.get("deactivationReasons") == ["DeactivationReason_PlayerChoice"]}
            for ref,city in energy_rows(section).items():
                signals.extend(fn(city, old_cities.get(ref,{}), stopped))
        else:
            signals.extend(fn(section, _map(prev.get(name))))
    for path in dict.fromkeys(re.sub(r"\[\d+\]", "[]", path) for path, _ in _issues(now)):
        signals.append(_event(f"partial:{path}", f"Partial reading: {path}. See errors."))
    signals.extend(_districts(now.get("districts"), prev.get("districts")))
    signals.extend(_abilities(now, prev))
    return sorted(signals, key=lambda r: ("urgent", "act", "info").index(r["severity"]))


def _compact_energy(e):
    result = _pick(e, "city dome")
    result["generator"] = _pick(_map(e.get("generator")),
                                "mode broken power potentialPower powerLimit fuelProduction powerPerResource "
                                "wear wearIncreasing overdriveActive")
    heat = _map(e.get("heat"))
    result["heat"] = _pick(heat, "totalPowerNeeded totalPowerAllocated unallocatedHeatBatches autoAllocate "
                                  "incomplete levelsIncomplete hudBalance hudText hudLastAllocated hudLastDemand "
                                  "chargeHudBalance needBalance needFulfilled needRequired residential "
                                  "workforceByHeatLevel adaptationStatus")
    if "allocations" in heat:
        result["heat"]["levels"] = {r["district"]:r["level"] for r in _rows(heat["allocations"])
                                     if r.get("level") and r.get("district")}
        result["heat"]["belowNeed"] = {
            row["district"]: row["needed"] - row["allocation"] for row in _rows(heat["allocations"])
            if row.get("district") is not None and _num(row.get("allocation"))
            and _num(row.get("needed")) and row["allocation"] < row["needed"]}
    grid = _map(e.get("grid"))
    result.update(_pick(grid, "networks networkError"))
    if "nodes" in grid:
        result["nodes"] = [_pick(n, "district network kind chargeBalance load capacity stockpile storage "
                                "change loadStatus overcharged") for n in _rows(grid["nodes"])]
        if grid.get("incomplete"):
            result["gridIncomplete"] = True
    if "otherCities" in e:
        result["otherCities"] = [_compact_energy(c) for c in _rows(e["otherCities"])]
    return result


def _compact_politics(p):
    result = _pick(p, "city trust council research promises reachedCornerstone")
    if "communities" in p:
        result["communities"] = {}
        for name, r in _by(p["communities"], "community").items():
            item = _pick(r, "size share standing fervor seats utopia")
            if "actions" in r:
                item["possible"] = [a["id"] for a in _rows(r["actions"]) if a.get("possible")]
                item["cooldownWeeks"] = {a["id"]: a["cooldownWeeks"] for a in _rows(r["actions"])
                                         if a.get("cooldownWeeks")}
            result["communities"][name] = item
    return result


def _compact_wilds(w):
    result = _pick(w, "teams constructing trade selection weatherDescriptions")
    local = {}
    selection = _map(w.get("selection"))
    for group, fields in (("territories", "explored inProgress progress difficulty objective"),
                          ("sites", "state built production connected")):
        if isinstance(w.get(group), list):
            local[group] = []
            for row in w[group]:
                if row.get("state") in ("Hidden", "None"):
                    continue
                item = dict(location=_map_label(row), **_pick(row, fields + " " + _LOCAL_WEATHER))
                if row.get("ref") and row["ref"] in selection.values():
                    item["selected"] = True
                local[group].append(item)
    if local:
        result["localWeather"] = local
    for group in ("territories", "trails"):
        if group in w:
            rows = _rows(w[group])
            result[group] = {"seen": len(rows), "inProgress": [
                _pick(r, "ref name type progress difficulty travelWeeksLeft city") for r in rows if r.get("inProgress")]}
    if "territories" in w:
        result["territories"]["objectives"] = [
            _pick(t, "ref name point difficulty explored inProgress explorationWeeks travelWeeksLeft")
            for t in _rows(w["territories"]) if t.get("objective")]
    if "sites" in w:
        result["sites"] = [_pick(s, "ref name territory kind site type state built connected connectedCity networkCity network "
                                 "networkError requiresTrail deactivationReasons mainResource depositLeft "
                                 "depleted extractionWeeksLeft upgrading upgradeProgress")
                           for s in _rows(w["sites"]) if s.get("state") not in ("Hidden", "None") and s.get("built")]
    return result


def brief(now):
    """Compact view. Keys are optional. Consult full snapshots for all options."""
    w = _map(now.get("world"))
    out = _pick(w, "time weather unnaturalDeaths casualties quests resourceSheets hud")
    if "timeline" in now:
        out["timeline"] = now["timeline"]
    if "opening" in now:
        out["opening"] = now["opening"]
    if any(k in w for k in ("cities", "needs", "resources", "population", "statistics")):
        out["cities"] = [dict(c, ref=ref) for ref, c in _cities(w)]
        for c in out["cities"]:
            for field in ("current", "target"):
                if field in c:
                    c[field] = {k: v for k, v in _map(c[field]).items() if _num(v)}
    if "construction" in w:
        out["construction"] = [_pick(r, "target state paused progress weeksLeft city") for r in
                               _rows(w["construction"])]
    if "alerts" in now:
        out["alerts"] = []
        for row in _rows(now["alerts"]):
            alert = _pick(row, "id summary blocking widget kind timed progress remaining almostTimeout choicesPending closeOnlyVisible front economy")
            if row.get("text"):
                alert["preview"] = " · ".join(row["text"])[:320]
            if "choices" in row:
                alert["choices"] = [_pick(r, "id label role enabled coveredBy hold duration card tooltip preview checkOnScreen") for r in _rows(row["choices"])]
            out["alerts"].append(alert)
    for name, compact in (("politics", _compact_politics), ("energy", _compact_energy),
                          ("wilds", _compact_wilds)):
        if name in now:
            out[name] = compact(_map(now[name]))
    if "districts" in now:
        rows = _rows(now["districts"])
        out["districts"] = {"seen": len(rows), "building": [_tag(r) for r in rows if r.get("underConstruction")],
                            "efficiency": {_tag(r): r["efficiencyPct"] for r in rows if _num(r.get("efficiencyPct"))},
                            "workforce": {_tag(r): r["workforce"] for r in rows if _num(r.get("workforce"))},
                            "conditions": {_tag(r): _pick(r, "deactivationReasons wear wearProgress wearIncreasing "
                                                            "broken contaminated doomsayers") for r in rows}}
        if rows and rows[0].get("city"):
            out["districts"]["city"] = rows[0]["city"]
    if "abilities" in now:
        rows = _rows(now["abilities"])
        out["abilities"] = {"active": {row["owner"]: active for row in rows
                            if (active := [a["id"] for a in _rows(row.get("abilities")) if a.get("active")])}}
        out["abilities"]["visible"] = {row["owner"]: {a["id"]: a.get("phaseName", a.get("phase"))
                                      for a in _rows(row.get("abilities"))} for row in rows}
        if rows and rows[0].get("city"):
            out["abilities"]["city"] = rows[0]["city"]
    if issues := dict(_issues(now)):
        out["issues"] = issues
    return out
