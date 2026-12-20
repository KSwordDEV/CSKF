# WMI 事件订阅与 COM 劫持：T1546.003、T1546.015 片段注释

T1546.003（Event Triggered Execution: Windows Management Instrumentation Event Subscription）的原子在 `root\subscription` 命名空间创建事件过滤器、消费者与绑定，使 WMI 在条件满足时替它拉起进程；T1546.015（Component Object Model Hijacking）的原子改写 `HKCU\Software\Classes\CLSID` 下的 `InprocServer32` 或 `TreatAs`，让某些程序在实例化指定 CLSID 时加载攻击者 DLL。两类都没有可执行文件自启动项，常出现在只检查 Run 键与服务的排查中被漏掉。

原文位置：[T1546.003.yaml](AtomicRedTeam/atomics/T1546.003/T1546.003.yaml)（173 行，4 个原子）、[T1546.015.yaml](AtomicRedTeam/atomics/T1546.015/T1546.015.yaml)（153 行，4 个原子）。行号为固定提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6` 的 YAML 行号；代码块摘自上游 `command` 字段，属于测试定义，未在本机执行。

## 原子：CommandLineEventConsumer 三元组（T1546.003 第 4 行定义，第 18 行命令）

```powershell
$FilterArgs = @{name='AtomicRedTeam-WMIPersistence-CommandLineEventConsumer-Example';
                EventNameSpace='root\CimV2';
                QueryLanguage="WQL";
                Query="SELECT * FROM __InstanceModificationEvent WITHIN 60 WHERE TargetInstance ISA 'Win32_PerfFormattedData_PerfOS_System' AND TargetInstance.SystemUpTime >= 240 AND TargetInstance.SystemUpTime < 325"};
$Filter=New-CimInstance -Namespace root/subscription -ClassName __EventFilter -Property $FilterArgs

$ConsumerArgs = @{name='AtomicRedTeam-WMIPersistence-CommandLineEventConsumer-Example';
                CommandLineTemplate="$($Env:SystemRoot)\System32\notepad.exe";}
$Consumer=New-CimInstance -Namespace root/subscription -ClassName CommandLineEventConsumer -Property $ConsumerArgs

