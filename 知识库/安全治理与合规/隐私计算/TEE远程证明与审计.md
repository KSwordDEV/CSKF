# TEE 远程证明与审计检查卡

适用系统与版本：Intel Trust Domain Extensions（TDX，TDX Module 1.x、Linux 内核 `tdx_guest`/KVM TDX 支持）、AMD Secure Encrypted Virtualization–Secure Nested Paging（SEV-SNP，Linux 内核 `sev-guest` 驱动、`/dev/sev-guest`）、Intel SGX（DCAP 证明，ECDSAA Quote）；复用库内 [WAMR SGX 文档](../../二进制/沙箱边界/WAMR运行时与WebAssembly沙箱边界/上游原文/wamr-2.4.6/doc/linux_sgx.md) 与 SGX 侧说明；示例参数按通用内核/驱动接口组织，发行版与固件版本以现场核对 ｜ 权限与前提：只读检查目标主机 `dmesg`/内核模块、`/dev/sev-guest` 或 `/dev/tdx_guest` 设备、远程证明服务/KMS 密钥释放审计日志与白名单配置；不触发证明签发、不解封密钥、不修改白名单与密钥策略 ｜ 完整命令：见 `## 完整命令`（`dmesg`/`ls`/`sysfs` 只读核对、证明审计 JSONL 的 `jq` 与离线 Python 基线核对、KMS/密钥代理只读日志字段） ｜ 预期输出或字段样例：TEE 类型、设备节点、证明结果、度量值（measurement）与白名单匹配、nonce 校验、调试位与策略、TCB 版本、密钥释放审计字段；合成 JSON 样例 ｜ 失败或空结果判据：`/dev/sev-guest` 或 `tdx_guest` 缺失可能是内核未启用/未加载模块或运行在虚拟机中不支持嵌套；`dmesg` 无 TEE 日志不等于未启用；证明成功但度量值不在白名单为高风险；nonce 缺失/重复可能为重放；密钥释放返回 `denied` 不等于配置错误，可能是策略拒绝 ｜ 对应事件与日志字段：证明服务 `<ATTEST_AUDIT_JSONL>`（`time`、`tee_type`、`host`、`nonce_hash`、`measurement`、`tcb`、`policy_id`、`debug_enabled`、`quote_verified`、`result`、`key_id`、`unseal_result`、`error_code`）；Linux 内核 `dmesg`/journald `<LOG_PATH>`；KMS/密钥代理审计（`key_id`、`attestation_id`、`operation`、`result`、`principal`）；云审计事件 `<EVENT_ID>`/`<LOG_PATH>` 写卡时核对 ｜ 来源与许可：Intel TDX 与 SGX 官方架构/证明文档、AMD SEV-SNP API/固件文档、Linux 内核 `tdx_guest`/`sev-guest` 文档、库内 WAMR SGX 上游原文；自写脚本 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

本卡对应防守条目 `B-DEEP-129`，把机密计算远程证明与密钥释放条件整理为可检索的基线检查卡与检测映射。复用库内 SGX/WAMR 原文的架构与度量口径，Intel TDX 与 AMD SEV-SNP 部分依据官方文档核对，**未在真实 TEE 硬件或云实例上运行，也未取得真实证明报告**。

## 适用系统与版本

- **Intel TDX（Trust Domain Extensions）**：
  - 信任域（Trust Domain, TD）由 TDX Module 保护，TD 私有内存经内存加密（TME-MK/TDX Key ID）隔离，CPU 状态受保护；TD 镜像启动时由 TDX Module 计算初始度量值 `MRTD`（SHA-384 累加启动阶段度量），可扩展为 RTMR 寄存器并按构建阶段记录。
  - 远程证明：TD 内的 TDREPORT/TDX Quote 由 TDX 模块与引用服务生成，证明内容包含 `MRTD`/RTMR、TD 属性（属性位、`TDCS` 配置）、签名与证书链；验证方通过 Intel DCAP/Quote Verification 服务校验签名链、TCB 状态与撤销列表。
  - 密钥释放：KMS/密钥代理依据验证通过的 Quote、目标度量值、策略（禁止调试、允许的 TD 属性/版本）释放机密；私钥或密钥明文不应直接写入镜像。
