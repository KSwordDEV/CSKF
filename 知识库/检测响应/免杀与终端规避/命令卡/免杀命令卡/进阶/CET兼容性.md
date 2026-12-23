# Shadow Stack / CET 兼容性（R-EVA2-16）

> 证据状态：靶场实测（本机只读）；适用范围：Windows 10/11 与支持 CET/Shadow Stack 的 x64 CPU。本文是机制与验证文档，测试仅在隔离环境进行。

## 机制与冲突点

CET（Intel Control-flow Enforcement Technology）和 AMD Shadow Stack 都为返回地址提供硬件保护的影子栈。常规 `call` 会在普通栈和影子栈同时记录返回地址，`ret` 会比较两者；如果普通栈上的返回地址被改写、伪造或与影子栈不一致，处理器会产生控制保护异常并终止执行。Windows 把用户态支持称为 Hardware-enforced Stack Protection，通常按进程或系统策略启用，并通过 `Get-ProcessMitigation` 的 `UserShadowStack` 系列字段展示；内核态影子栈属于另一组策略。

对间接系统调用和栈伪造的影响：

- **indirect syscall**：如果代码按正常调用约定进入 `syscall; ret` 桩，返回地址由硬件和普通调用链共同维护，通常可与影子栈共存；如果通过栈迁移、伪造返回地址、异常处理或 `jmp` 链跳过正常调用边界，则可能触发返回地址校验失败。
- **stack spoof**：通过伪造栈帧、改写返回地址或构造假调用链来隐藏调用来源的做法，与影子栈的返回地址一致性检查直接冲突。影子栈启用时，伪造的返回地址无法同时写入受保护的影子栈，相关调用或返回可能被终止；严格模式下未启用 CET 的二进制也可能被阻止。
- **异常与兼容性**：JIT、动态代码、旧编译器生成的异常展开信息、异常处理链和未按 CET 约定编译的模块可能产生兼容性问题。应按操作系统版本、CPU 特性、进程策略和二进制特性逐项记录，不能只根据“CPU 支持 CET”推断进程一定启用或一定拦截。

## 本机只读验证

以下命令在 Windows 10 Pro 19045、PowerShell 7（`pwsh`）、非提权会话中执行，只读取策略与硬件字段：

```powershell
Get-ProcessMitigation -System | Select-Object -ExpandProperty UserShadowStack
```

本机返回 `OverrideUserShadowStack`、`UserShadowStack`、`UserShadowStackStrictMode`、`AuditUserShadowStack`、`SetContextIpValidation`、`AuditSetContextIpValidation`、`BlockNonCetBinaries`、`BlockNonCetBinariesNonEhcont`、`AuditBlockNonCetBinaries` 等字段，值均为 `NOTSET`。`Get-ProcessMitigation -System` 可用，说明本机有 ProcessMitigations 模块并支持读取系统策略。

```powershell
Get-ProcessMitigation -Id $PID | Select-Object -ExpandProperty UserShadowStack
```

本机当前 `pwsh` 进程的 `Source` 为 `Running Process`，上述 Shadow Stack 字段均为 `OFF`。`Get-ProcessMitigation -Name powershell.exe` 在本机没有返回进程项，说明查询名称和实际运行的进程名应一致。

```powershell
Get-CimInstance Win32_Processor | Select-Object Name,Manufacturer
Get-CimInstance Win32_DeviceGuard -Namespace root\Microsoft\Windows\DeviceGuard | Select-Object VirtualizationBasedSecurityStatus,SecurityServicesConfigured,SecurityServicesRunning
```

本机 CPU 为 AMD64 处理器；`VirtualizationBasedSecurityStatus` 为 `2`，`SecurityServicesConfigured` 和 `SecurityServicesRunning` 均为 `{0}`，即 VBS 状态字段可用但本机未见 HVCI 等安全服务运行。`HKLM:\SYSTEM\CurrentControlSet\Control\DeviceGuard\Scenarios\KernelShadowStacks` 在本机未查询到配置值；不能据此推断其他主机没有内核影子栈策略。

