# Secure Boot 与 TPM 度量启动基线（B-DEEP-049）

适用系统与版本：Windows 10/11、Windows Server 2016+（UEFI Secure Boot + BitLocker + TPM 2.0）；Linux x86-64（tpm2-tools 5.7/6.x、`tpm2-tss` 4.x、`/sys/class/tpm/tpm0`）；对照 TCG TPM 2.0 Library Specification Version 185（2026-03）与 TCG PC Client 平台规范 ｜ 权限与前提：仅对自有/授权主机只读核对；Windows 需管理员只读会话查 BitLocker protector 与事件日志，Linux 需 `/dev/tpmrm0` 读权限；不导出 EK 私钥、不创建持久 AK、不写 NV Index、不修改 Secure Boot 变量或 BitLocker protector ｜ 完整命令：见下文 PowerShell 与 `tpm2_*` 只读语句 ｜ 预期输出或字段样例：`SecureBootUEFI=True`、`Secure Boot State=Enabled`、`PCR7` 与 `PCR0–7` SHA-256 快照、`TPM2_Quote` 的 `magic=0xff544347`/`type=0x8018`/`extraData`、BitLocker `Protector Type: TPM`/`TPM And PIN` 与恢复密钥调用审计记录 ｜ 失败或空结果判据：旧版构建无 `Microsoft-Windows-AMSI/Operational` 或 BitLocker 通道时日志为空属覆盖缺口；缺 SHA-256 bank 时 `tpm2_pcrread -g sha256` 失败；PCR 与基线不同不等于入侵（固件/引导配置更新、dbx 撤销均会改变 PCR7）；未开启 BitLocker 时无 protector 字段，不能判为 TPM 异常 ｜ 对应事件与日志字段：Windows Security 与 `Microsoft-Windows-BitLocker-DrivePreparationTool/Operational` 的恢复密钥调用事件（**事件号写卡时核对**）、`Microsoft-Windows-SecureBoot` 相关通道、TPM 设备事件；TPM `TPMS_ATTEST`（`magic`/`type`/`qualifiedSigner`/`extraData`/`clockInfo`/`pcrSelect`/`pcrDigest`）与 `TPMS_QUOTE_INFO`；`<LOG_PATH>`、`<EVENTLOG_PATH>`、`<EVENT_ID>`、`<NONCE_HEX>` ｜ 来源与许可：TCG 规范、Microsoft Learn BitLocker/TPM 文档与 tpm2-tools 5.7 源码静态核对（2026-12-24 取得）＋项目补写 MIT ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-049`，落地 `B-HW-02`、补 `B-CRY-08`，填 [Windows 启动链全景](../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md) 的 UEFI 盲区。机制与上游原文见 [TPM 2.0 机制与命令卡](../TPM与度量启动/TPM2机制与命令卡.md)、[度量日志与 Quote 校验](../TPM与度量启动/代码卡/度量日志与Quote校验.md) 与 [CHIPSEC 平台安全配置检查](../命令卡/固件命令卡/CHIPSEC平台检查.md)。

## 适用系统与版本

- Windows：UEFI Secure Boot、Measured Boot、BitLocker（TPM-only 或 TPM+PIN）；`Confirm-SecureBootUEFI`、`Get-SecureBootPolicy`、`manage-bde -protectors -get`、`Get-BitLockerVolume` 与 `Get-WinEvent`。
- Linux：TPM 2.0 设备 `/dev/tpmrm0`，`tpm2-tools 5.7`（5.x/6.x 参数名以 man 页核对）的 `tpm2_getcap`/`tpm2_pcrread`/`tpm2_eventlog`/`tpm2_quote`。
- PCR 分工口径（按 TCG PC Client 平台规范与本机事件日志核对，不硬编码为唯一实现）：PCR0 CRTM/固件、PCR1 主机平台配置、PCR2 扩展 ROM 代码、PCR3 扩展 ROM 配置、PCR4 Boot Manager 代码、PCR5 Boot Manager 配置、PCR6 平台厂商特定、PCR7 Secure Boot 策略。BitLocker 默认利用 PCR7 度量保护 Secure Boot 完整性；PCR7 变化（Secure Boot 策略/密钥或 dbx 撤销更新）会触发恢复密钥流程，TPM+PIN 的开机前认证与抗暴力尝试不能由 PCR7 替代。
- 占位符：`<PCR_FILE>`、`<EVENTLOG_PATH>`、`<QUOTE_MSG>`、`<QUOTE_SIG>`、`<AK_CTX>`、`<NONCE_HEX>`、`<LOG_PATH>`、`<EVENT_ID>`、`<OUT>`、`<VOLUME>`；示例值均为合成值，不含真实恢复密钥或真实 PCR 哈希。

## 权限与前提

- 只读边界：不执行 `bcdedit`、`manage-bde -protectors -delete`、UEFI 变量写入、SPI 刷写或 TPM NV 写操作；`manage-bde -protectors -get` 仅查询 protector 类型与 ID，**不导出恢复密钥明文**，输出需脱敏留档。
- `tpm2_quote` 需已有 AK 上下文 `<AK_CTX>`（易失或已加载），不创建持久句柄；Quote 只签名 `TPMS_ATTEST`，须用 `-o` 或事件日志重放提供同时刻 PCR 值。
- 基线采集需固定固件版本、Secure Boot 策略版本、dbx 版本与引导配置；变更窗口内先更新基线再判断异常。

## 完整命令

```powershell
# 1) Secure Boot 与 BitLocker 状态只读核对（管理员只读会话）
Confirm-SecureBootUEFI
Get-SecureBootPolicy | Select-Object Name, Value
Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\SecureBoot\State' -ErrorAction SilentlyContinue |
    Select-Object UEFISecureBootEnabled, AvailableUpdates, ServerSIHState
