# 固件与硬件安全

<!-- kb-navigation:start -->

- [代码卡/](代码卡/README.md)
- [命令卡/](命令卡/README.md)

<!-- kb-navigation:end -->

## 本方向机制专题导读（手写补充）

以下专题于 2026-12-24 新增或补充；因并行任务期间不运行全局 `generate-navigation`，先在此提供手写入口，维护者统一生成导航时会自动把有公开材料的子目录纳入上方机器块：

- [设备启动链与信任根/README.md](设备启动链与信任根/README.md)：U-Boot v2025.10 FIT 签名与必填密钥、MCUboot v2.1.0 镜像槽与防回滚、TF-A v2.13 BL2/BL31 认证链；QEMU 与自建测试密钥实验设计及熔丝/计数器/启动日志观测（R-DEEP-001，证据状态 `静态摘录`）。
- [RTOS内核安全边界/README.md](RTOS内核安全边界/README.md)：FreeRTOS v11.1.0 `heap_5`、MPU 封装 V1/V2、任务栈边界与 Zephyr v4.1 用户模式/系统调用/MCUboot 构建链；镜像符号与内存布局基线（R-DEEP-002，证据状态 `静态摘录`）。
- [嵌入式Linux配置与根文件系统.md](嵌入式Linux配置与根文件系统.md)：OpenWrt 24.10 与 Buildroot 2025.02 的 SquashFS/overlayfs、init/procd、只读根与 UCI delta/commit，附「只读挂载与包清单核对」Shell 代码卡与检测映射，与 `命令卡/固件命令卡/` 互补（R-DEEP-003，证据状态 `静态摘录`）。
- [调试与电路/README.md](调试与电路/README.md)：IEEE 1149.1 TAP、ARM ADI v5/v6 DP/AP、Secure Debug 认证边界与 OpenOCD v0.12.0 `stm32f1x.cfg` 逐段注释（R-DEEP-069，证据状态 `静态摘录`）。
- [命令卡/固件命令卡/板级总线与电平判读.md](命令卡/固件命令卡/板级总线与电平判读.md)：SPI/I2C/UART 电平与时序、CH341A 25xx 引脚与写保护、sigrok-cli 0.7.2 协议解码参数，合并 R-HW-04/06/07 共用电路前提（R-DEEP-070，证据状态 `文档核对`）。
- [芯片级攻击/README.md](芯片级攻击/README.md)：chip-off 与 PCB 逆向流程/风险（R-DEEP-071，`来源报告`）、DPA/CPA/TVLA 与 ChipWhisperer 5.7.0 代码卡（R-DEEP-072，`文档核对`）、故障注入机理与防护（R-DEEP-073，`静态摘录`）。
- [平台信任根/README.md](平台信任根/README.md)：AMD PSP/SEV-SNP 证明链（GHCB、报告、VCEK/VLEK、证书表）与 Pluton/Titan 类片上信任根对照（R-DEEP-059，证据状态 `来源报告`）。
- [TrustZone与TEE/README.md](TrustZone与TEE/README.md)：ARM TrustZone/`SCR_EL3`/TZASC/TZPC/SMC 与 Trusted Board Boot（R-DEEP-060，`静态摘录`）、OP-TEE 3.22.0 边界拆解与 QEMU virt 构建校验代码卡（R-DEEP-061，`静态摘录`）、Secure Element 与 Apple SEP/Data Protection 对照（R-DEEP-062，`来源报告`）。
- [Android启动链/README.md](Android启动链/README.md)：BootROM→ABL→AVB 2.0（VBMeta、链式分区、回滚索引）与 dm-verity 哈希树、`veritymode` 映射（R-DEEP-063，证据状态 `静态摘录`）。
- [外设接口/README.md](外设接口/README.md)：USB HID/BadUSB 与 Facedancer 描述符、按键注入前提与授权边界（R-DEEP-074，`静态摘录`）；PCIe DMA、IOMMU/VT-d 重映射、中断重映射、Thunderbolt 安全级别与授权（R-DEEP-075，`静态摘录`）。