```powershell
Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\DeviceGuard\Scenarios\KernelShadowStacks' -ErrorAction SilentlyContinue
Get-Command Get-ProcessMitigation -Syntax
```

本机可列出 `-System`、`-Id`、`-Name`、`-RunningProcesses`、`-RegistryConfigFilePath` 和 `-FullPolicy` 等参数。文档中常见的启用命令（如 `Set-ProcessMitigation -Name <APP_EXE> -Enable UserShadowStack`，占位符 `<APP_EXE>` 表示目标可执行文件路径）需要管理员权限并受操作系统版本、CPU 和策略支持，本机未执行；不要把文档命令当作本机实测结果。

## 判读与适用边界

- 先确认 `Get-ProcessMitigation -System` 和进程级 `UserShadowStack` 不是 `NOTSET`/`OFF`，再讨论影子栈是否实际启用；若全部为 `NOTSET`，本机只能证明读取路径可用。
- 状态名字段在不同 Windows 版本和模块版本下可能不同；Windows 10 19045 暴露字段不代表具有与 Windows 11 相同的硬件强制栈保护能力，应以目标系统实际策略和微软文档为准。
- 记录 CPU 型号、OS 版本、VBS/DeviceGuard 状态、进程名、进程架构、策略来源和实际退出/崩溃现象。只有观察进程终止、事件日志或控制保护异常时，才可说明影子栈与测试样本发生冲突。
- 涉及间接系统调用或栈伪造的验证应放在可回滚隔离快照中，先保存普通调用基线，再记录启用相关策略后的差异；不要在生产主机上修改系统级 mitigation。

## 预期输出与失败分支

- 本机实测：`Get-ProcessMitigation -System` 返回完整字段并显示 `NOTSET`；`Get-ProcessMitigation -Id $PID` 返回当前 `pwsh` 进程 `OFF`；CPU 与 DeviceGuard 查询成功；未发现 `KernelShadowStacks` 配置值。
- 常见失败：系统没有 ProcessMitigations 模块；非管理员读取某些策略或注册表受限；`-Name` 与实际进程名不一致；Windows 版本不支持硬件影子栈；VBS 状态与安全服务字段为空；管理员修改策略后需要重启程序或系统才生效。
- 若进程以控制保护异常终止，应同时保留退出码、事件日志、样本哈希、OS/CPU 版本和策略快照；仅凭退出非零不能证明由 CET 触发。

## 对应检测观测

- Windows 进程创建与控制保护事件、Application/System 日志中的崩溃记录、Windows Defender/EDR 的进程终止与模块加载遥测；启用审计模式时可能出现与未启用 CET 二进制相关的审计记录。
- 端点侧关注进程影像的 CET/ EHCONT 兼容标记、加载模块是否支持影子栈、策略变更事件与用户态异常；Sysmon 进程创建/映像加载可补充父子进程和模块信息。
- 检测规则应区分“策略启用但样本兼容”“策略启用且样本因影子栈不兼容终止”“策略未启用/审计模式”三种状态，避免只按 CPU 型号或单一注册表值告警。

## 来源与许可

- 项目自行补写，MIT 许可；本机只读命令在 Windows 10 Pro 19045、PowerShell 7.4 与 ProcessMitigations 模块中执行。
- Intel CET、AMD Shadow Stack、Windows Hardware-enforced Stack Protection、WDAC/DeviceGuard 和 ProcessMitigations 行为参考 Intel、AMD 与 Microsoft 公开文档；具体启用条件和版本支持以目标系统文档为准。
- 相关文档：[README.md](README.md)、[PE混淆.md](../PE混淆.md)、[静态扫描.md](../静态扫描.md)、[免杀与终端规避](../../../README.md)、[RED-HANDOFF](../../../../../../RED-HANDOFF.md)。
