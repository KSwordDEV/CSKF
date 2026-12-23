# PatchGuard/驱动兼容性探测（R-C2X-257）

语言/运行时：C++17（MSVC x64 用户态探测端）＋ PowerShell 7.4（只读采集） ｜ 平台与架构：Windows 10/11 x64 隔离虚拟机 ｜ 依赖与版本：Windows SDK 10.0.22621、MSVC 19.3x（VS 2022 x64 工具集）、`advapi32.lib`、`kernel32.lib`、`ntdll.dll`（仅动态解析 `RtlGetVersion`）、PowerShell 7.4（`pwsh`）、WDK 10.0.22621（自备教学驱动另建） ｜ 前提与权限：本地管理员（含 `SeLoadDriverPrivilege`）；实验前完成 `<SNAPSHOT_NAME>` 快照；仅自备自签教学驱动与自有隔离 VM，不修改内核结构、不挂 SSDT/IDT/MSR、不绕过或修补 PatchGuard ｜ 动作：`ntdll!RtlGetVersion` 动态取 `dwMajorVersion/dwMinorVersion/dwBuildNumber` → `Get-CimInstance Win32_OperatingSystem` 读 `BuildNumber`/`UBR` → `bcdedit /enum {current}` 读 `testsigning`/`nointegritychecks` → `Get-AuthenticodeSignature` 校验驱动签名链 → `CreateServiceW + StartServiceW + QueryServiceStatusEx` 加载自备驱动并读 `StartServiceW`/`sc query <SERVICE_NAME>` 的 `WIN32_EXIT_CODE` → 只读采集 System 7000/7026/7045 与 0x109 崩溃记录 → 停止并删除自建服务 ｜ 占位符：`<DRIVER_SYS>`、`<SERVICE_NAME>`、`<BUILD_NUMBER>`、`<SNAPSHOT_NAME>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-257，给出完整可编译的 C++17 单文件用户态探测端 `PatchGuard与驱动兼容性探测.cpp`（UTF-8 无 BOM）及配套的 PowerShell 7.4 只读采集命令，面向防守方与学习者，在**已授权、断网的 Windows 10/11 x64 隔离虚拟机**中说明「内核补丁保护（Patch Guard，常称 PatchGuard）与驱动代码完整性（CI）」的兼容性判读方式。程序按版本 → 启动策略 → 驱动签名 → 加载返回码 → 系统事件与崩溃记录的顺序采集证据，回答「这台靶机为什么能/不能加载自备教学驱动」，并给出供防守方对照的监测点。

判读链条覆盖清单行全部关键项：动态解析 `ntdll!RtlGetVersion` 取得 `dwMajorVersion`/`dwMinorVersion`/`dwBuildNumber`（不用自 Windows 8.1 起受应用清单影响、已弃用的 `GetVersionEx`），用 `Get-CimInstance Win32_OperatingSystem` 的 `BuildNumber`/`UBR` 补齐精确修订号，与预期 `<BUILD_NUMBER>` 比对；`bcdedit /enum {current}` 读取 `testsigning`、`nointegritychecks`；`Get-AuthenticodeSignature` 读取 `<DRIVER_SYS>` 签名状态、签名者主题、颁发者与有效期；加载自备驱动后读取 `StartServiceW` 返回码、`QueryServiceStatusEx` 的 `dwWin32ExitCode`/`dwServiceSpecificExitCode` 与 `sc query <SERVICE_NAME>` 的 `WIN32_EXIT_CODE`；只读检索 System 日志 7000/7026/7045 与 BugCheck 1001 中是否出现延迟的 `0x109 CRITICAL_STRUCTURE_CORRUPTION` 记录。失败分支显式识别 `ERROR_INVALID_IMAGE_HASH(577)`、`ERROR_DRIVER_BLOCKED(1275)`、`STATUS_IMAGE_CERT_REVOKED`（清单行标注 `0xC0000428`，与 WDK 宏名差异见调用链第 5 点）、`ERROR_SERVICE_ALREADY_RUNNING(1056)`。

**严格边界**：本卡不修改内核结构，不挂接 SSDT/IDT/MSR，不关闭或修补 PatchGuard，不注入第三方进程，不提供任何 PatchGuard 绕过代码或真实内核利用原语，也不针对第三方安全产品或生产/物理主机执行。所有内核写入动作只有一处——通过 SCM 在自己创建的 `cskf-` 前缀按需服务下加载 `<DRIVER_SYS>` 指向的**自备自签教学驱动**；驱动源码不在本卡内，读者须自行用 WDK 10.0.22621 编译最小 WDM 教学驱动并签名。PatchGuard 对内核结构篡改的典型响应是**延迟出现**的 `0x109 CRITICAL_STRUCTURE_CORRUPTION`，正确加载一个未篡改内核的干净教学驱动不应触发它；本卡只把是否出现 0x109 作为兼容性记录，不在崩溃后调试修补内核，而是恢复 `<SNAPSHOT_NAME>` 快照。全部示例只使用本机回环、`C:\Lab\`、靶场占位服务名、自签测试证书与尖括号占位符，不写真实域名、公网 IP、令牌、凭据、密钥或外部服务地址。

配置注入、JSON Lines 日志与退出码分类按 [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../项目文档/写作规范.md)。机制与观测对照库内 [检测映射：服务篡改、受保护服务与 BYOVD](../../../检测响应/终端检测机制深挖/终端篡改与驱动滥用/检测映射.md)、[检测映射：内核回调与驱动检测](../../../检测响应/终端检测机制深挖/内核回调与驱动检测/检测映射.md)、同目录 [自备测试驱动加载器.md](自备测试驱动加载器.md)（R-C2X-248）与 [内核通知移除遥测断档验证.md](内核通知移除遥测断档验证.md)（R-C2X-255）。证据状态为 `文档核对`：本卡为静态撰写与文档/同目录姊妹卡口径核对，**未在当前环境编译、未签名或加载任何驱动、未采集实机事件**，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **为什么必须动态取 `ntdll!RtlGetVersion`**。`GetVersionExW` 自 Windows 8.1 起弃用，其返回的主/次版本受进程应用清单与兼容性清单影响，未声明 Windows 10/11 支持的程序会被「撒谎」成 `6.2`；`RtlGetVersion` 直接读取内核维护的版本数据，不受清单影响。调用前必须把 `RTL_OSVERSIONINFOW.dwOSVersionInfoSize` 设为 `sizeof(RTL_OSVERSIONINFOW)`，否则返回非 0 `NTSTATUS`。函数从 `GetModuleHandleW(L"ntdll.dll")` + `GetProcAddress` 动态解析，不链 `ntdll.lib`。Windows 10 与 Windows 11 的 `dwMajorVersion` 都是 10、`dwMinorVersion` 都是 0，区分主要看 `dwBuildNumber`（≥22000 通常对应 Windows 11），而补丁级差异还需要 UBR，故第二步用 CIM 补齐。
2. **CIM `BuildNumber`/`UBR` 与预期 `<BUILD_NUMBER>` 的口径**。`Get-CimInstance Win32_OperatingSystem` 提供 `BuildNumber` 与 `UBR`（Update Build Revision），两者拼成 `BuildNumber.UBR` 才能定位具体补丁级别；`<BUILD_NUMBER>` 只约束构建号（4–6 位十进制数字），不含 UBR。版本不符时本卡不中止采集，而是记 `version.mismatch`（`rc=3`、`E_VERSION`）并继续完成签名/加载判读，供防守方对比「预期基线」与「靶场实际镜像」。
3. **`bcdedit /enum {current}` 解析与策略交互**。`testsigning` 与 `nointegritychecks` 在输出中表现为 `testsigning Yes`/`No`，键不存在表示未设置（默认关）；两者改动需重启生效，UEFI Secure Boot 开启时 `testsigning` 通常被拒绝。英文键名稳定但描述文本会随系统语言本地化，因此只按行首键名与同行 `Yes`/`No` 解析，不对整段文案做匹配。即使 `testsigning Yes`，启用 HVCI/VBS 或 Microsoft 易损驱动阻止列表（blocklist）/WDAC 时，自签或命中阻止规则的驱动仍可能被 CI 拒绝；`nointegritychecks Yes` 只代表启动项状态，不能由它推断「PatchGuard 已关闭」。
4. **`Get-AuthenticodeSignature` 的信任链判读**。`Status` 为 `Valid` 只说明签名链在目标 VM 的信任存储中通过校验；自签教学证书若未导入靶场受信任根与代码完整性策略，常见 `UnknownError`/`NotTrusted`/`HashMismatch`，属靶场配置未就绪而不是 PatchGuard 触发。签名有效也不等于可加载（阻止列表、HVCI、策略仍可能拦），签名无效也不等于一定加载失败（`testsigning` 下可能放行）。本卡同时记录 `SignerCertificate` 的 `Subject`/`Issuer`/`Thumbprint`/`NotAfter` 供时间线与证书轮换核对；`StatusMessage` 折叠空白并截断，不把证书私钥或真实主机信息写进日志。
5. **SCM 加载链与 `0xC0000428` 名称口径（重要）**。`CreateServiceW` 使用 `SERVICE_KERNEL_DRIVER`（`0x1`）、`SERVICE_DEMAND_START`（`0x3`）与 `SERVICE_ERROR_NORMAL`（`0x1`，使启动失败写入 System 事件），`lpBinaryPathName` 取 `<DRIVER_SYS>` 盘符绝对路径；已存在同名服务时只记 `ERROR_SERVICE_EXISTS(1073)` 并拒绝覆盖，避免误改他人服务。`StartServiceW` 返回非零仅代表 SCM 受理启动请求，真实加载结果要看同步返回的 `GetLastError()` 或 `QueryServiceStatusEx` 的 `dwWin32ExitCode`/`dwServiceSpecificExitCode`，再用 `sc.exe query <SERVICE_NAME>` 的 `WIN32_EXIT_CODE` 复核。清单行写 `STATUS_IMAGE_CERT_REVOKED(0xC0000428)`；在 WDK 10.0.22621 的 `ntstatus.h` 中 `0xC0000428` 的正式宏名是 **`STATUS_INVALID_IMAGE_HASH`**（经 `RtlNtStatusToDosError` 映射为 Win32 `ERROR_INVALID_IMAGE_HASH` = 577），`STATUS_IMAGE_CERT_REVOKED` 对应 **`0xC0000603`**。本卡同时覆盖 `577`、`0xC0000428`、`0xC0000603` 与 `1275`，日志写明数值与宏名并保留清单行标签，归退出码 3（`E_VERIFY`）。`ERROR_SERVICE_ALREADY_RUNNING(1056)` 归退出码 1（`E_ARG`），表示服务已在运行，先按清理流程核对并停止自建服务。
6. **PatchGuard 与 `0x109` 的边界判读**。PatchGuard（Kernel Patch Protection）监视内核代码与关键结构（如 SSDT、IDT、MSR、内核映像与全局描述符表等）的未授权修改，触发时典型表现为**延迟出现**的 BugCheck `0x109 CRITICAL_STRUCTURE_CORRUPTION`，因此「加载瞬间没蓝屏」不等于「长期兼容」。本卡不修改任何内核结构、不挂 SSDT/IDT/MSR、不尝试绕过或修补 PatchGuard；只在加载与清理完成后用 `Get-WinEvent` 只读检索 System 日志 BugCheck 1001 中 `0x109`/`0x00000109` 与 `CRITICAL_STRUCTURE_CORRUPTION` 关键词（崩溃记录可能延迟落盘，窗口内未见不等于永不触发）。若靶场出现 0x109，记录为兼容性失败并恢复 `<SNAPSHOT_NAME>`，不做内核调试修补，更不在生产或物理主机复现。
7. **三种模式与快照门禁**。`--selftest` 只做四层配置合并、`ntdll!RtlGetVersion` 解析调用与内存固定文本解析自检，**不启动子进程、不访问 SCM、不加载驱动**；`--survey-only` 仅执行只读采集（版本、UBR、启动项、签名、System 事件）；`--probe` 是唯一会创建/加载/停止/删除自建驱动服务的模式，必须显式带 `--probe --snapshot-confirmed`，并由 `<SERVICE_NAME>` 的 `cskf-` 前缀与 `<DRIVER_SYS>` 的 `.sys` 绝对路径校验兜底。模式未指定或指定多个直接退出 1（`E_ARG`），防止误触发加载。
8. **PowerShell 调用与配置注入安全**。`pwsh.exe` 通过 `-NoProfile -NonInteractive -EncodedCommand <UTF-16LE Base64>` 传脚本，脚本内路径经单引号转义（`'` → `''`），不经 `cmd.exe`/PowerShell 命令行拼接用户输入；`<SERVICE_NAME>` 限制为 `[A-Za-z0-9_-]` 且 `cskf-` 前缀，`<DRIVER_SYS>` 限制盘符绝对路径、不含 `..` 与控制字符。配置按命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏合并；显式 `--config` 不存在退出 1，JSON 语法错误/BOM/重复键/顶层非对象退出 3（`E_JSON`），配置读取被拒退出 4（`E_PERM`）。
9. **日志与退出码口径**。`stderr` 输出 D02 第 4 节固定字段 JSON Lines，`component` 固定 `pgprobe`，`session_id`/`task_id` 恒为空串；`--survey-only` 只要采集命令执行完成即退出 0，各项兼容性信号以单条事件的 `rc` 表达；`--probe` 取版本比对、签名状态、加载结果中的最差分类码作为进程退出码，事件名包括 `config.loaded`、`version.rtl`、`version.cim`、`version.mismatch`、`bcd.read`、`signature.read`、`service.created`、`service.running`、`service.start_failed`、`service.cleaned`、`events.read`、`probe.done`、`selftest.ok`、`fatal`。
10. **证据状态与检测归属**。本卡全部 API 与事件号来自库内归档文档、D02 约定与同目录已交付卡的口径核对，未在真机编译或运行；ATT&CK 编号按检测语义回填为 `T1543.003`（Windows Service，7045/服务项）、`T1553.006`（Code Signing Policy Modification，testsigning/nointegritychecks 状态）、`T1562.001`（Impair Defenses，真实攻击中改 CI 策略或阻止安全驱动）与 `T1014`（Rootkit，仅作内核机制背景参照），并明确本卡不实施上述攻击行为；库内专属规则名、阈值与映射条目**写卡时回填**。

## 配置、占位符与日志

