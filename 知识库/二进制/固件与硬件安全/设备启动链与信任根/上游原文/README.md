# 上游原文归档说明：设备启动链与信任根

本目录保存专题主文档 [设备启动链与信任根 README](../README.md) 引用与拆解的上游源码、文档与许可原件，按原字节复制，未做中文翻译、注释或格式改写。取得时间统一为 **2026-12-24**，仅作静态阅读与离线核对。

- 版权与分发边界：GPL-2.0-or-later（U-Boot）、Apache-2.0（MCUboot）、BSD-3-Clause（TF-A）原文及许可文件**独立归档，不并入自写 MIT 内容**；主文档的中文机制拆解与核对清单为本库原创补写。
- 证据状态：`静态摘录`（源码与文档按固定提交静态读取；未编译、未在 QEMU 或实体板运行）。

## 来源 URL、固定版本与许可

| 子目录 | 上游项目与 URL | 固定 tag 与提交 commit | 许可与许可文件 | 源文件数（不含许可） |
| --- | --- | --- | --- | --- |
| `U-Boot/` | u-boot/u-boot，<https://github.com/u-boot/u-boot> | tag `v2025.10`，commit `e50b1e8715011def8aff1588081a2649a2c6cd47`（annotated tag 对象 `5588691f0bf823a0ab717527587cf2ceccb0b6f3`） | 源文件 SPDX `GPL-2.0+`（GPL-2.0-or-later）；`COPYING`（GPL-2.0 全文） | 3 |
| `MCUboot/` | mcu-tools/mcuboot，<https://github.com/mcu-tools/mcuboot> | tag `v2.1.0`，commit `9c99326b9756dbcc35b524636d99ed5f3e6cb29b`（annotated tag 对象 `9ee445ffca984174529f69a444d5aac9409ee191`） | Apache-2.0；`LICENSE` 与 `NOTICE`（Apache-2.0 §4(d) 随附声明保留） | 4 |
| `TF-A/` | ARM-software/arm-trusted-firmware，<https://github.com/ARM-software/arm-trusted-firmware> | tag `v2.13`（同提交另有 `v2.13.0`），commit `c17351450c8a513ca3f30f936e26a71db693a145`（annotated tag 对象 `0bc11f0202975a1235779a68cf06b06d0b850332`） | BSD-3-Clause；`docs/license.rst` 含许可全文，根 `license.rst` 为指针说明（原样保留） | 4 |

克隆方式：`git clone --branch <tag> --depth 1 --filter=blob:none --sparse`（MCUboot 为不带 `--filter` 的浅克隆）到 `tmp` 临时目录后按稀疏清单检出选定文件；上表 commit 均为 `git rev-parse HEAD` 实测返回值，`git tag --points-at HEAD` 核对为对应 tag。

## 各文件说明与对应主文档小节

