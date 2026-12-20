"""Start at the main menu with the game already running.
Omit map_name or ambition to inspect the current menu in stages via opening_next.

opening(communities=["Symbiosis","Solidarity","Change"], map_name=...,
        ambition=..., start=True, guidance=...) uses exact localized captions.
Other community button names include Dominion, Competition and Tradition.
Optional faction={"row":4,"side":"Right","name":...} uses the localized name
as a required check. Without it, leave the initial faction unforced. The default
stories="all" expects the five 1.7 slots. A list of zero-based slots selects
a subset. Pass story_names for an independent localized cross-check, especially
if the introduction is omitted. Difficulty is Easy, Normal, Hard or Extreme. For no ambition, use the
localized name of that option. start=False stops at the verified Start screen.
Use start_city() in the same session to confirm that exact setup.

With start=True the run also enters the city. Only acknowledge matched
opening messages. An unspecified guidance choice leaves the question open.
After any interruption inspect the current UI before acting again. Never play
the whole opening twice. speed(level) only changes an already running clock.

The live 1.7 Simplified Chinese run selected a map, three communities, a
specific faction, no ambition, all five stories and both variants before
loading the city. Subsets of stories and other locales need separate checks.
"""
from hashlib import file_digest
from pathlib import Path
import re
from time import monotonic

from core import load, require
from surface import MAP, acknowledge_load, enabled, find, one, press


TALE = "WBP_UtopiaCreator_TaleSelectionButton_C"
COMMUNITY = "WBP_UtopiaCreator_Communities_CommunitySelectionButton_C"
FACTION = "WBP_UtopiaCreator_Communities_StartingFactionCheckButton_C"
LOADING = "WBP_GameplayLoadingScreen_C"
CHOICE = "WBP_SmallOpenTextButton_C"
MODES = ("TeslaGeneratorSwitcher", "VolcanicNightSwitcher",
         "SurviviorModeSwitcher", "SerenityModeSwitcher")


def _rows(u, cls):
    return find(u, **{"class": cls})


def _label(u, name):
    matches = find(u, name=name)
    return matches[0].get("text") if len(matches) == 1 else None


def _owner(u, row):
    return one(u, id=row["owner"])


def _plain(s):
    return re.sub(r"<[^>]*>", "", s or "").strip()


def _button(u, name):
    b = one(u, name=name, px=True)
    require(b.get("enabled") and b.get("activePX") and not b.get("requiresHold"),
            f"{name} is unavailable or requires holding")
    return b


def _bound(row):
    cls = row["class"]
    child = "AreaButton" if cls == MAP else "Button"
    index = 2 if cls.endswith("_DifficultyPresetButton_C") else 0
    return (f"BndEvt__{cls.removesuffix('_C')}_{child}_K2Node_ComponentBoundEvent_"
            f"{index}_OnButtonClickedEvent__DelegateSignature")


def _wait(p, test, label, timeout=3, interval=.09):
    def poll():
        u = p.ui()
        return u if test(u) else None
    return p.wait(poll, timeout=timeout, interval=interval, label=label)


def _tap(p, row, test, label, delay=.22, **args):
    press(p, row, **args)
    p.sleep(delay)
    return _wait(p, test, label)


def _page(p, u, section, button="NextSectionButton"):
    return _tap(p, _button(u, button), lambda v: find(v, name=section),
                section, .6 if button == "UtopiaBuilderButton" else .48)


def _tales(p, u, stories):
    rows = _rows(u, TALE)
    slots = {r["slot"] for r in rows}
    wanted = set(range(5)) if stories == "all" else set(stories)
    require(len(rows) == len(slots) and slots and wanted <= slots,
            f"Expected story slots {sorted(wanted)}, found {sorted(slots)}")
    if stories == "all":
        require(slots == wanted, "Story roster changed. Review available slots.")
    def selected(v):
        return {r["slot"] for r in _rows(v, TALE) if r.get("chosen")}
    current = selected(u)
    for slot in sorted(current - wanted) + sorted(wanted - current):
        row = one(u, slot=slot, **{"class": TALE})
        require(row.get("available") and row.get("paywalled") is False
                and row.get("locked") is False, f"Story {slot} is unavailable")
        current ^= {slot}
        u = _tap(p, row, lambda v: selected(v) == current and len(_rows(v, TALE)) == len(slots),
                 f"selected stories {sorted(current)}", event=_bound(row))
    return u, sorted(wanted)


