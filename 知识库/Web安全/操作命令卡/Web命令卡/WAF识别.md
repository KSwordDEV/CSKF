# WAF 识别与请求计数（R-WEB-15）

- 服务：HTTP/HTTPS 服务 ｜ 端口：`<PORT>` ｜ 动作：识别前置 WAF 指纹、全签名并列匹配、批量目标文件识别与 JSON/CSV 导出、观察探测请求次数 ｜ 工具：`wafw00f` ｜ 适用系统与版本：wafw00f 2.4.2（Kali Linux `2.4.2-1`，原卡实测与补写核对同版本） ｜ 前提：目标可访问且已获得授权；目标可能没有 WAF 或使用自定义 WAF；`wafw00f` 探测含 XSS/SQLi/LFI 等攻击特征请求，仅限授权靶场；URL 显式带 `http://` 或 `https://` ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<PATH>`、`<URL>`、`<URL_LIST>`、`<OUTFILE>`、`<HEADERS_FILE>` ｜ 证据状态：文档核对（R-KALI-035 补写；原 R-WEB-15 段落保留原靶场实测）

## 入口探测与路径探测

`wafw00f http://<TARGET_IP>:<PORT>/`
条件：需要判断常规入口是否由已知 WAF 前置时使用。
作用：执行通用探测并匹配 WAF 指纹，同时输出探测请求次数；无 WAF 的本地 Flask 服务返回 `No WAF detected by the generic detection`，请求数 7。
`wafw00f http://<TARGET_IP>:<PORT>/<PATH>`
条件：需要针对特定路径、带特定响应头的端点识别 WAF 时使用。
作用：对指定 URL 发送探测请求并比对已知 WAF 签名；带模拟 Cloudflare 响应头的端点返回 `behind Cloudflare (Cloudflare Inc.) WAF`，请求数 2。

## 预期输出与失败分支

- 未匹配到已知指纹时输出 `Generic Detection results:`、`No WAF detected by the generic detection` 与 `Number of requests: <n>`；这只表示通用检测未命中，不代表目标一定没有 WAF。
- 匹配时输出 `The site <URL> is behind <产品名> (<厂商>) WAF.` 与请求次数；本地实验中通过模拟的 `Server: cloudflare`、`CF-RAY` 等响应头触发 Cloudflare 指纹，说明响应头可被伪造或由 CDN 注入。
- 部分 WAF 会对探测请求返回 403、429 或连接重置；若基线请求即被拦截，应降低请求频率并结合正常业务请求复测。
- 目标不可达或端口关闭时可能出现连接错误/超时，需先用 curl 验证基础连通性；HTTPS 证书问题时按 [curl代理与TLS.md](curl代理与TLS.md) 处理。

## 对应检测观测

- WAF 日志与源站访问日志中的探测请求突发（如入口短时间多次异常路径/异常头请求）、wafw00f 的特征请求序列和默认 User-Agent。
- 若目标为 CDN/WAF 代理，源站访问日志可能只看到 WAF 回源请求；需结合 CDN 边缘日志、响应头 `CF-RAY`/`Server` 与请求计数综合判断。
- 同一来源对多个路径重复调用 wafw00f 或随后进行目录/参数枚举，可与 [WAF与CRS](../../WAF与CRS/README.md) 的防护规则命中关联。

## wafw00f 全签名、批量输入与导出补写（R-KALI-035）

