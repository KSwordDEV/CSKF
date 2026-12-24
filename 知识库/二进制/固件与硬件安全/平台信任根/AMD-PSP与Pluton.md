# AMD PSP（SEV/SEV-SNP 证明链）与 Pluton/Titan 类片上信任根对照

## 1. 标题与范围

本文对应红队补缺条目 R-DEEP-059，拆解 AMD 平台安全处理器（AMD PSP，固件层面常称 AMD-SP/PSP FW）在 SEV/SEV-SNP 中的主机命令接口、内存隔离与远程证明链，并对照 Microsoft Pluton 与 Titan/OpenTitan 类片上信任根的所有权、固件更新和对外接口。与 R-DEEP-058 的平台对照、R-DEEP-057 的证明链条目按文本关联，不在本文重复展开。

- 上游原件位置与许可：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。文内 `上游原文/` 相对路径均指本目录下归档副本。
- 证据状态：**来源报告**。Linux 与 `sev-guest` 源码按固定提交静态摘录；AMD、Microsoft、OpenTitan 结论来自公开规范/页面；未在 EPYC 或 Pluton 实体设备上执行证明流程，未读取或转储任何 PSP/Pluton 固件与密钥。
- 安全边界：仅用于隔离授权实验环境（自建 SEV-SNP 实验虚拟机/自有设备）。不提取芯片熔丝、UID、VCEK 私钥或闭源固件，不针对第三方云主机进行越权探测。通用 QEMU/固件命令见 [固件仿真.md](../命令卡/固件命令卡/固件仿真.md)。

## 2. 机制与材料拆解

### 2.1 PSP 是主机侧固件命令处理器

AMD PSP 是 CPU SoC 内的独立处理器，运行 AMD 签名固件；主机 OS 通过 CCB/PSP 寄存器邮箱提交命令缓冲区，而不是直接调用固件函数。Linux `ccp` 驱动在 [sev-dev.c](上游原文/linux/drivers/crypto/ccp/sev-dev.c) 中实现了这一邮箱：

- `__sev_do_cmd_locked`（L858–1000）把命令缓冲区物理地址写入 `cmdbuff_addr_lo_reg`/`cmdbuff_addr_hi_reg`（L935–936），再把 `SEV_CMDRESP_CMD` 与完成中断位写入 `cmdresp_reg`（L940–952）：

```c
iowrite32(phys_lsb, sev->io_regs + sev->vdata->cmdbuff_addr_lo_reg);
iowrite32(phys_msb, sev->io_regs + sev->vdata->cmdbuff_addr_hi_reg);
...
reg = FIELD_PREP(SEV_CMDRESP_CMD, cmd);
if (!irqs_disabled())
    reg |= SEV_CMDRESP_IOC;
iowrite32(reg, sev->io_regs + sev->vdata->cmdresp_reg);
```

- 等待完成用 `sev_wait_cmd_ioc`（L955–964）；超时会打印 `sev command %#x timed out, disabling PSP` 并把 `psp_dead = true`，后续命令直接返回 `-EBUSY`（L873–874）。错误状态从 `PSP_CMDRESP_STS` 读取并返回 `-EIO`（L968–987）。
- 命令缓冲区长度由 `sev_cmd_buffer_len` 按命令 ID 查表（L206 起，含 `SEV_CMD_INIT`、`SEV_CMD_PLATFORM_STATUS`、`SNP_*` 等）。`SEV_CMD_SNP_PLATFORM_STATUS` 返回后驱动缓存 `api_major`、`api_minor`、`build_id`（L1287–1302），并在初始化日志打印 `SEV-SNP API:%d.%d build:%d`（L1636–1637）。
- 固件更新由 `sev_update_firmware`（L2199–2250）把固件文件拷贝到连续物理页后发送 `SEV_CMD_DOWNLOAD_FIRMWARE`；对低于 1.50 的版本还会重发一次以修正 committed TCB（L2236–2241）。