- **AMD SEV-SNP（Secure Nested Paging）**：
  - AMD 安全处理器（PSP/ASP）负责页面加密与完整性保护（RMP，Reverse Map Table）；支持虚拟化等级权限（VMPL，VMPL0–VMPL3，VMPL0 权限最高），用于将密钥释放/证明服务与普通 guest 代码隔离。
  - 启动度量与证明：guest 启动时计算 launch digest；guest 通过 `/dev/sev-guest` 驱动 ioctl（如 `SNP_GET_REPORT`、`SNP_GET_DERIVED_KEY`/`SNP_GET_EXT_REPORT`，具体编号与结构以内核头文件/AMD API 文档核对）获取签名报告。报告由 VCEK（或 VLEK）签名，证书链为 AMD Root Key（ARK）→ AMD SEV Signing Key（ASK）→ VCEK/VLEK，报告中含 `measurement`、`guest_policy`、`vmpl`、`tcb_version`（bootloader/tee/snp/microcode）、`chip_id` 等字段。
  - 策略与密钥释放：`guest_policy` 可约束调试（`DEBUG` 位禁止）、密钥共享/迁移等；密钥代理可要求证明通过、度量值匹配、`vmpl` 为预期值、TCB 不低于最低版本后才向 guest 下发密钥（例如通过 VMPL0 服务或 vTPM/KMS 封装）。
- **Intel SGX 与库内 WAMR 原文**：SGX 通过飞地（enclave）度量 `MRENCLAVE`/`MRSIGNER` 与 Quote 验证实现证明；库内 [WAMR SGX 平台文档](../../二进制/沙箱边界/WAMR运行时与WebAssembly沙箱边界/上游原文/wamr-2.4.6/doc/linux_sgx.md) 记录了 WAMR 在 Linux SGX 上通过 `libsgx_urts`/`libsgx_enclave_common` 等库加载 enclave、签名与调试配置的构建/运行方式；SGX 证明与密钥密封（sealing）可为本卡 TEE 证明字段提供对照，具体版本以库内 `wamr-2.4.6` 原文为准。
- **版本与边界**：不同内核版本对 TDX/SEV-SNP 的支持、`/dev` 节点名（`/dev/tdx_guest`、`/dev/sev-guest`、管理设备 `/dev/sev`）和 KVM 模块参数名称会变化；云厂商（如支持机密虚拟机的公有云）可能提供托管证明服务（如远程证明 API）并封装 attestation token（JWT/CBOR），字段名以对应云文档核对。

## 权限与前提

- 只读核对：`dmesg`/`journalctl` 读取需要 root 或 `CAP_SYSLOG`（`dmesg_restrict`/`sysctl kernel.dmesg_restrict` 可能限制普通用户）；`/dev/sev-guest` 需运行在 SNP guest 内且当前用户对设备有访问权限，**本卡不执行 `ioctl` 获取报告**；`kvm_amd`/`kvm_intel` 模块参数读取为只读 sysfs。
- 只读访问 `<ATTEST_AUDIT_JSONL>`（证明服务审计导出，已脱敏）与 `<VERIFY_POLICY_JSON>`（度量值/策略白名单），不修改 KMS 密钥策略、不执行解封、不导入新白名单。
- 不复制真实 Quote 原文、VCEK 证书私钥、芯片序列号或生产密钥；审计样例只保留哈希或占位。
- 占位符：`<ATTEST_AUDIT_JSONL>`、`<VERIFY_POLICY_JSON>`、`<OUTPUT_JSON>`、`<HOSTNAME>`、`<TEE_TYPE>`（`tdx`/`sev-snp`/`sgx`）、`<MEASUREMENT_HEX>`、`<POLICY_ID>`、`<KEY_ID>`、`<LOG_PATH>`、`<EVENT_ID>`、`<USER>`、`<CLOUD_REGION>`、`<KMS_KEY_ID>`。

