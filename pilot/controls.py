"""Current player mappings, viewport pixels and reversible navigation.

Use bindings() before choosing a non-default key. Example calls with pilot p:
    camera(p, "center")
    camera(p, "left", hold=0.18, points=visible_world_points)
    frame(p, cells=[12, 91], x=56, y=50)
    focus_district(p, i=3, city=city_ref)
    mark_landmark(p, name="home", city=city_ref)  # first completed housing district
    mark_landmark(p, name="square", city=city_ref, cell=0)
    recall_landmark(p, name="home")
    navigate(p, "IA_ResearchButton", expect={"name": panel_name})
    navigate(p, "IA_ExitPanel", key="Escape", expect={"name": panel_name}, disappear=True)

Camera points are [{X, Y, Z}, ...] in world space. Pass them in the frostland.
In a city the default uses city cells. Centering does not reset yaw. Screen
positions are game viewport pixels, independent of desktop window offsets.
move() never clicks. key() is for sibling operations which check their own
outcome. A hold reaching its threshold does not prove a panel closed.

Input, projection and automatic panning ran on 1.7. Confirm the viewport,
cursor and hover on your display, especially after changing DPI or bindings.

Run landmark shots from the unobstructed map of the specified player city.
Names live in landmarks.json in the run directory. They preserve the original
cells through district expansion. Reusing a name replaces its mark. Recall
does not restore the original angle or zoom. It rechecks the current city,
cell identities and framing, then hovers without clicking. Ordinary city view
may expose only district hover or no cell hit at all. For a single cell,
projection proof alone does not establish a clickable cell or an unobscured
view. Check the actual shot after recalling a landmark.
"""

import math
import time
from uuid import uuid4

from core import Stop, load, require, save


def inside(screen, viewport, margin=0):
    """Check a projection with optional margins in fractions of viewport size."""
    if not isinstance(screen, dict) or screen.get("inFront") is not True:
        return False
    width, height = viewport["width"], viewport["height"]
    x, y = screen.get("x"), screen.get("y")
    return (0 <= margin < .5 and type(x) in (float, int) and type(y) in (float, int)
            and margin * width <= x < (1 - margin) * width
            and margin * height <= y < (1 - margin) * height)


def move(p, screen):
    """Move to a projection, then check the actual viewport cursor."""
    viewport = p.read("viewport")
    require(inside(screen, viewport), f"offscreen projection {screen} in {viewport}")
    x, y = (math.floor(screen[k] + .5) for k in ("x", "y"))
    require(x < viewport["width"] and y < viewport["height"], "rounded outside viewport")
    receipt = p.write("move_cursor", x=x, y=y)
    require(all(receipt[k] == viewport[k] for k in ("width", "height")), "viewport changed")

    def arrived():
        actual = p.read("cursor")
        if abs(actual["x"] - x) <= 2 and abs(actual["y"] - y) <= 2:
            return actual
    return p.wait(arrived, timeout=.8, interval=.04, label=f"cursor near {x},{y}")


def bindings(p, action=None):
    """Return supported, unblocked mappings. live_keys includes the blockers."""
    rows = p.read("live_keys")
    # A panel can block Escape but leave a second key for the same action.
    # Match Lua's dispatch check before choosing a key, without retrying a press.
    blocked = {m["key"] for m in rows if m["action"] == "IA_InputBlocker"}
    return [m for m in rows if m.get("supported", True) and m["key"] not in blocked
            and (not action or m["action"] == action)]


_AXES = {"IA_CameraYaw", "IA_CameraX", "IA_CameraY"}


def _resolve(rows, action, preferred, alternate=False):
    candidates = [m for m in rows if m["action"] == action
                  and not m["key"].startswith("Gamepad") and m["key"] != "None"]
    require(candidates, f"no active keyboard or mouse mapping for {action}")
    keys = sorted({m["key"] for m in candidates})
    if preferred not in keys:
        # Several keys can have opposite modifiers on the same axis.
        require(len(keys) == 1 and action not in _AXES,
                f"select an exact {action} key from {keys}")
        preferred = keys[0]
    matches = [m for m in candidates if m["key"] == preferred]
    if len(matches) != 1:
        require(action == "IA_HoldExit" and len(matches) == 2
                and matches[0].get("ref") and matches[0]["ref"] == matches[1].get("ref")
                and matches[0].get("required") and matches[0]["required"] == matches[1].get("required")
                and matches[0].get("trigger") and matches[1].get("trigger")
                and matches[0]["trigger"] != matches[1]["trigger"],
                f"ambiguous mapping {action}/{preferred}")
    require(not alternate or len(matches) == 2, "missing alternate mapping")
    return matches[1 if alternate else 0]


