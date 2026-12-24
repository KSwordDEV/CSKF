# 上游原文归档说明：工控上位机/工程站宿主与迁移风险公开复盘

本目录保存 [上位机与迁移风险.md](../上位机与迁移风险.md) 引用与核对的 CISA 公开通报 HTML 与 MITRE CTI（STIX 2.1）情报对象 JSON 及许可原件。HTML 与 JSON 均按原字节复制，未做删节或改写。取得时间统一为 **2026-12-24**，仅作离线静态摘录与来源核对。

- 安全与脱敏边界：CISA HTML 原文内含历史 IOC IP、域名（带 `[.]` 去活化写法）与 YARA/哈希样本；本知识库自写主文档**只摘录宿主行为、版本、凭据与备份残留、分区与防护建议**，不转发真实外部 IOC 地址，也不针对任何第三方部署给出攻击步骤。所有测试与命令核对仅限隔离授权环境。
- 证据状态：`来源报告`（CISA 通报内容）与 `静态摘录`（MITRE CTI STIX 对象字段）。未在工控靶场或生产宿主上复现恶意软件行为。
- 版权与分发边界：
  - CISA 通报为美国政府机构公开发布材料（版权归美国政府或按页面标注；保留原始页面与出处，仅作离线核对，CISA 名称/徽标不作背书使用）；
  - `mitre-cti` 采用 MITRE ATT&CK License（完整条款见 `mitre-cti/LICENSE.txt`，含 ATT&CK 与 CAPEC 许可段；非 MIT 许可证，要求复制时保留 MITRE 版权声明与许可文本）。
  按要求：**MITRE CTI 与上述材料独立归档，不并入自写 MIT 内容**。
  - MITRE 要求的版权标注原文（摘自 `mitre-cti/LICENSE.txt`）：`© 2026 The MITRE Corporation. This work is reproduced and distributed with the permission of The MITRE Corporation.`

## 来源 URL、固定版本与许可

| 目录或文件 | 上游来源与 URL | 固定 commit / 通报编号与日期 | 许可 | 文件数 |
| --- | --- | --- | --- | --- |
| `mitre-cti/` | mitre/cti，<https://github.com/mitre/cti> | 分支 `master`，commit `136ba750978a18886b2b64903ee4190d8472b910` | MITRE ATT&CK License（`mitre-cti/LICENSE.txt`） | 4 个 STIX JSON（另附 `LICENSE.txt`） |
| `cisa_icsa-10-238-01b_stuxnet.html` | <https://www.cisa.gov/news-events/ics-advisories/icsa-10-238-01b> | ICSA-10-238-01B（Stuxnet Malware Mitigation，Update B，2010-08 初发后更新） | CISA 公开通报 | 1 |
| `cisa_ta17-163a_crashoverride.html` | <https://www.cisa.gov/news-events/alerts/2017/06/12/crashoverride-malware> | TA17-163A（CrashOverride Malware，2017-06-12） | CISA 公开通报 | 1 |
| `cisa_aa22-103a_incontroller.html` | <https://www.cisa.gov/news-events/cybersecurity-advisories/aa22-103a> | AA22-103A（APT Cyber Tools Targeting ICS/SCADA Devices，2022-04-13） | CISA 公开通报 | 1 |
| `cisa_aa20-296a_dragonfly.html` | <https://www.cisa.gov/news-events/cybersecurity-advisories/aa20-296a> | AA20-296A（Russian State-Sponsored APT Actor Compromises U.S. Government Targets，页面列 2020-10 发布及后续 12-01 更新修订引用） | CISA 公开通报 | 1 |

## 各文件说明与关键内容位置

