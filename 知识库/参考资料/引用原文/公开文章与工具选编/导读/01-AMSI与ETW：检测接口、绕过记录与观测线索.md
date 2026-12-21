# AMSI 与 ETW：检测接口、公开绕过记录与观测线索

本页是本库自写的导读与注释，拆解对象为 [PayloadsAllTheThings：Windows - AMSI Bypass](<../PayloadsAllTheThings/Windows - AMSI Bypass.md>) 与 [Empire：Bypasses](../Empire/docs/settings/bypasses.md) 中的记录，并对照微软官方文档 [AMSI 门户](../../../../检测响应/终端检测机制官方文档/MicrosoftDocs-win32/desktop-src/AMSI/antimalware-scan-interface-portal.md)、[AMSI 如何帮助防御恶意软件](../../../../检测响应/终端检测机制官方文档/MicrosoftDocs-win32/desktop-src/AMSI/how-amsi-helps.md)、[ETW 概览](../../../../检测响应/终端检测机制官方文档/MicrosoftDocs-win32/desktop-src/ETW/about-event-tracing.md) 和 [ATT&CK T1685：Disable or Modify Tools](../MITRE-ATTACK/网页转换稿/T1685.md)。

原文里的代码属于公开的绕过记录，本页把它拆成独立片段并逐行说明其依赖、可观察结果和检测线索；**本库没有在真实终端或生产环境运行这些片段，也不对其在特定产品版本上的效果作结论**。需要复现时只在自有、可回滚的隔离虚拟机快照内进行，结束后回滚快照。

## 1. AMSI 的调用链与绕过对象

以下流程根据微软官方文档 [how-amsi-helps.md](../../../../检测响应/终端检测机制官方文档/MicrosoftDocs-win32/desktop-src/AMSI/how-amsi-helps.md) 与 [antimalware-scan-interface-functions.md](../../../../检测响应/终端检测机制官方文档/MicrosoftDocs-win32/desktop-src/AMSI/antimalware-scan-interface-functions.md) 概括，属于本库对官方说明的整理：

1. 脚本宿主（`powershell.exe`、`wscript.exe`/`cscript.exe`、Office VBA、.NET 程序集等）在把脚本或宏交给执行引擎之前，调用 `AmsiInitialize` 取得 AMSI 上下文。
2. 扫描时调用 `AmsiScanBuffer` 或 `AmsiScanString`，传入内容缓冲区与会话；AMSI 把内容转发给已注册的反恶意软件提供程序（如 Microsoft Defender）。
3. 提供程序返回判定，调用方用 `AmsiResultIsMalware` 等宏解释结果。原文的 `how-amsi-helps.md` 说明编码脚本会被解码后再提交扫描，所以“Base64 编码”本身不是绕过，只改变提交给 AMSI 的时机与形态。
4. `AmsiOpenSession`/`AmsiCloseSession` 把多次扫描归入一个会话；实例化提供程序的接口是 `IAntimalwareProvider`（列于官方 [interfaces 页](../../../../检测响应/终端检测机制官方文档/MicrosoftDocs-win32/desktop-src/AMSI/antimalware-scan-interface-interfaces.md)）。

因此公开记录里的绕过点集中在三类：让 `AmsiScanBuffer` 返回“未检出”、让 PowerShell 的 `AmsiUtils` 认为初始化失败而不再调用 AMSI、改掉脚本宿主本地缓存的日志/扫描策略。下面按原文顺序拆解。

## 2. 片段一：`AmsiScanBuffer` 内存补丁（rasta-mouse 版本）

来源：`PayloadsAllTheThings/Windows - AMSI Bypass.md` 第 50–79 行“Patching amsi.dll AmsiScanBuffer by rasta-mouse”小节。代码块正文与上游一致，`#` 注释行为本库补写，不是上游内容。

前提条件：Windows x64 进程、已加载 `amsi.dll`、PowerShell 5.1 且处于 FullLanguage 语言模式（`Add-Type` 可编译 C#）；进程对 `amsi.dll` 代码页有写入权限（同一用户态进程内通常满足，不要求管理员）。Constrained Language Mode、AppLocker/WDAC 对 `Add-Type` 或程序集加载的限制会让片段在第一步就失败。版本差异：该记录面向使用 `AmsiScanBuffer` 导出的 `amsi.dll`；PowerShell 7.x 的托管层与 5.1 不同，不能把 PowerShell 5.1 的观察直接套到 7.x，须另查该版本的 AMSI 调用路径。