def _communities(p, u, communities, faction):
    def selected(v):
        return {r["name"] for r in _rows(v, COMMUNITY) if r.get("communitySelection")}
    require(not selected(u) and _label(u, "CommunitiesSelectionCounterText") == "0/3"
            and _label(u, "StartingFactionSelectionCounterText") == "0/1",
            "Unexpected prior community or faction selection")
    for i, name in enumerate(communities, 1):
        b = one(u, name=name, **{"class": COMMUNITY})
        require(b.get("locked") is False, f"Community unavailable: {name}")
        u = _tap(p, b, lambda v: selected(v) == set(communities[:i])
                 and _label(v, "CommunitiesSelectionCounterText") == f"{i}/3",
                 f"community {name}", event=_bound(b))
    if faction:
        group = one(u, name=f"StartingFactionSelectionSet{faction['row']}")
        b = one(u, owner=group["id"], name=f"{faction['side']}FactionSelectButton",
                **{"class": FACTION})
        require(not find(u, owner=b["id"], name="LockedImage"), "Faction locked")
        u = _tap(p, b, lambda v: _label(v, "StartingFactionSelectionCounterText") == "1/1",
                 "starting faction", event=_bound(b))
        actual = _plain(_label(u, "SelectedStartingFactionNameText"))
        require(actual == faction["name"], f"Unexpected faction: {actual!r}")
    require(selected(u) == set(communities), "Community selection changed")
    if not faction:
        require(_label(u, "StartingFactionSelectionCounterText") == "0/1", "Unexpected faction selection")
    labels = re.split(r"\s*[,，、]\s*", _plain(_label(u, "SelectedCommunitesListText")))
    require(len(set(labels)) == 3 and all(labels), f"Check community names: {labels}")
    return u, labels


def _cards(u):
    layout = one(u, name="MapSelectionEntriesRadioLayout")
    offsets = require(layout.get("offsets"), "No map carousel offsets")
    titles = {r["owner"]: r["text"] for r in find(u, name="MapTitleText") if r.get("text")}
    return [(titles[r["id"]], r, abs(offsets[r["slot"]]))
            for r in _rows(u, MAP) if r["id"] in titles and r["slot"] < len(offsets)]


def _map_header(u):
    if find(u, name="ChosenMapHeader"):
        return one(u, owner=one(u, name="ChosenMapHeader")["id"], name="MapTitleText")["text"]
    # Compact layout. A centered card can still be unselected.
    marks = {r["owner"] for r in find(u, name="CheckImage")}
    marked = [b["owner"] for b in find(u, name="MapSelectCheckButton") if b["id"] in marks]
    if not marked:
        return None
    require(len(marked) == 1, "Ambiguous map checkmarks")
    card = one(u, id=marked[0], **{"class": MAP})
    return one(u, owner=card["id"], name="MapTitleText")["text"]


def _map(p, u, target):
    visited = set()
    while True:
        cards = require(_cards(u), "No visible map cards")
        wanted = [c for c in cards if c[0] == target]
        if wanted:
            title, row, distance = min(wanted, key=lambda c: c[2])
            if distance < 125:
                break
        else:
            title, row, distance = max(cards, key=lambda c: c[1]["slot"])
        require(title not in visited, f"Cannot center {target!r}. Seen {sorted(visited)}")
        visited.add(title)
        u = _tap(p, row, lambda v: any(t == title and d < 125 for t, _, d in _cards(v)),
                 f"center {title}", .65, scroll=True)
    if _map_header(u) != target:
        require(enabled(u, row) and row.get("boundEvent") == _bound(row),
                f"Cannot confirm an available map button for {target!r}")
        u = _tap(p, row, lambda v: _map_header(v) == target,
                 f"selected map {target}", .36, event=row["boundEvent"])
    return u


def _switches(u):
    return {_owner(u, b)["name"]: b for b in find(u, name="CheckButton", px=True)
            if _owner(u, b)["name"] in MODES}


def _ambition(u):
    entry = _label(u, "EntryNameText")
    if find(u, name="ChosenAmbiionNameText"):
        return entry if entry == _label(u, "ChosenAmbiionNameText") else None
    if entry and _owner(u, _owner(u, one(u, name="EntryNameText")))["name"] == "ChoiceSwitcherWidget_Ambition":
        return entry


