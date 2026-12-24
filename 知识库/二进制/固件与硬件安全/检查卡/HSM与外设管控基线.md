# HSM 与外设管控基线（B-DEEP-055）

适用系统与版本：HSM/SE/TPM/硬件钱包与防克隆设备认证（对照 AMD SEV-SNP 证明报告与 VCEK/VLEK 链、PKCS#11 令牌）；Linux x86-64 的 IOMMU/VT-d、Thunderbolt/USB4（Linux 内核文档 `thunderbolt.rst`/`iommu.rst` 与 `drivers/thunderbolt/switch.c`）、USB 设备白名单；Windows 10/11 的 PnP 与 DMA 防护台账；只读工具 `lspci`、`lsusb`、`udevadm`、`journalctl`、`dmesg`、`pkcs11-tool`、`jq`、`rg` ｜ 权限与前提：仅对自有或书面授权主机与硬件模块做只读核对；不导出私钥/种子/唯一芯片秘密、不写 `authorized`/`security` sysfs、不刷写设备 NVM、不关闭内核 DMA 防护、不向第三方设备植入固件 ｜ 完整命令：见下文 sysfs/内核日志/PKCS#11 只读语句与基线核对脚本 ｜ 预期输出或字段样例：`security=user|secure|dponly|usbonly|nopcie`、`iommu_dma_protection=1`、`authorized=0`、`DMAR:[DMA Write] Request device [00:02.0] fault addr ...`、`ACPI DMAR:DRHD/RMRR`、`SEV-SNP API:<major>.<minor> build:<build>`、证明报告 `measurement[48]`/`policy`/`reported_tcb`/`guest_svn`/`KEY_SEL`、`pkcs11-tool -L` 插槽与 `CKA_EXTRACTABLE=false` 合规登记 ｜ 失败或空结果判据：无 Thunderbolt 控制器时 `domain*` 不存在属正常，不等于 DMA 防护已启用；`iommu_dma_protection=0` 或 `security=none` 表示 DMA 防护弱点，需结合平台 IOMMU 与策略复核；DMA 翻译故障可能来自驱动 bug 或 RMRR 例外，单条不判恶意；`pkcs11-tool --list-objects` 只列对象属性，不能证明密钥永不离开模块，需结合模块认证与固件 attestation ｜ 对应事件与日志字段：设备认证与固件证明字段、USB 外设白名单与授权记录、Thunderbolt `security`/`iommu_dma_protection`/`authorized`/`unique_id`/`AUTHORIZED=<n>` uevent、内核 `DMAR`/IOMMU 故障、Windows PnP 与设备审计；`<LOG_PATH>`、`<OUT>`、`<EVENT_ID>`（厂商事件号写卡时核对） ｜ 来源与许可：Linux 内核文档与驱动源码（GPL-2.0）、AMD #56860 Rev. 1.58 与 `sev-guest`（公开规范/GPL-2.0）、PKCS#11 标准口径与库内外设接口卡（2026-12-24 取得）＋项目补写 MIT ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-055`，落地 `B-CRY-07`、补 `R-IA-09`/`B-HW-08` 外设与防克隆缺项；机制见 [PCIe DMA、IOMMU/VT-d 与 Thunderbolt 设备授权](../外设接口/PCIe-DMA与Thunderbolt.md)、[AMD PSP/SEV-SNP 与 Pluton 对照](../平台信任根/AMD-PSP与Pluton.md) 与 [TPM 2.0 机制与命令卡](../TPM与度量启动/TPM2机制与命令卡.md)。

## 适用系统与版本

