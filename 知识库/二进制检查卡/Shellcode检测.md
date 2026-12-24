# Shellcode 检测观测

适用系统与版本：Windows 10/11（Sysmon 13+、Defender/AMSI）、Linux（audit 3.x、bpftrace 0.20+，内核需支持 BPF tracepoint） ｜ 权限与前提：Windows 需管理员检索 Sysmon/Defender/安全日志；Linux 使用 `auditctl`/`bpftrace` 需 root 或 `CAP_SYS_ADMIN`/`CAP_BPF`；仅限授权隔离环境观测 ｜ 完整命令：见下文「完整命令」 ｜ 预期输出或字段样例：见下文「预期输出或字段样例」 ｜ 失败或空结果判据：见下文「失败或空结果判据」 ｜ 对应事件与日志字段：见下文「对应事件与日志字段」 ｜ 来源与许可：见文末「来源与许可」 ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-BIN-05`；事件关联见 [内存检测](内存检测.md)、[加载器检测](加载器检测.md) 与 [脚本检测](脚本检测.md)。Shellcode 本身不产生独立日志，检测依赖「内存分配 → 写入/权限切换 → 线程或进程创建 → 执行与扫描」的链路观测。

## 适用系统与版本

- Windows 侧以 Sysmon 1（进程创建）、7（映像加载）、8（远程线程）、10（进程访问）、11（文件创建）与 Defender/Operational 1116/1117（AMSI 相关检测）为主；PowerShell 4104 覆盖脚本层载荷，不覆盖纯机器码。
- Linux 侧 `auditctl` 以 `execve`、`ptrace`、`mmap`/`mprotect` 等系统调用为观测点；`bpftrace` 用 tracepoint 观察 `mmap` 的 `prot` 参数与 `execve`，开销与规则需在生产前评估。
- 此处只给检测与审计命令，不提供载荷生成或执行步骤；时间与进程 ID 用占位符，原始输出留 `work/`。

## 权限与前提

- `<LOG_PATH>` 为实际事件日志导出路径（如导出的 `evtx` 解析文本或 `/var/log/audit/audit.log`）；`<EVENT_ID>` 为按现场核对后填入的事件编号。
- Linux `auditctl -a` 会修改当前审计规则，仅可在授权测试机执行；测试结束按现场基线恢复规则（记录原规则 `auditctl -l` 输出），不要直接清空生产规则。
- `bpftrace` 需要内核头文件与 BPF 权限；容器环境常禁用 BPF，此时以 host audit 日志为主。

## 完整命令

Windows（按时间窗检索 Sysmon 内存/线程/进程链路与 Defender AMSI 检测记录）：

```powershell
# 1) Sysmon 1/7/8/10/11：进程树、映像加载、远程线程与跨进程访问
$start = (Get-Date '<START_UTC>').ToUniversalTime()
Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Sysmon/Operational'; Id=1,7,8,10,11; StartTime=$start} |
  Select-Object TimeCreated,Id,@{n='Msg';e={$_.Message -replace '\s+',' '}} |
  Where-Object { $_.Msg -match 'VirtualAlloc|CreateRemoteThread|0x1F0FFF|0x40|0x10|<SYNTH_KEYWORD>' } |
  Format-Table -AutoSize

# 2) Defender/Operational 1116/1117 与 PowerShell 4104（需启用脚本块日志）
Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Windows Defender/Operational'; Id=1116,1117; StartTime=$start} |
  Select-Object TimeCreated,Id,@{n='Msg';e={$_.Message -replace '\s+',' '}} | Format-Table -AutoSize
Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-PowerShell/Operational'; Id=4104; StartTime=$start} |
  Select-Object TimeCreated,Id,@{n='Msg';e={$_.Message -replace '\s+',' '}} | Format-Table -AutoSize
```

Linux（audit 规则与检索，先在授权测试机保存原规则）：

```bash
# 1) 保存现有规则并加入 execve/ptrace/mmap/mprotect 观测（仅测试机）
auditctl -l > '<AUDIT_BACKUP_PATH>'
auditctl -a always,exit -F arch=b64 -S execve,ptrace,mmap,mprotect -k <SYNTH_WATCH_KEY>

