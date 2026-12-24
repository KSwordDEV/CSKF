# TETRA / DMR / P25 专网加密、鉴权与被动监测机制（R-DEEP-050）

证据状态：来源报告

本文面向授权专网安全评估、应急通信频谱监测与离线信号分析，梳理 ETSI TETRA（TEA1/2/3）、DMR Tier II/III 与 P25 Phase 1/2 的帧/时隙结构、加密与鉴权边界，并核对 `trunk-recorder`、`dsd`、`multimon-ng`、`osmo-tetra`（`tetra-rx`）在授权频段被动监测与离线回放中的真实输入输出与能力边界。本文对应 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 的 R-DEEP-050 行，与命令卡 [专网被动监测.md](../../无线与射频安全/命令卡/无线命令卡/专网被动监测.md) 配套阅读，并扩展 R-RF-14（[SDR接收.md](../../无线与射频安全/命令卡/无线命令卡/SDR接收.md)）的通用 IQ 采集入口。

证据状态说明：`来源报告` 表示本页综合上游源码静态阅读（2026-12-24 浅克隆归档）与 ETSI/TIA 公开规范摘要、公开安全研究结论（Midnight Blue 等对 TETRA 的公开研究）写成；未在本机编译上述工具、未接 SDR 硬件、未接收任何真实专网信号，也不持有或测试任何真实专网密钥。ETSI/TIA 标准全文未归档，具体字段位宽与鉴权消息编号写卡时核对标准原文。

## 1. 范围与安全/合规边界

