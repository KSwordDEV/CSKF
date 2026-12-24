# UEFI Capsule 更新、ESRT 与 fwupd/LVFS 签名验证（R-DEEP-065）

- 范围：拆解 UEFI 2.10 Capsule Update 的头部布局与标志位、EDK2 `CapsuleApp`/`DxeCapsuleLib`/`CapsuleRuntimeDxe` 与 `FwUpdateDxe` 命名核对、ESRT 表与 `FwVersionLowest` 反回滚下限，以及 fwupd 2.x（固定 `2.1.9`）+ LVFS 的 CAB/JCat 元数据签名、信任锚目录和只读核对命令卡。深化 [签名与更新.md](../命令卡/固件命令卡/签名与更新.md)（R-HW-13）。
- 证据状态：`静态摘录`（源码、配置与官方文档均逐文件核对；`fwupdmgr` 命令卡依据源码标注为 `静态摘录` 与 `文档核对`，未在真机执行刷写；UEFI 2.10 规范条款编号按规范公开定义引用）。
- 安全边界：Capsule 更新与 `fwupdmgr update`/`fwupdtool` 会真实改写固件 SPI/NVRAM，本文只给出只读核对命令与离线代码阅读；绝不在生产或第三方设备测试错误签名的 capsule 或清 NVRAM。

## 1. `FwUpdateDxe` 命名核对与两条实际链路

- 需求常提到 `FwUpdateDxe`。在归档的 EDK2 `master` 固定提交 `5e47ab63d5dc9ac02177a1b5821e7f931e3fb914` 中，用 `git ls-tree -r --name-only HEAD` 核对**没有名为 `FwUpdateDxe` 的目录**。该名称常见于部分厂商/派生固件树的驱动命名；排查具体机器时，应先搜固件卷的 GUID/模块名，再确认它映射到上游哪条路径，不能默认源码树里必有同名目录。
- 上游 EDK2 标准路径分两类：
  1. **DXE 阶段立即处理**（无 `CAPSULE_FLAGS_PERSIST_ACROSS_RESET`）：`CapsuleApp` 调 `gRT->UpdateCapsule` → DXE Core 执行 `ProcessCapsuleImage` → `DxeCapsuleLib`（`DxeCapsuleLibFmp` 库）`ValidateFmpCapsule` → `Fmp->SetImage`。
  2. **跨重启持久化处理**（带 `CAPSULE_FLAGS_PERSIST_ACROSS_RESET`）：capsule 暂存（Linux fwupd 把 `.cap` 放到 ESP 并写 EFI 变量），重启进入 DXE 阶段从 `HOB` 取出 capsule，经 `DxeCapsuleProcessLib` 校验后调 `Fmp->SetImage`，结果写入 ESRT/上次尝试状态字段。

## 2. 机制与材料拆解

### 2.1 Capsule Header 与三个 Flag（UEFI 2.10）

- UEFI 2.10 规范的 `EFI_CAPSULE_HEADER` 含 16 字节 `CapsuleGuid`、`UINT32 HeaderSize`、`UINT32 Flags`、`UINT32 CapsuleImageSize`（共 24 字节）；FMP 负载 Capsule GUID 为 `6dcbd5ed-e82d-4c44-bda1-7194199ad92a`，在 fwupd 源码 [fu-uefi-capsule-device.c](上游原文/fwupd/plugins/uefi-capsule/fu-uefi-capsule-device.c) 第 36 行定义为 `FU_EFI_FMP_CAPSULE_GUID`。
- 三个关键标志在 EDK2 `MdePkg/Include/Uefi/UefiSpec.h` 第 1726–1728 行定义（固定提交链接：<https://github.com/tianocore/edk2/blob/5e47ab63d5dc9ac02177a1b5821e7f931e3fb914/MdePkg/Include/Uefi/UefiSpec.h#L1726-L1728>）：
  - `CAPSULE_FLAGS_PERSIST_ACROSS_RESET = 0x00010000`：跨重启保留，重启后由 DXE 处理。
  - `CAPSULE_FLAGS_POPULATE_SYSTEM_TABLE = 0x00020000`：用于配置表填充（如 ESRT 注入路径）而非直接 `Fmp->SetImage` 刷固件。
  - `CAPSULE_FLAGS_INITIATE_RESET = 0x00040000`：配合前项请求立即触发系统复位。
