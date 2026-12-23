"""Frostland player operations. Pass current references from wilds(p), never old saves.

    frostland(p)
    area = wilds(p)
    focus_wild(p, territory_ref)
    expedition(p, territory_ref)           # after reading the costs and risks
    route = trail_plan(p, site_ref)
    # Choose an enabled exit from route["exits"]. Use its ref, never a cell number.
    preview = trail_preview(p, ref=site_ref, start=exit_ref, fromSite=True)
    quote = trail_quote(p)
    trail_confirm(p, quote["order"])       # inspect the intended ends and visible marker first
    trail_cancel(p, trail_ref, max_progress=0)

Coordinates are world X,Y,Z. Use camera(p, ..., points=...) in the frostland.
A plan is a straight-line guide. Terrain, snapping, cursor hits, the chosen
destination and the completed connection must be checked in game. New queue
entries prove construction began. A refund is never assumed.
Check exits before using the nearest one. Its closest Old Waystation may
have no logistics district. A frontOnly exit requires an approach from
the front. Inspect the city center and actual exit position before choosing
the last waypoints. A site with a Connect Trails button can instead
start the line with outpost(p, ref, "trail"). Once started there, preview
route["fromSite"] without a site target, ending at the city exit. For
manual travel in the other direction begin at the enabled exit point and
supply target=site_ref on the last leg. Keep the same Pilot service for
the entire preview and payment. Its order identifies the site button or
final site hover, the selected exit and the actual confirmation marker.
The marker can be short of the exit. Only later wilds readings establish
physical connectivity (connected), production and eventual deliveries.
For a fresh trail preview with known endpoints, use trail_preview(p,
ref=site_ref, start=exit_ref, fromSite=True) instead of opening the tool
and copying waypoints. Use fromSite=False to begin at the city. Inspect
the result and trail_quote separately. This shortcut never confirms.

A payable partial line (canBuild=true, finished=false) is not a connection.
To join two legs, use trail_preview(points=...) from each end. Inspect the
visible marker and the remaining points. To pay only up to that marker,
explicitly pass its X,Y as junction to trail_quote. Review the cost of each
leg separately. Reuse the same junction for the other leg and compare its
endNode with the first route's nodes and joinedAtEnd. An empty joinedAtEnd
means no previous line was observed there. Check wilds after completion.

wilds.errors reports failed groups. Missing values are unknown. Site refs are
site components, distinct from their optional outpost refs. connectedCity is
an assignment, network is the physical route to that city or the main city.
Check weather, deactivation reasons, stocks and panel labels for actual flows.
Travel time is a path estimate, not a guaranteed team return date. Inspect
the active settlement choices for upgrades, warmth costs and storm effects.

Use state.wilds.localWeather in brief.json for the front, wilds for individual
refs. selection identifies the current focus. weatherDescriptions contains
HUD descriptions keyed by observed storm tag, separate from local effects.
weather, weatherLevel and storm (level > 0) describe the local territory,
site or outpost. On outpost rows, siteWeather, siteWeatherLevel and siteStorm
describe the separate pin. choiceWeather, choiceWeatherLevel, choiceStorm and
choiceDeactivationReasons refer to the story or digging choice's own actor.
Missing is unknown. A storm can be visual only.
Check siteDeactivationReasons for the site and deactivationReasons for the
built post. Recheck the actual controls on focus_wild. After weather clears,
resuming an interrupted expedition may require manual dispatch. Check automatic
outpost recovery against production, other stops and the connection.

For transport, open a colony's city card, call transfer_open(p, "people" or
"resources"), inspect the actual labels and paths in transfer_view(p), adjust
one named row with transfer_edit and submit its final review with transfer.
Check draft direction and quantities in-game before submitting. The transfer
command verifies the unordered city pair before dispatch and checks the
directional amount only afterwards. A renamed
city or duplicate label can require a manual UI review and a surface action.
For independent colonies use trade_action with an exact button and the current
review. Check for requests, counteroffers and deadlines after every step.
Panel changes are UI evidence only. Use current trade, stock and people readback
for deliveries. The game controls availability and event choices.

The 1.7 live checks include a ten-chunk order and zero-progress cancellation,
an expedition, three story sites and a four-chunk coal route that entered
construction and then supplied the city.
Settlement upgrades and colony controls still need a live check.
"""

import math
import re

from controls import frame, inside, key, move, placement_clear
from core import Stop, require
from surface import _branch, economic_entries, enabled, find, one, press, texts


def _match(rows, ref, label):
    found = [x for x in rows if x.get("ref") == ref]
    require(ref and len(found) == 1, f"no unique current {label} {ref}")
    return found[0]


def _group(data, name):
    require(isinstance(data.get(name), list),
            f"{name} unavailable: {data.get('errors', {}).get(name)}")
    return data[name]


