# FrostCity

[简体中文](README.md) · [English](README.en.md)　｜　Windows PC · Frostpunk 2 · Utopia Builder

**Give the repository URL to a local AI that can run commands on your PC. Let it be the Steward.** It can found a city, take over a save, respond to events and explain which decisions mattered. FrostCity provides observations, calculations and player controls. Set your own objective or let your AI choose the setup and strategy.

**v0.2.0 · Most of a 29-seat bloc appeared hesitant. How did it vote?** In [this relay](lab/relay-review.md) (in Chinese), all 29 voted against the proposal. Your AI can [trace the group's stance on both the old and proposed laws](catalog/MECHANICS.md#council) and then [compare saves taken before and after the ballot](pilot/REVIEW.md#compare-two-saves-offline).

Ask it to [aim for a specific week](pilot/README.md#week-151-to-week-201), [save a separate copy](pilot/README.md#saving-under-ai-control), or [look up starting resources, costs, abilities, weather and event choices](catalog/MECHANICS.md) with the game closed.

## Copy a request to your AI

The first two examples ask for 20 weeks. Change the length or pick a target like “stop as soon as week 201 begins.”

**Start a new city**

> Use https://github.com/wlyaaaaa/FrostCity-AI to start a new Utopia Builder city in Frostpunk 2. Follow the setup guide to protect my existing saves. Choose the map, difficulty and strategy yourself and tell me what kind of city you intend to build. Play in the background and leave my mouse alone. Stop after 20 weeks or earlier if the game ends. Save to a new slot if possible, check the actual week, restore my saves and game folder, and review your most consequential choice.

**Take over a city**　Include the local path to a copy of your `.sav` file.

> Use https://github.com/wlyaaaaa/FrostCity-AI to take over the save copy I specified. Inspect it first, identify the most urgent problem, then verify it in the city. Play in the background, protect the original saves and leave my mouse alone. Stop after 20 more weeks or earlier if the game ends. Save to a new slot if possible, check the actual week, restore the environment and compare the saves. What improved and what got worse?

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

## Try a question with the game closed

> Use FrostCity Catalog to find out what could prevent Emergency Shifts in my installed version. Check which districts have the button, which laws matter and how closures or conflicts affect eligibility. Tell me what still needs a live check.

## Version and license

**v0.2.0 field check** · On Windows 1.7.1 (700526), our AI took over at week 151 and reloaded once after a background session ended. It stopped halfway through week 201, half a week late. Across three ballots, the saves identified both the group and vote for 282 of 300 seats. The remaining 18 votes were known only in aggregate. See the [relay review](lab/relay-review.md) (in Chinese) and [local index coverage](catalog/README.md#from-all-assets-to-a-single-rule).

Loading, events and manual input can affect the stop time. Check the actual clock and save. For a fair comparison, agree on a cutoff and use separate copies of the same start. Compare the last week for which both sides have comparable saves at or before the cutoff. Keep late readings for review only.

**v0.1.0** · Six sessions covered all four relay saves and two new cities. We verified mod removal and save restoration after each. We have yet to run an entire game using only this package. The original two mayors used additional tools on 1.7.0. See [live requirements](pilot/SETUP.md).

FrostCity is unofficial. Original code is licensed under [GPL-3.0-or-later](LICENSE) and original writing under [CC BY 4.0](docs/LICENSE.md). The source package contains no game files, saves, prebuilt databases or [third-party programs](THIRD_PARTY.md).
