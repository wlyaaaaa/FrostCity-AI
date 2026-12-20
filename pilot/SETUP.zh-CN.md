# 准备一局，结束后还原电脑

[简体中文](SETUP.zh-CN.md) · [English](SETUP.md)

以下命令在仓库根目录的 PowerShell 里执行。[离线复盘](REVIEW.zh-CN.md)和 `py -3 -B .\pilot\cli.py ops` 只要 Python 3.11 以上，无须安装模组。实机面向 Windows 正版《冰汽时代 2》理想国建设者。Pilot 从 1.7.0 开始开发，本次实测版本为 `1.7.1 - 700526`。请在你有权使用此类模组和自动操作的单机环境中运行。工具不会启动游戏，也不会改平台设置。

## 1. 找到本次要用的目录

```powershell
$found = py -3 -B .\pilot\deploy.py discover | ConvertFrom-Json
$found | ConvertTo-Json -Depth 4
```

由本机 AI 找路径、下载依赖、执行检查。只有需要授权、操作同步开关或无法分辨账号时才请玩家参与。这一步只读，列出 Windows 安装登记和本机 Steam 库里的候选位置、`%LOCALAPPDATA%\11bitstudios\Frostpunk2` 下的存档目录、检测到的游戏进程、编译器以及默认保管目录里的历史安装记录。传 `--win64`、`--saves`、`--vault` 可以分别指定位置，替代对应的默认搜索。输出里有本机路径，留在本机即可。

核对版本、平台、当前账号和**游戏实际写入的目录**。工具只按路径结构给候选，不会替游戏切换位置。找不到安装记录时，按实际位置指定 `Frostpunk2\Binaries\Win64`。