AMD《SEV-SNP Firmware ABI Specification》#56860 Rev. 1.58（2025-05，下称“56860 规范”）§1.1 说明：该文档只定义 PSP 固件对 hypervisor 暴露的 SNP 命令接口，不描述硬件/固件内部实现；§3.3 说明固件版本由 major.minor.build 组成并跟踪 SVN，`TCB_VERSION` 汇总 FMC、Boot Loader、TEE（PSP OS）、SNP 固件的版本/SVN 与微码补丁级别。

### 2.2 SEV/SEV-ES/SEV-SNP 的隔离边界

- **SEV** 用每 VM 独立密钥加密 guest 内存；**SEV-ES** 进一步加密 VMSA（寄存器状态），减少 hypervisor 可观察状态。
- **SEV-SNP** 在内存加密之上引入 RMP（Reverse Map Table）记录每页归属与状态，防止 hypervisor 重映射/重放页面；并提供 VMPL（4 级虚拟机器权限级）、Guest Policy（限制调试、迁移、SMT 等）和中断/异常隔离。相关命令与状态机见 56860 规范 §4.3、§5.2、§5.3 与 §8 命令表（如 `SNP_LAUNCH_START`、`SNP_LAUNCH_UPDATE`、`SNP_LAUNCH_FINISH`、`SNP_PAGE_SET_STATE`、`SNP_GUEST_REQUEST`、`SNP_RMP_CREATE`/`SNP_RMP_INSTALL`）。
- 型号边界：公开资料中 SEV 从第一代 EPYC（Naples）引入，SEV-ES 从 Rome 引入，SEV-SNP 从 Milan（EPYC 7003）及后续代际提供；消费级 Ryzen 的 PSP 行为与服务器不同，不能仅凭“AMD CPU”推断 `/dev/sev` 可用。判定应以 `CPUID` 特性位、BIOS 设置、内核日志中 `SEV-SNP API` 版本与 `/dev/sev`/`/dev/sev-guest` 是否存在为准。

### 2.3 SEV-SNP 证明链：GHCB 请求、报告字段与 VCEK/VLEK

guest 不能直接访问 PSP，而是通过 hypervisor 转发的 guest message 请求报告。Linux UAPI [sev-guest.h](上游原文/linux/include/uapi/linux/sev-guest.h) 定义：

- `snp_report_req`（L19–28）：`user_data[64]`（放入 `REPORT_DATA`）与 `vmpl[2]`；`snp_report_resp`（L30–33）为最多 4000 字节的报告数据。
- `snp_guest_request_ioctl`（L52–70）：`msg_version`、请求/响应地址、`exitinfo2`（低 32 位固件错误码，高 32 位 VMM 错误码）；ioctl 编号 `SNP_GET_REPORT`、`SNP_GET_DERIVED_KEY`、`SNP_GET_EXT_REPORT`（L82–90）。
- GHCB 侧协议值见 [sev-common.h](上游原文/linux/arch/x86/include/asm/sev-common.h)（L19–55：`GHCB_MSR_SEV_INFO_REQ=0x002`、`GHCB_MSR_SEV_INFO_RESP=0x001`、`GHCB_MSR_CPUID_REQ=0x004` 等）。这说明 guest 与固件的交互仍由 VMM 参与，证明必须同时覆盖“启动度量”与“hypervisor 行为”。

`sev-guest` 工具在 [get-report.c](上游原文/sev-guest/src/get-report.c) 中打开 `/dev/sev-guest` 后调用 `SNP_GET_REPORT`（L287–296）或 `SNP_GET_EXT_REPORT`（L371–380）。报告字段定义在 [attestation.h](上游原文/sev-guest/include/attestation.h) L45–69：

```c
struct attestation_report {
    uint32_t version;          /* 0x000 */
    uint32_t guest_svn;        /* 0x004 */
    uint64_t policy;           /* 0x008 */
    ...
    uint8_t  measurement[48];  /* 0x090 启动度量 */
    uint8_t  host_data[32];    /* 0x0C0 启动时 hypervisor 提供 */
    uint8_t  id_key_digest[48];/* 0x0E0 所有者 ID 公钥摘要 */
    uint8_t  author_key_digest[48]; /* 0x110 作者公钥摘要 */
    ...
    union tcb_version reported_tcb; /* 0x180 */
    uint8_t  chip_id[64];      /* 0x1A0 */
    struct signature signature;/* 0x2A0 ECDSA r/s */
};
```

