# TPM 2.0 机制与 tpm2-tools 只读命令卡

## 标题与范围

本文依据 TCG TPM 2.0 Library Specification（Part 1–3）的公开版本信息与 `tpm2-tools 5.7` 源码，拆解 PCR 扩展、SHA-256 bank、NV Index、EK/AK 与 `TPM2_Quote` 的关系，并给出 `tpm2_getcap`、`tpm2_pcrread`、`tpm2_quote` 的只读核对命令单元。上游原件见 [上游原文](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)；度量日志与 Quote 消息的 Python 校验见 [度量日志与Quote校验](代码卡/度量日志与Quote校验.md)。

- 与 WebAuthn TPM 2.0 证明注释相对链接，本文件只讲平台 TPM 命令与结构，不展开 WebAuthn 注册/断言流程。
- 证据状态：`文档核对`（上游源码为静态摘录，命令卡未在真实 TPM 上执行）。

## 机制与材料拆解

### 1. 规范版本与 PCR 扩展

[TCG-TPM-Library.html](上游原文/文档/TCG-TPM-Library.html) 列出最新规范 "Trusted Platform Module 2.0 Library Specification, Version 185 – March 2026"，分为 Part 1: Architecture、Part 2: Structures、Part 3: Commands；并说明 ISO/IEC 11889:2015 Parts 1–4 为对应国际标准。规范 PDF 未在本次抓取中下载，条款号仅引用上游代码注释中明确标出的部分，其余写卡时核对。

PCR 扩展为单向累积：`PCR_new = H(PCR_old || digest)`，其中 `H` 由 bank 的哈希算法决定（如 SHA-256 对应 `TPM2_ALG_SHA256 = 0x000B`）。[tpm2-tools/lib/tpm2_eventlog.c](上游原文/tpm2-tools-5.7/lib/tpm2_eventlog.c) 第 84–95 行给出事件日志重放时的两个关键边界：

> "if (eventType == EV_EFI_HCRTM_EVENT && pcr && pcr_index == 0) { /* Trusted Platform Module Library Part 1 section 34.3 */ pcr[alg_size - 1] = 0x04; }"

> "if (eventType != EV_NO_ACTION && pcr && !tpm2_openssl_pcr_extend(alg, pcr, digest->Digest, alg_size)) { LOG_ERR(\"PCR%d extend failed\", pcr_index); return false; }"

`EV_NO_ACTION` 的 Spec ID 事件不参与扩展，`EV_EFI_HCRTM_EVENT` 在 PCR0 按 Part 1 §34.3 预置 locality 字节 0x04；SHA1/SHA256/SHA384/SHA512/SM3_256 五个 bank 分别独立维护 PCR 数组。

### 2. SHA-256 bank 与能力查询

[tpm2-tools/lib/pcr.c](上游原文/tpm2-tools-5.7/lib/pcr.c) 的 `pcr_get_banks()`（第 510–544 行）通过 `TPM2_CAP_PCRS` 向 TPM 查询 `assignedPCR`：

> "rc = tpm2_get_capability(esys_context, ESYS_TR_NONE, ESYS_TR_NONE, ESYS_TR_NONE, TPM2_CAP_PCRS, no_argument, required_argument, &more_data, &capdata_ret);"

`pcr_init_pcr_selection()`（第 546–569 行）按 `assignedPCR.pcrSelections[i].hash` 与 `sizeofSelect` 构造选择掩码，忽略未分配的 bank。若用 `-g sha256` 指定算法而 TPM 未分配该 bank，工具返回失败；`tpm2_pcrread.c` 的 `process_inputs()` 先调用 `pcr_get_banks()` 再决定选择集。

### 3. NV Index、EK 与 AK

