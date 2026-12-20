"""Read-only short reports and live choices. Confirm eligibility and costs at the actual control."""
from collections import Counter

from core import require
from state import _pick, _map


def compact(report, sections=(), limit=8):
    """Retain timestamps and incomplete readings even in the shortest view."""
    require(type(limit) is int and limit > 0, "positive row limit required")
    result = _pick(report, "ts seq mode errors ageSeconds service current interrupted handoff inflight")
    state = report.get("state", {})
    result.update(_pick(state, "time issues opening"))
    if state.get("issues"):
        result["errors"] = _map(result.get("errors")) | state["issues"]
    if plague := _map(state.get("casualties")).get("plague"):
        result["plague"] = plague
    if "quests" in state:
        result["quests"] = [_pick(q, "name timerText weeksLeft objectives") for q in state["quests"]]
    if "abilities" in state:
        skills = state["abilities"]
        result["abilities"] = _pick(skills, "city active")
        if "visible" in skills:
            result["abilities"]["visibleCounts"] = dict(Counter(
                name for items in skills["visible"].values() for name in items))
    energy = _map(state.get("energy"))
    if heat := energy.get("heat"):
        result["heat"] = dict(_pick(heat, "hudBalance hudLastAllocated hudLastDemand totalPowerAllocated "
                                          "totalPowerNeeded needFulfilled needRequired"), city=energy.get("city"))
    grids = [energy, *energy.get("otherCities", [])]
    result["charge"] = [
        dict(city=e.get("city"), hudBalance=_map(e.get("heat")).get("chargeHudBalance"),
             networks=[_pick(n, "network ChargeStockpile ChargeBalance") for n in e.get("networks", [])])
        for e in grids if e.get("networks") or "chargeHudBalance" in _map(e.get("heat"))]
    result["death"] = {k: _pick(_map(report.get(k)), "counterState displayedUnnaturalDeaths "
                                "meterCount week gameTimeTicks ts")
                       for k in ("meter","firstPositiveDisplay","firstPositiveSource")}
    for group in ("active","changes"):
        if group not in report:
            continue
        rows = report[group]
        if group=="changes":
            rows = list(reversed(rows))
        rows = sorted(rows, key=lambda e: ("urgent","act","info").index(e["severity"]))
        result[group] = []
        for event in rows[:limit]:
            item = _pick(event,"seq severity summary observedWeeks rising alertId")
            item.update(_pick(_map(event.get("prompt")), "choicesPending closeOnlyVisible front"))
            if group=="changes" and (prompt:=event.get("prompt")):
                item["preview"] = " · ".join(prompt.get("text",[]))[:320]
                item.update(_pick(prompt, "economy"))
                item["options"] = [_pick(c,"label role enabled coveredBy hold card") for c in prompt.get("choices",[])]
            result[group].append(item)
        if len(rows)>limit:
            result[group+"Omitted"] = len(rows)-limit
    cities = []
    for c in state.get("cities", []):
        short = _pick(c,"id name cityType selected main population homeless temperatureC")
        short["free"] = c.get("workforce",{}).get("available")
        short["hunger"] = _map(c.get("risk")).get("Hunger")
        short["sickness"] = _map(c.get("risk")).get("Sickliness")
        short["needs"] = {k:_pick(n,"required fulfilled balance coveragePct") for k,n in c.get("needs",{}).items()
                          if k in ("Nourishment","Shelter","Heating") or (n.get("balance") or 0)<0}
        short["resources"] = {k:_pick(row,"stock limits change periodDays supply demand targetBalance "
                                          "reserveDaysAtLastChange coverageBasis gapWeekRange nextBuild unmetNow")
            for k,row in c.get("resources",{}).items()
            if "stock" in row or "targetBalance" in row or any(row.get(key) for key in ("change", "supply", "demand"))}
        cities.append(short)
    result.update(cities=cities, alerts=state.get("alerts"), research=_map(state.get("politics")).get("research"),
                  council=_map(state.get("politics")).get("council"),
                  teams=_map(state.get("wilds")).get("teams"), construction=state.get("construction"))
    for name in sections:
        result[name] = state.get(name)
    return result


