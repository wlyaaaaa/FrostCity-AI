"""Inspect and operate political panels with the ordinary player controls.

politics(p) includes current timers, laws and a panel index. Use ideas=True
for the research tree, or topic=... / law=... to narrow a large tree. The
default community list covers the capital. Set city to a player city id/ref
for another city. Asset names omit DA_. A group's share is of the listed
city population. possible is advisory. The visible control still decides.

Examples of plan arguments, with actual ids and captions taken from this run:

  political_open  {"section":"research"}
  political_step  {"where":{"name":"ButtonWidget","caption":"Resources"},
                   "expect":{"name":"ButtonWidget","caption":"Resources","checkedPX":true}}
  political_step  {"where":{"name":"OpenTextButtonClickableAreaButton","researchTopic":"..."},
                   "expect":{"name":"StartResearchButton","researchTopic":"..."}}
  research_start  {"topic":"...","community":"...","outcome":"..."}
  political_open  {"section":"community","community":"..."}
  community_action {"community":"...","action":"RequestFunds_CA"}
  political_open  {"section":"council"}
  political_step  {"where":{"name":"NegotiateButton"},
                   "expect":{"class":"WBP_Parliament_NegotiationsIntroPanel_C"}}
  council_vote    {"agenda":"...","law":"..."}

Use political_step for tabs, factions, promises, voting terms, emergency
sessions, results, cornerstones and utopia nodes. 'where' accepts surface
selectors, section and context (a substring of the surrounding card), or
the exact 'where' printed by politics. 'expect' is a newly visible UI match,
'gone' a previously visible one that must disappear. For negotiations select
the intended side and their visible offer separately, verify each check mark,
then review the group's complete terms before accepting. Re-read promises,
the active law or action timer to establish the actual effect. Panel changes
prove navigation only. Use the tooltip operation to inspect requirements.
Checkable PX controls get press, release and click by default. Set full=False
for a click alone. Use hold=True only when the button requests it. Blocking charter proposals
go through the explicit decision operation. Never retry on missing proof.

Community opening, Request Funds and starting research have live UI traces.
Confirm session clock origins, law flags, unlocked research choices, detached
idea trackers, holds, voting, late-game widgets and DLC counters in game.
Inspect issues for missing fields. The 1.7 UI uses radical. The separate
radicalIdea query is unavailable, so filtering it for False cannot prove a
topic is non-radical. Missing indicators mean unknown.
"""
import re

from core import Stop, require
from surface import economic_entries, enabled, find, press, select, texts


_ROOTS = {
    "research": ("IdeaTree", "ResearchNode", "ResearchTopicSelectionPanel", "ResearchTreeButton"),
    "council": ("Parliament", "HoDButton", "HODButton", "CharterLaw", "LawList", "DelegateSelection"),
    "community": ("FactionCommunityRatio", "CommunityPanelNew", "CommunityActionButton",
                  "DoomsayerGathering", "DoomsayersGathering", "PlagueTracker", "PlagueQuest",
                  "RallyTracker", "ProtestTracker", "OngoingAction"),
    "utopia": ("UtopiaTool", "UtopiaNode", "C1_Utopia", "Cornerstone", "FactionUtopiaButton",
               "WBP_C1_FactionUtopiaPanel_C", "WBP_C1_HUD_UtopiaBuilderButtonContainer_C"),
}
_CARDS = ("_Negotiation_choice_", "_Negotiation_option_", "_Negotiationsingle_",
          "_ParliamentAdditionalPolicy_", "_ResearchTopicSelectionPanelForTracker_",
          "_ResearchNode_", "_CommunityActionButton_", "_CommunityPanelNew_",
          "_CommunitySharedIdeaBracket_", "_UtopiaNodeDetailsPanel_", "_LawPolicy_")
_FIELDS = ("name", "class", "item", "community", "communityCity", "communityAction", "policy", "law", "researchTopic",
           "offer", "extremeLaw", "checkable", "checkedPX", "requiresHold", "duration", "obscuredBy")


def _scope(u):
    """Assign shown descendants in one pass. Ignore unrelated detached trackers."""
    scope, cards = {}, {}
    for r in u["nodes"]:
        if not r.get("shown"):
            continue
        parent, i = r.get("parent"), r["id"]
        s = scope.get(parent)
        if not s:
            label = r["class"] + " " + r["name"]
            s = next((k for k, keys in _ROOTS.items() if any(t in label for t in keys)), None)
            if not s or "UtopiaCreator" in label:
                continue
        scope[i] = s
        if any(key in r["class"] for key in _CARDS):
            cards[i] = r
        elif parent in cards:
            cards[i] = cards[parent]
    return scope, cards


