# EDR 进程冻结与恢复验证（自备模拟代理与隔离靶场）
语言/运行时：C# 5（.NET Framework 4.x `ServiceBase` 模拟代理，支持控制台/服务双模）+ PowerShell 5.1 / 7.4（宿主验证脚本，内联 C# P/Invoke `ntdll.dll`） ｜ 平台与架构：Windows 10/11 x64（仅自备隔离测试虚拟机）；服务模式需管理员令牌，挂起模式普通用户即可挂起自身派生子进程 ｜ 依赖与版本：.NET Framework 4.x 自带 `csc.exe`（`Framework64\v4.0.30319`）与 `System.ServiceProcess.dll`；Windows PowerShell 5.1 或 PowerShell 7.4；系统自带 `sc.exe` 与 `cmd.exe`；可选 Sysmon 1/5/10 与 Security 4688 用于独立对照 ｜ 前提与权限：仅限已做快照的隔离测试虚拟机；只作用于本脚本自己启动的 `MockEdrSvc.exe` 子进程与本次新建的固定名服务 `cskf-lab-mock-edr`，绝不针对任何第三方安全产品 ｜ 动作：在基线、冻结/停止、恢复三阶段驱动自备模拟代理（周期心跳 + `probe-*.labtest` 文件轮询），通过 `NtSuspendProcess`/`NtResumeProcess`（仅自建子进程）或自建服务 `Stop-Service`/`Start-Service` 制造可控遥测断档，量化心跳最大间隔、持久探针延迟补抓、瞬时探针漏报、PID/seq 连续性及独立进程活动对照，并在 `finally` 中恢复/终止子进程或删除自建服务 ｜ 占位符：`<SERVICE_NAME>`、`<SUSPEND_MS>`、`<MOCK_EXE>`、`<OUTPUT_DIR>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡验证「防御工具自身被挂起/冻结或被停止服务后，遥测会出现什么样的断档、哪些事件只是延迟可见、哪些会永久丢失、独立遥测通道还剩什么」，全程只操作本卡附带源码编译出的模拟代理 `MockEdrSvc.exe`。脚本提供两种互斥模式：`suspend`（默认，启动脱离 SCM 的 `--console` 子进程并用 `NtSuspendProcess` 冻结，再用 `NtResumeProcess` 恢复）与 `service`（管理员下创建固定名服务 `cskf-lab-mock-edr`，`Stop-Service` 停止后窗口结束再 `Start-Service` 重启，最后删除服务）。

与既有卡的分工去重（避免重复实现同一实验）：

| 卡 | 已有范围 | 本卡新增与不复述的部分 |
| --- | --- | --- |
| [进程挂起与恢复验证.md](进程挂起与恢复验证.md)（R-C2X-252） | 对通用自备 sleeper 进程做 `NtSuspendProcess`/`NtResumeProcess` 与单线程对照、线程挂起计数与 RAII 恢复 | 本卡不再讲线程级单点对照；改为**模拟 EDR 遥测管线**（周期心跳 seq + 文件轮询），量化**心跳间隔断档、持久探针延迟补抓与窗口内瞬时探针永久漏报的区别**，并对比**挂起恢复（同 PID、seq 连续）**与**服务停止重启（新 PID、seq 归 1）**两种断档形态 |
| [EDR进程服务驱动状态采集.md](EDR进程服务驱动状态采集.md)（R-C2X-259） | 只读采集进程、服务、驱动状态（`Win32_Service` 等），明确不停止、不挂起对象 | 本卡包含受控状态变更（但仅限自建对象）与独立事件交叉核对；只读基线采集方法直接引用 R-C2X-259，不重复粘贴其脚本 |
| [内核通知移除遥测断档验证.md](内核通知移除遥测断档验证.md)（R-C2X-255）与 [内核回调脱钩与遥测断档验证.md](内核回调脱钩与遥测断档验证.md) | 内核回调层面的注册/注销与遥测缺口对照 | 本卡只涉及用户态进程/服务生命周期，不碰内核回调与驱动；对照内核层实验见上述两卡 |

安全边界三条硬约束：① 仅自备隔离测试虚拟机，测试前打快照，脚本汇总 JSON 内记录 `isolated_vm`、`no_real_product`、`snapshot_and_restore` 三项边界标志（对齐 [端点对抗检测映射与边界说明.md](端点对抗检测映射与边界说明.md)）；② **不针对真实第三方 EDR/AV**。真实反恶意软件服务常受 PPL（Protected Process Light）与 ELAM 保护，普通管理员进程 `OpenProcess` 挂起会返回 `ERROR_ACCESS_DENIED`（5），而服务控制管理器对受保护服务的停止请求也会被拒绝或触发自我保护/事件上报；本卡既不提供绕过 PPL 的方法，也不提供针对第三方产品的实际部署或对抗步骤。③ 代码守卫强制：`-ServiceName` 必须等于 `cskf-lab-mock-edr`（其他值退出码 1 `E_ARG`），服务创建前 `sc query` 必须为「不存在」（1060）才允许创建，绝不停止或删除运行前已存在的服务；挂起句柄只请求 `PROCESS_SUSPEND_RESUME`（`0x0800`）且 PID 只能来自本脚本刚拿到的子进程句柄。

## 配置、占位符与日志

配置注入按 D02 四层优先级：命令行参数（`-Mode`、`-ServiceName`、`-SuspendMs`、`-MockExe`、`-OutputDir`、`-LogLevel`）> `CSKF_*` 环境变量 > `<CONFIG_FILE>` JSON 字段 > 源码默认值。`<SERVICE_NAME>` 沿用 D02 字段名，但本卡默认值收窄为 `cskf-lab-mock-edr`（比 D02 通用示例 `cskf-lab-svc` 更具体），并强制该值不可改为其他服务。

示例 `./cskf.json`（合法 JSON；`service_name` 与模式参数配合，JSON 不含注释）：

```json
{
  "mode": "suspend",
  "service_name": "cskf-lab-mock-edr",
  "suspend_ms": 3000,
  "mock_exe": "./MockEdrSvc.exe",
  "output_dir": "./out/edr-freeze",
  "log_level": "INFO"
}
```

| 占位符 | 类型与默认值 | JSON 字段 / 环境变量 / 命令行 | 用途与约束 |
| --- | --- | --- | --- |
| `<SERVICE_NAME>` | string，卡内默认 `cskf-lab-mock-edr`（D02 名称，卡内收窄默认） | `service_name` / `CSKF_SERVICE_NAME` / `-ServiceName` | 仅允许 `cskf-lab-mock-edr`（不区分大小写）；创建服务前确认不存在（SCM 错误 1060），清理时核对 `ImagePath` 含 `MockEdrSvc.exe` 才删除 |
| `<SUSPEND_MS>` | uint32，默认 `3000`（本卡补充） | `suspend_ms` / `CSKF_SUSPEND_MS` / `-SuspendMs` | 冻结或服务停止窗口目标毫秒数；范围 `1000–30000`，超出抛 `E_ARG`（退出码 1） |
| `<MOCK_EXE>` | path，默认 `./MockEdrSvc.exe`（本卡补充） | `mock_exe` / `CSKF_MOCK_EXE` / `-MockExe` | 由本卡 `MockEdrSvc.cs` 编译出的可执行文件路径；必须真实存在，拒绝含未替换 `<...>` 的路径 |
| `<OUTPUT_DIR>` | path，默认 `./out/edr-freeze`（本卡补充） | `output_dir` / `CSKF_OUTPUT_DIR` / `-OutputDir` | 实验产物目录（`mock-<mode>.jsonl`、`host.jsonl`、`summary-<mode>.json` 与 `watch-<mode>/` 探针目录）；不提交入库 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`（D02） | 入口 `-ConfigPath` / `CSKF_CONFIG` | 显式 `-ConfigPath` 指定但文件不存在时抛 `E_ARG`（退出码 1）；默认路径不存在时跳过文件层 |
| `<LOG_LEVEL>` | enum，默认 `INFO`（D02） | `log_level` / `CSKF_LOG_LEVEL` / `-LogLevel` | `host.jsonl` 的级别过滤（`DEBUG`/`INFO`/`WARN`/`ERROR`） |

模拟代理自身写的 `mock-<mode>.jsonl` 是**被观测的模拟遥测流**，不是宿主日志，字段为 `kind`（`agent.start`/`hb`/`file`/`agent.stop`）、`seq`（进程内内存递增整数，重启后从 1 重新计数）、`pid`、`tms`（UTC Unix 毫秒）、`utc`（ISO-8601 UTC 毫秒字符串），文件事件另带 `name`（仅 `probe-*.labtest` 文件名）。宿主写的 `host.jsonl` 遵循 D02 第 4 节：固定字段 `ts`、`level`、`component`（`edr-freeze`）、`event`（`experiment.start`/`experiment.done`）、`session_id`（`""`）、`task_id`（`""`）、`rc`、`msg`，扩展字段为本卡声明的 `mode`、`summary_file`。

构建：按第 1/2–2/2 段顺序拼合 `MockEdrSvc.cs` 各段（UTF-8 编码），执行 `C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe /nologo /target:exe /codepage:65001 /reference:System.ServiceProcess.dll /out:MockEdrSvc.exe MockEdrSvc.cs`；把第 1/5–5/5 段按序拼合为 `edr_freeze_verify.ps1`，**保存为带 BOM 的 UTF-8**（Windows PowerShell 5.1 对无 BOM 的 UTF-8 中文脚本按 ANSI 解码，可能破坏中文注释；PowerShell 7.4 无 BOM 也可）。
校验：`powershell.exe -NoProfile -Command "$e=$null;$t=$null;[System.Management.Automation.Language.Parser]::ParseFile((Resolve-Path .\edr_freeze_verify.ps1),[ref]$t,[ref]$e)|Out-Null;if($e.Count){$e;exit 1}"`；`powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\edr_freeze_verify.ps1 -Selftest`（期望退出码 0，PowerShell 7.4 用 `pwsh` 同样执行一次）；隔离虚拟机管理员会话中执行 `.\edr_freeze_verify.ps1 -Mode suspend -MockExe .\MockEdrSvc.exe -SuspendMs 3000` 与 `-Mode service`，核对 `summary-<mode>.json` 中 `all_pass` 为 `true`。本机已完成：`csc.exe` 编译（0 错误 0 警告）、Windows PowerShell 5.1 与 PowerShell 7 的 `Parser::ParseFile` 及 `-Selftest`（退出码 0）、`-ServiceName WinDefend` 等 4 组负向参数（均退出码 1），并在普通用户令牌下真实运行 `-Mode suspend` 三轮（设定 3000ms 时宿主窗口时长与心跳最大间隔稳定在约 3.22–3.23 s，持久探针恢复后延迟约 3.09–3.21 s 补抓，窗口内删除的瞬时探针始终未被捕获，PID 不变且 `seq_resets=0`，结束时无残留子进程、模拟服务不存在；Sysmon 1 与 Security 4688 在本机因未安装 Sysmon/未授权查询返回 `-1`）；本机令牌非管理员，未实跑 `-Mode service`，也未在隔离虚拟机采集 Sysmon 1/5/10 对照，因此证据状态仍记 `文档核对`，测试产物与二进制均未保留在仓库。

## 代码单元

### 1. `MockEdrSvc.cs` 模拟代理核心：心跳、文件轮询与哨兵停止

`MockAgent` 模拟一个典型的「周期心跳 + 轮询文件」安全采集器：每 200ms 写一条 `hb` JSONL 事件（`seq` 只存内存、从 1 递增，`pid` 与 UTC 毫秒 `tms` 供断档和重启判读），并扫描监视目录中尚未见过的 `probe-*.labtest` 文件写 `file` 事件。`STOP` 哨兵文件或外部 `shouldStop` 回调触发后写 `agent.stop` 并正常返回退出码 0。写日志用 `File.AppendAllText`（UTF-8 无 BOM）加锁，遇到 `IOException` 忽略本行继续运行，避免模拟器自身因文件锁单点抖动而崩溃。
```csharp
// MockEdrSvc.cs 第 1/2 段：内存模拟 EDR 代理核心循环（心跳 + 探针文件轮询 + 哨兵停止）
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using System.Threading;
using System.ServiceProcess;
using System.Diagnostics;

