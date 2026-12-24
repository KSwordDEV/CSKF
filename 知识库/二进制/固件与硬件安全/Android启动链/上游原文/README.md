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
