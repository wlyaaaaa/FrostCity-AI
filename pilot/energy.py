"""Inspect warm districts, generator wear, Tesla networks and dome construction.

Use energy(allCities=True) to include the other accessible player cities.
Network supply and demand below sum signed district charge balances. Missing
tags, a zero capacity and absent levels need checking on the relevant district
panel. No amount of city-wide reserves proves a district has a working path.

Use heat.hudText and hudBalance for the displayed heat figure, chargeHudText
and chargeHudBalance for the adjacent charge figure. Only the city on screen
has HUD values. The city need account (needBalance) and district allocations
(totalPowerAllocated, totalPowerNeeded) can disagree with the HUD. A 1.7 trace
shows 1620 allocated against 1620 needed and a HUD reading of -60. Do not
infer safety from spare levels or matching totals. fuelProduction and
powerPerResource describe power. Check city stock changes and update periods
for depletion, and grid battery changes for local storage.

Use heat.residential for housing, shelter-bearing districts and mixed uses.
levelIndex is 0 for inactive and 1 through 6 for freezing through comfortable.
Housing at 1–3 has severe exposure. At 4 (chilly), check heat.adaptationStatus
for the embraced cornerstone exemption. At 5–6 housing is livable or warm.
heat.workforceByHeatLevel gives workforce, separate from residents. Missing levels and
missing resident counts are unknown. residentsText comes from a visible heat
map marker or district panel. livingSpace is capacity. Also inspect homelessness
in world.population, and cold workplaces in heat.allocations and
heat.unallocatedDistricts. Ramp up heat based on actual district levels.

heatmap() opens the map. heatmap("up", i=3) changes one district by one step.
Omit i for the city controls ("up", "down", "distribute", "close"). Inspect
the resulting allocations. overdrive(active=False) and auto_heat(active=True)
use the main district panel. For fuel, electrification and mast / pillar
upgrades use the district panel and district ability operations.

grid_open(source=9) opens the real wiring tool. grid_line(9,29,False) previews
disconnecting existing nodes. Inspect mast loads before grid_confirm(9,29,False)
or grid_undo(9,29). Pass connected=True for the reverse operation. grid_exit()
only leaves a clean tool. If a check fails, read energy() and electric_tool
before further input. A preview changes live Connections immediately. Success
requires a closed tool, no pending confirmation and a fresh connection read.
No automatic undo on interruptions. Use the exact localized hover label in
prompt if playing in another language. Each leg frames its own target.
In the Tesla sandbox main city, target district 0 for the generator. Its
grid node belongs to the generator, but hover and heat use the district.
For new masts, grid_open(source, toward=0) lists empty mastSites between
the source and generator. The far edge still needs a separate preview.
Use mast_preview(source, cell)
and review the actual quote, then mast_finish(**ticket, confirm=True) or
mast_finish(**ticket, confirm=False) with the returned ticket fields. A missing
preview identity blocks confirmation. The ticket only binds the observed edit.
upgrade_grid(i, ability) needs a visible ability named in the district panel.

Live 1.7 runs covered heat adjustments, overdrive, mast preview cancellation,
mast construction and a connection between existing nodes. Check network
membership and actual delivery after editing. Disconnection and dome status
still need separate confirmation.
"""

import math

from core import Stop, require
from collections import deque
from controls import frame, key, move, placement_clear
from districts import select
from surface import find, one, press, texts


def _one(items, label):
    rows = list(items)
    require(len(rows) == 1, f"expected one {label}, got {len(rows)}")
    return rows[0]


def _networks(grid):
    groups = {}
    for n in grid["nodes"]:
        key = (n.get("grid"), n.get("network"))
        if key[0] and isinstance(key[1], int) and key[1] >= 0:
            groups.setdefault(key, []).append(n)
    out = []
    for (ref, index), members in groups.items():
        row = {"grid": ref, "network": index, "districts": [n["district"] for n in members]}
        balances = [n.get("chargeBalance") for n in members]
        if all(isinstance(b, (float, int)) for b in balances):
            row.update(supply=sum(max(0, b) for b in balances),
                       demand=sum(max(0, -b) for b in balances), net=sum(balances))
        cells = [n for n in members if n["kind"] == "S3_BatteryHub"]
        row["batteries"] = [n["district"] for n in cells]
        for field in ("stockpile", "storage", "change"):
            if cells and all(field in n for n in cells):
                row[field] = sum(n[field] for n in cells)
        out.append(row)
    return out


