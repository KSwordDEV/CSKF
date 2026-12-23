# BYOVD 服务加载与 IOCTL 调用骨架（R-C2X-251）
语言/运行时：C++17（MSVC x64，单文件用户态骨架） ｜ 平台与架构：Windows 10/11 x64 隔离测试虚拟机 ｜ 依赖与版本：Windows SDK 10.0.22621、`advapi32.lib`（SCM 与 `CryptCreateHash`）、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集） ｜ 前提与权限：已授权断网隔离 VM、无生产数据；实验前创建 `<SNAPSHOT_NAME>` 快照；管理员（UAC 已提升）且 `SeLoadDriverPrivilege` 可用；驱动须为自备教学驱动或公开漏洞已修复的旧版测试驱动 ｜ 动作：`OpenSCManagerW → CreateServiceW(SERVICE_KERNEL_DRIVER、lpBinaryPathName=<VULN_DRIVER_SYS>) → OpenServiceW → StartServiceW → QueryServiceStatusEx → CreateFileW("\\\\.\\<DEVICE_NAME>", GENERIC_READ 或 GENERIC_WRITE) → DeviceIoControl(hDevice, <IOCTL_CODE>, inBuf, inSize, outBuf, outSize, &bytesReturned, nullptr) → CloseHandle → ControlService(SERVICE_CONTROL_STOP) → DeleteService`；`<IOCTL_CODE>` 按驱动文档的 `CTL_CODE(DeviceType, Function, Method, Access)` 计算；显式区分 `ERROR_FILE_NOT_FOUND(2)`、`ERROR_ACCESS_DENIED(5)`、`ERROR_INVALID_FUNCTION(1)`、`ERROR_INSUFFICIENT_BUFFER(122)` ｜ 占位符：`<VULN_DRIVER_SYS>`、`<SERVICE_NAME>`、`<DEVICE_NAME>`、`<IOCTL_CODE>`、`<SNAPSHOT_NAME>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接清单 R-C2X-251，给出完整可编译的 C++17 单文件用户态骨架 `BYOVD服务加载与IOCTL调用.cpp`（UTF-8 无 BOM），供防守方与学习者在**已授权、断网的 Windows 10/11 x64 隔离测试虚拟机**中理解 BYOVD（Bring Your Own Vulnerable Driver）机制的两个阶段：① 以 SCM 服务方式把自备或公开已修复旧版测试驱动载入内核；② 通过设备符号链接取得句柄并发送**一次有界、无内核地址的探测 IOCTL**，观察从服务注册、驱动加载、设备打开到设备 I/O 的完整调用链与系统事件，最后按 `CloseHandle → ControlService(SERVICE_CONTROL_STOP) → DeleteService` 收尾。程序把 `ERROR_FILE_NOT_FOUND(2)`（设备符号链接未创建）、`ERROR_ACCESS_DENIED(5)`、`ERROR_INVALID_FUNCTION(1)`（IOCTL 号不匹配）、`ERROR_INSUFFICIENT_BUFFER(122)` 与签名/策略拒绝码作为显式停机分支，帮助读者把「哪一步成功、哪一步被拒绝」与 Sysmon、Security、System 事件对齐。

安全边界：

- **不提供驱动二进制、不包含内核驱动源码**。`<VULN_DRIVER_SYS>` 只指向读者用 WDK 编译的自备最小教学驱动，或公开目录中漏洞已修复、仅作历史机制教学且仅在隔离 VM 使用的旧版测试驱动；本卡不给出任何真实漏洞驱动的哈希、下载源、IOCTL 数值或请求结构。默认 `<IOCTL_CODE>` 是卡内为本教学骨架自定义的用户/vendor 区示例码 `0x8000E000`，**不是任何真实第三方驱动的 IOCTL**。
- **不实现攻击原语**。输入缓冲只含固定长度的 ASCII 探测标记与零填充，不含内核虚拟地址、物理地址、PID、MASM/寄存器值或指针字段；输出缓冲上限 4096 字节，日志只记前 16 字节十六进制前缀。程序不改写 `_EPROCESS` 保护字段、不移除内核回调、不终止受保护进程、不关闭 ETW，也不针对在售第三方产品或真实目标部署。教学驱动侧应把 `<IOCTL_CODE>` 实现为有界的回显/版本查询命令；若目标驱动把该 IOCTL 暴露为任意内核内存读写，则**不应**用本骨架联调。
- **隔离与快照是硬前提**。驱动在内核态运行，错误的 IOCTL 号、错误的缓冲布局或缺少 `DriverUnload` 例程都可能直接蓝屏；实验前必须由虚拟化平台创建名为 `<SNAPSHOT_NAME>` 的 VM 快照，网络保持隔离（无外网、无生产数据），异常后以恢复快照为最终回滚。本程序不调用虚拟化 API，只把 `<SNAPSHOT_NAME>` 写入自检摘要与日志用于证据对齐。
- **只动自己创建的服务**。`CreateServiceW` 前不修改任何既有服务；`<SERVICE_NAME>` 强制 `cskf-` 前缀，命中 `ERROR_SERVICE_EXISTS(1073)` 即停机退出，不覆盖配置、不接管他人的服务项。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../项目文档/写作规范.md)。机制与检测观测对照库内 [终端篡改与驱动滥用机制与源码拆解](../../../检测响应/终端检测机制深挖/终端篡改与驱动滥用/机制与源码拆解.md) 第 3 节与 [检测映射：服务篡改、受保护服务与 BYOVD](../../../检测响应/终端检测机制深挖/终端篡改与驱动滥用/检测映射.md) 第 2–4 节；SCM 加载链的同目录姊妹卡为 [自备测试驱动加载器（R-C2X-248）](自备测试驱动加载器.md)，本卡侧重设备句柄与 IOCTL 调用骨架，不重复原生 `NtLoadDriver` 路径。

证据状态：**文档核对**。API 顺序、参数常量、Win32 错误码语义与事件号来自库内归档微软文档、专题静态拆解与 Windows SDK 头文件口径；本卡源码**未编译、未在靶机加载驱动、未打开设备或发送 IOCTL、未采集实机 Sysmon/EVTX 事件**，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **SCM 建链的权限最小化与句柄生命周期**。`OpenSCManagerW(nullptr, nullptr, SC_MANAGER_CONNECT | SC_MANAGER_CREATE_SERVICE)` 只申请连接和创建服务权限，不用 `SC_MANAGER_ALL_ACCESS`；`CreateServiceW` 的 `dwServiceType = SERVICE_KERNEL_DRIVER`（`0x00000001`）、`dwStartType = SERVICE_DEMAND_START`（`0x00000003`，手动启动而非开机自启）、`dwErrorControl = SERVICE_ERROR_NORMAL`（`0x00000001`，失败写 System 事件日志）、`lpBinaryPathName = <VULN_DRIVER_SYS>` 盘符绝对路径，且 `lpServiceStartName`/`lpPassword` 传 `nullptr`（内核驱动不经 `svchost.exe`，无服务账户）。`CreateServiceW` 成功后立即 `CloseServiceHandle` 其返回句柄，再显式 `OpenServiceW(SERVICE_START | SERVICE_STOP | DELETE | SERVICE_QUERY_STATUS)`，严格对应清单顺序并减少 `ERROR_SERVICE_MARKED_FOR_DELETE(1072)` 残留；RAII 守卫记录 `createdByUs` 标志，只有本程序创建的服务才允许在失败或收尾时 `DeleteService`。
2. **`StartServiceW` 只是受理，状态要轮询确认**。`StartServiceW(hSvc, 0, nullptr)` 返回非零仅表示 SCM 受理启动请求，此时驱动可能处于 `SERVICE_START_PENDING`。用 `QueryServiceStatusEx(SC_STATUS_PROCESS_INFO)` 轮询 `SERVICE_STATUS_PROCESS.dwCurrentState`：到 `SERVICE_RUNNING` 才继续打开设备；若回到 `SERVICE_STOPPED` 则读取 `dwWin32ExitCode`（常见 `ERROR_INVALID_IMAGE_HASH(577)`、`ERROR_DRIVER_BLOCKED(1275)`）停机并记 `E_VERIFY`；超过 `--timeout-ms` 仍 pending 则记 `E_TIMEOUT` 停机。签名或 CI 阻止也可能在 `StartServiceW` 同步返回 577/1275，两条路径都检查。
3. **设备路径与访问掩码**。`CreateFileW` 的 `lpFileName` 为 Win32 设备命名空间路径 `L"\\\\.\\" + <DEVICE_NAME>`（源码中前缀字面量写作 `L"\\\\.\\"`，展开后如 `\\.\cskf_lab_dev`），`<DEVICE_NAME>` 只填驱动 `IoCreateSymbolicLink` 创建的符号链接名，不含 `\\.\` 前缀、不含斜杠与 `..`。`dwDesiredAccess` 按驱动设备 DACL 与 IOCTL 的 `Access` 位选择 `GENERIC_READ`、`GENERIC_WRITE` 或二者组合（本卡默认 `both`，`--device-access read|write|both` 可切换）；`dwShareMode = 0`、`lpSecurityAttributes = nullptr`、`dwCreationDisposition = OPEN_EXISTING`、`dwFlagsAndAttributes = FILE_ATTRIBUTE_NORMAL`、`hTemplateFile = nullptr`。若设备符号链接尚未创建，返回 `ERROR_FILE_NOT_FOUND(2)`；若设备 DACL 只允许特定 SID 或完整性级别，返回 `ERROR_ACCESS_DENIED(5)`。
4. **`<IOCTL_CODE>` 的 `CTL_CODE` 位布局与计算**。`CTL_CODE(DeviceType, Function, Method, Access)` 展开为 `(DeviceType << 16) | (Access << 14) | (Function << 2) | Method`：位 31–16 为设备类型（厂商自定义区 `0x8000`–`0xFFFF`），位 15–14 为访问要求（`FILE_ANY_ACCESS=0`、`FILE_READ_DATA=1`、`FILE_WRITE_DATA=2`、二者或 `3`），位 13–2 为 12 位功能号，位 1–0 为缓冲方法（`METHOD_BUFFERED=0`、`METHOD_IN_DIRECT=1`、`METHOD_OUT_DIRECT=2`、`METHOD_NEITHER=3`）。本卡默认码 `0x8000E000` 即 `CTL_CODE(0x8000, 0x0800, METHOD_BUFFERED, FILE_READ_DATA | FILE_WRITE_DATA)`；实际联调必须用**自备教学驱动文档声明**的 `DeviceType`/`Function`/`Method`/`Access` 逐项算得，或由 `--ioctl-code 0x...` 注入。本骨架强制 `METHOD_BUFFERED` 语义（I/O 管理器复制用户缓冲，避免 `METHOD_NEITHER` 把裸用户指针送入内核）并在 `main` 中校验该码低两位为 `0`；若读取旧版驱动文档得到其他 Method，须先确认其缓冲约定再改代码，不能盲目发请求。
5. **四类显式失败分支与停机语义**。① `ERROR_FILE_NOT_FOUND(2)`：多见于 `CreateFileW`，说明驱动虽进入 `SERVICE_RUNNING` 但未调用 `IoCreateSymbolicLink`、设备名拼写不符，或加载的是另一版本驱动，归 `E_NOT_FOUND`(1)；② `ERROR_ACCESS_DENIED(5)`：可能发生在 `OpenSCManagerW`、`CreateServiceW`、`StartServiceW`、`CreateFileW` 或 `DeviceIoControl`，归 `E_PERM`(4)，表示权限或设备 DACL 拒绝，不重试提权；③ `ERROR_INVALID_FUNCTION(1)`：来自 `DeviceIoControl`，表示驱动的分发例程不识别该 IOCTL 号，归 `E_VERIFY`(3)，先核对 `CTL_CODE` 计算与驱动版本；④ `ERROR_INSUFFICIENT_BUFFER(122)`：输出缓冲小于驱动要回写的字节数，归 `E_VERIFY`(3)，可增大 `--out-size`（硬上限 4096）后重做一次干净实验。命中任一支均写一条 `ERROR` 级 `chain.aborted` 日志并跳出后续步骤，由 RAII 收尾；`ERROR_BAD_LENGTH(24)`、`ERROR_INVALID_PARAMETER(87)`、`ERROR_NOT_SUPPORTED(50)` 也按 `E_VERIFY` 停机，其余未预期错误按 `E_INTERNAL`(2) 停机。
6. **`bytesReturned` 与输出缓冲边界**。`DeviceIoControl` 成功时 `lpBytesReturned` 是驱动实际写回 `outBuf` 的字节数，可能大于 `outBuf.size()` 吗？不会：I/O 管理器在 `METHOD_BUFFERED` 下按 `outSize` 限制回写；但程序仍显式断言 `bytesReturned <= outBuf.size()`，防止驱动越界写造成用户态缓冲区破坏。日志只记录回读长度与前 16 字节十六进制前缀（D02 第 4.3 节脱敏口径），不打印完整内容；输入缓冲固定为 `CSKF-PROBE` 标记加零填充，绝不接受调用方传入的内核地址或长度字段。
7. **清理的不对称性与快照兜底**。`CloseHandle(hDevice)` 先于 `ControlService(SERVICE_CONTROL_STOP)`，避免驱动卸载后仍持有设备句柄导致停止挂起；`ControlService` 对已停止服务可能返回 `ERROR_SERVICE_NOT_ACTIVE(1062)`，视作幂等继续 `DeleteService`。若教学驱动未实现 `DriverUnload`，`ControlService` 可能返回 `ERROR_INVALID_SERVICE_CONTROL(1052)` 或 `ERROR_SERVICE_CANNOT_ACCEPT_CTRL(1061)`：此时**不删除服务键**（键删掉而驱动仍在内核会丢失卸载入口），记录 `unload.failed`(2) 并以 `<SNAPSHOT_NAME>` 快照恢复收场。`DeleteService` 只是标记删除，须等所有 `SC_HANDLE` 关闭后键才真正消失。
8. **`--selftest` 与 `<SNAPSHOT_NAME>` 的边界**。`--selftest` 只做四层配置合并、字符串与 `CTL_CODE` 校验、读取当前令牌提升状态与 `<VULN_DRIVER_SYS>` 文件属性（不读文件内容），向 `stdout` 输出服务名、设备名、计算得到的 IOCTL 十六进制值、访问模式与快照名后退出 0；即使未提升管理员也能跑通，便于离线核对配置。快照创建/恢复由虚拟化平台在 VM 外执行，程序不调用任何虚拟化接口。

## 配置、占位符与日志

占位符中 `<SERVICE_NAME>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` 属 D02 第 2 节固定表；`<VULN_DRIVER_SYS>`、`<DEVICE_NAME>`、`<IOCTL_CODE>`、`<SNAPSHOT_NAME>` 为本卡按 R-C2X-251 清单行声明的卡级占位符（跨卡复用前应先登记 D02 第 2 节并同步 D18 术语表）。每张占位符都遵循「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏」四层注入。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<VULN_DRIVER_SYS>`（清单指定） | path，默认 `C:\lab\drivers\cskf_demo.sys`；≤260 字符，绝对盘符路径，`.sys` 结尾 | `vuln_driver_sys` | `CSKF_VULN_DRIVER_SYS` | `CSKF_VULN_DRIVER_SYS_DEFAULT` | `--vuln-driver-sys` | `CreateServiceW` 的 `lpBinaryPathName`；不含 `"`、`..` 与控制字符；自备或公开已修复旧版测试驱动，不提交二进制 |
| `<SERVICE_NAME>`（D02 2.7） | string，默认 `cskf-byovd-svc`；D02 约束 1–64 字符 `[A-Za-z0-9_-]` | `service_name` | `CSKF_SERVICE_NAME` | `CSKF_SERVICE_NAME_DEFAULT` | `--service-name` | 本卡收紧为 **`cskf-` 前缀**且 ≤64 字符；只创建/停止/删除自建服务，命中 1073 立即停机 |
| `<DEVICE_NAME>`（清单指定） | string，默认 `cskf_lab_dev`；1–64 字符 `[A-Za-z0-9_-]` | `device_name` | `CSKF_DEVICE_NAME` | `CSKF_DEVICE_NAME_DEFAULT` | `--device-name` | 拼接 `L"\\\\.\\" + deviceName` 得到 `CreateFileW` 路径；禁止 `\\.\` 前缀、斜杠与 `..` |
| `<IOCTL_CODE>`（清单指定） | string（十六进制 `0x...` 或十进制），默认 `0x8000E000`；32 位无符号，低两位须为 `0`（`METHOD_BUFFERED`） | `ioctl_code` | `CSKF_IOCTL_CODE` | `CSKF_IOCTL_CODE_DEFAULT` | `--ioctl-code` | 按驱动文档 `CTL_CODE(DeviceType, Function, Method, Access)` 计算；只用于有界探测命令，默认值为本卡示例码而非真实驱动码 |
| `<SNAPSHOT_NAME>`（清单指定） | string，默认 `CSKF-ByoVD-PreLab`；1–64 字符 `[A-Za-z0-9_.-]` | `snapshot_name` | `CSKF_SNAPSHOT_NAME` | `CSKF_SNAPSHOT_NAME_DEFAULT` | `--snapshot-name` | 实验前 VM 快照名，仅写入自检摘要与日志供证据对齐；程序不执行快照操作 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | UTF-8 无 BOM JSON 对象，≤1 MiB；拒绝重复键、尾随内容与非对象顶层 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡命令行专有选项：`--action <run|unload|selftest>`（默认 `run`；`unload` 只走卸载链）、--selftest（等同 `--action selftest` 的只读自检）、`--device-access <read|write|both>`（默认 `both`，映射到 `GENERIC_READ`/`GENERIC_WRITE`）、`--in-size <bytes>`（1–256，默认 16）、`--out-size <bytes>`（1–4096，默认 64）、`--timeout-ms <ms>`（1000–120000，默认 15000）、`--help`。

合并顺序：命令行 > `CSKF_*` 环境变量（非空）> JSON 字段 > 编译期默认宏。失败归类：未知参数/缺值、数值越界、占位符格式非法、`log_level` 非枚举、显式配置不存在退出 1（`E_ARG`）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象或超 1 MiB 退出 3（`E_JSON`）；JSON 中上述字符串字段类型不是字符串退出 3（`E_VERIFY`）；配置文件读取被拒退出 4（`E_PERM`）。未知 JSON 字段忽略并各记一次 `WARN`（只记字段名，不记值）。

隔离靶场 `cskf.json` 示例（仅含本卡 7 个 JSON 字段，合法 JSON，可用 `jq -e . cskf.json` 校验）：

```json
{
  "vuln_driver_sys": "C:\\lab\\drivers\\cskf_demo.sys",
  "service_name": "cskf-byovd-svc",
  "device_name": "cskf_lab_dev",
  "ioctl_code": "0x8000E000",
  "snapshot_name": "CSKF-ByoVD-PreLab",
  "log_level": "INFO",
  "config_hint": "lab-only"
}
```
条件：仅在已授权隔离测试 VM 的临时实验目录使用；`config_hint` 演示未知字段忽略与 `WARN` 日志；文件不含令牌、私钥、真实主机或真实驱动哈希，用后删除，不提交入库。
检测/噪声：读取配置只产生普通文件读访问；`config.loaded` 只记服务名、设备名、IOCTL 十六进制值、日志级别、访问模式与快照名，不打印驱动文件内容、密钥或探测缓冲正文。

程序向 `stderr` 输出 D02 第 4 节 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `byovdskeleton`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`、`duration_ms`。本卡无 C2 会话，`session_id`/`task_id` 恒为 `""`。事件名：`config.load`、`config.unknown_field`、`config.loaded`、`preflight.ok`、`selftest.ok`、`driver.hash`、`ctl.computed`、`scm.opened`、`service.created`、`service.opened`、`service.start_pending`、`service.running`、`device.opened`、`ioctl.sent`、`ioctl.done`、`chain.ok`、`device.closed`、`service.stop_sent`、`service.stopped`、`service.deleted`、`unload.failed`、`chain.aborted`、`fatal`。阶段失败事件 `err` 形如 `E_NOT_FOUND: CreateFileW Win32 2 device symlink missing`、`E_VERIFY: DeviceIoControl Win32 1 IOCTL mismatch`、`E_VERIFY: DeviceIoControl Win32 122 output buffer too small`。

