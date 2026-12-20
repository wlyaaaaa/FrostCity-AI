"""Discover, check, install or recover a temporary Windows Pilot session."""
from argparse import ArgumentParser
import json
import os
from pathlib import Path
from secrets import token_hex
import shutil
import stat
import subprocess
import sys
from zipfile import ZipFile

from run_setup import check, digest, discover, isolate, require_closed, restore, save_state, stage

HERE = Path(__file__).resolve().parent
BUILD = '3c72142a383e25e9f9553ac9e4d5677aa572e98cb369cac57200efb2e381e603'
MOD = 'FrostCityPilot'
LOADER = 'dwmapi.dll'


def prepare(home, archive, session, compiler):
    tree = home / 'runtime'
    tree.mkdir()
    with ZipFile(archive) as z:
        for name in z.namelist():
            if name in {LOADER, 'ue4ss/UE4SS.dll', 'ue4ss/UE4SS-settings.ini', 'ue4ss/LICENSE'} or \
                    name.startswith(('ue4ss/Mods/shared/', 'ue4ss/UE4SS_SDK_Backends/')):
                z.extract(name, tree)
    mods = tree / 'ue4ss/Mods'
    target = mods / MOD / 'Scripts'
    target.mkdir(parents=True)
    names = []
    for path in sorted((HERE / 'Scripts').glob('*.lua')):
        shutil.copyfile(path, target / path.name)
        if path.stem not in {'main', 'wire'}:
            names.append(path.stem)
    subprocess.run([compiler, '-O2', '-Wall', '-s', '-shared', '-static', '-o',
                    target / 'vmouse.dll', HERE / 'vmouse.c', '-luser32'], check=True)
    names.insert(0, names.pop(names.index('world')))
    modules = ','.join(json.dumps(n) for n in names)
    directory = json.dumps(home.as_posix(), ensure_ascii=False)
    (target / 'runtime.lua').write_text(
        f'return {{directory={directory},session="{session}",modules={{{modules}}}}}\n',
        encoding='utf8')
    (mods / MOD / 'enabled.txt').touch()
    # A separate watcher can restart Pilot without any key press.
    rescue = mods / 'FrostCityRescue' / 'Scripts'
    rescue.mkdir(parents=True)
    (rescue / 'main.lua').write_text(f'''LoopAsync(300,function()
    local f=io.open({directory}.."/reload","rb")
    if f then
        f:close()
        if os.remove({directory}.."/reload") then RestartMod("{MOD}") end
    end
    return false
end)
''', encoding='utf8')
    (rescue.parent / 'enabled.txt').touch()
    (mods / 'mods.txt').write_text(MOD + ' : 1\nFrostCityRescue : 1\n', encoding='ascii')
    (mods / 'mods.json').write_text(json.dumps([dict(mod_name=m, mod_enabled=True) for m in (MOD, 'FrostCityRescue')]), encoding='ascii')
    return tree


def runtime_state(home, meta):
    game = Path(meta["win64"])
    staging = home / "runtime"
    states = []
    for name in ("ue4ss", LOADER):
        local, external = staging / name, game / name
        if os.path.lexists(local) == os.path.lexists(external):
            return "conflict"
        item = local if local.exists() else external
        if item.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            return "conflict"
        if name == LOADER:
            if digest(item) != meta["dll"]:
                return "conflict"
        else:
            marker = item / "Mods" / MOD / "Scripts/runtime.lua"
            if not marker.is_file() or f'session="{meta["session"]}"' not in marker.read_text("utf8"):
                return "conflict"
        states.append(item == external)
    if all(states):
        return "installed"
    if not any(states):
        return "returned"
    # Install moves the runtime first and removal returns the loader first.
    return "partial" if states[0] else "conflict"


