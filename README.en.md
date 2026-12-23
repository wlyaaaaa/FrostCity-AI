# FrostCity

[简体中文](README.md) · [English](README.en.md)　｜　Windows PC · Frostpunk 2 · Utopia Builder

**Let your AI be the Steward.** Give this repository URL to an AI that can run commands on your PC. It can found a city or take over a save. Set a goal or let the AI choose one. FrostCity provides city readings, calculations and controls. Your AI decides how to govern.

**v0.4.0** · Adds the read-only factual digest tool `pilot/digest.py` (compact city readings, deposit/cluster map layout, and live research/law/Frostland catalogs) plus neutral `1.7.1 (700526)` live-verified Pilot fixes for frost preview confirmation, build/expand/rebuild cancel, cross-tab building/research/council selection (including Rule Charter Laws), Utopia tree opening, Frostland focus/trail preview, autosave safety-pause and save modal readiness.

## Copy a request to your AI

You can change the 20-week target. For an independent run, give the AI just its assignment and starting information. Save past runs and strategy guides for later.

**Start a new city**

> Use https://github.com/wlyaaaaa/FrostCity-AI to start a new Utopia Builder city in Frostpunk 2. Follow AGENTS.md to protect my saves and look up controls and rules. Choose your own map, difficulty and strategy. Play independently in the background for 20 weeks and leave my mouse alone. Stop sooner if the game ends. Save to a new slot if possible, check the actual week, restore my saves and game folder, and tell me which decision mattered most.

**Take over a city**　Include the local path to a copy of your `.sav` file.

> Use https://github.com/wlyaaaaa/FrostCity-AI to take over the save copy I specified. Follow AGENTS.md to protect my saves and look up controls and rules. Decide how to govern based on this city. Play 20 more weeks in the background and leave my mouse alone. Stop sooner if the game ends. Save to a new slot if possible and restore the environment. Tell me which week the save reached, what changed and why.

**Pause and switch conversations**　Send this to the current AI and pass its summary to the next one.

> Stop issuing orders, pause the game and verify that the clock stopped. Keep the service running. Give the next AI the repository and run folder paths, our goal, commitments and deadlines, the last action and any effects that still need checking. Have it verify the handoff before playing on.

## Pick a starting point

| Goal | Guide |
| --- | --- |
| Play | [Setup and restore](pilot/SETUP.md) → [New city](pilot/README.md#new-city) or [Load a copy](pilot/README.md#play-a-copy) → [Orders and alerts](pilot/README.md#orders-and-alerts-in-one-call) |
| Resume or review | [Handoff, offline save inspection and comparison](pilot/REVIEW.md) |
| Check rules | [Index your game files](catalog/README.md) → [Trace a rule to its source](catalog/MECHANICS.md) → [Check calculations and the order of conditions](catalog/RUNTIME.md) |
| Compare your plans | [Project stocks and shelter using your own assumptions](planner/README.en.md#use-your-own-city) |

From the repository root in PowerShell, preview available city readings with Python 3.11+ and calculation tools with Node.js 24+. Neither command needs a running game or a local index.

```powershell
py -3 -B .\pilot\cli.py ops read
node .\catalog\runtime.mjs --list
```

## Try a question with the game closed

> Use FrostCity to find which districts can use Emergency Shifts in my installed version. Which conditions must all hold and which are alternatives? Can you tell which one the game checks first? Show the evidence and tell me what readings are still missing.

## Live play and limits

On Windows **1.7.1 (700526)** we have completed a continuous 0→200 week live city run using only this package, alongside loading a save, verified background checkpoint saves, resuming after interruption and restoring the original saves. Live play uses a temporary mod and a virtual pointer. Follow [Setup](pilot/SETUP.md) to close the game, pause cloud sync and isolate saves before installation. Don't minimize the game window during play. Stop if the virtual pointer fails.

Loading, prompts and manual input can delay a stop. One run stopped half a week late. [Check the clock and the save](pilot/REVIEW.md) before reporting progress. A ballot's totals may be available even when some votes cannot be attributed to a group. A full 500+ week campaign to ending using only this package has not yet been recorded.

## Relays and optional reading

**[Download the four relay saves](https://github.com/wlyaaaaa/FrostCity-AI/releases/download/v0.1.0/FrostCity-Relay-v0.1.0.zip)** (about 20 MiB). Each of two cities has a week 151 and a week 201 save from the original 1.7.0 runs. Check the [required DLC and instructions](lab/relay.md#用原局副本接力) and give your AI just one starting copy.

For a fair comparison, use the same starting point, information and cutoff. Compare the latest week with equivalent saves on both sides at or before the cutoff. Afterwards, explore the [original runs](lab/README.md), [relay review](lab/relay-review.md), [mechanics handbook](docs/mechanics/README.md) and [checks of strategy guide claims](docs/mechanics/field-checks.md). These pages are in Chinese. The original Stewards used additional tools.

## License

FrostCity is unofficial. Original code is licensed under [GPL-3.0-or-later](LICENSE) and original writing under [CC BY 4.0](docs/LICENSE.md). The source package contains no game files, saves, prebuilt databases or [third-party programs](THIRD_PARTY.md).
