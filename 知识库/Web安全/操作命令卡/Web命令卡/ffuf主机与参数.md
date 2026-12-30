# ffuf 虚拟主机与 JSON 参数枚举（R-WEB-08，含 R-KALI-430 补写）

- 服务：HTTP 服务 ｜ 端口：`<PORT>` ｜ 动作：枚举虚拟主机 Host 头与 JSON 请求字段名，探测非 GET 方法与 JSON 请求体候选值 ｜ 工具：`ffuf`、`jq`、`curl` ｜ 适用系统与版本：ffuf 2.3.0（Kali 源包 2.3.0-1 源码核对）、jq 1.6+、curl 7.x+（Linux） ｜ 前提：获得授权；目标对 Host、JSON 字段或候选值存在可区分响应；准备候选字典；PUT/PATCH 只对可写测试端点执行，避免改动生产数据 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<PATH>`、`<BASE_DOMAIN>`、`<WORDLIST>`、`<OUTPUT_JSON>`、`<BASE_LENGTH>` ｜ 证据状态：靶场实测（既有卡）/文档核对（R-KALI-430 补写；原 R-WEB-08 段落保留原靶场实测）

## 虚拟主机枚举

`ffuf -s -u http://<TARGET_IP>:<PORT>/<PATH> -H 'Host: FUZZ.<BASE_DOMAIN>' -w <WORDLIST> -fc 404 -o <OUTPUT_JSON> -of json`
条件：目标按 Host 头路由到不同站点、字典为子域候选时使用。
作用：将 `FUZZ` 替换为字典词放入 Host，`-fc 404` 过滤 404，结果写入 JSON；仅保留非 404 的命中。
`jq -r '.results[] | [.input.FUZZ,.status,.length] | @tsv' <OUTPUT_JSON>`
条件：需要把 ffuf JSON 结果压缩成可读表格时使用。
作用：提取每个命中的字典输入、HTTP 状态码和响应长度。

## JSON 字段名枚举

`ffuf -s -u http://<TARGET_IP>:<PORT>/<PATH> -X POST -H 'Content-Type: application/json' -d '{"FUZZ":"1"}' -w <WORDLIST> -mc all -fs <BASE_LENGTH> -o <OUTPUT_JSON> -of json`
条件：需要枚举服务端接受的 JSON 字段名、且无字段时响应长度为 `<BASE_LENGTH>` 时使用。
作用：把 `FUZZ` 放在 JSON 键位置逐词测试，`-fs <BASE_LENGTH>` 过滤基线长度响应；`-mc all` 不丢弃非 2xx 状态。
`jq -r '.results[] | [.input.FUZZ,.status,.length] | @tsv' <OUTPUT_JSON>`
条件：需要读取参数枚举结果中的命中字段、状态码和长度时使用。
作用：只输出命中的 JSON 键名及对应响应特征，便于与基线比较。

## 预期输出与失败分支

- 虚拟主机枚举中，只有匹配虚拟主机的候选返回 200 且长度异于 404；实测字典中的管理子域返回 200，其余候选被 `-fc 404` 过滤。
- JSON 字段枚举中，只有一个字段返回 200 且长度大于无参数响应（如基线长度 5、命中长度 33）；其余候选因 `-fs <BASE_LENGTH>` 被过滤。
- 若把 `FUZZ` 放在 JSON 值位置（如 `{"field":"FUZZ"}`），每个字典词都会得到相同响应并全部误报；应把 `FUZZ` 放在键位置并用基线长度或状态码过滤。
- 若目标根路径不区分 Host，所有字典词会返回相同的 200 长度；应改用明确的虚拟主机路由或按长度过滤，不能直接据全部命中下结论。
- 字典为空或路径错误会报错退出；目标限流时可加 `-rate` 或 `-p` 降低速率。

## 对应检测观测

- 访问日志中出现大量 `Host: <随机>.<BASE_DOMAIN>` 请求、404 密集分布和 ffuf 默认 User-Agent；WAF 常把 Host 头变体识别为虚拟主机探测。
- JSON 枚举表现为同一路径大量 `POST`、`Content-Type: application/json` 且字段名逐次变化，可结合请求体大小和响应长度差异筛选。
- 与 [ffuf目录枚举](../ffuf目录枚举.md) 的目录探测一起观测时，访问日志可按 Host 与请求体特征区分两类枚举。

## 方法与请求体值探测

