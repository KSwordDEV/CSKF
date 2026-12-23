# TLS 指纹与 ALPN/SNI 伪装配置（R-C2X-74）
语言/运行时：Go 1.22+（`crypto/tls`，仅标准库）；Schannel 路径对照 C++17 ｜ 平台与架构：Windows 10/11 x64、Linux x64（Go 交叉可构建）；Schannel 对照仅 Windows 10/11 x64 ｜ 依赖与版本：Go 1.22+（D02 基线，清单行要求 Go 1.21+ `crypto/tls`）、OpenSSL 3.5 LTS（靶场签发测试证书）、Windows SDK 10.0.22621 + MSVC 19.3x（仅 Schannel 对照片段） ｜ 前提与权限：仅本机回环 `127.0.0.1` 与隔离靶场；客户端与服务端均自建，服务端证书由靶场自建 CA 签发且 `<SNI_NAME>` 必须落在证书 SAN 内；无需管理员权限，端口 `<C2_PORT>` 未被占用 ｜ 动作：四层配置合并 → 解析 `<ALPN_LIST>`/`<CIPHER_SUITE_SET>`/`<CURVE_PREF>` → 客户端 `tls.Config{CipherSuites, CurvePreferences, MinVersion: VersionTLS12, MaxVersion: VersionTLS13, NextProtos, ServerName}` → 服务端 `tls.Listen` 前设 `Certificates` 与 `NextProtos` → 回环握手 → 记录 ALPN/SNI/版本/密文套件、ClientHello 观测字段与 JA3/JA4 差距说明 → 关闭连接 ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<C2_HOST>`、`<C2_PORT>`、`<SNI_NAME>`、`<ALPN_LIST>`、`<CIPHER_SUITE_SET>`、`<CURVE_PREF>`、`<TLS_CA>`、`<TLS_CERT>`、`<TLS_KEY>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应清单行 R-C2X-74，给出一个完整可构建的 Go 单文件 `TLS指纹与ALPN_SNI配置.go`，帮助防守方与学习者在隔离靶场复现「按配置调整 TLS 握手参数并观察 JA3/JA4、JA3S/JA4S、ALPN 与 SNI」的行为。程序提供 `--role client`、`--role server`、`--role loopback` 与 `--selftest` 四种运行方式：`loopback` 在同一进程内于 `127.0.0.1:<C2_PORT>` 自启服务端并发起一次客户端握手，便于单机对照；`client`/`server` 可拆成两个进程，用于抓包与 Zeek 侧采集。

程序只连接回环地址、只加载靶场自建 CA 与测试证书、只发一条最小 `GET /` 与 `200 OK` 应答，不实现任务下发、载荷执行、真实 C2 地址、公网 IP、真实域名、令牌或私钥硬编码；所有主机、证书路径与握手参数由四层配置注入。本卡重点是**如实标注指纹可控边界**：纯 Go `crypto/tls` 不发 GREASE、不开放 ClientHello 扩展集合与顺序配置、TLS 1.3 密件套顺序由标准库固定，因此仅改 ALPN 与协议版本不能把 JA3/JA4 对齐到 Chrome 基线；程序输出的 `ja3_partial`/`ja4_a_hint` 是配置面或 `ClientHelloInfo` 观测面的推导串，**不冒充抓包计算出的 JA3/JA4 哈希**，判读以抓包或 Zeek `ja3.log`/`ja4.log` 为准。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。指纹构造依据库内 [拆解注释：JA3 与 JA4 指纹的构造](../../C2流量与协议特征/拆解注释/JA3与JA4指纹构造注释.md) 与 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 第 2.3、3.3、4 节；证书与 SAN 约定参考 [自签测试CA与校验](自签测试CA与校验.md)。本卡源码为静态撰写并对照官方文档与库内规范核对，**未编译、未运行、未采集实机事件或流量**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **Go 客户端路径与各字段的真实作用**。`tls.Config{CipherSuites: <CIPHER_SUITE_SET>, CurvePreferences: <CURVE_PREF>, MinVersion: tls.VersionTLS12, MaxVersion: tls.VersionTLS13, NextProtos: <ALPN_LIST>, ServerName: <SNI_NAME>}` 中：`ServerName` 写入 ClientHello 的 `server_name`（SNI，RFC 6066 第 3 节）并驱动客户端校验服务端证书主机名；`NextProtos` 写入 `application_layer_protocol_negotiation`（ALPN，RFC 7301），顺序即客户端偏好；`CipherSuites` **只控制 TLS 1.2 及以下的 `cipher_suites` 顺序**，TLS 1.3 的三个套件（`0x1301`/`0x1302`/`0x1303`）由 `crypto/tls` 内部顺序决定、不能通过 `CipherSuites` 重排；`CurvePreferences` 决定 `supported_groups` 中命名组的顺序（Go 1.24+ 提供 `Config.Curves` 作新接口，本卡按清单行使用 `CurvePreferences`）；`signature_algorithms` 由 `crypto/tls` 按可用签名方案与证书类型生成，配置面不能逐项排序。这些字段共同影响 JA3 五段中的 `SSLVersion`、`Cipher`、`EllipticCurve` 与 JA4 的 A 段（版本、SNI 标志、cipher 数、扩展数、ALPN 首末字符）、B 段（排序后 cipher 集合哈希）和 C 段（排序扩展 + 原序签名算法哈希）。

2. **服务端 `Listen` 前的配置与 ALPN 协商**。`tls.Listen("tcp", addr, cfg)` 之前须在服务端 `tls.Config` 设 `Certificates`（`tls.LoadX509KeyPair(<TLS_CERT>, <TLS_KEY>)`）与 `NextProtos`（如 `["h2", "http/1.1"]`）。服务端 `NextProtos` 是优先级表，握手时按客户端列表与服务端列表的交集、以**服务端顺序**挑选第一个共同协议，写入 ServerHello 的 ALPN 扩展；若双方无交集，Go 1.22+ 会返回 `no application protocol` 类握手错误而非静默回退，故客户端 `<ALPN_LIST>` 与服务端 `NextProtos` 必须至少有一项相同。服务端还可通过 `GetConfigForClient(func(*tls.ClientHelloInfo) (*tls.Config, error))` 只读观测真实 ClientHello 的 `CipherSuites`、`ServerName`、`SupportedCurves`、`SupportedPoints`、`SignatureSchemes`、`SupportedProtos`、`SupportedVersions`——这是本卡把「配置期望」与「线上观测」分开记录的依据。

3. **`<SNI_NAME>` 与证书 SAN 的一致性**。`<SNI_NAME>` 必须是服务端叶证书 SAN 中的 `DNS:`（或 IP 直连场景的 `IP:`）条目；Go 客户端在 `ServerName=<SNI_NAME>` 下按 RFC 6125 语义校验证书主机名，同时 SNI 扩展也发送该值，因此**Go 标准库路径无法把 SNI 与证书主机名校验解耦**（域前置式错配需另见 [域前置Host与SNI分离](域前置Host与SNI分离.md)）。靶场默认 `<C2_HOST>=127.0.0.1` 时证书 SAN 写 `IP:127.0.0.1`；若把 `<SNI_NAME>` 改为 `lab.test` 一类 `.test` 保留域，则签发证书时把 SAN 改为 `DNS:<SNI_NAME>` 并只在靶场本机做名称映射，不解析到公网。服务端在 `GetConfigForClient` 中把 `chi.ServerName` 与自身证书 `DNSNames`/`IPAddresses` 逐项比对，日志输出 `sni_in_san`，把「SNI 与 Host 一致性」变成可复核字段。

4. **JA3/JA4 与浏览器基线的真实差距（必须如实标注）**。按 [拆解注释：JA3 与 JA4 指纹的构造](../../C2流量与协议特征/拆解注释/JA3与JA4指纹构造注释.md) 第 1–9 节：JA3 = `md5(SSLVersion,Cipher,SSLExtension,EllipticCurve,EllipticCurvePointFormat)`，其中 `Cipher` 与扩展为**原序**、GREASE 值 `0x0a0a…0xfafa` 被剥除；JA4 的 A 段含 `t` + 版本 2 字符 + `d/i`（有无 SNI）+ 两位 cipher 数 + 两位扩展数 + ALPN 首末字符，B 段是**升序排序后** cipher 串的 SHA-256 前 12 位，C 段是**排序后扩展（剔除 SNI 与 ALPN）+ 原序 signature_algorithms** 的 SHA-256 前 12 位。纯 Go 客户端存在四项硬差距：① 不发 GREASE（浏览器每次连接会在 cipher、扩展、命名组等位置插入随机 GREASE，JA3 剥离后虽不改变 JA3 字符串，但 JA4 的扩展计数与 `JA4_o` 原序变体受影响）；② ClientHello 扩展集合与发送顺序固定由 `crypto/tls` 决定，配置面不可排序；③ TLS 1.3 的 `cipher_suites` 列表顺序不可由 `CipherSuites` 调整；④ `ec_point_formats` 固定为 `0`（uncompressed）。因此**仅改 ALPN 与 `MinVersion`/`MaxVersion` 只能改变 JA4 A 段的部分子字段与 JA3 的 SSLVersion 段，无法完全对齐 Chrome 的 JA3/JA4**；即便对齐 A 段，C 段仍受签名算法与扩展集合支配。抓包或 Zeek `ja3.log`/`ja4.log` 与浏览器基线比对时，应逐段列出差距，不以「已伪装」概括。

5. **Schannel 路径与可调空间**。Windows 原生 Schannel 通过 `SCHANNEL_CRED`（`dwVersion`、`dwFlags` 中的 `SCH_CRED_NO_DEFAULT_CREDS`/`SCH_CRED_MANUAL_CRED_VALIDATION`、`gr bitSet` 协议位 `SP_PROT_TLS1_2_CLIENT`/`SP_PROT_TLS1_3_CLIENT`）或 `SCH_CREDENTIALS`（`dwVersion=SCH_CREDENTIALS_VERSION`、`dwProtocol`、`fEnabledProtocols`、`cSupportedAlgs`/`palgSupportedAlgs`）限定协议版本与算法套件；扩展集合（SNI、ALPN、supported_groups、签名算法、GREASE 等）由系统 Schannel 策略与注册表/组策略决定，应用层可调空间远小于 Go，且不同 Windows build 的默认套件与扩展顺序不同。下方对照片段仅展示凭据结构与协议/算法限定，**不调用 `InitializeSecurityContext` 的完整握手，不参与本卡 Go 单文件拼合**，仅用于在靶场解释「系统栈指纹随系统策略变化」的生成原因。

```cpp
// Schannel 对照片段（C++17，仅文档说明，不属于 TLS指纹与ALPN_SNI配置.go）
// 用途：展示 SCH_CREDENTIALS 限定 TLS 1.2/1.3 与算法列表的字段位置；
//       扩展集合由系统 Schannel 策略决定，这里不设置也不模拟 GREASE/扩展顺序。
#include <windows.h>
#include <schannel.h>
#include <vector>

// buildSchannelCred：填充 SCH_CREDENTIALS 的协议与算法白名单；输入空的 cred 结构，
// 输出写入 dwVersion/dwProtocol/fEnabledProtocols 与 algSupportedAlgs；
// 返回 false 表示算法列表为空（调用方按 E_ARG 处理），不发起任何网络连接。
bool buildSchannelCred(SCH_CREDENTIALS& cred, std::vector<ALG_ID>& algSupportedAlgs) {
    // 靶场示例算法：ECDHE + AES-GCM 的 TLS 1.2 套件；TLS 1.3 套件由系统策略管理
    algSupportedAlgs = { CALG_ECDHE, CALG_AES_256, CALG_AES_128, CALG_SHA_384, CALG_SHA_256 };
    ZeroMemory(&cred, sizeof(cred));
    cred.dwVersion = SCH_CREDENTIALS_VERSION;  // 使用新版结构（旧结构为 SCHANNEL_CRED）
    cred.dwFlags = SCH_CRED_NO_DEFAULT_CREDS;  // 不自动提供默认客户端证书
    // 仅允许 TLS 1.2 与 TLS 1.3 客户端；禁用 SSL3.0/TLS1.0/TLS1.1
    cred.dwProtocol = SP_PROT_TLS1_2_CLIENT | SP_PROT_TLS1_3_CLIENT;
    cred.cSupportingContexts = 0;              // 不指定额外支持上下文
    // p algSupportedAlgs 仅影响 Schannel 可用的算法集合，不决定扩展发送顺序
    cred.palgSupportedAlgs = algSupportedAlgs.data();
    cred.cSupportedAlgs = static_cast<DWORD>(algSupportedAlgs.size());
    return !algSupportedAlgs.empty();
}
```
条件：仅作为 Windows 10/11 x64 上的字段对照；需 `schannel.h`、`secur32.lib`，本卡不编译此片段；实际 ALPN/SNI 需另经 `InitializeSecurityContext` 的应用缓冲区或 `SCH_CREDENTIALS` 扩展配置，随 Windows build 核对。
检测/噪声：无独立行为；本片段不建立连接，只说明 Schannel 凭据字段；在真实程序中由系统策略决定的扩展集合会映射到 Zeek `ja3.log`/`ja4.log` 与 Windows Schannel 事件日志。

6. **失败与观测口径**。客户端 CA 校验失败、`<SNI_NAME>` 不在证书 SAN 内、未知密件套/曲线名或 ALPN 无交集均在握手阶段失败，按 D02 归 `E_VERIFY`（退出 3），不自动降级明文、不设置 `InsecureSkipVerify`；连接被拒或超时归 `E_NET`/`E_TIMEOUT`（退出 2）；配置文件访问被拒归 `E_PERM`（退出 4）。所有日志只写握手参数、名称、长度与时间，不打印私钥、证书全文、令牌或真实地址；`--selftest` 只做四层配置合并、参数解析与（若证书存在）`<SNI_NAME>` 的 SAN 核对，不监听、不建连。

### 配置、占位符与日志

