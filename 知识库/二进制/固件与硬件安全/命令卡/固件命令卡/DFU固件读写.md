# USB DFU 固件备份与刷写（R-KALI-249）

服务：USB DFU 设备固件备份与刷写（通用 DFU/DfuSe 与 Atmel dfu-programmer） ｜ 端口：USB（DFU 类设备，无 IP 端口） ｜ 动作：枚举 DFU 设备、读取只读信息与备份、授权隔离设备上的擦除与刷写 ｜ 工具：`dfu-util`、`dfu-programmer` ｜ 适用系统与版本：Linux（Kali）；dfu-util 0.11 手册、dfu-programmer（含 `launch` 命令的现代版本，0.7.0+） ｜ 前提：仅自有设备、隔离实验台或书面授权设备；`erase`/`flash`/`-D` 会改写固件，操作前先备份并确认可恢复；不刷写来源或签名不明的固件 ｜ 占位符：`<VID_PID>`、`<ALT>`、`<ADDR>`、`<LENGTH>`、`<BACKUP_FILE>`、`<FW_FILE>`、`<DFU_FILE>`、`<MCU>`、`<REGISTER>`、`<HEX_FILE>`、`<PATH>`、`<SERIAL>` ｜ 证据状态：文档核对

## 设备枚举与只读信息

`dfu-util -l`
条件：确认 USB 上是否存在 DFU 设备并查看 VID:PID、路径与 altsetting 时使用；只读枚举，不改写设备。
作用：`-l`/`--list` 列出当前连接的 DFU 设备；`-v` 可增加输出。多台设备同时连接时后续命令需用 `-d <VID_PID>`（十六进制、无需 `0x`）、`-p <PATH>` 或 `-S <SERIAL>` 指定目标。
`dfu-programmer --targets`
条件：确认 dfu-programmer 支持的 Atmel MCU 名称并选择 `<MCU>` 参数时使用；只读列出。
作用：`--targets` 打印支持的芯片型号（如 AVR、AVR32、XMEGA、8051 等系列），参数须与输出一致；`--help` 显示命令用法。
`dfu-programmer <MCU> get <REGISTER>`
条件：读取 Atmel 芯片产品标识或 bootloader 版本等只读信息时使用；`<REGISTER>` 必须是有效寄存器名。
作用：`get <REGISTER>` 读取配置项，如 `product-name`、`bootloader-version`、`manufacturer`、`family`、`product-revision`、`ID1`、`ID2` 等；`get` 不是读取整片固件，缺少寄存器名会参数错误。

## dfu-util：备份与授权刷写

`dfu-util -d <VID_PID> -a <ALT> -s <ADDR>:<LENGTH> -U <BACKUP_FILE>`
条件：在授权设备上通过 DFU upload 读取固件或指定区间作备份时使用；只读设备、写备份文件，DfuSe 设备上传需在 `-s` 中给出地址与长度。
作用：`-d` 选择设备 VID:PID，`-a` 选择接口 altsetting，`-s <ADDR>:<LENGTH>` 指定 DfuSe 上传地址与长度，`-U/--upload` 将读取内容写入 `<BACKUP_FILE>`；`-R` 可在完成后复位。
`dfu-util -d <VID_PID> -a <ALT> -s <ADDR>:leave -D <FW_FILE>`
条件：仅在授权隔离设备或可恢复实验台刷写原始二进制固件到指定地址并让设备退出 DFU 时使用；先完成备份并核对 `<FW_FILE>` 哈希、地址与设备型号。
作用：`-D/--download` 将 `<FW_FILE>` 写入设备，`-s <ADDR>:leave` 指定 DfuSe 目标地址并在完成后请求离开 DFU 模式，`-R` 可发送 USB reset；写入前确认地址不覆盖 bootloader 或只读区。
`dfu-util -d <VID_PID> -D <DFU_FILE>`
条件：使用厂商提供的 DfuSe `.dfu` 镜像且文件自带地址信息时使用；仍仅限授权隔离设备并先做备份。
作用：`-D` 下载 `.dfu` 文件；按 dfu-util 手册，下载 DfuSe `.dfu` 文件时不要使用 `-s/--dfuse-address`；`-w` 可等待匹配设备出现，`-e` 仅请求切到 DFU 模式后立即退出。

## dfu-programmer：Atmel 擦除与刷写

`dfu-programmer <MCU> dump --force > <BACKUP_FILE>`
条件：授权 Atmel 设备且 bootloader 未限制读取时，尝试把 Flash 导出为 Intel HEX 备份；受保护设备可能无法读取，需用外部编程器或厂商工具备份。
作用：`dump [--force] [--bin] [flash|--user|--eeprom]` 输出非空页 ihex 到 stdout（`--force` 输出整片、`--bin` 输出二进制）；shell 重定向写入 `<BACKUP_FILE>`。
`dfu-programmer <MCU> erase`
条件：仅在授权隔离设备、已完成备份并确需清空芯片后刷写新固件时使用；会清空 Flash，AT90/ATmega 类芯片通常必须先擦除再 flash。
作用：`erase [--force]` 擦除 Flash；若芯片已是空片，程序提示 `Chip already blank, to force erase use --force.`，确认已备份后再使用 `--force`。
`dfu-programmer <MCU> flash <HEX_FILE>`
条件：仅在授权隔离设备上用 Intel HEX（ihex）固件刷写时使用；先执行 `erase`，核对固件来源、版本与哈希。
作用：`flash [--force] [--user|--eeprom] [--validate-first] <HEX_FILE>` 将 ihex 文件写入 Flash，写入后默认回读校验；输入须为 ihex 格式（或 stdin），不是任意 raw bin；`--validate-first` 可先校验当前内容是否已一致。
`dfu-programmer <MCU> launch`
条件：擦除、刷写和校验完成后，需要复位启动应用时使用；旧文档中的 `start` 命令自 0.7.0 起由 `launch` 取代。
作用：`launch` 复位芯片并启动应用；`--no-reset` 可不经复位直接跳转至程序起始地址。

