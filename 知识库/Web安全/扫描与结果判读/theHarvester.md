# theHarvester 信息收集（R-SCN-16）

- 服务：OSINT 信息收集（子域、主机、邮箱、员工等公开信息） ｜ 端口：— ｜ 动作：按来源查询目标域名的公开信息，评估结果可信度与配额 ｜ 工具：`theHarvester` ｜ 适用系统与版本：theHarvester 4.x（核对 4.11.1，Kali Linux）；外网来源依赖其当前接口与配额 ｜ 前提：目标域名/组织在授权范围内；外网来源受 API key 与配额限制 ｜ 占位符：`<DOMAIN>`、`<SOURCE>`、`<OUT>` ｜ 证据状态：靶场实测

## 来源列表与基本用法

`theHarvester -h`
条件：需要查看当前版本支持的来源（`-b` 取值）与参数时使用。
作用：输出帮助；`-b`/`--source` 可选值随版本变化（常见如 `baidu`、`brave`、`censys`、`crtsh`、`dnsdumpster`、`duckduckgo`、`hackertarget`、`shodan`、`shodanInternetDB` 等），以本机帮助为准。
`theHarvester -d <DOMAIN> -b <SOURCE> -l 10 -f <OUT>/harvester`
条件：指定被动来源查询并保存结果时使用；先用 `-l 10` 小批量确认来源可用。
作用：-d 目标域名，-b 来源简称，-l 限制返回条数，-f 同时输出 XML 与 HTML 文件到 `<OUT>/harvester.xml`、`<OUT>/harvester.html`。
`theHarvester -d <DOMAIN> -b crtsh -l 10`
条件：需要从证书透明日志（crt.sh）获取与该域名相关的证书与主机名时使用；该源可匿名调用。
作用：-b crtsh 走 CT 日志来源，-l 10 限制条数。
`theHarvester -d <DOMAIN> -b hackertarget -l 10`
条件：需要从 Hackertarget 的主机/DNS 数据获取子域时使用；该源可匿名调用。
作用：-b hackertarget 查询其主机/反向数据；启动时会读取 `/etc/theHarvester/api-keys.yaml` 中的 key 配置。
`theHarvester -d <DOMAIN> -b duckduckgo -l 10`
条件：需要搜索引擎类来源做补充检索时使用；结果受引擎反爬与配额影响，可能无输出。
作用：-b duckduckgo 走 DuckDuckGo 搜索，-l 10 限制返回条数。

## 结果可信度与限速

- 被动搜索结果对私有/不存在的域名必然为空；报告里应把「来源未返回」与「确认无资产」分开。
- 每个来源有独立配额与封禁阈值，不要连续高频调用同一来源；先用 `-l 10` 小批量确认可用性，再扩大。
- 需要 API key 的来源要先在 `/etc/theHarvester/api-keys.yaml` 配置（未配 key 时部分 DNS 类来源仍可匿名调用，如 crtsh、hackertarget）。

## 预期输出与失败分支

- 输出包含来源查询过程与结果段落，常见如 `Target`、`[+] Hosts found`、`[+] Emails found`、`[+] People found` 等；无结果时为 `No hosts found`/`No emails found`/`No people found` 或类似提示，`rc=0`。
- 来源无结果（如对私有域）或 `-b duckduckgo` 无输出，属来源侧为空，不代表目标没有资产。
- 全部来源无结果 → 换来源或先用 [资产发现组合.md](资产发现组合.md) 的字典爆破 + dnsx 验证；确认目标域名是否真实存在。
- 来源报错/超时 → 单独重试并记录时间；某些来源需要外网出口，检查 DNS 与外网连通性。
- API key 缺失 → 报告标注「该来源未执行」，不要编造结果。

## 对应检测观测

- 与目标直接相关的只有 DNS 解析类来源；搜索引擎类查询不直接命中目标日志，但会在目标侧留下少量基于域名的访问请求。
- 记录执行时间、来源名与返回条数，报告中注明结果时效（被动数据可能过期）。

## 来源与许可

- theHarvester 4.x（GPL 上游）；Kali Rolling 靶场实测（核对 4.11.1）；项目自行补写，MIT 许可。