占位符按 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）第 2、3、6 节取值与四层合并：`命令行参数 > CSKF_* 环境变量 > JSON 字段 > 编译期默认值`。表中前 7 项为 D02 固定表项；`<SNI_NAME>`、`<ALPN_LIST>`、`<CIPHER_SUITE_SET>`、`<CURVE_PREF>` 为清单行要求的本卡补充项，沿用 D02 命名规则（JSON 小写下划线、环境变量 `CSKF_` 加字段名大写、Go 侧用包级 `var` 配合 `-ldflags -X main.<var>` 覆盖，仅作靶场默认）。本卡只列用到的项：

| 占位符 | 类型与默认值（D02/本卡） | JSON 字段 | 环境变量 | 编译期默认值变量 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `defaultConfigFile` | `--config` | JSON 配置文件路径，≤1 MiB、UTF-8 无 BOM |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `defaultLogLevel` | `--log-level` | JSON Lines 日志过滤阈值 |
| `<C2_HOST>` | host，默认 `127.0.0.1`（D02 2.2） | `c2_host` | `CSKF_C2_HOST` | `defaultC2Host` | `--c2-host` | 客户端连接与服务端监听的靶场主机；仅回环/私网/`.test` |
| `<C2_PORT>` | uint16，默认 `8443`，1–65535（D02 2.2） | `c2_port` | `CSKF_C2_PORT` | `defaultC2Port` | `--c2-port` | 靶场 TLS 服务端口 |
| `<SNI_NAME>` | string，默认 `lab.test`（本卡补充；1–253 字符 `[A-Za-z0-9.-]`） | `sni_name` | `CSKF_SNI_NAME` | `defaultSniName` | `--sni-name` | `tls.Config.ServerName`（SNI 与证书主机名校验），须在服务端证书 SAN 内 |
| `<ALPN_LIST>` | string，默认 `h2,http/1.1`（本卡补充；逗号分隔 1–8 项，每项 1–32 个可见 ASCII） | `alpn_list` | `CSKF_ALPN_LIST` | `defaultAlpnList` | `--alpn-list` | `tls.Config.NextProtos`；服务端协商偏好顺序 |
| `<CIPHER_SUITE_SET>` | string，默认 `TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256,TLS_ECDHE_RSA_WITH_AES_128_GCM_SHA256`（本卡补充；逗号分隔 1–32 项 Go `CipherSuiteName` 或 `0xXXXX`） | `cipher_suite_set` | `CSKF_CIPHER_SUITE_SET` | `defaultCipherSuiteSet` | `--cipher-suite-set` | `tls.Config.CipherSuites`，仅影响 TLS 1.2 及以下套件顺序 |
| `<CURVE_PREF>` | string，默认 `X25519,P-256,P-384`（本卡补充；逗号分隔 1–8 项，取值 `X25519`/`P-256`/`P-384`/`P-521`） | `curve_pref` | `CSKF_CURVE_PREF` | `defaultCurvePref` | `--curve-pref` | `tls.Config.CurvePreferences`，决定 `supported_groups` 顺序 |
| `<TLS_CA>` | path，默认 `./certs/ca.crt`（D02 2.3） | `tls_ca` | `CSKF_TLS_CA` | `defaultTlsCA` | `--tls-ca` | 客户端信任的根 CA（严格校验，不设 `InsecureSkipVerify`） |
| `<TLS_CERT>` | path，默认 `./certs/server.crt`（D02 2.3） | `tls_cert` | `CSKF_TLS_CERT` | `defaultTlsCert` | `--tls-cert` | 服务端叶证书（SAN 须覆盖 `<SNI_NAME>`） |
| `<TLS_KEY>` | path，默认 `./certs/server.key`（D02 2.3） | `tls_key` | `CSKF_TLS_KEY` | `defaultTlsKey` | `--tls-key` | 服务端私钥，只加载不输出内容 |

本卡程序专有选项（命令行专有，不扩展 D02 占位符表）：`--role client|server|loopback`（默认 `loopback`）、`--selftest`（只读配置、参数与 SAN 核对）、`--help`。合并顺序规则：默认 `./cskf.json` 不存在时跳过文件层并记 `config.missing` WARN；显式 `--config`/`CSKF_CONFIG` 不存在退出 1（`E_ARG`），拒绝访问退出 4（`E_PERM`）；JSON 语法错误、BOM、非 UTF-8、重复键、尾随内容、顶层非对象、空文件或超 1 MiB 退出 3（`E_JSON`）；字段类型不符、环境变量整数解析失败退出 3（`E_VERIFY`）；枚举非法、数值越界、占位符格式不符、未知密件套/曲线名退出 1（`E_ARG`）；未知字段忽略并记一次 `config.unknown_fields` WARN，不打印字段值。

隔离靶场 `cskf.json` 示例（仅本卡字段；`<SNI_NAME>=lab.test` 时服务端证书 SAN 须写 `DNS:lab.test`，若使用 `<C2_HOST>=127.0.0.1` 直连则把 `sni_name` 改为 `127.0.0.1` 且证书 SAN 写 `IP:127.0.0.1`）：

```json
{
  "log_level": "INFO",
  "c2_host": "127.0.0.1",
  "c2_port": 8443,
  "sni_name": "lab.test",
  "alpn_list": "h2,http/1.1",
  "cipher_suite_set": "TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256,TLS_ECDHE_RSA_WITH_AES_128_GCM_SHA256",
  "curve_pref": "X25519,P-256,P-384",
  "tls_ca": "./certs/ca.crt",
  "tls_cert": "./certs/server.crt",
  "tls_key": "./certs/server.key"
}
```
条件：仅在隔离靶场临时目录使用；不含真实令牌、私钥、真实域名或主机信息；测试后删除，不提交入库。可用 `jq -e . cskf.json >/dev/null` 校验语法，用 `openssl x509 -in ./certs/server.crt -noout -ext subjectAltName` 核对 SAN 是否覆盖 `sni_name`。
检测/噪声：读取配置文件不产生网络或证书存储改动；`config.loaded` 只记合并后的主机、端口、SNI、ALPN 与套件/曲线个数，`tls_key` 只记路径，不打印配置全文或私钥。

`stderr` 日志按 D02 第 4 节输出 JSON Lines（UTF-8 无 BOM，每行一个完整 JSON 对象，单条 ≤4 KiB）：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `tls-fingerprint`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字节）；可选 `err`、`remote_addr`（仅 `IP:端口`）、`bytes`、`duration_ms`，不新增扩展字段。事件名：`config.missing`、`config.unknown_fields`、`config.loaded`、`selftest.begin`、`selftest.ok`、`tls.client_params`、`tls.server_params`、`tls.client_hello_observed`、`tls.client_handshake`、`tls.server_handshake`、`tls.http_response`、`tls.gap_note`、`fatal`。

一条虚构的 `loopback` 成功流程日志示例（时间戳、名称与计数为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.100Z","level":"INFO","component":"tls-fingerprint","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: c2_host=127.0.0.1 c2_port=8443 sni_name=lab.test alpn=2 ciphers=2 curves=3 tls_key=./certs/server.key"}
{"ts":"2026-12-22T08:00:00.120Z","level":"INFO","component":"tls-fingerprint","event":"tls.client_params","session_id":"","task_id":"","rc":0,"msg":"client tls.Config: ver=1.2..1.3 sni=lab.test alpn=h2,http/1.1 ciphers=tls12_only curves=X25519,P-256,P-384 grease=0"}
{"ts":"2026-12-22T08:00:00.140Z","level":"INFO","component":"tls-fingerprint","event":"tls.client_hello_observed","session_id":"","task_id":"","rc":0,"msg":"ClientHelloInfo: sni=lab.test ciphers=5 curves=3 points=1 sigschemes=4 alpn=h2,http/1.1 vers=771-772 sni_in_san=1 ja3_partial=771-772,4865-4866-4867-49195-49199,EXT_BY_GO,29-23-24,0 ja4_a_hint=t13d05??h2","remote_addr":"127.0.0.1:8443"}
{"ts":"2026-12-22T08:00:00.150Z","level":"INFO","component":"tls-fingerprint","event":"tls.client_handshake","session_id":"","task_id":"","rc":0,"msg":"handshake ok: sni=lab.test alpn=h2 version=0x0303 cipher=TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256 san_match=1","remote_addr":"127.0.0.1:8443","duration_ms":30}
{"ts":"2026-12-22T08:00:00.151Z","level":"WARN","component":"tls-fingerprint","event":"tls.gap_note","session_id":"","task_id":"","rc":0,"msg":"pure Go client: no GREASE, fixed extension order, TLS1.3 cipher order fixed; JA3/JA4 not Chrome-aligned; verify with capture/Zeek"}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行可用 `jq -c .` 校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`ja3_partial`/`ja4_a_hint` 为配置面与 `ClientHelloInfo` 推导值，含 `EXT_BY_GO` 标记，不能当作抓包 JA3/JA4；不含私钥、证书全文或令牌。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 配置、参数与 SAN 核对通过；`client`/`server`/`loopback` 握手与最小 HTTP 应答完成 |
| 1 | `E_ARG` | 未知参数或缺值；`--role`/`--log-level` 非枚举；`--c2-port` 越界；`<C2_HOST>`/`<SNI_NAME>`/`<ALPN_LIST>`/`<CIPHER_SUITE_SET>`/`<CURVE_PREF>` 格式非法或含不支持的套件/曲线名；显式 `--config`/`CSKF_CONFIG` 不存在 |
| 2 | `E_NET` / `E_TIMEOUT` | 连接被拒/重置、DNS 解析失败、读写或握手超时、监听端口被占用且非权限错误 |
| 3 | `E_VERIFY` / `E_JSON` / `E_FRAME` | `<TLS_CA>`/`<TLS_CERT>`/`<TLS_KEY>` 解析失败；`<SNI_NAME>` 不在证书 SAN 内；x509 信任链或主机名校验失败；ALPN 无交集；JSON 语法/BOM/非 UTF-8/重复键/超 1 MiB/空文件；字段类型不符或环境变量整数解析失败；最小 HTTP 请求格式不符 |
| 4 | `E_PERM` | 配置文件、CA、证书或私钥读取被拒；监听低端口或端口绑定被系统拒绝 |

构建：`go build -o tls-fingerprint-lab TLS指纹与ALPN_SNI配置.go`（Go 1.22+，仅需标准库，不提交二进制；如需改变编译期默认占位符值，可用 `go build -ldflags "-X main.defaultSniName=lab.test"` 且只填靶场值）。

校验：`tls-fingerprint-lab --selftest`（只读合并配置、解析 ALPN/套件/曲线并核对 `<SNI_NAME>` 是否在证书 SAN 内，退出 0 表示通过）；`jq -e . cskf.json >/dev/null`；`openssl x509 -in ./certs/server.crt -noout -ext subjectAltName`；`jq -c .` 逐行校验日志。

## 代码单元

源码按职责分为 13 段，下方每段依次给出解析、代码块与 `条件：`/`检测/噪声：` 两行。各段按源码顺序拼合（去掉各块首行段标注注释）即为完整可构建的单文件 `TLS指纹与ALPN_SNI配置.go`；Schannel 对照片段在「调用链关键约定与易错点」中单独给出，不参与拼合。

### 1. 文件头、导入、编译期默认占位符与错误类型

本段给出 `TLS指纹与ALPN_SNI配置.go` 的包声明、标准库导入、包级编译期默认值变量（对应 D02 的 `-ldflags -X main.<var>` 注入）、长度与超时常量以及 `CardError`。所有默认地址与名称均指向回环或 `.test` 靶场，真实主机、令牌与私钥不写入源码。

```go
// TLS指纹与ALPN_SNI配置.go 第 1/13 段：文件头、编译期默认占位符与错误类型
// TLS指纹与ALPN_SNI配置.go —— R-C2X-74 TLS 指纹与 ALPN/SNI 伪装配置（仅隔离靶场）
// 用途：按四层配置构造 Go crypto/tls 客户端与服务端参数，在回环地址完成握手，
//       记录 ALPN/SNI/版本/套件/曲线与 ClientHelloInfo 观测值，并标注 JA3/JA4 差距。
// 输入：--config/CSKF_CONFIG（D02 四层合并）、--role、--selftest、--help 与各项占位符。
// 依赖：Go 1.22+ 标准库（crypto/tls、crypto/x509、encoding/json 等）；不依赖第三方包。
// 输出：stderr 上 JSON Lines 日志（D02 第 4 节）；stdout 上 --help/--selftest 摘要；
//       退出码 0–4 按 D02 第 5.1 节；不写真实地址、令牌、私钥或载荷。
package main

import (
	"bufio"
	"crypto/tls"
	"crypto/x509"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"os"
	"strconv"
	"strings"
	"time"
)

// 包级默认值与 D02 编译期宏对应；可用 go build -ldflags "-X main.defaultSniName=..." 覆盖，
// 但只允许填回环/私网/.test 靶场值，不得写真实 C2 地址或真实域名。
var (
	defaultConfigFile     = "./cskf.json"
	defaultLogLevel       = "INFO"
	defaultC2Host         = "127.0.0.1"
	defaultC2Port         = 8443
	defaultSniName        = "lab.test"
	defaultAlpnList       = "h2,http/1.1"
	defaultCipherSuiteSet = "TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256,TLS_ECDHE_RSA_WITH_AES_128_GCM_SHA256"
	defaultCurvePref      = "X25519,P-256,P-384"
	defaultTlsCA          = "./certs/ca.crt"
	defaultTlsCert        = "./certs/server.crt"
	defaultTlsKey         = "./certs/server.key"
)

// 常量集中约束 D02 的配置/日志上限与靶场握手超时，避免网络等待无限挂起。
const (
	kMaxConfigBytes  = 1048576     // D02：配置文件上限 1 MiB
	kMaxLogMsg       = 256         // D02：msg/err 单行上限 256 字节
	kDialTimeout     = 5 * time.Second
	kHandshakeLimit  = 10 * time.Second
	kReadLimit       = 5 * time.Second
	kWriteLimit      = 5 * time.Second
	kMaxRequestBytes = 4096        // 只读最小 GET 请求行，限制读入量
	kComponent       = "tls-fingerprint"
	kGapNote         = "pure Go: no GREASE, fixed ext order, TLS1.3 cipher order fixed"
)

// CardError 携带 D02 第 5.1 节退出码（0–4）与第 5.2 节错误短码，由 main 统一写 fatal 日志。
type CardError struct {
	Code      int
	ShortCode string
	Detail    string
}

// Error 实现 error 接口，供 errors.As 提取退出码与短码；不直接打印到日志正文。
func (e *CardError) Error() string { return e.ShortCode + ": " + e.Detail }

// fail 构造 CardError 的简短辅助函数，集中产生所有受控失败分支。
func fail(code int, shortCode, detail string) error {
	return &CardError{Code: code, ShortCode: shortCode, Detail: detail}
}
```
条件：见卡头前提；本段另需 Go 1.22+ 编译，仅使用标准库；默认占位符只指向回环与 `.test`。
检测/噪声：无独立行为，随主流程（配置合并、握手与收尾）触发；本段只有编译期声明与类型定义，不产生文件、进程或网络事件。

