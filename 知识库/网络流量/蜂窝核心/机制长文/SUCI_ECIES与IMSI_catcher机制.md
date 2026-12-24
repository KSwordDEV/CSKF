# SUCI / ECIES、5G AKA 与 IMSI Catcher 机制及复现边界（R-DEEP-040）

本页拆解 5G 用户永久标识保护 SUCI（SUbscription Concealed Identifier）的 ECIES 封装、5G AKA 与 EPS-AKA 的鉴权向量派生，以及 IMSI Catcher 的协议原理与复现合规边界。3GPP 依据为 TS 33.501 Rel-16/17；字段与流程以 Open5GS `v2.7.6` 与 Wireshark `770e4131e6513d1b5f956fb2ec7a39f417e7fc0c` 源码核对。

证据状态：**静态摘录**。上游源文件于 2026-12-24 取得并逐段阅读；TS 33.501 标准原文未归档，条款号按实现注释引用。未搭建屏蔽室、未接真实公网或运营商核心网、未做空口复现。

## 1. 范围、合规前提与占位符

- 覆盖：5GS Mobile Identity 中 SUCI 的字段布局、Protection Scheme ID 0/1/2、ECIES Profile A/B 的解密链路、5G HE AKA 的 `RAND`/`AUTN`/`XRES*`/`Kausf` 派生、EPS-AKA 的向量关系、IMSI Catcher 原理与检测信号。
- 复现边界：**仅屏蔽室（RF 屏蔽箱/屏蔽室）内、自有测试 SIM/USIM 与自建 Open5GS 核心网、书面授权且不影响任何第三方网络**；不接真实公网、不向真实运营商基站或终端发起空口交互、不包含伪基站建网或强制终端降级的攻击步骤。
- 占位符：`<MCC>`、`<MNC>`、`<ROUTING_INDICATOR>`、`<HNET_PKI>`、`<SUCI>`、`<PCAP_FILE>`；示例 PLMN 用 `999/70`（测试用 MCC 999），地址用 `127.0.0.4`、`127.0.0.5` 与文档网段 `192.0.2.0/24`。
- 上游原文：[上游原文/README.md](../上游原文/README.md)、[SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。

## 2. SUCI 字段与保护方案（TS 33.501 / TS 24.501 9.11.3.4）

5GS Mobile Identity 头部低 3 位为 Identity Type，其中 `SUCI = 1`、`5G-S_GUTI = 2`、`IMEI = 3`、`S-TMSI = 4`、`IMEISV = 5`。[lib/nas/5gs/types.h](../上游原文/open5gs/lib/nas/5gs/types.h) 第 205–239 行：

> `/* 9.11.3.3 5GS identity type */` … `#define OGS_NAS_5GS_MOBILE_IDENTITY_SUCI 1`（第 205–208 行）
> `/* 9.11.3.4 5GS mobile identity * M LV-E 6-n */`（第 219–220 行）
> `ED3(uint8_t supi_format:4;, uint8_t odd_even:1;, uint8_t type:3;)`（第 224–226 行）
> `#define OGS_NAS_5GS_SUPI_FORMAT_IMSI 0`、`#define OGS_NAS_5GS_MOBILE_IDENTITY_SUCI_MIN_SIZE 8`（第 222、228 行）
> `ogs_nas_plmn_id_t nas_plmn_id;` … `routing_indicator1..4` … `protection_scheme_id:4;` … `uint8_t home_network_pki_value;`（第 231–238 行）

SUCI 字符串形式为 `suci-<SUPI格式>-<MCC>-<MNC>-<RoutingIndicator>-<ProtectionSchemeId>-<HomeNetworkPkiValue>-<SchemeOutput>`。[lib/proto/types.h](../上游原文/open5gs/lib/proto/types.h) 第 295–299 行列出保护方案：

> `/* 9.11.3.4 5GS mobile identity - Protection Scheme */`
> `#define OGS_PROTECTION_SCHEME_NULL 0`
> `#define OGS_PROTECTION_SCHEME_PROFILE_A 1`
> `#define OGS_PROTECTION_SCHEME_PROFILE_B 2`

`NULL` 方案把 MSIN 明文放在 Scheme Output，等效暴露 IMSI；Profile A 使用 Curve25519（X25519）ECIES，Profile B 使用 NIST P-256 ECDH ECIES。`HomeNetworkPkiValue` 指向 HPLMN 预置的归属网络公钥索引，UE 用该公钥加密，只有 UDM/AUSF 侧对应私钥可解出 SUPI。AMF 在 [src/amf/gmm-handler.c](../上游原文/open5gs/src/amf/gmm-handler.c) 第 134–184 行对 Registration Request 做静态校验：

> `if (mobile_identity->length < OGS_NAS_5GS_MOBILE_IDENTITY_SUCI_MIN_SIZE)`（第 134 行）
> `if (mobile_identity_suci->h.supi_format != OGS_NAS_5GS_SUPI_FORMAT_IMSI)`（第 149–150 行）
> `if (mobile_identity_suci->protection_scheme_id != OGS_PROTECTION_SCHEME_NULL && ... != PROFILE_A && ... != PROFILE_B)` → `Invalid ProtectionSchemeID(%d) in SUCI`（第 155–163 行）
> `amf_ue_set_suci(amf_ue, mobile_identity);`（第 182 行）

Wireshark 在 [packet-nas_5gs.c](../上游原文/wireshark/epan/dissectors/packet-nas_5gs.c) 第 16322–16367 行提供 `nas-5gs.mm.suci.supi_fmt`、`routing_indicator`、`scheme_id`、`pki`、`msin`、`scheme_output`、`scheme_output.ecc_public_key`、`scheme_output.ciphertext`、`scheme_output.mac_tag` 与 `nai` 字段，可用于离线核对 SUCI 是否使用 NULL 方案。

## 3. ECIES 解封装链路（UDM 侧）

Open5GS [lib/sbi/conv.c](../上游原文/open5gs/lib/sbi/conv.c) 的 `ogs_supi_from_suci`（第 86 行起）按 `-` 分割 SUCI 串，第 110–120 行处理 `suci-0-...` 与 `NULL` 明文分支，第 121–235 行处理 Profile A/B：

> `if (protection_scheme_id == OGS_PROTECTION_SCHEME_NULL) { supi = ogs_msprintf("imsi-%s%s%s", array[2], array[3], array[7]); }`（第 118–120 行）
> `if (home_network_pki_value < OGS_HOME_NETWORK_PKI_VALUE_MIN || ... > MAX)` → `Invalid HNET PKI Value`（第 138–144 行）
> `if (!ogs_sbi_self()->hnet[home_network_pki_value].avail)` → `HNET PKI Value Not Avaiable`（第 146–149 行）

共享秘密派生（第 166–188 行）：Profile A 调用 `curve25519_donna(z, hnet[pki].key, pubkey.data)`；Profile B 调用 `ecdh_shared_secret(pubkey.data, hnet[pki].key, z)`。随后是密钥派生与完整性校验（第 190–221 行）：

> `ogs_kdf_ansi_x963(z, OGS_ECCKEY_LEN, pubkey.data, pubkey.size, ek, icb, mk);`（第 190–192 行，ANSI X9.63 KDF 得加密密钥 `ek`、IV `icb` 与 MAC 密钥 `mk`）
> `ogs_hmac_sha256(mk, OGS_SHA256_DIGEST_SIZE, cipher_text.data, cipher_text.size, mactag2, OGS_MACTAG_LEN);`（第 194–197 行）
> `if (memcmp(mactag1, mactag2, OGS_MACTAG_LEN) != 0) { ogs_error("MAC-tag not matched"); ... goto cleanup; }`（第 199–204 行）
> `ogs_aes_ctr128_encrypt(ek, icb, cipher_text.data, cipher_text.size, plain_text.data);`（第 210–212 行）
> `supi = ogs_msprintf("imsi-%s%s%s", array[2], array[3], plain_bcd);`（第 220–221 行）

因此 Profile A/B 的 confidentiality 依赖归属网络私钥与 ECDH，integrity 依赖 HMAC-SHA256 MAC-tag；UDM 在 MAC-tag 不匹配时直接丢弃，不返回 SUPI。NULL 方案无上述保护，仅用于测试或特定策略场景，部署中应通过配置与日志核对是否启用。

## 4. 5G AKA 与 EPS-AKA 鉴权向量

5G HE AKA（TS 33.501 Annex A.2/A.4）在 [src/udm/nudr-handler.c](../上游原文/open5gs/src/udm/nudr-handler.c) 第 211–255 行生成：

> `ogs_random(udm_ue->rand, OGS_RAND_LEN);`（第 211 行）
> `milenage_generate(udm_ue->opc, udm_ue->amf, udm_ue->k, udm_ue->sqn, udm_ue->rand, autn, ik, ck, ak, xres, &xres_len);`（第 220–221 行，Milenage 对应 TS 35.205–35.208）
> `/* TS33.501 Annex A.2 : Kausf derviation function */` `ogs_kdf_kausf(ck, ik, udm_ue->serving_network_name, autn, kausf);`（第 225–229 行）
> `/* TS33.501 Annex A.4 : RES* and XRES* derivation function */` `ogs_kdf_xres_star(ck, ik, udm_ue->serving_network_name, udm_ue->rand, xres, xres_len, xres_star);`（第 231–235 行）
> `AuthenticationVector.av_type = OpenAPI_av_type_5G_HE_AKA;`（第 238 行）

AUSF 在 [src/ausf/nudm-handler.c](../上游原文/open5gs/src/ausf/nudm-handler.c) 第 95–211 行检查 `av_type == OpenAPI_av_type_5G_HE_AKA`、要求 `kausf` 存在，并把 `rand`、`autn`、`hxres_star` 通过 `UeAuthenticationCtx._5g_auth_data` 下发；AMF 用 `hxres_star` 校验 UE 返回的 `RES*`（由 `Kausf` 派生 `Kseaf`，再派生 `Kamf`）。与 EPS-AKA 的关键差别：

| 维度 | EPS-AKA（4G） | 5G HE AKA（5G） |
| --- | --- | --- |
| 标识保护 | 常用 IMSI 或 GUTI，IMSI 可在明文 NAS Identity Response 中出现 | 首选 SUCI 加密封装 SUPI，GUTI 复用时避免明文 IMSI |
| 向量 | RAND/AUTN/XRES/CK/IK/KASME（S6a `E-UTRAN-Vector`） | RAND/AUTN/XRES*/HXRES*/KAUSF（UDM `5G_HE_AKA`） |
| 相互认证 | UE 验证 AUTN 的 MAC/SEQ，网络验证 RES | 同左，且 `RES*` 绑定 `serving_network_name` 与 RAND |
| 密钥层级 | K → CK/IK → KASME → KeNB | K → CK/IK → KAUSF → KSEAF → KAMF → KgNB |

## 5. IMSI Catcher 原理与复现边界

原理（协议层面，不含实施步骤）：2G/3G 与部分 4G 场景中，终端在接入时可能以明文 IMSI 响应 Identity Request，且 2G/3G 缺少终端对网络的强制相互认证；伪造无线接入点通过更强的广播信号与合适的 PLMN/TAI 诱导终端重选，再以明文身份请求或降级到无 SUCI 保护的方式获取 IMSI/IMSI 相关标识，并可能干扰寻呼与加密套件协商。5G 以 SUCI 加密 + 5G AKA 相互认证降低明文 IMSI 暴露面，但风险并未归零：终端回落 4G/2G、使用 NULL 保护方案、配置错误或强制回落场景仍可能出现标识泄露；拦截与强制回落涉及真实空口干扰，属于严格受限行为。

复现边界与合规前提：

- 只能在**屏蔽室/射频屏蔽箱**内使用自有测试卡、自建核心网与授权测试终端，且测试前确认屏蔽衰减足以不影响外部网络；
- 不得连接真实公网、不得扫描或诱导任何第三方终端/基站，不对真实运营商部署执行降级、伪基站或空口干扰；
- 教学与检测开发优先使用离线 pcap 与上述源码静态核对；任何空口实验须另获书面授权并记录设备、频段、功率与恢复办法；
- 生产侧缓解方向：优先 5G SA + SUCI Profile A/B、禁用 NULL 保护方案、核对 PLMN 白名单与回落策略、监测异常 Identity Request 与小区重选/信号突变。

## 6. 检测观测与核对清单

| 观测面 | 信号 / 字段 | 判读用途 |
| --- | --- | --- |
| NAS-5GS Identity | `nas-5gs.mm.suci.scheme_id`、`nas-5gs.mm.suci.pki`、`nas-5gs.mm.suci.msin` | 是否出现 `scheme_id=0`（NULL）或明文 MSIN；`pki` 与归属网络配置是否一致 |
| NAS 鉴权 | `RAND`、`AUTN`、`RES*`（离线解码或核心网日志） | 核对鉴权失败、MAC failure、同步失败与重复鉴权频次 |
| 无线测量（终端侧日志） | 小区 ID/PCI/SSB、频点、RSRP/RSRQ 突变、PLMN/TAI 变化、5G→4G/2G 回落 | 与核心网信令时间窗对照，识别异常重选或降级；单指标异常不等于攻击 |
| 核心网日志 | AMF `Registration Request`/`SUCI`、UDM `Invalid HNET PKI Value`/`MAC-tag not matched`、AUSF `No AuthenticationVector.kausf` | 区分配置错误（PKI、算法不支持）与异常接入尝试 |

- [ ] 先确认抓包位置（Uu 空口/N2/N4）与 NAS 完整性保护状态，密文 NAS 无法直接读 `nas-5gs.mm.suci.*`。
- [ ] `scheme_id=0` 可能是测试卡或策略配置，需结合 SIM 配置与用户归属策略判断，不直接判为攻击。
- [ ] 频繁的 Identity Request、AUTN 失败或小区重选可能来自弱覆盖、漫游或终端省电，需与无线测量和核心网日志交叉验证。
- [ ] 所有示例地址与 PLMN 仅限测试/文档网段；不写入真实 IMSI、SUCI、Ki/OPc 或归属网络私钥。
- [ ] ATT&CK 映射：本页描述协议机制与合规边界，不填 Technique ID；写检测卡时按具体行为核对。

## 7. 来源与许可

- 上游原文：Open5GS `v2.7.6` / `d9d3abdd480be96fac3bc8a997e83446648763ca`（AGPL-3.0-or-later，<https://github.com/open5gs/open5gs>），库内 [open5gs/](../上游原文/open5gs/)；Wireshark `770e4131e6513d1b5f956fb2ec7a39f417e7fc0c`（GPL-2.0-or-later，<https://github.com/wireshark/wireshark>），库内 [wireshark/](../上游原文/wireshark/)。均于 2026-12-24 取得并原样保存；**独立归档，不并入自写 MIT 内容**。
- 未取得：3GPP TS 33.501 Rel-16/17、TS 24.501、TS 35.205–35.208 标准原文（需订阅）；条款号按上述实现注释核对，不替代标准原文。
- 自写部分：本库原创，采用 MIT 许可；证据状态为**静态摘录**。适用条件：仅用于授权屏蔽室与自建核心网的协议学习、合规评估与检测开发；不构成对任何真实无线网络或第三方终端的测试授权。

<!-- kb-navigation:start -->

- [上游原文/](../上游原文/README.md)

<!-- kb-navigation:end -->
