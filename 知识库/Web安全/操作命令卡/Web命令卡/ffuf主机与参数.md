# ffuf 虚拟主机与 JSON 参数枚举（R-WEB-08）

- 服务：HTTP 服务 ｜ 端口：`<PORT>` ｜ 动作：枚举虚拟主机 Host 头与 JSON 请求字段名 ｜ 工具：`ffuf`、`jq` ｜ 适用系统与版本：ffuf 2.3.0、jq 1.6+（Linux） ｜ 前提：获得授权；目标对 Host 或 JSON 字段存在差异响应；准备候选字典 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<PATH>`、`<BASE_DOMAIN>`、`<WORDLIST>`、`<OUTPUT_JSON>`、`<BASE_LENGTH>` ｜ 证据状态：靶场实测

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

## 来源与许可

- 项目自行补写，MIT 许可；命令在 ffuf 2.3.0 与 jq（Kali GNU/Linux Rolling，WSL2）的本地授权靶场实测，参数以 `ffuf --help` 与 `ffuf -h` 核对；ffuf 为 MIT 许可，jq 为 MIT 许可（以仓库为准）。