### 2. JSON Lines 日志与字符串辅助

本段实现 D02 第 4 节 `stderr` JSON Lines 日志：`utcNow` 生成 RFC 3339 UTC 毫秒时间戳，`jsonEscape` 与 `clipUtf8` 保证单行合法 UTF-8，`levelRank` 把级别名映射为过滤阈值，`emitLog` 输出固定字段并按非空决定是否附加可选字段。日志不含私钥、证书全文或令牌。

```go
// TLS指纹与ALPN_SNI配置.go 第 2/13 段：JSON Lines 日志与字符串辅助
// utcNow：返回 RFC 3339 UTC 毫秒时间戳（带 Z）；输入为系统时钟，不依赖本地时区。
func utcNow() string {
	return time.Now().UTC().Format("2006-01-02T15:04:05.000Z")
}

// jsonEscape：按 RFC 8259 转义引号、反斜杠与 C0 控制字符，输出不含外层引号；UTF-8 原样保留。
func jsonEscape(s string) string {
	var b strings.Builder
	for _, r := range s {
		switch {
		case r == '"' || r == '\\':
			b.WriteByte('\\')
			b.WriteRune(r)
		case r < 0x20:
			fmt.Fprintf(&b, "\\u%04x", r)
		default:
			b.WriteRune(r)
		}
	}
	return b.String()
}

// clipUtf8：按字节上限截断并在 UTF-8 字符边界回退，避免日志在字符中间切断。
func clipUtf8(s string, maxBytes int) string {
	if len(s) <= maxBytes || maxBytes <= 0 {
		return s
	}
	n := maxBytes
	for n > 0 && (s[n]&0xC0) == 0x80 {
		n--
	}
	return s[:n]
}

// levelRank：把日志级别名映射为 0..3 阈值；输入级别字符串，返回 -1 表示非法枚举。
func levelRank(name string) int {
	switch name {
	case "DEBUG":
		return 0
	case "INFO":
		return 1
	case "WARN":
		return 2
	case "ERROR":
		return 3
	default:
		return -1
	}
}

// emitLog：向 stderr 写一行 D02 第 4 节 JSON Lines；输入级别、事件名、rc、msg 与可选 err/remote/bytes/durationMs。
// 固定字段必出，session_id/task_id 恒空串；低于 gLogLevel 的消息丢弃；写失败不影响退出码。
func emitLog(level, event string, rc int, msg, errText, remote string, bytes, durationMs int64) {
	if levelRank(level) < gLogLevel {
		return
	}
	line := `{"ts":"` + utcNow() + `","level":"` + level + `","component":"` + kComponent +
		`","event":"` + event + `","session_id":"","task_id":"","rc":` + strconv.Itoa(rc) +
		`,"msg":"` + jsonEscape(clipUtf8(msg, kMaxLogMsg)) + `"`
	if errText != "" {
		line += `,"err":"` + jsonEscape(clipUtf8(errText, kMaxLogMsg)) + `"`
	}
	if remote != "" {
		line += `,"remote_addr":"` + jsonEscape(clipUtf8(remote, kMaxLogMsg)) + `"`
	}
	if bytes >= 0 {
		line += `,"bytes":` + strconv.FormatInt(bytes, 10)
	}
	if durationMs >= 0 {
		line += `,"duration_ms":` + strconv.FormatInt(durationMs, 10)
	}
	fmt.Fprintln(os.Stderr, line+"}")
}

// gLogLevel 保存当前日志阈值，由 loadConfig 在四层合并后更新。
var gLogLevel = levelRank(defaultLogLevel)
```
条件：见卡头前提；本段另需 `stderr` 可写；日志为本程序自产记录，重定向到临时文件由调用方负责权限与清理。
检测/噪声：无独立系统行为，随主流程（配置加载、握手观测与失败分支）触发；行长度受 `kMaxLogMsg` 约束，不含密钥与令牌。

### 3. UTF-8 校验与顶层 JSON 对象解析

本段以 `validUtf8` 按 RFC 3629 校验配置文本编码，再基于标准库 `encoding/json` 流式读取顶层对象：`parseRootObject` 逐键检查重复、拒绝顶层非对象与尾随内容，`jsonVal` 只区分字符串、数字与其他类型；嵌套结构语法由 `json.Decoder` 校验，已知字段类型不符留给合并层处理。

```go
// TLS指纹与ALPN_SNI配置.go 第 3/13 段：UTF-8 校验与顶层 JSON 对象解析
// validUtf8：按 RFC 3629 校验字节串；拒绝截断序列、过长编码、U+D800..U+DFFF 与超过 U+10FFFF 的码点。
func validUtf8(s string) bool {
	for i := 0; i < len(s); {
		c := s[i]
		if c < 0x80 {
			i++
			continue
		}
		n := 0
		switch {
		case c&0xE0 == 0xC0:
			n = 2
		case c&0xF0 == 0xE0:
			n = 3
		case c&0xF8 == 0xF0:
			n = 4
		}
		if n == 0 || i+n > len(s) {
			return false
		}
		cp := uint32(c & (0x7F >> n))
		for k := 1; k < n; k++ {
			if s[i+k]&0xC0 != 0x80 {
				return false
			}
			cp = (cp << 6) | uint32(s[i+k]&0x3F)
		}
		// 过长编码、越界与 UTF-16 代理项均按非法 UTF-8 拒绝
		if (n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) || (n == 4 && cp < 0x10000) ||
			cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF) {
			return false
		}
		i += n
	}
	return true
}

// jsonVal：顶层字段值；isString/isNumber/isOther 供合并层区分类型，text 保存字符串或数字词法。
type jsonVal struct {
	isString bool
	isNumber bool
	isOther  bool
	text     string
}

// parseRootObject：用 encoding/json 流式读取顶层对象并逐键查重；拒绝顶层非对象与尾随内容。
// 输入已通过 UTF-8 与 BOM 校验的配置文本，输出字段名到值的映射及错误原因字符串。
func parseRootObject(text string) (map[string]jsonVal, string) {
	dec := json.NewDecoder(strings.NewReader(text))
	dec.UseNumber()
	tok, err := dec.Token()
	if err != nil || tok != json.Delim('{') {
		return nil, "top-level JSON object required"
	}
	fields := map[string]jsonVal{}
	for dec.More() {
		// 键用 Token 逐个读取，以便显式检测重复键（encoding/json 默认静默取后者）。
		kt, err := dec.Token()
		if err != nil {
			return nil, "object key expected"
		}
		key, ok := kt.(string)
		if !ok {
			return nil, "object key expected"
		}
		if _, dup := fields[key]; dup {
			return nil, "duplicate key: " + key
		}
		var raw json.RawMessage
		if err := dec.Decode(&raw); err != nil {
			return nil, "invalid value for key: " + key
		}
		// 只区分字符串、数字与其他类型，嵌套结构语法已由 dec.Decode 校验。
		v := jsonVal{}
		trimmed := strings.TrimSpace(string(raw))
		if strings.HasPrefix(trimmed, `"`) {
			if err := json.Unmarshal(raw, &v.text); err != nil {
				return nil, "invalid string literal for key: " + key
			}
			v.isString = true
		} else if _, err := strconv.ParseFloat(trimmed, 64); err == nil {
			v.isNumber, v.text = true, trimmed
		} else {
			v.isOther = true // null、布尔、数组与对象：已知字段在合并层按类型不符拒绝
		}
		fields[key] = v
	}
	if tok, err = dec.Token(); err != nil || tok != json.Delim('}') {
		return nil, "unterminated root object"
	}
	if _, err = dec.Token(); err != io.EOF {
		return nil, "trailing content after JSON object"
	}
	return fields, ""
}
```
条件：见卡头前提；本段另需配置文本已由 `readConfigText` 限制 ≤1 MiB、无 UTF-8 BOM；重复键只检查顶层字段，嵌套对象由标准库按 RFC 8259 解析。
检测/噪声：无独立行为，随主流程（配置合并）触发；纯内存解析，不产生文件、进程或网络事件。

### 4. 配置文件读取与字符串取值辅助

本段实现 `readConfigText`：按配置路径读取 ≤1 MiB 文本，显式路径不存在退 `E_ARG`，默认路径不存在记 `config.missing` WARN 并跳过文件层，拒绝访问退 `E_PERM`，空文件、BOM 与非法 UTF-8 退 `E_JSON`；`chooseString` 提供四层合并中字符串字段的公共取值逻辑。

```go
// TLS指纹与ALPN_SNI配置.go 第 4/13 段：配置文件读取与字符串取值辅助
// chooseString：按 CLI > CSKF_* 环境变量 > JSON 字符串 > 默认值取值；类型不符归 E_VERIFY(3)。
func chooseString(cliSet bool, cliVal, envKey, jsonKey string, fields map[string]jsonVal, def string) (string, error) {
	if cliSet {
		return cliVal, nil
	}
	if v := os.Getenv(envKey); v != "" {
		return v, nil
	}
	if v, ok := fields[jsonKey]; ok {
		if !v.isString {
			return "", fail(3, "E_VERIFY", jsonKey+" must be a JSON string")
		}
		return v.text, nil
	}
	return def, nil
}

// readConfigText：读取 JSON 配置文件并做 D02 文件层校验；loaded 表示文件层是否实际加载。
// 显式路径缺失 E_ARG(1)、拒绝访问 E_PERM(4)、超限/空/BOM/非 UTF-8 归 E_JSON(3)。
func readConfigText(path string, explicit bool) (string, bool, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		if errors.Is(err, os.ErrNotExist) {
			if explicit {
				return "", false, fail(1, "E_ARG", "explicit config file not found")
			}
			emitLog("WARN", "config.missing", 0, "default config missing; file layer skipped", "", "", -1, -1)
			return "", false, nil
		}
		if errors.Is(err, os.ErrPermission) {
			return "", false, fail(4, "E_PERM", "config read access denied")
		}
		return "", false, fail(2, "E_INTERNAL", "config read failed: "+err.Error())
	}
	if len(data) == 0 {
		return "", false, fail(3, "E_JSON", "config file is empty")
	}
	if len(data) > kMaxConfigBytes {
		return "", false, fail(3, "E_JSON", "config exceeds 1 MiB")
	}
	if len(data) >= 3 && data[0] == 0xEF && data[1] == 0xBB && data[2] == 0xBF {
		return "", false, fail(3, "E_JSON", "UTF-8 BOM is not allowed")
	}
	text := string(data)
	if !validUtf8(text) {
		return "", false, fail(3, "E_JSON", "config is not valid UTF-8")
	}
	return text, true, nil
}
```
条件：见卡头前提；本段另需配置文件路径可读；`parseRootObject` 与 `readConfigText` 由 `loadConfig` 调用，字符串字段在合并层校验。
检测/噪声：`os.ReadFile` 在调用方受控目录留下文件访问记录（如 Sysmon 11 或对象访问审计）；`config.missing` 只记 WARN，不打印路径内容或配置全文。

### 5. 选项结构与命令行解析

本段定义 `Options` 与 `parseArgs`：`--role client|server|loopback`、`--config`、`--selftest`、`--help` 以及 9 个占位符对应的命令行开关；只解析与范围校验，未知参数、缺值、端口越界与禁用角色名统一抛 `E_ARG`（退出 1）。`--help` 打印用法后以 0 退出。

```go
// TLS指纹与ALPN_SNI配置.go 第 5/13 段：选项结构与命令行解析
// Options 保存命令行显式值与来源标记；来源标记决定合并优先级中命令行能否覆盖下层。
type Options struct {
	Role, ConfigPath                                             string
	C2Host, SniName, AlpnList, CipherSuiteSet, CurvePref         string
	TlsCA, TlsCert, TlsKey, LogLevel                             string
	C2Port                                                       uint16
	ExplicitConfig, Selftest                                     bool
	CliC2Host, CliC2Port, CliSni, CliAlpn, CliCiphers, CliCurves bool
	CliCA, CliCert, CliKey, CliLogLevel                          bool
}

// parseUint16Dec：严格解析 1–65535 十进制端口；空串、符号、溢出或 0 返回 false。
func parseUint16Dec(s string) (uint16, bool) {
	if s == "" {
		return 0, false
	}
	var v uint64
	for i := 0; i < len(s); i++ {
		if s[i] < '0' || s[i] > '9' {
			return 0, false
		}
		v = v*10 + uint64(s[i]-'0')
		if v > 65535 {
			return 0, false
		}
	}
	return uint16(v), v >= 1
}

// usage：向 stdout 打印本卡命令行用法与四层配置优先级；不输出任何真实地址或凭据。
func usage() {
	fmt.Print("TLS fingerprint & ALPN/SNI lab config (R-C2X-74, loopback only)\n" +
		"  --role <client|server|loopback>   run mode (default loopback)\n" +
		"  --config <file>      JSON config (CLI > CSKF_* > JSON > default)\n" +
		"  --c2-host <host>     test host (default 127.0.0.1)\n" +
		"  --c2-port <port>     test port 1..65535 (default 8443)\n" +
		"  --sni-name <name>    SNI / certificate SAN name\n" +
		"  --alpn-list <list>   comma-separated ALPN protocols\n" +
		"  --cipher-suite-set <list>  comma-separated Go TLS 1.2 cipher suite names or 0xXXXX\n" +
		"  --curve-pref <list>  comma-separated X25519,P-256,P-384,P-521\n" +
		"  --tls-ca|--tls-cert|--tls-key <path>  lab CA / server cert / server key\n" +
		"  --log-level <L>      DEBUG|INFO|WARN|ERROR\n" +
		"  --selftest           validate config, lists and certificate SAN only\n" +
		"  --help               print this message\n")
}

