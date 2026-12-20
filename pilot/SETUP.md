# Prepare one run and restore the PC

[简体中文](SETUP.zh-CN.md) · [English](SETUP.md)

Run PowerShell commands from the repository root. [Offline save review](REVIEW.md) and `py -3 -B .\pilot\cli.py ops` need only Python 3.11+ and no deployment. Use a licensed Windows PC installation of Frostpunk 2 in Utopia Builder mode. Pilot began on 1.7.0. The latest live checks used `1.7.1 - 700526`. Use only in a single-player environment where you have permission to use these mods and automated controls. The installer leaves game launch and sync settings to the player.

## 1. Find the active folders

```powershell
$found = py -3 -B .\pilot\deploy.py discover | ConvertFrom-Json
$found | ConvertTo-Json -Depth 4
```

The local AI should fill in paths, fetch the dependency and run the checks. Only involve the player for permissions, sync controls or unresolved account choices. This read-only scan lists installation candidates from Windows and local Steam records, save folders under `%LOCALAPPDATA%\11bitstudios\Frostpunk2`, running game names, GCC and prior receipts in the default vault. Explicit `--win64`, `--saves` and `--vault` replace their respective searches. The output contains private local paths. Keep it local.

Verify the game build, platform, current account and **the folder the game actually writes to**. These are structural clues only. The installer cannot redirect the game's profile. Use the actual `Frostpunk2\Binaries\Win64` folder for unlisted installs.

