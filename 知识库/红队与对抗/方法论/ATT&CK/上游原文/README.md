# 上游原文说明：Defense Impairment 战术专题索引

本目录为 [DefenseImpairment索引.md](../DefenseImpairment索引.md) 的上游原文归档，取得日期 2026-12-24。归档只含纯文本元数据与官方 HTML 页面，逐字节未改动；校验见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)（23 个文件，按 `<sha256>  <相对路径>` 两空格分隔）。

## 固定版本与许可

- 结构化数据上游：<https://github.com/mitre-attack/attack-stix-data>，标签 `v20.2`（ATT&CK 企业版 20.2），提交 `1a83e72713353005cd271abcf6a7ff18dae2e80f`。许可：MITRE ATT&CK 许可（`ATT&CK-STIX/LICENSE.txt`，1,354 字节，要求复现 MITRE 版权与许可声明）。**独立归档，不并入自写 MIT 内容。**
- 官方公开文档：<https://attack.mitre.org/>，取得时间 2026-12-24，按同站点 MITRE ATT&CK 许可使用，**独立归档，不并入自写 MIT 内容**。页面路径为 `文档/<ID>.html`，原始 URL 形如 `https://attack.mitre.org/techniques/<ID>/`（战术 `TA0112` 为 `https://attack.mitre.org/tactics/TA0112/`）；子技术用 `/` 分隔，如 `https://attack.mitre.org/techniques/T1685/001/`。
- 排除说明：`enterprise-attack/enterprise-attack.json` 在 v20.2 为 55,674,127 字节（>5 MB），按单文件上限未复制；正文中的技术 ID、名称、描述与战术归属均从上述固定提交的同名 STIX 文件静态读取并摘录，附文件相对路径与对象类型。

## 文件说明

| 相对路径 | 用途 |
| --- | --- |
| `ATT&CK-STIX/LICENSE.txt`、`README.md`、`USAGE.md`、`index.md` | MITRE ATT&CK 许可、版本与使用说明。 |
| `文档/TA0112.html` | Defense Impairment 战术页（TA0112）。 |
| `文档/T1562.html` | 63 字节重定向存根，记录旧 `T1562` 已重定向至 `T1685`。 |
| `文档/T1685.html`、`T1685.001.html`–`T1685.007.html` | Disable or Modify Tools 及其 7 项子技术页面（事件日志、云日志、工具 UI、Linux 审计、清除 Windows/Linux/macOS 日志、自主防御）。 |
| `文档/T1686.html`、`T1686.001.html`–`T1686.003.html` | Disable or Modify System Firewall 及云防火墙、网络设备防火墙、Windows 主机防火墙子技术页面。 |
| `文档/T1687.html`、`T1688.html`、`T1689.html`、`T1690.html` | 利用防御组件漏洞、安全模式启动、降级攻击、阻止命令历史记录页面。 |
| `文档/T1490.html` | Inhibit System Recovery（Impact 战术下的备份/恢复削弱相邻技术）页面。 |

## 校验与限制

- 复验：在本目录执行 `sha256sum -c SHA256SUMS.txt`；克隆目录 `git -C <克隆目录> describe --tags --exact-match` 应为 `v20.2`，`git -C <克隆目录> rev-parse HEAD` 应为上述提交号。
- 页面为 2026-12-24 抓取的静态 HTML，未执行页面脚本或联网复核后续版本；技术 ID 以固定提交 v20.2 的 STIX 对象为准，旧版本库内文档若引用 `T1562.*` 需按本索引核对迁移关系。
