# JTAG/SWD 调试与只读转储（R-HW-05）

- 服务：JTAG/SWD 片上调试与闪存只读转储 ｜ 端口：不适用（调试探针经 USB 或板载接口连接） ｜ 动作：枚举调试适配器、核对 OpenOCD 配置、识别目标芯片并执行只读内存导出 ｜ 工具：OpenOCD 0.12.0、stlink-tools 1.9.0（st-info/st-flash）、pyOCD（上游文档） ｜ 适用系统与版本：Linux x86-64（Debian/Kali 系），OpenOCD 0.12.0 与 stlink-tools 1.9.0 本机实测；pyOCD 未在本机安装，按上游文档核对 ｜ 前提：仅对自有或已获书面授权的板卡操作；先确认目标电压、SWD/JTAG 引脚和共地，避免把 5V 接入 3.3V 目标；转储输出到独立隔离目录 ｜ 占位符：`<ADAPTER_CFG>`、`<TARGET_CFG>`、`<OUT_FILE>`、`<BASE_ADDR>`、`<SIZE>`、`<FREQ_KHZ>`、`<PYOCD_TARGET>` ｜ 证据状态：靶场实测

## 适配器与配置核对

`openocd --version`
条件：首次使用或需要记录工具版本时执行；本机在 Kali GNU/Linux Rolling（WSL2）中运行。
作用：输出 `Open On-Chip Debugger 0.12.0`；不同版本支持的接口配置脚本、传输层和命令可能不同，写报告前记录版本。

`openocd -c "adapter list"`
条件：需要确认当前安装支持的调试适配器类型与脚本名称时执行；无需连接硬件。
作用：本机列出 parport、dummy、ftdi、jlink 等适配器；具体适配器型号仍应以实际接口配置脚本和板卡资料核对。

`openocd -f interface/dummy.cfg -f target/stm32f1x.cfg -c "init; shutdown"`
条件：离线检查 OpenOCD 脚本搜索路径、接口与目标脚本能否被加载时执行；dummy 适配器不连接真实芯片。
作用：本机成功加载脚本并进入 TAP 探测，输出 `TAP stm32f1x.cpu does not have valid IDCODE (idcode=0x0)` 与 `Error: double-check your JTAG setup (interface, speed, ...)`；这是无真实链路的预期结果，可作为配置路径核对，不代表目标芯片存在。

`openocd -f <ADAPTER_CFG> -f <TARGET_CFG> -c "init; shutdown"`
条件：调试探针已连接且目标板供电、电平匹配时执行；`<ADAPTER_CFG>` 例如 `interface/stlink.cfg`，`<TARGET_CFG>` 例如 `target/stm32f1x.cfg`，需按实际芯片选择。
作用：本机在无 ST-Link 硬件时运行 `interface/stlink.cfg` 与 `target/stm32f1x.cfg`，输出 `Info : auto-selecting first available session transport "hla_swd"` 后报 `Error: open failed`；有硬件时应继续识别 CPU 与 IDCODE，若仍报错先检查接线、供电、频率和芯片脚本。

## 芯片识别与只读转储

`openocd -f <ADAPTER_CFG> -f <TARGET_CFG> -c "init; halt; dump_image <OUT_FILE> <BASE_ADDR> <SIZE>; shutdown"`
条件：已得到授权且已用短会话确认过芯片识别正常；`<BASE_ADDR>` 与 `<SIZE>` 按芯片 flash 或 RAM 映射设置，`<OUT_FILE>` 写入隔离目录；该命令只读内存，不包含擦除或写入。
作用：通过 OpenOCD 导出指定地址范围的内存到 `<OUT_FILE>`；本机无硬件时同一连接路径在 `init` 阶段报 `Error: open failed`，未能产生转储。真实板卡上应先核对芯片型号，再执行全量或分区转储，并对转储做哈希保存。

`st-info --probe`
条件：使用 ST-Link 系探针、需要独立于 OpenOCD 确认探针和目标芯片时执行；本机未连接 ST-Link。
作用：本机输出 `Found 0 stlink programmers`；连接硬件后通常显示探针序列号、目标型号以及 flash/SRAM 容量等信息，用于交叉核对 OpenOCD 的芯片识别结果。`st-info --chipid`、`st-info --flash`、`st-info --sram` 可按同一连接参数补充查询。