def energy(p, city=None, allCities=False):
    """Entire requested city. A pending preview affects all power figures."""
    data = p.read("energy", allCities=allCities, **({} if city is None else {"city": city}))
    for item in [data, *data.get("otherCities", [])]:
        if grid := item.get("grid"):
            grid["byNetwork"] = _networks(grid)
            grid["preview"] = bool(grid["tool"].get("actions"))
    return data


def power_path(p, source, target):
    """Trace one visible route in the selected city. Separate pending wires, construction, load and supply."""
    require(type(source) is int and type(target) is int and source != target, "Use two district numbers")
    scan = p.read("sample", names=["energy", "districts", "time"])
    require(not scan["issues"], f"Check partial readings: {scan['issues']}")
    data = scan["values"]
    city = data["energy"]
    grid = require(city.get("grid"), f"Grid unavailable: {city.get('errors')}")
    require(city.get("selected") and city.get("view") == "city", "Return to the city before tracing a line")
    if grid["tool"].get("actions") or grid["tool"].get("panel"):
        return dict(city=city["city"], preview=True, pending=grid.get("pending"), tool=grid["tool"],
                    message="A preview changes the reported wiring. Inspect it before tracing a committed route.")
    a, b = _node(grid, source), _node(grid, target)
    districts = {d["ref"]: d for d in data["districts"] if d["city"] == city["city"]}
    nodes = {n["district"]: n for n in grid["nodes"]}
    # Connections can be reported on either end. Preserve both load observations.
    neighbours = {i: set() for i in nodes}
    for i, node in nodes.items():
        for link in node.get("connections", []):
            j = link["district"]
            if j in nodes and nodes[j]["ref"] == link["ref"]:
                neighbours[i].add(j)
                neighbours[j].add(i)
    queue, parent = deque([source]), {source: None}
    while queue and target not in parent:
        i = queue.popleft()
        for j in sorted(neighbours[i]):
            if j not in parent:
                parent[j] = i
                queue.append(j)
    path = []
    if target in parent:
        i = target
        while i is not None:
            path.append(i)
            i = parent[i]
        path.reverse()
    pair = [(n.get("grid"), n.get("network")) for n in (a, b)]
    valid = all(g and isinstance(index, int) and index >= 0 for g, index in pair)
    rows = []
    for i in path or [source, target]:
        n = nodes[i]
        d = districts.get(n["districtRef"], {})
        keys = ("kind", "network", "chargeBalance", "load", "capacity", "overcharged", "loadStatus",
                "chargeError", "connectionError", "connections")
        row = {k:n[k] for k in keys if k in n}
        row.update(district=i, underConstruction=d.get("underConstruction"),
                   deactivationReasons=d.get("deactivationReasons"), efficiencyPct=d.get("efficiencyPct"),
                   broken=d.get("broken"))
        rows.append(row)
    heat, generator = city.get("heat", {}), city.get("generator", {})
    return dict(city=city["city"], ticks=scan["ticks"], preview=False, observedPath=path,
                sameNetwork=(pair[0] == pair[1]) if valid else None, nodes=rows,
                networks=[n for n in grid["networks"] if (n["grid"], n["network"]) in pair],
                incomplete=bool(grid.get("incomplete") or grid.get("networkError") or city.get("errors")
                                or any(r["underConstruction"] is None for r in rows)),
                errors=city.get("errors"), networkError=grid.get("networkError"),
                chargeHudBalance=heat.get("chargeHudBalance"), heatHudBalance=heat.get("hudBalance"),
                generatorPower=generator.get("power"), generatorBroken=generator.get("broken"))


def _heat(p, city=None):
    s = p.read("energy")
    require(city is None or city == s["city"], "city changed")
    h = require(s.get("heat"), f"heat unavailable: {s.get('errors')}")
    require(not h.get("incomplete"), "allocation list incomplete")
    return s["city"], h


def _allocation(h, i):
    return _one((row for row in h["allocations"] if row["id"] == i), f"district #{i} allocation")


def _heat_visible(u):
    return bool(find(u, name="HeatMapLegendLeftPanel"))