// parseArgs：顺序扫描 argv，填入 Options 并标记显式来源；返回 error 统一为 E_ARG(1)。
func parseArgs(args []string) (Options, error) {
	var o Options
	o.Role = "loopback"
	for i := 0; i < len(args); i++ {
		a := args[i]
		if a == "--help" {
			usage()
			os.Exit(0)
		}
		need := func(name string) (string, error) {
			if i+1 >= len(args) {
				return "", fail(1, "E_ARG", name+" requires a value")
			}
			i++
			return args[i], nil
		}
		// 无值开关与带值开关分开处理，避免把下一个选项误当参数值。
		switch a {
		case "--selftest":
			o.Selftest = true
			continue
		case "--role", "--config", "--c2-host", "--c2-port", "--sni-name", "--alpn-list",
			"--cipher-suite-set", "--curve-pref", "--tls-ca", "--tls-cert", "--tls-key", "--log-level":
		default:
			return o, fail(1, "E_ARG", "unknown argument: "+a)
		}
		v, err := need(a)
		if err != nil {
			return o, err
		}
		switch a {
		case "--role":
			if v != "client" && v != "server" && v != "loopback" {
				return o, fail(1, "E_ARG", "--role must be client, server or loopback")
			}
			o.Role = v
		case "--config":
			o.ConfigPath, o.ExplicitConfig = v, true
		case "--c2-host":
			o.C2Host, o.CliC2Host = v, true
		case "--c2-port":
			p, ok := parseUint16Dec(v)
			if !ok {
				return o, fail(1, "E_ARG", "--c2-port must be an integer in 1..65535")
			}
			o.C2Port, o.CliC2Port = p, true
		case "--sni-name":
			o.SniName, o.CliSni = v, true
		case "--alpn-list":
			o.AlpnList, o.CliAlpn = v, true
		case "--cipher-suite-set":
			o.CipherSuiteSet, o.CliCiphers = v, true
		case "--curve-pref":
			o.CurvePref, o.CliCurves = v, true
		case "--tls-ca":
			o.TlsCA, o.CliCA = v, true
		case "--tls-cert":
			o.TlsCert, o.CliCert = v, true
		case "--tls-key":
			o.TlsKey, o.CliKey = v, true
		case "--log-level":
			o.LogLevel, o.CliLogLevel = v, true
		}
	}
	return o, nil
}
```
条件：见卡头前提；`--help` 直接退出 0；`--role` 默认 `loopback`，其余默认宏在 `loadConfig` 合并；所有非法参数在任何文件读取或网络连接前以 1 退出。
检测/噪声：纯内存参数解析，不产生网络连接或证书操作；非法参数经 `fatal` 日志输出 `E_ARG`，不含参数值中的敏感信息（本卡不接受令牌参数）。

### 6. 四层配置合并与占位符格式校验

本段定义 `Config` 与 `loadConfig`：按「命令行 > `CSKF_*` > JSON > 包级默认」合并 10 项配置，校验 `log_level` 枚举、`c2_port` 类型/范围、`<C2_HOST>`/`<C2_PORT>` 的靶场边界与 `<SNI_NAME>` 格式；忽略未知字段并记一次 `config.unknown_fields` WARN，日志中只输出脱敏后的配置摘要与证书路径，不打印私钥内容。

```go
// TLS指纹与ALPN_SNI配置.go 第 6/13 段：四层配置合并与占位符格式校验
// Config 保存合并并最终校验通过的全部配置字段；不保存令牌或私钥内容。
type Config struct {
	Role, LogLevel                                              string
	C2Host, SniName, AlpnList, CipherSuiteSet, CurvePref        string
	TlsCA, TlsCert, TlsKey                                      string
	C2Port                                                      uint16
}

// validHostName：D02 host 与 <SNI_NAME> 共用格式；支持 IP 字面量、localhost 与 [A-Za-z0-9.-] 名称。
func validHostName(h string) bool {
	if h == "::1" || net.ParseIP(h) != nil {
		return true
	}
	if len(h) == 0 || len(h) > 253 || h[0] == '.' || h[len(h)-1] == '.' ||
		h[0] == '-' || h[len(h)-1] == '-' || strings.Contains(h, "..") {
		return false
	}
	for i := 0; i < len(h); i++ {
		c := h[i]
		ok := (c >= '0' && c <= '9') || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '.' || c == '-'
		if !ok {
			return false
		}
	}
	return true
}

// isLabHost：把 <C2_HOST> 限制在回环、RFC 1918 私网、localhost 与 .test 保留域，拒绝公网地址。
func isLabHost(h string) bool {
	lower := strings.ToLower(h)
	if lower == "localhost" || lower == "::1" || strings.HasSuffix(lower, ".test") {
		return true
	}
	ip := net.ParseIP(lower)
	if ip == nil {
		return false
	}
	if v4 := ip.To4(); v4 != nil {
		return v4[0] == 127 || v4[0] == 10 ||
			(v4[0] == 172 && v4[1] >= 16 && v4[1] <= 31) ||
			(v4[0] == 192 && v4[1] == 168)
	}
	return false
}

// loadConfig：完成四类占位符的合并与校验，并更新全局日志阈值 gLogLevel。
func loadConfig(o Options) (Config, error) {
	var cfg Config
	cfg.Role = o.Role
	path := o.ConfigPath
	explicit := o.ExplicitConfig
	if path == "" {
		if env := os.Getenv("CSKF_CONFIG"); env != "" {
			path, explicit = env, true
		} else {
			path = defaultConfigFile
		}
	}
	text, loaded, err := readConfigText(path, explicit)
	if err != nil {
		return cfg, err
	}
	fields := map[string]jsonVal{}
	if loaded {
		var why string
		fields, why = parseRootObject(text)
		if why != "" {
			return cfg, fail(3, "E_JSON", "invalid config JSON: "+why)
		}
		var unknown []string
		for k := range fields {
			switch k {
			case "log_level", "c2_host", "c2_port", "sni_name", "alpn_list",
				"cipher_suite_set", "curve_pref", "tls_ca", "tls_cert", "tls_key":
			default:
				unknown = append(unknown, k)
			}
		}
		if len(unknown) > 0 {
			emitLog("WARN", "config.unknown_fields", 0, "unknown config fields ignored: "+strings.Join(unknown, ","), "", "", -1, -1)
		}
	}
	if cfg.LogLevel, err = chooseString(o.CliLogLevel, o.LogLevel, "CSKF_LOG_LEVEL", "log_level", fields, defaultLogLevel); err != nil {
		return cfg, err
	}
	if rank := levelRank(cfg.LogLevel); rank < 0 {
		return cfg, fail(1, "E_ARG", "log_level must be DEBUG, INFO, WARN or ERROR")
	} else {
		gLogLevel = rank
	}
	if cfg.C2Host, err = chooseString(o.CliC2Host, o.C2Host, "CSKF_C2_HOST", "c2_host", fields, defaultC2Host); err != nil {
		return cfg, err
	}
	port := uint16(defaultC2Port)
	if o.CliC2Port {
		port = o.C2Port
	} else if env := os.Getenv("CSKF_C2_PORT"); env != "" {
		var ok bool
		port, ok = parseUint16Dec(env)
		if !ok {
			return cfg, fail(3, "E_VERIFY", "CSKF_C2_PORT must be an unsigned integer in 1..65535")
		}
	} else if v, ok := fields["c2_port"]; ok {
		if !v.isNumber {
			return cfg, fail(3, "E_VERIFY", "c2_port must be a JSON number")
		}
		var okNum bool
		port, okNum = parseUint16Dec(v.text)
		if !okNum {
			return cfg, fail(3, "E_VERIFY", "c2_port must be an integer in 1..65535")
		}
	}
	cfg.C2Port = port
	rest := []struct {
		cliSet  bool
		cliVal  string
		envKey  string
		jsonKey string
		def     string
		dst     *string
	}{
		{o.CliSni, o.SniName, "CSKF_SNI_NAME", "sni_name", defaultSniName, &cfg.SniName},
		{o.CliAlpn, o.AlpnList, "CSKF_ALPN_LIST", "alpn_list", defaultAlpnList, &cfg.AlpnList},
		{o.CliCiphers, o.CipherSuiteSet, "CSKF_CIPHER_SUITE_SET", "cipher_suite_set", defaultCipherSuiteSet, &cfg.CipherSuiteSet},
		{o.CliCurves, o.CurvePref, "CSKF_CURVE_PREF", "curve_pref", defaultCurvePref, &cfg.CurvePref},
		{o.CliCA, o.TlsCA, "CSKF_TLS_CA", "tls_ca", defaultTlsCA, &cfg.TlsCA},
		{o.CliCert, o.TlsCert, "CSKF_TLS_CERT", "tls_cert", defaultTlsCert, &cfg.TlsCert},
		{o.CliKey, o.TlsKey, "CSKF_TLS_KEY", "tls_key", defaultTlsKey, &cfg.TlsKey},
	}
	for _, item := range rest {
		v, e := chooseString(item.cliSet, item.cliVal, item.envKey, item.jsonKey, fields, item.def)
		if e != nil {
			return cfg, e
		}
		*item.dst = v
	}
	if !validHostName(cfg.C2Host) || !isLabHost(cfg.C2Host) {
		return cfg, fail(1, "E_ARG", "c2_host must be a loopback/private/.test host")
	}
	if !validHostName(cfg.SniName) {
		return cfg, fail(1, "E_ARG", "sni_name format invalid (1..253 of [A-Za-z0-9.-] or IP literal)")
	}
	emitLog("INFO", "config.loaded", 0,
		fmt.Sprintf("config loaded: role=%s c2_host=%s c2_port=%d sni_name=%s tls_ca=%s tls_cert=%s tls_key=%s",
			cfg.Role, cfg.C2Host, cfg.C2Port, cfg.SniName, cfg.TlsCA, cfg.TlsCert, cfg.TlsKey),
		"", "", -1, -1)
	return cfg, nil
}
```
条件：见卡头前提；本段另需 `<C2_HOST>` 属于回环/私网/localhost/`.test`；`tls_key` 在日志中只输出路径，绝不读取或打印私钥内容。
检测/噪声：无独立系统行为；产生 `config.loaded` 与可能的 `config.unknown_fields` 自产日志，不含配置全文、令牌或私钥。

### 7. ALPN、密件套与曲线列表解析

本段把三个字符串占位符解析为 `tls.Config` 可直接使用的切片：`parseAlpnList` 限制 1–8 项可见 ASCII 并去重；`parseCipherSuiteSet` 只接受 Go 内置 TLS 1.2 及以下套件名或 `0xXXXX`，显式拒绝 TLS 1.3 套件以如实反映 `CipherSuites` 的能力边界；`parseCurvePref` 映射 `X25519`/`P-256`/`P-384`/`P-521` 到 `tls.CurveID`，顺序即 `supported_groups` 顺序。

```go
// TLS指纹与ALPN_SNI配置.go 第 7/13 段：ALPN、密件套与曲线列表解析
// splitList：按逗号切分并去空白；空项、超过 maxItems 或重复项均按 E_ARG(1) 拒绝。
func splitList(s string, maxItems int) ([]string, error) {
	raw := strings.Split(s, ",")
	if len(raw) == 0 || len(raw) > maxItems {
		return nil, fail(1, "E_ARG", "placeholder list item count out of range")
	}
	out := make([]string, 0, len(raw))
	seen := map[string]bool{}
	for _, part := range raw {
		item := strings.TrimSpace(part)
		if item == "" || seen[item] {
			return nil, fail(1, "E_ARG", "empty or duplicate item in placeholder list")
		}
		seen[item] = true
		out = append(out, item)
	}
	return out, nil
}

// parseAlpnList：解析 <ALPN_LIST>；每项 1–32 个可见 ASCII 字符，不含逗号与空白，顺序即 ALPN 偏好。
func parseAlpnList(s string) ([]string, error) {
	items, err := splitList(s, 8)
	if err != nil {
		return nil, err
	}
	for _, a := range items {
		if len(a) > 32 {
			return nil, fail(1, "E_ARG", "ALPN item longer than 32 characters")
		}
		for i := 0; i < len(a); i++ {
			if a[i] < 0x21 || a[i] > 0x7E {
				return nil, fail(1, "E_ARG", "ALPN item must be visible ASCII")
			}
		}
	}
	return items, nil
}

// knownCipherSuites：Go crypto/tls 内置 TLS 1.2 安全套件名到 ID 的映射。
// 刻意不包含 RC4/3DES 与 TLS 1.3 套件：前者为不安全套件，后者由标准库固定顺序、无法配置。
var knownCipherSuites = map[string]uint16{
	"TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256":       tls.TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256,
	"TLS_ECDHE_ECDSA_WITH_AES_256_GCM_SHA384":       tls.TLS_ECDHE_ECDSA_WITH_AES_256_GCM_SHA384,
	"TLS_ECDHE_ECDSA_WITH_CHACHA20_POLY1305_SHA256": tls.TLS_ECDHE_ECDSA_WITH_CHACHA20_POLY1305_SHA256,
	"TLS_ECDHE_RSA_WITH_AES_128_GCM_SHA256":         tls.TLS_ECDHE_RSA_WITH_AES_128_GCM_SHA256,
	"TLS_ECDHE_RSA_WITH_AES_256_GCM_SHA384":         tls.TLS_ECDHE_RSA_WITH_AES_256_GCM_SHA384,
	"TLS_ECDHE_RSA_WITH_CHACHA20_POLY1305_SHA256":   tls.TLS_ECDHE_RSA_WITH_CHACHA20_POLY1305_SHA256,
	"TLS_ECDHE_ECDSA_WITH_AES_128_CBC_SHA":          tls.TLS_ECDHE_ECDSA_WITH_AES_128_CBC_SHA,
	"TLS_ECDHE_ECDSA_WITH_AES_256_CBC_SHA":          tls.TLS_ECDHE_ECDSA_WITH_AES_256_CBC_SHA,
	"TLS_ECDHE_RSA_WITH_AES_128_CBC_SHA":            tls.TLS_ECDHE_RSA_WITH_AES_128_CBC_SHA,
	"TLS_ECDHE_RSA_WITH_AES_256_CBC_SHA":            tls.TLS_ECDHE_RSA_WITH_AES_256_CBC_SHA,
	"TLS_RSA_WITH_AES_128_GCM_SHA256":               tls.TLS_RSA_WITH_AES_128_GCM_SHA256,
	"TLS_RSA_WITH_AES_256_GCM_SHA384":               tls.TLS_RSA_WITH_AES_256_GCM_SHA384,
}