`st-flash --freq <FREQ_KHZ> read <OUT_FILE> <BASE_ADDR> <SIZE>`
条件：已确认 `st-info --probe` 能识别探针，且只做只读备份时执行；`<FREQ_KHZ>` 先取保守值如 1000，`<OUT_FILE>` 输出到隔离目录。
作用：通过 stlink-tools 从指定地址读取 flash 到文件；本机无探针时输出 `Couldn't find any ST-Link devices`，未生成文件。读取成功后用 `st-flash` 回读或 `sha256sum` 记录哈希；写入、擦除和选项字节修改不属于本卡只读流程。

`pyocd list`
条件：已安装 pyOCD 且需要列出 CMSIS-DAP/ST-Link 探针与目标时执行；本机未安装 pyOCD，此命令按上游文档记录。
作用：列出可用探针、目标芯片和板卡；若列表为空，先检查 USB 权限、探针驱动和供电，再继续调试。

`pyocd commander -t <PYOCD_TARGET> -c "reset halt" -c "savemem <BASE_ADDR> <SIZE> <OUT_FILE>"`
条件：pyOCD 已安装且 `pyocd list` 能识别探针与目标时执行；`<PYOCD_TARGET>` 用 `pyocd list --targets` 的结果填写，`<OUT_FILE>` 写入隔离目录；本机未安装 pyOCD，命令按上游 commander 文档核对。
作用：连接目标、复位后暂停内核，并用 `savemem` 只读保存指定地址范围的内存；上游文档给出 `pyocd cmd --target ... -c "reset halt" -c "savemem ..."` 的等价形式。若出现找不到目标或连接失败，应先核对探针、目标算法、供电和芯片脚本。

## 预期输出与失败分支

- 本机实测覆盖：`openocd --version`、`openocd -c "adapter list"`、OpenOCD 对 dummy 与 stlink 配置脚本的加载/初始化失败分支、`st-info --probe` 无硬件输出 `Found 0 stlink programmers`，以及 `st-flash read` 无探针时 `Couldn't find any ST-Link devices`；真实芯片的 `dump_image`、`st-flash` 成功读取和 `pyocd` 命令未在本机执行。
- `Error: open failed` 通常表示 OpenOCD 打不开调试探针或探针未被权限/驱动暴露；先检查 USB 连接、`lsusb`、udev 规则、是否被其他 OpenOCD 或 IDE 占用，以及接口脚本与目标脚本是否匹配。
- `TAP ... does not have valid IDCODE` 表示没有收到有效 TAP 响应：常见原因是目标未供电、SWDIO/SWCLK/GND 接错、目标处于低功耗或复位保持、频率过高或接口模式选错；不要据此认定芯片损坏。
- `dump_image` 失败或文件为空时，先检查 `<BASE_ADDR>` 是否属于目标内存映射、是否已执行 `halt`、探针是否在读取过程中掉线；不要把失败生成的空文件当作备份。
- `st-info --probe` 找不到探针时，`st-flash` 也会报找不到设备；确认 ST-Link 版本、USB 权限和目标板供电。pyOCD 还需要匹配的 CMSIS pack 或目标名，实际参数以本机 `pyocd --version` 与 `pyocd commander --help` 为准。
- 只读操作也可能触发看门狗、复位或固件校验；若目标有读保护（RDP/安全启动），先停止并记录状态，不要尝试擦除解除保护。

## 对应检测观测

- 主机侧记录到 `openocd`、`st-info`、`st-flash`、`pyocd` 进程启动，USB 设备接入或权限变更，以及隔离目录内新增的二进制转储文件；这些是授权调试活动的正常痕迹，可按任务窗口关联探针序列号和样本哈希。
- 目标设备侧记录到调试接口连接、复位或暂停事件、内存访问或看门狗触发；若板卡有调试认证或锁定位，可能记录调试解锁或拒绝访问日志。
- 不应出现未授权的擦除、写入、选项字节修改或旁路读保护操作；发现此类行为应立即停止并保留日志。

## 来源与许可

- 项目自行补写，MIT 许可；本机在 Kali GNU/Linux Rolling（WSL2）隔离环境中使用 OpenOCD 0.12.0、stlink-tools 1.9.0 验证了版本、适配器列表、配置脚本加载和失败分支；真实硬件转储与 pyOCD 未在本机执行。
- OpenOCD 官方文档与脚本（`https://openocd.org/`），stlink-tools 上游文档（`https://github.com/stlink-org/stlink`），pyOCD 命令参考（`https://pyocd.io/docs/command_reference.html`）；使用前核对版本和许可证。
- 卡片不包含真实板卡地址、芯片序列号、探针序列号或私有凭据；所有路径、地址、大小和输出文件均使用占位符表示。
