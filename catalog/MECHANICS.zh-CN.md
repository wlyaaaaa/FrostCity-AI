# 从《冰汽时代 2》游戏包查机制

[English](MECHANICS.md) · [建库与更新](README.zh-CN.md) · [计算与条件先后](RUNTIME.zh-CN.md) · [作者分析手册（赛后选读）](../docs/mechanics/README.md)

同一项中性提案，替换的旧法不同，派系的态度也可能变。要解释一次投票，先看新旧两条政策和派系主张。下表中间一列是本地库里的记录名，右栏链接到 [v0.3.0 的计算示例](RUNTIME.zh-CN.md)，可代入本局读数。横线表示这里仅提供查法。

下文用 Windows `1.7.1 - 700526` 含扩展内容的安装举例。每组数字只说明对应配置的读取结果。作者手册还包含 1.7.0 的算例。**查询可能提前揭示剧情、地点和奖励。**

| 眼前的问题 | 从这些记录开始 | 代入读数 |
| --- | --- | --- |
| [开局库存、建筑或法案为何不同](#start) | `scenario-start`、`scenario-config`、`injection-pack` | [scenario](RUNTIME.zh-CN.md#scenario) |
| [材料到底扣了几次，扩区增加多少](#cost) | `economy-layout`、`expansion-layout` | [demand](RUNTIME.zh-CN.md#demand) · [efficiency](RUNTIME.zh-CN.md#efficiency) |
| [仓库加多少容量，能量塔何时报警](#capacity) | `stockpile-effect`、`stockpile-offer`、`predefined-amount` | — |
| [供热枢纽要放多近，哪些区会带来脏污](#proximity) | `proximity-district`、`proximity-rule` | — |
| [人口何时增长，工人为什么变少](#people) | `growth-layout`、`statistic-layout`、`absence-layout` | [growth](RUNTIME.zh-CN.md#growth) · [problems](RUNTIME.zh-CN.md#problems) |
| [下一次降温差几档热，白幕影响谁](#heat) | `temperature-level`、`weather-level`、`heat-allocation` | [heat](RUNTIME.zh-CN.md#heat) |
| [派几队探索，路修好能运多少](#frostland) | `frostland`、`economy-layout`、`choice-actions` | [logistics](RUNTIME.zh-CN.md#logistics) |
| [研究为什么锁着，地图上有什么矿](#maps) | `research-tree`、`deposit-spawner` | [unlocks](RUNTIME.zh-CN.md#unlocks) · [scenario](RUNTIME.zh-CN.md#scenario) |
| [学完一项研究，哪座楼还在检查它](#unlock) | `research-outcome`、`unlock-check`、`unlock-call` | [unlocks](RUNTIME.zh-CN.md#unlocks) |
| [换掉旧法，谁会改投反对票](#council) | `policy-layout`、`community-affinity`、`vote-matrix` | [ballot](RUNTIME.zh-CN.md#ballot) |
| [派系谈判何时放宽条件](#negotiation) | `binary-operation`、`unary-operation`、`boolean-branches` | — |
| [首个派系何时出现，谁能用引导投票](#factions) | `faction-layout`、`utopia-node`、`vote-pressure` | — |
| [筹款扣多少信任，难度改了哪一项](#actions) | `gameplay-action-layout`、`conditional-actions`、`difficulty-preset` | [trust](RUNTIME.zh-CN.md#trust) · [scenario](RUNTIME.zh-CN.md#scenario) |
| [为什么开不了应急班次](#abilities) | `district-ability-group`、`ability-layout` | [district](RUNTIME.zh-CN.md#district) |
| [事件等几周，哪些条件属于同一组](#story) | `story-conditions`、`story-call`、`story-schedule` | [events](RUNTIME.zh-CN.md#events) |
| [同一个加成是否算了两次](#effects) | `modifier-links`、`effect-template`、`predefined-call` | [modifiers](RUNTIME.zh-CN.md#modifiers) |
| [哪些对象通过了同一条筛选](#filters) | `tag-query`、`dynamic-modifier-group`、`archetype-reference` | [条件先后](RUNTIME.zh-CN.md#conditions) |
| [研究所多建一座有多大收益，缺字段怎么查](#evidence) | `curve-binding`、`curve-float`、`undeclared-slots` | [research](RUNTIME.zh-CN.md#research) |

<a id="lookup"></a>
## 从一个名字查到整类对象

在仓库的 **catalog 目录**打开 PowerShell，按[建库指南](README.zh-CN.md)建好主库 `$db` 和速查库 `$facts`。更新游戏或工具后先重新运行 `refresh.mjs`，使用它返回的两条新路径。查询时可以关着游戏，无需导出整包或读取存档。结果每行一个 JSON，保留在本机。

用 `node runtime.mjs --list` 列出计算项，例如 `node runtime.mjs $db ballot` 看表决能查什么。`facts.mjs` 默认只搜本地索引里的资料，赛后想看作者分析，可另加 `guide`。

~~~powershell
node facts.mjs $facts --stats
node catalog.mjs find $db 'Raise Funds' 5
node mechanics.mjs $db coverage --by type
node mechanics.mjs $db coverage --type PXBuildingType --by kind
$buildings = node mechanics.mjs $db list --type PXBuildingType --kind construction-layout --value DA_CoresResource --limit 5 | ConvertFrom-Json
$buildings
node mechanics.mjs $db trace $buildings[1].path --kind construction-layout --value DA_CoresResource
node mechanics.mjs $db trace DA_RequestFunds_GA --kind incoming
~~~

- **查整类。** `coverage` 按资产类型或记录种类汇总。去掉 `--type PXBuildingType` 即可看全库的 `kind`。例如 `node mechanics.mjs $db list --kind research-tree` 能列出所有读到研究条件结构的资产。把 `research-tree` 换成目录中的其他记录名即可查对应类别。上面加了筛选，只找建造记录里出现核心编号的建筑。`--value` 区分大小写，也会匹配 JSON 键名。
- **查一条。** `mechanics.mjs` 的首行是汇总，所以第一条命中的路径是 `$buildings[1].path`。没有命中时跳过这条追查。`list` 和 `trace` 看到 `nextOffset` 有值就用 `--offset` 接着翻，直到它为 `null`。复制结果里的完整 `path` 交给 `trace`，加 `--kind` 只看一种记录。`incoming` 反查谁引用了它。跟到其他资产时改用 `neighbor.path`，仅凭同名还不能确认调用关系。
- **核对来源。** 用 `node catalog.mjs asset $db DA_Production clues` 一次看完该资产的结构线索。短名重名时换成完整包内路径。把 `clues` 换成 `objects` 看对象，`fields` 看明写的字段，`text` 看关联文案，`refs` 追引用，`notes` 查解析中断。用同一条路径内的 `idx` 对齐对象，同对象有多条时再看 `at` 偏移。`value` 在 `catalog.mjs` 中常是 JSON 字符串，`trace` 会把它展开。
- **核对本局。** 记下版本、模式、路径、对象和条件组，区分包里的数、据此推算的结果和本局读数。例如 `ticks` 明确表示游戏计时时，1,680 刻为一周。只有编号的 `slot` 先保留原值。缺值、空引用、明写的零要分开看。

<a id="start"></a>
## 开局库存、建筑或法案为何不同

~~~powershell
node facts.mjs $facts scenario DA_Sandbox_WinterhomeStartupConfig --full
node catalog.mjs asset $db DA_Sandbox_WinterhomeStartupConfig clues
node catalog.mjs asset $db DA_SandboxScenario clues
node catalog.mjs asset $db DA_TeslaGenerator_SandboxScenario clues
~~~

**先定地图，再定模式。** 沿 `scenario-start` 的 `links` 查城市类型与独立开局设置。冬日之家同时引用通用城市和地图专用设置。分别对照 `city-initial` 的资源和指标，`rawI32` 是存储的整数。两份库存不能直接相加。`city-rules` 指向的 `startup-rules` 还可查初始需求、区域和扩展区域的方式。

沿 `scenario-config` 的 `configs` 查难度和内容包。普通沙盒和特斯拉沙盒共用难度配置，各自的 `injection-config` 分别列了 5 个和 8 个包。查 `injection-pack` 的子包与 `setups`，再分别查 `economy-injection` 和 `law-injection`，能找到增补的楼和政策。

这套安装的 23 份开局配置中，地图包列出 14 份，其余为 3 份剧情、1 份默认和 5 份商店占位。`referencesOnly` 表示只读到了引用。`dummy`、`debug`、默认设置或 `dlc-injection` 条目都不能证明本局选了它。扩展授权、启用情况、覆盖顺序和实领库存仍看本局。

**普通沙盒里会有严寒引发的故事吗？** 游戏把它列为候选。沿 `scenario-config.scripts` 找到 `DA_Sandbox_SP`，再沿 `scenario-script-pack` 的 `packs` 依次查 `DA_Shared_SP`、`DA_ConsequenceArcs_SP` 和 `DA_CityConditionsArcs_SP`。在最后一个包的 `stories` 中找到严寒故事，按 `path` 查条件。这里的 `story-conditions` 指向本资产的对象 8，查对象 8 的 `requirement-reference` 能看到 `DA_Cold_4`。这能确认两者有关，不能保证达到某一级就触发。

~~~powershell
node mechanics.mjs $db trace DA_CityConditionsArcs_SP --kind scenario-script-pack
node catalog.mjs asset $db BP_CatastrophicCold_Consequences_Arc clues
node mechanics.mjs $db trace DA_S1_PacksToUnlock --kind scenario-script-config
node mechanics.mjs $db trace DA_Challenge_ApocalypticWhiteout --kind scenario-goal
~~~

这套安装的 85 个脚本包共列出 425 条故事引用，按路径去重有 407 条。从普通沙盒直接列出的包和子包能追到 207 条不同的故事，其中 183 条还读到了条件组。脚本在 `scripts` 和另一组 `slot2` 中分列。有一条音频脚本的软路径未能匹配到索引中的资产。

**另外几条入口要分开看。** 从场景的 `configs` 查 `scenario-script-config` 的 `packs` 和 `byUnlock`，后者把解锁项和包配对，例如新伦敦和游牧民阶段各有自己的包。查 `scenario-goal-config` 的两组目标，再查 `scenario-goal` 的任务、脚本包和开局引用。扩展内容的 `injection-script-packs` 和 `injection-goals` 需与 `injection-pack.setups` 按同一路径的对象编号对照。以上都只说明配置，实际选择、加载和触发仍看本局。

<a id="cost"></a>
## 材料到底扣了几次，扩区增加多少

~~~powershell
node catalog.mjs asset $db DA_Production clues
node catalog.mjs asset $db DA_ProductionExpansion clues
node catalog.mjs asset $db DA_Extraction clues
node catalog.mjs asset $db DA_TeslaGenerator_InjectionPack clues
node catalog.mjs asset $db DA_MaintenanceAllocation clues
node catalog.mjs asset $db DA_NeedFulfilment_Maintenance clues
~~~

**先拆开运营和施工。** 工业区有 50 材料的直接投料，另有 50 维护需求。若供给栏已经扣了投料，只需再核对维护如何分配。把两笔都从净供给扣一次，会多算 50。

| 要核对的数 | 在哪里看 |
| --- | --- |
| 运营投入、产出和用工 | `economy-layout` 中的 `resources.integer`、`resources.fractional` 和 `workforce` 保留正负号，用工为负表示占用人力。`needs` 另列需求。 |
| 维护由什么供应，缺了影响什么 | `allocation-layout` 把资源连到需求或指标。`fulfilment-layout` 列出需求关联的指标。 |
| 开工、升级、拆除返还、修理 | 分别看 `construction`、`upgrade`、`dismantling`、`repair`。`construction-layout` 的用工按正数列，先核对 `role`，避免同一笔费用算两次。 |
| 扩区净增多少 | 顺 `expansionRefs` 查 `expansion-layout`，按 `stages` 看格数、费用和 `target`。用目标区总量减原区总量，再单算楼的变化。 |
| 换矿或换模式 | `deposits` 按矿种选配方，`depositFilter` 只列可选对象。把 `buildings` 和本局启用包增补的内容对照，分开算互斥配方。 |

看本局区卡上的人手和实际效率，再对照资源面板的计量周期和库存变化。

<a id="capacity"></a>
## 库存容量、交易和能量塔磨损

~~~powershell
node mechanics.mjs $db trace DA_Sandbox_StockpileOutpost --kind stockpile-effect
node mechanics.mjs $db trace DA_NewLondonNation_NLScenario --kind nation-resources
node mechanics.mjs $db trace DA_ResourceAllocationConfig --kind allocation-config
node mechanics.mjs $db trace PDA_GeneratorUIConfig --field GeneratorWearToNotification
node mechanics.mjs $db trace DA_CriticalGeneratorWear --kind predefined-amount
node mechanics.mjs $db trace DA_OverdriveCyclicalEvent --kind generator-wear-requirement
node mechanics.mjs $db trace DA_StockpileExchangeConfig --kind stockpile-offer
~~~

**仓库增加了多少容量？** 先查 `stockpile-effect` 的 attribute。理想国的 `DA_Sandbox_StockpileOutpost` 对应 `AllStockpileLimits`，煤、食物和材料各 100,000，石油 25,000，商品 50,000。这些是容量修正，别记成运抵的物资。缺少属性时，要看修正目标、条件和本局面板。旧库的库存修正列在 `resource-map`，更新后从 `stockpile-effect` 的 resources 读取。

**资源有哪些限制？** 从 `nation-resources` 找资源组，再查 `resource-group` 和扩展包的 `economy-injection`。新伦敦的石油和蒸汽各自关联一个解锁条件。`allocation-config` 把热能资源关联到供暖需求，具体分配和需求满足配置另查 `allocation-layout`、`fulfilment-layout`。极光镇交易中，三个同名土地选项的关系条件分别写着 60、70、80。按 `stockpile-offer` 的 `requirements3` 编号对照同一资产的 `ability-condition`，再看 actions。`stockpile-exchange` 的两张资源表不能单独说明买卖方向。

**能量塔何时报警？** 通知配置引用的危险、临界、故障三个预设值依次是 80、95、100，稳定状态未读到明确数值。过载循环事件的磨损条件另写 100 和比较码 3。仅凭这两条记录无法确定比较方向，也不能断言到 100 就一定发生故障。

<a id="proximity"></a>
## 选址时查邻接

~~~powershell
node facts.mjs $facts proximity DA_Housing DA_Warmth --full
node facts.mjs $facts proximity DA_Extraction DA_Squalor --full --limit 2
node catalog.mjs asset $db DA_SteamHub clues
node catalog.mjs asset $db DA_CellProximityRule_Squalor_OneWay clues
~~~

先看区划的 `proximity-district`。从类型集合和带深度的表推断接收方（`receives`）和发出方（`emits`）。再用 `proximity-rule` 的两侧类型找对应效果。供热枢纽配置了深度 2 的供热类型，居住区接收对应类型。单向规则的接收侧写有热能需求数值 10。开采区影响居住区的两条脏污规则分别写着 2 和 1，关联同一项研究，但组合条件不同。不要相加。

本机从原包读到 79 个区划的邻接配置、79 条格子规则和 11 条另一类邻接规则。13 个规则组只直接列出 57 条不同的格子规则。查 `proximity-city`、`proximity-group` 和 `proximity-injection` 区分城市配置与扩展追加项。类型里的 `parameter` 是未命名整数，缺省显示 null。仅凭它和深度无法确定要接触几格、能否叠加或实际节省多少，落地前核对游戏预览。

<a id="people"></a>
## 人口何时增长，工人为什么变少

~~~powershell
node facts.mjs $facts statistic 饥饿 / cycle 饥饿 / growth --full
node catalog.mjs asset $db DA_Sandbox_Tradition_CommunityType clues
node catalog.mjs asset $db DA_NaturalGrowthConfig clues
node catalog.mjs asset $db DA_Hunger clues
node catalog.mjs asset $db DA_HealPeopleFromHospitalsCyclicalEvent clues
node catalog.mjs asset $db DA_HealPeopleFromHospitalsCyclicalEvent fields
~~~

**人口增长。** `growth-layout` 的 `tiers` 给出各档门槛、数值和时间，`display` 另列界面档位。算还要等多久，先看当前增长档和已经积累的进度。`community-needs-layout` 可查各社群的需求，`community-workforce-layout` 查供工系数。`explicit=false` 时不能按零算。用 `people-allocation-layout` 对照需求、社群和区温。再从 `statistic-layout` 看饥饿等指标的变化率 `rates` 和触发特征的门槛 `levels`。

**伤病与缺勤。** 从 `absence-group-layout` 查缺勤类型，`absence-layout` 查各类参数，区分直接增减人数和比例修正。最后两条用 `cyclical-event-layout` 的 `actions[].idx` 对照同一资产的 `fields.idx`。普通、教学和康复医院的治疗量分别为 40、60、60。配置里的两个时间是 5 周和约 7.29 周，不能据此认定每 5 周一定治好 40 人。

194 个周期事件共读到 382 个时间值、309 条直接条件和 247 个动作。时间保留原序，未必从小到大。`cyclical-group-layout` 的两份清单分开读，用 `cyclical-event-switch` 找关联的事件。在本局主城或殖民地核对实际生效的事件，对比治疗前后的缺勤人数。

<a id="heat"></a>
## 下一次降温差几档热，白幕影响谁

~~~powershell
node catalog.mjs query $db "SELECT c.value->>'celsius' celsius,e.value->>'target' target,e.value->>'amount' amount FROM clues c,json_each(c.value,'$.effects') e WHERE c.kind='temperature-level' AND e.value->>'type'='PXNeedModifierEffect' ORDER BY celsius DESC"
node catalog.mjs asset $db DA_S3_StormEffects_Blackout clues
node catalog.mjs asset $db BP_WeatherTimeline_Sandbox fields
node catalog.mjs asset $db DA_S3_Sandbox_TeslaGenerator clues
node catalog.mjs asset $db DA_HeatConversionTable_Default clues
~~~

1. **算变化量。** 第一条列出各档气温对应的需求修正。找同一 `target`，对照预报档和当前档的 `amount`。如果降温使暖度需求增加，就从区卡现有的暖度余额减去增加量。`weather-level` 每组的 `query.expression` 只限定本组 `effects`。温度变化 `levels` 按档计，不能直接当摄氏度。时间线里的首场候选和分支要与本局预报对照。
2. **查能补多少。** 从 `generator-type` 的 `allocations` 找 `heat-holder`，再按其中的 `allocations` 看每档 `heat-allocation` 的条件。要查燃料，沿 `modes` 找 `generator-layout`。`heat-conversion` 列出六个区温档对应的数值，`heat-level` 的 `tooltips` 只是界面提示。`heat-weight` 另列加权时用的筛选条件和权重。查区划的 `heat-setup` 能看到读出的自动分热设置和优先值。优先值相同的分配顺序仍待确认。
3. **回到有人住的区。** 查看本局供热和电网读数，核对剩余可分档数、主塔实际供热和同一子网的线路负载。全城有余电也可能送不到这片区。

<a id="frostland"></a>
## 派几队探索，路修好能运多少

~~~powershell
node catalog.mjs asset $db DA_TerritoryDifficulty_2Hard clues
node catalog.mjs asset $db DA_FRC_SandboxMain clues
node catalog.mjs asset $db DA_SRP_MAIN02_InnerTileA_Extreme clues
node catalog.mjs asset $db DA_ConnectionLvl1 clues
node catalog.mjs asset $db DA_L_ReloadingTerminal_Dominion clues
node facts.mjs $facts choice DS_01_Sandbox_LVL3
~~~

前五条看 `frostland` 记录，用 `type` 区分地区难度、地点生成和线路。

- **探路。** 高风险地区基础占 25 队、25 周。三条 `branches` 对应不同结果。按 `requirements` 中的编号查同一资产的条件，再沿 `actions[].reference` 核对效果。`difficultySlot` 只是推测的地区难度编号，出发前看本局威胁。
- **找地点。** 从 `byDifficulty` 选难度，再查对应生成规则的 `steps`。标签和引用不一致时以 `target` 为准。`slot1` 无法证明生成概率或实际数量。
- **算线路。** `teams` 是施工占队，只有 `resources` 和 `weeks` 按施工段数算。`capacity` 在线路中是基础容量，在货运月台效果里是相应效率档的增量。按当前效率取一档，别把五档相加。再查前哨的 `economy-layout`，对照本局站点和收货城市的读数，核对站点持续占用的队伍和实际到货量。
- **查洞穴。** 最后一条按奖励键查选项。加 `--full` 对照各自的动作和条件。`choice-actions` 与 `options` 按路径、`idx`、`at` 对齐。`digging-reward` 的不同分组保留原序，触发规则不明时不能把它们都算作到货。

### 查霜地的候选事件和预设地点

先从 `PXSiteRandomizationPass` 的 `steps` 找 `targetType` 为 `PXDilemmaTypesPool` 的步骤。按 `targetPath` 打开池，逐项看它指向哪个两难事件，再看事件用哪个站点。下面的物资池在实测版本里有 11 项，只对应 7 个不同事件。保留重复项方便核对游戏包，不能据此算抽取概率。

```powershell
$pool = @'
SELECT e.key AS position, e.value->>'name' AS dilemma, s.value->>'site' AS site
FROM clues p, json_each(p.value,'$.dilemmas') e
LEFT JOIN clues s ON s.path=e.value->>'path' AND s.kind='frostland-reference'
  AND s.value->>'site' IS NOT NULL
WHERE p.asset=? AND p.kind='frostland' ORDER BY e.key
'@
node catalog.mjs query $db $pool DA_DilemmasPool_SandboxStockpile_Goods
```

一块地图也可以直接引用关卡。下面按 `levels` 的完整路径查关卡预设的两难和前哨。实测返回 6 条，其中 1 条关联挑战条件。`checks` 里的标志保留原值，不能据此断定条件正反。随机步骤、预设生成组件和可用槽位分开看，不能相加当作一局必有的地点数。

```powershell
$placed = @'
SELECT m.asset, m.idx, m.value->>'target' AS target, m.value->>'requirements' AS checks
FROM clues t, json_each(t.value,'$.levels') l
JOIN clues m ON m.path=l.value AND m.type='PXSpawnerComponent'
WHERE t.asset=? AND m.kind='frostland-reference' ORDER BY m.asset,m.idx
'@
node catalog.mjs query $db $placed DA_NewLondonSandbox_x1y1_MainTileNewLondon
```

在这套安装里，19 个候选池明列 101 项，51 批随机配置共有 302 步。92 个单独地块和 25 个复合地块列出 202 条关卡引用。关卡中能查到 181 个两难事件生成组件和 46 个前哨生成组件。636 处站点关联指向 94 种站点中的 93 种。余下一种没有查到对应关联。

<a id="maps"></a>
## 研究为什么锁着，地图上有什么矿

~~~powershell
node facts.mjs $facts scenario 地平线 / map 铜 / frostland DA_ConnectionLvl1
node catalog.mjs asset $db DA_CoalByproductsTopic clues
node catalog.mjs asset $db DA_CoalByproductsTopic text
node catalog.mjs query $db "SELECT json_extract(value,'$.resource') resource,count(*) components FROM clues WHERE asset='NeutralGood6_Gameplay_MainTile' AND kind='deposit-spawner' GROUP BY 1"
~~~

**查研究先看条件组。** `research-layout` 给基础工期和费用。`research-tree` 的 `requirements` 保留槽号、子对象和分组，`topicChecks` 可追到课题。煤炭液化器的第 1 组里，对象 3 指向第一级能量塔升级。把同组对象 4 也按 `idx` 对照文案，会发现还涉及石油供应。其他课题可能包含排除条件。分别看 `outcomes` 各个成果，再到研究面板核对能选哪一支。

速查库把 127 个普通课题列在 `tech`，另 6 个基石课题列在 `cornerstone`。这套安装的 133 个课题里有 90 处课题检查，其中 34 处在组合内。分类清单 `listed` 和布局 `layouts` 合计能找到 127 个课题。135 处布局中，47 处名称和坐标相符，88 处仅按同一地图同一父对象下的唯一坐标匹配。`stored` 保留原名，`nodeIdx` 指向地图的 `diagram-node`。图上的裂纹 `diagram-link` 只描述连线，不能据此排列研究顺序。

**查矿先分清组件和矿点。** 最后一条按资源统计一张地图上的生成组件。50 张地图的 2,198 个组件中，67 个直接指定矿藏，2,125 个取蓝图组件或父类模板，6 个显式置空。另有毒气配置尚未匹配到对应资源。沿 `deposit` 找 `deposit-config` 查矿种，模板来源看 `templatePath` 和 `templateIdx`。同一地点可挂多个组件，地图还含剧情和测试版本。实际矿点、储量和产量要在本局地图与开采区核实。

<a id="unlock"></a>
## 研究分支通向哪里

~~~powershell
node catalog.mjs query $db "SELECT asset, json_extract(value,'$.outcomes') AS variants FROM clues WHERE kind='research-tree' LIMIT 5"
$variantPath = (node catalog.mjs query $db "SELECT json_extract(value,'$.path') AS path FROM clues WHERE kind='unlock-check' AND type='PXResearchOutcomeRequirement' LIMIT 1" | ConvertFrom-Json).path
node catalog.mjs query $db "SELECT asset,idx,at,value FROM clues WHERE kind='unlock-check' AND json_extract(value,'$.path')=? " $variantPath
~~~

第一条命令列出部分课题的分支，后两条自动选一项有人检查的分支，查谁检查它。要查自己选的分支，把 `$variantPath` 换成该分支的完整资产路径。比如煤矿基础分支由煤矿建筑检查。另一个发电机升级分支也可能检查它的互斥项。检查不等于解锁。

`research-outcome` 里的 `actions`、`modifiers`、`requirements` 分别指向分支自己的动作、修正和条件。按同一资产里的 `idx` 对照字段和效果。`statistics` 是关联指标，`display` 是显示用数字。`unlock-key` 只是一枚解锁标记，`unlock-check` 检查标记或研究成果，`unlock-action` 和 `unlock-effect` 分别记录设置动作和修正。看 `containerType` 区分主对象和条件性修正，看 `root` 和 `groups` 追查外层条件。缺目标、条件正反、同组多个条件如何组合，都不能靠同包名字推断。`research-injection` 是特定配置包里的分支、资源和条件列表，应另查本局是否启用。

`unlock-call` 区分直接检查 `IsUnlockActive` 和写入 `SetUnlockActive`。用 `node mechanics.mjs $db trace BP_S1_OilAge --kind quest-resource-call` 查传给任务的资源和数量。明写的常量和局内能变化的变量需分开看，见[解锁算例](RUNTIME.zh-CN.md#unlocks)。

<a id="council"></a>
## 换掉旧法，谁会改投反对票

~~~powershell
node catalog.mjs query $db "SELECT asset,value FROM clues WHERE kind='vote-matrix' AND asset='DA_ParliamentConfig' AND json_extract(value,'$.scenario') LIKE 'ProposedNeutralOver%'"
node catalog.mjs query $db "SELECT asset,value FROM clues WHERE kind='policy-layout' AND json_extract(value,'$.embedded')=0 AND json_extract(value,'$.factionRequirements') IS NOT NULL"
node catalog.mjs asset $db DT_AffinityEntries clues
~~~

**新旧两条一起看。** 本体和另外两份议会配置各有 31 条具名情形及一条 `NONE`。第一条查中性提案。替换本派赞同的旧法时，倾向反对。替换本派反对的旧法时，倾向支持。两边都中性则倾向犹豫。`vote-matrix` 的 `scenario` 和 `code` 来自游戏包。`inferredAttitude` 依据承诺赞成和承诺反对的条目推断，1 赞成、2 反对、0 犹豫。另有承诺、提案方、中间派和社区专属情形，在[表决对照](RUNTIME.zh-CN.md#ballot)中，提示能唯一匹配到一条配置的席位，`flag` 都与存档中的 `CanNegotiate` 相符。仅凭这一点无法确定多条情形谁优先，也无法保证面板有条件可谈。

**对照本局预测和实投。** 记下谈判面板的预测，在同一次表决前后各存一份副本。用 [Pilot 离线对比](../pilot/REVIEW.zh-CN.md#离线对比两份存档)查实投，可加 `--facts` 显示派名。用同一对副本按[议会核算](RUNTIME.zh-CN.md#ballot)区分谈判态度、赞成概率和实际投票。代表更换导致无法归派的票单列。

**查哪些政策有派别要求。** 沿 `law-layout` 从类别、分组查到法律和候选政策，另查 `law-injection`。两者合计连到 246 项独立政策中的 245 项，含测试内容，另有 84 个嵌入对象。第二条排除了嵌入对象，筛到 16 项直接写有派别条件的政策。对照 `policy-layout` 与 `community-affinity`，再用 `affinity-row` 找同一轴的相反项。43 个社群中有 32 个写明主张，余下的别直接算作中立。

**核对政策的具体作用。** `links` 的 6、7 槽是修正，8 和 11 至 13 是条件，9、10 是动作。个别政策在 `voting` 指定投票配置。`vote-settings` 保留议会引用顺序，`vote-attitude` 可查文字键。`vote-profile` 的权重之和不一定为 100，`vote-modifier` 还可能为负。`ratio` 疑似与通过门槛有关。票数、门槛和表决结果以议会面板为准。

<a id="negotiation"></a>
## 议会预测怎样相加，派系谈判何时放宽条件

~~~powershell
node catalog.mjs query $db "SELECT idx,at,kind,value FROM clues WHERE asset='BPFL_FactionDemandAction_Utils' AND idx IN (3,13) AND kind IN ('named-call-reference','binary-operation','unary-operation','literal-time') ORDER BY idx,at"
node catalog.mjs query $db "SELECT idx,at,kind,value FROM clues WHERE asset='BPFL_PolicyUtils' AND idx IN (11,15,20,23) AND kind IN ('named-call-reference','binary-operation') ORDER BY idx,at"
node mechanics.mjs $db trace BP_TimeSinceLastCornerstone_Requirement --kind boolean-branches
~~~

**预测分开累加。** `BPFL_PolicyUtils` 的导出 11 从主城逐个取社群类型，调用 `GetPredictedVoteResultForCommunityType`。偏移 1973、2454、2935 分别累加赞同、反对、犹豫。犹豫最终投哪边，单凭这三次加法算不出。

**谈判候选分两轮。** `BPFL_FactionDemandAction_Utils` 的导出 3 按输入顺序检查、去重，达到所需数量就返回。首轮留下的数量既少于所需数量，也少于原候选数时，保留已有结果，打开 `Ignore Optional?`，从头再扫一轮。从偏移 7023、7081、7139 的两次比较和“且”能看出进入条件。另在这版游戏中核对了跳转，7297 置真，7298 跳回 3505 重置循环。候选最初如何排序，还要查传入这份名单的函数。

- **第二轮可放宽的 7 项**包括黑名单、反复改法、涉及已承诺的法律、与另一诉求涉及同一法律、对手或社群行动与白幕或城市问题的组合检查、已研究、法律已管制。
- **第二轮仍保留的 7 项**涉及社群专属政策、界面支持、可能违约、妥协类、过于激进、下次议程和能量塔。

**反复改法的 100 周包含边界。** 派系工具的导出 13 在偏移 478 写入 168,000 刻，568 检查诉求类型码 1。政策工具的导出 20 要求投票历史查询有记录，且当前时间减最后生效时间 ≤ 回看时长。导出 23 也查同一替代组，15 在偏移 853 要求所提政策一侧和同一法律的相反理念政策一侧都满足近期条件。恰好 100 周仍符合，超过一刻就超出该窗口。派系工具的导出 3 在 4921 取反、4962 与放宽开关做“或”。这项检查限制首轮候选，不能据此推导所有法律都有 100 周冷却。

`binary-operation` 留下两个操作数，`unary-operation` 记录取反。`assignedTo` 是接收结果的字段，`guard` 标明结果紧接着用于条件跳转或返回之前保存的执行位置。`boolean-branches` 只识别末尾两路直接赋值后返回的布局。最后一例两个分支都给出真，其他函数还要排除前面的提前返回。

<a id="factions"></a>
## 派系何时出现，能力和谈判要看什么条件？

~~~powershell
node facts.mjs $facts faction "Earliest Week for 1st Faction"
node facts.mjs $facts utopia-node UtopiaTool.Bohemians.NewAction
node facts.mjs $facts community-status DA_C1_Loyal_CommunityStatus --limit 10
node facts.mjs $facts vote vote-pressure DA_ParliamentConfig --full
~~~

沙盒脚本把首个派系最早登场的时间设为第 50 周。实际登场可能更晚，核对本局场景和当时满足的条件。16 个派系在 `faction-layout` 中有内部名称，17 条 `community-affinity` 记录引用这些派系。用 `community-action-settings` 的 `action` 找实际行动，再看它的条件。仅凭名单或冷却时间无法判断当前能否使用。

八棵理想国树共 97 条记录。搜一个标签会同时找到它和引用它的节点。废墟集市的 `links` 指向怒火周与拓展区域边界，另有无序指向废墟集市。159 个节点条件中有 13 个所引的标签未能匹配到已解码的节点，别按相似名字补连线。66 个社群状态中有 60 个出现在社群与状态的对应表里。忠诚关联六个普通理念社群和监察员自身。

本体 `vote-pressure` 显示引导投票的 75 周修正及另一组 100 周修正。`linkedText.requirements` 提到引导投票宪章法和特许会议不谈判的承诺。用同一配置里的 `modifiers` 编号对照 `effects`，分清影响对象。S3 的机器引导还列出主城紧张 +8、持续 50 周。未命名参数不能直接换成票数、成本或成功率。

<a id="actions"></a>
## 筹款扣多少信任，难度改了哪一项

~~~powershell
node catalog.mjs asset $db DA_RequestFunds_CA clues
node catalog.mjs asset $db DA_RequestFunds_GA clues
node catalog.mjs asset $db DA_DLP_Extreme_Sandbox clues
node facts.mjs $facts effect DA_DL_Base_Society_Extreme ParliamentVoting --full
node facts.mjs $facts effect DA_RequestFunds_GA Moderate --full / vote PromisedAye
~~~

**从按钮追到效果。** 93 个社区行动入口都能沿 `community-action-path` 找到动作。路径只表示关联。285 份 `gameplay-action-layout` 中有 635 个子动作和 452 处条件引用。按 `idx` 在同一路径内找子对象，保留 `requirements` 的 5、6 两组，比较方向和本局是否满足要看面板。

**只取本局的一支。** 16 张 `conditional-actions` 表中，9 张按社会难度分支。筹款有四个分支，各指向一个修正。这一版每个分支都写着社区信任 −0.12，持续 100 周。只取速查结果中 `branch` 与本局难度相符的一支。看 `modifier-links` 核对作用目标、效果和时长，`modifier-group` 核对同组条件，`cooldown-layout` 另查冷却。实际可筹金额和下次可用时间看本局按钮。

**自定义难度按类别核对。** 从 `difficulty-preset` 的 `levels` 选类别和等级，再查 `difficulty-level` 的 `items` 与 `groups`。`difficulty-group` 保留条件，`difficulty-modifiers` 追到具体修正。天气、地点生成和持续动作另查 `difficulty-weather`、`difficulty-sites`、`difficulty-action`。这套安装有 18 个预设、15 个类别和 60 份等级配置。遇到空等级要看本局实际选择。议会效果在 `parameter-effect` 中对赞成、反对和犹豫各存一对数，不能直接换算成票数或概率。

沿 `difficulty-script` 查脚本包，沿 `ongoing-values` 查持续时间和各自的条件，`ongoing-size` 查规模限制。时间一样的两行也可能有不同条件，确认本局采用哪张表之前应分开看。信任门槛和变化率另查 `trust-levels` 与 `trust-config`。

<a id="abilities"></a>
## 按区域查能力的条件和代价

~~~powershell
node catalog.mjs asset $db DA_Extraction clues
node catalog.mjs asset $db DA_AbilityGroup_NotHousing clues
node catalog.mjs asset $db DA_EmergencyShifts_DistrictAbility clues
node catalog.mjs asset $db DA_EmergencyShifts_DistrictAbility text
node catalog.mjs asset $db DA_S3_CavediggerTraining_Ability clues
~~~

从开采区的 `district-ability-group` 找到能力组，顺着 `ability-group` 的 `abilities` 看直接列出的能力，`groups` 另指向嵌套组。`ability-layout` 把同一能力的条件、动作、修正、时间和资源分别按原槽号保留。条件与修正中的编号只在本资产内有效。例子里的训练能力在时间槽 9 写有 5 周，资源槽 21 写有 150 暖券。不要把不同资源槽一律当作一次扣款。

应急班次的条件涉及本区是否运行、其他班次能力、标准化轮班法，以及本区的抗议和派系战争。按动作的 `idx` 对照通知文字，可分清这个能力的开始、结束与中断。配置里的分组、条件代码和未确认的默认值不能证明本局能用或已经生效。实际开启后还要查看本区状态、产出变化和通知。

`ability-condition` 还能查特性、状态、研究课题、轨道类型、矿藏类别、信任和城市气温。运行 `node mechanics.mjs $db trace DA_StatisticBased_ConditionalVoiceOver --kind ability-condition`，对象 20 和 21 的总信任数值分别为 71 和 14，代码分别为 3 和 1。只凭数字无法确定这项检查的比较方向。

本次建库读出 245 项能力、95 个能力组和 108 个区域到组的引用。其中 231 项能力写有条件，128 项有资源表，106 项有时间设置。数字包括扩展、场景和测试配置。

<a id="story"></a>
## 事件等几周，哪些条件属于同一组

~~~powershell
node catalog.mjs asset $db BP_BurialsChaos_WarningGhost_Consequence clues
node catalog.mjs asset $db BP_P3_ApocalypticWhiteout_ChallengeQuest_Child clues
node catalog.mjs asset $db BP_P3_SpecialTimer_ApocalypticWhiteout clues
node catalog.mjs asset $db BP_S1_FlowHUB fields
node facts.mjs $facts tale PlagueBossDuration --full
node facts.mjs $facts choice DA_FactionWar_SecondSpread_Lens --full / message DA_FactionWar_SecondSpread_Lens
~~~

第一项的 `story-conditions` 在槽 30 分两组检查建筑和法律，旁边分别存着 20 周和 30 周。槽 31 另有复合条件。按每组 `refs` 里的 `idx` 查同一资产的 `objects` 与 `clues`。这两段时间不能拼成 50 周。`slot-references` 和 `story-tags` 可补查关联对象和标签。

第二项的 `quest-link` 指向第三项的计时器，`quest-time` 存了 80 周。`story-call` 还显示有调用把白幕到达时间传给计时器，可能改写原值。无论是这 80 周、`story-time` 里的时间，还是用 `tale` 查到的类默认值，都要确认起算点和重置条件。另查 `story-schedule` 的通道和时间，存放顺序不足以决定同刻先触发哪一件。在本局记录任务出现、第一批人到达或首次感染时的周数，与当时显示的倒计时对照。

第四项按章节列出城市、国家和支持的资源。切章预设的 `MainCitySetup`、`ColoniesSetup`、`ResearchOutcomes` 只适用于该预设。看最后一条时，分清每个选项自己的动作和条件，以及整条消息共用的 `messageContext`。显示顺序、隐藏项和结算结果都在本局确认。

<a id="effects"></a>
## 对照目标与效果

`effects` 中的同一个效果可能对应多个目标。按 `path` 和 `effect_idx` 认同一个效果，按 `modifier` 和 `target_idx` 对照作用范围。`target_idx` 为空表示尚未确定本地目标，不能推成全城生效。共用模板的数值和偏移 `at` 属于 `template_path` 中的 `template_idx`。引用模板的本地对象另有 `holder_at`、`holder_attribute`、`holder_key` 和 `holder_code`，分别是它的偏移、属性、文字键和原始代码。`value.slots` 保留额外字段，`zeroSlots` 只表示这些槽位明确写了零。不要把它们累加成另一份效果。

查 `node facts.mjs $facts effect DA_Ability_MartialLaw PXAbilityCostRatioModifierEffect --full --limit 4`，对照每项的资源、属性和能力清单。查 `node facts.mjs $facts effect DA_L_ReloadingTerminal_Dominion PXTrailCapacityModifierEffect --full --limit 5`，按区块效率档分别看运力增量和比例。实际采用哪一档要进城确认。

查 `predefined-call` 区分启用、停用、检查和清空所有实例的请求，沿 `predefined-layout` 找修正对象。`modifier-payloads` 分开记录仅有标签、只有原始整数、未读到显式字段等情况。没读到的幅度不补零。

<a id="filters"></a>
## 哪些对象通过了同一条筛选？

先看完整条件树，再对照同一个对象上的其他要求。

~~~powershell
node mechanics.mjs $db trace DA_NewWorkModel_Adaptation --kind tag-query
node mechanics.mjs $db trace DA_DynamicModifierConfig --kind dynamic-modifier-group
node mechanics.mjs $db trace BP_DLC1_PlagueTale_Intro_StoryArc_Child --kind archetype-reference
node mechanics.mjs $db trace BP_S3_TeslaBot_Stage2_DialogueDefinition --kind field --limit 100
node mechanics.mjs $db trace PDA_FRP_VolcanicTile_Customizable --kind frostland-grid-pass
~~~

- 第一项的对象 5 要求有区域或建筑标签，同时没有蒸汽枢纽标签。只给 `District` 通过，加上 `District.Hub.SteamHub` 就不通过。`tag-query` 用二进制表达式还原 `tree` 并核对游戏写入的说明。标签名录 `tags` 本身不表示全部要有。`tag-expression` 只保留文字，两条记录可能是同一项条件。
- 已声明的 `GameplayTagQuery` 也提供 `tree`。传入完整有效标签集合（含适用的父标签）时，`tag-query.mjs` 的 `matchTags(tree,tags)` 按全名判断。`stream` 为 `omitted`（当前对象省略条件流）、`empty`（显式空流）或 `unresolved`（未能核对）时，树为空，不能据此判定条件已满足。
- 22 组动态修正读到目标路径和筛选，其中 4 组另列要求。第二项的对象 4 指向研究所的全国修正，5 和 13 各有一个复合条件。沿 `requirements[].idx` 查同包对象。按 `dynamic-modifier-config.groups` 能找回存放顺序，实际应用先后仍需确认。`soft-requirement-reference` 给出能量塔模式或状态的完整路径，原始标志不直接代表允许或禁止。
- 第三项中，对象 13 读到的改写项是标签和说明，模板指向父故事。用 `archetype-reference.path` 与 `chain` 从外到内匹配，不能只按同名子对象合并。该引用来自导出表，没有正文偏移量。
- 第四项在对话选项的两组要求和行动之后，还写着标准研究时间 15 周、缩减系数约 0.8。仅凭这两个数分不清最后是乘 0.8 还是减去 80%。`skipped` 表示已跨过已知布局的占位值，不代表当前局的设置。
- 第五项在 5×5 网格上存了 36 条位置记录，实际只有 9 个不同坐标，每个坐标有 4 个代码。11 份配置共读出 63 条候选引用和 262 条位置记录。候选池、顺序和代码不足以算出某个格子的出现概率。

<a id="evidence"></a>
## 研究所多建一座有多大收益，缺字段怎么查

~~~powershell
node catalog.mjs asset $db DA_ResearchInstituteDynamicModifier clues
node catalog.mjs asset $db FC_ResearchSpeedCurve clues
node catalog.mjs query $db "SELECT asset,kind,count(*) n FROM clues WHERE kind IN ('curve-float','curve-binding','heat-conversion','affinity-row','gameplay-tag-row','table-layout-unknown') GROUP BY asset,kind"
node mechanics.mjs $db trace DA_RequestFunds_GA --kind gap
~~~

**先找调用者，再读曲线。** `curve-binding` 列出输入、曲线路径、作用目标和效果。沿实际路径找 `curve-float`。研究所曲线在输入 1、2、3 时输出约为 1、1.3、1.6。若本局输入就是有效研究所数，从 2 到 3 的曲线输出增加 0.3，相对原值约增加 23%。要推完工周数，还需核实研究所是否运行、其他修正怎样叠加和面板显示的实际速度。

这套安装的 42 条玩法曲线共 203 个点，23 处动态修正明确引用了曲线。`keys` 保留坐标、切线和插值代码。未识别到区间外算法时别自行延长曲线。第三条还可查 `gameplay-tag-row` 的建筑、区域和霜地地块标签，以及选定表中布局不匹配的 `table-layout-unknown`。

| 遇到的情况 | 接着查什么 |
| --- | --- |
| 有名称，查不到参数 | `body` 看整包是否选读。`trace --kind unscanned` 找未扫描主体的对象，`--kind gap` 找扫过却未识别到直接字段和结构数据的对象，`--kind note` 查中断。沿 `soft-reference`、模板与[函数调用](README.zh-CN.md#functions)继续找。 |
| 有数字，看不懂枚举或状态 | `enum-label` 对照枚举键、显示文字和来源路径。用 `state-reference` 或 `PXStateEntry` 的 `stateId` 对照 `state-label`，同一标识可能分属不同组。 |
| 对象只读出一部分 | `undeclared-slots` 给出父类、已知声明数 `start`、未知槽位 `slots` 和其中标零的 `zero`。两列相同时，剩余槽都没有载荷，字段名和类型仍未知。 |
| 值藏在嵌套结构里 | `nativeSlots`、`slot10`、`timeLayout` 按布局读取。`rawU32`、`rawByte` 仅为无符号原值。保留原值与路径，别据此推定单位或脚本行为。 |

[回到查法](#lookup) · [Catalog 指南](README.zh-CN.md) · [离线计算](RUNTIME.zh-CN.md)
