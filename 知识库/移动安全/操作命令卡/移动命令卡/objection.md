# objection 运行时插桩与会话（R-MOB-09）

- 服务：移动应用运行时调试与 Frida 会话 ｜ 端口：无（USB 或已授权调试通道；Frida 需匹配目标进程） ｜ 动作：附加应用、列出 Activity 与密钥库、禁用测试应用 SSL Pinning/root 检测、导出 Keychain、连接应用数据库与列出模块 ｜ 工具：objection、Frida、adb ｜ 适用系统与版本：Kali GNU/Linux Rolling（WSL2）；依据 objection master 文档与 Frida 生态核对；本机未安装 objection/frida ｜ 前提：仅对自有或书面授权测试应用、测试设备使用；Android 需已安装并运行 frida-server 且与主机 Frida 版本匹配，iOS 需越狱测试设备与 Frida；禁用检测只针对授权测试包 ｜ 占位符：`<APP_ID>`、`<KEYCHAIN_JSON>`、`<SQLITE_PATH>`、`<MODULE_JSON>` ｜ 证据状态：文档核对

## 启动会话与基础枚举

`objection -n <APP_ID> start`
条件：目标应用已安装在授权的测试设备上并可通过 adb/usb 访问；Android 或 iOS 对应 Frida 服务已就绪；`<APP_ID>` 为应用包名或 bundle id。
作用：附加到目标应用并进入交互式 REPL；旧版 `explore` 已由 `start` 取代。

`objection -n <APP_ID> start --startup-command "android sslpinning disable"`
条件：仅用于授权测试的 Android 应用；应用运行前需要自动执行单条初始化命令。
作用：启动会话后立即执行 Android SSL Pinning 禁用测试，便于随后用代理观察 TLS 流量。

`objection -n <APP_ID> start --quiet`
条件：需要脚本化执行或减少启动横幅时使用。
作用：以安静模式启动 REPL，减少交互输出干扰。

`env`
条件：已进入 objection 交互式 REPL；用于确认当前会话环境。
作用：列出当前平台、应用标识、Frida 版本与设备连接信息，决定后续使用 Android 还是 iOS 命令。

`android hooking list activities`
条件：REPL 已附加到 Android 测试应用；应用包内存在可枚举的 Activity。
作用：列出当前可用的 Activity 类名，用于后续测试启动链与组件暴露面。

`android keystore list`
条件：REPL 已附加到 Android 测试应用；应用使用 Android Keystore。
作用：列出应用可见的 KeyStore 别名，辅助判断是否存在过度暴露的签名或加密密钥。

## 测试绕过、数据与模块

`android sslpinning disable`
条件：仅对授权测试 Android 应用执行；应用运行中且 REPL 已附加。
作用：尝试禁用常见网络库的证书固定逻辑，配合授权代理验证 TLS 流量可见性；失败时需人工检查自定义 TrustManager 或证书固定实现。

`ios sslpinning disable`
条件：仅对授权测试 iOS 应用执行；越狱测试设备、Frida 和 REPL 均就绪。
作用：尝试禁用 iOS 测试应用的证书固定逻辑，配合授权代理观察通信。

`android root disable`
条件：仅对授权测试 Android 应用执行；用于绕过应用内 root 检测测试。
作用：尝试绕过测试应用的 root 检测逻辑，观察检测失败后的应用行为。

`ios jailbreak disable`
条件：仅对授权测试 iOS 应用执行；越狱测试设备与 Frida 已连接。
作用：尝试绕过测试应用的越狱检测逻辑，便于继续动态分析。

`ios keychain dump --json <KEYCHAIN_JSON>`
条件：REPL 已附加到授权测试 iOS 应用；仅导出测试设备或测试应用相关条目。
作用：尝试导出应用可见的 Keychain 条目为 JSON，便于离线核对存储键与访问属性；数据可能含敏感令牌，导出后应隔离保存并脱敏。

`sqlite connect <SQLITE_PATH>`
条件：目标为应用沙箱或测试设备上的 SQLite 数据库路径；仅连接授权测试数据库。
作用：在 objection REPL 内连接远程 SQLite 数据库，随后可执行交互式表查询。

`memory list modules --json <MODULE_JSON>`
条件：REPL 已附加到目标进程；仅导出授权测试应用进程的模块列表。
作用：把已加载模块（含库名、基址与大小）导出为 JSON，用于定位原生库和加密组件。

## 预期输出与失败分支

正常输出：`objection -n <APP_ID> start` 显示目标应用、平台和 Frida 会话信息并进入 `objection >` 提示符；`env` 输出平台与应用标识；`android hooking list activities` 输出 Activity 列表；`android keystore list` 输出 KeyStore 别名；`ios keychain dump --json <KEYCHAIN_JSON>` 与 `memory list modules --json <MODULE_JSON>` 写出 JSON 文件；`sqlite connect` 返回数据库连接成功提示。

失败分支：未安装 objection 时 shell 返回 `command not found`；Frida 服务未运行、版本不匹配或设备未授权时附加失败并报告 device not found/protocol mismatch；应用未启动或进程名不精确可能找不到目标；非越狱 iOS 设备无法完成通常的 Frida/SSH 调试；应用启用更强证书固定、完整性校验或反调试时 `sslpinning disable`、`root disable`、`jailbreak disable` 可能不生效；`ios keychain dump` 需要 Frida 挂载与权限，目标系统版本升级可能导致命令差异。遇到失败时应记录异常信息与版本，改用静态分析与授权测试方案，不将“命令已执行”等同于“绕过成功”。

## 对应检测观测

主机侧可观测到 objection/frida 进程、USB 调试连接或设备网络调试连接；目标应用进程可观测到 Frida 注入特征、调试端口、异常模块加载或 TLS 库钩子。移动威胁检测或 EDR/MDM 可记录调试状态、越狱/root 状态、异常 Frida 模块与应用完整性告警；应用自身可能上报证书固定失败、root/越狱检测或异常调试状态。仅对授权测试应用采集，导出文件按敏感数据处理。

## 来源与许可

依据 objection 官方仓库（sensepost/objection）master 文档与 wiki 核对 CLI `start`、启动参数、REPL 命令及 `ios keychain dump`、`sqlite connect`、`memory list modules` 帮助；Frida 版本匹配与设备前提依据 Frida 文档核对。本机未安装 objection 与 frida，未在真实 Android/iOS 设备上执行附加。objection 为 GPLv3 开源工具，Frida 为 wxWindows Library Licence；使用前确认测试授权与应用许可。

相关入口：[移动端命令卡](./README.md)、[ADB 基础](./ADB基础.md)、[证书固定](./证书固定.md)、[iOS 动态分析](./iOS动态分析.md)、[移动抓包](./移动抓包.md)、[安卓逆向分析](../../安卓/逆向分析/README.md)、[iOS](../../iOS/README.md)、[数据契约](../../../../项目文档/数据契约.md)、[RED-HANDOFF](../../../../RED-HANDOFF.md)。