```ps1
$Win32 = @"

using System;
using System.Runtime.InteropServices;

public class Win32 {

    [DllImport("kernel32")]
    public static extern IntPtr GetProcAddress(IntPtr hModule, string procName);

    [DllImport("kernel32")]
    public static extern IntPtr LoadLibrary(string name);

    [DllImport("kernel32")]
    public static extern bool VirtualProtect(IntPtr lpAddress, UIntPtr dwSize, uint flNewProtect, out uint lpflOldProtect);

}
"@

Add-Type $Win32

$LoadLibrary = [Win32]::LoadLibrary("am" + "si.dll")
$Address = [Win32]::GetProcAddress($LoadLibrary, "Amsi" + "Scan" + "Buffer")
$p = 0
[Win32]::VirtualProtect($Address, [uint32]5, 0x40, [ref]$p)
$Patch = [Byte[]] (0xB8, 0x57, 0x00, 0x07, 0x80, 0xC3)
[System.Runtime.InteropServices.Marshal]::Copy($Patch, 0, $Address, 6)
```

逐项说明（本库补写）：

- `[DllImport("kernel32")]` 三个声明分别对应 `GetProcAddress`、`LoadLibrary` 与 `VirtualProtect`；在 64 位进程中 `HMODULE`/地址用 `IntPtr` 承载，`dwSize` 用 `UIntPtr`，`lpflOldProtect` 用 `out uint` 接收旧保护属性。
- `Add-Type $Win32` 在当前 PowerShell 进程内用 Roslyn/CodeDom 编译并加载 `Win32` 类；这一步本身会留下程序集加载与编译行为（见检测线索）。
- `LoadLibrary("am" + "si.dll")`：运行期拼接模块名，得到的仍是进程已加载的 `amsi.dll` 句柄；拼接只回避静态字符串匹配，不改变调用对象。
- `GetProcAddress($LoadLibrary, "Amsi" + "Scan" + "Buffer")`：取 `AmsiScanBuffer` 在本进程中的实际地址，后续写入作用于**当前进程**映射的 `amsi.dll` 代码页，不改磁盘文件。
- `VirtualProtect($Address, 5, 0x40, [ref]$p)`：`0x40` 是 `PAGE_EXECUTE_READWRITE`，把起始地址所在页改为可写；Windows 按页授予保护，所以长度为 5 的请求实际覆盖整页，随后写入 6 个字节仍然有效。`$p` 返回旧的保护值，原文没有恢复它。
- `0xB8, 0x57, 0x00, 0x07, 0x80` 是 x64 的 `mov eax, 0x80070057`：让函数以 `E_INVALIDARG`（`0x80070057`）返回；`0xC3` 是 `ret`。调用方收到非 `S_OK` 的 HRESULT 后不再按“恶意”处理，“未检出”来自错误返回路径，而不是扫描结果为干净。
- `Marshal.Copy($Patch, 0, $Address, 6)` 把 6 字节写到函数入口；`VirtualProtect` 请求的是 5 字节而这里写 6 字节，是因页粒度保护仍然可写，属于该片段的写法特征，不应误读为只改 5 字节。
- 影响范围仅当前进程，进程退出即消失；没有改注册表或磁盘，因此不存在“卸载”步骤，回滚方式是结束进程或回滚虚拟机快照。

预期观察（待验证项，不是本库结论）：在启用 AMSI 的测试机上，先记录未修改时的拦截结果，再在同一会话执行片段，观察后续提交给 AMSI 的内容是否仍触发拦截。来源页面只给出代码与“可用/已失效”的简短注记，没有版本矩阵与实验记录；这些结果须由使用者在隔离环境自行记录，并与产品版本、PowerShell 版本、AMSI 提供程序版本一起保存。

检测线索：

- **内存改动**：`amsi.dll` 的 `.text` 区段从 `RX` 变为 `RWX`，或内存字节与磁盘 `C:\Windows\System32\amsi.dll` 不一致；`VirtualProtect` 对系统 DLL 代码页的调用可由内核回调、EDR 内存扫描或调用栈采集发现。
- **脚本内容**：开启 PowerShell ScriptBlock Logging（事件 4104）时，片段本身在改内存前已被记录，日志里会出现 `AmsiScanBuffer`、`VirtualProtect`、`Add-Type`、拼接字符串等特征；原文随后演示了关闭 4104 的写法（见第 4 节），所以“4104 缺失”本身就是信号。
- **AMSI 遥测缺失**：同一主机后续脚本运行不再产生提供程序的扫描事件，或 `Add-Type` 之后 AMSI 相关事件突然中断；把 PowerShell 操作日志、AMSI 提供程序日志与进程启动记录按时间对齐。
- **缓解与阻止**：Constrained Language Mode、AppLocker/WDAC 允许列表、禁用 `Add-Type` 类程序集加载、开启 EDR 的 AMSI 防篡改/内存扫描。ATT&CK 将此类行为归入 [T1685 Disable or Modify Tools](../MITRE-ATTACK/网页转换稿/T1685.md)，其检测策略 DET0497/AN1369 描述为“工具被终止、服务被停止、注册表或排除项被改、遥测异常缺失”的组合。

