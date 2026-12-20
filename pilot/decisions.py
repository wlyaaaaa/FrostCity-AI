"""Player-visible prompts. Read alerts, then choose(id=..., choice=...) with
the two IDs from that result. Even single-option prompts need a decision.
Choices include the button's own bound preview where available. hint=True
returns that preview or explicitly requests a hover if none was bound.
For a known follow-up, pass expect="new visible substring".

For a digging result, expand the group, focus a marked expedition, inspect
its map pin, then read the result and any follow-up choices separately. Each
step needs its own current IDs. Explicit Close buttons are controls in their
own right. Neither closing nor choosing a deferral implies resolution.
If a new blocking panel shows no choice besides Close, choose checks it
again once. choicesPending means no choices were detected. closeOnlyVisible
describes the current controls, not whether more options will appear.
Read alerts again before deciding whether to close it.
The receipt describes the UI transition only. Check the city, quest or site
for effects. A vanished notice can also mean expiry. An interruption, timeout
or missing proof after dispatch calls for inspection, never a blind retry.

The remaining field holds literal timer text when present. A timed tracker
means that icon type supports a timeout. The animated warning and ring do
not supply a numeric deadline. Replayed opening, guidance, dialogue and
expedition frames offline. Tracker animation, timeouts, later story variants
and hold completion need live checks.
"""
from collections import defaultdict
from hashlib import blake2s
import json

from core import Stop, require
from surface import economic_entries, enabled, press, tooltip


_TRACKERS = {"WBP_ChoristersTracker_C", "WBP_LensesTracker_Shader_C",
             "WBP_GhostsTracker_Shader_C"}
_EVENT_WINDOWS = {"WBP_LensesMessageBig_C", "WBP_LensesMessagesNew_C",
                  "WBP_GhostsMessage_C", "WBP_AngryGhostsMessage_C", "WBP_HappyGhostsMessage_C"}
_MESSAGES = _EVENT_WINDOWS | {"WBP_ConfirmationDialog_C", "WBP_MainMenuModal_ResetChapterConfirmation_C",
                              "WBP_MiniatureModalForSpecialBuildingSlot_C"}
_NOTICES = {"WBP_NormalNotification_C", "WBP_CornerstoneNotification_C",
            "WBP_PopulationDeathNotification_C", "WBP_PopulationGrowthNotification_C",
            "WBP_BigNotification_Universal_C", "WBP_BigNotification_Research_C",
            "WBP_BarkMessage_C", "WBP_AngryBarkMessage_C"}
_STORY = {"WBP_PlagueTracker_C": "Plague marker",
          "WBP_DoomsayerGathering_Tracker_C": "Doomsayer gathering",
          "WBP_DLC1_PlagueTracker_SpecialQuestEntry_C": "Plague status"}
_PIN = {"WBP_FrostlandPin_Dilemma_Button_C", "WBP_S2_IndependentOutpostPin_Dilemma_Button_C"}
# Shared with the game-thread reader. A matched root keeps its whole visible
# branch, including controls and prices whose classes do not occur in this map.
PROMPTS = {
    "classes": {
        **dict.fromkeys(_TRACKERS, "tracker"), **dict.fromkeys(_STORY, "story"),
        **dict.fromkeys(_NOTICES, "notice"), **dict.fromkeys(_PIN, "pin"),
        **dict.fromkeys(_MESSAGES, "modal"),
        "WBP_DiggingSitesFrostlandManagementWidget_C": "expedition",
        "WBP_DiggingSiteExpeditionPanel_C": "site", "WBP_BasicStorySitePanel_C": "site",
        "WBP_DilemmaSiteChoicesWidget_C": "site", "WBP_FL_AdditionalChoicesList_C": "site",
        "WBP_S2_VoteOfConfidenceHUDWidget_C": "deadline",
    },
    "suffixes": {"_SpecialQuestEntry_C": "deadline", "Modal_C": "modal", "ConfirmationDialog_C": "modal"},
    "containers": {"CommunicationChannelsContainer": True, "ModalsContainer": True},
}
_TIME = {"QuestTimeLeftText", "OutburstTimeLeftText", "TimeLeftText", "TimeToTremorText",
         "TimerText"}
