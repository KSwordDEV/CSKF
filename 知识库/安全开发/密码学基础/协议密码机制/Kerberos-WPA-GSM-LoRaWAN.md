# 协议密码机制：Kerberos AES-CTS/FAST、WPA3/SAE、GSM A5/1–A5/3 与 LoRaWAN 1.0.4/1.1 CMAC

## 标题与范围

本文按协议层拆解四组常见但容易被混淆的密码机制：Kerberos 的 AES-CTS 加密类型与 FAST 预认证框架、WPA3 的 SAE（Dragonfly）口令要素派生与提交确认、GSM A5/1–A5/3 流密码结构、LoRaWAN 1.0.4/1.1 的 AES-128 CMAC 消息完整性码。目标是给出可逐行核对的上游源码/标准位置、机制前提、检测观测与误报边界，对应防守侧 B-IDN-02 / B-NET-05 / B-RF-03 的协议密码层。

证据状态：**静态摘录**。上游原文与逐文件 SHA-256 见 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)（14 条）；未编译运行任何上游实现，未接入真实 KDC、无线 AP、GSM 网络或 LoRa 网关。

## 1. Kerberos：AES-CTS 与 FAST

上游依据：[RFC 4120](上游原文/rfc/rfc4120.html)、[RFC 6113 §5.4.1](上游原文/rfc/rfc6113.html)、[krb5 `aes.c` L239-296](上游原文/krb5/src/lib/crypto/builtin/enc_provider/aes.c)、[`enc_dk_cmac.c` L52-75](上游原文/krb5/src/lib/crypto/krb/enc_dk_cmac.c)、[`fast.c` L52-89](上游原文/krb5/src/lib/krb5/krb/fast.c)。

- **AES-CTS 密文窃取**：Kerberos 的 `aes128-cts-hmac-sha1-96` / `aes256-cts-hmac-sha1-96` 与 AES-SHA2 系列均用 CBC 加密文窃取处理非整块明文，避免填充长度泄露。[`aes.c` L239-296](上游原文/krb5/src/lib/crypto/builtin/enc_provider/aes.c) 的 `krb5int_aes_encrypt()` 对 `nblocks == 1` 直接单块 CBC；否则用 `while (nblocks > 2)` 加密除最后两块外的连续块（注释 "don't touch the last two blocks"），最后取 `blockN2`、`blockN1`，依次 `cbc_enc(key, blockN2, 1, iv)`、`cbc_enc(key, blockN1, 1, iv)`，再按逆序写回并更新 `ivec`。解密路径（`aes.c` L304-362）用 `last_len = input_length - (nblocks - 1) * AES_BLOCK_SIZE` 补齐末块并通过 `blockN1 + last_len` 拷贝恢复长度。
- **派生密钥与完整性**：[`enc_dk_cmac.c` L2、L52-75](上游原文/krb5/src/lib/crypto/krb/enc_dk_cmac.c) 注明 "Derived-key enctype functions using CMAC"，通过 `DERIVE_SP800_108_CMAC` 派生加密密钥 `Ke` 与完整性密钥 `Ki`，`krb5int_dk_cmac_encrypt()`（L87-121）用 `krb5int_cmac_checksum()` 生成 trailer；解密侧（L137-171）先校验 CMAC 再解密。这区别于旧 `hmac-sha1-96` 的 HMAC 派生方式。
- **FAST 预认证**：[RFC 6113 §5.4.1](上游原文/rfc/rfc6113.html) 原文："Any FAST armor scheme MUST provide a fresh armor key for each conversation." 与 "An armor key is used to encrypt pre-authentication data in the FAST request and the response." 唯一定义的 `FX_FAST_ARMOR_AP_REQUEST` 以 AP-REQ 中的票据会话密钥与 Authenticator 子密钥共同派生：`armor_key = KRB-FX-CF2(subkey, ticket_session_key, "subkeyarmor", "ticketarmor")`，保证客户端与 KDC 双方都参与 armor key。MIT krb5 的 [`fast.c` L78-89](上游原文/krb5/src/lib/krb5/krb/fast.c) 对应调用 `krb5_c_fx_cf2_simple(context, subkey, "subkeyarmor", &out_creds->keyblock, "ticketarmor", &armor_key)` 并设 `armor->armor_type = KRB5_FAST_ARMOR_AP_REQUEST`。
- **安全意义**：FAST 把 AS-REQ 的预认证数据包在已加密/完整性保护的通道内，降低离线口令猜测与预认证数据窃取面；RFC 6113 §5.4.1 同时要求实现维护「armor 是否认证 KDC」的状态，若 armor 不认证 KDC 且替换 reply key，则必须使用认证 KDC 的 FAST factor。

### 1.1 加密类型与密钥派生对照

