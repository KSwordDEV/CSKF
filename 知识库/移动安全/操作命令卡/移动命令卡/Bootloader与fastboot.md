# Android Bootloader 状态与镜像刷写（R-KALI-232）

- 服务：Android bootloader/fastboot 设备状态、解锁与分区镜像操作 ｜ 端口：USB 本地；fastboot over TCP 5554（仅设备启用时） ｜ 动作：发现设备、读取 bootloader 变量/OEM 信息、解锁、刷写 boot/recovery、临时启动镜像、重启 bootloader ｜ 工具：`fastboot`（Android SDK Platform-Tools 37.0.4） ｜ 适用系统与版本：Android SDK Platform-Tools 37.0.4（AOSP fastboot）；设备 bootloader 变量与 OEM 命令随厂商/型号/版本不同 ｜ 前提：仅限书面授权的 Android 测试机；解锁会清除数据并可能失去保修，刷写错误可导致无法启动；必须先备份、确认恢复镜像与供电/USB 稳定；生产设备禁止 ｜ 占位符：`<DEVICE_SERIAL>`、`<IMG>` ｜ 证据状态：文档核对

## 设备与变量核对

`fastboot devices -l`
条件：测试机已进入 bootloader/fastboot 模式并连接 USB，需要确认主机识别到设备时使用；`adb devices` 不能替代 fastboot 模式。
作用：列出处于 fastboot 的设备；`-l` 显示设备路径/序列号，用于多设备时配合 `-s <DEVICE_SERIAL>` 指定目标，避免刷错设备。

`fastboot getvar all`
条件：需要只读了解 bootloader 支持的变量、版本、分区与解锁状态时使用；输出可能含序列号等设备信息。
作用：读取全部变量；常见有 `version`、`product`、`serialno`、`secure`、`unlocked`，但变量集合由 bootloader 决定，不能假设所有设备都有同名变量。

`fastboot getvar unlocked`
条件：需要确认 bootloader 解锁状态时使用；变量名由厂商实现，部分设备只提供 `oem device-info`。
作用：返回 `unlocked: yes/no` 等值；无该变量时不要推断为已解锁，改用 `getvar all` 与 OEM 命令交叉核对。

`fastboot getvar secure`
条件：需要确认设备是否处于 secure/verified boot 限制时使用；同样受厂商变量命名影响。
作用：返回 `secure: yes/no` 等值；`secure: yes` 通常限制安装/启动未签名镜像，但具体行为取决于 AVB/OEM 配置。

`fastboot oem device-info`
条件：设备支持 OEM 扩展命令，且需要查看厂商自定义的解锁/篡改状态时使用；`oem` 命令由厂商定义。
作用：输出厂商自定义字段（如解锁、篡改、保修状态）；不同设备可能不支持、字段名不同或直接失败，不能把失败当成未解锁。

## 解锁（高影响，先确认可恢复）

`fastboot flashing unlock`
条件：仅在授权测试机、已开启开发者选项与“OEM 解锁”、已备份数据并确认可恢复时使用；会清除用户数据并可能失去保修。
作用：AOSP 标准解锁命令；执行前用 `fastboot flashing get_unlock_ability` 确认返回 1，设备通常要求在屏幕上二次确认；不是所有厂商都开放该路径。

`fastboot oem unlock`
条件：仅当设备厂商明确要求 OEM 解锁命令时使用；部分设备需要额外解锁码，部分设备不支持。
作用：执行厂商定义的解锁流程；参数和返回值随 OEM 变化，失败时停止并查阅该型号官方解锁文档，不要反复尝试或使用非官方工具。

## 刷写与临时启动

`fastboot flash boot <IMG>`
条件：已确认 `<IMG>` 与设备型号/构建匹配、哈希校验通过、bootloader 已解锁且已有可恢复的原始 boot 镜像时使用；写操作。
作用：把镜像写入 `boot` 分区；A/B 设备可能需要 `boot_a`/`boot_b` 或 `--slot`，错误镜像/分区可能导致无法启动；不要对生产设备执行。

