# Android 组件与 Content Provider 外部调用（R-KALI-229）

- 服务：Android 应用组件（Activity/Service/Receiver/Provider）枚举与 Provider 查询 ｜ 端口：本地 USB/adb；drozer Agent TCP 31415 ｜ 动作：安装/连接 drozer Agent、枚举包与组件、查找 Provider URI、查询 Provider、发送测试广播 ｜ 工具：`drozer` 3.1.0、drozer Agent、`adb`（Android SDK Platform-Tools 37.0.4） ｜ 适用系统与版本：drozer 3.1.0（Python 3）+ drozer Agent；Android 测试机/模拟器与 Platform-Tools 37.0.4；Android 版本与 drozer 兼容性需按设备核对 ｜ 前提：仅限书面授权的测试 APK/设备；drozer Agent 与 Embedded Server 已启用；Provider 查询和广播可能读取真实数据或触发应用行为，只使用测试包/测试数据 ｜ 占位符：`<DROZER_AGENT_APK>`、`<PKG_FILTER>`、`<PKG>`、`<AUTHORITY>`、`<PATH>`、`<ACTION>`、`<DEVICE_SERIAL>`、`<RECEIVER>`、`<PHONE_IP>` ｜ 证据状态：文档核对

## drozer 连接与包枚举

`adb install <DROZER_AGENT_APK>`
条件：授权测试机/模拟器已开启 USB 调试，且已取得与 drozer 3.1.0 匹配的 Agent APK 时使用；只安装测试 Agent。
作用：通过 adb 安装 drozer Agent；安装后在设备上启动 Agent 并启用 Embedded Server，Agent 的权限决定后续可枚举/查询的范围。

`adb forward tcp:31415 tcp:31415`
条件：Agent 的 Embedded Server 已在设备上监听 31415，且主机需要经 USB 连接时使用；多设备用 `adb -s <DEVICE_SERIAL>` 指定。
作用：把主机 31415 转发到设备 31415；端口被占用或 Agent 未启动时连接会失败，先 `adb devices`/`adb forward --list` 核对。

`drozer console connect`
条件：已建立 adb forward，且 Agent 正在运行 Embedded Server 时使用；也可用 `--server <PHONE_IP>` 直连已授权局域网设备。
作用：连接 drozer Agent 进入 `dz>` 控制台；连接失败时检查 Agent 状态、端口、adb 转发与主机防火墙，不要对未授权设备扫描。

`run app.package.list -f <PKG_FILTER>`
条件：需要按关键字定位测试包名时使用；只读。
作用：列出包名/UID/APK 路径等；`-f` 为关键字过滤，`-u`/`-p` 可按 UID/权限过滤；结果用于后续组件枚举。

## 组件与 Provider 枚举

`run app.activity.info -a <PKG>`
条件：已确认测试包名、需要查看 Activity 导出与 intent-filter 时使用；只读。
作用：列出 Activity、权限与 intent-filter；默认只显示导出项，`-u` 可包含未导出项；导出不等于可利用，需结合权限与输入校验。

`run app.service.info -a <PKG>`
条件：需要查看 Service 导出/权限时使用；只读。
作用：列出 Service、所需权限与 intent-filter；后台启动限制和 exported 属性随 Android 版本变化。

`run app.broadcast.info -a <PKG>`
条件：需要查看 Receiver 导出与 intent-filter 时使用；只读。
作用：列出 BroadcastReceiver、权限与过滤器；Android 12+ 的 exported 显式声明与隐式广播限制会影响可触发性。

`run app.provider.info -a <PKG>`
条件：需要查看 Content Provider 导出、读写权限与 authority 时使用；只读。
作用：列出 Provider authority、读写权限、grantUriPermissions 与 exported；authority/path 是后续查询的输入。

`run scanner.provider.finduris -a <PKG>`
条件：需要从包中搜索可能可访问的 content URI 时使用；只读，可能读取 APK 内字符串/映射。
作用：扫描包内 authority/路径并尝试构造 URI；结果为候选，仍需 `app.provider.query`/`adb shell content query` 验证权限与实际数据。

