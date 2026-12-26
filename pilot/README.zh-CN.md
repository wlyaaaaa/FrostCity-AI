# FrostCity Pilot 操作指南

[English](README.md) · [安装、保护存档和恢复](SETUP.zh-CN.md) · [接续与复盘](REVIEW.zh-CN.md)

Pilot 让本机 AI 读取《冰汽时代 2》的当前画面和城市信息，按玩家能用的操作下达指令。玩法、预测和取舍留给玩家或 AI。面向 Windows PC 理想国建设者。项目起于 1.7.0，本次实测版本为 `1.7.1 - 700526`。

**独立执政**　按本局目标选操作即可。示例里的参数只演示用法。遇到 `info`、`act`、`urgent`，把它们当作工具的提醒级别。它们会影响等待和中断，不能代表游戏规定的轻重缓急。查看弹窗选项用 `hint:true`，得到的是游戏预览。自己判断是否行动、选哪一项。

| 要办的事 | 入口 |
|---|---|
| 游戏不开，先看能做什么 | `py -3 -B cli.py ops` 列出操作，`py -3 -B cli.py ops research` 按操作或模块名过滤，`py -3 -B cli.py ops read` 列出能读的数据 |
| 从主菜单开玩 | [连上游戏](#连上游戏)，再选[新建城市](#新建城市)或[载入副本](#载入副本) |
| 城市已经开着 | [接手已载入的城市](#接手已载入的城市) |
| 从第 151 周接力到第 201 周 | [分段推进、留档和交接](#第-151-周到第-201-周) |
| 处理眼前的选择 | [读局面和弹窗](#读局面和弹窗)、[暂停与时间](#暂停与时间)、[常用操作](#常用操作) |
| 要中断、超时或换 AI | [中断和交接](#中断和交接) |

以下命令都在仓库的 `pilot` 目录运行，示例用 PowerShell 7.3 以上版本，采用默认参数传递方式。旧版可把 JSON 保存为 UTF-8 文件，传给 `cli.py run 文件路径`，也可将 UTF-8 输入通过管道交给 `cli.py run -`。未过滤的 `ops` 里第一个参数 `p` 由服务提供，JSON 里省略。示例里的地块、区域编号、标签和引用都要换成当前局面中看到的值。

## 连上游戏

1. 游戏关闭时按[安装指南](SETUP.zh-CN.md)准备新的运行目录。接手存档就用 `--load` 指向副本。所有进程使用同一个 `$env:PILOT_HOME`。同一个运行目录只玩同一局。
2. 按安装指南启动游戏，保持窗口未最小化，先设好尺寸和界面缩放。等运行目录中的 `bridge.log` 出现 `Pilot ready`。在单独进程启动下列服务，每局只开一个。已有服务直接用。默认在菜单等候，若希望紧急变化时尝试把运行中的时钟降到一档，可加 `--slow-on-alert`。

```powershell
py -3 -B cli.py serve
```

3. 在另一个终端用同一个运行目录先读画面。本地服务可能比游戏先就绪。首次菜单探测最多等 105 秒。用返回的 `job` 替换下面的 `ID`，`pending:true` 时继续查原任务。

```powershell
py -3 -B cli.py status --short
py -3 -B cli.py run '{"op":"ui","labels":true}' --wait 0
py -3 -B cli.py result ID
```

看到“按任意键继续”或主菜单、确认玩家没有操作游戏，再启用虚拟鼠标。若先发了无参数的 `vmouse`，它也会先探测画面。探测达到 8 秒就取消这次激活。若报 `Bridge timeout`，先查[任务结果和迟到回执](#中断和交接)。

```powershell
py -3 -B cli.py run '{"op":"read","name":"vmouse"}'
```

看 `done[0].result`。虽然沿用 `read` 这个名字，`vmouse` 会启用游戏进程内的虚拟鼠标。核对 `state:"on"`、游戏视口内的像素坐标和 `window`。玩家切到其他应用后，再读一次应见 `background`，游戏在前时是 `foreground`。传 `x,y` 可移动虚拟指针。先确认玩家能自由用鼠标，再继续。窗口最小化、输入没反应或桌面指针受影响时，停单查原因。别切回前台、发送全局按键或改用桌面鼠标补点。避免两边同时操作游戏。

若画面已提示按键继续加载，只发一次 `{"op":"continue_load"}`，看 `closed` 和下一屏。进入城市的载入页只向游戏窗口发送空格。三秒后仍是同一可继续的画面时，程序才会补一次，记在 `receipt.retry`。进入城市后空格会影响时钟，结果不明先看 `ui`。

### 扩展包欢迎页

1.7.1（700526）主菜单可能连续弹出扩展包介绍。每次先看当前页，确认是 `WBP_MenuWelcomeModal_C` 欢迎页，且只有一个可用的 `ConfirmButton` 显示“我知道了”，再把这一页的 `guard` 填入点击命令。

```powershell
py -3 -B cli.py run '{"op":"ui","where":{}}'
py -3 -B cli.py run '{"op":"click","where":{"name":"ConfirmButton","guard":"<当前校验值>"},"gone":{"name":"ConfirmButton"}}'
```

每点一次都用第一条命令重读页面。实机遇到过三页，按钮路径相同，校验值不同。别预先连点三次。超时先看是否已经换页。遇到选项、购买或覆盖确认要停下来单独处理。

## 新建城市

确认主菜单有 `UtopiaBuilderButton`。逐页选择时，先把下列占位符替换为所选社群和难度，按本局决定填入故事和模式开关。**每条命令执行后先核对结果。** 省略参数会采用工具默认值，可能与本局意图不同。

```powershell
py -3 -B cli.py run '{"op":"opening","communities":["<社群一>","<社群二>","<社群三>"],"difficulty":"<难度>"}'
```

- 社群按钮可从 `Symbiosis`、`Dominion`、`Solidarity`、`Competition`、`Change`、`Tradition` 中选三个不同且可用的。指定起始派系时传 `faction`，包含 `row`（1 到 4）、`side`（`Left` 或 `Right`）和界面原文 `name`。
- 难度支持 `Easy`、`Normal`、`Hard`、`Extreme`。工具默认最高难度、全部五个故事，开启特斯拉（`tesla`）和火山天气（`volcanic`），关闭生存者（`survivor`）与宁静模式（`serenity`）。各开关填 `true` 或 `false`。指定部分故事可传从 0 开始的 `stories` 编号数组。即使只选部分故事，当前工具也要先识别五个故事位。核对扩展包和锁定情况。
- 返回的 `maps` 列出当前可见的地图卡。核对 `selected`、`available`、`locked` 和 `paywalled`。若要转动地图栏，可给 `scroll` 传未居中地图卡的 `where.path`，再用 `{"op":"opening_next"}` 重读。

首次进入社区、地图或挑战页若出现遮挡，草稿仍在同一个服务里。先用 `{"op":"ui","where":{},"labels":true}` 看前台内容。仅在确认是“新内容”说明、唯一可选项是“明白了”时，使用该按钮的路径和校验值单击。遇到授权、购买、覆盖或多选确认，另行判断。

```powershell
py -3 -B cli.py run '{"op":"click","where":{"path":"<明白了按钮路径>","guard":"<本次校验值>"},"gone":{"class":"WBP_ConfirmationModal_C"}}'
```

重读 `ui`，确认遮挡已消失、当前页面未变。若停在社区页，确认社区和起始派系仍是 0/3、0/1。发 `{"op":"opening_next"}` 继续原草稿，不重发 `opening`。地图和雄心仍按所在页分别指定。

将当前游戏显示的地图标题原样传入。地图居中不代表选中。没有摘要时，Pilot 通过地图卡上 `MapSelectCheckButton` 的可见 `CheckImage` 确认选中。

```powershell
py -3 -B cli.py run '{"op":"opening_next","map_name":"<地图标题>"}'
```

看返回的 `ambition`。用 `{"op":"opening_next","next_ambition":true}` 每次向右翻一个雄心，选好后填回原文。

```powershell
py -3 -B cli.py run '{"op":"opening_next","ambition":"<理想标题>"}'
```

核对 `settings`。若 `review:"summary"`，对照右侧摘要。若 `review:"per-page"`，当前布局没有摘要，故事、社区、起始派系和地图来自前几页的回读。挑战页通过难度按钮的唯一高亮、四个开关和雄心选择器的 `EntryNameText` 核对。若中途有人手动改过前页，不要沿用旧结果。确认要建城，再在同一服务中执行下列命令。

```powershell
py -3 -B cli.py run '{"op":"start_city","load_timeout":300}' --wait 0
```

`--wait 0` 只让命令行立即返回。任务仍为 `pending` 时用 `py -3 -B cli.py result ID` 查回执，不要重复开始。`load_timeout` 默认等 300 秒，载入页一就绪就继续。分步开局时传给 `start_city`，一次开局时传给带 `start:true` 的 `opening`。

若回执显示等候超时，服务仍在 `loading`，先读 `{"op":"ui","where":{}}`。载入页上等到 `KBM_PressText` 有提示且 `ContinueBackgroundButton` 可用，才单发 `{"op":"continue_load"}`，此前只重读界面。若已到开场白，直接核对内容和唯一的 `SmallOpenTextButton_widget`，用新 `guard` 执行 `click`，带 `"gone":{"name":"ChoristerMessageContentText"}`。等周数和城市界面可见再 `attach`。

1.7.1（700526）实测中，逐页看完三页扩展欢迎提示，在小屏幕上关闭首次新内容说明后，`opening_next` 接上了原草稿。逐页核对社区、地图、雄心和挑战设置后，`start_city` 只点了一次开始。加载超过 100 秒，玩家按回执继续后成功进城。调整到 300 秒后只回放了实机界面数据，未重新实机开局。

若一开始就知道地图和理想的准确标题，可在 `opening` 同时传 `map_name`、`ambition`，直接到核对页。再加 `start:true` 会立即开始。可选的 `story_names` 用于交叉核对开场故事名称。没指定 `guidance` 时引导问题留在屏幕上，读 `pending` 和 `alerts` 后自己选。

若途中停下，先看当前 `ui`、任务结果和服务模式。草稿和确认页只在同一服务进程有效，别重放整组开局命令。返回 `mode:"city"` 就可以直接读局面。

若手动开始后开场白 `ChoristerMessageContentText` 已出现，服务仍是 `menu`，确认没有玩家接管、手动暂停或未决操作后，单发 `{"op":"resume","kind":"owner","resolution":"已核对手动开局后的开场白","play":true}`。这个分支只切到 `loading`。确认返回 `resumed:false`，核对开场内容和唯一的 `SmallOpenTextButton_widget` 后，用新 `guard` 点它，带 `"gone":{"name":"ChoristerMessageContentText"}`。等周数和城市界面可见再 `attach`。若服务已关闭且城市已载入，可用 `py -3 -B cli.py serve --city` 接手，先读 `alerts`。

## 载入副本

安装前先用 [checkpoint](REVIEW.zh-CN.md) 读取指定副本，记下版本和周数。到主菜单后用 `{"op":"ui","where":{}}` 查 `GameInfoVersionText` 里的游戏版本和 `SaveDataText` 里的存档信息。核对版本兼容、周数一致、只有指定副本，才能点“继续”。摘要不够就打开存档列表。信息对不上或无法确定是哪份存档时停下。

查看列表时，对当前 `LoadGameButton` 用 `click`，传 `gone:{"name":"UtopiaBuilderButton"}`。查看各槽位。若 `LoadButton` 尚未启用，给 `click` 传已核对的 `WBP_SaveLoadSlot_New_C_…` 槽位的当前路径和校验值，另带 `full:true` 和 `expect:{"name":"LoadButton","enabled":true}`。重新读取并核对选中的槽位。把最终“继续”或“读取”按钮的 `path` 和 `guard` 一起填入。

```powershell
py -3 -B cli.py run '{"op":"load_copy","path":"<当前按钮路径>","guard":"<当前按钮校验值>"}' --wait 0
```

`load_copy` 检查运行目录对应的存档标记、唯一副本和文件哈希，只点一次已核对的可用按钮。除名字含 Continue 或 Load 的按钮外，也识别 1.7.1（700526）中实际拼成 `ContiuneButton` 的“继续”。它会停在加载画面、弹窗或城市界面。用 `result ID` 和 `ui` 核对下一屏，出现可继续加载提示再用 `continue_load`。若按钮无法识别、另有存档或出现冲突，先看游戏内的读取界面。文件校验只能确认副本，进城后还得核对游戏实际读了哪座城。

## 接手已载入的城市

用 `py -3 -B cli.py status --short` 看 `service.mode`。已是 `city` 就直接读局面。服务仍在 `loading` 或 `menu` 时，等载入任务结束、开场文字和淡入淡出消失、周数稳定显示，再执行一次下列命令。

```powershell
py -3 -B cli.py run '{"op":"attach"}'
```

如果游戏已装好本次模组、城市已经稳定载入、服务尚未启动，可直接运行 `py -3 -B cli.py serve --city`。没部署过的游戏要先按安装指南关闭并准备。核对城市、周数、人口、任务和时钟，和预期不符就停。交给玩家保存、切换存档或退出前，[趁服务还在运行时释放虚拟鼠标](#玩家手动保存接管或退出)。结局卸载城市时可能出现 `city-detached`，服务回到菜单模式，此前的快照仅供复盘。

## 第 151 周到第 201 周

1. 按[安装指南](SETUP.zh-CN.md)隔离存档，[连上游戏](#连上游戏)并[载入副本](#载入副本)，[进城接管](#接手已载入的城市)。先看[时钟和弹窗](#读局面和弹窗)及[资源](#预算供暖和伤亡)。处理最前面的事件，按城市需要下单，核对结果。
2. 这次练习按游戏显示的周数计。在第 161、171、181、191 周各[新建存档](#ai-继续后台操作)。进入第 201 周就请求暂停并保存终局。提前下台则记录实际周数、画面给出的原因和最后存档。
3. `at` 填下一次要停的**绝对周数**，可填小数。若要求从眼下再走满 50 周，给起始 `clock.ticks` 加 84,000，再除以 1,680 得到 `at`。例如从 151.5 周起算，走满 50 周是 201.5 周。

`pace.py` 的 `goal` 和 `hours` 只算时间预算，默认第 500 周和 5 小时，不能用作本局截止条件。限时接力时，可传本局的目标周、限时小时数和实际开始时刻 `start`（Unix 秒）。换运行目录仍沿用原起点。预算不会自动停表。

下例适用于**由你操作、只剩 `UserPaused` 且没有停单或遮挡**时。若时钟已在走，删去 `"plan":[{"op":"play"}],`。目标必须在未来。

```powershell
'{"plan":[{"op":"play"}],"at":161,"seconds":60,"severity":"act","hold":true}' | py -3 -B .\pace.py $env:PILOT_HOME
```

- 提醒、弹窗或超时都可能提前结束等待。每段都核对[时钟和暂停原因](#暂停与时间)，按当前情况处理。若还没到，仍用原目标。到点后核对实际停下和存档的周数、刻数，晚到照实记。中间档存好后退出菜单，重读时钟再开下一段。
- 换对话按[交接步骤](REVIEW.zh-CN.md#游戏还开着换一个-ai-对话)保留服务，附上下一目标和已核实的存档。结束本局才[退出游戏](#从后台退出游戏)并[还原](SETUP.zh-CN.md)。

## 读局面和弹窗

```powershell
'{}' | py -3 -B .\pace.py $env:PILOT_HOME
py -3 -B cli.py status --short --sections hud energy quests
py -3 -B cli.py run '{"op":"alerts"}'
```

- `pace.py` 会向服务查询，读 `clock.ticks`、`paused`、`reasons` 和 `alerts`。下一次请求带上同局上次的 `seq`，例如 `{"since":42,"menu":true}`，可取两次调用之间的变化、已消失的通知和可见面板。只看当前画面容易漏掉一闪而过的事件。遇到 `issue` 时检查记录是否完整。
- `digest.py` 只列事实。以下命令沿用本局的 `PILOT_HOME`。要输出 JSON，把 `--json` 放在子命令前，例如 `py -3 -B digest.py --json city`。给 `city`、`catalog ideas` 或 `catalog laws` 加 `--facts <速查库>` 可补充名称，研究目录还可显示基础价目。
  - `py -3 -B digest.py city --since 42` 从快照读取信任、社群关系、主塔磨损、电网负载、天气、各区空槽与效率、温度与磨损、承诺、霜地探险和前哨，以及指定序号后的死因等变化。只有 `city` 接受 `--live`，用来先向本局服务刷新快照。
  - `py -3 -B digest.py map --cluster 6 --unfrozen --no-deposit` 从本局服务查矿藏、已有区和候选空地。加 `--path-to <格号>` 查从无冰边缘出发的最短破霜距离和每批最多 8 格的路径。离线时用 `--cells-file <地图文件>` 代替本局服务。
  - `py -3 -B digest.py catalog ideas` 从本局服务查研究。查法律或霜地时，把 `ideas` 换成 `laws` 或 `wilds`。三者都能用 `--match` 筛选，只有研究和法律按 `--category` 筛选。
- `cli.py status` 读本地快照，服务忙时也能查。按 `ageSeconds` 分别判断各部分新旧，留意 `errors`、`current` 和 `inflight`。短版若有 `changesOmitted`，先用同一序号执行 `status --since 42` 看全再更新进度。`status --full` 给底层记录。城市模式下 `cli.py run '{"op":"status"}'` 才会要求重新采样。
- 同时有多个弹窗时，找 `front:true`、`choices[].coveredBy`、`enabled`。一次处理最前面的一层，再读新的 `alerts`。看不清谁在前面就先查 `ui`。倒计时、警告、图标和实际发生的事件分开记录，提醒里没有成立日期就不推算成立日期。
- `choicesPending:true` 表示阻挡操作的弹窗里没读到任何选项，`closeOnlyVisible:true` 表示只看见关闭按钮。两者都不能预测后面会不会出现其他选项。再读一次 `alerts`，核对正文、前后层、可用状态和最新 ID。有些预兆可能始终只有关闭键。若判断应收起提示，选未被遮挡且可用的 `role:"close"`。有 `UserPaused` 时发 `[{"op":"pause"},{"op":"choose","id":"<事件 ID>","choice":"<关闭按钮 ID>"}]`，只有自动暂停时单发 `choose`。随后查下一屏和时钟。收起提示不代表事件已解决。
- 用 `{"op":"choose","id":"<当前事件 ID>","choice":"<当前选项 ID>","hint":true}` 查预览。核对代价、经济条目与说明后，去掉 `hint` 才会选择。工具按实际按钮决定点击或长按。只有 `pace.py` 能用 `summary` 或 `id` 配合精确 `label` 解析已打开的选择。新弹窗下一次单独处理。
- `deathReports` 保留采到的死亡提示、周数、地点和明确显示的原因。若 `cause` 为空，先看原文，只有数字时原因未知。查 `{"op":"read","name":"casualties"}` 中的 `observations`，可见的死因提示框会单列 `deathBreakdown`。计数器统计期、动画中的数字、伤病、人口变化和通知可能重叠，不相加。计数器隐藏或没有采到通知，不能证明零死亡。

### 暂停与时间

`stop` 只中断命令。要让游戏时间停下，用 `pause`。已经是事件或建造自动暂停时，先查 `pauseReasons`，直接处理事件或查看预览。手动暂停 `UserPaused` 时，在同一组操作前放 `pause`，工具会核对原来的时间和暂停原因。下例只观察并保持暂停。

```powershell
py -3 -B cli.py run '[{"op":"pause"},{"op":"budget"},{"op":"read","name":"time"}]'
```

省略 `play` 就保持暂停。手动暂停时，每一组建造、点击或选择都要以 `pause` 开头。只读时钟、画面或弹窗直接读。若有[停单或交接](#中断和交接)，先按记录单独 `resume`，带 `play:false`。只剩手动暂停且面板都已处理时，用 `{"op":"play"}` 恢复原速度。正在走时可用 `speed` 设 `level` 为 1 到 3。核对时钟确实前进。一周 1,680 刻，一天 240 刻。等待和中断都可能让时间继续推进。

```powershell
'{"at":120.25,"seconds":55,"severity":"act","hold":true}' | py -3 -B .\pace.py $env:PILOT_HOME
```

上例从走时中开始。`at` 配 `hold:true` 会在游戏里检查时钟，达到目标、出现指定级别的信号或等满 `seconds` 时，若时间仍在走，就尝试点一次暂停。保持服务和客户端运行。从手动暂停起步时，按[接力示例](#第-151-周到第-201-周)把不带参数的 `{"op":"play"}` 放在 `plan` 最后。它会并入定时暂停，`done` 里这一步显示为 `pause`。

- `stopReason` 为 `target` 时 `watchPassed:true`。`signal`、`timeout`、`paused` 分别表示出现信号、等候到期、发现时钟已停。即使 `ok:false`，游戏也可能已经暂停或越过目标。当 `hold:true` 因自动存档（`SavingGame`）等原因提前失败返回、且此时没有阻挡弹窗时，`pace.py` 会短暂等待自动存档结束并在时钟仍在走时补发一次安全暂停（返回 `pause:"safety-paused"`，仍保持 `ok:false`）。没有新时钟先按[中断和交接](#中断和交接)查回执。
- `heartbeat` 表示游戏读不到有效的服务心跳，定时暂停已中断。若服务仍在线且时钟在走，它会尝试一次普通暂停。即使停住，pace 仍报 `ok:false`。若服务已经退出，游戏可能继续走时。先查实际时钟。
- 关闭事件可能立即恢复走时。把普通弹窗的单击 `choose` 放在 `plan` 最后，配上 `at` 和 `hold:true`。游戏在点选的同一帧就开始检查停点，回读选项时也能暂停。选择回执里的 `receipt.weekStart` 表示计时已开始。长按、指定后续文字或需要先核对条件时仍分步执行。若见 `checkTimedPause:true`，先查时钟和弹窗，选择和暂停都有可能已经生效，别重发。临近目标周尽早降速，暂停仍可能晚几刻。
- `reachedNow` 看回读时是否达到目标。`stoppedTicks` 记首次确认暂停的刻数，`inTargetWeek` 只看周数，和 `targetTicks` 比才知道相差几刻。定时暂停成功还需本次发出暂停、到达目标且未越周，最终 `clock.ticks` 与停表刻数相同、`clock.paused` 为真且 `clock.reasons` 含 `UserPaused`。
- 不加 `hold` 时 `at` 只追加 `watch`。需等条件满足才操作时，在同一组命令中先放 `watch`，指定 `when` 和 `seconds`。仅观察可用 `until`。紧急程度从低到高为 `info`、`act`、`urgent`，定时暂停默认 `urgent`。

也可直接用 `py -3 -B cli.py run '{"op":"pause","targetTicks":270480,"seconds":60,"severity":"act","play":true}' --wait 0`，再查 `result ID`。这是从手动暂停起步、目标第 161 周的同一操作，必须是计划最后一步。走时中省略 `play`。核对最后一步的 `result.reason` 和 `result.clock`，任务完成也可能是遇到提示或超时。两种入口只发一种。

每步可用 `_if` 和 `_expect` 指定前后条件数组。例子 `{"path":"time.gameTimeTicks","is":"<=","value":1680}` 默认读 `world`，后置条件可指定 `"read":"$result"` 检查本步结果。`_byTicks` 限制最晚输入时刻。后置条件失败时，操作仍可能已经生效。

## 常用操作

`cli.py run` 接受单步或数组。需要在一次请求里发命令并读回时钟、弹窗和指定结果，可用 `pace.py`。下例只读政治面板，并展示第零步结果里的议会和承诺。

```powershell
'{"plan":[{"op":"read","name":"politics"}],"show":["0.council","0.promises"],"menu":true}' | py -3 -B .\pace.py $env:PILOT_HOME
```

| 要做什么 | 先看什么，再用哪些操作 |
|---|---|
| 城市、人口、资源 | [world.py](world.py) 中的 `budget`，以及 `read` 的 `world`、`cities`、`time`、`casualties`、`construction` |
| 看按钮或操作当前页面 | [surface.py](surface.py) 的 `ui`、`click`、`hold`、`select`、`slide`、`scroll`、`tooltip` |
| 读事件和处理选择 | [decisions.py](decisions.py) 的 `alerts`、`choose`，每次都用当前事件和选项的 ID |
| 估算补给是否赶得上 | [orders.py](orders.py) 的 `supply` |
| 视角、快捷键 | [controls.py](controls.py) 的 `bindings`、`navigate`、`camera`、`frame`、`focus_district`、`mark_landmark`、`recall_landmark` |
| 人手和生产 | [districts.py](districts.py) 的 `district`、`close_district`、`workforce`、`fuel`、`production`、`district_enabled`、`district_power`、`ability` |
| 破霜、建设、扩建 | `frost`、`build_menu`、`build_choice`、`paint`、`build_confirm`、`build_cancel`、`build_status`、`place_building`、`district_expand` |
| 发电和供暖 | [energy.py](energy.py) 的 `energy`、`power_path`、`heatmap`、`auto_heat`、`overdrive`、`grid_open`、`grid_line`、`grid_confirm`、`grid_undo`、`grid_exit`、`mast_preview`、`mast_finish`、`upgrade_grid` |
| 社群、研究、议会 | [politics.py](politics.py) 的 `politics`、`political_open`、`political_step`、`community_action`、`research_start`、`council_card`、`council_vote` |
| 霜地、探索、运输 | [wilds.py](wilds.py) 的 `frostland`、`wilds`、`focus_wild`、`close_wild`、`expedition`、`outpost`、`trail_plan`、`trail_start`、`trail_preview`、`trail_quote`、`trail_confirm`、`trail_discard`、`trail_cancel`、`transfer_view`、`transfer_open`、`transfer_edit`、`transfer`、`trade_action` |

### 找候选和看界面

```powershell
py -3 -B cli.py run '{"op":"options","kind":"cells","around":[34],"rings":1}'
py -3 -B cli.py run '{"op":"options","kind":"ideas","detail":true}'
py -3 -B cli.py run '{"op":"options","kind":"territories","match":{"possibleResources":"CoresResource"}}'
py -3 -B cli.py run '{"op":"options","kind":"sites","match":{"built":true}}'
```

`options` 用 `offset`、`limit` 分页，`text` 找文字，`match` 精确匹配字段或列表成员，`detail:true` 保留完整条目。地块编号只在当前城市有效。`nb` 是紧邻地块，`adjacent` 是相邻区域，`rings` 按相邻步数算。边缘的 `outside:true` 地块也可能有资源。

`ui` 里 `where` 可按 `name`、`class`、`path`、`guard` 精确匹配，`within` 限定路径片段，`caption` 查后代文字。传空对象 `where:{}` 看全部可见行。`candidate` 还要由游戏确认。操作时用当前唯一的按钮和校验值，避免使用仅对这次快照有效的数字 ID。`click` 或 `hold` 还需要一个原先不存在、操作后应出现的 `expect`，或原先存在、操作后应消失的 `gone`。标签可能已选中时用 `select` 配 `ensure:true`。只有显示 `requiresHold` 时才长按。原始按键事件只能采用该行给出的 `boundEvent`。

### 预算、供暖和伤亡

简报和交接摘要的 `resources` 也列出 `limits`（库存上限）和 `coverageBasis`（还能撑多久的估算依据）。计算开工日能攒多少，记得扣掉装不下的部分。缺少结算周期、只能按样本估计时，在复盘中说明。

- `budget` 对照选中城市的需求、实际满足量和库存。资源的 `stock`、`change`、`periodDays`、`supply`、`demand`、`stockpileDemand` 口径不同。检查对应需求的 `required`、`fulfilled`、`balance`，库存和变化都为零仍可能短缺。对照 `sampleTicks` 和 `sampleDelta` 看实际变化。
- `housing.homelessPeople` 按人计，`shelterUnits` 按住房需求单位计。`ifOneStops` 只推演一座大区停止运作的后果，估算依据缺失看 `capacityIssue`。食物里的 `gapWeekRange` 估算何时不够用，`nextBuild` 指最快的在建项目，未必产粮。实际缺口看 `unmetNow`。
- `{"op":"supply","resource":"<资源 ID>","job":"<在建项目引用>"}` 把所选城市的预计补给与首次可能出现的缺口比较。`margin` 是自定的提前量，默认 0，240 刻为一天。用 `world.resources[].stock` 里的资源 ID。`job` 与预计到达时刻 `arrive` 二选一，后者按绝对游戏刻数填。其他城市要传组件引用 `city`。同城同资源的新估计会替换旧值，余量为负表示可能赶不上。实际生产或送达后用同一资源和城市加 `clear:true` 清除。此操作只记录估算。
- `energy` 加 `allCities:true` 查其他可见城市。核对 `heat.residential` 的居民人数和实际热度。热度 0 表示未启用，1 到 3 有严重暴露风险，5 到 6 较暖。热度 4 本身只触发 `info` 提醒，不随适应性基石改变。另查 `heat.adaptationStatus`、实际居住状况、无家可归人口、户外天气和工作区。总供热量不能证明每个住宅都暖。
- 计数器变化保存在 `death-hud.jsonl`。区分 `firstPositiveDisplay` 的实际显示和 `firstPositiveSource` 的计数来源。先核对统计期，不能把动画过程逐次相加。天气预测与风险提醒只用于判断何时再看一次。

### 建设和调度

1. 用 `read` 读 `districts` 获取当前编号。用 `district` 配 `i` 打开具体区域，核对生产、技能和可用控件。`workforce.level` 可传整数刻度或 `"max"` 表示滑条尽头。当前人力、产品或配置已符合时可返回 `unchanged:true`。停工原因和实际产量另查。
2. `frost` 给 `cells` 先看破霜预览。核对标记数量、暖券（`heatstamps`）、劳动力和地形修正后，用同一组 `cells` 传 `submit:true` 即可直接确认当前预览（换地块或放弃请先 `build_cancel`）。建设用 `build_menu` 选 `district`、`hub` 或 `building`，再给 `build_choice` 传可见 `caption` 和 `design`；目标卡片不在当前建筑或枢纽分类页签时，可同时传界面分类标题 `category` 切换页签。
3. 查 `player_build_state`。若 `oneClick:true`，给 `paint` 一个锚点格，游戏可能自动圈出多格，核价后再用 `submit:true`。普通多格区域先用 `paint` 标全，再将同一组地块和设计给 `build_confirm`。建筑先用 `place_building` 看 `freeSlots`、`jobs` 和 `preview`。放弃未付款预览用 `build_cancel`（若扩建预览期间 `Escape` 被屏蔽，会自动改走右键退出；也可退出满损重建工具 `PXDistrictRebuildingInputTool` 或关闭已打开但尚未选卡的建造菜单）。
4. `build_status`、施工队列、区域和后续产量分别核对。若目标在边缘，可用 `frame` 给 `cells` 或世界坐标 `points` 调整镜头。即使镜头操作超时，画面也可能已移动，先重读再决定下一步。

**建筑预览为空不代表免费。** `preview:[]` 只说明没抓到鼠标旁的文字。`place_building` 解析不出价格时返回 `observedCost:null` 和 `priceWarning`，`pace.py` 按步骤列在 `priceWarnings`。读到部分费用时也只列出识别到的项目。先看当前建筑卡片或悬停提示，核对预算。`submit:true` 即使没读到价格也可能直接扣费。提交后看 `accountBefore`、`account`、新增施工任务或已建建筑。

### 区域技能有没有生效

先看 `district` 和技能按钮的提示，核对产量、信任、伤亡等影响和代价。用当前区号替换示例里的 11，填入所选技能的 ID。`{"op":"ability","i":11,"ability":"<技能 ID>","active":true}` 使用技能，`"active":false` 只适用于可关闭的技能。普通区域技能按钮会完整按下、松开和点击一次，随后核对同区同一技能的 `active`。按钮已勾但技能仍空闲时，别再按，先看 `unresolved.ability`、弹窗和该区实际产出。

保持区域面板打开，读 `{"op":"read","name":"abilities","buttons":true}`，对照按钮勾选 `buttonChecked`、实际开关 `active` 和阶段 `phaseName`。未开启时，`unlockFailures`、`costFailures` 分别列出游戏提示的资格和费用问题。缺字段表示没读到，空列表也不能证明技能已生效。

### 接线后有没有实际供电

`{"op":"district_enabled","i":14,"enabled":false}` 停用整个区域，`{"op":"district_power","i":14,"enabled":true}` 打开该区的电气化开关。两者在状态已符合或读不清时都会停下，不重复按。查看开关、停工原因和实际产出。升级电杆或支柱用 `{"op":"upgrade_grid","i":9,"ability":"<当前面板上的技能 ID>"}`。`started:true` 只说明施工开始，完成后再查 `energy` 里的等级和容量。

先读 `energy.grid.nodes`。用 `grid_open` 的 `source` 和 `toward` 查可选杆位。可达范围是估计，逐段预览。用 `mast_preview` 检查造价和负载，再把返回的 `ticket` 各字段原样交给 `mast_finish`，另带 `confirm:true` 建造或 `false` 放弃。中断后先查 `energy.grid.pending` 和 `electric_tool`，临时杆可能还没有正式编号。

两端都已有节点时，给 `grid_line` 传区域编号 `source`、`target`，`connected:true` 表示连接，`false` 表示断开。界面不是简体中文时，`prompt` 要用实际悬停文字。预览已经会改变连接读数。核对 `previewLoads` 后才用同样参数执行 `grid_confirm`，或用双方编号执行 `grid_undo`。无待处理预览时才用 `grid_exit`。

```powershell
py -3 -B cli.py run '{"op":"power_path","source":9,"target":0}'
```

在当前城市查看实际两端。`preview:true` 时仍在预览。正式接线后检查 `observedPath`、`sameNetwork`、各节点的 `underConstruction`、`deactivationReasons`、`broken` 和 `connections[].load`。没读到路线时先看 `incomplete` 和错误。核对相应子网的 `TotalChargeSupply`、`GeneratorDemand`、`ChargeBalance`、储电量及变化。让时间在有需求时前进，再查发电机出力、目标区域的运行面板和供暖。图上有路、全城有结余都不能单独证明用电端已获供电。没有需求时负载也可能为零。

### 研究和议会

- 从 `options` 的 `ideas` 取得同一项的 `topic`、`community`、`outcome`。简略列表只含可选项目，缺项时用 `detail:true`。1.7.0 用 `radical` 看主题标记，`radicalIdea` 缺失不能当成否。用 `political_open` 打开 `research`，再用 `political_step` 查看具体题目和价格。发起人以开始按钮为准，不能凭头像位置猜。
- 确认要花费后，给 `research_start` 传上述三个标识。已在正确项目页就省略 `tabs`，否则给当前界面的页签名称、类目映射，或直接传 `"tabs":"auto"` 自动在可见页签中查找该课题（注意 1.7 中 `TechnologyResearchSubCategory` 对应界面“资源”、`EconomyResearchSubCategory` 对应“城市”）。核对 `selected`、`started` 和完成后的 `researched`，研究空闲也可能是取消。研究完成后还要看议案和强制投票期限。
- 打开理想国树可用 `political_open` 传 `"section":"utopia"`；解锁节点后 `UnlockButon` 会保持显示并变灰，核对对应派系的 `utopia.availablePoints`，关闭理想国面板可用 `IA_ExitUtopiaFactionPanel`（默认 `U`）。
- `politics` 查 `council.phaseName`、`agenda`、`forced`、`hasVoted` 和承诺，休会期才看 `minTicksToNextSession`。用 `laws:true` 查看法律的 `options`、`unlocked` 和 `active`。议程空闲时给 `council_card` 传拟议的 `policy` 和界面分类标题 `category`（也可传 `"auto"` 自动扫描可见页签，兼容常规法律与统治系宪章法 `WBP_CharterLawSelectionModal_C`，后者返回 `charter:true`），核对 `proposal` 和 `panel.council.vote`。展开卡片和提出议案分开操作。
- 用 `political_step` 给可见按钮传 `where` 和页面变化条件，提案时加 `proposing:true`。谈判时核对社群、意愿、双方勾选的条款和新承诺，预测票数和各组席位有重叠。用 `council_vote` 传政策 `agenda` 和所属法律 `law`。默认保留结果页，加 `finish:true` 会继续（结果页已出现时，即使投票动画期间到达了新提醒，也会以续步方式点闭结果页并一并返回新变化）。核对 `currentPolicy`、`newlyInForce` 和承诺，不能只看结果页关闭。
- **谁支持，谁反对？** 打开谈判名单时，记下 `panel.council.vote.negotiations` 各组的名称、席位、态度与谈判意愿。另记谈判前后 `for`、`undecided`、`against` 和 `required`。愿意谈判的代表也可能投反对票。要核对各派实投，保留投票前后的存档副本，尽量在代表更替前[比较存档](REVIEW.zh-CN.md)。把换来的承诺和兑现期限一并带给接手者。
- 如果已经看见投票结果，票就投过了。即使 `hasVoted:false` 或 `finish:true` 在暂停时中断，也别重新投票。先读结果页的票数和通过情况。页面还开着时，只点一次可用的“明白了”，再核对现行政策。
- `community_action` 可用 `browse:true` 打开相应社群查找具体行动。先看 `possible`、`cooldownEndTicks` 和代价。基石、解锁和结局用当前按钮要求的手势，超时先看是否已进入新阶段。

### 霜地和运输

用 `frostland` 的 `enter:true` 进入，`false` 返回。`wilds` 查地点，用新鲜的 `ref` 交给 `focus_wild` 打开面板（若目标超出安全视口边距会自动调用 `frame` 居中，若已打开普通地区/前哨选定面板会先通过 `close_wild` 关闭，但绝不关闭剧情抉择弹窗）。核对选中地点、天气、预计时间和可用队伍。派遣与召回用 `expedition`。单独关闭普通霜地选定面板用 `close_wild`。挖掘报告用 `alerts` 和 `choose` 逐页读，挖掘队与探索队分开核对。

白幕过境时分开看当地天气、探索进度和前哨运转。当地转晴不能证明已能出发。`explored:false`、`inProgress:false` 且 `progress` 大于零，表示探索未完成且已停止。若决定继续，按现场按钮核对能否重新派队。前哨可能自动复工，另查实际产量和连接。

1. `trail_plan` 传站点引用，核对 `exits` 里可用的出口。用 `trail_preview` 传 `ref` 和出口引用 `start`。从站点向城市画时加 `fromSite:true`；从城市向站点画（`fromSite:false`）时，工具在 1.7.1 会先 `trail_start` 打开小径工具再核验出口，出口不可用会自动 `trail_discard`。地块编号不能充当出口引用。
2. 看 `trail_tool` 接受了哪几段，没画完也可能已有价格。核对 `trail_quote` 的 `order.ends`、`order.trail.marker`、时间、资源和队伍数。只想接到中间节点时，明确传目标坐标 `junction`。要放弃用 `trail_discard`。
3. 在同一服务进程里把核过的 `order` 原样交给 `trail_confirm` 付款。核对施工起终点、`joinedAtEnd`、建成后的 `connected`、`networkCity` 和实际资源变化。中断后先查已有线路，别重复付钱。运输还要核对起止城市、数量和实际到账。

## 中断和交接

```powershell
py -3 -B cli.py stop
py -3 -B cli.py status --short
py -3 -B cli.py result ID
py -3 -B handoff.py $env:PILOT_HOME
```

- `stop` 中断命令，游戏可能仍在走。要同时请求手动暂停并停单，用 `{"op":"owner_pause"}`。自动暂停或遮挡可能让暂停请求失败。未完成的长按会尝试释放，效果另查。交给玩家操作时，按下文顺序释放虚拟鼠标。
- 看 `status --short` 或待定任务的 `result ID`。`service.state` 为 `active` 表示近 8 秒有报到，`delayed` 表示报到延迟但仍占用服务锁，`stopped` 表示锁已释放，`unknown` 表示无法判断。没有 `service` 就先核对目录和服务进程。服务有报到也可能还在等游戏。
- `inflight.status` 为 `awaiting-receipt` 时继续等回执。`not-dispatched` 表示确认未发出，`dispatched` 表示收到了成功回执，`check` 表示仍需核实。迟到回执见 `result ID` 的 `lateReceipt`。这只说明单次请求的状态，原任务仍停在出错处，先核对画面和实际效果。
- `pace.py` 没给出新时钟时，先用上面的本地命令查结果。待服务在线、`current` 和 `inflight` 为空且未决操作已核实，再用 `py -3 -B cli.py run '[{"op":"read","name":"time"},{"op":"alerts"}]'` 读现场。若时间还在走、仍要停且没有停单或遮挡，单发 `{"op":"pause"}` 并重读时钟。
- `--wait 0` 立即返回任务号。等待客户端超时后，服务仍可能继续执行。查 `result ID`，待定时看 `pending:true`。命令数组若 `preflight:true`，整组都没执行。其他错误看 `done`、`step`、`unresolved` 和 `pending` 数组，第一项可能已经生效。服务重启后 `state:"unstarted"` 表示未启动，`"interrupted"` 表示途中中断，需查记录和现状。
- `pace.py` 的 `jobs` 可能包含选择前查询、真正下单、暂停和事后观察。检查 `pendingJob`、`planOK`、`done`、`stoppedOp`、`unattempted` 和 `issue`。`show` 查不到字段也可能使最后的 `ok` 为假。先查城市、弹窗、资源、施工和对应任务回执，结果不明的动作不重发。
- 影响施工、供电、研究等操作的读数会在结束时更新。看 `refresh.observed` 里各部分的最近采样时间和 `refresh.errors`。即使指令已提交，后续施工、产出和法律生效仍需另查。
- 普通步骤失败无需 `resume`。若 `status` 中 `interrupted:true`，确认交还控制后单独发 `{"op":"resume","kind":"owner","resolution":"已核对现场并交还控制","play":false}`，不操作时钟、不重放旧动作。查看返回的 `blockers`，再核对界面和时钟。`handoff.kind` 或 `break.json` 若记录 `initial` 或 `repair`，用对应 `kind`。普通 `manual` 可以用 `owner`。
- `resume` 省略 `play` 参数时默认是 `true`，可能重新启动手动暂停的时钟。菜单下可能返回 `canStart` 或 `next`。暂停叠加弹窗时，可能返回 `panelPending`、`closePaths`。只处理当前选择、用 `leave_panel` 和准确的 `path` 关闭已核对的面板，或放弃已核对的预览。处理完再看时钟，单独决定是否恢复走时。
- 重启服务不会自动撤销停单。查看 `inflight.json`、`journal.jsonl` 和 `late` 回执。未决动作缺回执时，先核对现场，别删请求文件继续。换 AI 时按[接续与复盘](REVIEW.zh-CN.md)对照存档、最后的观察和待确认的变化。

### 同一次部署中重载 Lua

只在同一次部署中恢复 Lua 时使用。先停单，确认没有未决请求、回执或手势，再执行 `py -3 -B cli.py close` 并等服务退出。游戏保持运行，创建空标记文件让恢复模组重启已部署的脚本。

```powershell
New-Item -ItemType File -Path (Join-Path $env:PILOT_HOME 'reload')
Get-Content -LiteralPath (Join-Path $env:PILOT_HOME 'bridge.log') -Tail 10
```

等标记消失且日志出现**新的** `Pilot ready`，用同一运行目录重新连接。核对画面和停单状态后再继续。重载不能更换 DLL、安装编辑过的源码或处理未决输入。要更新脚本，先按下文退出和移除，再用新的空运行目录部署。

## 保存与恢复

复盘时按游玩顺序把两份副本交给 [checkpoint.py](REVIEW.zh-CN.md#离线对比两份存档)。`changes.deathEventLog` 中的 `byWeek` 逐周列出新增死亡记录条数 `entries` 和人数 `count`，有记录时外层 `sumCounts` 是本段所记人数之和。没有记录不能证明零死亡。

### AI 继续后台操作

**优先尝试新建槽位并导出副本。** 保持服务处于 `city`、虚拟鼠标开启。先回到城市主画面，处理挡路的弹窗，结束预览，关掉菜单。时钟要只剩 `UserPaused`。若仍在走，单发 `{"op":"pause"}` 并核对时钟。确保上一单已结束。普通 `manual` 暂停可以直接保存，有停单或 `initial`、`owner`、`repair` 记录则先按[交接说明](#中断和交接)核实并用 `play:false` 交回控制权。

把 `$saveCopy` 设为**已有外部文件夹下尚不存在的 `.sav` 文件路径**，每次换新文件名。避开游戏、存档、仓库、运行和保管目录。沿用 `$env:PILOT_HOME`，或加 `--home` 指向本局运行目录。

```powershell
py -3 -B .\save.py "$saveCopy"
```

工具用游戏内的 Esc 绑定打开菜单，尝试新建存档，沿用输入框原值（若“新存档”确认框弹出后短暂处于 `choicesPending`，会自动等待选项填齐后再确认）。只有未展开的待办图标时也可以尝试，能否保存看游戏菜单里的按钮。若弹窗挡住城市，先处理弹窗。工具只识别简体中文或英文的“新存档”确认框。它会复制新增文件并读回，无需再复制。

- `verified:true` 表示副本与新槽文件一致，手动档类型、周数、刻数、城市类型和人口通过核对。看 `copy`、`saved` 和 `saved.issues`。`ok:true` 还表示已回到相同刻数的手动暂停城市。中间档可继续操作，结束时[另行退出游戏](#从后台退出游戏)。
- 若 `ok:false`，先看 `stage`、`error`、`newFiles` 和 `copy`。有 `job` 就查 `py -3 -B cli.py result ID`。即使核对失败也可能已保存或复制，先查画面和文件，别再按保存。只需处理未完成的步骤。

### 逐步保存或核对进度

AI 仍在后台操作时，**保持虚拟鼠标开启**。别假定游戏已自动保存。先确认城市界面没有遮挡，查 `{"op":"bindings","action":"IA_PausePanel"}` 和时钟。菜单已打开就直接读页面。若绑定可用，下例先请求手动暂停，再通过游戏当前绑定打开菜单。

```powershell
py -3 -B cli.py run '[{"op":"pause"},{"op":"navigate","action":"IA_PausePanel","key":"Escape","expect":{"name":"WBP_PauseMenuPanel"}}]'
py -3 -B cli.py run '{"op":"ui","labels":true}'
```

按实际绑定填键名。即使超时或未确认按键已释放，也先看菜单和时钟，不重按。`WBP_PauseMenuPanel_C` 和 `UserPaused` 可以同时存在。仍有 `UserPaused` 时，每组点击或选择都以 `pause` 开头。仅有菜单自动暂停时省略这一步。不向桌面发送按键。

选新槽位前，先记下 `$env:PILOT_HOME\deployment.json` 里 `saves` 目录下已有的 `*.sav`，便于分辨这次新增的文件。

核对可用的 `SaveGameButton`，用当前路径和校验值执行一次 `click`。若之前没有 `NewSaveButton`，可用 `{"name":"NewSaveButton"}` 作 `expect`。重读页面，选核对过的新存档按钮。用 `alerts` 读确认框再决定是否 `choose`，避免覆盖已有存档。菜单也可能有继续游戏 `ResumeButton`、返回主菜单 `MainMenuButton` 和退出游戏 `ExitGameButton`，先核对标签和警告。Pilot 没有快速保存或输入存档名命令。

点击 `NewSaveButton` 时用 `"expect":{"class":"WBP_KBM_SaveGameInputModal_C"}`。按钮仍可能在底层显示。看清“新存档”标题、显示的存档名和“保存游戏”“取消”选项再决定。

**逐步操作实测**　首次接手旧城时，在独立后台桌面按 Esc 打开菜单，再用 Pilot 新建存档。另一次新开局中，Pilot 用 `IA_PausePanel` 在后台直接打开菜单，无须切窗。新建时留空名称并确认，读回的 1.7.1 手动档保留了当时的在建项目和扣款。这两次没有使用 `save.py`。

只测试过新建槽位，不要选择已有存档。空名新档在列表里可显示为 `NONE`。等写入完成，把新增文件复制到游戏和运行目录之外，再用 `py -3 -B checkpoint.py "$saveCopy"` 核对城市、存档类型、周次和刻数。返回时用当前 `guard` 区分同名的 `BackButton`。缺可用按钮或必须输入文字时，交给玩家操作。若只有自动存档，按实际保存到的时刻汇报，单列后面的进度差。关掉面板、服务断开都不能证明存好或游戏已退出。

### 从后台退出游戏

**地平线实测**　Pilot 通过 `IA_PausePanel` 打开暂停菜单，点退出并确认，全程保持游戏在后台。先核实存档。若已经回到主菜单，出现 `city-detached` 后重读 `ui`，确认看到了 `WBP_KBM_MainMenuScreen_C`。主菜单仍在游戏进程里。

在暂停菜单核对当前可用的 `ExitGameButton`。以下示例适用于 `UserPaused`，只有菜单自动暂停时去掉首步 `pause`。将路径和校验值换成当前读数。确认框尚未出现时才发第一条。

```powershell
py -3 -B cli.py run '[{"op":"pause"},{"op":"click","where":{"path":"<退出按钮路径>","guard":"<校验值>"},"expect":{"class":"WBP_ConfirmationDialog_C"}}]'
py -3 -B cli.py run '{"op":"alerts"}'
```

核对最上层提示确实是“确定要退出游戏吗”，再用 `choose` 和当前事件、确认选项的 ID 同意退出（若弹窗刚出现且 `choicesPending:true`、按钮尚未填出，稍候再读一次 `alerts`）。仍有 `UserPaused` 时，该计划也以 `pause` 开头。游戏可能先于回执结束，**不要重发**。用 `Get-Process -Name 'Frostpunk2*' -ErrorAction SilentlyContinue` 确认游戏进程结束，再回到仓库根目录按[安装指南](SETUP.zh-CN.md)关闭服务、还原。

### 玩家手动保存、接管或退出

**先释放虚拟鼠标，再关服务。** 虚拟鼠标在游戏进程中运行，先关 Python 服务后，游戏仍可能读到虚拟坐标，导致玩家点不到保存或退出。如果服务已经关了、同一个游戏还开着，用原运行目录重新启动 `py -3 -B cli.py serve`，再按下面的顺序操作。

1. 停止下单。执行以下命令，等 `current`、`inflight` 都为空，正在进行的长按或手势也已释放。看动作回执或 `bridge.log` 中的释放记录。停单后游戏时间仍可能前进。

```powershell
py -3 -B cli.py stop
py -3 -B cli.py status
```

2. 趁服务还在运行，单独发送释放命令。

```powershell
py -3 -B cli.py run '{"op":"read","name":"vmouse","off":true}'
```

3. 确认 `ok:true` 且 `done[0].result.state` 为 `"off"`，再让玩家操作。结果待定时用 `py -3 -B cli.py result ID` 查原任务。别用省略 `off` 的 `vmouse` 再查一次，那会重新启用虚拟鼠标。保持停单，不再向游戏发输入。
4. 玩家现在可以手动保存并确认完成，或直接接管。切换存档或退出前，执行 `py -3 -B cli.py close` 并等服务退出。结束本局时由玩家退出游戏。按[恢复说明](SETUP.zh-CN.md)移除部署、恢复原存档，核实这次进度保留位置。运行目录可能含本机路径、存档和游戏文本，只在本地保留。

长局开始前核对后台窗口、光标、按键映射、价格、语言和采样延迟。短暂通知可能漏采，遇到控件识别不清就停在该步，不用桌面输入替代。
