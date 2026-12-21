# Sliver 架构、C2 通信与配置拆解

本文整理 `Sliver/` 目录中保存的 BishopFox/sliver 上游文档与源码片段（固定提交见文末）。原文件保持原样；本文的代码块是从原文摘出的片段并添加了本库注释，注释为自行补写，不是上游说明。所有行为均来自上游文档或源码，未在本机启动服务器、编译或运行植入体。

## 组件与信任边界

`Sliver/docs/sliver-docs/pages/docs/md/Architecture.md` 第 5–10 行把系统分成四部分：

- **Server Console**：随 `sliver-server` 启动，通过内存内 gRPC 接口调用服务器；代码与客户端控制台共用，只是多了操作员管理命令。
- **Sliver Server**：管理内部数据库、启动或停止网络监听器（C2 与非 C2）。默认只有内存内 gRPC 监听；多人模式下 gRPC 才暴露到网络，默认走 mTLS，也可选 WireGuard 封装。
- **Sliver Client**：独立 `sliver-client` 二进制，连到多人模式的 gRPC 监听。
- **Implant**：运行在目标主机上的植入体，通过 C2 协议回连服务器。

同文件第 12–27 行的 ASCII 图给出三条链路：控制台到服务器（内存）、服务器到植入体（C2 Protocol）、客户端到服务器（gRPC/mTLS 或 WireGuard）。理解这张图是分清后续两类 TLS 的前提：**操作员链路**（gRPC、默认 mTLS、可加 WireGuard）与**植入体链路**（HTTP/HTTPS、DNS、mTLS、WireGuard 等 C2 listener）是两套独立配置，见 `Sliver/docs/sliver-docs/pages/docs/md/mTLS C2.md` 第 3 行“Scope”说明。

[C2 监听器注册与默认 profile](Sliver/server/c2/c2profile.go) 只做一件事：服务器启动时按 `constants.DefaultC2Profile`（值为 `default`，见 [constants.go 第 343 行](Sliver/client/constants/constants.go)）从数据库加载 HTTP C2 配置；没有就调用 `GenerateDefaultHTTPC2Config()` 生成并保存（`c2profile.go` 第 30–46 行）。

## 服务器配置：`configs/server.yaml`

上游文档 `Sliver/docs/sliver-docs/pages/docs/md/Configuration Files.md` 第 11–45 行给出默认 server.yaml。以下照录并逐项加注释：

```yaml
# 摘自 Sliver/docs/sliver-docs/pages/docs/md/Configuration Files.md 第 11–45 行
disable_host_metrics: false      # true 时重启后停止本机每秒采样与 worker 指标接收（同文件第 49 行）
daemon_mode: false               # 开启 daemon 模式的多人监听（第 50 行）
daemon:
    host: ""                     # 空串表示监听所有接口（第 52 行）
    port: 31337                  # 展开第 53 行：默认 31337；端口变化后旧客户端 profile 需重新生成
    tailscale: false             # 用 Tailscale 组网时置 true，此时不再套 Sliver 自带 WireGuard（第 54 行）
    enable_wg: false             # 显式设为 true 才给多人 gRPC 套 WireGuard；旧的 disable_wg 字段不再生效（第 55–56 行）
logs:
    level: 4                     # logrus 级别 0–6，4=INFO、5=DEBUG、6=TRACE（第 58 行）
    grpc_unary_payloads: false   # 记录一元 gRPC 负载会增加日志中的操作内容（第 59 行）
    grpc_stream_payloads: false  # 同上，针对流式负载（第 60 行）
    tls_key_logger: false        # 记录 TLS 会话密钥，仅供调试或流量分析，属敏感数据（第 61 行）
    max_size_mb: 50              # 轮转阈值，作用于 sliver.log、sliver.json、audit.json（第 57、62 行）
    max_backups: 20              # 保留的压缩备份个数（第 62 行）
    max_age_days: 90             # 备份最长保留天数（第 62 行）
    compress: true               # 轮转后压缩（第 63 行）
grpc:
    keepalive:
        min_time_seconds: 30     # 客户端 ping 最小间隔，过频会收到 GOAWAY too_many_pings（第 64–65 行）
        permit_without_stream: true   # 无活跃流时也允许 ping（第 66 行）
watch_tower: null                # 可选 VirusTotal / IBM X-Force API key 区块（第 67–70 行）
go_proxy: ""                     # 服务器端编译植入体时覆盖 GOPROXY（第 71 行）
http_default:
    headers:
        - method: GET            # 仅对匿名 HTTP 响应生效（第 72 行）
          name: Cache-Control
          value: no-store, no-cache, must-revalidate
          probability: 100       # 百分比 0–100（第 76 行）
notifications:
    enabled: false
    services: {}
cc: {}                           # GOOS/GOARCH -> C 编译器路径覆盖（第 78 行）
cxx: {}                          # 同上，C++ 编译器（第 79 行）
```