Get-BitLockerVolume -MountPoint <VOLUME> |
    Select-Object MountPoint, ProtectionStatus, LockStatus, EncryptionPercentage, KeyProtector
manage-bde -protectors -get <VOLUME>
```

参数就地说明：`Confirm-SecureBootUEFI` 返回当前 UEFI Secure Boot 是否启用；`Get-SecureBootPolicy` 与 `SecureBoot\State` 键只读查看策略与更新状态；`Get-BitLockerVolume` 的 `KeyProtector` 与 `manage-bde -protectors -get` 用于区分 `TPM`、`TPM And PIN`、`Numerical Password`（恢复密钥，仅看类型与 ID，不导出密码）。

```powershell
# 2) 恢复密钥调用与启动链审计事件检索（事件号按本机 manifest 核对，先枚举通道）
Get-WinEvent -ListLog '*BitLocker*', '*SecureBoot*', '*TPM*' -ErrorAction SilentlyContinue |
    Select-Object LogName, IsEnabled, RecordCount
Get-WinEvent -FilterHashtable @{ LogName = 'Microsoft-Windows-BitLocker-DrivePreparationTool/Operational' } `
    -MaxEvents <MAX_EVENTS> -ErrorAction SilentlyContinue |
    Where-Object { $_.Message -match '(?i)recovery key| TPM |protector|unlock' } |
    Select-Object TimeCreated, Id, ProviderName, Message |
    Export-Csv -NoTypeInformation -Encoding UTF8 (Join-Path <OUT> 'bitlocker_audit.csv')
```

参数就地说明：`-ListLog` 先确认通道是否存在与启用；`-FilterHashtable` 按通道读取后用 `Where-Object` 关键字筛选恢复密钥/TPM/protector 相关记录，避免硬编码未核实的事件号；`ToXml()` 或 `Export-Csv` 留档前需剔除可能含恢复密钥的字段。Windows Security/TPM 相关 `<EVENT_ID>` 写卡时按本机 `Get-WinEvent -ListProvider` 核对。

```bash
# 3) Linux TPM 能力、PCR0–7 快照与事件日志重放（只读）
tpm2_getcap -c properties-fixed
tpm2_getcap -c pcrs
tpm2_pcrread -o <PCR_FILE> sha256:0,1,2,3,4,5,6,7
tpm2_eventlog <EVENTLOG_PATH> 2>/dev/null | head -n 80
```

参数就地说明：`-c properties-fixed` 核对 `TPM_PT_FAMILY_INDICATOR` 与 `TPM_PT_REVISION`；`-c pcrs` 确认已分配 SHA-256 bank；`-o <PCR_FILE>` 保存序列化 PCR 快照（stdout 同时打印十六进制）；`tpm2_eventlog` 解析 TCG Crypto-Agile 事件日志，首条 `EV_NO_ACTION` Spec ID 事件不参与 PCR 扩展，`EV_EFI_HCRTM_EVENT` 在 PCR0 按 Part 1 §34.3 预置 locality 字节 `0x04`。

