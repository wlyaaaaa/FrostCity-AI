"""Operate one selected player city. Arguments i and cells are live district and city-cell IDs.

Read districts, abilities and cells first. Use district(i) to see actual tracker text,
temperature, fuel costs, enabled controls and visible abilities. A signed workforce
value can be negative for consumers. Workforce levels are ticks on the visible slider.
economy preserves displayed units and * markers. fuelOffer is the full offer, not
the actual total. Don't infer units from position, scale a total by efficiency a
second time, convert a missing stock to zero, or infer unlimited extraction from
deposit size. Check district text, effects and visible tooltips for modifiers.
Choose production by exact visible ability ID or product (Goods, Prefabs); for >2
choices inspect the buttons first and supply the exact current button path as well.

Use frost(cells) for preview only, frost(cells, submit=True) for a single order.
For other designs, build_menu(kind='district'|'hub'|'building'), then build_choice
with the visible caption and expected design ID. For oneClick=true, paint([anchor],
design) only hovers. Use submit=True to pay and place the entire footprint in one click.
For other districts use paint then build_confirm with the same complete cell set.
place_building(i, design) also defaults to hover only. Use
build_cancel() to leave placement. Distant targets can pan or zoom out.
Inspect a stopped order before acting again. Never repeat a click on timeout.

See the Pilot guide for live coverage. Observe the resulting game state before
assuming a placement, setting or payment has taken effect.
"""
import re
from uuid import uuid4

from core import Stop, require
from controls import _pan, _resolve, bindings, key, move, placement_clear
from surface import find, press, texts


TRACKER = "WBP_DistrictSectionPanelForTracker_SectionHolder_C"
READY = ("visible", "canConfirm", "canFinish", "active", "enabled", "shown")


def _single(items, label):
    rows = list(items)
    require(len(rows) == 1, f"expected one {label}, saw {len(rows)}")
    return rows[0]


def _ref(state, field):
    return (state.get(field) or {}).get("ref")


def _row(p, i, ref=None):
    rows = p.read("districts", id=i)
    return _single((r for r in rows if r["id"] == i and (not ref or r["ref"] == ref)),
                   f"current district #{i}")


def _selected(p):
    return _ref(p.read("player_pointer"), "selected")


def _panel(u):
    windows = {r["id"] for r in find(u, **{"class": TRACKER})}
    require(len(windows) <= 1, "multiple district trackers")
    return [n for n in u["nodes"] if n.get("shown") and n.get("window") in windows]


def _named(panel, name):
    return _single((n for n in panel if n["name"] == name), name)


def _activate(p, row, **guards):
    gesture = {"hold": True} if row.get("requiresHold") else {"full": True}
    return press(p, row, **gesture, **guards)


def _tracker(p, ref, ui=None):
    if _selected(p) != ref:
        return None
    u = ui if ui is not None else p.ui()
    if u.get("selectedDistrict") != ref:
        return None
    return u if any(n["name"] == "CloseDistrictPanelButton" for n in _panel(u)) else None


def _points(p, ref):
    viewport = p.read("viewport")
    points = p.read("cell_centres", district=ref)
    def distance(t):
        s = t["screen"]
        return max(abs(s["x"] / viewport["width"] - .56), abs(s["y"] / viewport["height"] - .5))
    targets = sorted((t for t in points if t.get("district") == ref and t["screen"]["inFront"]),
                     key=distance)
    require(points, f"district {ref} has no cells in this city")
    if not targets:
        return points[0], []
    return targets[0], [t for t in targets if placement_clear(t["screen"], viewport)]


def _hover_district(p, d):
    ref = d["ref"]
    for attempt in range(3):
        anchor, usable = _points(p, ref)
        for t in usable:
            move(p, t["screen"])
            p.sleep(0.08)
            h = p.read("player_pointer")
            if _ref(h, "district") == ref:
                cell = _ref(h, "hover")
                if not cell or cell == t["ref"]:
                    return t
                actual = next((u for u in usable if u["ref"] == cell), None)
                if actual:
                    return actual
        if attempt == 2:
            break
        # A clear projection can still land under a tracker. Change
        # the framing and re-read every cell before trying another hover.
        x, y = (68, 42) if usable and attempt == 0 else (50, 55)
        shot = _pan(p, d["city"], [anchor["i"]], None, x, y, 5)
        if not shot["moves"]:
            continue
        p.note("district pan", district=ref, shot=shot)
    raise Stop(f"could not hover district #{d['id']}; inspect player_pointer and close covering panels")


def close_district(p, i):
    ui = p.ui(reuse=True)
    d = _row(p, i)
    u = require(_tracker(p, d["ref"], ui), "district not selected")
    press(p, _named(_panel(u), "CloseDistrictPanelButton"), district=d["ref"], full=True)
    p.wait(lambda: not _selected(p) and not _panel(p.ui()), label="district tracker closed")
    return {"closed": i}


def select(p, i):
    return _select(p, _row(p, i))