| 归档相对路径 | 原仓库路径 | 选取内容与关键函数 | 对应主文档小节 |
| --- | --- | --- | --- |
| `U-Boot/boot/image-fit.c` | `boot/image-fit.c` | FIT 镜像哈希与验签入口：`fit_image_check_hash`（L1293–1339，`ignore` 属性分支）、`fit_image_verify_with_data`（L1341–1404）、`fit_image_verify`（L1419–1447） | 2.1 |
| `U-Boot/boot/image-fit-sig.c` | `boot/image-fit-sig.c` | 必填签名与配置签名：`fit_image_check_sig`（L106–135）、`fit_image_verify_required_sigs`（L186–230）、`fit_config_check_sig`（L262–390，`hashed-nodes` 与 `found_config` 校验）、`fit_config_verify_key`（L419–459）、`fit_config_verify_required_keys`（L474–554，`required-mode`）、`fit_config_verify`（L556–560） | 2.1、2.2 |
| `U-Boot/doc/usage/fit/signature.rst` | `doc/usage/fit/signature.rst` | FIT 签名官方说明：`required` 属性（L105–111）、`mkimage` 示例（L143–152）、Signed Configurations 混合搭配与回滚警告（L206–213）、`required-mode`（L398–411）、`CONFIG_FIT_SIGNATURE` 与 `CONFIG_LEGACY_IMAGE_FORMAT` 警告（L414–431） | 2.2 |
| `U-Boot/COPYING` | `COPYING` | GNU GPL v2 许可证全文 | 来源与许可 |
| `MCUboot/boot/bootutil/src/loader.c` | `boot/bootutil/src/loader.c` | 槽加载与防回滚：`boot_validate_slot`（L963–1015）、`boot_update_security_counter`（L1097–1120）、`boot_update_hw_rollback_protection`（L1988–2022）、`check_downgrade_prevention`（L2035–2076） | 2.3、2.5 |
| `MCUboot/boot/bootutil/src/image_validate.c` | `boot/bootutil/src/image_validate.c` | 镜像哈希/TLV/安全计数器：`bootutil_get_img_security_cnt`（L303–345）、`bootutil_img_validate`（L381–525，非保护 TLV 白名单、哈希与签名 TLV 检查） | 2.4 |
| `MCUboot/boot/bootutil/src/swap_misc.c` | `boot/bootutil/src/swap_misc.c` | swap 状态读取与 trailer 标志：`swap_read_status`（L131–186）、`swap_set_copy_done`（L189–203）、`swap_set_image_ok`（L206–225） | 2.5 |
| `MCUboot/boot/bootutil/src/bootutil_public.c` | `boot/bootutil/src/bootutil_public.c` | 对外测试/确认接口：`boot_set_pending_multi`（L656–670）、`boot_set_pending`（L686–689）、`boot_set_confirmed_multi`（L701–715）、`boot_set_confirmed`（L726–729） | 2.5 |
| `MCUboot/LICENSE`、`MCUboot/NOTICE` | `LICENSE`、`NOTICE` | Apache License 2.0 全文与版权声明 | 来源与许可 |
| `TF-A/bl2/bl2_main.c` | `bl2/bl2_main.c` | BL2 主流程 `bl2_main`（L78–140）：加密模块、认证模块（`auth_mod_init`）、Measured Boot 初始化、加载后续镜像与交接准备 | 2.6 |
| `TF-A/bl31/bl31_main.c` | `bl31/bl31_main.c` | BL31 主流程 `bl31_main`（L120–210）：EL3 平台初始化、GIC、`runtime_svc_init` 运行时服务、BL32（SPD）与 RMM 钩子 | 2.6 |
| `TF-A/common/bl_common.c` | `common/bl_common.c` | 加载与认证入口：`dyn_disable_auth`/`dyn_is_auth_disabled`（L25–48，`DYN_DISABLE_AUTH` 开发开关）、`load_auth_image_recursive`（L152–187，父镜像递归认证与失败清零）、`load_auth_image_internal`/`load_auth_image`（L190–235） | 2.6 |
| `TF-A/drivers/auth/auth_mod.c` | `drivers/auth/auth_mod.c` | 认证框架：`auth_mod_get_parent_id`（L418–440）、`auth_mod_init`（L445–452）、`auth_mod_verify_img`（L459–535，CoT 描述符、HASH/SIG/NV_CTR 方法与 NV 计数器升级条件） | 2.6 |
| `TF-A/license.rst`、`TF-A/docs/license.rst` | `license.rst`、`docs/license.rst` | BSD-3-Clause 许可全文（在 `docs/license.rst`）及 SPDX 标识说明；根 `license.rst` 仅指向 `docs/license.rst` | 来源与许可 |

## 排除范围与校验

- 未复制整个仓库、`.git`、构建产物、二进制、测试向量密钥与 vendor 目录；上表 `MCUboot` 上游仓库根目录自带的演示测试 PEM 密钥未复制到本知识库（避免误作生产密钥使用，实验中只允许自建测试密钥）。
- `SHA256SUMS.txt` 记录本目录除自身外全部文件的 SHA-256（含本 `README.md` 与各许可文件），格式为 `<hash>  <相对路径>`（相对本目录，正斜杠分隔）。
- 校验方法：在本目录执行 `sha256sum -c SHA256SUMS.txt`，或在仓库根目录用 PowerShell 逐行 `Get-FileHash -Algorithm SHA256` 比对。
