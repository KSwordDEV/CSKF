# 自签测试 CA 与证书校验覆盖（R-C2X-57）
语言/运行时：C++17（MSVC x64）+ OpenSSL 3.5 LTS 或 PowerShell 7.4+ 签发命令 ｜ 平台与架构：Windows 10/11 x64（客户端）；证书签发在隔离靶场 Windows/Linux 执行 ｜ 依赖与版本：MSVC 19.3x（VS 2022 17.x）、Windows SDK 10.0.22621（`winhttp.h`、`wincrypt.h`、`winhttp.lib`、`crypt32.lib`）、OpenSSL 3.5 LTS ｜ 前提与权限：仅隔离靶场与自建测试 CA；本地回环 `https://<C2_HOST>:<C2_PORT>` 测试服务；A 方式需将测试根 CA 导入 `Cert:\CurrentUser\Root`（当前用户权限），B 方式仅限回环/私网/`.test` 主机 ｜ 动作：`openssl` 或 `New-SelfSignedCertificate` 建测试根 CA `<CA_NAME>` 并签服务端证书（SAN=`<C2_HOST>`）与客户端证书；C++ 程序 `WinHttpOpen → WinHttpSetTimeouts → WinHttpConnect(主机名决定 SNI) → WinHttpOpenRequest(GET /, WINHTTP_FLAG_SECURE) →（可选 B）WinHttpSetOption(WINHTTP_OPTION_SECURITY_FLAGS) → WinHttpSendRequest → WinHttpReceiveResponse → WinHttpQueryHeaders(状态码) → WinHttpQueryOption(WINHTTP_OPTION_SERVER_CERT_CONTEXT) → CertGetCertificateChain → CertVerifyCertificateChainPolicy(CERT_CHAIN_POLICY_SSL)`，12175 记录后断开不重试 ｜ 占位符：`<CA_NAME>`、`<C2_HOST>`、`<C2_PORT>`、`<TEST_CERT_PASSWORD>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应清单行 R-C2X-57。用途是在已授权的隔离靶场里，用自建测试根 CA `<CA_NAME>` 签发服务端证书（SAN=`<C2_HOST>`）与客户端证书，再以 C++17/WinHTTP 客户端分别演示两条信任路径：**A. 严格校验**（把测试根 CA 导入 `Cert:\CurrentUser\Root`，WinHTTP/Schannel 按系统信任库校验，推荐）与 **B. 仅靶场安全标志覆盖**（不导入根 CA，在请求句柄上设置 `WINHTTP_OPTION_SECURITY_FLAGS` 忽略未知 CA、CN、有效期与用途），发送后统一通过 `WinHttpQueryOption(WINHTTP_OPTION_SERVER_CERT_CONTEXT)` 取叶证书，用 `CertGetCertificateChain` + `CertVerifyCertificateChainPolicy` 输出真实链状态与策略结果。

边界：

- 只连接本机回环（默认 `127.0.0.1`）、私网地址、`localhost` 或 `.test` 保留测试域名上的自建测试服务；不写真实域名、公网 IP、真实凭据、令牌或密钥；`<CA_NAME>` 只作自建测试 CA 的 CN。
- **严禁对公共站点或非授权资产关闭证书校验**。B 方式只能在确信是隔离靶场时用 `--mode lab-override` 显式开启，程序在配置校验阶段就会拒绝非回环/私网/`.test` 主机；配置文件、环境变量不能隐式开启 B 方式。
- 测试私钥 `ca.key.pem`、`server.key.pem`、`client.key.pem` 与 `client.pfx` 只在靶场临时目录生成，用完删除，不提交入库；`<TEST_CERT_PASSWORD>` 不写进源码、命令行参数、日志与配置示例，只经 `CSKF_TEST_CERT_PASSWORD` 或未入库的本地配置注入。
- 程序只做一次握手、证书链判定、日志与状态码读取，不执行任务、不下载/执行载荷、不写系统证书存储（导入/删除根 CA 由操作者在靶场手动执行并记录）。
- 本卡源码为静态撰写并对照官方文档核对 API/常量，**未在 Windows 实机编译、未连接真实 TLS 服务、未采集系统事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **两种信任方式互斥，A 为默认**：默认 `--mode strict` 不设置任何安全覆盖标志；此时若测试根 CA 未导入 `Cert:\CurrentUser\Root`，Schannel 在握手时以 `ERROR_WINHTTP_SECURE_FAILURE`（`12175`）失败，可能出现在 `WinHttpSendRequest` 或 `WinHttpReceiveResponse`。B 方式 `--mode lab-override` 在 `WinHttpOpenRequest(..., WINHTTP_FLAG_SECURE)` 之后、`WinHttpSendRequest` 之前对请求句柄调用 `WinHttpSetOption(hRequest, WINHTTP_OPTION_SECURITY_FLAGS, &flags, sizeof(flags))`，`flags` 取 `SECURITY_FLAG_IGNORE_UNKNOWN_CA | SECURITY_FLAG_IGNORE_CERT_CN_INVALID | SECURITY_FLAG_IGNORE_CERT_DATE_INVALID | SECURITY_FLAG_IGNORE_CERT_WRONG_USAGE` 的组合（均为 `DWORD` 位标志）。B 方式只影响 WinHTTP/Schannel 的握手放行，**不会改变**随后 `CertGetCertificateChain` / `CertVerifyCertificateChainPolicy` 看到的证书链，因此发送后仍能如实观测“根不受信任”“SAN/SNI 不匹配”等状态。
2. **SNI 由 `WinHttpConnect` 主机名决定，SAN 必须覆盖它**：`WinHttpConnect(hSession, host, port, 0)` 的 `host` 参数作为连接主机名，Schannel 对 DNS 主机名发送 SNI（Server Name Indication，RFC 6066 第 3 节）；对 IPv4/IPv6 字面量通常不发 SNI 扩展，但证书主机名校验仍按该地址字符串与证书 SAN 的 IP 项比对。程序用 `<C2_HOST>` 同时作为 `WinHttpConnect` 主机名与 `CertVerifyCertificateChainPolicy(CERT_CHAIN_POLICY_SSL)` 的 `SSL_EXTRA_CERT_CHAIN_POLICY_PARA.pwszServerName`，并显式解码 `2.5.29.17` SAN 扩展核对 DNS/IP 项。靶场用 `127.0.0.1` 时证书 SAN 写 `IP:127.0.0.1`；若把 `<C2_HOST>` 改为 `lab.test` 一类 `.test` 主机名，则签发时 SAN 改写 `DNS:<C2_HOST>` 并只在隔离靶场配置本机名称映射，不要在公网解析它。
3. **`WINHTTP_OPTION_SERVER_CERT_CONTEXT` 只能在响应阶段取，且必须释放**：`WinHttpQueryOption(hRequest, WINHTTP_OPTION_SERVER_CERT_CONTEXT, &pCert, &cb)` 返回的 `PCCERT_CONTEXT` 由 WinHTTP 分配，调用方必须在结束前 `CertFreeCertificateContext`（源码用 `CertHandle` RAII 保证异常路径也释放）；请求句柄关闭后再取会得到 `ERROR_INVALID_HANDLE`。该调用应放在 `WinHttpReceiveResponse` 成功之后；即使 HTTP 状态码不是 200，证书已随 TLS 握手到达，本卡仍先取证书做链判定再按状态码分类。
4. **`CertGetCertificateChain` 与 `CertVerifyCertificateChainPolicy` 的判读**：`CertGetCertificateChain(nullptr, pCert, nullptr, nullptr, &chainPara, CERT_CHAIN_CACHE_ONLY_URL_RETRIEVAL, nullptr, &pChain)` 用默认证书存储（含 `CurrentUser\Root`）建链，`CERT_CHAIN_CACHE_ONLY_URL_RETRIEVAL` 保证离线靶场不访问 AIA/CRL URL；`chain->TrustStatus.dwErrorStatus` 给出链级错误（如 `CERT_TRUST_IS_UNTRUSTED_ROOT` 0x20、`CERT_TRUST_IS_PARTIAL_CHAIN` 0x10000、`CERT_TRUST_IS_NOT_TIME_VALID` 0x1 等）。`CertVerifyCertificateChainPolicy(CERT_CHAIN_POLICY_SSL, pChain, &policyPara, &policyStatus)` 使用 `AUTHTYPE_SERVER` 与 `pwszServerName` 额外检查 SSL 用途、有效期、信任根与主机名；`policyStatus.dwError` 必须为 0 且链级 `TrustStatus.dwErrorStatus` 为 0 才判 `trusted=1`（策略状态结构无链级错误字段，链级错误统一取自 `CERT_CHAIN_CONTEXT.TrustStatus.dwErrorStatus`）。本卡同时核对叶证书颁发者 CN 与 `<CA_NAME>`、SAN 与 `<C2_HOST>` 是否匹配，并在日志分别输出 `issuer_match`、`san_match`、`chain_err`、`policy_err`。
5. **`ERROR_WINHTTP_SECURE_FAILURE`（12175）不重试**：WinHTTP 错误码页把 `12175` 定义为安全失败（证书无效、根不受信任、主机名不匹配、协议/加密算法不匹配等）。源码在 `WinHttpSendRequest` 与 `WinHttpReceiveResponse` 两条路径都检查该错误，记录 `tls.secure_failure`（`rc=3`、短码 `E_VERIFY`）后关闭句柄并退出 3，不做自动重试、不降级到明文，也不在日志中加“忽略即可”之类的提示。A 方式出现 12175 时由操作者检查根 CA 是否导入 `CurrentUser\Root`、SAN 是否覆盖 `<C2_HOST>`、系统时间是否在证书有效期内。
6. **其他 WinHTTP 失败与 HTTP 状态码**：只有 `ERROR_WINHTTP_SECURE_FAILURE` 归 `E_VERIFY`（3）；`ERROR_WINHTTP_TIMEOUT`（12002）归 `E_TIMEOUT`（2），其余连接/解析/发送/接收失败归 `E_NET`（2）。握手成功但 HTTP 状态非 200/204 时按 D02 第 5.2 节映射：400→`E_ARG`（1）、401/403→`E_AUTH`（4）、404→`E_NOT_FOUND`（1）、409→`E_FRAG`（3）、413→`E_FRAME`（3）、429→`E_RATE_LIMIT`（2）、5xx→`E_INTERNAL`（2）；不自动重试。
7. **证书签发与本地测试服务命令（仅隔离靶场）**：以下命令在靶场临时目录 `./certs/` 生成测试根 CA、服务端证书（SAN=`<C2_HOST>`）与客户端证书/PFX，口令从当前会话环境变量 `CSKF_TEST_CERT_PASSWORD` 读取（对应 `<TEST_CERT_PASSWORD>`），不落在命令行参数或源码中；`<C2_HOST>` 默认 `127.0.0.1` 用 `IP:` SAN，若用 `.test` 名称则把 `IP:` 改为 `DNS:`。也可用 PowerShell `New-SelfSignedCertificate -Type Custom -Subject "CN=<CA_NAME>" ... -CertStoreLocation "Cert:\CurrentUser\My"` 签发到当前用户个人存储再导出，具体 `-TextExtension` 写法按本机 PKI 模块版本核对。

```bash
mkdir -p ./certs
export CSKF_TEST_CERT_PASSWORD='<TEST_CERT_PASSWORD>'   # 仅当前靶场会话，结束 unset
# 1) 测试根 CA：私钥用口令加密，CA 证书 7 天有效，路径长度 0 只允许直接签发终端证书
openssl genrsa -aes256 -passout env:CSKF_TEST_CERT_PASSWORD -out ./certs/ca.key.pem 3072
openssl req -x509 -new -key ./certs/ca.key.pem -passin env:CSKF_TEST_CERT_PASSWORD -sha256 -days 7 \
  -subj "/CN=<CA_NAME>" -out ./certs/ca.crt \
  -addext "basicConstraints=critical,CA:TRUE,pathlen:0" \
  -addext "keyUsage=critical,keyCertSign,cRLSign"
# 2) 服务端证书：SAN=<C2_HOST>；<C2_HOST>=127.0.0.1 时用 IP:<C2_HOST>，DNS 主机名时改为 DNS:<C2_HOST>
openssl genrsa -out ./certs/server.key.pem 2048
openssl req -new -key ./certs/server.key.pem -subj "/CN=<C2_HOST>" -out ./certs/server.csr
cat > ./certs/server.ext <<'EOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=IP:<C2_HOST>
EOF
openssl x509 -req -in ./certs/server.csr -CA ./certs/ca.crt -CAkey ./certs/ca.key.pem \
  -passin env:CSKF_TEST_CERT_PASSWORD -CAcreateserial -out ./certs/server.crt -days 7 -sha256 \
  -extfile ./certs/server.ext
# 3) 客户端证书（本卡只签发与导出 PFX，mTLS 双向认证见 R-C2X-58）
openssl genrsa -out ./certs/client.key.pem 2048
openssl req -new -key ./certs/client.key.pem -subj "/CN=cskf-lab-client" -out ./certs/client.csr
cat > ./certs/client.ext <<'EOF'
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature
extendedKeyUsage=clientAuth
EOF
openssl x509 -req -in ./certs/client.csr -CA ./certs/ca.crt -CAkey ./certs/ca.key.pem \
  -passin env:CSKF_TEST_CERT_PASSWORD -CAcreateserial -out ./certs/client.crt -days 7 -sha256 \
  -extfile ./certs/client.ext
openssl pkcs12 -export -inkey ./certs/client.key.pem -in ./certs/client.crt -certfile ./certs/ca.crt \
  -name "cskf-lab-client" -passout env:CSKF_TEST_CERT_PASSWORD -out ./certs/client.pfx
# 4) 自检证书 SAN 与签名（只读）
openssl verify -CAfile ./certs/ca.crt ./certs/server.crt ./certs/client.crt
openssl x509 -in ./certs/server.crt -noout -subject -issuer -ext subjectAltName -dates
```
条件：仅隔离靶场临时目录；`<C2_HOST>` 取默认 `127.0.0.1` 时 SAN 为 `IP:127.0.0.1`，改成 `lab.test` 等 `.test` 名称时把 `server.ext` 改为 `DNS:<C2_HOST>` 并只在靶场本机做名称映射；口令、私钥与 PFX 不入库。
检测/噪声：`openssl` 写私钥/证书/PFX 时会在靶场主机留下文件创建记录（如 Sysmon 11 FileCreate 或 shell 审计）；私钥、PFX 仅在临时目录，用后删除；不访问外部 CA/OCSP/TSA。

```powershell
# A 方式：仅把本卡自建的测试根 CA 导入当前用户 Root 存储（会弹安全确认；只确认本卡生成的证书）
Import-Certificate -FilePath .\certs\ca.crt -CertStoreLocation Cert:\CurrentUser\Root
Get-ChildItem Cert:\CurrentUser\Root | Where-Object { $_.Subject -eq "CN=<CA_NAME>" } |
  Select-Object Subject, Thumbprint, NotAfter
