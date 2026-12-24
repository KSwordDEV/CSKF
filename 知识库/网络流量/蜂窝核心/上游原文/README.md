# 上游原文清单（蜂窝核心：GTP/PFCP、SUCI/AKA、Open5GS 配置、切片与 O-RAN、SIM/eSIM/OTA）

取得时间：2026-12-24。所有文件均按固定 tag 或固定提交浅克隆后原样复制，未改写、未编译、未运行；逐文件 SHA-256 见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)。

各上游均为非 MIT 许可，独立归档，不并入自写 MIT 内容；分发与商用须遵守各自许可，库内仅作机制核对与检测字段核对。

## Open5GS（5GC/EPC 开源核心网实现）

- 来源 URL：https://github.com/open5gs/open5gs
- 固定 tag / 提交：`v2.7.6` / `d9d3abdd480be96fac3bc8a997e83446648763ca`（`git clone --branch v2.7.6 --depth 1`）
- 许可：AGPL-3.0-or-later（见 `open5gs/LICENSE`）；独立归档，不并入自写 MIT 内容
- 适用条件：静态摘录 GTPv1-U/GTPv2-C/PFCP 头与消息类型、SUCI/ECIES 解封装、5G HE AKA 派生、AMF/SMF/UPF 配置键与 S-NSSAI；不启动核心网、不接入真实公网或运营商网络

| 文件（相对本目录） | 用途 |
| --- | --- |
| `open5gs/LICENSE` | AGPL-3.0-or-later 许可全文 |
| `open5gs/lib/gtp/v1/types.h` | 5GC GTP-U 16 字节头、Flags/T-PDU、PDU Session Container 与 QFI 扩展头定义 |
| `open5gs/lib/gtp/v2/message.h` | GTPv1-U 8 字节头/GTPv2-C 12 字节头、GTP-U 标志位与消息类型、GTPv2-C 消息类型常量 |
| `open5gs/lib/gtp/v2/types.h` | F-TEID 接口类型枚举（8.22 Fully Qualified TEID）与 GTPv2 IE 结构 |
| `open5gs/lib/pfcp/message.h` | PFCP 16 字节头（SEID 标志、Sequence Number）、PFCP 消息类型与 IE 类型常量 |
| `open5gs/lib/pfcp/types.h` | Apply Action 位定义、UP Function Features、F-SEID 结构（TS 29.244 Rel-17 注释） |
| `open5gs/lib/proto/types.h` | SUCI 保护方案常量（NULL / Profile A / Profile B） |
| `open5gs/lib/nas/5gs/types.h` | 5GS Mobile Identity（SUCI/GUTI/S-TMSI）与 S-NSSAI（SST/SD）结构长度 |
| `open5gs/src/amf/gmm-handler.c` | AMF 对 Registration Request 中 SUCI 长度、SUPI 格式与 Protection Scheme ID 的校验 |
| `open5gs/src/ausf/nudm-handler.c` | AUSF 校验 `5G_HE_AKA` 向量类型、`kausf` 并下发 `rand`/`autn`/`hxres_star` |
| `open5gs/lib/sbi/conv.c` | `ogs_supi_from_suci`：SUCI 串解析、Profile A（curve25519）/B（ECDH）共享秘密、ANSI X9.63 KDF、HMAC-SHA256 MAC-tag 与 AES-CTR128 解密 |
| `open5gs/src/udm/nudr-handler.c` | UDM 生成 5G HE AKA 向量：Milenage、TS 33.501 Annex A.2 `Kausf` 与 Annex A.4 `XRES*` |
| `open5gs/configs/open5gs/amf.yaml.in` | AMF YAML：PLMN/GUAMI/TAI、`plmn_support.s_nssai`、算法优先级、TLS 示例 |
| `open5gs/configs/open5gs/smf.yaml.in` | SMF YAML：SBI/N4 PFCP、GTP-C/GTP-U、session 子网/DNN、SmfInfo 切片示例 |
| `open5gs/configs/open5gs/upf.yaml.in` | UPF YAML：PFCP/N4、GTP-U、teid_range/network_instance、DNN 子网示例 |
| `open5gs/src/main.c` | `-c` 指定配置文件、`-h` 帮助等命令行入口 |

## Wireshark（GTP / GTPv2 / PFCP / NAS-5GS / E2AP / NGAP / F1AP 解析器）

- 来源 URL：https://github.com/wireshark/wireshark
- 固定提交：`770e4131e6513d1b5f956fb2ec7a39f417e7fc0c`（`master` 浅克隆，无 tag）
- 许可：GPL-2.0-or-later（见 `wireshark/COPYING`）；独立归档，不并入自写 MIT 内容
- 适用条件：核对 `tshark` 显示过滤字段名与 UDP/SCTP 端口注册；不导出真实流量

| 文件 | 用途 |
| --- | --- |
| `wireshark/COPYING` | GPL-2.0-or-later 许可全文 |
| `wireshark/epan/dissectors/packet-gtp.c` | GTPv1-U 过滤字段 `gtp.message`、`gtp.teid`、`gtp.seq_number`；UDP 2123/2152 端口首选项 |
| `wireshark/epan/dissectors/packet-gtpv2.c` | GTPv2-C 过滤字段 `gtpv2.version`、`gtpv2.message_type`、`gtpv2.teid`、`gtpv2.seq` |
| `wireshark/epan/dissectors/packet-pfcp.c` | `udp.port == 8805`、`pfcp.msg_type`、`pfcp.seid`、`pfcp.seqno`、`pfcp.ie_type` 等字段 |
| `wireshark/epan/dissectors/packet-nas_5gs.c` | `nas-5gs.mm.suci.*`（SUPI 格式、保护方案、HNET PKI、MSIN、密文与 MAC tag） |
| `wireshark/epan/dissectors/packet-e2ap.c` | `e2ap.procedureCode`、`e2ap.TransactionID`、`e2ap.GlobalE2node_ID`、`e2ap.RIC*` 字段 |
| `wireshark/epan/dissectors/packet-ngap.c` | `ngap.procedureCode`、`ngap.AllowedNSSAI`、`ngap.S_NSSAI_element`、`ngap.GUAMI` 字段 |
| `wireshark/epan/dissectors/packet-f1ap.c` | `f1ap.SNSSAI_element`、`f1ap.GlobalGNB_ID_element`、`f1ap.PLMN_Identity` 字段 |