`report.c`（L59–100）把 `policy` 分解为调试、迁移代理、SMT、ABI 版本等位。56860 规范 §7.3 与 Table 22 说明：`REPORT_DATA` 由 guest 提供且固件不解释，可放入 guest 生成的公钥/随机数摘要以绑定通道；`MEASUREMENT` 是启动时累积的 launch digest；`ID_KEY_DIGEST`/`AUTHOR_KEY_DIGEST` 标识所有者与作者；`KEY_SEL` 字段 0 选择 VCEK、1 选择 VLEK。

**证书链**：`cert-table.c` L11–13 硬编码三个 GUID：`63da758d-...`（VCEK）、`4ab7b379-...`（ASK）、`c0b406a4-...`（ARK）；`SNP_GET_EXT_REPORT` 在报告后返回证书表。AMD LSS《SEV-SNP Attestation》公开材料给出的链为：AMD Root CA（ARK）→ AMD SEV CA（ASK）→ VCEK；VCEK 由“芯片唯一秘密 + Reported TCB（Bootloader/OS/SNP FW SVN + 微码补丁级）”派生，签名证明报告；证书可按 `chip_id` + TCB 版本从 AMD KDS 获取。56860 规范 §3.7 与 §8.30 增加 VLEK（Versioned Loaded Endorsement Key）：通过 `SNP_VLEK_LOAD` 加载由 hashstick 包装的 VLEK，供不希望逐 TCB 轮换 VCEK 的场景使用；报告中的 `ROOT_KEY_SELECT`/`KEY_SEL` 决定使用 VCEK 还是 VLEK。

核对要点：
1. 先固定信任锚（ARK/AMD 根证书需带外校验），再验证 ASK→VCEK/VLEK→报告签名；不要只信工具打印的“verified”。
2. `measurement` 必须与预期启动镜像/固件组合计算的 launch digest 相等；`id_key_digest`/`author_key_digest` 必须匹配自有 ID/Author 密钥。
3. `policy` 必须检查是否允许调试、迁移代理、SMT、旧 ABI 等；`reported_tcb` 需结合 `committed_tcb`（防回滚下限）与漏洞修复基线判断，不能只看 VCEK 签名有效。
4. `REPORT_DATA` 必须由依赖方每次请求生成并校验，防止重放旧报告；需要持久芯片绑定时再核对 `chip_id`。
5. 固件/微码升级会改变 TCB，从而改变 VCEK；KDS 证书与报告 `reported_tcb` 不匹配属于常见的“更新后校验失败”，不是必然的篡改。

### 2.4 型号与固件版本边界汇总

| 平台 | 关键版本/身份字段 | 边界与核对 |
| --- | --- | --- |
| AMD PSP / SEV-SNP | `SEV-SNP API major.minor build`（`PLATFORM_STATUS`，Linux 日志 L1636）；`TCB_VERSION` 的 FMC/Boot Loader/TEE/SNP SVN 与微码；`VLEK`/`VCEK` 选择 | 规范 #56860 Rev. 1.58 包含 VLEK；旧固件/旧内核头文件可能没有 `SNP_GET_EXT_REPORT` 或 VLEK GUID；SEV-SNP 需 Milan 及后续 EPYC/支持平台，BIOS 需开启；固件可经 `DOWNLOAD_FIRMWARE`/`SNP_COMMIT` 更新，升级后需重新记录 API build 与 TCB |
| Microsoft Pluton | Windows 11 + 支持芯片系列（页面列 AMD Ryzen 6000/7000/8000/9000 与 Ryzen AI、Intel Core Ultra 200V/Ultra Series 3、Qualcomm Snapdragon 8cx Gen 3/X/X2、NVIDIA RTX Spark N1X，2026-11-17 页面） | 固件由 Microsoft 编写，系统启动时从主板 flash 加载，并可由 Windows Update 下发新版本；使用 Rust 固件基础；版本核对依赖 Windows 设备/TPM 报告，不能由 Linux `ccp` 日志推断 |
| Google Titan / OpenTitan 类 | SoC 内/独立安全芯片 Boot ROM、固件版本、生命周期状态；OpenTitan 文档分支（页面显示 `earlgrey_1.0.0`/master） | 商用 Google Titan M/M2 固件闭源；OpenTitan 是开源硅 RoT 参考实现，不等于商用 Titan 固件；核对厂商安全公告与设备证明，不混用镜像 |

