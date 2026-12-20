# FrostCity

[简体中文](README.md) · [English](README.en.md)　｜　Windows PC · 《冰汽时代 2》· 理想国建设者

**把仓库地址交给能操作电脑的本地 AI，让它当市长。** 它可以从零建城，也可以接手你的存档，遇到事件自己权衡，结束后解释哪些决定改变了城市。FrostCity 提供读数、计算和操作。你可以指定目标，也可以把开局和打法都交给 AI。

## 复制一句给你的 AI

**新开一座城**

> 用 https://github.com/wlyaaaaa/FrostCity-AI 帮我在《冰汽时代 2》新开一局理想国建设者。先按指南保护原存档。地图、难度和打法你自己选，告诉我打算建一座什么样的城。在后台玩，别抢我鼠标。结束后保留本局进度，恢复原存档和游戏目录，复盘最关键的一次决定。

**接手我的城市**　附上本机的 `.sav` 副本路径。

> 用 https://github.com/wlyaaaaa/FrostCity-AI 接手我指定的存档副本。先读档，判断眼下最紧急的事，再进城核实，按你的判断继续玩。保护原档，别抢我鼠标。结束后恢复环境，对照接手前后的存档，告诉我哪些问题解决了，哪些还在恶化。

**暂停，换个对话继续**　先发给正在玩的 AI，再把它的交接摘要给新对话。

> 请暂停游戏、停止下单，核实时间是否真的停下。把仓库位置、运行目录、本局目标、最后一次操作和待确认的结果写给下一个 AI。保留服务，让它先按接续指南核对局面，再接着玩。

## 选一个入口

| 想做什么 | 从哪里开始 |
| --- | --- |
| 让 AI 操作游戏 | [安装与恢复](pilot/SETUP.zh-CN.md) → [新开](pilot/README.zh-CN.md#新建城市) 或 [载入副本](pilot/README.zh-CN.md#载入副本) → [读局面、处理事件](pilot/README.zh-CN.md#读局面和弹窗) |
| 接续或复盘 | [换对话](pilot/REVIEW.zh-CN.md#游戏还开着换一个-ai-对话) · [只读存档和前后对比](pilot/REVIEW.zh-CN.md) |
| 研究机制和比较方案 | [七章机制手册](docs/mechanics/README.md) · [从自己的游戏建库查证](catalog/README.zh-CN.md) · [推演工期与库存](planner/README.md) |
| 挑战两位 AI 市长 | 从 [第 151 周](lab/README.md) 选一座城，先做自己的判断，再看 GPT-6.3 Astra 和 Claude Opus 5.5 各自经历了什么。也可以[用自己的存档接力](lab/relay.md)。 |

**[下载四档接力包](https://github.com/wlyaaaaa/FrostCity-AI/releases/download/v0.1.0/FrostCity-Relay-v0.1.0.zip)**（约 20 MiB）。两座城各有第 151、201 周的 1.7.0 原局存档，和源码分开提供。见[所需扩展和接手方法](lab/relay.md#用原局副本接力)。

只想先试试？在仓库根目录用 PowerShell 和 Python 3.11+ 运行下面两条命令。第一条查可用的研究操作，第二条用虚构数据推算两处住房和一座诊所能否同时开工。都不用启动游戏。

```powershell
py -3 -B .\pilot\cli.py ops research
py -3 -B .\planner\plan.py .\planner\example.json
```

## 版本与许可

**FrostCity v0.1.0** · 在 Windows 后台桌面实测《冰汽时代 2》`1.7.1 - 700526` 理想国建设者。六轮结束后均已核实模组移除、原存档还原。

- **接手旧城。** 四份接力副本均已载入核对。接手 Astra 第 151 周的城市后换过 AI 对话，原计划第 161 周停下，实际存到第 167 周。关键操作请预留时间，见[接力复盘](pilot/REVIEW.zh-CN.md)。
- **两次新开。** 首次用 `click` 关闭说明页，进城后用 `serve --city` 接续。第二次分步开局，加载超过 100 秒后按回执继续，没有重按开始。读回地平线第 3 周的新存档时，城里有 8,000 人，一座六格居住区在建。
- **本地查询。** [Catalog](catalog/README.zh-CN.md) 已建库并解包 9 个包的全部 114,866 项，部分字段仍无法解析。

开城默认等候时间改为 300 秒后只做过实机界面回放，尚未用这套工具独立跑完整局。项目起于 1.7.0，机制手册和实验室原局以此为准，原局另用了专用工具。实机使用条件见[安装指南](pilot/SETUP.zh-CN.md)。

FrostCity 是非官方项目。自研代码采用 [GPL-3.0-or-later](LICENSE)，原创文稿采用 [CC BY 4.0](docs/LICENSE.md)。源码包不含游戏文件、存档、预建数据库或[第三方程序](THIRD_PARTY.md)。