_HEAD = {"HeaderText", "ChoristerMessageHeaderText", "ChoristerMessageSubtitleText",
         "DialogHeader_Text", "PanelNameTitleText", "SubtitleUndergroundText",
         "QuestTitleText", "OutburstHeaderText", "SuccessfulExpeditionResultText",
         "DialogueNodeHeaderText", "DiggingSiteExpeditionResultsAvailableText"}
_SKIP = {"StartTheTwitchPollButton", "InputBlockerButton", "InputBlockerDummyButton",
         "ChoiceButtonInactiveFallbackButton", "RemoveNotificationButton",
         "FrostlandPanelStatusButton", "PADTooltipContainerButton"}


def _key(*items):
    return blake2s(json.dumps(items, ensure_ascii=False).encode(), digest_size=8).hexdigest()


def _kind(row, parent):
    cls = row["class"]
    if row["name"] == "ChannelMessageButton":
        return "channel"
    if cls in PROMPTS["classes"]:
        return PROMPTS["classes"][cls]
    for suffix, kind in PROMPTS["suffixes"].items():
        if cls.endswith(suffix):
            return kind
    if cls.startswith("WBP_") and parent.get("name") in PROMPTS["containers"]:
        return "modal"


def _tree(rows, blockers):
    kids = defaultdict(list)
    for row in rows.values():
        kids[row.get("parent")].append(row)

    def walk(node):
        yield node
        for child in kids[node["id"]]:
            # A confirmation nested inside another prompt has its own text,
            # identity and choices. Let the scanner visit it independently.
            if child["id"] not in blockers:
                yield from walk(child)
    return walk


def _buttons(kind, group, walk):
    """Select the innermost player control. In particular the outer choice
    description widget stays active even for a disabled inner option."""
    if kind == "deadline":
        return []
    if kind in {"pin", "channel"}:
        return [group[0]]
    if kind == "tracker":
        return [r for r in group if r["name"] == "LensesTrackerButton"]
    if kind == "expedition":
        if any(r["name"] == "CollapsedDiggingSitesValueText" for r in group):
            return [r for r in group if r["name"] == "DiggingSitesMergeButton"]
        return [r for r in group if r["class"] == "WBP_CartoManagement_DiggingSiteWidget_C"
                and any(k["name"] == "NotificationArrowOverlayContainer" for k in walk(r))]
    candidates = []
    for row in group:
        if row["name"] in _SKIP:
            continue
        if row.get("px"):
            if not any(k.get("px") and k is not row for k in walk(row)):
                candidates.append(row)
        elif row.get("boundEvent") and not any(
                k.get("px") and row.get("owner") == k["id"] for k in group):
            candidates.append(row)
    return candidates


def _panel(kind, root, group):
    names = {r["name"] for r in group}
    cls = root["class"]
    remaining = [r["text"] for r in group if r["name"] in _TIME and r.get("text")]
    if kind == "deadline" and not remaining:
        return
    if kind == "expedition" and "DiggingSiteExpeditionResultsAvailableText" not in names:
        return
    if kind == "pin" and not any(r["class"] == "WBP_NewSmallMarker_C" for r in group):
        return
    if kind == "site" and not any(
            r["class"] in {"WBP_DilemmaSiteChoicesWidget_C", "WBP_DiggingSiteExpeditionResultWidget_C",
                           "WBP_FrostlandOpenTextButtonWithChoiceDescription_C"} for r in group):
        return
    text = [r["text"] for r in group if r.get("text")]
    head = [r["text"] for r in group if r["name"] in _HEAD and r.get("text")]
    identity = head or [t for t in text if t not in remaining][:1]
    summary = " · ".join(dict.fromkeys(identity)) or cls
    if kind == "story":
        summary = " · ".join([_STORY[cls], *head])
        identity = head
    if kind == "pin":
        summary = "New site marker · " + root["name"]
    if kind == "tracker":
        summary = "Timed event icon · " + cls
    if kind == "channel":
        summary = "Event waiting at the time controls"
    ref = root.get("path") or root["name"]
    item = dict(id=kind + "-" + _key(ref, identity), kind=kind, widget=cls,
                summary=" ".join(summary.split())[:220], text=text, choices=[],
                blocking=kind in {"modal", "site", "channel"})
    if kind == "tracker" or remaining or "TimedModal" in cls:
        item["timed"] = True
        if remaining:
            item["remaining"] = remaining
        if "almostTimeout" in root:
            item["almostTimeout"] = root["almostTimeout"]
        if "ProgressBarMaterialImage" in names:
            item["ringVisible"] = True
        progress = [r["percent"] for r in group if "percent" in r]
        if progress:
            item["progress"] = progress
    return item