- 设备认证与固件 attestation：
  - AMD SEV-SNP 报告字段（`sev-guest/include/attestation.h`）：`version`、`guest_svn`、`policy`、`measurement[48]`、`host_data[32]`、`id_key_digest[48]`、`author_key_digest[48]`、`reported_tcb`、`chip_id`、`signature`（ECDSA r/s）；证书链 AMD Root CA（ARK）→ AMD SEV CA（ASK）→ VCEK，或 `KEY_SEL=1` 时的 VLEK；`REPORT_DATA` 由 guest 提供，可绑定临时公钥/随机数。
  - HSM/SE/硬件钱包通用字段：`module_firmware_version`、`attestation_cert_chain`、`cert_fingerprint_sha256`、`device_auth_result`、`counter/tamper_status`、`key_handle`、`key_never_extractable`、`algorithm_policy`、`fips_or_common_criteria_level`（按模块认证范围核对）。密钥不出模块需以模块认证、固件 attestation 与访问控制共同证明，不能只看对象属性。
- DMA/IOMMU 与外设授权（Linux）：`/sys/bus/thunderbolt/devices/domainX/security`（`none`/`user`/`secure`/`dponly`/`usbonly`/`nopcie`）、`iommu_dma_protection`（`0`/`1`）、`<domain>-<port>/authorized`（`0`/`1`/`2`）、`key`、`unique_id`、`vendor`、`device`、`device_name`；内核 `DMAR`/DRHD/RMRR、IOTLB 失效与 `DMAR:[fault reason ...]` 故障行。
- 占位符：`<LOG_PATH>`、`<OUT>`、`<MODULE_JSON>`、`<USB_WHITELIST>`、`<EVENT_ID>`、`<DEVICE_ID_HASH>`、`<SERIAL_DEV>`；示例值均为合成占位，不写真实芯片 ID、证书私钥或设备唯一标识。

## 权限与前提

- 只读边界：只读取 sysfs、内核日志、PCI/USB 设备表与 PKCS#11 插槽/公开对象属性；不写 `authorized`/`security`/`key`，不修改 udev 规则，不执行 `pkcs11-tool --write-object`/密钥导入导出。
- 策略提示：Linux 文档示例中的 `udev` 规则在 `iommu_dma_protection=1` 时自动写 `authorized=1`，会跳过人工确认；是否采用须由设备所有者评估并记录在基线中，本卡不直接推荐照抄。
- 变更前记录 USB/Thunderbolt 设备清单、IOMMU 启动参数与固件版本，作为回滚与差异核对依据。

## 完整命令

```bash
# 0) 内核启动与运行期 DMA/IOMMU/Thunderbolt 线索（只读）
cat /proc/cmdline | tr ' ' '\n' | grep -iE 'intel_iommu|amd_iommu|iommu' || true
dmesg 2>/dev/null | grep -iE 'DMAR|iommu|thunderbolt|usb4|AMD-Vi' | head -n 80 > <LOG_PATH>
lspci -nn -D | head -n 80
```

参数就地说明：`/proc/cmdline` 核对 `intel_iommu`/`amd_iommu` 启动参数；`dmesg` 抓取 `ACPI DMAR:DRHD`/`RMRR`、`PCI-DMA: Using DMAR IOMMU` 与运行期 `DMAR:[DMA Write] ... fault addr ...`；`lspci -nn -D` 列出 PCI 设备与域:总线:设备号，用于识别热插拔与异常 DMA 主设备。

```bash
# 1) Thunderbolt/USB4 安全级别与设备授权只读核对（不写任何 sysfs 属性）
for d in /sys/bus/thunderbolt/devices/domain*; do
  [ -d "$d" ] || continue
  printf '%s security=%s iommu_dma_protection=%s\n' \
    "$d" "$(cat "$d/security" 2>/dev/null)" "$(cat "$d/iommu_dma_protection" 2>/dev/null)"
done
find /sys/bus/thunderbolt/devices -maxdepth 2 -name authorized -print 2>/dev/null | while read -r a; do
  printf '%s authorized=%s unique_id=%s\n' "$a" "$(cat "$a" 2>/dev/null)" "$(cat "$(dirname "$a")/unique_id" 2>/dev/null)"
done
journalctl -k -b 2>/dev/null | grep -iE 'AUTHORIZED=|thunderbolt|DMAR' | tail -n 60 >> <LOG_PATH>
```

