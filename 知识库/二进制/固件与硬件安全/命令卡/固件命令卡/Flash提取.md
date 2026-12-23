# SPI Flash 备份、校验与写保护（R-HW-06）

- 服务：SPI Flash 芯片读写与 CH341A 备份 ｜ 端口：不适用（CH341A 经 USB 连接，目标为板载或夹具上的 SPI Flash） ｜ 动作：识别 programmer 与芯片、只读备份、校验哈希、查看写保护并执行受控写入或擦除 ｜ 工具：flashrom v1.8.0、CH341A（`ch341a_spi` programmer）、dummy 模拟 programmer ｜ 适用系统与版本：Linux x86-64（Debian/Kali 系），flashrom v1.8.0 本机实测；真实 CH341A 与目标芯片未连接活体硬件 ｜ 前提：仅对自有或已获书面授权的设备操作；目标板断电、确认 25xx 引脚和电压；写入/擦除前必须保留完整原始备份并确认设备型号与容量 ｜ 占位符：`<CHIP_MODEL>`、`<BACKUP_FILE>`、`<BACKUP_FILE_2>`、`<IMAGE_FILE>`、`<SPI_DEV>`、`<WP_RANGE>` ｜ 证据状态：靶场实测

## programmer 与芯片识别

`flashrom --version`
条件：首次使用或需要记录工具版本时执行；本机在 Kali GNU/Linux Rolling（WSL2）中运行。
作用：本机输出 `flashrom v1.8.0`；不同版本的 programmer、芯片表和保护命令可能不同，写报告时应记录版本。

`flashrom -L`
条件：需要确认当前版本是否支持 CH341A、dummy、linux_spi 等 programmer 以及目标芯片型号时执行。
作用：本机列出 programmer，并在 `Supported USB devices for the ch341a_spi programmer` 下显示 `Winchiphead (WCH) CH341A 1a86:5512 OK`；dummy programmer 可用于离线演练读写流程，不接触真实芯片。

`flashrom -p ch341a_spi -r <BACKUP_FILE>`
条件：CH341A 已连接、目标板已断电且 25xx 芯片电压与编程器匹配时执行；`<BACKUP_FILE>` 写入隔离目录；本机未连接真实 CH341A。
作用：读取芯片内容到 `<BACKUP_FILE>`；本机无硬件时输出 `Couldn't open device 1a86:5512.` 与 `Error: Programmer initialization failed.`。连接硬件后应先做两次完整读取并比较哈希，确认稳定后再进行后续写入或分析。

`flashrom -p dummy:emulate=<CHIP_MODEL> -r <BACKUP_FILE>`
条件：没有真实硬件、需要演练读取与输出格式时执行；`<CHIP_MODEL>` 从 `flashrom -L` 的 dummy 支持列表选取；本机验证了 16 MiB SPI 芯片模拟。
作用：本机输出 `Found ... flash chip ... (16384 kB, SPI) on dummy.` 与 `Reading flash... done.`，生成 16,777,216 字节文件；该文件是模拟器内容，不代表任何真实设备数据。

`flashrom -p linux_spi:dev=<SPI_DEV> -r <BACKUP_FILE>`
条件：Linux 主机暴露了 SPI 控制器设备节点且已获授权时执行；`<SPI_DEV>` 例如 `/dev/spidev0.0`，本机未连接真实 SPI 设备，按 upstream 文档记录。
作用：通过 Linux SPI 控制器读取 Flash；不同主板和内核的节点名、时钟频率与权限不同，路径错误或控制器不支持时会初始化失败。

## 备份、校验与受控写入

`flashrom -p dummy:emulate=<CHIP_MODEL> -r <BACKUP_FILE_2>`
条件：需要把第二次读取与第一次读取对照、演练确定性备份时执行；真实设备上也应重复读取两次。
作用：生成第二份模拟读取文件；随后用 `sha256sum` 比较两份备份，哈希一致才说明读取过程稳定。

`sha256sum <BACKUP_FILE> <BACKUP_FILE_2>`
条件：两次完整读取完成后执行；本机对模拟读取产物执行哈希对照。
作用：输出两个哈希值；不一致时应重新检查编程器连接、芯片电压、接触和容量，不要继续写入或把不一致文件作为恢复备份。

`dd if=/dev/zero of=<IMAGE_FILE> bs=1M count=16 status=none`
条件：仅在本地 dummy 演练中需要生成与 16 MiB 模拟芯片容量一致的测试镜像时执行；真实芯片不得用此命令生成写入内容。
作用：生成本机验证用的 16 MiB 全零镜像；之后用 `flashrom -w` 写入模拟芯片时，文件大小必须与 `<CHIP_MODEL>` 容量一致，否则会出现 `Image size ... doesn't match the expected size ...`。

`flashrom -p dummy:emulate=<CHIP_MODEL> -w <IMAGE_FILE>`
条件：仅用于本地 dummy 演练或已获授权且完成备份的真实芯片；写入前再次确认 `<IMAGE_FILE>` 大小等于芯片容量。
作用：本机对 16 MiB 模拟芯片输出 `Updating flash chip contents... Erase/write done from 0 to ffffff`，随后自动校验显示 `Verifying flash... VERIFIED.`；本机用 8 字节文件验证了尺寸不匹配失败分支。

`flashrom -p dummy:emulate=<CHIP_MODEL> -v <IMAGE_FILE>`
条件：需要验证当前闪存内容是否与镜像一致时执行；本机用独立进程验证 dummy 模拟器的复位行为。
作用：本机单独执行 `-v` 时输出 `Verifying flash... FAILED at 0x00000000! Expected=0x00, Found=0xff...`；原因是 dummy 模拟器每次进程启动从头模拟，不保留上一次写入状态，并非编程器坏块。真实芯片应在同一芯片状态下单独复核，并记录失败偏移和字节数。

