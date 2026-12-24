# Windows 安全缓解与遥测变化核对清单

> 证据状态：**文档核对**。本页按微软官方文档与库内既有检测映射整理 AMSI/ETW 新 Provider、CET/Shadow Stack、HVCI、Smart App Control、EDR 用户态钩子与 ETW-TI 消费面的核对口径，并标出对库内既有卡的影响与 ATT&CK 回填注意事项。未在本机开启或关闭上述缓解，未采集实机事件；策略字段与事件号以目标 Windows 版本与官方清单为准。

## 1. 用途与核对纪律

Windows 客户端与服务器的安全缓解与遥测面随版本持续变化，写规避卡或检测规则前必须先确认「目标版本是否真的启用、该机制作用在哪一层、库内既有卡哪些结论需要限定」。本页只做核对清单与影响分析，不提供绕过步骤，也不改写已有卡。

三条纪律：

1. **分层不混淆**：HVCI（内存完整性）保护内核代码页与内核态加载约束，不直接约束用户态 `amsi.dll` 的字节补丁；CET/Shadow Stack 作用于返回地址一致性与间接调用目标，影响栈伪造与依赖手写返回槽的链；Smart App Control 作用于进程启动前的信任/策略判定；ETW-TI 是内核态遥测、由受保护用户态服务消费。不能把「CPU 支持」当成「进程已启用」，也不能把「某层被影响」推论为「全部遥测失效」。
2. **官方来源优先**：每条核对项都要对应到微软官方文档/API 或目标版本策略查询路径；公开逆向共识（如 `ntdll!EtwEventWrite` 调用分层）单独标注，不当作官方契约。
3. **证据状态与 ATT&CK 编号不冒充**：未执行核对的项写「待核实」，不填实测值；编号写「写卡时核对」并注明版本号，不凭记忆批量回填。

## 2. 官方文档核对清单