`wafw00f -a http://<TARGET_IP>:<PORT>/`
条件：授权靶场目标可能同时叠加多个产品特征（例如 CDN 加 WAF 双指纹），需要列出所有匹配到的已知签名而不止于第一个命中项时使用。
作用：`-a`/`--findall`（`action='store_true'`）把 `identwaf(findall=True)` 里的“首个命中即 break”改为继续跑完整个检查列表（`wafdetectionsprio` 优先项先查，剩余插件名来自 `set` 差集补在后面，非优先项顺序跨进程可能不稳定）。更要注意的是源码第 508 行 `if (options.findall) or len(waf) == 0:`——**开了 `-a` 即使已命中具体 WAF 产品也仍会再跑通用检测 `genericdetect()`**，若通用逻辑也判为有安全防护会额外追加一条 `Generic` 结果。因此用 `-a` 导出 JSON/CSV 时同一个目标 URL 可能对应多条记录（多个产品各一条，外加可能的 Generic 一条），做统计时按 `url` 分组去重，不要把记录条数当目标站点数。命令行输出里多命中名称用 ` and/or ` 连接在一行 `The site ... is behind ... WAF.` 中；若签名阶段的首个综合攻击请求 `centralAttack` 就被连接层阻断（`RequestBlocked`），`identwaf` 直接返回空列表并继续进入通用检测分支。
`wafw00f -i <URL_LIST> --no-colors -o <OUTFILE>`
条件：有多个授权目标 URL 需要批量识别时使用；`<URL_LIST>` 为本地输入文件，`<OUTFILE>` 以 `.json` 结尾导出 JSON、以 `.csv` 结尾导出 CSV、其他扩展名导出纯文本结果表。本单元用来替代清单候选中的错误写法 `wafw00f -l <URL_LIST> -o <OUTFILE>`。
作用：**候选里的 `-l` 是 `--list`（`action='store_true'` 布尔开关），含义是列出 wafw00f 支持检测的全部 WAF 名称/厂商表，根本不接收文件名参数**。源码在 `options.list` 为真时打印完 WAF 列表后立即 `sys.exit(0)`（第 409–425 行）——写 `wafw00f -l <URL_LIST> -o <OUTFILE>` 时 `<URL_LIST>` 只会落进位置参数 `args` 被无视，**不会发送任何探测、也不会创建 `<OUTFILE>`，退出码却是 0**，极易误判为批量跑完。正确的输入文件选项是 `-i`/`--input-file`，按文件名后缀分派：`.endswith('.json')` 按 JSON 解析列表并取每项的 `item['url']`（JSON 语法错打 critical 日志后 `sys.exit(1)`，缺 `url` 键抛未捕获 `KeyError` 退出码 1）；`.endswith('.csv')` 用 `csv.DictReader` 取 `'url'` 列（缺 `url` 列同样 `KeyError`）；其他任意后缀（如 `.txt`）直接 `splitlines()` 作为目标行——**不做 strip、不过滤空行、也不忽略 `#` 注释行**，空白或带前导空格的行会被当成目标去补 `https://` 前缀试连浪费时间。文件不存在（`FileNotFoundError`）打错误日志并 `sys.exit(1)`；`-i` 与位置 URL 同给时以文件列表为准、位置参数被忽略。`--no-colors` 关闭终端 ANSI 颜色序列（Windows 平台源码自动禁用颜色，管道/重定向存档建议都加上它）。`<OUTFILE>` 用 `'w'` 模式写入，已有同名文件直接覆盖。
`wafw00f -i <URL_LIST> -o - -f json --no-colors`
条件：需要把批量结果以干净 JSON 直接打印到标准输出供 `jq` 等管道解析、不想要 ASCII 横幅与进度提示混进 JSON 时使用；`<URL_LIST>` 格式要求同上一单元。
作用：`-o`/`--output` 的说明原文即 `For stdout, specify - as filename`（用文件名 `-` 表示输出到标准输出）。源码一发现 `options.output == '-'` 就在开头调用 `disableStdOut()` 把 `sys.stdout` 设为 `None`（第 398–399 行），因此启动时的 `print(randomArt())` 彩色 ASCII 图以及后续 `Checking ...`、命中提示、`Number of requests` 等全部 `print` 都被静默掉；扫描结束后调 `enableStdOut()` 恢复真实标准输出，再按 `-f`/`--format` 分支写 JSON（`json.dump(results, sys.stdout, indent=2, sort_keys=True)`）、CSV（带表头）或纯文本对齐行。所以 `-o - -f json` 是干净的 stdout JSON 组合。对比写文件 `-o <OUTFILE>` 时的分支优先级：`.json` 与 `.csv` 后缀分支写在前面、**优先于 `-f`**（例如 `-o out.json -f csv` 最终仍写 JSON；`-f` 只在输出 `-` 或非 `.json`/`.csv` 文件名的 `else` 分支里生效），且 `-f` 没有 `choices` 校验——除 `'json'`、`'csv'` 外的值一律走 text 文本分支（不支持 xml/html 格式）。导出的每条结果记录固定含 `url`、`detected`（布尔）、`trigger_url`、`firewall`、`manufacturer` 五个字段：命名产品命中时 `detected` 为 `true`；Generic 记录 `firewall` 为 `Generic`、`manufacturer` 为 `Unknown`；未检出记录 `detected` 为 `false`、`firewall` 与 `manufacturer` 均为字符串 `None`（`trigger_url` 为 JSON `null`）。
`wafw00f -r -T 10 -a http://<TARGET_IP>:<PORT>/<PATH>`
条件：需要针对指定路径 `<PATH>` 识别 WAF、目标存在 3xx 跳转时希望停留在当前路径响应上读指纹（避免跟随跳转到统一登录页后丢失 WAF 特征）并将单次请求超时放宽到 10 秒时使用；URL 必须显式写 `http://` 或 `https://` 前缀。
作用：`-r` 的全名是 **`--noredirect`**（`action='store_false'` 作用在默认 `True` 的 `followredirect` 上）——**`-r` 不是开启跟随重定向，恰恰是禁止跟随 3xx 重定向**（默认行为才是跟随，代码通过 `allow_redirects=self.allowredir` 传给 requests）。目标规范化代码（第 471–473 行）是 `if not target.startswith('http'): target = 'https://' + target`：**省略 scheme 时自动补 `https://` 而不是 `http://`**（日志里虽有 fixing 提示但前缀写死为 https），裸写 `<TARGET_IP>:<PORT>/<PATH>` 访问纯 HTTP 服务会因 TLS 握手失败被当成站点不在线跳过；`startswith('http')` 区分大小写，大写 `HTTP://` 也会被错误补前缀。另外 `WAFW00F` 实例构造时只把 `urllib.parse.urlparse(target).path` 传给 `path`（`pret.query` 未拼入），目标 URL 自带的 query 参数不会保留在 `self.path` 里。`-T`/`--timeout` 用 `type=int` 只收整数秒（默认 7，写小数如 `2.5` 会被 optparse 报非法值退出码 2）；引擎读取响应体时还限制最多读 `MAX_RESPONSE_SIZE`（100 KB）或累计读取时间超过 `timeout` 即截断（`evillib.py` 62–76 行），防止流式大响应挂死进程。
`wafw00f -t "Cloudflare (Cloudflare Inc.)" --no-colors http://<TARGET_IP>:<PORT>/`
条件：只需针对某一个指定产品签名做单项核对（此处示例为源码中 Cloudflare 插件的真实 `NAME`：`Cloudflare (Cloudflare Inc.)`）而不跑完整列表与通用检测时使用；产品名必须与插件 `NAME` 完全一致（含括号与厂商名，空格也须匹配），故用双引号包住。
作用：`-t`/`--test` 判断 `options.test in attacker.wafdetections` 后直接调用该插件函数：命中打印 `The site ... is behind ... WAF.`，未命中打印 `[-] WAF ... was not detected on ...`，名字不在字典里打印 `WAF ... was not found in our list` 并提示用 `--list` 查看可用名称（`-t` 名称比较精确区分大小写与括号，`-l` 列表输出的是按优先列表整理的名称）。**源码 `-t` 分支有两个容易忽略的行为限制**：① 它的处理写在 `for target in targets:` 循环内部，末尾直接执行 `return`（第 492–501 行）——所以即使通过位置参数或 `-i` 给了多个目标，**`-t` 只测第一个目标就退出**，其余目标全部不测；② 这个提前 `return` 发生在 `options.output` 导出代码块之前，因此**`-t` 模式不会写出任何 `-o` 输出文件**，需要留档请重定向 stdout。此外 `-t` 仍会在构造 `WAFW00F` 实例时先发一次 `normalRequest` 基线请求（`self.rq`），然后只调用那一个产品插件函数，不执行 `identwaf` 其余插件也不跑 `genericdetect`。
`wafw00f --no-colors -H <HEADERS_FILE> http://<TARGET_IP>:<PORT>/`
条件：被测授权页面要求带 Cookie、Authorization 或特定自定义头才返回业务页面（而非默认 401/302 登录跳转）时使用；`<HEADERS_FILE>` 是本地 UTF-8 文本文件，每行一条 `Header名: 值`。
作用：`-H`/`--headers` 接收的是**头文件路径，不是一条头字符串**（与 curl 的 `-H 'Key: Value'` 用法不同，别把字符串直接跟在 `-H` 后）。源码 `getheaders` 先检查 `os.path.exists`：文件不存在打 `Headers file ... does not exist!` 并返回 None，主流程随之调 `parser.error(...)` 退出码 2。解析时按 `line.split(':', 2)` 切分并**只保留长度为 2 的行**（第 357–360 行）——这意味着如果值里还含有第二个冒号（例如某些带冒号分隔的时间或令牌格式），`split(':', 2)` 会产生 3 段，导致该行因 `len(_t) != 2` **被静默丢弃**；键和值会去掉首尾空白后写入字典（同名键后写覆盖先写）。更关键的是头合并行为：当传入非空 `extraheaders` 时，引擎 `evillib.py` 第 49–52 行执行 `self.headers = head` 直接**整体替换**默认头字典 `def_headers`，不再保留内置的 Firefox 130 `User-Agent`、`Accept`、`Sec-Fetch-*` 等——requests 库自身仍会在会话层补上它的默认 `User-Agent`（python-requests 版本串），所以自定义头文件里请把要用的 `User-Agent` 等也一并写全。若需经代理访问目标改用 `-p`/`--proxy`（内部同时赋给 `proxies['http']` 与 `proxies['https']`）。

