# WinHTTP 系统代理与代理认证链（R-C2X-67）

语言/运行时：C++17（MSVC x64 单文件控制台程序） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：MSVC 19.3x（VS 2022 17.x）、Windows SDK 10.0.22621（`winhttp.h`、`winhttp.lib`） ｜ 前提与权限：仅已授权隔离靶场或自建测试网络；普通用户权限；目标 `<C2_HOST>` 为回环/私网/`.test` 测试主机，WPAD/PAC 可达或显式自建测试代理在 `<PROXY_HOST>:<PROXY_PORT>` 监听 ｜ 动作：`WinHttpGetIEProxyConfigForCurrentUser(&cfg)` → 按 `fAutoDetect`/`lpszAutoConfigUrl`/`<PROXY_PAC_URL>` 构造 `WINHTTP_AUTOPROXY_OPTIONS`（`WINHTTP_AUTOPROXY_AUTO_DETECT` + `DHCP`/`DNS`，有 PAC URL 时用 `WINHTTP_AUTOPROXY_CONFIG_URL`）→ `WinHttpGetProxyForUrl(hSession, L"http://<C2_HOST>/", &opts, &proxyInfo)` → `WinHttpSetOption(hSession, WINHTTP_OPTION_PROXY, ...)`；否则静态 `WINHTTP_PROXY_INFO{ WINHTTP_ACCESS_TYPE_NAMED_PROXY, L"<PROXY_HOST>:<PROXY_PORT>" }` → `WinHttpSendRequest`/`WinHttpReceiveResponse` 遇 407 → `WinHttpQueryAuthSchemes` 选 `NEGOTIATE` 优先、其次 `BASIC` → `WinHttpSetCredentials(hRequest, WINHTTP_AUTH_TARGET_PROXY, scheme, ...)` → 重发 ≤`<MAX_AUTH_RETRIES>`；`12015` 或无代理配置仅在 `--lab-direct-fallback` 时直连；`GlobalFree` 释放 `proxyInfo` ｜ 占位符：`<C2_HOST>`、`<PROXY_PAC_URL>`、`<PROXY_HOST>`、`<PROXY_PORT>`、`<PROXY_USER>`、`<PROXY_PASS>`、`<MAX_AUTH_RETRIES>`、`<LOG_LEVEL>`、`<CONFIG_FILE>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应清单行 R-C2X-67，给出 WinHTTP 客户端「读取当前用户 IE/WinINet 代理配置 → PAC/WPAD 自动代理解析或静态代理 → 407 代理认证协商与凭据重发 → 失败分支直连回退」的单文件 C++17 骨架 `WinHTTP系统代理认证链.cpp`（UTF-8 无 BOM）。用途是在本机回环或已授权的隔离靶场中复现该调用链，并对照代理日志、PAC/WPAD 获取请求、Sysmon 与 WinHTTP ETW 核对检测观测。

调用链与清单行逐项对应：`WinHttpGetIEProxyConfigForCurrentUser(&cfg)` → 当 `cfg.fAutoDetect`、`cfg.lpszAutoConfigUrl` 或显式 `<PROXY_PAC_URL>` 任一有效时，构造 `WINHTTP_AUTOPROXY_OPTIONS` 并调用 `WinHttpGetProxyForUrl(hSession, L"http://<C2_HOST>/", &opts, &proxyInfo)`，成功后 `WinHttpSetOption(hSession, WINHTTP_OPTION_PROXY, &proxyInfo, sizeof(proxyInfo))`；自动路径不可用时回退静态 `WINHTTP_PROXY_INFO{ WINHTTP_ACCESS_TYPE_NAMED_PROXY, L"<PROXY_HOST>:<PROXY_PORT>" }`；`WinHttpSendRequest → WinHttpReceiveResponse` 得到 407 后由 `WinHttpQueryAuthSchemes` 选 `NEGOTIATE`（优先）或 `BASIC`，调用 `WinHttpSetCredentials(hRequest, WINHTTP_AUTH_TARGET_PROXY, scheme, L"<PROXY_USER>", L"<PROXY_PASS>", nullptr)` 并重发，最多 `<MAX_AUTH_RETRIES>` 次；`ERROR_WINHTTP_LOGIN_FAILURE`（12015）或无代理配置且显式 `--lab-direct-fallback` 时切到 `WINHTTP_ACCESS_TYPE_NO_PROXY` 直连一次；两种 `WINHTTP_PROXY_INFO` 都经 `GlobalFree` 释放。

边界：

- 只连接本机回环、RFC 1918 私网、`localhost` 或 `.test` 保留测试主机，只使用自建测试代理、测试 PAC 与占位符；不写真实域名、公网 IP、真实凭据、令牌或外部服务地址。
- `<PROXY_USER>`、`<PROXY_PASS>` 只作靶场测试占位，只从 `CSKF_PROXY_USER`/`CSKF_PROXY_PASS` 或未入库本地配置注入；无编译期默认宏、不接受命令行参数、不入日志；`BASIC` 会在 `Proxy-Authorization` 中携带可逆 Base64 凭据，仅限隔离靶场。
- 程序只发送 `GET /` 并读取有限响应体，不执行命令、不写文件、不改系统代理设置或注册表；`WinHttpSetOption(WINHTTP_OPTION_PROXY)` 只作用于当前进程的会话句柄。
- 直连回退只由命令行 `--lab-direct-fallback` 显式开启，默认关闭；配置或环境变量不能隐式开启。
- 本卡为静态撰写并对照官方文档与库内检测映射核对 API、常量与错误码，**未在 Windows 实机编译、未搭建测试代理/PAC、未采集系统事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **IE 代理配置的读取与释放**。`WinHttpGetIEProxyConfigForCurrentUser(&cfg)` 填充 `WINHTTP_CURRENT_USER_IE_PROXY_CONFIG`：`fAutoDetect`（是否启用自动检测/WPAD）、`lpszAutoConfigUrl`（PAC URL）、`lpszProxy`、`lpszProxyBypass`。三个字符串由 API 分配，调用方必须逐个 `GlobalFree`（不能 `free`/`delete`，也不能只释放结构）；本卡用 `IeProxyGuard` 析构统一释放，并把 PAC URL 复制到 `std::wstring` 后再使用。函数失败（如 `ERROR_FILE_NOT_FOUND` 表示无 IE 配置）时按“无自动配置”处理并回退静态代理，不视为致命错误。清单行只用 `fAutoDetect` 与 `lpszAutoConfigUrl` 决定是否走自动路径，`cfg.lpszProxy` 只记“存在/为空”，不作为静态代理来源——静态代理固定取 `<PROXY_HOST>:<PROXY_PORT>`。
2. **自动探测选项的构造**。`WINHTTP_AUTOPROXY_OPTIONS` 中：有 PAC URL（显式 `<PROXY_PAC_URL>` 优先，其次 `cfg.lpszAutoConfigUrl`）时 `dwFlags = WINHTTP_AUTOPROXY_CONFIG_URL` 且 `lpszAutoConfigUrl` 在调用期间必须保持有效；无 PAC URL 但 `fAutoDetect` 为真时 `dwFlags = WINHTTP_AUTOPROXY_AUTO_DETECT`、`dwAutoDetectFlags = WINHTTP_AUTO_DETECT_TYPE_DHCP | WINHTTP_AUTO_DETECT_TYPE_DNS_A`（DHCP WPAD 与 DNS-A WPAD）。`fAutoLogonIfChallenged` 设为 `FALSE`，避免 WinHTTP 在 PAC 下载或 407 时自动用当前登录凭据重试，从而把认证步骤留给本卡显式观察。`WinHttpGetProxyForUrl` 的目标 URL 固定为 `http://<C2_HOST>/`，与随后 `WinHttpConnect(..., 80, 0)`、`WinHttpOpenRequest(GET, "/")` 的请求一致，避免 PAC 按 URL 返回不同结果。
3. **代理设置要设在会话句柄上**。会话用 `WinHttpOpen(..., WINHTTP_ACCESS_TYPE_NO_PROXY, ...)` 打开，避免 WinHTTP 自动代理解析绕过本卡日志；随后对 `hSession` 调用 `WinHttpSetOption(hSession, WINHTTP_OPTION_PROXY, &info, sizeof(info))`。`WinHttpSetOption` 复制 `WINHTTP_PROXY_INFO` 及字符串，调用返回后即可释放 `proxyInfo`：来自 `WinHttpGetProxyForUrl` 的 `lpszProxy`/`lpszProxyBypass` 由 `ProxyInfoGuard` 用 `GlobalFree` 释放（置 `NULL` 时 `GlobalFree` 返回 `NULL`、无副作用），静态代理的字符串是栈上 `std::wstring`，无需释放。`WinHttpSetOption` 失败按 `E_INTERNAL` 退出 2，不静默忽略。
4. **407 认证链与重发语义**。`WinHttpSendRequest → WinHttpReceiveResponse` 成功后用 `WinHttpQueryHeaders(..., WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER, ...)` 取状态码；只有 407 进入认证链。`WinHttpQueryAuthSchemes(hRequest, &schemes, &first, &target)` 中参数顺序为「支持位掩码、首个方案、目标」，本卡要求 `target == WINHTTP_AUTH_TARGET_PROXY`（代理要求认证，而非源站要求认证）；方案优先级固定为 `WINHTTP_AUTH_SCHEME_NEGOTIATE` 优先、其次 `WINHTTP_AUTH_SCHEME_BASIC`，两者都不支持即失败。每次循环调用 `WinHttpSetCredentials(hRequest, WINHTTP_AUTH_TARGET_PROXY, scheme, user, pass, nullptr)` 后**对同一请求句柄**再次 `WinHttpSendRequest` 重发，不能关闭请求句柄或重新 `WinHttpOpenRequest`（会丢失 407 上下文，等于从头再来）。`WinHttpSendRequest` 返回 `FALSE` 且 `GetLastError() == ERROR_WINHTTP_LOGIN_FAILURE`（12015）表示凭据被拒或认证失败；重发后再次得到 407 计为一次尝试，共允许 `<MAX_AUTH_RETRIES>` 次凭据重发（首次无凭据请求不计入），耗尽仍 407 则退出 4 `E_AUTH`，不无限循环。
5. **两种直连回退条件**。回退为「删除代理、在现有会话上设置 `WINHTTP_ACCESS_TYPE_NO_PROXY` 并重发一次」，只有两种条件触发：① 没有代理配置（系统无自动配置、未配置 `<PROXY_PAC_URL>`、`<PROXY_HOST>` 为空或自动解析/static 均未得到代理）或② 代理认证得到 `ERROR_WINHTTP_LOGIN_FAILURE`（12015）。二者都只在命令行 `--lab-direct-fallback` 开启时执行；默认关闭时分别退出 2 `E_NET`（无代理配置）或 4 `E_AUTH`（12015）。回退成功后再次收到 407 仍按 `E_AUTH` 处理，不再二次回退；回退日志固定 `event=proxy.direct_fallback`、`level=WARN`，便于区分。
6. **自动解析失败与静态回退**。`WinHttpGetProxyForUrl` 失败（如 `ERROR_WINHTTP_AUTODETECTION_FAILED` 12180、`ERROR_WINHTTP_UNABLE_TO_DOWNLOAD_SCRIPT` 12167，或代理/PAC 不可达）时记 `proxy.autoproxy_failed`（`WARN`、`err` 带 `Win32 error <code>`），再使用静态代理；若 `<PROXY_HOST>` 为空则判定无代理配置。静态代理的 `WINHTTP_PROXY_INFO` 使用 `WINHTTP_ACCESS_TYPE_NAMED_PROXY`，`lpszProxy` 为 `L"<PROXY_HOST>:<PROXY_PORT>"`，`lpszProxyBypass` 为 `NULL`（不去绕过 `<C2_HOST>`，否则观察不到代理路径）。
7. **TLS 与 HTTPS 不在本卡范围**。清单行目标 URL 为明文 `http://<C2_HOST>/`，`WinHttpOpenRequest` 不带 `WINHTTP_FLAG_SECURE`，端口 80；真实 HTTPS C2 经代理时客户端会先发 `CONNECT <C2_HOST>:443`，代理认证（407）可能出现在 `CONNECT` 阶段而非 `GET` 阶段，WinHTTP 仍在同一请求句柄上以 407 + `WinHttpSetCredentials` 处理，但 `Proxy-Authorization` 头只在 CONNECT 明文通道可见，代理之外抓包只见 TLS 密文。本卡不提供跳过证书校验的开关，也不连接公网。
8. **`--selftest` 只读模式**。只做四层配置合并、字段格式/范围校验与凭据成对校验，向 `stdout` 输出摘要并记 `selftest.ok`；**不调用 `WinHttpGetIEProxyConfigForCurrentUser`、`WinHttpGetProxyForUrl`、`WinHttpOpen` 或任何网络 API**，不读取系统代理设置。
9. **`--force-static` 选项**。跳过 `WinHttpGetIEProxyConfigForCurrentUser`，直接应用 `<PROXY_HOST>:<PROXY_PORT>` 静态代理；用于在系统未启用自动检测的靶机上稳定复现静态路径与 407 认证链；不改变占位符表与优先级。

## 配置、占位符与日志

占位符按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）第 2 节命名与第 6 节四层注入：`命令行参数 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏`。`<C2_HOST>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` 为 D02 固定表项；`<PROXY_PAC_URL>`、`<PROXY_HOST>`、`<PROXY_PORT>`、`<PROXY_USER>`、`<PROXY_PASS>`、`<MAX_AUTH_RETRIES>` 为清单行指定的本卡补充占位符，沿用 D02 的 JSON 字段/环境变量/宏命名规则，尚未登记 D02 第 2 节（写卡时回填登记）。`<PROXY_USER>`、`<PROXY_PASS>` 按 `secret` 处理：无编译期宏、不接受命令行参数，只在运行时经环境变量或未入库本地配置注入。

