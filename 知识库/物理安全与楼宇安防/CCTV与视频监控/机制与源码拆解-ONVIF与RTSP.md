# ONVIF Profile S/T 与 RTSP 取流、鉴权机制及源码拆解（R-DEEP-154）

## 1. 标题与范围

本文对应 `RED-HANDOFF.md` 的 R-DEEP-154（要求：ONVIF Profile S/T `GetCapabilities`/`GetStreamUri`、WS-Security UsernameToken 与 RTSP 554 Basic/Digest 机制拆解；避免把 `curl` 仅用于列端口的粗糙写法当成核对手段）。拆解对象为 ONVIF 官方规范（Core 23.12、Media 24.12、Profile S 1.3、Profile T 1.0、Streaming 26.06）、go2rtc 固定提交的 ONVIF/RTSP 客户端与鉴权源码，以及 IETF RFC 2326 与 RFC 7616 全文。

本文只做机制拆解、源码证据与检测观测映射，**不提供针对第三方摄像头的攻击步骤，不提供漏洞利用或口令猜测脚本**；所有命令与端口核对仅限自有设备或隔离授权实验室，端口核对应读取资产台账与交换机/防火墙配置，或用明确标注用途的只读管理接口，而不是用 `curl` 罗列端口。配套只读操作见 [设备与NVR只读核对](命令卡/设备与NVR只读核对.md)，防守检测规则与字段见 [视频监控检测映射](检测映射/视频监控检测映射.md)。行内代码片段中的行号均对应本地归档原件行号（链接后缀 `#L..-L..` 仅作阅读定位提示）。

## 2. 机制与材料拆解

### 2.1 服务地址发现与 Profile S/T 能力模型

ONVIF 管理面使用 SOAP over HTTP/HTTPS。Core 23.12 §8.1.2.4（[ONVIF-Core-Specification-23.12.pdf PDF 第 39 页](../../网络流量/IoT与OT安全/摄像头与NVR/ONVIF服务与鉴权/上游原文/ONVIF/ONVIF-Core-Specification-23.12.pdf)）规定：

> GetCapabilities — This method provides a backward compatible interface for the base capabilities. Refer to GetServices for a full set of capabilities. ... Category - optional, unbounded [tt:CapabilityCategory] ... If no Category is specified the device SHALL return all capabilities. RESPONSE: Capabilities [tt:Capabilities]