一条虚构的正常流程日志示例（时间戳为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"byovdskeleton","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: service=cskf-byovd-svc device=cskf_lab_dev ioctl=0x8000E000 access=both snapshot=CSKF-ByoVD-PreLab"}
{"ts":"2026-12-23T08:00:00.140Z","level":"INFO","component":"byovdskeleton","event":"service.running","session_id":"","task_id":"","rc":0,"msg":"SCM reported SERVICE_RUNNING: service=cskf-byovd-svc"}
{"ts":"2026-12-23T08:00:00.180Z","level":"INFO","component":"byovdskeleton","event":"device.opened","session_id":"","task_id":"","rc":0,"msg":"device handle opened: path=\\\\.\\cskf_lab_dev"}
{"ts":"2026-12-23T08:00:00.200Z","level":"INFO","component":"byovdskeleton","event":"ioctl.done","session_id":"","task_id":"","rc":0,"msg":"DeviceIoControl ok: ioctl=0x8000E000 hex_prefix=43534b462d50524f42","bytes":16,"duration_ms":2}
{"ts":"2026-12-23T08:00:00.240Z","level":"INFO","component":"byovdskeleton","event":"chain.ok","session_id":"","task_id":"","rc":0,"msg":"device closed, service stopped and deleted"}
```
条件：仅在已授权隔离测试 VM 内运行并主动重定向 `stderr` 时查看；重定向文件仅当前用户可读写，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：以上日志为**程序自产记录**而非系统遥测；系统侧观测应对齐 `Microsoft-Windows-Sysmon/Operational`（事件 1、6、11、12、13）、`System`（Service Control Manager 7045/7036/7000 等）与 `Security`（4697，需启用服务安装审计）。`msg`/`err` 不含驱动私钥、真实签名者信息或探测缓冲完整内容。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过；`run` 完成加载、设备打开、探测 IOCTL 与全部收尾；`unload` 完成停止并标记删除 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数/缺值、数值越界、占位符格式非法、`log_level` 非枚举、显式配置不存在；`CreateServiceW` 命中 `ERROR_SERVICE_EXISTS(1073)`；`CreateFileW` 命中 `ERROR_FILE_NOT_FOUND(2)`（设备符号链接未创建，`E_NOT_FOUND`）；`unload` 时 `OpenServiceW` 命中 `ERROR_SERVICE_DOES_NOT_EXIST(1060)` |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | `QueryServiceStatusEx` 轮询超时（`E_TIMEOUT`）；`ERROR_SERVICE_MARKED_FOR_DELETE(1072)`；`ControlService` 命中 1052/1061（驱动无卸载例程，不删服务键）；其余未单列 Win32 系统错误与 `main` 兜底未知异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象或超 1 MiB（`E_JSON`）；JSON 字段类型不符、`<IOCTL_CODE>` 非 `METHOD_BUFFERED` 或越界；`DeviceIoControl` 命中 `ERROR_INVALID_FUNCTION(1)`、`ERROR_INSUFFICIENT_BUFFER(122)`、`ERROR_BAD_LENGTH(24)`、`ERROR_INVALID_PARAMETER(87)`、`ERROR_NOT_SUPPORTED(50)`；`StartServiceW`/`QueryServiceStatusEx` 命中 577/1275 |
| 4 | `E_PERM` | 非提升管理员令牌或 `SeLoadDriverPrivilege` 不可用；`OpenSCManagerW`、`CreateServiceW`、`StartServiceW`、`CreateFileW`、`DeviceIoControl` 命中 `ERROR_ACCESS_DENIED(5)`；配置文件读取被拒 |

构建：在 VS 2022「x64 Native Tools Command Prompt」中执行 `cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS BYOVD服务加载与IOCTL调用.cpp advapi32.lib kernel32.lib`（MSVC 19.3x 及以上，Windows SDK 10.0.22621；编译产物 `.exe`/`.obj` 不提交；如需覆盖默认宏，可追加 `/DCSKF_SERVICE_NAME_DEFAULT=\"cskf-byovd-svc\"` 等，宏值只允许靶场默认）。

校验：`.\BYOVD服务加载与IOCTL调用.exe --selftest --config .\cskf.json`（只读核对四层配置、占位符格式与 `CTL_CODE` 计算、管理员令牌状态与驱动文件属性，输出 `selftest ok` 并退出 0；不建服务、不加载驱动、不打开设备、不发 IOCTL；另可用 `jq -e . cskf.json` 与 `jq -c . verify.jsonl` 校验配置与日志格式）。

## 代码单元

源码按职责分为 11 段，下方每段依次给出解析、一个代码块与紧邻的 `条件：`、`检测/噪声：` 两行。各段按源码顺序拼合（去掉各块首行 `// BYOVD服务加载与IOCTL调用.cpp 第 n/11 段` 标注）即得完整单文件程序 `BYOVD服务加载与IOCTL调用.cpp`。

### 1. 文件头、编译开关、头文件与常量

本段给出 `_WIN32_WINNT=0x0A00`、头文件集合与 D02 编译期默认宏。`Config` 保存合并后的七类占位符与运行参数，`CardError` 把 D02 退出码 0–4 与 `E_*` 短码带到 `main` 统一记日志；`kDefaultIoctlCode` 用 `static_assert` 固定为 `CTL_CODE(0x8000, 0x0800, METHOD_BUFFERED, FILE_READ_DATA|FILE_WRITE_DATA)` 的教学示例值。

```cpp
// BYOVD服务加载与IOCTL调用.cpp 第 1/11 段：文件头、编译开关、头文件与常量
// BYOVD 服务加载与 IOCTL 调用骨架 —— R-C2X-251（仅隔离测试 VM、仅自备或公开已修复旧版测试驱动）
// 用途：SCM 加载测试驱动 → 打开设备符号链接 → 发送一次有界探测 IOCTL → 关闭句柄、停止并删除自建服务。
// 输入：--config/CSKF_CONFIG（D02 四层配置）与命令行专有选项；默认宏只含隔离靶场值。
// 输出：stderr 上 D02 JSON Lines 日志；--selftest/--help 输出 stdout 摘要；退出码 0–4。
// 边界：不含内核驱动源码或二进制，不传内核地址，不实现内存读写/回调移除/保护字段改写原语。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10/11：GetSystemTimePreciseAsFileTime、QueryServiceStatusEx 均可用
#endif
#include <windows.h>
#include <wincrypt.h>        // CryptAcquireContextW/CryptCreateHash：计算测试驱动文件 SHA-256
#include <algorithm>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <exception>
#include <map>
#include <set>
#include <string>
#include <vector>

namespace {
// D02 第 6.1 节编译期默认宏：命令行 > CSKF_* 环境变量 > JSON 字段 > 此处；均为隔离靶场占位值。
#ifndef CSKF_VULN_DRIVER_SYS_DEFAULT
#define CSKF_VULN_DRIVER_SYS_DEFAULT "C:\\lab\\drivers\\cskf_demo.sys"
#endif
#ifndef CSKF_SERVICE_NAME_DEFAULT
#define CSKF_SERVICE_NAME_DEFAULT "cskf-byovd-svc"
#endif
#ifndef CSKF_DEVICE_NAME_DEFAULT
#define CSKF_DEVICE_NAME_DEFAULT "cskf_lab_dev"
#endif
#ifndef CSKF_IOCTL_CODE_DEFAULT
#define CSKF_IOCTL_CODE_DEFAULT "0x8000E000"  // 卡内教学示例码，不是任何真实第三方驱动 IOCTL
#endif
#ifndef CSKF_SNAPSHOT_NAME_DEFAULT
#define CSKF_SNAPSHOT_NAME_DEFAULT "CSKF-ByoVD-PreLab"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT ".\\cskf.json"
#endif

// 上限常量：配置文件 1 MiB 对齐 D02；探测缓冲 ≤256 B 输入、≤4096 B 输出，避免大块设备 I/O。
constexpr DWORD kMaxConfigBytes = 1048576;
constexpr DWORD kMaxInBytes = 256, kMaxOutBytes = 4096;
constexpr DWORD kMaxNameLen = 64, kMaxPathLen = 260;
// 教学示例 CTL_CODE 的四个分量：厂商自定义 DeviceType 0x8000、功能号 0x0800（vendor 区）、
// METHOD_BUFFERED=0（I/O 管理器复制用户缓冲）、FILE_READ_DATA|FILE_WRITE_DATA=3。
constexpr DWORD kLabDeviceType = 0x8000, kLabFunction = 0x0800;
constexpr DWORD kMethodBuffered = 0, kAccessReadWrite = 3;
constexpr DWORD kDefaultIoctlCode =
    (kLabDeviceType << 16) | (kAccessReadWrite << 14) | (kLabFunction << 2) | kMethodBuffered;
static_assert(kDefaultIoctlCode == 0x8000E000u, "lab CTL_CODE example must equal 0x8000E000");

// Config：四层合并并校验后的最终配置；宽字符串字段直接供 Win32W API 使用。
struct Config {
    std::wstring vulnDriverSys;  // <VULN_DRIVER_SYS>：CreateServiceW 的 lpBinaryPathName
    std::wstring serviceName;    // <SERVICE_NAME>：SCM 服务名（强制 cskf- 前缀）
    std::wstring deviceName;     // <DEVICE_NAME>：设备符号链接名（不含 \\.\ 前缀）
    std::wstring snapshotName;   // <SNAPSHOT_NAME>：仅用于日志证据对齐
    std::string logLevel;        // <LOG_LEVEL>：DEBUG/INFO/WARN/ERROR
    std::string accessMode;      // read|write|both：CreateFileW 的 GENERIC_* 选择
    DWORD ioctlCode = kDefaultIoctlCode;  // <IOCTL_CODE>：CTL_CODE 计算后的 32 位值
    DWORD inSize = 16, outSize = 64;      // 本次探测 IOCTL 的输入/输出缓冲字节数
    DWORD timeoutMs = 15000;              // QueryServiceStatusEx 轮询上限
    bool loadedJson = false;              // 是否实际读取了 JSON 配置文件
};

// CardError：把 D02 退出码（0–4）与短码（E_*）连同单行说明传到 main 统一输出 fatal 日志。
class CardError : public std::exception {
public:
    CardError(int code, const char* shortCode, const std::string& detail)
        : code_(code), shortCode_(shortCode), detail_(detail),
          full_(std::string(shortCode) + ": " + detail) {}
    int code() const { return code_; }
    const char* shortCode() const { return shortCode_.c_str(); }
    const char* what() const noexcept override { return full_.c_str(); }
private:
    int code_;
    const char* shortCode_;
    std::string detail_, full_;
};
```
条件：见卡头前提；x64 构建（`_WIN64` 下 `DWORD` 与 `WCHAR` 宽度满足 Win32 声明），`advapi32.lib` 与 `kernel32.lib` 随 Windows SDK 10.0.22621 提供。
检测/噪声：无独立运行时行为；`0x8000E000` 仅作为教学示例常量，不对应真实在售产品驱动，避免把第三方 IOCTL 数值带入源码。