def _send_key(p, action, key=None, hold=0, *, pan_stop=None, **kw):
    """Send a mapped input and release it even after a Python interruption.

    hold is seconds of axis input, seconds on a hold trigger or True to wait
    for its live threshold. A short pulse on a hold can be cancelled early.
    The caller must check the selected actor, preview or panel afterwards.
    """
    chosen = _resolve(bindings(p, action), action, key, kw.get("alternate", False))
    required = chosen.get("required")
    if hold is True:
        require(required, "no hold trigger for this action")
        hold = required
    require(isinstance(hold, (float, int)) and 0 <= hold <= 10, "invalid hold duration")
    require(not hold or action in _AXES or required, "action does not accept continuous input")
    require(not chosen.get("held"), "trigger already held")
    if key and key != chosen["key"]:
        p.note("remapped input", action=action, requested=key, current=chosen["key"])
    base = dict(action=action, key=chosen["key"], token=uuid4().hex)
    args = {k: chosen[k] for k in ("ref", "trigger") if k in chosen}
    start, expired = time.monotonic(), False
    try:
        while True:
            down = p.write("player_key", **base, **args, press=True, **kw)
            require(down.get("sent"), f"press not dispatched for {action}")
            ack = time.monotonic()
            elapsed = ack - start
            duration = down.get("held", elapsed)
            if not hold or duration >= hold:
                break
            # A slow projection read can leave too little of the 450 ms
            # release window for another input. Finish this shot and observe.
            if pan_stop and (pan_stop(elapsed) or time.monotonic() >= min(start + hold, ack + .32)):
                break
            require(elapsed < hold + 2, f"hold stalled at {duration} seconds")
            args["continuation"] = True
    except Stop as exc:
        # A late continuation can reach the game after it already released the
        # axis. Keep the last acknowledged press. Never restart the gesture.
        if not (action in _AXES and not required and args.get("continuation")
                and str(exc).endswith("hold expired before next input")):
            raise
        expired = True
    finally:
        up = p.write("player_key", **base, release=True)
    if expired:
        require(up.get("watchdog") and up.get("sent"), "axis expired without confirmed release")
        p.note("camera hold cut short", action=action, key=base["key"])
    if up.get("detached"):
        p.note("original mapping gone before release", action=action, sent=False)
    else:
        require(up.get("sent"), f"release uncertain for {action} (watchdog may have fired)")
    require(not up.get("hoverChanged"), "selection hover changed during release, inspect result")
    if required:
        def reset():
            # A newly blocked key does not prove its hold trigger reset.
            return not any(row.get("held") for row in p.read("live_keys")
                           if row["action"] == action and row.get("trigger") == chosen["trigger"])
        p.wait(reset, timeout=.8, label="hold trigger reset")
    return {"key": chosen["key"], "press": down, "release": up}


key = _send_key


_CAMERA = {
    "center": ("IA_FocusOnCity", "F"),
    "top": ("IA_CameraToggleTopDownView", "G"),
    "left": ("IA_CameraX", "A"), "right": ("IA_CameraX", "D"),
    "up": ("IA_CameraY", "W"), "down": ("IA_CameraY", "S"),
    "yawQ": ("IA_CameraYaw", "Q"), "yawE": ("IA_CameraYaw", "E"),
    "in": ("IA_CameraZoomIn", "MouseScrollUp"),
    "out": ("IA_CameraZoomOut", "MouseScrollDown"),
}


def _distance(a, b):
    require(len(a) == len(b) > 0, "landmark list changed")
    return max((max(abs(x["x"] - y["x"]), abs(x["y"] - y["y"]))
                if x["inFront"] and y["inFront"] else
                (math.inf if x["inFront"] != y["inFront"] else 0))
               for x, y in zip(a, b))


