# 固件与硬件安全蓝队检查卡

本目录保存面向嵌入式固件、根文件系统、调试接口与硬件熔丝基线的只读蓝队检查卡。卡片只做观测与基线核对，不执行烧写、擦除或选项字节修改。

## 卡片列表

| 文件 | 用途 | 对应条目 | 证据状态 |
| --- | --- | --- | --- |
| [嵌入式Linux只读与配置核对检查卡.md](嵌入式Linux只读与配置核对检查卡.md) | OpenWrt 24.10 / Buildroot 2025.02 远端只读挂载、overlay upperdir、opkg 非 conffile 哈希、UCI 未提交变更与启动脚本核对 | B-DEEP-002（目标同名文件已由 R-DEEP-003 机制正文占用，本卡落在本目录互补） | 文档核对 |
| [调试接口与熔丝基线.md](调试接口与熔丝基线.md) | OpenOCD、ESP32 eFuse 与 STM32 RDP 只读快照与资产期望基线比对、偏差分级与写熔丝进程审计规则 | B-DEEP-003（承接 B-HW-03/04） | 文档核对 |
| [平台管理引擎基线.md](平台管理引擎基线.md) | Intel ME/CSME 与 AMD PSP 版本/CVE、更新窗口与回滚拒绝、SPI 锁/BIOS 写保护字段及合规登记 | B-DEEP-050 | 文档核对 |
| [Android启动完整性.md](Android启动完整性.md) | Bootloader 锁状态、Verified Boot 状态、vbmeta/dm-verity 校验失败日志字段与 MDM 合规基线 | B-DEEP-051 | 文档核对 |
| [更新与防回滚基线.md](更新与防回滚基线.md) | 固件版本/SVN 基线、更新包签名与证书链校验失败观测、降级回滚告警方向与变更留痕 | B-DEEP-052 | 文档核对 |
| [固件SBOM与CBOM核对.md](固件SBOM与CBOM核对.md) | CycloneDX 1.6/SPDX 2.3 字段、EMBA 2.x CBOM/加密材料输出核对、版本基线与漏洞匹配误报条件 | B-DEEP-053 | 文档核对 |
| [调试接口与Flash保护.md](调试接口与Flash保护.md) | JTAG/SWD/UART 暴露评估、调试熔丝与读保护位、SPI WP#/HOLD#、BootROM 锁定位与合规登记 | B-DEEP-054 | 文档核对 |
| [HSM与外设管控基线.md](HSM与外设管控基线.md) | HSM/SE/硬件钱包/防克隆设备认证与固件 attestation、USB 白名单、DMA/IOMMU 策略与密钥不出模块要求 | B-DEEP-055 | 文档核对 |

## 相关入口

- [固件与硬件安全](../README.md)（若父级 README 存在以父级导航为准）
- [嵌入式 Linux 配置与根文件系统机制正文](../嵌入式Linux配置与根文件系统.md)
- [固件检查卡（B-HW 系列）](../../../固件检查卡/README.md)

## 来源与许可

- 本 README 为项目自写导航说明，采用 MIT；取得时间 2026-12-24。
- 证据状态：文档核对。
