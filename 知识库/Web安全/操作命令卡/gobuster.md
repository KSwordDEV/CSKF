# gobuster（R-WEB-09，含 R-KALI-032 补写）

- 服务：HTTP Web 站点、DNS、S3/GCS 桶（目录、虚拟主机、子域与桶枚举） ｜ 端口：HTTP `<PORT>` ｜ 动作：dir 目录与扩展名枚举、vhost 虚拟主机枚举 ｜ 工具：`gobuster` ｜ 适用系统与版本：gobuster 3.8.2（Kali 包 3.8.2-1，man 与 CLI 源码核对） ｜ 前提：目标 HTTP/DNS 可访问；准备字典 `<WORDLIST>`；s3/gcs 仅枚举自有或书面授权的桶 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<WORDLIST>`、`<DOMAIN>`、`<OUTFILE>`、`<PATH>` ｜ 证据状态：靶场实测（既有卡）/文档核对（R-KALI-032 补写；原 R-WEB-09 段落保留原靶场实测）

## dir 模式

`gobuster dir -u http://<TARGET_IP>:<PORT> -w <WORDLIST> -t 5 -q`
条件：需要枚举目录/文件路径并查看状态码与响应大小时使用。
作用：dir 子命令做目录枚举，-u 目标地址，-w 字典，-t 5 限制并发，-q 静默横幅只留结果。

命中行形如 `admin                (Status: 401) [Size: 13]`、`redirect             (Status: 302) [Size: 189] [--> /]`。

判读：`[Size: ...]` 是响应体字节数，用来识别统一错误页；405 不是「不存在」——GET 不允许但路径存在，换 POST 才可用；302 显示跳转目标 `--> /`；401 表示路径存在但需认证。

## 扩展名与排除码

`gobuster dir -u http://<TARGET_IP>:<PORT> -w <WORDLIST> -x php,html,txt -b 404 -t 5 --no-progress -o <OUTFILE>`
条件：需要追加常见扩展名、排除指定状态码并保存结果时使用。
作用：-x 追加后缀，-b 排除的状态码，-t 5 限制并发，--no-progress 关闭进度条，-o 写结果文件。

## vhost 模式

`gobuster vhost -u http://<TARGET_IP>:<PORT> -w <WORDLIST> --domain <DOMAIN> -t 5`
条件：目标可能在同一 IP 下以 Host 头区分多个站点时使用。
作用：vhost 子命令枚举虚拟主机，-u 指向 IP，字典词替换 Host，--domain 拼域名后缀，-t 5 限制并发。

## 预期输出与失败分支

- `Error: the server returns a status code that matches the provided options for non existing urls`：服务端对不存在路径返回 200，加 `-b 200` 或用随机路径校准。
- 任意子命令报 `No help topic for 'version'`：该版本不支持 `version` 子命令，版本以 `gobuster --help` 或包管理器为准。
- `[Error] Unable to connect to the target: ...`：目标端口不可达。

## 对应检测观测

- 与 ffuf 相同：短时间大量不存在路径请求；`<WORDLIST>` 中原词按字典顺序出现在访问日志中。

## dns/fuzz/s3/gcs 模式（R-KALI-032 补写）

`gobuster dns --domain <DOMAIN> -w <WORDLIST> -t 10`
条件：需要对授权域名做子域枚举时使用。
作用：dns 模式的域名参数是 `--domain`/`-do`，`-w` 为子域字典，`-t 10` 并发；结果按解析到的 IP 打印。
`gobuster dns -do <DOMAIN> -c -w <WORDLIST> -t 10`
条件：需要同时记录 CNAME、判断是否 CDN/托管时使用。
作用：`-c`/`--check-cname` 额外查询 CNAME；遇到通配符解析默认中止，确认范围后可加 `-wc` 强制继续。
`gobuster fuzz -u http://<TARGET_IP>:<PORT>/<PATH>?FUZZ=test -w <WORDLIST> -b 404 -t 5`
条件：需要把字典打到 URL、Header 或 body 的任意 FUZZ 位置时使用。
作用：fuzz 模式要求 `-u` 且必须含 `FUZZ` 关键字，`-b 404` 排除状态码，`-xl` 可按长度排除；它没有 `-x` 扩展名参数（那是 dir 专属）。
`gobuster s3 -w <WORDLIST> -m 5 -t 5`
条件：需要枚举自有/授权 S3 桶名并列出前几个对象时使用。
作用：s3 模式不需要 `-u`，`-w` 为桶名字典，`-m 5` 每个命中桶最多列 5 个文件，`-s` 控制是否显示文件列表。
`gobuster gcs -w <WORDLIST> -m 5 -t 5`
条件：需要枚举自有/授权 Google Cloud Storage 桶时使用。
作用：gcs 与 s3 参数一致，请求发往云存储端点；只对授权桶执行，避免触发对方日志与配额。