def heatmap(p, action="open", i=None):
    """Open or close the map, change one heat level or distribute free levels."""
    names = {"down": "AllocateButtonDown", "up": "AllocateButtonUp",
             "distribute": "AllocateButtonDoubleUp"}
    require(action in (*names, "open", "close"), "unknown heat operation")
    require(i is None or action in ("up", "down"), "district requires up or down")
    desired = action != "close"
    u = p.ui()
    if _heat_visible(u) != desired:
        button = one(u, name="OpenHeatMapButton")
        if button.get("checkedPX") is not desired:
            press(p, button, full=True)

        def toggled():
            current = p.ui()
            if _heat_visible(current) == desired and find(current, path=button["path"], checkedPX=desired):
                return current
        u = p.wait(toggled, label="heat map visibility")
    if not desired:
        return {"open": False}
    city, before = _heat(p)
    if action == "open":
        return {"open": True, "heat": before, "controls": {
            k: [b.get("enabled") for b in find(u, name=name, within="TopTemperatureOverlayButtonsBar")]
            for k, name in names.items()}}
    delta = -1 if action == "down" else 1
    if i is None:
        button = one(u, name=names[action], within="TopTemperatureOverlayButtonsBar")
        press(p, button)
    else:
        d = _one(p.read("districts", id=i), f"district #{i}")
        row = _allocation(before, i)
        # Allocation may exceed the displayed adjustment range in severe weather.
        require(row.get("available"), "district heat control unavailable")
        tracker = one(u, district=d["ref"], **{"class": "WBP_HeatLevelTracker_C"})
        name = "IncreaseHeatLevelButton" if delta > 0 else "DecreaseHeatLevelButton"
        button = one(u, owner=tracker["id"], name=name)
        press(p, button, event=require(button.get("boundEvent"), "unbound heat control"))

    def changed():
        _, after = _heat(p, city)
        if i is not None:
            current = _allocation(after, i)
            require(current["ref"] == row["ref"], "allocation owner changed")
            return after if current["allocation"] == row["allocation"] + delta else None
        old = {r["ref"]: r["allocation"] for r in before["allocations"]}
        new = {r["ref"]: r["allocation"] for r in after["allocations"]}
        require(old.keys() == new.keys(), "allocation list changed")
        return after if delta * (sum(new.values()) - sum(old.values())) > 0 else None

    return {"before": before, "after": p.wait(changed, label="heat allocation change")}


def _switch(p, active, section, field, selector):
    require(type(active) is bool, "active must be a boolean")
    s = p.read("energy")
    before = s.get(section, {}).get(field)
    require(type(before) is bool, f"{field} unavailable")
    if active == before:
        return {"unchanged": True, field: before}
    if field == "overdriveActive":
        g = s[section]
        require(g.get("overdriveSupported") and not g.get("overdriveLocked"),
                "generator overdrive unsupported or locked")
        require(not active or g.get("canOverdrive"), "generator cannot start overdrive")
    main = _one((r for r in p.read("districts") if r["id"] == 0), "main district")
    ui = select(p, main["id"])
    button = one(ui, **selector)
    fresh = p.read("energy")
    require(fresh["city"] == s["city"] and fresh.get(section, {}).get(field) == before,
            "generator state changed while opening the panel")
    if field == "overdriveActive":
        require(not fresh[section].get("overdriveLocked"), "overdrive became locked")
    press(p, button, district=main["ref"], full=True)

    def applied():
        after = p.read("energy")
        require(after["city"] == s["city"], "city changed")
        if after.get(section, {}).get(field) == active:
            return after[section]

    return p.wait(applied, label=f"{field}={active}")


def overdrive(p, active):
    """Use the supported engine's actual button. Inspect its tooltip when locked."""
    return _switch(p, active, "generator", "overdriveActive", {"class": "WBP_OverdriveButton_C"})


def auto_heat(p, active):
    return _switch(p, active, "heat", "autoAllocate", {"name": "AutolocateSwitchButton"})


def _grid(p, city=None):
    s = p.read("energy", gridOnly=True)
    require(city is None or s["city"] == city, "city changed")
    grid = require(s.get("grid"), f"grid unavailable: {s.get('errors')}")
    return s["city"], grid


def _node(grid, i):
    rows = [n for n in grid["nodes"] if n["district"] == i]
    require(len(rows) == 1, f"grid node #{i} unresolved; current nodes "
            f"{[n['district'] for n in grid['nodes']]}. {_wiring(grid)}")
    return rows[0]


