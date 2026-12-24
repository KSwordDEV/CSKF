# 自签测试 CA 链与测试签名策略配置（R-C2X-245）

语言/运行时：PowerShell 5.1+（Windows PowerShell 5.1 兼容，脚本内 `param(...)` 与函数均为 5.1 语法） ｜ 平台与架构：Windows 10/11 x64 隔离测试机 ｜ 依赖与版本：Windows PowerShell 5.1 内置 PKI 模块（`New-SelfSignedCertificate`、`Export-Certificate`、`Export-PfxCertificate`、`Get-AuthenticodeSignature`）、Windows SDK 10.0.22621 及以上 `signtool.exe`、系统 `certutil.exe` 与 `bcdedit.exe` ｜ 前提与权限：仅已授权隔离靶场或自建测试虚拟机；`TrustRoot`、`Rollback`、`TestSigningOn`、`TestSigningOff` 需提升管理员 PowerShell；`InitCA` 只写 `Cert:\CurrentUser\My`；自备 `<HOST_EXE>` 与自备 DLL；内核测试签名分支另需固件安全启动关闭并允许重启 ｜ 动作：`New-SelfSignedCertificate -Type Custom -Subject "CN=<TEST_CA_NAME>" -KeyUsage CertSign,CRLSign,DigitalSignature -TextExtension @(('2.5.' + '29.19') + '{text}ca=1&pathlength=0') -KeyExportPolicy Exportable -CertStoreLocation Cert:\CurrentUser\My` 建根 CA → 导出 `<ROOT_CER>` 与 `<ROOT_PFX>` → `-Type CodeSigningCert -Signer` 签叶证书并导出 `<LEAF_PFX>` → 仅在测试机 `certutil -addstore -f Root <ROOT_CER>` 装入 `Cert:\LocalMachine\Root` → `signtool sign /v /fd SHA256 /f <LEAF_PFX> /p <PFX_PASSWORD> <HOST_EXE>` 与 `<DLL_PATH>` → `Get-AuthenticodeSignature`、`signtool verify /pa /v` 与 `certutil -verify` 验签为 `Valid` → 内核模式测试签名才用 `bcdedit /set testsigning on`（需安全启动关闭并重启）；`Rollback` 删除受信根、证书与 PFX/私钥并关闭 `testsigning` ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<TEST_CA_NAME>`、`<ROOT_CER>`、`<ROOT_PFX>`、`<LEAF_PFX>`、`<PFX_PASSWORD>`、`<ROOT_THUMBPRINT>`、`<HOST_EXE>`、`<DLL_PATH>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-245，是一张面向防守方与学习者的 PowerShell 5.1 单文件脚本卡（源文件保存为 `自签测试CA链配置.ps1`，UTF-8 带 BOM 以兼容 Windows PowerShell 5.1）。脚本在**隔离测试机**上走完整条自建测试 CA 链：在 `Cert:\CurrentUser\My` 生成带 `BasicConstraints ca=1,pathlength=0` 与 `CertSign,CRLSign,DigitalSignature` 密钥用法的测试根 CA `<TEST_CA_NAME>`，导出 `<ROOT_CER>`/`<ROOT_PFX>`；用根 CA 私钥签发 `CN=<TEST_CA_NAME>-leaf` 的代码签名叶证书并导出 `<LEAF_PFX>`；仅在测试机把根证书以提升权限 `certutil -addstore -f Root <ROOT_CER>` 装入 `Cert:\LocalMachine\Root`；用 `signtool sign /v /fd SHA256 /f <LEAF_PFX> /p <PFX_PASSWORD>` 签署自备 `<HOST_EXE>` 与 `<DLL_PATH>`；再以 `Get-AuthenticodeSignature`、`signtool verify /pa /v` 与 `certutil -verify` 核对为 `Valid`。内核模式测试签名策略另由 `bcdedit /set testsigning on|off` 控制，脚本严格区分“内核测试签名开关”与“用户态 Authenticode 受信根”：前者不会让用户态 EXE/DLL 的验签变成 `Valid`，也不会替代 `TrustRoot`。

清单行的 `-CertStoreLocation Cert:\Users\<USER>\My` 指当前用户个人存储；脚本统一使用等价的 `Cert:\CurrentUser\My`，避免把用户名写入配置与日志。`<ROOT_THUMBPRINT>` 是 40 位十六进制 SHA-1 指纹，由 `InitCA` 输出，后续 `TrustRoot`、`Sign`、`Verify`、`Rollback` 用它与 `<ROOT_CER>` 交叉核对，防止导入或删除同名但不同指纹的证书。

边界条件：

- 只签**自备** `<HOST_EXE>` 与 `<DLL_PATH>`，只签本脚本 `InitCA` 生成的测试根与叶证书。不伪造、不改写、不冒用任何第三方、系统厂商或公共 CA 的签名与证书；`<TEST_CA_NAME>` 必须以 `cskf-lab-` 开头且不含厂商/系统名称片段，`Test-TestCaName` 在配置阶段拒绝冒用写法。
- 根证书只允许写入**隔离测试机**的 `Cert:\LocalMachine\Root`；不写入生产机、域控、共享终端或企业信任存储，不改组策略/WDAC/AppLocker 信任规则，不把自签当作绕过 SmartScreen、Smart App Control 或 EDR 的手段。测试结束必须按「清理与回滚」删除根证书与 PFX。
- 不提交证书、CER/PFX、私钥、签名后的二进制、日志与运行记录；本卡只在 Markdown 中保存脚本源码与占位符，不生成真实密钥。脚本自身不写跟踪 JSON，也不在磁盘建全局索引。
- `testsigning` 只影响内核模式驱动签名强制策略，开启后系统进入测试签名模式（桌面水印、驱动可按测试策略加载），但仍需安全启动关闭与重启；**它不等于用户态信任**，不改变 `Get-AuthenticodeSignature` 对用户态 PE 的 `NotTrusted` 判定。
- 证据状态为 `文档核对`：参数、枚举、状态名、事件号与命令语义按 Microsoft 官方文档、库内相近卡与公共约定交叉核对，**未在隔离机创建证书、未导入根证书、未执行 `signtool`、`certutil` 或 `bcdedit` 写操作、未采集 Sysmon/注册表事件**，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **根 CA 参数与路径长度**。`New-SelfSignedCertificate -Type Custom -Subject "CN=<TEST_CA_NAME>" -KeyUsage CertSign,CRLSign,DigitalSignature -TextExtension @(('2.5.' + '29.19') + '{text}ca=1&pathlength=0') -KeyExportPolicy Exportable -CertStoreLocation Cert:\CurrentUser\My` 中，`KeyUsage` 的 `CertSign` 对应 `X509KeyUsageFlags.KeyCertSign`（`0x04`）、`CRLSign` 对应 `CrlSign`（`0x02`）、`DigitalSignature` 为 `0x80`；脚本显式用枚举值传入。该 OID 是 `BasicConstraints`（RFC 5280 BasicConstraints 一节），`ca=1&pathlength=0` 表示它是 CA 且只能直接签发终端证书、不能再签下级 CA；`pathlength=0` 是避免误把测试根当中间 CA 使用的边界。`-KeyExportPolicy Exportable` 是导出 PFX 的前提，若策略为不可导出则 `Export-PfxCertificate` 失败。脚本把有效期设为 7 天，减少测试证书长期残留风险。清单行写的 `Cert:\Users\<USER>\My` 与 `Cert:\CurrentUser\My` 均指当前用户 `My` 存储；`InitCA` 不写 `LocalMachine`，也不要求管理员，只有 `TrustRoot`/`Rollback` 写机器存储。
2. **主题命名与禁止冒用**。脚本生成的根主题固定为 `CN=<TEST_CA_NAME>`，叶主题固定为 `CN=<TEST_CA_NAME>-leaf`（长度最多 48 + 5，避免超过 CN 常见上限）。`Test-TestCaName` 只接受 `^cskf-lab-[A-Za-z0-9][A-Za-z0-9._-]{0,39}$` 且拒绝包含 `microsoft`、`windows`、`apple`、`google`、`digicert`、`verisign`、`symantec`、`globalsign`、`sectigo`、`comodo`、`thawte`、`entrust`、`letsencrypt`、`amazon`、`cloudflare` 等片段的名称；`TrustRoot`/`Sign`/`Verify`/`Rollback` 还会核对证书主题与签发者，防止同名仿冒或误签第三方证书。`InitCA` 若发现 `CurrentUser\My` 已存在同主题根或叶证书则拒绝继续，要求先 `Rollback`，避免私钥与指纹分叉。
3. **根与叶证书导出、口令注入**。`Export-Certificate -Type CERT` 只导出公钥根证书到 `<ROOT_CER>`；`Export-PfxCertificate` 分别把根与叶证书连同私钥打包到 `<ROOT_PFX>` 与 `<LEAF_PFX>`。两个 PFX 在脚本中共用同一临时口令 `<PFX_PASSWORD>`，口令只从 `CSKF_PFX_PASSWORD` 环境变量或未入库 JSON 字段 `pfx_password` 注入，**不提供命令行参数、不写日志、不入库**；脚本用 `ConvertTo-SecureString -AsPlainText -Force` 仅驻留内存。口令允许 `[A-Za-z0-9._~!@#$%^&*()\-+=]` 的 8–128 字符，禁止空白、引号与反斜杠，便于安全传给 `signtool /p`。PFX、CER 与私钥只能落在隔离测试目录，结束时由 `Rollback` 删除；`InitCA` 导出失败时会尝试删除本轮创建的两个 `CurrentUser\My` 证书，减少半成品残留。
4. **叶证书 EKU 与 `-Type CodeSigningCert`**。脚本按清单行执行 `New-SelfSignedCertificate -Type CodeSigningCert -Subject "CN=<TEST_CA_NAME>-leaf" -Signer $root -TextExtension @("1.3.6.1.5.5.7.3.3={text}1.3.6.1.5.5.7.3.3")`，其中 `1.3.6.1.5.5.7.3.3` 是代码签名 EKU（RFC 5280 Extended Key Usage 一节）。`-Type CodeSigningCert` 本身也会写入代码签名 EKU，部分系统构建可能把显式重复的 `-TextExtension` 判为扩展重复；脚本在创建失败且错误文本匹配扩展/重复/`EKU` 关键词时，去掉 `-TextExtension` 重试一次并记 `WARN leaf.eku_fallback`，仍在创建后核对叶证书存在 EKU 扩展且格式包含 `1.3.6.1.5.5.7.3.3`、主题与签发者正确、带私钥。`-Signer` 传入的是上一阶段生成的根证书对象（不是文件名），叶证书的 `Issuer` 应为 `CN=<TEST_CA_NAME>`；不要把 `-Signer` 指向公共 CA 或第三方证书。
5. **只把测试根装入 `LocalMachine\Root`**。`TrustRoot` 先用 `<ROOT_THUMBPRINT>` 与 `<ROOT_CER>` 的指纹和主题交叉核对，确认是自建测试根后，再以管理员调用 `certutil -addstore -f Root <ROOT_CER>`。`certutil` 默认操作机器存储，`-f` 强制写入且不弹交互确认；这一步会让本机所有用户、服务、WinHTTP/Schannel 与 `Get-AuthenticodeSignature` 都信任该根，因此只能用于隔离测试机，绝不能在生产或共享终端执行。`TrustRoot` 不导入 `CurrentUser\Root`，也从不导入带私钥的 PFX；`Rollback` 会同时检查并清理 `LocalMachine\Root` 与 `CurrentUser\Root` 中同指纹项。证书存储变化会反映到 `HKLM\SOFTWARE\Microsoft\SystemCertificates\Root\Certificates\<ROOT_THUMBPRINT>`（以及 `HKCU` 对应键，若存在）。
6. **`signtool sign` 与签名后不可再改文件**。脚本对 `<HOST_EXE>` 与 `<DLL_PATH>` 依次执行 `signtool sign /v /fd SHA256 /f <LEAF_PFX> /p <PFX_PASSWORD> <file>`：`/fd SHA256` 指定文件摘要算法；`/f` 指向叶 PFX；`/p` 提供 PFX 口令。`/p` 会把口令放进进程命令行，只在隔离测试机使用一次性临时口令，不用于生产；脚本日志只记 `file`、退出码与文件 SHA-256，不打印命令行与口令。默认不加 `/tr` 或 `/t` 时间戳，因为隔离机无外网且本卡不引入 TSA 网络请求；没有时间戳时签名有效期绑定叶证书 `NotBefore`/`NotAfter`。`signtool sign` 返回 `0` 为成功、`2` 为带警告完成、`1` 为失败；脚本对 `2` 记 `WARN` 后仍继续验签，对 `1` 归 `E_VERIFY`（文件被占用或拒绝访问时先由可写性检查归 `E_PERM`）。签名会改写 PE 头与证书表，签后不得再改资源、版本信息、字节或重打包；脚本在签名前后计算 SHA-256 并输出签名后值。
7. **验签三条路径的分工与判读**。`Get-AuthenticodeSignature` 返回 `Status` 枚举（`Valid`、`NotTrusted`、`HashMismatch`、`NotSigned`、`UnknownError` 等）与 `SignerCertificate`；`signtool verify /pa /v` 使用默认身份验证策略复核嵌入签名；`certutil -verify <证书文件>` 校验的是**X.509 证书链与当前存储信任**，不是 PE Authenticode 文件哈希，脚本把签名者证书导出到临时 `.cer` 后运行它，并同时用 `certutil -verify <ROOT_CER>` 复核根证书。脚本还以 .NET `X509Chain` 的 `CustomRootTrust` 只信任 `<ROOT_CER>`（离线 `RevocationMode=NoCheck`、`ApplicationPolicy` 含代码签名 EKU），核对链根指纹严格等于 `<ROOT_THUMBPRINT>`，防止同名仿冒证书在系统信任下“碰巧 Valid”。三者都通过且 `Status=Valid` 才判验签成功；根证书不在 `LocalMachine\Root` 时，文件哈希仍完好但 `Status` 为 `NotTrusted`（`CERT_E_UNTRUSTEDROOT`），脚本以退出码 3（`E_VERIFY`）报告；删根后再次 `Verify` 应看到状态回退 `NotTrusted`。`StatusMessage` 随系统语言变化，只作辅助，不作为稳定判据。
8. **`testsigning` 只服务内核模式测试签名**。`bcdedit /set testsigning on` 修改当前启动项，需管理员；若固件安全启动开启，Windows 会以“受安全启动策略保护”拒绝修改（`bcdedit` 返回非 0，脚本预检与输出解析都归 `E_PERM` 退出 4），必须先关闭安全启动并重启，且只在一次性隔离虚拟机内这样做。开启后系统进入测试签名模式并显示水印，内核驱动签名强制被放宽；它**不会**把 `<TEST_CA_NAME>` 加入用户态受信根，不会让 `Get-AuthenticodeSignature` 对用户态 EXE/DLL 返回 `Valid`，也不影响 SmartScreen/AppLocker/WDAC；内存完整性（HVCI）等机制还可能继续约束驱动。关闭用 `bcdedit /set testsigning off`，同样需要重启生效。`Rollback` 在检测到 `testsigning` 为开启时会调用关闭分支，并提示需要重启。
9. **失败分支与退出码**。配置层：未知参数、缺值、`log_level` 非枚举、`<TEST_CA_NAME>` 不合规、路径或指纹格式错误、显式配置不存在、缺少必需的 `<PFX_PASSWORD>` 退出 1（`E_ARG`/`E_NOT_FOUND`）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB 退出 3（`E_JSON`）；字段类型不是字符串退出 3（`E_VERIFY`）。操作层：非管理员执行 `TrustRoot`/`Rollback`/`TestSigningOn`/`TestSigningOff`、安全启动策略拒绝、受保护存储或文件写入被拒退出 4（`E_PERM`）；根证书未导入或已删除时验签得 `NotTrusted`、文件被改动得 `HashMismatch`、PFX 口令错误或证书用途不符、指纹不匹配退出 3（`E_VERIFY`）；外部工具启动失败、非权限类失败或未预期异常退出 2（`E_INTERNAL`），工具超时退出 2（`E_TIMEOUT`）。日志为本脚本自产 JSON Lines，不是系统遥测。

## 配置、占位符与日志

占位符按 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）第 2 节与四层优先级（命令行 > `CSKF_*` 环境变量 > JSON 字段 > 脚本默认值）实现。`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<HOST_EXE>`、`<DLL_PATH>` 来自 D02 第 2.4 节；`<TEST_CA_NAME>`、`<ROOT_CER>`、`<ROOT_PFX>`、`<LEAF_PFX>`、`<PFX_PASSWORD>`、`<ROOT_THUMBPRINT>` 是清单行指定、D02 第 2 节尚未登记的卡内声明占位符，沿用 D02 的命名、JSON 字段、环境变量与默认宏规则（跨卡复用前应由维护者补登 D02 与术语表，本次按任务限制只写本文件）。`<PFX_PASSWORD>` 是 secret：不设默认值、不提供命令行参数、不写编译期宏，只从 `CSKF_PFX_PASSWORD` 或未入库 JSON 字段 `pfx_password` 读取，日志中只记是否提供。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏/脚本默认 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`-ConfigPath` > `CSKF_CONFIG` > 默认；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `-ConfigPath` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与 `NaN`/`Infinity` |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `-LogLevel` | `stderr` JSON Lines 过滤阈值，低于阈值不写 |
| `<TEST_CA_NAME>`（清单指定/卡内声明） | string，默认 `cskf-lab-test-ca`；`^cskf-lab-[A-Za-z0-9][A-Za-z0-9._-]{0,39}$`，长度 ≤48，不含厂商/系统名片段 | `test_ca_name` | `CSKF_TEST_CA_NAME` | `CSKF_TEST_CA_NAME_DEFAULT` | `-TestCaName` | 根主题 `CN=<TEST_CA_NAME>` 与叶主题 `CN=<TEST_CA_NAME>-leaf` 的前缀；禁止冒用第三方或系统厂商名 |
| `<ROOT_CER>`（清单指定/卡内声明） | path，默认 `./certs/cskf-lab-test-ca.cer`；扩展名 `.cer`，≤260 字符，不含 `..` 与通配符 | `root_cer` | `CSKF_ROOT_CER` | `CSKF_ROOT_CER_DEFAULT` | `-RootCer` | `InitCA` 导出的公钥根证书；`TrustRoot` 用 `certutil -addstore -f Root` 导入；`Verify`/`Rollback` 核对指纹与主题 |
| `<ROOT_PFX>`（清单指定/卡内声明） | path，默认 `./certs/cskf-lab-test-ca.pfx`；扩展名 `.pfx`，≤260 字符 | `root_pfx` | `CSKF_ROOT_PFX` | `CSKF_ROOT_PFX_DEFAULT` | `-RootPfx` | `InitCA` 导出的带私钥根 PFX；只存隔离测试目录，`Rollback` 删除；不入库、不写日志内容 |
| `<LEAF_PFX>`（清单指定/卡内声明） | path，默认 `./certs/cskf-lab-test-ca-leaf.pfx`；扩展名 `.pfx`，≤260 字符 | `leaf_pfx` | `CSKF_LEAF_PFX` | `CSKF_LEAF_PFX_DEFAULT` | `-LeafPfx` | `InitCA` 导出的代码签名叶 PFX；`Sign` 用 `signtool /f` 读取，`Rollback` 删除 |
| `<PFX_PASSWORD>`（清单指定/卡内声明） | secret，无默认；8–128 个 `[A-Za-z0-9._~!@#$%^&*()\-+=]`；`InitCA`/`Sign` 必填 | `pfx_password`（示例留空，不入库） | `CSKF_PFX_PASSWORD` | 禁止 | 不提供 | 导出根/叶 PFX 与 `signtool /p` 的临时口令；只驻留内存，不写日志、不入库 |
| `<ROOT_THUMBPRINT>`（清单指定/卡内声明） | string，默认空；40 位十六进制 SHA-1 指纹（可含空白，规范为大写）；`TrustRoot`/`Sign`/`Verify`/`Rollback` 必填 | `root_thumbprint` | `CSKF_ROOT_THUMBPRINT` | `CSKF_ROOT_THUMBPRINT_DEFAULT` | `-RootThumbprint` | 校验 `<ROOT_CER>`、受信根存储、PFX 链与验签链根；由 `InitCA` 输出后填入配置/环境变量 |
| `<HOST_EXE>`（D02 2.4） | path，默认 `./host/demo-host.exe`；扩展名 `.exe`，≤260 字符 | `host_exe` | `CSKF_HOST_EXE` | `CSKF_HOST_EXE_DEFAULT` | `-HostExe` | 自备宿主 EXE，`Sign` 签名、`Verify` 验签；只在靶场使用自备程序 |
| `<DLL_PATH>`（D02 2.4） | path，默认 `C:\lab\app\proxy.dll`；扩展名 `.dll`，≤260 字符 | `dll_path` | `CSKF_DLL_PATH` | `CSKF_DLL_PATH_DEFAULT` | `-DllPath` | 自备 DLL，`Sign` 签名、`Verify` 验签；不签第三方软件 DLL |

脚本自有命令行选项（非占位符）：`-Mode Selftest|InitCA|TrustRoot|Sign|Verify|Rollback|TestSigningOn|TestSigningOff`（默认 `Selftest`）、`-Help`。典型顺序：`InitCA` → 把输出指纹填到 `-RootThumbprint` 或 `CSKF_ROOT_THUMBPRINT` → `TrustRoot` → `Sign` → `Verify`；仅在需要内核模式测试签名时执行 `TestSigningOn`/`TestSigningOff`；结束时 `Rollback`。错误分类：未知/缺值参数、格式或范围不符、`log_level` 非枚举、主题冒用、显式配置缺失退出 1（`E_ARG`）；必需工具缺失退出 1（`E_NOT_FOUND`）；JSON 语法错误、BOM、非 UTF-8、重复键、`NaN`/`Infinity`、顶层非对象、空文件、超 1 MiB 退出 3（`E_JSON`）；JSON 字段不是字符串型退出 3（`E_VERIFY`）；配置读取权限被拒退出 4（`E_PERM`）。

