# SpiderFoot 自动化 OSINT 扫描（R-OSINT-09）

- 服务：SpiderFoot 本地 OSINT 扫描器 ｜ 端口：本地 Web UI 监听端口（可选） ｜ 动作：列模块、选择被动/调查用例、对授权目标执行扫描并导出 JSON，再按事件类型复核 ｜ 工具：spiderfoot 4.0.0（sf.py） ｜ 适用系统与版本：Kali GNU/Linux Rolling（WSL2） ｜ 前提：仅对授权目标扫描；默认会向多个第三方数据源发送目标信息，先用 `-M` 确认模块行为并优先选择 passive，避免泄露敏感内部目标 ｜ 占位符：`<TARGET>`、`<OUTPUT_JSON>`、`<MODULE>`、`<SCAN_ID>`、`<LISTEN_IP>`、`<PORT>` ｜ 证据状态：文档核对

## 版本与模块核对

`spiderfoot -V`
条件：开始扫描前需要确认本机 SpiderFoot 版本和可执行入口是否可用时使用。
作用：输出 SpiderFoot 版本；本地 Kali 环境输出 4.0.0 及项目说明，版本差异会影响可用模块和 CLI 参数。
`spiderfoot -M | grep -Ei 'dnsresolve|whois|dns' | head -n 20`
条件：需要查看与 DNS/WHOIS 相关的模块名称，确认扫描会使用哪些外部接口时使用。
作用：本地实测列出 `sfp_dnsresolve`、`sfp_whois`、`sfp_whoisology` 等模块及描述；具体可用模块和启用状态受配置、API Key 与网络影响。
`spiderfoot -T | head -n 30`
条件：需要按事件类型筛选输出，或确认扫描结果中会出现哪些字段类型时使用。
作用：列出事件类型；本地命令存在于 `--help` 中，具体列表随模块和版本变化，输出内容较多时应保存到文件再查。

## 执行扫描与导出

`spiderfoot -s <TARGET> -m sfp_dnsresolve,sfp_whois -o json -q > <OUTPUT_JSON>`
条件：已确认目标授权、模块只用被动/低影响查询时使用；`-m` 中模块需先用 `-M` 或 `modules` 确认。
作用：针对单一目标运行指定模块并把 JSON 输出到文件；本机未实际执行联网扫描，属于文档核对分支，运行前应检查模块依赖、API Key 和扫描超时。
`spiderfoot -s <TARGET> -u passive -o json > <OUTPUT_JSON>`
条件：希望让 SpiderFoot 自动选择 passive 用例模块，减少主动连接目标本身的风险时使用；仍可能向第三方查询服务发送目标名称。
作用：按 passive 用例自动选模块并导出 JSON；本地仅验证 CLI 参数，真实运行前应确认模块组合和隐私影响。
`spiderfoot -l <LISTEN_IP>:<PORT>`
条件：需要通过本地 Web UI 手动配置扫描、查看事件图和导出结果时使用；默认只监听本地地址更安全，不要在未授权网络暴露服务。
作用：启动 SpiderFoot Web 服务；本机未启动 UI，属于文档核对分支，运行前确认端口未被占用且访问需要适当认证/边界。
`spiderfoot -C <SCAN_ID> -o json`
条件：已有历史扫描 ID，需要重新运行关联规则并导出结果时使用；扫描 ID 从 Web UI/数据库获得。
作用：对已有扫描执行关联分析；本地未实际调用，属于文档核对分支，数据库路径和扫描 ID 格式以本机配置为准。

## 结果复核与边界

`jq -r '.[] | [.type, .data, .module] | @tsv' <OUTPUT_JSON> | head -n 40`
条件：已有 SpiderFoot JSON 输出，需要用 jq 按事件类型、数据和来源模块快速浏览时使用；实际 JSON 可能是数组或包装对象，需先用 `jq 'type, keys'` 确认结构。
作用：输出事件列表的 TSV；本地未产生真实扫描 JSON，属于文档核对分支，处理后应过滤重复、第三方关联和空值。
`grep -Eo '"data"[[:space:]]*:[[:space:]]*"[^"]+"' <OUTPUT_JSON> | head -n 20`
条件：jq 路径不确定或文件很大，只需要抽取 data 字段做关键字初筛时使用。
作用：输出 data 字符串片段；同样依赖实际 JSON 结构，不能把简单 grep 结果当作完整事件记录。
`spiderfoot -M | grep -i whois`
条件：准备运行 WHOIS 类模块前确认模块名称与描述，避免误选主动扫描/高噪声模块时使用。
作用：本地实测可筛选出 WHOIS 相关模块，应结合模块文档确认是否需要 API Key、是否直接连接目标。

## 预期输出与失败分支

- 本地已验证 `spiderfoot -V` 和 `-M` 模块列表、帮助中的 `-s/-m/-o/-u/-l/-C` 参数；联网扫描、Web UI、关联规则与 JSON 输出结构属于文档核对/未执行分支。
- 常见失败包括：缺失 API Key 导致模块跳过、模块已弃用/改名、扫描超时、目标域名无法解析、第三方服务限速、输出文件为空、JSON 结构与 jq 路径不一致、数据库权限或磁盘空间不足。
- SpiderFoot 是聚合器，结果可能包含过时记录、第三方共享主机、误报和大量噪声；每个结论都应回到原始来源复核，不能直接把自动扫描结果当成事实。
- 扫描前确认目标授权和隐私边界；passive 模式仍会向第三方披露目标信息，内部/敏感目标应避免使用公开云端查询模块。

## 对应检测观测

- 目标日志会出现模块发起的 DNS/WHOIS/HTTP 查询、第三方扫描节点访问和可能的子域名枚举请求；主要流量来自外部数据源而非本机直连。
- 防御方可监测短时间内多个第三方解析/情报服务对同一域名的查询、DNS 查询异常增加和扫描器 User-Agent；由于查询源分散，单点日志可能看不到全貌。
- 若内部域名出现在公共数据源，应检查 DNS 历史、证书透明日志、邮件头和代码泄露；在时间线上区分 SpiderFoot 扫描与外部真实扫描。

## 来源与许可

- 项目自行补写，MIT 许可；在 Kali GNU/Linux Rolling（WSL2）本地安装的 SpiderFoot 4.0.0 上实测版本与模块列表命令，联网扫描与 Web UI 按官方 CLI 文档核对。
- SpiderFoot 按其上游许可发布，各模块调用的第三方服务有各自条款；卡片不包含真实目标、真实 API Key、扫描结果或用户数据。
- 相关：[recon-ng](recon-ng.md)、[Maltego](Maltego.md)、[数字取证](../../../README.md)。
