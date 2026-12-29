# SSTI 探测与引擎识别（R-WEB-33）

- 服务：HTTP/Web 应用 ｜ 端口：`<PORT>` ｜ 动作：用算术表达式探测 SSTI、多引擎渲染/报错/布尔/时间盲注识别、POST body 注入、受控单命令或交互 Shell 能力确认与旧工具 tplmap 参数边界 ｜ 工具：`curl`、`sstimap`、旧工具 `tplmap`（补写静态核对未安装） ｜ 适用系统与版本：curl 8.x；SSTImap 1.4.0（原 R-WEB-33 Kali Rolling 实测，补写核对 Kali 源包 `1.4-0kali1`，代码版本字段 `1.4.0`）；tplmap 0.5（补写核对上游固定提交 `616b0e527f62dd0930e6346ede6bef79e9bcf717`，上游 README 首句声明不再维护，Kali 池无包） ｜ 前提：获得书面授权；参数被拼接到服务端模板；自动工具发送多类探针且 `--os-shell` 为交互会话（无人值守脚本用单条命令参数而非交互开关）；tplmap 仅作历史参数核对不作默认推荐 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<PARAM>`、`<COMMAND>`、`<VALUE>`、`<ENGINE>`、`<OUT_PATH>` ｜ 证据状态：文档核对（R-KALI-047 补写；原 R-WEB-33 段落保留原靶场实测）

## 手工算术与对象探测

`curl -sS --get --data-urlencode 'name={{7*7}}' "http://<TARGET_IP>:<PORT>/ssti"`
条件：需要先确认参数是否被服务端模板引擎求值、响应是否返回算术结果时使用。
作用：Jinja2/Twig 等引擎若将输入当模板渲染，通常把 `7*7` 计算为 `49`；若原样返回则转入编码/解析排查。
`curl -sS --get --data-urlencode "name={{7*'7'}}" "http://<TARGET_IP>:<PORT>/ssti"`
条件：需要区分 Python 字符串乘法与数字运算、辅助判断模板语言时使用。
作用：Python/Jinja2 中数字与字符串相乘可得到重复字符串结果；本地响应出现重复的 7 字符串，配合 `{{7*7}}` 判断 Jinja2 上下文。
`curl -sS --get --data-urlencode 'name={{range(3)|list}}' "http://<TARGET_IP>:<PORT>/ssti"`
条件：需要确认过滤器/内置函数可调用且表达式引擎支持列表转换时使用。
作用：调用 `range` 与 `list` 过滤器，响应应返回列表 `[0, 1, 2]`，作为可控表达式求值的辅助证据。

## 自动识别与受控利用确认

`sstimap -u "http://<TARGET_IP>:<PORT>/ssti?name=test" --no-color`
条件：需要对多个模板引擎做自动探测、识别引擎类型和已确认能力时使用。
作用：SSTImap 逐引擎发送渲染、错误、布尔和时间类探针；本地输出 `Jinja2 plugin has confirmed injection`、`Engine: Jinja2`、`Injection: *` 与 `Technique: rendered`。
`sstimap -u "http://<TARGET_IP>:<PORT>/ssti?name=test" --no-color --os-cmd=<COMMAND>`
条件：已确认注入点且在明确授权的隔离靶场上验证命令能力时使用；不要在非授权目标执行。
作用：`--os-cmd` 在识别出的引擎上执行单条命令并打印结果；本地在隔离靶场执行 `id` 返回当前用户信息，用于确认能力最小证据。
`python3 -c 'print("ok")'`
条件：仅作为本地脚本/环境自检，不参与目标输入时使用。
作用：确认本地 Python 3 可用，避免把工具未运行或环境错误误判为目标没有 SSTI。

## 预期输出与失败分支

- 本地 Jinja2 靶场 `{{7*7}}` 返回 `hello 49`，`{{7*'7'}}` 返回重复的 7 字符串，`{{range(3)|list}}` 返回 `hello [0, 1, 2]`；SSTImap 输出引擎识别结果、注入参数、上下文和 Shell/文件/代码能力列表。
- 若响应把表达式原样返回或 HTML 编码，可能不是 SSTI 或输入上下文被转义；若返回 `template_error=...`/500，需检查表达式语法、模板引擎或过滤规则。
- SSTImap 仅支持部分引擎和上下文，识别失败不等于不存在 SSTI；应结合手工表达式、错误回显、模板语法和授权范围内的源码/配置确认。
- 自动工具的交互式 shell、文件读写、反弹 shell 等高影响能力只在授权隔离靶场使用；不要把本地 `--os-cmd` 成功直接外推到生产目标。

## 对应检测观测

- Web 访问日志出现 `{{...}}`、`{{7*7}}`、过滤器/函数名、SSTImap 多引擎探针序列和重复参数；请求量比手工探测大。
- 应用错误日志出现模板解析异常、未知过滤器、类型错误和堆栈；若执行了 `--os-cmd`，系统/EDR 日志会出现目标进程派生的子进程和命令参数。
- WAF/反向代理可记录模板分隔符和编码绕过尝试；应保留响应中表达式求值前后的内容与原始请求作为证据。

## POST 注入、多引擎筛选与 tplmap 边界补写（R-KALI-047）

`sstimap -u "http://<TARGET_IP>:<PORT>/ssti" -m POST -d "<PARAM>=<VALUE>" --no-color --os-cmd="<COMMAND>"`
条件：SSTI 注入点位于 POST 表单请求体而非 query string，已获明确授权需要在识别出的引擎上执行一条系统命令（如只读 `id`）确认命令执行能力时使用；候选写法里的 `-X POST --data` 中的方法选项写错（见下），本单元改用正确短/长参组合。
作用：核对 Kali 1.4（`1.4-0kali1`）`utils/cliparser.py`：HTTP 方法的选项是 **`-m`/`--method`**，**`-X` 是 `--eval-code`（在模板基础语言里求值代码的参数，dest 为 `eval_code`）**！所以候选原样 `sstimap -u ... -X POST --data ...` 会把字符串 `POST` 当成 `--eval-code` 的求值表达式传进去（若恰好检出代码求值能力还会尝试把 `POST` 当基础语言代码求值），并不是设置 HTTP 方法。正确写 `-m POST`（或 `--method POST`）；其实源码 `core/channel.py` 105–111 行 `_parse_method` 还会自动推断：显式 `-m` 优先，未给 `-m` 时若有 body 参数（`-d` 解析出的 `post_params`）自动用 `POST`，否则用 `GET`。`--data`（短选项 `-d`）是 `action="append"` 可堆叠参数（帮助注 `[Stackable]`，可多次 `-d` 传多个字段），body 数据格式由 `--data-type` 控制（默认 `auto`）；执行阶段 `--os-cmd`（短选项大写 `-S`，原卡已用长选项）读取非空命令字符串并优先走非交互 `print(current_plugin.execute(...))` 或 `execute_blind(...)` 打印结果（`core/checks.py` 304–322 行）。
`sstimap -u "http://<TARGET_IP>:<PORT>/ssti" -m POST -d "<PARAM>=<VALUE>" -e <ENGINE> -r R -l 1 --no-color`
条件：已初步判断模板引擎类型（如 Jinja2），希望只针对指定引擎或规则子集用渲染回显技术与默认转义级别快速核对、减少盲注探针量时使用；`<ENGINE>` 填规则名（如 `jinja2` 或 `python/jinja2`，可用值用下方 `--module list` 单元离线查看）。
作用：`-e`/`--engine` 接收逗号分隔规则字符串（`get_ruleset` 也兼容分号 `;` 作分隔，按 `:` 或 `/` 拆语言/分组前缀，统一转小写并把 `-` 换 `_`），默认未给时是 `*`。`-r`/`--technique` 是**直接遍历字符串中的每个字符**的技术开关（`core/plugin.py` 345 行 `for technique in techniques` 逐个分支）：默认 `REBT`（R=渲染回显 Rendered、E=报错回显 Error-based、B=布尔错误盲注、T=时间盲注），写 `-r R` 只测渲染回显；写成小写 `r` 不匹配任何大写分支字母，请务必写大写字母（写重复字母会因 `tested` 去重自动跳过）。`-l`/`--level` 是转义级别整数（帮助标 1–5，默认 1），`-L` 固定两个参数（LEVEL CLEVEL）。两个默认语义反直觉的参数：`--generic` 在源码里是 `action="store_const", const=False`——**generic 通用引擎探针默认是开启的**，传 `--generic` 反而把它关掉；`--legacy` 则是 `const=True` 额外纳入旧版本失效载荷，且显式用 `-e` 按具体名字指定插件时会绕过 `legacy_plugin`/`generic_plugin` 默认排除（`checks.py` 159–162 行）。
`sstimap -u "http://<TARGET_IP>:<PORT>/ssti" -m POST -d "<PARAM>=<VALUE>" --os-shell --no-color`
条件：仅限授权隔离靶场、已确认存在系统命令执行能力，需要打开交互式 Shell 手工连续验证多条命令时使用；这是清单候选 `--os-shell` 的修正方法写法（长选项在 SSTImap 中完全支持）。
作用：`-s`/`--os-shell` 是 `action="store_const", const=True` 的交互开关（不带命令参数）：源码先确认通道具备 `execute` 或 `execute_blind` 能力，再调 `Shell(...).cmdloop()` 进入提示符循环，在 stdin 逐行读命令并回显结果，直到退出或 Ctrl+D/EOF。若只有盲注执行（`execute_blind` 为真但 `execute` 为假），代码先打警告 `Blind injection has been found and command execution will not produce any output.`——布尔盲注只反馈命令是否执行成功的真/假，时间盲注靠向命令追加延时睡眠参数判定成功（提示文本写明 `'&& sleep 延时秒数值'`），交互 Shell 里拿不到正常输出文本，自动化采集证据请改用上面的 `--os-cmd`。若未检出命令执行能力只打印 `No system command execution capabilities have been detected on the target.`，进程仍正常收尾返回 **0**。
`sstimap --module list --no-color`
条件：离线列出本机安装的 SSTImap 实际加载了哪些插件模块、对应引擎、支持技术（REBT 组合）与命令执行/代码求值/文件读写能力时使用；此命令不访问任何目标站点（但本机 Python 依赖须已装好能正常 import）。
作用：`--module` 后跟 `list` 时 `sstimap.py` 走 `checks.module_info("")` 分支打印全部已加载插件详情——目标参数校验条件第 32 行包含 `args['module']`，因此**不需要提供 `-u`**，也不会因缺目标报错。从源码 `plugins/` 目录核对插件覆盖面：模板引擎插件覆盖 Java（Freemarker、OGNL、Spring EL、Velocity）、JavaScript（doT、Dust、EJS、Marko、Nunjucks、Pug、Velocity.js）、PHP（Smarty、Twig、Twig v1 兼容插件）、Python（Cheetah、Jinja2、Mako、PyBars3、Templite、Tornado）、Ruby（ERB、Mustache 检测、Slim），另有 `languages/`（各语言代码 eval 与 SSI）与 `generic/` 通用引擎探针——比旧 tplmap 对现代引擎（如新版 Twig）覆盖更全。默认请求头 User-Agent 在 `utils/config.py` 中为 **`SSTImap/1.4.0`**（会出现在访问日志里），可用 `-a`/`--user-agent` 指定自定义 UA 或 `-A` 随机桌面 UA。
`sstimap -i --run --no-color`
条件：需要在本地交互式控制台内连续调整目标/选项参数并在同一已确认会话里切换多种验证方式（避免每次都重新跑整套盲注探测）时使用；这是交互终端模式，进入控制台后需按控制台内 `help` 设置目标参数并触发扫描。
作用：`-i`/`--interactive` 启动 `core/interactive.py` 的 `InteractiveShell(args).cmdloop()`，与 `--run`（`store_const const=True`）配合在启动交互模式时执行初始检测。它适合有 TTY 的交互测试人员长时间研究会话；无终端的批处理脚本不要用它，改用非交互单次调用或先保存漏洞状态再用下方加载方式复用。
`sstimap -u "http://<TARGET_IP>:<PORT>/ssti" -d "<PARAM>=<VALUE>" -m POST -H "X-Test-Header: test" -C "session=example" --delay 1 --save-vuln "<OUT_PATH>" --no-color`
条件：POST body 接口需要额外自定义头或会话 Cookie（示例值均为假演示）才走到模板渲染分支，希望以每次请求额外间隔 1 秒限速探测，并把首次确认到的漏洞通道参数保存到 `<OUT_PATH>` 供以后复测时使用。
作用：`-H`/`--header` 与 `-C`/`--cookie` 都是 `action="append"` 可堆叠选项，Cookie 按 `;` 拆项、按首个 `=` 拆键值（`core/channel.py` 122–135 行，值内后续 `=` 保留）后作为请求头发送。`--delay` 为 float 秒（默认 0 无延时）。`--save-vuln` 把 URL、参数、标记符、上下文与已确认的包装符等状态存入指定路径；后续用 `--load-vuln <OUT_PATH>`（代替 `-u`）加载保存的通道再配 `--os-cmd` 执行，源码经 `core/channel.py` 的 `_restore` 恢复已确认参数，直接复用已确认注入点而不必重跑全量引擎探测。证书与代理参数边界：SSTImap 默认**不校验 SSL 证书**（需严格校验证书链才加 `--verify-ssl`），`-p`/`--proxy` 可挂本地代理核对抓包。注意工具读原始 HTTP 请求文件的参数**不叫 `-r`**（`-r` 已分给 `--technique`）——文件型批量选项名是 `--load-urls`（URL 列表文件/目录）、`--load-forms`（表单文件/目录）和 `--load-vuln`，均支持传 `-` 从 stdin 读，切勿照搬 sqlmap 用 `-r` 读请求文件的习惯。

## tplmap 命令写法核对与安全边界（R-KALI-047）

- **清单候选 `tplmap` 配 `-u` URL、`-d` POST 数据与 `--os-shell` 核对结论（上游固定提交源码静态核对）**：`tplmap` 不在 Kali/Debian 包池（`https://http.kali.org/kali/pool/main/t/tplmap/` 返回 **HTTP 404**，不能 `apt install tplmap`）。上游 `epinna/tplmap` 仓库默认分支 HEAD 停在提交 `616b0e527f62dd0930e6346ede6bef79e9bcf717`（提交日期 **2022-02-06**，仓库 `pushed_at` 为 2024-04-21），`README.md` **第一行引用块原文就是 `This project is no longer maintained`**（虽然仓库元数据 `archived` 字段为 `false` 未打归档标签）。该提交脚本入口是仓库根目录的 `tplmap.py`（shebang 写 `#!/usr/bin/env python`，版本字符串 `0.5`），用 **`optparse`** 解析参数；若自备源码在兼容 Python 环境跑，命令形如 `python3 tplmap.py -u "http://<TARGET_IP>:<PORT>/ssti" -d "<PARAM>=<VALUE>" --os-cmd="<COMMAND>"`（此处为单行内联示例，不与上面 6 单元混排），或在交互授权靶场把末尾换成 `--os-shell`。**与 SSTImap 的参数冲突点**：
  - **HTTP 方法**：tplmap 里是 `-X`/`--request`（例如 `-X PUT`）——与 SSTImap 的 `-X`（`--eval-code`）**含义完全相反**；SSTImap 的 HTTP 方法是 `-m`。tplmap 的 `-d` 数据说明写明自动走 POST（`core/channel.py` 66–73 行逻辑：显式 `-X` 优先，有 `-d` 未给 `-X` 用 POST，否则 GET）。
  - **技术选项**：tplmap 技术是 **`-t`/`--technique`**，默认 **`RT`**（只有 R 渲染与 T 时间盲注两种字母，不像 SSTImap 默认 `REBT` 四字母）；在 tplmap 里写 `-r` 属于**未定义短选项**（optparse 报 `no such option: -r` 退出码 2），反向 Shell 只有长选项 `--reverse-shell`（接收 2 个参数 HOST PORT），绑定 Shell 只有 `--bind-shell`（1 个 int 参数端口）——**tplmap 没有 `-r`、`-B`、`-R` 短选项**。
  - **Shell 开关短选项差异**：tplmap 的 `--os-shell` 与 `--os-cmd` 只定义了**长选项**（`--os-shell` 无 `-s` 短选项，而 SSTImap `-s` 是 `--os-shell`）；tplmap 的 `--os-cmd` 也无 `-S` 短选项。模板 Shell 只有长选项 `--tpl-shell` 与 `--tpl-code`（SSTImap 1.4 把它们缩短成了 `-t` 和 `-T` 单字母——注意在 tplmap 里 `-t` 是技术，在 SSTImap 里 `-t` 是 `--tpl-shell`！两个工具短选项极易串台，跨工具调用优先写长选项最稳妥）。tplmap 的标记符参数叫 `--injection-tag`（默认 `*`），SSTImap 改叫 `-M`/`--marker`。
