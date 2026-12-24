# 上游原文说明：Open5GS 核心网源码与 IETF SIGTRAN RFC

本目录归档 `4G5G核心网SBA与N2N3.md`（R-DEEP-038）引用的 Open5GS 上游源码，以及 `SS7与SIGTRAN信令安全.md`（R-DEEP-044）引用的 IETF SIGTRAN RFC，取得与归档日期均为 **2026-12-24**。所有上游文件按原路径复制，未改动字符；校验和见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源 1：Open5GS

- 仓库：<https://github.com/open5gs/open5gs>
- 固定提交：`652d50cccea4dfc55885668b4cc983d8ef485487`（`main`/`master` 默认分支，`git clone --depth 1 --filter=blob:none`）
- 取得方式：浅克隆后按原仓库相对路径复制下列 6 个源文件与 `LICENSE`；排除 vendor、二进制与 >5 MB 文件
- 许可：AGPL-3.0-or-later（各文件头声明 `either version 3 of the License, or (at your option) any later version`，许可正文见 [open5gs/LICENSE](open5gs/LICENSE)）
- 说明：**独立归档，不并入自写 MIT 内容**；AGPL-3.0 具有强网络交互 copyleft 要求，本库仅作离线静态阅读与源码出处核对，不把代码并入自写 MIT 项目。

| 文件（相对本目录） | 覆盖接口与关键位置 |
| --- | --- |
| [open5gs/lib/sbi/path.c](open5gs/lib/sbi/path.c) | SBA/SBI：`ogs_sbi_client_handler`（L91）、`ogs_sbi_discover_and_send`（L293，含 NRF 发现与 SCP 间接通信选择）、`ogs_sbi_send_request_to_nf_instance`（L641，`ogs_sbi_client_find_by_service_name` 按服务名与 API 版本选客户端 L654、L360） |
| [open5gs/src/amf/ngap-handler.c](open5gs/src/amf/ngap-handler.c) | 5G N2/NGAP：`ngap_handle_ng_setup_request`（L320，`gnb_plmn_id_is_foreign` 校验 L434、`s_nssai_is_found` 切片校验 L443）、`ngap_handle_initial_ue_message`（L486，IE 解析与 `RAN_UE_NGAP_ID` 缺失错误处理 L542–545）、`ngap_handle_ng_reset`（L5270） |
| [open5gs/src/upf/gtp-path.c](open5gs/src/upf/gtp-path.c) | N3（及 EPC S1U 共用）GTP-U：`_gtpv1_u_recv_one`（L352，GTP-U version 检查 L368、`ogs_gtpu_parse_header` L374、长度检查 L401–407）、TEID 查会话 L471、PDR TEID/QFI 匹配 L528–541、`needs_ue_ip_check`（L321）与上行源 IP 防仿冒校验（L705–729） |
| [open5gs/src/mme/s1ap-handler.c](open5gs/src/mme/s1ap-handler.c) | 4G S1AP：`enb_plmn_id_is_foreign`（L37–53）、`s1ap_handle_s1_setup_request`（L213）、`s1ap_handle_initial_ue_message`（L453）、`s1ap_handle_path_switch_request`（L2998）、`s1ap_handle_s1_reset`（L5159） |
| [open5gs/src/mme/mme-s11-handler.c](open5gs/src/mme/mme-s11-handler.c) | 4G S11（GTPv2-C）：`mme_s11_handle_echo_request`/`echo_response`（L168/L180）、`mme_s11_handle_create_session_response`（L294，事务 `ogs_gtp_xact_commit` 提交与上下文一致性检查 L324–361）、`mme_s11_handle_downlink_data_notification`（L1997） |
| [open5gs/src/mme/mme-s6a-handler.c](open5gs/src/mme/mme-s6a-handler.c) | 4G S6a（Diameter）：`mme_s6a_update_hss_identity`（L39–65，成功响应保存 Origin-Host/Origin-Realm，特定失败清除 HSS 标识）、`mme_s6a_handle_aia`（L67）、`mme_s6a_handle_clr`（L274，Cancel Location 与 Detach 标志处理） |
| [open5gs/LICENSE](open5gs/LICENSE) | AGPL-3.0 许可正文 |

## 来源 2：3GPP 官方规范（只核对条款与短句引用，未全文归档）