```bash
# 4) 新鲜度 Quote（已有 AK 上下文，不创建持久对象）
tpm2_quote -c <AK_CTX> -l sha256:0,1,2,3,4,5,6,7 -q <NONCE_HEX> \
  -m <QUOTE_MSG> -s <QUOTE_SIG> -o <PCR_FILE>
```

参数就地说明：`-q <NONCE_HEX>` 填入 `TPMS_ATTEST.extraData` 防重放；`-m`/`-s`/`-o` 分别输出 `TPMS_ATTEST` 字节、AK 签名与同时刻 PCR 值；验签与事件日志重放示例见 [度量日志与 Quote 校验](../TPM与度量启动/代码卡/度量日志与Quote校验.md)。

## 预期输出或字段样例

Windows 合成样例：

```text
True                                    # Confirm-SecureBootUEFI
MountPoint  ProtectionStatus  KeyProtector
C:          On                {TPM, TPM And PIN, Numerical Password}
```

BitLocker 审计合成样例（事件号写卡时核对）：

```text
TimeCreated          Id      Message（节选）
2026-12-24T10:00:00Z <EVENT_ID>  BitLocker recovery key was used to unlock <VOLUME>
```

Linux PCR 快照合成样例（占位值）：

```text
sha256:
  0 : 0x<PCR0_HASH>
  1 : 0x<PCR1_HASH>
  ...
  7 : 0x<PCR7_HASH>
```

Quote 验签字段合成样例：`magic=0xff544347`、`type=0x8018`、`extraData=<NONCE_HEX>`、`clockInfo`、`pcrSelect`、`pcrDigest`；`pcrDigest` 是所选 PCR 按签名密钥哈希算法拼接后的摘要，与事件日志重放 PCR 重算结果一致才算通过。

## 失败或空结果判据

- `Confirm-SecureBootUEFI` 报不支持或返回 False：设备非 UEFI 或 Secure Boot 未启用，PCR7 绑定基线与 BitLocker Secure Boot 保护口径不适用；仍可核对 PCR0–7 与 BitLocker protector 类型。
- `Get-WinEvent -ListLog` 无 BitLocker/SecureBoot 通道：该版本未注册对应提供程序或日志被禁用，空结果属覆盖缺口，不能判「无恢复密钥调用」；改用 Security 通道与 TPM-WMI 事件并按本机核对事件号。
- 缺少 SHA-256 bank：`tpm2_getcap -c pcrs` 可见分配情况，未分配时 `tpm2_pcrread sha256:...` 失败；改用实际分配的 bank 并更新基线，不把失败当成 PCR 篡改。
- `tpm2_quote` 报授权错误：`<AK_CTX>` 无效或策略授权不满足，属于环境/权限条件而非攻击证据。
- PCR7 与基线不同：先核对 Secure Boot 策略、PK/KEK/db/dbx 更新、固件升级与引导管理器变更；**PCR 变化不能直接判为入侵**。
- 事件日志重放 PCR 与同时刻 `tpm2_pcrread` 不一致：可能是重启/PCR 扩展顺序变化或日志被截断，需在同一启动周期内重新采集；Quote 与日志必须同一 boot cycle 对齐。
- BitLocker 恢复密钥调用事件含敏感信息：仅留档事件号、时间与卷名，禁止把恢复密钥明文复制到报告或 `<LOG_PATH>`。

## 对应事件与日志字段

| 观测面 | 字段/结构 | 核对用途 |
| --- | --- | --- |
| Windows Secure Boot 状态 | `Confirm-SecureBootUEFI`、`UEFISecureBootEnabled`、`AvailableUpdates`、`Secure Boot Policy` | 确认 Secure Boot 已启用及策略更新状态 |
| BitLocker protector | `ProtectionStatus`、`LockStatus`、`KeyProtector` 类型（TPM / TPM And PIN / Numerical Password）、protector ID | 区分 TPM-only 与 TPM+PIN，确认恢复密钥 protector 存在；不导出密钥明文 |
| 恢复密钥与启动审计 | `Microsoft-Windows-BitLocker-DrivePreparationTool/Operational` 中恢复密钥使用/TPM 解锁/protector 变更记录、Security 通道相关 `<EVENT_ID>`（写卡时核对） | 非维护窗口的恢复密钥调用是优先复核线索，需与固件/引导变更工单对齐 |
| TPM 度量与 Quote | `TPMS_ATTEST`：`magic`、`type`、`qualifiedSigner`、`extraData`、`clockInfo`、`firmwareVersion`、`attested`；`TPMS_QUOTE_INFO`：`pcrSelect`、`pcrDigest` | 验证 Quote 新鲜度、AK 可信与所选 PCR 完整性 |
| 事件日志与 PCR | `Spec ID Event03`、`EV_NO_ACTION`、`EV_EFI_HCRTM_EVENT`（PCR0 locality `0x04`）、PCR0–7 SHA-256 值 | 重放启动链并与 PCR 快照对比，定位变化发生在哪个阶段 |
| 平台锁（联动） | CHIPSEC `common.secureboot.variables`、`common.spi_lock` 的 PK/KEK/db/dbx 属性与 `FlashLockDown`（见 [CHIPSEC 平台检查](../命令卡/固件命令卡/CHIPSEC平台检查.md)） | 核对 Secure Boot 变量写保护与 SPI 锁是否生效 |