| 主题 | 官方核对入口与查询口径 | 核对要点 | 对库内既有卡的影响 | 证据状态 |
| --- | --- | --- | --- | --- |
| AMSI Provider 与注册表 | `Microsoft-Antimalware-Scan-Interface` Provider；`HKLM\Software\Microsoft\AMSI\Providers\{GUID}`、`HKLM\Software\Wow6432Node\Microsoft\AMSI\Providers\{GUID}`、`HKLM\Software\Microsoft\AMSI\FeatureBits`；`Microsoft-Windows-CodeIntegrity/Verbose` 3040/3041；Defender 1116/1117 | Provider 是否签名（1903+ `FeatureBits` 位语义）、Analytic 通道 `Amsi_Init`/`AmsiScanBuffer-<hr>` 是否开启、`amsi.dll` 实际加载路径；不同宿主（PowerShell、Office、脚本宿主）是否集成 AMSI | [AmsiScanBuffer补丁.md](AMSI/AmsiScanBuffer补丁.md)、[AMSI反射降级.md](AMSI/AMSI反射降级.md) 的检测观测依赖 Analytic 与 4104；详见 [AMSI 检测映射](../../../终端检测机制深挖/AMSI架构与绕过/检测映射.md) | 文档核对 |
| AMSI/ETW 新 Provider 与 TraceLogging | 目标版本 `wevtutil gp` / `logman query providers` / `Get-WinEvent -ListProvider` 清单；`EventRegister` 返回的 RegHandle 与 provider traits；`EventWriteEx` 的 `EVENT_WRITE_FLAG_INPRIVATE` 与会话 `EVENT_ENABLE_PROPERTY_EXCLUDE_INPRIVATE`、`EventWriteEx` Filter | 清单型/TraceLogging Provider 最多 8 个并发会话，classic（MOF/WPP）只能 1 个；「采集器开着但收不到事件」可能是 INPRIVATE/Filter 排除，而非补丁；新增 Provider 名称与关键字按目标版本核对 | [EtwEventWrite补丁.md](ETW/EtwEventWrite补丁.md)、[NtTraceEvent与EtwEventWriteFull.md](ETW/NtTraceEvent与EtwEventWriteFull.md) 的「受影响/不受影响 Provider 表」须补注「按目标版本清单核对」；见 [ETW 检测映射](../../../终端检测机制深挖/ETW架构与绕过/检测映射.md) 2.2、2.4 | 文档核对 |
| ETW-TI（`Microsoft-Windows-Threat-Intelligence`） | Provider GUID `{F4E1897C-BB5D-5668-F1D8-040F4D8DD344}`；`StartTraceW`/`EnableTraceEx2`/`OpenTraceW`/`ProcessTrace` 与 `PS_PROTECTED_ANTIMALWARE_LIGHT` 权限要求；库内 [EtwTiViewer 拆解注释](../../../终端检测机制深挖/内核回调与驱动检测/拆解注释/04-EtwTiViewer-ETW-TI消费与驱动转发.md) | 内核发射、需 PPL 反恶意软件消费方；Task/Keyword 映射属「上游代码所述」，随版本清单变化；普通管理员会话订阅失败应记为覆盖缺口 | 上述两张 ETW 补丁卡均指出 ETW-TI 不受用户态 `EtwEventWrite` 补丁影响；只读观测示例见 [新Provider与ETW-TI消费面.md](ETW/新Provider与ETW-TI消费面.md) | 文档核对 |
| CET / Shadow Stack（用户态） | `Get-ProcessMitigation -System` 与 `-Id <PID>` / `-Name <PROC>` 的 `UserShadowStack` 系列：`UserShadowStack`、`UserShadowStackStrictMode`、`AuditUserShadowStack`、`SetContextIpValidation`、`BlockNonCetBinaries`、`BlockNonCetBinariesNonEhcont`；内核影子栈 `HKLM:\SYSTEM\CurrentControlSet\Control\DeviceGuard\Scenarios\KernelShadowStacks` | 先区分 `NOTSET`/`OFF`/`ON`/`AUDIT` 与进程级策略；CPU 支持不等于策略启用；IBT 的 `endbr64` 与 EHCONT 兼容性；`SetContextIpValidation` 对 `NtSetContextThread`/`NtContinue` 类上下文切换的约束按目标版本核对。库内只读基线见 [CET兼容性.md](../../命令卡/免杀命令卡/进阶/CET兼容性.md)（Windows 10 Pro 19045 上字段均为 `NOTSET`/`OFF`） | [调用栈伪造.md](spoof/调用栈伪造.md)、[SysWhispers3直接与间接.md](syscall/SysWhispers3直接与间接.md)、[Ekko计时器.md](sleep/Ekko计时器.md)（`NtContinue` 链与手写栈槽）、[分页守卫按需解密执行.md](../../../../网络流量/控制通道与远程任务/代码卡/memory/分页守卫按需解密执行.md)（取指桩含 `endbr64`）均须先核对进程 CET 策略；启用影子栈时伪造返回地址会触发控制保护异常 | 文档核对 |
| HVCI / 内存完整性 / VBS | `Get-CimInstance Win32_DeviceGuard -Namespace root\Microsoft\Windows\DeviceGuard` 的 `VirtualizationBasedSecurityStatus`、`SecurityServicesConfigured`、`SecurityServicesRunning`；`Microsoft-Windows-CodeIntegrity` 与驱动签名策略 | 区分 VBS 状态与安全服务实际运行；HVCI 主要保护内核代码页与内核内存，不直接保护用户态 `amsi.dll`/`ntdll.dll` 页；驱动加载与内核回调类卡的适用前提随策略变化 | [AmsiScanBuffer补丁.md](AMSI/AmsiScanBuffer补丁.md) 已明确「HVCI 只保护内核代码页」；[ntdll重映射解除钩子.md](hook/ntdll重映射解除钩子.md) 与内核回调/驱动类卡需另行核对 HVCI、CIG/ACG 与驱动签名策略 | 文档核对 |
| Smart App Control（SAC） | Windows 11 的应用控制策略；`HKLM:\SYSTEM\CurrentControlSet\Control\CI\Policy` 下 `VerifiedAndReputablePolicyState` 等策略项、代码完整性事件；**取值语义与版本支持以微软官方文档核对** | 区分关闭/评估/强制模式；SAC 在启动阶段拦截不受信任或未签名代码，影响「自备测试程序是否能启动」，不等于运行时遥测消失；只可在隔离机按官方方式核对，不写绕过步骤 | 影响所有需要执行自备 EXE/DLL 的卡（加载器、注入端、睡眠与内存混淆对照程序）；写卡前提应补「目标机 SAC 状态已核对」，失败按策略拒绝记录而非判技术失效 | 文档核对（策略取值待核实） |
| ACG / CIG / 动态代码策略 | `Get-ProcessMitigation -Id <PID>` 的 `DynamicCode`、`BinarySignature`、`MicrosoftSignedOnly`、`AllowStoreSignedBinaries`；`ProcessDynamicCodePolicy` | 决定私有内存能否转为可执行、`VirtualProtect`/`NtProtectVirtualMemory` 是否返回拒绝；与 HVCI 不同，作用于用户态动态代码生成 | [分页守卫按需解密执行.md](../../../../网络流量/控制通道与远程任务/代码卡/memory/分页守卫按需解密执行.md)、[Ekko计时器.md](sleep/Ekko计时器.md)、[Foliage与Fiber.md](sleep/Foliage与Fiber.md) 与 [反射式DLL加载.md](../注入/反射式DLL加载.md) 的页保护翻转前提 | 文档核对 |
| EDR 用户态新钩子与用户态 ETW-TI 消费面 | 目标 EDR 的 `ntdll`/`kernelbase` 入口钩子清单、模块与签名；ETW-TI 由内核发射、由具备 PPL 反恶意软件身份的用户态代理服务消费；Sysmon 与内核回调作为独立层 | 区分「EDR 用户态钩子」（易被去钩/重映射影响，见 [用户态钩子与解除检测映射](../../../终端检测机制深挖/用户态钩子与解除/检测映射.md)）与「用户态代理消费 ETW-TI」（其事件源在内核，普通用户态补丁不影响）；不要混称「用户态 ETW-TI」为可由普通进程直接订阅的 Provider | [ntdll重映射解除钩子.md](hook/ntdll重映射解除钩子.md)、[SysWhispers3直接与间接.md](syscall/SysWhispers3直接与间接.md)、[SSN解析.md](syscall/SSN解析.md) 的「只影响用户态钩子」结论需补注 ETW-TI/内核回调仍有效；[检测映射-主机与内存.md](../检测映射-主机与内存.md) 3.5 节已列 ETW-TI 权限缺口 | 文档核对 |