`fastboot flash recovery <IMG>`
条件：设备存在独立 recovery 分区、已确认镜像与型号匹配并已备份原分区时使用；A/B 或动态分区设备可能没有该分区。
作用：写入 `recovery` 分区；分区不存在会报错，刷错镜像可能影响恢复模式；失败时保留原始镜像与日志。

`fastboot boot <IMG>`
条件：需要临时启动镜像而不写入分区时使用；设备必须允许该操作，镜像格式与设备匹配。
作用：下载并临时启动内核/ramdisk（AOSP 用法为 `boot KERNEL [RAMDISK [SECOND]]`，部分设备接受 boot.img）；重启后不保留，但锁定/AVB 设备可能拒绝。

`fastboot reboot bootloader`
条件：需要从当前 fastboot 会话重新进入 bootloader 时使用；确认没有未完成的刷写。
作用：重启回 bootloader；也可用 `fastboot reboot` 正常启动系统；刷写过程中不要强制断开 USB。

## 预期输出与失败分支

- `fastboot devices` 为空：检查 USB 线/口、驱动/udev、设备是否在 bootloader 模式；Windows 可能需要厂商驱动，Linux 需 udev 规则，不能用 `adb devices` 的结果代替。
- `getvar` 返回 `Unknown variable`：变量名是厂商自定义的；用 `getvar all` 和 `oem device-info` 对照，不要直接判断设备未解锁。
- `secure: yes` 或 `unlocked: no`：设备处于锁定/验证启动状态；解锁需要开发者选项、OEM 解锁开关和官方流程，解锁会清数据。
- `flashing unlock` 失败：先运行 `fastboot flashing get_unlock_ability`；返回 0 表示设备策略不允许，需在系统中开启 OEM unlocking，不能绕过。
- `oem unlock` 报未知命令/需要解锁码：该厂商不使用此命令或需要官方申请；停止并查阅型号文档，不要尝试猜测解锁码。
- `flash` 报分区不存在/签名/anti-rollback 错误：核对分区名、A/B slot、镜像签名与版本；不要使用 `--force` 或跳过验证，错误刷写可能导致变砖。
- `boot` 失败：锁定设备、AVB、镜像格式或内存地址不匹配；临时启动不是绕过锁定的手段，失败后正常重启并保留日志。
- 刷写中断/断电/USB 断连：保持设备连接，按厂商恢复模式重刷原始镜像；事前备份 boot/recovery 与分区表，记录设备型号、构建号和哈希。

## 对应检测观测

- 主机：`fastboot` 进程与命令行、USB 设备接入/断开、驱动与 udev 日志；多设备时 `-s <DEVICE_SERIAL>` 的目标序列号应纳入操作记录。
- 设备：bootloader 解锁状态、verified boot/AVB 警告、Play Integrity/设备证明结果、MDM/企业合规状态；解锁与刷写会改变这些信号。
- 变更与恢复：记录原始 boot/recovery 镜像哈希、刷写时间、目标 slot 与恢复步骤；失败/中断时保留日志，不使用生产设备验证。
- ATT&CK：bootloader/分区修改属于 Pre-OS Boot（T1542），绕过验证启动/信任控制对应 T1553（Subvert Trust Controls）；仅在授权测试机上评估。

## 来源与许可

- 项目自行补写，MIT 许可；证据状态 `文档核对`，未连接真实 Android 设备，未解锁或刷写任何分区。
- Android SDK Platform-Tools 37.0.4（Google repository2-3.xml）与 AOSP `system/core/fastboot`：`fastboot.cpp` 的 `devices`/`getvar`/`flashing lock|unlock`/`get_unlock_ability`/`flash`/`boot`/`reboot [bootloader]` 用法，`fastboot/README.md` 的协议与变量说明；`oem` 命令为厂商扩展。
- Android 开发者文档的 OEM 解锁/开发者选项说明；各厂商解锁页面的型号差异；Android SDK Platform-Tools/AOSP fastboot 按 Apache-2.0 许可；取得 2027-01-01 UTC。
- 仅限书面授权的 Android 测试机；解锁/刷写前必须确认数据备份、原始镜像、供电与 USB 稳定性，并准备恢复流程。