### 2. 错误类型之外的日志、时间戳与格式化工具

本段实现 D02 第 4 节 JSON Lines 输出、`RFC 3339 UTC` 毫秒时间戳、JSON 字符串转义、十六进制前缀与单行消息净化。`emitLog` 是整卡唯一的 stderr 出口，按 `<LOG_LEVEL>` 过滤，固定输出 8 个必选字段并按需追加 `err`/`bytes`/`duration_ms`；`msg` 与 `err` 均截断到 256 字符且不含换行。

```cpp
// BYOVD服务加载与IOCTL调用.cpp 第 2/11 段：日志、UTC 时间戳与字符串/十六进制格式化
// 用途：输出 D02 第 4 节单条 JSON Lines，并统一处理时间戳、转义、截断与十六进制前缀。
// 输入：level(0=DEBUG..3=ERROR)、event、rc(0–4)、单行 msg，可选 err/bytes/duration_ms。
// 输出：向 stderr 追加一行 UTF-8 无 BOM JSON；过滤低于 g_logLevel 的事件；无返回值。
// 失败分支：格式化只写固定缓冲区，不抛异常，避免日志路径掩盖原始失败原因。
int g_logLevel = 1;  // 默认 INFO；loadConfig 合并 <LOG_LEVEL> 后更新

// jsonEscape：把可能含反斜杠、引号或控制字符的文本转成合法 JSON 字符串内容并限长 256。
std::string jsonEscape(const std::string& in) {
    std::string out;
    out.reserve(std::min<size_t>(in.size(), 256) + 16);
    for (unsigned char c : in) {
        if (out.size() >= 256) break;  // 超长直接截断，保证单条日志 ≤4 KiB 且 msg ≤256
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (c < 0x20) {
                    char buf[8];
                    std::snprintf(buf, sizeof(buf), "\\u%04x", c);
                    out += buf;
                } else {
                    out += static_cast<char>(c);
                }
        }
    }
    return out;
}

// utcTimestampMs：把 FILETIME（1601 起 100 ns）换算为 RFC 3339 UTC 毫秒串，形如 2026-12-23T08:00:00.123Z。
std::string utcTimestampMs() {
    FILETIME ft{};
    GetSystemTimePreciseAsFileTime(&ft);
    uint64_t ticks = (static_cast<uint64_t>(ft.dwHighDateTime) << 32) | ft.dwLowDateTime;
    uint64_t msSinceEpoch = ticks / 10000ULL - 11644473600000ULL;  // 1601→1970 的毫秒差
    uint64_t days = msSinceEpoch / 86400000ULL, rem = msSinceEpoch % 86400000ULL;
    uint64_t sec = rem / 1000ULL, ms = rem % 1000ULL;
    // Howard Hinnant 的 civil_from_days 整数算法，避免本地时区与 mktime 影响
    int64_t z = static_cast<int64_t>(days) + 719468;
    int64_t era = (z >= 0 ? z : z - 146096) / 146097;
    unsigned doe = static_cast<unsigned>(z - era * 146097);
    unsigned yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    int64_t y = static_cast<int64_t>(yoe) + era * 400;
    unsigned doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    unsigned mp = (5 * doy + 2) / 153;
    unsigned d = doy - (153 * mp + 2) / 5 + 1, m = mp + (mp < 10 ? 3 : -9);
    y += (m <= 2);
    char buf[40];
    std::snprintf(buf, sizeof(buf), "%04lld-%02u-%02uT%02llu:%02llu:%02llu.%03lluZ",
                  static_cast<long long>(y), m, d,
                  static_cast<unsigned long long>(sec / 3600),
                  static_cast<unsigned long long>((sec % 3600) / 60),
                  static_cast<unsigned long long>(sec % 60),
                  static_cast<unsigned long long>(ms));
    return buf;
}

// hexPrefix：把缓冲前 limit 字节转成小写十六进制；日志脱敏只取前 16 字节，不打印完整载荷。
std::string hexPrefix(const void* data, size_t size, size_t limit = 16) {
    static const char* kDigits = "0123456789abcdef";
    const auto* p = static_cast<const unsigned char*>(data);
    size_t n = std::min(size, limit);
    std::string out;
    out.reserve(n * 2);
    for (size_t i = 0; i < n; ++i) {
        out += kDigits[p[i] >> 4];
        out += kDigits[p[i] & 0x0f];
    }
    return out;
}

// emitLog：按级别过滤并写一行 D02 JSON Lines；err=nullptr 或 bytes/duration_ms<0 时省略对应可选字段。
void emitLog(int level, const char* event, int rc, const std::string& msg,
             const char* err = nullptr, int bytes = -1, int durationMs = -1) {
    if (level < g_logLevel || rc < 0 || rc > 4) return;
    const char* names[4] = {"DEBUG", "INFO", "WARN", "ERROR"};
    std::fprintf(stderr, "{\"ts\":\"%s\",\"level\":\"%s\",\"component\":\"byovdskeleton\","
                         "\"event\":\"%s\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":%d,\"msg\":\"%s\"",
                 utcTimestampMs().c_str(), names[level], event, rc, jsonEscape(msg).c_str());
    if (err) std::fprintf(stderr, ",\"err\":\"%s\"", jsonEscape(err).c_str());
    if (bytes >= 0) std::fprintf(stderr, ",\"bytes\":%d", bytes);
    if (durationMs >= 0) std::fprintf(stderr, ",\"duration_ms\":%d", durationMs);
    std::fprintf(stderr, "}\n");
    std::fflush(stderr);
}
```
条件：见卡头前提；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，日志不写入正式卡文档。
检测/噪声：本段只产生程序自产日志，无独立系统可观测行为；`hexPrefix` 限制前 16 字节以符合 D02 脱敏规则，不输出探测缓冲全文或驱动路径以外的敏感内容。

### 3. 严格 UTF-8 JSON 语法校验器

本段实现一个仅覆盖配置读取的最小严格 JSON 解析器：`validUtf8` 拒绝 BOM 与非法码点，`JsonParser` 拒绝重复键、尾随内容、非法转义与顶层非对象，保留顶层字符串与数字字段的原始文本供第 5 段合并；未知字段在合并时记 `WARN`。文件读取与大小上限检查放在第 4 段与命令行解析同轴完成。

```cpp
// BYOVD服务加载与IOCTL调用.cpp 第 3/11 段：严格 UTF-8 JSON 语法校验器
// 用途：把 JSON 文本解析成顶层字段表，并完整校验语法、UTF-8 与重复键。
// 输入：UTF-8 无 BOM 文本；输出：out 顶层字段名→(类型,原始文本)。
// 失败分支：语法/编码/重复键错误抛 CardError(3,"E_JSON")；不执行文件 I/O。
struct JsonField {
    enum Kind { Str, Num, Bool, Null, Obj, Arr } kind = Null;
    std::string text;  // Str 为已解码 UTF-8 值；Num/Bool/Null 为原始词素
};

// validUtf8：逐码点检查 UTF-8 合法性，拒绝 BOM、缺续字节、过界码位与代理项编码。
bool validUtf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        size_t n = (c >= 0xC2 && c <= 0xDF) ? 1 : (c >= 0xE0 && c <= 0xEF) ? 2 :
                   (c >= 0xF0 && c <= 0xF4) ? 3 : 0;
        if (n == 0 || i + n >= s.size()) return false;
        for (size_t k = 1; k <= n; ++k) {
            if ((static_cast<unsigned char>(s[i + k]) & 0xC0) != 0x80) return false;
        }
        unsigned char c2 = static_cast<unsigned char>(s[i + 1]);
        if (c == 0xE0 && c2 < 0xA0) return false;
        if (c == 0xED && c2 >= 0xA0) return false;  // 排除 UTF-16 代理项
        if (c == 0xF0 && c2 < 0x90) return false;
        if (c == 0xF4 && c2 > 0x8F) return false;
        i += n + 1;
    }
    return true;
}

// JsonParser：递归下降校验器；只把顶层字段填入 out，嵌套结构仅做语法校验与键去重。
class JsonParser {
public:
    JsonParser(const std::string& s, std::map<std::string, JsonField>& out) : s_(s), out_(out) {}
    void parseRoot() {
        if (s_.size() >= 3 && static_cast<unsigned char>(s_[0]) == 0xEF &&
            static_cast<unsigned char>(s_[1]) == 0xBB && static_cast<unsigned char>(s_[2]) == 0xBF)
            throw CardError(3, "E_JSON", "UTF-8 BOM is not allowed");
        if (!validUtf8(s_)) throw CardError(3, "E_JSON", "invalid UTF-8 in config");
        skipWs();
        if (p_ >= s_.size() || s_[p_] != '{') throw CardError(3, "E_JSON", "top level must be an object");
        ++p_;
        skipWs();
        if (p_ < s_.size() && s_[p_] == '}') { ++p_; finish(); return; }
        std::set<std::string> keys;
        for (;;) {
            skipWs();
            std::string key = parseString();
            if (!keys.insert(key).second) throw CardError(3, "E_JSON", "duplicate key: " + key);
            skipWs();
            expect(':');
            skipWs();
            JsonField f;
            parseValue(f, 0, true, key);
            out_[key] = f;
            skipWs();
            if (p_ < s_.size() && s_[p_] == ',') { ++p_; continue; }
            expect('}');
            break;
        }
        finish();
    }
private:
    void finish() {
        skipWs();
        if (p_ != s_.size()) throw CardError(3, "E_JSON", "trailing content after JSON object");
    }
    void expect(char ch) {
        if (p_ >= s_.size() || s_[p_] != ch) throw CardError(3, "E_JSON", "unexpected token");
        ++p_;
    }
    void skipWs() {
        while (p_ < s_.size() && (s_[p_] == ' ' || s_[p_] == '\t' || s_[p_] == '\r' || s_[p_] == '\n')) ++p_;
    }
    // parseString：处理 \" \\ \/ \b \f \n \r \t 与基本 \uXXXX，拒绝原始控制字符。
    std::string parseString() {
        expect('"');
        std::string v;
        while (p_ < s_.size()) {
            unsigned char c = static_cast<unsigned char>(s_[p_++]);
            if (c == '"') return v;
            if (c < 0x20) throw CardError(3, "E_JSON", "raw control char in string");
            if (c != '\\') { v += static_cast<char>(c); continue; }
            if (p_ >= s_.size()) throw CardError(3, "E_JSON", "unterminated escape");
            char e = s_[p_++];
            switch (e) {
                case '"': v += '"'; break;
                case '\\': v += '\\'; break;
                case '/': v += '/'; break;
                case 'b': v += '\b'; break;
                case 'f': v += '\f'; break;
                case 'n': v += '\n'; break;
                case 'r': v += '\r'; break;
                case 't': v += '\t'; break;
                case 'u': {
                    if (p_ + 4 > s_.size()) throw CardError(3, "E_JSON", "short \\u escape");
                    unsigned cp = 0;
                    for (int k = 0; k < 4; ++k) {
                        char h = s_[p_++];
                        cp <<= 4;
                        if (h >= '0' && h <= '9') cp |= h - '0';
                        else if (h >= 'a' && h <= 'f') cp |= h - 'a' + 10;
                        else if (h >= 'A' && h <= 'F') cp |= h - 'A' + 10;
                        else throw CardError(3, "E_JSON", "bad \\u escape");
                    }
                    if (cp < 0x80) v += static_cast<char>(cp);
                    else if (cp < 0x800) {
                        v += static_cast<char>(0xC0 | (cp >> 6));
                        v += static_cast<char>(0x80 | (cp & 0x3F));
                    } else {
                        v += static_cast<char>(0xE0 | (cp >> 12));
                        v += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
                        v += static_cast<char>(0x80 | (cp & 0x3F));
                    }
                    break;
                }
                default: throw CardError(3, "E_JSON", "unknown escape");
            }
        }
        throw CardError(3, "E_JSON", "unterminated string");
    }
    // parseValue：按首字符分发到对象/数组/字符串/数字/字面量；depth 限制 32 层防栈溢出。
    void parseValue(JsonField& f, int depth, bool isTop, const std::string& key) {
        if (depth > 32) throw CardError(3, "E_JSON", "nesting too deep");
        skipWs();
        if (p_ >= s_.size()) throw CardError(3, "E_JSON", "missing value");
        char c = s_[p_];
        if (c == '{') {
            f.kind = JsonField::Obj; ++p_; skipWs();
            if (p_ < s_.size() && s_[p_] == '}') { ++p_; return; }
            std::set<std::string> keys;
            for (;;) {
                skipWs();
                std::string k = parseString();
                if (!keys.insert(k).second) throw CardError(3, "E_JSON", "duplicate nested key");
                skipWs(); expect(':');
                JsonField dummy; parseValue(dummy, depth + 1, false, k);
                skipWs();
                if (p_ < s_.size() && s_[p_] == ',') { ++p_; continue; }
                expect('}'); break;
            }
        } else if (c == '[') {
            f.kind = JsonField::Arr; ++p_; skipWs();
            if (p_ < s_.size() && s_[p_] == ']') { ++p_; return; }
            for (;;) {
                JsonField dummy; parseValue(dummy, depth + 1, false, key);
                skipWs();
                if (p_ < s_.size() && s_[p_] == ',') { ++p_; continue; }
                expect(']'); break;
            }
        } else if (c == '"') {
            f.kind = JsonField::Str; f.text = parseString();
        } else if (c == 't' || c == 'f' || c == 'n') {
            const char* lit = (c == 't' ? "true" : c == 'f' ? "false" : "null");
            size_t n = std::strlen(lit);
            if (s_.compare(p_, n, lit) != 0) throw CardError(3, "E_JSON", "invalid literal");
            f.kind = (c == 't' || c == 'f') ? JsonField::Bool : JsonField::Null;
            f.text = lit; p_ += n;
        } else if (c == '-' || (c >= '0' && c <= '9')) {
            f.kind = JsonField::Num;
            size_t start = p_;
            if (s_[p_] == '-') ++p_;
            if (p_ >= s_.size()) throw CardError(3, "E_JSON", "invalid number");
            if (s_[p_] == '0') ++p_;
            else if (s_[p_] >= '1' && s_[p_] <= '9') { while (p_ < s_.size() && std::isdigit(static_cast<unsigned char>(s_[p_]))) ++p_; }
            else throw CardError(3, "E_JSON", "invalid number");
            if (p_ < s_.size() && s_[p_] == '.') {
                ++p_;
                if (p_ >= s_.size() || !std::isdigit(static_cast<unsigned char>(s_[p_]))) throw CardError(3, "E_JSON", "invalid fraction");
                while (p_ < s_.size() && std::isdigit(static_cast<unsigned char>(s_[p_]))) ++p_;
            }
            if (p_ < s_.size() && (s_[p_] == 'e' || s_[p_] == 'E')) {
                ++p_;
                if (p_ < s_.size() && (s_[p_] == '+' || s_[p_] == '-')) ++p_;
                if (p_ >= s_.size() || !std::isdigit(static_cast<unsigned char>(s_[p_]))) throw CardError(3, "E_JSON", "invalid exponent");
                while (p_ < s_.size() && std::isdigit(static_cast<unsigned char>(s_[p_]))) ++p_;
            }
            f.text = s_.substr(start, p_ - start);
        } else {
            throw CardError(3, "E_JSON", "unexpected character in value");
        }
        (void)isTop;
    }
    const std::string& s_;
    size_t p_ = 0;
    std::map<std::string, JsonField>& out_;
};
```
条件：仅做内存文本校验；嵌套结构做语法与键去重校验，不执行文件 I/O。
检测/噪声：无独立系统行为；严格拒绝重复键/BOM/尾随内容可减少误把损坏配置当成有效实验输入。

