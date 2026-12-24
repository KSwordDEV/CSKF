# Android 启动信任链：BootROM→ABL→AVB 2.0 与 dm-verity

## 1. 标题与范围

本文对应红队补缺条目 R-DEEP-063，补 RED-HANDOFF「移动端高级」启动链空白：拆解 Android 设备从 SoC BootROM、厂商引导加载程序（常见为 ABL/LK）到 Android Verified Boot 2.0（AVB）的校验链，重点对照 AOSP `external/avb` 的 VBMeta 签名/哈希、链式分区与 footer、回滚索引（rollback index），以及 dm-verity 哈希树与各 `veritymode`/错误处理模式。与 [TrustZone机制.md](../TrustZone与TEE/TrustZone机制.md) 的 BL1/BL2/BL31 安全启动链衔接。

- 上游原件位置与许可：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。文内 `上游原文/AOSP-AVB/` 与 `上游原文/Linux/` 均指本目录归档副本，行号对应原仓库路径。
- 证据状态：**静态摘录**。AOSP `external/avb` 与 Linux dm-verity 源码/文档按固定提交静态读取；未构建 `libavb`/`avbtool`，未生成/刷入任何 vbmeta 或分区镜像，未在 Android 设备或 QEMU 上启动验证。
- 安全边界：仅在自有解锁测试设备、授权实验板或模拟器上练习；不提供绕过 OEM 锁、解锁鉴权、刷写他人类设备或分发签名密钥的步骤。下文的 `<IMAGE>`、`<PUBLIC_KEY_DER>`、`<PARTITION>` 均为占位符，不写真实密钥、真实设备序列号或唯一分区 UUID。

## 2. 机制与材料拆解

### 2.1 BootROM→ABL→AVB 2.0 的信任传递

1. **BootROM**：SoC 内不可修改的固化代码，用芯片内熔丝/硬件根密钥校验下一级引导程序签名并决定启动模式（正常/恢复/解锁状态）。BootROM 与熔丝策略属于 SoC 厂商实现，不在 AOSP `external/avb` 仓库中。
2. **ABL/厂商引导程序**：加载并校验 `vbmeta`、`boot`、`vendor_boot`、`dtbo` 等分区，之后按 slot 启动内核。ABL 集成 `libavb` 调用 `avb_slot_verify`；镜像加载/分区表/设备状态读取通过 `AvbOps` 回调控件完成，具体存储介质（RPMB、TEE、eMMC 分区）由设备实现。
3. **AVB 2.0**：[README.md](上游原文/AOSP-AVB/README.md) L37–45 将 Verified Boot 定义为从只读固件开始、在执行前对代码做密码学验证的流程；AVB 是其中一种实现。核心数据是带签名的 `VBMeta struct`（L46 起：摘要/哈希树/链式分区描述符），引导程序验证 vbmeta 签名后即可信任其中的 hash/hashtree 根摘要。`avb_slot_verify` 还会生成内核命令行参数（`androidboot.vbmeta.*`、`androidboot.veritymode` 等），把验证结果与 dm-verity 模式传给内核/init。
4. **内核与 dm-verity**：对大型只读分区（`system`、`vendor`、`product` 等），vbmeta 中保存哈希树根摘要/salt/偏移，分区内保存哈希树与可选 FEC；内核把分区映射为 dm-verity 设备，读数据块时逐级校验到根摘要，破坏时按配置的 verity 模式处理。

### 2.2 VBMeta 结构、签名与版本边界

[avb_vbmeta_image.c](上游原文/AOSP-AVB/libavb/avb_vbmeta_image.c) 的 `avb_vbmeta_image_verify`（L104–296）是 VBMeta 验证入口：