def _district_panel(p, i):
    d = _row(p, i)
    return d, _panel(_select(p, d))


def _select(p, d):
    selected = _selected(p)
    if selected and selected != d["ref"]:
        old = _single((r for r in p.read("districts") if r["ref"] == selected),
                      "previous district")
        close_district(p, old["id"])
    if selected != d["ref"]:
        state = p.read("player_build_state")
        require(not state.get("kind"), f"inspect player_build_state before build_cancel: {state.get('design')}, "
                                      f"marks={state.get('marked')}")
        t = _hover_district(p, d)
        key(p, "IA_ActorSelection", "LeftMouseButton", district=d["ref"], hover=t["ref"])
    return p.wait(lambda: _tracker(p, d["ref"]), label=f"district #{d['id']} tracker")


def _fuel(n):
    if n["name"] == "CheckButton":
        m = re.search(r"\.PowerPlantFuelStatusEntry_([^.]+)\.", n.get("path", ""))
        if m:
            return m.group(1)


def _product_buttons(panel):
    return [n for n in panel if n.get("px") and "DistrictOutputSwitcherWidget." in n.get("path", "")]


def _controls(panel):
    keys = ("name", "path", "enabled", "activePX", "checkedPX", "requiresHold", "ability",
            "cooldown", "abilityDuration", "value", "min", "max", "locked", "step", "visibilityAllowsHit")
    return [{k: n[k] for k in keys if k in n} for n in panel
            if n.get("px") or n["class"] == "PXSlider"]


def _ancestors(nodes, n):
    seen = set()
    while n and n["id"] not in seen:
        seen.add(n["id"])
        yield n
        n = nodes.get(n.get("parent") or n.get("owner"))


def _economy(panel):
    """Never sum the offer tiles with the actual output. Preserve units and markup."""
    nodes = {n["id"]: n for n in panel}
    icons = {}
    for n in panel:
        if n.get("icon"):
            for ancestor in _ancestors(nodes, n):
                if ancestor["class"] == "WBP_EconomicLayoutEntry_C":
                    icons.setdefault(ancestor["id"], []).append(n["icon"])
                    break
    groups = {"Output": "output", "Charge": "powerOutput", "HardDemand": "requirements",
              "SoftDemand": "demand", "Statuses": "effects", "FuelResource": "fuelOffer",
              "ProducedResource": "fuelOffer", "HistoryRecord": "history"}
    rows = []
    for n in panel:
        if n["name"] != "EntryText" or not n.get("text"):
            continue
        names = [t["name"] for t in _ancestors(nodes, n)]
        layout = next((s.removesuffix("EconomicLayout") for s in names
                       if s.endswith("EconomicLayout")), None)
        if not layout:
            continue
        fuel = next((s.split("_", 1)[1] for s in names if s.startswith("PowerPlantFuelStatusEntry_")), None)
        item = {"group": groups.get(layout, "other"), "layout": layout, "display": n["text"]}
        if fuel:
            item["fuel"] = fuel
        if n.get("owner") in icons:
            item["icons"] = icons[n["owner"]]
        rows.append(item)
    return rows


def _panel_data(panel):
    return {
        "text": [[n["name"], n["text"]] for n in panel if n.get("text")],
        "controls": _controls(panel), "economy": _economy(panel),
        "fuels": {f: n.get("checkedPX") for n in panel if (f := _fuel(n))},
        "temperature": [n["text"] for n in panel if n["name"] == "TemperatureText" and n.get("text")],
        "power": next((n.get("checkedPX") for n in panel
                       if n["name"] == "DistrictElectrificationButton"), None),
    }


def _abilities(p, d, *, buttons=False):
    return [a for group in p.read("abilities", owner=d["label"], buttons=buttons)
            if group["owner"] == d["label"] and group["ref"] == d["actor"]
            for a in group["abilities"]]


def _neighbors(grid, d):
    """Return physical contacts. Each touching tile counts once per neighbor, not per edge.

    This is geometry. Radius, bonuses, active effects and their stacking rules
    must be read from the actual tracker and its tooltips.
    """
    require(grid["city"] == d["city"], "district map changed")
    cells = {t["i"]: t for t in grid["cells"]}
    own = [t for t in cells.values() if t.get("district") == d["ref"]]
    touching = {}
    for tile in own:
        for j in tile["nb"]:
            ref = cells.get(j, {}).get("district")
            if ref and ref != d["ref"]:
                item = touching.setdefault(ref, {"own": set(), "other": set()})
                item["own"].add(tile["i"])
                item["other"].add(j)
    return {"tiles": [t["i"] for t in own],
            "touching": [{"district": ref, "own": sorted(r["own"]), "other": sorted(r["other"])}
                         for ref, r in touching.items()]}


def district(p, i):
    u = select(p, i)
    d = _row(p, i, require(_selected(p), "selection lost"))
    cities = p.read("world")["resources"]
    city = _single((r for r in cities if r["ref"] == d["city"]), "city resources")
    grid = _neighbors(p.read("cells", geometry=True), d)
    return {"district": d, "abilities": _abilities(p, d, buttons=True), "cityResources": city, "geometry": grid,
            **_panel_data(_panel(u))}


