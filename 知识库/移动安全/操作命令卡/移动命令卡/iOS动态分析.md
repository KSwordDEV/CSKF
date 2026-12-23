# iOS 动态分析条件与连接（R-MOB-13）

- 服务：越狱授权测试设备的 SSH、Frida 与应用数据访问 ｜ 端口：22/TCP（OpenSSH/SSH 端口按测试设备显示为准） ｜ 动作：SSH 登录与文件传输、查看应用进程、Frida 枚举与注入测试、定位应用数据库与 Keychain 文件 ｜ 工具：OpenSSH、scp、frida、sqlite3、objection ｜ 适用系统与版本：Kali GNU/Linux Rolling（WSL2）；OpenSSH 10.6p1；本机未安装 frida、objection、idevice* ｜ 前提：仅使用自有或书面授权的已越狱测试设备；设备已安装 OpenSSH、Frida 服务且版本与主机兼容；禁止对个人或生产设备操作；默认账户口令已更换或仅用授权密钥；导出的数据库与 Keychain 可能含敏感数据，须隔离保存并脱敏 ｜ 占位符：`<DEVICE_IP>`、`<SSH_PORT>`、`<SSH_KEY>`、`<BUNDLE_ID>`、`<APP_NAME>`、`<HOOK_SCRIPT>`、`<LOCAL_PATH>`、`<REMOTE_PATH>` ｜ 证据状态：文档核对

## SSH、进程与文件访问

`ssh -i <SSH_KEY> -p <SSH_PORT> root@<DEVICE_IP>`
条件：授权测试设备已启用 OpenSSH 并允许该密钥认证；主机可访问测试设备网络端口；仅用于隔离测试网络。
作用：登录越狱测试设备命令行，后续命令可在此会话执行或通过单条远程命令调用。

`scp -i <SSH_KEY> -P <SSH_PORT> <LOCAL_PATH> root@<DEVICE_IP>:<REMOTE_PATH>`
条件：目标路径可写；仅传输授权测试脚本、配置或分析产物；不要覆盖系统关键文件。
作用：把主机上的 Frida 脚本或测试辅助文件复制到测试设备。

`ssh -i <SSH_KEY> -p <SSH_PORT> root@<DEVICE_IP> "ps -ax | grep <APP_NAME>"`
条件：目标测试应用正在运行；`<APP_NAME>` 为可执行进程名的一部分。
作用：查找目标应用进程与 PID，为 Frida 附加或确认运行状态做准备。

`frida-ps -U`
条件：主机已安装 Frida 与对应 usbmuxd 连接；测试设备 Frida server 或 usb 注入通道可用。
作用：列出通过 USB 连接的测试设备上的进程与已安装应用，确认 Frida 连接正常。

`frida -U -f <BUNDLE_ID> -l <HOOK_SCRIPT>`
条件：仅用于授权测试应用；`<BUNDLE_ID>` 为应用 bundle id；`<HOOK_SCRIPT>` 为自建测试钩子脚本；Frida 版本与设备端兼容。
作用：以启动方式拉起测试应用并加载脚本，观察函数调用与关键参数；脚本内容不得包含破坏性操作。

`frida -U -n <APP_NAME> -l <HOOK_SCRIPT>`
条件：目标应用已运行且进程名匹配 `<APP_NAME>`；仅用于授权测试应用。
作用：附加到已运行测试应用并执行钩子脚本，用于观察运行时行为。

## 应用数据、Keychain 与测试绕过

`ssh -i <SSH_KEY> -p <SSH_PORT> root@<DEVICE_IP> "find /var/mobile/Containers/Data/Application -maxdepth 4 -name '*.sqlite'"`
条件：越狱测试设备可读应用容器目录；仅查找授权测试应用相关数据库；结果路径需结合测试应用容器确认。
作用：定位应用沙箱中的 SQLite 数据库文件，决定后续只读复制与表结构检查。

