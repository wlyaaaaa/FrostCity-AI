# 用本局读数核算《冰汽时代 2》的机制

[English](RUNTIME.md) · [建库与更新](README.zh-CN.md) · [查配置和来源](MECHANICS.zh-CN.md) · [只读存档](../pilot/REVIEW.zh-CN.md)

在游戏关闭时也能查。选一个问题，把本局的存档副本、面板读数或假设值交给对应命令。工具只读本机资料，不连接游戏，不替你下单。故事和事件查询含剧透。

<a id="queries"></a>
## 按问题直达

[第一次查询](#start) · [怎样判断条件先后](#conditions)

| 命令 | 想知道什么 | 输入举例 |
| --- | --- | --- |
| [`efficiency`](#efficiency) | 调整人手后，区和楼各产多少？ | 区、地块、建筑、生效项 |
| [`demand`](#demand) | 每天需要多少，实发多少，临时效果何时结束？ | 存档或各群体人数与单耗修正 |
| [`heat`](#heat) | 降温后缺几档热，燃料够不够？ | 存档或区温、塔、燃料顺序 |
| [`growth`](#growth) | 人口为什么不涨，能工作和住下的有多少人？ | 存档或增长等级和进度 |
| [`problems`](#problems) | 犯罪等指标的目标从哪来，何时换档？ | 存档或现值、目标、倍率 |
| [`trust`](#trust) | 信任、关系和紧张度在哪一档，危机还剩多久？ | 存档或面板读数 |
| [`research`](#research) | 研究还要几周，为什么进度和计时器对不上？ | 一两份存档或课题、速度与时间 |
| [`ballot`](#ballot) | 谈判改变了谁的态度，各派实际怎么投？ | 表决前后档或政策、群体和承诺 |
| [`district`](#district) | 区域技能为什么看得见却开不了？ | 存档和区号，或技能与条件 |
| [`unlocks`](#unlocks) | 哪个条件挡住了研究或法律分支？ | 课题或法律、已知条件 |
| [`events`](#events) | 事件要过哪些门槛，倒计时取哪一支？ | 事件、标签、难度或起始周 |
| [`modifiers`](#modifiers) | 切换选项时，哪些效果会启用或清除？ | 来源和选项，或修正编号 |
| [`scenario`](#scenario) | 开局用哪套难度和扩展规则？ | 场景、预设、分项难度和扩展 |
| [`logistics`](#logistics) | 运输哪一程超限，探索还差几队？ | 路线、供货量、探索读数 |

<a id="start"></a>
## 先跑一次查询

用 **PowerShell 7** 进入仓库的 **`catalog` 目录**。准备 Node.js 24+，按[建库指南](README.zh-CN.md)更新本机索引，取主库 `$db = $index.db`。速查库 `$facts` 用于查名称和摘要。下面三行依次列出本版命令、查看一项的查询范围、用假设读数试算。

~~~powershell
node runtime.mjs --list
node runtime.mjs $db research
'{"topic":"DA_HothouseCropsResearchTopic","speed":0.69,"ticks":2730}' | node runtime.mjs $db research -
~~~

- **输入。** `--list` 无需建库。省略输入等于传 `{}`。末尾的 `-` 表示从管道接收一个 UTF-8 JSON 对象。也可把对象存到仓库外的文件，用 `node runtime.mjs $db research $jsonFile` 读取。把 `research` 换成表中命令即可。每次返回一个 JSON 对象，接 `| ConvertFrom-Json -Depth 100` 可按字段看。
- **读档。** 带 `py` 的行需要 Python 3.11+。先把 `$copy` 设成所查 `.sav` 副本的完整路径。两档对比用同一局的 `$earlier`（早档）和 `$later`（晚档）。只查游戏包或手填假设值时，跳过读档命令。示例中的区号、资产编号和生效项都按本局替换。
- **找编号。** 用 `node catalog.mjs find $db 'Emergency Shifts' 5` 按名称找候选。重名时按结果的完整路径区分。对象号 `idx` 只在所属资产内有意义。换版本后先重新查编号。

<a id="conditions"></a>
## 什么能证明条件有先后？

**先认清是谁的条件。** 查[应急班次](MECHANICS.zh-CN.md#abilities)的原始分组，再用 [district](#district) 对照本局。查嵌套条件用 [events](#events)，查同一效果何时开关用 [modifiers](#modifiers)。

~~~powershell
node mechanics.mjs $db trace DA_EmergencyShifts_DistrictAbility --kind ability-layout
~~~

`priority` 指向 `DA_LowPriorityCategory`，属于整项技能。`requirements` 中槽 12 引用三个资格条件，槽 13 引用一个显示条件。这个优先级无法给四个条件排序。槽号和存放顺序也不能证明先检查哪一项，或遇到第一次失败就停止。

**分清三类依据。** 配置告诉你有哪些候选、数值和条件。存档只记录保存时的状态。用这些读数算出的结果还要看假设，例如效果持续生效、期间没有调过人手。字段没读到，可能是沿用默认值、未解析或尚未匹配。遇到多种算法都能解释的结果，保留各自的前提。

下文包内例子取自 Windows 1.7.1（700526），一周按 1,680 刻换算。提到的七份存档来自同一座城，起档 1.7.0，其余六档 1.7.1。重复观察只说明这座城在这些时点的情况，其他版本、地图和扩展内容请用自己的读数核对。

<a id="efficiency"></a>
## `efficiency` · 调整人手后，区和楼各产多少？

先给 `district` 查地块，再把 `deposit`、正在生产的 `buildings` 和确实生效的 `effects` 填齐。铜等额外矿种还要指定本局启用的 `injection` 包。可用 [district](#district) 另查技能资格。

~~~powershell
node runtime.mjs $db efficiency
'{"district":"DA_Food_Supply_2_Upgraded"}' | node runtime.mjs $db efficiency -
'{"district":"DA_Food_Supply_2_Upgraded","deposit":"DA_SoilDepositCategory","buildings":["DA_F_DrumHothouse_Base"],"effects":["DA_WorkCompensation_Merit_Policy","DA_Ability_ExcesiveFertilization"]}' | node runtime.mjs $db efficiency -
~~~

**读结果。** `projections` 每档一行。`baseJobsAtLevel`、`byActor` 先列区再按输入顺序列楼，`effects[].recipients` 也用同一顺序，从 0 开始。正数是产出，负数是直接投料。`outputs` 和 `inputs` 分别合计，保留资源本来的日、周或容量单位。`percent:null` 只显示基础估算。核对发放和库存变化用 [demand](#demand)。

**配置。** 1.7.1 的 110 类区域和 126 类建筑都有运营配置。32 类区引用普通档表，4 类引用后勤档表，分别关联 Default 和 Late 更新阶段。两张表都引用 20%、40%、60%、80%、100% 五档。存档里的 `CurrentLevel` 0 到 4 对应这五档，0 是两成人手。另有零效率资产，两张表都没引用它。停工另查。

**次序推断。** 先算转产等固定增减，再将普通产量百分比相加，去掉每个生产者产量的小数，再乘人手比例，再去掉小数。

**切换分支。** 用 `{"source":"DA_Toggle_IndustrialGoodsProduction"}` 查看对象和条件。第 181 周的扩建区转产效果来自 `PXModifiersWithRequirements_0`，对应本版 `effects` 中的一项 `{"source":"DA_Toggle_IndustrialGoodsProduction","modifier":21}`，扣掉基础 12 预制件，改为 30 商品。不要叠加同包的其他分支。

**应急班次。** 食品区和温室按人手比例加 25 个百分点计算。可在上例的 `effects` 中加入 `"DA_EmergencyShifts_DistrictAbility"`，读取 `projections[].outputs.DA_Core_FoodResource`。见下方同一时刻的实测对照。其他技能或资源出现不同结果时，保留各套算法的估值。

这里估的是整数产能，停工仍可能有正数。技能资格、额外用工修正、小数累计、维护、满仓限产和实际入库另查。百分比按六位小数近似。

<details>
<summary>实测例子 · 同一刻应急班次多产了多少？</summary>

第 171 周扩建工业区出 7 预制件，正好是 `12 × 1.15 → 13，13 × 0.6 → 7`，只在最后取整会得到 8。投料 50 变为 30，绩效奖励没增加投料。

**区和楼的加成分开算，分别去掉小数再相加。** 同样是六成用工，第 181 周一座食品区本体日产 27，区内桶式温室日产 41。两者的基础产量都是 60，都有绩效奖励 +15%。寒冷减产 40% 只作用在区上，算出来分别是 `60 × (1 + 0.15 − 0.40) × 0.6 = 27` 和 `69 × 0.6 → 41`。

**实测。** 例中绩效奖励与过度施肥相加，区和楼各出 `60 × (1 + 0.15 + 0.50) = 99`。第 191 周八成档合计 158，满档合计 198。给例中的 `effects` 加 `"DA_EmergencyShifts_DistrictAbility"`，满档区与楼各算 `99 × 1.25 → 123`。暂停在第 321,650 刻开启应急班次，区合计从 198 到 246，全城从 396 到 444，直接用合计乘 1.25 取整会多算 1。

**减员对照。** 在 1.7.1 重新载入第 191 周副本，暂停在第 192 周第 323,050 刻。18 区和温室都在生产。全城其他来源合计日产 198。八次读数都在这一刻取得，八成人手开班的读数重复了一次。

| 人手 | 关闭应急班次，区 / 全城 | 开启应急班次，区 / 全城 |
| --- | --- | --- |
| 100% | 198 / 396 | 246 / 444 |
| 80% | 158 / 356 | 206 / 404 |
| 40% | 78 / 276 | 128 / 326 |
| 20% | 未测 | 88 / 286 |

**如何算出 206。** 人手档与应急班次的 `economy-ratio` 都标着 `slots[2]=1`。实测符合把 25 个百分点加到人手档上，区和温室分别算 `99 × (0.80 + 0.25) → 103`，合计 206。先开应急再降档，或先降档再重开，八成档都得到 206。两项直接相乘只得 198。该档 `efficiencyPct` 约 1.70，用它直接乘基础产量也会算错。食品区与温室的应急班次采用这一推断（`order.model=combinedSum`），`comparison` 保留其他算法的对照值。六成开应急预计 168，这次没测。其他技能和资源仍并列显示有分歧的候选。

同一座城的 7 份副本（起档 1.7.0，后六档 1.7.1）里，按生效分支复算，186 条区或楼的用工、76 项非零产出和 21 项直接投料与记录吻合。另有 36 项可对上 `ProducedResources`。同城有重复读数。

</details>

[↑ 问题索引](#queries) · [输入约定](#start) · [计算源码](run-efficiency.mjs) · [English](RUNTIME.md#efficiency)

<a id="demand"></a>
## `demand` · 每天需要多少，实发多少，临时效果何时结束？

把 `$copy` 设为 1.7.0 或 1.7.1 的本地存档副本。第一条列出可查的需求和分配表，接下来直接核对这一档。定时清单包括筹款、技能等非食品效果。

~~~powershell
node runtime.mjs $db demand
$r = py -3 -X utf8 -B ..\pilot\demand.py $copy | node runtime.mjs $db demand - | ConvertFrom-Json -Depth 100
$r.cities[0].demand
$r.cities[0].daily
$r.timers | Select-Object asset,community,endWeek,tickInWeek,remaining
'{"find":"FamishedNewcomers"}' | node runtime.mjs $db demand -
~~~

`cities[0]` 是返回的第一座城。多城时按 `cityKey` 选择。`demand` 里的 `Nourishment`、`Possession`、`Shelter` 分别表示食物、商品和住所需求。住所换成可住人数用 [growth](#growth)，从商品缺口追查犯罪用 [problems](#problems)。

还没有存档时也能估算。下例假设一个群体受两项单耗修正影响，主城还有固定需求。编号中 `#` 后是导出对象的 `idx`。重名时用完整 `path`，条件是否满足另查。

~~~powershell
'{"groups":[{"asset":"DA_Sandbox_Dominion_CommunityType","people":22006,"effects":["DA_DL_Economy_Extreme#32","DA_C1_Food_Bohemians#18"]}],"fixed":["DA_BeaconOfHope_FamishedNewcomers_Large_PredefinedModifier#2"]}' | node runtime.mjs $db demand -
~~~

**先算需求。** 上例每千人日粮 20＋5−8＝17。各群体人数乘单耗后全城求和，去掉小数得到 374，加主城固定 70 得 444。`residual` 是存档需求减计算值。七档的食物、商品、住所共 21 项均相符。样本中同一时刻各群体单耗相同，不同单耗混住和浮点边界仍待核。

**实发和库存。** `daily` 按需求列出 `required`（所需）、`received`（实发）、`unmet`（未满足）。`net` 用供应减直接投料，再扣实发。完整供需表缺项按流量零，缺库存记未知。库存只够部分用途时谁优先仍待核。

**期限。** `timers` 按预计到期排序，`remaining` 以刻计。`source` 是 `sources` 从零起的下标，可查完整对象层级、目标和效果字段。`context` 的短编号只在这份存档内有效。主动取消、刷新和叠加仍可能改变期限。`issues` 与 `unresolved` 分别列读档和匹配缺口。

<details>
<summary>读档对照 · 日产 199 为什么能发 444，额外用粮何时结束？</summary>

第 181 周食物供应 199、实领 444，差额每天从库存补 245。七天扣掉 1,715，库存从 10,097 降到 8,382。同期材料每天直接投料 30、发给维护 200，七天扣 1,610。商品每天实领 75，缺 211，净流量却为零。

第 301,280 刻生效的新来者额外用粮持续 50,400 刻，预计第 209 周又 560 刻结束。七档合计 240 条定时读数含重复，均匹配到时长。相邻快照间预计到期的 27 条均在下一档消失。

</details>

[↑ 问题索引](#queries) · [输入约定](#start) · [计算源码](run-demand.mjs) · [English](RUNTIME.md#demand)

<a id="heat"></a>
## `heat` · 降温后缺几档热，燃料够不够？

先查能量塔和模式。读档用 `$copy`，`cities[0]` 取返回的第一座城。也可以直接给燃料顺序或预报气温。

~~~powershell
node runtime.mjs $db heat
$heat = py -3 -X utf8 -B ..\pilot\heat.py $copy | node runtime.mjs $db heat - | ConvertFrom-Json -Depth 100
$heat.cities[0].totals
$heat.cities[0].check
'{"generator":"DA_DefaultGenerator","mode":"DA_SymbiosisLevel1_GeneratorMode","power":100,"supply":{"DA_CoalResource":60,"DA_OilResource":50},"order":["DA_CoalResource","DA_OilResource"]}' | node runtime.mjs $db heat -
'{"generator":"DA_S3_Sandbox_TeslaGenerator","celsius":-40,"forecastC":-70,"districts":[{"id":3,"allocation":2,"balance":10,"delta":20,"maxLevel":5}]}' | node runtime.mjs $db heat -
node mechanics.mjs $db trace DA_S3_TeslaGenerator_Sandbox_MainDistrict --kind heat-setup
~~~

**先看 `totals` 和 `check`。** 存档把塔和供热区按组件引用连起来。对每个活动区，把供热前的暖度 `warmth` 加上已分档数乘每档暖度，按下限进区温档。到宜居所需的档数逐区向上取整，合计后乘每档用热。核对过同一城第 151 至 201 周的 7 个时点。79 条活动区读数的档数需求、区温，以及 7 次全城供热、暖度账都吻合。其他地图和多城共塔仍需对照区卡。

**哪些区会分热。** 停产区 `inactive` 仍记着的档数不计入。`withoutAllocation` 里的暖度需求不能直接换算成分档数。中心区的包设置和存档均为始终自动、忽略分档条件、优先值 999。全局自动关闭时这一设置仍在。同优先值谁先分到还不清楚。

**燃料对应多少热。** 1.7.1 包中 9 种塔列出 12 种模式，其中 11 种能读出燃料表。未指定模式时查该塔配置的起始模式。上例按给定顺序先用 60 煤再用 20 油，反过来只需 50 油。存档保留实际顺序 `order`。只用一种燃料时，`observedPowerPerUnit` 给实产与实际投入的比值。指定 `rates` 可按资源名覆盖基础值。换算不模拟整数扣料、库存或电网。未给 `power` 时算预报需求，无区数据时算一档。

**预报只算变化量。** 手填 `balance` 用区卡当前余额，`delta` 只填新变化，气温修正不适用的区加 `"weather":false`。末例降 30 ℃ 并新增 20 暖度，预计余额 −90，再需 3 档到宜居。也可在 Python 输出顶层加 `"forecastC":-50`。`conditionalSteps` 指有条件的新增档，按 `allocationConditions` 查建筑，实际可调上限以区卡为准。来源编号在 `sources`，给 `mechanics.mjs` 的 `trace` 继续查。

<details>
<summary>读档对照 · 塔还有余力，能再分几档？</summary>

第 201 周分了 17 档、需 27 档，用热 510 / 810。塔潜力 585，可再分 2 整档。两座电厂和两座输电塔各有 120 暖度需求，均未参与分档。该城每电产 2.5 热，基础为 2。按原有区和修正推算，气温降到 −50 ℃ 需 1,140 热。

</details>

[↑ 问题索引](#queries) · [输入约定](#start) · [计算源码](run-heat.mjs) · [English](RUNTIME.md#heat)

<a id="growth"></a>
## `growth` · 人口为什么不涨，能工作和住下的有多少人？

把 `$copy` 设为本地存档副本。多城时，按提示在 `$copy` 后加 `--city-key` 和所查城市的编号。只算增长可直接给等级、变化量、进度和是否已解锁。

~~~powershell
node runtime.mjs $db growth
py -3 -X utf8 -B ..\pilot\growth.py $copy | node runtime.mjs $db growth -
'{"level":8,"delta":4,"progress":0.27918464,"unlocked":true}' | node runtime.mjs $db growth -
~~~

**增长。** 读档时先取实际等级，`delta` 只加一次。先找存档 `GrowthLevelToSizeChangeRate` 里完全相同的等级，否则按配置选择不高于该等级的最高门槛。示例从 8 级加 4 得到 `growth.projected` 的 12 级，对应每 60 周增加 1 个进度单位。连续按该速度增长，`growth.weeksIfUnchanged` 约为 43.25 周。8 级每 10 周增量为零。

**劳力。** 可供工和空闲人数分别看 `labour.workers` 和 `labour.free`。每个社群先减该群体实际缺勤，再乘 `PerSizeWorkforce`，最后加总。

`labour.targets` 按基础人数加上“全城缺勤上限 × 比例”的截尾值估算目标。不能用目标替代当前人数。新建库可查 `community-workforce-layout`，36 种社群明写 1，4 种省略该槽，另 3 种未识别到这张表。省略时要核存档，不能一律填零。

**住房。** `housing.capacity` 给出床位总数，`housing.shortfall` 是容量缺口。逐个地区和建筑用住所供应除以 `CachedAverageCommunityShelterNeedRatio`，按单精度计算后分别去掉小数，再把床位相加。实际未安置人数看 `housing.unassigned`，来自 `UnassignedCommunitySizes`。单处实住可超过容量，分配仍在变化时分开看。

<details>
<summary>读档对照 · 增长停滞、供工和床位的算法</summary>

同一座城的七档横跨 50.5 周，增长进度都为 27.91846%。第 191 周按现值分别取每项的最高已达档，脏污 −4、犯罪 −4、寒冷 −8。用 `DA_NaturalGrowthConfig` 的第 4 号字段 12 加这三项得 −4，和实际等级相同。`growth.savedEffects` 另按存档的资产路径、对象层级和次数追查加成。两种推算都与七次读数相符，不能把两者再相加。其他法律、事件和叠加方式可能改变结果。尚不能从这批档推出每批人数或复增后的结算时刻。

第 181 周共 22,006 人，实际缺勤 13,263 人。末日派 6,326 人中已有 2,456 人计入缺勤，余下 3,870 人的供工系数为零。因此可供工 4,873 人，其中空闲 153 人。七份副本的 40 个社群读数都符合先减缺勤的顺序，七次全城供工都和正数劳力组件之和相符。第 181 周无生产力外来者目标 1,100 人，实际仅 41 人。

第 181 周 267 住所合计 16,684 个床位，缺 5,322 个。全城一次相除会多算 3 个。七档的 83 条供房记录全部吻合。同一档的 `HomelessCount` 却为零。

</details>

[↑ 问题索引](#queries) · [输入约定](#start) · [计算源码](run-growth.mjs) · [English](RUNTIME.md#growth)

<a id="problems"></a>
## `problems` · 犯罪等指标的目标从哪来，何时换档？

用 `problems` 查 `Cold`（寒冷）、`Crime`（犯罪）、`Hunger`（饥饿）、`Sickliness`（疾病）、`Squalor`（脏污）、`Tension`（紧张度）的分档和变化。把 `$copy` 设为 Windows 1.7.0 或 1.7.1 的本地存档副本。`estimates[0]` 取第一座城，多城按 `cityKey` 区分。末行用手填的当前刻、现值、目标和升降倍率估算。

~~~powershell
node runtime.mjs $db problems
$result = py -3 -X utf8 -B ..\pilot\problems.py $copy | node runtime.mjs $db problems - | ConvertFrom-Json -Depth 100
$result.estimates[0].readings.Crime | ConvertTo-Json -Depth 8
'{"ticks":287280,"stats":{"Crime":{"current":4,"target":25,"rise":1.25,"fall":1}}}' | node runtime.mjs $db problems -
~~~

**存档实读。** 单跑 `py -3 -X utf8 -B ..\pilot\problems.py $copy` 也能看六项的原数。按城内组件编号关联 `TotalStatistics` 和 `bIsLogicActive`。每个来源只取 `active=true` 的 `total`，`base` 供对照。七份同一局副本的 42 个目标全部对上。`unexplained` 是目标减合计的差，`citySubtotal` 仍合并多种城市效果。原始目标可越界，见过犯罪目标 −1、现值 0，紧张度目标 179、现值 100。

**换档估计。** 取 `statistic-layout` 第 3、4 槽作升降速度，乘存档的各自倍率 `rise`、`fall`，每天 240 刻以单精度向目标走一步，现值按 0 至 100 估。第 181 到 182 周，寒冷、犯罪、疾病、脏污四项算出的现值与副本逐位相同。`currentBand` 按现值算，`trait` 和 `activationTicks` 是存档已经生效的档位和时刻。`rules` 保留对应包路径和原始影响，含饥饿、脏污对疾病的影响。

`crossing.valueTicks` 估下一次过线，再向上取到 70 刻的整倍数，得到 `crossing.estimatedActivationTicks`。前提是目标和倍率不变。缺方向倍率时不报时间。换档时间不能直接预测弹窗。已启动的危机时间看 [trust](#trust)，剧情分支看 [events](#events)。

<details>
<summary>读档对照 · 犯罪目标为什么是 25，现值何时从 4 跨过 10？</summary>

第 171 周，一座城的警卫塔仍记着犯罪 −7，抗议却让它停运。商品缺口 +43，全国规模 +22，27 队警卫 −40，合计 **25**。把停运的塔也算上会误报 18。同一场抗议还让一座医院的疾病 −7 失效，另一座医院的 −7 仍算数。

**算到哪一步取整。** 上例商品需求 192、实领 50。`DA_NeedFulfilment_Possession` 给 50，`DA_DL_Economy_Extreme` 的对应修正为 +20%。先截去 `50 × 142 / 192` 的小数得 36，再乘 1.2 截成 43，和两列实读一致。直接乘完才截会得 44。`DA_Militia_Allocation` 每队 −1.5，27 队合计 −40.5 向零截为 −40。第 182 周的寒冷、犯罪、疾病、脏污分别贡献紧张度 2、2、19、19，符合各自原值 2、2、15、15 先分别乘社会难度的 1.3 再截，最后加城市合并项 41 得 83。以上顺序由样本推断。

第 171 周的犯罪第 14 天到 10.25，紧张度第 8 天越过 80。两者生效刻 290640、289240，与第 181 周存档相符。第 182 周再算犯罪、寒冷跨 30，310100、312760 也与第 191 周记录相符。疾病第 182 周目标仅 49，后来升至 79，早先读数无法预见它跨 50。此次未观察到饥饿上升。

</details>

[↑ 问题索引](#queries) · [输入约定](#start) · [计算源码](run-problems.mjs) · [English](RUNTIME.md#problems)

<a id="trust"></a>
## `trust` · 信任、关系和紧张度在哪一档，危机还剩多久？

先看本局还剩几周，再对照任务模板。把 `$copy` 指向一份 PC 1.7.0 或 1.7.1 的存档副本。第一条只查包，第二条用游戏里看到的读数查档位，第三条从副本直接取关系分项、单城紧张度和危机时钟。末两行先列本档群体，再按编号取其中一项。

~~~powershell
node runtime.mjs $db trust
'{"trust":-0.029,"standing":-0.5,"tension":100}' | node runtime.mjs $db trust -
$r = py -3 -X utf8 -B ..\pilot\trust.py $copy | node runtime.mjs $db trust - | ConvertFrom-Json -Depth 100
$r.saved.active | Format-Table quest,trait,dueWeek,remainingWeeks
$r.saved.groups.PSObject.Properties.Name
$r.saved.groups.DA_Sandbox_Faction_Overseers_CommunityType
~~~

**看实际截止时间。** `saved.active` 列出能识别的进行中危机，按到期刻排序。`dueWeek` 是起点加本档时长后换算的周数，`remainingWeeks` 是还剩几周。任务被改写后要重读。`objectiveCounts` 列目标进度、上限和是否可选。脚本为什么会写入不同的时长，可查 [events](#events)。

`observed` 按信任、关系小数乘 100 和紧张原值查表。最底档的大负数是表头的起点。引擎在边界如何取整未定。信任低于零还有独立的 `DA_Trust_Negative` 档。紧张度的下一次换档看 [problems](#problems)。

**读群体关系。** `componentSum` 只加一般关系、理念和缺勤。理想国首领社会难度下，`modifiers.scaledSubtotal` 用正项 × 0.8、负项 × 1.2 核对一般关系，`unexplainedGeneral` 保留差额。单独运行 `trust.py` 可查看各项来源，重复项逐笔保留。三个分项怎样合成显示值、各派如何计入总信任仍未解。

<details>
<summary>读档对照 · 两场危机哪一场先到期？</summary>

1.7.1 实测，紧张危机模板为 60 周，脚本另有 75 周与 120 周。第 201 周的副本中实际期限为 75 周。信任恢复虽然后触发，却先到期，距当时约 43.83 周，紧张危机还剩 50.83 周。

该档信任目标为 `DA_Trust_1`（容忍）或以上。紧张度需降到 `DA_Tension_3`（严重），表中 50 是这档起点，80 起是更高一档。看当前任务是否完成，别把 50 当作从高位进入严重档的边界。

七份同局副本共 40 项一般关系，28 项吻合，监察员七项差 −0.03，末日派五项差 −0.18。终档的 `GlobalTrustOffset` 约 +0.54，实机总信任约 −0.029，不能用前者代替后者。

</details>

[↑ 问题索引](#queries) · [输入约定](#start) · [计算源码](run-trust.mjs) · [English](RUNTIME.md#trust)

<a id="research"></a>
## `research` · 研究还要几周，为什么进度和计时器对不上？

用 `$copy` 查一个时点的速度和剩余周数。用同一局的 `$earlier`、`$later` 对照一段时间。末行只用课题、速度和经过的刻数试算。要查研究分支是否解锁，用 [unlocks](#unlocks)。

~~~powershell
node runtime.mjs $db research
py -3 -X utf8 -B ..\pilot\research.py $copy | node runtime.mjs $db research -
py -3 -X utf8 -B ..\pilot\research.py $earlier $later | node runtime.mjs $db research -
'{"topic":"DA_HothouseCropsResearchTopic","speed":0.69,"ticks":2730}' | node runtime.mjs $db research -
~~~

**存档读数。** 工具沿玩家国家的 `Research → Operation` 找到这个课题的浮点进度、基础时长、计时和 `ProgressScale`。按其倒数估速度，按「基础周数 × 剩余比例 ÷ 速度」估剩余周，见 `saved.operation.weeksLeftAtSavedRate`。`saved.components` 从本国实际登记的研究修正项出发，按完整对象路径回查包内数值，乘各自的生效次数。`saved.savedSpeedMinusSum` 是速度减去这笔合计。看不到完整数据时先读 `issues` 和逐项的 `issue`。两档课题、成果和基础时长一致，时间向前且进度没倒退，才会有 `interval` 对照。

**查参数或模拟速度变化。** 不给输入时列出曲线和绑定。以下每行是一项独立查询。

~~~powershell
'{"binding":"DA_ResearchInstituteDynamicModifier","x":[-1,0.8,1,2,2.5,6,7]}' | node runtime.mjs $db research -
'{"curve":"FC_C1_DistrictsToPrefabsRefund_Curve","x":[0,9,18]}' | node runtime.mjs $db research -
'{"effect":"DA_H_Hospital_Change"}' | node runtime.mjs $db research -
'{"topic":"DA_HothouseCropsResearchTopic","ticks":2730,"entries":[{"binding":"DA_ResearchInstituteDynamicModifier","x":0.8},{"effect":"DA_DL_Economy_Extreme"},{"effect":"DA_Children_ReasonStart_ProgressFallback"},{"effect":"DA_H_Hospital_Change","idx":38,"count":2}]}' | node runtime.mjs $db research -
'{"topic":"DA_HothouseCropsResearchTopic","progress":0.1,"phases":[{"speed":0.69,"ticks":1680},{"speed":0.77,"ticks":1680}]}' | node runtime.mjs $db research -
~~~

42 条已解码曲线、23 组绑定、133 个课题。曲线可查线性、阶梯、三次和带权切线。研究所输入 2、2.5、6 时约得 1.30、1.45、2.30。按右端外推代码 3 延长末段，7 得 2.50，实际控制器是否限幅未核。左端没写外推方式，−1 返回空值。绑定显示输入条件和接收方，几个控制器可能共用一条曲线。手工估算用现速，或用 `entries` 代替 `speed`，逐项指定已生效的 `{binding,x}` 或 `{effect,idx,count}`。同一建筑的不同效率档分开选，限时效果到期另起一段。

<details>
<summary>读档对照 · 研究所和医院怎么算，整数计时为什么落后？</summary>

**速度构成。** 同一局七个存档、四个课题的基础时长全部对上，登记项相加与速度的差均小于 0.000001。一次研究所人手为 320/400，动态项是 0.80。极难经济 −0.30，儿童政策 +0.15，两所各有 60/300 人手的医院各加 0.02，合计 **0.69**。另一次两所医院分别是 180/300 和 60/300，合计加 0.08。这里只有一座研究所，不能据此确定多座未满员时如何合计。

**进度和整数计时分开算。** 住房保温基础 20,520 刻。相隔一周的两档速度均为 0.77，进度从 0.765226245 变为 0.828267455。每 70 刻把 `70 × 速度 ÷ 基础刻数` 按单精度累加，24 次后与晚档吻合。另一个整数计时器只增了 24 × 53 = 1,272 刻，符合每次先截去 53.9 的小数。高级温室在 0.69 速度下过了 2,730 刻，39 次累计进度为 0.0560625，整数计时 1,872 刻。两段均支持这一算法。`interval` 对照实际变化和保持起始速度的推算，仍需确认中途有无暂停、换题、变速。跨过完成点时的取整未核。

</details>

[↑ 问题索引](#queries) · [输入约定](#start) · [计算源码](run-research.mjs) · [English](RUNTIME.md#research)

<a id="ballot"></a>
## `ballot` · 谈判改变了谁的态度，各派实际怎么投？

**查实投。** 把 `$earlier`、`$later` 设成同一局表决前后的两份副本，尽量紧挨同一次投票。先查全院，再选一派对照。

~~~powershell
node runtime.mjs $db ballot
$all = py -3 -X utf8 -B ..\pilot\checkpoint.py $earlier $later --ballot | ConvertFrom-Json -Depth 100
$all | Select-Object phase,finished,requestedByCommunity,requestedPolicy,current,proposed,activeAtSave
$all.council.byAyeChance | Format-Table ayeChance,seats,actual
$vote = $all | ConvertTo-Json -Depth 100 | node runtime.mjs $db ballot - | ConvertFrom-Json -Depth 100
$vote | Select-Object status,observedSeats,emptyTextSeats
$vote.byCommunity | Format-Table community,seatsAtSave,generatedAfterVote,actual,unreadableDetails
$group = $all.byCommunity[0].community
py -3 -X utf8 -B ..\pilot\checkpoint.py $earlier $later --ballot $group | node runtime.mjs $db ballot -
~~~

- `$group` 默认用表中第一个 `community`，换成要查的编号即可。给 Python 命令加 `--facts $facts` 补名称。只有一份副本时省略 `$earlier`。对已结束的表决，只有两档间恰好新增一案，才用早档政策填 `current`。晚档的 `activeAtSave` 可能已是新法。
- `finished=false` 时只看议程和请求方。`observed` 留空，代表数据可能还属于上一案。看本轮预测要读议会面板。
- **核实投向。** `seatsAtSave` 是晚档席数，`generatedAfterVote` 是其中表决后生成的人数。整院结果在 `byCommunity` 下保留各派的 `actual`，单查一派时直接看 `actual`。`aye`、`nay`、`other` 是能归到该派并辨明投向的票。`actual.unknown` 是能归派但投向不明的席位。全院余票按投向列在 `council.unassigned`，不要再按人数分摊。
- **核实态度和机会值。** 有些票能辨明投向，但读不全态度等字段。它们仍计入 `actual`，并单列在 `unreadableDetails`。整院的 `observedSeats` 只统计有可读明细的席位，只有这些席位才参与 `checks` 和 `council.byAyeChance` 的统计。`emptyTextSeats` 是其中提示为空的席位。例如某派 3 票都能核到赞成，只有 2 份明细可读，则 `actual.aye=3`、`unreadableDetails=1`，没有投向不明的票。
- 读档工具把提示键、态度、谈判标记、机会值、座位分值和投票标记相同的席位合并为 `observed`。`resultTooltipKey=null` 表示提示为空。个别 `savedVoted=false` 的明确结果只有在全院每一票都能对上总数且没人于投票后生成时才计入。
- `earlierActiveImprints` 和 `activeImprints` 分别列出两档保存时的生效特性。缺字段表示没有可用读数。两次保存之间的变化和效果优先级仍需另查。

**只查设定。** 给 `current`、`proposed`、`community` 和已知承诺，比较同一群体在各条规则下的态度。

~~~powershell
'{"config":"DA_ParliamentConfig","current":"DA_Youth_Unregulated","proposed":"DA_Youth_Tradition","community":"DA_Sandbox_Change_CommunityType","promisedVote":"Aye"}' | node runtime.mjs $db ballot -
~~~

此例把“敬老青年”交给思考者。现行政策无倾向，提案的传统与该社群的理性相反。普通规则给反对，另加赞成票承诺后，两个候选的态度不同，`comparisons` 中的 `commonAttitude` 为空。改为 `"promisedVote":"Nay"`，两个候选都反对。向该群体许诺立法用 `"lawPromised":true`，提案方填 `requestedByCommunity`。

代入谈判结果时，可给 `$all.byCommunity` 中对应的群体加 `promisedVote`，再把整院资料传回去。下面演示给变量 `$group` 指定的群体加一项假设，其他群体不动。

~~~powershell
$all.byCommunity | Where-Object community -eq $group | Add-Member -NotePropertyName promisedVote -NotePropertyValue Aye -Force
$all | ConvertTo-Json -Depth 100 | node runtime.mjs $db ballot -
~~~

**什么能分出先后？** 三份配置的 32 个键对应的代码全部相同，18 个键的 `flag` 有差异。把 13 种普通新旧法组合与 4 种承诺或提案方情形逐一对照，每份有 18/52 组代码相同。两项政策都受支持或都受反对时，比较强度的算法未知。折中法、社群专属法和多轴冲突也保留竞争解释，表中排列不决定优先级。

<details>
<summary>三次实投对照 · 为什么态度、谈判标记和投向不同？</summary>

第 159 周监察员提出“传染病徽章”，按提案方和新旧政策都应支持，不能用这一案决定谁优先。

「付费必需品」表决前，谈判页把末日派概括为“大多数犹豫不决”。表决后的存档里，29 位代表的态度都是犹豫（`Hesitant`），`canNegotiate` 都为真，存下的赞成机会 `ayeChance` 却全是 0。实际投票见 `actual`，29 票全反对。派别态度、能否谈成条件和个人投向要分开看。

第 171 周「敬老青年」表决时，末日派 25 人里能核到 21 票反对，4 票投向不明。晚档已有 29 人，其中 8 人在表决后才生成。第 191 到 201 周已换议程，仍能认出的 95 人却全保留上次的投向、提示键、态度和机会值。

**只看立场解释不了第 171 周的态度。** “敬老青年”谈判后，思考者与机械师可核到的 22 席全存为支持，其中 7 人投反对。只用新旧法，两派分别应反对和犹豫，`checks` 内的 `outsideCandidateAttitudes` 为 22。加入两派谈成的赞成票承诺后降为 0。这个例子支持谈判能改变保存的态度，没证明其他承诺、提案方和专属条件之间的通用顺序。

**提示、谈判、实投分开读。** 1.7.1 接力局三案共能归派 282 席。210 席的提示文字键唯一对应本体 5 种情形，态度及 `flag` 与存档的 `Attitude` 和 `CanNegotiate` 全部吻合。其余 72 席提示为空，`ifAllFieldsCopied` 只回答假定三项照抄配置时哪行吻合。空提示不能证明有承诺。切到新议程后仍可能保留上一案数据，未完成时不拿来比对。

末日派在后两案能核到的 50 席都对应中立替换中立，`CanNegotiate` 为真，面板却未必有条件可谈。两案的前后档都启用了反对票印记，匹配到的修正是 `[-200,200,-200]`，存档的 `AyeChance` 全是 0，50 票全反对。用 `{"scenario":"NONE","modifiers":["DA_NaysayerVoting_Imprint"]}` 可查到该印记也明列 `NONE`。它列出 26 个键，另 6 个无明文修正，无法认定它们回退到 `NONE`，也无法从三项权重直接换算票数。

`factionSeatScore` 对照三轴位置。三案里 88 个有派系且 `savedVoted` 为真的可核席次，监察员的席位分都等于 1 + 10 + 100，不羁者都等于 −1 − 10 − 100。首案另有 9 个有实投却未置位的派系席次，分数为零。这支持位置编码的解释，不能把分数当票数。

Windows 1.7.1（700526）的三案中，能核到个人投向的 282 票里，机会值 1 的 118 票全赞成，0 的 106 票全反对，0.5 的 58 票中 28 赞成、30 反对。「付费必需品」的机会值按 1、0.5、0 排列，分别为 40、16、44 席，与谈判后的预测条吻合。这些样本还不能确定游戏的抽签算法。

</details>

[↑ 问题索引](#queries) · [输入约定](#start) · [计算源码](run-ballot.mjs) · [English](RUNTIME.md#ballot)

<a id="district"></a>
## `district` · 区域技能为什么看得见却开不了？

先用假设条件查应急班次。读档时把 `$copy` 设为 1.7.1 本地副本，把 `4` 换为本局区号。先列技能，再把 `$ability` 换成该区实际持有的编号。

~~~powershell
node runtime.mjs $db district
'{"ability":"DA_EmergencyShifts_DistrictAbility","districtActive":true,"ongoing":[],"active":[],"policies":["DA_C1F_WorkerShifts_Centrist"]}' | node runtime.mjs $db district -
$districtId = 4
$district = py -3 -X utf8 -B ..\pilot\district_abilities.py $copy $districtId | ConvertFrom-Json -Depth 100
$district.components | Format-Table id,phaseName,visible,requirementsMet
$ability = 'DA_Crush_InProtest_StrengthTier1_DistrictAbility'
py -3 -X utf8 -B ..\pilot\district_abilities.py $copy $districtId $ability | node runtime.mjs $db district -
~~~

**先看 `observed` 和 `blocks`。** 不给技能名时，Python 列出该区持有的全部技能，含隐藏项。指定技能名或完整路径时给出该项的存档状态。只在技能属于该区且区号唯一时使用。启动受阻的组列在 `blocks`，沿 `failingRoots` 找到 `checks` 里同号的条件树。存档给出整组结果，树上各项的判断是推算。清单为空也要核对当前按钮、资源和阶段。

把 Pilot 同区同技能的读数作为 `observed` 时，当前阶段、`unlockFailures` 和 `costFailures` 也会列入启动障碍。

手填时 `active`、`ongoing` 是同区生效技能、进行中行动，`policies`、`outcomes`、`unlocks` 是现行政策、已有研究成果、已解锁项。数组按完整清单处理，缺信息就省略字段。`buildings` 例如 `[{"id":"DA_H_ResearchInstitute","active":true}]`。`statistics` 例如 `{"Squalor":4}`，仅比较码为 3 时按大于等于门槛试算。带额外标记的政策、解锁或研究条件保留待定。可用 `leaves` 按本资产的末级条件编号补充真或假。`null` 表示待定，`disagreements` 列出和存档不一致的组。

**显示和启动分开。** 1.7.1 的 245 项技能中，219 项写了显示条件（槽 13），188 项写了普通资格（12），9 项另有失败条件（20）。七份存档中，按技能句柄编号和所属组件逐条查回 5,712 条技能记录，三组共 17,136 份条件列表与包中对象名及顺序一致，含空表和重复状态。用 `matchesSavedRoots` 核对自己的存档。条件存放顺序不能证明程序最先报哪条失败。

**并存要分方向。** 上面的模拟里，区域运转、没有抗议，标准化轮班法仍会挡住应急班次。全天候轮班制、最大人员班次和全员就位与它双向排斥。火山夜两项措施检查应急班次，逆向没有同样的直接检查。`exclusionChecks` 只列普通资格下直接要求同区其他指定技能都没启动的组。`listedDistrictPaths` 只说明能力组关联，找不到关联的技能仍可能由扩展包另外加入。

**时间跟着当前阶段。** 生效中从 `activatedTicks` 算，冷却中才用 `finishedTicks`。89 项写了槽 9，31 项写了冷却候选槽 10，14 项同时写了两项。七档没有冷却中样本。捕获野生驯鹿（`DA_C1_FeedHerd_Ability`）文字说 10 周，两个槽却是 5 和 15 周，准确到账刻待实测。不能把两个时间相加当作到账时间。

<details>
<summary>实测例子 · 显示、资格和计时</summary>

第 171 周，4 区抗议正在进行，三种处理方法都可见，资格都没过。平定抗议缺“警卫执法”法律（组 28 → 条件 32），另有警卫资源槽，基础值 24。反过来，初步分诊普通资格通过，显示条件却被抗议挡住（条件 27）。停工建筑是否仍计入某项条件要逐项看，不能一概排除。

第 191 周，11 区未运转，按钮可见、资格不通过。18 区过度施肥正在生效，应急班次资格仍通过，随后在副本中成功启动。

7 区过度施肥上次从 215,740 到 266,140 刻，正好是槽 9 的 30 周。305,760 刻再次开启，旧结束刻还在。第 191 周的 320,880 刻，按本次起点推算还剩 21 周。

</details>

[↑ 问题索引](#queries) · [输入约定](#start) · [计算源码](run-district.mjs) · [English](RUNTIME.md#district)

<a id="unlocks"></a>
## `unlocks` · 哪个条件挡住了研究或法律分支？

第一行列出配置和任务。下例假设理想国已研究自调节泵，检查同一课题下的其他分支。

~~~powershell
node runtime.mjs $db unlocks
$u = '{"asset":"DA_GeneratorUpgradeLvl1ResearchTopic","sandbox":"DA_Unlocks_Extra_Config","state":{"DA_GeneratorUpgradeLvl1_Symbiosis":true,"DA_GeneratorUpgradeLvl1_Dominion":false}}' | node runtime.mjs $db unlocks - | ConvertFrom-Json -Depth 100
$u.families[0].branches | Select-Object asset,state,ifAllBaseLists
~~~

**油泵这一支算出 false。** 课题先查能量塔升级标记，油泵另有两组条件。第 2 组的两枚路线标记有一枚开启即可，第 1 组排除已经研究自调节泵的情况。自调节泵自己的条件仍成立，`state=true` 表示已经研究。通过检查不能证明可以重复研究。

**怎样代入本局。** `asset` 用完整资产路径或唯一短名。`state` 只用于没有附加模式或数量的普通引用，明确状态优先于可选的 `sandbox` 预设。建筑等带额外条件的，按 `checks` 输入该项的观察结果。用 `资产名#对象编号` 或 `完整路径#对象编号` 作键，填 `true` 或 `false`，优先于其他输入。

`affinity` 按轴给数值。没有附加比较码时，按大于等于门槛推算。`playthroughTags`、`scenarioTags` 分别给完整有效标签数组，含适用的父标签。`tools` 按标签填布尔值，带额外标记的工具条件也需用 `checks` 补充。

`lists` 保留原槽和子对象编号。组合码缺省或 0、1、2、3 分别推断为全部满足、任一满足、不能全部满足、一个都不能满足。`ifAllBaseLists` 假设上层和分支列出的条件都要通过。缺读数且其他条件不能决定结果，或没有列出条件时返回 `null`。`additions` 单列扩展包配置，不推断覆盖顺序。任务数值若来自变量，`defaults` 只列默认候选。

**新伦敦的石油目标是 75。** 换成 `{"asset":"BP_S1_OilAge"}`，看 `quests`。1.7.1 的任务对象 4 在偏移 398 调用资源目标，偏移 503 的整数常量是 75，和中英文目标一致。能量塔升级课题对象 2 的旧原文仍写 50。实际课题查的是标记。新伦敦流程在对象 59 偏移 38121 开启它，理想国配置列出应开启的 28 枚标记，含这一枚。教学脚本还在偏移 2733 和 7038 分别写入关和开。`writes` 列出写入位置，执行时机、本局状态仍需另查。

**同一项研究可以对应不同的政策效果。** 用 `{"asset":"DA_Alcohol_LawGroup","state":{"DA_ContributionPayersResearchTopic":true,"DA_Contributions_Outcome_Merit":true}}`。两条“酒类生产私有化”检查相同，直接修正都有约 0.075 的信任参数。沿 `fallbackFrom` 可追到一条消息的动作 1 指向替换版，它还带疾病参数 +4。两版分开看。1.7.1 里 45 项替换动作中，2 项来自消息本身，43 项来自具体选项，`links.slot` 从 0 数。

**基石不宜直接套 20 周冷却。** 在 `{"asset":"DA_IndebtedResearchTopic"}` 的条件 2 里看 `blueprint`。六个基石课题引用的同一个判断，其默认间隔为 33,600 刻（20 周）。但 1.7.1 的判断函数 4 中，末尾两个分支在偏移 418 和 442 都写入真，443 返回。这一函数没有更早的返回。这个判断本身不会拦下第二项基石，其他条件仍单独算。

[↑ 问题索引](#queries) · [输入约定](#start) · [计算源码](run-unlocks.mjs) · [English](RUNTIME.md#unlocks)

<a id="events"></a>
## `events` · 事件要过哪些门槛，倒计时取哪一支？

先用第一条列出可查的分支。以下为 1.7.1（700526）的配置和假设读数，含剧情剧透。

~~~powershell
node runtime.mjs $db events
'{"asset":"BP_TensionFail","playthroughTags":["StoryArc.Tag.LongerTensionFail"],"starts":{"11.3639":100},"week":105}' | node runtime.mjs $db events -
'{"asset":"BP_DLC1_PlagueTale_Quest","difficulty":2}' | node runtime.mjs $db events -
'{"asset":"BP_BurialsChaos_WarningGhost_Consequence","starts":{"30.0":23,"30.1":28,"trigger":20},"met":{"3":true,"6":true,"5":false},"week":47}' | node runtime.mjs $db events -
'{"asset":"DA_FactionWar_SecondSpread_Lens","met":{"50":false,"48":true,"41":true,"49":false}}' | node runtime.mjs $db events -
~~~

**先看哪一个计时器被赋值。** `calls` 里同一次调用的 `cases` 互斥。紧张危机的 `SetQuestDuration` 在本局标签匹配时取 120 周，不匹配时取 75 周。按第 100 周起算，第 105 周还剩 115 周或 70 周。成功后的 25 周免疫另计。没提供完整的有效标签就不填 `playthroughTags`，空数组表示明确没有。也可用 `select` 按调用的 `key` 指定假设分支，如 `{"11.3639":false}`，它优先于自动匹配。

**难度分叉有两次。** `difficulty` 取这次调用收到的难度码，0 至 3 依次对应 Citizen、Officer、Steward、Captain。瘟疫任务的 `8.9175` 等待分支按此顺序取 300、260、220、180 周。这里使用被引用的设置资产，它覆盖类默认的四个零。抗议和集会的失败计时另查 `BP_DLC1_PlagueProtest_SA` 与 `BP_DLC1_PlagueRally_SA`，两者各是 50、40、30、20 周。不能把等待和失败倒计时加成固定总时长。

**拆开看同一事件的门槛。** `conditions` 按原槽和组号分列。葬礼示例中，议会厅和政策分别假设从第 23 和 28 周开始持续满足，20 周和 30 周两组分别到第 43 和 58 周。槽 31 另有排除条件。若触发起点假设在第 20 周，`triggerTimes` 按近一层设置中的最短 30 周、最长 300 周，分别算到第 50 和 320 周。它们是不同的检查，无法据此排出弹窗日期。所有 `starts` 均假设中间不重置，给任务原生时长起算用 `quest`。负的 `weeksLeft` 表示已过假设期限。

**查某个选择。** `choices` 保留两组要求并单列整条消息。最后一例的选项 0 第二组里，48 和 41 同时满足就能使外层任选组成立。按钮是否显示、能否点击仍需看本局。`met` 按本资产的末级对象编号填真假，也可另加 `idx` 单查一项要求。未知返回 `null`。有明确分组的先算内层。对照同对象的提示，推断运算码缺省、1、2、3 分别为全满足、任一满足、不能全部满足、一个都不能满足，可查 `DA_S2_Mediate_Brokers_GA` 11、`DA_RecruitGuards_Prison_BuildingAbility` 16、`DA_ParliamentConfig` 10、`DA_EnforcePeace_InFactionWar_DistrictAbility` 12。无运算码的普通数组另列 `ifAll` 和 `ifAny` 两种假设。

对单一标签查询，`tags` 按条件编号给出完整有效标签，含适用的父标签。统计条件 `readings` 也按编号分别给值，仅对显式代码 3 试算“大于或等于”，依据是 `DA_Ability_RapidFiltration` 对象 24 的门槛提示。紧张的 95 和 80 两项另有字段差异，不能把同一个读数自动套给两者。

本版在任务、故事、场景脚本和游戏动作中读到 500 处调用参数，含 6 处直接分叉。不同调用可以被跳过或改写。比如 `BP_P3_ApocalypticWhiteout_ChallengeQuest_Child` 关联的计时器默认 80 周，另有调用向计时器传入白幕到达时间字段。`layers` 从本项排到父类。调度配置 `DA_StoryBeatConfig` 写有 2 周及四条通道引用。五条通道的同槽数值按剧情、即时、主、次、第三分别为 150、120、100、50、40。这些数值不足以确定排序方向、同刻裁决和计时重置规则。

[↑ 问题索引](#queries) · [输入约定](#start) · [计算源码](run-events.mjs) · [English](RUNTIME.md#events)

<a id="modifiers"></a>
## `modifiers` · 切换选项时，哪些效果会启用或清除？

按 `source` 和从 0 开始的 `slot` 查某个选项的开关。按 `modifier` 反查谁会改动这项效果。

~~~powershell
node runtime.mjs $db modifiers
'{"source":"DA_TheAlgorithm_ChangeFocus_ModalLens","slot":4}' | node runtime.mjs $db modifiers -
'{"modifier":"DA_GeneratorOff_Tension_PredefinedModifier"}' | node runtime.mjs $db modifiers -
~~~

**五选一。** 1.7.1 的五个选项都向同一组预设修正发出一次启用、四次关闭请求，每项启用对象不同。查询会标记 `complementary: true`。从 0 计数，选项 4 只开当前国家的研究项（原值 0.5），同时关掉全城范围的两项人口增长（+50、−50）、疾病（−30）和饥饿（−30）。这五个数字不可相加。删掉 `slot` 可看全部分支。五项都用组合代码 3 包住对自身的“是否生效”检查，推测用于避免重复选中。具体显示、禁用条件仍看面板。

**为什么有些关闭动作容易漏？** `records[].fields` 先查实例，再查类默认值。这里启用开关在类上写着真，实例的布尔零掩码会将它改为假。`instanceFlags` 另列实例上的标记。即使写着 `Can Stack`，该蓝图实际设置调用只传了上下文、国家、修正和开关，不能用这个标记算叠加层数。`position` 是动作在列表中的位置，`message-context` 是整条消息的上下文，不能一律算作所选项的额外效果。

**反查谁启停它。** 末行查询的主城紧张项经模板取得 +16。`BP_GeneratorOff_SA` 对象 12 中，偏移 1758 的生效检查为真时能走到 1845 的 `clearAll`，即清掉该修正的所有实例。另用 `{"source":"BP_S3_v2_RescueLostWagon_Quest"}`，同类检查后接的是 `set` 的假值，不能把二者一概当成清空。`source` 和 `modifier` 可用资产名或完整包路径，同名候选分开看。

**范围。** 本版含测试和调试内容，共读到 451 个调用位置，其中 279 个普通设置、149 个指定目标、12 个清空、11 个检查。90 个指定目标能沿 `target.getOwner` 追到组件。35 个调用能读到紧邻的真分支，4 个直接沿用生效检查（`guard.checkAt`）。`cases` 是按值分支，`fallback` 是未匹配项。局内变量、外层门槛、跨脚本先后仍需实测。

**没有数值也有区别。** `definitions` 保留整份资产里的修正、目标和效果，含未选分支。对 33 组原来缺数值的效果和目标，`payloads` 追到 32 个效果对象。22 个没有显式字段，6 个只写了标签，1 个只写了代码却指向两个目标（`{"source":"DA_TheGreatChain_Ability"}`），另 3 个只保留原始整数读法。缺项不补零，未命名的 `slot2` 也不当成叠加开关。

[↑ 问题索引](#queries) · [输入约定](#start) · [计算源码](run-modifiers.mjs) · [English](RUNTIME.md#modifiers)

<a id="scenario"></a>
## `scenario` · 开局用哪套难度和扩展规则？

先列场景和扩展的编号，再给预设和单独调整的难度。例子同时查抗议时长、瘟疫条件和小型煤矿储量。

~~~powershell
node runtime.mjs $db scenario
'{"scenario":"DA_SandboxScenario","preset":"Extreme","levels":{"Society":"Hard"},"dlc":["DA_C1_Spectrum_DLCItem"],"serenity":true,"size":2000,"contamination":0.85,"deposit":"DA_Deposit_Coal_Small"}' | node runtime.mjs $db scenario -
~~~

**先按类别选档。** 这个配置算例用首领预设，单独把社会调成执政官。四档依次为 `Moderate`、`Challenging`、`Hard`、`Extreme`。省略 `preset` 时只为 `levels` 点名的类别选档。可用 `Economy`、`Society`、`Frostland`、`Weather`。未选社会难度时，瘟疫表保留各档候选，`levelMatches:null` 表示未判明。看 `selected` 和 `layers` 的原始引用，S3 部分预设用通用类别键，实际等级却属于 S3，`keyMatches` 和 `levelListed` 分开显示。场景和关联等级出现同一标签时看 `sharedTags`。

**抗议。** 1.7.1 里，`ongoing` 下的 `DA_Protest` 有两份候选。社会 Hard 直接指向的表中，热忱引用 0 至 3 依次配 30、15、约 7.57、约 3.57 周，规模键 2000 配 4。难度配置槽 4 另列 30、20、10、5 周，规模键 2000 配 3。每周 1,680 刻。`neighbors` 只给相邻键。实际计时从何时开始、规模取哪一侧、比较码是否含等号和两表谁优先仍需对照本局。新伦敦 Extreme 直接引用名称带 Moderate 的抗议表，不能按文件名配对。

**扩展和守卫。** `packs[].routes` 保留场景直连和扩展内标签相符的路径，同一包只展开一次。`injections` 再按等级完整路径匹配。本例 `costs` 里，镇压抗议的一个技能按 24 × 1.25 算得 30，瘟疫隔离按 10 × 1.25 算得 12.5。这里只套一条守卫费用修正。看 `conditions` 中的 `Tales.Plague.ConditionsMet` 和本局按钮确认事件、可用性及取整。选入扩展只表示纳入查询。

**瘟疫。** `contamination` 也可写成 `{"population":1000,"vaccinated":200,"contaminated":600,"contaminatedWorkforce":80}`。用两批染疫人数之和除以总人口减已接种人数，680 ÷ 800 得 85%。`plague.source` 对应蓝图的 `IsConditionFulfilled` 把比例和阈值分别乘 100 后取整，再比较整数。区间根据成对阈值推断，边界两侧都保留。Hard 的 85% 在 `plague.candidates` 同时对应 12 和 8 周，原表两行的阈值都是 75% 和 100%。60% 则没有对应行。把社会改为 Extreme，60% 对应 8 周。缺行、重叠和表中先后都不足以推断游戏怎样裁决。

**还没选社会难度时。** 从上例同时删掉 `preset` 和 `levels`，其余输入不变。85% 时可查到 16、12、12、8、4 周五条候选，两个 12 周来自不同社会档。按 `level` 看各自来源，不能只按周数合并。指定 `Society` 为 `Hard` 后剩 12 和 8 周，指定 `Extreme` 后只剩 4 周。

**平静模式和矿量。** 本例 `"serenity":true` 展开经济档的平静条件组。小型煤矿的 `slot4` 为 600000，常规修正约 −20%，条件组约 +20%。`deposit.hypotheses` 分别试算单条、相加和连乘，约为 480000 或 720000、600000、576000。要核对覆盖关系，可在相同地图、相同矿种、相同难度下只切换平静模式，对比未开采且无其他修正时的同单位读数。把读数填入 `observedDeposit`，会列出按最接近整数比较的全部吻合项。600000 同时符合原值和相加，单凭这一项分不清。

[↑ 问题索引](#queries) · [输入约定](#start) · [计算源码](run-scenario.mjs) · [English](RUNTIME.md#scenario)

<a id="logistics"></a>
## `logistics` · 运输哪一程超限，探索还差几队？

空输入列出本地线路、月台效率档、地区和单次调货量。下面的数字是用 Windows 1.7.1（700526）键鼠面板规则算的示例，供需、行程和效果由调用者提供。

~~~powershell
node runtime.mjs $db logistics
@'
{
  "route":[{"line":"DA_ConnectionLvl2","sections":9},{"line":"DA_ConnectionLvl1","sections":1}],
  "transfer":{
    "food":{"slider":-1,"available":300,"initial":0},
    "oil":{"slider":1,"available":160,"initial":0},
    "coal":{"slider":0.5,"available":160,"initial":200}
  },
  "stockpile":{"sending":5000,"receiving":15000,"storage":20000},
  "expedition":{"difficulty":"DA_TerritoryDifficulty_2Hard","idle":22,"approachTicks":3360,"exploreTicks":33600,"guidance":2,"modifier":0}
}
'@ | node runtime.mjs $db logistics -
~~~

- `route` 按同一条通路的施工单分项算，分别占 10 队。9 段缆车加 1 段小径，全程运力按每方向 250 算。全缆车才计入 `dock` 中用 `asset` 和 `efficiency` 选定的一座月台。有并行线路或多座月台时，用面板读数 `"limits":{"toCity":600,"toColony":600}` 覆盖推算。
- 每种资源一行。滑块 `slider` 负值运向殖民地，正值运向主城。满刻度取打开面板时的原定量 `initial` 与受线路限制的可供量 `available` 中较大者。上例运出 250 粮、运回 160 油加 100 煤，回程超 10，`withinCapacity=false`。同方向点“尝试满足需求”时，可用 `"meet":{"direction":"toCity","need":90,"already":30}` 替换 `slider`，填当前缺口和已设净运入量。运力检查通过也要看实际供货。
- 一次性调货看 `stockpile`。发货端恰有 5,000，接收端库存 15,000、仓容 20,000，两个门槛都过。按钮在收货端。
- 高风险地区基础 25 队，空闲 22 队还差 3 队。可传 `panelTeams` 覆盖基础队数。面板总时长按接近加探索算，上例 22 周，每周 1,680 刻。若进入危险分支，主城有两个“老兵指导”区、伤亡总修正为 0 时，抽取端点对应缺勤 112、168。死亡分支还需填每人口点人数 `populationPerPoint`。分支顺序不代表命中优先级。
- 公式按 `WBP_ResourceTransferPanel`、`WBP_ResourcesTransferLayout`、`WBP_UnexploredTerritoryPanel` 和探索伤亡蓝图追踪。程序不自行判定通路、启用效果、远行速度或最终伤亡。

[↑ 问题索引](#queries) · [输入约定](#start) · [计算源码](run-logistics.mjs) · [English](RUNTIME.md#logistics)