def add_vote(u, scope, pages):
    """Keep a single prediction bar together with its visible negotiation cards."""
    if "council" not in pages:
        return
    rows = [r for r in u["nodes"] if scope.get(r["id"]) == "council" and not r.get("coveredPage")]
    bars = [r["id"] for r in rows if r["class"] == "WBP_Parliament_VotingPredictionBar_C"]
    if len(bars) != 1:
        return
    bar = {r["name"]: r for r in u["nodes"] if r.get("owner") == bars[0]}
    counts = [bar.get(side + "NumberFixedText", {}) for side in ("For", "Undecided", "Against")]
    if not all(r.get("shown") and r.get("text", "").isdecimal() for r in counts):
        return
    vote = dict(zip(("for", "undecided", "against"), (int(r["text"]) for r in counts)))
    total = sum(vote.values())
    pages["council"]["vote"] = vote
    tips = [r["tooltip"] for k, r in bar.items() if k.endswith("HoverAreaButton") and r.get("shown") and r.get("tooltip")]
    if tips:
        vote["breakdown"] = tips
    # A hidden percentage marker identifies the ordinary majority on a full bar.
    marker = bar.get("RequiredPercentagePointCanvasContainer", {}).get("shown")
    label = bar.get("MajorityRequiredHeaderText", {})
    header = label.get("text", "").lower() if label.get("shown") else ""
    required = None
    if total == 100 and marker is False and bar.get("AbsoluteMajorityContainer", {}).get("shown"):
        required = total // 2 + 1
    elif total == 100 and marker and ("two-thirds" in header or "三分之二" in header):
        required = (total * 2 + 2) // 3
    elif total == 100 and marker and ("unanimity" in header or "完全一致" in header):
        required = total
    if required:
        vote.update(required=required, shortIfAllUndecided=max(0, required - vote["for"] - vote["undecided"]))

    # Even an unwilling group's button can be clickable. Use the card's status.
    children = {}
    for r in rows:
        children.setdefault(r.get("owner"), {})[r["name"]] = r
    for card in rows:
        if card["class"] != "WBP_Parliament_Negotiation_choice_C":
            continue
        fields = children.get(card["id"], {})
        button = fields.get("StartNegotiationButton", {})
        name = children.get(button.get("id", -1), {}).get("ButtonFixedText", {}).get("text")
        status = fields.get("IsNegotiationAvailableText", {}).get("text", "")
        seats = re.search(r"\d+", fields.get("FactionOrSocietyNumberofmembers_Text", {}).get("text", ""))
        willing = {"<positive": True, "<negative": False}.get(status.partition(">")[0])
        attitude = fields.get("FactionOrSocietyAttitude_Text", {}).get("text", "")
        vote.setdefault("negotiations", []).append(dict(
            community=card.get("community"), name=name, seats=int(seats[0]) if seats else None,
            willing=willing, reason=re.sub(r"<[^>]*>", "", status), attitude=re.sub(r"<[^>]*>", "", attitude)))


