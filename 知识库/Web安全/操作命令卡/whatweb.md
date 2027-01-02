# whatweb 站点指纹（R-WEB-13，含 R-KALI-036 补写）

- 服务：HTTP Web 站点（指纹识别） ｜ 端口：HTTP/HTTPS `<PORT>` ｜ 动作：识别站点技术栈、CMS、框架与响应头线索 ｜ 工具：`whatweb` ｜ 适用系统与版本：whatweb 0.6.4（Kali 包 0.6.4-1，脚本与手册核对） ｜ 前提：目标 HTTP 可访问；仅在授权范围；`-a 3`/`-a 4` 与批量目标会放大请求量，先确认范围 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<OUTFILE>`、`<TARGET_URL>`、`<URL_LIST>` ｜ 证据状态：靶场实测（既有卡）/文档核对（R-KALI-036 补写；原 R-WEB-13 段落保留原靶场实测）

## 基本扫描

`whatweb http://<TARGET_IP>:<PORT>/`
条件：需要以默认被动级别快速识别首页技术栈时使用。
作用：默认第一级（passive）请求首页并匹配指纹，着色输出便于人读。

命中行形如 `http://<TARGET_IP>:<PORT>/ [200 OK] HTTPServer[...], IP[...], MetaGenerator[...], Title[...], UncommonHeaders[...], X-Powered-By[...]`。

判读：`HTTPServer[...]` 可能同时列出两个服务器名（如 `Werkzeug/3.1.x Python/3.x` 与 `nginx/1.24.0`），`X-Powered-By`、`UncommonHeaders`、`MetaGenerator` 来自应用自身响应头与 HTML `meta`；结论只写「响应声明了 nginx 1.24.0」，不要写成「确认使用 nginx 1.24.0」。

## JSON 输出

`whatweb -q --log-json=<OUTFILE> http://<TARGET_IP>:<PORT>/`
条件：需要把识别结果保存为结构化 JSON 便于汇总时使用。
作用：-q 只输出结果（不打印日志），--log-json 写 JSON 到文件；另有 `--log-brief` 写简短文本。

生成的文件为 `plugins` 对象，其中 `HTTPServer.string` 为数组，会同时保留多条 `Server` 值。

## 激进级别与误报

`whatweb -a 3 --no-errors http://<TARGET_IP>:<PORT>/`
条件：授权范围内需要更主动探测时使用；激进级别会额外请求常见路径，提高被发现概率。
作用：-a 3 进入 aggressive 模式，--no-errors 关闭错误信息，-U 可指定 User-Agent。

激进级别也会把默认页或通用字符串误判成 CMS；高风险场景先用默认级别。

## 预期输出与失败分支

- `[500]` 或空结果：请求被拦或返回非 HTTP 响应；用 [curl基础.md](curl基础.md) 看原始响应。
- `HTTPServer` 同时出现两种服务器：按 [手工指纹.md](手工指纹.md) 检查响应头重复与代理层行为。

## 对应检测观测

- 单次请求即可完成默认指纹识别，告警价值低；`-a 3` 会触发短时间多路径请求。

## 详细匹配与批量输出（R-KALI-036 补写）