## o-ran-sc/ric-plt-e2（O-RAN 近实时 RIC E2 终止点）

- 来源 URL：https://github.com/o-ran-sc/ric-plt-e2
- 固定 tag / 提交：`6.0.8` / `6f2315b1a63e224c25c1a7202160e75d47d8bcdf`（`git clone --branch 6.0.8 --depth 1`）
- 许可：Apache-2.0（代码）/ CC-BY-4.0（文档），见 `ric-plt-e2/LICENSES.txt`；独立归档，不并入自写 MIT 内容
- 适用条件：静态摘录 E2AP ASN.1 过程与 SCTP 承载参数；不启动 RIC、不向真实 E2 节点建链

| 文件 | 用途 |
| --- | --- |
| `ric-plt-e2/LICENSES.txt` | Apache-2.0 / CC-BY-4.0 许可说明 |
| `ric-plt-e2/RIC-E2-TERMINATION/3rdparty/asnTextFiles/e2ap-v01.00.00.asn` | E2AP-PDU CHOICE、E2setupRequest/Response 与 RICsubscriptionRequest IE 定义 |
| `ric-plt-e2/RIC-E2-TERMINATION/sctpThread.cpp` | E2AP PPID 70、SCTP 发送与 ATS_ALIGNED_BASIC_PER 解码分支 |
| `ric-plt-e2/RIC-E2-TERMINATION/sctpThread.h` | `SRC_PORT 36422`、`sctp_params` 与 E2AP 相关 ASN.1 头文件引用 |
| `ric-plt-e2/config/config.sec` | E2 终止点本地配置样例（含 `local-ip=127.0.0.1`） |

## osmocom/pysim（SIM / USIM / ISIM / eSIM RSP / OTA）

- 来源 URL：https://github.com/osmocom/pysim
- 固定提交：`05a49fe10572ac57e1a482d9d0c10300ed07ef44`（`master` 浅克隆，无 tag）
- 许可：GPL-2.0-or-later（见 `pysim/COPYING`）；独立归档，不并入自写 MIT 内容
- 适用条件：静态摘录 ISO/IEC 7816-4 APDU、USIM/ISIM 文件、OTA SMS-SB 结构与 SGP.22/SGP.32 接口；不读写真实 SIM/eUICC，不包含任何密钥或鉴权材料

| 文件 | 用途 |
| --- | --- |
| `pysim/COPYING` | GPL-2.0-or-later 许可全文 |
| `pysim/pySim/apdu/__init__.py` | ISO/IEC 7816-4 C-APDU/R-APDU 类、SW 状态字（如 `9000`/`91xx`/`61xx`/`6Cxx`）处理 |
| `pysim/pySim/apdu/ts_102_221.py` | `UiccSelect`（`ins=0xA4`）与按 FID/AID 选择文件流程 |
| `pysim/pySim/ts_51_011.py` | SIM 侧 `DF.GSM` 文件集合与 `EF_IMSI`、`EF_PLMNsel`、`EF_ACC`、`EF_OPL` 定义 |
| `pysim/pySim/ts_31_102.py` | `ADF_USIM`（AID `a0000000871002`）与 USIM 文件系统定义 |
| `pysim/pySim/ts_31_103.py` | `ADF_ISIM`（AID `a0000000871004`）与 ISIM 文件系统定义 |
| `pysim/pySim/ota.py` | TS 102 225/31.115 OTA：`SPI`、`KIC`/`KID`、`SmsCommandPacket`、POR 与 UDH `0x71` |
| `pysim/pySim/esim/es8p.py` | SGP.22 v3.0 ES8+ 安全通道与 UPP/PPP/BPP profile 包编解码 |
| `pysim/pySim/esim/bsp.py` | BSP（原 SCP03t）密钥派生、AES-CBC-128 加密与 AES-CMAC-128 完整性保护 |
| `pysim/pySim/esim/es9p.py` | SGP.22 ES9+ 接口路径与 `InitiateAuthentication`/`GetBoundProfilePackage` 等函数 |
| `pysim/pySim/esim/es2p.py` | SGP.22 ES2+ `downloadOrder`/`confirmOrder`/`cancelOrder` 等接口与 ICCID/EID 参数 |
| `pysim/pySim/euicc.py` | SGP.32 eIM 配置数据、ES10b `GetEimConfigurationData` 与 `IoT eUICC (SGP.32)` 识别 |

## 未归档的标准原文

3GPP TS 29.281、29.274、29.244、33.501、23.501、23.502、31.102、35.205–35.208，ETSI TS 102 221/225/226/31.115，ISO/IEC 7816-4 与 GSMA SGP.02/SGP.21/SGP.22/SGP.32 标准原文均未归档（需订阅或受许可限制）。正文所引条款编号以本目录开源实现注释与公开文档核对，不冒充标准原文逐字摘录；写检测卡前按对应标准版本复核。