def status(home, meta):
    runtime = runtime_state(home, meta)
    state = save_state(meta)
    report = dict(home=home, win64=meta["win64"], runtime=runtime, saveState=state)
    if state != "unmanaged":
        vault = Path(meta["vault"])
        report.update(saves=meta["saves"], original=vault / "original", results=vault / "results",
                      loadSHA256=meta["loadSHA256"])
    return report


def remove(home, meta):
    from cli import exclusive
    require_closed()
    game, tree = Path(meta["win64"]), home / "runtime"
    # A blocked/modified loader must not strand the player's saves, or vice versa.
    errors = []
    with exclusive(home):
        try:
            state = runtime_state(home, meta)
            if state == "conflict":
                raise ValueError("Runtime missing, changed or duplicated. Inspect both locations")
            for name in (LOADER, "ue4ss"):
                if (game / name).exists():
                    (game / name).rename(tree / name)
        except (OSError, ValueError) as exc:
            errors.append(str(exc))
        try:
            restore(meta)
        except (OSError, ValueError) as exc:
            errors.append(str(exc))
    if errors:
        raise ValueError("Keep the game closed and sync off. " + " / ".join(errors))
    return status(home, meta)


def install(plan, archive):
    home, game = plan["home"], plan["win64"]
    home.mkdir(parents=True, exist_ok=True)
    session = token_hex(10)
    tree = prepare(home, archive, session, plan["compiler"])
    meta = dict(plan, session=session, dll=digest(tree / LOADER))
    meta.update(stage(plan, session))
    # Both receipts precede any move. Win32 rename never replaces a destination.
    for folder in (home, meta["vault"]):
        path = folder / "deployment.json"
        with path.open("x", encoding="utf8") as receipt:
            json.dump(meta, receipt, default=str)
            receipt.flush()
            os.fsync(receipt.fileno())
    require_closed()
    try:
        (tree / "ue4ss").rename(game / "ue4ss")
        isolate(meta)
        (tree / LOADER).rename(game / LOADER)
        result = status(home, meta)
        if result["runtime"] != "installed" or result["saveState"] != "isolated":
            raise ValueError("Check installation paths")
        return result
    except (OSError, ValueError) as exc:
        try:
            remove(home, meta)
        except (OSError, ValueError) as recovery:
            raise ValueError(f"{exc}. Recovery incomplete: {recovery}. Run status, then remove") from exc
        raise ValueError(f"{exc}. Rolled back, use a new --home") from exc


def main():
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("discover", "check", "install", "status", "remove"):
        sub = commands.add_parser(name)
        setup = name in ("check", "install")
        sub.add_argument("--win64", type=Path, required=setup)
        if name != "discover":
            sub.add_argument("--home", type=Path, required=True)
        if setup or name == "discover":
            sub.add_argument("--saves", type=Path, required=setup,
                             help="confirmed active Saved/SaveGames or Campaign/SaveGames")
            sub.add_argument("--vault", type=Path, help="private storage root on the saves volume")
        if setup:
            sub.add_argument("--ue4ss", type=Path, required=True)
            sub.add_argument("--load", type=Path, help="copy this .sav into the isolated profile")
        if name == "install":
            sub.add_argument("--sync-off", action="store_true", required=True,
                             help="confirm the player has already stopped synchronization")
    args = parser.parse_args()
    if args.command == "discover":
        return discover(args)
    if args.command in ("check", "install"):
        plan = check(args, HERE.parent, BUILD)
        return plan if args.command == "check" else install(plan, args.ue4ss)
    home = args.home.resolve()
    meta = json.loads((home / "deployment.json").read_text("utf8"))
    if Path(meta.get("home", home)) != home or (args.win64 and Path(meta["win64"]) != args.win64.resolve()):
        raise ValueError("Deployment receipt is for a different location")
    return status(home, meta) if args.command == "status" else remove(home, meta)


if __name__ == "__main__":
    try:
        print(json.dumps(dict(ok=True, **main()), default=str))
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        print(json.dumps(dict(ok=False, error=str(error))))
        sys.exit(1)