## Provider 查询与广播

`run app.provider.query content://<AUTHORITY>/<PATH>`
条件：已确认测试 Provider 导出且授权读取，才可查询；返回可能含用户数据。
作用：执行 query 并表格化输出；可加 `--projection`/`--selection`/`--selection-args`/`--order`；权限不足会抛 SecurityException，不要尝试绕过。

`adb shell content query --uri content://<AUTHORITY>/<PATH>`
条件：需要不依赖 drozer、直接用设备 shell 验证 Provider 查询时使用；同样要求测试数据与权限。
作用：调用 Android `content` 命令做 query；可加 `--projection`/`--where`/`--sort`；shell 权限与 Provider 导出状态决定结果，输出按敏感数据处理。

`adb shell am broadcast -a <ACTION>`
条件：仅向授权测试包/测试 Action 发送无害广播；广播可能启动组件或改变应用状态，生产禁止。
作用：通过 `am broadcast` 发送显式/隐式广播；可加 `-n <PKG>/<RECEIVER>` 限定组件；受 protected broadcast、exported 与后台限制影响，失败时记录返回码与应用日志。

## 预期输出与失败分支

- `adb devices` 为空/unauthorized：检查 USB 调试授权、线缆/驱动与设备状态；不要在未授权设备上继续。
- `drozer console connect` 连接拒绝：Agent 未运行、Embedded Server 未启用、31415 未转发或被占用；先 `adb forward --list`，多设备加 `-s <DEVICE_SERIAL>`。
- drozer Agent 安装/启动失败：APK 与设备架构/Android 版本不兼容，或包签名冲突；使用匹配版本，卸载旧测试 Agent 后重装。
- 组件枚举为空：组件未导出、权限限制、Android 版本限制或包名写错；用 `pm dump`/`dumpsys package` 与 drozer `-u` 交叉核对，不能把空结果当作无风险。
- Provider 查询 SecurityException/权限拒绝：Provider 未导出、缺少读权限或 URI 不匹配；这是访问控制生效，不要用 root/改包绕过。
- `content query` 无输出：URI/authority/path 错误、shell 权限不足或 Provider 不支持 query；用 `adb shell content --help` 核对参数。
- 广播无效果：Action 受保护、Receiver 未导出、应用未运行或后台限制；`am broadcast` 返回码与应用 logcat 一起判读，不反复发送。
- 数据敏感性：Provider 查询、备份、日志可能含账号/令牌/个人信息；只导出测试数据，报告脱敏，测试后清理本地输出。

## 对应检测观测

- 设备：logcat 中 drozer Agent、`content query`、`am broadcast` 与目标应用异常；PackageManager/组件启动日志、应用崩溃与权限拒绝。
- 主机：`adb`、`drozer` 进程与命令行、USB 连接、31415 转发；多设备时记录序列号与目标包。
- 应用/企业侧：MDM/Play Integrity、应用审计与后端异常请求；组件/Provider 访问可能触发业务日志，需与测试窗口关联。
- 移动 ATT&CK 的组件枚举/Provider 数据访问与命令执行编号随 Mobile ATT&CK 版本变化，写检测规则前按当前版本核对；本卡只做授权测试包的枚举与测试查询。

## 来源与许可

- 项目自行补写，MIT 许可；证据状态 `文档核对`，未连接真实 Android 设备，未安装 Agent、查询 Provider 或发送广播。
- drozer 3.1.0（tag `3.1.0`，提交 `c2241a0dd2`，模块源码头部 BSD-3-Clause）README 与 `src/drozer/modules/app/*`、`scanner/provider/find_uris.py`：`console connect`、`app.package.list`、`app.activity/service/broadcast/provider.info`、`app.provider.query`、`scanner.provider.finduris` 参数。
- Android SDK Platform-Tools 37.0.4 的 `adb`、`adb shell content query`、`adb shell am broadcast` 用法；Android 开发者文档；取得 2027-01-01 UTC。
- 仅限书面授权的测试 APK/设备；其他 Android 版本、drozer Agent 版本与厂商 ROM 的兼容性需按设备复核。