| 占位符 | 类型与靶场默认值 | JSON 字段 | 环境变量 | 编译期宏 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<C2_HOST>` | host，`127.0.0.1` | `c2_host` | `CSKF_C2_HOST` | `CSKF_C2_HOST_DEFAULT` | 目标主机，参与 `http://<C2_HOST>/` 代理解析 URL 与 `WinHttpConnect`；仅回环/私网/`localhost`/`.test`，不含协议、端口与路径 |
| `<PROXY_PAC_URL>` | url，空串 | `proxy_pac_url` | `CSKF_PROXY_PAC_URL` | `CSKF_PROXY_PAC_URL_DEFAULT` | 隔离靶场 PAC URL，空串表示跟随系统 IE 配置/WPAD；非空时须 `http://` 或 `https://`、≤512 字符、无 userinfo、主机为回环/私网/`.test` |
| `<PROXY_HOST>` | host，`127.0.0.1` | `proxy_host` | `CSKF_PROXY_HOST` | `CSKF_PROXY_HOST_DEFAULT` | 静态代理主机；空串表示不配置静态代理（可触发无代理直连回退）；非空时须为回环/私网/`localhost`/`.test` |
| `<PROXY_PORT>` | uint16，`8080` | `proxy_port` | `CSKF_PROXY_PORT` | `CSKF_PROXY_PORT_DEFAULT` | 1–65535；静态代理 `<PROXY_HOST>:<PROXY_PORT>` 的端口 |
| `<PROXY_USER>` | secret，空（不提供） | `proxy_user` | `CSKF_PROXY_USER` | 禁止（凭据不入源码） | 代理认证用户名；1–128 可打印 ASCII；与 `<PROXY_PASS>` 成对出现；不入日志、示例配置留空 |
| `<PROXY_PASS>` | secret，空（不提供） | `proxy_pass` | `CSKF_PROXY_PASS` | 禁止（凭据不入源码） | 代理认证口令；1–256 可打印 ASCII；与 `<PROXY_USER>` 成对出现；不入日志、示例配置留空 |
| `<MAX_AUTH_RETRIES>` | uint32，`2` | `max_auth_retries` | `CSKF_MAX_AUTH_RETRIES` | `CSKF_MAX_AUTH_RETRIES_DEFAULT` | 1–5；收到 407 后凭据重发次数上限（首次无凭据请求不计） |
| `<LOG_LEVEL>` | enum，`INFO` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `DEBUG`/`INFO`/`WARN`/`ERROR`；低于阈值不写 |
| `<CONFIG_FILE>` | path，`./cskf.json` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` > `CSKF_CONFIG` > 默认路径；显式指定缺失退出 1，拒绝访问退出 4；UTF-8 无 BOM、≤1 MiB |

本卡自有程序选项（命令行专有，不扩展占位符表）：`--force-static`（跳过系统 IE 代理配置直接用静态代理）、`--lab-direct-fallback`（仅靶场：无代理配置或 12015 时允许直连重发一次）、`--selftest`（只读配置校验，不联网）、`--help`。

隔离靶场 `cskf.json` 示例（合法 JSON，`proxy_user`/`proxy_pass` 留空表示不在此文件提供，运行时由当前会话环境变量注入）：

```json
{
  "c2_host": "127.0.0.1",
  "proxy_pac_url": "",
  "proxy_host": "127.0.0.1",
  "proxy_port": 8080,
  "proxy_user": "",
  "proxy_pass": "",
  "max_auth_retries": 2,
  "log_level": "INFO"
}
```
条件：仅在已授权隔离靶场临时目录使用；`jq -e . cskf.json >/dev/null` 校验语法；凭据不入库、不写进示例；测试结束删除临时配置与代理账号。
检测/噪声：读取配置与系统 IE 代理配置不改动代理设置；`config.loaded` 只记主机、端口、PAC 是否设置、凭据 `***/empty` 与标志位，不打印凭据与配置原文。

`stderr` 日志按 D02 第 4 节输出 JSON Lines（UTF-8 无 BOM、单行 ≤4 KiB、不写 `null`）：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `winhttp-proxy`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字节）；可选 `err`、`remote_addr`（目标 `IP:80`）、`bytes`、`duration_ms`。事件名：`config.missing`、`config.unknown_fields`、`config.loaded`、`selftest.begin`、`selftest.ok`、`run.start`、`proxy.ieconfig`、`proxy.autoproxy_failed`、`proxy.autoproxy`、`proxy.fallback_static`、`proxy.static`、`proxy.direct_fallback`、`http.request`、`proxy.407`、`proxy.auth_scheme`、`proxy.auth_retry`、`proxy.auth_missing`、`proxy.auth_target`、`proxy.auth_ok`、`proxy.login_failure`、`http.done`、`fatal`。**不打印 `<PROXY_USER>`/`<PROXY_PASS>`、`Proxy-Authorization` 头、`Authorization` 头与响应体原文**。

一条虚构的成功认证流程日志示例（时间戳与字节数为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"winhttp-proxy","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: c2_host=127.0.0.1 proxy_pac_url=empty proxy_host=127.0.0.1 proxy_port=8080 max_auth_retries=2 proxy_user=*** proxy_pass=*** force_static=0 lab_direct_fallback=0 log_level=INFO"}
{"ts":"2026-12-23T08:00:00.110Z","level":"INFO","component":"winhttp-proxy","event":"proxy.ieconfig","session_id":"","task_id":"","rc":0,"msg":"ie config: f_auto_detect=0 auto_config_url=empty ie_static_proxy=empty bypass=empty"}
{"ts":"2026-12-23T08:00:00.112Z","level":"INFO","component":"winhttp-proxy","event":"proxy.static","session_id":"","task_id":"","rc":0,"msg":"static proxy applied: 127.0.0.1:8080"}
{"ts":"2026-12-23T08:00:00.150Z","level":"INFO","component":"winhttp-proxy","event":"proxy.407","session_id":"","task_id":"","rc":0,"msg":"proxy returned 407; querying auth schemes","remote_addr":"127.0.0.1:80"}
{"ts":"2026-12-23T08:00:00.152Z","level":"INFO","component":"winhttp-proxy","event":"proxy.auth_scheme","session_id":"","task_id":"","rc":0,"msg":"selected scheme=NEGOTIATE attempt=1/2"}
{"ts":"2026-12-23T08:00:00.190Z","level":"INFO","component":"winhttp-proxy","event":"proxy.auth_ok","session_id":"","task_id":"","rc":0,"msg":"proxy authentication accepted: status=200","remote_addr":"127.0.0.1:80"}
{"ts":"2026-12-23T08:00:00.195Z","level":"INFO","component":"winhttp-proxy","event":"http.done","session_id":"","task_id":"","rc":0,"msg":"request completed: status=200 proxy_mode=static","remote_addr":"127.0.0.1:80","bytes":64,"duration_ms":85}
```
条件：仅在隔离靶场运行；`stderr` 重定向到仅当前用户可读写的临时文件，用完删除；每行可用 `jq -c .` 校验；时间戳、字节数与状态码为示意值。
检测/噪声：这是程序自产日志，不是系统遥测；认证重试在 `proxy.auth_retry`（`WARN`）、凭据缺失在 `proxy.auth_missing`（`ERROR`，不打印凭据）、直连回退在 `proxy.direct_fallback`（`WARN`）留痕。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；经代理（静态/PAC/WPAD）收到 2xx 响应并完成读取 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值；`proxy_port` 1–65535 外、`max_auth_retries` 1–5 外、`log_level` 非枚举；`c2_host`/`proxy_host` 非回环/私网/`.test`；`proxy_pac_url` 格式非法；凭据只设其一或含非可打印字符；显式 `--config` 不存在；目标返回 400/404 |
| 2 | `E_NET` / `E_TIMEOUT` / `E_RATE_LIMIT` / `E_INTERNAL` | 无代理配置且未开 `--lab-direct-fallback`；连接/发送/接收网络失败、DNS 失败（`E_NET`）；`12002` 超时（`E_TIMEOUT`）；`WinHttpOpen`/`WinHttpSetOption`/`WinHttpQueryAuthSchemes`/`WinHttpSetCredentials` 等内部失败；HTTP 429/5xx |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` / `E_FRAG` | JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容（`E_JSON`）；JSON 字段类型不符（数值字段为字符串或字符串字段为数字）、环境变量数值解析失败（`E_VERIFY`）；HTTP 409/413 |
| 4 | `E_PERM` / `E_AUTH` | 配置文件被拒访问；407 凭据缺失、被拒（12015）或重发次数耗尽；认证目标不是代理或无 `NEGOTIATE`/`BASIC` 方案；直连回退后仍 407；HTTP 401/403 |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS WinHTTP系统代理认证链.cpp winhttp.lib`（MSVC 19.3x x64 开发者命令提示符；Windows SDK 10.0.22621；输出 `WinHTTP系统代理认证链.exe`，只存源码，不提交 `.exe`/`.obj`）。

校验：`WinHTTP系统代理认证链.exe --selftest`（只读配置校验，不调用任何 WinHTTP 网络 API，退出 0）；`jq -e . cskf.json >/dev/null`；`jq -c .` 可逐行校验日志。

## 代码单元

源码按职责分为 13 段；下方每段依次给出解析、代码块与 `条件：`/`检测/噪声：` 两行。各段按源码顺序拼合（去掉各块首行段标注注释）即为完整可编译的单文件 `WinHTTP系统代理认证链.cpp`。

### 1. 文件头、编译期默认宏、常量与错误类型

本段给出 `WinHTTP系统代理认证链.cpp` 的用途、编译前提、头文件集合、`winhttp.lib` 依赖、隔离靶场默认宏、全局日志阈值、超时常量与 `CardError`/日志组件名。默认宏只取回环测试值；凭据不设宏。

```cpp
// WinHTTP系统代理认证链.cpp 第 1/13 段：文件头、编译期默认宏、常量与错误类型
// WinHTTP系统代理认证链.cpp —— R-C2X-67 WinHTTP 系统代理与代理认证链（仅隔离靶场）
// 用途：读取当前用户 IE 代理配置 → PAC/WPAD 自动代理解析或静态代理 → 407 代理认证协商与重发 →
//       仅靶场显式允许时直连回退；对照代理日志、PAC/WPAD 请求与 WinHTTP ETW 观察调用链。
// 输入：--config/CSKF_CONFIG（D02 四层合并）、--c2-host、--proxy-pac-url、--proxy-host、--proxy-port、
//       --max-auth-retries、--log-level、--force-static、--lab-direct-fallback、--selftest、--help；
//       凭据仅经 CSKF_PROXY_USER/CSKF_PROXY_PASS 或未入库本地配置注入。
// 依赖：C++17、MSVC 19.3x x64、Windows SDK 10.0.22621、winhttp.lib；不依赖第三方库。
// 输出：stderr 上 D02 第 4 节 JSON Lines 日志，--selftest/--help 写 stdout；退出码 0–4。
// 边界：仅回环/私网/.test 主机与自建测试代理/PAC；不执行命令、不写文件、不改系统代理设置。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：WinHTTP 5.1 自动代理与认证 API 基线
#endif
#include <windows.h>
#include <winhttp.h>
#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <map>
#include <string>
#include <utility>
#include <vector>
#pragma comment(lib, "winhttp.lib")
// 编译期默认宏只指向回环与靶场测试值；真实地址、凭据与密钥不得写入源码。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_C2_HOST_DEFAULT
#define CSKF_C2_HOST_DEFAULT "127.0.0.1"  // 隔离靶场回环默认值
#endif
#ifndef CSKF_PROXY_PAC_URL_DEFAULT
#define CSKF_PROXY_PAC_URL_DEFAULT ""  // 空串：跟随系统 IE 配置/WPAD 自动检测
#endif
#ifndef CSKF_PROXY_HOST_DEFAULT
#define CSKF_PROXY_HOST_DEFAULT "127.0.0.1"  // 自建测试代理地址
#endif
#ifndef CSKF_PROXY_PORT_DEFAULT
#define CSKF_PROXY_PORT_DEFAULT 8080  // 自建测试代理端口
#endif
#ifndef CSKF_MAX_AUTH_RETRIES_DEFAULT
#define CSKF_MAX_AUTH_RETRIES_DEFAULT 2  // 407 后凭据重发次数上限（1–5）
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
namespace {
constexpr size_t kMaxConfigBytes = 1048576;  // D02：配置文件上限 1 MiB
constexpr size_t kMaxLogMsg = 256;           // D02：msg/err 单行上限 256 字节
constexpr DWORD kResolveTimeoutMs = 5000, kConnectTimeoutMs = 5000;  // 解析与连接超时
constexpr DWORD kSendTimeoutMs = 10000, kReceiveTimeoutMs = 15000;   // 发送与接收超时
constexpr long long kMaxBodyBytes = 16384;  // GET / 只需确认响应可读，限制排空量
// CardError：携带 D02 第 5.1 节退出码（0–4）与第 5.2 节错误短码，由 main 统一写 fatal 日志。
struct CardError : std::exception {
    int code;
    std::string shortCode;
    std::string detail;
    CardError(int c, std::string sc, std::string d)
        : code(c), shortCode(std::move(sc)), detail(std::move(d)) {}
    const char* what() const noexcept override { return detail.c_str(); }
};
int g_logLevel = 1;  // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR；由配置 log_level 设置
const char* kComponent = "winhttp-proxy";  // 日志固定组件名，便于按 component 过滤
```
条件：见卡头前提；本段另需以 MSVC 19.3x x64、Windows SDK 10.0.22621 编译并链接 `winhttp.lib`；默认宏只取回环测试值。
检测/噪声：无独立行为；本段只有编译期声明、静态常量与全局变量，不创建句柄、不写文件、不发起网络连接。

### 2. JSON Lines 日志、宽字符与格式辅助

本段实现 D02 第 4 节 JSON Lines 日志 `emitLog`（固定字段 `ts`/`level`/`component`/`event`/`session_id`/`task_id`/`rc`/`msg`，可选 `err`/`remote_addr`/`bytes`/`duration_ms`），以及日志级别映射 `levelOf`、转义 `jsonEscape`、按 UTF-8 边界截断 `clipUtf8`、UTC 时间戳 `utcNow`、十六进制 `hex32`、错误码文本 `winErr` 与 UTF-8/UTF-16 转换 `toWide`/`wideToUtf8`。日志不含凭据、代理头或响应体。

```cpp
// WinHTTP系统代理认证链.cpp 第 2/13 段：JSON Lines 日志、宽字符与格式辅助
// levelOf：把级别名映射为 0..3 阈值；输入配置字符串，返回 -1 表示非法枚举，由调用方按 E_ARG 拒绝。
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义引号、反斜杠与 C0 控制字符，输出不含外层引号；UTF-8 多字节原样保留。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c == '\n') out += "\\n";
        else if (c == '\r') out += "\\r";
        else if (c == '\t') out += "\\t";
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// clipUtf8：按字节上限截断并退回 UTF-8 续字节，避免日志在字符中间切断。
std::string clipUtf8(const std::string& s, size_t maxBytes) {
    if (s.size() <= maxBytes) return s;
    size_t n = maxBytes;
    while (n > 0 && (static_cast<unsigned char>(s[n]) & 0xC0) == 0x80) --n;
    return s.substr(0, n);
}
// utcNow：GetSystemTime 返回 UTC，生成 RFC 3339 毫秒时间戳（必须带 Z，不用本地时区）。
std::string utcNow() {
    SYSTEMTIME st{};
    GetSystemTime(&st);
    char b[40];
    std::snprintf(b, sizeof(b), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    return b;
}
// hex32：DWORD 位掩码或错误码转为 8 位小写十六进制，用于方案位掩码日志。
std::string hex32(DWORD v) {
    char b[16];
    std::snprintf(b, sizeof(b), "0x%08lx", static_cast<unsigned long>(v));
    return b;
}
// winErr：把 Win32/WinHTTP 错误码格式化为固定英文文本，避免本地化消息差异。
std::string winErr(DWORD e) {
    char b[64];
    std::snprintf(b, sizeof(b), "Win32 error %lu", static_cast<unsigned long>(e));
    return b;
}
// emitLog：向 stderr 写单行 D02 第 4 节 JSON Lines；低于 g_logLevel 时丢弃，写失败不影响退出码。
// lvl 为 0..3 阈值、event 为事件名、rc 为 0–4 分类值；可选 err/remote/bytes/durationMs 不适用时省略。
void emitLog(int lvl, const char* event, int rc, const std::string& msg,
             const std::string& err = std::string(), const std::string& remote = std::string(),
             long long bytes = -1, long long durationMs = -1) {
    // 低于当前级别的日志直接丢弃，避免 DEBUG 输出干扰
    if (lvl < g_logLevel) return;
    static const char* kNames[4] = {"DEBUG", "INFO", "WARN", "ERROR"};
    if (lvl < 0) lvl = 0;
    if (lvl > 3) lvl = 3;
    // 固定字段按 D02 4.1 顺序拼接；session_id/task_id 恒为空串
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + kNames[lvl] +
        "\",\"component\":\"" + kComponent + "\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(clipUtf8(msg, kMaxLogMsg)) + "\"";
    // 可选字段仅在非空/非负时出现，不写 null 占位
    if (!err.empty()) line += ",\"err\":\"" + jsonEscape(clipUtf8(err, kMaxLogMsg)) + "\"";
    if (!remote.empty()) line += ",\"remote_addr\":\"" + jsonEscape(clipUtf8(remote, kMaxLogMsg)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    line += "}";
    // 写 stderr 并立即刷新，便于与代理日志时间对齐
    std::fwrite(line.data(), 1, line.size(), stderr);
    std::fputc('\n', stderr);
    std::fflush(stderr);
}
// toWide：UTF-8 转 UTF-16LE 供 WinHTTP 宽字符 API 使用；空串、非法编码或失败返回空 wstring。
std::wstring toWide(const std::string& s) {
    if (s.empty()) return std::wstring();
    // 先查询所需 wchar_t 数量（含结尾 NUL），再分配缓冲转换
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(),
                                static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return std::wstring();
    std::wstring w(static_cast<size_t>(n), L'\0');
    if (!MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(),
                             static_cast<int>(s.size()), &w[0], n)) return std::wstring();
    return w;
}
// wideToUtf8：UTF-16LE 转 UTF-8，用于日志中展示系统 PAC URL/代理主机是否为空；不用于凭据。
std::string wideToUtf8(const std::wstring& w) {
    if (w.empty()) return std::string();
    int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), static_cast<int>(w.size()),
                                nullptr, 0, nullptr, nullptr);
    if (n <= 0) return std::string();
    std::string s(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.c_str(), static_cast<int>(w.size()),
                        &s[0], n, nullptr, nullptr);
    return s;
}
```
条件：见卡头前提；本段另需 `stderr` 可写；日志为本程序自产记录，重定向到受控临时文件时由调用方负责权限与清理。
检测/噪声：无独立系统行为，随主流程（配置加载、代理解析、认证与收尾）触发；不输出凭据、`Proxy-Authorization`、`Authorization` 与响应体原文。

