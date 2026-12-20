"""Use fresh UMG rows. A dispatch receipt alone is never a proof of success.

    rows = find(p.ui(), px=True, name="ActionButton", caption="...")
    click(p, {"path": rows[0]["path"]}, expect={"name": "OtherPanel"})

Find uses exact fields, 'within' for a path fragment and 'caption' for a
visible descendant string. Use 'ui' to list controls and obtain current paths
and event names. IDs last for a single snapshot only. Supply a distinct
postcondition to click/hold/select. For a low-level press the caller verifies
the actual world or panel effect. 'event' accepts only the matching child
binding exposed on a row. 'full' requests press, release and click.

Tree visibility includes active switcher children, opacity, input visibility
and known modal screens. It is not Slate pixel hit-testing. Detached trackers,
scroll clipping, hover text, hold completion and bindings beyond the recorded
1.7 sessions require live confirmation. Tooltip reads only displayed content.
"""

import time

from core import require

MAP = "WBP_UtopiaCreator_MapSelectionSection_MapSelectionButton_C"


def _branch(u, root):
    if root is None:
        return [n for n in u["nodes"] if n.get("shown")]
    root_id = root["id"] if isinstance(root, dict) else root
    ids = {root_id}
    rows = []
    for n in u["nodes"]:
        if n["id"] == root_id or n.get("parent") in ids:
            ids.add(n["id"])
            if n.get("shown"):
                rows.append(n)
    return rows


def texts(u, root=None):
    return [n["text"] for n in _branch(u, root) if n.get("text")]


def economic_entries(rows):
    """Join visible amounts and icon assets by widget ownership, including icon-only entries.

    An asset name is evidence for identifying a resource, not a translated
    resource name. Never pair by order, or use the icon's circle or shadow.
    """
    nodes = {r["id"]: r for r in rows if r.get("shown")}
    entries = {}
    for r in nodes.values():
        if r["class"] == "WBP_EconomicLayoutEntry_C":
            layout = nodes.get(r.get("owner"), {})
            entries[r["id"]] = dict(layout=layout.get("name"), entry=r["name"],
                                    display=None, icon="unknown")
    for r in nodes.values():
        owner = r.get("owner")
        if r["name"] == "EntryText" and owner in entries:
            entries[owner]["display"] = r.get("text")
        elif r["class"] == "PXImage" and r["name"] == "IconImage" and r.get("icon"):
            widget = nodes.get(owner, {})
            entry = widget.get("owner")
            if widget.get("class") == "WBP_IconWidget_C" and widget["name"] == "IconImage" and entry in entries:
                entries[entry]["icon"] = r["icon"]
    return entries


def find(u, *, within=None, caption=None, **criteria):
    def match(row):
        if not row.get("shown") or not all(k in row and row[k] == v for k, v in criteria.items()):
            return False
        if within is not None and within not in row.get("path", ""):
            return False
        return caption is None or any(caption in s for s in texts(u, row))
    return [r for r in u["nodes"] if match(r)]


def one(u, **criteria):
    rows = find(u, **criteria)
    require(len(rows) == 1, f"Expected one shown control for {criteria}, got {len(rows)}")
    return rows[0]


def _usable(row):
    if row.get("class") == MAP and not (row.get("available") is True
            and row.get("locked") is False and row.get("paywalled") is False):
        return False
    return (row.get("shown") and row.get("enabled") and not row.get("locked")
            and not row.get("paywalled") and row.get("available") is not False
            and not row.get("obscuredBy"))


def enabled(u, row):
    """A candidate only. Revalidate the current entry and trigger in Lua."""
    if not _usable(row):
        return False
    if row.get("px"):
        if not row.get("activePX") or row.get("held"):
            return False
        if row.get("holdClass") and row.get("requiresHold") is None:
            return False
        if row.get("requiresHold") and not row.get("duration", 0) > 0:
            return False
        if row.get("abilityWidget") and not (row.get("ability") and row.get("abilityOwner")):
            return False
        if abs(row.get("offset", 0)) >= 125:
            return False
        if "innerEnabled" in row:
            return row["innerEnabled"] is True
        controls = [n for n in find(u, owner=row["id"]) if n["class"] in ("PXButton", "Button")]
        return len(controls) == 1 and bool(_usable(controls[0]) and controls[0].get("visibilityAllowsHit"))
    if row["class"] in ("PXButton", "Button"):
        owners = find(u, id=row.get("owner"))
        return bool(row.get("boundEvent") and row.get("visibilityAllowsHit")
                    and owners and _usable(owners[0]) and not owners[0].get("px"))
    return bool(row.get("visibilityAllowsHit") and "value" in row and row.get("locked") is False)