- 标志组合决定复位行为，见 [CapsuleApp.c](上游原文/edk2/MdeModulePkg/Application/CapsuleApp/CapsuleApp.c) 第 1001–1033 行：带 `PERSIST_ACROSS_RESET` 时调 `gRT->UpdateCapsule` 后由 `CapsuleApp` 在非 `-NR`（no-reset）条件下执行 `gRT->ResetSystem`（第 1022 行）；不带持久标志时（第 1029 行）立即调 `gRT->UpdateCapsule`，注释写明 `The service will process the capsule immediately.`。

### 2.2 `CapsuleApp` 用户态校验与不可信输入边界

- `CapsuleApp.c` 与 `DxeCapsuleLib.c` 各自实现 `IsValidCapsuleHeader`。库内 [DxeCapsuleLib.c](上游原文/edk2/MdeModulePkg/Library/DxeCapsuleLibFmp/DxeCapsuleLib.c) 第 168–186 行是最小校验：
  `CapsuleHeader->CapsuleImageSize != CapsuleSize` 直接返回 `FALSE`；`CapsuleHeader->HeaderSize >= CapsuleHeader->CapsuleImageSize` 返回 `FALSE`。
- `CapsuleApp.c` 版本更严：`HeaderSize > CapsuleImageSize` 与 `HeaderSize < sizeof(EFI_CAPSULE_HEADER)` 均拒绝（可在文件内 `IsValidCapsuleHeader` 检索）。
- `DxeCapsuleLib.c` 文件头第 10 行和 `ValidateFmpCapsule` 前（第 156、191 行）反复写 `Caution: This function may receive untrusted input.`，说明固件必须把 capsule 缓冲区视为不可信输入。
- 嵌套与偏移越界防护（`DxeCapsuleLib.c` 第 209–280 行）：
  - 嵌套胶囊递归 `ValidateFmpCapsule((EFI_CAPSULE_HEADER *)((UINTN)CapsuleHeader + CapsuleHeader->HeaderSize), ...)`（第 227 行）。
  - `ItemOffsetList[Index] < FmpCapsuleHeaderSize`（第 274 行）拒绝项偏移指回头部内部。
  - 对 `FmpImageSize` 强制要求等于 `FmpImageHeaderSize + UpdateImageSize + UpdateVendorCodeSize`（第 310 行附近，严格防长度字段相加回绕或截断）。
- 处理入口分流：`ProcessCapsuleImage` 先判 `CAPSULE_FLAGS_POPULATE_SYSTEM_TABLE`（`DxeCapsuleProcessLib.c` 中 `gBS->InstallConfigurationTable` 分支），FMP 更新则进入 `ProcessFmpCapsuleImage`，在第 1014 行 `Status = Fmp->SetImage (...)` 真正下发镜像，并记录 capsule result variable 供重启后查询（`SetImage` 成功**不等于**目标闪存已经启动成功）。

### 2.3 ESRT 与反回滚：`FwVersion` 与 `FwVersionLowest`