- 先做长度/魔数校验（L128–138）、`required_libavb_version_major/minor` 与当前 libavb 版本匹配（L143–151，不匹配返回 `UNSUPPORTED_VERSION`），要求认证数据块/辅助数据块大小是 64 的倍数（L159–164），并检查各块大小相加不溢出且不超过输入长度（L166–176）。
- `algorithm_type == AVB_ALGORITHM_TYPE_NONE` 时直接返回 `AVB_VBMETA_VERIFY_RESULT_OK_NOT_SIGNED`（L220–224）——是否允许未签名 vbmeta 由调用方/设备锁定状态与 flags 决定，不能把“函数返回 OK”误认为已验签。
- 签名覆盖范围是 **header + auxiliary block**，**不包含 authentication block 本身**；SHA-256/SHA-512 系列先对 header 和 auxiliary block 做哈希，再调用 `image_verify_rsa`（L247–273）：

```c
avb_sha256_init(&sha256_ctx);
avb_sha256_update(&sha256_ctx, header_block, sizeof(AvbVBMetaImageHeader));
avb_sha256_update(&sha256_ctx, auxiliary_block, h.auxiliary_data_block_size);
computed_hash = avb_sha256_final(&sha256_ctx);
ret = image_verify_rsa(&h, authentication_block, auxiliary_block, computed_hash);
```

  `image_verify_rsa`（L34–61）先比较 authentication block 中记录的哈希与 `computed_hash`（L41–45，失败返回 `HASH_MISMATCH`），再用 auxiliary block 中的公钥与 authentication block 中的签名做 RSA 验证（L48–59，失败返回 `SIGNATURE_MISMATCH`）。该提交还包含 `AVB_ALGORITHM_TYPE_MLDSA65/MLDSA87` 分支（L275–279，调用 `image_verify_mldsa`），旧版 libavb 不支持这些算法的镜像会因版本/算法检查失败——这是镜像与引导程序版本配套的边界。
- 描述符位于 auxiliary block，包括 hash descriptor（如 `boot` 整镜像哈希）、hashtree descriptor（大型分区根摘要）、chain partition descriptor（把某分区 vbmeta 的验签权委托给独立公钥）、property/kernel cmdline descriptor。README L46–104 说明链式分区：被委托分区的 vbmeta 可放在分区末尾并带 footer，通过新密钥更新该分区而不改主 vbmeta；也可把多组织 vbmeta 放在独立分区并在 chain descriptor 指定。

### 2.3 槽位验证、公钥策略与回滚索引

[avb_slot_verify.c](上游原文/AOSP-AVB/libavb/avb_slot_verify.c) 中 `load_and_verify_vbmeta`（L590 起）按槽位读取并验证 vbmeta：

- 验签后，若镜像携带公钥，调用 `ops->validate_vbmeta_public_key` 核对是否为设备信任的 OEM/委托公钥；不通过时打印 `Public key used to sign data rejected.` 并返回 `AVB_SLOT_VERIFY_RESULT_ERROR_PUBLIC_KEY_REJECTED`（L972–979；结果码定义见 `avb_slot_verify.h` L48–58）。
- **回滚索引检查**（L983–1003）：

```c
io_ret = ops->read_rollback_index(
    ops, rollback_index_location_to_use, &stored_rollback_index);
...
if (vbmeta_header.rollback_index < stored_rollback_index) {
  avb_error(full_partition_name,
            ": Image rollback index is less than the stored rollback index.\n");
  ret = AVB_SLOT_VERIFY_RESULT_ERROR_ROLLBACK_INDEX;
  if (!allow_verification_error) {
    goto out;
  }
}
```

  每个 vbmeta 头带 `rollback_index`，并通过 `rollback_index_location` 指向持久化存储中的一个槽（最多 `AVB_MAX_NUMBER_OF_ROLLBACK_INDEX_LOCATIONS = 32`，见 `avb_slot_verify.h` L144–145）。若镜像索引小于设备已存索引则拒绝启动，防止降级到已知漏洞版本。`avb_slot_verify` 只读取、把待更新值写入输出的 `rollback_indexes[]`（L1336–1344），**不会**调用 `write_rollback_index`（`avb_slot_verify.h` L218–224）；实际写回由引导程序/上层在确认新系统成功启动后完成（README L947 起「Updating Stored Rollback Indexes」、L1015 起「Recommended Bootflow」）。因此“回滚索引有没有真正生效”取决于设备 `AvbOps` 持久化存储与写回时机，而不只是镜像里有字段。