def camera(p, direction, hold=0, points=None, mapping=None):
    """Center, toggle top view, pan, rotate or zoom. Verify stable projections."""
    require(direction in _CAMERA, f"choose a direction from {list(_CAMERA)}")
    action, default = _CAMERA[direction]
    if points is None:
        cells = [r["i"] for r in p.read("cells", limit=8)["cells"]]
        require(cells, "no city anchors, pass world points")
        first = p.read("cell_centres", cells=cells)
        refs = [r["ref"] for r in first]
        before = [r["screen"] for r in first]

        def project():
            rows = p.read("cell_centres", cells=cells)
            require([r["ref"] for r in rows] == refs, "city changed during camera movement")
            return [r["screen"] for r in rows]
    else:
        def project():
            return p.read("project_route", points=points)
        before = project()
    require(before and (direction == "center" or any(z["inFront"] for z in before)),
            "need visible landmarks for camera feedback")
    viewport = p.read("viewport")
    sent = key(p, action, mapping or default, hold=hold)
    p.sleep(.25 if direction == "center" else .08)
    last, still = before, 0

    def settled():
        nonlocal last, still
        cur = project()
        still = still + 1 if _distance(last, cur) <= 1 else 0
        last = cur
        if still < 2:
            return
        if direction == "center":
            if not inside(cur[0], viewport, margin=.44):
                return
        elif _distance(before, cur) < 2:
            return
        return cur

    after = p.wait(settled, timeout=4.5, label="stable camera and expected landmark change")
    require(p.read("viewport") == viewport, "viewport resized during camera movement")
    return {"direction": direction, "input": sent, "before": before, "after": after}


def navigate(p, action, expect, key=None, disappear=False, hold=0, alternate=False):
    """Check a panel appears or disappears after an active navigation action."""
    from surface import find
    require(action not in {"IA_ActorSelection", "IA_Construct"} and not action.startswith("IA_Camera"),
            "use a targeted preview, selection or camera operation")
    require(isinstance(expect, dict) and expect, "supply a visible panel selector")
    require(bool(find(p.ui(), **expect)) == disappear, "panel precondition failed")
    sent = _send_key(p, action, key, hold=hold, alternate=alternate)

    def changed():
        hits = find(p.ui(), **expect)
        if bool(hits) != disappear:
            return {"visible": bool(hits), "matches": len(hits)}

    proof = p.wait(changed, timeout=3, label=f"panel transition after {action}")
    return {"input": sent, **proof}


def _landmark(p, city, i, cell):
    require(city and not (i is not None and cell is not None), "specify a city and one target")
    mark = {"city": city}
    if cell is not None:
        rows = p.read("landmark_cells", city=city, cells=[cell])
        require(len(rows) == 1 and rows[0]["i"] == cell, "unknown city cell")
    else:
        districts = [d for d in p.read("districts", city=city, id=i) if d["city"] == city]
        if i is None:
            homes = [d for d in districts if "Housing" in d["type"] and not d["underConstruction"]]
            require(homes, "no completed housing district, specify an id or a cell")
            d = min(homes, key=lambda d: (not d["type"].startswith("Housing"), d["id"]))
        else:
            hits = [d for d in districts if d["id"] == i]
            require(len(hits) == 1, f"no unique district #{i} in that city")
            d = hits[0]
        mark.update(i=d["id"], district=d["ref"], type=d["type"])
        rows = p.read("landmark_cells", city=city, district=d["ref"])
        require(rows and all(r.get("district") == d["ref"] for r in rows), "district has no footprint")
    mark["cells"] = [{"i": r["i"], "ref": r["ref"]} for r in rows]
    return mark


def mark_landmark(p, name, city, i=None, cell=None):
    """Save a district footprint or one city cell in the current run without moving."""
    require(isinstance(name, str) and name.strip(), "supply a landmark name")
    mark = _landmark(p, city, i, cell)
    path = p.home / "landmarks.json"
    marks = load(path, {})
    marks[name] = mark
    save(path, marks)
    return {"name": name, **mark}


def _frame(rows, view):
    """Normalized offset and span of the original footprint on screen."""
    screens = [r["screen"] for r in rows]
    if not all(s["inFront"] for s in screens):
        return None
    offsets, spans = [], []
    for k, size in (("x", view["width"]), ("y", view["height"])):
        values = [s[k] / size for s in screens]
        offsets.append((max(values) + min(values) - 1) / 2)
        spans.append(max(values) - min(values))
    return offsets, spans


def _framed(frame):
    return frame and all(abs(d) <= .13 and abs(d) + width / 2 <= .36
                         for d, width in zip(*frame))


def _stable(p, observe, previous, view):
    last, count = previous, 0

    def sample():
        nonlocal last, count
        current = observe()
        drift = _distance([r["screen"] for r in last], [r["screen"] for r in current])
        count = count + 1 if drift <= 1 else 0
        last = current
        return current if count >= 2 else None

    rows = p.wait(sample, timeout=4.5, interval=.03, label="stable landmark projections")
    require(p.read("viewport") == view, "viewport resized while framing")
    return rows