def panel(u):
    """Shown texts and enabled candidates, including untitled faction entries."""
    scope, cards = _scope(u)
    result = {}
    parents = {r.get("parent") for r in u["nodes"] if r.get("shown")}
    px_ids = {r["id"] for r in u["nodes"] if r.get("px")}
    entries = economic_entries(r for r in u["nodes"] if r["id"] in scope)
    by_card, attached = {}, set()
    for i, entry in entries.items():
        if i in cards:
            by_card.setdefault(cards[i]["id"], []).append(entry)
    for row in u["nodes"]:
        i = row["id"]
        if i not in scope:
            continue
        section = result.setdefault(scope[i], {"text": [], "controls": []})
        if i in entries and i not in cards:
            section.setdefault("economy", []).append(entries[i])
        if row.get("text"):
            section["text"].append(row["text"])
        if "percent" in row:
            section.setdefault("progress", []).append({"name": row["name"], "percent": row["percent"]})
        if row.get("tooltip"):
            section.setdefault("tooltips", []).append(row["tooltip"])
        if "Radical" in row["name"] or "ExtremeLaw" in row["name"]:
            if row["class"] == "ScaleBox" and i not in parents:
                continue  # The container stays visible even when its ornament is hidden.
            item = {"name": row["name"]}
            card = cards.get(i)
            if card:
                item.update({k: card[k] for k in ("researchTopic", "law", "policy") if k in card})
                item["labels"] = texts(u, card)
            section.setdefault("indicators", []).append(item)
        if not (row.get("px") or row.get("boundEvent")) or not row.get("path"):
            continue
        if not row.get("px") and row.get("owner") in px_ids:
            continue
        control = {k: row[k] for k in _FIELDS if k in row}
        control["where"] = {k: row[k] for k in ("path", "guard") if k in row}
        control["candidate"] = enabled(u, row)
        control["labels"] = texts(u, row)
        if i in cards and cards[i]["id"] in by_card:
            control["economy"] = by_card[cards[i]["id"]]
            attached.add(cards[i]["id"])
        if i in cards and cards[i] != row:
            context = texts(u, cards[i])
            if context != control["labels"]:
                control["context"] = context
        section["controls"].append(control)
    for i in by_card.keys() - attached:
        # A visible offer may have no separate control on the current page.
        result[scope[i]].setdefault("economy", []).extend(
            dict(e, card=cards[i]["name"]) for e in by_card[i])
    add_vote(u, scope, result)
    if "council" in result:
        section = result["council"]
        shown = {c[k] for c in section["controls"] for k in ("name", "class")}
        pages = (("AccpetResultsButton", "results"), ("AcceptNegotiation_Button", "terms"),
                 ("StartNegotiationButton", "delegations"), ("VoteButton", "vote"),
                 ("WBP_ParliamentAdditionalPolicy_C", "policies"), ("WBP_LawCategoryButton_C", "laws"),
                 ("ManagementButton", "lobby"), ("CircularIconHUDButton", "HUD"))
        section["page"] = next((page for key, page in pages if key in shown), "unknown")
    return result


def politics(p, city=None, ideas=False, laws=None, topic=None, law=None, ui=True):
    """Include the visible law catalogue even when only the HUD button is shown."""
    if laws is None:
        laws = ui and not (ideas or topic)
    state = p.read("politics", city=city, ideas=bool(topic or ideas), laws=bool(law or laws),
                   topic=topic, law=law)
    for group, options in (("ideas", "choices"), ("laws", "options")):
        if group not in state:
            continue
        unique = []
        for row in state[group]:
            if options in row:
                choices = []
                for choice in row[options]:
                    if choice not in choices:
                        choices.append(choice)
                row = dict(row, **{options: choices})
            if row not in unique:
                unique.append(row)
        state = dict(state, **{group: unique})
    if ui:
        state["panel"] = panel(p.ui())
    return state


def _matches(u, selector, controls=False):
    test = dict(selector)
    section, context = test.pop("section", None), test.pop("context", None)
    scope, cards = _scope(u)
    rows = []
    for r in find(u, **test):
        if controls and (r["id"] not in scope or not (r.get("px") or r.get("boundEvent"))):
            continue
        if section and scope.get(r["id"]) != section:
            continue
        card = cards.get(r["id"])
        if context and (not card or not any(context in t for t in texts(u, card))):
            continue
        rows.append(r)
    return rows


def _reason(u, where):
    pages = panel(u)
    council = pages.get("council", {})
    names = {where.get("name"), "ButtonWidget", "StartResearchButton", "VoteButton", "NegotiateButton",
             "StartNegotiationButton", "AcceptNegotiation_Button", "MyTermsDecisionButton",
             "TheirTermsCheckmarkButton", "ProposeButtonWidget", "GoBackButton"}
    visible = [{k: c[k] for k in ("name", "community", "candidate", "checkedPX", "obscuredBy", "researchTopic")
                if k in c} | {"labels": c["labels"][:2]}
               for page in pages.values() for c in page["controls"] if c["name"] in names]
    return (f"Check politics.panel and alerts before another input. Council page={council.get('page')}, "
            f"blockers={u.get('blockers', [])}, controls={visible}")