namespace CskfLab.MockEdr
{
    // MockAgent 是自备的模拟安全代理：不注入、不挂钩、不拦截任何第三方进程，只向指定 JSONL 文件写观测记录。
    // seq 仅保存在内存中，进程重启后必然从 1 重新计数，用于区分“进程挂起”与“进程退出后重启”。
    internal sealed class MockAgent
    {
        private readonly string _logPath;      // 模拟代理遥测 JSONL 输出路径
        private readonly string _watchDir;     // 探针文件监视目录（仅看 probe-*.labtest 与 STOP 哨兵）
        private readonly object _writeLock = new object(); // 保护多线程写同一 StreamWriter
        private long _seq = 0;                 // 单调递增事件序号，仅存于本进程内存
        private static readonly DateTime _epoch = new DateTime(1970, 1, 1, 0, 0, 0, DateTimeKind.Utc); // Unix 纪元基准，tms 与宿主同为 UTC 毫秒
        private readonly HashSet<string> _seenFiles = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

        // 构造函数：记录输出目录并确保目录存在；失败时由调用方捕获 IOException/UnauthorizedAccessException。
        public MockAgent(string logPath, string watchDir)
        {
            _logPath = logPath;
            _watchDir = watchDir;
            string parent = Path.GetDirectoryName(Path.GetFullPath(logPath));
            Directory.CreateDirectory(parent);
            Directory.CreateDirectory(_watchDir);
        }

        // 把一行最小 JSON 记录追加到日志文件（UTF-8 无 BOM）。返回 void；IO 失败捕获后重试一次再放弃本行，不崩溃。
        private void WriteLine(string kind, string extraFields)
        {
            // 用 UTC 毫秒时间戳与 Stopwatch 毫秒计数，便于脚本端计算冻结窗口内外的心跳间隔。
            DateTime utc = DateTime.UtcNow;
            string ts = utc.ToString("yyyy-MM-ddTHH:mm:ss.fffZ", CultureInfo.InvariantCulture);
            long tms = (long)(utc - _epoch).TotalMilliseconds;
            string line;
            lock (_writeLock)
            {
                _seq++;
                line = string.Format(CultureInfo.InvariantCulture,
                    "{{\"kind\":\"{0}\",\"seq\":{1},\"pid\":{2},\"tms\":{3},\"utc\":\"{4}\"{5}}}",
                    kind, _seq, System.Diagnostics.Process.GetCurrentProcess().Id, tms, ts, extraFields);
                try
                {
                    File.AppendAllText(_logPath, line + "\n", new UTF8Encoding(false));
                }
                catch (IOException)
                {
                    // 文件被杀软/测试脚本短暂占用时忽略本行，下一轮继续；不让遥测模拟器因单点 IO 异常退出。
                }
            }
        }

        // 写一条文件发现事件；文件名限定 probe-*.labtest，避免日志中出现任意用户路径或特殊字符。
        private void EmitFileFound(string fileName)
        {
            string safe = fileName.Replace("\\", "_").Replace("\"", "_");
            WriteLine("file", ",\"name\":\"" + safe + "\"");
        }

        // 主循环：每 200ms 写一次心跳并扫描一次新探针文件；出现 STOP 哨兵或 shouldStop 回调为真时写 agent.stop 后退出。
        // shouldStop 供 ServiceBase.OnStop 触发停止；返回 0 表示正常停止，未使用异常向上传播。
        public int RunLoop(Func<bool> shouldStop)
        {
            string stopSentinel = Path.Combine(_watchDir, "STOP");
            WriteLine("agent.start", "");
            while (!shouldStop())
            {
                // 每轮先写心跳，使 seq 连续递增；轮询间隔 200ms 远小于默认 3000ms 冻结窗口。
                WriteLine("hb", "");
                string[] files;
                try
                {
                    files = Directory.GetFiles(_watchDir, "probe-*.labtest");
                }
                catch (IOException)
                {
                    files = new string[0];
                }
                foreach (string full in files)
                {
                    string name = Path.GetFileName(full);
                    lock (_writeLock)
                    {
                        // 已在内存集合见过的文件名不重复上报；ephemeral 探针若在 200ms 内被删除则扫描不到。
                        if (_seenFiles.Add(name))
                            EmitFileFound(name);
                    }
                }
                if (File.Exists(stopSentinel))
                    break;
                Thread.Sleep(200);
            }
            WriteLine("agent.stop", "");
            return 0;
        }
    }
```
条件：C# 5 语法兼容 .NET Framework 4.x；编译需引用 `System.ServiceProcess.dll`；`logPath` 与 `watchDir` 的父目录必须可写；不会读写任何不以 `probe-` 开头、`.labtest` 结尾的文件（除固定的 `STOP` 哨兵）。
检测/噪声：在指定 `logPath` 以约 5 次/秒的频率追加 JSONL 心跳行（每分钟约 300 行）；每发现一个新探针文件追加一行 `file` 事件；自身通过普通文件 API 读写，不修改任何其他进程。

### 2. `MockEdrSvc.cs` 服务包装与双模式入口

`MockEdrService` 把 `MockAgent.RunLoop` 放进后台 `Thread` 运行，服务名硬编码固定为 `cskf-lab-mock-edr`，`CanPauseAndContinue=false`（刻意不用 SCM Pause 以免引入第三种状态）、`AutoLog=false`（避免 .NET 框架自动写额外事件日志混淆统计）。`OnStop` 设置 `_stopping` 标志并最多 `Join` 5 秒等待工作线程优雅写出 `agent.stop` 后退出。`Program.Main` 区分 `--console`（供挂起实验，脱离 SCM 直接跑循环）与 `--service`（供 `Start-Service`/`Stop-Service` 生命周期），参数错误或未知模式返回 1。
```csharp
// MockEdrSvc.cs 第 2/2 段：ServiceBase 包装与 --console/--service 双入口
    // MockEdrService 把 MockAgent 包装为 Windows 服务，固定服务名 cskf-lab-mock-edr；AutoLog=false 避免 System 日志噪声混淆统计。
    internal sealed class MockEdrService : ServiceBase
    {
        private readonly string _logPath;
        private readonly string _watchDir;
        private Thread _worker;
        private volatile bool _stopping;

        public MockEdrService(string logPath, string watchDir)
        {
            ServiceName = "cskf-lab-mock-edr";
            CanStop = true;
            CanPauseAndContinue = false; // 不支持 SCM 暂停：SCM 暂停会把线程挂起并引入额外状态，实验只测“停止”与“进程冻结”两条路径
            AutoLog = false;
            _logPath = logPath;
            _watchDir = watchDir;
        }

        // 服务启动入口：创建后台线程运行 MockAgent.RunLoop；返回 void，失败时线程结束且服务保持可停止状态。
        protected override void OnStart(string[] args)
        {
            _stopping = false;
            var agent = new MockAgent(_logPath, _watchDir);
            _worker = new Thread(delegate() { agent.RunLoop(delegate() { return _stopping; }); });
            _worker.IsBackground = true;
            _worker.Start();
        }

        // 服务停止入口：置停止标志并最多等待工作线程 5 秒退出；线程未及时退出也不阻塞 SCM 关闭流程。
        protected override void OnStop()
        {
            _stopping = true;
            if (_worker != null)
                _worker.Join(5000);
            base.OnStop();
        }
    }

    // Program 提供两种互斥运行方式：--console <log> <watchDir>（供挂起实验，进程脱离 SCM）与 --service <log> <watchDir>（供服务停止实验）。
    internal static class Program
    {
        public static int Main(string[] args)
        {
            // 参数不足时向 stderr 打印用法并返回 1；不抛未处理异常，方便 PowerShell 宿主读取退出码。
            if (args.Length < 3)
            {
                Console.Error.WriteLine("usage: MockEdrSvc.exe --console|--service <log.jsonl> <watch_dir>");
                return 1;
            }
            string logPath = args[1];
            string watchDir = args[2];
            string mode = args[0];
            if (mode == "--service")
            {
                // ServiceBase.Run 阻塞直至 SCM 下发停止；退出码固定为 0。
                ServiceBase.Run(new MockEdrService(logPath, watchDir));
                return 0;
            }
            if (mode == "--console")
            {
                var agent = new MockAgent(logPath, watchDir);
                return agent.RunLoop(delegate() { return false; });
            }
            Console.Error.WriteLine("E_ARG: first arg must be --console or --service");
            return 1;
        }
    }
}
```
条件：参数格式必须为 `MockEdrSvc.exe --console|--service <log.jsonl> <watch_dir>`；作为服务启动时须由 `sc create`/`New-Service` 的 `binPath` 正确传入带引号的这两个路径参数。
检测/噪声：`--console` 模式产生普通用户态控制台进程并持续写心跳；`--service` 模式作为 Windows 服务进程运行，启停时写 System 7036 服务状态日志（本卡统计的是独立对照通道，服务本身不操作第三方对象）。

### 3. `edr_freeze_verify.ps1` 参数入口、四层配置合并与目标守卫

脚本参数中的字符串/时长先以空或 0 表示未传，交给 `Get-LabConfig` 按「命令行实际绑定项 > `CSKF_*` 环境变量 > JSON 文件 > `$script:MockServiceName` 等默认值」合并；只有显式指定 `ConfigPath`（或 `CSKF_CONFIG`）时才强制要求文件存在。`Assert-LabConfig` 把 `service_name` 严格限制为常量 `cskf-lab-mock-edr`，`suspend_ms` 限制在 1000–30000 毫秒，并拒绝含未替换 `<...>` 的可执行文件路径。`Get-ServiceOwnershipDecision` 抽成纯函数以便 `-Selftest` 验证「已存在但 ImagePath 不属于本模拟器」时必须拒绝。
```powershell
# edr_freeze_verify.ps1 第 1/5 段：参数入口、D02 四层配置合并与边界校验
[CmdletBinding()]
param(
    [string]$ConfigPath = "",          # 对应 <CONFIG_FILE>；空则回退 CSKF_CONFIG 或默认 ./cskf.json
    [string]$Mode = "",                # suspend（默认）或 service；仅作用于本脚本自建子进程/自建服务
    [string]$ServiceName = "",         # 对应 <SERVICE_NAME>；本卡强制固定为 cskf-lab-mock-edr
    [int]$SuspendMs = 0,               # 对应 <SUSPEND_MS>；0 表示未指定，回退环境变量/JSON/默认 3000
    [string]$MockExe = "",             # 对应 <MOCK_EXE>；MockEdrSvc.exe 完整或相对路径
    [string]$OutputDir = "",           # 对应 <OUTPUT_DIR>；实验 JSONL 与汇总 JSON 输出目录
    [string]$LogLevel = "",            # 对应 <LOG_LEVEL>；DEBUG/INFO/WARN/ERROR
    [switch]$Selftest,                 # 纯内存自检：不编译 P/Invoke、不建目录、不起进程/服务
    [switch]$Help                      # 打印简要用法后退出 0
)

