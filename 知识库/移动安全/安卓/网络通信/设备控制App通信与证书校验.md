# 设备控制 App 通信与证书校验检查卡（Android）

适用系统与版本：Android 7.0（API 24）–Android 15/16（Network Security Config、证书固定、TrustManager、明文流量限制、App Links/深链接）；检查工具 Android SDK `adb` 1.0.41+、OpenSSL 3.x、`aapt2`/`apksigner` ｜ 权限与前提：仅对自有或授权测试 APK 与隔离测试设备执行只读清单/日志检查；`adb logcat` 与 `adb shell` 需设备已开启调试并获授权；自签测试 CA 链仅用于一次性隔离测试环境，不安装到生产设备、不替换真实产品证书 ｜ 完整命令：`aapt2 dump xmltree`、`adb logcat -d`、`adb shell dumpsys package`、`openssl x509`/`pkey`/`dgst`（见下文）｜ 预期输出或字段样例：NSC `cleartextTrafficPermitted`、`pin-set`、`trust-anchors`、`autoVerify`、`android:usesCleartextTraffic`；logcat `CLEARTEXT communication to <DOMAIN> not permitted by network security policy`、`CertificatePinner.check`、`SSLPeerUnverifiedException`、`TrustManagerImpl` 校验失败 ｜ 失败或空结果判据：`adb devices` 无 `device` 为连接/授权失败；`aapt2` 报 manifest 二进制解析失败需改用 `apktool` 静态核对；NSC 缺省时 Android 7+ 默认不信任用户 CA、允许明文（targetSdk 28 起默认禁用明文但 NSC 可覆写），空 `pin-set` 不等于无校验；logcat 无 TLS 失败可能是日志级别或采集时间窗不足，不能推断「证书校验通过」｜ 对应事件与日志字段：Android logcat 标签 `OkHttp`/`CertificatePinner`/`Conscrypt`/`TrustManagerImpl`/`NetworkSecurityConfig`，字段 `pid`、`tid`、`tag`、`message`；`dumpsys package` 的 `android:autoVerify`、`intentFilter`、`domainVerificationState`；TLS 握手指纹 `SPKI SHA-256`、证书 `Subject`/`Issuer`/`SAN`/`NotAfter`；`<LOG_PATH>`、`<EVENT_ID>`（写卡时核对）｜ 来源与许可：Android 官方《Network security configuration》《Android App Links》《Security with network protocols》、OkHttp CertificatePinner 文档、OpenSSL 手册，取得时间 2026-12-24；Android 文档 CC BY 4.0，OpenSSL Apache-2.0，项目补写 MIT ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-011`，服务 R-DEEP-010；与 [设备证书生命周期.md](../../../网络流量/IoT与OT安全/云IoT与设备身份/设备证书生命周期.md) 的证书字段口径衔接。

## 适用系统与版本

- **明文流量限制**：Android 9（API 28）起 `android:usesCleartextTraffic` 默认 `false`；Android 7+ 可在 `res/xml/network_security_config.xml` 中用 `<base-config cleartextTrafficPermitted="false">` 与 `<domain-config>` 逐域控制。局域网设备控制常使用 `http://<DEVICE_IP>` 或明文 mDNS，若 NSC 对私网放行需重点核对。
- **证书固定（Pinning）**：NSC `<pin-set>` 校验证书链中某张证书的 SPKI SHA-256 摘要（`digest="SHA-256"`），并可设 `expiration`；OkHttp 的 `CertificatePinner` 是应用层另一套固定机制，二者日志标签与失败文案不同。固定值应包含备份密钥对应的 pin，避免轮换时全量失联。
- **TrustManager 与用户 CA**：Android 7+ 默认只信任系统 CA，`<trust-anchors>` 中 `<certificates src="user" />` 会扩大信任面；自定义 `X509TrustManager` 若接受任意证书或忽略主机名校验会绕过系统默认检查。自签测试 CA 链只能通过 NSC `<certificates src="@raw/<TEST_CA>">` 在测试构建中显式信任，不能写入生产发布配置。
- **深链接入口**：`<intent-filter>` 的 `VIEW`/`BROWSABLE` 与 `android:autoVerify="true"` 决定 App Links 域名归属；`adb shell pm get-app-links <PACKAGE>` 可核对验证状态。未验证的自定义 scheme 深链接可被其他应用或网页触发，是设备控制入口的暴露面之一。

