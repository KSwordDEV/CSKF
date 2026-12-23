# Host 与 SNI 分离的域前置客户端（R-C2X-66）
语言/运行时：C++17（MSVC x64 WinHTTP 客户端） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：MSVC 19.3x（VS 2022 17.x x64 工具集）、Windows SDK 10.0.22621（`winhttp.h`/`winhttp.lib`、`wincrypt.h`/`crypt32.lib`） ｜ 前提与权限：仅已授权隔离靶场；自建反向代理或自有 CDN 按 Host 回源、两域名均由靶场自建并持有测试证书；默认连 `<FRONT_HOST>:443`，`--pin-hosts` 临时写 hosts 需管理员 ｜ 动作：`WinHttpOpen → WinHttpConnect(<FRONT_HOST>, 443) → WinHttpOpenRequest(GET, <URI>, ..., WINHTTP_FLAG_SECURE) → WinHttpAddRequestHeaders(hRequest, L"Host: <HOST_HEADER>", -1, WINHTTP_ADDREQ_FLAG_REPLACE 或 WINHTTP_ADDREQ_FLAG_ADD) → WinHttpSendRequest → WinHttpReceiveResponse → 叶证书 SAN/链校验 → WinHttpQueryHeaders(WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER) 判 200 与 X-Lab-Observed-Host 回显核对；400/403/421 或 SAN 不含 <FRONT_HOST> 立即停止重试` ｜ 占位符：`<FRONT_HOST>`、`<HOST_HEADER>`、`<URI>`、`<FRONT_IP>`、`<TLS_CA>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-66 的完整可编译 C++17 单文件实现，源文件保存为 `域前置Host与SNI分离.cpp`（UTF-8 无 BOM）。程序供防守方与学习者在**已授权隔离靶场**复现「TLS SNI 与 HTTP Host 分离」的传输行为：TCP/TLS 连接与 SNI 指向 `<FRONT_HOST>`，TLS 证书按 `<FRONT_HOST>` 校验，随后用 `WinHttpAddRequestHeaders` 把 HTTP `Host` 头改为源站 `<HOST_HEADER>`，由自建反向代理或自有 CDN 按 `Host` 回源到靶场 C2。发送后用 `WinHttpQueryHeaders(..., WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER, ...)` 判 200，并核对该连接实际收到的 `Host` 回显，对照代理/Zeek 的 `ssl.log`、`http.log` 与 Sysmon 22 记录定位检测特征。

全部示例只使用本机回环地址、自建测试服务、测试证书与占位符；程序不执行命令、不创建进程、不写载荷文件、不读取真实凭据，也不包含真实域名、公网 IP 与密钥。通道由靶场前置层按 `Host` 回源：例如自建 nginx 以 `<FRONT_HOST>` 作为 TLS `server_name` 与证书主体，按 `$host == <HOST_HEADER>` 选择上游 C2，并用 `add_header X-Lab-Observed-Host "$host" always;` 回显收到的 `Host`。公共 CDN 普遍拒绝 SNI 与 Host 不一致的域前置，本卡不提供绕过公共 CDN 校验的做法；`<FRONT_HOST>` 与 `<HOST_HEADER>` 两个域名必须由靶场自建并持有测试证书。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。TLS 握手、证书上下文与 WinHTTP 选项口径衔接库内 [自签测试CA与校验](自签测试CA与校验.md)，检测字段见 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 第 2.4、2.5、3.4 节。本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`。

### 调用链关键约定与易错点

1. **SNI 与 Host 的分层来源**：`WinHttpOpen(WINHTTP_ACCESS_TYPE_NO_PROXY)` 不读取系统代理；`WinHttpConnect(hSession, <FRONT_HOST>, 443, 0)` 决定 DNS 查询名、TCP 目标、TLS ClientHello 的 SNI，以及 WinHTTP 默认的证书主机名校验目标。`WinHttpOpenRequest(..., WINHTTP_FLAG_SECURE, ...)` 只开启 TLS，并不改变 SNI。随后 `WinHttpAddRequestHeaders(hRequest, L"Host: <HOST_HEADER>", -1, flags)` 才把 HTTP 层的 `Host` 改为源站域名；两者分离即域前置的可观测本质，抓包时 `ssl.log` 的 `server_name` 与 `http.log` 的 `host` 用同一 `uid` 关联即可见不一致。
2. **`WinHttpAddRequestHeaders` 的标志与长度**：`-1` 表示以 NUL 结尾的宽字符串；`WINHTTP_ADDREQ_FLAG_REPLACE`（默认，`--header-flag replace`）删除 WinHTTP 自动生成的 `Host` 并替换为 `<HOST_HEADER>`，是正常路径；`WINHTTP_ADDREQ_FLAG_ADD`（`--header-flag add`）在不同 WinHTTP 版本上可能与自动生成的 `Host` 并存或被忽略，仅作靶场对照旋钮。替换失败立即退出，不静默发送默认 `Host`。
3. **证书主体必须是 `<FRONT_HOST>`**：程序设置 `WINHTTP_OPTION_SECURITY_FLAGS` 时只加 `SECURITY_FLAG_IGNORE_UNKNOWN_CA | SECURITY_FLAG_IGNORE_REVOCATION`，**不设置** `SECURITY_FLAG_IGNORE_CERT_CN_INVALID`、`SECURITY_FLAG_IGNORE_CERT_DATE_INVALID` 或 `SECURITY_FLAG_IGNORE_CERT_WRONG_USAGE`；WinHTTP 仍校验主机名与有效期，链信任由 `<TLS_CA>` 指向的靶场 PEM CA 在内存中通过 `CertGetCertificateChain` + `CertVerifyCertificateChainPolicy(CERT_CHAIN_POLICY_SSL)` 显式建立，离线模式 `CERT_CHAIN_CACHE_ONLY_URL_RETRIEVAL` 不访问 AIA/CRL。再由 `WINHTTP_OPTION_SERVER_CERT_CONTEXT` 取叶证书并解码 SAN 扩展，要求 DNS SAN **精确包含** `<FRONT_HOST>`（不接受通配符）；SAN 不含 `<FRONT_HOST>` 或 `ERROR_WINHTTP_SECURE_FAILURE(12175)` 均视为前置不可用并立即停止重试。
4. **实际收到的 Host 与状态码核对**：客户端在发送后读取响应头 `X-Lab-Observed-Host`（由自建前置层回显 `$host`）并与 `<HOST_HEADER>` 比对，不一致记 `E_VERIFY`；默认要求该回显存在，`--allow-missing-echo` 仅在前置层不回显时降级为 WARN，此时仍应在服务端访问日志或抓包中人工核对实际 `Host`。状态码经 `WinHttpQueryHeaders(hRequest, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER, ...)` 读取，只有 200 且回显核对通过才算成功；非 200 按 D02 第 5.2 节归类，其中 421（RFC 7540 Misdirected Request）归 `E_VERIFY` 表示前置拒绝 SNI/Host 分离。
5. **停止重试边界**：前置返回 `400`（`E_ARG`）、`403`（`E_AUTH`）、`421`（`E_VERIFY`），或证书 SAN 不含 `<FRONT_HOST>`、TLS 12175、回显 Host 不符，全部**立即停止、不重试**，避免对拒绝域前置的层持续探测。仅本地网络类错误（`E_NET`/`E_TIMEOUT`）每轮允许 1 次重试；`--rounds` 用于重复观察心跳与日志关联，默认 1 轮。
6. **`<FRONT_IP>` 可选 hosts 固定**：默认不修改系统文件；传 `--pin-hosts` 时程序把 `<FRONT_IP> <FRONT_HOST>` 临时追加到系统 hosts 文件，并以 `HostsGuard` 析构恢复原始字节，退出前自动回滚。若已存在同名的不同 IP 条目则拒绝覆盖并退出 4（`E_PERM`）；写 hosts 需管理员权限，且 DNS 客户端缓存需按「清理与回滚」刷新。
7. **通道与范围**：本卡只验证传输层分离与检测观测，不涉及 D03 信封或 D04 鉴权与任务语义；请求为无体 `GET <URI>`，仅带固定 `User-Agent: CSKF-Lab-DomainFront/1.0` 与 `Connection: close`，响应体最多读取 4 KiB 用于确认可读，不解释执行任何下发内容。

## 配置、占位符与日志

四层注入顺序为 `命令行 > CSKF_* 环境变量 > JSON 配置文件（--config / CSKF_CONFIG，默认 ./cskf.json）> 编译期默认宏`。下表 `<URI>`、`<TLS_CA>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` 为 D02 第 2 节固定占位符；`<FRONT_HOST>`、`<HOST_HEADER>`、`<FRONT_IP>` 为清单行指定的本卡扩展占位符，沿用 D02 第 3 节四层注入口径，尚未登记 D02 第 2 节（写卡时回填登记）。所有默认值仅指向 `.test` 保留域名与回环地址。