本卡只用以下六个占位符：`<SERVICE_NAME>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` 来自 D02 第 2 节；`<DRIVER_SYS>`、`<BUILD_NUMBER>`、`<SNAPSHOT_NAME>` 由交接需求行给定，沿用 D02 `<NAME>` 写法在卡内声明（跨卡复用前应先登记 D02 第 2 节并同步 D18 术语表）。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<SERVICE_NAME>`（D02 2.7） | string，靶场默认 `cskf-lab-pgprobe`；D02 原约束 1–64 字符 `[A-Za-z0-9_-]` | `service_name` | `CSKF_SERVICE_NAME` | `CSKF_SERVICE_NAME_DEFAULT` | `--service-name` | 自建内核驱动服务名；本卡收紧为 **`cskf-` 前缀**且总长 ≤64，仅作 `CreateServiceW`/`sc query`/`sc stop`/`sc delete` 对象，不碰既有服务 |
| `<DRIVER_SYS>`（清单指定） | path，靶场默认 `C:\lab\drivers\cskf_pg_demo.sys`；≤260 字符，绝对盘符路径且以 `.sys` 结尾 | `driver_sys` | `CSKF_DRIVER_SYS` | `CSKF_DRIVER_SYS_DEFAULT` | `--driver-sys` | 自备教学驱动路径；不含 UNC、`"`、`..` 与控制字符；供 `Get-AuthenticodeSignature` 与 `CreateServiceW` 的 `lpBinaryPathName` 使用，二进制与测试证书不入库 |
| `<BUILD_NUMBER>`（清单指定） | string，靶场示意默认 `22631`；4–6 位十进制数字 | `build_number` | `CSKF_BUILD_NUMBER` | `CSKF_BUILD_NUMBER_DEFAULT` | `--build-number` | 预期 Windows 构建号，与 `RtlGetVersion` 的 `dwBuildNumber` 及 CIM `BuildNumber` 比对；不含 UBR，按实际 VM 镜像覆盖 |
| `<SNAPSHOT_NAME>`（清单指定） | string，靶场默认 `CSKF-PGProbe-PreLoad`；1–64 字符 `[A-Za-z0-9_.-]` | `snapshot_name` | `CSKF_SNAPSHOT_NAME` | `CSKF_SNAPSHOT_NAME_DEFAULT` | `--snapshot-name` | 实验前在虚拟化平台创建的快照名，写入 `config.loaded` 供证据对齐并作为 `--probe` 的 `--snapshot-confirmed` 门禁提示；程序不调用虚拟化 API |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 UTF-8 无 BOM JSON 对象，≤1 MiB，只支持扁平标量字段；拒绝重复键、尾随内容与 `NaN`/`Infinity` |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡自有命令行选项：`--selftest`（离线自检，默认不执行任何外部命令）、`--survey-only`（只读版本/策略/签名/事件采集）、`--probe`（含自备驱动加载，另需 `--snapshot-confirmed`）、`--timeout-ms <ms>`（`QueryServiceStatusEx` 状态轮询上限，1000–120000，默认 15000）、`--pwsh-path <path>`（PowerShell 7.4 可执行名或路径，默认 `pwsh`，由 `CreateProcessW` 按 PATH 解析）、`--help`。合并顺序：命令行 > `CSKF_*` 环境变量（非空才生效）> JSON 字段 > 编译期默认宏；未知 JSON 字段忽略并在 `WARN` 记字段名（不记值）。

隔离靶场 `cskf.json` 示例（仅含本卡 5 个 JSON 字段，合法 JSON，可用 `jq -e . cskf.json >/dev/null` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "service_name": "cskf-lab-pgprobe",
  "driver_sys": "C:\\lab\\drivers\\cskf_pg_demo.sys",
  "build_number": "22631",
  "snapshot_name": "CSKF-PGProbe-PreLoad",
  "log_level": "INFO"
}
```
条件：仅在隔离测试 VM 的临时实验目录使用；`driver_sys` 指向读者自编译并用靶场自签测试证书签名的教学驱动；用后删除，不提交入库，JSON 不支持注释与尾随逗号。
检测/噪声：读取配置仅产生普通文件读访问；`config.loaded` 只记服务名、驱动路径、预期构建号、快照名与日志级别，不打印证书内容、私钥或真实主机信息。

程序向 `stderr` 输出 D02 第 4 节 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `pgprobe`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`duration_ms`；无网络与载荷读写，省略 `remote_addr` 与 `bytes`。阶段失败事件的 `err` 形如 `E_VERIFY: Win32 577 ERROR_INVALID_IMAGE_HASH` 或 `E_VERIFY: NTSTATUS 0xC0000428 STATUS_INVALID_IMAGE_HASH (handoff label STATUS_IMAGE_CERT_REVOKED)`。

一条虚构的失败分支流程日志示例（时间戳与数值为示意，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"pgprobe","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: mode=probe service=cskf-lab-pgprobe expected_build=22631 snapshot=CSKF-PGProbe-PreLoad log_level=INFO"}
{"ts":"2026-12-23T08:00:00.140Z","level":"INFO","component":"pgprobe","event":"version.rtl","session_id":"","task_id":"","rc":0,"msg":"RtlGetVersion major=10 minor=0 build=22631 family=Windows 11"}
{"ts":"2026-12-23T08:00:00.210Z","level":"INFO","component":"pgprobe","event":"version.cim","session_id":"","task_id":"","rc":0,"msg":"Win32_OperatingSystem BuildNumber=22631 UBR=1234"}
{"ts":"2026-12-23T08:00:00.320Z","level":"INFO","component":"pgprobe","event":"bcd.read","session_id":"","task_id":"","rc":0,"msg":"bcdedit {current}: testsigning=Yes nointegritychecks=No"}
{"ts":"2026-12-23T08:00:00.460Z","level":"WARN","component":"pgprobe","event":"signature.read","session_id":"","task_id":"","rc":3,"msg":"Get-AuthenticodeSignature Status=UnknownError signer=lab-test-cert","err":"E_VERIFY: signature chain not trusted in this VM"}
{"ts":"2026-12-23T08:00:00.520Z","level":"INFO","component":"pgprobe","event":"service.created","session_id":"","task_id":"","rc":0,"msg":"driver service created: name=cskf-lab-pgprobe type=1 start=3"}
{"ts":"2026-12-23T08:00:00.610Z","level":"ERROR","component":"pgprobe","event":"service.start_failed","session_id":"","task_id":"","rc":3,"msg":"StartServiceW failed: name=cskf-lab-pgprobe win32=577","err":"E_VERIFY: Win32 577 ERROR_INVALID_IMAGE_HASH"}
{"ts":"2026-12-23T08:00:01.020Z","level":"INFO","component":"pgprobe","event":"events.read","session_id":"","task_id":"","rc":0,"msg":"System events: 7000=1 7026=1 7045=1 bugcheck1001=0 bugcheck109=0"}
{"ts":"2026-12-23T08:00:01.080Z","level":"INFO","component":"pgprobe","event":"service.cleaned","session_id":"","task_id":"","rc":0,"msg":"self-created service stopped and deleted: name=cskf-lab-pgprobe"}
```
条件：仅在已授权隔离 VM 运行并主动重定向 `stderr` 时查看；日志文件仅当前用户/管理员可读写，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c . probe.jsonl >/dev/null` 校验。
检测/噪声：以上日志是**程序自产记录而非系统遥测**；系统侧需对齐 Sysmon 6/13、System 7045/7000/7026、Code Integrity Operational 与 BugCheck 1001；`msg`/`err` 只含服务名、API 名、数值返回码与签名状态，不含证书私钥、口令或真实主机信息。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过；`--survey-only` 只读采集完成；`--probe` 中驱动进入 `SERVICE_RUNNING` 且自建服务已停止删除、窗口内无 0x109 |
| 1 | `E_ARG` | 模式未指定或指定多个；未知参数/缺值、`--timeout-ms` 越界；字段格式不符、`log_level` 非枚举；显式 `--config` 不存在或读到目录；`--probe` 缺 `--snapshot-confirmed`；命中 `ERROR_SERVICE_ALREADY_RUNNING(1056)`、`ERROR_SERVICE_EXISTS(1073)` 或 `ERROR_SERVICE_MARKED_FOR_DELETE(1072)` |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | `pwsh`/`bcdedit`/`sc.exe` 创建进程失败或 30 秒超时；`QueryServiceStatusEx` 状态轮询超时；未单列的加载/清理系统错误；`main` 兜底未知异常 |
| 3 | `E_JSON` / `E_VERIFY` / `E_VERSION` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB（`E_JSON`）；JSON 字段类型不符、`ntdll!RtlGetVersion` 导出解析或调用失败、签名状态非 `Valid`、命中 Win32 `577`/`1275` 或 NTSTATUS `0xC0000428`/`0xC0000603`、窗口内出现 `0x109`（`E_VERIFY`）；`<BUILD_NUMBER>` 与实测构建号不符（`E_VERSION`） |
| 4 | `E_PERM` | 命中 `ERROR_ACCESS_DENIED(5)`（`OpenSCManagerW`、`CreateServiceW`、`StartServiceW`、`ControlService` 权限不足）；非管理员运行 `--probe`；配置文件读取被拒 |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS PatchGuard与驱动兼容性探测.cpp advapi32.lib kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `PatchGuard与驱动兼容性探测.exe`，`.obj`/`.exe` 编译产物不提交；自备教学驱动另用 WDK 10.0.22621 编译并以靶场自签证书签名）。

校验：`PatchGuard与驱动兼容性探测.exe --selftest`（离线只读自检：校验四层配置合并、动态 `ntdll!RtlGetVersion` 调用、固定文本解析与错误码表映射；期望 `stdout` 末行 `selftest ok`、退出码 0，全程不启动子进程、不访问 SCM、不加载驱动；`stderr` 为 D02 JSON Lines，可用 `2>verify.jsonl` 后 `jq -c . verify.jsonl >/dev/null` 校验）。

## 代码单元

源码按职责分为 13 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行 `// PatchGuard与驱动兼容性探测.cpp 第 n/13 段` 段标注注释）即得可由 `构建：` 命令编译的单文件程序 `PatchGuard与驱动兼容性探测.cpp`。所有外部命令均经 `CreateProcessW` 直接启动固定可执行文件并重定向管道，不使用 shell 拼接；只有第 10 段 SCM 加载与第 12 段 `--probe` 编排会改变本机服务状态，其余段落均为只读。

### 1. 文件头、编译期默认宏、配置结构体与全局状态

本段给出源文件的用途与边界注释、编译开关与标准头文件、`CSKF_*` 编译期默认宏（均为隔离靶场示意值，不含真实主机或凭据）、上限常量、`Options`/`CardError`/采集结果结构体与唯一的全局日志阈值。`_WIN32_WINNT` 设为 `0x0A00` 以覆盖 Windows 10/11 的 `SERVICE_STATUS_PROCESS` 等结构定义。

```cpp
// PatchGuard与驱动兼容性探测.cpp 第 1/13 段：文件头、编译期默认宏、配置结构体与全局状态
// R-C2X-257：只读版本/启动策略/驱动签名/加载结果兼容性判读，仅隔离靶场自备教学驱动。
// 输入：--config/CSKF_CONFIG（D02 四层合并）、--selftest/--survey-only/--probe 与六个占位符。
// 输出：stderr 上 D02 第 4 节 JSON Lines；stdout 上摘要；退出码 0–4 按 D02 第 5.1 节。
// 依赖：Windows SDK 10.0.22621、MSVC 19.3x x64、advapi32.lib、PowerShell 7.4（pwsh）。
// 边界：不修改内核结构，不挂 SSDT/IDT/MSR，不绕过或修补 PatchGuard，不联网。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10 基线：服务状态结构与 Win32 API 定义所需
#endif
#include <windows.h>
#include <winerror.h>
#include <algorithm>
#include <cctype>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <exception>
#include <map>
#include <string>
#include <vector>

namespace {
// 编译期默认宏对应 D02 第 2 节的第四层注入；值均为靶场示意，运行时按实际 VM 覆盖。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_SERVICE_NAME_DEFAULT
#define CSKF_SERVICE_NAME_DEFAULT "cskf-lab-pgprobe"
#endif
#ifndef CSKF_DRIVER_SYS_DEFAULT
#define CSKF_DRIVER_SYS_DEFAULT "C:\\lab\\drivers\\cskf_pg_demo.sys"
#endif
#ifndef CSKF_BUILD_NUMBER_DEFAULT
#define CSKF_BUILD_NUMBER_DEFAULT "22631"  // 靶场示意构建号，按实际隔离 VM 镜像覆盖
#endif
#ifndef CSKF_SNAPSHOT_NAME_DEFAULT
#define CSKF_SNAPSHOT_NAME_DEFAULT "CSKF-PGProbe-PreLoad"
#endif
// kMaxCfgBytes 为 D02 配置 1 MiB 上限；kCmdTimeoutMs 限制单次外部只读命令耗时；
// kMaxCaptureBytes 限制管道采集总量，防止子进程输出撑爆内存或日志。
constexpr DWORD kMaxCfgBytes = 1048576;
constexpr DWORD kCmdTimeoutMs = 30000;
constexpr size_t kMaxCaptureBytes = 262144;

// Options 保存四层合并后的最终取值；三个模式互斥，避免误触发驱动加载。
struct Options {
    std::string configPath = CSKF_CONFIG_DEFAULT;
    std::string logLevel = CSKF_LOG_LEVEL_DEFAULT;
    std::string serviceName = CSKF_SERVICE_NAME_DEFAULT;
    std::string driverSys = CSKF_DRIVER_SYS_DEFAULT;
    std::string buildNumber = CSKF_BUILD_NUMBER_DEFAULT;
    std::string snapshotName = CSKF_SNAPSHOT_NAME_DEFAULT;
    std::string pwshPath = "pwsh";  // PowerShell 7.4，由 CreateProcessW 按 PATH 解析
    bool selftest = false, surveyOnly = false, probe = false;
    bool snapshotConfirmed = false, configExplicit = false;
    DWORD timeoutMs = 15000;
};
// CardError 把 D02 第 5.1 节退出码与第 5.2 节短码带到 main 统一写 fatal 日志。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d)
        : code(c), shortCode(sc), detail(std::move(d)) {}
};
// VersionInfo 保存 RtlGetVersion 返回的主/次/构建号；UBR 由 CIM 另取。
struct VersionInfo {
    ULONG major = 0, minor = 0, build = 0;
};
// SurveyInfo 汇聚只读采集结果；rc 字段对应各采集步骤的 D02 分类码。
struct SurveyInfo {
    VersionInfo rtlVersion;
    std::string cimBuild, cimUbr, cimCaption, pwshVersion;
    std::string testsigning = "NotSet", nointegritychecks = "NotSet";
    std::string sigStatus = "NotChecked", sigSubject, sigIssuer, sigThumbprint, sigNotAfter, sigMessage;
    int cimRc = 0, bcdRc = 0, sigRc = 0;
};
// LoadInfo 保存 SCM 启动返回码、服务状态退出码与 sc query 复核文本。
struct LoadInfo {
    DWORD startError = 0, win32ExitCode = 0, serviceExitCode = 0, scExitCode = 0;
    std::string scState, scExitText, errorName;
    bool created = false, running = false;
};
// EventInfo 只保存计数与是否出现 0x109，不保存原始事件消息全文。
struct EventInfo {
    int count7000 = 0, count7026 = 0, count7045 = 0, count1001 = 0, bugcheck109 = 0;
};
int g_logLevel = 1;  // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
```
条件：见卡头前提；本段仅包含编译期声明与静态结构，需在 MSVC 19.3x x64 与 Windows SDK 10.0.22621 下编译；编译期默认宏均可用 `/D` 覆盖。
检测/噪声：无独立行为，随主流程（配置合并、只读采集与 SCM 加载）触发；本段不产生文件、进程或服务事件。

### 2. 日志级别、JSON Lines 输出与字符串/编码辅助

本段实现 `stderr` 上的 D02 JSON Lines 日志（`emitLog`）与通用字符串辅助：级别解析、RFC 8259 转义、UTC 毫秒时间戳、UTF-8/UTF-16 互转、空白修剪、小写化、32 位十六进制格式化与十进制解析。`emitLog` 按 `<LOG_LEVEL>` 过滤并把 `msg`/`err` 截断到 256 字符，不打印证书私钥、令牌或配置原文。