def _prompt_content(group, rows, shared):
    # Keep the label in place during the swap to a hover preview. Neither
    # its economic entries nor its temporary text identify the prompt.
    hidden = set()
    for r in group:
        if r.get("parent") in shared or r["name"] == "DialogueChoice_HoverConsequences":
            shared[r["id"]] = r
        elif r.get("parent") in hidden or r["name"] == "SlotForConsequences":
            hidden.add(r["id"])
        elif r.get("choiceLabel"):
            yield dict(r, text=r["choiceLabel"])
        elif r["name"] != "ButtonFixedText" or not rows.get(r.get("owner"), {}).get("choiceLabel"):
            yield r


def _preview(choice, row, card, walk, failures):
    # A disabled button and its hit area can carry the same formatted
    # tooltip. Don't borrow a resource explanation from a nested icon.
    sources = [card, row, *(n for n in walk(row) if n["id"] == row.get("inner"))]
    tips = dict.fromkeys(s for n in sources if (s := n.get("controlTip") or n.get("tooltip")) and s.strip())
    if tips:
        choice["tooltip"] = "\n".join(tips)
    preview = dict(card.get("preview") or {})
    for key, field in (("description", "ConsequenceText"), ("gameplay", "GameplayConsequenceText"),
                       ("amounts", "EntryText"), ("desires", "DesireNameText")):
        if key not in preview and card:
            values = [n["text"] for n in walk(card) if n["name"] == field and n.get("text")]
            if values:
                preview[key] = values if key in {"amounts", "desires"} else "\n".join(values)
    if preview:
        choice["preview"] = preview
    missing = []
    if not choice["enabled"] and not tips:
        missing.append("availability")
    # A bound but empty preview is normal for a deferral.
    if not tips and (not preview or any(f.get("node") == card.get("id") for f in failures)):
        missing.append("effects")
    if (preview.get("hasEconomy") and not preview.get("amounts")) or any(
            False in preview.get(k, []) for k in ("amounts", "desires")):
        missing.append("icons or amounts")
    if missing:
        choice["checkOnScreen"] = missing