def wilds(p, city=None):
    """Full frontier. Sites and territories use different reference types."""
    return p.read("wilds", detail=True, **({"city": city} if city else {}))


def _panels(ui):
    return [r["class"] for r in ui["nodes"] if r["id"] in ui.get("blockers", [])]


def _hud(ui, **criteria):
    rows = find(ui, px=True, **criteria)
    require(len(rows) == 1 and enabled(ui, rows[0]),
            f"{criteria} unavailable; blockers={_panels(ui)}. Check ui and alerts before continuing")
    return rows[0]


def frostland(p, enter=True):
    """Enter the map or return to the city. Close any blocking panel first."""
    require(type(enter) is bool, "enter must be boolean")
    target = "frostland" if enter else "city"
    control = dict(within="GoToFrostlandButtonContainer", name="CircularIconHUDButton")
    ui, view = p.ui(), p.read("cities").get("view")
    changed = view != target
    if changed:
        button = _hud(ui, **control)
        require(view in ("city", "frostland") and button.get("checkedPX") is (not enter),
                f"view={view}, toggle in transition. Recheck cities.view before switching")
        press(p, button, full=True)

    def arrived():
        nonlocal ui, view
        ui, view = p.ui(), p.read("cities").get("view")
        return view == target and ui.get("frostland") is enter
    if changed or ui.get("frostland") is not enter:
        try:
            p.wait(arrived, timeout=4, label=target + " view and HUD")
        except Stop as e:
            raise Stop(f"{e}; view={view}, blockers={_panels(ui)}. Check ui and alerts") from e
    return {"frostland": enter, "changed": changed, "view": view,
            "selection": p.read("wild_selection"), "blockers": _panels(ui)}


def _move_to(p, point):
    def settle():
        screen, = p.read("project_route", points=[point])
        view = p.read("viewport")
        if not inside(screen, view, margin=.17) or not placement_clear(screen, view):
            return
        move(p, screen)
        p.sleep(.12)
        if p.read("project_route", points=[point]) == [screen]:
            return screen
    return p.wait(settle, label=f"stable projection of {point}. Use frame or zoom away from HUD margins")


def _selected(p, field, ref):
    current = p.read("wild_selection")
    return current.get(field) == ref and (field != "territory" or not current.get("site"))


def _wild_panel(ui, root):
    rows = _branch(ui, root)
    return {"class": root["class"], "path": root["path"],
            "labels": [{"name": r["name"], "text": r["text"]} for r in rows if r.get("text")],
            "economy": list(economic_entries(rows).values()),
            "controls": [dict(name=r["name"], path=r["path"], candidate=enabled(ui, r),
                              hold=r.get("requiresHold"), labels=texts(ui, r),
                              **({"tooltip": r["tooltip"]} if r.get("tooltip") else {}))
                         for r in rows if r.get("px")]}


_STORY_PANELS = {"WBP_BasicStorySitePanel_C", "WBP_DiggingSiteExpeditionPanel_C",
                 "WBP_DilemmaSiteChoicesWidget_C", "WBP_FL_AdditionalChoicesList_C"}


def close_wild(p):
    """Close an open non-story Frostland territory/outpost selection panel."""
    ui = p.ui()
    panels = [r for r in find(ui, wildPanel=True) if r.get("class") not in _STORY_PANELS]
    if not panels:
        return {"closed": False, "unchanged": True}
    require(len(panels) == 1, f"multiple wild panels open: {[r['class'] for r in panels]}")
    root = panels[0]
    rows = _branch(ui, root)
    buttons = [r for r in rows if r.get("name") == "CloseButton" and r.get("px") and enabled(ui, r)]
    require(len(buttons) == 1, f"cannot uniquely close {root['class']}; inspect ui")
    press(p, buttons[0], full=True)
    p.wait(lambda: not find(p.ui(), path=buttons[0]["path"]), label=f"closed {root['class']}")
    return {"closed": True, "panel": root["class"]}