// parseCipherSuiteSet：解析 <CIPHER_SUITE_SET> 为 uint16 切片；支持已知名称与 0xXXXX 十六进制。
// 返回顺序写入 tls.Config.CipherSuites，即 ClientHello 的 TLS 1.2 cipher_suites 原序。
func parseCipherSuiteSet(s string) ([]uint16, error) {
	items, err := splitList(s, 32)
	if err != nil {
		return nil, err
	}
	var ids []uint16
	seen := map[uint16]bool{}
	for _, name := range items {
		var id uint16
		if v, ok := knownCipherSuites[name]; ok {
			id = v
		} else if strings.HasPrefix(name, "0x") || strings.HasPrefix(name, "0X") {
			n, e := strconv.ParseUint(name[2:], 16, 16)
			if e != nil || n>>8 == 0x13 || tls.CipherSuiteName(uint16(n)) == "" {
				return nil, fail(1, "E_ARG", "unsupported or TLS1.3 cipher suite: "+name)
			}
			id = uint16(n)
		} else {
			return nil, fail(1, "E_ARG", "unknown TLS 1.2 cipher suite name: "+name)
		}
		if seen[id] {
			return nil, fail(1, "E_ARG", "duplicate cipher suite: "+name)
		}
		seen[id] = true
		ids = append(ids, id)
	}
	return ids, nil
}

// knownCurves：<CURVE_PREF> 允许的四条命名曲线，顺序影响 supported_groups 与 JA3 椭圆曲线段。
var knownCurves = map[string]tls.CurveID{
	"X25519": tls.X25519,
	"P-256":  tls.CurveP256,
	"P-384":  tls.CurveP384,
	"P-521":  tls.CurveP521,
}

// parseCurvePref：解析 <CURVE_PREF> 为 tls.CurveID 切片；未知曲线名按 E_ARG(1) 拒绝。
func parseCurvePref(s string) ([]tls.CurveID, error) {
	items, err := splitList(s, 8)
	if err != nil {
		return nil, err
	}
	var curves []tls.CurveID
	seen := map[tls.CurveID]bool{}
	for _, name := range items {
		id, ok := knownCurves[name]
		if !ok {
			return nil, fail(1, "E_ARG", "unknown curve preference: "+name)
		}
		if seen[id] {
			return nil, fail(1, "E_ARG", "duplicate curve preference: "+name)
		}
		seen[id] = true
		curves = append(curves, id)
	}
	return curves, nil
}

// cipherNames：把密件套 ID 切片格式化为逗号分隔名称，供日志与派生指纹串输出。
func cipherNames(ids []uint16) string {
	names := make([]string, 0, len(ids))
	for _, id := range ids {
		names = append(names, tls.CipherSuiteName(id))
	}
	return strings.Join(names, ",")
}

// curveNames：把曲线 ID 切片格式化为逗号分隔名称，供日志与派生指纹串输出。
func curveNames(ids []tls.CurveID) string {
	rev := map[tls.CurveID]string{tls.X25519: "X25519", tls.CurveP256: "P-256", tls.CurveP384: "P-384", tls.CurveP521: "P-521"}
	names := make([]string, 0, len(ids))
	for _, id := range ids {
		names = append(names, rev[id])
	}
	return strings.Join(names, ",")
}
```
条件：见卡头前提；本段另需只使用内置安全 TLS 1.2 套件与四条命名曲线，TLS 1.3 套件顺序由 Go 标准库决定、不在本映射内。
检测/噪声：无独立行为，随 `--selftest` 与握手构造触发；纯内存解析，不产生网络或文件事件。

### 8. 本地 CA、服务端密钥对加载与 SAN 核对

本段实现 `loadRootCAs`（从 `<TLS_CA>` 构建客户端信任池，不做系统信任库回退）、`loadServerCert`（`tls.LoadX509KeyPair` 并解析叶证书）与 `sanContains`（按 IP 字面量比对 `IPAddresses`、按 DNS 名比对 `DNSNames`）。`<SNI_NAME>` 必须命中 SAN 之一，否则 `--selftest` 与客户端握手均以 `E_VERIFY`（退出 3）拒绝。

```go
// TLS指纹与ALPN_SNI配置.go 第 8/13 段：本地 CA、服务端密钥对加载与 SAN 核对
// loadRootCAs：仅从 <TLS_CA> 加载靶场根 CA；文件不可读归 E_PERM(4)，无有效 PEM 归 E_VERIFY(3)。
func loadRootCAs(path string) (*x509.CertPool, error) {
	pemBytes, err := os.ReadFile(path)
	if err != nil {
		if errors.Is(err, os.ErrPermission) {
			return nil, fail(4, "E_PERM", "tls_ca read access denied")
		}
		return nil, fail(3, "E_VERIFY", "tls_ca read failed: "+err.Error())
	}
	pool := x509.NewCertPool()
	if !pool.AppendCertsFromPEM(pemBytes) {
		return nil, fail(3, "E_VERIFY", "tls_ca contains no valid PEM certificate")
	}
	return pool, nil
}

// loadServerCert：读取 <TLS_CERT>/<TLS_KEY>，返回 tls.Certificate 与解析出的叶证书；
// 私钥内容不进入返回值文本或日志；任一读取或解析失败按 E_PERM/E_VERIFY 归类。
func loadServerCert(certPath, keyPath string) (tls.Certificate, *x509.Certificate, error) {
	pair, err := tls.LoadX509KeyPair(certPath, keyPath)
	if err != nil {
		if errors.Is(err, os.ErrPermission) {
			return tls.Certificate{}, nil, fail(4, "E_PERM", "tls_cert/tls_key read access denied")
		}
		return tls.Certificate{}, nil, fail(3, "E_VERIFY", "server key pair load failed: "+err.Error())
	}
	if len(pair.Certificate) == 0 {
		return tls.Certificate{}, nil, fail(3, "E_VERIFY", "server key pair contains no certificate")
	}
	leaf, err := x509.ParseCertificate(pair.Certificate[0])
	if err != nil {
		return tls.Certificate{}, nil, fail(3, "E_VERIFY", "leaf certificate parse failed: "+err.Error())
	}
	return pair, leaf, nil
}

// sanContains：核对 <SNI_NAME> 是否落在证书 SAN 中；IP 字面量只比对 IPAddresses，
// DNS 名称按大小写无关精确比对 DNSNames（靶场不使用通配符，避免误把通配匹配算作覆盖）。
func sanContains(leaf *x509.Certificate, sni string) bool {
	if leaf == nil {
		return false
	}
	if ip := net.ParseIP(sni); ip != nil {
		for _, certIP := range leaf.IPAddresses {
			if certIP.Equal(ip) {
				return true
			}
		}
		return false
	}
	lower := strings.ToLower(sni)
	for _, dns := range leaf.DNSNames {
		if strings.ToLower(dns) == lower {
			return true
		}
	}
	return false
}

// sanSummary：生成不含证书全文的 SAN 摘要字符串，只输出 DNS/IP 条数。
func sanSummary(leaf *x509.Certificate) string {
	if leaf == nil {
		return "dns=0 ip=0"
	}
	return fmt.Sprintf("dns=%d ip=%d", len(leaf.DNSNames), len(leaf.IPAddresses))
}

// requireSniInSan：在 --selftest 与服务端观测中核对 SNI 与证书 SAN 的一致性；不匹配归 E_VERIFY(3)。
func requireSniInSan(leaf *x509.Certificate, sni string) error {
	if !sanContains(leaf, sni) {
		return fail(3, "E_VERIFY", "sni_name not found in server certificate SAN: "+sanSummary(leaf))
	}
	return nil
}
```
条件：见卡头前提；本段另需靶场测试证书与私钥为 PEM 格式且 `<SNI_NAME>` 在 SAN 内；私钥只经 `tls.LoadX509KeyPair` 载入内存，不落日志。
检测/噪声：读取证书与私钥文件可在靶场主机留下文件访问记录（如 Sysmon 11 或对象访问审计）；`E_VERIFY` 日志只记 SAN 条目数与 SNI 名，不输出证书全文或私钥。

### 9. 客户端 `tls.Config` 构造与配置面指纹推导

本段先把三个列表占位符解析为 `TlsParams`，再由 `buildClientTLS` 构造 `tls.Config`（`MinVersion: VersionTLS12`、`MaxVersion: VersionTLS13`、`CipherSuites`、`CurvePreferences`、`NextProtos`、`ServerName`、严格 `RootCAs`，不设置 `InsecureSkipVerify`）。`deriveClientHints` 输出 `ja3_partial` 与 `ja4_a_hint`：二者均以 `EXT_BY_GO`/`??` 显式标明扩展集合与顺序不由配置面决定，不能替代抓包 JA3/JA4。

```go
// TLS指纹与ALPN_SNI配置.go 第 9/13 段：客户端 tls.Config 构造与配置面指纹推导
// TlsParams 保存解析后的 ALPN/密件套/曲线偏好，供客户端与服务端复用同一份配置口径。
type TlsParams struct {
	Alpn    []string
	Ciphers []uint16
	Curves  []tls.CurveID
}

// FingerprintHints 保存配置面推导的部分指纹线索；所有字段都附带不可控项标记。
type FingerprintHints struct {
	Ja3Partial string
	Ja4AHint   string
	GapNote    string
}

// prepareParams：按清单行解析三个指纹相关占位符，供 --selftest 与两端握手共用。
func prepareParams(c Config) (TlsParams, error) {
	alpn, err := parseAlpnList(c.AlpnList)
	if err != nil {
		return TlsParams{}, err
	}
	ciphers, err := parseCipherSuiteSet(c.CipherSuiteSet)
	if err != nil {
		return TlsParams{}, err
	}
	curves, err := parseCurvePref(c.CurvePref)
	if err != nil {
		return TlsParams{}, err
	}
	return TlsParams{Alpn: alpn, Ciphers: ciphers, Curves: curves}, nil
}

// buildClientTLS：构造严格校验证书的客户端 tls.Config；输入配置、解析后参数与靶场根 CA 池。
// 输出仅含配置字段的 *tls.Config；不使用 InsecureSkipVerify，也不自定义 VerifyPeerCertificate。
func buildClientTLS(c Config, p TlsParams, roots *x509.CertPool) *tls.Config {
	return &tls.Config{
		CipherSuites:     p.Ciphers,        // 仅作用于 TLS 1.2 及以下，决定 cipher_suites 原序
		CurvePreferences: p.Curves,         // 决定 supported_groups 顺序（Go 1.24+ 提供 Curves 新接口）
		MinVersion:       tls.VersionTLS12, // 禁止 TLS 1.0/1.1，靶场基线
		MaxVersion:       tls.VersionTLS13, // 上限 TLS 1.3；其套件顺序由 crypto/tls 固定
		NextProtos:       p.Alpn,           // 写入 ALPN 扩展，顺序即客户端偏好
		ServerName:       c.SniName,        // 写入 SNI 扩展并驱动证书主机名校验
		RootCAs:          roots,            // 严格信任 <TLS_CA>，不回退系统根库
	}
}

// decimalList：把 uint16 切片转成 JA3 使用的十进制连字符串，保持原序。
func decimalList(ids []uint16) string {
	parts := make([]string, 0, len(ids))
	for _, id := range ids {
		parts = append(parts, strconv.Itoa(int(id)))
	}
	return strings.Join(parts, "-")
}

// curveDecimalList：把命名曲线映射到 IANA supported_groups 数值，保持配置原序。
func curveDecimalList(curves []tls.CurveID) string {
	idOf := map[tls.CurveID]int{tls.X25519: 29, tls.CurveP256: 23, tls.CurveP384: 24, tls.CurveP521: 25}
	parts := make([]string, 0, len(curves))
	for _, c := range curves {
		parts = append(parts, strconv.Itoa(idOf[c]))
	}
	return strings.Join(parts, "-")
}

// deriveClientHints：从配置面推导 JA3 部分段与 JA4 A 段提示；输入配置与解析参数，
// 输出显式含 EXT_BY_GO / ?? 占位标记的串，避免把推导结果误读为抓包哈希。
func deriveClientHints(c Config, p TlsParams) FingerprintHints {
	// 客户端 MinVersion/MaxVersion 固定为 TLS 1.2..1.3，JA4 版本段取最高可用版本 13。
	ver := "13"
	ja3Ver := "773"
	// JA3 五段中只有 SSLVersion、Cipher（TLS1.2 部分）、EllipticCurve 与 PointFormat 受配置影响；
	// SSLExtension 段由 crypto/tls 内部生成且顺序不可调，因此用 EXT_BY_GO 标明差距。
	ja3Partial := fmt.Sprintf("%s,%s,EXT_BY_GO,%s,0",
		ja3Ver, decimalList(p.Ciphers), curveDecimalList(p.Curves))
	// JA4 A 段的扩展计数必须来自实际 ClientHello；?? 表示此处不可在配置面确定。
	cipherCount := len(p.Ciphers)
	alpnTail := "00"
	if len(p.Alpn) > 0 && len(p.Alpn[0]) > 0 {
		first, last := p.Alpn[0][0], p.Alpn[0][len(p.Alpn[0])-1]
		alpnTail = fmt.Sprintf("%c%c", first, last)
	}
	ja4A := fmt.Sprintf("t%sd%02d??%s", ver, cipherCount, alpnTail)
	return FingerprintHints{Ja3Partial: ja3Partial, Ja4AHint: ja4A, GapNote: kGapNote}
}

