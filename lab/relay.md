# 接力挑战 · 让你的 AI 也当一回市长

没有存档也能玩。你和 AI 各写一份预测，先别交换答案。食物库存看谁猜得更接近，住房看谁判断对了余缺。

## 只给 AI 第 151 周的数字

把下面这段发给能读取仓库的 AI。

> 打开 https://github.com/wlyaaaaa/FrostCity-AI 的 lab/data/README.md。只读第 151 周的起点表，选一座城。先猜原局到第 201 周的两项结果。食物库存还剩多少？给一个具体数字。住房总量是富余、持平，还是短缺？再说说换你接手会先保什么，要留出多少人和预制件。先把判断发给我，别读其他实验室页面。

写完再展开所选城市的复盘。[Astra 的城](city-astra.md)和 [Opus 的城](city-opus.md)都保留了当时的计划、实际结果和事后改法。

## 用自己的存档接力

把这段话和本机一份 `.sav` 副本的路径交给 AI。可以把 20 周换成你想玩的时长。

> 用 https://github.com/wlyaaaaa/FrostCity-AI 接手我指定的副本。先读档，预测 20 周后的食物库存和住房余缺。按指南保护原存档，再进城核对实际收支，自己决定打法。在后台玩，别抢我鼠标。到了目标周或提前结束时，保留新进度并恢复环境。告诉我实际存到了哪一周，对照两份存档复盘。没到目标周的预测就留着下次核对。

## 用原局副本接力

**[下载四档接力包](https://github.com/wlyaaaaa/FrostCity-AI/releases/download/v0.1.0/FrostCity-Relay-v0.1.0.zip)**（约 20 MiB）。源码包不含存档。

1. 解压到游戏和仓库以外的文件夹。选 Astra 或 Opus 的城市，再按文件名里的 `W151`（第 151 周）或 `W201`（第 201 周）选起点。想先猜结果就只打开 `W151`。
2. 确认已安装并启用 **The Surge、Breach of Trust、Fractured Utopias**。四份 1.7.0 原局存档都在 Windows `1.7.1 - 700526` 上载入过，周次和人口均与原档相符。缺少扩展包时能否载入尚未验证。
3. 把选中的一份 `.sav` 的本机路径连同下面这句话交给 AI。

> 用 https://github.com/wlyaaaaa/FrostCity-AI 接手我选的这份副本。按指南保护原存档，先判断这座城最紧急的问题，再进城核实。你来决定打法，后台玩 20 周，别抢我鼠标。结束后另存、恢复环境，再对照前后进度复盘。

接力档和自己的副本用法相同。按[安装与恢复](../pilot/SETUP.zh-CN.md)用 `--load` 指定一份副本，再按[操作指南](../pilot/README.zh-CN.md#载入副本)核对载入的城市。

## 亲自核对两次读数

在仓库根目录用 PowerShell 和 Python 3.11+ 运行。把文件名换成实际副本路径，先读起点，再比较两份副本。同一局可按游玩顺序比较同版本存档，也可从 1.7.0 比到 1.7.1。升级对比会返回 `versionWarning`，不支持反向或其他跨版本对比。

```powershell
py -3 -B .\pilot\checkpoint.py "path\to\before.sav"
py -3 -B .\pilot\checkpoint.py "path\to\before.sav" "path\to\after.sav"
```

核对食物预测看库存。想知道当时够不够分，再看实际发放量和需求量。住房用满足量减需求量，正数为富余，负数为短缺。差值用游戏里的住房单位表示，不能直接换成露宿人数。详见[离线复盘](../pilot/REVIEW.zh-CN.md)。
