# H3 上游原文清单

本目录归档 H3 专题所依赖的 Suricata 配置模板与内置协议事件规则、Zeek 核心协议脚本、Community ID 与 JA3 扩展脚本及全部许可证原文，所有文件均按固定 Git 提交从 `raw.githubusercontent.com` 拉取，单文件均小于 5 MB，校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。

| 上游仓库 | 固定提交 | 许可 | 归档路径 |
| --- | --- | --- | --- |
| `OISF/suricata` | `1699232e2e7565f30823dbc2964ce0639dc382a1` | GPL-2.0 | `suricata/LICENSE`、`http-events.rules`、`tls-events.rules`、`dns-events.rules`、`suricata.yaml.in` |
| `zeek/zeek` | `13366d62d5eff903623ccc9bd00491f438098b85` | BSD-3-Clause | `zeek/COPYING`、`conn_main.zeek`、`dns_main.zeek`、`ssl_main.zeek` |
| `corelight/zeek-community-id` | `3bcf3e4ce411a60f689a24607678bedba67a6654` | BSD-3-Clause | `zeek-community-id/COPYING`、`main.zeek` |
| `salesforce/ja3` | `502cc6395811c54743b0561419d61900a6df3ff7` | BSD-3-Clause | `ja3/LICENSE.txt`、`ja3.zeek` |

合计 13 个文件（含 4 份许可证原文），全部文件均已完成 SHA-256 校验登记。

<!-- kb-navigation:start -->

- [ja3/](ja3/)
- [suricata/](suricata/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