### 3. 主机范围校验与 WinHTTP 错误分类

本段提供隔离靶场范围判定 `validHostName`/`parseIpv4`/`isLabHost`/`validLabUrl`，以及 WinHTTP/HTTP 失败到 D02 退出码与短码的映射 `classifyWinHttpError`、`throwForHttpStatus`。`isLabHost` 只放行 `localhost`、`.test` 后缀域名与回环/RFC 1918 私网 IPv4；其余主机一律在配置校验阶段退出 1。

```cpp
// WinHTTP系统代理认证链.cpp 第 3/13 段：主机范围校验与 WinHTTP 错误分类
// validHostName：校验主机名/IPv4 字面量字符集 `[A-Za-z0-9.-]`、长度 1–253、首尾不为 '-'/'.'、无连续点。
bool validHostName(const std::string& h) {
    if (h.empty() || h.size() > 253) return false;
    if (h.front() == '-' || h.front() == '.' || h.back() == '-' || h.back() == '.') return false;
    // 只允许字母、数字、点与连字符，拒绝协议前缀、端口冒号、斜杠与下划线
    for (unsigned char c : h)
        if (!(std::isalnum(c) || c == '.' || c == '-')) return false;
    if (h.find("..") != std::string::npos) return false;
    return true;
}
// parseIpv4：严格解析点分十进制 IPv4，四段 0–255 且段长 1–3；成功写入网络字节序整数并返回 true。
bool parseIpv4(const std::string& h, unsigned& out) {
    out = 0;
    size_t start = 0;
    for (int k = 0; k < 4; ++k) {
        // 前三段必须在剩余串中找到 '.'，最后一段不得再含 '.'
        size_t dot = h.find('.', start);
        if (k < 3 && dot == std::string::npos) return false;
        if (k == 3 && dot != std::string::npos) return false;
        std::string seg = k < 3 ? h.substr(start, dot - start) : h.substr(start);
        if (seg.empty() || seg.size() > 3) return false;
        for (char c : seg) if (c < '0' || c > '9') return false;
        // 按十进制累加，超过 255 立即拒绝
        unsigned v = static_cast<unsigned>(std::strtoul(seg.c_str(), nullptr, 10));
        if (v > 255) return false;
        out |= v << (24 - 8 * k);
        if (k < 3) start = dot + 1;
    }
    return true;
}
// isLabHost：仅放行 localhost、`.test` 保留域名与 127/8、10/8、172.16–31、192.168/16 私网 IPv4。
bool isLabHost(const std::string& h) {
    std::string l = h;
    for (char& c : l) if (c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');
    if (l == "localhost") return true;
    if (l.size() > 5 && l.compare(l.size() - 5, 5, ".test") == 0 && validHostName(l)) return true;
    unsigned ip = 0;
    if (!parseIpv4(l, ip)) return false;
    // 取出首两字节判断回环与私网段
    unsigned a = ip >> 24, b = (ip >> 16) & 0xFF;
    return a == 127 || a == 10 || (a == 172 && b >= 16 && b <= 31) || (a == 192 && b == 168);
}
// validLabUrl：校验 PAC URL 为 http:// 或 https://、≤512 字符、无空白与 userinfo，主机在隔离靶场范围内。
bool validLabUrl(const std::string& u, std::string& why) {
    if (u.size() > 512) { why = "too long"; return false; }
    // 只接受 http/https scheme，其余（file://、ftp:// 等）拒绝
    size_t p = u.compare(0, 7, "http://") == 0 ? 7 : (u.compare(0, 8, "https://") == 0 ? 8 : 0);
    if (!p) { why = "scheme must be http:// or https://"; return false; }
    for (unsigned char ch : u)
        if (ch <= 0x20 || ch >= 0x7f) { why = "whitespace or control char"; return false; }
    if (u.find('@') != std::string::npos) { why = "userinfo not allowed"; return false; }
    // 提取 authority（第一个 '/' 之前），拒绝查询串或片段进入 authority
    size_t slash = u.find('/', p);
    std::string authority = u.substr(p, slash == std::string::npos ? std::string::npos : slash - p);
    if (authority.empty() || authority.find('?') != std::string::npos || authority.find('#') != std::string::npos) {
        why = "missing or malformed authority"; return false;
    }
    // 可带一个 :port；仅支持 IPv4/主机名形式（IPv6 字面量不在本卡范围）
    std::string host = authority;
    size_t colon = authority.rfind(':');
    if (colon != std::string::npos) {
        host = authority.substr(0, colon);
        std::string ps = authority.substr(colon + 1);
        if (ps.empty() || ps.size() > 5) { why = "invalid port"; return false; }
        for (char ch : ps) if (ch < '0' || ch > '9') { why = "invalid port"; return false; }
        unsigned port = static_cast<unsigned>(std::strtoul(ps.c_str(), nullptr, 10));
        if (port < 1 || port > 65535) { why = "port out of range"; return false; }
    }
    if (!validHostName(host) || !isLabHost(host)) { why = "host must be loopback/private/.test"; return false; }
    return true;
}
// classifyWinHttpError：把 WinHTTP 错误码映射为 CardError；networkDefault 为 true 时未知错误归 E_NET，否则归 E_INTERNAL。
CardError classifyWinHttpError(DWORD e, const std::string& ctx, bool networkDefault = true) {
    // 明确可分类的错误码优先判断：超时、登录失败、安全失败
    if (e == ERROR_WINHTTP_TIMEOUT) return CardError(2, "E_TIMEOUT", ctx + ": " + winErr(e));
    if (e == ERROR_WINHTTP_LOGIN_FAILURE) return CardError(4, "E_AUTH", ctx + ": " + winErr(e));
    if (e == ERROR_WINHTTP_SECURE_FAILURE) return CardError(3, "E_VERIFY", ctx + ": " + winErr(e));
    // 连接、解析、服务端响应格式与协议方案类错误归 E_NET
    if (e == ERROR_WINHTTP_CANNOT_CONNECT || e == ERROR_WINHTTP_CONNECTION_ERROR ||
        e == ERROR_WINHTTP_NAME_NOT_RESOLVED || e == ERROR_WINHTTP_INVALID_SERVER_RESPONSE ||
        e == ERROR_WINHTTP_UNRECOGNIZED_SCHEME || e == ERROR_WINHTTP_AUTODETECTION_FAILED ||
        e == ERROR_WINHTTP_UNABLE_TO_DOWNLOAD_SCRIPT)
        return CardError(2, "E_NET", ctx + ": " + winErr(e));
    // 其余错误按调用点选择 E_NET 或 E_INTERNAL，均退出 2
    return networkDefault ? CardError(2, "E_NET", ctx + ": " + winErr(e))
                          : CardError(2, "E_INTERNAL", ctx + ": " + winErr(e));
}
// throwForHttpStatus：非 2xx 且非 407 的状态码按 D02 第 5.2 节映射为 CardError 并抛出。
void throwForHttpStatus(DWORD status, const std::string& remote) {
    int code = 2;
    const char* sc = "E_INTERNAL";
    if (status == 400) { code = 1; sc = "E_ARG"; }
    else if (status == 401 || status == 403) { code = 4; sc = "E_AUTH"; }
    else if (status == 404) { code = 1; sc = "E_NOT_FOUND"; }
    else if (status == 409) { code = 3; sc = "E_FRAG"; }
    else if (status == 413) { code = 3; sc = "E_FRAME"; }
    else if (status == 429) { code = 2; sc = "E_RATE_LIMIT"; }
    throw CardError(code, sc, "unexpected HTTP status " + std::to_string(status) + " from " + remote);
}
```
条件：见卡头前提；本段为纯本地字符串/位运算校验，不访问网络或系统代理配置；`classifyWinHttpError` 仅返回异常对象，由调用方 `throw` 并由 `main` 写 `fatal` 日志。
检测/噪声：无独立行为，随主流程（配置校验、代理设置与请求错误分支）触发；不产生文件或网络事件。

### 4. UTF-8 校验与最小严格 JSON 读取器

本段先按 RFC 3629 校验配置文件文本的 UTF-8 合法性，再以 `JsonParser` 实现 RFC 8259 子集解析器：支持顶层对象、嵌套对象/数组语法校验、字符串转义（含 `\uXXXX` 代理对）、数字词法与 `true`/`false`/`null`；拒绝 BOM（由调用方检查）、重复顶层键、尾随内容、超 64 层嵌套。顶层字段保存为 `JVal`（字符串/数字/布尔/空/对象/数组），供配置合并时区分类型不足。