参数就地说明：`domain*` 不存在表示无 Thunderbolt 控制器（非异常）；`security` 与 `iommu_dma_protection` 是防护基线核心；`authorized` 与 `unique_id` 仅读取，用于核对设备授权白名单；`AUTHORIZED=<n>` uevent 来自 `drivers/thunderbolt/switch.c` 的授权流程，可关联授权时间线。

```bash
# 2) USB 外设清单与 PKCS#11 插槽/公开对象只读核对（不导出私钥）
lsusb 2>/dev/null | head -n 60
udevadm info --query=property --name=<DEVICE_NODE> 2>/dev/null | grep -E '^(ID_VENDOR|ID_MODEL|ID_SERIAL|ID_USB)' | sed 's/ID_SERIAL.*/ID_SERIAL=<REDACTED>/'
pkcs11-tool -L 2>/dev/null
pkcs11-tool --list-objects --type pubkey,cert 2>/dev/null | head -n 60
```

参数就地说明：`lsusb` 列出当前 USB 设备用于与 `<USB_WHITELIST>` 比对；`udevadm info --query=property` 只读查询设备属性并屏蔽序列号；`pkcs11-tool -L` 列插槽，`--list-objects --type pubkey,cert` 只列公钥与证书，不访问私钥对象；`CKA_EXTRACTABLE=false` 一类属性需按模块文档与认证报告核对。

```bash
# 3) 离线基线核对：外设白名单、DMA 防护与密钥不出模块合规登记（合成输入）
python3 - <LOG_PATH> <USB_WHITELIST> <MODULE_JSON> <OUT> <<'PY'
import json, re, sys

log_path, whitelist_path, module_path, out_path = sys.argv[1:5]
log_text = open(log_path, encoding='utf-8', errors='replace').read()
whitelist = set(json.load(open(whitelist_path, encoding='utf-8')).get('allowed_usb_ids', []))
module = json.load(open(module_path, encoding='utf-8'))

findings = []
if re.search(r'security=none\b', log_text):
    findings.append({'rule': 'tb_security_none', 'detail': 'Thunderbolt security=none'})
if re.search(r'iommu_dma_protection=0\b', log_text):
    findings.append({'rule': 'tb_iommu_dma_protection_off', 'detail': 'iommu_dma_protection=0'})
if re.search(r'DMAR:\[.*fault', log_text):
    findings.append({'rule': 'dma_translation_fault', 'detail': 'review device and driver'})
for line in log_text.splitlines():
    m = re.search(r'ID_VENDOR_ID=([0-9a-fA-F]{4}).*ID_MODEL_ID=([0-9a-fA-F]{4})', line)
    if m:
        vid_pid = f'{m.group(1)}:{m.group(2)}'
        if vid_pid not in whitelist:
            findings.append({'rule': 'usb_not_whitelisted', 'vid_pid': vid_pid})

for key in ('module_firmware_version', 'attestation_cert_chain', 'cert_fingerprint_sha256', 'key_never_extractable'):
    if not module.get(key):
        findings.append({'rule': 'module_attestation_field_missing', 'field': key})

summary = {'findings': findings, 'finding_count': len(findings)}
with open(out_path, 'w', encoding='utf-8') as out:
    json.dump(summary, out, ensure_ascii=False, indent=2)
print(json.dumps(summary, ensure_ascii=False))
PY
```

参数就地说明：`security=none` 与 `iommu_dma_protection=0` 按只读输出文本匹配；`DMAR:[...]fault` 仅列为复核线索，需区分驱动缺陷与未授权 DMA；`allowed_usb_ids` 为 `VID:PID` 白名单，未登记项标复核而非自动阻断；`module` 的四个字段缺任一项记合规登记缺口，不自动判密钥可导出。

## 预期输出或字段样例