def _wiring(grid):
    t = grid["tool"]
    if not t["active"]:
        return "Wiring closed. Check energy.grid.nodes before grid_open."
    if not t.get("actions"):
        source = next((n["district"] for n in grid["nodes"] if n["ref"] == t.get("parent")), "?")
        return f"Wiring from #{source}, no preview. Use grid_exit to leave."
    edits = grid.get("pending", [])
    if len(edits) == 1:
        edit = edits[0]
        if ticket := edit.get("ticket"):
            return (f"Pending mast from #{ticket['source']} at cell {ticket['cell']}. "
                    "Use energy.grid.pending[0].ticket with mast_finish to confirm or cancel.")
        if edit.get("source") is not None and edit.get("target") is not None:
            return (f"Pending wire {edit}, confirmable={t.get('confirmable')}. "
                    "Inspect energy before grid_confirm or grid_undo.")
    return f"Pending edits {edits}. Inspect energy.grid.tool.actions and the original preview receipt."


def _connected(src, dst):
    require(src["ref"] != dst["ref"], "select two different nodes")
    require("connections" in src, "source connections unavailable")
    return any(x["ref"] == dst["ref"] for x in src["connections"])


def _edge(src, dst):
    return {"source": src["ref"], "target": dst["ref"]}


def _pair(grid, src, dst):
    a = _node(grid, src["district"])
    b = _node(grid, dst["district"])
    require(_edge(a, b) == _edge(src, dst), "line endpoints changed")
    return _connected(a, b)


def _loads(u):
    """Only the active node trackers. Other pooled map trackers contain sample text."""
    result = []
    for t in find(u, **{"class": "WBP_TeslaMastPowerGridNodeTracker_C"}):
        vals = {}
        for k, name in (("load", "CurrentCapacityText"), ("capacity", "MaxCapacityText")):
            items = find(u, owner=t["id"], name=name)
            if len(items) == 1:
                vals[k] = items[0].get("text")
        if vals:
            result.append({"district": t.get("districtId"), "tracker": t["path"], **vals})
    return result


def _panel(u):
    panel = one(u, enabled=True, **{"class": "WBP_S3_PowerNodeConfirmationTracker_C"})
    area = one(u, owner=panel["id"], name="AreaButton", enabled=True, visibilityAllowsHit=True)
    require(not area.get("obscuredBy") and not area.get("locked"), "confirmation covered")
    return panel["path"]


def _mast_sites(p, city, src, dst):
    """Rank clear source-side options by the longer of the two spans."""
    options = p.read("mast_cells")
    require(options["city"] == city and options.get("source") == src["ref"]
            and options.get("design") == "S3_TeslaMastHub", "mast tool changed")
    board = p.read("cells", city=city)["cells"]
    def center(node):
        tiles = [r for r in board if r.get("district") == node["districtRef"]]
        require(tiles, f"no cells for district #{node['district']}")
        return tuple(sum(r[k] for r in tiles) / len(tiles) for k in ("x", "y"))
    start, end = center(src), center(dst)
    available = set(options["cells"])
    # A footprint estimate, not the limit of a future mast or proof of reach.
    span = max((math.dist(start, (r["x"], r["y"])) for r in board if r["i"] in available), default=0)
    sites = []
    for r in board:
        if r["i"] not in available or any(r.get(k) for k in
                ("district", "construction", "blocked", "frozen", "expanding", "outside")):
            continue
        point = r["x"], r["y"]
        sites.append({"cell": r["i"], "sourceDistance": round(math.dist(start, point)),
                      "targetDistance": round(math.dist(end, point))})
    sites.sort(key=lambda s: max(s["sourceDistance"], s["targetDistance"]))
    best = sites[:8]
    if best:
        rows = p.read("cell_centres", city=city, cells=[s["cell"] for s in best])
        screens = {r["i"]: r["screen"] for r in rows}
        view = p.read("viewport")
        for site in best:
            screen = screens[site["cell"]]
            site.update(screen=screen, inView=placement_clear(screen, view))
            if span:
                site["estimatedFurtherMasts"] = max(0, math.ceil(site["targetDistance"] / span) - 1)
    return {"toward": dst["district"], "mastSites": best, "mastSiteCount": len(sites),
            "observedSourceRadius": round(span), "targetReach": "unverified until grid_line preview"}