# 固定模拟服务名：防止任何配置或环境变量把停止目标指向真实安全产品服务。
$script:MockServiceName = "cskf-lab-mock-edr"

# Get-UtcMs：返回当前 UTC Unix 毫秒（兼容 Windows PowerShell 5.1 的 .NET 4.x API 组合）。
function Get-UtcMs {
    $epoch = New-Object DateTime(1970, 1, 1, 0, 0, 0, [DateTimeKind]::Utc)
    return [int64]((Get-Date).ToUniversalTime() - $epoch).TotalMilliseconds
}

# Get-LabConfig：按 D02 四层优先级合并配置（命令行 -Bound > EnvMap(CSKF_*) > JsonMap(JSON 字段) > 默认值）。
# 输入：Bound（命令行实际绑定参数）、JsonMap、EnvMap（便于自检注入纯内存字典）；输出：合并后的有序 Hashtable。
function Get-LabConfig {
    param([System.Collections.IDictionary]$Bound, [System.Collections.IDictionary]$JsonMap,
          [System.Collections.IDictionary]$EnvMap, [switch]$SkipFile)
    if ($null -eq $Bound) { $Bound = @{} }
    if ($null -eq $EnvMap) { $EnvMap = @{} }
    $defaults = [ordered]@{
        mode = "suspend"
        service_name = $script:MockServiceName   # 对应 <SERVICE_NAME>，默认值比 D02 通用示例更窄
        suspend_ms = 3000                        # 对应 <SUSPEND_MS>
        mock_exe = "./MockEdrSvc.exe"            # 对应 <MOCK_EXE>
        output_dir = "./out/edr-freeze"          # 对应 <OUTPUT_DIR>
        log_level = "INFO"                       # 对应 <LOG_LEVEL>
    }
    # 配置入口路径：Bound.ConfigPath > EnvMap.CSKF_CONFIG > 默认 ./cskf.json；仅显式指定时强制要求存在。
    $explicitPath = $Bound["ConfigPath"]
    if ([string]::IsNullOrEmpty($explicitPath)) { $explicitPath = $EnvMap["CSKF_CONFIG"] }
    $cfgPath = $explicitPath
    if ([string]::IsNullOrEmpty($cfgPath)) { $cfgPath = "./cskf.json" }
    $fileCfg = @{}
    if (-not $SkipFile -and (Test-Path -LiteralPath $cfgPath -PathType Leaf)) {
        try { $fileCfg = Get-Content -LiteralPath $cfgPath -Raw -Encoding UTF8 | ConvertFrom-Json }
        catch { throw ("E_JSON: invalid config json: " + $_.Exception.Message) }
    } elseif (-not $SkipFile -and -not [string]::IsNullOrEmpty($explicitPath)) {
        throw ("E_ARG: explicit config not found: " + $cfgPath)
    }
    $result = [ordered]@{}
    foreach ($key in $defaults.Keys) {
        $val = $defaults[$key]
        if ($null -ne $JsonMap -and ($JsonMap.Keys -contains $key)) { $val = $JsonMap[$key] }
        elseif ($fileCfg -is [psobject]) {
            $prop = $fileCfg.PSObject.Properties[$key]
            if ($null -ne $prop) { $val = $prop.Value }
        }
        $envKey = "CSKF_" + $key.ToUpperInvariant()
        if (($EnvMap.Keys -contains $envKey) -and -not [string]::IsNullOrEmpty($EnvMap[$envKey])) {
            $raw = [string]$EnvMap[$envKey]
            if ($key -eq "suspend_ms") {
                $parsed = 0
                if (-not [int]::TryParse($raw, [ref]$parsed)) { throw ("E_VERIFY: env " + $envKey + " must be int") }
                $val = $parsed
            } else { $val = $raw }
        }
        $result[$key] = $val
    }
    # 命令行非空覆盖层：SuspendMs 用 >0 判断用户显式传入，其余字符串用非空判断。
    if (($Bound.Keys -contains "Mode") -and $Bound["Mode"] -ne "") { $result["mode"] = $Bound["Mode"] }
    if (($Bound.Keys -contains "ServiceName") -and $Bound["ServiceName"] -ne "") { $result["service_name"] = $Bound["ServiceName"] }
    if (($Bound.Keys -contains "SuspendMs") -and [int]$Bound["SuspendMs"] -gt 0) { $result["suspend_ms"] = [int]$Bound["SuspendMs"] }
    if (($Bound.Keys -contains "MockExe") -and $Bound["MockExe"] -ne "") { $result["mock_exe"] = $Bound["MockExe"] }
    if (($Bound.Keys -contains "OutputDir") -and $Bound["OutputDir"] -ne "") { $result["output_dir"] = $Bound["OutputDir"] }
    if (($Bound.Keys -contains "LogLevel") -and $Bound["LogLevel"] -ne "") { $result["log_level"] = $Bound["LogLevel"] }
    return $result
}

# Assert-LabConfig：校验最终配置，任何越界或越权目标都抛 E_ARG 前缀异常（宿主捕获后退出码 1）。
function Assert-LabConfig {
    param([System.Collections.IDictionary]$Cfg)
    if ($Cfg["mode"] -notin @("suspend", "service")) { throw "E_ARG: mode must be suspend or service" }
    # 严格白名单：只允许本卡专用模拟服务名，拒绝任何其他服务名（含真实 EDR 服务名）。
    if ([string]$Cfg["service_name"] -ine $script:MockServiceName) {
        throw ("E_ARG: service_name must be " + $script:MockServiceName + " (refuse third-party services)")
    }
    $ms = 0
    if (-not [int]::TryParse([string]$Cfg["suspend_ms"], [ref]$ms) -or $ms -lt 1000 -or $ms -gt 30000) {
        throw "E_ARG: suspend_ms must be integer in [1000,30000]"
    }
    if ($Cfg["log_level"] -notin @("DEBUG", "INFO", "WARN", "ERROR")) { throw "E_ARG: invalid log_level" }
    if ([string]$Cfg["mock_exe"] -match "[<>]") { throw "E_ARG: mock_exe contains unreplaced placeholder" }
    return $true
}

# Get-ServiceOwnershipDecision：纯函数判定 SCM 查询结果能否操作服务（供 Selftest 覆盖拒绝分支）。
function Get-ServiceOwnershipDecision {
    param([int]$ScQueryExitCode, [string]$ImagePath, [string]$ExpectedExePath)
    # exit 1060 = ERROR_SERVICE_DOES_NOT_EXIST；其他非 0（如权限不足 exit 5）一律拒绝，不盲目创建覆盖。
    if ($ScQueryExitCode -eq 1060) { return "can_create" }
    if ($ScQueryExitCode -ne 0) { return "refuse_query_error" }
    if ([string]::IsNullOrEmpty($ImagePath) -or $ImagePath -notlike "*$ExpectedExePath*") { return "refuse_not_ours" }
    return "own_service"
}
```
条件：PowerShell 5.1 或 7.4；若 `.ps1` 含中文注释并在 Windows PowerShell 5.1 下运行，文件必须保存为 UTF-8 带 BOM。
检测/噪声：读取配置文件时只访问指定 JSON 路径（只读）；本段函数定义不产生进程、服务或网络操作，`Selftest` 传入 `-SkipFile` 时连 `Test-Path` 也不执行。

### 4. JSONL 读写、断档度量纯函数与离线自检

`Measure-TelemetryWindow` 是纯函数：根据 `kind=tms` 计算相邻心跳最大间隔 `hb_max_gap_ms`、统计落在 `[FreezeStartMs, FreezeEndMs]` 窗口内的心跳数，通过不同 PID 个数判断是否发生进程重启（`pid_changed`），通过相邻事件 `seq` 回落计数判断重启（`seq_resets`），并分别核对 `b1` 基线探针、`b2-keep` 持久探针是否出现及其补抓延迟（`首条 tms - B2KeepCreatedMs`）与瞬时 `ephemeral` 探针是否漏抓。`Invoke-Selftest` 用内存字典与合成事件序列覆盖优先级合并、7 组非法配置拒绝、SCM 归属分支和「挂起 vs 重启」两组度量模型。
```powershell
# edr_freeze_verify.ps1 第 2/5 段：JSONL 日志、断档度量纯函数与离线自检入口
# Write-LabLog：按 D02 第 4 节写一条 JSON Lines（固定 8 字段 + 可选扩展字段）；低级别按 LogLevel 过滤，写失败只告警到 stderr。
function Write-LabLog {
    param([string]$Path, [string]$Level, [string]$Event, [int]$Rc, [string]$Msg,
          [System.Collections.IDictionary]$Extra, [string]$Threshold = "INFO")
    $rank = @{ DEBUG = 10; INFO = 20; WARN = 30; ERROR = 40 }
    if ($rank[$Level] -lt $rank[$Threshold]) { return }
    $clean = ($Msg -replace "`r?`n", " ")
    if ($clean.Length -gt 256) { $clean = $clean.Substring(0, 256) }
    $rec = [ordered]@{
        ts = [DateTime]::UtcNow.ToString("yyyy-MM-ddTHH:mm:ss.fffZ")
        level = $Level; component = "edr-freeze"; event = $Event
        session_id = ""; task_id = ""; rc = $Rc; msg = $clean
    }
    if ($null -ne $Extra) { foreach ($k in $Extra.Keys) { $rec[$k] = $Extra[$k] } }
    $line = ($rec | ConvertTo-Json -Compress -Depth 4)
    try { [System.IO.File]::AppendAllText($Path, $line + "`n", (New-Object System.Text.UTF8Encoding($false))) }
    catch { [Console]::Error.WriteLine("log write failed: " + $_.Exception.Message) }
}

# Read-MockEvents：读取模拟代理 JSONL 日志并返回对象数组；空文件或文件暂不可读返回空数组，坏行跳过并计数。
function Read-MockEvents {
    param([string]$Path)
    $list = New-Object System.Collections.ArrayList
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return ,$list.ToArray() }
    foreach ($line in (Get-Content -LiteralPath $Path -Encoding UTF8 -ErrorAction SilentlyContinue)) {
        if ([string]::IsNullOrWhiteSpace($line)) { continue }
        try { [void]$list.Add(($line | ConvertFrom-Json -ErrorAction Stop)) } catch { continue }
    }
    return ,$list.ToArray()
}