```cpp
// WinHTTP系统代理认证链.cpp 第 4/13 段：UTF-8 校验与最小严格 JSON 读取器
// validUtf8：按 RFC 3629 校验完整 UTF-8，拒绝截断序列、续字节非法、过长编码、超 U+10FFFF 与代理项码点。
bool validUtf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }  // ASCII 单字节
        // 由首字节高位确定 2/3/4 字节序列长度；其余模式非法
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 :
                   (c & 0xF8) == 0xF0 ? 4 : 0;
        if (!n || i + n > s.size()) return false;
        // 续字节必须形如 10xxxxxx，同时拼出码点
        unsigned int cp = c & (0x7F >> n);
        for (size_t k = 1; k < n; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (d & 0x3F);
        }
        // 拒绝过长编码、越界码点与 UTF-16 代理区
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) || (n == 4 && cp < 0x10000) ||
            cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += n;
    }
    return true;
}
// JVal：JSON 顶层字段值类型；text 仅在 KString 保存解码后字符串、KNumber 保存原始数字文本。
struct JVal {
    enum Kind { KString, KNumber, KBool, KNull, KObject, KArray } kind = KNull;
    std::string text;
};
// JsonParser：只保留顶层对象字段的严格 JSON 解析器；持有文本引用，游标 p_ 前移，嵌套值只校验语法。
class JsonParser {
public:
    explicit JsonParser(const std::string& text) : s_(text) {}
    // parseRootObject：解析完整文档并要求顶层为对象；重复键、语法错或尾随内容返回 false 并写入 why。
    bool parseRootObject(std::map<std::string, JVal>& out, std::string& why);
private:
    const std::string& s_;
    size_t p_ = 0;
    int depth_ = 0;  // 递归深度计数，超过 64 层即拒绝，避免栈耗尽
    // ws：跳过 RFC 8259 允许的空白（空格、制表、回车、换行），不吞其它字符。
    void ws() { while (p_ < s_.size() && (s_[p_] == ' ' || s_[p_] == '\t' || s_[p_] == '\r' || s_[p_] == '\n')) ++p_; }
    // hex4：读取 4 位十六进制码元；不足 4 位或遇非十六进制字符返回 false。
    bool hex4(unsigned int& out) {
        if (p_ + 4 > s_.size()) return false;
        out = 0;
        for (int k = 0; k < 4; ++k) {
            char c = s_[p_++];
            int d = (c >= '0' && c <= '9') ? c - '0' :
                    (c >= 'a' && c <= 'f') ? c - 'a' + 10 :
                    (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
            if (d < 0) return false;
            out = (out << 4) | static_cast<unsigned int>(d);
        }
        return true;
    }
    // appendUtf8：把已排除代理项的码点编码为 1–4 字节 UTF-8 追加到 out。
    static void appendUtf8(std::string& out, unsigned int cp) {
        unsigned int n = cp <= 0x7F ? 1 : cp <= 0x7FF ? 2 : cp <= 0xFFFF ? 3 : 4;
        // 先追加后续字节的 10xxxxxx 形式，再追加首字节
        for (unsigned int k = 1; k < n; ++k)
            out += static_cast<char>(0x80 | ((cp >> (6 * (n - 1 - k))) & 0x3F));
        out += static_cast<char>((n == 1 ? 0 : (0xFF << (8 - n)) & 0xFF) | (cp >> (6 * (n - 1))));
    }
    // parseString：解析双引号 JSON 字符串并解码转义；未闭合、原始控制字符、非法转义或孤立代理项返回 false。
    bool parseString(std::string& out) {
        if (p_ >= s_.size() || s_[p_++] != '"') return false;
        out.clear();
        while (p_ < s_.size()) {
            unsigned char c = static_cast<unsigned char>(s_[p_++]);
            if (c == '"') return true;
            if (c < 0x20) return false;  // 原始控制字符非法
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (p_ >= s_.size()) return false;
            // 反斜杠后必须跟合法转义类型字符
            char e = s_[p_++];
            switch (e) {
                case '"': out += '"'; break; case '\\': out += '\\'; break;
                case '/': out += '/'; break; case 'b': out += '\b'; break;
                case 'f': out += '\f'; break; case 'n': out += '\n'; break;
                case 'r': out += '\r'; break; case 't': out += '\t'; break;
                case 'u': {
                    unsigned int cp = 0;
                    if (!hex4(cp)) return false;
                    // 高代理后必须紧跟 \uXXXX 低代理，合并为补充平面码点
                    if (cp >= 0xD800 && cp <= 0xDBFF) {
                        if (p_ + 2 > s_.size() || s_[p_] != '\\' || s_[p_ + 1] != 'u') return false;
                        p_ += 2; unsigned int lo = 0;
                        if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;  // 孤立低代理非法
                    appendUtf8(out, cp);
                    break;
                }
                default: return false;
            }
        }
        return false;
    }
```
```cpp
    // WinHTTP系统代理认证链.cpp 第 4/13 段（续）：JSON 数字词法、字面量与顶层对象解析
    // parseNumber：按 RFC 8259 校验数字词法并保存原始文本；禁止前导零、空小数与空指数。
    bool parseNumber(std::string& out) {
        size_t start = p_;
        if (p_ < s_.size() && s_[p_] == '-') ++p_;
        if (p_ < s_.size() && s_[p_] == '0') ++p_;
        else {
            // 非 0 开头必须有至少一位数字
            if (p_ >= s_.size() || s_[p_] < '1' || s_[p_] > '9') return false;
            while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_;
        }
        // 可选小数部分
        if (p_ < s_.size() && s_[p_] == '.') {
            ++p_;
            if (p_ >= s_.size() || s_[p_] < '0' || s_[p_] > '9') return false;
            while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_;
        }
        // 可选指数部分
        if (p_ < s_.size() && (s_[p_] == 'e' || s_[p_] == 'E')) {
            ++p_;
            if (p_ < s_.size() && (s_[p_] == '+' || s_[p_] == '-')) ++p_;
            if (p_ >= s_.size() || s_[p_] < '0' || s_[p_] > '9') return false;
            while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_;
        }
        out = s_.substr(start, p_ - start);
        return true;
    }
    // lit：在游标处匹配 true/false/null 字面量；成功时前移对应长度并返回 true。
    bool lit(const char* v) {
        size_t n = std::strlen(v);
        if (s_.compare(p_, n, v) != 0) return false;
        p_ += n;
        return true;
    }
    // parseValue：解析任意 JSON 值；嵌套对象/数组仅校验语法，不保留内容；depth 超过 64 返回 false。
    bool parseValue(JVal& out) {
        if (++depth_ > 64) return false;
        ws();
        bool ok = false;
        if (p_ < s_.size()) {
            char c = s_[p_];
            if (c == '"') { out.kind = JVal::KString; ok = parseString(out.text); }
            else if (c == '{') {
                // 嵌套对象：逐对解析键与值，不查重（只做语法校验）
                ++p_; ws(); out.kind = JVal::KObject;
                if (p_ < s_.size() && s_[p_] == '}') { ++p_; ok = true; }
                else for (;;) {
                    std::string key; JVal child; ws();
                    if (!parseString(key)) break;
                    ws(); if (p_ >= s_.size() || s_[p_++] != ':') break;
                    if (!parseValue(child)) break;
                    ws(); if (p_ >= s_.size()) break;
                    if (s_[p_] == ',') { ++p_; continue; }
                    if (s_[p_] == '}') { ++p_; ok = true; break; }
                    break;
                }
            } else if (c == '[') {
                // 嵌套数组：逐项解析值，逗号分隔
                ++p_; ws(); out.kind = JVal::KArray;
                if (p_ < s_.size() && s_[p_] == ']') { ++p_; ok = true; }
                else for (;;) {
                    JVal child;
                    if (!parseValue(child)) break;
                    ws(); if (p_ >= s_.size()) break;
                    if (s_[p_] == ',') { ++p_; continue; }
                    if (s_[p_] == ']') { ++p_; ok = true; break; }
                    break;
                }
            } else if (c == 't') { out.kind = JVal::KBool; ok = lit("true"); }
            else if (c == 'f') { out.kind = JVal::KBool; ok = lit("false"); }
            else if (c == 'n') { out.kind = JVal::KNull; ok = lit("null"); }
            else if (c == '-' || (c >= '0' && c <= '9')) { out.kind = JVal::KNumber; ok = parseNumber(out.text); }
        }
        --depth_;
        return ok;
    }
};
// parseRootObject：顶层必须是对象；重复键、缺失冒号/括号或尾随内容返回 false 并写 why。
bool JsonParser::parseRootObject(std::map<std::string, JVal>& out, std::string& why) {
    out.clear();
    ws();
    if (p_ >= s_.size() || s_[p_] != '{') { why = "top-level value is not an object"; return false; }
    ++p_; ws();
    // 空对象直接接受
    if (p_ < s_.size() && s_[p_] == '}') {
        ++p_; ws();
        if (p_ != s_.size()) { why = "trailing content after object"; return false; }
        return true;
    }
    for (;;) {
        std::string key; JVal v; ws();
        if (!parseString(key)) { why = "invalid object key"; return false; }
        // 顶层重复键按 E_JSON 拒绝
        if (out.find(key) != out.end()) { why = "duplicate key: " + key; return false; }
        ws();
        if (p_ >= s_.size() || s_[p_++] != ':') { why = "missing colon after key"; return false; }
        if (!parseValue(v)) { why = "invalid value for key " + key; return false; }
        out.emplace(key, std::move(v));
        ws();
        if (p_ >= s_.size()) { why = "unterminated object"; return false; }
        if (s_[p_] == ',') { ++p_; continue; }
        if (s_[p_] == '}') { ++p_; break; }
        why = "expected comma or closing brace"; return false;
    }
    ws();
    if (p_ != s_.size()) { why = "trailing content after object"; return false; }
    return true;
}
```
条件：见卡头前提；本段为纯内存解析，输入已由 `readConfigFile` 限制在 1 MiB 内并排除 UTF-8 BOM。
检测/噪声：无独立行为，随主流程（配置加载）触发；不产生文件、进程或网络事件。

### 5. 配置结构、校验与命令行解析

本段定义 `CliOptions`（命令行选项与 `--config` 路径）、`Config`（合并后的运行配置）与 `validateConfig`，并由 `parseArgs` 解析命令行：值选项映射到 JSON 字段名，标志位单独保存；未知参数、缺值或 `--config` 空值立即退出 1（`E_ARG`）。`validateConfig` 校验主机范围、端口/重试范围、PAC URL、凭据成对与可打印性以及日志级别枚举。

```cpp
// WinHTTP系统代理认证链.cpp 第 5/13 段：配置结构、校验与命令行解析
// CliOptions：命令行专用结构；values 以 JSON 字段名为键暂存值，优先级高于环境变量与 JSON。
struct CliOptions {
    std::map<std::string, std::string> values;
    std::string configPath;
    bool configExplicit = false, help = false, selftest = false;
    bool forceStatic = false, labDirectFallback = false;
};
// Config：四层合并并校验后的运行配置；凭据字段仅运行时注入，不落日志。
struct Config {
    std::string c2Host;
    std::string proxyPacUrl;
    std::string proxyHost;
    unsigned proxyPort = 8080;
    std::string proxyUser;
    std::string proxyPass;
    unsigned maxAuthRetries = 2;
    std::string logLevel = "INFO";
    bool forceStatic = false;        // --force-static：跳过系统 IE 配置直接使用静态代理
    bool labDirectFallback = false;  // --lab-direct-fallback：无代理或 12015 时仅靶场直连
};
// parseArgs：解析命令行；未知参数、缺值或 --config 空值抛 CardError(1,"E_ARG")；--help 优先由 run 处理。
CliOptions parseArgs(int argc, char** argv) {
    CliOptions o;
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        // 需要值的选项统一取下一个 argv，缺失即参数错误
        auto need = [&]() -> std::string {
            if (i + 1 >= argc) throw CardError(1, "E_ARG", "missing value for " + a);
            return argv[++i];
        };
        if (a == "--help") o.help = true;
        else if (a == "--selftest") o.selftest = true;
        else if (a == "--force-static") o.forceStatic = true;
        else if (a == "--lab-direct-fallback") o.labDirectFallback = true;
        else if (a == "--config") {
            o.configPath = need();
            if (o.configPath.empty()) throw CardError(1, "E_ARG", "--config requires a non-empty path");
            o.configExplicit = true;
        }
        else if (a == "--c2-host") o.values["c2_host"] = need();
        else if (a == "--proxy-pac-url") o.values["proxy_pac_url"] = need();
        else if (a == "--proxy-host") o.values["proxy_host"] = need();
        else if (a == "--proxy-port") o.values["proxy_port"] = need();
        else if (a == "--max-auth-retries") o.values["max_auth_retries"] = need();
        else if (a == "--log-level") o.values["log_level"] = need();
        // 凭据不接受命令行参数（进程列表可见），这里也不提供 --proxy-user/--proxy-pass
        else throw CardError(1, "E_ARG", "unknown argument: " + a);
    }
    return o;
}
// validateConfig：合并后的最终校验；格式/范围/凭据问题退出 1（E_ARG），不发起任何网络调用。
void validateConfig(const Config& c) {
    // 目标主机只允许回环、私网或 .test 测试域名
    if (!validHostName(c.c2Host) || !isLabHost(c.c2Host))
        throw CardError(1, "E_ARG", "c2_host must be loopback/private/.test host without scheme or port");
    // 静态代理主机允许为空（表示不配置静态代理），非空时同样限定在隔离靶场
    if (!c.proxyHost.empty() && (!validHostName(c.proxyHost) || !isLabHost(c.proxyHost)))
        throw CardError(1, "E_ARG", "proxy_host must be empty or loopback/private/.test host");
    if (c.proxyPort < 1 || c.proxyPort > 65535)
        throw CardError(1, "E_ARG", "proxy_port out of range 1-65535");
    if (c.maxAuthRetries < 1 || c.maxAuthRetries > 5)
        throw CardError(1, "E_ARG", "max_auth_retries out of range 1-5");
    // PAC URL 非空时必须是隔离靶场内的 http(s) 地址
    if (!c.proxyPacUrl.empty()) {
        std::string why;
        if (!validLabUrl(c.proxyPacUrl, why))
            throw CardError(1, "E_ARG", "proxy_pac_url invalid: " + why);
    }
    // 凭据必须成对出现，且只允许可打印 ASCII，避免头注入与编码问题
    if (c.proxyUser.empty() != c.proxyPass.empty())
        throw CardError(1, "E_ARG", "proxy_user and proxy_pass must be set together");
    if (!c.proxyUser.empty()) {
        if (c.proxyUser.size() > 128 || c.proxyPass.size() > 256)
            throw CardError(1, "E_ARG", "proxy credentials exceed length limit");
        for (unsigned char ch : c.proxyUser)
            if (ch < 0x20 || ch > 0x7e) throw CardError(1, "E_ARG", "proxy_user must be printable ASCII");
        for (unsigned char ch : c.proxyPass)
            if (ch < 0x20 || ch > 0x7e) throw CardError(1, "E_ARG", "proxy_pass must be printable ASCII");
    }
    if (levelOf(c.logLevel.c_str()) < 0)
        throw CardError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
}
```
条件：见卡头前提；本段只处理内存中的命令行与配置值，不读取系统代理、不访问注册表；`--lab-direct-fallback` 与 `--force-static` 仅由命令行设置。
检测/噪声：无独立行为，随主流程（配置加载）触发；不产生文件、进程或网络事件。

### 6. 配置文件读取与四层配置合并

本段实现 `readConfigFile`（用 `CreateFileW`/`ReadFile` 读 ≤1 MiB，区分默认路径缺失与显式路径缺失、拒绝访问、BOM、非法 UTF-8、JSON 语法错误）以及 `resolveString`/`resolveCredential`/`resolveUint`/`loadConfig`：严格按 `命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏` 合并，JSON 字段类型不符或环境变量数字解析失败归 `E_VERIFY`，范围越界与格式非法归 `E_ARG`。凭据只接受环境变量与未入库 JSON，不读命令行与宏；日志只记录是否设置。

