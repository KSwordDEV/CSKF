# Zeek 官方手册：网络监测与检测工程

本选集包含 **50 篇完整章目**，重点是生产日志分析、检测脚本、传感器健康与集群运维。原文按固定提交保存，另有 Markdown 阅读转换稿；同一章的两种格式只计一篇。索引和许可不计入篇数。

先看[来源与许可](来源与许可.md)。这是已经停止独立维护的 `zeek/zeek-docs` 仓库的历史选集，不保证与当前稳定版一致。文档仓库自己的许可为 CC BY 4.0。未运行原文命令、示例或 Zeek。

## 按生产问题阅读

- **解释一条连接及其上层行为**：[日志格式](阅读/log-formats.md) → [conn.log](阅读/logs/conn.md) → [DNS](阅读/logs/dns.md)、[HTTP](阅读/logs/http.md)、[TLS 元数据](阅读/logs/ssl.md)、[证书日志](阅读/logs/x509.md)。按正文的 uid、五元组和时间条件关联，不把看不到应用层内容直接判作流量不存在。
- **日志为什么缺失、重复或没有按预期轮转**：[日志框架](阅读/frameworks/logging.md) 的 stream/filter/writer、延迟写入和轮转章节 → [集群框架](阅读/frameworks/cluster.md) → [故障排查](阅读/troubleshooting.md)。区分采集缺口、分析状态、输出过滤和轮转行为。
- **传感器吞吐或内存异常**：[监测位置](阅读/monitoring.md) → [丢包与 reporter 日志](阅读/logs/capture-loss-and-reporter.md) → [集群部署](阅读/cluster-setup.md)、[遥测](阅读/frameworks/telemetry.md)、[脚本优化](阅读/scripting/optimization.md)。PF_RING 仅作为正文明确列出的采集方案之一，不当作所有系统的默认建议。
- **编写事件检测并保留调查证据**：[脚本基础](阅读/scripting/basics.md) → [事件跟踪](阅读/scripting/tracing-events.md) → [统计框架](阅读/frameworks/sumstats.md)、[告警框架](阅读/frameworks/notice.md)、[情报框架](阅读/frameworks/intel.md)。阈值、观察窗口和告警抑制应按实际流量核对；教程阈值不是生产基线。
- **把网络文件分析接入调查流程**：[files.log](阅读/logs/files.md) → [文件分析框架](阅读/frameworks/file-analysis.md) → [PE 日志](阅读/logs/pe.md)。文中的示例输出属于来源记录，不是本机复现。

## 完整章目

### 监测部署与日志运维（7 篇）

- [About Zeek](阅读/about.md)
- [Zeek Cluster Setup](阅读/cluster-setup.md)
- [Popular Customizations](阅读/customizations.md)
- [Zeek Log Formats and Inspection](阅读/log-formats.md)
- [Monitoring With Zeek](阅读/monitoring.md)
- [Quick Start Guide](阅读/quickstart.md)
- [Troubleshooting](阅读/troubleshooting.md)

### 生产日志分析（22 篇）

- [analyzer.log](阅读/logs/analyzer.md)
- [capture_loss.log and reporter.log](阅读/logs/capture-loss-and-reporter.md)
- [conn.log](阅读/logs/conn.md)
- [dhcp.log](阅读/logs/dhcp.md)
- [dns.log](阅读/logs/dns.md)
- [files.log](阅读/logs/files.md)
- [ftp.log](阅读/logs/ftp.md)
- [http.log](阅读/logs/http.md)
- [irc.log](阅读/logs/irc.md)
- [known_*.log and software.log](阅读/logs/known-and-software.md)
- [ldap.log and ldap_search.log](阅读/logs/ldap.md)
- [ntp.log](阅读/logs/ntp.md)
- [pe.log](阅读/logs/pe.md)
- [postgresql.log](阅读/logs/postgresql.md)
- [quic.log](阅读/logs/quic.md)
- [rdp.log](阅读/logs/rdp.md)
- [SMB Logs (plus DCE-RPC, Kerberos, NTLM)](阅读/logs/smb.md)
- [smtp.log](阅读/logs/smtp.md)
- [ssh.log](阅读/logs/ssh.md)
- [ssl.log](阅读/logs/ssl.md)
- [weird.log and notice.log](阅读/logs/weird-and-notice.md)
- [x509.log](阅读/logs/x509.md)

### 检测工程框架（14 篇）

- [Broker Communication Framework](阅读/frameworks/broker.md)
- [Cluster Framework](阅读/frameworks/cluster.md)
- [Configuration Framework](阅读/frameworks/configuration.md)
- [File Analysis Framework](阅读/frameworks/file-analysis.md)
- [Input Framework](阅读/frameworks/input.md)
- [Intelligence Framework](阅读/frameworks/intel.md)
- [Logging Framework](阅读/frameworks/logging.md)
- [Management Framework](阅读/frameworks/management.md)
- [Notice Framework](阅读/frameworks/notice.md)
- [Packet Analysis](阅读/frameworks/packet-analysis.md)
- [Storage Framework](阅读/frameworks/storage.md)
- [Summary Statistics](阅读/frameworks/sumstats.md)
- [Supervisor Framework](阅读/frameworks/supervisor.md)
- [Telemetry Framework](阅读/frameworks/telemetry.md)

### Zeek 检测脚本（6 篇）

- [The Basics](阅读/scripting/basics.md)
- [Use of conn_id_ctx](阅读/scripting/conn-id-ctx.md)
- [Event Groups](阅读/scripting/event-groups.md)
- [Script Optimization](阅读/scripting/optimization.md)
- [Tracing Events](阅读/scripting/tracing-events.md)
- [Finding Potential Usage Errors](阅读/scripting/usage.md)

### PF_RING 采集配置（1 篇）

- [PF_RING Setup Guide](阅读/cluster/pf_ring.md)

## 原图、源码与边界

- [15 件原图及章内用途](图件说明.md)。
- [配套示例与配置](配套示例.md)：62 份 Zeek 源码、1 份 C++ 示例、3 份 INI、10 份来源终端记录和1 份 JSONL 输入数据。
- [上游原文件校验清单](原文校验.sha256)：146 件原文件，2,110,992 字节。每件均重新取得并核对字节及 SHA-256。清单路径相对清单所在目录，均带 `上游原文/` 前缀。
- [原始 RST 与配套资源](上游原文/)。阅读稿包含完整正文及所引用源码的完整展开；原文原字节未改动。外链、PCAP 和全量 API 参考未作离线镜像。

未收 TLS 解密、密码破解或保护绕过、密钥提取、签名伪造以及隐蔽隧道规避载荷实现。TLS 相关收录限被动日志、字段与安全配置。全部材料只保存，不运行。

## 来源

The Zeek Project，`zeek/zeek-docs`；固定提交 `a30a11fb6da620d61a8722d57a7f4ae8a73566f8`；取得时间 2026-12-20；文档许可 CC BY 4.0。许可原文、署名、转换说明与版本限制见[来源与许可](来源与许可.md)。本页为本库补写。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/)
- [阅读/](阅读/README.md)
- [图件说明.md](图件说明.md)
- [来源与许可.md](来源与许可.md)
- [配套示例.md](配套示例.md)

<!-- kb-navigation:end -->