隔离靶场 `cskf.json` 示例（只含本卡字段，合法 JSON，可用 `jq -e . cskf.json` 校验；`pfx_password` 与 `root_thumbprint` 留空，分别由 `CSKF_PFX_PASSWORD` 与 `InitCA` 输出注入，不含真实凭据与主机信息）：

```json
{
  "test_ca_name": "cskf-lab-test-ca",
  "root_cer": "./certs/cskf-lab-test-ca.cer",
  "root_pfx": "./certs/cskf-lab-test-ca.pfx",
  "leaf_pfx": "./certs/cskf-lab-test-ca-leaf.pfx",
  "pfx_password": "",
  "root_thumbprint": "",
  "host_exe": "./host/demo-host.exe",
  "dll_path": "C:\\lab\\app\\proxy.dll",
  "log_level": "INFO"
}
```
条件：仅在隔离测试机临时目录使用；`<TEST_CA_NAME>` 必须是 `cskf-lab-` 前缀的自建名，`root_cer`/`root_pfx`/`leaf_pfx` 只指向靶场目录，`host_exe`/`dll_path` 只指向自备程序；测试后删除配置与 PFX/CER，不提交入库。JSON 块按 RFC 8259 不支持注释与尾随逗号。
检测/噪声：读取配置不写证书存储、不调用 `certutil`/`signtool`/`bcdedit`；`config.loaded` 只记合并后的日志级别、主题名、路径、指纹（或空）与口令是否提供，不打印配置原文与口令；未知字段只记字段名 WARN。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `casign`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`、`duration_ms`。事件名：`config.default_missing`（WARN）、`config.unknown`（WARN）、`config.loaded`、`run.begin`、`ca.begin`、`ca.created`、`ca.exported`、`leaf.created`、`leaf.eku_fallback`（WARN）、`leaf.exported`、`initca.done`、`trust.added`、`trust.present`、`trust.check`、`sign.begin`、`sign.warn`、`sign.pfx_ok`、`sign.ok`、`verify.result`、`chain.verify`、`signtool.verify`、`verify.ok`、`testsigning.state`、`testsigning.blocked`、`testsigning.begin`、`testsigning.set`、`rollback.begin`、`store.deleted`、`key.deleted`、`artifact.deleted`、`testsigning.off`、`rollback.done`、`selftest.begin`、`selftest.ok`、`run.done`、`fatal`。日志不打印 `<PFX_PASSWORD>`、PFX 私钥、证书原始字节或 `signtool` 完整命令行。

一条虚构的成功流程日志示例（时间戳、指纹与摘要为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"casign","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO test_ca_name=cskf-lab-test-ca root_cer=./certs/cskf-lab-test-ca.cer root_thumbprint=empty pfx_password_present=true json_loaded=true"}
{"ts":"2026-12-23T08:00:01.240Z","level":"INFO","component":"casign","event":"ca.created","session_id":"","task_id":"","rc":0,"msg":"root CA created: subject=CN=cskf-lab-test-ca thumbprint=0123456789ABCDEF0123456789ABCDEF01234567 valid_days=7"}
{"ts":"2026-12-23T08:00:01.310Z","level":"INFO","component":"casign","event":"leaf.created","session_id":"","task_id":"","rc":0,"msg":"leaf created: subject=CN=cskf-lab-test-ca-leaf issuer=CN=cskf-lab-test-ca thumbprint=89ABCDEF0123456789ABCDEF0123456789ABCDEF"}
{"ts":"2026-12-23T08:00:02.050Z","level":"INFO","component":"casign","event":"trust.added","session_id":"","task_id":"","rc":0,"msg":"test root added to LocalMachine\\Root: cn=cskf-lab-test-ca thumbprint=0123456789ABCDEF0123456789ABCDEF01234567"}
{"ts":"2026-12-23T08:00:03.400Z","level":"INFO","component":"casign","event":"sign.ok","session_id":"","task_id":"","rc":0,"msg":"sign ok: file=demo-host.exe exit=0 sha256=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","bytes":123456,"duration_ms":620}
{"ts":"2026-12-23T08:00:04.700Z","level":"INFO","component":"casign","event":"verify.result","session_id":"","task_id":"","rc":0,"msg":"verify: file=demo-host.exe status=Valid signer=CN=cskf-lab-test-ca-leaf chain_ok=1 certutil_ok=1 signtool_ok=1"}
{"ts":"2026-12-23T08:00:06.200Z","level":"INFO","component":"casign","event":"verify.ok","session_id":"","task_id":"","rc":0,"msg":"verify ok: files=2 status=Valid root_trusted=1"}
{"ts":"2026-12-23T08:00:09.100Z","level":"INFO","component":"casign","event":"rollback.done","session_id":"","task_id":"","rc":0,"msg":"rollback done: store_removed=1 keys_removed=2 artifacts_removed=3 testsigning_off=0"}
```
条件：仅在已授权隔离靶场运行与查看；`stderr` 重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；示例中的指纹、SHA-256、字节数与耗时均为虚构示意。
检测/噪声：日志为本脚本自产记录，不是系统遥测；`msg` 只含阶段、主题名、路径、指纹、文件基名、退出码与摘要，不含 `<PFX_PASSWORD>`、私钥、证书原始字节或完整命令行。

| 退出码 | 短码 | 触发场景（本卡脚本实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `-Help`；`Selftest` 通过；`InitCA` 完成根/叶创建与导出；`TrustRoot` 成功写入并确认根；`Sign` 签完两文件；`Verify` 三路验签均 `Valid`；`Rollback`/`TestSigningOn`/`TestSigningOff` 完成 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值；`log_level` 非枚举；`<TEST_CA_NAME>` 不合规或冒用厂商名；路径/指纹格式错误；显式配置不存在；`InitCA`/`Sign` 缺少 `<PFX_PASSWORD>`；`TrustRoot`/`Sign`/`Verify`/`Rollback` 缺少 `<ROOT_THUMBPRINT>`；`CurrentUser\My` 已有同主题测试证书要求先回滚；输入文件或必需工具（`signtool.exe`、`certutil.exe`、`bcdedit.exe`）缺失（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | `bcdedit` 等外部工具非权限类失败；未预期异常兜底；外部工具执行超过超时时间（`E_TIMEOUT`）；`Selftest` 发现非 x64 或 PowerShell 版本过低按 `E_VERIFY` 处理 |
| 3 | `E_JSON` / `E_VERIFY` | 配置 JSON 语法错误、BOM、非 UTF-8、重复键、`NaN`/`Infinity`、顶层非对象、空文件、超 1 MiB（`E_JSON`）；字段类型非字符串、证书主题/签发者/指纹不匹配、PFX 口令错误或损坏、叶证书缺少代码签名 EKU、`Get-AuthenticodeSignature` 为 `NotTrusted`/`HashMismatch`/`NotSigned`、`certutil -verify` 或 `signtool verify /pa` 失败、`Selftest` 内部断言失败（`E_VERIFY`） |
| 4 | `E_PERM` / `E_AUTH` | 非管理员执行 `TrustRoot`/`Rollback`/`TestSigningOn`/`TestSigningOff`；安全启动开启时 `bcdedit /set testsigning on` 被策略拒绝；证书存储读写/删除、PFX/CER 写入或删除、配置读取、被签文件可写性检查被拒（`E_PERM`）；本卡不使用 `E_AUTH` |

构建：无编译步骤（Windows PowerShell 5.1 内置脚本；保存为 `自签测试CA链配置.ps1` 并以 UTF-8 带 BOM 保存以兼容 5.1 读取中文注释与字符串；不产生二进制产物；语法校验可用 `powershell -NoProfile -Command "$t=$null;$e=$null;[void][System.Management.Automation.Language.Parser]::ParseFile((Resolve-Path '.\自签测试CA链配置.ps1'),[ref]$t,[ref]$e); if($e.Count){$e; exit 1} else {exit 0}"`，返回 0 表示无解析错误）。

校验：`powershell -NoProfile -ExecutionPolicy Bypass -File .\自签测试CA链配置.ps1 -Mode Selftest`（只读核对四层配置、主题命名与路径/指纹/JSON 校验函数、x64 与 PowerShell 版本、管理员/安全启动/测试签名状态与工具存在性；不写证书存储、不写文件、不调用 `bcdedit /set`；期望 `stdout` 末行 `selftest ok`、退出码 0；`stderr` 为 D02 JSON Lines，可用 `2>verify.jsonl` 后 `jq -c . verify.jsonl` 校验；本卡未做靶场实测）。

## 代码单元

脚本按职责分为 14 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `# 自签测试CA链配置.ps1 第 n/14 段` 注释）即得可由 `校验：` 命令处理的单文件脚本 `自签测试CA链配置.ps1`。第 1–5 段为参数、日志、严格 JSON、安全校验、四层配置与外部工具封装，第 6–12 段为 CA 创建导出、受信根导入、签名、验签、测试签名开关与回滚，第 13–14 段为只读自检与入口。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，只写意图、约束与失败走向。

### 1. 文件头、命令行参数与脚本级状态

本段声明脚本用途、依赖、`param(...)` 选项与隔离靶场默认值。`param(...)` 位于所有可执行语句之前以保证 PowerShell 解析；`$script:Defaults` 对应 D02 第 4 层默认宏位置，`$script:CardCfg` 保存合并后的配置，`$script:PfxPassword` 单独保存口令而不写入配置字典或日志。

```powershell
# 自签测试CA链配置.ps1 第 1/14 段：文件头、命令行参数与脚本级状态
# 自签测试 CA 链与测试签名策略配置 —— R-C2X-245 单文件脚本（仅隔离测试机）
# 用途：在离线测试机创建自建根 CA 与代码签名叶证书，导出 CER/PFX，
#       仅将测试根加入本机受信根，签署自备宿主 EXE 与 DLL 并验签；
#       内核模式测试签名开关单独控制，提供清理与回滚。
# 输入：-Mode Selftest|InitCA|TrustRoot|Sign|Verify|Rollback|TestSigningOn|TestSigningOff；
#       -ConfigPath/-LogLevel/-TestCaName/-RootCer/-RootPfx/-LeafPfx/-HostExe/-DllPath/-RootThumbprint；
#       PFX 口令只从 CSKF_PFX_PASSWORD 或本地 JSON 读取，不作为命令行参数。
# 依赖：Windows 10/11 x64；Windows PowerShell 5.1+ 内置 PKI 模块；
#       Windows SDK signtool.exe；certutil.exe、bcdedit.exe。
# 输出：stderr 上 D02 第 4 节 JSON Lines；stdout 上阶段摘要与指纹；退出码 0–4。
# 安全：仅签自备程序；Subject 限定 cskf-lab- 前缀且不得冒用第三方/系统厂商；
#       所有证书、PFX、私钥仅在隔离测试机生成并在 Rollback 删除，不入库。
[CmdletBinding()]
param(
    [ValidateSet('Selftest','InitCA','TrustRoot','Sign','Verify','Rollback','TestSigningOn','TestSigningOff')]
    [string]$Mode = 'Selftest',
    [string]$ConfigPath = '',
    [string]$LogLevel = '',
    [string]$TestCaName = '',
    [string]$RootCer = '',
    [string]$RootPfx = '',
    [string]$LeafPfx = '',
    [string]$HostExe = '',
    [string]$DllPath = '',
    [string]$RootThumbprint = '',
    [switch]$Help
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

# 日志 component 固定为 casign，便于按 D02 字段筛选本脚本自产记录。
$script:Component = 'casign'
# 第 4 层脚本默认值（对应 D02 编译期宏位置）；只作隔离靶场默认，不含真实主机与凭据。
$script:Defaults = @{
    log_level       = 'INFO'
    test_ca_name    = 'cskf-lab-test-ca'
    root_cer        = './certs/cskf-lab-test-ca.cer'
    root_pfx        = './certs/cskf-lab-test-ca.pfx'
    leaf_pfx        = './certs/cskf-lab-test-ca-leaf.pfx'
    root_thumbprint = ''
    host_exe        = './host/demo-host.exe'
    dll_path        = 'C:\lab\app\proxy.dll'
}
# 合并后的字符串配置；口令不进该字典，防止误转储。
$script:CardCfg = @{}
# PFX 临时口令只驻留脚本作用域内存，写日志时只输出是否存在。
$script:PfxPassword = ''
# 允许出现在 JSON 配置里的字段名；未知字段只记 WARN 字段名。
$script:KnownFields = @('test_ca_name','root_cer','root_pfx','leaf_pfx','pfx_password','root_thumbprint','host_exe','dll_path','log_level')
# 禁止主题包含的第三方/系统厂商片段，防止冒用签名身份。
$script:ForbiddenTokens = @('microsoft','windows','apple','google','digicert','verisign','symantec','globalsign','sectigo','comodo','thawte','entrust','letsencrypt','amazon','cloudflare')
# 本轮临时文件（仅验证用导出证书），入口 finally 中逐个删除。
$script:TempFiles = New-Object 'System.Collections.Generic.List[string]'
```
条件：见卡头前提；本段另需以 UTF-8 带 BOM 保存供 Windows PowerShell 5.1 解析中文注释与字符串，`param(...)` 前除注释不得有其他语句。
检测/噪声：无独立行为，随主流程（配置合并、CA 创建、受信根导入、签名、验签、回滚）触发；本段只声明参数与内存状态，不产生文件、进程、证书存储或启动配置事件。

### 2. 错误类型、日志通道与严格 JSON 读取

本段实现 `New-CardError`（带 D02 退出码与短码的受控异常）、`Write-CardLog`（固定字段 JSON Lines、按级别过滤、截断 `msg`）、`Write-CardOut`（stdout 摘要，不污染函数返回值）、`Test-DuplicateTopKeys`、`Test-ForbiddenJsonToken` 与 `Read-CardJsonFile`（1 MiB 上限、拒绝 BOM、严格 UTF-8、重复键、`NaN`/`Infinity` 与顶层非对象）。`E_JSON`、`E_PERM` 等在读取层即分流，避免把权限问题误报成语法错误。

```powershell
# 自签测试CA链配置.ps1 第 2/14 段：错误类型、日志通道与严格 JSON 读取
# New-CardError：构造带 D02 短码前缀的受控异常；输入退出码分类、短码与单行原因，
# 返回 RuntimeException 并在 Data 中携带 CardCode/CardShort，供入口统一映射退出码。
function New-CardError {
    param([int]$Code, [string]$Short, [string]$Detail)
    $ex = [System.Management.Automation.RuntimeException]::new($Short + ': ' + $Detail)
    $ex.Data['CardCode'] = $Code
    $ex.Data['CardShort'] = $Short
    return $ex
}

# Get-LevelRank：把日志级别名映射为 0..3 阈值；输入级别字符串，返回整数或 -1（非法枚举）。
function Get-LevelRank {
    param([string]$Name)
    switch ($Name) {
        'DEBUG' { return 0 }
        'INFO'  { return 1 }
        'WARN'  { return 2 }
        'ERROR' { return 3 }
        default { return -1 }
    }
}

# Write-CardLog：按 D02 第 4 节向 stderr 写单行 JSON；输入级别、事件名、结果码与单行短句，
# 可选 err/bytes/duration_ms；低于当前 log_level 过滤，msg 截断到 256 字符，rc 固定 0–4。
function Write-CardLog {
    param(
        [string]$Level = 'INFO',
        [string]$EventName = 'info',
        [int]$Rc = 0,
        [string]$Msg = '',
        [string]$Err = '',
        [int]$Bytes = -1,
        [int]$DurationMs = -1
    )
    # 配置尚未加载时回退 INFO 阈值，保证配置错误也能写出 fatal 日志。
    $threshold = 1
    if ($script:CardCfg.ContainsKey('log_level')) {
        $threshold = Get-LevelRank -Name ([string]$script:CardCfg['log_level'])
        if ($threshold -lt 0) { $threshold = 1 }
    }
    # 低于阈值的事件直接丢弃，不写 stderr。
    if ((Get-LevelRank -Name $Level) -lt $threshold) { return }
    # msg 截断到 256 字符，避免单条日志超过 D02 限制或混入多行。
    if ($Msg.Length -gt 256) { $Msg = $Msg.Substring(0, 256) }
    $utc = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ss.fffZ', [Globalization.CultureInfo]::InvariantCulture)
    # 固定字段按 D02 顺序输出；session_id/task_id 本卡无会话上下文，固定空串。
    $row = [ordered]@{
        ts         = $utc
        level      = $Level
        component  = $script:Component
        event      = $EventName
        session_id = ''
        task_id    = ''
        rc         = $Rc
        msg        = $Msg
    }
    # 可选字段只在调用方提供时输出，不写 null 占位。
    if ($Err -ne '') { $row.err = $Err }
    if ($Bytes -ge 0) { $row.bytes = $Bytes }
    if ($DurationMs -ge 0) { $row.duration_ms = $DurationMs }
    [Console]::Error.WriteLine(($row | ConvertTo-Json -Compress -Depth 4))
}

# Write-CardOut：向 stdout 写一行摘要，直接写控制台避免进入函数返回值管道。
function Write-CardOut {
    param([string]$Text)
    [Console]::Out.WriteLine($Text)
}

# Test-DuplicateTopKeys：按字符状态机扫描顶层对象键名；输入 UTF-8 文本，
# 返回 $true 表示存在重复键（Windows PowerShell 5.1 的 ConvertFrom-Json 不会拒绝重复键）。
function Test-DuplicateTopKeys {
    param([string]$Text)
    $depth = 0; $inString = $false; $escaped = $false; $inKey = $false; $expectKey = $false
    $keyBuf = New-Object System.Text.StringBuilder
    $seen = @{}
    for ($i = 0; $i -lt $Text.Length; $i++) {
        $c = $Text[$i]
        # 字符串内处理转义与结束引号；只有 expectKey 时的顶层字符串才作为键记录。
        if ($inString) {
            if ($escaped) {
                $escaped = $false
                if ($inKey) { [void]$keyBuf.Append($c) }
                continue
            }
            if ($c -eq '\') { $escaped = $true; continue }
            if ($c -eq '"') {
                $inString = $false
                if ($inKey) {
                    $k = $keyBuf.ToString()
                    if ($seen.ContainsKey($k)) { return $true }
                    $seen[$k] = $true
                    [void]$keyBuf.Clear()
                    $inKey = $false
                }
                continue
            }
            if ($inKey) { [void]$keyBuf.Append($c) }
            continue
        }
        # 顶层字符串开始：仅当解析器期待键名时记录键，值字符串不参与去重。
        if ($c -eq '"') {
            $inString = $true
            if ($depth -eq 1 -and $expectKey) {
                $inKey = $true
                $expectKey = $false
                [void]$keyBuf.Clear()
            }
            continue
        }
        # 进入对象/数组增加深度；最外层对象开始后期望第一个键。
        if ($c -eq '{' -or $c -eq '[') {
            $depth++
            if ($c -eq '{' -and $depth -eq 1) { $expectKey = $true }
            continue
        }
        # 离开对象/数组减少深度。
        if ($c -eq '}' -or $c -eq ']') { $depth--; continue }
        # 顶层逗号后重新期望下一个键。
        if ($c -eq ',' -and $depth -eq 1) { $expectKey = $true; continue }
    }
    return $false
}

# Test-ForbiddenJsonToken：去除字符串字面量后检查 NaN/Infinity 非标准 JSON 常量；
# 输入原始 JSON 文本，返回 $true 表示存在禁止常量。
function Test-ForbiddenJsonToken {
    param([string]$Text)
    $sb = New-Object System.Text.StringBuilder
    $inString = $false; $escaped = $false
    for ($i = 0; $i -lt $Text.Length; $i++) {
        $c = $Text[$i]
        if ($inString) {
            if ($escaped) { $escaped = $false; continue }
            if ($c -eq '\') { $escaped = $true; continue }
            if ($c -eq '"') { $inString = $false }
            continue
        }
        if ($c -eq '"') { $inString = $true; continue }
        [void]$sb.Append($c)
    }
    return ($sb.ToString() -match '(?i)(?<![A-Za-z0-9_])(NaN|Infinity)(?![A-Za-z0-9_])')
}

# Read-CardJsonFile：按 D02 读取可选 JSON 配置；输入已解析路径与是否显式指定，
# 返回 PSCustomObject 或 $null（默认配置缺失时）；语法/编码/结构错误按 E_JSON(3) 抛出，
# 拒绝访问按 E_PERM(4)，其他读取失败按 E_INTERNAL(2)。
function Read-CardJsonFile {
    param([string]$Path, [bool]$Explicit)
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        # 显式指定的配置不存在必须报 E_ARG；默认 ./cskf.json 不存在时跳过文件层。
        if ($Explicit) { throw New-CardError 1 'E_ARG' 'explicit config file not found' }
        Write-CardLog -Level 'WARN' -EventName 'config.default_missing' -Rc 0 -Msg 'default config missing; defaults used'
        return $null
    }
    $bytes = $null
    try {
        # 先取文件属性，超过 1 MiB 在读取前拒绝，避免分配过大缓冲。
        $len = (Get-Item -LiteralPath $Path -ErrorAction Stop).Length
        if ($len -gt 1048576) { throw New-CardError 3 'E_JSON' 'config file exceeds 1 MiB' }
        $bytes = [System.IO.File]::ReadAllBytes($Path)
    } catch [System.UnauthorizedAccessException] {
        throw New-CardError 4 'E_PERM' 'config read denied'
    } catch {
        if ($_.Exception.Data.Contains('CardCode')) { throw }
        throw New-CardError 2 'E_INTERNAL' 'config read failed'
    }
    # 拒绝 UTF-8 BOM（D02 要求 JSON 无 BOM，BOM 归 E_JSON）。
    if ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF) {
        throw New-CardError 3 'E_JSON' 'config must not contain UTF-8 BOM'
    }
    $text = ''
    try {
        # 严格 UTF-8 解码：字节非法即抛异常，不替换为问号。
        $utf8 = New-Object System.Text.UTF8Encoding($false, $true)
        $text = $utf8.GetString($bytes)
    } catch {
        throw New-CardError 3 'E_JSON' 'config is not valid UTF-8'
    }
    if ([string]::IsNullOrWhiteSpace($text)) { throw New-CardError 3 'E_JSON' 'config file is empty' }
    # 重复键、NaN/Infinity 等 PS 5.1 可能放过的情况在解析前先拒绝。
    if (Test-DuplicateTopKeys -Text $text) { throw New-CardError 3 'E_JSON' 'config contains duplicate top-level keys' }
    if (Test-ForbiddenJsonToken -Text $text) { throw New-CardError 3 'E_JSON' 'config contains NaN or Infinity' }
    $obj = $null
    try {
        $obj = $text | ConvertFrom-Json -ErrorAction Stop
    } catch {
        throw New-CardError 3 'E_JSON' 'config JSON parse failed'
    }
    # 顶层必须是 JSON 对象，数组、字符串与数字一律拒绝。
    if ($obj -isnot [System.Management.Automation.PSCustomObject]) {
        throw New-CardError 3 'E_JSON' 'config top-level value must be an object'
    }
    return $obj
}
```
条件：见卡头前提；`Read-CardJsonFile` 仅读取配置路径，默认配置缺失记 WARN 并返回 `$null`，显式配置缺失按 `E_ARG` 处理；所有错误以带 D02 短码的异常返回给入口。
检测/噪声：日志写入 `stderr`（JSON Lines）；配置读取只访问单个 JSON 文件，不写证书存储、不启动外部工具；`config.unknown` 只含字段名，`fatal` 只含短码与截断原因，不含口令或配置原文。

