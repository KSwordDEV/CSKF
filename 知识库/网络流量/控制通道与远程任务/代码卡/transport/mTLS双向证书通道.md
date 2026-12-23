# mTLS 双向证书 C2 通道（R-C2X-58）
语言/运行时：C++17（MSVC x64，WinHTTP 同步 API + crypt32 证书库）客户端 + Go 1.21+（`net/http`、`crypto/tls` 标准库）服务端 ｜ 平台与架构：客户端 Windows 10/11 x64；服务端 Linux/Windows x64（仅本地回环或已授权隔离靶场） ｜ 依赖与版本：MSVC 19.3x（VS 2022 17.x）、Windows SDK 10.0.22621（`winhttp.h`、`wincrypt.h`、`winhttp.lib`、`crypt32.lib`）、Go 1.21+ 标准库（`crypto/tls`、`crypto/x509`、`net/http`） ｜ 前提与权限：仅已授权隔离靶场；客户端在当前用户 `MY` 证书存储中已有目标客户端证书及其私钥；服务端持有测试服务端证书与匹配私钥；测试 CA 已签发双方证书并已配置到服务端 `ClientCAs`，客户端临时信任测试 CA（导入当前用户 `Root`）；普通用户权限即可，不写注册表、不安装服务 ｜ 动作：Go 服务端 `tls.LoadX509KeyPair(<SERVER_CERT>, <SERVER_KEY>)` → `ClientCAs` 加载测试 CA → `tls.Config{ClientAuth: tls.RequireAndVerifyClientCert}` → `VerifyPeerCertificate` 内按 `<CLIENT_CERT_THUMBPRINT>` 白名单比对并取 `VerifiedChains[0][0].Subject.CommonName` 作会话标识；C++ 客户端 `CertOpenStore(CERT_STORE_PROV_SYSTEM_W, ..., CERT_SYSTEM_STORE_CURRENT_USER, L"MY")` → `CertFindCertificateInStore(CERT_FIND_SHA1_HASH)` → `WinHttpSetOption(hSession, WINHTTP_OPTION_CLIENT_CERT_CONTEXT, pCertContext, sizeof(CERT_CONTEXT))` → `WinHttpSendRequest` 触发握手携带客户端证书；服务端拒绝时 TLS alert → 客户端 `ERROR_WINHTTP_SECURE_FAILURE`，计数并退避 ｜ 占位符：`<C2_HOST>`、`<C2_PORT>`、`<CLIENT_CERT_THUMBPRINT>`、`<CA_NAME>`、`<TLS_CA>`、`<SERVER_CERT>`、`<SERVER_KEY>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-58 的完整可编译双端实现：客户端源文件保存为 `mTLS双向证书通道.cpp`，服务端源文件保存为 `mTLS双向证书通道.go`，均为 UTF-8 无 BOM。用途是在隔离靶场复现「服务端要求并校验客户端证书、客户端从 Windows 当前用户 `MY` 存储选择证书、握手成功后按证书 CN 标识会话」的 mTLS 控制通道行为，并对照 TLS 握手、Schannel 日志、JA4 与主机网络事件进行检测观测。

- 只连接本机回环地址、自建测试服务、测试 CA 与测试证书；`127.0.0.1`、`8443`、全零指纹、`cskf-lab-ca`、`./certs/*` 都是隔离靶场默认值或占位值，不含真实域名、公网 IP、真实证书、私钥与令牌。
- 客户端只做一次最小 POST `/api/v1/beacon` 存活测试并读取小型 JSON 响应，不执行命令、不创建进程、不写载荷文件、不持久化。服务端只校验客户端证书并返回固定测试 JSON，不解释执行任务，不提供任务队列。
- 本卡的最小 JSON 请求/响应是通道存活演示，不是 D03 信封或 D04 接口；日志、配置注入、占位符、退出码与错误短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。
- `<CLIENT_CERT_THUMBPRINT>` 是 40 位十六进制 SHA-1 证书指纹（Windows 证书存储的 Certificate Hash / Thumbprint）：客户端用于 `CERT_FIND_SHA1_HASH` 定位证书，服务端用于白名单比对。它只作本地对象查找与靶场标识，不替代基于 CA 的证书链验证；生产环境应另行使用 SHA-256 指纹固定、最短有效期与吊销检查。
- 本卡固定 TLS 1.2（`MinVersion` 与 `MaxVersion` 均为 `tls.VersionTLS12`），便于在隔离靶场抓包时直接看到服务端 `CertificateRequest` 与客户端 `Certificate` 消息中的证书及指纹；放开到 TLS 1.3 后客户端证书位于握手加密部分，被动抓包不可见，需依赖端点遥测或实验性密钥日志。
- 本卡按清单行只做静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。上游机制参考库内 [Sliver mTLS C2 说明](../../Sliver/docs/sliver-docs/pages/docs/md/mTLS%20C2.md) 与 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)，未复制其源码。

### 调用链关键约定与易错点

1. **服务端加载密钥对与客户端 CA**。Go 先读 `<SERVER_CERT>` 与 `<SERVER_KEY>` 再 `tls.X509KeyPair`（本卡用 `LoadX509KeyPair` 的等价两步读取，便于把文件不存在、拒绝访问与证书/私钥不匹配分别归到 `E_ARG`、`E_PERM`、`E_VERIFY`），然后把 `<TLS_CA>` 的 PEM 追加到 `x509.NewCertPool()` 并赋给 `tls.Config.ClientCAs`。`ClientCAs` 是服务端验证客户端证书链的信任池，**不是**服务端自己的证书链；服务端自己的证书由 `tls.Config.Certificates` 提供。CA 证书的 Subject CN 必须等于 `<CA_NAME>`，`VerifyPeerCertificate` 同时核对客户端叶证书 `Issuer.CommonName == <CA_NAME>`，用于确认客户端证书确由该测试 CA 签发。
2. **`RequireAndVerifyClientCert` 与 `VerifyPeerCertificate` 的先后**。`ClientAuth: tls.RequireAndVerifyClientCert` 要求客户端必须提供证书，并由 `crypto/tls` 先用 `ClientCAs` 完成链与有效期校验；只有链校验通过后才调用 `VerifyPeerCertificate(rawCerts, verifiedChains)`。若客户端不带证书，握手会直接失败并由 `http.Server.ErrorLog` 记录 `TLS handshake error ... tls: client didn't provide a certificate`；若链不可信，失败发生在回调之前。回调内不重复做链验证，只做三件事：拒绝空链、校验证书签发者 CN 与 `<CA_NAME>` 一致、把 `sha1.Sum(leaf.Raw)` 的小写十六进制与规范化后的 `<CLIENT_CERT_THUMBPRINT>` 做常量时间比较；任一不满足返回非 nil error，握手中止并发送 TLS alert（如 `bad_certificate` / `unknown_ca`）。
3. **会话标识取自 `VerifiedChains[0][0].Subject.CommonName`**。回调与 HTTP handler 都从 `VerifiedChains[0][0]` 取叶证书，而不是从请求头、URL、Cookie 或未验证的 `PeerCertificates` 推断身份；handler 再次读取 `r.TLS.VerifiedChains[0][0].Subject.CommonName` 作为会话标识。为了让 CN 可直接写入 D02 的 `session_id` 字段（`^[0-9a-f]{16}$`），测试客户端证书的 CN 使用 16 位小写十六进制（示例 `a1b2c3d4e5f60718`）；CN 不符合该格式时 `session_id` 写空串，CN 保留在 `msg` 中，不把它塞进不合规范的字段。
4. **禁用会话恢复以保证每次握手都走校验回调**。本卡把 `SessionTicketsDisabled` 设为 `true`。TLS 会话恢复会跳过完整证书链校验与客户端证书重新提交，服务端可能不再调用 `VerifyPeerCertificate`，靶场就观测不到客户端证书与指纹；禁用 tickets 后每个 TCP/TLS 连接都完成完整握手，便于逐次核对 `client.verify_ok` / `client.verify_failed`。
5. **客户端从当前用户 `MY` 选择证书**。`CertOpenStore(CERT_STORE_PROV_SYSTEM_W, 0, 0, CERT_SYSTEM_STORE_CURRENT_USER, L"MY")` 只打开当前用户「个人」存储；`CertFindCertificateInStore(store, X509_ASN_ENCODING | PKCS_7_ASN_ENCODING, 0, CERT_FIND_SHA1_HASH, &hashBlob, nullptr)` 以 20 字节 SHA-1 指纹查找。输入指纹允许带空格、冒号或短横线，并统一转小写；必须正好 40 个十六进制字符。选中的证书必须在本机当前用户 `MY` 中配有私钥（`CERT_KEY_PROV_INFO_PROP_ID`），否则设置证书上下文后握手仍会失败；程序在日志中给出 `cert.no_private_key` 告警。
6. **`WinHttpSetOption` 的句柄与生命周期**。清单行要求在会话句柄调用 `WinHttpSetOption(hSession, WINHTTP_OPTION_CLIENT_CERT_CONTEXT, pCertContext, sizeof(CERT_CONTEXT))`，第四参数是 `CERT_CONTEXT` 结构大小而非指针大小，第三参数传 `PCCERT_CONTEXT` 指向的证书上下文。若当前系统在会话句柄返回 `ERROR_WINHTTP_INVALID_OPTION`，程序自动降级为在每个请求句柄 `WinHttpOpenRequest` 之后、`WinHttpSendRequest` 之前设置同一选项，并记 `cert.option_session_failed` 告警。无论哪种方式，证书上下文都必须在 WinHTTP 会话与请求句柄全部关闭之后才调用 `CertFreeCertificateContext`，证书库句柄最后再用 `CertCloseStore` 关闭；本卡用 `CertHandle` 成员声明顺序与析构顺序保证这一点。
7. **握手触发时机与拒绝表现**。`WinHttpOpen`、`WinHttpConnect`、`WinHttpOpenRequest` 不发起 TCP/TLS 握手；首个 `WinHttpSendRequest`（或紧随的 `WinHttpReceiveResponse`）才会建连并由 Schannel 完成 TLS 握手。服务端返回 `CertificateRequest` 时 Schannel 使用上面设置的证书上下文发送客户端 `Certificate` 与 `CertificateVerify`。若服务端拒绝（无证书、CA 不受信、白名单不匹配、签发者 CN 不符、CN 为空）或服务端证书不被客户端信任，WinHTTP 调用返回 `FALSE`，`GetLastError()` 为 `ERROR_WINHTTP_SECURE_FAILURE`（`12175`）；本卡把该错误归为 `E_VERIFY`（`rc=3`），计入连续失败次数并按 1s、2s、4s、8s、16s 退避，连续 5 次后退出 3。`ERROR_WINHTTP_TIMEOUT`（`12002`）归 `E_TIMEOUT`（`rc=2`），其余连接错误归 `E_NET`（`rc=2`）。本卡不提供忽略服务端证书校验的开关；客户端需在隔离靶场临时信任测试 CA。
8. **测试证书与信任准备（仅本机回环）**。用 OpenSSL 3.5 LTS 生成测试 CA：`openssl req -x509 -newkey rsa:2048 -nodes -keyout ./certs/ca.key -out ./certs/ca.crt -days 30 -subj "/CN=<CA_NAME>" -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign"`；服务端证书 CN 与 SAN 使用 `127.0.0.1`（`subjectAltName=IP:127.0.0.1`、`extendedKeyUsage=serverAuth`），保存为 `<SERVER_CERT>` / `<SERVER_KEY>`；客户端证书 CN 使用 16 位小写十六进制（如 `a1b2c3d4e5f60718`，`extendedKeyUsage=clientAuth`），转成 PFX 导入 `Cert:\CurrentUser\My`，把测试 CA 临时导入 `Cert:\CurrentUser\Root` 让客户端信任服务端证书。用 `(Get-ChildItem Cert:\CurrentUser\My | Where-Object { $_.Subject -like '*a1b2c3d4e5f60718*' }).Thumbprint` 取 40 位指纹填入 `<CLIENT_CERT_THUMBPRINT>`。测试证书、私钥、PFX 与临时信任的 CA 都不入库，结束后按「清理与回滚」删除。
9. **日志与配置注入**。优先级为 `命令行 > CSKF_<NAME> 环境变量 > JSON 字段（--config / CSKF_CONFIG，默认 ./cskf.json）> 编译期默认宏/Go 默认值`。默认配置不存在时跳过文件层；显式指定的 `--config` / `CSKF_CONFIG` 不存在退出 1（`E_ARG`）；JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象退出 3（`E_JSON`）；字段类型不符退出 3（`E_VERIFY`）；格式或范围非法退出 1（`E_ARG`）。两端日志都写 `stderr` 的 JSON Lines，不打印私钥、证书 PEM 或真实凭据；测试指纹只作为靶场对象标识记录。服务端 `VerifyPeerCertificate` 可能并发执行，日志函数用互斥锁保证单行完整。

## 配置、占位符与日志

占位符按 D02 第 2 节与清单行约定合并；下表只列本卡用到的项，`<CLIENT_CERT_THUMBPRINT>`、`<CA_NAME>`、`<SERVER_CERT>`、`<SERVER_KEY>` 为清单行写法，其余为 D02 通用项：

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译宏/Go 默认 | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<C2_HOST>` | host，`127.0.0.1` | `c2_host` | `CSKF_C2_HOST` | `CSKF_C2_HOST_DEFAULT` / `defaultHost` | 客户端连接与服务端监听的靶场回环地址 |
| `<C2_PORT>` | uint16，`8443` | `c2_port` | `CSKF_C2_PORT` | `CSKF_C2_PORT_DEFAULT` / `defaultPort` | 客户端连接与服务端监听的端口，1–65535 |
| `<CLIENT_CERT_THUMBPRINT>` | string，全零 40 位占位 | `client_cert_thumbprint` | `CSKF_CLIENT_CERT_THUMBPRINT` | `CSKF_CLIENT_CERT_THUMBPRINT_DEFAULT` / `defaultThumbprint` | 测试客户端证书 SHA-1 指纹（40 位十六进制）；客户端用于 `CERT_FIND_SHA1_HASH`，服务端用于白名单比对；必须替换为实际测试证书指纹 |
| `<CA_NAME>` | string，`cskf-lab-ca` | `ca_name` | `CSKF_CA_NAME` | `defaultCAName` | 测试 CA 的 Subject CN；服务端校验 CA 证书 CN 与客户端证书 Issuer CN |
| `<TLS_CA>` | path，`./certs/ca.crt` | `tls_ca` | `CSKF_TLS_CA` | `defaultTLSCA` | 测试 CA PEM 文件，服务端 `ClientCAs` 信任池来源 |
| `<SERVER_CERT>` | path，`./certs/server.crt` | `server_cert` | `CSKF_SERVER_CERT` | `defaultServerCert` | 测试服务端证书 PEM（D02 `<TLS_CERT>` 的本卡清单行写法） |
| `<SERVER_KEY>` | path，`./certs/server.key` | `server_key` | `CSKF_SERVER_KEY` | `defaultServerKey` | 测试服务端私钥 PEM（D02 `<TLS_KEY>` 的本卡清单行写法；只读入内存，不写日志、不入库） |
| `<CONFIG_FILE>` | path，`./cskf.json` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` / `defaultConfigPath` | 可选 JSON 配置入口，`--config` 优先 |
| `<LOG_LEVEL>` | enum，`INFO` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` / `defaultLogLevel` | `DEBUG`/`INFO`/`WARN`/`ERROR` 日志过滤级别 |

隔离靶场 `cskf.json` 示例（两端可共用；客户端只读取自己的字段，服务端读取服务端字段；`<CLIENT_CERT_THUMBPRINT>` 必须替换为实际测试证书指纹，不得填真实生产证书，测试后删除）：

```json
{
  "c2_host": "127.0.0.1",
  "c2_port": 8443,
  "client_cert_thumbprint": "0000000000000000000000000000000000000000",
  "ca_name": "cskf-lab-ca",
  "tls_ca": "./certs/ca.crt",
  "server_cert": "./certs/server.crt",
  "server_key": "./certs/server.key",
  "log_level": "INFO"
}
```

条件：仅在已授权隔离靶场临时目录使用；测试证书、私钥、PFX 与含实际指纹的配置不得跨出靶场，不提交入库；`server_cert`/`server_key`/`tls_ca` 指向本机生成的测试路径。
检测/噪声：读取配置文件本身不是网络检测对象；落盘与后续清理可能被 Sysmon 11（FileCreate）或文件审计记录，属测试准备噪声。

两端日志按 D02 第 4 节写 `stderr` 的 JSON Lines（UTF-8 无 BOM，每行 ≤4 KiB，不写 `null` 占位）：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（客户端 `mtls-client`，服务端 `mtls-server`）、`event`、`session_id`（客户端恒空；服务端取 16 位十六进制 CN，否则空串）、`task_id`（本卡无任务，恒空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选字段 `err`、`remote_addr`、`bytes`、`duration_ms`。事件名：客户端 `config.loaded`、`selftest.ok`、`cert.selected`、`cert.no_private_key`、`cert.option_session_failed`、`mtls.handshake_failed`、`request.send_failed`、`request.recv_failed`、`http.status`、`response.read_failed`、`channel.ok`、`response.invalid`、`retry.backoff`、`channel.stop`、`fatal`；服务端 `config.loaded`、`selftest.ok`、`ca.loaded`、`server.start`、`server.stop`、`client.verify_ok`、`client.verify_failed`、`tls.handshake_error`、`beacon.ok`、`request.rejected`、`fatal`。日志不含私钥、证书 PEM、真实凭据与完整载荷。

虚构日志示例（时间戳、端口与指纹为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.101Z","level":"INFO","component":"mtls-client","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: host=127.0.0.1 port=8443 log_level=INFO"}
{"ts":"2026-12-22T08:00:00.118Z","level":"INFO","component":"mtls-client","event":"cert.selected","session_id":"","task_id":"","rc":0,"msg":"client certificate selected from CurrentUser MY: thumbprint=0000000000000000000000000000000000000000"}
{"ts":"2026-12-22T08:00:00.125Z","level":"INFO","component":"mtls-server","event":"client.verify_ok","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"client certificate verified: cn=a1b2c3d4e5f60718 sha1=0000000000000000000000000000000000000000"}
{"ts":"2026-12-22T08:00:00.127Z","level":"INFO","component":"mtls-server","event":"beacon.ok","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"mTLS beacon accepted: cn=a1b2c3d4e5f60718","remote_addr":"127.0.0.1:54321","bytes":48,"duration_ms":1}
{"ts":"2026-12-22T08:00:00.129Z","level":"INFO","component":"mtls-client","event":"channel.ok","session_id":"","task_id":"","rc":0,"msg":"mTLS request ok: status=200","remote_addr":"127.0.0.1:8443","bytes":128,"duration_ms":12}
{"ts":"2026-12-22T08:00:01.130Z","level":"WARN","component":"mtls-server","event":"client.verify_failed","session_id":"","task_id":"","rc":3,"msg":"client certificate thumbprint not in whitelist: sha1=1111111111111111111111111111111111111111","err":"E_VERIFY: sha1 not in whitelist"}
```

条件：日志写到 `stderr`，隔离靶场中重定向到仅当前用户可读写的受控文件，用完删除；每行可用 `jq -c .` 校验；指纹值仅为测试占位。
检测/噪声：日志是程序自产记录，不是系统遥测；按 `event`、`rc` 与 `err` 排查，`client.verify_failed` 只表示本服务端白名单或签发者校验失败，不能单独当作恶意活动结论。

| 退出码 | 短码 | 本卡程序返回场景 |
| --- | --- | --- |
| 0 | `E_OK` | 客户端完成 `--max-rounds` 次请求或 `--selftest` 通过；服务端 `--selftest` 通过或收到中断后优雅停止 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、缺值、端口/轮数越界、`host`/`ca_name`/路径格式非法、显式配置文件不存在、客户端 `MY` 存储找不到该指纹证书、测试证书或 CA 文件不存在 |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | WinHTTP 打开会话/建连失败、连接被拒/重置/DNS 失败、接收超时（`12002`）、响应读取失败；服务端监听地址绑定失败或运行期 IO 异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 配置语法错、BOM、非 UTF-8、重复键、顶层非对象（`E_JSON`）；字段类型不符、指纹格式错、证书/私钥解析失败或密钥不匹配、CA 解析失败、`ca_name` 与 CA CN 不符、`ERROR_WINHTTP_SECURE_FAILURE`（`12175`，含服务端拒绝客户端证书与服务端证书不被信任）；连续 5 次握手/网络失败按最后一次 `rc` 退出 |
| 4 | `E_AUTH` / `E_PERM` | 客户端证书存储打开/读取被拒、服务端绑定低端口或文件读取被拒（`E_PERM`）；HTTP 状态 `401`/`403`（`E_AUTH`） |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /DUNICODE /D_UNICODE mTLS双向证书通道.cpp /link winhttp.lib crypt32.lib`（MSVC 19.3x，VS 2022 17.x x64 开发者命令提示符；Windows SDK 10.0.22621；输出 `mTLS双向证书通道.exe`，不提交编译产物）；`go build -o mTLS双向证书通道.server mTLS双向证书通道.go`（Go 1.21+，仅标准库；输出服务端可执行文件，不提交编译产物）。

校验：`mTLS双向证书通道.exe --selftest` 与 `mTLS双向证书通道.server --selftest` 均只读校验配置与输入并退出 0（服务端 `--selftest` 额外验证测试服务端证书/私钥匹配、CA CN 与白名单格式，不监听端口），`go vet ./...` 无告警，`jq -e . cskf.json >/dev/null` 通过。

## 代码单元

下方按职责分段：第 1–9 段拼合为 `mTLS双向证书通道.cpp`（C++17 WinHTTP 客户端），第 10–15 段拼合为 `mTLS双向证书通道.go`（Go 1.21+ 服务端）。每段按源码顺序排列，段首注释标出文件名与段序，去掉段首标注注释后即为可构建的单文件程序。

### 1. 文件头、编译期默认宏、配置结构与全局状态

本段给出客户端源文件的编译前提、头文件与链接库、D02 编译期默认宏、固定测试路径与请求体、合并后配置结构 `Cfg`、JSON 值结构与全局日志阈值/停止标志。所有默认地址与指纹都是隔离靶场占位，不含真实资产信息。

```cpp
// mTLS双向证书通道.cpp 第 1/9 段：文件头、编译期默认宏、配置结构与全局状态
// mTLS 双向证书 C2 通道客户端（R-C2X-58）—— 仅用于已授权隔离靶场，连接自建回环测试服务。
// 调用链：CertOpenStore(CURRENT_USER\MY) -> CertFindCertificateInStore(CERT_FIND_SHA1_HASH)
//        -> WinHttpSetOption(hSession, WINHTTP_OPTION_CLIENT_CERT_CONTEXT, pCert, sizeof(CERT_CONTEXT))
//        -> WinHttpSendRequest（触发 TLS 握手并携带客户端证书）-> WinHttpReceiveResponse -> WinHttpReadData。
// 配置：命令行 > CSKF_* 环境变量 > JSON 文件 > 编译期默认宏（D02 第 3 节）。
// 输出：stderr 上 D02 第 4 节 JSON Lines 日志；退出码 0–4 按 D02 第 5.1 节。
// 边界：不执行命令、不写文件、不持久化；源码与默认值不含真实地址、令牌、密钥与真实证书。
#define WIN32_LEAN_AND_MEAN
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <wincrypt.h>
#include <winhttp.h>
#pragma comment(lib, "winhttp.lib")
#pragma comment(lib, "crypt32.lib")
#include <algorithm>
#include <cctype>
#include <csignal>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <functional>
#include <iterator>
#include <map>
#include <string>
// D02 第 6.1 节编译期默认宏：仅隔离靶场回环默认值，不得写入真实主机、证书指纹或凭据。
#ifndef CSKF_C2_HOST_DEFAULT
#define CSKF_C2_HOST_DEFAULT "127.0.0.1"
#endif
#ifndef CSKF_C2_PORT_DEFAULT
#define CSKF_C2_PORT_DEFAULT 8443
#endif
#ifndef CSKF_CLIENT_CERT_THUMBPRINT_DEFAULT
#define CSKF_CLIENT_CERT_THUMBPRINT_DEFAULT "0000000000000000000000000000000000000000"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
// 本卡最小通道存活测试路径与固定请求体；不是生产 API，也不承载任务执行。
constexpr const char* kBeaconPath = "/api/v1/beacon";
constexpr const char* kRequestBody = "{\"v\":1,\"type\":\"beacon\",\"client\":\"cskf-lab-mtls\"}";
constexpr int kMaxFailures = 5;           // 连续网络/TLS 失败上限，达到后按最后一次短码退出
constexpr int kMaxResponseBytes = 65536;  // 只读取小型测试响应，防止异常服务端撑爆内存
// 合并后的客户端配置；cfg_path 与 cfg_explicit 记录 --config/CSKF_CONFIG 是否显式给出。
struct Cfg {
    std::string host = CSKF_C2_HOST_DEFAULT;              // 客户端连接目标（仅回环或隔离靶场）
    std::string thumbprint = CSKF_CLIENT_CERT_THUMBPRINT_DEFAULT;  // 40 位 SHA-1 证书指纹（小写规范化）
    std::string log_level = CSKF_LOG_LEVEL_DEFAULT;       // DEBUG/INFO/WARN/ERROR
    std::string cfg_path = CSKF_CONFIG_DEFAULT;           // JSON 配置入口路径
    uint16_t port = CSKF_C2_PORT_DEFAULT;                 // 目标端口，1–65535
    bool cfg_explicit = false;                            // 路径来自 --config 或 CSKF_CONFIG 时为 true
    bool selftest = false;                                // 只读配置自检，不访问证书库与网络
    int max_rounds = 1;                                   // 成功请求轮数上限，1–10000
};
// JSON 字段值：str 区分 JSON 字符串与数字等非字符串，类型不符时按 D02 归 E_VERIFY。
struct Val { std::string s; bool str = false; };
// 全局日志阈值与 Ctrl+C 停止标志；阈值由配置合并成功后设置，阈值以下事件不写 stderr。
static int g_log_level = 1;
static volatile std::sig_atomic_t g_stop = 0;
// 控制台事件处理器：仅置停止标志，让主循环在退避休眠的分片边界安全退出。
static BOOL WINAPI ctrl_handler(DWORD) { g_stop = 1; return TRUE; }
```

条件：见卡头前提；本段另需 MSVC 19.3x x64 与 Windows SDK 10.0.22621 环境，链接 `winhttp.lib` 与 `crypt32.lib`，仅在当前用户隔离靶场使用。
检测/噪声：无独立行为，随主流程（配置合并、证书选择与 mTLS 握手）触发；本段只有编译期声明、常量和全局变量，不产生网络、文件或证书库事件。

### 2. 日志级别、JSON Lines 输出与 Win32 文本辅助

本段实现 D02 日志基础：`level_of` 把级别名映射为阈值，`exit_of` 与 `short_for_winhttp` 把 WinHTTP 错误归类到 D02 短码与退出码分类，`jesc`/`utc_now`/`log_event` 输出单行 JSON Lines，`to_wide` 供 WinHTTP 宽字符参数使用，`win_err` 格式化系统错误码。客户端 `session_id` 与 `task_id` 恒为空串，不新增 D02 以外的字段。

```cpp
// mTLS双向证书通道.cpp 第 2/9 段：日志级别、JSON Lines 输出与 Win32 文本辅助
// level_of：把 DEBUG/INFO/WARN/ERROR 映射为 0..3 阈值；非法枚举返回 -1，由配置校验按 E_ARG 拒绝。
static int level_of(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// exit_of：按 D02 第 5.1 节把短码映射为退出码分类；未知短码按 E_INTERNAL(2) 兜底。
static int exit_of(const char* sc) {
    if (!std::strcmp(sc, "E_ARG") || !std::strcmp(sc, "E_NOT_FOUND")) return 1;
    if (!std::strcmp(sc, "E_NET") || !std::strcmp(sc, "E_TIMEOUT") ||
        !std::strcmp(sc, "E_RATE_LIMIT") || !std::strcmp(sc, "E_INTERNAL")) return 2;
    if (!std::strcmp(sc, "E_VERIFY") || !std::strcmp(sc, "E_FRAME") ||
        !std::strcmp(sc, "E_JSON") || !std::strcmp(sc, "E_VERSION") ||
        !std::strcmp(sc, "E_TYPE") || !std::strcmp(sc, "E_FRAG")) return 3;
    if (!std::strcmp(sc, "E_AUTH") || !std::strcmp(sc, "E_PERM")) return 4;
    return 2;
}
// short_for_winhttp：12175 是 TLS 安全失败（含服务端拒绝客户端证书），12002 是超时，其余归 E_NET。
static const char* short_for_winhttp(DWORD e) {
    // 服务端 TLS alert 或服务端证书校验失败统一表现为 ERROR_WINHTTP_SECURE_FAILURE
    if (e == ERROR_WINHTTP_SECURE_FAILURE) return "E_VERIFY";
    // WinHttpSendRequest/WinHttpReceiveResponse 超时归 E_TIMEOUT
    if (e == ERROR_WINHTTP_TIMEOUT) return "E_TIMEOUT";
    // 其余 DNS、连接被拒、连接重置与读写中断归 E_NET
    return "E_NET";
}
// jesc：按 RFC 8259 转义日志字符串中的引号、反斜杠、控制字符；UTF-8 多字节原样保留。
static std::string jesc(const std::string& s) {
    std::string o;
    for (unsigned char c : s) {
        // 引号与反斜杠需要反斜杠转义，否则会破坏单行 JSON 结构
        if (c == '"') o += "\\\"";
        else if (c == '\\') o += "\\\\";
        // 常见控制字符使用短转义，其余 C0 字符使用 \u00XX
        else if (c == '\n') o += "\\n";
        else if (c == '\r') o += "\\r";
        else if (c == '\t') o += "\\t";
        else if (c < 0x20) { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); o += b; }
        // 可见字符与 UTF-8 多字节直接追加
        else o += static_cast<char>(c);
    }
    return o;
}
// utc_now：用 GetSystemTime 取 UTC 并格式化为 RFC 3339 毫秒时间戳（带 Z），避免本地时区偏移。
static std::string utc_now() {
    SYSTEMTIME st{};
    GetSystemTime(&st);
    char b[40];
    // 秒以下固定 3 位毫秒，与 D02 示例时间格式一致
    std::snprintf(b, sizeof(b), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    return b;
}
// win_err：把 Win32 错误码格式化为稳定英文文本，不调用 FormatMessage，避免本地化差异。
static std::string win_err(DWORD e) {
    char b[64];
    std::snprintf(b, sizeof(b), "Win32 error %lu", static_cast<unsigned long>(e));
    return b;
}
// log_event：按 D02 第 4 节向 stderr 写一行 JSON Lines；低于 g_log_level 的事件直接丢弃。
// 固定字段 ts/level/component/event/session_id/task_id/rc/msg 必出；可选字段不适用时省略。
static void log_event(const Cfg& c, const char* lvl, const char* ev, int rc, const std::string& msg,
                      const std::string& err = "", const std::string& remote = "",
                      int bytes = -1, int dur = -1) {
    // 级别过滤：非法级别名不输出，避免格式错误的日志行
    int lv = level_of(lvl);
    if (lv < 0 || lv < g_log_level) return;
    // 固定字段按 D02 4.1 拼装；客户端无会话/任务，session_id 与 task_id 固定空串
    std::string l = "{\"ts\":\"" + utc_now() + "\",\"level\":\"" + lvl +
        "\",\"component\":\"mtls-client\",\"event\":\"" + ev +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jesc(msg.substr(0, 256)) + "\"";
    // 可选 err 只在非空时输出，并截断到 256 字节防日志膨胀
    if (!err.empty()) l += ",\"err\":\"" + jesc(err.substr(0, 256)) + "\"";
    // 可选 remote_addr 只写 host:port，不写 URL userinfo 或查询串
    if (!remote.empty()) l += ",\"remote_addr\":\"" + jesc(remote) + "\"";
    // 可选 bytes 表示本次响应体或请求体字节数，非负才输出
    if (bytes >= 0) l += ",\"bytes\":" + std::to_string(bytes);
    // 可选 duration_ms 表示操作耗时毫秒，非负才输出
    if (dur >= 0) l += ",\"duration_ms\":" + std::to_string(dur);
    // 一次写入整行再换行，避免多线程/重定向时行内容交错
    std::string line = l + "}\n";
    std::fwrite(line.data(), 1, line.size(), stderr);
    std::fflush(stderr);
    (void)c;  // 日志阈值由全局 g_log_level 控制，保留参数以便后续扩展字段
}
// to_wide：把 UTF-8 的 host/路径转为 UTF-16LE 供 WinHTTP 宽字符 API 使用；转换失败返回空串。
static std::wstring to_wide(const std::string& s) {
    if (s.empty()) return L"";
    // 先查询目标宽字符数量（不含结尾 NUL 的 size 形式）
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return L"";
    // 按所需长度分配并执行转换
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), static_cast<int>(s.size()), &w[0], n);
    return w;
}
```

条件：见卡头前提；本段另需 `stderr` 可写，日志写失败不改变程序退出码与流程，不输出私钥、证书 PEM 或真实凭据。
检测/噪声：无独立行为，随主流程（配置合并、证书选择、握手与退避）触发；日志为程序自产记录，不是系统遥测。

### 3. UTF-8 校验与最小严格 JSON 解析原语

本段提供配置 JSON 解析所需的纯内存原语：`valid_utf8` 按 RFC 3629 校验 UTF-8；`skip_ws`、`parse_u64_str`、`parse_jstr`、`walk_obj`、`span` 组成单遍顶层对象遍历器，只提取键与原始值区间，拒绝控制字符、非法转义、截断编码与尾随内容；解析失败由 `load_cfg_file` 统一归 `E_JSON`（退出 3）。

```cpp
// mTLS双向证书通道.cpp 第 3/9 段：UTF-8 校验与最小严格 JSON 解析原语
// valid_utf8：按 RFC 3629 校验输入字节串；输入 s，返回 false 表示截断、非法续字节、过长编码、越界或代理项。
static bool valid_utf8(const std::string& s) {
    size_t i = 0;
    // 逐码点扫描，i 指向当前码点的首字节
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        // ASCII 单字节直接前进
        if (c < 0x80) { ++i; continue; }
        // 按首字节高位确定 2/3/4 字节序列长度，其余模式非法
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 :
                   (c & 0xF8) == 0xF0 ? 4 : 0;
        // 长度前缀非法或剩余字节不足时拒绝
        if (!n || i + n > s.size()) return false;
        // 取首字节有效位作为码点初值
        unsigned int cp = c & (0x7F >> n);
        // 逐个检查续字节必须形如 10xxxxxx 并并入码点
        for (size_t k = 1; k < n; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (d & 0x3F);
        }
        // 拒绝过长编码、超过 U+10FFFF 与 UTF-16 代理区码点
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) ||
            (n == 4 && cp < 0x10000) || cp > 0x10FFFF ||
            (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        // 移动到下一个码点
        i += n;
    }
    return true;
}
// skip_ws：跳过 JSON 允许的空格、制表、回车与换行，不改变其他字符。
static void skip_ws(const std::string& s, size_t& p) {
    while (p < s.size() && std::isspace(static_cast<unsigned char>(s[p]))) ++p;
}
// parse_u64_str：解析十进制无符号整数，拒绝前导零、符号、空格与溢出；供环境变量/命令行数值解析。
static bool parse_u64_str(const std::string& s, uint64_t& out) {
    // 空串与带前导零的多位串在 D02 数值格式中均非法
    if (s.empty() || (s.size() > 1 && s[0] == '0')) return false;
    uint64_t v = 0;
    for (char c : s) {
        // 非数字字符直接拒绝，不接受 +、- 或十六进制前缀
        if (c < '0' || c > '9') return false;
        uint64_t d = static_cast<uint64_t>(c - '0');
        // 乘法前检查溢出，防止回绕绕过范围校验
        if (v > (UINT64_MAX - d) / 10) return false;
        v = v * 10 + d;
    }
    out = v;
    return true;
}
// parse_jstr：解析以双引号起始的 JSON 字符串并处理转义；输入游标 p，输出 out。
// 拒绝原始控制字符、非法转义、截断 \uXXXX 与孤立代理项，成功时游标停在闭合引号之后。
static bool parse_jstr(const std::string& s, size_t& p, std::string& out) {
    out.clear();
    // 必须以双引号开始
    if (p >= s.size() || s[p] != '"') return false;
    for (++p; p < s.size();) {
        unsigned char c = static_cast<unsigned char>(s[p]);
        // 闭合引号结束字符串解析
        if (c == '"') { ++p; return true; }
        // JSON 字符串内不允许未转义的控制字符
        if (c < 0x20) return false;
        if (c == '\\') {
            // 反斜杠后必须有转义字符
            if (++p >= s.size()) return false;
            char e = s[p++];
            // 常见单字符转义
            if (e == '"' || e == '\\' || e == '/') out += e;
            else if (e == 'b') out += '\b';
            else if (e == 'f') out += '\f';
            else if (e == 'n') out += '\n';
            else if (e == 'r') out += '\r';
            else if (e == 't') out += '\t';
            else if (e == 'u') {
                // \uXXXX 必须恰好 4 位十六进制
                if (p + 4 > s.size()) return false;
                uint32_t cp = 0;
                for (int k = 0; k < 4; ++k) {
                    char h = s[p++];
                    cp <<= 4;
                    if (h >= '0' && h <= '9') cp |= static_cast<uint32_t>(h - '0');
                    else if (h >= 'a' && h <= 'f') cp |= static_cast<uint32_t>(h - 'a' + 10);
                    else if (h >= 'A' && h <= 'F') cp |= static_cast<uint32_t>(h - 'A' + 10);
                    else return false;
                }
                // 本卡配置不含补充平面字符，拒绝代理项与 NUL
                if (cp >= 0xD800 || cp == 0) return false;
                // 按码点范围写成 1–3 字节 UTF-8
                if (cp < 0x80) out += static_cast<char>(cp);
                else if (cp < 0x800) {
                    out += static_cast<char>(0xC0 | (cp >> 6));
                    out += static_cast<char>(0x80 | (cp & 63));
                } else {
                    out += static_cast<char>(0xE0 | (cp >> 12));
                    out += static_cast<char>(0x80 | ((cp >> 6) & 63));
                    out += static_cast<char>(0x80 | (cp & 63));
                }
            } else return false;
        } else {
            // 普通字节（含 UTF-8 多字节序列）原样追加
            out += static_cast<char>(c);
            ++p;
        }
    }
    // 没有闭合引号即失败
    return false;
}
// walk_obj：遍历顶层 JSON 对象的键值对，把每个值的原始区间 [a,b) 交给回调；嵌套对象/数组整体校验语法。
// 输入为完整文本与起始游标 p，返回 false 表示顶层不是对象或遇到语法错误；成功时 p 停在闭合花括号之后。
static bool walk_obj(const std::string& s, size_t& p,
                     const std::function<bool(const std::string&, size_t, size_t)>& cb) {
    skip_ws(s, p);
    // 顶层必须是对象起始花括号
    if (p >= s.size() || s[p] != '{') return false;
    skip_ws(s, ++p);
    // 空对象直接消费右花括号并成功
    if (p < s.size() && s[p] == '}') { ++p; return true; }
    for (;;) {
        skip_ws(s, p);
        std::string key;
        // 键必须是 JSON 字符串，之后必须是冒号
        if (!parse_jstr(s, p, key)) return false;
        skip_ws(s, p);
        if (p >= s.size() || s[p] != ':') return false;
        skip_ws(s, ++p);
        if (p >= s.size()) return false;
        size_t a = p;
        // 字符串值单独解析以校验转义与闭合引号
        if (s[p] == '"') {
            std::string tmp;
            if (!parse_jstr(s, p, tmp)) return false;
        // 嵌套对象/数组按括号深度整体跳过，内部字符串仍走 parse_jstr 防止误判括号
        } else if (s[p] == '{' || s[p] == '[') {
            char open = s[p], close = open == '{' ? '}' : ']';
            int depth = 0;
            for (;;) {
                if (p >= s.size()) return false;
                if (s[p] == '"') {
                    std::string tmp;
                    if (!parse_jstr(s, p, tmp)) return false;
                    continue;
                }
                if (s[p] == open) ++depth;
                else if (s[p] == close && --depth == 0) { ++p; break; }
                ++p;
            }
        // 数字、true/false/null 读取到分隔符为止；拒绝 NaN/Infinity 等非 JSON 字面量
        } else {
            while (p < s.size() && s[p] != ',' && s[p] != '}' &&
                   !std::isspace(static_cast<unsigned char>(s[p]))) ++p;
            std::string raw = s.substr(a, p - a);
            if (raw.empty() || raw == "NaN" || raw == "Infinity" || raw == "-Infinity") return false;
        }
        // 回调处理该键；返回 false 表示重复键或类型错误，立即终止遍历
        if (!cb(key, a, p)) return false;
        skip_ws(s, p);
        if (p >= s.size()) return false;
        // 逗号继续下一对，右花括号消费后结束对象；其他字符即语法错误
        if (s[p] == ',') { ++p; continue; }
        if (s[p] != '}') return false;
        ++p;
        return true;
    }
}
// span：取出 [a,b) 并去掉两端空白，用于把数字等原始值的文本交给类型解析。
static std::string span(const std::string& s, size_t a, size_t b) {
    while (a < b && std::isspace(static_cast<unsigned char>(s[a]))) ++a;
    while (b > a && std::isspace(static_cast<unsigned char>(s[b - 1]))) --b;
    return s.substr(a, b - a);
}
```

条件：见卡头前提；本段为纯内存字节与 JSON 语法校验，输入文本由 `load_cfg_file` 限制在 1 MiB 内并排除 BOM。
检测/噪声：无独立行为，随主流程（配置合并）触发；不产生文件、网络或系统日志事件。

### 4. JSON 配置读取与配置值校验

本段实现 `load_cfg_file` 与四个配置值校验函数：读取不超过 1 MiB、无 BOM、合法 UTF-8 的配置文件，用 `walk_obj` 遍历顶层对象并拒绝重复键与尾随内容；`valid_host`、`normalize_thumbprint`、`valid_path`、`valid_log_level` 分别校验主机格式、40 位 SHA-1 指纹、路径长度与日志级别枚举。文件缺失/不可读归 `E_ARG`，解析与编码错误归 `E_JSON`。

```cpp
// mTLS双向证书通道.cpp 第 4/9 段：JSON 配置读取与配置值校验
// load_cfg_file：读取并严格校验 JSON 配置文件，输出顶层键值表；返回 0 成功、1 E_ARG 文件缺失/不可读、3 E_JSON 语法/编码/重复键/尾随内容。
static int load_cfg_file(const std::string& path, std::map<std::string, Val>& out, std::string& err) {
    std::ifstream f(path, std::ios::binary);
    // 文件打不开（不存在、无权限或目录）统一按显式配置参数错误处理
    if (!f) { err = "E_ARG: config file not found or unreadable"; return 1; }
    // 二进制读取全文，保留原始字节以便先做 BOM 与 UTF-8 校验
    std::string s((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    // 配置上限 1 MiB；超限按 E_JSON 拒绝，避免无界内存读取
    if (s.size() > 1048576) { err = "E_JSON: config exceeds 1 MiB"; return 3; }
    // UTF-8 BOM 与非法 UTF-8 都按 D02 归 E_JSON
    if (s.size() >= 3 && static_cast<unsigned char>(s[0]) == 0xEF &&
        static_cast<unsigned char>(s[1]) == 0xBB && static_cast<unsigned char>(s[2]) == 0xBF) {
        err = "E_JSON: UTF-8 BOM not allowed"; return 3;
    }
    if (!valid_utf8(s)) { err = "E_JSON: invalid UTF-8"; return 3; }
    size_t p = 0;
    bool ok = walk_obj(s, p, [&](const std::string& k, size_t a, size_t b) {
        // 重复键直接按 E_JSON 拒绝；错误原因通过 err 传给调用方
        if (out.count(k)) { err = "E_JSON: duplicate key " + k; return false; }
        Val v;
        // 字符串值完整解码校验转义；非字符串保留原始文本（数字/布尔等）由上层按类型判断
        v.str = (a < s.size() && s[a] == '"');
        if (v.str) {
            size_t q = a;
            if (!parse_jstr(s, q, v.s) || q != b) { err = "E_JSON: bad string"; return false; }
        } else {
            v.s = span(s, a, b);
        }
        out[k] = v;
        return true;
    });
    // 顶层不是对象、键缺冒号、引号未闭合等语法错误统一归 E_JSON
    if (!ok) { if (err.empty()) err = "E_JSON: malformed top-level object"; return 3; }
    // 闭合花括号之后只允许空白，拒绝尾随内容
    skip_ws(s, p);
    if (p != s.size()) { err = "E_JSON: trailing content"; return 3; }
    return 0;
}
// valid_host：校验 D02 host 字符类与边界；允许回环 IPv4、IPv6 冒号与域名标签，拒绝 scheme、端口与路径。
static bool valid_host(const std::string& h) {
    if (h.empty() || h.size() > 253) return false;
    // 只允许字母数字、点、连字符与 IPv6 冒号；其他字符（含 /、@、空格）一律拒绝
    for (unsigned char c : h) {
        if (!(std::isalnum(c) != 0 || c == '.' || c == '-' || c == ':')) return false;
    }
    // 首尾不能是分隔符，且不允许连续点或空标签
    if (h.front() == '.' || h.back() == '.' || h.front() == '-' || h.back() == '-' ||
        h.front() == ':' || h.back() == ':') return false;
    if (h.find("..") != std::string::npos) return false;
    return true;
}
// normalize_thumbprint：去掉空格、冒号、短横线并转小写；仅接受 40 位十六进制，非法返回空串。
static std::string normalize_thumbprint(const std::string& in) {
    std::string out;
    for (unsigned char c : in) {
        // 允许 Windows 证书管理界面常见的空格、冒号或短横线分组，统一剥离
        if (c == ' ' || c == '\t' || c == '\r' || c == '\n' || c == ':' || c == '-') continue;
        // 其余字符必须是十六进制数字，否则格式非法
        if (!std::isxdigit(c)) return "";
        out.push_back(static_cast<char>(std::tolower(c)));
    }
    // SHA-1 指纹固定 40 个十六进制字符（20 字节）
    if (out.size() != 40) return "";
    return out;
}
// valid_path：D02 path 约束为 1–260 字符且非空；具体文件是否存在由后续读取分支判断。
static bool valid_path(const std::string& p) { return !p.empty() && p.size() <= 260; }
// valid_log_level：日志级别只接受 D02 的四个枚举值，合法返回 true。
static bool valid_log_level(const std::string& s) { return level_of(s.c_str()) >= 0; }
```

条件：见卡头前提；本段另需配置文件位于本机受控路径，解析只读取文件、不执行其中内容；超过 1 MiB、含 BOM 或非法 UTF-8 时拒绝。
检测/噪声：读取 `cskf.json` 是普通文件访问，Sysmon 11 仅在文件创建或写入时留记录；解析阶段不发起网络连接、不读证书库。

### 5. 命令行解析与四层配置合并

本段由 `parse_args` 解析命令行显式项（`--config`、`--log-level`、`--c2-host`、`--c2-port`、`--client-cert-thumbprint`、`--max-rounds`、`--selftest`、`--help`），再由 `resolve_cfg` 按 `命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏` 合并，最后统一校验类型、格式与范围。`--help` 打印用法后退出 0；显式配置文件缺失、格式或越界错误分别按退出码 1/3 返回。

```cpp
// mTLS双向证书通道.cpp 第 5/9 段：命令行解析与四层配置合并
// usage：向 stdout 打印本卡命令行用法与四层配置优先级说明，无输入/返回值。
static void usage() {
    std::printf("mTLS two-way certificate C2 channel client (R-C2X-58, lab only)\n"
                "  --config <file>                 JSON config (CLI > CSKF_* env > JSON > macro)\n"
                "  --c2-host <host>                loopback/lab target host (default 127.0.0.1)\n"
                "  --c2-port <port>                target port 1..65535 (default 8443)\n"
                "  --client-cert-thumbprint <hex>  40 hex SHA-1 thumbprint in CurrentUser MY\n"
                "  --log-level <LEVEL>             DEBUG|INFO|WARN|ERROR\n"
                "  --max-rounds <n>                successful requests before exit, 1..10000 (default 1)\n"
                "  --selftest                      validate config only; no cert store or network access\n"
                "  --help                          print this message\n");
}
// parse_args：解析 argv 到显式键值表；缺值、未知参数、--max-rounds 越界返回 1 并写 err，--help 直接退出 0。
static int parse_args(int argc, char** argv, std::map<std::string, Val>& cli, Cfg& c, std::string& err) {
    for (int i = 1; i < argc; ++i) {
        std::string a(argv[i]);
        // 无值开关先处理，不需要读取下一个参数
        if (a == "--help") { usage(); std::exit(0); }
        if (a == "--selftest") { c.selftest = true; continue; }
        // 其余选项都必须带值；缺值立即报参数错误
        if (i + 1 >= argc) { err = "E_ARG: missing value for " + a; return 1; }
        std::string v(argv[++i]);
        // 配置入口单独记录并标记显式来源，决定文件缺失时是否按 E_ARG 退出
        if (a == "--config") { c.cfg_path = v; c.cfg_explicit = true; }
        // 文本类占位符按 JSON 字段名写入 CLI 表，类型标记为字符串
        else if (a == "--c2-host") cli["c2_host"] = Val{v, true};
        else if (a == "--log-level") cli["log_level"] = Val{v, true};
        else if (a == "--client-cert-thumbprint") cli["client_cert_thumbprint"] = Val{v, true};
        // 数值类选项先按十进制无符号解析，范围在 resolve_cfg 统一校验
        else if (a == "--c2-port") {
            uint64_t n = 0;
            if (!parse_u64_str(v, n) || n < 1 || n > 65535) { err = "E_ARG: --c2-port out of range 1..65535"; return 1; }
            cli["c2_port"] = Val{v, false};
        } else if (a == "--max-rounds") {
            uint64_t n = 0;
            if (!parse_u64_str(v, n) || n < 1 || n > 10000) { err = "E_ARG: --max-rounds out of range 1..10000"; return 1; }
            c.max_rounds = static_cast<int>(n);
        // 未知参数直接拒绝，避免拼写错误被静默忽略
        } else { err = "E_ARG: unknown option " + a; return 1; }
    }
    return 0;
}
// resolve_cfg：完成四层配置合并与校验，返回 0 成功或 D02 退出码；成功时 c 保存最终值并填入错误短码前缀的 err。
static int resolve_cfg(int argc, char** argv, Cfg& c, std::string& err) {
    std::map<std::string, Val> cli, js;
    // 第一步解析命令行显式项；--help 在此退出
    int rc = parse_args(argc, argv, cli, c, err);
    if (rc != 0) return rc;
    // 配置路径优先级：--config > CSKF_CONFIG > 编译期默认；环境变量非空即视为显式配置
    if (!c.cfg_explicit) {
        const char* env_cfg = std::getenv("CSKF_CONFIG");
        if (env_cfg && *env_cfg) { c.cfg_path = env_cfg; c.cfg_explicit = true; }
    }
    // 显式路径必须存在并解析；默认路径不存在时跳过 JSON 文件层继续使用环境变量/默认值
    bool load_json = c.cfg_explicit;
    if (!load_json) {
        std::ifstream probe(c.cfg_path, std::ios::binary);
        load_json = probe.good();
    }
    if (load_json) {
        rc = load_cfg_file(c.cfg_path, js, err);
        if (rc != 0) return rc;
    }
    // pick：按命令行 > 环境变量 > JSON > 默认值返回一个原始值；wantStr 仅用于给环境变量/默认值标记类型
    auto pick = [&](const char* key, const char* env, bool want_str, const Val& def) -> Val {
        auto it = cli.find(key);
        if (it != cli.end()) return it->second;
        const char* e = std::getenv(env);
        if (e && *e) return Val{std::string(e), want_str};
        it = js.find(key);
        if (it != js.end()) return it->second;
        return def;
    };
    // get_text：文本字段在 JSON 中必须为字符串；类型不符归 E_VERIFY(3)
    auto get_text = [&](const char* key, const char* env, const char* def, std::string& out) -> int {
        Val v = pick(key, env, true, Val{def, true});
        if (!v.str) { err = std::string("E_VERIFY: ") + key + " must be a string"; return 3; }
        out = v.s;
        return 0;
    };
    // get_num：数值字段在 JSON 中不能是字符串；十进制解析失败归 E_VERIFY(3)，范围检查在合并后统一做
    auto get_num = [&](const char* key, const char* env, const char* def, uint64_t& out) -> int {
        Val v = pick(key, env, false, Val{def, false});
        if (v.str) { err = std::string("E_VERIFY: ") + key + " must be a number"; return 3; }
        if (!parse_u64_str(v.s, out)) { err = std::string("E_VERIFY: invalid integer ") + key; return 3; }
        return 0;
    };
    // 逐项合并文本与数值字段；任一步失败立即返回对应退出码
    uint64_t port = 0;
    std::string def_port = std::to_string(CSKF_C2_PORT_DEFAULT);
    int r = 0;
    if ((r = get_text("c2_host", "CSKF_C2_HOST", CSKF_C2_HOST_DEFAULT, c.host)) != 0) return r;
    if ((r = get_text("client_cert_thumbprint", "CSKF_CLIENT_CERT_THUMBPRINT",
                      CSKF_CLIENT_CERT_THUMBPRINT_DEFAULT, c.thumbprint)) != 0) return r;
    if ((r = get_text("log_level", "CSKF_LOG_LEVEL", CSKF_LOG_LEVEL_DEFAULT, c.log_level)) != 0) return r;
    if ((r = get_num("c2_port", "CSKF_C2_PORT", def_port.c_str(), port)) != 0) return r;
    // 指纹先去空格/冒号/短横线并转小写，再校验 40 位十六进制；格式非法归 E_ARG(1)
    std::string normalized = normalize_thumbprint(c.thumbprint);
    if (normalized.empty()) { err = "E_ARG: client_cert_thumbprint must be 40 hex characters"; return 1; }
    c.thumbprint = normalized;
    // 合并后统一做范围与枚举校验，避免非法值进入网络或证书库调用
    if (!valid_host(c.host)) { err = "E_ARG: c2_host format invalid"; return 1; }
    if (port < 1 || port > 65535) { err = "E_ARG: c2_port out of range 1..65535"; return 1; }
    if (!valid_log_level(c.log_level)) { err = "E_ARG: log_level must be DEBUG/INFO/WARN/ERROR"; return 1; }
    if (!valid_path(c.cfg_path)) { err = "E_ARG: config path too long"; return 1; }
    c.port = static_cast<uint16_t>(port);
    return 0;
}
```

条件：见卡头前提；本段仅读写参数、环境变量与可选 JSON 文件，不读取证书库、不发网络请求；`--help` 直接退出 0。
检测/噪声：无独立网络或系统改动；环境变量只在当前进程内读取，不写用户级或系统级环境。

### 6. RAII 句柄、客户端证书查找与证书上下文设置

本段定义 `CertHandle` 与 `WinHttpHandle` 两个 RAII 包装，保证证书上下文、证书库与 WinHTTP 句柄按安全顺序释放；`hex_to_20` 把规范化指纹转为 20 字节哈希块，`open_client_cert` 打开当前用户 `MY` 并用 `CertFindCertificateInStore(CERT_FIND_SHA1_HASH)` 查找证书、检查私钥属性；`set_client_cert` 以 `sizeof(CERT_CONTEXT)` 调用 `WinHttpSetOption(WINHTTP_OPTION_CLIENT_CERT_CONTEXT)`。

```cpp
// mTLS双向证书通道.cpp 第 6/9 段：RAII 句柄、客户端证书查找与证书上下文设置
// CertHandle：持有当前用户 MY 证书库与目标证书上下文；析构先释放证书上下文再关闭库，保证句柄逆序安全。
struct CertHandle {
    HCERTSTORE store = nullptr;
    PCCERT_CONTEXT cert = nullptr;
    ~CertHandle() {
        // 先释放证书上下文（含私钥引用），再关闭存储句柄，避免存储提前关闭导致上下文失效
        if (cert) CertFreeCertificateContext(cert);
        if (store) CertCloseStore(store, 0);
    }
    CertHandle(const CertHandle&) = delete;
    CertHandle& operator=(const CertHandle&) = delete;
};
// WinHttpHandle：WinHTTP 句柄 RAII 包装；析构调用 WinHttpCloseHandle，禁止拷贝防止重复关闭。
struct WinHttpHandle {
    HINTERNET h = nullptr;
    explicit WinHttpHandle(HINTERNET x = nullptr) : h(x) {}
    ~WinHttpHandle() { if (h) WinHttpCloseHandle(h); }
    WinHttpHandle(const WinHttpHandle&) = delete;
    WinHttpHandle& operator=(const WinHttpHandle&) = delete;
};
// hex_to_20：把规范化后的 40 位十六进制指纹解析为 20 字节；长度或字符非法返回 false。
static bool hex_to_20(const std::string& hex, BYTE out[20]) {
    if (hex.size() != 40) return false;
    // 每两个十六进制字符组成一个字节，直接写入调用方的 20 字节数组
    for (size_t i = 0; i < 20; ++i) {
        auto nib = [](char c) -> int {
            if (c >= '0' && c <= '9') return c - '0';
            if (c >= 'a' && c <= 'f') return c - 'a' + 10;
            if (c >= 'A' && c <= 'F') return c - 'A' + 10;
            return -1;
        };
        int hi = nib(hex[i * 2]), lo = nib(hex[i * 2 + 1]);
        // 任一半字节非法即整体失败
        if (hi < 0 || lo < 0) return false;
        out[i] = static_cast<BYTE>((hi << 4) | lo);
    }
    return true;
}
// open_client_cert：打开 CurrentUser\MY，按 CERT_FIND_SHA1_HASH 查找证书并检查私钥属性；返回 0 成功或 D02 退出码。
static int open_client_cert(const Cfg& c, CertHandle& h, std::string& err, bool& has_key) {
    BYTE raw[20] = {};
    // 进入 Win32 调用前再次确认指纹格式，防止调用方绕过配置校验
    if (!hex_to_20(c.thumbprint, raw)) { err = "E_ARG: thumbprint must be 40 hex characters"; return 1; }
    // 只打开当前用户个人存储 MY；CERT_SYSTEM_STORE_CURRENT_USER 避免访问机器级存储
    h.store = CertOpenStore(CERT_STORE_PROV_SYSTEM_W, 0, 0, CERT_SYSTEM_STORE_CURRENT_USER, L"MY");
    if (!h.store) {
        DWORD e = GetLastError();
        // 访问被拒归 E_PERM(4)，其余打开失败按 E_INTERNAL(2) 记录
        err = "E_PERM: CertOpenStore(CurrentUser\\MY) failed: " + win_err(e);
        return (e == ERROR_ACCESS_DENIED) ? 4 : 2;
    }
    // CERT_FIND_SHA1_HASH 接受 CRYPT_HASH_BLOB；blob 只借用 raw 的栈内存，不负责释放
    CRYPT_HASH_BLOB blob{};
    blob.cbData = 20;
    blob.pbData = raw;
    // 在存储中按 20 字节 SHA-1 指纹精确匹配；返回的上下文由 CertHandle 负责释放
    h.cert = CertFindCertificateInStore(h.store, X509_ASN_ENCODING | PKCS_7_ASN_ENCODING, 0,
                                        CERT_FIND_SHA1_HASH, &blob, nullptr);
    if (!h.cert) {
        err = "E_NOT_FOUND: certificate with thumbprint " + c.thumbprint + " not found in CurrentUser MY";
        return 1;
    }
    // 检查证书是否关联私钥引用；缺失时握手通常失败，这里只回传状态供调用方告警
    DWORD sz = 0;
    has_key = (CertGetCertificateContextProperty(h.cert, CERT_KEY_PROV_INFO_PROP_ID, nullptr, &sz) == TRUE && sz > 0);
    return 0;
}
// set_client_cert：调用 WinHttpSetOption 把证书上下文挂到会话或请求句柄；失败返回 false 并写 GetLastError。
static bool set_client_cert(HINTERNET h, PCCERT_CONTEXT cert, DWORD& err) {
    // 第四参数必须是 sizeof(CERT_CONTEXT)，第三参数传证书上下文指针而非指针的地址
    if (WinHttpSetOption(h, WINHTTP_OPTION_CLIENT_CERT_CONTEXT,
                         const_cast<CERT_CONTEXT*>(cert), sizeof(CERT_CONTEXT))) {
        err = 0;
        return true;
    }
    // 常见失败为 ERROR_WINHTTP_INVALID_OPTION(12018) 或句柄状态非法，由调用方决定回退或报错
    err = GetLastError();
    return false;
}
```

条件：见卡头前提；本段另需客户端测试证书已导入当前用户 `MY` 且含可访问私钥；`CertOpenStore` 被拒按 `E_PERM`，找不到证书按 `E_NOT_FOUND`，均不接触网络。
检测/噪声：打开当前用户证书存储与查找证书属于本机只读操作，不写证书库、不导入证书；证书上下文在进程退出或 `CertHandle` 析构时释放，不产生持久化。

### 7. 单次 mTLS POST 请求、状态码判读与响应读取

本段实现 `remote_of` 与 `run_round`：创建带 `WINHTTP_FLAG_SECURE` 的 POST 请求，在需要时对请求句柄补设客户端证书上下文，写入 JSON 请求头并调用 `WinHttpSendRequest` 触发 TLS 握手；将 `ERROR_WINHTTP_SECURE_FAILURE` 在发送、接收、读取三处都归为 `E_VERIFY` 并记 `mtls.handshake_failed`；对 200 响应以 4 KB 循环调用 `WinHttpReadData` 并校验 `{"ok":true}` 标记，限制响应总字节数。

```cpp
// mTLS双向证书通道.cpp 第 7/9 段：单次 mTLS POST 请求、状态码判读与响应读取
// remote_of：拼出 host:port 形式的 remote_addr 文本，不含 scheme、路径查询与凭据。
static std::string remote_of(const Cfg& c) { return c.host + ":" + std::to_string(c.port); }
// run_round：创建一个 HTTPS 请求并完成发送/接收/读取；返回 0 成功或 D02 退出码（1/2/3/4）。
// 失败分支：打开请求失败按 E_NET；证书选项失败 E_VERIFY；发送/接收/读取的 12175 归 E_VERIFY、12002 归 E_TIMEOUT；非 200 按状态码归类。
static int run_round(const Cfg& c, HINTERNET hSession, HINTERNET hConnect, PCCERT_CONTEXT cert,
                     bool per_request_cert, const std::string& thumb) {
    (void)hSession;  // 证书选项已在主流程尝试挂到会话句柄，本函数只在必要时对请求句柄补设
    const std::string remote = remote_of(c);
    DWORD t0 = GetTickCount();
    // 创建 HTTPS POST 请求对象；WINHTTP_FLAG_SECURE 启用 TLS，路径为本卡固定测试路径
    WinHttpHandle req(WinHttpOpenRequest(hConnect, L"POST", to_wide(kBeaconPath).c_str(), nullptr,
                                         WINHTTP_NO_REFERER, WINHTTP_DEFAULT_ACCEPT_TYPES, WINHTTP_FLAG_SECURE));
    if (!req.h) {
        DWORD e = GetLastError();
        const char* sc = short_for_winhttp(e);
        log_event(c, "ERROR", "request.open_failed", exit_of(sc), "WinHttpOpenRequest failed",
                  std::string(sc) + ": GetLastError=" + std::to_string(e), remote, -1,
                  static_cast<int>(GetTickCount() - t0));
        return exit_of(sc);
    }
    // 会话句柄设置失败时，在发送前把同一证书上下文设置到请求句柄，保证握手仍携带客户端证书
    if (per_request_cert) {
        DWORD opt_err = 0;
        if (!set_client_cert(req.h, cert, opt_err)) {
            log_event(c, "ERROR", "cert.option_failed", 3, "per-request client certificate option failed",
                      "E_VERIFY: WinHttpSetOption=" + std::to_string(opt_err), remote, -1,
                      static_cast<int>(GetTickCount() - t0));
            return 3;
        }
    }
    // 显式声明 JSON 请求体与 keep-alive；避免默认头缺失导致服务端或代理行为不确定
    const wchar_t* headers = L"Content-Type: application/json;charset=utf-8\r\n"
                             L"Accept: application/json\r\n"
                             L"Connection: keep-alive\r\n";
    WinHttpAddRequestHeaders(req.h, headers, -1L, WINHTTP_ADDREQ_FLAG_ADD | WINHTTP_ADDREQ_FLAG_REPLACE);
    // 发送固定测试体并触发 TCP/TLS 握手；Schannel 在此按已设置证书响应服务端 CertificateRequest
    DWORD body_len = static_cast<DWORD>(std::strlen(kRequestBody));
    if (!WinHttpSendRequest(req.h, WINHTTP_NO_ADDITIONAL_HEADERS, 0, (LPVOID)kRequestBody,
                            body_len, body_len, 0)) {
        DWORD e = GetLastError();
        const char* sc = short_for_winhttp(e);
        int code = exit_of(sc);
        // 12175 单独记握手失败事件，便于与普通连接失败区分；实际原因可能是被拒证书或服务端证书不受信
        bool secure_fail = (e == ERROR_WINHTTP_SECURE_FAILURE);
        const char* ev = secure_fail ? "mtls.handshake_failed" : "request.send_failed";
        std::string msg = secure_fail
            ? "WinHttpSendRequest failed: TLS handshake rejected or secure failure"
            : "WinHttpSendRequest failed";
        log_event(c, "ERROR", ev, code, msg,
                  std::string(sc) + ": GetLastError=" + std::to_string(e), remote, -1,
                  static_cast<int>(GetTickCount() - t0));
        return code;
    }
    // 接收响应头；服务端 TLS alert 也可能在这里以 12175 返回
    if (!WinHttpReceiveResponse(req.h, nullptr)) {
        DWORD e = GetLastError();
        const char* sc = short_for_winhttp(e);
        int code = exit_of(sc);
        bool secure_fail = (e == ERROR_WINHTTP_SECURE_FAILURE);
        const char* ev = secure_fail ? "mtls.handshake_failed" : "request.recv_failed";
        log_event(c, "ERROR", ev, code,
                  secure_fail ? "WinHttpReceiveResponse failed: TLS handshake rejected or secure failure"
                              : "WinHttpReceiveResponse failed",
                  std::string(sc) + ": GetLastError=" + std::to_string(e), remote, -1,
                  static_cast<int>(GetTickCount() - t0));
        return code;
    }
    // 查询 HTTP 状态码；状态行读取失败按 WinHTTP 错误归类
    DWORD status = 0, status_sz = sizeof(status);
    if (!WinHttpQueryHeaders(req.h, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                             WINHTTP_HEADER_NAME_BY_INDEX, &status, &status_sz,
                             WINHTTP_NO_HEADER_INDEX)) {
        DWORD e = GetLastError();
        const char* sc = short_for_winhttp(e);
        log_event(c, "ERROR", "http.status", exit_of(sc), "WinHttpQueryHeaders(status) failed",
                  std::string(sc) + ": GetLastError=" + std::to_string(e), remote, -1,
                  static_cast<int>(GetTickCount() - t0));
        return exit_of(sc);
    }
    // 非 200 响应按 D02 状态码映射：401/403 鉴权失败、404 未找到、413 帧超限、其余内部错误
    if (status != 200) {
        const char* sc = (status == 401 || status == 403) ? "E_AUTH" :
                         (status == 404) ? "E_NOT_FOUND" :
                         (status == 413) ? "E_FRAME" : "E_INTERNAL";
        log_event(c, "ERROR", "http.status", exit_of(sc),
                  "unexpected HTTP status: " + std::to_string(status),
                  std::string(sc) + ": status=" + std::to_string(status), remote, 0,
                  static_cast<int>(GetTickCount() - t0));
        return exit_of(sc);
    }
    // 200 响应循环读取：同步 WinHTTP 以 WinHttpReadData 返回 0 字节表示响应结束
    char buf[4096];
    std::string resp;
    for (;;) {
        DWORD got = 0;
        if (!WinHttpReadData(req.h, buf, sizeof(buf), &got)) {
            DWORD e = GetLastError();
            const char* sc = short_for_winhttp(e);
            // TLS 1.3 或半关闭情况下 alert 可能在读取阶段才暴露，同样按 12175 归类
            const char* ev = (e == ERROR_WINHTTP_SECURE_FAILURE) ? "mtls.handshake_failed" :
                             "response.read_failed";
            log_event(c, "ERROR", ev, exit_of(sc), "WinHttpReadData failed",
                      std::string(sc) + ": GetLastError=" + std::to_string(e), remote,
                      static_cast<int>(resp.size()), static_cast<int>(GetTickCount() - t0));
            return exit_of(sc);
        }
        // 读到 0 字节表示响应体结束
        if (got == 0) break;
        // 测试响应有大小上限，超限立即按 E_FRAME(3) 拒绝，不继续累积
        if (resp.size() + got > static_cast<size_t>(kMaxResponseBytes)) {
            log_event(c, "ERROR", "response.invalid", 3, "response exceeds maximum test size",
                      "E_FRAME: limit=" + std::to_string(kMaxResponseBytes), remote,
                      static_cast<int>(resp.size() + got), static_cast<int>(GetTickCount() - t0));
            return 3;
        }
        resp.append(buf, got);
    }
    // 校验响应包含最小确认标记 {"ok":true,...}；空响应或非预期内容归 E_VERIFY(3)
    if (resp.empty() || resp.find("\"ok\":true") == std::string::npos) {
        log_event(c, "ERROR", "response.invalid", 3, "unexpected response body from mTLS server",
                  "E_VERIFY: expected ok=true", remote, static_cast<int>(resp.size()),
                  static_cast<int>(GetTickCount() - t0));
        return 3;
    }
    // 成功路径：记录状态、响应字节数、耗时与测试指纹（不打印私钥或证书内容）
    log_event(c, "INFO", "channel.ok", 0, "mTLS request ok: status=200 thumbprint=" + thumb, "",
              remote, static_cast<int>(resp.size()), static_cast<int>(GetTickCount() - t0));
    return 0;
}
```

条件：见卡头前提；本段另需 `<C2_HOST>:<C2_PORT>` 上运行本卡 Go mTLS 服务端，客户端已设置证书上下文且服务端证书受客户端信任；全程只用 `POST /api/v1/beacon` 与固定测试体。
检测/噪声：首次 `WinHttpSendRequest` 触发 TCP 连接与 TLS 握手（含服务端 `CertificateRequest` 与客户端 `Certificate`），产生 Sysmon 3 网络连接与 Schannel 握手事件；服务端拒绝时客户端收到 TLS alert 并得到 12175。

### 8. 退避休眠与只读自检

本段提供重试节奏与只读自检：`sleep_stoppable` 以不超过 200 ms 的分片等待并响应 Ctrl+C，`backoff_ms` 返回 1/2/4/8/16 秒指数退避，`run_selftest` 只输出配置摘要与自检日志，**不打开证书存储、不创建 WinHTTP 会话、不发起网络连接**。

```cpp
// mTLS双向证书通道.cpp 第 8/9 段：退避休眠与只读自检
// sleep_stoppable：以 200ms 分片休眠，Ctrl+C 置 g_stop 后尽快返回，避免长退避阻塞退出。
static void sleep_stoppable(uint32_t ms) {
    uint32_t left = ms;
    while (left > 0 && !g_stop) {
        // 每片最多 200ms，兼顾响应速度与系统定时器精度
        uint32_t slice = left < 200 ? left : 200;
        Sleep(slice);
        left -= slice;
    }
}
// backoff_ms：连续失败次数（从 1 开始）映射为 1000/2000/4000/8000/16000 毫秒，封顶 16000。
static uint32_t backoff_ms(int fails) {
    if (fails <= 1) return 1000;
    if (fails == 2) return 2000;
    if (fails == 3) return 4000;
    if (fails == 4) return 8000;
    return 16000;
}
// run_selftest：只读核对合并后的配置并输出摘要；不打开证书库、不建连、不写文件，返回 0。
static int run_selftest(const Cfg& c) {
    // 自检日志只含非敏感配置与占位指纹，不读取证书私钥
    log_event(c, "INFO", "selftest.begin", 0, "read-only config check; cert_store=0 network=0");
    std::string summary = "selftest ok: host=" + c.host + " port=" + std::to_string(c.port) +
                          " thumbprint=" + c.thumbprint + " log_level=" + c.log_level +
                          " max_rounds=" + std::to_string(c.max_rounds) +
                          " cert_store=0 network=0";
    log_event(c, "INFO", "selftest.ok", 0, summary);
    // stdout 摘要便于人工直接核对，不输出任何密钥或证书内容
    std::printf("%s\n", summary.c_str());
    return 0;
}
```

条件：见卡头前提；本段仅做内存计算、休眠与日志输出；`--selftest` 路径不访问当前用户证书存储、不创建 WinHTTP 句柄、不发起连接。
检测/噪声：无独立可观测网络行为；`selftest.begin`/`selftest.ok` 为程序自产日志；退避期间仅线程休眠，不产生系统网络连接。

### 9. 主流程、失败计数与句柄清理

本段实现 `main`：完成配置合并与日志级别设置，按需进入自检；正常路径依次打开 `CurrentUser\MY` 证书存储、查找证书、创建 WinHTTP 会话并尝试在会话句柄设置 `WINHTTP_OPTION_CLIENT_CERT_CONTEXT`，失败时回退请求句柄设置；连接对象创建后循环发起请求，成功计数，连续失败按指数退避并最终以最后退出码退出。`CertHandle`、`session`、`conn` 的声明顺序保证析构时先关连接与会话，最后释放证书上下文与证书库。

```cpp
// mTLS双向证书通道.cpp 第 9/9 段：主流程、失败计数与句柄清理
// main：程序入口；先注册控制台处理器并合并配置，再按自检或正常流程运行。
// 失败分支：配置错误直接返回对应退出码；证书查找失败/会话创建失败/连续 5 次网络或 TLS 失败按最后一次短码退出。
int main(int argc, char** argv) {
    // 捕获 Ctrl+C/Ctrl+Break，置 g_stop 让退避与循环尽快收尾
    SetConsoleCtrlHandler(ctrl_handler, TRUE);
    Cfg c;
    std::string err;
    // 配置合并失败时使用默认日志阈值写 fatal，并按解析阶段返回码退出
    int rc = resolve_cfg(argc, argv, c, err);
    if (rc != 0) {
        log_event(c, "ERROR", "fatal", rc, "configuration rejected", err);
        return rc;
    }
    // 配置校验通过后设置全局日志阈值；非法枚举已被 resolve_cfg 拦截，这里仅作防御
    int lv = level_of(c.log_level.c_str());
    if (lv < 0) lv = 1;
    g_log_level = lv;
    // 记录合并摘要，不打印配置全文与任何敏感材料
    log_event(c, "INFO", "config.loaded", 0,
              "config loaded: host=" + c.host + " port=" + std::to_string(c.port) +
              " log_level=" + c.log_level);
    // 只读自检路径不打开证书库、不建连
    if (c.selftest) return run_selftest(c);
    const std::string remote = remote_of(c);
    // 证书句柄先声明：其析构晚于 session/conn，保证证书上下文在句柄关闭前一直有效
    CertHandle cert;
    bool has_key = false;
    rc = open_client_cert(c, cert, err, has_key);
    if (rc != 0) {
        log_event(c, "ERROR", "fatal", rc, "client certificate lookup failed", err, remote);
        return rc;
    }
    log_event(c, "INFO", "cert.selected", 0,
              "client certificate selected from CurrentUser MY: thumbprint=" + c.thumbprint);
    // 私钥引用缺失不立即失败，但提示握手很可能失败，便于排查导入步骤
    if (!has_key) {
        log_event(c, "WARN", "cert.no_private_key", 3,
                  "selected certificate has no private key reference in MY",
                  "E_VERIFY: CERT_KEY_PROV_INFO missing", remote);
    }
    // 创建 WinHTTP 会话（NO_PROXY 直连回环），并设置 DNS/连接/发送/接收超时
    WinHttpHandle session(WinHttpOpen(L"CSKF-Lab-mTLS/1.0", WINHTTP_ACCESS_TYPE_NO_PROXY,
                                      WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0));
    if (!session.h) {
        log_event(c, "ERROR", "fatal", 2, "WinHttpOpen failed", "E_NET", remote);
        return 2;
    }
    if (!WinHttpSetTimeouts(session.h, 5000, 5000, 5000, 15000)) {
        log_event(c, "ERROR", "fatal", 2, "WinHttpSetTimeouts failed", "E_NET", remote);
        return 2;
    }
    // 优先按清单行在会话句柄设置 WINHTTP_OPTION_CLIENT_CERT_CONTEXT；失败则在每个请求句柄补设
    bool per_request_cert = false;
    DWORD opt_err = 0;
    if (!set_client_cert(session.h, cert.cert, opt_err)) {
        per_request_cert = true;
        log_event(c, "WARN", "cert.option_session_failed", 0,
                  "session-level client cert option failed; falling back to request handle",
                  "E_VERIFY: WinHttpSetOption=" + std::to_string(opt_err), remote);
    }
    // 连接对象只保存目标主机与端口，真实 TCP/TLS 握手推迟到首个 WinHttpSendRequest
    WinHttpHandle conn(WinHttpConnect(session.h, to_wide(c.host).c_str(), c.port, 0));
    if (!conn.h) {
        DWORD e = GetLastError();
        const char* sc = short_for_winhttp(e);
        int code = exit_of(sc);
        log_event(c, "ERROR", "fatal", code, "WinHttpConnect failed",
                  std::string(sc) + ": GetLastError=" + std::to_string(e), remote);
        return code;
    }
    // rounds 只统计成功轮数；fails 统计连续失败并在成功时清零
    int rounds = 0, fails = 0, last_code = 0;
    while (!g_stop && rounds < c.max_rounds) {
        last_code = run_round(c, session.h, conn.h, cert.cert, per_request_cert, c.thumbprint);
        if (last_code == 0) {
            ++rounds;
            fails = 0;
            // 达到轮数上限即退出；否则短暂停顿后继续下一轮测试
            if (rounds >= c.max_rounds) break;
            sleep_stoppable(1000);
            continue;
        }
        // 1(E_ARG/E_NOT_FOUND) 与 4(E_AUTH/E_PERM) 属明确拒绝，不重试直接退出
        if (last_code == 1 || last_code == 4) {
            log_event(c, "ERROR", "fatal", last_code, "non-retryable channel error", "aborting", remote);
            return last_code;
        }
        // 2(E_NET/E_TIMEOUT) 与 3(E_VERIFY) 计入连续失败并按指数退避
        ++fails;
        if (fails >= kMaxFailures) {
            log_event(c, "ERROR", "fatal", last_code,
                      "consecutive failures reached limit: attempts=" + std::to_string(fails),
                      "stopping after backoff", remote);
            return last_code;
        }
        uint32_t delay = backoff_ms(fails);
        log_event(c, "WARN", "retry.backoff", last_code, "failure counted; backing off",
                  "attempt=" + std::to_string(fails) + " delay_ms=" + std::to_string(delay), remote);
        // 可被 Ctrl+C 打断的退避休眠
        sleep_stoppable(delay);
    }
    // 正常停止（达到轮数或被 Ctrl+C 中断）记 channel.stop 并退出 0
    log_event(c, "INFO", "channel.stop", 0,
              "client stopped cleanly: rounds=" + std::to_string(rounds));
    return 0;
}
```

条件：见卡头前提；`--max-rounds` 默认 1，连续失败上限固定为 5；退出时所有 WinHTTP 句柄与证书上下文按 RAII 释放，异常分支不留下网络连接或证书库句柄。
检测/噪声：成功路径产生一次或多次到 `<C2_HOST>:<C2_PORT>` 的 TCP/TLS 连接与握手；失败路径在每次重试间隔按 1s/2s/4s/8s/16s 退避，产生新的连接尝试与 TLS ClientHello；服务端拒绝时客户端每次收到 TLS alert 并记 `mtls.handshake_failed`，属于预期检测观测。

### 10. Go 服务端包声明、默认值、配置结构与日志基础

本段给出 `mTLS双向证书通道.go` 的包声明、标准库依赖、隔离靶场默认值、配置结构 `Config`、受控错误类型 `cardError` 与服务端 JSON Lines 日志。日志写 `stderr`，组件名固定 `mtls-server`；`VerifyPeerCertificate` 会并发执行，因此日志函数用互斥锁保证单行完整。

```go
// mTLS双向证书通道.go 第 1/6 段：包声明、默认值、配置结构与日志基础
// mTLS 双向证书 C2 通道服务端（R-C2X-58）—— 仅用于已授权隔离靶场。
// 调用链：tls.LoadX509KeyPair(<SERVER_CERT>, <SERVER_KEY>) -> ClientCAs 加载测试 CA
//        -> tls.Config{ClientAuth: tls.RequireAndVerifyClientCert} -> VerifyPeerCertificate
//        按 <CLIENT_CERT_THUMBPRINT> 白名单比对 -> VerifiedChains[0][0].Subject.CommonName 作会话标识。
// 配置：命令行 > CSKF_* 环境变量 > JSON 文件 > 默认值（D02 第 3 节）；日志：stderr JSON Lines。
// 边界：仅校验客户端证书并返回固定测试 JSON，不执行命令、不写文件、不提供任务队列。
package main

import (
	"bytes"
	"context"
	"crypto/sha1"
	"crypto/sha256"
	"crypto/subtle"
	"crypto/tls"
	"crypto/x509"
	"encoding/hex"
	"encoding/json"
	"encoding/pem"
	"errors"
	"flag"
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"os"
	"os/signal"
	"regexp"
	"strconv"
	"strings"
	"sync"
	"syscall"
	"time"
	"unicode/utf8"
)

// 默认值均为隔离靶场回环占位；构建期可用 -ldflags "-X main.defaultHost=..." 覆盖为测试值。
var (
	defaultHost       = "127.0.0.1"
	defaultPort       = 8443
	defaultTLSCA      = "./certs/ca.crt"
	defaultServerCert = "./certs/server.crt"
	defaultServerKey  = "./certs/server.key"
	defaultCAName     = "cskf-lab-ca"
	defaultThumbprint = "0000000000000000000000000000000000000000"
	defaultLogLevel   = "INFO"
)

const (
	defaultConfigPath = "./cskf.json" // 默认 JSON 配置入口，可被 --config/CSKF_CONFIG 覆盖
	beaconPath        = "/api/v1/beacon" // 本卡最小通道存活测试路径，不是生产 API
	maxBodyBytes      = 4096             // 请求体上限，只接受小型测试 JSON
	maxConfigBytes    = 1048576          // 配置文件 1 MiB 上限（D02）
)

// Config：四层配置合并后的服务端配置；ConfigPath 记录入口，Explicit 标记是否显式指定。
type Config struct {
	Host       string // 监听与客户端连接地址（仅回环或隔离靶场）
	Port       uint16 // 监听端口 1–65535
	TLSCA      string // 测试 CA PEM 路径，用于 ClientCAs
	ServerCert string // 测试服务端证书 PEM 路径
	ServerKey  string // 测试服务端私钥 PEM 路径（只读入内存，不写日志）
	CAName     string // 测试 CA 的 Subject CN，用于核对 CA 与客户端证书签发者
	Thumbprint string // 规范化后的 40 位小写 SHA-1 客户端证书指纹白名单
	LogLevel   string // DEBUG/INFO/WARN/ERROR
	ConfigPath string // JSON 配置入口路径
	Explicit   bool   // 配置文件路径来自 --config 或 CSKF_CONFIG
	Selftest   bool   // 只读自检：校验配置与 TLS 材料，不监听端口
}

// cardError：携带 D02 退出码分类（0–4）与错误短码的受控错误，由 main 统一记 fatal 并退出。
type cardError struct {
	code   int
	short  string
	detail string
}

// Error：按「短码: 说明」格式输出，用于日志 err 字段与诊断；不包含私钥或证书内容。
func (e *cardError) Error() string { return e.short + ": " + e.detail }

// newErr：构造受控错误，统一保证 code 与短码分类一致。
func newErr(code int, short, detail string) *cardError {
	return &cardError{code: code, short: short, detail: detail}
}

var (
	logMu    sync.Mutex // 保护 stderr 单行写入，防止并发握手日志交错
	logLevel = 1        // 0=DEBUG,1=INFO,2=WARN,3=ERROR；配置合并后更新
)

var (
	sidRe    = regexp.MustCompile(`^[0-9a-f]{16}$`)     // D02 session_id 格式
	caNameRe = regexp.MustCompile(`^[A-Za-z0-9._-]{1,64}$`) // <CA_NAME> 格式
)

// levelOf：把日志级别名映射为 0..3 阈值；非法枚举返回 -1，由配置校验按 E_ARG 拒绝。
func levelOf(s string) int {
	switch s {
	case "DEBUG":
		return 0
	case "INFO":
		return 1
	case "WARN":
		return 2
	case "ERROR":
		return 3
	}
	return -1
}

// jstr：用 encoding/json 转义字符串并去掉外层引号，保证日志每行是合法 JSON。
func jstr(s string) string {
	b, err := json.Marshal(s)
	if err != nil || len(b) < 2 {
		return ""
	}
	return string(b[1 : len(b)-1])
}

// truncateBytes：按字节上限截断日志文本；仅用于 ASCII 错误文本或测试标识，避免日志膨胀。
func truncateBytes(s string, n int) string {
	if len(s) <= n {
		return s
	}
	return s[:n]
}

// sidFromCN：仅当 CN 为 16 位小写十六进制时把它作为 D02 session_id 写入日志，否则返回空串。
func sidFromCN(cn string) string {
	if sidRe.MatchString(cn) {
		return cn
	}
	return ""
}

// logEvent：按 D02 第 4 节向 stderr 写一行 JSON Lines；低于 logLevel 的事件直接丢弃。
// 固定字段 ts/level/component/event/session_id/task_id/rc/msg 必出；可选字段不适用时省略。
func logEvent(lvl, ev, sid, tid string, rc int, msg, errStr, remote string, nbytes, dur int) {
	// 先做级别过滤，非法级别名也不输出
	lv := levelOf(lvl)
	if lv < 0 || lv < logLevel {
		return
	}
	// 固定字段按 D02 4.1 拼装；component 固定 mtls-server
	l := fmt.Sprintf(`{"ts":"%s","level":"%s","component":"mtls-server","event":"%s","session_id":"%s","task_id":"%s","rc":%d,"msg":"%s"`,
		time.Now().UTC().Format("2006-01-02T15:04:05.000Z"), lvl, ev, jstr(sid), jstr(tid), rc,
		jstr(truncateBytes(msg, 256)))
	// 可选 err 仅在非空时输出，截断到 256 字节
	if errStr != "" {
		l += `,"err":"` + jstr(truncateBytes(errStr, 256)) + `"`
	}
	// 可选 remote_addr 只写 IP:端口，不写 URL 或凭据
	if remote != "" {
		l += `,"remote_addr":"` + jstr(remote) + `"`
	}
	// 可选 bytes 只在非负时输出
	if nbytes >= 0 {
		l += `,"bytes":` + strconv.Itoa(nbytes)
	}
	// 可选 duration_ms 只在非负时输出
	if dur >= 0 {
		l += `,"duration_ms":` + strconv.Itoa(dur)
	}
	// 加锁整行写出，避免多个握手 goroutine 把两行日志交错
	logMu.Lock()
	_, _ = io.WriteString(os.Stderr, l+"}\n")
	logMu.Unlock()
}
```

条件：见卡头前提；本段另需 Go 1.21+ 标准库，不依赖第三方模块；服务端日志写 `stderr`，不输出私钥、证书 PEM 与真实凭据。
检测/噪声：无独立行为，随主流程（配置合并、TLS 初始化和握手处理）触发；日志是本程序自产记录，不是系统遥测。

### 11. Go 服务端严格 JSON 配置读取

本段实现 `loadJSON` 与 `classifyReadErr`：读取不超过 1 MiB、无 BOM、合法 UTF-8 的配置文件，使用 `json.Decoder` 逐键读取并拒绝重复键、顶层非对象与尾随内容；字符串与数字以 `isStr` 标记以便上层做类型校验。读取失败按缺失（`E_ARG`）、拒绝访问（`E_PERM`）与其他 IO 错误（`E_INTERNAL`）分类。

```go
// mTLS双向证书通道.go 第 2/6 段：JSON 配置读取与严格语法校验
// cfgVal：保存 JSON 顶层值的文本与类型标记；isStr 区分字符串与数字/布尔等非字符串。
type cfgVal struct {
	raw   string
	isStr bool
}

// classifyReadErr：把文件读取错误归类为 D02 短码与退出码：权限拒绝 E_PERM(4)、不存在 E_ARG(1)、其余 E_INTERNAL(2)。
func classifyReadErr(path string, err error) *cardError {
	// 权限不足与显式路径缺失需要区分，便于定位测试证书/配置文件权限
	if errors.Is(err, os.ErrPermission) {
		return newErr(4, "E_PERM", "read denied: "+truncateBytes(path, 160))
	}
	if errors.Is(err, os.ErrNotExist) {
		return newErr(1, "E_ARG", "file not found: "+truncateBytes(path, 160))
	}
	return newErr(2, "E_INTERNAL", "read failed: "+truncateBytes(err.Error(), 160))
}

// loadJSON：读取并严格校验 JSON 配置文件；返回顶层键值表或受控错误。
// 失败分支：大小/BOM/UTF-8/语法/重复键/顶层非对象/尾随内容归 E_JSON(3)，文件读取错误由 classifyReadErr 归类。
func loadJSON(path string) (map[string]cfgVal, *cardError) {
	// 读取全文后先做大小、BOM 与 UTF-8 校验，再交给 JSON 解码器
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, classifyReadErr(path, err)
	}
	if len(data) > maxConfigBytes {
		return nil, newErr(3, "E_JSON", "config exceeds 1 MiB")
	}
	if bytes.HasPrefix(data, []byte{0xEF, 0xBB, 0xBF}) {
		return nil, newErr(3, "E_JSON", "UTF-8 BOM not allowed")
	}
	if !utf8.Valid(data) {
		return nil, newErr(3, "E_JSON", "invalid UTF-8")
	}
	// 使用 Decoder 保留数字原文，后续按字段类型显式解析
	dec := json.NewDecoder(bytes.NewReader(data))
	dec.UseNumber()
	tok, err := dec.Token()
	if err != nil {
		return nil, newErr(3, "E_JSON", "invalid JSON: "+truncateBytes(err.Error(), 160))
	}
	// 顶层必须是对象起始花括号
	if d, ok := tok.(json.Delim); !ok || d != '{' {
		return nil, newErr(3, "E_JSON", "top-level object required")
	}
	out := map[string]cfgVal{}
	for dec.More() {
		// 逐键读取键名并检测重复键
		kt, err := dec.Token()
		key, ok := kt.(string)
		if err != nil || !ok {
			return nil, newErr(3, "E_JSON", "invalid object key")
		}
		if _, dup := out[key]; dup {
			return nil, newErr(3, "E_JSON", "duplicate key "+truncateBytes(key, 64))
		}
		// 以 RawMessage 保留值原文，区分 JSON 字符串与非字符串值
		var raw json.RawMessage
		if err := dec.Decode(&raw); err != nil {
			return nil, newErr(3, "E_JSON", "malformed value for "+truncateBytes(key, 64))
		}
		trimmed := bytes.TrimSpace(raw)
		if len(trimmed) > 0 && trimmed[0] == '"' {
			var s string
			if err := json.Unmarshal(trimmed, &s); err != nil {
				return nil, newErr(3, "E_JSON", "malformed string for "+truncateBytes(key, 64))
			}
			out[key] = cfgVal{raw: s, isStr: true}
		} else {
			out[key] = cfgVal{raw: strings.TrimSpace(string(trimmed)), isStr: false}
		}
	}
	// 消费对象闭合花括号，并确认之后没有尾随 token
	tok, err = dec.Token()
	if err != nil {
		return nil, newErr(3, "E_JSON", "malformed closing brace")
	}
	if d, ok := tok.(json.Delim); !ok || d != '}' {
		return nil, newErr(3, "E_JSON", "malformed closing brace")
	}
	if _, err := dec.Token(); err != io.EOF {
		return nil, newErr(3, "E_JSON", "trailing content")
	}
	return out, nil
}
```

条件：见卡头前提；本段只读取本机配置文件并做内存解析，不执行其中内容；超过 1 MiB、含 BOM 或非法 UTF-8 时拒绝并返回退出码 3。
检测/噪声：读取 `cskf.json` 属普通文件访问；解析阶段不发起网络连接、不读证书库，Sysmon 11 仅在文件创建/写入时留记录。

### 12. Go 服务端命令行解析、四层配置合并与格式校验

本段实现 `resolveConfig`：命令行标志经 `flag.NewFlagSet` 解析后转成与 JSON 字段同名的小写下划线键（`--client-cert-thumbprint` 对应 `client_cert_thumbprint`），再按 `命令行 > CSKF_* 环境变量 > JSON 字段 > 默认值` 合并；字段类型不符归 `E_VERIFY`，格式或范围非法归 `E_ARG`。同时提供 `validHost`、`validPath` 与 `normalizeThumbprint` 三个格式校验辅助。

```go
// mTLS双向证书通道.go 第 3/6 段：命令行解析、四层配置合并与格式校验
// validHost：校验 host 字符类与边界，允许回环 IPv4、IPv6 冒号与域名标签。
func validHost(h string) bool {
	if len(h) < 1 || len(h) > 253 {
		return false
	}
	// 只允许字母数字、点、连字符与 IPv6 冒号，拒绝 scheme、端口、路径与空格
	for i := 0; i < len(h); i++ {
		c := h[i]
		if !((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') ||
			c == '.' || c == '-' || c == ':') {
			return false
		}
	}
	// 首尾不能是分隔符，且不允许连续点形成空标签
	if h[0] == '.' || h[len(h)-1] == '.' || h[0] == '-' || h[len(h)-1] == '-' ||
		h[0] == ':' || h[len(h)-1] == ':' {
		return false
	}
	return !strings.Contains(h, "..")
}

// validPath：D02 path 约束为 1–260 字符的非空字符串。
func validPath(p string) bool { return p != "" && len(p) <= 260 }

// normalizeThumbprint：去掉空格、冒号、短横线并转小写；仅接受 40 位十六进制，非法返回 false。
func normalizeThumbprint(in string) (string, bool) {
	var b strings.Builder
	for i := 0; i < len(in); i++ {
		c := in[i]
		// 允许 Windows 证书界面常见的分组字符，统一剥离
		if c == ' ' || c == '\t' || c == '\r' || c == '\n' || c == ':' || c == '-' {
			continue
		}
		// 其余字符必须是十六进制数字
		if !((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F')) {
			return "", false
		}
		b.WriteByte(c)
	}
	out := strings.ToLower(b.String())
	if len(out) != 40 {
		return "", false
	}
	return out, true
}

// resolveConfig：解析命令行并完成四层配置合并与校验；返回最终 Config 或受控错误。
// 失败分支：未知参数/缺值/格式范围错误 E_ARG(1)，显式配置文件缺失 E_ARG(1)，JSON/类型错误 E_VERIFY/E_JSON(3)，读取被拒 E_PERM(4)。
func resolveConfig() (Config, *cardError) {
	c := Config{
		Host: defaultHost, Port: uint16(defaultPort), TLSCA: defaultTLSCA,
		ServerCert: defaultServerCert, ServerKey: defaultServerKey, CAName: defaultCAName,
		Thumbprint: defaultThumbprint, LogLevel: defaultLogLevel, ConfigPath: defaultConfigPath,
	}
	// 使用独立 FlagSet，避免全局 flag 污染；错误输出丢弃，由结构化日志统一报告
	fs := flag.NewFlagSet("mtls-server", flag.ContinueOnError)
	fs.SetOutput(io.Discard)
	fs.String("c2-host", "", "")
	fs.Int("c2-port", -1, "")
	fs.String("tls-ca", "", "")
	fs.String("server-cert", "", "")
	fs.String("server-key", "", "")
	fs.String("ca-name", "", "")
	fs.String("client-cert-thumbprint", "", "")
	fs.String("log-level", "", "")
	fs.String("config", "", "")
	selftest := fs.Bool("selftest", false, "")
	help := fs.Bool("help", false, "")
	if err := fs.Parse(os.Args[1:]); err != nil || fs.NArg() > 0 {
		return c, newErr(1, "E_ARG", "bad command line or unknown flag")
	}
	if *help {
		fmt.Print(usageText())
		os.Exit(0)
	}
	// 只收集用户在命令行显式给出的标志，未给出的不覆盖环境/JSON/默认值
	cli := map[string]string{}
	fs.Visit(func(f *flag.Flag) {
		key := strings.ReplaceAll(f.Name, "-", "_")
		cli[key] = f.Value.String()
	})
	// 配置路径优先级：--config > CSKF_CONFIG > 默认；显式路径缺失按 E_ARG 退出
	if v, ok := cli["config"]; ok {
		c.ConfigPath, c.Explicit = v, true
	} else if e := os.Getenv("CSKF_CONFIG"); e != "" {
		c.ConfigPath, c.Explicit = e, true
	}
	js := map[string]cfgVal{}
	if c.Explicit {
		m, cerr := loadJSON(c.ConfigPath)
		if cerr != nil {
			return c, cerr
		}
		js = m
	} else if _, err := os.Stat(c.ConfigPath); err == nil {
		m, cerr := loadJSON(c.ConfigPath)
		if cerr != nil {
			return c, cerr
		}
		js = m
	} else if !errors.Is(err, os.ErrNotExist) {
		return c, classifyReadErr(c.ConfigPath, err)
	}
	c.Selftest = *selftest
	// getText：按优先级取字符串；JSON 值非字符串归 E_VERIFY(3)
	getText := func(key, env, def string) (string, *cardError) {
		if v, ok := cli[key]; ok {
			return v, nil
		}
		if e := os.Getenv(env); e != "" {
			return e, nil
		}
		if v, ok := js[key]; ok {
			if !v.isStr {
				return "", newErr(3, "E_VERIFY", key+" must be a string")
			}
			return v.raw, nil
		}
		return def, nil
	}
	// getUint：按优先级取十进制无符号整数；JSON 字符串或解析失败归 E_VERIFY(3)
	getUint := func(key, env string, def uint64) (uint64, *cardError) {
		raw := strconv.FormatUint(def, 10)
		if v, ok := cli[key]; ok {
			raw = v
		} else if e := os.Getenv(env); e != "" {
			raw = e
		} else if v, ok := js[key]; ok {
			if v.isStr {
				return 0, newErr(3, "E_VERIFY", key+" must be a number")
			}
			raw = v.raw
		}
		n, err := strconv.ParseUint(raw, 10, 64)
		if err != nil {
			return 0, newErr(3, "E_VERIFY", "invalid integer "+key)
		}
		return n, nil
	}
	// 逐项合并文本与数值字段，任一步失败直接返回受控错误
	var cerr *cardError
	if c.Host, cerr = getText("c2_host", "CSKF_C2_HOST", defaultHost); cerr != nil {
		return c, cerr
	}
	if c.TLSCA, cerr = getText("tls_ca", "CSKF_TLS_CA", defaultTLSCA); cerr != nil {
		return c, cerr
	}
	if c.ServerCert, cerr = getText("server_cert", "CSKF_SERVER_CERT", defaultServerCert); cerr != nil {
		return c, cerr
	}
	if c.ServerKey, cerr = getText("server_key", "CSKF_SERVER_KEY", defaultServerKey); cerr != nil {
		return c, cerr
	}
	if c.CAName, cerr = getText("ca_name", "CSKF_CA_NAME", defaultCAName); cerr != nil {
		return c, cerr
	}
	if c.Thumbprint, cerr = getText("client_cert_thumbprint", "CSKF_CLIENT_CERT_THUMBPRINT", defaultThumbprint); cerr != nil {
		return c, cerr
	}
	if c.LogLevel, cerr = getText("log_level", "CSKF_LOG_LEVEL", defaultLogLevel); cerr != nil {
		return c, cerr
	}
	port, cerr := getUint("c2_port", "CSKF_C2_PORT", uint64(defaultPort))
	if cerr != nil {
		return c, cerr
	}
	// 合并后统一做范围、枚举与格式校验，非法值不进入证书或网络调用
	if !validHost(c.Host) {
		return c, newErr(1, "E_ARG", "c2_host format invalid")
	}
	if port < 1 || port > 65535 {
		return c, newErr(1, "E_ARG", "c2_port out of range 1..65535")
	}
	c.Port = uint16(port)
	nt, ok := normalizeThumbprint(c.Thumbprint)
	if !ok {
		return c, newErr(1, "E_ARG", "client_cert_thumbprint must be 40 hex characters")
	}
	c.Thumbprint = nt
	if !caNameRe.MatchString(c.CAName) {
		return c, newErr(1, "E_ARG", "ca_name format invalid")
	}
	if !validPath(c.TLSCA) || !validPath(c.ServerCert) || !validPath(c.ServerKey) || !validPath(c.ConfigPath) {
		return c, newErr(1, "E_ARG", "TLS or config path empty or exceeds 260 chars")
	}
	if levelOf(c.LogLevel) < 0 {
		return c, newErr(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR")
	}
	return c, nil
}
```

条件：见卡头前提；本段只读写参数、环境变量与可选 JSON 文件，不监听端口、不读取证书文件；`--help` 打印用法后退出 0。
检测/噪声：无独立网络或系统改动；环境变量仅在当前进程读取，不写用户级或系统级环境。

### 13. Go 服务端 TLS 材料读取、测试 CA 核对与 mTLS 配置构造

本段实现 `readMaterial` 与 `buildTLSConfig`：读取并解析测试服务端证书/私钥（`tls.X509KeyPair`，与清单行 `tls.LoadX509KeyPair` 等价），读取测试 CA PEM 并把 Subject CN 与 `<CA_NAME>` 核对后加入 `ClientCAs`；构造 `tls.Config`，固定 TLS 1.2、设置 `ClientAuth: tls.RequireAndVerifyClientCert`、禁用会话恢复，并在 `VerifyPeerCertificate` 中完成签发者 CN、SHA-1 指纹白名单与空 CN 检查，日志记录 `client.verify_ok` / `client.verify_failed`。

```go
// mTLS双向证书通道.go 第 4/6 段：TLS 材料读取、测试 CA 核对与 mTLS 配置构造
// readMaterial：读取测试证书/私钥/CA 文件并分类错误；只读入内存，不把内容写日志。
func readMaterial(path string) ([]byte, *cardError) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, classifyReadErr(path, err)
	}
	return data, nil
}

// buildTLSConfig：加载服务端密钥对与测试 CA，构造要求并验证客户端证书的 tls.Config。
// 返回最终配置、服务端叶证书 CN（仅用于日志/自检摘要）或受控错误；任何校验失败按 E_VERIFY(3) 或文件分类退出。
func buildTLSConfig(cfg Config) (*tls.Config, string, *cardError) {
	// 依次读取服务端证书与私钥；文件缺失/无权限按 classifyReadErr 分类
	certPEM, cerr := readMaterial(cfg.ServerCert)
	if cerr != nil {
		return nil, "", cerr
	}
	keyPEM, cerr := readMaterial(cfg.ServerKey)
	if cerr != nil {
		return nil, "", cerr
	}
	// 等价于 tls.LoadX509KeyPair：解析 PEM 证书/私钥并验证二者公钥匹配
	cert, err := tls.X509KeyPair(certPEM, keyPEM)
	if err != nil {
		return nil, "", newErr(3, "E_VERIFY", "server key pair invalid: "+truncateBytes(err.Error(), 160))
	}
	// 读取测试 CA PEM，供服务端验证客户端证书链
	caPEM, cerr := readMaterial(cfg.TLSCA)
	if cerr != nil {
		return nil, "", cerr
	}
	// 解析 CA 证书并核对 Subject CN 与 <CA_NAME>，避免误用其他 CA 文件
	block, _ := pem.Decode(caPEM)
	if block == nil || block.Type != "CERTIFICATE" {
		return nil, "", newErr(3, "E_VERIFY", "CA PEM decode failed")
	}
	caCert, err := x509.ParseCertificate(block.Bytes)
	if err != nil {
		return nil, "", newErr(3, "E_VERIFY", "CA certificate parse failed")
	}
	if caCert.Subject.CommonName != cfg.CAName {
		return nil, "", newErr(3, "E_VERIFY",
			fmt.Sprintf("ca_name %q does not match CA subject CN %q", cfg.CAName, caCert.Subject.CommonName))
	}
	// ClientCAs 只信任该测试 CA；AppendCertsFromPEM 加载 PEM 中的证书块
	pool := x509.NewCertPool()
	if !pool.AppendCertsFromPEM(caPEM) {
		return nil, "", newErr(3, "E_VERIFY", "CA PEM not loadable into cert pool")
	}
	// 读取服务端叶证书 CN 供日志与自检摘要；解析失败时留空，不阻塞主流程
	serverCN := ""
	if len(cert.Certificate) > 0 {
		if leaf, err := x509.ParseCertificate(cert.Certificate[0]); err == nil {
			serverCN = leaf.Subject.CommonName
		}
	}
	logEvent("INFO", "ca.loaded", "", "", 0,
		fmt.Sprintf("test CA loaded: subject_cn=%s cert_chain_len=%d", caCert.Subject.CommonName, len(cert.Certificate)),
		"", "", -1, -1)
	tlsCfg := &tls.Config{
		MinVersion:             tls.VersionTLS12,
		MaxVersion:             tls.VersionTLS12, // 固定 TLS 1.2 便于靶场在握手明文中观察客户端 Certificate
		Certificates:           []tls.Certificate{cert},
		ClientAuth:             tls.RequireAndVerifyClientCert, // 强制要求并验证客户端证书链
		ClientCAs:              pool,
		SessionTicketsDisabled: true, // 禁用会话恢复，保证每次握手都执行 VerifyPeerCertificate
		VerifyPeerCertificate: func(rawCerts [][]byte, verifiedChains [][]*x509.Certificate) error {
			// 正常链校验已由 crypto/tls 按 ClientCAs 完成；这里只补充白名单、签发者 CN 与 CN 非空检查
			if len(verifiedChains) == 0 || len(verifiedChains[0]) == 0 {
				logEvent("WARN", "client.verify_failed", "", "", 3,
					"no verified client certificate chain", "E_VERIFY: empty VerifiedChains", "", -1, -1)
				return errors.New("no verified client certificate chain")
			}
			leaf := verifiedChains[0][0]
			cn := leaf.Subject.CommonName
			sid := sidFromCN(cn)
			if cn == "" {
				logEvent("WARN", "client.verify_failed", "", "", 3,
					"client certificate common name empty", "E_VERIFY: empty CN", "", -1, -1)
				return errors.New("client certificate common name empty")
			}
			// 核对签发者 CN 与 <CA_NAME> 一致，确认证书来自本次测试 CA
			if leaf.Issuer.CommonName != cfg.CAName {
				logEvent("WARN", "client.verify_failed", sid, "", 3,
					"client certificate issuer CN mismatch: got="+truncateBytes(leaf.Issuer.CommonName, 64),
					"E_VERIFY: issuer CN != ca_name", "", -1, -1)
				return fmt.Errorf("issuer CN %q != %q", leaf.Issuer.CommonName, cfg.CAName)
			}
			// SHA-1 指纹与 Windows 证书 Thumbprint 及 CERT_FIND_SHA1_HASH 一致，仅作靶场白名单
			sum := sha1.Sum(leaf.Raw)
			fp := hex.EncodeToString(sum[:])
			if subtle.ConstantTimeCompare([]byte(fp), []byte(cfg.Thumbprint)) != 1 {
				logEvent("WARN", "client.verify_failed", sid, "", 3,
					"client certificate thumbprint not in whitelist: sha1="+fp,
					"E_VERIFY: sha1 not in whitelist", "", -1, -1)
				return errors.New("client certificate thumbprint not in whitelist")
			}
			// 校验通过：记录 CN 与指纹，握手继续
			logEvent("INFO", "client.verify_ok", sid, "", 0,
				"client certificate verified: cn="+truncateBytes(cn, 64)+" sha1="+fp, "", "", -1, -1)
			return nil
		},
	}
	return tlsCfg, serverCN, nil
}
```

条件：见卡头前提；`--selftest` 也会调用本段只读校验测试服务端证书/私钥匹配、CA 文件与 `<CA_NAME>`，但不创建监听；`ClientCAs` 只信任测试 CA。
检测/噪声：本段仅读取本机测试 PEM 文件并构造内存对象；无网络与证书库写入，`ca.loaded` 日志只记录 CA CN 与证书链长度，不输出证书或私钥内容。

### 14. Go 服务端 HTTP 处理器、会话标识提取与 TLS 错误日志桥接

本段实现 `newHandler`、`writeJSON` 与 `tlsErrorWriter`：HTTP handler 只接受 `POST /api/v1/beacon`，从 `r.TLS.VerifiedChains[0][0].Subject.CommonName` 读取会话标识（不从请求头或查询串取身份），限制请求体 4 KiB，校验最小 JSON 字段后返回含 CN、签发者、SHA-256 指纹与 `rc=0` 的测试响应；`tlsErrorWriter` 作为 `http.Server.ErrorLog` 输出，把 TLS 握手错误（如未提供客户端证书、证书被拒）转成结构化 `tls.handshake_error` 日志。

```go
// mTLS双向证书通道.go 第 5/6 段：HTTP 处理器、会话标识提取与 TLS 错误日志桥接
// beaconRequest：最小测试请求体结构；只接受 v=1、type=beacon、非空 client。
type beaconRequest struct {
	V      int    `json:"v"`
	Type   string `json:"type"`
	Client string `json:"client"`
}

// beaconResponse：最小测试响应结构；ok=true 与 rc=0 供客户端校验，session_id 为已验证客户端证书 CN。
type beaconResponse struct {
	Ok               bool   `json:"ok"`
	SessionID        string `json:"session_id"`
	Issuer           string `json:"issuer"`
	ThumbprintSHA256 string `json:"thumbprint_sha256"`
	RC               int    `json:"rc"`
	Server           string `json:"server"`
}

// writeJSON：设置 JSON 媒体类型、写状态码并编码响应体；编码失败不影响已写出的状态码。
func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json;charset=utf-8")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}

// tlsErrorWriter：实现 io.Writer，把 http.Server 的 TLS 握手错误转成 D02 JSON Lines 日志。
type tlsErrorWriter struct{}

// Write：接收 http.Server 传入的握手错误文本，截断后写 tls.handshake_error，始终返回完整长度避免重试。
func (tlsErrorWriter) Write(p []byte) (int, error) {
	msg := strings.TrimSpace(string(p))
	logEvent("WARN", "tls.handshake_error", "", "", 3,
		"TLS handshake rejected by server", "E_VERIFY: "+truncateBytes(msg, 200), "", -1, -1)
	return len(p), nil
}

// newHandler：构造固定测试路径的 HTTP 处理器；身份只取自 TLS VerifiedChains，不读取客户端提供的身份头。
func newHandler(cfg Config) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		start := time.Now()
		// 固定路径校验：其他路径按 E_NOT_FOUND(1) 拒绝
		if r.URL.Path != beaconPath {
			writeJSON(w, http.StatusNotFound, map[string]any{"ok": false, "rc": 1, "err": "E_NOT_FOUND"})
			logEvent("WARN", "request.rejected", "", "", 1,
				"unexpected path: "+truncateBytes(r.URL.Path, 64), "E_NOT_FOUND", r.RemoteAddr, 0,
				int(time.Since(start).Milliseconds()))
			return
		}
		// 只接受 POST；其他方法按 E_ARG(1) 拒绝
		if r.Method != http.MethodPost {
			writeJSON(w, http.StatusMethodNotAllowed, map[string]any{"ok": false, "rc": 1, "err": "E_ARG"})
			logEvent("WARN", "request.rejected", "", "", 1,
				"method not allowed: "+truncateBytes(r.Method, 16), "E_ARG", r.RemoteAddr, 0,
				int(time.Since(start).Milliseconds()))
			return
		}
		// 会话标识直接取自 TLS 已验证链的叶证书 CN，不信任请求头、查询参数或未验证的 PeerCertificates
		if r.TLS == nil || len(r.TLS.VerifiedChains) == 0 || len(r.TLS.VerifiedChains[0]) == 0 {
			writeJSON(w, http.StatusForbidden, map[string]any{"ok": false, "rc": 4, "err": "E_AUTH"})
			logEvent("WARN", "request.rejected", "", "", 4,
				"missing verified client certificate chain", "E_AUTH", r.RemoteAddr, 0,
				int(time.Since(start).Milliseconds()))
			return
		}
		leaf := r.TLS.VerifiedChains[0][0]
		cn := leaf.Subject.CommonName
		sid := sidFromCN(cn)
		// 限制请求体大小：最多读取 maxBodyBytes+1 字节，超限按 413 E_FRAME(3) 拒绝
		body, err := io.ReadAll(io.LimitReader(r.Body, int64(maxBodyBytes)+1))
		if err != nil {
			writeJSON(w, http.StatusBadRequest, map[string]any{"ok": false, "rc": 2, "err": "E_NET"})
			logEvent("WARN", "request.rejected", sid, "", 2, "request body read failed",
				"E_NET: "+truncateBytes(err.Error(), 120), r.RemoteAddr, 0,
				int(time.Since(start).Milliseconds()))
			return
		}
		if len(body) > maxBodyBytes {
			writeJSON(w, http.StatusRequestEntityTooLarge, map[string]any{"ok": false, "rc": 3, "err": "E_FRAME"})
			logEvent("WARN", "request.rejected", sid, "", 3, "request body exceeds limit",
				"E_FRAME: limit="+strconv.Itoa(maxBodyBytes), r.RemoteAddr, len(body),
				int(time.Since(start).Milliseconds()))
			return
		}
		// 最小 JSON 校验：字段缺失、类型不符或类型不是 beacon 都按 E_ARG(1) 拒绝
		var req beaconRequest
		if err := json.Unmarshal(body, &req); err != nil || req.V != 1 || req.Type != "beacon" || req.Client == "" {
			writeJSON(w, http.StatusBadRequest, map[string]any{"ok": false, "rc": 1, "err": "E_ARG"})
			logEvent("WARN", "request.rejected", sid, "", 1, "invalid beacon JSON body",
				"E_ARG: expect v=1,type=beacon,client", r.RemoteAddr, len(body),
				int(time.Since(start).Milliseconds()))
			return
		}
		// 为检测关联计算叶证书 SHA-256 指纹（只作响应展示，不替代 SHA-1 白名单与 CA 链验证）
		sum := sha256.Sum256(leaf.Raw)
		resp := beaconResponse{
			Ok:               true,
			SessionID:        cn,
			Issuer:           leaf.Issuer.CommonName,
			ThumbprintSHA256: hex.EncodeToString(sum[:]),
			RC:               0,
			Server:           "cskf-lab-mtls",
		}
		writeJSON(w, http.StatusOK, resp)
		logEvent("INFO", "beacon.ok", sid, "", 0,
			"mTLS beacon accepted: cn="+truncateBytes(cn, 64), "", r.RemoteAddr, len(body),
			int(time.Since(start).Milliseconds()))
		_ = cfg // 保留配置参数供后续响应字段扩展；当前响应只回显已验证证书信息
	}
}
```

条件：见卡头前提；本段只在已通过 `RequireAndVerifyClientCert` 与 `VerifyPeerCertificate` 的 TLS 连接上被调用；请求体上限 4096 字节，路径与方法不匹配时直接拒绝。
检测/噪声：成功请求产生 `beacon.ok` 与 HTTP 200 小型 JSON 响应；握手阶段被拒时由 `tlsErrorWriter` 产生 `tls.handshake_error`（含 TLS alert 文本），不进 handler；日志不含私钥、证书 PEM 与请求头凭据。

### 15. Go 服务端入口、只读自检与服务端生命周期

本段实现 `usageText` 与 `main`：合并配置后设置日志级别；`--selftest` 只做配置与 TLS 材料加载校验（服务端证书/私钥匹配、CA CN 与白名单格式），不监听端口；正常路径创建 TCP 监听并用 `tls.NewListener` 包装，配置 `http.Server` 的读头/读写/空闲超时与 `ErrorLog` 桥接，注册 `SIGINT`/`SIGTERM` 优雅关停，最后记录 `server.start` 与 `server.stop`。

```go
// mTLS双向证书通道.go 第 6/6 段：入口、只读自检与服务端生命周期
// usageText：返回服务端命令行用法文本；由 --help 打印与参数错误提示复用。
func usageText() string {
	return "mTLS two-way certificate C2 channel server (R-C2X-58, lab only)\n" +
		"  --config <file>                    JSON config (CLI > CSKF_* env > JSON > default)\n" +
		"  --c2-host <host>                   listen host (default 127.0.0.1)\n" +
		"  --c2-port <port>                   listen port 1..65535 (default 8443)\n" +
		"  --tls-ca <pem>                     test CA PEM for ClientCAs (default ./certs/ca.crt)\n" +
		"  --server-cert <pem>                server certificate PEM (default ./certs/server.crt)\n" +
		"  --server-key <pem>                 server private key PEM (default ./certs/server.key)\n" +
		"  --ca-name <cn>                     expected test CA subject CN (default cskf-lab-ca)\n" +
		"  --client-cert-thumbprint <hex>     40 hex SHA-1 client cert whitelist\n" +
		"  --log-level <LEVEL>                DEBUG|INFO|WARN|ERROR\n" +
		"  --selftest                         validate config and TLS material; do not listen\n" +
		"  --help                             print this message\n"
}

// main：服务端入口；配置错误按对应退出码退出，自检通过返回 0，运行期监听失败按 2/4 退出。
func main() {
	// 解析并合并配置；失败时用默认日志阈值写 fatal 并退出
	cfg, cerr := resolveConfig()
	if cerr != nil {
		logEvent("ERROR", "fatal", "", "", cerr.code, "configuration rejected", cerr.Error(), "", -1, -1)
		os.Exit(cerr.code)
	}
	// 配置合法后设置全局日志级别
	if lv := levelOf(cfg.LogLevel); lv >= 0 {
		logLevel = lv
	}
	logEvent("INFO", "config.loaded", "", "", 0,
		fmt.Sprintf("config loaded: host=%s port=%d ca_name=%s log_level=%s", cfg.Host, cfg.Port, cfg.CAName, cfg.LogLevel),
		"", "", -1, -1)
	// 加载测试服务端密钥对与 CA；失败按证书/文件错误分类退出
	tlsCfg, serverCN, cerr := buildTLSConfig(cfg)
	if cerr != nil {
		logEvent("ERROR", "fatal", "", "", cerr.code, "TLS material rejected", cerr.Error(), "", -1, -1)
		os.Exit(cerr.code)
	}
	// 只读自检：不创建监听、不接受连接，仅验证配置与 TLS 材料
	if cfg.Selftest {
		logEvent("INFO", "selftest.ok", "", "", 0,
			"config and TLS material validated: listener=0 client_auth=RequireAndVerifyClientCert ca_name="+
				cfg.CAName+" server_cn="+truncateBytes(serverCN, 64)+" thumbprint="+cfg.Thumbprint,
			"", cfg.Host+":"+strconv.Itoa(int(cfg.Port)), -1, -1)
		return
	}
	// 绑定监听地址；权限拒绝归 E_PERM(4)，端口占用或其他网络错误归 E_NET(2)
	addr := net.JoinHostPort(cfg.Host, strconv.Itoa(int(cfg.Port)))
	ln, err := net.Listen("tcp", addr)
	if err != nil {
		code, short := 2, "E_NET"
		if errors.Is(err, syscall.EACCES) || errors.Is(err, syscall.EPERM) || errors.Is(err, os.ErrPermission) {
			code, short = 4, "E_PERM"
		}
		logEvent("ERROR", "fatal", "", "", code, "listen failed",
			short+": "+truncateBytes(err.Error(), 160), addr, -1, -1)
		os.Exit(code)
	}
	// 使用 TLS 监听包装器，所有连接在进入 HTTP 处理前完成 mTLS 握手与客户端证书校验
	tlsLn := tls.NewListener(ln, tlsCfg)
	srv := &http.Server{
		Handler:           newHandler(cfg),
		ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout:       10 * time.Second,
		WriteTimeout:      10 * time.Second,
		IdleTimeout:       60 * time.Second,
		ErrorLog:          log.New(tlsErrorWriter{}, "", 0), // 握手错误转结构化日志
	}
	// 注册 Ctrl+C / SIGTERM 优雅关停：关闭监听并等待在途请求最多 5 秒
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	go func() {
		<-ctx.Done()
		shut, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()
		_ = srv.Shutdown(shut)
	}()
	logEvent("INFO", "server.start", "", "", 0,
		fmt.Sprintf("mTLS server listening: min_tls=1.2 max_tls=1.2 client_auth=RequireAndVerifyClientCert ca_name=%s server_cn=%s thumbprint=%s",
			cfg.CAName, truncateBytes(serverCN, 64), cfg.Thumbprint),
		"", addr, -1, -1)
	if err := srv.Serve(tlsLn); err != nil && !errors.Is(err, http.ErrServerClosed) {
		logEvent("ERROR", "fatal", "", "", 2, "Serve failed",
			"E_NET: "+truncateBytes(err.Error(), 160), addr, -1, -1)
		os.Exit(2)
	}
	logEvent("INFO", "server.stop", "", "", 0, "server stopped cleanly", "", addr, -1, -1)
}
```

条件：见卡头前提；`--selftest` 不监听端口；正常运行时只绑定回环或隔离靶场地址，收到 `SIGINT`/`SIGTERM` 后在 5 秒内优雅关停并关闭监听。
检测/噪声：启动监听在 `<C2_HOST>:<C2_PORT>` 产生 `server.start` 日志与系统监听端口；每次客户端连接产生一次 TLS 握手与 `client.verify_ok`/`client.verify_failed`，被拒握手产生 `tls.handshake_error`。

## 预期行为与失败分支

正常链路：本机生成测试 CA（CN=`<CA_NAME>`）、服务端证书（CN/SAN=`127.0.0.1`）与客户端证书（CN=16 位小写十六进制，如 `a1b2c3d4e5f60718`）；客户端 PFX 导入 `Cert:\CurrentUser\My`，测试 CA 临时导入 `Cert:\CurrentUser\Root`；服务端以 `mTLS双向证书通道.server --config cskf.json`（或命令行/环境变量）启动。客户端先执行 `--selftest` 核对配置，再运行正式流程：`CertOpenStore(CURRENT_USER\MY)` → `CertFindCertificateInStore(CERT_FIND_SHA1_HASH)` → `WinHttpSetOption(hSession, WINHTTP_OPTION_CLIENT_CERT_CONTEXT, cert, sizeof(CERT_CONTEXT))` → `WinHttpSendRequest` 触发 TLS 1.2 握手并发送客户端证书 → 服务端 `RequireAndVerifyClientCert` 按 `ClientCAs` 验证链，`VerifyPeerCertificate` 校验签发者 CN 与 SHA-1 指纹白名单，handler 从 `VerifiedChains[0][0].Subject.CommonName` 取会话标识并返回 `200 {"ok":true,...}` → 客户端校验 `{"ok":true}` 后记 `channel.ok` 并退出 0。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| 未知参数、缺值、端口或 `--max-rounds` 越界、`host`/`ca_name`/路径格式非法、指纹格式非法 | 配置阶段立即退出，不读证书、不监听 | 1 | `E_ARG`（`fatal`） |
| 显式 `--config`/`CSKF_CONFIG` 路径不存在 | 立即退出，不继续合并 | 1 | `E_ARG` |
| JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB、尾随内容 | 文件层拒绝 | 3 | `E_JSON` |
| JSON 字段类型不符（如 `c2_port` 为字符串） | 合并阶段拒绝 | 3 | `E_VERIFY` |
| 服务端 `<SERVER_CERT>`/`<SERVER_KEY>` 读取被拒或不存在 | 启动或自检失败 | 4 或 1 | `E_PERM` / `E_ARG`（按 `classifyReadErr` / `loadJSON` 分类） |
| 服务端证书与私钥不匹配、CA PEM 无法解析、`<CA_NAME>` 与 CA 证书 CN 不符 | 启动或自检失败，不监听 | 3 | `E_VERIFY`（`ca.loaded` 不出现或 `fatal`） |
| 客户端 `CurrentUser\MY` 中找不到 `<CLIENT_CERT_THUMBPRINT>` 对应证书 | 打开存储成功但查找为空，立即退出 | 1 | `E_NOT_FOUND`（`fatal`） |
| 客户端证书存储打开被拒 | 立即退出 | 4 | `E_PERM`（`fatal`） |
| 客户端选中证书缺少私钥引用 | 记 `cert.no_private_key` 告警；继续握手，通常收到 12175 并进入重试 | 3（最终） | `E_VERIFY`（`mtls.handshake_failed`） |
| 服务端拒绝：客户端无证书、CA 不受信、指纹不在白名单、签发者 CN 不符或 CN 为空 | 服务端 `VerifyPeerCertificate` 或 `RequireAndVerifyClientCert` 中止握手并发 TLS alert；handler 不执行；客户端 SendRequest/ReceiveResponse/Read 得到 `ERROR_WINHTTP_SECURE_FAILURE`（12175），计入失败并按 1/2/4/8/16 秒退避，连续 5 次退出 3 | 3 | `E_VERIFY`（服务端 `client.verify_failed`/`tls.handshake_error`，客户端 `mtls.handshake_failed`/`retry.backoff`） |
| 客户端不信任测试 CA（未导入 CurrentUser Root） | 客户端服务端证书链校验失败，同样得到 12175 并按 5 次退避退出 3；服务端可能看到握手中断日志 | 3 | `E_VERIFY`（`mtls.handshake_failed`） |
| 服务端未启动、连接被拒、DNS 失败、连接重置 | 客户端记 `request.send_failed`/`request.recv_failed`，按退避重试，连续 5 次退出 2 | 2 | `E_NET`（`retry.backoff`） |
| 发送或接收超时（12002） | 客户端归 `E_TIMEOUT`，同样计数退避，连续 5 次退出 2 | 2 | `E_TIMEOUT`（`request.*_failed`） |
| HTTP 状态 401/403 | 客户端不重试，直接退出 4 | 4 | `E_AUTH`（`http.status`） |
| HTTP 状态 404 | 客户端不重试，直接退出 1 | 1 | `E_NOT_FOUND`（`http.status`） |
| HTTP 状态 413/其他非 200 | 413 归 `E_FRAME`（3），其余归 `E_INTERNAL`（2），均不重试 | 3 或 2 | `E_FRAME` / `E_INTERNAL`（`http.status`） |
| 响应为空或不含 `"ok":true` | 客户端视为校验失败 | 3 | `E_VERIFY`（`response.invalid`） |
| 服务端监听端口被占用或绑定失败 | 启动失败退出；权限被拒为 4，其他监听错误为 2 | 2 或 4 | `E_NET` / `E_PERM`（`fatal`） |
| 服务端 handler 收到非 POST、错路径、超大请求体或非法 JSON | 分别返回 405/404/413/400 并记 `request.rejected`，不影响服务端继续运行 | — | `E_ARG` / `E_NOT_FOUND` / `E_FRAME`（日志 `rc` 对应 1/1/3） |
| 两端 `--selftest` | 客户端只校验配置与指纹格式，不访问证书库与网络；服务端校验配置、密钥对、CA 与白名单格式，不监听 | 0 | `E_OK`（`selftest.ok`） |
| Ctrl+C / Ctrl+Break / SIGINT / SIGTERM | 客户端在 ≤200ms 休眠分片边界停止并退出 0；服务端 5 秒内 `Shutdown` 并退出 0 | 0 | `channel.stop` / `server.stop` |

## 对应检测观测

以下观测点按清单行要求、库内 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 第 2.3 节与 [网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md) 整理；本卡仅做静态撰写与文档核对，未在真实网络或 EDR 下采集，规则名、阈值与具体事件号未确认处标「写卡时回填」。

- **TLS 握手中的客户端证书与指纹（TLS 1.2 明文可见）**：本卡固定 TLS 1.2，服务端在握手阶段发送 `CertificateRequest`（握手类型 13），客户端随后发送 `Certificate`（握手类型 11，携带客户端 X.509 DER）与 `CertificateVerify`。在客户端或服务端抓包（Wireshark 过滤 `tls.handshake.type == 13 || tls.handshake.type == 11 || tls.handshake.type == 15`，自建回环靶场，仅用于授权测试）可直接看到客户端证书主题、签发者、有效期与证书指纹；对 DER 计算 SHA-1 应与 `<CLIENT_CERT_THUMBPRINT>` 一致，SHA-256 可用于避免 SHA-1 碰撞。若放开到 TLS 1.3，`Certificate` 位于握手加密部分，被动抓包不可见（RFC 8446），需要端点遥测、Schannel 审计或实验性密钥日志；此时不能因为没有抓到客户端证书就判定未使用 mTLS。Zeek `ssl.log`/`x509.log` 中 `server_name`、`subject`、`issuer`、`cert_chain_fuids` 与 `x509.log` 的证书指纹字段（客户端证书链字段随 Zeek 版本变化）可用于关联核对，字段细节**写卡时回填**。
- **JA4 客户端证书相关扩展**：JA4 的 `a` 段统计 ClientHello 扩展数量与 ALPN，`b` 段为排序 cipher 串哈希，`c` 段包含排序扩展码与原序签名算法。启用客户端证书的 Schannel 客户端在 ClientHello 中可能出现 `signature_algorithms_cert`（扩展 `0x0032`）、`client_certificate_type`（扩展 `0x0013`）等与证书类型/签名能力相关的扩展，使扩展计数、排序列表与签名算法列表相对未启用时变化。规则方向：对同一进程/同一时段比较 `ja4` 与 `ja4_c`，把扩展 `0013`/`0032` 或 `signature_algorithms_cert` 的出现作为辅助线索；JA4 只反映握手参数组合，正常运行的企业软件也可能使用客户端证书，不能单独定性。JA4 结构见 [JA4.md](../../C2流量与协议特征/上游原文/ja4/technical_details/JA4.md)，规则阈值与成品规则**写卡时回填**。
- **Schannel 审计与系统事件**：客户端握手在 Windows System 日志 `Source=Schannel` 下留记录；服务端拒绝客户端证书（无证书、CA 不受信、指纹不在白名单、签发者不符）时客户端收到 TLS alert（TLS 1.2 常见 alert 描述含 `bad_certificate`、`unknown_ca`、`certificate_required`），可在 `Schannel` 事件文本中看到握手失败/alert 描述；典型事件包括 36871（创建 TLS 凭据失败）、36887（收到远端 fatal alert）、36888（本端产生 fatal alert）等，具体“证书选择失败/私钥不可用”的事件号与文本随 Windows 版本和补丁变化。审计采集建议：导出 System 日志中 `Provider Name='Schannel'` 的事件并按时间与客户端进程、目标 `127.0.0.1:8443` 对齐；服务端为 Go 进程时没有 Schannel，但可在服务端应用日志看到 `client.verify_failed`/`tls.handshake_error`，两端时间对齐可区分“客户端本地选证失败”与“服务端校验拒绝”。事件号映射与具体规则**写卡时回填**。
- **Sysmon 3/22 与主机侧关联**：客户端每个请求周期产生一次到 `<C2_HOST>:<C2_PORT>` 的 TCP 连接，Sysmon 事件 ID 3（`NetworkConnect`，默认未启用，需按目标端口/映像选择性开启）记录 `Image`、`ProcessGuid`、`ProcessId`、`Protocol`、`SourceIp`、`DestinationIp`、`DestinationPort`；当 `<C2_HOST>` 为域名时，事件 ID 22（`DnsQuery`）记录 `QueryName`、`QueryResults`、`Image`、`ProcessId`，本卡默认回环 IP 不产生 DNS 查询。辅以事件 ID 1（`ProcessCreate`，含命令行与 `ParentImage`）、事件 ID 7（`ImageLoad`，可看到 `winhttp.dll`、`crypt32.dll` 加载）以及 Windows 安全日志 4688（含命令行时）；服务端侧按 Go 进程监听端口与连接记录核对。字段说明见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。
- **服务端应用日志与关联判读**：服务端 `client.verify_ok` 的 `session_id` 来自客户端证书 CN（16 位十六进制时非空），`sha1=` 便于与抓包证书指纹比对；`client.verify_failed` 给出拒绝原因（空链、签发者 CN 不符、指纹不在白名单、空 CN）；`tls.handshake_error` 来自 `http.Server.ErrorLog`，包含 Go TLS 库返回的 alert 描述（如 `tls: client didn't provide a certificate`、`tls: unknown certificate authority`、`tls: bad certificate`）。这些是程序自产日志，需与网络层抓包、客户端 `Schannel` 事件与 Sysmon 3 按时间窗关联，不能单凭 `client.verify_failed` 定性恶意行为；自签测试 CA、`127.0.0.1` 与测试 CN 只在靶场出现，生产中的合法 mTLS 服务也会出现相同合法握手。
- **ATT&CK 回填**：清单行要求回填 `T1573.002`（Encrypted Channel: Asymmetric Cryptography，<https://attack.mitre.org/techniques/T1573/002/>，2026-12-22 核对），对应 TLS 握手使用非对称密码完成身份认证与密钥协商；Web 承载同时关联 `T1071.001`（Application Layer Protocol: Web Protocols，<https://attack.mitre.org/techniques/T1071/001/>）。库内衔接材料为 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（§2.3 TLS 指纹、§3.3 Suricata、§3.4 Zeek 字段落地）、[网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)（加密 HTTPS/TLS C2 信标行）与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)；库内针对 mTLS 客户端证书指纹白名单/异常双向证书握手的成品检测规则与精确阈值**写卡时回填**。

## 清理与回滚

- 停止进程：客户端前台按 Ctrl+C/Ctrl+Break（≤200ms 休眠分片边界退出 0 并写 `channel.stop`）；服务端按 Ctrl+C/SIGTERM 触发 `srv.Shutdown()` 并写 `server.stop`。确认无残留：`tasklist | findstr mTLS双向证书通道` 或 `ps` 检查 Go 服务端进程；只结束本卡自建测试进程，不触碰系统进程。
- 删除编译产物与临时文件：`mTLS双向证书通道.exe`、`mTLS双向证书通道.obj`、`mTLS双向证书通道.server`、重定向的 `stderr` 日志文件与临时 `cskf.json`；确认仓库与工作目录只剩本卡 Markdown，源码目录不含二进制、日志与个人证书材料。
- 移除导入的测试客户端证书：在 PowerShell 中按指纹删除 `Get-ChildItem Cert:\CurrentUser\My\<CLIENT_CERT_THUMBPRINT> | Remove-Item`；若证书由 PFX 导入且带私钥，确认删除后 `Get-ChildItem Cert:\CurrentUser\My` 不再出现该测试 CN/指纹。删除 `./certs/client.pfx`、`./certs/client.key`、`./certs/client.crt`。
- 移除临时信任的测试 CA：`Get-ChildItem Cert:\CurrentUser\Root | Where-Object { $_.Subject -like "*<CA_NAME>*" }` 核对后按指纹用 `Remove-Item Cert:\CurrentUser\Root\<CA_THUMBPRINT>` 删除（删除根证书时 Windows 可能弹出确认框）；复验 `Get-ChildItem Cert:\CurrentUser\Root` 不再包含测试 CA，避免长期信任靶场 CA。若测试中只导入了 PFX/CA 到当前用户存储，不改动机器级 `LocalMachine` 存储；如误导入机器级存储，需管理员在对应存储按指纹删除并复验。
- 删除测试服务端证书与私钥：删除 `./certs/server.crt`、`./certs/server.key`、`./certs/server.csr`、`./certs/ca.crt`、`./certs/ca.key`、`./certs/ca.srl` 及整个自建 `./certs` 目录；确认没有任何 `*.key`、`*.pfx`、`*.crt` 测试材料被提交到版本库。
- 清理环境变量与配置：PowerShell `Remove-Item Env:CSKF_*`（或逐个 `Remove-Item Env:CSKF_C2_HOST` 等）、Bash `unset CSKF_CONFIG CSKF_C2_HOST CSKF_C2_PORT CSKF_CLIENT_CERT_THUMBPRINT CSKF_CA_NAME CSKF_TLS_CA CSKF_SERVER_CERT CSKF_SERVER_KEY CSKF_LOG_LEVEL`；确认新开的普通会话中没有残留 `CSKF_*` 变量，删除未入库的 `cskf.json`。
- 复验：确认 `<C2_HOST>:<C2_PORT>` 不再监听（`netstat -ano | findstr 8443` 或 `Get-NetTCPConnection -LocalPort 8443` 无结果）；客户端 `--selftest` 与 `go vet ./...` 可按需复核；确认 `./certs` 目录、导入证书、重定向日志与编译产物均已清理；若改过代理、防火墙或系统证书信任设置，恢复原配置并记录变更前后差异。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：卡头 7 字段、代码单元分段、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、四层配置注入、JSON Lines 日志、退出码 0–4 与短码、依赖基线。
- [控制通道与远程任务代码卡 README](../README.md)：目录导航与 R-C2X-58 条目。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-58 需求行与完成标准（本次只写目标卡，不修改清单与 README）。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)：TLS/JA4 观测、审计隔离与 Sysmon 字段衔接资料，仅作相对链接，未复制其正文。
- [Sliver mTLS C2 说明](../../Sliver/docs/sliver-docs/pages/docs/md/mTLS%20C2.md)、[JA4 技术说明](../../C2流量与协议特征/上游原文/ja4/technical_details/JA4.md)：mTLS 会话与 JA4 扩展口径参考，未复制其源码。
- [长轮询与分块流式下行通道](长轮询分块下行.md)：同目录传输卡的双端配置、日志与构建写法样例。

### 官方文档与标准（取得日期 2026-12-22）

| 来源 | URL | 版本 / 核对内容 |
| --- | --- | --- |
| Microsoft Learn：CertOpenStore | <https://learn.microsoft.com/en-us/windows/win32/api/wincrypt/nf-wincrypt-certopenstore> | `CERT_STORE_PROV_SYSTEM_W`、`CERT_SYSTEM_STORE_CURRENT_USER`、存储名 `MY` |
| Microsoft Learn：CertFindCertificateInStore | <https://learn.microsoft.com/en-us/windows/win32/api/wincrypt/nf-wincrypt-certfindcertificateinstore> | `CERT_FIND_SHA1_HASH`、`CRYPT_HASH_BLOB`、返回证书上下文需 `CertFreeCertificateContext` |
| Microsoft Learn：WinHttpSetOption | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpsetoption> | `WINHTTP_OPTION_CLIENT_CERT_CONTEXT`、缓冲区为 `CERT_CONTEXT` |
| Microsoft Learn：WinHTTP Option Flags | <https://learn.microsoft.com/en-us/windows/win32/winhttp/option-flags> | `WINHTTP_OPTION_CLIENT_CERT_CONTEXT` 选项语义与证书上下文要求 |
| Microsoft Learn：WinHTTP Error Messages | <https://learn.microsoft.com/en-us/windows/win32/winhttp/error-messages> | `ERROR_WINHTTP_SECURE_FAILURE`(12175)、`ERROR_WINHTTP_TIMEOUT`(12002) |
| Microsoft Learn：WinHttpOpen / WinHttpOpenRequest / WinHttpSendRequest | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpopen> ；<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpopenrequest> ；<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpsendrequest> | 同步 API、`WINHTTP_FLAG_SECURE`、握手触发时机 |
| Go Documentation：crypto/tls | <https://pkg.go.dev/crypto/tls> | Go 1.21+；`LoadX509KeyPair`、`Config.ClientAuth`、`RequireAndVerifyClientCert`、`VerifyPeerCertificate`、`SessionTicketsDisabled` |
| Go Documentation：crypto/x509 | <https://pkg.go.dev/crypto/x509> | `CertPool`、`ParseCertificate`、客户端证书链字段 |
| RFC 5246（TLS 1.2） | <https://www.rfc-editor.org/rfc/rfc5246> | 第 7.4 节握手消息：`CertificateRequest`、`Certificate`、`CertificateVerify` 与 alert 描述 |
| RFC 8446（TLS 1.3） | <https://www.rfc-editor.org/rfc/rfc8446> | TLS 1.3 握手证书消息加密，被动抓包不可见 |
| Microsoft Learn：Sysmon 事件 | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | 事件 ID 3（NetworkConnect，默认禁用）、22（DnsQuery）、1（ProcessCreate）、7（ImageLoad） |
| MITRE ATT&CK：T1573.002；T1071.001 | <https://attack.mitre.org/techniques/T1573/002/> ；<https://attack.mitre.org/techniques/T1071/001/> | Encrypted Channel: Asymmetric Cryptography；Application Layer Protocol: Web Protocols（2026-12-22 核对） |

### 许可

本卡正文与两端源码（C++17 WinHTTP 客户端、Go 1.21+ 服务端）为项目补写原创内容，采用 MIT 许可，取得日期 2026-12-22。Windows SDK、WinHTTP、Schannel、Sysmon 文档归 Microsoft 所有，Go 标准库文档归 Go 项目及贡献者所有，RFC 归 IETF，MITRE ATT&CK 编号与名称归 The MITRE Corporation，Sliver 文档与 JA4 说明归各自发布方，仅作出处标注，未复制其源码或正文。示例中的 `127.0.0.1`、`8443`、全零指纹、`cskf-lab-ca`、`a1b2c3d4e5f60718`、时间戳与日志字段均为隔离靶场虚构或占位值；文中不含真实域名、公网 IP、真实证书、私钥、令牌与凭据。