`flashrom -p dummy:emulate=<CHIP_MODEL> -E`
条件：仅用于本地演练或已获明确授权的擦除操作；真实芯片执行前必须确认已有可恢复备份且不会触发设备变砖。
作用：本机输出 `Erase/write done from 0 to ffffff`；擦除会清除芯片内容，卡片中的只读备份流程不应随意执行该命令。

## 写保护与接线边界

`flashrom -p dummy:emulate=<CHIP_MODEL> --wp-status`
条件：需要查看模拟芯片的写保护状态和范围时执行；真实设备将 `dummy:emulate=<CHIP_MODEL>` 替换为实际 programmer 与芯片参数。
作用：本机输出 `Protection range: start=0x00000000 length=0x00000000 (none)` 与 `Protection mode: disabled`；`--wp-list` 可列出芯片支持的保护范围，`--wp-range=<WP_RANGE>`、`--wp-enable`、`--wp-disable`、`--wp-status` 的具体支持取决于芯片与 programmer，写入前核对数据手册和恢复方式。

`flashrom -p ch341a_spi --wp-status`
条件：CH341A 已连接并识别到真实芯片时执行；本机无硬件，仅验证了 dummy 分支。
作用：读取真实芯片的写保护寄存器和保护范围；如果状态不可读或返回 unknown，应查阅芯片数据手册并确认 programmer 是否支持该功能，不要直接擦除或写入。

`flashrom -p ch341a_spi --wp-range=<WP_RANGE> --wp-enable`
条件：仅在已获授权、确认芯片支持范围保护且已有原始备份时执行；`<WP_RANGE>` 采用 `start,length` 形式，本机未在硬件上执行。
作用：设置保护范围并尝试启用写保护；修改前记录原始寄存器状态和恢复步骤，失败时不要反复擦写，应按芯片数据手册核对保护位。

## CH341A 接线与操作原则

- 25 系列 SOP8 引脚通常为：1 CS#、2 DO/MISO、3 WP#、4 GND、5 DI/MOSI、6 CLK、7 HOLD#、8 VCC；使用 SOP8 夹具时以芯片缺口或圆点对齐 1 脚，避免反接。
- 确认目标电压：3.3V 芯片使用 3.3V 编程电平，1.8V 芯片需要 1.8V 适配器或电平转换；部分 CH341A 模块存在 5V 供电输出，接芯片前应实测或改造，避免超压。
- 离线读取时目标板应断电，仅由编程器供电；不要把编程器与目标板电源同时接入。先做两遍读取和哈希对照，任何写入、擦除或选项字节修改前保留原始备份。
- 写保护、OTP/安全寄存器和选项字节属于不可逆风险较高的区域；没有授权和恢复方案时只执行 `-r`、`--wp-status`、`flashrom -L` 等只读检查。

## 预期输出与失败分支

- 本机实测覆盖：`flashrom --version`、`flashrom -L`、dummy 模拟芯片的 `-r`、两次读取与哈希对照、16 MiB `-w` 写入与自动校验、尺寸不匹配失败、跨进程 `-v` 失败、`-E` 擦除和 `--wp-status`；`ch341a_spi` 无设备初始化失败；真实 CH341A/芯片未连接。
- `Couldn't open device 1a86:5512.` 表示系统未看到 CH341A 或当前用户无 USB 访问权限：检查 `lsusb`、USB 线、供电、udev 规则和设备是否被其他程序占用。
- `Error: Image size ... doesn't match the expected size ...` 表示写入镜像与芯片容量不一致；不要通过截断或补零猜测，先确认芯片型号、容量和布局，再生成正确大小的镜像。
- `Verifying flash... FAILED` 在 dummy 模拟器中独立进程执行 `-v` 是预期的状态丢失；在真实芯片上则可能是接触不良、电压不稳、写保护或写入未完成，应重新备份并检查硬件。
- 写保护命令返回不支持或状态不可读时，先查芯片数据手册和 programmer 说明；`--wp-disable`、`--wp-enable`、擦除和写入都可能永久改变设备状态，未授权时停止。
- 提取的备份可能含固件镜像、密钥、口令和设备指纹，应存放在专用隔离目录、记录哈希，不提交到仓库或公共日志。

## 对应检测观测

- 主机侧记录 `flashrom` 进程启动、USB 设备 `1a86:5512` 接入、读取/写入大文件的 I/O 以及哈希工具的调用；授权测试可按任务窗口和备份哈希归档。
- 目标设备或硬件侧可能记录编程器接入、上电、写保护寄存器变化或固件校验失败；真实板卡出现异常重启或校验失败时应立即断电并复核接线。
- 不应出现未经授权的 `-w`、`-E`、`--wp-disable` 或选项字节修改；发现后保留原始备份、命令日志和设备状态。

## 来源与许可

- 项目自行补写，MIT 许可；本机在 Kali GNU/Linux Rolling（WSL2）隔离环境中使用 `flashrom v1.8.0` 验证了版本、programmer 列表、dummy 模拟读写/校验/擦除/写保护状态和无 CH341A 设备的失败分支；真实 CH341A 与真实芯片未在本机操作。
- flashrom 官方文档与帮助（`https://www.flashrom.org/`、`flashrom --help`、`flashrom -L`），CH341A 25xx 引脚与电压事项按常见 25 系列芯片数据手册和模块说明核对；操作前以具体芯片数据手册为准。
- 卡片不包含真实设备序列号、真实固件、真实备份文件或私有路径；所有芯片型号选择、备份、镜像、设备节点和保护范围均使用占位符表示。
