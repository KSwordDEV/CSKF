# UDP beacon 与重传/去重层（R-C2X-65）

语言/运行时：C++17（MSVC x64，WinSock2 同步 API，单文件含 client/server 两种角色） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：MSVC 19.3x（VS 2022 17.x）、Windows SDK 10.0.22621（`winsock2.h`、`ws2tcpip.h`、`ws2_32.lib`） ｜ 前提与权限：仅已授权隔离靶场；本地回环 `<C2_HOST>:<C2_PORT>` UDP 可达，普通用户权限；防火墙仅临时放行靶场出站/入站 UDP ｜ 动作：客户端 `socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP)` → `sendto` 帧头 version(1B)+type(1B)+session(4B)+seq(4B)+ack(4B)+nonce(4B)+len(2B)+payload+CRC32(4B) → `select` 等 `<UDP_TIMEOUT_MS>` → `recvfrom` → 校验 version/session/CRC → 更新累积 ack 与 64 位去重位图 → 发送窗口 `<WINDOW_SIZE>`、RTO 从 `<RTO_MIN_MS>` 指数退避到 `<RTO_MAX_MS>`、每帧最多 `<MAX_RETX>` 次重传；`type=FRAG` 带 frag_id(4B)+total(2B)+index(2B)，重组超时 `<REASM_TIMEOUT_S>` 丢弃；服务端同结构 UDP socket 维护 (session, seq) 状态表，重复 seq 仅回 ACK 不重复交付 ｜ 占位符：`<C2_HOST>`、`<C2_PORT>`、`<UDP_TIMEOUT_MS>`、`<WINDOW_SIZE>`、`<RTO_MIN_MS>`、`<RTO_MAX_MS>`、`<MAX_RETX>`、`<REASM_TIMEOUT_S>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡给出 UDP beacon 传输层的完整单文件实现，覆盖帧编解码、CRC32 校验、发送窗口与指数退避重传、累积 ACK、64 位去重位图、分片与超时重组，以及服务端按 `(session, seq)` 维护的状态表。程序通过 `--role client` / `--role server` 在同一可执行文件中切换客户端与服务端：客户端发送带递增 `seq` 的演示载荷并等待 ACK，服务端对每个新 `seq` 只交付一次、重复 `seq` 只回 ACK 不重复交付，`type=FRAG` 的载荷在收齐全部分片后重组，并在 `<REASM_TIMEOUT_S>` 超时后丢弃缓冲。

边界：只用于本机回环或已授权的隔离靶场自建 UDP 服务端。源码默认只指向 `127.0.0.1`、`8443` 与测试会话 `a1b2c3d4`，不写真实 C2 地址、公网 IP、令牌、凭据与密钥。载荷是确定性 ASCII 演示串（可含随机 `nonce`/`frag_id`），程序**不执行命令、不创建进程、不写载荷文件、不落盘正文**；服务端不解释业务载荷。UDP 没有连接语义，本卡的重传、累积 `ack`、去重与重组均为应用层实现，不是 D03 的 TCP 长度前缀封装；若要把 D03 信封放进本通道，可把信封 JSON 作为 `DATA`/`FRAG` 的 payload 承载，外层短码、配置注入与日志字段仍沿用 D02。

配置注入、JSON Lines 日志、退出码与短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元分段与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)；帧与分片口径参考 [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）。本卡为静态撰写与文档核对，**未编译、未运行、未在真实网络或 EDR 下采集事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **帧布局与长度字段**。每张 UDP 数据报恰好承载一帧，所有多字节整数用网络序（大端）：偏移 0 `version`(1B，固定 `1`) → 1 `type`(1B，`1=DATA`、`2=ACK`、`3=FRAG`) → 2 `session`(4B) → 6 `seq`(4B，从 1 开始递增) → 10 `ack`(4B，发送方看到的累积确认序号) → 14 `nonce`(4B) → 18 `len`(2B，**只计 payload 长度**) → 20 `payload`(`len` 字节) → `20+len` 起 4B 大端 CRC32。总长 `24+len` 字节，最小帧 `len=0` 为 24 字节；`len > 1024`、实际数据报长度与 `24+len` 不符按 `E_FRAME` 拒绝；版本不是 `1` 按 `E_VERSION`，CRC32 不符按 `E_VERIFY`，未知 `type` 按 `E_TYPE`。CRC32 用反射多项式 `0xEDB88320` 覆盖 `[0, 20+len)`，即含头部与 payload、不含尾部 4 字节自身。
2. **WinSock 收发与超时**。客户端 `socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP)` 后不 `connect`，首次 `sendto` 自动分配临时端口；服务端同结构 socket 解析 `<C2_HOST>:<C2_PORT>` 后 `bind`。客户端每轮先用单调时钟判定是否到期重传，再 `select` 等待可读或超时（`timeout` 取“`<UDP_TIMEOUT_MS>` 与最近 RTO 剩余时间中的较小值”，因此单次等待不超过 `<UDP_TIMEOUT_MS>`）；可读后循环 `recvfrom` 并以零超时 `select` 排空队列。UDP socket 在未连接时也可能因对端 ICMP 端口不可达返回 `WSAECONNRESET`，卡内记 `WARN`/`DEBUG` 后继续等待重传超时，不当作 0 字节成功。
3. **窗口、RTO 退避与同帧重传**。每个发送中的帧占一个窗口槽，`inflight.size() < <WINDOW_SIZE>` 时才从待发队列取下一帧并分配 `seq`、`nonce` 与编码后的完整字节；`<WINDOW_SIZE>` 范围 1–64，与 64 位去重/选择性确认位图对齐。首次发送使用 `RTO=<RTO_MIN_MS>`，到期未确认则**重发同一份编码字节**（`seq`、`nonce`、CRC 全部不变），`retries` 加 1，下一次 RTO 翻倍并封顶 `<RTO_MAX_MS>`；当某帧已完成 `<MAX_RETX>` 次重传后再次到期仍未确认，记 `frame.retx_failed`（`rc=2`、`E_TIMEOUT`）并退出 2。默认 `UDP_TIMEOUT_MS=200`、`RTO_MIN_MS=200`、`RTO_MAX_MS=4000`、`WINDOW_SIZE=8`、`MAX_RETX=3`。
4. **累积 ACK、64 位去重位图与选择性确认**。接收端为每个 `session` 维护 `nextSeq`（尚未连续收到的最小序号，累积 `ack = nextSeq - 1`）和 64 位位图：位 `i` 表示 `seq = nextSeq + i` 已收到。收到 `seq < nextSeq` 或对应位已置 1 的帧判为重复，**不交付、不推进状态**，仍回当前 ACK；`seq - nextSeq >= 64` 超出位图窗口，记 `dedup.out_of_window` 并丢弃；新帧置位、交付/送重组，然后只要位 0 为 1 就右移并递增 `nextSeq`。ACK 帧 `ack` 字段是累积确认，payload 固定 8 字节大端位图，位 `i` 表示 `seq = ack + 1 + i` 已收到；发送端据此移除已被累积确认或选择性确认的窗口帧再补发新帧。
5. **FRAG 分片、重组与超时**。应用消息超过 `kFragChunk=512` 字节时按固定 512 字节切片，`total=ceil(len/512)`（上限 256 片），每片 `FRAG` 的 payload 为 `frag_id`(4B)+`total`(2B)+`index`(2B)+切片字节，整片仍是一个独立 `seq` 帧，享受同样的窗口、ACK、重传与去重；`total=1` 也可用 `DATA` 不切片。接收端按 `frag_id` 维护分片缓冲与 `got[]` 完成标志，同一 `frag_id` 的 `total` 与首片不一致时丢弃并不确认该 `seq`（记 `frag.conflict`，`E_FRAG`）；每次收到帧与空闲 `select` 超时都会清理超过 `<REASM_TIMEOUT_S>` 的缓冲并记 `reasm.timeout`（`rc=2`、`E_TIMEOUT`，不退出进程）。重组完成按 `index 0..total-1` 拼接后作为一条应用消息交付一次；完成后迟到的同 `seq` 帧被去重拦截，迟到的新 `seq` 片会建新缓冲并在超时后再次丢弃。
6. **配置与可观测约定**。10 项占位符按「命令行参数 > `CSKF_*` 环境变量 > JSON 字段（`--config`/`CSKF_CONFIG`，默认 `./cskf.json`）> 编译期默认宏」合并，其中 `<UDP_TIMEOUT_MS>`、`<WINDOW_SIZE>`、`<RTO_MIN_MS>`、`<RTO_MAX_MS>`、`<MAX_RETX>`、`<REASM_TIMEOUT_S>` 为需求行指定的传输参数，D02 第 2 节未列项，JSON 字段名、环境变量与编译期宏按 D02 同一命名规则在卡内声明。JSON 语法错、BOM、非 UTF-8、重复键退出 3（`E_JSON`），字段类型不符退出 3（`E_VERIFY`），数值越界/格式非法/令牌式真实值不参与退出 1（`E_ARG`）。`component` 固定 `udp-transport`；线上 4 字节 `session` 在日志 `session_id` 中零扩展为 16 位小写十六进制（如 `a1b2c3d4` → `00000000a1b2c3d4`），未知/非法帧写空串；不打印完整载荷，只记长度与序号。

## 配置、占位符与日志

占位符按 D02 第 2 节与四层注入；六项传输参数按同一映射规则在卡内声明（D02 未列出，故同时写清类型与范围）。本卡自有程序选项仅命令行使用：`--role client|server`（默认 `client`）、`--frames <1..64>`（默认 4）、`--payload-bytes <16..8192>`（默认 64，大于 512 自动走 `FRAG`）、`--session <1..8 位十六进制，非 0>`（默认 `a1b2c3d4`）、`--beacon-interval-ms <0..60000>`（默认 0 = 立即连续入队；大于 0 时按周期逐条入队，用于验证周期定长 UDP 包）、`--selftest`、`--help`。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，`./cskf.json` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | 可选 JSON 配置；`--config` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 |
| `<LOG_LEVEL>` | enum，`INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | 日志过滤级别，低于该级别不写 |
| `<C2_HOST>` | host，`127.0.0.1` | `c2_host` | `CSKF_C2_HOST` | `CSKF_C2_HOST_DEFAULT` | 客户端目标/服务端绑定地址，IPv4 或主机名；默认回环 |
| `<C2_PORT>` | uint16，`8443`，1–65535 | `c2_port` | `CSKF_C2_PORT` | `CSKF_C2_PORT_DEFAULT` | 客户端目标/服务端监听 UDP 端口 |
| `<UDP_TIMEOUT_MS>` | uint32 毫秒，`200`，50–60000 | `udp_timeout_ms` | `CSKF_UDP_TIMEOUT_MS` | `CSKF_UDP_TIMEOUT_MS_DEFAULT` | `select` 单次等待上限；重传判定在每次返回后按 RTO 执行 |
| `<WINDOW_SIZE>` | uint32，`8`，1–64 | `window_size` | `CSKF_WINDOW_SIZE` | `CSKF_WINDOW_SIZE_DEFAULT` | 最大未确认在途帧数，与 64 位位图对齐 |
| `<RTO_MIN_MS>` | uint32 毫秒，`200`，10–10000 | `rto_min_ms` | `CSKF_RTO_MIN_MS` | `CSKF_RTO_MIN_MS_DEFAULT` | 首次重传等待时间 |
| `<RTO_MAX_MS>` | uint32 毫秒，`4000`，≥ `<RTO_MIN_MS>` 且 ≤60000 | `rto_max_ms` | `CSKF_RTO_MAX_MS` | `CSKF_RTO_MAX_MS_DEFAULT` | 指数退避封顶值 |
| `<MAX_RETX>` | uint32，`3`，0–10 | `max_retx` | `CSKF_MAX_RETX` | `CSKF_MAX_RETX_DEFAULT` | 单帧最多重传次数，超过按 `E_TIMEOUT` 退出 2 |
| `<REASM_TIMEOUT_S>` | uint32 秒，`10`，1–300 | `reasm_timeout_s` | `CSKF_REASM_TIMEOUT_S` | `CSKF_REASM_TIMEOUT_S_DEFAULT` | 分片缓冲自首片到达起的存活秒数，超时丢弃 |

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON；不含真实令牌、凭据与主机信息）：

```json
{
  "c2_host": "127.0.0.1",
  "c2_port": 8443,
  "udp_timeout_ms": 200,
  "window_size": 8,
  "rto_min_ms": 200,
  "rto_max_ms": 4000,
  "max_retx": 3,
  "reasm_timeout_s": 10,
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用，测试后删除，不提交入库；`udp_timeout_ms`、`window_size` 等六项按本卡约定映射，两端须使用同一 `c2_host`/`c2_port` 与 `session`。
检测/噪声：读取配置不产生网络包；`config.loaded` 只记合并后的角色、地址、端口与参数，不打印配置原文或载荷。

日志写 `stderr`，按 D02 第 4 节输出 JSON Lines：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（`udp-transport`）、`event`、`session_id`（16 位小写十六进制或空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字节）；可选 `err`、`remote_addr`（`IP:端口`）、`bytes`、`duration_ms`。事件名：`config.loaded`、`selftest.ok`、`fatal`、`client.start`、`client.done`、`client.stop`、`server.start`、`server.stop`、`frame.sent`、`frame.retransmit`、`frame.retx_failed`、`ack.recv`、`ack.sent`、`frame.reject`、`frame.session_mismatch`、`frame.deliver`、`frag.accept`、`frag.conflict`、`reasm.complete`、`reasm.timeout`、`dedup.hit`、`dedup.out_of_window`、`session.new`、`net.recv_failed`。

一条虚构的成功/重传流程日志示例（时间戳、序号为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"udp-transport","event":"frame.sent","session_id":"00000000a1b2c3d4","task_id":"","rc":0,"msg":"seq=1 type=DATA window=1/8","remote_addr":"127.0.0.1:8443","bytes":88}
{"ts":"2026-12-23T08:00:00.324Z","level":"WARN","component":"udp-transport","event":"frame.retransmit","session_id":"00000000a1b2c3d4","task_id":"","rc":0,"msg":"seq=1 attempt=1/3 next_rto_ms=400","remote_addr":"127.0.0.1:8443","bytes":88}
{"ts":"2026-12-23T08:00:00.330Z","level":"INFO","component":"udp-transport","event":"dedup.hit","session_id":"00000000a1b2c3d4","task_id":"","rc":0,"msg":"duplicate seq=1 re-acked only","remote_addr":"127.0.0.1:54321","bytes":88}
{"ts":"2026-12-23T08:00:00.331Z","level":"INFO","component":"udp-transport","event":"frame.deliver","session_id":"00000000a1b2c3d4","task_id":"","rc":0,"msg":"delivered DATA seq=1 bytes=64","remote_addr":"127.0.0.1:54321","bytes":64}
{"ts":"2026-12-23T08:00:00.335Z","level":"INFO","component":"udp-transport","event":"reasm.complete","session_id":"00000000a1b2c3d4","task_id":"","rc":0,"msg":"reassembly complete: frag_id=305419896 bytes=1024","remote_addr":"127.0.0.1:54321","bytes":1024}
```
条件：仅在已授权隔离靶场运行；`stderr` 重定向到仅当前用户可读写的受控文件，用完删除，不提交；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志是程序自产记录，不是系统遥测；`msg` 只含序号、类型、长度与结果，不含载荷正文、真实地址或密钥；`bytes` 对 DATA 是 payload 字节数、对整帧发送/重传是 UDP 数据报字节数。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；客户端全部帧被确认并退出；服务端 Ctrl+C 正常停止；用户中止客户端 |
| 1 | `E_ARG` | 未知参数或缺值；`--frames`/`--payload-bytes`/`--beacon-interval-ms`/`--session` 越界或格式错；`role` 非 `client`/`server`；`c2_host` 格式错；数值越界或 `rto_max_ms < rto_min_ms`；显式 `--config`/`CSKF_CONFIG` 不存在 |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | `WSAStartup`/`getaddrinfo`/`socket`/`bind`/`sendto`/`select`/`recvfrom` 致命失败；超过 `<MAX_RETX>` 重传仍未确认（`E_TIMEOUT`）；未预期异常（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` / `E_VERSION` / `E_TYPE` / `E_FRAG` | JSON 语法错/BOM/非 UTF-8/重复键/超 1 MiB（`E_JSON`）；JSON 字段类型不符或整数解析失败（`E_VERIFY`）；载荷分片数超限（`E_FRAG`）；自检编解码或 CRC 否决失败（`E_VERIFY`）；**注意**：线上收到非法帧（版本/CRC/长度/分片头错）服务端记 `frame.reject` 后继续，客户端记警告后继续，不以此退出 3 |
| 4 | `E_AUTH` / `E_PERM` | 客户端收到 `session` 与配置不一致的响应（`E_AUTH`，立即退出）；服务端 `bind` 被拒 `WSAEACCES`（`E_PERM`）；配置文件打开被拒按 `E_ARG` 处理 |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /D_WIN32_WINNT=0x0A00 UDP_beacon重传去重.cpp ws2_32.lib`（MSVC 19.3x 及以上，VS 2022 x64 开发者命令提示符；Windows SDK 10.0.22621；输出 `UDP_beacon重传去重.exe`，编译产物与 `.obj` 不提交）