风险条件：`tls_key_logger: true` 会把可解密会话的密钥写到日志，`logs` 轮转策略同时适用于 `audit.json`；`daemon.enable_wg` 与 `tailscale` 是二选一关系（第 54–56 行），不要同时依赖。

## 操作员客户端 profile（JSON，不是 YAML）

同文件第 132–142 行给出操作员配置的字段形态。上游示例里的证书与私钥是占位文本，本库原样保留，**不是可用密钥**：

```json
{
  "operator": "alice",                  // 客户端本地标签；服务器身份取自证书 CommonName 与 token（第 144 行）
  "token": "<operator-auth-token>",     // 服务器生成的操作员令牌，应视为口令管理
  "lhost": "localhost",                 // 多人 gRPC 监听地址
  "lport": 31337,                       // 多人 gRPC 监听端口，与 daemon.port 对应
  "ca_certificate": "-----BEGIN CERTIFICATE-----\n...\n-----END CERTIFICATE-----\n",
  "private_key": "-----BEGIN EC PRIVATE KEY-----\n...\n-----END EC PRIVATE KEY-----\n",
  "certificate": "-----BEGIN CERTIFICATE-----\n...\n-----END CERTIFICATE-----\n"
}
```

上述 JSON 注释只用于本文解释，原文件不含注释。第 148–161 行说明 WireGuard 是 opt-in：用 `--enable-wg` 生成 profile 时额外出现 `wg` 块（含 `enabled`、`server_pub_key`、`client_private_key`、`client_pub_key`、`client_ip`、`server_ip`）；客户端只有在 `wg.enabled` 为 true 时自动走 WireGuard，命令行 `--enable-wg`/`--disable-wg` 可覆盖且互斥（第 163–167 行）。

## 植入体 C2 传输：mTLS 配置与帧格式

[mTLS C2.md](Sliver/docs/sliver-docs/pages/docs/md/mTLS%20C2.md) 第 5–24 行描述连接建立：`server/c2/mtls.go` 的 `StartMutualTLSListener` 启动 TLS 监听，要求并校验客户端证书，使用植入体 mTLS CA，强制 TLS 1.3；植入体端发送 yamux 前言 `MUX/1` 后双方进入 yamux 多路复用，每个 C2 信封走一条流并在发送后关闭。

源码中对应的 TLS 配置（`Sliver/server/c2/mtls.go` 第 454–461 行）：

```go
tlsConfig := &tls.Config{
	RootCAs:      mtlsCACertPool,                // 信任池只含 Sliver 自己的植入体 mTLS CA
	ClientAuth:   tls.RequireAndVerifyClientCert, // 没有有效客户端证书直接握手失败
	ClientCAs:    mtlsCACertPool,                // 用同一 CA 校验植入体证书
	Certificates: []tls.Certificate{cert},       // 服务器监听证书
	MinVersion:   tls.VersionTLS13,              // 强制 TLS 1.3，排除旧版本降级
}
```

同文件第 55–57 行的常量限定服务端最大消息 `ServerMaxMessageSize = (2 * 1024 * 1024 * 1024) - 1`、yamux 前言 `MUX/1`，第 168 行附近对缺少前言的连接记录拒绝日志（文档第 84 行）。文档第 28–30 行给出的单流帧格式为 `[raw minisign signature | uint32 little-endian payload length | protobuf envelope payload]`，第 43–50 行说明签名固定 74 字节（2 字节算法 `0x6445` + 8 字节 Key ID + 64 字节 Ed25519 签名），长度字段只算 protobuf 负载。信封结构见 `Sliver/protobuf/sliverpb/sliver.proto` 第 33–39 行的 `Envelope`（`ID` 请求关联、`Type` 消息类型、`Data` 正文字节、`UnknownMessageType`）。