- 公钥/索引拒绝是否立即中止由 `AVB_SLOT_VERIFY_FLAGS_ALLOW_VERIFICATION_ERROR` 控制（`avb_slot_verify.h` L98–138）；生产锁定设备不应允许验证错误，测试/解锁设备可能允许，这是观测误报的主要来源。
- 链式分区通过 `chain_desc.rollback_index_location` 校验（L1125–1148，不允许为 0）、递归 `load_and_verify_vbmeta`；footer 见 2.4。

### 2.4 链式分区 footer、hashtree 描述符与 dm-verity 哈希树

- **Footer**：[avb_footer.c](上游原文/AOSP-AVB/libavb/avb_footer.c) `avb_footer_validate_and_byteswap`（L28–54）校验 footer magic、版本（`version_major > AVB_FOOTER_VERSION_MAJOR` 报错）并字节序转换 `original_image_size`、`vbmeta_offset`、`vbmeta_size`。引导程序据此在分区末尾找到链式 vbmeta，实现“分区独立更新而不重签主 vbmeta”。
- **Hashtree 描述符**：[avb_hashtree_descriptor.h](上游原文/AOSP-AVB/libavb/avb_hashtree_descriptor.h) L51–86 定义 `AvbHashtreeDescriptor`：`dm_verity_version`、`image_size`、`tree_offset/tree_size`、`data_block_size/hash_block_size`、FEC 参数（`fec_num_roots/fec_offset/fec_size`）、`hash_algorithm`、`salt_len`、`root_digest_len`、`flags`；flags 支持 `DO_NOT_USE_AB`（不套用默认 A/B 分区后缀）与 `CHECK_AT_MOST_ONCE`（L40–49，对应 dm-verity 的 `check_at_most_once`）。`salt` 与根摘要放在描述符尾部。
- **dm-verity（Linux）**：[verity.rst](上游原文/Linux/Documentation/admin-guide/device-mapper/verity.rst) L58–68 说明 `<digest>` 是根哈希块加 salt 的哈希，是“唯一真实来源（trusted）”，因为之后不再有别的真实性来源；L189–199 说明配置 dm-verity 前调用方需已做认证（如签名），实例化后每次磁盘访问按需验证，若不能验证到根节点则 I/O 失败；L201–226 给出哈希树：叶节点是数据块哈希，中间节点由子节点哈希组成，一个块放多个相邻摘要。
- **内核实现**：[dm-verity-target.c](上游原文/Linux/drivers/md/dm-verity-target.c) L40–46 定义错误选项宏（`ignore_corruption`、`restart_on_corruption`、`panic_on_corruption`、`check_at_most_once`）；`verity_verify_level`（L263–340）从哈希树某层读取块、计算哈希并与期望摘要比较，失败可尝试 FEC（L299–308）；`verity_verify_io`（L521–600）对每个待读数据块取得期望摘要并验证（可按 `validated_blocks` 跳过已验证块）；`verity_handle_err`（L188–250）记录 `DMERR_LIMIT` 崩溃计数、发送 uevent，按模式返回错误/`kernel_restart("dm-verity device corrupted")`/`panic("dm-verity device corrupted")`，若系统正在关机则只失败 I/O 不重启。

### 2.5 veritymode/permanent 模式与 `androidboot` 映射

[avb_cmdline.c](上游原文/AOSP-AVB/libavb/avb_cmdline.c) L334–398 把 `hashtree_error_mode` 与顶层 vbmeta 的 `AVB_VBMETA_IMAGE_FLAGS_HASHTREE_DISABLED` 转为内核参数（`avb_slot_verify.h` L60–96 给出各模式语义）：

