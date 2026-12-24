# 上游原文说明：侦察与资产发现方法

本目录为 [README.md](../README.md) 的上游原文归档，取得日期 2026-12-24。归档只含纯文本源码、许可与官方 HTML 文档，逐字节未改动；校验见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)（15 个文件，按 `<sha256>  <相对路径>` 两空格分隔）。

## 固定版本与许可

- 被动子域发现：<https://github.com/projectdiscovery/subfinder>，提交 `2b99ab6f610332cf14606396a3518fe529c24346`（`git clone --depth 1` 默认分支 HEAD，日期 2026-12-24）。许可：MIT，`subfinder/LICENSE.md`（1,079 字节）。
- 攻击面映射：<https://github.com/OWASP/Amass>，标签 `v5.1.3`，提交 `a284d25a890cbb561a53410080a3fd96bbaa7312`（`git clone --branch v5.1.3 --depth 1`）。许可：Apache License 2.0，`Amass/LICENSE`（11,419 字节）。**独立归档，不并入自写 MIT 内容。**
- 官方 Nmap 文档（Nmap Project，取得 2026-12-24，按 Nmap Public Source License/文档许可使用，**独立归档，不并入自写 MIT 内容**）：
  - <https://nmap.org/book/man-host-discovery.html> → `文档/nmap-host-discovery.html`
  - <https://nmap.org/book/man-port-scanning-techniques.html> → `文档/nmap-port-scanning-techniques.html`
  - <https://nmap.org/book/man-version-detection.html> → `文档/nmap-version-detection.html`

## 文件说明

| 相对路径 | 用途 |
| --- | --- |
| `subfinder/LICENSE.md`、`subfinder/README.md` | MIT 许可与被动源清单/用法说明。 |
| `subfinder/pkg/runner/enumerate.go` | `EnumerateSingleDomainWithCtx`：`uniqueMap` 去重、`sourceMap` 来源集合、`skippedCounts`、`wildcard` 标记与过滤统计。 |
| `subfinder/pkg/runner/outputter.go` | `writeSourceHostEntries` / `WriteHost` 的按来源写出与去重格式。 |
| `subfinder/pkg/passive/sources.go` | 被动数据源注册表与默认源选择。 |
| `subfinder/pkg/subscraping/types.go` | `Source` 接口、`Statistics`、`KeyRequirement` 与 `Result` 结构，用于来源分类与置信度记录。 |
| `Amass/LICENSE` | Apache-2.0 许可原文。 |
| `Amass/config/config.go` | `Scope`（Domains/IP/ASNs/CIDRs/Ports/Blacklist）、`NewConfig` 默认值（含 `DefaultTransformations{TTL:1440, Confidence:50, Priority:5}`）与 `CheckSettings` 约束。 |
| `Amass/config/transform.go` | `Transformation{Priority, Confidence, Exclude, TTL}` 与 `loadTransformSettings` 的置信度/TTL 回退规则。 |
| `Amass/config/datasrcs.go` | `DataSource`/`Credentials` 配置结构，用于数据源凭据与 TTL 记录。 |
| `Amass/config/scope.go` | 域名/IP/CIDR/ASN 范围判定与包含/排除逻辑。 |
| `Amass/config/resolvers.go` | 解析器配置与 QPS 约束。 |
| `文档/nmap-*.html` | 主机发现、端口扫描技术与服务/版本识别的官方参数与判定原文。 |

## 校验与限制

- 复验：在本目录执行 `sha256sum -c SHA256SUMS.txt`；克隆目录 `git -C <克隆目录> rev-parse HEAD` 应与上述提交号一致，`git -C <Amass 克隆目录> describe --tags --exact-match` 应为 `v5.1.3`。
- 未安装、运行 subfinder/Amass/Nmap，未对任何真实域名或 IP 发起主动探测；所有流程、去重字段与置信度矩阵均为静态摘录与推导，正文不写真实目标与实测结果。
