# iClass 与 Seos 拆解注释（R-DEEP-141）

本文对应 R-DEEP-141 的拆解注释部分，面向 Proxmark3 Iceman 的 `hf iclass` 客户端源码、iClass 密钥派生与密码状态、hashcat 36900/36901 的哈希格式，以及 Proxmark3 中 `hf seos` 的 AID/密钥集与 cryptogram 路径。配套只读操作见 [命令卡/iClass只读识别.md](../命令卡/iClass只读识别.md)；本文只做源码静态摘录与解释，不提供克隆、写入、模拟或破解未授权卡片的步骤，所有实验仅限自有或书面授权卡片。

证据状态：**静态摘录**。引用行号来自固定提交的上游归档文件，代码片段未改动；未编译、未连接 Proxmark3 硬件、未运行 hashcat 破解或任何卡片操作。

## 1. 固定版本与归档

| 项目 | 固定提交/标签 | 许可 | 归档入口 |
| --- | --- | --- | --- |
| Proxmark3 Iceman | `26c8edf8c1c01c7f48eafe80cbe9165ecfea8a23`（2026-12-24） | GPL-3.0 | [`上游原文/proxmark3-iclass-26c8edf/`](../上游原文/proxmark3-iclass-26c8edf/LICENSE.txt) |
| hashcat | `8d168facaf89fee10992e32f561de8943aedee2b`（2026-12-23） | MIT | [`上游原文/hashcat-8d168fa/`](../上游原文/hashcat-8d168fa/docs/license.txt) |

两者均为**独立归档，不并入自写 MIT 内容**。hashcat 的示例哈希文档已存在于库内 [`知识库/身份权限/凭据获取与身份攻击/口令攻击与凭据复用/上游原文/hashcat/docs/hashcat-example-hashes.md`](../../../身份权限/凭据获取与身份攻击/口令攻击与凭据复用/上游原文/hashcat/docs/hashcat-example-hashes.md)，其 36900/36901 行给出示例串，本文直接引用该归档而不重复复制全文。来源与校验见 [上游原文/README.md](../上游原文/README.md)。

## 2. iClass 密钥派生与 iClass Cipher

### 2.1 卡片密钥派生：`k = hash0(DES enc(id, K))`

[`client/src/loclass/ikeys.c`](../上游原文/proxmark3-iclass-26c8edf/client/src/loclass/ikeys.c) 第 38–54 行说明内置密钥派生算法：先用主密钥 K 对卡片 id 做 DES 加密得到 64-bit 密文 c，再经 `hash0` 映射并剔除弱模式，输出分散后的卡片密钥 k：

```text
为了计算分散密钥，iClass 使用 id 与主密钥 K 的 DES 加密，再把密文输入 hash0，输出分散后的卡片密钥 k。
k = hash0(DES enc (id, K))
```

同一文件第 228–244 行附近有 `hash0_pi` 表与 `invert_hash0(uint8_t k[8])`，说明 `hash0` 是可逆的置换 + 位折叠结构；这意味着拿到分散密钥或主密钥材料后的离线推导成本主要落在 DES 与 hash0、而不是椭圆曲线。源码归档中未包含主密钥空间/密钥表，本文不复述攻击流程。

### 2.2 iClass Cipher 状态机

[`client/src/loclass/cipher.c`](../上游原文/proxmark3-iclass-26c8edf/client/src/loclass/cipher.c) 开头注明该实现重建自 Garcia、de Koning Gans、Reverdult、Meriac 的论文 *Dismantling iClass*（第 29–32 行）。第 44–53 行给出状态定义：

```text
Definition 1 (Cipher state). A cipher state of iClass s is an element of F 40/2
  1. left register l = (l0 ... l7) in F 8/2
  2. right register r = (r0 ... r7) in F 8/2
  3. top register t = (t0 ... t15) in F 16/2
  4. bottom register b = (b0 ... b7) in F 8/2
```

