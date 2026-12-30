# nikto 扫描与解读（R-WEB-18，含 R-KALI-029 补写）

- 服务：HTTP/HTTPS Web 服务（配置、敏感文件与注入类检查扫描） ｜ 端口：HTTP/HTTPS `<PORT>` ｜ 动作：扫描服务器配置、版本线索、允许方法、缺失安全头与备份文件候选，按 Tuning 类别与端口定向执行 ｜ 工具：`nikto`、`curl` ｜ 适用系统与版本：nikto 2.6.1（Kali 包 1:2.6.1-0kali1，man 与插件源码核对） ｜ 前提：目标 HTTP/HTTPS 可访问；nikto 请求量大，仅在授权范围执行；`-Tuning`、`-port` 只在明确测试范围时使用 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<TARGET_HOST>`、`<TARGET_URL>`、`<OUTFILE>`、`<UA>` ｜ 证据状态：靶场实测（既有卡）/文档核对（R-KALI-029 补写；原 R-WEB-18 段落保留原靶场实测）

## 基本扫描

`nikto -h http://<TARGET_IP>:<PORT> -maxtime 60 </dev/null`
条件：需要对目标做一次 Web 配置扫描、且为非交互执行时使用。
作用：-h 指定目标，-maxtime 限制扫描总时长，`</dev/null` 关闭 stdin 避免结尾交互提问。

## 输出条目判读

- `- Nikto v2.6.x` 为版本横幅；之后每条命中为 `+ [编号] 路径: 描述`。
- `000287`：应用暴露 `X-Powered-By` 等头，`info` 级线索。
- `999100`：非常见自定义头，可能暴露版本；与 [手工指纹.md](手工指纹.md) 的响应头核对相呼应。
- `999990`：OPTIONS 允许的方法清单，可交叉验证 [HTTP方法枚举.md](HTTP方法枚举.md)。
- `013587`：缺失推荐安全头，属于加固项，不等于漏洞。
- `740001`：备份/证书类文件候选（带 Confidence 百分比），需用 `curl -sS -i` 实际请求确认内容。
- `No CGI Directories found ... CGI tests skipped`：默认未启用 `-C all`，不构成缺口说明。

## 预期输出与失败分支

- 非交互环境：结尾可能出现 `Would you like to submit this information to CIRT.net for a Nikto update (y/n)?`，需 `</dev/null` 或 `-nocheck`/离线选项（以 `nikto -help` 为准），否则会等待输入。
- `+ ERROR: Unable to connect to ...`：端口不可达或服务拒绝。
- 大量 `+ /: This entry should be checked manually`：扫描可能被 WAF 拦截或响应一致，改用较小速率或自定义 User-Agent（`-useragent`）。
- 备份文件命中：立即用 `curl -sS -i` 查看内容并记录大小与哈希，确认是否敏感。

## 对应检测观测

- 请求序列包含 nikto 数据库特征的固定路径；HTTP 访问日志可观察到 `Nikto` UA 或高频 404。
- 与 [Suricata流量检测](../../检测响应/Suricata流量检测/README.md) 的扫描类规则对照。

## 端口、TLS 与 Tuning 定向扫描（R-KALI-029 补写）

`nikto -h <TARGET_HOST> -port <PORT> -ssl -Tuning 1,2,3 -maxtime 60 -output <OUTFILE> -Format json </dev/null`
条件：HTTPS 端口已知，只想跑「interesting file、配置默认文件、信息泄露」三类测试并写 JSON 时使用。
作用：`-port` 指定扫描端口（不是 `-p`）；`-ssl` 让该端口直接走 TLS，省掉先发 HTTP 等超时；`-Tuning` 一旦指定就只跑列出的类别；`-output` 写文件，`-Format` 覆盖按扩展名推断的格式。
`nikto -h <TARGET_URL> -C all -useragent <UA> -maxtime 120 -nocheck </dev/null`
条件：需要按 URL 扫全部 CGI 目录、指定 User-Agent，并跳过启动时的版本检查时使用。
作用：`-C` 是 `-Cgidirs` 的缩写，`all` 使用数据库里的完整 CGI 目录表；`-useragent` 覆盖 UA 数据库；`-nocheck` 跳过更新检查（成功检查会缓存 6 小时），适合离线与可复现执行。
`nikto -h <TARGET_HOST> -port <PORT> -Tuning x 6 -maxtime 90 -output <OUTFILE> </dev/null`
条件：想保留默认测试全集、只排除会造成压力的 DoS 类时使用。
作用：`x` 反转 Tuning 语义，`x 6` 表示排除 6（Denial of Service），其余类别全部保留；输出格式仍由 `-output` 扩展名决定。
`nikto -h <TARGET_HOST> -port <PORT> -Tuning 9 -maxtime 120 -nointeractive </dev/null`
条件：只想跑 SQL 注入类检查，且不允许任何交互提问时使用。
作用：`9` 对应 SQL Injection；`-nointeractive` 关闭交互，配合 `</dev/null` 防止结尾提问挂住脚本。
`nikto -h <TARGET_HOST> -list-plugins`
条件：执行前想离线确认测试由哪些插件提供时使用。
作用：列出插件后退出，不发扫描请求；可与 `-Plugins` 选择具体插件对照。

## 参数核对与勘误（R-KALI-029）

