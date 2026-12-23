# macOS XPC 与 launchd 服务枚举（R-MAC-05）

- 服务：macOS launchd 与 XPC 服务 ｜ 端口：本地 Mach 服务，无网络端口 ｜ 动作：列出 launchd 任务与禁用项、查看服务详情、读取守候进程 plist、核对 XPC 进程与代码签名 ｜ 工具：launchctl、plutil、ls、codesign、ps ｜ 适用系统与版本：macOS 12–15；launchctl 子命令与输出格式随版本变化 ｜ 前提：授权 macOS 会话；`launchctl print` 与读取系统目录一般不需要 root，但部分操作或目录访问受限；只做只读枚举 ｜ 占位符：`<UID>`、`<SERVICE_LABEL>`、`<PLIST_FILE>`、`<APP_PATH>`、`<XPC_SERVICE>` ｜ 证据状态：文档核对

## launchd 服务枚举

`launchctl list`
条件：macOS 用户会话；只读列出当前域中的任务、PID、状态码与标签。
作用：快速查看已加载服务及其运行状态，发现异常标签、反复退出的任务或不熟悉的后台代理。

`launchctl print system`
条件：macOS 终端；只读查看系统域任务树。
作用：查看系统域服务与服务目标，定位 LaunchDaemon 及其配置；输出较长时可在终端分页查看。

`launchctl print gui/<UID>`
条件：`<UID>` 为当前登录用户的数字 UID，可用 `id -u` 获取；只读查看 GUI 用户域。
作用：查看当前用户的 LaunchAgent 与 GUI 会话服务，识别应用于登录后持久化的任务。

`launchctl print system/<SERVICE_LABEL>`
条件：`<SERVICE_LABEL>` 为已存在的 launchd 服务标签；只读查看指定服务。
作用：查看指定系统服务的可执行路径、参数、环境变量、状态与依赖，确认是否存在异常启动项。

`launchctl print-disabled system`
条件：macOS 终端；只读查看系统域禁用状态。
作用：查看被禁用或覆盖的服务标签，辅助判断安全工具或服务是否被异常停用。

`ls /Library/LaunchAgents /Library/LaunchDaemons ~/Library/LaunchAgents`
条件：只读目录列表；目录不存在时对应项返回错误，不影响其他目录。
作用：列出用户、全局代理与守护进程的 plist 文件，为后续读取配置和核对 MachServices 提供入口。

## 配置、XPC 与代码签名核对

`plutil -p <PLIST_FILE>`
条件：`<PLIST_FILE>` 为授权检查的 LaunchAgent、LaunchDaemon 或应用内 plist；只读格式化输出。
作用：以可读形式查看 `ProgramArguments`、`MachServices`、`BundleProgram` 等键，识别 XPC 服务名与可执行文件路径。

`ps -axo pid,user,command | grep -i '<XPC_SERVICE>' | grep -v grep`
条件：`<XPC_SERVICE>` 为 XPC 服务名或进程名片段；只读进程列表。
作用：查看匹配的 XPC 或 helper 进程、运行用户与命令行，核对服务是否正在运行以及启动参数。

`codesign -dv --verbose=4 <APP_PATH>`
条件：`<APP_PATH>` 为授权检查的应用、XPC 服务或 helper 可执行文件；只读签名信息。
作用：查看标识别、团队标识、签名类型与证书信息，判断 XPC 服务是否由预期开发者签名。

`codesign --verify --deep --strict --verbose=2 <APP_PATH>`
条件：`<APP_PATH>` 存在；只读验证代码签名。
作用：验证应用及嵌套 helper 的签名完整性，发现被修改或未签名的 XPC 服务。

`codesign -d --entitlements :- <APP_PATH>`
条件：`<APP_PATH>` 存在；只读权限清单；没有 entitlements 时可能输出空或错误。
作用：查看 XPC 服务或宿主应用的 entitlements，核对沙箱、辅助功能、网络与文件访问权限是否异常。

## 预期输出与失败分支

正常输出：`launchctl list` 显示 PID、Status、Label 三列；`launchctl print` 显示服务域、路径、状态、环境变量与子服务；`plutil -p` 输出字典结构，包含 `MachServices`、`ProgramArguments` 等键；`ps` 返回匹配进程 PID 与命令行；`codesign` 输出 `Identifier=`、`TeamIdentifier=`、`Authority=` 与签名状态；`--verify` 显示 `valid on disk` 与 `satisfies its Designated Requirement`。

失败分支：服务未加载时 `launchctl print` 返回 `Could not find service` 或 `Bad request`；目录不存在时 `ls` 返回 `No such file or directory`；plist 损坏时 `plutil` 报 `Could not parse`；`codesign` 对未签名对象返回 `code object is not signed at all`，签名被修改时返回 `code signature invalid`；`-d --entitlements` 在部分对象上可能无输出；非当前用户或受限目录会导致权限错误。XPC 名称可能以字符串形式嵌入 Mach-O，本卡只依据 launchd 与 plist 可见入口核对，不通过暴力扫描或修改系统服务做推断。

## 对应检测观测

主机可观测到 `launchctl`、`plutil`、`codesign`、`ps` 等进程执行；新增或修改 `/Library/LaunchDaemons`、`/Library/LaunchAgents`、`~/Library/LaunchAgents` 下的 plist、向已有应用注入 XPC helper、未签名或团队标识不符的 XPC 服务加载，可作为持久化或代码完整性问题线索。macOS 统一日志可关注 `launchd`、`amfid`、`syspolicyd`、`taskgated` 以及进程崩溃记录；MDM/EDR 可对 LaunchDaemon/LaunchAgent 新增与签名异常告警。枚举结果含路径、账户和设备配置，报告中应脱敏并仅保留必要证据。

## 来源与许可

Apple 官方 `launchctl(1)`、`launchd.plist(5)`、`plutil(1)`、`codesign(1)`、`ps(1)` 帮助与文档；launchd/XPC 配置键依据 Apple 公开资料核对。本机未运行 macOS，证据状态为文档核对；Apple、macOS、launchd、XPC 为 Apple Inc. 的商标。仅用于自有或授权设备的服务盘点、签名核验和防御性排查。

相关入口：[macOS 命令卡](./README.md)、[macOS 目录说明](../../README.md)、[macOS 持久化](../../../../检测响应/持久化与启动链/macOS持久化/README.md)、[SIP 与 SSV](./SIP与SSV.md)、[RED-HANDOFF](../../../../../RED-HANDOFF.md)、[数据契约](../../../../../项目文档/数据契约.md)。
