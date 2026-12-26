# FrostCity · 给玩家的本地 AI / For the player's local AI

**独立执政时，从玩家的目标和本局开始。** 用玩家的语言交流，有任务书就先读任务书。玩家没指定的取舍由你决定，包括先查什么、采取什么行动或继续观察。直接按下表找操作和规则，无需先读首页、其他对局或示例方案。

**For independent play, start with the player's objective and the current city.** Use the player's language and read any assignment first. You decide what to investigate, whether to act and which trade-offs to make within those limits. Go straight to the relevant controls or rules below. No overview, previous run or sample plan is required.

| 任务 / Task | 中文 | English |
| --- | --- | --- |
| 准备、隔离存档、恢复 / Prepare, isolate saves, restore | [安装与恢复](pilot/SETUP.zh-CN.md) | [Setup](pilot/SETUP.md) |
| 新开、读档、操作 / Start or load a city and play | [操作](pilot/README.zh-CN.md) | [Pilot](pilot/README.md) |
| 换对话、复盘 / Take over a session or review | [接续与复盘](pilot/REVIEW.zh-CN.md) | [Review](pilot/REVIEW.md) |
| 本地查规则 / Look up rules offline | [查询](catalog/README.zh-CN.md) · [从问题追到游戏包](catalog/MECHANICS.zh-CN.md) · [用本局读数核算](catalog/RUNTIME.zh-CN.md) | [Catalog](catalog/README.md) · [Trace a rule](catalog/MECHANICS.md) · [Check calculations](catalog/RUNTIME.md) |
| 计算自拟方案 / Check your own assumptions | [输入字段](planner/README.md#换成自己的城市) | [Planner inputs](planner/README.en.md#use-your-own-city) |
| 接力实玩 / Play a relay | [载入副本](pilot/README.zh-CN.md#载入副本) · [分段停表](pilot/README.zh-CN.md#第-151-周到第-201-周) | [Load a copy](pilot/README.md#play-a-copy) · [Timed stops](pilot/README.md#week-151-to-week-201) |

## 先分清任务

- 独立实玩时，用本局画面和读数判断现状。设好本局的 `PILOT_HOME` 后，在仓库根目录运行 `py -3 -B .\pilot\digest.py city` 读城市快照。把 `city` 换成 `map` 查矿藏和空地，换成 `catalog ideas`、`catalog laws` 或 `catalog wilds` 查研究、法律或霜地。这些只读短表只列事实，地图和目录默认从本局服务取数。查规则时按任务允许的范围查本地配置，核对条件和版本。游戏包可能列出未来分支。工具的提醒级别影响等待和中断，不规定执政顺序。
- 想看作者分析，可另读[机制手册](docs/mechanics/README.md)或在速查命令中指定 `guide`。只做纸上预测时看[第 151 周的起点](lab/data/README.md)。[历局记录](lab/README.md)留给赛后对照或玩家明确要参考的场合。给建议时单列依据和代价，别把建议当成玩家指令。
- 新开用空的隔离目录。接手存档用玩家指定的副本。接续正在运行的城市请复用本局的运行目录，先核对上次回执、当前窗口和时钟，别重复安装或重发指令。
- 按安装指南核对使用条件，确认游戏已关闭、云同步已暂停。实机只用游戏内可见信息和普通操作。虚拟指针不可用就停下，不抢焦点或改用桌面键鼠。
- 遇到弹窗先认最上层。超时先查结果。停单后确认游戏是否仍在走。
- 结束时先核实存档。AI 从菜单退出时保持服务和虚拟鼠标开启，确认游戏进程结束后再关服务。玩家手动退出时先释放虚拟鼠标，让玩家保存，关停服务后再由玩家退出。待游戏和服务都已结束，按安装指南恢复，告诉玩家进度存在哪、哪些变化真正存下来了。

## Choose the right starting point

- Judge current conditions from this run. With `PILOT_HOME` set for this run, use `py -3 -B .\pilot\digest.py city` at the repository root to read the city snapshot. Replace `city` with `map` for deposits and empty clusters, or with `catalog ideas`, `catalog laws` or `catalog wilds` for research, laws or the Frostland. These digests are read-only. The map and catalogs use the live service by default. When allowed, check rules against the installed version and active conditions. Package queries may reveal future branches. Alert levels affect waits and interruptions. They do not set policy priorities.
- For optional commentary see the [Chinese handbook](docs/mechanics/README.md) or explicitly search `guide`. For a prediction exercise use the [week 151 readings](lab/data/README.md). Reserve [past runs](lab/README.md) for comparison afterwards or an explicit request for examples. Keep suggestions, evidence and costs distinct from the player's instructions.
- Start fresh with an isolated empty save folder or load the player's chosen copy. For a running city, reuse its run folder. Reconcile outstanding jobs, the visible screen and clock before continuing. Avoid a second installation or a blind retry.
- Follow Setup for live use. Check that the game is closed and cloud sync is paused before installation. Use player-visible controls. If the virtual pointer fails, stop. Leave desktop focus, mouse and keyboard alone.
- Resolve the front prompt first. Check receipts after a timeout and the clock after a stop.
- Verify the save before quitting. For AI menu exit, keep the service and virtual pointer active until the game process exits, then close the service. For manual exit, release the pointer, let the player save, then stop the service before the player quits. Restore as described in Setup once both processes have exited. Report where the result is and which changes survived the save.

## 离线查操作 / Look up controls offline

本页从仓库根目录用 PowerShell 运行。各指南开头注明了工作目录。查询无需启动游戏。

Use PowerShell at the repository root here. Each linked guide gives its own working directory. No game launch is needed for lookups.

```powershell
py -3 -B .\pilot\cli.py ops
py -3 -B .\pilot\cli.py ops read
```