```cpp
// PatchGuard与驱动兼容性探测.cpp 第 2/13 段：日志级别、JSON Lines 输出与字符串/编码辅助
// levelOf：把日志级别名映射为 0..3 阈值；输入为配置值或常量，返回 -1 表示非法枚举。
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义引号、反斜杠与 C0 控制字符；UTF-8 多字节原样保留。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// utcNow：用 GetSystemTime 取 UTC 时间并格式化为 RFC 3339 毫秒时间戳（带 Z）。
std::string utcNow() {
    SYSTEMTIME st{};
    GetSystemTime(&st);
    char buf[32];
    std::snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    return buf;
}
// emitLog：按 g_logLevel 过滤并输出一条 D02 固定字段 JSON Lines；不新增扩展字段。
// 输入：level 阈值、级别名、事件名、rc（0–4）、单行 msg，可选 err 与 duration_ms；无返回值。
void emitLog(int level, const char* lvl, const char* event, int rc,
             const char* msg, const char* err = nullptr, long long durationMs = -1) {
    if (level < g_logLevel) return;
    // 先截断原文再转义，避免转义序列被切开导致 JSON 非法
    std::string m = msg ? msg : "";
    if (m.size() > 256) m.resize(256);
    std::fprintf(stderr,
        "{\"ts\":\"%s\",\"level\":\"%s\",\"component\":\"pgprobe\",\"event\":\"%s\","
        "\"session_id\":\"\",\"task_id\":\"\",\"rc\":%d,\"msg\":\"%s\"",
        utcNow().c_str(), lvl, event, rc, jsonEscape(m).c_str());
    if (err && *err) {
        std::string e = err;
        if (e.size() > 256) e.resize(256);
        std::fprintf(stderr, ",\"err\":\"%s\"", jsonEscape(e).c_str());
    }
    if (durationMs >= 0) std::fprintf(stderr, ",\"duration_ms\":%lld", durationMs);
    std::fputs("}\n", stderr);
}
// wideToUtf8 / utf8ToWide：在 wide char 命令行/Win32 路径与 UTF-8 文本之间转换。
std::string wideToUtf8(const std::wstring& w) {
    int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), -1, nullptr, 0, nullptr, nullptr);
    if (n <= 0) return "";
    std::string s(static_cast<size_t>(n - 1), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.c_str(), -1, &s[0], n, nullptr, nullptr);
    return s;
}
std::wstring utf8ToWide(const std::string& s) {
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, nullptr, 0);
    if (n <= 0) return L"";
    std::wstring w(static_cast<size_t>(n - 1), L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, &w[0], n);
    return w;
}
// trimAscii / asciiLower：去掉行首尾空白并把 ASCII 大写转小写，供键值文本解析使用。
std::string trimAscii(const std::string& s) {
    size_t a = 0, b = s.size();
    while (a < b && std::isspace(static_cast<unsigned char>(s[a]))) ++a;
    while (b > a && std::isspace(static_cast<unsigned char>(s[b - 1]))) --b;
    return s.substr(a, b - a);
}
std::string asciiLower(const std::string& s) {
    std::string out = s;
    for (char& c : out) if (c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');
    return out;
}
// toHexU32 / parseDecimal：格式化 0xXXXXXXXX 与十进制解析；失败返回 false 交由调用方报 E_ARG。
std::string toHexU32(unsigned long v) {
    char buf[16];
    std::snprintf(buf, sizeof(buf), "0x%08lX", v);
    return buf;
}
bool parseDecimal(const std::string& s, DWORD& out) {
    if (s.empty()) return false;
    unsigned long long v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return false;
        v = v * 10 + static_cast<unsigned>(c - '0');
        if (v > 0xFFFFFFFFULL) return false;
    }
    out = static_cast<DWORD>(v);
    return true;
}
// sanitizeMsgLine：折叠 PowerShell/事件消息中的换行与竖线，避免破坏单行日志或分隔符。
std::string sanitizeMsgLine(const std::string& s, size_t maxLen = 160) {
    std::string out;
    for (unsigned char c : s) {
        if (c < 0x20) { out += ' '; continue; }
        out += static_cast<char>(c);
        if (out.size() >= maxLen) break;
    }
    return out;
}
```
条件：见卡头前提；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除；本段不访问网络、注册表或服务控制管理器。
检测/噪声：无独立系统行为，所有事件行均随主流程（配置合并、采集、加载与自检）触发；日志不含令牌、私钥或主机真实身份。

### 3. 命令行解析与 JSON 配置文件读取

本段实现 `parseArgs`（把宽字符参数转为 UTF-8 选项与 `cli` 覆盖表，强制三种模式互斥）与 `readUtf8File`/`parseFlatJsonObject`（读取 ≤1 MiB 的 UTF-8 无 BOM 扁平 JSON 对象，拒绝重复键、非法转义、孤立代理项与尾随内容）。JSON 示例中的 `C:\\lab\\...` 由解析器还原为单反斜杠路径；显式指定的配置文件不存在按 `E_ARG` 退出 1，语法错误按 `E_JSON` 退出 3。

```cpp
// PatchGuard与驱动兼容性探测.cpp 第 3/13 段：命令行解析与 JSON 配置文件读取
// parseArgs：解析 wmain 宽字符参数，填充模式标志并把显式选项写入 cli 覆盖表。
// 输入：argc、argv、Options& o、cli 映射；失败抛 CardError(1,"E_ARG")，未知参数与缺值均拒绝。
void parseArgs(int argc, wchar_t** argv, Options& o, std::map<std::string, std::string>& cli) {
    int modeCount = 0;
    for (int i = 1; i < argc; ++i) {
        std::string a = wideToUtf8(argv[i]);
        if (a == "--help") { o.selftest = false; o.surveyOnly = false; o.probe = false; o.configExplicit = true; cli["--help"] = "1"; return; }
        if (a == "--selftest") { o.selftest = true; ++modeCount; continue; }
        if (a == "--survey-only") { o.surveyOnly = true; ++modeCount; continue; }
        if (a == "--probe") { o.probe = true; ++modeCount; continue; }
        if (a == "--snapshot-confirmed") { o.snapshotConfirmed = true; continue; }
        // 需要值的选项在下一参数取值；缺值或值为另一个选项视为参数错误
        bool takesValue = (a == "--config" || a == "--log-level" || a == "--service-name" ||
                           a == "--driver-sys" || a == "--build-number" || a == "--snapshot-name" ||
                           a == "--pwsh-path" || a == "--timeout-ms");
        if (!takesValue) throw CardError(1, "E_ARG", "unknown option: " + sanitizeMsgLine(a, 64));
        if (i + 1 >= argc) throw CardError(1, "E_ARG", "missing value for " + a);
        std::string v = wideToUtf8(argv[++i]);
        if (v.empty() || (v.size() > 1 && v[0] == '-' && v[1] == '-'))
            throw CardError(1, "E_ARG", "invalid value for " + a);
        cli[a] = v;
        if (a == "--config") o.configExplicit = true;
    }
    // 三种模式必须恰好选择一种；--help 已在循环开头直接返回
    if (modeCount != 1) throw CardError(1, "E_ARG", "choose exactly one of --selftest, --survey-only, --probe");
}
// parseJsonString：解析 RFC 8259 字符串（含常见转义与 BMP \uXXXX），拒绝未转义控制字符与孤立代理项。
bool parseJsonString(const std::string& s, size_t& pos, std::string& out) {
    out.clear();
    if (pos >= s.size() || s[pos] != '"') return false;
    ++pos;
    while (pos < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[pos++]);
        if (c == '"') return true;
        if (c < 0x20) return false;
        if (c != '\\') { out.push_back(static_cast<char>(c)); continue; }
        if (pos >= s.size()) return false;
        char e = s[pos++];
        switch (e) {
            case '"': out.push_back('"'); break;
            case '\\': out.push_back('\\'); break;
            case '/': out.push_back('/'); break;
            case 'b': out.push_back('\b'); break;
            case 'f': out.push_back('\f'); break;
            case 'n': out.push_back('\n'); break;
            case 'r': out.push_back('\r'); break;
            case 't': out.push_back('\t'); break;
            case 'u': {
                if (pos + 4 > s.size()) return false;
                unsigned cp = 0;
                for (int i = 0; i < 4; ++i) {
                    char h = s[pos++];
                    cp <<= 4;
                    if (h >= '0' && h <= '9') cp |= static_cast<unsigned>(h - '0');
                    else if (h >= 'a' && h <= 'f') cp |= static_cast<unsigned>(h - 'a' + 10);
                    else if (h >= 'A' && h <= 'F') cp |= static_cast<unsigned>(h - 'A' + 10);
                    else return false;
                }
                if (cp >= 0xD800 && cp <= 0xDFFF) return false;
                if (cp < 0x80) out.push_back(static_cast<char>(cp));
                else if (cp < 0x800) {
                    out.push_back(static_cast<char>(0xC0 | (cp >> 6)));
                    out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
                } else {
                    out.push_back(static_cast<char>(0xE0 | (cp >> 12)));
                    out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
                    out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
                }
                break;
            }
            default: return false;
        }
    }
    return false;
}
// parseJsonScalar：严格解析字符串、true/false/null 与 RFC 8259 数值；拒绝 NaN/Infinity 与裸词。
bool parseJsonScalar(const std::string& s, size_t& pos, std::string& val) {
    if (pos < s.size() && s[pos] == '"') return parseJsonString(s, pos, val);
    size_t start = pos;
    if (s.compare(pos, 4, "true") == 0) { pos += 4; val = "true"; return true; }
    if (s.compare(pos, 5, "false") == 0) { pos += 5; val = "false"; return true; }
    if (s.compare(pos, 4, "null") == 0) { pos += 4; val = "null"; return true; }
    if (pos < s.size() && (s[pos] == '-' || (s[pos] >= '0' && s[pos] <= '9'))) {
        if (s[pos] == '-') ++pos;                       // 允许负号，但后面必须跟数字
        if (pos >= s.size() || s[pos] < '0' || s[pos] > '9') return false;
        if (s[pos] == '0') ++pos;                       // 不允许十进制前导零
        else while (pos < s.size() && s[pos] >= '0' && s[pos] <= '9') ++pos;
        if (pos < s.size() && s[pos] == '.') {
            ++pos;
            if (pos >= s.size() || s[pos] < '0' || s[pos] > '9') return false;
            while (pos < s.size() && s[pos] >= '0' && s[pos] <= '9') ++pos;
        }
        if (pos < s.size() && (s[pos] == 'e' || s[pos] == 'E')) {
            ++pos;
            if (pos < s.size() && (s[pos] == '+' || s[pos] == '-')) ++pos;
            if (pos >= s.size() || s[pos] < '0' || s[pos] > '9') return false;
            while (pos < s.size() && s[pos] >= '0' && s[pos] <= '9') ++pos;
        }
        val = s.substr(start, pos - start);
        return true;
    }
    return false;
}
// parseFlatJsonObject：只接受顶层对象与标量字段；重复键、尾随内容与空文件一律拒绝。
bool parseFlatJsonObject(const std::string& s, std::map<std::string, std::string>& out) {
    size_t pos = 0;
    while (pos < s.size() && std::isspace(static_cast<unsigned char>(s[pos]))) ++pos;
    if (pos >= s.size() || s[pos] != '{') return false;
    ++pos;
    while (pos < s.size()) {
        while (pos < s.size() && std::isspace(static_cast<unsigned char>(s[pos]))) ++pos;
        if (pos < s.size() && s[pos] == '}') { ++pos; break; }
        std::string key, val;
        if (!parseJsonString(s, pos, key)) return false;
        if (out.count(key)) return false;  // 重复键按 E_JSON 拒绝
        while (pos < s.size() && std::isspace(static_cast<unsigned char>(s[pos]))) ++pos;
        if (pos >= s.size() || s[pos] != ':') return false;
        ++pos;
        while (pos < s.size() && std::isspace(static_cast<unsigned char>(s[pos]))) ++pos;
        if (!parseJsonScalar(s, pos, val)) return false;
        out[key] = val;
        while (pos < s.size() && std::isspace(static_cast<unsigned char>(s[pos]))) ++pos;
        if (pos < s.size() && s[pos] == ',') { ++pos; continue; }
        if (pos < s.size() && s[pos] == '}') { ++pos; break; }
        return false;
    }
    while (pos < s.size() && std::isspace(static_cast<unsigned char>(s[pos]))) ++pos;
    return pos == s.size() && !out.empty();
}
// readUtf8File：读取配置文件并检查 1 MiB 上限、UTF-8 BOM 与 NUL 字节（UTF-16 误传）。
// 输入：UTF-8 路径与是否显式指定；输出：文件内容；显式缺失抛 E_ARG，读取被拒抛 E_PERM。
bool readUtf8File(const std::string& path, std::string& text, bool explicitPath) {
    FILE* f = _wfopen(utf8ToWide(path).c_str(), L"rb");
    if (!f) {
        if (explicitPath) throw CardError(1, "E_ARG", "explicit config not found or unreadable");
        return false;  // 默认路径不存在时跳过文件层，继续环境变量与默认宏
    }
    if (fseek(f, 0, SEEK_END) != 0 || ftell(f) < 0) { fclose(f); throw CardError(4, "E_PERM", "config stat failed"); }
    long sz = ftell(f);
    rewind(f);
    if (sz > static_cast<long>(kMaxCfgBytes)) { fclose(f); throw CardError(3, "E_JSON", "config exceeds 1 MiB"); }
    text.resize(static_cast<size_t>(sz));
    size_t got = sz > 0 ? fread(&text[0], 1, static_cast<size_t>(sz), f) : 0;
    fclose(f);
    if (got != static_cast<size_t>(sz)) throw CardError(4, "E_PERM", "config read failed");
    if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
        static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF)
        throw CardError(3, "E_JSON", "UTF-8 BOM not allowed");
    if (text.find('\0') != std::string::npos) throw CardError(3, "E_JSON", "NUL byte / non-UTF-8 config");
    return true;
}
```
条件：见卡头前提；`--selftest` 也走本段参数与配置解析但不访问 SCM；`--probe` 必须带 `--snapshot-confirmed` 才进入第 12 段加载分支。
检测/噪声：本段只解析内存中的参数与本地配置文件，不启动子进程、不写注册表或服务项；`config.loaded` 只记录最终合并值摘要，不打印配置原文。

### 4. 四层配置合并与占位符约束校验

本段按 D02 第 3.2 节优先级「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏」合并六个占位符与运行时选项，并逐项校验格式：`service_name` 强制 `cskf-` 前缀、`driver_sys` 为不含 `..` 的盘符 `.sys` 绝对路径、`build_number` 为 4–6 位数字、`snapshot_name` 为 1–64 字符 `[A-Za-z0-9_.-]`、`log_level` 为合法枚举。未知 JSON 字段只记字段名，不记值。