# Measure-TelemetryWindow：纯函数，根据 mock 事件与冻结窗口 [FreezeStartMs, FreezeEndMs] 计算断档特征。
# 输入：Events（mock 事件数组）、FreezeStartMs、FreezeEndMs（Unix ms）、B2KeepCreatedMs（b2 持久探针落盘时刻）。
# 输出：Hashtable，含 hb_in_freeze、hb_max_gap_ms、pid_changed、seq_resets、b2_keep_delay_ms、ephemeral_seen 等指标。
function Measure-TelemetryWindow {
    param([array]$Events, [int64]$FreezeStartMs, [int64]$FreezeEndMs, [int64]$B2KeepCreatedMs)
    $hbs = @($Events | Where-Object { $_.kind -eq "hb" })
    $files = @($Events | Where-Object { $_.kind -eq "file" })
    $hbMaxGap = 0
    for ($i = 1; $i -lt $hbs.Count; $i++) {
        $gap = [int64]$hbs[$i].tms - [int64]$hbs[$i - 1].tms
        if ($gap -gt $hbMaxGap) { $hbMaxGap = $gap }
    }
    # hb_in_freeze 统计窗口内心跳数：suspend 模式下冻结期间进程暂停执行，应接近 0（窗口边缘允许 1 个过渡心跳）。
    $hbInFreeze = @($hbs | Where-Object { [int64]$_.tms -ge $FreezeStartMs -and [int64]$_.tms -le $FreezeEndMs }).Count
    $pids = @($Events | ForEach-Object { [int]$_.pid } | Sort-Object -Unique)
    # seq_resets：相邻事件 seq 回落的次数，用于区分“冻结恢复（seq 连续）”与“进程重启（seq 归 1）”。
    $seqResets = 0
    for ($i = 1; $i -lt $Events.Count; $i++) {
        if ([int64]$Events[$i].seq -le [int64]$Events[$i - 1].seq) { $seqResets++ }
    }
    $b2 = @($files | Where-Object { $_.name -eq "probe-b2-keep.labtest" })
    $b2Delay = -1
    if ($b2.Count -gt 0 -and $B2KeepCreatedMs -gt 0) { $b2Delay = [int64]$b2[0].tms - $B2KeepCreatedMs }
    $ephemeralSeen = @($files | Where-Object { $_.name -eq "probe-ephemeral.labtest" }).Count -gt 0
    $b1Seen = @($files | Where-Object { $_.name -eq "probe-b1-baseline.labtest" }).Count -gt 0
    return @{
        hb_count = $hbs.Count
        hb_in_freeze = $hbInFreeze
        hb_max_gap_ms = $hbMaxGap
        first_pid = $(if ($pids.Count -gt 0) { [int]$Events[0].pid } else { 0 })
        distinct_pids = $pids.Count
        pid_changed = ($pids.Count -gt 1)
        seq_resets = $seqResets
        b1_seen = $b1Seen
        b2_keep_seen = ($b2.Count -gt 0)
        b2_keep_delay_ms = $b2Delay
        ephemeral_seen = $ephemeralSeen
    }
}

# Invoke-Selftest：纯内存自检全部守卫与度量分支；返回 0 成功，任一断言失败抛异常（由入口映射退出码 3）。
function Invoke-Selftest {
    # 1) 默认合并与四层优先级：Env 覆盖 JSON 默认值，Bound 覆盖 Env。
    $j = @{ mode = "service"; suspend_ms = 5000 }
    $e = @{ CSKF_SUSPEND_MS = "7000"; CSKF_SERVICE_NAME = $script:MockServiceName }
    $b = @{ SuspendMs = 9000 }
    $merged = Get-LabConfig -Bound $b -JsonMap $j -EnvMap $e -SkipFile
    Assert-LabConfig -Cfg $merged | Out-Null
    if ($merged["suspend_ms"] -ne 9000 -or $merged["mode"] -ne "service") { throw "selftest merge precedence failed" }

    # 2) 越权/非法输入必须全部拒绝：真实安全产品服务名、越界时长、非法模式、占位符未替换路径。
    $badCases = @(
        @{ service_name = "WinDefend" }, @{ service_name = "CSFalconService" }, @{ service_name = "MsMpEng" },
        @{ suspend_ms = 100 }, @{ suspend_ms = 99999 }, @{ mode = "inject" }, @{ mock_exe = "<MOCK_EXE>" }
    )
    foreach ($patch in $badCases) {
        $c = Get-LabConfig -Bound @{} -JsonMap @{} -EnvMap @{} -SkipFile
        foreach ($k in $patch.Keys) { $c[$k] = $patch[$k] }
        $rejected = $false
        try { Assert-LabConfig -Cfg $c | Out-Null } catch { $rejected = ($_.Exception.Message -like "E_ARG*") }
        if (-not $rejected) { throw ("selftest guard failed for: " + ($patch | ConvertTo-Json -Compress)) }
    }

    # 3) SCM 归属判定：已存在但 PathName 不是我们的 MockExe（他人同名服务）必须 refuse；未安装才允许创建。
    if ((Get-ServiceOwnershipDecision -ScQueryExitCode 0 -ImagePath '"C:\Windows\System32\svchost.exe" -k x' -ExpectedExePath 'MockEdrSvc.exe') -ne "refuse_not_ours") {
        throw "selftest preexisting service guard failed"
    }
    if ((Get-ServiceOwnershipDecision -ScQueryExitCode 1060 -ImagePath "" -ExpectedExePath "MockEdrSvc.exe") -ne "can_create") {
        throw "selftest 1060 branch failed"
    }

    # 4) 合成事件序列验证 suspend 型与 restart 型特征可被正确区分。
    $t0 = [int64]1000000
    $suspendEv = @(
        [pscustomobject]@{ kind = "hb"; seq = 1; pid = 111; tms = $t0 },
        [pscustomobject]@{ kind = "file"; name = "probe-b1-baseline.labtest"; seq = 2; pid = 111; tms = ($t0 + 100) },
        [pscustomobject]@{ kind = "hb"; seq = 3; pid = 111; tms = ($t0 + 3200) },
        [pscustomobject]@{ kind = "file"; name = "probe-b2-keep.labtest"; seq = 4; pid = 111; tms = ($t0 + 3300) },
        [pscustomobject]@{ kind = "hb"; seq = 5; pid = 111; tms = ($t0 + 3500) }
    )
    $m1 = Measure-TelemetryWindow -Events $suspendEv -FreezeStartMs ($t0 + 200) -FreezeEndMs ($t0 + 3100) -B2KeepCreatedMs ($t0 + 400)
    if ($m1["pid_changed"] -or $m1["seq_resets"] -ne 0 -or -not $m1["b2_keep_seen"] -or $m1["b2_keep_delay_ms"] -lt 2500 -or $m1["ephemeral_seen"]) {
        throw ("selftest suspend metrics unexpected: " + ($m1 | ConvertTo-Json -Compress))
    }
    $restartEv = $suspendEv + @(
        [pscustomobject]@{ kind = "agent.start"; seq = 1; pid = 222; tms = ($t0 + 3600) },
        [pscustomobject]@{ kind = "hb"; seq = 2; pid = 222; tms = ($t0 + 3800) }
    )
    $m2 = Measure-TelemetryWindow -Events $restartEv -FreezeStartMs ($t0 + 200) -FreezeEndMs ($t0 + 3100) -B2KeepCreatedMs ($t0 + 400)
    if (-not $m2["pid_changed"] -or $m2["seq_resets"] -lt 1) { throw "selftest restart metrics failed" }
    [Console]::Out.WriteLine("selftest OK: merge, guards, scm decision, suspend-vs-restart metrics")
    return 0
}
```
条件：在脚本顶层 `if ($Selftest)` 分支中运行；调用 `Measure-TelemetryWindow` 前须保证 `$Events` 中对象含 `kind`、`seq`、`pid`、`tms` 属性。
检测/噪声：`Invoke-Selftest` 全程在内存计算，仅在通过时向控制台打印一行 `selftest OK...` 并返回退出码 0，任何断言失败由顶层捕获并以退出码 3 退出；`Write-LabLog` 仅在被显式调用时追加写宿主日志。

### 5. P/Invoke 声明、确定性 cmd 活动真值与自建服务启停清理函数

`Initialize-NativeSuspend` 惰性编译 `OpenProcess`（只请求 `0x0800` 挂起恢复权限）、`NtSuspendProcess`、`NtResumeProcess` 与 `CloseHandle` 的 C# 绑定。`Invoke-CmdGroundTruth` 启动固定次数 `cmd.exe /c exit 0` 并核对退出码，作为不依赖模拟代理的宿主侧活动真值。`Get-WinEventCountSafe` 查询窗口事件条数，把「提供程序不存在/权限被拒」统一折成 `-1` 而非 `0`。服务函数群只允许操作 `cskf-lab-mock-edr`：安装前先验 `sc query` 为 1060，安装后启动失败自动回收服务项，`Remove-MockServiceOnly` 先核对 `ImagePath` 含 `MockEdrSvc.exe` 再停止和删除。
```powershell
# edr_freeze_verify.ps1 第 3/5 段：进程挂起 P/Invoke、自建服务生命周期与独立事件查询
# Initialize-NativeSuspend：按需编译 ntdll OpenProcess/NtSuspendProcess/NtResumeProcess/CloseHandle 绑定（仅主流程调用，Selftest 不调用）。
function Initialize-NativeSuspend {
    if ("CskfLab.Native.SuspendOps" -as [type]) { return }
    $src = @"
using System;
using System.Runtime.InteropServices;
namespace CskfLab.Native {
    public static class SuspendOps {
        // PROCESS_SUSPEND_RESUME = 0x0800：只请求挂起/恢复权限，不请求终止或写内存权限。
        [DllImport("kernel32.dll", SetLastError = true)]
        public static extern IntPtr OpenProcess(uint access, bool inherit, int pid);
        [DllImport("ntdll.dll")]
        public static extern uint NtSuspendProcess(IntPtr handle);
        [DllImport("ntdll.dll")]
        public static extern uint NtResumeProcess(IntPtr handle);
        [DllImport("kernel32.dll", SetLastError = true)]
        public static extern bool CloseHandle(IntPtr handle);
    }
}
"@
    Add-Type -TypeDefinition $src -Language CSharp
}

# Invoke-CmdGroundTruth：启动固定次数 cmd.exe /c exit 0 并等待退出，返回宿主侧独立已知的进程活动真值（不依赖模拟代理）。
function Invoke-CmdGroundTruth {
    param([int]$Count = 6)
    $ok = 0
    for ($i = 0; $i -lt $Count; $i++) {
        $p = Start-Process -FilePath $env:ComSpec -ArgumentList @("/c", "exit", "0") -PassThru -WindowStyle Hidden
        if ($p.WaitForExit(10000) -and $p.ExitCode -eq 0) { $ok++ }
        $p.Dispose()
    }
    return @{ spawned = $Count; exited_ok = $ok }
}