- `profiles` 列出各平台的 `Saved\SaveGames`。例如 [Steam 云配置](https://steamdb.info/app/1601580/ufs/)中列的是 `Steam\Saved\SaveGames`。这条线索不能证明当前游戏正往这里写。
- `campaigns` 单列 `平台\子目录\Campaign\SaveGames`。它可能只是备份或接力素材。即便只有这一项，也不要默认拿它当活动目录。接力文件用 `--load`，`--saves` 指向游戏本次真正使用的目录。
- 由 AI 对照当前平台、登录账号、存档设置和已知的写入位置核对。新账号可以没有 `SaveGames`，但上级 `Saved` 或 `Campaign` 须已存在。暂不支持平台托管的云存档容器。
- 若仍有多个可能位置，先关游戏、暂停同步，在获准范围内把各候选原档分别备份到同步范围外。不要为辨认路径先打开原城，自动存档可能改写它。确有必要时，备份后才用独立新局和新槽位辨认写入位置。仍无法确认就不要部署。

**首次在后台启动前**，检查游戏根目录下 `Frostpunk2.exe` 的 Windows 属性 → 兼容性。实测 Steam 版启用“以管理员身份运行此程序”后，普通权限的后台启动会请求提升权限。若已勾选，记下原设置，经玩家同意后仅取消这一项，以普通权限启动。不要改动系统安全设置。

## 2. 备好文件

用 `py -3 --version` 查看版本。没有 Windows Python 启动器时，把命令里的 `py -3` 换成 Python 3.11 或更新版的解释器路径。实机还要准备两样东西。

- **64 位 MinGW-w64 GCC 编译器**。例如安装 [MSYS2](https://www.msys2.org/)，在 UCRT64 终端执行 `pacman -S mingw-w64-ucrt-x86_64-gcc`，把安装目录下的 `ucrt64\bin` 临时加到本次 PowerShell 的 PATH 最前面。`gcc -dumpmachine` 应输出 `x86_64-w64-mingw32`。安装时会从[源码](vmouse.c)编译虚拟鼠标。
- **官方 [UE4SS_v3.0.1-1164-g5e627997.zip](https://github.com/UE4SS-RE/RE-UE4SS/releases/download/experimental/UE4SS_v3.0.1-1164-g5e627997.zip)**。保留完整压缩包，放在仓库外。程序核对的 SHA-256 为 `3c72142a383e25e9f9553ac9e4d5677aa572e98cb369cac57200efb2e381e603`。上游滚动更新后若链接失效，只用校验值完全一致的可信副本。拿不到就停止实机准备，不跳过校验或换成新版。

下面前两行示范已核实只有一个安装位置，且游戏写入 Steam 的 `Saved` 目录时的用法。其他环境由 AI 换成核实过的路径。已知独立存档路径时，第一步就给 `discover` 传 `--saves`，不扫描其他账号。已有可信压缩包时，直接指定 `$archive` 即可。在游戏所在盘选一个**新的、空的、可写的纯 ASCII 路径（例如英文字母、数字和短横线）**作运行目录。如果盘符根目录不可写，换到该盘较短的私人路径。运行目录和存档保管目录相互独立，都放在仓库、游戏安装目录和游戏用户目录之外。用本机 NTFS 磁盘，避开同步和自动清理区域。记住 `PILOT_HOME` 的实际值，换终端、换对话都用同一路径，直到还原完成。

```powershell
$win64 = $found.games[0].win64
$saves = Join-Path $env:LOCALAPPDATA '11bitstudios\Frostpunk2\Steam\Saved\SaveGames'
$zip = 'UE4SS_v3.0.1-1164-g5e627997.zip'
$archive = Join-Path ([IO.Path]::GetTempPath()) $zip
if (-not (Test-Path -LiteralPath $archive)) {
    Invoke-WebRequest "https://github.com/UE4SS-RE/RE-UE4SS/releases/download/experimental/$zip" -OutFile $archive
}
$env:PILOT_HOME = Join-Path (Split-Path -Qualifier $win64) ('\FrostCityRuns\' + [guid]::NewGuid().ToString('N'))
$runArgs = @('--home', $env:PILOT_HOME, '--win64', $win64, '--saves', $saves, '--ue4ss', $archive)
```

默认保管目录是 `%LOCALAPPDATA%\FrostCity`。要换位置时，在**存档所在盘**指定独立目录。存档和游戏可以在不同盘。

```powershell
$runArgs += @('--vault', 'path\to\private\FrostCityVault')
```

**新开城市**直接进入下一步，不加 `--load`。临时目录里没有任何存档。

**接手城市**先加下面三行。只用一份可信、已解压的存档，核对城市、周次、版本和需要的扩展内容。能读出存档头还不能确定游戏能加载它。接力挑战先别看原局结局。

```powershell
$copy = (Resolve-Path -LiteralPath 'path\to\trusted-copy.sav').Path
py -3 -B .\pilot\checkpoint.py $copy
$runArgs += @('--load', $copy)
```

## 3. 先检查，再安装一次

关闭游戏，等同步完成。重要存档另留一份独立备份。云同步可能在启动时把旧档下载到临时目录，导致读错城市，也可能在退出时把本局自动存档上传，覆盖云端原档。确认本环境没有同步写入。如已启用，请玩家暂停[云同步](https://help.steampowered.com/en/faqs/view/68D2-35AB-09A9-7678)和其他文件同步，直到还原结束。无法确认时只做离线复盘。不要代玩家改账号和平台设置。

```powershell
py -3 -B .\pilot\deploy.py check @runArgs
```

看 `ok` 和实际路径。`originalId` 为空表示原先没有 SaveGames 目录。只有这符合预期时才能继续。检查会看游戏程序、按名称识别到的游戏进程、常见模组和代理 DLL、压缩包以及编译器目标。它无法核准账号、游戏版本、云状态、写入权限、剩余空间或所有模组。遇到冲突，保留原有模组，改用干净的游戏安装目录。

```powershell
py -3 -B .\pilot\deploy.py install @runArgs --sync-off
py -3 -B .\pilot\deploy.py status --home $env:PILOT_HOME
```

`--sync-off` 只表示已确认没有同步写入。任一步出错都先停下。看到 `runtime: installed` 和 `saveState: isolated` 才能启动游戏。记下返回的路径。安装器先编译并准备副本，在运行目录和本次保管目录各写一份相同的 `deployment.json`，再在各自盘内移动文件和目录。

| 路径 | 游玩中 | 卸载后 |
| --- | --- | --- |
| `saves` | 接手的副本、本局手动存档和自动存档 | 原来的整个目录，原先没有则恢复为没有 |
| `original` | 原来的整个存档目录，原先没有则留空 | 已移回 `saves` |
| `results` | 游玩期间不存在 | 本局保留下来的全部存档 |
| `Win64\ue4ss` 和 `Win64\dwmapi.dll` | 临时模组和加载器 | 已移回 `PILOT_HOME\runtime` |

只隔离指定存档目录。游戏设置、成就、平台记录、其他账号、外部写入和云端变化不在还原范围内。同盘移动也防不了硬盘损坏。

正常启动游戏，按[操作说明](README.zh-CN.md)连接。接手时副本名为 `FrostPunk2SaveGame.sav`，已与来源核对哈希值。让 AI 在读档界面核对只出现这份副本，新开时应看不到其他城市。第一次保存后核对新文件确实出现在 `saves` 下。缺失或不符合预期就退出还原，不要改读别的槽位。中途不要换账号、更新、重装或移动目录。

## 4. 结束并还原

**AI 从游戏菜单退出**时，保持服务和虚拟鼠标开启。按[操作指南](README.zh-CN.md)核实保存完成，再用 `ui` 检查当前按钮，用 `click` 逐步退出，按实际弹窗确认。菜单或按钮不可用时，按下面的手动流程交还控制。回到主菜单不算退出。退出可能早于点击回执，先查进程，不重复点击。

```powershell
Get-Process -Name 'Frostpunk2*' -ErrorAction SilentlyContinue
```

确认游戏进程已结束后，跳到下方“关闭服务”，不再发送游戏内操作。

**玩家手动保存、接管或退出**时，先停止下单，保持服务运行。下面的 `stop` 不会暂停游戏时间。

```powershell
py -3 -B .\pilot\cli.py stop
py -3 -B .\pilot\cli.py status
```

等 `current` 为空，原任务已结束，按住、拖动等手势都已释放。必要时对照 `bridge.log` 中的 `release` 记录和画面。再让出游戏鼠标。

```powershell
'{"op":"read","name":"vmouse","off":true}' | py -3 -B .\pilot\cli.py run -
```

确认 `ok: true` 且 `done[0].result.state` 是 `off`，再请玩家操作。不要再发送普通的 `vmouse` 读取或移动，它们会重新接管鼠标。请玩家尽量存到新槽位，确认保存完成。若由玩家手动退出，先关闭服务，等服务停止后再由玩家退出游戏。

**关闭服务**。AI 从菜单退出后，或玩家准备手动退出时，执行以下命令。

```powershell
py -3 -B .\pilot\cli.py close
py -3 -B .\pilot\cli.py status
```

等服务进程退出，`status` 中 `service` 变为 `null`。确认游戏进程也已结束，保持同步关闭，再执行下面两条。还原后，把本次临时改过的游戏兼容性选项调回原值。

```powershell
py -3 -B .\pilot\deploy.py remove --home $env:PILOT_HOME
py -3 -B .\pilot\deploy.py status --home $env:PILOT_HOME
```

确认 `runtime: returned` 和 `saveState: original`。核对原存档，保留 `results` 中需要的文件，用于[复盘或再次接手](REVIEW.zh-CN.md)。下次用新的运行目录，单独指定 `--load`。别合并整目录，也别把临时目录的会话标记复制进玩家存档。确认无误再由玩家恢复之前的同步设置。遇到云冲突，先留好两边的副本再比较，别只按时间选。复盘和备份完成后，可清理本次运行目录和对应的保管子目录。

## 中断或报错怎么办

**后台会话退出、游戏也已关闭时**，先查游戏进程和服务状态。记下最后确认的游戏时间、最近成功保存的时间和结果不明的操作。停止旧服务，用原运行目录按上文还原。确认 `returned` 和 `original` 后，检查云同步仍已关闭，再用全新的运行目录和 `--load` 载入最近一份核实过的本局副本。进城核对时钟和局面再下单。中间丢失的进度要单独说明。

从交接记录或保管目录里的对应记录找回**本次** `PILOT_HOME`。涉及文件恢复时，始终关闭游戏并暂停同步。

```powershell
py -3 -B .\pilot\deploy.py status --home $env:PILOT_HOME
```

- **服务中断、游戏仍在运行**。安装完好时，按[操作说明](README.zh-CN.md)核对尚未确认的操作后再重连。游戏运行中不要重装或卸载。
- **安装或卸载被打断**。关闭服务和游戏后，对同一运行目录重新执行 `remove`。它会核对归属，接着处理 `partial` 或 `between-renames`。文件占用时先退出占用程序。一边报错时另一边可能已经还原，两项状态都要核对。如果准备时两份记录还没写就失败了，游戏目录和原档都还没移动。
- **记录丢失或出现冲突**。仅缺运行目录里的记录时，可从保管目录把对应的 `deployment.json` 放回记录中的运行目录。遇到 `conflict`、文件被改或目录缺失，先保留各份文件。对照两份记录、目录标识、`ue4ss\Mods\FrostCityPilot\Scripts\runtime.lua` 里的会话编号和加载器哈希值。不要删除或覆盖来历不明的内容。若有其他目录占用 `saves`，先请玩家认明再另存。核实原档且目标位置已腾空，才把 `original` 移回记录里的 `saves` 原位。临时加载器和模组的去向没弄清前不要启动游戏。