## 参数核对与勘误（R-KALI-032）

- dns 的域名不是 `-d`：`-d` 是全局 `--delay`（时长），传域名会解析失败；正确写法是 `--domain` 或 `-do`（源码 `Name: "domain", Aliases: ["do"]`，man 示例也是 `-do example.com`）。任务候选的 `-d <DOMAIN>` 已改正。
- fuzz 没有 `-x`：`-x`/`--extensions` 只定义在 dir 模式（`File extension(s) to search for`）。fuzz 可用的过滤是 `-b`（排除状态码）、`-xl`（排除长度）、`-B`（请求体）；候选里的 `-x php,html` 在 fuzz 下会报未定义参数。
- fuzz 必须含 `FUZZ`：源码在启动时检查，缺关键字直接返回 `please provide the FUZZ keyword`；`-u` 是必填项。
- s3/gcs 没有 `-u`：两个模式只接受全局参数、基础 HTTP 参数和 `-m`/`-s`；`-w` 是必填字典（全局 `wordlist`，`Required: true`）。
- 全局参数：`-t` 并发（默认 10）、`-o` 输出文件、`-q` 静默横幅、`-np` 关进度、`-ne` 关错误、`-w -` 从标准输入读字典。
- dns 通配符：默认检测到 wildcard 会中止，`-wc` 表示强制继续；先确认域名是否泛解析，否则结果不可信。

## 补写失败分支与检测观测（R-KALI-032）

- `gobuster dns -d <DOMAIN>`：`-d` 按 duration 解析失败并报参数错误；改用 `-do`/`--domain`。
- `gobuster fuzz ... -x php,html`：flag 未定义，命令直接退出；fuzz 用 `-b`/`-xl` 过滤，扩展名枚举回到 dir 模式。
- fuzz 的 `-u` 不含 `FUZZ`：报 `please provide the FUZZ keyword`；先检查 URL/头/body 里是否保留关键字。
- dns 命中大量同一 IP：可能是通配符解析；默认会中止，加 `-wc` 前先人工确认。
- s3/gcs 在共享网络执行：请求会到云厂商端点，可能被记录来源 IP 与桶名；只在授权桶上跑，控制 `-t` 与字典规模。
- 检测观测：dns 模式是高频 DNS 查询，解析侧可见同一来源的子域枚举；fuzz/dir 是 HTTP 高频 404；s3/gcs 访问日志出现在云侧而非目标主机，需用云审计（CloudTrail/Cloud Audit Logs）关联调用方身份。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 gobuster `--help` 与 Kali Rolling 2026.3 授权靶场核对；gobuster 为 Apache-2.0 许可。
- 补写来源（R-KALI-032）：Kali `gobuster` `3.8.2-1`（`pool/main/g/gobuster/gobuster_3.8.2-1_amd64.deb`，SHA-256 `1f30d0bca0ddb169da1fa077b654752ade202fcc6dca1740f42eb5e35ac13630`）；核对包内 `gobuster.1` 与上游 `v3.8.2` 的 `cli/dns/dns.go`、`cli/fuzz/fuzz.go`、`cli/s3/s3.go`、`cli/gcs/gcs.go`、`cli/dir/dir.go`、`cli/options.go`；取得 2026-12-30 UTC；仅静态核对，未运行 gobuster、未向任何目标或云端点发包；gobuster 为 Apache-2.0，项目补写部分采用 MIT。