| 占位符 | 类型与靶场默认值 | JSON 字段 | 环境变量 | 编译期宏 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<FRONT_HOST>` | host，`front.lab.test` | `front_host` | `CSKF_FRONT_HOST` | `CSKF_FRONT_HOST_DEFAULT` | `WinHttpConnect` 目标、TLS SNI 与证书 SAN 主体；1–253 字符小写 FQDN `[a-z0-9.-]`，须与 `<HOST_HEADER>` 不同 |
| `<HOST_HEADER>` | host，`origin.lab.test` | `host_header` | `CSKF_HOST_HEADER` | `CSKF_HOST_HEADER_DEFAULT` | HTTP `Host` 头指向的源站域名；格式同上，由靶场前置层按此值回源到 C2 |
| `<URI>` | string，`/api/v1` | `uri` | `CSKF_URI` | `CSKF_URI_DEFAULT` | 以 `/` 开头，1–256 字符 `[A-Za-z0-9._~/-]`，无 `?`、`#`、空格与连续 `//` |
| `<FRONT_IP>` | ip，`127.0.0.1` | `front_ip` | `CSKF_FRONT_IP` | `CSKF_FRONT_IP_DEFAULT` | IPv4 字面量；仅 `--pin-hosts` 时用于临时 hosts 固定与日志 `remote_addr`，不改写 WinHTTP 目标主机名 |
| `<TLS_CA>` | path，`./certs/ca.crt` | `tls_ca` | `CSKF_TLS_CA` | `CSKF_TLS_CA_DEFAULT` | PEM 编码靶场 CA（≤64 KiB）；用于离线证书链构建与 SSL 策略校验，不提交真实私钥或证书 |
| `<CONFIG_FILE>` | path，`./cskf.json` | —（入口） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` 优先；显式指定但不存在退出 1，拒绝访问退出 4，UTF-8 无 BOM、顶层对象、≤1 MiB |
| `<LOG_LEVEL>` | enum，`INFO` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `DEBUG`/`INFO`/`WARN`/`ERROR`，低于阈值不写 |

程序选项：`--config <path>`、`--front-host <host>`、`--host-header <host>`、`--uri <path>`、`--front-ip <ip>`、`--tls-ca <path>`、`--front-port <uint16>`（默认 443，靶场可用非特权端口对照）、`--header-flag replace|add`（默认 `replace`）、`--rounds <1..10>`（默认 1）、`--timeout-ms <1000..60000>`（默认 10000）、`--pin-hosts`（临时 hosts 固定，需管理员）、`--allow-missing-echo`（放宽前置回显要求，仅靶场对照）、`--selftest`（只读配置与格式自检，不联网、不改 hosts）、`--help`。

隔离靶场 `cskf.json` 示例（合法 JSON；不含真实域名、凭据与私钥）：

```json
{
  "front_host": "front.lab.test",
  "host_header": "origin.lab.test",
  "uri": "/api/v1",
  "front_ip": "127.0.0.1",
  "tls_ca": "./certs/ca.crt",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；`<FRONT_HOST>` 与 `<HOST_HEADER>` 须由靶场自建并配套测试证书，测试后删除临时配置，不提交真实地址与证书。
检测/噪声：读取配置本身不产生网络行为；`config.loaded` 只记合并后的日志级别与模式标记，不打印密钥、证书原文或载荷。

`stderr` 输出 D02 第 4 节 JSON Lines（UTF-8 无 BOM、单条 ≤4 KiB、不写 `null` 占位）：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `domain-front-client`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4），可选 `err`、`remote_addr`（`<FRONT_IP>:<front_port>`）、`bytes`、`duration_ms`。事件名：`config.load`、`config.loaded`、`config.unknown_field`、`hosts.pinned`、`hosts.restored`、`hosts.restore_failed`、`ca.loaded`、`winhttp.request_opened`、`http.host_swap`、`http.host_swap_failed`、`tls.verified`、`front.chain_untrusted`、`front.policy_failed`、`front.san_mismatch`、`front.secure_failure`、`winhttp.network_failure`、`http.status_failed`、`http.status_rejected`、`front.unavailable`、`front.echo_ok`、`front.echo_missing`、`front.echo_mismatch`、`front.echo_absent`、`http.read_failed`、`beacon.ok`、`round.retry`、`round.ok`、`run.ok`、`selftest.begin`、`selftest.ok`、`fatal`。

虚构的单轮成功日志示例（时间戳与域名为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"domain-front-client","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO header_flag=REPLACE pin_hosts=0"}
{"ts":"2026-12-23T08:00:00.125Z","level":"INFO","component":"domain-front-client","event":"winhttp.request_opened","session_id":"","task_id":"","rc":0,"msg":"GET /api/v1 TLS SNI=front.lab.test Host=origin.lab.test","remote_addr":"127.0.0.1:443"}
{"ts":"2026-12-23T08:00:00.140Z","level":"INFO","component":"domain-front-client","event":"tls.verified","session_id":"","task_id":"","rc":0,"msg":"cert chain trusted; SAN contains SNI front.lab.test","remote_addr":"127.0.0.1:443"}
{"ts":"2026-12-23T08:00:00.151Z","level":"INFO","component":"domain-front-client","event":"beacon.ok","session_id":"","task_id":"","rc":0,"msg":"status=200 observed_host=origin.lab.test body_read=128","remote_addr":"127.0.0.1:443","bytes":128,"duration_ms":28}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；可用 `jq -c .` 逐行校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；不写证书 DER、私有密钥、请求体或响应体原文，仅记阶段、状态码、**回显的 Host**（靶场占位域名）、SAN 数量与字节数。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过；全部轮次 `status=200`、SAN 含 `<FRONT_HOST>` 且回显 Host 与 `<HOST_HEADER>` 一致 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值；`<FRONT_HOST>`/`<HOST_HEADER>`/`<URI>`/`<FRONT_IP>`/端口/轮次/超时/日志级别非法；`<FRONT_HOST>` 等于 `<HOST_HEADER>`；显式 `--config` 不存在或不可读；前置或源站返回 `404` |
| 2 | `E_NET` / `E_TIMEOUT` / `E_RATE_LIMIT` / `E_INTERNAL` | DNS 失败、连接被拒/重置、WinHTTP `ERROR_WINHTTP_TIMEOUT`(12002) 或其他网络错误（每轮允许 1 次重试）；`429`→`E_RATE_LIMIT`、`5xx`→`E_INTERNAL` |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` | JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB（`E_JSON`）；字段类型不符、`<TLS_CA>` 解析/链信任失败、SAN 不含 `<FRONT_HOST>`、`ERROR_WINHTTP_SECURE_FAILURE`(12175)、前置返回 `421`、回显 Host 不符或缺失（`E_VERIFY`）；`413`→`E_FRAME` |
| 4 | `E_PERM` / `E_AUTH` | 配置文件/hosts 文件访问被拒、hosts 已有同名不同 IP 条目；前置或源站返回 `401`/`403`（`E_AUTH`，`403` 视为前置不可用并停止重试） |

构建：`cl /nologo /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS 域前置Host与SNI分离.cpp winhttp.lib crypt32.lib`（MSVC 19.3x 及以上、Windows SDK 10.0.22621，输出 `域前置Host与SNI分离.exe`；编译产物不提交）。

校验：`域前置Host与SNI分离.exe --selftest` 与 `jq -e . cskf.json >/dev/null`（只读核对四层配置与占位符格式，退出 0 表示通过，不发网络请求、不修改 hosts）。

## 代码单元

下方按职责分为 11 段，每段依次给出解析、代码块与 `条件：`/`检测/噪声：` 两行；各段按序拼合（去掉各块首行段标注注释）即得可独立编译的 `域前置Host与SNI分离.cpp`，段边界落在函数边界。

### 1. 文件头、靶场默认宏、错误类型与日志辅助

本段给出 C++17 编译前提、WinHTTP/CryptoAPI 头文件、D02 编译期默认宏、长度上限、配置与错误类型，以及 RFC 3339 时间戳、JSON 字符串转义与 JSON Lines 日志函数。`CardError` 把 D02 退出码与短码传到 `main` 统一输出，所有默认域名均为 `.test` 靶场保留域。

```cpp
// 域前置Host与SNI分离.cpp 第 1/10 段：文件头、靶场默认宏、错误类型与日志辅助
// 用途：R-C2X-66 域前置客户端；SNI=<FRONT_HOST>，HTTP Host=<HOST_HEADER>；仅隔离靶场。
// 输入：--config/CSKF_* 环境变量/JSON 配置/编译期宏；输出：stderr 上 D02 JSON Lines。
// 依赖：Windows SDK 10.0.22621（winhttp.lib、crypt32.lib）、MSVC 19.3x x64。
// 边界：不执行命令、不写载荷、不读取真实凭据；不绕过公共 CDN 校验。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // WinHTTP 同步 API 与证书策略 API 所需最低系统版本
#endif
#include <windows.h>
#include <winhttp.h>
#include <wincrypt.h>
#pragma comment(lib, "winhttp.lib")  // WinHTTP：会话、连接、请求与头操作
#pragma comment(lib, "crypt32.lib")  // CryptoAPI：PEM 解析、证书链与 SAN 解码
#include <algorithm>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <map>
#include <string>
#include <vector>
namespace {  // 内部符号仅本翻译单元可见；main 在命名空间外作为统一入口
// D02 第 6.1 节编译期默认宏：仅隔离靶场值，真实域名与地址不得编译进源码。
#ifndef CSKF_FRONT_HOST_DEFAULT
#define CSKF_FRONT_HOST_DEFAULT "front.lab.test"  // SNI 与证书 SAN 主体占位
#endif
#ifndef CSKF_HOST_HEADER_DEFAULT
#define CSKF_HOST_HEADER_DEFAULT "origin.lab.test"  // HTTP Host 头占位
#endif
#ifndef CSKF_URI_DEFAULT
#define CSKF_URI_DEFAULT "/api/v1"  // D02 固定占位符默认值
#endif
#ifndef CSKF_FRONT_IP_DEFAULT
#define CSKF_FRONT_IP_DEFAULT "127.0.0.1"  // 回环地址，仅 hosts 固定与日志
#endif
#ifndef CSKF_TLS_CA_DEFAULT
#define CSKF_TLS_CA_DEFAULT "./certs/ca.crt"  // 靶场 PEM CA 路径
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"  // D02 默认配置入口
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"  // D02 默认日志级别
#endif
// 文件与响应体上限：配置 1 MiB 按 D02 第 2.4 节；CA 64 KiB 足够 PEM 测试链；响应体仅排空 4 KiB。
constexpr size_t kMaxCfgBytes = 1048576;
constexpr size_t kMaxCaBytes = 65536;
constexpr size_t kMaxHostsBytes = 1048576;
constexpr long long kMaxDrainBodyBytes = 4096;
// CardError：受控异常；code 为 D02 第 5.1 节退出码 0–4，shortCode 为第 5.2 节短码。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d) : code(c), shortCode(sc), detail(std::move(d)) {}
};
// Cfg：四层合并后的最终配置；useReplace 选择 REPLACE 或 ADD 两个 Host 头标志。
struct Cfg {
    std::string frontHost = CSKF_FRONT_HOST_DEFAULT, hostHeader = CSKF_HOST_HEADER_DEFAULT;
    std::string uri = CSKF_URI_DEFAULT, frontIp = CSKF_FRONT_IP_DEFAULT;
    std::string tlsCa = CSKF_TLS_CA_DEFAULT, logLevel = CSKF_LOG_LEVEL_DEFAULT;
    std::string cfgPath = CSKF_CONFIG_DEFAULT;
    uint16_t frontPort = 443;  // 清单行默认端口；靶场可用 --front-port 改非特权端口
    uint32_t rounds = 1, timeoutMs = 10000;
    bool cfgExplicit = false, pinHosts = false, allowMissingEcho = false;
    bool useReplace = true, selftest = false, help = false;
};
int g_logRank = 1;  // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR；配置合并后更新
// levelOf：把日志级别名映射为阈值 0..3；-1 表示非法枚举（退出 1，E_ARG）。
int levelOf(const std::string& s) {
    if (s == "DEBUG") return 0;
    if (s == "INFO") return 1;
    if (s == "WARN") return 2;
    if (s == "ERROR") return 3;
    return -1;
}
// toWide：把 ASCII 配置与头文本转为 UTF-16，供 WinHTTP 宽字符 API 使用。
std::wstring toWide(const std::string& s) { return std::wstring(s.begin(), s.end()); }
// wideToUtf8：将 CryptoAPI 返回的宽字符串转为 UTF-8，避免控制台代码页影响日志。
std::string wideToUtf8(const std::wstring& w) {
    if (w.empty()) return "";
    int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), static_cast<int>(w.size()), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return "";
    std::string out(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.c_str(), static_cast<int>(w.size()), &out[0], n, nullptr, nullptr);
    return out;
}
// lowerAscii：仅处理 ASCII 大小写，用于域名、头名与十六进制字符串比较。
std::string lowerAscii(std::string s) {
    for (char& c : s) if (c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');
    return s;
}
// jesc：按 RFC 8259 转义日志字符串，保证单条 JSON Lines 不含裸换行或控制字符。
std::string jesc(const std::string& s) {
    std::string o;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { o += '\\'; o += static_cast<char>(c); }
        else if (c >= 0x20) o += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); o += b; }
    }
    return o;
}
// hex32：把错误位掩码格式化为 0x 前缀十六进制，便于对照 Win32/CryptoAPI 文档。
std::string hex32(uint32_t v) {
    char b[16]; std::snprintf(b, sizeof(b), "0x%08x", v);
    return b;
}
// utcNow：生成 RFC 3339 UTC 毫秒时间戳（带 Z）；GetSystemTime 直接返回 UTC。
std::string utcNow() {
    SYSTEMTIME st; GetSystemTime(&st);
    char b[40];
    std::snprintf(b, sizeof(b), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    return b;
}
// winErr：取系统/WinHTTP 错误文本并去掉尾随换行；仅供本地诊断，不写凭据与载荷。
std::string winErr(DWORD e) {
    wchar_t* raw = nullptr;
    DWORD n = FormatMessageW(FORMAT_MESSAGE_ALLOCATE_BUFFER | FORMAT_MESSAGE_FROM_SYSTEM |
                             FORMAT_MESSAGE_IGNORE_INSERTS, nullptr, e,
                             MAKELANGID(LANG_NEUTRAL, SUBLANG_DEFAULT),
                             reinterpret_cast<LPWSTR>(&raw), 0, nullptr);
    if (!n || !raw) return "Win32 error " + std::to_string(e);
    std::wstring w(raw); LocalFree(raw);
    while (!w.empty() && (w.back() == L'\r' || w.back() == L'\n')) w.pop_back();
    return "Win32 error " + std::to_string(e) + " (" + wideToUtf8(w) + ")";
}
// emitLog：按 D02 第 4 节写一行 JSON Lines 到 stderr；可选字段省略，不写 null 占位。
void emitLog(const char* level, const char* event, int rc, const std::string& msg,
             const char* err = nullptr, const char* remoteAddr = nullptr,
             long long bytes = -1, long long durationMs = -1) {
    int rank = levelOf(level);
    if (rank < 0 || rank < g_logRank) return;
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + level +
                       "\",\"component\":\"domain-front-client\",\"event\":\"" + event +
                       "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
                       ",\"msg\":\"" + jesc(msg.substr(0, 256)) + "\"";
    if (err && *err) line += ",\"err\":\"" + jesc(std::string(err).substr(0, 256)) + "\"";
    if (remoteAddr && *remoteAddr) line += ",\"remote_addr\":\"" + jesc(remoteAddr) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    line += "}\n";
    std::fputs(line.c_str(), stderr); std::fflush(stderr);
}
```
条件：见卡头前提；本段仅定义类型与辅助函数，不执行系统调用，不改环境。
检测/噪声：无独立网络或文件行为；`emitLog` 只在调用方产生事件时向 `stderr` 写单行 JSON Lines，不含真实域名、证书原文与凭据。

### 2. 命令行解析与配置格式校验

本段 `parseArgs` 解析 `--config`、`--front-host`、`--host-header`、`--uri`、`--front-ip`、`--tls-ca`、`--front-port`、`--header-flag`、`--rounds`、`--timeout-ms`、`--pin-hosts`、`--allow-missing-echo`、`--selftest` 与 `--help`；`validateConfig` 对最终合并值做域名、URI、IPv4、端口与日志级别校验，并强制 `<FRONT_HOST>` 与 `<HOST_HEADER>` 分离。

```cpp
// 域前置Host与SNI分离.cpp 第 2/10 段：命令行解析与配置格式校验
// parseArgs：输入 argc/argv，输出填有命令行层取值的 Cfg；未知参数、缺值或越界抛 E_ARG(1)。
// validateConfig：输入合并后的 Cfg，校验各占位符格式与分离前提；失败抛 E_ARG(1)，无返回值。
bool isHostName(const std::string& raw, std::string& out) {
    std::string s = lowerAscii(raw);
    if (s.empty() || s.size() > 253 || s.front() == '.' || s.back() == '.' || s.find("..") != std::string::npos)
        return false;
    size_t start = 0;
    while (start <= s.size()) {
        size_t dot = s.find('.', start);
        std::string label = s.substr(start, dot == std::string::npos ? dot : dot - start);
        if (label.empty() || label.front() == '-' || label.back() == '-') return false;
        for (char c : label) if (!std::isdigit(static_cast<unsigned char>(c)) && (c < 'a' || c > 'z') && c != '-') return false;
        if (dot == std::string::npos) break;
        start = dot + 1;
    }
    out = s;  // 归一化小写，供 SAN、Host 回显与日志做一致性比较
    return true;
}
// isIpv4：仅接受四段十进制 IPv4 字面量，避免把带端口或 CIDR 的值写入 hosts 固定。
bool isIpv4(const std::string& s) {
    int parts = 0; size_t p = 0;
    while (p < s.size() && parts < 4) {
        size_t next = s.find('.', p);
        std::string tok = s.substr(p, next == std::string::npos ? next : next - p);
        if (tok.empty() || tok.size() > 3) return false;
        int v = 0;
        for (char c : tok) { if (!std::isdigit(static_cast<unsigned char>(c))) return false; v = v * 10 + (c - '0'); }
        if (v > 255) return false;
        ++parts;
        if (next == std::string::npos) break;
        p = next + 1;
    }
    return parts == 4 && p == s.size();
}
// isValidUri：D02 第 2.2 节约束；拒绝查询串、片段、空格与连续斜杠。
bool isValidUri(const std::string& s) {
    if (s.empty() || s.size() > 256 || s.front() != '/' || s.find("//") != std::string::npos) return false;
    for (char c : s) {
        unsigned char u = static_cast<unsigned char>(c);
        if (!std::isalnum(u) && c != '.' && c != '_' && c != '~' && c != '/' && c != '-') return false;
    }
    return true;
}
// parseUintRange：把十进制字符串解析到 [lo, hi]，非法或越界返回 false。
bool parseUintRange(const std::string& s, unsigned long long lo, unsigned long long hi, unsigned long long& out) {
    if (s.empty() || s.size() > 10) return false;
    unsigned long long v = 0;
    for (char c : s) {
        if (!std::isdigit(static_cast<unsigned char>(c))) return false;
        v = v * 10 + static_cast<unsigned>(c - '0');
        if (v > hi) return false;
    }
    if (v < lo) return false;
    out = v; return true;
}
// parseArgs：命令行层把六个配置字段显式值写入 cli，未出现时由 loadConfig 交给下层决定；
// 其余开关与数值选项直接写入 Cfg；未知参数或缺值抛 E_ARG(1)。
void parseArgs(int argc, char** argv, Cfg& c, std::map<std::string, std::string>& cli) {
    auto need = [&](int& i, const char* opt) -> std::string {
        if (i + 1 >= argc) throw CardError(1, "E_ARG", std::string("missing value for ") + opt);
        return argv[++i];
    };
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a == "--help") { c.help = true; continue; }
        if (a == "--selftest") { c.selftest = true; continue; }
        if (a == "--pin-hosts") { c.pinHosts = true; continue; }
        if (a == "--allow-missing-echo") { c.allowMissingEcho = true; continue; }
        if (a == "--config") { c.cfgPath = need(i, "--config"); c.cfgExplicit = true; }
        else if (a == "--front-host") cli["front_host"] = need(i, "--front-host");
        else if (a == "--host-header") cli["host_header"] = need(i, "--host-header");
        else if (a == "--uri") cli["uri"] = need(i, "--uri");
        else if (a == "--front-ip") cli["front_ip"] = need(i, "--front-ip");
        else if (a == "--tls-ca") cli["tls_ca"] = need(i, "--tls-ca");
        else if (a == "--log-level") cli["log_level"] = need(i, "--log-level");
        else if (a == "--header-flag") {
            std::string f = need(i, "--header-flag");
            if (f == "replace") c.useReplace = true;
            else if (f == "add") c.useReplace = false;
            else throw CardError(1, "E_ARG", "--header-flag must be replace or add");
        } else if (a == "--front-port" || a == "--rounds" || a == "--timeout-ms") {
            unsigned long long v = 0;
            unsigned long long hi = (a == "--front-port") ? 65535ULL : (a == "--rounds") ? 10ULL : 60000ULL;
            unsigned long long lo = (a == "--front-port") ? 1ULL : (a == "--rounds") ? 1ULL : 1000ULL;
            if (!parseUintRange(need(i, a.c_str()), lo, hi, v)) throw CardError(1, "E_ARG", "invalid value for " + a);
            if (a == "--front-port") c.frontPort = static_cast<uint16_t>(v);
            else if (a == "--rounds") c.rounds = static_cast<uint32_t>(v);
            else c.timeoutMs = static_cast<uint32_t>(v);
        } else throw CardError(1, "E_ARG", "unknown argument: " + a);
    }
}
// validateConfig：最终取值须同时满足域名分离、格式与枚举约束；失败按 E_ARG(1) 退出。
void validateConfig(Cfg& c) {
    std::string front, origin;
    if (!isHostName(c.frontHost, front)) throw CardError(1, "E_ARG", "<FRONT_HOST> must be a lowercase FQDN");
    if (!isHostName(c.hostHeader, origin)) throw CardError(1, "E_ARG", "<HOST_HEADER> must be a lowercase FQDN");
    if (front == origin) throw CardError(1, "E_ARG", "<FRONT_HOST> and <HOST_HEADER> must differ");
    if (!isValidUri(c.uri)) throw CardError(1, "E_ARG", "<URI> charset or length invalid");
    if (!isIpv4(c.frontIp)) throw CardError(1, "E_ARG", "<FRONT_IP> must be an IPv4 literal");
    if (c.tlsCa.empty() || c.tlsCa.size() > 260 || c.tlsCa.find("..") != std::string::npos)
        throw CardError(1, "E_ARG", "<TLS_CA> path invalid");
    if (levelOf(c.logLevel) < 0) throw CardError(1, "E_ARG", "<LOG_LEVEL> must be DEBUG/INFO/WARN/ERROR");
    c.frontHost = front; c.hostHeader = origin;  // 写回归一化值，避免后续字符串比较大小写歧义
}
```
条件：见卡头前提；`--selftest` 与 `--help` 同样走参数解析，命令行值覆盖环境变量与 JSON；端口、轮次、超时越界退出 1。
检测/噪声：无独立系统行为；参数错误只写 `fatal` 日志到 `stderr`，不发起任何网络连接。

### 3. UTF-8 检查与最小 JSON 对象解析

本段实现 UTF-8 合法性检查与最小 RFC 8259 JSON 对象解析：仅保存本卡 6 个顶层字符串字段，重复键与尾随内容判语法错，未知字段递归跳过并置 `unknown` 标记供上层记 `WARN`，已知字段非字符串置 `badType`。本段为纯内存解析，不读文件。

```cpp
// 域前置Host与SNI分离.cpp 第 3/11 段：UTF-8 检查与最小 JSON 对象解析
// validUtf8：检查字节序列是否为合法 UTF-8；拒绝截断、非法续字节与超限码点。
bool validUtf8(const std::string& s) {
    for (size_t i = 0; i < s.size();) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        size_t n = (c >= 0xC2 && c <= 0xDF) ? 2 : (c >= 0xE0 && c <= 0xEF) ? 3 : (c >= 0xF0 && c <= 0xF4) ? 4 : 0;
        if (!n || i + n > s.size()) return false;
        for (size_t k = 1; k < n; ++k)
            if ((static_cast<unsigned char>(s[i + k]) & 0xC0) != 0x80) return false;
        i += n;
    }
    return true;
}
// MiniJson：仅提取顶层字符串字段（本卡配置字段均为字符串），未知字段递归跳过。
struct MiniJson {
    const std::string& s;
    size_t p = 0;
    bool badType = false, dup = false, unknown = false;
    std::map<std::string, std::string> str;
    explicit MiniJson(const std::string& t) : s(t) {}
    void ws() { while (p < s.size() && (s[p] == ' ' || s[p] == '\t' || s[p] == '\r' || s[p] == '\n')) ++p; }
    bool lit(const char* w) {
        size_t n = std::strlen(w);
        if (s.compare(p, n, w) != 0) return false;
        p += n; return true;
    }
    // parseString：解析双引号字符串并处理 RFC 8259 转义；\u 非 ASCII 统一折算为 '?' 占位。
    bool parseString(std::string& out) {
        out.clear();
        if (p >= s.size() || s[p] != '"') return false;
        ++p;
        while (p < s.size() && s[p] != '"') {
            unsigned char c = static_cast<unsigned char>(s[p]);
            if (c < 0x20) return false;
            if (c != '\\') { out += static_cast<char>(c); ++p; continue; }
            ++p;
            if (p >= s.size()) return false;
            char e = s[p++];
            if (e == '"' || e == '\\' || e == '/') out += e;
            else if (e == 'b') out += '\b';
            else if (e == 'f') out += '\f';
            else if (e == 'n') out += '\n';
            else if (e == 'r') out += '\r';
            else if (e == 't') out += '\t';
            else if (e == 'u') {
                if (p + 4 > s.size()) return false;
                unsigned v = 0;
                for (int i = 0; i < 4; ++i) {
                    char h = s[p++]; v <<= 4;
                    if (h >= '0' && h <= '9') v += static_cast<unsigned>(h - '0');
                    else if (h >= 'a' && h <= 'f') v += static_cast<unsigned>(h - 'a' + 10);
                    else if (h >= 'A' && h <= 'F') v += static_cast<unsigned>(h - 'A' + 10);
                    else return false;
                }
                out += (v < 0x80) ? static_cast<char>(v) : '?';
            } else return false;
        }
        if (p >= s.size() || s[p] != '"') return false;
        ++p; return true;
    }
    // skipValue：递归跳过未知字段的值（对象/数组/字面量/数字）；深度上限 8 防止畸形输入耗尽栈。
    bool skipValue(int depth) {
        if (depth > 8 || p >= s.size()) return false;
        ws();
        if (p >= s.size()) return false;
        if (s[p] == '"') { std::string t; return parseString(t); }
        if (s[p] == '{' || s[p] == '[') {
            bool obj = (s[p++] == '{');
            char close = obj ? '}' : ']';
            ws();
            if (p < s.size() && s[p] == close) { ++p; return true; }
            while (true) {
                if (obj) {
                    ws(); std::string k;
                    if (!parseString(k)) return false;  // 对象键必须是字符串
                    ws();
                    if (p >= s.size() || s[p] != ':') return false;
                    ++p;
                }
                if (!skipValue(depth + 1)) return false;
                ws();
                if (p >= s.size()) return false;
                if (s[p] == ',') { ++p; continue; }
                if (s[p] == close) { ++p; return true; }
                return false;
            }
        }
        if (lit("true") || lit("false") || lit("null")) return true;
        if (s[p] == '-') ++p;
        if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) return false;
        while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
        if (p < s.size() && s[p] == '.') {
            ++p;
            if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) return false;
            while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
        }
        if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) {
            ++p;
            if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
            if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) return false;
            while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
        }
        return true;
    }
    // parse：顶层必须是 JSON 对象；已知字段按字符串保存并查重，未知字段忽略并置 unknown 标记。
    bool parse() {
        ws();
        if (p >= s.size() || s[p] != '{') return false;
        ++p; ws();
        if (p < s.size() && s[p] == '}') { ++p; ws(); return p == s.size(); }
        while (true) {
            ws(); std::string k;
            if (!parseString(k)) return false;
            ws();
            if (p >= s.size() || s[p] != ':') return false;
            ++p; ws();
            bool known = (k == "front_host" || k == "host_header" || k == "uri" || k == "front_ip" ||
                          k == "tls_ca" || k == "log_level");
            if (known && p < s.size() && s[p] == '"') {
                std::string v;
                if (!parseString(v)) return false;
                if (str.count(k)) dup = true;
                str[k] = v;
            } else {
                if (known) badType = true;
                else unknown = true;
                if (!skipValue(0)) return false;
            }
            ws();
            if (p >= s.size()) return false;
            if (s[p] == ',') { ++p; continue; }
            if (s[p] == '}') { ++p; break; }
            return false;
        }
        ws();
        return p == s.size();  // 拒绝尾随内容
    }
};
```
条件：见卡头前提；仅解析已在内存中的文本，UTF-8 与 JSON 语法问题由上层映射为 `E_JSON`(3)，已知字段类型不符映射为 `E_VERIFY`(3)。
检测/噪声：无独立行为，随主流程（`配置文件读取与四层合并`）触发；不写日志、不访问文件或网络。

### 4. 配置文件读取与四层配置合并

本段 `readSmallFile` 读取 ≤1 MiB 的配置或 `<TLS_CA>` PEM 文本，`loadConfig` 拒绝 BOM、空文件与非 UTF-8 后调用第 3 段解析器，再按「命令行 > `CSKF_*` > JSON > 编译宏」合并 6 个配置字段并调用 `validateConfig`。显式指定的 `--config` 缺失退出 1，默认路径缺失跳过文件层。

```cpp
// 域前置Host与SNI分离.cpp 第 4/11 段：配置文件读取与四层配置合并
// readSmallFile：读取 ≤limit 字节的 UTF-8 文本；不存在返回 false，权限不足抛 E_PERM(4)，超限按 sizeShortCode 归类。
bool readSmallFile(const std::string& path, size_t limit, std::string& out, bool explicitPath,
                   const char* sizeShortCode = "E_JSON") {
    HANDLE h = CreateFileW(toWide(path).c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING,
                           FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (explicitPath) throw CardError(1, "E_ARG", "explicit file not found: " + path);
            return false;
        }
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "file read denied: " + winErr(e));
        throw CardError(1, "E_ARG", "file read failed: " + winErr(e));
    }
    char buf[4096]; out.clear();
    while (true) {
        DWORD got = 0;
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
            DWORD e = GetLastError(); CloseHandle(h);
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 1, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_ARG",
                            "file read failed: " + winErr(e));
        }
        if (!got) break;
        if (out.size() + got > limit) { CloseHandle(h); throw CardError(3, sizeShortCode, "file exceeds size limit"); }
        out.append(buf, got);
    }
    CloseHandle(h);
    return true;
}
// loadConfig：按「命令行 > CSKF_* 环境变量 > JSON > 编译宏」合并六个配置字段，再调用 validateConfig。
// 输入 Cfg（含命令行开关与 cfgPath）与 cli（命令行显式配置字段）；失败按 E_ARG/E_PERM/E_JSON/E_VERIFY 抛出。
void loadConfig(Cfg& c, const std::map<std::string, std::string>& cli) {
    emitLog(1, "INFO", "config.load", 0, "config layer resolved");
    std::string text;
    std::map<std::string, std::string> jstr;
    if (readSmallFile(c.cfgPath, kMaxCfgBytes, text, c.cfgExplicit)) {
        // D02 第 3.2 节：BOM、空文件、非 UTF-8、语法错、重复键均归 E_JSON(3)
        if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
            static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF)
            throw CardError(3, "E_JSON", "UTF-8 BOM not allowed");
        if (text.empty() || !validUtf8(text)) throw CardError(3, "E_JSON", "empty or non-UTF-8 config");
        MiniJson j(text);
        if (!j.parse()) throw CardError(3, "E_JSON", "invalid JSON syntax or trailing content");
        if (j.dup) throw CardError(3, "E_JSON", "duplicate JSON key");
        if (j.badType) throw CardError(3, "E_VERIFY", "known config field must be a string");
        if (j.unknown) emitLog(2, "WARN", "config.unknown_field", 0, "unknown JSON key ignored");
        jstr = j.str;
    }
    // 四层优先级：cli > 环境变量 CSKF_<NAME> > JSON 字段 > Cfg 中的编译期宏默认值。
    auto pick = [&](std::string& dst, const char* key, const char* envName) {
        auto it = cli.find(key);
        if (it != cli.end()) { dst = it->second; return; }
        const char* env = std::getenv(envName);
        if (env && *env) { dst = env; return; }
        auto jt = jstr.find(key);
        if (jt != jstr.end()) dst = jt->second;
    };
    pick(c.frontHost, "front_host", "CSKF_FRONT_HOST");
    pick(c.hostHeader, "host_header", "CSKF_HOST_HEADER");
    pick(c.uri, "uri", "CSKF_URI");
    pick(c.frontIp, "front_ip", "CSKF_FRONT_IP");
    pick(c.tlsCa, "tls_ca", "CSKF_TLS_CA");
    pick(c.logLevel, "log_level", "CSKF_LOG_LEVEL");
    validateConfig(c);
    g_logRank = levelOf(c.logLevel);  // 校验通过后生效，后续事件按最终级别过滤
    emitLog(1, "INFO", "config.loaded", 0,
            "config loaded: log_level=" + c.logLevel + " header_flag=" + std::string(c.useReplace ? "REPLACE" : "ADD") +
            " pin_hosts=" + std::string(c.pinHosts ? "1" : "0"));
}
```
条件：见卡头前提；默认 `./cskf.json` 不存在时跳过文件层，显式 `--config` 不存在退出 1、拒绝访问退出 4；JSON 错误退出 3（`E_JSON`/`E_VERIFY`）。
检测/噪声：`CreateFileW`/`ReadFile` 只访问调用方受控目录；`config.unknown_field` 不含字段名或字段值，`config.loaded` 不打印配置原文。

### 5. `<FRONT_IP>` 可选 hosts 固定与 RAII 回滚

`HostsGuard` 仅在显式传入 `--pin-hosts` 时工作：定位系统 hosts 文件、保留原始字节、追加 `<FRONT_IP> <FRONT_HOST>` 临时映射，并在析构时按原始字节还原（含截断）。若已有同名不同 IP 的条目则拒绝覆盖；该操作需要管理员权限，不改 WinHTTP 传入的 `<FRONT_HOST>`，因此 SNI 与证书主体仍为前置域名。

```cpp
// 域前置Host与SNI分离.cpp 第 5/11 段：<FRONT_IP> 可选 hosts 固定与 RAII 回滚
// HostsGuard：仅在 --pin-hosts 时临时写 hosts；原始字节完整保留，析构自动恢复。
// enable 输入 Cfg，输出 hosts.pinned 日志；已有同名不同 IP 条目或无权限抛 E_PERM(4)。
// restore：无返回值；写回失败只记 WARN，不在析构中抛异常。
class HostsGuard {
public:
    ~HostsGuard() { restore(); }
    void enable(const Cfg& cfg) {
        // GetSystemDirectoryW 定位系统盘，避免硬编码 C:\Windows
        std::vector<wchar_t> dir(MAX_PATH + 64, L'\0');
        UINT n = GetSystemDirectoryW(dir.data(), static_cast<UINT>(dir.size()));
        if (!n || n >= dir.size()) throw CardError(2, "E_INTERNAL", "GetSystemDirectoryW failed");
        path_.assign(dir.data(), n);
        if (path_.back() != L'\\') path_ += L'\\';
        path_ += L"drivers\\etc\\hosts";
        HANDLE h = CreateFileW(path_.c_str(), GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ, nullptr,
                               OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (h == INVALID_HANDLE_VALUE) {
            DWORD e = GetLastError();
            throw CardError(4, "E_PERM", "hosts open denied (administrator required): " + winErr(e));
        }
        char buf[4096]; orig_.clear();
        while (true) {
            // 先完整保留原文件内容，失败时不修改系统状态
            DWORD got = 0;
            if (!ReadFile(h, buf, sizeof(buf), &got, nullptr) || orig_.size() + got > kMaxHostsBytes) {
                DWORD e = GetLastError(); CloseHandle(h);
                throw CardError(4, "E_PERM", "hosts read failed: " + winErr(e));
            }
            if (!got) break;
            orig_.insert(orig_.end(), buf, buf + got);
        }
        // 逐行查找 <FRONT_HOST>：同 IP 视为已固定，不同 IP 拒绝覆盖
        std::string text(orig_.begin(), orig_.end());
        size_t pos = 0;
        while (pos < text.size()) {
            size_t end = text.find('\n', pos);
            if (end == std::string::npos) end = text.size();
            std::string line = text.substr(pos, end - pos);
            pos = end + (end < text.size() ? 1 : 0);
            size_t hash = line.find('#');
            if (hash != std::string::npos) line.resize(hash);
            size_t i = 0;
            while (i < line.size() && std::isspace(static_cast<unsigned char>(line[i]))) ++i;
            size_t a = i;
            while (i < line.size() && !std::isspace(static_cast<unsigned char>(line[i]))) ++i;
            std::string first = lowerAscii(line.substr(a, i - a));
            while (i < line.size() && std::isspace(static_cast<unsigned char>(line[i]))) ++i;
            size_t b = i;
            while (i < line.size() && !std::isspace(static_cast<unsigned char>(line[i]))) ++i;
            std::string second = line.substr(b, i - b);
            if (first == cfg.frontHost) {
                CloseHandle(h);
                if (second != cfg.frontIp)
                    throw CardError(4, "E_PERM", "conflicting hosts entry for <FRONT_HOST>; not overwritten");
                active_ = true; changed_ = false;  // 已存在正确映射，不追加也不恢复
                emitLog(1, "INFO", "hosts.pinned", 0, "hosts entry already matches <FRONT_IP>; untouched");
                return;
            }
        }
        // 追加带标记的最小映射行，回滚时按 orig_ 原样覆盖并截断
        std::string add = "\r\n# CSKF-LAB-FRONT (temporary, auto-removed)\r\n" +
                          cfg.frontIp + " " + cfg.frontHost + "\r\n";
        if (!SetFilePointer(h, 0, nullptr, FILE_END) || !WriteFile(h, add.data(), static_cast<DWORD>(add.size()), nullptr, nullptr)) {
            DWORD e = GetLastError(); CloseHandle(h);
            throw CardError(4, "E_PERM", "hosts append failed: " + winErr(e));
        }
        CloseHandle(h);
        active_ = true; changed_ = true;
        emitLog(1, "INFO", "hosts.pinned", 0, "temporary hosts pin added: " + cfg.frontIp + " " + cfg.frontHost);
    }
    void restore() {
        // 未修改或已恢复时直接返回，避免重复写系统文件
        if (!active_) return;
        bool needRestore = changed_;
        active_ = false; changed_ = false;
        if (!needRestore) return;
        HANDLE h = CreateFileW(path_.c_str(), GENERIC_WRITE, FILE_SHARE_READ, nullptr,
                               OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (h == INVALID_HANDLE_VALUE || !SetFilePointer(h, 0, nullptr, FILE_BEGIN)) {
            if (h != INVALID_HANDLE_VALUE) CloseHandle(h);
            emitLog(2, "WARN", "hosts.restore_failed", 4, "cannot reopen hosts for rollback", "E_PERM: see cleanup steps");
            return;
        }
        DWORD written = 0;
        bool ok = (orig_.empty() || WriteFile(h, orig_.data(), static_cast<DWORD>(orig_.size()), &written, nullptr)) &&
                  SetEndOfFile(h);
        CloseHandle(h);
        if (!ok) emitLog(2, "WARN", "hosts.restore_failed", 4, "hosts rollback write failed", "E_PERM: see cleanup steps");
        else emitLog(1, "INFO", "hosts.restored", 0, "original hosts bytes restored");
    }
private:
    bool active_ = false, changed_ = false;
    std::wstring path_;
    std::vector<char> orig_;
};
```
条件：见卡头前提；仅 `--pin-hosts` 时启用且需管理员权限，管理员以外的写拒绝退出 4（`E_PERM`），同名不同 IP 条目不覆盖。
检测/噪声：Sysmon 11（FileCreate）/ 12（FileCreateStreamHash）可记录 hosts 写入，Windows 事件 4663（对象访问）在开启对象审计时可见；`hosts.pinned`/`hosts.restored` 只记靶场域名与 IP 占位符，不写真实主机信息。

### 6. 靶场 CA 的 PEM 解析与内存证书存储

本段 `openCaStore` 读取 `<TLS_CA>` 指向的 PEM 文件，用 `CryptStringToBinaryA` 把每个 `CERTIFICATE` 块解成 DER，再装入仅进程可见的内存证书存储 `HCERTSTORE`。链校验只信任该靶场 CA，不向系统根存储写入任何证书，也不需要修改机器信任列表。

```cpp
// 域前置Host与SNI分离.cpp 第 6/11 段：靶场 CA 的 PEM 解析与内存证书存储
// CertStoreGuard：持有内存 HCERTSTORE，析构关闭；不修改系统根存储。
struct CertStoreGuard {
    HCERTSTORE h = nullptr;
    ~CertStoreGuard() { if (h) CertCloseStore(h, 0); }
};
// openCaStore：输入 PEM 路径与 CertStoreGuard，输出含靶场 CA 的内存存储。
// 失败分支：文件缺失/不可读 E_ARG(1) 或 E_PERM(4)；PEM 解码或上下文加入失败 E_VERIFY(3)。
void openCaStore(const std::string& path, CertStoreGuard& store) {
    std::string pem;
    readSmallFile(path, kMaxCaBytes, pem, true, "E_VERIFY");  // 文件层按 D02 处理缺失与权限，超限归 E_VERIFY
    store.h = CertOpenStore(CERT_STORE_PROV_MEMORY, 0, 0, CERT_STORE_CREATE_NEW_FLAG, nullptr);
    if (!store.h) throw CardError(2, "E_INTERNAL", "CertOpenStore(CERT_STORE_PROV_MEMORY) failed");
    const std::string beginTag = "-----BEGIN CERTIFICATE-----";
    const std::string endTag = "-----END CERTIFICATE-----";
    size_t pos = 0, count = 0;
    while (true) {
        pos = pem.find(beginTag, pos);
        if (pos == std::string::npos) break;
        size_t start = pos + beginTag.size();
        size_t end = pem.find(endTag, start);
        if (end == std::string::npos) throw CardError(3, "E_VERIFY", "unterminated PEM CERTIFICATE block");
        std::string b64 = pem.substr(start, end - start);
        DWORD cb = 0;
        // 第一次调用取 DER 长度，CRYPT_STRING_BASE64 自动忽略换行与空白
        if (!CryptStringToBinaryA(b64.c_str(), static_cast<DWORD>(b64.size()), CRYPT_STRING_BASE64,
                                  nullptr, &cb, nullptr, nullptr) || cb == 0)
            throw CardError(3, "E_VERIFY", "invalid PEM base64 block");
        std::vector<BYTE> der(cb);
        if (!CryptStringToBinaryA(b64.c_str(), static_cast<DWORD>(b64.size()), CRYPT_STRING_BASE64,
                                  der.data(), &cb, nullptr, nullptr))
            throw CardError(3, "E_VERIFY", "PEM base64 decode failed");
        PCCERT_CONTEXT cc = CertCreateCertificateContext(X509_ASN_ENCODING, der.data(), cb);
        if (!cc) throw CardError(3, "E_VERIFY", "CertCreateCertificateContext failed: " + hex32(GetLastError()));
        // CertAddCertificateContextToStore 复制上下文，随后立即释放临时上下文
        BOOL added = CertAddCertificateContextToStore(store.h, cc, CERT_STORE_ADD_REPLACE_EXISTING, nullptr);
        CertFreeCertificateContext(cc);
        if (!added) throw CardError(3, "E_VERIFY", "CertAddCertificateContextToStore failed");
        ++count; pos = end + endTag.size();
    }
    if (count == 0) throw CardError(3, "E_VERIFY", "no PEM CERTIFICATE block in <TLS_CA>");
    emitLog(1, "INFO", "ca.loaded", 0, "lab CA memory store ready: certs=" + std::to_string(count));
}
```
条件：见卡头前提；`<TLS_CA>` 为靶场自备 PEM CA（≤64 KiB）；本段只读取文件与构建内存存储，不做网络操作。
检测/噪声：仅 `CreateFileW`/`ReadFile` 读取 CA 文件与 CryptoAPI 内存分配；`ca.loaded` 仅记证书数量，不输出证书内容或私钥路径以外的信息。

### 7. 叶证书 SAN 与证书链严格校验

`verifyFrontCert` 先用 `CertGetCertificateChain`（`CERT_CHAIN_CACHE_ONLY_URL_RETRIEVAL`，离线不查 AIA/CRL）把叶证书链到 `<TLS_CA>` 内存存储，再用 `CertVerifyCertificateChainPolicy(CERT_CHAIN_POLICY_SSL, ...)` 按 `AUTHTYPE_SERVER` 与 `<FRONT_HOST>` 校验用途、有效期和主机名；最后单独解码 SAN 扩展要求 DNS 项**精确包含** `<FRONT_HOST>`。任一失败按 `E_VERIFY`(3) 停止重试。

```cpp
// 域前置Host与SNI分离.cpp 第 7/11 段：叶证书 SAN 与证书链严格校验
// CertChainGuard：持有 CertGetCertificateChain 输出，析构释放，避免异常路径泄漏。
struct CertChainGuard {
    PCCERT_CHAIN_CONTEXT chain = nullptr;
    ~CertChainGuard() { if (chain) CertFreeCertificateChain(chain); }
};
// readSanDns：解码 2.5.29.17 SAN 扩展并收集 DNS 项；无扩展或解码失败返回 false。
// CryptDecodeObjectEx 带 CRYPT_DECODE_ALLOC_FLAG 时由 LocalFree 释放 alt。
bool readSanDns(PCCERT_CONTEXT cert, std::vector<std::string>& dns) {
    if (!cert || !cert->pCertInfo) return false;
    PCERT_EXTENSION ext = CertFindExtension(szOID_SUBJECT_ALT_NAME2, cert->pCertInfo->cExtension,
                                            cert->pCertInfo->rgExtension);
    if (!ext) return false;
    CERT_ALT_NAME_INFO* alt = nullptr;
    DWORD cb = 0;
    if (!CryptDecodeObjectEx(X509_ASN_ENCODING, X509_ALTERNATE_NAME, ext->Value.pbData, ext->Value.cbData,
                             CRYPT_DECODE_ALLOC_FLAG, nullptr, reinterpret_cast<void**>(&alt), &cb) || !alt)
        return false;
    for (DWORD i = 0; i < alt->cAltEntry; ++i) {
        const CERT_ALT_NAME_ENTRY& e = alt->rgAltEntry[i];
        if (e.dwAltNameChoice == CERT_ALT_NAME_DNS_NAME && e.pwszDNSName)
            dns.push_back(lowerAscii(wideToUtf8(e.pwszDNSName)));
    }
    LocalFree(alt);
    return true;
}
// verifyFrontCert：校验链信任、SSL 策略与 SAN 精确匹配 <FRONT_HOST>；失败抛 E_VERIFY(3)。
// 输入：WinHTTP 取出的叶证书、最终配置、靶场 CA 内存存储与 remote_addr；无返回值。
void verifyFrontCert(PCCERT_CONTEXT cert, const Cfg& cfg, HCERTSTORE hExtra, const std::string& remote) {
    if (!cert) throw CardError(3, "E_VERIFY", "server certificate context unavailable");
    CertChainGuard cg;
    CERT_CHAIN_PARA para{}; para.cbSize = sizeof(para);
    // CERT_CHAIN_CACHE_ONLY_URL_RETRIEVAL 禁止离线靶场访问 AIA/CRL 下载地址
    if (!CertGetCertificateChain(nullptr, cert, nullptr, hExtra, &para,
                                 CERT_CHAIN_CACHE_ONLY_URL_RETRIEVAL, nullptr, &cg.chain) || !cg.chain)
        throw CardError(3, "E_VERIFY", "CertGetCertificateChain failed: " + hex32(GetLastError()));
    DWORD chainErr = cg.chain->TrustStatus.dwErrorStatus;
    if (chainErr) {
        emitLog(3, "ERROR", "front.chain_untrusted", 3, "certificate chain not trusted by <TLS_CA>; stop",
                ("E_VERIFY: chain_err=" + hex32(chainErr)).c_str(), remote.c_str());
        throw CardError(3, "E_VERIFY", "certificate chain untrusted: " + hex32(chainErr));
    }
    // SSL 策略同时核对服务端用途、有效期与主机名（主机名取 WinHttpConnect 的 <FRONT_HOST>）
    CERT_CHAIN_POLICY_PARA pol{}; pol.cbSize = sizeof(pol);
    SSL_EXTRA_CERT_CHAIN_POLICY_PARA ssl{}; ssl.cbSize = sizeof(ssl);
    ssl.dwAuthType = AUTHTYPE_SERVER;
    std::wstring want = toWide(cfg.frontHost);
    ssl.pwszServerName = const_cast<wchar_t*>(want.c_str());
    pol.pvExtraPolicyPara = &ssl;
    CERT_CHAIN_POLICY_STATUS st{}; st.cbSize = sizeof(st);
    if (!CertVerifyCertificateChainPolicy(CERT_CHAIN_POLICY_SSL, cg.chain, &pol, &st) || st.dwError) {
        emitLog(3, "ERROR", "front.policy_failed", 3, "SSL certificate policy failed; stop",
                ("E_VERIFY: policy_err=" + hex32(st.dwError)).c_str(), remote.c_str());
        throw CardError(3, "E_VERIFY", "SSL policy failed: " + hex32(st.dwError));
    }
    std::vector<std::string> dns;
    if (!readSanDns(cert, dns)) {
        emitLog(3, "ERROR", "front.san_mismatch", 3, "certificate SAN missing or undecodable; stop",
                "E_VERIFY: SAN excludes <FRONT_HOST>", remote.c_str());
        throw CardError(3, "E_VERIFY", "SAN extension missing or undecodable");
    }
    bool match = false;
    for (const auto& d : dns) if (d == cfg.frontHost) { match = true; break; }  // 精确匹配，不接受通配符
    if (!match) {
        emitLog(3, "ERROR", "front.san_mismatch", 3, "certificate SAN does not contain <FRONT_HOST>; stop",
                "E_VERIFY: SAN excludes <FRONT_HOST>", remote.c_str());
        throw CardError(3, "E_VERIFY", "SAN does not contain <FRONT_HOST>");
    }
    emitLog(1, "INFO", "tls.verified", 0,
            "cert chain trusted; SAN contains SNI " + cfg.frontHost + " san_dns=" + std::to_string(dns.size()),
            nullptr, remote.c_str());
}
```
条件：见卡头前提；`WinHttpQueryOption(WINHTTP_OPTION_SERVER_CERT_CONTEXT)` 须已取到有效叶证书；证书链仅信任 `<TLS_CA>` 内存存储，离线构建。
检测/噪声：纯内存 CryptoAPI 校验，无独立网络包；失败时记 `front.chain_untrusted`、`front.policy_failed` 或 `front.san_mismatch` 并立即停止重试，日志不输出证书 DER 或私钥。

### 8. WinHTTP 会话/连接与 Host 头替换

本段按清单行顺序建立 `WinHttpOpen → WinHttpConnect(<FRONT_HOST>, 443) → WinHttpOpenRequest(GET, <URI>, ..., WINHTTP_FLAG_SECURE)`，设置四超时与仅忽略未知 CA/吊销的安全标志，再以 `WinHttpAddRequestHeaders(hRequest, L"Host: <HOST_HEADER>", -1, WINHTTP_ADDREQ_FLAG_REPLACE 或 WINHTTP_ADDREQ_FLAG_ADD)` 完成 Host 替换。三个句柄由 `WinHttpGuard` 按逆序释放。

```cpp
// 域前置Host与SNI分离.cpp 第 8/11 段：WinHTTP 会话/连接与 Host 头替换
// WinHttpGuard：RAII 关闭 HINTERNET；release 用于把所有权转交调用方（本卡不转交）。
struct WinHttpGuard {
    HINTERNET h = nullptr;
    explicit WinHttpGuard(HINTERNET x = nullptr) : h(x) {}
    ~WinHttpGuard() { if (h) WinHttpCloseHandle(h); }
    WinHttpGuard(const WinHttpGuard&) = delete;
    WinHttpGuard& operator=(const WinHttpGuard&) = delete;
};
// openFrontRequest：<FRONT_HOST> 决定 DNS/TCP/SNI 与证书主机名；WINHTTP_FLAG_SECURE 开启 TLS。
// 输入 Cfg 与三个输出句柄引用；会话、连接或请求创建失败抛 E_NET(2)，安全标志设置失败抛 E_VERIFY(3)。
void openFrontRequest(const Cfg& cfg, const std::string& remote,
                      WinHttpGuard& session, WinHttpGuard& conn, WinHttpGuard& req) {
    session.h = WinHttpOpen(L"CSKF-Lab-DomainFront/1.0", WINHTTP_ACCESS_TYPE_NO_PROXY,
                            WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0);
    if (!session.h) throw CardError(2, "E_NET", "WinHttpOpen failed: " + winErr(GetLastError()));
    // 关键：此处的 <FRONT_HOST> 同时作为 SNI 和默认证书主机名校验目标
    conn.h = WinHttpConnect(session.h, toWide(cfg.frontHost).c_str(), cfg.frontPort, 0);
    if (!conn.h) throw CardError(2, "E_NET", "WinHttpConnect failed: " + winErr(GetLastError()));
    req.h = WinHttpOpenRequest(conn.h, L"GET", toWide(cfg.uri).c_str(), nullptr,
                               WINHTTP_NO_REFERER, WINHTTP_DEFAULT_ACCEPT_TYPES, WINHTTP_FLAG_SECURE);
    if (!req.h) throw CardError(2, "E_NET", "WinHttpOpenRequest failed: " + winErr(GetLastError()));
    // 四参数依次为 DNS、TCP 连接、请求发送、响应接收超时（毫秒）
    if (!WinHttpSetTimeouts(req.h, static_cast<int>(cfg.timeoutMs), static_cast<int>(cfg.timeoutMs),
                            static_cast<int>(cfg.timeoutMs), static_cast<int>(cfg.timeoutMs)))
        throw CardError(2, "E_NET", "WinHttpSetTimeouts failed: " + winErr(GetLastError()));
    // 只放行未知根与吊销检查：主机名、有效期、用途仍由 WinHTTP 校验，链信任由 <TLS_CA> 显式验证
    DWORD flags = SECURITY_FLAG_IGNORE_UNKNOWN_CA | SECURITY_FLAG_IGNORE_REVOCATION;
    DWORD current = 0, curLen = sizeof(current);
    if (WinHttpQueryOption(req.h, WINHTTP_OPTION_SECURITY_FLAGS, &current, &curLen)) flags |= current;
    if (!WinHttpSetOption(req.h, WINHTTP_OPTION_SECURITY_FLAGS, &flags, sizeof(flags)))
        throw CardError(3, "E_VERIFY", "WINHTTP_OPTION_SECURITY_FLAGS failed: " + winErr(GetLastError()));
    emitLog(1, "INFO", "winhttp.request_opened", 0,
            "GET " + cfg.uri + " TLS SNI=" + cfg.frontHost + " Host=" + cfg.hostHeader,
            nullptr, remote.c_str());
}
// applyHostHeader：用 REPLACE（默认）或 ADD 将 Host 头指向 <HOST_HEADER>，并加固定 UA 与关闭连接。
// 失败抛 E_NET(2)，不继续发送默认 Host；输入 Cfg 与 HINTERNET，无返回值。
void applyHostHeader(const Cfg& cfg, const std::string& remote, HINTERNET hReq) {
    std::wstring hostLine = L"Host: " + toWide(cfg.hostHeader);
    DWORD flags = cfg.useReplace ? WINHTTP_ADDREQ_FLAG_REPLACE : WINHTTP_ADDREQ_FLAG_ADD;
    // 长度 -1 表示宽字符串以 NUL 结尾；REPLACE 删除 WinHTTP 自动生成的 Host
    if (!WinHttpAddRequestHeaders(hReq, hostLine.c_str(), -1, flags)) {
        emitLog(3, "ERROR", "http.host_swap_failed", 2, "WinHttpAddRequestHeaders(Host) failed",
                ("E_NET: " + winErr(GetLastError())).c_str(), remote.c_str());
        throw CardError(2, "E_NET", "WinHttpAddRequestHeaders(Host) failed: " + winErr(GetLastError()));
    }
    const wchar_t* other = L"User-Agent: CSKF-Lab-DomainFront/1.0\r\nAccept: */*\r\nConnection: close\r\n";
    if (!WinHttpAddRequestHeaders(hReq, other, -1, WINHTTP_ADDREQ_FLAG_ADD))
        throw CardError(2, "E_NET", "WinHttpAddRequestHeaders(extra) failed: " + winErr(GetLastError()));
    emitLog(1, "INFO", "http.host_swap", 0,
            "Host header set to " + cfg.hostHeader + " flag=" + std::string(cfg.useReplace ? "REPLACE" : "ADD"),
            nullptr, remote.c_str());
}
```
条件：见卡头前提；`WINHTTP_ACCESS_TYPE_NO_PROXY` 直连 `<FRONT_HOST>:<front_port>`；`--header-flag add` 仅用于靶场对照，可能与 WinHTTP 自动 Host 冲突。
检测/噪声：Sysmon 3（NetworkConnect，默认禁用需按需开启）、22（DnsQuery，解析 `<FRONT_HOST>` 时）、WinHTTP ETW 与代理日志可见到前置域名的连接；`winhttp.request_opened`/`http.host_swap` 只记靶场占位域名与标志。

### 9. 发送、状态码判定与实际 Host 回显核对

本段触发 TCP/TLS 握手并发出改写后的 `Host`：`ERROR_WINHTTP_SECURE_FAILURE`(12175) 立即按 `E_VERIFY`(3) 停止；随后用 `WinHttpQueryHeaders(..., WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER, ...)` 读状态码，按 D02 第 5.2 节分类；再用 `WINHTTP_QUERY_RAW_HEADERS_CRLF` 取响应头核对前置层回显的 `X-Lab-Observed-Host`，并排空最多 4 KiB 响应体。

```cpp
// 域前置Host与SNI分离.cpp 第 9/11 段：发送、状态码判定与实际 Host 回显核对
// failWinHttp：12175 归 E_VERIFY(3) 且立即停止重试；超时归 E_TIMEOUT(2)，其余归 E_NET(2)。
[[noreturn]] void failWinHttp(DWORD e, const char* stage, const std::string& remote) {
    if (e == ERROR_WINHTTP_SECURE_FAILURE) {
        emitLog(3, "ERROR", "front.secure_failure", 3, "TLS certificate validation failed; stop",
                ("E_VERIFY: " + winErr(e)).c_str(), remote.c_str());
        throw CardError(3, "E_VERIFY", std::string("ERROR_WINHTTP_SECURE_FAILURE at ") + stage);
    }
    const char* sc = (e == ERROR_WINHTTP_TIMEOUT) ? "E_TIMEOUT" : "E_NET";
    emitLog(3, "ERROR", "winhttp.network_failure", 2, std::string("WinHTTP failure at ") + stage,
            (std::string(sc) + ": " + winErr(e)).c_str(), remote.c_str());
    throw CardError(2, sc, std::string("WinHTTP failure at ") + stage + ": " + winErr(e));
}
// sendAndReceive：WinHttpSendRequest 触发 TCP/TLS 握手并发送 GET <URI>；ReceiveResponse 收响应头。
void sendAndReceive(HINTERNET hReq, const std::string& remote) {
    if (!WinHttpSendRequest(hReq, WINHTTP_NO_ADDITIONAL_HEADERS, 0, WINHTTP_NO_REQUEST_DATA, 0, 0, 0))
        failWinHttp(GetLastError(), "WinHttpSendRequest", remote);
    if (!WinHttpReceiveResponse(hReq, nullptr))
        failWinHttp(GetLastError(), "WinHttpReceiveResponse", remote);
}
// queryServerCert：取 WINHTTP_OPTION_SERVER_CERT_CONTEXT；调用方用 CertFreeCertificateContext 释放。
PCCERT_CONTEXT queryServerCert(HINTERNET hReq, const std::string& remote) {
    PCCERT_CONTEXT cert = nullptr;
    DWORD size = sizeof(cert);
    if (!WinHttpQueryOption(hReq, WINHTTP_OPTION_SERVER_CERT_CONTEXT, &cert, &size) || !cert)
        throw CardError(3, "E_VERIFY", "server certificate context unavailable: " + winErr(GetLastError()));
    (void)remote;
    return cert;
}
// StatusInfo：HTTP 状态码对应的退出码、短码与「前置不可用即停」标记。
struct StatusInfo { int rc; const char* shortCode; bool frontUnavailable; };
// classifyStatus：按 D02 第 5.2 节归类；400/403/421 表示前置拒绝 SNI/Host 分离，不重试。
StatusInfo classifyStatus(DWORD status) {
    if (status == 400) return {1, "E_ARG", true};
    if (status == 403) return {4, "E_AUTH", true};
    if (status == 421) return {3, "E_VERIFY", true};  // RFC 7540 Misdirected Request
    if (status == 401) return {4, "E_AUTH", false};
    if (status == 404) return {1, "E_NOT_FOUND", false};
    if (status == 409) return {3, "E_FRAG", false};
    if (status == 413) return {3, "E_FRAME", false};
    if (status == 429) return {2, "E_RATE_LIMIT", false};
    if (status >= 500) return {2, "E_INTERNAL", false};
    return {2, "E_NET", false};
}
// queryStatus：按清单行用 WINHTTP_QUERY_FLAG_NUMBER 读取数字状态码，失败归 E_NET(2)。
DWORD queryStatus(HINTERNET hReq, const std::string& remote) {
    DWORD status = 0, size = sizeof(status);
    if (!WinHttpQueryHeaders(hReq, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                             WINHTTP_NO_HEADER_NAME, &status, &size, WINHTTP_NO_HEADER_INDEX)) {
        emitLog(3, "ERROR", "http.status_failed", 2, "WinHttpQueryHeaders(status) failed",
                ("E_NET: " + winErr(GetLastError())).c_str(), remote.c_str());
        throw CardError(2, "E_NET", "HTTP status query failed: " + winErr(GetLastError()));
    }
    return status;
}
// queryRawHeaders：读取全部响应头（UTF-16LE，CRLF 分隔）并截取低 7 位 ASCII。
bool queryRawHeaders(HINTERNET hReq, std::string& raw) {
    DWORD len = 0;
    if (!WinHttpQueryHeaders(hReq, WINHTTP_QUERY_RAW_HEADERS_CRLF, WINHTTP_HEADER_NAME_BY_INDEX,
                             nullptr, &len, WINHTTP_NO_HEADER_INDEX) && GetLastError() != ERROR_INSUFFICIENT_BUFFER)
        return false;
    std::vector<char> buf(len / sizeof(wchar_t) + 4, 0);
    if (!WinHttpQueryHeaders(hReq, WINHTTP_QUERY_RAW_HEADERS_CRLF, WINHTTP_HEADER_NAME_BY_INDEX,
                             buf.data(), &len, WINHTTP_NO_HEADER_INDEX)) return false;
    raw.clear();
    const wchar_t* w = reinterpret_cast<const wchar_t*>(buf.data());
    for (size_t i = 0; i < len / sizeof(wchar_t) && w[i]; ++i) raw += static_cast<char>(w[i] & 0x7F);
    return true;
}
// findHeaderValue：逐行查找大小写无关头名，返回去空白的值；仅用于 ASCII 靶场响应头。
bool findHeaderValue(const std::string& raw, const std::string& want, std::string& value) {
    size_t pos = 0;
    while (pos < raw.size()) {
        size_t end = raw.find("\r\n", pos);
        if (end == std::string::npos) end = raw.size();
        std::string line = raw.substr(pos, end - pos);
        pos = end + 2;
        size_t colon = line.find(':');
        if (colon == std::string::npos) continue;
        std::string key = lowerAscii(line.substr(0, colon));
        std::string val = line.substr(colon + 1);
        while (!val.empty() && std::isspace(static_cast<unsigned char>(val.front()))) val.erase(val.begin());
        while (!val.empty() && std::isspace(static_cast<unsigned char>(val.back()))) val.pop_back();
        if (key == want) { value = val; return true; }
    }
    return false;
}
// checkObservedHost：核对自建前置层回显的 X-Lab-Observed-Host 与 <HOST_HEADER>；返回是否见到回显。
// 回显不符或默认要求下缺失均抛 E_VERIFY(3) 并停止；--allow-missing-echo 时降级 WARN。
bool checkObservedHost(const std::string& raw, const Cfg& cfg, const std::string& remote) {
    std::string observed;
    if (!findHeaderValue(raw, "x-lab-observed-host", observed)) {
        if (!cfg.allowMissingEcho) {
            emitLog(3, "ERROR", "front.echo_missing", 3, "no observed-Host echo; check server log or capture",
                    "E_VERIFY: X-Lab-Observed-Host absent", remote.c_str());
            throw CardError(3, "E_VERIFY", "X-Lab-Observed-Host missing");
        }
        emitLog(2, "WARN", "front.echo_absent", 0, "observed-Host echo disabled; manual Host check required",
                nullptr, remote.c_str());
        return false;
    }
    if (lowerAscii(observed) != cfg.hostHeader) {
        emitLog(3, "ERROR", "front.echo_mismatch", 3, "received Host differs from <HOST_HEADER>; stop",
                "E_VERIFY: observed_host != <HOST_HEADER>", remote.c_str());
        throw CardError(3, "E_VERIFY", "observed Host mismatch");
    }
    emitLog(1, "INFO", "front.echo_ok", 0, "server observed_host=" + observed, nullptr, remote.c_str());
    return true;
}
// drainBody：最多读取 4 KiB 响应体确认通道可读；不解析或执行任何响应内容。
long long drainBody(HINTERNET hReq, const std::string& remote) {
    char buf[4096]; long long total = 0;
    while (total < kMaxDrainBodyBytes) {
        DWORD got = 0;
        if (!WinHttpReadData(hReq, buf, sizeof(buf), &got)) {
            emitLog(2, "WARN", "http.read_failed", 2, "WinHttpReadData failed while draining body",
                    ("E_NET: " + winErr(GetLastError())).c_str(), remote.c_str());
            break;
        }
        if (!got) break;  // 同步 WinHTTP 以 0 字节表示响应体结束
        total += static_cast<long long>(got);
    }
    return total;
}
```
条件：见卡头前提；`X-Lab-Observed-Host` 由自建前置层按 `$host` 回显；`--allow-missing-echo` 仅放宽此核对，不跳过证书与状态码校验。
检测/噪声：网络侧可见 TLS ClientHello（SNI=`<FRONT_HOST>`）与加密 HTTP 请求（`Host: <HOST_HEADER>`）；代理/Zeek 解密或终结 TLS 后可见两字段不一致；`http.status_rejected`、`front.echo_mismatch` 记录失败短码但不写响应体原文。

### 10. 单轮执行编排、前置不可用即停与网络重试边界

`runRound` 按「建连 → Host 替换 → 发送 → 叶证书 SAN/链校验 → 200 判定 → 回显 Host 核对 → 排空响应体」组织单轮行为，先校验证书再判状态码以保证 SAN 不含 `<FRONT_HOST>` 时优先按前置不可用停止。`execute` 只对本地网络/超时错误（`E_NET`/`E_TIMEOUT`）允许每轮 1 次重试，前置 400/403/421、SAN/链失败与回显不符立即终止。

```cpp
// 域前置Host与SNI分离.cpp 第 10/11 段：单轮执行编排、前置不可用即停与网络重试边界
// CertGuard：释放 WinHttpQueryOption 返回的叶证书上下文，避免异常路径泄漏。
struct CertGuard {
    PCCERT_CONTEXT c = nullptr;
    ~CertGuard() { if (c) CertFreeCertificateContext(c); }
};
// runRound：执行一轮完整请求与核对；输入 Cfg、靶场 CA 内存存储与 remote_addr，无返回值。
// 失败分支：证书/前置拒绝/回显不符按 E_VERIFY/E_ARG/E_AUTH/E_NOT_FOUND 等停止；网络错误抛 2 供 execute 判断。
void runRound(const Cfg& cfg, HCERTSTORE hExtra, const std::string& remote) {
    WinHttpGuard session, conn, req;
    openFrontRequest(cfg, remote, session, conn, req);
    applyHostHeader(cfg, remote, req.h);
    DWORD start = GetTickCount();
    sendAndReceive(req.h, remote);
    long long dur = static_cast<long long>(GetTickCount() - start);
    // 先验证叶证书链与 SAN，确保 SAN 不含 <FRONT_HOST> 时优先停止重试
    CertGuard cert;
    cert.c = queryServerCert(req.h, remote);
    verifyFrontCert(cert.c, cfg, hExtra, remote);
    DWORD status = queryStatus(req.h, remote);
    if (status != 200) {
        StatusInfo si = classifyStatus(status);
        const char* ev = si.frontUnavailable ? "front.unavailable" : "http.status_rejected";
        std::string detail = std::string(si.shortCode) + ": HTTP " + std::to_string(status);
        emitLog(3, "ERROR", ev, si.rc, si.frontUnavailable ?
                "front rejected SNI/Host separation; stop" : "HTTP status not 200; stop",
                detail.c_str(), remote.c_str());
        throw CardError(si.rc, si.shortCode, "HTTP " + std::to_string(status));
    }
    std::string raw;
    if (!queryRawHeaders(req.h, raw))
        throw CardError(2, "E_NET", "queryRawHeaders failed: " + winErr(GetLastError()));
    bool echoed = checkObservedHost(raw, cfg, remote);
    long long bytes = drainBody(req.h, remote);
    emitLog(1, "INFO", "beacon.ok", 0,
            "status=200 observed_host=" + (echoed ? cfg.hostHeader : std::string("absent")) +
            " body_read=" + std::to_string(bytes) + (echoed ? "" : " (echo not verified)"),
            nullptr, remote.c_str(), bytes, dur);
}
// execute：加载靶场 CA、按需固定 hosts，并逐轮调用 runRound；仅 e.code==2 允许 1 次重试。
void execute(const Cfg& cfg) {
    CertStoreGuard ca;
    openCaStore(cfg.tlsCa, ca);  // 链信任仅来自 <TLS_CA> 内存存储
    HostsGuard hosts;
    if (cfg.pinHosts) hosts.enable(cfg);  // 析构在任何异常路径恢复 hosts 原字节
    std::string remote = cfg.frontIp + ":" + std::to_string(cfg.frontPort);
    for (uint32_t r = 1; r <= cfg.rounds; ++r) {
        for (int attempt = 1; attempt <= 2; ++attempt) {
            try {
                runRound(cfg, ca.h, remote);
                break;
            } catch (const CardError& e) {
                if (!(e.code == 2 && attempt < 2)) throw;  // 前置不可用与校验失败不重试
                emitLog(2, "WARN", "round.retry", e.code, "network error; one retry allowed",
                        (std::string(e.shortCode) + ": " + e.detail).c_str(), remote.c_str());
            }
        }
        emitLog(1, "INFO", "round.ok", 0,
                "round finished: " + std::to_string(r) + "/" + std::to_string(cfg.rounds), nullptr, remote.c_str());
    }
    emitLog(1, "INFO", "run.ok", 0, "domain-front separation checked in lab", nullptr, remote.c_str());
}
```
条件：见卡头前提；每轮最多 2 次尝试，且仅本地网络/超时类可重试一次；400/403/421、12175、SAN 不含 `<FRONT_HOST>` 与回显不符均立即退出。
检测/噪声：`--rounds > 1` 时同一 `<FRONT_HOST>` 连接上出现多个 `Host: <HOST_HEADER>` 请求，便于在 Zeek `ssl.log`/`http.log` 按 `uid` 核对不一致；`run.ok` 仅表示靶场核对完成，不写真实会话或载荷。

### 11. 只读自检、run 编排与 main 异常兜底

`runSelftest` 只检查四层配置合并后的域名分离与格式，向 `stdout` 输出摘要，不建连、不改 hosts、不打开 CA 文件；`run` 按 `--help` → 配置合并 → `--selftest` → `execute` 编排；`main` 把 `CardError`、标准异常与未知异常统一映射为 D02 退出码 0–4 并写 `fatal` 日志。

```cpp
// 域前置Host与SNI分离.cpp 第 11/11 段：只读自检、run 编排与 main 异常兜底
// printHelp：输出用法到 stdout，不写日志、不读配置；无返回值。
void printHelp() {
    std::printf("Usage: 域前置Host与SNI分离.exe [--config <path>] [--front-host <host>] "
                "[--host-header <host>] [--uri <path>] [--front-ip <ip>] [--tls-ca <path>] "
                "[--front-port <1-65535>] [--header-flag replace|add] [--rounds <1-10>] "
                "[--timeout-ms <1000-60000>] [--pin-hosts] [--allow-missing-echo] "
                "[--selftest] [--help]\n");
}
// runSelftest：只读汇总四层合并结果，不发网络请求、不写 hosts、不打开 CA 文件。
// 输入 Cfg 与 remote_addr；输出 stdout 摘要与 selftest.ok 日志，无返回值。
void runSelftest(const Cfg& cfg, const std::string& remote) {
    emitLog(1, "INFO", "selftest.begin", 0, "read-only config and separation check");
    std::printf("selftest ok: sni=%s host=%s uri=%s front_ip=%s port=%u tls_ca=%s "
                "header_flag=%s pin_hosts=%d rounds=%u no_network_write=1\n",
                cfg.frontHost.c_str(), cfg.hostHeader.c_str(), cfg.uri.c_str(), cfg.frontIp.c_str(),
                static_cast<unsigned>(cfg.frontPort), cfg.tlsCa.c_str(),
                cfg.useReplace ? "REPLACE" : "ADD", cfg.pinHosts ? 1 : 0, cfg.rounds);
    emitLog(1, "INFO", "selftest.ok", 0, "SNI and Host separation format valid; no network write",
            nullptr, remote.c_str());
}
// run：主流程编排；先解析命令行并合并配置，再分别进入帮助、只读自检或正式执行路径。
// 返回值：成功为 0；任何阶段失败以 CardError 抛出，由 main 输出 fatal 并返回 1–4。
int run(int argc, char** argv) {
    Cfg cfg;
    std::map<std::string, std::string> cli;
    parseArgs(argc, argv, cfg, cli);
    if (cfg.help) { printHelp(); return 0; }
    loadConfig(cfg, cli);
    std::string remote = cfg.frontIp + ":" + std::to_string(cfg.frontPort);
    if (cfg.selftest) { runSelftest(cfg, remote); return 0; }
    execute(cfg);
    return 0;
}
}  // namespace
// main：程序入口；分层捕获 CardError、std::exception 与未知异常，统一写 fatal 并返回 D02 退出码 0–4。
// CardError 原样透传 code 与「shortCode: detail」；标准异常与未知异常归 E_INTERNAL(2)。
int main(int argc, char** argv) {
    try { return run(argc, argv); }
    catch (const CardError& e) {
        emitLog(3, "ERROR", "fatal", e.code, "aborted",
                (std::string(e.shortCode) + ": " + e.detail).c_str());
        return e.code;
    } catch (const std::exception& e) {
        emitLog(3, "ERROR", "fatal", 2, "aborted: unexpected exception", e.what());
        return 2;
    } catch (...) {
        emitLog(3, "ERROR", "fatal", 2, "aborted: unknown exception");
        return 2;
    }
}
```
条件：见卡头前提；`--selftest` 不创建 WinHTTP 会话、不修改 hosts、不读取 `<TLS_CA>`；`--help` 不解析配置。
检测/噪声：`fatal` 按 `CardError` 的退出码与短码输出，不含真实凭据、`Host` 原文以外的响应体或证书 DER；`main` 返回后由 `HostsGuard` 与 `WinHttpGuard` 完成释放。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不解析配置、不联网 | 0 | `E_OK` |
| `--selftest` | 四层配置合并与域名分离/URI/IP/日志级别格式核对，`stdout` 输出 `selftest ok: sni=... host=... no_network_write=1` | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| 靶场前置按 `Host` 回源且证书 SAN 含 `<FRONT_HOST>` | TLS SNI=`<FRONT_HOST>`、HTTP `Host`=`<HOST_HEADER>`；叶证书链与 SSL 策略通过、SAN 精确匹配；`status=200` 且 `X-Lab-Observed-Host` 等于 `<HOST_HEADER>`；排空响应体并清理句柄 | 0 | `E_OK`（`tls.verified`/`front.echo_ok`/`beacon.ok`/`run.ok`） |
| TLS 握手或证书 SAN 不含 `<FRONT_HOST>`、`ERROR_WINHTTP_SECURE_FAILURE`(12175) | 视为前置不可用，**立即停止不重试**；不忽略证书主机名或有效期错误 | 3 | `E_VERIFY`（`front.san_mismatch`/`front.chain_untrusted`/`front.secure_failure`） |
| 前置返回 `400` / `403` / `421` | 视为前置拒绝 SNI/Host 分离，**立即停止不重试** | 1 / 4 / 3 | `E_ARG` / `E_AUTH` / `E_VERIFY`（`front.unavailable`） |
| 响应头无 `X-Lab-Observed-Host` 或回显不等于 `<HOST_HEADER>` | 默认按 `E_VERIFY` 停止；须在服务端日志或抓包核对实际 `Host`；`--allow-missing-echo` 时降级 WARN 并标注未核对 | 3 或 0 | `E_VERIFY`（`front.echo_missing`/`front.echo_mismatch`）或 WARN（`front.echo_absent`） |
| `401` / `404` / `409` / `413` / `429` / `5xx` | 按 D02 第 5.2 节分类；不执行重试（仅本地网络/超时可重试 1 次） | 4 / 1 / 3 / 3 / 2 / 2 | `E_AUTH` / `E_NOT_FOUND` / `E_FRAG` / `E_FRAME` / `E_RATE_LIMIT` / `E_INTERNAL`（`http.status_rejected`） |
| DNS 失败、连接被拒/重置、`ERROR_WINHTTP_TIMEOUT`(12002) | 每轮允许 1 次重试；仍失败则退出 2 | 2 | `E_NET` / `E_TIMEOUT`（`round.retry`/`winhttp.network_failure`） |
| `--pin-hosts` 无管理员权限或 hosts 已有同名不同 IP 条目 | 拒绝写入或拒绝覆盖，不继续连接；已追加的临时行由 `HostsGuard` 析构恢复 | 4 | `E_PERM`（`fatal`/`hosts.restored`） |
| 显式 `--config` 缺失或不可读；JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB | 文件/解析层拒绝，不建连 | 1、4 或 3 | `E_ARG` / `E_PERM` / `E_JSON` |
| 已知 JSON 字段非字符串、`<TLS_CA>` 无 PEM 块或链构建失败 | 配置类型或 CA 校验失败 | 3 | `E_VERIFY` |
| 参数越界、`<FRONT_HOST>` 等于 `<HOST_HEADER>`、未知参数 | 参数校验失败 | 1 | `E_ARG` |

## 对应检测观测

以下观测点按库内 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 第 2.4 节「Host 与 SNI 不一致」、第 2.5 节「域前置与重定向」、第 3.4 节 Zeek 字段落地与第 6 节误报条件整理，字段口径衔接 [Zeek HTTP 请求响应字段](../../../网络流量/Zeek日志/ZeekHTTP请求响应字段/说明.md)、[用 Zeek uid 回查同一连接的 DNS 事务](../../../网络流量/DNS解析/用 Zeek uid 回查同一连接的 DNS 事务.md) 与 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。本卡仅做文档核对，未在实机采集事件或抓包，成品规则名与阈值**写卡时回填**。

- **同一 `uid` 上 SNI 与 Host 不一致**：Zeek `ssl.log` 记录 `server_name=<FRONT_HOST>`，`http.log` 记录 `host=<HOST_HEADER>`，两者通过 `conn.log`/`uid` 关联；`ssl.log` 的 `cert_chain_fuids`/证书主体与 `x509.log` 的 `server=` 指向 `<FRONT_HOST>` 前置测试证书，而 `http.log` 的 `host` 指向另一域名。库内检测映射 §2.4、§2.5 与 §3.4 的 `uid` 跨日志关联判据可直接迁移；精确正则与告警阈值**写卡时回填**。误报条件见映射 §6：部分合法 CDN 与共享虚拟主机也会出现 SNI/Host 不一致，须结合资产白名单与「同一主机长期不一致」降噪，不能仅凭单次不一致判定恶意。
- **证书主体与 Host 分离**：前置层终结 TLS 时，客户端收到的叶证书 SAN 含 `<FRONT_HOST>` 而不含 `<HOST_HEADER>`；代理日志或解密后的 HTTP 日志可见证书为前置域测试证书、请求 `Host` 为其他域。检测映射 §2.5 的「高信誉前置域名 + TLS 证书与 SNI 不符」条目对应此形态；靶场中两域名与 CA 均为自建，生产环境对应特征为公共前置证书与非前置 Host 的长期组合。规则名与阈值**写卡时回填**。
- **前置层拒绝信号**：按 Host 回源未配置或被公共 CDN 拒绝时，服务端/代理可见 `400`、`403`、`421`（Misdirected Request）或 TLS 握手失败，且 `http.log` 的 `status_code` 与 `ssl.log` 的 `server_name` 同连接出现；客户端记 `front.unavailable`/`front.secure_failure` 并停止重试。失败序列可作为「已尝试域前置但未获回源」的防守侧判据，阈值**写卡时回填**。
- **Sysmon 与进程侧**：Sysmon 22（DnsQuery）记录 `<FRONT_HOST>` 的 `QueryName`、`QueryResults`、`Image`、`ProcessId`（DNS 缓存过期时出现）；Sysmon 3（NetworkConnect，默认禁用需选择性开启）记录 `DestinationIp`、`DestinationPort`（默认 443）、`Protocol`、`Image`、`ProcessGuid`；Sysmon 1（ProcessCreate：`Image`/`CommandLine`/`ParentImage`）与 7（ImageLoad：`winhttp.dll`）可关联到客户端进程。`--pin-hosts` 时另见 Sysmon 11（FileCreate）/12 与事件 4663 对 hosts 文件的写入。WinHTTP ETW（`Microsoft-Windows-WinHttp`、`Microsoft-Windows-WebIO`）可在加密前观测 `Host` 头，事件号与字段随系统版本变化，本机未抓取，**写卡时回填**。
- **ATT&CK 回填**：`T1090.004`（Proxy: Domain Fronting，<https://attack.mitre.org/techniques/T1090.004/>）对应 SNI/Host 分离借前置层隐藏源站，关联 `T1071.001`（Application Layer Protocol: Web Protocols，<https://attack.mitre.org/techniques/T1071.001/>）；库内衔接材料为 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（§2.4、§2.5、§3.4、§6）与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。本卡专属检测规则条目、规则名与阈值**写卡时回填**，不编造未入库规则。

## 清理与回滚

- 停止进程：客户端前台按 Ctrl+C/Ctrl+Break 退出；用 `tasklist | findstr 域前置Host与SNI分离` 确认无残留，必要时仅结束自建靶场进程，不触碰系统进程。
- hosts 自动与手动复验：程序 `HostsGuard` 析构在成功或异常路径均按原始字节恢复系统 hosts 并截断；若进程被强制终止导致临时行残留，删除 `# CSKF-LAB-FRONT (temporary, auto-removed)` 与其下一行 `<FRONT_IP> <FRONT_HOST>`，或恢复实验前备份的 hosts 文件；随后执行 `ipconfig /flushdns` 清 DNS 客户端缓存，并确认 hosts 与测试前一致、对 `<FRONT_HOST>` 的解析不再指向 `<FRONT_IP>`（除非靶场本就如此）。
- 删除测试产物：删除 `域前置Host与SNI分离.exe`、`.obj`、重定向的 `stderr` 日志、临时 `cskf.json` 与靶场自建 `./certs/ca.crt` 测试 CA；核对仓库只保留本卡 Markdown，无二进制、日志、私钥或证书残留。
- 清除环境变量与采集配置：Bash `unset CSKF_FRONT_HOST CSKF_HOST_HEADER CSKF_URI CSKF_FRONT_IP CSKF_TLS_CA CSKF_CONFIG CSKF_LOG_LEVEL`，PowerShell `Remove-Item Env:CSKF_FRONT_HOST,Env:CSKF_HOST_HEADER,Env:CSKF_URI,Env:CSKF_FRONT_IP,Env:CSKF_TLS_CA,Env:CSKF_CONFIG,Env:CSKF_LOG_LEVEL`；若临时启用 Sysmon 3、WinHTTP ETW 或 Zeek 采集，按 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md) 停会话并恢复原配置、删除 `.etl`/`.evtx`/`.log` 副本。
- 恢复前置层：停止自建反向代理或自有 CDN 模拟服务，移除 `$host == <HOST_HEADER>` 回源与 `X-Lab-Observed-Host` 回显配置；复验 `<FRONT_HOST>:<front_port>` 不再监听或恢复原业务配置，`域前置Host与SNI分离.exe --selftest` 只读通过，新开会话 `Get-ChildItem Env:CSKF_*` 为空。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-66 需求行与完成标准。
- [自签测试CA与校验](自签测试CA与校验.md)：`WINHTTP_OPTION_SERVER_CERT_CONTEXT`、PEM CA 内存链与离线 `CERT_CHAIN_CACHE_ONLY_URL_RETRIEVAL` 校验口径。
- [头部Cookie隐写通道](头部Cookie隐写通道.md)：同目录 WinHTTP 同步调用、`WinHttpSetTimeouts` 与原始响应头解析写法参照。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（§2.4、§2.5、§3.4、§6）、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Zeek HTTP 请求响应字段](../../../网络流量/Zeek日志/ZeekHTTP请求响应字段/说明.md)、[用 Zeek uid 回查同一连接的 DNS 事务](../../../网络流量/DNS解析/用 Zeek uid 回查同一连接的 DNS 事务.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)：检测观测、清理与相对链接，未复制其正文。