## 权限与前提

- 占位符：`<APK_PATH>`、`<PACKAGE>`、`<DOMAIN>`、`<DEVICE_IP>`、`<TEST_CA>`、`<TEST_LEAF>`、`<LOG_PATH>`、`<EVENT_ID>`、`<DEVICE_SERIAL>`。
- 只读边界：不安装未知 APK、不修改 NSC、不向设备写入用户 CA、不主动触发设备控制动作；自签测试 CA/叶证书仅在隔离测试目录生成，生成命令列出供离线核对，本卡未执行。
- 示例域名、IP、序列号与指纹均为合成值或 RFC 5737 文档网段（`192.0.2.0/24`），不写真实设备凭据、真实令牌或生产日志。

## 完整命令

```bash
# 0) 环境与授权设备核对
adb version
adb devices
openssl version

# 1) 静态检查 APK 清单中的明文开关、NSC 引用与深链接入口（只读）
aapt2 dump xmltree <APK_PATH> --file AndroidManifest.xml | grep -E 'usesCleartextTraffic|networkSecurityConfig|autoVerify|android:scheme|android:host|VIEW|BROWSABLE'
aapt2 dump xmltree <APK_PATH> --file res/xml/network_security_config.xml \
  | grep -E 'cleartextTrafficPermitted|pin-set|pin |digest|expiration|trust-anchors|certificates|domain-config|base-config'

# 2) 运行时核对 App Links 验证状态与已安装证书固定相关日志（只读）
adb -s <DEVICE_SERIAL> shell pm get-app-links <PACKAGE>
adb -s <DEVICE_SERIAL> shell dumpsys package <PACKAGE> | grep -E 'domainVerificationState|autoVerify|android.intent.action.VIEW'
adb -s <DEVICE_SERIAL> logcat -d -t 500 -v threadtime | grep -iE 'cleartext|certificatepinner|sslpeerunverified|trustmanager|conscrypt|networksecurityconfig' > <LOG_PATH>
```

参数就地说明：`aapt2 dump xmltree --file` 直接解析 APK 内 XML 二进制树，不执行代码；`adb logcat -d -t 500` 仅导出最近 500 行并退出， `-v threadtime` 输出时间、PID/TID、标签与级别；`grep -iE` 筛出 TLS/明文/固定相关条目并写入 `<LOG_PATH>`。

```bash
# 3) 自签测试 CA 链生成（仅在隔离测试目录，一次性自签密钥，不用于生产）
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes \
  -keyout <TEST_CA>.key -out <TEST_CA>.pem -days 1 \
  -subj '/CN=Test Device Control CA' \
  -addext 'basicConstraints=critical,CA:TRUE' \
  -addext 'keyUsage=critical,keyCertSign,cRLSign'
openssl req -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes \
  -keyout <TEST_LEAF>.key -out <TEST_LEAF>.csr -subj '/CN=<DEVICE_IP>'
openssl x509 -req -in <TEST_LEAF>.csr -CA <TEST_CA>.pem -CAkey <TEST_CA>.key \
  -set_serial 1 -out <TEST_LEAF>.pem -days 1 \
  -extfile <(printf 'subjectAltName=IP:<DEVICE_IP>\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=clientAuth,serverAuth\n')
# 计算 NSC <pin> 所需的 SPKI SHA-256（base64）
openssl x509 -in <TEST_LEAF>.pem -pubkey -noout | openssl pkey -pubin -outform DER \
  | openssl dgst -sha256 -binary | openssl base64 -A
openssl verify -CAfile <TEST_CA>.pem <TEST_LEAF>.pem
```

