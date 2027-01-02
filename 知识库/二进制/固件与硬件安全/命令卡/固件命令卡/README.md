# 固件命令卡

本目录收录固件提取、文件系统解包、串口观察、凭据检索、跨架构模拟和更新包签名验证的短命令。卡片面向授权固件分析或自有设备调试，命令以识别、提取、只读检查和离线验证为主；授权隔离设备上的固件擦除/刷写仅限 DFU固件读写卡并在备份与可恢复前提下进行。提取产物可能含口令、私钥和云凭据，应放在专用隔离目录并按敏感材料管理。

| 编号 | 命令卡 | 主题 |
| --- | --- | --- |
| R-HW-01 | [binwalk提取.md](binwalk提取.md) | 固件签名扫描、偏移识别与自动提取 |
| R-HW-02 | [固件解析工具.md](固件解析工具.md) | unblob 复合镜像分解、chunk 比例与 firmware-mod-kit 备份重建 |
| R-HW-03 | [文件系统解包.md](文件系统解包.md) | SquashFS、JFFS2、UBI 与 ZIP 的解包工具选择；`sasquatch` 变体、`ubidump` 展开与 `mksquashfs` 复包（R-KALI-245 补写） |
| R-HW-03 | [文件系统解包.md](文件系统解包.md) | SquashFS、JFFS2、UBI 与 ZIP 的解包工具选择 |
| R-KALI-247 | [ESP32 Flash读写.md](ESP32%20Flash读写.md) | esptool 5.7：chip-id/flash-id、read-flash 备份、write-flash 与 eFuse summary |
| R-KALI-251 | [固件自动化扫描.md](固件自动化扫描.md) | firmwalker 线索扫描与 EMBA v2.0.6 固件组件/SBOM/漏洞报告 |
| R-HW-04 | [UART连接.md](UART连接.md) | 串口参数、screen/minicom 连接与日志记录 |
| R-HW-05 | [JTAG调试.md](JTAG调试.md) | OpenOCD 适配器、TAP 检查、内存读取与 ST-Link 调试；st-info/st-flash 写入、擦除与 OpenOCD 校验（R-KALI-250 补写） |
| R-HW-06 | [Flash提取.md](Flash提取.md) | SPI Flash 识别、CH341A 备份校验与写保护 |
| R-HW-07 | [逻辑分析仪.md](逻辑分析仪.md) | sigrok-cli 采样、触发配置与协议解码 |
| R-HW-08 | [UEFI检查.md](UEFI检查.md) | UEFI 卷解析、uefi-firmware-parser/CHIPSEC 解码与只读检查 |
| R-HW-09 | [凭据搜索.md](凭据搜索.md) | 解包目录和镜像中的凭据、私钥与证书线索 |
| R-HW-10 | [qemu-user.md](qemu-user.md) | 跨架构 ELF 模拟、sysroot、strace 与 gdb-multiarch |
| R-HW-11 | [固件仿真.md](固件仿真.md) | QEMU/OVMF 启动、虚拟网络与 FirmAE/Firmadyne 流程 |
| R-HW-12 | [管理面测试.md](管理面测试.md) | 管理面板识别、目录枚举、登录测试与版本漏洞检索 |
| R-HW-13 | [签名与更新.md](签名与更新.md) | 更新包哈希、RSA/ECDSA/CMS 验签与版本降级检查 |
| R-DEEP-070 | [板级总线与电平判读.md](板级总线与电平判读.md) | SPI/I2C/UART 电平与时序、CH341A 25xx 引脚/写保护、sigrok-cli 解码参数（合并 R-HW-04/06/07 共用电路前提） |
| R-DEEP-055 | [CHIPSEC平台检查.md](CHIPSEC平台检查.md) | CHIPSEC 1.13.16 `common.smm`/`smm_dma`/`smm_lock`/`spi_lock`/`bios_wp`/`secureboot.variables` 逐模块判读、`intelmetool -b` 与失败分支 |
| R-KALI-249 | [DFU固件读写.md](DFU固件读写.md) | `dfu-util` 枚举/上传备份/授权下载、`dfu-programmer` 只读信息/擦除/刷写/启动（文档核对） |

## 判读要点