def grid_open(p, source, toward=None):
    """Open the mast connection tool, leaving existing lines unchanged."""
    city, grid = _grid(p)
    src = _node(grid, source)
    if toward is not None:
        require(toward != source, "select two different nodes")
        dst = _node(grid, toward)
    if not grid["tool"]["active"]:
        u = select(p, source)
        button = one(u, name="ConnectMastsButton", within="DistrictBottomButtons")
        press(p, button, district=src["districtRef"])
        p.wait(lambda: p.read("electric_tool").get("active"), label="mast wiring tool")
        _, grid = _grid(p, city)
    t = grid["tool"]
    require(t.get("parent") == src["ref"] and t.get("actions") == [], _wiring(grid))
    sites = _mast_sites(p, city, src, dst) if toward is not None else {}
    return {"city": city, "source": src, "loads": _loads(p.ui()), "grid": grid, **sites}


def _hover(p, tool, src, dst, prompt):
    points = p.read("cell_centres", district=dst["districtRef"])
    require(points, f"no cells for target #{dst['district']}; check energy.grid.nodes")
    view = p.read("viewport")
    point = next((t for t in points if placement_clear(t["screen"], view)), None)
    if not point:
        cells = [points[0]["i"]]
        frame(p, cells=cells, tolerance=10)
        point = _one(p.read("cell_centres", cells=cells, district=dst["districtRef"]), "wire target")
    actor = dst["hoverActor"]
    move(p, point["screen"])
    hints = []

    def hovered():
        t = p.read("electric_tool")
        require(t.get("tool") == tool and t.get("parent") == src["ref"] and not t.get("actions"),
                "wiring tool changed")
        if t.get("district") == dst["districtRef"] and t.get("hover") == actor:
            u = p.ui()
            info = find(u, **{"class": "WBP_PowerGridConstructionInfo_C"})
            if len(info) == 1:
                hints[:] = texts(u, info[0])
                if find(u, owner=info[0]["id"], text=prompt):
                    return u

    try:
        return actor, p.wait(hovered, label=f"exact wire target and hint {prompt}")
    except Stop as exc:
        if hints:
            raise Stop(f"{exc}. Target #{dst['district']} showed {hints}") from exc
        raise Stop(f"{exc}. No matching wire hint for #{dst['district']}; check reach or relay sites.") from exc


def grid_line(p, source, target, connected, prompt=None):
    """Preview one existing-node edit. Deliberately leaves the preview open."""
    require(type(connected) is bool, "connected must be a boolean")
    city, initial = _grid(p)
    require(not initial["tool"].get("actions"), _wiring(initial))
    src, dst = _node(initial, source), _node(initial, target)
    require(_connected(src, dst) != connected, "already in requested connection state")
    opened = grid_open(p, source)
    require(opened["city"] == city and _pair(opened["grid"], src, dst) != connected,
            "wiring changed before selection")
    tool = opened["grid"]["tool"]["tool"]
    hint = prompt or ("连接节点" if connected else "断开节点")
    actor, u = _hover(p, tool, src, dst, hint)
    key(p, "IA_Construct", "LeftMouseButton", grid=dst["districtRef"], source=src["ref"], target=actor)

    def queued():
        t = p.read("electric_tool")
        require(t.get("tool") == tool, "wiring tool replaced")
        if t.get("actions"):
            require(t["actions"] == [_edge(src, dst)], "unexpected pending wire")
            return t

    p.wait(queued, label="line preview")
    _, grid = _grid(p, city)
    require(_pair(grid, src, dst) == connected, "connection preview unverified")
    after = p.ui()
    return {"source": source, "target": target, "connected": connected, "preview": True,
            "beforeLoads": _loads(u), "previewLoads": _loads(after), "grid": grid}


def _pending(p, source, target):
    city, grid = _grid(p)
    src, dst = _node(grid, source), _node(grid, target)
    t = grid["tool"]
    require(t.get("actions") == [_edge(src, dst)] and t.get("parent") in (src["ref"], dst["ref"]),
            _wiring(grid))
    return city, src, dst, t