```cpp
// WinHTTP系统代理认证链.cpp 第 6/13 段：配置文件读取与四层配置合并
// readConfigFile：读取并解析 JSON 配置；默认路径缺失返回 false 并记 WARN，显式路径缺失退出 1，拒绝访问退出 4。
bool readConfigFile(const std::string& path, bool explicitPath, std::map<std::string, JVal>& fields) {
    fields.clear();
    if (path.size() > 260) throw CardError(1, "E_ARG", "config path exceeds 260 characters");
    std::wstring wp = toWide(path);
    if (wp.empty()) throw CardError(1, "E_ARG", "config path is empty or not valid UTF-8");
    // 以 CreateFileW 打开，便于区分文件不存在（1/跳过）与拒绝访问（4）
    HANDLE h = CreateFileW(wp.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING,
                           FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (explicitPath) throw CardError(1, "E_ARG", "config file not found: " + path);
            emitLog(2, "config.missing", 0, "default config not found; using defaults and environment");
            return false;
        }
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config file access denied: " + path);
        throw CardError(1, "E_ARG", "config file open failed: " + winErr(e));
    }
    // 循环读取，累计超过 1 MiB 即按 E_JSON 拒绝
    std::string data;
    char buf[4096];
    for (;;) {
        DWORD n = 0;
        if (!ReadFile(h, buf, sizeof(buf), &n, nullptr)) {
            DWORD e = GetLastError();
            CloseHandle(h);
            throw CardError(1, "E_ARG", "config file read failed: " + winErr(e));
        }
        if (n == 0) break;
        if (data.size() + n > kMaxConfigBytes) {
            CloseHandle(h);
            throw CardError(3, "E_JSON", "config file exceeds 1 MiB");
        }
        data.append(buf, n);
    }
    CloseHandle(h);
    // 拒绝 UTF-8 BOM 与非法 UTF-8，再交给严格 JSON 解析器
    if (data.size() >= 3 && static_cast<unsigned char>(data[0]) == 0xEF &&
        static_cast<unsigned char>(data[1]) == 0xBB && static_cast<unsigned char>(data[2]) == 0xBF)
        throw CardError(3, "E_JSON", "config must not contain UTF-8 BOM");
    if (!validUtf8(data)) throw CardError(3, "E_JSON", "config is not valid UTF-8");
    JsonParser parser(data);
    std::string why;
    if (!parser.parseRootObject(fields, why))
        throw CardError(3, "E_JSON", "config JSON invalid: " + why);
    return true;
}
// resolveString：按 命令行 > 环境变量 > JSON 字符串 > 默认值 取字符串字段；JSON 非字符串归 E_VERIFY。
std::string resolveString(const CliOptions& cli, const std::map<std::string, JVal>& json,
                          const std::string& key, const char* envName, const std::string& fallback) {
    // 1) 命令行最优先
    auto c = cli.values.find(key);
    if (c != cli.values.end()) return c->second;
    // 2) 环境变量；空串视为未设置，避免空环境变量覆盖 JSON 与默认值
    if (const char* e = std::getenv(envName); e && *e) return std::string(e);
    // 3) JSON 字段，只接受字符串类型
    auto j = json.find(key);
    if (j != json.end()) {
        if (j->second.kind != JVal::KString)
            throw CardError(3, "E_VERIFY", key + " must be a JSON string");
        return j->second.text;
    }
    // 4) 编译期默认宏（调用方传入）
    return fallback;
}
// resolveCredential：凭据只从 CSKF_* 环境变量或未入库 JSON 读取；无命令行、无编译期默认宏、空串视为未设置。
std::string resolveCredential(const std::map<std::string, JVal>& json, const std::string& key, const char* envName) {
    if (const char* e = std::getenv(envName); e && *e) return std::string(e);
    auto j = json.find(key);
    if (j != json.end()) {
        if (j->second.kind != JVal::KString)
            throw CardError(3, "E_VERIFY", key + " must be a JSON string");
        return j->second.text;
    }
    return std::string();
}
// resolveUint：按四层优先级取无符号十进制整数并校验范围；CLI 解析失败退出 1，环境变量/JSON 解析失败退出 3。
unsigned resolveUint(const CliOptions& cli, const std::map<std::string, JVal>& json,
                     const std::string& key, const char* envName, unsigned fallback,
                     unsigned lo, unsigned hi) {
    std::string raw;
    bool fromCli = false;
    // 1) 命令行；2) 环境变量；3) JSON 数字；都没有则用默认宏
    auto c = cli.values.find(key);
    if (c != cli.values.end()) { raw = c->second; fromCli = true; }
    else if (const char* e = std::getenv(envName); e && *e) raw = e;
    else {
        auto j = json.find(key);
        if (j == json.end()) return fallback;
        if (j->second.kind != JVal::KNumber)
            throw CardError(3, "E_VERIFY", key + " must be a JSON number");
        raw = j->second.text;
    }
    // 严格十进制无符号整数：拒绝空串、符号、小数点、指数、十六进制与超长串
    auto bad = [&](const std::string& why) {
        throw CardError(fromCli ? 1 : 3, fromCli ? "E_ARG" : "E_VERIFY", key + " " + why);
    };
    if (raw.empty() || raw.size() > 10) bad("must be a decimal unsigned integer");
    unsigned long long v = 0;
    for (char ch : raw) {
        if (ch < '0' || ch > '9') bad("must be a decimal unsigned integer");
        v = v * 10 + static_cast<unsigned>(ch - '0');
    }
    if (v < lo || v > hi)
        throw CardError(1, "E_ARG", key + " out of range " + std::to_string(lo) + "-" + std::to_string(hi));
    return static_cast<unsigned>(v);
}
// loadConfig：定位配置文件、读取、四层合并、校验并设置全局日志级别；返回最终 Config 或抛 CardError。
Config loadConfig(const CliOptions& cli) {
    // 配置路径：--config > CSKF_CONFIG > 编译默认 ./cskf.json；前两者标记为显式
    std::string path = cli.configPath;
    bool explicitPath = cli.configExplicit;
    if (path.empty()) {
        if (const char* e = std::getenv("CSKF_CONFIG"); e && *e) { path = e; explicitPath = true; }
        else path = CSKF_CONFIG_DEFAULT;
    }
    std::map<std::string, JVal> json;
    readConfigFile(path, explicitPath, json);
    // 先解析日志级别，保证后续字段校验失败时也能按配置阈值输出日志
    Config c;
    c.logLevel = resolveString(cli, json, "log_level", "CSKF_LOG_LEVEL", CSKF_LOG_LEVEL_DEFAULT);
    int lv = levelOf(c.logLevel.c_str());
    if (lv < 0) throw CardError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    g_logLevel = lv;
    // 未知字段只记一次计数警告，不打印字段值，避免泄漏任意配置内容
    static const char* kKnown[] = {"c2_host", "proxy_pac_url", "proxy_host", "proxy_port",
                                   "proxy_user", "proxy_pass", "max_auth_retries", "log_level"};
    int unknown = 0;
    for (const auto& kv : json) {
        bool ok = false;
        for (const char* k : kKnown) if (kv.first == k) { ok = true; break; }
        if (!ok) ++unknown;
    }
    if (unknown > 0)
        emitLog(2, "config.unknown_fields", 0, "ignored unknown config fields: " + std::to_string(unknown));
    // 逐字段合并：字符串、端口、重试次数、凭据与命令行标志
    c.c2Host = resolveString(cli, json, "c2_host", "CSKF_C2_HOST", CSKF_C2_HOST_DEFAULT);
    c.proxyPacUrl = resolveString(cli, json, "proxy_pac_url", "CSKF_PROXY_PAC_URL", CSKF_PROXY_PAC_URL_DEFAULT);
    c.proxyHost = resolveString(cli, json, "proxy_host", "CSKF_PROXY_HOST", CSKF_PROXY_HOST_DEFAULT);
    c.proxyPort = resolveUint(cli, json, "proxy_port", "CSKF_PROXY_PORT",
                              static_cast<unsigned>(CSKF_PROXY_PORT_DEFAULT), 1, 65535);
    c.maxAuthRetries = resolveUint(cli, json, "max_auth_retries", "CSKF_MAX_AUTH_RETRIES",
                                   static_cast<unsigned>(CSKF_MAX_AUTH_RETRIES_DEFAULT), 1, 5);
    c.proxyUser = resolveCredential(json, "proxy_user", "CSKF_PROXY_USER");
    c.proxyPass = resolveCredential(json, "proxy_pass", "CSKF_PROXY_PASS");
    c.forceStatic = cli.forceStatic;
    c.labDirectFallback = cli.labDirectFallback;
    validateConfig(c);
    // 记录合并结果：凭据只显示 ***/empty，PAC URL 只显示 set/empty；不打印配置原文
    emitLog(1, "config.loaded", 0, "config loaded: c2_host=" + c.c2Host +
        " proxy_pac_url=" + (c.proxyPacUrl.empty() ? "empty" : "set") +
        " proxy_host=" + (c.proxyHost.empty() ? "empty" : c.proxyHost) +
        " proxy_port=" + std::to_string(c.proxyPort) +
        " max_auth_retries=" + std::to_string(c.maxAuthRetries) +
        " proxy_user=" + (c.proxyUser.empty() ? "empty" : "***") +
        " proxy_pass=" + (c.proxyPass.empty() ? "empty" : "***") +
        " force_static=" + (c.forceStatic ? "1" : "0") +
        " lab_direct_fallback=" + (c.labDirectFallback ? "1" : "0") +
        " log_level=" + c.logLevel);
    return c;
}
```
条件：见卡头前提；本段另需配置路径可读（拒绝访问按 `E_PERM` 退出 4）；默认 `./cskf.json` 缺失时跳过文件层；`CSKF_PROXY_USER`/`CSKF_PROXY_PASS` 仅当前会话临时设置。
检测/噪声：读取配置文件只产生本地 `CreateFileW`/`ReadFile` 调用（Sysmon 11 FileCreate 仅新建时可见，读取本身通常不记）；`config.loaded` 与 `config.unknown_fields` 为程序自产日志，不含凭据与配置原文。

### 7. WinHTTP 句柄与代理信息 RAII、IE 代理配置读取

本段定义三类 RAII 守卫：`WinHttpCloser` 关闭会话/连接/请求句柄，`ProxyInfoGuard` 在析构时用 `GlobalFree` 释放 `WINHTTP_PROXY_INFO` 中由 `WinHttpGetProxyForUrl` 分配的 `lpszProxy`/`lpszProxyBypass`，`IeProxyGuard` 释放 `WinHttpGetIEProxyConfigForCurrentUser` 返回的三个字符串；并提供 `fetchIeProxyConfig` 封装读取调用，失败时返回错误码由调用方决定回退静态代理。

```cpp
// WinHTTP系统代理认证链.cpp 第 7/13 段：WinHTTP 句柄与代理信息 RAII、IE 代理配置读取
// WinHttpCloser：独占一个 HINTERNET 句柄，析构或 reset 时调用 WinHttpCloseHandle；禁止拷贝防止重复关闭。
struct WinHttpCloser {
    HINTERNET h = nullptr;
    WinHttpCloser() = default;
    WinHttpCloser(const WinHttpCloser&) = delete;
    WinHttpCloser& operator=(const WinHttpCloser&) = delete;
    ~WinHttpCloser() { reset(); }
    // reset：关闭当前句柄并置空，可重复调用；用于连接/请求重建（直连回退）与会话收尾。
    void reset() {
        if (h) { WinHttpCloseHandle(h); h = nullptr; }
    }
};
// ProxyInfoGuard：持有 WINHTTP_PROXY_INFO；owns 为真时表示字符串由 WinHttpGetProxyForUrl 用 GlobalAlloc 分配。
struct ProxyInfoGuard {
    WINHTTP_PROXY_INFO info{};
    bool owns = false;
    ~ProxyInfoGuard() { release(); }
    // release：用 GlobalFree 释放 API 分配的字符串并清零结构；两指针为 NULL 时 GlobalFree 返回 NULL，无副作用。
    void release() {
        if (owns) {
            if (info.lpszProxy) GlobalFree(info.lpszProxy);
            if (info.lpszProxyBypass) GlobalFree(info.lpszProxyBypass);
        }
        info = WINHTTP_PROXY_INFO{};
        owns = false;
    }
};
// IeProxyGuard：持有当前用户 IE 代理配置；析构时逐个 GlobalFree API 分配的 PAC URL、静态代理与绕过列表。
struct IeProxyGuard {
    WINHTTP_CURRENT_USER_IE_PROXY_CONFIG cfg{};
    ~IeProxyGuard() {
        // 三个 LPWSTR 字段均由 API 分配，必须用 GlobalFree 释放，不能 free/delete
        if (cfg.lpszAutoConfigUrl) GlobalFree(cfg.lpszAutoConfigUrl);
        if (cfg.lpszProxy) GlobalFree(cfg.lpszProxy);
        if (cfg.lpszProxyBypass) GlobalFree(cfg.lpszProxyBypass);
    }
};
// fetchIeProxyConfig：调用 WinHttpGetIEProxyConfigForCurrentUser；成功返回 true，失败返回 false 并在 err 写入 GetLastError。
bool fetchIeProxyConfig(IeProxyGuard& ie, DWORD& err) {
    err = 0;
    if (WinHttpGetIEProxyConfigForCurrentUser(&ie.cfg)) return true;
    err = GetLastError();
    return false;
}
```
条件：见卡头前提；本段只做句柄/内存生命周期管理与本地 IE 代理配置读取，`WinHttpGetIEProxyConfigForCurrentUser` 读取当前用户配置而非修改它；`--selftest` 不调用本段任何函数。
检测/噪声：`WinHttpGetIEProxyConfigForCurrentUser` 读取当前用户 WinINet/IE 代理设置（`AutoDetect`/`AutoConfigURL`/`ProxyServer`），不发起网络请求；无独立网络侧事件，仅在代理配置非默认的靶机上产生一次本地 API 读取。

### 8. 会话创建、静态代理与直连代理应用

本段实现 `openSession`（以 `WINHTTP_ACCESS_TYPE_NO_PROXY` 打开会话并设置四类超时）、`applyProxyInfo`（对会话句柄调用 `WinHttpSetOption(WINHTTP_OPTION_PROXY, ...)`，失败归 `E_INTERNAL`）、`applyStaticProxy`（构造静态 `WINHTTP_PROXY_INFO{ WINHTTP_ACCESS_TYPE_NAMED_PROXY, L"<PROXY_HOST>:<PROXY_PORT>" }`，`<PROXY_HOST>` 为空时返回 false）与 `applyDirectProxy`（设置 `WINHTTP_ACCESS_TYPE_NO_PROXY` 供靶场显式直连回退）。

```cpp
// WinHTTP系统代理认证链.cpp 第 8/13 段：会话创建、静态代理与直连代理应用
// openSession：以 NO_PROXY 打开 WinHTTP 会话并设置解析/连接/发送/接收超时；失败抛 CardError(2)。
HINTERNET openSession() {
    // 用 WINHTTP_ACCESS_TYPE_NO_PROXY 打开，避免系统自动代理绕过本卡的显式代理设置与日志
    HINTERNET h = WinHttpOpen(L"CSKF-Lab-WinHTTP-Proxy/1.0", WINHTTP_ACCESS_TYPE_NO_PROXY,
                              WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0);
    if (!h) throw classifyWinHttpError(GetLastError(), "WinHttpOpen", false);
    // 统一超时，避免 WPAD 不可达或代理挂起导致进程长时间阻塞
    if (!WinHttpSetTimeouts(h, kResolveTimeoutMs, kConnectTimeoutMs, kSendTimeoutMs, kReceiveTimeoutMs)) {
        DWORD e = GetLastError();
        WinHttpCloseHandle(h);
        throw classifyWinHttpError(e, "WinHttpSetTimeouts", false);
    }
    return h;
}
// applyProxyInfo：在会话句柄上设置 WINHTTP_OPTION_PROXY；WinHTTP 会复制结构及字符串，调用返回后源结构可释放。
void applyProxyInfo(HINTERNET hSession, const WINHTTP_PROXY_INFO& info, const char* tag) {
    if (!WinHttpSetOption(hSession, WINHTTP_OPTION_PROXY,
                          const_cast<WINHTTP_PROXY_INFO*>(&info), sizeof(info))) {
        DWORD e = GetLastError();
        throw CardError(2, "E_INTERNAL",
                        std::string("WinHttpSetOption(WINHTTP_OPTION_PROXY,") + tag + ") failed: " + winErr(e));
    }
}
// applyStaticProxy：按 <PROXY_HOST>:<PROXY_PORT> 构造静态代理并应用；proxyHost 为空表示无静态代理，返回 false。
bool applyStaticProxy(HINTERNET hSession, const Config& cfg) {
    if (cfg.proxyHost.empty()) {
        emitLog(1, "proxy.static", 0, "static proxy not configured (proxy_host is empty)");
        return false;
    }
    // lpszProxy 只需在 WinHttpSetOption 调用期间有效（API 会复制），故栈上 wstring 即可
    std::wstring proxyW = toWide(cfg.proxyHost + ":" + std::to_string(cfg.proxyPort));
    if (proxyW.empty()) throw CardError(1, "E_ARG", "proxy_host cannot be converted to UTF-16");
    WINHTTP_PROXY_INFO info{};
    info.dwAccessType = WINHTTP_ACCESS_TYPE_NAMED_PROXY;
    info.lpszProxy = const_cast<LPWSTR>(proxyW.c_str());
    info.lpszProxyBypass = nullptr;  // 不绕过 <C2_HOST>，确保请求经过代理以便观察 407 与认证头
    applyProxyInfo(hSession, info, "static");
    emitLog(1, "proxy.static", 0, "static proxy applied: " + cfg.proxyHost + ":" + std::to_string(cfg.proxyPort));
    return true;
}
// applyDirectProxy：删除会话代理设置，切换为 WINHTTP_ACCESS_TYPE_NO_PROXY；仅在靶场显式允许的回退路径调用。
void applyDirectProxy(HINTERNET hSession) {
    WINHTTP_PROXY_INFO direct{};
    direct.dwAccessType = WINHTTP_ACCESS_TYPE_NO_PROXY;
    direct.lpszProxy = nullptr;
    direct.lpszProxyBypass = nullptr;
    applyProxyInfo(hSession, direct, "direct");
}
```
条件：见卡头前提；静态代理字符串仅由 `<PROXY_HOST>`、`<PROXY_PORT>` 组成且主机已在配置校验阶段限定为回环/私网/`.test`；直连切换只影响当前会话句柄。
检测/噪声：`WinHttpOpen` 不产生网络事件；使用静态代理后，后续 `WinHttpSendRequest` 会在 Windows 网络遥测中表现为客户端进程连接 `<PROXY_HOST>:<PROXY_PORT>`，而非直接连接 `<C2_HOST>`。

### 9. 自动代理（PAC/WPAD）解析与代理配置选择

本段实现 `resolveAndApplyAutoProxy` 与 `configureProxy`：`configureProxy` 在 `--force-static` 时直接走静态代理；否则调用 `WinHttpGetIEProxyConfigForCurrentUser`，记录 `fAutoDetect`/PAC/IE 静态代理/绕过列表是否存在，按 `fAutoDetect`、系统 PAC URL 或显式 `<PROXY_PAC_URL>` 决定自动路径；自动路径构造 `WINHTTP_AUTOPROXY_OPTIONS`（有 PAC URL 用 `WINHTTP_AUTOPROXY_CONFIG_URL`，否则 `WINHTTP_AUTOPROXY_AUTO_DETECT` + `WINHTTP_AUTO_DETECT_TYPE_DHCP | WINHTTP_AUTO_DETECT_TYPE_DNS_A`）并调用 `WinHttpGetProxyForUrl(hSession, L"http://<C2_HOST>/", ...)`，成功后 `WinHttpSetOption(WINHTTP_OPTION_PROXY, ...)`；失败则回退静态代理，静态代理也未配置时返回 `ProxyMode::None`。

