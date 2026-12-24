# 上游原文说明：UEFI Capsule/fwupd 与 Android A/B OTA 更新

本目录归档 `UEFI-capsule与fwupd.md`（R-DEEP-065）与 `AB分区与OTA签名.md`（R-DEEP-066）共同引用的上游源码，取得与归档日期均为 **2026-12-24**。文件通过 `git show <commit>:<path>` 读取 Git blob 原样保存（未经 Windows CRLF 转换），校验和见 [SHA256SUMS.txt](SHA256SUMS.txt)（`SHA256SUMS.txt` 与本文 `README.md` 自身不列入清单）。非 MIT 许可部分均为**独立归档，不并入自写 MIT 内容**。

## 来源 1：fwupd 2.1.9（需求标签 fwupd 2.x）

- 仓库：<https://github.com/fwupd/fwupd>
- 固定标签/提交：`2.1.9` / `27be80ac78856aeb297d7ce7b0c6eead6682d6ec`（`git clone --branch 2.1.9 --depth 1`）
- 许可：LGPL-2.1-or-later，原文见 [fwupd/COPYING](fwupd/COPYING)；**独立归档，不并入自写 MIT 内容**。
- 文件说明：`fu-util.c` 与 `fu-engine.c` 体积较大但均小于 5 MB，仅按原文件整体归档未裁剪。注意 `src/meson.build` 中 `fwupdmgr` 可执行文件由 `src/fu-util.c` 编译，`fwupdtool` 才由 `src/fu-tool.c` 编译（上游固定提交链接：<https://github.com/fwupd/fwupd/blob/27be80ac78856aeb297d7ce7b0c6eead6682d6ec/src/meson.build>）。

| 文件 | 内容 |
| --- | --- |
| [fwupd/COPYING](fwupd/COPYING) | LGPL-2.1 许可证原文 |
| [fwupd/plugins/uefi-capsule/fu-uefi-capsule-plugin.c](fwupd/plugins/uefi-capsule/fu-uefi-capsule-plugin.c) | `fwupd-efi` 输出解析与 SBOM/fallback 回退、`fu_uefi_capsule_plugin_probe` 与 Linux/FreeBSD 后端挂接 |
| [fwupd/plugins/uefi-capsule/fu-uefi-capsule-device.c](fwupd/plugins/uefi-capsule/fu-uefi-capsule-device.c) | `FwVersion`、`FwVersionLowest`、`LastAttemptVersion` 属性，FMP capsule GUID `6dcbd5ed-e82d-4c44-bda1-7194199ad92a`、ESRT GUID 匹配与 capsule header 组装 |
| [fwupd/plugins/uefi-capsule/fu-uefi-capsule-backend-linux.c](fwupd/plugins/uefi-capsule/fu-uefi-capsule-backend-linux.c) | Linux 侧 `/dev/efi` capsule 更新后端与 ESRT 固件刷新接口调用 |
| [fwupd/src/fu-util.c](fwupd/src/fu-util.c) | `fwupdmgr` 子命令注册与实现：`get-devices`（`fu_util_get_devices`）、`get-updates`（`fu_util_get_updates` 先调 `fu_util_perhaps_refresh_remotes`）、`verify`（`fu_util_verify` 调 `fwupd_client_verify` 走 D-Bus）与 `verify-update`（写本地校验基线） |
| [fwupd/src/fu-engine.c](fwupd/src/fu-engine.c) | JCat 签名验证（`jcat` 上下文、`FU_JCAT_VERIFY_FLAG_REQUIRE_CHECKSUM` 等 flags、元数据签名 `metadata signature ...` 与 `/etc/pki/fwupd-metadata` 信任链） |
| [fwupd/docs/only-trusted.md](fwupd/docs/only-trusted.md) | LVFS 与 per-system 信任模型说明：LVFS 对包内 `firmware.bin` 与 `firmware.metainfo.xml` 签发 JCat（PKCS#7 分离签名与 SHA-256/SHA-512 校验值） |

## 来源 2：EDK2（UEFI 参考固件栈）

- 仓库：<https://github.com/tianocore/edk2>
- 固定提交：`5e47ab63d5dc9ac02177a1b5821e7f931e3fb914`（`master`，`git clone --depth 1 --filter=blob:none --sparse` 后 sparse checkout 选定目录）
- 许可：BSD-2-Clause-Patent，原文见 [edk2/License.txt](edk2/License.txt)；独立归档，不并入自写 MIT 内容。
- 版本边界：上游 EDK2 `master` 该提交中**不存在**名为 `FwUpdateDxe` 的驱动目录（通过 `git ls-tree -r --name-only HEAD` 核对，`FwUpdateDxe` 为部分厂商/派生固件树中的驱动命名）；上游标准 capsule 链路对应 `CapsuleApp`、`CapsuleRuntimeDxe`、`DxeCapsuleLibFmp` 与 `EsrtDxe`/`EsrtFmpDxe`。