def focus_wild(p, ref, point=None):
    """Open a revealed territory or site. Pass an offset world point to avoid pins."""
    ui = p.ui()
    require(ui.get("frostland") and p.read("cities").get("view") == "frostland",
            f"enter the frostland first; blockers={_panels(ui)}")
    data = p.read("wilds")
    territory = any(x["ref"] == ref for x in _group(data, "territories"))
    field = "territory" if territory else "site"
    row = _match(_group(data, "territories" if territory else "sites"), ref, field)
    if not _selected(p, field, ref):
        if ui.get("blockers") and not p.read("trail_tool")["active"]:
            wild_ids = {r["id"] for r in find(ui, wildPanel=True) if r.get("class") not in _STORY_PANELS}
            if wild_ids and set(ui["blockers"]) <= wild_ids:
                close_wild(p)
                ui = p.ui()
        require(not ui.get("blockers") and not p.read("trail_tool")["active"], f"inspect blockers={_panels(ui)} and trail_tool")
        point = require(point or row.get("point"), "no usable world point")
        screen, = p.read("project_route", points=[point])
        view = p.read("viewport")
        if not inside(screen, view, margin=.17) or not placement_clear(screen, view):
            frame(p, points=[point], x=50, y=50, tolerance=8)
        focus = {field: ref, "point": point, "screen": _move_to(p, point)}
        pins = find(p.ui(), px=True, wildRef=ref)
        if pins:
            require(len(pins) == 1, "ambiguous wilds pin")
            _activate(p, pins[0], focus=focus)
        else:
            if not territory:
                p.wait(lambda: (p.read("player_pointer", wilds=True).get("site") or {}).get("ref") == ref,
                       timeout=.9, label="hover on site without a matching pin")
            key(p, "IA_ActorSelection", "LeftMouseButton", **focus)
        p.wait(lambda: _selected(p, field, ref), label=f"selected {field}")
        ui = p.ui()
    if row.get("kind") == "outpost" and not find(ui, wildPanel=True):
        ui = p.wait(lambda: u if find(u := p.ui(), wildPanel=True) else None, label="outpost panel")
    if territory and row.get("explored") is False:
        panel = {"class": "WBP_UnexploredTerritoryPanel_C", "wildPanel": True}
        if not find(ui, **panel):
            ui = p.wait(lambda: u if find(u := p.ui(), **panel) else None, label="territory panel")
        require(one(ui, **panel).get("wildRef", ref) == ref, "territory panel changed")
    require(_selected(p, field, ref), "wilds selection changed while reading panel")
    return {"selection": {field: ref}, "state": row, "texts": texts(ui),
            "panels": [_wild_panel(ui, r) for r in find(ui, wildPanel=True)]}


def _selected_press(p, field, ref, name):
    ui = p.ui()
    require(_selected(p, field, ref), f"select the requested {field} first")
    panel = one(ui, wildPanel=True)
    require(panel.get("wildRef", ref) == ref, "panel target changed")
    rows = _branch(ui, panel)
    buttons = find({"nodes": rows}, name=name, px=True)
    if len(buttons) != 1 or not enabled(ui, buttons[0]):
        errors = [r.get("text") for r in rows if r.get("shown") and "Error" in r["name"]]
        available = [r["name"] for r in rows if r.get("px") and enabled(ui, r)]
        raise Stop(f"{name} unavailable; errors={errors}, candidates={available}")
    _activate(p, buttons[0], selection={field: ref})


def _activate(p, button, **kwargs):
    press(p, button, **({"hold": True} if button.get("requiresHold") else {"full": True}), **kwargs)


def expedition(p, ref, recall=False):
    """Dispatch/resume or recall an expedition from the selected territory panel."""
    def read():
        return _match(_group(p.read("wilds"), "territories"), ref, "territory")
    before = read()
    require(before.get("explored") is False and before.get("inProgress") is recall,
            "already explored or expedition state changed")
    _selected_press(p, "territory", ref, "CancelExpeditionButton" if recall else "BeginExpeditionButton")

    def changed():
        item = read()
        if item.get("inProgress") is (not recall) or item.get("explored"):
            return item
    after = p.wait(changed, label="expedition state (check any new confirmation)")
    return {"before": before, "after": after}


def outpost(p, ref, action):
    """Use a selected site's visible controls. Connection buttons only enter preview."""
    names = {"build": "ConstructOutpostButton", "trail": "ConnectTrailsButton",
             "skyway": "ConnectSkywaysButton", "toggle": "ActivateDeactivateDistrictButton",
             "colonyLink": "ConnectButton", "colonize": "ColonizeButton"}
    require(action in names, f"choose from {list(names)}")
    data = p.read("wilds")
    before = _match(_group(data, "sites"), ref, "site")
    link = action in ("trail", "skyway", "colonyLink")
    tool = p.read("trail_tool")
    try:
        require(not tool["active"], "inspect the current trail preview first")
        if action == "build":
            require(before.get("built") is False, "already built or not a known outpost")
        if action == "toggle":
            require(before.get("built") and "deactivationReasons" in before, "unknown outpost status")
        _selected_press(p, "site", ref, names[action])
    except Stop as e:
        state = {k: before.get(k) for k in ("name", "state", "built", "requiresTrail", "connected")}
        raise Stop(f"{e}; {state}, selection={data.get('selection')}, routes building={data.get('constructing')}, "
                   f"tool={tool}. Check focus_wild panels for ConnectionErrorText and available buttons") from e

    def result():
        if link:
            tool = p.read("trail_tool")
            return tool if tool["active"] else None
        after = _match(_group(p.read("wilds"), "sites"), ref, "site")
        if action == "toggle":
            reasons = after.get("deactivationReasons")
            return after if reasons is not None and reasons != before["deactivationReasons"] else None
        if action == "build":
            return after if after.get("built") is True else None
        if after["state"] != before["state"]:
            return after
    after = p.wait(result, label=f"site {action} (check wilds, alerts and trail_tool before retrying)")
    if link:
        p.trail_points = []
        p.trail_origin = after, {"site": ref, "fromSite": True}
    return after