def frame(p, points=None, cells=None, x=56, y=50, tolerance=5):
    """Aim at viewport percentages. Recenter or zoom out for obstructed projections."""
    targets = points if points is not None else cells
    require((points is None) != (cells is None) and isinstance(targets, list) and targets,
            "pass one nonempty list of world points or city cells")
    require(0 < x < 100 and 0 < y < 100 and 0 < tolerance < 50, "use viewport percentages")
    city = p.read("cities")["selected"] if cells else None
    return _pan(p, city, cells, points, x, y, tolerance)


def _over_bottom_hud(screen, view):
    """Portraits and construction info reach above the usual bottom margin."""
    return .30 <= screen["x"] / view["width"] <= .70 and screen["y"] >= .80 * view["height"]


def placement_clear(screen, view):
    return (inside(screen, view, .15) and screen["x"] >= .27 * view["width"]
            and not _over_bottom_hud(screen, view))


def _pan(p, city, cells, points, x, y, tolerance):
    """With no tolerance, move only axes that clip the placement area."""
    view = p.read("viewport")

    def observe():
        if cells:
            return p.read("landmark_cells", city=city, cells=cells)
        return [{"screen": s} for s in p.read("project_route", points=points)]

    def offset(rows):
        data = _frame(rows, view)
        return [round(100 * (d + .5) - target, 3) for d, target in zip(data[0], (x, y))]

    rows = _stable(p, observe, observe(), view)
    before = [r["screen"] for r in rows]
    moves, stalled = [], False
    # Initial screen percentage points per second. Refine from settled
    # motion here, not from another view with a different zoom or pitch.
    rates = [125, 165]
    recoveries = 0
    while True:
        # Pan only from a usable projection. A distant city cell can be
        # behind the eye, or the current zoom can hit a camera boundary.
        bounds = _frame(rows, view)
        if (not bounds and (tolerance is not None or not rows[0]["screen"]["inFront"])
                or stalled or (bounds and tolerance is not None and max(bounds[1]) > .95 and recoveries < 4)):
            require(recoveries < 4, f"cannot frame {cells or points} after {moves}; check view and split targets")
            direction = "out"
            if not bounds and city and not recoveries and bindings(p, _CAMERA["center"][0]):
                direction = "center"
            key(p, *_CAMERA[direction], focusCity=city)
            p.sleep(.35 if direction == "center" else .12)
            rows = _stable(p, observe, rows, view)
            moves.append({"direction": direction, "projection": _frame(rows, view)})
            stalled, rates = False, [125, 165]
            recoveries += 1
            continue
        limits = [tolerance, tolerance]
        if tolerance is None:
            # Fit the longest ordered prefix in x=27–85%, y=15–85% (80%
            # above portraits). Later marks get a fresh view if necessary.
            x = 56
            while True:
                bounds = _frame(rows, view)
                if bounds:
                    inset = 2.5 if any(_over_bottom_hud(r["screen"], view) for r in rows) else 0
                    y = 50 - inset
                    limits = [28.95 - 50 * bounds[1][0], 34.95 - inset - 50 * bounds[1][1]]
                    if min(limits) > 0:
                        break
                require(len(rows) > 1, "first placement cell behind camera, change view first")
                cells, rows, before = cells[:-1], rows[:-1], before[:-1]
        delta = offset(rows)
        axis = max(range(2), key=lambda j: abs(delta[j]) - limits[j])
        error = delta[axis]
        if abs(error) <= limits[axis]:
            break
        # Aim inside the boundary. A single tap near the edge often leaves
        # a second tap still necessary, especially for wide tolerances.
        aim = abs(error) - .4 * limits[axis]
        duration = min(.4, aim / rates[axis]) if aim > 5 else 0
        direction = (("left", "right"), ("up", "down"))[axis][int(error > 0)]
        require(len(moves) < 14, f"pan did not converge, offset in percentage points: {delta}")
        next_check = .1

        def near_target(elapsed):
            # Each projected sample costs an input frame. Send short bursts
            # without a round trip between every pair of key events.
            nonlocal next_check
            if elapsed < next_check:
                return False
            next_check = elapsed + .1
            sample = observe()
            if not _frame(sample, view):
                return True
            remaining = offset(sample)[axis] * math.copysign(1, error)
            return remaining <= max(limits[axis], .2 * abs(error)) or remaining > abs(error) + 1

        sent = key(p, *_CAMERA[direction], hold=duration, focusCity=city, pan_stop=near_target)
        p.sleep(.08)
        rows = _stable(p, observe, rows, view)
        if not _frame(rows, view):
            moves.append({"direction": direction, "projection": None})
            continue
        delta = offset(rows)
        watchdog = bool(sent["release"].get("watchdog"))
        moves.append({"direction": direction, "offset": {"x": delta[0], "y": delta[1]},
                      "watchdog": watchdog})
        shift = (error - delta[axis]) * math.copysign(1, error)
        stalled = shift <= 0
        if not stalled and duration and not watchdog:
            rates[axis] = min(300, max(65, (rates[axis] + shift / duration) / 2))

    after = [r["screen"] for r in rows]
    return {"center": {"x": round(x + delta[0], 3), "y": round(y + delta[1], 3)},
            "offset": {"x": delta[0], "y": delta[1]}, "moves": moves,
            "viewport": view, "before": before, "after": after,
            "allInside": all(inside(s, view) for s in after)}