| 文件 | 内容 |
| --- | --- |
| [edk2/License.txt](edk2/License.txt) | BSD-2-Clause-Patent 许可证原文 |
| [edk2/MdeModulePkg/Application/CapsuleApp/CapsuleApp.c](edk2/MdeModulePkg/Application/CapsuleApp/CapsuleApp.c) | `CapsuleApp` 主入口、`CapsuleImageSize`/`HeaderSize` 头部尺寸检查（256–260 行附近）与 `gRT->UpdateCapsule` 运行时服务调用（1004、1029 行附近） |
| [edk2/MdeModulePkg/Application/CapsuleApp/AppSupport.c](edk2/MdeModulePkg/Application/CapsuleApp/AppSupport.c) | `CapsuleApp` 命令行参数解析与 `-N`（no-reset）等选项对 capsule flags 的处理 |
| [edk2/MdeModulePkg/Library/DxeCapsuleLibFmp/DxeCapsuleLib.c](edk2/MdeModulePkg/Library/DxeCapsuleLibFmp/DxeCapsuleLib.c) | `SupportCapsuleImage`/`ProcessCapsuleImage`/`IsValidCapsuleHeader`/`ValidateFmpCapsule` 对不可信输入的校验与 FMP capsule 分发 |
| [edk2/MdeModulePkg/Library/DxeCapsuleLibFmp/DxeCapsuleProcessLib.c](edk2/MdeModulePkg/Library/DxeCapsuleLibFmp/DxeCapsuleProcessLib.c) | DXE 阶段 capsule 处理入口与外部输入校验边界注释（文件头第 6 行注释明确外部输入必须严格验证） |
| [edk2/MdeModulePkg/Universal/EsrtDxe/EsrtImpl.c](edk2/MdeModulePkg/Universal/EsrtDxe/EsrtImpl.c) | `GetEsrtEntry` 等 ESRT 条目构造：依据 FMP descriptor 填充 `FirmwareClass`、`FirmwareType`、`FwVersion`、`FwVersionLowest` |
| [edk2/MdeModulePkg/Universal/EsrtDxe/EsrtDxe.c](edk2/MdeModulePkg/Universal/EsrtDxe/EsrtDxe.c) | ESRT 构建与通过 `gBS->InstallConfigurationTable` 挂接 `gEfiSystemResourceTableGuid` 系统资源表 |

## 来源 3：AOSP system/update_engine

- 仓库：<https://android.googlesource.com/platform/system/update_engine>
- 固定提交：`dc84c2552b2d4cf00d2a843cb1c091d99d0499f1`（`main`，`git clone --depth 1`）
- 许可：Apache-2.0。上游根目录使用 `NOTICE` 与空文件标记 `MODULE_LICENSE_APACHE2`（0 字节标记文件未复制），源码头均为 Apache-2.0；[update_engine/NOTICE](update_engine/NOTICE) 为上游 `NOTICE` 原样复制，`[update_engine/LICENSE](update_engine/LICENSE)` 为从同组织 AOSP `NOTICE` 中提取的标准 Apache-2.0 许可证正文（仅去除起始缩进，条款未改动），用于离线单文件阅读。