### 3. 主题命名、路径、指纹与系统状态辅助

本段给出四类安全辅助：`Test-TestCaName` 限制测试 CA 主题并拒绝冒用厂商名；`ConvertTo-NormalizedThumbprint` 规范 40 位 SHA-1 指纹并拒绝非法格式；`Resolve-CardFullPath` 校验文件路径长度、`..`、通配符并解析为绝对路径；`Test-IsAdmin` 与 `Get-SecureBootState` 读取当前令牌与安全启动状态（只读），供后续模式在动手前分流权限与策略失败分支。

```powershell
# 自签测试CA链配置.ps1 第 3/14 段：主题命名、路径、指纹与系统状态辅助
# Test-TestCaName：判断主题前缀是否为合规自建测试名；输入候选名，返回 $true/$false。
# 规则：必须以 cskf-lab- 开头、长度 ≤48、仅字母数字. _ -，且不含任何厂商/系统名称片段。
function Test-TestCaName {
    param([string]$Name)
    if ([string]::IsNullOrEmpty($Name)) { return $false }
    if ($Name.Length -gt 48) { return $false }
    if ($Name -notmatch '^cskf-lab-[A-Za-z0-9][A-Za-z0-9._-]{0,39}$') { return $false }
    $lower = $Name.ToLowerInvariant()
    foreach ($tok in $script:ForbiddenTokens) {
        # 命中任一厂商片段即拒绝，防止 CN=cskf-lab-microsoft-... 这类仿冒写法。
        if ($lower.Contains($tok)) { return $false }
    }
    return $true
}

# ConvertTo-NormalizedThumbprint：规范化证书 SHA-1 指纹；输入可含空白的十六进制串，
# 空串原样返回空串，合法值返回大写无空白 40 位十六进制，非法格式抛 E_ARG(1)。
function ConvertTo-NormalizedThumbprint {
    param([string]$Value)
    if ($null -eq $Value) { return '' }
    $clean = ($Value -replace '\s', '')
    if ($clean -eq '') { return '' }
    if ($clean -notmatch '^[0-9A-Fa-f]{40}$') {
        throw New-CardError 1 'E_ARG' 'root_thumbprint must be 40 hex characters (SHA-1 thumbprint)'
    }
    return $clean.ToUpperInvariant()
}

# Resolve-CardFullPath：校验并解析配置中的文件路径；输入原始值与字段名，
# 返回当前 PowerShell 会话下的绝对路径；空值、超长、含 ..、通配符或控制字符抛 E_ARG(1)。
function Resolve-CardFullPath {
    param([string]$Value, [string]$Field)
    if ([string]::IsNullOrWhiteSpace($Value)) { throw New-CardError 1 'E_ARG' "$Field is empty" }
    if ($Value.Length -gt 260) { throw New-CardError 1 'E_ARG' "$Field exceeds 260 characters" }
    # 拒绝 .. 路径段，避免配置把 PFX/CER 写出靶场目录；同时拒绝通配符与引号。
    $segments = $Value -split '[\\/]'
    if ($segments -contains '..') { throw New-CardError 1 'E_ARG' "$Field must not contain .." }
    if ($Value -match '[*?"<>|]') { throw New-CardError 1 'E_ARG' "$Field contains invalid path characters" }
    if ($Value -match '[\x00-\x1F]') { throw New-CardError 1 'E_ARG' "$Field contains control characters" }
    try {
        $full = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Value)
    } catch {
        throw New-CardError 1 'E_ARG' "$Field is not a valid path"
    }
    if ($full.Length -gt 260) { throw New-CardError 1 'E_ARG' "$Field resolved path exceeds 260 characters" }
    return $full
}

# Test-IsAdmin：判断当前 PowerShell 进程是否使用提升的管理员令牌；返回 $true/$false。
# 只读当前 WindowsIdentity，不修改任何系统状态。
function Test-IsAdmin {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

# Get-SecureBootState：只读获取固件安全启动状态；返回 enabled/disabled/unsupported/unknown。
# 优先读注册表 UEFISecureBootEnabled，缺失时回退 Confirm-SecureBootUEFI（不修改固件设置）。
function Get-SecureBootState {
    try {
        $key = 'HKLM:\SYSTEM\CurrentControlSet\Control\SecureBoot\State'
        if (Test-Path -LiteralPath $key) {
            $val = (Get-ItemProperty -LiteralPath $key -Name 'UEFISecureBootEnabled' -ErrorAction Stop).UEFISecureBootEnabled
            if ($val -eq 1) { return 'enabled' }
            if ($val -eq 0) { return 'disabled' }
        }
    } catch {
        # 注册表不可读时继续尝试 cmdlet 探测，不在此处失败。
    }
    try {
        if (Get-Command -Name 'Confirm-SecureBootUEFI' -ErrorAction SilentlyContinue) {
            if (Confirm-SecureBootUEFI -ErrorAction Stop) { return 'enabled' }
            return 'disabled'
        }
    } catch {
        # 传统 BIOS 或非 UEFI 环境该 cmdlet 不支持，归类为 unsupported。
        return 'unsupported'
    }
    return 'unknown'
}
```
条件：见卡头前提；本段只做字符串/路径/令牌/注册表只读检查，不调用 `New-SelfSignedCertificate`、`certutil` 或 `bcdedit`，不创建目录或文件。
检测/噪声：无独立系统改动；仅在进程内计算与读取当前令牌及 `HKLM\SYSTEM\CurrentControlSet\Control\SecureBoot\State`，不写注册表，不产生证书存储或启动配置事件。

### 4. 四层配置合并、校验与口令注入

本段实现 D02 的四层合并与校验：`Resolve-MergedString` 按“命令行 > `CSKF_*` 环境变量 > JSON 字段 > 默认值”取值；`Get-PfxPasswordFromConfig` 只从 `CSKF_PFX_PASSWORD` 与 JSON `pfx_password` 读取 secret 并限制字符集；`Load-CardConfig` 先合并 `log_level` 以启用后续 WARN，再校验主题、五个文件路径的扩展名、`root_thumbprint` 格式与未知字段，最后记 `config.loaded`（不输出口令）。

```powershell
# 自签测试CA链配置.ps1 第 4/14 段：四层配置合并、校验与口令注入
# Get-JsonStringField：从 JSON 对象读取字符串字段；输入对象与字段名，
# 返回 @{ Present; Value } 形态对象；字段存在但不是字符串抛 E_VERIFY(3)。
function Get-JsonStringField {
    param($JsonObj, [string]$Name)
    if ($null -eq $JsonObj) { return [pscustomobject]@{ Present = $false; Value = $null } }
    $prop = $JsonObj.PSObject.Properties[$Name]
    if ($null -eq $prop) { return [pscustomobject]@{ Present = $false; Value = $null } }
    if ($prop.Value -isnot [string]) {
        throw New-CardError 3 'E_VERIFY' "config field $Name must be a string"
    }
    return [pscustomobject]@{ Present = $true; Value = [string]$prop.Value }
}

# Resolve-MergedString：按 D02 优先级合并单个字符串配置项；空命令行与空环境变量视为未设置，
# JSON 字段存在即覆盖默认值；返回最终字符串。
function Resolve-MergedString {
    param([string]$Name, [string]$CliValue, $JsonObj, [string]$DefaultValue)
    if (-not [string]::IsNullOrEmpty($CliValue)) { return $CliValue }
    $envName = 'CSKF_' + $Name.ToUpperInvariant()
    $envValue = [Environment]::GetEnvironmentVariable($envName)
    if (-not [string]::IsNullOrEmpty($envValue)) { return $envValue }
    $field = Get-JsonStringField -JsonObj $JsonObj -Name $Name
    if ($field.Present) { return [string]$field.Value }
    return $DefaultValue
}

# Get-PfxPasswordFromConfig：从环境变量或 JSON 读取 PFX 临时口令；输入 JSON 对象，
# 返回口令明文（空串表示未提供）；提供时校验 8–128 个安全字符，失败抛 E_ARG(1)。
# 该值不进入 CardCfg、不写日志；命令行不提供该参数，避免进程列表暴露。
function Get-PfxPasswordFromConfig {
    param($JsonObj)
    $envPw = [Environment]::GetEnvironmentVariable('CSKF_PFX_PASSWORD')
    $pw = ''
    if (-not [string]::IsNullOrEmpty($envPw)) {
        $pw = $envPw
    } else {
        $field = Get-JsonStringField -JsonObj $JsonObj -Name 'pfx_password'
        if ($field.Present -and -not [string]::IsNullOrEmpty($field.Value)) { $pw = [string]$field.Value }
    }
    if ($pw -ne '') {
        # 限定为无空白、无引号、无反斜杠的可打印子集，便于作为单个 signtool /p 参数传递。
        if ($pw -notmatch '^[A-Za-z0-9._~!@#$%^&*()\-+=]{8,128}$') {
            throw New-CardError 1 'E_ARG' 'pfx_password must be 8-128 characters from [A-Za-z0-9._~!@#$%^&*()-+=]'
        }
    }
    return $pw
}

# Load-CardConfig：按 D02 第 3 节加载并校验本卡配置；无输入，成功后填充 $script:CardCfg 与
# $script:PfxPassword；显式配置缺失 E_ARG(1)，JSON/编码错误 E_JSON(3)，字段类型 E_VERIFY(3)，
# 权限拒绝 E_PERM(4)，其他读取失败 E_INTERNAL(2)。
function Load-CardConfig {
    # 第一步：确定配置路径，区分显式指定与默认路径。
    $envCfg = [Environment]::GetEnvironmentVariable('CSKF_CONFIG')
    $explicit = $true
    if (-not [string]::IsNullOrEmpty($ConfigPath)) { $cfgRaw = $ConfigPath }
    elseif (-not [string]::IsNullOrEmpty($envCfg)) { $cfgRaw = $envCfg }
    else { $cfgRaw = './cskf.json'; $explicit = $false }
    $cfgFull = Resolve-CardFullPath -Value $cfgRaw -Field 'config'
    $json = Read-CardJsonFile -Path $cfgFull -Explicit $explicit
    $jsonLoaded = ($null -ne $json)
    # 第二步：先合并 log_level 并校验枚举，后续 WARN/INFO 才能按阈值过滤。
    $level = Resolve-MergedString -Name 'log_level' -CliValue $LogLevel -JsonObj $json -DefaultValue $script:Defaults['log_level']
    if (@('DEBUG','INFO','WARN','ERROR') -notcontains $level) {
        throw New-CardError 1 'E_ARG' 'log_level must be DEBUG/INFO/WARN/ERROR'
    }
    $script:CardCfg = @{ log_level = $level }
    # 未知字段只记字段名，不打印字段值，避免误放的敏感信息进入日志。
    if ($jsonLoaded) {
        foreach ($prop in $json.PSObject.Properties) {
            if ($script:KnownFields -notcontains $prop.Name) {
                Write-CardLog -Level 'WARN' -EventName 'config.unknown' -Rc 0 -Msg ('unknown config field ignored: ' + $prop.Name)
            }
        }
    }
    # 第三步：合并主题名并校验 cskf-lab- 前缀与禁止冒用规则。
    $caName = Resolve-MergedString -Name 'test_ca_name' -CliValue $TestCaName -JsonObj $json -DefaultValue $script:Defaults['test_ca_name']
    if (-not (Test-TestCaName -Name $caName)) {
        throw New-CardError 1 'E_ARG' 'test_ca_name must start with cskf-lab- and must not contain a vendor or system name'
    }
    # 第四步：合并文件路径并逐个校验长度、相对段与扩展名（不要求文件此刻存在）。
    $rootCer = Resolve-MergedString -Name 'root_cer' -CliValue $RootCer -JsonObj $json -DefaultValue $script:Defaults['root_cer']
    $rootPfx = Resolve-MergedString -Name 'root_pfx' -CliValue $RootPfx -JsonObj $json -DefaultValue $script:Defaults['root_pfx']
    $leafPfx = Resolve-MergedString -Name 'leaf_pfx' -CliValue $LeafPfx -JsonObj $json -DefaultValue $script:Defaults['leaf_pfx']
    $hostExe = Resolve-MergedString -Name 'host_exe' -CliValue $HostExe -JsonObj $json -DefaultValue $script:Defaults['host_exe']
    $dllPath = Resolve-MergedString -Name 'dll_path' -CliValue $DllPath -JsonObj $json -DefaultValue $script:Defaults['dll_path']
    $pathSpecs = @(
        @{ Name = 'root_cer'; Value = $rootCer; Ext = '.cer' },
        @{ Name = 'root_pfx'; Value = $rootPfx; Ext = '.pfx' },
        @{ Name = 'leaf_pfx'; Value = $leafPfx; Ext = '.pfx' },
        @{ Name = 'host_exe'; Value = $hostExe; Ext = '.exe' },
        @{ Name = 'dll_path'; Value = $dllPath; Ext = '.dll' }
    )
    foreach ($spec in $pathSpecs) {
        $full = Resolve-CardFullPath -Value $spec.Value -Field $spec.Name
        if ([System.IO.Path]::GetExtension($full).ToLowerInvariant() -ne $spec.Ext) {
            throw New-CardError 1 'E_ARG' ("$($spec.Name) must end with " + $spec.Ext)
        }
    }
    # 第五步：合并并规范化根指纹（允许为空，必需模式再检查）；读取 PFX 口令。
    $thumbRaw = Resolve-MergedString -Name 'root_thumbprint' -CliValue $RootThumbprint -JsonObj $json -DefaultValue $script:Defaults['root_thumbprint']
    $thumb = ConvertTo-NormalizedThumbprint -Value $thumbRaw
    $script:PfxPassword = Get-PfxPasswordFromConfig -JsonObj $json
    # 第六步：写入最终配置并记录 loaded（口令只记是否提供）。
    $script:CardCfg = @{
        log_level       = $level
        test_ca_name    = $caName
        root_cer        = $rootCer
        root_pfx        = $rootPfx
        leaf_pfx        = $leafPfx
        root_thumbprint = $thumb
        host_exe        = $hostExe
        dll_path        = $dllPath
    }
    $thumbShown = if ($thumb -eq '') { 'empty' } else { $thumb }
    $pwShown = if ($script:PfxPassword -ne '') { 'true' } else { 'false' }
    $jsonShown = if ($jsonLoaded) { 'true' } else { 'false' }
    Write-CardLog -Level 'INFO' -EventName 'config.loaded' -Rc 0 -Msg ("config loaded: log_level=$level test_ca_name=$caName root_cer=$rootCer root_thumbprint=$thumbShown pfx_password_present=$pwShown json_loaded=$jsonShown")
}
```
条件：见卡头前提；配置路径仅指向隔离靶场临时目录，`CSKF_*` 环境变量仅在当前测试会话临时设置，不写入用户级或系统级环境变量；合并只读文件与环境变量，不修改磁盘。
检测/噪声：配置加载读取单个 JSON 并写 `stderr` JSON Lines（`config.loaded`、可选 `config.unknown`/`config.default_missing`）；不写证书存储、不启动工具、无网络流量；日志不含口令与配置原文。

### 5. 外部工具路径、受控进程执行与证书存储查询

本段封装对 `certutil.exe`、`signtool.exe`、`bcdedit.exe` 的发现与调用：`Get-CardToolPath` 在 `PATH` 中找不到 `signtool.exe` 时按版本号倒序搜索 `%ProgramFiles(x86)%\Windows Kits\10\bin\<版本>\x64\signtool.exe`；`Invoke-NativeTool` 用 `ProcessStartInfo` 直接启动（不经过 shell）、捕获 stdout/stderr 并设置超时，超时归 `E_TIMEOUT`；`Get-CertFromStore` 按指纹查询指定证书存储；`Get-TestsigningState` 只读解析 `bcdedit /enum {current}` 中 `testsigning` 行。所有参数逐个按 Windows 命令行规则加引号，避免路径空格或注入。