def _activate(p, u, where, hold=False, full=None, continuation=False):
    require(where and not set(where).intersection({"id", "owner", "parent", "window", "slot"}),
            "Use a stable widget identity, never a snapshot index")
    rows = _matches(u, where, True)
    if len(rows) != 1 or not enabled(u, rows[0]):
        status = "disabled or covered" if len(rows) == 1 else f"{len(rows)} matches"
        raise Stop(f"{where}: {status}. " + _reason(u, where))
    r = rows[0]
    if r["name"] == "StartNegotiationButton":
        for group in panel(u)["council"].get("vote", {}).get("negotiations", []):
            if group.get("community") == r.get("community"):
                require(group["willing"] is not False, f"Negotiation unavailable: {group}")
    require(bool(r.get("requiresHold")) == hold, "Check the displayed hold requirement")
    extra = {"continuation": True} if continuation else {}
    if r.get("px"):
        if full is None:
            full = bool(r.get("checkable"))
        return press(p, r, **({"hold": True} if hold else {"full": full}), **extra)
    require(not full and not hold, "A bound click cannot substitute for a hold")
    return press(p, r, event=r["boundEvent"], **extra)


def _ready(p, where, timeout=3, already=None):
    """Wait out a panel fade before input. Never repeat an input."""
    last = None
    def visible():
        nonlocal last
        last = u = p.ui()
        if already and _matches(u, already):
            return u
        rows = _matches(u, where, True)
        require(len(rows) <= 1, f"Ambiguous political control: {where}")
        if rows and enabled(u, rows[0]):
            return u
    try:
        return p.wait(visible, timeout=timeout, label=f"available {where}")
    except Stop as exc:
        if last is not None and str(exc).startswith("No proof of available"):
            raise Stop(f"{exc}. " + _reason(last, where)) from exc
        raise


def political_step(p, where, expect=None, gone=None, hold=False, full=None, timeout=3,
                   ready=0, ensure=False, proposing=False):
    """Dispatch once. Wait for the specified UI transition and return fresh evidence."""
    require(expect or gone, "Specify the new control or the disappearing panel")
    if where.get("name") in ("MyTermsDecisionButton", "TheirTermsCheckmarkButton") and expect and "checkedPX" in expect:
        expect = {**where, **expect}
        expect.pop("guard", None)
    u = _ready(p, where, ready, expect if ensure else None) if ready else p.ui()
    if proposing:
        c = p.read("politics").get("council", {})
        require(c.get("phaseName") == "Agenda" and not c.get("agenda") and not c.get("forced")
                and c.get("hasVoted") is False,
                f"Check the existing session before proposing: {c}")
    if expect:
        if ensure and not gone and len(_matches(u, expect)) == 1:
            return {"unchanged": True, "panel": panel(u)}
        require(not _matches(u, expect), f"Already present: {expect}. Check politics.panel or use ensure=true.")
    if gone:
        if len(_matches(u, gone)) != 1:
            raise Stop(f"Expected a single disappearing control {gone}. " + _reason(u, where))
    targets = _matches(u, where, True)
    receipt = _activate(p, u, where, hold, full)
    target = targets[0]

    def changed():
        current = p.ui()
        if expect:
            found = _matches(current, expect)
            if not found:
                return
            # The panel shell and motto appear before its content fades in.
            if expect.get("class") == "WBP_CommunityPanelNew_C" and not any(
                    name.get("text") for panel_row in found
                    for name in find(current, owner=panel_row["id"], name="FractionNameText")):
                return
        if gone and (_matches(current, gone) or not current.get("roots") or current.get("failures")):
            return
        if target["name"] == "NegotiateButton" and not find(current, name="StartNegotiationButton"):
            return
        if target["name"] == "StartNegotiationButton" and not find(
                current, name="AcceptNegotiation_Button", community=target.get("community")):
            return
        return current

    u = p.wait(changed, timeout=timeout, label="political panel transition")
    return {"receipt": receipt, "panel": panel(u), "observed": p.read("politics")}


def political_open(p, section, community=None, ensure=False):
    """Open a specific HUD panel. For icon-only groups use the current model id."""
    full = None
    if section == "community":
        require(community, "Supply an exact community id")
        where = {"class": "WBP_FactionCommunityRatioElement_C", "community": community, "checkedPX": False}
        expect = {"class": "WBP_CommunityPanelNew_C", "community": community}
    elif section == "council":
        where = {"name": "CircularIconHUDButton", "within": ".HoDButton."}
        expect = {"class": "WBP_ParliamentHub_C"}
    elif section == "utopia":
        where = {"name": "CircularIconHUDButton", "within": "UtopiaBuilderButton"}
        expect = {"class": "WBP_C1_FactionUtopiaPanel_C"}
        full = True
    else:
        require(section == "research", "Choose community, council, research or utopia")
        where = {"name": "SmallButtonResearch", "within": ".IdeaTreeButton."}
        expect = {"name": "IdeaTreeHub"}
    return political_step(p, where, expect=expect, ensure=ensure, full=full)