- `-p` 与 `-o` 不是有效短选项：插件 `nikto_core.plugin` 的选项表只有 `port=s` 与 `output=s`，而 `Getopt::Long` 开了 `auto_abbrev`；`-p` 会同时匹配 `Pause`、`Plugins`、`Platform`、`port` 而报 ambiguous，`-o` 同时匹配 `Option` 与 `output`。解析失败后端口/输出不会生效（端口退回默认 80/443，结果只打到终端）。任务候选里的 `-p <PORT>`、`-o <OUTFILE>` 已按此改为 `-port`、`-output`。
- `-Tuning` 逐字符解析：`0` File Upload、`1` Interesting File/Seen in logs、`2` Misconfiguration/Default File、`3` Information Disclosure、`4` Injection (XSS/Script/HTML)、`5` Remote File Retrieval - Inside Web Root、`6` Denial of Service、`7` Remote File Retrieval - Server Wide、`8` Command Execution/Remote Shell、`9` SQL Injection、`a` Authentication Bypass、`b` Software Identification、`c` Remote Source Inclusion、`d` WebService、`e` Administrative Console、`x` 反转。写错字符不会报错，只是匹配不到任何测试，可能跑成空扫描。
- `-C`/`-Cgidirs` 语义：值为 `none` 时清空 CGI 目录，`all` 或省略时用 `db_variables` 里的完整 `@CGIDIRS` 列表，也可以给空格分隔的自定义目录。原卡「默认未启用 `-C all`」应改为「默认就使用完整 CGI 目录表」；只有 `-C none` 或禁用 CGI 插件时才会出现 `CGI tests skipped`。
- 端口来源二选一：`-h host:port`（或 `-h http://host:port`）里的端口优先，`-port` 只对没写端口的 host 生效；`-ssl` 只影响通过 `-port`/默认端口建立的连接，不改变 URL 里的 scheme。
- `-maxtime` 必须是可解析的时间串（如 `3600s`、`60m`、`1h`），非法值直接输出 `+ ERROR: Invalid maxtime value, must be a valid time` 并以 1 退出；限制按每台主机计算，不是整个进程。
- `-output` 的格式由扩展名推断，`-Format` 可覆盖；支持 `csv`、`json`、`htm`、`sql`、`sqld`、`txt`、`xml`，多个格式用逗号分隔。`sqld` 需要 `nikto.conf` 里的数据库配置与 `NIKTO_DB_*` 环境变量。
- 更新检查：默认启动时检查版本（成功缓存 6 小时），`-nocheck` 完全跳过；`-ask auto|yes|no` 只控制是否询问提交扫描信息，不是离线开关。原卡把 `</dev/null` 当作防提问手段可行，但更稳的是 `-nocheck` 加 `-nointeractive`。
- 缺 host 时打印 `+ ERROR: No host (-host) specified` 并走 usage 退出；`-host` 与 `-url` 同时给会报 `Cannot use -url and -host at the same time` 退出 1；`set_scan_items()` 为空时也以 1 退出。

## 补写失败分支与检测观测（R-KALI-029）

- `-Tuning` 拼错或用了不存在的类别：没有报错，只是没有测试被选中，输出近似空扫描；先 `-list-plugins` 或对照上面的编号表核对。
- HTTPS 目标漏写 `-ssl`（且 URL 未带 `https://`）：先按 HTTP 发请求，等到超时才切换，扫描时间明显变长；用 `-h https://...` 或 `-ssl` 明确协议。
- 把 `-p`/`-o` 当短选项：Getopt 报 ambiguous 且参数不生效，表现为「端口没变、结果没落盘」；改用 `-port`/`-output`。
- 输出目录不可写或扩展名未知：`-output` 打不开文件或退回默认格式；先用 `-Format json` 明确格式并确认目录权限。
- 大量 404 与 `This entry should be checked manually`：可能被 WAF 拦截或站点统一返回 200；降低 `-Pause`、减小 `-Tuning` 范围或换 UA，再用 `curl -sS -i` 复核单条命中。
- 检测观测：请求路径带 nikto 数据库特征（`/cgi-bin/`、备份后缀、`/server-status` 等），默认 UA 含 `Nikto`；`-Tuning 6` 会产生 DoS 类探测流量，授权范围外不要使用。WAF/SIEM 可按 UA、路径字典命中率与 404 密度关联；`-ssl` 分支在流量上是直接 TLS 握手，没有先 HTTP 再升级的往返。

## 来源与许可

- 项目自行补写，MIT 许可；命令在 nikto 2.6.1（Kali Rolling 2026.3）与授权靶场核对；nikto 为 GPL-2.0/类似许可（以仓库为准）。
- 补写来源（R-KALI-029）：Kali `nikto` `1:2.6.1-0kali1`（`pool/non-free/n/nikto/nikto_2.6.1-0kali1_all.deb`，SHA-256 `209c10214fefd0bbf434dc5cec34aed6355f5aba319c343db8a20612751eed2b`），核对包内 `nikto.1`、`nikto.pl`、`plugins/nikto_core.plugin`（GetOptions 选项表、Tuning/maxtime/端口解析）与 `databases/db_variables`（`@CGIDIRS`）；取得 2026-12-30 UTC；仅静态核对，未运行 nikto、未向任何目标发包；nikto 上游为 GPL-3.0-only（包内 copyright 为 GPL-2+ 兼容写法，以包为准），项目补写部分采用 MIT。