```cpp
// WinHTTP系统代理认证链.cpp 第 9/13 段：自动代理（PAC/WPAD）解析与代理配置选择
// ProxyMode：代理配置来源，供日志与收尾判断；None 表示既无自动代理结果也未配置静态代理。
enum class ProxyMode { Auto, Static, None };
// proxyModeName：把 ProxyMode 转为日志短名。
const char* proxyModeName(ProxyMode m) {
    return m == ProxyMode::Auto ? "auto" : (m == ProxyMode::Static ? "static" : "direct");
}
// resolveAndApplyAutoProxy：按 PAC URL 或 WPAD 自动探测解析代理并设置 WINHTTP_OPTION_PROXY；失败返回 false 供调用方回退。
bool resolveAndApplyAutoProxy(HINTERNET hSession, const Config& cfg, const IeProxyGuard& ie,
                              const std::wstring& targetUrl) {
    // 选择 PAC URL：显式 <PROXY_PAC_URL> 优先，其次系统 IE 配置的 lpszAutoConfigUrl
    std::wstring pacW;
    if (!cfg.proxyPacUrl.empty()) pacW = toWide(cfg.proxyPacUrl);
    else if (ie.cfg.lpszAutoConfigUrl && *ie.cfg.lpszAutoConfigUrl) pacW = ie.cfg.lpszAutoConfigUrl;
    WINHTTP_AUTOPROXY_OPTIONS opts{};
    if (!pacW.empty()) {
        // 有 PAC URL：CONFIG_URL 模式；lpszAutoConfigUrl 必须在 WinHttpGetProxyForUrl 调用期间有效
        opts.dwFlags = WINHTTP_AUTOPROXY_CONFIG_URL;
        opts.lpszAutoConfigUrl = const_cast<LPWSTR>(pacW.c_str());
        opts.dwAutoDetectFlags = 0;
    } else {
        // 无 PAC URL：WPAD 自动发现，同时启用 DHCP 与 DNS-A 两种方式
        opts.dwFlags = WINHTTP_AUTOPROXY_AUTO_DETECT;
        opts.dwAutoDetectFlags = WINHTTP_AUTO_DETECT_TYPE_DHCP | WINHTTP_AUTO_DETECT_TYPE_DNS_A;
    }
    // 关闭自动登录：407 与凭据设置由本卡显式处理，便于观察 407→重发序列
    opts.fAutoLogonIfChallenged = FALSE;
    ProxyInfoGuard pi;
    if (!WinHttpGetProxyForUrl(hSession, targetUrl.c_str(), &opts, &pi.info)) {
        DWORD e = GetLastError();
        emitLog(2, "proxy.autoproxy_failed", 0,
                std::string("WinHttpGetProxyForUrl failed: mode=") + (pacW.empty() ? "autodetect" : "pac_url"),
                winErr(e));
        return false;
    }
    // 成功结果中的 lpszProxy/lpszProxyBypass 由 API 分配，交给 ProxyInfoGuard 用 GlobalFree 释放
    pi.owns = true;
    applyProxyInfo(hSession, pi.info, "autoproxy");
    emitLog(1, "proxy.autoproxy", 0,
            std::string("auto proxy applied: mode=") + (pacW.empty() ? "autodetect" : "pac_url") +
            " access_type=" + std::to_string(pi.info.dwAccessType) +
            " proxy_present=" + (pi.info.lpszProxy && *pi.info.lpszProxy ? "1" : "0"));
    return true;
}
// configureProxy：遵循清单行选择自动或静态代理；返回实际应用的模式，均不可用时返回 None。
ProxyMode configureProxy(HINTERNET hSession, const Config& cfg, const std::wstring& targetUrl) {
    if (cfg.forceStatic) {
        // --force-static：跳过系统 IE 配置读取，直接应用静态代理
        emitLog(1, "proxy.ieconfig", 0, "force-static enabled; skip WinHttpGetIEProxyConfigForCurrentUser");
        return applyStaticProxy(hSession, cfg) ? ProxyMode::Static : ProxyMode::None;
    }
    IeProxyGuard ie;
    DWORD err = 0;
    if (!fetchIeProxyConfig(ie, err)) {
        // 读取失败按无自动配置处理：回退静态代理
        emitLog(2, "proxy.ieconfig", 0, "WinHttpGetIEProxyConfigForCurrentUser failed; fall back to static",
                winErr(err));
        return applyStaticProxy(hSession, cfg) ? ProxyMode::Static : ProxyMode::None;
    }
    // 只记录系统配置是否存在及布尔标志，不打印 PAC URL 原文与代理凭据
    bool hasPac = ie.cfg.lpszAutoConfigUrl && *ie.cfg.lpszAutoConfigUrl;
    emitLog(1, "proxy.ieconfig", 0,
            std::string("ie config: f_auto_detect=") + (ie.cfg.fAutoDetect ? "1" : "0") +
            " auto_config_url=" + (hasPac ? "set" : "empty") +
            " ie_static_proxy=" + ((ie.cfg.lpszProxy && *ie.cfg.lpszProxy) ? "set" : "empty") +
            " bypass=" + ((ie.cfg.lpszProxyBypass && *ie.cfg.lpszProxyBypass) ? "set" : "empty"));
    // 自动路径条件：系统自动检测、系统 PAC URL 或显式配置的 <PROXY_PAC_URL> 任一成立
    bool autoPath = ie.cfg.fAutoDetect || hasPac || !cfg.proxyPacUrl.empty();
    if (autoPath) {
        if (resolveAndApplyAutoProxy(hSession, cfg, ie, targetUrl)) return ProxyMode::Auto;
        emitLog(2, "proxy.fallback_static", 0, "auto proxy resolution failed; using static proxy if configured");
    }
    // 未走自动路径或自动解析失败：使用静态 <PROXY_HOST>:<PROXY_PORT>；proxyHost 为空则无代理配置
    return applyStaticProxy(hSession, cfg) ? ProxyMode::Static : ProxyMode::None;
}
```
条件：见卡头前提；WPAD/PAC 可达需要隔离靶场内自建 DNS/DHCP 或 PAC 服务，或把 `<PROXY_PAC_URL>` 指向自建测试 PAC；`WinHttpGetProxyForUrl` 受第 8 段超时限制，WPAD 探测失败会按 `proxy.autoproxy_failed` 记录后回退静态代理。
检测/噪声：PAC 模式会产生对 PAC URL 的 HTTP GET（代理日志或 PAC 服务访问日志可见）；WPAD 模式会产生 `wpad.<域>` 的 DNS 查询（Sysmon 22 DnsQuery，或 DNS 服务端日志）与可能的 DHCP WPAD 探测（网络侧 DHCPINFORM）；随后请求经解析出的代理发出，代理日志出现目标请求与 407 认证序列。

### 10. 请求构造、发送接收与状态码查询

本段实现请求侧三个基础函数：`openGetRequest` 按 `<C2_HOST>` 在 80 端口建立连接并打开 `GET /` 请求（可重复调用，先关闭旧句柄以支持直连回退重建），`sendAndReceive` 执行 `WinHttpSendRequest(WINHTTP_NO_ADDITIONAL_HEADERS, WINHTTP_NO_REQUEST_DATA) → WinHttpReceiveResponse` 并透出错误码，`queryStatus` 用 `WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER` 读取状态码。目标主机与端口和代理解析 URL `http://<C2_HOST>/` 保持一致。

```cpp
// WinHTTP系统代理认证链.cpp 第 10/13 段：请求构造、发送接收与状态码查询
// openGetRequest：为 <C2_HOST>:80 打开 GET / 请求；重复调用会先关闭旧请求/连接再新建，用于直连回退。
void openGetRequest(HINTERNET hSession, const Config& cfg, WinHttpCloser& hConnect, WinHttpCloser& hRequest) {
    // 先释放旧句柄，避免直连回退后仍引用带 407 状态的旧请求或旧连接
    hRequest.reset();
    hConnect.reset();
    std::wstring hostW = toWide(cfg.c2Host);
    if (hostW.empty()) throw CardError(1, "E_ARG", "c2_host cannot be converted to UTF-16");
    // 端口固定 80：清单行目标 URL 为 http://<C2_HOST>/，明文 HTTP 经代理时由代理转发 GET
    hConnect.h = WinHttpConnect(hSession, hostW.c_str(), 80, 0);
    if (!hConnect.h) throw classifyWinHttpError(GetLastError(), "WinHttpConnect", true);
    // 路径固定为 /，与 WinHttpGetProxyForUrl 的目标 URL 对应；无 Referer、无额外 Accept 类型
    hRequest.h = WinHttpOpenRequest(hConnect.h, L"GET", L"/", nullptr, WINHTTP_NO_REFERER,
                                    WINHTTP_DEFAULT_ACCEPT_TYPES, 0);
    if (!hRequest.h) throw classifyWinHttpError(GetLastError(), "WinHttpOpenRequest", false);
    emitLog(1, "http.request", 0, "GET / prepared for http://" + cfg.c2Host + "/");
}
// sendAndReceive：发送无请求体的 GET 并接收响应头；成功返回 true，失败在 err 写入 WinHTTP/Win32 错误码。
bool sendAndReceive(HINTERNET hRequest, DWORD& err) {
    err = 0;
    // 无请求头、无请求体；dwTotalLength=0、dwContext=0
    if (!WinHttpSendRequest(hRequest, WINHTTP_NO_ADDITIONAL_HEADERS, 0,
                            WINHTTP_NO_REQUEST_DATA, 0, 0, 0)) {
        err = GetLastError();
        return false;
    }
    // 收到响应头即返回，响应体由 drainBody 按上限读取
    if (!WinHttpReceiveResponse(hRequest, nullptr)) {
        err = GetLastError();
        return false;
    }
    return true;
}
// queryStatus：读取响应状态码；失败抛 CardError(2,"E_INTERNAL")，因为能走到这一步说明响应已建立。
DWORD queryStatus(HINTERNET hRequest) {
    DWORD status = 0, len = sizeof(status);
    if (!WinHttpQueryHeaders(hRequest, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                             WINHTTP_HEADER_NAME_BY_INDEX, &status, &len, WINHTTP_NO_HEADER_INDEX)) {
        throw classifyWinHttpError(GetLastError(), "WinHttpQueryHeaders(status)", false);
    }
    return status;
}
```
条件：见卡头前提；请求经当前会话的代理设置发送（自动代理或静态代理），`<C2_HOST>` 在配置校验阶段已限定为隔离靶场主机；`openGetRequest` 在直连回退时会被再次调用。
检测/噪声：代理侧可见来自客户端进程的 `GET http://<C2_HOST>/ HTTP/1.1`（或 `CONNECT`，见约定第 7 条）与固定 `User-Agent: CSKF-Lab-WinHTTP-Proxy/1.0`；直连时 Sysmon 3（NetworkConnect，如启用）目标变为 `<C2_HOST>:80`，不再指向代理端口。

### 11. 407 代理认证方案选择与凭据重发循环

本段实现 `sendWithProxyAuth`：先发首次无凭据请求，非 407 直接返回；遇到 407 后循环调用 `WinHttpQueryAuthSchemes` 检查认证目标必须为 `WINHTTP_AUTH_TARGET_PROXY`，按 `NEGOTIATE` 优先、`BASIC` 其次选方案；每次通过 `WinHttpSetCredentials(hRequest, WINHTTP_AUTH_TARGET_PROXY, scheme, user, pass, nullptr)` 设置凭据并对同一请求句柄重发，最多 `<MAX_AUTH_RETRIES>` 次。`ERROR_WINHTTP_LOGIN_FAILURE`（12015）标记 `loginFailure` 供上层决定直连回退；凭据缺失、无支持方案、认证目标非代理或重发耗尽标记 `authExhausted`。日志只记方案名与尝试次数，不打印用户名、口令或 `Proxy-Authorization`。