- ESRT（EFI System Resource Table）由 DXE 驱动 `EsrtDxe` 生成并通过 `gBS->InstallConfigurationTable` 挂到 `gEfiSystemResourceTableGuid`（[EsrtDxe.c](上游原文/edk2/MdeModulePkg/Universal/EsrtDxe/EsrtDxe.c)）。fwupd 在 Linux 下通过 `/sys/firmware/efi/esrt/entries` 读取，不直接读物理内存。
- [EsrtImpl.c](上游原文/edk2/MdeModulePkg/Universal/EsrtDxe/EsrtImpl.c) `GetEsrtEntry`（第 23 行起）第 440–457 行：
  - `EsrtEntry->FwVersion = FmpImageInfo->Version;`（当前固件版本，来自 FMP descriptor）；
  - `FmpImageInfo->LowestSupportedImageVersion` 属性读取成功时写入 `EsrtEntry->LowestSupportedFwVersion`，失败时为 `0`（第 448 行）；`0` 不代表「允许任意降级」，只代表平台未提供非零下限。
- fwupd 侧属性落地（[fu-uefi-capsule-backend-linux.c](上游原文/fwupd/plugins/uefi-capsule/fu-uefi-capsule-backend-linux.c) 第 43–73 行）：
  - 逐个从 sysfs 读 `fw_class`、`capsule_flags`、`fw_type`、`fw_version`、`last_attempt_status`、`last_attempt_version`、`lowest_supported_fw_version` 构造设备对象；
  - 第 115–134 行 `fu_uefi_capsule_backend_linux_check_efivarfs` 检查 `efivarfs` 挂载与只读状态：若只读且设备不支持 CoD（Capsule-on-Disk 以外的回退类型）则报错，否则置 `use_rt_set_variable = FALSE`。
  - [fu-uefi-capsule-device.c](上游原文/fwupd/plugins/uefi-capsule/fu-uefi-capsule-device.c) 第 595–599 行仅当 `fw_version_lowest != 0` 才 `fu_device_set_version_lowest_raw`；因此 `fwupdmgr get-devices` 中显示的 `Minimum Version`（版本下限）与 ESRT `lowest_supported_fw_version` 对应，它是平台声明的最低可接受版本，而不是硬件熔丝计数器。

### 2.4 fwupd 2.x 刷写落点（为什么不是简单在 Linux 调 `UpdateCapsule`）

- Linux 用户态固件更新不会跨平台直接执行 UEFI Boot Service/Runtime 指针；fwupd 2.x 在 Linux 将 capsule 放入 ESP（EFI 系统分区），由 `fu_uefi_capsule_device_write_update_info`（第 448–493 行）把 EFI Device Path、flags、hardware instance、状态 `FU_UEFI_UPDATE_INFO_STATUS_ATTEMPT_UPDATE` 打包，用 `fu_efivars_set_data` 写入 GUID 为 `FU_EFIVARS_GUID_FWUPDATE` 的 EFI 变量，变量名由第 258–264 行 `g_strdup_printf("fwupd-%s-%" G_GUINT64_FORMAT, priv->fw_class, priv->fmp_hardware_instance)` 生成。
- 写变量属性为 `NON_VOLATILE | BOOTSERVICE_ACCESS | RUNTIME_ACCESS`（第 483–485 行）。重启后由预启动阶段读取该 EFI 变量找到 ESP 上的 capsule 并处理；升级成败事后通过 `last_attempt_status` / `LastAttemptVersion` 反映到 `fwupdmgr get-devices`。
- 误报边界：看到 `/sys/firmware/efi/efivars` 下有 `fwupd-*` 变量或 ESP 下有 `.cap` 文件，可能是**正常排队待刷或上次刷写残留**，不等于正在被攻击；需结合状态字段与更新时间判断。

### 2.5 LVFS、CAB 与 JCat 元数据签名

- LVFS 分发容器是 CAB（cabinet archive），包含 `firmware.bin`（或压缩固件成员）和 `firmware.metainfo.xml`（硬件 GUID/固件 GUID 匹配、版本、校验值、依赖与 release 约束），另附 `.jcat` 文件。
- 库内官方设计说明 [only-trusted.md](上游原文/fwupd/docs/only-trusted.md) 第 11–15 行原文：
  `the LVFS signs the firmware and metadata XML contained in the archive and adds it to a .jcat file ... The original firmware is never modified, which is why the Jcat file exists as both a detached checksum (SHA-256 and SHA-512) and a detached signature. The LVFS uses several PKCS#7 signatures in the Jcat file.`