校验：`UDP_beacon重传去重.exe --selftest`（只做四层配置合并、范围校验与 DATA 帧编解码/CRC 反向自检，不打开 socket、不发送任何数据报；退出 0 表示校验通过）

## 代码单元

源码按职责分为 11 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `UDP_beacon重传去重.cpp`。

### 1. 文件头、协议常量、帧结构与受控错误

本段给出 `UDP_beacon重传去重.cpp` 的编译前提、头文件与链接库、协议常量、`Frame`/`FragMeta` 结构和 `CardError`。`CardError` 把 D02 退出码与短码携带到 `main` 统一记日志，其余全局状态在下一段定义。

```cpp
// UDP_beacon重传去重.cpp 第 1/11 段：文件头、协议常量、帧结构与受控错误
// R-C2X-65 UDP beacon 与重传/去重层（仅隔离靶场回环或自有 UDP socket）
// 角色：--role client 发送 DATA/FRAG 并等待 ACK；--role server 维护 (session, seq) 状态表、去重与重组。
// 线缆帧：version(1B)+type(1B)+session(4B)+seq(4B)+ack(4B)+nonce(4B)+len(2B)+payload+CRC32(4B)，整数大端。
// 输入：命令行 / CSKF_* 环境变量 / JSON / 编译期默认宏（D02 第 3 节）。
// 输出：stderr JSON Lines（D02 第 4 节），stdout 仅 --help/--selftest 摘要；退出码 0–4。
// 依赖：Windows SDK 10.0.22621、ws2_32.lib、MSVC 19.3x x64；不执行系统命令、不写文件。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // inet_ntop / getaddrinfo 需要 Vista 及以上
#endif
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#pragma comment(lib, "ws2_32.lib")
#include <algorithm>
#include <chrono>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <exception>
#include <fstream>
#include <functional>
#include <iterator>
#include <map>
#include <string>
#include <utility>
#include <vector>

// 协议版本固定为 1；收到其他版本按 E_VERSION 拒绝，不尝试兼容。
constexpr uint8_t kProtoVer = 1;
// type 枚举：1=DATA、2=ACK、3=FRAG；其他值按 E_TYPE 拒绝。
constexpr uint8_t kTypeData = 1, kTypeAck = 2, kTypeFrag = 3;
// 固定头部 20 字节：ver(1)+type(1)+session(4)+seq(4)+ack(4)+nonce(4)+len(2)；CRC32 4 字节另计在尾部。
constexpr size_t kHeaderLen = 20, kCrcLen = 4, kMinFrameLen = kHeaderLen + kCrcLen;
// 单帧 payload 上限 1024 字节（FRAG 的 8 字节分片头计入 payload）；UDP 缓冲留 1 字节用于探测超长截断。
constexpr size_t kMaxPayload = 1024, kFragChunk = 512, kMaxDatagram = kHeaderLen + kMaxPayload + kCrcLen;
// 单条消息最多 256 个分片（512*256 覆盖本卡 8192 字节演示载荷并限制重组内存）。
constexpr uint16_t kMaxFragCount = 256;
// 会话表条目上限，防止误收大量随机 session 造成状态无限增长。
constexpr size_t kMaxSessions = 1024;
// 日志 component 固定短名；session_id 按 D02 要求写成 16 位小写十六进制（高 8 位补零）。
constexpr char kComponent[] = "udp-transport";

// Frame：解码后的一帧；payload 对 DATA 是应用数据，对 FRAG 是 frag_id+total+index+chunk，对 ACK 是 8 字节选择性位图。
struct Frame {
  uint8_t version = kProtoVer;
  uint8_t type = 0;
  uint32_t session = 0, seq = 0, ack = 0, nonce = 0;
  std::string payload;
};
// FragMeta：FRAG payload 的 8 字节分片头解析结果；frag_id 标识同一应用消息，index 从 0 到 total-1。
struct FragMeta { uint32_t fragId = 0; uint16_t total = 0, index = 0; std::string chunk; };
// CardError：受控错误；code 为 D02 退出码分类 0–4，shortCode 为 D02 第 5.2 节短码，detail 写入 fatal 日志 err。
struct CardError : std::exception {
  int code; const char* shortCode; std::string detail;
  CardError(int c, const char* sc, std::string d) : code(c), shortCode(sc), detail(std::move(d)) {}
};
```
条件：见卡头前提；本段另需以 MSVC 19.3x x64、Windows SDK 10.0.22621 编译并链接 `ws2_32.lib`；头文件顺序保证 `winsock2.h` 先于 `windows.h`。
检测/噪声：无独立行为，随主流程（配置、编解码、收发与日志）触发；本段只有编译期声明与结构定义，不产生网络或文件事件。

### 2. 日志输出、时间与地址辅助、短码分类和 nonce 生成

本段实现 `stderr` 上的 D02 JSON Lines 日志与支撑辅助：`levelOf`/`rcOfShort` 做级别与短码映射，`jsonEscape`/`utcNow`/`nowMs` 生成日志字段，`sessionLogId` 把 4 字节会话零扩展为 16 位十六进制，`remoteOf` 格式化对端地址，`seedRng`/`nextNonce` 生成 nonce 与分片 ID。所有函数不抛异常，日志写失败不改变流程与退出码。

```cpp
// UDP_beacon重传去重.cpp 第 2/11 段：日志输出、时间与地址辅助、短码分类和 nonce 生成
// 日志级别阈值：0=DEBUG,1=INFO,2=WARN,3=ERROR；由 <LOG_LEVEL> 合并结果初始化。
int g_logLevel = 1;
// 当前活跃 session，仅用于 main 捕获异常时把 session_id 写入 fatal 日志；0 表示未知。
uint32_t g_activeSession = 0;
// Ctrl+C/Ctrl+Break 只置停止标志，由主循环在下一次 select 返回后清理并退出。
volatile LONG g_stop = 0;
BOOL WINAPI ctrlHandler(DWORD) { InterlockedExchange(&g_stop, 1); return TRUE; }
// levelOf：把 D02 级别名映射到 0..3，非法枚举返回 -1（配置校验归 E_ARG，日志调用不会传非法值）。
int levelOf(const char* s) {
  if (!std::strcmp(s, "DEBUG")) return 0;
  if (!std::strcmp(s, "INFO")) return 1;
  if (!std::strcmp(s, "WARN")) return 2;
  if (!std::strcmp(s, "ERROR")) return 3;
  return -1;
}
// rcOfShort：D02 第 5.1/5.2 节短码到 0–4 分类值，用于日志 rc 字段与进程退出码。
int rcOfShort(const char* c) {
  if (!std::strcmp(c, "E_OK")) return 0;
  if (!std::strcmp(c, "E_ARG") || !std::strcmp(c, "E_NOT_FOUND")) return 1;
  if (!std::strcmp(c, "E_NET") || !std::strcmp(c, "E_TIMEOUT") || !std::strcmp(c, "E_RATE_LIMIT") || !std::strcmp(c, "E_INTERNAL")) return 2;
  if (!std::strcmp(c, "E_VERIFY") || !std::strcmp(c, "E_FRAME") || !std::strcmp(c, "E_JSON") || !std::strcmp(c, "E_VERSION") || !std::strcmp(c, "E_TYPE") || !std::strcmp(c, "E_FRAG")) return 3;
  if (!std::strcmp(c, "E_AUTH") || !std::strcmp(c, "E_PERM")) return 4;
  return 2;  // 未知短码按内部错误归类，避免返回 0
}
// jsonEscape：按 RFC 8259 转义 msg/err，引号与反斜杠加反斜杠，C0 控制字符写成 \u00xx，UTF-8 字节原样保留。
std::string jsonEscape(const std::string& s) {
  std::string o;
  for (unsigned char c : s) {
    if (c == '"' || c == '\\') { o += '\\'; o += static_cast<char>(c); }
    else if (c >= 0x20) o += static_cast<char>(c);
    else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); o += b; }
  }
  return o;
}
// utcNow：生成 RFC 3339 UTC 毫秒时间戳（带 Z）；GetSystemTime 本身返回 UTC，不依赖本地时区。
std::string utcNow() {
  SYSTEMTIME st; GetSystemTime(&st);
  char b[40];
  std::snprintf(b, sizeof(b), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
  return b;
}
// nowMs：单调时钟毫秒数，仅用于 RTO、重组超时与 duration_ms 计算，不受系统时间调整影响。
uint64_t nowMs() {
  using namespace std::chrono;
  return static_cast<uint64_t>(duration_cast<milliseconds>(steady_clock::now().time_since_epoch()).count());
}
// sessionLogId：线上 session 是 4 字节；按 D02 session_id 格式零扩展为 16 位小写十六进制，0 表示未知写空串。
std::string sessionLogId(uint32_t session) {
  if (session == 0) return "";
  char b[24];
  std::snprintf(b, sizeof(b), "%08x%08x", 0u, static_cast<unsigned>(session));
  return b;
}
// hexU64：把 64 位去重位图格式化为 0x 开头的 16 位十六进制，仅用于 DEBUG 日志排查。
std::string hexU64(uint64_t v) {
  char b[24];
  std::snprintf(b, sizeof(b), "0x%016llx", static_cast<unsigned long long>(v));
  return b;
}
// remoteOf：把 sockaddr_in 格式化为 "IP:端口" 写入 remote_addr，不做反向解析，避免额外 DNS 查询。
std::string remoteOf(const sockaddr_in& addr) {
  char ip[INET_ADDRSTRLEN] = {0};
  inet_ntop(AF_INET, &addr.sin_addr, ip, sizeof(ip));
  return std::string(ip) + ":" + std::to_string(ntohs(addr.sin_port));
}
// wsaError：Winsock 错误码转为短文本，不调用 FormatMessage，避免本地化差异。
std::string wsaError(int e) { return "WSA error " + std::to_string(e); }
// logEvent：按 D02 第 4 节输出单行 JSON Lines 到 stderr；固定字段必出，可选字段仅在非默认时出现。
// 失败分支：lvl 低于 g_logLevel 直接丢弃；msg 截断 256 字节；写 stderr 失败不影响流程与退出码。
void logEvent(int lvl, const char* lvlName, const char* event, uint32_t session, int rc,
              const std::string& msg, const std::string& err = "", const std::string& remote = "",
              int bytes = -1, int dur = -1) {
  if (lvl < g_logLevel) return;
  std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + lvlName +
    "\",\"component\":\"" + kComponent + "\",\"event\":\"" + event +
    "\",\"session_id\":\"" + sessionLogId(session) + "\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
    ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
  if (!err.empty()) line += ",\"err\":\"" + jsonEscape(err.substr(0, 300)) + "\"";
  if (!remote.empty()) line += ",\"remote_addr\":\"" + jsonEscape(remote) + "\"";
  if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
  if (dur >= 0) line += ",\"duration_ms\":" + std::to_string(dur);
  std::fprintf(stderr, "%s\n", (line + "}").c_str());
  std::fflush(stderr);
}
// SplitMix64 状态：仅用于 nonce 与演示分片 ID，不用于密码学保护；seedRng 用时间/进程 ID/session 初始化。
uint64_t g_rngState = 0;
void seedRng(uint32_t session) {
  g_rngState = static_cast<uint64_t>(GetTickCount64()) ^
               (static_cast<uint64_t>(GetCurrentProcessId()) << 32) ^ static_cast<uint64_t>(session);
  // 种子为 0 时 SplitMix64 仍可工作，但换成非零常量便于调试时辨认初始化已完成。
  if (g_rngState == 0) g_rngState = 0x9E3779B97F4A7C15ULL;
}
// nextNonce：取 SplitMix64 高 32 位，返回 0 时改用 1，避免 nonce 为 0 与未初始化值混淆。
uint32_t nextNonce() {
  uint64_t z = (g_rngState += 0x9E3779B97F4A7C15ULL);
  z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
  z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
  z ^= z >> 31;
  uint32_t n = static_cast<uint32_t>(z >> 32);
  return n ? n : 1u;
}
```
条件：见卡头前提；本段另需 `stderr` 可写；日志级别由后续配置合并设置，`logEvent` 写失败不影响程序退出码。
检测/噪声：无独立行为，随主流程（配置加载、收发、ACK、去重与重组）触发；日志为本程序自产记录而非系统遥测，不打印载荷正文、真实地址或密钥。

### 3. 编译期默认宏、配置结构、命令行解析与格式校验

本段定义 10 项占位符的编译期默认宏、`Val`/`Options`/`Config` 结构与 `parseU64`/`parseHex32`/`validHost`/`usage`/`parseArgs`。命令行只收显式选项，文本与整数分别标记类型，范围校验留到配置合并后统一执行；`--help` 打印用法后直接退出 0。