def _released(p, ticket):
    def check():
        state = p.read("gesture", id=ticket["gesture"])
        require(not state.get("error"), f"Gesture release failed: {state.get('error')}")
        return state if state.get("released") or state.get("gone") else None
    return p.wait(check, timeout=ticket["delayMs"] / 1000 + 2, label="gesture release or control retirement")


def press(p, row, **kwargs):
    """Dispatch one previously observed control. Callers must prove the result."""
    require(row.get("path") and row.get("shown") and not row.get("obscuredBy"), "Missing or covered control")
    if not kwargs.get("hover"):
        require(row.get("enabled"), "Disabled control")
        if not kwargs.get("scroll"):
            require(_usable(row), "Locked control")
            require(bool(row.get("requiresHold")) == bool(kwargs.get("hold")), "Wrong gesture for hold state")
            if row.get("px"):
                require(row.get("activePX") and row.get("innerEnabled") is not False, "Inactive or disabled button")
    receipt = p.write("probe_press", path=row["path"], guard=row.get("guard"), **kwargs)
    if kwargs.get("hold"):
        p.sleep(receipt["delayMs"] / 1000)
        receipt["release"] = _released(p, receipt)
    return receipt


def ui(p, where=None, labels=False):
    """Read the current controls or select arbitrary shown rows. No dispatch."""
    u = p.ui()
    rows = (find(u, **where) if where is not None else
            [r for r in find(u) if r.get("px") or r.get("boundEvent") or "value" in r or "scroll" in r])
    return {"roots": u["roots"], "blockers": u.get("blockers", []), "failures": u.get("failures", []),
            "scanMs": u.get("scanMs"), "rows": [
                dict(r, candidate=enabled(u, r), **({"labels": texts(u, r)} if labels else {})) for r in rows]}


def _target(p, where):
    require(where and "id" not in where, "Choose a stable control by name, path or label")
    u = p.ui()
    return u, one(u, **where)


def _act(p, target, expect, gone, timeout=3, **gesture):
    u, row = target
    require(enabled(u, row), "Control is unavailable")
    require(bool(expect) != bool(gone), "Specify one distinct expected or disappearing UI selector")
    proof = expect or gone
    require("id" not in proof, "Use a stable proof selector")

    def proof_rows(view):
        # A caption on a covered pause page cannot prove navigation.
        rows = [r for r in view["nodes"] if not r.get("coveredPage")]
        return find({"nodes": rows}, **proof)

    before = proof_rows(u)
    require(len(before) == int(bool(gone)), "Postcondition already true or ambiguous")
    dispatch = press(p, row, **gesture)

    def after():
        v = p.ui()
        if not v.get("roots"):
            return None
        found = proof_rows(v)
        if gone:
            if not found and not v.get("failures"):
                return {"gone": gone}
        elif len(found) == 1:
            return {"appeared": found[0]}
    return {"receipt": dispatch, "proof": p.wait(after, timeout=timeout, label=f"UI change {proof}")}


def click(p, where, expect=None, gone=None, full=False, event=None, timeout=3, **guards):
    """Click once and prove a change. Pass event only for an observed boundEvent."""
    return _act(p, _target(p, where), expect, gone, timeout, full=full, event=event, **guards)


def hold(p, where, expect=None, gone=None, timeout=3, **guards):
    """Hold through the native threshold. Never invoke the held callback explicitly."""
    return _act(p, _target(p, where), expect, gone, timeout, hold=True, **guards)


def select(p, where, field="checkedPX", value=True, event=None, ensure=False, **guards):
    """Change a selection. With ensure=True, an already selected tab needs no input."""
    u, row = _target(p, where)
    require(field in ("checkedPX", "chosen", "communitySelection", "startingFactionSelected", "selectedPX")
            and isinstance(value, bool) and isinstance(row.get(field), bool),
            "Expected a known selection state")
    if row[field] is value:
        require(ensure is True, "Already selected")
        return {"unchanged": True, field: value, "path": row["path"]}
    proof = {"path": row["path"], field: value}
    # A fading tab can still need a second look. Ready tabs already have
    # the guard that dispatch rechecks against the live selection state.
    before = {"path": row["path"], field: not value, "guard": row["guard"]}
    if not enabled(u, row):
        u, row = _target(p, before)
    return _act(p, (u, row), proof, None, full=event is None, event=event, **guards)