### 4. 配置文件读取、命令行解析与占位符格式校验

本段先用 `parseJsonConfig` 读取 ≤1 MiB 的 UTF-8 无 BOM 配置（显式指定但不存在时由 `exists=false` 交回第 5 段按 `E_ARG` 退出），再把 `argv` 收进键值表并处理 `--help`、`--selftest` 两个无值开关，随后给出七类占位符格式校验与无符号整数、`<IOCTL_CODE>` 解析器。所有校验均为纯字符串运算，拒绝 `..`、控制字符、`\\.\` 前缀与超过 32 位的 IOCTL 值；失败统一抛 `E_ARG`(1) 或 `E_VERIFY`(3) 供 `main` 记录。

```cpp
// BYOVD服务加载与IOCTL调用.cpp 第 4/11 段：配置读取、命令行解析与占位符格式校验
// 用途：读取 ≤1 MiB 配置文本、把 argv 收进 cli 表，并集中校验七类占位符与数值区间。
// 输入：配置文件路径与 main 的 argc/argv；输出：out 字段表、exists、cli 表与两个布尔开关。
// 失败分支：读取被拒 E_PERM(4)；未知参数/缺值/非法字符 E_ARG(1)；JSON 超限 E_JSON(3)。
// parseJsonConfig：读取 ≤1 MiB 配置文件并调用 JsonParser；不存在时由 exists=false 交回上层处理。
void parseJsonConfig(const std::string& path, std::map<std::string, JsonField>& out, bool& exists) {
    exists = true;
    HANDLE h = CreateFileA(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING,
                           FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD err = GetLastError();
        if (err == ERROR_FILE_NOT_FOUND || err == ERROR_PATH_NOT_FOUND) { exists = false; return; }
        if (err == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied");
        throw CardError(1, "E_ARG", "config open failed");
    }
    std::string data;
    char buf[16384];
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
            CloseHandle(h);
            throw CardError(1, "E_ARG", "config read failed");
        }
        if (got == 0) break;
        data.append(buf, got);
        if (data.size() > kMaxConfigBytes) { CloseHandle(h); throw CardError(3, "E_JSON", "config exceeds 1 MiB"); }
    }
    CloseHandle(h);
    JsonParser(data, out).parseRoot();
}

struct Args {
    std::map<std::string, std::string> cli;
    bool help = false, selftest = false;
};

// parseArgs：逐项读取 --name value；--help/--selftest 为无值开关，其余均要求紧随一个值。
Args parseArgs(int argc, char** argv) {
    Args a;
    static const char* kKnown[] = {
        "--config", "--action", "--vuln-driver-sys", "--service-name", "--device-name",
        "--ioctl-code", "--snapshot-name", "--log-level", "--device-access",
        "--in-size", "--out-size", "--timeout-ms"
    };
    for (int i = 1; i < argc; ++i) {
        std::string key = argv[i];
        if (key == "--help" || key == "-h") { a.help = true; continue; }
        if (key == "--selftest") { a.selftest = true; continue; }
        bool known = false;
        for (const char* k : kKnown) if (key == k) { known = true; break; }
        if (!known) throw CardError(1, "E_ARG", "unknown option: " + key);
        if (i + 1 >= argc) throw CardError(1, "E_ARG", "missing value for " + key);
        // 值以 - 开头仍按本选项的值处理（例如十六进制 0x...），避免与选项名混淆时误判。
        a.cli[key] = argv[++i];
    }
    return a;
}

// isSafeAscii：校验仅含 [A-Za-z0-9_-] 且长度在 [lo,hi]；用于服务名与设备名等 SCM/设备标识。
bool isSafeAscii(const std::string& s, size_t lo, size_t hi) {
    if (s.size() < lo || s.size() > hi) return false;
    for (unsigned char c : s) {
        if (!std::isalnum(c) && c != '_' && c != '-') return false;
    }
    return true;
}

// validServiceName：D02 要求 [A-Za-z0-9_-] 1–64；本卡额外强制 cskf- 前缀且长度 ≥6，防误改既有服务。
bool validServiceName(const std::string& s) {
    return isSafeAscii(s, 6, kMaxNameLen) && s.compare(0, 5, "cskf-") == 0;
}

// validDeviceName：设备符号链接名不含 \\.\ 前缀与斜杠，避免把路径注入 CreateFileW 拼接。
bool validDeviceName(const std::string& s) {
    return isSafeAscii(s, 1, kMaxNameLen);
}

// validSnapshotName：快照名允许点号用于常见日期命名，但禁止空格与控制字符。
bool validSnapshotName(const std::string& s) {
    if (s.empty() || s.size() > kMaxNameLen) return false;
    for (unsigned char c : s) {
        if (!std::isalnum(c) && c != '_' && c != '-' && c != '.') return false;
    }
    return true;
}

// validDriverPath：≤260 字符、绝对盘符路径、.sys 结尾、不含引号/控制字符/.. 段。
bool validDriverPath(const std::string& s) {
    if (s.size() < 7 || s.size() > kMaxPathLen) return false;
    if (!std::isalpha(static_cast<unsigned char>(s[0])) || s[1] != ':' || s[2] != '\\') return false;
    if (s.size() < 4 || _stricmp(s.c_str() + s.size() - 4, ".sys") != 0) return false;
    if (s.find("..") != std::string::npos || s.find('"') != std::string::npos) return false;
    for (unsigned char c : s) if (c < 0x20 || c == 0x7f) return false;
    return true;
}

// parseBoundedUint：按十进制解析 [lo,hi] 内的 DWORD；空串、非数字或越界返回 0（由调用方报 E_ARG）。
DWORD parseBoundedUint(const std::string& s, DWORD lo, DWORD hi) {
    if (s.empty() || s.size() > 10) return 0;
    uint64_t v = 0;
    for (unsigned char c : s) {
        if (!std::isdigit(c)) return 0;
        v = v * 10 + (c - '0');
        if (v > hi) return 0;
    }
    return v >= lo ? static_cast<DWORD>(v) : 0;
}

// parseIoctlCode：接收 0x 十六进制或十进制 32 位无符号数；格式非法返回 0（0 不是合法 IOCTL）。
DWORD parseIoctlCode(const std::string& s) {
    if (s.empty()) return 0;
    bool hex = (s.size() > 2 && s[0] == '0' && (s[1] == 'x' || s[1] == 'X'));
    size_t start = hex ? 2 : 0;
    if (start >= s.size()) return 0;
    uint64_t v = 0;
    for (size_t i = start; i < s.size(); ++i) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        unsigned d = 0;
        if (c >= '0' && c <= '9') d = c - '0';
        else if (hex && c >= 'a' && c <= 'f') d = c - 'a' + 10;
        else if (hex && c >= 'A' && c <= 'F') d = c - 'A' + 10;
        else return 0;
        v = v * (hex ? 16 : 10) + d;
        if (v > 0xFFFFFFFFULL) return 0;
    }
    return v ? static_cast<DWORD>(v) : 0;
}

// toWide：把 UTF-8 字符串转成 Win32W API 所需宽字符串；非法 UTF-8 直接拒绝。
std::wstring toWide(const std::string& s) {
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, nullptr, 0);
    if (n <= 0) throw CardError(3, "E_VERIFY", "invalid UTF-8 in wide field");
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, &w[0], n);
    w.resize(static_cast<size_t>(n) - 1);  // 去掉转换带入的结尾 NUL
    return w;
}
```
条件：见卡头前提；所有占位符只接受字符集白名单，命令行值不写入源码常量。
检测/噪声：无独立系统行为；`stdout` 上的 `--help` 只打印用法，不触发服务或设备调用。

### 5. 四层配置合并、校验与宽字符转换

本段按 D02 第 2.1、3.2 节完成「命令行 > `CSKF_*` > JSON > 编译期默认宏」合并，逐项校验后填充 `Config` 与 `action`；未知 JSON 字段只记字段名并记 `WARN`。`<IOCTL_CODE>` 不仅校验 32 位取值，还要求低两位为 0（`METHOD_BUFFERED`），避免把 `METHOD_NEITHER` 码误用于本骨架的复制缓冲语义。

```cpp
// BYOVD服务加载与IOCTL调用.cpp 第 5/11 段：四层配置合并与校验
// 用途：解析配置入口路径，合并 CLI/环境变量/JSON/编译宏，校验占位符与运行参数并填 Config。
// 输入：parseArgs 的 cli 表、parseJsonConfig 的结果与编译期默认宏。
// 输出：cfg（含宽字符串与 IOCTL 数值）、action（run|unload|selftest）；更新全局 g_logLevel。
// 失败分支：显式配置缺失或参数格式错误抛 E_ARG(1)；JSON 字段类型/UTF-8/CTL_METHOD 错抛 E_VERIFY(3)。
const char* envOr(const char* key) {
    const char* v = std::getenv(key);
    return (v && *v) ? v : "";
}

