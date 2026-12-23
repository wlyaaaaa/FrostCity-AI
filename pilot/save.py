"""Create one new slot from a manually paused city and verify an external .sav copy."""
import argparse
import os
from pathlib import Path
import shutil
import sys
import time

from checkpoint import read_copy
from cli import submit
from core import dump, load, require
from run_setup import digest, save_state

MODAL = "WBP_KBM_SaveGameInputModal_C"
MENU = {"name": "WBP_PauseMenuPanel"}


def isolated(meta):
    require(save_state(meta) == "isolated", "Check deploy.py status and save isolation")
    folder = Path(meta["saves"])
    require((folder / ".frostcity-run").read_text(encoding="ascii") == meta["session"],
            "Save directory belongs to another run")
    return folder


def collect(meta, before, dest, out):
    end, previous = time.monotonic() + 30, None
    while True:
        added = set(isolated(meta).glob("*.sav")) - before
        out["newFiles"] = sorted(p.name for p in added)
        require(len(added) <= 1, "Several saves appeared. Check each new slot separately")
        if added:
            source, = added
            require(source.is_file() and source.resolve() == source, "Inspect the new save path")
            info = source.stat()
            stamp = source, info.st_size, info.st_mtime_ns
            if info.st_size and stamp == previous:
                break
            previous = stamp
        require(time.monotonic() < end, "No stable new slot. Inspect the dialog and save folder")
        time.sleep(.6)
    with source.open("rb") as src, dest.open("xb") as dst:
        shutil.copyfileobj(src, dst)
    out["copy"] = str(dest)
    require(digest(dest) == digest(source), "Copy differs from the new slot. Check for ongoing writes")
    report = read_copy(dest)
    saved = out["saved"] = {k: report.get(k) for k in
                            ("key", "type", "week", "ticks", "version", "playthrough", "issues")}
    saved["cities"] = [{k: row.get(k) for k in ("cityKey", "CityType", "population")}
                       for row in report["cities"]]
    require((saved["type"] or "").casefold() in ("manual", "manualsave"),
            "Check the save type before accepting the copy")
    require((saved["week"], saved["ticks"]) == (out["week"], out["ticks"]), "Check the saved clock")
    actual = [(r["CityType"], r["population"]) for r in saved["cities"]]
    require(all(t and n is not None for t, n in actual) and sorted(actual) == out["cities"],
            "Check city types, population and checkpoint issues")
    out["verified"] = True


def confirmation(alerts):
    blocking = [a for a in alerts if a["blocking"]]
    require(len(blocking) == 1 and blocking[0]["widget"] == MODAL and blocking[0].get("front"),
            "Inspect alerts. Expected only the new-save dialog")
    dialog = blocking[0]
    title = dialog["summary"].strip().casefold()
    labels = [c["label"].strip().casefold() for c in dialog["choices"]]
    for heading, save, cancel in (("新存档", "保存游戏", "取消"), ("new save", "save game", "cancel"),
                                  ("new save", "save", "cancel")):
        if title == heading and sorted(labels) == sorted([save, cancel]):
            button = dialog["choices"][labels.index(save)]
            require(button["enabled"] and not button.get("hold"), "Inspect save name and availability")
            return dict(op="choose", id=dialog["id"], choice=button["id"])
    raise ValueError(f"Inspect the title, name and choices in alerts: {title!r} {labels!r}")