## 完整命令

1. 在目标 TEE 主机/guest 内只读核对设备、内核模块与启动日志（按发行版与内核版本替换，不加载/卸载模块）：

```bash
# 内核与 TEE 驱动模块是否加载（只读）
uname -r
lsmod | grep -E '^(kvm_amd|kvm_intel|sev_guest|tdx_guest|ccp|ccp)' || true

# KVM 侧 TEE 能力参数（宿主机才存在；不存在或无权限时记录为「未观测」，不据此判定未启用）
cat /sys/module/kvm_amd/parameters/sev 2>/dev/null
cat /sys/module/kvm_amd/parameters/sev_snp 2>/dev/null
cat /sys/module/kvm_intel/parameters/tdx 2>/dev/null

# TEE guest 设备节点权限与存在性（ls -l 失败表示 guest 内未暴露该接口）
ls -l /dev/sev-guest /dev/tdx_guest /dev/sev 2>/dev/null || true
# 设备节点存在时只读查看节点属性，不打开或 ioctl
stat -c '%A %U:%G %n' /dev/sev-guest /dev/tdx_guest 2>/dev/null || true

# 内核启动与运行时日志中的 TEE/加密虚拟化线索（按关键字过滤，保留上下文）
dmesg 2>/dev/null | grep -iE 'sev|snp|tdx|trust domain|ccp|psp|sgx' | head -n 80
journalctl -k --no-pager 2>/dev/null | grep -iE 'sev|snp|tdx|sgx' | tail -n 80

# dmesg 权限与内核日志限制状态（辅助判断空结果含义）
sysctl kernel.dmesg_restrict 2>/dev/null
```

2. 证明审计与服务日志字段核对（只读导出 JSONL）：

```bash
# 最近 200 条证明/密钥释放记录中失败、未验证 Quote、度量值不匹配、调试位开启的事件
jq -c '
  select(
    (.result != "ok") or (.quote_verified != true) or
    (.measurement_matches_whitelist != true) or (.debug_enabled == true)
  ) | {time, host, tee_type, measurement, policy_id, quote_verified,
       measurement_matches_whitelist, debug_enabled, result, error_code, key_id}
' <ATTEST_AUDIT_JSONL> | tail -n 50

# 同一主机/同一 measurement 反复被拒绝或大量失败（潜在探测/配置漂移）
jq -r 'select(.result != "ok") | [.host, .tee_type, .measurement, .error_code] | @tsv' <ATTEST_AUDIT_JSONL> \
  | sort | uniq -c | sort -nr | head -n 20
```

3. 离线证明与密钥释放基线核对脚本。保存为 `<TEE_CHECK>`，命令 `python <TEE_CHECK> <ATTEST_AUDIT_JSONL> <VERIFY_POLICY_JSON> <OUTPUT_JSON>`：