// loadConfig：先定配置入口并读取 JSON，再四层合并七类占位符与命令行专有参数，最后统一校验。
void loadConfig(const Args& a, std::map<std::string, JsonField>& fields,
                bool jsonExists, Config& cfg, std::string& action) {
    auto cli = a.cli;
    bool explicitCfg = cli.count("--config") > 0 || envOr("CSKF_CONFIG")[0] != '\0';
    std::string cfgPath = cli.count("--config") ? cli["--config"] :
                          (envOr("CSKF_CONFIG")[0] ? envOr("CSKF_CONFIG") : CSKF_CONFIG_DEFAULT);
    if (explicitCfg && !jsonExists) throw CardError(1, "E_ARG", "explicit config not found");
    if (!jsonExists) emitLog(2, "WARN", "config.load", 0, "default config absent; macros/env/cli only");
    // 已知 JSON 字段白名单；未知字段忽略并仅记录字段名，不输出字段值。
    static const char* kKnownFields[] = {
        "vuln_driver_sys", "service_name", "device_name", "ioctl_code",
        "snapshot_name", "log_level", "device_access"
    };
    for (const auto& kv : fields) {
        bool known = false;
        for (const char* k : kKnownFields) if (kv.first == k) { known = true; break; }
        if (!known) emitLog(2, "WARN", "config.unknown_field", 0, "ignored JSON field: " + kv.first);
    }
    // pick：四层取值。JSON 字段须为字符串（ioctl_code 另允许 JSON 数字词素）。
    auto pick = [&](const std::string& opt, const char* envKey,
                    const std::string& jsonKey, const std::string& macroVal,
                    bool allowNum = false) -> std::string {
        if (cli.count(opt)) return cli[opt];
        const char* env = envOr(envKey);
        if (env[0]) return std::string(env);
        auto it = fields.find(jsonKey);
        if (it != fields.end()) {
            if (it->second.kind == JsonField::Str || (allowNum && it->second.kind == JsonField::Num))
                return it->second.text;
            throw CardError(3, "E_VERIFY", "JSON field must be string: " + jsonKey);
        }
        return macroVal;
    };
    std::string sDriver = pick("--vuln-driver-sys", "CSKF_VULN_DRIVER_SYS", "vuln_driver_sys",
                               CSKF_VULN_DRIVER_SYS_DEFAULT);
    std::string sService = pick("--service-name", "CSKF_SERVICE_NAME", "service_name",
                                CSKF_SERVICE_NAME_DEFAULT);
    std::string sDevice = pick("--device-name", "CSKF_DEVICE_NAME", "device_name",
                               CSKF_DEVICE_NAME_DEFAULT);
    std::string sIoctl = pick("--ioctl-code", "CSKF_IOCTL_CODE", "ioctl_code",
                              CSKF_IOCTL_CODE_DEFAULT, true);
    std::string sSnap = pick("--snapshot-name", "CSKF_SNAPSHOT_NAME", "snapshot_name",
                             CSKF_SNAPSHOT_NAME_DEFAULT);
    std::string sLevel = pick("--log-level", "CSKF_LOG_LEVEL", "log_level", CSKF_LOG_LEVEL_DEFAULT);
    std::string sAccess = pick("--device-access", "CSKF_DEVICE_ACCESS", "device_access", "both");
    std::string sAction = pick("--action", "CSKF_ACTION", "action", "run");
    // 依次校验字符串占位符；任何一项不合法都按 E_ARG(1) 停机，不进入 SCM 调用。
    if (!validDriverPath(sDriver)) throw CardError(1, "E_ARG", "invalid <VULN_DRIVER_SYS>");
    if (!validServiceName(sService)) throw CardError(1, "E_ARG", "invalid <SERVICE_NAME>: require cskf- prefix");
    if (!validDeviceName(sDevice)) throw CardError(1, "E_ARG", "invalid <DEVICE_NAME>");
    if (!validSnapshotName(sSnap)) throw CardError(1, "E_ARG", "invalid <SNAPSHOT_NAME>");
    if (sLevel != "DEBUG" && sLevel != "INFO" && sLevel != "WARN" && sLevel != "ERROR")
        throw CardError(1, "E_ARG", "invalid <LOG_LEVEL>");
    if (sAccess != "read" && sAccess != "write" && sAccess != "both")
        throw CardError(1, "E_ARG", "invalid --device-access");
    if (sAction != "run" && sAction != "unload" && sAction != "selftest")
        throw CardError(1, "E_ARG", "invalid --action");
    // 数值与 CTL_CODE 校验：IOCTL 低两位为 Method，必须为 0（METHOD_BUFFERED）。
    DWORD code = parseIoctlCode(sIoctl);
    if (code == 0 || (code & 3u) != 0)
        throw CardError(3, "E_VERIFY", "<IOCTL_CODE> invalid or not METHOD_BUFFERED");
    auto uintOpt = [&](const std::string& opt, DWORD lo, DWORD hi, DWORD def) -> DWORD {
        if (!cli.count(opt)) return def;
        DWORD v = parseBoundedUint(cli[opt], lo, hi);
        if (v == 0) throw CardError(1, "E_ARG", "out of range: " + opt);
        return v;
    };
    cfg.inSize = uintOpt("--in-size", 1, kMaxInBytes, 16);
    cfg.outSize = uintOpt("--out-size", 1, kMaxOutBytes, 64);
    cfg.timeoutMs = uintOpt("--timeout-ms", 1000, 120000, 15000);
    cfg.vulnDriverSys = toWide(sDriver);
    cfg.serviceName = toWide(sService);
    cfg.deviceName = toWide(sDevice);
    cfg.snapshotName = toWide(sSnap);
    cfg.logLevel = sLevel; cfg.accessMode = sAccess; cfg.ioctlCode = code;
    cfg.loadedJson = jsonExists;
    g_logLevel = (sLevel == "DEBUG") ? 0 : (sLevel == "INFO") ? 1 : (sLevel == "WARN") ? 2 : 3;
    action = a.selftest ? "selftest" : sAction;
    char msg[300];
    std::snprintf(msg, sizeof(msg),
                  "config loaded: service=%s device=%s ioctl=0x%08X access=%s log_level=%s snapshot=%s",
                  sService.c_str(), sDevice.c_str(), code, sAccess.c_str(), sLevel.c_str(), sSnap.c_str());
    emitLog(1, "config.loaded", 0, msg);
}
```
条件：见卡头前提；`--ioctl-code` 必须由自备教学驱动文档的 `CTL_CODE` 四分量算出并满足 `METHOD_BUFFERED`，不接受真实在售产品驱动的数值。
检测/噪声：合并结果通过 `config.loaded` 记入 stderr，含服务名、设备名、IOCTL 十六进制值与快照名；该行是本程序自产记录，可作为与 Sysmon 6/7045 事件对齐的时间锚点，不含驱动内容或探测缓冲。

### 6. 只读自检、管理员令牌判定与驱动文件 SHA-256

本段提供三项前置能力：`isElevatedAdmin` 与 `hasLoadDriverPrivilege` 只读检查当前令牌，缺任一项即 `E_PERM`(4)；`runSelftest` 只做配置与文件属性核对，不读取驱动内容、不调用 SCM 与设备 API；`sha256File` 用 `CryptAcquireContextW(CRYPT_VERIFYCONTEXT)` 以 64 KiB 分块计算 `<VULN_DRIVER_SYS>` 原始文件 SHA-256，供实验者把程序自产哈希与 Sysmon 6 的 `Hashes` 字段、签名者信息交叉核对。

```cpp
// BYOVD服务加载与IOCTL调用.cpp 第 6/11 段：只读自检、管理员/特权判定与驱动文件 SHA-256
// 用途：在触碰 SCM 之前核对权限与文件存在性，并为检测观测计算测试驱动的原始文件 SHA-256。
// 输入：合并后的 Config；输出：自检 stdout 摘要或 64 位小写十六进制 SHA-256 字符串。
// 失败分支：权限不足抛 E_PERM(4)；文件属性/加密 API 失败抛 E_INTERNAL(2) 或 E_ARG(1)。
bool isElevatedAdmin() {
    TOKEN_ELEVATION elev{};
    DWORD ret = 0;
    if (!GetTokenInformation(GetCurrentProcessToken, TokenElevation, &elev, sizeof(elev), &ret))
        return false;
    return elev.TokenIsElevated != 0;
}

// hasLoadDriverPrivilege：遍历当前令牌特权 LUID，确认 SeLoadDriverPrivilege 存在（不尝试提权）。
bool hasLoadDriverPrivilege() {
    DWORD size = 0;
    GetTokenInformation(GetCurrentProcessToken, TokenPrivileges, nullptr, 0, &size);
    if (size == 0) return false;
    std::vector<unsigned char> buf(size);
    if (!GetTokenInformation(GetCurrentProcessToken, TokenPrivileges, buf.data(), size, &size))
        return false;
    auto* tp = reinterpret_cast<TOKEN_PRIVILEGES*>(buf.data());
    LUID needed{};
    if (!LookupPrivilegeValueW(nullptr, SE_LOAD_DRIVER_NAME, &needed)) return false;
    for (DWORD i = 0; i < tp->PrivilegeCount; ++i) {
        if (tp->Privileges[i].Luid.HighPart == needed.HighPart &&
            tp->Privileges[i].Luid.LowPart == needed.LowPart) return true;
    }
    return false;
}

// checkPreflight：要求提升的管理员令牌与 SeLoadDriverPrivilege，并核对驱动文件为普通已存在文件。
void checkPreflight(const Config& cfg) {
    if (!isElevatedAdmin() || !hasLoadDriverPrivilege())
        throw CardError(4, "E_PERM", "elevated admin and SeLoadDriverPrivilege required");
    DWORD attr = GetFileAttributesW(cfg.vulnDriverSys.c_str());
    if (attr == INVALID_FILE_ATTRIBUTES || (attr & FILE_ATTRIBUTE_DIRECTORY))
        throw CardError(1, "E_NOT_FOUND", "driver file missing or not a regular file");
    emitLog(1, "preflight.ok", 0, "preflight ok: elevated admin, SeLoadDriverPrivilege, driver file present");
}

// runSelftest：只读合并结果与属性核对；不读驱动内容、不建服务、不加载驱动、不打开设备。
void runSelftest(const Config& cfg, const std::string& action) {
    if (!isElevatedAdmin()) emitLog(2, "WARN", "selftest", 0, "token not elevated; selftest stays read-only");
    DWORD attr = GetFileAttributesW(cfg.vulnDriverSys.c_str());
    if (attr == INVALID_FILE_ATTRIBUTES || (attr & FILE_ATTRIBUTE_DIRECTORY))
        throw CardError(1, "E_NOT_FOUND", "driver file missing or not a regular file");
    char line[320];
    std::snprintf(line, sizeof(line),
                  "selftest ok: action=%s service=%ls device=\\\\.\\%ls ioctl=0x%08X "
                  "access=%s in=%u out=%u snapshot=%ls json=%d no_driver_load=1",
                  action.c_str(), cfg.serviceName.c_str(), cfg.deviceName.c_str(),
                  cfg.ioctlCode, cfg.accessMode.c_str(), cfg.inSize, cfg.outSize,
                  cfg.snapshotName.c_str(), cfg.loadedJson ? 1 : 0);
    std::printf("%s\n", line);
    emitLog(1, "selftest.ok", 0, "read-only selftest passed");
}

// sha256File：分块读取自备/测试驱动文件并计算 raw SHA-256；失败抛 E_INTERNAL(2)。
std::string sha256File(const std::wstring& path) {
    HCRYPTPROV prov = 0;
    HCRYPTHASH hash = 0;
    if (!CryptAcquireContextW(&prov, nullptr, nullptr, PROV_RSA_AES, CRYPT_VERIFYCONTEXT))
        throw CardError(2, "E_INTERNAL", "CryptAcquireContextW failed");
    if (!CryptCreateHash(prov, CALG_SHA_256, 0, 0, &hash)) {
        CryptReleaseContext(prov, 0);
        throw CardError(2, "E_INTERNAL", "CryptCreateHash failed");
    }
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING,
                           FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        CryptDestroyHash(hash); CryptReleaseContext(prov, 0);
        throw CardError(1, "E_NOT_FOUND", "driver file cannot be opened");
    }
    unsigned char buf[65536];
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
            CloseHandle(h); CryptDestroyHash(hash); CryptReleaseContext(prov, 0);
            throw CardError(2, "E_INTERNAL", "driver file read failed");
        }
        if (got == 0) break;
        if (!CryptHashData(hash, buf, got, 0)) {
            CloseHandle(h); CryptDestroyHash(hash); CryptReleaseContext(prov, 0);
            throw CardError(2, "E_INTERNAL", "CryptHashData failed");
        }
    }
    CloseHandle(h);
    BYTE digest[32]{};
    DWORD dlen = sizeof(digest);
    if (!CryptGetHashParam(hash, HP_HASHVAL, digest, &dlen, 0) || dlen != 32) {
        CryptDestroyHash(hash); CryptReleaseContext(prov, 0);
        throw CardError(2, "E_INTERNAL", "CryptGetHashParam failed");
    }
    CryptDestroyHash(hash);
    CryptReleaseContext(prov, 0);
    return hexPrefix(digest, 32, 32);  // 64 位小写十六进制 raw-file SHA-256
}
```
条件：`checkPreflight` 与 `sha256File` 仅用于隔离 VM 中已授权的自备/旧版测试驱动；`runSelftest` 即使未提升管理员也可执行。
检测/噪声：`sha256File` 读取测试驱动文件，若启用文件访问审计或 EDR 文件监控可留下读事件；`driver.hash` 日志输出 raw SHA-256，用于和 Sysmon 6 `Hashes` 与 `Get-AuthenticodeSignature` 的签名者结果对照，不写签名私钥或真实第三方样本哈希。

### 7. CTL_CODE 分解、探测缓冲构造与共享状态

本段把 `<IOCTL_CODE>` 按 `CTL_CODE` 位布局分解回 `DeviceType`/`Function`/`Method`/`Access` 便于日志核对，构造只含 ASCII 探测标记与零填充的有界输入缓冲（不含任何内核地址、PID 或指针），并声明贯穿加载、设备打开与收尾的 `ChainState` 与 `abortWith` 停机辅助函数。

```cpp
// BYOVD服务加载与IOCTL调用.cpp 第 7/11 段：CTL_CODE 分解、探测缓冲与共享状态
// 用途：记录 IOCTL 四分量、构造有界探测请求，并持有 SCM/设备句柄供 RAII 收尾统一释放。
// 输入：Config 中的 ioctlCode、inSize 与 outSize；输出：ChainState 与探测缓冲。
// 失败分支：abortWith 写 chain.aborted 日志后抛 CardError，由 ChainGuard 执行清理。
struct ChainState {
    SC_HANDLE hScm = nullptr;        // OpenSCManagerW 返回句柄
    SC_HANDLE hSvc = nullptr;        // OpenServiceW 返回句柄
    HANDLE hDevice = nullptr;        // CreateFileW 返回设备句柄
    bool ownsService = false;        // 仅本程序创建或显式 unload 的自建服务才允许停止/删除
    bool forceStop = false;          // unload 动作下即使未轮询状态也尝试 ControlService
    bool dismissed = false;          // 正常收尾后置 true，抑制守卫重复清理
};

// abortWith：统一记录停机原因并按 D02 分类抛出；不直接关闭句柄，由 ChainGuard 收尾。
void abortWith(int code, const char* shortCode, const std::string& detail, const std::string& err) {
    emitLog(3, "ERROR", "chain.aborted", code, detail, err.c_str());
    throw CardError(code, shortCode, detail);
}

// ctlDescription：按 (DeviceType<<16)|(Access<<14)|(Function<<2)|Method 反解四分量供日志核对。
std::string ctlDescription(DWORD code) {
    char buf[128];
    std::snprintf(buf, sizeof(buf), "ctl=0x%08X device_type=0x%04X function=0x%03X method=%u access=%u",
                  code, (code >> 16) & 0xFFFFu, (code >> 2) & 0x0FFFu,
                  code & 3u, (code >> 14) & 3u);
    return buf;
}