Thunderbolt 只读合成样例：

```text
/sys/bus/thunderbolt/devices/domain0 security=user iommu_dma_protection=1
.../domain0-1/authorized=0 unique_id=<DEVICE_ID_HASH>
```

DMA 故障合成样例（字符串格式见 Linux `Documentation/arch/x86/iommu.rst`）：

```text
DMAR:[DMA Write] Request device [00:02.0] fault addr <IOVA>
DMAR:[fault reason 05] PTE Write access is not set
```

合规台账合成样例（字段按组织与模块认证范围核对）：

```json
{"device_id_hash": "<DEVICE_ID_HASH>", "module_type": "HSM|SE|TPM|hardware_wallet", "module_firmware_version": "<FW_VERSION>", "attestation_cert_chain": "<CHAIN_ID>", "cert_fingerprint_sha256": "<CERT_FP>", "attestation_measurement": "<MEASUREMENT>", "attestation_policy": "<POLICY>", "reported_tcb": "<TCB>", "key_never_extractable": true, "usb_whitelist_version": "<WL_VERSION>", "tb_security_level": "user", "iommu_dma_protection": 1, "authorized_baseline": 0, "compliance_status": "compliant"}
```

## 失败或空结果判据

- `domain*` 不存在：无 Thunderbolt/USB4 控制器或 sysfs 不可见，属正常/覆盖缺口，不代表 DMA 防护已启用；改查 IOMMU 启动参数与 `lspci` 设备清单。
- `security=none` 或 `iommu_dma_protection=0`：Thunderbolt DMA 防护不足；仅在设备所有者确认平台其他 DMA 隔离机制并记录例外后方可接受。
- `DMAR:[...]fault`：可能是驱动 bug、RMRR 恒等映射例外、设备热插拔或恶意未映射 DMA；结合 `bus/devfn`、`domain_id`、驱动版本与授权变更记录判断，单条不判恶意。
- `pkcs11-tool -L` 无输出：插槽驱动缺失或设备未接入，属采集缺口；`--list-objects` 只列公开对象，不能证明私钥不可导出，需结合模块认证与固件 attestation 报告。
- 证明报告 `measurement`/`reported_tcb`/`guest_svn` 与批准基线不符：先核对固件升级、TCB 轮换与 VCEK/VLEK 证书链（`ARK → ASK → VCEK` 或 `KEY_SEL=1` 的 VLEK），不把单次差异直接判为克隆或篡改。
- USB 白名单命中 `usb_not_whitelisted`：可能是未登记的新外设或共享 VID:PID 的不同产品，需结合 `unique_id`/设备类与工单复核。

## 对应事件与日志字段

| 基线域 | 字段 | 来源与前提 |
| --- | --- | --- |
| 设备认证与固件证明 | `module_type`、`module_firmware_version`、`attestation_cert_chain`、`cert_fingerprint_sha256`、`measurement[48]`、`policy`、`reported_tcb`、`guest_svn`、`id_key_digest`、`author_key_digest`、`KEY_SEL`、`signature`、`REPORT_DATA` | SEV-SNP 报告与 HSM/SE 证明接口；验签链与字段以模块厂商文档与证书链为准，不保存芯片唯一秘密 |
| 密钥不出模块 | `key_handle`、`key_never_extractable`、`algorithm_policy`、`non_exportable_attestation`、`module_certification_scope`、`tamper_status` | PKCS#11 公开对象属性与模块认证/证明报告联合核对；对象属性单独不构成证明 |
| USB 外设白名单 | `vid_pid`、`usb_class`、`unique_id`、`device_name`、`usb_whitelist_version`、`approval_ticket_id`、`udev_rule_hash` | `lsusb`/`udevadm` 与资产白名单；序列号脱敏，自动授权 udev 规则单独登记 |
| DMA/IOMMU 策略 | `intel_iommu`/`amd_iommu` 参数、`ACPI DMAR:DRHD`/`RMRR`、`DMAR:[fault reason ...]`、`bus/devfn`、`domain_id`、`security`、`iommu_dma_protection`、`authorized`、`AUTHORIZED=<n>` uevent、`<EVENT_ID>`（写卡时核对） | `/proc/cmdline`、内核日志与 Thunderbolt sysfs；`RMRR` 恒等映射为例外清单项 |
| 合规登记 | `device_id_hash`、`owner`、`compliance_status`、`last_reviewed`、`evidence_hash` | 资产与合规台账；缺字段标「待核实」 |

