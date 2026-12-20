# FrostCity 机制查询

[English](README.md) · [按问题查游戏包](MECHANICS.zh-CN.md) · [用本局读数计算](RUNTIME.zh-CN.md) · [作者分析手册（赛后选读）](../docs/mechanics/README.md)

玩家和本机 AI 都能在游戏关闭时查价格、研究分支、法案效果和事件选项。先从自己有权使用的《冰汽时代 2》Windows 安装建库，再按中文、英文或内部编号查。

**v0.3.0** 可沿条件追到蓝图函数，也可以[代入本局读数计算](RUNTIME.zh-CN.md)。查询不需要装模组、读存档、启动游戏或连入控制工具。资料里有剧透，也会出现本局没有启用的规则。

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
node runtime.mjs --list
~~~

`packs` 最后一行的 `languages` 会列出已装语言。默认同时读简体中文和英文。可把 `zh-CN` 换成列表里的其他语言，或填 `en` 只读英文。用速查库 `$facts` 搜摘要，用主库 `$db` [追查原始设置](MECHANICS.zh-CN.md)或[离线计算](RUNTIME.zh-CN.md)。最后一条列出可用的计算项。工具在内存里解压需要的条目，**不用先把游戏完整解包**。

**更新后重新运行同一条 `refresh.mjs` 命令，并重新给 `$db` 和 `$facts` 赋值。** 新开 PowerShell 还要先设置 `$packs` 和 `$catalogHome`。依赖变更后先重跑 npm。检查 `$index.rebuilt` 就知道这次做了什么。

| 输出 | 含义 |
| --- | --- |
| `["catalog","facts"]` | 首次建库，或 Pak 文件名、大小、修改时间、语言、解析程序变化，两库都新建。 |
| `["facts"]` | 只需更新速查库，例如机制手册有改动。 |
| `[]` | 两个文件都能复用，例如只改了 `run-*.mjs` 里的计算。 |

更新检查依赖文件信息，不逐字节比对游戏。要强制重建，选一个新的缓存目录。更新保留旧文件，之前的查询仍可继续。用完并关闭查询后，可清掉专用目录里不再使用的旧库。源码和游戏目录都不要用来放数据库。

**本机读取范围。** Windows 版 `1.7.1 - 700526` 含扩展内容，使用 Node.js 26.13.1。9 个 Pak 的 114,866 个目录条目都能解包。44,861 份资产和 218 张地图均已读包头，19,713 项读了主体，包含全部 218 张地图。其余 25,366 项只读包头，数量最多的是贴图、静态模型和精灵图。这套安装没有加密条目。

**读到哪一步？** 19,713 项中，9,572 项至少读出一条明写字段或结构。余下 10,141 项中，6,678 项能继续追引用。5,850 项另有部分读取记录，与前面的分类重叠。27,174 个函数全部扫描，其中 6,166 个有结构线索。扫描到调用位置，可以确认哪里用了它。有些计算在游戏主程序里执行，仅凭调用名看不出内部算法。这几组数不能换算成游戏机制的还原百分比。