def _unique(items, key, value):
    found = [i for i in items if i.get(key) == value]
    require(len(found) == 1, f"Missing or ambiguous {key}={value}")
    return found[0]


def _action(state, community, action):
    group = _unique(state.get("communities", []), "community", community)
    return _unique(group.get("actions", []), "id", action)


def _action_page(p, community, where):
    """The action list returns to page one and creates new tabs after use."""
    u = p.ui()
    group = {"class": "WBP_CommunityPanelNew_C", "community": community}
    if not find(u, **group):
        political_open(p, "community", community)
        u = p.ui()
    visited = set()
    while not find(u, **where):
        root = _unique(find(u, **group), "community", community)
        tabs = find(u, within=root["path"] + ".", **{"class": "WBP_CategoryButtonCommunityLayout_C"})
        chosen = _unique(tabs, "checkedPX", True)
        require(not visited or chosen["path"] in visited, "Community panel changed during navigation")
        visited.add(chosen["path"])
        nxt = next((t for t in tabs if t["path"] not in visited and t.get("checkable") and enabled(u, t)), None)
        require(nxt, f"No visible action {where['communityAction']} for {community}")
        visited.add(nxt["path"])
        press(p, nxt, full=True)

        def switched():
            v = p.ui()
            if find(v, path=nxt["path"], checkedPX=True) and find(v, name="ActionButton", community=community):
                return v
        u = p.wait(switched, label="community action page")
    return u


def community_action(p, community, action, city=None, hold=False, full=None, browse=False):
    """One-step actions. For multi-panel requests use political_step to prove the next panel."""
    before = p.read("politics", city=city)
    old = _action(before, community, action)
    require(old.get("possible") and not old.get("cooldownWeeks"), "Action unavailable or on cooldown")
    where = {"name": "ActionButton", "community": community, "communityAction": action,
             "communityCity": before["city"]}
    receipt = _activate(p, _action_page(p, community, where) if browse else p.ui(), where, hold, full)

    def executed():
        state = p.read("politics", city=city)
        require(state["city"] == before["city"], "City changed after action")
        now = _action(state, community, action)
        if now.get("cooldownWeeks", 0) > 0 or (old.get("everExecuted") is False and now.get("everExecuted")):
            return {"before": old, "after": now, "receipt": receipt, "observed": state}

    return p.wait(executed, label=f"{community} {action} execution or new cooldown")


def _research_view(p, idea, variant):
    """Select a supporter on the open topic, verifying its identity on the start button."""
    topic, target = idea["topic"], variant["community"]
    u = p.ui()
    buttons = find(u, name="StartResearchButton", researchTopic=topic)
    if len(buttons) == 1 and buttons[0].get("community") == target:
        return u
    require(len(buttons) == 1 and buttons[0].get("path"), f"Open the research choices for {topic}")
    start = buttons[0]
    panel_path = start["path"].rsplit(".", 1)[0] + "."
    outcomes = {c["community"]: c.get("outcome") for c in idea["choices"] if c.get("community")}
    supporters = sum(o == variant["outcome"] for o in outcomes.values())
    visited, tried = set(), set()

    def selectors(view):
        return find(view, within=panel_path, **{"class": "WBP_CommunityFactionSelectorElement_C"})

    while start.get("community") != target:
        previous = start.get("community")
        require(previous in outcomes and previous not in visited, "Research selection changed unexpectedly")
        visited.add(previous)
        cards = selectors(u)
        selected = _unique(cards, "checkedPX", True)
        remaining = [c for c in cards if c.get("checkedPX") is False and c.get("checkable")
                     and c["path"] not in tried and enabled(u, c)]
        require(remaining, f"No selectable research card left for {target}")

        # Anonymous icons share a bracket by outcome. Use it only to order the search.
        def rank(card):
            same = card.get("owner") == selected.get("owner")
            group_size = sum(c.get("owner") == card.get("owner") for c in cards)
            return same != (outcomes[previous] == variant["outcome"]), group_size != supporters

        card = min(remaining, key=rank)
        tried.update((selected["path"], card["path"]))
        press(p, card, full=True)

        def changed():
            view = p.ui()
            active = [c for c in selectors(view) if c.get("checkedPX")]
            if len(active) != 1 or active[0]["path"] != card["path"]:
                return
            current = find(view, path=start["path"], researchTopic=topic)
            if len(current) == 1 and current[0].get("community") not in (None, previous):
                return view, current[0]

        u, start = p.wait(changed, timeout=6, label=f"supporter selection on {topic}")
    return u


