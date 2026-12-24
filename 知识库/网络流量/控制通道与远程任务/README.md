# 控制通道与远程任务（C2）

本目录归档公开红队框架 Sliver、Apache Caldera 及其 Stockpile 插件的上游文档、配置与选定源码，并附本库整理的中文导读。所有材料用于离线学习、部署审查与检测对照；**未在本机运行服务器、植入体、agent 或载荷**。

## 本库整理（先读）

- [Sliver 架构、C2 通信与配置拆解](Sliver架构与C2配置拆解.md)：组件与信任边界、`server.yaml` 与操作员 profile、默认 HTTP C2 配置、nonce/编码器解析、mTLS 帧格式、DNS C2 编码与分片、高级选项、审计记录。
- [Caldera 能力链、接触点与 adversary 配置注释](Caldera能力链与adversary配置注释.md)：默认接触点配置、HTTP 心跳与指令下发代码、`agents.yml`、ability YAML 字段与 Ragdoll 示例、adversary 的 `atomic_ordering`、atomic planner、link 状态与事实规则。
- [控制通道的审计、隔离、可停止性与检测关联](控制通道审计隔离与停止条件.md)：两套框架的日志范围、管理面与出站路径、由重试上限/心跳/规划循环/超时状态决定的停止行为，以及与本库检测资料的对应表。
- [外传通道矩阵](外传通道矩阵.md)：DNS、HTTP/HTTPS、云存储、消息队列/SaaS、USB 与离线介质的「通道 × 观测点 × 可用日志/盲区 × 检测判据」矩阵，含分块、加密、限速、审批、USB 设备控制与离线介质维度，与 D15/D16 检测映射互链；仅限授权靶场与自备数据。

## 上游原文

上游文件按原相对路径保存在三个来源目录，原文未改写；`Sliver/docs/sliver-docs/pages/` 文档中的 `/docs?name=...` 站内链接与 `/images/...` 图片未下载，离线跳转请用上方导读或直接打开对应文件。

| 来源 | 固定提交 | 目录 | 选定的主要内容 |
| --- | --- | --- | --- |
| BishopFox/sliver | `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819` | [Sliver/](Sliver/README.md) | `docs/sliver-docs/pages/docs/md/` 全部文档页（45 篇）与 `tutorials/md/`（7 篇）；`server/c2/` 监听器与 profile 源码、`server/configs/http-c2.go`、`server/configs/server.go`、`server/transport/mtls.go`、`protobuf/` 的 commonpb/dnspb/sliverpb `.proto` 定义、`client/command/c2profiles/` 与 `LICENSE` |
| mitre/caldera（归属已迁至 Apache Caldera） | `c6de8f6ae31e4913e7fe7903cf04e6923bb0296b` | [Caldera/](Caldera/README.md) | `README.md`、`LICENSE`、`NOTICE`、`.gitmodules`、`conf/default.yml`、`conf/agents.yml`、`conf/payloads.yml`、`app/contacts/` 各接触点、`app/objects/` 与 `secondclass/` 的 ability/adversary/link/requirement、`app/planners/atomic.py`、`app/service/contact_svc.py`、`app/service/planning_svc.py`、`app/utility/rule_set.py` |
| mitre/stockpile | `996ec41cd1c5d1c7cc09e620fc55dabe5aefd9cc` | [Stockpile/](Stockpile/README.md) | `LICENSE`、`README.md`、`VERSION.txt`、`conf/default.yml`、`data/abilities/` 全部 11 个战术目录共 209 个能力 YAML、`data/adversaries/`（含 `packs/`）27 个 adversary YAML、`data/planners/`（5）、`data/sources/`（3）、`data/payloads/` 描述 YAML（1）、`app/planners/`、`app/requirements/`、`app/stockpile_svc.py` |

常用直接入口：

- Sliver：[Architecture.md](Sliver/docs/sliver-docs/pages/docs/md/Architecture.md)、[HTTPS C2.md](Sliver/docs/sliver-docs/pages/docs/md/HTTPS%20C2.md)、[DNS C2.md](Sliver/docs/sliver-docs/pages/docs/md/DNS%20C2.md)、[mTLS C2.md](Sliver/docs/sliver-docs/pages/docs/md/mTLS%20C2.md)、[Configuration Files.md](Sliver/docs/sliver-docs/pages/docs/md/Configuration%20Files.md)、[C2 Profiles and configuration 教程](Sliver/docs/sliver-docs/pages/tutorials/md/3%20-%20C2%20Profiles%20and%20configuration.md)、[Audit Log.md](Sliver/docs/sliver-docs/pages/docs/md/Audit%20Log.md)、[server/configs/http-c2.go](Sliver/server/configs/http-c2.go)、[server/c2/http.go](Sliver/server/c2/http.go)。
- Caldera：[conf/default.yml](Caldera/conf/default.yml)、[conf/agents.yml](Caldera/conf/agents.yml)、[contact_http.py](Caldera/app/contacts/contact_http.py)、[contact_dns.py](Caldera/app/contacts/contact_dns.py)、[contact_svc.py](Caldera/app/service/contact_svc.py)、[c_ability.py](Caldera/app/objects/c_ability.py)、[c_adversary.py](Caldera/app/objects/c_adversary.py)、[atomic.py](Caldera/app/planners/atomic.py)。
- Stockpile：[command-and-control 能力目录](Stockpile/data/abilities/command-and-control/0ab383be-b819-41bf-91b9-1bd4404d83bf.yml)（Ragdoll 等 5 个）、[Worm adversary](Stockpile/data/adversaries/78e7504d-968f-477d-8806-4d6c04b94431.yml)、[Exfil Operation 事实模板](Stockpile/data/sources/2ccb822c-088a-4664-8976-91be8879bc1d.yml)、[payload 清单](Stockpile/data/payloads/70632d81-bb39-40dd-bfba-cfd1f8196eb6.yml)。