```
条件：仅隔离靶场当前用户；不要导入到 `Cert:\LocalMachine\Root` 或生产/共享机器；确认 `Subject` 等于 `CN=<CA_NAME>` 且指纹与 `openssl x509 -noout -fingerprint -sha256 -in ./certs/ca.crt` 一致。
检测/噪声：`CurrentUser\Root` 新增一条非公共根 CA，`certutil -user -store Root <CA_NAME>` 或证书管理控制台可见，域/EDR 的证书清点可能出现非受管根线索；结束必须按下文「清理与回滚」删除。

```bash
# 自建测试 HTTPS 服务（只监听靶场端口；-www 对 GET / 返回简单状态页，-naccept 1 单连接后退出）
openssl s_server -accept <C2_PORT> -cert ./certs/server.crt -key ./certs/server.key.pem -www -naccept 1
```
条件：仅回环/隔离靶场；确认防火墙未把 `<C2_PORT>` 暴露给不可信网段；测试结束立即关闭进程。
检测/噪声：`openssl s_server` 监听并发起一次 TLS 握手，在 `netstat`/`Get-NetTCPConnection` 与 Sysmon 3（NetworkConnect，如启用）可见 `127.0.0.1:<C2_PORT>` 短连接；证书由非公共根 `<CA_NAME>` 签发。

### 配置、占位符与日志

占位符按 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）第 2、3、6 节取值与四层合并：`命令行参数 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏`。本卡只使用下列四项；其中 `<C2_HOST>`、`<C2_PORT>` 为 D02 固定表项，`<CA_NAME>` 与 `<TEST_CERT_PASSWORD>` 为清单行指定的本卡补充项，沿用 D02 的类型/环境变量/JSON 命名规则：`<CA_NAME>` 可用编译期宏默认，`<TEST_CERT_PASSWORD>` 属 secret，无编译期宏、不接受命令行参数，只从 `CSKF_TEST_CERT_PASSWORD` 或未入库 JSON 字段读取，日志中只写 `***` 或 `empty`。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CA_NAME>` | string，1–64 字符 `[A-Za-z0-9._-]`，默认 `cskf-lab-test-ca`（本卡补充） | `ca_name` | `CSKF_CA_NAME` | `CSKF_CA_NAME_DEFAULT` | `--ca-name` | 测试根 CA 的 CN；签发时写入证书主题，程序核对叶证书颁发者 CN 是否一致 |
| `<C2_HOST>` | host，默认 `127.0.0.1`（D02 2.2） | `c2_host` | `CSKF_C2_HOST` | `CSKF_C2_HOST_DEFAULT` | `--c2-host` | `WinHttpConnect` 主机名（决定 SNI）与证书 SAN 覆盖目标；B 方式仅允许回环/私网/localhost/`.test` |
| `<C2_PORT>` | uint16，默认 `8443`，1–65535（D02 2.2） | `c2_port` | `CSKF_C2_PORT` | `CSKF_C2_PORT_DEFAULT` | `--c2-port` | 靶场 TLS 测试服务端口 |
| `<TEST_CERT_PASSWORD>` | secret，12–128 个可打印非空格 ASCII；无默认（本卡补充） | `test_cert_password` | `CSKF_TEST_CERT_PASSWORD` | 禁止（不得编译进源码） | 禁止（进程列表可见） | 保护 `ca.key.pem` 与导出 `client.pfx` 的测试口令；程序只校验存在性/长度并脱敏，不参与服务端链校验 |

`cskf.json` 示例（仅隔离靶场字段；`test_cert_password` 留空表示不在此文件提供，运行时用环境变量注入；`verify` 模式只由命令行 `--mode` 控制，不能由 JSON 隐式开启 B 方式）：

```json
{
  "ca_name": "cskf-lab-test-ca",
  "c2_host": "127.0.0.1",
  "c2_port": 8443,
  "test_cert_password": ""
}
```
条件：仅用于隔离靶场临时目录；不含真实口令、私钥、令牌与真实主机信息；`jq -e . cskf.json >/dev/null` 可校验 JSON 语法；结束删除。
检测/噪声：读取配置文件本身不产生网络或证书存储改动；程序日志 `config.loaded` 只记模式、CA 名、主机、端口与 `test_cert_password=***/empty`，不打印配置原文与口令；未知字段记一次 `config.unknown_fields` WARN。

`stderr` 日志按 D02 第 4 节输出 JSON Lines（UTF-8 无 BOM，每行一个完整 JSON 对象，单条 ≤4 KiB）：固定字段 `ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`（`DEBUG`/`INFO`/`WARN`/`ERROR`，本卡只输出 INFO/WARN/ERROR）、`component`（固定 `cert-verify`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字节）；可选 `err`（短码加原因）、`remote_addr`（默认 `127.0.0.1:8443`）、`bytes`、`duration_ms`，不新增扩展字段。事件名包括 `config.missing`、`config.unknown_fields`、`config.loaded`、`selftest.begin`、`selftest.ok`、`verify.start`、`tls.override_enabled`、`tls.override_failed`、`tls.secure_failure`、`winhttp.*_failed`、`winhttp.network_failure`、`http.response`、`http.status_failed`、`http.unexpected_status`、`http.read_failed`、`cert.query_failed`、`cert.observed`、`cert.names`、`chain.result`、`verify.strict_ok`、`verify.override_result`、`verify.failed`、`verify.done`、`fatal`。

```jsonl
{"ts":"2026-12-22T08:00:00.100Z","level":"INFO","component":"cert-verify","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: mode=strict ca_name=cskf-lab-test-ca c2_host=127.0.0.1 c2_port=8443 test_cert_password=***"}
{"ts":"2026-12-22T08:00:00.120Z","level":"INFO","component":"cert-verify","event":"verify.start","session_id":"","task_id":"","rc":0,"msg":"TLS verification begin: mode=strict sni_host=127.0.0.1 expected_ca=cskf-lab-test-ca","remote_addr":"127.0.0.1:8443"}
{"ts":"2026-12-22T08:00:00.180Z","level":"INFO","component":"cert-verify","event":"cert.observed","session_id":"","task_id":"","rc":0,"msg":"expected_ca=cskf-lab-test-ca issuer_cn=cskf-lab-test-ca san_ext=1 san_decoded=1 dns=0 ip=1 first_ip=127.0.0.1 san_match=1 issuer_match=1","remote_addr":"127.0.0.1:8443"}
{"ts":"2026-12-22T08:00:00.182Z","level":"INFO","component":"cert-verify","event":"chain.result","session_id":"","task_id":"","rc":0,"msg":"chain_built=1 chain_err=0x00000000 policy_ok=1 policy_err=0x00000000 trusted=1","remote_addr":"127.0.0.1:8443"}
{"ts":"2026-12-22T08:00:00.190Z","level":"INFO","component":"cert-verify","event":"verify.done","session_id":"","task_id":"","rc":0,"msg":"verification complete: mode=strict status=200 trusted=1","remote_addr":"127.0.0.1:8443","bytes":812,"duration_ms":90}
```
条件：仅在隔离靶场运行；`stderr` 重定向到仅当前用户可读写的临时文件，结束删除，不提交入库；每行可用 `jq -c .` 校验；时间戳、字节数与摘要为示意值。
检测/噪声：这是程序自产日志，不是系统遥测；`err` 只含 `E_*` 短码与错误码/链状态，不含口令、私钥或证书全文；B 方式以 `event=tls.override_enabled` 与 `verify.override_result`、`level=WARN` 为显著线索。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 配置校验通过；A 方式严格校验通过并收到 200/204；B 方式握手成功、链状态已记录且收到 200/204 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、缺值、`--c2-port` 越界、`--mode` 非枚举；`ca_name`/`c2_host` 格式非法；B 方式用于非回环/私网/`.test` 主机；口令长度/字符集非法；显式 `--config`/`CSKF_CONFIG` 不存在；HTTP 400/404 |
| 2 | `E_NET` / `E_TIMEOUT` / `E_RATE_LIMIT` / `E_INTERNAL` | 连接被拒/重置、DNS 失败、WinHTTP 打开/发送/接收非安全类失败；`ERROR_WINHTTP_TIMEOUT(12002)`；HTTP 429/5xx；默认配置读取打开失败（非拒绝访问）等内部错误 |
| 3 | `E_VERIFY` / `E_JSON` / `E_FRAME` / `E_FRAG` | 12175 `ERROR_WINHTTP_SECURE_FAILURE`；A 方式链不受信任、策略失败、颁发者与 `<CA_NAME>` 不符或 SAN 不匹配；`WinHttpQueryOption` 取证书失败；`CertGetCertificateChain`/策略 API 调用失败；JSON 语法/BOM/非 UTF-8/重复键/超 1 MiB/空文件；数值字段类型不符；HTTP 409/413 |
| 4 | `E_PERM` / `E_AUTH` | 配置文件被拒访问；HTTP 401/403 |

