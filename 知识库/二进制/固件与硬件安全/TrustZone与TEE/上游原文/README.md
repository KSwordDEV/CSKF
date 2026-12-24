# 上游原文归档说明：TrustZone/TEE 与 SE/Apple SEP

本目录保存 [TrustZone与TEE](../README.md) 下两篇主文档引用的上游原件：TF-A v2.13 源码与设计文档（[TrustZone机制.md](../TrustZone机制.md)），以及 Apple Platform Security Guide、GlobalPlatform 规范页（[SE与Apple-SEP.md](../SE与Apple-SEP.md)）。取得时间统一为 **2026-12-24**。

- 证据状态：`静态摘录`（TF-A 源码与文档按固定提交静态读取，未编译、未在 QEMU/开发板运行）；`文档核对`（Apple/GlobalPlatform 页面按 2026-12-24 快照核对）。
- 版权边界：TF-A 为 BSD-3-Clause，Apple/GlobalPlatform 页面版权归各自发布者；以上原文与许可文件**独立归档，不并入自写 MIT 内容**。

## 来源 URL、固定版本与许可

| 子目录 | 上游项目与 URL | 固定版本 | 许可与许可文件 | 源文件数 |
| --- | --- | --- | --- | --- |
| `TF-A/` | ARM-software/arm-trusted-firmware，<https://github.com/ARM-software/arm-trusted-firmware> | tag `v2.13`（同提交另有 `v2.13.0`），commit `c17351450c8a513ca3f30f936e26a71db693a145` | BSD-3-Clause；`docs/license.rst` 为许可全文，根 `license.rst` 为指针 | 8 |
| `文档/Apple-Platform-Security/` | Apple Platform Security Guide，<https://support.apple.com/guide/security/welcome/web> | 页面指南标注 August 2026；抓取日期 2026-12-24 | © Apple Inc. 2026，仅作离线引用核对，独立归档，不再分发授权 | 4 个 HTML |
| `文档/GlobalPlatform/` | GlobalPlatform Specifications Archive，<https://globalplatform.org/specs-library/> | 抓取日期 2026-12-24 | © GlobalPlatform，仅作离线引用核对，独立归档 | 1 个 HTML |

## 未归档的 ARM 官方架构规范

- Arm Architecture Reference Manual for A-profile architecture（DDI 0487）与 SMC Calling Convention（DEN 0028/DEN 0028A 等）由 Arm 持有版权、非公开再分发材料；本次用 `Invoke-WebRequest` 访问 developer.arm.com 时 TLS 连接失败，未取得原文。主文档以 Arm 官方开源参考实现 TF-A v2.13 的源码与设计文档作为可核对摘录，并标注文档编号。
- ISO/IEC 7816-4、GlobalPlatform Card Specification、Oracle Java Card Specification 为付费/注册许可规范，未归档正文；GlobalPlatform 仅归档公开规格库页面 HTML。

## 各文件说明与对应主文档小节