第 90–115 行的 `successor` 用查表与移位实现状态更新：`T(t)` 是 t 选中位的异或，`B(b)` 是 b 位的异或，`select` 通过 256 项 `opt_select_LUT` 解析；第 120–139 行的 `suc`/`output` 按输入位推进状态，输出位取 `(s.r >> 2) & 1`。这套结构是理解「为什么 iClass 协议需要双 MAC / 需收集 CSN、CC、NR 与 MAC」的基础，也说明不能把它当成现代分组密码（它不是 AES/DES 的认证加密模式）。

### 2.3 dump/帧字段与 `hf iclass`

[`client/src/cmdhficlass.c`](../上游原文/proxmark3-iclass-26c8edf/client/src/cmdhficlass.c) 第 1126–1130 行注释给出 dump 行格式：

```text
/* DUMPFILE FORMAT:
 * <8-byte CSN><8-byte CC><4 byte NR><4 byte MAC>....
 * So, it should wind up as 8 * 24 bytes.
```

即每条记录 24 字节：8 字节 CSN、8 字节 CC（配置/凭据相关块）、4 字节 NR 与 4 字节 MAC；命令树中 `hf iclass info`（第 1841 行）、`reader`（第 1930 行）、`view`（第 5651 行）、`eview`（第 2114 行）用于识别/查看/离线查看导出文件，而 `dump`（第 2880 行）、`wrbl`（第 3326 行）、`restore`（第 3577 行）、`sim`（第 1064 行）、`loclass`（第 5174 行）等涉及卡片读写或攻击流程，**不在只读测试范围**。只读测试应在 `hf iclass help` 与 `-c` 核对当前客户端子命令后，仅执行识别与查看类命令。

### 2.4 hashcat 36900 / 36901

- **36900 Standard**：[`src/modules/module_36900.c`](../上游原文/hashcat-8d168fa/src/modules/module_36900.c) 第 21 行 `HASH_NAME = "iClass Standard (DES + hash0 + iClass Cipher, dual-MAC)"`；第 29–30 行示例 `ST_HASH` 为 `$iclass$75e0cd15feff12e0$fcffffffffffffff00000000$adc8761a$fcffffffffffffff00000000$adc8761a`；第 121–157 行从 `$iclass$` 串解析 CSN、两次 CC、两次 MAC 填入 36 字节 salt，说明它针对的是双 MAC 帧结构 + DES/hash0 的标准派生。库内示例行见上述 `hashcat-example-hashes.md` 的 `36900` 行。
- **36901 Legacy**：[`src/modules/module_36901.c`](../上游原文/hashcat-8d168fa/src/modules/module_36901.c) 第 21 行 `HASH_NAME = "iClass Legacy (partial div_key + iClass Cipher, dual-MAC)"`；第 29 行示例 `ST_HASH`（Legacy）为 `$iclass_leg$0003020102060301$feffffffffffffff00000000$1d49c9da$feffffffffffffff00000000$1d49c9da`；第 35–40 行 `module_pw_min/pw_max` 返回 5，说明 Legacy 模式针对 5 字节的部分 `div_key` 结构，而不是完整 8 字节密钥。两模式分别对 Standard/Legacy 两种卡片密钥派生路径建模，不要把 36901 的短口令假设套到 36900。
- 说明：hashcat 是离线验证/恢复工具，本文只引用模块元数据与示例串说明格式语义，不提供对真实卡片的任何密钥恢复步骤。

## 3. Seos：AID、密钥集与 cryptogram 路径

Proxmark3 的 Seos 支持位于 [`client/src/cmdhfseos.c`](../上游原文/proxmark3-iclass-26c8edf/client/src/cmdhfseos.c) 与设备端 [`armsrc/seos.c`](../上游原文/proxmark3-iclass-26c8edf/armsrc/seos.c)：