```cpp
// PatchGuard与驱动兼容性探测.cpp 第 4/13 段：四层配置合并与占位符约束校验
// pickValue：按命令行 > 环境变量 > JSON 字段 > 当前值（编译期默认宏）取第一个有效值。
std::string pickValue(const std::map<std::string, std::string>& cli, const std::string& cliKey,
                      const char* envName, const std::map<std::string, std::string>& json,
                      const std::string& jsonKey, const std::string& fallback) {
    auto c = cli.find(cliKey);
    if (c != cli.end()) return c->second;
    const char* e = std::getenv(envName);
    if (e && *e) return e;
    auto j = json.find(jsonKey);
    if (j != json.end()) return j->second;
    return fallback;
}
// validServiceName：D02 2.7 约束并收紧为 cskf- 前缀，防止误操作既有系统或第三方服务。
bool validServiceName(const std::string& s) {
    if (s.size() < 6 || s.size() > 64 || s.compare(0, 5, "cskf-") != 0) return false;
    for (char c : s) if (!std::isalnum(static_cast<unsigned char>(c)) && c != '_' && c != '-') return false;
    return true;
}
// validDriverPath：要求盘符绝对路径、.sys 后缀、≤260 字符且不含引号、控制字符与 .. 段。
bool validDriverPath(const std::string& s) {
    if (s.size() < 7 || s.size() > 260) return false;
    if (!std::isalpha(static_cast<unsigned char>(s[0])) || s[1] != ':' || s[2] != '\\') return false;
    if (s.size() < 4 || asciiLower(s.substr(s.size() - 4)) != ".sys") return false;
    if (s.find("..") != std::string::npos || s.find('"') != std::string::npos) return false;
    for (unsigned char c : s) if (c < 0x20 || c == 0x7F) return false;
    return true;
}
// validBuildNumber / validSnapshotName：构建号 4–6 位数字；快照名 1–64 字符安全集合。
bool validBuildNumber(const std::string& s) {
    if (s.size() < 4 || s.size() > 6) return false;
    for (char c : s) if (c < '0' || c > '9') return false;
    return true;
}
bool validSnapshotName(const std::string& s) {
    if (s.empty() || s.size() > 64) return false;
    for (char c : s) if (!std::isalnum(static_cast<unsigned char>(c)) && c != '_' && c != '.' && c != '-') return false;
    return true;
}
// loadConfig：解析配置入口路径、合并四层取值并校验；失败按 E_ARG/E_JSON/E_VERIFY/E_PERM 抛出。
void loadConfig(Options& o, const std::map<std::string, std::string>& cli) {
    // 配置入口自身也遵循四层优先级，显式指定但不存在时直接退出 1
    const char* envCfg = std::getenv("CSKF_CONFIG");
    auto cliCfg = cli.find("--config");
    o.configPath = (cliCfg != cli.end()) ? cliCfg->second
                 : ((envCfg && *envCfg) ? envCfg : o.configPath);
    o.configExplicit = (cliCfg != cli.end()) || (envCfg && *envCfg != '\0');
    if (o.configExplicit) emitLog(2, "WARN", "config.explicit", 0, "explicit config entry selected");
    std::map<std::string, std::string> json;
    std::string content;
    if (readUtf8File(o.configPath, content, o.configExplicit)) {
        if (!parseFlatJsonObject(content, json))
            throw CardError(3, "E_JSON", "malformed JSON config: syntax, BOM, duplicate key or non-object");
        emitLog(0, "DEBUG", "config.json_loaded", 0, "flat JSON config parsed");
        // 未知字段仅按字段名记 WARN，不输出字段值，避免泄漏运行期注入内容
        for (const auto& kv : json) {
            static const char* kKnown[] = {"service_name", "driver_sys", "build_number", "snapshot_name", "log_level"};
            bool known = false;
            for (const char* k : kKnown) if (kv.first == k) { known = true; break; }
            if (!known) emitLog(2, "WARN", "config.unknown_field", 0,
                                (std::string("ignored field: ") + kv.first).c_str());
        }
    } else {
        emitLog(2, "WARN", "config.default_missing", 0, "default config absent; using env and macro defaults");
    }
    // 逐字段应用四层优先级；JSON 字段类型在本解析器中恒为字符串，故只需校验最终值。
    o.logLevel = pickValue(cli, "--log-level", "CSKF_LOG_LEVEL", json, "log_level", o.logLevel);
    o.serviceName = pickValue(cli, "--service-name", "CSKF_SERVICE_NAME", json, "service_name", o.serviceName);
    o.driverSys = pickValue(cli, "--driver-sys", "CSKF_DRIVER_SYS", json, "driver_sys", o.driverSys);
    o.buildNumber = pickValue(cli, "--build-number", "CSKF_BUILD_NUMBER", json, "build_number", o.buildNumber);
    o.snapshotName = pickValue(cli, "--snapshot-name", "CSKF_SNAPSHOT_NAME", json, "snapshot_name", o.snapshotName);
    o.pwshPath = pickValue(cli, "--pwsh-path", "CSKF_PWSH_PATH", json, "pwsh_path", o.pwshPath);
    auto t = cli.find("--timeout-ms");
    if (t != cli.end() && !parseDecimal(t->second, o.timeoutMs))
        throw CardError(1, "E_ARG", "invalid --timeout-ms");
    if (o.timeoutMs < 1000 || o.timeoutMs > 120000) throw CardError(1, "E_ARG", "--timeout-ms out of range");
    int lv = levelOf(o.logLevel.c_str());
    if (lv < 0) throw CardError(1, "E_ARG", "log_level not in DEBUG/INFO/WARN/ERROR");
    g_logLevel = lv;
    if (!validServiceName(o.serviceName)) throw CardError(1, "E_ARG", "service_name must start with cskf- and match [A-Za-z0-9_-]");
    if (!validDriverPath(o.driverSys)) throw CardError(1, "E_ARG", "driver_sys must be a safe absolute .sys path (<=260)");
    if (!validBuildNumber(o.buildNumber)) throw CardError(1, "E_ARG", "build_number must be 4-6 decimal digits");
    if (!validSnapshotName(o.snapshotName)) throw CardError(1, "E_ARG", "snapshot_name invalid");
    std::string mode = o.selftest ? "selftest" : (o.surveyOnly ? "survey-only" : "probe");
    emitLog(1, "INFO", "config.loaded", 0,
        (std::string("config loaded: mode=") + mode + " service=" + o.serviceName +
         " expected_build=" + o.buildNumber + " snapshot=" + o.snapshotName +
         " log_level=" + o.logLevel).c_str());
}
```
条件：见卡头前提；JSON 只允许扁平标量字段，不支持数组/嵌套对象；`pwsh_path` 为非占位符运行项（可由命令行/`CSKF_PWSH_PATH`/JSON 覆盖，不列入卡头占位符表）。
检测/噪声：本段仅读本地配置文件与环境变量；`config.explicit`/`config.default_missing`/`config.unknown_field` 为自产日志，不产生系统遥测，配置拒绝时不接触 SCM 与外部命令。

### 5. 动态 `ntdll!RtlGetVersion` 与预期构建号比对

本段定义 `RTL_OSVERSIONINFOW` 与 `RtlGetVersion` 函数指针类型，从 `ntdll.dll` 动态解析并调用（不链 `ntdll.lib`、不用已弃用的 `GetVersionEx`），取得 `dwMajorVersion`/`dwMinorVersion`/`dwBuildNumber`；随后按 `windowsFamily` 标注系统族并按 `<BUILD_NUMBER>` 做一致性比对，不符时返回 `3`（`E_VERSION`）供编排段记录 `version.mismatch` 而不中断只读采集。

```cpp
// PatchGuard与驱动兼容性探测.cpp 第 5/13 段：动态 ntdll!RtlGetVersion 与预期构建号比对
// RTL_OSVERSIONINFOW：与 Windows SDK 定义等价的只读版本查询结构，调用前需填 dwOSVersionInfoSize。
struct RtlOsVersionInfoW {
    ULONG dwOSVersionInfoSize;
    ULONG dwMajorVersion, dwMinorVersion, dwBuildNumber, dwPlatformId;
    WCHAR szCSDVersion[128];
};
using PFN_RTL_GET_VERSION = LONG (NTAPI*)(RtlOsVersionInfoW*);
// resolveRtlGetVersion：在当前进程 ntdll 映像中动态解析导出；失败抛 E_VERIFY，不链 ntdll.lib。
PFN_RTL_GET_VERSION resolveRtlGetVersion() {
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    if (!ntdll) throw CardError(3, "E_VERIFY", "ntdll.dll not present in current process");
    auto fn = reinterpret_cast<PFN_RTL_GET_VERSION>(GetProcAddress(ntdll, "RtlGetVersion"));
    if (!fn) throw CardError(3, "E_VERIFY", "ntdll!RtlGetVersion export not found");
    return fn;
}
// readNtdllVersion：填结构大小后调用 RtlGetVersion；返回 0 为 STATUS_SUCCESS，否则抛 E_VERIFY。
VersionInfo readNtdllVersion() {
    PFN_RTL_GET_VERSION fn = resolveRtlGetVersion();
    RtlOsVersionInfoW info{};
    info.dwOSVersionInfoSize = sizeof(info);
    LONG status = fn(&info);
    if (status != 0) throw CardError(3, "E_VERIFY", "RtlGetVersion returned nonzero NTSTATUS");
    return VersionInfo{info.dwMajorVersion, info.dwMinorVersion, info.dwBuildNumber};
}
// windowsFamily：Windows 10 与 11 的主/次版本同为 10.0，构建号 >=22000 通常对应 Windows 11。
std::string windowsFamily(const VersionInfo& v) {
    if (v.major == 10 && v.minor == 0) return v.build >= 22000 ? "Windows 11" : "Windows 10";
    if (v.major == 6 && v.minor == 3) return "Windows 8.1 (unsupported lab baseline)";
    return "other Windows build";
}
// compareExpectedBuild：与 <BUILD_NUMBER> 比对；一致返回 0，不一致返回 3 供 E_VERSION 判读。
int compareExpectedBuild(const VersionInfo& v, const std::string& expected) {
    return expected == std::to_string(v.build) ? 0 : 3;
}
```
条件：见卡头前提；本段只调用进程内 `ntdll!RtlGetVersion`，`--selftest` 也会执行该只读调用；不调用 `GetVersionEx`、不查 WMI、不访问注册表。
检测/噪声：无独立系统遥测；`version.rtl` 自产日志仅输出主/次/构建号与系统族，用于与 `version.cim` 及 `<BUILD_NUMBER>` 对齐。

### 6. 只读外部命令执行框架（`CreateProcessW` + 管道采集）

本段实现 UTF-16LE Base64 编码（供 PowerShell `-EncodedCommand`）、参数引用、`runCommandCapture`（固定可执行文件与参数数组，经 `CreateProcessW` 启动，隐藏窗口、重定向 stdout/stderr、非阻塞 `PeekNamedPipe` 轮询并带超时）及 `runPwsh` 包装。不经 `cmd.exe` 解释命令，输出超过 256 KiB 即截断，超时返回码 2 由调用方映射为 `E_TIMEOUT`。

```cpp
// PatchGuard与驱动兼容性探测.cpp 第 6/13 段：只读外部命令执行框架
// quoteArg：当参数含空白或引号时加双引号并转义内部引号，供 CreateProcessW 命令行使用。
std::wstring quoteArg(const std::wstring& a) {
    if (a.find_first_of(L" \t\"") == std::wstring::npos) return a;
    std::wstring out = L"\"";
    for (wchar_t c : a) { if (c == L'"') out += L"\\\""; out += c; }
    out += L"\"";
    return out;
}
// base64Utf16Le：把 UTF-16LE 字节流编为 Base64，满足 pwsh -EncodedCommand 的输入要求。
std::string base64Utf16Le(const std::wstring& script) {
    static const char* table = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    const unsigned char* bytes = reinterpret_cast<const unsigned char*>(script.c_str());
    size_t len = script.size() * sizeof(wchar_t);
    std::string out;
    for (size_t i = 0; i < len; i += 3) {
        unsigned b0 = bytes[i], b1 = (i + 1 < len) ? bytes[i + 1] : 0, b2 = (i + 2 < len) ? bytes[i + 2] : 0;
        out += table[b0 >> 2];
        out += table[((b0 & 3) << 4) | (b1 >> 4)];
        out += (i + 1 < len) ? table[((b1 & 15) << 2) | (b2 >> 6)] : '=';
        out += (i + 2 < len) ? table[b2 & 63] : '=';
    }
    return out;
}
// runCommandCapture：启动固定 exe 与参数并采集合并输出；返回 0=完成、1=启动失败、2=超时。
// 输入：exe、参数表、输出串、退出码与超时毫秒；失败时 exitCode 置 GetLastError 或 1460。
int runCommandCapture(const std::wstring& exe, const std::vector<std::wstring>& args,
                      std::string& output, DWORD& exitCode, DWORD timeoutMs) {
    output.clear();
    exitCode = 0;
    // 创建可继承写端的 stdout/stderr 管道；父进程只保留读端
    SECURITY_ATTRIBUTES sa{sizeof(sa), nullptr, TRUE};
    HANDLE outR = nullptr, outW = nullptr, errR = nullptr, errW = nullptr;
    if (!CreatePipe(&outR, &outW, &sa, 0) || !CreatePipe(&errR, &errW, &sa, 0)) {
        if (outR) CloseHandle(outR);
        if (outW) CloseHandle(outW);
        if (errR) CloseHandle(errR);
        if (errW) CloseHandle(errW);
        exitCode = GetLastError();
        return 1;
    }
    SetHandleInformation(outR, HANDLE_FLAG_INHERIT, 0);
    SetHandleInformation(errR, HANDLE_FLAG_INHERIT, 0);
    // 命令行由固定 exe 与已校验参数构成，不使用 shell 解释
    std::wstring cmd = quoteArg(exe);
    for (const auto& a : args) { cmd += L" "; cmd += quoteArg(a); }
    STARTUPINFOW si{};
    si.cb = sizeof(si);
    si.dwFlags = STARTF_USESTDHANDLES | STARTF_USESHOWWINDOW;
    si.hStdOutput = outW; si.hStdError = errW; si.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
    si.wShowWindow = SW_HIDE;
    PROCESS_INFORMATION pi{};
    BOOL ok = CreateProcessW(exe.c_str(), &cmd[0], nullptr, nullptr, TRUE,
                             CREATE_NO_WINDOW, nullptr, nullptr, &si, &pi);
    CloseHandle(outW); CloseHandle(errW);
    if (!ok) {
        exitCode = GetLastError();
        CloseHandle(outR); CloseHandle(errR);
        return 1;
    }
    // 非阻塞轮询两根管道，避免子进程写满 4 KiB 管道缓冲区时与等待进程互相死锁
    DWORD start = GetTickCount(), elapsed = 0;
    bool outOpen = true, errOpen = true, timedOut = false;
    while (elapsed < timeoutMs && (outOpen || errOpen)) {
        HANDLE hs[2] = {outR, errR};
        bool open[2] = {outOpen, errOpen};
        for (int i = 0; i < 2; ++i) {
            if (!open[i]) continue;
            DWORD avail = 0;
            if (!PeekNamedPipe(hs[i], nullptr, 0, nullptr, &avail, nullptr)) { open[i] = false; continue; }
            if (avail > 0) {
                char buf[8192];
                DWORD want = static_cast<DWORD>(std::min<size_t>(avail, sizeof(buf)));
                DWORD got = 0;
                if (ReadFile(hs[i], buf, want, &got, nullptr) && got > 0) {
                    if (output.size() + got <= kMaxCaptureBytes) output.append(buf, got);
                } else open[i] = false;
            }
        }
        outOpen = open[0]; errOpen = open[1];
        if (!outOpen && !errOpen && WaitForSingleObject(pi.hProcess, 0) == WAIT_OBJECT_0) break;
        WaitForSingleObject(pi.hProcess, 20);
        elapsed = GetTickCount() - start;
    }
    if (outOpen || errOpen) {
        // 超时才强杀本次自建子进程；不触碰其他进程
        if (WaitForSingleObject(pi.hProcess, 0) == WAIT_TIMEOUT) {
            TerminateProcess(pi.hProcess, 1);
            timedOut = true;
        }
    }
    if (!GetExitCodeProcess(pi.hProcess, &exitCode)) exitCode = GetLastError();
    CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
    CloseHandle(outR); CloseHandle(errR);
    return timedOut ? 2 : 0;
}
// runPwsh：把脚本文本编为 UTF-16LE Base64 后交给 PowerShell 7.4 执行；返回 runCommandCapture 状态。
int runPwsh(const std::string& pwshPath, const std::string& script,
            std::string& output, DWORD& exitCode, DWORD timeoutMs) {
    std::vector<std::wstring> args = {L"-NoProfile", L"-NonInteractive", L"-EncodedCommand",
                                      utf8ToWide(base64Utf16Le(utf8ToWide(script)))};
    return runCommandCapture(utf8ToWide(pwshPath), args, output, exitCode, timeoutMs);
}
```
条件：见卡头前提；PowerShell 7.4 需可由 `pwsh` 或 `--pwsh-path` 启动；本段启动的子进程均不访问网络、不修改系统状态。
检测/噪声：会观察到 `pwsh.exe`/`bcdedit.exe`/`sc.exe` 短生命周期子进程（Sysmon 1、Security 4688），命令行包含 `-EncodedCommand` 而非明文脚本；输出串仅用于内存解析，不整段写入日志。