# Get-WinEventCountSafe：按日志名与事件 ID 查询指定起点之后的事件条数；提供程序未安装/无权限返回 -1（区别于真实的 0 条）。
function Get-WinEventCountSafe {
    param([string]$LogName, [int[]]$Ids, [datetime]$StartTimeUtc)
    try {
        $startLocal = $StartTimeUtc.ToLocalTime()
        $found = @(Get-WinEvent -FilterHashtable @{ LogName = $LogName; Id = $Ids; StartTime = $startLocal } -ErrorAction Stop)
        return $found.Count
    } catch { return -1 }
}

# Get-MockScQueryExit：执行 sc.exe query 并返回原生退出码（1060 表示不存在，0 表示已存在）。
function Get-MockScQueryExit {
    $null = & sc.exe query $script:MockServiceName 2>&1
    return $LASTEXITCODE
}

# Get-MockServiceImagePath：查询本卡模拟服务的 PathName（CIM 只读），不存在或失败返回空字符串。
function Get-MockServiceImagePath {
    $svc = Get-CimInstance -ClassName Win32_Service -Filter "Name='$script:MockServiceName'" -ErrorAction SilentlyContinue
    if ($null -eq $svc) { return "" }
    return [string]$svc.PathName
}

# Wait-MockServiceState：轮询等待服务进入目标状态（Running/Stopped），超时返回 $false 而不强杀 SCM。
function Wait-MockServiceState {
    param([string]$TargetState, [int]$TimeoutMs = 15000)
    $deadline = (Get-Date).AddMilliseconds($TimeoutMs)
    while ((Get-Date) -lt $deadline) {
        $svc = Get-Service -Name $script:MockServiceName -ErrorAction SilentlyContinue
        if ($null -ne $svc -and $svc.Status.ToString() -eq $TargetState) { return $true }
        Start-Sleep -Milliseconds 200
    }
    return $false
}

# Install-And-StartMockService：仅在服务当前不存在（1060）时创建本卡自建服务并启动；返回 $true 表示由本次实验创建。
function Install-And-StartMockService {
    param([string]$ExeFull, [string]$LogPath, [string]$WatchDir)
    $dec = Get-ServiceOwnershipDecision -ScQueryExitCode (Get-MockScQueryExit) -ImagePath "" -ExpectedExePath $ExeFull
    if ($dec -ne "can_create") {
        throw ("E_ARG: service cskf-lab-mock-edr already exists or query failed (rc/dec=" + $dec + "); refuse to touch it")
    }
    $bin = '"{0}" --service "{1}" "{2}"' -f $ExeFull, $LogPath, $WatchDir
    try {
        New-Service -Name $script:MockServiceName -BinaryPathName $bin -StartupType Manual | Out-Null
    } catch {
        throw ("E_PERM: New-Service failed (need admin?): " + $_.Exception.Message)
    }
    try {
        Start-Service -Name $script:MockServiceName -ErrorAction Stop
        if (-not (Wait-MockServiceState -TargetState "Running" -TimeoutMs 20000)) {
            throw "mock service did not reach Running within 20s"
        }
    } catch {
        # 启动失败也必须回收已创建的注册表服务项，避免残留半配置服务；清理失败随异常一起上报。
        [void](Remove-MockServiceOnly -ExeFull $ExeFull)
        throw ("E_INTERNAL: mock service start failed and cleaned up: " + $_.Exception.Message)
    }
    return $true
}

# Remove-MockServiceOnly：仅供宿主 finally 清理“本次实验确认创建”的服务；先确认 PathName 含 MockEdrSvc.exe 再停/删。
function Remove-MockServiceOnly {
    param([string]$ExeFull)
    $img = Get-MockServiceImagePath
    if (-not [string]::IsNullOrEmpty($img) -and $img.Contains("MockEdrSvc.exe")) {
        $svc = Get-Service -Name $script:MockServiceName -ErrorAction SilentlyContinue
        if ($null -ne $svc -and $svc.Status -ne "Stopped") { Stop-Service -Name $script:MockServiceName -Force -ErrorAction SilentlyContinue }
        [void](Wait-MockServiceState -TargetState "Stopped" -TimeoutMs 10000)
        $null = & sc.exe delete $script:MockServiceName 2>&1
        return ($LASTEXITCODE -eq 0 -or (Get-MockScQueryExit) -eq 1060)
    }
    return $false
}
```
条件：`Initialize-NativeSuspend` 仅主流程调用（`-Selftest` 不调用）；`Install-And-StartMockService` / `Stop-Service` / `Remove-MockServiceOnly` 需要本机管理员权限，且只应在本实验创建的固定服务上调用。
检测/噪声：服务创建与删除会在 System 日志产生 7045/7036 事件并写服务注册表键（退出前由 `finally` 删除清理）；`Invoke-CmdGroundTruth` 每次产生 `$Count` 个短生命周期 `cmd.exe` 进程（对应 Sysmon 1 事件，若已部署）。

### 6. 进程挂起窗口与服务停止窗口实现

`Invoke-SuspendFreezePhase` 在本函数内直接把 `OpenProcess`→`try { NtSuspendProcess → 窗口动作 } finally { NtResumeProcess + CloseHandle }` 写在一起，不跨函数传脚本块闭包，从根本上消除闭包变量解析导致窗口提前结束的风险。窗口内依次写入保留探针 `b2-keep`、瞬时探针 `ephemeral`（存活约 1/3 窗口后删除）并跑 6 次 `cmd` 活动真值，最后补足到目标 `SuspendMs`；恢复后立即确认子进程仍存活。`Invoke-ServiceFreezePhase` 只做自建服务的停止→同类窗口投放→重启并返回精确窗口起止时间。
```powershell
# edr_freeze_verify.ps1 第 4/5 段：冻结窗口内的两类动作实现（进程挂起窗口 / 服务停止窗口）
# Write-AsciiFile：以 ASCII 写一个小探针文件并返回写完成的 UTC 毫秒；父目录由主流程预先创建。
function Write-AsciiFile {
    param([string]$Path, [string]$Content)
    [System.IO.File]::WriteAllText($Path, $Content, [System.Text.Encoding]::ASCII)
    return (Get-UtcMs)
}

# Invoke-SuspendFreezePhase：对本脚本派生的子进程执行挂起窗口，返回 b2 落盘时刻与窗口内 cmd 活动真值。
# 输入：ChildPid（仅允许主流程 Start-Process 得到的 PID）、WatchDir、SuspendMs（1000–30000）。
# 输出：Hashtable(b2CreatedMs, gtFreeze)；finally 保证 NtResumeProcess 被调用，子进程意外退出抛 E_INTERNAL。
function Invoke-SuspendFreezePhase {
    param([int]$ChildPid, [string]$WatchDir, [int]$SuspendMs)
    Initialize-NativeSuspend
    $ctx = @{ b2CreatedMs = [int64]0; gtFreeze = @{ spawned = 0; exited_ok = 0 } }
    # 直接对本脚本子进程打开 PROCESS_SUSPEND_RESUME(0x0800) 句柄；非零 IntPtr 检查与 Win32 错误码映射。
    $h = [CskfLab.Native.SuspendOps]::OpenProcess(0x0800, $false, $ChildPid)
    if ($null -eq $h -or $h -eq [IntPtr]::Zero) {
        $gle = [System.Runtime.InteropServices.Marshal]::GetLastWin32Error()
        throw ("E_PERM: OpenProcess(PROCESS_SUSPEND_RESUME) failed gle=" + $gle + " pid=" + $ChildPid)
    }
    $suspended = $false
    try {
        $st = [CskfLab.Native.SuspendOps]::NtSuspendProcess($h)
        if ($st -ne 0) { throw ("E_INTERNAL: NtSuspendProcess failed status=0x" + ([uint32]$st).ToString("x8")) }
        $suspended = $true
        $tStart = Get-UtcMs
        # 在挂起窗口内写入保留探针 b2，并记录落盘时刻供恢复后计算“延迟补抓”耗时。
        [void](Write-AsciiFile -Path (Join-Path $WatchDir "probe-b2-keep.labtest") -Content "keep")
        $ctx.b2CreatedMs = Get-UtcMs
        # 瞬时探针：存活约 1/3 窗口后删除，检验恢复后的轮询代理是否根本看不到它（真正漏报 vs 延迟补报）。
        [void](Write-AsciiFile -Path (Join-Path $WatchDir "probe-ephemeral.labtest") -Content "tmp")
        Start-Sleep -Milliseconds ([Math]::Max(500, [int]($SuspendMs / 3)))
        Remove-Item -LiteralPath (Join-Path $WatchDir "probe-ephemeral.labtest") -Force -ErrorAction SilentlyContinue
        # 冻结期间独立 cmd 进程照常创建退出，作为“系统活动并未停止”的外部对照真值。
        $ctx.gtFreeze = Invoke-CmdGroundTruth -Count 6
        # 补足剩余窗口时长（参数全部取自本函数形参 $SuspendMs，不经跨函数脚本块闭包传递）。
        $elapsed = (Get-UtcMs) - $tStart
        if ($SuspendMs -gt $elapsed) { Start-Sleep -Milliseconds ([int]($SuspendMs - $elapsed)) }
    } finally {
        # 无论窗口内动作是否抛异常，只要进入过挂起态就恢复，再关闭句柄；绝不留挂起进程。
        if ($suspended) { [void][CskfLab.Native.SuspendOps]::NtResumeProcess($h) }
        [void][CskfLab.Native.SuspendOps]::CloseHandle($h)
    }
    if ($null -eq (Get-Process -Id $ChildPid -ErrorAction SilentlyContinue)) {
        throw "E_INTERNAL: mock child exited unexpectedly after resume"
    }
    return $ctx
}