// buildProbeInput：生成 size 字节固定探测标记 + 零填充；绝不包含内核地址或长度字段。
std::vector<unsigned char> buildProbeInput(DWORD size) {
    static const char kProbe[] = "CSKF-PROBE";
    std::vector<unsigned char> buf(size, 0);
    size_t n = std::min<size_t>(sizeof(kProbe) - 1, buf.size());
    std::memcpy(buf.data(), kProbe, n);
    return buf;
}

// describeWin32：把 Win32 错误码与 API 名拼成 D02 err 短句，便于和失败分支表一一对应。
std::string describeWin32(const char* api, DWORD err, const char* hint) {
    char buf[180];
    std::snprintf(buf, sizeof(buf), "%s Win32 %lu %s", api, static_cast<unsigned long>(err), hint);
    return buf;
}
```
条件：见卡头前提；`abortWith` 的 `code` 只取 D02 的 1–4，`ChainState` 位于当前进程内存且句柄只由本程序关闭。
检测/噪声：无独立系统行为；探测标记 `CSKF-PROBE` 是固定 ASCII 串，日志只记 IOCTL 四分量与输出前 16 字节，不记输入全文或任何内核地址。

### 8. SCM 服务安装与启动链

本段实现 `OpenSCManagerW → CreateServiceW(SERVICE_KERNEL_DRIVER) → OpenServiceW → StartServiceW → QueryServiceStatusEx` 的完整顺序。建服务成功后先关闭 `CreateServiceW` 句柄再显式 `OpenServiceW`；`StartServiceW` 受理后轮询到 `SERVICE_RUNNING` 才返回，回到 `SERVICE_STOPPED` 时读取 `dwWin32ExitCode` 区分 577/1275 等 CI 拒绝与权限拒绝（5）。

```cpp
// BYOVD服务加载与IOCTL调用.cpp 第 8/11 段：SCM 服务安装与启动链
// 用途：以 SERVICE_KERNEL_DRIVER/SERVICE_DEMAND_START 登记测试驱动并轮询确认进入运行态。
// 输入：Config 的 vulnDriverSys、serviceName 与 timeoutMs；输出：填好句柄的 ChainState。
// 失败分支：5→E_PERM(4)、1073→E_ARG(1)、577/1275→E_VERIFY(3)、超时或 1072→E_TIMEOUT/E_INTERNAL(2)。
void installAndStartDriver(const Config& cfg, ChainState& st) {
    // 只申请连接与建服务权限，不用 SC_MANAGER_ALL_ACCESS，缩小被拒与审计噪声面。
    st.hScm = OpenSCManagerW(nullptr, nullptr, SC_MANAGER_CONNECT | SC_MANAGER_CREATE_SERVICE);
    if (!st.hScm) {
        DWORD err = GetLastError();
        abortWith(err == ERROR_ACCESS_DENIED ? 4 : 2,
                  err == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                  "OpenSCManagerW failed", describeWin32("OpenSCManagerW", err, "SCM access"));
    }
    emitLog(1, "scm.opened", 0, "SCM handle opened with CONNECT|CREATE_SERVICE");

    DWORD wanted = SERVICE_START | SERVICE_STOP | DELETE | SERVICE_QUERY_STATUS;
    SC_HANDLE hCreated = CreateServiceW(
        st.hScm, cfg.serviceName.c_str(), cfg.serviceName.c_str(), wanted,
        SERVICE_KERNEL_DRIVER, SERVICE_DEMAND_START, SERVICE_ERROR_NORMAL,
        cfg.vulnDriverSys.c_str(), nullptr, nullptr, nullptr, nullptr, nullptr);
    if (!hCreated) {
        DWORD err = GetLastError();
        if (err == ERROR_SERVICE_EXISTS)
            abortWith(1, "E_ARG", "service already exists; will not overwrite",
                      describeWin32("CreateServiceW", err, "existing service"));
        abortWith(err == ERROR_ACCESS_DENIED ? 4 : 2,
                  err == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                  "CreateServiceW failed", describeWin32("CreateServiceW", err, "driver service create"));
    }
    st.ownsService = true;  // 登记成功：只有本程序创建的这个服务允许在收尾停止并删除
    emitLog(1, "service.created", 0,
            "driver service created: type=1(SERVICE_KERNEL_DRIVER) start=3(SERVICE_DEMAND_START)");
    CloseServiceHandle(hCreated);  // 早关建服务句柄，避免 1072 挂起删除并严格对齐清单链

    st.hSvc = OpenServiceW(st.hScm, cfg.serviceName.c_str(), wanted);
    if (!st.hSvc) {
        DWORD err = GetLastError();
        abortWith(err == ERROR_ACCESS_DENIED ? 4 : 2,
                  err == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                  "OpenServiceW failed", describeWin32("OpenServiceW", err, "reopen created service"));
    }
    emitLog(1, "service.opened", 0, "created service reopened for START|STOP|DELETE|QUERY_STATUS");

    // StartServiceW 返回非零只代表受理；签名、CI 或驱动入口失败会在轮询中体现。
    if (!StartServiceW(st.hSvc, 0, nullptr)) {
        DWORD err = GetLastError();
        if (err == ERROR_INVALID_IMAGE_HASH || err == ERROR_DRIVER_BLOCKED)
            abortWith(3, "E_VERIFY", "driver blocked by code integrity or blocklist",
                      describeWin32("StartServiceW", err, "image rejected"));
        abortWith(err == ERROR_ACCESS_DENIED ? 4 : 2,
                  err == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                  "StartServiceW failed", describeWin32("StartServiceW", err, "service start"));
    }
    ULONGLONG started = GetTickCount64();
    bool pendingLogged = false;
    for (;;) {
        SERVICE_STATUS_PROCESS sp{};
        DWORD needed = 0;
        if (!QueryServiceStatusEx(st.hSvc, SC_STATUS_PROCESS_INFO,
                                  reinterpret_cast<LPBYTE>(&sp), sizeof(sp), &needed)) {
            DWORD err = GetLastError();
            abortWith(err == ERROR_ACCESS_DENIED ? 4 : 2,
                      err == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                      "QueryServiceStatusEx failed",
                      describeWin32("QueryServiceStatusEx", err, "status query"));
        }
        if (sp.dwCurrentState == SERVICE_RUNNING) {
            emitLog(1, "service.running", 0,
                    "SCM reported SERVICE_RUNNING: service=" + std::string(cfg.serviceName.begin(), cfg.serviceName.end()),
                    nullptr, -1, static_cast<int>(GetTickCount64() - started));
            return;
        }
        if (sp.dwCurrentState == SERVICE_STOPPED) {
            DWORD exitCode = sp.dwWin32ExitCode;
            bool verify = (exitCode == ERROR_INVALID_IMAGE_HASH || exitCode == ERROR_DRIVER_BLOCKED);
            abortWith(verify ? 3 : (exitCode == ERROR_ACCESS_DENIED ? 4 : 2),
                      verify ? "E_VERIFY" : (exitCode == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL"),
                      "driver service returned to STOPPED before RUNNING",
                      describeWin32("QueryServiceStatusEx", exitCode, "service exit code"));
        }
        if (!pendingLogged) {
            emitLog(1, "service.start_pending", 0, "service start pending; polling status");
            pendingLogged = true;
        }
        if (GetTickCount64() - started > cfg.timeoutMs)
            abortWith(2, "E_TIMEOUT", "service start polling timed out", nullptr);
        Sleep(100);  // 固定 100 ms 轮询，避免高频 SCM 查询放大观测噪声
    }
}
```
条件：见卡头前提；`<VULN_DRIVER_SYS>` 已存在且 `<SERVICE_NAME>` 不与既有服务重名（命中 1073 立即停机，不覆盖他人服务项）。
检测/噪声：产生 System 7045（服务安装）、Sysmon 13（写入 `Services\<SERVICE_NAME>` 下 `ImagePath`/`Type`/`Start`）、Sysmon 6（驱动加载 `ImageLoaded`/`Hashes`/`Signed`）、System 7036 与可能的 Security 4697；若 CI 拒绝则另见 577/1275 与 System 7000/7026。探测阶段不修改服务 DACL 或保护标志。

### 9. 设备符号链接打开与 DeviceIoControl 调用

本段构造 `\\.\<DEVICE_NAME>` 并按 `--device-access` 选取 `GENERIC_READ`、`GENERIC_WRITE` 或二者，调用 `CreateFileW(..., OPEN_EXISTING, ...)` 取得设备句柄，随后发送一次 `DeviceIoControl` 有界探测。四类清单失败码分别对应：`ERROR_FILE_NOT_FOUND(2)`→`E_NOT_FOUND`(1)、`ERROR_ACCESS_DENIED(5)`→`E_PERM`(4)、`ERROR_INVALID_FUNCTION(1)` 与 `ERROR_INSUFFICIENT_BUFFER(122)`→`E_VERIFY`(3)；未预期错误归 `E_INTERNAL`(2)。

```cpp
// BYOVD服务加载与IOCTL调用.cpp 第 9/11 段：设备打开与有界 IOCTL 调用
// 用途：打开 \\.\<DEVICE_NAME> 并发送一次 METHOD_BUFFERED 探测请求，显式映射四类 Win32 失败码。
// 输入：Config 的 deviceName、accessMode、ioctlCode、inSize/outSize 与 ChainState.hSvc。
// 输出：填充 ChainState.hDevice，记录 ioctl.sent/ioctl.done 及 bytesReturned 前缀。
// 失败分支：2→E_NOT_FOUND(1)、5→E_PERM(4)、1/122/24/50/87→E_VERIFY(3)、其他→E_INTERNAL(2)。
void openDeviceAndIoctl(const Config& cfg, ChainState& st) {
    std::wstring devPath = L"\\\\.\\" + cfg.deviceName;  // Win32 设备命名空间：\\.\<DEVICE_NAME>
    DWORD desired = (cfg.accessMode == "read") ? GENERIC_READ :
                    (cfg.accessMode == "write") ? GENERIC_WRITE :
                    (GENERIC_READ | GENERIC_WRITE);
    st.hDevice = CreateFileW(devPath.c_str(), desired, 0, nullptr, OPEN_EXISTING,
                             FILE_ATTRIBUTE_NORMAL, nullptr);
    if (st.hDevice == INVALID_HANDLE_VALUE) {
        st.hDevice = nullptr;
        DWORD err = GetLastError();
        if (err == ERROR_FILE_NOT_FOUND || err == ERROR_PATH_NOT_FOUND)
            abortWith(1, "E_NOT_FOUND", "device symlink missing or wrong <DEVICE_NAME>",
                      describeWin32("CreateFileW", err, "device symlink missing"));
        if (err == ERROR_ACCESS_DENIED)
            abortWith(4, "E_PERM", "device DACL denied access",
                      describeWin32("CreateFileW", err, "access denied"));
        abortWith(2, "E_INTERNAL", "CreateFileW failed",
                  describeWin32("CreateFileW", err, "device open"));
    }
    std::string asciiPath(devPath.begin(), devPath.end());
    emitLog(1, "device.opened", 0, "device handle opened: path=" + asciiPath);

    std::vector<unsigned char> inBuf = buildProbeInput(cfg.inSize);
    std::vector<unsigned char> outBuf(cfg.outSize, 0);
    DWORD bytesReturned = 0;
    ULONGLONG t0 = GetTickCount64();
    emitLog(1, "ioctl.sent", 0,
            "DeviceIoControl sending bounded probe: " + ctlDescription(cfg.ioctlCode),
            nullptr, static_cast<int>(cfg.inSize));
    // lpOverlapped=nullptr：同步 IOCTL；inBuf/outBuf 均为本进程分配的固定大小缓冲，无内核地址字段。
    BOOL ok = DeviceIoControl(st.hDevice, cfg.ioctlCode, inBuf.data(), cfg.inSize,
                              outBuf.data(), cfg.outSize, &bytesReturned, nullptr);
    if (!ok) {
        DWORD err = GetLastError();
        if (err == ERROR_ACCESS_DENIED)
            abortWith(4, "E_PERM", "DeviceIoControl access denied",
                      describeWin32("DeviceIoControl", err, "access denied"));
        if (err == ERROR_INVALID_FUNCTION || err == ERROR_INSUFFICIENT_BUFFER ||
            err == ERROR_BAD_LENGTH || err == ERROR_INVALID_PARAMETER || err == ERROR_NOT_SUPPORTED) {
            const char* hint = (err == ERROR_INVALID_FUNCTION) ? "IOCTL mismatch" :
                               (err == ERROR_INSUFFICIENT_BUFFER) ? "output buffer too small" :
                               "request layout rejected";
            abortWith(3, "E_VERIFY", "DeviceIoControl rejected probe request",
                      describeWin32("DeviceIoControl", err, hint));
        }
        abortWith(2, "E_INTERNAL", "DeviceIoControl failed",
                  describeWin32("DeviceIoControl", err, "device I/O"));
    }
    // 防御性核对：METHOD_BUFFERED 下驱动回写不得超过 outBuf 容量，防止越界。
    if (bytesReturned > outBuf.size())
        abortWith(3, "E_VERIFY", "bytesReturned exceeds output buffer", nullptr);
    int elapsed = static_cast<int>(GetTickCount64() - t0);
    char msg[220];
    std::snprintf(msg, sizeof(msg),
                  "DeviceIoControl ok: ioctl=0x%08X hex_prefix=%s",
                  cfg.ioctlCode, hexPrefix(outBuf.data(), bytesReturned, 16).c_str());
    emitLog(1, "ioctl.done", 0, msg, nullptr, static_cast<int>(bytesReturned), elapsed);
}
```
条件：仅对自备教学驱动有界探测命令发送本请求；`<DEVICE_NAME>` 必须与驱动实际创建的符号链接名一致，`--device-access` 须匹配设备 DACL 与 IOCTL 的 `Access` 位。
检测/噪声：默认 Windows 日志无逐 IOCTL 事件；可观测点为 EDR/ETW-TI 对设备句柄创建与 `DeviceIoControl`/`NtDeviceIoControlFile` 的遥测（含调用进程、设备及控制码注解），Sysmon 本身不记录 IOCTL 参数；本骨架仅发一次探测，不产生高频设备 I/O 噪声。

### 10. RAII 收尾守卫与 CloseHandle → ControlService → DeleteService

本段给出 `ChainGuard`（异常路径自动调用清理，析构不抛异常）与 `cleanupChain`：先 `CloseHandle` 设备句柄，再 `ControlService(SERVICE_CONTROL_STOP)` 并轮询至 `SERVICE_STOPPED`，最后仅对本程序创建的服务调用 `DeleteService` 并关闭全部 `SC_HANDLE`。停止失败（1052/1061 等）时**跳过删键**保留卸载入口，把 `<SNAPSHOT_NAME>` 快照恢复作为最终回滚；`openExistingServiceForUnload` 支持 `--action unload` 只做卸载。

```cpp
// BYOVD服务加载与IOCTL调用.cpp 第 10/11 段：RAII 收尾守卫与卸载链
// 用途：保证任何异常路径都按 CloseHandle → ControlService → DeleteService 顺序释放资源。
// 输入：ChainState 中的句柄与 ownsService/forceStop 标志、Config.timeoutMs。
// 输出：device.closed、service.stop_sent、service.stopped、service.deleted 或 unload.failed 日志。
// 失败分支：停止或删除失败记 unload.failed；显式 throwOnFailure=true 时按 E_PERM(4)/E_INTERNAL(2) 抛出。
void cleanupChain(ChainState& st, const Config& cfg, bool throwOnFailure) {
    // 设备句柄必须先关：驱动仍持有设备对象时关闭句柄，才能正常响应停止控制
    if (st.hDevice) {
        CloseHandle(st.hDevice);
        st.hDevice = nullptr;
        emitLog(1, "device.closed", 0, "device handle closed before service stop");
    }
    if (!st.hSvc) {
        if (st.hScm) { CloseServiceHandle(st.hScm); st.hScm = nullptr; }
        return;
    }
    if (st.ownsService || st.forceStop) {
        SERVICE_STATUS status{};
        if (!ControlService(st.hSvc, SERVICE_CONTROL_STOP, &status)) {
            DWORD err = GetLastError();
            if (err != ERROR_SERVICE_NOT_ACTIVE) {
                // 1062 视作已停止；其余失败（如 1052/1061 无卸载例程）不删服务键，避免驱动残留无卸载入口
                std::string errText = describeWin32("ControlService", err, "stop rejected; service key kept");
                emitLog(3, "ERROR", "unload.failed", err == ERROR_ACCESS_DENIED ? 4 : 2,
                        "service stop failed; delete skipped", errText.c_str());
                if (throwOnFailure)
                    abortWith(err == ERROR_ACCESS_DENIED ? 4 : 2,
                              err == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                              "service stop failed; delete skipped", errText);
                return;  // 守卫路径仅记日志，不抛异常，句柄随进程退出由系统回收
            }
        } else {
            emitLog(1, "service.stop_sent", 0, "ControlService(SERVICE_CONTROL_STOP) accepted");
        }
        ULONGLONG t0 = GetTickCount64();
        for (;;) {
            SERVICE_STATUS_PROCESS sp{};
            DWORD needed = 0;
            if (!QueryServiceStatusEx(st.hSvc, SC_STATUS_PROCESS_INFO,
                                      reinterpret_cast<LPBYTE>(&sp), sizeof(sp), &needed)) {
                DWORD err = GetLastError();
                std::string errText = describeWin32("QueryServiceStatusEx", err, "stop status query");
                emitLog(3, "ERROR", "unload.failed", err == ERROR_ACCESS_DENIED ? 4 : 2,
                        "stop status query failed; delete skipped", errText.c_str());
                if (throwOnFailure)
                    abortWith(err == ERROR_ACCESS_DENIED ? 4 : 2,
                              err == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                              "stop status query failed; delete skipped", errText);
                return;
            }
            if (sp.dwCurrentState == SERVICE_STOPPED) break;
            if (GetTickCount64() - t0 > cfg.timeoutMs) {
                emitLog(3, "ERROR", "unload.failed", 2, "service stop polling timed out; delete skipped",
                        "E_TIMEOUT: SERVICE_STOPPED not reached");
                if (throwOnFailure)
                    abortWith(2, "E_TIMEOUT", "service stop polling timed out; delete skipped", nullptr);
                return;
            }
            Sleep(100);
        }
        emitLog(1, "service.stopped", 0, "SCM reported SERVICE_STOPPED");
        // 只删除本程序创建（或显式 unload 指定）的自建服务，绝不触碰既有服务
        if (st.ownsService) {
            if (!DeleteService(st.hSvc)) {
                DWORD err = GetLastError();
                std::string errText = describeWin32("DeleteService", err, "service delete");
                emitLog(3, "ERROR", "unload.failed", err == ERROR_ACCESS_DENIED ? 4 : 2,
                        "DeleteService failed", errText.c_str());
                if (throwOnFailure)
                    abortWith(err == ERROR_ACCESS_DENIED ? 4 : 2,
                              err == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                              "DeleteService failed", errText);
                return;
            }
            emitLog(1, "service.deleted", 0, "自建服务已标记删除（关闭全部句柄后生效）");
        }
    }
    CloseServiceHandle(st.hSvc);   // 先关服务句柄，满足 DeleteService 的挂起删除条件
    st.hSvc = nullptr;
    CloseServiceHandle(st.hScm);
    st.hScm = nullptr;
}

// ChainGuard：析构时若 dismissed 仍为 false，则静默执行一次 cleanupChain，保证异常路径不泄漏句柄。
struct ChainGuard {
    ChainState& st;
    const Config& cfg;
    ChainGuard(ChainState& s, const Config& c) : st(s), cfg(c) {}
    ~ChainGuard() {
        if (st.dismissed) return;
        try { cleanupChain(st, cfg, false); } catch (...) {}
    }
};

// openExistingServiceForUnload：--action unload 时只打开自建服务准备停止/删除，不加载新驱动。
void openExistingServiceForUnload(const Config& cfg, ChainState& st) {
    st.hScm = OpenSCManagerW(nullptr, nullptr, SC_MANAGER_CONNECT);
    if (!st.hScm) {
        DWORD err = GetLastError();
        abortWith(err == ERROR_ACCESS_DENIED ? 4 : 2,
                  err == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                  "OpenSCManagerW failed", describeWin32("OpenSCManagerW", err, "SCM connect"));
    }
    st.hSvc = OpenServiceW(st.hScm, cfg.serviceName.c_str(), SERVICE_STOP | DELETE | SERVICE_QUERY_STATUS);
    if (!st.hSvc) {
        DWORD err = GetLastError();
        if (err == ERROR_SERVICE_DOES_NOT_EXIST)
            abortWith(1, "E_ARG", "target service does not exist",
                      describeWin32("OpenServiceW", err, "service missing"));
        abortWith(err == ERROR_ACCESS_DENIED ? 4 : 2,
                  err == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                  "OpenServiceW failed", describeWin32("OpenServiceW", err, "open for unload"));
    }
    st.ownsService = true;  // <SERVICE_NAME> 已强制 cskf- 前缀，仅允许操作自建服务
    st.forceStop = true;
    emitLog(1, "service.opened", 0, "existing lab service opened for unload");
}
```
条件：`ownsService` 仅由本程序创建服务（`installAndStartDriver`）或 `--action unload` 显式指定 `cskf-` 服务时置位；`ChainGuard` 析构不得抛异常。
检测/噪声：`ControlService(SERVICE_CONTROL_STOP)` 与 `DeleteService` 可被 System 7036、7040/服务删除相关事件与 EDR 的 SCM API 遥测捕获；停止失败时 `unload.failed` 是程序自产记录，系统侧常见 1052/1061 或 7000 系列失败事件，具体字段依 Windows 版本核对。

### 11. 主流程编排与 main 异常兜底

本段给出 `printHelp`、`run` 与 `main`。`run` 按「解析参数 → 读取可选 JSON → 四层合并 → 自检或前置检查 → 计算驱动 SHA-256 与 IOCTL 四分量 → 加载/探测/收尾」顺序编排，用 `ChainGuard` 覆盖整个有副作用区间；`main` 统一把 `CardError` 与 C++ 异常写成 D02 `fatal` 日志并返回退出码 0–4。

```cpp
// BYOVD服务加载与IOCTL调用.cpp 第 11/11 段：run 编排与 main 异常兜底
// 用途：串联配置、自检、加载、IOCTL 与收尾，并把所有异常归一为 D02 退出码与 fatal 日志。
// 输入：argc/argv；输出：--help/--selftest 摘要与 stderr JSON Lines；返回 0–4。
// 失败分支：CardError 透传 code/shortCode；std::exception 与未知异常按 E_INTERNAL(2) 兜底。
void printHelp() {
    std::printf(
        "BYOVD service load & IOCTL skeleton (R-C2X-251, isolated lab only)\n"
        "  --config <path>             D02 JSON config (default .\\cskf.json)\n"
        "  --action <run|unload|selftest>\n"
        "  --vuln-driver-sys <path>    <VULN_DRIVER_SYS> absolute .sys path\n"
        "  --service-name <name>       <SERVICE_NAME> (cskf- prefix)\n"
        "  --device-name <name>        <DEVICE_NAME> without \\\\.\\ prefix\n"
        "  --ioctl-code <0xHEX|dec>    <IOCTL_CODE> from CTL_CODE, METHOD_BUFFERED\n"
        "  --snapshot-name <name>      <SNAPSHOT_NAME> for evidence alignment\n"
        "  --log-level <level>         DEBUG|INFO|WARN|ERROR\n"
        "  --device-access <read|write|both>\n"
        "  --in-size <1..256> --out-size <1..4096> --timeout-ms <1000..120000>\n"
        "  --selftest --help\n");
}

// run：整卡执行编排；在 ChainGuard 覆盖期间任何失败都会走 cleanupChain 收尾。
int run(int argc, char** argv) {
    Args a = parseArgs(argc, argv);
    if (a.help) { printHelp(); return 0; }
    // 解析配置入口：--config > CSKF_CONFIG > 编译默认；显式路径不存在由 loadConfig 报 E_ARG。
    std::string cfgPath = a.cli.count("--config") ? a.cli["--config"] :
                          (envOr("CSKF_CONFIG")[0] ? envOr("CSKF_CONFIG") : CSKF_CONFIG_DEFAULT);
    std::map<std::string, JsonField> fields;
    bool jsonExists = false;
    parseJsonConfig(cfgPath, fields, jsonExists);
    Config cfg{};
    std::string action;
    loadConfig(a, fields, jsonExists, cfg, action);
    if (action == "selftest") { runSelftest(cfg, action); return 0; }
    checkPreflight(cfg);
    // 计算自备/旧版测试驱动的 raw SHA-256，便于与 Sysmon 6 哈希及签名者信息核对。
    std::string hash = sha256File(cfg.vulnDriverSys);
    emitLog(1, "driver.hash", 0, "test driver raw sha256=" + hash);
    emitLog(1, "ctl.computed", 0, ctlDescription(cfg.ioctlCode));
    ChainState st;
    ChainGuard guard(st, cfg);  // 覆盖加载、设备打开、IOCTL 与收尾的全部有副作用阶段
    if (action == "unload") {
        openExistingServiceForUnload(cfg, st);
        cleanupChain(st, cfg, true);
    } else {
        installAndStartDriver(cfg, st);
        openDeviceAndIoctl(cfg, st);
        cleanupChain(st, cfg, true);
    }
    st.dismissed = true;  // 仅在所有清理成功后豁免守卫，避免正常路径重复记 unload.failed
    emitLog(1, "chain.ok", 0, "device closed, service stopped and deleted");
    return 0;
}
}  // namespace

