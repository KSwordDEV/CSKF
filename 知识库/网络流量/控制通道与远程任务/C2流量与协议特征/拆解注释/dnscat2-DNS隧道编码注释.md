# 拆解注释：dnscat2 的 DNS 隧道编码（client driver_dns.c ↔ server driver_dns.rb）

- 原文件 A：`上游原文/dnscat2/client/tunnel_drivers/driver_dns.c`，行范围 23–220（发送与解码），文件 500 余行。
- 原文件 B：`上游原文/dnscat2/server/tunnel_drivers/driver_dns.rb`，行范围 23–234（记录类型编码器与请求处理），on_request 在 292–369。
- 规范：`上游原文/dnscat2/doc/protocol.md` 第 53–136 行。
- 上游与许可：iagox86/dnscat2，commit `42f8d783488836c0e24ff25571684170be0a0cc2`，BSD-3-Clause。
- 说明：仅静态阅读；未编译、未运行。

## 1. 长度预算：先把“能塞多少”算死

`driver_dns.c:23-25`：

```c
#define MAX_FIELD_LENGTH 62
#define MAX_DNS_LENGTH   255
#define WILDCARD_PREFIX  "dnscat"
```

`driver_dns.c:34` 的宏把可用载荷长度算成一个表达式：

```
MAX_DNSCAT_LENGTH = (255/2) - strlen(domain|"dnscat") - 1 - ((255/62)+1)
```

- `255/2`：一个 hex 字符占 2 个字符（每个字节两个 hex），所以“域名总长 255”能装约 127 字节的原始数据。
- 减 `strlen(domain|"dnscat")`：要给域名后缀（或 `dnscat` 标签）留位置。
- 减 1：标签分隔符。
- 减 `((255/62)+1)`：每个标签最长 62 字符（DNS 单个 label 上限 63，留 1 位），所以 255 字符要被切成约 4 段，每段一个 `.`，这会吃掉若干字符。

服务端 `driver_dns.rb:182-214` 的 `get_max_length` 是同一预算的反向计算：`max_length/2 - domain_length`。两端用同一个上限，保证不会超长。

## 2. 客户端发送：`do_send`

`driver_dns.c:145-220` 的关键步骤：

1. `157 行` 调 `controller_get_outgoing(driver, data, MAX_DNSCAT_LENGTH)` 取一段待发字节，函数返回实际长度（受上面宏约束）。
2. `174 行` 在缓冲开头写入 `"dnscat."`（前缀标签）。
3. `182-183 行` 用 `HEXCHAR`（`36 行`）把每个字节拆成高/低半字节两个 hex 字符。
4. `187 行` 每 62 个字符插入一个 `.`，即把 hex 串切成若干 DNS label。
5. `209 行` 调 `dns_add_question(..., get_type(driver), ...)`；`get_type`（`140-143 行`）用 `rand() % type_count` 在配置的记录类型间**随机**选一个（TXT/MX/CNAME/A/AAAA 之一）。
6. `213 行` `udp_send` 把 DNS 查询报文发出去。

> 观察点：
> - 同一会话的 qtype 会在一个集合里跳变（随机），这是 dnscat2 用来混淆“单一 TXT 洪流”的手法；检测规则应按“同一子域、qtype 在 {TXT,MX,CNAME,A,AAAA} 间快速切换”来看，而不是只盯 TXT。
> - 每个 label 固定 ≤62 个 hex 字符、全大写/小写 hex，子域前缀固定 `dnscat.`（除非 server 用自定义域名）。

## 3. 客户端接收：`recv_socket_callback`

`driver_dns.c:230` 起的回调按 qtype 分支：

- **TXT**：把应答字符串直接送 `buffer_decode_hex`（`290 行` 附近）。
- **CNAME / MX**：先 `remove_domain`（`46-74 行`）去掉域名后缀，再 `buffer_decode_hex`（`307 行` / `327 行`）。
- **A**：多条 A 记录返回时，先 `qsort` 用 `cmpfunc_a`（`128 行`）按每条记录首字节（序号）排序，再拼接每条记录“首字节 + 3 字节”里的有效部分（`330-355 行` 附近）——即每条 A 记录的第 1 字节是序号，第 2 字节是数据长度，后面是负载。
- **AAAA**：与 A 类似，但每条记录是 15 字节一组（`cmpfunc_aaaa` 在 `134 行`）。

