# DNS 资源记录查询（R-NET-03）

- 服务：DNS 服务器
- 端口：53/udp（或自定义 `<PORT>`）
- 动作：查询常见资源记录、DNSSEC 标记、版本绑定与递归状态
- 工具：`dig`、`host`、`nslookup`
- 适用系统与版本：BIND 9.20.x 工具集；靶场实测 9.20.31
- 前提：可访问目标 DNS 服务器并授权查询
- 占位符：`<DNS_SERVER>`、`<PORT>`、`<DOMAIN>`
- 证据状态：靶场实测

## 常见记录

```bash
dig @<DNS_SERVER> -p <PORT> <DOMAIN> A +noall +answer +authority +comments
```
条件：确认 A 记录与响应状态/标志时使用；--noall 后只保留需要的小节。
作用：@ 指定 DNS 服务器，-p 指定端口，+noall 关闭所有输出小节，+answer/+authority/+comments 分别保留答案、授权与头注释。

```bash
dig @<DNS_SERVER> -p <PORT> <DOMAIN> MX +noall +answer
```
条件：枚举邮件交换记录及附带 A 记录时使用。
作用：查询类型改为 MX，其余参数同上。

```bash
dig @<DNS_SERVER> -p <PORT> <DOMAIN> TXT +noall +answer
```
条件：检查 SPF/TXT 等文本记录时使用。
作用：查询类型改为 TXT。

```bash
dig @<DNS_SERVER> -p <PORT> www.<DOMAIN> AAAA +noall +answer
```
条件：确认目标是否配置 IPv6 地址时使用。
作用：查询类型改为 AAAA。

```bash
dig @<DNS_SERVER> -p <PORT> api.<DOMAIN> A +noall +answer
```
条件：检查 CNAME 链与最终 A 记录时使用。
作用：A 查询会返回 CNAME 与目标地址（dig 默认不追递归链，但同域 CNAME 可能出现在 answer）。

```bash
dig @<DNS_SERVER> -p <PORT> _ldap._tcp.<DOMAIN> SRV +noall +answer
```
条件：查找 LDAP/Kerberos 等 SRV 记录定位服务主机时使用。
作用：查询 `_service._proto` 格式的 SRV 记录。

```bash
dig @<DNS_SERVER> -p <PORT> nonexist.<DOMAIN> A +noall +answer
```
条件：判断是否存在泛解析（wildcard）时使用；若返回普通 IP 而不是 NXDOMAIN 则存在泛解析。
作用：查询不存在的随机名字，观察 A 记录结果。

## 特性与版本

```bash
dig @<DNS_SERVER> -p <PORT> +dnssec <DOMAIN> A +noall +answer
```
条件：检查是否返回 RRSIG 与 AD 标志时使用。
作用：+dnssec 设置 DNSSEC OK (DO) 位并要求包含 RRSIG。

```bash
dig @<DNS_SERVER> -p <PORT> CH TXT version.bind +short
```
条件：确认 BIND 版本字符串是否暴露时使用；仅对授权服务器查询。
作用：CH TXT 查询特殊类/类型的 version.bind，+short 只输出值。

```bash
dig @<DNS_SERVER> -p <PORT> +recurse example.com
```
条件：验证是否允许开放递归查询时使用；示例域名可按需替换。
作用：+recurse 设置 RD 标志请求递归，观察状态是否为 REFUSED。

```bash
host www.<DOMAIN> <DNS_SERVER> -p <PORT>
```
条件：不想记 dig 参数时用 host 做快速查询。
作用：host 后依次为名字、DNS 服务器与 -p 端口。

```bash
nslookup -port=<PORT> www.<DOMAIN> <DNS_SERVER>
```
条件：在缺少 dig 的环境做基础查询时使用。
作用：-port 指定端口，参数顺序为名字后接服务器地址。

## 预期输出与失败分支

- A：`;; ->>HEADER<<- opcode: QUERY, status: NOERROR`，`flags: qr aa rd;`，`<域名> 300 IN A <IP>`。
- MX/SRV：分别出现 `MX 10 mail.<域名>.`、`SRV 0 5 389 dc1.<域名>.` 及附加 A 记录。
- 泛解析：不存在的名字仍返回 A 记录（如 `<IP>`），不能当作真实资产。
- `+dnssec`：answer 中出现 `RRSIG` 行；未签名时没有 RRSIG，status 仍 NOERROR。
- 版本：CH TXT 返回带引号的版本字符串（如 `"9.20.31..."`）。
- 递归受限：`status: REFUSED`；无法连接：`;; connection timed out; no servers could be reached`。

## 对应检测观测

- DNS 查询日志与 NXDOMAIN/REFUSED 比例异常、CH TXT 版本探测。
- DNS 枚举与隧道/解析劫持观测，见 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。
- DNS 机制与协议细节见 [DNS 解析](../../DNS解析/README.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 BIND 9.20.31 工具集靶场实测及 `man dig`、`man host`、`man nslookup`。