`curl -s -i -X PUT -H 'Content-Type: application/json' -d '{"role":"zz_baseline_not_in_wordlist"}' http://<TARGET_IP>:<PORT>/<PATH>`
条件：跑 ffuf 前先确认 PUT 在该路径的真实基线状态码、响应头 `Allow` 与响应字节长度，为 `-fs <BASE_LENGTH>` 提供数值时使用。
作用：`-i` 同时输出响应头与响应体；用不在字典里的哨兵值发单次 PUT，直接观察该方法的基线状态码、`Content-Length` 与 `Allow` 列表，不遍历字典。
`ffuf -s -u http://<TARGET_IP>:<PORT>/<PATH> -X PUT -H 'Content-Type: application/json' -d '{"role":"FUZZ"}' -w <WORDLIST> -mc 200,400 -noninteractive </dev/null`
条件：只关心 PUT 返回 200 或 400 的候选、并明确不保留 405 等其他状态码响应时使用。
作用：`-X PUT` 指定方法，`-d` 里的 `FUZZ` 逐词替换为字典值，`-H` 显式给出 JSON 内容类型；`-mc 200,400` 整体覆盖默认状态匹配串（默认串本身含 405），`-noninteractive` 关闭交互控制台。
`ffuf -s -u http://<TARGET_IP>:<PORT>/<PATH> -X PUT -H 'Content-Type: application/json' -d '{"role":"FUZZ"}' -w <WORDLIST> -mc 200,400,405 -fs <BASE_LENGTH> -o <OUTPUT_JSON> -of json -noninteractive </dev/null`
条件：需要保留 200、400 与 405，同时剔除响应字节长度等于基线 `<BASE_LENGTH>` 的响应并落盘结果时使用。
作用：`-mc 200,400,405` 让三类状态码通过匹配器；随后 `-fs <BASE_LENGTH>` 过滤掉同长度的基线响应，`-o` 与 `-of json` 写出含 `results` 数组的 JSON 文件。
`jq -r '.results[] | [.input.FUZZ,.status,.length] | @tsv' <OUTPUT_JSON>`
条件：上一条命令已生成 `<OUTPUT_JSON>`，需要核对未被过滤命中的字典值、状态码和字节长度时使用。
作用：读取本地 JSON 文件中每条结果的 `.input.FUZZ`、`.status`、`.length`，以制表符分隔输出；只读文件，不发网络请求。
`ffuf -s -u http://<TARGET_IP>:<PORT>/<PATH> -X PATCH -H 'Content-Type: application/json' -d '{"role":"FUZZ"}' -w <WORDLIST> -mc all -ac -noninteractive </dev/null`
条件：PATCH 值位置枚举不知道基线长度或词数，希望先按随机校准响应自动识别公共响应特征再跑字典时使用。
作用：`-X PATCH` 指定 PATCH；`-mc all` 让全部状态码进入匹配和校准；`-ac` 先用内置策略的随机字符串预发校准请求，对校准响应间字节长度、词数或行数一致的特征自动添加 `-fs`/`-fw`/`-fl` 过滤。

## 参数核对与键位/值位判读（文档核对）