- JCat 结构（同文档第 31–49 行）：JCat 是 **gzip 压缩的 JSON** catalog，内部三类对象：`FwupdJcatBlob`（PKCS#7 分离签名或 SHA-256/512 校验值）、`FwupdJcatItem`（固件包内固定两个 ID：`firmware.bin` 与 `firmware.metainfo.xml`）、`FwupdJcatFile`（容器）。因此单独检查外层 `.cab` 的 `sha256sum` 毫无意义—— authenticity 来自对 JCat PKCS#7 证书链的验证，以及 JCat 内记录的哈希与文件实际摘要一致。
- **两类密钥的信任职责分离**（`only-trusted.md` 第 17–22 行）：
  - `/etc/pki/fwupd`：per-system trust（固件包签名信任锚，验证「固件包从可信来源来」）。
  - `/etc/pki/fwupd-metadata`：元数据（`firmware.metainfo.xml` / 远程 metadata XML）签名信任锚。上游解释逻辑是「设备端 payload 自身签名通常已由硬件/驱动验证，fwupd 这里验证的是来源是否可信」。
  - 局限（上游第 24–27 行明确承认）：这些目录的证书**不能按设备 DMI vendor 细粒度隔离**（无法做到「证书 A 只准给 Dell 设备用」），也不支持自动 key rotation/revocation 绑定。若攻击者取得任一写入 `/etc/pki/fwupd*` 的 root 能力或替换本机信任锚，包签名校验对其失效。
- 代码中的信任锚加载与算法策略见 [fu-engine.c](上游原文/fwupd/src/fu-engine.c) 第 8960–8980 行：`fu_jcat_context_add_public_keys(self->jcat_context, pkidir_md)` 加载 `pki/fwupd-metadata`（同文件 `FU_PATH_KIND_SYSCONFDIR, "pki", "fwupd"` 对应固件信任锚）。
- 元数据校验 flags 与 `DISABLE_TIME_CHECKS` 误读（`fu-engine.c` 第 4862–4880 行附近 `fu_engine_get_system_jcat_result`）：
  `jcat_flags = FU_JCAT_VERIFY_FLAG_DISABLE_TIME_CHECKS | FU_JCAT_VERIFY_FLAG_REQUIRE_CHECKSUM | FU_JCAT_VERIFY_FLAG_REQUIRE_SIGNATURE`；若配置 `OnlyTrustPostQuantumSignatures`（默认 `false`，见 `fu_config_set_default`）开启则追加 `FU_JCAT_VERIFY_FLAG_ONLY_PQ`。
  - `REQUIRE_CHECKSUM | REQUIRE_SIGNATURE`：必须有匹配摘要和有效签名。
  - `DISABLE_TIME_CHECKS`：跳过证书有效期/签名时间点的时钟窗口检查，是**有意**避免 BIOS 实时钟未校准或机器长期关机导致元数据被误拒，**不代表放弃防重放**。
  - 防重放由 signing timestamp 单调递增承担：第 4898–4933 行 `fu_engine_validate_result_timestamp` 检查新签名时间戳非 0；`delta == 0` 报 `"signing timestamp was not newer"` 并返回 `FALSE`，`delta < 0` 报 `"new signing timestamp was ... seconds older"`。这是「签名者时间戳防回滚」，不同于 BIOS ESRT `FwVersionLowest` 的版本下限，也不同于 TPM/AVB 回滚计数器。

## 3. `fwupdmgr` 只读核对命令卡（源码核正版）