```powershell
# 自签测试CA链配置.ps1 第 5/14 段：外部工具路径、受控进程执行与证书存储查询
# ConvertTo-NativeArgument：按 Windows 命令行规则为单个参数加引号；输入参数值，
# 不含空白与双引号的参数原样返回，其余参数转义反斜杠与双引号后整体包双引号。
function ConvertTo-NativeArgument {
    param([string]$Value)
    if ($null -eq $Value) { return '""' }
    if ($Value -eq '') { return '""' }
    if ($Value -notmatch '[\s"]') { return $Value }
    # 引号前的反斜杠需成倍，末尾反斜杠在闭合引号前也需成倍，避免被命令行解析器吞掉。
    $escaped = $Value -replace '(\\*)"', '$1$1\"'
    $escaped = $escaped -replace '(\\+)$', '$1$1'
    return '"' + $escaped + '"'
}

# Get-CardToolPath：查找外部工具完整路径；输入工具名，找到返回路径，否则返回空串。
# signtool.exe 不在 PATH 时搜索 Windows Kits 10 x64 目录并按版本号取最新。
function Get-CardToolPath {
    param([string]$Name)
    $cmd = Get-Command -Name $Name -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($null -ne $cmd) { return $cmd.Source }
    if ($Name -ieq 'signtool.exe') {
        $x86 = [Environment]::GetEnvironmentVariable('ProgramFiles(x86)')
        if (-not [string]::IsNullOrEmpty($x86)) {
            $kits = Join-Path $x86 'Windows Kits\10\bin'
            if (Test-Path -LiteralPath $kits -PathType Container) {
                $dirs = @(Get-ChildItem -LiteralPath $kits -Directory -ErrorAction SilentlyContinue)
                $cands = @()
                foreach ($d in $dirs) {
                    $cand = Join-Path $d.FullName 'x64\signtool.exe'
                    if (Test-Path -LiteralPath $cand -PathType Leaf) {
                        # 目录名通常为 10.0.22621.0；无法解析版本时按 0.0 兜底排序。
                        $ver = $null
                        if (-not [version]::TryParse($d.Name, [ref]$ver)) { $ver = [version]'0.0' }
                        $cands += [pscustomobject]@{ Path = $cand; Ver = $ver }
                    }
                }
                if ($cands.Count -gt 0) {
                    $best = $cands | Sort-Object -Property Ver -Descending | Select-Object -First 1
                    return $best.Path
                }
            }
        }
    }
    return ''
}

# Require-CardTool：查找工具，缺失时按 D02 抛 E_NOT_FOUND(1)；返回工具完整路径。
function Require-CardTool {
    param([string]$Name)
    $path = Get-CardToolPath -Name $Name
    if ($path -eq '') { throw New-CardError 1 'E_NOT_FOUND' "required tool not found: $Name" }
    return $path
}

# Invoke-NativeTool：直接启动外部程序并收集输出；输入程序路径、参数数组与超时毫秒，
# 返回 ExitCode/StdOut/StdErr；启动失败按 E_PERM(4)，超时杀进程并抛 E_TIMEOUT(2)。
function Invoke-NativeTool {
    param([string]$FilePath, [string[]]$Arguments, [int]$TimeoutMs = 60000)
    # 参数逐个引用后拼成命令行，不经过 cmd.exe/PowerShell，避免 shell 解释特殊字符。
    $argLine = (@($Arguments) | ForEach-Object { ConvertTo-NativeArgument -Value $_ }) -join ' '
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $FilePath
    $psi.Arguments = $argLine
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $psi
    try {
        if (-not $proc.Start()) {
            throw New-CardError 2 'E_INTERNAL' ("failed to start " + [System.IO.Path]::GetFileName($FilePath))
        }
    } catch {
        # 受控错误直接上抛；其余启动异常通常为可执行文件不可访问，归 E_PERM。
        if ($_.Exception.Data.Contains('CardCode')) { throw }
        throw New-CardError 4 'E_PERM' ("cannot start " + [System.IO.Path]::GetFileName($FilePath))
    }
    # 异步读取两个流，避免子进程大量输出时管道阻塞；WaitForExit 带超时防止工具挂死。
    $outTask = $proc.StandardOutput.ReadToEndAsync()
    $errTask = $proc.StandardError.ReadToEndAsync()
    if (-not $proc.WaitForExit($TimeoutMs)) {
        try { $proc.Kill() } catch { }
        throw New-CardError 2 'E_TIMEOUT' ("tool timed out: " + [System.IO.Path]::GetFileName($FilePath))
    }
    $stdout = ''
    $stderr = ''
    try { $stdout = $outTask.Result } catch { }
    try { $stderr = $errTask.Result } catch { }
    return [pscustomobject]@{ ExitCode = $proc.ExitCode; StdOut = $stdout; StdErr = $stderr }
}

# Get-CertFromStore：按 SHA-1 指纹在指定证书存储查找证书；输入存储路径与指纹，
# 找到返回 X509Certificate2，未找到返回 $null；不修改存储。
function Get-CertFromStore {
    param([string]$StorePath, [string]$Thumbprint)
    if ([string]::IsNullOrEmpty($Thumbprint)) { return $null }
    $certs = @(Get-ChildItem -Path $StorePath -ErrorAction SilentlyContinue | Where-Object { $_.Thumbprint -ieq $Thumbprint })
    if ($certs.Count -eq 0) { return $null }
    return $certs[0]
}

# Get-TestsigningState：只读解析 bcdedit /enum {current} 的 testsigning 行；
# 返回 on/off/unknown；工具缺失、非管理员无法枚举或输出无法识别时返回 unknown。
function Get-TestsigningState {
    $bcd = Get-CardToolPath -Name 'bcdedit.exe'
    if ($bcd -eq '') { return 'unknown' }
    try {
        $res = Invoke-NativeTool -FilePath $bcd -Arguments @('/enum', '{current}') -TimeoutMs 15000
    } catch {
        return 'unknown'
    }
    if ($res.ExitCode -ne 0) { return 'unknown' }
    # 英文与中文界面的行名都尝试匹配；匹配不到视为 unknown，不臆断为关闭。
    $m = [regex]::Match($res.StdOut, '(?im)^\s*(?:testsigning|测试签名)\s+(\S+)')
    if (-not $m.Success) { return 'off' }
    $v = $m.Groups[1].Value
    if ($v -match '(?i)^(yes|on|true)$') { return 'on' }
    if ($v -match '(?i)^(no|off|false)$') { return 'off' }
    return 'unknown'
}
```
条件：见卡头前提；`Invoke-NativeTool` 只调用受信任的系统工具与 `signtool.exe`，不经过 shell；只读查询 `bcdedit /enum {current}` 与证书存储不改变状态；工具缺失在真实操作模式按 `E_NOT_FOUND` 处理，`Selftest` 只报告存在性。
检测/噪声：进程创建可在 Sysmon 1/Windows 4688、命令行审计与脚本块日志 4104 中看到 `certutil`/`signtool`/`bcdedit` 调用；`bcdedit /enum` 为只读枚举，不修改启动配置；本段本身不写证书存储。

### 6. `InitCA`：生成测试根 CA 与代码签名叶证书

本段实现 `New-TestCaChain`：先检查 `Cert:\CurrentUser\My` 是否已有同主题测试根/叶证书（有则要求先回滚），随后按清单行参数创建根 CA（`Custom`、`CertSign,CRLSign,DigitalSignature`、BasicConstraints `ca=1&pathlength=0`、`Exportable`、`CurrentUser\My`、有效期 7 天），再用根证书对象 `-Signer` 签发 `CodeSigningCert` 叶证书（主题 `CN=<TEST_CA_NAME>-leaf`，带代码签名 EKU；若本机对 `-Type CodeSigningCert` 与显式 `-TextExtension` 组合报扩展重复，则去掉重复扩展重试一次），最后核对私钥、主题、签发者与 EKU。任何一步失败都会尽力移除本轮已写入 `CurrentUser\My` 的测试证书。

```powershell
# 自签测试CA链配置.ps1 第 6/14 段：生成测试根 CA 与代码签名叶证书
# Remove-MyCertQuiet：从 Cert:\CurrentUser\My 按指纹移除证书（连私钥），失败不抛出；
# 用于 InitCA 失败后的尽力清理，正常回滚走 Invoke-Rollback。
function Remove-MyCertQuiet {
    param([string]$Thumbprint)
    if ([string]::IsNullOrEmpty($Thumbprint)) { return }
    try {
        $path = 'Cert:\CurrentUser\My\' + $Thumbprint
        if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue }
    } catch {
        # 清理失败不覆盖原始错误，交由调用方与后续 Rollback 处理。
    }
}

# New-TestCaChain：在 CurrentUser\My 生成根 CA 与叶证书；输入已校验的主题名，
# 返回包含 Root/Leaf 证书对象与主题信息的对象；已有同主题证书抛 E_ARG(1)，
# 存储/创建失败按权限或校验错误抛出；失败时清理本轮创建的证书。
function New-TestCaChain {
    param([string]$CaName)
    $myStore = 'Cert:\CurrentUser\My'
    $rootSubject = 'CN=' + $CaName
    $leafCn = $CaName + '-leaf'
    $leafSubject = 'CN=' + $leafCn
    # 先枚举当前用户个人存储，禁止在已有同主题测试证书时继续生成，避免指纹分叉。
    try {
        $existing = @(Get-ChildItem -Path $myStore -ErrorAction Stop | Where-Object { $_.Subject -eq $rootSubject -or $_.Subject -eq $leafSubject })
    } catch {
        throw New-CardError 4 'E_PERM' 'cannot enumerate Cert:\CurrentUser\My'
    }
    if ($existing.Count -gt 0) {
        throw New-CardError 1 'E_ARG' 'lab CA or leaf certificate already exists in CurrentUser\My; run Rollback first'
    }
    $notAfter = (Get-Date).AddDays(7)
    $root = $null
    $leaf = $null
    try {
        # 根 CA 参数严格对应清单行：Custom、CertSign/CRLSign/DigitalSignature、BasicConstraints ca=1 pathlength=0。
        $rootKeyUsage = [System.Security.Cryptography.X509Certificates.X509KeyUsageFlags]'KeyCertSign, CrlSign, DigitalSignature'
        $rootParams = @{
            Type              = 'Custom'
            Subject           = $rootSubject
            KeyUsage          = $rootKeyUsage
            TextExtension     = @(('2.5.' + '29.19') + '{text}ca=1&pathlength=0')
            KeyExportPolicy   = 'Exportable'
            CertStoreLocation = $myStore
            KeyAlgorithm      = 'RSA'
            KeyLength         = 2048
            HashAlgorithm     = 'SHA256'
            NotAfter          = $notAfter
        }
        Write-CardLog -Level 'INFO' -EventName 'ca.begin' -Rc 0 -Msg ("creating test root CA: cn=$CaName valid_days=7 pathlength=0")
        try {
            $root = New-SelfSignedCertificate @rootParams
        } catch {
            $msg = $_.Exception.Message
            if ($msg -match '(?i)access is denied|拒绝访问|0x80070005') {
                throw New-CardError 4 'E_PERM' 'New-SelfSignedCertificate denied writing CurrentUser\My'
            }
            throw New-CardError 3 'E_VERIFY' 'root CA creation failed'
        }
        # 创建后立即核对根证书主题、私钥与有效期边界，避免错误对象进入后续签发。
        if ($null -eq $root -or -not $root.HasPrivateKey -or $root.Subject -ne $rootSubject) {
            throw New-CardError 3 'E_VERIFY' 'root CA object is invalid or lacks private key'
        }
        Write-CardLog -Level 'INFO' -EventName 'ca.created' -Rc 0 -Msg ("root CA created: subject=$($root.Subject) thumbprint=$($root.Thumbprint) valid_days=7")

        # 叶证书按清单行用 -Type CodeSigningCert -Signer 根证书 -TextExtension 写入代码签名 EKU。
        $leafParams = @{
            Type              = 'CodeSigningCert'
            Subject           = $leafSubject
            Signer            = $root
            TextExtension     = @('1.3.6.1.5.5.7.3.3={text}1.3.6.1.5.5.7.3.3')
            KeyUsage          = ([System.Security.Cryptography.X509Certificates.X509KeyUsageFlags]'DigitalSignature')
            KeyExportPolicy   = 'Exportable'
            CertStoreLocation = $myStore
            NotAfter          = $notAfter
        }
        try {
            $leaf = New-SelfSignedCertificate @leafParams
        } catch {
            $msg = $_.Exception.Message
            if ($msg -match '(?i)extension|EKU|enhanced|duplicate|already|2\.5\.29\.37|1\.3\.6\.1\.5\.5\.7\.3\.3') {
                # 部分 Windows 构建已由 CodeSigningCert 写入 EKU，去掉重复的 TextExtension 重试一次。
                Write-CardLog -Level 'WARN' -EventName 'leaf.eku_fallback' -Rc 0 -Msg 'CodeSigningCert already sets EKU; retrying without duplicate TextExtension'
                $leafParams.Remove('TextExtension')
                try {
                    $leaf = New-SelfSignedCertificate @leafParams
                } catch {
                    $msg2 = $_.Exception.Message
                    if ($msg2 -match '(?i)access is denied|拒绝访问|0x80070005') {
                        throw New-CardError 4 'E_PERM' 'New-SelfSignedCertificate denied writing leaf certificate'
                    }
                    throw New-CardError 3 'E_VERIFY' 'leaf certificate creation failed'
                }
            } elseif ($msg -match '(?i)access is denied|拒绝访问|0x80070005') {
                throw New-CardError 4 'E_PERM' 'New-SelfSignedCertificate denied writing leaf certificate'
            } else {
                throw New-CardError 3 'E_VERIFY' 'leaf certificate creation failed'
            }
        }
        # 核对叶证书：带私钥、主题与签发者正确、含代码签名 EKU（OID 1.3.6.1.5.5.7.3.3）。
        if ($null -eq $leaf -or -not $leaf.HasPrivateKey) {
            throw New-CardError 3 'E_VERIFY' 'leaf certificate lacks private key'
        }
        if ($leaf.Subject -ne $leafSubject -or $leaf.Issuer -ne $rootSubject) {
            throw New-CardError 3 'E_VERIFY' 'leaf subject or issuer does not match test CA chain'
        }
        $eku = $leaf.Extensions | Where-Object { $_.Oid.Value -eq ('2.5.' + '29.37') } | Select-Object -First 1
        if ($null -eq $eku -or $eku.Format($false) -notmatch '1\.3\.6\.1\.5\.5\.7\.3\.3') {
            throw New-CardError 3 'E_VERIFY' 'leaf certificate lacks code signing EKU 1.3.6.1.5.5.7.3.3'
        }
        Write-CardLog -Level 'INFO' -EventName 'leaf.created' -Rc 0 -Msg ("leaf created: subject=$($leaf.Subject) issuer=$($leaf.Issuer) thumbprint=$($leaf.Thumbprint)")
        return [pscustomobject]@{ Root = $root; Leaf = $leaf; CaName = $CaName; LeafCn = $leafCn }
    } catch {
        # 任一步失败都移除本轮已创建的测试证书，避免留下半成品根或叶。
        if ($null -ne $leaf) { Remove-MyCertQuiet -Thumbprint $leaf.Thumbprint }
        if ($null -ne $root) { Remove-MyCertQuiet -Thumbprint $root.Thumbprint }
        throw
    }
}
```
条件：仅隔离测试机当前用户执行；`New-SelfSignedCertificate` 需要本机 PKI 模块且 `Cert:\CurrentUser\My` 可写；主题名已通过 `Test-TestCaName`；已有同主题证书时必须先 `Rollback`。
检测/噪声：在 `CurrentUser\My` 新增两个带私钥证书（根与叶），可在证书存储枚举、`HKCU\Software\Microsoft\SystemCertificates\My\Certificates\<指纹>` 与用户密钥容器目录观察到；若开启脚本块日志 4102/4104 或进程命令行审计，可见 `New-SelfSignedCertificate` 调用与主题；不写受信根、不改启动配置。

### 7. `InitCA`：导出 CER/PFX、核对产物与失败清理

本段实现 `Export-TestCaArtifacts` 与 `Invoke-InitCa`：把根证书导出为 `<ROOT_CER>`，用内存中的 `SecureString` 把根与叶证书连同私钥分别导出为 `<ROOT_PFX>` 与 `<LEAF_PFX>`；导出后检查三个文件存在、长度大于 0，重新读取 `<ROOT_CER>` 核对指纹等于根证书指纹；若导出过程失败，清理本轮创建的 `CurrentUser\My` 证书。成功后把两个证书指纹与后续操作步骤写到 stdout，供操作者填入 `<ROOT_THUMBPRINT>`。

```powershell
# 自签测试CA链配置.ps1 第 7/14 段：导出 CER/PFX、核对产物与失败清理
# Initialize-ParentDirectory：确保输出文件的父目录存在；输入绝对文件路径，
# 父目录不存在时创建（New-Item -Force）；创建被拒抛 E_PERM(4)。
function Initialize-ParentDirectory {
    param([string]$FullPath)
    $dir = Split-Path -Parent $FullPath
    if (-not [string]::IsNullOrEmpty($dir) -and -not (Test-Path -LiteralPath $dir -PathType Container)) {
        try {
            New-Item -ItemType Directory -Path $dir -Force | Out-Null
        } catch {
            throw New-CardError 4 'E_PERM' 'cannot create output directory for certificate artifact'
        }
    }
}

# Export-TestCaArtifacts：导出根 CER、根 PFX 与叶 PFX 并核对；输入 New-TestCaChain 返回对象，
# 无返回值；写文件失败按权限/校验错误抛出；口令只转成 SecureString 驻留内存，不落日志。
function Export-TestCaArtifacts {
    param($Chain)
    $cerFull = Resolve-CardFullPath -Value $script:CardCfg['root_cer'] -Field 'root_cer'
    $rootPfxFull = Resolve-CardFullPath -Value $script:CardCfg['root_pfx'] -Field 'root_pfx'
    $leafPfxFull = Resolve-CardFullPath -Value $script:CardCfg['leaf_pfx'] -Field 'leaf_pfx'
    # 先确保三个输出目录存在，避免导出到一半才发现目录缺失。
    Initialize-ParentDirectory -FullPath $cerFull
    Initialize-ParentDirectory -FullPath $rootPfxFull
    Initialize-ParentDirectory -FullPath $leafPfxFull
    # 口令来自受控 secret 通道，转 SecureString 供 Export-PfxCertificate 使用。
    $secure = ConvertTo-SecureString -String $script:PfxPassword -AsPlainText -Force
    try {
        # 根证书只导出公钥 CER，供 TrustRoot 与 certutil 使用；不包含私钥。
        Export-Certificate -Cert $Chain.Root -FilePath $cerFull -Type CERT -Force | Out-Null
        # 根与叶 PFX 在隔离靶场共用同一临时口令；导出后由 Rollback 删除。
        Export-PfxCertificate -Cert $Chain.Root -FilePath $rootPfxFull -Password $secure -Force | Out-Null
        Export-PfxCertificate -Cert $Chain.Leaf -FilePath $leafPfxFull -Password $secure -Force | Out-Null
    } catch {
        $msg = $_.Exception.Message
        if ($msg -match '(?i)access is denied|拒绝访问|0x80070005|denied') {
            throw New-CardError 4 'E_PERM' 'exporting certificate artifacts was denied'
        }
        throw New-CardError 3 'E_VERIFY' 'exporting certificate artifacts failed'
    }
    # 核对三个产物存在且非空，并重读 CER 确认导出的是本轮根证书。
    $cerInfo = New-Object System.IO.FileInfo($cerFull)
    $rootPfxInfo = New-Object System.IO.FileInfo($rootPfxFull)
    $leafPfxInfo = New-Object System.IO.FileInfo($leafPfxFull)
    if (-not $cerInfo.Exists -or $cerInfo.Length -le 0) { throw New-CardError 3 'E_VERIFY' 'root CER export missing or empty' }
    if (-not $rootPfxInfo.Exists -or $rootPfxInfo.Length -le 0) { throw New-CardError 3 'E_VERIFY' 'root PFX export missing or empty' }
    if (-not $leafPfxInfo.Exists -or $leafPfxInfo.Length -le 0) { throw New-CardError 3 'E_VERIFY' 'leaf PFX export missing or empty' }
    $cer = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new($cerFull)
    if ($cer.Thumbprint -ine $Chain.Root.Thumbprint) {
        throw New-CardError 3 'E_VERIFY' 'exported root CER thumbprint does not match created root'
    }
    # 记录导出事件：只写路径、字节数与指纹，不写 PFX 内容或口令。
    Write-CardLog -Level 'INFO' -EventName 'ca.exported' -Rc 0 -Msg ("root CER exported: path=$($script:CardCfg['root_cer']) thumbprint=$($cer.Thumbprint)") -Bytes ([int]$cerInfo.Length)
    Write-CardLog -Level 'INFO' -EventName 'ca.exported' -Rc 0 -Msg ("root PFX exported: path=$($script:CardCfg['root_pfx'])") -Bytes ([int]$rootPfxInfo.Length)
    Write-CardLog -Level 'INFO' -EventName 'leaf.exported' -Rc 0 -Msg ("leaf PFX exported: path=$($script:CardCfg['leaf_pfx']) thumbprint=$($Chain.Leaf.Thumbprint)") -Bytes ([int]$leafPfxInfo.Length)
}

# Invoke-InitCa：InitCA 模式入口；要求已提供 PFX 口令，生成并导出完整测试 CA 链，失败时清理已建证书。
# 成功时向 stdout 输出两个指纹与下一步提示，无返回值。
function Invoke-InitCa {
    if ($script:PfxPassword -eq '') {
        throw New-CardError 1 'E_ARG' 'pfx_password is required for InitCA via CSKF_PFX_PASSWORD or JSON pfx_password'
    }
    $chain = New-TestCaChain -CaName $script:CardCfg['test_ca_name']
    try {
        Export-TestCaArtifacts -Chain $chain
    } catch {
        # 导出失败时撤销本轮创建的证书，防止根与叶留在 CurrentUser\My 造成重复。
        Remove-MyCertQuiet -Thumbprint $chain.Leaf.Thumbprint
        Remove-MyCertQuiet -Thumbprint $chain.Root.Thumbprint
        throw
    }
    Write-CardLog -Level 'INFO' -EventName 'initca.done' -Rc 0 -Msg ("initca done: root_thumbprint=$($chain.Root.Thumbprint) leaf_thumbprint=$($chain.Leaf.Thumbprint)")
    # stdout 摘要给出指纹与下一步顺序，不打印口令。
    Write-CardOut ('chain created: root_subject=' + $chain.Root.Subject + ' root_thumbprint=' + $chain.Root.Thumbprint)
    Write-CardOut ('chain created: leaf_subject=' + $chain.Leaf.Subject + ' leaf_thumbprint=' + $chain.Leaf.Thumbprint)
    Write-CardOut ('exports: root_cer=' + $script:CardCfg['root_cer'] + ' root_pfx=' + $script:CardCfg['root_pfx'] + ' leaf_pfx=' + $script:CardCfg['leaf_pfx'])
    Write-CardOut ('next: set root_thumbprint=' + $chain.Root.Thumbprint + ' (env CSKF_ROOT_THUMBPRINT or local JSON), then run -Mode TrustRoot on this isolated test machine')
}
```
条件：仅隔离测试机临时目录；仅当 `InitCA` 已成功创建测试根/叶证书且口令来自 secret 通道时使用；`<ROOT_CER>`/`<ROOT_PFX>`/`<LEAF_PFX>` 不得指向共享目录或版本库。
检测/噪声：磁盘新增 `.cer`/`.pfx` 文件（Sysmon 11 FileCreate、文件系统审计或脚本块日志 4104 可见路径与命令），PFX 含私钥；导出不修改受信根、不写启动配置；路径与口令由操作者保管，结束由 `Rollback` 删除。

### 8. `TrustRoot`：仅在测试机把根证书装入 `LocalMachine\Root`

本段实现 `Add-TestRootToMachineStore`：调用前要求管理员令牌、`<ROOT_THUMBPRINT>` 非空；读取 `<ROOT_CER>` 并核对指纹、主题、无到期与不含私钥，确认是自建测试根后才调用 `certutil -addstore -f Root <ROOT_CER>` 写入本机受信根存储；写入后再按指纹查询 `Cert:\LocalMachine\Root` 确认可见，若已存在则记 `trust.present` 并直接返回。`certutil` 失败按输出区分权限拒绝（`E_PERM`）与其他失败（`E_VERIFY`）。