- `-noninteractive` 参数真实存在（`pkg/ffuf/optionsparser.go:76`），默认 `false`。不加该参数时，`main.go:137-144` 会启动交互协程，而交互控制台在 Linux 上打开 `/dev/tty`（`pkg/interactive/posix.go:8`）、在 Windows 上打开 `CONIN$`（`pkg/interactive/windows.go`），读的是终端设备而不是标准输入。所以把标准输入重定向到 `/dev/null`（候选命令末尾的重定向写法）不能替代 `-noninteractive`；反过来 `-w -` 才是从标准输入读词表（`pkg/input/wordlist.go:118-119`），给 `-w -` 配上标准输入重定向到 `/dev/null` 会得到空词表。普通 `-w <WORDLIST>` 下 `</dev/null` 不影响词表，只是冗余重定向。
- `-X` 与 `-d` 的方法联动：未指定 `-X` 时方法先取默认 `GET`（`optionsparser.go:535-548`），但只要 `-d` 非空且当前方法是 `GET`（且未用 `-request` 原始请求文件），`optionsparser.go:660-667` 就会把方法自动改成 `POST`。因此省略 `-X` 只传 `-d` 发出去的是 POST，不是 GET；要测 PUT/PATCH 必须显式写 `-X PUT` 或 `-X PATCH`。
- `FUZZ` 替换范围（`pkg/runner/simple.go:136-149`）：`Prepare` 对请求方法、URL、请求头名与请求头值、请求体字符串做 `strings.ReplaceAll`。`-d '{"role":"FUZZ"}'` 替换的是 JSON 值；换成 `-d '{"FUZZ":"1"}'` 才是键名替换。另注意 ffuf 不会为 `-d` 自动补 `Content-Type`，JSON 体要靠 `-H 'Content-Type: application/json'` 指定；默认 User-Agent 是 `Fuzz Faster U Fool` 加版本号（`simple.go:203-205`）。
- `-mc` 默认串与 405：`optionsparser.go:193` 的默认匹配串是 `200-299,301,302,307,401,403,405,500`，本身就包含 405、401、403。任何显式 `-mc` 都会替换整个默认状态串：任务候选的 `-mc 200,400` 把 405 排掉了；若该接口对 PUT 的真实响应主要是 405（如 `401`/`403` 鉴权拦截之外的另一类常见响应），只加 `-mc 200,400` 就会零命中。用 `-fc 401,403` 过滤鉴权/WAF 噪声比缩窄 `-mc` 更不容易误删方法线索。
- 默认状态匹配器的安装条件（`main.go:155-179` 与 `pkg/filter/fromconfig.go:12-20`）：只要命令行显式传了 `-ms`/`-ml`/`-mw`/`-mr`/`-mt` 中的任意一个、而没有显式传 `-mc`，默认状态匹配器就不安装（此时不按状态码筛选）。显式传了 `-mc` 或这些匹配器都没传时，按 `-mc` 的值（默认即上述默认串）安装状态匹配器。所以只加 `-ms <BASE_LENGTH>` 想看「状态正常且长度命中」时，反而会把 404/500 里同长度的响应也放进来，应同时写 `-mc`。
- 匹配与过滤的先后顺序（`pkg/filter/filter.go:220-265`）：先评估全部匹配器（`-mmode` 默认 `or`），若一个匹配器都没命中就直接判为不匹配并返回，根本不再跑过滤器；通过匹配器后再评估过滤器（`-fmode` 默认 `or`），任一过滤器命中就把该响应丢弃。由此得出两点：过滤器（`-fs`/`-fc`/`-fw`）只能在匹配器放行的响应里做减法，救不回被 `-mc` 排除的 405；而 `-ms` 是匹配器不是过滤器，写 `-ms <BASE_LENGTH>` 是「只保留该长度」，写 `-fs <BASE_LENGTH>` 才是「排除该长度」。
- 响应长度的统计口径（`pkg/runner/simple.go:238-254` 与 `306`）：优先用响应头 `Content-Length` 的数值，没有该头（如分块编码）时取实际读到的响应体字节数，自动解压时按解压后的字节数。本组命令不需要加 `-ignore-body`：它与 `-fs`/`-fw`/`-fl`/`-ms`/`-ml`/`-mw` 同时出现会打印参数冲突警告（`main.go:181-185`）。
- 状态码判读：405（Method Not Allowed）表示该路由不允许这个方法，响应头 `Allow` 才说明服务端允许哪些方法（如 `Allow: GET, POST`），405 本身不能证明服务端「接受了 PUT/PATCH 请求体」；400 多对应请求体 JSON 解析失败或参数校验失败。要确认接口是否支持非 GET 方法，先用上面的 curl 哨兵请求看 `Allow` 头与空/基线请求的真实行为，再用 `-mc` 显式保留对应状态码。

## 补写失败分支与检测观测（R-KALI-430）

