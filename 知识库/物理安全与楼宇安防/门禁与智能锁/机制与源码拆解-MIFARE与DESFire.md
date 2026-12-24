# MIFARE Classic 与 DESFire 认证机制拆解（R-DEEP-142）

本文深化 R-RF-11（RFID 高频只读）与 R-RF-13（NFC 与 MIFARE Classic）的机制层：上半部分解释 MIFARE Classic 的 Crypto1 流密码、nested / hardnested 的前提与代价；下半部分对照 MIFARE DESFire EV1、EV2 与 EV3 的加密算法、认证流程与安全等级，指出 Proxmark3 归档源码能证明到哪一步、哪些结论必须另查 NXP 规范。所有测试仅限自有或书面授权标签，不提供克隆、写卡或未授权门禁操作步骤。

证据状态：**来源报告**。内容基于公开学术报告（Crypto1 分析）、Proxmark3 Iceman 固定提交源码与 NXP 公开资料轮廓整理；未连接 Proxmark3、未执行 nested/hardnested 或 DESFire 认证、未改变任何标签或读卡器，NXP 数据手册与安全目标全文未归档。

## 1. 固定版本与归档

- 上游：`RfidResearchGroup/proxmark3`，提交 `26c8edf8c1c01c7f48eafe80cbe9165ecfea8a23`（2026-12-24），GPL-3.0；归档见 [`上游原文/proxmark3-mifare-26c8edf/`](上游原文/proxmark3-mifare-26c8edf/LICENSE.txt)，包含 `client/src/mifare/mfkey.c`、`mifarehost.c`、`desfirecore.c`、`desfiresecurechan.c`、`desfirecrypto.c` 与 `LICENSE.txt`；来源与校验见 [上游原文/README.md](上游原文/README.md)。
- 许可：**独立归档，不并入自写 MIT 内容**；本文自写部分采用 MIT。未归档 NXP 数据手册/安全目标、libnfc 相关实现与 hashcat mifare 模块。

## 2. MIFARE Classic 与 Crypto1

### 2.1 协议与流密码结构

MIFARE Classic（1K/4K）把内存分成 16/40 个扇区，每扇区 4 块，每扇区末尾为 sector trailer，保存 Key A、Access Bits 与 Key B（部分位布局下 Key B 可读/不可读）。卡片与读卡器用 Crypto1 流密码保护认证与后续通信：认证时读卡器发挑战 `nt`，卡片回 `nr` 与 `ar`，随后双方用 LFSR 状态生成密钥流；Crypto1 的 48-bit LFSR 与非线性筛选函数在 Proxmark3 的 `mfkey.c` 中被调用（`crypto1_word`、`lfsr_rollback_word`、`crypto1_get_lfsr`）。

归档文件中可核对的关键点：

- [`client/src/mifare/mfkey.c`](上游原文/proxmark3-mifare-26c8edf/client/src/mifare/mfkey.c) 第 54 行 `nonce2key` 把 `uid/nt/nr/ar/par_info/ks_info` 恢复为 LFSR 状态候选；第 64–66 行注释说明要重置读卡器 nonce 的低 3 位；第 100–126 行 `mfkey32`、第 132–150 行 `mfkey32_moebius` 用两次认证的 nonce 对做回滚与校验。这类离线恢复依赖「同一扇区/同一密钥下可观测的认证交互」，不是单次读卡即可完成。
- [`client/src/mifare/mifarehost.c`](上游原文/proxmark3-mifare-26c8edf/client/src/mifare/mifarehost.c) 第 533–548 行 `nested_recover_keys` 用两个 nonce 的密钥流 `ks_a/ks_b` 与 `uid ^ nt_enc` 调用 `lfsr_recovery32_dual`；第 552–640 行 `mf_nested` 的载荷要求 `blockNo/keyType/key`（已知密钥所在块）与 `trgBlockNo/trgKeyType`（待测目标块），由设备返回目标认证的 `nt_a/nt_b`、`ks_a/ks_b` 后恢复候选密钥；第 687–720 行 `mf_static_nested` 增加 `forceDetectDist` 参数。这说明 **nested 攻击的前提是至少掌握一个能认证的扇区密钥，且目标扇区的认证过程可被触发并观测**；没有已知密钥或目标扇区被策略隔离时流程无法成立。

### 2.2 nested 与 hardnested 的前提和代价

