# 上游原文说明：Sigma 外传与通道观测规则

- 规则来源：<https://github.com/SigmaHQ/sigma>，固定提交 `7e5653f48a85fd2e12f79f2ead7451776e49dce0`，取得时间 2026-12-24（`git clone --depth 1`）。
- 许可文本来源：<https://github.com/SigmaHQ/Detection-Rule-License>，提交 `bcbdc605172d00390572cd774ba395ec9e975dfc`。
- 许可：规则采用 **Detection Rule License (DRL) 1.1**（见 [LICENSE.SigmaHQ](LICENSE.SigmaHQ) 与 [LICENSE.Detection.Rules.md](LICENSE.Detection.Rules.md)）。**非 MIT 许可：独立归档，不并入自写 MIT 内容**。分享或基于规则匹配生成告警消息时须按 DRL 1.1 保留 `author` 署名、规则链接与 DRL 说明。
- 校验：`SHA256SUMS.txt` 覆盖 4 条规则与 2 份许可文本。

## 文件说明

- `rules/network/dns/net_dns_susp_b64_queries.yml`：DNS 查询含 `==.` 的 Base64 填充特征（`category: dns`；tags `attack.t1048.003`、`attack.t1071.004`）。
- `rules/linux/process_creation/proc_creation_lnx_susp_curl_fileupload.yml`：curl 上传参数检测（`product: linux`, `category: process_creation`；tags `attack.t1567`、`attack.t1105`；含 `localhost`/`127.0.0.1` 过滤段与误报说明）。
- `rules/web/proxy_generic/proxy_ua_rclone.yml`：代理日志中 rclone User-Agent（`category: proxy`；tag `attack.t1567.002`，字段 `c-useragent`）。
- `rules/linux/auditd/execve/lnx_auditd_data_exfil_wget.yml`：Linux auditd `execve` 中 wget 数据外传命令检测（tags `attack.exfiltration`、`attack.t1048` 等，详见文件）。
