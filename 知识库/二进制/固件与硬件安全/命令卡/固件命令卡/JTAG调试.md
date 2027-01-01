# JTAG/SWD 调试与只读转储（R-HW-05）

- 服务：JTAG/SWD 片上调试、闪存只读转储与授权刷写 ｜ 端口：不适用（调试探针经 USB 或板载接口连接） ｜ 动作：枚举调试适配器、核对 OpenOCD 配置、识别目标芯片、只读内存导出，以及在已备份的测试板上执行 st-flash/OpenOCD 写入、擦除与校验 ｜ 工具：OpenOCD 0.12.0、stlink-tools 1.9.0（st-info/st-flash）、pyOCD（上游文档） ｜ 适用系统与版本：Linux x86-64（Debian/Kali 系），OpenOCD 0.12.0 与 stlink-tools 1.9.0 本机实测；pyOCD 未在本机安装，按上游文档核对 ｜ 前提：仅对自有或已获书面授权的板卡操作；先确认目标电压、SWD/JTAG 引脚和共地，避免把 5V 接入 3.3V 目标；写/擦除前必须先完成只读备份并确认可恢复；转储/固件输出到独立隔离目录 ｜ 占位符：`<ADAPTER_CFG>`、`<TARGET_CFG>`、`<OUT_FILE>`、`<BASE_ADDR>`、`<SIZE>`、`<FREQ_KHZ>`、`<PYOCD_TARGET>`、`<FW_FILE>`、`<SCRIPTS_DIR>` ｜ 证据状态：靶场实测（原卡）；文档核对（R-KALI-250 补写）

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

## 授权写入与擦除（R-KALI-250 补写）

以下命令会修改目标 Flash/选项；只在已备份、可恢复的授权测试板上执行，先记录芯片型号、Flash 大小、固件哈希和原镜像。

`st-info --chipid`
条件：ST-Link 已连接且目标供电正常，需要只读确认芯片 ID 时使用；`--flash`/`--sram` 可查容量，`--probe` 查探针/目标。
作用：读取 STM32 芯片 ID；与 `st-info --flash`/`--sram`、OpenOCD `flash info` 交叉核对，确认固件与芯片/容量匹配后再写入。

`st-flash --freq <FREQ_KHZ> write <FW_FILE> <BASE_ADDR>`
条件：已完成原始 Flash 备份与校验、确认 `<BASE_ADDR>` 属于目标 Flash 映射且固件版本匹配时使用；写操作。
作用：通过 ST-Link 把 `<FW_FILE>` 写入 `<BASE_ADDR>`；`--freq` 使用保守频率降低接线/干扰问题；写后应回读并比对哈希，失败时不要反复盲写。

`st-flash erase`
条件：仅在已备份、明确需要整片擦除的授权测试板上使用；会清除目标 Flash 内容，不是只读操作。
作用：执行批量擦除；可能同时影响选项字节/保护状态的可见性（具体取决于芯片/版本），必须先确认恢复镜像和调试/保护状态；生产板禁止。

`openocd -s <SCRIPTS_DIR> -f <ADAPTER_CFG> -f <TARGET_CFG> -c "init; reset halt; flash write_image erase <FW_FILE> <BASE_ADDR>; verify_image <FW_FILE> <BASE_ADDR>; reset; shutdown"`
条件：已确认 OpenOCD 脚本路径、适配器/目标配置、芯片/Flash 映射与备份，且授权允许写入时使用；`-s` 指定脚本搜索目录。
作用：初始化并暂停内核，擦除目标扇区后写入镜像，再用 `verify_image` 校验，最后复位；任一步失败都停止并保留日志，不要跳过 verify 或使用不匹配的 `<TARGET_CFG>`。

## 预期输出与失败分支

