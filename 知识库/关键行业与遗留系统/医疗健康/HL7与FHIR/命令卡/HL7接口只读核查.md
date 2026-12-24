# HL7 MLLP 与 FHIR 接口只读核查（R-DEEP-169）

服务：HL7 v2.x MLLP 与 FHIR REST ｜ 端口：MLLP `<MLLP_PORT>`（常见 2575/tcp）、FHIR `<FHIR_PORT>`（常见 443/tcp） ｜ 动作：只读核对本机监听、抓包中的 MLLP 帧边界与 FHIR 响应头，不发送业务报文 ｜ 工具：`ss`、`tshark`、`grep`、`curl`、`sha256sum` ｜ 适用系统与版本：iproute2 ss、TShark 4.x、GNU grep/coreutils、curl 8.x ｜ 前提：仅授权隔离实验台或自备服务；`<TARGET_IP>` 限回环/私网/文档网段；无写操作、无凭据注入 ｜ 占位符：`<TARGET_IP>`、`<MLLP_PORT>`、`<FHIR_BASE>`、`<PCAP_FILE>`、`<SAMPLE_FILE>` ｜ 证据状态：文档核对

## 本机监听与样本完整性

`ss -lnt 'sport = :<MLLP_PORT>'`
条件：在自建 HL7 接口机或实验台上核对 MLLP 服务监听地址与端口时使用。
作用：-lnt 仅列出 TCP 监听套接字，过滤表达式把范围限制在指定端口，不建立连接。
`sha256sum <SAMPLE_FILE>`
条件：取得已授权的脱敏 HL7 样本并需要固定基线时使用。
作用：计算样本 SHA-256，便于后续核对是否被改动；只读文件，不修改内容。

## 抓包中的帧边界与 FHIR 响应头

`tshark -r <PCAP_FILE> -Y 'tcp.port == <MLLP_PORT> && hl7' -T fields -e frame.number -e ip.src -e ip.dst -e tcp.len -e _ws.col.Protocol`
条件：已有被动抓包且需统计 MLLP 会话端点与帧数量时使用，不主动发包。
作用：-Y 同时限定端口与 HL7 解析成功的数据包，-T fields 输出帧号、收发地址、TCP 载荷长度与协议名。
`tshark -r <PCAP_FILE> -Y 'tcp.port == <MLLP_PORT> && tcp.payload' -T fields -e tcp.payload | head -n 5`
条件：需要确认原始载荷是否以 `0b` 开头并以 `1c0d` 结尾时使用；先在离线副本上取样。
作用：提取前 5 个十六进制 TCP 载荷，人工核对 MLLP 定界符；输出可能含 PHI，仅限授权环境查看。
`grep -a -o -E '^MSH\|[^|]*\|[^|]*\|[^|]*\|[^|]*\|[^|]*\|[^|]*\|[^|]*\|[^|]*\|[^|]*' <SAMPLE_FILE> | cut -d'|' -f1,10,12`
条件：需从纯文本样本中确认 MSH-9 消息类型与 MSH-12 版本而不输出患者字段时使用。
作用：-a 以文本方式读取，-o 仅取 MSH 行前缀，cut 只保留段名、MSH-9 与 MSH-12，避免输出 `PID-5` 等 PHI。
`curl -sSI --max-time 5 <FHIR_BASE>/metadata`
条件：仅对回环/私网自建 FHIR 服务核对能力声明端点是否可达时使用；不带认证头、不读取患者资源。
作用：-I 发 HEAD 请求，-sS 精简输出并保留错误，--max-time 限制等待；`/metadata` 返回服务器 conformance 信息。

## 预期输出与失败分支

- `ss -lnt` 有监听时输出 `State Recv-Q ... Local Address:Port` 与 `LISTEN`；无匹配返回空列表、`rc=0`，表示端口未在本机监听或端口填写不一致。
- `tshark` 过滤命中时逐行输出帧号与地址；无输出说明抓包时间窗或端口/codec 不匹配，不能据此断定无 MLLP 流量。
- MLLP 十六进制载荷应以 `0b` 起始、`1c0d` 结束；未见定界符可能是明文非 MLLP 流量或抓包截断了 TCP 段。
- `grep | cut` 输出形如 `MSH|ADT^A01|2.5.1`（依样本字段数而变），不含患者姓名；无输出表示样本非 `\r` 分隔的 MSH 开头文本。
- `curl -I` 在自建服务上返回 `HTTP/1.1 200 OK` 或 `HTTP/2 200` 及 `Content-Type: application/fhir+json`；拒绝访问返回 `401`/`403`，超时为 `rc=28`。

## 对应检测观测

- 端口与帧端点清单用于建立 MLLP 基线，异常来源与非 `0x0B` 起始帧的核对口径见 [接口机制.md](../接口机制.md) 第 5 节。
- 若 MLLP 载荷出现可读 `PID`/`OBX` 文本，说明链路未做传输加密或日志未脱敏；检测字段与误报边界同上。
- FHIR `metadata` 与 Smart 声明可核对授权端点；ATT&CK ID 写卡时核对。

## 来源与许可

- 项目自行补写，MIT 许可；命令参数按 `ss(8)`、`tshark(1)`、`grep(1)`、`curl(1)` 通用行为编写，协议口径见 [接口机制.md](../接口机制.md) 与上游 [python-hl7](../上游原文/python-hl7/README.rst)（BSD-3-Clause，独立归档）。
- 取得时间 2026-12-24；证据状态 `文档核对`（命令未在无实际服务的生产环境执行，输出为可迁移表述）。