## 预期输出与失败分支

- `dfu-util -l` 有设备时列出 `Found DFU: [<VID_PID>] ...` 及 `alt`、`name`、`serial` 等；列表为空或提示无可用 DFU 设备时，检查 USB 线、设备是否处于 DFU 模式、驱动/udev 权限以及是否被其他进程占用。多台设备匹配时工具会要求用 `-d`/`-p` 指定目标。
- `dfu-util` 上传/下载中设备断开、VID:PID 或 altsetting 不匹配、权限不足、`.dfu` 文件与 `-s` 混用、DfuSe 原始二进制缺少地址时命令失败并返回非 0；先用 `-l` 与 `-v` 核对参数后再重试。
- `dfu-programmer` 目标不在 `--targets`、设备未进入 DFU 模式、型号不匹配或读取配置失败时返回错误；`get` 缺少或写错 `<REGISTER>` 会报参数错误。
- `dfu-programmer dump` 可能受芯片安全策略限制无法导出固件；不要据此断言无法备份，改用外部编程器或可恢复的测试镜像。
- `dfu-programmer flash` 只接受 ihex 文件；文件格式错误或写入后校验不一致时返回错误。刷错固件可能使设备无法启动，需通过 DFU 重刷或 JTAG/ISP 恢复。
- `erase` 会清空 Flash，`launch` 会复位设备；确认备份与固件匹配后再执行。恢复前保留设备型号、Bootloader 版本、备份哈希与刷写前后版本信息。

## 判读要点

- `dfu-util` 面向通用 USB DFU 与 DfuSe 设备，支持列表、上传备份、原始二进制按地址下载及 `.dfu` 文件下载；`dfu-programmer` 面向 Atmel AVR/XMEGA/AVR32/8051，一次只执行一个命令，通常先 `erase` 再 `flash`，写入为 Intel HEX。
- 读取配置信息使用 `dfu-programmer <MCU> get <REGISTER>`（`get` 不是读取整片固件）；`dfu-programmer ... start` 已过时，现代文档使用 `launch`。`dfu-util -U` 在 DfuSe 设备上应通过 `-s <ADDR>:<LENGTH>` 指定上传范围，`-D <DFU_FILE>` 下载 `.dfu` 文件时不要加 `-s`。
- 先备份再刷写：确认设备当前固件可恢复、记录 Bootloader/版本与保护状态；禁止刷写来源不明或未核对哈希的固件。若设备启用了安全/读保护，`dump` 可能失败，不能把“无法读取”当作“无固件”。
- 刷写与擦除属于高风险维护操作，仅在自有隔离设备或有授权且可恢复的实验台执行；结束后核对启动、版本与哈希，并清理工作文件中的敏感固件副本。

## 对应检测观测

- USB 与端点审计：`dfu-util`/`dfu-programmer` 进程与命令行（重点含 `erase`/`flash`/`-D`）、USB 设备接入/断开事件、`dmesg` 或 Windows 设备日志、固件文件读取与备份文件创建；将事件与设备资产台账和变更窗口关联。
- 设备状态：刷写前后 Bootloader 版本、产品标识、Flash 哈希或安全锁状态变化；出现非维护窗口的 DFU 模式接入、异常固件版本或读保护状态变化时应核查，正常厂商升级也会产生类似事件，需结合授权记录判断。
- 网络：离线 USB 操作本身不产生目标网络流量；若刷写后的设备连网出现新服务或异常外联，应结合设备侧日志与网络检测另行观察。
- 数据保护：固件镜像与备份可能包含密钥、证书、序列号和专有代码；按敏感材料限制访问、记录哈希、测试后清理副本，不提交二进制固件或真实设备标识。

## 相关

- [Flash提取.md](Flash提取.md)、[JTAG调试.md](JTAG调试.md)、[固件命令卡索引](README.md)。
- [命令卡目录](../README.md)、[固件与硬件安全总览](../../README.md)。
- 命令卡格式与边界见 [数据契约](../../../../../项目文档/数据契约.md)。

## 来源与许可

- 项目自行补写，MIT 许可。
- 来源：`dfu-util(1)` 与官方手册页（dfu-util 0.11 / Debian 0.11-1），<https://dfu-util.sourceforge.net/dfu-util.1.html>、<https://manpages.debian.org/bookworm/dfu-util/dfu-util.1.en.html>；取得 2026-12-26；许可 GPL-2.0-or-later（仅核对参数、示例与限制，未复制代码）。
- 来源：dfu-programmer 官方文档与仓库（dfu-programmer），<https://github.com/dfu-programmer/dfu-programmer>、<https://dfu-programmer.github.io/>，固定提交 `d1087217426ed5ad7769dd2f2a84bd3c190ed6c1`；取得 2026-12-26；许可 GPL-2.0-or-later（仅核对命令、选项与输出行为，未复制代码）。
- 证据状态：文档核对；未连接真实 DFU 设备，未执行擦除、刷写或固件导出。