$FilterToConsumerArgs = @{
Filter = [Ref] $Filter;
Consumer = [Ref] $Consumer;
}
$FilterToConsumerBinding = New-CimInstance -Namespace root/subscription -ClassName __FilterToConsumerBinding -Property $FilterToConsumerArgs
```

- 用途：WMI 永久事件订阅的三个对象——`__EventFilter` 定义触发条件，`CommandLineEventConsumer` 定义条件满足时运行的命令行，`__FilterToConsumerBinding` 把两者绑定。三者缺一不会触发。上游测试把命令行设为 `notepad.exe`，条件设为开机后 240–325 秒之间的系统运行时间样本。
- 适用与前提：windows、powershell，`elevation_required` 为 true；写 `root\subscription` 命名空间需要管理员（该命名空间默认只允许管理员）。永久订阅依赖 WMI 服务常驻。上游未限定版本；`New-CimInstance` 需要 PowerShell 3.0+ 与 CimCmdlets（Windows 8/Server 2012 起内置，Windows 7 需另装）。原子 2（第 43 行定义）用 `Set-WmiInstance` 与 `ActiveScriptEventConsumer` 达到同类效果。
- 参数：`EventNameSpace='root\CimV2'` 是查询目标命名空间；`Query` 是 WQL，`__InstanceModificationEvent` 配合 `WITHIN 60` 表示每 60 秒轮询一次，`SystemUpTime` 位于 240 到 325 秒之间时条件成立；`CommandLineTemplate` 是要启动的命令行；`[Ref]` 把前两个对象引用传给绑定。三个对象的 `name` 都取 `AtomicRedTeam-WMIPersistence-CommandLineEventConsumer-Example`，便于清理。
- 预期观察：`root\subscription` 下出现过滤器、消费者、绑定各一个；系统运行时间落入 240–325 秒窗口后的下一次轮询里，`WmiPrvSE.exe` 拉起 `notepad.exe`。因为窗口以秒计，测试可能在恰好错过时等到下次开机才触发。
- 检测线索：Sysmon 配置开启 WMI 事件采集时记录事件 ID 19（WmiEventFilter）、20（WmiEventConsumer）、21（WmiEventConsumerToFilter），配置见 [Sysmon 日志采集](../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md)；无 Sysmon 时 `wmic /namespace:\\root\subscription path __EventFilter get *`、`Get-WmiObject -Namespace root\subscription -Class __FilterToConsumerBinding` 可现场核查，进程侧看 `WmiPrvSE.exe` 子进程（4688，见 [Windows 审计证据](../../检测响应/Windows审计证据/README.md)）；离线取证看 `OBJECTS.DATA`，见 [Windows 取证痕迹手册](../../数字取证/Windows痕迹/Windows取证痕迹手册-Psmths/README.md)。
- 清理与回滚：第 34 行起的 `cleanup_command` 用 `Get-WmiObject -Namespace root/subscription -Class CommandLineEventConsumer -Filter "Name = 'AtomicRedTeam-WMIPersistence-CommandLineEventConsumer-Example'"` 取回消费者并删除，同时删除同名过滤器与绑定；清理顺序应先删绑定再删过滤器与消费者，否则会留下半套对象。

## 原子：mofcomp 加载 MOF 文件（T1546.003 第 85 行定义，第 120 行命令）

```powershell
#{mofcomp_path} "#{mof_file}"
```

- 用途：调用系统自带的 `mofcomp.exe` 编译并加载 MOF 文件，由 MOF 文件一次性定义事件过滤器、消费者与绑定。与逐条创建对象相比，MOF 方式更像“导入一份配置”。
- 适用与前提：windows、powershell，`elevation_required` 未设但注册 WMI 永久对象实际需要管理员权限，且 WMI 服务运行。默认 `mofcomp_path=c:\windows\system32\wbem\mofcomp.exe`、`mof_file=PathToAtomicsFolder\T1546.003\src\T1546.003.mof`；该 MOF 文件未随本主题归档，只保存了 YAML/Markdown。`mofcomp.exe` 自 Windows 2000 起随 WMI 提供。
- 参数：第一个参数是 MOF 路径；MOF 内的 `#pragma namespace`、`__EventFilter`、`CommandLineEventConsumer` 等实例定义执行全部动作。上游原子 4（第 130 行定义）用 PowerShell 直接 `Set-WmiInstance` 搭建 Turla 形态的“双过滤器 + Base64 编码 PowerShell”结构，可作为不依赖 MOF 的对照。
- 预期观察：`mofcomp` 输出编译成功信息，`root\subscription` 下出现 MOF 中定义的 `AtomicRedTeam_consumer` 等对象；条件满足时触发对应命令。
- 检测线索：`mofcomp.exe` 进程出现本身并不常见；Sysmon 19/20/21 同样能捕获 `mofcomp` 注册的对象；注意 `mofcomp` 会在 `%SystemRoot%\System32\wbem\Repository` 留下对象记录。规则前提与事件字段见 [Windows 审计证据](../../检测响应/Windows审计证据/README.md)。
- 清理与回滚：第 122 行起按名称删除 `AtomicRedTeam_consumer` 等消费者、`__EventFilter` 与绑定；因为对象由 MOF 一次性建立，清理需逐个核对类与名称，不能只删绑定。

## 原子：HKCU CLSID InprocServer32 劫持（T1546.015 第 4 行定义，第 37 行命令）

```powershell
$clsidKey = 'HKCU:\SOFTWARE\Classes\CLSID\#{clsid}'
$inprocKey = "$clsidKey\InprocServer32"
$regPath = "HKCU\SOFTWARE\Classes\CLSID\#{clsid}"
$backupFile = "$env:TEMP\T1546.015_com_hijack_backup.reg"
Remove-Item $backupFile -Force -ErrorAction Ignore
if (Test-Path $clsidKey) { reg export "$regPath" "$backupFile" /y | Out-Null }
New-Item -Path $clsidKey -Value '#{clsid_description}' -Force | Out-Null
New-Item -Path $inprocKey -Value "#{dllpath}" -Force | Out-Null
New-ItemProperty -Path $inprocKey -Name 'ThreadingModel' -Value '#{clsid_threading}' -PropertyType "String" -Force | Out-Null
Start-Process -FilePath "C:\Windows\System32\RUNDLL32.EXE" -ArgumentList '-sta #{clsid}'
```

