# Atomic Red Team：macOS 持久化用例静态对照

本页逐条对照归档在 `上游原文/atomic-red-team/` 的 macOS 相关 Atomic 用例，只阅读 YAML、Markdown、plist 和 AppleScript 定义，不执行 `osascript`、`launchctl`、`defaults` 或任何清理命令。**证据状态：仅静态阅读，未在 macOS 上实测。** 可以把这些文件当作“公开测试模板”和检测字段样本，但不能把其中的路径、行为说明或预期事件当成当前 macOS 版本的运行时事实。

归档来源为 [redcanaryco/atomic-red-team](https://github.com/redcanaryco/atomic-red-team) 的提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`，许可为 MIT（见 [LICENSE.txt](../上游原文/atomic-red-team/LICENSE.txt)）。下文行号均指本库保存的固定快照。

## 1. T1543.001 Launch Agent：三个测试

测试定义见 [T1543.001.yaml](../上游原文/atomic-red-team/atomics/T1543.001/T1543.001.yaml)，共用的 plist 模板见 [atomicredteam_T1543_001.plist](../上游原文/atomic-red-team/atomics/T1543.001/src/atomicredteam_T1543_001.plist)。

### 1.1 `Launch Agent`（YAML 4–36 行）

- 输入只有 `plist_filename`（默认 `com.atomicredteam.plist`，11–14 行）和模板路径 `path_malicious_plist`（15–18 行）；模板路径被描述成 “cron folder”，这是原文件的措辞，放在这里只是普通文件路径参数。
- 依赖检查只判断模板文件是否存在（21–26 行），不检查系统版本、TCC、SIP 或目录权限。
- 命令段（30–33 行）先确保 `~/Library/LaunchAgents` 存在（31 行），再用 `sudo cp` 复制模板，随后执行带 `-w` 的 `launchctl load`（32–33 行），`elevation_required` 为 `true`（29 行）。`-w` 的语义是覆盖 `Disabled` 并清除状态记录；它并不把 plist 正文改写成启用状态（见 [launchd.plist.5](../上游原文/launchd/man/launchd.plist.5) 与 [机制与源码拆解.md](../机制与源码拆解.md) 第 2.3 节）。
- 清理段（34–36 行）执行 `launchctl unload` 后删除 plist。原定义把系统模板复制进当前用户的 LaunchAgents，因此目标域取决于当前登录用户；用 `sudo` 只改变复制权限，不应据此判定最终作业运行在 root 域。

### 1.2 `Event Monitor Daemon Persistence`（YAML 37–65 行）

- 把同一个 plist 模板复制到 `/etc/emond.d/rules/atomicredteam_T1543_001.plist`（52、61 行），并对 `/private/var/db/emondClients/randomflag` 执行 `touch`（56、62 行）；清理段删除两者（63–65 行）。
- **静态核对发现的结构问题**：归档的 plist 模板包含 `Label`、`ProgramArguments`、`RunAtLoad`、`NSUIElement`（模板 5–15 行），这是 launchd 作业的形状；没有找到该模板符合 `emond` 规则格式的依据，YAML 也未说明规则应使用的键。因此只能确认“定义打算把文件放到 emond 目录并触发客户端标记”，不能确认 `emond` 会接受该文件并执行命令。此处标为未解决问题，需要在对应 macOS 版本上由资源所有者复测。
- `emond` 是否存在于目标版本、是否仍加载该目录，属于版本相关事实；本库未在 macOS 上检查，不写成当前结论。

### 1.3 `Launch Agent - Root Directory`（YAML 66–104 行）

- 与 1.1 使用同一模板，但目标目录换成 `/Library/LaunchAgents`（76、99 行）。该目录是系统级、对所有用户生效的 agent 目录（Apple 部署与 ATT&CK 的来源报告）；它不同于单用户的 `~/Library/LaunchAgents`。
- 依赖段（82–88 行）的 `prereq_command` 在目录不存在时创建目录并退出 0，`get_prereq_command` 只打印失败信息；这是修改环境的“检查”，不是只读探测。86 行在 `mkdir` 后显式 `exit 0`，而目录已存在时条件分支不执行，整体状态为成功。
- 命令段复制 plist 后执行 `launchctl load -w /Library/LaunchAgents/...`（98–100 行）。清理段卸载、删除 plist，并删除 `/tmp/T1543_001_atomicredteam.txt`（101–104 行），说明该模板预期的副作用文件是 `/tmp/T1543_001_atomicredteam.txt`（模板 9–10 行）。

### 1.4 模板的关键键（plist 1–17 行）

- `Label` 为 `com.atomicredteam.t1543_001`（5–6 行），是域内的作业标识；`ProgramArguments` 是两元素数组 `touch` 与 `/tmp/T1543_001_atomicredteam.txt`（7–11 行）。
- `RunAtLoad` 为真（12–13 行），会让作业在导入/加载时启动一次；`touch` 运行结束即退出。它与 `KeepAlive` 不同，后者在条件仍成立时重新拉起进程。
- `NSUIElement` 是字符串 `1`（14–15 行），不是 `launchd.plist` 列出的作业键。[launchd.plist.5](../上游原文/launchd/man/launchd.plist.5) 没有这个键，因此静态上不能说它会让 launchd 隐藏界面；是否被导入器忽略或留着，需按导入器对未知键的处理核对，不能把该键当成有效的 launchd 持久化字段。

## 2. T1543.004 Launch Daemon（YAML 4–36 行）

定义见 [T1543.004.yaml](../上游原文/atomic-red-team/atomics/T1543.004/T1543.004.yaml)，模板见 [atomicredteam_T1543_004.plist](../上游原文/atomic-red-team/atomics/T1543.004/src/atomicredteam_T1543_004.plist)。

- 命令段把模板复制到 `/Library/LaunchDaemons/com.atomicredteam.plist`（31 行），再执行 `launchctl load -w`（32 行），要求提升权限（29 行）。系统 LaunchDaemons 在登录前由系统域加载，按来源说明不在用户 Aqua 会话内运行。
- 模板只有 `Label`、`ProgramArguments`（`touch` 写 `/tmp/T1543_004_atomicredteam.txt`）与 `KeepAlive=true`（plist 5–13 行），**没有 `RunAtLoad`**。按 [core.c](../上游原文/launchd/src/core.c) 中 `KeepAlive` 的导入/启动逻辑，作业仍可能被启动并在退出后重新拉起；默认节流参数会在反复退出时限制频率（预期推理，未运行验证）。由于 `touch` 一次性退出，该模板在支持无条件 `KeepAlive` 的系统上可能形成反复 spawn，而不是只留下一个文件。
- 清理段先 `unload` 再删除 plist 和输出文件（33–36 行）；如果作业处于持续重启状态，卸载是停止后续 spawn 的关键步骤。

## 3. T1547.015 Login Items（YAML 43–68 行）

定义见 [T1547.015.yaml](../上游原文/atomic-red-team/atomics/T1547.015/T1547.015.yaml)。同一 YAML 还包含一个只支持 Windows 的 Windows Terminal 用例（4–42 行）；它不属于 macOS 专题，本库不保存其 Windows `settings.json` 配置，也不在此展开。

- macOS 用例通过 `osascript` 运行 [add_login_item.osa](../上游原文/atomic-red-team/atomics/T1547.015/src/add_login_item.osa) 添加登录项（63–65 行），清理时运行 [remove_login_item.osa](../上游原文/atomic-red-team/atomics/T1547.015/src/remove_login_item.osa) 删除（66–67 行）。
- 添加脚本（1–5 行）向 `System Events` 发送 Apple Event，`make new login item at end of login items`，属性为路径 `/Applications/Safari.app`、名称 `Safari`（3–4 行）；清理脚本按名称 `Safari` 删除（3 行）。
- 用例注释明确写到会弹出授权框，未授予 TCC 自动化权限时不能无人值守运行（47–49 行）；这意味着检测上应把 `osascript`、`tccd` 授权事件和 BTM 文件变更关联，而不是假定每次都会生成一条一致文件事件。
- 注释还称应看到 `/Users/*/Library/Application Support/com.apple.backgroundtaskmanagementagent/backgrounditems.btm` 被修改（50–51 行）。这是上游模板的**来源报告/预期**；本库只按此记录观察方向，未在当前 macOS 上验证该文件是否仍存在、是否明文写入记录或是否改为数据库/统一日志形式。
- 脚本属于旧式 shared file list / System Events 登录项路径；它与 `SMAppService` 注册的后台任务不是同一 API。ATT&CK T1547.015 页面本身也区分 LaunchServices 登录项与经 launchd 的 Service Management 登录项，见 [来源说明](../../../../参考资料/来源说明/红队与对抗/macOS持久化.md)。

## 4. T1037.002 Login Hook（YAML 4–36 行）

定义见 [T1037.002.yaml](../上游原文/atomic-red-team/atomics/T1037.002/T1037.002.yaml)，是 `manual` 人工步骤，不是自动执行的 executor。

1. 第 14 行创建 `/private/var/root/Library/Preferences/com.apple.loginwindow.plist`，第 18 行用 `sudo defaults write com.apple.loginwindow LoginHook /Library/Scripts/AtomicRedTeam.sh` 写入钩子脚本路径。
2. 第 22 行创建 `/Users/$USER/Library/Preferences/com.apple.loginwindow.plist`，第 26 行对当前用户的偏好域写同一条 `LoginHook`。
3. 原步骤写的是 `LoginHook`，没有覆盖 `LogoutHook`；也没有清理步骤，因此再次人工执行时需自行恢复偏好域。这是定义自身的范围，不代表系统只支持登录钩子。

**与来源说明不一致之处**：ATT&CK 的页面描述把钩子位置写成 `/Library/Preferences/com.apple.loginwindow.plist`，而 Atomic 文件把文件建在 root 用户目录和普通用户目录的 `Library/Preferences`。两者可能依赖 `defaults` 域解析、主机级偏好与用户级 `byHost` 行为，但仅凭静态文件无法判断哪一条会被 `loginwindow` 读取；不能把 Atomic 的两条命令直接当作当前 macOS 的验证结果。页面同时注明 LoginHook/LogoutHook 自 macOS 10.11 起已弃用，改用 LaunchDaemon/LaunchAgent（[来源说明](../../../../参考资料/来源说明/红队与对抗/macOS持久化.md)）。

## 5. T1647 Plist File Modification（YAML 4–36 行）

定义见 [T1647.yaml](../上游原文/atomic-red-team/atomics/T1647/T1647.yaml)。

- 这是 `manual` 用例：第 12–18 行要求修改 `/Library/Preferences` 或 `~/Library/Preferences` 下的 plist，第 20 行指向外部 `Persistence/Launch_Agent.md` 的后续步骤；归档范围内没有这个相对链接对应的文件，也没有指定要改的键、值或目标程序。
- 因此该 YAML 只能证明“上游把修改 plist 与 Launch Agent 持久化串在同一个技术项下”，不能单独支持任何具体行为检测。真正可操作的字段证据来自 T1543.001/004 的模板和 `launchd.plist.5`，例如 `RunAtLoad`、`KeepAlive`。
- ATT&CK 页面提到 应用 `Info.plist` 中的 `LSUIElement`、`com.apple.dock.plist` 与 `LSEnvironment` 等改法；这些属于来源报告，本专题没有归档可验证的对应样本，不把它们写成已确认的检测规则。

## 6. 对照结论

| 用例 | 配置载体 | 触发/执行归属 | 静态可见的主要线索 | 前提或缺口 |
| --- | --- | --- | --- | --- |
| T1543.001 #1/#3 | 用户或系统 LaunchAgents plist，`RunAtLoad` | 对应用户域或系统 agent 域的 launchd | plist 写入、`launchctl load -w`、`touch` 副作用文件 | 需区分域；`NSUIElement` 不是 launchd 键 |
| T1543.001 #2 | `/etc/emond.d/rules` + emondClients 标记 | 声称由 emond 触发 | 两个路径的文件写入 | 模板格式与 emond 规则是否匹配未证实 |
| T1543.004 | 系统 LaunchDaemons plist，`KeepAlive` | 系统域 launchd | root 权限写 plist、`launchctl`、反复 spawn 与输出文件 | 未实测；一次性进程配 `KeepAlive` 可能循环 |
| T1547.015 #2 | System Events login item | LaunchServices / shared file list（来源说明） | `osascript`、TCC 授权、BTM 文件变更（上游预期） | TCC 阻断、BTM 存储格式未验证 |
| T1037.002 | `com.apple.loginwindow` 偏好域中的 `LoginHook` | 登录时由登录窗口执行（来源说明） | 偏好文件写入、脚本路径 | 路径与来源页有差异，10.11 起弃用，无清理 |
| T1647 | 泛化的 plist 修改 | 取决于被改的 plist | 无具体键值或命令 | 定义过泛，不能单独形成检测断言 |

本页只完成“文件在哪、怎么写、依赖什么、哪些说法仅是上游注释”的对照，没有任何本机执行、日志采集或结果验证。检测规则方向与隔离验证设计见 [检测映射.md](../检测映射.md)。

## 出处与适用条件

- 来源：Red Canary Atomic Red Team，仓库 <https://github.com/redcanaryco/atomic-red-team>，固定提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`，归档文件位于 `上游原文/atomic-red-team/`。
- 许可：MIT License，`Copyright (c) 2018 Red Canary`，副本见 [LICENSE.txt](../上游原文/atomic-red-team/LICENSE.txt)。本页为中文补写与静态对照，未复制整份用例文件。
- 取得日期：2026-12-20。上游用例会随 commit 变化，行号仅在上述快照内有效。
- 适用边界：静态文档与测试模板；不构成 macOS 版本兼容性、实际执行结果或检测覆盖的证明。