def _difficulty(u):
    if find(u, name="ChosenDifficultyPresetNameText"):
        return _label(u, "ChosenDifficultyPresetNameText")
    marks = {r["owner"] for r in find(u, name="HighlightImage")}
    marked = [b for b in find(u, px=True) if b["id"] in marks and b["name"].startswith("DifficultyPresetButton_")]
    if len(marked) == 1:
        return one(u, owner=marked[0]["id"], name="PresetNameText")["text"]


def _challenge(p, u, difficulty, modes, ambition, advance=False):
    b = _button(u, "DifficultyPresetButton_" + difficulty)
    caption = one(u, owner=b["id"], name="PresetNameText")["text"]
    if require(_difficulty(u), "Check selected difficulty") != caption:
        u = _tap(p, b, lambda v: _difficulty(v) == caption,
                 f"difficulty {caption}", .36, event=_bound(b))
    for name, value in modes.items():
        switches = _switches(u)
        require(name in switches and type(switches[name].get("checkedPX")) is bool,
                f"Cannot verify {name}")
        if switches[name]["checkedPX"] != value:
            u = _tap(p, switches[name], lambda v: _switches(v).get(name, {}).get("checkedPX") is value,
                     f"{name}={value}", .36, full=True)
    seen = set()
    while advance or (ambition is not None and _ambition(u) != ambition):
        advance = False
        current = require(_ambition(u), "Ambition title and summary disagree")
        require(current not in seen, f"Ambition {ambition!r} unavailable. Seen {sorted(seen)}")
        seen.add(current)
        b = one(u, name="RightArrowButton", owner=one(u, name="ChoiceSwitcherWidget_Ambition")["id"])
        u = _tap(p, b, lambda v: _ambition(v) and _ambition(v) != current, "next ambition", .35, full=True)
    return u, caption


def _review(u, config):
    one(u, name="ChallengeSection")
    require(not u.get("blockers") and not u.get("failures"), "Inspect the covered or incomplete challenge page")
    if not find(u, within="SummaryPanel") and not any(find(u, name=n) for n in
            ("ChosenMapHeader", "ChosenDifficultyPresetNameText", "ChosenAmbiionNameText", "ChosenCommunitiesHolderLayout")):
        return "per-page"
    require(_map_header(u) == config["map"] and _label(u, "ChosenDifficultyPresetNameText")
            and _label(u, "ChosenAmbiionNameText"), "Map changed or creator summary incomplete")
    return "summary"


def _summary(u, config):
    require(_review(u, config) == config["review"] and _ambition(u) == config["ambition"]
            and _difficulty(u) == config["difficulty"], "Creator settings changed")
    require({k: r.get("checkedPX") for k, r in _switches(u).items()} == config["modes"],
            "Mode selection changed")
    if config["review"] == "per-page":
        return _button(u, "StartButton")
    holder = one(u, name="ChosenCommunitiesHolderLayout")
    entries = _rows(u, "WBP_SandboxMenu_CommunityEntrySelector_C")
    require(len(_rows(u, "WBP_UtopiaCreator_SummaryPanel_ChosenTaleButton_C")) == len(config["stories"])
            and sum(r["parent"] == holder["id"] for r in entries) == 3,
            "Story or community summary changed")
    has_faction = config["faction"] is not None
    require(sum(r["name"] == "StartingFactionEntry" for r in entries) == int(has_faction)
            and bool(find(u, name="EmptySelectionNotificationStartingFactionText")) != has_faction,
            "Starting faction summary changed")
    return _button(u, "StartButton")


def _clear(u):
    return not _rows(u, LOADING) and not _rows(u, "WBP_FadeWidget_C")


