# SMB 命名管道远程通道（R-C2X-64）
语言/运行时：C++17（MSVC x64，单文件双模式） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621（`windows.h`、`sddl.h`）、MSVC 19.3x（VS 2022 17.x）、`advapi32.lib`、`kernel32.lib` ｜ 前提与权限：仅已授权隔离靶场；服务端管理员建管道、445 可达并用 `<ALLOWED_SID>` 指定靶场测试账号；客户端普通用户权限；仅本机回环或隔离私网测试主机 ｜ 动作：客户端 `CreateFileW(L"\\\\<HOST>\\pipe\\<PIPE_NAME>", GENERIC_READ|GENERIC_WRITE, 0, nullptr, OPEN_EXISTING, SECURITY_SQOS_PRESENT|SECURITY_IDENTIFICATION, nullptr)` → `ERROR_PIPE_BUSY` 时 `WaitNamedPipeW(..., <PIPE_WAIT_MS>)` 重试 ≤3 次 → `WriteFile` 写 4B 长度 + 帧 → `FlushFileBuffers` → `ReadFile` 读响应 → `CloseHandle`；服务端 `CreateNamedPipeW(L"\\\\.\\pipe\\<PIPE_NAME>", PIPE_ACCESS_DUPLEX, PIPE_TYPE_BYTE/PIPE_TYPE_MESSAGE, PIPE_UNLIMITED_INSTANCES, <OUT_BUF>, <IN_BUF>, 0, &sa)` → `ConnectNamedPipe` → `ImpersonateNamedPipeClient` → `GetNamedPipeClientProcessId`/`OpenThreadToken` 校验 SID 白名单（拒绝匿名与 Everyone）→ `RevertToSelf` → `ReadFile`/`WriteFile` → `DisconnectNamedPipe` ｜ 占位符：`<HOST>`、`<PIPE_NAME>`、`<PIPE_WAIT_MS>`、`<OUT_BUF>`、`<IN_BUF>`、`<ALLOWED_SID>`、`<MAX_FRAME>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-64 的完整可编译 C++17 单文件实现，保存为 `SMB命名管道远程通道.cpp`（UTF-8 无 BOM），同一程序用 `--server` / `--client` 切换两端。用途是在隔离靶场复现「服务端以受保护 DACL 建立命名管道、客户端经 SMB/本地命名管道连接、服务端模拟客户端并校验 SID 白名单、按 4 字节长度前缀交换一帧演示 JSON 并回显」的传输与访问控制行为，并对照 Sysmon 17/18、安全日志 5140/5145/4624 与管道 ACL 审计做检测观测。

- 只连接本机回环地址（`127.0.0.1`、`localhost`、`.`）或隔离私网/`.lab.test` 测试主机；示例配置、日志里的地址、SID 与管道名均为虚构靶场占位，不含真实域名、公网 IP、令牌、密钥或外部服务地址。
- 客户端只发一帧非 D03 信封的演示 JSON 并读一帧固定响应，不执行命令、不创建进程、不写载荷文件、不持久化；服务端只做管道 ACL + 令牌 SID 白名单校验与帧回显，不提供任务队列或文件传输。
- 长度前缀帧格式沿用 [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）第 2 节与第 4.2 节命名管道默认的 `length-prefix`：`4 字节大端 N + N 字节 UTF-8 JSON`，`0 < N <= <MAX_FRAME>`；本卡不做 D03 信封解析、分片与 D04 端点，日志 `session_id`/`task_id` 恒为空串。
- 配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。机制与同类观测另见 [命名管道 P2P 通信](../channel/命名管道P2P.md)（R-C2X-07）。
- 本卡按清单行只做静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **客户端路径与 SQOS 标志**。`L"\\\\<HOST>\\pipe\\<PIPE_NAME>"` 在 `<HOST>` 为 `.` 时走本地命名管道文件系统，在 `<HOST>` 为 `127.0.0.1` 或靶场主机名时由 SMB 重定向器走 TCP 445 的 `IPC$` 共享。`dwFlagsAndAttributes` 默认置 `SECURITY_SQOS_PRESENT | SECURITY_IDENTIFICATION`（`--no-sqos` 可退化为 `0`）：`SECURITY_SQOS_PRESENT` 是服务端 `GetNamedPipeClientProcessId` 取得客户端 PID 的前提，`SECURITY_IDENTIFICATION` 只提供身份识别级别，不把客户端模拟权限提升到 impersonation/delegation 级别。部分 Windows 构建对 `\\127.0.0.1\pipe\...` 返回 `ERROR_INVALID_PARAMETER(87)`，本地回环测试用 `<HOST>` = `.`，跨主机 SMB 测试用靶场主机名（见 [命名管道 P2P 通信](../channel/命名管道P2P.md) 的差异记录）。
2. **`ERROR_PIPE_BUSY` 与重试上限**。所有实例被占用时 `CreateFileW` 返回 `ERROR_PIPE_BUSY(231)`；客户端用 `WaitNamedPipeW(path, <PIPE_WAIT_MS>)` 等待后重试，**重试次数 ≤3**（共 4 次 `CreateFileW`），仍忙按 `E_TIMEOUT`（rc=2）退出；等待返回 `ERROR_SEM_TIMEOUT(121)` 同按 `E_TIMEOUT`。`ERROR_ACCESS_DENIED(5)` 属 DACL 拒绝（匿名、Everyone 或不在 `<ALLOWED_SID>` 中），不重试，直接 `E_PERM`（rc=4）。
3. **服务端 SDDL 与「拒绝匿名与 Everyone」**。核心模板为 `D:P(A;;GA;;;<ALLOWED_SID>)`：`D:P` 表示受保护 DACL，不继承父目录 ACE；只给 `<ALLOWED_SID>` 授予 `GENERIC_ALL`，**不写 `(A;;...;;;WD)`（Everyone，`S-1-1-0`）与 `(A;;...;;;AN)`（Anonymous，`S-1-5-7`）**。本卡在该模板的允许 ACE 前追加 `(D;;GA;;;AN)` 显式拒绝匿名登录。`<ALLOWED_SID>` 在构造 SDDL 前经格式校验并禁止填 `S-1-1-0` 与 `S-1-5-7`，否则建管道前即退出 1。注意 Everyone 组包含所有已认证用户，不能按「令牌组含 `S-1-1-0`」一刀切拒绝；白名单校验针对令牌的 User SID，并辅以 `TokenGroups` 中的匿名登录 SID 检测。
4. **`CreateNamedPipeW` 参数与实例复用**。`dwOpenMode` 用 `PIPE_ACCESS_DUPLEX`，首轮按位或 `FILE_FLAG_FIRST_PIPE_INSTANCE` 以拒绝同名管道被他人抢占；`dwPipeMode` 在字节模式为 `PIPE_TYPE_BYTE | PIPE_READMODE_BYTE`，消息模式为 `PIPE_TYPE_MESSAGE | PIPE_READMODE_MESSAGE`；`nMaxInstances = PIPE_UNLIMITED_INSTANCES(255)`，`nOutBufferSize = <OUT_BUF>`，`nInBufferSize = <IN_BUF>`，`nDefaultTimeOut = <PIPE_WAIT_MS>`。`PIPE_REJECT_REMOTE_CLIENTS` 与 `PIPE_ACCEPT_REMOTE_CLIENTS` 若使用须放在 `dwPipeMode`（放在 `dwOpenMode` 会触发 `ERROR_INVALID_PARAMETER(87)`）；本卡不设置这两位，允许本地与 SMB 远程连接。每轮会话结束调用 `DisconnectNamedPipe` 并 `CloseHandle`，下一轮重新 `CreateNamedPipeW`，避免实例状态串扰。
5. **消息模式的长度前缀陷阱**。在 `PIPE_TYPE_MESSAGE` + `PIPE_READMODE_MESSAGE` 下，若把 4 字节长度前缀与载荷分两次 `WriteFile`，服务端会收到两条独立消息，且用小缓冲读大消息会返回 `ERROR_MORE_DATA` 并丢弃消息余下字节。本卡在 `writeFrame` 中把 `4B 长度 + 载荷` 拼成单个缓冲区一次写出；`readFrame` 在消息模式一次性以 `4 + <MAX_FRAME>` 缓冲读取整条消息并校验 `dwRead == 4 + N`，字节模式则先读满 4 字节再读满 N 字节。
6. **模拟、令牌查询与 `RevertToSelf` 顺序**。`ConnectNamedPipe` 返回 `FALSE` 且 `GetLastError() == ERROR_PIPE_CONNECTED(535)` 表示客户端在调用前已连上，视为成功；`ERROR_NO_DATA(232)` 表示上一客户端已关闭，应重新等待。随后 `ImpersonateNamedPipeClient` → `OpenThreadToken(GetCurrentThread(), TOKEN_QUERY, TRUE, &hToken)` → `GetTokenInformation(TokenUser)` 取用户 SID 与 `<ALLOWED_SID>` 比对、读 `TokenGroups` 拒绝匿名登录 SID → `RevertToSelf()` → 再执行 `ReadFile`/`WriteFile` → `DisconnectNamedPipe`。`ImpersonationGuard` 用 RAII 保证任何异常分支都恢复服务端自身上下文；`GetNamedPipeClientProcessId` 仅作审计字段，因客户端是 `SecurityIdentification` 级别，权威判据仍是令牌 User SID。
7. **帧长度与错误归类**。帧长度 `N=0` 或 `N > <MAX_FRAME>` 记 `E_FRAME`（rc=3）并断开；对端在帧中途关闭记 `E_NET`（rc=2）；`FlushFileBuffers` 在客户端写完请求后调用，配合服务端「先读满一帧再回写」的停等顺序，避免双向同时 flush 互相等待。本卡不实现应用层加密、签名或 D04 鉴权；远程段是否加密取决于靶场 SMB 策略。

## 配置、占位符与日志

占位符按 D02 第 2 节规则与清单行写法合并；下表只列本卡用到的项。`<HOST>`、`<PIPE_NAME>`、`<PIPE_WAIT_MS>`、`<OUT_BUF>`、`<IN_BUF>`、`<ALLOWED_SID>` 为清单行约定的本卡占位符（环境变量与编译宏按 D02 第 2.1 节规则派生；新增占位符的 D02 表与术语表登记**写卡时回填**，由维护者同步）；`<MAX_FRAME>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` 为 D02 固定项。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<HOST>` | string，默认 `127.0.0.1`；仅 `.`/`localhost`/回环/私网 IPv4/`*.lab.test` | `host` | `CSKF_HOST` | `CSKF_HOST_DEFAULT` | `--host` | 客户端 UNC 路径 `\\<HOST>\pipe\<PIPE_NAME>` 中的主机部分 |
| `<PIPE_NAME>` | string，默认 `cskf-lab-pipe`；1–247 字符 `[A-Za-z0-9._-]`，非 `.`/`..` | `pipe_name` | `CSKF_PIPE_NAME` | `CSKF_PIPE_NAME_DEFAULT` | `--pipe-name` | 服务端 `\\.\pipe\<PIPE_NAME>` 与客户端 UNC 共用的管道名 |
| `<PIPE_WAIT_MS>` | uint32，默认 `5000`；100–60000 毫秒 | `pipe_wait_ms` | `CSKF_PIPE_WAIT_MS` | `CSKF_PIPE_WAIT_MS_DEFAULT` | `--pipe-wait-ms` | `WaitNamedPipeW` 单次等待毫秒与管道 `nDefaultTimeOut` |
| `<OUT_BUF>` | uint32，默认 `65536`；512–1048576 字节 | `out_buf` | `CSKF_OUT_BUF` | `CSKF_OUT_BUF_DEFAULT` | `--out-buf` | `CreateNamedPipeW` 的 `nOutBufferSize` |
| `<IN_BUF>` | uint32，默认 `65536`；512–1048576 字节 | `in_buf` | `CSKF_IN_BUF` | `CSKF_IN_BUF_DEFAULT` | `--in-buf` | `CreateNamedPipeW` 的 `nInBufferSize` |
| `<ALLOWED_SID>` | string，默认 `S-1-5-21-0-0-0-1001`（全零占位，须换成靶场测试账号 SID）；不得为 `S-1-1-0` 或 `S-1-5-7` | `allowed_sid` | `CSKF_ALLOWED_SID` | `CSKF_ALLOWED_SID_DEFAULT` | `--allowed-sid` | 生成 `D:P(A;;GA;;;<ALLOWED_SID>)` 并做令牌 User SID 白名单校验 |
| `<MAX_FRAME>` | uint32（D02），默认 `1048576`；1024–4194304 | `max_frame` | `CSKF_MAX_FRAME` | `CSKF_MAX_FRAME_DEFAULT` | `--max-frame` | 单帧载荷 `N` 上限，超限记 `E_FRAME` |
| `<CONFIG_FILE>` | path（D02），默认 `./cskf.json`；入口不在 JSON 内 | —（入口） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置路径，≤1 MiB、UTF-8 无 BOM |
| `<LOG_LEVEL>` | enum（D02），默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | JSON Lines 日志过滤级别 |

本卡命令行专有开关：`--server`、`--client`、`--selftest`、`--help`、`--no-sqos`（客户端不置 `SECURITY_SQOS_PRESENT`）、`--message-mode`（服务端改用 `PIPE_TYPE_MESSAGE|PIPE_READMODE_MESSAGE`）、`--max-sessions <1..100>`（服务端上限，默认 1）、`--rounds <1..1000>`（客户端发送帧数，默认 1）。四层合并顺序：命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏；默认配置文件不存在时跳过文件层，显式 `--config`/`CSKF_CONFIG` 不存在退出 1（`E_ARG`），拒绝访问退出 4（`E_PERM`）；JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象或超 1 MiB 退出 3（`E_JSON`）；字段类型不符退出 3（`E_VERIFY`）；格式或范围非法退出 1（`E_ARG`）。

