# amass 子域枚举（R-SCN-13）

- 适用系统与版本：Kali Linux；amass v5.1.1（`/usr/lib/amass/amass`，`run9.txt:1-2`）。
- 前提：授权域名；被动模式默认开启；主动与爆破模式会直接连接目标，需要授权覆盖。
- 占位符：`<DOMAIN>`、`<OUT>`。
- 证据状态：靶场实测（`work/redteam/lab-20261233/`，`run4.txt`、`run9.txt`、`run10.txt`）。

## 包装脚本坑与直接调用

```bash
cat /usr/bin/amass
# 若 /usr/share/libpostal/transliteration 不存在，会先执行 sudo libpostal_data download
/usr/lib/amass/amass enum -passive -d <DOMAIN> -timeout 1 -nocolor
```

实测（`run10.txt:1-15`）：`/usr/bin/amass` 是包装脚本，缺少 libpostal 时执行 `sudo libpostal_data download all /var/lib/libpostal`；非交互环境下失败仍返回 `rc=0`（`sudo: unable to read password: Input/output error`、`sudo: a password is required`）。绕过包装直接用 `/usr/lib/amass/amass`（`run9.txt:1-2` 版本 `v5.1.1`）。

## 常用子命令参数

```bash
# 枚举（-passive 已是默认，-passive 被标为 deprecated）
/usr/lib/amass/amass enum -d <DOMAIN> -timeout 1 -nocolor > <OUT>/amass.txt 2> <OUT>/amass.err
# 仅看帮助中的关键开关
/usr/lib/amass/amass enum -h
```

实测（`run9.txt:19-33`、`run4.txt:5-15`）：帮助里 `-passive` 注明 `Deprecated since passive is the default setting`；可用开关有 `-active`、`-brute`、`-config`、`-d`、`-df`、`-dir`、`-nocolor`、`-timeout`。被动枚举 `-passive -d lab.local -timeout 1 -nocolor` 输出进度条刷屏（`run9.txt:3-10`、`run4.txt:3-4`），末尾只有 `Session Scope` / `FQDN: lab.local`，没有找到子域（`run10.txt:20-25`）。`-demo` 也只有同样的范围回显（`run9.txt:12-18`）。

## 进程残留与端口

```bash
# 枚举结束后检查引擎留下的监听端口与进程
ss -tulnp | grep -E ':(199|4000|6060)\b'
ps -eo pid,args | grep '/usr/lib/amass/amass' | grep -v grep
```

实测（`run10.txt:16-30`）：引擎启动期间监听 `127.0.0.1:6060`、`0.0.0.0:199`、`*:4000`（pid 253060）；超时结束后端口仍残留。清理：`ps -eo pid,args | grep '/usr/lib/amass/amass' | grep -v grep | awk '{print $1}' | xargs -r kill -9`（`run10.txt:31-32`）。报告与退出清理里都要写明，避免误判为靶场开放端口。

## 失败输出与下一分支

- 包装脚本静默失败（`rc=0` 但无结果）→ 直接用 `/usr/lib/amass/amass`，把 stderr 另存。
- 进度条污染输出 → `-nocolor` 并重定向 stderr，在解析时过滤 `^\s*[0-9]+ / 1 \[`。
- 结果与 subfinder 差异大 → 交叉对照 [subfinder.md](subfinder.md) 与 [资产发现组合.md](资产发现组合.md) 的 DNS 校验；两者被动源不同。
- 留下 199/4000/6060 监听 → 按上面命令终止进程，再继续下一项扫描。

## 对应检测观测

- 被动模式主要查询外部源，目标侧不可见；若使用 `-active`/`-brute` 会向 DNS/Web 发送大量请求，目标 DNS 日志可见。
- 本机残留端口（199/4000/6060）会被后续 `ss`/`nmap` 扫出，表现为「非靶场服务」，报告需注明来源为 amass。

## 来源与许可

- amass v5.1.1（OWASP Amass，Apache-2.0）；项目自行补写，许可 MIT。原始输出：`work/redteam/lab-20261233/run4.txt`、`run9.txt`、`run10.txt`。