def _tiles(p, around, rings, city, detail):
    require(around is None or isinstance(around,list) and around and all(type(i) is int for i in around),
            "around must be a list of cell numbers")
    require(type(rings) is int and rings >= 0, "rings must be nonnegative")
    # Ask for inexpensive geometry before inspecting just the selected neighbourhood.
    dist = {}
    if around:
        board = p.read("cells", city=city, geometry=True)
        graph = {r["i"]:r["nb"] for r in board["cells"]}
        fringe = set(around)
        require(fringe <= graph.keys(), "unknown seed cell")
        for step in range(rings+1):
            dist.update(dict.fromkeys(fringe,step))
            fringe = {j for i in fringe for j in graph[i] if j in graph and j not in dist}
            if not fringe:
                break
    grid = p.read("cells", city=city, cells=sorted(dist) if around else None)
    if around:
        require(grid["city"]==board["city"], "selected city changed")
    districts = p.read("districts", city=grid["city"])
    names = {r["ref"]:r["label"] for r in districts}
    rows = grid["cells"]
    owners = {r["i"]:r.get("district") for r in (board["cells"] if around else rows)}
    result = []
    for row in rows:
        i = row["i"]
        item = dict(row) if detail else _pick(row, "i nb frozen outside expanding blocked selectable preview")
        if not detail:
            if row.get("district"):
                item["district"] = names.get(row["district"], row["district"])
            if row.get("construction"):
                item["construction"] = True
            if row.get("deposits"):
                item["deposits"] = [_pick(d,"type amount") for d in row["deposits"]]
        if around:
            item["ring"] = dist[i]
        item["adjacent"] = sorted({names.get(v,v) for j in row["nb"] if (v:=owners.get(j))})
        result.append(item)
    result.sort(key=lambda r:(r.get("ring",0),r["i"]))
    return result, dict(city=grid["city"], totalCells=grid["total"])


def _ideas(p, detail, city):
    from politics import politics
    data = politics(p, ideas=True, city=city, ui=False)
    rows = []
    for idea in data.get("ideas",[]):
        if detail:
            rows.append(idea)
            continue
        if not (idea.get("available") and idea.get("unlocked")):
            continue
        for variant in idea.get("choices",[]):
            if variant.get("researched") is False and variant.get("blocked") is False:
                rows.append(dict(_pick(idea,"topic category radical radicalIdea"),
                                 **_pick(variant,"community outcome")))
    return rows, _pick(data,"city research errors issues gameTimeTicks")


def _wild(p, kind, detail, city):
    data = p.read("wilds", detail=True, city=city)
    rows = []
    for row in data.get(kind,[]):
        if row.get("state") == "Hidden":
            continue
        if detail:
            rows.append(row)
        elif kind=="sites":
            rows.append(_pick(row,"ref name state territory type kind built mainResource connected "
                             "networkError requiresTrail deactivationReasons extractionWeeksLeft"))
        elif not row.get("explored"):
            rows.append(_pick(row,"ref name difficulty objective charted possibleResources "
                             "explorationWeeks inProgress travelWeeksLeft"))
    return rows, _pick(data,"teams errors issues")


def options(p, kind, match=None, text=None, offset=0, limit=8, detail=False, city=None,
            around=None, rings=1):
    """Page live choices by exact fields and optional case-insensitive text."""
    require(type(limit) is int and limit>0 and type(offset) is int and offset>=0, "invalid page")
    require(match is None or isinstance(match,dict), "match must be an object")
    require(around is None or kind=="cells", "around applies only to cells")
    if kind=="cells":
        rows,meta = _tiles(p, around, rings, city, detail)
    elif kind=="ideas":
        rows,meta = _ideas(p, detail, city)
    else:
        require(kind in ("territories","sites"), "kind: cells, ideas, territories, sites")
        rows,meta = _wild(p, kind, detail, city)
    if text:
        rows = [r for r in rows if text.casefold() in str(list(r.values())).casefold()]
    for k,v in (match or {}).items():
        rows = [r for r in rows if k in r and (v in r[k] if isinstance(r[k],list) else r[k]==v)]
    return dict(kind=kind, matched=len(rows), offset=offset, rows=rows[offset:offset+limit], **meta)


OPS = {"options":options}