```cpp
// UDP_beacon重传去重.cpp 第 3/11 段：编译期默认宏、配置结构、命令行解析与格式校验
// D02 第 6.1 节编译期默认宏：只放隔离靶场默认值，真实地址与凭据不得编译进源码。
#ifndef CSKF_C2_HOST_DEFAULT
#define CSKF_C2_HOST_DEFAULT "127.0.0.1"
#endif
#ifndef CSKF_C2_PORT_DEFAULT
#define CSKF_C2_PORT_DEFAULT 8443
#endif
#ifndef CSKF_UDP_TIMEOUT_MS_DEFAULT
#define CSKF_UDP_TIMEOUT_MS_DEFAULT 200
#endif
#ifndef CSKF_WINDOW_SIZE_DEFAULT
#define CSKF_WINDOW_SIZE_DEFAULT 8
#endif
#ifndef CSKF_RTO_MIN_MS_DEFAULT
#define CSKF_RTO_MIN_MS_DEFAULT 200
#endif
#ifndef CSKF_RTO_MAX_MS_DEFAULT
#define CSKF_RTO_MAX_MS_DEFAULT 4000
#endif
#ifndef CSKF_MAX_RETX_DEFAULT
#define CSKF_MAX_RETX_DEFAULT 3
#endif
#ifndef CSKF_REASM_TIMEOUT_S_DEFAULT
#define CSKF_REASM_TIMEOUT_S_DEFAULT 10
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif

// Val：配置层统一值；str=true 表示 JSON 字符串、命令行文本或环境变量文本，str=false 表示整数。类型不符按 E_VERIFY。
struct Val { std::string s; bool str = false; };
// Config：合并并通过范围校验后的运行参数；session 为线上 4 字节会话，payloadBytes/frames/beaconIntervalMs 为本卡自有演示参数。
struct Config {
  std::string role = "client";
  std::string logLevel = CSKF_LOG_LEVEL_DEFAULT;
  std::string host = CSKF_C2_HOST_DEFAULT;
  uint16_t port = static_cast<uint16_t>(CSKF_C2_PORT_DEFAULT);
  uint32_t udpTimeoutMs = CSKF_UDP_TIMEOUT_MS_DEFAULT;
  uint32_t windowSize = CSKF_WINDOW_SIZE_DEFAULT;
  uint32_t rtoMinMs = CSKF_RTO_MIN_MS_DEFAULT;
  uint32_t rtoMaxMs = CSKF_RTO_MAX_MS_DEFAULT;
  uint32_t maxRetx = CSKF_MAX_RETX_DEFAULT;
  uint32_t reasmTimeoutS = CSKF_REASM_TIMEOUT_S_DEFAULT;
  uint32_t session = 0xa1b2c3d4u;
  uint32_t payloadBytes = 64;
  uint32_t beaconIntervalMs = 0;
  int frames = 4;
  bool selftest = false;
};
// Options：解析后、合并前的命令行结果；cli 保存显式占位符值，其余字段为命令行专有选项。
struct Options {
  std::string configPath, role = "client";
  bool explicitConfig = false, selftest = false;
  int frames = 4;
  uint32_t payloadBytes = 64, session = 0xa1b2c3d4u, beaconIntervalMs = 0;
  std::map<std::string, Val> cli;
};
// kCliSpecs：8 项传输/服务端占位符加 log_level 的 CLI 名称到 JSON 字段映射；str 标记该选项按字符串处理。
struct CliSpec { const char* opt; const char* key; bool str; };
const CliSpec kCliSpecs[] = {
  {"--c2-host", "c2_host", true}, {"--c2-port", "c2_port", false},
  {"--udp-timeout-ms", "udp_timeout_ms", false}, {"--window-size", "window_size", false},
  {"--rto-min-ms", "rto_min_ms", false}, {"--rto-max-ms", "rto_max_ms", false},
  {"--max-retx", "max_retx", false}, {"--reasm-timeout-s", "reasm_timeout_s", false},
  {"--log-level", "log_level", true},
};
// parseU64：严格解析无符号十进制整数；空串、符号、前导空白或溢出返回 false。
bool parseU64(const char* s, uint64_t& out) {
  if (!s || !*s) return false;
  uint64_t v = 0;
  for (const char* p = s; *p; ++p) {
    if (*p < '0' || *p > '9') return false;
    uint64_t d = static_cast<uint64_t>(*p - '0');
    // 乘十前检查溢出，防止超大数字回绕绕过范围校验。
    if (v > (~0ULL - d) / 10) return false;
    v = v * 10 + d;
  }
  out = v; return true;
}
// parseHex32：解析 1–8 位十六进制 session（不带 0x 前缀）；超过 32 位或含非法字符返回 false。
bool parseHex32(const char* s, uint32_t& out) {
  if (!s || !*s) return false;
  size_t n = std::strlen(s);
  if (n > 8) return false;
  uint32_t v = 0;
  for (const char* p = s; *p; ++p) {
    int d = (*p >= '0' && *p <= '9') ? *p - '0' : (*p >= 'a' && *p <= 'f') ? *p - 'a' + 10 :
            (*p >= 'A' && *p <= 'F') ? *p - 'A' + 10 : -1;
    if (d < 0) return false;
    v = (v << 4) | static_cast<uint32_t>(d);
  }
  out = v; return true;
}
// validHost：按 D02 <C2_HOST> 字符类校验 1–253 字符，不允许首尾点/连字符、连续点或空白。
bool validHost(const std::string& h) {
  if (h.empty() || h.size() > 253) return false;
  if (h.front() == '.' || h.front() == '-' || h.back() == '.' || h.back() == '-') return false;
  if (h.find("..") != std::string::npos) return false;
  for (unsigned char c : h) if (!std::isalnum(c) && c != '.' && c != '-') return false;
  return true;
}
// usage：向 stdout 打印本卡用法与四层配置优先级；仅在 --help 调用，不写日志、不打开 socket。
void usage() {
  std::printf("UDP beacon with retransmit/dedup (R-C2X-65, lab only)\n"
              "  --role client|server          select role (default client)\n"
              "  --config <file>               JSON config (CLI > env > JSON > macro)\n"
              "  --c2-host <host> --c2-port <port>\n"
              "  --udp-timeout-ms <ms>         select wait cap, 50..60000 (200)\n"
              "  --window-size <n>             in-flight frames, 1..64 (8)\n"
              "  --rto-min-ms <ms> --rto-max-ms <ms>  RTO backoff, default 200/4000\n"
              "  --max-retx <n>                retransmissions per frame, 0..10 (3)\n"
              "  --reasm-timeout-s <s>         fragment reassembly timeout, 1..300 (10)\n"
              "  --frames <n> --payload-bytes <n> --beacon-interval-ms <ms> --session <hex>\n"
              "  --selftest                    validate config and frame codec only\n"
              "  --help                        print this message\n");
}
// parseArgs：顺序扫描 argv；未知参数、缺值或数值越界抛 CardError(1,"E_ARG")；--help 打印后退出 0。
Options parseArgs(int argc, char** argv) {
  Options o;
  for (int i = 1; i < argc; ++i) {
    std::string a = argv[i];
    // need：取下一参数，缺失时抛 E_ARG，避免越界访问 argv。
    auto need = [&](const char* n) -> const char* {
      if (i + 1 >= argc) throw CardError(1, "E_ARG", std::string(n) + " requires a value");
      return argv[++i];
    };
    if (a == "--help") { usage(); std::exit(0); }
    else if (a == "--selftest") o.selftest = true;
    else if (a == "--config") { o.configPath = need("--config"); o.explicitConfig = true; }
    else if (a == "--role") o.role = need("--role");
    else if (a == "--frames") {
      uint64_t v = 0;
      if (!parseU64(need("--frames"), v) || v < 1 || v > 64) throw CardError(1, "E_ARG", "--frames out of range 1..64");
      o.frames = static_cast<int>(v);
    } else if (a == "--payload-bytes") {
      uint64_t v = 0;
      if (!parseU64(need("--payload-bytes"), v) || v < 16 || v > 8192) throw CardError(1, "E_ARG", "--payload-bytes out of range 16..8192");
      o.payloadBytes = static_cast<uint32_t>(v);
    } else if (a == "--beacon-interval-ms") {
      uint64_t v = 0;
      if (!parseU64(need("--beacon-interval-ms"), v) || v > 60000) throw CardError(1, "E_ARG", "--beacon-interval-ms out of range 0..60000");
      o.beaconIntervalMs = static_cast<uint32_t>(v);
    } else if (a == "--session") {
      uint32_t v = 0;
      if (!parseHex32(need("--session"), v) || v == 0) throw CardError(1, "E_ARG", "--session must be 1..8 hex digits and non-zero");
      o.session = v;
    } else {
      bool matched = false;
      for (const auto& sp : kCliSpecs) {
        if (a != sp.opt) continue;
        o.cli[sp.key] = Val{need(sp.opt), sp.str};
        matched = true; break;
      }
      // 未匹配任何选项的拼写错误直接拒绝，避免静默忽略。
      if (!matched) throw CardError(1, "E_ARG", "unknown argument: " + a);
    }
  }
  return o;
}
```
条件：见卡头前提；本段只解析 argv 与校验字符串格式，不读配置文件、不发网络包；`--help` 打印用法后 `std::exit(0)`。
检测/噪声：无独立行为，随主流程（配置合并与自检）触发；参数错误只产生一条 `fatal` 日志（`E_ARG`），不产生系统遥测。

### 4. 最小严格 JSON 对象解析与配置文件读取

本段以 `validUtf8`、`parseJstr`、`walkObj`、`loadCfgFile` 实现 RFC 8259 子集的严格配置解析：拒绝 BOM、非 UTF-8、重复键、非法数字与尾随内容，顶层必须是对象，只提取顶层键值并按「字符串/原始字面量」标记类型。文件超过 1 MiB 上限，解析失败返回 3 由上层归 `E_JSON`。

```cpp
// UDP_beacon重传去重.cpp 第 4/11 段：最小严格 JSON 对象解析与配置文件读取
// validUtf8：按 RFC 3629 校验输入字节串；拒绝截断序列、非法续字节、过长编码、越界与代理区码点。
bool validUtf8(const std::string& s) {
  size_t i = 0;
  while (i < s.size()) {
    unsigned char c = static_cast<unsigned char>(s[i]);
    if (c < 0x80) { ++i; continue; }
    // 由首字节高位判定 2/3/4 字节长度，其他模式非法。
    size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 : (c & 0xF8) == 0xF0 ? 4 : 0;
    if (!n || i + n > s.size()) return false;
    unsigned int cp = c & (0x7F >> n);
    for (size_t k = 1; k < n; ++k) {
      unsigned char d = static_cast<unsigned char>(s[i + k]);
      // 续字节必须形如 10xxxxxx，并拼入码点低 6 位。
      if ((d & 0xC0) != 0x80) return false;
      cp = (cp << 6) | (d & 0x3F);
    }
    // 拒绝过长编码、超过 U+10FFFF 以及 UTF-16 代理区码点。
    if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) || (n == 4 && cp < 0x10000) ||
        cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
    i += n;
  }
  return true;
}
// skipWs：跳过 JSON 允许的空白字符，不改变其他字节。
static void skipWs(const std::string& s, size_t& p) {
  while (p < s.size() && std::isspace(static_cast<unsigned char>(s[p]))) ++p;
}
// parseJstr：解析双引号 JSON 字符串并解码转义；返回 false 表示未闭合、控制字符、非法转义或代理项。
static bool parseJstr(const std::string& s, size_t& p, std::string& out) {
  out.clear();
  if (p >= s.size() || s[p] != '"') return false;
  for (++p; p < s.size();) {
    unsigned char c = static_cast<unsigned char>(s[p]);
    if (c == '"') { ++p; return true; }
    if (c < 0x20) return false;
    if (c == '\\') {
      if (++p >= s.size()) return false;
      char e = s[p++];
      if (e == '"' || e == '\\' || e == '/') out += e;
      else if (e == 'b') out += '\b';
      else if (e == 'f') out += '\f';
      else if (e == 'n') out += '\n';
      else if (e == 'r') out += '\r';
      else if (e == 't') out += '\t';
      else if (e == 'u') {
        if (p + 4 > s.size()) return false;
        uint32_t cp = 0;
        for (int k = 0; k < 4; ++k) {
          char h = s[p++]; cp <<= 4;
          if (h >= '0' && h <= '9') cp |= static_cast<uint32_t>(h - '0');
          else if (h >= 'a' && h <= 'f') cp |= static_cast<uint32_t>(h - 'a' + 10);
          else if (h >= 'A' && h <= 'F') cp |= static_cast<uint32_t>(h - 'A' + 10);
          else return false;
        }
        // 拒绝代理项与 NUL 码点；配置字段为 ASCII，不展开 \uXXXX 直接按 BMP 编码输出。
        if (cp == 0 || cp >= 0xD800) return false;
        if (cp < 0x80) out += static_cast<char>(cp);
        else if (cp < 0x800) { out += static_cast<char>(0xC0 | (cp >> 6)); out += static_cast<char>(0x80 | (cp & 63)); }
        else { out += static_cast<char>(0xE0 | (cp >> 12)); out += static_cast<char>(0x80 | ((cp >> 6) & 63)); out += static_cast<char>(0x80 | (cp & 63)); }
      } else return false;
    } else {
      // 普通字节（含原始 UTF-8 多字节序列）原样追加，合法性已由 validUtf8 保证。
      out += static_cast<char>(c); ++p;
    }
  }
  return false;
}
// jsonNumOk：校验 RFC 8259 数字语法，禁止前导零、单独负号、缺失小数/指数数字；用于顶层原始字面量。
static bool jsonNumOk(const std::string& t) {
  size_t i = 0, n = t.size();
  if (i < n && t[i] == '-') ++i;
  if (i >= n) return false;
  if (t[i] == '0') ++i;
  else if (t[i] >= '1' && t[i] <= '9') { while (i < n && std::isdigit(static_cast<unsigned char>(t[i]))) ++i; }
  else return false;
  if (i < n && t[i] == '.') {
    ++i;
    if (i >= n || !std::isdigit(static_cast<unsigned char>(t[i]))) return false;
    while (i < n && std::isdigit(static_cast<unsigned char>(t[i]))) ++i;
  }
  if (i < n && (t[i] == 'e' || t[i] == 'E')) {
    ++i;
    if (i < n && (t[i] == '+' || t[i] == '-')) ++i;
    if (i >= n || !std::isdigit(static_cast<unsigned char>(t[i]))) return false;
    while (i < n && std::isdigit(static_cast<unsigned char>(t[i]))) ++i;
  }
  return i == n;
}
// span：去掉区间 [a,b) 两端空白，用于取顶层非字符串值的原始文本。
static std::string span(const std::string& s, size_t a, size_t b) {
  while (a < b && std::isspace(static_cast<unsigned char>(s[a]))) ++a;
  while (b > a && std::isspace(static_cast<unsigned char>(s[b - 1]))) --b;
  return s.substr(a, b - a);
}
// walkObj：校验并遍历顶层 JSON 对象，对每个键回调值区间 [a,b)；嵌套对象/数组只做括号配对与字符串扫描，拒绝 NaN/Infinity。
// 成功时 endPos 指向顶层对象右花括号之后；失败时返回 false，由 loadCfgFile 归类 E_JSON。
static bool walkObj(const std::string& s, size_t p, const std::function<bool(const std::string&, size_t, size_t)>& cb, size_t& endPos) {
  skipWs(s, p);
  if (p >= s.size() || s[p] != '{') return false;
  skipWs(s, ++p);
  if (p < s.size() && s[p] == '}') { endPos = p + 1; return true; }
  for (;;) {
    skipWs(s, p);
    std::string key;
    if (!parseJstr(s, p, key)) return false;
    skipWs(s, p);
    if (p >= s.size() || s[p] != ':') return false;
    skipWs(s, ++p);
    if (p >= s.size()) return false;
    size_t a = p;
    if (s[p] == '"') {
      std::string tmp;
      if (!parseJstr(s, p, tmp)) return false;  // 字符串值完整校验转义与闭合引号
    } else if (s[p] == '{' || s[p] == '[') {
      char open = s[p], close = (open == '{' ? '}' : ']');
      int depth = 0;
      for (;;) {
        if (p >= s.size()) return false;
        if (s[p] == '"') { std::string tmp; if (!parseJstr(s, p, tmp)) return false; continue; }
        if (s[p] == open) ++depth;
        else if (s[p] == close && --depth == 0) { ++p; break; }
        ++p;
      }
    } else {
      while (p < s.size() && s[p] != ',' && s[p] != '}' && !std::isspace(static_cast<unsigned char>(s[p]))) ++p;
      std::string raw = s.substr(a, p - a);
      // 顶层原始值只接受合法数字或 true/false/null；NaN/Infinity 与空值按 JSON 语法错误拒绝。
      if (!jsonNumOk(raw) && raw != "true" && raw != "false" && raw != "null") return false;
    }
    if (!cb(key, a, p)) return false;
    skipWs(s, p);
    if (p >= s.size()) return false;
    if (s[p] == ',') { ++p; continue; }
    if (s[p] == '}') { endPos = p + 1; return true; }
    return false;
  }
}
// loadCfgFile：读取配置文件并填充顶层键值表；0=成功，1=不存在/不可读，3=JSON/编码/大小错误。
// 返回的错误写在 err，由 resolveConfig 按退出码 1（E_ARG）或 3（E_JSON）抛出。
static int loadCfgFile(const std::string& path, std::map<std::string, Val>& out, std::string& err) {
  std::ifstream f(path.c_str(), std::ios::binary);
  if (!f) { err = "config file not found or unreadable"; return 1; }
  std::string s((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
  // 大小上限 1 MiB；拒绝 UTF-8 BOM；整份文本必须为合法 UTF-8。
  if (s.size() > 1048576 || (s.size() >= 3 && static_cast<unsigned char>(s[0]) == 0xEF &&
      static_cast<unsigned char>(s[1]) == 0xBB && static_cast<unsigned char>(s[2]) == 0xBF) || !validUtf8(s)) {
    err = "config size/BOM/UTF-8 invalid"; return 3;
  }
  size_t end = 0;
  bool ok = walkObj(s, 0, [&](const std::string& k, size_t a, size_t b) {
    // 重复键直接拒绝；值按首字符区分字符串与数字/字面量，类型标记留给合并阶段校验。
    if (out.count(k)) { err = "duplicate key " + k; return false; }
    Val v;
    v.str = (a < s.size() && s[a] == '"');
    if (v.str) {
      size_t q = a;
      if (!parseJstr(s, q, v.s) || q != b) { err = "bad string value for " + k; return false; }
    } else {
      v.s = span(s, a, b);
    }
    out[k] = v; return true;
  }, end);
  if (!ok) { if (err.empty()) err = "malformed JSON object"; return 3; }
  skipWs(s, end);
  // 顶层对象之后只允许空白，尾随任何内容都算 JSON 语法错误。
  if (end != s.size()) { err = "trailing data after JSON object"; return 3; }
  return 0;
}
```
条件：见卡头前提；本段仅读取 `--config`/`CSKF_CONFIG` 指向的本地文件；默认路径不存在时不调用本函数，显式指定不存在由上层退出 1。
检测/噪声：读取配置文件只产生本地文件读取，不访问网络、不写文件；`loadCfgFile` 不逐字段打日志，只在失败时由 `fatal` 记录短码与原因。