| AVB 错误模式（源码枚举） | `androidboot.veritymode` | `$(ANDROID_VERITY_MODE)` / dm-verity 选项 | 语义与源码位置 |
| --- | --- | --- | --- |
| `AVB_HASHTREE_ERROR_MODE_RESTART_AND_INVALIDATE` | `enforcing`（并加 `androidboot.vbmeta.invalidate_on_error=yes`） | `restart_on_corruption` | 校验失败使当前 slot 失效并重启（avb_cmdline.c L342–350） |
| `AVB_HASHTREE_ERROR_MODE_RESTART` | `enforcing` | `restart_on_corruption` | 校验失败重启（L351–354） |
| `AVB_HASHTREE_ERROR_MODE_EIO` | `eio` | `ignore_zero_blocks` | 校验失败向应用返回 I/O 错误（L355–363；注释说明当前无专用 EIO 选项，复用 zero-block 选项） |
| `AVB_HASHTREE_ERROR_MODE_LOGGING` | `logging` | `ignore_corruption` | 仅记录错误，允许返回损坏数据；需配合 `ALLOW_VERIFICATION_ERROR`，仅诊断用（`avb_slot_verify.h` L71–75） |
| `AVB_HASHTREE_ERROR_MODE_MANAGED_RESTART_AND_EIO` | `enforcing`/`eio` 状态机 + `androidboot.veritymode.managed=yes` | 默认 restart，带 `RESTART_CAUSED_BY_HASHTREE_CORRUPTION` 后转 EIO，新 OS 到来后回 restart | 持久化 `avb.managed_verity_mode` 需 32 字节（`avb_slot_verify.h` L77–95）；实际值由 `avb_manage_hashtree_error_mode` 重映射（avb_cmdline.c L368–372） |
| `AVB_HASHTREE_ERROR_MODE_PANIC` | `panicking` | `panic_on_corruption` | 校验失败触发内核 panic（L373–376） |
| 顶层 vbmeta `HASHTREE_DISABLED` 标志 | `disabled` | — | 关闭哈希树校验（L335–336） |

关于“permanent 模式”：AOSP `external/avb` 源码中**没有**名为 `permanent` 的错误模式枚举或字符串；工程/厂商 BSP 文档中常把“不可忽略、不可继续返回数据”的校验失败配置（`enforcing` + restart、`panic` 等）俗称为永久/permanent 失败。写卡遇到厂商文档的 `permanent` 字样时，应回查其内核/RPMB 实现，不把它当作 AOSP 标准字段；AOSP 可核对的字段是上表的 `androidboot.veritymode`、`androidboot.veritymode.managed`、`androidboot.vbmeta.invalidate_on_error` 与 `$(ANDROID_VERITY_MODE)`。另外 `AVB_HASHTREE_ERROR_MODE_LOGGING` 与 `disabled` 会削弱完整性保证，出现在声称启用了 verified boot 的设备上应视为高风险基线偏差（需确认是测试模式还是配置错误）。

## 3. 检测观测与核对清单

