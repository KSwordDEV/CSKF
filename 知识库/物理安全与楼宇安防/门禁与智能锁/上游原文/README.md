# 门禁与智能锁：上游原文清单

本目录归档 R-DEEP-140、R-DEEP-141、R-DEEP-142 引用的 Proxmark3 Iceman 与 hashcat 源码文件；取得时间均为 2026-12-24，未修改原始字节，未编译或运行任何上游程序。逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)（21 项）。

## 来源、固定版本与许可

| 项目 | 来源 URL | 固定提交 | 许可 | 归档目录/文件 |
| --- | --- | --- | --- | --- |
| Proxmark3 Iceman（低频与 Wiegand） | `https://github.com/RfidResearchGroup/proxmark3.git` | 提交 `26c8edf8c1c01c7f48eafe80cbe9165ecfea8a23`（2026-12-24） | GPL-3.0（[LICENSE.txt](proxmark3-lf-26c8edf/LICENSE.txt)） | `proxmark3-lf-26c8edf/`：[wiegand_formats.c](proxmark3-lf-26c8edf/client/src/wiegand_formats.c)、[cmdlfhid.c](proxmark3-lf-26c8edf/client/src/cmdlfhid.c)、[cmdlfem410x.c](proxmark3-lf-26c8edf/client/src/cmdlfem410x.c)、[cmdlfawid.c](proxmark3-lf-26c8edf/client/src/cmdlfawid.c)、`LICENSE.txt` |
| Proxmark3 Iceman（iClass 与 Seos） | 同上 | 同上 | GPL-3.0（[LICENSE.txt](proxmark3-iclass-26c8edf/LICENSE.txt)） | `proxmark3-iclass-26c8edf/`：[cmdhficlass.c](proxmark3-iclass-26c8edf/client/src/cmdhficlass.c)、[cmdhfseos.c](proxmark3-iclass-26c8edf/client/src/cmdhfseos.c)、[loclass/cipher.c](proxmark3-iclass-26c8edf/client/src/loclass/cipher.c)、[loclass/ikeys.c](proxmark3-iclass-26c8edf/client/src/loclass/ikeys.c)、[loclass/hash1_brute.c](proxmark3-iclass-26c8edf/client/src/loclass/hash1_brute.c)、[armsrc/seos.c](proxmark3-iclass-26c8edf/armsrc/seos.c)、`LICENSE.txt` |
| Proxmark3 Iceman（MIFARE Classic 与 DESFire） | 同上 | 同上 | GPL-3.0（[LICENSE.txt](proxmark3-mifare-26c8edf/LICENSE.txt)） | `proxmark3-mifare-26c8edf/`：[mfkey.c](proxmark3-mifare-26c8edf/client/src/mifare/mfkey.c)、[mifarehost.c](proxmark3-mifare-26c8edf/client/src/mifare/mifarehost.c)、[desfirecore.c](proxmark3-mifare-26c8edf/client/src/mifare/desfirecore.c)、[desfiresecurechan.c](proxmark3-mifare-26c8edf/client/src/mifare/desfiresecurechan.c)、[desfirecrypto.c](proxmark3-mifare-26c8edf/client/src/mifare/desfirecrypto.c)、`LICENSE.txt` |
| hashcat（iClass 36900/36901） | `https://github.com/hashcat/hashcat.git` | 提交 `8d168facaf89fee10992e32f561de8943aedee2b`（2026-12-23） | MIT（[docs/license.txt](hashcat-8d168fa/docs/license.txt)） | `hashcat-8d168fa/`：[src/modules/module_36900.c](hashcat-8d168fa/src/modules/module_36900.c)、[src/modules/module_36901.c](hashcat-8d168fa/src/modules/module_36901.c)、`docs/license.txt` |

## 文件说明

- **`proxmark3-lf-26c8edf/`**：`wiegand_formats.c` 含 H10301 26-bit 与 H10302/H10304/H10320/HGeneric37 的 pack/unpack 与奇偶校验；`cmdlfhid.c` 含 LF HID 输入归一化与打包传输位宽限制；`cmdlfem410x.c` 含 EM410x 帧注释、40-bit/XL 打印与解码入口；`cmdlfawid.c` 含 AWID 26/34/37/40/50 的 FC/CN 截断规则与 FSK2a 参数。
- **`proxmark3-iclass-26c8edf/`**：`cmdhficlass.c` 含 `hf iclass` 子命令与 dump 行格式（CSN/CC/NR/MAC）；`loclass/ikeys.c` 含 `k = hash0(DES enc(id, K))` 注释与 `invert_hash0`；`loclass/cipher.c` 含 iClass Cipher 状态与 `successor`/`suc`/`output`；`hash1_brute.c` 为 hash1 测试入口；`cmdhfseos.c`/`armsrc/seos.c` 含 Seos AID、keyset（privEncKey/privMacKey/authKey）、AES-128-CBC/3DES cryptogram 与只读子命令线索。
- **`proxmark3-mifare-26c8edf/`**：`mfkey.c` 含 `nonce2key`/`mfkey32`/`mfkey32_moebius`；`mifarehost.c` 含 `nested_recover_keys`/`mf_nested`/`mf_static_nested`；`desfirecore.c` 含 `DACEV1`/`DACEV2`/`DACLRP` 选项、`DesfireAuthenticateEV1` 与 `DesfireAuthenticateEV2`；`desfiresecurechan.c` 含命令允许的通道/模式表与 EV2 分支；`desfirecrypto.c` 含密钥/会话/IV 清理与加密分派。
- **`hashcat-8d168fa/`**：`module_36900.c` 为 iClass Standard（DES + hash0 + iClass Cipher，dual-MAC）；`module_36901.c` 为 iClass Legacy（partial div_key + iClass Cipher，dual-MAC）；示例哈希文档已在库内 [`知识库/身份权限/凭据获取与身份攻击/口令攻击与凭据复用/上游原文/hashcat/docs/hashcat-example-hashes.md`](../../../身份权限/凭据获取与身份攻击/口令攻击与凭据复用/上游原文/hashcat/docs/hashcat-example-hashes.md)，未重复归档。

## 许可与边界

- Proxmark3 Iceman 为 GPL-3.0，hashcat 为 MIT；**上述上游文件均为独立归档，不并入自写 MIT 内容**，原版权与许可声明继续适用。
- 未归档/未取得：NXP MIFARE Classic/DESFire EV1/EV2/EV3 数据手册与安全目标全文、ANSI/BHMA A156 标准全文、Proxmark3 其余文件（含 hardnested 实现）、hashcat OpenCL 内核与示例文档副本；相关结论需另行核对。
- 所有材料仅用于授权学习、自有卡片/锁具只读测试与防御评估；不包含真实密钥、真实卡片数据或写卡/克隆步骤。
- 证据状态：`文档核对`（未编译、未连接硬件实测）。