```bash
python3 - <ATTEST_AUDIT_JSONL> <VERIFY_POLICY_JSON> <OUTPUT_JSON> <<'PY'
# tee_attest_check.py：核对远程证明字段、度量值白名单、策略与密钥释放条件
import json, sys
from datetime import datetime, timezone

def load_jsonl(path):
    rows, bad = [], 0
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                bad += 1
    return rows, bad

def parse_time(s):
    try:
        dt = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None

def main(audit_path, policy_path, out_path):
    rows, bad = load_jsonl(audit_path)
    with open(policy_path, encoding="utf-8") as fh:
        policy = json.load(fh)
    # 策略结构示例：{"allowed": [{"tee_type":"sev-snp","measurement":"<HEX>","min_tcb":{...},"allow_debug":false}]}
    allowed = policy.get("allowed", [])
    allowed_keys = {(str(a.get("tee_type", "")).lower(), str(a.get("measurement", "")).lower()) for a in allowed}
    min_tcb = {(str(a.get("tee_type", "")).lower(), str(a.get("measurement", "")).lower()): a.get("min_tcb", {})
               for a in allowed}

    bad_measurement, debug_enabled, unverified_quote, failed_unseal = [], [], [], []
    nonce_issues, unknown_tee, expired_or_future, key_release_events = [], [], [], []
    seen_nonce = {}

    for r in rows:
        ts = parse_time(r.get("time"))
        rid = str(r.get("event_id", r.get("request_id", "<MISSING_EVENT_ID>")))
        tee = str(r.get("tee_type", "")).lower()
        meas = str(r.get("measurement", "")).lower()
        if tee not in ("tdx", "sev-snp", "sev_snp", "sgx"):
            unknown_tee.append({"event_id": rid, "tee_type": tee})
        if (tee, meas) not in allowed_keys and r.get("attestation_requested", True):
            bad_measurement.append({"event_id": rid, "tee_type": tee, "measurement": meas[:16] + "..."})
        if r.get("debug_enabled") is True and not any(
            a.get("allow_debug") is True and str(a.get("measurement", "")).lower() == meas for a in allowed
        ):
            debug_enabled.append({"event_id": rid, "measurement": meas[:16] + "..."})
        if r.get("quote_verified") is not True and r.get("attestation_requested", True):
            unverified_quote.append({"event_id": rid, "result": r.get("result"), "error_code": r.get("error_code")})
        if r.get("unseal_result") in ("denied", "error", "failed"):
            failed_unseal.append({"event_id": rid, "key_id": r.get("key_id"), "error_code": r.get("error_code")})
        if str(r.get("operation", "")).lower() in ("unseal", "release_key", "decrypt") or r.get("key_id"):
            key_release_events.append(rid)
        # nonce 哈希应唯一且存在；重复/缺失作为重放或埋点缺陷线索
        nh = str(r.get("nonce_hash", ""))
        if r.get("attestation_requested", True):
            if not nh:
                nonce_issues.append({"event_id": rid, "issue": "missing_nonce_hash"})
            else:
                if nh in seen_nonce:
                    nonce_issues.append({"event_id": rid, "issue": "duplicate_nonce_hash", "first": seen_nonce[nh]})
                seen_nonce.setdefault(nh, rid)
        # TCB 低于策略最低值（字段存在时比较）
        need = min_tcb.get((tee, meas), {})
        tcb = r.get("tcb") or {}
        if need and isinstance(tcb, dict):
            for k, v in need.items():
                if k in tcb and str(tcb.get(k)) < str(v):
                    expired_or_future.append({"event_id": rid, "field": k, "actual": tcb.get(k), "min": v})
        # 时间明显异常（晚于当前或早于 2000 年）留空判断
        if ts and (ts.year < 2000 or ts > datetime.now(timezone.utc)):
            expired_or_future.append({"event_id": rid, "issue": "time_out_of_range", "time": r.get("time")})

    result = {
        "rows": len(rows), "malformed_lines": bad,
        "measurement_not_allowed": bad_measurement[:30],
        "debug_enabled_violation": debug_enabled[:30],
        "quote_not_verified": unverified_quote[:30],
        "failed_key_release": failed_unseal[:30],
        "nonce_issues": nonce_issues[:30],
        "unknown_tee_type": unknown_tee[:30],
        "tcb_below_minimum_or_time_anomaly": expired_or_future[:30],
        "key_release_event_count": len(key_release_events),
        "policy_entries": len(allowed),
    }
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("usage: python tee_attest_check.py <ATTEST_AUDIT_JSONL> <VERIFY_POLICY_JSON> <OUTPUT_JSON>")
    main(sys.argv[1], sys.argv[2], sys.argv[3])
PY
```

参数就地说明：脚本中 `measurement` 统一小写比较，TDX 的 MRTD、SEV-SNP 的 launch digest 与 SGX 的 MRENCLAVE/MRSIGNER 格式不同，白名单应按 `tee_type` 分组维护；`tcb` 为对象时逐字段字符串比较，只适用于数值型字段且位数一致的情形，TCB 版本编码以厂商文档核对；nonce 哈希重复可能来自日志聚合重复发送，需按 `event_id` 与上游唯一约束复核。

