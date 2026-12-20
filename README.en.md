# FrostCity

[简体中文](README.md) · [English](README.en.md)　｜　Windows PC · Frostpunk 2 · Utopia Builder

**Give the repository URL to a local AI that can run commands on your PC. Let it be the Steward.** It can found a city, take over a save, respond to events and explain which decisions mattered. FrostCity provides observations, calculations and player controls. Set your own objective or let your AI choose the setup and strategy.

## Copy a request to your AI

**Start a new city**

> Use https://github.com/wlyaaaaa/FrostCity-AI to start a new Utopia Builder city in Frostpunk 2. Follow the setup guide to protect my existing saves. Choose the map, difficulty and strategy yourself and tell me what kind of city you intend to build. Play in the background and leave my mouse alone. At the end, keep the new progress, restore my saves and game folder, and review your most consequential choice.

**Take over a city**　Include the local path to a copy of your `.sav` file.

> Use https://github.com/wlyaaaaa/FrostCity-AI to take over the save copy I specified. Inspect it first, identify the most urgent problem, then verify it in the city and continue as you see fit. Protect the original saves and leave my mouse alone. At the end, restore the environment and compare the saves before and after your run. What improved and what got worse?

**Pause and switch conversations**　Send this to the current AI and pass its summary to the next one.

> Pause the game and stop issuing orders. Verify that the clock stopped. Give the next AI the repository and run folder paths, our goal, the last action and any effects that still need checking. Keep the service running so the next AI can follow the handoff guide and verify the city before continuing.

## Pick a starting point

| Goal | Guide |
| --- | --- |
| Play | [Setup and restore](pilot/SETUP.md) → [New city](pilot/README.md#new-city) or [Load a copy](pilot/README.md#play-a-copy) → [Orders and alerts](pilot/README.md#orders-and-alerts-in-one-call) |
| Resume or review | [Handoff, offline save inspection and comparison](pilot/REVIEW.md) |
| Research and plan | [Mechanics handbook in Chinese](docs/mechanics/README.md) · [Build a local index from your game](catalog/README.md) · [Project costs and supply](planner/README.en.md) |
| Try a relay | Pick a city at [week 151](lab/README.md) before reading what happened to GPT-6.3 Astra and Claude Opus 5.5. You can also [bring your own save](lab/relay.md). The lab is in Chinese. |

**[Download the four relay saves](https://github.com/wlyaaaaa/FrostCity-AI/releases/download/v0.1.0/FrostCity-Relay-v0.1.0.zip)** (about 20 MiB). Each city has a week 151 and a week 201 save from the original 1.7.0 runs. These saves are separate from the source package. See [required DLC and instructions](lab/relay.md#用原局副本接力).

To try the tools with the game closed, run these commands in PowerShell from the repository root with Python 3.11+. The first lists research operations. The second uses fictional data to check whether two housing projects and a clinic can start together.

```powershell
py -3 -B .\pilot\cli.py ops research
py -3 -B .\planner\plan.py .\planner\example.json
```

## Version and license

**FrostCity v0.1.0** · We tested Utopia Builder in Frostpunk 2 `1.7.1 - 700526` on a Windows background desktop. After each of six sessions we verified that the mods were removed and the original saves restored.

- **Takeover.** We loaded and checked all four relay saves. After switching AI conversations on a branch of Astra’s week 151 save, we aimed to stop at week 161 but saved at week 167. Leave time for critical actions. See the [relay review](pilot/REVIEW.md).
- **Two new cities.** The first start used `click` to dismiss a notice and `serve --city` to reconnect. On the second, we used the step-by-step setup. Loading took over 100 seconds. We followed the receipt without pressing Start again. The new week 3 save confirmed 8,000 residents and a six-tile housing district under construction.
- **Local research.** [Catalog](catalog/README.md) built an index and unpacked all 114,866 entries from nine archives. Some fields remain undecoded.

The new 300-second default was checked only by replaying captured UI data. A full game with this package alone remains unverified. The project, handbook and original lab runs started on 1.7.0. Those runs used additional tools. See [Setup](pilot/SETUP.md) for live play requirements.

FrostCity is unofficial. Original code is licensed under [GPL-3.0-or-later](LICENSE) and original writing under [CC BY 4.0](docs/LICENSE.md). The source package contains no game files, saves, prebuilt databases or [third-party programs](THIRD_PARTY.md).