### 5. 四层配置合并、类型与范围校验

本段实现 `resolveConfig`：按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏」合并 10 项占位符，再统一检查提交的 role、session、地址、端口、窗口、RTO、重传次数与重组超时。JSON 字段类型不符归 `E_VERIFY`（退出 3），数值越界或格式非法归 `E_ARG`（退出 1）；`log_level` 非枚举同样归 `E_ARG`。

```cpp
// UDP_beacon重传去重.cpp 第 5/11 段：四层配置合并、类型与范围校验
// resolveConfig：解析命令行、加载 JSON、按四层优先级合并并校验；返回最终 Config，失败抛 CardError 由 main 统一退出。
Config resolveConfig(int argc, char** argv) {
  Options o = parseArgs(argc, argv);
  Config c;
  c.role = o.role; c.selftest = o.selftest; c.frames = o.frames;
  c.payloadBytes = o.payloadBytes; c.session = o.session; c.beaconIntervalMs = o.beaconIntervalMs;
  // role 只允许 client 或 server；未知角色在读取配置文件前拒绝，避免产生歧义行为。
  if (c.role != "client" && c.role != "server") throw CardError(1, "E_ARG", "role must be client or server");

  // 配置路径优先级：--config > CSKF_CONFIG > 编译期默认；显式路径不存在按 E_ARG 退出 1。
  std::string path = o.configPath;
  bool explicitCfg = o.explicitConfig;
  if (path.empty()) {
    const char* e = std::getenv("CSKF_CONFIG");
    if (e && *e) { path = e; explicitCfg = true; }
    else path = CSKF_CONFIG_DEFAULT;
  }
  if (path.size() > 260) throw CardError(1, "E_ARG", "config path exceeds 260 characters");
  std::map<std::string, Val> js;
  std::ifstream probe(path.c_str(), std::ios::binary);
  bool exists = probe.good();
  probe.close();
  if (explicitCfg && !exists) throw CardError(1, "E_ARG", "explicit config file not found");
  if (exists) {
    std::string err;
    int r = loadCfgFile(path, js, err);
    if (r == 1) throw CardError(1, "E_ARG", err);
    if (r != 0) throw CardError(3, "E_JSON", err);
  }

  // pick：按 CLI > 环境变量 > JSON 返回候选值与是否存在；环境变量按字段期望类型标记。
  auto pick = [&](const char* k, const char* env, bool wantStr) -> std::pair<Val, bool> {
    auto ci = o.cli.find(k);
    if (ci != o.cli.end()) return {ci->second, true};
    const char* e = std::getenv(env);
    if (e && *e) return {Val{std::string(e), wantStr}, true};
    auto ji = js.find(k);
    if (ji != js.end()) return {ji->second, true};
    return {Val{}, false};
  };
  // getStr：取文本字段并校验 JSON 类型必须是字符串；缺失时回退到编译期默认。
  auto getStr = [&](const char* k, const char* env, const char* def, std::string& out) {
    auto r = pick(k, env, true);
    if (!r.second) { out = def; return; }
    if (!r.first.str) throw CardError(3, "E_VERIFY", std::string(k) + " must be string");
    out = r.first.s;
  };
  // getNum：取整数字段并校验 JSON 类型必须不是字符串；解析失败或非十进制归 E_VERIFY。
  auto getNum = [&](const char* k, const char* env, const char* def, uint64_t& out) {
    auto r = pick(k, env, false);
    std::string raw;
    if (!r.second) raw = def;
    else {
      if (r.first.str) throw CardError(3, "E_VERIFY", std::string(k) + " must be number");
      raw = r.first.s;
    }
    if (!parseU64(raw.c_str(), out)) throw CardError(3, "E_VERIFY", std::string(k) + " invalid integer");
  };
  // range：统一的数值范围校验，越界归 E_ARG 并由 err 说明字段与闭区间。
  auto range = [&](const char* k, uint64_t v, uint64_t lo, uint64_t hi) {
    if (v < lo || v > hi) throw CardError(1, "E_ARG", std::string(k) + " out of range " + std::to_string(lo) + ".." + std::to_string(hi));
  };

  // 日志级别：字符串值并校验枚举，非法值在建立日志前按 E_ARG 退出。
  std::string logLevel;
  getStr("log_level", "CSKF_LOG_LEVEL", CSKF_LOG_LEVEL_DEFAULT, logLevel);
  if (levelOf(logLevel.c_str()) < 0) throw CardError(1, "E_ARG", "log_level must be DEBUG|INFO|WARN|ERROR");
  c.logLevel = logLevel;
  // c2_host：格式校验按 D02 字符类，默认回环地址；getaddrinfo 在建立 socket 时解析为 IPv4。
  getStr("c2_host", "CSKF_C2_HOST", CSKF_C2_HOST_DEFAULT, c.host);
  if (!validHost(c.host)) throw CardError(1, "E_ARG", "c2_host format invalid");
  // 数值参数逐个合并并校验范围；strto 默认值用宏经 to_string 转成文本以复用 getNum。
  uint64_t port = 0, timeout = 0, window = 0, rmin = 0, rmax = 0, retx = 0, reasm = 0;
  getNum("c2_port", "CSKF_C2_PORT", std::to_string(CSKF_C2_PORT_DEFAULT).c_str(), port);
  range("c2_port", port, 1, 65535);
  getNum("udp_timeout_ms", "CSKF_UDP_TIMEOUT_MS", std::to_string(CSKF_UDP_TIMEOUT_MS_DEFAULT).c_str(), timeout);
  range("udp_timeout_ms", timeout, 50, 60000);
  getNum("window_size", "CSKF_WINDOW_SIZE", std::to_string(CSKF_WINDOW_SIZE_DEFAULT).c_str(), window);
  range("window_size", window, 1, 64);
  getNum("rto_min_ms", "CSKF_RTO_MIN_MS", std::to_string(CSKF_RTO_MIN_MS_DEFAULT).c_str(), rmin);
  range("rto_min_ms", rmin, 10, 10000);
  getNum("rto_max_ms", "CSKF_RTO_MAX_MS", std::to_string(CSKF_RTO_MAX_MS_DEFAULT).c_str(), rmax);
  range("rto_max_ms", rmax, 10, 60000);
  if (rmax < rmin) throw CardError(1, "E_ARG", "rto_max_ms must be >= rto_min_ms");
  getNum("max_retx", "CSKF_MAX_RETX", std::to_string(CSKF_MAX_RETX_DEFAULT).c_str(), retx);
  range("max_retx", retx, 0, 10);
  getNum("reasm_timeout_s", "CSKF_REASM_TIMEOUT_S", std::to_string(CSKF_REASM_TIMEOUT_S_DEFAULT).c_str(), reasm);
  range("reasm_timeout_s", reasm, 1, 300);
  // session 非 0（0 在日志中表示未知会话，线缆上禁止出现）；解析阶段已检查 CLI 值，此处覆盖配置层。
  if (c.session == 0) throw CardError(1, "E_ARG", "session must be non-zero");
  // 全部校验通过后写回强类型字段，供编解码、收发与日志使用。
  c.port = static_cast<uint16_t>(port);
  c.udpTimeoutMs = static_cast<uint32_t>(timeout);
  c.windowSize = static_cast<uint32_t>(window);
  c.rtoMinMs = static_cast<uint32_t>(rmin);
  c.rtoMaxMs = static_cast<uint32_t>(rmax);
  c.maxRetx = static_cast<uint32_t>(retx);
  c.reasmTimeoutS = static_cast<uint32_t>(reasm);
  return c;
}
```
条件：见卡头前提；本段需在 `parseArgs` 之后同步调用，配置文件为合法 UTF-8 JSON 对象（≤1 MiB）；未知 JSON 字段忽略，不在本卡日志中打印。
检测/噪声：无独立行为，随主流程（启动与 `--selftest`）触发；配置值错误只产生 `fatal` 日志（`E_ARG`/`E_JSON`/`E_VERIFY`），不打开 socket。

### 6. 大端读写、CRC32 与帧编解码

本段实现协议层纯函数：`putU16`/`putU32`/`putU64` 与对应读取保证网络序，`crc32` 用反射多项式 `0xEDB88320` 计算标准 CRC-32；`encodeFrame` 按固定布局编码并在超长时抛 `E_FRAME`，`decodeFrame` 依次校验长度、版本、类型、`len`、CRC32 与分片头，`parseFrag` 提取 FRAG 的 8 字节头。解码失败不抛异常，返回短码与原因供调用方记日志或拒绝数据报。

```cpp
// UDP_beacon重传去重.cpp 第 6/11 段：大端读写、CRC32 与帧编解码
// putU16/putU32/putU64：把无符号整数按网络序（大端）写入字节缓冲，不检查边界（由调用方保证缓冲长度）。
void putU16(uint8_t* p, uint16_t v) { p[0] = static_cast<uint8_t>(v >> 8); p[1] = static_cast<uint8_t>(v & 0xFF); }
void putU32(uint8_t* p, uint32_t v) {
  p[0] = static_cast<uint8_t>(v >> 24); p[1] = static_cast<uint8_t>((v >> 16) & 0xFF);
  p[2] = static_cast<uint8_t>((v >> 8) & 0xFF); p[3] = static_cast<uint8_t>(v & 0xFF);
}
void putU64(uint8_t* p, uint64_t v) {
  // 高 32 位在前、低 32 位在后，与 64 位去重位图的位序约定一致。
  putU32(p, static_cast<uint32_t>(v >> 32)); putU32(p + 4, static_cast<uint32_t>(v & 0xFFFFFFFFu));
}
// getU16/getU32/getU64：从网络序字节缓冲读取整数；调用前已由 decodeFrame 保证长度足够。
uint16_t getU16(const uint8_t* p) { return static_cast<uint16_t>((static_cast<uint16_t>(p[0]) << 8) | p[1]); }
uint32_t getU32(const uint8_t* p) {
  return (static_cast<uint32_t>(p[0]) << 24) | (static_cast<uint32_t>(p[1]) << 16) |
         (static_cast<uint32_t>(p[2]) << 8) | static_cast<uint32_t>(p[3]);
}
uint64_t getU64(const uint8_t* p) {
  // 先读高 32 位再读低 32 位，拼成 64 位值。
  return (static_cast<uint64_t>(getU32(p)) << 32) | static_cast<uint64_t>(getU32(p + 4));
}
// crc32：标准反射 CRC-32（多项式 0xEDB88320，初始 0xFFFFFFFF，结果取反）；按位计算不进表，覆盖头部与 payload。
uint32_t crc32(const uint8_t* data, size_t len) {
  uint32_t c = 0xFFFFFFFFu;
  for (size_t i = 0; i < len; ++i) {
    c ^= data[i];
    // 每个字节 8 位逐位反射：最低位为 1 时右移并与多项式异或，否则仅右移。
    for (int k = 0; k < 8; ++k) c = (c & 1u) ? ((c >> 1) ^ 0xEDB88320u) : (c >> 1);
  }
  return ~c;
}
// parseFrag 前置声明：decodeFrame 先校验 FRAG 分片头字段，完整定义在本段末尾。
void parseFrag(const Frame& f, FragMeta& m);
// encodeFrame：把一帧编码为 [20B 头][payload][4B CRC32]；payload 超过 kMaxPayload 时抛 E_FRAME（退出 3）。
// 输入：Frame（version 固定为 kProtoVer，type 由调用方填写）；输出：可直接 sendto 的完整字节串。
std::vector<uint8_t> encodeFrame(const Frame& f) {
  if (f.payload.size() > kMaxPayload)
    throw CardError(3, "E_FRAME", "payload " + std::to_string(f.payload.size()) + " exceeds " + std::to_string(kMaxPayload));
  std::vector<uint8_t> out(kHeaderLen + f.payload.size() + kCrcLen, 0);
  // 头部按固定偏移写入：ver@0, type@1, session@2, seq@6, ack@10, nonce@14, len@18。
  out[0] = kProtoVer; out[1] = f.type;
  putU32(out.data() + 2, f.session); putU32(out.data() + 6, f.seq);
  putU32(out.data() + 10, f.ack); putU32(out.data() + 14, f.nonce);
  putU16(out.data() + 18, static_cast<uint16_t>(f.payload.size()));
  if (!f.payload.empty()) std::memcpy(out.data() + kHeaderLen, f.payload.data(), f.payload.size());
  // CRC32 覆盖头部 20 字节与 len 字节 payload，不含尾部 4 字节自身。
  uint32_t c = crc32(out.data(), kHeaderLen + f.payload.size());
  putU32(out.data() + kHeaderLen + f.payload.size(), c);
  return out;
}
// decodeFrame：校验并解析单张 UDP 数据报；成功返回 true 并填充 f，失败返回 false 并写入短码 sc 与原因 detail。
// 校验顺序：总长 → 版本 → 类型 → len 与实际长度匹配 → CRC32 → 载荷长度；任何一步失败都不抛异常。
bool decodeFrame(const uint8_t* data, size_t n, Frame& f, std::string& sc, std::string& detail) {
  f = Frame{};
  if (n < kMinFrameLen) { sc = "E_FRAME"; detail = "datagram shorter than 24 bytes"; return false; }
  f.version = data[0];
  if (f.version != kProtoVer) { sc = "E_VERSION"; detail = "unsupported protocol version " + std::to_string(static_cast<unsigned>(f.version)); return false; }
  f.type = data[1];
  if (f.type != kTypeData && f.type != kTypeAck && f.type != kTypeFrag) { sc = "E_TYPE"; detail = "unknown frame type " + std::to_string(static_cast<unsigned>(f.type)); return false; }
  // 解析固定字段与 len；len 大于 kMaxPayload 或与数据报实际长度不匹配即拒收，不分配超限内存。
  f.session = getU32(data + 2); f.seq = getU32(data + 6);
  f.ack = getU32(data + 10); f.nonce = getU32(data + 14);
  uint16_t len = getU16(data + 18);
  if (len > kMaxPayload || n != kHeaderLen + static_cast<size_t>(len) + kCrcLen) {
    sc = "E_FRAME"; detail = "declared len " + std::to_string(len) + " mismatches datagram length " + std::to_string(n);
    return false;
  }
  // CRC32 不符可能是线路损坏或伪造帧，归 E_VERIFY 且不进入交付/去重流程。
  uint32_t expected = getU32(data + kHeaderLen + len);
  uint32_t actual = crc32(data, kHeaderLen + len);
  if (expected != actual) { sc = "E_VERIFY"; detail = "CRC32 mismatch"; return false; }
  f.payload.assign(reinterpret_cast<const char*>(data + kHeaderLen), len);
  if (f.type == kTypeAck) {
    // ACK 允许空 payload（兼容简单 ACK）或 8 字节位图；其他长度按帧格式错误拒绝。
    if (!f.payload.empty() && f.payload.size() != 8) { sc = "E_FRAME"; detail = "ACK payload must be 0 or 8 bytes"; return false; }
  } else if (f.type == kTypeFrag) {
    // FRAG 至少包含 8 字节分片头与 1 字节数据；total/index 与单片长度在此预校验，避免重组阶段处理非法头。
    if (f.payload.size() < 9) { sc = "E_FRAG"; detail = "FRAG payload shorter than 9 bytes"; return false; }
    FragMeta m; parseFrag(f, m);
    if (m.total < 1 || m.total > kMaxFragCount || m.index >= m.total) { sc = "E_FRAG"; detail = "FRAG total/index invalid"; return false; }
    if (m.chunk.size() > kFragChunk) { sc = "E_FRAG"; detail = "FRAG chunk exceeds 512 bytes"; return false; }
  }
  return true;
}
// parseFrag：从已通过 decodeFrame 长度校验的 FRAG payload 读取 frag_id@0、total@4、index@6 与后续 chunk。
void parseFrag(const Frame& f, FragMeta& m) {
  const uint8_t* p = reinterpret_cast<const uint8_t*>(f.payload.data());
  m.fragId = getU32(p);
  m.total = getU16(p + 4);
  m.index = getU16(p + 6);
  m.chunk = f.payload.substr(8);
}
```
条件：见卡头前提；本段为纯内存计算，输入为 UDP 数据报字节或待编码 Frame；`--selftest` 以 DATA 帧编解码与 CRC 翻转验证本段，不涉及 socket。
检测/噪声：无独立行为，随主流程（发送编码、收包解码与自检）触发；解码失败只在调用方按 `frame.reject` 记一次日志，不产生系统遥测。