## 3. 片段二：改写 PowerShell 的 `AmsiUtils` 字段

来源：同一原文第 242–258 行“Using Matt Graebers Reflection method”“…with WMF5 autologging bypass”“Using Matt Graebers second Reflection method”三个小节。第一个片段如下（上游原文，无本库改动）：

```ps1
[Ref].Assembly.GetType('System.Management.Automation.AmsiUtils').GetField('amsiInitFailed','NonPublic,Static').SetValue($null,$true)
```

第二个片段把 `GetField`、`GetType` 等词拆成字符串拼接并用委托调用，第三段把 `amsiContext` 指向一个固定地址：

```ps1
[Runtime.InteropServices.Marshal]::WriteInt32([Ref].Assembly.GetType('System.Management.Automation.AmsiUtils').GetField('amsiContext',[Reflection.BindingFlags]'NonPublic,Static').GetValue($null),0x41414141)
```

逐项说明（本库补写）：

- `[Ref].Assembly` 取得当前 PowerShell 引擎程序集 `System.Management.Automation`；`GetType('...AmsiUtils')` 与 `GetField('amsiInitFailed', 'NonPublic,Static')` 用反射访问 .NET 私有静态字段。`SetValue($null, $true)` 把“AMSI 初始化失败”标志置真，后续脚本宿主不再调用 AMSI 扫描。
- 这是**版本相关**的内部字段：字段名与类型属于 PowerShell 5.1 的实现细节，不在公开 API 契约内；PowerShell 7.x 或补丁版本可能改名、移除或默认行为不同。来源没有给出适用版本表。
- 第二段把关键字拆成 `'GetFie'+'ld'`、`'Non'+'Public,Static'`、`'T'+'ype'` 等再拼回，目的是避开基于脚本文本的静态特征；反射调用本身不变。`[Delegate]::CreateDelegate` 让调用栈里不直接出现 `GetField` 方法名，但脚本块文本（4104）与程序集内反射行为仍可被抓到。
- 第三段 `WriteInt32(..., 0x41414141)` 把 `amsiContext` 指向的内存首 4 字节改成非法值，使后续 AMSI 调用异常或失败；`0x41414141` 是示意填充值。写的是当前进程内的托管对象所指内存，需要反射取得有效地址，写失败会抛异常。
- 运行前提：FullLanguage 模式。Constrained Language Mode 下 `[Ref].Assembly`、非公开成员访问与 `Add-Type` 都被限制；若组织通过应用控制策略强制 CLM，这一段会在反射处失败。

预期观察与局限：第 2 节的检测线索同样适用，且 4104 文本中会出现 `AmsiUtils`、`amsiInitFailed`、`amsiContext` 等字段名（除非日志已被关闭）。修改只在当前 PowerShell 进程生效，关闭会话即恢复；对随后启动的新 `powershell.exe` 不生效。

## 4. 片段三：改本地缓存的脚本块日志设置

来源：同一原文第 203–212 行“Disable Script Logging”小节。这段不是内存补丁，而是改当前会话里 PowerShell 读取的策略缓存：

```ps1
$settings = [Ref].Assembly.GetType("System.Management.Automation.Utils").GetField("cachedGroupPolicySettings","NonPublic,Static").GetValue($null);
$settings["HKEY_LOCAL_MACHINE\Software\Policies\Microsoft\Windows\PowerShell\ScriptBlockLogging"] = @{}
$settings["HKEY_LOCAL_MACHINE\Software\Policies\Microsoft\Windows\PowerShell\ScriptBlockLogging"].Add("EnableScriptBlockLogging", "0")
```

同一小节还给出重置 `ScriptBlock` 类型 `signatures` 字段的写法：

```ps1
[Ref].Assembly.GetType("System.Management.Automation.ScriptBlock").GetField("signatures","NonPublic,static").SetValue($null, (New-Object 'System.Collections.Generic.HashSet[string]'))
```

逐项说明（本库补写）：

- `cachedGroupPolicySettings` 是 PowerShell 5.1 中缓存注册表组策略的静态字典；片段取到该字典后，把 `ScriptBlockLogging` 键覆盖为空表并写入 `EnableScriptBlockLogging = "0"`。它**不改注册表**，只影响当前进程后续读取的策略值，所以重启进程或重新读取策略后会恢复。
- 因此事件 4104 的缺失可能来自策略本身被 GPO 关闭，也可能来自进程内缓存被改；区分方法是核对主机注册表 `HKLM\Software\Policies\Microsoft\Windows\PowerShell\ScriptBlockLogging` 的实际值与 GPO 结果，再看同一时间段其他 PowerShell 进程是否仍有 4104。
- 第二个片段把 `ScriptBlock` 的签名字段换成空集合，属于 PowerShell 5.1 内部实现细节，版本与补丁状态相关，来源未注明适用范围。
- 原文中紧邻的“Forcing an error”片段（`AllocHGlobal(9076)` 后把 `amsiSession`/`amsiContext` 置空）走的是让 AMSI 初始化失败的另一条路径，和本节同属“脚本层改写进程内状态”，检测线索一致：4104 出现 `AmsiUtils`/`cachedGroupPolicySettings`、日志中断、AMSI 遥测缺失。