def _open_idea(p, idea, tabs):
    topic = idea["topic"]
    start = {"name": "StartResearchButton", "researchTopic": topic}
    u = p.ui()
    if find(u, **start):
        return
    if not find(u, name="IdeaTreeHub"):
        tree = {"name": "SmallButtonResearch", "within": ".IdeaTreeButton."}
        _activate(p, _ready(p, tree), tree)
        u = p.wait(lambda: (v if find(v := p.ui(), name="IdeaTreeHub") else None), label="IdeaTreeHub")
    button = {"name": "OpenTextButtonClickableAreaButton", "researchTopic": topic}
    if tabs == "auto":
        if not find(u, **button):
            all_tabs = [r for r in _matches(u, {"name": "ButtonWidget", "within": ".ResearchSubcategorySelector."}, True)
                        if enabled(u, r) and r.get("path")]
            seen = []
            for t in all_tabs:
                if t.get("checkedPX"):
                    seen.append(texts(u, t))
                    continue
                _activate(p, u, {"path": t["path"]}, full=True)
                u = _ready(p, {"path": t["path"], "checkedPX": True})
                seen.append(texts(u, t))
                if find(u, **button):
                    break
            require(find(u, **button), f"Topic {topic} not found across research tabs {seen}")
    else:
        caption = tabs if isinstance(tabs, str) else tabs.get(idea.get("category"))
        if caption:
            tab = {"name": "ButtonWidget", "caption": caption, "within": ".ResearchSubcategorySelector."}
            u = _ready(p, tab, already=button)
            if not find(u, **button):
                selected = _matches(u, tab, True)[0]
                if not selected.get("checkedPX"):
                    _activate(p, u, tab, full=True)
                    _ready(p, {"path": selected["path"], "checkedPX": True})
    _activate(p, _ready(p, button, timeout=5), button)
    p.wait(lambda: find(p.ui(), **start), label=f"research choices for {topic}")


def research_start(p, topic=None, community=None, outcome=None, hold=False, radical=None, radical_idea=None, tabs=None):
    """Require live IDs. Optionally require either game radical flag to match before dispatch."""
    require(community and outcome, "Specify both the sponsor and the exact outcome")
    state = politics(p, ideas=True, topic=topic, ui=False)
    r = state.get("research", {})
    require(r.get("active") and r.get("anyInProgress") is False, "Check current research first")
    if topic is None:
        matches = [i for i in state.get("ideas", []) if any(v.get("community") == community and
                   v.get("outcome") == outcome for v in i.get("choices", []))]
        require(len(matches) == 1, f"Check options(kind=ideas). Matching topics: {matches}")
        topic = matches[0]["topic"]
    matches = [i for i in state.get("ideas", []) if i.get("topic") == topic]
    if not matches:
        stem = topic.partition("_")[0]
        similar = [i for i in politics(p, ideas=True, ui=False).get("ideas", [])
                   if i["topic"].partition("_")[0] == stem]
        raise Stop(f"No visible {topic}. Check options(kind=ideas, detail=true). Same prefix: {similar}")
    require(len(matches) == 1, f"Check options(kind=ideas, detail=true) in this scenario. {topic}: {matches}")
    idea = matches[0]
    require(idea.get("available") and idea.get("unlocked"), f"Idea not available: {idea}")
    for field, expected in (("radical",radical), ("radicalIdea",radical_idea)):
        if expected is not None:
            require(type(expected) is bool and idea.get(field) is expected,
                    f"{topic}: expected {field}={expected}, observed {idea.get(field)}")
    variant = _unique(idea.get("choices", []), "community", community)
    require(variant.get("outcome") == outcome and variant.get("blocked") is False
            and variant.get("researched") is False, f"Research choice unavailable or unverified: {variant}")
    where = {"name": "StartResearchButton", "researchTopic": topic, "community": community}
    if tabs is not None:
        _open_idea(p, idea, tabs)
    u = _research_view(p, idea, variant)
    if not any(enabled(u, b) for b in find(u, **where)):
        u = _ready(p, where)
    selected = _unique([c for c in panel(u)["research"]["controls"]
                        if c["name"] == "StartResearchButton" and c.get("researchTopic") == topic],
                       "community", community)
    receipt = _activate(p, u, where, hold)

    def started():
        current = p.read("politics").get("research", {})
        if current.get("anyInProgress"):
            require(current.get("topic") == topic and current.get("outcome") == outcome,
                    "Unexpected research started. Inspect the idea tree.")
            return current

    return {"receipt": receipt, "idea": idea, "selected": selected,
            "started": p.wait(started, timeout=5, label=f"{topic} / {outcome}. Check politics.research")}