| 加密类型族 | 机密性原语 | 完整性原语 | 密钥派生与源码位置 |
| --- | --- | --- | --- |
| `aes128/256-cts-hmac-sha1-96` | AES-CTS（密文窃取，无填充） | HMAC-SHA1-96 | `krb5/src/lib/crypto/builtin/enc_provider/aes.c` L239-362 |
| `aes128/256-cts-hmac-sha256-128` | AES-CTS（同上） | CMAC-SHA256 派生 | `krb5/src/lib/crypto/krb/enc_dk_cmac.c` L52-75、L87-171 |
| `aes128/256-cts-hmac-sha384-192` | AES-CTS（同上） | CMAC-SHA384 派生 | `enc_dk_cmac.c` 同一派生框架（`DERIVE_SP800_108_CMAC`） |

`enc_dk_cmac.c` 的 `krb5int_dk_cmac_encrypt()` / `decrypt()` 均先按 SP800-108 CMAC 派生 `Ke`/`Ki`，再用 `krb5int_cmac_checksum()` 生成或校验 trailer；解密路径在校验失败时返回错误而非输出未认证明文。旧 `des-cbc-crc`、`rc4-hmac` 等类型已不建议使用，应通过 KDC 策略与客户端 `default_tkt_enctypes` 收敛到 AES-SHA2。

## 2. WPA3 / SAE（Dragonfly）

上游依据：[hostap-wpa3 `src/common/sae.c` L31-58、L145-192、L281-321](上游原文/hostap-wpa3/src/common/sae.c)、[`sae.h`](上游原文/hostap-wpa3/src/common/sae.h) 与 [COPYING/README](上游原文/hostap-wpa3/COPYING)。

- 组选择：`sae.c` L31-58 先检查 `dragonfly_suitable_group(group, 0)`，再区分 ECC 组与 FFC 组（日志 "SAE: Selecting supported ECC group %d" / "FFC group %d"）；L42-58 的安全含义是拒绝不合适组（如过小组），而不是接受任意通告组。
- **Hunting-and-Pecking**：[L145-192](上游原文/hostap-wpa3/src/common/sae.c) 的 `sae_test_pwd_seed_ecc()` 注释直接给出 "pwd-value = KDF-z(pwd-seed, 'SAE Hunting and Pecking', p)"，用 `sha256_prf_bits()` 生成候选 x 坐标，随后 `const_time_memcmp()` 与 `const_time_fill_msb()` 生成常量时间掩码，`dragonfly_is_quadratic_residue_blind()` 盲检二次剩余；注释明确 "go through them regardless to minimize externally observable differences in behavior"，即不因候选越界而提前返回，以减少口令枚举侧信道。FFC 路径见 L194-213 的 `sae_test_pwd_seed_ffc()`。
- 提交与确认：SAE 以 PWE 派生 `own_commit_element` / `peer_commit_element`，经 Commit/Confirm 两轮交换完成相互认证并生成 PMK；[sae.h](上游原文/hostap-wpa3/src/common/sae.h) 给出 `sae_data` 与 `sae_state` 结构。WPA3-Personal 相对 WPA2-PSK 的改进在于口令不再直接作为 PMK，且每次关联使用新鲜元素，抵抗离线字典攻击；上游 hostap 研究分支还包含 SAE-PK 扩展（`sae_pk.c` 未归档）。
- 常量时间分支核对：`sae_test_pwd_seed_ecc()` 在 `cmp_prime >= 0` 时并不提前 `return`，而是用 `const_time_fill_msb()` 生成掩码并继续执行 `dragonfly_is_quadratic_residue_blind()`，最后 `const_time_select_int(in_range, res, 0)` 选择结果；这种「全路径执行 + 掩码选择」是避免通过响应时间/功耗区分候选口令的常见做法，审计自研 SAE 实现时应作为必查项。
- 边界：IEEE 802.11i/802.11ax 规范正文未归档；组标识、PWE 编码与 anti-clogging token 细节需写卡时按现行标准与目标实现版本核对。

## 3. GSM A5/1–A5/3

上游依据：[libosmocore `src/gsm/a5.c` L23-26、L76-97、L137-151、L163-200](上游原文/libosmocore/src/gsm/a5.c)；**GPL-2.0-or-later 独立归档，不并入自写 MIT 内容**。

