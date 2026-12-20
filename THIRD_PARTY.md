# 外部依赖与参考资料 · Third-party software and references

FrostCity 是非官方玩家工具。以下软件由玩家另行获取，源码包不含游戏文件、第三方程序或预建数据库。自研工具和原创文稿的许可见[许可与署名](docs/LICENSE.md)。

| 用途 · Use | 来源与范围 · Source and scope |
| --- | --- |
| [Catalog](catalog/README.md) 建库与查询 | [Node.js](https://nodejs.org/) 24+，含内置 SQLite 接口。建库时用 npm 按[锁文件](catalog/package-lock.json)安装 [ooz-wasm 2.0.0](https://registry.npmjs.org/ooz-wasm/2.0.0)（[源码](https://github.com/SnosMe/ooz-wasm)，GPL-3.0-or-later），在本机解压未加密包中的数据。 |
| Pak 格式参考 · Format reference | [repak](https://github.com/trumank/repak) 仅作格式参考，无需安装。 |
| [Pilot](pilot/README.md) 与推演 · Save review and planning | [Python](https://www.python.org/) 3.11+ 标准库。离线读档和推演无需安装模组。 |
| Pilot 实机操作 · Live play | [UE4SS](https://github.com/UE4SS-RE/RE-UE4SS/releases) `v3.0.1-1164-g5e627997`（[该提交的 MIT 许可](https://github.com/UE4SS-RE/RE-UE4SS/blob/5e627997/LICENSE)）加载 Lua 模组。按[部署程序](pilot/deploy.py)指定的版本和 SHA-256 校验。用 64 位 [MinGW-w64](https://www.mingw-w64.org/) [GCC](https://gcc.gnu.org/) 在本机编译 [vmouse.c](pilot/vmouse.c)。 |

使用自己有权使用的《冰汽时代 2》及扩展包。游戏和商标归各自权利人所有。使用模组、读取本地游戏文件、分享存档前，请核对适用的游戏和平台条款。项目许可不代替这些授权。

**English.** FrostCity is unofficial. Use your own licensed copy of Frostpunk 2 and any required DLC. Check the applicable game and platform terms for mods, local analysis and save sharing. No game files, third-party implementations or generated indexes ship here.

Catalog uses Node.js 24+ and its built-in SQLite interface. npm installs the locked decoder for indexing unencrypted archives. The Pak reference is optional reading. Python 3.11+ suffices for offline save review and planning. Live play adds the pinned UE4SS build for Lua and 64-bit MinGW-w64 GCC for the local DLL build. Each dependency retains its own terms.