`whatweb -v -a 3 --no-errors --log-json=<OUTFILE> <TARGET_URL>`
条件：需要对单个授权目标做详细指纹，并同时保留 JSON 结果时使用。
作用：`-v` 让输出带插件描述（叠加两次进入调试），`-a 3` 进 aggressive（level 1 插件命中后追加请求），`--no-errors` 抑制错误信息，`--log-json=FILE` 写 JSON。
`whatweb -i <URL_LIST> --log-brief=<OUTFILE> -q`
条件：有一份目标清单、只想落盘一行一站的简报时使用。
作用：`-i` 从文件读取目标，`--log-brief=FILE` 写单行摘要，`-q` 抑制标准输出的简报，便于批量跑完再 grep。
`whatweb -i /dev/stdin --log-json=<OUTFILE> -q`
条件：目标来自管道（例如上游子域枚举结果）时使用。
作用：`-i /dev/stdin` 直接把标准输入当目标清单，逐行读 host/URL，`--log-json` 汇总为结构化文件。
`whatweb -a 4 -t 4 --no-errors <TARGET_URL>`
条件：授权范围内需要重型匹配、且愿意承担每目标大量请求时使用。
作用：`-a 4` 为 Heavy，尝试所有插件的 URL；`-t 4` 限制并发线程，避免把目标或出口打满。
`whatweb -I=wordpress`
条件：执行前想离线查看某类插件及其匹配线索时使用。
作用：`-I`/`--info-plugins` 按关键字列出插件详情后退出，不发目标请求，适合确认 `-p` 选哪个插件。

## 参数核对与勘误（R-KALI-036）

- `-a` 只接受 1、3、4：源码对其它值直接抛 `Agression level must be 1,3, or 4. ... is invalid.`（原文拼写为 Agression）。默认 1 为 Stealthy，3 为 Aggressive，4 为 Heavy；写 `-a 2` 会报错退出，不会「介于中间」。
- `-v`/`--verbose` 是计数开关：一次输出插件描述，两次进入调试；`--version` 才是版本信息，别混用。
- `-i`/`--input-file` 读目标清单，支持 `/dev/stdin`；每行一个 host/URL，不要带引号或逗号。目标也可以是 CIDR、`x.x.x-x` 或 `x.x.x.x-x.x.x.x` 范围。
- 日志参数必须用等号：`--log-json=FILE`、`--log-brief=FILE`、`--log-verbose=FILE`；写成空格分隔时，文件名会被当成目标 URL，日志不会生成。
- `--no-errors` 只抑制错误信息，不影响命中输出；`-q` 只抑制标准输出的简报；`-t` 是线程数，`-U` 换 UA，`-H` 加头，`--proxy` 走代理。
- 输出结构：JSON 顶层为 `plugins` 对象，`HTTPServer.string` 是数组，会保留多条 `Server` 值（原卡已述）；brief 输出是每目标一行，适合按主机名或状态码 grep。

## 补写失败分支与检测观测（R-KALI-036）

- `-a 2` 或其它非 1/3/4 值：启动即报 `Agression level must be 1,3, or 4` 并退出；脚本里不要按「1 到 4」线性取值。
- `-i` 清单不存在、为空或含空行：报错或无目标退出；批量前先 `wc -l` 与 `head` 核对格式。
- 只写 `--log-json` 再空一格跟文件名（漏等号）：文件名会被当作目标，输出仍是终端简报、文件不存在；正确形式是 `--log-json=<OUTFILE>`。
- 批量 + `-a 4`：请求量按目标数×插件 URL 放大，容易触发 WAF 或出口限速；先小样本、加 `-t` 限并发。
- 检测观测：默认 UA 为 `WhatWeb/0.6.4`，`-a 3`/`-a 4` 在访问日志里表现为同一来源短时间请求多条常见路径（`/readme.html`、`/wp-login.php` 等）；批量模式则是多主机、同一时间窗内的相似请求序列，可与扫描器出口 IP 关联。

## 来源与许可

- 项目自行补写，MIT 许可；命令在 whatweb 0.6.4（Kali Rolling 2026.3）与授权靶场核对；whatweb 为 GPL-3.0 许可。
- 补写来源（R-KALI-036）：Kali `whatweb` `0.6.4-1`（`pool/main/w/whatweb/whatweb_0.6.4-1_all.deb`，SHA-256 `1f189a399aad39adce8b249b7aae4df1539ef1e34c166b311414b6d9e19527d1`；核对包内 `whatweb` 脚本与 `whatweb.1`）；取得 2026-12-30 UTC；仅静态核对，未运行 whatweb、未向任何目标发包；whatweb 为 GPL-3.0，项目补写部分采用 MIT。