- 用途：在 HKCU 下为已有 CLSID 新建同名键并写 `InprocServer32` 默认值为目标 DLL，附 `ThreadingModel`，之后任何进程实例化该 CLSID 且按 HKCU 优先顺序解析时，会从该 DLL 加载进程内组件。
- 适用与前提：windows、powershell；`elevation_required` 未设，写 HKCU 不需要管理员，这是它区别于 HKLM 劫持的地方。默认 `clsid={B5F8350B-0548-48B1-A6EE-88BD00B4A5E7}`（MSAA AccPropServices）、`clsid_description=MSAA AccPropServices`、`clsid_threading=Apartment`、`dllpath=PathToAtomicsFolder\..\ExternalPayloads\AtomicTest.dll`；该 DLL 未归档。YAML 的 dependency 要求测试 DLL 存在。
- 参数：`-Force` 覆盖同名键；先 `reg export` 把原 HKCU 键（若存在）备份到 `%TEMP%\T1546.015_com_hijack_backup.reg`；`ThreadingModel` 取 `Apartment`（原子 3 取 `Both` 并用 `rundll32 -localserver` 启动）；最后一条启动 `RUNDLL32.EXE` 并传入 CLSID 触发加载，上游参数写法未在本机核实。
- 预期观察：`HKCU\Software\Classes\CLSID\{B5F8350B-...}\InprocServer32` 默认值变为 DLL 路径；触发后目标 DLL 被加载到发起进程（此时 `rundll32.exe`）。
- 检测线索：HKCU `Software\Classes\CLSID` 下新增 `InprocServer32` 是关键特征，Sysmon 注册表事件或离线注册表分析可见；模块加载（Sysmon 事件 ID 7 ImageLoad）中 `rundll32.exe` 加载非系统路径 DLL；文件侧可用 [YARA 文件规则](../../检测响应/YARA文件规则/README.md) 检查异常 DLL。
- 清理与回滚：第 48 行起按 `$regPath` 删除整个 HKCU CLSID 键，若之前存在备份则 `reg import "$backupFile"` 恢复并删除备份文件；上游清理会删掉 `HKCU\...\CLSID\#{clsid}` 整棵子树，对系统中本无 HKCU 覆盖的 CLSID 等价于回滚，对本已有 HKCU 配置的 CLSID 依赖备份文件。

## 其余原子

- T1546.003 原子 2（第 43 行定义，第 56 行命令）：`ActiveScriptEventConsumer`，消费者里写 `ScriptingEngine` 与脚本正文，由 WMI 用 `vbscript`/`jscript` 宿主执行。
- T1546.003 原子 4（第 130 行定义，第 149 行命令）：Turla 形态，`Syslog Consumer` 运行 `powershell.exe -enc <Base64>`，配 `Log Adapter Filter`（定时）与 `AD Bridge Filter`（运行时间）两个过滤器，默认 `benign_payload` 是上游无害占位串。
- T1546.015 原子 2（第 57 行定义，第 65 行命令）：不写注册表，只演示用 PowerShell 取 `Shell.Application` 对象并调用 `ShellExecute`，清理结束 `calc` 进程。
- T1546.015 原子 4（第 114 行定义，第 130 行命令）：`TreatAs` 重定向，把 `AtomicTest` 类型指向目标 CLSID，通过 `reg add` 完成。

## 关联检测与防御资料

- [Sysmon 日志采集](../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md)：WMI 事件 19/20/21 与注册表事件 12/13 的配置来源。
- [Sigma 规则目录](../../检测响应/Sigma规则/README.md)、[Windows 审计证据](../../检测响应/Windows审计证据/README.md)、[Windows 日志分析源码归档](../../检测响应/Windows日志分析/Windows日志分析源码-sans-blue-team/README.md)。
- [Windows 取证痕迹手册](../../数字取证/Windows痕迹/Windows取证痕迹手册-Psmths/README.md)：WMI 仓库与注册表痕迹。
- [osquery 主机查询](../../检测响应/osquery主机查询/README.md)：进程与文件的例行观测。

## 来源与加工说明

- 上游：Atomic Red Team（Red Canary, Inc.），<https://github.com/redcanaryco/atomic-red-team>，提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`，取得日期 2026-12-20，MIT；[AtomicRedTeam/LICENSE.txt](AtomicRedTeam/LICENSE.txt)。
- 原文：[T1546.003.yaml](AtomicRedTeam/atomics/T1546.003/T1546.003.yaml)、[T1546.015.yaml](AtomicRedTeam/atomics/T1546.015/T1546.015.yaml)。本篇为补写注释，未执行测试；`src/T1546.003.mof`、测试 DLL 与 `bin/` 未归档，触发时机与版本差异为阅读推断。
- 统一来源说明：[AtomicRedTeam-持久化与凭据.md](../../参考资料/来源说明/红队与对抗/AtomicRedTeam-持久化与凭据.md)。