def council_vote(p, agenda, law=None, hold=False, timeout=12, finish=False):
    """Vote on a named proposal. Report the result panel separately from a law changing."""
    state = politics(p, laws=True, law=law, ui=False)
    c = state.get("council", {})
    require(c.get("agenda") == agenda and c.get("inParliament") and c.get("hasVoted") is False,
            "Check the current session and agenda")
    if law is None:
        matches = [l["law"] for l in state.get("laws", []) if agenda in l.get("options", [])]
        require(len(matches) == 1, f"Missing or ambiguous law for {agenda}")
        law = matches[0]
    initial = _unique(state.get("laws", []), "law", law)
    require(agenda in initial.get("options", []), "Agenda does not match the selected law")
    results = {"class": "WBP_Parliament_ResultsScreenPanel_C"}
    button = {"name": "VoteButton", "section": "council", "policy": agenda}
    u = _ready(p, button)
    require(not find(u, **results), "Results already shown")
    now = p.read("politics").get("council", {})
    require(now.get("session") == c.get("session") and now.get("agenda") == agenda and now.get("inParliament")
            and now.get("hasVoted") is False, f"Council changed before vote: {now}")
    receipt = _activate(p, u, button, hold)

    def voted():
        u = p.ui()
        if find(u, **results):
            return u

    u = p.wait(voted, timeout=timeout, interval=.25, label="visible vote results")
    if finish:
        accept = {"name": "AccpetResultsButton", "section": "council"}
        try:
            ready = _ready(p, accept, timeout)
            require(find(ready, **results), "Check the current results panel")
            u = ready
            receipt["continue"] = _activate(p, u, accept, continuation=True)
            p.wait(lambda: not find(p.ui(), **results), label="vote results closed")
        except Stop as exc:
            shown = texts(u, find(u, **results)[0])
            raise Stop(f"Vote submitted for {agenda}. Results shown: {shown}. "
                       f"Results panel closure unconfirmed. Do not vote again. {exc}") from exc
    observed = politics(p, laws=True, law=law, ui=False)
    current = _unique(observed.get("laws", []), "law", law)
    return {"receipt": receipt, "result": panel(u), "observed": observed, "texts": texts(u) if finish else [],
            "previousPolicy": initial.get("active"), "currentPolicy": current.get("active"),
            "newlyInForce": current.get("active") == agenda and initial.get("active") != agenda}


def _law_entry(u, law):
    """Locate a standard or charter law button in the open Council law list."""
    rows = _matches(u, {"class": "WBP_Parliament_LawPolicy_C", "law": law}, True)
    if rows:
        return rows[0]
    charter = [r for r in _matches(u, {"law": law, "section": "council"}, True)
               if r.get("class") != "WBP_ParliamentAdditionalPolicy_C"
               and r.get("name") != "ProposeButtonWidget"
               and ("CharterLaw" in r.get("class", "") or "CharterLaw" in r.get("name", ""))]
    return charter[0] if len(charter) == 1 else None