def _confirmed_panel(p, d, check):
    def read():
        u = _tracker(p, d["ref"])
        if u:
            panel = _panel(u)
            if check(panel):
                return panel
    return p.wait(read, label=f"{d['label']} changed tracker")


def workforce(p, i, level):
    d, panel = _district_panel(p, i)
    s = _named(panel, "WorkforceAllocationSlider")
    if level == "max":
        level = int(s["max"])
    require(type(level) is int and s["min"] <= level <= s["max"]
            and (level - s["min"]) % (s.get("step") or 1) == 0,
            f"Workforce #{i} currently {s['value']}, range {s['min']}..{s['max']}, step {s.get('step') or 1}")
    if s["value"] == level:
        return {"unchanged": True, "district": i, "level": level, "controls": _controls([s])}
    flags = {k: s.get(k) for k in ("value", "min", "max", "step", "locked", "enabled", "visibilityAllowsHit")}
    require(s["enabled"] and s["visibilityAllowsHit"] and not s.get("locked", True),
            f"workforce #{i} unavailable: {flags}, deactivation={d.get('deactivationReasons')}; "
            "check district before changing staffing")
    press(p, s, slider=level, old=s["value"], district=d["ref"])
    # Production can stay unchanged at different staffing levels. Verify
    # the requested slider itself, not an unrelated efficiency update.
    def changed():
        u = _tracker(p, d["ref"])
        if u and _named(_panel(u), s["name"])["value"] == level:
            return _panel(u)
    updated = p.wait(changed, label=f"workforce #{i} level {level}; inspect district before retry")
    return {"before": d, "after": _row(p, i, d["ref"]), "level": level, **_panel_data(updated)}


def fuel(p, i, source):
    d, panel = _district_panel(p, i)
    button = _single((n for n in panel if _fuel(n) == source and source), "fuel checkbox")
    old = _single((_fuel(n) for n in panel if _fuel(n) and n.get("checkedPX")), "current fuel")
    require(button.get("checkedPX") is False, "already on this fuel")
    _activate(p, button, district=d["ref"])
    changed = _confirmed_panel(p, d, lambda ns: [_fuel(n) for n in ns
                               if _fuel(n) and n.get("checkedPX")] == [source])
    return {"previous": old, **_panel_data(changed), "account": _account(p, d["city"])}


def _production_id(a):
    return a["id"].startswith(("Toggle_Industrial", "S3_Toggle_Wagon")) and a["id"].endswith("Production")


def production(p, i, product, path=None):
    d, panel = _district_panel(p, i)
    choices = _product_buttons(panel)
    visible = [a for a in _abilities(p, d) if _production_id(a)]
    target = _single((a for a in visible if a["id"] in (
        product.removeprefix("DA_"), "Toggle_Industrial" + product + "Production",
        "S3_Toggle_Wagon" + product + "Production")), "visible production ability")
    old = _single((a for a in visible if a["active"]), "active production ability")
    if target["active"]:
        return {"unchanged": True, "district": i, "active": target["id"], **_panel_data(panel)}
    require(len(visible) == len(choices) and sum(n.get("checkedPX") is True for n in choices) == 1,
            "production choices do not match visible abilities")
    if not path:
        require(len(choices) == 2, "inspect the target tooltip and pass its current path")
    button = _single((n for n in choices if n.get("checkedPX") is False
                      and (not path or n["path"] == path)), "unchecked target")
    _activate(p, button, district=d["ref"])
    p.wait(lambda: [a["id"] for a in _abilities(p, d)
                    if _production_id(a) and a["active"]] == [target["id"]], label="production ability")
    updated = _confirmed_panel(p, d, lambda ns: [n["path"] for n in _product_buttons(ns)
                               if n.get("checkedPX")] == [button["path"]])
    return {"previous": old["id"], "active": target["id"], **_panel_data(updated)}


def _toggle(p, i, name, enabled):
    d, panel = _district_panel(p, i)
    button = _named(panel, name)
    require(type(enabled) is bool and button.get("checkedPX") is (not enabled),
            "toggle already in desired state or unknown")
    _activate(p, button, district=d["ref"])
    updated = _confirmed_panel(p, d, lambda ns: _named(ns, name).get("checkedPX") is enabled)
    return {"district": _row(p, i, d["ref"]), **_panel_data(updated)}


def district_power(p, i, enabled):
    return _toggle(p, i, "DistrictElectrificationButton", enabled)


def district_enabled(p, i, enabled):
    return _toggle(p, i, "ActivateDeactivateDistrictButton", enabled)


