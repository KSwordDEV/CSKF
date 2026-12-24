# 上游原文归档说明：Android AVB 2.0 与 dm-verity

本目录保存 [AVB与dm-verity.md](../AVB与dm-verity.md) 引用的 AOSP `external/avb` 与 Linux dm-verity 原件。源码按原字节复制，取得时间统一为 **2026-12-24**。

- 证据状态：`静态摘录`（源码与内核文档按固定提交静态读取；未构建 libavb/avbtool，未在 Android 设备或 QEMU 上启动验证，未生成或刷入任何 vbmeta 镜像）。
- 版权边界：AOSP AVB 仓库按文件声明混合许可（`libavb` 文件头为 MIT 式许可；仓库 `LICENSE` 另列 Apache-2.0 与 BSD-3-Clause）；Linux 为 GPL-2.0。以上原文与许可文件**独立归档，不并入自写 MIT 内容**。

## 来源 URL、固定版本与许可

| 子目录 | 上游项目与 URL | 固定版本 | 许可与许可文件 | 源文件数 |
| --- | --- | --- | --- | --- |
| `AOSP-AVB/` | platform/external/avb，<https://android.googlesource.com/platform/external/avb> | 默认分支浅克隆 HEAD `0008bdd99e5fb385dfdc1d94c84e065eed271fc9`（无 tag） | 混合：`libavb/*.c/.h` 为 MIT 式许可；`LICENSE` 含 MIT、Apache-2.0、BSD-3-Clause 三段；`MODULE_LICENSE_*` 标记保留在仓库未复制 | 5 个源码/头文件 + `README.md` + `LICENSE` |
| `Linux/` | torvalds/linux，<https://github.com/torvalds/linux> | mainline 浅克隆 HEAD `19ccdec18fd37b0d8444f1eccf231f2e344450a2`（无 tag） | GPL-2.0；`COPYING` | 2（1 源码 + 1 文档）+ `COPYING` |

## 各文件说明与对应主文档小节

| 归档相对路径 | 原路径 | 选取内容 | 对应主文档小节 |
| --- | --- | --- | --- |
| `AOSP-AVB/README.md` | `README.md` | AVB 2.0 设计说明：VBMeta struct、hash/hashtree/chained partition descriptor、rollback index、A/B、verity、设备集成 | 2.1、2.2、2.4 |
| `AOSP-AVB/libavb/avb_vbmeta_image.c` | `libavb/avb_vbmeta_image.c` | `image_verify_rsa`（L34–61）、`avb_vbmeta_image_verify`（L104–296：头/块边界检查、版本检查、算法分发、SHA256/SHA512 哈希 over header+auxiliary block、ML-DSA 分支、未签名 `OK_NOT_SIGNED`） | 2.2 |
| `AOSP-AVB/libavb/avb_slot_verify.c` | `libavb/avb_slot_verify.c` | `load_and_verify_vbmeta`（L590+，公钥拒绝 L972–979、回滚索引检查 L983–1003、回滚结果码 L999）、`avb_slot_verify`（L1485+）与结果码/verity 模式管理 | 2.2、2.3、2.4 |
| `AOSP-AVB/libavb/avb_cmdline.c` | `libavb/avb_cmdline.c` | `androidboot.veritymode` 与 `$(ANDROID_VERITY_MODE)` 映射（L334–398：`enforcing`/`eio`/`logging`/`panicking`/`disabled`、managed 模式、`invalidate_on_error`） | 2.4 |
| `AOSP-AVB/libavb/avb_hashtree_descriptor.h` | `libavb/avb_hashtree_descriptor.h` | `AvbHashtreeDescriptor` 字段（L51–86：dm_verity_version、tree_offset/size、data/hash block size、FEC、salt、root_digest、flags） | 2.3、2.4 |
| `AOSP-AVB/libavb/avb_footer.c` | `libavb/avb_footer.c` | `avb_footer_validate_and_byteswap`（L28–54：footer magic、版本、`original_image_size`/`vbmeta_offset`/`vbmeta_size`） | 2.2、2.3 |
| `AOSP-AVB/LICENSE` | `LICENSE` | 仓库许可说明（MIT/Apache-2.0/BSD-3-Clause 三段） | 来源与许可 |
| `Linux/drivers/md/dm-verity-target.c` | `drivers/md/dm-verity-target.c` | 错误模式宏（L40–46：`ignore_corruption`/`restart_on_corruption`/`panic_on_corruption`/`check_at_most_once`）、`verity_verify_level`（L263–340 逐层哈希校验与 FEC）、`verity_verify_io`（L521–600 数据块哈希树验证） | 2.5 |
| `Linux/Documentation/admin-guide/device-mapper/verity.rst` | `Documentation/admin-guide/device-mapper/verity.rst` | dm-verity 目标参数（L56–95 根哈希/salt/错误选项）、设计说明与哈希树图（L189–226）、FEC 说明（L228+） | 2.5 |
| `Linux/COPYING` | `COPYING` | GPL-2.0 许可与 Linux-syscall-note | 来源与许可 |

