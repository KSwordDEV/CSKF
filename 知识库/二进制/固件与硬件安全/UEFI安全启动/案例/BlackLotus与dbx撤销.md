# BlackLotus 与 dbx 撤销：CVE-2022-21894 / KB5025885 更新边界

## 标题与范围

本文整理 Microsoft 官方来源报告中关于 BlackLotus UEFI bootkit 的 Secure Boot 绕过、DB/DBX 撤销与 KB5025885 分阶段缓解的边界条件，并给出不含真实样本、不在第三方设备实施攻击的案例复现边界。涉及的上游原文与官方页面快照见 [上游原文](上游原文/README.md)，校验见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

- 关联条目：R-DEEP-053 的 UEFI 安全启动机制与认证变量（PK/KEK/db/dbx、认证变量写入，见同目录 `../上游原文/README.md` 的 EDK2 归档）；R-HW-08 的 [UEFI/BIOS 固件检查](../../命令卡/固件命令卡/UEFI检查.md)。
- 证据状态：`文档核对`。结论来自官方 KB 与开源对象仓库的静态核对；未取得 BlackLotus 真实样本，未在真实硬件上执行撤销或恢复流程。

## 机制与材料拆解

### 1. 影响版本与前提

[KB5025885 原文](上游原文/文档/KB5025885.html) 的 "Scope of Impact" 与 "Understanding the risks" 给出适用场景：

> "All Windows devices with Secure Boot protections enabled are affected by the BlackLotus bootkit. Mitigations are available for supported versions of Windows."

> "For the BlackLotus UEFI bootkit exploit described in this article to be possible, an attacker must gain administrative privileges on a device or gain physical access to the device. This can be done by accessing the device physically or remotely, such as by using a hypervisor to access VMs/cloud."

即前提为**已启用 Secure Boot 的 Windows 设备**且攻击者具备管理员权限或物理接触（含通过 hypervisor 访问 VM/云主机）。KB5025885 的 "Applies To" 列出 Windows 10 22H2、Windows 11 22H2/23H2/24H2/25H2、Windows Server 2016–2025 及 LTSC/ESU 版本；缓解自 2024-07-09 及后续安全更新提供，但**默认不启用**。

CVE 关联：KB5025885 正文将 BlackLotus 绕过追踪为 `CVE-2023-24932`，并在 "References" 中列出《Guidance for investigating attacks using CVE-2022-21894: The BlackLotus campaign》。NVD 对 `CVE-2022-21894` 的英文标题为 "Secure Boot Security Feature Bypass Vulnerability"（2022-01-11 发布）。MSRC 博客为 JavaScript 渲染页，正文快照未取得，故其具体技术断言不在本文逐条转述，写卡时核对。

### 2. ESP / bootmgfw 持久化条件与撤销链

KB5025885 的 "Mitigation deployment guidelines" 将缓解拆成四步，顺序由互锁机制保证（"The mitigations are interlocked so that they cannot be deployed in the incorrect order."）：

1. 向 `DB` 添加 `Windows UEFI CA 2023` 证书，并将 `bootmgfw.efi` 更新为该 CA 签名的 Boot Manager。原文："This step will add the 2023 Secure Boot certificates to the UEFI 'Secure Boot Signature Database' (DB) and Key Exchange Key variable. In addition, it will update the boot manager to the 2023 signed boot manager."
2. 验证 `UEFICA2023Status` 为 `Updated`（`HKLM:\SYSTEM\CurrentControlSet\Control\SecureBoot\Servicing`）。
3. 向 `DBX` 加入 `Microsoft Windows Production PCA 2011` 证书，撤销所有该证书签名的旧 Boot Manager。原文："In this step, updating the DBX will add the 'Windows Production CA 2011' certificate to the DBX. This will cause all boot managers signed by this certificate to no longer be trusted."
4. 向固件写入安全版本号 `SVN`，由新 Boot Manager 在启动时比对自身 SVN 与固件 SVN，低版本拒绝运行（"If the Boot Manager SVN is lower than the SVN stored in the firmware, the Boot Manager will refuse to run."）。