要点：
- 响应为分层 XML `tt:Capabilities`，给出 `Device`/`Media`/`Events`/`Imaging`/`PTZ` 等服务的 `XAddr`（服务访问 URL）以及哈希算法、辅助命令等可选能力。同页表格说明 `HashingAlgorithms` 字段：「Indicates which hashing algorithms are supported as part of HTTP and RTSP digest authentication」——即设备是否支持 SHA-256 等非 MD5 摘要算法可从能力响应判断（具体命名以固件实际返回为准）。
- Profile S 1.3 §7.2.2/§7.2.4（[ONVIF_Profile_S_Specification_v1-3.pdf PDF 第 10 页](../../网络流量/IoT与OT安全/摄像头与NVR/ONVIF服务与鉴权/上游原文/ONVIF/ONVIF_Profile_S_Specification_v1-3.pdf)）将设备端 `GetCapabilities` 标为 `M`（MANDATORY）；Profile T 进一步要求安全与 H.264/H.265 流能力，具体 Profile T 安全要求（如强制 digest、TLS 配置）写卡时按 Profile T 正文对应条款核对。
- 客户端实际请求与 go2rtc 实现一致。go2rtc `DeviceRequest`（[client.go L160-L170](上游原文/go2rtc/pkg/onvif/client.go#L160-L170)）构造 `<tds:GetCapabilities><tds:Category>All</tds:Category></tds:GetCapabilities>`。

go2rtc 初始化客户端的代码（[client.go L15-L48](上游原文/go2rtc/pkg/onvif/client.go#L15-L48)）揭示了三个容易误判的工程细节：

```go
baseURL := "http://" + u.Host
client.deviceURL = baseURL + GetPath(u.Path, PathDevice)
b, err := client.DeviceRequest(DeviceGetCapabilities)
s = FindTagValue(b, "Media.+?XAddr")
client.mediaURL = baseURL + GetPath(s, "/onvif/imaging_service") // 注：Imagin 分支，Media 见 L42
```

1. 源码 L31 先用 `"http://" + u.Host` 拼 `baseURL`（即使输入为 https URL，也仅以用户输入 host 构造基址）；随后 L41 用正则 `Media.+?XAddr` 提取能力响应里的 XAddr 文本，再通过 `GetPath(s, ...)` 取路径拼回 `baseURL`。这意味着若客户端直连摄像机时使用了非标准 HTTP 端口，或设备返回的 XAddr 携带了不同端口/主机名，go2rtc 这里只采用 XAddr 的 path 部分。
2. `GetPath(u.Path, PathDevice)` 保留非标准 device service 路径前缀（默认常量 `PathDevice = "/onvif/device_service"`，L15），说明部分厂商 ONVIF device_service 路径不是默认 `/onvif/device_service`。
3. `Request`（[client.go L177-L197](上游原文/go2rtc/pkg/onvif/client.go#L177-L197)）统一使用 `http.Client{Timeout: 5 * time.Second}` POST `application/soap+xml;charset=utf-8`，非 200 返回 `onvif: wrong response <status>`——因此排障看到「wrong response 401/400/404」分别对应鉴权拒绝、SOAP/XML 结构不接受、服务路径不对。

### 2.2 从 Profile Token 到 GetStreamUri

Profile S 要求设备与客户端支持 `GetProfiles` 与 `GetStreamUri`（Profile S 1.3 §7.8.3/§7.8.4，[PDF 第 17 页](../../网络流量/IoT与OT安全/摄像头与NVR/ONVIF服务与鉴权/上游原文/ONVIF/ONVIF_Profile_S_Specification_v1-3.pdf)）；Profile T 还要求 `GetStreamUri` 返回可用于发起实时流的 RTSP URI，并支持 RTP/UDP 与 RTP/RTSP/HTTP/TCP（Profile T 1.0 §7.9.1–7.9.3，[PDF 第 27–28 页](../../网络流量/IoT与OT安全/摄像头与NVR/ONVIF服务与鉴权/上游原文/ONVIF/ONVIF_Profile_T_Specification_v1-0.pdf)）。

go2rtc 的两步取流逻辑：
- `GetProfilesTokens`（[client.go L101-L115](上游原文/go2rtc/pkg/onvif/client.go#L101-L115)）：向 `mediaURL` 发 `MediaGetProfiles`（`<trt:GetProfiles/>`），用正则 ``Profiles.+?token="([^"]+)`` 最多提取 10 个 `Profiles` 元素的 `token` 属性（注意 L110 的第二个参数 `10` 是正则最大匹配子串数上限，码流配置超过 10 个的设备会被截断；且 `Profiles.+?token=` 非 DOTALL 时依赖标签与属性是否同行/相邻，复杂命名空间前缀差异依赖正则宽容匹配）。
- `GetStreamUri`（[client.go L137-L145](上游原文/go2rtc/pkg/onvif/client.go#L137-L145)）：

```xml
<trt:GetStreamUri>
	<trt:StreamSetup>
		<tt:Stream>RTP-Unicast</tt:Stream>
		<tt:Transport><tt:Protocol>RTSP</tt:Protocol></tt:Transport>
	</trt:StreamSetup>
	<trt:ProfileToken>...token...</trt:ProfileToken>
</trt:GetStreamUri>
```

Media 24.12 §5.15.1（[ONVIF-Media-Service-Spec-24.12.pdf PDF 第 49 页](../../网络流量/IoT与OT安全/摄像头与NVR/ONVIF服务与鉴权/上游原文/ONVIF/MONVIF-Media-Service-Spec-24.12.pdf)，注正确链接见下方列表）说明：`GetStreamUri` 请求以 RTSP 为控制协议发起实时媒体流的 URI，返回 URI 应在 profile 变更后依然长期有效（`InvalidAfterConnect=false`、`InvalidAfterReboot=false`、`timeout=PT0S`），除非设备设置 `NoRTSPStreaming` 能力，否则设备须支持按 Profile 获取流 URI。`StreamSetup` 合法组合表（Table 4）包括 RTP unicast over UDP、RTP over RTSP over HTTP/TCP 等。注意：**`GetStreamUri` 只返回 RTSP URL，不在这一步传输视频码流本身，也不等于已经完成 RTSP `DESCRIBE`/`PLAY` 鉴权。**

（PDF 准确链接：[ONVIF-Media-Service-Spec-24.12.pdf](../../网络流量/IoT与OT安全/摄像头与NVR/ONVIF服务与鉴权/上游原文/ONVIF/ONVIF-Media-Service-Spec-24.12.pdf)。）

### 2.3 WS-Security UsernameToken：PasswordDigest 计算与重放窗口

ONVIF Core 23.12 §5.9（[PDF 第 25 页](../../网络流量/IoT与OT安全/摄像头与NVR/ONVIF服务与鉴权/上游原文/ONVIF/ONVIF-Core-Specification-23.12.pdf)）规定 HTTP/HTTPS 上的服务「shall be protected using digest authentication according to [RFC 2617]」，例外为：旧设备支持 WS-UsernameToken、TLS 客户端证书授权、以及仅在 HTTPS 上基于 RFC 6750 的 JWT 客户端授权。§5.9.5 Username token profile（[PDF 第 30 页](../../网络流量/IoT与OT安全/摄像头与NVR/ONVIF服务与鉴权/上游原文/ONVIF/ONVIF-Core-Specification-23.12.pdf)）强制规定：

> A client shall use both nonce and timestamps as defined in [WS-UsernameToken]. The server shall reject any Username Token not using both nonce and creation timestamps.

go2rtc 客户端生成端（[envelope.go L29-L59](上游原文/go2rtc/pkg/onvif/envelope.go#L29-L59)）：

```go
nonce := core.RandString(16, 36)
created := time.Now().UTC().Format(time.RFC3339Nano)
pass, _ := user.Password()
h := sha1.New()
h.Write([]byte(nonce + created + pass))
...
e.Appendf(`... <wsse:Password Type="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-profile-1.0#PasswordDigest">%s</wsse:Password>
<wsse:Nonce EncodingType="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-soap-message-security-1.0#Base64Binary">%s</wsse:Nonce>
<wsu:Created ...>%s</wsu:Created> ...`,
    base64.StdEncoding.EncodeToString(h.Sum(nil)),
    base64.StdEncoding.EncodeToString([]byte(nonce)),
    created)
```

这里有一个非常关键的编码细节：
- 标准 UsernameToken `#PasswordDigest` 定义为 `Base64(SHA-1( Base64Decode(Nonce) + Created + Password ))`。其中 `Nonce` 的 XML 文本是 Base64Binary 编码，**哈希前必须先 Base64 解码还原 nonce 字节**，而不是对 XML 里的 Base64 字符串直接做 SHA-1。
- go2rtc 客户端 L34 先生成 16 位字母数字随机串 `nonce`（字符集 36），L39 把该 ASCII 字符串参与哈希，L55 输出到 `<wsse:Nonce>` 时再对它做一次 `base64` 编码。因此发送端逻辑自洽（服务端 Base64 解码 Nonce 得到原 16 字节 ASCII nonce），**前提是服务端正确执行 Base64Decode 后再拼接**。
- go2rtc 服务端校验端（[auth.go L13-L77](上游原文/go2rtc/pkg/onvif/auth.go#L13-L77)）的 `Validate` 验证了服务端侧的对应关系：

```go
const tokenAge = 5 * time.Minute
...
if !strings.HasSuffix(passwordType, "#PasswordDigest") || nonce == "" || created == "" {
    return false
}
ts, err := time.Parse(time.RFC3339Nano, created)
...
if ts.Before(now.Add(-tokenAge)) || ts.After(now.Add(tokenAge)) { return false }
decodedNonce, err := base64.StdEncoding.DecodeString(nonce)
...
h := sha1.New()
_, _ = h.Write(decodedNonce)
_, _ = h.Write([]byte(created))
_, _ = h.Write([]byte(a.password))
digest := base64.StdEncoding.EncodeToString(h.Sum(nil))
return CompareHash(a.username, username)+CompareHash(digest, password) == 2
```

从 `auth.go` 可直接得出 4 条安全边界：
1. **时间窗与设备时钟同步**：服务端允许 `Created` 偏差 ±5 分钟（L13 `tokenAge`、L55 判断）。摄像机或客户端时钟偏差超过 5 分钟会稳定返回认证失败；NTP 对时是 ONVIF 排障前置条件，且攻击者若能篡改 NTP/时钟可扩大重放窗口。
2. **缺少 Nonce 重放缓存**：`Validate` 每次只检查时间戳新鲜度与 SHA-1 摘要是否匹配，**没有维护已使用 nonce 的去重缓存**。在 ±5 分钟窗口内捕获的完整 SOAP 请求若被原样重放给同类实现，存在通过校验的窗口。这与官方安全通报相互印证：CISA ICSA-22-193-01（[cisa-icsa-22-193-01.html](上游原文/CISA/cisa-icsa-22-193-01.html)）报告大华设备 CVE-2022-30563 为 ONVIF authentication replay，CVE-2022-30561 为 pass-the-hash 认证重放。
3. **兼容明文 PasswordText**：L38 `passwordType == "" || strings.HasSuffix(passwordType, "#PasswordText")` 时直接比对用户名/口令（经 `CompareHash` 做 SHA-256 预哈希 + `subtle.ConstantTimeCompare` 常量时间比较）。在 HTTP 明文传输下，若设备允许 `#PasswordText` 或未启用 HTTPS，口令等价于明文上网。
4. **HTTP 明文下的被动嗅探风险**：即便使用 `#PasswordDigest`，HTTP 明文传输的 Username/Nonce/Created/Digest 仍暴露账号名、时间戳并允许离线字典猜测（SHA-1 无盐计算极快）；核心防护依赖关闭明文口令类型、强制强口令、优先 HTTPS/Digest。

### 2.4 RTSP 554：RFC 2326 会话方法与 Basic/Digest 要求

ONVIF Streaming 26.06 §5.2.2.1（[ONVIF-Streaming-Spec-26.06.pdf PDF 第 18 页](../../网络流量/IoT与OT安全/摄像头与NVR/ONVIF服务与鉴权/上游原文/ONVIF/ONVIF-Streaming-Spec-26.06.pdf)）规定：

> All devices and clients shall support RTSP ([RFC 2326]) for session initiation and playback control. RTSP shall use TCP as its transport protocol, the default TCP port for RTSP traffic is 554. The Session Description Protocol (SDP) shall be used to provide media stream information and SDP shall conform to [RFC 4566].

同页 Table 2 列出 RTSP 方法方向与强制级别：`OPTIONS`（M，查询可选方法能力）、`DESCRIBE`（M，获取媒体参数）、`ANNOUNCE`（X 扩展）、`SETUP`（M，设置媒体会话参数）、`PLAY`（M，开始发送媒体流）、`PAUSE`（Live 为 O、Replay 为 M）等。

RFC 2326（[rfc2326.txt](上游原文/IETF/rfc2326.txt)）对应位置：
- `10.4 SETUP`（L1844）、`10.5 PLAY`（L1891）、`10.8 GET_PARAMETER`（L2090）；`WWW-Authenticate` 头定义在 `12.44` 节（L3506 起，页眉处 L3506 截断为 `WWW-Authentica`，正文见后续页）。
- 认证客户端能力在附录 D.1.2（L4861–L4866）：

```
In order to access media presentations from RTSP servers that require
authentication, the client MUST additionally be able to do the following:
  * recognize the 401 status code;
  * parse and include the WWW-Authenticate header;
  * implement Basic Authentication and Digest Authentication.
```

典型控制流是：客户端发 `DESCRIBE rtsp://<TARGET_IP>:554/<STREAM_PATH>` → 服务器回 `401 Unauthorized` 带 `WWW-Authenticate: Basic realm="..."` 或 `Digest realm="...", nonce="...", ...` → 客户端在后续请求中带 `Authorization` 头重试。注意：
- **RTSP 本身默认是 TCP 554 明文文本协议**，Basic 认证只是 `Authorization: Basic base64(user:pass)`（Base64 可逆编码），在 554 明文链路上嗅探即可还原口令；Digest 不直接传口令但 MD5 摘要仍可离线字典破解。
- 媒体流 RTP 有两种常见走向：`RTP/UDP`（UDP 动态端口对，默认常见偶数端口 RTP + 相邻奇数 RTCP）与 `RTP/RTSP`（TCP interleaved，复用 554 TCP 连接内的 `$` 帧交错传输）。ONVIF `GetStreamUri` 返回的 URI 本身不含用户密码时，客户端会在 RTSP 层再次做 Basic/Digest 握手。

### 2.5 go2rtc 两套 RTSP Digest 实现的强烈反差

go2rtc 代码库中同时存在两套 RTSP/通用 Digest 实现，能力差异巨大，排障与评估时必须区分「设备要求的摘要算法」和「客户端代码路径实际使用的实现」。

**A. 旧式 `pkg/tcp` 客户端认证**（[tcp/auth.go L40-L108](上游原文/go2rtc/pkg/tcp/auth.go#L40-L108)）：

```go
case "Digest":
    realm := Between(auth, `realm="`, `"`)
    nonce := Between(auth, `nonce="`, `"`)
    a.h1nonce = HexMD5(a.user, realm, a.pass) + ":" + nonce
...
case AuthDigest:
    uri := req.URL.String()
    h2 := HexMD5(req.Method, uri)
    response := HexMD5(a.h1nonce, h2)
    header := a.header + fmt.Sprintf(`, uri="%s", response="%s"`, uri, response)
```

- 只解析 `realm` 和 `nonce` 两个参数，**完全不读取 `algorithm` 和 `qop`**；固定使用 MD5。
- 计算形式是 `MD5( MD5(user:realm:pass):nonce : MD5(method:uri) )`（非 qop 的 RFC 2069 旧式三参数摘要），即使服务器 challenge 声明 `qop="auth"`，它也不回传 `qop`/`nc`/`cnonce`，遇到强制要求 `qop="auth"` 的 RTSP 服务端会认证失败；遇到仅声明 `algorithm=SHA-256` 的服务端同样失败。
- `Validate`（L90–L108）用于内置服务器校验时，首次无 Authorization 头时直接把方法置为 `AuthBasic` 并用预先算好的 `Authorization` 字符串常量时间比对（L100–L107）。这套简单比对依赖服务器预先固定的 `nonce` 等参数场景，不具备动态 nonce 防重放能力——评估自研集成代码时切勿把 `pkg/tcp` 的简易校验误当成完整 RTSP Digest 服务端。

**B. 较完整的 `pkg/xnet` Digest 实现**（[xnet/digest.go L18-L119](上游原文/go2rtc/pkg/xnet/digest.go#L18-L119)）：

- 算法选择（L34–L56）：注释明确写 `MD5 remains necessary for older cameras. SHA-256 is available for servers that advertise it. Never silently substitute one algorithm.` 支持 `MD5`、`SHA-256` 及 `-SESS` 后缀（`strings.CutSuffix(..., "-SESS")` 分离会话标记），不支持其他算法时显式报错 `digest: unsupported algorithm`。
- `qop` 处理（L64–L80）：若服务器 `qop` 列表中包含 `auth`（不区分大小写）则选 `auth`；否则报错 `digest: unsupported qop`（不支持 `auth-int`）；`userhash=true` 显式拒绝（`digest: userhash is not supported`）。
- A1/HA1 与 response（L91–L113，对照 [RFC 7616 §3.4.1–3.4.3 L584-L647](上游原文/IETF/rfc7616.txt#L584-L647)）：

```go
ha1 := sum(user.Username(), realm, password)
if sess {
    ha1 = sum(ha1, nonce, cnonce)
}
ha2 := sum(method, uri)
...
if qop != "" {
    nc := "00000001"
    response = sum(ha1, nonce, nc, cnonce, qop, ha2)
```

与 RFC 7616 的 `response = H(HA1 ":" nonce ":" nc ":" cnonce ":" qop ":" HA2)`（`sum` 内部 `strings.Join(s, ":")` 拼接后哈希，L58–L62）一致；无 qop 时退化为 `sum(ha1, nonce, ha2)`。注意 L108 `nc := "00000001"` 硬编码为 1——该函数是单次生成请求头，未维护跨请求的 nonce 计数器递增，同一 nonce 下重发同方法同 URI 请求时 `nc` 不变。

**RFC 7616 安全条款与 Digest 局限**（[rfc7616.txt](上游原文/IETF/rfc7616.txt)）：
- `SHA-256-sess` A1 公式见 §3.4.2（L608–L621）：`A1 = H(username:realm:passwd) : nonce : cnonce`，会话密钥每次认证会话不同；`A2 = Method ":" request-uri`（qop 为 `auth` 或未指定时，L639–L643）。
- §5.4 Limited-Use Nonce Values（L1261–L1284）与 §5.5 Replay Attacks（L1286–L1305）：服务器 nonce 可绑定特定客户端、特定资源、有限时间或有限使用次数；维护「nonce 只使用一次 + `Authentication-Info` 返回 `next-nonce`」能防即时重放但成本高、会导致流水线请求失败。因此 **Digest 不等于天然免疫重放**：实现是否限制 nonce 有效期、是否绑定 IP/URI、是否递增校验 `nc` 决定了抗重放强度。CISA ICSA-22-193-01 中的哈希重放 CVE-2022-30561 即为现实设备侧案例。
- §5.1 Limitations（L1163 起）与 §5.2 Storing Passwords（L1179 起）：Digest 不保护报文体机密性（不加密 RTSP URL、SDP、RTP 流内容），且服务器侧常需保存口令或 `H(username:realm:password)` 等价凭据。RTSP URL 中若嵌入 `user:pass@`（常见于监控地址栏与配置文件），任何能读配置或抓 URL 的人都能拿到明文凭据。

### 2.6 常见端口与平面划分（供台账核对，不主动探测）

| 平面 | 常见端口/承载 | 默认安全属性与核对重点 |
| --- | --- | --- |
| ONVIF SOAP 管理（HTTP） | TCP 80（或自定义 HTTP 管理端口 `<HTTP_PORT>`，常见非 80 如 8000 等以台账为准） | 明文传输；检查是否允许 `#PasswordText`、是否要求 HTTP Digest 及 `HashingAlgorithms` 是否支持 SHA-256；UPnP 映射是否暴露 |
| ONVIF SOAP 管理（HTTPS） | TCP 443（或 `<HTTPS_PORT>`） | 证书是否为自签/默认证书、是否过期、私钥是否随固件共享；Core 允许 JWT 仅在 HTTPS 上（§5.9） |
| ONVIF 设备发现 | UDP 3702（WS-Discovery，组播 `239.255.255.250`） | 仅局域网发现用；与公网暴露无关但若网段互通可跨网段探测 |
| RTSP 控制/媒体 | TCP 554（默认，可改 `<RTSP_PORT>`）；RTP over RTSP interleaved 复用同一 TCP；RTP over UDP 用协商的 UDP 端口对 | Basic 为可逆 Base64，Digest 常见 MD5；检查是否支持 RTSPS/HTTPS 隧道（Profile T 条件支持项）与多源并发拉流限制 |

## 3. 检测观测与核对清单

离线抓包与日志字段可结合库内 [RTSP只读检查卡](../../网络流量/IoT与OT安全/摄像头与NVR/RTSP与RTP流边界/RTSP只读检查卡.md)、[RTSP检测映射](../../网络流量/IoT与OT安全/摄像头与NVR/RTSP与RTP流边界/RTSP检测映射.md) 和 [视频监控检测映射](检测映射/视频监控检测映射.md)。

| 信号 | 日志/事件字段与观测位置 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| ONVIF 管理接口反复认证失败或跨来源轮询 `GetCapabilities`/`GetProfiles` | Web/ONVIF 访问日志（HTTP 401/403 计数、`src_ip`、`username`）、SOAP fault（`ter:NotAuthorized`、`ActionNotSupported`）；Zeek/Suricata HTTP 与流量日志 | NVR/VMS 初始接入发现、运维批量资产盘点、第三方客户端兼容重试会产生 `GetCapabilities` 轮询；以源 IP 白名单与固定时间窗收敛 | 写卡时核对 |
| 使用 `#PasswordText` 或在 HTTP 80 明文上传输 UsernameToken | 抓包中 SOAP Header `wsse:Password` 的 `Type` 属性以 `#PasswordText` 结尾；或明文 HTTP 载荷含 `UsernameToken` | 老旧固件默认只支持 PasswordText；在隔离测试台上复现旧设备行为属正常，但不能据此认定生产网安全 | 写卡时核对 |
| WS-Security `Created` 偏移异常或窗口内相同 Nonce 重复出现 | 提取 `wsu:Created` 与设备本地时间差（绝对差 > 数秒即需关注时钟漂移，> 300 s 触发常见拒收）、`wsse:Nonce` 去重计数 | NTP 未同步、夏令时时区配置错误会造成大量合法 `Created` 超窗；同一客户端断线重试是否复用 Nonce 需按客户端实现核对 | 写卡时核对 |
| 非白名单 IP 发起 RTSP `DESCRIBE`/`SETUP`/`PLAY` 或 Basic 认证头 | 明文 RTSP 请求行方法（`OPTIONS`/`DESCRIBE`/`SETUP`/`PLAY`/`TEARDOWN`）、`Authorization` 头方案（Basic/Digest）、`CSeq`、`Session` 响应头、源/目的 IP 与 `dst_port` | NVR、流媒体转发平台、授权运维终端是主要合法来源；需要按「摄像机 IP × 允许拉流客户端 IP 白名单」建模而非只看单包方法 | T1078 |
| RTSP Digest 协商降级或旧式不兼容 | `WWW-Authenticate` 中 `algorithm`（MD5 / SHA-256 / -SESS）与 `qop` 值；客户端 `Authorization` 是否携带 `qop`/`nc`/`cnonce` | 设备固件仅支持 MD5 或非 qop Digest 属兼容性现状而非入侵证据；升级固件后协商参数改变属正常变更 | 写卡时核对 |
| RTSP 401 高频失败与同账号多源并发拉流/流外发 | NVR/摄像机审计字段 `event_type`（`login_failed`、`login_success`、`stream_play`）、`fail_reason`、`session_id`、`bytes_sent`、`src_ip`（字段口径见 [视频监控检测映射](检测映射/视频监控检测映射.md)）；Zeek `conn.log` `orig_bytes`/`resp_bytes`/`duration` | 摄像机最大并发码流数有限，运维用 VLC/播放器直连测试也会新增 1 路拉流；重点看非 NVR/VMS 来源 IP 与跨网段/公网目的地上传字节量 | T1078 |
| ONVIF/RTSP 口令明文或哈希等价凭据出现在 URL/配置文件 | 配置或日志中出现 `rtsp://<USER>:<PASS>@...` 形式字符串、VMS 摄像机管理 URL 中的明文凭据（比对时只记录存在性，不复制口令） | 部分 VMS/ONVIF 客户端工具在内部连接串中使用 `user:pass@` 属产品设计；审计应关注其是否出现在可读性过高的配置、URL 参数或外部日志中 | T1552.001 |
| ONVIF/设备认证重放或哈希重放风险版本暴露 | 固件版本对照厂商/CISA 通报（如 ICSA-22-193-01 中 CVE-2022-30561/30563 受影响版本）；抓包重放窗口观测仅在隔离实验环境授权进行 | 漏洞版本区间随型号后缀（地区版本）变化，CPE `versionEndExcluding` 与厂商型号后缀不总是一一对应，须按具体型号 Release Notes 核对 | T1078 |

核对清单：
- 确认测试对象属于自有资产或已获书面授权，优先在断开生产视频网的隔离 VLAN 或离线 pcap 上进行。
- 核对能力响应中的 `Media`/`Imaging`/`PTZ` `XAddr` 是否与客户端实际请求 URL 一致（排查 NAT/反代下 XAddr 内网地址导致连接失败）。
- 核对设备时钟与 NTP 同步状态（解释 ±5 分钟 `tokenAge` 窗口故障）；核对 `HashingAlgorithms` 与 RTSP `WWW-Authenticate` 的 `algorithm`/`qop` 是否支持 SHA-256。
- 检查 VMS/NVR 配置与运维文档中是否留存明文 `rtsp://user:pass@...` 连接串，发现后登记为凭据管理缺陷并按变更流程整改，不在报告里抄录口令。

## 4. 来源与许可

- **来源项目（代码）**：go2rtc，<https://github.com/AlexxIT/go2rtc>，固定 commit `d9f8b7ab499831d312135a34bd5ed6d03cd776dc`，取得时间 2026-12-24，许可 MIT（[LICENSE](上游原文/go2rtc/LICENSE)）。引用本地归档文件：`pkg/onvif/client.go`、`pkg/onvif/envelope.go`、`pkg/onvif/auth.go`、`pkg/tcp/auth.go`、`pkg/xnet/digest.go`。
- **来源项目（官方规范，库内已归档原件直接链接）**：ONVIF Core Specification 23.12（§5.9 PDF p.25、§5.9.5 PDF p.30、§8.1.2.4 PDF p.39）、ONVIF Media Service Specification 24.12（§5.15.1 PDF p.49）、ONVIF Profile S Specification v1.3（2019-11，§7.2 PDF p.10、§7.8 PDF p.17）、ONVIF Profile T Specification v1.0（§7.9 PDF p.27–29）、ONVIF Streaming Specification 26.06（§5.2.2 PDF p.18）。取得时间（库内归档与本卡核对时间）2026-12-24。版权归 ONVIF 所有：文档允许在保留版权、许可与免责声明的前提下复制/分发，不授予修改许可（见 Profile S PDF p.2 与库内 [ONVIF LICENSE.txt](../../网络流量/IoT与OT安全/摄像头与NVR/ONVIF服务与鉴权/上游原文/ONVIF/LICENSE.txt)）。独立归档，不并入自写 MIT 内容。
- **来源文档（标准）**：IETF RFC 2326（1998-04，<https://www.rfc-editor.org/rfc/rfc2326.txt>，本地 [rfc2326.txt](上游原文/IETF/rfc2326.txt)，Internet Society 1998 版权）；IETF RFC 7616（2015-09，<https://www.rfc-editor.org/rfc/rfc7616.txt>，本地 [rfc7616.txt](上游原文/IETF/rfc7616.txt)，IETF Trust 2015 版权、BCP 78）。固定标准编号无源码 commit；许可说明见 [IETF/LICENSE-NOTICE.txt](上游原文/IETF/LICENSE-NOTICE.txt)。独立归档，不并入自写 MIT 内容。
- **来源文档（安全通报）**：CISA ICSA-22-193-01（Dahua ASI7213X-T1，Update A 2022-07-19），<https://www.cisa.gov/news-events/ics-advisories/icsa-22-193-01>，本地 [HTML](上游原文/CISA/cisa-icsa-22-193-01.html)，取得 2026-12-24，美国政府公开通报（第三方权利归原主），独立归档。
- **上游说明与完整性**：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。OASIS WS-Security UsernameToken 1.0 原始规范 PDF 未另存本目录（公式经 go2rtc 双向实现与 Core §5.9.5 交叉核对）；未对任何真实摄像机发送 ONVIF/RTSP 报文。
- **自写许可与适用条件**：本文自写部分采用 MIT 许可。仅适用于自有或书面授权的视频监控设备与隔离实验室环境；第三方材料归各自权利人所有。
- **证据状态**：静态摘录