## wafw00f 补写失败分支与判读边界（R-KALI-035）

- **退出码与失败分支速查（按 `main.py` 静态核对）**：`0` 表示进程正常结束——**包括没有检出任何 WAF（`No WAF detected` / JSON `detected: false`）、`-l` 列完支持列表、`-V` 打印版本以及 `-t` 跑完第一个目标**，所以不能用退出码 0 当“识别到 WAF”。`2` 来自 optparse 的 `parser.error`（位置目标与 `-i` 都没给时报 `No test target specified.`、`-T` 不是整数、`-H` 头文件不存在、未知选项等）或 optparse 自身参数错误。`1` 来自显式 `sys.exit(1)`（`-i` 文件找不到、`.json` 输入 JSON 解析失败）或未捕获异常（`.json`/`.csv` 输入缺 `url` 键的 `KeyError`、`results` 为空时文本表格输出触发的 `IndexError`）。全部目标不可达时，主循环里 `if attacker.rq is None` 只打 `Site ... appears to be down` 错误并 `continue`，不向 `results` 添加记录——若所有目标都 down 且导出走了纯文本表格分支（例如 `-o out.txt` 或 `-o -` 不加 `-f json`），`getTextResults([])` 在第 333 行访问 `rows[0]` 会抛 `IndexError: list index out of range`；而 JSON 分支则正常写出空数组 `[]`。
- **请求计数 `Number of requests` 的真实口径与 TLS**：引擎 `requestnumber` 初值为 0，只有在 `requests.get` 成功拿到响应并读完片段后才 `+= 1`（`evillib.py` 81 行），发生超时、连接重置或 SSL 异常进入 `except requests.exceptions.RequestException` 时打印 `Something went wrong ...`（error 级别，默认打印到 stderr）并返回 None、**不计入 `requestnumber`**。因此 `Number of requests` 是“拿到 HTTP 响应的请求数”，不完全等于发送尝试次数；无失败通用流程看到 `7` 与源码初始化先发一次 `normalRequest`、再按 `genericdetect` 分支发请求的路径一致。另外 TLS 校验是**硬编码关闭**的：`evillib.py` 第 61 行固定写死 `verify=False`，并在第 17 行全局 `disable_warnings` 屏蔽 `InsecureRequestWarning`——自签 HTTPS 靶场能直接连是工具默认行为，不代表证书可信，工具也不会就自签证书报错（需要核对证书链请按原卡链接用 `curl --cacert` 另行验证）。
- **TLS、代理与 URL 拼接源码细节**：2.4.2 的 `waftoolsengine.Request` 函数签名里虽然有 `path=None` 形参，但函数体第 60 行实际调用是 `requests.get(self.target, ..., params=params, ...)`，**`path` 形参没有被拼进请求 URL**——因此 `lfiAttack`（传 `path=self.path + '../../etc/passwd'`）等依赖路径拼接的分支在当前版本里仍对 `self.target` 发请求，带向量的区分主要靠 `params` 查询参数或请求头差异。这不是使用者的参数写错，而是该版本源码实现现状；抓包复盘或写检测规则时应以实际请求行（URL、query 参数、Header）为准。同时 `genericdetect` 测“无 User-Agent 响应”时会执行 `self.headers.pop('User-Agent')` 把实例上的 UA 永久删掉，若随后继续用同一实例发请求将处于无自定义 UA 状态（单次运行内后续影响取决于后续步骤是否再依赖该头字典）。
- **日志级别与 `-v` 的真实效果**：默认日志级别由 `calclogginglevel` 计算为 `40 - verbosity * 10`（最低到 0）：不带 `-v` 时为 40（ERROR），只打印 error/critical；**只加一个 `-v` 时级别是 30（WARNING），仍看不到 `log.info`（20）消息**（例如目标 URL 自动补 `https://` 的 fixing 提示、`Identified WAF:` 详情都在 info 级）；要看到 info 级过程日志必须加 **`-vv`**（级别 20），`-vvv`（级别 10）才看 debug（如具体请求头、响应头与内容片段，响应内容 debug 日志可能含大段 HTML，落盘前注意体积）。`--no-colors` 只去 ANSI 颜色码，不会关闭日志或 ASCII 横幅；要去横幅做机器消费就用 `-o - -f json`。
- **识别结论的攻防两面性**：原卡已指出 `Server`/`CF-RAY` 响应头可被模拟伪造，这里补充插件匹配方式——`matchHeader`/`matchContent` 用正则 `re.I` 匹配响应头或响应正文，`matchCookie` 匹配 `Set-Cookie`（引擎先把逗号+空格合并的多个 Set-Cookie 串拆段匹配），`matchStatus` 匹配状态码；任何业务页面正文里恰好出现某 WAF 拦截页特征词、或网关/CDN 原样透传/注入了相同头名，都可能误命中该插件签名，因此批量扫出的 `detected: true` 必须结合 `trigger_url` 与原始响应人工复核。通用检测 `genericdetect` 依次比较“去 UA 前后状态码差 → XSS 向量状态码差 → LFI 状态码差 → SQLi 状态码差 → Server 头差异”，任何业务自身的参数校验、随机 403/404 或限流策略产生状态码差异都可能被标为 generic WAF（`firewall: Generic`），在报告里要注明 generic 只是启发式推断而非具体厂商确认。所有带攻击特征字符串的探测请求（`xsstring`、`sqlistring`、`lfistring` 等）仅在获得书面授权的目标上使用。