- **NV Index**：TPM 非易失存储中的命名索引，可按属性配置只读/只写、授权策略与锁定；用于保存证明相关状态或绑定数据，读取前需确认索引属性与授权，不在本卡执行写操作。
- **EK（Endorsement Key）**：制造商在芯片内注入的背书密钥，代表 TPM 身份；其证书链用于隐私 CA 背书核验，通常不直接用于平台度量签名。
- **AK（Attestation Key）**：由 EK 或存储根密钥派生/创建的证明密钥，用于 `TPM2_Quote` 对 PCR 摘要签名；AK 公钥可由授权方持有用于离线验签。AK 可为易失（transient）或持久（persistent），本卡只使用已有或易失上下文，不创建持久句柄、不写 NV。

### 4. TPM2_Quote 与消息结构

[tpm2-tss/src/tss2-esys/api/Esys_Quote.c](代码卡/上游原文/tpm2-tss/src/tss2-esys/api/Esys_Quote.c) 第 25–44 行：

> "This function invokes the TPM2_Quote command in a one-call variant. ... @param[in] signHandle Handle of key that will perform signature. ... @param[in] qualifyingData Data supplied by the caller. ... @param[in] PCRselect PCR set to quote. @param[out] quoted The quoted information. @param[out] signature The signature over quoted."

[tpm2-tools/tools/tpm2_quote.c](上游原文/tpm2-tools-5.7/tools/tpm2_quote.c) 的 `on_option()`（第 301–368 行）把 `-q` 解析为 `qualification_data`（十六进制或文件）、`-l` 解析为 `pcr_selections`、`-c` 为签名密钥上下文、`-m` 保存 `TPMS_ATTEST` 字节、`-s` 保存签名、`-o` 另存 PCR 值（源码注释："the quote doesn't have them!"）。`write_output_files()`（第 75–112 行）分别写出签名、消息与 PCR 文件。

[tpm2-tss/include/tss2/tss2_tpm2_types.h](代码卡/上游原文/tpm2-tss/include/tss2/tss2_tpm2_types.h) 定义 `TPMS_ATTEST`（`magic`、`type`、`qualifiedSigner`、`extraData`、`clockInfo`、`firmwareVersion`、`attested`）、`TPMS_QUOTE_INFO`（`pcrSelect`、`pcrDigest`）、`TPM2_GENERATED_VALUE = 0xff544347`、`TPM2_ST_ATTEST_QUOTE = 0x8018`。`pcrDigest` 是所选 PCR 值按签名密钥哈希算法拼接后的摘要，不是单个 PCR 值；重放日志得到的 PCR 必须与 Quote 时刻一致，否则校验失败（重启/PCR 扩展顺序变化会导致差异）。

## 场景命令卡：TPM 能力、PCR 与 Quote 只读核对

- 服务：本地 TPM 2.0 设备 ｜ 端口：不适用（`/dev/tpmrm0`）｜ 动作：只读查询能力、PCR 值与生成 Quote ｜ 工具：`tpm2-tools 5.7`（5.x/6.x 参数名一致，6.x 需核对 man 页）｜ 适用系统与版本：Linux x86-64，tpm2-tss 4.x + tpm2-tools 5.7/6.x ｜ 前提：对 `/dev/tpmrm0` 有访问权；Quote 需要已有 AK 上下文（不创建持久对象、不写 NV）｜ 占位符：`<AK_CTX>`、`<QUOTE_MSG>`、`<QUOTE_SIG>`、`<PCR_FILE>`、`<NONCE_HEX>` ｜ 证据状态：文档核对

`tpm2_getcap -c properties-fixed`
条件：核对 TPM 厂商、规范版本与固定属性时使用。
作用：读取 `TPM2_CAP_TPM_PROPERTIES` 固定属性，确认 `TPM_PT_FAMILY_INDICATOR` 与 `TPM_PT_REVISION` 属于 TPM 2.0。

`tpm2_getcap -c pcrs`
条件：确认已分配的 PCR bank 与数量时使用；对应 `pcr_get_banks()` 的 `TPM2_CAP_PCRS`。
作用：输出各 bank（如 `sha1:`、`sha256:`）的 PCR 索引位图，用于判断是否能做 SHA-256 度量核对。