def _load(p, start, config, load_timeout):
    press(p, start)
    p.loading()
    if getattr(p,'monitor',None):
        p.monitor.data["opening"] = dict(builder="Utopia", map=config["map"],
                                         modes=config["modes"], difficulty=config["difficulty"])
        p.monitor.persist()
    p.sleep(.85)
    def ready():
        u = p.ui()
        if not _rows(u, LOADING):
            return None
        if title := _label(u, "ScreenSubTitleText"):
            require(title == config["map"], f"Different map on loading screen: {title}")
        if ambition := _label(u, "MainQuestText"):
            require(ambition == config["ambition"], f"Different ambition on loading screen: {ambition}")
        if len(_rows(u, LOADING)) == 1:
            names = find(u, name="NameText", owner=_rows(u, LOADING)[0]["id"])
            if len(names) == 1 and names[0].get("text"):
                require(names[0]["text"] == config["difficulty"], "Different difficulty on loading screen")
        for row in find(u, name="KBM_PressText"):
            if row.get("text") and _owner(u, row)["name"] == "LoadingScreen_ContinueWidget":
                screen = one(u, id=row["window"], **{"class": LOADING})
                if any(enabled(u, b) for b in find(u, owner=screen["id"], name="ContinueBackgroundButton")):
                    return screen
    deadline = monotonic() + load_timeout
    while not (screen := ready()):
        require(monotonic() < deadline,
                f"Start already sent. No ready prompt within {load_timeout:g}s. Do not restart. "
                "Inspect ui with where={}. While loading, wait for KBM_PressText and an enabled "
                "ContinueBackgroundButton before continue_load. Review any introduction, then attach at the city HUD.")
        p.sleep(.65)
    _, u = acknowledge_load(p, screen, 15)
    p.note("load-closed", path=screen["path"])
    def opened(v):
        if not _clear(v):
            return False
        if _rows(v, "WBP_LensesMessageBig_C"):
            return _label(v, "ChoristerMessageContentText") and _clickable(v)
        return find(v, name="WeekNumberText") and (_clickable(v) or find(v, name="Speed1Button"))
    return u if opened(u) else _wait(p, opened, "opening screen", 50, .3)


def _choices(u):
    buttons = {b["id"]: b for b in _rows(u, CHOICE)
               if any(tag in b["path"] for tag in (".WBP_Modal_C_", ".WBP_LensesMessageBig_C_"))}
    return [(r["text"], buttons[r["owner"]]) for r in find(u, name="ButtonFixedText")
            if r.get("owner") in buttons and r.get("text")]


def _clickable(u):
    options = _choices(u)
    return bool(options) and all(enabled(u, row) for _, row in options)


def _city(p, u, config, guidance, generator):
    result = {"settings": config, "started": True, "acknowledged": []}
    names = config["storyNames"]
    if content := _label(u, "ChoristerMessageContentText"):
        require(all(c in content for c in config["communityNames"])
                and (not config["faction"] or config["faction"]["name"] in content),
                "Opening message differs from selected communities or faction")
        titles = [r["text"] for r in find(u, name="DesireNameText")
                  if r.get("text") and r["text"] != config["ambition"]]
        require(len(titles) == len(config["stories"]) and (not names or set(titles) == set(names)),
                f"Unexpected story list: {titles}")
        names = result["storyNames"] = titles
        choices = _choices(u)
        require(len(choices) == 1 and choices[0][1]["name"] == "SmallOpenTextButton_widget",
                "Unexpected introduction choices")
        result["acknowledged"].append(choices[0][0])
        press(p, choices[0][1])
        p.sleep(.6)
    def scene(v):
        if not _clear(v) or _rows(v, "WBP_LensesMessageBig_C") or not find(v, name="WeekNumberText"):
            return False
        if not _rows(v, "WBP_Modal_C"):
            return find(v, name="Speed1Button")
        tutorial = generator and _plain(_label(v, "HeaderText")) == generator
        return _clickable(v) and (not tutorial or len(_choices(v)) == 2)
    _wait(p, scene, "city controls or opening announcement after cutscene", 60, .3)
    p.arrived()
    u = _wait(p, scene, "city controls or opening announcement", 15, .25)
    if not _choices(u) and names:
        u = _wait(p, lambda v: scene(v) and _choices(v), "story announcement", 15, .25)
    if _choices(u) and config["stories"]:
        text = _label(u, "ModalText") or ""
        options = _choices(u)
        if len(options) == 1 and names and all(name in text for name in names):
            result["acknowledged"].append(options[0][0])
            old = options[0][1]["path"]
            press(p, options[0][1])
            p.sleep(.45)
            u = _wait(p, lambda v: scene(v) and not find(v, path=old), "story acknowledgement", 15, .25)
    if generator and not _choices(u):
        u = _wait(p, lambda v: scene(v) and _choices(v), "generator guidance", 15, .25)
    if guidance and generator and _plain(_label(u, "HeaderText")) == generator:
        options = _choices(u)
        matches = [r for text, r in options if text == guidance]
        require(len(matches) == 1 and len(options) == 2, "Unexpected generator guidance options")
        result["acknowledged"].append(guidance)
        press(p, matches[0])
        p.sleep(.45)
        u = _wait(p, lambda v: scene(v) and not find(v, path=matches[0]["path"]),
                  "guidance acknowledgement", 15, .25)
    if _choices(u) or _rows(u, "WBP_Modal_C"):
        result["pending"] = {"title": _label(u, "HeaderText"), "choices": [s for s, _ in _choices(u)]}
    result["time"] = p.read("time")
    result["city"] = _label(u, "CurrentCityName_Text")
    result["ready"] = bool("pending" not in result and result["city"] and find(u, name="Speed1Button"))
    return result