def ability(p, i, ability, active=True):
    """Use one district ability once. Check unresolved.ability and the tooltip on failure."""
    d, panel = _district_panel(p, i)
    name = ability.removeprefix("DA_")
    button = _single((n for n in panel if n.get("ability", "").removeprefix("DA_") == name
                      and n.get("px")), "ability button")
    if button.get("abilityOwner"):
        require(button["abilityOwner"] == d["actor"], "ability belongs to a different actor")
    before = _single((a for a in _abilities(p, d) if a["id"] == name), "visible ability")
    require(type(active) is bool and before["active"] is (not active), "ability already at target")
    require(active or button.get("checkable"), "not a toggle")
    if button.get("checkable"):
        require(button.get("checkedPX") is before["active"],
                f"{name} button and ability disagree. Inspect abilities with buttons:true. Do not repeat")
    if button["class"] == "WBP_AbilityButton_C" and not button.get("requiresHold"):
        press(p, button, district=d["ref"], abilityRef=before["ref"],
              abilityOwner=d["actor"], wasActive=before["active"])
    else:
        _activate(p, button, district=d["ref"])

    inspect = False
    def effect():
        nonlocal inspect
        current = _abilities(p, d, buttons=inspect)
        inspect = True
        a = next((r for r in current if r["id"] == name and r["ref"] == before["ref"]), None)
        if a:
            # One-shot actions can finish before the first read. A toggle
            # must actually reach the requested state, even on first use.
            used = (a.get("everUsed") is True and before.get("everUsed") is False or
                    "activatedTicks" in before and a.get("activatedTicks", 0) > before["activatedTicks"])
            if a["active"] is active or (active and button.get("checkable") is False and used):
                return {"before": before, "after": a, "visible": current}
        p.last_action["ability"] = {"district": i, "before": before, "after": a}
    return p.wait(effect, label=f"{name} active={active} (inspect unresolved.ability and UI, do not repeat)")


def _account(p, city):
    status = p.read("cities")
    require(status.get("selected") == city, "selected city changed")
    row = _single((c for c in status["cities"] if c["ref"] == city), "selected player city")
    return {"city": city, "workforce": row["workforce"], "stock": row["stock"]}


def _preview(u):
    roots = {n["id"] for n in find(u, name="Mouse Tracker Container Panel")}
    return [[n["name"], n["text"]] for n in u["nodes"]
            if n.get("window") in roots and n.get("shown") and n.get("text")]


def _quote_guard(preview):
    return [v for k, v in preview if k in ("EntryText", "CurrentCellCountText")]


def _quote(preview, count, frost):
    """Read the selection total, never the per-cell hover warning or nominal full batch."""
    counts = [s.strip() for k, s in preview if k == "CurrentCellCountText"]
    if frost or (counts and count is not None):
        require(counts == [str(count)], f"count mismatch in quote {counts}")
    costs = {}
    labels = {"暖券": "heatstamps", "劳动力": "workforce", "预制部件": "prefabs",
              "预制件": "prefabs", "核心": "cores", "heatstamps": "heatstamps",
              "workforce": "workforce", "prefabs": "prefabs", "cores": "cores",
              "铜": "copper", "copper": "copper"}
    for k, s in preview:
        if k != "EntryText":
            continue
        plain = re.sub(r"<[^>]*>", "", s).strip().replace(",", "").lower()
        hit = re.fullmatch(r"([0-9]+)\s*(.+)", plain)
        unit = labels.get(hit[2]) if hit else None
        if unit:
            require(unit not in costs, "multiple selection quotes; inspect preview")
            costs[unit] = int(hit[1])
        # Terrain effects share EntryText with the price. Keep the original
        # lines in the click guard, including bonuses and penalties.
        elif frost and not re.search(r"<(?:positive|negative)>", s, re.I):
            raise Stop(f"unknown frost cost {s!r}")
    if frost:
        require({"heatstamps", "workforce"} <= costs.keys(), "missing frost cost")
    return costs


def _enough(account, cost):
    for resource, amount in cost.items():
        have = (account["workforce"].get("available") if resource == "workforce" else
                account["stock"].get(resource, {}).get("stock"))
        require(have is not None and have >= amount, f"need {amount} {resource}, have {have}")


def _marked(state):
    return [r["ref"] for r in state["marked"]]


def _match(state, refs):
    return len(state["marked"]) == len(refs) and set(_marked(state)) == set(refs)


def _args(state):
    return {"city": state["city"], "buildTool": state["tool"]["ref"],
            "design": state.get("design"), "parent": state.get("parent"), "marked": _marked(state)}


def _idle(p, state):
    require(state.get("kind"), "no placement tool")
    if state["inputIdle"]:
        return state
    original = _args(state)
    def released():
        current = p.read("player_build_state")
        require(current.get("kind") == state["kind"] and _args(current) == original,
                "placement changed during release")
        return current if current["inputIdle"] else None
    return p.wait(released, interval=.04, label="placement mouse release")


def _preview_state(p, design, kinds=("frost", "district")):
    state = p.read("player_build_state")
    require(state.get("kind") in kinds and state.get("design") == design and design,
            f"expected active {kinds} design {design}, found {state}")
    return state