// main：统一捕获 CardError、std::exception 与未知异常，输出 fatal 日志并返回 D02 退出码 0–4。
int main(int argc, char** argv) {
    try { return run(argc, argv); }
    catch (const CardError& e) {
        emitLog(3, "ERROR", "fatal", e.code(), "aborted", e.what());
        return e.code();
    } catch (const std::exception& e) {
        emitLog(3, "ERROR", "fatal", 2, "aborted: unexpected exception", e.what());
        return 2;
    } catch (...) {
        emitLog(3, "ERROR", "fatal", 2, "aborted: unknown exception");
        return 2;
    }
}
```
条件：见卡头前提；`ChainGuard` 在 `st.dismissed = true` 之前始终有效，异常时自动执行清理且不掩盖原 `CardError`。
检测/噪声：`--help` 与 `--selftest` 不调用 SCM 与设备 API；`fatal` 按 D02 输出 `rc=1–4` 与短码，不写驱动内容、签名私钥或探测缓冲全文。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不读配置、不查令牌、不调用 SCM | 0 | `E_OK` |
| `--selftest` | 四层合并、校验七类占位符与 `METHOD_BUFFERED`、查询令牌提升状态与驱动文件属性，`stdout` 输出 `selftest ok: ... no_driver_load=1`；不读取驱动内容、不建服务、不发 IOCTL | 0 | `E_OK`（`selftest.ok`） |
| `run` 正常路径 | 前置检查 → 计算驱动 raw SHA-256 → `OpenSCManagerW → CreateServiceW → OpenServiceW → StartServiceW → QueryServiceStatusEx(SERVICE_RUNNING) → CreateFileW → DeviceIoControl → CloseHandle → ControlService(SERVICE_CONTROL_STOP) → DeleteService` | 0 | `E_OK`（`driver.hash`/`service.running`/`device.opened`/`ioctl.done`/`chain.ok`） |
| `unload` 正常路径 | 只打开自建 `cskf-` 服务，发送停止控制、等待 `SERVICE_STOPPED` 并标记删除，不加载驱动、不发 IOCTL | 0 | `E_OK`（`service.stopped`/`service.deleted`/`chain.ok`） |
| `CreateFileW` 返回 `ERROR_FILE_NOT_FOUND(2)` | 驱动已运行但设备符号链接未创建或 `<DEVICE_NAME>` 不匹配；记 `chain.aborted`，由守卫关句柄、停服务、删自建服务 | 1 | `E_NOT_FOUND`（`chain.aborted`: `device symlink missing`） |
| `CreateFileW` 或 `DeviceIoControl` 返回 `ERROR_ACCESS_DENIED(5)` | 设备 DACL 或 IOCTL 访问位拒绝；同样可能出现在 `OpenSCManagerW`/`CreateServiceW`/`StartServiceW`；不提权重试、不做 DACL 修改 | 4 | `E_PERM`（`chain.aborted`） |
| `DeviceIoControl` 返回 `ERROR_INVALID_FUNCTION(1)` | 驱动分发例程不识别 `<IOCTL_CODE>`；先按驱动文档核对 `CTL_CODE` 四分量与驱动版本 | 3 | `E_VERIFY`（`chain.aborted`: `IOCTL mismatch`） |
| `DeviceIoControl` 返回 `ERROR_INSUFFICIENT_BUFFER(122)` | 输出缓冲小于驱动回写长度；增大 `--out-size`（≤4096）后在干净快照中重做，不在已污染服务上重试 | 3 | `E_VERIFY`（`chain.aborted`: `output buffer too small`） |
| `DeviceIoControl` 返回 24/50/87，或 `<IOCTL_CODE>` 低两位非 0 | 请求布局不符或 Method 非 `METHOD_BUFFERED`；在进入 SCM 前或设备调用处停机 | 3 | `E_VERIFY` |
| `CreateServiceW` 返回 `ERROR_SERVICE_EXISTS(1073)` | 同名服务已存在；记录并停机，不调用 `ChangeServiceConfigW`、不接管他人服务 | 1 | `E_ARG`（`chain.aborted`） |
| `StartServiceW`/`QueryServiceStatusEx` 返回 577/1275，或 `QueryServiceStatusEx` 回到 `SERVICE_STOPPED` | 代码完整性、易损驱动阻止列表或 HVCI 策略拒绝；停止后续设备步骤 | 3 | `E_VERIFY`（`chain.aborted`） |
| `QueryServiceStatusEx` 轮询超时 | 超过 `--timeout-ms` 仍非 `RUNNING`/`STOPPED`；记 `E_TIMEOUT` 并由守卫尝试收尾 | 2 | `E_TIMEOUT` |
| `ControlService` 返回 1052/1061 | 教学驱动未注册 `DriverUnload`；记录 `unload.failed`，**跳过 `DeleteService`**，保留卸载入口，交由 `<SNAPSHOT_NAME>` 快照回滚 | 2 | `E_INTERNAL`（`unload.failed`） |
| 非提升管理员或缺少 `SeLoadDriverPrivilege` | `checkPreflight` 在触碰 SCM 前拒绝；`--selftest` 仍可只读通过 | 4 | `E_PERM` |
| 显式 `--config` 不存在、参数越界或占位符格式非法 | 不进入 SCM；`cskf-` 前缀、`\\.\` 前缀、`..` 与非 `METHOD_BUFFERED` 均在合并阶段拒绝 | 1 | `E_ARG` |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB 或字段类型不符 | 文件层或类型层拒绝，不进入 SCM | 3 | `E_JSON` / `E_VERIFY` |

## 对应检测观测

以下观测点按库内 [检测映射：服务篡改、受保护服务与 BYOVD](../../../检测响应/终端检测机制深挖/终端篡改与驱动滥用/检测映射.md) 第 2–4 节与 [机制与源码拆解](../../../检测响应/终端检测机制深挖/终端篡改与驱动滥用/机制与源码拆解.md) 第 3 节整理；本卡只做文档核对，**未在实机采集事件**，事件号与字段名以目标 Windows 版本 manifest、Sysmon 配置与审计策略为准，具体规则名与阈值**写卡时回填**。

- **服务安装与注册表变更（SCM 控制面）**：`CreateServiceW(SERVICE_KERNEL_DRIVER, SERVICE_DEMAND_START)` 写入 `HKLM\SYSTEM\CurrentControlSet\Services\<SERVICE_NAME>` 下的 `ImagePath`（指向 `<VULN_DRIVER_SYS>`）、`Type=1`、`Start=3`、`ErrorControl=1`。对应 System 日志 `Service Control Manager` 事件 **7045**（服务已安装，含服务名、`ImagePath`、`ServiceType`、`StartType`）、**7036**（运行状态变化）、**7040**（启动类型变更，若另改配置）与启动失败时的 7000/7001/7026；Security 日志 **4697**（服务安装，需启用「审核系统安全扩展」类审计策略，字段名随版本与归一化器变化）；Sysmon **12**（`RegistryEvent` 对象创建）与 **13**（`RegistryEvent` 值设置，`TargetObject` 含 `Services\<SERVICE_NAME>`，`Image` 为发起进程）。注意本程序走 Win32 SCM API，Sysmon 1/Security 4688 命令行记录取决于是否以 `sc.exe`/PowerShell 包装调用，直接 API 路径可能只有进程名而无服务操作命令行；短命服务键也可能在采集器轮询前被删除。
- **驱动加载与文件落地（Sysmon 6 与哈希/签名）**：`StartServiceW` 触发内核加载后，Sysmon **6**（`DriverLoaded`）记录 `ImageLoaded`、`Hashes`、`Signed`、`Signature`、`SignatureStatus`；Sysmon **11**（`FileCreate`）可记录 `<VULN_DRIVER_SYS>` 落地到用户可写目录，Sysmon **1**（`ProcessCreate`：`Image`、`CommandLine`、`ParentImage`、`Hashes`）记录本骨架进程启动。防守核对要点：用**原始文件 raw SHA-256**（本卡 `driver.hash` 日志给出）对齐 Sysmon 6 的哈希字段，并单独用 `Get-AuthenticodeSignature -FilePath <VULN_DRIVER_SYS>` 核对签名者与签名状态；**签名有效不等于 IOCTL 安全**，若 Sysmon 6 的 `Hashes` 只含 Authentihash，则与 raw 文件哈希的过滤条件不同，需按采集器实际字段设计规则。驱动被 CI 或易损驱动阻止列表拒绝时，关注 `ERROR_INVALID_IMAGE_HASH(577)`、`ERROR_DRIVER_BLOCKED(1275)` 与 Code Integrity Operational 日志；命中阻止列表依赖列表版本与 HVCI/VBS 策略，不能用「签名有效」反推已放行。
- **设备句柄与 IOCTL 调用（EDR/ETW 遥测）**：`CreateFileW("\\\\.\\<DEVICE_NAME>", GENERIC_READ|GENERIC_WRITE, ...)` 与单次 `DeviceIoControl(hDevice, <IOCTL_CODE>, inBuf, inSize, outBuf, outSize, &bytesReturned, nullptr)` 在**默认 Windows 事件日志中没有逐 IOCTL 记录**，Sysmon 也没有通用 `DeviceIoControl` 事件。可用观测面是 EDR 的设备句柄/驱动 I/O 遥测、ETW-TI `Microsoft-Windows-Threat-Intelligence`（若目标 build 与消费权限支持 `NtDeviceIoControlFile`/`NtCreateFile` 类事件及调用栈）或内核过滤驱动探针；把设备名与 `<IOCTL_CODE>` 作为注解匹配时，须注意本卡默认 `0x8000E000` 只是教学示例码，真实事件中的控制码必须来自实际测试驱动的文档。本骨架只发一次有界探测，不制造高频 IOCTL 流，因此不要把「无高频 I/O」当作异常缺失判据。
- **加载后异常内核行为**：BYOVD 的危害发生在设备原语被滥用之后，典型是改写 `_EPROCESS` 保护字段、移除内核回调或写内核/物理内存。对应内核回调完整性监控、ETW-TI、CI 审计与内存取证面；本卡**不实施**这些动作，因此这些信号只用于说明「驱动加载与 IOCTL 之后应继续监控什么」，不能指望本骨架主动触发。传感器自身可能被内核写关闭，需将驱动加载哈希、服务事件与内核遥测按时间戳串联，避免单点漏报。
- **ATT&CK 回填（写卡时核对）**：`T1543.003`（Create or Modify System Process: Windows Service，对应 `CreateServiceW`/`StartServiceW` 建立内核驱动服务，<https://attack.mitre.org/techniques/T1543.003/>）、`T1068`（Exploitation for Privilege Escalation，LOLDrivers 目录把公开易损驱动条目标为 `MitreID: T1068`，<https://attack.mitre.org/techniques/T1068/>）、`T1562.001`（Impair Defenses: Disable or Modify Tools，对应 BYOVD 后续禁用/篡改安全产品的下游影响，<https://attack.mitre.org/techniques/T1562.001/>）。库内本卡专属检测规则映射条目与 Sigma/YARA 规则名**写卡时回填**；日志分析入口见 [Windows 审计与 Sysmon 检测映射](../../../检测响应/检测工程与证据/Windows审计与Sysmon/检测映射.md) 的相邻专题文档与 [Sysmon 日志采集 README](../../../检测响应/检测工程与证据/Windows审计与Sysmon/README.md)（以目录实际文件名为准）。

## 清理与回滚

- 程序内正常清理：`ChainGuard` 覆盖加载至收尾全区间；`cleanupChain` 固定顺序为 `CloseHandle(hDevice)` → `ControlService(SERVICE_CONTROL_STOP)` → `QueryServiceStatusEx` 轮询 `SERVICE_STOPPED` → `DeleteService`（仅 `ownsService=true`）→ `CloseServiceHandle(hSvc)` → `CloseServiceHandle(hScm)`。正常路径置 `st.dismissed = true`，记 `chain.ok`；异常路径静默执行同一清理，不掩盖原始 `CardError`。
- 停止失败与快照回滚：若教学驱动缺少 `DriverUnload`，`ControlService` 可能返回 `ERROR_INVALID_SERVICE_CONTROL(1052)` 或 `ERROR_SERVICE_CANNOT_ACCEPT_CTRL(1061)`，程序记 `unload.failed` 并**跳过删键**，防止驱动仍在内核时丢失卸载入口。蓝屏、驱动无法卸载或服务项残留时，由虚拟化平台恢复到实验前 `<SNAPSHOT_NAME>` 快照，这是最终回滚手段；不在运行中的系统上手工改内核内存或删除他人服务键。
- 复验方法：运行 `--selftest` 只读核对配置与 `METHOD_BUFFERED`；用 `sc.exe query <SERVICE_NAME>` 确认自建服务不存在或为 `STOPPED`；用 `Get-ChildItem 'HKLM:\SYSTEM\CurrentControlSet\Services' -Name` 核对 `cskf-` 自建键已消失；用 `Get-AuthenticodeSignature -FilePath <VULN_DRIVER_SYS>` 与 `driver.hash` 日志核对测试驱动哈希和签名者；核对 Sysmon 6/12/13、System 7045/7036 与 Security 4697 的记录与实验时间窗一致。
- 删除测试产物：删除编译生成的 `BYOVD服务加载与IOCTL调用.exe`、`.obj`、重定向的 `stderr` JSONL 与临时 `cskf.json`；核对仓库仅保留本卡 Markdown，无 `.sys`、`.pfx`、二进制、日志或配置残留。
- 恢复环境设置：清除测试 shell 中临时设置的 `CSKF_*`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_VULN_DRIVER_SYS CSKF_SERVICE_NAME CSKF_DEVICE_NAME CSKF_IOCTL_CODE CSKF_SNAPSHOT_NAME CSKF_LOG_LEVEL`）；若临时启用 `testsigning`、Sysmon 配置或 ETW 会话，用实验前备份恢复配置并关闭自建采集会话，删除采集的 `.etl`/`.evtx` 副本；复验 `Get-ChildItem Env:CSKF_*` 为空且启动配置与采集配置与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../项目文档/数据契约.md)（卡头 7 字段、代码单元分段、构建/校验与收尾四节）、[写作规范](../../../../项目文档/写作规范.md)（写法与详尽注释要求）、[代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)（R-C2X-251 需求行与交付约定）。
- [自备测试驱动加载器（R-C2X-248）](自备测试驱动加载器.md)（同目录姊妹卡：SCM 与原生 `NtLoadDriver` 加载链及卸载对称性）、[终端篡改与驱动滥用机制与源码拆解](../../../检测响应/终端检测机制深挖/终端篡改与驱动滥用/机制与源码拆解.md) 第 3 节（`CTL_CODE`、设备路径、IOCTL 原语与观测缺口）、[检测映射：服务篡改、受保护服务与 BYOVD](../../../检测响应/终端检测机制深挖/终端篡改与驱动滥用/检测映射.md) 第 2–4 节（7045/4697/Sysmon 6/12/13、raw 哈希与签名者、无逐 IOCTL 日志的限制）。
- 同目录 [README.md](README.md) 与目录内卡片按相对链接引用；本次按任务限制只写本卡，未改 README、交接清单或其他文件。

