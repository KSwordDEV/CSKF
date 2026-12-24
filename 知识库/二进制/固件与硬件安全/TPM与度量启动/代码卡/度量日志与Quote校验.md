# 度量日志与 Quote 校验（R-DEEP-057）

语言/运行时：Python 3.11+（仅标准库 + 外部 `openssl` 命令）｜ 平台与架构：Linux/Windows x86-64，离线只读分析 ｜ 依赖与版本：TCG Crypto-Agile 事件日志、`tpm2-tools 5.7` 生成的 `TPMS_ATTEST` 与 PEM 签名、`openssl 3.x` ｜ 前提与权限：仅读取授权设备导出的事件日志与 Quote 文件，不需 TPM 设备权限；验签需 AK 公钥 PEM ｜ 动作：重放 SHA-256 PCR、解析 `TPMS_ATTEST`、核对 `pcrDigest` 与 `extraData` 并调用 openssl 验签 ｜ 占位符：`<EVENTLOG_PATH>`、`<QUOTE_MESSAGE_PATH>`、`<QUOTE_SIG_PATH>`、`<AK_PUBLIC_PEM>`、`<NONCE_HEX>` ｜ 证据状态：文档核对

## 机制与材料拆解

### 1. 度量启动链与事件日志

度量链从 CRTM（静态信任根）经 UEFI 固件、Boot Manager 到内核与 IMA 运行时度量逐级扩展 PCR。上游 [tpm2-tools/lib/tpm2_eventlog.c](../上游原文/tpm2-tools-5.7/lib/tpm2_eventlog.c) 第 84–95 行明确标注两处规范依据：

> "if (eventType == EV_EFI_HCRTM_EVENT && pcr && pcr_index == 0) { /* Trusted Platform Module Library Part 1 section 34.3 */ pcr[alg_size - 1] = 0x04; }"

> "if (eventType != EV_NO_ACTION && pcr && !tpm2_openssl_pcr_extend(alg, pcr, digest->Digest, alg_size))"

同文件第 119 行注释引用 `TCG PC Client FPF section 9.2.6` 解析事件体；事件类型常量见 [efi_event.h](上游原文/tpm2-tools-5.7/lib/efi_event.h)：`EV_NO_ACTION=0x3`、`EV_EFI_EVENT_BASE=0x80000000`、`EV_EFI_HCRTM_EVENT=0x80000010`。首条 `EV_NO_ACTION` 的 Spec ID 事件（`Spec ID Event03`）声明各 bank 的摘要长度，不参与 PCR 扩展；后续事件的 `DigestCount` 个摘要分别对应不同 bank。

IMA 侧的事件来源见 [Linux-IMA/ima_policy.txt](上游原文/Linux-IMA/ima_policy.txt)："The Trusted Computing Group(TCG) runtime Integrity Measurement Architecture(IMA) maintains a list of hash values of executables and other sensitive system files loaded into the run-time of this system."；策略动作含 `measure | dont_measure | appraise | dont_appraise | audit | dont_audit | hash | dont_hash`，`func=` 包括 `BPRM_CHECK`、`MMAP_CHECK`、`MODULE_CHECK`、`FIRMWARE_CHECK`、`KEXEC_KERNEL_CHECK` 等，选项含 `digest_type=` 与 `template=`。

### 2. Quote 消息结构与 BitLocker PCR7 / TPM+PIN

