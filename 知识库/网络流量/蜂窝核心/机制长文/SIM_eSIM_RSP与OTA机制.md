# SIM / eSIM / RSP / OTA 机制与手机号绑定底层原理（R-DEEP-043）

本页整理 UICC 卡内文件系统与 ISO/IEC 7816-4 APDU、USIM/ISIM 应用、GSMA SGP.02/SGP.22/SGP.32 远程配置（RSP）以及 OTA SMS-SB/APDU 交换流程，并说明 SIM 换卡（SIM swap）与手机号绑定的底层标识关系，为 R-AUDIT-10「手机号绑定/账户接管」提供原理支撑。依据为 ETSI TS 102 221/225/226、31.102/31.103/31.115、3GPP TS 51.011、ISO/IEC 7816-4 与 GSMA SGP.02/SGP.21/SGP.22/SGP.32；字段以 osmocom/pysim 源码核对。

证据状态：**静态摘录**。pysim 提交 `05a49fe10572ac57e1a482d9d0c10300ed07ef44` 于 2026-12-24 取得并静态阅读；标准原文未归档，条款号按实现注释引用；未读写真实 SIM/eUICC，未接触运营商 RSP 或 OTA 平台。

## 1. 范围与占位符

- 覆盖：ISO/IEC 7816-4 C-APDU/R-APDU、UICC 文件选择、USIM/ISIM ADF 与关键 EF、SGP.02/22/32 角色与接口、OTA SMS-SB 报文结构、SIM 换卡与手机号绑定标识链。
- 不在范围：真实 SIM 卡克隆、真实 OTA 密钥提取、对第三方运营商或账户的换卡/劫持步骤，以及卡商专用工具操作。
- 占位符：`<AID>`、`<FID>`、`<ICCID>`、`<EID>`、`<IMSI>`、`<MSISDN>`、`<TAR>`、`<KIC>`、`<KID>`、`<SM_DP_ADDR>`、`<ACTIVATION_CODE>`；示例只用测试 AID `a0000000871002`、文档网段 `192.0.2.0/24`，不含真实 ICCID/IMSI/密钥。
- 上游原文：[上游原文/README.md](../上游原文/README.md)、[SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。

## 2. ISO/IEC 7816-4 与 UICC 文件模型

智能卡通信以 C-APDU（`CLA INS P1 P2 P3 [DATA]`）与 R-APDU（`[DATA] SW1 SW2`）成对交换。pysim [pySim/apdu/__init__.py](../上游原文/pysim/pySim/apdu/__init__.py) 第 184–187 行描述完整 APDU 字节序列，第 137–141 行给出 UICC 常见成功状态字：

> `"CLA INS P1 P2 P3 DATA SW"`（第 186 行）
> `if self.sw == b'\x90\x00': ... if self.sw[0] == 0x91:`（第 138–141 行，91xx 表示还有主动命令待取）
> 第 426–427 行 `# handle SW=61xx / 6Cxx`（GET RESPONSE 与修正 Le 的链式取数）

UICC 文件按 MF → DF/ADF → EF 分层，通过 SELECT 按 FID 或 AID 定位。[pySim/apdu/ts_102_221.py](../上游原文/pysim/pySim/apdu/ts_102_221.py) 第 36 行定义 `class UiccSelect(ApduCommand, n='SELECT', ins=0xA4, cla=['0X', '4X', '6X'])`；第 102–104 行按 AID 枚举可选应用。SIM 侧 [pySim/ts_51_011.py](../上游原文/pysim/pySim/ts_51_011.py) 第 466–479 行定义 `EF_IMSI`（FID `6f07`，`# TS 51.011 Section 10.3.2`，`size=(9, 9)`），第 508 行 `EF_PLMNsel`、第 652 行 `EF_ACC`、第 975 行 `EF_OPL`，第 1124 行起 `DF_GSM` 列出 `EF_LP()`、`EF_IMSI()`、`EF_Kc()` 等文件。

USIM 与 ISIM 是 UICC 上的两个应用，通过 AID 区分：[pySim/ts_31_102.py](../上游原文/pysim/pySim/ts_31_102.py) 第 1615–1617 行与 [pySim/ts_31_103.py](../上游原文/pysim/pySim/ts_31_103.py) 第 195–197 行：

> `class ADF_USIM(CardADF): def __init__(self, aid='a0000000871002', ... name='ADF.USIM', desc='USIM Application', has_imsi=True)`（ts_31_102.py 第 1615–1616 行）
> `class ADF_ISIM(CardADF): def __init__(self, aid='a0000000871004', ... name='ADF.ISIM', desc='ISIM Application')`（ts_31_103.py 第 195–196 行）
> ISIM 文件列表包含 `EF_IMPI()`、`EF_DOMAIN()`、`EF_IMPU()`、`EF_IST()`、`EF_PCSCF()`（ts_31_103.py 第 199–206 行）

USIM 承载 5G/3G 鉴权与 IMSI/suCI 相关参数，ISIM 承载 IMS 的 IMPU/IMPI 与 P-CSCF；两者共享 UICC 硬件但应用与密钥域分离，不能把「读到 EF.IMSI」等同于「获得 IMS 凭据」。

## 3. GSMA RSP：SGP.02 / SGP.22 / SGP.32

远程 SIM 配置（RSP）按终端形态分三代规范，角色与接口不同：

| 规范 | 典型场景 | 主要角色与接口 | pysim 对应实现 |
| --- | --- | --- | --- |
| SGP.02（M2M） | 无人机界面的机器对机器设备 | SM-DP（数据准备）、SM-SR（安全路由）、eUICC；通过 SM-SR 下发/管理 profile，ISD-P/MNO-SD 与 SCP81 见 `docs/put_key-tutorial.rst` 第 39–43、442 行 | 静态说明，不实现完整 SM-SR |
| SGP.21/SGP.22（消费级 eSIM） | 手机/平板的下载与切换 | SM-DP+、SM-DS、LPA（Local Profile Assistant）、eUICC；ES2+（SM-DP+ ↔ 运营商后端）、ES9+（LPA/eUICC ↔ SM-DP+）、ES10（LPA ↔ eUICC） | [es2p.py](../上游原文/pysim/pySim/esim/es2p.py)、[es9p.py](../上游原文/pysim/pySim/esim/es9p.py)、[es8p.py](../上游原文/pysim/pySim/esim/es8p.py) |
| SGP.32（IoT/eIM） | 无 LPA 的物联网 eIM 架构 | eIM（eUICC Manager）、IPAe（IPA on eUICC）、SM-DP+、EIM 配置与 ES10b 接口 | [euicc.py](../上游原文/pysim/pySim/euicc.py) 第 159–165、339–371、660–664 行 |

SGP.22 的 ES2+ 接口路径见 [es2p.py](../上游原文/pysim/pySim/esim/es2p.py) 第 128–194 行：`/gsma/rsp2/es2plus/downloadOrder`（第 129–130 行，SGP.22 5.3.1）、`confirmOrder`（第 145–146 行）、`cancelOrder`（第 166–167 行）、`releaseProfile`（第 181 行）、`handleDownloadProgress`；参数含 `Iccid`、`Eid`、`MatchingId`、`ConfirmationCode`、`SmdsAddress`（第 35–99 行）。ES9+ 见 [es9p.py](../上游原文/pysim/pySim/esim/es9p.py) 第 1、74–141 行：`/* GSMA eSIM RSP ES9+ interface according to SGP.22 v2.5 */`、`InitiateAuthentication`（SGP.22 6.5.2.6）、`GetBoundProfilePackage`（`/gsma/rsp2/es9plus/getBoundProfilePackage`，第 96–97 行）、`AuthenticateClient`、`HandleNotification`、`CancelSession`。

SGP.32 侧 [euicc.py](../上游原文/pysim/pySim/euicc.py) 第 159–165 行以 BER-TLV 元素表达 `IpaMode`（tag `0x90`）、`IotVersion`（tag `0x80`）与 `IotSpecificInfo`（tag `0x94`），第 351、371 行实现 `ES10b: GetEimConfigurationData`（tag `0xbf55`），第 660 行有 `IoT eUICC (SGP.32)` 识别分支。eUICC 侧 profile 包由 UPP/PPP/BPP 组成，BSP（原 SCP03t）负责 AES-CBC-128 加密与 AES-CMAC-128 完整性保护，`BoundProfilePackage` 由 [es8p.py](../上游原文/pysim/pySim/esim/es8p.py) 第 168–185 行编码，具体密钥派生与填充规则见 [bsp.py](../上游原文/pysim/pySim/esim/bsp.py) 第 199–238 行（本目录未归档，以上游为准）。

RSP 流程要点：运营商后端经 ES2+ 下单并生成绑定 profile 包，eUICC 经 ES9+ 完成 server authentication（校验 SM-DP+ 证书与签名）后下载并安装 profile，完成后通过 ES10/ES2+ 通知；EID 是 eUICC 唯一标识，ICCID 属于 profile，二者不是一一永久绑定。

## 4. OTA SMS-SB / APDU 交换流程

OTA（Over-The-Air）通过短信承载远程 APDU 管理 SIM 文件与应用。[pySim/ota.py](../上游原文/pysim/pySim/ota.py) 第 1 行注明 `Code related to SIM/UICC OTA according to TS 102 225 + TS 31.115`，第 316–353 行给出安全报文头结构（SMS-SB 中的命令包）：

> `# TS 102 225 Section 5.1.1 + TS 31.115 Section 4.2`（第 316 行）
> `SPI = BitStruct(... 'counter'/CNTR_REQ, 'ciphering'/Flag, 'rc_cc_ds'/RC_CC_DS, ... 'por'/POR_REQ)`（第 317–328 行）
> `KIC = BitStruct('key'/BitsInteger(4), 'algo'/Enum(BitsInteger(4), ..., aes_cbc=2))`（第 331–334 行）
> `KID_CC`（aes_cmac=2，第 337–340 行）与 `KID_RC`（crc16=1, crc32=5, proprietary=3，第 343–345 行）
> `SmsCommandPacket = Struct('cmd_pkt_len'/Int16ub, 'cmd_hdr_len'/Int8ub, 'spi'/SPI, 'kic'/KIC, 'kid'/..., 'tar'/Bytes(3), 'secured_data'/GreedyBytes)`（第 347–353 行）

其中 SPI 控制计数器防重放、是否加密与 RC/CC/DS 校验方式，KIC/KID 指示密钥索引与算法，TAR（Toolkit Application Reference，3 字节）标识目标应用，`secured_data` 内封装 APDU 脚本。POR（Proof of Receipt）响应在 [ota.py](../上游原文/pysim/pySim/ota.py) 第 765–821 行解码，注释给出 UDH 中 RPI IE `0x71` 与字段布局：

> `# UDHL RPI IEDLa RPL RHL TAR CNTR PCNTR STS`（第 772–773 行）
> `if not udhd.has_ie(0x71): raise ValueError('RPI 0x71 not found in UDH')`（第 779–780 行）
> `otak.auth.check_sig(temp_data, res['cc_rc'])`（第 809 行，UDH 参与 CC/RC 计算）

扩展格式（TS 102 226）由 `encode_expanded_cmd`（第 192 行）与 `decode_expanded_resp`（第 216 行）处理，紧凑格式以 `CompactRemoteResp` 解析。OTA 密钥（`OtaKeyset`，第 366 行起）与计数器属于卡内敏感数据，本页不给出算法实现或密钥提取步骤。

## 5. SIM 交换流程与手机号绑定底层原理（R-AUDIT-10 支撑）

标识链：UICC 内 `EF.IMSI` 存 IMSI，卡体有 ICCID；运营商 HLR/HSS/UDM 中 IMSI（5G 对应 SUPI）与 MSISDN（对外手机号）绑定，并提供鉴权向量与短信路由。账户侧常见「手机号绑定」依赖 SMS OTP 与号码归属查询，底层信任的是「当前登记到该 MSISDN 的 IMSI/SUPI 所服务的终端能收到短信」。

合规换卡（SIM swap / eSIM profile 转移）的正常流程：实名核验 → 运营商在 HLR/HSS/UDM 将 MSISDN 指向新 IMSI/SUPI 或新 eUICC profile → 旧卡鉴权失效、新卡注册并接收短信。R-AUDIT-10 关注的风险前提是攻击者通过社会工程、身份材料冒用或内部流程缺陷让运营商把目标 MSISDN 重绑定到攻击者控制的 SIM/eUICC，从而使 SMS OTP 与语音验证码转入攻击者终端；这是身份与业务流程风险，**不是**破解 SIM 密码或空口克隆，本文不提供针对真实运营商或账户的操作步骤。

底层可观测差异与防御核对方向：

- 卡侧：IMSI/SUPI、ICCID、EID 与鉴权算法配置变更；eSIM 可通过 ES2+ `downloadOrder`/`confirmOrder` 与 eUICC 通知记录看到 profile 安装/删除事件。
- 网络侧：同一 SUPI/MSISDN 在短时间内跨 IMEI/小区/PLMN 注册、旧卡鉴权失败与位置更新、SMS 投递目标变化；须结合运营商合法日志与用户授权核对。
- 业务侧：仅以短信验证码作为唯一第二因子的绑定/找回流程风险最高；优先使用应用内推送、硬件安全密钥或基于公钥的通行密钥，并对换卡后设置冷静期与带外确认。

## 6. 检测观测与核对清单

| 观测面 | 信号 / 字段 | 判读用途 |
| --- | --- | --- |
| APDU/SIM 文件 | `SELECT` 的 AID/FID、`EF.IMSI`、`EF.PLMNsel`、`EF.ACC`、`ADF.USIM`/`ADF.ISIM`、SW `9000`/`91xx`/`6A82` | 识别卡应用与文件访问范围；SW `6A82`（文件未找到）常见于选错 ADF/FID |
| eSIM RSP | ES2+ `downloadOrder`/`confirmOrder`、ES9+ `getBoundProfilePackage`、EID/ICCID、BSP 加密与 MAC | 核对 profile 下载/安装/删除是否由授权 LPA 与 SM-DP+ 发起 |
| OTA SMS-SB | `SPI`、`KIC`/`KID`、`TAR`、`CNTR`、UDH RPI `0x71`、POR 状态 | 识别 OTA 命令包与重放计数器异常；`rc_cc_ds`/`por` 组合影响校验覆盖 |
| 网络与业务绑定 | IMSI/SUPI ↔ MSISDN 映射、IMEI/注册小区变化、SMS OTP 投递与换卡时间窗 | 与用户授权和运营商工单对照，区分正常换机/换卡与异常重绑定 |

- [ ] 仅在自有测试卡/隔离读卡器与书面授权环境做 APDU 或 OTA 观察；不读写他人 SIM/eUICC。
- [ ] `6A82`/`6982` 等状态字多为文件不存在或安全状态不满足，不直接判为攻击。
- [ ] OTA 与 RSP 日志可能含 ICCID/EID/IMSI，离线归档须脱敏；不保存 KIC/KID/OPc/私钥。
- [ ] 手机号绑定风险判定需结合运营商换卡工单与用户确认，避免仅凭注册位置变化下结论。
- [ ] ATT&CK 映射：SIM/eSIM/RSP/OTA 为底层机制，不填 Technique ID；写检测卡时按具体行为核对。

## 7. 来源与许可

- 上游原文：osmocom/pysim `05a49fe10572ac57e1a482d9d0c10300ed07ef44`（GPL-2.0-or-later，<https://github.com/osmocom/pysim>），库内 [pysim/](../上游原文/pysim/)。于 2026-12-24 取得并原样保存；**独立归档，不并入自写 MIT 内容**。
- 未取得：ISO/IEC 7816-4、ETSI TS 102 221/225/226/31.115、TS 31.102/31.103、3GPP TS 51.011 与 GSMA SGP.02/SGP.21/SGP.22/SGP.32 标准原文（需订阅或受许可限制）；条款号按 pysim 源码注释核对，不替代标准原文。
- 自写部分：本库原创，采用 MIT 许可；证据状态为**静态摘录**。适用条件：仅用于授权隔离环境的 SIM/eSIM/OTA 机制学习、账户绑定风险分析与检测字段核对，不构成对真实 SIM/eUICC、运营商平台或第三方账户的操作授权。

<!-- kb-navigation:start -->

- [上游原文/](../上游原文/README.md)

<!-- kb-navigation:end -->