// logClientParams：记录客户端 tls.Config 的配置面参数与指纹差距说明，不输出私钥或证书全文。
func logClientParams(c Config, p TlsParams, hints FingerprintHints) {
	emitLog("INFO", "tls.client_params", 0,
		fmt.Sprintf("client tls.Config: ver=1.2..1.3 sni=%s alpn=%s ciphers=%s curves=%s grease=0 ja3_partial=%s ja4_a_hint=%s gap=%s",
			c.SniName, strings.Join(p.Alpn, ","), cipherNames(p.Ciphers), curveNames(p.Curves),
			hints.Ja3Partial, hints.Ja4AHint, hints.GapNote),
		"", "", -1, -1)
}
```
条件：见卡头前提；本段另需 `<CIPHER_SUITE_SET>` 不含 TLS 1.3 套件，客户端信任池仅来自 `<TLS_CA>`；`ja3_partial`/`ja4_a_hint` 只用于教学对照，判读必须回到抓包或 Zeek。
检测/噪声：无独立网络行为，随 `client`/`loopback` 构造阶段触发；`tls.client_params` 明确写入 `grease=0` 与 `gap=...`，提示防守方不要把推导串当作浏览器基线。

### 10. 服务端 `tls.Config`、`GetConfigForClient` 与单连接处理

本段 `buildServerTLS` 在 `tls.Listen` 前设置 `Certificates` 与 `NextProtos`（服务端协商优先级表），并通过 `GetConfigForClient` 的 `*tls.ClientHelloInfo` 只读记录客户端实发参数与 `sni_in_san`；`serveOne` 完成握手、记录服务端 `Version`/`CipherSuite`/`NegotiatedProtocol` 与 JA3S 部分段，再校验并应答一条最小 `GET /` 请求。

```go
// TLS指纹与ALPN_SNI配置.go 第 10/13 段：服务端 tls.Config、ClientHello 观测与单连接处理
// ServerObserver 保存 GetConfigForClient 回调中的 ClientHello 观测结果，供日志与 SAN 核对使用。
type ServerObserver struct {
	SawHello    bool
	Sni         string
	Ciphers     []uint16
	Curves      []tls.CurveID
	Points      []uint8
	SigSchemes  []tls.SignatureScheme
	Protos      []string
	Versions    []uint16
	SniInSan    bool
	RemoteAddr  string
}

// logClientHello：从 ClientHelloInfo 记录实发参数与推导线索；扩展顺序仍不可见，故保留 ?? 标记。
func logClientHello(chi *tls.ClientHelloInfo, leaf *x509.Certificate, obs *ServerObserver, remote string) {
	obs.SawHello = true
	obs.Sni, obs.Ciphers, obs.Curves = chi.ServerName, chi.CipherSuites, chi.SupportedCurves
	obs.Points, obs.SigSchemes = chi.SupportedPoints, chi.SignatureSchemes
	obs.Protos, obs.Versions, obs.RemoteAddr = chi.SupportedProtos, chi.SupportedVersions, remote
	obs.SniInSan = sanContains(leaf, chi.ServerName)
	// 基于观测字段拼出 JA3 部分段；点格式取原序、曲线取原序，扩展段仍标 EXT_BY_GO。
	points := make([]string, 0, len(chi.SupportedPoints))
	for _, pt := range chi.SupportedPoints {
		points = append(points, strconv.Itoa(int(pt)))
	}
	ja3Partial := fmt.Sprintf("%s,%s,EXT_BY_GO,%s,%s",
		decimalList(chi.SupportedVersions), decimalList(chi.CipherSuites),
		curveDecimalList(chi.SupportedCurves), strings.Join(points, "-"))
	// JA4 A 段中扩展数需完整抓包才能确定，此处用 ?? 明示；cipher 数取观测值。
	ja4A := fmt.Sprintf("t13d%02d??%s", len(chi.CipherSuites), alpnTailHint(chi.SupportedProtos))
	emitLog("INFO", "tls.client_hello_observed", 0,
		fmt.Sprintf("ClientHelloInfo: sni=%s ciphers=%d curves=%d points=%d sigschemes=%d alpn=%s vers=%s sni_in_san=%d ja3_partial=%s ja4_a_hint=%s",
			chi.ServerName, len(chi.CipherSuites), len(chi.SupportedCurves), len(chi.SupportedPoints),
			len(chi.SignatureSchemes), strings.Join(chi.SupportedProtos, ","),
			decimalList(chi.SupportedVersions), boolInt(obs.SniInSan), ja3Partial, ja4A),
		"", remote, -1, -1)
}

// alpnTailHint：按 JA4 A 段规则取首个 ALPN 的首末字符；无 ALPN 时返回 00。
func alpnTailHint(protos []string) string {
	if len(protos) == 0 || len(protos[0]) == 0 {
		return "00"
	}
	return fmt.Sprintf("%c%c", protos[0][0], protos[0][len(protos[0])-1])
}

// boolInt：把布尔观测值转为 0/1，保持 JSONL 消息中数值字段风格一致。
func boolInt(b bool) int {
	if b {
		return 1
	}
	return 0
}

// buildServerTLS：构造服务端 tls.Config；输入配置、密钥对、叶证书与观测器。
// NextProtos 在 Listen 前设置，作为服务端 ALPN 优先级；GetConfigForClient 返回 nil,nil 表示沿用默认配置。
func buildServerTLS(c Config, pair tls.Certificate, leaf *x509.Certificate, obs *ServerObserver, p TlsParams) *tls.Config {
	return &tls.Config{
		Certificates:     []tls.Certificate{pair},
		NextProtos:       p.Alpn,           // 例如 ["h2","http/1.1"]，按服务端顺序协商 ALPN
		MinVersion:       tls.VersionTLS12,
		MaxVersion:       tls.VersionTLS13,
		CipherSuites:     p.Ciphers,
		CurvePreferences: p.Curves,
		GetConfigForClient: func(chi *tls.ClientHelloInfo) (*tls.Config, error) {
			remote := ""
			if chi.Conn != nil {
				remote = chi.Conn.RemoteAddr().String()
			}
			logClientHello(chi, leaf, obs, remote)
			return nil, nil
		},
	}
}

// serveOne：处理一条已建立的 TLS 连接；先完成握手并记录 JA3S/JA4S 部分段，
// 再限制读取一条最小 GET / 请求行并回 HTTP/1.1 200 OK；非 GET / 请求按 E_FRAME(3) 拒绝。
func serveOne(raw net.Conn, leaf *x509.Certificate, obs *ServerObserver) (int64, error) {
	conn, ok := raw.(*tls.Conn)
	if !ok {
		return 0, fail(3, "E_VERIFY", "connection is not *tls.Conn")
	}
	_ = conn.SetDeadline(time.Now().Add(kHandshakeLimit))
	if err := conn.Handshake(); err != nil {
		return 0, err
	}
	st := conn.ConnectionState()
	version := fmt.Sprintf("0x%04x", st.Version)
	// JA3S 由 ServerHello 的 version/cipher/extensions 构成；Go 不暴露完整扩展列表，故标部分段。
	ja3sPartial := fmt.Sprintf("%d,%d,EXT_BY_SERVER", st.Version, st.CipherSuite)
	emitLog("INFO", "tls.server_handshake", 0,
		fmt.Sprintf("handshake ok: sni=%s alpn=%s version=%s cipher=%s san_match=%d ja3s_partial=%s ja4s_note=extensions_not_exposed",
			st.ServerName, st.NegotiatedProtocol, version, tls.CipherSuiteName(st.CipherSuite),
			boolInt(sanContains(leaf, st.ServerName)), ja3sPartial),
		"", conn.RemoteAddr().String(), -1, -1)
	_ = conn.SetDeadline(time.Now().Add(kReadLimit))
	line, err := bufio.NewReader(io.LimitReader(conn, kMaxRequestBytes)).ReadString('\n')
	if err != nil || !strings.HasPrefix(line, "GET / ") {
		return 0, fail(3, "E_FRAME", "unexpected minimal request line")
	}
	// 只回固定短响应，不含任何会话数据、凭据或应用逻辑。
	const body = "OK"
	resp := "HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\n" + body
	_ = conn.SetDeadline(time.Now().Add(kWriteLimit))
	n, err := conn.Write([]byte(resp))
	if err != nil {
		return 0, err
	}
	emitLog("INFO", "tls.http_response", 0, "server sent minimal HTTP/1.1 200 response",
		"", conn.RemoteAddr().String(), int64(n), -1)
	_ = obs // obs 由 GetConfigForClient 填充，服务端主流程不依赖其字段
	return int64(n), nil
}
```
条件：见卡头前提；`serveOne` 要求调用方传入 `*tls.Conn`，ALPN 无交集时 `Handshake` 直接失败；`ClientHelloInfo` 只能观测到标准库暴露的字段，不能还原完整扩展顺序。
检测/噪声：服务端监听与握手产生本机 TCP/TLS 连接；`tls.client_hello_observed` 记录 SNI/套件/曲线/ALPN 观测值，`tls.server_handshake` 记录协商 ALPN 与 JA3S 部分段，均不输出证书全文或私钥。

### 11. 客户端握手与响应观测

本段 `runClient` 以 `tls.DialWithDialer` 连接回环靶场地址，设置总超时后完成握手；严格校验证书链与 `<SNI_NAME>` 的 SAN 一致性，记录 `NegotiatedProtocol`、`Version`、`CipherSuite` 与 `ja3_partial` 提示，再发送最小 `GET /` 请求并读取状态行，最后关闭连接。所有网络错误按 D02 分类为 `E_NET`/`E_TIMEOUT`/`E_VERIFY`。

```go
// TLS指纹与ALPN_SNI配置.go 第 11/13 段：客户端握手与响应观测
// runClient：发起单次严格 TLS 握手并读取最小 HTTP 状态行；输入合并配置、参数与根 CA 池。
// 成功返回 0；证书/SAN/握手校验失败归 E_VERIFY(3)，连接或超时归 E_NET/E_TIMEOUT(2)。
func runClient(c Config, p TlsParams, roots *x509.CertPool) error {
	hints := deriveClientHints(c, p)
	logClientParams(c, p, hints)
	addr := net.JoinHostPort(c.C2Host, strconv.Itoa(int(c.C2Port)))
	start := time.Now()
	dialer := &net.Dialer{Timeout: kDialTimeout}
	conn, err := tls.DialWithDialer(dialer, "tcp", addr, buildClientTLS(c, p, roots))
	if err != nil {
		return classifyNetError(err)
	}
	defer conn.Close()
	// 总超时覆盖握手后的读写，避免靶场异常导致进程挂起。
	_ = conn.SetDeadline(time.Now().Add(kReadLimit + kWriteLimit))
	st := conn.ConnectionState()
	if !st.HandshakeComplete || len(st.PeerCertificates) == 0 {
		return fail(3, "E_VERIFY", "handshake incomplete or no peer certificate")
	}
	leaf := st.PeerCertificates[0]
	if err := requireSniInSan(leaf, c.SniName); err != nil {
		return err
	}
	// Host 头与 SNI 同取 <SNI_NAME>，确保本卡不产生 Host/SNI 错配；域前置另见专卡。
	req := "GET / HTTP/1.1\r\nHost: " + c.SniName + "\r\nConnection: close\r\n\r\n"
	written, err := conn.Write([]byte(req))
	if err != nil {
		return classifyNetError(err)
	}
	line, err := bufio.NewReader(io.LimitReader(conn, kMaxRequestBytes)).ReadString('\n')
	if err != nil || !strings.HasPrefix(line, "HTTP/1.1 200") {
		return fail(3, "E_FRAME", "unexpected minimal response status line")
	}
	emitLog("INFO", "tls.client_handshake", 0,
		fmt.Sprintf("handshake ok: sni=%s alpn=%s version=0x%04x cipher=%s san_match=1 ja3_partial=%s ja4_a_hint=%s gap=%s",
			st.ServerName, st.NegotiatedProtocol, st.Version, tls.CipherSuiteName(st.CipherSuite),
			hints.Ja3Partial, hints.Ja4AHint, hints.GapNote),
		"", addr, int64(written), time.Since(start).Milliseconds())
	emitLog("INFO", "tls.http_response", 0, "client received minimal HTTP/1.1 200 response",
		"", addr, int64(len(line)), time.Since(start).Milliseconds())
	return nil
}

// classifyNetError：把 net/x509/tls 错误按 D02 第 5.1 节归入 2 或 3；输入原始 err。
// x509 证书链或主机名错误归 E_VERIFY(3)；超时归 E_TIMEOUT(2)；其余网络错误归 E_NET(2)。
func classifyNetError(err error) error {
	var certErr x509.UnknownAuthorityError
	var hostErr x509.HostnameError
	var certInvalid x509.CertificateInvalidError
	var netErr net.Error
	switch {
	case errors.As(err, &certErr) || errors.As(err, &hostErr) || errors.As(err, &certInvalid):
		return fail(3, "E_VERIFY", "certificate verification failed: "+err.Error())
	case errors.Is(err, os.ErrDeadlineExceeded) || (errors.As(err, &netErr) && netErr.Timeout()):
		return fail(2, "E_TIMEOUT", "network timeout: "+err.Error())
	default:
		return fail(2, "E_NET", "network or handshake failed: "+err.Error())
	}
}
```
条件：见卡头前提；本段另需服务端证书 SAN 覆盖 `<SNI_NAME>`、根 CA 已从 `<TLS_CA>` 加载、ALPN 与服务端有交集。`tls.DialWithDialer` 在返回前已完成握手，失败不重试、不降级明文。
检测/噪声：回环 TCP 连接与 TLS 握手可在抓包/Zeek `ssl.log`、`ja3.log`、`ja4.log` 中形成一条记录；客户端日志输出配置面 `ja3_partial` 与 `ja4_a_hint`（含 `EXT_BY_GO`/`??`），并附 `gap=...` 说明与浏览器基线的差距。

### 12. 服务端监听与单连接服务流程

本段 `runServer` 先用 `net.Listen` 绑定 `<C2_HOST>:<C2_PORT>` 并设接受截止期，再通过 `tls.NewListener` 套上 `buildServerTLS` 的 `tls.Config`（`Certificates` 与 `NextProtos` 已在 `Listen` 前设置），接受一条连接后交给 `serveOne` 完成握手与最小 HTTP 应答，随后关闭监听。绑定或握手失败按 D02 分类退出。

```go
// TLS指纹与ALPN_SNI配置.go 第 12/13 段：服务端监听与单连接服务流程
// logServerParams：记录服务端证书 SAN 摘要、ALPN/套件/曲线配置与 NextProtos 优先级顺序。
func logServerParams(c Config, p TlsParams, leaf *x509.Certificate, addr string) {
	emitLog("INFO", "tls.server_params", 0,
		fmt.Sprintf("server tls.Config: listen=%s alpn=%s ciphers=%s curves=%s cert_san=%s sni_required=%s",
			addr, strings.Join(p.Alpn, ","), cipherNames(p.Ciphers), curveNames(p.Curves),
			sanSummary(leaf), c.SniName),
		"", addr, -1, -1)
}