def grid_confirm(p, source, target, connected):
    """Commit a single pending preview once. Never retry an uncertain confirmation."""
    city, src, dst, t = _pending(p, source, target)
    require(type(connected) is bool and _connected(src, dst) == connected,
            "pending connection direction differs")
    panel = _panel(p.ui())
    require(t.get("panel") == panel and t.get("confirmable"), "confirmation unavailable")
    p.write("electric_apply", city=city, tool=t["tool"]["ref"], connected=connected,
            path=panel, **_edge(src, dst))
    p.wait(lambda: not p.read("electric_tool")["active"], label="wiring tool closed")
    p.wait(lambda: not find(p.ui(), **{"class": "WBP_S3_PowerNodeConfirmationTracker_C"}),
           label="confirmation closed")
    _, grid = _grid(p, city)
    require(not grid["tool"]["active"] and _pair(grid, src, dst) == connected,
            "line result unknown after confirmation")
    return {"source": source, "target": target, "connected": connected, "grid": grid}


def grid_undo(p, source, target):
    """Undo exactly the pending preview, never reverse a committed line."""
    city, src, dst, _ = _pending(p, source, target)
    preview = _connected(src, dst)
    key(p, "IA_ExitDistrictPaint", "RightMouseButton", gridUndo=_edge(src, dst))
    p.wait(lambda: not p.read("electric_tool").get("actions"), label="line preview cleared")
    _, grid = _grid(p, city)
    require(not grid["tool"].get("actions") and _pair(grid, src, dst) != preview, "undo unverified")
    return {"source": source, "target": target, "connected": not preview, "grid": grid}


def grid_exit(p):
    _, grid = _grid(p)
    t = grid["tool"]
    require(t.get("parent") and t.get("actions") == [], _wiring(grid))
    key(p, "IA_ExitDistrictPaint", "RightMouseButton", gridExit=t["parent"])
    p.wait(lambda: not p.read("electric_tool")["active"], label="wiring tool closed")
    return {"closed": True}


def mast_preview(p, source, cell, toward=None):
    """Prepare one new mast from a player-selected origin. Read the resulting UI."""
    opened = grid_open(p, source)
    origin = opened["source"]["ref"]
    if toward is not None:
        require(source != toward, "select two different nodes")
        dst = _node(opened["grid"], toward)
    options = p.read("mast_cells")
    require(options["city"] == opened["city"] and options.get("source") == origin
            and options.get("design") == "S3_TeslaMastHub" and cell in options["cells"],
            "not an available mast site for this source")
    frame(p, cells=[cell], tolerance=10)
    point = _one(p.read("cell_centres", city=options["city"], cells=[cell]), "projected mast cell")
    require(not point.get("district"), f"mast cell {cell} already belongs to a district")
    screen, view = point["screen"], p.read("viewport")
    require(placement_clear(screen, view), f"mast cell {cell} moved; recheck view")
    # A tracker can mask the exact center. Probe nearby pixels, never click an adjacent cell.
    for dx, dy in ((0, 0), (0, 1), (0, -1), (1, 0), (-1, 0)):
        step = view["height"] * .008
        move(p, dict(screen, x=screen["x"] + dx * step, y=screen["y"] + dy * step))
        p.sleep(.1)
        if p.read("player_pointer").get("hover", {}).get("ref") == point["ref"]:
            break
    else:
        raise Stop(f"cannot hover mast cell {cell}; inspect player_pointer and mast_cells; no click")
    u = p.ui()
    info = one(u, **{"class": "WBP_PowerGridConstructionInfo_C"})
    quote = texts(u, info)
    key(p, "IA_Construct", "LeftMouseButton", newMast=point["ref"], cell=cell,
        source=origin, tool=options["tool"], city=options["city"])
    t = p.wait(lambda: (v if (v := p.read("electric_tool")).get("actions") else None),
               label="new mast preview")
    edge = _one(t["actions"], "new mast preview action")
    require(t["tool"]["ref"] == options["tool"] and edge.get("source") == origin and edge.get("target"),
            "unexpected mast preview")
    ticket = {"source": source, "cell": cell, "target": edge["target"], "site": point["ref"]}
    after = p.ui()
    preview = {"ticket": ticket, "hoverTexts": quote, "previewLoads": _loads(after), "preview": True,
               "tool": t, "previewCells": p.read("cells", cells=[cell])}
    if toward is not None:
        next_leg = p.read("mast_cells")
        if next_leg.get("source") == edge["target"] and next_leg["tool"] == options["tool"]:
            tiles = p.read("cell_centres", district=dst["districtRef"])
            if tiles:
                preview["targetCellsInNextRange"] = [r["i"] for r in tiles if r["i"] in next_leg["cells"]]
    return preview