### 7. 接收端累积 ACK、64 位去重位图与分片重组

本段实现 `ReceiverState`：每个会话维护 `nextSeq`、64 位去重位图与 `frag_id` 索引的重组缓冲。`receive` 先按 `seq` 与 `nextSeq` 判断旧重复、窗口内重复、窗口外丢弃或新帧；新帧交付 DATA 或送入 FRAG 重组，完成后推进连续 `ack`；`purgeExpired` 清理超过 `<REASM_TIMEOUT_S>` 的缓冲并返回清理数量。重复帧不改变位图、不增加 `deliveredCount`，由调用方仅回 ACK。

```cpp
// UDP_beacon重传去重.cpp 第 7/11 段：接收端累积 ACK、64 位去重位图与分片重组
// ReasmBuf：单个 frag_id 的重组缓冲；got[i] 标记第 i 片是否已收到，chunks[i] 保存对应字节，firstMs 为首片到达时间。
struct ReasmBuf {
  uint16_t total = 0, gotCount = 0;
  uint64_t firstMs = 0;
  std::vector<uint8_t> got;
  std::vector<std::string> chunks;
};
// RecvStatus：接收判定结果；重复与窗口外不交付，FRAG 冲突不确认该 seq，重组完成才生成一条应用消息。
enum RecvStatus {
  kRecvInvalid, kRecvOldDup, kRecvWindowDup, kRecvOutOfWindow,
  kRecvFragConflict, kRecvAcceptedData, kRecvAcceptedFrag, kRecvReasmComplete
};
// RecvOutcome：receive 的结果；assembled 在 DATA 接收或 FRAG 重组完成时保存完整应用载荷。
struct RecvOutcome {
  RecvStatus status = kRecvInvalid;
  uint32_t fragId = 0;
  uint16_t index = 0, total = 0;
  std::string assembled;
};
// ReceiverState：单会话接收状态；nextSeq 是最小未连续收到序号，累积 ack=nextSeq-1，位图位 i 表示 nextSeq+i 已收到。
struct ReceiverState {
  uint32_t nextSeq = 1, deliveredCount = 0, duplicates = 0;
  uint64_t bitmap = 0;
  std::map<uint32_t, ReasmBuf> reasm;
  // purgeExpired：删除超过 timeoutMs 的重组缓冲，返回删除数量；超时从该 frag_id 首片到达时间起算。
  uint32_t purgeExpired(uint64_t now, uint32_t timeoutMs) {
    uint32_t expired = 0;
    for (auto it = reasm.begin(); it != reasm.end();) {
      // 单调时钟差与毫秒超时比较；超时清理后迟到分片会新建缓冲并在下一次超时再丢弃。
      if (now >= it->second.firstMs && now - it->second.firstMs >= timeoutMs) { it = reasm.erase(it); ++expired; }
      else ++it;
    }
    return expired;
  }
  // receive：处理一帧 DATA/FRAG（ACK 由调用方过滤）；输入已验证版本/CRC 的 Frame、当前单调毫秒与重组超时毫秒。
  // 返回 RecvOutcome；重复/窗口外不交付且不改位图；FRAG 冲突丢弃缓冲且不置位；新帧置位并推进连续 ack。
  RecvOutcome receive(const Frame& f, uint64_t now, uint32_t reasmTimeoutMs) {
    RecvOutcome out;
    // seq 小于 nextSeq 说明属于已连续确认的历史帧，按旧重复处理。
    if (f.seq < nextSeq) { out.status = kRecvOldDup; ++duplicates; return out; }
    uint32_t delta = f.seq - nextSeq;
    // 位图只覆盖 nextSeq..nextSeq+63；更远的序号因窗口不匹配直接记窗口外，不改变状态也不确认。
    if (delta >= 64) { out.status = kRecvOutOfWindow; return out; }
    uint64_t bit = 1ULL << delta;
    // 对应位已置 1 表示本窗口内重复到达：只记重复计数，不重复交付。
    if (bitmap & bit) { out.status = kRecvWindowDup; ++duplicates; return out; }
    if (f.type == kTypeFrag) {
      FragMeta m; parseFrag(f, m);
      auto it = reasm.find(m.fragId);
      // 同 frag_id 缓冲已超时则当场丢弃，按新缓冲处理，避免旧片与新片拼接。
      if (it != reasm.end() && now >= it->second.firstMs && now - it->second.firstMs >= reasmTimeoutMs) {
        reasm.erase(it); it = reasm.end();
      }
      // 同一 frag_id 的 total 与首片不同属于分片头冲突；丢弃缓冲并不确认当前 seq，由调用方记 E_FRAG。
      if (it != reasm.end() && it->second.total != m.total) {
        reasm.erase(it); out.status = kRecvFragConflict; out.fragId = m.fragId; return out;
      }
      if (it == reasm.end()) {
        ReasmBuf b;
        b.total = m.total; b.got.assign(m.total, 0); b.chunks.resize(m.total); b.firstMs = now;
        reasm[m.fragId] = std::move(b);
        it = reasm.find(m.fragId);
      }
      ReasmBuf& b = it->second;
      // 只有当 index 尚未收到时才写入；不同 seq 携带同一 frag_id/index 时保留首份内容。
      if (!b.got[m.index]) { b.got[m.index] = 1; b.chunks[m.index] = m.chunk; ++b.gotCount; }
      out.fragId = m.fragId; out.index = m.index; out.total = m.total;
      if (b.gotCount == b.total) {
        // 全部分片到齐：按 index 0..total-1 拼接为完整应用载荷，删除缓冲并交付一次。
        std::string assembled;
        size_t totalLen = 0;
        for (const auto& c : b.chunks) totalLen += c.size();
        assembled.reserve(totalLen);
        for (const auto& c : b.chunks) assembled += c;
        reasm.erase(it);
        out.status = kRecvReasmComplete; out.assembled = std::move(assembled); ++deliveredCount;
      } else {
        out.status = kRecvAcceptedFrag;
      }
    } else if (f.type == kTypeData) {
      // DATA 帧首次到达即作为一条应用消息交付；重复序号不会到达此分支。
      out.status = kRecvAcceptedData; out.assembled = f.payload; ++deliveredCount;
    } else {
      return out;
    }
    // 新帧置位后，只要 bit0 为 1 就右移位图并递增 nextSeq，累积 ack 随之前进。
    bitmap |= bit;
    while (bitmap & 1ULL) { bitmap >>= 1; ++nextSeq; }
    return out;
  }
};
```
条件：见卡头前提；本段依赖 `decodeFrame` 已校验版本/CRC/分片头，`receive` 只处理 `DATA`/`FRAG`；重组缓冲上限由 `kMaxFragCount` 与会话表上限约束。
检测/噪声：无独立行为，随主流程（服务端收包）触发；重复帧由调用方记 `dedup.hit`，超时由 `purgeExpired` 计数后记 `reasm.timeout`，本段自身不打日志、不发包。

### 8. 发送端窗口、分片入队、ACK 处理与指数退避重传

本段实现 `SenderState`：`queueMessage` 把应用载荷直接编成 `DATA` 帧或按 512 字节切片成多个 `FRAG` 帧进入待发队列；`sendNew` 在窗口有空位时分配 `seq`/`nonce` 与完整编码字节并 `sendto`；`onAck` 按累积 `ack` 与 8 字节选择性确认位图移除窗口帧；`checkRetransmit` 在同一份编码字节上重发并按 `<RTO_MIN_MS>`→`<RTO_MAX_MS>` 翻倍退避，超过 `<MAX_RETX>` 抛 `E_TIMEOUT`；`nextWaitMs` 给出下一次 `select` 等待上限。

```cpp
// UDP_beacon重传去重.cpp 第 8/11 段：发送端窗口、分片入队、ACK 处理与指数退避重传
// OutFrame：已发送但未确认的窗口帧；wire 保存首次编码结果，重传原样重发以保证 seq/nonce/CRC 不变。
struct OutFrame {
  Frame frame;
  std::vector<uint8_t> wire;
  uint32_t rtoMs = 0, retries = 0;
  uint64_t lastSendMs = 0;
};
// SenderState：单个客户端发送状态；pending 待发应用/分片帧，inflight 已发未确认帧（大小不超过 WINDOW_SIZE）。
struct SenderState {
  uint32_t nextSeq = 1, cumulativeAck = 0, sentCount = 0, retxCount = 0, ackCount = 0;
  std::deque<Frame> pending;
  std::deque<OutFrame> inflight;
  // queueMessage：把一条应用载荷入队；<=512 字节为 DATA，超过则按 512 字节切片为 FRAG（每片 frag_id 相同、total/index 递增）。
  // 输入：Config（session）与载荷；分片数超过 kMaxFragCount 时抛 CardError(3,"E_FRAG")。
  void queueMessage(const Config& cfg, const std::string& payload) {
    if (payload.size() <= kFragChunk) {
      Frame f; f.type = kTypeData; f.session = cfg.session; f.payload = payload;
      pending.push_back(std::move(f));
      return;
    }
    size_t total = (payload.size() + kFragChunk - 1) / kFragChunk;
    if (total > kMaxFragCount) throw CardError(3, "E_FRAG", "message needs " + std::to_string(total) + " fragments > limit");
    // 每个应用消息分配一个随机非零 frag_id，接收端据此在乱序到达时归并分片。
    uint32_t fragId = nextNonce();
    for (size_t idx = 0; idx < total; ++idx) {
      size_t off = idx * kFragChunk;
      size_t chunkLen = std::min(kFragChunk, payload.size() - off);
      std::string p(8 + chunkLen, '\0');
      uint8_t* h = reinterpret_cast<uint8_t*>(&p[0]);
      putU32(h, fragId);
      putU16(h + 4, static_cast<uint16_t>(total));
      putU16(h + 6, static_cast<uint16_t>(idx));
      std::memcpy(&p[8], payload.data() + off, chunkLen);
      Frame f; f.type = kTypeFrag; f.session = cfg.session; f.payload = std::move(p);
      pending.push_back(std::move(f));
    }
  }
  // sendNew：在 inflight.size() < windowSize 且 pending 非空时分配 seq/ack/nonce，编码并 sendto；发送失败抛 E_NET。
  void sendNew(const Config& cfg, SOCKET s, const sockaddr_in& dst, uint64_t now) {
    while (inflight.size() < cfg.windowSize && !pending.empty()) {
      Frame f = std::move(pending.front()); pending.pop_front();
      // 发送时才分配 seq 与 nonce，保证只发给已获得窗口槽位的帧；ack 捎带当前累积确认。
      f.version = kProtoVer; f.session = cfg.session; f.seq = nextSeq++; f.ack = cumulativeAck; f.nonce = nextNonce();
      std::vector<uint8_t> wire = encodeFrame(f);
      int n = sendto(s, reinterpret_cast<const char*>(wire.data()), static_cast<int>(wire.size()), 0,
                     reinterpret_cast<const sockaddr*>(&dst), sizeof(dst));
      if (n == SOCKET_ERROR) throw CardError(2, "E_NET", "sendto failed: " + wsaError(WSAGetLastError()));
      OutFrame of;
      of.frame = std::move(f); of.wire = std::move(wire);
      of.rtoMs = cfg.rtoMinMs; of.retries = 0; of.lastSendMs = now;
      uint32_t seqSaved = of.frame.seq;
      uint8_t typeSaved = of.frame.type;
      size_t wireBytes = of.wire.size();
      uint32_t windowUsed = static_cast<uint32_t>(inflight.size() + 1);
      inflight.push_back(std::move(of));
      ++sentCount;
      logEvent(1, "INFO", "frame.sent", cfg.session, 0,
               "seq=" + std::to_string(seqSaved) + " type=" + std::string(typeSaved == kTypeData ? "DATA" : "FRAG") +
               " window=" + std::to_string(windowUsed) + "/" + std::to_string(cfg.windowSize),
               "", remoteOf(dst), static_cast<int>(wireBytes));
    }
  }
  // onAck：处理服务端 ACK；cumulative ack 与 8 字节位图共同判定已确认帧，移除并返回本次新确认帧数。
  uint32_t onAck(const Frame& f) {
    uint64_t bm = 0;
    // 本卡服务端总是发送 8 字节位图；空 payload 兼容为无选择性确认，仅按累积 ack 处理。
    if (f.payload.size() == 8) bm = getU64(reinterpret_cast<const uint8_t*>(f.payload.data()));
    if (f.ack > cumulativeAck) cumulativeAck = f.ack;
    uint32_t newly = 0;
    for (auto it = inflight.begin(); it != inflight.end();) {
      uint32_t seq = it->frame.seq;
      bool acked = (seq <= f.ack);
      // 位图位 i 对应 seq = f.ack + 1 + i，只对 64 位窗口内的序号解释位图。
      if (!acked && seq > f.ack) {
        uint32_t d = seq - f.ack - 1;
        if (d < 64 && ((bm >> d) & 1ULL)) acked = true;
      }
      if (acked) { ++newly; ++ackCount; it = inflight.erase(it); }
      else ++it;
    }
    return newly;
  }
  // checkRetransmit：遍历窗口帧，到达 RTO 则重发同份 wire；超过 maxRetx 时记 frame.retx_failed 并抛 E_TIMEOUT。
  void checkRetransmit(const Config& cfg, SOCKET s, const sockaddr_in& dst, uint64_t now) {
    for (auto& of : inflight) {
      if (now >= of.lastSendMs && now - of.lastSendMs < of.rtoMs) continue;
      // retries 记录已完成的重传次数：达到上限后下一次到期即判失败，语义为“最多重传 MAX_RETX 次”。
      if (of.retries >= cfg.maxRetx) {
        logEvent(3, "ERROR", "frame.retx_failed", cfg.session, 2,
                 "seq=" + std::to_string(of.frame.seq) + " exceeded max_retx=" + std::to_string(cfg.maxRetx),
                 "E_TIMEOUT: retransmissions exhausted", remoteOf(dst), static_cast<int>(of.wire.size()));
        throw CardError(2, "E_TIMEOUT", "seq " + std::to_string(of.frame.seq) + " not acknowledged after max_retx");
      }
      int n = sendto(s, reinterpret_cast<const char*>(of.wire.data()), static_cast<int>(of.wire.size()), 0,
                     reinterpret_cast<const sockaddr*>(&dst), sizeof(dst));
      if (n == SOCKET_ERROR) throw CardError(2, "E_NET", "sendto retransmit failed: " + wsaError(WSAGetLastError()));
      ++of.retries;
      ++retxCount;
      // 下次 RTO 翻倍并封顶 RTO_MAX；先计算再记录日志，使日志中的 next_rto_ms 与下一次等待一致。
      uint32_t nextRto = of.rtoMs;
      if (nextRto <= cfg.rtoMaxMs / 2) nextRto *= 2; else nextRto = cfg.rtoMaxMs;
      if (nextRto > cfg.rtoMaxMs) nextRto = cfg.rtoMaxMs;
      of.rtoMs = nextRto;
      of.lastSendMs = now;
      logEvent(2, "WARN", "frame.retransmit", cfg.session, 0,
               "seq=" + std::to_string(of.frame.seq) + " attempt=" + std::to_string(of.retries) + "/" +
               std::to_string(cfg.maxRetx) + " next_rto_ms=" + std::to_string(nextRto),
               "", remoteOf(dst), static_cast<int>(of.wire.size()));
    }
  }
  // nextWaitMs：返回下一次 select 等待毫秒数：取 udpTimeoutMs 与最近 RTO 剩余时间的较小值，最小 1 ms。
  int nextWaitMs(uint32_t maxWaitMs, uint64_t now) const {
    uint64_t best = maxWaitMs;
    for (const auto& of : inflight) {
      if (now < of.lastSendMs) continue;
      uint64_t elapsed = now - of.lastSendMs;
      uint64_t remaining = (elapsed >= of.rtoMs) ? 0 : (of.rtoMs - elapsed);
      if (remaining < best) best = remaining;
    }
    if (best == 0) return 1;
    if (best > maxWaitMs) best = maxWaitMs;
    return static_cast<int>(best);
  }
};
```
条件：见卡头前提；本段只在客户端调用，`sendto` 与 `select` 依赖已创建并绑定的目标地址；重传次数耗尽或发送失败时抛 `CardError` 由 `main` 退出 2。
检测/噪声：`sendNew` 对应 `frame.sent`，`checkRetransmit` 对应 `frame.retransmit`（同 `seq`、同 `nonce`、同字节长度再次出现在线缆上）；`onAck` 不单独记日志，由客户端循环记 `ack.recv`。