### 官方文档与标准（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| OpenSCManagerW / CreateServiceW / OpenServiceW / StartServiceW / QueryServiceStatusEx / ControlService / DeleteService (winsvc.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/winsvc/> | Windows SDK 10.0.22621 对应头文件口径 | 文档 CC BY 4.0 |
| CreateFileW (fileapi.h) / DeviceIoControl (ioctlapi.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew> ；<https://learn.microsoft.com/en-us/windows/win32/api/ioapiset/nf-ioapiset-deviceiocontrol> | Windows SDK 10.0.22621 对应头文件口径 | 文档 CC BY 4.0 |
| CTL_CODE 宏与 Device I/O Control Codes | Microsoft（MicrosoftDocs） | <https://learn.microsoft.com/en-us/windows-hardware/drivers/kernel/defining-i-o-control-codes> | WDK/SDK 10.0.22621 对应定义 | 文档 CC BY 4.0 |
| CryptAcquireContextW / CryptCreateHash / CryptHashData / CryptGetHashParam | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/wincrypt/> | Windows SDK 10.0.22621；`CALG_SHA_256` 与 `CRYPT_VERIFYCONTEXT` | 文档 CC BY 4.0 |
| Windows SDK 与 MSVC 工具集下载 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际以本机 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| Sysmon 与 Windows 安全审计事件说明 | Microsoft | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> ；<https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/audit-security-event-tracking> | 事件号语义按目标 Windows 版本与 Sysmon 配置核对 | 文档 CC BY 4.0 |
| MITRE ATT&CK：T1543.003、T1068、T1562.001 | The MITRE Corporation | <https://attack.mitre.org/techniques/T1543/003/> ；<https://attack.mitre.org/techniques/T1068/> ；<https://attack.mitre.org/techniques/T1562/001/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、Win32 错误码、事件编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对。文中不包含真实 C2 地址、令牌、凭据、密钥、驱动二进制、真实漏洞驱动 IOCTL 数值或真实第三方样本哈希；示例时间戳、SHA-256 日志行与 `0x8000E000` 教学示例码均为虚构或由本机测试文件运行时派生。

取得日期：2026-12-23。