## 5. ETW：绕过记录对应的遥测层

Empire 的 [Bypasses](../Empire/docs/settings/bypasses.md) 表把多个绕过项按语言分类，其中 PowerShell 条目 `etw` 的上游描述是 “Disables ETW logging via reflection”，`ScriptBlockLogBypass` 是 “Disables ScriptBlock logging”；同一表还列出 `mattifestation`（反射关闭 AMSI）、`Liberman`（AMSI 缓冲区补丁）、`RastaMouse`（AMSI 内存补丁）和 `SafeChecksPS`/`SafeChecksPython`。该文件只给出名称、语言与一句用途，没有给出实现代码或有效性数据，因此本页不能据此推断具体 API 调用。

ETW 的角色以官方原文为准（见 [ETW 概览](../../../../检测响应/终端检测机制官方文档/MicrosoftDocs-win32/desktop-src/ETW/about-event-tracing.md) 与 [ETW 会话](../../../../检测响应/终端检测机制官方文档/MicrosoftDocs-win32/desktop-src/ETW/event-tracing-sessions.md)）：

- ETW 由提供程序（Provider）写事件、控制器配置会话、消费者读取事件三部分组成；事件只有在该提供程序被启用且存在会话/消费端时才落盘或被采集。
- 许多终端检测依赖 ETW 事件（包括 PowerShell 的提供程序与 Sysmon 的部分事件源）；因此“某类事件在日志里没有”可能表示行为未发生、提供程序未启用、会话未开，或采集链路被改动，需要和同一时段的其他数据源对照。
- ATT&CK [T1685](../MITRE-ATTACK/网页转换稿/T1685.md) 的检测策略 DET0497 把“Sysmon 注册表键被改、服务被停止、排除项被修改、遥测异常缺失”列为同一类行为的观测点；官方原文没有提供 ETW 补丁的实现，本库也不补写可操作的未公开细节。

对照检查建议（本库补写）：在同一隔离环境中同时记录 PowerShell 4104、AMSI 提供程序事件、Sysmon 进程/网络事件和 EDR 自身遥测，对同一测试动作的时间窗比较哪一层先缺失；只凭单一日志的空白不下“绕过成功”的结论。

## 6. 版本条件、清理与边界汇总

| 机制 | 生效范围 | 典型前提 | 结束方式 | 主要观测点 |
| --- | --- | --- | --- | --- |
| `AmsiScanBuffer` 入口补丁 | 当前进程 | x64、FullLanguage、可写代码页 | 退出进程或回滚快照 | 代码页保护变化、与磁盘 DLL 不一致、4104 文本 |
| `AmsiUtils` 反射字段改写 | 当前 PowerShell 进程 | PowerShell 5.1 内部字段、FullLanguage | 关闭会话 | 4104 中的 `AmsiUtils`/`amsiInitFailed`、AMSI 遥测缺失 |
| 本地策略缓存改写 | 当前 PowerShell 进程（不改注册表） | 反射访问非公开静态字段 | 重启进程或重置会话 | 4104 缺失但与注册表 GPO 值不符 |
| ETW 层干扰（Empire 条目标注） | 取决于提供程序与会话 | 上游未给出实现 | 上游未给出 | 事件缺失、与其他数据源不一致 |

- **来源声明**：第 2–4 节代码与代码中的注释性文字取自 PayloadsAllTheThings 固定提交 `46208ca8` 的 `Windows - AMSI Bypass.md`；Empire 绕过条目取自 Empire `51d6a6a5` 的 `docs/settings/bypasses.md`。上游对部分片段标注 “Not Working anymore”“there was a patch for it”，说明这些记录有失效历史，不能当作当前版本的有效性结论。
- **本库补写**：调用链整理、逐行说明、检测线索、版本限制与清理表。未运行、未验证绕过效果。
- **检测关联**：Sigma 规则入口见 [Sigma 规则](../../../../检测响应/Sigma规则/README.md) 与 [为 4688 PowerShell 筛选规则写清 Sigma 字段前提](../../../../检测响应/Sigma规则/为 4688 PowerShell 筛选规则写清 Sigma 字段前提.md)；YARA 规则入口见 [YARA 文件规则](../../../../检测响应/YARA文件规则/README.md)；Sysmon 采集配置见 [Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)。PowerShell 脚本块、AMSI 缺失与内存改写的组合判断可归入 [免杀与终端规避](../../../../检测响应/免杀与终端规避/README.md) 的测试记录。