def _trail_exits(p, city, candidates, end):
    """Nearby logistics cells are map evidence, not a test of endpoint availability."""
    city = city or _main(p.read("cities")["cities"])["ref"]
    board = p.read("cells", city=city)
    stations = [c for c in board["cells"]
                if any(d.get("type") == "Deposit_Logistics" for d in c.get("deposits", []))]
    districts = {d["ref"]: d for d in p.read("districts", city=board["city"])} if stations else {}
    exits = {}
    for v in candidates:
        pt = v["point"]
        xyz = tuple(pt[k] for k in ("X", "Y", "Z"))
        if xyz in exits:
            continue
        distance = math.hypot(pt["X"] - end["X"], pt["Y"] - end["Y"])
        entry = exits[xyz] = {**v, "distance": round(distance),
                              "estimatedChunks": max(1, math.ceil(distance / 34000))}
        if stations:
            def gap(c):
                return math.hypot(pt["X"] - c["x"], pt["Y"] - c["y"])
            cell = min(stations, key=gap)
            owner = districts.get(cell.get("district"), {})
            entry["nearestWaystation"] = {
                "cell": cell["i"], "distance": round(gap(cell)), "district": owner.get("id"),
                "occupied": bool(cell.get("district") or cell.get("construction")),
                **{k: owner[k] for k in ("type", "underConstruction", "deactivationReasons") if k in owner}}
    return sorted(exits.values(), key=lambda e: e["distance"])


def trail_plan(p, ref, city=None, start=None, chunks=None):
    """Return adjustable world waypoints and screen projections for a known site."""
    data = wilds(p, city)
    end = _match(_group(data, "sites"), ref, "site").get("point")
    require(end, "site location unavailable")
    candidates = [v for v in _group(data, "endpoints") if v.get("point")]
    if start is not None:
        first = _match(candidates, start, "city endpoint (use exits[].ref, not a cell number):")
    else:
        require(candidates, "no city endpoint in view data")
        first = min(candidates, key=lambda v: sum((v["point"][k] - end[k]) ** 2 for k in ("X", "Y")))
    begin = first["point"]
    # 34k is an initial waypoint spacing for the observed map, not a cost rule.
    distance = math.hypot(begin["X"] - end["X"], begin["Y"] - end["Y"])
    if chunks is None:
        chunks = max(1, math.ceil(distance / 34000))
    require(type(chunks) is int and chunks > 0, "positive waypoint count required")
    points = [{k: begin[k] + (end[k] - begin[k]) * i / chunks for k in ("X", "Y", "Z")}
              for i in range(chunks + 1)]
    exits = _trail_exits(p, city, [first, *candidates], end)
    screen = p.read("project_route", points=points)
    view = p.read("viewport")
    return {"city": city, "start": first["ref"], "target": ref, "points": points, "fromSite": points[-2::-1],
            "exits": exits, "screen": screen,
            "outsideMargins": [i for i, s in enumerate(screen)
                               if not inside(s, view, .17) or not placement_clear(s, view)]}


def trail_start(p):
    """Open the trail tool. For a skyway use its own visible button."""
    ui = p.ui()
    tool = p.read("trail_tool")
    require(not tool["active"], f"inspect existing trail_tool before continuing: {tool}")
    require(ui.get("frostland"), f"frostland view required; blockers={_panels(ui)}")
    button = _hud(ui, name="Trails")
    require(button.get("checkedPX") is False, "unexpected trail toggle")
    p.trail_origin = None, {}
    press(p, button, full=True)
    return p.wait(lambda: (t if (t := p.read("trail_tool"))["active"] else None),
                  label="trail preview active")


def _exit(p, tool, point, check_marker=False):
    data = wilds(p, tool["city"])
    exits = [e for e in _group(data, "endpoints") if e.get("point") and e.get("enabled")]
    # Multiple components can share a pin. Use its world location for the match.
    matches = [e for e in exits if e["point"] == point]
    require(matches, "not an enabled city exit. Use the point from trail_plan.exits")
    if check_marker:
        def distance(e):
            return math.hypot(*(tool["marker"][k] - e["point"][k] for k in ("X", "Y")))
        require(all(distance(e) > distance(matches[0]) for e in exits if e not in matches),
                "end marker nearer another exit or ambiguous. Inspect trail_tool and trail_discard")
    return matches[0]