持久化判断依据：bootkit 的持续驻留依赖能被固件信任的 ESP 内 EFI 应用与旧签名 Boot Manager；撤销 PCA 2011 并提升 SVN 后，旧 `bootmgfw.efi` 与外部启动介质上的旧 Boot Manager 同时失去信任。KB5025885 明确警告："After the mitigation for this issue is enabled on a device, meaning the mitigations have been applied, it cannot be reverted if you continue to use Secure Boot on that device. Even reformatting of the disk will not remove the revocations if they have already been applied."

对象仓库 [microsoft/secureboot_objects/PostSignedObjects/Readme.md](上游原文/microsoft-secureboot_objects/PostSignedObjects/Readme.md) 印证撤销内容："The DBX2024 folder contains the Microsoft Windows Production PCA 2011 and SVN value to revoke all Windows boot managers signed with the Microsoft Windows Production PCA 2011."；并给出强制警示："**`DO NOT`** apply the DBX2024 update or DBXUpdateSVN.bin to a device without DB update through manual update, using set-securebootuefi, as the system will not boot."

### 3. 已知固件兼容边界与恢复

[KB5025885](上游原文/文档/KB5025885.html) "Known Issues" 列出：HP Sure Start 设备需先升级固件；Arm64/Qualcomm 设备曾因固件问题被阻断（部分机型可用 `SkipDeviceCheck=1` 开关，属厂商协调项）；Apple T2 的 Mac 仅在 macOS 更新中修改 UEFI 变量，Boot Camp 用户会看到事件 1795；VMware x86 虚拟机启用缓解后无法启动；Windows Server 2012/2012 R2 的 TPM 2.0 系统在 2026-04-08 前存在度量兼容问题；Symantec Endpoint Encryption 阻断部署；2026 年 4 月及之后启用 PCA 2011 撤销会写入 SVN 5.0，使旧外部启动介质失效。

恢复路径按原文 "Recovery procedure"：关闭 Secure Boot → 将 Secure Boot 密钥重置为出厂默认（"Reset" 而非 "Clear"）→ 从系统盘进入 Windows 后以 `mountvol s: /s`、`bcdboot` 重建 ESP 启动文件 → 必要时重装 → **重新启用 Secure Boot**。原文提示恢复过程中设备处于易受 bootkit 感染状态，且 KB 说明 "Mitigations in this article are preventive and not corrective"，已失陷设备需按应急响应流程处理。

### 4. 更新控制开关与案例复现边界

KB5025885 "Mitigation deployment guidelines" 将各项缓解映射为 `HKLM\SYSTEM\CurrentControlSet\Control\Secureboot` 下的 `AvailableUpdates` 位掩码与计划任务 `\Microsoft\Windows\PI\Secure-Boot-Update`：

| 控制项 | `AvailableUpdates` 值 | 原文语义 |
| --- | --- | --- |
| 部署 2023 CA 到 DB | `0x5944` | 添加 `Windows UEFI CA 2023` 并更新到 2023 签名 Boot Manager |
| 撤销 PCA 2011 到 DBX | `0x80` | 加入 `Microsoft Windows Production PCA 2011` 到禁用列表 |
| 写入固件 SVN | `0x200` | 阻止回滚到低 SVN 的旧 Boot Manager |

验证语句为只读核对：`[System.Text.Encoding]::ASCII.GetString((Get-SecureBootUEFI db).bytes) -match 'Windows UEFI CA 2023'`、同法检查 `dbx` 中的 `'Microsoft Windows Production PCA 2011'`，以及 `(Get-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\SecureBoot\Servicing").UEFICA2023Status` 返回 `Updated`。

案例复现边界（不含真实样本）：仅在自备隔离测试机或固件副本上做只读结构核对与官方更新流程演练；不得将 KB 中 `bcdboot`/`mountvol` 等恢复命令用于第三方设备，不得收集或运行 BlackLotus 样本、恶意 EFI 二进制或泄露的签名 Boot Manager。若需评估检测规则，用自建测试签名与文档网段/本地镜像构造合成事件，标注为合成数据。

## 检测观测与核对清单