def _cell_refs(p, cells, *, placement=None):
    require(cells and all(type(i) is int for i in cells) and len(cells) == len(set(cells)),
            "pass distinct city-cell IDs")
    rows = p.read("cell_centres", cells=cells)
    require([r["i"] for r in rows] == cells, "unknown cell")
    refs = [r["ref"] for r in rows]
    if placement:
        marked = _marked(placement)
        require(set(marked) <= set(refs), "unexpected prior selection")
        remaining = [r for r in rows if r["ref"] not in marked]
        view = p.read("viewport")
        if not all(placement_clear(r["screen"], view) for r in remaining):
            pending = [r["i"] for r in remaining]
            shot = _pan(p, placement["city"], pending, None, 56, 50, None)
            remaining = remaining[:len(shot["after"])]
            p.note("placement pan", cells=[r["i"] for r in remaining], shot=shot)
            require(all(placement_clear(s, shot["viewport"]) for s in shot["after"]),
                    "placement still near an edge or behind the HUD")
        return refs, {r["ref"] for r in remaining}
    return refs


def _one_click_result(p, args, press, budget, preview, prior):
    city, cells = args["city"], [args["index"]]
    def started():
        receipt = p.read("paint_result", token=args["token"])
        up = receipt.get("release")
        if not up or _ref(receipt["state"], "tool") == args["buildTool"]:
            return
        require(up.get("name") == "IA_Construct" and (up.get("sent") or up.get("detached")),
                "uncertain release; inspect site, do not repeat")
        tile = _tiles(p, city, cells)[0]
        require(tile["ref"] == args["hover"], "cell map changed after submission")
        if tile.get("district") and tile["district"] not in prior:
            for d in p.read("districts", city=city):
                if d["ref"] == tile["district"] and d["city"] == city and d["type"] == args["design"]:
                    footprint = [t["i"] for t in p.read("cell_centres", city=city, district=d["ref"])]
                    if len(footprint) == args["need"] and args["index"] in footprint:
                        return {"cell": tile, "cells": footprint, "district": d, "receipt": receipt}
    proof = p.wait(started, timeout=4, label="new district footprint; inspect site, do not repeat")
    after = _account(p, city)
    changes = {k: row["stock"] - budget["stock"][k]["stock"] for k, row in after["stock"].items()
               if k in budget["stock"] and row["stock"] != budget["stock"][k]["stock"]}
    return {**proof, "submitted": True, "anchor": args["index"], "token": args["token"], "press": press,
            "before": budget, "after": after, "stockDelta": changes,
            "preview": preview, "observedCost": args["cost"]}


def _site_issue(p, state, tile, reason):
    grid = p.read("cells")
    require(grid["city"] == state["city"], "selected city changed")
    owner = tile.get("district")
    occupied = [t["i"] for t in grid["cells"] if owner and t.get("district") == owner]
    empty = [t for t in grid["cells"] if not t.get("district") and not t.get("construction")
             and t["ref"] not in _marked(state)]
    neighbors = [t["i"] for t in empty if t["i"] in tile["nb"]]
    candidates = [t["i"] for t in empty if t["selectable"]]
    flags = {k: tile[k] for k in ("preview", "blocked", "frozen", "outside", "construction") if k in tile}
    raise Stop(f"{state['design']} cell {tile['i']} {reason}: {flags}, occupied footprint={occupied}; "
               f"inspect player_build_state and cells; unoccupied neighbors={neighbors}, "
               f"selectable candidates={candidates[:16]}")


def _aim(p, state, args):
    i, ref = args["index"], args["hover"]
    def aimed():
        now = _preview_state(p, state["design"])
        require(_args(now) == _args(state) and now.get("oneClick") == state["oneClick"]
                and (not state["oneClick"] or now.get("need") == state.get("need")), "placement preview changed")
        return now if now["inputIdle"] and now.get("hover") == ref else None
    for attempt in range(2):
        # Omitting point can only move the pointer. Never retry a press.
        point = p.write("paint_cell", **args)["point"]
        try:
            target = p.wait(aimed, timeout=1 if attempt else .6, interval=.03, label=f"hover cell {i}")
        except Stop as exc:
            if not str(exc).startswith(f"No proof of hover cell {i} "):
                raise
            tile = _tiles(p, state["city"], [i])[0]
            if attempt or not tile["selectable"]:
                _site_issue(p, state, tile, "hover missed")
            x = 45 if point["x"] > point["width"] * .55 else 65
            shot = _pan(p, state["city"], [i], None, x, 42, 4)
            p.note("placement pan", cells=[i], shot=shot)
            continue
        tile = _tiles(p, state["city"], [i])[0]
        require(tile["ref"] == ref, "cell identity changed")
        if not tile["selectable"]:
            _site_issue(p, state, tile, f"not selectable, preview={_preview(p.ui())}")
        return point, target, tile, attempt