注意文档第 1 行声明该页不适用于 HTTP/DNS 的 Age 加密流程；后者的密钥交换与已知限制见 [Transport Encryption.md](Sliver/docs/sliver-docs/pages/docs/md/Transport%20Encryption.md) 第 5–25、41–47 行（Age 公钥与 minisign 随植入体编译写入；会话密钥用 Age 加密传输；消息用 ChaCha20Poly1305 并带会话 ID；每侧保存密文 SHA-256 防重放；已知限制包括服务器私钥泄露可还原会话密钥、消息可被重排）。

## HTTP C2 默认配置与生成逻辑

### 文档中的可调字段

[HTTPS C2.md](Sliver/docs/sliver-docs/pages/docs/md/HTTPS%20C2.md) 第 122–158 行说明 HTTP C2 配置默认位于 `~/.sliver/configs/http-c2.json`，并提醒改动可能破坏与已生成植入体的兼容性（第 124 行，应先生成植入体前修改）。`implant_config` 表（第 126–150 行）列出 `user_agent`、`chrome_base_version`、`url_parameters`、`headers`、`max_files`/`min_files`、`max_paths`/`min_paths`、`stager_file_ext`、`stager_files`、`stager_paths`、`poll_file_ext`、`poll_files`、`poll_paths`、`start_session_file_ext`、`session_file_ext`、`session_files`、`session_paths`、`close_file_ext`、`close_files`、`close_paths`；`server_config` 表（第 152–158 行）列出 `random_version_headers`、`headers`、`cookies`。

### 同提交代码中的默认值

同提交源码 `Sliver/server/configs/http-c2.go` 第 141–194 行的 `GenerateDefaultHTTPC2Config()` 才是程序实际写入的默认值：

```go
// 摘自 Sliver/server/configs/http-c2.go 第 148–191 行（省略空切片初始化两行）
implantConfig := clientpb.HTTPC2ImplantConfig{
	UserAgent:          "",                  // 空串：生成植入体时随机挑选与平台匹配的 UA（HTTPS C2.md 第 130 行）
	ChromeBaseVersion:  DefaultChromeBaseVer, // 常量 106（第 30–33 行）
	MacOSVersion:       DefaultMacOSVer,      // 常量 "10_15_7"
	NonceQueryArgChars: "abcdefghijklmnopqrstuvwxyz", // nonce 使用的字符集
	NonceQueryLength:   1,                   // 放在 URL 参数里的 nonce 长度
	NonceMode:          "UrlParam",          // Url 或 UrlParam；默认作为查询参数
	MaxFileGen:         4,                   // 每条 URL 随机文件名段上限
	MinFileGen:         2,                   // 下限
	MaxPathGen:         4,                   // 每条 URL 追加路径段上限
	MinPathGen:         2,
	MaxPathLength:      4,                   // 路径段自身长度范围（第 113–119 行校验下限为 1）
	MinPathLength:      2,
	Extensions:         []string{"js", "", "php"}, // 允许的“文件扩展名”集合；空串表示无扩展名
	PathSegments:       pathSegments,        // 由 Files 与 Paths 两组词表合并而来（第 206–230 行）
}
serverHeaders := []*clientpb.HTTPC2Header{
	{Method: "GET", Name: "Cache-Control", Value: "no-store, no-cache, must-revalidate", Probability: 100},
}
serverConfig := clientpb.HTTPC2ServerConfig{
	RandomVersionHeaders: false,             // 不伪造 Apache/Nginx/PHP 版本头
	Headers:              serverHeaders,
	Cookies:              cookies,           // 名称取自第 236 行起的 Cookies 列表
}
```

两个可直接从源码确认的事实：