| 核对项 | 观测信号/位置 | 通过标准 | 误报/边界 |
| --- | --- | --- | --- |
| vbmeta 签名与格式 | 引导程序日志中 `Public key used to sign data rejected.`（slot_verify.c L973）、`Magic is incorrect.`（vbmeta_image.c L136）、`Mismatch between image version and libavb version.`（L148） | 锁定设备使用 OEM/委托公钥验签通过；版本匹配；无拒绝日志 | 解锁/测试设备允许验证错误会继续启动；`OK_NOT_SIGNED`（algorithm=NONE）仅表示无签名，不代表可信 |
| 回滚索引 | 日志 `Image rollback index is less than the stored rollback index.`（slot_verify.c L996）；错误码 `AVB_SLOT_VERIFY_RESULT_ERROR_ROLLBACK_INDEX` | 版本号不小于已存索引；新版本成功启动后持久化值被写回 | OTA 升级后新索引更大属正常；若引导程序未实现写回，旧索引可长期不更新（配置缺陷，不是单次误报） |
| hashtree 描述符 | `AvbHashtreeDescriptor` 中 `hash_algorithm`、`data_block_size`、`tree_offset/tree_size`、`root_digest`、`salt`、FEC 参数（hashtree_descriptor.h L69–86） | 与分区实际布局匹配；`salt`/根摘要由受签名 vbmeta 保护 | FEC 能纠正少量坏块，FEC 参数/偏移错误会表现为校验失败而非篡改 |
| 内核 verity 模式 | `getprop ro.boot.veritymode`（`enforcing`/`eio`/`logging`/`panicking`/`disabled`）、`getprop ro.boot.veritymode.managed`、`getprop ro.boot.vbmeta.invalidate_on_error`、`/proc/cmdline` | 生产基线应为 `enforcing`（或明确受管的 managed 状态），非 `logging`/`disabled` | userdebug/测试设备、升级过程中的 managed 状态切换、模拟器开发选项会产生非 enforcing 值 |
| dm-verity 错误日志 | `dmesg` 中 `dm-verity` 的 `data/metadata block <N> is corrupted`（dm-verity-target.c L217）、`reached maximum errors`（L221）、`dm-verity device corrupted` 重启/panic 记录、uevent `DM_MSG_PREFIX` | 无持续损坏记录；若有，能判断是硬件坏块/FEC 已纠正还是持久化篡改 | FEC 修正、关机阶段 I/O 失败（L234–241 不重启）、读取未校验零块选项会产生不同日志 |
| 槽位与 A/B 状态 | `getprop ro.boot.slot_suffix`、引导程序日志中 slot 选择、成功启动后 bootloader 的 successful 标记/回滚索引写回 | 只从验签通过且未过期的槽启动；失败槽不会被无限重试 | 用户切换槽、恢复模式、fastboot 实验会改变状态；读取需相应权限 |
| 设备解锁状态 | `getprop ro.boot.vbmeta.device_state`（locked/unlocked）、启动警告画面/日志 | 测试机明确记录为 unlocked；生产目标为 locked | 解锁状态本身就会允许验证错误/自定义镜像，不能与篡改混淆 |

静态核对（自有镜像/构建产物）：在授权构建环境用上游 `avbtool`（本次未归档）对自有 `<IMAGE>` 执行 `avbtool info_image --image <IMAGE>`/`verify_image` 并核对公钥 `<PUBLIC_KEY_DER>`；不要把厂商真机拉取的镜像或签名密钥提交到仓库。ATT&CK：写卡时核对（与预启动/引导完整性相关的 technique ID 需按目标版本核对）。

## 4. 来源与许可

- 来源：AOSP `platform/external/avb`，<https://android.googlesource.com/platform/external/avb>，默认分支浅克隆 HEAD `0008bdd99e5fb385dfdc1d94c84e065eed271fc9`（无 tag）；取得 2026-12-24；许可为仓库混合许可：`libavb/*.c/.h` 文件头为 MIT 式许可，根 `LICENSE` 另含 Apache-2.0 与 BSD-3-Clause 条款；独立归档，不并入自写 MIT 内容。归档 `LICENSE`、`README.md`、`libavb/avb_vbmeta_image.c`、`libavb/avb_slot_verify.c`、`libavb/avb_cmdline.c`、`libavb/avb_hashtree_descriptor.h`、`libavb/avb_footer.c`，清单见 [上游原文/README.md](上游原文/README.md)。
- 来源：Linux mainline，<https://github.com/torvalds/linux>，commit `19ccdec18fd37b0d8444f1eccf231f2e344450a2`（无 tag）；取得 2026-12-24；许可 GPL-2.0（`COPYING` 随附）；归档 `drivers/md/dm-verity-target.c`、`Documentation/admin-guide/device-mapper/verity.rst`。GPL 原件独立归档，不并入自写 MIT 内容。
- 来源（未归档）：AOSP `avbtool` 工具与 BootROM/ABL 厂商实现不在本次归档文件内；设备端 BootROM/熔丝与 ABL 细节以各 SoC 厂商文档为准，本文只描述通用链并在正文标明边界。
- 适用条件：仅限自有解锁测试设备、授权开发板或模拟器；不针对第三方手机、支付终端或生产设备执行刷写、解锁绕过或降级。证据状态：静态摘录。中文拆解与核对清单为本库原创补写（MIT）。