| 归档相对路径 | 类型与标识 | 本批主文档引用的具体材料 |
| --- | --- | --- |
| `cisa_icsa-10-238-01b_stuxnet.html` | CISA ICS 通报 HTML，`ICSA-10-238-01B` | 受影响环境为 Siemens SIMATIC WinCC / STEP 7 宿主；USB 为传播入口之一，亦可经网络共享与 SQL 数据库传播；引用 MS10-046（USB/快捷方式相关补丁说明）与 MS10-061（Print Spooler Service RCE 2347290，页面引用 Microsoft 称该漏洞在 Windows XP 评级 Critical 并用于内网传播）及 MS10-046b / MS10-061c 日期表述；本地提权漏洞影响 XP 及 Vista/Win7/Server 2008/R2 的不同平台说明；清理工具 SysClean 后仍可能残留「new files, modified files (including WinCC project files), registry changes, and new or modified database tables」 |
| `cisa_ta17-163a_crashoverride.html` | CISA Alert HTML，`TA17-163A` | 经串口影响现场设备、用包括 OPC 在内的多种协议扫描测绘 ICS 环境；YARA 字符串含 `104.dll`/`61850.dll`/`OPCClientDemo.dll` 等协议组件名（仅作行为特征说明）；防护段指出数据库服务器与 HMI 等静态系统适合应用白名单（AWL）；凭据建议「implement separate credentials for corporate and control network zones and store them in separate trust stores」及「never share Active Directory」（另含企业域与工控信任隔离建议）；备份建议包含 `Server gold images`、`ICS Workstation gold configurations`、`Engineering workstation images`、`PLC/RTU configurations`、凭据与配置信息、离线安装介质副本 |
| `cisa_aa22-103a_incontroller.html` | CISA Advisory HTML，`AA22-103A` | 初始访问后工具针对 Schneider Electric / OMRON PLC 与 OPC UA 服务器；明确攻击者可攻陷「Windows-based engineering workstations, which may be present in information technology (IT) or OT environments」，通过安装并利用已知漏洞的 ASRock 签名主板驱动 `AsrDrv103.sys`（利用 `CVE-2020-15368`）在内核执行代码，实现 IT/OT 内横向移动与提权；OPC UA 模块使用默认或先前窃取的凭据连接并读取结构/可能写标签值；UDP 27127 组播发现说明（原文明注该端口为工程站正常 PLC 发现扫描，命中本身不必然恶意）；防护段建议 OPC UA 应用认证与显式信任列表、安全保存证书私钥与用户口令、离线已知良好备份 |
| `cisa_aa20-296a_dragonfly.html` | CISA Advisory HTML，`AA20-296A` | 获取用户与管理员凭据用于初始访问、内网横向与高价值资产定位；提及配置接收被盗 NTLM 凭据的外部接收端并建议监控 SMB/WebDAV 外发（自写文档不复述其 IOC 地址）、Kerberos TGT 重置条件；AD 域控失陷后（如 CVE-2020-1472 情形）双重重置密码、旧林重建与「creative destruction」迁移段——用于说明遗留目录信任桥接与迁移期不能简单把旧域宿主直接并入新林的风险 |
| `mitre-cti/intrusion-set/intrusion-set--1c63d4ec-0a75-4daa-b1df-0d11af3d3cc1.json` | STIX 2.1 `intrusion-set`，`external_id: G0035`（Dragonfly） | `name: "Dragonfly"`，别名含 Energetic Bear、Berserk Bear、Crouching Yeti 等；描述引用 DOJ 2022-03、UK GOV FSB Factsheet 2022-04 等来源，活动可追溯至至少 2010 年；`external_references` 含 `https://attack.mitre.org/groups/G0035` 及 CISA AA20-296A 引用条目 |
| `mitre-cti/intrusion-set/intrusion-set--76d59913-1d24-4992-a8ac-05a3eb093f71.json` | STIX 2.1 `intrusion-set`，`external_id: G0074`（Dragonfly 2.0） | `name: "Dragonfly 2.0"`，描述自 2015 年 12 月起针对政府与多个美国关键基础设施部门，引用 US-CERT TA18-074A、Symantec 2017 报告；`external_references` 含 `https://attack.mitre.org/groups/G0074` |
| `mitre-cti/malware/malware--088f1d6e-0783-47c6-9923-9c79b2af43d4.json` | STIX 2.1 `malware`，`external_id: S0603`（Stuxnet） | `name: "Stuxnet"`，描述称其为首个公开报告的专门针对工业控制设备设计的恶意软件，使用多个零日漏洞、Windows rootkit 与网络感染例程；`external_references` 含 `https://attack.mitre.org/software/S0603`、ICSA-10-272-01、Falliere/O Murchu/Chien 2011 Dossier v1.4 等 |
| `mitre-cti/malware/malware--1d8dccb3-e779-4702-aeb1-6627a22cc585.json` | STIX 2.1 `malware`，`external_id: S1004`（Industroyer） | `name: "Industroyer"`，`external_id` 为 `S1004`（而历史 `url` 字段仍指向旧 ICS ATT&CK `.../Software/S0001` 路径，引用时以 `external_id` 为准并在正文说明）；引用 ESET 2017 `Win32/Industroyer`、Dragos `CrashOverride` 与 CISA TA17-163A |

## 已知缺口与排除范围

- 上述 4 个 STIX JSON 文件各只包含 1 个顶层对象（`intrusion-set` 或 `malware`），不含 `relationship`（`uses`）对象或完整 `attack-pattern` 列表；因此本批主文档不把这些 JSON 当作具体 ATT&CK 子技术编号来源，ATT&CK ID 仅写有把握的通用企业 ATT&CK 技术，其余标「写卡时核对」。
- CISA HTML 页面含 YARA 规则中的样本哈希、外部 IOC 域名/IP 与压缩包文件名等；本次未单独剥离或另存 IOC 清单，离线核对直接查上述 HTML 原文即可，主文档不重复任何公网 IOC。
- 未归档 `ms-cert` 或厂商专有工程软件手册（如 TIA Portal/WinCC 安装介质清单）；工程备份目录与宿主软件版本以现场只读核查命令确认，主文档给出核查边界。
- `SHA256SUMS.txt` 记录本目录除自身外全部文件（含本 `README.md` 与 `mitre-cti/LICENSE.txt`）的 SHA-256，每行 `<hash>  <相对路径>`（相对本目录，正斜杠分隔）。
