# ESP32 芯片识别与 Flash 读写（R-KALI-247）

- 服务：ESP32/ESP8266 芯片识别、SPI Flash 读取/写入与 eFuse 摘要 ｜ 端口：USB 串口（本地） ｜ 动作：读取 chip-id/flash-id、备份 Flash、写入固件、查看 eFuse 状态 ｜ 工具：`esptool.py`（esptool 5.7.0）、`espefuse.py` ｜ 适用系统与版本：esptool 5.7.0（tag `v5.7.0`，提交 `9873d4ea12`）；ESP32/ESP8266 测试板与 USB 串口；v5 子命令使用连字符（`chip-id`/`flash-id`/`read-flash`/`write-flash`），全局 `-p`/`-c` 放在子命令前 ｜ 前提：仅限书面授权的测试板；写入/擦除前必须完成原始 Flash 备份与校验，确认供电/USB 稳定；eFuse 写入不可逆，本卡只做 summary ｜ 占位符：`<SERIAL_PORT>`、`<CHIP>`、`<SIZE>`、`<BACKUP_FILE>`、`<FW_FILE>` ｜ 证据状态：文档核对

## 芯片与 Flash 识别

`esptool.py -p <SERIAL_PORT> chip-id`
条件：测试板已进入 bootloader/串口可达，需要只读确认芯片 ID 时使用；`-p` 为全局选项，必须放在子命令前。
作用：打印芯片 ID（4 字节，低 3 字节与 MAC 相关）；esptool v5 使用 `chip-id`，旧版 `chip_id` 下划线写法不适用；也可用 `read-mac` 识别。

`esptool.py -p <SERIAL_PORT> flash-id`
条件：需要只读确认 SPI Flash 厂商/设备 ID 与容量线索时使用；芯片可自动检测。
作用：输出 Flash 制造商/设备 ID；v5 命令为 `flash-id`，旧版 `flash_id` 需按版本核对；容量仍需以实际读写/数据手册确认。

`esptool.py -c <CHIP> -p <SERIAL_PORT> read-flash 0 <SIZE> <BACKUP_FILE>`
条件：写入/擦除前必须先做原始备份，且已确认 `<CHIP>`、端口、Flash 大小与输出文件空间时使用；只读。
作用：从地址 0 读取 `<SIZE>` 字节到 `<BACKUP_FILE>`；也可用 `ALL` 读取整个 Flash，`--flash-size` 在部分 `--no-stub` 场景需要；备份后计算哈希并用 `read-flash` 复读/比对。

## 写入与 eFuse 摘要

`esptool.py -c <CHIP> -p <SERIAL_PORT> write-flash 0x0 <FW_FILE>`
条件：仅在已备份、确认固件与芯片/Flash 布局匹配、可恢复的测试板上使用；写入会擦除目标区域并改变启动内容。
作用：把 `<FW_FILE>` 写到 offset `0x0`；实际固件可能要求 bootloader/app 分区偏移（如 0x1000/0x10000），不能盲目使用 0x0；`--flash-mode`/`--flash-size` 通常由镜像头决定，错误偏移/镜像可能导致无法启动。

`espefuse.py -p <SERIAL_PORT> summary`
条件：需要只读查看 eFuse（secure boot、Flash 加密、MAC、校准等）状态时使用；不要执行任何 eFuse 写入。
作用：打印 eFuse 摘要与已烧录位；eFuse 写入不可逆，secure boot/Flash encryption 开启后刷写与读取会受限；summary 只读，不改变芯片。

## 预期输出与失败分支

- `esptool.py: command not found`：安装 esptool 5.7.0 或使用 `esptool`/`python -m esptool`；旧版 `chip_id`/`flash_id`/`read_flash`/`write_flash` 下划线子命令在 v5 不适用，先 `esptool.py --help` 核对。
- 串口不存在/权限拒绝：确认 `/dev/ttyUSB*`/`COMx`、驱动与用户组权限，关闭占用串口的监视器；不要在错误端口上反复写入。
- `A fatal error occurred: Could not open ...`/芯片不匹配：检查 `-c <CHIP>`、供电、bootloader 模式与 USB 线；自动检测失败时再显式指定芯片。
- 读取大小错误/备份不完整：核对 `<SIZE>`、Flash 容量与地址范围，使用 `read-flash 0 ALL` 或正确 `--flash-size`；备份后校验哈希/文件大小，不能把截断文件当完整备份。
- 写入后无法启动：offset、镜像布局、Flash mode/size 或芯片型号不匹配；回到备份恢复，保留原始镜像与写入日志，不要继续盲目重刷。
- `espefuse.py summary` 报 secure boot/Flash encryption：芯片已启用保护，读取/写入可能被拒绝；不要尝试绕过，按授权与恢复流程处理。
- eFuse 写入/擦除：不可逆，可能导致芯片永久锁定；本卡不提供写入命令，若任务确需写入必须单独审批、备份和验证。
- 供电/USB 中断：写入过程中断可能变砖；使用稳定供电与短线，失败后按芯片恢复模式重试原始备份。

## 对应检测观测

- 主机：`esptool.py`/`espefuse.py` 进程与串口设备访问、备份/固件文件写入；工具通常不联网，若出现网络访问应排查工具链或样本。
- 设备/供应链：chip-id/MAC、Flash ID、eFuse/secure boot/Flash encryption 状态、固件哈希与写入时间；与原始备份和设备清单对比。
- 生产/资产：未经授权的固件写入会改变启动链与设备身份；结合设备管理、固件签名验证与资产变更记录。
- ATT&CK：固件/启动链修改对应 T1542（Pre-OS Boot），绕过验证启动/信任控制对应 T1553（Subvert Trust Controls）；仅在授权测试板上评估。

## 来源与许可

- 项目自行补写，MIT 许可；证据状态 `文档核对`，未连接真实 ESP32/ESP8266，未读取/写入 Flash 或 eFuse。
- esptool 5.7.0（tag `v5.7.0`，提交 `9873d4ea12`，GPL-2.0）文档：`write-flash`、`read-flash`、`flash-id`、`chip-id`、全局 `-p`/`-c` 与 `<SIZE>`/`ALL` 语义；`espefuse.py summary` 只读摘要。
- 取得 2027-01-01 UTC；仅限书面授权的测试板，其他 esptool/芯片/模组需按 `--help` 与数据手册复核。