```cpp
// WinHTTP系统代理认证链.cpp 第 11/13 段：407 代理认证方案选择与凭据重发循环
// AuthOutcome：认证发送结果；ok 表示得到非 407 状态，loginFailure 表示 12015，authExhausted 表示无法完成认证。
struct AuthOutcome {
    bool ok = false;
    bool loginFailure = false;
    bool authExhausted = false;
    DWORD status = 0;
    DWORD error = 0;
};
// sendWithProxyAuth：发送 GET 并在 407 时循环协商代理认证；返回结果结构，内部 API 失败抛 CardError。
AuthOutcome sendWithProxyAuth(HINTERNET hRequest, const Config& cfg) {
    AuthOutcome r;
    // 首次请求不带凭据，命中 407 后才查询认证方案；12015 视为登录失败交给上层决定回退
    if (!sendAndReceive(hRequest, r.error)) {
        if (r.error == ERROR_WINHTTP_LOGIN_FAILURE) {
            emitLog(2, "proxy.login_failure", 4, "proxy login failure on initial request", winErr(r.error));
            r.loginFailure = true;
            return r;
        }
        throw classifyWinHttpError(r.error, "WinHttpSendRequest/ReceiveResponse", true);
    }
    r.status = queryStatus(hRequest);
    // 非 407：不需要代理认证，直接返回状态给上层判定 2xx 或错误码
    if (r.status != 407) {
        r.ok = true;
        return r;
    }
    emitLog(2, "proxy.407", 0, "proxy returned 407; querying auth schemes",
            "", cfg.c2Host + ":80");
    // 凭据只在本次调用内转为 UTF-16，作用域结束即销毁，不写入日志
    std::wstring wUser = toWide(cfg.proxyUser);
    std::wstring wPass = toWide(cfg.proxyPass);
    // 最多重发 <MAX_AUTH_RETRIES> 次；每次重发前重新查询 407 响应给出的方案与目标
    for (unsigned attempt = 0; attempt < cfg.maxAuthRetries; ++attempt) {
        DWORD schemes = 0, first = 0, target = 0;
        // 参数顺序：hRequest, 支持方案位掩码, 首方案索引, 认证目标
        if (!WinHttpQueryAuthSchemes(hRequest, &schemes, &first, &target)) {
            throw classifyWinHttpError(GetLastError(), "WinHttpQueryAuthSchemes", false);
        }
        (void)first;  // 首选索引仅作参考，选方案按本卡固定优先级 NEGOTIATE > BASIC
        // 认证目标必须是代理（WINHTTP_AUTH_TARGET_PROXY）；源站 401 不走本链
        if (target != WINHTTP_AUTH_TARGET_PROXY) {
            emitLog(3, "proxy.auth_target", 4, "authentication target is not proxy",
                    "target=" + std::to_string(target));
            r.authExhausted = true;
            return r;
        }
        // 固定优先级：NEGOTIATE（可避免明文口令）优先，其次 BASIC（仅隔离靶场）
        DWORD scheme = 0;
        if (schemes & WINHTTP_AUTH_SCHEME_NEGOTIATE) scheme = WINHTTP_AUTH_SCHEME_NEGOTIATE;
        else if (schemes & WINHTTP_AUTH_SCHEME_BASIC) scheme = WINHTTP_AUTH_SCHEME_BASIC;
        if (!scheme) {
            emitLog(3, "proxy.auth_scheme", 4, "proxy offered no supported scheme (NEGOTIATE/BASIC)",
                    "schemes=" + hex32(schemes));
            r.authExhausted = true;
            return r;
        }
        // 需要凭据但未注入时不发送空凭据，直接按鉴权失败处理
        if (cfg.proxyUser.empty() || cfg.proxyPass.empty()) {
            emitLog(3, "proxy.auth_missing", 4, "proxy requires credentials but proxy_user/proxy_pass are empty");
            r.authExhausted = true;
            return r;
        }
        // 只记录所选方案与尝试序号，不打印凭据与 Proxy-Authorization
        emitLog(1, "proxy.auth_scheme", 0,
                std::string("selected scheme=") +
                (scheme == WINHTTP_AUTH_SCHEME_NEGOTIATE ? "NEGOTIATE" : "BASIC") +
                " attempt=" + std::to_string(attempt + 1) + "/" + std::to_string(cfg.maxAuthRetries));
        // 在收到 407 的同一请求句柄上设置代理凭据，WinHTTP 会在下次发送时生成认证头
        if (!WinHttpSetCredentials(hRequest, WINHTTP_AUTH_TARGET_PROXY, scheme,
                                   wUser.c_str(), wPass.c_str(), nullptr)) {
            throw classifyWinHttpError(GetLastError(), "WinHttpSetCredentials", false);
        }
        // 对同一请求句柄重发；不能关闭后重建，否则丢失 407 上下文与已选方案
        if (!sendAndReceive(hRequest, r.error)) {
            if (r.error == ERROR_WINHTTP_LOGIN_FAILURE) {
                emitLog(2, "proxy.login_failure", 4, "proxy login failure after credentials", winErr(r.error));
                r.loginFailure = true;
                return r;
            }
            throw classifyWinHttpError(r.error, "WinHttpSendRequest/ReceiveResponse(auth)", true);
        }
        r.status = queryStatus(hRequest);
        // 非 407 表示认证通过或代理直接返回了其他状态，交给上层判定
        if (r.status != 407) {
            emitLog(1, "proxy.auth_ok", 0,
                    "proxy authentication accepted: status=" + std::to_string(r.status),
                    "", cfg.c2Host + ":80");
            r.ok = true;
            return r;
        }
        // 仍是 407：记一次重试告警，继续下一轮直到 <MAX_AUTH_RETRIES> 耗尽
        emitLog(2, "proxy.auth_retry", 0,
                "proxy still returned 407 after credentials",
                "attempt=" + std::to_string(attempt + 1) + "/" + std::to_string(cfg.maxAuthRetries));
    }
    // 重发次数耗尽仍为 407：按认证失败结束，不无限循环
    r.authExhausted = true;
    return r;
}
```
条件：见卡头前提；代理必须支持 `NEGOTIATE` 或 `BASIC` 之一，测试凭据经 `CSKF_PROXY_USER`/`CSKF_PROXY_PASS` 注入；`BASIC` 会把 Base64(user:pass) 放进 `Proxy-Authorization`，仅限隔离靶场测试账号，测试后轮换或删除。
检测/噪声：代理访问日志可见同一目标的 407 响应与随后带 `Proxy-Authorization` 的重发序列（首次无头 → 407 → 带 `Negotiate ...` 或 `Basic ...` 再请求），重发次数上限为 `<MAX_AUTH_RETRIES>`；WinHTTP ETW 的请求/响应事件中可见认证尝试；`proxy.auth_scheme`/`proxy.auth_retry` 只记方案名与次数，不泄露凭据。

### 12. 响应体读取与主流程编排（含直连回退）

本段实现 `drainBody`（用 `WinHttpReadData` 按上限读取响应体，只用于确认响应可读与记录字节数）与 `run`：解析参数、合并配置、处理 `--help`/`--selftest`、打开会话、配置代理、发送请求；当结果为 `authExhausted` 时退出 4 `E_AUTH`，当 `loginFailure`（12015）时仅在 `--lab-direct-fallback` 开启下切换直连并重建请求重发一次，否则退出 4 `E_AUTH`；无代理配置时同样仅在开启直连回退下直连，否则退出 2 `E_NET`；非 2xx 状态码按 D02 映射，2xx 读取响应体并记 `http.done`。

```cpp
// WinHTTP系统代理认证链.cpp 第 12/13 段：响应体读取与主流程编排（含直连回退）
// drainBody：按 4 KiB 块与总上限 16 KiB 读取响应体，返回实际读取字节数；读失败或超限只停止读取，不影响已得状态码。
long long drainBody(HINTERNET hRequest) {
    long long total = 0;
    char buf[4096];
    // 最多读 8 次且累计不超过 kMaxBodyBytes，避免大响应拖慢靶场收尾
    for (int i = 0; i < 8 && total < kMaxBodyBytes; ++i) {
        DWORD want = static_cast<DWORD>(std::min<long long>(sizeof(buf), kMaxBodyBytes - total));
        DWORD got = 0;
        if (!WinHttpReadData(hRequest, buf, want, &got)) break;
        if (got == 0) break;
        total += got;
    }
    return total;
}
// 前置声明：printUsage 与 runSelftest 定义在第 13 段，供 run 的 --help/--selftest 分支调用。
void printUsage();
void runSelftest(const Config& c);
// run：主流程；返回 D02 退出码（0 成功），失败阶段以 CardError 抛出由 main 统一记 fatal。
int run(int argc, char** argv) {
    // 1) 命令行解析；--help 提前返回，不读取配置、不初始化网络
    CliOptions cli = parseArgs(argc, argv);
    if (cli.help) { printUsage(); return 0; }
    // 2) 四层配置合并与校验（同时设置日志级别并记录 config.loaded）
    Config cfg = loadConfig(cli);
    // 3) --selftest：只输出配置摘要，不调用任何 WinHTTP 网络/代理 API
    if (cli.selftest) { runSelftest(cfg); return 0; }
    auto t0 = std::chrono::steady_clock::now();
    std::string remote = cfg.c2Host + ":80";
    emitLog(1, "run.start", 0, "winhttp proxy chain begin: target=http://" + cfg.c2Host + "/" +
            " force_static=" + (cfg.forceStatic ? "1" : "0") +
            " lab_direct_fallback=" + (cfg.labDirectFallback ? "1" : "0"), "", remote);
    // 4) 打开会话并设置超时；会话句柄由 RAII 在返回/异常时关闭
    WinHttpCloser session;
    session.h = openSession();
    // 目标 URL 固定为 http://<C2_HOST>/，与请求主机/路径及清单行一致
    std::wstring targetUrl = L"http://" + toWide(cfg.c2Host) + L"/";
    // 5) 配置代理：自动（PAC/WPAD）→ 静态 → 无代理配置
    ProxyMode mode = configureProxy(session.h, cfg, targetUrl);
    if (mode == ProxyMode::None) {
        // 无代理配置：默认按网络错误退出；仅显式 --lab-direct-fallback 的隔离靶场允许直连
        if (!cfg.labDirectFallback)
            throw CardError(2, "E_NET", "no proxy configuration and direct fallback is disabled");
        emitLog(2, "proxy.direct_fallback", 0, "no proxy configuration; lab direct fallback enabled");
        applyDirectProxy(session.h);
    }
    // 6) 构造并发送请求，进入 407 代理认证链
    WinHttpCloser hConnect, hRequest;
    openGetRequest(session.h, cfg, hConnect, hRequest);
    AuthOutcome out = sendWithProxyAuth(hRequest.h, cfg);
    if (!out.ok && out.loginFailure) {
        // 7) 12015 登录失败：未开启靶场直连回退时按鉴权失败退出 4
        if (!cfg.labDirectFallback)
            throw CardError(4, "E_AUTH", "proxy login failure (ERROR_WINHTTP_LOGIN_FAILURE 12015)");
        // 靶场显式回退：移除代理、重建连接与请求，直连重发一次
        emitLog(2, "proxy.direct_fallback", 4, "proxy login failure 12015; lab direct fallback enabled");
        applyDirectProxy(session.h);
        openGetRequest(session.h, cfg, hConnect, hRequest);
        DWORD e = 0;
        if (!sendAndReceive(hRequest.h, e))
            throw classifyWinHttpError(e, "direct fallback send", true);
        out.status = queryStatus(hRequest.h);
        // 直连后仍返回 407 视为不可恢复的认证失败，不再二次回退
        if (out.status == 407)
            throw CardError(4, "E_AUTH", "direct request still returned 407");
        out.ok = true;
    }
    if (!out.ok) {
        // authExhausted 或无状态结果：分别按鉴权失败与内部错误处理
        if (out.authExhausted)
            throw CardError(4, "E_AUTH", "proxy authentication failed, unsupported scheme, or retries exhausted");
        throw CardError(2, "E_INTERNAL", "request did not complete");
    }
    // 8) 非 2xx 按 D02 第 5.2 节映射状态码；2xx 读取有限响应体并记录完成
    if (out.status < 200 || out.status > 299) throwForHttpStatus(out.status, remote);
    long long bytes = drainBody(hRequest.h);
    long long ms = std::chrono::duration_cast<std::chrono::milliseconds>(
                       std::chrono::steady_clock::now() - t0).count();
    emitLog(1, "http.done", 0, "request completed: status=" + std::to_string(out.status) +
            " proxy_mode=" + proxyModeName(mode), "", remote, bytes, ms);
    // 句柄与代理信息由 RAII 依次释放：请求→连接→会话，代理字符串已由 ProxyInfoGuard GlobalFree
    return 0;
}
```
条件：见卡头前提；直连回退只由 `--lab-direct-fallback` 打开且目标为回环/私网/`.test`；`--selftest` 路径在本段仅调用只读自检；网络等待受第 8 段超时约束。
检测/噪声：正常代理路径在代理日志中形成 `GET http://<C2_HOST>/`（或对应 CONNECT）与认证序列；直连回退时 `proxy.direct_fallback`（`WARN`）后出现客户端直接连接 `<C2_HOST>:80`；`drainBody` 为纯读取，不产生额外控制行为。

### 13. 只读自检、帮助与 main 异常兜底

本段实现 `printUsage`（`--help` 用法说明）、`runSelftest`（向 `stdout` 输出配置摘要并记 `selftest.begin`/`selftest.ok`，不调用网络与系统代理 API，摘要不打印凭据原文与 PAC URL 原文）、以及 `main`：调用 `run` 并分层捕获 `CardError`、`std::exception` 与未知异常，统一写 `fatal` 日志并返回 D02 退出码 0–4。

```cpp
// WinHTTP系统代理认证链.cpp 第 13/13 段：只读自检、帮助与 main 异常兜底
// printUsage：向 stdout 打印用法与选项；不读取配置、不发起网络请求。
void printUsage() {
    std::printf(
        "usage: WinHTTP系统代理认证链.exe [options]\n"
        "  --config <path>            D02 JSON config path (default ./cskf.json)\n"
        "  --c2-host <host>           target host for http://<C2_HOST>/ proxy resolution\n"
        "  --proxy-pac-url <url>      lab PAC URL; empty follows system IE config/WPAD\n"
        "  --proxy-host <host>        static proxy host; empty means no static proxy\n"
        "  --proxy-port <port>        static proxy port 1-65535 (default 8080)\n"
        "  --max-auth-retries <n>     407 credential resend limit 1-5 (default 2)\n"
        "  --log-level <LVL>          DEBUG|INFO|WARN|ERROR (default INFO)\n"
        "  --force-static             skip IE proxy config and use static proxy\n"
        "  --lab-direct-fallback      lab only: direct connect if no proxy or 12015\n"
        "  --selftest                 validate config only; no network or proxy API calls\n"
        "  --help                     show this help\n"
        "credentials: CSKF_PROXY_USER / CSKF_PROXY_PASS or untracked local config only\n");
}
// runSelftest：只读配置摘要；记录是否有凭据但不打印用户名/口令与 PAC URL 原文，输出 no_network=1。
void runSelftest(const Config& c) {
    emitLog(1, "selftest.begin", 0, "read-only config selftest");
    std::printf(
        "selftest ok: c2_host=%s proxy_pac_url=%s proxy_host=%s proxy_port=%u max_auth_retries=%u "
        "creds=%s force_static=%d lab_direct_fallback=%d log_level=%s no_network=1\n",
        c.c2Host.c_str(), c.proxyPacUrl.empty() ? "empty" : "set",
        c.proxyHost.empty() ? "empty" : c.proxyHost.c_str(), c.proxyPort, c.maxAuthRetries,
        c.proxyUser.empty() ? "empty" : "set",
        c.forceStatic ? 1 : 0, c.labDirectFallback ? 1 : 0, c.logLevel.c_str());
    emitLog(1, "selftest.ok", 0, "config selftest passed");
}
}  // namespace
// main：程序入口；调用 run，CardError 原样透传 code 与「shortCode: detail」，其余异常归 E_INTERNAL(2)。
int main(int argc, char** argv) {
    try {
        return run(argc, argv);
    } catch (const CardError& e) {
        // 受控错误按自带退出码 0–4 与短码写 fatal 日志
        emitLog(3, "fatal", e.code, "aborted", e.shortCode + ": " + e.detail);
        return e.code;
    } catch (const std::exception& e) {
        // 未预期标准异常按 E_INTERNAL(2) 兜底，只输出 what() 摘要
        emitLog(3, "fatal", 2, "aborted: unexpected exception", e.what());
        return 2;
    } catch (...) {
        // 未知异常不泄漏异常内容，同样按 E_INTERNAL(2) 兜底
        emitLog(3, "fatal", 2, "aborted: unknown exception");
        return 2;
    }
}
```
条件：见卡头前提；`runSelftest` 仅依赖已通过 `validateConfig` 的 `Config`；`main` 为全部异常兜底，正常退出路径的资源清理由 `WinHttpCloser`/`ProxyInfoGuard`/`IeProxyGuard` 析构完成。
检测/噪声：`--help` 与 `--selftest` 不调用任何 WinHTTP 网络/代理 API，不产生连接、DNS 或代理日志；`fatal` 日志按 `CardError` 的 code/shortCode 或异常类别输出 rc=0–4，不写凭据、代理头或响应体。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不解析配置、不读系统代理、不联网 | 0 | `E_OK` |
| `--selftest` | 只做四层配置合并与字段校验，`stdout` 输出摘要与 `no_network=1`；不调用 `WinHttpGetIEProxyConfigForCurrentUser`/`WinHttpGetProxyForUrl`/`WinHttpOpen` | 0 | `E_OK`（`config.loaded`/`selftest.ok`） |
| 系统启用自动检测或配置 PAC URL / 显式 `<PROXY_PAC_URL>` | 调用 `WinHttpGetProxyForUrl(hSession, L"http://<C2_HOST>/", ...)`，成功后 `WinHttpSetOption(WINHTTP_OPTION_PROXY, &proxyInfo, sizeof(proxyInfo))`，`GlobalFree` 释放 `proxyInfo` 字符串 | 0（请求成功后） | `E_OK`（`proxy.autoproxy`/`http.done`） |
| 自动解析失败或 IE 配置读取失败 | 记 `proxy.autoproxy_failed`/`proxy.ieconfig`（`WARN`）并回退静态 `<PROXY_HOST>:<PROXY_PORT>`；静态主机为空则视为无代理配置 | 0 或 1/2 | `E_OK`（`proxy.fallback_static`/`proxy.static`）或 `E_NET` |
| `--force-static` | 跳过 IE 代理配置读取，直接设置静态代理 | 0（请求成功后） | `E_OK`（`proxy.static`） |
| 首次请求返回 407，代理提供 `Negotiate` | `WinHttpQueryAuthSchemes` → 选 `WINHTTP_AUTH_SCHEME_NEGOTIATE` → `WinHttpSetCredentials(hRequest, WINHTTP_AUTH_TARGET_PROXY, ...)` → 重发；成功则继续读取响应 | 0 | `E_OK`（`proxy.407`/`proxy.auth_scheme`/`proxy.auth_ok`） |
| 407 仅提供 `Basic` | 选 `WINHTTP_AUTH_SCHEME_BASIC` 重发，记录方案名但不打印凭据 | 0 或 4 | `E_OK` 或 `E_AUTH` |
| 407 无 `NEGOTIATE`/`BASIC`、认证目标非代理或凭据未注入 | 不重发，记 `proxy.auth_scheme`/`proxy.auth_target`/`proxy.auth_missing`（`ERROR`），退出 4 | 4 | `E_AUTH`（`fatal`） |
| 重发后仍 407，达到 `<MAX_AUTH_RETRIES>` | 每次记 `proxy.auth_retry`（`WARN`），耗尽后不再重发，退出 4 | 4 | `E_AUTH`（`fatal`） |
| 代理认证失败返回 `ERROR_WINHTTP_LOGIN_FAILURE`（12015） | 默认退出 4 `E_AUTH`；若开启 `--lab-direct-fallback` 则切换 `WINHTTP_ACCESS_TYPE_NO_PROXY` 直连重发一次 | 4 或 0 | `E_AUTH` 或 `E_OK`（`proxy.direct_fallback`） |
| 无代理配置（自动/PAC/静态均未得到代理） | 默认退出 2 `E_NET`；开启 `--lab-direct-fallback` 时直连重发一次 | 2 或 0 | `E_NET` 或 `E_OK`（`proxy.direct_fallback`） |
| 直连回退后仍返回 407 | 不再回退，按认证失败退出 4 | 4 | `E_AUTH`（`fatal`） |
| 代理或目标返回 400 / 401 / 403 / 404 / 409 / 413 / 429 / 5xx | 按 D02 第 5.2 节映射状态码退出；2xx 读取响应体并记 `http.done` | 1/4/3/2 | `E_ARG`/`E_AUTH`/`E_FRAG`/`E_FRAME`/`E_NOT_FOUND`/`E_RATE_LIMIT`/`E_INTERNAL` |
| 连接被拒、连接重置、DNS 解析失败、`12002` 超时 | 网络类失败退出 2；超时归 `E_TIMEOUT` | 2 | `E_NET` / `E_TIMEOUT` |
| `WinHttpOpen`/`WinHttpSetTimeouts`/`WinHttpSetOption`/`WinHttpQueryAuthSchemes`/`WinHttpSetCredentials` 失败 | 内部 API 失败退出 2，不重试 | 2 | `E_INTERNAL`（`fatal`） |
| 显式 `--config` 不存在或拒绝访问 | 不继续合并；缺失退出 1，拒绝访问退出 4 | 1 或 4 | `E_ARG` / `E_PERM` |
| JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容 | 文件层拒绝 | 3 | `E_JSON` |
| JSON 字段类型不符、环境变量数值解析失败 | 合并阶段拒绝 | 3 | `E_VERIFY` |
| 未知参数、端口/重试越界、主机非隔离靶场、PAC URL 非法、凭据不成对或含控制字符、`log_level` 非枚举 | 配置/参数校验失败 | 1 | `E_ARG` |