`TPM2_Quote` 的调用契约见 [Esys_Quote.c](上游原文/tpm2-tss/src/tss2-esys/api/Esys_Quote.c)：输入 `signHandle`、`qualifyingData`、`PCRselect`，输出 `quoted`（`TPM2B_ATTEST`）与 `signature`。[tss2_tpm2_types.h](上游原文/tpm2-tss/include/tss2/tss2_tpm2_types.h) 给出 `TPMS_ATTEST`（`magic`、`type`、`qualifiedSigner`、`extraData`、`clockInfo`、`firmwareVersion`、`attested`）、`TPMS_QUOTE_INFO`（`pcrSelect`、`pcrDigest`）、`TPM2_GENERATED_VALUE = 0xff544347`、`TPM2_ST_ATTEST_QUOTE = 0x8018`。`TPM2_Quote` 的 `pcrDigest` 由所选 PCR 值按签名密钥哈希拼接后计算，消息本身不含 PCR 原始值（见 [tpm2_quote.c](../上游原文/tpm2-tools-5.7/tools/tpm2_quote.c) 中 "the quote doesn't have them!" 注释），须由 `tpm2_quote -o` 或日志重放提供。

BitLocker 的绑定关系见 [BitLocker-Countermeasures.html](上游原文/文档/BitLocker-Countermeasures.html)："By default, BitLocker provides integrity protection for Secure Boot by utilizing the TPM PCR[7] measurement."；"TPM with PIN: in addition to the protection that the TPM provides, BitLocker requires that the user enters a PIN. ... TPMs also have anti-hammering protection that is designed to prevent brute force attacks that attempt to determine the PIN." 因此 PCR7 变化（Secure Boot 策略/密钥更新、撤销）会触发恢复密钥流程；TPM+PIN 在度量之外提供开机前认证与抗暴力尝试，两者不可互相替代。

远程证明消息结构：`<QUOTE_MSG>`（`TPMS_ATTEST`：`magic`/`type`/`qualifiedSigner`/`extraData`/`clockInfo`/`firmwareVersion`/`pcrSelect`/`pcrDigest`）＋ `<QUOTE_SIG>`（AK 对 `TPMS_ATTEST` 原始字节的签名）＋ 事件日志 `<EVENTLOG_PATH>`（支撑 PCR 重放与事件溯源）＋ AK 公钥证书链。验证方需核对 `extraData` 与随机挑战 `<NONCE_HEX>` 一致、`clockInfo` 防重放、AK 公钥可信以及日志重放 PCR 与 `pcrDigest` 一致。

### 3. 代码单元：`verify_measured_boot.py`

以下两段按序拼合为一个离线脚本，第 1/2 段解析并重放事件日志，第 2/2 段解析 Quote 并核对签名。

### verify_measured_boot.py 第 1/2 段：事件日志解析与 SHA-256 PCR 重放

下面代码从 Spec ID 事件读取算法表，按顺序扩展 PCR0–23 的 SHA-256 bank，返回重放后的 PCR 数组与事件数。

