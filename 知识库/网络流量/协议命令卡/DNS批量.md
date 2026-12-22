# DNS 批量查询（R-PROTO-17）

- 服务：DNS 批量解析与子域枚举 ｜ 端口：53/udp（`<PORT>` 可指定非标端口） ｜ 动作：批量解析域名、爆破子域、输出结构化结果并限速 ｜ 工具：`dnsx`、`massdns`、`dig` ｜ 适用系统与版本：Linux，dig 9.20.x、dnsx 1.2.x、massdns 1.1.x ｜ 前提：一份待解析域名列表（每行一个）与可达的递归/权威 DNS 服务器；爆破需目标域授权 ｜ 占位符：`<LIST>`、`<SERVER>`、`<OUT>`、`<WORDLIST>`、`<DOMAIN>`、`<NAME>`、`<QUERIES>`、`<IP>` ｜ 证据状态：靶场实测

## dnsx

`printf '%s\n' 'www.<DOMAIN>' 'api.<DOMAIN>' | dnsx -silent -a -resp`
条件：从标准输入给域名列表、按 A 记录批量解析时使用。
作用：`-silent` 只输出结果行，`-a` 查 A 记录，`-resp` 显示应答；结果形如 `www.<DOMAIN> [A] [<IP>]`。
`printf '%s\n' 'www.<DOMAIN>' | dnsx -silent -json`
条件：需要结构化结果交给后续脚本处理时使用。
作用：`-json` 每条结果输出一行 JSON。
`printf '%s\n' 'blog.<DOMAIN>' | dnsx -silent -cname`
条件：需要查看 CNAME 链时使用。
作用：`-cname` 只请求并输出 CNAME 记录；域名无 CNAME 时无输出。
`dnsx -d <DOMAIN> -w <WORDLIST> -a -silent`
条件：已知目标域、用字典爆破子域时使用；必须同时给出 `-w`。
作用：`-d` 指定域，`-w` 指定字典，`-a` 解析 A 记录；只给 `-d` 不给 `-w` 会报错。
`printf '%s\n' 'www.<DOMAIN>' | dnsx -silent -r <SERVER> -a`
条件：需要指定解析器（不走系统默认）时使用。
作用：`-r` 指定解析器地址，`-a` 查 A 记录。

## massdns

`printf '%s\n' 'www.<DOMAIN>.' > <LIST>`
条件：准备 massdns 输入列表时使用。
作用：massdns 要求域名带末尾点（FQDN），每行一个。
`printf '%s\n' '<SERVER>' > resolvers.txt`
条件：准备解析器文件时使用。
作用：解析器文件每行一个 IP，不能带端口或注释。
`massdns -r resolvers.txt -t A -o S <LIST>`
条件：用指定解析器批量解析列表时使用。
作用：`-r` 解析器文件，`-t A` 记录类型，`-o S` 简单文本输出；成功输出形如 `www.<DOMAIN>. A <IP>`。
`massdns -r resolvers.txt -t A -o S -w <OUT> <LIST>`
条件：需要把成功解析结果写入文件时使用。
作用：`-w` 指定输出文件，其余参数同上。

判读：解析器写成不可达地址时 massdns 无输出也不报错，使用前先 `dig @<SERVER>` 确认解析器可用。

## 速率与并发控制

`massdns -r resolvers.txt -t A -o S -s 50 -i 100 <LIST>`
条件：批量爆破时使用，避免打满目标或本地解析器。
作用：`-s` 限制同时进行的探测数，`-i` 控制探测间隔；两者调小可降低对解析器和目标的压力。
`printf '%s\n' 'www.<DOMAIN>' | dnsx -silent -a -t 5 -timeout 2`
条件：需要限制 dnsx 并发与超时时使用。
作用：`-t 5` 设置并发线程数，`-timeout 2` 设置单次请求超时秒数。
`printf '%s\n' 'www.<DOMAIN> A' 'api.<DOMAIN> A' > <QUERIES> && dig -f <QUERIES> @<SERVER> +short`
条件：没有 dnsx/massdns、需要用 dig 批量查询时使用。
作用：`<QUERIES>` 每行一个 `name type`，`dig -f` 读取后串行查询，`+short` 只输出答案值。

## 输入输出约定与排错

- 输入列表要确保每行仅一个域名、无空白与注释；massdns 要求末尾带点（FQDN），dnsx 不要求。
- 多线程工具输出交错，缺点：`www.<DOMAIN> [A] [<IP>]` 中 `[A]` 指记录类型，不代表解析成功与否（空答案就不打印）。
- 全部无输出 → 先手动 `dig @<SERVER> <NAME>` 确认解析器可达且名字存在；常见原因：解析器文件格式（含注释/空格）、端口非 53 时 massdns 需 `--port`。

## 失败输出与下一分支

- dnsx `missing wordlist(w) flag required with domain(d) input` → 加 `-w`；若只想解析列表不要用 `-d`。
- massdns 无输出 → 解析器不可达或不在文件里（每行一个 IP，不能带端口/注释）；改小并发 `-s 10` 再试。
- 大量 `NXDOMAIN` → 子域字典与目标域不匹配，或目标 DNS 通配（wildcard）导致噪声；用随机子域探测是否存在通配。

## 对应检测观测

- 同一来源在短时间内对大量不同子域发起 A 查询，且大量 NXDOMAIN，是子域枚举/DNS 爆破的典型特征；`id.resp` 为同一 DNS 服务器。
- 放大的 TXT/ANY 查询与 DNS 服务器日志的高 QPS 可交叉验证。

## 来源与许可

- 命令来自 dnsx、massdns、dig 实测与各自 `--help`/文档；dnsx 为 MIT、massdns 为 GPL-3.0；卡片为项目补写，MIT 许可。