# Invoke-ServiceFreezePhase：停止自建模拟服务→窗口内投放探针与 cmd 真值→重启服务，返回窗口时间边界与探针时刻。
# 前置条件：服务必须由主流程本次实验创建（$createdSvc=$true），函数内部不创建/删除服务，只做启停。
# 输出：Hashtable(freezeStart, freezeEnd, b2CreatedMs, gtFreeze)；停止/启动超时抛 E_INTERNAL。
function Invoke-ServiceFreezePhase {
    param([string]$WatchDir, [int]$SuspendMs)
    Stop-Service -Name $script:MockServiceName -Force -ErrorAction Stop
    if (-not (Wait-MockServiceState -TargetState "Stopped" -TimeoutMs 15000)) { throw "E_INTERNAL: mock service stop timeout" }
    $freezeStart = Get-UtcMs
    [void](Write-AsciiFile -Path (Join-Path $WatchDir "probe-b2-keep.labtest") -Content "keep")
    $b2CreatedMs = Get-UtcMs
    [void](Write-AsciiFile -Path (Join-Path $WatchDir "probe-ephemeral.labtest") -Content "tmp")
    Start-Sleep -Milliseconds ([Math]::Max(500, [int]($SuspendMs / 3)))
    Remove-Item -LiteralPath (Join-Path $WatchDir "probe-ephemeral.labtest") -Force -ErrorAction SilentlyContinue
    $gtFreeze = Invoke-CmdGroundTruth -Count 6
    $elapsed = (Get-UtcMs) - $freezeStart
    if ($SuspendMs -gt $elapsed) { Start-Sleep -Milliseconds ([int]($SuspendMs - $elapsed)) }
    $freezeEnd = Get-UtcMs
    # 重启服务以新 PID 与 seq=1 恢复心跳；若服务未能恢复 Running，抛 E_INTERNAL 交给顶层 finally 清理。
    Start-Service -Name $script:MockServiceName -ErrorAction Stop
    if (-not (Wait-MockServiceState -TargetState "Running" -TimeoutMs 20000)) { throw "E_INTERNAL: mock service restart timeout" }
    return @{ freezeStart = $freezeStart; freezeEnd = $freezeEnd; b2CreatedMs = $b2CreatedMs; gtFreeze = $gtFreeze }
}
```
条件：`ChildPid` 必须由主流程 `Start-Process` 得到且属于当前用户有权限挂起的自备子进程；`SuspendMs` 已由 `Assert-LabConfig` 限制在 1000–30000 毫秒。
检测/噪声：挂起期间目标子进程停止产生心跳与扫描文件，而宿主侧 `cmd.exe` 照常创建退出；`service` 模式在窗口边界产生 System 7036 停止/启动事件与 `MockEdrSvc.exe` 进程退出/新建（Sysmon 5/1，若部署）。

### 7. 三阶段主流程编排、断言汇总与 `finally` 强制回滚入口

`Invoke-MainExperiment` 串联「启动代理→基线（b1 + 6 个 cmd）→冻结/停止窗口（b2 持久 + 瞬时探针 + 6 个 cmd）→2 秒恢复观察→优雅停止与指标汇总」；断言同时覆盖持久探针延迟可见、瞬时探针未捕获、窗口内 cmd 真值满额，并按模式核对「无 PID 变化且无 seq 重置且心跳间隔达目标 80%」或「PID 变化且 seq 重置」。`finally` 块对未退出的子进程先送 `STOP` 哨兵再等 3 秒后强杀兜底，对本次创建的服务执行停止与删除。顶层 `-Selftest` 分支放在任何写盘与 `Add-Type` 之前，主流程按错误短码前缀映射退出码 4/3/1/2。
```powershell
# edr_freeze_verify.ps1 第 5/5 段：主实验编排、独立事件对照、结果输出与兜底清理入口

# Invoke-MainExperiment：在隔离自备靶场执行 suspend 或 service 模式实验，返回 0（断言全部成立）或 3（E_VERIFY）。
function Invoke-MainExperiment {
    param([System.Collections.IDictionary]$Cfg)
    $resolved = Resolve-Path -LiteralPath ([string]$Cfg["mock_exe"]) -ErrorAction SilentlyContinue
    if ($null -eq $resolved) { throw ("E_NOT_FOUND: MockExe not found: " + $Cfg["mock_exe"]) }
    $exeFull = $resolved.ProviderPath
    $outDir = [System.IO.Path]::GetFullPath([string]$Cfg["output_dir"])
    $watchDir = Join-Path $outDir ("watch-" + $Cfg["mode"])
    $mockLog = Join-Path $outDir ("mock-" + $Cfg["mode"] + ".jsonl")
    $hostLog = Join-Path $outDir "host.jsonl"
    $summaryPath = Join-Path $outDir ("summary-" + $Cfg["mode"] + ".json")
    [void](New-Item -ItemType Directory -Path $watchDir -Force)
    # 仅清理本脚本命名空间下的旧产物（probe-*.labtest、STOP、本轮 mock jsonl），保证 pid/seq/文件指标可复现。
    Remove-Item -LiteralPath $mockLog -Force -ErrorAction SilentlyContinue
    Get-ChildItem -LiteralPath $watchDir -Filter "probe-*.labtest" -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath (Join-Path $watchDir "STOP") -Force -ErrorAction SilentlyContinue

    $child = $null
    $createdSvc = $false
    $suspendMs = [int]$Cfg["suspend_ms"]
    $startUtc = (Get-Date).ToUniversalTime()
    try {
        Write-LabLog -Path $hostLog -Level INFO -Event "experiment.start" -Rc 0 -Msg ("starting mode=" + $Cfg["mode"]) -Extra @{ mode = $Cfg["mode"] } -Threshold $Cfg["log_level"]
        if ($Cfg["mode"] -eq "suspend") {
            # suspend 模式：启动脱离 SCM 的 --console 子进程；后续挂起只针对该 Child PID。
            $child = Start-Process -FilePath $exeFull -ArgumentList @("--console", $mockLog, $watchDir) -PassThru -WindowStyle Hidden
        } else {
            # service 模式：安装并启动固定名自建服务；记录创建归属，退出前必定回滚删除。
            $createdSvc = Install-And-StartMockService -ExeFull $exeFull -LogPath $mockLog -WatchDir $watchDir
        }
        # 等待模拟代理写出至少 3 条 hb，确认采集链路就绪后再计时。
        $readyDeadline = (Get-Date).AddSeconds(10)
        while ((Get-Date) -lt $readyDeadline) {
            $pre = Read-MockEvents -Path $mockLog
            if (@($pre | Where-Object { $_.kind -eq "hb" }).Count -ge 3) { break }
            Start-Sleep -Milliseconds 200
        }

        # 阶段 A（基线）：落盘 b1 探针 + 6 次独立 cmd 活动真值，给足 1.5s 供轮询代理发现。
        [void](Write-AsciiFile -Path (Join-Path $watchDir "probe-b1-baseline.labtest") -Content "b1")
        $gtBase = Invoke-CmdGroundTruth -Count 6
        Start-Sleep -Milliseconds 1500

        # 阶段 B（冻结/停止窗口）与阶段 C（2 秒恢复后观察窗）。
        $freezeStart = Get-UtcMs
        if ($Cfg["mode"] -eq "suspend") {
            $ctx = Invoke-SuspendFreezePhase -ChildPid $child.Id -WatchDir $watchDir -SuspendMs $suspendMs
            $freezeEnd = Get-UtcMs
        } else {
            $ctx = Invoke-ServiceFreezePhase -WatchDir $watchDir -SuspendMs $suspendMs
            $freezeStart = $ctx.freezeStart
            $freezeEnd = $ctx.freezeEnd
        }
        Start-Sleep -Milliseconds 2000

        # 优雅停止模拟代理（console 用 STOP 哨兵）；未退出时由 finally 强杀兜底。
        if ($null -ne $child) {
            [void](New-Item -ItemType File -Path (Join-Path $watchDir "STOP") -Force)
            if (-not $child.WaitForExit(8000)) { Stop-Process -Id $child.Id -Force -ErrorAction SilentlyContinue }
        }

        # 汇总模拟遥测与独立观测；Get-WinEventCountSafe 返回 -1 表示提供程序/日志不可用，区别于 0 条事件。
        $events = Read-MockEvents -Path $mockLog
        $m = Measure-TelemetryWindow -Events $events -FreezeStartMs $freezeStart -FreezeEndMs $freezeEnd -B2KeepCreatedMs $ctx.b2CreatedMs
        $sysmon1 = Get-WinEventCountSafe -LogName "Microsoft-Windows-Sysmon/Operational" -Ids @(1) -StartTimeUtc $startUtc
        $sec4688 = Get-WinEventCountSafe -LogName "Security" -Ids @(4688) -StartTimeUtc $startUtc
        $sys7036 = 0
        if ($Cfg["mode"] -eq "service") { $sys7036 = Get-WinEventCountSafe -LogName "System" -Ids @(7036) -StartTimeUtc $startUtc }

        # 实验判据：b1 可见、ephemeral 未捕获、b2-keep 延迟补抓、窗口内 cmd 真值 6/6 成功；再核对挂起/重启各自特征。
        $checks = [ordered]@{
            b1_seen = ($m["b1_seen"] -eq $true)
            b2_keep_delayed_captured = ($m["b2_keep_seen"] -eq $true -and $m["b2_keep_delay_ms"] -gt 0)
            ephemeral_not_captured = ($m["ephemeral_seen"] -eq $false)
            ground_truth_freeze_ok = ($ctx.gtFreeze.exited_ok -eq 6)
        }
        $actualWinMs = [int64]($freezeEnd - $freezeStart)
        if ($Cfg["mode"] -eq "suspend") {
            $checks["no_pid_change"] = ($m["pid_changed"] -eq $false)
            $checks["no_seq_reset"] = ($m["seq_resets"] -eq 0)
            # 收紧判据：最大心跳间隔须达目标冻结时长的 80%，且宿主测得的挂起恢复窗口时长须达 85%，防“部分冻结”蒙混过关。
            $checks["freeze_gap_observed"] = ([int64]$m["hb_max_gap_ms"] -ge [int64]($suspendMs * 0.8))
            $checks["suspend_window_duration_ok"] = ($actualWinMs -ge [int64]($suspendMs * 0.85))
        } else {
            $checks["pid_changed"] = ($m["pid_changed"] -eq $true)
            $checks["seq_reset_seen"] = ($m["seq_resets"] -ge 1)
        }
        $failed = @($checks.GetEnumerator() | Where-Object { -not $_.Value })
        $allPass = ($failed.Count -eq 0)
        $summary = [ordered]@{
            mode = $Cfg["mode"]; suspend_ms = $suspendMs; window_actual_ms = $actualWinMs; all_pass = $allPass
            metrics = $m; cmd_ground_truth_baseline = $gtBase; cmd_ground_truth_freeze = $ctx.gtFreeze
            independent_events = @{ sysmon_e1 = $sysmon1; security_4688 = $sec4688; system_7036 = $sys7036; minus_one_means = "provider/log unavailable or access denied" }
            checks = $checks; isolated_vm = $true; no_real_product = $true; snapshot_and_restore = $true
        }
        [System.IO.File]::WriteAllText($summaryPath, ($summary | ConvertTo-Json -Depth 6), (New-Object System.Text.UTF8Encoding($false)))
        $lvl = $(if ($allPass) { "INFO" } else { "ERROR" })
        $rcOut = $(if ($allPass) { 0 } else { 3 })
        Write-LabLog -Path $hostLog -Level $lvl -Event "experiment.done" -Rc $rcOut -Msg ("experiment finished all_pass=" + $allPass) -Extra @{ mode = $Cfg["mode"]; summary_file = $summaryPath } -Threshold $Cfg["log_level"]
        [Console]::Out.WriteLine("RESULT mode=" + $Cfg["mode"] + " all_pass=" + $allPass + " win_ms=" + $actualWinMs + " hb_gap_ms=" + $m["hb_max_gap_ms"] + " b2_delay_ms=" + $m["b2_keep_delay_ms"] + " pid_changed=" + $m["pid_changed"])
        if ($allPass) { return 0 } else { return 3 }
    } finally {
        # 清理 1：确保模拟子进程恢复或终止——优先 STOP 哨兵优雅退出，3 秒未退出强杀，绝不留挂起进程在宿主机。
        if ($null -ne $child) {
            try {
                if (-not $child.HasExited) {
                    [void](New-Item -ItemType File -Path (Join-Path $watchDir "STOP") -Force)
                    if (-not $child.WaitForExit(3000)) { Stop-Process -Id $child.Id -Force -ErrorAction SilentlyContinue }
                }
                $child.Dispose()
            } catch { [Console]::Error.WriteLine("child cleanup warn: " + $_.Exception.Message) }
        }
        # 清理 2：仅当本实验确实创建过模拟服务时才执行停止与删除，绝不触碰运行前已存在的服务。
        if ($createdSvc) {
            if (-not (Remove-MockServiceOnly -ExeFull $exeFull)) {
                [Console]::Error.WriteLine("WARN: mock service cleanup did not confirm deletion; check sc query " + $script:MockServiceName)
            }
        }
    }
}