### 2.5 Pluton 与 Titan/OpenTitan 类片内信任根对照

- **Pluton**（[Microsoft 页面快照](上游原文/文档/microsoft-pluton-security-processor.html)）：SoC 内硬件安全处理器，Microsoft 设计、芯片伙伴集成，提供硬件信任根，隔离敏感加密操作；固件存于主板 flash、开机参与硬件初始化，Windows 启动时还会加载 Windows Update 下发的最新固件；固件先校验完整性并带防回滚保护。层次分硬件、Microsoft 固件、Windows 驱动/应用三层，可与独立 TPM 并存。信任锚由 Microsoft 固件更新通道控制，和 AMD PSP 由 AMD 平台固件/BIOS 更新控制的模型不同。
- **Titan / OpenTitan**（[OpenTitan 安全概览快照](上游原文/文档/opentitan-security-overview.html)）：OpenTitan 目标是厂商中立的开源硅信任根，覆盖安全启动、设备/软件证明、生命周期、固件更新、芯片身份与所有权转移；Owner 可部署自有 RoT PKI，启动度量链锚定 Owner PKI，内含 Key Manager、OTBN、Alert Handler 等；Google Titan M/M2 为闭源商用实现，公开资料只在厂商公告中，本次未取得可归档的 Titan 页面（Google 博客返回 404/429）。
- 对照结论：AMD PSP 是 CPU 内 AMD 固件组件，提供 SEV 内存加密与 SNP 远程证明接口；Pluton 是面向 Windows PC 的 SoC 内独立安全子系统，强调 Microsoft 统一固件更新与 TPM/凭据保护；Titan/OpenTitan 类芯片更接近“独立安全芯片 + 所有者 PKI”的硅信任根模型，适合作为 PSP/Pluton 的第三方所有权对照。

## 3. 检测观测与核对清单

| 核对项 | 观测信号/位置 | 通过标准 | 误报/边界 |
| --- | --- | --- | --- |
| SEV-SNP 是否启用 | Linux `dmesg` 中 `SEV-SNP API:<major>.<minor> build:<n>`；`/dev/sev`、`/dev/sev-guest` 存在；`CPUID` SNP 位 | API/build 非零、设备节点存在、guest 内可请求报告 | 未开 BIOS、嵌套虚拟化、内核未编 `CONFIG_CRYPTO_DEV_SP_PSP`/`CONFIG_SEV_GUEST` 会缺失；容器内不反映宿主 |
| PSP 命令健康 | `dmesg` 出现 `sev command ... timed out, disabling PSP` 或 `SNP ... command failed` | 无超时、无 PSP 致命错误日志；命令返回状态为 0 | 消息大小/缓冲区错误可造成单次 `-EIO`；固件更新后短暂重建 |
| SNP 报告字段 | `SNP_GET_REPORT`/`SNP_GET_EXT_REPORT` 返回的 `version`、`guest_svn`、`policy`、`measurement`、`reported_tcb`、`key_sel` | 字段与预期镜像/策略/TCB 一致；签名链校验通过 | TCB 升级后 VCEK 变化、KDS 证书未同步会报错；旧报告重放需靠 `REPORT_DATA` 排除 |
| VCEK/VLEK 证书 | 扩展报告内证书表 GUID（VCEK/ASK/ARK）或 VLEK GUID；上链到固定 AMD 根证书 | 根证书 fingerprint 固定；ASK/VCEK 证书有效期与 TCB 匹配 | 证书过期、KDS 不可达、芯片 `chip_id` 被隐私遮盖时校验策略需区分 |
| Pluton 版本与状态 | Windows 设备安全/TPM 属性、Pluton 固件版本、Windows Update 更新历史 | Windows 11 支持芯片列表内；Pluton TPM 报告与固件版本符合组织基线 | 机器可能同时存在独立 TPM；仅改名/禁用 TPM 不能证明 Pluton 固件未回滚 |
| 事件关联 | 主机审计/启动日志中 `/dev/sev-guest` 访问、证明请求频率、异常 `SNP_SET_EXT_CONFIG` 操作 | 仅授权进程周期性取报告且成功；无陌生证书覆盖 | 监控依赖内核审计与文件权限，未开启审计时无信号 |

