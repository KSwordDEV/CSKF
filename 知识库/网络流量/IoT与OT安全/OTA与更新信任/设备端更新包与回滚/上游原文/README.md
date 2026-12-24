# 上游原文清单：设备端 OTA 更新包与回滚

取得时间：2026-12-24。所有文件按固定 tag 浅克隆后原样复制，未改写、未编译、未运行；校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。排除 vendor、二进制与 >5 MB 文件，每项目保留许可原文与 4–6 个直接相关源文件/文档。

## 1. MCUboot

- 来源 URL：<https://github.com/mcu-tools/mcuboot>
- 固定 tag / 提交：`v2.1.0` / `9c99326b9756dbcc35b524636d99ed5f3e6cb29b`（`git clone --depth 1 --branch v2.1.0`）
- 许可：Apache License 2.0（见 `MCUboot-v2.1.0/LICENSE`）
- 适用条件：仅静态摘录镜像校验、版本比较、防降级与 swap 状态机；不编译、不烧写密钥或 eFuse/NV 计数器，不对真实设备刷机

| 文件（相对本目录） | 用途 |
| --- | --- |
| `MCUboot-v2.1.0/LICENSE` | Apache-2.0 许可全文 |
| `MCUboot-v2.1.0/boot/bootutil/src/loader.c` | `boot_version_cmp`、`boot_validated_swap_type`、`check_downgrade_prevention`、`boot_prepare_image_for_update` |
| `MCUboot-v2.1.0/boot/bootutil/src/image_validate.c` | `bootutil_img_validate`：TLV 遍历、哈希与签名校验、非保护 TLV 白名单 |
| `MCUboot-v2.1.0/boot/bootutil/src/bootutil_misc.c` | `boot_trailer_sz`、`boot_find_status`、`boot_status_off`：交换状态尾区布局 |
| `MCUboot-v2.1.0/boot/bootutil/src/swap_move.c` | 无 scratch 的 move Swap 分区状态与写入流程 |
| `MCUboot-v2.1.0/docs/design.md` | swap-using-scratch / swap-using-move / overwrite-only 与 boot swap types 设计说明 |

## 2. RAUC

- 来源 URL：<https://github.com/rauc/rauc>
- 固定 tag / 提交：`v1.11` / `62100c1f54e933e25e8e893f719ff2cb0116fa72`（`git clone --depth 1 --branch v1.11`）
- 许可：GNU Lesser General Public License v2.1（见 `RAUC-v1.11/COPYING`）；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态摘录 bundle 验签入口、slot 状态标记与 bootchooser 计数器；不生成签名密钥、不对真实设备执行安装

| 文件（相对本目录） | 用途 |
| --- | --- |
| `RAUC-v1.11/COPYING` | LGPL-2.1 许可全文 |
| `RAUC-v1.11/src/bundle.c` | `check_bundle`：keyring 检查、远程 bundle 下载/流式加载与验签入口 |
| `RAUC-v1.11/src/bootchooser.c` | `r_boot_get_state`/`r_boot_set_state`、barebox/uboot/grub/EFI 后端的 `remaining_attempts` 与 `priority` |
| `RAUC-v1.11/src/mark.c` | `get_slot_by_identifier`：`booted`/`other` 槽解析与 `mark-good`/`mark-bad` 目标选取 |
| `RAUC-v1.11/docs/basic.rst` | 槽检测、`status mark-good`/`mark-bad` 与 A/B 更新流程说明 |

## 3. SWUpdate

- 来源 URL：<https://github.com/sbabic/swupdate>
- 固定 tag / 提交：`2025.05` / `498de8f1c086fae1eeeb64b045d0f861575b1e66`（`git clone --depth 1 --branch 2025.05`）
- 许可：GNU General Public License v2（见 `SWUpdate-2025.05/COPYING`）；**独立归档，不并入自写 MIT 内容**
- 适用条件：仅静态摘录 `sw-description` 签名+哈希绑定、更新状态持久化与 bootloader 接口；不编译、不生成 RSA/CMS/GPG 密钥、不执行安装

| 文件（相对本目录） | 用途 |
| --- | --- |
| `SWUpdate-2025.05/COPYING` | GPL-2.0 许可全文 |
| `SWUpdate-2025.05/doc/source/signed_images.rst` | 复合镜像签名 vs 子镜像签名 vs `sw-description` 签名+子镜像哈希的取舍 |
| `SWUpdate-2025.05/doc/source/bootloader_interface.rst` | `env_get`/`env_set`/`env_unset`/`apply_list` 与 `register_bootloader` 契约 |
| `SWUpdate-2025.05/include/state.h` | `update_state_t`（`STATE_OK`='0' … `STATE_IN_PROGRESS`='7'）与 `STATE_KEY` |
| `SWUpdate-2025.05/core/state.c` | `save_state`/`get_state`/`do_save_state`：通过 bootloader 环境变量持久化 `ustate` |
| `SWUpdate-2025.05/core/installer.c` | `install_single_image`/`install_images`/`run_prepost_scripts` 安装主流程 |

## 校验

在 `上游原文/` 目录内核对：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部返回 `True` 表示归档文件与清单一致；`SHA256SUMS.txt` 自身未列入清单。
