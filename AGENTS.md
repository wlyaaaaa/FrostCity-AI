# FrostCity · 给玩家的本地 AI / For the player's local AI

玩家交给你仓库地址后，按目标选择下面的入口。策略由你和玩家决定。中文见[首页](README.md)。本页命令从仓库根目录运行，进入各指南后注意开头指定的工作目录。

Start with the [overview](README.en.md). Use the player's language and choose your own strategy. Run the commands on this page in PowerShell from the repository root. Check the working directory at the start of each linked guide.

| 任务 / Task | 中文 | English |
| --- | --- | --- |
| 准备、隔离存档、恢复 / Prepare, isolate saves, restore | [安装与恢复](pilot/SETUP.zh-CN.md) | [Setup](pilot/SETUP.md) |
| 新开、读档、操作 / Start or load a city and play | [操作](pilot/README.zh-CN.md) | [Pilot](pilot/README.md) |
| 换对话、复盘 / Take over a session or review | [接续与复盘](pilot/REVIEW.zh-CN.md) | [Review](pilot/REVIEW.md) |
| 本地查规则 / Look up rules offline | [查询](catalog/README.zh-CN.md) · [从问题追到游戏包](catalog/MECHANICS.zh-CN.md) | [Catalog](catalog/README.md) · [Trace a rule](catalog/MECHANICS.md) |
| 比较方案 / Compare plans | [推演](planner/README.md) | [Planner](planner/README.en.md) |
| 接力挑战 / Relay challenge | [第 151 周起点](lab/data/README.md) · [实机到第 201 周](pilot/README.zh-CN.md#第-151-周到第-201-周) | [Week 151, in Chinese](lab/data/README.md) · [Play to week 201](pilot/README.md#week-151-to-week-201) |

## 先分清任务

- 查规则或复盘不用启动游戏。按需查 [机制手册](docs/mechanics/README.md)。独立开局和接力挑战先自己判断，等玩家要对照时再读实验室复盘。
- 解释议会时，把包里的倾向、谈判预测和实投分开。按[离线对比](pilot/REVIEW.zh-CN.md#离线对比两份存档)在投票前后各留一份，用本局版本的速查库给 `--facts` 补派名。无法归派的票单列。
- 新开用空的隔离目录。接手存档用玩家指定的副本。接续正在运行的城市请复用本局的运行目录，先核对上次回执、当前窗口和时钟，别重复安装或重发指令。
- 按安装指南核对使用条件，确认游戏已关闭、云同步已暂停。实机只用游戏内可见信息和普通操作。虚拟指针不可用就停下，不抢焦点或改用桌面键鼠。
- 遇到弹窗先认最上层。超时先查结果。停单后确认游戏是否仍在走。
- 结束时先核实存档。AI 从菜单退出时保持服务和虚拟鼠标开启，确认游戏进程结束后再关服务。玩家手动退出时先释放虚拟鼠标，让玩家保存，关停服务后再由玩家退出。待游戏和服务都已结束，按安装指南恢复，告诉玩家进度存在哪、哪些变化真正存下来了。

## Choose the right starting point

- Research and reviews work with the game closed. Make independent decisions before consulting any lab results. For a relay, wait until the player wants a comparison.
- Keep configured attitudes, forecasts and ballots separate. Save before and after the vote. In [offline comparison](pilot/REVIEW.md#compare-two-saves-offline), pass a matching local index with `--facts` for names. Report unassigned votes separately.
- Start fresh with an isolated empty save folder or load the player's chosen copy. For a running city, reuse its run folder. Reconcile outstanding jobs, the visible screen and clock before continuing. Avoid a second installation or a blind retry.
- Follow Setup for live use. Check that the game is closed and cloud sync is paused before installation. Use player-visible controls. If the virtual pointer fails, stop. Leave desktop focus, mouse and keyboard alone.
- Resolve the front prompt first. Check receipts after a timeout and the clock after a stop.
- Verify the save before quitting. For AI menu exit, keep the service and virtual pointer active until the game process exits, then close the service. For manual exit, release the pointer, let the player save, then stop the service before the player quits. Restore as described in Setup once both processes have exited. Report where the result is and which changes survived the save.

## 先看能做什么 / Preview operations and an example plan

```powershell
py -3 -B .\pilot\cli.py ops
py -3 -B .\planner\plan.py .\planner\example.json
```