合并顺序与边界：默认 `./cskf.json` 不存在时跳过文件层并记 `config.missing` WARN；显式指定路径不存在退出 1，拒绝访问退出 4；JSON 语法错误、BOM、非 UTF-8、重复键、尾随内容、顶层非对象、超 1 MiB 或空文件退出 3（`E_JSON`）；字符串/数字类型不符退出 3（`E_VERIFY`）；环境变量 `CSKF_C2_PORT` 非十进制整数退出 3（`E_VERIFY`）；数值越界、格式非法或 B 方式主机范围不符退出 1（`E_ARG`）。

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS 自签测试CA与校验.cpp winhttp.lib crypt32.lib`（MSVC 19.3x（VS 2022 17.x）x64 开发者命令提示符；Windows SDK 10.0.22621；输出 `自签测试CA与校验.exe`，只存源码，不提交 `.exe`/`.obj`。）
校验：`自签测试CA与校验.exe --selftest`（只读配置校验，不打开网络句柄）；`jq -e . cskf.json >/dev/null`；`openssl verify -CAfile ./certs/ca.crt ./certs/server.crt ./certs/client.crt`；`jq -c .` 可逐行校验日志。

## 代码单元

源码按职责分为 13 段；下方每段依次给出解析、代码块与 `条件：`/`检测/噪声：` 两行。各段按源码顺序拼合（去掉各块首行段标注注释）即为完整可编译的单文件 `自签测试CA与校验.cpp`。

### 1. 文件头、编译期默认宏、常量与错误类型

本段给出 `自签测试CA与校验.cpp` 的用途、编译前提、头文件集合、`winhttp.lib`/`crypt32.lib` 依赖、三个用于隔离靶场的编译期默认宏、全局常量与 `CardError`/日志组件名。所有真实主机、口令与私钥都不在源码中；`kMaxLogMsg` 与 `kMaxConfigBytes` 对应 D02 对日志单行 256 字节与配置 1 MiB 的上限。

```cpp
// 自签测试CA与校验.cpp 第 1/13 段：文件头、编译期默认宏、常量和错误类型
// 自签测试CA与校验.cpp —— R-C2X-57 自签测试 CA 与 WinHTTP 证书校验（仅隔离靶场）
// 用途：连接自建 HTTPS 测试服务，按严格信任（A）或仅靶场安全标志覆盖（B）完成握手，
//       发送后取 WINHTTP_OPTION_SERVER_CERT_CONTEXT，用 CertGetCertificateChain 与
//       CertVerifyCertificateChainPolicy 判定链状态并输出 JSON Lines 日志。
// 依赖：C++17、MSVC 19.3x x64、Windows SDK 10.0.22621、winhttp.lib、crypt32.lib。
// 边界：仅本地回环/隔离靶场与自建 CA；不关闭公共站点校验；不写真实域名、密钥与凭据。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：WinHTTP 5.1 与证书链 API 基线
#endif
#include <windows.h>
#include <winhttp.h>
#include <wincrypt.h>
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <string>
#include <utility>
#include <vector>
#pragma comment(lib, "winhttp.lib")
#pragma comment(lib, "crypt32.lib")
// 编译期默认宏只指向回环与虚构测试值；真实主机、密码与私钥不得写入源码。
#ifndef CSKF_CA_NAME_DEFAULT
#define CSKF_CA_NAME_DEFAULT "cskf-lab-test-ca"
#endif
#ifndef CSKF_C2_HOST_DEFAULT
#define CSKF_C2_HOST_DEFAULT "127.0.0.1"
#endif
#ifndef CSKF_C2_PORT_DEFAULT
#define CSKF_C2_PORT_DEFAULT 8443
#endif
namespace {
constexpr size_t kMaxConfigBytes = 1048576;  // D02：配置文件上限 1 MiB
constexpr size_t kMaxLogMsg = 256;           // D02：msg/err 单行上限 256 字节
constexpr DWORD kResolveTimeoutMs = 5000, kConnectTimeoutMs = 5000;
constexpr DWORD kSendTimeoutMs = 10000, kReceiveTimeoutMs = 15000;
constexpr long long kMaxDrainBodyBytes = 16384;  // 只需确认 HTTP 响应可读，限制排空量
// CardError：携带 D02 第 5.1 节退出码（0–4）与第 5.2 节错误短码，由 main 统一写 fatal 日志。
struct CardError : std::exception {
    int code;
    std::string shortCode;
    std::string detail;
    CardError(int c, std::string sc, std::string d)
        : code(c), shortCode(std::move(sc)), detail(std::move(d)) {}
    const char* what() const noexcept override { return detail.c_str(); }
};
// 本卡日志固定组件名，小写字母、数字与连字符，便于按 component 过滤。
const char* kComponent = "cert-verify";
```
条件：见卡头前提；本段另需以 MSVC 19.3x x64、Windows SDK 10.0.22621 编译并链接 `winhttp.lib`、`crypt32.lib`；默认宏只取回环测试值。
检测/噪声：无独立行为；本段只有编译期声明与静态数据，不创建句柄、不写文件、不发起网络连接。

### 2. JSON Lines 日志与宽字符/十六进制辅助

本段实现 D02 第 4 节 JSON Lines 日志 `emitLog`（固定字段 `ts`/`level`/`component`/`event`/`session_id`/`task_id`/`rc`/`msg`，可选 `err`/`remote_addr`/`bytes`/`duration_ms`），以及日志转义 `jsonEscape`、按 UTF-8 边界截断 `clipUtf8`、UTC 时间戳 `utcNow`、状态码十六进制 `hex32`、Win32 错误文本 `winErr` 与 UTF-8/UTF-16 转换 `toWide`/`wideToUtf8`。日志不含口令、私钥或证书全文。

```cpp
// 自签测试CA与校验.cpp 第 2/13 段：JSON Lines 日志与宽字符/十六进制辅助
// toLowerAscii：仅把 ASCII 大写字母转小写，用于主机名/CN 大小写无关比较。
std::string toLowerAscii(const std::string& s) {
    std::string out = s;
    for (char& c : out) if (c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');
    return out;
}
// equalsIgnoreCase：两侧转 ASCII 小写后比较，不改变原字符串。
bool equalsIgnoreCase(const std::string& a, const std::string& b) {
    return toLowerAscii(a) == toLowerAscii(b);
}
// jsonEscape：按 RFC 8259 转义引号、反斜杠与 C0 控制字符，输出不含外层引号。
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
// utcNow：GetSystemTime 返回 UTC，生成 RFC 3339 毫秒时间戳（带 Z）。
std::string utcNow() {
    SYSTEMTIME st{};
    GetSystemTime(&st);
    char b[40];
    std::snprintf(b, sizeof(b), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    return b;
}
// hex32：DWORD 状态码输出为 8 位小写十六进制，用于链状态与策略错误记录。
std::string hex32(DWORD v) {
    char b[16];
    std::snprintf(b, sizeof(b), "0x%08lx", static_cast<unsigned long>(v));
    return b;
}
// winErr：把 Win32 或 WinHTTP 错误码格式化为固定英文文本，避免系统消息本地化差异。
std::string winErr(DWORD e) {
    char b[64];
    std::snprintf(b, sizeof(b), "Win32 error %lu", static_cast<unsigned long>(e));
    return b;
}
// emitLog：向 stderr 写单行 D02 第 4 节 JSON Lines；固定字段必出，可选字段按需省略。
void emitLog(const char* level, const char* event, int rc, const std::string& msg,
             const std::string& err = std::string(), const std::string& remote = std::string(),
             long long bytes = -1, long long durationMs = -1) {
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + level +
        "\",\"component\":\"" + kComponent + "\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(clipUtf8(msg, kMaxLogMsg)) + "\"";
    if (!err.empty()) line += ",\"err\":\"" + jsonEscape(clipUtf8(err, kMaxLogMsg)) + "\"";
    if (!remote.empty()) line += ",\"remote_addr\":\"" + jsonEscape(clipUtf8(remote, kMaxLogMsg)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    line += "}";
    std::fwrite(line.data(), 1, line.size(), stderr);
    std::fputc('\n', stderr);
    std::fflush(stderr);
}
// toWide：UTF-8 转 UTF-16LE 供 WinHTTP/证书 API 使用；非法或空输入返回空串。
std::wstring toWide(const std::string& s) {
    if (s.empty()) return std::wstring();
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(),
                                static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return std::wstring();
    std::wstring w(static_cast<size_t>(n), L'\0');
    if (!MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(),
                             static_cast<int>(s.size()), &w[0], n)) return std::wstring();
    return w;
}
// wideToUtf8：UTF-16LE 转 UTF-8，用于把证书主题、颁发者与 SAN 写入日志。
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
检测/噪声：无独立系统行为；随主流程（配置加载、握手验证、自检）触发；不输出令牌、口令与证书私钥。

### 3. UTF-8 校验与 JSON 读取器（字符串/数字）

本段先按 RFC 3629 校验整个配置文本的 UTF-8 合法性，再定义最小严格 JSON 读取器 `JsonReader` 的值类型 `JVal` 及字符串、数字词法解析：字符串解码 `\"`/`\\`/`\/`/控制转义与 `\uXXXX`（含代理对、拒绝 NUL 与孤立代理项），数字按 RFC 8259 拒绝前导零、空小数与空指数。失败统一由上层归 `E_JSON`（语法）或 `E_VERIFY`（后续字段类型）。

```cpp
// 自签测试CA与校验.cpp 第 3/13 段：UTF-8 校验与 JSON 读取器（字符串/数字）
// validUtf8：按 RFC 3629 校验完整 UTF-8，拒绝截断序列、过长编码、代理项与超范围码点。
bool validUtf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 :
                   (c & 0xF8) == 0xF0 ? 4 : 0;
        if (!n || i + n > s.size()) return false;
        for (size_t k = 1; k < n; ++k)
            if ((static_cast<unsigned char>(s[i + k]) & 0xC0) != 0x80) return false;
        unsigned int cp = c & (0x7F >> n);
        for (size_t k = 1; k < n; ++k)
            cp = (cp << 6) | (static_cast<unsigned char>(s[i + k]) & 0x3F);
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) || (n == 4 && cp < 0x10000) ||
            cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += n;
    }
    return true;
}
// JVal：顶层字段值类型；isString/isNumber 区分 JSON 字符串与数字，类型不符时归 E_VERIFY。
struct JVal {
    bool isString = false;
    bool isNumber = false;
    std::string text;
};
// JsonReader：RFC 8259 严格子集解析器；持有文本引用，拒绝 BOM 由调用方完成，
// 拒绝重复键、尾随内容、非对象顶层、超深嵌套与非法转义。
class JsonReader {
public:
    explicit JsonReader(const std::string& text) : s_(text) {}
    bool parseRootObject(std::vector<std::pair<std::string, JVal>>& out, std::string& why);
private:
    const std::string& s_;
    size_t p_ = 0;
    int depth_ = 0;
    // ws：跳过 RFC 8259 允许的四种空白（空格、制表、回车、换行），不吞其他字符。
    void ws() { while (p_ < s_.size() && (s_[p_] == ' ' || s_[p_] == '\t' || s_[p_] == '\r' || s_[p_] == '\n')) ++p_; }
    // hex4：读取 4 位十六进制码元用于 \uXXXX；不足 4 位或非十六进制返回 false。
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
    // appendUtf8：把已校验码点编码为 1–4 字节 UTF-8 追加到 out。
    static void appendUtf8(std::string& out, unsigned int cp) {
        unsigned int n = cp <= 0x7F ? 1 : cp <= 0x7FF ? 2 : cp <= 0xFFFF ? 3 : 4;
        for (unsigned int k = 1; k < n; ++k)
            out += static_cast<char>(0x80 | ((cp >> (6 * (n - 1 - k))) & 0x3F));
        out += static_cast<char>((n == 1 ? 0 : (0xFF << (8 - n)) & 0xFF) | (cp >> (6 * (n - 1))));
    }
    // parseString：解析双引号字符串并解码转义；拒绝控制字符、NUL 与孤立代理项。
    bool parseString(std::string& out) {
        out.clear();
        if (p_ >= s_.size() || s_[p_] != '"') return false;
        ++p_;
        while (p_ < s_.size()) {
            unsigned char c = static_cast<unsigned char>(s_[p_++]);
            if (c == '"') return true;
            if (c < 0x20) return false;
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (p_ >= s_.size()) return false;
            char e = s_[p_++];
            switch (e) {
                case '"': out += '"'; break;
                case '\\': out += '\\'; break;
                case '/': out += '/'; break;
                case 'b': out += '\b'; break;
                case 'f': out += '\f'; break;
                case 'n': out += '\n'; break;
                case 'r': out += '\r'; break;
                case 't': out += '\t'; break;
                case 'u': {
                    unsigned int cp = 0;
                    if (!hex4(cp) || cp == 0) return false;
                    if (cp >= 0xD800 && cp <= 0xDBFF) {
                        if (p_ + 2 > s_.size() || s_[p_] != '\\' || s_[p_ + 1] != 'u') return false;
                        p_ += 2;
                        unsigned int lo = 0;
                        if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;
                    appendUtf8(out, cp);
                    break;
                }
                default: return false;
            }
        }
        return false;
    }
    // parseNumber：按 RFC 8259 校验数值词法并返回原文；禁止前导零、孤立小数与空指数。
    bool parseNumber(std::string& lexeme) {
        size_t start = p_;
        if (p_ < s_.size() && s_[p_] == '-') ++p_;
        if (p_ >= s_.size()) return false;
        if (s_[p_] == '0') ++p_;
        else if (s_[p_] >= '1' && s_[p_] <= '9') {
            while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_;
        } else return false;
        if (p_ < s_.size() && s_[p_] == '.') {
            ++p_;
            if (p_ >= s_.size() || s_[p_] < '0' || s_[p_] > '9') return false;
            while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_;
        }
        if (p_ < s_.size() && (s_[p_] == 'e' || s_[p_] == 'E')) {
            ++p_;
            if (p_ < s_.size() && (s_[p_] == '+' || s_[p_] == '-')) ++p_;
            if (p_ >= s_.size() || s_[p_] < '0' || s_[p_] > '9') return false;
            while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') ++p_;
        }
        lexeme = s_.substr(start, p_ - start);
        return true;
    }
    // literal：匹配 true/false/null 字面量；不匹配时不推进游标，交给上层报语法错误。
    bool literal(const char* lit) {
        size_t n = std::strlen(lit);
        if (s_.compare(p_, n, lit) != 0) return false;
        p_ += n;
        return true;
    }
    bool parseValue(JVal* out, std::string& why);
};
```
条件：见卡头前提；本段另需配置文本已由调用方限制 ≤1 MiB 且清除 UTF-8 BOM；`JsonReader` 持有文本引用，解析期间文本不可修改。
检测/噪声：无独立行为；纯内存解析，随配置加载流程触发，不产生网络、文件或内存保护事件。

### 4. JSON 值解析、重复键拒绝与顶层对象提取

本段实现 `parseValue` 与 `parseRootObject`：递归解析对象、数组、字符串、数字与 `true`/`false`/`null`，对象内拒绝重复键、嵌套深度上限 64；顶层必须是对象，解析结束后拒绝尾随内容。`c2_port` 等字段的类型判断留给配置合并层（`isString`/`isNumber`）。

```cpp
// 自签测试CA与校验.cpp 第 4/13 段：JSON 值解析、重复键拒绝与顶层对象提取
// parseValue：解析任意 JSON 值；out 非空时仅对字符串/数字回填值与类型；嵌套对象拒绝重复键。
bool JsonReader::parseValue(JVal* out, std::string& why) {
    if (++depth_ > 64) { --depth_; why = "nesting depth exceeds 64"; return false; }
    ws();
    bool ok = false;
    if (p_ >= s_.size()) {
        why = "unexpected end of JSON";
    } else if (s_[p_] == '{') {
        ++p_; ws();
        std::vector<std::string> keys;
        if (p_ < s_.size() && s_[p_] == '}') { ++p_; ok = true; }
        else {
            ok = true;
            for (;;) {
                ws();
                std::string key;
                if (!parseString(key)) { why = "object key expected"; ok = false; break; }
                bool dup = false;
                for (const auto& k : keys) if (k == key) { dup = true; break; }
                if (dup) { why = "duplicate key: " + key; ok = false; break; }
                keys.push_back(key); ws();
                if (p_ >= s_.size() || s_[p_] != ':') { why = "colon expected"; ok = false; break; }
                ++p_; ws();
                if (!parseValue(nullptr, why)) { ok = false; break; }
                ws();
                if (p_ >= s_.size()) { why = "unterminated object"; ok = false; break; }
                if (s_[p_] == ',') { ++p_; continue; }
                if (s_[p_] == '}') { ++p_; break; }
                why = "comma or closing brace expected"; ok = false; break;
            }
        }
    } else if (s_[p_] == '[') {
        ++p_; ws();
        if (p_ < s_.size() && s_[p_] == ']') { ++p_; ok = true; }
        else {
            ok = true;
            for (;;) {
                ws();
                if (!parseValue(nullptr, why)) { ok = false; break; }
                ws();
                if (p_ >= s_.size()) { why = "unterminated array"; ok = false; break; }
                if (s_[p_] == ',') { ++p_; continue; }
                if (s_[p_] == ']') { ++p_; break; }
                why = "comma or closing bracket expected"; ok = false; break;
            }
        }
    } else if (s_[p_] == '"') {
        std::string v;
        if (!parseString(v)) why = "invalid string literal";
        else { if (out) { out->isString = true; out->text = std::move(v); } ok = true; }
    } else if (s_[p_] == '-' || (s_[p_] >= '0' && s_[p_] <= '9')) {
        std::string v;
        if (!parseNumber(v)) why = "invalid number literal";
        else { if (out) { out->isNumber = true; out->text = std::move(v); } ok = true; }
    } else if (literal("true") || literal("false") || literal("null")) {
        ok = true;
    } else {
        why = "unexpected JSON token";
    }
    --depth_;
    return ok;
}
// parseRootObject：要求顶层为对象，收集键值并全局拒绝重复键，结束后拒绝尾随内容。
bool JsonReader::parseRootObject(std::vector<std::pair<std::string, JVal>>& out, std::string& why) {
    out.clear();
    ws();
    if (p_ >= s_.size() || s_[p_] != '{') { why = "top-level JSON object required"; return false; }
    ++p_; ws();
    if (p_ < s_.size() && s_[p_] == '}') {
        ++p_; ws();
        if (p_ != s_.size()) { why = "trailing content after JSON object"; return false; }
        return true;
    }
    for (;;) {
        ws();
        std::string key;
        if (!parseString(key)) { why = "object key expected"; return false; }
        for (const auto& kv : out) if (kv.first == key) { why = "duplicate key: " + key; return false; }
        ws();
        if (p_ >= s_.size() || s_[p_] != ':') { why = "colon expected"; return false; }
        ++p_; ws();
        JVal v;
        if (!parseValue(&v, why)) return false;
        out.emplace_back(key, std::move(v));
        ws();
        if (p_ >= s_.size()) { why = "unterminated root object"; return false; }
        if (s_[p_] == ',') { ++p_; continue; }
        if (s_[p_] == '}') { ++p_; break; }
        why = "comma or closing brace expected"; return false;
    }
    ws();
    if (p_ != s_.size()) { why = "trailing content after JSON object"; return false; }
    return true;
}
```
条件：见卡头前提；本段另需顶层输入为对象且已通过 UTF-8 与 BOM 校验；解析游标与深度状态只在本段对象生命周期内有效。
检测/噪声：无独立行为；纯内存语法校验，随主流程（配置合并）触发，不产生文件、注册表或网络事件。

### 5. 选项结构、参数解析与主机/占位符格式校验

本段定义命令行 `Options` 与 `parseArgs`（`--config`、`--ca-name`、`--c2-host`、`--c2-port`、`--mode strict|lab-override`、`--selftest`、`--help`），以及配置格式和边界校验辅助：十进制无符号解析 `parseU64Dec`、D02 host 格式 `validHost`、测试 CA 名 `validCaName`、IPv4 解析 `parseIpv4Octets`、B 方式主机范围 `isLabOnlyHost`（仅 `127.0.0.0/8`、`10/8`、`172.16/12`、`192.168/16`、`localhost`、`::1`、`.test`）、错误短码到退出码映射 `exitCodeOf`。`--mode lab-override` 只能显式从命令行给出，避免配置层静默关闭校验。

```cpp
// 自签测试CA与校验.cpp 第 5/13 段：选项结构、参数解析与主机/占位符格式校验
struct Options {
    std::string configPath, caName, c2Host;
    bool explicitConfig = false, cliCaName = false, cliC2Host = false, cliC2Port = false;
    uint16_t c2Port = 0;
    bool labOverride = false;  // 仅 --mode lab-override 显式开启，配置文件不能隐式开启
    bool selftest = false;
};
// parseU64Dec：仅接受十进制数字字符并检查溢出；空串、符号、前导空格与小数均拒绝。
bool parseU64Dec(const char* s, uint64_t& out) {
    if (!s || !*s) return false;
    uint64_t v = 0;
    for (const char* p = s; *p; ++p) {
        if (*p < '0' || *p > '9') return false;
        uint64_t d = static_cast<uint64_t>(*p - '0');
        if (v > (0xFFFFFFFFFFFFFFFFULL - d) / 10) return false;
        v = v * 10 + d;
    }
    out = v;
    return true;
}
// validHost：D02 host 格式（1–253 字符，仅字母数字点连字符，首尾不为点/连字符，无连续点）。
bool validHost(const std::string& h) {
    if (h == "::1") return true;  // 仅回环 IPv6 字面量；其余 IPv6 需在靶场按实际配置扩展
    if (h.empty() || h.size() > 253 || h.front() == '.' || h.back() == '.' ||
        h.front() == '-' || h.back() == '-' || h.find("..") != std::string::npos) return false;
    for (unsigned char c : h) {
        bool ok = (c >= '0' && c <= '9') || (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || c == '.' || c == '-';
        if (!ok) return false;
    }
    return true;
}
// validCaName：测试根 CA 的 CN 占位符，1–64 字符，只允许字母数字与 . _ -。
bool validCaName(const std::string& n) {
    if (n.empty() || n.size() > 64) return false;
    for (unsigned char c : n) {
        bool ok = (c >= '0' && c <= '9') || (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || c == '.' || c == '_' || c == '-';
        if (!ok) return false;
    }
    return true;
}
// parseIpv4Octets：严格解析点分十进制 IPv4 为 4 字节；越界、缺段或多余字符返回 false。
bool parseIpv4Octets(const std::string& s, unsigned char out[4]) {
    size_t pos = 0;
    for (int i = 0; i < 4; ++i) {
        size_t start = pos;
        unsigned int v = 0;
        while (pos < s.size() && s[pos] >= '0' && s[pos] <= '9') {
            if (pos - start >= 3) return false;
            v = v * 10 + static_cast<unsigned int>(s[pos] - '0');
            ++pos;
        }
        if (pos == start || v > 255) return false;
        out[i] = static_cast<unsigned char>(v);
        if (i < 3) {
            if (pos >= s.size() || s[pos] != '.') return false;
            ++pos;
        }
    }
    return pos == s.size();
}
// isLabOnlyHost：B 方式覆盖校验只允许本机回环、RFC 1918 私网、localhost 与 .test 保留域。
bool isLabOnlyHost(const std::string& h) {
    std::string l = toLowerAscii(h);
    if (l == "localhost" || l == "::1") return true;
    if (l.size() > 5 && l.compare(l.size() - 5, 5, ".test") == 0) return true;
    unsigned char ip[4] = {};
    if (!parseIpv4Octets(l, ip)) return false;
    if (ip[0] == 127 || ip[0] == 10) return true;
    if (ip[0] == 172 && ip[1] >= 16 && ip[1] <= 31) return true;
    if (ip[0] == 192 && ip[1] == 168) return true;
    return false;
}
// exitCodeOf：D02 第 5.1 节短码到退出码分类，用于 HTTP 状态码兜底与日志字段。
int exitCodeOf(const char* sc) {
    if (!std::strcmp(sc, "E_ARG") || !std::strcmp(sc, "E_NOT_FOUND")) return 1;
    if (!std::strcmp(sc, "E_VERIFY") || !std::strcmp(sc, "E_FRAME") || !std::strcmp(sc, "E_JSON") ||
        !std::strcmp(sc, "E_VERSION") || !std::strcmp(sc, "E_TYPE") || !std::strcmp(sc, "E_FRAG")) return 3;
    if (!std::strcmp(sc, "E_PERM") || !std::strcmp(sc, "E_AUTH")) return 4;
    return 2;  // E_NET/E_TIMEOUT/E_RATE_LIMIT/E_INTERNAL
}
// usage：打印本卡命令行；密码不入命令行，只经环境变量或未入库配置文件注入。
void usage() {
    std::printf("signed test CA & WinHTTP certificate verification (R-C2X-57, lab only)\n"
                "  --config <file>     JSON config (CLI > CSKF_* > JSON > macro)\n"
                "  --ca-name <name>    expected test root CA CN\n"
                "  --c2-host <host>    test server host passed to WinHttpConnect (SNI)\n"
                "  --c2-port <port>    1..65535\n"
                "  --mode <strict|lab-override>  strict=OS trust store; lab-override=lab-only flags\n"
                "  --selftest          validate config only; no network connection\n"
                "  --help              print this message\n");
}
// parseArgs：扫描 argv；未知参数、缺值、端口越界或模式非法统一抛 E_ARG(1)。
Options parseArgs(int argc, char** argv) {
    Options o;
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        // need：读取当前选项的下一个 argv 值；缺值立即按 E_ARG(1) 拒绝。
        auto need = [&](const char* name) -> std::string {
            if (i + 1 >= argc) throw CardError(1, "E_ARG", std::string(name) + " requires a value");
            return argv[++i];
        };
        if (a == "--help") { usage(); std::exit(0); }
        else if (a == "--selftest") o.selftest = true;
        else if (a == "--config") { o.configPath = need("--config"); o.explicitConfig = true; }
        else if (a == "--ca-name") { o.caName = need("--ca-name"); o.cliCaName = true; }
        else if (a == "--c2-host") { o.c2Host = need("--c2-host"); o.cliC2Host = true; }
        else if (a == "--c2-port") {
            std::string v = need("--c2-port");
            uint64_t n = 0;
            if (!parseU64Dec(v.c_str(), n) || n < 1 || n > 65535)
                throw CardError(1, "E_ARG", "--c2-port must be an integer in 1..65535");
            o.c2Port = static_cast<uint16_t>(n);
            o.cliC2Port = true;
        } else if (a == "--mode") {
            std::string v = need("--mode");
            if (v == "strict") o.labOverride = false;
            else if (v == "lab-override") o.labOverride = true;
            else throw CardError(1, "E_ARG", "--mode must be strict or lab-override");
        } else {
            throw CardError(1, "E_ARG", "unknown argument: " + a);
        }
    }
    return o;
}
```
条件：见卡头前提；`--help` 直接退出 0；`--mode strict` 为默认；B 方式主机限制在 `loadConfig` 再次核验；未知参数、缺值与端口越界在建立任何句柄前以 1 退出。
检测/噪声：无独立行为；命令行解析与格式校验为纯内存操作，不发起网络连接；`--help` 只向 `stdout` 打印用法。

### 6. 配置文件读取（≤1 MiB、UTF-8 无 BOM）

本段 `readConfigText` 按 Windows 宽字符路径打开 `--config`/`CSKF_CONFIG`/默认 `./cskf.json`，分块读取并限制 1 MiB；显式指定但文件不存在退出 1（`E_ARG`），默认文件不存在只记 `config.missing` WARN 并跳过文件层；拒绝访问退出 4（`E_PERM`）；空文件、UTF-8 BOM、非法 UTF-8、超限退出 3（`E_JSON`）。`Config` 结构保存四层合并后的四项值与模式开关。

```cpp
// 自签测试CA与校验.cpp 第 6/13 段：配置文件读取（≤1 MiB、UTF-8 无 BOM）
struct Config {
    std::string caName, c2Host, testCertPassword;
    uint16_t c2Port = 0;
    bool labOverride = false;
};
// readConfigText：按路径读取 JSON 文本；loaded 表示文件层是否实际加载。
// 显式路径缺失 E_ARG(1)、访问被拒 E_PERM(4)、读取失败 E_INTERNAL(2)、
// 超 1 MiB/空文件/BOM/非法 UTF-8 归 E_JSON(3)；默认文件缺失只记 WARN 并跳过。
std::string readConfigText(const std::string& path, bool explicitConfig, bool& loaded) {
    loaded = false;
    std::wstring wpath = toWide(path);
    if (wpath.empty()) throw CardError(1, "E_ARG", "config path is empty or not valid UTF-8");
    HANDLE h = CreateFileW(wpath.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (explicitConfig) throw CardError(1, "E_ARG", "explicit config file not found");
            emitLog("WARN", "config.missing", 0, "default config missing; file layer skipped");
            return std::string();
        }
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read access denied");
        throw CardError(2, "E_INTERNAL", "config open failed: " + winErr(e));
    }
    std::string text;
    char buf[4096];
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
            DWORD e = GetLastError();
            CloseHandle(h);
            if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read access denied");
            throw CardError(2, "E_INTERNAL", "config read failed: " + winErr(e));
        }
        if (got == 0) break;
        if (text.size() + got > kMaxConfigBytes) {
            CloseHandle(h);
            throw CardError(3, "E_JSON", "config exceeds 1 MiB");
        }
        text.append(buf, got);
    }
    CloseHandle(h);
    loaded = true;
    if (text.empty()) throw CardError(3, "E_JSON", "config file is empty");
    if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
        static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF)
        throw CardError(3, "E_JSON", "UTF-8 BOM is not allowed");
    if (!validUtf8(text)) throw CardError(3, "E_JSON", "config is not valid UTF-8");
    return text;
}
```
条件：见卡头前提；默认配置路径按 `--config` > `CSKF_CONFIG` > `./cskf.json`；显式指定但不存在退出 1，默认文件不存在跳过文件层；脚本/日志不打印配置原文。
检测/噪声：`CreateFileW`/`ReadFile` 读取配置属调用方受控目录的文件访问，可能留下 Sysmon 11（FileCreate，若为新建）或对象访问审计；`config.missing` 只记 WARN，不含路径内容。

### 7. 四层配置合并、类型校验与日志脱敏

本段 `loadConfig` 完成四层合并：命令行（`--ca-name`/`--c2-host`/`--c2-port`）> `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏；`<TEST_CERT_PASSWORD>` 仅从 `CSKF_TEST_CERT_PASSWORD` 或 JSON `test_cert_password` 读取（禁止命令行与宏），只校验 12–128 个可打印非空格 ASCII 并在日志写 `***/empty`。JSON 字符串/数字类型不符按 D02 退出 3（`E_VERIFY`）；未知字段忽略并记一次 WARN；格式/范围不符退出 1（`E_ARG`）；最后对 B 方式复核 `isLabOnlyHost`。

```cpp
// 自签测试CA与校验.cpp 第 7/13 段：四层配置合并、类型校验与日志脱敏
// findField：在顶层字段表中查找键；未出现返回 nullptr，用于区分缺失与空值。
const JVal* findField(const std::vector<std::pair<std::string, JVal>>& fields, const char* key) {
    for (const auto& kv : fields) if (kv.first == key) return &kv.second;
    return nullptr;
}
// loadConfig：按 D02 第 6 节优先级合并：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期宏。
// passwordSet 输出测试证书口令是否提供；口令只校验与脱敏，不写入日志与源码。
Config loadConfig(const Options& o, bool& passwordSet) {
    passwordSet = false;
    std::string path = o.configPath;
    bool explicitCfg = o.explicitConfig;
    if (path.empty()) {
        const char* envCfg = std::getenv("CSKF_CONFIG");
        if (envCfg && *envCfg) { path = envCfg; explicitCfg = true; }
        else path = "./cskf.json";
    }
    bool loaded = false;
    std::string text = readConfigText(path, explicitCfg, loaded);
    std::vector<std::pair<std::string, JVal>> fields;
    if (loaded) {
        JsonReader reader(text);
        std::string why;
        if (!reader.parseRootObject(fields, why))
            throw CardError(3, "E_JSON", "invalid config JSON: " + why);
        std::string unknown;
        for (const auto& kv : fields) {
            if (kv.first == "ca_name" || kv.first == "c2_host" || kv.first == "c2_port" || kv.first == "test_cert_password") continue;
            if (!unknown.empty()) unknown += ",";
            unknown += kv.first;
        }
        if (!unknown.empty())
            emitLog("WARN", "config.unknown_fields", 0, "unknown config fields ignored: " + unknown);
    }
    std::string caName = CSKF_CA_NAME_DEFAULT;
    if (o.cliCaName) caName = o.caName;
    else if (const char* e = std::getenv("CSKF_CA_NAME"); e && *e) caName = e;
    else if (const JVal* v = findField(fields, "ca_name")) {
        if (!v->isString) throw CardError(3, "E_VERIFY", "ca_name must be a JSON string");
        caName = v->text;
    }
    std::string c2Host = CSKF_C2_HOST_DEFAULT;
    if (o.cliC2Host) c2Host = o.c2Host;
    else if (const char* e = std::getenv("CSKF_C2_HOST"); e && *e) c2Host = e;
    else if (const JVal* v = findField(fields, "c2_host")) {
        if (!v->isString) throw CardError(3, "E_VERIFY", "c2_host must be a JSON string");
        c2Host = v->text;
    }
    uint64_t port = CSKF_C2_PORT_DEFAULT;
    if (o.cliC2Port) port = o.c2Port;
    else if (const char* e = std::getenv("CSKF_C2_PORT"); e && *e) {
        if (!parseU64Dec(e, port)) throw CardError(3, "E_VERIFY", "CSKF_C2_PORT must be an unsigned integer");
    } else if (const JVal* v = findField(fields, "c2_port")) {
        if (!v->isNumber) throw CardError(3, "E_VERIFY", "c2_port must be a JSON number");
        if (!parseU64Dec(v->text.c_str(), port)) throw CardError(3, "E_VERIFY", "c2_port must be a decimal integer");
    }
    if (port < 1 || port > 65535) throw CardError(1, "E_ARG", "c2_port out of range 1..65535");
    std::string pwd;
    if (const char* e = std::getenv("CSKF_TEST_CERT_PASSWORD"); e && *e) pwd = e;
    else if (const JVal* v = findField(fields, "test_cert_password")) {
        if (!v->isString) throw CardError(3, "E_VERIFY", "test_cert_password must be a JSON string");
        pwd = v->text;
    }
    if (!validCaName(caName)) throw CardError(1, "E_ARG", "ca_name format invalid (1..64 of [A-Za-z0-9._-])");
    if (!validHost(c2Host)) throw CardError(1, "E_ARG", "c2_host format invalid");
    if (o.labOverride && !isLabOnlyHost(c2Host))
        throw CardError(1, "E_ARG", "lab-override is allowed only for loopback/private/.test hosts");
    if (!pwd.empty()) {
        if (pwd.size() < 12 || pwd.size() > 128)
            throw CardError(1, "E_ARG", "test_cert_password length must be 12..128");
        for (unsigned char c : pwd)
            if (c < 0x21 || c > 0x7E)
                throw CardError(1, "E_ARG", "test_cert_password must be printable non-space ASCII");
        passwordSet = true;
    }
    Config cfg;
    cfg.caName = caName;
    cfg.c2Host = c2Host;
    cfg.c2Port = static_cast<uint16_t>(port);
    cfg.testCertPassword = pwd;
    cfg.labOverride = o.labOverride;
    // 日志只记录脱敏后的密码状态与配置摘要，不输出配置文件原文与口令。
    emitLog("INFO", "config.loaded", 0,
            "config loaded: mode=" + std::string(cfg.labOverride ? "lab-override" : "strict") +
            " ca_name=" + cfg.caName + " c2_host=" + cfg.c2Host +
            " c2_port=" + std::to_string(cfg.c2Port) +
            " test_cert_password=" + std::string(passwordSet ? "***" : "empty"));
    return cfg;
}
```
条件：见卡头前提；`--mode lab-override` 遇非回环/私网/localhost/`*.test` 主机退出 1；`<TEST_CERT_PASSWORD>` 若提供须 12–128 个 `0x21–0x7E` 字符，缺失不阻断 A 方式的证书链校验与 `--selftest`。
检测/噪声：无独立系统行为；仅产生 `config.loaded`/`config.unknown_fields` 自产日志，日志中口令固定为 `***` 或 `empty`，不写口令、私钥或配置全文。

### 8. 证书名称、SAN 解码与主机名匹配

本段从 `PCCERT_CONTEXT` 读取叶证书主题、颁发者、颁发者 CN（用于比对 `<CA_NAME>`），并用 `CertFindExtension(szOID_SUBJECT_ALT_NAME2)` + `CryptDecodeObjectEx(X509_ALTERNATE_NAME)` 解码 SAN 的 DNS/IP 项；`sanMatchesHost` 把 `<C2_HOST>` 按 IP 字面量（IPv4 点分、`::1`）或 DNS 名与 SAN 逐项比对，返回结果由日志 `san_match` 输出，避免只靠 CN 判断。

```cpp
// 自签测试CA与校验.cpp 第 8/13 段：证书名称、SAN 解码与主机名匹配
// certName：取主题或颁发者的显示名/指定属性（如 CN）；失败返回空串，不抛异常。
std::string certName(PCCERT_CONTEXT cert, DWORD type, DWORD flags, void* para) {
    DWORD n = CertGetNameStringW(cert, type, flags, para, nullptr, 0);
    if (n <= 1) return std::string();
    std::vector<wchar_t> buf(n, L'\0');
    if (!CertGetNameStringW(cert, type, flags, para, buf.data(), n)) return std::string();
    return wideToUtf8(std::wstring(buf.data()));
}
// ipv4ToString：把 4 字节地址转换为点分十进制，用于 SAN IP 项与主机字面量比较。
std::string ipv4ToString(const unsigned char ip[4]) {
    char b[20];
    std::snprintf(b, sizeof(b), "%u.%u.%u.%u", ip[0], ip[1], ip[2], ip[3]);
    return b;
}
// hexBytes：把二进制摘要/地址按小写十六进制展开；IPv6 SAN 仅作观测展示，匹配 ::1 用完整字节串。
std::string hexBytes(const unsigned char* p, DWORD n) {
    static const char* H = "0123456789abcdef";
    std::string out;
    for (DWORD i = 0; i < n; ++i) {
        out += H[p[i] >> 4];
        out += H[p[i] & 0x0F];
    }
    return out;
}
struct SanInfo {
    bool hasExtension = false;
    bool decodeOk = false;
    std::vector<std::string> dns;
    std::vector<std::string> ips;
};
// readSan：定位 2.5.29.17 SAN 扩展并用 CryptDecodeObjectEx 解码 DNS/IP 项。
// 无扩展或解码失败返回已记录标记的空结构，由调用方判定 san_match=false。
SanInfo readSan(PCCERT_CONTEXT cert) {
    SanInfo san;
    if (!cert || !cert->pCertInfo) return san;
    PCERT_EXTENSION ext = CertFindExtension(szOID_SUBJECT_ALT_NAME2,
                                            cert->pCertInfo->cExtension,
                                            cert->pCertInfo->rgExtension);
    if (!ext) return san;
    san.hasExtension = true;
    CERT_ALT_NAME_INFO* alt = nullptr;
    DWORD cb = 0;
    if (!CryptDecodeObjectEx(X509_ASN_ENCODING | PKCS_7_ASN_ENCODING, X509_ALTERNATE_NAME,
                             ext->Value.pbData, ext->Value.cbData,
                             CRYPT_DECODE_ALLOC_FLAG, nullptr, &alt, &cb) || !alt)
        return san;
    for (DWORD i = 0; i < alt->cAltEntry; ++i) {
        const CERT_ALT_NAME_ENTRY& e = alt->rgAltEntry[i];
        if (e.dwAltNameChoice == CERT_ALT_NAME_DNS_NAME && e.pwszDNSName) {
            san.dns.push_back(wideToUtf8(e.pwszDNSName));
        } else if (e.dwAltNameChoice == CERT_ALT_NAME_IP_ADDRESS && e.IPAddress.pbData) {
            if (e.IPAddress.cbData == 4)
                san.ips.push_back(ipv4ToString(e.IPAddress.pbData));
            else if (e.IPAddress.cbData == 16)
                san.ips.push_back("ip6:" + hexBytes(e.IPAddress.pbData, 16));
        }
    }
    san.decodeOk = true;
    LocalFree(alt);
    return san;
}
// sanMatchesHost：按 WinHttpConnect 传入的主机名核对 SAN；IP 字面量只匹配 IP SAN，域名只匹配 DNS SAN。
bool sanMatchesHost(const SanInfo& san, const std::string& host) {
    std::string h = toLowerAscii(host);
    unsigned char ip[4] = {};
    if (parseIpv4Octets(h, ip)) {
        std::string normalized = ipv4ToString(ip);
        for (const auto& s : san.ips) if (s == normalized) return true;
        return false;
    }
    if (h == "::1") {
        std::string loop6 = "ip6:" + std::string(31, '0') + "1";
        for (const auto& s : san.ips) if (s == loop6) return true;
        return false;
    }
    for (const auto& d : san.dns) if (toLowerAscii(d) == h) return true;
    return false;
}
// sanSummary：生成简短 SAN 观测串，包含扩展标记、DNS/IP 数量与首项，便于日志定位。
std::string sanSummary(const SanInfo& san) {
    std::string s = "san_ext=" + std::string(san.hasExtension ? "1" : "0") +
                    " san_decoded=" + std::string(san.decodeOk ? "1" : "0") +
                    " dns=" + std::to_string(san.dns.size()) +
                    " ip=" + std::to_string(san.ips.size());
    if (!san.dns.empty()) s += " first_dns=" + san.dns.front();
    if (!san.ips.empty()) s += " first_ip=" + san.ips.front();
    return s;
}
```
条件：见卡头前提；叶证书由 `WinHttpQueryOption(WINHTTP_OPTION_SERVER_CERT_CONTEXT)` 提供且在 `cert` 生命周期内有效；`CryptDecodeObjectEx` 分配的内存由本段 `LocalFree` 释放；不把 SAN 项写入系统存储。
检测/噪声：无独立行为；纯内存证书解析，随握手后的链判定触发；日志仅输出证书主题、颁发者、名称 CN 与 SAN 摘要，不输出证书原文。

### 9. 证书链构建与 SSL 策略校验

本段 `verifyServerCert` 对叶证书调用 `CertGetCertificateChain`（`CERT_CHAIN_CACHE_ONLY_URL_RETRIEVAL` 保证离线，不访问 AIA/CRL），读取 `TrustStatus.dwErrorStatus`；再以 `CertVerifyCertificateChainPolicy(CERT_CHAIN_POLICY_SSL, ...)` 传入 `AUTHTYPE_SERVER` 与 `SSL_EXTRA_CERT_CHAIN_POLICY_PARA.pwszServerName=<C2_HOST>` 核对 SSL 用途、有效期、根信任与主机名。`trusted` 仅当链级错误为 0 且策略 `policyStatus.dwError` 为 0；同时返回 `issuerMatchesCa`、`sanMatchesHost` 与各错误码供日志与退出分支使用。

```cpp
// 自签测试CA与校验.cpp 第 9/13 段：CertGetCertificateChain 与 CertVerifyCertificateChainPolicy
struct VerifyResult {
    bool chainBuilt = false;
    bool policyCalled = false;
    bool policyOk = false;
    bool trusted = false;
    bool issuerMatchesCa = false;
    bool sanMatchesHost = false;
    DWORD chainErrorStatus = 0, policyError = 0;
    std::string subject, issuer, issuerCn;
    SanInfo san;
    std::string apiError;
};
// verifyServerCert：对 WinHTTP 返回的服务端叶证书建立到系统根存储的链，并以 SSL 策略
// 核对信任链、有效期、用途与主机名；同时核对颁发者 CN 是否等于占位符 <CA_NAME>。
VerifyResult verifyServerCert(PCCERT_CONTEXT cert, const Config& cfg) {
    VerifyResult r;
    r.subject = certName(cert, CERT_NAME_SIMPLE_DISPLAY_TYPE, 0, nullptr);
    r.issuer = certName(cert, CERT_NAME_SIMPLE_DISPLAY_TYPE, CERT_NAME_ISSUER_FLAG, nullptr);
    r.issuerCn = certName(cert, CERT_NAME_ATTR_TYPE, CERT_NAME_ISSUER_FLAG,
                          const_cast<char*>(szOID_COMMON_NAME));
    r.san = readSan(cert);
    r.issuerMatchesCa = !r.issuerCn.empty() && equalsIgnoreCase(r.issuerCn, cfg.caName);
    r.sanMatchesHost = sanMatchesHost(r.san, cfg.c2Host);
    CERT_CHAIN_PARA chainPara{};
    chainPara.cbSize = sizeof(chainPara);
    chainPara.RequestedUsage.dwType = USAGE_MATCH_TYPE_AND;
    LPSTR usageOid = const_cast<LPSTR>(szOID_PKIX_KP_SERVER_AUTH);
    chainPara.RequestedUsage.Usage.cUsageIdentifier = 1;
    chainPara.RequestedUsage.Usage.rgpszUsageIdentifier = &usageOid;
    PCCERT_CHAIN_CONTEXT chain = nullptr;
    // CERT_CHAIN_CACHE_ONLY_URL_RETRIEVAL：仅用本地缓存，离线靶场不访问 AIA/CRL URL。
    if (!CertGetCertificateChain(nullptr, cert, nullptr, nullptr, &chainPara,
                                 CERT_CHAIN_CACHE_ONLY_URL_RETRIEVAL, nullptr, &chain)) {
        r.apiError = "CertGetCertificateChain failed: " + winErr(GetLastError());
        return r;
    }
    r.chainBuilt = true;
    r.chainErrorStatus = chain->TrustStatus.dwErrorStatus;
    std::wstring hostW = toWide(cfg.c2Host);
    CERT_CHAIN_POLICY_PARA policyPara{};
    policyPara.cbSize = sizeof(policyPara);
    SSL_EXTRA_CERT_CHAIN_POLICY_PARA sslExtra{};
    sslExtra.cbSize = sizeof(sslExtra);
    sslExtra.dwAuthType = AUTHTYPE_SERVER;  // 服务端证书认证
    sslExtra.fdwChecks = 0;
    sslExtra.pwszServerName = hostW.empty() ? nullptr : const_cast<LPWSTR>(hostW.c_str());
    policyPara.pvExtraPolicyPara = &sslExtra;
    CERT_CHAIN_POLICY_STATUS policyStatus{};
    policyStatus.cbSize = sizeof(policyStatus);
    BOOL ok = CertVerifyCertificateChainPolicy(CERT_CHAIN_POLICY_SSL, chain, &policyPara, &policyStatus);
    r.policyCalled = true;
    if (!ok) {
        r.apiError = "CertVerifyCertificateChainPolicy failed: " + winErr(GetLastError());
    } else {
        // CERT_CHAIN_POLICY_STATUS 只给出策略错误 dwError；链级错误已在 chainErrorStatus 记录。
        r.policyError = policyStatus.dwError;
        r.policyOk = (policyStatus.dwError == 0);
    }
    r.trusted = (r.chainErrorStatus == 0) && r.policyOk;
    CertFreeCertificateChain(chain);
    return r;
}
```
条件：见卡头前提；需系统默认证书存储可读；A 方式要求测试根 CA 已导入 `Cert:\CurrentUser\Root`，否则链/策略返回未受信任状态；`CERT_CHAIN_CACHE_ONLY_URL_RETRIEVAL` 禁止 URL 检索；链句柄在本段 `CertFreeCertificateChain` 释放。
检测/噪声：无独立系统事件；均为本机证书 API 内存操作；不写证书存储、不联网取 CRL/AIA；日志 `chain.result` 仅输出状态码十六进制与 `trusted`/`policy_ok` 标记。

### 10. WinHTTP 句柄 RAII、会话建立与请求对象配置

本段用 `WinHttpHandle` 管理 `WinHttpOpen`/`WinHttpConnect`/`WinHttpOpenRequest` 返回的 `HINTERNET`（析构时 `WinHttpCloseHandle`），用 `CertHandle` 管理 `CertFreeCertificateContext`；`openSession` 以 `WINHTTP_ACCESS_TYPE_NO_PROXY` 创建直连回环会话并设置解析/连接/发送/接收超时，`connectTarget` 把 `<C2_HOST>` 传给 `WinHttpConnect`（决定 SNI），`openLabRequest` 创建 `GET /` 的 `WINHTTP_FLAG_SECURE` 请求；仅 `cfg.labOverride` 时在请求句柄上设置四种 `SECURITY_FLAG_IGNORE_*`。

```cpp
// 自签测试CA与校验.cpp 第 10/13 段：WinHTTP 句柄 RAII、会话建立与请求对象配置
// WinHttpHandle：独占 HINTERNET，移动语义转移所有权，析构统一 WinHttpCloseHandle。
struct WinHttpHandle {
    HINTERNET h = nullptr;
    explicit WinHttpHandle(HINTERNET x = nullptr) : h(x) {}
    ~WinHttpHandle() { if (h) WinHttpCloseHandle(h); }
    WinHttpHandle(const WinHttpHandle&) = delete;
    WinHttpHandle& operator=(const WinHttpHandle&) = delete;
    WinHttpHandle(WinHttpHandle&& o) noexcept : h(o.h) { o.h = nullptr; }
    WinHttpHandle& operator=(WinHttpHandle&& o) noexcept {
        if (this != &o) { if (h) WinHttpCloseHandle(h); h = o.h; o.h = nullptr; }
        return *this;
    }
};
// CertHandle：独占 WinHTTP 返回的叶证书上下文，异常与正常路径都由析构释放。
struct CertHandle {
    PCCERT_CONTEXT p = nullptr;
    ~CertHandle() { if (p) CertFreeCertificateContext(p); }
    CertHandle(const CertHandle&) = delete;
    CertHandle& operator=(const CertHandle&) = delete;
};
// openSession：创建 NO_PROXY 会话并设置四项超时；失败按网络/内部错误退出 2。
WinHttpHandle openSession(const std::string& remote) {
    WinHttpHandle sess(WinHttpOpen(L"CSKF-Lab-CertVerify/1.0", WINHTTP_ACCESS_TYPE_NO_PROXY,
                                   WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0));
    if (!sess.h) {
        DWORD e = GetLastError();
        emitLog("ERROR", "winhttp.open_failed", 2, "WinHttpOpen failed", "E_NET: " + winErr(e), remote);
        throw CardError(2, "E_NET", "WinHttpOpen failed: " + winErr(e));
    }
    if (!WinHttpSetTimeouts(sess.h, static_cast<int>(kResolveTimeoutMs), static_cast<int>(kConnectTimeoutMs),
                            static_cast<int>(kSendTimeoutMs), static_cast<int>(kReceiveTimeoutMs))) {
        DWORD e = GetLastError();
        emitLog("ERROR", "winhttp.timeout_failed", 2, "WinHttpSetTimeouts failed", "E_INTERNAL: " + winErr(e), remote);
        throw CardError(2, "E_INTERNAL", "WinHttpSetTimeouts failed: " + winErr(e));
    }
    return sess;
}
// connectTarget：WinHttpConnect 的主机名同时决定 TLS SNI（IP 字面量通常不发 SNI 扩展）。
WinHttpHandle connectTarget(HINTERNET session, const Config& cfg, const std::string& remote) {
    std::wstring hostW = toWide(cfg.c2Host);
    if (hostW.empty()) throw CardError(3, "E_VERIFY", "c2_host cannot be encoded to UTF-16");
    WinHttpHandle conn(WinHttpConnect(session, hostW.c_str(), cfg.c2Port, 0));
    if (!conn.h) {
        DWORD e = GetLastError();
        emitLog("ERROR", "winhttp.connect_failed", 2, "WinHttpConnect failed", "E_NET: " + winErr(e), remote);
        throw CardError(2, "E_NET", "WinHttpConnect failed: " + winErr(e));
    }
    return conn;
}
// openLabRequest：创建 HTTPS GET 请求；A 方式保持默认严格校验，B 方式仅在请求句柄设置覆盖标志。
WinHttpHandle openLabRequest(HINTERNET conn, const Config& cfg, const std::string& remote, DWORD& flagsOut) {
    flagsOut = 0;
    WinHttpHandle req(WinHttpOpenRequest(conn, L"GET", L"/", nullptr, WINHTTP_NO_REFERER,
                                        WINHTTP_DEFAULT_ACCEPT_TYPES, WINHTTP_FLAG_SECURE));
    if (!req.h) {
        DWORD e = GetLastError();
        emitLog("ERROR", "winhttp.request_failed", 2, "WinHttpOpenRequest failed", "E_NET: " + winErr(e), remote);
        throw CardError(2, "E_NET", "WinHttpOpenRequest failed: " + winErr(e));
    }
    if (cfg.labOverride) {
        // B 方式：仅在已确认的隔离靶场主机上设置四个忽略标志，组合后写入请求句柄。
        DWORD flags = SECURITY_FLAG_IGNORE_UNKNOWN_CA |
                      SECURITY_FLAG_IGNORE_CERT_CN_INVALID |
                      SECURITY_FLAG_IGNORE_CERT_DATE_INVALID |
                      SECURITY_FLAG_IGNORE_CERT_WRONG_USAGE;
        if (!WinHttpSetOption(req.h, WINHTTP_OPTION_SECURITY_FLAGS, &flags, sizeof(flags))) {
            DWORD e = GetLastError();
            emitLog("ERROR", "tls.override_failed", 3,
                    "WinHttpSetOption(WINHTTP_OPTION_SECURITY_FLAGS) failed",
                    "E_VERIFY: " + winErr(e), remote);
            throw CardError(3, "E_VERIFY", "security flag override failed: " + winErr(e));
        }
        flagsOut = flags;
        emitLog("WARN", "tls.override_enabled", 0,
                "lab-only SECURITY_FLAGS override applied: flags=" + hex32(flags),
                "", remote);
    }
    const wchar_t* headers = L"Accept: application/json\r\nCache-Control: no-cache\r\nConnection: close\r\n";
    if (!WinHttpAddRequestHeaders(req.h, headers, static_cast<DWORD>(-1),
                                  WINHTTP_ADDREQ_FLAG_ADD | WINHTTP_ADDREQ_FLAG_REPLACE)) {
        DWORD e = GetLastError();
        emitLog("ERROR", "winhttp.headers_failed", 2, "WinHttpAddRequestHeaders failed",
                "E_INTERNAL: " + winErr(e), remote);
        throw CardError(2, "E_INTERNAL", "WinHttpAddRequestHeaders failed: " + winErr(e));
    }
    return req;
}
```
条件：见卡头前提；B 方式必须已经过 `isLabOnlyHost` 校验且用户显式传入 `--mode lab-override`；`WINHTTP_OPTION_SECURITY_FLAGS` 设置失败退出 3（`E_VERIFY`），会话/连接/请求创建失败退出 2；不使用系统代理。
检测/噪声：`WinHttpOpen` 加载 `winhttp.dll` 并建立会话对象；B 方式产生 `tls.override_enabled` WARN 日志并携带四个忽略标志的组合值；此段尚未发包，无 TCP 连接与 TLS ClientHello。

### 11. 发送/接收、12175 分支、状态码、证书上下文与结果日志

本段 `sendRequest`/`receiveResponse` 触发 TLS 握手并统一交给 `failWinHttp`：`ERROR_WINHTTP_SECURE_FAILURE`（12175）记录 `tls.secure_failure`、`rc=3`、`E_VERIFY` 后立即抛错关闭句柄，不重试；`ERROR_WINHTTP_TIMEOUT`（12002）归 `E_TIMEOUT`，其余归 `E_NET`。随后 `queryStatusCode` 读 HTTP 状态码，`queryServerCert` 调 `WinHttpQueryOption(WINHTTP_OPTION_SERVER_CERT_CONTEXT)` 取叶证书，`logVerification` 分段输出 `cert.observed`/`cert.names`/`chain.result`，`shortForStatus` 与 `drainResponseBody` 处理非 200/204 与响应体排空；`bodyBytes` 由调用方接收。

```cpp
// 自签测试CA与校验.cpp 第 11/13 段：发送/接收、12175 分支、状态码、证书上下文与结果日志
// failWinHttp：统一映射 WinHTTP 失败；12175 为 Schannel 证书校验失败，记录后立即退出 3，不重试。
[[noreturn]] void failWinHttp(DWORD e, const char* stage, const std::string& remote, long long durationMs) {
    if (e == ERROR_WINHTTP_SECURE_FAILURE) {
        emitLog("ERROR", "tls.secure_failure", 3,
                std::string("secure failure at ") + stage + ": ERROR_WINHTTP_SECURE_FAILURE(12175); closing, no retry",
                "E_VERIFY: " + winErr(e), remote, -1, durationMs);
        throw CardError(3, "E_VERIFY", std::string("ERROR_WINHTTP_SECURE_FAILURE at ") + stage);
    }
    const char* sc = (e == ERROR_WINHTTP_TIMEOUT) ? "E_TIMEOUT" : "E_NET";
    emitLog("ERROR", "winhttp.network_failure", 2, std::string("WinHTTP failure at ") + stage,
            std::string(sc) + ": " + winErr(e), remote, -1, durationMs);
    throw CardError(2, sc, std::string("WinHTTP failure at ") + stage + ": " + winErr(e));
}
// sendRequest：WinHttpSendRequest 触发 TCP 连接与 TLS 握手（部分错误在接收响应阶段出现）。
void sendRequest(HINTERNET req, const std::string& remote, DWORD startTick) {
    if (!WinHttpSendRequest(req, WINHTTP_NO_ADDITIONAL_HEADERS, 0, WINHTTP_NO_REQUEST_DATA, 0, 0, 0)) {
        DWORD e = GetLastError();
        failWinHttp(e, "WinHttpSendRequest", remote, static_cast<long long>(GetTickCount() - startTick));
    }
}
// receiveResponse：WinHttpReceiveResponse 完成握手/响应头接收；12175 在此同样记录并退出。
void receiveResponse(HINTERNET req, const std::string& remote, DWORD startTick) {
    if (!WinHttpReceiveResponse(req, nullptr)) {
        DWORD e = GetLastError();
        failWinHttp(e, "WinHttpReceiveResponse", remote, static_cast<long long>(GetTickCount() - startTick));
    }
}
// queryStatusCode：读取 HTTP 状态码；失败归 E_NET(2) 并记日志。
DWORD queryStatusCode(HINTERNET req, const std::string& remote) {
    DWORD status = 0, size = sizeof(status);
    if (!WinHttpQueryHeaders(req, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                             WINHTTP_NO_HEADER_NAME, &status, &size, WINHTTP_NO_HEADER_INDEX)) {
        DWORD e = GetLastError();
        emitLog("ERROR", "http.status_failed", 2, "WinHttpQueryHeaders(status) failed",
                "E_NET: " + winErr(e), remote);
        throw CardError(2, "E_NET", "HTTP status query failed: " + winErr(e));
    }
    return status;
}
// queryServerCert：取 WINHTTP_OPTION_SERVER_CERT_CONTEXT 的叶证书；调用方用 CertHandle 释放。
PCCERT_CONTEXT queryServerCert(HINTERNET req, const std::string& remote) {
    PCCERT_CONTEXT cert = nullptr;
    DWORD size = sizeof(cert);
    if (!WinHttpQueryOption(req, WINHTTP_OPTION_SERVER_CERT_CONTEXT, &cert, &size) || !cert) {
        DWORD e = GetLastError();
        emitLog("ERROR", "cert.query_failed", 3,
                "WinHttpQueryOption(WINHTTP_OPTION_SERVER_CERT_CONTEXT) failed",
                "E_VERIFY: " + winErr(e), remote);
        throw CardError(3, "E_VERIFY", "server certificate context unavailable: " + winErr(e));
    }
    return cert;
}
// logVerification：按字段拆分记录证书主题/颁发者、SAN 摘要与链/策略判定，避免整行超长。
void logVerification(const Config& cfg, const VerifyResult& r, const std::string& remote) {
    emitLog("INFO", "cert.observed", 0,
            "expected_ca=" + cfg.caName + " issuer_cn=" + r.issuerCn + " " + sanSummary(r.san) +
            " san_match=" + std::string(r.sanMatchesHost ? "1" : "0") +
            " issuer_match=" + std::string(r.issuerMatchesCa ? "1" : "0"),
            "", remote);
    emitLog("INFO", "cert.names", 0,
            "subject=" + r.subject + " | issuer=" + r.issuer, "", remote);
    std::string summary = "chain_built=" + std::string(r.chainBuilt ? "1" : "0") +
                          " chain_err=" + hex32(r.chainErrorStatus) +
                          " policy_ok=" + std::string(r.policyOk ? "1" : "0") +
                          " policy_err=" + hex32(r.policyError) +
                          " trusted=" + std::string(r.trusted ? "1" : "0");
    std::string err = r.apiError.empty() ? std::string() : std::string("E_VERIFY: ") + r.apiError;
    if (!r.trusted && err.empty())
        err = "E_VERIFY: chain_err=" + hex32(r.chainErrorStatus) + " policy_err=" + hex32(r.policyError);
    emitLog(r.trusted ? "INFO" : "WARN", "chain.result", r.trusted ? 0 : 3, summary, err, remote);
}
// shortForStatus：HTTP 状态码兜底分类，与 D02 第 5.2 节短码到退出码映射保持一致。
const char* shortForStatus(DWORD status) {
    if (status == 400) return "E_ARG";
    if (status == 401 || status == 403) return "E_AUTH";
    if (status == 404) return "E_NOT_FOUND";
    if (status == 409) return "E_FRAG";
    if (status == 413) return "E_FRAME";
    if (status == 429) return "E_RATE_LIMIT";
    if (status >= 500) return "E_INTERNAL";
    return "E_INTERNAL";
}
// drainResponseBody：最多读取 16 KiB 响应体后关闭请求，只用于确认 HTTP 响应可读。
long long drainResponseBody(HINTERNET req, const std::string& remote) {
    char buf[4096];
    long long total = 0;
    while (total < kMaxDrainBodyBytes) {
        DWORD got = 0;
        if (!WinHttpReadData(req, buf, sizeof(buf), &got)) {
            DWORD e = GetLastError();
            emitLog("WARN", "http.read_failed", 2, "WinHttpReadData failed while draining body",
                    "E_NET: " + winErr(e), remote);
            break;
        }
        if (got == 0) break;  // 同步 WinHTTP 以 0 字节表示响应体结束
        total += static_cast<long long>(got);
    }
    return total;
}
```
条件：见卡头前提；`WinHttpSendRequest` 或 `WinHttpReceiveResponse` 返回 `ERROR_WINHTTP_SECURE_FAILURE` 立即退出 3 且不重试；`ERROR_WINHTTP_TIMEOUT` 退出 2（`E_TIMEOUT`）；`WinHttpQueryOption` 证书上下文获取失败退出 3；响应体只读最多 16 KiB。
检测/噪声：网络侧可见一次到 `<C2_HOST>:<C2_PORT>` 的 TCP/TLS 连接及 `GET /`；成功时输出 `http.response`/`cert.observed`/`cert.names`/`chain.result`/`verify.done`，B 方式未导入根 CA 时 `chain.result` 为 `level=WARN`、`rc=3`、`trusted=0` 且 `err` 含链/策略错误码。

### 12. 验证编排：严格/覆盖分支判定与退出路径

本段 `executeVerification` 按序串联会话、连接、请求、发送、接收、状态码、证书查询、链/策略判定与结果日志：A 方式（`strict`）要求 `trusted && issuerMatchesCa && sanMatchesHost`，任一不满足记 `verify.failed` 并以 3（`E_VERIFY`）退出；B 方式（`lab-override`）握手成功后记录真实链状态，即使未受信任或 SAN/颁发者不匹配也只记 `verify.override_result` WARN 并继续按 HTTP 状态判断；链构建/策略 API 未实际执行则统一以 3 退出。HTTP 状态非 200/204 按 `shortForStatus` 映射退出，成功则排空响应体并记 `verify.done`。

```cpp
// 自签测试CA与校验.cpp 第 12/13 段：验证编排、严格/覆盖分支判定与退出路径
// executeVerification：执行单次 WinHTTP HTTPS 请求与证书链判定，成功返回 0，失败抛 CardError；bodyBytes 输出排空字节数。
int executeVerification(const Config& cfg, long long& bodyBytes) {
    bodyBytes = 0;
    std::string remote = cfg.c2Host + ":" + std::to_string(cfg.c2Port);
    DWORD startTick = GetTickCount();
    emitLog("INFO", "verify.start", 0,
            std::string("TLS verification begin: mode=") + (cfg.labOverride ? "lab-override" : "strict") +
            " sni_host=" + cfg.c2Host + " expected_ca=" + cfg.caName, "", remote);
    WinHttpHandle session = openSession(remote);
    WinHttpHandle conn = connectTarget(session.h, cfg, remote);
    DWORD appliedFlags = 0;
    WinHttpHandle req = openLabRequest(conn.h, cfg, remote, appliedFlags);
    sendRequest(req.h, remote, startTick);
    receiveResponse(req.h, remote, startTick);
    DWORD status = queryStatusCode(req.h, remote);
    emitLog("INFO", "http.response", 0, "HTTPS response status=" + std::to_string(status),
            "", remote, -1, static_cast<long long>(GetTickCount() - startTick));
    // 发送并接收后取叶证书；CertHandle 在作用域结束时释放 WinHTTP 分配的证书上下文。
    CertHandle cert;
    cert.p = queryServerCert(req.h, remote);
    VerifyResult vr = verifyServerCert(cert.p, cfg);
    logVerification(cfg, vr, remote);
    if (!vr.chainBuilt || !vr.policyCalled) {
        throw CardError(3, "E_VERIFY", vr.apiError.empty() ? "certificate chain verification did not run" : vr.apiError);
    }
    if (!cfg.labOverride) {
        // A 方式严格校验：系统信任库必须信任自签测试根 CA，且颁发者 CN 与 SAN 均匹配。
        if (!vr.trusted || !vr.issuerMatchesCa || !vr.sanMatchesHost) {
            std::string why = !vr.trusted ? "chain/policy not trusted" :
                              !vr.issuerMatchesCa ? "issuer CN differs from expected test CA" :
                              "SAN does not match SNI host";
            emitLog("ERROR", "verify.failed", 3, "strict verification failed: " + why,
                    "E_VERIFY: chain_err=" + hex32(vr.chainErrorStatus) +
                    " policy_err=" + hex32(vr.policyError), remote);
            throw CardError(3, "E_VERIFY", "strict verification failed: " + why);
        }
        emitLog("INFO", "verify.strict_ok", 0,
                "strict verification passed: trusted chain and SAN/issuer matched", "", remote);
    } else {
        // B 方式只用于靶场：握手已被忽略标志放行，但仍输出真实链状态供对照。
        if (!vr.trusted || !vr.issuerMatchesCa || !vr.sanMatchesHost) {
            emitLog("WARN", "verify.override_result", 0,
                    "lab-override handshake accepted; post-send chain check recorded untrusted/mismatch state",
                    "E_VERIFY: chain_err=" + hex32(vr.chainErrorStatus) +
                    " policy_err=" + hex32(vr.policyError), remote);
        } else {
            emitLog("INFO", "verify.override_result", 0,
                    "lab-override handshake succeeded and certificate also passes strict chain checks", "", remote);
        }
    }
    if (status != 200 && status != 204) {
        // HTTP 状态码兜底：TLS 握手已成功后按 D02 状态码映射退出，不静默重试。
        const char* sc = shortForStatus(status);
        int rc = exitCodeOf(sc);
        emitLog("ERROR", "http.unexpected_status", rc,
                "unexpected HTTP status after TLS handshake: " + std::to_string(status),
                std::string(sc) + ": status=" + std::to_string(status), remote);
        throw CardError(rc, sc, "unexpected HTTP status: " + std::to_string(status));
    }
    bodyBytes = drainResponseBody(req.h, remote);
    emitLog("INFO", "verify.done", 0,
            std::string("verification complete: mode=") + (cfg.labOverride ? "lab-override" : "strict") +
            " status=" + std::to_string(status) + " trusted=" + (vr.trusted ? "1" : "0"),
            "", remote, bodyBytes, static_cast<long long>(GetTickCount() - startTick));
    return 0;
}
```
条件：见卡头前提；A 方式仅有当测试根 CA 在 `Cert:\CurrentUser\Root`、颁发者 CN=`<CA_NAME>` 且 SAN 覆盖 `<C2_HOST>` 时返回 0；B 方式仅在靶场主机、握手放行且收到 200/204 时返回 0，链状态如实记录；任何 12175 已在发送/接收段以 3 退出，不会到达本段后续分支。
检测/噪声：输出 `verify.start`、`http.response`、`http.unexpected_status`（如触发）、`verify.failed`/`verify.strict_ok`/`verify.override_result` 与 `verify.done` 自产日志；除到 `<C2_HOST>:<C2_PORT>` 的 HTTP GET 外无其他网络、注册表或文件写入。

### 13. 只读自检、命名空间收尾与 main 异常兜底

本段 `runSelftest` 只输出配置摘要与占位符格式校验结果到 `stdout`，不创建 WinHTTP 句柄、不建立连接；随后关闭匿名命名空间并在 `main` 中统一捕获 `CardError`（保留其退出码与短码写 fatal 日志）、`std::exception`（归 `E_INTERNAL`/退出 2）与未知异常（不泄漏未知内容，退出 2）。命令行或配置抛出的异常在进入 `executeVerification` 前即按 `E_ARG`/`E_JSON`/`E_VERIFY` 返回 1/3。

```cpp
// 自签测试CA与校验.cpp 第 13/13 段：只读自检、命名空间收尾与 main 异常兜底
// runSelftest：只读配置核对；不创建 WinHTTP 句柄、不建立连接、不查询证书。
void runSelftest(const Config& cfg, bool passwordSet) {
    emitLog("INFO", "selftest.begin", 0, "configuration validated; no network connection will be opened");
    std::printf("selftest ok: ca_name=%s c2_host=%s c2_port=%u mode=%s test_cert_password=%s lab_host=%s\n",
                cfg.caName.c_str(), cfg.c2Host.c_str(), static_cast<unsigned>(cfg.c2Port),
                cfg.labOverride ? "lab-override" : "strict",
                passwordSet ? "***" : "empty",
                isLabOnlyHost(cfg.c2Host) ? "1" : "0");
    emitLog("INFO", "selftest.ok", 0, "config merged and placeholder formats validated");
}
} // namespace
// main：解析参数与配置，按需只读自检或执行单次验证；统一捕获 CardError/std::exception/未知异常。
int main(int argc, char** argv) {
    try {
        Options o = parseArgs(argc, argv);
        bool passwordSet = false;
        Config cfg = loadConfig(o, passwordSet);
        if (o.selftest) {
            // --selftest 只读配置，校验占位符格式与 B 方式主机范围后直接返回 0。
            runSelftest(cfg, passwordSet);
            return 0;
        }
        long long bodyBytes = 0;
        executeVerification(cfg, bodyBytes);
        return 0;
    } catch (const CardError& e) {
        // 受控错误：保留 CardError 携带的退出码与短码，写 fatal 后返回 0–4。
        emitLog("ERROR", "fatal", e.code, "aborted", e.shortCode + ": " + e.detail);
        return e.code;
    } catch (const std::exception& e) {
        // 未预期标准异常归 E_INTERNAL(2)，由作用域 RAII 释放 WinHTTP 与证书句柄。
        emitLog("ERROR", "fatal", 2, "aborted: unexpected std::exception",
                std::string("E_INTERNAL: ") + e.what());
        return 2;
    } catch (...) {
        // 未知异常不输出不可控内容，同样按 E_INTERNAL(2) 兜底。
        emitLog("ERROR", "fatal", 2, "aborted: unknown exception", "E_INTERNAL: unknown");
        return 2;
    }
}
```
条件：见卡头前提；`--selftest` 不建连，`test_cert_password` 缺失只显示 `empty`；`main` 的业务异常都由 `CardError` 或标准异常承接，RAII 析构会关闭已打开的 WinHTTP/证书句柄。
检测/噪声：`--help` 与 `--selftest` 不产生网络连接或证书存储改动；`fatal` 日志按退出码 0–4 与 `E_*` 短码记录，不写口令、私钥、证书全文或未知异常对象细节。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 向 `stdout` 打印命令行用法；不解析配置、不建连 | 0 | `E_OK` |
| `--selftest` | 解析并校验四层配置与占位符格式，`stdout` 输出 `selftest ok: ...`；不打开 WinHTTP 句柄 | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| A 方式（默认 `--mode strict`）且测试根 CA 已导入 `Cert:\CurrentUser\Root`、SAN 覆盖 `<C2_HOST>`、服务端 HTTP 200 | `WinHttpOpen → WinHttpConnect → WinHttpOpenRequest(GET /, SECURE) → Send → Receive → QueryHeaders → QueryOption(SERVER_CERT_CONTEXT)`；`CertGetCertificateChain` 与 SSL 策略均通过 | 0 | `E_OK`（`cert.observed`、`chain.result trusted=1`、`verify.strict_ok`、`verify.done`） |
| A 方式但根 CA 未导入或 SAN/有效期/用途不匹配，Schannel 握手失败 | `WinHttpSendRequest` 或 `WinHttpReceiveResponse` 返回 `ERROR_WINHTTP_SECURE_FAILURE`（12175），记 `tls.secure_failure` 并关闭句柄，不重试、不降级明文 | 3 | `E_VERIFY`（`tls.secure_failure`、`fatal`） |
| A 方式握手成功但链不受信任、策略失败、颁发者 CN 不等于 `<CA_NAME>` 或 SAN 不匹配（例如 12175 未发生但后续校验失败） | `chain.result` 记实际状态，记 `verify.failed` 后退出 | 3 | `E_VERIFY`（`verify.failed`） |
| B 方式 `--mode lab-override`，靶场回环主机且根 CA 未导入 | `WinHttpSetOption(WINHTTP_OPTION_SECURITY_FLAGS)` 写入四种忽略标志组合，握手放行；发送后仍取叶证书做链/策略校验，`trusted=0` 等真实状态写入 `chain.result` 与 `verify.override_result`，收到 200/204 则退出 | 0 | `E_OK`（`tls.override_enabled`、`chain.result rc=3`、`verify.override_result`） |
| B 方式用于非回环/私网/localhost/`*.test` 主机（如 `10.x` 以外公网 IP 或真实域名） | `loadConfig` 在建立任何句柄前拒绝 | 1 | `E_ARG`（`fatal`） |
| `CertGetCertificateChain` 或 `CertVerifyCertificateChainPolicy` API 调用失败、`WinHttpQueryOption` 取证书失败 | 记录错误并以校验失败退出 | 3 | `E_VERIFY`（`cert.query_failed`/`fatal`/`chain.result`） |
| 连接被拒/重置、DNS 失败、发送/接收非 12175 错误；`ERROR_WINHTTP_TIMEOUT`（12002） | `failWinHttp` 记 `winhttp.network_failure`；超时归 `E_TIMEOUT`，其余归 `E_NET`；不自动重试 | 2 | `E_NET` / `E_TIMEOUT` |
| 握手成功但 HTTP 状态非 200/204 | 按 D02 第 5.2 节映射：400→`E_ARG`(1)、401/403→`E_AUTH`(4)、404→`E_NOT_FOUND`(1)、409→`E_FRAG`(3)、413→`E_FRAME`(3)、429→`E_RATE_LIMIT`(2)、5xx→`E_INTERNAL`(2) | 1/2/3/4 | 对应 `E_*`（`http.unexpected_status`） |
| 显式 `--config`/`CSKF_CONFIG` 不存在 | 不继续合并，直接退出 | 1 | `E_ARG` |
| 配置文件访问被拒 | 读取失败退出 | 4 | `E_PERM` |
| 默认 `./cskf.json` 不存在 | 记 `config.missing` WARN 并跳过文件层，继续用环境变量与默认宏 | 0（继续流程） | `E_OK`（`config.missing`） |
| JSON 语法错误、BOM、非 UTF-8、空文件、超 1 MiB、重复键、尾随内容、顶层非对象 | 文件层/解析层拒绝 | 3 | `E_JSON` |
| 字段类型不符（`ca_name`/`c2_host`/`test_cert_password` 非字符串、`c2_port` 非数字、环境变量 `CSKF_C2_PORT` 非十进制） | 类型/格式校验失败 | 3 | `E_VERIFY` |
| 端口越界、`ca_name`/`c2_host` 格式非法、`test_cert_password` 长度/字符集非法、未知参数或缺值、`--mode` 非枚举 | 参数/配置范围校验失败，不建立网络句柄 | 1 | `E_ARG` |

## 对应检测观测

以下观测点用于在隔离靶场把本卡行为与主机/网络遥测对齐；**事件号、字段名与规则阈值以目标 Windows 版本、Zeek/Suricata 版本与本地采集配置为准，未入库的规则名与阈值标注“写卡时回填”**。本卡为文档核对，未实机采集以下事件。

- **非公共 CA 颁发/自签链（网络与代理侧）**：抓包可见 TLS ClientHello 中的 SNI（使用 DNS 主机名时；`127.0.0.1` 字面量通常不发 SNI）与 ServerHello/Certificate 中的叶证书。出口代理/TLS 审计或 Zeek `ssl.log` 关注 `server_name`、`subject`、`issuer`、`validation_status`、`cert_chain_fuids`、`ja3`/`ja4`；`x509.log` 关注 `certificate.subject`、`certificate.issuer`、`san.dns`、`san.ip`、`basic_constraints.ca`、`not_valid_before`/`not_valid_after`、`sha256`。自建根 `<CA_NAME>` 作为颁发者、叶证书由该根直接签发（链长 1，`pathlen:0`）且有效期短（示例 7 天）是 L3 观测线索；普通内网自签服务也会出现同类记录，需结合目标是否回环/私网、进程与时间窗口判定。字段名以本地 Zeek 版本为准（对应 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 第 2.3、2.5 节）。
- **SAN/SNI 不一致**：同一连接上 `ssl.log.server_name`（或 TLS SNI）与 `x509.log` 的 `san.dns`/`san.ip` 不互相覆盖，本卡程序在 `cert.observed` 中直接输出 `san_match=0`；A 方式还会以 `verify.failed` 退出 3，B 方式在 `chain.result`/`verify.override_result` 中保留不匹配证据。域前置/证书错配检测可复用同一关联；误报包括通配符证书、多 SAN 证书与 IP 直连，比较时按 SAN 条目语义判断而非只看 CN。
- **Schannel 系统事件日志**：A 方式握手失败（12175）或证书校验失败时，Windows `System` 日志通道中 `Schannel` 来源可能记录 TLS/证书握手错误（不同失败阶段与 build 对应的事件号与 `SChannel error state` 不同，常见如 36871、36888 等，**写卡时按目标版本回填具体事件号**）；若部署了 ETW 采集，可关注 `Microsoft-Windows-Schannel-Events` 与系统日志中对应时间点的 `Schannel` 事件。普通客户端访问过期/自签测试站也会产生同类事件，需与 `cert-verify` 进程启动、目标端口和 `tls.secure_failure` 日志关联；B 方式不会产生 12175，因而不应期待该事件。
- **主机进程与连接遥测**：直接运行 `自签测试CA与校验.exe` 可见 Sysmon 1（`ProcessCreate`：`Image`、`CommandLine`、`ParentImage`、`Hashes`）与安全日志 4688（含命令行时）；若启用相应配置，可见 Sysmon 3（`NetworkConnect`，目标 `127.0.0.1:<C2_PORT>`）、Sysmon 22（`DnsQuery`，使用 `.test` 名称时）与 Sysmon 7（`ImageLoad`：`winhttp.dll`、`crypt32.dll` 等）。测试根 CA 导入 `Cert:\CurrentUser\Root` 后，用户根存储新增 `<CA_NAME>` 条目（`HKCU\Software\Microsoft\SystemCertificates\Root\Certificates\<指纹>` 的注册表审计或 `certutil -user -store Root` 清点可见），若该路径开启注册表审计，可见 Sysmon 12/13/14 或 Registry 事件；这是 A 方式设置的预期副作用，必须在清理阶段删除。字段与配置见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 与 [Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)。
- **B 方式的显著日志线索**：`tls.override_enabled`（`level=WARN`，含四个忽略标志组合值 `flags=0x...`）、`chain.result` 中 `trusted=0` 与 `policy_err` 非零、`verify.override_result`（`level=WARN`）。这些是程序自产日志，应限制采集范围、脱敏并在靶场结束后清理；它们证明请求句柄关闭了校验，不能作为公共站点合理操作的依据。
- **ATT&CK 回填**：`T1573.002`（Encrypted Channel: Asymmetric Cryptography，<https://attack.mitre.org/techniques/T1573/002/>）对应本卡使用证书与 TLS 非对称加密建立控制/测试通道并通过自建 CA/证书校验配置规避可信校验的形态；关联 `T1553.004`（Subvert Trust Controls: Install Root Certificate，<https://attack.mitre.org/techniques/T1553/004/>）对应 A 方式将自建测试根 CA 安装到 `CurrentUser\Root`。库内该卡的专属检测规则或映射条目**写卡时回填**；现有方向见 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。

## 清理与回滚

- 停止程序与测试服务：等待 `自签测试CA与校验.exe` 退出（RAII 已关闭 WinHTTP 会话/连接/请求并释放 `PCCERT_CONTEXT` 与链上下文），结束 `openssl s_server` 进程；确认没有残留监听占用的 TCP 端口（例如 PowerShell `Get-NetTCPConnection -LocalPort <C2_PORT> -State Listen -ErrorAction SilentlyContinue` 返回空）。
- 删除 A 方式导入的测试根 CA（只删本卡自建的 `CN=<CA_NAME>`，删除前核对指纹与 `./certs/ca.crt` 一致）：
```powershell
# 备份并核对匹配的测试根条目（Subject/Thumbprint/NotAfter）
Get-ChildItem Cert:\CurrentUser\Root | Where-Object { $_.Subject -eq "CN=<CA_NAME>" } |
  Select-Object Subject, Thumbprint, NotAfter
# 删除匹配条目并从根存储复核
Get-ChildItem Cert:\CurrentUser\Root | Where-Object { $_.Subject -eq "CN=<CA_NAME>" } | Remove-Item
Get-ChildItem Cert:\CurrentUser\Root | Where-Object { $_.Subject -eq "CN=<CA_NAME>" }
```
  若 `Subject` 显示格式因系统区域设置不同而不完全等于 `CN=<CA_NAME>`，用 `openssl x509 -in ./certs/ca.crt -noout -fingerprint -sha256` 得到的指纹与 `Thumbprint` 人工比对后再删除；不要按模糊条件批量删除其他根证书。若曾手工导出或误导入到 `Cert:\LocalMachine\Root`，使用管理员权限核对后同样按指纹删除。
- 删除测试材料：`./certs/` 下的 `ca.key.pem`、`ca.crt`、`ca.srl`、`server.*`、`client.*` 与 `client.pfx` 全部来自本卡自建测试 CA，用完删除；删除构建产生的 `自签测试CA与校验.exe`、`.obj` 与任何重定向日志/临时 `cskf.json`。若曾修改本机名称映射（如为 `lab.test` 编辑 hosts 或本地 DNS），恢复备份并执行 `ipconfig /flushdns`；默认 `127.0.0.1` 回环无需映射。
- 清理环境变量与旁路配置：PowerShell 执行 `Remove-Item Env:CSKF_TEST_CERT_PASSWORD,Env:CSKF_CONFIG,Env:CSKF_CA_NAME,Env:CSKF_C2_HOST,Env:CSKF_C2_PORT -ErrorAction SilentlyContinue`，Bash 执行 `unset CSKF_TEST_CERT_PASSWORD CSKF_CONFIG CSKF_CA_NAME CSKF_C2_HOST CSKF_C2_PORT`；若为观测临时开启 Sysmon 配置、ETW 会话、Zeek/Suricata 或代理抓包，恢复原配置、停掉自建会话并删除采集副本（抓包与日志先按 D02/D17 脱敏，含证书链与测试私钥的原始文件不入库）。复验 `Get-ChildItem Env:CSKF_*` 为空、根存储无 `CN=<CA_NAME>`、端口无监听、临时证书目录不存在；仓库内只保留本卡 Markdown。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头 7 字段、代码卡分段、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON/JSONL 日志字段、退出码 0–4 与短码、依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-57 清单行与交付约定）。
- [控制通道与远程任务代码卡目录 README](../README.md)（`transport/` 主题与 R-C2X-57 行；本次按限制只写本卡文件，未改 README 与交接表）。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（TLS 指纹、域前置与 SNI/SAN 不一致观测方向、Zeek 字段说明）、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)（隔离靶场边界与审计/停止条件）。
- [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)、[Zeek 日志框架与字段](../../../Zeek日志/Zeek日志框架与字段/说明.md)：事件号、日志字段与关联方法。
- 相邻卡：[长轮询与分块流式下行通道](长轮询分块下行.md)（WinHTTP 调用链、日志与错误处理对照）、[协议与帧格式约定](../协议与帧格式约定.md)（D03）、[server/API 契约](../server/API契约.md)（D04）。

### 官方文档与上游出处（取得日期 2026-12-22）

| 标题 | 发布者 | 原始地址 | 版本/核对内容 | 许可 |
| --- | --- | --- | --- | --- |
| `WinHttpSetOption` / WinHTTP Option Flags（`WINHTTP_OPTION_SECURITY_FLAGS`、`SECURITY_FLAG_IGNORE_*`） | Microsoft（Microsoft Learn） | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpsetoption>；<https://learn.microsoft.com/en-us/windows/win32/winhttp/option-flags> | WinHTTP 5.1；选项句柄、`DWORD` 标志组合与 `WINHTTP_OPTION_SECURITY_FLAGS` 语义 | 官方文档（Microsoft Learn，CC BY 4.0；以页面标注为准） |
| `WinHttpQueryOption`（`WINHTTP_OPTION_SERVER_CERT_CONTEXT`）、`WinHttpConnect`、`WinHttpQueryHeaders` | Microsoft（Microsoft Learn） | <https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpqueryoption>；<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpconnect>；<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpqueryheaders> | WinHTTP 5.1；证书上下文获取、`WinHttpConnect` 主机名/端口与 SNI 关系、响应后查询 | 官方文档（CC BY 4.0） |
| WinHTTP Error Messages（`ERROR_WINHTTP_SECURE_FAILURE` 12175、`ERROR_WINHTTP_TIMEOUT` 12002） | Microsoft（Microsoft Learn） | <https://learn.microsoft.com/en-us/windows/win32/winhttp/error-messages> | WinHTTP 5.1 错误码表；12175 归安全失败、12002 归超时 | 官方文档（CC BY 4.0） |
| `CertGetCertificateChain`、`CertVerifyCertificateChainPolicy`、`SSL_EXTRA_CERT_CHAIN_POLICY_PARA`、`CERT_CHAIN_POLICY_STATUS` | Microsoft（Microsoft Learn，wincrypt.h） | <https://learn.microsoft.com/en-us/windows/win32/api/wincrypt/nf-wincrypt-certgetcertificatechain>；<https://learn.microsoft.com/en-us/windows/win32/api/wincrypt/nf-wincrypt-certverifycertificatechainpolicy>；<https://learn.microsoft.com/en-us/windows/win32/api/wincrypt/ns-wincrypt-ssl_extra_cert_chain_policy_para> | 证书链构建、`CERT_CHAIN_CACHE_ONLY_URL_RETRIEVAL`、`CERT_CHAIN_POLICY_SSL`、状态字段与 `pwszServerName` | 官方文档（CC BY 4.0） |
| OpenSSL 3.5 文档：`openssl-req`、`openssl-x509`、`openssl-pkcs12`、`openssl-verify`、`openssl-s_server` | OpenSSL 项目 | <https://docs.openssl.org/3.5/man1/openssl-req/>；<https://docs.openssl.org/3.5/man1/openssl-x509/>；<https://docs.openssl.org/3.5/man1/openssl-pkcs12/>；<https://docs.openssl.org/3.5/man1/openssl-verify/>；<https://docs.openssl.org/3.5/man1/openssl-s_server/> | OpenSSL 3.5 LTS（D02 基线：3.5.10 LTS，2026-12-01）；CA/服务端/客户端证书签发、PKCS#12 导出与本地 TLS 测试服务 | OpenSSL 3.x 为 Apache-2.0（文档随发行版） |
| `Import-Certificate`、`New-SelfSignedCertificate`（PKI 模块） | Microsoft（Microsoft Learn） | <https://learn.microsoft.com/en-us/powershell/module/pkiclient/import-certificate>；<https://learn.microsoft.com/en-us/powershell/module/pkiclient/new-selfsignedcertificate> | Windows PowerShell 5.1 / PowerShell 7.x 的 PKI cmdlet；`Cert:\CurrentUser\Root` 导入与自签证书选项 | 官方文档（CC BY 4.0；以页面标注为准） |
| RFC 5280（Internet X.509 PKI Certificate and CRL Profile）、RFC 6066（TLS Extensions，SNI）、RFC 8259（JSON） | RFC Editor / IETF | <https://www.rfc-editor.org/rfc/rfc5280>；<https://www.rfc-editor.org/rfc/rfc6066>；<https://www.rfc-editor.org/rfc/rfc8259> | X.509 扩展与路径校验、TLS SNI 扩展、JSON 语法（示例配置与日志解析） | RFC Editor 文档条款；仅引用编号、字段名与规则 |
| MITRE ATT&CK：T1573.002 Encrypted Channel: Asymmetric Cryptography；T1553.004 Subvert Trust Controls: Install Root Certificate | The MITRE Corporation | <https://attack.mitre.org/techniques/T1573/002/>；<https://attack.mitre.org/techniques/T1553/004/> | 页面版本以官方站点为准；用于 ATT&CK 编号与名称标注 | CC BY-SA 4.0（仅编号与名称出处） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API、结构体、事件号、WinHTTP 错误码、OpenSSL/PowerShell 名称、RFC 编号与 MITRE ATT&CK 编号归各自发布方所有，仅作出处标注与事实核对；示例时间戳、会话/任务字段、日志字节数与配置中的 `127.0.0.1`、`8443`、`cskf-lab-test-ca` 均为隔离靶场虚构或默认示意值，不包含真实域名、公网地址、令牌、凭据、私钥或载荷。测试证书与私钥仅用于隔离靶场本地生成并在清理阶段删除，不提交入库。

取得日期：2026-12-22。
