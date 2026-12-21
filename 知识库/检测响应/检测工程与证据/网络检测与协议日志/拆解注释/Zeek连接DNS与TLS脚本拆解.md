# Zeek 核心协议脚本（Conn / DNS / SSL）逐段拆解

对应归档原文：
- [`../上游原文/zeek/conn_main.zeek`](../上游原文/zeek/conn_main.zeek)（337 行，提交 `13366d62d5eff903623ccc9bd00491f438098b85`）
- [`../上游原文/zeek/dns_main.zeek`](../上游原文/zeek/dns_main.zeek)（1,033 行，同提交）
- [`../上游原文/zeek/ssl_main.zeek`](../上游原文/zeek/ssl_main.zeek)（560 行，同提交）

## 1. `conn_main.zeek`：全流量基石 `conn.log`

- **L21 `type Info: record`**：定义 `conn.log` 的完整字段模式。凡带 `&log` 属性的字段均会落盘；其中 **L91 `conn_state: string &log &optional;`** 记录连接生命周期摘要（注释见 L54 起）。
- **L184 `function conn_state(c: connection, trans: transport_proto): string`**：根据发起方（`orig`）与响应方（`resp`）的 TCP 状态码组合（`TCP_ESTABLISHED`、`TCP_CLOSED`、`TCP_RESET`、`TCP_SYN_SENT` 等）映射出 `SF`、`S0`、`S1`、`REJ`、`RSTO`、`RSTR`、`SH`、`SHR`、`OTH` 等状态标签；UDP 与 ICMP 则按单向/双向报文存在性归类为 `S0` 或 `SF`。
- **L329 与 L334 双阶段 `connection_state_remove` 处理器**：
  - `event connection_state_remove(c: connection) &priority=5`（L329）：在连接从状态表移除时最先运行，汇总字节数、历史标志位（`history`）并写入 `c$conn`。
  - `event connection_state_remove(c: connection) &priority=-5`（L334）：在所有默认优先级（`0`）扩展脚本完成字段注入后最后运行，调用 **L336 `Log::write(Conn::LOG, c$conn);`** 将完整记录落盘。

## 2. `dns_main.zeek`：域名解析全生命周期观测

- **L43 `type Info: record`**：定义 `dns.log` 结构，包含事务 ID（`trans_id`）、查询名（`query`）、查询类型（`qtype`/`qtype_name`）、**响应码 `rcode`（L73）与可读名 `rcode_name`（L75）**、应答集合（`answers`）与 TTL 列表。
- **L580 `c$dns$rcode = msg$rcode;`**：将 DNS 响应头中的状态码（如 `0=NOERROR`、`3=NXDOMAIN`、`5=REFUSED`）绑定到当前待写入记录；大规模 DGA 域名生成往往表现为同一源 IP 在短时间内产生极高比例的 `NXDOMAIN`。
- **L710 `event dns_request(...)`** 与 **L766 `event dns_A_reply(...)`**：Zeek 将请求与应答拆分为独立事件并按 `trans_id` 在连接上下文中配对。若只见请求不见应答（`rejected`/`answers` 为空），可辅助判断出口 DNS 阻断或单向隐蔽外传通道。

## 3. `ssl_main.zeek`：加密通道的明文握手元数据

- **L27 `type Info: record`**：定义 `ssl.log` 核心结构，保留加密后仍可从握手明文观测到的关键元数据：
  - **L39 `cipher`**：服务端最终选定的密码套件；老旧或非常规套件常指示自研客户端或未更新工具栈。
  - **L44 `server_name`**：TLS SNI 扩展值，由 **L347 `event ssl_extension_server_name`** 在 L353 赋值 `c$ssl$server_name = names[0];`。
  - **L50 `resumed`**：布尔标记，指示本次连接是否通过 Session ID / Session Ticket 复用既有会话（高频短连接复用在长驻 C2 心跳中较为常见）。
- **L276 `event ssl_client_hello(...)`**：解析客户端宣告的协议版本、随机数、密码套件列表与压缩方法，是 JA3 等客户端指纹脚本挂接的上游事件入口。