- **nested**：依赖已知密钥扇区与目标扇区之间的认证交互、稳定的卡片供电与可预测的 nonce 行为；若卡片来自不同厂商/PRNG 异常、读卡器有速率限制或卡片被锁，成功率与耗时都会显著变化。源码中 `mf_nested` 是设备端采集 + 主机端离线恢复的两段式流程（第 567、599 行），说明 `nested` 不是单纯离线计算，必须受控采集。
- **hardnested**：公开报告将其归类为对 nested 失败场景（如无法稳定获取目标认证或 nonce 行为异常）的改进：用更多可观测的认证数据、进一步的统计/分治与离线搜索替代单次 nested；其实现不在本次归档的 `mfkey.c`/`mifarehost.c` 片段中（Proxmark3 的其他未归档文件提供 hardnested 支持），本文不给出具体数据量、耗时或成功率数字。可确认的共性前提是：有已知密钥扇区可发起认证、目标扇区可被触发认证、采集期间卡片保持在场且不触发锁定/写操作。
- **与检测的关系**：nested/hardnested 在协议层表现为「对同一卡片进行高频认证、反复读取多个扇区、异常多的认证失败或读卡器重试」，而不是网卡层流量；检测应依赖门禁控制器日志、读卡器事件与现场审计，且需与授权测试时间窗对照。

### 2.3 只读测试边界

只读测试通常只做 `hf mf info`/`hf 14a info`/`hf mf rdbl` 等查看；`hf mf nested`、`hardnested`、`darkside`、`mfkey32`、`mfoc`/`mfcuk` 及任何写块/写 trailer/改访问位操作都属于超出「只读识别」的测试，必须另行授权并限定自有标签。sector trailer 写入、Key A/B 修改或访问位错误可能使标签永久不可用；测试前完整记录原状态，测试后确认卡片仍能被授权读卡器正常识别。

## 3. MIFARE DESFire：EV1、EV2 与 EV3

### 3.1 算法与命令集

Proxmark3 的 DESFire 实现在 `client/src/mifare/desfirecore.c`、`desfiresecurechan.c`、`desfirecrypto.c`：

- **算法/密钥长度选择**：`desfirecore.c` 第 51 行把 `T_AES` 映射为 `"aes"`；第 381、395 行按 `T_AES` 分派密钥长度/设置；`desfirecrypto.c` 第 74–87 行 `DesfireSetKey/DesfireSetKeyNoClear` 维护 `keyNum/keyType/key` 与 `cmdSet`；`desfirecrypto.c` 第 57–63 行 `DesfireClearSession` 清空 `IV`、`sessionKeyMAC`、`sessionKeyEnc`、`lastIV`。这些状态决定后续 MAC/加密是否使用会话密钥与正确 IV。
- **安全通道枚举**：`desfirecore.c` 第 81–86 行 `DesfireSecureChannelOpts` 列出 `d40`、`ev1`、`ev2`、`lrp`；第 62–90 行 `AllowedChannelModes` 把不同命令限定到允许的安全通道/命令集/通信模式组合。注意 EV3 在归档代码中主要体现在 `lrp` 选项与后续命令路径，**没有独立的 `ev3` 认证函数**；不能用 EV2 函数推断 EV3 全部流程。

### 3.2 EV1 认证（第 1404–1575 行）

`DesfireAuthenticateEV1` 开头注释（第 1404–1407 行）列出「3 种认证方式（AUTH CRC16 / AUTH_ISO CRC32 / AUTH_AES CRC32）、4 种加密参数（DES/3DES/3K3DES/AES）、3 种通信模式（PLAIN/MAC/CRYPTO）」。流程要点：

1. 第 1427–1429 行：`DACEV1` 下若 `keyType == T_AES` 选 `MFDES_AUTHENTICATE_AES`，否则选 `MFDES_AUTHENTICATE_ISO`；DES/3DES/3K3DES 走 ISO 认证路径。
2. 第 1458–1465 行：期望的随机数长度为 8 字节（DES/3DES）或 16 字节（AES/3K3DES）。第 1480–1510 行附近解密卡返回的 `encRndB` 得 `RndB`，再循环左移 8 bit 得 `rotRndB`。
3. 第 1500–1545 行：EV1 与 D40 分支不同，EV1 把 `RndA || rotRndB` 整体加密后回送，并派生会话密钥（第 1546 行 `DesfireGenSessionKeyEV1`）。`RndA` 在源码示例中为固定常量 `{0x01..0x09,0x10..0x16}`（第 1417 行），这是测试工具实现（减少随机源依赖），生产/协议分析时应把它视为「客户端挑战随机性」的边界问题，而不是卡片侧缺陷。

### 3.3 EV2 认证（第 1577 行起）

`DesfireAuthenticateEV2` 只走 AES 块大小 `CRYPTO_AES_BLOCK_SIZE`（16 字节），区分首次认证 `MFDES_AUTHENTICATE_EV2F` 与非首次 `MFDES_AUTHENTICATE_EV2NF`（第 1586 行），启动命令携带 `{keyNum, 0x00}` 两字节（第 1597–1601 行）。第 1606–1620 行要求卡返回 16 字节（或带 `0x00` 前缀的 17 字节）密文，用 `aes_decode(IV, key, encRndB, RndB, 16)` 解密；第 1630–1650 行把 `RndA || rotRndB` 用 `aes_encode` 加密后回送。`desfiresecurechan.c` 第 60 行起用 `AllowedChannelModes` 约束 EV2 命令；第 435 行 `if (ctx->secureChannel == DACEV2)` 是 EV2 特有的会话/消息处理分支。EV2 的会话密钥派生、命令 MAC 与事务 MAC 细节分散在 `desfirecrypto.c`/`desfiresecurechan.c` 其余函数中，本文只核对归档片段。