### 7. CIM 版本/UBR 与 `bcdedit /enum {current}` 启动项采集

本段执行两类只读采集：`collectCimOs` 用 PowerShell 7.4 调 `Get-CimInstance Win32_OperatingSystem` 取 `BuildNumber`/`UBR` 与 `PSVersion`；`collectBcdEdit` 直接调用 `%SystemRoot%\System32\bcdedit.exe /enum {current}` 并按行首键名与同行 `Yes`/`No` 解析 `testsigning`、`nointegritychecks`（键不存在记 `NotSet`，不受描述文本本地化影响）。

```cpp
// PatchGuard与驱动兼容性探测.cpp 第 7/13 段：CIM 版本/UBR 与 bcdedit 启动项采集
// psQuote：PowerShell 单引号字面量转义（' → ''），防止路径中的引号改变脚本语义。
std::string psQuote(const std::string& s) {
    std::string out = "'";
    for (char c : s) { if (c == '\'') out += "''"; else out += c; }
    out += "'";
    return out;
}
// parseKeyValues：解析 Key=Value 文本行，键名小写化，供 CIM 与签名输出复用。
void parseKeyValues(const std::string& text, std::map<std::string, std::string>& kv) {
    size_t pos = 0;
    while (pos < text.size()) {
        size_t end = text.find('\n', pos);
        if (end == std::string::npos) end = text.size();
        std::string line = trimAscii(text.substr(pos, end - pos));
        pos = end + 1;
        size_t eq = line.find('=');
        if (eq == std::string::npos || eq == 0) continue;  // 跳过无关行，不中断解析
        kv[asciiLower(trimAscii(line.substr(0, eq)))] = trimAscii(line.substr(eq + 1));
    }
}
// collectCimOs：只读采集 Win32_OperatingSystem 的 BuildNumber/UBR；返回 runCommandCapture 状态。
int collectCimOs(const Options& o, SurveyInfo& s, std::string& err) {
    // 脚本只输出固定键名文本，Caption 折叠换行与竖线避免破坏解析
    std::string script =
        "$ErrorActionPreference='Stop'\n"
        "$os = Get-CimInstance -ClassName Win32_OperatingSystem\n"
        "\"PSVersion=\" + $PSVersionTable.PSVersion.ToString()\n"
        "\"BuildNumber=\" + $os.BuildNumber\n"
        "\"UBR=\" + $os.UBR\n"
        "\"Caption=\" + (([string]$os.Caption) -replace '[\\r\\n|]+',' ')\n";
    std::string output;
    DWORD exitCode = 0;
    int st = runPwsh(o.pwshPath, script, output, exitCode, kCmdTimeoutMs);
    if (st != 0) { err = (st == 2) ? "E_TIMEOUT: CIM query timed out" : "E_INTERNAL: CIM query failed"; return 2; }
    if (exitCode != 0) { err = "E_INTERNAL: CIM query nonzero exit"; return 1; }
    std::map<std::string, std::string> kv;
    parseKeyValues(output, kv);
    s.pwshVersion = kv.count("psversion") ? kv["psversion"] : "unknown";
    s.cimBuild = kv.count("buildnumber") ? kv["buildnumber"] : "";
    s.cimUbr = kv.count("ubr") ? kv["ubr"] : "";
    s.cimCaption = kv.count("caption") ? sanitizeMsgLine(kv["caption"], 80) : "";
    // BuildNumber 与 UBR 均须存在，否则无法构成精确补丁级别
    s.cimRc = (s.cimBuild.empty() || s.cimUbr.empty()) ? 3 : 0;
    if (s.cimRc != 0) err = "E_VERIFY: Win32_OperatingSystem BuildNumber/UBR missing";
    return 0;
}
// parseBcdFlag：在 bcdedit 文本中按行首键名定位，取键名之后出现的 Yes/No；未出现返回 NotSet。
std::string parseBcdFlag(const std::string& text, const std::string& key) {
    std::string lowKey = asciiLower(key);
    size_t pos = 0;
    while (pos < text.size()) {
        size_t end = text.find('\n', pos);
        if (end == std::string::npos) end = text.size();
        std::string line = asciiLower(trimAscii(text.substr(pos, end - pos)));
        pos = end + 1;
        if (line.compare(0, lowKey.size(), lowKey) != 0) continue;
        std::string rest = line.substr(lowKey.size());
        if (rest.find("yes") != std::string::npos) return "Yes";
        if (rest.find(" no") != std::string::npos || rest == "no") return "No";
        return "Present";
    }
    return "NotSet";
}
// collectBcdEdit：直接调用系统 bcdedit /enum {current}，只读解析两个启动开关。
int collectBcdEdit(const Options& o, SurveyInfo& s, std::string& err) {
    WCHAR sysdir[MAX_PATH]{};
    UINT n = GetSystemDirectoryW(sysdir, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) { err = "E_INTERNAL: GetSystemDirectoryW failed"; return 1; }
    std::wstring exe = std::wstring(sysdir, n) + L"\\bcdedit.exe";
    std::vector<std::wstring> args = {L"/enum", L"{current}"};
    std::string output;
    DWORD exitCode = 0;
    int st = runCommandCapture(exe, args, output, exitCode, kCmdTimeoutMs);
    if (st != 0) { err = (st == 2) ? "E_TIMEOUT: bcdedit timed out" : "E_INTERNAL: bcdedit launch failed"; return 2; }
    if (exitCode != 0) { err = "E_PERM: bcdedit denied or failed"; s.bcdRc = 4; return 1; }
    // 只解析英文键名与值，不依赖本地化描述；缺键表示未启用（NotSet）
    s.testsigning = parseBcdFlag(output, "testsigning");
    s.nointegritychecks = parseBcdFlag(output, "nointegritychecks");
    s.bcdRc = 0;
    return 0;
}
```
条件：见卡头前提；`bcdedit /enum {current}` 非管理员可能报拒绝访问（映射 `E_PERM`）；`bcdedit` 与 PowerShell 均为只读查询，不修改启动配置。
检测/噪声：`pwsh.exe` 与 `bcdedit.exe` 进程创建（Sysmon 1、Security 4688）；`version.cim`/`bcd.read` 日志仅输出构建号、UBR、PowerShell 版本与两个开关值，不含 Caption 全文或本地化描述。

### 8. `Get-AuthenticodeSignature` 驱动签名链采集与判读

本段用 PowerShell 7.4 对 `<DRIVER_SYS>` 执行 `Get-AuthenticodeSignature -LiteralPath`，输出 `Status`、`StatusMessage` 与 `SignerCertificate` 的 `Subject`/`Issuer`/`Thumbprint`/`NotAfter`。签名链非 `Valid` 时 `sigRc=3`（`E_VERIFY`）并记 `WARN`，但**不中止只读采集**，因为 `testsigning` 下自签证书仍可能允许加载；最终兼容性结论仍以加载结果为依据。

```cpp
// PatchGuard与驱动兼容性探测.cpp 第 8/13 段：Get-AuthenticodeSignature 签名链采集与判读
// collectSignature：只读校验 <DRIVER_SYS> 签名链；返回 runCommandCapture 状态并填 SurveyInfo 签名字段。
int collectSignature(const Options& o, SurveyInfo& s, std::string& err) {
    // -LiteralPath 配合 psQuote 防止路径通配符或引号被解释；StatusMessage 折叠空白并截断
    std::string script =
        "$ErrorActionPreference='Stop'\n"
        "$sig = Get-AuthenticodeSignature -LiteralPath " + psQuote(o.driverSys) + "\n"
        "\"Status=\" + [string]$sig.Status\n"
        "\"StatusMessage=\" + (([string]$sig.StatusMessage) -replace '[\\r\\n|]+',' ')\n"
        "$c = $sig.SignerCertificate\n"
        "if ($null -ne $c) {\n"
        "  \"SignerSubject=\" + (([string]$c.Subject) -replace '[\\r\\n|]+',' ')\n"
        "  \"SignerIssuer=\" + (([string]$c.Issuer) -replace '[\\r\\n|]+',' ')\n"
        "  \"SignerThumbprint=\" + [string]$c.Thumbprint\n"
        "  \"SignerNotAfter=\" + ([string]$c.NotAfter)\n"
        "}\n";
    std::string output;
    DWORD exitCode = 0;
    int st = runPwsh(o.pwshPath, script, output, exitCode, kCmdTimeoutMs);
    if (st != 0) { err = (st == 2) ? "E_TIMEOUT: signature query timed out" : "E_INTERNAL: signature query failed"; return 2; }
    if (exitCode != 0) { err = "E_VERIFY: Get-AuthenticodeSignature failed (path missing?)"; s.sigRc = 3; return 1; }
    std::map<std::string, std::string> kv;
    parseKeyValues(output, kv);
    s.sigStatus = kv.count("status") ? kv["status"] : "NotChecked";
    s.sigMessage = kv.count("statusmessage") ? sanitizeMsgLine(kv["statusmessage"], 96) : "";
    s.sigSubject = kv.count("signersubject") ? sanitizeMsgLine(kv["signersubject"], 96) : "";
    s.sigIssuer = kv.count("signerissuer") ? sanitizeMsgLine(kv["signerissuer"], 96) : "";
    s.sigThumbprint = kv.count("signerthumbprint") ? kv["signerthumbprint"] : "";
    s.sigNotAfter = kv.count("signernotafter") ? kv["signernotafter"] : "";
    // 自签教学证书未导入靶场信任根时常为 UnknownError/NotTrusted；仅记录为兼容性信号
    s.sigRc = (asciiLower(s.sigStatus) == "valid") ? 0 : 3;
    if (s.sigRc != 0) err = "E_VERIFY: signature chain not trusted in this VM";
    return 0;
}
```
条件：见卡头前提；`<DRIVER_SYS>` 须存在且为自备自签或靶场测试证书签名的教学驱动；本段只读文件与证书存储，不签名、不导入证书、不改信任根。
检测/噪声：`pwsh.exe` 进程创建与对 `<DRIVER_SYS>` 的读访问（Sysmon 1、Sysmon 11 视配置）；`signature.read` 日志只输出 `Status`、签名者主题与有效期，不输出私钥、指纹以外的敏感材料或 `StatusMessage` 全文。

### 9. Win32 错误码与 `NTSTATUS` 语义映射

本段把清单行要求的失败码集中映射为可读名称与 D02 分类：`577`/`1275` 归 `E_VERIFY(3)`，`1056`/`1073`/`1072` 归 `E_ARG(1)`，`5` 归 `E_PERM(4)`，其余归 `E_INTERNAL(2)`；并显式写出 `0xC0000428` 的正式宏名 `STATUS_INVALID_IMAGE_HASH` 与清单行标签 `STATUS_IMAGE_CERT_REVOKED(0xC0000603)` 的对应关系，供日志与检测侧对照。

```cpp
// PatchGuard与驱动兼容性探测.cpp 第 9/13 段：Win32 错误码与 NTSTATUS 语义映射
// describeWin32：把 SCM/StartServiceW/sc query 返回的 Win32 码转为稳定名称；未知码返回空串。
std::string describeWin32(DWORD code) {
    switch (code) {
        case 0: return "NO_ERROR";
        case 2: return "ERROR_FILE_NOT_FOUND";
        case 5: return "ERROR_ACCESS_DENIED";
        case 87: return "ERROR_INVALID_PARAMETER";
        case 577: return "ERROR_INVALID_IMAGE_HASH";
        case 1052: return "ERROR_INVALID_SERVICE_CONTROL";
        case 1056: return "ERROR_SERVICE_ALREADY_RUNNING";
        case 1060: return "ERROR_SERVICE_DOES_NOT_EXIST";
        case 1061: return "ERROR_SERVICE_CANNOT_ACCEPT_CTRL";
        case 1062: return "ERROR_SERVICE_NOT_ACTIVE";
        case 1066: return "ERROR_SERVICE_SPECIFIC_ERROR";
        case 1072: return "ERROR_SERVICE_MARKED_FOR_DELETE";
        case 1073: return "ERROR_SERVICE_EXISTS";
        case 1275: return "ERROR_DRIVER_BLOCKED";
        case 1460: return "ERROR_TIMEOUT";
        default: return "";
    }
}
// describeNtStatus：把 CI 相关 NTSTATUS 转为名称并标注清单行标签差异；0 表示 STATUS_SUCCESS。
std::string describeNtStatus(unsigned long status) {
    switch (status) {
        case 0x00000000UL: return "STATUS_SUCCESS";
        case 0xC000000DUL: return "STATUS_INVALID_PARAMETER";
        case 0xC0000001UL: return "STATUS_UNSUCCESSFUL";
        case 0xC0000061UL: return "STATUS_PRIVILEGE_NOT_HELD";
        // WDK ntstatus.h 中 0xC0000428 的正式名是 STATUS_INVALID_IMAGE_HASH（映射到 Win32 577）
        case 0xC0000428UL: return "STATUS_INVALID_IMAGE_HASH (handoff label STATUS_IMAGE_CERT_REVOKED)";
        case 0xC0000603UL: return "STATUS_IMAGE_CERT_REVOKED";
        default: return "UNKNOWN_NTSTATUS";
    }
}
// classifyLoadError：把加载阶段 Win32 码映射为 D02 退出码分类 0–4。
int classifyLoadError(DWORD code) {
    if (code == 0) return 0;
    if (code == 577 || code == 1275) return 3;                    // 签名哈希/阻止列表 → E_VERIFY
    if (code == 1056 || code == 1073 || code == 1072 || code == 87) return 1;  // 参数或服务冲突 → E_ARG
    if (code == 5) return 4;                                      // 权限不足 → E_PERM
    return 2;                                                     // 其他/超时/内部 → E_INTERNAL/E_TIMEOUT
}
// shortCodeOf：D02 退出码分类到短码字符串的统一映射，供阶段日志与 fatal 复用。
const char* shortCodeOf(int rc) {
    switch (rc) {
        case 0: return "E_OK";
        case 1: return "E_ARG";
        case 3: return "E_VERIFY";
        case 4: return "E_PERM";
        default: return "E_INTERNAL";
    }
}
```
条件：见卡头前提；本段为纯内存映射表，不产生任何系统行为；`0xC0000428`/`0xC0000603` 的判定按实际 WDK `ntstatus.h` 口径记录，并在日志中保留清单行标签。
检测/噪声：无独立行为，随主流程（加载失败、自检断言）触发；映射结果只写入 `err` 字段，不含真实主机或驱动哈希以外的敏感信息。

### 10. SCM 自建驱动服务加载与 `sc query` 退出码复核

本段是整卡唯一改变本机服务状态的职责段，且只针对 `<SERVICE_NAME>`（`cskf-` 前缀）与 `<DRIVER_SYS>`：`openScm` 仅申请最小权限，`installDriverService` 以 `SERVICE_KERNEL_DRIVER`/`SERVICE_DEMAND_START`/`SERVICE_ERROR_NORMAL` 创建服务（遇 1073 拒绝覆盖），`startAndQueryService` 读 `StartServiceW` 同步返回码并轮询 `QueryServiceStatusEx` 的 `dwWin32ExitCode`/`dwServiceSpecificExitCode`，`parseScQueryText`/`queryServiceViaSc` 解析 `sc.exe query` 的 `WIN32_EXIT_CODE` 与 `STATE`，`stopAndDeleteService` 停止并删除自建服务（1060/1062 视为幂等）。