ATT&CK：写卡时核对（与预启动/固件组件、信任根相关的 technique ID 需按当前 ATT&CK 版本核对，不在未核对时填写）。日志字段名以本机内核/Windows 版本为准。

## 4. 来源与许可

- 来源：AMDESE/sev-guest，<https://github.com/AMDESE/sev-guest>，commit `bb790bd9d65ed1e4012d7bb2b45be90c6f567e03`，库内 [上游原文/README.md](上游原文/README.md)；取得 2026-12-24；许可 Apache-2.0（`LICENSE` 随附）。选取 `include/attestation.h`、`src/cert-table.c`、`src/report.c`、`src/get-report.c`。
- 来源：Linux mainline，<https://github.com/torvalds/linux>，commit `19ccdec18fd37b0d8444f1eccf231f2e344450a2`；取得 2026-12-24；许可 GPL-2.0（`COPYING` 随附，UAPI 头带 `GPL-2.0-only WITH Linux-syscall-note`）。选取 `drivers/crypto/ccp/sev-dev.c`、`include/uapi/linux/sev-guest.h`、`arch/x86/include/asm/sev-common.h`。GPL/Apache 原件独立归档，不并入自写 MIT 内容。
- 来源：AMD《SEV Secure Nested Paging Firmware ABI Specification》，Publication #56860，Revision 1.58，May 2025，<https://www.amd.com/content/dam/amd/en/documents/developer/56860.pdf>；取得（下载核对）2026-12-24；许可为 AMD Specification Agreement（限制复制再分发，正文未归档）。本文引用 §1.1、§3.3、§3.7、§4.3、§5.2、§5.3、§7.3、§8 与 Table 22/112 的事实。
- 来源：AMD LSS《SEV-SNP Attestation》公开演示，<https://www.amd.com/content/dam/amd/en/documents/developer/lss-snp-attestation.pdf>，取得 2026-12-24；©2022 AMD，正文未归档（仅记录 URL 与版本）。
- 来源：Microsoft Learn《Microsoft Pluton security processor》，<https://learn.microsoft.com/en-us/windows/security/hardware-security/pluton/microsoft-pluton-security-processor>，页面标注更新 2026-11-17，抓取 2026-12-24；快照见 [microsoft-pluton-security-processor.html](上游原文/文档/microsoft-pluton-security-processor.html)；© Microsoft 2026，独立归档引用，不并入 MIT。
- 来源：OpenTitan Security Overview，<https://opentitan.org/book/doc/security/index.html>，抓取 2026-12-24；快照见 [opentitan-security-overview.html](上游原文/文档/opentitan-security-overview.html)；OpenTitan 项目代码 Apache-2.0（页面文档许可未显式标注），独立归档引用。Google Titan M/M2 官方页面本次未取得（404/429），相关条目只作“Titan 类”对照。
- 适用条件：仅限授权的自有 AMD SEV-SNP 测试环境与 Windows 11 设备；本文为静态/文档核对，不构成对第三方云主机或生产设备的探测步骤。
- 证据状态：来源报告。中文拆解与核对清单为本库原创补写（MIT），上游原文及官方页面按各自许可独立保存。