`tpm2_pcrread -o <PCR_FILE> sha256:0,1,2,3,4,5,6,7`
条件：需要保存启动链 PCR 快照做离线比对时使用；`-o` 写出序列化值，stdout 同时打印十六进制。
作用：调用 `TPM2_CC_PCR_Read` 读取 SHA-256 bank 的 PCR0–7；不改变 PCR 内容（PCR 只能通过 Extend 更新）。

`tpm2_quote -c <AK_CTX> -l sha256:0,1,2,3,4,5,6,7 -q <NONCE_HEX> -m <QUOTE_MSG> -s <QUOTE_SIG> -o <PCR_FILE>`
条件：需要由 AK 对所选 PCR 签署新鲜度 Quote 时使用；`<AK_CTX>` 为易失或已加载 AK 上下文，`<NONCE_HEX>` 为验证方提供的随机挑战。
作用：执行 `TPM2_Quote`，把 `TPMS_ATTEST` 字节写入 `<QUOTE_MSG>`、签名写入 `<QUOTE_SIG>`、同时刻 PCR 值写入 `<PCR_FILE>`；`-q` 填入 `extraData` 防重放。

## 检测观测与核对清单

- 观测信号：进程访问 `/dev/tpmrm0`、`tpm2_getcap`/`tpm2_pcrread`/`tpm2_quote` 执行；`<QUOTE_MSG>`、`<QUOTE_SIG>`、`<PCR_FILE>` 文件生成；AK 加载/创建产生的对象句柄审计。
- 核对字段：`properties-fixed` 中的规范版本、`pcrs` 的 bank 列表、`pcrread` 的 SHA-256 值与事件日志重放值、`TPMS_ATTEST` 的 `magic=0xff544347`、`type=0x8018`、`extraData` 与 `<NONCE_HEX>` 一致、`pcrDigest` 与所选 PCR 重算一致。
- 误报边界：PCR 值随固件/引导配置与重启而变化，不能直接把“与基线不同”判为入侵；缺少 SHA-256 bank 或 `TPM2_Quote` 返回授权错误属于环境/权限条件，不是攻击证据；`tpm2_quote` 的 `-o` 是读取时刻 PCR 的补充输出，签名只覆盖 `TPMS_ATTEST` 结构。
- ATT&CK ID：写卡时核对（TPM/度量相关 technique ID 待按实际观测回填）。

## 来源与许可

- 来源与版本：
  - TCG《Trusted Platform Module 2.0 Library Specification》Version 185（2026-03）Part 1–3，入口页 <https://trustedcomputinggroup.org/resource/tpm-library-specification/>，库内 [TCG-TPM-Library.html](上游原文/文档/TCG-TPM-Library.html)；取得 2026-12-24；TCG 规范独立归档，不并入自写 MIT 内容。
  - `tpm2-software/tpm2-tools`，tag `5.7` / `c6e182cf690ca0022b77fe7d3c174659917a7e7e`，BSD-3-Clause（[docs/LICENSE](上游原文/tpm2-tools-5.7/docs/LICENSE)）；取得 2026-12-24；独立归档。
  - Microsoft Learn《Trusted Platform Module overview》，库内 [TPM-Overview.html](上游原文/文档/TPM-Overview.html)；取得 2026-12-24；Microsoft 文档使用条款，独立归档。
  - `tpm2-software/tpm2-tss`，提交 `625c4ace520620ad115c0697a30ef88ca9ef8fc3`，BSD-2-Clause（[LICENSE](代码卡/上游原文/tpm2-tss/LICENSE)）；结构定义见 [tss2_tpm2_types.h](代码卡/上游原文/tpm2-tss/include/tss2/tss2_tpm2_types.h)。
- 适用条件：仅用于授权设备的只读 TPM 核对；不导出 EK 私钥、不创建持久 AK、不修改 NV Index；具体参数以目标 tpm2-tools 5.x/6.x 的 man 页为准。
- 证据状态：`静态摘录`。本文件自写部分采用 MIT 许可。