- 对象：TETRA（V+D/空中接口，ETSI EN 300 392 系列与 EN 300 392-7 安全部分）；DMR（ETSI TS 102 361，Tier I/II 常规与 Tier III 集群，本文聚焦 Tier II/III）；P25（TIA-102，Phase 1 FDMA 与 Phase 2 TDMA）。
- 被动监测边界：只对自有或取得书面授权的频率、基站与终端做只读接收；使用屏蔽室、有线衰减耦合或授权外场监测。被动接收本身不向空口发送帧，但解调录音可能包含话单、身份标识（ISSI/UID、通话组 TGID）、语音内容和个人信息，必须按授权范围最小化保存、脱敏并在评估结束后清理。
- 回放边界：离线回放仅指对自有授权捕获的 IQ/WAV 文件在本地软件栈重放（不发射）；禁止把解密后的集群信令向真实空口发射重放。
- 密钥与凭据：正文和命令卡一律使用 `<KEY_HEX>`、`<KEYSTORE_FILE>`、`<MCC>`、`<MNC>` 等尖括号占位符，不写真实 K/SCK/CCK/DCK 密钥、真实 MCC/MNC 网络标识或真实通话组号；示例 IP 仅用回环 `127.0.0.1`。
- 上游原文归档说明与哈希：[上游原文/README.md](上游原文/README.md)、[SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 2. TETRA：多址、TEA1/2/3 密钥流与移动性管理鉴权

### 2.1 帧与协议栈落点

TETRA V+D 空中接口采用 TDMA（标准帧为 4 个业务时隙加控制/保护结构，同步由基站帧号 FN 组织），物理调制为 π/4-DQPSK。`osmo-tetra` 上游 README（未复制，仓库根目录 `README.md`）将其定位为实现 ETSI EN 300 392-2 中「MAC-blocks（type-1 bits）到 DQPSK 调制器输入比特（type-5 bits）之间」的部分，并指出需配合规范 Figure 8.5、8.6、9.3 和 19.12 阅读；编译依赖 `libosmocore`（上游 `src/Makefile` 的 `CFLAGS/LDLIBS` 使用 `pkg-config` 查找 `libosmocore`）。

协议分层在 `osmo-tetra/src/` 中按 `phy/`（突发生成与同步 `tetra_burst*`）、`lower_mac/`（卷积编码 `tetra_conv_enc`、交织 `tetra_interleave`、扰码 `tetra_scramb`、Viterbi 解码 `viterbi_cch`/`viterbi_tch`）与 `tetra_mac_pdu.c`/`tetra_llc.c`/`tetra_mle.c`/`tetra_mm_pdu.c`/`tetra_cmce_pdu.c` 组织（目录文件清单于 2026-12-24 核对，本批仅归档其中 6 个文件，见上游 README 未归档说明）。

### 2.2 密钥类型、KSG 类型与安全等级（源码可核对）

[osmo-tetra/src/crypto/tetra_crypto.c](上游原文/osmo-tetra/src/crypto/tetra_crypto.c) 用字符串表直接列出了 TETRA 密钥与密钥流生成器（KSG）体系：

- 第 44–50 行密钥类型表：`KEYTYPE_CCK_SCK` → `"CCK/SCK"`、`KEYTYPE_DCK` → `"DCK"`、`KEYTYPE_MGCK` → `"MGCK"`、`KEYTYPE_GCK` → `"GCK"`（`tetra_get_key_type_name` 第 53–56 行返回名称）。公开规范语义（来源报告，写卡时核对 ETSI EN 300 392-7 条款）：CCK（Common Ciphering Key，网络公共密钥）与 SCK（Shared Ciphering Key，共享密钥）用于空口加密；DCK（Derived Ciphering Key）由鉴权过程派生，MGCK（Modified Group Key）/GCK（Group Ciphering Key）用于组呼场景密钥管理。
- 第 58–68 行 `tetra_ksg_types`：列出 `KSG_TEA1`（`"TEA1"`）、`KSG_TEA2`（`"TEA2"`）、`KSG_TEA3`（`"TEA3"`）、`KSG_TEA4`–`KSG_TEA7`（`"TEA4"`–`"TEA7"`）以及 `KSG_PROPRIETARY`（`"PROPRIETARY"`，第 67 行）。注意源码把 TEA4–TEA7 也枚举在表内，**不代表现网设备普遍实现或开放这四种算法**；本批上游仅归档 TEA1/2/3 的实现文件。
- 第 79–85 行安全等级字符串表：`NETWORK_CLASS_1`/`CLASS_1`、`NETWORK_CLASS_2`/`CLASS_2`、`NETWORK_CLASS_3`/`CLASS_3`（另有 `CLASS_UNDEFINED`）。安全等级的公开规范含义（来源报告，写卡时核对 ETSI EN 300 392-7）：Class 1 为空口明文、Class 2 为空口加密（SCK 类）、Class 3 为端到端加密；密钥库解析器注释对配置值的解释见下段。

`load_keystore`（`tetra_crypto.c` 第 291 行起）用注释给出了自建测试密钥库的纯文本格式（第 293–303 行），关键原文：

> `network mcc 123 mnc 456 ksg_type 1 security_class 2`（上游注释中的格式示例行，第 297 行；`mcc`/`mnc` 在测试中应替换为 `<MCC>`/`<MNC>`）
> "key_type: 1 CCK/SCK, 2 DCK, 3 MGCK, 4 GCK"（第 301 行注释要点转录，原文带 `- ` 前缀）
> "key: 80-bit key hex string"（第 302 行注释：`key` 字段为 80-bit 十六进制密钥字符串）

该注释（第 298 行）还写明 `security_class` 取值说明 `"2 for SCK, 3 for CCK+DCK"`，并注明 `addr` 对 DCK/MGCK/GCK 相关（第 300 行原文 `currently unimplemented`，第 302 行附近注明 `key_num` 相关 `currently unimplemented`）。阅读该实现时以源码「当前未实现」注释为准，不要把配置解析成功等同于完整密钥协商链路已支持。

### 2.3 TEA1/2/3 密钥流生成器的结构与来源报告结论

本批归档了 Midnight Blue B.V.（2023，Wouter Bokslag，SPDX `AGPL-3.0+`）编写的三个独立实现：

- TEA1：[tea1.c](上游原文/osmo-tetra/src/crypto/tea1.c) `tea1`（第 131 行）签名 `void tea1(uint32_t dwFrameNumbers, const uint8_t *lpKey, uint32_t dwNumKsBytes, uint8_t *lpKsOut)`；内部先调 `tea1_expand_iv(dwFrameNumbers)`（第 51–56 行，将 32 位帧号/短 IV 与常量 `0x96724FA1` 异或、字节循环左移后拼成 64 位 `qwIvReg`），再调 `tea1_init_key_register(lpKey)`（第 93–99 行）生成 32 位密钥寄存器：

> `for (int i = 0; i < 10; i++)`（第 95 行）
> `dwResult = (dwResult << 8) | g_abTea1Sbox[((dwResult >> 24) ^ lpKey[i] ^ dwResult) & 0xff];`（第 96 行）

  这段代码静态揭示两点：输入密钥读取 `lpKey[0..9]` 共 10 字节（80-bit），但经 S-Box 压缩进 32 位 `dwResult` 密钥寄存器；随后 `tea1_inner`（第 103 行起）用帧号 IV 寄存器与密钥寄存器逐轮产生密钥字节，且初始跳轮参数（如第 126 行 `dwNumSkipRounds = 19`）参与流初始化。
- TEA2 与 TEA3：[tea2.c](上游原文/osmo-tetra/src/crypto/tea2.c) `tea2`（第 98 行）与 [tea3.c](上游原文/osmo-tetra/src/crypto/tea3.c) `tea3`（第 96 行）同样以 `dwFrameNumbers` 派生 64 位 IV 寄存器（`tea2_expand_iv`，第 53 行），采用各自不同的 S-Box 与两张 LUT（如 `tea2.c:31-33` `g_abTea2LutA/LutB/Sbox`）迭代输出密钥流。三者均体现 TETRA 空口流加密的同步特性：**密钥流依赖当前帧号等时序输入**，帧号同步错误会直接导致解出的明文比特流错乱。
- 来源报告结论（非本机密码分析结果）：TETRA 的 TEA1/2/3 原本由 ETSI/TCM 保密设计；Midnight Blue 在 2023 年公开研究中通过逆向披露了 TEA1/TEA2/TEA3 等实现，并对 TEA1 密钥调度中的状态/密钥有效强度问题提出公开批评（与上述 10 字节密钥被压缩为 32 位密钥寄存器的代码结构相呼应）。对于安全评估，核对重点应放在：现网是否仍在 Class 1 明文空口运行、是否允许回落到低安全等级、TEA1 是否仍作为唯一强制算法，以及密钥更新与 DCK 派生流程是否符合现行 ETSI 修订规范（写卡时核对 ETSI EN 300 392-7 最新修订）。

### 2.4 鉴权与位置管理 PDU

[tetra_mm_pdu.c](上游原文/osmo-tetra/src/tetra_mm_pdu.c) 第 26–35 行的 MM PDU 名称表给出移动性管理层可识别的控制消息（第 28 行 `{ TMM_PDU_T_D_AUTH, "D-AUTHENTICATION" }`，第 32–35 行 `D-LOCATION UPDATE ACCEPT/COMMAND/REJECT/PROCEEDING`）。公开规范（来源报告）：TETRA 支持网络对移动台鉴权以及移动台对网络的相互鉴权（基于挑战-响应与鉴权算法，鉴权结果可用于派生 DCK/CCK 等密钥），位置更新过程与鉴权可联动。

检测与被动分析要点：

- 被动监听能看到 MM PDU 类型（如 `D-AUTHENTICATION`、位置更新命令/接受/拒绝）是否出现、发生频率与失败重试比例，但**看不到空口加密负载的明文内容**；即使空口加密开启，帧头/MAC 层时隙分配、同步序列和某些控制信令字段的可见程度取决于规范保护范围（字段级加密边界写卡时核对 ETSI EN 300 392-7）。
- 若被动解码长期只能看到 MM 信令而看不到解密业务，且业务帧呈现高熵或持续报解密失败，优先判断为空口加密或密钥不匹配，不要把「听不到语音」误判为「无业务」或「信号差」。

## 3. DMR：Tier II / Tier III 时隙、同步字与隐私

DMR 采用 12.5 kHz 信道、4FSK（4 电平频移键控，1 个 dibit 承载 2 bit）与 2 时隙 TDMA（每帧 30 ms、每时隙 15 ms，毛数据速率约 9.6 kbps；以上为公开标准参数概述，写卡时核对 ETSI TS 102 361-1）。Tier II 为常规专网（直接模式或单/多中继台，2 个 TDMA 时隙），Tier III 为集群模式（控制信道 + 话务信道、LCN 逻辑信道号到频点的映射）。

被动解码工具 `dsd` 的源码提供了核对同步与帧分类的直接依据：

1. 同步字区分基站与移动台方向：[dsd_main.c 未归档，宏位于上游 `include/dsd.h` 第 251–254 行，在线核对] `DMR_BS_DATA_SYNC = "313333111331131131331131"`、`DMR_BS_VOICE_SYNC = "131111333113313313113313"`、`DMR_MS_DATA_SYNC = "311131133313133331131113"`、`DMR_MS_VOICE_SYNC = "133313311131311113313331"`。字符串中 `1/3` 对应 4 电平符号的判决序号而非原始 ASCII 1/3 比特；分析 I/Q 或音频时电平极性反转会直接影响同步匹配。本地归档的 [dmr_voice.c](上游原文/dsd/src/dmr_voice.c) 第 176–198 行在语音突发中提取 24 个 dibit 与同步串比对（第 198 行 `strcmp (sync, DMR_BS_DATA_SYNC) == 0` 或 `DMR_MS_DATA_SYNC` 分支进入数据/信令处理），并支持 `inverted_dmr`（第 60、78、187 行）翻转极性。
2. 数据突发类型分类：[dmr_data.c](上游原文/dsd/src/dmr_data.c) 第 133–173 行通过 `state->fsubtype` 输出：
   - 第 133 行 `" PI Header    "`（Privacy Indicator Header，隐私/加密指示头）
   - 第 137 行 `" VOICE Header "`、第 145 行 `" CSBK         "`（Control Signalling Block，集群控制信令块）
   - 第 141 行 `" TLC          "`、第 149 行 `" MBC Header   "`、第 153 行 `" MBC          "`（Multi-Burst Control/帧块）
   - 第 157 行 `" DATA Header  "`、第 161 行 `" RATE 1/2 DATA"`、第 165 行 `" RATE 3/4 DATA"`、第 173 行 `" Rate 1 DATA  "`、第 169 行 `" Slot idle    "`
   未加密的控制面（CSBK/LC 链路控制字段）在被动解码时可读；PI Header 的字段编码与 DMR 隐私算法选项（Basic Privacy、Enhanced Privacy 及厂商专有加密套件）按 ETSI TS 102 361-4/具体厂商文档核对（写卡时核对 ALGID/密钥索引位宽）。`dmr_data.c` 与 `dmr_voice.c` 本身只做帧分类、同步判断与声码器前解交织，不含 RC4/AES 解密实现，不能指望原版 `dsd` 解开加密 DMR 话音。
3. Tier II 与 Tier III 观测差异：
   - Tier II（常规）：通常无集群控制信道，频点固定，可直接用常规录音机或对特定频点解调；突发可见 CSBK、VOICE Header、PI Header 与空闲时隙（`Slot idle`）。时隙 1/2 上同时出现 BS 与 MS 同步字是上下行交替的典型特征。
   - Tier III（集群）：需要识别控制信道（CC）上的 CSBK 信令并维护 LCN→频率映射表。[config-dmr-trunked.json](上游原文/trunk-recorder/examples/config-dmr-trunked.json) 第 11–20 行展示 `type: "dmr"` 系统配置：`dmrRecorders`（按活动 TDMA 时隙分配录音器）、`squelch`、`shortName` 与 `lcnTable`；第 18–21 行注释明确说明：若已知 LCN↔频点则配置 `lcnTable`，否则删除 `lcnTable` 改用 `channels`（解码器按出现顺序为每个新 LCN 声明一个频点），两者可混用且 `lcnTable` 优先。`lcnTable` 写错会导致录音器把语音录到错误频点，表现为有授权控制但无有效语音或大量短促误录音。
4. 鉴权：DMR 标准与厂商实现包含注册/设备接入控制与部分鉴权扩展，但许多 Tier II 常规系统完全依赖「频点 + 色码（Color Code，类似亚音/数字信道过滤参数，不具密码学强度）+ 可选隐私密钥」工作；Color Code 不是认证或加密手段。Tier III 是否启用鉴权、是否允许未注册电台请求临时组（Write/Group 类信令）需按具体 ETSI TS 102 361-2 实现与厂商配置核对（写卡时核对）。

## 4. P25：Phase 1 / Phase 2 帧与 ALGID 加密指示

### 4.1 Phase 1（FDMA）与 Phase 2（TDMA）差异

- Phase 1：12.5 kHz 信道、FDMA、单载波业务，空中 4 电平信令（C4FM/兼容 QPSK 解调），语音编码使用 IMBE；Trunking 使用控制信道与语音信道分组（语音帧分为 LDU1/LDU2，头部为 HDU）。
- Phase 2：2 时隙 TDMA（每载波 2 个逻辑时隙，等效 6.25 kHz 频谱效率），使用 AMBE 声码器与扩展/链接控制信令；本地归档的 [p25p2_tdma.cc](上游原文/trunk-recorder/lib/op25_repeater/lib/p25p2_tdma.cc) 第 100–138 行构造器接收 `int slotid` 并在第 138 行断言 `assert (slotid == 0 || slotid == 1)`，第 131 行初始化 `encrypted_voice(-1)`；第 51–79 行实现 P25 Phase 2 的 12 位 CRC（`crc12`，第 54 行注释 `// p25 p2 crc 12 poly`，生成多项式常量 `{1,1,0,0,0,1,0,0,1,0,1,1,1}`，第 71 行返回 `crc ^ 0xfff`）。因此 Phase 2 离线解码或回放时必须指定正确的时隙，且信令帧完整性可用 CRC-12 复核。

### 4.2 HDU/LDU 中的 MI、MFID、ALGID 与 Key ID

P25 Phase 1 的 HDU（Header Data Unit）把加密参数明文通告给参与方。本地归档的 [p25p1_hdu.c](上游原文/dsd/src/p25p1_hdu.c) `processHDU`（第 216 行起）声明缓冲区（第 218 行）：

> `char mi[73], mfid[9], algid[9], kid[17], tgid[17], tmpstr[255];`

其中 `hex_data` 定义为 `char hex_data[20][6]`（第 226 行注释 `// Data in hex-words (6 bit words). A total of 20 hex words.`；第 173 行把相邻两格拼成 dibit，说明每个单元存的是单个 `'0'/'1'` 位字符）。据此，第 310–311 行起的 `mi` 取 72 个位字符（MI 72 bit），第 402–409 行的 `algid` 取 8 个位字符（ALGID 8 bit），第 412 行起的 `kid` 取 16 个位字符（Key ID 16 bit），`mfid` 为 Manufacturer ID。第 402–404 行注释逐字写明 ALGID 的作用：

> "The important algorithm ID. This indicates whether the data is encrypted and if so what is the encryption algorithm used."
> "A code 0x80 here means that the data is unencrypted."（第 404 行）

由此可得两个可静态验证的结论：

1. `0x80` 是 P25 明文（未加密）ALGID；被动监听即使不做语音解密，只要解析出 HDU/LDU 中的 ALGID 与 Key ID，就能判断某通话是明文、加密、使用了哪个算法编号以及密钥槽位 Key ID（Key ID 不等于密钥本体）。
2. MI（Message Indicator，72 bit）是流密码/分组模式语音加密的同步或初始向量输入之一；MI 每次通话变化是正常密码行为，不能作为「重放攻击」唯一判据（固定 MI 重复出现才构成异常核对线索）。

### 4.3 OP25 / trunk-recorder 的加解密实现边界

本地归档的 [p25_crypt_algs.cc](上游原文/trunk-recorder/lib/op25_repeater/lib/p25_crypt_algs.cc)（内置于 `trunk-recorder` 的 `lib/op25_repeater`，GPL-3.0+）揭示了该快照下 P25 解密能力的真实边界：

- 第 53–57 行 `key()`：`if ((keyid == 0) || (algid == 0x80)) return;` —— 明文算法 `0x80` 或 Key ID 为 0 不进入密钥库。
- 第 62–90 行 `prepare()`：先按 `keyid` 查找密钥表 `d_keys`（找不到时第 71 行打印 `p25_crypt_algs::prepare: keyid[0x%x] not found` 并返回 `false`），随后 `switch (algid)` 中**只有 `case 0xaa: // ADP RC4`**（第 80–85 行）成功设置参数并生成密钥流，`default:` 分支直接 `break` 返回 `false`；第 101 行 `process()` 同样只处理 `case 0xaa`（ADP RC4 解密，密钥流生成见第 171–212 行 `adp_keystream_gen`，每 256 字节 S 盒置换循环）。
- 这意味着本快照的内置 `p25_crypt_algs` 只实现了 `0xAA`（ADP RC4）一种加密 ALGID 的解算；P25 常见的 DES/3DES/AES 等其他 ALGID 编号（具体数值写卡时核对 TIA-102 算法标识表）在此代码路径下会落到 `default` 失败分支，表现为**能录到控制面与 MI/ALGID，但解不出该通话话音**。这不代表 P25 标准本身只有 RC4，也不排除其他商业工具或外部插件支持更多算法。
- P25 鉴权与密钥管理（来源报告，写卡时核对 TIA-102 系列）：P25 支持 OTAR（空中密钥下发）与设备/单元鉴权机制，但是否开启取决于系统配置；空口是否加密由 ALGID/Key ID 直接反映，不能凭「专网电台」推定必然加密。Phase 1 帧的 NAC（Network Access Code，网络接入码）类似网络过滤标识，同样不等于密码学鉴权。

## 5. 被动监测与离线回放工具链核对

| 工具 | 固定版本 / 提交 | 真实输入 | 可解/可观测对象 | 不能做的事与常见误用 |
| --- | --- | --- | --- | --- |
| `trunk-recorder` | `c26a1041472fcc57fa67b47e67aaa4e51dea1a28`（GPL-3.0） | USB SDR（`driver` 取 `"usrp"`/`"osmosdr"`/`"iio"`，见上游 `docs/CONFIGURE.md`）或 `device` 中 `file=...,freq=...,rate=...` 离线 IQ 文件（上游 `examples/config-iq-file.json`） | P25 Phase 1/2 与 DMR Tier III 集群控制信道跟踪、按通话建立录音（`type: "p25"`、`"dmr"`、`"smartnet"`、常规类型等）；参数 `--config/-c`（上游 `main.cc:136`） | 本提交检索系统类型时未发现 `"tetra"` 类型，**不要拿它当 TETRA 解调器**；它默认不解密 `0xAA` 以外的 P25 加密算法；实时模式下接收频点落在 `center` 附近采样带宽内才有效（上游 `docs/CONFIGURE.md` 建议避免把中心频点压到目标信道上并留出带外余量） |
| `dsd` | `59423fa46be8b41ef0bd2f3d2b45590600be29f0`（主体 ISC） | 判别器音频输入设备（`-i <device>`，`-` 读标准输入管道）或已保存的 MBE 文件（`-r <files>`）；采样率常量 `SAMPLE_RATE_IN = 48000`（上游 `include/dsd.h:46`） | `-fa` 自动帧检测（默认），`-fr` 仅 DMR/MOTOTRBO，`-f1` 仅 P25 Phase 1；输出帧子类型、ALGID/MI 提示与可选语音 WAV（`-w <file>`） | 不能直接读 GNU Radio 复数 IQ 文件，必须前置解调/限幅滤波成判别器音频；`-fa` 说明中标注 ProVoice 等带 `*` 的格式不能自动检测（上游 `dsd_main.c:288-320`）；不支持 TETRA 与 P25 Phase 2 的原版解码（以该提交帮助输出为准） |
| `multimon-ng` | `4b396ad966dc4169f584d57db9ff69d8fec9a430`（GPL-2.0，未复制源文件，在线核对 `unixinput.c`） | `-t wav`（依赖 SoX）或 `-t raw`（单声道 16-bit 有符号整数原始样本，输入采样率须与解调器匹配、通常 22050 Hz，`unixinput.c:1002`）；文件 `-` 或省略文件读 stdin | POCSAG、FLEX/FLEX_NEXT、MPT1327、AFSK/DTMF 等模拟/传呼/数传信令（`unixinput.c:995`） | **不内置 TETRA、DMR 或 P25 数字语音帧解调器**；本卡把它用于同一监测站点的 POCSAG/MPT1327 背景信令或音频格式链路核对，不能拿 `-a TETRA` 或 `-a DMR` 去试（会得到未知解调器错误） |
| `tetra-rx`（osmo-tetra） | `e0f1dc95be43e7531f029a636d76e7e6eabca4fc`（AGPL-3.0+） | `Usage: %s [-d DUMPDIR] <file_with_1_byte_per_bit>`（`tetra-rx.c:70`）：每字节 1 bit 的解调后比特流文件；`-k <file>` 加载密钥库，`-d` 导出目录 | TETRA MAC/LLC/MM 上层解析与可选密钥库解密；启动时执行 `tetra_gsmtap_init("localhost", 0)`（`tetra-rx.c:80`）把解码帧以 GSMTAP 发往本机 `localhost` | 不能直接吃原始 IQ（需前置解调链路转为比特流；上游 `src/Makefile` 同时构建 `float_to_bits` 工具，且 `tetra-rx` 链接 phy/mac/crypto 静态库）；运行环境需 Linux/libosmocore，涉及本地 tun 接口时关注网络命名空间隔离 |

`trunk-recorder` 配置离线 IQ 回放时，`device` 字符串可写成 `"file=<IQ_FILE>,freq=<CENTER_FREQ_HZ>,rate=<SAMPLE_RATE>,repeat=false,throttle=true"`（`repeat=false` 避免无限循环读旧样本，字段组合依据上游 `examples/config-iq-file.json` 的 `file=debug-out.iq,freq=...,rate=...,repeat=true,throttle=true` 改写），具体 SDR 源插件是否支持 `file=` 设备字符串取决于 `gr-osmosdr` 对 file source 的支持，写卡时核对所用 OsmoSDR 版本。

## 6. 检测观测与核对清单

### 6.1 信号、日志与事件字段

| 观测面 | 信号 / 日志字段 | 关注判据 | 误报边界 |
| --- | --- | --- | --- |
| 被动射频监测（监测站侧） | SDR USB 插拔/驱动加载事件、进程创建命令行（`trunk-recorder --config=`、`dsd -fr`、`multimon-ng -a ...`、`tetra-rx -d`）、录音目录文件增长 | 非授权时段或非授权主机出现监听/录音进程、大批量话务 WAV/MBE 文件写入 | 网管/应急频谱日常例行监测、授权测试窗口内的审计任务；按工单时间窗和主机白名单过滤 |
| `trunk-recorder` 运行日志 | `control_channels` 锁定状态、系统 `shortName`、`sync timeout`（上游代码中存在 `[dmr] sync timeout` 日志文本）、`logLevel`/`logFile` 配置 | 频繁 sync timeout、控制信道切换失败、大量空录音或 `lcnTable` 错配导致的短录音峰值 | 基站正常倒换控制信道、信号弱/遮挡、邻频干扰或接收机增益设置过高削波 |
| 加解密提示与帧统计 | P25 HDU/LDU 的 `ALGID`、`Key ID`、`MI` 变化率；DMR `PI Header` 计数；TETRA `D-AUTHENTICATION` 与位置更新拒绝计数 | 明文通话（`0x80`）承载敏感调度内容、同一 Key ID 长时间不变、鉴权拒绝突增（可能是重放/异常终端试探）、MI 跨通话重复 | 正常的应急互操作明文通道、测试机出厂密钥未更换、核心网鉴权服务器维护窗口 |
| `tetra-rx` 本地输出 | 本机 `localhost`（`127.0.0.1`）上的 GSMTAP UDP 流量、本地 tun 接口创建与路由表新增 | 非 `tetra-rx` 测试时段出现本机 GSMTAP 端口流量或异常 tun 网卡/路由变更 | Wireshark/其他测试工具的 GSMTAP 注入回放（源进程非 `tetra-rx`）；多网命名空间下接口名混淆 |
| 密钥与凭据保护面 | 密钥库文件 `<KEYSTORE_FILE>` 的访问审计、含密钥配置仓库权限与版本提交记录 | 明文 80-bit 密钥被提交到共享目录或 Git、非测试人员读取密钥库 | 空占位符或全零测试密钥（无保密性但仍应避免误带真实值） |

### 6.2 误报边界与 ATT&CK 映射

- 误报总原则：「解不出话」≠「被攻击」（可能是加密已开启、ALGID 不受支持、采样率/ppm 偏差或 LCN 映射错）；「收到信令」≠「已入侵」（被动接收在目标专网基站侧通常不产生可区分的空口信令日志，不要用空口无告警推断无人监听）。
- ATT&CK technique ID：对 TETRA/DMR/P25 空口被动监听、专网射频侧干扰或加密配置缺陷，ATT&CK Enterprise 没有已核实的一对一专用技术 ID（不要套用 T1669 Wi-Fi 或 T1071 应用层协议）。ATT&CK ID 统一标 **写卡时核对**（核对企业/ICS/移动对应矩阵以及数据窃听类 Tapping/Monitor 相关条目）；但上述日志字段、进程名和 GSMTAP 本地流量观测点可直接用于 SIEM/EDR 规则编写。

## 7. 授权测试核对步骤（离线优先）

1. 先用离线 WAV/RAW PCM 文件验证 `dsd` 与 `multimon-ng` 的格式链路（管道输入、采样率与极性 `-xr`/`inverted_dmr`），不接天线、不发射。
2. 再用自有授权 IQ 录制文件通过 `trunk-recorder` 的 file source 配置离线回放，核对 `control_channels`、`modulation`（P25 `qpsk` 等，按上游样例核对）与 DMR `lcnTable` 映射准确性，确认录音文件生成与日志字段。
3. 最后在屏蔽室或经书面授权的外场时间窗接入 SDR 被动接收，全程关闭一切发射功能（软件只建 RX 流图/接收源），记录开始/结束时间、中心频率、采样率、ppm 和观测到的 ALGID/密钥槽位，实验后按第 6.1 节与命令卡的清理节处理录音和密钥库副本。

## 8. 来源与许可

- 来源项目 1：`osmocom/osmo-tetra`，<https://github.com/osmocom/osmo-tetra>，默认分支浅克隆，固定提交 `e0f1dc95be43e7531f029a636d76e7e6eabca4fc`；取得时间 2026-12-24；许可 AGPL-3.0-or-later（[上游原文/osmo-tetra/COPYING](上游原文/osmo-tetra/COPYING)）。**独立归档，不并入自写 MIT 内容**；库内引用文件见 [tetra_crypto.c](上游原文/osmo-tetra/src/crypto/tetra_crypto.c)、[tea1.c](上游原文/osmo-tetra/src/crypto/tea1.c)、[tea2.c](上游原文/osmo-tetra/src/crypto/tea2.c)、[tea3.c](上游原文/osmo-tetra/src/crypto/tea3.c)、[tetra_mm_pdu.c](上游原文/osmo-tetra/src/tetra_mm_pdu.c)；`src/tetra-rx.c` 与 `src/Makefile` 未复制，按同一提交在线核对。
- 来源项目 2：`szechyjs/dsd`，<https://github.com/szechyjs/dsd>，默认分支浅克隆，固定提交 `59423fa46be8b41ef0bd2f3d2b45590600be29f0`；取得时间 2026-12-24；许可主体 ISC（[上游原文/dsd/COPYRIGHT](上游原文/dsd/COPYRIGHT)，含 dstar/fcs/descramble 文件 GPL-2.0 例外声明，本批归档源文件均为 ISC 头）。非 MIT 上游独立归档，不并入自写 MIT 内容。库内原文见 [dmr_data.c](上游原文/dsd/src/dmr_data.c)、[dmr_voice.c](上游原文/dsd/src/dmr_voice.c)、[p25p1_hdu.c](上游原文/dsd/src/p25p1_hdu.c)、[p25p1_ldu1.c](上游原文/dsd/src/p25p1_ldu1.c)；`src/dsd_main.c` 与 `include/dsd.h` 按同一提交在线核对未复制。
- 来源项目 3：`robotastic/trunk-recorder`，<https://github.com/robotastic/trunk-recorder>，默认分支浅克隆，固定提交 `c26a1041472fcc57fa67b47e67aaa4e51dea1a28`；取得时间 2026-12-24；许可 GPL-3.0（[上游原文/trunk-recorder/LICENSE](上游原文/trunk-recorder/LICENSE)）。**独立归档，不并入自写 MIT 内容**。库内原文见 [p25_crypt_algs.cc](上游原文/trunk-recorder/lib/op25_repeater/lib/p25_crypt_algs.cc)、[p25p2_tdma.cc](上游原文/trunk-recorder/lib/op25_repeater/lib/p25p2_tdma.cc) 与 `examples/` 两份 JSON 样例；`trunk-recorder/main.cc`、`docs/CONFIGURE.md` 与 `examples/config-iq-file.json` 在线核对未复制。
- 补充核对未归档项目：`multimon-ng`（<https://github.com/EliasOenal/multimon-ng>，提交 `4b396ad966dc4169f584d57db9ff69d8fec9a430`，GPL-2.0，在线核对 `unixinput.c` 第 953–1003 行与 `multimon.h` 解调器声明，未复制文件）。
- 标准与公开研究：ETSI EN 300 392-2 / EN 300 392-7（TETRA）、ETSI TS 102 361-1/-2/-4（DMR）、TIA-102 系列（P25）全文未归档，具体字段位宽、ALGID 表（除源码已证实的 `0x80` 与 `0xAA` 外）及鉴权协议号均标注写卡时核对；TEA1 密钥强度批评来自 Midnight Blue 公开研究（与 `osmo-tetra` 2023 年归档实现同源公开背景，属来源报告）。
- 自写正文与组织：MIT；适用条件：仅用于授权频段被动监测、自有离线信号回放与防御规则验证，禁止在未获许可的频段发射或对第三方通信解密传播。
- 证据状态：来源报告。