参数就地说明：`-nodes` 仅用于一次性测试密钥不加口令，禁止用于生产；`-days 1` 限制测试证书寿命；`subjectAltName=IP:<DEVICE_IP>` 覆盖局域网 IP 访问场景；`-extfile <(...)` 为 Bash 进程替换，Windows 可改为写入临时扩展文件；`openssl verify` 验证 CA 链。测试密钥、CSR 与证书留隔离测试目录，不提交入库。

## 预期输出或字段样例

`network_security_config.xml` 合成片段（测试构建用自签 CA 与 SPKI 固定；明文仅在私网放行，生产基线应设为 `false`）：

```xml
<?xml version="1.0" encoding="utf-8"?>
<network-security-config>
  <base-config cleartextTrafficPermitted="false">
    <trust-anchors>
      <certificates src="system" />
    </trust-anchors>
  </base-config>
  <domain-config cleartextTrafficPermitted="false">
    <domain includeSubdomains="true"><DOMAIN></domain>
    <trust-anchors>
      <certificates src="@raw/<TEST_CA>" />
    </trust-anchors>
    <pin-set expiration="2026-12-31">
      <pin digest="SHA-256"><SPKI_SHA256_BASE64></pin>
      <pin digest="SHA-256"><BACKUP_SPKI_SHA256_BASE64></pin>
    </pin-set>
  </domain-config>
</network-security-config>
```

`adb logcat` 合成片段（不含真实主机或凭据）：

```text
12-24 10:00:01.123  1234  1260 E NetworkSecurityConfig: CLEARTEXT communication to <DEVICE_IP> not permitted by network security policy
12-24 10:00:02.456  1234  1290 W CertificatePinner: CertificatePinner.check: pin verification failed for <DOMAIN>:443
12-24 10:00:02.457  1234  1290 E AndroidRuntime: javax.net.ssl.SSLPeerUnverifiedException: Certificate pinning failure
12-24 10:00:03.001  1234  1300 W TrustManagerImpl: Trust anchor found for <DOMAIN> but certificate validation failed
```

`pm get-app-links` 合成样例：`<PACKAGE>: verified: <DOMAIN>`；未验证样例：`verification: 4 [legacy_failure]`（具体状态编号随 Android 版本变化，写卡时核对）。`openssl verify` 成功输出：`<TEST_LEAF>.pem: OK`。

## 失败或空结果判据

- `adb devices` 输出 `offline`/`unauthorized` 或空列表：USB 调试未授权或连接异常；在自有测试设备上确认授权，不绕过锁定/认证机制。
- `aapt2 dump xmltree` 报 `Failed to parse` 或 NSC 文件不存在：APK 可能使用动态加载配置或旧版构建；先确认 `AndroidManifest.xml` 是否声明 `android:networkSecurityConfig`，无声明时按 Android 版本默认策略判断。
- 日志中 `CLEARTEXT ... not permitted`：明文被 NSC 拦截，属于配置生效信号；若设备控制必须走 LAN HTTP，需评估改为 TLS 或按域受限放行，不能仅关闭全局保护。
- `CertificatePinner.check` / `SSLPeerUnverifiedException`：证书固定失败，可能是 CA 轮换、 Spyware/代理注入或域名不匹配；先核对当前证书链 SPKI 与 pin 集合，再判断异常。
- `TrustManagerImpl` 校验失败：系统信任链验证失败（自签 CA 未纳入测试 NSC、证书过期、SAN 不含目标主机）；结合 `openssl x509 -text` 的 `Not After`/`SAN` 核对。
- logcat 过滤为空：采集窗口过短、logcat 缓冲区被覆盖或应用未发起对应请求；扩大窗口与缓冲区后重采，空结果不能推断「证书校验通过」或「无明文流量」。
- 自签测试 CA 生成命令在 Windows 默认 shell 失败：`-extfile <(...)` 依赖 Bash 进程替换，改用临时扩展文件；测试密钥权限需限制为当前用户。