## 规则方向与误报对照

- 规则方向：
  1. 外设白名单偏离：出现未登记 `VID:PID` USB/Thunderbolt 设备，或 `authorized=1` 但无授权工单与 `unique_id` 登记。
  2. DMA 防护退化：`security=none`、`iommu_dma_protection=0`、IOMMU 启动参数缺失，或自动授权 udev 规则绕过人工确认且未登记例外。
  3. DMA 翻译故障聚类：同一 `bus/devfn` 短时多次 `DMAR:[...]fault`，关联设备热插拔与驱动变更；作为复核线索。
  4. 设备认证/防克隆：固件 attestation `measurement`/`reported_tcb` 偏离基线、证书链或指纹不受信任、密钥对象出现可导出属性或模块认证范围与用途不符。
- 误报与调优：
  - 合法外接存储、扩展坞、维护探针与 USB 设备枚举会触发白名单告警；按资产类型、工位与维护窗口设例外，并登记 `approval_ticket_id`。
  - RMRR 保留内存与驱动缺陷会造成 DMA 翻译故障，须先排除平台例外与驱动版本再升级处置。
  - 无 Thunderbolt 控制器或容器环境看不到宿主 sysfs 时，`domain*` 为空属覆盖缺口；不要把「看不到」写成「已防护」。
  - 模块认证（如 FIPS/CC）有明确的边界与版本，不能把某模块的认证扩展推断到整机或其他固件组件；`pkcs11-tool` 属性仅作初筛。
  - 本卡**未连接真实 HSM/SE/硬件钱包、未插拔 Thunderbolt/USB 设备、未运行上述命令**；上线前需在授权测试机与模块上做只读回归并核对 ATT&CK technique ID（写卡时核对）。

## 来源与许可

- 来源：库内 [PCIe DMA、IOMMU/VT-d 与 Thunderbolt 设备授权](../外设接口/PCIe-DMA与Thunderbolt.md)（静态摘录，归档 Linux `Documentation/admin-guide/thunderbolt.rst`、`Documentation/arch/x86/iommu.rst`、`drivers/thunderbolt/switch.c`、`drivers/iommu/intel/iommu.c` 与 `irq_remapping.c`，见 [外设接口/上游原文/README.md](../外设接口/上游原文/README.md)）；[AMD PSP/SEV-SNP 与 Pluton 对照](../平台信任根/AMD-PSP与Pluton.md)（来源报告，含 AMD #56860 Rev. 1.58 报告字段与 `sev-guest` UAPI）；[BadUSB 与 Facedancer](../外设接口/BadUSB与Facedancer.md)；PKCS#11 标准对象属性口径。取得时间：2026-12-24。
- 许可：Linux 内核源码 GPL-2.0、`sev-guest` GPL-2.0，上游独立归档并遵守各自许可；本卡项目补写部分采用 MIT 许可。
- 适用条件：仅用于自有或书面授权主机、外设与硬件模块的只读基线核对；不导出私钥/芯片秘密、不修改授权或安全级别、不刷写 NVM、不绕过 IOMMU 或设备认证；具体字段以模块厂商文档与平台手册为准。

## 证据状态

证据状态：文档核对。字段、sysfs 路径与日志字符串对照库内归档 Linux 内核文档/驱动与 AMD 公开规范核对；未在真实硬件上运行命令、未验证设备 attestation 或外设授权事件。