## 校验与来源说明

- [校验清单.sha256](校验清单.sha256)：`Sliver/`、`Caldera/`、`Stockpile/` 下全部 389 个文件的 SHA-256，路径相对本目录，取得日期 2026-12-20。可用 `sha256sum -c 校验清单.sha256` 核对。
- 发布者、仓库地址、许可要点、选定与排除范围见 [控制通道与远程任务来源说明](../../参考资料/来源说明/红队与对抗/控制通道与远程任务.md)。

## 库内相关检测资料

以下资料不是针对本目录工具的专用规则或实测结果，读法与适用条件见 [控制通道审计隔离与停止条件.md](控制通道审计隔离与停止条件.md) 第四节：

- Sigma：[Sigma 规则说明](../../检测响应/Sigma规则/README.md)、[SigmaHQ 原文规则库](../../检测响应/Sigma规则/跨平台日志检测规则-SigmaHQ/README.md)；C2/隧道相关规则示例 [lnx_auditd_susp_c2_commands.yml](../../检测响应/Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/linux/auditd/lnx_auditd_susp_c2_commands.yml)、[win_security_cobaltstrike_service_installs.yml](../../检测响应/Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/windows/builtin/security/win_security_cobaltstrike_service_installs.yml)、[win_security_rdp_reverse_tunnel.yml](../../检测响应/Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/windows/builtin/security/win_security_rdp_reverse_tunnel.yml)；字段与规则写法 [为 4688 PowerShell 筛选规则写清 Sigma 字段前提](../../检测响应/Sigma规则/为%204688%20PowerShell%20筛选规则写清%20Sigma%20字段前提.md)、[为 System 7045 写服务路径候选规则](../../检测响应/Sigma规则/为%20System%207045%20写服务路径候选规则.md)、[按主机统计五分钟内的服务路径候选事件](../../检测响应/Sigma规则/按主机统计五分钟内的服务路径候选事件.md)。
- 流量侧：[Suricata 流量检测](../../检测响应/Suricata流量检测/README.md)、[Suricata 官方手册：规则语法与测试导读](../../检测响应/网络入侵检测/Suricata官方手册/规则语法与测试导读.md)、[EVE、文件与告警导读](../../检测响应/网络入侵检测/Suricata官方手册/EVE、文件与告警导读.md)；Zeek [隧道与封装](../../网络流量/Zeek日志/Zeek隧道与封装/说明.md)、[HTTP 请求响应字段](../../网络流量/Zeek日志/ZeekHTTP请求响应字段/说明.md)、[连接方向与计数](../../网络流量/Zeek日志/Zeek连接方向与计数/说明.md)、[抓包丢失与引擎状态](../../网络流量/Zeek日志/Zeek抓包丢失与引擎状态/说明.md)；DNS 读法 [用 TShark 导出 DNS 查询名与查询类型](../../网络流量/DNS解析/用%20TShark%20导出%20DNS%20查询名与查询类型.md)、[区分 DNS NXDOMAIN 响应与未见响应](../../网络流量/DNS解析/区分%20DNS%20NXDOMAIN%20响应与未见响应.md)、[用 Zeek uid 回查同一连接的 DNS 事务](../../网络流量/DNS解析/用%20Zeek%20uid%20回查同一连接的%20DNS%20事务.md)。
- 主机与响应：[Sysmon 日志采集](../../检测响应/Sysmon日志采集/README.md)、[Wazuh 检测工程](../../检测响应/Wazuh检测工程/README.md)、[事件响应](../../检测响应/事件响应/README.md)、[威胁狩猎](../../检测响应/威胁狩猎/README.md)。

## 使用边界

- 仅做学习归档与静态整理；不提供运行步骤，本文档与脚本不启动服务器、不生成或执行植入体、载荷与探测。
- Sliver 上游为 GPL-3.0，Caldera 与 Stockpile 为 Apache-2.0；再分发代码或修改版本时分别遵守对应许可与署名要求，原文与 `LICENSE`/`NOTICE` 保持原样。
- `Caldera/conf/default.yml`、`conf/agents.yml` 与 Stockpile 能力/Source YAML 中出现的口令、key 与 `#{...}` 变量均为上游演示值或待填占位符，不是本库提供的可用凭据。

<!-- kb-navigation:start -->

- [C2流量与协议特征/](C2流量与协议特征/README.md)
- [Caldera/](Caldera/README.md)
- [Emp3r0r源码架构/](Emp3r0r源码架构/README.md)
- [Merlin源码架构/](Merlin源码架构/README.md)
- [Sliver/](Sliver/README.md)
- [Sliver源码架构/](Sliver源码架构/README.md)
- [Stockpile/](Stockpile/README.md)
- [代码卡/](代码卡/README.md)
- [命令卡/](命令卡/README.md)
- [开源C2框架架构/](开源C2框架架构/README.md)
- [Caldera能力链与adversary配置注释.md](Caldera能力链与adversary配置注释.md)
- [Sliver架构与C2配置拆解.md](Sliver架构与C2配置拆解.md)
- [外传通道矩阵.md](外传通道矩阵.md)
- [控制通道审计隔离与停止条件.md](控制通道审计隔离与停止条件.md)

<!-- kb-navigation:end -->