- 文档第 184–190 行描述默认扩展名与消息类型的对应为 `.woff`=Stagers、`.js`=长轮询、`.html`=密钥交换、`.php`=会话消息、`.png`=关闭会话；而第 141–167 行当前默认 `Extensions` 只有 `"js"`、空串、`"php"`。两处对“默认值”的表述不一致，引用时以所查文件为准；`Extensions` 如何映射到各消息类型由植入体与服务器构建路径共同决定，本文未运行验证。
- 文档表格使用 `max_files`、`stager_file_ext` 等 JSON 键名，源码结构体字段是 `MaxFileGen`、`Extensions` 等。`c2profiles` 命令负责导出、导入和生成 profile（见 [client/command/c2profiles/README.md](Sliver/client/command/c2profiles/README.md) 与教程 [3 - C2 Profiles and configuration.md](Sliver/docs/sliver-docs/pages/tutorials/md/3%20-%20C2%20Profiles%20and%20configuration.md) 第 1–15 行）；两份命名之间的实际磁盘映射未在本机运行核对。

字段选择的理由（上游文档自述，非本库推测）：HTTPS C2.md 第 170 行把“网络层规避”列为设计目标，具体手段是“Procedural C2”——每个请求的 URL、查询参数随机生成（第 174–176 行），且每个植入体只嵌入服务器 profile 的随机子集，因此同一服务器生成的两个植入体 URL 形态可以不同。默认值中 `Min*/Max*` 配对给随机化留了区间；`probability` 字段控制某 header 或参数被加入请求的百分比（第 132–133 行）；`NonceQueryLength: 1` 与文档第 204–211 行描述的 nonce 公式共同决定编码器选择。

### 请求路径上的编码器选择

`Sliver/docs/sliver-docs/pages/docs/md/HTTPS C2.md` 第 204–211 行说明：nonce 是 `(随机数 * EncoderModulus) + encoderID`，以查询参数 `_` 发出，外观类似缓存清除参数；服务器对 nonce 取模得到编码器编号，无有效 nonce 的请求不作为 C2 处理。服务器端解析 nonce 的代码在 `Sliver/server/c2/http.go` 第 389–447 行：

```go
// 摘自 Sliver/server/c2/http.go 第 389–418 行
func getNoncesFromURL(reqURL *url.URL, length int32) ([]uint64, error) {
	qNonce := ""
	nonces := []uint64{}
	for arg, values := range reqURL.Query() {          // 先扫描查询参数
		if len(arg) == int(length) || int(length) == 0 { // 参数名长度过滤；length=0 表示匿名处理路径，不限参数名长度
			qNonce = digitsOnly(values[0])             // 只保留数字字符，忽略夹杂字母的干扰
			nonce, err := strconv.ParseUint(qNonce, 10, 64)
			if err != nil {
				continue                               // 空串或纯字母解析失败：跳过该参数
			}
			nonces = append(nonces, nonce)
		}
	}

	for _, segment := range strings.Split(reqURL.Path, "/") { // 再扫描每个路径段
		qNonce = digitsOnly(segment)
		nonce, err := strconv.ParseUint(qNonce, 10, 64)
		if err != nil {
			continue
		}
		nonces = append(nonces, nonce)
	}

	if len(nonces) == 0 {                              // 一个候选都没有：记录告警并返回 ErrMissingNonce
		httpLog.Warn("Nonce not found in request")
		return []uint64{}, ErrMissingNonce
	}
	return nonces, nil
}

// 摘自 Sliver/server/c2/http.go 第 420–444 行（函数体）
func getEncoder(reqURL *url.URL, c2config *clientpb.HTTPC2Config) (sliverEncoders.Encoder, error) {
	var (
		err    error
		nonces []uint64
	)
	if c2config != nil {
		nonces, err = getNoncesFromURL(reqURL, c2config.ImplantConfig.NonceQueryLength) // 已知 profile：按配置长度取候选
	} else {
		nonces, err = getNoncesFromURL(reqURL, 0) // 匿名处理器：不知道 nonce 长度，放宽筛选
	}
	if err != nil {
		return nil, fmt.Errorf("no encoder found")
	}
	for _, nonce := range nonces {                    // 逐个尝试，第一个能被编码器表识别的 nonce 生效
		_, encoder, err := encoders.EncoderFromNonce(nonce)
		if err == nil {
			return encoder, nil
		}
	}
	return nil, fmt.Errorf("no encoder found")
}
```