- 源码入口核对：fwupd `2.1.9` 的 `src/meson.build` 第 115–116 行以 `sources: ['fu-util.c', client_src]` 构建 **`fwupdmgr`**，第 178–182 行以 `fu-tool.c` 构建 **`fwupdtool`**。两个工具名字相近但权限模型与本地写盘行为不同，下面命令均针对 `fwupdmgr`。
- 卡头（一行）：
- 服务：UEFI Capsule 与 fwupd 设备/更新/校验状态核对 ｜ 端口：不适用（D-Bus `org.freedesktop.fwupd` 本地总线；`get-updates` 元数据过旧时会触发远端刷新联网） ｜ 动作：列出设备与 ESRT 属性、查询可更新版本、按本地元数据核对固件校验值 ｜ 工具：`fwupdmgr`、`cat`、`grep` ｜ 适用系统与版本：Linux x86-64/aarch64，fwupd 2.x（源码核对 2.1.9，tag commit `27be80ac78856aeb297d7ce7b0c6eead6682d6ec`） ｜ 前提：已挂载 `efivarfs` 且 `fwupd.service` 运行；`verify` 需 polkit `org.freedesktop.fwupd.verify` 授权 ｜ 占位符：`<DEVICE_ID>`、`<JSON_OUT>` ｜ 证据状态：静态摘录
`fwupdmgr get-devices --json > <JSON_OUT>`
条件：需要离线解析 ESRT/FMP 设备版本、GUID、下限版本与 `LastAttemptVersion` 时使用；`--json` 选项在 `fu-util.c` 第 5576 行注册，第 580 行起 `fu_util_get_devices` 调用 `fwupd_client_get_devices` 后按 `self->as_json` 输出 JSON。
作用：只读枚举设备与版本属性（对应 `fu-uefi-capsule-backend-linux.c` 读 `/sys/firmware/efi/esrt/entries`）；不写 ESP、不写 EFI 变量、不刷固件。部分非 UEFI 设备无 `Minimum Version` 字段属于正常表现。
`fwupdmgr get-devices`
条件：人工快速核对 `System Firmware`/`UEFI Device Firmware` 条目的 `Version`、`Minimum Version`、`Last Attempt Version`、`Last Attempt Status` 时使用。
作用：打印人类可读设备树；`Version` 对应 ESRT `fw_version`（`FwVersion`），`Minimum Version` 对应 `lowest_supported_fw_version`（`FwVersionLowest`，为 0 时可能不显示）。版本显示格式受 quirk/metainfo 的 `version-format` 影响，比较版本时不要直接按字符串字典序手算。
`fwupdmgr get-updates --json`
条件：查询当前设备可获得的更新候选及其元数据签名状态，可接受元数据缓存可能被刷新时使用；离线严格断网环境应先确认 remote 状态或使用断网环境隔离测试。
作用：**对固件闪存只读**，但对磁盘/网络**非严格只读**——`fu-util.c:2758` `fu_util_get_updates` 第 2766–2768 行注释 `/* are the remotes very old */` 后先调用 `fu_util_perhaps_refresh_remotes(self, error)`，远端元数据过旧时会触发 refresh（联网下载并写本地元数据缓存），随后才列设备与可升级项。输出包含 `Checksum` 与 release 信息；若 JCat 签名校验失败该 remote 会被拒绝并产生日志。
`fwupdmgr verify`
条件：目标设备带 `CAN_VERIFY` 标志（UEFI capsule 设备常有），本地已缓存该设备的已签名 release 元数据，且当前会话满足 polkit `org.freedesktop.fwupd.verify` 授权时使用；`fu-util.c:5699` 注册子命令，`fu_util_verify`（第 2626–2647 行）强制 `filter_device_include |= FWUPD_DEVICE_FLAG_CAN_VERIFY` 后调 `fwupd_client_verify`（第 2635 行）。
作用：服务端 `fu_engine_verify`（`fu-engine.c:1759` 起）在设备支持 `CAN_VERIFY_IMAGE` 时先跑插件 `fu_plugin_runner_verify` 更新内存中的固件哈希，再查本地/系统元数据 release 的 checksum 比对；成功打印 `Successfully verified device checksums` 返回 `0`。**不写固件，也不写 verify XML 文件**；它比对的是 fwupd 元数据声明的校验值，不是 UEFI Secure Boot 的 Authenticode 签名验证。
`cat /sys/firmware/efi/esrt/entries/*/fw_class /sys/firmware/efi/esrt/entries/*/fw_version /sys/firmware/efi/esrt/entries/*/lowest_supported_fw_version 2>/dev/null`
条件：需要绕过 fwupd 守护进程交叉核对内核暴露的原始 ESRT 属性、确认 `fwupdmgr` 显示的版本与内核 ESRT 是否一致时使用（通配符建议先用 `ls` 确认具体目录再精确读取）。
作用：直接读内核 ESRT sysfs 只读属性文件，不经过 D-Bus；若目录为空说明固件未发布 ESRT 或内核未暴露（如部分非 UEFI 引导/精简内核配置），不能据此断定固件不存在或已损坏。
- **易混淆反例（不要混进只读基线）**：
  - `fwupdmgr verify-update`（`fu-util.c:5761` 注册）对应 `verify-update` D-Bus 方法，polkit 动作 `org.freedesktop.fwupd.verify-update`（`policy/org.freedesktop.fwupd.policy.in` 第 199–208 行，默认 `allow_active=auth_admin_keep`）描述为 `"Update the stored device verification information"`——它会把当前设备哈希**更新为新的本地校验基线**（`fwupdtool verify-update` 对应 `fu_engine_verify_update` 写 `<localstatedir>/verify/<device_id>.xml`）。若被篡改者先跑 `verify-update`，后续 `verify` 会以篡改后的基线为准，产生「验证通过」假阴性。
  - `fwupdmgr update`、`fwupdmgr downgrade`、`fwupdtool install` 都会实际触发刷写，严禁在核对清单中执行。