def slide(p, where, value, district=None, **guards):
    """Use this for slider handle readback. Verify any downstream allocation separately."""
    u, row = _target(p, where)
    require(enabled(u, row) and "value" in row and row["value"] != value, "Unavailable or unchanged slider")
    receipt = press(p, row, slider=value, old=row["value"], district=district, **guards)

    def proof():
        rows = find(p.ui(), path=row["path"])
        if len(rows) == 1 and abs(rows[0]["value"] - value) < 0.0001:
            return rows[0]
    return {"receipt": receipt, "handle": p.wait(proof, label="slider handle")}


def scroll(p, where, offset=None):
    """Center a visible map entry, or move a ScrollBox to an absolute offset."""
    _, row = _target(p, where)
    if offset is None:
        require(abs(row["offset"]) >= 125, "Map entry is centered")
        receipt = press(p, row, scroll=True)
    else:
        require(row.get("scroll") is not None and offset != row["scroll"], "Missing or unchanged scroll offset")
        receipt = press(p, row, scroll=offset, old=row["scroll"])

    def moved():
        rows = find(p.ui(), path=row["path"])
        if len(rows) == 1:
            cur = rows[0]
            if (offset is None and abs(cur["offset"]) < 125) or (
                    offset is not None and abs(cur["scroll"] - offset) < 0.001):
                return cur
    return {"receipt": receipt, "control": p.wait(moved, label="scroll position")}


def _tips(u):
    labels = set()
    for n in find(u):
        if n.get("hovered") and n.get("tooltip"):
            labels.add(n["tooltip"])
        if ("tooltip" in n["class"].lower() or "HoverConsequences" in n["name"]
                or "ChoiceDescription" in n["class"] or n["name"] == "SlotForConsequences"):
            labels.update(texts(u, n))
    return labels


def tooltip(p, where):
    """Observe hover hints. New unrelated overlays can also appear, so return candidates."""
    u, row = _target(p, where)
    before = _tips(u)
    if row.get("hovered"):
        return {"observed": sorted(before), "alreadyHovered": True}
    require(row.get("px"), "Move the cursor over this control first")
    receipt = press(p, row, hover=True)
    p.sleep(0.36)
    after = _tips(p.ui())
    release = _released(p, receipt)
    return {"newCandidates": sorted(after - before), "release": release}


_LOADING = {"WBP_GameplayLoadingScreen_C", "WBP_InitializationLoadingScreen_C"}


def acknowledge_load(p, screen, timeout):
    receipt = press(p, screen, continueLoad=True)
    sent = time.monotonic()
    retry = receipt.get("event") == "Space"

    def closed():
        nonlocal retry
        u = p.ui()
        remaining = [n for n in find(u) if n["class"] in _LOADING]
        if remaining:
            # The prompt can appear before the window accepts keys. Once it
            # disappears, never send a key to a later screen (Space pauses play).
            if retry and 3 <= time.monotonic() - sent < timeout:
                retry = False
                if (len(remaining) == 1 and remaining[0].get("path") == screen["path"]
                        and not find(u, **{"class": "WBP_FadeWidget_C"})
                        and any(n.get("text") for n in find(u, name="KBM_PressText", window=remaining[0]["id"]))):
                    receipt["retry"] = press(p, remaining[0], continueLoad=True)
            return False
        retry = False
        if not u.get("roots"):
            return False
        if screen["class"] == "WBP_InitializationLoadingScreen_C" and p.mode == "loading":
            if not find(u, **{"class": "WBP_KBM_MainMenuScreen_C"}):
                return False
            p.mode = "menu"
        return u
    return receipt, p.wait(closed, timeout=timeout, interval=.25, label="load screen closed")


def continue_load(p, timeout=30):
    """Acknowledge a ready loading screen. World readiness is a separate check."""
    screens = [n for n in find(p.ui()) if n["class"] in _LOADING]
    require(len(screens) == 1, "Expected one loading screen")
    receipt, _ = acknowledge_load(p, screens[0], timeout)
    return {"receipt": receipt, "closed": True}


OPS = {"ui": ui, "click": click, "hold": hold, "select": select, "slide": slide,
       "scroll": scroll, "tooltip": tooltip, "continue_load": continue_load}