def mast_finish(p, source, cell, target, site, confirm):
    """Confirm only a uniquely identified new mast, or discard its pending action."""
    require(type(confirm) is bool, "confirm must be a boolean")
    city, grid = _grid(p)
    t = grid["tool"]
    edge = {"source": _node(grid, source)["ref"], "target": target}
    require(target and site and t.get("actions") == [edge], _wiring(grid))
    if grid.get("pending"):
        edit = grid["pending"][0]
        require("ticket" not in edit or edit["ticket"] ==
                dict(source=source, cell=cell, target=target, site=site), _wiring(grid))
    tile = _one(p.read("cells", cells=[cell])["cells"], "mast cell")
    require(tile["ref"] == site, "mast site changed")
    if not confirm:
        key(p, "IA_ExitDistrictPaint", "RightMouseButton", gridUndo=edge)
    else:
        panel = _panel(p.ui())
        require(t.get("panel") == panel and t.get("confirmable"), "mast confirmation unavailable")
        p.write("electric_apply", city=city, tool=t["tool"]["ref"], path=panel,
                cell=cell, newMast=site, **edge)

    def landed():
        tool = p.read("electric_tool")
        if tool.get("actions") or (confirm and tool["active"]):
            return
        state = p.read("cells", cells=[cell])
        current = _one(state["cells"], "mast cell")
        require(state["city"] == city and current["ref"] == site, "mast site changed")
        if not confirm:
            if not current.get("district") and not current.get("construction"):
                return {"cancelledPreview": True, "cell": current}
        elif current.get("district"):
            d = _one((d for d in p.read("districts") if d["ref"] == current["district"]), "built mast")
            require(d["type"] == "S3_TeslaMastHub", "unexpected district after placement")
            return {"district": d, "cell": current}
        elif current.get("construction"):
            return {"construction": current["construction"], "cell": current}
    result = p.wait(landed, label="mast site after preview; check energy and cells before more input")
    _, result["grid"] = _grid(p, city)
    require(not result["grid"]["tool"].get("actions"), "new pending edits; inspect energy.grid")
    return result


def upgrade_grid(p, i, ability):
    """Request a mast or pillar upgrade through the currently displayed district ability."""
    name = ability.removeprefix("DA_")
    require(name in {"TeslaMast_Upgrade_01_Ability", "S3_WindshieldToPillarUpgrade_Ability",
                     "S3_UpgradePillarChargeLevel2", "S3_UpgradePillarChargeLevel3"},
            "unknown grid upgrade")
    d = _one(p.read("districts", id=i), "upgrade district")
    u = select(p, i)
    button = _one((n for n in find(u, px=True) if n.get("abilityOwner") == d["actor"]
                   and n.get("ability", "").removeprefix("DA_") == name), "upgrade ability")

    def observe():
        s = p.read("energy")
        n = _node(require(s.get("grid"), "grid unavailable"), i)
        pillar = next((r for r in s.get("dome", []) if r["district"] == i), {})
        return {"city": s["city"], "kind": n["kind"], "upgraded": n.get("upgraded"),
                "level": pillar.get("level"), "capacity": n.get("capacity"),
                "storage": n.get("storage"), "building": pillar.get("building")}

    old = observe()
    press(p, button, full=True, district=d["ref"])

    def effect():
        now = observe()
        require(now["city"] == old["city"], "city changed")
        if now["building"] and not old["building"]:
            return {"started": True, "current": now}
        if ((name.startswith("TeslaMast") and now["upgraded"] and not old["upgraded"])
                or ("ToPillar" in name and now["kind"] == "S3_DomePillar" != old["kind"])
                or ("ChargeLevel" in name and now["level"] == int(name[-1]) != old["level"])):
            return {"before": old, "after": now}
    return p.wait(effect, label="grid upgrade or construction, inspect panel on timeout")


OPS = {fn.__name__: fn for fn in (energy, power_path, heatmap, auto_heat, overdrive, grid_open, grid_line,
                                  grid_confirm, grid_undo, grid_exit, mast_preview, mast_finish,
                                  upgrade_grid)}