def _browse_law(p, category, law, council, card):
    """Navigate from the lobby or another open law. Never change the agenda."""
    require(council.get("phaseName") == "Agenda" and not council.get("agenda") and not council.get("forced")
            and council.get("hasVoted") is False, f"Preserve the current agenda. Check politics.laws: {council}")
    if not council.get("inParliament"):
        political_open(p, "council", ensure=True)
    u = p.ui()
    if find(u, **{"class": "WBP_ParliamentAdditionalPolicy_C"}):
        back = {"name": "GoBackButton", "within": ".Parliament_PolicyChoicePanel."}
        political_step(p, back, gone=back, ready=3)
    elif not find(u, **{"class": "WBP_LawCategoryButton_C"}):
        lobby = {"name": "ManagementButton", "within": ".LobbyScreenPanel."}
        political_step(p, lobby, gone=lobby, full=True, ready=14, proposing=True)
    if category == "auto":
        u = p.ui()
        row = _law_entry(u, law)
        if not row:
            all_tabs = [r for r in _matches(u, {"class": "WBP_LawCategoryButton_C"}, True)
                        if enabled(u, r) and r.get("path")]
            seen = []
            for t in all_tabs:
                if t.get("checkedPX"):
                    seen.append(texts(u, t))
                    continue
                select(p, {"path": t["path"]}, ensure=True)
                u = p.ui()
                seen.append(texts(u, t))
                row = _law_entry(u, law)
                if row:
                    break
            require(row, f"Law {law} not found across council tabs {seen}")
    else:
        tab = {"class": "WBP_LawCategoryButton_C", "caption": category}
        _ready(p, tab)
        select(p, tab, ensure=True)
        row = p.wait(lambda: _law_entry(p.ui(), law), timeout=4, label=f"law entry {law}")
    target = {"path": row["path"]} if row.get("path") else {"class": row["class"], "law": law}
    if "CharterLaw" in row.get("class", "") or "CharterLaw" in row.get("name", ""):
        political_step(p, target, expect={"class": "WBP_CharterLawSelectionModal_C"}, full=False, ready=4)
        return _ready(p, {"class": "WBP_CharterLawSelectionModal_C"}, already={"class": "WBP_CharterLawSelectionModal_C"})
    political_step(p, target, gone=target, full=False, ready=4)
    return _ready(p, card, already=card)


def council_card(p, policy, timeout=2.5, category=None):
    """Expand one visible card. Supply a localized category (or 'auto') to open its law first."""
    state = politics(p, laws=True, ui=False)
    council = state.get("council", {})
    group = [law for law in state.get("laws", []) if policy in law.get("options", [])]
    card = {"class": "WBP_ParliamentAdditionalPolicy_C", "policy": policy}
    u = p.ui()
    if category and not find(u, **card):
        require(len(group) == 1, f"Check politics.laws for {policy}. Matching laws: {group}")
        require(group[0].get("active") != policy, f"Already in force: {group[0]}")
        u = _browse_law(p, category, group[0]["law"], council, card)
    if find(u, **{"class": "WBP_CharterLawSelectionModal_C"}):
        def charter_ready():
            v = p.ui()
            if find(v, **{"class": "WBP_CharterLawSelectionModal_C"}) and find(v, name="ProposeButtonWidget"):
                summary = panel(v)
                if summary.get("council", {}).get("vote"):
                    return summary
        summary = p.wait(charter_ready, timeout=timeout, label=f"charter law modal {policy}")
        proposal = _unique(summary["council"]["controls"], "name", "ProposeButtonWidget")
        return {"receipt": None, "panel": summary, "proposal": proposal, "charter": True,
                "council": p.read("politics").get("council"), "laws": group}
    rows = find(u, **card)
    require(len(rows) == 1 and not rows[0].get("obscuredBy"),
            f"Check politics.laws and supply category to open {policy}. Council: {council}, law: {group}")

    def opened():
        v = p.ui()
        shown = find(v, name="ProposeButtonWidget")
        if len(shown) == 1 and shown[0].get("policy") == policy:
            summary = panel(v)
            if summary.get("council", {}).get("vote"):
                return summary
    receipt = None
    summary = opened()
    if not summary:
        receipt = p.write("council_card", policy=policy, others=True)
        p.sleep(.12)
        try:
            summary = p.wait(opened, timeout=timeout, label=f"expanded council card {policy}")
        except Stop as exc:
            if not str(exc).startswith("No proof of expanded council card"):
                raise
            current = panel(p.ui()).get("council", {})
            raise Stop(f"{exc}. Inspect politics.panel.council; visible: {current.get('text')}") from exc
    proposal = _unique(summary["council"]["controls"], "name", "ProposeButtonWidget")
    return {"receipt": receipt, "panel": summary, "proposal": proposal,
            "council": p.read("politics").get("council"), "laws": group}


OPS = {"council_card": council_card, "politics": politics, "political_open": political_open, "political_step": political_step,
       "community_action": community_action, "research_start": research_start, "council_vote": council_vote}