### 9. WinSock 初始化、UDP socket 构造与服务端单包处理

本段实现 `WsaGuard`/`SocketGuard` 两个 RAII 守卫、`createUdpSocket`（`getaddrinfo` + `socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP)`，服务端角色再 `bind`）与 `sendAck`/`ServerStats`/`handleDatagram`。`handleDatagram` 解码并校验版本/CRC/session/type，按 `(session, seq)` 更新会话表，处理重复只回 ACK 不交付，处理 FRAG 重组与超时清理，最后回 8 字节位图 ACK；服务端收到非法包只记 `WARN` 继续运行。

```cpp
// UDP_beacon重传去重.cpp 第 9/11 段：WinSock 初始化、UDP socket 构造与服务端单包处理
// WsaGuard：构造时 WSAStartup(2.2)，失败抛 E_NET(2)；析构时 WSACleanup，禁止拷贝避免重复清理。
struct WsaGuard {
  bool active = false;
  WsaGuard() {
    WSADATA wd{};
    int r = WSAStartup(MAKEWORD(2, 2), &wd);
    if (r != 0) throw CardError(2, "E_NET", "WSAStartup failed: " + wsaError(r));
    active = true;
  }
  ~WsaGuard() { if (active) WSACleanup(); }
  WsaGuard(const WsaGuard&) = delete;
  WsaGuard& operator=(const WsaGuard&) = delete;
};
// SocketGuard：析构时 closesocket；构造接收 createUdpSocket 返回的句柄。
struct SocketGuard {
  SOCKET s = INVALID_SOCKET;
  explicit SocketGuard(SOCKET x = INVALID_SOCKET) : s(x) {}
  ~SocketGuard() { if (s != INVALID_SOCKET) closesocket(s); }
  SocketGuard(const SocketGuard&) = delete;
  SocketGuard& operator=(const SocketGuard&) = delete;
};
// createUdpSocket：解析 host:port 为 IPv4 地址并创建 UDP socket；bindServer=true 时 bind 到该地址。
// 失败分支：getaddrinfo/socket 失败归 E_NET(2)，bind 返回 WSAEACCES 归 E_PERM(4)；成功后 outAddr 返回目标/本地地址。
SOCKET createUdpSocket(const Config& cfg, bool bindServer, sockaddr_in& outAddr) {
  addrinfo hints{};
  hints.ai_family = AF_INET; hints.ai_socktype = SOCK_DGRAM; hints.ai_protocol = IPPROTO_UDP;
  if (bindServer) hints.ai_flags = AI_PASSIVE;
  addrinfo* res = nullptr;
  std::string port = std::to_string(cfg.port);
  int g = getaddrinfo(cfg.host.c_str(), port.c_str(), &hints, &res);
  if (g != 0 || !res) throw CardError(2, "E_NET", "getaddrinfo failed: " + std::to_string(g));
  sockaddr_in addr{};
  std::memcpy(&addr, res->ai_addr, sizeof(addr));
  freeaddrinfo(res);
  // 按需求行固定以 AF_INET / SOCK_DGRAM / IPPROTO_UDP 创建；UDP 无连接，客户端不调用 connect。
  SOCKET s = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
  if (s == INVALID_SOCKET) throw CardError(2, "E_NET", "socket failed: " + wsaError(WSAGetLastError()));
  if (bindServer) {
    if (bind(s, reinterpret_cast<const sockaddr*>(&addr), sizeof(addr)) == SOCKET_ERROR) {
      int e = WSAGetLastError();
      closesocket(s);
      if (e == WSAEACCES) throw CardError(4, "E_PERM", "bind denied: " + wsaError(e));
      throw CardError(2, "E_NET", "bind failed: " + wsaError(e));
    }
  }
  outAddr = addr;
  return s;
}
// ServerStats：服务端累计计数，用于 server.stop 摘要与日志排查。
struct ServerStats { uint32_t datagrams = 0, rejected = 0, duplicates = 0, delivered = 0; };
// sendAck：向请求来源回 ACK 帧，ack 为累积确认 nextSeq-1，payload 为 8 字节大端去重位图，nonce 回显请求值。
// 发送失败只记 WARN 不抛异常，让服务端继续处理后续数据报；成功时 DEBUG 记录 ack.sent。
void sendAck(SOCKET s, const sockaddr_in& to, const Frame& req, const ReceiverState& st) {
  Frame a;
  a.type = kTypeAck; a.session = req.session; a.seq = 0; a.ack = st.nextSeq - 1; a.nonce = req.nonce;
  a.payload.resize(8);
  putU64(reinterpret_cast<uint8_t*>(&a.payload[0]), st.bitmap);
  std::vector<uint8_t> wire = encodeFrame(a);
  int n = sendto(s, reinterpret_cast<const char*>(wire.data()), static_cast<int>(wire.size()), 0,
                 reinterpret_cast<const sockaddr*>(&to), sizeof(to));
  if (n == SOCKET_ERROR) {
    logEvent(2, "WARN", "net.send_failed", req.session, 2, "ACK sendto failed",
             "E_NET: " + wsaError(WSAGetLastError()), remoteOf(to), static_cast<int>(wire.size()));
  } else {
    logEvent(0, "DEBUG", "ack.sent", req.session, 0,
             "ACK sent: ack=" + std::to_string(a.ack) + " bitmap=" + hexU64(st.bitmap), "", remoteOf(to), n);
  }
}
// handleDatagram：处理一张客户端 UDP 数据报；校验失败/会话 0/误发 ACK/表满只记日志并丢弃，合法帧更新会话状态后必回 ACK。
// 重复 seq 对应 dedup.hit，仅回 ACK 不重复交付；FRAG 完整后记 reasm.complete；每包前清理该会话超时重组缓冲。
void handleDatagram(const Config& cfg, SOCKET s, const sockaddr_in& from, const uint8_t* data, size_t len,
                    std::map<uint32_t, ReceiverState>& sessions, uint64_t now, ServerStats& stats) {
  ++stats.datagrams;
  Frame f; std::string sc, detail;
  if (!decodeFrame(data, len, f, sc, detail)) {
    ++stats.rejected;
    logEvent(2, "WARN", "frame.reject", 0, rcOfShort(sc.c_str()), "datagram rejected: " + detail,
             sc + ": " + detail, remoteOf(from), static_cast<int>(len));
    return;
  }
  // session=0 在日志中表示未知会话，线缆上禁止使用，按 E_ARG 丢弃且不回包。
  if (f.session == 0) {
    ++stats.rejected;
    logEvent(2, "WARN", "frame.reject", 0, 1, "session 0 rejected", "E_ARG: session must be non-zero", remoteOf(from), static_cast<int>(len));
    return;
  }
  // 客户端只应发送 DATA/FRAG；ACK 由服务端发出，收到 ACK 按 E_TYPE 拒绝。
  if (f.type == kTypeAck) {
    ++stats.rejected;
    logEvent(2, "WARN", "frame.reject", f.session, 3, "client must not send ACK frames", "E_TYPE: unexpected ACK", remoteOf(from), static_cast<int>(len));
    return;
  }
  auto it = sessions.find(f.session);
  if (it == sessions.end()) {
    if (sessions.size() >= kMaxSessions) {
      ++stats.rejected;
      logEvent(2, "WARN", "frame.reject", f.session, 2, "session table full; datagram dropped",
               "E_RATE_LIMIT: sessions=" + std::to_string(sessions.size()), remoteOf(from), static_cast<int>(len));
      return;
    }
    it = sessions.emplace(f.session, ReceiverState{}).first;
    logEvent(1, "INFO", "session.new", f.session, 0, "new session state created", "", remoteOf(from));
  }
  ReceiverState& st = it->second;
  uint32_t timeoutMs = cfg.reasmTimeoutS * 1000u;
  // 收包前先清理该会话已超时的重组缓冲，超时事件单独记 reasm.timeout（rc=2, E_TIMEOUT）。
  uint32_t expired = st.purgeExpired(now, timeoutMs);
  if (expired) logEvent(2, "WARN", "reasm.timeout", f.session, 2,
                        "reassembly buffers expired: count=" + std::to_string(expired),
                        "E_TIMEOUT: reassembly timeout", remoteOf(from));
  RecvOutcome oc = st.receive(f, now, timeoutMs);
  switch (oc.status) {
    case kRecvOldDup:
    case kRecvWindowDup:
      ++stats.duplicates;
      logEvent(1, "INFO", "dedup.hit", f.session, 0,
               "duplicate seq=" + std::to_string(f.seq) + " re-acked only", "", remoteOf(from), static_cast<int>(len));
      break;
    case kRecvOutOfWindow:
      logEvent(2, "WARN", "dedup.out_of_window", f.session, 0,
               "seq=" + std::to_string(f.seq) + " beyond 64-frame window ignored", "", remoteOf(from), static_cast<int>(len));
      break;
    case kRecvFragConflict:
      ++stats.rejected;
      logEvent(2, "WARN", "frag.conflict", f.session, 3,
               "fragment header conflict: frag_id=" + std::to_string(oc.fragId), "E_FRAG: total mismatch", remoteOf(from), static_cast<int>(len));
      break;
    case kRecvAcceptedData:
      ++stats.delivered;
      logEvent(1, "INFO", "frame.deliver", f.session, 0,
               "delivered DATA seq=" + std::to_string(f.seq) + " bytes=" + std::to_string(oc.assembled.size()),
               "", remoteOf(from), static_cast<int>(oc.assembled.size()));
      break;
    case kRecvAcceptedFrag:
      logEvent(0, "DEBUG", "frag.accept", f.session, 0,
               "frag accepted: frag_id=" + std::to_string(oc.fragId) + " index=" + std::to_string(oc.index) + "/" +
               std::to_string(oc.total) + " seq=" + std::to_string(f.seq), "", remoteOf(from), static_cast<int>(len));
      break;
    case kRecvReasmComplete:
      ++stats.delivered;
      logEvent(1, "INFO", "reasm.complete", f.session, 0,
               "reassembly complete: frag_id=" + std::to_string(oc.fragId) + " bytes=" + std::to_string(oc.assembled.size()),
               "", remoteOf(from), static_cast<int>(oc.assembled.size()));
      break;
    default:
      break;
  }
  // 无论新帧、重复还是窗口外，都回当前累积 ACK 与 64 位去重位图；重复帧不推进状态也不重复交付。
  sendAck(s, from, f, st);
}
```
条件：见卡头前提；服务端已 `bind` 到 `<C2_HOST>:<C2_PORT>`；只处理每张数据报一个完整帧，不重组 UDP IP 分片；单会话重组缓冲数量受 `frag_id` 与超时清理约束。
检测/噪声：每张到达数据报产生一条 DEBUG `frag.accept`/`ack.sent` 或 INFO `frame.deliver`/`dedup.hit`；非法包产生 WARN `frame.reject`；服务端 `sendto` 失败记 `net.send_failed`。

### 10. 服务端与客户端事件循环

本段实现 `runServer` 与 `runClient` 两个主循环。服务端在 `<UDP_TIMEOUT_MS>` 内 `select` 等待可读，空闲时清理所有会话的超时重组缓冲，可读时 `recvfrom` 后交给 `handleDatagram`，按 Ctrl+C 置停止标志后正常退出 0。客户端按 `--beacon-interval-ms`（毫秒）逐条或连续入队演示载荷，循环执行 `sendNew`→`checkRetransmit`→`select`→排空 `recvfrom`→`onAck`，校验响应版本/会话/CRC；全部帧确认后写 `client.done` 并退出 0。