输入前提与可观察结果：这段代码只处理已经到达 HTTP 处理器的请求；无合法 nonce 时文档第 219 行说该请求不按 C2 处理，但仍可能由 `website` 静态内容应答（HTTPS C2.md 第 96、219 行）。编码器列表见同文档第 192–200 行（Base64 自定义字母表、Hex、Gzip、English、PNG、Gzip+English、Base64+Gzip），用于混淆已加密的密文，不承担安全职责。检测含义：`_=` 纯数字参数、随机路径、`.js`/`.php` 等扩展名只在一份 profile 内稳定，服务器配置修改或不同 profile 会改变这些表面特征。

## DNS C2

[DNS C2.md](Sliver/docs/sliver-docs/pages/docs/md/DNS%20C2.md) 第 5–12 行给出域名准备步骤：为 `example.com` 和 `ns1.example.com` 建 A 记录指向服务器，再为 `1.example.com` 建 NS 记录指向 `ns1.example.com`，把 `1.example.com.` 作为 DNS C2 域，并强调使用带结尾点的 FQDN。第 32–38 行说明 DNS Canary 是特意不混淆、会被 `strings` 看到的唯一域名，用来在蓝队分析样本并触发解析时告警。

上游对设计取舍的原文要点（第 64–77 行）：当前实现优先速度而非隐蔽，是完整双工隧道，最佳情况约 30 Kbps，单查询约可编码 175 字节；优点是植入体不能直接路由 TCP/UDP 时仍可经递归解析器到达攻击者控制的权威服务器。第 103–115 行解释编码选择：DNS 大小写不敏感，Base64 不安全，Hex 太浪费，Base58 约 1.33 倍开销但依赖解析器不改写字符，于是先以 A 记录返回值的 CRC32 指纹探测解析器，异常时退回 Base32。

查询容量计算见第 121–125 行的公式（`254 - len(parent) - (1 + (254-len(parent))/64)`），并行收发依赖携带顺序的 protobuf 消息，定义在 `Sliver/protobuf/dnspb/dns.proto` 第 5–29 行：

```protobuf
// 摘自 Sliver/protobuf/dnspb/dns.proto 第 5–29 行
enum DNSMessageType {
    NOP = 0;          // 指纹探测，不携带任务
    reserved 1;       // 原 TOTP，已保留不用
    INIT = 2;         // 建立 DNS 会话
    POLL = 3;         // 轮询
    CLOSE = 4;        // 关闭
    MANIFEST = 6;     // 清单
    DATA_TO_IMPLANT = 7;
    DATA_FROM_IMPLANT = 8;
    CLEAR = 9;
}
message DNSMessage {
    DNSMessageType Type = 1;
    uint32 ID = 2;    // 8 位消息 ID + 24 位 DNS 会话 ID
    uint32 Start = 3; // 该分片在完整数据中的起始偏移
    uint32 Stop = 4;  // 结束偏移
    uint32 Size = 5;  // 完整消息大小，最后一个分片 Stop = Size
    bytes Data = 6;
}
```

服务器解码分片的代码在 `Sliver/server/c2/dns.go` 第 680–692 行：

```go
// 摘自 Sliver/server/c2/dns.go 第 680–692 行
func (s *SliverDNSServer) decodeSubdata(subdomain string) (*dnspb.DNSMessage, uint32, error) {
	subdata := strings.ToLower(strings.Join(strings.Split(subdomain, "."), "")) // 去掉分隔点并转小写，消除大小写差异
	dnsLog.Debugf("subdata = %s", subdata)                                      // 调试日志会输出子域内容，属于敏感运行数据
	data, err := encoders.Base32{}.Decode([]byte(subdata))                     // 该路径按 Base32 解码
	if err != nil {
		return nil, 0, ErrInvalidMsg
	}
	msg := &dnspb.DNSMessage{}
	if err := proto.Unmarshal(data, msg); err != nil {
		return nil, 0, ErrInvalidMsg
	}
	return msg, crc32.ChecksumIEEE(data), nil                                   // 对 protobuf 原始字节算 CRC32，用于回填 A 记录校验
}
```

