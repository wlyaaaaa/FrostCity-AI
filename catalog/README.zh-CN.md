# FrostCity 机制查询

[English](README.md) · [机制手册](../docs/mechanics/README.md)

玩家和本机 AI 都能在游戏关闭时查价格、研究分支、法案效果和事件选项。先从自己有权使用的《冰汽时代 2》Windows 安装建库，再按中文、英文或内部编号查。这里不需要装模组、读存档、启动游戏或连入控制工具。资料里有剧透，也会出现本局没有启用的规则。

## 第一次建库与更新

准备 Node.js 24 或更高版本和 npm。下面所有命令都在 **仓库的 catalog 目录**中用 PowerShell 运行。把占位路径换成你自己游戏里的 Paks 文件夹。游戏更新完成、退出游戏后再建库。只处理你有权读取和解包的未加密文件。

~~~powershell
npm ci --ignore-scripts
$packs = (Resolve-Path 'path\to\Frostpunk2\Content\Paks').Path
$catalogHome = Join-Path $env:LOCALAPPDATA 'FrostCity\Catalog'
node catalog.mjs packs $packs
$index = node refresh.mjs $packs $catalogHome zh-CN | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw '建库或更新失败' }
$db = $index.db
$facts = $index.facts
node catalog.mjs stats $db
node facts.mjs $facts tech 侦察员 / 'Raise Funds'
~~~

`packs` 最后一行的 `languages` 会列出已装语言。默认同时读简体中文和英文。可把 `zh-CN` 换成列表里的其他语言，或填 `en` 只读英文。主库 `$db` 保留目录、字段、文字和线索，速查库 `$facts` 提供摘要和手册检索。工具在内存里解压需要的条目，**不用先把游戏完整解包**。

**更新后重新运行同一条 `refresh.mjs` 命令，并重新给 `$db` 和 `$facts` 赋值。** 新开 PowerShell 还要先设置 `$packs` 和 `$catalogHome`。依赖变更后先重跑 npm。检查 `$index.rebuilt` 就知道这次做了什么。

| 输出 | 含义 |
| --- | --- |
| `["catalog","facts"]` | 首次建库，或 Pak 文件名、大小、修改时间、语言、解析程序变化，两库都新建。 |
| `["facts"]` | 只需更新速查库，例如机制手册有改动。 |
| `[]` | 两个文件都能复用。 |

更新检查依赖文件信息，不逐字节比对游戏。要强制重建，选一个新的缓存目录。更新保留旧文件，之前的查询仍可继续。用完并关闭查询后，可清掉专用目录里不再使用的旧库。源码和游戏目录都不要用来放数据库。

**本机实测。** 这套 Windows 游戏装有扩展内容，主菜单显示 `1.7.1 - 700526`。用 Node.js 26.13.1 读取 9 个 Pak，共 114,866 个目录条目。主库约 331 MB，另给速查库、临时文件和旧库留空间。索引含 20,638 项资产、40,168 个本地化键、18,821 个字段和 300,200 条结构线索。另有 6,891 条部分解析记录和 2 条布局解析失败。不同版本和扩展包的数字会变。查不到字段时，先看 `notes`。

## 从一条规则查到根据

想知道某个社区能否筹款，先查名称和动作。内部编号相近的对象可能分别表示入口和实际效果。查到关联不代表这周能点。

~~~powershell
node facts.mjs $facts 'Raise Funds' / DA_RequestFunds_GA --full
node catalog.mjs find $db 'Raise Funds' 5
node catalog.mjs asset $db DA_RequestFunds_CA clues
node catalog.mjs asset $db DA_RequestFunds_CA refs
node catalog.mjs asset $db DA_RequestFunds_GA text
node catalog.mjs asset $db DA_RequestFunds_GA fields
node catalog.mjs asset $db DA_RequestFunds_GA incoming
node catalog.mjs asset $db DA_RequestFunds_GA notes
~~~

`find` 查资产名、字段名、本地化键和有关联的界面文字。用 `asset` 指定完整短编号或目录里的完整路径。重名时按提示换完整路径。省略最后一项会返回摘要。看 `refs` 顺着引用往下找，看 `incoming` 找谁引用它。只有名称的关联可能是软引用。最后回到本局面板核实关系门槛、冷却、金额和当前可用性。

