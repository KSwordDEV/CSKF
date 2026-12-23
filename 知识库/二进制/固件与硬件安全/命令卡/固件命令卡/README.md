# 固件命令卡

本目录收录固件提取、文件系统解包、串口观察、凭据检索、跨架构模拟和更新包签名验证的短命令。卡片面向授权固件分析或自有设备调试，命令只做识别、提取、只读检查和离线验证；提取产物可能含口令、私钥和云凭据，应放在专用隔离目录并按敏感材料管理。

| 编号 | 命令卡 | 主题 |
| --- | --- | --- |
| R-HW-01 | [binwalk提取.md](binwalk提取.md) | 固件签名扫描、偏移识别与自动提取 |
| R-HW-02 | [固件解析工具.md](固件解析工具.md) | unblob 复合镜像分解、chunk 比例与 firmware-mod-kit 备份重建 |
| R-HW-03 | [文件系统解包.md](文件系统解包.md) | SquashFS、JFFS2、UBI 与 ZIP 的解包工具选择 |
| R-HW-04 | [UART连接.md](UART连接.md) | 串口参数、screen/minicom 连接与日志记录 |
| R-HW-08 | [UEFI检查.md](UEFI检查.md) | UEFI 卷解析、uefi-firmware-parser/CHIPSEC 解码与只读检查 |
| R-HW-09 | [凭据搜索.md](凭据搜索.md) | 解包目录和镜像中的凭据、私钥与证书线索 |
| R-HW-10 | [qemu-user.md](qemu-user.md) | 跨架构 ELF 模拟、sysroot、strace 与 gdb-multiarch |
| R-HW-13 | [签名与更新.md](签名与更新.md) | 更新包哈希、RSA/ECDSA/CMS 验签与版本降级检查 |

## 判读要点

- 先确认格式和架构，再选工具：`file` 只能看外层，`binwalk` 用于查找嵌入偏移；`qemu-arm`、`qemu-aarch64`、`qemu-mipsel` 必须与 ELF 架构匹配。
- 解包工具存在格式边界：`unsquashfs`/`7z` 适合 SquashFS，jefferson 对部分新镜像可能报 CRC/属性兼容错误，UBI 需要 `python3-lzo`；失败后保留原始切片并记录错误，不要把空目录当成空文件系统。
- 签名验证的可信根必须来自设备厂商或独立核对的证书指纹；`Verified OK` 只说明与所给公钥匹配，拒绝降级和防回滚还需比较版本、签发时间和计数器。
- 串口先核对设备节点、波特率和电平，再使用 screen/minicom/picocom；本机以虚拟 PTY 验证了参数设置和日志捕获，真实硬件需结合板卡资料确认引脚。
- 复合镜像先看 unblob 的 chunk 表与识别比例：未知头、多个文件系统或压缩层要保留 offset 与切片，再逐层解包；`firmware-mod-kit` 的备份/重建流程需在可回滚副本中执行，不能直接刷写设备。
- UEFI 解析优先在副本目录读取，`chipsec_util uefi decode` 会在输入镜像同目录写报告；`chipsec_main` 在无驱动或未识别平台上的 `NOT APPLICABLE`/跳过输出不等于安全结论，真实平台检查需授权、驱动与平台资料。

## 相关导航

- [二进制导航](../../../README.md)
- [操作命令卡](../../../操作命令卡/README.md)
- [CTF 跨架构命令卡](../../../漏洞利用与开发/CTF命令卡/跨架构.md)
- [QEMU 资料](../../../../云与容器/虚拟化安全/CTF-Wiki/QEMU/README.md)
- [数据契约](../../../../../项目文档/数据契约.md)
- [RED-HANDOFF](../../../../../RED-HANDOFF.md)
