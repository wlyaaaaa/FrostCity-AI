"""Local discovery, preflight and save isolation for deploy.py (Windows)."""
import csv
from hashlib import file_digest
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def games_running():
    if os.name != "nt":
        raise ValueError("Live setup requires Windows")
    output = subprocess.check_output(
        ["tasklist.exe", "/NH", "/FO", "CSV", "/FI", "IMAGENAME eq Frostpunk2*"])
    return [row[0] for row in csv.reader(output.decode("ascii", "replace").splitlines())
            if row and row[0].lower().startswith("frostpunk2")]


def require_closed():
    if games_running():
        raise ValueError("Exit Frostpunk 2 first")


def steam_candidates():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            root = Path(winreg.QueryValueEx(key, "SteamPath")[0])
    except OSError:
        return
    libraries = {root}
    config = root / "steamapps/libraryfolders.vdf"
    if config.is_file():
        libraries.update(Path(p.replace("\\\\", "\\")) for p in
                         re.findall(r'"path"\s+"([^"]+)"', config.read_text("utf8")))
    for library in sorted(libraries):
        apps = library / "steamapps"
        manifest = apps / "appmanifest_1601580.acf"
        if manifest.is_file():
            match = re.search(r'"installdir"\s+"([^"]+)"', manifest.read_text("utf8"))
            if match:
                yield apps / "common" / match[1] / "Frostpunk2/Binaries/Win64"


def windows_candidates():
    """Find installations registered with Windows, including standalone installers."""
    import winreg
    uninstall = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            try:
                apps = winreg.OpenKey(hive, uninstall, 0, winreg.KEY_READ | view)
            except OSError:
                continue
            with apps:
                for index in range(winreg.QueryInfoKey(apps)[0]):
                    try:
                        with winreg.OpenKey(apps, winreg.EnumKey(apps, index)) as key:
                            title = winreg.QueryValueEx(key, "DisplayName")[0]
                            if not re.match(r"(?i)^Frostpunk\s*2\b", str(title)):
                                continue
                            folder = winreg.QueryValueEx(key, "InstallLocation")[0]
                            if folder:
                                yield Path(folder) / "Frostpunk2/Binaries/Win64"
                    except OSError:
                        continue


def candidates(path):
    if path.is_dir():
        return sorted(p.name for p in path.glob("Frostpunk2*.exe") if p.is_file())
    return []


def existing_mods(win64):
    paths = [win64 / name for name in ("ue4ss", "UE4SS.dll", "dwmapi.dll", "xinput1_3.dll",
                                       "winmm.dll", "dinput8.dll", "version.dll", "dxgi.dll")]
    paths.extend(win64.parent.parent / "Content/Paks" / n for n in ("~mods", "LogicMods"))
    return [str(p) for p in paths if os.path.lexists(p)]


def default_vault():
    return Path(os.environ["LOCALAPPDATA"]) / "FrostCity"


def save_layout(path):
    if path.name.lower() == "savegames":
        return {"saved": "platform", "campaign": "campaign"}.get(path.parent.name.lower())


def discover(args):
    games = [args.win64] if args.win64 else sorted(set(steam_candidates()) | set(windows_candidates()))
    root = Path(os.environ["LOCALAPPDATA"]) / "11bitstudios/Frostpunk2"
    if args.saves:
        if not save_layout(args.saves):
            raise ValueError("Expected Saved/SaveGames or Campaign/SaveGames")
        folders = [args.saves]
    else:
        # Never descend into save slots. A separate campaign can be an archive.
        folders = sorted(p / "SaveGames" for pattern in ("*/Saved", "*/*/Campaign")
                         for p in root.glob(pattern) if p.is_dir())
    paths = [dict(saves=p, exists=p.is_dir(), layout=save_layout(p)) for p in folders]
    vault = args.vault or default_vault()
    return dict(python=sys.version.split()[0], gcc=shutil.which("gcc"), running=games_running(),
                games=[dict(win64=p, executables=candidates(p), mods=existing_mods(p)) for p in games],
                profiles=[p for p in paths if p["layout"] == "platform"],
                campaigns=[p for p in paths if p["layout"] == "campaign"],
                receipts=sorted(vault.glob("*/deployment.json")))