### 速查和手册

~~~powershell
node facts.mjs $facts --stats
node facts.mjs $facts tech 发热电阻 / goal 末日
node facts.mjs $facts tech --offset 5 --limit 5
node facts.mjs $facts button StartResearchButton
node facts.mjs $facts guide --limit 2
node facts.mjs $facts guide 住房 --full
~~~

第一项可用统计里的分类，后面各词须全部命中。单独的 `/` 分隔查询。每条先报命中数，默认最多显示 5 项。用 `--offset` 翻页。`--full` 默认显示 1 项，展开原路径、条件、相关文本、字段归属、偏移量或引用。输入和输出都是本地操作，标准输出每行一个 JSON，错误和进度写到标准错误流。

研究查 `tech`，引用基石解锁的研究查 `cornerstone`，分支查 `variant`，法律查 `law`，政策查 `policy`，按钮查 `button`。名称相同的按钮不一定做同一件事。统计里的 `named` 表示标题与编号不同，`summarized` 表示有摘要，`multipleMainTexts` 表示有多段主体文本。这些数字只反映收录情况。

随项目提供的中文手册会按节收入 `guide`。用 `--full` 看 Markdown 原文、表头、文件名和起始行。数字紧跟中文单位也能搜到原文中间有空格的写法。手册是作者分析，保留其中的游戏设定、实测和推断之分。`$index.handbookFiles` 为 0 时没有收录手册，其他分类仍可查。

### 挑战、法案与城市修正

~~~powershell
node facts.mjs $facts tale ApocalypticWhiteout Captain
node facts.mjs $facts tale PlagueBossDuration --full
node facts.mjs $facts effect DA_Children_TraditionStart Absence --full --limit 4
node facts.mjs $facts effect DA_S3_DL_Economy_Extreme Shelter
node facts.mjs $facts effect PXPolicyType Maintenance --limit 10
~~~

- **挑战。** 从 `goal` 查说明，再用 `tale` 找任务的 `ActiveChallenge`、脚本默认值、关联设置或波次。实例没解析出同名字段时，才用类默认值作候选。看 `via`、来源、类型和位置。比如某个难度的持续时间字段显示 20 周，只能说明默认值，启动脚本和实际倒计时仍可能改写它。
- **修正。** 用 `effect` 加标题、资源、目标或类型。同一效果影响多个对象时合在一条里。对照编号、`targets` 和 `conditions`。没有条件记录时，是否满足仍未知。注意排除条件、互斥分支和难度差异。不要把同一个包里的数值一律相加或相乘。
- **单位。** `value` 保留存储单位。供需比里哪项是供应、哪项是需求，是根据槽位和命名模板推断的。固定量、规模、倍率和容量要分开看。游戏时间按每周 1,680 刻换算。只有数字没有单位的值先保留原样。

### 查明细和导出

~~~powershell
node catalog.mjs asset $db DA_ApocalypticWhiteout_ChallengeSetup fields
node catalog.mjs asset $db WBP_CommunityPanelNew declarations
node catalog.mjs query $db "SELECT asset,name,value FROM fields WHERE name LIKE ? LIMIT 20" '%Cooldown%'
node catalog.mjs query $db "SELECT ns,key,en,local FROM labels WHERE instr(en,?) LIMIT 10" 'Generator'
node catalog.mjs query $db "SELECT asset,slot,en,local FROM options LIMIT 10"
node catalog.mjs query $db "SELECT asset,value FROM clues WHERE kind='research-layout'" > (Join-Path $catalogHome 'research.jsonl')
~~~

SQL 连接只读。`?` 后的参数按字符串绑定，比较数值可用 SQLite 的 `json_extract`。也可以用 SQLite 客户端直接打开主库。查询结果、游戏文字和数据库只在自己电脑上用。

