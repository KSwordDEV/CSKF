# UAC 绕过（R-CRD-10）

- 服务：Windows UAC（用户账户控制）配置与自动提升（autoElevate）清单 ｜ 端口：— ｜ 动作：读取 UAC 策略注册表值、检查二进制内嵌 manifest 的 `autoElevate` 与 `requestedExecutionLevel` ｜ 工具：`reg`、Sigcheck（`-m`） ｜ 适用系统与版本：Windows 10/11；Sysinternals Sigcheck 2.9x ｜ 前提：本地管理员可读策略键；只做配置与清单核对，不执行绕过利用 ｜ 占位符：`<TARGET_EXE>` ｜ 证据状态：靶场实测

## 读 UAC 注册表配置

`reg query "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System" /v EnableLUA`
条件：确认 UAC 是否开启时使用；只读查询。
作用：`EnableLUA=0x1` 表示 UAC 开启；`0x0` 表示关闭，此时管理员进程直接高完整性运行，UAC 拆分/绕过讨论不适用。
`reg query "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System" /v ConsentPromptBehaviorAdmin`
条件：确认管理员批准模式下提权提示方式时使用。
作用：`ConsentPromptBehaviorAdmin` 常见取值：`0x0` 不提示直接提升、`0x1` 在安全桌面提示凭据、`0x2` 在安全桌面提示同意、`0x5` 仅对非 Windows 二进制提示同意；`0x2` 表示普通管理员提权会弹同意框，`0x0` 才会静默提升。
`reg query "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System" /v PromptOnSecureDesktop`
条件：确认提权提示是否显示在安全桌面上时使用。
作用：`0x1` 表示提示位于安全桌面（普通进程无法读取或代点该对话框）；`0x0` 表示普通桌面，属降低门槛的配置。
`reg query "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System" /v FilterAdministratorToken`
条件：确认内置 Administrator 是否也走管理员批准模式（令牌拆分）时使用。
作用：`0x1` 时内置 Administrator 的中完整性令牌不包含管理员组；`0x0` 时该账户的管理员组直接生效。该值影响本地内置 Administrator，不等于所有管理员账户。
`reg query "HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System" /v LocalAccountTokenFilterPolicy`
条件：确认远程登录本地管理员是否被过滤 UAC 令牌时使用。
作用：值不存在为默认（远程登录的本地管理员只拿到过滤令牌）；设为 `0x1` 会取消远程过滤，属安全基线偏离，不是本机静默提权开关。

## 查可自动提升的清单

`sigcheck64.exe -accepteula -nobanner -m <TARGET_EXE> | Out-String`
条件：读取指定可执行文件的内嵌 manifest，核对是否声明 `autoElevate` 与 `requestedExecutionLevel` 时使用。
作用：`-accepteula` 非交互接受 EULA、`-nobanner` 去横幅、`-m` 读嵌入清单；清单为 UTF-16 输出，`| Out-String` 合并为完整字符串便于查找。输出中关注 `<autoElevate>true</autoElevate>` 与 `<requestedExecutionLevel level="...">`。

## 预期输出与失败分支

- `sigcheck -m` 输出每个字符间带空格或乱码：源于 UTF-16LE 输出，用 `-Encoding Unicode` 读取重定向文件，或在 PowerShell 用 `Out-String` 转成可读文本。
- `reg query` 报 `ERROR: The system was unable to find the specified registry key or value.`：该值未设置（如 `LocalAccountTokenFilterPolicy`），不是命令写错。
- 清单核对参考：Windows 自带程序如 `fodhelper.exe`、`eventvwr.exe`、`sdclt.exe`、`slui.exe`、`computerdefaults.exe`、`taskmgr.exe` 可能声明 `autoElevate=true`；注意 `slui.exe` 虽然 `autoElevate=true` 但 `requestedExecutionLevel` 可为 `asInvoker`，`fodhelper.exe` 为 `requireAdministrator`。此项属文档核对，只读 manifest 即可验证，本卡未执行任何利用。
- 验证自动提升是否生效：在中完整性进程中启动目标程序，用 `whoami /groups` 看是否出现 `S-1-16-12288`（高完整性）且未弹 UAC 同意；应在隔离环境进行。
- 当前已是高完整性管理员时无从验证「中完整性 → 高完整性」的绕过；`UAC 绕过` 只在管理员批准模式、目标以中完整性运行时有意义。
- 自动提升对象的常见利用点是 `HKCU\Software\Classes` 下的协议/命令关联（如 `ms-settings`），可能触发自动提升程序读取用户可写配置；本卡未执行，需单独授权，不要在宿主上直接运行这些程序做验证。

## 对应检测观测

- 4688 显示 `fodhelper.exe`、`computerdefaults.exe` 等自动提升程序由非管理员父进程创建；`HKCU\Software\Classes\ms-settings` 等键写入见 4657（需开启审核）。
- 进程完整性级别变化与 `consent.exe` 是否启动；`consent.exe` 未启动却出现高完整性子进程是重点关联。
- 本卡未执行利用，不产生对应日志；分析时结合 Sysmon 进程创建与注册表事件。

## 相关

- 同一批次：[Windows令牌.md](Windows令牌.md)、[任务与COM.md](任务与COM.md)
- 检测规则：[Sysmon日志采集](../../../../检测响应/Sysmon日志采集/README.md)、[Windows审计证据](../../../../检测响应/Windows审计证据/README.md)

## 来源与许可

- Windows 自带 `reg.exe`；Sigcheck 2.9x（Sysinternals，Microsoft 许可）；项目自行补写，MIT 许可。
- 卡片只保留配置读取、清单核对命令与判读，不含单机输出记录。