def directory_id(path):
    # NTFS file IDs survive a same-volume rename. A replaced directory is not ours to move.
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if (not stat.S_ISDIR(info.st_mode) or not info.st_ino or
            info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError(f"Use a regular local NTFS directory: {path}")
    return str(info.st_ino)


def check(args, repo, build):
    require_closed()
    game, home = args.win64.resolve(), args.home.resolve()
    saves = args.saves.parent.resolve() / args.saves.name
    root = (args.vault or default_vault()).resolve()
    source = args.load.resolve(strict=True) if args.load else None
    if (game.name.lower() != "win64" or game.parent.name.lower() != "binaries"
            or not candidates(game)):
        raise ValueError("Expected Frostpunk2*.exe in the game's Binaries/Win64")
    if mods := existing_mods(game):
        raise FileExistsError(f"Existing mod or possible proxy. Use a clean installation: {mods}")
    if not save_layout(saves) or not saves.parent.is_dir():
        raise ValueError("Specify the game's active SaveGames under an existing Saved or Campaign folder")
    original = directory_id(saves)
    if (saves / ".frostcity-run").exists():
        raise ValueError("Save folder already isolated. Recover the prior run first")
    if source and (not source.is_file() or source.suffix.lower() != ".sav" or not source.stat().st_size):
        raise ValueError("Expected one nonempty, trusted .sav file for --load")
    if home.drive != game.drive or not home.as_posix().isascii():
        raise ValueError("Use an ASCII --home path on the game drive")
    if root.drive != saves.drive:
        raise ValueError("Choose --vault on the save drive")
    for path in (home, root):
        if any(path.is_relative_to(p) or p.is_relative_to(path)
               for p in (repo, game.parent.parent, saves.parent, root if path == home else home)):
            raise ValueError("Keep --home and --vault separate from each other, saves, source and game")
    if home.exists() and any(home.iterdir()):
        raise FileExistsError("Use an empty run directory")
    if root.exists() and not root.is_dir():
        raise NotADirectoryError(root)
    if digest(args.ue4ss) != build:
        raise ValueError("Expected official UE4SS_v3.0.1-1164-g5e627997.zip")
    compiler = shutil.which("gcc")
    if not compiler or subprocess.check_output([compiler, "-dumpmachine"]).strip() != b"x86_64-w64-mingw32":
        raise ValueError("Put 64-bit MinGW-w64 GCC on PATH")
    return dict(home=home, win64=game, saves=saves, vault=root, load=source,
                originalId=original, compiler=compiler)


def stage(plan, session):
    vault = plan["vault"] / session
    active = vault / "results"
    active.mkdir(parents=True)
    (active / ".frostcity-run").write_text(session, encoding="ascii")
    source = plan["load"]
    stamp = None
    if source:
        slot = active / "FrostPunk2SaveGame.sav"
        stamp = digest(source)
        shutil.copyfile(source, slot)
        if digest(slot) != stamp:
            raise OSError("Save copy failed verification")
    return dict(vault=vault, activeId=directory_id(active), loadSHA256=stamp)


def save_state(meta):
    if "saves" not in meta:
        return "unmanaged"
    live, vault = Path(meta["saves"]), Path(meta["vault"])
    current = directory_id(live)
    parked = directory_id(vault / "original")
    results = directory_id(vault / "results")
    before, after = meta["originalId"], meta["activeId"]
    if current == before and parked is None and results == after:
        return "original"
    if parked == before:
        if current == after and results is None:
            return "isolated"
        if current is None and results == after:
            return "between-renames"
    return "conflict"


def isolate(meta):
    saves, vault = Path(meta["saves"]), Path(meta["vault"])
    if save_state(meta) != "original":
        raise ValueError("Save paths changed during setup")
    if meta["originalId"]:
        saves.rename(vault / "original")
    (vault / "results").rename(saves)


def restore(meta):
    state = save_state(meta)
    if state in ("original", "unmanaged"):
        return
    if state == "conflict":
        raise ValueError("Save directory changed. Preserve all folders, inspect the receipt")
    saves, vault = Path(meta["saves"]), Path(meta["vault"])
    if state == "isolated":
        saves.rename(vault / "results")
    if meta["originalId"]:
        (vault / "original").rename(saves)
    if save_state(meta) != "original":
        raise ValueError("Check the save paths before restarting sync")