- 本机实测覆盖：`openocd --version`、`openocd -c "adapter list"`、OpenOCD 对 dummy 与 stlink 配置脚本的加载/初始化失败分支、`st-info --probe` 无硬件输出 `Found 0 stlink programmers`，以及 `st-flash read` 无探针时 `Couldn't find any ST-Link devices`；真实芯片的 `dump_image`、`st-flash` 成功读取和 `pyocd` 命令未在本机执行。
- `Error: open failed` 通常表示 OpenOCD 打不开调试探针或探针未被权限/驱动暴露；先检查 USB 连接、`lsusb`、udev 规则、是否被其他 OpenOCD 或 IDE 占用，以及接口脚本与目标脚本是否匹配。
- `TAP ... does not have valid IDCODE` 表示没有收到有效 TAP 响应：常见原因是目标未供电、SWDIO/SWCLK/GND 接错、目标处于低功耗或复位保持、频率过高或接口模式选错；不要据此认定芯片损坏。
- `dump_image` 失败或文件为空时，先检查 `<BASE_ADDR>` 是否属于目标内存映射、是否已执行 `halt`、探针是否在读取过程中掉线；不要把失败生成的空文件当作备份。
- `st-info --probe` 找不到探针时，`st-flash` 也会报找不到设备；确认 ST-Link 版本、USB 权限和目标板供电。pyOCD 还需要匹配的 CMSIS pack 或目标名，实际参数以本机 `pyocd --version` 与 `pyocd commander --help` 为准。
- 只读操作也可能触发看门狗、复位或固件校验；若目标有读保护（RDP/安全启动），先停止并记录状态，不要尝试擦除解除保护。
- `st-flash write`/`erase`/`flash write_image erase` 没有原始备份就执行：立即停止；写/擦除会改变目标 Flash，必须先 `st-flash read`/`dump_image` 备份并校验哈希。
- `verify_image` 失败或写入后校验和不一致：停止重试，检查 `<FW_FILE>`、`<BASE_ADDR>`、`<TARGET_CFG>`/Flash 映射、供电与接线；不要跳过 verify 或反复盲写。
- `st-flash erase` 后无法恢复：整片擦除可能清除应用/引导；确认恢复镜像、芯片型号与保护状态，生产板禁止使用。
- RDP/读保护/选项字节阻止写入：不要尝试擦除解除保护或修改选项字节；记录保护状态并按授权/厂商流程处理。
- `st-info --chipid`/`--flash` 与固件头不匹配：核对芯片型号、Flash 容量与 `<BASE_ADDR>`；错误地址/芯片配置可能导致无法启动。
- `openocd -s` 路径错误：`<SCRIPTS_DIR>` 必须包含 `interface/`、`target/` 脚本；用 `openocd -c "adapter list"` 与 `-f ... -c "init; shutdown"` 先验证脚本加载。
- 写入中断/掉电/USB 断连：可能变砖；保持供电与短线，按恢复模式重刷原始备份，并记录失败步骤。

## 对应检测观测

- 主机侧记录到 `openocd`、`st-info`、`st-flash`、`pyocd` 进程启动，USB 设备接入或权限变更，以及隔离目录内新增的二进制转储文件；这些是授权调试活动的正常痕迹，可按任务窗口关联探针序列号和样本哈希。
- 目标设备侧记录到调试接口连接、复位或暂停事件、内存访问或看门狗触发；若板卡有调试认证或锁定位，可能记录调试解锁或拒绝访问日志。
- 不应出现未授权的擦除、写入、选项字节修改或旁路读保护操作；发现此类行为应立即停止并保留日志。
- 写入/擦除审计：`st-flash write`/`erase`、OpenOCD `flash write_image erase`/`verify_image` 的命令行、目标芯片 ID/Flash 大小、固件哈希与写入时间；与只读 `read`/`dump_image` 区分，保留备份与恢复记录。
- 授权变更：记录探针序列号、目标板资产号、操作者与窗口；写后回读哈希、启动自检与保护状态，失败时保留日志并按恢复流程处理。

## 来源与许可

- 项目自行补写，MIT 许可；本机在 Kali GNU/Linux Rolling（WSL2）隔离环境中使用 OpenOCD 0.12.0、stlink-tools 1.9.0 验证了版本、适配器列表、配置脚本加载和失败分支；真实硬件转储与 pyOCD 未在本机执行。
- OpenOCD 官方文档与脚本（`https://openocd.org/`），stlink-tools 上游文档（`https://github.com/stlink-org/stlink`），pyOCD 命令参考（`https://pyocd.io/docs/command_reference.html`）；使用前核对版本和许可证。
- 卡片不包含真实板卡地址、芯片序列号、探针序列号或私有凭据；所有路径、地址、大小和输出文件均使用占位符表示。
- R-KALI-250 补写（`文档核对`）：stlink-tools 1.9.0 的 `st-info --chipid`/`--flash`/`--sram`、`st-flash --freq ... write ...`/`erase`，OpenOCD 0.12.0 的 `-s`、`flash write_image erase`、`verify_image`、`reset`/`shutdown` 语法；未连接真实 ST-Link/目标板，未执行写/擦除。取得 2027-01-02 UTC。