隔离靶场 `cskf.json` 示例（仅本卡字段；`<ALLOWED_SID>` 需替换为靶场测试账号 SID，可用 `whoami /user` 在服务端主机查得，不写真实域账号）：

```json
{
  "host": "127.0.0.1",
  "pipe_name": "cskf-lab-pipe",
  "pipe_wait_ms": 5000,
  "out_buf": 65536,
  "in_buf": 65536,
  "allowed_sid": "S-1-5-21-0-0-0-1001",
  "max_frame": 1048576,
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；`allowed_sid` 填靶场自建测试账号 SID，不得填真实生产账号；测试后删除配置文件，不提交入库。
检测/噪声：读取配置文件本身不产生管道或 SMB 行为；落盘与清理可能被 Sysmon 11（FileCreate/FileDelete）记录，属测试准备噪声。

两端日志按 D02 第 4 节写 `stderr` 的 JSON Lines（UTF-8 无 BOM，每行一个完整对象、≤4 KiB，不写 `null` 占位）：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（客户端 `smb-pipe-client`，服务端 `smb-pipe-server`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选字段 `err`、`remote_addr`、`bytes`、`duration_ms`。事件名：`config.loaded`、`config.unknown`、`selftest.ok`、`pipe.sddl`、`pipe.create`、`pipe.connect`、`pipe.busy`、`pipe.retry`、`frame.send`、`frame.recv`、`frame.reply`、`frame.invalid`、`client.pid`、`client.authorized`、`client.rejected`、`pipe.echo`、`pipe.disconnect`、`pipe.session.end`、`channel.ok`、`pipe.stop`、`fatal`。不打印载荷全文、令牌、真实主机或密码；客户端 PID 与 `<ALLOWED_SID>` 仅作靶场身份标识。

虚构日志示例（时间戳为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.101Z","level":"INFO","component":"smb-pipe-server","event":"pipe.create","session_id":"","task_id":"","rc":0,"msg":"named pipe created: pipe=cskf-lab-pipe sddl=D:P(D;;GA;;;AN)(A;;GA;;;S-1-5-21-0-0-0-1001)"}
{"ts":"2026-12-22T08:00:00.122Z","level":"INFO","component":"smb-pipe-server","event":"client.authorized","session_id":"","task_id":"","rc":0,"msg":"client authorized: sid=S-1-5-21-0-0-0-1001 client_pid=1234"}
{"ts":"2026-12-22T08:00:00.125Z","level":"INFO","component":"smb-pipe-client","event":"channel.ok","session_id":"","task_id":"","rc":0,"msg":"frame round-trip ok: round=1","bytes":84,"duration_ms":12}
{"ts":"2026-12-22T08:00:00.130Z","level":"ERROR","component":"smb-pipe-server","event":"client.rejected","session_id":"","task_id":"","rc":4,"msg":"client token SID not in whitelist","err":"E_AUTH: sid=S-1-5-7"}
```
条件：日志重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；示例中的 `client_pid=1234` 与全零 SID 均为虚构占位，可用 `jq -c .` 逐行校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`client.rejected` 仅表示本管道 DACL 或 SID 白名单拒绝，不等同于恶意判定。

| 退出码 | 短码 | 本卡程序返回场景 |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 只读配置与 SDDL 校验通过；客户端完成 `--rounds` 轮帧往返；服务端完成 `--max-sessions` 会话或收到 Ctrl+C 优雅停止 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、选项缺值、重复开关、模式冲突；显式 `--config` 不存在；数值越界、`<HOST>`/`<PIPE_NAME>`/`<ALLOWED_SID>` 格式非法或为 Everyone/Anonymous；`CreateNamedPipeW` 参数非法 |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | 管道不存在、SMB 网络不可达、连接重置、读写中途断开（`E_NET`）；`ERROR_PIPE_BUSY` 重试 ≤3 次后仍忙或 `WaitNamedPipeW` 超时（`E_TIMEOUT`）；未预期异常（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` | JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB（`E_JSON`）；字段类型不符、UTF-8 转换失败、SDDL 转换失败（`E_VERIFY`）；帧长度 `N=0` 或 `N > <MAX_FRAME>`、响应帧长度不符（`E_FRAME`） |
| 4 | `E_PERM` / `E_AUTH` | 配置文件读取被拒、同名管道被占用、DACL 构造或 `CreateNamedPipeW` 返回 `ERROR_ACCESS_DENIED`（`E_PERM`）；客户端 `CreateFileW` 被 DACL 拒绝、服务端模拟后 SID 白名单校验失败或令牌为匿名（`E_AUTH`） |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /DUNICODE /D_UNICODE SMB命名管道远程通道.cpp /link advapi32.lib kernel32.lib`（MSVC 19.3x，VS 2022 17.x x64 本机工具命令提示符；Windows SDK 10.0.22621；输出 `SMB命名管道远程通道.exe`，编译产物不提交）。

校验：`SMB命名管道远程通道.exe --server --selftest` 与 `SMB命名管道远程通道.exe --client --selftest` 只读合并配置、校验占位符格式与 SDDL 生成并退出 0（不创建管道、不建连），`jq -e . cskf.json >/dev/null` 通过。

## 代码单元