## 排除范围与校验

- 未复制 `.git`、`avbtool`、测试镜像/密钥、`test/` 测试向量、完整仓库；未复制 `libavb_ab`/`libavb_user` 等未直接引用目录。
- `SHA256SUMS.txt` 记录本目录除自身外全部文件的 SHA-256（含本 `README.md` 与许可文件），格式 `<hash>  <相对路径>`。
- 校验：在本目录执行 `sha256sum -c SHA256SUMS.txt`。

---

# 补充来源说明：Android OTP/eFuse、解锁与回滚计数（R-DEEP-064）

以下子目录与上方 `AOSP-AVB/`、`Linux/` 并列，供 [OTP与熔丝.md](../OTP与熔丝.md) 引用，取得与归档日期均为 **2026-12-24**。源码通过 `git show <commit>:<path>` 读取 Git blob 保存，未改动字节；非 MIT 许可部分均为**独立归档，不并入自写 MIT 内容**。`avb/` 与上方 `AOSP-AVB/` 来自同一固定提交（`0008bdd99e5fb385dfdc1d94c84e065eed271fc9`），为 R-DEEP-064 独立补齐的 `avbtool.py`、`avb_slot_verify.h` 与同名 `avb_slot_verify.c` 归档，互不覆盖。

## 补充来源 A：lk2nd（Qualcomm msm8916 下游 LK/aboot 派生树）

- 仓库：<https://github.com/msm8916-mainline/lk2nd>
- 固定提交：`de1b35f4bf19b2ea47339fa30e2fd54ca4d0cfca`（`main`，`git clone --filter=blob:none --no-checkout --depth 1` 后 sparse checkout `app/aboot`）
- 许可：根目录 [lk2nd/LICENSE](lk2nd/LICENSE) 为 MIT（LK 原始代码），`app/aboot/` 下源文件头为 Linux Foundation BSD 3-Clause 声明。独立归档，不并入自写 MIT 内容。
- 适用条件与边界：lk2nd 是社区派生/维护分支，源码反映下游 Qualcomm LK/aboot 参考实现，不等同于任何特定 OEM 量产固件的私有 XBL/ABL；熔丝寄存器地址、`VIRTUAL_FUSE` 虚拟熔丝与 FRP 认证实现均与平台/OEM 相关。

| 文件 | 内容 |
| --- | --- |
| [lk2nd/app/aboot/mdtp_fuse.c](lk2nd/app/aboot/mdtp_fuse.c) | `SECBOOT_FUSE=0x01`、`SHK_FUSE=0x02`、`DEBUG_FUSE=0x04`；`scm_svc_get_secure_state` 安全态查询、`read_QFPROM_fuse` 直接 `readl` 熔丝寄存器、MDTP 虚拟熔丝存于 eMMC `VIRTUAL_FUSE` 参数的读写与三组 enable/disable 判据 |
| [lk2nd/app/aboot/devinfo.h](lk2nd/app/aboot/devinfo.h) | `device_info` 结构：`DEVICE_MAGIC "ANDROID-BOOT!"`、`is_unlocked`、`is_tampered`、`is_unlock_critical`、`verity_mode`、`rollback_index[MAX_VB_PARTITIONS]`、`user_public_key` |
| [lk2nd/app/aboot/aboot.c](lk2nd/app/aboot/aboot.c) | 解锁态跳过镜像签名校验（`aboot.c` 1551–1556 行附近）、`send_rot_command`、`TZ_TAMPER_FUSE` 篡改熔丝调用、`is_allow_unlock`（oem unlock 许可位）、`cmd_oem_unlock_go`（4889–4912 行）写 `recovery\n--wipe_data` 到 `misc` 并重启 recovery、`aboot_frp_unlock`（4914–4934 行）参考桩注释 |
| [lk2nd/app/aboot/fastboot.c](lk2nd/app/aboot/fastboot.c) | fastboot 命令分发、unlock/flash 命令处理框架与 fastboot 响应机制（具体 `oem unlock` 回调注册见 `aboot.c` 5349 行附近） |

## 补充来源 B：AOSP external/avb 补充文件（与 `AOSP-AVB` 同 commit）