- 值位置全部误报或全部零输出：`{"role":"FUZZ"}` 的 JSON 结构对每个候选都相同，如果服务端忽略该字段值或对所有候选返回同一页面，`{}` 里只有值变。此时只给 `-mc 200,400`（且基线正好是 200 或 400）会把整本字典全列为命中；反之若基线状态码不在 `-mc` 里（例如统一返回 422 或 403），`-mc 200,400` 又让结果为空。正确做法是先测哨兵值的基线状态码与长度，再用 `-fs`/`-fw`/`-fl` 滤掉基线，或加 `-ac`；与键位置枚举（`{"FUZZ":"1"}`，未知字段通常走统一的忽略/未知字段分支）的基线要分别测，不能混用同一个 `<BASE_LENGTH>`。
- `-ac` 不生效或误过滤：`-ac` 只在每组校准响应的字节长度、词数或行数完全一致时才加对应过滤（`pkg/engine/autocalibration.go:169-270`），它不比较响应体内容差异；若目标每个响应都带随机 token 或时间戳导致长度逐次不同，`-ac` 不会加 `-fs`，字典依然大量命中。策略文件 `basic.json` 位于用户配置目录下的 `ffuf/autocalibration/`（Linux 默认 `~/.config/ffuf/autocalibration/basic.json`，`pkg/ffuf/constants.go:13-16`），首次运行自动生成；目录不可写时打印 Warning 跳过该策略，校准不生效但不会中止扫描（`autocalibration_strategies.go:34-43`、`autocalibration.go:26-31`）。
- 配置类错误退出码为 1：缺 `-u`（报 `-u flag or -request flag is required`，`optionsparser.go:238-240`）、缺 `-w` 且未给 `--input-cmd`（报 `Either -w or --input-cmd flag is required`，`optionsparser.go:393-395`）、或 `-w <WORDLIST>` 路径不存在/不可读（`wordlist.go:100-108` 的 `os.Stat`/`os.Open` 报错），都会在 stderr 输出 `Encountered error(s): ...` 与帮助信息后 `os.Exit(1)`（`main.go:111-135`）。
- 空词表与「关键词缺失」静默差异：词表文件为空、或 `-w -` 配了空输入时，`MainInputProvider.Total()` 为 0，循环里的 `Input.Next()` 直接返回 false（`pkg/input/input.go:100-105`），不发请求并正常以退出码 0 结束。更隐蔽的是 `FUZZ` 关键词不在方法、URL、请求体或任何请求头名/值里时（`keywordPresent` 见 `optionsparser.go:802-822`）：ffuf 只在 stderr 打印 `Keyword FUZZ defined, but not found in headers, method, URL or POST data.`，随后在 `optionsparser.go:681-686` 丢弃该词表；此时 `conf.InputProviders` 变成空列表，而 `clusterbomb` 模式 `Total()` 初值为 1（`input.go` `Total()`），`Next()` 放行一次且 `Value()` 返回空 map——会发出 1 次完全没有替换 `FUZZ` 的请求（原样发送字面 `FUZZ`），且退出码为 0。排查「跑完只有 1 条怪命中且 body 里是字面 FUZZ」时优先查关键词拼写。
- 退出码与命中无关：ffuf 在参数正确、扫描正常结束时退出码为 0，即使 0 命中或大量请求超时错误（单请求失败会重试一次再计错，见 `pkg/engine/job.go:481-490`）。默认 `-t` 为 40 并发、`-timeout` 为 10 秒、`-rate` 为 0（不限速，`optionsparser.go:153,161,177`），自动化脚本应解析 `<OUTPUT_JSON>` 的 `.results` 数组长度判断命中，并用 `-t`/`-rate` 主动限速；非 GET 请求产生真实写入副作用时不能对生产接口做无界枚举。
- 检测观测：非 GET 探测在访问日志里表现为同一来源 IP 对同一路径短时间内出现大量 `PUT`/`PATCH`、`Content-Type: application/json` 且请求体键名固定（如 `role`）而值不断变化的请求，默认 User-Agent 为 `Fuzz Faster U Fool v2.3.0`（未用 `-H` 改 UA 时）；服务端安全日志会出现大量 JSON 反序列化、字段校验失败或方法不允许（405）记录。键位置枚举则是请求体字段名逐次变化、JSON 体积随之波动，两者可在 WAF/SIEM 里用「固定 JSON 键集 vs 高频新键名」区分。

## 来源与许可

- 项目自行补写，MIT 许可；命令在 ffuf 2.3.0 与 jq（Kali GNU/Linux Rolling，WSL2）的本地授权靶场实测，参数以 `ffuf --help` 与 `ffuf -h` 核对；ffuf 为 MIT 许可，jq 为 MIT 许可（以仓库为准）。
- 补写来源（R-KALI-430）：Kali rolling 源包 `ffuf` `2.3.0-1`（上游 orig `2.3.0`），`.dsc` 中 orig 包 SHA-256 为 `cdb2e58259f380862850eba587f71a9dc1738fb5edc1ea60414fae30fd0ed4f2`；核对 `main.go`、`pkg/ffuf/optionsparser.go`、`pkg/ffuf/constants.go`、`pkg/ffuf/autocalibration_strategies.go`、`pkg/filter/filter.go`、`pkg/filter/fromconfig.go`、`pkg/runner/simple.go`、`pkg/input/wordlist.go`、`pkg/input/input.go`、`pkg/engine/job.go`、`pkg/engine/autocalibration.go`、`pkg/interactive/` 与 `README.md` 参数列表；取得时间 2026-12-30 UTC；仅源码静态核对，未实际执行 ffuf 或发送请求；ffuf 上游 LICENSE 为 MIT，jq 为 MIT，curl 为 curl 许可，项目补写部分采用 MIT。