下方按职责分为 14 段，每段依次给出解析、代码块与 `条件：`/`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `SMB命名管道远程通道.cpp`。

### 1. 文件头、编译期默认宏、常量与错误类型

本段给出编译前提、Win32 头文件与链接库、D02 编译期默认宏、约束常量、`CardError`（携带退出码 0–4 与错误短码）以及 Ctrl+C 停止标志。所有默认值仅作隔离靶场占位，源码不硬编码真实主机、账号 SID 或凭据。

```cpp
// SMB命名管道远程通道.cpp 第 1/14 段：文件头、编译期默认宏、常量与错误类型
// SMB 命名管道远程通道（R-C2X-64）—— 仅用于已授权隔离靶场与本机回环测试服务。
// 客户端链：CreateFileW(\\\\<HOST>\\pipe\\<PIPE_NAME>, GENERIC_READ|GENERIC_WRITE,
//   OPEN_EXISTING, SECURITY_SQOS_PRESENT|SECURITY_IDENTIFICATION) -> ERROR_PIPE_BUSY 时
//   WaitNamedPipeW(<PIPE_WAIT_MS>) 重试 <=3 -> WriteFile(4B 长度+帧) -> FlushFileBuffers
//   -> ReadFile(响应) -> CloseHandle。
// 服务端链：CreateNamedPipeW(\\\\.\\pipe\\<PIPE_NAME>, PIPE_ACCESS_DUPLEX, ...,
//   PIPE_UNLIMITED_INSTANCES, <OUT_BUF>, <IN_BUF>, 0, &sa) -> ConnectNamedPipe
//   -> ImpersonateNamedPipeClient -> GetNamedPipeClientProcessId/OpenThreadToken 校验 SID 白名单
//   -> RevertToSelf -> ReadFile/WriteFile -> DisconnectNamedPipe；拒绝匿名与 Everyone。
// 输入：--server / --client、--config/CSKF_CONFIG（D02 四层配置）、--selftest、--help；
// 输出：stderr 上 D02 第 4 节 JSON Lines 日志，stdout 上 --help/--selftest 摘要；退出码 0–4。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：GetNamedPipeClientProcessId 需要 >= 0x0600
#endif
#include <windows.h>
#include <sddl.h>            // ConvertStringSecurityDescriptorToSecurityDescriptorW、ConvertSidToStringSidW
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>             // gmtime_s、struct tm：nowUtc 生成 RFC 3339 UTC 时间戳
#include <exception>
#include <fstream>
#include <iterator>
#include <map>
#include <string>
#include <vector>
#pragma comment(lib, "advapi32.lib")  // SDDL 转换、令牌查询、模拟
#pragma comment(lib, "kernel32.lib")  // 命名管道与同步文件 I/O
namespace {
// 编译期默认宏对应 D02 第 6 节；优先级为命令行 > 环境变量 > JSON > 此处默认值。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"  // 仅隔离靶场默认配置文件路径
#endif
#ifndef CSKF_HOST_DEFAULT
#define CSKF_HOST_DEFAULT "127.0.0.1"      // 隔离靶场回环地址，不写真实资产
#endif
#ifndef CSKF_PIPE_NAME_DEFAULT
#define CSKF_PIPE_NAME_DEFAULT "cskf-lab-pipe"
#endif
#ifndef CSKF_PIPE_WAIT_MS_DEFAULT
#define CSKF_PIPE_WAIT_MS_DEFAULT 5000     // WaitNamedPipeW 单次等待毫秒
#endif
#ifndef CSKF_OUT_BUF_DEFAULT
#define CSKF_OUT_BUF_DEFAULT 65536         // 服务端 nOutBufferSize
#endif
#ifndef CSKF_IN_BUF_DEFAULT
#define CSKF_IN_BUF_DEFAULT 65536          // 服务端 nInBufferSize
#endif
#ifndef CSKF_ALLOWED_SID_DEFAULT
#define CSKF_ALLOWED_SID_DEFAULT "S-1-5-21-0-0-0-1001"  // 全零占位，须换靶场测试账号 SID
#endif
#ifndef CSKF_MAX_FRAME_DEFAULT
#define CSKF_MAX_FRAME_DEFAULT 1048576     // D02 <MAX_FRAME> 单帧载荷上限
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"      // D02 <LOG_LEVEL> 默认级别
#endif
// 约束常量：配置 ≤1 MiB（D02）、管道名 ≤247、忙碌重试 ≤3、缓冲 512 B–1 MiB、帧 1 KiB–4 MiB。
constexpr size_t kMaxCfgBytes = 1048576;
constexpr size_t kMaxPipeName = 247;
constexpr int kMaxBusyRetries = 3;
constexpr DWORD kMinBufBytes = 512, kMaxBufBytes = 1048576;
constexpr DWORD kMinFrame = 1024, kHardMaxFrame = 4194304;
// CardError 把 D02 退出码与错误短码带到 main 统一记录 fatal 日志。
struct CardError : std::exception {
    int code;                 // D02 第 5.1 节进程退出码 0–4
    std::string shortCode;    // 短码，如 E_ARG、E_FRAME、E_AUTH
    std::string detail;       // 单行原因，不含令牌、载荷或真实主机
    CardError(int c, const char* sc, const std::string& d)
        : code(c), shortCode(sc), detail(d) {}
    const char* what() const noexcept override { return detail.c_str(); }
};
// Ctrl+C/Ctrl+Break 置位；读写按分片检查，给当前帧清理留出窗口。
std::atomic<bool> g_stop{false};
// 当前合并后的日志级别数值，DEBUG=0、INFO=1、WARN=2、ERROR=3，由 loadConfig 设置。
int g_logLevel = 1;
// 当前进程角色，供 emitLog 选择 component；由 wmain 在解析参数后设置。
bool g_isServer = false;
// emitLog 前置声明：按 D02 第 4 节写 JSON Lines，默认参数只在声明处给出。
void emitLog(int level, const char* event, int rc, const std::string& msg,
             const char* err = nullptr, const char* remoteAddr = nullptr,
             int bytes = -1, int durationMs = -1);
```
条件：仅在已授权隔离靶场编译运行；`advapi32.lib` 提供 SDDL 与令牌 API，需 Windows SDK 10.0.22621 及以上。
检测/噪声：编译与静态链接本身无端点遥测；可执行文件落盘会被 Sysmon 11（FileCreate）记录，属测试准备噪声。

### 2. UTF-8 转换、UTF-8 校验与配置结构

本段定义在 `wmain` 的 UTF-16 参数与 UTF-8 配置/日志之间转换的函数、严格 UTF-8 合法性校验及合并后的配置结构 `Cfg`。拒绝非法 UTF-8 与 BOM 以对齐 D02 第 3.2 节要求；`Cfg` 同时保存客户端 SQOS、消息模式与会话轮数等命令行专有开关。

```cpp
// SMB命名管道远程通道.cpp 第 2/14 段：UTF-8 转换、UTF-8 校验与配置结构
// wideToUtf8：把 UTF-16 参数转成 UTF-8；WideCharToMultiByte 返回 0 表示转换失败。
std::string wideToUtf8(const std::wstring& w) {
    if (w.empty()) return {};
    int n = WideCharToMultiByte(CP_UTF8, 0, w.data(), (int)w.size(), nullptr, 0, nullptr, nullptr);
    if (n <= 0) throw CardError(3, "E_VERIFY", "utf16 to utf8 conversion failed");
    std::string out((size_t)n, '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.data(), (int)w.size(), &out[0], n, nullptr, nullptr);
    return out;
}
// utf8ToWide：把 UTF-8 字符串转成宽字符供 CreateFileW/CreateNamedPipeW/SDDL 使用。
std::wstring utf8ToWide(const std::string& s) {
    if (s.empty()) return {};
    int n = MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), nullptr, 0);
    if (n <= 0) throw CardError(3, "E_VERIFY", "utf8 to utf16 conversion failed");
    std::wstring out((size_t)n, L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.data(), (int)s.size(), &out[0], n);
    return out;
}
// isValidUtf8：逐段检查前导字节、续字节与码点范围，拒绝非最短编码、代理区与 >0x10FFFF。
bool isValidUtf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = (unsigned char)s[i];
        if (c < 0x80) { ++i; continue; }
        size_t extra = 0; uint32_t cp = 0;
        if ((c & 0xE0) == 0xC0) { extra = 1; cp = c & 0x1F; }
        else if ((c & 0xF0) == 0xE0) { extra = 2; cp = c & 0x0F; }
        else if ((c & 0xF8) == 0xF0) { extra = 3; cp = c & 0x07; }
        else return false;
        if (i + extra >= s.size()) return false;
        for (size_t k = 1; k <= extra; ++k) {
            unsigned char d = (unsigned char)s[i + k];
            if ((d & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (d & 0x3F);
        }
        if ((extra == 1 && cp < 0x80) || (extra == 2 && cp < 0x800) ||
            (extra == 3 && cp < 0x10000)) return false;
        if (cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += extra + 1;
    }
    return true;
}
// Cfg：四层合并后的最终配置；模式、自检与帮助来自命令行，其余字段均可从配置层注入。
struct Cfg {
    bool isServer = false;        // --server 为服务端，--client 为客户端
    bool selftest = false;        // --selftest：只读校验，不建管道、不建连
    bool help = false;            // --help：打印用法后退出 0
    std::string configPath;       // 生效的 <CONFIG_FILE> 路径
    std::string host = CSKF_HOST_DEFAULT;                    // <HOST>
    std::string pipeName = CSKF_PIPE_NAME_DEFAULT;           // <PIPE_NAME>
    DWORD pipeWaitMs = CSKF_PIPE_WAIT_MS_DEFAULT;            // <PIPE_WAIT_MS>
    DWORD outBuf = CSKF_OUT_BUF_DEFAULT;                     // <OUT_BUF>
    DWORD inBuf = CSKF_IN_BUF_DEFAULT;                       // <IN_BUF>
    std::string allowedSid = CSKF_ALLOWED_SID_DEFAULT;       // <ALLOWED_SID>
    DWORD maxFrame = CSKF_MAX_FRAME_DEFAULT;                 // <MAX_FRAME>
    std::string logLevel = CSKF_LOG_LEVEL_DEFAULT;           // <LOG_LEVEL>
    bool sqos = true;             // 默认携带 SECURITY_SQOS_PRESENT|SECURITY_IDENTIFICATION
    bool messageMode = false;     // false=PIPE_TYPE_BYTE，true=PIPE_TYPE_MESSAGE
    int maxSessions = 1;          // 服务端服务会话上限（命令行专有）
    int rounds = 1;               // 客户端发送帧数（命令行专有）
};
```
条件：仅在隔离靶场使用；编译期默认宏可通过 `cl /D...` 覆盖为靶场占位值，不得写入真实资产。
检测/噪声：本段为纯字符串处理，无独立可观测行为，随主流程（配置合并与日志）触发。

### 3. JSON 轻量解析与配置文件读取

本段实现只处理扁平标量对象的 JSON 解析器与配置文件读取：拒绝 UTF-8 BOM、非法 UTF-8、重复键、嵌套值与尾随内容，显式指定的配置文件不存在退出 1，访问被拒退出 4，超限或语法错误退出 3，与 D02 第 3.2 节一致。

```cpp
// SMB命名管道远程通道.cpp 第 3/14 段：JSON 轻量解析与配置文件读取
// JsonVal：本卡配置仅含扁平标量；type 区分 string(0)、number(1)、bool(2)、null(3)。
struct JsonVal { int type; std::string s; };
// JsonParser：单遍递归下降解析单个顶层对象，不支持数组与嵌套对象，按 E_JSON 报告格式错误。
class JsonParser {
public:
    explicit JsonParser(const std::string& text) : t_(text) {}
    // parse：校验 BOM/UTF-8，解析键值表并检查尾随内容；重复键与语法错误均抛 E_JSON。
    std::map<std::string, JsonVal> parse() {
        if (t_.empty() || (t_.size() >= 3 && (unsigned char)t_[0] == 0xEF &&
            (unsigned char)t_[1] == 0xBB && (unsigned char)t_[2] == 0xBF))
            throw CardError(3, "E_JSON", "empty json or utf-8 BOM");
        if (!isValidUtf8(t_)) throw CardError(3, "E_JSON", "invalid utf-8 json");
        skipWs();
        if (!eat('{')) throw CardError(3, "E_JSON", "top-level object required");
        std::map<std::string, JsonVal> out;
        skipWs();
        if (eat('}')) { checkTail(); return out; }
        for (;;) {
            skipWs();
            std::string key = parseString();  // 键名也按 JSON 字符串规则解析
            skipWs();
            if (!eat(':')) throw CardError(3, "E_JSON", "missing colon");
            skipWs();
            JsonVal v = parseValue();
            if (!out.emplace(key, v).second) throw CardError(3, "E_JSON", "duplicate key");
            skipWs();
            if (eat(',')) continue;
            if (eat('}')) break;
            throw CardError(3, "E_JSON", "expected comma or closing brace");
        }
        checkTail();
        return out;
    }
private:
    const std::string& t_; size_t p_ = 0;
    // skipWs：跳过 RFC 8259 允许的四类空白字符。
    void skipWs() {
        while (p_ < t_.size() && (t_[p_] == ' ' || t_[p_] == '\n' ||
                                  t_[p_] == '\r' || t_[p_] == '\t')) ++p_;
    }
    // eat：匹配并消费单个字符，返回是否匹配成功。
    bool eat(char c) { if (p_ < t_.size() && t_[p_] == c) { ++p_; return true; } return false; }
    // checkTail：对象结束后不得有非空白尾随内容。
    void checkTail() { skipWs(); if (p_ != t_.size()) throw CardError(3, "E_JSON", "trailing content"); }
    // parseString：处理转义与 BMP 的 \uXXXX；控制字符、非法转义与代理码点按 E_JSON 拒绝。
    std::string parseString() {
        if (!eat('"')) throw CardError(3, "E_JSON", "string expected");
        std::string out;
        while (p_ < t_.size()) {
            unsigned char c = (unsigned char)t_[p_++];
            if (c == '"') return out;
            if (c < 0x20) throw CardError(3, "E_JSON", "control char in string");
            if (c != '\\') { out.push_back((char)c); continue; }
            if (p_ >= t_.size()) throw CardError(3, "E_JSON", "truncated escape");
            char e = t_[p_++];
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
                    if (p_ + 4 > t_.size()) throw CardError(3, "E_JSON", "truncated unicode escape");
                    unsigned cp = 0;
                    for (int k = 0; k < 4; ++k) {
                        char h = t_[p_++]; cp <<= 4;
                        if (h >= '0' && h <= '9') cp |= (unsigned)(h - '0');
                        else if (h >= 'a' && h <= 'f') cp |= (unsigned)(h - 'a' + 10);
                        else if (h >= 'A' && h <= 'F') cp |= (unsigned)(h - 'A' + 10);
                        else throw CardError(3, "E_JSON", "bad unicode escape");
                    }
                    if (cp >= 0xD800 && cp <= 0xDFFF) throw CardError(3, "E_JSON", "surrogate escape");
                    if (cp < 0x80) out.push_back((char)cp);
                    else if (cp < 0x800) {
                        out.push_back((char)(0xC0 | (cp >> 6)));
                        out.push_back((char)(0x80 | (cp & 0x3F)));
                    } else {
                        out.push_back((char)(0xE0 | (cp >> 12)));
                        out.push_back((char)(0x80 | ((cp >> 6) & 0x3F)));
                        out.push_back((char)(0x80 | (cp & 0x3F)));
                    }
                    break;
                }
                default: throw CardError(3, "E_JSON", "bad escape");
            }
        }
        throw CardError(3, "E_JSON", "unterminated string");
    }
    // parseValue：字符串走 parseString，数字/true/false/null 读到分隔符；嵌套值不支持。
    JsonVal parseValue() {
        if (p_ >= t_.size()) throw CardError(3, "E_JSON", "missing value");
        if (t_[p_] == '"') return {0, parseString()};
        if (t_[p_] == '{' || t_[p_] == '[') throw CardError(3, "E_JSON", "nested value unsupported");
        size_t start = p_;
        while (p_ < t_.size() && t_[p_] != ',' && t_[p_] != '}' && t_[p_] != ' ' &&
               t_[p_] != '\n' && t_[p_] != '\r' && t_[p_] != '\t') ++p_;
        std::string tok = t_.substr(start, p_ - start);
        if (tok == "true" || tok == "false") return {2, tok};
        if (tok == "null") return {3, ""};
        if (tok.empty()) throw CardError(3, "E_JSON", "empty value");
        for (char c : tok)
            if (!((c >= '0' && c <= '9') || c == '-' || c == '+' || c == '.' || c == 'e' || c == 'E'))
                throw CardError(3, "E_JSON", "invalid scalar");
        return {1, tok};
    }
};
// readConfigFile：读取 UTF-8 配置；required=true 时不存在按 E_ARG、拒绝访问按 E_PERM、超限按 E_JSON。
std::map<std::string, JsonVal> readConfigFile(const std::string& path, bool required) {
    std::wstring wpath = utf8ToWide(path);
    DWORD attr = GetFileAttributesW(wpath.c_str());
    if (attr == INVALID_FILE_ATTRIBUTES) {
        DWORD e = GetLastError();
        if (e == ERROR_ACCESS_DENIED || e == ERROR_SHARING_VIOLATION)
            throw CardError(4, "E_PERM", "config file access denied");
        if (required) throw CardError(1, "E_ARG", "config file not found");
        return {};
    }
    std::ifstream f(wpath.c_str(), std::ios::binary);
    if (!f) throw CardError(4, "E_PERM", "config file open failed");
    std::string text((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    if (text.size() > kMaxCfgBytes) throw CardError(3, "E_JSON", "config file too large");
    return JsonParser(text).parse();
}
```
条件：配置文件为 UTF-8 无 BOM、≤1 MiB、顶层对象且只含标量字段（D02 第 3.1 节）。
检测/噪声：无独立管道行为；落盘或读取配置文件时可能被 Sysmon 11 或文件审计记录，属准备阶段噪声。

### 4. 命令行参数解析与环境变量读取

本段把 `wmain` 的 UTF-16 参数转为 UTF-8 并拆成模式开关与选项表，同时给出严格十进制解析和四层合并辅助函数。命令行数值非法退出 1，环境变量数值非法退出 3，JSON 字段类型不符退出 3，与 D02 第 3.2 节错误分类一致。

```cpp
// SMB命名管道远程通道.cpp 第 4/14 段：命令行参数解析与环境变量读取
// parseArgs：解析 --server/--client/--selftest/--help 与值选项；拒绝未知参数、重复开关与缺值。
void parseArgs(int argc, wchar_t** argv, Cfg& cfg, std::map<std::string, std::string>& cli) {
    std::vector<std::string> a;
    a.reserve((size_t)argc);
    for (int i = 0; i < argc; ++i) a.push_back(wideToUtf8(argv[i]));
    bool modeSet = false;
    for (int i = 1; i < argc; ++i) {
        const std::string k = a[(size_t)i];
        if (k == "--server" || k == "--client") {
            if (modeSet) throw CardError(1, "E_ARG", "duplicate mode option");
            modeSet = true; cfg.isServer = (k == "--server");
        } else if (k == "--selftest") {
            cfg.selftest = true;  // 只读合并与格式校验
        } else if (k == "--help" || k == "-h") {
            cfg.help = true;
        } else if (k == "--no-sqos") {
            cfg.sqos = false;     // 关闭 SECURITY_SQOS_PRESENT，用于对照服务端 PID 获取差异
        } else if (k == "--message-mode") {
            cfg.messageMode = true;
        } else if (k.rfind("--", 0) == 0) {
            // 值选项统一为 "--name value"；值缺失或以 -- 开头视为缺少参数
            if (i + 1 >= argc || a[(size_t)(i + 1)].rfind("--", 0) == 0)
                throw CardError(1, "E_ARG", "missing value for " + k);
            if (!cli.emplace(k, a[(size_t)(++i)]).second)
                throw CardError(1, "E_ARG", "duplicate option " + k);
        } else {
            throw CardError(1, "E_ARG", "unexpected positional argument");
        }
    }
    // 既未指定模式又非自检/帮助时拒绝，避免误以默认模式建管道
    if (!modeSet && !cfg.selftest && !cfg.help)
        throw CardError(1, "E_ARG", "choose --server or --client, or --selftest");
}
// parseDecimal：严格十进制无符号整数；errCode 为 1（命令行）或 3（环境变量类型不符）。
DWORD parseDecimal(const std::string& s, const char* name, int errCode) {
    if (s.empty() || s.size() > 10)
        throw CardError(errCode, errCode == 3 ? "E_VERIFY" : "E_ARG",
                        std::string("invalid decimal: ") + name);
    unsigned long long v = 0;
    for (char c : s) {
        if (c < '0' || c > '9')
            throw CardError(errCode, errCode == 3 ? "E_VERIFY" : "E_ARG",
                            std::string("invalid decimal: ") + name);
        v = v * 10 + (unsigned)(c - '0');
        if (v > 0xFFFFFFFFull)
            throw CardError(errCode, errCode == 3 ? "E_VERIFY" : "E_ARG",
                            std::string("decimal overflow: ") + name);
    }
    return (DWORD)v;
}
// mergeStr：按命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏合并字符串；空串视为未设置。
std::string mergeStr(const std::map<std::string, std::string>& cli,
                     const std::map<std::string, JsonVal>& js,
                     const char* opt, const char* envName, const char* jsonKey,
                     const std::string& fallback) {
    auto c = cli.find(opt);
    if (c != cli.end()) return c->second;
    const char* e = std::getenv(envName);
    if (e && *e) return e;
    auto j = js.find(jsonKey);
    if (j != js.end()) {
        if (j->second.type != 0)
            throw CardError(3, "E_VERIFY", std::string("field type mismatch: ") + jsonKey);
        if (!j->second.s.empty()) return j->second.s;
    }
    return fallback;
}
// mergeNum：合并数值字段并做范围校验；JSON 非数字、环境变量非十进制分别按 E_VERIFY 退出 3。
DWORD mergeNum(const std::map<std::string, std::string>& cli,
               const std::map<std::string, JsonVal>& js,
               const char* opt, const char* envName, const char* jsonKey,
               DWORD fallback, DWORD lo, DWORD hi) {
    auto c = cli.find(opt);
    std::string raw;
    int errCode = 1;
    if (c != cli.end()) raw = c->second;
    else if (const char* e = std::getenv(envName); e && *e) { raw = e; errCode = 3; }
    else {
        auto j = js.find(jsonKey);
        if (j != js.end()) {
            if (j->second.type != 1)
                throw CardError(3, "E_VERIFY", std::string("field type mismatch: ") + jsonKey);
            raw = j->second.s; errCode = 3;
        } else return fallback;
    }
    DWORD v = parseDecimal(raw, jsonKey, errCode);
    if (v < lo || v > hi) throw CardError(1, "E_ARG", std::string("out of range: ") + jsonKey);
    return v;
}
```
条件：仅在隔离靶场传入占位值；环境变量 `CSKF_*` 仅在测试 shell 临时设置，不写入系统级环境变量。
检测/噪声：无独立可观测行为，随主流程（配置合并）触发；命令行会出现 `--pipe-name`、`--host` 等参数，可被 Sysmon 1 的 `CommandLine` 记录。

### 5. 四层配置合并、取值校验与只读自检

本段合并并校验全部占位符：`<HOST>` 只允许回环、私网 IPv4 或 `*.lab.test`，`<PIPE_NAME>` 限定字符集，`<ALLOWED_SID>` 限定 SID 文本且禁止 Everyone/Anonymous，日志级别与数值范围按 D02 校验；`--selftest` 还调用 `ConvertStringSecurityDescriptorToSecurityDescriptorW` 做只读 SDDL 校验（不创建管道）。

```cpp
// SMB命名管道远程通道.cpp 第 5/14 段：四层配置合并、取值校验与只读自检
// allowedHost：仅放行 . / localhost / 回环 / 私网 IPv4 / *.lab.test，拒绝端口、路径与公网地址。
bool allowedHost(const std::string& h) {
    if (h.empty() || h.size() > 253 || h.find('\\') != std::string::npos ||
        h.find('/') != std::string::npos || h.find(':') != std::string::npos) return false;
    if (h == "." || h == "localhost" || h == "127.0.0.1") return true;
    int a = 0, b = 0, c = 0, d = 0; char extra = 0;
    if (std::sscanf(h.c_str(), "%d.%d.%d.%d%c", &a, &b, &c, &d, &extra) == 4) {
        if (a < 0 || a > 255 || b < 0 || b > 255 || c < 0 || c > 255 || d < 0 || d > 255)
            return false;
        // 仅允许 RFC 1918 私网，确保不指向真实公网资产
        return a == 10 || (a == 172 && b >= 16 && b <= 31) || (a == 192 && b == 168);
    }
    const std::string suf = ".lab.test";
    if (h.size() > suf.size() && h.compare(h.size() - suf.size(), suf.size(), suf) == 0) {
        for (size_t i = 0; i + suf.size() < h.size(); ++i) {
            char ch = h[i];
            if (!((ch >= 'a' && ch <= 'z') || (ch >= '0' && ch <= '9') || ch == '-')) return false;
        }
        return true;  // 保留测试域名 .lab.test，不解析真实域名
    }
    return false;
}
// validateSidFormat：只接受 S-1-<权威>(-<子权威>){1,14} 形式的十进制 SID 文本。
bool validateSidFormat(const std::string& sid) {
    if (sid.size() < 7 || sid.compare(0, 2, "S-") != 0) return false;
    size_t pos = 2; int parts = 0;
    while (pos < sid.size()) {
        size_t next = sid.find('-', pos);
        std::string seg = sid.substr(pos, next == std::string::npos ? std::string::npos : next - pos);
        if (seg.empty() || seg.size() > 20) return false;
        for (char ch : seg) if (ch < '0' || ch > '9') return false;
        ++parts;
        if (next == std::string::npos) break;
        pos = next + 1;
    }
    return parts >= 3 && parts <= 16;
}
// isForbiddenSid：Everyone(S-1-1-0) 与 Anonymous(S-1-5-7) 不得作为允许访问的白名单 SID。
bool isForbiddenSid(const std::string& sid) {
    return sid == "S-1-1-0" || sid == "S-1-5-7";
}
// levelValue：把 D02 日志级别枚举转成数值，供 emitLog 过滤。
int levelValue(const std::string& s) {
    if (s == "DEBUG") return 0;
    if (s == "INFO") return 1;
    if (s == "WARN") return 2;
    if (s == "ERROR") return 3;
    return -1;
}
// loadConfig：读取 JSON 并按四层优先级合并、校验；对未知字段记 WARN 且不打印字段值。
std::string loadConfig(Cfg& cfg, const std::map<std::string, std::string>& cli) {
    const char* envCfg = std::getenv("CSKF_CONFIG");
    std::string path = cli.count("--config") ? cli.at("--config") :
                       (envCfg && *envCfg) ? envCfg : CSKF_CONFIG_DEFAULT;
    bool required = cli.count("--config") || (envCfg && *envCfg);
    auto js = readConfigFile(path, required);
    cfg.configPath = path;
    cfg.host = mergeStr(cli, js, "--host", "CSKF_HOST", "host", cfg.host);
    cfg.pipeName = mergeStr(cli, js, "--pipe-name", "CSKF_PIPE_NAME", "pipe_name", cfg.pipeName);
    cfg.allowedSid = mergeStr(cli, js, "--allowed-sid", "CSKF_ALLOWED_SID", "allowed_sid", cfg.allowedSid);
    cfg.logLevel = mergeStr(cli, js, "--log-level", "CSKF_LOG_LEVEL", "log_level", cfg.logLevel);
    cfg.pipeWaitMs = mergeNum(cli, js, "--pipe-wait-ms", "CSKF_PIPE_WAIT_MS", "pipe_wait_ms",
                              cfg.pipeWaitMs, 100, 60000);
    cfg.outBuf = mergeNum(cli, js, "--out-buf", "CSKF_OUT_BUF", "out_buf",
                          cfg.outBuf, kMinBufBytes, kMaxBufBytes);
    cfg.inBuf = mergeNum(cli, js, "--in-buf", "CSKF_IN_BUF", "in_buf",
                         cfg.inBuf, kMinBufBytes, kMaxBufBytes);
    cfg.maxFrame = mergeNum(cli, js, "--max-frame", "CSKF_MAX_FRAME", "max_frame",
                            cfg.maxFrame, kMinFrame, kHardMaxFrame);
    // 命令专有数值：按 D02 第 3.2 节，格式非法与越界均归 E_ARG
    if (cli.count("--max-sessions")) cfg.maxSessions = (int)parseDecimal(cli.at("--max-sessions"), "max-sessions", 1);
    if (cli.count("--rounds")) cfg.rounds = (int)parseDecimal(cli.at("--rounds"), "rounds", 1);
    if (cfg.maxSessions < 1 || cfg.maxSessions > 100 || cfg.rounds < 1 || cfg.rounds > 1000)
        throw CardError(1, "E_ARG", "max-sessions/rounds out of range");
    // 校验日志级别枚举与全部占位符取值，失败时不创建任何管道
    g_logLevel = levelValue(cfg.logLevel);
    if (g_logLevel < 0) throw CardError(1, "E_ARG", "invalid log_level");
    if (!allowedHost(cfg.host)) throw CardError(1, "E_ARG", "invalid or non-lab host");
    if (cfg.pipeName.size() > kMaxPipeName || cfg.pipeName == "." || cfg.pipeName == "..")
        throw CardError(1, "E_ARG", "invalid pipe_name");
    for (char ch : cfg.pipeName)
        if (!((ch >= 'A' && ch <= 'Z') || (ch >= 'a' && ch <= 'z') ||
              (ch >= '0' && ch <= '9') || ch == '.' || ch == '_' || ch == '-'))
            throw CardError(1, "E_ARG", "invalid char in pipe_name");
    if (!validateSidFormat(cfg.allowedSid) || isForbiddenSid(cfg.allowedSid))
        throw CardError(1, "E_ARG", "invalid or forbidden allowed_sid");
    static const char* kKnown[] = {"host", "pipe_name", "pipe_wait_ms", "out_buf", "in_buf",
                                   "allowed_sid", "max_frame", "log_level"};
    for (const auto& kv : js) {
        bool known = false;
        for (const char* k : kKnown) if (kv.first == k) { known = true; break; }
        if (!known) emitLog(2, "config.unknown", 0, "unknown config field ignored: " + kv.first);
    }
    return cfg.logLevel;
}
```
条件：`<ALLOWED_SID>` 须填服务端主机上靶场测试账号的 SID（`whoami /user` 可查），不填真实生产账号；`--selftest` 不建管道。
检测/噪声：无独立管道行为；`config.unknown` 仅记 WARN 并隐藏字段值，`config.loaded` 只记合并后的日志级别与自检标记。

### 6. 日志输出、句柄守卫与 Win32 错误映射

本段实现 D02 第 4 节 JSON Lines 日志（固定字段全出、可选字段仅非空时输出）、`HandleGuard` 与 `ImpersonationGuard` 的 RAII 清理基础，以及常用 Win32 错误码到退出码/短码的映射。日志不含载荷、令牌与真实主机地址。

```cpp
// SMB命名管道远程通道.cpp 第 6/14 段：日志输出、句柄守卫与 Win32 错误映射
// jsonEscape：把单行文本转义为 JSON 字符串内容，控制字符统一写 \u00XX，避免破坏行格式。
std::string jsonEscape(const std::string& s) {
    std::string out;
    static const char* kHex = "0123456789abcdef";
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out.push_back('\\'); out.push_back((char)c); }
        else if (c == '\n') out += "\\n";
        else if (c == '\r') out += "\\r";
        else if (c == '\t') out += "\\t";
        else if (c < 0x20) { out += "\\u00"; out.push_back(kHex[c >> 4]); out.push_back(kHex[c & 15]); }
        else out.push_back((char)c);
    }
    if (out.size() > 256) out.resize(256);  // D02：msg ≤256 字符
    return out;
}
// nowUtc：FILETIME(1601-01-01 起 100ns) 转 RFC 3339 UTC 毫秒字符串，带 Z 后缀。
std::string nowUtc() {
    FILETIME ft{}; GetSystemTimeAsFileTime(&ft);
    ULARGE_INTEGER u{}; u.LowPart = ft.dwLowDateTime; u.HighPart = ft.dwHighDateTime;
    unsigned long long ms = (u.QuadPart / 10000ull) - 11644473600000ull;
    unsigned long long sec = ms / 1000ull, frac = ms % 1000ull;
    struct tm t{};
    if (gmtime_s(&t, (time_t*)&sec) != 0) return "1970-01-01T00:00:00.000Z";
    char buf[32];
    std::snprintf(buf, sizeof(buf), "%04d-%02d-%02dT%02d:%02d:%02d.%03lluZ",
                  t.tm_year + 1900, t.tm_mon + 1, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec, frac);
    return buf;
}
// emitLog：向 stderr 写一行 D02 第 4 节 JSON Lines；component 按模式区分，session_id/task_id 恒空。
// level 取 0=DEBUG/1=INFO/2=WARN/3=ERROR；bytes 与 durationMs 传 -1 表示省略；失败不抛异常。
void emitLog(int level, const char* event, int rc, const std::string& msg,
             const char* err, const char* remoteAddr, int bytes, int durationMs) {
    static const char* kNames[] = {"DEBUG", "INFO", "WARN", "ERROR"};
    if (level < g_logLevel || level < 0 || level > 3) return;
    const char* comp = g_isServer ? "smb-pipe-server" : "smb-pipe-client";
    std::string line = "{\"ts\":\"" + nowUtc() + "\",\"level\":\"" + kNames[level] +
                       "\",\"component\":\"" + comp + "\",\"event\":\"" + event +
                       "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
                       ",\"msg\":\"" + jsonEscape(msg) + "\"";
    if (err) line += ",\"err\":\"" + jsonEscape(err) + "\"";
    if (remoteAddr) line += ",\"remote_addr\":\"" + jsonEscape(remoteAddr) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    line += "}\n";
    std::fwrite(line.data(), 1, line.size(), stderr);
    std::fflush(stderr);
}
// HandleGuard：RAII 关闭管道句柄，保证所有成功/异常分支都执行 CloseHandle。
struct HandleGuard {
    HANDLE h;
    explicit HandleGuard(HANDLE v) : h(v) {}
    ~HandleGuard() { if (h != nullptr && h != INVALID_HANDLE_VALUE) CloseHandle(h); }
    HandleGuard(const HandleGuard&) = delete;
    HandleGuard& operator=(const HandleGuard&) = delete;
};
// mapWinError：把 CreateFileW/CreateNamedPipeW/ConnectNamedPipe 的错误码映射到退出码与短码。
void mapWinError(DWORD e, const char* api, int fallbackCode = 2, const char* fallbackShort = "E_NET") {
    if (e == ERROR_ACCESS_DENIED || e == ERROR_PRIVILEGE_NOT_HELD)
        throw CardError(4, "E_PERM", std::string(api) + ": access denied");
    if (e == ERROR_SEM_TIMEOUT)
        throw CardError(2, "E_TIMEOUT", std::string(api) + ": wait timed out");
    if (e == ERROR_INVALID_PARAMETER && std::strcmp(api, "CreateNamedPipeW") == 0)
        throw CardError(1, "E_ARG", "CreateNamedPipeW: invalid parameter");
    throw CardError(fallbackCode, fallbackShort,
                    std::string(api) + " failed: Win32 " + std::to_string(e));
}
```
条件：仅在隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除。
检测/噪声：无独立管道行为；`fatal` 日志按 D02 退出码 0–4 记录短码，不写载荷、令牌或真实主机。

### 7. 精确读写与 4B 长度前缀帧

本段实现同步 `WriteFile`/`ReadFile` 的满字节循环与 D03 第 2 节 `length-prefix` 帧编解码。消息模式把 `4B 大端长度 + 载荷` 放单缓冲一次写出、以 `4 + <MAX_FRAME>` 缓冲一次读入，规避 `ERROR_MORE_DATA` 丢弃余下字节的陷阱；`N=0` 或 `N > <MAX_FRAME>` 记 `E_FRAME`，半帧断开记 `E_NET`。

```cpp
// SMB命名管道远程通道.cpp 第 7/14 段：精确读写与 4B 长度前缀帧
// writeExact：同步 WriteFile 循环写满 len 字节；返回 0 字节或写失败按 E_NET 抛出。
void writeExact(HANDLE h, const BYTE* data, DWORD len) {
    DWORD off = 0;
    while (off < len) {
        if (g_stop.load()) throw CardError(2, "E_NET", "stopped during write");
        DWORD wrote = 0;
        if (!WriteFile(h, data + off, len - off, &wrote, nullptr))
            mapWinError(GetLastError(), "WriteFile", 2, "E_NET");
        if (wrote == 0) throw CardError(2, "E_NET", "pipe write returned 0 bytes");
        off += wrote;
    }
}
// readExact：同步 ReadFile 循环读满 len 字节；对端在帧中途关闭按 E_NET 抛出。
void readExact(HANDLE h, BYTE* data, DWORD len) {
    DWORD off = 0;
    while (off < len) {
        if (g_stop.load()) throw CardError(2, "E_NET", "stopped during read");
        DWORD got = 0;
        if (!ReadFile(h, data + off, len - off, &got, nullptr)) {
            DWORD e = GetLastError();
            if (e == ERROR_BROKEN_PIPE || e == ERROR_PIPE_NOT_CONNECTED || e == ERROR_NO_DATA)
                throw CardError(2, "E_NET", "pipe closed while reading frame");
            mapWinError(e, "ReadFile", 2, "E_NET");
        }
        if (got == 0) throw CardError(2, "E_NET", "pipe read returned 0 bytes");
        off += got;
    }
}
// framePrefix：把 32 位长度 N 编码为 4 字节大端，对齐 D03 第 2 节长度前缀帧。
void framePrefix(DWORD n, BYTE out[4]) {
    out[0] = (BYTE)(n >> 24); out[1] = (BYTE)(n >> 16);
    out[2] = (BYTE)(n >> 8);  out[3] = (BYTE)(n);
}
// decodePrefix：把 4 字节大端还原为 DWORD 长度。
DWORD decodePrefix(const BYTE in[4]) {
    return ((DWORD)in[0] << 24) | ((DWORD)in[1] << 16) | ((DWORD)in[2] << 8) | (DWORD)in[3];
}
// writeFrame：把 4B 长度 + 载荷放进单缓冲写出；消息模式要求一次 WriteFile 写完整个消息。
void writeFrame(HANDLE h, const std::string& payload, DWORD maxFrame, bool messageMode) {
    if (payload.empty() || payload.size() > maxFrame)
        throw CardError(3, "E_FRAME", "outgoing frame length invalid");
    std::vector<BYTE> buf;
    buf.reserve(4 + payload.size());
    BYTE pre[4]; framePrefix((DWORD)payload.size(), pre);
    buf.insert(buf.end(), pre, pre + 4);
    buf.insert(buf.end(), payload.begin(), payload.end());
    if (messageMode) {
        // 消息模式不允许半条消息续写：一次 WriteFile 未写满即判通道失败
        DWORD wrote = 0;
        if (!WriteFile(h, buf.data(), (DWORD)buf.size(), &wrote, nullptr) || wrote != buf.size())
            throw CardError(2, "E_NET", "message mode frame write incomplete");
    } else writeExact(h, buf.data(), (DWORD)buf.size());
}
// readFrame：读 4B 大端长度与载荷；N=0 或 N>maxFrame 抛 E_FRAME，半帧断开抛 E_NET。
std::string readFrame(HANDLE h, DWORD maxFrame, bool messageMode) {
    if (messageMode) {
        // 消息模式以 4+maxFrame 缓冲一次读整条消息，避免 ERROR_MORE_DATA 丢弃余下字节
        std::vector<BYTE> buf(4 + (size_t)maxFrame);
        DWORD got = 0;
        if (!ReadFile(h, buf.data(), (DWORD)buf.size(), &got, nullptr)) {
            DWORD e = GetLastError();
            if (e == ERROR_BROKEN_PIPE || e == ERROR_PIPE_NOT_CONNECTED || e == ERROR_NO_DATA)
                throw CardError(2, "E_NET", "pipe closed while reading message");
            mapWinError(e, "ReadFile", 2, "E_NET");
        }
        if (got < 4) throw CardError(2, "E_NET", "truncated message prefix");
        DWORD n = decodePrefix(buf.data());
        if (n == 0 || n > maxFrame) throw CardError(3, "E_FRAME", "declared frame length invalid");
        if (got != 4 + n) throw CardError(3, "E_FRAME", "message size mismatch with prefix");
        return std::string((const char*)buf.data() + 4, n);
    }
    BYTE pre[4]; readExact(h, pre, 4);
    DWORD n = decodePrefix(pre);
    if (n == 0 || n > maxFrame) throw CardError(3, "E_FRAME", "declared frame length invalid");
    std::string payload(n, '\0');
    readExact(h, (BYTE*)&payload[0], n);  // 载荷已按 N 分配，读到中途断开按 E_NET 处理
    return payload;
}
```
条件：客户端与服务端均使用 `<MAX_FRAME>` 作单帧上限；服务端 `--message-mode` 时客户端仍可用字节模式句柄收发同一条消息。
检测/噪声：帧读写本身无独立系统事件；`E_FRAME` 与 `E_NET` 只写入本程序 `stderr` 日志（`frame.invalid`/`fatal`），不产生额外 SMB 请求。

### 8. SDDL 安全描述符与 SID 辅助

本段把 `<ALLOWED_SID>` 渲染为受保护 DACL：`D:P(A;;GA;;;<ALLOWED_SID>)` 并前置 `(D;;GA;;;AN)` 显式拒绝匿名，经 `ConvertStringSecurityDescriptorToSecurityDescriptorW` 生成 `SECURITY_ATTRIBUTES`，同时提供 SID 文本转换与释放函数。函数不授予 Everyone（`S-1-1-0`）或 Anonymous（`S-1-5-7`）。

```cpp
// SMB命名管道远程通道.cpp 第 8/14 段：SDDL 安全描述符与 SID 辅助
// sidToString：把 PSID 转成 UTF-8 的 S-1-... 文本，LocalFree 释放 ConvertSidToStringSidW 的缓冲。
std::string sidToString(PSID sid) {
    LPWSTR ws = nullptr;
    if (!ConvertSidToStringSidW(sid, &ws)) throw CardError(3, "E_VERIFY", "ConvertSidToStringSidW failed");
    std::string out = wideToUtf8(ws);
    LocalFree(ws);
    return out;
}
// PipeSecurity：持有 SECURITY_ATTRIBUTES 与其 lpSecurityDescriptor，调用方须 freePipeSecurity。
struct PipeSecurity {
    SECURITY_ATTRIBUTES sa{};
    PSECURITY_DESCRIPTOR sd = nullptr;
};
// freePipeSecurity：LocalFree 释放 SDDL 生成的安全描述符并清空指针，避免重复释放。
void freePipeSecurity(PipeSecurity& sec) {
    if (sec.sd) { LocalFree(sec.sd); sec.sd = nullptr; }
    sec.sa.lpSecurityDescriptor = nullptr;
}
// createPipeSecurity：由 D:P(A;;GA;;;<ALLOWED_SID>) 生成管道 DACL 并显式拒绝匿名 S-1-5-7。
// 入参为已通过格式与禁用项校验的白名单 SID；返回需 freePipeSecurity 的结构。
PipeSecurity createPipeSecurity(const std::string& allowedSid) {
    if (!validateSidFormat(allowedSid) || isForbiddenSid(allowedSid))
        throw CardError(1, "E_ARG", "invalid or forbidden allowed_sid");
    // D:P 禁止继承 ACE；(D;;GA;;;AN) 拒绝匿名登录；(A;;GA;;;<ALLOWED_SID>) 仅授权白名单账号
    std::wstring sddl = L"D:P(D;;GA;;;AN)(A;;GA;;;" + utf8ToWide(allowedSid) + L")";
    PSECURITY_DESCRIPTOR sd = nullptr;
    if (!ConvertStringSecurityDescriptorToSecurityDescriptorW(
            sddl.c_str(), SDDL_REVISION_1, &sd, nullptr)) {
        DWORD e = GetLastError();
        if (e == ERROR_ACCESS_DENIED || e == ERROR_PRIVILEGE_NOT_HELD)
            throw CardError(4, "E_PERM", "SDDL conversion denied");
        throw CardError(3, "E_VERIFY", "ConvertStringSecurityDescriptorToSecurityDescriptorW failed");
    }
    PipeSecurity sec;
    sec.sd = sd;
    sec.sa.nLength = sizeof(sec.sa);
    sec.sa.lpSecurityDescriptor = sd;
    sec.sa.bInheritHandle = FALSE;  // 不继承句柄，避免子进程持有管道
    return sec;
}
// sddlPreview：生成仅用于日志的 SDDL 摘要，不含真实主机、令牌或载荷。
std::string sddlPreview(const std::string& allowedSid) {
    return "D:P(D;;GA;;;AN)(A;;GA;;;" + allowedSid + ")";
}
```
条件：`<ALLOWED_SID>` 必须是靶场测试账号 SID，不能是 `S-1-1-0` 或 `S-1-5-7`；服务端需管理员权限建管道。
检测/噪声：`pipe.sddl` 仅记本程序构造的 SDDL 摘要；真实对象 DACL 可由服务端管道 ACL 审计与 Sysmon 17（`PipeName`）关联核对，Windows 不会为 `ConvertStringSecurityDescriptorToSecurityDescriptorW` 单独产生审计事件。

### 9. 客户端建连与 WaitNamedPipeW 重试

本段实现清单行客户端路径：`CreateFileW` 以 `GENERIC_READ|GENERIC_WRITE`、`OPEN_EXISTING` 与 `SECURITY_SQOS_PRESENT|SECURITY_IDENTIFICATION` 打开 `\\<HOST>\pipe\<PIPE_NAME>`；`ERROR_PIPE_BUSY` 时 `WaitNamedPipeW(..., <PIPE_WAIT_MS>)` 重试 ≤3 次，权限拒绝不重试、网络错误按 `E_NET`/`E_TIMEOUT` 退出。

```cpp
// SMB命名管道远程通道.cpp 第 9/14 段：客户端建连与 WaitNamedPipeW 重试
// clientPipePath：拼接 UNC 路径 L"\\\\<HOST>\\pipe\\<PIPE_NAME>"。
std::wstring clientPipePath(const Cfg& cfg) {
    // 字面量中每个反斜杠须双写：\\\\ 表示 UNC 前缀的两个反斜杠
    return L"\\\\" + utf8ToWide(cfg.host) + L"\\pipe\\" + utf8ToWide(cfg.pipeName);
}
// clientConnect：CreateFileW 打开管道；ERROR_PIPE_BUSY 时 WaitNamedPipeW 重试 <=3 次。
// 返回已连接句柄；失败抛 CardError，调用方负责 CloseHandle。
HANDLE clientConnect(const Cfg& cfg) {
    std::wstring path = clientPipePath(cfg);
    // SECURITY_SQOS_PRESENT 让服务端可取客户端 PID 与身份令牌；SECURITY_IDENTIFICATION 仅识别身份
    DWORD flags = cfg.sqos ? (SECURITY_SQOS_PRESENT | SECURITY_IDENTIFICATION) : 0;
    for (int attempt = 0; attempt <= kMaxBusyRetries; ++attempt) {
        if (g_stop.load()) throw CardError(2, "E_NET", "stopped before connect");
        HANDLE h = CreateFileW(path.c_str(), GENERIC_READ | GENERIC_WRITE, 0, nullptr,
                               OPEN_EXISTING, flags, nullptr);
        if (h != INVALID_HANDLE_VALUE) {
            emitLog(1, "pipe.connect", 0, "client connected to named pipe");
            return h;
        }
        DWORD e = GetLastError();
        if (e == ERROR_PIPE_BUSY) {
            // 实例全忙：每次最多等 <PIPE_WAIT_MS>，总重试 <=3 次，仍忙按 E_TIMEOUT 退出
            emitLog(2, "pipe.busy", 2, "pipe busy; waiting for an instance", "E_TIMEOUT: ERROR_PIPE_BUSY");
            if (!WaitNamedPipeW(path.c_str(), cfg.pipeWaitMs)) {
                DWORD we = GetLastError();
                mapWinError(we, "WaitNamedPipeW", 2, we == ERROR_SEM_TIMEOUT ? "E_TIMEOUT" : "E_NET");
            }
            if (attempt < kMaxBusyRetries)
                emitLog(1, "pipe.retry", 0, "retry after WaitNamedPipeW");
            continue;
        }
        // DACL 拒绝不重试（匿名、Everyone 或不在白名单）；网络错误按 E_NET 退出 2
        if (e == ERROR_ACCESS_DENIED)
            throw CardError(4, "E_AUTH", "CreateFileW denied by pipe DACL");
        if (e == ERROR_SEM_TIMEOUT)
            throw CardError(2, "E_TIMEOUT", "CreateFileW wait timed out");
        mapWinError(e, "CreateFileW", 2, "E_NET");
    }
    throw CardError(2, "E_TIMEOUT", "ERROR_PIPE_BUSY after max retries");
}
// printUsage：向 stdout 打印本卡参数摘要；仅列本卡用到的选项。
void printUsage() {
    std::printf("SMB named pipe channel (R-C2X-64), lab-only:\n"
                "  --server | --client   role (required)\n"
                "  --config <path>       JSON config (--config > CSKF_* > json > macro)\n"
                "  --host <HOST>         loopback or lab host (default 127.0.0.1; '.' for local)\n"
                "  --pipe-name <NAME>    pipe name (default cskf-lab-pipe)\n"
                "  --pipe-wait-ms <ms>   WaitNamedPipeW timeout (default 5000)\n"
                "  --out-buf / --in-buf <bytes>  server pipe buffers (default 65536)\n"
                "  --allowed-sid <SID>   lab test account SID; rejects Everyone/Anonymous\n"
                "  --max-frame <bytes>   max frame payload (default 1048576)\n"
                "  --log-level <LEVEL>   DEBUG|INFO|WARN|ERROR (default INFO)\n"
                "  --no-sqos / --message-mode / --max-sessions <n> / --rounds <n> / --selftest\n");
}
```
条件：仅在隔离靶场使用；`<HOST>` 为 `.` 时走本地命名管道，为 `127.0.0.1` 或靶场主机名时经 SMB 445 访问 `IPC$`。
检测/噪声：客户端 `CreateFileW` 在客户端主机产生 Sysmon 18（`EventType=ConnectPipe`，`PipeName`/`Image`），远程时还产生到 445 的 TCP 连接与服务端 4624 `LogonType 3`、5140 `IPC$` 访问；`pipe.busy` 会在同一路径上产生多次连接尝试。

### 10. 客户端帧收发与 CloseHandle

本段按清单行顺序完成 `WriteFile` 写 4B 长度 + 帧 → `FlushFileBuffers` → `ReadFile` 读响应 → `CloseHandle`，用 `HandleGuard` 保证所有分支关闭句柄；演示帧只含靶场占位字段，不解析或执行响应中的业务命令。

```cpp
// SMB命名管道远程通道.cpp 第 10/14 段：客户端帧收发与 CloseHandle
// buildDemoFrame：构造不含任务、凭据与真实主机的演示 JSON 帧，仅用于通道回环验证。
std::string buildDemoFrame(const Cfg& cfg, int round) {
    return "{\"demo\":\"smb-pipe\",\"host\":\"" + jsonEscape(cfg.host) +
           "\",\"pipe\":\"" + jsonEscape(cfg.pipeName) +
           "\",\"round\":" + std::to_string(round) + "}";
}
// runClient：建连 -> WriteFile(4B 长度+帧) -> FlushFileBuffers -> ReadFile(响应) -> CloseHandle。
// 返回 0 表示全部 --rounds 轮往返成功；帧非法、校验失败或通道断开抛 CardError。
int runClient(const Cfg& cfg) {
    HANDLE raw = clientConnect(cfg);
    HandleGuard guard(raw);  // 作用域退出时（含异常路径）执行 CloseHandle
    for (int round = 1; round <= cfg.rounds; ++round) {
        std::string req = buildDemoFrame(cfg, round);
        emitLog(0, "frame.send", 0, "sending demo frame", nullptr, nullptr, (int)req.size());
        writeFrame(raw, req, cfg.maxFrame, false);  // 客户端始终以字节模式句柄读写 4B 前缀帧
        // 写后立即 FlushFileBuffers，避免缓冲未下发导致服务端停等读阻塞
        if (!FlushFileBuffers(raw)) mapWinError(GetLastError(), "FlushFileBuffers", 2, "E_NET");
        std::string resp = readFrame(raw, cfg.maxFrame, false);
        if (resp.empty() || resp.size() > cfg.maxFrame)
            throw CardError(3, "E_FRAME", "response frame length invalid");
        emitLog(0, "frame.reply", 0, "response received", nullptr, nullptr, (int)resp.size());
        // 只核对回显标记，不解析、不执行响应中的任何业务字段
        if (resp.find("\"status\":\"ok\"") == std::string::npos)
            throw CardError(3, "E_VERIFY", "response missing status ok");
        emitLog(1, "channel.ok", 0, "frame round-trip ok", nullptr, nullptr, (int)resp.size());
    }
    return 0;
}
```
条件：服务端已按 `<PIPE_NAME>` 与 `<ALLOWED_SID>` 建好管道，客户端账号与 `<ALLOWED_SID>` 匹配；`FlushFileBuffers` 依赖服务端「先读满一帧再回写」的停等顺序。
检测/噪声：无新增独立事件；帧字节经 SMB 写入 `IPC$` 上的命名管道，可用 Zeek `smb_mapping.log`/`smb_files.log` 与 5145 `AccessMask` 观察共享访问，帧内容在 SMB3 加密时不可见。

### 11. 服务端建管道与 ConnectNamedPipe

本段用 `CreateNamedPipeW(L"\\\\.\\pipe\\<PIPE_NAME>", PIPE_ACCESS_DUPLEX, ...)` 建立实例，`<OUT_BUF>`/`<IN_BUF>`/`<PIPE_WAIT_MS>` 与受保护 SDDL 一并传入；首轮加 `FILE_FLAG_FIRST_PIPE_INSTANCE` 防止同名管道被他人抢占。`ConnectNamedPipe` 处理 `ERROR_PIPE_CONNECTED` 与 `ERROR_NO_DATA`，并尽力读取 `GetNamedPipeClientProcessId` 供审计。

```cpp
// SMB命名管道远程通道.cpp 第 11/14 段：服务端建管道与 ConnectNamedPipe
// serverCreateInstance：CreateNamedPipeW 建一个管道实例；firstInstance 为 true 时禁止同名已存在。
// 返回管道句柄；DACL 拒绝或同名占用抛 E_PERM，其它失败按 mapWinError 归类。
HANDLE serverCreateInstance(const Cfg& cfg, bool firstInstance) {
    PipeSecurity sec = createPipeSecurity(cfg.allowedSid);
    // PIPE_ACCESS_DUPLEX 支持双向读写；FILE_FLAG_FIRST_PIPE_INSTANCE 仅首轮设置
    DWORD openMode = PIPE_ACCESS_DUPLEX | (firstInstance ? FILE_FLAG_FIRST_PIPE_INSTANCE : 0);
    DWORD pipeMode = cfg.messageMode ? (PIPE_TYPE_MESSAGE | PIPE_READMODE_MESSAGE)
                                     : (PIPE_TYPE_BYTE | PIPE_READMODE_BYTE);
    std::wstring path = std::wstring(L"\\\\.\\pipe\\") + utf8ToWide(cfg.pipeName);
    HANDLE h = CreateNamedPipeW(path.c_str(), openMode, pipeMode,
                                PIPE_UNLIMITED_INSTANCES, cfg.outBuf, cfg.inBuf,
                                cfg.pipeWaitMs, &sec.sa);
    DWORD e = GetLastError();  // 先保存错误码，LocalFree 可能改写 LastError
    freePipeSecurity(sec);     // CreateNamedPipeW 已复制安全描述符，释放本地副本
    if (h == INVALID_HANDLE_VALUE) {
        if (e == ERROR_ACCESS_DENIED)
            throw CardError(4, "E_PERM", "CreateNamedPipeW denied: name occupied or DACL rejected");
        mapWinError(e, "CreateNamedPipeW", 2, "E_NET");
    }
    emitLog(1, "pipe.create", 0, "named pipe created: pipe=" + cfg.pipeName +
            " sddl=" + sddlPreview(cfg.allowedSid));
    return h;
}
// serverWaitConnect：ConnectNamedPipe 等待客户端；返回是否建立连接并填充 clientPid。
// ERROR_PIPE_CONNECTED 视为成功；ERROR_NO_DATA 返回 false 以便调用方重建实例。
bool serverWaitConnect(HANDLE h, DWORD& clientPid) {
    clientPid = 0;
    if (!ConnectNamedPipe(h, nullptr)) {
        DWORD e = GetLastError();
        if (e == ERROR_PIPE_CONNECTED) {
            // 调用 ConnectNamedPipe 前客户端已连接，属正常成功分支
            emitLog(1, "pipe.connect", 0, "client already connected");
        } else if (e == ERROR_NO_DATA) {
            // 上一客户端已关闭但未断开，本轮放弃该实例并重建
            emitLog(2, "pipe.disconnect", 2, "client closed before ConnectNamedPipe",
                    "E_NET: ERROR_NO_DATA");
            return false;
        } else {
            mapWinError(e, "ConnectNamedPipe", 2, "E_NET");
        }
    }
    // GetNamedPipeClientProcessId 需要客户端带 SECURITY_SQOS_PRESENT；仅作审计，不用于授权判定
    if (!GetNamedPipeClientProcessId(h, &clientPid)) {
        emitLog(2, "client.pid", 0, "client PID unavailable (check SECURITY_SQOS_PRESENT)");
        clientPid = 0;
    }
    return true;
}
```
条件：服务端以管理员权限建管道；`<HOST>` 为远程靶场主机时 TCP 445 可达且 SMB 未被防火墙拦截。
检测/噪声：服务端 `CreateNamedPipeW` 成功产生 Sysmon 17（`EventType=CreatePipe`，`PipeName` 通常为不带 `\\.\pipe\` 前缀的 `<PIPE_NAME>`，`Image`/`ProcessId` 为服务端进程）；客户端连接产生 Sysmon 18。

### 12. 服务端模拟与令牌 SID 白名单校验

本段实现清单行的身份校验链：`ImpersonateNamedPipeClient` → `OpenThreadToken(TOKEN_QUERY, TRUE)` → `GetTokenInformation(TokenUser)` 取用户 SID 与 `<ALLOWED_SID>` 比对 → `TokenGroups` 检查匿名登录 SID → `RevertToSelf`；拒绝匿名（`S-1-5-7`）与 Everyone（`S-1-1-0`），并通过 RAII 保证任何路径都不残留客户端模拟上下文。

```cpp
// SMB命名管道远程通道.cpp 第 12/14 段：服务端模拟与令牌 SID 白名单校验
// ImpersonationGuard：RAII 在任意退出路径（含异常）执行 RevertToSelf，防止服务端以客户端身份继续运行。
struct ImpersonationGuard {
    bool active = false;
    ~ImpersonationGuard() { if (active) RevertToSelf(); }
    ImpersonationGuard(const ImpersonationGuard&) = delete;
    ImpersonationGuard& operator=(const ImpersonationGuard&) = delete;
};
// tokenUserSid：OpenThreadToken 后用 GetTokenInformation(TokenUser) 取用户 SID 文本。
std::string tokenUserSid(HANDLE hToken) {
    DWORD needed = 0;
    // 首次查询缓冲大小；ERROR_INSUFFICIENT_BUFFER 为预期返回
    if (!GetTokenInformation(hToken, TokenUser, nullptr, 0, &needed) &&
        GetLastError() != ERROR_INSUFFICIENT_BUFFER)
        throw CardError(4, "E_AUTH", "TokenUser size query failed");
    std::vector<BYTE> buf(needed);
    if (!GetTokenInformation(hToken, TokenUser, buf.data(), needed, &needed))
        throw CardError(4, "E_AUTH", "GetTokenInformation(TokenUser) failed");
    PTOKEN_USER tu = reinterpret_cast<PTOKEN_USER>(buf.data());
    return sidToString(tu->User.Sid);
}
// tokenHasAnonymousGroup：读取 TokenGroups，检查是否带匿名登录 SID S-1-5-7。
bool tokenHasAnonymousGroup(HANDLE hToken) {
    DWORD needed = 0;
    if (!GetTokenInformation(hToken, TokenGroups, nullptr, 0, &needed) &&
        GetLastError() != ERROR_INSUFFICIENT_BUFFER)
        return false;
    std::vector<BYTE> buf(needed);
    if (!GetTokenInformation(hToken, TokenGroups, buf.data(), needed, &needed))
        return false;
    PTOKEN_GROUPS tg = reinterpret_cast<PTOKEN_GROUPS>(buf.data());
    for (DWORD i = 0; i < tg->GroupCount; ++i)
        if (sidToString(tg->Groups[i].Sid) == "S-1-5-7") return true;
    return false;
}
// authorizeClient：ImpersonateNamedPipeClient -> OpenThreadToken -> SID 白名单 -> RevertToSelf。
// 入参 clientPid 为审计信息；seenSid 输出客户端用户 SID；返回 true 表示授权通过。
bool authorizeClient(HANDLE h, DWORD clientPid, const Cfg& cfg, std::string& seenSid) {
    seenSid.clear();
    if (!ImpersonateNamedPipeClient(h)) {
        DWORD e = GetLastError();
        emitLog(3, "client.rejected", 4, "ImpersonateNamedPipeClient failed",
                ("E_AUTH: Win32 " + std::to_string(e)).c_str());
        return false;
    }
    ImpersonationGuard imp; imp.active = true;
    HANDLE hToken = nullptr;
    // OpenThreadToken 须在模拟期间调用；TRUE 表示打开当前线程自身的模拟令牌
    if (!OpenThreadToken(GetCurrentThread(), TOKEN_QUERY, TRUE, &hToken)) {
        emitLog(3, "client.rejected", 4, "OpenThreadToken failed",
                ("E_AUTH: Win32 " + std::to_string(GetLastError())).c_str());
        return false;
    }
    HandleGuard tg(hToken);
    try {
        seenSid = tokenUserSid(hToken);
        // Everyone 组包含所有已认证用户，故按用户 SID 与匿名组判定，而非拒绝含 S-1-1-0 的组
        if (isForbiddenSid(seenSid) || tokenHasAnonymousGroup(hToken) || seenSid != cfg.allowedSid) {
            std::string err = "E_AUTH: sid=" + seenSid + " not in whitelist";
            emitLog(3, "client.rejected", 4, "client token SID rejected", err.c_str());
            return false;
        }
        emitLog(1, "client.authorized", 0, "client authorized: sid=" + seenSid +
                " client_pid=" + std::to_string(clientPid));
        return true;
    } catch (const CardError& e) {
        emitLog(3, "client.rejected", 4, "client token query failed",
                (std::string("E_AUTH: ") + e.detail).c_str());
        return false;
    }
    return false;  // 不可达：try/catch 已覆盖全部路径，满足编译器返回检查
    // 离开作用域时先关闭令牌句柄，再由 ImpersonationGuard 执行 RevertToSelf
}
```
条件：客户端使用 `SECURITY_SQOS_PRESENT` 时 `GetNamedPipeClientProcessId` 才有值；`SecurityIdentification` 级别已足够 `TOKEN_QUERY` 身份识别，不赋予客户端资源访问权。
检测/噪声：服务端模拟与令牌查询本身不产生 Sysmon 独立事件；失败的匿名/非白名单连接会在服务端留下 4625（远程失败登录）、5140/5145（若已访问 `IPC$`）与本程序 `client.rejected` 日志，管道 ACL 审计可核对 DACL 是否被绕过。

### 13. 服务端会话循环与 DisconnectNamedPipe

本段按 `--max-sessions` 循环执行建管道 → 等待连接 → 鉴权 → `readFrame` → `writeFrame` 回显 → `DisconnectNamedPipe` → `CloseHandle`。鉴权失败只断开当前会话并继续等待；帧长度非法或通道中途断开记 `frame.invalid` 并终止服务端，退出码与短码交给 `main` 统一输出。

```cpp
// SMB命名管道远程通道.cpp 第 13/14 段：服务端会话循环与 DisconnectNamedPipe
// buildResponse：构造固定演示响应 JSON，不含任务、凭据或真实主机。
std::string buildResponse(const Cfg& cfg) {
    return "{\"status\":\"ok\",\"pipe\":\"" + jsonEscape(cfg.pipeName) +
            "\",\"message_mode\":" + (cfg.messageMode ? "true" : "false") + "}";
}
// runServer：按 --max-sessions 服务会话；返回 0 表示达到上限或收到停止信号。
// 帧错误/通道断开抛 CardError(3/2)；鉴权失败断开后继续等待下一连接。
int runServer(const Cfg& cfg) {
    int served = 0;
    for (int session = 0; session < cfg.maxSessions && !g_stop.load(); ++session) {
        HANDLE raw = serverCreateInstance(cfg, session == 0);
        HandleGuard hguard(raw);  // 作用域退出时关闭管道句柄
        DWORD clientPid = 0;
        if (!serverWaitConnect(raw, clientPid)) continue;  // ERROR_NO_DATA：重建实例
        std::string seenSid;
        if (!authorizeClient(raw, clientPid, cfg, seenSid)) {
            // 鉴权失败：断开当前客户端，不计入成功会话，继续等待
            if (!DisconnectNamedPipe(raw))
                emitLog(2, "pipe.disconnect", 2, "DisconnectNamedPipe after rejection failed");
            emitLog(2, "pipe.session.end", 4, "session rejected");
            continue;
        }
        try {
            std::string req = readFrame(raw, cfg.maxFrame, cfg.messageMode);
            if (req.empty() || req.size() > cfg.maxFrame)
                throw CardError(3, "E_FRAME", "request frame length invalid");
            emitLog(0, "frame.recv", 0, "request frame received", nullptr, nullptr, (int)req.size());
            std::string resp = buildResponse(cfg);
            writeFrame(raw, resp, cfg.maxFrame, cfg.messageMode);
            // 服务端先读满一帧再回写，停等顺序不会与客户端 FlushFileBuffers 互锁
            if (!FlushFileBuffers(raw)) mapWinError(GetLastError(), "FlushFileBuffers", 2, "E_NET");
            emitLog(1, "pipe.echo", 0, "response frame written", nullptr, nullptr, (int)resp.size());
            ++served;
        } catch (const CardError& e) {
            // 帧错误或通道中途断开：先记日志并断开，再向上抛给 main 归类退出码
            emitLog(2, "frame.invalid", e.code, "session aborted", e.shortCode.c_str());
            if (!DisconnectNamedPipe(raw)) { /* 对端已关闭时忽略该错误 */ }
            throw;
        }
        // 正常结束：DisconnectNamedPipe 后句柄由 HandleGuard 关闭，下轮重建实例
        if (!DisconnectNamedPipe(raw)) {
            DWORD e = GetLastError();
            if (e != ERROR_PIPE_NOT_CONNECTED) mapWinError(e, "DisconnectNamedPipe", 2, "E_NET");
        }
        emitLog(1, "pipe.session.end", 0, "session finished", nullptr, nullptr, 0, served);
    }
    emitLog(1, "pipe.stop", 0, "server stopped: sessions=" + std::to_string(served));
    return 0;
}
```
条件：每轮会话结束都重建管道实例，使 SDDL 重新生效且不受上一轮连接状态影响；`--max-sessions` 限制靶场运行轮数。
检测/噪声：每次建管道产生 Sysmon 17，每次客户端连接产生 Sysmon 18；远程场景在服务端可见 4624 `LogonType 3` 与 5140 `IPC$` 访问，会话结束无额外系统事件。

### 14. 停止信号、wmain 入口与异常兜底

本段关闭匿名命名空间，给出 Ctrl+C/Ctrl+Break 处理（首轮置停止标志，阻塞等待中再次按下交还默认处理）与 `wmain` 分发：`--help` 打印用法、`--selftest` 只读合并配置并校验 SDDL、`--server`/`--client` 进入相应流程；`CardError` 与标准异常统一写 `fatal` 并返回 D02 退出码 0–4。

```cpp
}  // namespace —— 以下入口函数须位于全局作用域供 CRT 启动例程调用
// onCtrlSignal：首轮 Ctrl+C/Ctrl+Break 置 g_stop 并返回 TRUE，让分片读写检查点收尾；
// 若已在停止中再次按下返回 FALSE 交还默认处理，避免阻塞 ConnectNamedPipe 时无法退出。
BOOL WINAPI onCtrlSignal(DWORD type) {
    (void)type;
    if (g_stop.exchange(true)) return FALSE;
    return TRUE;
}
// wmain：UTF-16 入口；解析参数、合并配置、按模式分发；异常统一记 fatal 并返回 0–4。
int wmain(int argc, wchar_t** argv) {
    try {
        Cfg cfg;
        std::map<std::string, std::string> cli;
        parseArgs(argc, argv, cfg, cli);
        g_isServer = cfg.isServer;
        if (cfg.help) { printUsage(); return 0; }
        std::string level = loadConfig(cfg, cli);
        emitLog(1, "config.loaded", 0, "config loaded: log_level=" + level);
        if (cfg.selftest) {
            // 只构造并释放安全描述符，不创建管道、不监听、不建连
            PipeSecurity sec = createPipeSecurity(cfg.allowedSid);
            freePipeSecurity(sec);
            emitLog(1, "selftest.ok", 0, "config and SDDL check passed: pipe=" + cfg.pipeName);
            return 0;
        }
        SetConsoleCtrlHandler(onCtrlSignal, TRUE);
        return cfg.isServer ? runServer(cfg) : runClient(cfg);
    } catch (const CardError& e) {
        emitLog(3, "fatal", e.code, "aborted", (e.shortCode + ": " + e.detail).c_str());
        return e.code;
    } catch (const std::exception& e) {
        emitLog(3, "fatal", 2, "aborted: unexpected exception",
                (std::string("E_INTERNAL: ") + e.what()).c_str());
        return 2;
    } catch (...) {
        emitLog(3, "fatal", 2, "aborted: unknown exception", "E_INTERNAL: unknown exception");
        return 2;
    }
}
```
条件：`--selftest` 在 `SetConsoleCtrlHandler` 之前返回，不创建任何管道对象；`wmain` 需 `/DUNICODE /D_UNICODE` 与 MSVC x64 运行时。
检测/噪声：`--help` 与 `--selftest` 不产生管道或 SMB 行为；实际运行产生 Sysmon 1（ProcessCreate，`CommandLine` 含 `--server`/`--client`/`--pipe-name`）与 `fatal`/`channel.ok` 等程序日志。

## 预期行为与失败分支

正常服务端链路：`--server --selftest` 只读合并配置并校验 SDDL → `CreateNamedPipeW` 建管道（`pipe.create`）→ `ConnectNamedPipe` 等待（`pipe.connect`）→ `GetNamedPipeClientProcessId` 取 PID（`client.pid`）→ `ImpersonateNamedPipeClient`/`OpenThreadToken` 校验 SID 白名单（`client.authorized`）→ `RevertToSelf` → `readFrame` 读 4B 长度 + 演示帧（`frame.recv`）→ `writeFrame` + `FlushFileBuffers` 回显（`pipe.echo`）→ `DisconnectNamedPipe`（`pipe.session.end`）→ 达 `--max-sessions` 后退出 0（`pipe.stop`）。正常客户端链路：`--client` 建连（`pipe.connect`）→ `writeFrame` + `FlushFileBuffers`（`frame.send`）→ `readFrame`（`frame.reply`/`channel.ok`）→ `CloseHandle` 并退出 0。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help`；`--server --selftest` 或 `--client --selftest` | 打印用法或只读合并配置、校验占位符与 SDDL 生成；不创建管道、不建连 | 0 | `E_OK` |
| 服务端完成 `--max-sessions` 会话或停止中退出；客户端完成 `--rounds` 轮往返 | 断开并关闭全部句柄，释放安全描述符，退出 0 | 0 | `E_OK`（`pipe.stop`/`channel.ok`） |
| 未知参数、选项缺值、重复开关、模式未指定；显式 `--config` 不存在；数值越界；`<HOST>` 非回环/私网/`.lab.test`；`<PIPE_NAME>` 非法；`<ALLOWED_SID>` 格式错或为 `S-1-1-0`/`S-1-5-7` | 建管道或建连前拒绝 | 1 | `E_ARG`（`fatal`） |
| 配置文件 BOM、非法 UTF-8、语法错、重复键、顶层非对象、超 1 MiB；JSON 字段类型不符；环境变量非十进制；SDDL 转换失败 | 配置层拒绝，不创建管道 | 3 | `E_JSON` / `E_VERIFY`（`fatal`） |
| 配置文件读取被拒；同名管道被占用（`FILE_FLAG_FIRST_PIPE_INSTANCE` 触发 `ERROR_ACCESS_DENIED`）；DACL 被拒；`--allowed-sid` 无权限生成描述符 | 不连接、不回显 | 4 | `E_PERM`（`fatal`） |
| 客户端 `CreateFileW` 返回 `ERROR_ACCESS_DENIED`（DACL 不含当前账号、匿名或白名单不匹配） | 不重试，立即退出 | 4 | `E_AUTH`（`fatal`） |
| 服务端模拟后 `OpenThreadToken`/`GetTokenInformation` 失败、用户 SID 为 `S-1-5-7` 或 `S-1-1-0`、`TokenGroups` 含匿名 SID 或 SID 不等于 `<ALLOWED_SID>` | `RevertToSelf` 后 `DisconnectNamedPipe`，继续等待下一客户端（不计成功会话） | 服务端继续运行 | `E_AUTH`（`client.rejected`、`pipe.session.end`） |
| `ERROR_PIPE_BUSY` 时 `WaitNamedPipeW(<PIPE_WAIT_MS>)` 等待并重试 ≤3 次仍忙，或 `ERROR_SEM_TIMEOUT` | 不再重试，关闭句柄并退出 | 2 | `E_TIMEOUT`（`pipe.busy`、`pipe.retry`、`fatal`） |
| 管道不存在、SMB 445 不可达、连接重置、读写中途断开、`ERROR_NO_DATA`、`FlushFileBuffers` 失败 | 客户端 `CloseHandle` 退出；服务端断开会话并按 `frame.invalid` 退出 | 2 | `E_NET`（`frame.invalid`、`fatal`） |
| 帧长度 `N=0` 或 `N > <MAX_FRAME>`；消息模式收到长度与字节数不符；响应缺少 `"status":"ok"` | 断开管道，不读取、不回显超长载荷 | 3 | `E_FRAME` / `E_VERIFY`（`frame.invalid`、`fatal`） |
| `CreateNamedPipeW` 参数非法（如把 `PIPE_REJECT_REMOTE_CLIENTS` 误放进 `dwOpenMode`） | 建管道前拒绝 | 1 | `E_ARG`（`fatal`） |
| 服务端阻塞在 `ConnectNamedPipe` 时按 Ctrl+C，随后再次按下 | 首轮置 `g_stop` 并返回 TRUE；阻塞中再次按下交还默认处理立即终止，管道对象随进程退出关闭 | 0 或被终止 | `pipe.stop` 或进程终止（无清理日志） |