### 3.4 EV3 与安全等级对照（公开资料轮廓）

NXP 没有公开完整 DESFire EV1/EV2/EV3 规范下载（需签署许可/NDA 或通过授权渠道获取），本次未归档标准/数据手册原文；下表的 EV 等级差异仅按公开介绍归纳，**具体安全目标、算法套件与认证等级必须核对 NXP 数据手册/安全目标**：

| 项目 | EV1（源码 `DesfireAuthenticateEV1`） | EV2（源码 `DesfireAuthenticateEV2`） | EV3（源码仅 `lrp` 选项线索） |
| --- | --- | --- | --- |
| 认证算法 | DES/3DES/3K3DES/AES（AES 用 `MFDES_AUTHENTICATE_AES`） | AES（16 字节块） | 公开资料提到 AES/LRP 等，归档源码未给完整认证函数 |
| 挑战/会话随机数 | 8 或 16 字节；会话密钥 `DesfireGenSessionKeyEV1` | 16 字节；EV2 首次/非首次认证区分 | 未核实 |
| 通道/命令约束 | `d40`/`ev1` 分支，CRC/ISO/AES 认证 | `ev2` 分支，`AllowedChannelModes` 限定 | `lrp` 枚举存在于 `DesfireSecureChannelOpts` |
| 安全等级含义 | 兼容旧卡，DES/3DES 提供较低安全边际；AES 认证可用 | 基于 AES 的加强会话机制，适合新部署 | 需按 NXP 材料核对，不得按 EV2 等同视之 |

层级判断只用于授权评估与资产清点；不要仅凭卡片外观或 ATQA/SAK 判断是 EV1/EV2/EV3，应以卡片应用/密钥设置读取与厂商资料核对。

## 4. 检测观测与核对清单

ATT&CK 技术 ID 写卡时核对（门禁卡/凭据访问映射需结合具体场景，不凭猜测填编号）。

- **门禁控制器/读卡器**：同一卡片短时间多次认证失败、跨扇区高频访问、认证后未完成业务却反复重试、读卡器看门狗重启、合法卡突然被拒（可能 trailer/访问位被改）；记录读卡器 ID、时间、卡片标识脱敏值、认证结果与重试计数。
- **主机与 USB 审计**：`mfoc`/`mfcuk`/`proxmark3` 进程、USB 串口热插拔、导出 `.mfd`/dump/日志文件；EDR/`auditd` 关联授权时间窗。误报边界：合法发卡/备份、读卡器固件升级、批量盘点。
- **物理现场**：读卡器与天线状态、卡片交接记录、测试前后卡片可用性核对；Crypto1 类认证活动本身在主机日志不可见，需现场授权记录支持。
- **数据保护**：扇区内容、Key A/B、访问位、DESFire 应用密钥/会话密钥、CSN 等属于门禁凭据；不得写入仓库或持久日志。
- **核对清单**：
  1. 是否区分 MIFARE Classic 与 DESFire/LRP；不要用 Classic 的 Crypto1 工具处理 DESFire。
  2. `mf_nested` 参数中已知块/密钥与目标块/密钥类型是否明确；是否有授权与已知密钥前提。
  3. 是否把 `hardnested` 的未归档数据量/耗时说法当作已验证事实；写报告时标注待实测。
  4. DESFire 测试是否明确 `d40`/`ev1`/`ev2`/`lrp` 通道，是否检查 `AllowedChannelModes` 对应的命令权限。
  5. EV3 结论是否已核对 NXP 数据手册/安全目标；未核对时标「待核实」。
  6. 只读测试后是否验证卡片仍可被原门禁读卡器识别，sector trailer/访问位是否未变。

## 5. 来源与许可

- 上游：Proxmark3 Iceman，<https://github.com/RfidResearchGroup/proxmark3>，提交 `26c8edf8c1c01c7f48eafe80cbe9165ecfea8a23`，取得 2026-12-24；GPL-3.0，**独立归档，不并入自写 MIT 内容**；归档与校验见 [上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 公开报告与资料轮廓：Garcia 等 *Dismantling IClass*（iClass 部分见相邻拆解文档）、Crypto1/MIFARE Classic 公开分析报告、Proxmark3 源码注释、NXP MIFARE DESFire 公开产品介绍；NXP 完整规范与 ISO/IEC 14443 全文未取得/未归档。
- 许可与适用条件：本文自写部分采用 MIT；上游源码仍受 GPL-3.0 约束。仅用于授权学习、自有标签测试与防御评估；不提供克隆、写卡、改访问位或未授权门禁访问步骤。
- 证据状态：**来源报告**（未实测）。