## 对应检测观测

以下观测点按库内 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 与 Microsoft WinHTTP 文档整理；本卡仅做文档核对，未在实机采集，具体规则名、字段阈值与库内专属映射条目**写卡时回填**。

- **代理日志中的 407→凭据重发序列与 `Proxy-Authorization` 头**：明文 HTTP 经代理时，代理访问日志/抓包可见客户端进程对同一 `http://<C2_HOST>/` 先发无认证 `GET`，代理回 `407 Proxy Authentication Required` 并带一个或多个 `Proxy-Authenticate`（如 `Negotiate`、`Basic realm="..."`），客户端随后在同一 TCP 连接上重发请求并新增 `Proxy-Authorization: Negotiate <token>` 或 `Proxy-Authorization: Basic <base64>`；`Negotiate` 时首包与后续多轮 challenge/response 交替，`Basic` 时单次响应即携带 Base64(user:pass)（可逆、仅测试账号）。同一目标的重发次数不超过 `<MAX_AUTH_RETRIES>` + 1（首次无头请求）；`407` 后紧跟连接重置或换目标端口（如 80→443 改为 `CONNECT`）是规避代理或降级线索。代理日志字段与格式按自建代理（Squid/HAProxy/nginx 等）核对，库内成品规则与阈值**写卡时回填**。
- **`CONNECT` 目标与端口**：若客户端改为 HTTPS（本卡默认 HTTP 不含此行为），经显式或透明代理时先发 `CONNECT <C2_HOST>:443 HTTP/1.1`，代理回 `200 Connection Established` 后才进入 TLS 握手；`CONNECT` 目标为主机名、短连接或固定周期重连，以及 `CONNECT` 后直接出现认证 407，是代理链观察点。本卡 HTTP 路径下代理日志显示 `GET http://<C2_HOST>/ HTTP/1.1` 而非 `CONNECT`，两者可按代理配置与目标 scheme 区分；库内该卡专属映射条目**写卡时回填**。
- **PAC/WPAD 获取请求**：PAC 模式（`WINHTTP_AUTOPROXY_CONFIG_URL` 或系统 `AutoConfigURL`）会产生对 PAC URL 的 HTTP GET（如 `GET http://<PAC_HOST>/lab.pac`），响应体为 `FindProxyForURL(url, host)` 脚本；WPAD 模式（`WINHTTP_AUTOPROXY_AUTO_DETECT`）会产生 `wpad.<zone>` / `wpad` 的 DNS-A 查询（Sysmon 22 DnsQuery：`QueryName`、`QueryResults`、`Image`、`ProcessId`）与可能的 DHCP WPAD 探测（网络侧 DHCPINFORM 或 DHCP 选项 252），随后才出现代理连接。`WinHttpGetProxyForUrl` 的缓存与 `WinHttpAutoProxySvc`（`WinHttpAutoProxySvc` 服务）进程外解析可能让后续请求不再重复获取 PAC；PAC 获取 407 时 `fAutoLogonIfChallenged=FALSE` 下不会自动登录，而是走本卡显式认证链。DNS/代理侧规则与阈值**写卡时回填**。
- **Sysmon 3/22 与 WinHTTP ETW**：Sysmon 3（NetworkConnect，默认禁用，需按目标端口/映像选择性开启）在经显式代理时记录客户端进程连接 `<PROXY_HOST>:<PROXY_PORT>`（`Image`、`ProcessGuid`、`DestinationIp`、`DestinationPort`、`Protocol`），直连回退时变为 `<C2_HOST>:80`；Sysmon 22（DnsQuery）记录 WPAD 与 `<C2_HOST>`（域名为代表时）查询。WinHTTP ETW provider（`Microsoft-Windows-WinHttp`，及系统 `Microsoft-Windows-WebIO`）在启用追踪时提供请求/响应、代理解析与认证相关事件（事件 ID 与字段随 Windows 版本变化，需 `logman`/ETW 会话采集，本卡未实测，**写卡时回填**）；`winhttp.dll` 由进程加载时可见 Sysmon 7（ImageLoad：`ImageLoaded`）与事件 1（ProcessCreate：`Image`/`CommandLine`/`ParentImage`）。字段口径见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)；成品关联规则**写卡时回填**。
- **Agent 侧与注册表线索（辅助）**：当前用户 WinINet 代理设置在注册表 `HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings`（`AutoDetect`、`AutoConfigURL`、`ProxyEnable`、`ProxyServer`、`ProxyOverride`）；本卡只读取不修改，域内变更可作为代理异常线索。`WinHttpGetIEProxyConfigForCurrentUser` 与 `WinHttpGetProxyForUrl` 的调用无独立 Sysmon 事件，需依赖 WinHTTP ETW、`WinHttpAutoProxySvc` 访问日志或代理侧日志；不能凭「无 Sysmon 告警」判断无行为。
- **ATT&CK 回填**：`T1090`（Proxy，<https://attack.mitre.org/techniques/T1090/>）对应客户端经系统代理/PAC 解析与代理认证出站、将流量汇入代理链的行为；与 `T1071.001`（Web Protocols，仅作 HTTP 承载对照）区分。库内衔接材料为 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)；本卡专属检测规则映射条目与规则名**写卡时回填**，不编造。

## 清理与回滚

- 停止与进程清理：`--selftest`/`--help` 立即退出；正常请求完成后进程自动关闭会话、连接、请求句柄并 `GlobalFree` 代理信息；若进程挂起（如 WPAD 探测未返回），按 Ctrl+C 或用 `tasklist | findstr WinHTTP系统代理认证链` 定位后只结束自建靶场进程的 PID，不触碰系统进程与 `WinHttpAutoProxySvc`。
- 删除测试产物：删除编译生成的 `WinHTTP系统代理认证链.exe`、`.obj`、重定向的 `stderr` 日志、临时 `cskf.json`、自建测试 PAC 文件与代理访问日志副本；核对仓库只保留本卡 Markdown，无二进制、日志、凭据或配置残留。
- 清除测试凭据与环境变量：代理端删除或禁用靶场测试代理账号（如 Squid 的 `htpasswd` 条目、AD 测试域账号）；清除测试 shell 中临时设置的 `CSKF_PROXY_USER`、`CSKF_PROXY_PASS`、`CSKF_PROXY_PAC_URL`、`CSKF_PROXY_HOST`、`CSKF_PROXY_PORT`、`CSKF_C2_HOST`、`CSKF_MAX_AUTH_RETRIES`、`CSKF_LOG_LEVEL`、`CSKF_CONFIG`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_PROXY_USER CSKF_PROXY_PASS CSKF_CONFIG CSKF_LOG_LEVEL`）并复验 `Get-ChildItem Env:CSKF_*` 为空；检查日志/抓包归档不含 `Proxy-Authorization` 明文与口令。
- 回滚靶场网络与系统代理：本卡不修改系统代理解析与注册表，但若为复现手工改过靶机 IE/WinINet 代理设置（`AutoDetect`/`AutoConfigURL`/`ProxyServer`）或 hosts/测试 DNS，先导出备份再恢复原值并复验（`Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings'`）；停止自建 PAC/代理/测试目标服务，删除临时防火墙放行规则，确认 `netstat -ano`/`Get-NetTCPConnection` 中 `<PROXY_PORT>` 与 `<C2_HOST>:80` 不再监听。
- 复验方法：`WinHTTP系统代理认证链.exe --selftest` 只读通过（退出 0，输出 `no_network=1`）；`jq -e . cskf.json >/dev/null` 校验配置；正式运行后确认 `stderr` 末尾为 `http.done` 或带 `fatal` 的预期错误，且无残留进程；卡内相对链接逐条可打开。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、四层配置注入、JSON Lines 字段、退出码 0–4 与依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-67 需求行与完成标准。
- [控制通道与远程任务代码卡 README](../README.md)：目录导航（本次按限制只写卡文件，未改 README 与交接表）。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)：检测观测、日志字段与清理衔接资料，仅作相对链接，未复制其内容。
- [头部Cookie隐写通道](头部Cookie隐写通道.md)、[自签测试CA与校验](自签测试CA与校验.md)：同目录已交付 WinHTTP 代码卡的格式与配置注入范例（本次仅参考结构，未复制代码）。

### 官方文档与上游出处（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 / 核对内容 | 许可 |
| --- | --- | --- | --- | --- |
| WinHttpGetIEProxyConfigForCurrentUser function | Microsoft（WinHTTP API） | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpgetieproxyconfigforcurrentuser> | 读取当前用户 IE 代理配置；返回字符串须 `GlobalFree` | 文档 CC BY 4.0 |
| WinHttpGetProxyForUrl function | Microsoft（WinHTTP API） | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpgetproxyforurl> | `WINHTTP_AUTOPROXY_OPTIONS`、`WINHTTP_PROXY_INFO` 释放方式 | 文档 CC BY 4.0 |
| WINHTTP_AUTOPROXY_OPTIONS structure | Microsoft（WinHTTP API） | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/ns-winhttp-winhttp_autoproxy_options> | `WINHTTP_AUTOPROXY_CONFIG_URL`、`WINHTTP_AUTOPROXY_AUTO_DETECT`、`WINHTTP_AUTO_DETECT_TYPE_DHCP`/`DNS_A`、`fAutoLogonIfChallenged` | 文档 CC BY 4.0 |
| WinHttpSetOption function（WINHTTP_OPTION_PROXY） | Microsoft（WinHTTP API） | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpsetoption> | 会话句柄设置代理；`WINHTTP_ACCESS_TYPE_NAMED_PROXY`/`NO_PROXY` | 文档 CC BY 4.0 |
| WinHttpQueryAuthSchemes / WinHttpSetCredentials | Microsoft（WinHTTP API） | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpqueryauthschemes> 、<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpsetcredentials> | `WINHTTP_AUTH_SCHEME_NEGOTIATE`/`BASIC`、`WINHTTP_AUTH_TARGET_PROXY`、407 后用同一请求重发 | 文档 CC BY 4.0 |
| WinHttpSendRequest / WinHttpReceiveResponse / WinHttpQueryHeaders | Microsoft（WinHTTP API） | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpsendrequest> 、<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpreceiveresponse> 、<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpqueryheaders> | 同步请求/响应流程、状态码查询标志 | 文档 CC BY 4.0 |
| WinHTTP Error Codes | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/winhttp/error-messages> | `ERROR_WINHTTP_LOGIN_FAILURE`(12015)、`ERROR_WINHTTP_TIMEOUT`(12002)、`ERROR_WINHTTP_AUTODETECTION_FAILED`(12180) 等 | 文档 CC BY 4.0 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| Sysmon 事件 | Microsoft（Sysinternals） | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | 事件 ID 3（NetworkConnect）、7（ImageLoad）、22（DnsQuery）字段 | 文档 CC BY 4.0 |
| MITRE ATT&CK：T1090 Proxy；T1071.001 Web Protocols | The MITRE Corporation | <https://attack.mitre.org/techniques/T1090/> ；<https://attack.mitre.org/techniques/T1071/001/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |
| RFC 9110（HTTP Semantics） | IETF / RFC Editor | <https://www.rfc-editor.org/rfc/rfc9110> | `407 Proxy Authentication Required`、`Proxy-Authenticate`/`Proxy-Authorization` 与 `CONNECT` 语义 | IETF Trust 文档许可 |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写），取得日期 2026-12-23。文中引用的 Microsoft 产品名称、API 名称、结构体/常量名、事件编号与 URL，MITRE ATT&CK 编号与名称，以及 RFC 编号与标题归各自发布方所有，仅作出处标注与事实核对；未复制第三方源码。文中不包含真实 C2 地址、公网 IP、真实域名、凭据、令牌、密钥或真实恶意代码；示例主机、端口、PAC URL、时间戳与日志内容均为回环/靶场占位或虚构示意。

