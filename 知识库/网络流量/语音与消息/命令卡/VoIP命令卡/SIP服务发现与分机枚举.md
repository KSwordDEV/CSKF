# SIP 服务发现与分机枚举（R-KALI-107）

服务：SIP（RFC 3261，UDP/TCP 5060 及自定义端口） ｜ 端口：5060/udp、5060/tcp（自定义 `<PORT>`） ｜ 动作：发现 SIP 服务器/代理，并对授权 PBX 枚举分机号码与认证需求 ｜ 工具：`svmap`、`svwar`、`tshark` ｜ 适用系统与版本：Linux（Kali）；SIPVicious 0.3.3（`svmap`/`svwar` 脚本）；Wireshark 4.x（`sip` 字段参考覆盖至 5.0.1） ｜ 前提：仅授权自有 PBX、隔离靶场或书面授权 SIP 系统；`svmap`/`svwar` 会主动发送 SIP OPTIONS/REGISTER 请求，可能触发告警、限速或账户锁定；禁止扫描第三方或运营商网络；不猜测真实凭据 ｜ 占位符：`<TARGET_IP>`、`<CIDR>`、`<PORT>`、`<EXT_RANGE>`、`<EXT_DICT>`、`<SESSION>`、`<IFACE>`、`<PCAP_FILE>` ｜ 证据状态：文档核对

## SIP 服务发现

`svmap <CIDR> -p <PORT> -m OPTIONS -s <SESSION> -v`
条件：在已授权地址范围内发现响应 SIP OPTIONS 的服务器或代理时使用；`<CIDR>` 只填授权网段，建议先用最小范围与单端口验证。
作用：`<CIDR>` 为位置参数目标网段；`-p` 指定目标端口或端口范围；`-m OPTIONS` 指定请求方法（默认即 OPTIONS）；`-s` 保存会话名供 `svreport` 导出或 `--resume` 续扫；`-v` 输出发现信息。

## 分机枚举与认证需求判断

`svwar -e <EXT_RANGE> -p <PORT> -s <SESSION> -v <TARGET_IP>`
条件：在授权 PBX 或隔离靶场枚举指定分机区段、判断分机是否存在及是否需要认证时使用；先小范围测试，观察是否触发锁定或告警。
作用：`-e` 指定分机或范围（如 `100-120,2000`）；`-p` 指定端口；`-s` 保存会话；`-v` 增加输出；默认请求方法为 REGISTER，需要改用其他方法时用 `-m OPTIONS`（`-m` 不是扫描模式）。
`svwar -d <EXT_DICT> -m OPTIONS -p <PORT> -s <SESSION> <TARGET_IP>`
条件：已有授权扩展名候选列表（每行一个，`-` 表示 stdin）并希望改用 OPTIONS 探测时使用；`<EXT_DICT>` 不应来自无关真实泄露数据。
作用：`-d` 读取扩展名字典；`-m OPTIONS` 将请求方法从默认 REGISTER 改为 OPTIONS；`-p` 设端口，`-s` 保存会话名。

## 抓包与离线核对

`tshark -i <IFACE> -f 'udp port 5060 or tcp port 5060' -s 0 -w <PCAP_FILE>`
条件：在授权镜像口或隔离靶场接口抓取 SIP 信令时使用；不发送任何 SIP 请求。
作用：`-f` 捕获过滤器只保留 5060 UDP/TCP 流量；`-s 0` 不截断；`-w` 写入 pcap 供离线核对，自定义端口需同步调整过滤器。
`tshark -r <PCAP_FILE> -Y 'sip' -T fields -e frame.number -e ip.src -e ip.dst -e sip.Method -e sip.r-uri -e sip.Status-Code -e sip.CSeq.method`
条件：已有授权 pcap 时，核对 SIP 请求方法、Request-URI、响应码与 CSeq 方法是否与枚举操作对应时使用。
作用：`-Y sip` 只显示 SIP 报文；`-T fields` 导出帧号、源/目的 IP、`sip.Method`、`sip.r-uri`、`sip.Status-Code` 与 `sip.CSeq.method`。
`tshark -r <PCAP_FILE> -Y 'sip.Method == "OPTIONS" || sip.Method == "REGISTER"' -T fields -e frame.number -e ip.src -e ip.dst -e sip.Method -e sip.From -e sip.To -e sip.User-Agent`
条件：需要筛出 OPTIONS/REGISTER 枚举流量并查看 From/To/User-Agent 特征时使用；用于与授权时间窗和源地址核对。
作用：按 `sip.Method` 过滤两类枚举请求，导出帧号、方向、方法、`sip.From`、`sip.To` 与 `sip.User-Agent`。

## 预期输出与失败分支