def run(home, dest, out):
    meta = load(home / "deployment.json")
    require(meta and Path(meta["home"]) == home, "Check PILOT_HOME and deployment.json")
    folder = isolated(meta)
    excluded = (home, folder.parent, Path(meta["win64"]).parents[2], Path(meta["vault"]).parent,
                Path(__file__).resolve().parents[1])
    require(dest.suffix.lower() == ".sav" and dest.parent.is_dir() and not os.path.lexists(dest)
            and not any(dest.is_relative_to(p) for p in excluded),
            "Use a new .sav path in an existing folder outside the game, saves, source, vault and run")

    def send(*steps):
        # The service publishes each result just before retiring its current marker.
        current = home / "current.json"
        if out.get("job") and load(current, {}).get("job") == out["job"]:
            time.sleep(.05)
        require(not any((home / name).exists() for name in ("stop", "close", "plan.json", "current.json"))
                and not load(home / "inflight.json", {}).get("write")
                and load(home / "break.json", {}).get("kind", "manual") == "manual"
                and load(home / "service.json", {}).get("mode") == "city",
                "Check status, handoff, city mode and pending orders")
        result = submit(home, list(steps), 40)
        out["job"] = result["job"]
        require(result.get("ok") and result.get("mode") == "city",
                result.get("error") or "Check the job result and service mode")
        return [step["result"] for step in result["done"]]

    def act(stage, step):
        out["stage"] = stage
        checks = [dict(read="time", path=k, value=v) for k, v in
                  (("paused", True), ("gameTimeTicks", out["ticks"]))]
        return send({"op": "pause", "_if": checks}, step)[1]

    def screen():
        ui, = send(dict(op="ui", where={}))
        require(ui["roots"], "No visible screen. Inspect ui")
        return [r for r in ui["rows"] if not r.get("coveredPage")]

    def click(rows, name, **proof):
        out["stage"] = name
        found = [r for r in rows if r["name"] == name and r["candidate"] and r.get("guard")]
        require(len(found) == 1, f"Inspect ui for one enabled {name}")
        where = {k: found[0][k] for k in ("name", "path", "guard")}
        act(name, dict(op="click", where=where, **proof))

    hud = dict(op="ui", where={"name": "WeekNumberText"})
    clock, cities, build, alerts, ui = send(
        dict(op="read", name="time"), dict(op="read", name="cities"),
        dict(op="read", name="player_build_state"), dict(op="alerts"), hud)
    out.update(week=clock["week"], ticks=clock["gameTimeTicks"])
    require(clock["paused"] and clock["pauseReasons"] == ["UserPaused"], "Check for manual pause only")
    require(cities.get("view") == "city" and cities["cities"] and not build.get("kind")
            and not ui["blockers"] and ui["rows"]
            and not any(a["blocking"] for a in alerts),
            "Inspect the city HUD, alerts and any unfinished preview")
    out["cities"] = sorted((c["cityType"], c["population"]) for c in cities["cities"])
    act("open menu", dict(op="navigate", action="IA_PausePanel", key="Escape", expect=MENU))
    click(screen(), "SaveGameButton", expect={"name": "NewSaveButton"})
    click(screen(), "NewSaveButton", expect={"class": MODAL})
    out["stage"] = "check new save"
    # Wait briefly if the new-save modal renders its frame before populating choices.
    deadline = time.monotonic() + 3.0
    while True:
        alerts, = send(dict(op="alerts"))
        blocking = [a for a in alerts if a["blocking"]]
        if (len(blocking) == 1 and blocking[0]["widget"] == MODAL
                and (blocking[0].get("choicesPending") or len(blocking[0].get("choices") or []) < 2)
                and time.monotonic() < deadline):
            time.sleep(.15)
            continue
        break
    step = confirmation(alerts)
    before = set(isolated(meta).glob("*.sav"))
    try:
        act("confirm new save", step)
    except Exception:
        out["newFiles"] = sorted(p.name for p in set(isolated(meta).glob("*.sav")) - before)
        raise
    out["stage"] = "verify copy"
    collect(meta, before, dest, out)

    out["stage"] = "inspect save screen"
    rows = screen()
    if any(r["name"] == "NewSaveButton" for r in rows):
        click(rows, "BackButton", gone={"name": "NewSaveButton"})
        rows = screen()
    if any(r["name"] == MENU["name"] for r in rows):
        require(any(r["name"] == "SaveGameButton" for r in rows), "Inspect the pause menu")
        act("leave pause menu", dict(op="navigate", action="IA_ExitPanel", key="Escape",
                                     expect=MENU, disappear=True))
    out["stage"] = "check paused city"
    clock, ui = send(dict(op="read", name="time"), hud)
    require(clock["paused"] and clock["pauseReasons"] == ["UserPaused"]
            and clock["gameTimeTicks"] == out["ticks"] and not ui["blockers"]
            and ui["rows"], "Check time and ui")
    out.update(ok=True, stage="paused city")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("copy", type=Path, help="New .sav path outside game and run directories")
    parser.add_argument("--home", type=Path, default=os.environ.get("PILOT_HOME"))
    args = parser.parse_args()
    if not args.home:
        parser.error("Supply --home or set PILOT_HOME")
    result = dict(ok=False, verified=False, stage="preflight")
    try:
        run(args.home.resolve(), args.copy.resolve(), result)
    except Exception as exc:
        result.update(error=str(exc), next="Inspect status, job result, ui and new files. Do not resend.")
    print(dump(result))
    sys.exit(0 if result["ok"] else 1)