`buffer_decode_hex`（`76-126 行`）的写法很直白：循环读两个字符，`toupper` 后过 `isxdigit` 检查，遇到 `.` 跳过，最后 `c1 << 4 | c2` 合成一个字节。它**不关心记录类型本身**，只关心字符串是不是合法 hex——所以它对 TXT/CNAME/MX 都适用。

## 4. 服务端编码器：`RECORD_TYPES`

`driver_dns.rb:27-85` 定义了每种记录类型一个编码器：

```ruby
TXT: {
  requires_domain: false,
  max_length: 241,
  requires_hex: true,
  encoder: lambda { |name| ... name.unpack("H*").pack("H*") 之类 ... }
}
```

逐项看：

| 类型 | `requires_domain` | `max_length` | 编码方式（行号） |
| --- | --- | --- | --- |
| TXT | false | 241 | 纯 hex，每 63 字符切段后以 `.` 连接（`28-35 行`） |
| MX | true | 241 | 同上，但要求域名后缀，加 `.<domain>`（`36-43 行`） |
| CNAME | true | 241 | 同上（`44-51 行`） |
| A | — | `(64*3)-1 = 191` | 每 3 字节一组 → 一个 `a.b.c.d` 点分十进制；`i = rand(255 - MAX_A_RECORDS - 1)` 作为起始序号，随记录递增（`52-66 行`） |
| AAAA | — | `(16*15)-1 = 239` | 每 15 字节一组，16 条记录上限（`67-83 行`） |

- `MAX_A_RECORDS = 64`、`MAX_AAAA_RECORDS = 16`（`24-25 行`）是两个上限常量。
- A 记录第一条里的首字节是序号（`i`），紧跟一个“长度字节”（`name.length.chr`），之后才是字节；每一组不足 3 字节时用 `0xFF` 补齐（`ljust(3, "\xff")` 类做法）。
- 因此“A 记录那串看似随机 IP 的十进制数”其实有序号可循：按序号排序后拼回原字节流，这既是客户端能还原的原因，也是检测可在 DNS 响应为 A 时按此规则反解的入口。

## 5. 服务端解码：`packet_to_bytes`

`driver_dns.rb:163-180`：

```ruby
def packet_to_bytes(name)
  # 要求 name 是 /^[a-fA-F0-9.]*$/            (171 行)
  # 去掉 "." 后 pack("H*") 还原为原始字节       (177 行)
end
```

- 服务端**只接受 hex + 点**的查询名，其它字符直接拒绝（抛异常，最终在 `on_request` 的 `292-369` 里被捕获，返回 `RCODE_NAME_ERROR`，见 `329-365` 行的错误分支）。所以畸形/非法字符的查询会得到常规的 NXDOMAIN 类应答——这是服务端面对扫描时的“静默失败”表现。
- `on_request` 里，`303 行` 先 `packet_to_bytes`，`316 行` `yield(name, max_length)` 取响应，`329 行` 用 `question.answer(60, response)` 组装应答——**TTL 固定 60**。

## 6. 域名匹配

- `driver_dns.rb:108` 的 `figure_out_name`：优先用配置的域名正则（`get_domain_regex`，`92 行` 起）匹配 `^(.*)\.(domain)/i`，否则匹配 `^dnscat\.(.*)/i`（也就是客户端 `do_send` 写的前缀）。
- 这就是为什么默认配置下，所有隧道查询名都以 `dnscat.` 开头；改成自定义域名后，这个前缀消失，只能靠“**一个子域下大量长度接近固定的随机 hex 标签**”来识别。

## 7. 与检测的对照（不依赖密钥）

| 特征 | 代码依据 |
| --- | --- |
| 查询名为纯 hex 标签，长度 ≤62/标签，总长受 255 约束 | `driver_dns.c:23-34,187` |
| 默认子域前缀 `dnscat.` | `driver_dns.c:174`；`driver_dns.rb:108` |
| qtype 在同一会话内在 TXT/MX/CNAME/A/AAAA 间随机切换 | `driver_dns.c:140-143,209` |
| A 记录应答是“序号+长度+填充”的伪 IP | `driver_dns.rb:52-66`；`driver_dns.c:330-355` |
| 应答 TTL 固定 60；非法输入回 NXDOMAIN | `driver_dns.rb:329,365` |
| 应答载荷中夹着 dnscat2 包（含 5 字节明文帧头） | `protocol.md:327-335` |

更多主机侧/网络侧的检测字段与规则方向见 [../检测映射.md](../检测映射.md)。