```python
#!/usr/bin/env python3
"""重放 TCG Crypto-Agile 启动事件日志并核对 TPM2_Quote 消息（离线只读）。"""
import argparse
import hashlib
import struct
import subprocess
import sys
from pathlib import Path

TPM2_ALG_SHA1 = 0x0004
TPM2_ALG_SHA256 = 0x000B
TPM2_ALG_SHA384 = 0x000C
TPM2_ALG_SHA512 = 0x000D
DIGEST_SIZES = {TPM2_ALG_SHA1: 20, TPM2_ALG_SHA256: 32,
                TPM2_ALG_SHA384: 48, TPM2_ALG_SHA512: 64}
EV_NO_ACTION = 0x00000003
EV_EFI_HCRTM_EVENT = 0x80000010
TPM2_GENERATED_VALUE = 0xFF544347
TPM_ST_ATTEST_QUOTE = 0x8018
PCR_COUNT = 24


def read_tpm2b(data: bytes, offset: int) -> tuple[bytes, int]:
    # TPM2B 以 2 字节大端长度开头；先校验边界，避免截断输入越界读取。
    if offset + 2 > len(data):
        raise ValueError("TPM2B 长度字段越界")
    size = struct.unpack_from(">H", data, offset)[0]
    offset += 2
    if offset + size > len(data):
        raise ValueError("TPM2B 内容越界")
    return data[offset:offset + size], offset + size


def parse_spec_id_event(event_data: bytes) -> dict[int, int]:
    # TCG_EfiSpecIdEventStruct: 16B 签名 + 4B 平台类 + 3B 版本 + 1B uintn + 4B 算法数。
    if len(event_data) < 28:
        raise ValueError("Spec ID 事件过短")
    signature = event_data[:16].rstrip(b"\x00")
    if signature != b"Spec ID Event03":
        raise ValueError(f"仅支持 Crypto-Agile 日志，实际签名 {signature!r}")
    count = struct.unpack_from("<I", event_data, 24)[0]
    offset = 28
    algorithms = {}
    for _ in range(count):
        # 每个算法条目是 2B AlgorithmId 与 2B digestSize（小端）。
        if offset + 4 > len(event_data):
            raise ValueError("算法列表越界")
        alg_id, digest_size = struct.unpack_from("<HH", event_data, offset)
        algorithms[alg_id] = digest_size
        offset += 4
    if TPM2_ALG_SHA256 not in algorithms:
        raise ValueError("Spec ID 事件未声明 SHA-256 bank")
    return algorithms


def replay_sha256_log(log_bytes: bytes) -> tuple[list[bytes], int]:
    # 以 24 个全零 32 字节值模拟 SHA-256 PCR 初始状态，按事件顺序逐条扩展。
    pcrs = [b"\x00" * 32 for _ in range(PCR_COUNT)]
    offset, event_count, alg_sizes = 0, 0, {}
    while offset < len(log_bytes):
        if offset + 12 > len(log_bytes):
            raise ValueError("事件头越界")
        pcr_index, event_type, digest_count = struct.unpack_from("<III", log_bytes, offset)
        offset += 12
        if event_count == 0:
            # 首条 EV_NO_ACTION 事件的摘要固定为 SHA-1(20B)，其后为 Spec ID 事件体。
            if event_type != EV_NO_ACTION or pcr_index != 0 or digest_count != 1:
                raise ValueError("首条事件不是单摘要的 Spec ID 事件")
            alg_id = struct.unpack_from("<H", log_bytes, offset)[0]
            offset += 2
            if alg_id != TPM2_ALG_SHA1 or offset + 20 + 4 > len(log_bytes):
                raise ValueError("Spec ID 事件摘要或长度字段异常")
            offset += 20
            event_size = struct.unpack_from("<I", log_bytes, offset)[0]
            offset += 4
            if offset + event_size > len(log_bytes):
                raise ValueError("Spec ID 事件体越界")
            alg_sizes = parse_spec_id_event(log_bytes[offset:offset + event_size])
            offset += event_size
            event_count += 1
            continue
        # 常规事件携带 DigestCount 个 (AlgorithmId, Digest) 条目，仅取 SHA-256 项重放。
        sha256_digest = None
        for _ in range(digest_count):
            if offset + 2 > len(log_bytes):
                raise ValueError("摘要头越界")
            alg_id = struct.unpack_from("<H", log_bytes, offset)[0]
            offset += 2
            dsize = alg_sizes.get(alg_id, DIGEST_SIZES.get(alg_id))
            if dsize is None or offset + dsize > len(log_bytes):
                raise ValueError("未知算法或摘要越界")
            digest = log_bytes[offset:offset + dsize]
            offset += dsize
            if alg_id == TPM2_ALG_SHA256:
                sha256_digest = digest
        if offset + 4 > len(log_bytes):
            raise ValueError("EventSize 字段越界")
        event_size = struct.unpack_from("<I", log_bytes, offset)[0]
        offset += 4
        if offset + event_size > len(log_bytes):
            raise ValueError("事件体越界")
        offset += event_size  # 事件体不参与 PCR 扩展，仅 Digest 参与。
        if pcr_index >= PCR_COUNT:
            raise ValueError("PCRIndex 超出 0..23")
        if event_type != EV_NO_ACTION:
            if sha256_digest is None:
                raise ValueError("事件缺少 SHA-256 摘要")
            if event_type == EV_EFI_HCRTM_EVENT and pcr_index == 0:
                # TPM Library Part 1 §34.3：HCRTM 事件在 PCR0 摘要末字节置 locality 0x04。
                sha256_digest = sha256_digest[:-1] + b"\x04"
            pcrs[pcr_index] = hashlib.sha256(pcrs[pcr_index] + sha256_digest).digest()
        event_count += 1
    return pcrs, event_count
```

  条件：输入为从授权设备 `/sys/kernel/security/tpm0/binary_bios_measurements` 或 UEFI 导出的 Crypto-Agile 二进制日志；仅支持含 SHA-256 bank 的日志。
  检测/噪声：日志截断或算法表未声明 SHA-256 时抛 `ValueError`；事件数骤减或 `EV_SEPARATOR` 缺失提示日志不完整，需结合 TPM 设备读数核对；无网络与写文件行为。