```cpp
// UDP_beacon重传去重.cpp 第 10/11 段：服务端与客户端事件循环
// runServer：绑定 <C2_HOST>:<C2_PORT> 并循环收包；Ctrl+C/Ctrl+Break 置 g_stop 后退出 0，致命 socket 错误抛 CardError 退出 2。
// 失败分支：select/recvfrom 非 WSAECONNRESET/WSAEINTR 错误抛 E_NET；绑定时 WSAEACCES 已在 createUdpSocket 归 E_PERM。
int runServer(const Config& cfg) {
  WsaGuard wsa;
  sockaddr_in local{};
  SocketGuard sock{createUdpSocket(cfg, true, local)};
  SetConsoleCtrlHandler(ctrlHandler, TRUE);
  std::map<uint32_t, ReceiverState> sessions;
  ServerStats stats;
  logEvent(1, "INFO", "server.start", 0, 0,
           "UDP beacon server listening on " + cfg.host + ":" + std::to_string(cfg.port) + " reasm_timeout_s=" + std::to_string(cfg.reasmTimeoutS),
           "", remoteOf(local));
  std::vector<uint8_t> buf(kMaxDatagram + 1, 0);
  while (!g_stop) {
    fd_set rfds; FD_ZERO(&rfds); FD_SET(sock.s, &rfds);
    timeval tv; tv.tv_sec = static_cast<long>(cfg.udpTimeoutMs / 1000); tv.tv_usec = static_cast<long>((cfg.udpTimeoutMs % 1000) * 1000);
    int sel = select(0, &rfds, nullptr, nullptr, &tv);
    if (sel == SOCKET_ERROR) {
      int e = WSAGetLastError();
      // WSAEINTR 由信号或外部中断触发，回到循环顶部重新检查 g_stop。
      if (e == WSAEINTR) continue;
      throw CardError(2, "E_NET", "select failed: " + wsaError(e));
    }
    uint64_t now = nowMs();
    if (sel == 0) {
      // 空闲周期遍历所有会话清理超时重组缓冲，避免没有新包时缓冲一直保留到下次访问。
      uint32_t timeoutMs = cfg.reasmTimeoutS * 1000u;
      for (auto& kv : sessions) {
        uint32_t ex = kv.second.purgeExpired(now, timeoutMs);
        if (ex) logEvent(2, "WARN", "reasm.timeout", kv.first, 2,
                         "reassembly timeout on idle tick: count=" + std::to_string(ex),
                         "E_TIMEOUT: reassembly timeout");
      }
      continue;
    }
    sockaddr_in from{}; int flen = sizeof(from);
    int n = recvfrom(sock.s, reinterpret_cast<char*>(buf.data()), static_cast<int>(buf.size()), 0,
                     reinterpret_cast<sockaddr*>(&from), &flen);
    if (n == SOCKET_ERROR) {
      int e = WSAGetLastError();
      // 未连接 UDP socket 可能因 ICMP 端口不可达返回 WSAECONNRESET，按内部噪声记 DEBUG 后继续。
      if (e == WSAECONNRESET) {
        logEvent(0, "DEBUG", "net.recv_failed", 0, 2, "recvfrom reports ICMP port unreachable",
                 "E_NET: " + wsaError(e), remoteOf(from));
        continue;
      }
      if (e == WSAEINTR) continue;
      throw CardError(2, "E_NET", "recvfrom failed: " + wsaError(e));
    }
    // 缓冲只留 kMaxDatagram+1，收到更长数据报说明截断或超限，直接拒绝防越界解析。
    if (static_cast<size_t>(n) > kMaxDatagram) {
      logEvent(2, "WARN", "frame.reject", 0, 3, "datagram exceeds " + std::to_string(kMaxDatagram) + " bytes",
               "E_FRAME: bytes=" + std::to_string(n), remoteOf(from), n);
      continue;
    }
    handleDatagram(cfg, sock.s, from, buf.data(), static_cast<size_t>(n), sessions, now, stats);
  }
  logEvent(1, "INFO", "server.stop", 0, 0,
           "server stopped cleanly: datagrams=" + std::to_string(stats.datagrams) + " delivered=" + std::to_string(stats.delivered) +
           " duplicates=" + std::to_string(stats.duplicates) + " rejected=" + std::to_string(stats.rejected));
  return 0;
}
// runClient：构造演示载荷并按 beacon_interval_ms 入队，循环发送/重传/收 ACK；全部确认返回 0。
// 失败分支：sendto/select/recvfrom 网络错误抛 E_NET(2)，重传耗尽抛 E_TIMEOUT(2)，响应 session 不符抛 E_AUTH(4)。
int runClient(const Config& cfg) {
  seedRng(cfg.session);
  WsaGuard wsa;
  sockaddr_in target{};
  SocketGuard sock{createUdpSocket(cfg, false, target)};
  SetConsoleCtrlHandler(ctrlHandler, TRUE);
  std::string remote = remoteOf(target);
  logEvent(1, "INFO", "client.start", cfg.session, 0,
           "UDP beacon client started: frames=" + std::to_string(cfg.frames) + " payload_bytes=" + std::to_string(cfg.payloadBytes) +
           " window_size=" + std::to_string(cfg.windowSize) + " beacon_interval_ms=" + std::to_string(cfg.beaconIntervalMs),
           "", remote);
  // 预生成演示载荷：每个固定为 payload_bytes 字节，头部写 frame/session，其余按 0123456789abcdef 循环填充。
  std::vector<std::string> demo;
  demo.reserve(static_cast<size_t>(cfg.frames));
  for (int i = 0; i < cfg.frames; ++i) {
    char head[64];
    std::snprintf(head, sizeof(head), "udp-beacon frame=%d session=%08x ", i + 1, static_cast<unsigned>(cfg.session));
    std::string payload = head;
    while (payload.size() < cfg.payloadBytes) payload.push_back("0123456789abcdef"[payload.size() & 15]);
    payload.resize(cfg.payloadBytes);
    demo.push_back(std::move(payload));
  }
  SenderState sender;
  size_t nextEmit = 0;
  uint64_t startMs = nowMs();
  uint64_t nextEmitMs = startMs;
  std::vector<uint8_t> buf(kMaxDatagram + 1, 0);
  while (!g_stop) {
    uint64_t now = nowMs();
    // 入队调度：interval=0 时一次把全部演示消息放入待发队列；大于 0 时每周期只放一条，形成周期定长 UDP 包。
    while (nextEmit < demo.size() && now >= nextEmitMs) {
      sender.queueMessage(cfg, demo[nextEmit]);
      ++nextEmit;
      if (cfg.beaconIntervalMs > 0) { nextEmitMs = now + cfg.beaconIntervalMs; break; }
    }
    sender.sendNew(cfg, sock.s, target, now);
    if (nextEmit == demo.size() && sender.pending.empty() && sender.inflight.empty()) {
      logEvent(1, "INFO", "client.done", cfg.session, 0,
               "all frames acknowledged: sent=" + std::to_string(sender.sentCount) + " retransmits=" + std::to_string(sender.retxCount) +
               " acks=" + std::to_string(sender.ackCount), "", remote, -1, static_cast<int>(now - startMs));
      return 0;
    }
    sender.checkRetransmit(cfg, sock.s, target, now);
    // 等待时长取 UDP_TIMEOUT_MS、最近 RTO 与下一条演示消息入队时间三者的较小值，保证三件事都不被拖晚。
    uint64_t now2 = nowMs();
    int waitMs = sender.nextWaitMs(cfg.udpTimeoutMs, now2);
    if (nextEmit < demo.size() && cfg.beaconIntervalMs > 0) {
      uint64_t emitWait = (nextEmitMs > now2) ? (nextEmitMs - now2) : 0;
      if (emitWait < static_cast<uint64_t>(waitMs)) waitMs = (emitWait == 0) ? 1 : static_cast<int>(emitWait);
    }
    fd_set rfds; FD_ZERO(&rfds); FD_SET(sock.s, &rfds);
    timeval tv; tv.tv_sec = waitMs / 1000; tv.tv_usec = (waitMs % 1000) * 1000;
    int sel = select(0, &rfds, nullptr, nullptr, &tv);
    if (sel == SOCKET_ERROR) {
      int e = WSAGetLastError();
      if (e == WSAEINTR) continue;
      throw CardError(2, "E_NET", "select failed: " + wsaError(e));
    }
    if (sel == 0) continue;
    // 以零超时 select 循环排空已就绪 ACK；每次 recvfrom 后解码、校验 session 并按 ACK 更新窗口。
    for (;;) {
      fd_set r2; FD_ZERO(&r2); FD_SET(sock.s, &r2);
      timeval zero; zero.tv_sec = 0; zero.tv_usec = 0;
      int ready = select(0, &r2, nullptr, nullptr, &zero);
      if (ready <= 0) break;
      sockaddr_in from{}; int flen = sizeof(from);
      int n = recvfrom(sock.s, reinterpret_cast<char*>(buf.data()), static_cast<int>(buf.size()), 0,
                       reinterpret_cast<sockaddr*>(&from), &flen);
      if (n == SOCKET_ERROR) {
        int e = WSAGetLastError();
        if (e == WSAECONNRESET) {
          logEvent(2, "WARN", "net.recv_failed", cfg.session, 2, "ICMP port unreachable while waiting ACK",
                   "E_NET: " + wsaError(e), remote);
          break;
        }
        if (e == WSAEINTR) break;
        throw CardError(2, "E_NET", "recvfrom failed: " + wsaError(e));
      }
      Frame f; std::string sc, detail;
      if (!decodeFrame(buf.data(), static_cast<size_t>(n), f, sc, detail)) {
        logEvent(2, "WARN", "frame.reject", cfg.session, rcOfShort(sc.c_str()), "response rejected: " + detail,
                 sc + ": " + detail, remoteOf(from), n);
        continue;
      }
      // 响应 session 必须与配置一致；不一致按 E_AUTH(4) 立即退出，不把陌生包当作本会话 ACK。
      if (f.session != cfg.session) {
        logEvent(3, "ERROR", "frame.session_mismatch", cfg.session, 4, "response session mismatch",
                 "E_AUTH: got=" + sessionLogId(f.session), remoteOf(from), n);
        throw CardError(4, "E_AUTH", "response session mismatch");
      }
      if (f.type != kTypeAck) {
        logEvent(2, "WARN", "frame.reject", cfg.session, 3, "unexpected response type",
                 "E_TYPE: type=" + std::to_string(static_cast<unsigned>(f.type)), remoteOf(from), n);
        continue;
      }
      uint32_t newly = sender.onAck(f);
      logEvent(1, "INFO", "ack.recv", cfg.session, 0,
               "ACK recv: cumulative=" + std::to_string(sender.cumulativeAck) + " newly_acked=" + std::to_string(newly),
               "", remote, n);
    }
  }
  logEvent(1, "INFO", "client.stop", cfg.session, 0, "client stopped before all frames acknowledged", "", remote);
  return 0;
}
```
条件：见卡头前提；服务端与客户端各运行一个实例，服务端先启动并监听 `<C2_HOST>:<C2_PORT>`；客户端每轮 `select` 等待不超过 `<UDP_TIMEOUT_MS>`，Ctrl+C 在等待返回后退出。
检测/噪声：服务端收到包即回 32 字节 ACK；客户端默认窗口内突发固定长度 DATA 帧，设置 `--beacon-interval-ms` 后变为周期定长 UDP；重传在与首次发送相同的目标端口上重复同长度包，`duration_ms` 仅在 `client.done` 记录总耗时。

### 11. 只读自检、入口编排与异常兜底

本段实现 `runSelftest`、`run` 与 `main`：`--selftest` 在内存中编码一条 DATA 帧并解码核对字段，再翻转 CRC 验证会被拒绝，不打开 socket、不发送数据报；`run` 先合并配置并设置日志级别，再按角色分派；`main` 捕获 `CardError`、标准异常与未知异常，统一写 `fatal` 并返回 D02 退出码 0–4。

```cpp
// UDP_beacon重传去重.cpp 第 11/11 段：只读自检、入口编排与异常兜底
// runSelftest：内存编解码自检；构造 DATA 帧，编码后解码核对字段一致，再翻转尾部 CRC 字节验证拒绝。
// 失败分支：编码/解码不一致或损坏 CRC 被接受时抛 CardError(3,"E_VERIFY")；成功打印摘要并返回 0，不打开 socket。
int runSelftest(const Config& cfg) {
  seedRng(cfg.session);
  Frame f;
  f.type = kTypeData; f.session = cfg.session; f.seq = 1; f.ack = 0; f.nonce = 0x12345678u; f.payload = "selftest-payload";
  std::vector<uint8_t> wire = encodeFrame(f);
  Frame g; std::string sc, detail;
  if (!decodeFrame(wire.data(), wire.size(), g, sc, detail) || g.type != f.type || g.session != f.session ||
      g.seq != f.seq || g.nonce != f.nonce || g.payload != f.payload) {
    throw CardError(3, "E_VERIFY", "selftest encode/decode mismatch");
  }
  // 翻转最后一个 CRC 字节后，decodeFrame 必须拒绝并返回 E_VERIFY，否则说明完整性校验未生效。
  wire.back() ^= 0xFFu;
  if (decodeFrame(wire.data(), wire.size(), g, sc, detail)) throw CardError(3, "E_VERIFY", "selftest corrupted CRC accepted");
  // 只打印合并后的参数摘要，不打印配置原文、环境变量或载荷；参数均为靶场默认值。
  std::printf("selftest ok: role=%s host=%s port=%u udp_timeout_ms=%u window_size=%u rto_min_ms=%u rto_max_ms=%u max_retx=%u reasm_timeout_s=%u beacon_interval_ms=%u log_level=%s\n",
              cfg.role.c_str(), cfg.host.c_str(), static_cast<unsigned>(cfg.port), cfg.udpTimeoutMs, cfg.windowSize, cfg.rtoMinMs,
              cfg.rtoMaxMs, cfg.maxRetx, cfg.reasmTimeoutS, cfg.beaconIntervalMs, cfg.logLevel.c_str());
  logEvent(1, "INFO", "selftest.ok", cfg.session, 0, "config merged and codec self-check passed (no socket opened)",
           "", cfg.host + ":" + std::to_string(cfg.port));
  return 0;
}
// run：合并配置、设置日志级别、记录 config.loaded，然后按 --selftest 或 role 分派；任何失败以 CardError 抛出。
int run(int argc, char** argv) {
  Config cfg = resolveConfig(argc, argv);
  g_logLevel = levelOf(cfg.logLevel.c_str());
  g_activeSession = cfg.session;
  // 配置摘要只含角色、地址端口、窗口、RTO、重传与重组超时，不含载荷正文或任何凭据。
  logEvent(1, "INFO", "config.loaded", cfg.session, 0,
           "config loaded: role=" + cfg.role + " host=" + cfg.host + " port=" + std::to_string(cfg.port) +
           " udp_timeout_ms=" + std::to_string(cfg.udpTimeoutMs) + " window_size=" + std::to_string(cfg.windowSize) +
           " rto_min_ms=" + std::to_string(cfg.rtoMinMs) + " rto_max_ms=" + std::to_string(cfg.rtoMaxMs) +
           " max_retx=" + std::to_string(cfg.maxRetx) + " reasm_timeout_s=" + std::to_string(cfg.reasmTimeoutS),
           "", cfg.host + ":" + std::to_string(cfg.port));
  if (cfg.selftest) return runSelftest(cfg);
  return cfg.role == "server" ? runServer(cfg) : runClient(cfg);
}
// main：程序入口；捕获 CardError 原样返回 code，标准异常与未知异常归 E_INTERNAL(2)，fatal 日志带活跃 session。
int main(int argc, char** argv) {
  try { return run(argc, argv); }
  catch (const CardError& e) {
    logEvent(3, "ERROR", "fatal", g_activeSession, e.code, "aborted", std::string(e.shortCode) + ": " + e.detail);
    return e.code;
  } catch (const std::exception& e) {
    // 未预期标准异常按 E_INTERNAL(2) 兜底，不把异常栈或文件路径当正常结果输出。
    logEvent(3, "ERROR", "fatal", g_activeSession, 2, "aborted: unexpected exception", "E_INTERNAL: " + std::string(e.what()));
    return 2;
  } catch (...) {
    logEvent(3, "ERROR", "fatal", g_activeSession, 2, "aborted: unknown exception", "E_INTERNAL");
    return 2;
  }
}
```
条件：见卡头前提；`--selftest` 只合并配置并做内存编解码自检，不调用 `WSAStartup`、不创建 socket、不读写配置文件以外的文件；正常联网运行由 `run` 按角色分派到第 10 段。
检测/噪声：`--selftest` 不产生网络包与系统遥测，只在 `stderr` 写 `config.loaded`/`selftest.ok` 并在 `stdout` 打印一行摘要；`fatal` 日志按 `CardError` 的 code/shortCode 或异常分类输出 `rc=0–4`。

## 预期行为与失败分支