- 仓库：<https://android.googlesource.com/platform/external/avb>
- 固定提交：`0008bdd99e5fb385dfdc1d94c84e065eed271fc9`
- 许可：MIT 式许可，原文见 [avb/LICENSE](avb/LICENSE)。独立归档，不并入自写 MIT 内容。
- 说明：`libavb` 只定义 `AvbOps` 回调接口，具体把计数器持久化到 eMMC/UFS RPMB 还是其他安全存储由 bootloader 实现；本目录未归档具体厂商 `AvbOps` 持久化实现。

| 文件 | 内容 |
| --- | --- |
| [avb/libavb/avb_slot_verify.c](avb/libavb/avb_slot_verify.c) | `avb_slot_verify` 中 `read_is_device_unlocked` 查询、`allow_verification_error` 分支、`read_rollback_index` 读取已存计数器并与 `vbmeta_header.rollback_index` 比较（983–1003 行，`AVB_SLOT_VERIFY_RESULT_ERROR_ROLLBACK_INDEX`） |
| [avb/libavb/avb_slot_verify.h](avb/libavb/avb_slot_verify.h) | `AvbSlotVerifyFlags`、`AvbSlotVerifyResult` 枚举与 `AvbOps` 回调签名（含 `read_rollback_index`、`write_rollback_index`、`read_is_device_unlocked`） |
| [avb/avbtool.py](avb/avbtool.py) | vbmeta 生成/校验工具：`--rollback_index`（5118、5753 行附近）、`--rollback_index_location`（5122 行附近）参数与 rollback index 字段打包逻辑 |

## 补充来源 C：Linux 主线 QFPROM / Secure QFPROM 驱动（与 `Linux` 同 commit）

- 仓库：<https://github.com/torvalds/linux>
- 固定提交：`19ccdec18fd37b0d8444f1eccf231f2e344450a2`（`git clone --filter=blob:none` + sparse checkout `drivers/nvmem`、`Documentation/devicetree/bindings/nvmem`）
- 许可：GPL-2.0-only，原文见 [linux-qfprom/COPYING](linux-qfprom/COPYING)；**独立归档，不并入自写 MIT 内容**。
- 说明：主线 Linux 驱动展示 fuse 的 corrected/raw 地址空间与通过 SCM SMC（`qcom_scm_io_readl`）读取安全 QFPROM 的访问路径；`sec-qfprom.c` 仅注册 `.reg_read`（只读），而通用 `qfprom.c` 同时注册了 `qfprom_reg_write`（向 raw 区域执行 `writel`，是否真正熔断受 QFPROM 硬件编程电压/时序与控制器实现约束，正文单独说明）。

| 文件 | 内容 |
| --- | --- |
| [linux-qfprom/drivers/nvmem/sec-qfprom.c](linux-qfprom/drivers/nvmem/sec-qfprom.c) | `sec_qfprom_reg_read` 通过 `qcom_scm_io_readl` 按 4 字节对齐读取安全 QFPROM，再拆字节填入 nvmem 缓冲，仅注册 `.reg_read` 的只读 `sec-qfprom` nvmem provider |
| [linux-qfprom/drivers/nvmem/qfprom.c](linux-qfprom/drivers/nvmem/qfprom.c) | Qualcomm QFPROM nvmem 驱动：raw/corrected 读地址空间、`read_raw_data` 模块参数选择 raw 读、以及 `qfprom_reg_write` 对 raw 区域逐 4 字节 `writel` 的写入路径 |
| [linux-qfprom/Documentation/devicetree/bindings/nvmem/qcom,sec-qfprom.yaml](linux-qfprom/Documentation/devicetree/bindings/nvmem/qcom,sec-qfprom.yaml) | `qcom,qfprom-secure` 设备树绑定与寄存器区间约束 |

## 补充来源 D：Android 官方文档（Invoke-WebRequest 抓取 HTML）

- 页面与原始 URL：
  - Bootloader 锁定与解锁：`https://source.android.com/docs/core/architecture/bootloader/locking_unlocking`（2026-12-24 抓取，存为 [android-docs/locking_unlocking.html](android-docs/locking_unlocking.html)）
  - 站点内容许可说明：`https://source.android.com/license`（2026-12-24 抓取，存为 [android-docs/license.html](android-docs/license.html)）
- 许可：`android-docs/license.html` 明确除许可文本与另行注明外，站点其他内容按 **Creative Commons Attribution 4.0（CC BY 4.0）** 许可；页面中的代码示例遵循对应 AOSP 源码许可（通常为 Apache-2.0）。
- 适用条件：官方文档描述通用 Android bootloader 契约（`fastboot flashing lock/unlock`、`flashing lock_critical`、OEM unlock 开关、恢复出厂清除数据），具体 Qualcomm SECBOOT 熔断工艺与 QFPROM 物理位布局仍以芯片厂商私有手册为准。