def _choice(u, item, row, walk, rows):
    owner = rows.get(row.get("owner"), {})
    card = owner if owner.get("class", "").endswith("ButtonWithChoiceDescription_C") else {}
    body = [n["text"] for n in walk(row) if n.get("text") and (not card or n["name"] == "ButtonFixedText")]
    label = row.get("choiceLabel") or " ".join(body) or row["name"]
    if row["name"] == "DiggingSitesMergeButton":
        label = "Expand expedition results"
    elif row["class"] == "WBP_CartoManagement_DiggingSiteWidget_C":
        label = "Focus expedition with notification arrow · " + row["name"]
    elif item["kind"] == "pin":
        label = "Inspect marked site · " + row["name"]
    elif item["kind"] == "tracker":
        label = "Open event icon"
    elif item["kind"] == "channel":
        label = "Open pending event"
    content = [t for t in item["text"] if t not in item.get("remaining", ())]
    if prices := [e for e in item.get("economy", ()) if "card" not in e]:
        content.append(prices)
    if card.get("preview"):
        # Compare the bound terms, not the animated overlay or its temporary icons.
        content.append(sorted(card["preview"].items()))
    choice = dict(id=_key(item["id"], row.get("path"), row["name"], label, content),
                  label=label, enabled=bool(row.get("path") and enabled(u, row)))
    # A single confirmation widget can be reused for different districts or pins.
    target = {k: row[k] for k in ("district", "wildRef", "communityCity", "community") if row.get(k)}
    if target:
        choice.update(target=target, id=_key(choice["id"], target))
    if "Close" in row["name"] and not body:
        choice["role"] = "close"
    if row.get("obscuredBy"):
        choice.update(obscured=True, coveredBy=rows.get(row["obscuredBy"], {}).get("class", "unknown"))
    if row.get("requiresHold"):
        choice["hold"] = True
        choice["duration"] = row.get("duration")
    if row.get("tooltip"):
        choice["tooltip"] = row["tooltip"]
    if card or row["name"] == "DialogueChoiceButton" or (
            item["blocking"] and (row.get("controlTip") or not choice["enabled"])):
        _preview(choice, row, card, walk, u.get("failures", ()))
    return choice


def _scan(u):
    require(u.get("roots"), "No viewport roots. Prompt state is unknown.")
    rows = {r["id"]: r for r in u["nodes"] if r.get("shown")}
    walk = _tree(rows, set(u.get("blockers", [])))
    seen, consumed = set(), set()
    result = []
    for root in rows.values():
        if root["id"] in consumed:
            continue
        kind = _kind(root, rows.get(root.get("parent"), {}))
        if not kind:
            continue
        group = list(walk(root))
        shared = {}
        content = list(_prompt_content(group, rows, shared)) if kind in {"site", "modal"} else group
        item = _panel(kind, root, content)
        if item is None:
            continue
        if item["blocking"] and len(u.get("blockers", [])) == 1 and root["id"] in u["blockers"]:
            item["front"] = True
        consumed.update(r["id"] for r in group)
        if root.get("path") in seen:  # tracker also attached to a viewport
            continue
        if root.get("path"):
            seen.add(root["path"])
        actions = _buttons(kind, group, walk)
        # Tesla reuses one preview for all dialogue buttons. During the
        # animation a hover is not enough evidence to attribute the text.
        if shared:
            displayed = [n["text"] for n in shared.values() if n.get("text")]
            if displayed:
                item["sharedHoverText"] = displayed
        entries = economic_entries([n for n in group if n["id"] not in shared] if shared else group)
        if entries:
            cards = {}
            for r in group:
                if r["class"].endswith("ButtonWithChoiceDescription_C"):
                    cards[r["id"]] = r["id"]
                elif r.get("parent") in cards:
                    cards[r["id"]] = cards[r["parent"]]
            for i in entries.keys() & cards.keys():
                entries[i]["card"] = rows[cards[i]]["name"]
            item["economy"] = list(entries.values())
        item["choices"] = [_choice(u, item, row, walk, rows) for row in actions]
        if entries:
            for action, choice in zip(actions, item["choices"]):
                card = cards.get(action["id"])
                if card and any(cards.get(i) == card for i in entries):
                    choice["card"] = rows[card]["name"]
        if item["blocking"] and not any(c.get("role") != "close" for c in item["choices"]):
            item["closeOnlyVisible" if item["choices"] else "choicesPending"] = True
        result.append((item, actions))
    blocking = any(item["blocking"] for item, _ in result)
    for item, _ in result:
        if blocking and not item["blocking"]:
            for c in item["choices"]:
                c.update(enabled=False, obscured=True)
    return sorted(result, key=lambda pair: (not pair[0].get("front"), not pair[0]["blocking"]))


def alerts(u):
    """Return observed prompts, including disabled choices and raw text."""
    return [item for item, _ in _scan(u)]


def _prompt_ui(p):
    # The monitor subscribes to this read too. Keep its HUD and counter
    # branches in addition to every complete prompt subtree.
    from monitor import OBSERVE
    return p.read("ui_observe", prompts=OBSERVE)