- 官方归档库地址：<https://www.3gpp.org/ftp/Specs/archive/23_series/23.501/> 与 <https://www.3gpp.org/ftp/Specs/archive/23_series/23.502/>，2026-12-24 通过 PowerShell `Invoke-WebRequest` 下载以下 zip 并在本地工作暂存中提取 docx 纯文本核对版本与条款号：
  - `23501-hf0.zip`（TS 23.501 V17.15.0，Rel-17，2025-12）zip SHA-256 `26a44ebac62fb954d8be7747eaade48c9bf5949867a078bf11c6a445fc0b7ace`，内部 `23501-hf0.docx` SHA-256 `bd3f9871b999ee82ad9aff46ffe4cb264f847d5656d509b559e1987534559c90`
  - `23502-hf0.zip`（TS 23.502 V17.15.0，Rel-17，2025-12）zip SHA-256 `aab5b3deac98ff314cdf17d8ce684f976f94a56092361cdff1751cc2a5868718`，内部 `23502-hf0.docx` SHA-256 `7525655589b2afbf913a3194f9970b01989d35eeca26250266ddf155370499ba`
  - `23501-ic0.zip`（TS 23.501 V18.12.0，Rel-18，2025-12）zip SHA-256 `800fb58a2a3a8c3eeac7084497de566fc730808923d8eea61b84d2555360debe`，内部 `23501-ic0.docx` SHA-256 `cdab3840e4d278d381f70806e6458f87dff8e5fd238f370e4f65872bbd5088a6`
  - `23502-ic0.zip`（TS 23.502 V18.12.0，Rel-18，2025-12）zip SHA-256 `1a870d3aaf548aa5bbdb393ff5eaa330ad3af3fc8d6ca3765192c8d018524891`，内部 `23502-ic0.docx` SHA-256 `394a252b1c13475d8ba4559569a6449635548a26d801a35c4cbbe6fcf747571f`
- 版权与许可：规范封面明确印有 `No part may be reproduced except as authorized by written permission` 与 `© 2025, 3GPP Organizational Partners (ARIB, ATIS, CCSA, ETSI, TSDSI, TTA, TTC). All rights reserved.` 因此**不将规范全文或整段提取文本放入知识库**；主文档只作带条款号的短句引用与机制转述。原 zip 为可再生下载件，按上述官方 URL、版本号与 SHA-256 可逐字节复核，官方出版页 <https://www.3gpp.org/dynareport/23501.htm> 与 <https://www.3gpp.org/dynareport/23502.htm> 亦于同日核对。
- 4G 对应规范的公开规范编号（未下载全文，机制由 Open5GS 源码与 5GC/EPC 互操作条款核对）：NGAP 细节为 TS 38.413，S1AP 为 TS 36.413，GTP-U 为 TS 29.281，S11 GTPv2-C 为 TS 29.274，S6a Diameter 为 TS 29.272，SBA 协议栈实现为 TS 29.500/TS 29.501。

## 本批追加：IETF SIGTRAN RFC 纯文本（R-DEEP-044）

- 原始地址：`https://www.rfc-editor.org/rfc/rfc<编号>.txt`
- 取得方式：PowerShell `Invoke-WebRequest` 抓取 RFC Editor 官方纯文本后原样保存（2026-12-24）
- 许可与使用：版权归 IETF Trust 与各 RFC 作者，按 RFC 发布条款引用；**独立归档，不并入自写 MIT 内容**

| 文件 | 标题与时点 | 本专题用途 |
| --- | --- | --- |
| [RFC/rfc4666.txt](RFC/rfc4666.txt) | *Signaling System 7 (SS7) Message Transfer Part 3 (MTP3) - User Adaptation Layer (M3UA)*，Standards Track，2006-09 | M3UA 架构、Routing Key/Routing Context、消息类与安全考虑（§1.3、§1.4.2、§3.1.2、§6） |
| [RFC/rfc3868.txt](RFC/rfc3868.txt) | *Signalling Connection Control Part User Adaptation Layer (SUA)*，Standards Track，2004-10 | SUA 的 SCCP-User 适配、连接/无连接消息类与 SCTP 端口（§1.3、§3.1.2、§7.2） |
| [RFC/rfc9260.txt](RFC/rfc9260.txt) | *Stream Control Transmission Protocol (SCTP)*，Standards Track，2022-06（废止 RFC 4960） | SCTP 四路握手与 State Cookie、公共头/Verification Tag、安全考虑（§1.5.1、§3.1、§12） |

- 未归档：ITU-T Q.700 系列建议书（Q.700–Q.716、Q.763/Q.764、Q.771–Q.775）与 3GPP TS 29.002（MAP）、TS 29.078（CAP）、TS 33.204/33.210 原文需 ITU-T/3GPP 门户或订阅，未放入本库；主文档按标准编号、RFC 4666/3868 的引用关系与公开报告整理，不冒充标准原文摘录。

## 校验

在 `上游原文/` 目录内核对（若其他并行批次向本目录追加文件，SHA256SUMS 一并覆盖）：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```