# 2) 按 key 检索并导出到隔离分析目录，随后用备份恢复原规则
ausearch -k <SYNTH_WATCH_KEY> --start '<START_ISO>' -i > '<LOG_PATH>'
grep -E 'syscall=(execve|ptrace|mmap|mprotect)|proctitle=' '<LOG_PATH>' || true
auditctl -D && auditctl -R '<AUDIT_BACKUP_PATH>'
```

Linux（bpftrace 只读观测可执行匿名映射与进程创建，需 root/BPF 权限）：

```bash
# PROT_EXEC=4，prot=7 表示 RWX；tracepoint 字段以现场内核头为准
bpftrace -e 'tracepoint:syscalls:sys_enter_mmap /args->prot == 7/ { printf("mmap_rwx pid=%d comm=%s prot=0x%x\n", pid, comm, args->prot); }'
bpftrace -e 'tracepoint:syscalls:sys_enter_execve { printf("execve pid=%d comm=%s\n", pid, comm); }'
```

## 预期输出或字段样例

```text
# Sysmon 8（合成值）
Event ID: 8  CreateRemoteThread detected
SourceImage: <SYNTH_SOURCE_EXE>  TargetImage: <SYNTH_TARGET_EXE>
StartFunction: <SYNTH_MODULE>!<SYNTH_FUNCTION>  StartAddress: 0x<ADDR>

# Defender/Operational 1116（合成值）
Event ID: 1116  Malware or potentially unwanted software detected
FileName: <SYNTH_FILE>  ThreatName: <SYNTH_THREAT>  Action: <SYNTH_ACTION>

# audit.log（合成值）
type=SYSCALL msg=audit(<TS>): arch=c000003e syscall=9 success=yes
  pid=<TARGET_PID> ppid=<PARENT_PID> comm="<SYNTH_COMM>" key=<SYNTH_WATCH_KEY>
  proctitle="<SYNTH_CMD>"

# bpftrace（合成值）
mmap_rwx pid=<TARGET_PID> comm=<SYNTH_COMM> prot=0x7
```

判读基线：按「同一进程或父子链」把 `mmap`/`mprotect` 可执行权限、跨进程 `ProcessAccess`、`CreateRemoteThread`、异常 `execve` 与 AMSI/Defender 命中串成时间线；单一事件（尤其 `mmap prot=7` 或 `GrantedAccess=0x1F0FFF`）在 JIT、调试器与安全产品中常见，需结合源进程签名、路径与网络目的共同判断。

## 失败或空结果判据

- `Get-WinEvent` 报 `No events were found`：Sysmon/Defender/PowerShell 日志通道未启用、审计策略未开或事件已被轮转；先用 `Get-WinEvent -ListLog <LOG_NAME>` 核对通道状态与记录数，不写成「无 Shellcode 执行」。
- `auditctl` 报 `Operation not permitted`：权限不足或内核禁止审计规则变更；改用只读 `ausearch` 查询既有 `<LOG_PATH>`，不绕过权限限制。
- `bpftrace` 报 `No BPF program` / `failed to open perf buffer`：内核不支持或容器未授权 BPF，转用 audit 与 procfs 观测，不记为无异常。
- `Where-Object` 过滤无结果：关键字清单过窄，Shellcode 执行不一定含这些字符串；应回到按 `<EVENT_ID>` 与进程链全量浏览。
- `auditctl -D` 清空了非本卡新增的规则：恢复前先确认备份文件完整；生产环境禁止使用 `-D`，只逐条删除本卡新增规则。

## 对应事件与日志字段

- Sysmon 1（ProcessCreate）：`ProcessId`、`ParentProcessId`、`Image`、`CommandLine`、`Hashes`。
- Sysmon 7（Image loaded）、8（CreateRemoteThread）、10（ProcessAccess）：`ImageLoaded`、`TargetImage`、`StartAddress`、`StartFunction`、`GrantedAccess`、`CallTrace`。
- Windows Security 4688（进程创建，需启用命令行审计）：`NewProcessName`、`CreatorProcessName`、`ProcessCommandLine`。
- Defender/Operational 1116/1117（AMSI/恶意软件检测）与 Microsoft-Windows-Amsi/Operational 扫描记录：关注 `FileName`、`ThreatName`、`ContentName`；`<EVENT_ID>` 与通道按现场版本核对。
- Linux `<LOG_PATH>`（`/var/log/audit/audit.log`）：`syscall`、`arch`、`success`、`pid`、`ppid`、`comm`、`key`、`proctitle`；Linux 无 `<EVENT_ID>` 数值事件号。

## 来源与许可

来源：项目补写，对照 Microsoft Sysmon 事件文档、Microsoft Learn `Get-WinEvent` 文档、Microsoft Defender/AMSI 事件说明、Linux audit 与 `ausearch`/`auditctl` 手册、bpftrace 官方参考指南；版本写卡时核对；取得时间 2026-12-24；许可：原创补写部分 MIT，引用上游文档按各自原许可；适用条件：仅授权隔离环境只读检索或临时审计规则观测，修改的 audit 规则需按备份恢复，单一系统调用事件不构成恶意判定。

## 证据状态

证据状态：文档核对
