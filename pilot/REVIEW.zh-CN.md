# 暂停、换对话和复盘

[English](REVIEW.md) · [操作指南](README.zh-CN.md) · [安装与恢复](SETUP.zh-CN.md)

以下命令从仓库根目录用 PowerShell 7 运行。运行目录、报告和存档只留在本机。手里只有存档副本，直接看[离线读档](#离线读档)。`handoff.py` 和 `checkpoint.py` 只读本地文件，不连接游戏。

**从起档独立接手**　只给 `checkpoint.py` 传本局起始副本。先后对比用自己接手后留下的档。另一个市长的运行目录、决定和后续结果留到赛后。若是接续同一局未结束的操作，照下一节核实已经生效的动作和未决输入，保留本局承诺和期限。

## 游戏还开着，换一个 AI 对话

1. 先约好谁操作。旧对话停止发新计划。若计划仍在执行，用 `py -3 -B .\pilot\cli.py stop` 请求中断。**停指令后游戏时间仍可能前进。** 用 `py -3 -B .\pilot\cli.py result $jobId` 查原计划的结果，核实最后一次输入和待处理请求。
2. 游戏已经稳定进城、服务仍连接，且玩家同意暂停交接时，执行下面两条命令。第一条请求游戏暂停并停止接收普通操作，第二条查看本局记录。看返回的时钟有没有 `UserPaused`，再确认画面确实暂停。弹窗挡住暂停时保留弹窗，照实说明时钟状态。超时也要回看。

~~~powershell
'{"op":"owner_pause","reason":"Change conversation","impact":"Hold orders"}' | py -3 -B .\pilot\cli.py run
py -3 -B .\pilot\handoff.py $env:PILOT_HOME
~~~

3. 保持服务连接，旧对话不再操作。给新对话仓库和运行目录的位置、玩家目标和限制、最后核实的动作和任务编号、尚未确定的结果、有效承诺及期限。接手者可自行决定下一步。玩家要听建议时单列，别混入待执行的操作。例如下面这段，另附本局路径和目标。

> 请读 Pilot 操作指南，对这个运行目录执行 handoff.py。核对时钟、弹窗、最后一次输入和未决请求。告诉我哪些操作已经暂停、哪些结果还不确定。等我交回控制权再操作。

4. 新对话在自己的终端把 `$env:PILOT_HOME` 设为**同一个运行目录**，再执行一次 `handoff.py`。核对服务上次报到距今多久（`service.ageSeconds`）、执行中和排队的计划（`current`、`queued`）、等待回执的读写（`inflight`）、停止标记（`stopRequested`）及暂停记录（`pauseRecord`）。长任务执行中服务也可能暂时不报到。失联时先查服务，不同时开两个服务，不删文件强行清除待处理请求。服务或游戏已关时按[恢复说明](SETUP.zh-CN.md)处理。
5. 服务已连接、没有悬而未决的写入、玩家已交还控制权，再读实时的时钟和弹窗。下面第二条只适用于已核实上面的交接暂停，解除操作限制并**保持时钟原状**。修复或初始暂停要按记录选 `repair` 或 `initial`，说明实际解决了什么。换对话本身不代表可以恢复操作。

~~~powershell
'[{"op":"read","name":"time"},{"op":"alerts"}]' | py -3 -B .\pilot\cli.py run
'{"op":"resume","kind":"owner","resolution":"Control returned and queue reviewed","play":false}' | py -3 -B .\pilot\cli.py run
~~~

再看返回的时钟、未处理面板和最新的选项、价格。手动暂停下要继续下单，在**同一条新计划**开头写 `pause`。准备让时间继续走时单独发 `play`。自动暂停则看当前弹窗，别直接重发旧计划。游戏已退出时，按[移除与恢复](SETUP.zh-CN.md)保留最后的存档副本，另开运行目录加载副本。重新读取局面，不沿用旧对象编号、任务编号或事件序号。

## 看懂交接报告

~~~powershell
$h = py -3 -B .\pilot\handoff.py $env:PILOT_HOME | ConvertFrom-Json -Depth 100
$h.service
$h.inflight
$h.focus
$jobId = $h.focus.lastNonClockInputJob
if ($jobId) { py -3 -B .\pilot\handoff.py $env:PILOT_HOME --job $jobId }
# 另有已核对过槽位的存档副本时
py -3 -B .\pilot\handoff.py $env:PILOT_HOME --save "$saveCopy"
~~~

- 先看 `service.state`。`active` 表示距上次报到不足 8 秒。达到 8 秒时，Windows 上服务锁仍被占用为 `delayed`，锁已释放为 `stopped`，无法判定为 `unknown`。缺 `service` 表示没有报到记录。`delayed` 时先查 `current`、`inflight` 和 `cli.py result $jobId`，不要另开服务。
- `inflight.status` 可能是等待回执（`awaiting-receipt`）、过期未发送（`not-dispatched`）、收到成功回执（`dispatched`）或需核查（`check`）。在任务结果或 `jobs` 中按请求编号核对迟到的 `lateReceipt`。回执只对应一次请求，不能证明整步生效，已停的计划不会因此继续。
- `focus` 给出任务编号，详情在 `jobs`。一起看最近任务、最近一次非时钟操作所在的任务和最近一次发生过输入又中断的任务。后来的成功读取可能盖住之前的失败。旧的中断是否已解决，看后续证据。加 `--job` 可看该计划和每次输入、回执。迟到的写入回执另在 `lastLateWrite`，按请求编号核对。
- `checked` 列出通过程序检查的步骤。`checkEffectAt` 从 0 起算，指出哪一步还要核实效果。`unattempted` 列出尚未尝试的步骤。按钮收到点击后，结果检查仍可能失败。再花资源、投票或做选择前，亲自核对队列、库存、现行法案或弹窗。找不到结果（`resultFound:false`）时往下看[中断核对](#中断核对)。
- `lastObserved` 是带时间的观察。没有可读存档时 `saved` 为 null。`observedMinusSavedTicks` 只做时钟相减。两边各有一座同类型城市时，`candidateDifferences` 按［存档值，观察值］列出人口、空闲劳力、库存和部分需求中两边都有读数且不同的项。**城型和时钟都不能证明是同一条进度。** 先核对槽位和本局。计划还在运行时各文件可能相差一次更新，等它停稳重读。
- 分开看顶层 `issues`、`saved.issues` 和 `lastObserved.errors`。缺操作记录、缺观察、记录行破损或指定存档读不出时，仍给可读部分并返回退出码 1。缺的部分写未知。

## 离线读档

按游戏里实际选择的槽位和保存确认，核对本局新建或改动的 `.sav`。恢复原存档目录后，取移除命令给出的 `results` 中本局保留的副本。同步可能改变文件时间。若多个候选档对不上，分开报告。把 `$saveCopy` 设成单份副本的路径，再运行下面的命令。只需 Python 标准库。

~~~powershell
$s = py -3 -B .\pilot\checkpoint.py "$saveCopy" | ConvertFrom-Json -Depth 100
$s | Select-Object version, startup, type, week, ticks, key, requiredDlcIds, issues
$s.cities | ConvertTo-Json -Depth 8
$s.activeQuestIds
$s.researchInProgress
$s.unfinishedBuildings
$s.deathEventLog.byWeek | Format-Table week,entries,count
$s.specialCauseDeaths
~~~

- `key` 是压缩正文的短标识，与显示名无关。先看版本、开局配置、存档类型、周次、游戏刻度和缺项。每周 1,680 刻，每天 240 刻。暂停时仍可花资源，同一时刻也可能有不同进度。`enabledDlc` 和 `requiredDlcIds` 分别是存档头写明的启用和所需扩展包 ID。列表缺失或读不出时要求未知，兼容性还要看本机安装和游戏读档界面。
- `cityKey` 只在单份存档内识别城市。按城核对人口和群体、闲置劳力、库存、需求、温度等级、五大问题和紧张度的现值、目标值。`needBalance` 只在两项都有数时用满足量减需求量，负数表示当时有缺口。总供暖和住房数字无法说明每片居民区是否暖和。
- `TargetDemand` 为 `{}` 表示存档写了零项。缺整张表会进 `issues`。即使目标需求显示零，库存消耗和居民需求仍可能大于零。推算还能撑几天，要看实际库存变化和结算间隔。
- `activeQuestIds` 来自活动列表和任务实例的对应关系，`researchInProgress` 是当前研究及能找到的进度。`constructionInProgress` 列出识别到的在建项目，单城清单另有按类型统计的 `unfinishedDistricts` 和 `unfinishedBuildings`。空列表、缺值和未解析编号都不足以排除工作仍在进行。
- 单档的 `deathEventLog` 汇总该档保留的所有死亡记录。`events` 逐条列出刻度、周次和人数，同刻同人数的记录也分别保留。`byWeek` 按周汇总条数和人数。另看 `specialCauseDeaths` 里的特定死因计数。空表表示没有列出项目，不能据此认定各项都是零。死因表没有标出对应的事件，不能把数字加到日志里，也不能据此认定某一周的死因。
- 读取器支持 PC 1.5.0、1.5.1、1.7.0、1.7.1。已读过这四版的单城理想国副本和 1.7.0 的特斯拉剧情副本。较早样本缺可识别的死亡事件记录。空聚落和多城仍待验证。

## 离线对比两份存档

按实际游玩先后传入两份副本，无需运行目录。

~~~powershell
$pair = py -3 -B .\pilot\checkpoint.py "$earlier" "$later" | ConvertFrom-Json -Depth 100
$pair.before, $pair.after
$pair.status
$pair.versionWarning
$pair.skipped
$pair.changes | ConvertTo-Json -Depth 8
$pair.changes.communityActions | Group-Object action,community | Select-Object Count,Name
$pair.changes.votingHistory | Format-Table ticks,policy,passed,aye,nay,other
$v = $pair.changes.latestVote
$v | Select-Object ticks,policy,passed,aye,nay,other,status,unknown,unassigned,reason
$v.byCommunity | Format-Table community,aye,nay,other,unknown
$d = $pair.changes.deathEventLog
$d | Select-Object afterTicks,throughTicks,entries,sumCounts,firstTicks,lastTicks,atStartTick
$d.byWeek | Format-Table week,entries,count
$d.events | Format-Table week,ticks,count
~~~

先看 `status`。`compared` 表示本局 ID 相同、游戏刻度递增，`elapsedTicks` 为相隔刻度。`sameTick` 仅按传入顺序列差异。本局 ID 缺失或不同、正文重复或时间倒退时只给原因和两端摘要。

两份存档要么版本相同，要么按 **1.7.0 → 1.7.1** 的顺序传入。后一种已用单城理想国旧档加载后继续游玩、再保存的副本核对。跨版本时看 `versionWarning` 和 `skipped`，只比较两边能对应的读数。加载和更新本身也可能改变数值，不能把所有差异都归因于玩家操作。其余两份都能读出的跨版本组合返回 `differentVersion`。

读旧档会保留本局 ID。两端能读出的社群行动、投票和死亡记录，早档都要与晚档开头吻合。冲突、缩短、后来多出发生在早档之前的事件都会返回 `historyMismatch`，由 `history` 指出冲突项，不列差异。读档分支和记录截短都可能造成这种情况。记录吻合也排除不了分支，尤其要看 `skipped` 和两端的 `issues`。查完整清单请分别读单档。

**谁投了赞成票？** 分开记录配置里的倾向、谈判面板的预测和实际票数。若要复盘，尽量暂停在投票前另存一份，在表决结束后立即另存第二份。用两份副本对比。只要有新增投票，`changes.latestVote` 就列出最后一案。其余各案的总票数在 `changes.votingHistory`。

要核对**谈判态度、赞成概率和实际投票**，在同一对副本上运行 `py -3 -B .\pilot\checkpoint.py "$earlier" "$later" --ballot`，再按[议会核算](../catalog/RUNTIME.zh-CN.md#ballot)对照本局的政策、承诺和派别条件。新一轮还没表决时，代表身上可能留着上一案的记录。

要直接看议案和各派的游戏名称，可用与这局版本对应的 [Catalog 速查库](../catalog/README.zh-CN.md)。建库时选 `zh-CN`，把返回的 `$facts` 路径传给 `--facts`，在仓库根目录运行。

~~~powershell
$pair = py -3 -B .\pilot\checkpoint.py "$earlier" "$later" --facts "$facts" | ConvertFrom-Json -Depth 100
$v = $pair.changes.latestVote
$v | Select-Object policyName,policy,passed,aye,nay,other,status,unknown,unassigned,reason
$v.byCommunity | Format-Table communityName,aye,nay,other,unknown,community
~~~

单档和双档都能加 `--facts`。`votingHistory` 也会补 `policyName`，`communityActions` 会补 `communityName`。只按类别和 ID 精确匹配，找不到唯一有效名称就只留 ID。名称取自库，票数仍以存档为准。

- `byCommunity` 按社群或派别的资产名列出已确认的赞成、反对和其他票。`complete` 表示每票都有归属。`partial` 时各行只是已知票数。`unavailable` 只读总数和 `reason`。
- 表决时刻的早档可以帮助认出后来被替换的代表。各行 `unknown` 表示知道属于哪一派、投向却不明的票。全案 `unknown` 已含这些票，还可能包括派别也不明的票。`unassigned` 是这批票按投向的合计。不要重复相加，也不要把未知当成弃权。
- 读取器核对晚档的表决结束标记、议程和票数，只使用代表保留下来的投票结果。整场记录能与各项总数对齐时，个别代表的 `Voted` 标记可能仍未置位。记录不齐时只取有此标记的明确投票。投票后才生成的代表不计，不按倾向或现有席位补票。

**本段死亡看 `changes.deathEventLog`。** 只统计早档刻度之后、晚档刻度以内的新增记录。恰好与早档同刻的新条目另列在 `atStartTick`。`entries` 为记录条数，有记录时 `sumCounts` 是所记人数之和，`firstTicks` 和 `lastTicks` 是首末记录的时刻。两档同刻或任一端读不出日志时跳过此项。

**虚构示例。** 第 30 周和第 40 周的存档都保留着同样两条记录，合计 12 人。两档之间只能说“没有新增死亡记录”，不能断言无人死亡。第 50 周的存档又多了两条，第 43 周记了 3 人，第 46 周记了 4 人。复盘第 40 到 50 周时，填新增 2 条、合计 7 人。终档合计的 19 人里有 12 人早已记过。

| 字段 | 能看出什么 |
| --- | --- |
| `finishedDistricts`、`finishedBuildings` | 单城已完工的街区和建筑数量，含初始对象和升级版本。升级可能一项减一项增，是否运转需另查人手和产量。 |
| `unfinishedDistricts`、`unfinishedBuildings` | 按类型统计在建数量。减少可能是完工，也可能是撤销。 |
| `activeQuestIds`、`currentChallenges` | 新增和消失的任务、挑战，保留重复次数。消失不代表成功。 |
| `activePolicies`、`votingHistory` | 玩家当前法律选项、晚档多出的投票及票数。按记录的 `passed` 判断是否通过。`other` 为第三项计数。提案失败后可能再次投票。 |
| `communityActions` | 新增的社群行动、时刻和能识别的社群。重复请求分次计。筹款请求无法证明到账数额。 |
| `researchedOutcomes` | 已研究成果的增减，也可能是场景给予。进行中的研究另看两端。 |
| `territoryStates`、`outpostConnections` | 区域探索状态和前哨连接类型的数量。可能开局已探明，连通也不保证开工或货物到账。 |
| `city` | 同城型、单城的对应字段，多数按［早档，晚档］列值。某项只有一边有值时跳过。判定原因还需查中间事件。 |

在本机 [Catalog](../catalog/README.zh-CN.md) 中按资产名找译名和规则，先确认游戏版本一致。

## 中断核对

关掉服务后仍可用同一运行目录查本局。把 `$jobId` 换成要查的编号。

~~~powershell
py -3 -B .\pilot\cli.py status --short --sections hud quests wilds
$last = py -3 -B .\pilot\cli.py status --full | ConvertFrom-Json -Depth 100
$last | Select-Object seq,observed,errors,current,inflight,interrupted,lastDisplay,firstPositiveDisplay,lastSource,firstPositiveSource
$last.data.world.time
$last.data.world.hud
$last.data.politics.council
$plan = py -3 -B .\pilot\cli.py result $jobId | ConvertFrom-Json -Depth 100
$plan | Select-Object ok,step,error,unresolved,pending,lateReceipt
$plan.done | Select-Object op,elapsed
Get-Content -LiteralPath "$env:PILOT_HOME/journal.jsonl" | Select-String -SimpleMatch $jobId
~~~

1. 一次 `pace.py` 调用可能产生多个任务，包括查选项、执行计划、单独暂停和最后读时钟。按 `jobs` 顺序看。客户端提前退出时在本局 `journal.jsonl` 里找 `begin`。每个 `step` 从 0 编号，可能包含多次 `action` 和 `receipt`。通过程序检查才有 `observed`，实际证据在 `done[index].result`。各项 `elapsed` 都从计划开始计时。
2. 中断时 `pending` 第一项可能已经生效。检查 `unresolved` 的操作名、参数、状态和说明。`dispatched` 表示收到了成功回执。结果缺失时对照 `current.json`、`interrupted-*.json`、`unstarted-*.json`、`inflight.json` 和匹配的 `late` 回执。玩家可能在两次采样之间手动操作，不能重放结果未知的输入。
3. 确认操作后的局面。按钮触发、面板消失、法案生效是不同证据。线路要查实际连接和到货，工程要查完工和产量，议会要查休会阶段、议程和承诺。等待期间的自动降速可能留下按钮回执，另看 `automatic-slowdown` 和下次时钟读数。
4. `observed` 分栏记录采样时间，离线时 `ageSeconds` 包括关机后经过的时间。用本局上次的序号执行 `cli.py status --since N`，对照 `changes.jsonl`、仍活跃的提示和各栏错误。查死亡时分别看 `death-hud.jsonl`、首次显示正数、首次读到计数来源和最后显示值。说明可见性、统计区间、观察空白和两端存档的 `deathEventLog`。动画跳出的中间值不能累加，隐藏数值不能充当玩家看到的数值，没读到死亡记录也不能断言零死亡。

## 给玩家的复盘

先说选定的存档记录到哪、有没有实际加载成功，再说最后观察到哪、两者间缺什么证据。列出最后一个确认生效的动作、还没核实的结果和回来先查的事。解释成败时把当时可见的读数、当时的判断和事后推测分开。下次由接手的 AI 结合玩家目标、眼前的选项和实际剩余时间重新决定打法。

**给玩家的复盘示例（虚构）**

> 我已在游戏里载入第 52 周的存档，当时研究还在进行。上次一直玩到第 54 周，画面上已经显示研究完成，但之后没再存档。接手时请从第 52 周的研究进度算起。

首版实测过从接力副本另开支线、换 AI 对话和再次保存。**赛后再读**[两座城的原局对照](../lab/compare.md)，支线和原局分开看。