def _observed(u, text):
    return any(r.get("shown") and text in r.get("text", "") for r in u["nodes"])


def choose(p, id, choice, *, hint=False, expect=None):
    """Select exactly one live control, then look for a separate UI change."""
    require(expect is None or isinstance(expect, str) and expect.strip(), "Empty expected text")
    u = p.ui()
    before = _scan(u)
    matches = [(item, opt, row) for item, rows in before if item["id"] == id
               for opt, row in zip(item["choices"], rows) if opt["id"] == choice]
    require(len(matches) == 1, "Prompt or choice changed or ambiguous. Read alerts again.")
    item, opt, row = matches[0]
    if opt.get("obscured"):
        front = next((a["summary"] for a, _ in before if a.get("front")), opt.get("coveredBy", "another decision"))
        raise Stop(f"Covered by {front}. Inspect alerts, handle the front panel first, then read fresh choices")
    if hint:
        if opt.get("tooltip") or opt.get("preview"):
            return dict(prompt=id, choice=opt)
        require(row.get("px") and row.get("path"), "This control has no hover route")
        target = {"path": row["path"]}
        if row.get("guard"):
            target["guard"] = row["guard"]
        result = tooltip(p, where=target)
        if not result.get("newCandidates") and not result.get("observed"):
            result["checkOnScreen"] = "No hover text captured. Inspect this choice on screen."
        return result
    require(opt["enabled"], f"Choice unavailable: {opt['label']}. Inspect alerts or use hint:true, do not force a hold")
    if expect is not None:
        require(not _observed(u, expect), "Expected text already present")
    args = {}
    if row.get("requiresHold"):
        args["hold"] = True
    elif not row.get("px"):
        args["event"] = require(row.get("boundEvent"), "No bound button event")
    elif item["kind"] in {"pin", "site", "expedition", "channel"}:
        args["full"] = True
    if (p.choice_week and item["kind"] == "modal" and not args.get("hold")
            and "UserPaused" not in p.seen_pause):
        args["choiceWeek"] = p.choice_week
    p.note("decision", prompt=id, choice=choice, title=item["summary"], caption=opt["label"])
    receipt = press(p, row, **args)
    rechecked = False

    def follow():
        nonlocal rechecked
        current = p.ui() if expect is not None else _prompt_ui(p)
        if not current.get("roots"):
            return
        if expect is not None and not _observed(current, expect):
            return
        after = alerts(current)
        new = [a for a in after if all(a["id"] != old["id"] for old, _ in before)]
        same = next((a for a in after if a["id"] == id), None)
        if item["kind"] == "tracker":
            if not any(a["widget"] in _EVENT_WINDOWS for a in new):
                return
            change = "panel opened"
        elif expect is not None:
            change = "new text visible"
        elif item["kind"] == "pin":
            if not any(a["blocking"] for a in new):
                return
            change = "panel opened"
        elif item["kind"] == "expedition" and row["name"] != "DiggingSitesMergeButton":
            if not any(a["kind"] in {"site", "pin"} for a in new):
                return
            change = "site marker or panel visible"
        elif same is None:
            if current.get("failures"):
                return
            change = "prompt no longer visible"
        elif any(c["label"] not in {old["label"] for old in item["choices"]}
                 for c in same["choices"]):
            change = "choices changed"
        else:
            return  # The same panel can briefly lose all buttons while closing.
        # A result can show its heading and Close before its choices appear.
        # Let the next poll refresh the entire panel, including choice IDs.
        if not rechecked and any(a.get("choicesPending") or a.get("closeOnlyVisible") for a in new):
            rechecked = True
            return
        return dict(transition=change, alerts=after)

    evidence = p.wait(follow, timeout=4, label="prompt transition after dispatch")
    return dict(receipt=receipt, prompt=id, choice=choice, **evidence)


OPS = {"alerts": lambda p: alerts(_prompt_ui(p)), "choose": choose}