## 对应检测观测

以下观测点按库内 [Windows 审计与 Sysmon 检测映射](../../../../检测响应/检测工程与证据/Windows审计与Sysmon/检测映射.md)、[网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)、[横向移动机制检测映射](../../../网络与内网移动/横向移动机制/检测映射.md)、[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 与 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 整理；本卡只做文档核对，未在实机采集事件，事件号与字段名以目标 Windows 版本 manifest 为准，规则名与阈值**写卡时回填**。

- **Sysmon 17/18（PipeEvent）**：日志通道 `Applications and Services Logs → Microsoft → Windows → Sysmon → Operational`，时间 UTC。事件 17 在命名管道服务端对象创建时生成（第三方 Sysmon Community Guide 记 `EventType=CreatePipe`），事件 18 在客户端连接时生成（`EventType=ConnectPipe`）；两者都带 `RuleName`、`UtcTime`、`ProcessGuid`、`ProcessId`、`PipeName`、`Image`。对应本卡：服务端 `CreateNamedPipeW` 成功产生 17，客户端 `CreateFileW` 产生 18，`PipeName` 通常是不带 `\\.\pipe\` 前缀的 `<PIPE_NAME>`（以实际采集为准）。本卡默认管道名 `cskf-lab-pipe` 不是真实工具固定特征，应与 Sysmon 1（`ProcessCreate` 的 `CommandLine` 可见 `--server`/`--client`/`--pipe-name`/`--allowed-sid`）、`Image`、`ProcessGuid` 在同机时间线上关联；远程时 `PipeName` 只在各自主机出现，跨主机关联依靠 4624/5140 与 445 流量。对应规则名与阈值**写卡时回填**；库内规则样例见 [olafhartong 模块化 Sysmon 配置 `17_18_pipe_event`](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/17_18_pipe_event/include_all.xml)。Sysmon 17/18 属中高噪声事件（数据库、Exchange、浏览器与系统服务大量使用命名管道），应先按环境基线排除已知系统管道。
- **安全日志 5140/5145 与 4624 `LogonType 3`（仅远程 SMB）**：远程客户端经 `\\<HOST>\pipe\<PIPE_NAME>` 访问时走 TCP 445 与 `IPC$`。服务端首次访问共享产生 5140（`Audit File Share`，`ObjectType=File`、`ShareName` 为 `\\<HOST>\IPC$`、`AccessMask`、`SubjectLogonId` 与 4624 对应，每会话通常只记一次）；开启「审核详细文件共享」后产生 5145（`Audit Detailed File Share`，`RelativeTargetName` 可含 `pipe\<PIPE_NAME>`、`AccessMask`、`IpAddress`/`IpPort`、`SubjectLogonId`，用于观察具体命名管道访问与权限位）。网络登录产生 4624 `LogonType 3`（`TargetUserName`、`IpAddress`、`IpPort`、`AuthenticationPackageName`、`LogonProcessName`；Kerberos 登录一般不含工作站名与 TCP/IP 明细，NTLM 通常不含工作站名）；认证失败与被拒尝试产生 4625 `LogonType 3`。以上需先启用对应审核子类别，未启用时无事件，不能据「无 5145」判无行为。对应Sigma/狩猎规则名与阈值**写卡时回填**。
- **服务端管道 ACL 审计**：本卡 DACL 核心为 `D:P(A;;GA;;;<ALLOWED_SID>)` 并前置 `(D;;GA;;;AN)`，`D:P` 阻断继承，既不授予 Everyone（`S-1-1-0`）也不授予 Anonymous（`S-1-5-7`），且服务端在模拟后再次校验令牌 User SID 与匿名组。核对方式：查看服务端 `pipe.create` 日志中的 SDDL 摘要，结合 5145 的 `AccessMask`、4625 失败登录与对象访问审计；若需要针对单个管道对象的 4663 读写审计，须另行在管道对象上配置 SACL（本卡只设 DACL，不设 SACL）。可用 Sysinternals `accesschk.exe -a \\.\pipe\<PIPE_NAME>`（第三方工具，不在 D02 依赖基线内）在靶场核对实际有效权限。对应审计规则名与阈值**写卡时回填**。
- **网络侧 SMB 观测**：客户端到服务端 TCP 445 连接可见于防火墙 5156（若启用筛选平台日志）、Sysmon 3（默认禁用，需按 445 选择性开启）与 Zeek `conn.log`/`smb_mapping.log`/`smb_files.log`；库内 [网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md) 第 1 节列出 `smb.named_pipe`（`svcctl`/`atsvc`/`samr` 等已知管道名）与 DCERPC 规则方向，本卡自定义管道名不命中这类固定名称规则，宜按「445 连接 → 4624 Type 3 → 5140 `IPC$` → 5145 命名管道 → 17/18 与进程树」做跨层关联。SMB3 加密会隐藏管道名与帧内容，须以端点遥测补盲。对应规则名与阈值**写卡时回填**。
- **进程侧噪声**：Sysmon 1（ProcessCreate）记录 `SMB命名管道远程通道.exe` 的 `Image`、`CommandLine`、`User`、`ParentImage`，与 4688（含命令行时）互为旁证；Sysmon 7（ImageLoad）仅系统 DLL（`kernel32.dll`、`advapi32.dll` 等），无独特加载特征；Sysmon 11 在放置可执行文件、配置文件或日志重定向文件时出现。程序不写注册表、不建服务与计划任务。
- **ATT&CK 回填**：`T1021.002`（Remote Services: SMB/Windows Admin Shares，<https://attack.mitre.org/techniques/T1021/002/>；页面以 SMB 与管理共享 `C$`/`ADMIN$`/`IPC$` 为主要描述，命名管道经 SMB `IPC$` 传输属相邻引用，不作为页面原文表述），库内映射见 [网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md) 第 1 节；上游用例原文见 [atomic-red-team T1021.002](../../../../安全开发/公开漏洞分析/初始访问与多阶段利用/上游原文/atomic-red-team/atomics/T1021.002/T1021.002.md)（仅链接）。库内针对本卡的 Sigma/狩猎规则命中条件与精确字段映射**写卡时回填**。

## 清理与回滚

- 程序内清理：`HandleGuard` 在所有成功与异常分支执行 `CloseHandle`；`freePipeSecurity` 用 `LocalFree` 释放 SDDL 生成的安全描述符；`ImpersonationGuard` 在鉴权结束或异常时执行 `RevertToSelf`；服务端每会话结束调用 `DisconnectNamedPipe`，`--max-sessions` 到达或首轮 Ctrl+C 置 `g_stop` 后写 `pipe.stop` 并退出 0。若阻塞在 `ConnectNamedPipe` 时无法响应首轮 Ctrl+C，再次按下交还默认处理立即终止，内核随进程退出关闭管道句柄。
- 环境回滚：本卡不安装服务、不写注册表、不建计划任务、不修改系统 ACL；最后一个管道句柄关闭后 `\\.\pipe\<PIPE_NAME>` 自动消失。若自建服务端进程残留，在隔离靶场用 `taskkill /IM SMB命名管道远程通道.exe /F` 结束（仅针对本卡自建进程），再用 `[System.IO.Directory]::GetFiles('\\.\pipe\')` 核对 `<PIPE_NAME>` 已不存在。
- 删除测试产物：删除编译产物 `SMB命名管道远程通道.exe`、`.obj`、临时 `cskf.json`、重定向的 `stderr` JSONL 日志；确认仓库与工作目录只保留本卡 Markdown，无二进制、日志或配置残留。
- 恢复审核与环境变量：若采集前临时启用「审核文件共享」「审核详细文件共享」或 Sysmon 17/18 配置，先以 `auditpol /backup /file:<BACKUP_FILE>` 留基线、测试后用 `auditpol /restore /file:<BACKUP_FILE>` 恢复并停掉自建 ETW 会话，删除采集到的 `.evtx`/`.etl` 副本；清除测试 shell 的 `CSKF_*` 变量（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_HOST CSKF_PIPE_NAME CSKF_PIPE_WAIT_MS CSKF_OUT_BUF CSKF_IN_BUF CSKF_ALLOWED_SID CSKF_MAX_FRAME CSKF_LOG_LEVEL`）。
- 复验方法：运行 `SMB命名管道远程通道.exe --server --selftest` 与 `--client --selftest` 均退出 0；`jq -e . cskf.json >/dev/null` 通过（若仍保留配置）；核对 `<PIPE_NAME>` 不在管道列表、无本卡进程残留、`Get-ChildItem Env:CSKF_*` 为空且审核策略与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元与收尾四节、写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4、错误短码与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-64 需求行与交付约定；本次按任务限制只写本卡文件，未改清单与 README）。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03：第 2 节 4 字节大端长度前缀帧与异常处理、第 4.2 节命名管道默认 `length-prefix`）、[命名管道 P2P 通信](../channel/命名管道P2P.md)（R-C2X-07：本机与远程 SMB 调用链、SDDL、消息模式与检测观测对照）。
- [Windows 审计与 Sysmon 检测映射](../../../../检测响应/检测工程与证据/Windows审计与Sysmon/检测映射.md)、[网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)、[横向移动机制检测映射](../../../网络与内网移动/横向移动机制/检测映射.md)、[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 与 [olafhartong 模块化 Sysmon 配置 `17_18_pipe_event`](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/17_18_pipe_event/include_all.xml)（事件号、字段与规则方向）。

### 官方文档与标准

| 标题 | 发布者 | 原始地址 | 版本/核对内容 | 许可 |
| --- | --- | --- | --- | --- |
| CreateFileW function (fileapi.h) | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew> | 命名管道客户端用法、`OPEN_EXISTING`、`SECURITY_SQOS_PRESENT`、`ERROR_PIPE_BUSY` 与 `ERROR_FILE_NOT_FOUND` | 文档 CC BY 4.0 |
| CreateNamedPipeW function (winbase.h) | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-createnamedpipea> | `PIPE_ACCESS_DUPLEX`、`PIPE_TYPE_BYTE`/`PIPE_TYPE_MESSAGE`、`PIPE_UNLIMITED_INSTANCES`、`FILE_FLAG_FIRST_PIPE_INSTANCE`、`PIPE_REJECT_REMOTE_CLIENTS` 位置 | 文档 CC BY 4.0 |
| ConnectNamedPipe / WaitNamedPipeW / DisconnectNamedPipe / FlushFileBuffers | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/namedpipeapi/nf-namedpipeapi-connectnamedpipe> ；<https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-waitnamedpipea> ；<https://learn.microsoft.com/en-us/windows/win32/api/namedpipeapi/nf-namedpipeapi-disconnectnamedpipe> ；<https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-flushfilebuffers> | `ERROR_PIPE_CONNECTED`、`ERROR_NO_DATA`、`ERROR_SEM_TIMEOUT` 与同步读写顺序 | 文档 CC BY 4.0 |
| ImpersonateNamedPipeClient / GetNamedPipeClientProcessId / OpenThreadToken / GetTokenInformation | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/namedpipeapi/nf-namedpipeapi-impersonatenamedpipeclient> ；<https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getnamedpipeclientprocessid> ；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-openthreadtoken> ；<https://learn.microsoft.com/en-us/windows/win32/api/securitybaseapi/nf-securitybaseapi-gettokeninformation> | 模拟级别与 `SECURITY_SQOS_PRESENT` 前提、`TOKEN_QUERY`、`TokenUser`/`TokenGroups`、`RevertToSelf` | 文档 CC BY 4.0 |
| ConvertStringSecurityDescriptorToSecurityDescriptorW / SDDL | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/sddl/nf-sddl-convertstringsecuritydescriptortosecuritydescriptorw> ；<https://learn.microsoft.com/en-us/windows/win32/secauthz/security-descriptor-string-format> | SDDL `D:P`、`(D;;GA;;;AN)`、`(A;;GA;;;SID)`、`SDDL_REVISION_1` 与 `LocalFree` | 文档 CC BY 4.0 |
| Sysmon 与 Sysmon 事件（17/18 PipeEvent） | Microsoft（Sysinternals） | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> ；<https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | 事件 17/18 命名管道创建与连接，日志通道 `Microsoft-Windows-Sysmon/Operational`，时间 UTC | 文档与工具许可见对应页面 |
| Windows Security Auditing（5140/5145/4624/4625/5156） | Microsoft | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/audit-and-advanced-threat-protection/windows-security-auditing> | 文件共享、详细文件共享、网络登录与筛选平台事件字段 | 文档 CC BY 4.0 |
| Windows SDK 下载与 MSVC 工具集 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（VS 2022 17.x，实际版本以卡内 `cl` 输出为准，依 D02 第 8 节基线） | 官方文档与工具许可见对应页面 |
| RFC 8259：The JavaScript Object Notation (JSON) Data Interchange Format | IETF | <https://www.rfc-editor.org/rfc/rfc8259> | STD 90，2017-12；UTF-8、对象键与转义规则 | IETF Trust 许可 |
| MITRE ATT&CK：T1021.002 Remote Services: SMB/Windows Admin Shares | The MITRE Corporation | <https://attack.mitre.org/techniques/T1021/002/> | 页面版本以官方站点为准；SMB 与管理共享横向移动技术编号 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、Win32 API 名称、事件编号、SID、ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；第三方 Sysmon Community Guide 与 Sysinternals 工具未复制源码或正文，其使用遵守原许可。文中不包含真实 C2 地址、令牌、凭据、密钥、真实账号 SID 与真实主机名；示例时间戳、SID、管道名与日志均为虚构靶场值。证据状态：`文档核对`（未编译、未运行、未采集实机事件）。

取得日期：2026-12-23（本卡撰写；官方依赖基线沿用 D02 第 8 节 2026-12-22 核对结果）。