`ssh -i <SSH_KEY> -p <SSH_PORT> root@<DEVICE_IP> "ls -la /var/Keychains/"`
条件：仅用于授权测试设备的 Keychain 调查；不同 iOS 版本路径或数据库组织可能变化。
作用：查看 Keychain 相关文件列表，确认可只读复制的数据库文件。

`scp -i <SSH_KEY> -P <SSH_PORT> root@<DEVICE_IP>:/var/Keychains/keychain-2.db <LOCAL_PATH>`
条件：测试设备已越狱且路径存在；仅复制授权测试设备文件；复制后限制访问并按敏感数据处理。
作用：把测试设备 Keychain 数据库复制到主机，便于离线只读检查表结构；不要修改设备端数据库。

`sqlite3 <LOCAL_PATH> ".tables"`
条件：已复制目标数据库到主机；仅对离线副本执行只读查询。
作用：列出数据库表名，确认 Keychain 或应用数据库结构；敏感值不得写入报告。

`objection -n <BUNDLE_ID> start --startup-command "ios sslpinning disable"`
条件：仅用于授权测试 iOS 应用；objection 与 Frida 已安装且测试设备可用；仅作为动态测试初始化。
作用：附加测试应用并尝试禁用测试用证书固定，配合授权代理观察 TLS 流量；失败时需检查应用自定义固定与运行时保护。

## 预期输出与失败分支

正常输出：SSH 登录后得到测试设备 shell；`ps -ax | grep <APP_NAME>` 返回测试应用进程行；`frida-ps -U` 列出设备进程；Frida 加载脚本后显示 `Process ...` 与脚本 hooks 输出；`find` 返回应用容器下 `.sqlite` 路径；`ls /var/Keychains/` 与 scp 返回数据库文件列表或复制结果；`sqlite3 .tables` 返回表名。

失败分支：设备未越狱或未安装 OpenSSH 时 SSH 连接被拒绝或超时；SSH 端口、密钥或 root 登录策略不匹配时返回 `Permission denied (publickey)`/`Connection refused`；Frida 服务未运行或版本不一致时 `frida-ps -U` 报 `unable to connect to remote frida-server` 或协议不匹配；应用未运行、进程名变化或注入被反调试保护拦截时附加失败；数据库路径随 iOS 版本和应用容器变化，找不到文件返回空结果；`code`/sqlite3 可能不在设备或主机，必须先复制到主机；`objection` 未安装时返回 `command not found`，iOS 证书固定绕过还可能受应用完整性校验影响。

## 对应检测观测

主机侧可观测到 ssh、scp、frida、objection 与 sqlite3 进程；测试设备可观测到 SSH 登录、Frida 注入或调试端口、应用进程附加与异常文件读取。企业 MDM/EDR 可监控越狱状态、非授权 SSH/Frida 工具、调试状态与应用完整性失败；因越狱测试设备允许较高权限，建议使用隔离网络与专用测试账号，并保留命令执行记录与脱敏后的分析产物。

## 来源与许可

依据 OpenSSH、scp 与 Frida 官方文档核对连接、进程枚举、脚本加载和 `frida-ps -U` 语法；依据 objection 官方文档核对 `start --startup-command` 与 `ios sslpinning disable`。本机验证 OpenSSH 10.6p1 可用，但未安装 frida/objection 且未连接越狱测试设备。OpenSSH 为 BSD 许可；Frida 为 wxWindows Library Licence；objection 为 GPLv3；sqlite3 为公共领域。仅用于授权测试设备上的自有测试应用。

相关入口：[移动端命令卡](./README.md)、[iOS 静态分析](./iOS分析.md)、[objection](./objection.md)、[证书固定](./证书固定.md)、[移动抓包](./移动抓包.md)、[iOS](../../iOS/README.md)、[数据契约](../../../../项目文档/数据契约.md)、[RED-HANDOFF](../../../../RED-HANDOFF.md)。