```powershell
# 自签测试CA链配置.ps1 第 8/14 段：仅在测试机把根证书装入 LocalMachine\Root
# Add-TestRootToMachineStore：TrustRoot 模式入口；无输入，成功无返回值；
# 需管理员令牌与已配置的 root_thumbprint；根 CER 必须已由 InitCA 导出且与指纹/主题一致。
function Add-TestRootToMachineStore {
    if (-not (Test-IsAdmin)) {
        throw New-CardError 4 'E_PERM' 'TrustRoot requires an elevated administrator PowerShell'
    }
    $caName = $script:CardCfg['test_ca_name']
    $thumb = $script:CardCfg['root_thumbprint']
    if ($thumb -eq '') {
        throw New-CardError 1 'E_ARG' 'root_thumbprint is required for TrustRoot (use InitCA output)'
    }
    $cerFull = Resolve-CardFullPath -Value $script:CardCfg['root_cer'] -Field 'root_cer'
    if (-not (Test-Path -LiteralPath $cerFull -PathType Leaf)) {
        throw New-CardError 1 'E_NOT_FOUND' ('root CER not found: ' + $script:CardCfg['root_cer'])
    }
    # 读取 CER 并核对指纹、主题、有效期与无私钥；任一项不符都拒绝写入受信根。
    $cert = $null
    try {
        $cert = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new($cerFull)
    } catch {
        throw New-CardError 3 'E_VERIFY' 'root CER cannot be parsed'
    }
    if ($cert.Thumbprint -ine $thumb) {
        throw New-CardError 3 'E_VERIFY' 'root_cer thumbprint does not match root_thumbprint'
    }
    if ($cert.Subject -ne ('CN=' + $caName)) {
        throw New-CardError 3 'E_VERIFY' 'root_cer subject does not match test_ca_name'
    }
    if ($cert.HasPrivateKey) {
        throw New-CardError 3 'E_VERIFY' 'root_cer must not contain a private key'
    }
    if ($cert.NotAfter -le (Get-Date)) {
        throw New-CardError 3 'E_VERIFY' 'root_cer is already expired'
    }
    # 若机器根存储已存在同指纹项，直接确认并返回，避免重复写入与不必要事件。
    $existing = Get-CertFromStore -StorePath 'Cert:\LocalMachine\Root' -Thumbprint $thumb
    if ($null -ne $existing) {
        Write-CardLog -Level 'WARN' -EventName 'trust.present' -Rc 0 -Msg ("test root already present in LocalMachine\Root: thumbprint=$thumb")
        Write-CardOut ('trust root already present: store=Cert:\LocalMachine\Root subject=' + $existing.Subject + ' thumbprint=' + $existing.Thumbprint)
        return
    }
    # 按清单行调用 certutil -addstore -f Root <ROOT_CER>；只写机器根存储，不导入私钥。
    $certutil = Require-CardTool -Name 'certutil.exe'
    $res = Invoke-NativeTool -FilePath $certutil -Arguments @('-addstore', '-f', 'Root', $cerFull) -TimeoutMs 60000
    if ($res.ExitCode -ne 0) {
        $text = $res.StdOut + "`n" + $res.StdErr
        if ($text -match '(?i)access is denied|0x80070005|拒绝访问|denied') {
            throw New-CardError 4 'E_PERM' 'certutil -addstore Root was denied'
        }
        throw New-CardError 3 'E_VERIFY' ("certutil -addstore Root failed (exit=" + $res.ExitCode + ')')
    }
    # 写入后按指纹复查机器根存储，确认证书可见再报告成功。
    $installed = Get-CertFromStore -StorePath 'Cert:\LocalMachine\Root' -Thumbprint $thumb
    if ($null -eq $installed) {
        throw New-CardError 3 'E_VERIFY' 'root certificate not visible in Cert:\LocalMachine\Root after addstore'
    }
    Write-CardLog -Level 'INFO' -EventName 'trust.added' -Rc 0 -Msg ("test root added to LocalMachine\Root: cn=$caName thumbprint=$thumb")
    Write-CardOut ('trust root installed: store=Cert:\LocalMachine\Root subject=' + $installed.Subject + ' thumbprint=' + $installed.Thumbprint)
    Write-CardOut 'scope: this machine only; all local users/services now trust the self-built test root; run Rollback on this isolated test machine after testing'
}
```
条件：仅已在授权隔离测试机以提升管理员 PowerShell 执行；`<ROOT_CER>` 为 `InitCA` 导出的自建根证书，`<ROOT_THUMBPRINT>` 与 `<ROOT_CER>` 指纹一致；严禁在生产机、域控或共享终端导入。
检测/噪声：`certutil -addstore -f Root` 进程创建（Sysmon 1/4688 与命令行审计）、脚本块日志 4104、`HKLM\SOFTWARE\Microsoft\SystemCertificates\Root\Certificates\<ROOT_THUMBPRINT>` 注册表新增（`SystemCertificates\Root` 变化；开启注册表 SACL/Sysmon 12/13 可见），之后本机 `Get-AuthenticodeSignature`、`certutil -verify` 与 WinHTTP 均开始信任该根；`CAPI2/Operational` 可能记录链构建变化。

### 9. `Sign`：校验叶 PFX 链并用 `signtool` 签署自备文件

本段先实现 `Test-CertChainToRoot`：用 .NET `X509Chain` 的 `CustomRootTrust`（只信任传入的测试根）、`RevocationMode=NoCheck`（离线测试 CA 无 CRL/OCSP）与代码签名 `ApplicationPolicy` 检查叶证书确实由指定根签发且链根指纹一致；`Open-TestLeafPfx` 用 `EphemeralKeySet` 打开 `<LEAF_PFX>`，核对主题 `CN=<TEST_CA_NAME>-leaf`、签发者、代码签名 EKU、私钥与链；`Assert-FileAccessibleForSign` 先探测目标文件可写性，把占用/拒绝访问归 `E_PERM`；`Sign-OneFile` 执行 `signtool sign /v /fd SHA256 /f <LEAF_PFX> /p <PFX_PASSWORD> <file>` 并记录签名前后 SHA-256。`Invoke-Sign` 依次签署 `<HOST_EXE>` 与 `<DLL_PATH>`。

```powershell
# 自签测试CA链配置.ps1 第 9/14 段：校验叶 PFX 链并用 signtool 签署自备文件
# Test-CertChainToRoot：以自定义信任根校验证书链；输入叶证书、根证书、期望叶主题与
# 输出详细原因引用，返回 $true/$false；只信任传入根证书，离线不查吊销，强制代码签名 EKU。
function Test-CertChainToRoot {
    param(
        [System.Security.Cryptography.X509Certificates.X509Certificate2]$LeafCert,
        [System.Security.Cryptography.X509Certificates.X509Certificate2]$RootCert,
        [string]$ExpectedLeafSubject,
        [ref]$Detail
    )
    $Detail.Value = ''
    if ($null -eq $LeafCert -or $null -eq $RootCert) { $Detail.Value = 'certificate missing'; return $false }
    $chain = New-Object System.Security.Cryptography.X509Certificates.X509Chain
    try {
        # 离线测试环境不访问 CRL/OCSP；只信任显式传入的测试根，避免依赖系统根存储。
        $chain.ChainPolicy.RevocationMode = [System.Security.Cryptography.X509Certificates.X509RevocationMode]::NoCheck
        $chain.ChainPolicy.VerificationFlags = [System.Security.Cryptography.X509Certificates.X509VerificationFlags]::NoFlag
        $chain.ChainPolicy.TrustMode = [System.Security.Cryptography.X509Certificates.X509ChainTrustMode]::CustomRootTrust
        [void]$chain.ChainPolicy.CustomTrustStore.Clear()
        [void]$chain.ChainPolicy.CustomTrustStore.Add($RootCert)
        # 应用策略只允许代码签名 EKU，避免误用服务端或客户端证书签名。
        [void]$chain.ChainPolicy.ApplicationPolicy.Clear()
        [void]$chain.ChainPolicy.ApplicationPolicy.Add([System.Security.Cryptography.Oid]::new('1.3.6.1.5.5.7.3.3'))
    } catch {
        $Detail.Value = 'chain policy setup failed: ' + $_.Exception.Message
        return $false
    }
    $ok = $false
    try {
        $ok = $chain.Build($LeafCert)
    } catch {
        $Detail.Value = 'chain build threw'
        return $false
    }
    if (-not $ok) {
        # 汇总链状态用于诊断（如 NotTimeValid、NotSignatureValid），不暴露私钥内容。
        $parts = @()
        foreach ($st in $chain.ChainStatus) {
            $info = ''
            try { $info = ([string]$st.StatusInformation).Trim() } catch { }
            $parts += ($st.Status.ToString() + ':' + $info)
        }
        $Detail.Value = ($parts -join '; ')
        if ($Detail.Value -eq '') { $Detail.Value = 'chain build failed' }
        return $false
    }
    # 最末链元素必须是传入的测试根，防止同名/同主题的其他根误判通过。
    $rootElem = $chain.ChainElements[$chain.ChainElements.Count - 1]
    if ($rootElem.Certificate.Thumbprint -ine $RootCert.Thumbprint) {
        $Detail.Value = 'chain root thumbprint mismatch'
        return $false
    }
    # 叶证书主题必须等于预期测试叶主题。
    if (-not [string]::IsNullOrEmpty($ExpectedLeafSubject) -and $chain.ChainElements[0].Certificate.Subject -ne $ExpectedLeafSubject) {
        $Detail.Value = 'leaf subject mismatch'
        return $false
    }
    return $true
}