### 官方文档与标准（取得日期 2026-12-23）

| 来源 | URL | 版本 / 核对内容 |
| --- | --- | --- |
| Microsoft Learn：WinHttpOpen / WinHttpConnect / WinHttpOpenRequest | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpopen>、<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpconnect>、<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpopenrequest> | WinHTTP 5.1+；`WINHTTP_ACCESS_TYPE_NO_PROXY`、`WINHTTP_FLAG_SECURE`，连接目标决定 SNI |
| Microsoft Learn：WinHttpAddRequestHeaders / WinHttpQueryHeaders | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpaddrequestheaders>、<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpqueryheaders> | `WINHTTP_ADDREQ_FLAG_REPLACE`/`ADD`、长度 `-1`、`WINHTTP_QUERY_FLAG_NUMBER`、`WINHTTP_QUERY_RAW_HEADERS_CRLF` |
| Microsoft Learn：WinHTTP Option Flags / Error Codes | <https://learn.microsoft.com/en-us/windows/win32/winhttp/option-flags>、<https://learn.microsoft.com/en-us/windows/win32/winhttp/error-messages> | `WINHTTP_OPTION_SECURITY_FLAGS`、`WINHTTP_OPTION_SERVER_CERT_CONTEXT`、`ERROR_WINHTTP_SECURE_FAILURE`(12175)、`ERROR_WINHTTP_TIMEOUT`(12002) |
| Microsoft Learn：CertGetCertificateChain / CertVerifyCertificateChainPolicy | <https://learn.microsoft.com/en-us/windows/win32/api/wincrypt/nf-wincrypt-certgetcertificatechain>、<https://learn.microsoft.com/en-us/windows/win32/api/wincrypt/nf-wincrypt-certverifycertificatechainpolicy> | `CERT_CHAIN_CACHE_ONLY_URL_RETRIEVAL`、`CERT_CHAIN_POLICY_SSL`、`SSL_EXTRA_CERT_CHAIN_POLICY_PARA` |
| Microsoft Learn：Sysmon 事件 / Sysinternals Sysmon | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events>、<https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 事件 ID 1、3、7、11、12、22 字段 |
| RFC 9110（HTTP Semantics）、RFC 6066（TLS SNI）、RFC 7540（HTTP/2） | <https://www.rfc-editor.org/rfc/rfc9110.html>、<https://www.rfc-editor.org/rfc/rfc6066.html>、<https://www.rfc-editor.org/rfc/rfc7540.html> | `Host` 头语义、TLS `server_name` 扩展、421 Misdirected Request |
| MITRE ATT&CK：T1090.004、T1071.001 | <https://attack.mitre.org/techniques/T1090.004/>、<https://attack.mitre.org/techniques/T1071.001/> | Proxy: Domain Fronting；Application Layer Protocol: Web Protocols |
| Zeek Project：ssl.log / http.log 文档 | <https://github.com/zeek/zeek> | `server_name`、`host`、`uid` 跨日志关联字段口径；库内字段说明见上文相对链接 |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写），取得日期 2026-12-23。Windows SDK、WinHTTP、CryptoAPI 与 Sysmon 文档归 Microsoft 所有，RFC 归 IETF，ATT&CK 归 The MITRE Corporation，Zeek 文档归 Zeek Project and documentation contributors，仅作出处标注，未复制其正文或代码。示例域名、IP、时间戳、证书路径与回显头均为靶场占位值；文中不含真实 C2 地址、凭据、令牌、密钥或真实恶意代码。
