# ADB 与设备连接（R-MOB-01）

- 服务：Android 调试桥与授权测试设备 ｜ 端口：5555/TCP（默认无线调试端口，按设备显示为准） ｜ 动作：确认 ADB 版本、列出设备、配对/连接无线调试、读取系统属性、抓取日志与传输文件 ｜ 工具：adb（Android SDK Platform-Tools） ｜ 适用系统与版本：Kali GNU/Linux Rolling（WSL2）；adb 1.0.41、Platform-Tools 34.0.5-debian ｜ 前提：仅连接自有或书面授权测试设备；设备已开启开发者选项与 USB 调试（无线调试需 Android 11+）；配对码仅使用设备当前屏幕显示值 ｜ 占位符：`<DEVICE_SERIAL>`、`<DEVICE_IP>`、`<PAIR_PORT>`、`<PAIR_CODE>`、`<CONNECT_PORT>`、`<LOG_FILE>`、`<OUTPUT_DIR>`、`<REMOTE_PATH>`、`<LOCAL_PATH>` ｜ 证据状态：文档核对

## 设备识别与连接

`adb version`
条件：ADB 已安装，本机可执行。
作用：查看 adb 客户端、Platform-Tools 与服务端版本，便于定位版本不匹配。

`adb devices -l`
条件：USB 调试已开启；首次连接时需在设备上确认调试授权指纹。
作用：列出已授权设备、序列号、连接方式与产品/型号信息，后续多设备操作使用 `-s` 区分。

`adb -s <DEVICE_SERIAL> shell getprop ro.build.version.release`
条件：目标设备已出现在 `adb devices -l` 列表中，且 `<DEVICE_SERIAL>` 与列表一致。
作用：读取 Android 系统版本，作为命令兼容性与后续测试记录基准。

`adb pair <DEVICE_IP>:<PAIR_PORT> <PAIR_CODE>`
条件：Android 11+ 设备打开无线调试配对页面；主机可访问设备网络；配对码为当前屏幕显示的一次性六位数字。
作用：向无线调试端口提交配对码，建立可复用的调试信任关系。

`adb connect <DEVICE_IP>:<CONNECT_PORT>`
条件：已完成无线调试配对或目标设备已开放授权调试端口；仅连接授权设备。
作用：通过 TCP/IP 连接设备，端口以无线调试界面显示为准。

`adb disconnect <DEVICE_IP>:<CONNECT_PORT>`
条件：已存在对应网络调试连接。
作用：断开指定网络设备连接，不卸载应用或清除数据。

## 日志、诊断与文件传输

`adb -s <DEVICE_SERIAL> logcat -d -v threadtime > <LOG_FILE>`
条件：设备已授权；仅抓取测试应用复现期间日志；日志可能含账号标识，保存前确认脱敏要求。
作用：一次性导出带线程时间戳的设备日志，避免持续占用交互终端。

`adb -s <DEVICE_SERIAL> bugreport <OUTPUT_DIR>`
条件：输出目录可写；设备存储空间足够；仅对授权设备执行。
作用：生成系统状态、日志与诊断信息压缩包，便于离线分析启动或权限问题。

`adb -s <DEVICE_SERIAL> pull <REMOTE_PATH> <LOCAL_PATH>`
条件：设备端路径可读；仅拉取授权测试应用或测试设备文件。
作用：从设备复制文件或目录到主机，例如导出抓包、日志或测试样本。

`adb -s <DEVICE_SERIAL> push <LOCAL_PATH> <REMOTE_PATH>`
条件：设备端目标路径可写；不要覆盖系统关键文件；仅推送授权测试文件。
作用：把主机侧的测试脚本、配置或抓包文件复制到设备。

`adb kill-server`
条件：需要重置本机 ADB 服务端连接状态时使用。
作用：停止本机 ADB 服务端，清理僵死连接。

`adb start-server`
条件：执行 `adb devices -l` 前服务端未运行或刚被重置。
作用：启动本机 ADB 服务端并准备设备枚举。

## 预期输出与失败分支

正常输出：`adb version` 显示 `Android Debug Bridge version`、版本号与安装路径；`adb devices -l` 列出设备序列号及 `device` 状态；`getprop ro.build.version.release` 返回系统版本号；配对成功提示 `Successfully paired`；连接成功显示 `connected to <DEVICE_IP>:<CONNECT_PORT>`；日志、bugreport、pull、push 返回对应文件或传输统计。

失败分支：没有设备时 `adb devices -l` 只显示 `List of devices attached` 空列表，`adb shell` 与 `adb install` 返回 `error: no devices/emulators found`；设备显示 `unauthorized` 表示未确认调试授权；显示 `offline` 表示连接丢失；无线调试端口变化或同一局域网隔离会导致 `failed to connect`；配对码错误返回 `Failed: Wrong password` 一类错误；非 root 设备执行 `adb root` 可能返回 `adbd cannot run as root in production builds`。WSL2 需确认 USB 设备直通或使用无线调试，且不要将调试端口暴露到不可信网络。

## 对应检测观测

主机侧可观测到 adb 进程、`adb devices`/`adb shell`/`logcat`/`bugreport` 调用以及设备 USB 或网络连接记录；测试设备可观测到开发者选项、USB 调试或无线调试状态变化及调试授权提示。企业 MDM/EDR 可对调试桥接入、adb 二进制执行与异常大体积日志导出做审计；本卡不记录真实设备序列号、IP、账号或日志内容。

## 来源与许可

本机执行 `adb version`、`adb devices -l` 与无设备错误分支验证；其余连接与传输参数依据 adb 1.0.41 命令帮助及 Android SDK Platform-Tools 文档核对。工具来源：Android SDK Platform-Tools（Apache-2.0）；adb、Android 为 Google LLC 的商标。仅用于自有设备或书面授权测试设备的调试与评估。

相关入口：[移动端命令卡](./README.md)、[安卓工具与调试](../../安卓/工具与调试/README.md)、[安卓应用包管理](./应用包管理.md)、[数据契约](../../../../项目文档/数据契约.md)、[RED-HANDOFF](../../../../RED-HANDOFF.md)。