```cpp
// PatchGuard与驱动兼容性探测.cpp 第 10/13 段：SCM 自建驱动服务加载与 sc query 复核
// openScm：只请求 SC_MANAGER_CONNECT|SC_MANAGER_CREATE_SERVICE；失败写 err 并返回 nullptr。
SC_HANDLE openScm(DWORD& err) {
    SC_HANDLE h = OpenSCManagerW(nullptr, nullptr, SC_MANAGER_CONNECT | SC_MANAGER_CREATE_SERVICE);
    if (!h) err = GetLastError();
    return h;
}
// installDriverService：创建按需内核驱动服务；已存在(1073)绝不覆盖既有服务项。
SC_HANDLE installDriverService(SC_HANDLE scm, const Options& o, DWORD& err) {
    SC_HANDLE h = CreateServiceW(scm, utf8ToWide(o.serviceName).c_str(), nullptr,
        SERVICE_START | SERVICE_STOP | SERVICE_QUERY_STATUS | DELETE,
        SERVICE_KERNEL_DRIVER, SERVICE_DEMAND_START, SERVICE_ERROR_NORMAL,
        utf8ToWide(o.driverSys).c_str(), nullptr, nullptr, nullptr, nullptr, nullptr);
    if (!h) err = GetLastError();
    return h;
}
// startAndQueryService：StartServiceW + 轮询 SERVICE_STATUS_PROCESS；返回 D02 分类码并填 LoadInfo。
int startAndQueryService(SC_HANDLE hSvc, const Options& o, LoadInfo& info) {
    if (!StartServiceW(hSvc, 0, nullptr)) {
        info.startError = GetLastError();
        info.errorName = describeWin32(info.startError);
        return classifyLoadError(info.startError);
    }
    // StartServiceW 非零只是受理；必须轮询到 RUNNING 或 STOPPED 才能读取真实退出码
    DWORD start = GetTickCount();
    while (GetTickCount() - start <= o.timeoutMs) {
        SERVICE_STATUS_PROCESS st{};
        DWORD need = 0;
        if (!QueryServiceStatusEx(hSvc, SC_STATUS_PROCESS_INFO,
                                  reinterpret_cast<LPBYTE>(&st), sizeof(st), &need)) {
            info.startError = GetLastError();
            return classifyLoadError(info.startError);
        }
        if (st.dwCurrentState == SERVICE_RUNNING) { info.running = true; return 0; }
        if (st.dwCurrentState == SERVICE_STOPPED) {
            info.win32ExitCode = st.dwWin32ExitCode;
            info.serviceExitCode = st.dwServiceSpecificExitCode;
            info.startError = (st.dwWin32ExitCode == ERROR_SERVICE_SPECIFIC_ERROR)
                              ? st.dwServiceSpecificExitCode : st.dwWin32ExitCode;
            info.errorName = describeWin32(info.startError);
            return classifyLoadError(info.startError);
        }
        Sleep(100);  // START_PENDING 期间避免忙等
    }
    info.startError = ERROR_TIMEOUT;
    return 2;  // E_TIMEOUT
}
// parseScQueryText：从 sc.exe query 文本解析 STATE 与 WIN32_EXIT_CODE；纯内存函数便于自检。
void parseScQueryText(const std::string& text, LoadInfo& info) {
    size_t pos = 0;
    while (pos < text.size()) {
        size_t end = text.find('\n', pos);
        if (end == std::string::npos) end = text.size();
        std::string line = trimAscii(text.substr(pos, end - pos));
        pos = end + 1;
        std::string up = asciiLower(line);
        if (up.find("state") != std::string::npos) {
            if (up.find("running") != std::string::npos) info.scState = "RUNNING";
            else if (up.find("stopped") != std::string::npos) info.scState = "STOPPED";
            else if (up.find("pending") != std::string::npos) info.scState = "PENDING";
        }
        size_t col = up.find("win32_exit_code");
        if (col != std::string::npos) {
            size_t colon = line.find(':', col);
            if (colon != std::string::npos) {
                size_t d = colon + 1;
                while (d < line.size() && std::isspace(static_cast<unsigned char>(line[d]))) ++d;
                size_t e = d;
                while (e < line.size() && std::isdigit(static_cast<unsigned char>(line[e]))) ++e;
                if (e > d) {
                    parseDecimal(line.substr(d, e - d), info.scExitCode);
                    info.scExitText = describeWin32(info.scExitCode);
                }
            }
        }
    }
}
// queryServiceViaSc：调用 sc.exe query <SERVICE_NAME> 复核 WIN32_EXIT_CODE；返回 runCommandCapture 状态。
int queryServiceViaSc(const Options& o, LoadInfo& info, std::string& err) {
    WCHAR sysdir[MAX_PATH]{};
    UINT n = GetSystemDirectoryW(sysdir, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) { err = "E_INTERNAL: GetSystemDirectoryW failed"; return 1; }
    std::wstring exe = std::wstring(sysdir, n) + L"\\sc.exe";
    std::vector<std::wstring> args = {L"query", utf8ToWide(o.serviceName)};
    std::string output;
    DWORD exitCode = 0;
    int st = runCommandCapture(exe, args, output, exitCode, kCmdTimeoutMs);
    if (st != 0) { err = (st == 2) ? "E_TIMEOUT: sc query timed out" : "E_INTERNAL: sc query launch failed"; return 2; }
    parseScQueryText(output, info);
    return 0;
}
// stopAndDeleteService：只停止并删除本卡自建服务；1060/1062 视为幂等，仍运行则拒绝删除。
int stopAndDeleteService(const Options& o, std::string& err) {
    DWORD scErr = 0;
    SC_HANDLE scm = openScm(scErr);
    if (!scm) { err = "E_PERM/E_INTERNAL: OpenSCManagerW failed"; return (scErr == 5) ? 4 : 2; }
    SC_HANDLE svc = OpenServiceW(scm, utf8ToWide(o.serviceName).c_str(),
                                 SERVICE_STOP | SERVICE_QUERY_STATUS | DELETE);
    if (!svc) {
        DWORD e = GetLastError();
        CloseServiceHandle(scm);
        if (e == ERROR_SERVICE_DOES_NOT_EXIST) return 0;  // 未创建或已删除，幂等
        err = "E_INTERNAL: OpenServiceW failed for cleanup";
        return (e == 5) ? 4 : 2;
    }
    SERVICE_STATUS st{};
    if (!ControlService(svc, SERVICE_CONTROL_STOP, &st)) {
        DWORD e = GetLastError();
        if (e != ERROR_SERVICE_NOT_ACTIVE && e != ERROR_SERVICE_CANNOT_ACCEPT_CTRL) {
            CloseServiceHandle(svc); CloseServiceHandle(scm);
            err = "E_INTERNAL: ControlService STOP failed";
            return (e == 5) ? 4 : 2;
        }
    }
    // 等待 STOPPED 才 DeleteService，避免对仍在运行的内核驱动留下悬空服务项
    DWORD start = GetTickCount();
    bool stopped = false;
    while (GetTickCount() - start <= o.timeoutMs) {
        SERVICE_STATUS_PROCESS sp{}; DWORD need = 0;
        if (!QueryServiceStatusEx(svc, SC_STATUS_PROCESS_INFO, reinterpret_cast<LPBYTE>(&sp), sizeof(sp), &need)) break;
        if (sp.dwCurrentState == SERVICE_STOPPED) { stopped = true; break; }
        Sleep(100);
    }
    int rc = 0;
    if (!stopped) { err = "E_TIMEOUT: service did not reach STOPPED; DeleteService skipped"; rc = 2; }
    else if (!DeleteService(svc)) { err = "E_INTERNAL: DeleteService failed"; rc = 2; }
    CloseServiceHandle(svc); CloseServiceHandle(scm);
    return rc;
}
```
条件：见卡头前提；仅 `--probe --snapshot-confirmed` 调用本段；`--survey-only` 与 `--selftest` 绝不进入。`CreateServiceW` 遇 1073 不覆盖既有服务；删除前须确认服务已 `STOPPED`，失败时保留服务项交由 `<SNAPSHOT_NAME>` 回滚。
检测/噪声：Sysmon 13（`Services\<SERVICE_NAME>` 的 `ImagePath`/`Start`/`Type` 写入）、System 7045（服务安装）、Sysmon 6（驱动加载）、System 7036/7000/7026；`service.created`/`service.running`/`service.start_failed`/`service.sc_query`/`service.cleaned` 只记 API 名、服务名与数值返回码，不写驱动二进制内容。

### 11. System 7000/7026/7045 与 `0x109` 崩溃记录只读采集

本段用 PowerShell 7.4 调 `Get-WinEvent` 只读查询最近 30 分钟 System 日志的 7000（服务启动失败）、7026（引导启动驱动失败）、7045（服务安装）与 1001（BugCheck），输出经折叠截断的 `EVT|<Id>|<Provider>|<message>` 行；C++ 侧只统计计数并检查 1001 消息是否含 `0x109`/`0x00000109` 与 `CRITICAL_STRUCTURE_CORRUPTION`，不保存原始消息全文，避免把主机名写入日志。

```cpp
// PatchGuard与驱动兼容性探测.cpp 第 11/13 段：System 7000/7026/7045 与 0x109 只读采集
// collectSystemEvents：只读检索 System 日志并统计计数与 0x109 标志；返回 runCommandCapture 状态。
int collectSystemEvents(const Options& o, EventInfo& e, std::string& err) {
    // -MaxEvents 200 限制读取量；StartTime 用本机当前时间回溯 30 分钟，不导出 EVTX
    std::string script =
        "$ErrorActionPreference='Stop'\n"
        "$since = (Get-Date).AddMinutes(-30)\n"
        "$ev = Get-WinEvent -FilterHashtable @{LogName='System'; Id=7000,7026,7045,1001; StartTime=$since} -MaxEvents 200\n"
        "foreach ($x in $ev) {\n"
        "  \"EVT|\" + $x.Id + \"|\" + $x.ProviderName + \"|\" + (([string]$x.Message) -replace '[\\r\\n|]+',' ')\n"
        "}\n";
    std::string output;
    DWORD exitCode = 0;
    int st = runPwsh(o.pwshPath, script, output, exitCode, kCmdTimeoutMs);
    if (st != 0) { err = (st == 2) ? "E_TIMEOUT: Get-WinEvent timed out" : "E_INTERNAL: Get-WinEvent launch failed"; return 2; }
    if (exitCode != 0) { err = "E_INTERNAL: Get-WinEvent failed (audit/access policy?)"; return 1; }
    // 逐行按竖线分割；只统计计数与关键词，不回显含机器名的原始消息
    size_t pos = 0;
    while (pos < output.size()) {
        size_t end = output.find('\n', pos);
        if (end == std::string::npos) end = output.size();
        std::string line = trimAscii(output.substr(pos, end - pos));
        pos = end + 1;
        if (line.compare(0, 4, "EVT|") != 0) continue;
        size_t p1 = line.find('|', 4);
        if (p1 == std::string::npos) continue;
        DWORD id = 0;
        if (!parseDecimal(line.substr(4, p1 - 4), id)) continue;
        if (id == 7000) ++e.count7000;
        else if (id == 7026) ++e.count7026;
        else if (id == 7045) ++e.count7045;
        else if (id == 1001) {
            ++e.count1001;
            std::string low = asciiLower(line.substr(p1));
            // PatchGuard 触发常延迟为 0x109 CRITICAL_STRUCTURE_CORRUPTION；窗口内未见不等于永不触发
            if ((low.find("0x109") != std::string::npos || low.find("0x00000109") != std::string::npos) &&
                low.find("critical_structure_corruption") != std::string::npos)
                ++e.bugcheck109;
        }
    }
    return 0;
}
```
条件：见卡头前提；System 日志可读取且未被清除；窗口为采集前 30 分钟，0x109 可能延迟落盘，故本段只作兼容性记录，不作为「永不触发」的证明。
检测/噪声：`pwsh.exe` 进程创建与安全日志事件读取访问（若开启对象访问审计）；`events.read` 只输出 7000/7026/7045/1001 与 bugcheck109 计数，不写原始事件文本或主机名。

### 12. 探测编排、快照确认门禁与模式分流

本段提供 `runSurvey`（版本、CIM、启动项、签名四项只读采集并汇总 `E_VERSION`/`E_VERIFY` 信号）与 `runProbe`（先核 `--snapshot-confirmed`，再采集、仅对自建服务执行 SCM 加载与 `sc query` 复核、只读查 System 事件、最后停止删除自建服务）。`--survey-only` 只调用 `runSurvey`，退出码反映只读采集是否完成；`--probe` 返回版本、签名、加载与事件中的最差分类码 0–4。