def paint(p, cells, design, submit=False, cost=None):
    """For oneClick=true pass one anchor and optionally submit and cost. Otherwise pass the full set."""
    state = _idle(p, _preview_state(p, design))
    selected = _marked(state)
    one_click = state.get("oneClick")
    require(one_click is not None, "unknown placement mode; inspect live_keys and player_build_state")
    if one_click:
        require(len(cells) == 1 and not selected and state.get("need", 0) > 0,
                "one-click placement requires one anchor and no marks; omit submit to hover")
        tile = _tiles(p, state["city"], cells)[0]
        if tile.get("district") or tile.get("construction"):
            _site_issue(p, state, tile, "occupied")
    else:
        require(submit is False and cost is None, "use build_confirm for this placement")
    refs, framed = _cell_refs(p, cells, placement=state)
    mapping = None
    for i, ref in zip(cells, refs):
        if ref in selected:
            continue
        if ref not in framed:
            current_refs, framed = _cell_refs(p, cells, placement=state)
            require(current_refs == refs and ref in framed, "placement cells changed while framing")
        if mapping is None:
            mapping = _resolve(bindings(p, "IA_Construct"), "IA_Construct", "LeftMouseButton")
            require(not mapping.get("required"), "expected a construction tap")
        token = uuid4().hex
        args = dict(index=i, hover=ref, key=mapping["key"], ref=mapping["ref"], token=token,
                    **_args(state))
        point, target, tile, reframed = _aim(p, state, args)
        if reframed:
            framed = set()
        if one_click:
            if tile.get("district") or tile.get("construction"):
                _site_issue(p, state, tile, "occupied")
            preview = _preview(p.ui())
            observed = _quote(preview, None, False)
            if submit is not True:
                return {"state": target, "cells": cells, "preview": preview, "observedCost": observed,
                        "submitted": False, "cell": tile,
                        "neighbors": _tiles(p, state["city"], tile["nb"])}
            require(cost is None or cost == observed, f"changed or unknown costs {preview}")
            budget = _account(p, state["city"])
            _enough(budget, observed)
            prior = {d["ref"] for d in p.read("districts", city=state["city"])}
            args.update(submit=True, need=state["need"], cost=observed, quote=_quote_guard(preview))
            p.note("placement", design=design, cells=cells, quote=preview)
        def press_target():
            nonlocal point
            result = p.write("paint_cell", point=point, **args)
            if "point" in result:
                point = result["point"]
                return None
            require(result["press"]["sent"], "cell press uncertain")
            return result["press"]
        press = p.wait(press_target, interval=.02, label=f"hover cell {i}")
        if one_click:
            return _one_click_result(p, args, press, budget, preview, prior)
        expected = selected + [ref]
        def marked():
            result = p.read("paint_result", token=token)
            if "release" not in result:
                return None
            require(result["release"].get("sent"), "cell release uncertain; inspect preview")
            current = result["state"]
            require(current.get("kind") == state["kind"] and current.get("design") == design
                    and current["city"] == args["city"] and _ref(current, "tool") == args["buildTool"]
                    and current.get("parent") == args["parent"], "placement changed during tap")
            require(set(_marked(current)) <= set(expected), f"extra marks after cell {i}: {_marked(current)}")
            return current if current["inputIdle"] and _match(current, expected) else None
        state = p.wait(marked, timeout=1.25, interval=.025, label=f"cell {i} accepted; inspect eligibility")
        selected = expected
    require(_match(state, refs), "selection changed")
    return {"state": state, "cells": cells, "preview": _preview(p.ui())}


def _tiles(p, city, cells):
    grid = p.read("cells", cells=cells)
    require(grid["city"] == city and [t["i"] for t in grid["cells"]] == cells,
            "selected city or tiles changed")
    return grid["cells"]


def build_status(p, cells, city=None):
    """Poll after submission. Missing jobs alone do not establish completion."""
    city = city or p.read("cities")["selected"]
    tiles = _tiles(p, city, cells)
    jobs = p.read("construction")
    return {"city": city, "cells": tiles, "jobs": [j for j in jobs if j.get("city") == city],
            "unassignedJobs": [j for j in jobs if not j.get("city")],
            "thawed": [t["i"] for t in tiles if t.get("frozen") is False
                       and t.get("expanding") is False]}


def _started(before, now, frost):
    if frost:
        return all(row.get("expanding") is True or row.get("frozen") is False for row in now)
    return all(any(r.get(k) and r[k] != b.get(k) for k in ("construction", "district"))
               for b, r in zip(before, now))