def opening(p, communities, map_name=None, ambition=None, difficulty="Extreme", stories="all",
            tesla=True, volcanic=True, survivor=False, serenity=False,
            faction=None, start=False, guidance=None, story_names=None, load_timeout=300):
    """Configure Utopia Builder. Browse via opening_next or use start=True with load_timeout in seconds."""
    require(isinstance(communities, list) and len(communities) == len(set(communities)) == 3,
            "Specify three distinct community button names in selection order")
    require(difficulty in ("Easy", "Normal", "Hard", "Extreme"), "Unknown difficulty preset")
    require(stories == "all" or isinstance(stories, list) and all(type(i) is int for i in stories),
            "Specify all or a list of story slots")
    if story_names is not None:
        require(isinstance(story_names, list) and all(isinstance(s, str) and s for s in story_names)
                and len(set(story_names)) == len(story_names) == (5 if stories == "all" else len(stories)),
                "Provide one distinct name per requested story")
    require(not start or (ambition and map_name), "Immediate start needs exact localized map and ambition titles")
    require(p.mode == "menu", "Open Utopia Builder from the main menu")
    require(faction is None or (faction.get("row") in range(1, 5)
            and faction.get("side") in ("Left", "Right") and faction.get("name")),
            "Specify faction row (1-4), side (Left/Right) and localized name")
    modes = dict(zip(MODES, (tesla, volcanic, survivor, serenity)))
    require(all(type(v) is bool for v in [*modes.values(), start]), "Flags must be booleans")
    u = p.ui()
    one(u, name="MainMenuLobbyPanel")
    p.opening_draft = p.opening_preview = None
    require(p.read("vmouse")["state"] == "on", "Virtual pointer unavailable")
    p.read("shake")
    try:
        _page(p, u, "TalesSection", "UtopiaBuilderButton")
        u = _wait(p, lambda v: len(_rows(v, TALE)) == 5, "five visible story slots", 8)
    finally:
        p.read("shake", off=True)
    u, slots = _tales(p, u, stories)
    p.opening_panel = one(u, name="UtopiaCreatorMainPanel")["path"]
    config = dict(communities=communities, faction=faction, stories=slots,
                  storyNames=story_names, modes=modes)
    p.opening_draft = (config, difficulty, guidance)
    u = _page(p, u, "CommunitiesSection")
    result = _advance(p, u, map_name, ambition, False)
    return start_city(p, load_timeout) if start else result


def opening_next(p, map_name=None, ambition=None, next_ambition=False):
    """Resume a cleared creator page, choose a visible map or browse ambitions, then review the exact title."""
    require(p.mode == "menu" and getattr(p, "opening_draft", None), "No unfinished opening in this service")
    require(type(next_ambition) is bool and not (next_ambition and ambition), "Browse or choose one ambition")
    return _advance(p, p.ui(), map_name, ambition, next_ambition)


def _advance(p, u, map_name, ambition, browse):
    def check_page(view):
        require(not view.get("blockers"), "Creator covered. Inspect ui, resolve the prompt, then use opening_next.")
        require(one(view, name="UtopiaCreatorMainPanel")["path"] == p.opening_panel, "Creator changed")
    config, difficulty, guidance = p.opening_draft
    check_page(u)
    if "communityNames" not in config:
        one(u, name="CommunitiesSection")
        u, config["communityNames"] = _communities(p, u, config["communities"], config["faction"])
        u = _page(p, u, "MapSelectionSection")
        check_page(u)
    if "map" not in config:
        one(u, name="MapSelectionSection")
        if not map_name:
            cards = [dict(title=t, path=r["path"], distance=d, available=r.get("available"),
                          locked=r.get("locked"), paywalled=r.get("paywalled")) for t,r,d in _cards(u)]
            return dict(started=False, next="opening_next", maps=cards, selected=_map_header(u))
        u = _map(p, u, map_name)
        u = _page(p, u, "ChallengeSection")
        config["map"] = map_name
        check_page(u)
    require(not map_name or config["map"] == map_name, "Map already selected")
    config["review"] = _review(u, config)
    u, preset = _challenge(p, u, difficulty, config["modes"], ambition, browse)
    if not ambition:
        return dict(started=False, next="opening_next", review=config["review"], map=config["map"], difficulty=preset,
                    modes=config["modes"], ambition=require(_ambition(u), "Check ambition and summary"))
    config.update(difficulty=preset, ambition=ambition)
    _summary(u, config)
    p.note("opening-verified", settings=config)
    generator = None
    if config["modes"][MODES[0]]:
        switch = one(u, name=MODES[0])
        generator = _plain(one(u, name="ModeHeaderText", owner=switch["id"])["text"])
    p.opening_preview = (config, guidance, generator, _signature(u))
    p.opening_draft = None
    return {"settings": config, "started": False, "next": "start_city"}


