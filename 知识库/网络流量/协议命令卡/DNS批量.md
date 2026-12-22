# DNS 批量查询（R-PROTO-17）

- 适用系统与版本：Linux；实测 dig 9.20.31、dnsx v1.2.2（Kali GNU/Linux Rolling 2026.3，WSL2）、massdns 1.1.0。
- 前提：一份待解析域名列表（每行一个）与可用的递归/权威服务器。
- 占位符：`<LIST>`、`<SERVER>`、`<OUT>`、`<WORDLIST>`。
- 证据状态：靶场实测（`work/redteam/lab-20261226/raw/run5.txt` 第 368–389 行）。

## dnsx

```bash
# 从 stdin 读域名列表，按 A 记录解析；-silent 只输出结果行；-resp 显示应答
printf 'www.lab.local\napi.lab.local\n' | dnsx -silent -a -resp
# 用 JSON 输出便于后续处理
printf 'www.lab.local\n' | dnsx -silent -json
# 解析 CNAME 链
printf 'blog.lab.local\n' | dnsx -silent -cname
# 对给定域爆破子域名（-d 域 + -w 字典）；不写 -w 会报错
dnsx -d lab.local -w <WORDLIST> -a -silent
# 指定解析器
printf 'www.lab.local\n' | dnsx -silent -r <SERVER> -a
```

实测：

```text
www.lab.local [A] [127.0.0.1]
```

（`run5.txt:376-377`；JSON 输出见 378-379；`-cname` 对无 CNAME 的域返回空，380。）
只给 `-d` 不给 `-w` 时（`run5.txt:381-382`）报错：`missing wordlist(w) flag required with domain(d) input`。

## massdns

```bash
# massdns 需要显式给出解析器文件（每行一个 IP）与域名列表
printf 'www.lab.local.\n' > <LIST>
echo '127.0.0.1' > resolvers.txt
massdns -r resolvers.txt -t A -o S <LIST>
# 只输出成功解析；-t 是记录类型，-o S 是简单文本格式
massdns -r resolvers.txt -t A -o S -w <OUT> <LIST>
```

实测（`run5.txt:385-386`）：`www.lab.local. A 127.0.0.1`。解析器文件写成不存在的服务器时（389 行）无输出、也不报错；所以用之前先确认解析器本身可用（`dig @<SERVER>` 有应答）。

## 速率与并发控制

```bash
# massdns 默认并发很高，限速用 -s（每秒查询数），批量爆破时务必限速避免打爆目标/本地
massdns -r resolvers.txt -t A -o S -s 50 -i 100 <LIST>
# dnsx 并发线程 -t，超时 -timeout
printf 'www.lab.local\n' | dnsx -silent -a -t 5 -timeout 2
# 批量 dig：用 -f 读取查询文件，比 for 循环快，但仍是串行
printf 'www.lab.local A\napi.lab.local A\n' > queries.txt
dig -f queries.txt @<SERVER> +short
```

## 输入输出约定与排错

- 输入列表要确保每行仅一个域名、无空白与注释；massdns 要求末尾带点（FQDN），dnsx 不要求。
- 多线程工具输出交错，缺点：`www.lab.local [A] [127.0.0.1]` 中 `[A]` 指记录类型，不代表解析成功与否（空答案就不打印）。
- 全部无输出 → 先手动 `dig @<SERVER> <NAME>` 确认解析器可达且名字存在；常见原因：解析器文件格式（含注释/空格）、端口非 53 时 massdns 需 `--port`。

## 失败输出与下一分支

- dnsx `missing wordlist(w) flag` → 加 `-w`；若只想解析列表不要用 `-d`。
- massdns 无输出 → 解析器不可达或不在文件里（每行一个 IP，不能带端口/注释）；改小并发 `-s 10` 再试。
- 大量 `NXDOMAIN` → 子域字典与目标域不匹配，或目标 DNS 通配（wildcard）导致噪声；用随机子域探测是否存在通配。

## 对应检测观测

- 同一来源在短时间内对大量不同子域发起 A 查询，且大量 NXDOMAIN，是子域枚举/DNS 爆破的典型特征；id.resp 为同一 DNS 服务器。
- 放大的 TXT/ANY 查询与 DNS 服务器日志的高 QPS 可交叉验证。

## 来源与许可

- 命令来自 dnsx、massdns、dig 实测与各自 `--help`/文档；dnsx 为 MIT、massdns 为 GPL-3.0。
- 原始输出在 `work/redteam/lab-20261226/raw/run5.txt`（本地）。