def _ends(p, tool, origin, points, index, endpoint, hovered):
    require(tool.get("city") and tool.get("visual") and tool.get("marker") and tool.get("panel"),
            "missing trail end marker. Inspect trail_tool before discarding")
    require(index == len(points)-1 and tool["finished"],
            f"trail did not finish at the requested end. Check trail_tool and trail_discard. Marker={tool['marker']}")
    if origin.get("fromSite"):
        require(not hovered, f"hovering {hovered} instead of the city exit")
        selected = _exit(p, tool, points[-1], check_marker=True)
        return {**origin, "exit": selected}
    require(origin.get("exit") and endpoint and hovered == endpoint,
            "unverified site or city exit. Use trail_discard then preview from the site or specify target")
    return {**origin, "site": hovered, "fromSite": False}


def trail_preview(p, points=None, target=None, ref=None, start=None, fromSite=False, city=None, chunks=None):
    """Paint waypoints. A last hover is evidence of cursor position only, never a snap guarantee."""
    if ref or start:
        require(ref and start and points is None and target is None and type(fromSite) is bool,
                "pass both site ref and city endpoint start instead of points and target")
        tool = p.read("trail_tool")
        require(not tool["active"], f"inspect existing trail_tool before continuing: {tool}")
        require(p.ui().get("frostland"), "enter the frostland first")
        route = trail_plan(p, ref, city, start, chunks)
        exit_row = _match(route["exits"], start, "city exit")
        if fromSite:
            require(exit_row.get("enabled") is True, "choose an enabled trail_plan exit")
        if route["outsideMargins"]:
            shot = frame(p, points=route["points"], x=55, y=48, tolerance=4)
            require(all(inside(s, shot["viewport"], .17) and placement_clear(s, shot["viewport"])
                        for s in shot["after"]),
                    "route too wide for this view, zoom out or preview in sections")
        if fromSite:
            focus_wild(p, ref)
            tool = outpost(p, ref, "trail")
            require(tool.get("started") and not tool["chunks"], "inspect the site's starting point")
            points = route["fromSite"]
            # Opening the tool can move the camera even when the pin was clear.
            frame(p, points=route["points"], x=44, y=58, tolerance=3)
        else:
            # In 1.7.1, city PXTrailEndpointComponent.enabled activates only after trail_start() opens the tool.
            started_tool = trail_start(p)
            require(not started_tool["started"], "inspect the existing starting point")
            try:
                _exit(p, started_tool, route["points"][0])
            except Stop:
                trail_discard(p)
                raise
            points, target = route["points"], ref
    else:
        require(not fromSite and city is None and chunks is None, "provide site ref and endpoint start")
    require(points, "no points specified")
    start = p.read("trail_tool")
    require(start["active"], "open a trail tool first")
    require(not start["finished"], "drawing finished. Inspect endpoints and trail_quote before any further input")
    prior, origin = getattr(p, "trail_origin", (None, {}))
    if not start["started"]:
        p.trail_points = []
        origin = {"exit": _exit(p, start, points[0])}
    else:
        require(prior == start and origin, "unknown trail origin. Check trail_tool, discard and begin a fresh preview")
    p.trail_ready = None, None
    ends = None
    for index, point in enumerate(points):
        screen = _move_to(p, point)
        pre = p.read("trail_tool")
        require(pre == start, f"preview changed before click at point {index}, "
                f"chunks={pre.get('chunks')} canBuild={pre.get('canBuild')}, inspect the route")
        pointer = p.read("player_pointer", wilds=True)
        hovered = pointer.get("site",{}).get("ref")
        endpoint = target if index==len(points)-1 else None
        if endpoint:
            require(hovered == endpoint, f"last point NOT clicked at {screen}, hover={hovered}, "
                    f"chunks={pre['chunks']}. Inspect trail_tool and player_pointer(wilds=true), "
                    "or trail_discard and preview from the site")
        key(p, "IA_Construct", "LeftMouseButton", trail=True, screen=screen, point=point, canBuild=pre["canBuild"],
            chunks=pre["chunks"], started=pre["started"], tool=pre["ref"], trailSite=endpoint)

        def grew():
            status = p.read("trail_tool")
            require(status.get("ref") == pre["ref"] and status.get("type") == pre.get("type"),
                    "route tool changed")
            if status["started"] and (not pre["started"] or status["chunks"] > pre["chunks"]
                                      or status["finished"]):
                return status
        check = ("check the exit's logistics district" if not pre["started"]
                 else "check terrain and segment length")
        start = p.wait(grew, timeout=.9, label=f"trail growth at point {index} from "
                       f"{pre['chunks']} chunks, inspect trail_tool and {check}")
        p.note("trail preview", index=index, point=point, screen=screen, state=start, hoveredSite=hovered)
        p.trail_points.append(point)
        p.trail_origin = start, origin
        # A payable partial trail need not reach the city. Continue to the final pin.
        if start["finished"]:
            ends = _ends(p, start, origin, points, index, endpoint, hovered)
            p.trail_ready = start, ends
            break
    require(ends or not (ref or target),
            f"unfinished route: {start}. Check trail_tool and inspect frontOnly on trail_plan.exits. "
            "Use trail_discard before changing waypoint count or approach")
    return {"processed": index + 1, "remaining": len(points) - index - 1, "preview": start,
            "lastPoint": point, "hoveredSite": hovered, "requestedSite": ref or target, "ends": ends}