## 4. 检测观测与核对清单

| 信号/场景 | 日志或事件字段 | 误报边界与核对动作 | ATT&CK 映射 |
| --- | --- | --- | --- |
| 非授权 capsule 排队或 `fwupd-*` EFI 变量写入 | 变量 GUID（`FU_EFIVARS_GUID_FWUPDATE`）、变量名 `fwupd-<fw_class>-<hw_inst>`、`Last Attempt Status`、`Last Attempt Version`、`auditd` 对 `efivarfs` 写入路径日志、`fwupd` syslog（`Setting EFI variable`、`could not set DP_BUF`） | OEM 正常 `fwupdmgr update` 或厂商升级工具也会产生同样变量；需核对调用进程 cgroup/可执行文件、包哈希是否来自已批准发布单 | 写卡时核对（常关联 T1542.003 Pre-OS Boot: EFI System Partition 或固件相关技术，具体子编号写卡时核对） |
| ESP 上新增 `.cap` 或 UEFI 引导应用 | `auditd` `openat`/`creat` 路径（挂载点 `/boot/efi/EFI/...`）、文件哈希、`fwupdmgr` 操作命令行 | 正常固件升级会暂存 `.cap`；手工拷入非官方 capsule 但未重启不一定会执行 | 写卡时核对 |
| LVFS 元数据/包签名校验失败 | `fwupdmgr` stderr `metadata signature`/`failed to verify`、JCat 错误（`no matching checksum`、证书不被 `/etc/pki/fwupd*` 信任）、`journalctl -u fwupd` | 时钟大幅偏移通常被 `DISABLE_TIME_CHECKS` 容忍，但 `signing timestamp was not newer` 或 `older` 说明元数据回放/本地缓存回滚；离线测试自签包未导入测试公钥也会报签名错 | 写卡时核对（可关联 T1195 Supply Chain Compromise，具体 ID 写卡时核对） |
| `OnlyTrustPostQuantumSignatures` 或信任锚被改 | `/etc/fwupd/fwupd.conf`（或 drop-in）`OnlyTrustPostQuantumSignatures` 值变化、`/etc/pki/fwupd`、`/etc/pki/fwupd-metadata` 目录 `inotify`/`auditd` 写入事件、证书 `openssl pkcs7` 指纹 | 管理员做本地自签测试会合法写入测试证书；必须核对变更工单与证书指纹白名单 | 写卡时核对 |
| `verify` 突然失败而版本号未变 | `fwupdmgr verify` 输出 `failed to verify <name>`、退出码非 0、设备 `Version` 与 `Minimum Version` 对比 | ①固件内存状态动态变化导致非 `CAN_VERIFY_IMAGE` 或易变字节校验差；②有人运行了 `verify-update` 改写基线，需同时查基线文件/更新日志 | 写卡时核对 |
| `FwVersionLowest` 核对与降级阻断 | ESRT `lowest_supported_fw_version` 与候选版本对比、`fwupdmgr get-updates` 是否把候选判为 `DOWNGRADE` | `lowest_supported_fw_version = 0` 或缺项不等于「无硬件防回滚」，只代表 ESRT 未声明下限；AVX/厂商私有 FMP 可能另有内部版本下限 | 不适用（纯防御核对） |