| 表或视图 | 能看出什么 |
| --- | --- |
| `files`、`assets` | 包内文件目录，以及进入语义解析的配置、蓝图、界面和输入资产。媒体与关卡内容不在语义扫描范围。 |
| `names`、`objects`、`declarations` | 包内名称、对象与字段声明。负编号表示导入，正编号表示导出。蓝图父类可能有声明，原生类成员可能缺失。 |
| `fields` | 明确写入的字段，值用 JSON 表示。省略的字段可能继承默认值。`zeroMasked` 表示序列化零值。 |
| `labels`、`wording` | 词典与已关联文本。原文哈希不一致的翻译不会配成一对。无法确定所属对象的文字直接查词典。 |
| `options` | 从 0 开始的候选槽位。隐藏选项、动态文本和实际顺序要回游戏确认。 |
| `refs`、`clues` | 引用与按结构识别出的资源表、条件组、时间常量等。资源表可能是建造、修理、维护或生产用量。脚本常量不能单独证明事件走向。 |
| `effects` | 一行是一组目标与效果。同一效果可占多行。共享模板时按 `template_path`、`template_idx` 定位数值。 |
| `notes` | 对象解析失败或只读出一部分的记录，前面已解析的字段仍可用。 |

基础表按 `asset_id = assets.id` 关联。对象内偏移量 `at` 加上 `objects.pos` 才是伴随导出文件内的位置。`files.pos` 是包内偏移量。

## 可选的独立解包

只支持文件名为 `pakchunk数字-Windows.pak`、目录公开的 Pak v11。清单会列出其他被忽略的 Pak。先看清单，按大小写准确的包内路径前缀选择。要取单个文件就填它的完整路径，先确认匹配数。目标必须是游戏和源码外的新目录，上一级已存在。

~~~powershell
$prefix = 'Frostpunk2/Content/Localization/Game/zh-CN/'
node catalog.mjs packs $packs $prefix
$dest = Join-Path $env:TEMP 'fp2-local-selection'
node catalog.mjs unpack $packs $dest $prefix
~~~

要列出所有路径，给 `packs` 加 `--all`。确实需要全部解包时，先用不带前缀的 `packs` 查看末行 `bytes` 和磁盘余量。本次实测需要约 28 GB，另需文件系统开销。

~~~powershell
$dest = Join-Path $env:TEMP 'fp2-local-full'
node catalog.mjs unpack $packs $dest --all
~~~

**1.7.1 - 700526 全量解包实测通过。** 9 个 Pak 的 114,866 个条目全部写出，跳过 0 项，失败 0 项。磁盘上的文件数和总大小与包内目录相符，共 27,913,110,166 字节，最大单个文件 235,642,692 字节。本次只核对了文件数和大小，未逐项比对内容。这套安装没有加密条目。

支持未压缩、Oodle 和 Zlib 条目，按块写出游戏编译后的字节，不做媒体转码或脚本源码还原。加密目录或格式不支持的包报 `failedPacks`，加密或不支持的条目标 `skipped`，其他失败看 `error`。退出码非零表示未匹配、未完成或出错。已成功的文件保留。先查原因，重试另选新目录。用完清掉本地副本。建库时目录不可读或路径冲突会停止，加密条目只记目录信息。

## 手动建库与私人笔记

要自己命名或加私人笔记，可以分两步做。先指定游戏和仓库外两个尚不存在的路径 `$newDb`、`$newFacts`。最后一项 `$localJson` 是可选的本地 JSON 路径。手动建库失败后，清掉未完成的文件再重试。

~~~powershell
node catalog.mjs build $packs $newDb zh-CN
node facts.mjs build $newDb $newFacts $localJson
~~~

笔记可含 `aliases`（分类别名到分类数组）、`patches`（按资产编号附加名称、备注和标签）和 `cards`（含 kind、id、name、brief 的条目数组）。写清来源和不确定性。自动更新不会读取这些私人笔记。

项目只提供自研代码、说明和依赖信息。解码器由 npm 单独安装 [ooz-wasm 2.0.0](https://www.npmjs.com/package/ooz-wasm)，许可为 GPL-3.0-or-later。公开格式参考 [repak](https://github.com/trumank/repak)。不要把游戏资产、文字、数据库、导出结果或私人笔记提交到仓库或随工具分发。