4. KMS/密钥代理只读核对（以云 KMS 为例，只读调用；具体 API 以云厂商文档核对）：

```bash
# 列出与证明/密钥相关的密钥策略摘要（关注外部主体、禁用轮换、删除计划）
aws kms describe-key --key-id <KMS_KEY_ID> --query 'KeyMetadata.{KeyId,KeyState,KeyManager,Origin,MultiRegion}'
aws kms get-key-rotation-status --key-id <KMS_KEY_ID>
aws kms list-grants --key-id <KMS_KEY_ID>
aws kms get-key-policy --key-id <KMS_KEY_ID> --policy-name default
# 云审计中密钥释放/解密与策略变更事件（按实际日志服务字段核对）
aws cloudtrail lookup-events --lookup-attributes AttributeKey=EventName,AttributeValue=Decrypt --max-results 20 \
  --query 'Events[].{time:EventTime,name:EventName,user:Username}'
```

## 预期输出或字段样例

合成证明审计记录（字段均为占位，不取自真实机器）：

```json
{"event_id":"<EVENT_ID>","time":"2026-12-24T02:10:00Z","host":"<HOSTNAME>","tee_type":"sev-snp","vmpl":0,"measurement":"<MEASUREMENT_HEX>","guest_policy":{"debug":false,"single_socket":true},"debug_enabled":false,"tcb":{"bootloader":3,"tee":0,"snp":12,"microcode":72},"nonce_hash":"<NONCE_HASH>","quote_verified":true,"measurement_matches_whitelist":true,"policy_id":"<POLICY_ID>","operation":"unseal","key_id":"<KEY_ID>","unseal_result":"ok","result":"ok","error_code":""}
```

离线脚本合成输出：

```json
{
  "rows": 120,
  "malformed_lines": 0,
  "measurement_not_allowed": [{"event_id":"<EVENT_ID_2>","tee_type":"tdx","measurement":"<OTHER_MEASUREMENT>..."}],
  "debug_enabled_violation": [],
  "quote_not_verified": [{"event_id":"<EVENT_ID_3>","result":"denied","error_code":"certificate_chain_invalid"}],
  "failed_key_release": [{"event_id":"<EVENT_ID_4>","key_id":"<KEY_ID>","error_code":"policy_denied"}],
  "nonce_issues": [{"event_id":"<EVENT_ID_5>","issue":"missing_nonce_hash"}],
  "unknown_tee_type": [],
  "tcb_below_minimum_or_time_anomaly": [{"event_id":"<EVENT_ID_6>","field":"snp","actual":"10","min":"12"}],
  "key_release_event_count": 45,
  "policy_entries": 3
}
```

`dmesg` 合成样例（仅演示形态，实际输出随内核/固件变化）：

```text
[    0.000000] Memory: 8192K/16384K available
[    2.115000] ccp 0000:04:00.2: sev: SNP enabled
[    2.118000] ccp 0000:04:00.2: sev: SNP firmware version 1.55
[    2.119000] ccp 0000:04:00.2: sev: API version 1.55
```

## 失败或空结果判据