## 来源与许可

- 项目自行补写，MIT 许可；命令在 wafw00f 2.4.2（Kali GNU/Linux Rolling，WSL2）的本地授权靶场实测，参数以 `wafw00f -h` 核对；wafw00f 为 BSD-3-Clause 许可（以仓库为准）。
- R-KALI-035 补写来源（取得 2026-12-29，静态核对未发探测请求）：Kali 源包 `wafw00f` `2.4.2-1`（<https://http.kali.org/kali/pool/main/w/wafw00f/>，`wafw00f_2.4.2-1.dsc` 核对 `wafw00f_2.4.2.orig.tar.gz` SHA-256 `23342ed451df7803df300305c7335b33b24b953a3b057acd9e5f40267114b4ef` 与 `wafw00f_2.4.2-1.debian.tar.xz` SHA-256 `35579c7466d2c6807a651a08abc519f13bc25e51cf7dc11edd73df97d7f92372` 均重算一致）上游快照源码（`EnableSecurity-wafw00f-e81d387`）：`wafw00f/main.py`（optparse 参数表、`WAFW00F` 攻击向量方法、`genericdetect`、`identwaf`、`buildResultRecord`、`getTextResults`、`getheaders`、`main` 输入/输出/退出分支）、`wafw00f/lib/evillib.py`（`def_headers`、`verify=False` 与关闭告警、`Request` URL/计数/流式截断逻辑）、`wafw00f/plugins/cloudflare.py`（`NAME`）、`wafw00f/__init__.py`（版本 `2.4.2`、许可 `BSD 3-Clause`）、`docs/wafw00f.8` 与 `README.md`；`debian/changelog`（`2.4.2-1`，2026-04-22）与 `debian/patches/01_install_binary_usr_bin_only.patch`（仅改打包 `MANIFEST.in` 不影响 CLI 逻辑）。上游 <https://github.com/EnableSecurity/wafw00f>，BSD-3-Clause 许可；补写文字 MIT。- 项目自行补写，MIT 许可；命令在 wafw00f 2.4.2（Kali GNU/Linux Rolling，WSL2）的本地授权靶场实测，参数以 `wafw00f -h` 核对；wafw00f 为 BSD-3-Clause 许可（以仓库为准）。