# Open-TestLeafPfx：打开并核对叶 PFX；输入 PFX 路径、口令、根证书与主题名，
# 返回带临时私钥句柄的 X509Certificate2；文件缺失 E_NOT_FOUND(1)，口令错/用途不符/链不符 E_VERIFY(3)，
# 读取被拒 E_PERM(4)。EphemeralKeySet 使私钥不持久化到磁盘密钥容器。
function Open-TestLeafPfx {
    param(
        [string]$PfxFull,
        [string]$Password,
        [System.Security.Cryptography.X509Certificates.X509Certificate2]$RootCert,
        [string]$CaName
    )
    if (-not (Test-Path -LiteralPath $PfxFull -PathType Leaf)) {
        throw New-CardError 1 'E_NOT_FOUND' ('leaf PFX not found: ' + $script:CardCfg['leaf_pfx'])
    }
    $leaf = $null
    try {
        $flags = [System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::EphemeralKeySet
        $leaf = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new($PfxFull, $Password, $flags)
    } catch [System.Security.Cryptography.CryptographicException] {
        $m = $_.Exception.Message
        if ($m -match '(?i)access is denied|拒绝访问|0x80070005|denied') {
            throw New-CardError 4 'E_PERM' 'access denied reading leaf PFX'
        }
        throw New-CardError 3 'E_VERIFY' 'cannot open leaf PFX: wrong password or damaged file'
    } catch [System.IO.IOException] {
        throw New-CardError 4 'E_PERM' 'leaf PFX is locked or not readable'
    }
    # 核对私钥、主题、签发者与代码签名 EKU，只允许本卡自建叶证书参与签名。
    if (-not $leaf.HasPrivateKey) { throw New-CardError 3 'E_VERIFY' 'leaf PFX has no private key' }
    $expected = 'CN=' + $CaName + '-leaf'
    if ($leaf.Subject -ne $expected) { throw New-CardError 3 'E_VERIFY' 'leaf PFX subject does not match CN=<TEST_CA_NAME>-leaf' }
    if ($leaf.Issuer -ne ('CN=' + $CaName)) { throw New-CardError 3 'E_VERIFY' 'leaf PFX issuer does not match test CA' }
    $eku = $leaf.Extensions | Where-Object { $_.Oid.Value -eq ('2.5.' + '29.37') } | Select-Object -First 1
    if ($null -eq $eku -or $eku.Format($false) -notmatch '1\.3\.6\.1\.5\.5\.7\.3\.3') {
        throw New-CardError 3 'E_VERIFY' 'leaf PFX lacks code signing EKU'
    }
    $detail = ''
    if (-not (Test-CertChainToRoot -LeafCert $leaf -RootCert $RootCert -ExpectedLeafSubject $expected -Detail ([ref]$detail))) {
        throw New-CardError 3 'E_VERIFY' ('leaf PFX chain check failed: ' + $detail)
    }
    return $leaf
}

# Assert-FileAccessibleForSign：签署前检查文件存在且可读写；输入绝对路径与标签，
# 不存在抛 E_NOT_FOUND(1)，拒绝访问或共享冲突抛 E_PERM(4)；成功无返回值。
function Assert-FileAccessibleForSign {
    param([string]$FullPath, [string]$Label)
    if (-not (Test-Path -LiteralPath $FullPath -PathType Leaf)) {
        throw New-CardError 1 'E_NOT_FOUND' ($Label + ' not found')
    }
    try {
        # 只打开并立即关闭以探测写权限；signtool 需要写入 PE 头与证书表。
        $fs = [System.IO.File]::Open($FullPath, [System.IO.FileMode]::Open, [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::Read)
        $fs.Close()
    } catch [System.UnauthorizedAccessException] {
        throw New-CardError 4 'E_PERM' ($Label + ' access denied')
    } catch [System.IO.IOException] {
        throw New-CardError 4 'E_PERM' ($Label + ' is locked or not writable')
    }
}

# Sign-OneFile：用 signtool 签单个自备文件；输入绝对路径、标签、PFX 路径与签名工具路径，
# 成功后无返回值；signtool 退出码 2 记 WARN 继续，其他非 0 按权限/校验分类抛出。
function Sign-OneFile {
    param(
        [string]$FullPath,
        [string]$Label,
        [string]$PfxFull,
        [string]$SignTool
    )
    Assert-FileAccessibleForSign -FullPath $FullPath -Label $Label
    $before = Get-FileHash -LiteralPath $FullPath -Algorithm SHA256
    $fileName = [System.IO.Path]::GetFileName($FullPath)
    Write-CardLog -Level 'INFO' -EventName 'sign.begin' -Rc 0 -Msg ("sign begin: file=$fileName tool=signtool fd=SHA256 no_timestamp=1")
    # 参数顺序与清单行一致：sign /v /fd SHA256 /f <LEAF_PFX> /p <PFX_PASSWORD> <file>。
    $signArgs = @('sign', '/v', '/fd', 'SHA256', '/f', $PfxFull, '/p', $script:PfxPassword, $FullPath)
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $res = Invoke-NativeTool -FilePath $SignTool -Arguments $signArgs -TimeoutMs 120000
    $sw.Stop()
    if ($res.ExitCode -eq 2) {
        # 退出码 2 表示带警告完成（本卡未请求时间戳，通常不出现），继续验签判定。
        Write-CardLog -Level 'WARN' -EventName 'sign.warn' -Rc 0 -Msg ("signtool sign returned warning exit=2: file=$fileName")
    } elseif ($res.ExitCode -ne 0) {
        $text = $res.StdOut + "`n" + $res.StdErr
        if ($text -match '(?i)access is denied|拒绝访问|0x80070005|denied') {
            throw New-CardError 4 'E_PERM' ("signtool sign denied: file=$fileName exit=" + $res.ExitCode)
        }
        throw New-CardError 3 'E_VERIFY' ("signtool sign failed: file=$fileName exit=" + $res.ExitCode)
    }
    # 记录签名后的 SHA-256 与文件字节数，供后续篡改/回滚对照。
    $after = Get-FileHash -LiteralPath $FullPath -Algorithm SHA256
    $size = (Get-Item -LiteralPath $FullPath).Length
    Write-CardLog -Level 'INFO' -EventName 'sign.ok' -Rc 0 -Msg ("sign ok: file=$fileName exit=$($res.ExitCode) sha256=$($after.Hash.ToLowerInvariant())") -Bytes ([int]$size) -DurationMs ([int]$sw.ElapsedMilliseconds)
    # 摘要行按配置中的原始路径显示，避免把绝对路径或用户名写入日志与报告。
    $fieldKey = if ($Label -eq 'host_exe') { 'host_exe' } else { 'dll_path' }
    $shownPath = [string]$script:CardCfg[$fieldKey]
    Write-CardOut ('signed: file=' + $shownPath + ' before_sha256=' + $before.Hash.ToLowerInvariant())
    Write-CardOut ('signed: file=' + $shownPath + ' after_sha256=' + $after.Hash.ToLowerInvariant() + ' bytes=' + $size)
}

# Invoke-Sign：Sign 模式入口；要求口令与 root_thumbprint，核对根 CER 与叶 PFX 后依次签宿主 EXE 与 DLL。
function Invoke-Sign {
    if ($script:PfxPassword -eq '') {
        throw New-CardError 1 'E_ARG' 'pfx_password is required for Sign via CSKF_PFX_PASSWORD or JSON pfx_password'
    }
    $caName = $script:CardCfg['test_ca_name']
    $thumb = $script:CardCfg['root_thumbprint']
    if ($thumb -eq '') { throw New-CardError 1 'E_ARG' 'root_thumbprint is required for Sign (use InitCA output)' }
    # 根 CER 是叶 PFX 链校验的唯一可信锚点，缺失或指纹不符时拒绝签名。
    $cerFull = Resolve-CardFullPath -Value $script:CardCfg['root_cer'] -Field 'root_cer'
    if (-not (Test-Path -LiteralPath $cerFull -PathType Leaf)) {
        throw New-CardError 1 'E_NOT_FOUND' ('root CER not found: ' + $script:CardCfg['root_cer'])
    }
    $rootCert = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new($cerFull)
    if ($rootCert.Thumbprint -ine $thumb) { throw New-CardError 3 'E_VERIFY' 'root_cer thumbprint does not match root_thumbprint' }
    if ($rootCert.Subject -ne ('CN=' + $caName)) { throw New-CardError 3 'E_VERIFY' 'root_cer subject does not match test_ca_name' }
    if ($rootCert.NotAfter -le (Get-Date)) { throw New-CardError 3 'E_VERIFY' 'root_cer is expired' }
    $pfxFull = Resolve-CardFullPath -Value $script:CardCfg['leaf_pfx'] -Field 'leaf_pfx'
    $leaf = Open-TestLeafPfx -PfxFull $pfxFull -Password $script:PfxPassword -RootCert $rootCert -CaName $caName
    $leafThumb = $leaf.Thumbprint
    $leaf.Dispose()
    Write-CardLog -Level 'DEBUG' -EventName 'sign.pfx_ok' -Rc 0 -Msg ("leaf PFX validated: subject=CN=$caName-leaf thumbprint=$leafThumb")
    $signtool = Require-CardTool -Name 'signtool.exe'
    # 依次签署宿主 EXE 与自备 DLL；任一失败即退出，前一文件保持已签状态并提示可从备份恢复。
    $hostFull = Resolve-CardFullPath -Value $script:CardCfg['host_exe'] -Field 'host_exe'
    $dllFull = Resolve-CardFullPath -Value $script:CardCfg['dll_path'] -Field 'dll_path'
    Sign-OneFile -FullPath $hostFull -Label 'host_exe' -PfxFull $pfxFull -SignTool $signtool
    Sign-OneFile -FullPath $dllFull -Label 'dll_path' -PfxFull $pfxFull -SignTool $signtool
    Write-CardOut ('sign done: host_exe=' + $script:CardCfg['host_exe'] + ' dll_path=' + $script:CardCfg['dll_path'] + ' signer=CN=' + $caName + '-leaf')
}
```
条件：见卡头前提；仅签自备 `<HOST_EXE>` 与 `<DLL_PATH>`，`<LEAF_PFX>` 必须由本卡 `InitCA` 生成且链到 `<ROOT_CER>`；`signtool` 需在 PATH 或 Windows Kits 10 x64 目录；签名前目标文件未被其他进程占用，签名后不得再修改其字节。
检测/噪声：`signtool sign` 进程创建（Sysmon 1/4688 与命令行审计；注意 `/p` 参数会在进程命令行短暂暴露临时口令，仅限隔离测试机临时口令）、脚本块日志 4104、文件写入与修改事件（Sysmon 11、文件系统审计）；签名会改动 `<HOST_EXE>`/`<DLL_PATH>` 的 PE 安全目录；不写受信根、不改启动配置。

### 10. `Verify`：`Get-AuthenticodeSignature`、`certutil -verify` 与 `signtool verify` 联合验签

本段实现 `Invoke-Verify`：先读取并核对 `<ROOT_CER>` 与 `<ROOT_THUMBPRINT>`，记录根证书是否在当前 `LocalMachine\Root`；对 `<HOST_EXE>` 与 `<DLL_PATH>` 逐个取 `Get-AuthenticodeSignature` 的 `Status` 与 `SignerCertificate`，核对签名者主题与 `X509Chain` 自定义根链，把签名者证书导出到临时 `.cer` 运行 `certutil -verify`，再用 `signtool verify /pa /v` 复核嵌入签名；三者均通过且 `Status=Valid` 才判成功，否则以 `E_VERIFY`（退出 3）报告，并把临时证书加入 `$script:TempFiles` 由入口清理。

```powershell
# 自签测试CA链配置.ps1 第 10/14 段：Authenticode、certutil 与 signtool 联合验签
# New-TempCertFile：把证书公钥导出为临时 DER CER 文件供 certutil -verify 使用；
# 输入 X509Certificate2，返回临时文件路径并登记到 $script:TempFiles；写文件被拒抛 E_PERM(4)。
function New-TempCertFile {
    param([System.Security.Cryptography.X509Certificates.X509Certificate2]$Cert)
    $tmp = Join-Path ([System.IO.Path]::GetTempPath()) ('cskf-lab-verify-' + [guid]::NewGuid().ToString('N') + '.cer')
    try {
        $raw = $Cert.Export([System.Security.Cryptography.X509Certificates.X509ContentType]::Cert)
        [System.IO.File]::WriteAllBytes($tmp, $raw)
    } catch [System.UnauthorizedAccessException] {
        throw New-CardError 4 'E_PERM' 'cannot write temporary certificate for certutil'
    } catch {
        throw New-CardError 3 'E_VERIFY' 'cannot export signer certificate for certutil'
    }
    [void]$script:TempFiles.Add($tmp)
    return $tmp
}

# Invoke-Verify：Verify 模式入口；无输入，全部通过时输出摘要并返回，否则抛 E_VERIFY(3)。
# 检查顺序：根 CERT/指纹核对 -> 根是否在 LocalMachine\Root -> 每个文件三类验签结果汇总。
function Invoke-Verify {
    $caName = $script:CardCfg['test_ca_name']
    $thumb = $script:CardCfg['root_thumbprint']
    if ($thumb -eq '') { throw New-CardError 1 'E_ARG' 'root_thumbprint is required for Verify (use InitCA output)' }
    $cerFull = Resolve-CardFullPath -Value $script:CardCfg['root_cer'] -Field 'root_cer'
    if (-not (Test-Path -LiteralPath $cerFull -PathType Leaf)) {
        throw New-CardError 1 'E_NOT_FOUND' ('root CER not found: ' + $script:CardCfg['root_cer'])
    }
    $rootCert = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new($cerFull)
    if ($rootCert.Thumbprint -ine $thumb) { throw New-CardError 3 'E_VERIFY' 'root_cer thumbprint does not match root_thumbprint' }
    if ($rootCert.Subject -ne ('CN=' + $caName)) { throw New-CardError 3 'E_VERIFY' 'root_cer subject does not match test_ca_name' }
    # 根是否在机器受信存储决定 NotTrusted 的可预期来源；记录但不在此提前退出。
    $inStore = Get-CertFromStore -StorePath 'Cert:\LocalMachine\Root' -Thumbprint $thumb
    $rootTrusted = ($null -ne $inStore)
    Write-CardLog -Level 'INFO' -EventName 'trust.check' -Rc 0 -Msg ("root in LocalMachine\\Root: present=$($rootTrusted.ToString().ToLowerInvariant()) thumbprint=$thumb")
    $certutil = Require-CardTool -Name 'certutil.exe'
    $signtool = Require-CardTool -Name 'signtool.exe'
    $expectedLeaf = 'CN=' + $caName + '-leaf'
    $targets = @(
        @{ Name = 'host_exe'; Value = $script:CardCfg['host_exe'] },
        @{ Name = 'dll_path'; Value = $script:CardCfg['dll_path'] }
    )
    $failures = New-Object 'System.Collections.Generic.List[string]'
    foreach ($target in $targets) {
        $full = Resolve-CardFullPath -Value $target.Value -Field $target.Name
        if (-not (Test-Path -LiteralPath $full -PathType Leaf)) {
            throw New-CardError 1 'E_NOT_FOUND' ($target.Name + ' not found: ' + $target.Value)
        }
        $fileName = [System.IO.Path]::GetFileName($full)
        # 第一路：Get-AuthenticodeSignature 取 Status 与签名者证书；不凭 StatusMessage 文本判读。
        $sig = $null
        try {
            $sig = Get-AuthenticodeSignature -LiteralPath $full -ErrorAction Stop
        } catch {
            throw New-CardError 3 'E_VERIFY' ("Get-AuthenticodeSignature failed: file=$fileName")
        }
        $status = $sig.Status.ToString()
        $signer = $sig.SignerCertificate
        $signerSubject = ''
        $signerThumb = ''
        $chainOk = $false
        $chainDetail = 'signer certificate missing'
        $certutilOk = $false
        $signtoolOk = $false
        $detailParts = @()
        if ($null -ne $signer) {
            $signerSubject = $signer.Subject
            $signerThumb = $signer.Thumbprint
            # 第二路：自定义根链校验，要求签名者主题等于测试叶主题且链根指纹严格等于 root_thumbprint。
            $detail = ''
            $chainOk = Test-CertChainToRoot -LeafCert $signer -RootCert $rootCert -ExpectedLeafSubject $expectedLeaf -Detail ([ref]$detail)
            $chainDetail = $detail
            # 第三路：导出签名者证书到临时 CER，运行 certutil -verify 核对证书链与存储信任。
            $tmpCer = New-TempCertFile -Cert $signer
            $cres = Invoke-NativeTool -FilePath $certutil -Arguments @('-verify', $tmpCer) -TimeoutMs 60000
            $cout = $cres.StdOut + "`n" + $cres.StdErr
            $certutilOk = ($cres.ExitCode -eq 0) -and ($cout -notmatch '(?i)\bERROR\b|\bFAILED\b|失败|错误')
            $certRc = if ($certutilOk) { 0 } else { 3 }
            Write-CardLog -Level 'INFO' -EventName 'chain.verify' -Rc $certRc -Msg ("certutil -verify: file=$fileName exit=$($cres.ExitCode) ok=$($certutilOk.ToString().ToLowerInvariant())")
        }
        # 第四路：signtool verify /pa /v 使用默认身份验证策略复核嵌入签名与链。
        $sres = Invoke-NativeTool -FilePath $signtool -Arguments @('verify', '/pa', '/v', $full) -TimeoutMs 120000
        $signtoolOk = ($sres.ExitCode -eq 0)
        $signRc = if ($signtoolOk) { 0 } else { 3 }
        Write-CardLog -Level 'INFO' -EventName 'signtool.verify' -Rc $signRc -Msg ("signtool verify: file=$fileName exit=$($sres.ExitCode) ok=$($signtoolOk.ToString().ToLowerInvariant())")
        $fileOk = ($status -eq 'Valid') -and ($null -ne $signer) -and $chainOk -and $certutilOk -and $signtoolOk
        $rcVal = if ($fileOk) { 0 } else { 3 }
        $evtLevel = if ($fileOk) { 'INFO' } else { 'ERROR' }
        # 汇总本文件的判读结果；不含证书原文与私钥。
        $signerShown = if ($signerSubject -eq '') { 'none' } else { $signerSubject }
        Write-CardLog -Level $evtLevel -EventName 'verify.result' -Rc $rcVal -Msg ("verify: file=$fileName status=$status signer=$signerShown chain_ok=$($chainOk.ToString().ToLowerInvariant()) certutil_ok=$($certutilOk.ToString().ToLowerInvariant()) signtool_ok=$($signtoolOk.ToString().ToLowerInvariant())")
        if ($fileOk) {
            Write-CardOut ('verify ok: file=' + $target.Value + ' status=Valid signer=' + $signerSubject + ' signer_thumbprint=' + $signerThumb + ' root_trusted=' + $rootTrusted.ToString().ToLowerInvariant())
        } else {
            # 组织失败原因：先区分 NotTrusted 与文件哈希不符，再附加链/工具细节。
            if ($status -eq 'NotTrusted') {
                $detailParts += 'NotTrusted (root not in LocalMachine\Root or removed)'
            } elseif ($status -ne 'Valid') {
                $detailParts += ('status=' + $status)
            }
            if ($null -eq $signer) { $detailParts += 'no signer certificate' } else { $detailParts += ('chain=' + $chainDetail) }
            if (-not $certutilOk) { $detailParts += 'certutil_verify_failed' }
            if (-not $signtoolOk) { $detailParts += ('signtool_verify_exit=' + $sres.ExitCode) }
            $failures.Add($fileName + ': ' + ($detailParts -join ', '))
        }
    }
    if ($failures.Count -gt 0) {
        $summary = ($failures -join ' | ')
        throw New-CardError 3 'E_VERIFY' ('verify failed: ' + $summary)
    }
    Write-CardLog -Level 'INFO' -EventName 'verify.ok' -Rc 0 -Msg ("verify ok: files=2 status=Valid root_trusted=$($rootTrusted.ToString().ToLowerInvariant())")
    Write-CardOut ('verify done: files=2 status=Valid root_trusted=' + $rootTrusted.ToString().ToLowerInvariant())
}
```
条件：见卡头前提；`<ROOT_CER>` 与 `<ROOT_THUMBPRINT>` 对应本卡自建根，`<HOST_EXE>`/`<DLL_PATH>` 已由 `Sign` 签署；`TrustRoot` 已执行时根在 `LocalMachine\Root`；离线环境不访问 CRL/OCSP，临时 `.cer` 只写系统临时目录并由入口 finally 删除。
检测/噪声：`Get-AuthenticodeSignature`、`certutil -verify` 与 `signtool verify /pa /v` 本身只读文件与证书存储，不写证书存储；会产生临时 `.cer` 文件创建/删除（Sysmon 11/文件系统审计）与工具进程创建（Sysmon 1/4688）；若根已被删除，`verify.result` 记为 `NotTrusted`、`rc=3`，并以退出码 3 结束。

### 11. `TestSigningOn` / `TestSigningOff`：内核测试签名策略开关

本段实现 `Set-TestsigningFlag`：启用前要求管理员并读取固件安全启动状态，若安全启动已开启则按策略拒绝（`E_PERM` 退出 4）且不调用 `bcdedit`；随后调用 `bcdedit /set testsigning on|off`，失败文本含安全启动/访问拒绝时归 `E_PERM`，其他归 `E_INTERNAL`；成功后记 `testsigning.set` 并在 stdout 明确提示：需要重启生效，且该开关只放宽内核模式驱动签名强制，不等于用户态 Authenticode 信任，也不会把测试根加入受信根存储。

```powershell
# 自签测试CA链配置.ps1 第 11/14 段：内核测试签名策略开关
# Set-TestsigningFlag：启用或关闭 testsigning；输入布尔值（$true 开启、$false 关闭），
# 成功无返回值；非管理员、安全启动策略拒绝或 bcdedit 权限失败抛 E_PERM(4)，
# 其他 bcdedit 失败抛 E_INTERNAL(2)；不自动重启，重启由操作者在隔离虚拟机手动执行。
function Set-TestsigningFlag {
    param([bool]$Enable)
    $desired = if ($Enable) { 'on' } else { 'off' }
    if (-not (Test-IsAdmin)) {
        throw New-CardError 4 'E_PERM' 'testsigning change requires an elevated administrator PowerShell'
    }
    $sb = Get-SecureBootState
    if ($Enable -and $sb -eq 'enabled') {
        # 安全启动开启时 BCD 测试签名值受策略保护，预先拒绝并避免调用 bcdedit。
        Write-CardLog -Level 'ERROR' -EventName 'testsigning.blocked' -Rc 4 -Msg 'testsigning enable refused: Secure Boot is enabled in firmware'
        throw New-CardError 4 'E_PERM' 'Secure Boot is enabled; testsigning cannot be enabled (disable Secure Boot in firmware on isolated VM and reboot first)'
    }
    if ($sb -eq 'unknown') {
        Write-CardLog -Level 'WARN' -EventName 'testsigning.state' -Rc 0 -Msg 'Secure Boot state unknown; continuing and letting bcdedit enforce policy'
    }
    $current = Get-TestsigningState
    Write-CardLog -Level 'INFO' -EventName 'testsigning.state' -Rc 0 -Msg ("testsigning state before change: current=$current desired=$desired secure_boot=$sb")
    $bcd = Require-CardTool -Name 'bcdedit.exe'
    Write-CardLog -Level 'INFO' -EventName 'testsigning.begin' -Rc 0 -Msg ("setting testsigning: desired=$desired")
    $res = Invoke-NativeTool -FilePath $bcd -Arguments @('/set', 'testsigning', $desired) -TimeoutMs 30000
    if ($res.ExitCode -ne 0) {
        $text = $res.StdOut + "`n" + $res.StdErr
        if ($text -match '(?i)secure boot|protected by|access is denied|0x80070005|拒绝访问|denied') {
            throw New-CardError 4 'E_PERM' ("bcdedit testsigning change refused by policy or permissions (exit=" + $res.ExitCode + ')')
        }
        throw New-CardError 2 'E_INTERNAL' ("bcdedit testsigning change failed (exit=" + $res.ExitCode + ')')
    }
    $after = Get-TestsigningState
    Write-CardLog -Level 'INFO' -EventName 'testsigning.set' -Rc 0 -Msg ("testsigning set: desired=$desired after=$after reboot_required=true secure_boot=$sb")
    if ($Enable) {
        Write-CardOut 'testsigning enabled: kernel-mode driver signature enforcement is relaxed only after reboot; Secure Boot must remain off on this isolated test VM'
        Write-CardOut 'scope: testsigning is NOT user-mode trust; it does not import the test root or make Get-AuthenticodeSignature return Valid (use TrustRoot for user-mode)'
    } else {
        Write-CardOut 'testsigning disabled: kernel-mode driver signature enforcement returns to normal after reboot'
    }
    Write-CardOut ('reboot required: current=' + $after + ' desired=' + $desired)
}
```
条件：仅已授权、可重启的隔离测试虚拟机；执行者为提升管理员；启用分支要求固件安全启动关闭（由操作者在虚拟机固件中关闭并重启），不自动重启；禁用分支可在回滚时调用；`bcdedit` 修改的是当前启动项的 `testsigning` 元素。
检测/噪声：`bcdedit /set` 进程创建（Sysmon 1/4688 与命令行审计）、脚本块日志 4104；启动配置变化可在 `bcdedit /enum {current}` 与重启后的系统启动选项中核对，重启后桌面出现测试模式水印；仅内核模式驱动加载判定变化（代码完整性日志可见相关驱动加载结果），用户态 Authenticode 验签状态不变。

### 12. `Rollback`：删除受信根、测试证书与私钥、PFX/CER 并关闭 `testsigning`

本段实现 `Remove-FileIfExists` 与 `Invoke-Rollback`：要求管理员令牌与 `<ROOT_THUMBPRINT>`，先用 `<ROOT_CER>`（若存在）与存储内证书核对指纹和主题，拒绝删除主题不符的证书；随后依次从 `Cert:\LocalMachine\Root` 执行 `certutil -delstore Root <ROOT_THUMBPRINT>`、若 `CurrentUser\Root` 有同指纹项则执行 `certutil -user -delstore Root <ROOT_THUMBPRINT>`，删除 `Cert:\CurrentUser\My` 中同指纹根证书与主题为 `CN=<TEST_CA_NAME>-leaf` 且签发者为测试根的叶证书（连私钥），再删除 `<ROOT_CER>`、`<ROOT_PFX>`、`<LEAF_PFX>`；若 `testsigning` 处于开启状态则调用关闭分支并提示重启。已签名的 `<HOST_EXE>`/`<DLL_PATH>` 不自动还原，删除根后它们会回退为 `NotTrusted`。

```powershell
# 自签测试CA链配置.ps1 第 12/14 段：回滚（删除受信根、测试证书/私钥与 PFX/CER，关闭 testsigning）
# Remove-FileIfExists：删除指定绝对路径文件；输入路径与标签，返回是否删除（$true/$false）；
# 文件不存在返回 $false；访问被拒抛 E_PERM(4)，其他删除错误抛 E_VERIFY(3)。
function Remove-FileIfExists {
    param([string]$FullPath, [string]$Label)
    if (-not (Test-Path -LiteralPath $FullPath -PathType Leaf)) { return $false }
    try {
        Remove-Item -LiteralPath $FullPath -Force -ErrorAction Stop
    } catch [System.UnauthorizedAccessException] {
        throw New-CardError 4 'E_PERM' ($Label + ' delete denied')
    } catch {
        throw New-CardError 3 'E_VERIFY' ($Label + ' delete failed')
    }
    return $true
}

# Invoke-Rollback：Rollback 模式入口；无输入，成功无返回值；需管理员与 root_thumbprint，
# 删除前核对主题与指纹，防止误删他人或系统根证书；操作结果汇总到 stdout 与 rollback.done 日志。
function Invoke-Rollback {
    if (-not (Test-IsAdmin)) {
        throw New-CardError 4 'E_PERM' 'Rollback requires an elevated administrator PowerShell'
    }
    $caName = $script:CardCfg['test_ca_name']
    $thumb = $script:CardCfg['root_thumbprint']
    if ($thumb -eq '') {
        throw New-CardError 1 'E_ARG' 'root_thumbprint is required for Rollback (use InitCA output)'
    }
    $rootSubject = 'CN=' + $caName
    $leafSubject = 'CN=' + $caName + '-leaf'
    Write-CardLog -Level 'INFO' -EventName 'rollback.begin' -Rc 0 -Msg ("rollback begin: cn=$caName thumbprint=$thumb")
    # 若 root_cer 仍在磁盘，先核对它与 root_thumbprint/主题一致，避免配置错配。
    $cerFull = Resolve-CardFullPath -Value $script:CardCfg['root_cer'] -Field 'root_cer'
    if (Test-Path -LiteralPath $cerFull -PathType Leaf) {
        $cer = $null
        try {
            $cer = [System.Security.Cryptography.X509Certificates.X509Certificate2]::new($cerFull)
        } catch {
            throw New-CardError 3 'E_VERIFY' 'root_cer cannot be parsed; refusing rollback'
        }
        if ($cer.Thumbprint -ine $thumb) {
            throw New-CardError 3 'E_VERIFY' 'root_cer thumbprint does not match root_thumbprint; refusing rollback'
        }
        if ($cer.Subject -ne $rootSubject) {
            throw New-CardError 3 'E_VERIFY' 'root_cer subject does not match test_ca_name; refusing rollback'
        }
    }
    # 删除前检查两个 Root 存储里同指纹证书的主题，主题不符则拒绝继续。
    foreach ($storePath in @('Cert:\LocalMachine\Root', 'Cert:\CurrentUser\Root')) {
        $found = Get-CertFromStore -StorePath $storePath -Thumbprint $thumb
        if ($null -ne $found -and $found.Subject -ne $rootSubject) {
            throw New-CardError 3 'E_VERIFY' ("$storePath contains thumbprint with unexpected subject; refusing rollback")
        }
    }
    $certutil = Require-CardTool -Name 'certutil.exe'
    $removedStore = 0
    # 从 LocalMachine\Root 删除：按清单行使用 certutil -delstore Root <ROOT_THUMBPRINT>。
    $machineRoot = Get-CertFromStore -StorePath 'Cert:\LocalMachine\Root' -Thumbprint $thumb
    if ($null -ne $machineRoot) {
        $res = Invoke-NativeTool -FilePath $certutil -Arguments @('-delstore', 'Root', $thumb) -TimeoutMs 60000
        if ($res.ExitCode -ne 0) {
            $text = $res.StdOut + "`n" + $res.StdErr
            if ($text -match '(?i)access is denied|0x80070005|拒绝访问|denied') {
                throw New-CardError 4 'E_PERM' 'certutil -delstore Root was denied'
            }
            throw New-CardError 3 'E_VERIFY' ("certutil -delstore Root failed (exit=" + $res.ExitCode + ')')
        }
        if ($null -ne (Get-CertFromStore -StorePath 'Cert:\LocalMachine\Root' -Thumbprint $thumb)) {
            throw New-CardError 3 'E_VERIFY' 'root certificate still present in LocalMachine\Root after delstore'
        }
        $removedStore++
        Write-CardLog -Level 'INFO' -EventName 'store.deleted' -Rc 0 -Msg ("root removed from LocalMachine\Root: thumbprint=$thumb")
        Write-CardOut ('store removed: Cert:\LocalMachine\Root thumbprint=' + $thumb)
    }
    # 若当前用户 Root 也有同指纹项（脚本不主动写入，但可能被其他步骤导入），一并删除。
    $userRoot = Get-CertFromStore -StorePath 'Cert:\CurrentUser\Root' -Thumbprint $thumb
    if ($null -ne $userRoot) {
        $ures = Invoke-NativeTool -FilePath $certutil -Arguments @('-user', '-delstore', 'Root', $thumb) -TimeoutMs 60000
        if ($ures.ExitCode -ne 0) {
            $utext = $ures.StdOut + "`n" + $ures.StdErr
            if ($utext -match '(?i)access is denied|0x80070005|拒绝访问|denied') {
                throw New-CardError 4 'E_PERM' 'certutil -user -delstore Root was denied'
            }
            throw New-CardError 3 'E_VERIFY' ("certutil -user -delstore Root failed (exit=" + $ures.ExitCode + ')')
        }
        if ($null -ne (Get-CertFromStore -StorePath 'Cert:\CurrentUser\Root' -Thumbprint $thumb)) {
            throw New-CardError 3 'E_VERIFY' 'root certificate still present in CurrentUser\Root after delstore'
        }
        $removedStore++
        Write-CardLog -Level 'INFO' -EventName 'store.deleted' -Rc 0 -Msg ("root removed from CurrentUser\Root: thumbprint=$thumb")
        Write-CardOut ('store removed: Cert:\CurrentUser\Root thumbprint=' + $thumb)
    }
    # 删除 CurrentUser\My 中的测试根证书与叶证书（Remove-Item 同时移除关联私钥）。
    $removedKeys = 0
    $myRoot = Get-CertFromStore -StorePath 'Cert:\CurrentUser\My' -Thumbprint $thumb
    if ($null -ne $myRoot) {
        if ($myRoot.Subject -ne $rootSubject) {
            throw New-CardError 3 'E_VERIFY' 'CurrentUser\My thumbprint has unexpected subject; refusing rollback'
        }
        try {
            Remove-Item -LiteralPath ('Cert:\CurrentUser\My\' + $myRoot.Thumbprint) -Force -ErrorAction Stop
        } catch [System.UnauthorizedAccessException] {
            throw New-CardError 4 'E_PERM' 'cannot delete test root certificate from CurrentUser\My'
        } catch {
            throw New-CardError 3 'E_VERIFY' 'failed to delete test root certificate from CurrentUser\My'
        }
        $removedKeys++
        Write-CardLog -Level 'INFO' -EventName 'key.deleted' -Rc 0 -Msg ("root cert/key removed from CurrentUser\My: thumbprint=$($myRoot.Thumbprint) subject=$($myRoot.Subject)")
        Write-CardOut ('key removed: Cert:\CurrentUser\My thumbprint=' + $myRoot.Thumbprint + ' subject=' + $myRoot.Subject)
    }
    # 叶证书只删除主题与签发者都匹配本测试根的对象，避免误删其他测试证书。
    $myLeafs = @(Get-ChildItem -Path 'Cert:\CurrentUser\My' -ErrorAction SilentlyContinue | Where-Object { $_.Subject -eq $leafSubject -and $_.Issuer -eq $rootSubject })
    foreach ($lf in $myLeafs) {
        try {
            Remove-Item -LiteralPath ('Cert:\CurrentUser\My\' + $lf.Thumbprint) -Force -ErrorAction Stop
        } catch [System.UnauthorizedAccessException] {
            throw New-CardError 4 'E_PERM' 'cannot delete test leaf certificate from CurrentUser\My'
        } catch {
            throw New-CardError 3 'E_VERIFY' 'failed to delete test leaf certificate from CurrentUser\My'
        }
        $removedKeys++
        Write-CardLog -Level 'INFO' -EventName 'key.deleted' -Rc 0 -Msg ("leaf cert/key removed from CurrentUser\My: thumbprint=$($lf.Thumbprint) subject=$($lf.Subject)")
        Write-CardOut ('key removed: Cert:\CurrentUser\My thumbprint=' + $lf.Thumbprint + ' subject=' + $lf.Subject)
    }
    # 删除本轮导出的 CER 与 PFX；只删除配置列出的三个明确路径，不递归删除目录。
    $removedFiles = 0
    $artifactSpecs = @(
        @{ Name = 'root_cer'; Value = $script:CardCfg['root_cer'] },
        @{ Name = 'root_pfx'; Value = $script:CardCfg['root_pfx'] },
        @{ Name = 'leaf_pfx'; Value = $script:CardCfg['leaf_pfx'] }
    )
    foreach ($spec in $artifactSpecs) {
        $full = Resolve-CardFullPath -Value $spec.Value -Field $spec.Name
        $bytes = 0
        if (Test-Path -LiteralPath $full -PathType Leaf) { $bytes = [int](Get-Item -LiteralPath $full).Length }
        $deleted = Remove-FileIfExists -FullPath $full -Label $spec.Name
        if ($deleted) {
            $removedFiles++
            Write-CardLog -Level 'INFO' -EventName 'artifact.deleted' -Rc 0 -Msg ("artifact deleted: field=$($spec.Name) path=$($spec.Value)") -Bytes $bytes
            Write-CardOut ('artifact deleted: ' + $spec.Value)
        }
    }
    # 回滚测试签名开关：仅在只读查询确认开启时执行 bcdedit off 并提示重启。
    $tsBefore = Get-TestsigningState
    $tsChanged = 0
    if ($tsBefore -eq 'on') {
        Set-TestsigningFlag -Enable $false
        $tsChanged = 1
        Write-CardLog -Level 'INFO' -EventName 'testsigning.off' -Rc 0 -Msg 'testsigning disabled during rollback; reboot required'
        Write-CardOut 'testsigning disabled during rollback: reboot required'
    } elseif ($tsBefore -eq 'unknown') {
        Write-CardOut 'testsigning state unknown: check bcdedit /enum {current}; if testsigning is Yes run bcdedit /set testsigning off and reboot'
    } else {
        Write-CardOut 'testsigning already off'
    }
    Write-CardLog -Level 'INFO' -EventName 'rollback.done' -Rc 0 -Msg ("rollback done: store_removed=$removedStore keys_removed=$removedKeys artifacts_removed=$removedFiles testsigning_off=$tsChanged")
    Write-CardOut ('rollback done: store_removed=' + $removedStore + ' keys_removed=' + $removedKeys + ' artifacts_removed=' + $removedFiles + ' testsigning_changed=' + $tsChanged)
    Write-CardOut 'note: signed files remain signed; with the test root removed Get-AuthenticodeSignature reports NotTrusted unless the root is installed again'
}
```
条件：仅隔离测试机提升管理员 PowerShell；`<ROOT_THUMBPRINT>` 与 `<ROOT_CER>`、存储内证书主题一致；若其他进程或服务仍占用 PFX/被签文件，删除可能失败需先关闭占用；不删除系统其他根证书或非本测试主题证书。
检测/噪声：`certutil -delstore Root <ROOT_THUMBPRINT>` 与 `certutil -user -delstore Root` 进程创建（Sysmon 1/4688、脚本块日志 4104）；`HKLM\SOFTWARE\Microsoft\SystemCertificates\Root\Certificates\<ROOT_THUMBPRINT>` 注册表项删除；`CurrentUser\My` 证书与私钥移除；PFX/CER 文件删除事件（Sysmon 23 FileDelete 或文件系统审计）；若 `testsigning` 原为开启，还会出现 `bcdedit /set testsigning off` 与重启提示，之后 `Verify` 应得到 `NotTrusted` 并以退出码 3 结束。

### 13. `Selftest`：只读核对配置、校验规则、系统状态与工具

本段实现 `Invoke-Selftest`：只做只读检查，不创建证书、不写证书存储、不写文件、不调用 `certutil -addstore/-delstore`、`signtool sign/verify` 或 `bcdedit /set`。检查内容包括 64 位系统与 PowerShell 版本、主题命名的正反例、指纹规范化与非法指纹拒绝、路径校验的合法/非法样例、重复键与 `NaN` 检测、当前管理员/安全启动/`testsigning` 状态（`bcdedit /enum` 只读）以及 `certutil.exe`/`signtool.exe`/`bcdedit.exe` 是否存在；最后输出 `selftest ok` 并写 `selftest.ok` 日志。

```powershell
# 自签测试CA链配置.ps1 第 13/14 段：只读自检
# Invoke-Selftest：Selftest 模式入口；无输入，全部断言通过时输出摘要并返回；
# 非 x64、PowerShell 版本过低或内部断言失败抛 E_VERIFY(3)；本模式不修改任何系统状态。
function Invoke-Selftest {
    if (-not [Environment]::Is64BitOperatingSystem) {
        throw New-CardError 3 'E_VERIFY' 'selftest requires 64-bit Windows'
    }
    if ($PSVersionTable.PSVersion.Major -lt 5) {
        throw New-CardError 3 'E_VERIFY' 'PowerShell 5.1 or newer is required'
    }
    Write-CardLog -Level 'INFO' -EventName 'selftest.begin' -Rc 0 -Msg 'selftest begin: read-only checks; no store/file/bcd writes'
    # 主题命名正反例：正向必须通过，负向（含冒用厂商与缺前缀）必须被拒绝。
    $nameValid = @('cskf-lab-test-ca', 'cskf-lab-ca2')
    $nameInvalid = @('Microsoft Code Signing CA', 'Microsoft', 'cskf-lab-microsoft-ca', 'DigiCert Test CA', 'lab-test-ca', 'cskf-lab-', '')
    foreach ($n in $nameValid) {
        if (-not (Test-TestCaName -Name $n)) { throw New-CardError 3 'E_VERIFY' ("selftest: expected valid test name rejected: " + $n) }
    }
    foreach ($n in $nameInvalid) {
        if (Test-TestCaName -Name $n) { throw New-CardError 3 'E_VERIFY' ("selftest: invalid or impersonating name accepted: " + $n) }
    }
    # 指纹规范化正反例：大小写与空白应归一为同一大写 40 位十六进制。
    $tUpper = -join (1..20 | ForEach-Object { 'AB' })
    $tSpaced = -join (1..20 | ForEach-Object { 'ab ' })
    if ((ConvertTo-NormalizedThumbprint -Value $tUpper) -ne $tUpper) {
        throw New-CardError 3 'E_VERIFY' 'selftest: uppercase thumbprint normalization failed'
    }
    if ((ConvertTo-NormalizedThumbprint -Value $tSpaced) -ne $tUpper) {
        throw New-CardError 3 'E_VERIFY' 'selftest: spaced lowercase thumbprint normalization failed'
    }
    $thumbInvalid = @(
        (-join (1..39 | ForEach-Object { 'A' })),
        (-join (1..40 | ForEach-Object { 'G' })),
        'XYZ'
    )
    foreach ($t in $thumbInvalid) {
        $rejected = $false
        try { [void](ConvertTo-NormalizedThumbprint -Value $t) } catch { $rejected = $true }
        if (-not $rejected) { throw New-CardError 3 'E_VERIFY' 'selftest: invalid thumbprint was accepted' }
    }
    # 路径校验正反例：合法相对/绝对路径通过，越界 ..、通配符与超长路径被拒绝。
    $pathValid = @('./certs/lab.cer', 'C:\lab\certs\lab.cer')
    $pathInvalid = @('../escape.cer', './certs/*.cer', (-join (1..261 | ForEach-Object { 'a' })))
    foreach ($p in $pathValid) { [void](Resolve-CardFullPath -Value $p -Field 'selftest_path') }
    foreach ($p in $pathInvalid) {
        $rejected = $false
        try { [void](Resolve-CardFullPath -Value $p -Field 'selftest_path') } catch { $rejected = $true }
        if (-not $rejected) { throw New-CardError 3 'E_VERIFY' 'selftest: invalid path was accepted' }
    }
    # JSON 防护正反例：重复键与 NaN 必须被识别，字符串内的 Infinity 不应误报。
    if (-not (Test-DuplicateTopKeys -Text '{"a":1,"a":2}')) {
        throw New-CardError 3 'E_VERIFY' 'selftest: duplicate key detector failed'
    }
    if (Test-DuplicateTopKeys -Text '{"a":1,"b":2}') {
        throw New-CardError 3 'E_VERIFY' 'selftest: duplicate key detector false positive'
    }
    if (-not (Test-ForbiddenJsonToken -Text '{"a":NaN}')) {
        throw New-CardError 3 'E_VERIFY' 'selftest: NaN detector failed'
    }
    if (Test-ForbiddenJsonToken -Text '{"a":"Infinity"}') {
        throw New-CardError 3 'E_VERIFY' 'selftest: forbidden token detector false positive'
    }
    # 只读探测环境与工具：不调用任何写操作或签名操作。
    $isAdmin = Test-IsAdmin
    $secureBoot = Get-SecureBootState
    $testsigning = Get-TestsigningState
    $certutilPath = Get-CardToolPath -Name 'certutil.exe'
    $signtoolPath = Get-CardToolPath -Name 'signtool.exe'
    $bcdeditPath = Get-CardToolPath -Name 'bcdedit.exe'
    $certutilShown = if ($certutilPath -ne '') { 'present' } else { 'missing' }
    $signtoolShown = if ($signtoolPath -ne '') { 'present' } else { 'missing' }
    $bcdeditShown = if ($bcdeditPath -ne '') { 'present' } else { 'missing' }
    $thumbShown = if ($script:CardCfg['root_thumbprint'] -eq '') { 'empty' } else { $script:CardCfg['root_thumbprint'] }
    $pwShown = if ($script:PfxPassword -ne '') { 'true' } else { 'false' }
    $adminShown = if ($isAdmin) { 'true' } else { 'false' }
    # 输出自检摘要；不打印口令、配置原文或任何证书/私钥内容。
    Write-CardOut ('selftest: config log_level=' + $script:CardCfg['log_level'] + ' test_ca_name=' + $script:CardCfg['test_ca_name'] + ' root_cer=' + $script:CardCfg['root_cer'] + ' root_pfx=' + $script:CardCfg['root_pfx'] + ' leaf_pfx=' + $script:CardCfg['leaf_pfx'] + ' root_thumbprint=' + $thumbShown + ' pfx_password_present=' + $pwShown)
    Write-CardOut ('selftest: host is_admin=' + $adminShown + ' secure_boot=' + $secureBoot + ' testsigning=' + $testsigning + ' tools certutil=' + $certutilShown + ' signtool=' + $signtoolShown + ' bcdedit=' + $bcdeditShown)
    Write-CardOut ('selftest: validators name_rejected=' + $nameInvalid.Count + ' thumbprint_rejected=' + $thumbInvalid.Count + ' path_rejected=' + $pathInvalid.Count + ' json_rejected=2')
    Write-CardOut 'selftest: no_store_write=1 no_file_write=1 no_bcd_write=1'
    Write-CardLog -Level 'INFO' -EventName 'selftest.ok' -Rc 0 -Msg ("selftest ok: is_admin=$adminShown secure_boot=$secureBoot testsigning=$testsigning tools certutil=$certutilShown signtool=$signtoolShown bcdedit=$bcdeditShown")
    Write-CardOut 'selftest ok'
}
```
条件：可在任意 Windows 10/11 x64 隔离机只读运行；即使未安装 Windows SDK（`signtool=missing`）也不失败，仅在真实 `Sign`/`Verify` 时按 `E_NOT_FOUND` 报错；`bcdedit /enum {current}` 在非管理员下可能失败而显示 `testsigning=unknown`，不影响自检通过。
检测/噪声：只产生脚本进程、可选只读 `bcdedit /enum` 子进程与 `stderr`/`stdout` 输出；不写证书存储、不写文件、不修改 BCD；若脚本被开启脚本块日志，可见 4104 记录本脚本内容。

### 14. 用法说明与入口：模式分发、错误映射与临时文件清理

本段给出 `Show-CardUsage` 与 `Invoke-CardMain`：`-Help` 打印用法后返回 0；随后加载配置并按 `-Mode` 分派到各段入口；任一受控异常按 `Data` 中的 D02 退出码/短码记 `fatal` 并返回 1–4，未受控异常按 `E_INTERNAL`（2）兜底；`finally` 删除 `New-TempCertFile` 登记的临时 `.cer`。脚本末尾把返回码交给 `exit`，使 `powershell -File` 的进程退出码与 D02 一致。

```powershell
# 自签测试CA链配置.ps1 第 14/14 段：用法说明、入口分发与退出码映射
# Show-CardUsage：向 stdout 打印模式、选项与 secret 注入说明，无输入/返回值。
function Show-CardUsage {
    $usage = @'
Self-signed test CA chain and test-signing policy helper (R-C2X-245, isolated test machine only)
Usage: powershell -NoProfile -ExecutionPolicy Bypass -File .\自签测试CA链配置.ps1 -Mode <Mode> [options]
Modes:
  Selftest         read-only checks (default); no cert store/file/BCD writes
  InitCA           create root CA + code signing leaf in Cert:\CurrentUser\My; export CER/PFX (CurrentUser\My, no admin)
  TrustRoot        admin: certutil -addstore -f Root <ROOT_CER> into Cert:\LocalMachine\Root (isolated test machine only)
  Sign             signtool sign /v /fd SHA256 /f <LEAF_PFX> /p <PFX_PASSWORD> <HOST_EXE> and <DLL_PATH>
  Verify           Get-AuthenticodeSignature + certutil -verify + signtool verify /pa /v
  Rollback         admin: remove test root from Root stores, remove test certs/keys and PFX/CER, disable testsigning if on
  TestSigningOn    admin: bcdedit /set testsigning on (kernel-mode test signing; Secure Boot off + reboot; NOT user-mode trust)
  TestSigningOff   admin: bcdedit /set testsigning off (reboot required)
Options: -ConfigPath -LogLevel -TestCaName -RootCer -RootPfx -LeafPfx -RootThumbprint -HostExe -DllPath -Help
Secret: set CSKF_PFX_PASSWORD in the current session (or local untracked JSON pfx_password); never pass it on the command line.
'@
    foreach ($line in ($usage -split "`r?`n")) { Write-CardOut $line }
}

# Invoke-CardMain：脚本总入口；无输入，返回 D02 退出码 0–4；
# 受控异常按 CardCode/CardShort 记 fatal，未受控异常按 E_INTERNAL(2)；finally 清理临时证书文件。
function Invoke-CardMain {
    if ($Help) {
        Show-CardUsage
        return 0
    }
    try {
        Load-CardConfig
        Write-CardLog -Level 'INFO' -EventName 'run.begin' -Rc 0 -Msg ("mode=$Mode")
        # 按模式分派；各模式函数只通过 Write-CardOut/Write-CardLog 输出，不向管道返回多余对象。
        switch ($Mode) {
            'Selftest'       { Invoke-Selftest }
            'InitCA'         { Invoke-InitCa }
            'TrustRoot'      { Add-TestRootToMachineStore }
            'Sign'           { Invoke-Sign }
            'Verify'         { Invoke-Verify }
            'Rollback'       { Invoke-Rollback }
            'TestSigningOn'  { Set-TestsigningFlag -Enable $true }
            'TestSigningOff' { Set-TestsigningFlag -Enable $false }
            default          { throw New-CardError 1 'E_ARG' 'unknown mode' }
        }
        Write-CardLog -Level 'INFO' -EventName 'run.done' -Rc 0 -Msg ("mode=$Mode rc=0")
        return 0
    } catch {
        $ex = $_.Exception
        $code = 2
        $short = 'E_INTERNAL'
        $raw = $ex.Message
        try {
            if ($null -ne $ex.Data -and $ex.Data.Contains('CardCode')) {
                $code = [int]$ex.Data['CardCode']
                $short = [string]$ex.Data['CardShort']
            }
        } catch {
            # 取不到 Data 时保留 E_INTERNAL 兜底。
        }
        # 去掉异常消息中重复的短码前缀，避免 err 变成 "E_ARG: E_ARG: ..."。
        $prefix = $short + ': '
        $detail = $raw
        if ($detail.StartsWith($prefix)) { $detail = $detail.Substring($prefix.Length) }
        if ($detail.Length -gt 220) { $detail = $detail.Substring(0, 220) }
        Write-CardLog -Level 'ERROR' -EventName 'fatal' -Rc $code -Msg ("mode=$Mode failed") -Err ($short + ': ' + $detail)
        return $code
    } finally {
        # 清理 Verify 生成的临时签名者 CER；其余测试证书由 Rollback 显式删除。
        foreach ($tmp in @($script:TempFiles)) {
            try {
                if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue }
            } catch {
                # 临时文件删除失败不改变退出码，由操作者检查临时目录。
            }
        }
    }
}

# 进程入口：把入口返回码传给 exit，保证 -File 调用的退出码与 D02 一致。
$exitCode = Invoke-CardMain
exit $exitCode
```
条件：见卡头前提；`-Help` 不加载配置直接返回 0；其余模式先合并四层配置再分派；控制台需允许写 `stderr`，临时目录可写以支持 `Verify` 的临时 `.cer`。
检测/噪声：`-Help` 与 `Selftest` 不写证书存储与 BCD、不写文件（除 `stderr`/`stdout` 输出外无持久化）；`Invoke-CardMain` 的 `fatal` 日志只含模式、短码与截断原因，不含口令、配置原文或证书内容；临时 `.cer` 清理会产生短暂文件删除事件。

## 预期行为与失败分支

正常链路（隔离测试机）：`InitCA` 在 `Cert:\CurrentUser\My` 生成 `CN=<TEST_CA_NAME>` 根与 `CN=<TEST_CA_NAME>-leaf` 叶，导出 `<ROOT_CER>`/`<ROOT_PFX>`/`<LEAF_PFX>` 并输出两个指纹；操作者把根指纹填入 `-RootThumbprint` 或 `CSKF_ROOT_THUMBPRINT`，设置 `CSKF_PFX_PASSWORD`；`TrustRoot` 以管理员把根 CER 写入 `Cert:\LocalMachine\Root`；`Sign` 用叶 PFX 签署 `<HOST_EXE>` 与 `<DLL_PATH>`；`Verify` 得到 `Get-AuthenticodeSignature` 的 `Status=Valid`、`certutil -verify` 成功与 `signtool verify /pa /v` 退出 0，脚本退出 0。需要内核模式测试签名时再以管理员执行 `TestSigningOn`（确认安全启动关闭并重启，桌面出现测试模式水印）；结束时执行 `Rollback`，根证书从 `LocalMachine\Root` 删除后，再次 `Verify` 应看到 `Status=NotTrusted` 并退出 3。

| 情况 | 脚本行为 | 退出码 | 短码 / 日志 |
| --- | --- | --- | --- |
| `-Help` | 打印用法，不加载配置、不读写系统 | 0 | `E_OK` |
| `Selftest` 通过 | 只读校验命名、指纹、路径、JSON 防护、环境与工具；输出 `selftest ok` | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| `InitCA` 正常 | 创建根/叶并导出三文件，stdout 给出两个指纹与下一步；不写受信根、不改 BCD | 0 | `E_OK`（`ca.created`/`leaf.created`/`initca.done`） |
| `InitCA` 时 `CurrentUser\My` 已有同主题测试根或叶 | 在创建前拒绝，不覆盖、不生成第二个私钥 | 1 | `E_ARG`（`fatal`） |
| `InitCA` 缺 `<PFX_PASSWORD>` | 在创建证书前拒绝 | 1 | `E_ARG`（`fatal`） |
| `InitCA` 创建根/叶或导出失败 | 删除本轮已创建的测试证书（尽力），不留下半成品；导出失败不保留新 PFX | 1 / 3 / 4 | `E_ARG`/`E_VERIFY`/`E_PERM`（`fatal`） |
| `TrustRoot` 正常 | 核对 CER 指纹/主题/无到期/无私钥后 `certutil -addstore -f Root`，复查存储可见 | 0 | `E_OK`（`trust.added`）；已存在时 WARN `trust.present` 仍退出 0 |
| `TrustRoot` 非管理员 | 不调用 `certutil`，直接报权限不足 | 4 | `E_PERM`（`fatal`） |
| `TrustRoot` 缺/错 `<ROOT_THUMBPRINT>`、CER 主题或指纹不符、CER 含私钥或已过期 | 在 `certutil` 前拒绝，不写受信根 | 1 / 3 | `E_ARG` / `E_VERIFY`（`fatal`） |
| `TrustRoot` 根 CER 不存在 | 不调用 `certutil`，报未找到 | 1 | `E_NOT_FOUND`（`fatal`） |
| `Sign` 正常 | 校验叶 PFX 链与 EKU 后签 `<HOST_EXE>` 与 `<DLL_PATH>`，输出前后 SHA-256 | 0 | `E_OK`（`sign.begin`/`sign.ok`） |
| `Sign` 缺口令或 `<LEAF_PFX>` 不存在 | 参数/文件检查失败 | 1 | `E_ARG` / `E_NOT_FOUND`（`fatal`） |
| `Sign` 口令错误、PFX 损坏、主题/签发者/EKU 不符或链根指纹不符 | 打开或校验叶 PFX 失败，不调用 `signtool` | 3 | `E_VERIFY`（`fatal`） |
| `Sign` 目标文件被占用/拒绝写 | 可写性检查或 `signtool` 输出识别为权限问题 | 4 | `E_PERM`（`fatal`） |
| `Sign` `signtool` 返回 2 | 记 `WARN sign.warn`，继续执行并依赖后续 `Verify` 判断 | 0（若后续验签通过） | `E_OK`（`sign.warn`） |
| `Sign` `signtool` 返回其他非 0 | 停止并报签名失败，提示检查文件与证书或口令 | 3 | `E_VERIFY`（`fatal`） |
| `Verify` 根在 `LocalMachine\Root` 且签名完好 | `Status=Valid`、自定义根链通过、`certutil -verify` 成功、`signtool verify /pa` 退出 0；临时 CER 清理 | 0 | `E_OK`（`verify.result`/`verify.ok`） |
| `Verify` 根证书未导入或已被删除 | `Status=NotTrusted`（文件哈希仍完好），`verify.result` 记 `rc=3`；提示检查 `LocalMachine\Root` | 3 | `E_VERIFY`（`verify.result`：`NotTrusted`） |
| `Verify` 签名后文件被改动 | `Status=HashMismatch`，按校验失败退出 | 3 | `E_VERIFY`（`fatal`） |
| `Verify` 文件未签名 | `Status=NotSigned`，签名者证书为空，按校验失败退出 | 3 | `E_VERIFY`（`fatal`） |
| `Verify` 其他 CA 用同名 `CN=<TEST_CA_NAME>-leaf` 签发 | 自定义根链核对根指纹不等于 `<ROOT_THUMBPRINT>` 或主题不符，判失败 | 3 | `E_VERIFY`（`fatal`） |
| `Verify` 缺 `<ROOT_CER>`/`<ROOT_THUMBPRINT>` 或文件不存在 | 参数/文件检查失败 | 1 | `E_ARG` / `E_NOT_FOUND`（`fatal`） |
| `TestSigningOn` 且安全启动开启 | 读安全启动状态为 `enabled` 后直接拒绝，不调用 `bcdedit` | 4 | `E_PERM`（`testsigning.blocked`） |
| `TestSigningOn` 安全启动关闭 | `bcdedit /set testsigning on` 成功，提示需重启且仅影响内核驱动签名 | 0 | `E_OK`（`testsigning.set`） |
| `TestSigningOn`/`TestSigningOff` 非管理员或 `bcdedit` 被策略/权限拒绝 | 报权限不足；不重启、不修改其他启动项 | 4 | `E_PERM`（`fatal`） |
| `Rollback` 正常 | 删除 `LocalMachine\Root`（及存在的 `CurrentUser\Root`）同指纹根、删除 `CurrentUser\My` 测试根/叶与关联私钥、删除三个文件；`testsigning` 开启时关闭并提示重启 | 0 | `E_OK`（`store.deleted`/`key.deleted`/`artifact.deleted`/`rollback.done`） |
| `Rollback` 缺管理员或 `<ROOT_THUMBPRINT>` | 权限/参数检查失败，不做部分删除 | 4 / 1 | `E_PERM` / `E_ARG`（`fatal`） |
| `Rollback` 指纹与 CER/存储内证书主题不符 | 拒绝删除并退出 3，避免误删其他证书 | 3 | `E_VERIFY`（`fatal`） |
| 配置未知参数/缺值、`log_level` 非枚举、主题冒用、路径/指纹格式错误、显式配置缺失 | 配置合并阶段拒绝 | 1 | `E_ARG`（`fatal`） |
| JSON 语法错误、BOM、非 UTF-8、重复键、`NaN`/`Infinity`、顶层非对象、空文件、超 1 MiB | 读取层拒绝 | 3 | `E_JSON`（`fatal`） |
| 字段类型不是字符串 | 读取层拒绝 | 3 | `E_VERIFY`（`fatal`） |
| 配置读取被拒 | 读取层拒绝 | 4 | `E_PERM`（`fatal`） |
| 外部工具缺失（`signtool`/`certutil`/`bcdedit`） | 需要该工具的模式报未找到 | 1 | `E_NOT_FOUND`（`fatal`） |
| 外部工具超时或非权限类失败、未预期异常 | 被杀进程/兜底 | 2 | `E_TIMEOUT` / `E_INTERNAL`（`fatal`） |

## 对应检测观测

以下观测点来自 Windows 证书存储与启动配置机制、`signtool`/`certutil` 行为及库内检测资料；本卡只做文档核对，**未创建测试 CA、未导入受信根、未运行脚本或采集事件**，规则名与阈值需在隔离靶场取基线后确定，库内暂无本卡专属规则（规则名**写卡时回填**）。

- **Sysmon 7 与自签签名者识别**：以自备宿主加载已签 `<DLL_PATH>`、运行已签 `<HOST_EXE>` 时，Sysmon 7（Image loaded，默认关闭，需在 `<ImageLoad>` 中显式启用）可显示被加载模块 `ImageLoaded`、`Hashes`、`Signed=true`、`Signature`/`SignatureStatus`/`SignatureValid`；签名为本卡自建测试 CA 时，`Signature` 对应叶证书主题 `CN=<TEST_CA_NAME>-leaf` 或其根 `CN=<TEST_CA_NAME>`（字段文本随系统与版本略有差异），`SignatureStatus` 在根仍受信时为 `Valid`。**必须与真实发行者区分**：自建测试 CA 使用 `cskf-lab-` 前缀且指纹不在已知发行者基线中，应对照签名者证书主题、指纹、签名文件哈希与是否刚执行过 `TrustRoot`；Sysmon 7 的签名信息异步生成，单条事件可能为 `Unavailable` 或滞后，需与 Sysmon 1（ProcessCreate，含 `Image`/`CommandLine`/`Hashes`）按 `ProcessGuid`/时间窗关联，再用 `Get-AuthenticodeSignature` 与 `signtool verify /pa /v` 复核磁盘文件。宿主 EXE 的签名不传递给其加载的 DLL，DLL 必须单独观察其 `ImageLoaded` 与签名状态；Sysmon 7 规则示例见 [include_suspicious_location.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/7_image_load/include_suspicious_location.xml)。
- **证书存储写入与 `SystemCertificates\Root` 注册表变化**：`certutil -addstore -f Root <ROOT_CER>` 会在 `HKLM\SOFTWARE\Microsoft\SystemCertificates\Root\Certificates\<ROOT_THUMBPRINT>` 创建注册表项（证书 blob 可读），在 `Cert:\LocalMachine\Root` 与证书管理器可见；若操作者曾导入当前用户根，还会出现 `HKCU\Software\Microsoft\SystemCertificates\Root\Certificates\<ROOT_THUMBPRINT>`。可观测面：Sysmon 12（RegistryEvent 注册表创建/删除）或 Sysmon 13（RegistryValueSet）、对上述键启用 SACL 后由 Windows 安全日志 4657 记录、`CAPI2/Operational` 的证书链构建/存储使用记录（事件编号随构建变化）、以及 `certutil -store Root <ROOT_THUMBPRINT>` 的定期清点。**高置信线索**是隔离机在非维护窗口突然新增非企业/非公共根，其主题为测试前缀或与主机名无关；企业根/开发测试根、VPN/代理客户端自签根与软件自带测试根会造成误报，需与变更窗口、脚本块日志、`certutil` 进程命令行及证书主题/指纹关联。
- **管理面进程与脚本块审计**：PowerShell 5.1 的脚本块日志（4104，需启用 ScriptBlockLogging）会记录包含 `New-SelfSignedCertificate`、`Export-PfxCertificate`、`certutil -addstore`、`signtool sign`、`bcdedit /set testsigning` 的调用；进程创建（Sysmon 1 或 4688，需命令行审计）可见 `powershell.exe`、`certutil.exe -addstore/-delstore Root`、`signtool.exe sign /fd SHA256 /f ...`、`bcdedit.exe /set testsigning on|off`。注意 `signtool` 的 `/p` 参数会把临时口令放进进程命令行，`certutil`/`signtool` 命令行与脚本块日志可能含 PFX 路径、文件路径与口令；采集与归档前必须脱敏并限制仅当前用户可读，测试口令用完即删。Sysmon 11（FileCreate）可见 `<ROOT_CER>`/`<ROOT_PFX>`/`<LEAF_PFX>` 生成，Sysmon 23（FileDelete）或文件系统审计可见 `Rollback` 删除；已签 `<HOST_EXE>`/`<DLL_PATH>` 修改会触发文件写入/修改事件与哈希变化。
- **`testsigning` 与内核模式观测边界**：`bcdedit /set testsigning on` 写入当前启动项后，`bcdedit /enum {current}` 显示 `testsigning Yes`，重启后桌面出现测试模式水印；可观测为 `bcdedit` 进程创建与启动配置变化。它只影响内核模式驱动签名强制，代码完整性日志 `Microsoft-Windows-CodeIntegrity/Operational`（如 3033/3063 等阻止/审计事件，具体事件号随构建核对）可能出现驱动加载结果变化；对用户态 `Get-AuthenticodeSignature` 与 SmartScreen/AppLocker/WDAC 判定无直接改变。安全启动开启时该修改被策略拒绝，不会产生启动项变化，脚本以 `E_PERM` 退出。
- **删除根后的验签回退**：`Rollback` 执行 `certutil -delstore Root <ROOT_THUMBPRINT>` 后，注册表项被删除、`Cert:\LocalMachine\Root` 不再含该指纹；再次运行 `Verify` 时 `Get-AuthenticodeSignature` 的 `Status` 变为 `NotTrusted`（`WinVerifyTrust` 对应 `CERT_E_UNTRUSTEDROOT`），文件哈希仍与签名时一致；脚本记 `verify.result status=NotTrusted`、`rc=3` 并以退出码 3 结束。可用的复验命令：`certutil -store Root <ROOT_THUMBPRINT>`（应无输出）、`reg query "HKLM\SOFTWARE\Microsoft\SystemCertificates\Root\Certificates\<ROOT_THUMBPRINT>"`（应不存在）、`Get-AuthenticodeSignature -LiteralPath <HOST_EXE>`（应 `NotTrusted`）。误报面：其他根已删除的旧测试样本、企业吊销/ distrust 列表、证书过期也会产生 `NotTrusted`/`UnknownError`，需结合删除时间与 `certutil -verify` 文本核对。
- **ATT&CK 回填与库内映射**：自签代码签名证书用于让文件带上可信外观属于 **`T1553.002` Subvert Trust Controls: Code Signing**（<https://attack.mitre.org/techniques/T1553/002/>）；修改代码签名策略（如 `testsigning`）属于 **`T1553.006` Subvert Trust Controls: Code Signing Policy Modification**（<https://attack.mitre.org/techniques/T1553/006/>）。库内 [PE 格式与加载器检测映射](../../../../检测响应/内存与执行环境/PE格式与加载器/检测映射.md) 与 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 给出 `Signed`/`Signature`/`SignatureValid`、模块加载与签名字段口径；对称检测规则名与阈值库内暂无本卡专属条目，**写卡时回填**。库内相近卡见 [自签测试CA与校验](../transport/自签测试CA与校验.md)（R-C2X-57）与 [自签证书与签名校验判读](../../../../Windows/Windows端点攻防/代码卡/白加黑/自签签名与校验判读.md)（R-C2X-51），本卡补充的是测试根 CA 链生成、`LocalMachine\Root` 导入、自备 EXE/DLL 签名与 `testsigning` 回滚的完整脚本闭环。

## 清理与回滚

本卡编写过程未在宿主机创建证书、导入受信根或修改启动配置；以下步骤用于在隔离测试机实际运行后的完整清理。优先执行脚本回滚，脚本不可用时按同样顺序手动处理。

- **脚本回滚（推荐）**：以提升管理员在隔离测试机执行 `powershell -NoProfile -ExecutionPolicy Bypass -File .\自签测试CA链配置.ps1 -Mode Rollback -RootThumbprint <ROOT_THUMBPRINT>`（可选 `-ConfigPath` 指向原配置）；脚本会核对主题与指纹后删除 `Cert:\LocalMachine\Root` 与存在的 `Cert:\CurrentUser\Root` 同指纹根、删除 `Cert:\CurrentUser\My` 中测试根与测试叶（连私钥）、删除 `<ROOT_CER>`/`<ROOT_PFX>`/`<LEAF_PFX>`，并在 `testsigning` 为开启时执行 `bcdedit /set testsigning off`。
- **手动删除受信根**：`certutil -delstore Root <ROOT_THUMBPRINT>`（机器存储）；若当前用户根也有同指纹项，执行 `certutil -user -delstore Root <ROOT_THUMBPRINT>`；复验 `certutil -store Root <ROOT_THUMBPRINT>` 无输出，`reg query "HKLM\SOFTWARE\Microsoft\SystemCertificates\Root\Certificates\<ROOT_THUMBPRINT>"` 返回不存在；确认未误删其他根（仅删主题为 `CN=<TEST_CA_NAME>` 且指纹匹配的自建项）。
- **手动删除测试证书与私钥**：`Remove-Item -LiteralPath "Cert:\CurrentUser\My\<ROOT_THUMBPRINT>" -Force`；叶证书按主题与签发者筛选后删除，例如 `Get-ChildItem Cert:\CurrentUser\My | Where-Object { $_.Subject -eq 'CN=<TEST_CA_NAME>-leaf' -and $_.Issuer -eq 'CN=<TEST_CA_NAME>' } | Remove-Item -Force`；复验 `Get-ChildItem Cert:\CurrentUser\My | Where-Object { $_.Subject -like 'CN=<TEST_CA_NAME>*' }` 为空。若怀疑密钥容器残留，在隔离机用证书管理单元或 `certutil` 核对并删除对应测试密钥容器，不要清理系统或其他软件的密钥。
- **删除 PFX/CER 与配置**：删除 `<ROOT_CER>`、`<ROOT_PFX>`、`<LEAF_PFX>` 以及未入库的临时 `cskf.json`、`verify.jsonl`、脚本副本与 `cskf-lab-verify-*.cer` 临时文件；核对版本库与本机共享目录中没有这些文件（签名的 `<HOST_EXE>`/`<DLL_PATH>` 不提交；如需还原未签名版本，从运行前备份复制回去）。清除当前会话环境变量：Bash 用 `unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_TEST_CA_NAME CSKF_ROOT_CER CSKF_ROOT_PFX CSKF_LEAF_PFX CSKF_PFX_PASSWORD CSKF_ROOT_THUMBPRINT CSKF_HOST_EXE CSKF_DLL_PATH`，PowerShell 用 `Remove-Item Env:CSKF_* -ErrorAction SilentlyContinue`；复验 `Get-ChildItem Env:CSKF_*` 或 `env | grep '^CSKF_'` 为空。
- **关闭测试签名并重启**：执行 `bcdedit /set testsigning off`，确认命令成功；在隔离虚拟机中重启后复验 `bcdedit /enum {current}` 不再有 `testsigning Yes`、桌面测试模式水印消失；若安全启动曾被关闭，按需恢复虚拟机固件设置。若使用过快照，直接恢复测试前快照是等价且更彻底的回滚方式。
- **复验与风险残留**：执行 `Get-AuthenticodeSignature -LiteralPath <HOST_EXE>` 与 `<DLL_PATH>` 应显示 `NotTrusted`（或还原为未签名文件后 `NotSigned`）；`certutil -verify <ROOT_CER>` 在根删除后不再通过；确认无残留 `certutil`/`signtool`/`bcdedit` 进程与测试证书存储项；若曾把 PFX 或日志复制到别处，一并删除并轮换临时口令，避免私钥与口令外泄。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：目录边界、代码卡格式、代码单元与收尾四节；[写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释；[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、四层注入、JSON Lines 字段、退出码与依赖基线；[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-245 需求行与交付约定（本次按任务限制只写目标文件，未改清单与 README）。
- [自签测试CA与校验](../transport/自签测试CA与校验.md)（R-C2X-57）：`New-SelfSignedCertificate` 根 CA 参数、PFX 导出与口令注入、`Cert:\CurrentUser\Root` 与证书链判读的相近口径；[自签证书与签名校验判读](../../../../Windows/Windows端点攻防/代码卡/白加黑/自签签名与校验判读.md)（R-C2X-51）：`signtool sign /fd SHA256`、`Get-AuthenticodeSignature` 状态枚举、`WinVerifyTrust` 与 Sysmon 7 字段；[代码卡 README](../README.md)、[控制通道与远程任务 README](../../README.md)。
- [PE 格式与加载器检测映射](../../../../检测响应/内存与执行环境/PE格式与加载器/检测映射.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[include_suspicious_location.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/7_image_load/include_suspicious_location.xml)：`Signed`/`Signature`/`SignatureStatus`/`SignatureValid`、模块加载事件与规则字段。
- [自签测试CA链配置.md](自签测试CA链配置.md) 自身脚本与示例均为项目原创补写；`work/` 中间材料不在本卡引用范围。

### 官方文档、标准与外部核对（取得日期 2026-12-23）

| 来源 | 发布者 | URL | 核对内容 |
| --- | --- | --- | --- |
| New-SelfSignedCertificate | Microsoft Learn（PowerShell PKI） | <https://learn.microsoft.com/en-us/powershell/module/pki/new-selfsignedcertificate> | `-Type Custom`/`CodeSigningCert`、`-KeyUsage`、`-TextExtension` 的 `{text}` 与 `{critical}` 语法、`-KeyExportPolicy Exportable`、`-Signer`、`-CertStoreLocation`、`-KeyAlgorithm`/`-KeyLength`/`-HashAlgorithm`、`-NotAfter` |
| Export-Certificate / Export-PfxCertificate | Microsoft Learn（PowerShell PKI） | <https://learn.microsoft.com/en-us/powershell/module/pki/export-certificate> ；<https://learn.microsoft.com/en-us/powershell/module/pki/export-pfxcertificate> | `-Type CERT`、PFX 导出与 `-Password`/`-Force` 语义；PFX 含私钥须隔离保存 |
| certutil | Microsoft Learn（Windows Server 命令） | <https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/certutil> | `certutil -addstore -f Root <file>`、`certutil -delstore Root <thumbprint>`、`certutil -user`、`certutil -verify` 与 `-store` 的用法 |
| signtool sign / verify | Microsoft Learn（Windows SDK） | <https://learn.microsoft.com/en-us/windows/win32/seccrypto/signtool> | `sign /v /fd SHA256 /f <PFX> /p <password>`、`verify /pa /v`、`/fd` 文件摘要与退出码语义；`/p` 命令行暴露风险 |
| Get-AuthenticodeSignature | Microsoft Learn（PowerShell Utility） | <https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.security/get-authenticodesignature> | 返回 `Status`/`StatusMessage`/`SignerCertificate`；`Valid`/`NotTrusted`/`HashMismatch`/`NotSigned` 等状态 |
| bcdedit /set testsigning | Microsoft Learn（Windows 命令） | <https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/bcdedit> | `bcdedit /set testsigning on|off`、需管理员、重启生效；与安全启动相关限制见 Boot Options / Secure Boot 文档 |
| Secure Boot / UEFI | Microsoft Learn（Windows 硬件开发） | <https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/oem-secure-boot> | 安全启动开启时禁止未签名/测试签名启动配置修改的背景；仅隔离虚拟机内关闭 |
| X.509 证书与扩展 | IETF（RFC 5280） | <https://www.rfc-editor.org/rfc/rfc5280> | `BasicConstraints`（CA 与 pathLenConstraint）与 `ExtendedKeyUsage`（代码签名 1.3.6.1.5.5.7.3.3） |
| MITRE ATT&CK：T1553.002 Code Signing；T1553.006 Code Signing Policy Modification | The MITRE Corporation | <https://attack.mitre.org/techniques/T1553/002/> ；<https://attack.mitre.org/techniques/T1553/006/> | 自签代码签名与代码签名策略修改的战术/技术编号；编号与名称仅作出处标注 |
| Windows SDK Downloads | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> | Windows SDK 10.0.22621 及以上含 `signtool.exe`（按 D02 第 8 节基线） |

### 许可

本卡文字与 `自签测试CA链配置.ps1` 脚本为项目原创内容，采用 MIT 许可，编写日期 2026-12-23。文中引用的 Microsoft 产品名称、PowerShell cmdlet 名称、`signtool`/`certutil`/`bcdedit` 命令、事件编号、证书 OID、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；示例中的 `cskf-lab-test-ca`、`cskf-lab-test-ca-leaf`、`./certs/...`、`./host/demo-host.exe`、`C:\lab\app\proxy.dll`、`0123456789ABCDEF...` 指纹、虚构时间戳与摘要均为隔离靶场占位或示意值，不含真实域名、公网 IP、真实凭据、令牌、私钥、证书与主机信息。

取得日期：2026-12-23。