## 对应事件与日志字段

| 观测面 | 字段/日志文本 | 蓝队用途与前提 |
| --- | --- | --- |
| logcat 明文拦截 | `NetworkSecurityConfig`、`CLEARTEXT communication to <DOMAIN> not permitted by network security policy`、PID/TID、时间 | 发现设备控制 App 尝试明文访问；需开启 logcat 采集与留存 |
| logcat 固定失败 | `CertificatePinner`、`CertificatePinner.check`、`SSLPeerUnverifiedException: Certificate pinning failure` | 提示证书链与预期 pin 不符，关联代理/中间人、CA 轮换或版本不匹配 |
| logcat 系统校验 | `TrustManagerImpl`、`Conscrypt`、`SSLHandshakeException`、证书 `Subject`/`Issuer`/`SAN`/`NotAfter` | 区分系统信任失败与固定失败；日志详细程度随 Android 版本与应用实现变化 |
| 配置与清单 | `android:usesCleartextTraffic`、`networkSecurityConfig`、`cleartextTrafficPermitted`、`pin-set`、`trust-anchors`、`certificates src="user"`、`autoVerify` | 建立 App 网络信任基线；`src="user"` 出现需核对是否为调试构建 |
| 网络侧（授权网关/代理） | SNI、TLS 版本、证书指纹 `SPKI SHA-256`、`clientHello` 与 `serverHello` 结果、目标 `<DEVICE_IP>`/`DOMAIN`、字节数 | 与端侧日志交叉验证；TLS 1.3 下部分握手指段不可见，需端侧日志补齐 |

蓝队基线方向：生产构建 `cleartextTrafficPermitted=false`、不信任用户 CA、固定集合含备份 pin 且设合理 `expiration`、深链接启用 `autoVerify` 并核对域名归属；告警方向包括新出现明文请求、pin 失败突增、未知 CA 签发设备控制域名证书、深链接验证状态由 `verified` 变为未验证。`<EVENT_ID>` 写卡时核对（Android logcat 无统一事件号）；ATT&CK ID 写卡时核对。

## 来源与许可

- 来源：Android Developers《Network security configuration》（<https://developer.android.com/training/articles/security-config>）、《Android App Links》（<https://developer.android.com/training/app-links/verify-android-applinks>）、《Security with network protocols》、OkHttp `CertificatePinner` 文档（<https://square.github.io/okhttp/>）、OpenSSL 3.x `req`/`x509`/`verify`/`pkey`/`dgst` 手册（<https://docs.openssl.org/3.x/man1/>）。版本：Android 7.0–16（API 24–36）、OpenSSL 3.x、`adb` 1.0.41+；取得时间：2026-12-24。
- 许可：Android 文档 CC BY 4.0；OkHttp Apache-2.0；OpenSSL Apache-2.0；本卡中文补写与命令组合为项目原创，MIT 许可。
- 适用条件：仅用于自有或已授权测试 APK 与隔离测试设备的只读核对；自签测试 CA 链与密钥仅用于一次性测试，不得用于生产设备或第三方 App；实际 logcat 文案与 `pm get-app-links` 状态编号随 Android 版本与厂商定制变化，写卡时核对。
- 证据状态：文档核对。未安装或运行测试 APK、未生成自签 CA、未采集真实 logcat 或抓包，样例均为合成值。

## 证据状态

证据状态：文档核对。依据 Android 官方文档、OkHttp 与 OpenSSL 手册设计只读核对与自签测试 CA 链；未安装/运行 APK、未生成测试 CA、未采集真实 logcat 或抓包。