def _signature(u):
    # Current panel identity and summary paths. Reopening the menu invalidates this ticket.
    return sorted((r["path"], r.get("guard")) for r in find(u)
                  if r.get("path") and (r.get("name")=="StartButton" or "SummaryPanel" in r["path"]))


def start_city(p, load_timeout=300):
    """Start once. Wait up to load_timeout seconds for the ready prompt. Inspect ui on timeout before continue_load."""
    require(type(load_timeout) in (int, float) and 0 < load_timeout < float("inf"),
            "Specify a positive loading timeout in seconds")
    preview = require(getattr(p, "opening_preview", None), "Run opening with start=false first")
    config, guidance, generator, signature = preview
    u = p.ui()
    button = _summary(u, config)
    require(_signature(u)==signature, "Creator summary changed since review")
    p.opening_preview = None
    return _city(p, _load(p, button, config, load_timeout), config, guidance, generator)


def load_copy(p, path, guard, timeout=90):
    """Press the inspected Continue or Load button once for the sole copy staged by install --load."""
    require(p.mode == "menu" and path and guard and timeout > 0, "Inspect the menu with ui(labels=true) first")
    deploy = load(p.home / "deployment.json")
    digest = require(deploy.get("loadSHA256"), "This run has no designated save copy")
    folder = Path(deploy["saves"])
    require((folder / ".frostcity-run").read_text(encoding="ascii").strip() == deploy["session"],
            "Save folder is not the isolated run")
    files = list(folder.glob("*.sav"))
    require(len(files) == 1 and files[0].name == "FrostPunk2SaveGame.sav",
            "Expected exactly one staged copy. Review available saves before loading.")
    with files[0].open("rb") as f:
        require(file_digest(f, "sha256").hexdigest() == digest.lower(), "Staged save has changed")
    u = p.ui()
    button = one(u, path=path, guard=guard, px=True)
    require(enabled(u, button) and not button.get("requiresHold"), "Load control unavailable")
    # The 1.7.1 (700526) lobby spells its Continue button "ContiuneButton".
    require(button["name"] == "ContiuneButton" or re.search("continue|load", button["name"], re.I),
            "Identify the Continue or Load control")
    receipt = press(p, button)
    p.loading()

    def screen():
        v = p.ui()
        if _rows(v, LOADING):
            return "Inspect the loading screen. Use continue_load only when ready."
        if _clear(v) and find(v, name="WeekNumberText"):
            return "Check the HUD and use attach."
        if _rows(v, "WBP_Modal_C") or _rows(v, "WBP_ConfirmationDialog_C"):
            p.mode = "menu"
            return "Inspect the dialog. Do not repeat the load."

    return dict(receipt=receipt, copySHA256=digest, next=p.wait(screen, timeout=timeout, interval=.35,
                label="loading screen or city HUD. Inspect ui before new input"))


def speed(p, level):
    """Change the rate of a running simulation. Never unpause it."""
    require(type(level) is int and level in (1, 2, 3), "Speed must be 1, 2 or 3")
    from orders import clock_button, clock_state
    before, b = clock_button(p, "speed", level)
    if not b.get("checkedPX"):
        p.pausing = "speed"  # requirePlay at game-thread dispatch
        try:
            press(p, b)
        finally:
            p.pausing = None
    def running():
        v = p.ui()
        clock = p.ui_clock or p.read("time")
        require(not clock["paused"], clock_state(clock))
        if (clock["speedIndex"] == level - 1 and clock["gameTimeTicks"] > before["gameTimeTicks"]
                and len(find(v, name=b["name"], checkedPX=True)) == 1):
            return clock
    return p.wait(running, timeout=4, label=f"running at speed {level}")


OPS = {"opening": opening, "opening_next": opening_next, "start_city": start_city,
       "load_copy": load_copy, "speed": speed}
