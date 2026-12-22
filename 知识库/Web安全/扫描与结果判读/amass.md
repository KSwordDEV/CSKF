# amass 子域枚举（R-SCN-13）

- 服务：DNS 子域枚举（被动数据源与主动/爆破模式） ｜ 端口：—（引擎启动时会在扫描机本地监听 199/tcp、4000/tcp、6060/tcp，非目标端口） ｜ 动作：绕过包装脚本直接调用引擎枚举子域，并检查/清理残留监听与进程 ｜ 工具：`/usr/lib/amass/amass`、`ss`、`ps` ｜ 适用系统与版本：Kali Linux；OWASP Amass v5.x（核对 v5.1.x） ｜ 前提：授权域名；被动模式默认开启，`-active`/`-brute` 会直接连接目标，需授权覆盖 ｜ 占位符：`<DOMAIN>`、`<OUT>` ｜ 证据状态：靶场实测

## 包装脚本坑与直接调用

`cat /usr/bin/amass`
条件：首次使用发行版打包的 amass，`enum` 报错或无输出时先查看该脚本，确认它是否转调 `/usr/lib/amass/amass` 及是否触发额外下载。
作用：输出包装脚本内容；若其中在缺少 `/usr/share/libpostal/transliteration` 时执行 `sudo libpostal_data download all /var/lib/libpostal`，非交互 shell 下会因无法读取密码失败，但仍可能返回 `rc=0`。
`/usr/lib/amass/amass enum -passive -d <DOMAIN> -timeout 1 -nocolor`
条件：绕过包装脚本直接调用引擎做被动枚举时使用；`<DOMAIN>` 为授权域名，非交互环境优先用这条。
作用：enum 子命令枚举子域，-d 指定域名，-passive 为被动模式，-timeout 限制枚举时长，-nocolor 去掉颜色控制码便于解析。

## 常用子命令参数

`/usr/lib/amass/amass enum -d <DOMAIN> -timeout 1 -nocolor > <OUT>/amass.txt 2> <OUT>/amass.err`
条件：需要把标准输出与进度/stderr 分开保存时使用。
作用：被动枚举为默认行为；stdout 重定向到结果文件、stderr 到错误文件，避免进度条污染解析。
`/usr/lib/amass/amass enum -h`
条件：核对当前版本参数名与弃用标记时使用。
作用：输出 enum 子命令开关；`-passive` 标注 `Deprecated since passive is the default setting`，可用开关有 `-active`、`-brute`、`-config`、`-d`、`-df`、`-dir`、`-nocolor`、`-timeout` 等。

## 进程残留与端口

`ss -tulnp | grep -E ':(199|4000|6060)\b'`
条件：枚举结束或超时后，需要确认 amass 引擎是否仍在监听时使用（在扫描机执行，不是对目标）。
作用：-t/-u 选 TCP/UDP、-l 只看监听、-n 数字端口、-p 显示进程；过滤 199/4000/6060 三个 amass 常用本地端口，命中说明引擎未退出，这些监听不能算作目标资产。
`ps -eo pid,args | grep '/usr/lib/amass/amass' | grep -v grep`
条件：需要确认引擎进程是否存活或找出其 PID 时使用。
作用：-e 列出全部进程、-o pid,args 只输出 PID 与命令行；grep 过滤引擎路径，`grep -v grep` 排除 grep 自身。
`ps -eo pid,args | grep '/usr/lib/amass/amass' | grep -v grep | awk '{print $1}' | xargs -r kill -9`
条件：确认残留进程确实是本次 amass 引擎后再执行；不要在共享主机上误杀他人进程。
作用：awk 取 PID 列，xargs -r 传给 kill -9 强制结束；结束后用 `ss` 复核 199/4000/6060 是否消失。

## 预期输出与失败分支

- 包装脚本静默失败：非交互环境出现 `sudo: unable to read password: Input/output error`、`sudo: a password is required`，而整体 `rc=0` 且无结果 → 直接用 `/usr/lib/amass/amass`，把 stderr 另存。
- 被动枚举输出：web 界面进度条刷屏（stderr/终端），结果区末尾通常只有 `Session Scope` 与 `FQDN: <DOMAIN>`，说明没有发现子域（私有域/不存在域名常态）；`-demo` 同样只做范围回显。解析时过滤 `^\s*[0-9]+ / 1 \[` 这类进度行。
- 进度条污染输出 → `-nocolor` 并重定向 stderr。
- 枚举结束/超时后 `ss` 仍见 199/4000/6060 监听 → 引擎残留，按上面命令终止进程，再继续下一项扫描；报告中注明来源，避免误判为目标开放端口。
- 结果与 subfinder 差异大 → 交叉对照 [subfinder.md](subfinder.md) 与 [资产发现组合.md](资产发现组合.md) 的 DNS 校验；两者被动源不同。

## 对应检测观测

- 被动模式主要查询外部源，目标侧不可见；若使用 `-active`/`-brute` 会向 DNS/Web 发送大量请求，目标 DNS 日志可见。
- 扫描机残留端口（199/4000/6060）会被其后的 `ss`/`nmap` 扫出，表现为「非目标服务」，报告需注明来源为 amass。

## 来源与许可

- amass v5.x（OWASP Amass，Apache-2.0）；项目自行补写，MIT 许可。
- Kali Rolling 靶场实测（核对版本 v5.1.x）。