核对顺序建议：先离线核对 `SHA256SUMS` 与包来源 → 查 `/etc/pki/fwupd*` 公钥指纹基线 → `fwupdmgr get-devices --json` 留基线 → `fwupdmgr get-updates --json`（知悉刷新行为）→ 授权下 `fwupdmgr verify` → 比对 ESRT sysfs 原值。

## 5. 来源与许可

- **fwupd 2.1.9**：仓库 <https://github.com/fwupd/fwupd>，tag `2.1.9`，固定 commit `27be80ac78856aeb297d7ce7b0c6eead6682d6ec`，许可 LGPL-2.1-or-later（[COPYING](上游原文/fwupd/COPYING)）。归档文件：`src/fu-util.c`、`src/fu-engine.c`、`plugins/uefi-capsule/{fu-uefi-capsule-plugin.c,fu-uefi-capsule-device.c,fu-uefi-capsule-backend-linux.c}`、`docs/only-trusted.md`（均位于 [上游原文/fwupd/](上游原文/fwupd/)）。独立归档，不并入自写 MIT 内容。`src/meson.build` 与 `policy/org.freedesktop.fwupd.policy.in` 行号引用自同一固定 commit（未单独复制归档，已给出 GitHub 固定链接）。`fwupdmgr` 命令卡证据状态为 `静态摘录`（本机未执行 fwupdmgr 二进制）。
- **EDK2**：仓库 <https://github.com/tianocore/edk2>，固定 commit `5e47ab63d5dc9ac02177a1b5821e7f931e3fb914`，许可 BSD-2-Clause-Patent（[License.txt](上游原文/edk2/License.txt)）。归档 `CapsuleApp.c`、`AppSupport.c`、`DxeCapsuleLib.c`、`DxeCapsuleProcessLib.c`、`EsrtImpl.c`、`EsrtDxe.c`。独立归档，不并入自写 MIT 内容。
- **UEFI Specification 2.10**：`EFI_CAPSULE_HEADER` 字段、`UpdateCapsule` 运行时服务与 Capsule Flags 语义（统一可解析 UEFI Forum 发布版 `UEFI Specification 2.10`（<https://uefi.org/specifications>）相关章节；固定常量值通过上述 EDK2 `UefiSpec.h` 第 1726–1728 行源码核对）。规范 PDF 全文未复制入库（版权与体积考虑），属于 `文档核对`。
- **取得时间**：以上代码、文档与校验值取得/核对日期均为 **2026-12-24**。主文档自写部分采用 MIT；第三方代码与许可证文本均为**独立归档，不并入自写 MIT 内容**。适用条件：用于自有设备固件安全审计、隔离靶场与离线分析；不用于未经授权改写第三方设备固件。