```cpp
// PatchGuard与驱动兼容性探测.cpp 第 12/13 段：探测编排、快照确认门禁与模式分流
// runSurvey：依次采集 RtlGetVersion、CIM、bcdedit 与签名；worstRc 汇总兼容性信号，返回是否成功执行。
bool runSurvey(const Options& o, SurveyInfo& s, int& worstRc, std::string& err) {
    // RtlGetVersion 不受应用清单影响，作为版本判读的第一来源
    s.rtlVersion = readNtdllVersion();
    emitLog(1, "INFO", "version.rtl", 0,
        (std::string("RtlGetVersion major=") + std::to_string(s.rtlVersion.major) +
         " minor=" + std::to_string(s.rtlVersion.minor) +
         " build=" + std::to_string(s.rtlVersion.build) +
         " family=" + windowsFamily(s.rtlVersion)).c_str());
    int cmp = compareExpectedBuild(s.rtlVersion, o.buildNumber);
    if (cmp != 0) {
        worstRc = std::max(worstRc, cmp);
        emitLog(2, "WARN", "version.mismatch", cmp,
            (std::string("expected_build=") + o.buildNumber +
             " rtl_build=" + std::to_string(s.rtlVersion.build)).c_str(),
            "E_VERSION: expected <BUILD_NUMBER> differs from RtlGetVersion build");
    }
    std::string stepErr;
    if (collectCimOs(o, s, stepErr) == 0) {
        int rc = s.cimRc;
        worstRc = std::max(worstRc, rc);
        emitLog(rc ? 2 : 1, rc ? "WARN" : "INFO", "version.cim", rc,
            (std::string("Win32_OperatingSystem BuildNumber=") + s.cimBuild +
             " UBR=" + s.cimUbr + " PSVersion=" + s.pwshVersion).c_str(),
            rc ? stepErr.c_str() : nullptr);
        // CIM 构建号与 ntdll 构建号不一致时追加告警，提示 WMI 提供程序或镜像状态异常
        if (rc == 0 && s.cimBuild != std::to_string(s.rtlVersion.build)) {
            worstRc = std::max(worstRc, 3);
            emitLog(2, "WARN", "version.mismatch", 3,
                "CIM BuildNumber differs from RtlGetVersion dwBuildNumber",
                "E_VERSION: CIM and ntdll build numbers disagree");
        }
    } else { emitLog(3, "ERROR", "version.cim", 2, "CIM collection failed", stepErr.c_str()); worstRc = std::max(worstRc, 2); }
    if (collectBcdEdit(o, s, stepErr) == 0) {
        emitLog(1, "INFO", "bcd.read", s.bcdRc,
            (std::string("bcdedit {current}: testsigning=") + s.testsigning +
             " nointegritychecks=" + s.nointegritychecks).c_str());
    } else {
        int rc = (s.bcdRc == 4) ? 4 : 2;
        worstRc = std::max(worstRc, rc);
        emitLog(3, "ERROR", "bcd.read", rc, "bcdedit collection failed", stepErr.c_str());
    }
    if (collectSignature(o, s, stepErr) == 0) {
        worstRc = std::max(worstRc, s.sigRc);
        emitLog(s.sigRc ? 2 : 1, s.sigRc ? "WARN" : "INFO", "signature.read", s.sigRc,
            (std::string("Get-AuthenticodeSignature Status=") + s.sigStatus +
             " signer=" + s.sigSubject).c_str(),
            s.sigRc ? stepErr.c_str() : nullptr);
    } else {
        // 采集命令本身失败（如路径不存在）与签名链不受信任都归 E_VERIFY
        worstRc = std::max(worstRc, 3);
        emitLog(3, "ERROR", "signature.read", 3, "signature collection failed", stepErr.c_str());
    }
    err = stepErr;
    return true;
}
// runProbe：快照门禁 → 只读采集 → SCM 加载自备驱动 → System 事件 → 清理自建服务。
// 输入：Options&；输出：最差 D02 分类码 0–4（不抛异常，便于完整采集与清理后统一返回）。
int runProbe(const Options& o) {
    if (!o.snapshotConfirmed)
        throw CardError(1, "E_ARG", "--probe requires --snapshot-confirmed after <SNAPSHOT_NAME> snapshot");
    SurveyInfo s;
    EventInfo ev;
    LoadInfo li;
    int worst = 0;
    std::string err;
    runSurvey(o, s, worst, err);
    // 只操作自建服务：先开 SCM，再 CreateServiceW，遇 1073 不覆盖
    DWORD apiErr = 0;
    SC_HANDLE scm = openScm(apiErr);
    if (!scm) {
        int rc = (apiErr == 5) ? 4 : 2;
        emitLog(3, "ERROR", "scm.open_failed", rc, "OpenSCManagerW failed",
                (std::string("E_PERM/E_INTERNAL: Win32 ") + std::to_string(apiErr)).c_str());
        return std::max(worst, rc);
    }
    SC_HANDLE svc = installDriverService(scm, o, apiErr);
    if (svc) {
        li.created = true;
        emitLog(1, "INFO", "service.created", 0, "self-created kernel driver service ready");
        int loadRc = startAndQueryService(svc, o, li);
        std::string eStr = "E_" + std::string(loadRc == 0 ? "OK" : (loadRc == 1 ? "ARG" : (loadRc == 3 ? "VERIFY" : "INTERNAL")));
        if (!li.errorName.empty()) eStr += ": Win32 " + std::to_string(li.startError) + " " + li.errorName;
        if (li.startError == 577)
            eStr += " (NTSTATUS 0xC0000428 STATUS_INVALID_IMAGE_HASH; handoff label STATUS_IMAGE_CERT_REVOKED)";
        emitLog(loadRc ? 3 : 1, loadRc ? "ERROR" : "INFO",
                loadRc ? "service.start_failed" : "service.running", loadRc,
                (std::string("StartServiceW/QueryServiceStatusEx: win32=") + std::to_string(li.startError)).c_str(),
                loadRc ? eStr.c_str() : nullptr);
        worst = std::max(worst, loadRc);
        CloseHandle(svc);  // 先关闭建服句柄，减少 1072 标记删除残留
    } else {
        int rc = classifyLoadError(apiErr);
        emitLog(3, "ERROR", "service.create_failed", rc,
            (std::string("CreateServiceW failed: win32=") + std::to_string(apiErr)).c_str(),
            (std::string(shortCodeOf(rc)) + ": " + describeWin32(apiErr)).c_str());
        worst = std::max(worst, rc);
    }
    CloseHandle(scm);
    // sc query 复核 WIN32_EXIT_CODE，与 StartServiceW 返回码交叉验证
    std::string qErr;
    if (queryServiceViaSc(o, li, qErr) == 0)
        emitLog(1, "INFO", "service.sc_query", 0,
            (std::string("sc query: STATE=") + li.scState +
             " WIN32_EXIT_CODE=" + std::to_string(li.scExitCode) +
             " " + li.scExitText).c_str());
    else emitLog(3, "ERROR", "service.sc_query", 2, "sc query failed", qErr.c_str());
    // 只读 System 事件与延迟 0x109 兼容性记录
    std::string evErr;
    if (collectSystemEvents(o, ev, evErr) == 0) {
        emitLog(1, "INFO", "events.read", ev.bugcheck109 ? 3 : 0,
            (std::string("System events: 7000=") + std::to_string(ev.count7000) +
             " 7026=" + std::to_string(ev.count7026) +
             " 7045=" + std::to_string(ev.count7045) +
             " bugcheck1001=" + std::to_string(ev.count1001) +
             " bugcheck109=" + std::to_string(ev.bugcheck109)).c_str(),
            ev.bugcheck109 ? "E_VERIFY: 0x109 CRITICAL_STRUCTURE_CORRUPTION observed; restore snapshot" : nullptr);
        if (ev.bugcheck109) worst = std::max(worst, 3);
    } else { emitLog(3, "ERROR", "events.read", 2, "System event collection failed", evErr.c_str()); worst = std::max(worst, 2); }
    // 无论加载成败都执行清理；仅删除本卡自建服务，异常状态交由 <SNAPSHOT_NAME> 回滚
    std::string cleanErr;
    int cleanRc = stopAndDeleteService(o, cleanErr);
    emitLog(cleanRc ? 3 : 1, cleanRc ? "ERROR" : "INFO", "service.cleaned", cleanRc,
        (std::string("self-created service cleanup: rc=") + std::to_string(cleanRc)).c_str(),
        cleanRc ? cleanErr.c_str() : nullptr);
    worst = std::max(worst, cleanRc);
    emitLog(worst ? 2 : 1, worst ? "WARN" : "INFO", "probe.done", worst,
        (std::string("compatibility probe finished: worst_rc=") + std::to_string(worst) +
         " snapshot=" + o.snapshotName).c_str());
    return worst;
}
```
条件：见卡头前提；`--probe` 必须带 `--snapshot-confirmed`，且仅对 `cskf-` 前缀自建服务调用 SCM；`--survey-only` 只调用 `runSurvey`，不创建服务、不调用 `stopAndDeleteService`。
检测/噪声：`--probe` 产生 Sysmon 13/6、System 7045/7036/7000/7026 与可能的 1001 记录；`runSurvey` 的只读命令仅产生 `pwsh.exe`/`bcdedit.exe` 短生命周期进程；日志汇总各阶段分类码，不回显事件原文。

### 13. 离线自检 `--selftest` 与 `main` 异常兜底

`runSelftest` 仅做四层配置合并、动态 `ntdll!RtlGetVersion` 调用与内存固定文本解析/错误码表断言（bcdedit、`Key=Value`、`sc query`、`EVT|` 行与 577/1275/1056/`0xC0000428` 映射），**不启动外部命令、不访问 SCM、不加载驱动**；`run` 按模式分流，`wmain` 统一捕获 `CardError`、标准异常与未知异常并写 `fatal` 日志返回 D02 退出码 0–4。

```cpp
// PatchGuard与驱动兼容性探测.cpp 第 13/13 段：离线自检与 main 异常兜底
// runSelftest：纯内存断言，验证配置合并、RtlGetVersion 与解析/映射表；失败抛 CardError(3,"E_VERIFY")。
void runSelftest(const Options& o) {
    emitLog(1, "INFO", "selftest.begin", 0, "offline self-check started (no subprocess, no SCM, no driver load)");
    // 断言动态 ntdll 导出与实际版本号可读，不用 GetVersionEx
    VersionInfo v = readNtdllVersion();
    if (v.major == 0 || v.build == 0) throw CardError(3, "E_VERIFY", "RtlGetVersion returned empty version");
    // 断言构建号比对：与当前构建一致应为 0，人为构造的非法值应为 3
    if (compareExpectedBuild(v, std::to_string(v.build)) != 0)
        throw CardError(3, "E_VERIFY", "compareExpectedBuild positive case failed");
    if (compareExpectedBuild(v, "0000") != 3)
        throw CardError(3, "E_VERIFY", "compareExpectedBuild mismatch case failed");
    // 固定文本夹具：仅检验解析逻辑，不代表任何真实主机输出
    std::string bcdFixture = "Windows Boot Manager\n"
        "identifier              {current}\n"
        "testsigning             Yes\n"
        "nointegritychecks       No\n";
    if (parseBcdFlag(bcdFixture, "testsigning") != "Yes" ||
        parseBcdFlag(bcdFixture, "nointegritychecks") != "No" ||
        parseBcdFlag(bcdFixture, "vsmlaunchtype") != "NotSet")
        throw CardError(3, "E_VERIFY", "bcdedit flag parser fixture failed");
    std::map<std::string, std::string> kv;
    parseKeyValues("PSVersion=7.4.0\nBuildNumber=22631\nUBR=1234\n", kv);
    if (kv["buildnumber"] != "22631" || kv["ubr"] != "1234")
        throw CardError(3, "E_VERIFY", "key=value parser fixture failed");
    LoadInfo li;
    parseScQueryText("STATE              : 1  STOPPED\nWIN32_EXIT_CODE    : 577  (0x241)\n", li);
    if (li.scState != "STOPPED" || li.scExitCode != 577)
        throw CardError(3, "E_VERIFY", "sc query parser fixture failed");
    // 断言清单行关键错误码映射与 0xC0000428 名称口径
    if (describeWin32(577).find("ERROR_INVALID_IMAGE_HASH") == std::string::npos ||
        describeWin32(1275) != "ERROR_DRIVER_BLOCKED" ||
        describeWin32(1056) != "ERROR_SERVICE_ALREADY_RUNNING" ||
        describeNtStatus(0xC0000428UL).find("STATUS_INVALID_IMAGE_HASH") == std::string::npos ||
        describeNtStatus(0xC0000603UL) != "STATUS_IMAGE_CERT_REVOKED" ||
        classifyLoadError(577) != 3 || classifyLoadError(1275) != 3 ||
        classifyLoadError(1056) != 1 || classifyLoadError(5) != 4)
        throw CardError(3, "E_VERIFY", "error code mapping fixture failed");
    (void)o;
    std::printf("selftest ok: rtl=%u.%u.%u expected_build=%s no_subprocess=1 no_scm=1\n",
                static_cast<unsigned>(v.major), static_cast<unsigned>(v.minor),
                static_cast<unsigned>(v.build), o.buildNumber.c_str());
    emitLog(1, "INFO", "selftest.ok", 0, "offline self-check passed (no subprocess, no SCM, no driver load)");
}
// run：按模式分派；--help 只打印用法，--selftest/--survey-only/--probe 共用配置与日志初始化。
int run(int argc, wchar_t** argv) {
    Options o;
    std::map<std::string, std::string> cli;
    parseArgs(argc, argv, o, cli);
    if (cli.count("--help")) {
        std::printf("usage: PatchGuard与驱动兼容性探测.exe [--selftest | --survey-only | --probe --snapshot-confirmed]\n"
                    "  [--config <path>] [--service-name <cskf-...>] [--driver-sys <abs .sys>]\n"
                    "  [--build-number <digits>] [--snapshot-name <name>] [--log-level <level>]\n"
                    "  [--timeout-ms <ms>] [--pwsh-path <path>]\n");
        return 0;
    }
    loadConfig(o, cli);
    if (o.selftest) { runSelftest(o); return 0; }
    if (o.surveyOnly) {
        SurveyInfo s;
        int worst = 0;
        std::string err;
        runSurvey(o, s, worst, err);
        emitLog(worst ? 2 : 1, worst ? "WARN" : "INFO", "survey.done", worst,
            (std::string("read-only survey finished: worst_rc=") + std::to_string(worst)).c_str());
        return 0;  // 只读采集完成即退出 0，兼容性信号见各事件 rc
    }
    return runProbe(o);
}
}  // namespace
// wmain：宽字符入口，处理中文路径；分层捕获受控异常、标准异常与未知异常，统一写 fatal 日志。
int wmain(int argc, wchar_t** argv) {
    try { return run(argc, argv); }
    catch (const CardError& e) {
        emitLog(3, "ERROR", "fatal", e.code, "aborted",
                (std::string(e.shortCode) + ": " + e.detail).c_str());
        return e.code;
    } catch (const std::exception& e) {
        emitLog(3, "ERROR", "fatal", 2, "aborted: unexpected standard exception", e.what());
        return 2;
    } catch (...) {
        emitLog(3, "ERROR", "fatal", 2, "aborted: unknown exception");
        return 2;
    }
}
```
条件：见卡头前提；`--selftest` 不启动任何子进程、不访问 SCM、不加载驱动；`--survey-only` 只读；仅 `--probe --snapshot-confirmed` 触发自建服务加载与清理。`wmain` 使用宽字符参数以正确处理中文路径。
检测/噪声：`--selftest` 只写 `stdout` 摘要与 `stderr` 自产 JSON Lines；`fatal` 按 `CardError` 的退出码与短码输出，不泄漏异常堆栈、私钥或真实主机信息。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不解析配置、不运行外部命令 | 0 | `E_OK` |
| `--selftest` | 合并配置、调用 `ntdll!RtlGetVersion`、跑内存夹具解析与错误码映射断言；不启子进程、不访问 SCM | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| `--survey-only` | 只读采集版本/UBR、`testsigning`/`nointegritychecks`、签名状态与 System 事件；不创建服务 | 0 | `E_OK`（采集完成；单条事件 `rc` 表达兼容性信号） |
| `--probe --snapshot-confirmed` 且驱动干净可加载 | `StartServiceW` 受理、`QueryServiceStatusEx` 到 `SERVICE_RUNNING`、`sc query` 复核、System 事件统计、停止并删除自建服务 | 0 | `E_OK`（`service.running`/`service.sc_query`/`events.read`/`service.cleaned`/`probe.done`） |
| `ERROR_INVALID_IMAGE_HASH(577)` / `0xC0000428` / `0xC0000603` | 签名哈希、测试签名信任根或 CI 策略拒绝；`service.start_failed` 的 `err` 同时写出 Win32 与 NTSTATUS 名称及清单行标签；仍采集 `sc query` 与 System 7000/7026/7045 并清理服务 | 3 | `E_VERIFY` |
| `ERROR_DRIVER_BLOCKED(1275)` | 命中易损驱动阻止列表或 WDAC/App Control；即便 `testsigning Yes` 仍被拒，记录后继续采集并清理 | 3 | `E_VERIFY` |
| `ERROR_SERVICE_ALREADY_RUNNING(1056)` / `ERROR_SERVICE_EXISTS(1073)` / `ERROR_SERVICE_MARKED_FOR_DELETE(1072)` | 服务已在运行或自建服务名冲突；不覆盖既有服务，记录返回码并进入清理与事件采集 | 1 | `E_ARG` |
| `<BUILD_NUMBER>` 与 `RtlGetVersion`/CIM 不一致 | 记 `version.mismatch` 并继续后续只读采集与加载判读；`--probe` 汇总时取最差分类码 | 3 | `E_VERSION` |
| 签名状态 `UnknownError`/`NotTrusted`/`HashMismatch`/`NotSigned` | 靶场自签根未信任或驱动未签名；`signature.read` 记 `WARN`，仍按实际加载结果判读（`testsigning` 下可能放行） | 3（`--probe` 汇总） | `E_VERIFY` |
| `ERROR_ACCESS_DENIED(5)` | `OpenSCManagerW`/`CreateServiceW`/`StartServiceW`/`bcdedit` 权限不足，`--probe` 需提升管理员 | 4 | `E_PERM` |
| `Get-WinEvent`/`pwsh`/`bcdedit`/`sc.exe` 启动失败、30 秒超时或状态轮询超时 | 记录阶段失败与错误短码；`--probe` 仍执行服务清理 | 2 | `E_INTERNAL` / `E_TIMEOUT` |
| 窗口内出现 `0x109 CRITICAL_STRUCTURE_CORRUPTION` | 记 `events.read` 的 `rc=3` 与 `E_VERIFY`，`--probe` 汇总为失败；只恢复 `<SNAPSHOT_NAME>`，不修补内核 | 3 | `E_VERIFY` |
| 模式缺失或多个模式并存、未知/缺值参数、`--probe` 缺 `--snapshot-confirmed`、显式 `--config` 不存在 | 在配置合并前拒绝，不访问 SCM | 1 | `E_ARG` |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB | 文件层拒绝 | 3 | `E_JSON` |
| 配置字段格式不符、`log_level` 非枚举、`--timeout-ms` 越界 | 校验失败，不访问 SCM | 1 | `E_ARG` |