- 先确认格式和架构，再选工具：`file` 只能看外层，`binwalk` 用于查找嵌入偏移；`qemu-arm`、`qemu-aarch64`、`qemu-mipsel` 必须与 ELF 架构匹配。
- 解包工具存在格式边界：`unsquashfs`/`7z` 适合 SquashFS，jefferson 对部分新镜像可能报 CRC/属性兼容错误，UBI 需要 `python3-lzo`；失败后保留原始切片并记录错误，不要把空目录当成空文件系统。
- `sasquatch` 需以 squashfs-tools 4.3 补丁构建，`ubidump` 用 `-s/--savedir` 而非 `-r/-o`；`mksquashfs -noappend` 复包只用于验证副本，三者都只处理授权镜像。
- 签名验证的可信根必须来自设备厂商或独立核对的证书指纹；`Verified OK` 只说明与所给公钥匹配，拒绝降级和防回滚还需比较版本、签发时间和计数器。
- 串口先核对设备节点、波特率和电平，再使用 screen/minicom/picocom；本机以虚拟 PTY 验证了参数设置和日志捕获，真实硬件需结合板卡资料确认引脚。
- 复合镜像先看 unblob 的 chunk 表与识别比例：未知头、多个文件系统或压缩层要保留 offset 与切片，再逐层解包；`firmware-mod-kit` 的备份/重建流程需在可回滚副本中执行，不能直接刷写设备。
- UEFI 解析优先在副本目录读取，`chipsec_util uefi decode` 会在输入镜像同目录写报告；`chipsec_main` 在无驱动或未识别平台上的 `NOT APPLICABLE`/跳过输出不等于安全结论，真实平台检查需授权、驱动与平台资料。
- 调试与编程器先离线核对连接和版本：OpenOCD 的 `dummy` 适配器可验证配置解析和失败分支，ST-Link/真实 TAP 需硬件与正确接线；CH341A 操作前确认 25xx 引脚、3.3V/1.8V 电平和写保护，真实芯片先做两次读取与哈希对照，dummy 模拟器跨进程不保留写入状态。
- 逻辑分析仪先核对被测信号电压、采样率和触发条件；`sigrok-cli --scan` 找不到硬件或采样率不足会导致解码失败，PulseView 与真实 `fx2lafw` 采集需按本地安装和接线核对。
- 板级总线与电平判读的共用前提见 [板级总线与电平判读.md](板级总线与电平判读.md)：共地先于信号、电平匹配先于接线、采样率匹配总线速率、写保护与供电核对先于任何写入；CH341A 黑板 5 V 输出风险见上游 `ch341ab.rst`。
- QEMU/OVMF 启动使用 pflash 成对挂载 4M 代码与可写变量副本；`-bios` 对 4M OVMF 会报错，虚拟网络应保持隔离并检查内核网络驱动。FirmAE/Firmadyne 仅在上游依赖和授权环境就绪后使用，缺 root、依赖或镜像格式不支持时会提前失败。
- esptool v5 使用 `chip-id`/`flash-id`/`read-flash`/`write-flash` 连字符子命令，`-p`/`-c` 在子命令前；写入前必须完成 Flash 备份与校验，eFuse 写入不可逆，本卡只做 summary。
- firmwalker 原始仓库当前不可访问，使用归档副本前核对脚本/哈希并检查可选 Shodan 外联；EMBA 的 `-l` 是日志/报告目录，`-p` 是 profile，报告含敏感路径/凭据，需隔离运行与脱敏。
- 管理面识别先做低请求量的服务和版本确认，再在授权窗口内做目录枚举与登录测试；软 404、401/403 响应和设备负载要结合响应长度、标题、日志和锁定策略判读，版本漏洞检索命中需核对受影响组件与利用前提。

## 相关导航

- [二进制导航](../../../README.md)
- [操作命令卡](../../../操作命令卡/README.md)
- [CTF 跨架构命令卡](../../../漏洞利用与开发/CTF命令卡/跨架构.md)
- [QEMU 资料](../../../../云与容器/虚拟化安全/CTF-Wiki/QEMU/README.md)
- [数据契约](../../../../../项目文档/数据契约.md)
- [RED-HANDOFF](../../../../../RED-HANDOFF.md)

<!-- kb-navigation:start -->

- [DFU固件读写.md](DFU固件读写.md)
- [ESP32 Flash读写.md](ESP32%20Flash读写.md)
- [Flash提取.md](Flash提取.md)
- [JTAG调试.md](JTAG调试.md)
- [UART连接.md](UART连接.md)
- [UEFI检查.md](UEFI检查.md)
- [binwalk提取.md](binwalk提取.md)
- [qemu-user.md](qemu-user.md)
- [凭据搜索.md](凭据搜索.md)
- [固件仿真.md](固件仿真.md)
- [固件自动化扫描.md](固件自动化扫描.md)
- [固件解析工具.md](固件解析工具.md)
- [文件系统解包.md](文件系统解包.md)
- [签名与更新.md](签名与更新.md)
- [管理面测试.md](管理面测试.md)
- [逻辑分析仪.md](逻辑分析仪.md)

<!-- kb-navigation:end -->