注意：`decodeSubdata` 只演示了 Base32 分支；文档第 109 行描述运行时会在 Base58 与 Base32 之间切换，本文未逐行追踪服务器选择分支，见 [dns.go](Sliver/server/c2/dns.go) 中 `Base32`/`Base58` 的其他出现位置。风险条件：DNS C2 对能记录递归查询的环境会留下长而高熵的 QNAME；文档第 66 行也直言“只要看就能检测”。

## 高级选项与行为开关

[C2 Advanced Options.md](Sliver/docs/sliver-docs/pages/docs/md/C2%20Advanced%20Options.md) 第 3–7 行说明高级选项按 C2 端点配置，作为 URL 编码参数附在 `generate` 的 C2 URL 后。第 9–23 行 HTTP 选项包括 `net-timeout`、`tls-timeout`、`poll-timeout`、`max-errors`、`driver`（Windows 可选 `wininet`）、`force-http`、`disable-accept-header`、`disable-upgrade-header`、`proxy`、`proxy-username`、`proxy-password`、`ask-proxy-creds`、`host-header`（文档注明用于 domain fronting）；第 25–32 行 DNS 选项包括 `timeout`、`retry-wait`、`retry-count`、`workers-per-resolver`、`max-errors`、`force-resolv-conf`、`resolvers`。

与“可停止性”相关的默认值在 HTTPS C2.md 第 17–19 行：多域名按顺序尝试，重连间隔由 `--reconnect` 控制（默认 60 秒），连续失败达到 `--max-errors`（默认 1000）后植入体终止执行。把 `max-errors` 调大、`poll-timeout` 与 beacon 间隔调长都会拉长失联后遗体保活时间，也会拉长清理窗口。

代理探测顺序见 HTTPS C2.md 第 43–50 行：HTTPS 走系统代理 → HTTP 走系统代理 → HTTPS 直连 → HTTP 直连；第 68–70 行说明启用 `wininet` 可支持 NTLM/Kerberos 代理认证，但更容易被安全产品通过已知 API 挂钩观察。

## 流量编码器（可选扩展）

[Traffic Encoders.md](Sliver/docs/sliver-docs/pages/docs/md/Traffic%20Encoders.md) 第 1–5 行：v1.6 起支持 Wasm 流量编码器，在 HTTP(S) 上对植入体与服务器之间的流量做编码/解码；默认超过 2 MB 的 C2 消息不走用户编码器而用内置编码器（阈值可在生成时配置）。第 11–27 行规定必须导出 `decode`、`encode`、`malloc`、`free`，`encode`/`decode` 返回 `(ptr << 32) | size`。本文未收录其示例代码，仅保留文档。

## 审计记录

[Audit Log.md](Sliver/docs/sliver-docs/pages/docs/md/Audit%20Log.md) 第 1–5 行：`logs/audit.json` 记录服务器端一元 gRPC 请求（含多人模式操作员请求）与会话/beacon 注册；条目写在执行之前，不代表执行成功；仅客户端的操作和交互式 `shell` 输入不记录。第 11–21 行给出单行嵌套 JSON 示例，并指出 RPC 条目 `level` 为 `info`、注册事件为 `warning`，只筛 `warn` 会漏掉注册；`msg` 是再次编码的 JSON 字符串。用途与检测关联见 [控制通道审计隔离与停止条件.md](控制通道审计隔离与停止条件.md)。

## 出处与许可

- 来源：BishopFox/sliver（https://github.com/BishopFox/sliver ），固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`，取得时间 2026-12-20。
- 上游文档页集中在新版仓库内 `docs/sliver-docs/pages/`，旧独立文档仓库内容已并入；文档中形如 `/docs?name=...` 的站内链接与 `/images/...` 图片未改写也未下载，离线阅读请沿本文链接进入原文件。
- 许可：GPL-3.0（见 [Sliver/LICENSE](Sliver/LICENSE)）；再分发或修改代码时遵守 GPL 条款，本文与原文归档保留 LICENSE。
- 本文为自行整理的导读与注释，非上游文档；未在本机执行任何服务器、植入体或载荷。