| 归档相对路径 | 原路径 | 选取内容 | 对应主文档小节 |
| --- | --- | --- | --- |
| `TF-A/include/arch/aarch64/arch.h` | `include/arch/aarch64/arch.h` | `SCR_EL3` 位定义（L622–668：`SCR_NS_BIT` L666、`SCR_IRQ_BIT`/`SCR_FIQ_BIT`/`SCR_EA_BIT` L663–665、`SCR_RW_BIT` L659、`SCR_SMD_BIT` L662、`SCR_HCE_BIT` L661） | 2.2 |
| `TF-A/services/spd/opteed/opteed_main.c` | `services/spd/opteed/opteed_main.c` | SPD 注释（L8–16）、S-EL1 中断处理（L77–123）、`opteed_smc_handler`（L601–719，NS 发起 SMC 时保存 NS 上下文、按 fast/yield 类型设置 S-EL1 入口并恢复安全上下文） | 2.4、2.5 |
| `TF-A/drivers/arm/tzc/tzc380.c` | `drivers/arm/tzc/tzc380.c` | `tzc380_init`（L50–63 解析地址宽度/区域数）、`tzc380_configure_region`（L79–92 写入基址与属性）、`tzc380_set_action`（L94–104，注释说明未提供中断/异常陷阱处理） | 2.3 |
| `TF-A/drivers/st/etzpc/etzpc.c` | `drivers/st/etzpc/etzpc.c` | STM32 ETZPC（扩展 TZPC）实现：寄存器定义（L21–46）、`etzpc_configure_decprot`/`etzpc_get_decprot`（L88–125，按外设 ID 设置访问属性）及锁定位 | 2.3 |
| `TF-A/docs/design/firmware-design.rst` | `docs/design/firmware-design.rst` | 启动阶段与 BL31/BL32/BL33 角色（L30–55、L483–560、L817–866、L1061–1159：EL3 运行时服务、SMC 分发、SPD 与安全世界切换） | 2.1、2.4 |
| `TF-A/docs/design/trusted-board-boot.rst` | `docs/design/trusted-board-boot.rst` | Trusted Board Boot 信任链：ROTPK/BL1 信任锚、X.509v3 证书与 Key/Content 证书分类（L1–60） | 2.4 |
| `TF-A/docs/components/spd/optee-dispatcher.rst` | `docs/components/spd/optee-dispatcher.rst` | OP-TEE dispatcher 文档：默认 BL32 加载方式与 `OP-TEE_ALLOW_SMC_LOAD` 运行时加载的安全前提（L9–24） | 2.4 |
| `TF-A/services/std_svc/std_svc_setup.c` | `services/std_svc/std_svc_setup.c` | 标准服务初始化 `std_svc_setup`（L39–53 调用 `psci_setup`）与 `std_svc_smc_handler`（L96 起，按 `SMC_32` 截断参数高位并以 `is_psci_fid` 分发，L110–148） | 2.4 |
| `TF-A/license.rst`、`TF-A/docs/license.rst` | 同原路径 | BSD-3-Clause 许可全文与 SPDX 说明 | 来源与许可 |
| `文档/Apple-Platform-Security/apple-platform-security-welcome.html` | <https://support.apple.com/guide/security/welcome/web> | 指南目录与硬件安全/加密/数据保护章节导航（August 2026） | 3.3 |
| `文档/Apple-Platform-Security/apple-hardware-security-overview.html` | <https://support.apple.com/guide/security/hardware-security-overview-secf020d1074/1/web/1> | 硬件安全概览：Boot ROM 作为安全启动信任根、独立 AES Engine、Secure Enclave 位于 SoC 内并具有自身独立 Boot ROM | 3.2 |
| `文档/Apple-Platform-Security/apple-secure-enclave.html` | <https://support.apple.com/guide/security/secure-enclave-sec59b0b31ff/1/web/1> | SEP 机制：独立 Boot ROM、sepOS 签名校验与 A10+/A13+ Boot Monitor、TRNG、UID 根密钥熔丝与设备绑定 | 3.2 |
| `文档/Apple-Platform-Security/apple-data-protection-overview.html` | <https://support.apple.com/guide/security/data-protection-overview-secf6276da8a/1/web/1> | Data Protection：按文件分配类别、每文件密钥、类密钥解锁条件、APFS per-extent 细分 | 3.2 |
| `文档/GlobalPlatform/globalplatform-specs-library.html` | <https://globalplatform.org/specs-library/> | 规范库页面：Card Specification、Secure Element、SCP 等规范条目入口 | 3.1 |

## 排除范围与校验

- TBB 信任链的证书格式与签名算法细节以 `docs/design/trusted-board-boot.rst` 与 `auth-framework.rst` 为准；后者本次未单独归档，仅按 commit 引用。
- 未复制 `.git`、TF-A 构建产物/二进制、测试密钥；Apple/GlobalPlatform 页面为原始 HTML 快照（含站内导航），未改写正文。
- `SHA256SUMS.txt` 记录本目录除自身外全部文件的 SHA-256（含本 `README.md` 与许可文件），格式 `<hash>  <相对路径>`。
- 校验：在本目录执行 `sha256sum -c SHA256SUMS.txt`。