| 文件 | 内容 |
| --- | --- |
| [update_engine/update_metadata.proto](update_engine/update_metadata.proto) | `CrAU` delta_update_file 二进制布局、`metadata_signature_message` 与 `payload_signatures_message` 位置、`minor_version`（0=全量、非 0=delta）、`max_timestamp`（防降级时间戳）与 `InstallOperation` 类型 |
| [update_engine/payload_consumer/payload_metadata.cc](update_engine/payload_consumer/payload_metadata.cc) | `CrAU` 头部大小与 32 位大端 `metadata_signature_size` 解析、整数溢出检查与 `PayloadMetadata::ValidateMetadataSignature`（Base64/Omaha 或内嵌 `Signatures` protobuf、SHA-256 摘要、`VerifyRawSignature` 调用） |
| [update_engine/payload_consumer/payload_verifier.cc](update_engine/payload_consumer/payload_verifier.cc) | `kSHA256DigestInfoPrefix` ASN.1 前缀、`PayloadVerifier::VerifySignature`（遍历 `Signatures` 多个签名）与 `VerifyRawSignature`（RSA `EVP_PKEY_RSA` 路径等） |
| [update_engine/payload_consumer/delta_performer.cc](update_engine/payload_consumer/delta_performer.cc) | 流式 delta 处理中的强制/可选元数据签名验证分支、`kDownloadMetadataSignatureVerificationError`、`ExtractSignatureMessage` 与 payload 签名偏移一致性检查 |
| [update_engine/common/boot_control_interface.h](update_engine/common/boot_control_interface.h) | `BootControlInterface` 抽象：`GetCurrentSlot`、`SetActiveBootSlot`、`MarkBootSuccessful`、`GetSlotAsUnbootable` 等槽位控制契约 |
| [update_engine/aosp/update_attempter_android.cc](update_engine/aosp/update_attempter_android.cc) | Android 更新状态机：更新完成切换活动槽（`SetActiveBootSlot`）、`MarkBootSuccessfulAsync`、`UpdateBootFlagsAction` 与回滚不可行错误码路径 |
| [update_engine/NOTICE](update_engine/NOTICE) | 上游 Apache-2.0 `NOTICE` 文件（原样保存） |

## 来源 4：AOSP hardware/interfaces（bootctrl HAL 与槽元数据）

- 仓库：<https://android.googlesource.com/platform/hardware/interfaces>
- 固定提交：`1a56e38edc2f2f6189ef405ee1edce554e15cbc0`（`main`，`git clone --depth 1 --filter=blob:none --sparse` 后 sparse checkout `boot`）
- 许可：Apache-2.0；源文件头为 Apache-2.0，上游 `boot/` 目录无根 `LICENSE`，[boot_control_hal/LICENSE](boot_control_hal/LICENSE) 为同来源 `NOTICE` 中提取的标准 Apache-2.0 正文。

| 文件 | 内容 |
| --- | --- |
| [boot_control_hal/boot/1.1/default/boot_control/include/private/boot_control_definition.h](boot_control_hal/boot/1.1/default/boot_control/include/private/boot_control_definition.h) | `/misc` 中 4096 字节 `bootloader_message_ab` 与 `bootloader_control`：`BOOT_CTRL_MAGIC 0x42414342`、槽位 `priority:4`、`tries_remaining:3`、`successful_boot:1`、`verity_corrupted:1` 位域 |
| [boot_control_hal/boot/1.1/default/boot_control/libboot_control.cpp](boot_control_hal/boot/1.1/default/boot_control/libboot_control.cpp) | `GetCurrentSlot`、`SetActiveBootSlot`、`MarkBootSuccessful`、`GetActiveBootSlot`、`SetSlotAsUnbootable`、`GetSuffix` 的元数据读写实现 |
| [boot_control_hal/boot/aidl/android/hardware/boot/IBootControl.aidl](boot_control_hal/boot/aidl/android/hardware/boot/IBootControl.aidl) | AIDL `IBootControl` 接口定义（槽位切换、标记启动成功、快照合并状态接口） |

## 来源 5：AOSP platform/build（releasetools OTA 签名与校验）

- 仓库：<https://android.googlesource.com/platform/build>
- 固定提交：`045a3d6a3e359633a14853a5a5e1e4f2a11cbdae`（`main`，`git clone --filter=blob:none --no-checkout --depth 1` 后 sparse checkout `tools/releasetools`）
- 许可：Apache-2.0（`check_ota_package_signature.py` 源码头），[ota_signing/LICENSE](ota_signing/LICENSE) 为标准 Apache-2.0 许可证正文。

| 文件 | 内容 |
| --- | --- |
| [ota_signing/tools/releasetools/check_ota_package_signature.py](ota_signing/tools/releasetools/check_ota_package_signature.py) | `VerifyPackage` 全文件 ZIP 签名验证（尾部 6 字节 `0xff 0xff` footer、SHA-1/SHA-256 证书判断、`openssl asn1parse`/`openssl rsautl -verify` 摘要比对）与 `VerifyAbOtaPayload` 调用 `delta_generator --in_file=<payload> --public_key=<pubkey.pem>` 校验 payload 与元数据签名 |
| [ota_signing/tools/releasetools/payload_signer.py](ota_signing/tools/releasetools/payload_signer.py) | `PayloadSigner` 调用 `openssl pkcs8` 处理签名私钥与 payload 签名、payload properties 生成流程 |