- **`/dev/sev-guest` 不存在**：可能是内核未编译/未启用 `CONFIG_SEV_GUEST`、未在 SNP guest 中运行、云平台屏蔽设备；`dmesg` 无 `SNP enabled` 可能只是日志被清空或 `dmesg_restrict` 限制。应结合云实例规格（是否机密虚拟机）、宿主机 KVM 模块参数与 guest 内核配置核验，不能直接判定未使用 TEE。
- **`/dev/tdx_guest` 不存在或 `kvm_intel/parameters/tdx` 读取失败**：可能是 TDX 模块未加载、硬件不支持、内核版本不支持或运行在嵌套虚拟化环境；`/sys/module/...` 不存在表示模块未加载并非策略违规。
- **`dmesg`/`journalctl` 空结果**：检查 `kernel.dmesg_restrict`（1 表示非特权用户受限）、`systemd-journal` 权限与日志轮转；权限不足输出写「未核实」，不写「无 TEE」。
- **`quote_not_verified` / `measurement_not_allowed`**：先核对策略文件是否最新（镜像升级/重新构建会改变 MRTD/launch digest，白名单未更新导致合法证明被拒，属配置漂移）；若白名单已批准仍持续出现未知度量值且来自非变更窗口，按高优先级事件排查未授权镜像启动。TDX 的 MRTD 与 SEV-SNP launch digest 计算方式不同，不可混用白名单。
- **`debug_enabled_violation`**：`guest_policy.debug=true` 或 TD 调试属性开启会破坏机密性保证；若策略允许诊断环境，需确认有临时审批与到期回收；生产环境默认应为 `false`。
- **`nonce_issues`**：`nonce_hash` 缺失可能只是审计埋点未记录 nonce；重复可能来自同一证明记录重复聚合或重放。应结合证明服务的时间窗口、nonce 生成器与日志唯一键区分，不能仅凭重复直接认定攻击。
- **`tcb_below_minimum` 或证书链失败**：TCB 低于最低版本可能意味着缺少固件/微码安全更新；证书链失败需核对 ARK/ASK 是否在信任库、VCEK 是否被撤销、主机时间是否正确（证书有效期校验依赖准确时钟）。时钟偏移会同时影响时间异常检查。
- **密钥释放 `denied`**：策略拒绝是预期行为（例如证明未通过或目标度量值不匹配）；若同一合法工作负载突然大量被拒，检查 KMS 策略是否变更、证明服务证书是否更新、VMPL/策略参数是否调整。不要为了「恢复」而放宽白名单或授予通配解密权限。
- **平台/版本差异**：云厂商托管 TEE 可能隐藏 `/dev` 接口，仅暴露远程证明 API（如 HTTPS/JWT），此时命令输出为空属正常；改用云审计与证明服务日志字段核对。

## 对应事件与日志字段

| 来源与占位 | 字段/事件 | 用途 | 注意点 |
| --- | --- | --- | --- |
| 证明服务审计 `<ATTEST_AUDIT_JSONL>` / `<LOG_PATH>` | `event_id`、`time`、`host`、`tee_type`、`measurement`、`tcb`、`guest_policy`、`debug_enabled`、`nonce_hash`、`quote_verified`、`measurement_matches_whitelist`、`policy_id`、`result`、`error_code` | 证明验证、白名单匹配与拒绝原因审计 | 不保存 Quote 原文、完整证书链或密钥明文；nonce 只存哈希；度量值可保留摘要或截断 |
| 密钥释放/解封审计 `<LOG_PATH>` / KMS 日志 | `event_id`、`time`、`principal`、`operation`（`unseal`/`release_key`/`Decrypt`/`GenerateDataKey`）、`key_id`、`attestation_id`、`policy_id`、`vmpl`、`result`、`error_code` | 核对密钥是否仅在证明通过后释放、谁在调用 | 审计日志与证明服务通过 `attestation_id` 关联；关注非预期主体高频调用与策略变更 |
| Linux 内核/驱动日志 `<LOG_PATH>` | `dmesg` 中 `ccp`/`sev`/`snp`/`tdx` 关键词、`journalctl -k` 内核消息、模块参数 `/sys/module/kvm_amd/parameters/sev_snp`、`/sys/module/kvm_intel/parameters/tdx` | 核对 TEE 接口与固件/微码线索 | 内核日志可能被 `dmesg_restrict` 限制或轮转清空；缺失不代表未启用 |
| Intel SGX/DCAP | SGX Quote 中 `MRENCLAVE`、`MRSIGNER`、`ISVPRODID`、`ISVSVN`、`ATTRIBUTES`（debug 位）、`MRENCLAVE` 与 `MRSIGNER` 策略；库内 WAMR SGX 文档的编译/调试参数 | SGX 侧对照证明与密封 | WAMR 的 `linux_sgx.md` 记录构建与运行选项，具体 SGX SDK/驱动版本影响证明流程 |
| 云审计/KMS `<EVENT_ID>` / `<LOG_PATH>` | KMS `Decrypt`、`GenerateDataKey`、`CreateGrant`、`PutKeyPolicy`、`ScheduleKeyDeletion`、`DisableKeyRotation`；云证明服务 API 调用日志（事件名按云文档核对） | 核对密钥策略变更与异常解密 | 云平台事件字段名与 ID 各异，写卡时按目标云文档核对；关注跨账号/跨区域授权 |
| 宿主机虚拟化层（可选） | KVM/QEMU 启动参数、SEV-SNP/TDX 固件版本、`/sys/module/kvm_amd/parameters/*`、`/sys/module/kvm_intel/parameters/*` | 核对 TEE 能力是否在宿主机启用 | 只读参数；不能据此确认 guest 真在使用 TEE，需结合 guest 证明与设备节点 |