## 3. 对既有 AMSI/ETW 卡的影响与回填口径

| 既有卡 | 本次核对的主要影响 | 回填与写卡动作 |
| --- | --- | --- |
| [AmsiScanBuffer补丁.md](AMSI/AmsiScanBuffer补丁.md) | 依赖 Analytic `Amsi_Init` 状态事件与 4104；HVCI 不约束用户态 `amsi.dll` 补丁；ACG/CIG、SAC 改变自备程序能否执行 | 不改写原卡；新卡说明「补丁前先核对 Analytic 通道与宿主 AMSI 集成」，ATT&CK 沿用 `T1562.001`（v20 核对），新编号写卡时核对 |
| [AMSI反射降级.md](AMSI/AMSI反射降级.md) | 新版本 PowerShell 7/.NET 与 AMSI Provider 签名检查状态影响初始化失败分支 | 不改写原卡；在核对清单中登记 PowerShell 版本与 `FeatureBits` |
| [EtwEventWrite补丁.md](ETW/EtwEventWrite补丁.md) | 新增 Provider 清单随版本变化；`EventWriteEx` INPRIVATE/Filter 与 EventPipe 可造成「无事件」的多种解释；ETW-TI 不受同进程用户态补丁影响 | 不改写原卡；新卡 [新Provider与ETW-TI消费面.md](ETW/新Provider与ETW-TI消费面.md) 提供只读观测；ATT&CK 沿用 `T1562.001` |
| [NtTraceEvent与EtwEventWriteFull.md](ETW/NtTraceEvent与EtwEventWriteFull.md) | 出口变体与内核 TI 的分层须按目标构建符号核对 | 不改写原卡；登记构建号与导出清单核对日期 |
| [ntdll重映射解除钩子.md](hook/ntdll重映射解除钩子.md)、[SysWhispers3直接与间接.md](syscall/SysWhispers3直接与间接.md)、[调用栈伪造.md](spoof/调用栈伪造.md) | CET/Shadow Stack 与 `SetContextIpValidation` 可能阻断栈伪造及上下文切换；EDR 多层钩子与内核层不受去钩影响 | 不改写原卡；执行前按第 2 节读取 `UserShadowStack` 与进程策略并记录 |

## 4. ATT&CK ID 回填注意事项