### verify_measured_boot.py 第 2/2 段：Quote 消息解析、PCR 摘要核对与签名验签

下面代码解析 `TPMS_ATTEST` 的 `TPMS_QUOTE_INFO`，重算所选 PCR 摘要并调用 `openssl` 验签，完成一次离线证明核对。

```python
def parse_quote_attest(blob: bytes) -> dict:
    # TPMS_ATTEST 按 TPM2 规范大端序列化；tpm2_quote -m 写出的是不含 TPM2B_ATTEST 前缀的本体。
    if len(blob) < 2:
        raise ValueError("Quote 消息为空")
    magic, attest_type = struct.unpack_from(">IH", blob, 0)
    if magic != TPM2_GENERATED_VALUE:
        raise ValueError("magic 不是 0xff544347")
    if attest_type != TPM_ST_ATTEST_QUOTE:
        raise ValueError("type 不是 TPM_ST_ATTEST_QUOTE(0x8018)")
    offset = 6
    qualified_signer, offset = read_tpm2b(blob, offset)
    extra_data, offset = read_tpm2b(blob, offset)
    if offset + 17 > len(blob):
        raise ValueError("clockInfo 越界")
    clock, reset_count, restart_count, safe = struct.unpack_from(">QIIB", blob, offset)
    offset += 17
    firmware_version = struct.unpack_from(">Q", blob, offset)[0]
    offset += 8
    # TPMS_QUOTE_INFO: TPML_PCR_SELECTION(4B count + 条目) 与 TPM2B_DIGEST pcrDigest。
    selection_count = struct.unpack_from(">I", blob, offset)[0]
    offset += 4
    selections = []
    for _ in range(selection_count):
        alg_id, sizeof_select = struct.unpack_from(">HB", blob, offset)
        offset += 3
        mask = blob[offset:offset + sizeof_select]
        offset += sizeof_select
        selections.append((alg_id, mask))
    pcr_digest, offset = read_tpm2b(blob, offset)
    return {"qualified_signer": qualified_signer, "extra_data": extra_data,
            "clock": clock, "reset_count": reset_count, "restart_count": restart_count,
            "safe": safe, "firmware_version": firmware_version,
            "pcr_selections": selections, "pcr_digest": pcr_digest}


def expected_quote_digest(pcrs: list[bytes], selections: list[tuple[int, bytes]]) -> bytes:
    # TPM2_Quote 对所选 PCR 值按签名密钥哈希（此处 SHA-256）拼接后取摘要。
    if len(selections) != 1 or selections[0][0] != TPM2_ALG_SHA256:
        raise ValueError("本卡仅支持单一 SHA-256 选择集，多 bank 组合写卡时核对")
    mask = selections[0][1]
    chunks = []
    for byte_index, byte_val in enumerate(mask):
        for bit in range(8):
            if byte_val & (1 << bit):
                pcr_index = byte_index * 8 + bit
                if pcr_index >= PCR_COUNT:
                    raise ValueError("PCR 选择掩码越界")
                chunks.append(pcrs[pcr_index])
    return hashlib.sha256(b"".join(chunks)).digest()


def verify_signature(message_path: Path, sig_path: Path, ak_pub_path: Path, pss: bool) -> int:
    # 调用 openssl 完成 AK 公钥验签；签名须由 tpm2_quote -f pem -s 产生。
    cmd = ["openssl", "dgst", "-sha256", "-verify", str(ak_pub_path),
           "-signature", str(sig_path)]
    if pss:
        cmd += ["-sigopt", "rsa_padding_mode:pss"]
    cmd.append(str(message_path))
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return result.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description="离线核对启动事件日志与 TPM2_Quote")
    parser.add_argument("--eventlog", required=True, type=Path, help="<EVENTLOG_PATH>")
    parser.add_argument("--quote-message", required=True, type=Path, help="<QUOTE_MESSAGE_PATH>")
    parser.add_argument("--quote-signature", type=Path, help="<QUOTE_SIG_PATH>")
    parser.add_argument("--ak-public", type=Path, help="<AK_PUBLIC_PEM>")
    parser.add_argument("--rsa-pss", action="store_true", help="AK 为 RSA-PSS 方案时启用")
    parser.add_argument("--nonce-hex", default="", help="<NONCE_HEX>")
    args = parser.parse_args()
    pcrs, event_count = replay_sha256_log(args.eventlog.read_bytes())
    attest = parse_quote_attest(args.quote_message.read_bytes())
    expected = expected_quote_digest(pcrs, attest["pcr_selections"])
    if expected != attest["pcr_digest"]:
        print(f"FAIL: pcrDigest 不匹配（已重放 {event_count} 条事件）", file=sys.stderr)
        return 1
    if args.nonce_hex and attest["extra_data"].hex().lower() != args.nonce_hex.lower():
        print("FAIL: extraData 与挑战值不一致", file=sys.stderr)
        return 1
    if args.quote_signature and args.ak_public:
        if verify_signature(args.quote_message, args.quote_signature,
                            args.ak_public, args.rsa_pss) != 0:
            print("FAIL: AK 签名验签失败", file=sys.stderr)
            return 1
    print(f"OK: 事件 {event_count} 条，PCR 重放与 Quote pcrDigest 一致")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

  条件：`<QUOTE_MESSAGE_PATH>` 为 `tpm2_quote -m` 输出（建议同时用 `-f pem -s` 导出签名）；仅核对单一 SHA-256 选择集；RSA-PSS AK 需加 `--rsa-pss`。
  检测/噪声：`pcrDigest` 不一致可能来自日志与 Quote 时刻不同、固件/引导配置变更或日志篡改；`extraData` 不匹配提示重放风险；`openssl` 仅做本地公钥验签，不访问网络。
  校验：`python -m py_compile verify_measured_boot.py`（仅语法检查；本卡未对真实 TPM 日志/Quote 运行实测）。

## 预期输出与失败分支

- 成功：`OK: 事件 <N> 条，PCR 重放与 Quote pcrDigest 一致`，退出码 `0`；若同时提供 `<QUOTE_SIG_PATH>` 与 `<AK_PUBLIC_PEM>`，则 AK 签名验签通过。
- `FAIL: pcrDigest 不匹配`：核对事件日志是否与 Quote 来自同一次启动、Quote 选择集与重放 PCR 是否一致、是否启用 SHA-256 bank。
- `FAIL: extraData 与挑战值不一致`：挑战值配置错误或收到重放的 Quote。
- `FAIL: AK 签名验签失败`：AK 公钥不匹配、签名格式不是 `-f pem`、或 RSA-PSS 方案未加 `--rsa-pss`。
- `ValueError` 分支：日志截断、首条非 Spec ID 事件、缺少 SHA-256 摘要、多 bank 选择集未支持、Quote 结构字段越界；按报错定位上游字段，不把解析失败当作攻击命中。

## 对应检测观测与核对清单

- 信号：读取 `/sys/kernel/security/tpm0/binary_bios_measurements` 与导出 `<QUOTE_MSG>`/`<QUOTE_SIG>` 的进程；`tpm2_quote` 访问 `/dev/tpmrm0`；`openssl dgst -verify`。
- 日志/事件字段：`TPMS_ATTEST` 的 `magic=0xff544347`、`type=0x8018`、`qualifiedSigner`、`extraData`、`clockInfo`（`clock`/`resetCount`/`restartCount`/`safe`）、`firmwareVersion`、`pcrSelect`、`pcrDigest`；Windows 侧配合 `System`/`TPM-WMI` 与 BitLocker 恢复事件交叉核对 PCR7 变更。
- 误报边界：PCR 值随固件/引导顺序和 Secure Boot 密钥更新而变，单次不一致不等于入侵；IMA 策略差异会导致运行时事件数量变化；本卡仅核对 SHA-256 单 bank，多 bank/EC 签名需按规范扩展后写卡。
- ATT&CK ID：写卡时核对（启动链与凭据保护相关 technique ID 待按实际观测回填）。

## 清理与回滚

- 本卡脚本纯离线只读，不修改 TPM、PCR、NV Index 或固件；关闭进程后删除临时 `<EVENTLOG_PATH>`、`<QUOTE_MSG>`、`<QUOTE_SIG>` 与 `<AK_PUBLIC_PEM>` 即可清理，若含真实平台度量数据按敏感材料保管。
- 在授权设备上执行 `tpm2_quote` 时仅加载已有或易失 AK，不创建持久句柄；若曾创建易失对象，使用 `tpm2_flushcontext` 后核对 `tpm2_getcap handles-transient` 为空。
- 若 BitLocker 因 PCR7 变化进入恢复，按组织流程使用已备份恢复密钥恢复，不关闭 Secure Boot 或重置 PCR 作为常规回滚手段。

## 来源与许可

- 来源与版本：
  - `tpm2-software/tpm2-tools`，tag `5.7` / `c6e182cf690ca0022b77fe7d3c174659917a7e7e`，BSD-3-Clause（[docs/LICENSE](../上游原文/tpm2-tools-5.7/docs/LICENSE)）；原文见 [tpm2_eventlog.c](../上游原文/tpm2-tools-5.7/lib/tpm2_eventlog.c) 与 [efi_event.h](上游原文/tpm2-tools-5.7/lib/efi_event.h)；取得 2026-12-24；独立归档，不并入自写 MIT 内容。
  - `tpm2-software/tpm2-tss`，提交 `625c4ace520620ad115c0697a30ef88ca9ef8fc3`，BSD-2-Clause（[LICENSE](上游原文/tpm2-tss/LICENSE)）；见 [Esys_Quote.c](上游原文/tpm2-tss/src/tss2-esys/api/Esys_Quote.c) 与 [tss2_tpm2_types.h](上游原文/tpm2-tss/include/tss2/tss2_tpm2_types.h)。
  - `torvalds/linux`，提交 `19ccdec18fd37b0d8444f1eccf231f2e344450a2`，GPL-2.0；[ima_policy.txt](上游原文/Linux-IMA/ima_policy.txt)。
  - Microsoft Learn《BitLocker countermeasures》，<https://learn.microsoft.com/en-us/windows/security/operating-system-security/data-protection/bitlocker/bitlocker-countermeasures>，库内 [BitLocker-Countermeasures.html](上游原文/文档/BitLocker-Countermeasures.html)；取得 2026-12-24；Microsoft 文档使用条款，独立归档。
- 适用条件：离线核对授权设备的度量日志与 Quote；上行原文与许可见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 证据状态：`文档核对`（仅对脚本做 `py_compile` 语法校验，未运行真实 TPM 事件日志与 Quote 实测）。本卡自写部分采用 MIT 许可。