_COST = {"heatstamps": "HeatnotesValue_Text", "prefabs": "PrefabsValue_Text",
         "teams": "LogisticUnitsValueText"}


def _cost(ui):
    costs = {}
    for resource, name in _COST.items():
        value = one(ui, name=name).get("text", "").strip()
        value = re.sub(r"^<negative>([^<>]+)</>$", r"\1", value)
        require(re.fullmatch(r"[0-9]+(?:,[0-9]{3})*", value), f"unreadable {resource} cost {value!r}")
        costs[resource] = int(value.replace(",", ""))
    return costs


def _budget(p, city):
    cities = p.read("cities")["cities"]
    source = _match(cities, city, "city") if city else _main(cities)
    teams = p.read("wilds").get("teams", {}).get("free")
    stock = source.get("stock", {})
    result = {name: stock.get(name, {}).get("stock") for name in ("heatstamps", "prefabs")}
    result["teams"] = teams
    require(None not in result.values(), "team or stock read unavailable")
    return result


def _main(cities):
    rows = [c for c in cities if c.get("main") is True]
    require(len(rows) == 1, "cannot resolve the main city")
    return rows[0]


def trail_quote(p, junction=None):
    """Quote the verified route or explicitly end one leg at the observed junction X,Y."""
    t = p.read("trail_tool")
    require(t["active"] and t["started"] and t["canBuild"] and t["chunks"] > 0 and t.get("marker") and t.get("panel"),
            f"no confirmable trail: {t}. Inspect trail_tool and remaining points" if t["active"]
            else "no active trail. Check wilds for construction before starting a new preview")
    if junction is not None:
        observed, origin = getattr(p, "trail_origin", (None, None))
        xy = {k: t["marker"][k] for k in ("X", "Y")}
        require(not t["finished"] and origin and isinstance(junction, dict)
                and all(junction.get(k) == v for k, v in xy.items()),
                f"junction changed or drawing finished. Current marker: {xy}")
        ends = {**origin, "junction": xy}
    else:
        observed, ends = getattr(p, "trail_ready", (None, None))
        require(t["finished"] and ends, "partial trail only. Continue drawing or discard. "
                "To end a single leg here explicitly quote junction=trail_tool.marker")
    require(observed == t, "trail changed. Inspect trail_tool before redrawing")
    if "exit" in ends:
        _exit(p, t, ends["exit"]["point"], check_marker=ends.get("fromSite"))
    existing = p.read("wilds")
    paid = getattr(p, "trail_paid", {})
    for row in _group(existing, "trails"):
        if row["type"] != t["type"] or row["ref"] not in paid:
            continue
        old, points = paid[row["ref"]]
        start = "site" if ends.get("fromSite") else "exit"
        repeated = old.get(start) == ends.get(start) and points[:len(p.trail_points)] == p.trail_points
        require(old != ends and not repeated,
                f"already ordered this route or prefix: {row['ref']}. Check wilds.trails and site.connected")
    if "site" in ends:
        site = _match(_group(existing, "sites"), ends["site"], "site")
        require(not (site.get("connected") and site.get("networkCity") == t["city"]
                     and site.get("network", {}).get("type") == t["type"]),
                "site already connected with this trail type. Check wilds.sites")
    ui = p.ui()
    button = one(ui, name="Icon_Button", within=t["panel"] + ".", px=True)
    order = {"trail": t, "ends": ends, "path": button["path"],
             "city": t.get("city"), "cost": _cost(ui), "duration": one(ui, name="TimeCostValueText")["text"]}
    budget = _budget(p, t.get("city"))
    return {"order": order, "available": budget,
            "affordable": all(budget[k] >= v for k, v in order["cost"].items())}


def trail_confirm(p, order):
    """Confirm exactly the reviewed quote. Wait for one distinct new construction."""
    before = _group(wilds(p), "trails")
    existing = {t["ref"] for t in before}
    quote = trail_quote(p, junction=order.get("ends", {}).get("junction"))
    require(order == quote["order"], "trail ends, marker or terms changed. Check trail_quote")
    require(quote["affordable"], f"insufficient budget: {quote['available']} vs {order['cost']}")
    ui = p.ui()
    require(_cost(ui) == order["cost"], "price changed")
    press(p, one(ui, path=order["path"], px=True), full=True, trail=order["trail"])

    def queued():
        rows = _group(p.read("wilds"), "trails")
        new = [row for row in rows if row["ref"] not in existing and row.get("inProgress")]
        require(len(new) <= 1, "ambiguous new trail construction")
        if new and new[0].get("type") == order["trail"]["type"]:
            return new[0]
    construction = p.wait(queued, timeout=3, label="new trail in construction. Check wilds before retrying")
    p.trail_paid = getattr(p, "trail_paid", {})
    p.trail_paid[construction["ref"]] = order["ends"], p.trail_points
    ref = order["ends"].get("site")
    site = _match(_group(p.read("wilds"), "sites"), ref, "site") if ref else None
    joined = [{"ref": t["ref"], "inProgress": t["inProgress"]}
              for t in before if construction.get("endNode") in t["nodes"]]
    return {"construction": construction, "site": site, "ends": order["ends"], "joinedAtEnd": joined,
            "before": quote["available"], "after": _budget(p, order["city"])}