1. **以库内已核对版本为基线**：[检测映射-主机与内存.md](../检测映射-主机与内存.md) 3.6 节与 [ProcessGhosting.md](../注入/ProcessGhosting.md) 等既有卡按 MITRE ATT&CK v20（2026-12-22 核对）回填了 `T1055` 家族、`T1562`/`T1562.001`、`T1620`、`T1027`、`T1546.015` 等。新增卡优先沿用同一口径并注明「写卡时核对」。
2. **v19/v20 演进不凭记忆改旧卡**：Defense Evasion 拆分（Stealth/Defense Impairment 及 `T1684`/`T1682`/`T1683` 等新编号）与旧编号映射由 [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md) 的「ATT&CK 编号演进」行对应专门文档核对 MITRE 归档后统一处理；本页不批量改既有卡的 technique ID。
3. **回填三要素**：每张新卡在「对应检测观测」写明 technique ID、核对版本与日期、来源（MITRE 归档页面或未核对时的「写卡时核对」）。无法核对到 MITRE 归档时只写父技术或家族对照，并注明「不勾选子技术」。
4. **新增机制不等于新增编号**：HVCI/SAC/CET 状态变化属于「前提与覆盖边界」，不是独立 technique ID；只有实际防御削弱或规避行为（如 `T1562.001`）才回填。

## 5. 隔离核对顺序与恢复

1. 建立快照，导出 `Get-ProcessMitigation -System`、`Get-ProcessMitigation -Id <PID>`、`Get-CimInstance Win32_DeviceGuard`、`Get-WinEvent -ListProvider` 与 `logman query -ets` 基线到不入库的临时目录。
2. 逐项核对第 2 节清单，记录「版本/构建号、字段名、实际值（或 NOTSET/不可用）、来源命令」。只读核对不修改策略；若需启用审计模式或策略改动，只在快照内进行并写明恢复办法。
3. 与既有卡对照第 3 节影响表，标记需要补注版本边界的项；不直接更改既有卡正文。
4. 恢复：还原快照或策略导出，停止临时 ETW 会话，删除临时证据，核对无残留进程与服务。

## 6. 来源与许可

- 项目自行补写，MIT 许可；仅作官方文档核对清单与影响分析，不含绕过实现。
- 库内依据：[AmsiScanBuffer补丁.md](AMSI/AmsiScanBuffer补丁.md)、[AMSI反射降级.md](AMSI/AMSI反射降级.md)、[EtwEventWrite补丁.md](ETW/EtwEventWrite补丁.md)、[NtTraceEvent与EtwEventWriteFull.md](ETW/NtTraceEvent与EtwEventWriteFull.md)、[ntdll重映射解除钩子.md](hook/ntdll重映射解除钩子.md)、[SysWhispers3直接与间接.md](syscall/SysWhispers3直接与间接.md)、[SSN解析.md](syscall/SSN解析.md)、[调用栈伪造.md](spoof/调用栈伪造.md)、[Ekko计时器.md](sleep/Ekko计时器.md)、[Foliage与Fiber.md](sleep/Foliage与Fiber.md)、[新Provider与ETW-TI消费面.md](ETW/新Provider与ETW-TI消费面.md)、[检测映射-主机与内存.md](../检测映射-主机与内存.md)、[CET兼容性.md](../../命令卡/免杀命令卡/进阶/CET兼容性.md)、[AMSI 检测映射](../../../终端检测机制深挖/AMSI架构与绕过/检测映射.md)、[ETW 检测映射](../../../终端检测机制深挖/ETW架构与绕过/检测映射.md)、[用户态钩子与解除检测映射](../../../终端检测机制深挖/用户态钩子与解除/检测映射.md)、[EtwTiViewer 拆解注释](../../../终端检测机制深挖/内核回调与驱动检测/拆解注释/04-EtwTiViewer-ETW-TI消费与驱动转发.md)。
- 外部参考：Microsoft Learn 关于 AMSI、ETW/TraceLogging、EventPipe、CET/Hardware-enforced Stack Protection、VBS/HVCI、Smart App Control、ProcessMitigations 与 `Get-CimInstance Win32_DeviceGuard` 的官方文档；MITRE ATT&CK Enterprise 归档。具体字段与取值以目标版本文档为准，标「待核实」处不得当作确定事实。
- 取得时间：2026-12-24（静态整理）；适用条件：仅隔离授权靶场与自备测试程序，实施前核对目标版本策略。