def build_confirm(p, cells, design, cost=None):
    """One confirmation press. Optional cost is an exact expected parsed quote."""
    state = _idle(p, _preview_state(p, design))
    city = state["city"]
    refs = _cell_refs(p, cells)
    require(_match(state, refs), "not the expected preview")
    require(all(state.get(k) is True for k in READY), "confirmation not available")
    frost = state["kind"] == "frost"
    before = _tiles(p, city, cells)
    if frost:
        require(all(t.get("frozen") and not t.get("expanding") for t in before),
                "expected fresh frozen tiles")
    preview = _preview(p.ui())
    observed = _quote(preview, len(cells), frost)
    require(cost is None or cost == observed, f"changed or unknown costs {preview}")
    budget = _account(p, city)
    _enough(budget, observed)
    p.note("placement", design=design, cells=cells, quote=preview)
    p.write("confirm_build", panel=state["panel"]["ref"], button=state["button"]["ref"],
            cost=observed, quote=_quote_guard(preview), **_args(state))
    p.wait(lambda: _started(before, _tiles(p, city, cells), frost),
           label="construction on requested cells; inspect jobs, do not resubmit")
    return {"before": budget, "after": _account(p, city), "preview": preview,
            "observedCost": observed, "status": build_status(p, cells, city)}


def frost(p, cells, submit=False, cost=None):
    state = p.read("player_build_state")
    if submit is True and state.get("kind") == "frost" and state.get("design"):
        state = _idle(p, state)
        refs = _cell_refs(p, cells)
        require(_match(state, refs), "existing frost preview has different cells; use build_cancel first")
        return build_confirm(p, cells, state["design"], cost)
    require(not state.get("kind"), "existing placement preview")
    key(p, "IA_AreaExpanderConstructionButton", "X")
    def opened():
        s = p.read("player_build_state")
        return s if s.get("kind") == "frost" and s.get("design") else None
    state = p.wait(opened, label="frostbreaking tool")
    require(not state["marked"], "unexpected existing selection")
    quote = paint(p, cells, state["design"])
    return build_confirm(p, cells, state["design"], cost) if submit is True else quote


def _cards(u):
    return [{"class": n["class"], "path": n.get("path"), "enabled": n.get("enabled"),
             "active": n.get("activePX"), "text": texts(u, n)}
            for n in u["nodes"] if n.get("shown") and n["class"] in (
                "WBP_ConstructionElementButton_C", "WBP_ConstructionPanelCategoryButton_C")]


def build_menu(p, kind):
    action, binding = {"district": ("IA_DistrictConstructionButton", "B"),
                       "building": ("IA_BuildingConstructionButton", "N"),
                       "hub": ("IA_OneCellDistrictConstructionButton", "H")}[kind]
    require(not _cards(p.ui(reuse=True)), "construction menu already open")
    key(p, action, binding)
    return p.wait(lambda: _cards(p.ui()), label=f"{kind} choices")


def build_choice(p, caption, design, path=None, category=None):
    """Choose a visible card by exact localized title, optionally switching category tab first."""
    u = p.ui(reuse=True)
    if category is not None:
        tabs = find(u, **{"class": "WBP_ConstructionPanelCategoryButton_C"})
        tab = _single((n for n in tabs if category in texts(u, n)), f"construction category {category!r}")
        if tab.get("checkedPX") is not True:
            _activate(p, tab)
            u = p.wait(lambda: (v if find(v := p.ui(), path=tab["path"], checkedPX=True) else None),
                       label=f"construction category {category}")
    choices = find(u, **{"class": "WBP_ConstructionElementButton_C"})
    row = _single((n for n in choices if caption in texts(u, n)
                   and (not path or n.get("path") == path)), "visible construction card")
    _activate(p, row)
    def opened():
        s = p.read("player_build_state")
        if s.get("design") != design or s.get("kind") not in ("building", "district"):
            return None
        if s["kind"] == "district" and ".OneCellDistrictConstructionPanel." in row["path"]:
            require(s.get("oneClick"), "hub context missing; inspect live_keys before placement")
        return s
    return p.wait(opened, label=f"{design} placement tool")


def district_expand(p, i, rebuild=False):
    d, panel = _district_panel(p, i)
    name = "RebuildDistrictButton" if rebuild else "ExpandDistrictButton"
    _activate(p, _named(panel, name), district=d["ref"])
    def started():
        s = p.read("player_build_state")
        if s.get("kind") == "district" and s.get("design") and s.get("parent") == d["ref"]:
            return s
    return p.wait(started, label=f"placement for {d['label']}")