正常链路（回环靶场）：先启动 `--role server`，服务端在 `<C2_HOST>:<C2_PORT>` 绑定 UDP socket 并进入 `select` 循环；再启动 `--role client`，客户端按 `--payload-bytes` 生成确定性载荷（大于 512 字节时自动切成 `FRAG` 帧），按窗口填充 `seq=1..N` 的 `DATA`/`FRAG` 帧并 `sendto`。服务端逐包校验版本、`len`、CRC32、`session`、`type`，新 `seq` 置位并交付或送重组，随后回 `ACK`（累积 `ack=nextSeq-1` 加 8 字节去重位图）；客户端收到 ACK 后按累积确认与位图清除窗口帧、补发后续帧，直到 `pending` 与 `inflight` 均空，写 `client.done` 退出 0。重复 `seq` 只回 ACK 不重复交付；超过 `<REASM_TIMEOUT_S>` 的分片缓冲被清理并记 `reasm.timeout`。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不读配置、不建 socket | 0 | `E_OK` |
| 未知参数、缺值、数值/格式越界、`role` 非法、`rto_max_ms < rto_min_ms` | 配置阶段拒绝 | 1 | `E_ARG`（`fatal`） |
| 显式 `--config` / `CSKF_CONFIG` 不存在、路径超 260 字符 | 配置阶段拒绝 | 1 | `E_ARG` |
| JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB、尾随内容 | 文件层拒绝 | 3 | `E_JSON`（`fatal`） |
| JSON 字段类型不符、整数解析失败 | 合并阶段拒绝 | 3 | `E_VERIFY`（`fatal`） |
| `--selftest` | 只合并配置并做内存编解码与损坏 CRC 自检，不打开 socket | 0 | `E_OK`（`selftest.ok`）；自检失败退出 3（`E_VERIFY`） |
| 客户端全部帧在 `<MAX_RETX>` 内确认 | 窗口清空，写 `client.done` | 0 | `E_OK` |
| 服务端按 Ctrl+C/Ctrl+Break | 置停止标志，结束 `select` 后写 `server.stop` | 0 | `E_OK` |
| 客户端按 Ctrl+C/Ctrl+Break | 未完成也按用户中止写 `client.stop` 退出 | 0 | `E_OK` |
| ACK 丢失导致 RTO 到期 | 重发同一 `seq`/`nonce` 字节串，下一次 RTO 翻倍并封顶 `<RTO_MAX_MS>` | — | `frame.retransmit`（`WARN`，`rc=0`） |
| 单帧重传次数达到 `<MAX_RETX>` 后再次到期仍未确认 | 记失败日志并退出 | 2 | `E_TIMEOUT`（`frame.retx_failed`） |
| 重传或被注入的重复 `seq` 到达服务端 | 不更新位图、不交付，只回当前 ACK | — | `dedup.hit`（`INFO`，`rc=0`） |
| `seq` 超出 64 位窗口（`seq - nextSeq >= 64`） | 忽略且不确认，等窗口追近后由发送端重传 | — | `dedup.out_of_window`（`WARN`，`rc=0`） |
| `FRAG` 全部分片到齐 | 按 `index 0..total-1` 拼接为一条应用消息交付一次 | — | `reasm.complete`（`INFO`，`rc=0`） |
| `FRAG` 同一 `frag_id` 的 `total` 与首片不同 | 丢弃缓冲且不确认当前 `seq`，回 ACK 当前状态 | — | `frag.conflict`（`E_FRAG`，`rc=3`） |
| 分片超过 `<REASM_TIMEOUT_S>` 未齐 | 删除缓冲并继续服务，迟到片按新缓冲处理或再次超时 | — | `reasm.timeout`（`E_TIMEOUT`，`rc=2`，进程不退出） |
| 数据报版本/类型/长度/CRC/分片头非法 | 服务端直接丢弃并继续；客户端记警告继续等待重传 | 继续运行 | `frame.reject`（`WARN`，`rc=3`） |
| 客户端收到 `session` 不一致的响应 | 立即退出，不当作本会话 ACK | 4 | `E_AUTH`（`frame.session_mismatch`） |
| 服务端 `bind` 返回 `WSAEACCES` | 立即退出 | 4 | `E_PERM` |
| `WSAStartup`/`getaddrinfo`/`socket`/`sendto`/`select`/`recvfrom` 失败；ICMP 端口不可达后重传耗尽 | 记日志并按网络/超时退出 | 2 | `E_NET` / `E_TIMEOUT` |

说明：本卡线缆格式是本卡自定义的 UDP 数据报帧，与 D03 的 4 字节大端长度前缀（TCP/命名管道/WebSocket 二进制帧）不同，卡内不声称二者线缆兼容；若上层要传 D03 信封，把信封 UTF-8 JSON 作为 `DATA` 或 `FRAG` 的 payload 即可，`sid`/`tid` 等字段仍由信封自身表达，避免与 UDP 帧的 4 字节 `session`/递增 `seq` 混淆。短码按 D02 第 5.2 节归类，`E_VERSION`/`E_TYPE`/`E_FRAME`/`E_VERIFY`/`E_FRAG` 在收包拒绝日志中取 `rc=3`，`E_TIMEOUT` 取 `rc=2`，`E_AUTH` 取 `rc=4`，不新增短码或帧类型。UDP 本身不保证有序、不重也不去重；本卡用应用层 ACK/重传提供可靠交付，用 `(session, seq)` 去重位图提供幂等交付。

## 对应检测观测

以下观测点按需求行、库内检测映射与官方文档整理；本卡未在真实网络、防火墙或 EDR 下采集，精确阈值、字段名与规则名需在隔离靶场核对，未入库的条目写「写卡时回填」。

- **周期定长 UDP 包**：默认 `--payload-bytes 64` 时每张 DATA 数据报为 `20+64+4=88` 字节 UDP 载荷（加 20 字节 IPv4 头与 8 字节 UDP 头后线缆 116 字节），服务端 ACK 固定 `20+8+4=32` 字节；`--payload-bytes` 大于 512 时按 512 字节切片，FRAG 载荷为 `20+8+chunk+4` 字节，`--beacon-interval-ms` 大于 0 时同一五元组按该间隔周期发送。`conn.log`（Zeek JSON/TSV）记录 `proto=udp`、`service`（无解析器时为 `-` 或空）、`id.orig_h`/`id.orig_p`、`id.resp_h`/`id.resp_p`、`duration`、`orig_pkts`/`resp_pkts`、`orig_bytes`/`resp_bytes`、`orig_ip_bytes`/`resp_ip_bytes`、`conn_state`、`history`、`missed_bytes`；`orig_bytes`/`resp_bytes` 是载荷字节口径，`orig_ip_bytes`/`resp_ip_bytes` 含 IP 头，UDP 重复包通常不会像 TCP 那样在 `history` 中标记 `t`，需要结合抓包或包计数判断重传。字段与读法见 [读取 Zeek conn.log 的方向、字节与缺口字段](../../../Zeek日志/读取 Zeek conn.log 的方向、字节与缺口字段.md) 与 [Zeek 日志框架与字段](../../../Zeek日志/Zeek日志框架与字段/说明.md)。
- **无对应 DNS 查询的 UDP 会话**：默认 `<C2_HOST>` 为 IP 字面量 `127.0.0.1` 时，`dns.log` 中没有对应 `id.resp_h`/`query` 的解析记录，主机侧 Sysmon 22（DnsQuery）也不产生该类查询；若把 `<C2_HOST>` 改为 `lab.test`，则 UDP 会话前会出现对应 `dns.log` 查询与 Sysmon 22 记录。可把 `conn.log` 的 `uid` 与 `dns.log` 关联回查：无 DNS 记录且持续出现固定长度 UDP 载荷、对端端口与目标端口固定，是可进一步核查的信号；误报来自 NTP、STUN、QUIC、自定义监控等正常无 DNS 或缓存解析的 UDP 流量。DNS 关联方法见 [用 Zeek uid 回查同一连接的 DNS 事务](../../../DNS解析/用 Zeek uid 回查同一连接的 DNS 事务.md)。
- **重传造成同 seq 重复**：数据报级抓包（`pktmon`、`tshark`/`dumpcap`、交换机镜像）可见同一五元组上重复出现长度相同、`session`/`seq`/`nonce`/CRC 完全相同的帧，重传间隔按 `RTO_MIN_MS`、2×、4× 递增直到 `RTO_MAX_MS`；重传不改变 `seq`，只增加 `orig_pkts` 与 `orig_ip_bytes`。客户端日志 `frame.retransmit` 的 `msg` 含 `seq`、`attempt`、`next_rto_ms`，服务端日志 `dedup.hit` 给出对应重复 `seq`，两者时间对齐可验证。UDP 无序列号时 pcap 只能看到重复内容而非 TCP 重传标记；`conn.log` 的 `history=t` 不能单独用于判 UDP 重传，**写卡时回填**专用 Zeek 脚本或 Suricata 规则名。
- **重传/去重服务端侧**：ACL/防火墙允许入站 UDP 时，服务端在同一端口对每个新序号回 32 字节 ACK；同一客户端端点持续发固定长度 DATA、服务端重在固定 32 字节短应答，形成 `orig_bytes≈88` 与 `resp_bytes≈32` 的小包往返比例（分片时按片数放大）。对同一 `seq` 的重复请求，服务端 `frame.deliver` 只出现一次而 `dedup.hit` 可出现多次；缺失 `dedup.hit` 且重复 `frame.deliver` 则提示去重位图/状态表异常。规则与阈值在隔离靶场核对后**写卡时回填**。
- **防火墙连接日志与主机侧**：Windows 过滤平台安全日志事件 5156（允许连接）/5157（阻止连接，需启用 WFP 审核策略）记录方向、协议（UDP）、源/目标地址与端口、进程路径；Windows 防火墙日志（如 `pfirewall.log`，按实际配置开启记录连接/丢弃）记录 `date time action protocol src-ip dst-ip src-port dst-port size` 等字段，可见周期性出站 UDP 与到达本地端口的 32 字节应答。Sysmon 事件 3（NetworkConnect）在支持协议采集的版本/配置下提供 `Protocol`、`SourceIp`、`SourcePort`、`DestinationIp`、`DestinationPort`、`Image`，但默认配置与 Windows 版本对 UDP 的覆盖不同，需以目标主机实测为准；Sysmon 22 在目标为 IP 字面量时无记录，可与 Zeek `conn.log` 交叉核对。参考 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。
- **ATT&CK 与库内检测映射**：`T1095`（Non-Application Layer Protocol，Command and Control 战术，<https://attack.mitre.org/techniques/T1095/>，2026-12-23 核对）对应本卡的 UDP 自定义协议通道；库内衔接材料为 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（§1 观测层与 §2/§3 的 `conn.log` 字段落地）与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。库内针对 T1095 的专项规则条目与 UDP 固定长度/周期聚类规则：**写卡时回填**。

## 清理与回滚

- 停止进程：服务端与客户端在前台按 Ctrl+C/Ctrl+Break，循环在下一次 `select` 返回后退出 0（客户端未完成时记 `client.stop`，服务端记 `server.stop`）；确认无残留进程：`tasklist | findstr UDP_beacon重传去重`，必要时只结束自建靶场进程。程序本身不创建服务、计划任务、注册表项或后台线程。
- 删除产物与临时文件：`UDP_beacon重传去重.exe`、`.obj`、重定向的 `stderr`/`stdout` 日志、临时 `cskf.json`；核对仓库与工作目录只剩本卡源码与 Markdown，无二进制、日志或配置残留。
- 清除环境变量：PowerShell `Remove-Item Env:CSKF_*` 或 Bash `unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_C2_HOST CSKF_C2_PORT CSKF_UDP_TIMEOUT_MS CSKF_WINDOW_SIZE CSKF_RTO_MIN_MS CSKF_RTO_MAX_MS CSKF_MAX_RETX CSKF_REASM_TIMEOUT_S`；若曾写入系统级环境变量，恢复测试前备份并删除新增项。
- 回滚防火墙与网络设置：若为靶场临时添加过允许 `<C2_PORT>/UDP` 的出站/入站规则（如自建名称 `CSKF-UDP-Lab`），用 `Get-NetFirewallRule -DisplayName "CSKF-UDP-Lab" | Remove-NetFirewallRule` 删除并确认规则列表恢复原状；关闭抓包会话（`pktmon stop` 等）并删除临时抓包文件；不修改系统默认代理或 DNS 配置。
- 复验：服务端停止后 `netstat -ano -p udp | findstr :<C2_PORT>`（Windows）应无对应 UDP 监听端点；`Get-ChildItem Env:CSKF_*` 为空；`UDP_beacon重传去重.exe --selftest` 在无网络环境下退出 0；库内相对链接逐条可打开。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元分段、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符命名与四层注入、JSON Lines 字段、退出码 0–4 与短码分类、依赖版本基线。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）：信封、长度前缀与分片口径，本卡仅作对齐参照并在「预期行为与失败分支」写明传输层差异。
- [控制通道与远程任务代码卡 README](../README.md)：`transport/` 目录导航与同组传输卡索引（本次按限制只写卡文件，未改 README 与交接表）。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)：网络观测层与停止条件衔接材料，仅作相对链接，未复制其正文。
- [读取 Zeek conn.log 的方向、字节与缺口字段](../../../Zeek日志/读取 Zeek conn.log 的方向、字节与缺口字段.md)、[Zeek 日志框架与字段](../../../Zeek日志/Zeek日志框架与字段/说明.md)、[用 Zeek uid 回查同一连接的 DNS 事务](../../../DNS解析/用 Zeek uid 回查同一连接的 DNS 事务.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)：检测观测字段与关联方法，仅作相对链接。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-65 需求行与完成标准。

### 官方文档与标准（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 / 核对内容 |
| --- | --- | --- | --- |
| socket function | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/winsock2/nf-winsock2-socket> | `AF_INET`、`SOCK_DGRAM`、`IPPROTO_UDP` 参数与返回 `INVALID_SOCKET` |
| sendto / recvfrom function | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/winsock2/nf-winsock2-sendto>、<https://learn.microsoft.com/en-us/windows/win32/api/winsock2/nf-winsock2-recvfrom> | 数据报发送/接收缓冲长度、`sockaddr` 与返回 `SOCKET_ERROR` |
| select function（Windows Sockets） | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/winsock2/nf-winsock2-select> | `fd_set`、`timeval` 超时、Windows 下首参数忽略 |
| getaddrinfo / freeaddrinfo function | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/ws2tcpip/nf-ws2tcpip-getaddrinfo>、<https://learn.microsoft.com/en-us/windows/win32/api/ws2tcpip/nf-ws2tcpip-freeaddrinfo> | `AF_INET`/`SOCK_DGRAM`/`IPPROTO_UDP` 与 `AI_PASSIVE` |
| WSAStartup function 与 Winsock error codes | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/winsock2/nf-winsock2-wsastartup>、<https://learn.microsoft.com/en-us/windows/win32/winsock/windows-sockets-error-codes-2> | `MAKEWORD(2,2)`；`WSAECONNRESET`、`WSAEINTR`、`WSAEACCES` |
| GetSystemTime function | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/sysinfoapi/nf-sysinfoapi-getsystemtime> | 返回 UTC `SYSTEMTIME`，用于 RFC 3339 毫秒日志 |
| RFC 768（User Datagram Protocol） | IETF / RFC Editor | <https://www.rfc-editor.org/rfc/rfc768> | 无连接、不保证可靠/有序/去重，本卡在应用层补 ACK/重传/位图 |
| RFC 1952（GZIP file format，§8 CRC-32） | IETF / RFC Editor | <https://www.rfc-editor.org/rfc/rfc1952> | CRC-32 多项式与反射实现参考 |
| RFC 8259（JSON） | IETF / RFC Editor | <https://www.rfc-editor.org/rfc/rfc8259> | 配置 JSON 语法、禁止 NaN/Infinity、UTF-8 无 BOM |
| Sysmon events / Sysmon | Microsoft Learn / Sysinternals | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events>、<https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 事件 3（NetworkConnect）与 22（DnsQuery）字段说明 |
| MITRE ATT&CK：T1095 | The MITRE Corporation | <https://attack.mitre.org/techniques/T1095/> | Non-Application Layer Protocol（最后修改以官方页面为准） |

### 许可

本卡正文与所附 C++17 源码为项目补写原创内容，采用 MIT 许可，取得日期 2026-12-23。Windows SDK、WinSock、Microsoft Learn 文档归 Microsoft 所有，RFC 归 IETF，ATT&CK 归 The MITRE Corporation，Zeek 文档归 Zeek Project and documentation contributors（CC-BY-4.0），仅作出处标注与事实核对；未复制其正文或代码。示例中的会话、端口、日志时间戳与载荷均为虚构或运行时生成测试值；文中不含真实 C2 地址、公网 IP、令牌、凭据与密钥。