def _focus(p, mark):
    city, district = mark["city"], mark.get("district")
    cells = [c["i"] for c in mark["cells"]]
    refs = [c["ref"] for c in mark["cells"]]
    view = p.read("viewport")
    require(not p.read("player_build_state").get("kind"), "exit placement before framing a shot")
    require(not p.read("player_pointer").get("selected"), "close the district tracker first")

    def observe():
        rows = p.read("landmark_cells", city=city, cells=cells, district=district)
        require([r["ref"] for r in rows] == refs, "landmark removed or original cells changed")
        return rows

    rows = _stable(p, observe, observe(), view)
    moves, rate = [], [None, None]
    # Start with short pulses. Estimate each signed axis speed from this
    # scene's observed projection shift, including the player's camera settings.
    stalled = False
    for _ in range(14):
        frame = _frame(rows, view)
        if _framed(frame):
            break
        axis, duration = None, 0
        if frame is None and "center" not in moves:
            direction = "center"
        elif frame is None or stalled or max(frame[1]) > .68:
            require(moves.count("out") < 4, "could not fit the landmark at this zoom")
            direction = "out"
        else:
            delta, span = frame
            axis = max(range(2), key=lambda j: abs(delta[j]) - min(.13, .36 - span[j] / 2))
            error = delta[axis]
            polarity = math.copysign(1, rate[axis] or 1)
            direction = (("left", "right"), ("up", "down"))[axis][int(error * polarity > 0)]
            duration = min(.34, .85 * abs(error / rate[axis])) if rate[axis] else min(.09, abs(error) / 3)
        key(p, *_CAMERA[direction], hold=duration, focusCity=city)
        moves.append(direction)
        p.sleep(.35 if direction == "center" else .1)
        rows = _stable(p, observe, rows, view)
        after = _frame(rows, view)
        stalled = False
        if axis is None:
            rate = [None, None]
        elif after:
            shift = frame[0][axis] - after[0][axis]
            stalled = abs(shift) < .004
            if not stalled:
                rate[axis] = shift / duration * (1 if direction in ("right", "down") else -1)
    require(_framed(_frame(rows, view)), f"landmark outside central frame after {moves}")

    def distance(row):
        s = row["screen"]
        return math.hypot(s["x"] / view["width"] - .5, s["y"] / view["height"] - .5)

    for anchor in sorted(rows, key=distance):
        cursor = move(p, anchor["screen"])
        p.sleep(.08)
        hit = p.read("player_pointer")
        cell_hit = (hit.get("hover") or {}).get("ref")
        district_hit = (hit.get("district") or {}).get("ref")
        if district and district_hit != district:
            continue
        if cell_hit and cell_hit != anchor["ref"]:
            continue
        current = observe()
        require(_framed(_frame(current, view)), "landmark moved during hover")
        point = next(r["screen"] for r in current if r["i"] == anchor["i"])
        require(all(abs(cursor[k] - point[k]) <= 3 for k in ("x", "y")), "anchor moved")
        proof = "cell hover" if cell_hit else "district hover" if district else "projection and cursor"
        return {"city": city, "district": district, "i": mark.get("i"), "cell": anchor["i"],
                "proof": proof, "viewport": view, "screen": point, "moves": moves,
                "footprint": [{"cell": r["i"], **r["screen"]} for r in current]}
    raise Stop("landmark projected into frame but actual hover did not match")


def focus_district(p, i, city):
    """Frame an existing district, using its live city ref and numeric district id."""
    require(i is not None, "supply a district id")
    return _focus(p, _landmark(p, city, i, None))


def recall_landmark(p, name):
    """Return to a named footprint in its original city without selecting it."""
    marks = load(p.home / "landmarks.json", {})
    require(name in marks, f"unknown landmark, available names: {list(marks)}")
    return {"name": name, **_focus(p, marks[name])}


OPS = {"bindings": bindings, "camera": camera, "frame": frame, "navigate": navigate,
       "focus_district": focus_district, "mark_landmark": mark_landmark,
       "recall_landmark": recall_landmark}