- **tplmap 依赖钉死与维护风险**：其 `requirements.txt` 把 `PyYAML==5.1.2`、`certifi==2018.10.15`、`chardet==3.0.4`、`idna==2.8`、`requests==2.22.0`、`urllib3==1.24.1`、`wsgiref==0.1.2` 全部锁死在 2018–2019 年的老版本（`wsgiref` 在新版 Python 标准库自带甚至无需外部安装）。在现代 Python 环境直接 `pip install -r requirements.txt` 常因旧包构建/旧 OpenSSL/依赖冲突失败；而强制换新依赖（如 PyYAML 6）又可能改变模板解析配置加载行为。虽然 `channel.py` 里对 `urllib.parse` 写了 Py2/Py3 import 兼容分支，但这并不消除老依赖与新运行时冲突。tplmap 支持约 20 个模板引擎插件（README 表列出 Jinja2、Mako、Tornado、Nunjucks、Pug、doT、Marko、Dust、EJS、Slim、ERB、Smarty、Twig 低于等于 1.19 等——其中表格明确标注 Twig 高于 1.19 的行 只有部分能力无 RCE 行，而 SSTImap 专门支持 Twig `>=1.41; >=2.10; >=3.0`）。结论：新工作优先用 Kali 自带 SSTImap，tplmap 只在历史对照/特定旧规则复现时从固定提交 `616b0e527f62dd0930e6346ede6bef79e9bcf717` 自取源码、许可 GPL-3.0（与 SSTImap 同为 GPL-3.0）。
- **SSTImap 退出码判读（不能靠 `$?` 判漏洞）**：`sstimap.py` 末尾只捕获 `KeyboardInterrupt`/`EOFError` 后打印退出，捕获其他 `Exception` 时打印日志后 `raise e` 重新抛出（退出码 **1**）；argparse 参数语法错误（未知选项、缺参数值、`-l` 非整数）退出码 **2**。但**正常扫描无漏洞、没给 `-u` 目标参数（只打 `SSTImap requires target URL...` 日志提示后 main 正常返回）、或者发现了注入但目标不具备系统命令执行能力**，全部正常走完 `main()` 返回，**退出码都是 0**。自动化脚本必须解析 stdout 中的 `plugin has confirmed injection` 确认行、`Capabilities` 汇总以及 `--os-cmd` 的实际命令回显，切勿以 `rc == 0` 当漏洞或命令执行成功证明。
- **注入位置与标记符默认范围带来的请求量**：SSTImap 默认标记符是 `*`（参数 `-M`/`--marker`），URL/参数里不带 `*` 时按 `-P`/`--injection-points` 默认 **`QBHC`** 四个位置（Query、Body、Headers、Cookies）逐一测试候选注入点——这就是它比手工单参数 curl 请求量大得多、甚至在 Header/Cookie 里也插探针的原因；只想测某一个已知参数值时可在 URL 参数值里写 `*` 或用 `-P B`（只 Body）收窄范围。Python 版本要求：源码开头检查 Python 低于 3.6 直接拒绝并退出（注意该分支 `sys.exit()` 不带参数，退出码为 0！），高于 3.14 的版本则打印未经测试的警告继续运行。Kali 包不切换工作目录，`debian/helper-script/sstimap` 内容为 `#!/bin/sh` 加 `exec python3 /usr/share/sstimap/sstimap.py "$@"`——脚本路径写绝对路径，相对当前工作目录使用与 jadx 包装脚本不同，正常传相对文件路径参数可以，但注意保存文件默认落在用户家目录下的 `~/.sstimap/`（如加 `--log-response` 时日志写 `~/.sstimap/sstimap.log`），授权测试中注意清理含响应内容的日志。