def trail_discard(p):
    """Exit a route preview without cancelling existing construction."""
    tool = p.read("trail_tool")
    if not tool["active"]:
        return {**tool, "unchanged": True}
    button = one(p.ui(), name="Trails", px=True)
    if button.get("checkedPX") is True:
        press(p, button, full=True)
    else:
        # A site starts its own preview without selecting the HUD toggle.
        # Exit undoes one waypoint per press, then closes the empty tool.
        while tool["active"]:
            key(p, "IA_ExitTrailConstruction", "Escape")
            def changed():
                after = p.read("trail_tool")
                if not after["active"]:
                    return after
                require(after["ref"] == tool["ref"], "trail tool changed")
                if after["chunks"] < tool["chunks"] or tool["started"] and not after["started"]:
                    return after
            tool = p.wait(changed, label="trail preview undo")
        return tool
    p.wait(lambda: not p.read("trail_tool")["active"], label="trail preview closed")
    return {"active": False}


def trail_cancel(p, ref, max_progress=0):
    """Cancel an in-progress trail via its own hammer. Progress is a raw path value."""
    require(not p.read("trail_tool")["active"], "close preview first")
    before = _budget(p, None)
    tracker = p.read("trail_tracker", ref=ref)
    require(tracker["progress"] <= max_progress, "construction advanced")
    p.write("trail_tracker_press", panel=tracker["panel"], ref=ref, maxProgress=max_progress)

    def removed():
        # A cancelled trail component can outlive its construction queue entry.
        rows = _group(p.read("wilds"), "trails")
        return not any(v["ref"] == ref and v.get("inProgress") is not False for v in rows)
    p.wait(removed, label="target left the construction queue")
    return {"removedFromQueue": ref, "before": before, "after": _budget(p, None)}


_TRANSFER = "WBP_ResourceTransferPanel_C"
_NEGOTIATIONS = "WBP_S2_TradeNegotiationsPanel_C"
_TRADE_BUTTONS = {"NegotiateProposalButton", "AgreeTermsButton", "ExitNegotiationsButton",
                  "BreakOffNegotiationsButton", "DelayReplyButon", "SendResourcesButton"}
_ADJUST = {"LeftSendTransport", "RightSendTransport", "LeftMeetDemand", "RightMeetDemand",
           "LeftSliderButton", "RightSliderButton", "TransferPeopleButton", "TransferResourcesButton"}


def _panel(ui):
    rows = [r for r in find(ui) if r.get("class") in (_TRANSFER, _NEGOTIATIONS)
            and not r.get("obscuredBy")]
    require(len(rows) <= 1, "multiple trade panels")
    if not rows:
        return None
    root, = rows
    members = {root["id"]: None}
    row_types = {"WBP_ResourcesTransferLayout_C", "WBP_PeopleTransferSliderLayout_C",
                 "WBP_S2_TradePanel_ResourceLayout_C"}
    city_labels = []
    controls = []
    for row in ui["nodes"]:
        if row.get("parent") not in members:
            continue
        members[row["id"]] = row if row.get("class") in row_types else members[row["parent"]]
        if row.get("class") == "WBP_TransferPanel_CityNameLabel_C" and row.get("shown"):
            city_labels.extend(texts(ui, row))
        if not row.get("shown") or not (row.get("px") or "value" in row):
            continue
        item = {k: row[k] for k in ("name", "path", "enabled", "activePX", "checkedPX",
                                    "requiresHold", "value", "min", "max", "step", "locked") if k in row}
        item["labels"] = texts(ui, members[row["id"]] or row)
        controls.append(item)
    return {"panel": root["path"], "kind": root["class"], "texts": texts(ui, root),
            "cityLabels": city_labels, "controls": controls}


def transfer_view(p):
    """Return visible terms, current slider values and exact control paths for review."""
    return require(_panel(p.ui()), "open the transfer or negotiations panel first")