## 规则方向与误报对照

- 规则方向：
  1. PCR7 偏离基线：同一硬件与固件/策略版本下 PCR7 偏离批准基线，且无 Secure Boot 策略/密钥/dbx 变更工单；关联 BitLocker 恢复密钥调用事件。
  2. PCR0–7 组合偏离：按 PCR 索引定位偏离阶段（固件、平台配置、Boot Manager、Secure Boot 策略），并与固件版本台账及 CHIPSEC 锁状态联动。
  3. 恢复密钥异常调用：非维护窗口出现 BitLocker 恢复密钥解锁或 protector 变更记录；与 TPM 状态与 `Get-BitLockerVolume` 变更记录对齐。
  4. 证明链校验失败：`TPMS_ATTEST.magic`/`type` 不符、`extraData` 与 `<NONCE_HEX>` 不一致、AK 公钥不可信、事件日志重放 PCR 与 `pcrDigest` 不一致。
- 误报与调优：
  - 固件升级、BIOS 设置变更、Secure Boot dbx 撤销更新、Windows 功能更新与 BitLocker  protector 调整都会合法改变 PCR 与触发恢复密钥；需以变更管理与维护窗口为先决过滤条件。
  - PCR 是单向累积值，「与基线不同」只说明启动度量链发生变化，不能单独区分合法更新与恶意引导程序；必须结合事件日志重放定位具体事件与签名校验结果。
  - 容器/虚拟机与不同主板平台的 PCR 布局与 bank 不同，基线按机型与固件版本分组维护。
  - 本卡为检测映射与只读核对设计，**未在任何真实主机上采集 PCR、Quote 或 BitLocker 恢复密钥审计日志**；上线前需在授权测试机做正负样本回归并核对 ATT&CK technique ID（写卡时核对）。

## 来源与许可

- 来源：TCG《Trusted Platform Module 2.0 Library Specification》Version 185（2026-03，<https://trustedcomputinggroup.org/resource/tpm-library-specification/>）；Microsoft Learn《Trusted Platform Module overview》与 BitLocker Countermeasures 文档（库内归档见 [TPM与度量启动/上游原文/README.md](../TPM与度量启动/上游原文/README.md)）；`tpm2-software/tpm2-tools` tag `5.7`（BSD-3-Clause）、`tpm2-tss` 提交 `625c4ace520620ad115c0697a30ef88ca9ef8fc3`（BSD-2-Clause），源码与许可见 [TPM与度量启动/上游原文/README.md](../TPM与度量启动/上游原文/README.md) 与 [SHA256SUMS.txt](../TPM与度量启动/上游原文/SHA256SUMS.txt)；CHIPSEC 1.13.16（GPL-2.0-only）核对口径见 [CHIPSEC 平台安全配置检查](../命令卡/固件命令卡/CHIPSEC平台检查.md)。取得时间：2026-12-24。
- 许可：上游规范与源码按各自许可独立归档，不并入自写内容；本卡项目补写部分采用 MIT 许可。
- 适用条件：仅用于授权主机的只读 Secure Boot/TPM/BitLocker 核对与检测映射；不导出密钥、不写 NV、不改 Secure Boot 变量或 protector；3GPP 之外的 Windows 事件号以本机 manifest 核对为准。

## 证据状态

证据状态：文档核对。PCR/Quote/BitLocker 口径对照库内归档规范与源码静态核对；未连接真实 TPM、未采集 BitLocker 恢复密钥调用日志、未验证规则命中。