// runServer：绑定靶场监听地址并处理一次 TLS 连接；输入合并配置、参数与服务端密钥对/叶证书。
// 成功返回 0；SAN 不含 <SNI_NAME> 归 E_VERIFY(3)，绑定/接受失败归 E_NET/E_PERM，请求非法归 E_FRAME(3)。
func runServer(c Config, p TlsParams, pair tls.Certificate, leaf *x509.Certificate) error {
	if err := requireSniInSan(leaf, c.SniName); err != nil {
		return err
	}
	addr := net.JoinHostPort(c.C2Host, strconv.Itoa(int(c.C2Port)))
	obs := &ServerObserver{}
	tlsCfg := buildServerTLS(c, pair, leaf, obs, p)
	// 先建原始 TCP 监听以便设置 Accept 截止期，再用 tls.NewListener 包装，防止无人连接时挂死。
	rawLn, err := net.Listen("tcp", addr)
	if err != nil {
		if errors.Is(err, os.ErrPermission) {
			return fail(4, "E_PERM", "listen permission denied: "+err.Error())
		}
		return classifyNetError(err)
	}
	defer rawLn.Close()
	if tcpLn, ok := rawLn.(*net.TCPListener); ok {
		_ = tcpLn.SetDeadline(time.Now().Add(kHandshakeLimit + kReadLimit))
	}
	logServerParams(c, p, leaf, addr)
	ln := tls.NewListener(rawLn, tlsCfg)
	raw, err := ln.Accept()
	if err != nil {
		return classifyNetError(err)
	}
	defer raw.Close()
	_, err = serveOne(raw, leaf, obs)
	if err != nil {
		var ce *CardError
		if errors.As(err, &ce) && ce.ShortCode == "E_FRAME" {
			return err
		}
		return classifyNetError(err)
	}
	return nil
}
```
条件：见卡头前提；本段另需 `<C2_HOST>:<C2_PORT>` 在靶场未被占用、叶证书 SAN 覆盖 `<SNI_NAME>`；只接受一条连接即退出。
检测/噪声：监听与握手在 `Get-NetTCPConnection`/`netstat`、Sysmon 3（NetworkConnect，如启用）及 Zeek `ssl.log`/`ja3.log`/`ja4.log` 可见；`tls.server_params` 与 `tls.server_handshake` 记录服务端参数与协商结果，不输出私钥。

### 13. 回环一体模式、只读自检、主流程编排与 `main`

本段 `runLoopback` 强制在 `127.0.0.1:<C2_PORT>` 启动一次服务端 goroutine，再以 `<SNI_NAME>` 发起客户端握手，把配置面与 `ClientHelloInfo` 观测面放在同一进程内对照；`runSelftest` 只做配置、参数与证书 SAN 核对，不监听、不建连；`run` 按 `--selftest`/`--role` 分派全部职责，`main` 统一把错误写为 `fatal` 并返回 D02 退出码 0–4。

```go
// TLS指纹与ALPN_SNI配置.go 第 13/13 段：回环一体模式、只读自检与主流程编排
// serveLoopbackOnce：在 goroutine 内启动一次回环服务端并等待单连接；结果经 chan error 回传主流程。
func serveLoopbackOnce(c Config, p TlsParams, pair tls.Certificate, leaf *x509.Certificate, ready chan<- string, done chan<- error) {
	addr := net.JoinHostPort("127.0.0.1", strconv.Itoa(int(c.C2Port)))
	obs := &ServerObserver{}
	rawLn, err := net.Listen("tcp", addr)
	if err != nil {
		ready <- ""
		done <- classifyNetError(err)
		return
	}
	defer rawLn.Close()
	if tcpLn, ok := rawLn.(*net.TCPListener); ok {
		_ = tcpLn.SetDeadline(time.Now().Add(kHandshakeLimit + kReadLimit))
	}
	logServerParams(c, p, leaf, addr)
	ready <- addr
	ln := tls.NewListener(rawLn, buildServerTLS(c, pair, leaf, obs, p))
	raw, err := ln.Accept()
	if err != nil {
		done <- classifyNetError(err)
		return
	}
	defer raw.Close()
	if _, err := serveOne(raw, leaf, obs); err != nil {
		var ce *CardError
		if errors.As(err, &ce) && ce.ShortCode == "E_FRAME" {
			done <- err
			return
		}
		done <- classifyNetError(err)
		return
	}
	done <- nil
}

// runLoopback：在同一进程内完成一次回环服务端与客户端握手；输入合并配置、参数、根 CA 与服务端密钥对。
// 客户端 TCP 目标固定 127.0.0.1，SNI 仍取 <SNI_NAME>；任一端失败返回对应 D02 退出码。
func runLoopback(c Config, p TlsParams, roots *x509.CertPool, pair tls.Certificate, leaf *x509.Certificate) error {
	if err := requireSniInSan(leaf, c.SniName); err != nil {
		return err
	}
	ready, done := make(chan string, 1), make(chan error, 1)
	go serveLoopbackOnce(c, p, pair, leaf, ready, done)
	addr := <-ready
	if addr == "" {
		return <-done
	}
	clientCfg := c
	clientCfg.C2Host = "127.0.0.1"
	clientErr := runClient(clientCfg, p, roots)
	serverErr := <-done
	if clientErr != nil {
		return clientErr
	}
	return serverErr
}

// runSelftest：只读核对配置、三个列表占位符与 <SNI_NAME> 是否在证书 SAN 内；不监听、不建连。
func runSelftest(c Config, p TlsParams, leaf *x509.Certificate) error {
	emitLog("INFO", "selftest.begin", 0, "config and certificate SAN check begin", "", "", -1, -1)
	if err := requireSniInSan(leaf, c.SniName); err != nil {
		return err
	}
	fmt.Printf("selftest ok: role=%s sni_in_san=1 alpn=%d ciphers=%d curves=%d no_network=1\n",
		c.Role, len(p.Alpn), len(p.Ciphers), len(p.Curves))
	emitLog("INFO", "selftest.ok", 0, "config merged, lists parsed and sni_name found in certificate SAN", "", "", -1, -1)
	return nil
}

// run：整卡流程编排；解析参数与配置后按角色分派，成功收尾追加一条指纹差距提示日志。
func run(args []string) error {
	o, err := parseArgs(args)
	if err != nil {
		return err
	}
	c, err := loadConfig(o)
	if err != nil {
		return err
	}
	p, err := prepareParams(c)
	if err != nil {
		return err
	}
	roots, err := loadRootCAs(c.TlsCA)
	if err != nil {
		return err
	}
	var pair tls.Certificate
	var leaf *x509.Certificate
	if o.Selftest || c.Role != "client" {
		pair, leaf, err = loadServerCert(c.TlsCert, c.TlsKey)
		if err != nil {
			return err
		}
	}
	if o.Selftest {
		return runSelftest(c, p, leaf)
	}
	switch c.Role {
	case "client":
		err = runClient(c, p, roots)
	case "server":
		err = runServer(c, p, pair, leaf)
	case "loopback":
		err = runLoopback(c, p, roots, pair, leaf)
	}
	if err == nil {
		emitLog("WARN", "tls.gap_note", 0, kGapNote+"; verify JA3/JA4 with capture or Zeek ja3.log/ja4.log", "", "", -1, -1)
	}
	return err
}