事件来源见 [KB5016061 原文](上游原文/文档/KB5016061.html)：`System` 日志、事件源 `TPM-WMI`，事件字段含 `Event ID`、`Level`、`Event message text`，部分事件带 `Event Data BootMgr`（易受撤销影响的启动文件路径）。

| 信号 | 日志/事件字段 | 判定与误报边界 |
| --- | --- | --- |
| DB 更新成功 | `System` / `TPM-WMI` / 1036（"Secure Boot Db update applied successfully"） | 表示已信任 PCA2023；单独出现不代表旧 Boot Manager 已替换 |
| 新 Boot Manager 应用 | `System` / `TPM-WMI` / 1799 | 需结合 `UEFICA2023Status=Updated` 核对，避免把 DLL/版本误判为已签名 |
| DBX 撤销 PCA 2011 | `System` / `TPM-WMI` / 1037 | 成功后旧 PCA2011 签名介质不可启动；旧恢复盘/PXE 失败属预期副作用，非入侵 |
| DBX SVN 更新 | `System` / `TPM-WMI` / 1042 | 阻止回滚旧 Boot Manager；旧外部介质失效属预期 |
| 检测到被撤销启动加载器 | `System` / `TPM-WMI` / 1033，`Event Data BootMgr` | 可能为未更新的合法第三方/旧恢复加载器，也可能是持久化残留；需核对文件路径与签名 |
| BitLocker 冲突导致更新未应用 | `System` / `TPM-WMI` / 1032，`<event type>` 含 `DB`/`DBX`/`DBX SVN`/`Revoke UEFI CA 2011 (DBX)` | 属配置不兼容，按 KB5016061 暂停保护 2 个重启周期后恢复，不能当作攻击命中 |

核对清单：

- 核对 ESP 中 `EFI\Microsoft\Boot\bootmgfw.efi` 的签名证书与 `Get-SecureBootUEFI db`/`dbx` 内容，只在授权的自有/测试设备执行只读采集。
- 启用撤销前备份 BitLocker 恢复密钥并准备更新后的恢复介质；在每类设备中各先试点一台，确认固件可写 DB/DBX。
- 复现边界：仅允许在隔离靶场或自备固件副本上做只读结构解析与更新流程演练；不收录、不运行 BlackLotus 真实样本，不针对真实第三方设备执行撤销或引导操作。
- ATT&CK ID：写卡时核对（启动链持久化与防御规避的 technique ID 待按实际观测回填）。

## 来源与许可

- 来源与版本：
  - Microsoft《How to manage the Windows Boot Manager revocations for Secure Boot changes associated with CVE-2023-24932》（KB5025885，原始发布 2023-05-09，页面变更日志至 2026-09-30），原始 URL 见 [上游原文/README.md](上游原文/README.md) 表格；库内 [KB5025885.html](上游原文/文档/KB5025885.html)；取得 2026-12-24；Microsoft 文档使用条款，独立归档，不并入自写 MIT 内容。
  - Microsoft《Secure Boot DB and DBX variable update events》（KB5016061，原始发布 2022-06-15），库内 [KB5016061.html](上游原文/文档/KB5016061.html)；取得 2026-12-24；同上。
  - Microsoft Learn《Secure Boot》（OEM 指引），库内 [OEM-SecureBoot.html](上游原文/文档/OEM-SecureBoot.html)；取得 2026-12-24；同上。
  - `microsoft/secureboot_objects`，https://github.com/microsoft/secureboot_objects，提交 `81b51ff1a4bcbba9f61464df6c2d9413b86f687d`（无 tag）；BSD-2-Clause-Patent，见 [License.txt](上游原文/microsoft-secureboot_objects/License.txt)；独立归档，不并入自写 MIT 内容。
  - NVD CVE-2022-21894 标题：`https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=CVE-2022-21894`（仅核对标题与发布日期，未归档）。
- 适用条件：本文仅作离线知识核对与授权测试环境操作边界说明；不同 OEM 固件、Secure Boot 自定义密钥与虚拟化平台存在兼容差异，生产变更须以厂商与 Microsoft 最新公告为准。
- 证据状态：`文档核对`。本文件自写部分采用 MIT 许可。