- **AID 与密钥结构**：`armsrc/seos.c` 第 43 行定义 `SEOS_AID[] = { 0xA0, 0x00, 0x00, 0x04, 0x40, 0x00, 0x01, 0x01, 0x00, 0x01 }`；`cmdhfseos.c` 第 50–64 行定义 `MAX_SEOS_AID_LEN 16`、`SEOS_MAX_KEYS 16` 与 `keyset_t`，每个 keyset 含 `privEncKey[16]`、`privMacKey[16]`、`authKey[16]`，即 3 个 16 字节密钥（AES-128 长度）。
- **cryptogram**：`armsrc/seos.c` 第 78–89 行 `generate_cryptogram` 在 `SEOS_ENCRYPTION_AES` 下把 `cryptogram_iv[16]` 清零后用 `mbedtls_aes_setkey_enc(&ctx, key, 128)` 与 `mbedtls_aes_crypt_cbc(..., MBEDTLS_AES_ENCRYPT, ...)` 生成密文，否则走 3DES 路径（第 92 行附近 `mbedtls_des3_set2key_enc`）；第 100–106 行 `decrypt_cryptogram` 为对应解密路径。
- **客户端调用**：`cmdhfseos.c` 第 855、1065、1081–1085、1153 行把 `keys[...].privMacKey`、`privEncKey`、`authKey` 分别用于 MAC、隐私解密与认证；第 101 行起有 `known_seos_aids` 列表，第 130–131 行检查 keyset 是否为空。`cmdhfseos.c` 第 19 行注释说明它复用 `cmdhficlass.h` 的 Artemis SCP02 SEOS 读取实现，说明 Seos 的会话建立在类似安全通道/ cryptogram 的质询响应上，而非 iClass 的 hash0/DES 派生。
- **密钥派生边界**：归档源码只展示预置 keyset 的使用与 cryptogram 计算，未包含 Seos 主密钥派生算法、密钥分散细节或 HID/NXP 规范文本；这些内容属于厂商受控/许可资料，**未取得、未核实**。实际评估不得凭猜测补写派生公式，只能记录为「密钥派生待核实」。

## 4. 只读识别、读卡器恢复与核对清单

- **只读边界**：`hf iclass info`/`reader`/`view`/`eview` 不改变卡片状态时应作为首选；`dump` 会读取并导出卡片数据，可能产生敏感凭据文件，仅在授权且有必要时执行并限制保存周期。严禁 `wrbl`/`restore`/`sim`/`loclass`/`eload`/`esetblk`/`creditepurse` 等写入或模拟子命令用于未知归属卡片。
- **读卡器恢复**：若测试中发现门禁读卡器/控制器异常（拒绝合法卡、配置漂移、缓存状态错乱），立即停止测试并保留原始导出与日志；按授权方书面步骤对读卡器断电重启、恢复原始配置备份（密钥集、读卡格式、站点 FC 配置），用授权原卡复核；不要把恢复等同于重置主密钥，也不要自行执行 `MASTER Key` 配置卡操作（`cmdhficlass.c` 第 408–412 行列出这些操作，属于高风险写操作）。若卡片状态异常，保持原样并联系授权方，不能用写入「修复」。
- **检测与核对清单**：
  1. 确认操作日志中只出现识别/查看子命令，无 `wrbl`/`restore`/`sim`/`eload` 等。
  2. 门禁日志中同一 CSN 在短时间内多协议探测、多次认证失败、读卡器离线/重启；结合授权时间窗排除合法发卡。
  3. 主机审计记录 `proxmark3` 进程、USB 串口热插拔、导出文件（`.dump`/`.bin`）创建；文件含 CSN/CC/MAC，应按门禁凭据加密保管。
  4. Seos keyset 是否来自授权配置备份；日志不记录 `privEncKey`/`privMacKey`/`authKey`。
  5. 是否把 hashcat 36901 的 5 字节 Legacy 假设误用到 36900 Standard，或反之。
  6. ATT&CK 技术 ID 写卡时核对；本文不猜测映射编号。
- 来源与许可：Proxmark3 Iceman（提交 `26c8edf8c1c01c7f48eafe80cbe9165ecfea8a23`，2026-12-24 取得，GPL-3.0）、hashcat（提交 `8d168facaf89fee10992e32f561de8943aedee2b`，2026-12-23 取得，MIT）；上游文件独立归档、不并入自写 MIT 内容；本文自写部分按 MIT。仅用于授权学习、自有卡片只读测试与防御评估。