- `svmap` 在发现 SIP 服务时输出响应摘要，Kali 示例中 `-v` 会打印 `Looks like we received a SIP request from <TARGET_IP>:<PORT>`；授权网段无 SIP 响应时结果为空或提示未发现设备，先核对目标、端口、防火墙与 SIP 服务是否启用。
- `svwar` 输出分机是否存在及是否需要认证的结果（输出格式随 0.3.3 版本与 PBX 响应差异略有不同）；无响应或全部被拒时先核对默认 REGISTER 与 `-m OPTIONS` 的差异、端口、传输类型与 PBX 限速。
- `svwar`/`svmap` 的端口与目标范围写错、会话名重复或 `--resume` 会话不存在时按工具报错处理；`-t` 可放慢发包速度，`--maximumtime` 可限制无响应等待；`--force` 会跳过初始合理性检查，非必要不使用。
- `svwar -m INVITE` 可能引起呼叫处理或振铃，除非授权明确允许，否则使用默认 REGISTER 或 OPTIONS。
- `tshark` 对无匹配报文的 pcap 输出空字段并退出 0；`-r` 文件不存在或损坏时退出非 0。SIP over TLS（5061）在无密钥时无法解析 `sip.*` 字段。

## 判读要点

- 候选待办行里的 `svmap -m <CIDR>` 写法有误：`-m` 是 SIP 请求方法，目标 `<CIDR>` 应作为位置参数；`svwar` 的 `-m` 同样是请求方法（默认 REGISTER，可选 OPTIONS、INVITE），不是扫描模式，候选行误把它当作模式参数。
- SIPVicious 0.3.3 的 Kali 包提供 `svmap`、`svwar`、`svcrack`、`svreport`、`svcrash` 五个工具；候选行提到的 `siparmyknife` 不在当前版本工具列表或本机帮助中，本卡不写入该命令。
- `svmap` 默认使用 OPTIONS 发现服务器；`svwar` 默认 REGISTER 枚举分机，部分 PBX 对 REGISTER 与 OPTIONS 的响应不同。`svwar` 接受 `-p <PORT> <TARGET_IP>`，也支持 `udp://<TARGET_IP>:<PORT>` URI 形式；`svmap` 的 IPv6 需用 `-6` 与 `-p`，不要套用 URI 语法。
- 主动枚举会产生真实 SIP 信令与日志；先确认授权范围、并发与时长，观察 PBX 锁定策略，发现异常立即停止。被动抓包与离线 tshark 核对不向网络发包。

## 对应检测观测

- SIP/PBX 与边界：同一源地址短时间对多个分机号发送 REGISTER/OPTIONS、`To`/`From` 呈现连续号码、大量 401/403/404 响应或认证挑战、异常 `User-Agent` 与高频连接；结合授权时间窗、源资产与呼叫/注册基线判断，单次 OPTIONS 发现不能直接判为攻击。
- 抓包字段：`sip.Method`、`sip.r-uri`、`sip.Status-Code`、`sip.CSeq.method`、`sip.From`、`sip.To`、`sip.User-Agent`；可对照 [短信诈骗与VoLTE异常观测](../../检测验证卡/短信诈骗与VoLTE异常观测.md) 补齐观测窗口。
- 盲区与规避面：SIPS/TLS 加密、非默认端口、自定义传输（TCP/WebSocket）、伪造源地址与低速单发枚举会降低可见性；工具默认 User-Agent 可被修改，不能只依赖特征串告警。
- 端点审计：`svmap`/`svwar`/`svcrack` 进程与命令行、会话文件写入、授权测试机的异常外联；将进程起止时间与抓包、PBX 日志对齐。
- 数据保护：真实分机号、认证挑战、会话与 pcap 属于敏感数据；仅在授权环境保存、脱敏并清理，不提交真实 SIP 抓包或分机清单。

## 相关

- [语音与消息总览](../../README.md)、[VoIP命令卡索引](README.md)、[命令卡目录](../README.md)。
- [IMS_VoLTE与SIP注册呼叫](../../机制长文/IMS_VoLTE与SIP注册呼叫.md)、[Asterisk_PJSIP与WebRTC媒体配置](../../代码卡/Asterisk_PJSIP与WebRTC媒体配置.md)。
- 命令卡格式与边界见 [数据契约](../../../../../项目文档/数据契约.md)。

## 来源与许可

- 项目自行补写，MIT 许可。
- 来源：SIPVicious OSS README 与仓库（Enable Security），<https://github.com/EnableSecurity/sipvicious>，固定提交 `485d16cf47023da050ecd73ccb92637725fdd8da`；取得 2026-12-26；许可 GPL-3.0-or-later（仅核对工具列表、用法与 IPv6 说明，未复制代码）。
- 来源：sipvicious 工具页（Kali Linux，版本 0.3.3），<https://www.kali.org/tools/sipvicious/>；取得 2026-12-26；核对 `svmap`/`svwar`/`svreport`/`svcrack` 的 `-h` 输出与示例。
- 来源：Display Filter Reference: Session Initiation Protocol（Wireshark Foundation），<https://www.wireshark.org/docs/dfref/s/sip.html>；字段参考覆盖 1.0.0–5.0.1；取得 2026-12-26；仅登记字段名，未复制正文。
- 证据状态：文档核对；未对真实 SIP 系统扫描，也未在本机运行 `svmap`/`svwar`/`tshark` 实测。