// main：程序入口；调用 run 并统一把错误写为 D02 第 4 节 fatal 日志，按第 5.1 节返回退出码 0–4。
// 未预期错误归 E_INTERNAL(2)，不输出不可控异常细节，也不把校验失败掩盖为成功。
func main() {
	if err := run(os.Args[1:]); err != nil {
		var ce *CardError
		if errors.As(err, &ce) {
			emitLog("ERROR", "fatal", ce.Code, "aborted", ce.Error(), "", "", -1, -1)
			os.Exit(ce.Code)
		}
		emitLog("ERROR", "fatal", 2, "aborted: unexpected error", "E_INTERNAL: "+err.Error(), "", "", -1, -1)
		os.Exit(2)
	}
}
```
条件：见卡头前提；`loopback` 强制连接 `127.0.0.1` 且仍用 `<SNI_NAME>` 作 SNI，因此证书 SAN 必须覆盖 `<SNI_NAME>`；`--selftest` 只读，不打开任何监听或连接；所有失败经 `CardError`/`classifyNetError` 归类，不自动重试或降级明文。
检测/噪声：`loopback` 在本机形成一条完整 TLS 握手与最小 HTTP 应答，可同时观察客户端与服务端两侧日志；`--selftest` 无网络行为；`fatal` 按退出码 0–4 与 `E_*` 短码记录，不含私钥、证书全文、令牌或真实地址；成功收尾的 `tls.gap_note` 为 WARN 级自产提示。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 向 `stdout` 打印用法，不读取配置、不建连 | 0 | `E_OK` |
| `--selftest` | 四层合并、解析三个列表占位符、核对 `<SNI_NAME>` 是否在证书 SAN 内；`stdout` 输出 `selftest ok: ... no_network=1`，不监听、不建连 | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| `--role loopback`（默认） | 在 `127.0.0.1:<C2_PORT>` 自启一次服务端，用 `<SNI_NAME>` 发起客户端握手与最小 `GET /` → `200 OK`；记录配置面与 `ClientHelloInfo` 观测面并附 `tls.gap_note` | 0 | `E_OK`（`tls.client_params`/`tls.client_hello_observed`/`tls.client_handshake`/`tls.server_handshake`/`tls.http_response`/`tls.gap_note`） |
| `--role client` 或 `--role server` 分进程运行 | 客户端严格校验 `<TLS_CA>` 与 `<SNI_NAME>` SAN；服务端按 `<C2_PORT>` 监听一次连接并按服务端 `NextProtos` 顺序协商 ALPN | 0 | `E_OK`（同上对应事件） |
| `<SNI_NAME>` 不在服务端证书 SAN 内 | `--selftest`、服务端启动或客户端握手前拒绝；不降级校验、不设置 `InsecureSkipVerify` | 3 | `E_VERIFY`（`fatal`） |
| 客户端不信任 `<TLS_CA>` 签发的证书、证书过期或主机名不匹配 | `tls.DialWithDialer` 返回 `x509.UnknownAuthorityError`/`HostnameError`/`CertificateInvalidError`，`classifyNetError` 归类，不重试 | 3 | `E_VERIFY`（`fatal`） |
| `<ALPN_LIST>` 与服务端 `NextProtos` 无交集 | 握手在 ALPN 协商阶段失败，不静默回退明文 | 2 | `E_NET`（`fatal`，Go 返回 `no application protocol` 类错误） |
| `<CIPHER_SUITE_SET>` 含 TLS 1.3 套件、未知套件名，或 `<CURVE_PREF>` 含未知曲线 | 列表解析阶段拒绝，不构造 `tls.Config` | 1 | `E_ARG`（`fatal`） |
| 监听端口被占用、连接被拒/重置、DNS 失败、握手或读写超时 | `classifyNetError` 按超时与其他网络错误分别归类；低端口绑定被拒归权限错误 | 2 或 4 | `E_TIMEOUT` / `E_NET` / `E_PERM` |
| 非 `GET / ` 最小请求行或响应状态行不符 | `serveOne`/`runClient` 按帧格式错误拒绝 | 3 | `E_FRAME`（`fatal`） |
| `<TLS_CA>`/`<TLS_CERT>`/`<TLS_KEY>` 解析失败或文件读取被拒 | 分别按校验失败与权限错误退出，不打印私钥内容 | 3 或 4 | `E_VERIFY` / `E_PERM` |
| 显式 `--config`/`CSKF_CONFIG` 不存在；默认 `./cskf.json` 不存在 | 前者拒绝继续；后者记 `config.missing` WARN 并跳过文件层，继续用下层配置 | 1 或 0（继续） | `E_ARG` / `E_OK`（`config.missing`） |
| JSON 语法错误、BOM、非 UTF-8、重复键、空文件、超 1 MiB、顶层非对象、尾随内容 | 文件层拒绝 | 3 | `E_JSON` |
| 字段类型不符、环境变量 `CSKF_C2_PORT` 非十进制整数 | 合并层拒绝 | 3 | `E_VERIFY` |
| `--role`/`--log-level` 非枚举、端口越界、`<C2_HOST>` 非靶场主机、`<SNI_NAME>`/`<ALPN_LIST>` 格式非法、未知参数或缺值 | 参数或配置校验失败，不打开网络句柄 | 1 | `E_ARG` |

## 对应检测观测

以下观测点对照库内 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 第 2.3、2.5、3.3、4 节与 [拆解注释：JA3 与 JA4 指纹的构造](../../C2流量与协议特征/拆解注释/JA3与JA4指纹构造注释.md) 第 1–10 节；**规则名、阈值与字段落地以本地 Zeek/Suricata/代理版本为准，未入库的规则条目写卡时回填**。本卡为文档核对，未实机采集流量或日志。

- **JA3 与 JA4（客户端握手）**：抓包或 Zeek `ja3.log`/`ja4.log`（部分部署将 JA4 落在 `ssl.log`，见检测映射第 3.3 节）记录 `ja3`、`ja3_string`、`ja4`、`ja4_r`/`ja4_o` 等字段。判读顺序：① 用 `ssl.log` 的 `server_name`（`<SNI_NAME>`）与 `alpn`（`h2`/`http/1.1`）定位本靶场连接；② 把 `ja3_string` 五段与配置面对照——`SSLVersion` 反映 `MinVersion`/`MaxVersion`，`Cipher` 段中 TLS 1.2 套件顺序反映 `<CIPHER_SUITE_SET>` 而 TLS 1.3 三个套件顺序由 Go 固定，`EllipticCurve` 反映 `<CURVE_PREF>`，`EllipticCurvePointFormat` 固定为 `0`；③ 与同网段浏览器基线逐段比对，记录 `EXT_BY_GO` 对应的真实扩展集合与顺序差异、无 GREASE 导致的 JA4 扩展计数差异与 `JA4_o` 原序差异，**如实写出差距而不是宣称对齐**。注意 `ja3.py` 默认只处理 443 端口，非标 `<C2_PORT>` 需开 `any_port`，否则会得到空指纹；误报来自同一 Go 版本编译的不同程序共享同一指纹，以及中间盒改写 ClientHello。对应检测规则名与阈值**写卡时回填**。
- **JA3S / JA4S（服务端握手）**：`ja3.log` 的 JA3S 由 ServerHello 的版本、选中套件与扩展构成，JA4S 同理取自服务端握手响应；服务端 `tls.server_handshake` 只输出 `ja3s_partial=<version>,<cipher>,EXT_BY_SERVER` 与 `ja4s_note=extensions_not_exposed`，因为 Go 标准库不向应用暴露完整 ServerHello 扩展列表。抓包侧可核对选中 `cipher_suites`、ALPN 回选值与服务端证书；自建 Go 服务的 JA3S 稳定性高，易与同一 TLS 库的其他自建服务混淆，须结合证书与端口/时间窗口判定。对应规则名与阈值**写卡时回填**。
- **ALPN 协商结果**：`ssl.log` 的 `alpn`/`next_protocol`（字段名依 Zeek 版本）与两端 `tls.client_params`、`tls.server_handshake` 的 `alpn=` 对照。客户端 `<ALPN_LIST>` 为偏好顺序，服务端按自身 `NextProtos` 顺序回选；若只改 `<ALPN_LIST>` 为 `h2` 而服务端仍仅 `http/1.1`，握手直接失败而不产生成功会话。检测侧可关注「TLS 握手声明 `h2` 但后续 HTTP 头/帧不符合 HTTP/2」或「ALPN 与请求特征不一致」；误报包括代理降级、HTTP/1.1 回退与不支持 HTTP/2 的中转设备。对应规则名与阈值**写卡时回填**。
- **SNI 与 Host 一致性、TLS 扩展顺序**：`ssl.log.server_name` 应与客户端 `Host`（本卡同为 `<SNI_NAME>`）及 `x509.log` 的 `san.dns`/`san.ip` 一致，程序在 `tls.client_hello_observed` 与 `tls.server_handshake` 均输出 `sni_in_san=1` 作为对照基线；若后续把 SNI 与 Host 解耦或做域前置，会产生 `server_name` 与 HTTP `Host`、证书 SAN 的偏差（见 [域前置Host与SNI分离](域前置Host与SNI分离.md) 与检测映射第 2.5 节）。扩展顺序须从抓包 ClientHello 原始字节或 Zeek 的扩展列表读取，不能由本卡 `ja3_partial` 推导；浏览器基线通常含 GREASE 与更多扩展且顺序不同，这是区分纯 Go 客户端的关键证据。误报来自 CDN 域前置、通配符证书与 IP 直连（无 SNI）。对应规则名与阈值**写卡时回填**。
- **Zeek 与代理日志关联**：Zeek `ssl.log`/`ja3.log`/`ja4.log`、`x509.log`、`conn.log` 可按 `uid`/`community_id` 关联，核对 `server_name`、`alpn`、`ja3`/`ja4`、`cert_chain_fuids`、`issuer`、`san.dns`/`san.ip` 与连接时长/字节数；出口代理日志可补 HTTP `Host`、`User-Agent` 与 TLS SNI/指纹字段。字段名以本地部署版本为准，见 [Zeek 日志框架与字段](../../../Zeek日志/Zeek日志框架与字段/说明.md) 与 [Suricata 流量检测 README](../../../../检测响应/Suricata流量检测/README.md)；Suricata 侧是否内置 JA4 需按版本文档核对，不把本库字段名当通用值。
- **主机侧与进程遥测**：直接运行本程序可见 Sysmon 1（`ProcessCreate`：`Image`、`CommandLine`、`ParentImage`、`Hashes`）与安全日志 4688；若启用相应配置，可见 Sysmon 3（`NetworkConnect`，目标 `127.0.0.1:<C2_PORT>`）与 Sysmon 11（读取证书/私钥与配置文件时的文件访问）。字段与配置见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 与 [Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)。程序自产 JSONL `stderr` 日志不是系统遥测，仅用于与上述事件按时间对齐。
- **ATT&CK 回填**：`T1071.001`（Application Layer Protocol: Web Protocols，<https://attack.mitre.org/techniques/T1071/001/>）对应本卡在 TLS/HTTP 上封装控制通道并以 ALPN、SNI 与握手参数贴近合法 Web 流量的形态；关联 `T1573.002`（Encrypted Channel: Asymmetric Cryptography，<https://attack.mitre.org/techniques/T1573/002/>）对应证书与非对称加密通道。库内该卡专属检测规则或映射条目**写卡时回填**；现有方向见 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。

## 清理与回滚

- 停止进程与监听：等待 `tls-fingerprint-lab` 退出（`client`/`server`/`loopback` 均以 `defer` 关闭连接与监听，`server` 只接受一条连接即退出）；若手工中断导致残留，仅终止本卡启动的靶场进程，并复验 `Get-NetTCPConnection -LocalPort <C2_PORT> -State Listen -ErrorAction SilentlyContinue`（Windows）或 `ss -ltnp`（Linux）返回空。
- 删除测试证书与私钥：`./certs/` 下的 `ca.crt`、`ca.key.pem`、`server.crt`、`server.key.pem`、`server.ext`、`server.csr` 及任何由靶场 CA 签发的临时文件都在隔离靶场本地生成；用完删除整个临时目录，避免测试私钥与证书留存。若曾把测试根 CA 导入 `Cert:\CurrentUser\Root`，按 [自签测试CA与校验](自签测试CA与校验.md)「清理与回滚」用指纹核对后精确删除 `CN=<CA_NAME>` 条目，不按模糊条件批量删除。
- 删除构建产物与日志：删除 `tls-fingerprint-lab`（或 `.exe`）、任何重定向的 `stderr` JSONL、临时 `cskf.json` 与抓包/日志副本；含证书链、测试私钥或抓包原始字节的文件先按 D02 第 4.3 节脱敏再归档或不归档，不提交入库。
- 恢复环境变量与采集配置：PowerShell 执行 `Remove-Item Env:CSKF_CONFIG,Env:CSKF_LOG_LEVEL,Env:CSKF_C2_HOST,Env:CSKF_C2_PORT,Env:CSKF_SNI_NAME,Env:CSKF_ALPN_LIST,Env:CSKF_CIPHER_SUITE_SET,Env:CSKF_CURVE_PREF,Env:CSKF_TLS_CA,Env:CSKF_TLS_CERT,Env:CSKF_TLS_KEY -ErrorAction SilentlyContinue`；Bash 执行 `unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_C2_HOST CSKF_C2_PORT CSKF_SNI_NAME CSKF_ALPN_LIST CSKF_CIPHER_SUITE_SET CSKF_CURVE_PREF CSKF_TLS_CA CSKF_TLS_CERT CSKF_TLS_KEY`。若为观测临时启用 Zeek/Suricata/代理抓包或 Sysmon 配置，恢复备份配置并停掉自建采集会话，删除 `.pcap`/`.log`/`.evtx` 副本。若曾为 `lab.test` 编辑本机 hosts，恢复备份并执行 `ipconfig /flushdns`（或 `resolvectl flush-caches`）。
- 复验方法：运行 `tls-fingerprint-lab --selftest` 在证书已删除前应因找不到 `<TLS_CA>`/`<TLS_CERT>` 退出 3，这是预期回滚结果；确认 `Get-ChildItem Env:CSKF_*` 为空、`<C2_PORT>` 无监听、`./certs/` 与构建产物不存在，仓库内只保留本卡 Markdown。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头 7 字段、代码卡分段、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与短码、依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-74 清单行与交付约定）。
- [控制通道与远程任务代码卡目录 README](../README.md)（`transport/` 用途与交接；本次按限制只写本卡文件，未改 README 与交接表）。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（第 2.3、2.5、3.3、4 节：JA3/JA4、JA3S/JA4S、SNI/Host 与盲区）、[拆解注释：JA3 与 JA4 指纹的构造](../../C2流量与协议特征/拆解注释/JA3与JA4指纹构造注释.md)（JA3 五段与 GREASE、JA4 A/B/C 段与四变体、源码行号检查点）、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)（靶场边界与停止条件）。
- 相邻卡：[自签测试CA与校验](自签测试CA与校验.md)（证书 SAN 签发、导入与清理）、[域前置Host与SNI分离](域前置Host与SNI分离.md)（SNI 与 Host 解耦场景）、[协议与帧格式约定](../协议与帧格式约定.md)（D03）、[server/API 契约](../server/API契约.md)（D04）。
- [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)、[Zeek 日志框架与字段](../../../Zeek日志/Zeek日志框架与字段/说明.md)、[Suricata 流量检测 README](../../../../检测响应/Suricata流量检测/README.md)：事件号与日志字段说明。

### 官方文档与上游出处（取得日期 2026-12-23；库内规范取得日期 2026-12-22）

| 标题 | 发布者 | 原始地址 | 版本/核对内容 | 许可 |
| --- | --- | --- | --- | --- |
| `crypto/tls` `Config`（`CipherSuites`、`CurvePreferences`、`MinVersion`/`MaxVersion`、`NextProtos`、`ServerName`、`GetConfigForClient`）、`ClientHelloInfo`、`ConnectionState` | Go 项目 | <https://pkg.go.dev/crypto/tls> | Go 1.22+ 基线；TLS 1.3 套件不可通过 `CipherSuites` 自定义，`CipherSuites` 仅作用于 TLS 1.2 及以下，`ClientHelloInfo` 字段与 `tls.NewListener` 语义 | BSD-3-Clause（Go 标准库） |
| Go Downloads | Go 项目 | <https://go.dev/dl/> | D02 第 8 节基线 Go 1.22+；核对时 stable 为 go1.27.5、go1.26.12（2026-12-22） | BSD-3-Clause（Go 发行版） |
| RFC 8446（The Transport Layer Security (TLS) Protocol Version 1.3）、RFC 5246（TLS 1.2） | RFC Editor / IETF | <https://www.rfc-editor.org/rfc/rfc8446> ；<https://www.rfc-editor.org/rfc/rfc5246> | ClientHello/ServerHello 结构、`cipher_suites`、`supported_groups`、`signature_algorithms`、ALPN 与密钥协商 | RFC Editor 文档条款；仅引用编号与字段名 |
| RFC 6066（TLS Extensions: SNI）、RFC 7301（ALPN）、RFC 5280（X.509 / SAN） | RFC Editor / IETF | <https://www.rfc-editor.org/rfc/rfc6066> ；<https://www.rfc-editor.org/rfc/rfc7301> ；<https://www.rfc-editor.org/rfc/rfc5280> | `server_name` 扩展、`application_layer_protocol_negotiation` 与 SAN 主机名匹配依据 | RFC Editor 文档条款；仅引用编号与字段名 |
| `SCHANNEL_CRED` / `SCH_CREDENTIALS`、`InitializeSecurityContext`（Schannel 协议与算法限定） | Microsoft（Microsoft Learn） | <https://learn.microsoft.com/en-us/windows/win32/api/schannel/ns-schannel-schannel_cred> ；<https://learn.microsoft.com/en-us/windows/win32/api/schannel/ns-schannel-sch_credentials> | Windows SDK 10.0.22621；`dwProtocol`、`fEnabledProtocols`、`palgSupportedAlgs` 与系统策略决定扩展集合 | 官方文档（Microsoft Learn，CC BY 4.0；以页面标注为准） |
| Salesforce/ja3（`ja3.py`、`ja3s.py`、`ja3.zeek`）、FoxIO-LLC/ja4（`ja4.cc`、`JA4.md`，JA4 本体） | Salesforce / FoxIO-LLC | <https://github.com/salesforce/ja3> ；<https://github.com/FoxIO-LLC/ja4> | 库内归档 `C2流量与协议特征/上游原文/ja3/` 与 `ja4/`；JA3 五段与 GREASE 剥除、JA4 A/B/C 段与四变体；本卡仅静态阅读拆解注释，未运行脚本 | ja3 BSD-3-Clause；JA4 本体 BSD-3-Clause，JA4+ 家族 FoxIO License 1.1（本库未复制 JA4+ 源码） |
| MITRE ATT&CK：T1071.001 Application Layer Protocol: Web Protocols；T1573.002 Encrypted Channel: Asymmetric Cryptography | The MITRE Corporation | <https://attack.mitre.org/techniques/T1071/001/> ；<https://attack.mitre.org/techniques/T1573/002/> | 页面版本以官方站点为准；用于 technique ID 与名称标注 | CC BY-SA 4.0（仅编号与名称出处） |

### 许可

本文与所附 Go 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Go、Microsoft、OpenSSL、Salesforce、FoxIO、IETF/RFC Editor 与 MITRE ATT&CK 名称、API、字段、事件编号、标准编号和 URL 归各自发布方所有，仅作出处标注与事实核对；上游 JA3/JA4 源码未并入本卡源码、不构成再授权。文中不包含真实 C2 地址、令牌、凭据、私钥、真实域名或公网 IP，示例时间戳、SAN 摘要、配置值与 `127.0.0.1`、`8443`、`lab.test` 均为隔离靶场虚构或默认示意值。

取得日期：2026-12-23。