def transfer_open(p, mode):
    """Open a selected colony card's people, resources or negotiations panel."""
    names = {"people": "PeopleTransferButton", "resources": "ResourceTransferButton",
             "negotiate": "NegotiateTradeButton"}
    require(mode in names, f"choose from {list(names)}")
    ui = p.ui()
    require(not _panel(ui), "transfer panel already open")
    _activate(p, one(ui, name=names[mode], px=True))
    expected = _NEGOTIATIONS if mode == "negotiate" else _TRANSFER

    def opened():
        view = _panel(p.ui())
        return view if view and view["kind"] == expected and view["controls"] else None
    return p.wait(opened, label=f"{mode} panel")


def _review(p, review):
    ui = p.ui()
    require(review and _panel(ui) == review, "terms changed, inspect transfer_view")
    return ui


def transfer_edit(p, review, path, value=None):
    """Set one actual slider value or press a visible row adjustment. Read back the draft."""
    ui = _review(p, review)
    row = one(ui, path=path)
    require(any(x.get("path") == path for x in review["controls"]), "control outside transfer panel")
    if value is None:
        require(row.get("px") and row["name"] in _ADJUST, "not a transfer adjustment")
        _activate(p, row)
    else:
        require(type(value) in (float, int) and "value" in row, "need a numeric slider value")
        press(p, row, slider=value, old=row["value"])

    def edited():
        updated = _panel(p.ui())
        if not updated or updated["panel"] != review["panel"] or review == updated:
            return None
        if value is not None:
            slider = next((x for x in updated["controls"] if x.get("path") == path), None)
            if not slider or not math.isclose(slider["value"], value, abs_tol=.0001):
                return None
        return updated
    return p.wait(edited, label="adjusted transfer draft")


def transfer(p, review, source, target, mode, expected):
    """Confirm reviewed terms for a specific city pair. Expected is the outgoing
    resource map (asset names, omit zeroes), or the integer number of people in transit.
    Check both directions and amounts on the draft before confirmation. Only
    the pair of city names can be identified automatically before dispatch.
    """
    require(mode in ("people", "resources") and source != target, "choose mode and distinct city refs")
    require(review["kind"] == _TRANSFER, "regular transfer panel required")
    if mode == "people":
        require(type(expected) is int and expected > 0, "positive migration count required")
        button = "ConfirmButton_PeopleTransfer"
    else:
        require(isinstance(expected, dict) and all(type(v) is int and v > 0 for v in expected.values()),
                "provide final nonzero resource amounts")
        button = "ConfirmButton_ResourceTransfer"

    def route(check_panel=False):
        pairs = _group(p.read("wilds"), "trade")
        matches = [x for x in pairs if x["source"] == source and x["target"] == target]
        require(len(matches) == 1, "city pair unavailable")
        if check_panel:
            labels = {re.sub(r"<[^>]*>", "", t).strip() for t in review["cityLabels"] or review["texts"]}
            candidates = [x for x in pairs if x.get("sourceName") in labels and x.get("targetName") in labels]
            require(len(candidates) == 2 and matches[0] in candidates and
                    matches[0]["sourceName"] != matches[0]["targetName"], "cannot identify city pair on panel")
        return matches[0]

    def amount(link):
        if mode == "people":
            return link["people"]
        if not link["exists"]:
            return {}
        require("resources" in link, "trade quantities unavailable")
        return {k: v for k, v in link["resources"].items() if v}

    before = route(check_panel=True)
    require(amount(before) != expected, "requested transfer state already present")
    if mode == "people":
        require(not before["people"], "existing migration in progress")
    ui = _review(p, review)
    row = one(ui, name=button, px=True)
    require(any(c["path"] == row["path"] for c in review["controls"]), "wrong confirmation panel")
    _activate(p, row)

    def changed():
        current = route()
        return current if amount(current) == expected else None
    return {"before": before, "after": p.wait(changed, timeout=3, label="city pair and exact quantities")}


def trade_action(p, review, button, expect, gone=False):
    """Use one visible negotiation button and verify a distinct UI outcome.
    expect is a surface selector. A changed panel does not prove delivery.
    """
    require(review["kind"] == _NEGOTIATIONS and button in _TRADE_BUTTONS, "unknown trade action")
    require(expect and "id" not in expect, "use a stable outcome selector")
    ui = _review(p, review)
    row = one(ui, name=button, px=True)
    require(any(c["path"] == row["path"] for c in review["controls"]), "wrong negotiation panel")
    require(bool(find(ui, **expect)) is gone, "outcome is already present")
    _activate(p, row)

    def changed():
        current = p.ui()
        if bool(find(current, **expect)) is not gone:
            return {"panel": _panel(current), "matched": find(current, **expect), "gone": gone}
    return p.wait(changed, label="negotiation UI change")


OPS = {f.__name__: f for f in (
    wilds, frostland, focus_wild, close_wild, expedition, outpost, trail_plan, trail_start,
    trail_preview, trail_quote, trail_confirm, trail_discard, trail_cancel,
    transfer_view, transfer_open, transfer_edit, transfer, trade_action,
)}