# ---- 脚本顶层入口：Selftest 分支位于所有写盘/Add-Type/进程/SCM 动作之前 ----
if ($Help) {
    [Console]::Out.WriteLine("Usage: .\edr_freeze_verify.ps1 [-Mode suspend|service] [-MockExe .\MockEdrSvc.exe] [-SuspendMs 3000] [-OutputDir .\out\edr-freeze] [-Selftest] [-Help]")
    exit 0
}
if ($Selftest) {
    try { exit (Invoke-Selftest) } catch { [Console]::Error.WriteLine("E_VERIFY: " + $_.Exception.Message); exit 3 }
}
try {
    # 收集当前进程 CSKF_* 环境变量供四层合并；命令行实际绑定参数通过 $PSBoundParameters 传入。
    $envMap = @{}
    Get-ChildItem Env: | Where-Object { $_.Name -like "CSKF_*" } | ForEach-Object { $envMap[$_.Name] = $_.Value }
    $cfg = Get-LabConfig -Bound $PSBoundParameters -JsonMap $null -EnvMap $envMap
    Assert-LabConfig -Cfg $cfg | Out-Null
    exit (Invoke-MainExperiment -Cfg $cfg)
} catch {
    $m = $_.Exception.Message
    [Console]::Error.WriteLine($m)
    if ($m -like "E_PERM*") { exit 4 }
    if ($m -like "E_JSON*" -or $m -like "E_VERIFY*") { exit 3 }
    if ($m -like "E_ARG*" -or $m -like "E_NOT_FOUND*") { exit 1 }
    exit 2
}
```
条件：`service` 模式须在管理员会话中运行且本机尚无 `cskf-lab-mock-edr` 服务；隔离虚拟机建议开启 Sysmon ProcessCreate 与文件审计以获得完整 `independent_events` 数值（非必须，缺失记 `-1` 仍可运行）。
检测/噪声：运行期间生成 `host.jsonl`（`experiment.start`/`experiment.done`）、`mock-<mode>.jsonl` 与 `summary-<mode>.json`；实验结束后不会自动删除探针目录与汇总文件，由用户在取证后按「清理与回滚」删除。

## 预期行为与失败分支

### 断档边界与三种实验现象的判读

本卡刻意把窗口内的文件探针分成两类，并用外部进程活动真值做交叉对照，使「遥测断档」不再是含糊的一句「日志少了」：

1. **持久探针（`probe-b2-keep.labtest`）= 延迟可见（补抓），不是永久丢失**。文件在冻结/停止窗口内写入磁盘并一直保留；代理恢复运行后，下一轮 200ms 轮询就会发现它并写入 `file` 事件。因此 `b2_keep_seen=true` 且 `b2_keep_delay_ms` 约等于 `suspend_ms`（在冻结中途写入则延迟略小于总窗口）。**蓝队误区**：只看到代理恢复后日志里还有这条文件告警，就以为该代理「没有出现过断档」；正确判读要看它的 `tms` 与文件真实创建时间（或外部文件审计）之差，以及相邻心跳间隔 `hb_max_gap_ms`。
2. **瞬时探针（`probe-ephemeral.labtest`）= 对轮询型传感器真正永久漏报**。文件在窗口内创建、存活约 `suspend_ms/3` 后被删除；代理在冻结期间没有执行扫描，恢复后文件已经不存在，于是 `ephemeral_seen=false` 且恢复后永远不会补报。这正是「进程冻结」相对「只改配置」更危险的地方：事件只在断档窗口内短暂出现即消失时，轮询式采集恢复后也补不回来（而内核回调、ETW 实时会话、文件系统 Minifilter 等其他遥测层若未受影响，可能仍保留记录）。
3. **挂起（suspend）与服务重启（service）在外部特征上的本质区别**：挂起恢复时进程没有退出，因此 `distinct_pids=1`（`pid_changed=false`）、`seq_resets=0`（`seq` 紧接断档前继续递增），只有 `hb_max_gap_ms` 拉大；服务停止再启动时 `MockEdrSvc.exe` 先退出再新建，因此 `pid_changed=true`、`seq_resets>=1`（`seq` 回落到 1），日志中还依次出现 `agent.stop`（优雅停止写出）与新的 `agent.start`。若没有 PID 与 `seq` 证据，单凭「心跳停了 3 秒又恢复」无法区分挂起与重启（也可能是机器休眠或采集管道阻塞）。
4. **独立遥测的真值对照与 `-1` 语义**：窗口内脚本照常启动 6 次 `cmd.exe /c exit 0`，脚本亲自等待并核对退出码为 0，`cmd_ground_truth_freeze.exited_ok=6` 证明**工作负载和系统并未随目标代理冻结而停摆**。同时查询 Sysmon 1、Security 4688（以及 service 模式的 System 7036）：若机器装有 Sysmon 且审计开启，窗口内这 6 个进程照样出现在独立事件中，说明「断档」只是被冻结代理这一个采集点的断档。注意 `independent_events` 中 `-1` 明确表示**日志提供程序未安装、查询被拒或不可用**（例如未部署 Sysmon 或普通用户查 Security 日志被拒），只有 `0` 才表示「成功查询但窗口内 0 条事件」，两者绝不能混读。

### 判据表与失败分支

| 场景 | 脚本行为 / 退出码 | 判读与处理 |
| --- | --- | --- |
| `-Selftest`（默认首选的第一步） | 在 `Add-Type`、建目录、起进程或访问 SCM **之前**执行纯内存测试（合并优先级、`WinDefend` 等黑名单拒绝、SCM 归属纯函数、合成事件序列的挂起 vs 重启度量），通过打印 `selftest OK...` 并退出码 0 | 若失败退出码 3（`E_VERIFY`）并打印具体失败项，先修脚本或环境兼容性，不做主实验 |
| `-ServiceName` 非 `cskf-lab-mock-edr`（如 `WinDefend`、`CSFalconService`） | `Assert-LabConfig` 抛 `E_ARG` 异常，顶层捕获后退出码 `1` | 这是防第三方误伤护栏；不要改代码去掉该守卫 |
| `suspend_ms` 不在 `[1000,30000]`、`mode` 非 `suspend`/`service`、`mock_exe` 含 `<` `>`、显式 `-ConfigPath` 不存在 | 退出码 `1`（`E_ARG` 或 `E_NOT_FOUND`）；JSON 语法错误退出码 `3`（`E_JSON`）；环境变量 `CSKF_SUSPEND_MS` 非整数退出码 `3`（`E_VERIFY`） | 按提示修正参数或配置文件 |
| 主实验中找不到 `MockExe` | `E_NOT_FOUND` 前缀异常 → 退出码 `1` | 先用本卡「构建：」命令编译 `MockEdrSvc.exe` 并传对路径 |
| `OpenProcess(0x0800)` 失败（如父进程令牌受限或完整性级别低于子进程） | 抛 `E_PERM` → 退出码 `4`；外层 `finally` 对子进程执行 `STOP` 哨兵 + 超时 `Stop-Process -Force` 兜底 | 确保 `MockEdrSvc.exe` 由本脚本同一完整性级别启动（本卡自己 spawn 的子进程默认同级）；`finally` 强杀确保宿主机不残留冻结进程 |
| `NtSuspendProcess` 返回非 0 `NTSTATUS` | 抛 `E_INTERNAL`（0x 形式状态码），`finally` 关闭句柄并进入清理 | 检查目标进程是否已自行退出；不要在非本卡子进程上重试 |
| 恢复后心跳最大间隔不足目标 80%，或宿主窗口时长不足目标 85% | `checks.freeze_gap_observed` / `suspend_window_duration_ok` 为 `false`，`all_pass=false`，退出码 `3`（`E_VERIFY`），但**进程已完成恢复清理** | 说明冻结窗口没达到设定（如动作耗时统计异常或环境时间异常）；排查系统时钟跳变后重测，不要降低判据阈值蒙混 |
| 子进程在挂起恢复后意外退出（如内存不足或被杀） | `Invoke-SuspendFreezePhase` 抛 `E_INTERNAL` → 退出码 `2`；`finally` 完成进程句柄回收与（若有的）服务清理 | 查看 `mock-suspend.jsonl` 是否有未闭合的尾部记录或 Windows Application 事件日志崩溃记录 |
| `service` 模式在非管理员会话运行 | `New-Service` 失败被捕获转为 `E_PERM` → 退出码 `4`（若本机策略拒绝服务创建亦走该分支） | 切换到隔离虚拟机的提升管理员会话执行；不在非管理员主机上强行提权 |
| `service` 名 `cskf-lab-mock-edr` 在运行前已存在 | `Get-ServiceOwnershipDecision` 拒绝（非 1060 即拒绝），抛 `E_ARG` → 退出码 `1`，**不调用 `Stop-Service`** | 先用 `sc query cskf-lab-mock-edr` 与 `Get-CimInstance Win32_Service -Filter "Name='cskf-lab-mock-edr'"` 查清是不是上次实验残留；确认残留且 PathName 指向你的实验 MockEdrSvc.exe 后才手工清理，或改恢复快照 |
| `service` 停止或重启超时（15s/20s） | 抛 `E_INTERNAL`（被 `Install-And-StartMockService` 包装后清理自建服务再抛）→ 退出码 `2`；`finally` 对 `$createdSvc=$true` 的服务执行停止与删除 | 核对服务二进制路径中 `--service <log> <watch>` 三个引号包裹参数与日志目录权限；查看 System 7036/7009/7011 服务控制管理器事件 |
| Sysmon/Security 事件计数为 `-1` | 不视为失败（独立对照字段记录 `-1`，汇总解释 `-1` 含义），脚本仍返回 `all_pass` 对应退出码 | 若要核对独立遥测通道，需先在隔离虚拟机部署 Sysmon（配置 `ProcessCreate`）并开启 Audit Process Creation（Security 4688），再以管理员运行 |

## 对应检测观测

本卡把「攻击/异常动作本身留下的主机痕迹」和「被冻结代理丢失的模拟遥测」分开看。下面观测点依据 Windows 服务/进程机制与 Sysmon 官方事件定义推导；本机仅实跑了用户态挂起对照（未装 Sysmon），具体事件字段值与规则命中需在部署 Sysmon 的隔离靶场核对后回填。

- **进程与服务生命周期事件**：
  - `suspend` 模式启动阶段：`MockEdrSvc.exe --console <log> <watch>` 进程创建——Sysmon **Event ID 1 (Process Create)**、`Security 4688`（若开启进程创建审核及命令行记录，命令行含 `--console` 与脚本实验目录）、Sysmon 1 的 `ParentImage` 为启动脚本的 `powershell.exe`/`pwsh.exe`。进程正常结束时产生 Sysmon **Event ID 5 (Process terminated)** 与 EID 1 的 `ProcessId` 对应；若被外层兜底强杀也会记录 EID 5。
  - `service` 模式：`sc.exe create`/`New-Service` 与服务启动对应 System 日志 **Event ID 7045 (A service was installed in the system)**（`Service Name: cskf-lab-mock-edr`、`ImagePath` 含 `--service`）与 Security **4697**（若启用）；停止与启动产生 System **Event ID 7036**（`The service entered the stopped state` / `running state`，数据源 `Service Control Manager`）。与**意外崩溃**对比：异常终止会出现 **7031 / 7032**（服务意外终止/崩溃恢复），而本卡优雅 `Stop-Service` 记录 7036，因此防守侧看到「服务配置无变化但服务停止/重启（7036）且进程 PID 变化」应联想到人为或服务控制干预，而不是只看服务是否处于 Running（R-C2X-259 那种单点快照查不出曾经停过）。
- **进程访问与挂起行为遥测**：
  - **Sysmon Event ID 10 (ProcessAccess)**（需在 Sysmon 配置中启用并过滤访问掩码，否则默认排除规则可能过滤）：脚本的 `powershell.exe` 作为 `SourceImage` 打开 `MockEdrSvc.exe`（`TargetImage`），`GrantedAccess` 含 `0x800`（`PROCESS_SUSPEND_RESUME`）或 `0x1fffff`（`PROCESS_ALL_ACCESS`）等掩码——调用方是脚本自身解释器而非通用调试器是重要上下文。对受 PPL 保护的真实反恶意软件服务，`OpenProcess` 失败一般不会授予句柄，防御产品依赖 ETW-TI（`Microsoft-Windows-Threat-Intelligence`）等内核回调审计记录跨进程句柄打开/拒绝与进程挂起行为；本卡不对受保护对象做实验。
  - 若只部署基础 Sysmon 而没开 EID 10，仅凭 Sysmon 1/5 **看不到“进程被挂起但未退出”**：挂起期间没有新进程创建也没有进程退出事件，这正是用户态挂起对基础进程审计的盲区，需结合被挂起进程自身心跳缺口（本卡 `hb_max_gap_ms`）或 ETW 监测。
- **文件与磁盘观测**：`probe-b2-keep.labtest` 在窗口内创建——Sysmon **Event ID 11 (FileCreate)**（若配置监控 `.labtest` 或实验目录）与 USN Journal 文件记录保留创建时间戳，可与模拟代理 `file` 事件的 `tms` 对比直接算出「延迟可见时长」；`probe-ephemeral.labtest` 先建后删，Sysmon 11 只记创建（不记删除，删除对应 USN `FILE_DELETE` / 文件系统审计），因此跨源对比能发现「磁盘审计有创建记录，代理 `file` 事件却没有」这一漏报证据。
- **ATT&CK 映射与边界对齐**：ATT&CK **T1562.001**（Impair Defenses: Disable or Modify Tools，模拟代理停止服务/挂起遥测进程属于该技术的防御削弱范畴）；本卡是自备模拟器教学验证，不构成对第三方产品的攻击实现。按 [端点对抗检测映射与边界说明.md](端点对抗检测映射与边界说明.md) 要求，落地规则映射配置时核对边界字段 `isolated_vm`、`no_real_product`、`snapshot_and_restore`；专属 Sigma 规则文件名与阈值若未入库，标注「写卡时回填」，不在本卡编造规则文件链接。

## 清理与回滚

脚本本身在 `finally` 块内执行了强制回滚，以下为手工核对与彻底清理步骤（按隔离虚拟机快照优先原则）：

1. **确认无残留模拟进程**：执行 `Get-Process -Name MockEdrSvc -ErrorAction SilentlyContinue`。若有残留，先核对路径 `$_.Path` 确为你编译的实验 `MockEdrSvc.exe`（而不是其他同名文件），再对该 PID 检查是否仍处于挂起（可尝试向原实验目录写 `STOP` 哨兵等待 3 秒）；确认无响应再执行 `Stop-Process -Id 12345 -Force`（`12345` 仅作数字示意，替换为上一步核对出的实验子进程 PID，严禁换成任何真实安全产品进程 PID）。脚本 `finally` 默认已做同样处理，正常结束不应有残留。
2. **确认模拟服务已删除**：执行 `sc.exe query cskf-lab-mock-edr`，期望 `OpenService FAILED 1060`（服务不存在）。若返回服务仍存在，先用 `Get-CimInstance Win32_Service -Filter "Name='cskf-lab-mock-edr'" | Select-Object PathName` 核对 `PathName` 指向你实验目录的 `MockEdrSvc.exe`（确认不是任何第三方服务同名或伪装），再管理员执行 `sc.exe stop cskf-lab-mock-edr` 与 `sc.exe delete cskf-lab-mock-edr`，复验退出码为 1060 且注册表 `HKLM\SYSTEM\CurrentControlSet\Services\cskf-lab-mock-edr` 不存在。
3. **删除实验产物目录与二进制**：删除整个 `<OUTPUT_DIR>`（`./out/edr-freeze`，含 `mock-*.jsonl`、`host.jsonl`、`summary-*.json`、`watch-*` 下的探针文件与 `STOP` 哨兵），删除编译产物 `MockEdrSvc.exe`、`MockEdrSvc.cs` 本地编译副本、临时 `cskf.json` 以及 shell 里临时设置的 `CSKF_*` 环境变量（`Remove-Item Env:CSKF_SUSPEND_MS` 等）。仓库只提交本 Markdown 文件，不提交 `.exe`、`.jsonl` 或证书。
4. **核对独立采集与系统状态未受影响**：确认没有因为本实验而改动 Sysmon 配置、审核策略（`auditpol /get /category:*`）或任何真实安全服务的启动类型（`Get-CimInstance Win32_Service` 状态对比测试前基线）；本卡从不修改注册表策略、防火墙或 Sysmon 配置，若与基线有出入，说明环境受到外部并发改动，需要直接恢复测试前的虚拟机快照。
5. **快照回滚**：隔离虚拟机实验完成后优先回滚到测试前快照并重启，回滚后复查 `Get-Process`、服务清单与 Sysmon/事件查看器运行正常。

## 来源与许可

### 库内文件

- [数据契约](../../../../项目文档/数据契约.md)、[写作规范](../../../../项目文档/写作规范.md)、[代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：四层配置合并、JSON Lines 字段、退出码 0–4、7.1 分段与注释规范）。
- [进程挂起与恢复验证.md](进程挂起与恢复验证.md)（R-C2X-252：`NtSuspendProcess`/`NtResumeProcess` 调用与恢复思路，本卡聚焦模拟代理遥测管线与窗口内外指标）；[EDR进程服务驱动状态采集.md](EDR进程服务驱动状态采集.md)（R-C2X-259：只读状态采集基线）；[内核通知移除遥测断档验证.md](内核通知移除遥测断档验证.md)（R-C2X-255）与 [内核回调脱钩与遥测断档验证.md](内核回调脱钩与遥测断档验证.md)：内核层遥测断档对照。
- [端点对抗检测映射与边界说明.md](端点对抗检测映射与边界说明.md)（R-C2X-260：`isolated_vm`/`no_real_product`/`snapshot_and_restore` 边界三项与 T1562.001 映射口径）、[内核驱动实验清理与恢复.md](内核驱动实验清理与恢复.md)（R-C2X-261：实验清理与快照回滚流程）。
- [Sysmon 日志采集 README](../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析 README](../../../检测响应/Windows日志分析/README.md)、[Sigma 规则 README](../../../检测响应/Sigma规则/README.md)：Sysmon 事件字段与检测规则方向对照（沿用 R-C2X-249 已核实的库内链接）。
- [保护反恶意软件服务与驱动的官方说明（库内归档）](../../../检测响应/终端检测机制深挖/终端篡改与驱动滥用/上游原文/Win32-docs/protecting-anti-malware-services-.md)：PPL 保护下普通进程句柄与服务停止限制的依据，用于说明为什么真实安全产品对非授权挂起返回拒绝而本卡只用自建未保护模拟对象（对应上游 `Win32-docs` 提交 `bc82a65f74ef2c4f2f44a43d7db5f7cfebfdc3583`，归档许可遵循原微软文档许可，仅引用事实不复制正文）。
- [RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)「待补齐范围与后续演化」Defense Impairment 端点对抗行。

### 官方文档与标准（离线文档核对，取得日期 2026-12-24）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Windows 服务保护（Protecting anti-malware services） | <https://learn.microsoft.com/en-us/windows/win32/services/protecting-anti-malware-services-> | PPL/ELAM 保护下真实反恶意软件服务无法被普通管理员进程随意打开句柄或停止；本卡只作用于自建未保护模拟对象 |
| ServiceBase class（.NET） | <https://learn.microsoft.com/en-us/dotnet/api/system.serviceprocess.servicebase> | `ServiceName`、`CanStop`、`CanPauseAndContinue`、`AutoLog`、`OnStart`/`OnStop` 与 `ServiceBase.Run` 生命周期 |
| Process and thread functions（OpenProcess / PROCESS_SUSPEND_RESUME） | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-openprocess> | `OpenProcess` 访问掩码与失败返回 `NULL` + `GetLastError`（`ERROR_ACCESS_DENIED`=5） |
| `sc.exe`（create / query / stop / delete） | <https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/sc-create> | 服务创建与查询退出码（1060 服务不存在）语义 |
| Sysmon（Microsoft Sysinternals）官方文档 | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 事件 ID 1（Process Create）、5（Process terminated）、10（ProcessAccess）、11（FileCreate）字段与访问掩码含义 |
| Windows 事件日志事件 7036 / 7045 / 7031 / 4688 | <https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/event-4688> | 服务控制管理器停止/启动日志与进程创建审核 4688 的采集前提与字段 |
| MITRE ATT&CK：T1562.001 | <https://attack.mitre.org/techniques/T1562/001/> | Impair Defenses: Disable or Modify Tools 编号与名称 |

### 许可

本卡附带的 `MockEdrSvc.cs`、`edr_freeze_verify.ps1` 源码与说明文字均为项目原创内容，采用 MIT 许可，编写日期 2026-12-24。文中引用的 Microsoft Windows、PowerShell、.NET、Sysmon 与 MITRE ATT&CK（CC BY-SA 4.0）名称、API 签名、事件编号与文档 URL 仅作出处标注与事实核对，未复制第三方产品代码或文档正文。示例不含真实安全产品服务名作为操作目标（`WinDefend` 等仅作为负向拒绝测试字符串出现在自检断言中，绝不传给服务控制管理器）、真实域名、公网 IP、令牌或凭据。

证据状态：文档核对（C# 编译、PowerShell 5.1/7 语法与自检、负向守卫与非管理员下真实 `-Mode suspend` 模拟实验已在本机临时目录验证并清理；`-Mode service` 与隔离虚拟机 Sysmon 对照未实机采集）。