- `profiles` lists platform folders ending in `Saved\SaveGames`. For example, [Steam’s cloud configuration](https://steamdb.info/app/1601580/ufs/) lists `Steam\Saved\SaveGames`. It cannot confirm the current write location.
- `campaigns` separately lists `platform\subfolder\Campaign\SaveGames`. This may just be a backup or challenge archive. Never assume it is active even if it is the only result. Use `--load` for the source file and `--saves` for the actual write location.
- Have the local AI match the active platform and account, save settings and the destination of a known save. New profiles may lack `SaveGames`, but the parent `Saved` or `Campaign` must already exist. Managed cloud containers are unsupported.
- If several locations remain plausible, close the game, pause sync and back up the authorized candidates separately outside sync. Opening an original city just to find its folder can trigger autosaves. Only if necessary, after backups, identify writes with a separate new city and a fresh slot. Stop if the target remains unclear.

**Before the first background launch**, open Windows Properties → Compatibility for `Frostpunk2.exe` in the game installation root. On a Steam installation, enabling “Run this program as an administrator” caused a regular background launch to request elevation. If checked, record the original setting. With the player's permission, clear only this option and launch with normal privileges. Leave system security settings unchanged.

## 2. Prepare files

Use the Windows Python launcher (`py -3 --version`) or substitute a specific Python 3.11+ interpreter. Live use also needs the following tools.

- 64-bit MinGW-w64 GCC on PATH. One option is [MSYS2](https://www.msys2.org/). In UCRT64 run `pacman -S mingw-w64-ucrt-x86_64-gcc` and prepend its `ucrt64\bin` folder to the current PowerShell process's PATH. `gcc -dumpmachine` should print `x86_64-w64-mingw32`. Installation builds [the virtual pointer](vmouse.c) from source.
- The official [UE4SS_v3.0.1-1164-g5e627997.zip](https://github.com/UE4SS-RE/RE-UE4SS/releases/download/experimental/UE4SS_v3.0.1-1164-g5e627997.zip). Keep the ZIP intact, outside the repository. Required SHA-256 is `3c72142a383e25e9f9553ac9e4d5677aa572e98cb369cac57200efb2e381e603`. If that rolling release disappears, use a trusted copy with this exact hash or stop. Never substitute a newer build or bypass the check.

The first two lines assume a single verified installation and a confirmed Steam `Saved` folder. For other layouts the AI should substitute the verified paths. For a profile outside the default scan, pass `--saves` to `discover` to avoid scanning unrelated profiles. Use an existing trusted archive if available. Keep a **new, empty, writable ASCII** run directory on the game volume. Choose a short private location if the example drive root isn't writable. Keep the run directory and vault separate from each other, the repository, the installation and the game profiles. Use local NTFS storage outside synchronization and automatic cleanup. Preserve the value of `PILOT_HOME` across terminals and conversations until recovery finishes.

```powershell
$win64 = $found.games[0].win64
$saves = Join-Path $env:LOCALAPPDATA '11bitstudios\Frostpunk2\Steam\Saved\SaveGames'
$zip = 'UE4SS_v3.0.1-1164-g5e627997.zip'
$archive = Join-Path ([IO.Path]::GetTempPath()) $zip
if (-not (Test-Path -LiteralPath $archive)) {
    Invoke-WebRequest "https://github.com/UE4SS-RE/RE-UE4SS/releases/download/experimental/$zip" -OutFile $archive
}
$env:PILOT_HOME = Join-Path (Split-Path -Qualifier $win64) ('\FrostCityRuns\' + [guid]::NewGuid().ToString('N'))
$runArgs = @('--home', $env:PILOT_HOME, '--win64', $win64, '--saves', $saves, '--ue4ss', $archive)
```

The vault defaults to `%LOCALAPPDATA%\FrostCity`. If needed, set a private root on the **save** volume, which can differ from the game volume.

```powershell
$runArgs += @('--vault', 'path\to\private\FrostCityVault')
```

**New city** — leave `--load` out. The isolated directory starts without any save slots.

**Take over** — add the following before checking. Use one trusted, uncompressed save. Check the city, week, version and required content against the intended run. A readable header alone cannot establish compatibility. For challenge saves, avoid reading the original outcome.

```powershell
$copy = (Resolve-Path -LiteralPath 'path\to\trusted-copy.sav').Path
py -3 -B .\pilot\checkpoint.py $copy
$runArgs += @('--load', $copy)
```

## 3. Check, then install once

Close the game, finish any pending sync and keep an independent backup of important saves. Cloud sync can download older slots into the temporary folder at launch, leading to the wrong city, or upload new autosaves over cloud originals at exit. Confirm sync is inactive. If enabled, have the player pause [cloud sync](https://help.steampowered.com/en/faqs/view/68D2-35AB-09A9-7678) and any other file synchronization for the whole session, including recovery. If this cannot be confirmed, stay offline with the review tools. Do not change account or platform settings for the player.

```powershell
py -3 -B .\pilot\deploy.py check @runArgs
```

Check `ok` and review the resolved paths. A null `originalId` means no SaveGames directory was found. Proceed only if that's expected. The read-only check looks for the game executable, running game processes by name, common mod paths and proxy DLLs, the exact archive and compiler target. It cannot verify the account, game build, cloud state, write access, free space or every mod. Use a clean installation. Leave other mods in place if a conflict occurs.

```powershell
py -3 -B .\pilot\deploy.py install @runArgs --sync-off
py -3 -B .\pilot\deploy.py status --home $env:PILOT_HOME
```

`--sync-off` records your confirmation in the command line only. Stop on an error. Require `runtime: installed` and `saveState: isolated` before starting. Record the paths in the response. Installation builds locally, stages the copy, writes identical `deployment.json` receipts under the run folder and vault session, and uses same-volume renames.

| Path | While playing | After removal |
| --- | --- | --- |
| `saves` | New slots, autosaves and any imported copy | Original folder, or absent as before |
| `original` | Original folder if it existed | Returned to `saves` |
| `results` | Absent while isolated | All saves from this run |
| `Win64\ue4ss` and `Win64\dwmapi.dll` | Temporary runtime | Back under `PILOT_HOME\runtime` |

Only the chosen save directory is isolated. This does **not** roll back settings, achievements, platform records, other profiles, external writes or cloud changes. A rename on the same disk does not protect against disk loss.

Start the game normally and follow the [operator guide](README.md). For a takeover the imported file is a verified byte copy named `FrostPunk2SaveGame.sav`. Have the AI check that only this copy appears in the load menu, or no existing cities for a new run. After the first save, verify the new file appears under `saves`. If missing or unexpected, exit and restore. Never use another slot as a fallback. Do not change accounts, update, reinstall or move folders mid-run.

## 4. End the run

**If the AI quits through the game menu**, keep the service and virtual pointer active. Follow the [operator guide](README.md) to verify the save, inspect controls with `ui`, use `click` one step at a time and check any confirmation dialog. If the controls are unavailable, use the manual handoff below. Reaching the main menu leaves the game running. The process can exit before the click receipt arrives. Check the process before considering another input.

```powershell
Get-Process -Name 'Frostpunk2*' -ErrorAction SilentlyContinue
```

Once the game process has exited, skip to “Close the service” below. Send no more game inputs.

**If the player saves, takes over or quits manually**, stop issuing orders and leave the service running. The `stop` command does not pause the clock.

```powershell
py -3 -B .\pilot\cli.py stop
py -3 -B .\pilot\cli.py status
```

Wait until `current` is empty, the job has finished and all holds and drags have been released. Check the visible result and the `release` entries in `bridge.log` when needed. Then release the pointer.

```powershell
'{"op":"read","name":"vmouse","off":true}' | py -3 -B .\pilot\cli.py run -
```

Require `ok: true` and `done[0].result.state` equal to `off` before the player acts. Another ordinary `vmouse` read or a Pilot move takes back the pointer. Have the player save into a new slot where available and verify completion. For manual exit, close the service and wait for shutdown before the player quits the game.

**Close the service** after the AI exits through the menu or when the player is ready to quit manually.

```powershell
py -3 -B .\pilot\cli.py close
py -3 -B .\pilot\cli.py status
```

Wait for the service process to exit and `status` to show `service: null`. Confirm the game process has also exited. Keep synchronization off and run both commands. After recovery, restore any game compatibility option changed for this run to its original setting.

```powershell
py -3 -B .\pilot\deploy.py remove --home $env:PILOT_HOME
py -3 -B .\pilot\deploy.py status --home $env:PILOT_HOME
```

Require `runtime: returned` and `saveState: original`. Check the restored slots and keep needed files from `results` for [review or another run](REVIEW.md). Use a fresh run directory with `--load` for a later takeover. Never merge whole directories or copy the `.frostcity-run` session marker into the player profile. Only then should the player restore their prior sync setting. If prompted to resolve a cloud conflict, preserve both copies before comparing them. Do not choose by timestamp alone. After review and backup, the run directory and the corresponding vault session can be retired privately.

## Interrupted or failed run

**If the desktop session ended and the game closed**, check the game processes and service status. Note the last observed game time, the latest verified save time and any unresolved actions. Stop the old service and restore from the original run folder as described above. Once you see `returned` and `original`, check that sync is still off. Use a fresh run folder and `--load` with the latest verified copy from this run. Check the clock and city before issuing orders. Report the lost interval separately.

Recover the **same** `PILOT_HOME` from your notes or the matching vault receipt. Keep the game closed and sync off during file recovery.

```powershell
py -3 -B .\pilot\deploy.py status --home $env:PILOT_HOME
```

- Service interrupted while the game is still live? With the original installation intact, [reconcile pending actions](README.md) before reconnecting. Do not reinstall or remove while it runs.
- Installation or removal interrupted? With both service and game closed, repeat `remove` for the same home. It checks ownership and can finish `partial` or `between-renames` states. On a sharing violation close the process holding the files first. A failure on one side may still have restored the other. Recheck both states. If preparation failed before either receipt was written, no game or save moves began.
- If the home receipt alone was lost, restore the matching vault receipt to its recorded home. For `conflict`, changed files or missing directories, preserve all copies. Compare the two receipts, directory identities, runtime session in `ue4ss\Mods\FrostCityPilot\Scripts\runtime.lua` and loader hash. Never delete or overwrite an unknown file. If an unrelated folder occupies `saves`, have the player identify it before setting it aside. With the destination empty and the original verified, recover `original` to the exact recorded `saves` path. Keep the game closed until the temporary loader and mod are accounted for.