`--selftest` 的 `stdout` 末行形如 `selftest ok: rtl=10.0.<build> expected_build=<BUILD_NUMBER> no_subprocess=1 no_scm=1`，`<build>` 为运行 VM 的动态实测值；其余输出均为程序自产摘要，不含实机事件、耗时、PID 或主机名。

## 对应检测观测

以下观测点按库内 [检测映射：服务篡改、受保护服务与 BYOVD](../../../检测响应/终端检测机制深挖/终端篡改与驱动滥用/检测映射.md)（第 2、3 节）、[检测映射：内核回调与驱动检测](../../../检测响应/终端检测机制深挖/内核回调与驱动检测/检测映射.md)（第 2.1、3.1 节）、[Sysmon 日志采集 README](../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析 README](../../../检测响应/Windows日志分析/README.md) 与 [Sigma 规则 README](../../../检测响应/Sigma规则/README.md) 整理；本卡只做文档核对，**未在实机采集事件**，事件号、字段名与规则阈值需在靶场按目标 Windows/Sysmon 版本核对，具体规则名与映射条目**写卡时回填**。

- **OS build/UBR 与精确版本**：`RtlGetVersion` 的 `dwMajorVersion/dwMinorVersion/dwBuildNumber` 与 `Win32_OperatingSystem` 的 `BuildNumber`/`UBR` 组成基线字段；`version.rtl`、`version.cim`、`version.mismatch` 记录预期 `<BUILD_NUMBER>` 与实测差异。防守侧采集资产清单时应记录 `BuildNumber.UBR`（而非仅「Windows 10/11」名称），并注意 `GetVersionEx` 在旧程序里可能因清单返回 `6.2` 而误判。ATT&CK 背景参照 `T1082`（System Information Discovery，仅作版本号采集归属，本卡为本地靶场只读判读）。
- **启动策略状态 `testsigning` / `nointegritychecks`**：由 `bcdedit /enum {current}` 读取，属 BCD 启动配置状态；`Microsoft-Windows-Kernel-Boot`/`CodeIntegrity` 相关事件（字段名随版本变化）可辅助核对测试签名与 CI 策略是否生效，`bcdedit` 本身的执行可在进程创建日志中见到。这两项从「关」变「开」在真实攻击中对应放宽驱动签名校验，映射 **`T1553.006` Subvert Trust Controls: Code Signing Policy Modification**（<https://attack.mitre.org/techniques/T1553.006/>）与 **`T1562.001` Impair Defenses: Disable or Modify Tools**（<https://attack.mitre.org/techniques/T1562.001/>）；误报面包括合法驱动开发、测试签名实验与虚拟化调试，需结合资产白名单与变更单判读，不能仅凭一次 `testsigning Yes` 定性。
- **驱动签名链与加载返回码**：`Get-AuthenticodeSignature` 的 `Status`/`SignerCertificate.Subject`/`Issuer`/`Thumbprint`/`NotAfter` 与 Sysmon 6（Driver Loaded：`ImageLoaded`、`Hashes`、`Signed`、`Signature`、`SignatureStatus`）、`Microsoft-Windows-CodeIntegrity/Operational`（签名/策略拒绝原因）和 `StartServiceW` 的 Win32 `577`/`1275` 及 `sc query` 的 `WIN32_EXIT_CODE` 对齐。`577`/`0xC0000428`/`0xC0000603` 指向签名哈希或证书撤销类拒绝，`1275` 指向阻止列表/WDAC 拦截；签名 `Valid` 不等于可加载，`UnknownError`/`NotTrusted` 在 `testsigning` 下也不等于必然失败。Sysmon 13（`TargetObject` 含 `HKLM\SYSTEM\CurrentControlSet\Services\<SERVICE_NAME>` 的 `ImagePath`/`Start`/`Type`）与 System 7045（服务安装、`ServiceType` 含 kernel mode driver、`ImagePath`）、Security 4697（需启用服务安装审核）覆盖服务项建立，映射 **`T1543.003` Create or Modify System Process: Windows Service**（<https://attack.mitre.org/techniques/T1543.003/>）；7045 出现在用户可写目录的内核驱动服务是规则方向，详见库内检测映射第 3.3 节草拟规则（未验证，规则名**写卡时回填**）。
- **System 7000/7026/7045 与 0x109 崩溃记录**：7000 为服务启动失败（可读 `WIN32_EXIT_CODE` 或失败原因）、7026 为引导启动驱动加载失败、7045 为服务安装；7040 是启动类型变更、7036 是运行状态变化，不要与 7045 混用。0x109 来自 BugCheck 1001（Provider 常为 `BugCheck`，消息含 `0x00000109 CRITICAL_STRUCTURE_CORRUPTION`），通常在内核结构被篡改后**延迟触发**，本卡干净教学驱动加载不应产生；仅作兼容性记录。若出现，先查 `%SystemRoot%\MEMORY.DMP` 或小型转储与 CI 事件确认是否为第三方驱动/安全产品引起，再恢复 `<SNAPSHOT_NAME>`；本卡不提供修补或绕过方法。**`T1014` Rootkit**（<https://attack.mitre.org/techniques/T1014/>）仅作内核驱动与 PatchGuard 机制背景参照，本卡不实施隐藏或拦截。
- **时间线对齐与误报面**：按 UTC 时间戳把 `service.created` 与 System 7045、Sysmon 6/13 对齐；把 `service.start_failed`/`service.sc_query` 与 System 7000/7026、CI Operational 对齐；把 `events.read` 与 BugCheck 1001 对齐。误报与盲区：7045/7000 会由合法驱动安装器、虚拟化与外设组件产生；`bcdedit` 与签名采集不产生专门审计事件；`Get-WinEvent` 窗口 30 分钟外或日志被清除时 0x109 会漏记；Sysmon 6 只记加载不记卸载，卸载以 7036 与 `service.cleaned` 对齐。库内本卡专属规则名、阈值与检测映射条目**写卡时回填**。

## 清理与回滚

- **实验前基线与快照**：在隔离测试 VM 中创建 `<SNAPSHOT_NAME>` 快照，记录 `bcdedit /enum {current}`、`Get-CimInstance Win32_OperatingSystem` 的 `BuildNumber`/`UBR`、Sysmon 配置导出、`driverquery /v`、`sc.exe query` 与 `Get-WinEvent` 近期 7045/7000/7026/1001 基线；VM 保持断网或仅内部网络，不存放生产数据。
- **程序内正常清理**：`--probe` 在加载成败之后都执行 `stopAndDeleteService`——仅对 `<SERVICE_NAME>`（`cskf-` 前缀）发 `SERVICE_CONTROL_STOP`，等待 `SERVICE_STOPPED` 后调 `DeleteService`，并核对 `service.cleaned` 的 `rc=0`；`--survey-only` 与 `--selftest` 不创建服务，无需清理服务项。
- **异常与 0x109 回滚**：若出现 `0x109 CRITICAL_STRUCTURE_CORRUPTION`、`service.cleaned` 失败、服务卡在 `STOP_PENDING`/`START_PENDING` 或 577/1275 反复出现，保留 `%SystemRoot%\MEMORY.DMP`/小型转储到靶场受控目录后**恢复 `<SNAPSHOT_NAME>` 快照**；不手工改写内核结构、不关闭 PatchGuard、不在生产或物理主机重试。
- **手动复验命令**（仅在隔离靶场、管理员执行，服务名与驱动路径替换为本次占位值）：`sc.exe query <SERVICE_NAME>`（期望 `1060` 或 `STOPPED`）、`sc.exe delete <SERVICE_NAME>`（仅当确认是本次自建服务仍残留时）、`Get-Item 'HKLM:\SYSTEM\CurrentControlSet\Services\<SERVICE_NAME>'`（期望不存在）、`driverquery /v | Select-String '<SERVICE_NAME>'`（期望无输出）、`Get-WinEvent -FilterHashtable @{LogName='System'; Id=7000,7026,7045,1001; StartTime=(Get-Date).AddMinutes(-30)}` 与 `<SNAPSHOT_NAME>` 基线比对；清除测试 shell 中临时设置的 `CSKF_*` 环境变量（PowerShell `Remove-Item Env:CSKF_*`），复验 `Get-ChildItem Env:CSKF_*` 为空。
- **恢复系统设置与删除测试产物**：若实验前为加载自签教学驱动临时开启 `testsigning`，按 `bcdedit /enum {current}` 基线用 `bcdedit /deletevalue {current} testsigning`（仅限撤销本次新增项）并配合关闭 Secure Boot/重启恢复；不要保留 `nointegritychecks`。删除编译产物 `PatchGuard与驱动兼容性探测.exe`、`.obj`、临时 `cskf.json`、重定向的 `probe.jsonl`/`verify.jsonl`、`<DRIVER_SYS>` 与靶场自签测试证书/私钥副本；核对仓库只保留本卡 Markdown，无二进制、证书私钥或日志残留。

## 来源与许可

### 库内文件

- [数据契约](../../../../项目文档/数据契约.md)（卡头 7 字段、代码单元、构建/校验与收尾四节）、[写作规范](../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4、短码与依赖基线）、[RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)（R-C2X-257 需求行与交付约定；本次按限制只写目标卡文件，未改 README 与清单）。
- [检测映射：服务篡改、受保护服务与 BYOVD](../../../检测响应/终端检测机制深挖/终端篡改与驱动滥用/检测映射.md)（7045/7000/7026/7036/7040、Sysmon 6/13、CI 事件与规则方向）、[检测映射：内核回调与驱动检测](../../../检测响应/终端检测机制深挖/内核回调与驱动检测/检测映射.md)（7045/7036/7040、Sysmon 6 与签名/运行态对照）。
- [自备测试驱动加载器.md](自备测试驱动加载器.md)（R-C2X-248：SCM 加载链、`577`/`1275`/`0xC0000428` 与 `0xC0000603` 宏名口径、快照与清理命令）、[内核通知移除遥测断档验证.md](内核通知移除遥测断档验证.md)（R-C2X-255：System 7045/7036/7040 与 Sysmon 6 的事件语义核对）。
- [Sysmon 日志采集 README](../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析 README](../../../检测响应/Windows日志分析/README.md)、[Sigma 规则 README](../../../检测响应/Sigma规则/README.md)：事件字段、规则方向与误报条件对照。

### 官方文档、标准与外部核对（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| RtlGetVersion function (ntdll.h / winbase.h) | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-rtlgetversion> | Windows SDK 10.0.22621 口径 | 文档 CC BY 4.0 |
| GetVersionExW function (deprecated) | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/sysinfoapi/nf-sysinfoapi-getversionexw> | Windows 8.1 起受清单影响，已弃用 | 文档 CC BY 4.0 |
| CreateServiceW / StartServiceW / QueryServiceStatusEx / ControlService / DeleteService | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/winsvc/nf-winsvc-createservicew> ；<https://learn.microsoft.com/en-us/windows/win32/api/winsvc/nf-winsvc-startservicew> ；<https://learn.microsoft.com/en-us/windows/win32/api/winsvc/nf-winsvc-queryservicestatusex> | Windows SDK 10.0.22621 口径 | 文档 CC BY 4.0 |
| Get-AuthenticodeSignature | Microsoft | <https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.security/get-authenticodesignature> | PowerShell 7.4 | 文档 CC BY 4.0 |
| Get-CimInstance / Win32_OperatingSystem | Microsoft | <https://learn.microsoft.com/en-us/powershell/module/cimcmdlets/get-ciminstance> ；<https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-operatingsystem> | PowerShell 7.4 / WMI `BuildNumber`、`UBR` | 文档 CC BY 4.0 |
| bcdedit /enum 与 testsigning、nointegritychecks | Microsoft | <https://learn.microsoft.com/en-us/windows-hardware/drivers/devtest/bcdedit--enum> ；<https://learn.microsoft.com/en-us/windows-hardware/drivers/install/the-testsigning-boot-configuration-option> | Windows 10/11 x64 | 文档 CC BY 4.0 |
| System Error Codes（577、1056、1072、1073、1275）与 NTSTATUS Values（`0xC0000428`、`0xC0000603`） | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/debug/system-error-codes--1300-1699-> ；<https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntstatus/nf-ntstatus-ntstatusfromwin32> | Windows SDK / WDK 10.0.22621 | 文档 CC BY 4.0 |
| Windows SDK / WDK 与 MSVC 工具集 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://learn.microsoft.com/en-us/windows-hardware/drivers/download-the-wdk> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK / WDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| MITRE ATT&CK：T1543.003、T1553.006、T1562.001、T1014、T1082 | The MITRE Corporation | <https://attack.mitre.org/techniques/T1543/003/> ；<https://attack.mitre.org/techniques/T1553/006/> ；<https://attack.mitre.org/techniques/T1562/001/> ；<https://attack.mitre.org/techniques/T1014/> ；<https://attack.mitre.org/techniques/T1082/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |
| Sysmon（事件 1/6/13 等） | Microsoft Sysinternals | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 配置与事件号以目标版本 Sysmon 配置为准 | 以发布页许可为准（仅作事件语义对照） |

### 核对边界与未核实项

- 本卡所有 API 签名、返回码与事件号来自库内归档文档、D02 约定与同目录已交付卡口径的静态核对，**未在当前环境编译、未签名或加载任何驱动、未采集实机 Sysmon/EVTX 事件**；不给出实机输出、耗时、PID、主机名或 BugCheck 实测转储，证据状态为 `文档核对`。
- `STATUS_IMAGE_CERT_REVOKED(0xC0000428)` 沿用清单行标签，按 WDK `ntstatus.h` 核对后 `0xC0000428` 的正式宏名为 `STATUS_INVALID_IMAGE_HASH`（映射 Win32 577），`STATUS_IMAGE_CERT_REVOKED` 为 `0xC0000603`；程序同时覆盖两者并保留清单行标签说明，落盘到具体 Windows 版本前以该版本头文件和 CI 事件为准。
- `0x109` 的延迟出现时间、`Get-WinEvent` 1001 消息中的本地化措辞、BugCheck 1001 的 ProviderName、`testsigning`/`nointegritychecks` 在不同语言 BCD 输出中的描述文本与 Win32 错误映射，均随 Windows 版本与补丁变化；本卡按关键词与行首键名解析，靶场实测后需按目标版本复核。
- 本卡专属 Sysmon/Sigma 规则名、阈值与检测映射条目**写卡时回填**；未在本库新增规则文件、未修改库内上游原文，也未改动 README 与交接清单。

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、Win32/NTSTATUS 常量、事件编号、GUID、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；未复制上游文档正文或第三方驱动源码。文中不包含真实 C2 地址、令牌、凭据、密钥、测试证书私钥与真实恶意代码；示例中的 `C:\Lab\`、`cskf-lab-pgprobe`、`CSKF-PGProbe-PreLoad`、`22631`、`UBR=1234`、日志时间戳与事件计数均为隔离靶场占位或虚构值。本卡只针对自备教学驱动与自有隔离虚拟机操作，不修改内核结构、不挂 SSDT/IDT/MSR、不绕过或修补 PatchGuard，不针对第三方产品或生产/物理主机执行。

取得日期：2026-12-23。