- [a5.c L23-26](上游原文/libosmocore/src/gsm/a5.c) 头部说明："Full reimplementation of A5/1,2,3,4 (split and threadsafe)"，并引用关于 GSM A5/1 与 A5/2 "voice privacy" 算法公开分析的文献。
- **A5/1**：三个移位寄存器（R1/R2/R3）由多数时钟函数 `_a5_12_majority()`（L137）决定每轮哪些寄存器前进；`_a5_1_clock()`（L168-185）中当 `force || maj == cb[i]` 时对该寄存器调用 `_a5_12_clock()`；输出 `_a5_1_get_output()`（L193-199）为三寄存器抽头位异或。输入为 8 字节会话密钥 `Kc` 与帧号 `fn`，生成上下行各 114 bit 密钥流（`_a5_1()`，L200-235）。A5/1 设计强度弱，已有公开的实时破解与时间-内存折中分析，只应作为历史协议与教学/授权 RF 靶场对象。
- **A5/2**：为 A5/1 的弱化出口版本，同样基于三寄存器但时钟/抽头更弱，禁止在真实网络中使用。
- **A5/3**：[L76-97](上游原文/libosmocore/src/gsm/a5.c) 的 `_a5_3()` 注释给出依据 "3GPP TS 55.216, 3GPP TR 55.919 and ETSI TS 135 202 with slight simplifications (CE hardcoded to 0)"；实现先将 64-bit `Kc` 经 `osmo_c4()` 扩展为 128-bit `ck`，再调用基于 KASUMI 的 `_a5_4()`（L70-72 中 `_kasumi_kgcore(..., 114)`）生成 114 bit 流。A5/3 强度显著高于 A5/1，部署应强制 A5/3 或 A5/4 并拒绝 A5/1/A5/2 降级。

## 4. LoRaWAN 1.0.4 / 1.1：AES-128 CMAC MIC

上游依据：[`brocaar/lorawan` `phypayload.go` L132-133、L173-211、L687-779](上游原文/lorawan/phypayload.go)、[LICENSE](上游原文/lorawan/LICENSE)。

- `MIC` 为 4 字节（[L132-133](上游原文/lorawan/phypayload.go)）；[L173-196](上游原文/lorawan/phypayload.go) 的 `SetUplinkDataMIC` / `ValidateUplinkDataMIC` 注释说明 `confFCnt, txDR, txCh` 仅 LoRaWAN 1.1 需要。
- [L687-779](上游原文/lorawan/phypayload.go) 的 `calculateUplinkDataMIC()` 构造两个 16 字节块 `b0` 与 `b1`：`b0[0] = b1[0] = 0x49`，`b0[6:10]` / `b1[6:10]` 填 DevAddr，`b0[10:14]` / `b1[10:14]` 填小端 FCntUp，`b0[15]` / `b1[15]` 填 `len(micBytes)`；`b1[1:3]` 填小端 `confFCnt % (1<<16)`（无 ACK 时置 0），`b1[3] = txDR`，`b1[4] = txCh`。随后用 `cmac.New(sNwkSIntKey[:])` 对 `b1 || micBytes` 算 4 字节 `cmacS`，用 `cmac.New(fNwkSIntKey[:])` 对 `b0 || micBytes` 算 4 字节 `cmacF`。
- 版本差异：LoRaWAN 1.0 取 `MIC = cmacF[0:4]`（单一 `NwkSKey`）；LoRaWAN 1.1 取 `MIC = cmacS[0:2] || cmacF[0:2]`（分别对应 `SNwkSIntKey` 与 `FNwkSIntKey`）。1.1 还引入 `ValidateUplinkDataMICF()`（L199-211）仅校验 `mic[2:]` 以支持漫游场景的 `cmacF` 分片校验。
- 帧载荷加密与 Join-Accept：`EncryptFOpts()` / `DecryptJoinAcceptPayload()`（L314-348）使用 AES-128 ECB 逐块解密并取末 4 字节为 MIC，Join-Accept 需先解密再验 MIC。密钥派生与 MType/FCnt 防重放规则需写卡时以 LoRaWAN 1.0.4/1.1 规范原文核对（规范正文未归档）。

### 4.1 MIC 输入块字段对照（上行数据帧）

| 字节偏移 | `b0`（`cmacF`，`FNwkSIntKey`） | `b1`（`cmacS`，`SNwkSIntKey`，1.1 专用） |
| --- | --- | --- |
| 0 | `0x49` | `0x49` |
| 1–2 | `0x0000` | 小端 `confFCnt % (1<<16)`（无 ACK 时 0） |
| 3–5 | `0x000000` | `txDR`、`txCh`、`0x00` |
| 6–9 | DevAddr | DevAddr |
| 10–13 | 小端 FCntUp | 小端 FCntUp |
| 14 | `0x00` | `0x00` |
| 15 | `len(micBytes)`（MHDR + MACPayload） | `len(micBytes)`（MHDR + MACPayload） |

`cmac.New(key)` 对 `b0 || micBytes` 与 `b1 || micBytes` 分别计算 AES-128 CMAC；1.0 取 `cmacF[0:4]`，1.1 取 `cmacS[0:2] || cmacF[0:2]`。`confFCnt`、发射数据速率与信道只在 1.1 参与 MIC，是识别 1.0/1.1 密钥混用的关键字段。

