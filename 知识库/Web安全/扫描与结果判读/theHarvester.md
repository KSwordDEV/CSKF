# theHarvester 信息收集（R-SCN-16）

- 适用系统与版本：Kali Linux；theHarvester 4.11.1；`run3.txt:69-77`、`run4.txt:1-2`、`run8.txt:37-79`。
- 前提：作者/域名在授权范围内；外网来源受 API key 与配额限制。
- 占位符：`<DOMAIN>`、`<SOURCE>`、`<OUT>`。
- 证据状态：靶场实测（`work/redteam/lab-20261233/`，`run3.txt`、`run4.txt`、`run8.txt`）。

## 来源列表与基本用法

```bash
# 查看可用来源
theHarvester -h
# 单来源查询，限制返回条数
theHarvester -d <DOMAIN> -b crtsh -l 10
theHarvester -d <DOMAIN> -b hackertarget -l 10
theHarvester -d <DOMAIN> -b duckduckgo -l 10
```

实测（`run3.txt:70-77`、`run8.txt:71-79`）：`-b/--source` 列表包含 `baidu, bevigil, bitbucket, brave, bufferoverun, builtwith, censys, certspotter, chaos, commoncrawl, criminalip, crtsh, dehashed, dnsdumpster, duckduckgo, ... shodan, shodanInternetDB` 等。`-b hackertarget` 启动时读取 `/etc/theHarvester/api-keys.yaml`（`run8.txt:54-70`）；`-b crtsh` 和 `-b hackertarget` 对 `lab.local` 都是 `No IPs found / No emails found / No people found / No hosts found`，`rc=0`（`run8.txt:37-70`）；`-b duckduckgo` 无输出（`run4.txt:1`、`run3.txt:69`）。

## 结果可信度与限速

- 被动搜索结果对私有/不存在的域名必然为空（`run8.txt:37-70`）；报告里应把「来源未返回」与「确认无资产」分开。
- 每个来源有独立配额与封禁阈值，不要连续高频调用同一来源；先用 `-l 10` 小批量确认可用性，再扩大。
- 需要 API key 的来源要先在 `/etc/theHarvester/api-keys.yaml` 配置（本机未配 key 时 crtsh/hackertarget 仍可匿名调用）。

## 失败输出与下一分支

- 全部来源无结果 → 换来源或先用 [资产发现组合.md](资产发现组合.md) 的字典爆破 + dnsx 验证；确认目标域名是否真实存在。
- 来源报错/超时 → 单独重试并记录时间；某些来源需要外网出口，检查 DNS 与外网连通性。
- API key 缺失 → 报告标注「该来源未执行」，不要编造结果。

## 对应检测观测

- 与目标直接相关的只有 DNS 解析类来源；搜索引擎类查询不直接命中目标日志，但会在目标侧留下少量基于域名的访问请求。
- 记录执行时间、来源名与返回条数，报告中注明结果时效（被动数据可能过期）。

## 来源与许可

- theHarvester 4.11.1（GPL 上游）；项目自行补写，许可 MIT。原始输出：`work/redteam/lab-20261233/run3.txt`、`run4.txt`、`run8.txt`。
