# subfinder 子域枚举（R-SCN-12）

- 适用系统与版本：Kali Linux；subfinder v2.17.0；`run3.txt:19-46`、`run9.txt:34-64`。
- 前提：仅枚举授权域名；被动数据源需要外网可达，带 `*` 的来源需要 API key。
- 占位符：`<DOMAIN>`、`<OUT>`。
- 证据状态：靶场实测（`work/redteam/lab-20261233/`，`run3.txt`、`run4.txt`、`run9.txt`）。

## 列出数据源与查看配置

```bash
subfinder -ls
cat ~/.config/subfinder/provider-config.yaml
```

实测（`run3.txt:19-39`、`run9.txt:34-64`）：`-ls` 列出 54 个来源，带 `*` 的需 key（如 `alienvault *`、`bevigil *`）；配置路径 `/home/WangWei-CM/.config/subfinder/provider-config.yaml`，当前所有条目为空列表（`alienvault: []`、`bevigil: []`、`bufferover: []` 等，`run9.txt:34-64`）。

## 枚举与结果校验

```bash
# 静默单源模式（默认只查无 key 的源）
subfinder -d <DOMAIN> -silent -timeout 5
# -all 使用全部来源（仍需 key 的源才生效）
subfinder -d <DOMAIN> -all -timeout 5
# 去重并挑出唯一名字
subfinder -d <DOMAIN> -all -silent -timeout 5 | sort -u > <OUT>/subs.txt
# 用 dnsx 验证哪些能解析（本地解析器）
dnsx -l <OUT>/subs.txt -a -resp -silent -r <RESOLVER>
```

实测（`run3.txt:17-18`）：不 enabled 的默认 `-d lab.local -silent` 无输出（`subfinder_rc=0`）。`-all` 时从互联网被动源返回 18 个子域（`Found 18 subdomains for lab.local in 7 seconds 831 milliseconds`，`run3.txt:40-46`）；完整列表见 `run4.txt:16-35`（`mirage/architect/clienta/construct/db-2/morpheus/niobe/ora-xe-18c/m1/morpheus.ilo/tank.ilo/trinity.ilo/zion/db-1/dozer/tank/trinity/web-2/beheer-linux.lab.local`）。这些名字用本地 BIND 解析全部 0 个可解析（`run4.txt:37-38`，`resolvable_count=0`），说明被动源对不存在/私有域名的结果不可信。

## 失败输出与下一分支

- 无输出、`rc=0` → 换 `-all`、检查网络与 DNS，确认不是域名本身不存在；用 `-v` 查看哪些源失败。
- 结果全不可解析 → 不直接当资产；先 `dnsx`/`dig` 对权威 DNS 校验，必要时做区域传送检查（见 [资产发现组合.md](资产发现组合.md)）。
- 需要更快/更全 → 配好 API key 或用 [theHarvester.md](theHarvester.md) 的其它来源；不要绕过授权。

## 对应检测观测

- 被动源查询不会直接命中目标 DNS 日志；但后续校验若用域名权威服务器或递归解析，会产生大量 NXDOMAIN 查询。
- 汇总 `timestamp` 与来源数量便于报告中说明「被动数据时效」。

## 来源与许可

- subfinder v2.17.0（ProjectDiscovery，MIT）；项目自行补写，许可 MIT。原始输出：`work/redteam/lab-20261233/run3.txt`、`run4.txt`、`run9.txt`。
