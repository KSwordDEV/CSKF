# 上游原文归档说明：车载以太网与 Wireshark 4.6.9 解析器

本目录保存 [机制与源码拆解.md](../机制与源码拆解.md) 与 [命令卡/车载以太网只读抓包.md](../命令卡/车载以太网只读抓包.md) 引用的 Wireshark `tshark` 显示过滤器字段、EtherType 与协议解析源码，按原始字节复制，未做翻译或改写。取得时间统一为 **2026-12-24**。

- 许可边界：Wireshark 源文件头标注 `SPDX-License-Identifier: GPL-2.0-or-later`（如 `packet-vlan.c` 第 9 行），附许可文本 `LICENSE` 为源仓库根目录 `COPYING`（GPLv2 全文）原样改名，内容未改。**GPL 上游独立归档，不并入自写 MIT 内容**。
- 证据状态：`静态摘录`（直接核对归档 C 源码中的字段注册与处理分支；未在实车或车载以太网 TAP 上运行 `tshark` 4.6.9 抓包，命令卡整体标 `文档核对`）。

## 来源 URL、固定版本与许可

| 子目录 | 上游项目与 URL | 固定 tag 与提交 commit | 许可与许可文件 | 源文件数（不含许可） |
| --- | --- | --- | --- | --- |
| `wireshark/` | wireshark/wireshark，<https://github.com/wireshark/wireshark> | tag `v4.6.9`（附标签对象 `8c19dedfda5d5d50c89d566a7e28ac4119a90019`），提交 commit `2d548b197c7582332f143c15259e1650aff7cc26`（2026-09-23） | GPL-2.0-or-later；源仓库 `COPYING` 原样改名为 `LICENSE` | 4 |

## 文件说明与对应主文档

| 归档相对路径 | 原仓库路径 | 选取内容与关键点 | 对应主文档 |
| --- | --- | --- | --- |
| `wireshark/epan/dissectors/packet-vlan.c` | `epan/dissectors/packet-vlan.c` | IEEE 802.1Q VLAN 解析：显示过滤器字段 `vlan.priority`（PCP 3 位）、`vlan.dei`（DEI 位，兼容旧 `vlan.cfi` 字段定义）、`vlan.id`（12 位 VID）、`vlan.etype`（内层 EtherType）等 hf 注册项；双层 VLAN/QinQ 处理入口 | 机制 §3、命令卡 802.1Q 过滤 |
| `wireshark/epan/dissectors/packet-macsec.c` | `epan/dissectors/packet-macsec.c` | IEEE 802.1AE MACsec SecTAG/ICV 解析：TCI 掩码 `TCI_MASK 0xFC`、`TCI_V_MASK 0x80`、`TCI_ES_MASK 0x40`、`TCI_SC_MASK 0x20`、`TCI_SCB_MASK 0x10`、`TCI_E_MASK 0x08`、`TCI_C_MASK 0x04` 与 `AN_MASK 0x03`（L34–42），长度常量 `SAK128_LEN 16`/`SAK256_LEN 32`/`ICV_LEN 16`/`IV_LEN 12`（L44–50）；字段名（大小写敏感）`macsec.TCI`、`macsec.TCI.V`/`ES`/`SC`/`SCB`/`E`/`C`、`macsec.AN`、`macsec.SL`、`macsec.PN`、`macsec.SCI.system_identifier`、`macsec.SCI.port_identifier`、`macsec.etype`、`macsec.ICV`、`macsec.verify_info.verified` 等；注册 `dissector_add_uint("ethertype", ETHERTYPE_MACSEC, macsec_handle)`（`ETHERTYPE_MACSEC=0x88E5`） | 机制 §4、命令卡 MACsec 过滤 |
| `wireshark/epan/dissectors/packet-ptp.c` | `epan/dissectors/packet-ptp.c` | PTPv2/gPTP 解析：ptp.v2 显示过滤器字段 `ptp.v2.messagetype`、`ptp.v2.domainnumber`、`ptp.v2.versionptp`、`ptp.v2.messagelength`、`ptp.v2.majorsdoid`/`minorsdoid`、`ptp.v2.flags` 及子位（`ptp.v2.flags.twostep`、`ptp.v2.flags.unicast` 等）、`ptp.v2.correction.ns`/`subns`、`ptp.v2.clockidentity`；`messageType` 枚举表（L1151–1160 对应宏 `PTP_V2_SYNC_MESSAGE` 等）与 gPTP-capable TLV（`PTP_AS_SIG_TLV_TYPE_GPTPCAPABLE_ORG_SUB_TYPE 4` 等）；代码注释明确引用 802.1AS（如“802.1AS 两步法 Sync 无 Origin Timestamp，见 11.4.3”、“Announce 无 origin timestamp”）；通过 `ETHERTYPE_PTP=0x88F7` 挂载到 `ethertype`（L7650） | 机制 §5（gPTP 802.1AS）、命令卡 gPTP 过滤 |
| `wireshark/epan/dissectors/packet-eth.c` | `epan/dissectors/packet-eth.c` | 以太网 II 帧头解析与字段：`eth.dst`、`eth.src`、`eth.len`（802.3 长度字段）、`eth.type`（EtherType，`ethtype` 枚举表 `etype_vals`）、OUI 子字段（`eth.dst.oui`、`eth.src.oui`） | 机制 §1、§2（T1 与以太网帧头关系）、命令卡基础过滤 |

## 排除范围与说明

- `ETHERTYPE_VLAN=0x8100`、`ETHERTYPE_MACSEC=0x88E5`、`ETHERTYPE_PTP=0x88F7` 三个宏定义核对自上游 `epan/etypes.h`（commit 同上），本文件未单独归档 `etypes.h`（其值同时由上述解析器与 `dissector_add_uint("ethertype", ...)` 引用确认）。
- 100BASE-T1（IEEE 802.3bw）与 1000BASE-T1（IEEE 802.3bp）属于物理层单对线收发标准，IEEE 标准正文受版权保护未归档；主文档仅列标准编号与公开条款标题，PHY 编码/电气细节标「写卡时核对」。MAC 层帧格式与以太网帧解析不随 PHY 速率改变。
- `SHA256SUMS.txt` 记录本目录除自身外全部文件（含本 `README.md` 与 `LICENSE`）的 SHA-256，每行 `<hash>  <相对路径>`（相对本目录，正斜杠分隔）。
