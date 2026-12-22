# subfinder 子域枚举（R-SCN-12）

- 服务：被动子域枚举（被动数据源查询） ｜ 端口：—（仅查询外部数据源与 DNS 校验，不直接扫目标端口） ｜ 动作：列出数据源、查看配置，枚举子域并用 dnsx 校验可解析性 ｜ 工具：`subfinder`、`dnsx` ｜ 适用系统与版本：subfinder v2.17.x、dnsx 1.3.x（ProjectDiscovery，Kali Linux） ｜ 前提：仅枚举授权域名；被动数据源需要外网可达，带 `*` 的来源需要 API key ｜ 占位符：`<DOMAIN>`、`<OUT>`、`<RESOLVER>` ｜ 证据状态：靶场实测

## 列出数据源与查看配置

`subfinder -ls`
条件：首次使用或需要确认当前版本支持哪些被动源时使用。
作用：-ls 列出全部数据源及其状态，带 `*` 的来源需要 API key（如部分商业/接口型来源）。
`cat ~/.config/subfinder/provider-config.yaml`
条件：枚举结果为空、需要确认已配置哪些来源的 key 时使用；文件不存在则先用 `subfinder -h` 查看配置路径或用 `-pc` 指定。
作用：查看 subfinder 的 provider 配置；未配置的源在文件里是空列表（如 `alienvault: []`），只有配置 key 后对应源才会生效。

## 枚举与结果校验

`subfinder -d <DOMAIN> -silent -timeout 5`
条件：需要快速被动枚举且只使用无需 key 的默认源时使用。
作用：-d 指定域名，-silent 只输出子域、-timeout 5 限制每个源的超时秒数。
`subfinder -d <DOMAIN> -all -timeout 5`
条件：需要启用全部可用来源（含已配置 key 的源）时使用；未配置 key 的源仍不会生效。
作用：-all 使用所有来源（按 key 可用性生效），-timeout 设每源超时。
`subfinder -d <DOMAIN> -all -silent -timeout 5 | sort -u > <OUT>/subs.txt`
条件：需要把全部来源的结果去重保存为候选清单时使用。
作用：-silent 只输出子域，sort -u 排序去重，重定向写入 `<OUT>/subs.txt`。
`dnsx -l <OUT>/subs.txt -a -resp -silent -r <RESOLVER>`
条件：被动枚举得到的候选子域需逐个验证是否能解析时使用；`<RESOLVER>` 为可用的本地或权威解析器。
作用：-l 读候选列表，-a 查询 A 记录，-resp 打印解析响应，-r 指定解析器，-silent 只输出成功结果；无输出的名字即当前解析器下不可解析。

## 预期输出与失败分支

- `-ls` 输出数据源清单，带 `*` 的需 key；provider 配置为 YAML，未配置项为空列表。
- 默认 `-d <DOMAIN> -silent` 可能无输出且 `rc=0`（被动源无记录、无 key 或域名不存在）；用 `-v` 查看哪些源失败，并换 `-all`。
- `-all` 时可能从互联网被动源返回若干子域（输出含 `Found N subdomains for <DOMAIN> in ...` 类统计行）；这些结果可能来自与目标无关的旧数据或同名域，不能直接当资产。
- 私有域/不存在的域名：被动源返回的名字用本地/内网 DNS 解析通常 0 个可解析；必须用 `dnsx`/`dig` 对权威 DNS 校验，必要时做区域传送检查（见 [资产发现组合.md](资产发现组合.md)）。
- 结果全不可解析 → 不直接当资产，把「被动候选」与「可解析资产」分表记录。
- 需要更快/更全 → 配好 API key 或用 [theHarvester.md](theHarvester.md) 的其它来源；不要绕过授权。

## 对应检测观测

- 被动源查询不会直接命中目标 DNS 日志；但后续校验若用域名权威服务器或递归解析，会产生大量 NXDOMAIN 查询。
- 汇总 `timestamp` 与来源数量便于报告中说明「被动数据时效」。

## 来源与许可

- subfinder v2.17.x、dnsx 1.3.x（ProjectDiscovery，MIT）；Kali Rolling 靶场实测；项目自行补写，MIT 许可。