def place_building(p, i, design, submit=False):
    """Preview a building. Missing prices are unknown. submit=True may spend resources immediately."""
    state = _preview_state(p, design, ("building",))
    d = _row(p, i)
    t = _hover_district(p, d)
    current = _preview_state(p, design, ("building",))
    require(_args(current) == _args(state) and state["city"] == d["city"]
            and current.get("district") == d["ref"], "placement or selected city changed")
    preview = _preview(p.ui())
    d = _row(p, i, d["ref"])
    free = d["limit"] - len(d["buildings"]) if "limit" in d else None
    def jobs():
        return [j for j in p.read("construction")
                if j.get("city") == d["city"] and j.get("district") == d["ref"]]
    queue = jobs()
    try:
        cost = _quote(preview, 1, False)
    except Stop:
        if submit is True:
            raise
        cost = {}  # Preserve the raw hover even when it cannot be parsed.
    price = {"observedCost": cost or None}
    if not cost:
        price["priceWarning"] = ("No building price captured. Placement may spend resources. "
                                 "Check the building card or tooltip and balances.")
    if submit is not True:
        return {"target": d, "preview": preview, "state": current, "freeSlots": free, "jobs": queue, **price}
    require(free is None or free > 0,
            f"district #{i} full ({len(d['buildings'])}/{d.get('limit')}): {d['buildings']}; "
            f"inspect construction before choosing another slot, jobs={queue}, preview={preview}")
    account = _account(p, d["city"])
    _enough(account, cost)
    existing = {j["ref"] for j in queue}
    key(p, "IA_Construct", "LeftMouseButton", hover=t["ref"], district=d["ref"],
        quote=_quote_guard(preview), **_args(current))
    def started():
        now = _row(p, i, d["ref"])
        if now["buildings"].count(design) > d["buildings"].count(design):
            return {"district": now, "jobs": jobs()}
        for job in jobs():
            if job["ref"] not in existing and job.get("target") == design:
                return {"job": job, "district": now}
    try:
        after = p.wait(started, timeout=4, label="new building in district")
    except Stop as exc:
        if not str(exc).startswith("No proof of new building in district "):
            raise
        ui = p.ui()
        prompts = [texts(ui, root) for root in ui["blockers"]]
        now = _row(p, i, d["ref"])
        balance = _account(p, d["city"])["stock"]
        delta = {k: b["stock"] - account["stock"][k]["stock"] for k, b in balance.items()
                 if k in account["stock"] and b["stock"] != account["stock"][k]["stock"]}
        raise Stop(f"{design} in #{i} unconfirmed; do not repeat. Inspect player_build_state, "
                   f"districts and construction. Buildings={now['buildings']}/{now.get('limit')}, "
                   f"jobs={jobs()}, stock delta={delta}, prompts={prompts}, preview={_preview(ui)}") from exc
    return {"before": d, "after": after, "preview": preview, **price,
            "accountBefore": account, "account": _account(p, d["city"])}


def build_cancel(p):
    state = p.read("player_build_state")
    if not state.get("kind"):
        tool_cls = (state.get("tool") or {}).get("class")
        if tool_cls == "PXDistrictRebuildingInputTool":
            exit_act = next((a for a in ("IA_ExitDistrictPaint", "IA_ActorDeselection") if bindings(p, a)), None)
            if exit_act:
                key(p, exit_act, "RightMouseButton")
                return p.wait(lambda: now if ((now := p.read("player_build_state")).get("tool") or {}).get("class") != tool_cls else None,
                              label="rebuild tool exited")
        menu_actions = ("IA_ExitDistrictConstruction", "IA_ExitBuildingConstruction",
                        "IA_ExitOneCellDistrictConstruction", "IA_ExitAreaExpanderConstruction")
        if find(p.ui(), **{"class": "WBP_ConstructionElementButton_C"}):
            active = next((a for a in menu_actions if bindings(p, a)), None)
            if active:
                key(p, active, "Escape")
                p.wait(lambda: not find(p.ui(), **{"class": "WBP_ConstructionElementButton_C"}),
                       label="construction menu closed")
                return {**p.read("player_build_state"), "closedMenu": active}
        return {**state, "unchanged": True}
    state = _idle(p, state)
    action = {"frost": "IA_ExitAreaExpanderConstruction", "building": "IA_ExitBuildingConstruction",
              "district": "IA_ExitDistrictConstruction"}[state["kind"]]
    if state["kind"] == "district" and bindings(p, "IA_ExitOneCellDistrictConstruction"):
        action = "IA_ExitOneCellDistrictConstruction"
    if bindings(p, action):
        key(p, action, "Escape", cancelBuild=state["kind"], **_args(state))
        def left():
            now = p.read("player_build_state")
            return now if not now.get("kind") else None
        return p.wait(left, label="placement exited")
    # District expansion blocks Escape via IA_InputBlocker while leaving RMB paint exit active.
    require(bindings(p, "IA_ExitDistrictPaint"), f"no active exit mapping for {action} or IA_ExitDistrictPaint")
    for _ in range(len(state.get("marked") or []) + 2):
        prev_marks = len(state.get("marked") or [])
        key(p, "IA_ExitDistrictPaint", "RightMouseButton", cancelBuild=state["kind"], **_args(state))
        def stepped():
            now = p.read("player_build_state")
            if not now.get("kind") or len(now.get("marked") or []) < prev_marks:
                return now
        state = p.wait(stepped, label="placement exited or unmarked")
        if not state.get("kind"):
            return state
        state = _idle(p, state)
    raise Stop(f"placement still active after IA_ExitDistrictPaint: {state}")


OPS = {fn.__name__: fn for fn in (
    district, close_district, workforce, fuel, production, district_power, district_enabled,
    ability, build_menu, build_choice, district_expand, paint, build_confirm, frost,
    place_building, build_cancel, build_status,
)}