**没查到怎么办？** 先查[全库及缺口](#从全库查到单条机制)，再按[具体问题](MECHANICS.zh-CN.md)找地图、模式、难度和扩展对应的配置。对象可能没扫到，扫到的结构也可能没认出。值还可能来自父类或另一个函数。一次空结果无法判定游戏包里有没有这条规则。

`files` 收录全部目录项，`assets` 收录可读的 `.uasset` 和 `.umap` 包头。`body=0` 只读包头。只要有一个导出对象符合筛选条件，建库就会选读该包主体，标为 `body=1`。筛选遍及插件等所有挂载位置，能发现地图、媒体包内嵌的函数。选读类型包括玩法配置、蓝图、表、曲线、输入、世界和关卡序列。曲线也可能只控制镜头、颜色或振动。

对单个导出对象，`objects.scanned=1` 表示读到了主体字节，能认出什么看 `fields`、`clues` 和 `notes`。对同一个跨包关联，`refs` 优先记导入依赖 `import`，其次是包名和对象名吻合的软路径 `soft`，最后是名称表匹配 `name`。这个顺序只表示证据强弱，不能推断执行顺序。带编号的名称保留编号，原始词干仍可在 `names` 里查。

## 从全库查到单条机制

要查哪些建筑的建造表里出现了核心，先筛建筑类型，再把资源编号限定在建造记录里。这样可以避开同一文件里的维护和产出表。下面用首项的路径追查每份配置。

~~~powershell
node mechanics.mjs $db coverage --by type
node mechanics.mjs $db coverage --type PXBuildingType --by kind
$buildings = node mechanics.mjs $db list --type PXBuildingType --kind construction-layout --value DA_CoresResource --limit 5 | ConvertFrom-Json
$buildings
node mechanics.mjs $db trace $buildings[1].path --kind construction-layout --value DA_CoresResource
node mechanics.mjs $db list --type PXGameplayAction --find 'Raise Funds'
node mechanics.mjs $db trace DA_RequestFunds_GA --kind incoming
node mechanics.mjs $db trace DA_RequestFunds_CA --kind cooldown-layout
node mechanics.mjs $db trace DA_RequestFunds_GA --kind gap
~~~

每条命令首行是汇总，之后才是结果。加 `--offset` 接上 `nextOffset` 翻页。`coverage` 默认列全部分组，`list` 和 `trace` 默认每页 20 条。若总数为零，先换筛选条件。建造布局有多份时，按对象和偏移分开看，不能直接相加。

- **找类型或字段。** `--by` 可选 `type`（主类）、`base`（父类）、`domain`（目录分组）、`kind`（证据种类）、`field`（字段名）、`export`（导出对象类型）。`coverage` 和 `list` 都能用同名筛选项选资产，例如 `--domain Configs/Buildings`。`--value` 在存储的 JSON 中区分大小写查子串，包括键名，和 `--field` 或 `--kind` 匹配同一行。
- **区分读到了什么。** `files` 是包目录，`indexed` 是入库资产总数。`matched` 按资产计数。`header` 只查了头部，`body` 尝试读主体。`data` 是至少有一个直接字段（`fields`）或一条结构线索（`structures`）的资产数，重合只算一次。字段含明确写入的引用、零掩码，排除 null 和标记为跳过的值。线索可能只是脚本常量。主体中两者都未读到的用 `--has unread` 找，其中有引用线索或向外关联的用 `--has referenceOnly` 找。文字、名称和导入本身都不能证明玩法。用 `--has notes` 看有解析问题的资产，已读部分仍可查。
- **继续追查。** `trace` 接短名、完整路径或本库的数字 id。看 `entries` 确认来源包，`idx` 和 `owner` 对照所属对象，`uexpOffset` 是伴随文件内偏移。`--kind note` 查中断原因。沿 `import`、`soft` 或 `name` 查关联，`--kind incoming` 反查谁关联了它。用 `neighbor.path` 接着查。

<a id="functions"></a>
### 有没有扫到计算公式所在的函数？

~~~powershell
node mechanics.mjs $db coverage --by export --export Function
node mechanics.mjs $db trace BPFL_LocalPopulation_FunctionLibrary --kind call-reference --value GetActorTotalWorkforce
node mechanics.mjs $db trace DA_NomadsAreaExpander --kind soft-reference --value ZoomStoryRoot
node catalog.mjs query $db "SELECT idx,caller,at,owner,callee,package,binding FROM calls WHERE asset='BPFL_PolicyUtils' AND idx IN (11,20) ORDER BY idx,at"
~~~

`--export Function` 筛出含函数的资产。第一条的 `matched` 按资产计数，下一行才按函数对象计数。上面这套安装中，3,930 个包里的 27,174 个函数主体都进了扫描。`withData` 可能只识别出一条运算或时间常量。`trace --kind unscanned` 查未扫主体的导出对象，`--kind gap` 查扫过却未认出字段和结构的对象。旧库的 `scanned` 为 null 时需更新。

例如患病计算函数的导出编号是 25，在偏移 612 引用了 `PXWorkforceUtils.GetActorTotalWorkforce`。`calls` 把直接调用的对象编号 `ref` 对到所属类和模块。`native` 指向 `/Script/`，这里能看见调用接口，总劳动力的原生算法仍待确认。`local` 在本包，`import` 在另一个包。只有方法名的调用另见 `named-call-reference`。第三条能分清同一词干带 `_2`、`_3` 的不同软路径。要看如何用运算和跳转确认先后，见[派系谈判筛选](MECHANICS.zh-CN.md#negotiation)。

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

`find` 查资产名、字段名、本地化键和有关联的界面文字。用 `asset` 指定完整短编号或目录里的完整路径。重名时按提示换完整路径。省略最后一项会返回摘要。看 `refs` 顺着引用往下找，看 `incoming` 找谁引用它。筹款入口 `DA_RequestFunds_CA` 在偏移 13 的 `soft-reference` 指向 `DA_RequestFunds_GA`，可与 `community-action-path` 对照。最后回到本局面板核实关系门槛、冷却、金额和当前可用性。

### 速查和手册

~~~powershell
node facts.mjs $facts --stats
node facts.mjs $facts tech 发热电阻 / goal 末日
node facts.mjs $facts tech --offset 5 --limit 5
node facts.mjs $facts button StartResearchButton
node facts.mjs $facts 住房
~~~

第一项可用统计里的分类，后面各词须全部命中。单独的 `/` 分隔查询。每条先报命中数，默认最多显示 5 项。用 `--offset` 翻页。`--full` 默认显示 1 项，展开原路径、条件、相关文本、字段归属、偏移量或引用。输入和输出都是本地操作，标准输出每行一个 JSON，错误和进度写到标准错误流。

研究查 `tech`，引用基石解锁的研究查 `cornerstone`，分支查 `variant`，法律查 `law`，政策查 `policy`，按钮查 `button`。名称相同的按钮不一定做同一件事。统计里的 `named` 表示标题与编号不同，`summarized` 表示有摘要，`multipleMainTexts` 表示有多段主体文本。这些数字只反映收录情况。

默认搜索不混入作者手册。上面的住房查询只查本地索引。

**按需查看作者分析，比赛中默认跳过。** 如果要看手册里的住房分析和算例，单独运行 `node facts.mjs $facts guide 住房 --full`。`--full` 显示 Markdown 原文、表头、文件名和起始行。数字紧跟中文单位也能搜到原文中间有空格的写法。`$index.handbookFiles` 为 0 时没有收录手册，其他分类仍可查。

### 从眼前的选择查到配置

先用 `node facts.mjs $facts --stats` 看本机有哪些分类。下面的查询从简体中文和英文对照库取数。多个关键词须同时命中。长表在摘要里只显示条数，用 `--full` 展开完整参数和来源。资源名命中也可能来自费用、条件或退款，查清字段再算账。

~~~powershell
node facts.mjs $facts building 煤炭 预制部件 / building DA_E_AdvancedCoalMine_Base --full
node facts.mjs $facts tech DA_S3_QuestResearch_Dome_ResearchTopic --full
node facts.mjs $facts choice DA_FactionWar_SecondSpread_Lens --full / message DA_FactionWar_SecondSpread_Lens
node facts.mjs $facts effect DA_RequestFunds_GA Moderate --full / vote PromisedAye
node facts.mjs $facts scenario 地平线 / map 铜 / frostland DA_ConnectionLvl1
node facts.mjs $facts statistic 饥饿 / cycle 饥饿 / growth --full
node facts.mjs $facts weather DA_S3_StormEffects_Blackout --full / temperature DA_TemperatureLevel4
node facts.mjs $facts binding 驯鹿 / curve FC_ResearchSpeedCurve --full
node facts.mjs $facts proximity 居住区 热能需求 / proximity DA_Extraction DA_Squalor --full --limit 2
node facts.mjs $facts ability 开采区 应急班次 --full / faction 'Earliest Week' / utopia-node 废墟集市
node facts.mjs $facts unlock DA_Extreme_Merit --full / variant DA_GeneratorUpgradeLvl1_Dominion --full
~~~

- **建造和研究。** 在 `economy-layout` 里分开看新建、升级、修理、拆除和运转。用工保留负号。旧的 `construction-layout` 把用工写成正数，两条线索可能指向同一笔用工。研究的 `topicChecks` 是条件引用，`layouts` 是界面位置，图上的连线不能证明必须先研究什么。
- **事件和条件。** `choice` 的 `actions` 对应该槽，`preset` 展开引用的预设动作，也能用 `preset-action` 按编号单查。`messageContext` 和单查 `message` 的内容属于整条消息。另列的 `alternate` 是独立文字和动作组，触发时机未知。空动作、空文字或只有文字的槽位都不能证明选了没后果。`effect` 的 `branch` 标明分支，`group`、`conditions` 和 `targets` 保留条件组及目标。多个筛选条件见 `selectors`，多行数值见 `rows`。投票配置 `vote` 的 `inferredAttitude` 是推断，不能当作本轮票数。
- **开局及变化。** `scenario` 查开局引用，`map` 按地图资产和资源统计矿藏生成组件，不能由组件数量算储量。`cycle-group` 区分主城、殖民地等不同清单。`binding` 查动态修正实际引用的曲线，再用 `curve` 查曲线编号。以上都是离线配置，本局分支、产量与时间要在游戏里核对。
- **容量、磨损和地图。** 用 `effect AllStockpileLimits` 查仓储容量，`exchange` 查库存交易，`amount` 查明写的预设量，`wear` 查磨损关联。用 `scenario DA_Sandbox_SP` 查脚本包，用 `frostland` 查候选池、关卡和站点。
- **相邻区域与解锁。** `proximity` 按 `sides` 分开列对应区域、接收和发出配置、关联效果。开采区的两条脏污规则分别写着 2 和 1，要对照研究条件，不能相加。`abilityGroups` 追到区域引用的能力组。`checkedBy` 和 `setBy` 分别指向做检查、写入状态的对象。检查也可能用于排除互斥分支。法律的政策列表取自 `law-layout`，其余引用在明细里。若未能识别修正的本地目标，`effect` 标为 `target unspecified`。

### 看同名选项究竟差在哪

更新工具后先重跑上面的 `refresh.mjs`，改用它返回的两个新库。仍指向旧文件时只能看到旧结果。按事件名、选项文字、资源或内部编号查 `choice`，用 `--full` 展开每个槽位自己的动作和条件。

~~~powershell
node facts.mjs $facts choice 营救行动 --full --limit 3
node facts.mjs $facts choice DA_Sandbox_SFD_DiggingSite_01_LVL1_Finished
node facts.mjs $facts choice DS_01_Sandbox_LVL3
node facts.mjs $facts choice DA_MartialLaw_Third_Modal_SmallLens 支付赔偿
node catalog.mjs asset $db DA_Sandbox_SFD_DiggingSite_01_LVL3_Finished clues
~~~

以本次实测为例，营救行动中两个去往本城的选项文字相同。槽 1 的运输队配置为 5 个核心，槽 2 为 2,500 预制部件。两边都有 `DA_Challenge_DepletedCores` 条件，只有槽 1 明写了 `ChallengeAbsent=true`。实际出现哪一个要看本局挑战和界面。不要把两份物资相加，也不要拿槽号直接点击。

蹒跚洞穴的加速与安全选项分别写着 5 周和 10 周。挖掘进行中的叫停动作可查 `cancel`，到达阶段末尾的同名选项可能走另一套动作。看 `start.maps` 的出发资源表、`candidates` 中按奖励键找到的配置，以及 `city`（城市库存）或 `player`（玩家库存）动作。三个奖励组按原顺序保留，组的触发规则未知，不能据此认定净收益或成功率。

支付赔偿时，`stockpile 暖券 120` 是条件里的库存数字，`player 暖券 -120` 才是玩家库存变化。两组 `requirements` 保留原顺序，库存数字和标志不能单独确定条件正反。缺字段、数组为空或只读到选项文字，都不能排除脚本另有处理。

查 `choice` 时，先看单个选项的 `actions` 和两组 `requirements`。整条消息还可能单独带动作、条件、时间常量或一组文字与动作，见 `messageContext`。这些字段的触发时机未知，不能算到每个选项头上。比如查 `DA_FactionWar_SecondSpread_Lens` 时，几个选项共用同一条消息。用 `DA_C1_GatherRelics_Choice` 可以查单独定义的额外选项，槽 0 只表示这份配置里的第一项。

本次读取到 1,703 个消息选项、738 个霜地抉择选项和 6 个独立选项。合计 2,447 个，其中 1,613 个写有直接动作，552 个有条件，455 个两者都有。其余 834 个的直接动作数组为空，其中 97 个仍有条件。另有 569 个对话文本槽，只有文字结构，无法从中确定动作。槽位可能只用于占位、动态填字或未启用的内容。

主库 `clues` 用 `choice-actions` 对应同路径、对象编号和偏移量的 `options`，用 `message-context` 查同路径、同对象整条消息的设置。预设动作可按 `referencePath` 到 `predefined-actions` 查原配置，`omitted` 表示这条记录省略了数组。出发和追加奖励的 183 个动作里，182 个有键，均能对上 `digging-reward`，1 个未读到奖励键。不能据此认定这一趟没有其他收益。展开后 `wrapper` 是包装动作编号，`idx` 是各自资产内的对象编号。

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
| `files`、`assets` | 包内文件目录和已索引的包头，包含地图。`assets.body` 看整包是否选读，`objects.scanned` 看具体对象。 |
| `names`、`objects`、`declarations` | 包内名称、对象与字段声明。负编号表示导入，正编号表示导出。蓝图父类可能有声明，部分原生类成员尚未识别。 |
| `fields` | 明确写入的字段，值用 JSON 表示。省略的字段可能继承默认值。`zeroMasked` 表示序列化零值。 |
| `labels`、`wording` | 词典与已关联文本。原文哈希不一致的翻译不会配成一对。无法确定所属对象的文字直接查词典。 |
| `options` | 从 0 开始的候选槽位。隐藏选项、动态文本和实际顺序要回游戏确认。 |
| `refs`、`clues` | 引用与按结构识别出的资源表、条件组、时间常量等。资源表可能是建造、修理、维护或生产用量。脚本常量不能单独证明事件走向。 |
| `calls` | 直接调用的来源函数、偏移、带正负号的目标编号、方法，以及能识别的所属类和模块。 |
| `effects` | 一行是一组目标与效果。同一效果可占多行。共享模板时按 `template_path`、`template_idx` 定位数值。 |
| `notes` | 对象解析失败或只读出一部分的记录，前面已解析的字段仍可用。 |

**只读出一部分，还能用吗？** 运行 `node catalog.mjs asset $db DA_Food_Progress fields`，再把末尾的 `fields` 换成 `notes`。在同一资产里，按 `idx` 对照两次结果。本次实测中，编号 1 的对象在解析中断前已读出 `Cornerstone`，可以据此查到关联的基石。仅凭这条引用无法判断必须接受还是必须排除该基石，实际条件要回游戏核实。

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