## 5. 检测观测与核对清单

| 协议 | 信号 | 日志/事件字段（按目标系统核对） | 误报边界 |
| --- | --- | --- | --- |
| Kerberos | 大量 `KDC_ERR_PREAUTH_FAILED`、缺少 FAST armor 的 AS-REQ、旧 `des/arcfour` 或 `aes128-cts-hmac-sha1-96` 占比异常 | KDC 日志 `etypes`、`padata_type`、`armor_type`、`client`、`status` | 遗留系统/服务账号暂未迁移；仅凭 etype 不能判定入侵 |
| WPA3/SAE | SAE Commit 洪泛、同一 AP 上反复 group 协商降级、候选 x 穷举导致的 CPU 异常 | AP/WIDS `auth_alg`、`group_id`、`status_code`、`auth_frame_rate` | 正常密集终端接入、漫游与_mesh_ 建链会产生高频帧；需结合失败率与来源 MAC 分布 |
| GSM | 空口或核心网记录 A5/1、A5/2 套件使用，网络侧请求降级 | 基站/核心网 `cipher_algorithm`、`A5_x`、`IMSI`（仅作授权诊断）、`frame_number` | 老旧终端不支持 A5/3 属于兼容降级，需按策略判定是否阻断 |
| LoRaWAN | FCnt 回退/重复、MIC 校验失败突增、1.0/1.1 密钥混用 | 网络服务器 `dev_eui`（授权诊断）、`f_cnt`、`mic_status`、`mac_version`、`conf_f_cnt` | 设备重启后计数器持久化失败、网关时间戳漂移或重传帧会触发重复/失败 |

- 修复与配置核对：Kerberos 启用 FAST 与 AES-SHA2 enctype、禁用 DES/RC4；WPA3 只启用 SAE 且限制 group 白名单；GSM 拒绝 A5/1/A5/2；LoRaWAN 1.1 设备核对 `FNwkSIntKey`/`SNwkSIntKey` 派生与 FCnt 持久化。
- ATT&CK ID：写卡时核对（其中 Kerberos 预认证相关行为可参考 T1558 家族，但协议密码机制本身不绑定唯一 technique，写卡时按具体检测条目核对）。

核对清单：
- [ ] 已核对 Kerberos KDC 与客户端是否协商 FAST 及 AES-SHA2 enctype。
- [ ] 已核对 WPA3/SAE 组白名单与 anti-clogging 配置，未回退到 WPA2-PSK。
- [ ] 已核对 GSM 侧是否禁用 A5/1/A5/2 并拒绝空加密（A5/0）。
- [ ] 已核对 LoRaWAN 设备版本、MIC 拆分方式与帧计数器防回滚策略。
- [ ] 所有观测仅限自有/授权设备与隔离靶场，不针对真实第三方网络执行降级或窃听。

## 6. 来源与许可

- **上游标准**：RFC 4120（Neuman et al.，2005-07）、RFC 6113（Hartman & Zhu，2010-10），`https://www.rfc-editor.org/rfc/rfc4120.html`、`https://www.rfc-editor.org/rfc/rfc6113.html`，取得时间 2026-12-24，库内 [rfc/](上游原文/rfc/)；IETF Trust 文档许可。
- **上游源码**：`krb5/krb5` commit `757a1fe91a382db97745eebd6f92112832af9ac7`（MIT 风格许可，见 [NOTICE](上游原文/krb5/NOTICE)）；`vanhoefm/hostap-wpa3` commit `72e297507b896702e6635540f5b241ec5e02ed06`（BSD，见 [COPYING](上游原文/hostap-wpa3/COPYING)）；`osmocom/libosmocore` commit `e243e90262bacaeceb008d024a13371089e264b4`（**GPL-2.0-or-later**，见 [COPYING](上游原文/libosmocore/COPYING)，**独立归档，不并入自写 MIT 内容**）；`brocaar/lorawan` commit `4bb09b3bdacba097680894e8d35dbcbc0d260c7e`（MIT，见 [LICENSE](上游原文/lorawan/LICENSE)）。均于 2026-12-24 取得，逐文件哈希见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- **适用条件与证据状态**：证据状态 **`静态摘录`**；本文中文机制说明、检测表与核对清单为本项目补写（MIT）。IEEE 802.11i/802.11ax、3GPP TS 35.201/35.205/35.208/55.216、LoRaWAN 1.0.4/1.1 规范正文未归档，结论以开源实现行号与 RFC 为准，写卡时须核对现行标准。
- **相关库内材料**：[密码学基础/README.md](../README.md)、[RSA攻击族与TLS降级.md](../攻击与CTF/RSA攻击族与TLS降级.md)、[密码学误用检测检查卡](../检查卡/密码学误用检测.md)。
