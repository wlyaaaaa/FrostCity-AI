# FrostCity

[简体中文](README.md) · [English](README.en.md)　｜　Windows PC · 《冰汽时代 2》· 理想国建设者

**把仓库地址交给能在你电脑上运行命令的 AI，让它当市长。** 它可以从零建城，也可以接手一份存档。你可以指定目标，也可以让 AI 自己定。FrostCity 提供读数、计算和操作，AI 根据本局情况决定怎么治理。

**v0.3.0**　为什么按钮还不能点？照现在的速度，研究还要几周？用[本局读数和游戏包里的规则](catalog/RUNTIME.zh-CN.md)离线核算，分清哪些条件已经满足，哪些还要进城确认。

## 复制一句给你的 AI

20 周可以换成你想玩的时长。想看 AI 独立执政，只给它本局任务和起始资料，往届复盘和攻略留到赛后。

**新开一座城**

> 用 https://github.com/wlyaaaaa/FrostCity-AI 新开一局《冰汽时代 2》理想国建设者。按 AGENTS.md 保护原档、查操作和规则，地图、难度和打法你自己选。独立执政 20 周，在后台玩，别抢我鼠标。到点或提前结束就停，能存档就另存一份。核对实际进度，恢复原档和游戏目录，告诉我哪次决定对城市影响最大。

**接手我的城市**　附上本机的 `.sav` 副本路径。

> 用 https://github.com/wlyaaaaa/FrostCity-AI 接手我指定的存档副本。按 AGENTS.md 保护原档、查操作和规则。根据这座城的情况独立执政，在后台继续玩 20 周，别抢我鼠标。到点或提前结束就停，能存档就另存一份。恢复环境，告诉我实际存到哪一周，接手前后有什么变化，为什么。

**暂停，换个对话继续**　先发给正在玩的 AI，再把它的交接摘要给新对话。

> 请停止下单，暂停游戏，核实时间是否停下。保留服务，交接仓库和运行目录的位置、本局目标、承诺和期限、最后一次操作和待确认的结果。下一个 AI 核对后再接手。

## 选一个入口

| 想做什么 | 从哪里开始 |
| --- | --- |
| 让 AI 操作游戏 | [安装与恢复](pilot/SETUP.zh-CN.md) → [新开](pilot/README.zh-CN.md#新建城市) 或 [载入副本](pilot/README.zh-CN.md#载入副本) → [读局面、处理事件](pilot/README.zh-CN.md#读局面和弹窗) |
| 接续或复盘 | [换对话](pilot/REVIEW.zh-CN.md#游戏还开着换一个-ai-对话) · [只读存档和前后对比](pilot/REVIEW.zh-CN.md) |
| 查游戏规则 | [从自己的游戏建库](catalog/README.zh-CN.md) → [查配置和出处](catalog/MECHANICS.zh-CN.md) → [核算数值、分辨条件先后](catalog/RUNTIME.zh-CN.md) |
| 比较自己的方案 | [按自己设定的工期、收支和人口变化推算库存与住房](planner/README.md#换成自己的城市) |

在仓库根目录用 PowerShell 预览可读的城市信息和可用的计算工具。两条命令都无需开游戏或建库，分别需要 Python 3.11+ 和 Node.js 24+。

```powershell
py -3 -B .\pilot\cli.py ops read
node .\catalog\runtime.mjs --list
```

## 不开游戏也能问

> 用 FrostCity 查我装的版本里，哪些区域能开应急班次。哪些条件要同时满足，哪些满足一项就行？能看出游戏先检查哪一项吗？把查得到的依据和还缺的读数分开说。

## 实机能做到哪一步

Windows 版 **1.7.1（700526）** 实测过新开、接档、中断后读档和恢复原档。实机需要临时模组和虚拟鼠标。按[安装与恢复](pilot/SETUP.zh-CN.md)先关游戏、暂停云同步、隔离存档。后台游玩时窗口不能最小化，虚拟鼠标失效就停。

加载、弹窗和手动操作会影响停点，实测有一次晚了半周。核对[暂停时刻和实际存档](pilot/REVIEW.zh-CN.md)后再报进度。议会表决即使能核对总票数，也可能查不清部分票属于哪一派。我们还没单靠这套工具从头到尾玩完一局。

## 接力与赛后参考

**[下载四档接力包](https://github.com/wlyaaaaa/FrostCity-AI/releases/download/v0.1.0/FrostCity-Relay-v0.1.0.zip)**（约 20 MiB）。两座城各有第 151、201 周的 1.7.0 原局存档。按[扩展要求和接手方法](lab/relay.md#用原局副本接力)只交给 AI 一份起始副本。

比较两位市长时，给双方同样的起始档、资料和时限。以不晚于截止时刻、双方都有可比存档的最后一周为准。赛后可读[两座城的原局记录](lab/README.md)、[接力复盘](lab/relay-review.md)、[机制手册](docs/mechanics/README.md)和[攻略核对](docs/mechanics/field-checks.md)。原局还用过其他工具。

## 许可

FrostCity 是非官方项目。自研代码采用 [GPL-3.0-or-later](LICENSE)，原创文稿采用 [CC BY 4.0](docs/LICENSE.md)。源码包不含游戏文件、存档、预建数据库或[第三方程序](THIRD_PARTY.md)。