## 来源与许可

- 项目自行补写，MIT 许可；在 Kali GNU/Linux Rolling（WSL2）本地授权隔离靶场用 curl 与 SSTImap 1.4.0 实测 Jinja2 探测与受控 `--os-cmd=id`；参数按 `sstimap --help` 核对；SSTImap 为 GPLv3 许可（以项目仓库为准），相关机制见 [模板与反序列化](../../模板与反序列化/README.md)。
- R-KALI-047 补写来源（取得 2026-12-30，静态核对未发探测载荷）：Kali 源包 `sstimap` `1.4-0kali1`（<https://http.kali.org/kali/pool/main/s/sstimap/>，`sstimap_1.4.orig.tar.gz` SHA-256 `f2989267191e32b102a51c95234419c3fb4a1380216e5a1fe5cd186b99f8e4f8` 与 `sstimap_1.4-0kali1.debian.tar.xz` SHA-256 `26013aee3c170420029031c0fd7c3d94a16abb71a7d37be01f9f3940489e8ec3` 均重算与 `.dsc` 一致）中的 `sstimap.py`、`utils/cliparser.py`、`utils/config.py`（`version = 1.4.0`、默认 UA `SSTImap/1.4.0`、`technique` 默认 `REBT`）、`core/channel.py`（`_parse_method` 方法推断、`_parse_cookies`、保存通道 `_restore`）、`core/plugin.py`（`for technique in techniques` 字符遍历 R/E/B/T 分支）、`core/checks.py`（`--module list`、`get_ruleset`/`check_ruleset` 引擎筛选与 legacy/generic 规则、`--os-cmd`/`--os-shell`/`execute_blind`/`Shell.cmdloop` 分支）与 `plugins/` 插件目录；Kali `debian/helper-script/sstimap`（`#!/bin/sh` 执行 `python3 /usr/share/sstimap/sstimap.py "$@"` 不切换工作目录）与 `debian/copyright`（GPL-3.0），上游 <https://github.com/vladko312/SSTImap>。tplmap 上游 <https://github.com/epinna/tplmap> 固定提交 `616b0e527f62dd0930e6346ede6bef79e9bcf717`（提交时间 2022-02-06，<https://github.com/epinna/tplmap/tree/616b0e527f62dd0930e6346ede6bef79e9bcf717>）：核对 `tplmap.py`（版本 `0.5`）、`utils/cliparser.py`（`optparse` 参数表：`-X`/`--request`、`-d`、`--os-cmd`/`--os-shell` 无短选项、`-t` 默认 `RT`、`--reverse-shell`/`--bind-shell` 无短选项）、`core/channel.py`、`core/checks.py`、`core/clis.py`、`requirements.txt`（PyYAML 5.1.2/requests 2.22.0 等老版本钉死）与 `README.md`（首行声明 `This project is no longer maintained`），许可 GPL-3.0；Kali 池 <https://http.kali.org/kali/pool/main/t/tplmap/> 返回 HTTP 404。补写文字 MIT。- 项目自行补写，MIT 许可；在 Kali GNU/Linux Rolling（WSL2）本地授权隔离靶场用 curl 与 SSTImap 1.4.0 实测 Jinja2 探测与受控 `--os-cmd=id`；参数按 `sstimap --help` 核对；SSTImap 为 GPLv3 许可（以项目仓库为准），相关机制见 [模板与反序列化](../../模板与反序列化/README.md)。