检测规则方向（静态摘录级，未实测）：(1) 证明服务在非发布窗口出现未授权 `measurement` 且 `quote_verified=true`，按高优先级告警并核对是否镜像被篡改或白名单未同步；(2) `debug_enabled=true` 且策略不允许调试，或 `guest_policy` 变为开放调试/迁移策略；(3) KMS 密钥策略新增公开主体/跨账号主体、`ScheduleKeyDeletion`、`DisableKeyRotation`，或大量 `unseal_result=denied` 后突然成功；(4) 同一 `nonce_hash` 重复提交或 `time` 与证明服务时间差超过阈值（需先核对 NTP 与时钟同步）。误报主要来自镜像发布/白名单变更窗口、TCB 固件升级、证书轮换与日志聚合重复。

## 来源与许可

- Intel：Intel® Trust Domain Extensions（TDX）官方技术文档/白皮书与 Intel SGX 产品文档、DCAP Quote Verification Library 文档（Intel 开发者专区，<https://www.intel.com/>；文档与示例代码许可按 Intel 站点条款，未复制原文或源码）。
- AMD：AMD SEV-SNP API 规范/固件文档与 AMD SEV-SNP 密钥管理/证明说明（AMD 官方文档，<https://www.amd.com/>；具体报告结构、VCEK/VLEK 证书链与 `SNP_GET_REPORT` 字段以 AMD 官方文档与内核头文件为准）。
- Linux 内核：`Documentation/virtual/kvm/` 与 `drivers/virt/coco/` 下 `tdx_guest`、`sev-guest` 相关文档/源码（Linux 内核，GPL-2.0，按内核源码许可；命令只读，不复制内核代码）。
- 库内 SGX/WAMR 资料：[WAMR 2.4.6 Linux SGX 文档](../../二进制/沙箱边界/WAMR运行时与WebAssembly沙箱边界/上游原文/wamr-2.4.6/doc/linux_sgx.md)（库内上游原文，许可以 WAMR 上游 LICENSE 为准）与 [WAMR 机制与源码拆解](../../二进制/沙箱边界/WAMR运行时与WebAssembly沙箱边界/机制与源码拆解.md)（库内自写 MIT）。
- 工具与云文档：Linux `dmesg(1)`、`journalctl(1)`、sysfs 文档；AWS KMS/CloudTrail 文档（<https://docs.aws.amazon.com/>，Microsoft/AWS 文档许可按站点条款）。
- 版本与取得时间：2026-12-24；未在真实 TDX/SEV-SNP/SGX 硬件或云实例运行，未取得证明报告或密钥释放实测输出；TDX/SEV-SNP 驱动接口与字段随内核/固件版本变化，写卡时按目标版本核对。
- 许可：本卡自写正文、基线字段与 Python 脚本采用 MIT；第三方文档与上游原文遵守各自原许可。适用条件：授权范围内的 TEE 合规与日志自查、检测映射设计，不构成证明服务实现或密钥托管合规结论。
- 证据状态：文档核对
